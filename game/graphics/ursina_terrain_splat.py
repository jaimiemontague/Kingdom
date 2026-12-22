"""What kind of ground lies where: textures of one texel per tile for the terrain shader.

* ``surface_splat``: R road, G shingle along the shore, B how close the water is, A forest litter
* ``surface_rough``: R trodden earth (round buildings, dusty land), G bare rock (mountains)
* ``surface_tint``:  colour the land is multiplied with, stored halved (127 = unchanged)

Pure functions of the map, the zones and the building footprints. Painted once when the land is
built and again only when a building appears or goes (``maybe_refresh_buildings``).
"""
from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from game.graphics import env_grade

SPLAT_TEX_BRIDGE_KEY = "kingdom_ursina_surface_splat"
ROUGH_TEX_BRIDGE_KEY = "kingdom_ursina_surface_rough"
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
LITTER_CORE = 0.92             # under a tree; a wood of many trees is covered with it
LITTER_BLUR_PASSES = 2
# How much of a zone lies bare, on average: (earth, rock, litter). Patches, never a even mix.
ZONE_BARE = {
    "darkwood": (0.10, 0.00, 0.55),
    "mountains": (0.15, 0.55, 0.05),
    "canyon_land": (0.62, 0.22, 0.00),
    "castle_town": (0.12, 0.00, 0.00),
}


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
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compose (splat, rough, tint) RGBA uint8 arrays, shape [th, tw, 4].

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
    wear = _box_blur(wear, 1)

    # --- forest floor, and the bare patches each zone is known for -------
    trees = (tiles == int(TileType.TREE)).astype(np.float32)
    litter = np.maximum(trees, np.minimum(1.0, _box_blur(trees, LITTER_BLUR_PASSES) * 2.2)) * LITTER_CORE
    rock = np.zeros((th, tw), dtype=np.float32)
    patches = [_box_blur(_hash_grid(tw, th, salt), 3) for salt in (61, 62, 63)]
    patches = [np.argsort(np.argsort(p.ravel())).reshape(p.shape) / p.size for p in patches]     # evenly spread 0..1
    for i, zid in enumerate(zone_ids):
        here = (zone_idx == i) * zone_blend
        for field, patch, share in zip((wear, rock, litter), patches, ZONE_BARE.get(zid, (0, 0, 0))):
            np.maximum(field, here * np.clip((share - patch) * 4.0 + 0.5, 0.0, 1.0) * (share > 0), out=field)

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
    splat[..., 3] = np.clip(litter * (1.0 - sand) * 255.0, 0, 255).astype(np.uint8)
    rough = np.zeros((th, tw, 4), dtype=np.uint8)
    rough[..., 0] = np.clip(wear * 255.0, 0, 255).astype(np.uint8)
    rough[..., 1] = np.clip(rock * 255.0, 0, 255).astype(np.uint8)
    rough[..., 3] = 255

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

    tint_rgba = np.zeros((th, tw, 4), dtype=np.uint8)
    # multiplier stored as value/2: 1.0 -> 127 (neutral); clamp at 2.0.
    tint_rgba[..., :3] = np.clip(tint * 127.5, 0, 255).astype(np.uint8)
    tint_rgba[..., 3] = 255
    return splat, rough, tint_rgba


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


def ground_texture():
    """The painted kinds of ground, one layer each (``terrain_fog_shader.TURF`` ...). Shared with the water."""
    global _ground
    if _ground is None:
        from game.graphics.world_model_asset import TEXTURE_DIR
        from game.graphics.world_model_node import tile_array

        _ground = tile_array(TEXTURE_DIR / "ground.png", "ground")
    return _ground


_ground = None


class _SplatState:
    """Module-level cache (one terrain per process)."""

    __slots__ = ("zone_idx", "zone_blend", "zone_ids", "tiles", "building_sig", "bound", "grassy")

    def __init__(self) -> None:
        self.zone_idx = None
        self.zone_blend = None
        self.zone_ids = None
        self.tiles = None
        self.building_sig = None
        self.bound = False
        self.grassy = None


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


def _paint(tiles, buildings):
    layers = compose_splat_arrays(tiles, buildings, _state.zone_idx, _state.zone_blend, _state.zone_ids)
    splat, rough = (layer.astype(np.float32) / 255 for layer in layers[:2])
    _state.grassy = 1 - np.max([splat[..., 0], splat[..., 1], .72 * splat[..., 3], rough[..., 0], rough[..., 1]], axis=0)
    keys = (SPLAT_TEX_BRIDGE_KEY, ROUGH_TEX_BRIDGE_KEY, TINT_TEX_BRIDGE_KEY)
    return [_upload_rgba(layer, key) for layer, key in zip(layers, keys)]


def build_and_bind(owner, world, buildings) -> None:
    """Paint the map's ground textures and give them to the ground mesh. Called once, right after it is made."""
    ground = getattr(owner._r, "_terrain_ground_entity", None)
    if ground is None:
        return
    get_zone_grids(world, buildings)
    _state.tiles = np.asarray(world.tiles, dtype=np.int16)
    for name, tex in zip(("surface_splat", "surface_rough", "surface_tint"), _paint(_state.tiles, buildings)):
        ground.set_shader_input(name, tex)
    ground.set_shader_input("ground", ground_texture())
    _state.building_sig = building_footprint_signature(buildings)
    _state.bound = True


def grassiness():
    """How much of each tile [row, column] is turf, 0 to 1. None until the ground has been painted."""
    return _state.grassy


def maybe_refresh_buildings(owner, buildings) -> None:
    """Repaint worn ground when the building set changes (placement events).

    Called every frame from ``build_3d_terrain``'s early-return path; the
    per-frame cost is the O(buildings) integer signature only.
    """
    if not _state.bound:
        return
    sig = building_footprint_signature(buildings)
    if sig == _state.building_sig:
        return
    _state.building_sig = sig
    _paint(_state.tiles, buildings)      # the bridge refreshes the same textures in place
    owner.scatter.mow({(x, y) for b in buildings for x in range(b.grid_x, b.grid_x + b.size[0])
                       for y in range(b.grid_y, b.grid_y + b.size[1])})
