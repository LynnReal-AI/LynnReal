import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from drama.creation import shot_caption, visual_context
from drama.master_sequence import (cut_caption, keep_reference_framing, master_caption, scene_take_groups,
                                   sequence_direction, starting_set_props)
from drama.native_production import (fixed_prop_changes, grouped_review_scope, hold_speaking_view, insert_prop_reference,
                                     needs_new_view, review_windows, take_references)


class MasterSequenceTests(unittest.TestCase):
    def setUp(self):
        self.plan = {"story": {"style": "Cinematic", "cast": {"C1": {"name": "An"}},
                               "locations": {"L1": {"name": "Workshop"}}, "props": {}}}
        first = {"number": 1, "location": "L1", "transition": "opening", "seconds": 4,
                 "start_state": "The actor stands by the door.", "end_state": "The actor reaches the table.",
                 "action": "Walk to the table.", "framing": "Wide", "cast": ["C1"], "sound": "Footsteps",
                 "motion": [{"start": 0, "end": 4, "description": "Cross the room."}]}
        self.shots = [first, {**first, "number": 2, "transition": "cut", "dialogue": [
            {"language": "Chinese", "speaker": "C1", "text": "放这儿吧。", "start": .5, "end": 1.5},
        ]}]

    def test_native_take_preserves_the_clock_and_verbatim_dialogue(self):
        direction = {"opening": "An is at the door.", "actions": {
            "1": ["1's hand reaches the table."], "2": ["0.0–4.0: C1 talks while moving a chair."]},
            "sound": "Ordinary room tone with audible steps."}
        caption = master_caption(self.plan, self.shots, direction, [])
        self.assertIn("At 0.00–4.00 s, An's hand reaches the table.", caption)
        self.assertIn("At 4.00–8.00 s, An talks while moving a chair.", caption)
        self.assertIn("At 4.500–5.500 seconds", caption)
        self.assertEqual(caption.count("<d>[Chinese] 放这儿吧。</d>"), 1)
        self.assertIn("Keep the picture free of subtitles", caption)
        self.assertNotIn("[Shot 2]", caption)
        self.assertNotIn("[Shot 2]", master_caption(self.plan, self.shots, direction, [("opening.png", "the opening")]))
        plain = master_caption(self.plan, self.shots, direction, [], dialogue_tags=False)
        self.assertIn("At 4.500–5.500 seconds", plain)
        self.assertIn("in Chinese, “放这儿吧。”", plain)

        self.assertNotIn("<d>", plain)

    def test_intended_time_jump_cannot_be_combined(self):
        self.shots[1]["transition"] = "time_jump"
        with self.assertRaises(ValueError):
            sequence_direction(self.plan, self.shots)

    def test_grouped_review_keeps_each_beat_on_the_generated_timeline(self):
        self.shots[1].update(cast=["C2"], camera="reverse", end_state="The clerk puts down the parcel.")
        scope = grouped_review_scope(self.shots)
        self.assertEqual((scope["seconds"], scope["cast"], scope["end_state"]),
                         (8, ["C1", "C2"], self.shots[1]["end_state"]))
        self.assertEqual([(beat["start"], beat["end"], beat["cast"]) for beat in scope["window_beats"]],
                         [(0, 4, ["C1"]), (4, 8, ["C2"])])
        self.assertEqual((scope["motion"][1]["start"], scope["motion"][1]["end"]), (4, 8))
        self.assertEqual(scope["window_beats"][1]["camera"], "reverse")

    def test_camera_take_groups_keep_location_and_avoid_a_one_shot_remainder(self):
        first, second = self.shots
        shots = [first, second, {**second, "number": 3}, {**second, "number": 4},
                 {**second, "number": 5, "transition": "time_jump"}, {**second, "number": 6},
                 {**second, "number": 7, "location": "L2"}]
        groups = scene_take_groups({**self.plan, "shots": shots, "continuous_coverage": True})
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1, 2], [3, 4], [5, 6], [7]])

    def test_camera_change_with_the_same_cast_requires_a_new_view(self):
        previous = {"camera": "wide", "cast": ["C1", "C2"]}
        current = {"camera": "detail", "cast": ["C2"], "transition": "cut"}
        self.assertTrue(needs_new_view(current, previous))
        self.assertFalse(needs_new_view({**current, "transition": "match"}, previous))
        self.assertFalse(needs_new_view({**current, "camera": "wide"}, previous))
        self.assertTrue(needs_new_view({**current, "camera": "wide", "cast": []}, previous))

    def test_opening_keeps_an_entrant_out_of_the_still_and_in_the_motion_references(self):
        story = self.plan["story"]
        story["cast"]["C1"].update(look="short hair", wardrobe="blue coat")
        story["cast"]["C2"] = {"name": "Mei", "look": "long hair", "wardrobe": "red coat"}
        story["locations"]["L1"].update(layout="A wood bench", light="Daylight")
        shot = {**self.shots[0], "cast": ["C1", "C2"], "opening_cast": ["C1"], "props": {}}
        pictures = {"C1": Path("an.png"), "C2": Path("mei.png")}
        setting = {"L1": Path("workshop.png")}
        self.assertNotIn("Mei", visual_context(self.plan, shot, opening_only=True))
        self.assertIn("Mei", visual_context(self.plan, shot))
        still = take_references(self.plan, [shot], setting, pictures, {}, None, opening_only=True)
        motion = take_references(self.plan, [shot], setting, pictures, {}, Path("opening.png"))
        self.assertEqual([path.name for path, _ in still], ["workshop.png", "an.png"])
        self.assertEqual([path.name for path, _ in motion], ["opening.png", "workshop.png", "an.png", "mei.png"])

    def test_directed_cuts_start_new_takes_even_with_the_same_camera_category(self):
        first, second = self.shots
        shots = [{**first, "camera": "wide"}, {**second, "camera": "wide"},
                 {**second, "number": 3, "camera": "continuation", "transition": "match"},
                 {**second, "number": 4, "camera": "wide"}]
        plan = {**self.plan, "shots": shots, "continuous_coverage": True}
        groups = scene_take_groups(plan, separate_cuts=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1], [2, 3], [4]])

    def test_directed_cuts_can_keep_one_physical_prop_action_in_a_single_take(self):
        first, second = self.shots
        resting = {"owner": "L1", "state": "on the counter"}
        carried = {"owner": "C1", "state": "held by its handle"}
        start = {"P1": {"start": resting, "end": resting}}
        pickup = {"P1": {"start": resting, "end": carried}}
        end = {"P1": {"start": carried, "end": carried}}
        shots = [{**first, "prop_states": start}, {**second, "prop_states": pickup},
                 {**second, "number": 3, "prop_states": end},
                 {**second, "number": 4, "prop_states": end}]
        plan = {**self.plan, "shots": shots, "continuous_coverage": True}
        groups = scene_take_groups(plan, separate_cuts=True, keep_prop_actions=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1, 2, 3], [4]])
        shots[2]["transition"] = "time_jump"
        groups = scene_take_groups(plan, separate_cuts=True, keep_prop_actions=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1, 2], [3], [4]])

    def test_native_take_limit_splits_before_a_manipulation_when_possible(self):
        first, second = self.shots
        table = {"owner": "L1", "state": "on the table"}
        held = {"owner": "C1", "state": "held closed"}
        opened = {"owner": "C1", "state": "held open"}
        props = [(table, table), (table, held), (held, opened), (opened, table)]
        shots = [{**(first if i == 1 else second), "number": i,
                  "prop_states": {"P1": {"start": a, "end": b}}}
                 for i, (a, b) in enumerate(props, 1)]
        plan = {**self.plan, "shots": shots, "continuous_coverage": True}
        groups = scene_take_groups(plan, prefer_action_boundaries=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1], [2, 3, 4]])
        shots[2]["transition"] = "time_jump"
        groups = scene_take_groups(plan, prefer_action_boundaries=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1, 2], [3, 4]])

    def test_verified_wide_return_keeps_its_own_opening_after_an_insert(self):
        first, second = self.shots
        held = {"owner": "C1", "state": "held by the handle"}
        props = {"P1": {"start": held, "end": held}}
        shots = [
            {**first, "camera": "wide", "prop_states": props},
            {**second, "camera": "detail", "prop_states": props},
            {**second, "number": 3, "camera": "wide", "prop_states": props, "reuse_wide_camera": True},
        ]
        plan = {**self.plan, "shots": shots, "continuous_coverage": True}
        groups = scene_take_groups(plan, prefer_action_boundaries=True, separate_wide_returns=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1, 2], [3]])
        shots[-1]["reuse_wide_camera"] = False
        groups = scene_take_groups(plan, prefer_action_boundaries=True, separate_wide_returns=True)
        self.assertEqual([[shot["number"] for shot in group] for group in groups], [[1, 2, 3]])

    def test_detail_reference_carries_only_a_prop_change_retained_by_the_next_shot(self):
        plan = {"story": {"props": {"P1": {"name": "signal lantern"}}}}
        lit, out = {"owner": "C1", "state": "lit"}, {"owner": "C1", "state": "extinguished"}
        previous = {"camera": "detail", "prop_states": {"P1": {"start": lit, "end": out}}}
        first = {"prop_states": {"P1": {"start": out, "end": out}}}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            closing, crop = root / "closing.png", root / "prop.png"
            Image.new("RGB", (100, 100)).save(closing)
            _, role = insert_prop_reference(plan, previous, first, closing, crop)
            self.assertIn("current physical state of signal lantern", role)
            with Image.open(crop) as card:
                self.assertEqual(card.size, (56, 80))
            stale = {"prop_states": {"P1": {"start": lit, "end": lit}}}
            self.assertIsNone(insert_prop_reference(plan, previous, stale, closing, crop))

    def test_prop_keyframes_require_a_fixed_view_and_a_visible_state_change(self):
        unopened = {"owner": "C1", "state": "sealed"}
        opened = {"owner": "C1", "state": "open"}
        prop_states = {"P1": {"start": unopened, "end": opened}, "P2": {"start": unopened, "end": unopened}}
        shot = {"camera_move": "固定机位，无运动。", "prop_states": prop_states}
        self.assertEqual(fixed_prop_changes(shot), {"P1": prop_states["P1"]})
        self.assertEqual(fixed_prop_changes({**shot, "camera_move": "固定机位，随后向右摇"}), {})
        self.assertEqual(fixed_prop_changes({**shot, "dialogue": self.shots[1]["dialogue"]}), {})

    def test_dialogue_insert_keeps_a_preceding_view_that_includes_the_speakers(self):
        previous = {"camera": "wide", "cast": ["C1", "C2"]}
        shot = {"camera": "detail", "dialogue": [{"speaker": "C2", "offscreen": False}]}
        self.assertTrue(hold_speaking_view(shot, previous))
        self.assertFalse(hold_speaking_view(shot, {**previous, "cast": ["C1"]}))
        self.assertFalse(hold_speaking_view({**shot, "dialogue": [{"speaker": "C2", "offscreen": True}]}, previous))

    def test_return_to_wide_can_start_from_its_own_reviewed_view(self):
        first, second = self.shots
        shots = [{**first, "camera": "wide"}, {**second, "camera": "detail"},
                 {**second, "number": 3, "camera": "wide"}]
        plan = {**self.plan, "shots": shots, "continuous_coverage": True}
        split = scene_take_groups(plan, separate_wide_returns=True)
        self.assertEqual([[shot["number"] for shot in group] for group in split], [[1, 2], [3]])
        self.assertEqual(len(scene_take_groups(plan)), 1)
        separate = scene_take_groups(plan, separate_inserts=True)
        self.assertEqual([[shot["number"] for shot in group] for group in separate], [[1], [2], [3]])
        shots[2] = {**shots[2], "transition": "time_jump"}
        separate = scene_take_groups(plan, separate_inserts=True)
        self.assertEqual([[shot["number"] for shot in group] for group in separate], [[1, 2], [3]])

    def test_grouped_cut_prompt_keeps_dialogue_inside_the_correct_view(self):
        plan = {**self.plan, "shots": self.shots}
        plan["story"]["cast"]["C1"].update(look="short hair", wardrobe="blue coat")
        plan["story"]["locations"]["L1"].update(layout="A wood bench", light="Daylight", ambience="Quiet room tone")
        self.shots[1]["motion"] = [{"start": 0, "end": 4, "description": "An says “放这儿吧。” and turns."}]
        caption = cut_caption(plan, self.shots, [("previous.png", "provides the opening")], inherited_opening=True)
        self.assertIn("Begin on <Picture 1>", caption)
        self.assertIn("[Shot 2] At 00:04.000, hard cut", caption)
        self.assertIn("Keep the established exposure and color through the action and between cameras.", caption)
        self.assertLess(caption.index("[Shot 2]"), caption.index("At 4.500–5.500 seconds"))
        self.assertEqual(caption.count("放这儿吧。"), 1)
        timed = cut_caption(plan, self.shots, [], timed_actions=True)
        self.assertIn("From 4.00 to 8.00 seconds", timed)
        self.assertEqual(timed.count("放这儿吧。"), 1)
        guided = cut_caption(plan, self.shots, [("actor.png", "sets An's face and clothing")], dialogue_audio=True)
        self.assertEqual(guided.count("subject_definitions:"), 1)
        self.assertIn("<Picture 1> sets An's face and clothing.", guided)
        self.assertIn("<Audio 1> contains the recorded dialogue.", guided)
        self.assertIn("Follow <Audio 1> for dialogue", guided)
        self.assertEqual(guided.count("放这儿吧。"), 1)

    def test_camera_and_motion_copy_do_not_repeat_the_timed_spoken_line(self):
        plan = {**self.plan, "shots": self.shots}
        plan["story"]["cast"]["C1"].update(look="short hair", wardrobe="blue coat")
        plan["story"]["locations"]["L1"].update(layout="A wood bench", light="Daylight", ambience="Quiet room tone")
        self.shots[1].update(framing="近景，C1低声：“放这儿吧。”", end_state="C1低声：「放这儿吧！」并回头。")
        self.shots[0]["motion"] = [{"start": 0, "end": 4, "description": "C1试探地瞥向窗口，准备说：“放这儿吧。”"}]
        self.shots[1]["motion"] = [{"start": 0, "end": 4, "description": "C1瞥向窗口，低声：“放这儿吧。”"}]
        caption = cut_caption(plan, self.shots, [], single_dialogue_cue=True)
        self.assertEqual(caption.count("放这儿吧"), 1)
        self.assertIn("<d>[Chinese] 放这儿吧。</d>", caption)
        self.assertIn("并回头", caption)

    def test_a_continuing_final_view_keeps_its_planned_move(self):
        plan = {**self.plan, "shots": self.shots, "continuous_coverage": True}
        plan["story"]["cast"]["C1"].update(look="short hair", wardrobe="blue coat")
        plan["story"]["locations"]["L1"].update(layout="A wood bench", light="Daylight", ambience="Quiet room tone")
        plan["story"]["beats"] = [{}, {}]
        final = self.shots[1]
        final.update(transition="match", camera="continuation", camera_move="Pull back to include the door.", props={})
        caption = cut_caption(plan, self.shots, [], keep_closing_camera_move=True)
        self.assertIn("From 4.00 seconds, continue the preceding camera view. Pull back to include the door.", caption)
        self.assertNotIn("[Shot 2]", caption)
        standalone = shot_caption(plan, final, production_direction=True, keep_camera_move=True)
        self.assertIn("Begin on the supplied frame", standalone)
        self.assertIn("Camera: Pull back to include the door.", standalone)

    def test_grouped_cut_keeps_the_planned_view_and_persistent_prop_state(self):
        plan = {**self.plan, "shots": self.shots}
        plan["story"]["cast"]["C1"].update(look="short hair", wardrobe="blue coat")
        plan["story"]["locations"]["L1"].update(layout="A wood bench", light="Daylight", ambience="Quiet room tone")
        plan["story"]["props"]["P1"] = {"name": "the instrument", "look": "round housing with a red latch"}
        self.shots[0]["framing"] = "Switch to a low side view of the bench."
        state = {"owner": "L1", "state": "powered off"}
        self.shots[1]["prop_states"] = {"P1": {"start": state, "end": state}}
        caption = cut_caption(plan, self.shots, [
            ("preceding.png", "shows the last composition"),
            ("design.png", "sets the physical design of the instrument"),
        ], previous_view=True, scoped_references=True)
        self.assertIn("shows the preceding camera view", caption)
        self.assertIn("<Subject 1> takes the physical design of the instrument from <Picture 2>", caption)
        self.assertIn("[Shot 1] Switch to a low side view of the bench", caption)
        self.assertIn("round housing with a red latch", caption)
        self.assertIn("Keep the instrument powered off throughout this shot.", caption)
        self.assertNotIn("Begin on <Picture 1>", caption)

    def test_review_windows_use_measured_cuts_when_they_match_the_storyboard(self):
        observed = {"planned_cut_frames": [96], "measured_cut_frames": [103]}
        self.assertEqual(review_windows(self.shots, observed), {1: (0, 103), 2: (103, 192)})
        self.assertEqual(review_windows(self.shots, {**observed, "measured_cut_frames": [154]}), {})
        self.assertEqual(review_windows(self.shots, {**observed, "measured_cut_frames": [72, 103]}), {})

    def test_motion_keeps_one_spoken_cue_and_an_independent_soundscape(self):
        direction = {"opening": "An waits by the door.", "actions": {
            "1": ["An goes to the table."],
            "2": ["An says “放这儿吧。” while holding the chair."]},
            "sound": "雨声和搬椅子的声音"}
        caption = master_caption(self.plan, self.shots, direction, [])
        visual, sound = caption.split("\n\noverall_soundscape: ")
        self.assertEqual(visual.count("放这儿吧。"), 1)
        self.assertIn("An says the scripted line while holding the chair.", visual)
        self.assertIn("Speak each scripted line exactly once", visual)
        self.assertNotIn("雨声", sound)
        self.assertNotIn("scripted line", sound)

    def test_establishing_view_includes_furniture_used_in_a_later_beat(self):
        self.plan["story"]["props"] = {"P1": {"name": "fixed low table"}, "P2": {"name": "wrench"},
                                        "P3": {"name": "later bench"}}
        first, second = self.shots
        first["prop_states"] = {"P2": {"start": {"owner": "C1"}}}
        second["prop_states"] = {"P1": {"start": {"owner": "L1"}}, "P2": {"start": {"owner": "L1"}}}
        later = {**second, "number": 3, "transition": "time_jump",
                 "prop_states": {"P3": {"start": {"owner": "L1"}}}}
        self.plan["shots"] = [first, second, later]
        self.assertEqual(starting_set_props(self.plan, first), {"P1": {"name": "fixed low table"}})

    def test_fixed_framing_keeps_the_contact_side_of_a_physical_prop(self):
        sentence = "The man at the left edge of the frame holds his finger on the right edge of the notebook."
        self.assertEqual(keep_reference_framing(sentence),
                         "The man in the established position holds his finger on the right edge of the notebook.")

    def test_continuous_caption_keeps_prop_ownership_until_the_timed_handoff(self):
        self.plan["story"]["cast"]["C2"] = {"name": "Bo"}
        self.plan["story"]["props"]["P1"] = {"name": "notebook"}
        held = {"owner": "C1", "state": "open in An's left hand"}
        received = {"owner": "C2", "state": "closed in Bo's right hand"}
        first, second = self.shots
        first["prop_states"] = {"P1": {"start": held, "end": held}}
        second["prop_states"] = {"P1": {"start": held, "end": received}}
        second["cast"] = ["C1", "C2"]
        direction = {"opening": "An examines the page.", "actions": {
            "1": ["An reads the page."], "2": ["An closes the notebook and passes it to Bo."]},
            "sound": "Quiet room tone."}

        caption = master_caption(self.plan, self.shots, direction, [])

        self.assertIn("From 0.00 to 4.00 s, keep the same notebook with An, open in An's left hand.", caption)
        self.assertIn("At 4.00 s, notebook is with An, open in An's left hand.", caption)
        self.assertIn("At 8.00 s, that same notebook is with Bo, closed in Bo's right hand.", caption)

    def test_dual_keyframe_caption_preserves_dialogue_and_uses_full_end_time(self):
        direction = {"opening": "An waits by the door.", "actions": {
            "1": ["An goes to the table."], "2": ["An speaks and opens the door."]},
            "sound": "Quiet footsteps and a soft latch."}
        caption = master_caption(self.plan, self.shots, direction, [], ending="An stands by the open door.")
        self.assertIn("Picture 2 (from Shot 1) aligns with the 8.00-second mark", caption)
        self.assertIn("In the last frame, An stands by the open door.", caption)
        self.assertEqual(caption.count("<d>[Chinese] 放这儿吧。</d>"), 1)
        with self.assertRaises(ValueError):
            master_caption(self.plan, self.shots, direction, [("extra.png", "reference")], ending="The open door.")
