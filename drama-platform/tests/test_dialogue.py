import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drama.creation import shot_caption
from drama.dialogue import normalize_lines, prepare_dialogue_visuals, retained_dialogue, speaker_ids, verify_quoted_lines
from drama.long_story import normalize_scene_beats
from drama.state import write
from drama.story_plan import direct_shots, normalize_story
from drama.voice_reference import verified_dialogue_take


def line(speaker, words, start=0.5, end=2.5, **fields):
    return dict(speaker=speaker, language="Mandarin Chinese", text=words, start=start, end=end, **fields)


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.story = {
            "title": "雾灯", "style": "Stylized 3D animation", "music": None,
            "cast": [
                {"id": "C1", "name": "阿宁", "look": "young apprentice", "wardrobe": "green coat",
                 "voice": "warm, youthful mid-pitch"},
                {"id": "C2", "name": "罗叔", "look": "older keeper", "wardrobe": "navy jacket",
                 "voice": "quiet low register"},
            ],
            "locations": [{"id": "L1", "name": "码头", "layout": "wooden railing", "light": "foggy night",
                           "ambience": "gentle waves"}],
            "props": [],
            "beats": [
                {"cause": "The light is restored.", "event": "C2 points toward the boat.",
                 "result": "C1 looks toward the boat.", "cast": ["C1", "C2"],
                 "dialogue": [line("C2", "阿宁，举灯。"), line("C1", "C2，是这个方向吗？", 2.6, 4.8)]},
                {"cause": "C1 is about to lift the light.", "event": "C1 raises the lamp.",
                 "result": "The light stays steady.", "cast": ["C1"],
                 "dialogue": [line("C2", "再高一点。", offscreen=True)]},
            ],
        }

    def test_dialogue_anchor_requires_every_line_in_the_continuous_interval(self):
        cast = {"C1": {"name": "阿宁"}, "C2": {"name": "罗叔"}}
        silent = {"number": 1, "seconds": 4, "dialogue": []}
        first = {"number": 2, "seconds": 4, "dialogue": [line("C1", "看见船了吗？")]}
        last = {"number": 4, "seconds": 4, "dialogue": [line("C2", "看见了。")]}
        shots = [silent, first, {**silent, "number": 3}, last]
        receipts = [
            {"shot": shot["number"], "offset": offset, "expected": shot["dialogue"], "verbatim": True}
            for shot, offset in ((first, 4), (last, 12))
        ]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "video.mp4").write_bytes(b"approved video")
            write(root / "SHOT_PLAN.json", {"story": {"cast": cast}, "shots": shots})
            write(root / "dialogue-audit.json", receipts)
            def export(command, **_):
                self.assertEqual(command[command.index("-ss") + 1], "4")
                self.assertEqual(command[command.index("-t") + 1], "12")
                Path(command[-1]).write_bytes(b"recorded exchange")
            with patch("drama.voice_reference.subprocess.run", side_effect=export):
                output = root / "speech.wav"
                self.assertEqual(verified_dialogue_take(root, shots, output, "ffmpeg", cast=cast),
                                 (output, {"start_frame": 96, "frames": 288}))
                receipts[-1]["verbatim"] = False
                write(root / "dialogue-audit.json", receipts)
                self.assertEqual(verified_dialogue_take(root, shots, output, "ffmpeg", cast=cast), (None, None))

    def test_short_film_carries_physical_prop_states_between_beats(self):
        self.story["props"] = [{"id": "P1", "name": "folding ladder", "look": "blue with two white strips",
                                "owner": "L1", "state": "open and locked"}]
        first, second = self.story["beats"]
        first["prop_changes"] = {"P1": {"state": "folded", "action": "releases the hinge and folds it"}}
        second["visible_props"] = ["P1"]
        bible = normalize_story(self.story, [6, 5], tracked_props=True)
        opening, following = [beat["prop_states"]["P1"] for beat in bible["beats"]]
        self.assertEqual(opening["start"], {"owner": "L1", "state": "open and locked"})
        self.assertEqual(following["start"], opening["end"])
        self.assertEqual(following["end"]["state"], "folded")

    def test_location_change_inherits_only_props_that_can_travel(self):
        self.story["locations"].append({**self.story["locations"][0], "id": "L2", "name": "露台"})
        self.story["props"] = [{"id": "P1", "name": "notebook", "look": "brown cover",
                                "owner": "L1", "state": "closed on the desk"}]
        first, second = self.story["beats"]
        first["location"], second["location"] = "L1", "L2"
        second["visible_props"] = ["P1"]
        with self.assertRaisesRegex(ValueError, "Move P1 on screen before showing it in L2"):
            normalize_story(self.story, [6, 5], tracked_props=True)
        first["prop_changes"] = {"P1": {"state": "closed in hand", "owner": "C1", "action": "pick up the notebook"}}
        bible = normalize_story(self.story, [6, 5], tracked_props=True)
        self.assertEqual([beat["location"] for beat in bible["beats"]], ["L1", "L2"])
        self.assertEqual(bible["beats"][1]["prop_states"]["P1"]["start"]["owner"], "C1")

    def test_caption_keeps_words_and_speaker_consistent_across_cuts(self):
        bible = normalize_story(self.story, [6, 5])
        shots = [dict(number=i, seconds=seconds, location="L1", cast=beat["cast"], props={},
                      motion=[{"start": 0, "end": seconds, "description": beat["event"]}],
                      framing="medium close-up", camera_move="fixed", action=beat["event"], sound="soft waves",
                      start_state=beat["cause"], end_state=beat["result"], dialogue=beat["dialogue"])
                 for i, (seconds, beat) in enumerate(zip([6, 5], bible["beats"], strict=True), 1)]
        plan = {"story": bible, "shots": shots}
        self.assertEqual(speaker_ids(shots), {"C2": "S1", "C1": "S2"})
        first, second = (shot_caption(plan, shot) for shot in shots)
        self.assertIn("罗叔 (S1) (quiet low register)", first)
        self.assertIn("<d>[Mandarin Chinese] C2，是这个方向吗？</d>", first)
        self.assertIn("罗叔 (S1)", second)
        self.assertIn("says in an off-screen voiceover", second)
        self.assertNotIn("<d>", first.split("overall_soundscape:")[1])
        verify_quoted_lines("罗叔说「阿宁，举灯。」然后阿宁问「C2，是这个方向吗？」", shots, bible["cast"])
        with self.assertRaisesRegex(ValueError, "verbatim"):
            verify_quoted_lines("罗叔说「去开灯。」", shots, bible["cast"])
        with self.assertRaisesRegex(ValueError, "verbatim"):
            verify_quoted_lines("阿宁说「阿宁，举灯。」", shots, bible["cast"])

    def test_scene_and_edit_keep_dialogue_inside_the_shot(self):
        bible = normalize_story(self.story, [6, 5])
        scene = {"number": 1, "shot_seconds": [6, 5], "cast": ["C1", "C2"], "prop_exit": {}}
        beats, _ = normalize_scene_beats(self.story, bible, scene, {})
        self.assertEqual(beats[0]["dialogue"], bible["beats"][0]["dialogue"])
        shot = {"seconds": 6, "dialogue": beats[0]["dialogue"]}
        (kept,) = retained_dialogue(shot, 2.5, 6)
        self.assertEqual((kept["start"], kept["end"], kept["text"]), (0.1, 2.3, "C2，是这个方向吗？"))
        with self.assertRaisesRegex(ValueError, "outside the spoken line"):
            retained_dialogue(shot, 1, 6)

    def test_continuous_caption_weaves_speech_into_the_motion_timeline(self):
        bible = normalize_story(self.story, [6, 5])
        shot = dict(number=1, seconds=6, location="L1", cast=["C1", "C2"], props={},
                    motion=[{"start": 0, "end": 2.6, "description": "C2 says “阿宁，举灯。”"},
                            {"start": 2.6, "end": 6, "description": "C1 holds up the lamp."}],
                    framing="medium close-up", camera_move="fixed", action="C1 raises the lamp.", sound="soft waves",
                    start_state="They look toward the sea.", end_state="The lamp stays lit.",
                    dialogue=bible["beats"][0]["dialogue"])
        plan = {"story": bible, "shots": [shot], "continuous_coverage": True}
        caption = shot_caption(plan, shot, production_direction=True)
        self.assertLess(caption.index("0.500–2.500 seconds"), caption.index("2.60–6.00 s"))
        self.assertLess(caption.index("C2，是这个方向吗？"), caption.index("Closing state"))
        self.assertEqual(caption.count("阿宁，举灯。"), 1)

    def test_brief_can_list_two_required_lines_together(self):
        bible = normalize_story(self.story, [6, 5])
        brief = '保留两句对白“阿宁，举灯。”和“再高一点。”'
        verify_quoted_lines(brief, bible["beats"], bible["cast"])
        with self.assertRaisesRegex(ValueError, "再高一点"):
            verify_quoted_lines(brief, bible["beats"][:1], bible["cast"])

    def test_visual_direction_keeps_the_stored_story_and_timed_words(self):
        bible = normalize_story(self.story, [6, 5])
        shot = dict(number=1, seconds=6, framing="中景", camera_move="固定机位", location="L1",
                    cast=["C1", "C2"], props={}, action="叔叔说话", start_state="灯亮了",
                    end_state="少年点头", sound="风声", dialogue=bible["beats"][0]["dialogue"],
                    motion=[{"start": 0, "end": 6, "description": "少年握住灯。"}])
        directions = dict(framing="Medium view", camera_move="Locked camera", start_state="The lantern is lit",
                          action="C2 looks toward C1", end_state="C1 nods", sound="Wind",
                          motion=["C1 holds the lantern"])
        plan = {"story": bible, "shots": [shot]}
        replies = iter(({**directions, "action": 'C2 says "Raise the lamp."'}, directions))
        metrics = []
        prepare_dialogue_visuals(lambda _: ({"text": json.dumps({"1": next(replies)})}, {}), plan, metrics)
        self.assertEqual(len(metrics), 2)
        self.assertEqual(shot["framing"], "中景")
        self.assertEqual(shot["dialogue"][0]["text"], "阿宁，举灯。")
        self.assertEqual(shot["sampling_visual"]["motion"][0], {
            "start": 0, "end": 6, "description": "C1 holds the lantern",
        })

    def test_rejects_speech_outside_window_or_from_absent_actor(self):
        with self.assertRaisesRegex(ValueError, "within"):
            normalize_lines([line("C2", "举灯。", end=6.1)], 6)
        with self.assertRaisesRegex(ValueError, "On-screen speakers"):
            normalize_lines([line("C2", "举灯。")], 6, {"C1", "C2"}, {"C1"})
        with self.assertRaisesRegex(ValueError, "silence"):
            normalize_story(self.story, [6, 5], silent=True)

    def test_single_location_dialogue_shot_keeps_story_cast(self):
        bible = normalize_story(self.story, [6, 5])
        direction = {
            "camera": "wide", "transition": "opening", "cut_reason": "",
            "framing": "Two people by the railing", "camera_move": "fixed",
            "start_state": "Both look toward the sea", "end_state": "The apprentice nods",
            "action": "The keeper points as the apprentice listens", "motion": ["The keeper points"],
            "sound": "Gentle waves", "story_function": "The apprentice knows where to aim the light",
        }
        def complete(_):
            return {"text": json.dumps(direction)}, {}

        shots = []
        direct_shots(complete, bible, [6], None, shots, {}, [])
        self.assertEqual(shots[0]["location"], "L1")
        self.assertEqual(shots[0]["cast"], ["C1", "C2"])
        self.assertEqual(shots[0]["dialogue"], bible["beats"][0]["dialogue"])


if __name__ == "__main__":
    unittest.main()
