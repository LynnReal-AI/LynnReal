import numpy as np

from drama.seam_exposure import color_change, exposure_filter, flash_offsets, head_curve, surface_offsets


def test_common_surfaces_measure_both_light_and_dark_jumps(monkeypatch):
    points = np.float32([(x, y) for x in range(17, 310, 17) for y in range(15, 185, 17)])
    monkeypatch.setattr("drama.seam_exposure.static_matches", lambda *_: (points, points))
    rng = np.random.default_rng(41)
    reference = rng.integers(55, 175, (192, 320, 3), dtype=np.uint8)
    for adjustment in (-18, 18):
        shifted = (reference.astype(np.int16) + adjustment).astype(np.uint8)
        offset, count = surface_offsets(reference, shifted)
        assert count >= 4
        np.testing.assert_allclose(offset, [-adjustment, 0, 0], atol=.8)


def test_authored_lighting_change_is_not_graded_across_the_cut():
    previous = {"location": "L1", "transition": "opening"}
    after = {"location": "L1", "transition": "cut", "action": "The lamp flickers as the actor turns."}
    assert color_change(previous, after)
    assert not color_change(previous, {**after, "action": "The actor reads the letter."})


def test_filter_grades_only_the_head_and_tail_at_per_frame_cost():
    grade = {"head": [[0, 5, 0, 0], [24, 7, 1, 0]], "steady": [7, 1, 0],
             "tail": [[88, 7, 1, 0], [95, 13, 1, 0]]}
    filters = exposure_filter(grade, 96, "[source]", "[result]")
    assert len([line for line in filters if ",geq=" in line]) == 2
    assert any("start_frame=24:end_frame=88" in line and ",lutyuv=" in line for line in filters)
    assert filters[-1].endswith("setpts=N/(24*TB)[result]")


def test_single_frame_flashes_are_corrected_without_bleeding_into_adjacent_frames():
    rng = np.random.default_rng(18)
    background = rng.integers(54, 190, (216, 384, 3), dtype=np.uint8)
    frames = dict.fromkeys(range(8), background)
    for index, shift in ((1, 17), (3, -15)):
        frames[index] = (background.astype(np.int16) + shift).astype(np.uint8)
    flashes = flash_offsets(frames)
    assert set(flashes) == {1, 3}
    curve = head_curve([], flashes, np.zeros(3))
    assert curve is not None
    offsets = {frame: values[0] for frame, *values in curve["head"]}
    assert [offsets[key] for key in (0, 1, 2, 3, 4, 24)] == [0, -17, 0, 15, 0, 0]
