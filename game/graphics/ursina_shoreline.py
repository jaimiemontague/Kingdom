"""WK170d — smooth lake coastline (KINGDOM_ENV_SHORELINE, default on; presentation-only).

Owner playtest: "the coastline of the water is really rough". Root cause: the
worldgen clamps every heightmap sample on a WATER tile to exactly the water
level while the land next to it sits 0.2-0.9 higher (or lower), and the merged
water mesh stops on tile edges — so the visible waterline is the 1-tile
STAIRCASE of the tile grid.

This module derives ONE smooth "shore coverage" field from the WATER tile mask
(separable [1,2,1] blur, sampled bilinearly between tile centres — the iso-0.5
line stays exactly on straight tile edges but rounds every stair-step corner)
and uses it three ways, all render-only:

* **Bank carve** — ``terrain_height`` gets a carve hook: near the lake the
  presentation height is shaped onto a bank (high shores capped, low shores
  lifted onto a low rim) that crosses the water surface at coverage
  ``SHORE_TERRAIN_ISO`` (just outside the waterline). The ground mesh, scatter props and
  unit billboards all read the same carved height, so nothing floats. The sim
  heightmap (``world.heightmap``) is NEVER written (a copy of only the touched
  rows feeds the ground mesh).
* **Water cut-out** — the merged water mesh gains a one-tile ring over the
  adjacent land and the water fragment discards below ``SHORE_CUT`` (sampled
  per-fragment from an uploaded 1px-per-tile field texture). The bank crosses
  the surface slightly OUTSIDE that line, so the visible waterline is always
  this smooth curve and drawn water never z-fights the bank. No blending.
* **Shore shading** — water: a lapping foam line + lighter shallows inside the
  edge band (replaces the per-vertex foam stripes); terrain: a darker wet-sand
  band just above the waterline (splat B channel). Global water/terrain
  palettes are untouched.

Cost: build-time numpy + one ~250 KB texture upload; per frame nothing except
the bbox test inside ``get_terrain_height`` (units near the lake pay one
bilinear lookup).
"""
from __future__ import annotations

import os

import numpy as np

SHORE_TEX_BRIDGE_KEY = "kingdom_ursina_shore_field"

SHORELINE_ON: bool = str(os.environ.get("KINGDOM_ENV_SHORELINE", "1")).strip().lower() in (
    "1", "true", "yes", "on",
)

SHORE_BLUR_PASSES = 2        # [1,2,1] separable passes — corner rounding radius ~1 tile
SHORE_ISO = 0.5              # the visible waterline: water fragments discard below this
SHORE_CUT = SHORE_ISO
SHORE_BANK_INSET = 0.06      # terrain crosses the surface this much coverage OUTSIDE the
#                              waterline, so wherever water draws the bank is >= ~0.1 below
#                              it (no z-fight) and the edge is always the smooth cut-out
SHORE_TERRAIN_ISO = SHORE_ISO - SHORE_BANK_INSET
SHORE_BANK = 1.6             # bank rise (world Y) per unit of coverage away from the iso
SHORE_FADE = 0.22            # coverage over which the cap eases in from untouched land
SHORE_RIM = 0.06             # LOW shores are lifted onto a rim this far above the surface ...
SHORE_FLOOR_START = 0.03     # ... easing in from this coverage ...
SHORE_FLOOR_FULL = 0.36      # ... complete here (the lake can't spill over its own shore)
SHORE_SURFACE_LIFT = 0.015   # extra water-surface lift: clamped lake bed sits 0.02 below
WET_BAND_START = 0.24        # terrain wet-sand darkening ramps in from here ...
WET_DARKEN = 0.24            # ... to this much darker at the waterline
FOAM_BAND = 0.17             # coverage width of the foam / shallows band inside the edge


def shoreline_enabled() -> bool:
    if not SHORELINE_ON:
        return False
    try:
        from game.graphics.ursina_water import water_env_enabled

        return bool(water_env_enabled())
    except Exception:
        return False


def water_surface_y(water_level: float) -> float:
    """World Y of the merged water surface (matches ``build_3d_terrain``'s +0.005)."""
    lift = SHORE_SURFACE_LIFT if shoreline_enabled() else 0.0
    return float(water_level) + 0.005 + lift


# ---------------------------------------------------------------------------
# Pure field math (headless-testable)
# ---------------------------------------------------------------------------


def compute_coverage(tiles) -> np.ndarray:
    """WATER-tile mask -> blurred coverage float32 [th, tw] in [0, 1]."""
    from game.world import TileType

    t = np.asarray(tiles, dtype=np.int16)
    m = (t == int(TileType.WATER)).astype(np.float32)
    for _ in range(SHORE_BLUR_PASSES):
        p = np.pad(m, ((1, 1), (0, 0)), mode="edge")
        m = (p[:-2] + 2.0 * p[1:-1] + p[2:]) * 0.25
        p = np.pad(m, ((0, 0), (1, 1)), mode="edge")
        m = (p[:, :-2] + 2.0 * p[:, 1:-1] + p[:, 2:]) * 0.25
    return np.clip(m, 0.0, 1.0).astype(np.float32)


def sample_coverage(cov: np.ndarray, u: float, v: float) -> float:
    """Bilinear coverage at continuous TILE coords (u = column, v = row).

    Tile-centre convention (tile ``(tx, ty)`` stores its value at
    ``(tx + 0.5, ty + 0.5)``) — identical to a bilinear-filtered
    1px-per-tile texture sampled with the fog UV.
    """
    th, tw = cov.shape
    fx = min(max(u - 0.5, 0.0), tw - 1.0)
    fy = min(max(v - 0.5, 0.0), th - 1.0)
    x0, y0 = int(fx), int(fy)
    x1, y1 = min(x0 + 1, tw - 1), min(y0 + 1, th - 1)
    ax, ay = fx - x0, fy - y0
    top = float(cov[y0, x0]) * (1.0 - ax) + float(cov[y0, x1]) * ax
    bot = float(cov[y1, x0]) * (1.0 - ax) + float(cov[y1, x1]) * ax
    return top * (1.0 - ay) + bot * ay


def _smooth01(x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    return x * x * (3.0 - 2.0 * x)


def carve_height(h: float, c: float, surface_y: float) -> float:
    """Shape ``h`` onto the shore bank; identity where ``c <= 0`` (continuous in c).

    * cap: land ABOVE the steep bank line is pulled down onto it;
    * floor: land BELOW the water near the edge is lifted onto a low rim
      (``SHORE_RIM`` above the surface) — the lake can no longer "float" over
      lower ground.

    Both cross the water surface on ``SHORE_TERRAIN_ISO`` — just outside the
    shader's waterline (``SHORE_ISO``) — so the visible coast is always the
    smooth per-fragment cut-out, never the half-tile mesh polyline, and the
    bank under drawn water is always clearly below the surface.
    """
    if c <= 0.0:
        return h
    d = SHORE_TERRAIN_ISO - c
    slope = SHORE_BANK * d
    floor_y = surface_y + (slope if slope < SHORE_RIM else SHORE_RIM)
    if h < floor_y:
        h = h + (floor_y - h) * _smooth01(
            (c - SHORE_FLOOR_START) / (SHORE_FLOOR_FULL - SHORE_FLOOR_START)
        )
    cap_y = surface_y + slope
    if h > cap_y:
        h = h - (h - cap_y) * _smooth01(c / SHORE_FADE)
    return h


class ShoreField:
    """Cropped, list-backed coverage window for the hot ``get_terrain_height`` path."""

    __slots__ = ("cov", "ox", "oy", "cw", "ch", "rows", "tile_w", "surface_y")

    def __init__(self, cov: np.ndarray, tile_w: float, surface_y: float) -> None:
        self.cov = cov
        self.tile_w = float(tile_w)
        self.surface_y = float(surface_y)
        ys, xs = np.nonzero(cov > 0.0)
        th, tw = cov.shape
        if len(xs) == 0:
            self.ox = self.oy = self.cw = self.ch = 0
            self.rows = []
            return
        self.ox = max(0, int(xs.min()) - 1)
        self.oy = max(0, int(ys.min()) - 1)
        self.cw = min(tw, int(xs.max()) + 2) - self.ox
        self.ch = min(th, int(ys.max()) + 2) - self.oy
        crop = cov[self.oy:self.oy + self.ch, self.ox:self.ox + self.cw]
        self.rows = [[float(v) for v in row] for row in crop]

    @property
    def empty(self) -> bool:
        return not self.rows

    def world_bbox(self) -> tuple[float, float, float, float]:
        tw_ = self.tile_w
        x0 = self.ox * tw_
        x1 = (self.ox + self.cw) * tw_
        z1 = -self.oy * tw_
        z0 = -(self.oy + self.ch) * tw_
        return x0, z0, x1, z1

    def coverage_at_world(self, wx: float, wz: float) -> float:
        rows = self.rows
        if not rows:
            return 0.0
        fx = wx / self.tile_w - self.ox - 0.5
        fy = -wz / self.tile_w - self.oy - 0.5
        cw1, ch1 = self.cw - 1, self.ch - 1
        if fx < 0.0:
            fx = 0.0
        elif fx > cw1:
            fx = float(cw1)
        if fy < 0.0:
            fy = 0.0
        elif fy > ch1:
            fy = float(ch1)
        x0, y0 = int(fx), int(fy)
        x1 = x0 + 1 if x0 < cw1 else x0
        y1 = y0 + 1 if y0 < ch1 else y0
        ax, ay = fx - x0, fy - y0
        r0, r1 = rows[y0], rows[y1]
        top = r0[x0] + (r0[x1] - r0[x0]) * ax
        bot = r1[x0] + (r1[x1] - r1[x0]) * ax
        return top + (bot - top) * ay

    def carve(self, wx: float, wz: float, h: float) -> float:
        return carve_height(h, self.coverage_at_world(wx, wz), self.surface_y)


def carved_grid(hmap, gw: int, gh: int, field: ShoreField):
    """Return ``hmap`` with ONLY the rows touched by the bank carve replaced by copies.

    The caller's list (the sim's ``world.heightmap``) is never mutated.
    """
    if field is None or field.empty:
        return hmap
    half = field.tile_w * 0.5
    gx0 = max(0, 2 * field.ox - 1)
    gx1 = min(gw - 1, 2 * (field.ox + field.cw) + 1)
    gz0 = max(0, 2 * field.oy - 1)
    gz1 = min(gh - 1, 2 * (field.oy + field.ch) + 1)
    out = list(hmap)
    for gz in range(gz0, gz1 + 1):
        src = hmap[gz]
        row = None
        wz = -gz * half
        for gx in range(gx0, gx1 + 1):
            h = src[gx]
            h2 = field.carve(gx * half, wz, h)
            if h2 != h:
                if row is None:
                    row = list(src)
                row[gx] = h2
        if row is not None:
            out[gz] = row
    return out


# ---------------------------------------------------------------------------
# Build-time install (called from build_3d_terrain)
# ---------------------------------------------------------------------------

_field: ShoreField | None = None


def current_field() -> ShoreField | None:
    return _field


def reset_state() -> None:
    global _field
    _field = None
    try:
        from game.graphics.terrain_height import set_shore_carve

        set_shore_carve(None)
    except Exception:
        pass


def install(world, water_level: float, has_heightmap: bool) -> ShoreField | None:
    """Compute the coverage field and register the bank carve (idempotent)."""
    global _field
    from game.graphics.terrain_height import set_shore_carve

    set_shore_carve(None)
    _field = None
    if not shoreline_enabled():
        return None
    import config
    from game.graphics.ursina_coords import SCALE

    cov = compute_coverage(world.tiles)
    field = ShoreField(cov, float(config.TILE_SIZE) / SCALE, water_surface_y(water_level))
    if field.empty:
        return None
    if has_heightmap:
        # Flat (no-heightmap) worlds keep the water cut-out/foam but need no bank.
        x0, z0, x1, z1 = field.world_bbox()
        set_shore_carve((x0, z0, x1, z1, field.carve))
    _field = field
    return field


def upload_field_texture(field: ShoreField | None):
    """Upload the full-map coverage (R channel) as a bilinear 1px-per-tile texture."""
    if field is None:
        return None
    from game.graphics.ursina_terrain_splat import _upload_rgba

    th, tw = field.cov.shape
    rgba = np.zeros((th, tw, 4), dtype=np.uint8)
    rgba[..., 0] = np.clip(np.rint(field.cov * 255.0), 0, 255).astype(np.uint8)
    rgba[..., 3] = 255
    return _upload_rgba(rgba, SHORE_TEX_BRIDGE_KEY)
