from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from drama.creation import media_hash
from drama.film_review import camera_opening_options, select_storyboard
from drama.state import read, write

try:
    from drama.geometry_review import (
        adjacent_arrival, calibrated_positions, calibrated_view, cv2, np, person_positions, registered_occupancy,
        projected_actor_stations, register_camera_change, set_consensus, shared_view,
    )
    from drama.set_texture import prepare, stabilize_opening
except ImportError:
    cv2 = None


@unittest.skipUnless(cv2 is not None, "OpenCV geometry is unavailable")
class GeometryReviewTests(unittest.TestCase):
    def test_wide_opening_prefers_candidates_registered_to_the_established_view(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            room = cv2.GaussianBlur(np.random.default_rng(39).integers(
                0, 256, (180, 320, 3), dtype=np.uint8), (5, 5), 0)
            reference, shifted, registered = (root / f"{name}.png" for name in ("wide", "shifted", "registered"))
            cv2.imwrite(str(reference), room)
            pan = np.float64([[1, 0, 46], [0, 1, 0]])
            cv2.imwrite(str(shifted), cv2.warpAffine(room, pan, (320, 180)))
            cv2.imwrite(str(registered), room)
            job = root / "job"
            job.mkdir()
            write(job / "state.json", {"id": job.name, "status": "done"})
            write(job / "plan.json", {"selected": "candidate-1.png", "approved": True})
            store = SimpleNamespace(new=Mock(return_value={"id": job.name}), folder=lambda _name: job)
            selected = select_storyboard(store, root, "owner", {"framing": "Return to the wide view"},
                                         [(9, shifted), (1, registered)], [], registered_view=reference)
            self.assertEqual(selected, registered)
            queued = store.new.call_args.args[1]["candidates"]
            self.assertEqual([item["sha256"] for item in queued], [media_hash(registered)])
            record = read(root / "opening-registration.json")
            self.assertEqual([item["status"] for item in record["candidates"]], ["drift", "confirmed"])

    def test_arrival_endpoint_requires_two_distinct_people_near_the_same_station(self):
        start = [150, 30, 330, 520]
        incumbent = [162, 30, 342, 520]
        arrived = [355, 20, 535, 525]
        doorway = [680, 20, 840, 523]
        duplicate = [160, 30, 343, 519]
        self.assertEqual(adjacent_arrival(start, [arrived, incumbent], 960)["status"], "confirmed")
        self.assertEqual(adjacent_arrival(start, [incumbent, doorway], 960)["status"], "drift")
        self.assertEqual(adjacent_arrival(start, [incumbent, duplicate], 960)["status"], "drift")
        self.assertEqual(adjacent_arrival(start, [incumbent], 960)["status"], "unverified")

    def setUp(self):
        self.landmarks = {str(i): point for i, point in enumerate([
            (-2., -1., 0.), (-2., 1., 0.), (2., -1., 0.), (2., 1., 0.),
            (-2., -1., 1.), (-2., 1., 2.), (2., -1., 1.), (2., 1., 2.),
            (0., -.8, .7), (0., .9, 1.5), (-.6, .4, .9), (.6, -.3, 1.2),
        ])}
        self.intrinsics = np.float64([[580, 0, 320], [0, 580, 180], [0, 0, 1]])
        self.eyes = [(0., -6., 2.7), (5., -3., 2.8), (-4., -3., 2.3)]

    def project(self, points, eye):
        eye = np.asarray(eye)
        forward = np.array([0., 0., .9]) - eye
        forward /= np.linalg.norm(forward)
        right = np.cross(forward, [0, 0, 1])
        right /= np.linalg.norm(right)
        rotation = np.array([right, np.cross(forward, right), forward])
        pixels = cv2.projectPoints(np.float64(list(points.values())), cv2.Rodrigues(rotation)[0],
                                   -rotation @ eye, self.intrinsics, None)[0][:, 0]
        return dict(zip(points, pixels, strict=True))

    def test_two_camera_cuts_with_a_fixed_set_and_people(self):
        observations = [self.project(self.landmarks, eye) for eye in self.eyes]
        cameras = [calibrated_view(self.landmarks, pixels, self.intrinsics, 360) for pixels in observations]
        contacts = [self.project({"A": (-1., .1, 0.), "B": (1., .05, 0.)}, eye) for eye in self.eyes]
        for left, right in ((0, 1), (1, 2)):
            result = calibrated_positions(cameras[left], cameras[right], contacts[left], contacts[right])
            self.assertEqual(result["status"], "confirmed")
            self.assertLess(result["people"]["A"]["shift_m"], .001)

    def test_room_change_and_position_swap_do_not_pass_a_camera_cut(self):
        world_edited = {**self.landmarks, "4": (-1.2, -1., 1.), "5": (-1.2, 1., 2.)}
        shifted = calibrated_view(self.landmarks, self.project(world_edited, self.eyes[1]), self.intrinsics, 360,
                                  checkpoints=("4", "5"))
        self.assertEqual(shifted["status"], "drift")
        self.assertEqual(set(shifted["mismatched"]), {"4", "5"})
        left, right = [calibrated_view(self.landmarks, self.project(self.landmarks, eye), self.intrinsics, 360)
                       for eye in self.eyes[:2]]
        a = self.project({"A": (-1., 0., 0.), "B": (1., 0., 0.)}, self.eyes[0])
        b = self.project({"A": (1., 0., 0.), "B": (-1., 0., 0.)}, self.eyes[1])
        self.assertEqual(calibrated_positions(left, right, a, b)["status"], "drift")
        self.assertEqual(calibrated_positions(left, right, a, {"A": b["B"]})["people"]["B"]["status"],
                         "unverified")
        self.assertEqual(calibrated_positions(left, right, {"A": a["A"]}, {"A": b["B"]},
                                              expected_people=["A", "B"])["status"], "unverified")

    def test_new_angle_with_moved_actor_is_removed_before_visual_review(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            reference, displaced, correct = (root / name for name in ("source.png", "shift.png", "correct.png"))
            for path in (reference, displaced, correct):
                path.write_text(path.name)
            bad, good = map(media_hash, (displaced, correct))
            write(root / "opening-camera.json", {
                "input": {"source_sha256": media_hash(reference), "candidates": [bad, good],
                          "stationary_cast_count": 2},
                "observations": [
                    {"candidate_sha256": bad, "distinct_view": True, "actor_stations": {"status": "drift"}},
                    {"candidate_sha256": good, "distinct_view": True, "actor_stations": {"status": "confirmed"}},
                ],
            })
            candidates = [(10, displaced), (1, correct)]
            self.assertEqual(camera_opening_options(
                root, candidates, reference, {"depth_model": "depth", "person_detector": "detector"},
                "python", None, stationary_cast_count=2), [(1, correct)])

    def test_guided_opening_requires_both_camera_and_rendered_set_matches(self):
        from drama import camera_check

        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, guide, good, bad = (root / f"{name}.png" for name in ("source", "guide", "good", "bad"))
            for path in (source, guide, good, bad):
                cv2.imwrite(str(path), np.zeros((120, 160, 3), np.uint8))
            pose = {"status": "confirmed", "distinct_view": True, "angle_degrees": 12.}
            unverified = {"status": "unverified"}
            with (patch.object(camera_check, "opening_depth", return_value=(None, None)),
                  patch.object(camera_check, "person_boxes", return_value=[[], [], [], []]),
                  patch.object(camera_check, "measure_opening", side_effect=[unverified, pose, unverified]),
                  patch.object(camera_check, "shared_view", side_effect=[{"status": "confirmed"}, {"status": "drift"}])):
                clean, changed = camera_check.verify_openings(source, [good, bad], "depth", "detector",
                                                               require_distinct=True, guide=guide)
            self.assertEqual(clean["matcher"], "verified_camera_guide")
            self.assertTrue(clean["distinct_view"])
            self.assertEqual(changed["status"], "unverified")

    def test_station_measurement_uses_the_observed_same_view_transform(self):
        before = np.zeros((360, 640, 3), np.uint8)
        before[120:315, 160:260] = (20, 70, 240)
        original = [[160, 120, 260, 315]]
        shifted = [[199, 120, 299, 315]]
        matrix = np.float32([[1., 0., 39.], [0., 1., 0.]])
        after = cv2.warpAffine(before, matrix, (640, 360))
        camera = {"status": "confirmed", "observed_transform": matrix.tolist()}
        self.assertEqual(projected_actor_stations(before, after, None, None, original, shifted, camera)["status"],
                         "confirmed")
        self.assertEqual(projected_actor_stations(before, before, None, None, original, original, camera)["status"],
                         "drift")

    def test_wide_return_rejects_both_camera_and_actor_drift_without_depth(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            reference = root / "wide.png"
            reference.write_text("wide")
            names = ("wrong_view", "wrong_station", "occluded", "stationary")
            paths = [root / f"{name}.png" for name in names]
            for path in paths:
                path.write_text(path.stem)
            candidates = list(zip((9, 8, 7, 1), paths, strict=True))
            checks = [
                {"status": "drift"},
                {"status": "confirmed", "actor_stations": {"status": "drift"}},
                {"status": "unverified"},
                {"status": "confirmed", "actor_stations": {"status": "confirmed"}},
            ]
            hashes = [media_hash(path) for path in paths]
            report = {"source_sha256": media_hash(reference), "candidates": hashes,
                      "same_camera": True, "stationary_cast_count": 2}
            write(root / "opening-camera.json", {
                "input": report, "observations": [
                    {"candidate_sha256": digest, **evidence} for digest, evidence in zip(hashes, checks, strict=True)
                ],
            })
            self.assertEqual(camera_opening_options(root, candidates, reference, {"person_detector": "detector"},
                                                    "python", None, stationary_cast_count=2, same_camera=True),
                             [(1, paths[-1])])

    def test_independent_checkpoints_are_required_to_confirm_set(self):
        observations = self.project(self.landmarks, self.eyes[1])
        del observations["4"]
        result = calibrated_view(self.landmarks, observations, self.intrinsics, 360, checkpoints=("4", "5"))
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["unobserved_checkpoints"], ["4"])

    def test_three_distinct_views_can_use_different_visible_set_landmarks(self):
        self.landmarks.update({
            "pillar-near": (-.7, -1.3, 1.6), "pillar-far": (.7, 1.3, 1.6),
            "near-corner": (-.6, -1.5, .2), "far-corner": (.6, 1.5, .2),
        })
        masks = ({"0", "2", "7"}, {"1", "5", "6", "8"}, {"3", "4", "9", "11"})
        cast = {"A": (-.65, -.45, 0.), "B": (.6, .3, 0.)}
        views = []
        contacts = []
        for eye, occluded in zip(self.eyes, masks, strict=True):
            observations = {key: pixel for key, pixel in self.project(self.landmarks, eye).items()
                            if key not in occluded}
            views.append(calibrated_view(self.landmarks, observations, self.intrinsics, 360,
                                         checkpoints=("pillar-near", "pillar-far")))
            contacts.append(self.project(cast, eye))
        self.assertTrue(all(view["status"] == "confirmed" for view in views))
        for before, after in ((0, 1), (1, 2)):
            result = calibrated_positions(views[before], views[after], contacts[before], contacts[after],
                                          expected_people=cast)
            self.assertEqual(result["status"], "confirmed")
        shifted = self.project({**cast, "B": (1.4, .3, 0.)}, self.eyes[-1])
        result = calibrated_positions(views[1], views[2], contacts[1], shifted, expected_people=cast)
        self.assertEqual(result["people"]["B"]["status"], "drift")

    def test_an_expected_crop_is_not_a_set_change(self):
        rng = np.random.default_rng(11)
        original = rng.integers(0, 256, (360, 640, 3), dtype=np.uint8)
        original = cv2.GaussianBlur(original, (5, 5), 0)
        crop = cv2.getRotationMatrix2D((320, 180), 0, 1.12)
        other = cv2.warpAffine(original, crop, (640, 360))
        self.assertEqual(shared_view(original, other, crop)["status"], "confirmed")
        self.assertEqual(shared_view(original, other)["status"], "drift")

    def test_camera_change_requires_parallax_on_shared_set_landmarks(self):
        frame = np.zeros((360, 640, 3), np.uint8)
        depth = np.zeros(frame.shape[:2], np.float32)
        pixels = np.float32([(x, y) for y in range(40, 341, 40) for x in range(100, 541, 40)])
        rng = np.random.default_rng(42)
        ranges = rng.uniform(3, 7, len(pixels))
        cols, rows = pixels.astype(int).T
        depth[rows, cols] = ranges
        world = (np.linalg.inv(self.intrinsics) @ np.c_[pixels, np.ones(len(pixels))].T).T * ranges[:, None]
        target, _ = cv2.projectPoints(world, np.array([0., .15, 0.]), np.array([-.75, .02, .03]),
                                      self.intrinsics, None)
        with patch("drama.geometry_review.static_matches", return_value=(pixels, target[:, 0])):
            measured = register_camera_change(frame, frame, depth, self.intrinsics)
        self.assertEqual(measured["status"], "confirmed")
        self.assertTrue(measured["distinct_view"])
        with patch("drama.geometry_review.static_matches", return_value=(pixels, pixels * 1.08 - [25, 14])):
            cropped = register_camera_change(frame, frame, depth, self.intrinsics)
        self.assertFalse(cropped.get("distinct_view", False))

    def test_return_to_the_same_view_measures_an_empty_actor_station(self):
        rng = np.random.default_rng(66)
        room = cv2.GaussianBlur(rng.integers(0, 256, (360, 640, 3), dtype=np.uint8), (5, 5), 0)
        before, after = room.copy(), room.copy()
        original = [100, 90, 200, 315]
        visitor = [430, 100, 540, 325]
        before[90:315, 100:200] = (170, 50, 10)
        after[100:325, 430:540] = (20, 120, 60)
        result = registered_occupancy(before, after, [original], [visitor])
        self.assertEqual(result["registration"]["status"], "confirmed")
        self.assertEqual([row["status"] for row in result["positions"]], ["vacant"])
        after[90:315, 100:200] = (170, 50, 10)
        result = registered_occupancy(before, after, [original], [original, visitor])
        self.assertEqual([row["status"] for row in result["positions"]], ["occupied"])
        self.assertEqual(result["positions"][0]["identity"]["status"], "confirmed")
        after[90:315, 100:200] = (20, 120, 60)
        after[100:325, 430:540] = (170, 50, 10)
        result = registered_occupancy(before, after, [original], [original, visitor])
        self.assertEqual(result["positions"][0]["status"], "occupied")
        self.assertEqual(result["positions"][0]["identity"]["status"], "displaced")

    def test_texture_drift_reduces_static_contrast_and_leaves_people_intact(self):
        rng = np.random.default_rng(17)
        reference = cv2.GaussianBlur(rng.integers(25, 230, (360, 640, 3), dtype=np.uint8), (5, 5), 0)
        blurred = cv2.GaussianBlur(reference, (0, 0), 1.5)
        sharpened = cv2.addWeighted(reference, 2., blurred, -1., 0.)
        box = [230, 60, 355, 323]
        corrected, report = prepare(reference, sharpened, [box], [box], None)
        self.assertTrue(report["applied"])
        self.assertLess(report["prepared_high_band_rms"], report["high_band_rms"])
        self.assertTrue(np.array_equal(corrected[60:323, 230:355], sharpened[60:323, 230:355]))
        self.assertTrue(np.array_equal(corrected[220:], sharpened[220:]))

        expected = cv2.getRotationMatrix2D((320, 180), 0, 1.14)
        other_view = cv2.warpAffine(sharpened, expected, (640, 360))
        unchanged, report = prepare(reference, other_view, [], [], None)
        self.assertFalse(report["applied"])
        self.assertTrue(np.array_equal(unchanged, other_view))

    def test_texture_drift_can_be_local_to_one_wall(self):
        rng = np.random.default_rng(23)
        reference = cv2.GaussianBlur(rng.integers(25, 230, (360, 640, 3), dtype=np.uint8), (5, 5), 0)
        sharpened = cv2.addWeighted(reference, 2.2, cv2.GaussianBlur(reference, (0, 0), 1.5), -1.2, 0.)
        patch = np.s_[36:112, 48:176]
        opening = reference.copy()
        opening[patch] = sharpened[patch]
        corrected, report = prepare(reference, opening, [], [], None)
        self.assertLess(report["high_band_ratio"], 1.20)
        self.assertTrue(report["applied"])
        corrected_error = np.abs(corrected[patch].astype(float) - reference[patch]).mean()
        opening_error = np.abs(opening[patch].astype(float) - reference[patch]).mean()
        self.assertLess(corrected_error, opening_error)
        self.assertTrue(np.array_equal(corrected[:, 250:], opening[:, 250:]))

    def test_texture_anchor_stays_usable_after_an_actor_enters(self):
        rng = np.random.default_rng(29)
        reference = cv2.GaussianBlur(rng.integers(25, 230, (360, 640, 3), dtype=np.uint8), (5, 5), 0)
        opening = cv2.addWeighted(reference, 2., cv2.GaussianBlur(reference, (0, 0), 1.5), -1., 0.)
        anchor_cast = [[220, 40, 310, 330]]
        current_cast = [*anchor_cast, [360, 65, 450, 345]]
        opening[65:345, 360:450] = (23, 66, 120)
        with TemporaryDirectory() as folder, patch("drama.set_texture.person_boxes", return_value=(
                anchor_cast, current_cast)):
            anchor, current, target = (Path(folder) / name for name in ("anchor.png", "current.png", "out.png"))
            cv2.imwrite(str(anchor), reference)
            cv2.imwrite(str(current), opening)
            receipt = stabilize_opening(anchor, current, target, None, None, 2, reference_cast=1)
            self.assertTrue(receipt["applied"])
            corrected = cv2.imread(str(target))
        for x0, y0, x1, y1 in current_cast:
            np.testing.assert_array_equal(corrected[y0:y1, x0:x1], opening[y0:y1, x0:x1])

    def test_pinned_seam_cannot_hide_consistent_drift_in_neighbor_frames(self):
        self.assertEqual(set_consensus([{"status": value} for value in ("confirmed", "drift", "drift")]), "drift")
        self.assertEqual(set_consensus([{"status": value} for value in ("confirmed", "confirmed", "unverified")]),
                         "unverified")

    def test_people_swapping_places_are_matched_by_appearance(self):
        before = np.zeros((360, 640, 3), np.uint8)
        after = np.zeros_like(before)

        def person(frame, x, color):
            frame[120:300, x - 35:x + 35] = color
            return {"box": [x - 35, 120, x + 35, 300], "anchor": [x, 185],
                    "joints": {"left_shoulder": [x - 12, 160], "right_shoulder": [x + 12, 160]}}

        left = [person(before, 180, (0, 0, 255)), person(before, 435, (255, 0, 0))]
        right = [person(after, 180, (255, 0, 0)), person(after, 435, (0, 0, 255))]
        registration = {"status": "confirmed", "observed_transform": [[1., 0., 0.], [0., 1., 0.]]}
        result = person_positions(before, after, left, right, registration, expected_to_stay=2)
        self.assertEqual(result["status"], "drift")
        self.assertEqual([row["after_person"] for row in result["people"]], [1, 0])

    def test_opposite_torso_joint_displacements_do_not_cancel(self):
        frame = np.zeros((360, 640, 3), np.uint8)
        before = {"box": [140, 120, 300, 300], "anchor": [220, 185],
                  "joints": {"left_shoulder": [180, 160], "right_shoulder": [260, 160]}}
        after = {**before, "joints": {"left_shoulder": [205, 160], "right_shoulder": [235, 160]}}
        registration = {"status": "confirmed", "observed_transform": [[1., 0., 0.], [0., 1., 0.]]}
        result = person_positions(frame, frame, [before], [after], registration, expected_to_stay=1)
        self.assertEqual(result["status"], "drift")
        self.assertEqual(result["people"][0]["shift_px"], 25)
