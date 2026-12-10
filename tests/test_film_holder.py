"""Auto Crop inside a film holder: the picture's own tilt, and holder blocks cut from the crop."""

from __future__ import annotations

import math

import numpy as np
import pytest

from negpy.features.geometry.batch_autocrop import detect_crop_candidate, resolve_roll_crops
from negpy.features.geometry.holder import (
    border_holder,
    frame_line_border,
    frame_line_fits,
    holder_level,
    holder_opening,
    peel_holder,
    picture_tilt,
)
from negpy.features.geometry.logic import _detection_luma, apply_fine_rotation

_H, _W = 600, 900
_HOLDER = 0.01
_BASE = 0.7


def _holder_scan(tilt: float, *, clip: bool = True) -> np.ndarray:
    """A negative in a straight holder: opaque bands top and bottom, a picture leaning *tilt*
    degrees inside the film base, and (with *clip*) an opaque clip over the top-left corner."""
    ys, xs = np.mgrid[0:_H, 0:_W].astype(np.float32)
    lum = np.full((_H, _W), _HOLDER, dtype=np.float32)
    lum[40 : _H - 40, :] = _BASE
    a = math.radians(tilt)
    cx, cy = _W / 2, _H / 2
    u = (xs - cx) * math.cos(a) + (ys - cy) * math.sin(a)
    v = -(xs - cx) * math.sin(a) + (ys - cy) * math.cos(a)
    inside = (np.abs(u) < _W * 0.44) & (np.abs(v) < _H * 0.38)
    picture = 0.3 + 0.12 * np.sin(u / 23.0) * np.cos(v / 31.0)
    lum[inside] = picture[inside]
    if clip:
        lum[:95, :110] = _HOLDER
        lum[_H - 80 :, _W - 130 :] = _HOLDER
    return np.repeat(lum[..., None], 3, axis=2)


@pytest.mark.parametrize("tilt", [-2.2, -1.0, 0.8, 1.6])
def test_picture_tilt_squares_a_picture_leaning_in_a_straight_holder(tilt: float) -> None:
    image = _holder_scan(tilt, clip=False)
    roi = (40, _H - 40, 0, _W)

    correction = picture_tilt(_detection_luma(image), roi)

    assert correction is not None
    assert abs(abs(correction) - abs(tilt)) < 0.25
    squared = apply_fine_rotation(image, correction)
    assert abs(picture_tilt(_detection_luma(squared), roi) or 0.0) < 0.25


def test_picture_tilt_abstains_without_frame_lines() -> None:
    flat = np.full((_H, _W), 0.5, dtype=np.float32)
    assert picture_tilt(flat, (40, _H - 40, 0, _W)) is None


def test_holder_level_reads_the_holder_touching_the_border() -> None:
    lum = _detection_luma(_holder_scan(0.0))
    level = holder_level(lum)
    assert level is not None and 0.02 < level <= 0.08
    assert holder_level(np.full((100, 100), 0.6, dtype=np.float32)) is None


def test_border_holder_leaves_dense_picture_inside_the_base_alone() -> None:
    lum = np.full((200, 300), 0.7, dtype=np.float32)
    lum[:20, :] = 0.01
    lum[90:110, 140:160] = 0.01  # a dense highlight, ringed by film base
    mask = border_holder(lum)
    assert mask[:20, :].all()
    assert not mask[90:110, 140:160].any()


def test_peel_cuts_a_corner_clip_from_the_cheaper_side() -> None:
    holder = np.zeros((400, 600), dtype=bool)
    holder[:30, :120] = True  # shallow and wide: cutting the top costs less picture
    y1, y2, x1, x2 = peel_holder(holder, (0, 400, 0, 600))
    assert (y1, y2, x1, x2) == (32, 400, 0, 600)
    assert not holder[y1:y2, x1:x2].any()


def test_peel_puts_back_an_edge_that_ran_into_picture() -> None:
    holder = np.zeros((400, 600), dtype=bool)
    holder[:, :200] = True  # a third of the frame: dark picture, not a clip
    assert peel_holder(holder, (0, 400, 0, 600)) == (0, 400, 0, 600)


def test_roll_crop_squares_each_frame_and_leaves_no_holder_on_its_edges() -> None:
    tilts = [0.0, 1.0, -1.5, 2.0, 0.5, -0.7]
    images = {f"f{i}": _holder_scan(t) for i, t in enumerate(tilts)}
    evidence = [detect_crop_candidate(key, image) for key, image in images.items()]

    crops = {crop.key: crop for crop in resolve_roll_crops(evidence)}

    assert set(crops) == set(images)
    for key, image in images.items():
        crop = crops[key]
        rotated = apply_fine_rotation(image, crop.correction_angle) if abs(crop.correction_angle) > 1e-4 else image
        lum = _detection_luma(rotated)
        assert abs(picture_tilt(lum, (40, _H - 40, 0, _W)) or 0.0) < 0.3, key
        x1, y1, x2, y2 = crop.crop_rect
        inner = lum[round(y1 * _H) : round(y2 * _H), round(x1 * _W) : round(x2 * _W)]
        edges = np.concatenate([inner[:2].ravel(), inner[-2:].ravel(), inner[:, :2].ravel(), inner[:, -2:].ravel()])
        assert (edges < 0.05).mean() == 0.0, key


def test_holder_opening_is_the_window_between_the_bands() -> None:
    holder = np.zeros((300, 400), dtype=bool)
    holder[:20, :] = True
    holder[-15:, :] = True
    holder[:, :6] = True
    holder[20:40, 100:130] = True  # a tab reaching in from the top band
    assert holder_opening(holder) == (20, 285, 6, 400)
    assert holder_opening(np.zeros((300, 400), dtype=bool)) is None


def test_a_frame_the_detector_misses_takes_the_holder_window(monkeypatch: pytest.MonkeyPatch) -> None:
    import negpy.features.geometry.batch_autocrop as batch_autocrop

    real = batch_autocrop.detect_film_bounds_with_confidence

    def blind(image):
        found = real(image)
        return type(found)(None, 0.0, 0.0, frozenset(), frozenset(), (), 0.0, 0.0, np.zeros(image.shape[1], np.float32))

    monkeypatch.setattr(batch_autocrop, "detect_film_bounds_with_confidence", blind)
    evidence = detect_crop_candidate("blind", _holder_scan(1.0, clip=False))

    assert evidence.roi is not None
    y1, y2, x1, x2 = evidence.roi
    assert abs(y1 - 40) <= 8 and abs(y2 - (_H - 40)) <= 8
    assert "holder_window" in evidence.evidence_sources
    assert 0.5 <= evidence.confidence < 0.58
    assert abs(abs(evidence.correction_angle) - 1.0) < 0.25


def test_peel_takes_a_thin_lip_off_the_edge_it_lies_along() -> None:
    """A holder lip a few rows deep in one corner costs those rows, not a deep cut from the side."""
    holder = np.zeros((1100, 1100), dtype=bool)
    for col in range(115):
        holder[: max(1, 4 - col * 4 // 115), col] = True
    y1, y2, x1, x2 = peel_holder(holder, (0, 1100, 0, 1100))
    assert (x1, x2, y2) == (0, 1100, 1100)
    assert y1 <= 8
    assert not holder[y1:y2, x1:x2].any()


@pytest.mark.parametrize(("width", "height", "expected"), [(0.86, 0.6, 1.5), (0.62, 0.6, 1.0)])
def test_free_crop_snaps_to_the_standard_ratio_nearest_the_picture(width: float, height: float, expected: float) -> None:
    """A picture close to 3:2 (or 1:1) is cropped to exactly that, measured inside the film box."""
    h, w = 1000, 1500
    image = np.full((h, w, 3), 0.01, dtype=np.float32)  # holder all round
    py1, px1 = int(h * (0.5 - height / 2)), int(w * 0.5 - h * width / 2)
    py2, px2 = py1 + int(h * height), px1 + int(h * width)
    rebate = 15
    image[py1 - rebate : py2 + rebate, px1 - rebate : px2 + rebate] = 0.7  # film base in the holder's window
    ys, xs = np.mgrid[py1:py2, px1:px2]
    image[py1:py2, px1:px2] = (0.3 + 0.1 * np.sin(xs / 17.0) * np.cos(ys / 23.0))[..., None]
    evidence = [detect_crop_candidate(f"f{i}", image, target_ratio="Free") for i in range(5)]

    crops = resolve_roll_crops(evidence)

    assert len(crops) == 5
    x1, y1, x2, y2 = crops[0].crop_rect
    assert (x2 - x1) * w / ((y2 - y1) * h) == pytest.approx(expected, rel=0.01)


def test_frame_line_border_finds_a_rebate_dimmer_than_the_bed() -> None:
    """A camera scan's clear rebate reads well under the bed; the frame line still marks it."""
    h, w = 700, 1050
    lum = np.full((h, w), 0.79, dtype=np.float32)  # rebate across the film box
    ys, xs = np.mgrid[0:h, 0:w]
    picture = 0.45 + 0.1 * np.sin(xs / 19.0) * np.cos(ys / 27.0)
    lum[25:680, 30:1020] = picture[25:680, 30:1020]
    top, bottom, left, right = frame_line_border(lum, (0, h, 0, w))
    assert top == pytest.approx(25 / h, abs=3 / h)
    assert bottom == pytest.approx(20 / h, abs=3 / h)
    assert left == pytest.approx(30 / w, abs=3 / w)
    assert right == pytest.approx(30 / w, abs=3 / w)


def test_frame_line_border_abstains_where_the_picture_runs_to_the_edge() -> None:
    h, w = 700, 1050
    ys, xs = np.mgrid[0:h, 0:w]
    lum = (0.45 + 0.1 * np.sin(xs / 19.0) * np.cos(ys / 27.0)).astype(np.float32)
    assert all(np.isnan(v) for v in frame_line_border(lum, (0, h, 0, w)))


def test_frame_line_fits_reads_a_leaning_left_edge() -> None:
    """A left frame line that leans 8 px over the frame: its fit gives the slope and the deeper
    end, so a straight crop can clear the whole wedge of rebate."""
    h, w = 700, 1050
    lum = np.full((h, w), 0.79, dtype=np.float32)
    ys, xs = np.mgrid[0:h, 0:w]
    picture = 0.45 + 0.1 * np.sin(xs / 19.0) * np.cos(ys / 27.0)
    edge = 40 - 8 * ys / h  # 40 px at the top, 32 at the bottom
    inside = (xs >= edge) & (xs < 1020) & (ys >= 25) & (ys < 680)
    lum[inside] = picture[inside]
    top, bottom, left, right = frame_line_fits(lum, (0, h, 0, w))
    assert left is not None
    slope, start = left
    assert slope == pytest.approx(-8 / h, abs=0.003)
    assert start == pytest.approx(40, abs=2)
    assert right is not None and right[0] == pytest.approx(0.0, abs=0.003)
