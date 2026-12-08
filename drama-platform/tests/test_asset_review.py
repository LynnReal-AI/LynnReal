import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from drama.asset_review import ask_about_assets, inspect_assets
from drama.creation import prop_motion_caption
from drama.state import Store, read
from drama.video_worker import request_item


class AssetReviewTests(unittest.TestCase):
    def test_four_cast_and_set_cards_use_bounded_review_batches(self):
        roles = ["character-C1", "character-C2", "character-C3", "character-C4", "location-L1"]
        cards = {key: {"direction": "Use the planned appearance.",
                       "images": [f"{key}-{index}.jpg" for index in range(3)]} for key in roles}
        batches = []

        def complete(query):
            self.assertIn("output_schema", query)
            content = query["messages"][-1]["content"]
            batch = json.loads(content[0]["text"])["cards"]
            batches.append(len(content) - 1)
            return {"text": json.dumps({"assets": {
                key: {"selected": card["images"][0], "approved": True, "evidence": "The chosen view matches the outfit.",
                      "correction": "", "candidate_issues": {name: [] for name in card["images"]}}
                for key, card in batch.items()}})}, {}

        with TemporaryDirectory() as temporary:
            result, _ = inspect_assets(Path(temporary), {"style": "animation", "cards": cards}, complete)
        self.assertEqual(batches, [9, 6])
        self.assertEqual(set(result["assets"]), set(cards))

    def test_counted_part_mismatch_overrides_the_general_visual_approval(self):
        photo = "prop-P1-1.jpg"
        request = {"style": "animation", "cards": {
            "prop-P1": {"direction": "A steel key with exactly two teeth", "images": [photo]}}}
        match = {"status": "match", "evidence": "A steel key is visible"}
        responses = iter([
            {"targets": [{"id": "prop-P1", "fixed_parts": [
                {"part": "blade teeth", "count": 2, "evidence": "exactly two teeth"}]}]},
            {photo: {"object": "key", "body": "flat steel", "parts": "notched blade",
                     "surroundings": "plain backdrop", "part_counts": {"blade teeth": 5}}},
            {"comparisons": [{"image": photo, "physical_geometry": match, "identifying_details": match,
                              "correction": ""}]},
        ])
        with TemporaryDirectory() as temporary:
            result, _ = inspect_assets(Path(temporary), request,
                                       lambda _: ({"text": json.dumps(next(responses))}, {}))
        decision = result["assets"]["prop-P1"]
        self.assertFalse(decision["approved"])
        self.assertIn("count of exactly 2", decision["correction"])

    def test_volumetric_prop_does_not_compare_edges_from_different_views(self):
        photo = "prop-P1-1.jpg"
        request = {"style": "live action", "cards": {
            "prop-P1": {"direction": "A rectangular gift box with a gold ribbon", "images": [photo]}}}
        match = {"status": "match", "evidence": "The described box and ribbon are present"}
        responses = iter([
            {"targets": [{"id": "prop-P1", "flat_outline": False, "straight_edges": 4, "through_openings": 0}]},
            {photo: {"object": "gift box", "body": "rectangular prism", "parts": "gold ribbon",
                     "surroundings": "plain table", "flat_outline": False, "straight_edges": 12,
                     "through_openings": 0}},
            {"comparisons": [{"image": photo, "physical_geometry": match, "identifying_details": match,
                              "correction": ""}]},
        ])
        with TemporaryDirectory() as temporary:
            result, _ = inspect_assets(Path(temporary), request,
                                       lambda _: ({"text": json.dumps(next(responses))}, {}))
        self.assertTrue(result["assets"]["prop-P1"]["approved"])

    def test_a_torn_bag_does_not_inherit_an_unspecified_zero_opening_count(self):
        photo = "prop-P1-1.jpg"
        direction = "A torn paper bag on a wooden counter"
        request = {"style": "live action", "cards": {"prop-P1": {"direction": direction, "images": [photo]}}}
        match = {"status": "match", "evidence": "The paper bag has the specified tear."}
        responses = iter([
            {"targets": [{"id": "prop-P1", "through_openings": 0, "opening_evidence": "A torn paper bag"}]},
            {photo: {"object": "paper bag", "body": "tall hollow bag", "parts": "a tear on the side",
                     "surroundings": "counter", "through_openings": 1}},
            {"comparisons": [{"image": photo, "physical_geometry": match, "identifying_details": match,
                              "correction": ""}]},
        ])
        with TemporaryDirectory() as temporary:
            result, _ = inspect_assets(Path(temporary), request,
                                       lambda _: ({"text": json.dumps(next(responses))}, {}))
        self.assertTrue(result["assets"]["prop-P1"]["approved"])

    def test_pin_is_only_available_with_opening_and_separate_reference(self):
        here = Path("/preview/input.json")
        payload = {
            "mode": "ref2v", "prompt": "Open on the bench", "height": 540, "seconds": 4, "seed": 11,
            "references": [{"kind": "image", "name": "opening.png"}, {"kind": "image", "name": "disk.png"}],
        }
        self.assertNotIn("pin_reference_start", request_item(here, payload))
        pinned = {**payload, "_pin_reference_start": True}
        self.assertTrue(request_item(here, pinned)["pin_reference_start"])
        preview = {**payload, "_preview_reference_edge": 384}
        self.assertEqual(request_item(here, preview)["reference_image_short_edge"], 384)
        pinned_preview = request_item(here, {**preview, "_pin_reference_start": True})
        self.assertEqual(pinned_preview["reference_image_short_edge"], 384)
        self.assertEqual(pinned_preview["native_resolution"], request_item(here, pinned)["native_resolution"])
        self.assertTrue(pinned_preview["pin_reference_start"])
        voice = {"kind": "audio", "name": "speech.wav"}
        dialogue = request_item(here, {**preview, "references": [payload["references"][0], voice]})
        self.assertEqual(dialogue["reference_image_short_edge"], 384)
        self.assertEqual(dialogue["references"][-1]["path"], "/preview/speech.wav")
        with self.assertRaisesRegex(ValueError, "requires images"):
            request_item(here, {**preview, "references": [voice]})
        with self.assertRaisesRegex(ValueError, "requires images"):
            request_item(here, {**preview, "references": [payload["references"][0],
                                                         {"kind": "video", "name": "layout.mp4"}]})
        with self.assertRaisesRegex(ValueError, "opening image and a separate reference"):
            request_item(here, {**pinned, "references": payload["references"][:1]})

        aligned = request_item(here, {**pinned, "mode": "edit", "references": [payload["references"][0],
                              {"kind": "video", "name": "layout.mp4"}, payload["references"][1]]})
        self.assertTrue(aligned["pin_reference_start"])
        self.assertEqual(aligned["mode"], "ref2v")
        self.assertEqual(aligned["aligned_indices"], [1])

    def test_motion_keeps_two_object_references_and_the_original_audio(self):
        caption = ('integrated_multimodal_description: [Shot 1] C4 puts the disk away. '
                   '<d>[Mandarin Chinese] 放好了。</d>\n\n'
                   'overall_soundscape: Soft contact.\n\nnon_diegetic_music: None')
        result = prop_motion_caption(caption, [
            (None, "first frame"), (None, "a blue disk with two notches"), (None, "a red glass triangle"),
        ])
        self.assertIn("<Picture 1> ([Shot 1] first frame): fully_preserved", result)
        self.assertIn("<Picture 3>: reference - a red glass triangle", result)
        self.assertIn("<d>[Mandarin Chinese] 放好了。</d>", result)
        self.assertTrue(result.endswith("overall_soundscape: Soft contact.\n\nnon_diegetic_music: None"))

    def test_art_check_uses_distinct_images_for_each_role_and_candidate(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = Store(root / "state")
            first, second = root / "first.png", root / "second.png"
            Image.new("RGB", (50, 50), "white").save(first)
            Image.new("RGB", (50, 50), "black").save(second)
            cards = {
                "location-L2": ("An empty arched hall with a left doorway", [first]),
                "prop-P7": ("One matte polymer disk with a white notch", [first, second]),
            }
            with patch.object(store, "ready", return_value=True):
                ask_about_assets(store, root, "sample", "hand-drawn", cards, "check", timeout=0)
            record = read(root / "asset-review-check.json")
            folder = store.folder(record["id"])
            request = read(folder / "input.json")
            self.assertEqual(request["cards"]["prop-P7"]["images"], ["prop-P7-1.jpg", "prop-P7-2.jpg"])
            self.assertTrue(all((folder / n).is_file() for n in record["images"]))

            def review(query):
                system, user = query["messages"]
                parts = user["content"]
                first, second = ("prop-P7-1.jpg", "prop-P7-2.jpg")
                if "Read the brief and card descriptions" in system["content"]:
                    return {"text": json.dumps({"targets": [{"id": "prop-P7", "straight_edges": None,
                                                            "through_openings": 0, "opening_evidence": "polymer disk"}]})}, {}
                if "Inventory" in system["content"]:
                    self.assertEqual(len(parts), 2)
                    self.assertNotIn("polymer disk", parts[0]["text"])
                    sample = Path(parts[1]["image"]).name
                    observed = {
                        first: {"object": "bowl", "body": "deep open cup", "parts": "one white notch",
                                "surroundings": "round background graphic", "straight_edges": None,
                                "through_openings": 0},
                        second: {"object": "disk", "body": "flat circular solid", "parts": "one white notch",
                                 "surroundings": "plain surface", "straight_edges": None,
                                 "through_openings": 0},
                    }
                    return {"text": json.dumps(observed[sample])}, {}
                if "Compare the observed reports" in system["content"]:
                    self.assertIsInstance(parts, str)
                    self.assertIn("deep open cup", parts)
                    mark = {"status": "match", "evidence": "one white notch"}
                    return {"text": json.dumps({"comparisons": [
                        {"image": first, "physical_geometry": {"status": "mismatch", "evidence": "cup instead of disk"},
                         "identifying_details": mark, "correction": "Use a flat disk",
                         "straight_edges": None, "through_openings": 0},
                        {"image": second, "physical_geometry": {"status": "match", "evidence": "flat disk"},
                         "identifying_details": mark, "correction": "",
                         "straight_edges": None, "through_openings": 0},
                    ]})}, {}
                self.assertEqual([Path(p["image"]).name for p in parts[1:]], ["location-L2-1.jpg"])
                result = {"assets": {"location-L2": {"selected": "location-L2-1.jpg", "approved": False,
                    "evidence": "No doorway", "correction": "Show the arch and left doorway"}}}
                return {"text": json.dumps(result)}, {}

            output, _ = inspect_assets(folder, request, review)
            self.assertFalse(output["assets"]["location-L2"]["approved"])
            prop = output["assets"]["prop-P7"]
            self.assertTrue(prop["approved"])
            self.assertEqual(prop["selected"], "prop-P7-2.jpg")
            self.assertEqual(prop["candidate_issues"]["prop-P7-1.jpg"], ["cup instead of disk"])
            self.assertEqual(output["observed_objects"]["prop-P7-2.jpg"]["parts"], "one white notch")

            request["cards"] = {"prop-P7": {**request["cards"]["prop-P7"], "images": ["prop-P7-1.jpg"]}}
            def only_bad_candidate(query):
                system, user = query["messages"]
                if "Read the brief and card descriptions" in system["content"]:
                    return {"text": json.dumps({"targets": [{"id": "prop-P7", "straight_edges": None,
                                                            "through_openings": 0, "opening_evidence": "polymer disk"}]})}, {}
                if "Inventory" in system["content"]:
                    return {"text": json.dumps({
                        "object": "ring", "body": "flat loop with a central opening", "parts": "one white notch",
                        "surroundings": "plain surface", "straight_edges": None, "through_openings": 1,
                    })}, {}
                return {"text": json.dumps({"comparisons": [
                    {"image": "prop-P7-1.jpg", "correction": "",
                     "physical_geometry": {"status": "match", "evidence": "flat circle"},
                     "identifying_details": {"status": "match", "evidence": "one white notch"},
                     "straight_edges": None, "through_openings": 0},
                ]})}, {}

            second_review = root / "second-review"
            second_review.mkdir()
            (second_review / "prop-P7-1.jpg").write_bytes((folder / "prop-P7-1.jpg").read_bytes())
            output, _ = inspect_assets(second_review, request, only_bad_candidate)
            self.assertFalse(output["assets"]["prop-P7"]["approved"])
            self.assertIn("0 through openings", output["assets"]["prop-P7"]["correction"])
