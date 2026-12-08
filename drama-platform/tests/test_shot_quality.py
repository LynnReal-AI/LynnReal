import numpy as np
from unittest.mock import patch

from drama.geometry_review import cv2, registered_occupancy
from drama.shot_quality import (accepted_candidate, corroborate_cast, deforming_tiles, exposure_tiles, exposure_views,
                                isolated_backdrop, last_in_set_frame, missing_station, performer_motion, sampled_frames)


def test_diagnostic_frames_cover_opening_drift_and_both_sides_of_an_insert():
    frames = sampled_frames(240, [153, 239])
    assert {0, 6, 16, 30, 48, 72, 149, 157, 169, 239} <= set(frames)
    assert max(frames) == 239


def test_product_frame_and_in_set_close_up_have_different_surrounds():
    card = np.full((180, 320, 3), 223, dtype=np.uint8)
    card[64:143, 74:260] = (45, 85, 55)
    assert isolated_backdrop(card)
    tabletop = np.full_like(card, (70, 112, 160))
    tabletop[64:143, 74:260] = (45, 85, 55)
    assert not isolated_backdrop(tabletop)


def test_spatial_exposure_check_ignores_global_lighting_and_isolates_local_fade():
    rng = np.random.default_rng(31)
    texture = cv2.resize(rng.integers(50, 152, (32, 48), np.uint8), (384, 256))
    reference = np.stack([texture] * 3, axis=-1)
    aligned = {"observed_transform": [[1, 0, 0], [0, 1, 0]]}
    brighter = reference + 20
    assert exposure_tiles(reference, brighter, [], [], aligned) == []
    brighter[64:128, 32:96] += 22
    assert {(1, 2), (2, 2), (1, 3), (2, 3)} <= set(exposure_tiles(reference, brighter, [], [], aligned))
    assert {(1, 2), (2, 2), (1, 3), (2, 3)} <= set(exposure_tiles(brighter, reference, [], [], aligned))


def test_exposure_comparison_uses_the_measured_cut_and_respects_planned_light_changes():
    views = [{"start": 0, "end": 120, "steady": True}, {"start": 120, "end": 240, "steady": False}]
    assert exposure_views([135], views) == [[2, 67, 119, 130]]
    assert exposure_views([165], views) == []


def test_selective_crop_only_requires_visible_stations(monkeypatch):
    import drama.geometry_review as geometry

    frame = np.zeros((180, 320, 3), np.uint8)
    corners = np.array([(x, y) for x in range(30, 310, 25) for y in range(20, 165, 15)], np.float32)
    left, right = [10, 35, 60, 135], [210, 45, 270, 155]
    monkeypatch.setattr(geometry, "static_matches", lambda *_: (corners, corners))
    vacancy = registered_occupancy(frame, frame, [left, right], [right], allow_reframe=True)
    assert [row["status"] for row in vacancy["positions"]] == ["vacant", "occupied"]
    shift = np.array([100, 0], np.float32)
    monkeypatch.setattr(geometry, "static_matches", lambda *_: (corners, corners - shift))
    cropped = registered_occupancy(frame, frame, [left, right], [[110, 45, 170, 155]], allow_reframe=True)
    assert [row["status"] for row in cropped["positions"]] == ["occupied"]


def test_fixed_landmarks_cannot_shift_as_a_local_block():
    landmarks = np.array([(x, y) for x in range(24, 386, 14) for y in range(20, 270, 12)], np.float32)
    moved = landmarks.copy()
    moved[(landmarks[:, 0] < 62) & (landmarks[:, 1] > 80) & (landmarks[:, 1] < 138)] += (18, 5)
    aligned = {"observed_transform": [[1, 0, 0], [0, 1, 0]]}
    assert deforming_tiles((landmarks, landmarks), aligned, (300, 400)) == []
    assert deforming_tiles((landmarks, moved), aligned, (300, 400)) == [(0, 1)]


def test_unreviewed_retry_cannot_replace_an_audited_take_and_bad_tail_is_not_inherited():
    first = {"geometry": {"status": "measured", "faults": ["isolated_insert"], "samples": [
        {"frame": 96}, {"frame": 120, "isolated_insert": True}]}, "reviewed": True, "issues": []}
    second = {"geometry": {"status": "unverified", "faults": []}, "reviewed": False, "issues": []}
    assert accepted_candidate(first, second) is first
    assert last_in_set_frame({"selected": "initial", "initial": first}) == 96
    second["geometry"]["status"] = "measured"
    second["reviewed"] = True
    assert accepted_candidate(first, second) is second


def test_native_inventory_findings_survive_a_general_review(tmp_path):
    from drama.take_review import inspect_take

    duplicate = {"kind": "prop", "seconds": 2, "evidence": "Two boxes at opposite ends of the counter.",
                 "correction": "Keep the single box on the established counter."}
    independent = {"approved": False, "issues": [duplicate], "evidence": duplicate["evidence"]}
    overview = {"approved": True, "issues": [], "evidence": "The actor reaches for the box."}
    request = {"seconds": 4, "images": {"reference-1.png": "set", "frames-1.png": [0, 2]},
               "cast_frames": {"cast-0048.jpg": 2}, "shot": {"action": "Reach for the box.",
               "native_scene_review": {"layout": "one counter", "objects": {"P1": {"name": "box"}}}}}
    with patch("drama.take_review.ask", side_effect=[independent, overview]) as audit:
        review, _ = inspect_take(tmp_path, request, None)
    assert [entry.args[1] for entry in audit.call_args_list] == ["physical inventory", "actual shot review"]
    assert not review["approved"] and review["issues"] == [duplicate]


def test_a_transient_count_drop_is_not_a_confirmed_vacancy():
    dropout = {"wide_count_drop": True}
    assert not missing_station([{}, dropout, dropout, {}])
    assert missing_station([{}, dropout, dropout])
    assert missing_station([{}, {"vacant_station": True}, {"vacant_station": True}, {}])


def test_a_missing_detection_needs_visible_cast_evidence_before_retake():
    geometry = {"status": "measured", "faults": ["vacant_station", "set_motion"]}
    equivalent = corroborate_cast(geometry, [])
    assert equivalent["faults"] == ["set_motion"] and equivalent["suspected_vacancy"]
    assert corroborate_cast(geometry, [{"kind": "cast_count"}]) == geometry


def test_a_prop_attachment_can_be_checked_at_the_next_wide_opening():
    from drama.native_production import carried_prop_changes

    loose, attached = {"state": "on the bench"}, {"state": "installed on the handlebar"}
    detail = {"camera": "detail", "prop_states": {"P1": {"start": loose, "end": attached}}}
    wide = {"camera": "wide", "prop_states": {"P1": {"start": attached, "end": attached}}}
    assert carried_prop_changes(detail, wide) == wide["prop_states"]
    assert carried_prop_changes(detail, {"camera": "wide"}) == {}


def test_unplanned_internal_cut_has_priority_over_cosmetic_observations():
    jump = {"geometry": {"status": "measured", "faults": ["internal_cut"]}, "reviewed": True, "issues": []}
    continuous = {"geometry": {"status": "measured", "faults": ["surface_exposure"]}, "reviewed": True,
                  "issues": [{"kind": "image"}, {"kind": "pace"}]}
    assert accepted_candidate(jump, continuous) is continuous


def test_retake_selection_favors_the_same_set_and_then_the_stronger_performance():
    def candidate(faults, motion):
        return {"geometry": {"status": "measured", "faults": faults,
                             "performer_motion": [{"peak_body_fraction": motion}]},
                "issues": [], "reviewed": True}

    shifted = candidate(["set_motion"], .06)
    frozen = candidate(["frozen_performer"], .001)
    subtle_reaction = candidate(["frozen_performer"], .012)
    assert accepted_candidate(shifted, frozen) is frozen
    assert accepted_candidate(frozen, subtle_reaction) is subtle_reaction


def test_one_detection_can_only_occupy_one_of_four_registered_stations(monkeypatch):
    frame = np.zeros((256, 480, 3), dtype=np.uint8)
    corners = np.array([(x, y) for x in range(24, 460, 24) for y in range(20, 245, 22)], dtype=np.float32)
    four = [[25, 72, 85, 215], [80, 70, 140, 209], [208, 76, 266, 225], [360, 75, 435, 224]]
    monkeypatch.setattr("drama.geometry_review.static_matches", lambda *_: (corners, corners))
    obscured = [[25, 72, 145, 215], *four[2:]]
    measured = registered_occupancy(frame, frame, four, obscured, allow_reframe=True)
    assert measured["status"] == "measured"
    assert sum(item["status"] == "occupied" for item in measured["positions"]) == 3
    assert sum(item["status"] == "occluded" for item in measured["positions"]) == 1
    assert {item["detection"] for item in measured["positions"] if item["status"] == "occupied"} == {0, 1, 2}


def test_motion_review_measures_each_resident_independently():
    rng = np.random.default_rng(45)
    first = rng.integers(0, 255, (200, 360), dtype=np.uint8)
    boxes = [[x, 20, x + 62, 145] for x in (10, 95, 180, 260)]
    frames = {0: first}
    for index, frame in enumerate((16, 32, 48, 64, 80), 1):
        next_frame = first.copy()
        next_frame[:, 259:331] = np.roll(first[:, 259:331], index * 2, axis=1)
        frames[frame] = next_frame
    assert [item["near_static"] for item in performer_motion(frames, boxes)] == [True, True, True, False]


def test_wide_opening_flags_a_visible_actor_cut_off_at_the_top():
    from drama.camera_check import clipped_actor

    image = np.zeros((540, 960, 3), dtype=np.uint8)
    intact = [150, 40, 250, 500]
    cropped = [430, 0, 540, 520]
    assert clipped_actor(image, [intact, cropped], 2)
    assert not clipped_actor(image, [intact, [430, 30, 540, 520]], 2)
    assert not clipped_actor(image, [cropped], 2)


def test_a_registered_crop_is_not_a_verified_alternate_camera():
    from drama.native_production import registered_opening

    decision = {"approved": True, "camera_geometry": {"landmarks": "confirmed", "distinct_view": False}}
    assert registered_opening(decision)
    assert not registered_opening(decision, require_distinct=True)
    decision["camera_geometry"]["distinct_view"] = True
    assert registered_opening(decision, require_distinct=True)
