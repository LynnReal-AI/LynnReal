import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from drama.long_story import (
    BEAT_SHAPE, MAX_CREATION_SECONDS, advance_scene_outline, draft_beats_individually, normalize_scene_beats, repair_film,
    repair_unapproved_scenes, repeated_prop_actions, restore_scripted_actions, scene_timings, scripted_scenes,
    verify_distinct_beats,
)
from drama.production_workers import render_runs, scene_runs
from drama.story_plan import (
    SHOT_SHAPE, ask, direct_shots, direction_from_beat, inherit_cast, motion_timeline, normalize_shot, normalize_story,
    pace_coverage, plan_story, requested_shots,
)


class LongStoryTests(unittest.TestCase):
    def test_outline_keeps_a_fixed_prop_in_its_established_room(self):
        rooms = {"L1": {"name": "Workshop"}, "L2": {"name": "Hall"}}
        opening = {"P1": {"owner": "L1", "state": "latched"}}
        opened = {"P1": {"owner": "L1", "state": "open"}}
        self.assertEqual(advance_scene_outline(opening, {}, "L2", rooms), opening)
        with self.assertRaisesRegex(ValueError, "It belongs in L1"):
            advance_scene_outline(opening, opened, "L2", rooms)
        self.assertEqual(advance_scene_outline(opening, opened, "L1", rooms), opened)

    def test_continuation_preserves_cast_ids_and_complete_visual_cards(self):
        old = dict(name="The keeper", look="Older man with silver hair", wardrobe="Brown trousers and green sweater",
                   voice="Warm low voice")
        young = dict(name="The apprentice", look="Young with short hair", wardrobe="Blue shirt and grey trousers")
        memory = {"locked_cast": {"C1": old, "C2": young}}
        swapped = {"cast": {"C1": young, "C2": old}}
        with self.assertRaisesRegex(ValueError, "Preserve preceding cast ID C1"):
            inherit_cast(swapped, memory)
        candidate = {"cast": {"C1": {**old, "wardrobe": "Grey trousers"},
                              "C2": {**young, "look": "Unspecified"}}}
        inherit_cast(candidate, memory)
        self.assertEqual(candidate["cast"], memory["locked_cast"])

    def test_opening_keeps_visible_observer_from_the_inherited_frame(self):
        cast = [{"id": "C1", "name": "Ana", "look": "Dark hair", "wardrobe": "Blue coat"},
                {"id": "C2", "name": "Leo", "look": "Silver hair", "wardrobe": "Green coat"},
                {"id": "C3", "name": "Mia", "look": "Short hair", "wardrobe": "Red coat"}]
        beat = {"cause": "The dial sticks", "event": "Ana presses the lever", "result": "The dial settles",
                "cast": ["C1"], "dialogue": []}
        story = {"title": "The Dial", "style": "Realistic", "cast": cast, "props": [],
                 "locations": [{"id": "L1", "name": "Station", "layout": "Metal bench",
                                "light": "Window light", "ambience": "Rain"}], "beats": [beat]}
        memory = {"locked_opening_cast": ["C1", "C2"]}
        plan = normalize_story(story, [5], memory=memory)
        self.assertEqual(plan["beats"][0]["cast"], ["C1", "C2"])
        beat["cast"] = ["C1", "C3"]
        with self.assertRaisesRegex(ValueError, "Keep these visible actors"):
            normalize_story(story, [5], memory=memory)

    def test_location_change_preserves_the_carried_prop_design_and_id(self):
        story = {"title": "The Notebook", "style": "Realistic", "cast": [],
                 "locations": [{"id": "L1", "name": "Terrace", "layout": "Stone railing",
                                "light": "Moonlight", "ambience": "Wind"}],
                 "props": [{"id": "P2", "name": "Notebook", "look": "Blue plastic cover"}],
                 "beats": [{"cause": "Wind catches the page", "event": "The page closes",
                            "result": "The cover faces upward", "cast": [], "dialogue": []}]}
        memory = {"locked_carried_props": {"P2": {"name": "Notebook", "look": "Brown leather cover"}}}
        result = normalize_story(story, [5], memory=memory)
        self.assertEqual(result["props"]["P2"]["look"], "Brown leather cover")
        story["props"][0]["id"] = "P1"
        with self.assertRaisesRegex(ValueError, "prop ID P2"):
            normalize_story(story, [5], memory=memory)

    def test_story_order_review_sees_named_owners_and_initial_custody(self):
        cast = {"C1": {"name": "Ana", "look": "Dark hair", "wardrobe": "Blue coat"},
                "C2": {"name": "Leo", "look": "Silver hair", "wardrobe": "Green coat"}}
        notebook = {"name": "Notebook", "look": "Brown leather", "owner": "C2", "state": "Held open"}
        story = {"title": "On the terrace", "style": "Live action",
                 "cast": [{"id": key, **card} for key, card in cast.items()],
                 "locations": [{"id": "L1", "name": "Terrace", "layout": "Stone rail",
                                "light": "Moonlight", "ambience": "Wind"}],
                 "props": [{"id": "P2", **notebook}],
                 "beats": [{"cause": "The wind lifts a page", "event": "Leo presses the notebook flat",
                            "result": "The page stays open", "cast": ["C2"], "visible_props": ["P2"],
                            "location": "L1", "dialogue": []},
                           {"cause": "The page stays open", "event": "Ana points to a mark",
                            "result": "Leo spots the landmark", "cast": ["C1", "C2"], "visible_props": ["P2"],
                            "location": "L1", "dialogue": []}]}
        memory = {"locked_cast": cast, "locked_carried_props": {"P2": notebook},
                  "locked_opening_prop_owners": {"P2": "C2"}}

        story_attempts = []

        def complete(request):
            if request["stage"] == "fixed-length story":
                story_attempts.append(request)
                if len(story_attempts) == 1:
                    repeated = {**story, "beats": [story["beats"][0]] * 2}
                    return {"text": json.dumps(repeated)}, {}
                self.assertIn("Beat 2 repeats the exact same action", request["messages"][0]["content"])
                return {"text": json.dumps(story)}, {}
            self.assertEqual(request["stage"], "shot order review")
            evidence = json.loads(request["messages"][1]["content"])
            self.assertEqual(evidence["cast_ids"], {"C1": "Ana", "C2": "Leo"})
            self.assertEqual(evidence["prop_ids"], {"P2": "Notebook"})
            self.assertEqual(evidence["opening_prop_states"]["P2"], {"owner": "C2", "state": "Held open"})
            self.assertEqual(evidence["planned_beats"][0]["prop_states"]["P2"]["start"]["owner"], "C2")
            return {"text": '{"blocking_issues":[]}'}, {}

        with patch("drama.story_plan.direct_shots") as next_stage:
            plan_story(complete, "Leo carries the same notebook onto the terrace.", [5, 5], memory, fixed_count=2)
        self.assertEqual(len(story_attempts), 2)
        next_stage.assert_called_once()

    def test_requested_shot_count_distinguishes_count_from_ordinals(self):
        self.assertEqual(requested_shots("三镜分别建立空间、解决障碍、道别。"), 3)
        self.assertEqual(requested_shots("做十二个分镜。"), 12)
        self.assertEqual(requested_shots("Tell it in three shots. Begin with a wide take."), 3)
        self.assertEqual(requested_shots("拍三个五秒镜头，做两次真实换机位。"), 3)
        self.assertEqual(requested_shots("4个6秒的镜头，中间换机位。"), 4)
        self.assertIsNone(requested_shots("三到五个镜头，每镜有新动作。"))
        self.assertIsNone(requested_shots("用4–6个镜头讲完。"))
        self.assertIsNone(requested_shots("第一镜是门口，第二镜切到室内。"))

    def test_performance_retiming_uses_the_approved_shot_boundary(self):
        actions = ["C1 closes the notebook.", "C1 leaves it closed on the counter."]
        shot = {"number": 1, "seconds": 7, "cast": ["C1"], "motion": motion_timeline(actions, 7)}
        response = {"1": [{"end": 1, "kind": "action"}, {"end": 6.9, "kind": "action"}]}
        pace_coverage(lambda _: ({"text": json.dumps(response)}, {}), {"shots": [shot]}, [])
        self.assertEqual([(item["start"], item["end"]) for item in shot["motion"]], [(0, 1), (1, 7)])
        self.assertEqual([item["description"] for item in shot["motion"]], actions)

        response["1"][0]["description"] = "C1 writes another line in the open notebook."
        approved = shot["motion"]
        pace_coverage(lambda _: ({"text": json.dumps(response)}, {}), {"shots": [shot]}, [])
        self.assertEqual(shot["motion"], approved)

    def test_long_film_keeps_more_coverage_and_natural_motion_windows(self):
        self.assertGreaterEqual(sum(map(len, scene_timings(124))), 20)
        parts = motion_timeline([{"end": .8, "description": "Steps to the drawer."},
                                 {"end": 1.2, "description": "Lifts the key."},
                                 {"end": 5, "description": "Meets the keeper's gaze."}], 5)
        self.assertEqual([(p["start"], p["end"]) for p in parts], [(0, .8), (.8, 1.2), (1.2, 5)])

    def test_repeated_action_and_result_without_physical_progress_get_replanned(self):
        reach = {"cast": ["C1"], "event": "Reaches for the handle", "result": "Hand above the handle",
                 "dialogue": [], "prop_states": {}}
        with self.assertRaisesRegex(ValueError, "Beat 2 repeats the exact same action"):
            verify_distinct_beats([reach, reach])
        verify_distinct_beats([reach, {**reach, "cast": ["C2"]}])
        verify_distinct_beats([reach, {**reach, "result": "Fingers close around the handle"}])

    def test_repeated_visible_payoff_is_flagged_at_the_earlier_prop_state(self):
        dark = {"owner": "C1", "state": "dark"}
        lit = {"owner": "C1", "state": "lit"}
        reaction = {"number": 1, "cast": ["C1"], "action": "Ana watches the lit signal.",
                    "prop_states": {"P1": {"start": dark, "end": dark}}}
        payoff = {**reaction, "number": 3, "prop_states": {"P1": {"start": lit, "end": lit}}}
        issues = repeated_prop_actions([reaction, payoff])
        self.assertEqual(list(issues), [1])
        self.assertEqual(issues[1]["checkpoint"], 3)
        self.assertEqual(repeated_prop_actions([{**payoff, "number": 1}, payoff]), {})

    def test_scene_workers_preserve_a_shared_location_and_delivery_order(self):
        shots = [dict(number=i, scene=scene, location=location, transition="cut")
                 for i, (scene, location) in enumerate([(1, "L1"), (2, "L2"), (3, "L2"), (4, "L1")], 1)]
        runs = scene_runs(shots)
        self.assertEqual([[s["number"] for s in group] for group in runs], [[1], [2, 3], [4]])
        rendered = render_runs(runs, ["GPU0", "GPU1"], lambda group, device: [dict(s, device=device) for s in group])
        self.assertEqual([s["number"] for s in rendered], [1, 2, 3, 4])
        self.assertEqual(rendered[1]["device"], rendered[2]["device"])

    def test_free_scene_worker_claims_the_next_independent_run(self):
        short_scenes_done = Event()

        def render(shots, device):
            number = shots[0]["number"]
            if number == 1:
                self.assertTrue(short_scenes_done.wait(timeout=3))
            if number == 3:
                short_scenes_done.set()
            return [{"number": number, "device": device}]

        runs = [[{"number": number}] for number in (1, 2, 3)]
        first, second, third = render_runs(runs, ["GPU0", "GPU1"], render)
        self.assertEqual(second["device"], third["device"])
        self.assertNotEqual(first["device"], third["device"])

    def test_long_timeline_has_native_shot_lengths_and_exact_duration(self):
        for seconds in range(121, MAX_CREATION_SECONDS + 1):
            timings = scene_timings(seconds)
            self.assertEqual(sum(map(sum, timings)), seconds)
            self.assertTrue(all(4 <= shot <= 15 for scene in timings for shot in scene))

    def test_complete_script_preserves_scene_boundaries_and_dialogue_slots(self):
        script = (
            "第一场｜站台\n"
            "01（7 秒）列车开进站台。\n"
            "02（5 秒）阿立问「你到哪里？」\n"
            "第二场｜车厢\n"
            "03（6 秒）车门关上。\n"
        )
        scenes = scripted_scenes(script, 18)
        self.assertEqual([[shot["seconds"] for shot in scene] for scene in scenes], [[7, 5], [6]])
        self.assertEqual(scenes[0][1]["direction"], "阿立问「你到哪里？」")
        self.assertIsNone(scripted_scenes(script, 19))
        self.assertIsNone(scripted_scenes(script.replace("02", "04"), 18))

    def test_author_script_repairs_placeholders_and_keeps_spoken_lines(self):
        rows = [
            {k: BEAT_SHAPE[k] for k in ("cause", "event", "result")},
            {"event": "阿立转过身。", "dialogue": [{"text": "你到哪里？"}]},
        ]
        source = [{"direction": "列车停稳。"}, {"direction": "阿立问「你到哪里？」"}]
        result = restore_scripted_actions({"beats": rows}, source, {"entry": "站台亮灯。"})
        self.assertEqual(result["beats"][0], {"cause": "站台亮灯。", "event": "列车停稳。", "result": "列车停稳。"})
        self.assertEqual(result["beats"][1]["cause"], "列车停稳。")
        self.assertEqual(result["beats"][1]["event"], "阿立转过身。")
        self.assertEqual(result["beats"][1]["dialogue"], [{"text": "你到哪里？"}])

    def test_film_correction_preserves_unrelated_props_and_scenes(self):
        lamp = {"owner": "C1", "state": "lit"}
        key = {"owner": "L1", "state": "in drawer"}
        film = {
            "props": [{"id": "P1", **lamp}, {"id": "P2", **key}],
            "scenes": [{"title": "Repair", "prop_exit": {"P1": lamp, "P2": key}},
                       {"title": "Return", "entry": "The lantern reaches the pier."}],
        }
        fixed = repair_film(film, {"scenes": [{"number": 1, "prop_exit": {
            "P1": {"owner": "C2", "state": "lit"},
        }}]})
        self.assertEqual(fixed["scenes"][0]["prop_exit"]["P2"], key)
        self.assertEqual(fixed["scenes"][0]["prop_exit"]["P1"]["owner"], "C2")
        self.assertEqual(fixed["scenes"][1], film["scenes"][1])
        self.assertEqual(film["scenes"][0]["prop_exit"]["P1"], lamp)

    def test_recovery_revises_adjacent_unapproved_scenes_from_actual_prop_states(self):
        before = {"owner": "C1", "state": "latched"}
        after = {"owner": "L1", "state": "open on the bench"}
        approved = [{"result": "The keeper set the opened case on the bench.",
                     "prop_states": {"P1": {"start": before, "end": after}}}]
        scenes = [{"number": 1, "shot_seconds": [6], "outcome": approved[0]["result"]},
                  {"number": 2, "shot_seconds": [6], "location": "L1", "cast": ["C1"]},
                  {"number": 3, "shot_seconds": [6], "location": "L2", "cast": ["C1"]}]
        bible = {"initial_props": {"P1": before}, "props": {"P1": {"name": "Case"}},
                 "cast": {"C1": {}}, "locations": {"L1": {}, "L2": {}}}
        revised = [{"number": 2, "entry": "The case is open.", "goal": "Find the key.", "pressure": "Rain starts.",
                    "choice": "The keeper lifts the key.", "outcome": "The key is in hand.",
                    "bridge": "The open case reveals it.", "prop_exit": {"P1": after}},
                   {"number": 3, "entry": "The keeper reaches the doorway.", "goal": "Open the door.",
                    "pressure": "The rain strengthens.", "choice": "The keeper turns the key.",
                    "outcome": "The door opens.", "bridge": "We follow the keeper carrying the key."}]

        def complete(request):
            evidence = json.loads(request["messages"][1]["content"])
            self.assertEqual(evidence["actual_props"]["P1"], after)
            self.assertEqual([scene["number"] for scene in evidence["remaining"]], [2, 3])
            return {"text": json.dumps({"scenes": revised})}, {}

        with TemporaryDirectory() as folder:
            checkpoint = Path(folder)
            (checkpoint / "scene-2-new-outline.repair.json").write_text(
                json.dumps({"round": 1, "problems": ["The case opens again after it is open."]}))
            result = repair_unapproved_scenes(complete, "Open the door.", bible, scenes, approved, [], checkpoint)
        self.assertEqual(result[0], scenes[0])
        self.assertEqual(result[1]["prop_exit"]["P1"], after)
        self.assertEqual(result[2]["prior_outcome"], revised[0]["outcome"])
        self.assertEqual(result[2]["location"], scenes[2]["location"])

    def test_scene_requires_its_approved_exit_state(self):
        bible = {"cast": {"C1": {"name": "The apprentice"}}, "locations": {"L1": {}}, "props": {"P1": {}}}
        out = {"owner": "C1", "state": "extinguished"}
        scene = {"number": 1, "location": "L1", "cast": ["C1"], "shot_seconds": [8],
                 "prop_exit": {"P1": out}}
        row = {"cause": "A gust", "event": "The flame goes out", "result": "The signal is dark",
               "dialogue": "", "cast": ["C1"], "visible_props": ["P1"],
               "prop_changes": {"P1": {**out, "action": "The gust extinguishes the lamp"}}}
        with self.assertRaisesRegex(ValueError, "template wording"):
            normalize_scene_beats({"beats": [{**row, "result": "What visibly changes."}]},
                                   bible, scene, {"P1": {"owner": "C1", "state": "lit"}})

        incoming = {"P1": {"owner": "C1", "state": "lit"}}
        bad = {**row, "prop_changes": {"P1": {**incoming["P1"], "action": "Keeps holding the lamp"}}}
        with self.assertRaisesRegex(ValueError, "must leave P1"):
            normalize_scene_beats({"beats": [bad]}, bible, scene, incoming)
        beats, ending = normalize_scene_beats({"beats": [row]}, bible, scene, incoming)
        self.assertEqual(beats[0]["prop_states"]["P1"]["start"], incoming["P1"])
        self.assertEqual(ending["P1"], out)
        explicit_event = {**row, "prop_changes": {"P1": out}}
        beats, ending = normalize_scene_beats({"beats": [explicit_event]}, bible, scene, incoming)
        self.assertEqual(beats[0]["props"][0]["change"], row["event"])
        self.assertEqual(ending["P1"], out)

    def test_motion_can_preserve_the_owner_and_physical_state(self):
        current = {"owner": "C1", "state": "lit and covered"}
        bible = {"cast": {"C1": {"name": "The apprentice"}}, "locations": {"L1": {}}, "props": {"P1": {}}}
        scene = {"number": 3, "location": "L1", "cast": ["C1"], "shot_seconds": [8],
                 "prop_exit": {"P1": current}}
        row = {"cause": "The ferry waits", "event": "The apprentice raises the lantern", "result": "The light is seen",
               "dialogue": "", "cast": ["C1"], "visible_props": ["P1"],
               "prop_changes": {"P1": {**current, "action": "Holds it above the railing"}}}
        beats, ending = normalize_scene_beats({"beats": [row]}, bible, scene, {"P1": current})
        self.assertEqual(ending["P1"], current)
        self.assertEqual(beats[0]["props"][0]["change"], "")
        self.assertEqual(beats[0]["event"], row["event"])

    def test_beats_can_shorten_an_insert_without_changing_scene_duration(self):
        bible = {"cast": {}, "locations": {"L1": {}}, "props": {}}
        scene = {"number": 1, "location": "L1", "cast": [], "shot_seconds": [10, 9, 12], "prop_exit": {}}
        outline = {"cause": "A gust hits", "event": "The light goes out", "result": "The dock is dark",
                   "dialogue": "", "cast": [], "visible_props": []}
        rows = [{**outline, "seconds": seconds} for seconds in (12, 4, 15)]
        beats, _ = normalize_scene_beats({"beats": rows}, bible, scene, {})
        self.assertEqual([beat["seconds"] for beat in beats], [12, 4, 15])
        with self.assertRaisesRegex(ValueError, "totaling 31 seconds"):
            normalize_scene_beats({"beats": [{**rows[0], "seconds": 11}, *rows[1:]]}, bible, scene, {})

    def test_one_beat_at_a_time_keeps_all_scene_slots_and_handoff(self):
        old, new = {"owner": "C2", "state": "lit"}, {"owner": "C1", "state": "lit"}
        bible = {"cast": {"C1": {"name": "The apprentice"}, "C2": {"name": "The keeper"}},
                 "locations": {"L1": {}}, "props": {"P1": {}}}
        scene = {"number": 3, "location": "L1", "cast": ["C1", "C2"], "shot_seconds": [8, 6, 10],
                 "entry": "The keeper brings the lamp", "choice": "They exchange the lamp",
                 "outcome": "The apprentice raises the lamp", "start_props": {"P1": old}, "prop_exit": {"P1": new}}

        def generate(request):
            data = json.loads(request["messages"][-1]["content"])
            slot = data["slot"]
            self.assertEqual(data["property_state"]["P1"], old if slot <= 2 else new)
            changes = {"P1": {**new, "action": "The keeper releases the handle"}} if slot == 2 else {}
            row = {"cause": "Signal to the ferry", "event": data["focus"], "result": data["focus"],
                   "dialogue": "", "cast": ["C1", "C2"], "visible_props": ["P1"], "prop_changes": changes}
            return {"text": json.dumps(row)}, {"engine": "fixture"}

        rows = draft_beats_individually(generate, bible, scene, {"previous_beat": None}, [], None)
        beats, ending = normalize_scene_beats(rows, bible, scene, {"P1": old})
        self.assertEqual(len(beats), 3)
        self.assertEqual(beats[1]["prop_states"]["P1"], {"start": old, "end": new})
        self.assertEqual(ending["P1"], new)

    def test_shot_must_replace_placeholder_choreography(self):
        draft = {**SHOT_SHAPE, "camera": "wide", "transition": "opening"}
        bible = {"locations": {"L1": {}}, "cast": {"C1": {}}, "props": {},
                 "beats": [{"cast": ["C1"], "dialogue": "", "prop_end": {}}]}
        with self.assertRaisesRegex(ValueError, "copied template descriptions"):
            normalize_shot(draft, bible, 10, 1, None, {})

    def test_scene_fallback_repairs_duplicate_action_in_its_own_slot(self):
        bible = {"cast": {"C1": {}}, "locations": {"L1": {}}, "props": {}}
        scene = {"number": 2, "location": "L1", "cast": ["C1"], "shot_seconds": [5] * 5,
                 "start_props": {}, "prop_exit": {}, "entry": "She kneels by the door",
                 "pressure": "The jam keeps the door shut", "choice": "She lifts the loose hinge",
                 "outcome": "The door swings open"}
        events = [scene["entry"], "She places a wedge", "She finds a loose screw", scene["choice"], scene["outcome"]]
        tried = []

        def generate(request):
            system, content = (row["content"] for row in request["messages"])
            data = json.loads(content)
            slot = data["slot"]
            event = events[slot - 1]
            if slot == 3 and "already occurred" not in system:
                self.assertIn("test or uncover", data["focus"])
                event = events[1]
            tried.append(slot)
            return {"text": json.dumps({"cause": "The door will not move", "event": event, "result": event,
                                        "dialogue": [], "cast": ["C1"], "visible_props": [], "prop_changes": {}})}, {}

        result = draft_beats_individually(generate, bible, scene, {"previous_beat": None}, [], None)
        self.assertEqual(tried, [1, 2, 3, 3, 4, 5])
        self.assertEqual([beat["event"] for beat in result["beats"]], events)

    def test_invalid_shot_drafts_fall_back_to_the_approved_beat(self):
        beat = {"cast": ["C1"], "cause": "A gust hits the pier", "dialogue": "", "prop_end": {},
                "event": "The apprentice shields the lantern", "result": "The lamp stays alight",
                "prop_states": {}, "props": []}
        bible = {"style": "stylized 3D", "cast": {"C1": {"name": "The apprentice"}}, "props": {},
                 "locations": {"L1": {"name": "Pier", "layout": "Wood railing", "ambience": "Waves"}},
                 "beats": [beat]}
        scene = {"number": 1, "location": "L1", "cast": ["C1"], "entry": "The lamp burns", "bridge": ""}
        for continuous in (False, True):
            shots = []
            direct_shots(lambda _: ({"text": "{}"}, {"engine": "fixture"}), bible, [9], None, shots, {}, [],
                         scene=scene, continuous=continuous)
            self.assertEqual(shots[0]["action"], beat["event"])
            self.assertEqual(shots[0]["last"], beat["result"])
            self.assertEqual(shots[0]["motion"][-1]["end"], 9)
            self.assertEqual(shots[0]["direction_source"], "approved_story_beat")

    def test_approved_beat_fallback_keeps_the_changed_prop_state(self):
        beat = {"cast": ["C1"], "cause": "The spring resists", "dialogue": [],
                "event": "The keeper pulls the pin", "result": "The keeper is at the bench",
                "prop_states": {"P1": {"start": {"owner": "L1", "state": "pin seated"},
                                       "end": {"owner": "L1", "state": "pin removed"}}}}
        bible = {"cast": {"C1": {"name": "The keeper"}}, "props": {"P1": {"name": "Latch"}},
                 "locations": {"L1": {"name": "Workshop", "layout": "Bench", "ambience": "Room tone"}}}
        scene = {"location": "L1", "entry": "The keeper is at the bench"}
        directed = direction_from_beat(bible, scene, beat, None)
        self.assertIn("Latch: pin removed", directed["end_state"])
        self.assertNotEqual(directed["start_state"], directed["end_state"])

    def test_duplicate_motion_stage_requests_a_revision_before_rendering(self):
        beat = {"cast": ["C1"], "cause": "The searchlight dims", "dialogue": [], "prop_end": {},
                "event": "The guide turns the dial", "result": "The searchlight comes back",
                "prop_states": {}, "props": []}
        bible = {"style": "animated", "cast": {"C1": {"name": "The guide"}}, "props": {},
                 "locations": {"L1": {"name": "Deck", "layout": "Steel console", "ambience": "Wind"}},
                 "beats": [beat]}
        scene = {"number": 1, "location": "L1", "cast": ["C1"], "entry": "The guide sees the light dim", "bridge": ""}
        directed = direction_from_beat(bible, scene, beat, None)
        duplicate = {**directed, "motion": ["Turns the dial.", "turns the dial!"]}
        responses = iter((duplicate, directed))
        requests = []

        def complete(request):
            requests.append(request)
            return {"text": json.dumps(next(responses))}, {}

        shots = []
        direct_shots(complete, bible, [5], None, shots, {}, [], scene=scene)
        self.assertEqual(len(requests), 2)
        self.assertIn("Replace repeated motion stages", json.dumps(requests[-1]))
        self.assertEqual(len(shots[0]["motion"]), 3)

    def test_draft_checkpoint_revalidates_without_running_the_model_again(self):
        def complete(_):
            return {"text": json.dumps({"approved": True})}, {"engine": "fixture"}

        def validate(document):
            self.assertIs(document["approved"], True)
            return document

        with TemporaryDirectory() as directory:
            checkpoint = Path(directory)
            args = ("scene 1", "Write the scene", {"seconds": 30}, 100, validate)
            expected = ask(complete, *args, [], checkpoint)
            receipts = []

            def unused(_):
                self.fail("An accepted unchanged stage was generated again")

            self.assertEqual(ask(unused, *args, receipts, checkpoint), expected)
            self.assertTrue(receipts[-1]["reused"])


if __name__ == "__main__":
    unittest.main()
