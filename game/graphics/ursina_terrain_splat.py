"""WK158 W6 — per-tile terrain surface splat + zone tint (numpy, event-driven).

Builds two 1px-per-tile RGBA textures consumed by ``terrain_fog_shader``
(KINGDOM_ENV_SPLAT — see game/graphics/env_grade.py):

* ``surface_splat``  — R: dirt weight (roads along PATH tiles + worn ground
  around building footprints), G: sand weight (shoreline ring around WATER),
  B/A: reserved (255 alpha).
* ``surface_tint``   — RGB: ground tint **multiplier stored as value/2**
  (127 == neutral 1.0, so the 8-bit texture can carry >1.0 warm tints),
  from the zone palette (env_grade.ZONE_GROUND_TINT) blended by zone depth,
  broken up by a deterministic macro-noise field. A: 255.

Upload pattern mirrors the proven fog overlay exactly (numpy fill -> pygame
surface -> TerrainTextureBridge.refresh_surface_texture; rows pre-reversed so
native texture row zero is authored north, like the ground mesh's row-zero
UV). Composition runs once at terrain build and again ONLY when the building
set changes (placement/destruction — a cheap O(buildings) signature check per
frame; the ~0.2 ms numpy recompose + ~250 KB upload happen on those rare
events, never per frame — rule 11).

Determinism: pure functions of the world grid + building footprints. The
macro noise is the same graphics-local xor-mult hash family the scatter code
uses (NO sim RNG, NO wall clock).
"""
from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from game.graphics import env_grade

SPLAT_TEX_BRIDGE_KEY = "kingdom_ursina_surface_splat"
TINT_TEX_BRIDGE_KEY = "kingdom_ursina_surface_tint"

# Dirt/sand weights (0..1) — documented here, not scattered in code.
ROAD_DIRT_CORE = 0.95          # on the PATH tile itself
ROAD_DIRT_BLUR_PASSES = 2      # 3x3 box blur passes -> soft shoulders
BUILDING_WEAR_CORE = 0.75      # under the footprint (mostly hidden by prefab)
BUILDING_WEAR_RING = 0.50      # 1-tile ring of trodden ground
SHORE_SAND_NEAR = 0.85         # 1 tile from water
SHORE_SAND_FAR = 0.40          # 2 tiles from water
MACRO_NOISE_AMPLITUDE = 0.08   # +-8% brightness breakup
MACRO_NOISE_BLUR_PASSES = 3    # smooths per-tile hash into ~5-tile blotches
# WK158 round 2: the shipped grass albedo leans teal (#395645 family, hue
# ~150-160 at low sat) — a gentle global warm bias in the tint layer pulls
# the open ground under hue 150 so it reads green-grass, not grey-teal.
GROUND_WARM_BIAS = (1.04, 1.00, 0.93)


# ---------------------------------------------------------------------------
# Pure composition (headless-testable)
# ---------------------------------------------------------------------------


def _hash_grid(tw: int, th: int, salt: int) -> np.ndarray:
    """Deterministic per-tile uniform [0,1) grid (graphics-local hash)."""
    xs = np.arange(tw, dtype=np.uint64)[None, :]
    ys = np.arange(th, dtype=np.uint64)[:, None]
    h = (xs * np.uint64(92837111)) ^ (ys * np.uint64(689287499)) ^ np.uint64(salt * 1009)
    h &= np.uint64(0xFFFFFFFF)
    return (h % np.uint64(65521)).astype(np.float32) / 65521.0


def _box_blur(a: np.ndarray, passes: int) -> np.ndarray:
    """Cheap 3x3 box blur via np.roll (edge tiles reuse wrapped rows; the map
    border is already handled by the shader's edge fade, so wrap is fine)."""
    out = a.astype(np.float32)
    for _ in range(max(0, passes)):
        acc = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                acc += np.roll(np.roll(out, dy, axis=0), dx, axis=1)
        out = acc / 9.0
    return out


def build_zone_grids(
    tw: int, th: int, castle_cx: int, castle_cy: int
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Vectorized ``world_zones.get_zone`` + blend weight over the whole grid.

    Returns ``(zone_index_grid int16 [th, tw], blend_grid float32, zone_ids)``
    where index -1 = unzoned frontier and ``zone_ids[i]`` names index ``i``.
    Semantics mirror ``get_zone``/``get_zone_blend`` exactly: castle_town wins
    inside its ring; otherwise the first ZONES entry whose distance + compass
    sector match.
    """
    from game.world_zones import BLEND_MARGIN, ZONES

    xs = np.arange(tw, dtype=np.float32)[None, :]
    ys = np.arange(th, dtype=np.float32)[:, None]
    dx = xs - float(castle_cx)
    dy = ys - float(castle_cy)
    dist = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dx, -dy)) % 360.0

    zone_idx = np.full((th, tw), -1, dtype=np.int16)
    blend = np.zeros((th, tw), dtype=np.float32)
    zone_ids = [z.zone_id for z in ZONES]

    castle_town = ZONES[0]
    ct_mask = dist <= float(castle_town.max_distance)
    zone_idx[ct_mask] = 0
    depth = np.maximum(float(castle_town.max_distance) - dist, 0.0)
    t = np.minimum(depth / float(BLEND_MARGIN), 1.0)
    blend_ct = 0.5 * (1.0 - np.cos(t * math.pi))
    blend[ct_mask] = blend_ct[ct_mask]

    unassigned = ~ct_mask
    for i, zone in enumerate(ZONES[1:], start=1):
        m = unassigned & (dist >= float(zone.min_distance))
        if zone.max_distance != 999:
            m &= dist <= float(zone.max_distance)
        a0, a1 = float(zone.angle_start), float(zone.angle_end)
        if a0 <= a1:
            m &= (angle >= a0) & (angle < a1)
        else:  # wraps north (e.g. 330 -> 30)
            m &= (angle >= a0) | (angle < a1)
        zone_idx[m] = i
        depth = dist - float(zone.min_distance)
        t = np.minimum(np.maximum(depth, 0.0) / float(BLEND_MARGIN), 1.0)
        bz = 0.5 * (1.0 - np.cos(t * math.pi))
        blend[m] = bz[m]
        unassigned &= ~m

    return zone_idx, blend, zone_ids


def building_footprint_signature(buildings: Iterable) -> int:
    """Cheap order-independent signature of the building footprint set.

    O(n) ints per frame (n ~ 60) — changes exactly when a building is
    placed/removed/moved, which is when worn ground must repaint.
    """
    sig = 0
    count = 0
    for b in buildings or ():
        try:
            gx, gy = int(b.grid_x), int(b.grid_y)
            sw, sh = int(b.size[0]), int(b.size[1])
        except Exception:
            continue
        sig ^= (gx * 92837111) ^ (gy * 689287499) ^ (sw * 1009) ^ (sh * 7919)
        sig &= 0xFFFFFFFF
        count += 1
    return (sig << 8) ^ count


def compose_splat_arrays(
    tiles: np.ndarray,
    buildings: Iterable,
    zone_idx: np.ndarray,
    zone_blend: np.ndarray,
    zone_ids: list[str],
) -> tuple[np.ndarray, np.ndarray]:
    """Compose (splat_rgba, tint_rgba) uint8 arrays, shape [th, tw, 4].

    Pure numpy; rows are in AUTHORED order (row 0 = north). Callers flip
    rows before upload, matching ``write_fog_rgba``.
    """
    from game.world import TileType

    tiles = np.asarray(tiles, dtype=np.int16)
    th, tw = tiles.shape

    path_mask = tiles == int(TileType.PATH)
    water_mask = tiles == int(TileType.WATER)

    # --- dirt: roads + building wear -----------------------------------
    dirt = np.zeros((th, tw), dtype=np.float32)
    if env_grade.ENV_ROADS_ON:
        dirt[path_mask] = ROAD_DIRT_CORE
        dirt = _box_blur(dirt, ROAD_DIRT_BLUR_PASSES)
        dirt[path_mask] = np.maximum(dirt[path_mask], ROAD_DIRT_CORE)

    wear = np.zeros((th, tw), dtype=np.float32)
    for b in buildings or ():
        try:
            gx, gy = int(b.grid_x), int(b.grid_y)
            sw, sh = int(b.size[0]), int(b.size[1])
        except Exception:
            continue
        x0, x1 = max(0, gx - 1), min(tw, gx + sw + 1)
        y0, y1 = max(0, gy - 1), min(th, gy + sh + 1)
        wear[y0:y1, x0:x1] = np.maximum(wear[y0:y1, x0:x1], BUILDING_WEAR_RING)
        fx0, fx1 = max(0, gx), min(tw, gx + sw)
        fy0, fy1 = max(0, gy), min(th, gy + sh)
        wear[fy0:fy1, fx0:fx1] = BUILDING_WEAR_CORE
    dirt = np.maximum(dirt, wear)

    # --- sand: shoreline ring -------------------------------------------
    near = np.zeros((th, tw), dtype=bool)
    for dy_, dx_ in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        near |= np.roll(np.roll(water_mask, dy_, axis=0), dx_, axis=1)
    ring1 = near & ~water_mask
    far = np.zeros((th, tw), dtype=bool)
    for dy_, dx_ in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        far |= np.roll(np.roll(ring1 | water_mask, dy_, axis=0), dx_, axis=1)
    ring2 = far & ~water_mask & ~ring1
    sand = np.zeros((th, tw), dtype=np.float32)
    sand[ring2] = SHORE_SAND_FAR
    sand[ring1] = SHORE_SAND_NEAR
    # sand loses to road dirt where they overlap (dirt is drawn later in shader
    # order; keep the weights disjoint so the mix stays predictable)
    sand = np.clip(sand - dirt, 0.0, 1.0)

    # water tiles themselves: no splat (the water quads cover them)
    dirt[water_mask] = 0.0

    # WK170d (KINGDOM_ENV_SHORELINE): the smooth coastline exposes the outer
    # corners of water-EDGE tiles as beach, so those carry the near-shore sand
    # (open-water interiors stay clean); B carries the shore coverage field for
    # the terrain shader's wet-sand band.
    from game.graphics import ursina_shoreline as _shoreline

    shore_on = _shoreline.shoreline_enabled()
    if shore_on:
        land = ~water_mask
        land_near = np.zeros((th, tw), dtype=bool)
        for dy_, dx_ in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            land_near |= np.roll(np.roll(land, dy_, axis=0), dx_, axis=1)
        sand[water_mask & land_near] = SHORE_SAND_NEAR

    splat = np.zeros((th, tw, 4), dtype=np.uint8)
    splat[..., 0] = np.clip(dirt * 255.0, 0, 255).astype(np.uint8)
    splat[..., 1] = np.clip(sand * 255.0, 0, 255).astype(np.uint8)
    if shore_on:
        coverage = _shoreline.compute_coverage(tiles)
        splat[..., 2] = np.clip(np.rint(coverage * 255.0), 0, 255).astype(np.uint8)
    splat[..., 3] = 255

    # --- tint: zone palette x macro noise --------------------------------
    tint = np.ones((th, tw, 3), dtype=np.float32)
    for i, zid in enumerate(zone_ids):
        zc = env_grade.ZONE_GROUND_TINT.get(zid)
        if zc is None:
            continue
        m = zone_idx == i
        if not m.any():
            continue
        w = zone_blend[m][..., None]
        tint[m] = (1.0 - w) * 1.0 + w * np.asarray(zc, dtype=np.float32)[None, :]

    noise = _box_blur(_hash_grid(tw, th, salt=158), MACRO_NOISE_BLUR_PASSES)
    noise = (noise - noise.mean()) / max(1e-6, (noise.max() - noise.min()))
    tint *= (1.0 + noise[..., None] * 2.0 * MACRO_NOISE_AMPLITUDE)
    tint *= np.asarray(GROUND_WARM_BIAS, dtype=np.float32)[None, None, :]

    tint_rgba = np.zeros((th, tw, 4), dtype=np.uint8)
    # multiplier stored as value/2: 1.0 -> 127 (neutral); clamp at 2.0.
    tint_rgba[..., :3] = np.clip(tint * 127.5, 0, 255).astype(np.uint8)
    tint_rgba[..., 3] = 255
    return splat, tint_rgba


# ---------------------------------------------------------------------------
# Upload / binding (ursina/pygame lazy)
# ---------------------------------------------------------------------------


def _upload_rgba(arr: np.ndarray, cache_key: str):
    """Authored-rows RGBA array -> Ursina texture via the fog bridge pattern."""
    import pygame

    from game.graphics.terrain_texture_bridge import TerrainTextureBridge

    flipped = np.ascontiguousarray(arr[::-1])  # row 0 south, like write_fog_rgba
    th, tw = flipped.shape[0], flipped.shape[1]
    surf = pygame.image.frombuffer(flipped.tobytes(), (tw, th), "RGBA")
    tex = TerrainTextureBridge.refresh_surface_texture(surf, cache_key=cache_key)
    if tex is not None:
        try:
            tex.filtering = True  # bilinear: soft road shoulders / shore blend
        except Exception:
            pass
    return tex


def _load_ground_detail_texture(name: str):
    """Load one of the shipped Kenney ground PNGs as a tileable albedo."""
    from pathlib import Path

    from PIL import Image
    from ursina import Texture

    from game.graphics.ursina_environment import PROJECT_ROOT

    p = Path(PROJECT_ROOT) / "assets" / "models" / "Models" / "Textures" / name
    if not p.is_file():
        return None
    img = Image.open(p).convert("RGBA")
    return Texture(img, filtering=None)


class _SplatState:
    """Module-level cache (one terrain per process)."""

    __slots__ = ("zone_idx", "zone_blend", "zone_ids", "tiles", "building_sig", "bound")

    def __init__(self) -> None:
        self.zone_idx = None
        self.zone_blend = None
        self.zone_ids = None
        self.tiles = None
        self.building_sig = None
        self.bound = False


_state = _SplatState()


def reset_state() -> None:
    """Test hook / renderer teardown."""
    global _state
    _state = _SplatState()


def castle_center_from_buildings(buildings, tw: int, th: int) -> tuple[int, int]:
    cx, cy = tw // 2, th // 2
    for b in buildings or ():
        if str(getattr(b, "building_type", "")) == "castle":
            try:
                cx = int(b.grid_x) + int(b.size[0]) // 2
                cy = int(b.grid_y) + int(b.size[1]) // 2
            except Exception:
                pass
            break
    return cx, cy


def get_zone_grids(world, buildings):
    """Build-or-fetch the cached zone grids for this world."""
    tw, th = int(world.width), int(world.height)
    if _state.zone_idx is None or _state.zone_idx.shape != (th, tw):
        cx, cy = castle_center_from_buildings(buildings, tw, th)
        _state.zone_idx, _state.zone_blend, _state.zone_ids = build_zone_grids(tw, th, cx, cy)
    return _state.zone_idx, _state.zone_blend, _state.zone_ids


def _bind_neutral(ground) -> None:
    """Bind 1x1 neutral splat textures (zero weights, neutral tint) so a
    splat-enabled shader never draws with unbound samplers."""
    try:
        from PIL import Image
        from ursina import Texture

        zero = Texture(Image.new("RGBA", (1, 1), (0, 0, 0, 255)))
        neutral = Texture(Image.new("RGBA", (1, 1), (127, 127, 127, 255)))
        ground.set_shader_input("surface_splat", zero)
        ground.set_shader_input("surface_tint", neutral)
        ground.set_shader_input("dirt_texture", neutral)
        ground.set_shader_input("sand_texture", neutral)
    except Exception:
        pass


def build_and_bind(owner, world, buildings) -> None:
    """Compose + upload both splat textures and bind them on the ground entity.

    Called once from ``build_3d_terrain`` right after the ground mesh exists.
    No-op when KINGDOM_ENV_SPLAT is off (the shader then declares no splat
    samplers, so nothing must be bound). Any composition/load failure falls
    back to neutral 1x1 bindings (legacy look, never unbound samplers).
    """
    if not env_grade.ENV_SPLAT_ON:
        return
    ground = getattr(owner._r, "_terrain_ground_entity", None)
    if ground is None:
        return
    try:
        zone_idx, zone_blend, zone_ids = get_zone_grids(world, buildings)
        _state.tiles = np.asarray(world.tiles, dtype=np.int16)
        splat, tint = compose_splat_arrays(_state.tiles, buildings, zone_idx, zone_blend, zone_ids)
        splat_tex = _upload_rgba(splat, SPLAT_TEX_BRIDGE_KEY)
        tint_tex = _upload_rgba(tint, TINT_TEX_BRIDGE_KEY)
        dirt_tex = _load_ground_detail_texture("floor_ground_dirt.png")
        sand_tex = _load_ground_detail_texture("floor_ground_sand.png")
        if None in (splat_tex, tint_tex, dirt_tex, sand_tex):
            _bind_neutral(ground)
            return
        ground.set_shader_input("surface_splat", splat_tex)
        ground.set_shader_input("surface_tint", tint_tex)
        ground.set_shader_input("dirt_texture", dirt_tex)
        ground.set_shader_input("sand_texture", sand_tex)
        # WK58 W8 4.C parity: the dormant GeoMipTerrain path installs its own
        # per-block RenderStates — mirror the inputs on its root NP like the
        # fog overlay does (no-op on the default custom-Mesh path).
        gmt = getattr(owner._r, "_geomip_terrain_handle", None)
        if gmt is not None:
            try:
                root_np = gmt.terrain.get_root()
                for name, tex in (
                    ("surface_splat", splat_tex),
                    ("surface_tint", tint_tex),
                    ("dirt_texture", dirt_tex),
                    ("sand_texture", sand_tex),
                ):
                    root_np.set_shader_input(name, tex)
            except Exception:
                pass
        _state.building_sig = building_footprint_signature(buildings)
        _state.bound = True
    except Exception:
        _bind_neutral(ground)


def maybe_refresh_buildings(owner, buildings) -> None:
    """Repaint worn ground when the building set changes (placement events).

    Called every frame from ``build_3d_terrain``'s early-return path; the
    per-frame cost is the O(buildings) integer signature only.
    """
    if not env_grade.ENV_SPLAT_ON or not _state.bound or _state.tiles is None:
        return
    sig = building_footprint_signature(buildings)
    if sig == _state.building_sig:
        return
    _state.building_sig = sig
    try:
        splat, tint = compose_splat_arrays(
            _state.tiles, buildings, _state.zone_idx, _state.zone_blend, _state.zone_ids
        )
        _upload_rgba(splat, SPLAT_TEX_BRIDGE_KEY)
        _upload_rgba(tint, TINT_TEX_BRIDGE_KEY)
    except Exception:
        pass
