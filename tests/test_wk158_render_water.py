"""WK158 W6 stretch — merged lake water pass tests (headless geometry + shader contract)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest


def _world(tiles):
    return SimpleNamespace(tiles=tiles, width=len(tiles[0]), height=len(tiles))


def _tiles(tw, th, water_rect=None):
    from game.world import TileType

    t = [[int(TileType.GRASS)] * tw for _ in range(th)]
    if water_rect:
        x0, y0, x1, y1 = water_rect
        for y in range(y0, y1):
            for x in range(x0, x1):
                t[y][x] = int(TileType.WATER)
    return t


def test_water_mesh_merges_all_tiles_with_shore_mask_on_boundary():
    from game.graphics import ursina_water as wmod

    world = _world(_tiles(12, 12, water_rect=(4, 4, 8, 8)))  # 4x4 lake
    data = wmod.collect_water_mesh_data(world, water_y=1.0)
    assert data is not None
    verts, tris, uvs, cols = data
    assert len(verts) == 16 * 4, "4 verts per water tile, one merged mesh"
    assert len(tris) == 16 * 6
    assert all(v[1] == 1.0 for v in verts), "flat surface at the water level"
    # corner tile (4,4) NW corner touches land -> shore=1; the lake-center
    # corner shared by (5,5)/(6,5)/(5,6)/(6,6) is all-water -> shore=0.
    def vert_index(tx, ty, corner):
        # tiles are emitted row-major over water tiles only
        order = [(x, y) for y in range(12) for x in range(12)
                 if world.tiles[y][x] == 1]
        return order.index((tx, ty)) * 4 + corner

    assert cols[vert_index(4, 4, 0)][0] == 1.0, "lake edge corner foams"
    assert cols[vert_index(5, 5, 2)][0] == 0.0, "inner corner (6,6 junction) calm"
    # determinism
    again = wmod.collect_water_mesh_data(world, water_y=1.0)
    assert again[0] == verts and again[3] == cols


def test_water_mesh_none_when_map_is_dry():
    from game.graphics import ursina_water as wmod

    assert wmod.collect_water_mesh_data(_world(_tiles(6, 6)), water_y=1.0) is None


def test_water_fog_uv_convention_matches_ground_shader():
    """fog uv = tile/map_dims — same orientation as the terrain fog path."""
    from game.graphics import ursina_water as wmod

    world = _world(_tiles(10, 8, water_rect=(2, 3, 4, 5)))
    verts, tris, uvs, cols = wmod.collect_water_mesh_data(world, water_y=1.0)
    # first water tile (2,3): NW corner uv == (2, 3); shader divides by map
    # dims to get the fog uv exactly like the ground mesh (tile_x/tw, tile_y/th).
    assert uvs[0] == (2, 3)
    assert uvs[2] == (3, 4), "SE corner of the tile"


def test_water_shader_contract_custom_samplers_time_and_fog():
    import re

    from game.graphics import env_grade, ursina_water as wmod

    sh = wmod._get_water_shader()
    frag, vert = sh.fragment, sh.vertex
    assert "uniform float u_time" in frag
    for m in re.finditer(r"uniform\s+sampler2D\s+(\w+)", frag):
        assert not m.group(1).startswith("p3d_"), "rule 11: no custom p3d_* samplers"
    assert "water_texture" in frag and "fog_texture" in frag
    if env_grade.ENV_FOG_ON:
        assert "u_horizonColor" in frag and "v_fog_factor" in vert
    # ripple clock must be a uniform (presentation clock), never wall time in GLSL
    assert "u_time" in vert or "u_time" in frag


def test_update_water_is_noop_without_entity():
    from game.graphics import ursina_water as wmod

    wmod.update_water(SimpleNamespace())  # no _water_entity attr: must not raise
