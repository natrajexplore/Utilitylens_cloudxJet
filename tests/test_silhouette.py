# SYNTHETIC FIXTURE — random points on an invented L-shaped corridor; no GRID data.
from __future__ import annotations

import struct
import zlib

import numpy as np
import pytest

from utilitylens.silhouette import (
    Bounds,
    bin_points,
    edges,
    encode_png,
    grid_shape,
    padded_bounds,
    silhouette,
)


def l_corridor(n=4000, seed=1):
    """Points on an L: a horizontal bar (0..10000, 0..1000) and a vertical bar (0..1000, 0..8000)."""
    rng = np.random.default_rng(seed)
    a = np.c_[rng.uniform(0, 10000, n // 2), rng.uniform(0, 1000, n // 2)]
    b = np.c_[rng.uniform(0, 1000, n // 2), rng.uniform(0, 8000, n // 2)]
    pts = np.r_[a, b]
    return pts[:, 0], pts[:, 1]


def test_grid_keeps_aspect_ratio():
    assert grid_shape(Bounds(0, 0, 2000, 1000), 100) == (50, 100)
    assert grid_shape(Bounds(0, 0, 1000, 2000), 100) == (100, 50)


def test_bin_points_row_zero_is_max_y_and_drops_outside():
    b = Bounds(0, 0, 100, 100)
    c = bin_points(np.array([5, 95, 500]), np.array([95, 5, 5]), b, (10, 10))
    assert c[0, 0] == 1 and c[9, 9] == 1 and c.sum() == 2


def test_silhouette_covers_the_corridor_not_the_empty_corner():
    xs, ys = l_corridor()
    r = silhouette(xs, ys, size=128)
    assert r.n_points == xs.size and r.rgba.shape[2] == 4
    on_bar = r.to_pixel(8000, 500)
    in_void = r.to_pixel(7000, 6000)  # inside the L's bounding box, but never walked
    assert r.mask[int(on_bar[1]), int(on_bar[0])]
    assert not r.mask[int(in_void[1]), int(in_void[0])]
    assert r.rgba[int(in_void[1]), int(in_void[0]), 3] == 0  # transparent outside the floor


def test_edges_are_the_rim_of_the_mask():
    m = np.zeros((5, 5), bool)
    m[1:4, 1:4] = True
    e = edges(m)
    assert e.sum() == 8 and not e[2, 2]


def test_padded_bounds_and_degenerate_input():
    b = padded_bounds(0, 0, 1000, 500, pad=0.1)
    assert b.min_x == pytest.approx(-100) and b.max_y == pytest.approx(550)
    tiny = padded_bounds(5, 5, 5, 5)
    assert tiny.width > 0 and tiny.height > 0


def test_empty_input_gives_transparent_raster():
    r = silhouette([], [])
    assert r.n_points == 0 and r.rgba[..., 3].max() == 0


def test_png_round_trip():
    rgba = np.zeros((3, 4, 4), np.uint8)
    rgba[1, 2] = (10, 20, 30, 255)
    png = encode_png(rgba)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    assert (w, h) == (4, 3)
    idat_len = struct.unpack(">I", png[33:37])[0]
    raw = zlib.decompress(png[41:41 + idat_len])
    rows = [raw[i * 17 + 1:(i + 1) * 17] for i in range(3)]
    assert rows[1][8:12] == bytes((10, 20, 30, 255))


def test_meta_reports_bounds_and_size():
    xs, ys = l_corridor(400)
    m = silhouette(xs, ys, size=64).meta()
    assert m["width"] == 64 and m["bounds"]["min_x"] < 0 and m["n_points"] == 400


def test_work_size_adapts_to_sample_count():
    from utilitylens.silhouette import work_size

    assert work_size(10) == 96 and work_size(10_000_000) == 512 and work_size(40_000) == 200


def test_clean_drops_specks_and_fills_pinholes():
    from utilitylens.silhouette import clean

    m = np.zeros((40, 40), bool)
    m[5:35, 5:35] = True
    m[20, 20] = False  # pinhole
    m[1, 38] = True  # speck
    c = clean(m)
    assert c[20, 20] and not c[1, 38]


def test_sparse_points_still_give_a_solid_floor():
    xs, ys = l_corridor(n=1500)
    r = silhouette(xs, ys, size=256)
    on_bar = r.to_pixel(5000, 500)
    assert r.mask[int(on_bar[1]), int(on_bar[0])]
    assert r.mask.shape == (round(256 * r.bounds.height / r.bounds.width), 256)
