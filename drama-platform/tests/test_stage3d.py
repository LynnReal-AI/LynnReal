import unittest
from pathlib import Path

from drama.creation import prop_motion_caption
from drama.stage3d import COMPONENTS, asset_components, asset_parts, camera_pose, shared_cut_placements, validate_layout
from drama.stage3d_human import humanoid_parts
from drama.take_review import enforce_cast_inventory, enforce_fixed_view, normalize_review, opening_corrections
from drama.voice_reference import voice_bindings


class StageDirectionTests(unittest.TestCase):
    def test_large_internal_view_change_rejects_a_semantically_approved_take(self):
        accepted = {"approved": True, "evidence": "The actors remain recognizable", "issues": []}
        measured = {"status": "drift", "samples": [], "abrupt_view_changes": [{"seconds": 6.58}]}
        result = enforce_fixed_view(accepted, measured)
        self.assertFalse(result["approved"])
        self.assertEqual(result["issues"][0]["seconds"], 6.58)
        self.assertEqual(result["issues"][0]["kind"], "landmark")

    def test_camera_accepts_overhead_and_rejects_coincident_legacy_pose(self):
        target = [0, -1, .5]
        self.assertEqual(camera_pose({"eye": [0, -1, 1.5], "target": target, "lens": 50}, 2)["eye"],
                         [0, -1, 1.5])
        overhead = camera_pose({"target": target, "distance": 1, "azimuth": 0, "elevation": 90, "lens": 50}, 2)
        for actual, expected in zip(overhead["eye"], (0, -1, 1.5), strict=True):
            self.assertAlmostEqual(actual, expected)
        with self.assertRaisesRegex(ValueError, "at least 0.25"):
            camera_pose({"eye": target, "target": target, "lens": 50}, 2)

    def test_layout_omits_offscreen_character_but_keeps_explicit_cast_identity(self):
        shots = [{"number": 1, "cast": ["C1", "C2"], "props": ["P1"],
                  "dialogue": [{"speaker": "C2", "offscreen": True}]}]
        layout = {"shots": {"1": {
            "cast": {"C1": {"at": [1, 0, 0], "yaw": 45}, "C2": None},
            "props": {"P1": {"at": [1, 0, 1], "yaw": 15}},
            "camera": {"eye": [4, -6, 1.6], "target": [1, 0, 1.5], "lens": 45},
        }}}
        self.assertIsNone(validate_layout(layout, shots)["1"]["cast"]["C2"])
        shots[0]["dialogue"][0]["offscreen"] = False
        with self.assertRaisesRegex(ValueError, "omits"):
            validate_layout(layout, shots)
        layout["shots"]["1"]["cast"]["C2"] = {"at": [1, 0, 0]}
        with self.assertRaisesRegex(ValueError, "two people"):
            validate_layout(layout, shots)

    def test_reverse_angle_reuses_world_positions_from_the_same_moment(self):
        first = {"number": 1, "location": "L1", "cast": ["C1", "C2"], "props": ["P1"],
                 "transition": "opening", "last": "wide-ending"}
        second = {**first, "number": 2, "transition": "cut", "first": "reverse-opening"}
        camera = {"eye": [3, -4, 1.6], "target": [0, 0, 1], "lens": 40}
        left = {"at": [-1, 0, 0], "yaw": 90}
        right = {"at": [1, 0, 0], "yaw": -90}
        held = {"at": [-.3, 0, 1], "yaw": 0}
        closing = {"cast": {"C1": left, "C2": right}, "props": {"P1": held}}
        opening = {"cast": {"C1": right, "C2": None}, "props": {"P1": {**held, "at": [1, 0, 1]}},
                   "camera": {**camera, "eye": [-3, 4, 1.6]}}
        handoffs = shared_cut_placements([first, second])
        raw = {"shots": {"1": {**closing, "camera": camera, "closing": closing}, "2": opening}}
        result = validate_layout(raw, [first, second], handoffs=handoffs)
        self.assertEqual(result["2"]["cast"], {"C1": left, "C2": None})
        self.assertEqual(result["2"]["props"], {"P1": held})
        self.assertEqual(result["2"]["camera"]["eye"], [-3, 4, 1.6])
        self.assertEqual(shared_cut_placements([first, {**second, "location": "L2"}]), {})
        self.assertEqual(shared_cut_placements([first, {**second, "transition": "time_jump"}]), {})

    def test_cut_preserves_an_actor_across_an_offscreen_reverse_angle(self):
        shots = [
            {"number": 1, "location": "L1", "cast": ["C1"], "props": [], "transition": "cut", "last": "listen"},
            {"number": 2, "location": "L1", "cast": ["C2"], "props": [], "transition": "cut",
             "first": "listen", "last": "reply"},
            {"number": 3, "location": "L1", "cast": ["C1"], "props": [], "transition": "cut", "first": "reply"},
        ]
        camera = {"eye": [3, -4, 1.6], "target": [0, 0, 1], "lens": 40}
        original = {"at": [-1, 0, 0], "yaw": 90}
        reverse = {"at": [1, 0, 0], "yaw": -90}
        c1 = {"cast": {"C1": original}, "props": {}}
        c2 = {"cast": {"C2": reverse}, "props": {}}
        raw = {"shots": {"1": {**c1, "camera": camera, "closing": c1},
                         "2": {**c2, "camera": camera, "closing": c2},
                         "3": {"cast": {"C1": reverse}, "props": {}, "camera": camera}}}
        layouts = validate_layout(raw, shots, handoffs=shared_cut_placements(shots))
        self.assertEqual(layouts["3"]["cast"]["C1"], original)
        self.assertEqual(list(layouts["2"]["cast"]), ["C2"])
        # An explicit occlusion at the closing moment must not erase the known position.
        hidden = {**shots[1], "cast": ["C1", "C2"]}
        raw["shots"]["2"]["cast"] = {"C1": None, **c2["cast"]}
        raw["shots"]["2"]["closing"] = {"cast": {"C1": None, **c2["cast"]}, "props": {}}
        shots[1] = hidden
        layouts = validate_layout(raw, shots, handoffs=shared_cut_placements(shots))
        self.assertIsNone(layouts["2"]["closing"]["cast"]["C1"])
        self.assertEqual(layouts["3"]["cast"]["C1"], original)
        raw["shots"]["2"]["cast"]["C1"] = original
        layouts = validate_layout(raw, shots, handoffs=shared_cut_placements(shots))
        self.assertIsNone(layouts["2"]["closing"]["cast"]["C1"])
        self.assertEqual(layouts["3"]["cast"]["C1"], original)

    def test_mesh_spec_rejects_unbounded_geometry(self):
        part = {"shape": "torus", "at": [0, 0, 0], "size": [0.3, .3, .1], "color": "#336699"}
        self.assertEqual(asset_parts({"parts": [part]}, 24)[0]["shape"], "torus")
        part["size"][0] = 0
        with self.assertRaisesRegex(ValueError, "dimensions"):
            asset_parts({"parts": [part]}, 24)

    def test_geometry_rejects_an_echoed_schema_and_duplicate_body_parts(self):
        box = ["box", "#806b56", [0, 0, 0.5], [0.6, 0.4, 1], [0, 0, 0]]
        with self.assertRaisesRegex(ValueError, "root object"):
            asset_parts({"kind": "character", "shape": {"parts": [box]}}, 24, kind="character")
        with self.assertRaisesRegex(ValueError, "distinct body parts"):
            asset_parts({"parts": [box] * 4}, 24, kind="character")

    def test_named_mesh_components_merge_only_identical_parts(self):
        body = {"shape": "box", "at": [0, 0, .2], "size": [.3, .3, .4], "color": "#336699", "rotate": [0, 0, 0]}
        prop = dict.fromkeys(COMPONENTS["prop"])
        self.assertEqual(asset_components({"body": body}, "prop"), [body])
        prop.update(body=body, attachment=body)
        self.assertEqual(asset_components(prop, "prop"), [body])
        prop["attachment"] = {**body, "size": [.015, .02, .04]}
        self.assertEqual(len(asset_components(prop, "prop")), 2)

    def test_humanoid_has_two_sides_and_bounded_height(self):
        author = {"height_m": 1.65, "head_fraction": .13, "shoulder_fraction": .23, "hip_fraction": .21,
                  "leg_fraction": .47, "arm_fraction": .32, "face": "#eabf95", "hair": "#231614",
                  "outerwear": "#2b4d60", "trousers": "#423825", "shoes": "#2d2117",
                  "form": "angular", "hair_length": "shoulder", "headwear": "hood", "garment": "coat"}
        parts = humanoid_parts(author)
        self.assertEqual(sum(part["color"] == author["shoes"] for part in parts), 2)
        self.assertLess(max(part["at"][2] + part["size"][2] / 2 for part in parts), 1.75)
        self.assertGreater(max(part["at"][0] for part in parts), .17)
        self.assertLess(min(part["at"][0] for part in parts), -.17)
        with self.assertRaisesRegex(ValueError, "torso"):
            humanoid_parts({**author, "head_fraction": .28, "leg_fraction": .56})

    def test_voice_references_stay_bound_to_speaker_across_shots(self):
        plan = {"story": {"cast": {"C1": {"name": "Lin"}, "C2": {"name": "Yang"}}}}
        voices = {"C1": Path("one.wav"), "C2": Path("two.wav")}
        tags = {"C1": "S1", "C2": "S2"}
        first = {"seconds": 4, "dialogue": [
            {"speaker": "C2", "text": "看看。", "language": "Chinese", "start": .5, "end": 1.5},
            {"speaker": "C1", "text": "明白。", "language": "Chinese", "start": 2, "end": 3},
        ]}
        binding = voice_bindings(plan, first, voices, tags)
        self.assertEqual([path for path, _ in binding], [voices["C2"], voices["C1"]])
        source = "integrated_multimodal_description: [Shot 1] Action.\n\noverall_soundscape: Dialogue."
        visual = [(Path("opening.png"), "composition"), (Path("person.png"), "identity")]
        caption = prop_motion_caption(source, visual, voices=binding)
        self.assertIn("<Audio 1> is the isolated recording of the voice timbre, accent and cadence of Yang (S2)", caption)
        self.assertIn("<Picture 2>", caption)
        first["dialogue"].reverse()
        first["dialogue"][0].update(start=0, end=1)
        bindings = voice_bindings(plan, first, voices, tags)
        self.assertEqual(bindings[0][0], voices["C1"])
        self.assertIn("Lin (S1)", bindings[0][1])

    def test_only_opening_frame_corruption_requests_a_new_opening(self):
        issues = [
            {"kind": "cast_count", "seconds": 0, "correction": "Remove the duplicate at the opening."},
            {"kind": "identity", "seconds": 1.5, "correction": "Keep the actor's face throughout."},
            {"kind": "cut", "seconds": 0, "correction": "Continue the previous camera movement."},
        ]
        self.assertEqual(opening_corrections({"issues": issues}), ["Remove the duplicate at the opening."])

    def test_reviewer_cannot_promote_a_take_with_a_duplicate(self):
        result = {"approved": False, "evidence": "Two copies of one actor appear.",
                  "issues": [{"kind": "cast_count", "seconds": .75, "evidence": "Three bodies are visible.",
                              "correction": "Keep two actors in frame throughout the action."}]}
        self.assertFalse(normalize_review(result, 4)["approved"])
        with self.assertRaisesRegex(ValueError, "Approve"):
            normalize_review({**result, "approved": True}, 4)

    def test_approved_take_checks_people_inside_the_acting_space(self):
        frame = {"seconds": 1.5, "people": 3, "people_in_acting_space": 1, "evidence": "One actor at the table."}
        passed = {"approved": True, "evidence": "No issue.", "issues": [], "observed_cast": [frame]}
        self.assertEqual(enforce_cast_inventory(passed, ["C1"]), passed)

        frame = {**frame, "people_in_acting_space": 2, "evidence": "An extra person sits across the table."}
        verdict = enforce_cast_inventory({**passed, "observed_cast": [frame]}, ["C1"])
        self.assertFalse(verdict["approved"])
        self.assertEqual(verdict["issues"][0]["kind"], "cast_count")
        self.assertEqual(verdict["issues"][0]["seconds"], 1.5)
        self.assertIn(frame["evidence"], verdict["issues"][0]["evidence"])
