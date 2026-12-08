from pathlib import Path
import json
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from drama.alternate_coverage import coverage_candidates
from drama.coverage import normalize_coverage
from drama.creation import (asset_card_prompt, linked_opening, media_hash, prop_cards_for_cut,
                            retake_sequence, storyboard_references)
from drama.film_review import (motion_frame_indexes, normalize_findings, scene_card_evidence, select_storyboard,
                               shot_frames, storyboard_choice, storyboard_prompt)
from drama.long_story import bind_prop_handoffs, recurring_props
from drama.state import read, write
from drama.story_plan import check_cast_visibility, check_prop_visibility
from drama.take_review import enforce_cast_inventory, review_cut, take_decision


class FilmReviewTests(unittest.TestCase):
    def test_an_opening_with_four_people_still_needs_the_correct_seated_actor(self):
        names = {"A": "standing", "B": "seated", "C": "standing", "D": "standing"}
        request = {"candidates": [{"file": "candidate.png"}],
                   "opening": {"visible_people": list(names), "expected_postures": names}}
        _, _, _, verify = storyboard_prompt(request)
        response = {"selected": "candidate.png", "approved": True, "evidence": "All four people are visible.",
                    "visible_count": 4, "observed_postures": {**names, "B": "standing"}}
        assert not verify(response)["approved"]
        assert verify({**response, "observed_postures": names})["approved"]

    def test_master_review_receives_master_camera_instead_of_editorial_coverage(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            take = root / "take"
            take.mkdir()
            clip = root / "sample.mp4"
            clip.write_bytes(b"reviewed native take")
            write(root / "state.json", {"status": "running"})
            job = root / "review-job"
            job.mkdir()
            write(job / "state.json", {"id": job.name, "status": "done"})
            write(job / "plan.json", {"approved": True, "evidence": "The index finger reaches the page.",
                                      "issues": []})
            store = SimpleNamespace(jobs=root, ready=lambda *_: True, folder=lambda _identifier: job,
                                    new=Mock(return_value={"id": job.name}))
            shot = {"number": 2, "seconds": 6, "camera": "detail", "master_view": True,
                    "transition": "cut", "cut_reason": "Tighter view of the page",
                    "framing": "One wide camera", "action": "The actor indicates the hand-drawn mark."}
            with patch("drama.take_review.extract_frames", return_value={}), patch(
                    "drama.take_review.measure_geometry", return_value={"status": "confirmed", "samples": []}):
                verdict = take_decision(store, "owner", root, take, clip, shot, "ffmpeg", [])
            queued = store.new.call_args.args[1]["shot"]
            self.assertTrue(verdict["approved"])
            self.assertEqual(queued["camera"], "fixed wide master")
            self.assertEqual(queued["action"], shot["action"])
            self.assertNotIn("cut_reason", queued)
            self.assertNotIn("transition", queued)
            self.assertEqual(shot["camera"], "detail")

    def test_exact_cast_inventory_overrides_a_count_claim_at_the_same_timestamp(self):
        claim = {"kind": "cast_count", "seconds": 1, "evidence": "The man is seated alone.",
                 "correction": "Keep him seated alone"}
        review = {"approved": False, "evidence": claim["evidence"], "issues": [claim],
                  "observed_cast": [{"seconds": 1, "people_in_acting_space": 1, "evidence": "One man"}]}
        self.assertTrue(enforce_cast_inventory(review, ["C1"])["approved"])

    def test_early_entrance_is_flagged_even_when_another_issue_already_rejected_the_take(self):
        other = {"kind": "landmark", "seconds": 0, "evidence": "The window frame changes",
                 "correction": "Keep the window frame consistent"}
        review = {"approved": False, "evidence": other["evidence"], "issues": [other],
                  "observed_cast": [{"seconds": 4, "people_in_acting_space": 2, "evidence": "A second actor enters"}]}
        result = enforce_cast_inventory(review, ["C1"])
        self.assertEqual([issue["kind"] for issue in result["issues"]], ["cast_count", "landmark"])
        self.assertEqual(result["issues"][0]["seconds"], 4)

    def test_tighter_coverage_inherits_the_previous_frame_at_a_continuous_cut(self):
        previous = {"location": "L1"}
        shot = {"location": "L1", "transition": "cut", "camera": "detail"}
        self.assertFalse(linked_opening({}, shot, previous))
        self.assertTrue(linked_opening({"continuous_coverage": True}, shot, previous))
        self.assertFalse(linked_opening({"continuous_coverage": True}, {**shot, "location": "L2"}, previous))
        self.assertFalse(linked_opening({"continuous_coverage": True}, {**shot, "transition": "time_jump"}, previous))

    def test_same_room_scene_with_different_cast_gets_a_new_master(self):
        previous = {"location": "L1", "scene": 2, "cast": ["C1", "C2"]}
        shot = {"location": "L1", "scene": 3, "cast": ["C3"], "transition": "cut"}
        self.assertFalse(linked_opening({"continuous_coverage": True}, shot, previous))
        self.assertTrue(linked_opening({"continuous_coverage": True}, {**shot, "cast": ["C1", "C3"]}, previous))

    def test_retake_rebuilds_shared_openings_until_a_scene_reset(self):
        shots = [
            {"number": 1, "location": "L1", "transition": "opening"},
            {"number": 2, "location": "L1", "transition": "cut"},
            {"number": 3, "location": "L1", "transition": "match"},
            {"number": 4, "location": "L1", "transition": "time_jump"},
        ]
        plan = {"story": {}, "shots": shots, "continuous_coverage": True}
        self.assertEqual(retake_sequence(plan, 1, "omni"), {1, 2, 3})
        self.assertEqual(retake_sequence(plan, 1, "direct"), {1})
        self.assertEqual(retake_sequence({"shots": shots}, 1, "omni"), {1})
        self.assertEqual(retake_sequence({"shots": shots}, 2, "omni"), {2, 3})

    def test_coverage_fits_the_motion_envelope_away_from_dialogue(self):
        shot = {"seconds": 7, "dialogue": [{"start": .6, "end": 2.8}]}
        candidate = {"use": True, "start": 3.25, "end": 5., "bounds": [.6, .2, .96, .8],
                     "reason": "The hand presses the switch and the lamp turns off."}
        choice = normalize_coverage(candidate, shot)
        self.assertEqual(choice["frames"], [78, 120])
        fraction, x, y = choice["crop"]
        self.assertLessEqual(x, .6)
        self.assertGreaterEqual(x + fraction, .96)
        self.assertLessEqual(y, .2)
        self.assertGreaterEqual(y + fraction, .8)
        self.assertIsNone(normalize_coverage({**candidate, "start": 2.9}, shot))
        self.assertIsNone(normalize_coverage({**candidate, "bounds": [.05, .2, .96, .8]}, shot))

    def test_camera_coverage_can_return_to_a_long_scene_after_the_next_action(self):
        shot = {"scene": 1, "location": "L1", "seconds": 6, "cast": ["C1"], "dialogue": []}
        cue = {"frames": [24, 72]}
        take = {"status": "approved", "sha256": "master", "coverage": cue}
        row = {"sha256": "master", "adopted_take": take}
        shots = [shot] * 7
        self.assertEqual([i for i, *_ in coverage_candidates({"shots": shots}, [row] * 7)], [0, 3, 6])

    def test_inherited_opening_issue_routes_to_the_preceding_shot(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            movie = root / "video.mp4"
            movie.write_bytes(b"assembled test cut")
            digest = media_hash(movie)
            review = root / "review"
            review.mkdir()
            write(review / "state.json", {"id": "review-1", "status": "done"})
            write(review / "plan.json", {"scenes": [{"findings": []}]})
            write(root / "state.json", {"status": "running"})
            write(root / f"cut-review-{digest[:20]}-cut-pairs.json", {"id": "review-1"})
            write(root / "production.json", {"continuity": [{"cut": 2, "shared_boundary_frame": True}]})
            take = root / "shot03" / "take-1"
            take.mkdir(parents=True)
            write(take.parent / "adopted-take.json", {"take": "take-1", "sha256": "frozen-take"})
            receipt = take / "shot-review-cast-scope.json"
            issue = {"kind": "handoff", "seconds": 0., "correction": "Leave the actor at the entrance."}
            write(receipt, {"sha256": "frozen-take", "issues": [issue]})
            store = SimpleNamespace(folder=lambda _identity: review)
            plan = {"duration": 12, "continuous_coverage": True}
            verdict = review_cut(store, "owner", root, plan, allow_unverified=True)
            self.assertEqual(list(verdict["changes"]), [2])
            self.assertIn(issue["correction"], verdict["changes"][2][0])
            write(receipt, {"sha256": "frozen-take", "issues": [{**issue, "kind": "pace"}]})
            self.assertEqual(review_cut(store, "owner", root, plan, allow_unverified=True)["changes"], {})

    def test_cut_review_timeout_resets_only_when_a_new_step_finishes(self):
        for completes in (True, False):
            with self.subTest(completes=completes), TemporaryDirectory() as temp:
                root = Path(temp)
                movie = root / "video.mp4"
                movie.write_bytes(b"assembled test cut")
                digest = media_hash(movie)
                job = root / "review"
                job.mkdir()
                write(root / "state.json", {"status": "running"})
                write(root / f"cut-review-{digest[:20]}.json", {"id": job.name})
                write(job / "state.json", {"id": job.name, "status": "running"})
                store = SimpleNamespace(ready=lambda *_: True, folder=lambda _identifier: job)
                elapsed = 0

                def tick(seconds):
                    nonlocal elapsed
                    elapsed += seconds
                    if elapsed >= 300 and elapsed % 30 == 0:
                        write(job / "progress.json", {"step": 1})
                    if completes and elapsed == 621:
                        write(job / "plan.json", {"scenes": [{"findings": []}]})
                        write(job / "state.json", {"id": job.name, "status": "done"})

                with patch("drama.take_review.monotonic", side_effect=lambda: elapsed), patch(
                        "drama.take_review.sleep", side_effect=tick):
                    if completes:
                        verdict = review_cut(store, "owner", root, {"duration": 12})
                        self.assertEqual(verdict["review_job"], job.name)
                        self.assertEqual(elapsed, 621)
                    else:
                        with self.assertRaisesRegex(ValueError, "Assembly review is incomplete"):
                            review_cut(store, "owner", root, {"duration": 12})
                        self.assertEqual(elapsed, 900)

    def test_matching_visible_opening_can_be_reviewed(self):
        observation = "B stands beside the left door with both hands under the red gift box."
        request = {"opening": {"framing": "Wide view", "opening": observation, "visible_people": ["B"]},
                   "candidates": [{"file": "candidate-1.png"}]}
        output = {"selected": "candidate-1.png", "approved": True, "visible_count": 1, "evidence": observation}
        verdict, _ = storyboard_choice(Path("."), request, lambda _: ({"text": json.dumps(output)}, {}))
        self.assertTrue(verdict["approved"])

    def test_opening_uses_observed_count_over_an_inconsistent_approval(self):
        request = {"opening": {"framing": "Single actor", "visible_people": ["Actor"]},
                   "candidates": [{"file": "candidate-1.png"}]}

        def complete(query):
            self.assertIn("visible_count", query["output_schema"]["required"])
            return {"text": json.dumps({"selected": "candidate-1.png", "approved": True, "visible_count": 2,
                                        "evidence": "The actor faces a woman at the edge of the frame."})}, {}

        verdict, _ = storyboard_choice(Path("."), request, complete)
        self.assertFalse(verdict["approved"])
        self.assertEqual(verdict["visible_count"], 2)

    def test_street_seen_through_a_window_does_not_establish_a_street_opening(self):
        request = {"opening": {"framing": "Wide shot", "required_set": "Rainy street around the actor"},
                   "candidates": [{"file": "candidate-1.png"}]}

        def complete(query):
            self.assertIn("set_visible", query["output_schema"]["required"])
            return {"text": json.dumps({"selected": "candidate-1.png", "approved": True, "set_visible": False,
                                        "evidence": "The actor stands inside a doorway beside a sofa."})}, {}

        verdict, _ = storyboard_choice(Path("."), request, complete)
        self.assertFalse(verdict["approved"])
        self.assertFalse(verdict["set_visible"])

    def test_endpoint_approval_requires_visible_prop_state(self):
        request = {"opening": {"framing": "Close hand and envelope", "prop_checkpoint": "The seal is broken."},
                   "candidates": [{"file": "candidate-1.png"}]}

        def complete(query):
            self.assertIn("physical_state_visible", query["output_schema"]["required"])
            return {"text": json.dumps({"selected": "candidate-1.png", "approved": True,
                                        "physical_state_visible": False,
                                        "evidence": "The flap is turned away from the camera."})}, {}

        verdict, _ = storyboard_choice(Path("."), request, complete)
        self.assertFalse(verdict["approved"])

    def test_prop_checkpoint_uses_the_storyboard_review_queue(self):
        opening = {"framing": "Envelope on the table", "prop_checkpoint": "The seal is broken."}
        answer = {"selected": "candidate-1.png", "approved": True, "physical_state_visible": True,
                  "evidence": "The torn seal is visible on the flap."}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            review, job = root / "review", root / "job"
            review.mkdir()
            job.mkdir()
            frame = root / "frame.png"
            Image.new("RGB", (160, 90)).save(frame)
            write(job / "state.json", {"id": job.name, "status": "done"})

            def queue(owner, request, files, *, cost):
                self.assertEqual(request["operation"], "storyboard_choice")
                verdict, _ = storyboard_choice(job, request, lambda _: ({"text": json.dumps(answer)}, {}))
                write(job / "plan.json", verdict)
                return {"id": job.name}

            store = SimpleNamespace(new=Mock(side_effect=queue), folder=lambda name: root / name)
            self.assertEqual(select_storyboard(store, review, "owner", opening, [(1, frame)], []), frame)
            self.assertTrue(read(review / "opening-review.json")["physical_state_visible"])

            write(job / "plan.json", {"text": json.dumps({**answer, "physical_state_visible": False})})
            select_storyboard(store, review, "owner", opening, [(1, frame)], [])
            self.assertFalse(read(review / "opening-review.json")["approved"])
            store.new.assert_called_once()

    def test_medium_opening_rejects_a_head_cropped_from_a_counted_actor(self):
        request = {"opening": {"framing": "Medium shot", "visible_people": ["Actor"], "require_full_heads": True},
                   "candidates": [{"file": "candidate-1.png"}]}

        def complete(query):
            self.assertIn("heads_visible", query["output_schema"]["required"])
            return {"text": json.dumps({"selected": "candidate-1.png", "approved": True, "visible_count": 1,
                                        "heads_visible": False, "evidence": "The coat and bag are in view."})}, {}

        verdict, _ = storyboard_choice(Path("."), request, complete)
        self.assertFalse(verdict["approved"])
        self.assertEqual(verdict["visible_count"], 1)

    def test_cast_inventory_covers_partial_bodies_in_reverse_angles(self):
        cast = {"C1": {"name": "A"}, "C2": {"name": "B"}}
        shot = {"number": 4, "cast": ["C2"], "framing": "Tight on B, A's shoulder in the left edge.",
                "start_state": "B is seated.", "end_state": "B sets the parcel down.",
                "action": "B answers A's question.", "motion": [{"description": "B lowers his arm."}]}
        with self.assertRaisesRegex(ValueError, "visible part of A"):
            check_cast_visibility(shot, cast)
        shot["framing"] = "Tight on B, A's shoulder out of frame."
        check_cast_visibility(shot, cast)

    def test_visible_direction_cannot_put_an_offscreen_prop_in_the_shot(self):
        shot = {"number": 1, "framing": "Wide view of the café", "start_state": "A waits at the table.",
                "action": "A looks toward the door.", "end_state": "The gift box sits on the table.",
                "motion": [{"description": "A looks up."}], "dialogue": [{"text": "What gift box?"}]}
        catalog = {"P1": {"name": "gift box"}}
        with self.assertRaisesRegex(ValueError, "off camera"):
            check_prop_visibility(shot, catalog, {})
        check_prop_visibility(shot, catalog, {"P1": {}})
        shot["end_state"] = "A听到门响，桌上出现了礼盒。"
        with self.assertRaisesRegex(ValueError, "off camera"):
            check_prop_visibility(shot, {"P1": {"name": "礼盒"}}, {})
        shot["end_state"] = "A watches the door."
        check_prop_visibility(shot, catalog, {})

    def test_labeled_preview_rechecks_a_prior_unlabeled_selection(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            choice = root / "review"
            choice.mkdir()
            frames = [root / f"frame-{i}.png" for i in range(3)]
            for frame, color in zip(frames, ("black", "blue", "red")):
                Image.new("RGB", (160, 90), color).save(frame)
            write(choice / "opening-review-job.json", {"id": "old"})
            write(choice / "opening-review.json", {"job_id": "old", "approved": True, "selected": "candidate-2.png"})
            digest = media_hash(frames[1])
            job = root / "new"
            job.mkdir()
            write(job / "state.json", {"id": "new", "status": "done"})
            write(job / "plan.json", {"approved": True, "selected": "candidate-1.png", "evidence": "One person"})

            def queue(owner, request, files, *, cost):
                self.assertIn("candidate_indexing", request["opening"])
                self.assertEqual([file.name for file in files], ["card-1.png", "candidate-1.png", "candidate-2.png"])
                with Image.open(files[1]) as labeled:
                    self.assertEqual(labeled.getpixel((0, 0)), (255, 255, 255))
                    self.assertEqual(labeled.getpixel((0, 36)), (0, 0, 255))
                return {"id": "new"}

            store = SimpleNamespace(new=Mock(side_effect=queue), folder=lambda name: root / name)
            opening = {"framing": "Doorway", "visible_people": ["C1"]}
            selected = select_storyboard(store, choice, "owner", opening, [(1, frames[1]), (2, frames[2])],
                                         [(frames[0], "layout")], defer=True)
            self.assertEqual(selected, frames[1])
            self.assertEqual(media_hash(selected), digest)
            self.assertEqual(read(choice / "opening-review.unlabeled.json")["job_id"], "old")
            self.assertTrue(read(choice / "opening-review.json")["labeled_previews"])

    def test_review_covers_start_grip_release_and_end(self):
        shot = {"seconds": 11, "motion": [{"start": 0, "end": 2.2},
                                        {"start": 2.2, "end": 8.47},
                                        {"start": 8.47, "end": 11}],
                "handoff": {"prop": "P1"}}
        indexes = motion_frame_indexes(shot)
        self.assertEqual(indexes, sorted(set(indexes)))
        self.assertEqual(len(indexes), 6)
        self.assertEqual((indexes[0], indexes[-1]), (0, 263))
        self.assertIn(round(8.47 * 24) - 2, indexes)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is required to sample nonadjacent frames")
    def test_review_extracts_the_last_frame_of_a_motion_clip(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            clip, sheet = root / "action.mp4", root / "review.png"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=red:s=160x90:r=24:d=2",
                            "-f", "lavfi", "-i", "color=blue:s=160x90:r=24:d=2",
                            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0", "-threads", "1", str(clip)],
                           check=True, timeout=30)
            shot_frames("ffmpeg", clip, {"number": 1, "seconds": 4, "motion": [{"start": 0, "end": 4}]}, sheet)
            with Image.open(sheet) as image:
                first, last = image.getpixel((120, 68)), image.getpixel((600, 204))
                self.assertGreater(first[0], 200)
                self.assertGreater(last[2], 200)

    def test_review_verifies_the_reference_actually_used(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            card = root / "asset-refs/character-C1/card.png"
            card.parent.mkdir(parents=True)
            Image.new("RGB", (16, 16)).save(card)
            receipt = {"assets": {"character-C1": media_hash(card)}}
            plan = {"story": {"locations": {"L1": {"name": "Pier"}}, "cast": {"C1": {"name": "Ning"}}}}
            args = (root, root, {"location": "L1"}, [{"cast": ["C1"]}], plan, receipt)
            cards = scene_card_evidence(*args)
            self.assertEqual(cards[0][0]["role"], "character_card")
            self.assertEqual(cards[0][0]["sha256"], receipt["assets"]["character-C1"])
            Image.new("RGB", (16, 16), "red").save(card)
            with self.assertRaisesRegex(ValueError, "differs from the finished render"):
                scene_card_evidence(*args)

    def test_recurring_prop_reference_is_independent_of_location(self):
        plan = {"story": {"style": "3D animation", "props": {
            "P1": {"name": "lantern", "look": "brass, with a red clip"},
        }}}
        first = {"scene": 1, "location": "L1", "cast": [], "transition": "opening",
                 "prop_states": {"P1": {}, "P2": {}}}
        second = {"scene": 2, "location": "L2", "cast": [], "transition": "cut", "prop_states": {"P1": {}}}
        self.assertEqual(recurring_props([first, second]), ["P1"])
        prop = Path("same-lantern.png")
        cards = {"P1": prop}
        a = storyboard_references(plan, first, {"L1": Path("pier.png")}, {}, None, prop_images=cards)
        b = storyboard_references(plan, second, {"L2": Path("shed.png")}, {}, None, prop_images=cards)
        self.assertEqual(a[-1], b[-1])
        self.assertEqual(a[-1][0], prop)
        self.assertIn("physical state taken from the written shot", a[-1][1])
        self.assertIn("red clip", asset_card_prompt(plan, "prop", "P1"))
        neutral = asset_card_prompt(plan, "prop", "P1", neutral_state=True)
        self.assertIn("unpowered resting state", neutral)
        self.assertIn("red clip", neutral)

    def test_carried_prop_can_use_the_previous_closing_frame(self):
        lit = {"owner": "C1", "state": "lit"}
        dark = {"owner": "C1", "state": "dark"}
        current = {"transition": "cut", "prop_states": {"P1": {"start": lit}}}
        cards = {"P1": Path("lantern.png")}
        self.assertEqual(prop_cards_for_cut(current, {"prop_states": {"P1": {"end": lit}}}, cards), {})
        self.assertEqual(prop_cards_for_cut(current, {"prop_states": {"P1": {"end": dark}}}, cards), cards)
        self.assertEqual(prop_cards_for_cut(current, {"prop_states": {"P1": {"start": dark, "end": lit}}}, cards), cards)
        self.assertEqual(prop_cards_for_cut(current, None, cards), cards)

    def test_missing_anchor_judgment_stays_unverified(self):
        targets = [{"id": "style", "kind": "style", "name": "stylized"},
                   {"id": "C1", "kind": "character", "name": "Ning"}]
        output = normalize_findings({"summary": "Only the costume is visible", "findings": [],
                                     "anchor_checks": {"C1": {"status": "match", "evidence": "orange scarf"}}},
                                    1, {1}, targets)
        self.assertEqual([entry["status"] for entry in output["anchor_checks"]], ["unclear", "match"])

    def test_rendered_action_evidence_is_distinct_from_the_plan(self):
        timeline = [{"number": 2, "event": "A gust extinguishes the lantern", "result": "The wick is dark"},
                    {"number": 3, "event": "Ning takes the lantern inside", "result": "The lantern reaches the workbench"}]
        review = normalize_findings({"summary": "The wick is still lit", "findings": [],
                                     "action_checks": {"2": {"status": "missing", "evidence": "Flame is lit at the end"}}},
                                    1, {2, 3}, timeline=timeline)
        self.assertEqual([(row["shot"], row["status"]) for row in review["action_checks"]], [(2, "missing"), (3, "unclear")])

    def test_final_review_requires_a_retake_for_visible_missing_action(self):
        timeline = [{"number": 2, "event": "The lantern goes out", "result": "The wick is dark"}]
        raw = {"summary": "The wick stays lit", "findings": [],
               "action_checks": {"2": {"status": "missing", "evidence": "Flame is visible in the last panel"}}}
        fallback = normalize_findings(raw, 1, {2}, timeline=timeline, require_actions=True)["findings"]
        self.assertEqual([(row["shot"], row["severity"]) for row in fallback], [(2, "major")])
        self.assertIn("The lantern goes out", fallback[0]["change"])
        self.assertEqual(fallback[0]["evidence"], "Flame is visible in the last panel")
        raw["findings"] = [{"shot": 2, "category": "prop", "severity": "major",
                            "evidence": "Flame is visible in the last panel", "change": "Show the flame go out"}]
        result = normalize_findings(raw, 1, {2}, timeline=timeline, require_actions=True)
        self.assertEqual(result["findings"][0]["shot"], 2)

    def test_opening_review_keeps_model_rejection(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            names = ["candidate-1.png", "candidate-2.png"]
            request = {"opening": {"framing": "The unlit lamp rests on the table"},
                       "candidates": [{"file": name} for name in names]}

            def review(query):
                parts = query["messages"][-1]["content"]
                self.assertEqual([part["image"] for part in parts[1:]], [str(root / name) for name in names])
                return {"text": '{"selected":"candidate-2.png","approved":false,"evidence":"Wick is still lit"}'}, {}

            picked, _ = storyboard_choice(root, request, review)
            self.assertEqual(picked["selected"], names[1])
            self.assertFalse(picked["approved"])

    def test_direct_handoff_keeps_the_prop_supported(self):
        shot = {
            "cast": ["C1", "C2"], "props": {"P1": {"before": "C2", "after": "C1", "change": "He passes the lamp"}},
            "seconds": 11, "transition": "cut", "camera": "detail", "framing": "Close-up of the hands",
            "start_state": "Luo carries the lit lamp", "end_state": "Ning holds the lit lamp",
        }
        beat = {"event": "Luo passes the lamp to Ning", "result": shot["end_state"]}
        plan = {"shots": [shot], "story": {"beats": [beat], "cast": {"C1": {"name": "Ning"}, "C2": {"name": "Luo"}},
                                         "props": {"P1": {"name": "lamp"}}}}
        bind_prop_handoffs(plan)
        self.assertEqual(shot["handoff"], {"prop": "P1", "giver": "C2", "receiver": "C1"})
        self.assertIn("both people briefly support", shot["motion"][1]["description"])
        self.assertIn("then Luo withdraws", shot["motion"][2]["description"])
        self.assertEqual(shot["end_state"], "Ning holds the lit lamp")

    def test_intentionally_thrown_prop_keeps_its_approved_choreography(self):
        shot = {"cast": ["C1", "C2"], "props": {"P1": {"before": "C2", "after": "C1", "change": "a toss"}}}
        plan = {"shots": [shot], "story": {"beats": [{"event": "Luo throws the key across the room."}]}}
        bind_prop_handoffs(plan)
        self.assertNotIn("handoff", shot)


if __name__ == "__main__":
    unittest.main()
