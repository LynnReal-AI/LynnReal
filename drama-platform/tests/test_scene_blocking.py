import pytest

from drama.production import scene_render_version
from drama.scene_blocking import apply_blocking, blocking_direction, location_runs, resolve_blocking


def shot(number, camera, cast, action, *, transition="cut", location="L1"):
    return {"number": number, "camera": camera, "cast": cast, "opening_cast": list(cast), "action": action,
            "transition": transition, "location": location, "dialogue": []}


def row(*events, fixed_set=True, full_view=False):
    return {"events": list(events), "fixed_set": fixed_set, "full_view": full_view}


def event(actor, change, evidence, station=None, pose=None):
    return {"actor": actor, "change": change, "evidence": evidence, "station": station, "pose": pose}


def resident(station, pose="seated"):
    return {"station": station, "pose": pose}


def test_insert_visibility_never_changes_who_is_in_the_room():
    shots = [
        shot(1, "wide", ["A"], "A folds the paper.", transition="opening"),
        shot(2, "detail", ["B"], "B adjusts a lever."),
        shot(3, "wide", ["A"], "A stands up. B stays at the counter."),
        shot(4, "reverse", ["B"], "B reaches for the cup."),
        shot(5, "wide", ["A", "B"], "A leaves through the side door."),
        shot(6, "wide", ["B"], "B sets down the cup."),
    ]
    beginning = {"A": resident("chair by the entrance"), "B": resident("stool beside the counter")}
    raw = {"initial": beginning, "shots": {
        "1": row(full_view=True), "2": row(), "3": row(event("A", "pose", "A stands up", pose="standing"), full_view=True),
        "4": row(), "5": row(event("A", "leave", "A leaves through the side door"), fixed_set=False, full_view=True),
        "6": row(full_view=True),
    }}
    ledger = resolve_blocking(raw, shots, beginning)
    plan = {"shots": shots, "scene_blocking": ledger, "story": {"cast": {"A": {"name": "Tao"}, "B": {"name": "Ning"}}}}
    effective = apply_blocking(plan)["shots"]
    assert [set(s["cast"]) for s in effective] == [{"A", "B"}, {"B"}, {"A", "B"}, {"B"}, {"A", "B"}, {"B"}]
    assert ledger["2"]["after"] == beginning
    assert ledger["4"]["before"]["A"] == resident("chair by the entrance", "standing")
    assert ledger["5"]["before"]["A"]["station"] == "chair by the entrance"
    assert "A" not in ledger["6"]["before"]
    assert "Tao; they remain there outside this view" in blocking_direction(plan, effective[1], opening=True)
    assert "Tao starts at chair by the entrance (standing)" in blocking_direction(plan, effective[4], opening=True)
    assert shots[0]["cast"] == ["A"]


def test_new_place_and_deliberate_empty_wide_remain_valid():
    shots = [
        shot(1, "wide", ["A"], "A washes the cup."),
        shot(2, "wide", [], "The empty hallway stays still."),
        shot(3, "wide", ["B"], "B reads the timetable.", location="L2"),
        shot(4, "wide", ["A"], "A sits on the bench.", transition="time_jump", location="L2"),
    ]
    assert [[s["number"] for s in run] for run in location_runs(shots)] == [[1, 2], [3], [4]]
    ledger = resolve_blocking({"initial": {"A": resident("kitchen sink", "standing")},
                               "shots": {"1": row(full_view=True), "2": row()}}, shots[:2], ["A"])
    assert apply_blocking({"shots": shots, "scene_blocking": ledger})["shots"][1]["cast"] == []


def test_moves_need_visible_action_and_revealed_people_already_have_stations():
    opening = shot(1, "wide", ["A"], "A looks toward the counter.")
    insert = shot(2, "reverse", ["B"], "B looks back.")
    initial = {"A": resident("bench"), "B": None}
    with pytest.raises(ValueError, match="quote"):
        resolve_blocking({"initial": initial, "shots": {"1": row(event("A", "move", "walks away", "door"))}},
                         [opening], initial)
    travel = {**opening, "action": "A walks to the entrance."}
    with pytest.raises(ValueError, match="Shot 1: give A a destination station"):
        resolve_blocking({"initial": initial, "shots": {"1": row(event("A", "move", travel["action"]))}},
                         [travel], initial)
    with pytest.raises(ValueError, match="already occupy"):
        resolve_blocking({"initial": initial, "shots": {"1": row(), "2": row()}}, [opening, insert], initial)


def test_plate_does_not_modify_actor_or_lower_acting_space(monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from drama.set_texture import build_static_plate

    opening = np.full((180, 320, 3), 90, dtype=np.uint8)
    ref = np.full_like(opening, 110)
    box = [120., 40., 200., 155.]
    mask = np.full(opening.shape[:2], 255, dtype=np.uint8)
    mask[104:] = 0

    def aligned(*args):
        return {"status": "confirmed"}, mask.copy(), ref

    monkeypatch.setattr("drama.set_texture.surface_mask", aligned)
    plate, matte, evidence = build_static_plate(ref, opening, [], [box])
    assert evidence["status"] == "confirmed"
    assert np.all(matte[40:155, 120:200] == 0)
    assert np.array_equal(plate[104:], opening[104:])
    assert np.any(plate[:75] != opening[:75])


def test_missing_person_needs_two_registered_observations_to_trigger_retake(monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from drama.native_continuity import compare_station_samples

    frame = np.zeros((180, 320, 3), dtype=np.uint8)
    frames = [frame] * 4
    two = [[10, 45, 70, 155], [190, 50, 252, 156]]
    one = two[:1]
    monkeypatch.setattr("drama.native_continuity.shared_view", lambda *_, **__: {"status": "confirmed"})
    monkeypatch.setattr("drama.native_continuity.projected_actor_stations", lambda *args: {"status": "confirmed"})
    assert compare_station_samples(frames, [two, one, two, one], 2)["faults"] == {"cast_changed": 2}
    assert compare_station_samples(frames, [two, one, two, two], 2)["status"] == "unverified"
    assert compare_station_samples(frames, [one] * 4, 2)["status"] == "unverified"


def test_storyboards_without_blocking_keep_the_same_renderer_version():
    plan = {"continuous_coverage": True}
    harness = {key: True for key in ("native_scene_takes", "native_verified_cut_positions",
                                    "native_joint_prop_actions", "native_contact_direction")}
    assert scene_render_version(plan, harness) == 29
    assert scene_render_version({**plan, "scene_blocking": {"1": {"before": {}}}}, harness) == 35


def test_four_residents_keep_their_stations_through_fallback_and_wide_return():
    from drama.native_production import master_coverage_shot

    shots = [shot(1, "wide", ["A", "B", "C", "D"], "A looks at the paper.", transition="opening"),
             shot(2, "detail", ["A"], "A folds the paper."),
             shot(3, "wide", ["A"], "B deliberately stays motionless. C and D look at A.")]
    beginning = {key: resident(station) for key, station in
                 zip("ABCD", ("counter", "bench", "door", "window"), strict=True)}
    raw = {"initial": beginning, "shots": {"1": row(full_view=True), "2": row(), "3": row(full_view=True)}}
    ledger = resolve_blocking(raw, shots, beginning)
    wide, insert, returned = apply_blocking({"shots": shots, "scene_blocking": ledger})["shots"]
    fallback = master_coverage_shot(insert, wide)
    assert fallback["cast"] == ["A", "B", "C", "D"]
    assert fallback["scene_blocking"]["full_view"]
    assert fallback["action"] == insert["action"]
    assert set(master_coverage_shot(returned, fallback)["opening_cast"]) == set(beginning)
    assert master_coverage_shot(returned, insert) is None


def test_earlier_wide_is_a_station_witness_across_an_insert(tmp_path):
    from drama.native_production import station_witness

    shots = [
        shot(1, "wide", ["A", "B"], "They stay by the counter.", transition="opening"),
        shot(2, "detail", ["A"], "A folds the fabric."),
        shot(3, "reaction", ["B", "A"], "Both look up."),
    ]
    beginning = {"A": resident("chair beside the entrance"), "B": resident("stool at the counter")}
    ledger = resolve_blocking({"initial": beginning, "shots": {str(i): row() for i in (1, 2, 3)}}, shots, beginning)
    plan = apply_blocking({"shots": shots, "scene_blocking": ledger, "continuous_coverage": True})
    anchor = tmp_path / "shot01" / "storyboard.png"
    anchor.parent.mkdir()
    anchor.touch()
    assert station_witness("ffmpeg", plan, plan["shots"][2], tmp_path, tmp_path, [], tmp_path / "witness.png") == anchor
    plan["shots"][2]["transition"] = "time_jump"
    assert station_witness("ffmpeg", plan, plan["shots"][2], tmp_path, tmp_path, [], tmp_path / "witness.png") is None


def test_offscreen_voice_does_not_add_an_actor_to_the_wide_image():
    first = shot(1, "wide", ["A", "B"], "A listens.")
    first["dialogue"] = [{"speaker": "B", "offscreen": True}]
    ledger = resolve_blocking({"initial": {"A": resident("chair"), "B": None},
                               "shots": {"1": row(full_view=True)}}, [first], ["A", "B"])
    result = apply_blocking({"shots": [first], "scene_blocking": ledger})["shots"][0]
    assert result["cast"] == result["opening_cast"] == ["A"]
    assert result["dialogue"] == first["dialogue"]


def test_entering_the_crop_does_not_relocate_a_resident():
    first = shot(1, "wide", ["A", "B"], "A arrives at the table from the hall.")
    first["opening_cast"] = ["B"]
    second = shot(2, "detail", ["B"], "B enters from screen right and straightens the ribbon.")
    initial = {"A": None, "B": resident("seat by the sewing desk")}
    raw = {"initial": initial, "shots": {
        "1": row(event("A", "enter", "A arrives at the table from the hall", "table", "standing"), full_view=True),
        "2": row(event("B", "enter", "B enters from screen right", "door", "standing")),
    }}
    ledger = resolve_blocking(raw, [first, second], initial)
    assert ledger["1"]["after"]["A"] == resident("table", "standing")
    assert ledger["2"]["after"]["B"] == initial["B"]
    assert ledger["2"]["events"] == []



def test_actor_exit_from_frame_does_not_become_departure():
    scene = shot(1, "detail", ["A"], "A moves out of frame to retrieve the thread.")
    initial = {"A": resident("end of the sewing desk", "standing")}
    raw = {"initial": initial, "shots": {"1": row(event("A", "leave", "A moves out of frame"))}}
    ledger = resolve_blocking(raw, [scene], initial)
    assert ledger["1"]["after"] == initial


def test_retake_promotes_verified_take_and_uses_frozen_result(tmp_path, monkeypatch):
    from pathlib import Path
    from drama.native_production import sample_checked_wide
    from drama.state import read, write

    runs = []

    def sample(work, seconds, caption, seed, **kwargs):
        runs.append(work.name)
        write(work / "input.json", {"references": []})
        write(work / "metrics.json", {"frames": seconds * 24})
        (work / "video.mp4").write_bytes(work.name.encode())
        return work / "video.mp4"

    def audit(command, **kwargs):
        target = Path(command[-1])
        status = "drift" if target.parent.name == "first-take" else "confirmed"
        write(target, {"status": status})

    monkeypatch.setattr("drama.native_production.subprocess.run", audit)
    params = {"ffmpeg": "ffmpeg", "detector": "detector", "actor_count": 2, "python": "python"}
    outcome = sample_checked_wide(sample, tmp_path, 4, "stay near the door", 3, **params)
    assert outcome.read_bytes() == b"continuity-retake"
    assert read(tmp_path / "motion-continuity.json")["selected"] == "continuity-retake"
    assert sample_checked_wide(sample, tmp_path, 4, "stay near the door", 3, **params) == outcome
    assert runs == ["first-take", "continuity-retake"]


def test_literal_exit_and_door_motion_override_mistyped_events():
    camera = shot(1, "wide", ["A", "B"], "A opens the back door and exits.")
    camera["motion"] = [{"description": "The back door closes. B remains seated."}]
    starting = {"A": resident("back door", "standing"), "B": resident("window seat")}
    raw = {"initial": starting, "shots": {"1": row(
        event("A", "pose", "A opens the back door and exits", pose="standing"),
        event("A", "pose", "The back door closes. B remains seated", pose="standing"),
        full_view=True,
    )}}
    outcome = resolve_blocking(raw, [camera], starting)["1"]
    assert outcome["after"] == {"B": starting["B"]}
    assert [item["change"] for item in outcome["events"]] == ["leave"]
    assert outcome["fixed_set"] is False


def test_camera_coverage_changes_get_separate_checked_openings():
    from drama.native_production import scene_take_runs

    first = shot(1, "wide", ["A"], "A rests a cup on the table.", transition="opening")
    detail = shot(2, "detail", ["A"], "A turns the cup.")
    returned = shot(3, "wide", ["A"], "A lifts the cup.")
    stages = ("cup in hand", "cup on table", "cup tilted", "cup in hand")
    for i, item in enumerate((first, detail, returned)):
        item["seconds"] = 4
        item["prop_states"] = {"P1": {"start": {"owner": "A", "state": stages[i]},
                                      "end": {"owner": "A", "state": stages[i + 1]}}}
    plan = {"shots": [first, detail, returned], "continuous_coverage": True}
    assert [len(take) for _, take, _ in scene_take_runs(plan, prefer_action_boundaries=True)[0]] == [3]
    first["scene_blocking"] = returned["scene_blocking"] = {"full_view": True}
    detail["scene_blocking"] = {"full_view": False}
    assert [len(take) for _, take, _ in scene_take_runs(plan, prefer_action_boundaries=True)[0]] == [1, 1, 1]
