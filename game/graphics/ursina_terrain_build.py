"""Building the land: ground mesh, water, and everything that grows or lies on it.

``build_3d_terrain`` runs once. Trees, grass, flowers, rocks and path stones all go to
``owner.scatter`` (see world_scatter.py). Where they stand, and which model, comes from hashes of the
tile, so the same map always looks the same. ``UrsinaTerrainFogCollab`` is the owner.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import config
import numpy as np
from ursina import Entity, color
from ursina.shaders import unlit_shader

from game.graphics.ursina_coords import SCALE, px_to_world
from game.graphics.ursina_environment import (
    GROUND_PROP_FLOWER_LOG_MUSHROOM_SCALE,
    GRASS_SCATTER_SCALE_MULTIPLIER,
    ROCK_SCALE_MULTIPLIER,
    TERRAIN_SCALE_MULTIPLIER,
    TREE_SCALE_MULTIPLIER,
    _building_occupied_tiles,
    _environment_grass_and_doodad_model_lists,
    _environment_model_path,
    _environment_tree_model_list,
    _grass_clump_offset,
    _grass_density_budget,
    _grass_scatter_jitter,
    _grass_tile_selected,
    _scatter_model_index,
    _stem_is_flower_ground_scatter,
    _stem_is_log_or_mushroom_ground_scatter,
)
from game.graphics.ursina_terrain_growth_sync import PlantedTree
from game.world import TileType

if TYPE_CHECKING:
    from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab


TUFTS_PER_TILE = 4


def natural_size(tx: int, ty: int, salt: int, spread: float = 0.16) -> float:
    """No two trees are the same height: 1 +- ``spread``, always the same on the same tile."""
    h = (tx * 73856093 ^ ty * 19349663 ^ salt * 83492791) & 0xFFFFFFFF
    return 1.0 + spread * ((h % 1009) / 504.0 - 1.0)


def sow_turf(scatter, models, grassy, barred=()) -> None:
    """Real blades on the painted turf: up to ``TUFTS_PER_TILE`` on a tile, thick and tall in drifts, thin where the
    ground is worn, stony or under trees. ``grassy`` is [row, column] 0..1; nothing grows on ``barred`` tiles."""
    from game.graphics.terrain_height import raw_heights
    from game.graphics.ursina_terrain_splat import _box_blur, _hash_grid

    grassy = grassy.copy()
    for x, y in barred:
        grassy[y, x] = 0
    th, tw = grassy.shape
    drift = _box_blur(_hash_grid(tw, th, 71), 2)
    drift = np.argsort(np.argsort(drift.ravel())).reshape(th, tw) / drift.size
    share = np.clip(1.3 * grassy - .25, 0, 1) * (.30 + .70 * drift)
    for slot in range(TUFTS_PER_TILE):
        luck, right, down, size, which = (_hash_grid(tw, th, 1000 + 10 * slot + k) for k in range(5))
        rows, columns = np.nonzero(luck < share)
        at = rows, columns
        x, z = columns + right[at], -(rows + down[at])
        put = np.stack([x, raw_heights(x, z), z, (.75 + .55 * size[at] + .55 * drift[at] ** 2) * GRASS_SCATTER_SCALE_MULTIPLIER * .8], 1)
        kind = (which[at] * len(models)).astype(int)
        for i, model in enumerate(models):
            scatter.sow(model, put[kind == i], np.stack([columns, rows], 1)[kind == i])


def build_3d_terrain(owner, world, buildings) -> None:
    """Build the whole map once; afterwards only keep the worn ground round buildings up to date.

    Zones (env_grade.ZONE_*_STEMS) decide which trees, bushes and rocks a place may have; the tile's
    hash picks one of them. PATH tiles are painted as road by the splat layer and get a stone now and then.
    """
    if owner._r._terrain_entity is not None:
        # WK158 W6: event-driven worn-ground repaint (building placement).
        from game.graphics import ursina_terrain_splat as _splat
        _splat.maybe_refresh_buildings(owner, buildings)
        return

    from game.graphics.terrain_height import get_terrain_height, init_heightmap, is_initialized

    tw, th = int(world.width), int(world.height)
    ts = int(config.TILE_SIZE)
    m = float(TERRAIN_SCALE_MULTIPLIER)
    grass_models, doodad_models = _environment_grass_and_doodad_model_lists()
    tree_models = _environment_tree_model_list()
    path_model = _environment_model_path("path_stone_hearthwood")
    rock_model = _environment_model_path("rock_hearthwood")
    scatter = owner.scatter
    occupied_tiles = _building_occupied_tiles(buildings)
    tm = m * float(TREE_SCALE_MULTIPLIER)
    rm = m * float(ROCK_SCALE_MULTIPLIER)
    g_sc = m * float(GRASS_SCATTER_SCALE_MULTIPLIER)
    scatter_stride = max(1, int(getattr(config, "URSINA_TERRAIN_SCATTER_STRIDE", 1)))
    grass_clumps, grass_stride = _grass_density_budget()

    root = Entity(name="terrain_3d_root")
    # Mythos S1 (`scene-entities-ignore`): the terrain root has no update/input (its
    # scatter children already use add_to_scene_entities=False) — skip it in ursina's
    # per-frame entity walk.
    from game.graphics.ursina_scene_ignore import mark_scene_ignore as _mark_scene_ignore
    _mark_scene_ignore(root)

    w_world = (tw * ts) / SCALE
    d_world = (th * ts) / SCALE

    # --- Initialize the terrain_height module with world heightmap ---
    hmap = getattr(world, "heightmap", None)
    gw = getattr(world, "heightmap_grid_w", 0)
    gh = getattr(world, "heightmap_grid_h", 0)
    has_heightmap = hmap is not None and gw >= 2 and gh >= 2

    if has_heightmap and not is_initialized():
        # World origin: X starts at 0, Z is negative (sim_px_to_world_xz negates Y).
        # Authored sim row 0 is Z=0; increasing sim Y moves toward negative Z.
        # The map spans X=[0, w_world], Z=[-d_world, 0].
        init_heightmap(
            heightmap=hmap,
            grid_w=gw,
            grid_h=gh,
            world_w=w_world,
            world_h=d_world,
            world_origin_x=0.0,
            world_origin_z=0.0,
            rows_toward_negative_z=True,
        )

    # --- WK170d: smooth lake coastline (KINGDOM_ENV_SHORELINE). Registers the
    # presentation-only bank carve in terrain_height BEFORE the ground mesh and
    # every scatter prop sample heights, so all of them share one bank. The sim
    # heightmap is never written. No-op without water / heightmap / knob off.
    from game.graphics import ursina_shoreline as _shoreline

    _shoreline.install(
        world, float(getattr(config, "TERRAIN_WATER_LEVEL", 1.0)), has_heightmap
    )

    # --- Build heightmap-displaced terrain mesh (or flat fallback) ---
    owner._build_terrain_ground_mesh(root, world, tw, th, ts, w_world, d_world, has_heightmap)

    # --- WK158 W6: surface splat + zone grids (env-gated; no-ops when off) ---
    from game.graphics import env_grade as _env_grade
    from game.graphics import ursina_terrain_splat as _splat

    _splat.build_and_bind(owner, world, buildings)
    from game.graphics import ursina_water as _water_mod

    _water_on = bool(_water_mod.water_env_enabled())
    _zone_scatter_on = bool(_env_grade.ENV_ZONE_SCATTER_ON)
    _roads_on = bool(_env_grade.ENV_ROADS_ON)
    _zone_idx = _zone_ids = None
    _zone_tree_lists: dict[int, list[str]] = {}
    _zone_doodad_lists: dict[int, list[str]] = {}
    _zone_rock_lists: dict[int, list[str]] = {}
    _rock_tiles = getattr(world, "rock_tiles", None)
    if _zone_scatter_on:
        try:
            _zone_idx, _zone_blend, _zone_ids = _splat.get_zone_grids(world, buildings)
        except Exception:
            _zone_idx = _zone_ids = None
    # Zone-filtered rock models (rock_tiles pass): reuse the doodad list's
    # rock/stone stems so no new model files are involved.
    _all_rock_models = [
        m for m in doodad_models
        if Path(m).stem.lower().startswith(("rock", "stone"))
    ] or [rock_model]

    def _zone_id_at(tx: int, ty: int) -> str:
        if _zone_idx is None or _zone_ids is None:
            return ""
        zi = int(_zone_idx[ty][tx])
        if zi < 0 or zi >= len(_zone_ids):
            return ""
        return _zone_ids[zi]

    def _models_for_zone(cache: dict, stems_map: dict, zone_id: str, base: list[str]) -> list[str]:
        key = zone_id or "__none__"
        hit = cache.get(key)
        if hit is not None:
            return hit
        stems = stems_map.get(zone_id)
        out = _env_grade.filter_models_by_stems(base, stems) if stems else list(base)
        cache[key] = out
        return out

    def height(x: float, z: float) -> float:
        return get_terrain_height(x, z) if has_heightmap else 0.0

    # --- What stands where ---
    for ty in range(th):
        for tx in range(tw):
            tile = int(world.tiles[ty][tx])
            here = (tx, ty)
            wx, wz = px_to_world(tx * ts + ts * 0.5, ty * ts + ts * 0.5)

            if tile == TileType.PATH:
                if _roads_on and (tx * 92837111 ^ ty * 689287499 ^ 0x158AD) & 3:
                    continue
                scatter.add(path_model, wx, height(wx, wz), wz, m, here)
            elif tile == TileType.WATER and not _water_on:
                water_y = float(getattr(config, "TERRAIN_WATER_LEVEL", 1.0)) if has_heightmap else 0.005
                tile_w = (float(ts) / SCALE) * m
                water_ent = Entity(
                    parent=root,
                    model="quad",
                    rotation=(90, 0, 0),
                    position=(wx, water_y + 0.005, wz),
                    scale=(tile_w, tile_w, 1),
                    color=color.rgb(0.24, 0.48, 0.82),
                    collision=False,
                    double_sided=True,
                    shader=unlit_shader,
                    add_to_scene_entities=False,
                )
                owner.track_visibility_gated_terrain(water_ent, tx, ty)

            on_scatter_grid = (tx % scatter_stride == 0) and (ty % scatter_stride == 0)
            in_occ = here in occupied_tiles
            if (
                grass_clumps > 0
                and (tile == TileType.GRASS or tile == TileType.TREE)
                and not in_occ
                and _grass_tile_selected(tx, ty, grass_stride)
            ):
                for slot in range(int(grass_clumps)):
                    jx, jz, _yaw = _grass_clump_offset(tx, ty, slot, float(ts) / float(SCALE) * 0.46)
                    gm = grass_models[_scatter_model_index(tx, ty, len(grass_models), salt=11 + slot * 17)]
                    g_scale = g_sc * natural_size(tx, ty, 11 + slot)
                    if _stem_is_flower_ground_scatter(Path(gm).stem):
                        g_scale *= float(GROUND_PROP_FLOWER_LOG_MUSHROOM_SCALE)
                    scatter.add(gm, wx + jx, height(wx + jx, wz + jz), wz + jz, g_scale, here)

            if tile == TileType.TREE:
                options = tree_models
                if _zone_scatter_on and _zone_idx is not None:
                    options = _models_for_zone(
                        _zone_tree_lists, _env_grade.ZONE_TREE_STEMS, _zone_id_at(tx, ty), tree_models
                    )
                tree_model = options[_scatter_model_index(tx, ty, len(options), salt=41)]
                full = tm * natural_size(tx, ty, 41)
                owner._r._tree_entities[here] = PlantedTree(
                    scatter.add(tree_model, wx, height(wx, wz), wz, full, here), full
                )
            elif tile != TileType.GRASS or in_occ:
                continue
            elif on_scatter_grid and (tx * 131 + ty * 17) % 11 == 0:
                options = doodad_models
                if _zone_scatter_on and _zone_idx is not None:
                    options = _models_for_zone(
                        _zone_doodad_lists, _env_grade.ZONE_DOODAD_STEMS, _zone_id_at(tx, ty), doodad_models
                    )
                dm = options[_scatter_model_index(tx, ty, len(options), salt=29)]
                jx, jz, _yaw = _grass_scatter_jitter(tx + 101, ty + 67)
                dstem = Path(dm).stem
                dm_scale = rm * natural_size(tx, ty, 29) * (0.85 if "bush" in dstem.lower() else 1.0)
                if _stem_is_log_or_mushroom_ground_scatter(dstem):
                    dm_scale *= float(GROUND_PROP_FLOWER_LOG_MUSHROOM_SCALE)
                dx, dz = wx + jx * 0.55, wz + jz * 0.55
                scatter.add(dm, dx, height(dx, dz), dz, dm_scale, here)
            elif _zone_scatter_on and _rock_tiles:
                # The world says where rocks lie (thicker in the mountains and the canyon).
                if here in _rock_tiles:
                    options = _models_for_zone(
                        _zone_rock_lists, _env_grade.ZONE_ROCK_STEMS, _zone_id_at(tx, ty), _all_rock_models
                    )
                    rock = options[_scatter_model_index(tx, ty, len(options), salt=132)]
                    scatter.add(rock, wx, height(wx, wz), wz, rm * natural_size(tx, ty, 132), here)
            elif on_scatter_grid and ((tx * 92837111 ^ ty * 689287499) & 0xFFFFFFFF) % 503 == 0:
                scatter.add(rock_model, wx, height(wx, wz), wz, rm, here)

    if grass_clumps and _splat.grassiness() is not None:
        water = {(x, y) for y in range(th) for x in range(tw) if int(world.tiles[y][x]) in (TileType.WATER, TileType.PATH)}
        sow_turf(scatter, [g for g in grass_models if Path(g).stem.startswith("grass")], _splat.grassiness(),
                 water | set(occupied_tiles))

    # WK158 W6 stretch: the merged water mesh (one draw for the whole lake).
    if _water_on:
        _water_y = (
            float(getattr(config, "TERRAIN_WATER_LEVEL", 1.0)) if has_heightmap else 0.005
        ) + 0.005
        try:
            _water_mod.build_water(owner, world, _water_y)
        except Exception:
            pass

    owner._r._terrain_entity = root
    owner._build_terrain_chunks()
