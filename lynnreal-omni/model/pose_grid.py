"""Measure newly visible grid lines in close-up pose footage."""

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

TABLETOP_GRID_LIMIT = 1.18
BOTTOM_BAR_LIMIT = .20
PERSISTENCE_FRAMES = 8


def long_lines(edges, across, length):
    padded = np.pad(edges, ((0, 0), (1, 1), (1, 1)))
    if across == 2:
        nearby = padded[:, :-2, 1:-1] | edges | padded[:, 2:, 1:-1]
    else:
        nearby = padded[:, 1:-1, :-2] | edges | padded[:, 1:-1, 2:]
    runs = sliding_window_view(nearby, length, axis=across).mean(axis=-1)
    return (runs.max(axis=across) > .62).mean(axis=1)


def tabletop_grid_score(luma):
    roi = luma[:, 40:118, 40:183]
    center = roi[:, 1:-1, 1:-1]
    rows = np.abs(center - (roi[:, :-2, 1:-1] + roi[:, 2:, 1:-1]) / 2)
    cols = np.abs(center - (roi[:, 1:-1, :-2] + roi[:, 1:-1, 2:]) / 2)
    # A sleeve or folded paper edge rarely spans much of both axes.
    horizontal = long_lines(rows > 4 / 255, 2, 21)
    vertical = long_lines(cols > 4 / 255, 1, 19)
    return np.minimum(horizontal / .42, vertical / .39)


def bottom_bar_coverage(rgb):
    bottom = rgb[:, -13:]
    red, green, blue = np.moveaxis(bottom[:, -10:], -1, 0)
    blue_pixels = ((blue - red > 38 / 255) & (blue - green > 12 / 255)
                   & (green - red > 12 / 255))
    blue_bar = blue_pixels.mean(axis=2).max(axis=1)
    # A player can also render only a thin neutral or red progress line.
    ridge = np.abs(bottom[:, 1:-1] - (bottom[:, :-2] + bottom[:, 2:]) / 2).max(axis=-1)
    underline = (ridge > 9 / 255).mean(axis=2).max(axis=1)
    return np.maximum(blue_bar, underline * (BOTTOM_BAR_LIMIT / .70))


def persistent_scores(scores):
    if len(scores) < PERSISTENCE_FRAMES:
        return np.empty(0, dtype=float)
    return sliding_window_view(scores, PERSISTENCE_FRAMES).min(axis=1)
