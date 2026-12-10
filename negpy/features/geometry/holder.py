"""Film-holder awareness for Auto Crop: the picture's own tilt, and the holder blocks left inside a crop.

A holder is opaque, so on a negative scan it reads near the sensor's black level and prints as
solid white. Two things follow that the film-box detector does not handle:

* Film sits in a holder slightly askew. The holder's edges are straight on the scan, so a tilt
  read from the film box (the holder's opening) is zero while the picture leans. The picture
  tilt is read here from the frame line instead, the step from the bright film base down to the
  picture, which the holder never shares.
* Once the picture is squared, the holder's straight edge leans the other way and its corners
  show as white wedges along the crop. Clips and tabs show as white blocks. Both are cut by
  peeling the crop's edges inward until no opaque region that reaches the scan's border is
  left inside it.

Everything here reads detection luminance (light bed near 1.0, see logic._detection_luma) and
works in its pixel space. numpy only.
"""

from __future__ import annotations

import math

import numpy as np

from negpy.domain.types import ROI

# Holder plastic and metal pass no light: below this a pixel is holder (or the densest highlight
# a negative can carry, which border connectivity tells apart). A scanner's dark noise and flare
# lift it, so the level is read per scan from the holder itself where one touches the border,
# between these bounds.
HOLDER_LEVEL = 0.03
_MAX_HOLDER_LEVEL = 0.08
# Border pixels darker than this are candidate holder when reading its level.
_HOLDER_PROBE = 0.1
# The level sits this far above the holder's typical reading, to take in its noise.
_HOLDER_HEADROOM = 1.6
# A frame-line step must fall at least this far, in detection luminance, over EDGE_SPAN pixels.
_MIN_EDGE_STEP = 0.12
_EDGE_SPAN = 2
# Each side's frame line is searched in this outer fraction of the box.
_SEARCH_BAND = 0.3
# Columns (or rows) this close to a box corner can hold the neighbouring side's line.
_CORNER_SKIP = 0.06
# A fitted line must explain this share of its side's columns within _INLIER_PX pixels.
_MIN_INLIERS = 0.6
_INLIER_PX = 2.0
# Two sides whose tilts differ by more than this are not reading the same frame.
_SIDE_AGREEMENT = 0.35
# Tilts above this are a frame put in sideways or a bent edge, not a holder tilt.
_MAX_TILT = 8.0
# A peeled edge moves at most this share of its side; past it the "block" is picture.
_MAX_PEEL = 0.12
# A peeled edge steps this many detection pixels past the last holder line. The holder's edge
# is soft at full resolution and the crop is scaled up from here, so landing on it leaves a
# faint white line.
_PEEL_MARGIN = 2


def _box_blur_1d(values: np.ndarray, radius: int, axis: int) -> np.ndarray:
    if radius <= 0:
        return values
    kernel = np.ones(2 * radius + 1, dtype=np.float32) / (2 * radius + 1)
    return np.apply_along_axis(lambda v: np.convolve(v, kernel, mode="same"), axis, values)


def _edge_points(band: np.ndarray, holder: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per column of *band* (rows run from the film's outer edge inward), the row where the
    luminance falls hardest from film base into the picture. Columns with no such fall, or whose
    fall starts on holder, give no point."""
    rows, cols = band.shape
    if rows <= 2 * _EDGE_SPAN + 1 or cols < 8:
        return np.empty(0), np.empty(0)
    smooth = _box_blur_1d(band, 2, axis=1)
    step = smooth[2 * _EDGE_SPAN :, :] - smooth[: -2 * _EDGE_SPAN, :]
    row = np.argmin(step, axis=0)
    depth = step[row, np.arange(cols)]
    above = holder[np.clip(row, 0, rows - 1), np.arange(cols)]
    ok = (depth <= -_MIN_EDGE_STEP) & ~above
    skip = int(round(cols * _CORNER_SKIP))
    ok[:skip] = False
    ok[cols - skip :] = False
    xs = np.nonzero(ok)[0]
    # The fall spans 2 * _EDGE_SPAN rows, and texture next to the edge moves the hardest step
    # anywhere inside it. Where the profile crosses the midpoint of its fall is the edge itself.
    window = np.stack([smooth[row[xs] + k, xs] for k in range(2 * _EDGE_SPAN + 1)])
    mid = (window[0] + window[-1]) / 2.0
    below = window < mid[None, :]
    first = np.argmax(below, axis=0)
    first = np.clip(first, 1, 2 * _EDGE_SPAN)
    hi = window[first - 1, np.arange(xs.size)]
    lo = window[first, np.arange(xs.size)]
    frac = np.where(hi - lo > 1e-6, (hi - mid) / np.maximum(hi - lo, 1e-6), 0.5)
    ys = row[xs].astype(np.float64) + first - 1 + frac
    return xs.astype(np.float64), ys


def _robust_slope(xs: np.ndarray, ys: np.ndarray, span: int) -> float | None:
    """Theil-Sen slope of (xs, ys) when the line explains most of the side, else None."""
    fit = _robust_line(xs, ys, span)
    return None if fit is None else fit[0]


def _robust_line(xs: np.ndarray, ys: np.ndarray, span: int, inlier_px: float = _INLIER_PX) -> tuple[float, np.ndarray] | None:
    """(slope, inlier ys) of a Theil-Sen line through (xs, ys) when it explains most of the
    side, else None."""
    if xs.size < max(12, span * 0.3):
        return None
    order = np.argsort(xs)
    xs, ys = xs[order], ys[order]
    # Pairs half the side apart: their slopes are long baselines, robust to a step in the edge.
    half = xs.size // 2
    dx = xs[half:] - xs[: xs.size - half]
    dy = ys[half:] - ys[: ys.size - half]
    keep = dx > 0
    if not keep.any():
        return None
    slope = float(np.median(dy[keep] / dx[keep]))
    intercept = float(np.median(ys - slope * xs))
    inliers = np.abs(ys - (intercept + slope * xs)) <= inlier_px
    if inliers.mean() < _MIN_INLIERS or (xs[inliers].max() - xs[inliers].min()) < span * 0.4:
        return None
    # Refit on the inliers alone.
    xi, yi = xs[inliers], ys[inliers]
    return float(np.polyfit(xi, yi, 1)[0]), yi


def picture_tilt(lum: np.ndarray, roi: ROI) -> float | None:
    """The picture's tilt inside the film box *roi*, in degrees, as the correction that squares it
    (the sign apply_fine_rotation takes), or None when no two frame lines agree.

    Each side's frame line is the hardest fall from bright film base into the picture within
    the outer _SEARCH_BAND of the box. A side reads only where the fall does not start on holder.
    """
    y1, y2, x1, x2 = (int(v) for v in roi)
    sub = np.asarray(lum[y1:y2, x1:x2], dtype=np.float32)
    h, w = sub.shape[:2]
    if h < 40 or w < 40:
        return None
    holder = sub < (holder_level(lum) or HOLDER_LEVEL)
    bh, bw = max(8, int(h * _SEARCH_BAND)), max(8, int(w * _SEARCH_BAND))

    angles: list[float] = []
    for band, mask, span, _extent, sign in _side_bands(sub, holder, bh, bw).values():
        xs, ys = _edge_points(band, mask)
        slope = _robust_slope(xs, ys, span)
        if slope is not None:
            angles.append(sign * math.degrees(math.atan(slope)))
    if not angles:
        return None
    angles.sort()
    median = float(np.median(angles))
    agreeing = [a for a in angles if abs(a - median) <= _SIDE_AGREEMENT]
    if len(agreeing) < 2:
        return None
    tilt = float(np.mean(agreeing))
    if abs(tilt) > _MAX_TILT:
        return None
    return tilt


# Side order of frame_line_border, matching logic.BORDER_SIDES.
_SIDES = ("top", "bottom", "left", "right")
# The frame line's depth is read at this percentile of its points, toward the deep end: a
# straight crop must clear a frame line that bows with film curl.
_DEPTH_PERCENTILE = 90
# Film curl bows a frame line by a few pixels from end to end, which a 2 px tolerance reads as no
# line at all; for its depth, points this far off the line (a share of the side) still count.
_BOW_SHARE = 0.006


def _side_bands(sub: np.ndarray, holder: np.ndarray, bh: int, bw: int) -> dict[str, tuple[np.ndarray, np.ndarray, int, int, float]]:
    """Per side: (band, its holder mask, span along the side, box extent across it, the sign
    that turns a slope read in the band's own frame into the image's angle). Bottom and right
    bands run reversed, from the box edge inward."""
    h, w = sub.shape[:2]
    return {
        "top": (sub[:bh, :], holder[:bh, :], w, h, 1.0),
        "bottom": (sub[::-1, :][:bh, :], holder[::-1, :][:bh, :], w, h, -1.0),
        "left": (sub.T[:bw, :], holder.T[:bw, :], h, w, -1.0),
        "right": (sub.T[::-1, :][:bw, :], holder.T[::-1, :][:bw, :], h, w, 1.0),
    }


def frame_line_border(lum: np.ndarray, roi: ROI) -> tuple[float, ...]:
    """Per side (top, bottom, left, right), how far the picture's frame line sits inside the
    film box *roi*, as a fraction of the box across that side; NaN where no straight frame line
    runs along most of the side. Read on the deskewed canvas.

    The border walk measures the rebate by its brightness against the bed, and a rebate that
    reads well below the bed (a camera scan's clear base under a dimmer light) slips past it.
    The frame line is the fall from that base into the picture, wherever the base sits."""
    y1, y2, x1, x2 = (int(v) for v in roi)
    sub = np.asarray(lum[y1:y2, x1:x2], dtype=np.float32)
    h, w = sub.shape[:2]
    if h < 40 or w < 40:
        return (float("nan"),) * len(_SIDES)
    holder = sub < (holder_level(lum) or HOLDER_LEVEL)
    bands = _side_bands(sub, holder, max(8, int(h * _SEARCH_BAND)), max(8, int(w * _SEARCH_BAND)))
    out: list[float] = []
    for side in _SIDES:
        band, mask, span, extent, _sign = bands[side]
        fit = _robust_line(*_edge_points(band, mask), span, max(_INLIER_PX, span * _BOW_SHARE))
        if fit is None:
            out.append(float("nan"))
            continue
        depth = float(np.percentile(fit[1], _DEPTH_PERCENTILE)) + 1.0
        out.append(depth / extent)
    return tuple(out)


def frame_line_fits(lum: np.ndarray, roi: ROI) -> tuple[tuple[float, float] | None, ...]:
    """Per side (top, bottom, left, right), the picture's frame line inside the film box *roi*
    as (slope, depth at the side's start): depth in pixels inward from that box edge, along the
    side in pixels from the box's top or left. None where no straight frame line runs along
    most of the side. A lean the crop keeps shows as a slope here."""
    y1, y2, x1, x2 = (int(v) for v in roi)
    sub = np.asarray(lum[y1:y2, x1:x2], dtype=np.float32)
    h, w = sub.shape[:2]
    if h < 40 or w < 40:
        return (None,) * len(_SIDES)
    holder = sub < (holder_level(lum) or HOLDER_LEVEL)
    bands = _side_bands(sub, holder, max(8, int(h * _SEARCH_BAND)), max(8, int(w * _SEARCH_BAND)))
    out: list[tuple[float, float] | None] = []
    for side in _SIDES:
        band, mask, span, _extent, _sign = bands[side]
        xs, ys = _edge_points(band, mask)
        fit = _robust_line(xs, ys, span, max(_INLIER_PX, span * _BOW_SHARE))
        if fit is None:
            out.append(None)
            continue
        slope = fit[0]
        line = np.median(ys - slope * xs)
        near = np.abs(ys - (line + slope * xs)) <= max(_INLIER_PX, span * _BOW_SHARE)
        out.append((slope, float(np.median(ys[near] - slope * xs[near]))))
    return tuple(out)


# A pixel within this of the clear base's level reads as base: the rebate is one flat plateau,
# and a negative's picture never reads brighter than its own base.
_BASE_TOL = 0.035
# A boundary line is rebate while at least this share of it reads as base...
_REBATE_LINE = 0.5
# ...and the walk carries on past it while this share still does, through the ragged run where a
# bowed or tilted frame edge crosses the lines, for at most _REBATE_TAIL of the box.
_REBATE_TAIL_SHARE = 0.25
_REBATE_TAIL = 0.006
# The ramp from holder up to base at the box edge, which the walk steps over, and its deepest
# allowed reach as a share of the box.
_RAMP = 0.03
_MAX_REBATE = 0.08


def plateau_border(lum: np.ndarray, roi: ROI) -> tuple[float, ...]:
    """Per side (top, bottom, left, right), how deep the clear rebate runs inside the film box
    *roi*, as a fraction of the box across that side. Read where the frame line is too faint to
    find: a camera scan's rebate is one flat plateau at the base level, and the picture's thin
    shadows sit only a little under it, which no edge detector separates but a level test does.

    Lines are walked inward from each box edge, stepping over holder and the ramp up to the base,
    while at least half of each line reads as base."""
    y1, y2, x1, x2 = (int(v) for v in roi)
    sub = np.asarray(lum[y1:y2, x1:x2], dtype=np.float32)
    h, w = sub.shape[:2]
    if h < 40 or w < 40:
        return (float("nan"),) * len(_SIDES)
    level = (holder_level(lum) or HOLDER_LEVEL) * 2.0
    opaque = sub < level
    d = max(3, int(min(h, w) * 0.04))
    ring = np.concatenate([sub[:d].ravel(), sub[-d:].ravel(), sub[:, :d].ravel(), sub[:, -d:].ravel()])
    ring = ring[ring >= level]
    if ring.size == 0:
        return (float("nan"),) * len(_SIDES)
    base = float(np.percentile(ring, 75)) - _BASE_TOL
    sides = {
        "top": (sub, opaque, h),
        "bottom": (sub[::-1], opaque[::-1], h),
        "left": (sub.T, opaque.T, w),
        "right": (sub.T[::-1], opaque.T[::-1], w),
    }
    out: list[float] = []
    for side in _SIDES:
        lines, holes, extent = sides[side]
        cap = int(extent * _MAX_REBATE)
        depth, seen = 0, False
        for i in range(cap):
            keep = ~holes[i]
            if keep.sum() < 0.3 * keep.size:
                depth = i + 1  # holder across most of the line
                continue
            share = float((lines[i][keep] >= base).mean())
            if share >= _REBATE_LINE:
                depth, seen = i + 1, True
            elif not seen and i < extent * _RAMP:
                depth = i + 1  # the ramp from holder up to base
            else:
                break
        tail = depth
        while seen and tail < min(cap, depth + int(extent * _REBATE_TAIL)):
            keep = ~holes[tail]
            if keep.sum() and float((lines[tail][keep] >= base).mean()) < _REBATE_TAIL_SHARE:
                break
            tail += 1
        out.append(tail / extent if seen else float("nan"))
    return tuple(out)


def holder_level(lum: np.ndarray) -> float | None:
    """The luminance below which this scan's holder lies, or None when nothing opaque touches the
    scan's border (no holder in shot)."""
    lum = np.asarray(lum, dtype=np.float32)
    ring = np.concatenate([lum[0, :], lum[-1, :], lum[:, 0], lum[:, -1]])
    dark = ring[ring < _HOLDER_PROBE]
    # A few dark pixels are noise or a dust speck, not a holder edge.
    if dark.size < max(8, ring.size * 0.02):
        return None
    return float(np.clip(np.median(dark) * _HOLDER_HEADROOM, HOLDER_LEVEL, _MAX_HOLDER_LEVEL))


def border_holder(lum: np.ndarray) -> np.ndarray:
    """Opaque pixels connected to the scan's border: the holder, and any clip or tab on it.

    Dense highlights inside the picture read as dark as holder on a negative, but the bright
    film base around the picture keeps them apart from the border, so they are left out."""
    level = holder_level(lum)
    if level is None:
        return np.zeros(np.shape(lum)[:2], dtype=bool)
    opaque = np.asarray(lum, dtype=np.float32) < level
    seen = np.zeros_like(opaque)
    seen[0, :] = opaque[0, :]
    seen[-1, :] = opaque[-1, :]
    seen[:, 0] = opaque[:, 0]
    seen[:, -1] = opaque[:, -1]
    # Grow inside the opaque mask until it stops: a 4-connected flood fill by shifts.
    for _ in range(max(opaque.shape) * 2):
        grown = seen.copy()
        grown[1:, :] |= seen[:-1, :]
        grown[:-1, :] |= seen[1:, :]
        grown[:, 1:] |= seen[:, :-1]
        grown[:, :-1] |= seen[:, 1:]
        grown &= opaque
        if np.array_equal(grown, seen):
            break
        seen = grown
    return seen


def peel_holder(holder: np.ndarray, roi: ROI) -> ROI:
    """Move the crop's edges inward until no holder is left inside it, losing the least picture.

    Every way of clearing the holder is tried: each depth for the top and bottom edges, with
    the left and right edges then moved just far enough to clear what is left in the rows
    between. The one that keeps the largest crop wins, so a thin lip along one edge costs a
    few rows rather than a deep cut from the side. No edge moves more than _MAX_PEEL of its
    side; when some opaque area lies deeper than that, it is dark picture (a slide's shadows),
    not a clip, and the crop is left as it is. Returns *roi* unchanged when the crop holds no
    holder."""
    y1, y2, x1, x2 = (int(v) for v in roi)
    h, w = y2 - y1, x2 - x1
    if h < 8 or w < 8:
        return roi
    sub = np.asarray(holder[y1:y2, x1:x2], dtype=bool)
    if not sub.any():
        return roi
    limit_y, limit_x = int(h * _MAX_PEEL), int(w * _MAX_PEEL)
    rows, cols = np.nonzero(sub)
    by_left = cols < limit_x
    by_right = (w - cols) <= limit_x
    by_side = by_left | by_right
    by_top = rows < limit_y
    by_bottom = (h - rows) <= limit_y
    # Opaque area out of every edge's reach is dark picture running to the frame's edge (a
    # slide's shadows), and the opaque area next to it is more of the same, not a clip.
    if not (by_side | by_top | by_bottom).all():
        return roi
    # Per row, how far the left and right edges must move to clear it; a row with holder neither
    # side can reach must be cleared by the top or bottom edge instead.
    need_left = np.zeros(h, dtype=np.int64)
    need_right = np.zeros(h, dtype=np.int64)
    blocked = np.zeros(h, dtype=bool)
    left_side = by_left & ~(by_right & ((w - cols) < cols + 1))
    np.maximum.at(need_left, rows[left_side], cols[left_side] + 1)
    right_side = by_side & ~left_side
    np.maximum.at(need_right, rows[right_side], w - cols[right_side])
    blocked[rows[~by_side]] = True

    best: tuple[int, int, int, int] | None = None
    best_area = -1
    for top in range(limit_y + 1):
        if top >= h:
            break
        # Running maxima from this top down: index k covers rows top .. top + k.
        span_left = np.maximum.accumulate(need_left[top:])
        span_right = np.maximum.accumulate(need_right[top:])
        span_blocked = np.logical_or.accumulate(blocked[top:])
        for bottom in range(limit_y + 1):
            last = h - bottom - top - 1
            if last < 8:
                break
            if span_blocked[last]:
                continue
            left, right = int(span_left[last]), int(span_right[last])
            if left > limit_x or right > limit_x:
                continue
            area = (h - top - bottom) * (w - left - right)
            if area > best_area:
                best_area, best = area, (top, bottom, left, right)
    if best is None or best == (0, 0, 0, 0):
        return roi
    top, bottom, left, right = (v + _PEEL_MARGIN if v else 0 for v in best)
    return y1 + top, y2 - bottom, x1 + left, x2 - right


# A row or column is inside the holder's window while less than this share of it is holder.
_OPEN_LINE = 0.5
# A window narrower than this share of the scan on either axis is not the frame's window.
_MIN_OPENING = 0.5


def _longest_run(flags: np.ndarray) -> tuple[int, int] | None:
    """Half-open bounds of the longest run of True in *flags*."""
    best: tuple[int, int] | None = None
    start = None
    for i, flag in enumerate(np.append(flags, False)):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if best is None or i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def holder_opening(holder: np.ndarray) -> ROI | None:
    """The holder's window, as a film box, from the border-connected holder mask: the longest run
    of rows, then of columns within them, that are mostly not holder. It stands in for the film
    detector's box on a frame where that finds none, since a holder hides the light bed the
    detector looks for. None when the scan shows no holder or the window is implausibly small."""
    if not holder.any():
        return None
    h, w = holder.shape[:2]
    rows = _longest_run(holder.mean(axis=1) < _OPEN_LINE)
    if rows is None or rows[1] - rows[0] < h * _MIN_OPENING:
        return None
    cols = _longest_run(holder[rows[0] : rows[1]].mean(axis=0) < _OPEN_LINE)
    if cols is None or cols[1] - cols[0] < w * _MIN_OPENING:
        return None
    return rows[0], rows[1], cols[0], cols[1]
