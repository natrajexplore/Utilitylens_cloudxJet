"""Data-drawn map silhouettes (Phase 3.1, PRODUCT_SPEC M2).

No Riot minimap art: a map's outline is rebuilt from where players actually stood.
Position samples are binned into a grid, log-scaled, blurred and thresholded into a
walkable mask, then rendered as an RGBA PNG (our own palette) with an edge outline.

Image orientation: column 0 = min x, row 0 = max y (world y points up the image), so the
front end maps a world point with `Raster.to_pixel`. The PNG encoder is a few lines of
zlib, so no imaging dependency is needed.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

import numpy as np

DEFAULT_SIZE = 512  # pixels along the longer axis
DEFAULT_PAD = 0.04  # share of the extent added on every side
DEFAULT_SIGMA = 1.2  # blur, in cells
DEFAULT_THRESHOLD = 0.08  # share of the blurred log-density maximum that counts as floor
POINTS_PER_CELL = 1.0  # the binning grid adapts so a sparse map still gets solid floor
MIN_WORK_SIZE = 96
SPECK_SHARE = 0.002  # floor islands smaller than this share of the floor are dropped

# Own palette (dark tactical theme): floor shades and a cyan rim. Not Riot art.
FLOOR_LOW = (28, 38, 52)
FLOOR_HIGH = (58, 78, 102)
EDGE = (110, 196, 214)


@dataclass(frozen=True)
class Bounds:
    min_x: float
    min_y: float
    max_x: float
    max_y: float

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y


@dataclass(frozen=True)
class Raster:
    """A rendered silhouette: RGBA pixels plus the world box they cover."""

    rgba: np.ndarray  # (h, w, 4) uint8
    mask: np.ndarray  # (h, w) bool, walkable floor
    bounds: Bounds
    n_points: int

    @property
    def width(self) -> int:
        return int(self.rgba.shape[1])

    @property
    def height(self) -> int:
        return int(self.rgba.shape[0])

    def to_pixel(self, x: float, y: float) -> tuple[float, float]:
        b = self.bounds
        return ((x - b.min_x) / b.width * self.width, (b.max_y - y) / b.height * self.height)

    def meta(self) -> dict:
        b = self.bounds
        return {"width": self.width, "height": self.height, "n_points": self.n_points,
                "bounds": {"min_x": b.min_x, "min_y": b.min_y, "max_x": b.max_x, "max_y": b.max_y},
                "orientation": "column 0 = min_x, row 0 = max_y"}


def padded_bounds(min_x: float, min_y: float, max_x: float, max_y: float,
                  pad: float = DEFAULT_PAD) -> Bounds:
    """Square-ish padding so points on the edge are not clipped. Degenerate → 1 m box."""
    w = max(max_x - min_x, 100.0)
    h = max(max_y - min_y, 100.0)
    cx, cy = (min_x + max_x) / 2, (min_y + max_y) / 2
    w, h = w * (1 + 2 * pad), h * (1 + 2 * pad)
    return Bounds(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def grid_shape(bounds: Bounds, size: int = DEFAULT_SIZE) -> tuple[int, int]:
    """(rows, cols) keeping the world aspect ratio, longer side = size."""
    if bounds.width >= bounds.height:
        return max(1, round(size * bounds.height / bounds.width)), size
    return size, max(1, round(size * bounds.width / bounds.height))


def bin_points(xs: np.ndarray, ys: np.ndarray, bounds: Bounds, shape: tuple[int, int]) -> np.ndarray:
    """Counts per cell, row 0 at max y. Points outside the bounds are dropped."""
    rows, cols = shape
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    c = np.floor((xs - bounds.min_x) / bounds.width * cols).astype(int)
    r = np.floor((bounds.max_y - ys) / bounds.height * rows).astype(int)
    ok = (c >= 0) & (c < cols) & (r >= 0) & (r < rows)
    counts = np.zeros(shape, dtype=float)
    np.add.at(counts, (r[ok], c[ok]), 1.0)
    return counts


def walkable(counts: np.ndarray, sigma: float = DEFAULT_SIGMA,
             threshold: float = DEFAULT_THRESHOLD) -> tuple[np.ndarray, np.ndarray]:
    """log1p → Gaussian blur → threshold. Returns (mask, normalised density in [0, 1])."""
    from scipy.ndimage import gaussian_filter

    dens = gaussian_filter(np.log1p(counts), sigma=sigma, mode="constant")
    peak = float(dens.max())
    if peak <= 0:
        return np.zeros(counts.shape, dtype=bool), np.zeros(counts.shape)
    dens = dens / peak
    return dens >= threshold, dens


def edges(mask: np.ndarray) -> np.ndarray:
    """Floor cells with at least one non-floor 4-neighbour (image border counts as wall)."""
    p = np.pad(mask, 1, constant_values=False)
    inner = p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return mask & ~inner


def render(mask: np.ndarray, dens: np.ndarray) -> np.ndarray:
    """RGBA: floor shaded by density (busier lanes lighter), rim in EDGE, rest transparent."""
    h, w = mask.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    t = np.sqrt(np.clip(dens, 0, 1))[..., None]
    lo, hi = np.array(FLOOR_LOW, float), np.array(FLOOR_HIGH, float)
    rgba[..., :3] = np.where(mask[..., None], lo + (hi - lo) * t, 0).astype(np.uint8)
    rgba[..., 3] = np.where(mask, 235, 0).astype(np.uint8)
    rim = edges(mask)
    rgba[rim, :3] = EDGE
    rgba[rim, 3] = 255
    return rgba


def work_size(n_points: int, size: int = DEFAULT_SIZE) -> int:
    """Binning resolution for n points: about POINTS_PER_CELL samples per cell of a
    square grid, between MIN_WORK_SIZE and the output size."""
    return int(max(MIN_WORK_SIZE, min(size, round((n_points / POINTS_PER_CELL) ** 0.5))))


def clean(mask: np.ndarray, speck_share: float = SPECK_SHARE) -> np.ndarray:
    """Close pinholes, then drop floor islands smaller than `speck_share` of the floor."""
    from scipy import ndimage

    if not mask.any():
        return mask
    closed = ndimage.binary_closing(mask, structure=np.ones((3, 3)), iterations=1)
    labels, n = ndimage.label(closed)
    if n <= 1:
        return closed
    sizes = ndimage.sum(closed, labels, index=np.arange(1, n + 1))
    keep = np.zeros(n + 1, dtype=bool)
    keep[1:] = sizes >= speck_share * closed.sum()
    return keep[labels]


def silhouette(xs, ys, size: int = DEFAULT_SIZE, sigma: float = DEFAULT_SIGMA,
               threshold: float = DEFAULT_THRESHOLD, bounds: Bounds | None = None) -> Raster:
    """Points (cm) → Raster. Empty input → a fully transparent 1x1 raster.

    Density is computed on a grid sized to the sample count, upsampled smoothly to the
    output size, then thresholded and cleaned, so sparse maps don't come out speckled.
    """
    from scipy import ndimage

    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if xs.size == 0:
        b = bounds or Bounds(0, 0, 100, 100)
        return Raster(np.zeros((1, 1, 4), np.uint8), np.zeros((1, 1), bool), b, 0)
    b = bounds or padded_bounds(float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max()))
    out_shape = grid_shape(b, size)
    counts = bin_points(xs, ys, b, grid_shape(b, work_size(xs.size, size)))
    _, dens = walkable(counts, sigma, threshold)
    if dens.shape != out_shape:
        dens = ndimage.zoom(dens, (out_shape[0] / dens.shape[0], out_shape[1] / dens.shape[1]),
                            order=1, grid_mode=True, mode="nearest")[:out_shape[0], :out_shape[1]]
        dens = np.clip(dens, 0, 1)
    mask = clean(dens >= threshold)
    return Raster(render(mask, dens), mask, b, int(xs.size))


def encode_png(rgba: np.ndarray) -> bytes:
    """Minimal RGBA8 PNG (filter 0 on every row)."""
    rgba = np.ascontiguousarray(rgba, dtype=np.uint8)
    h, w = rgba.shape[:2]
    raw = b"".join(b"\x00" + rgba[r].tobytes() for r in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
