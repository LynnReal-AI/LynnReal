from math import cos, radians, sin
import json

import pytest

from drama import worker
from drama.code_video.detailed_author import compile_layout, direction_rows, motion_program
from drama.code_video.scene_program import FPS, Scene
from drama.code_video.service import OPERATION, reporter
from drama.production import recovery_progress, scene_render_version
from drama.state import Store, read, write


def layout(seconds, shots):
    return f"""
scene("A test", {seconds}, "A warm workshop")
mesh("floor", "box", "#aaaaaa", (0,0,-.08), (12,10,.16))
mesh("wall", "box", "#474e56", (0,4,2), (12,.2,4))
mesh("bench", "box", "#a28f66", (1,1,.8), (2,.7,.12))
robot("actor", "artisan in a blue coat", "#335577", "#ddeeff", (0,0,0))
""" + "\n".join(shots)


def test_short_mesh_accepts_one_take():
    source = layout(4, [
        'take("one", 4, (1,-4,1.8), (0,0,.9), 37, "The actor reaches out", ("actor",), purpose="action")'
    ])
    world = compile_layout(source, {"seconds": 4})
    assert world["frames"] == 96 and len(world["shots"]) == 1
    source += '\nkey("actor", 4, (.2,0,0), 0, 80, 0, 0)'
    assert Scene().compile(source)["frames"] == 96
    for seconds in (3, 121):
        with pytest.raises(ValueError):
            Scene().scene("Invalid", seconds, "Test")


def test_layout_accepts_equivalent_numeric_and_camera_literals():
    source = layout(4.0, [
        'prop("bell", "brass bell", "sphere", "#ffaa33", .08, (1,0,.83))',
        'take("shot", 4, (1,-4,1.8), (0,0,.9), 37, "The actor reaches out", '
        '("actor","bell"), "action", "oblique")',
    ])
    world = compile_layout(source, {"seconds": 4})
    assert world["seconds"] == 4 and type(world["seconds"]) is int
    assert world["entities"]["bell"]["size"] == [.08] * 3
    assert world["shots"][0]["purpose"] == "action" and world["shots"][0]["view"] == "oblique"


def test_layout_rejects_a_performer_passing_through_furniture():
    source = layout(4, [
        'take("shot", 4, (1,-4,1.8), (0,0,.9), 37, "The actor reaches out", ("actor",), purpose="action")'
    ])
    source = source.replace('(0,0,0))', '(1,1,0))')
    with pytest.raises(ValueError, match="actor intersects solid mesh bench"):
        compile_layout(source, {"seconds": 4})


def test_two_minutes_compile_on_one_clock():
    cameras = [(0, 14, 8), (-36, 11, 3.9), (58, 12, 2.8), (-27, 40, 3.9),
               (55, 34, 5.9), (0, 61, 2.8), (-66, 15, 7.6)]
    purposes = ["establish", "action", "reaction", "insert", "reveal", "payoff", "exchange"]
    shots = []
    for i in range(24):
        angle, elevation, length = cameras[i % len(cameras)]
        az, el = radians(angle), radians(elevation)
        eye = (length * cos(el) * sin(az), -length * cos(el) * cos(az), .9 + length * sin(el))
        shots.append(f'take("shot{i}", 5, {eye!r}, (0,0,.9), 38, "Actor adjusts position", '
                     f'("actor",), purpose={purposes[i % len(purposes)]!r})')
    world = compile_layout(layout(120, shots), {"seconds": 120})
    assert sum(x["frames"] for x in world["shots"]) == world["frames"] == FPS * 120
    assert [shot["start"] for shot in world["shots"]] == list(range(0, FPS * 120, FPS * 5))


def test_motion_carries_position_over_cut():
    tracks = {"actor": [[0, 0, 0, 0, 0, 0, 0, 0]]}
    beat = 'beat("Bell moves", "Actor steps to bench", "Actor steadies the bell", "actor")\n'
    moved, _ = motion_program(beat + 'key("actor", 2, (.3,0,0), 10,70,0,0)', tracks, 0, 4)
    continued, _ = motion_program(beat + 'key("actor", 1, (.5,0,0), 20,80,0,0)', moved, 4, 4)
    assert moved["actor"][-1] == continued["actor"][2] == [4, .3, 0, 0, 10, 70, 0, 0]


def test_dialogue_and_visual_direction_are_bound_to_existing_take():
    dialogue = 'Li says "Here it is" at 2s.'
    cue = json.dumps({"one": {"visual": "The camera watches the same bench", "audio": dialogue}})
    assert "Here it is" in direction_rows(cue, ["one"])["one"]["audio"]
    with pytest.raises(ValueError):
        direction_rows(cue, ["two"])


def test_custom_style_reaches_author_and_shot_prompt(tmp_path, monkeypatch):
    from drama.code_video import detailed_author
    from drama.code_video.detailed_film import shot_prompt
    from drama.code_video.service import authored_film

    world = {"title": "Bell", "seconds": 4, "look": "A lit room", "entities": {},
             "shots": [{"id": "one", "start": 0, "frames": 96, "action": "The bell rings", "focus": []}]}
    style = "低饱和蓝色的纸片拼贴"
    brief = "A bell rings"
    seen = []

    def author(model, root, direction, profile, report):
        seen.append(direction)
        write(root / "qwen-metrics.json", {"adapter_verified": True})
        return world

    monkeypatch.setattr(detailed_author, "author", author)
    monkeypatch.setattr(detailed_author, "render_direction", lambda model, root, world, direction, report: seen.append(direction))
    plan, _ = authored_film(tmp_path, {"seconds": 4, "prompt": brief,
                                     "style": "custom", "custom_style": style}, None)
    assert all(style in direction for direction in seen)
    assert plan["style"] == "custom"
    assert style in shot_prompt(world, world["shots"][0], style, [], {"result": "The bell stops ringing"}, {})


def test_finish_detects_light_and_dark_pulses():
    import numpy as np
    from drama.code_video.exposure_finish import pulse_correction

    samples = np.full((10, 8, 12), 100., dtype=np.float32)
    samples[5:8] += np.array([14., 8., 4.])[:, None, None]
    bright = pulse_correction(samples, 24)
    dark = pulse_correction(200 - samples, 24)
    assert bright == {19: 14., 20: 8., 21: 4.}
    assert dark == {frame: -value for frame, value in bright.items()}


def test_worker_promotes_mesh_job_without_creating_a_duplicate(tmp_path, monkeypatch):
    store = Store(tmp_path / "state")
    cfg = tmp_path / "config.json"
    write(cfg, {})
    request = {"kind": "llm", "operation": OPERATION, "prompt": "A story", "seconds": 4}
    row = store.new("owner", request, [])
    folder = store.folder(row["id"])
    report = reporter(folder)
    seen = []

    def run(command, environment, log, root, timeout):
        seen.append(command[3])
        if command[3] == "drama.planner":
            write(root / "plan.json", {"title": "A story"})
            report("mesh_direction", 1, 1)
        else:
            assert read(root / "state.json")["kind"] == "video"
            report("mesh_sample", 1, 1)
            (root / "video.mp4").write_bytes(b"test result")

    monkeypatch.setattr(worker, "run_planner", run)
    assert worker.run_job(cfg, {"python": "python"}, store, folder, "llm")
    assert next(store.list())[1]["status"] == "queued"
    assert next(store.list())[1]["kind"] == "video"
    assert worker.run_job(cfg, {"python": "python"}, store, folder, "video")
    complete = list(store.list())
    assert len(complete) == 1 and complete[0][1]["status"] == "done"
    assert complete[0][1]["id"] == row["id"]
    assert seen == ["drama.planner", "drama.code_video.service"]
    highest = recovery_progress(folder)
    report("mesh_guides")
    assert highest == recovery_progress(folder)


def test_configured_agent_harness_uses_latest_production_defaults():
    from drama.models import discover

    harness = discover({"harness": {"root": "path"}})["harness"]
    assert scene_render_version({"continuous_coverage": True, "scene_blocking": True}, harness) == 35
    fallback = discover({"harness": {"root": "path", "native_scene_takes": False}})["harness"]
    assert scene_render_version({"continuous_coverage": True, "scene_blocking": True, "shots": []}, fallback) == 7
