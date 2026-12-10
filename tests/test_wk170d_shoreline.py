"""WK170d — smooth lake coastline contracts (headless; presentation-only)."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest


def _tiles(tw, th, water_rect):
    from game.world import TileType

    t = np.full((th, tw), int(TileType.GRASS), dtype=np.int16)
    x0, y0, x1, y1 = water_rect
    t[y0:y1, x0:x1] = int(TileType.WATER)
    return t


@pytest.fixture()
def shore():
    from game.graphics import ursina_shoreline as mod

    yield mod
    mod.reset_state()


def test_coverage_keeps_straight_edges_on_tile_boundaries_and_rounds_corners(shore):
    cov = shore.compute_coverage(_tiles(24, 24, (6, 6, 18, 18)))
    # straight west edge: the iso-0.5 line sits exactly on the tile boundary x=6
    assert shore.sample_coverage(cov, 6.0, 12.0) == pytest.approx(0.5, abs=1e-6)
    assert shore.sample_coverage(cov, 12.0, 12.0) == pytest.approx(1.0)
    assert shore.sample_coverage(cov, 2.0, 12.0) == 0.0
    # the convex corner point itself is OUTSIDE the smoothed waterline (rounded)
    assert shore.sample_coverage(cov, 6.0, 6.0) < shore.SHORE_ISO
    assert cov.dtype == np.float32 and 0.0 <= cov.min() and cov.max() <= 1.0


def test_carve_is_identity_away_from_water_and_continuous(shore):
    surface = 1.02
    for h in (0.0, 0.7, 1.5, 4.0):
        assert shore.carve_height(h, 0.0, surface) == h
    prev = shore.carve_height(1.8, 0.0, surface)
    for i in range(1, 401):
        c = i / 400.0
        cur = shore.carve_height(1.8, c, surface)
        assert abs(cur - prev) < 0.05, f"carve jumps at c={c}"
        prev = cur


def test_bank_meets_surface_just_outside_the_waterline(shore):
    surface = 1.02
    iso = shore.SHORE_TERRAIN_ISO
    assert iso < shore.SHORE_CUT
    # high shore is capped onto the surface at the terrain iso
    assert shore.carve_height(2.5, iso, surface) == pytest.approx(surface, abs=1e-6)
    # low shore is lifted onto a rim at/above the surface before the waterline
    lifted = shore.carve_height(0.3, iso - 0.02, surface)
    assert surface <= lifted <= surface + shore.SHORE_RIM + 1e-6


@pytest.mark.parametrize("h", [0.0, 0.5, 1.0, 1.4, 2.0, 5.0])
def test_wherever_water_draws_the_bank_is_well_below_it(shore, h):
    """No z-fight: for every coverage where the shader keeps water, terrain < surface - margin."""
    surface = 1.02
    for i in range(0, 101):
        c = shore.SHORE_CUT + (1.0 - shore.SHORE_CUT) * i / 100.0
        assert shore.carve_height(h, c, surface) <= surface - 0.08


def test_field_carve_matches_pure_math_and_bbox_excludes_far_land(shore):
    cov = shore.compute_coverage(_tiles(30, 30, (10, 10, 20, 20)))
    field = shore.ShoreField(cov, 1.0, 1.02)
    x0, z0, x1, z1 = field.world_bbox()
    assert x0 <= 10.0 and x1 >= 20.0 and z1 >= -10.0 and z0 <= -20.0
    assert x1 - x0 < 30 and z1 - z0 < 30, "carve window is cropped to the lake"
    for wx, wz in ((10.0, -15.0), (9.3, -9.3), (15.0, -15.0), (21.5, -12.0)):
        c = shore.sample_coverage(cov, wx, -wz)
        assert field.coverage_at_world(wx, wz) == pytest.approx(c, abs=1e-6)
        assert field.carve(wx, wz, 1.6) == pytest.approx(shore.carve_height(1.6, c, 1.02))


def test_carved_grid_never_mutates_the_sim_heightmap(shore):
    tw = th = 16
    gw, gh = 2 * tw + 1, 2 * th + 1
    hmap = [[1.6] * gw for _ in range(gh)]
    snapshot = [list(r) for r in hmap]
    cov = shore.compute_coverage(_tiles(tw, th, (5, 5, 11, 11)))
    out = shore.carved_grid(hmap, gw, gh, shore.ShoreField(cov, 1.0, 1.02))
    assert hmap == snapshot, "world.heightmap rows must be untouched"
    assert out is not hmap and out[0] is hmap[0], "untouched rows are shared, not copied"
    assert out[16][16] < 1.0, "lake centre carved below the surface"


def test_terrain_height_hook_applies_carve_and_raw_stays_raw(shore):
    from game.graphics import terrain_height as th_mod

    tw = th = 16
    gw, gh = 2 * tw + 1, 2 * th + 1
    hmap = [[1.6] * gw for _ in range(gh)]
    th_mod.init_heightmap(hmap, gw, gh, float(tw), float(th), rows_toward_negative_z=True)
    try:
        world = SimpleNamespace(tiles=_tiles(tw, th, (5, 5, 11, 11)), width=tw, height=th)
        field = shore.install(world, 1.0, True)
        assert field is not None
        wx, wz = 8.0, -8.0  # lake centre
        assert th_mod.get_raw_terrain_height(wx, wz) == pytest.approx(1.6)
        assert th_mod.get_terrain_height(wx, wz) < 1.0
        assert th_mod.get_terrain_height(1.0, -1.0) == pytest.approx(1.6), "far land untouched"
    finally:
        th_mod.clear_heightmap()
    assert th_mod.get_shore_carve() is None, "clear_heightmap drops the carve"


def test_water_mesh_shore_ring_is_opt_in_and_appended(shore):
    from game.graphics import ursina_water as wmod

    world = SimpleNamespace(tiles=_tiles(12, 12, (4, 4, 8, 8)).tolist(), width=12, height=12)
    base = wmod.collect_water_mesh_data(world, water_y=1.0)
    ring = wmod.collect_water_mesh_data(world, water_y=1.0, include_shore_ring=True)
    assert len(base[0]) == 16 * 4
    # 6x6 block around the 4x4 lake minus the lake = 20 ring tiles, appended after
    assert len(ring[0]) == (16 + 20) * 4
    assert ring[0][: len(base[0])] == base[0]


def test_water_shader_shoreline_variant_and_legacy_text(shore, monkeypatch):
    from game.graphics import ursina_water as wmod

    monkeypatch.setattr(wmod, "_water_shader", None)
    frag = wmod._get_water_shader().fragment
    assert "uniform sampler2D shore_field" in frag and "discard" in frag
    assert "v_attr.r * pulse" not in frag, "per-vertex foam stripes replaced"
    monkeypatch.setattr(wmod, "_water_shader", None)
    monkeypatch.setattr(shore, "SHORELINE_ON", False)
    legacy = wmod._get_water_shader().fragment
    assert "shore_field" not in legacy and "discard" not in legacy
    assert "v_attr.r * pulse" in legacy
    monkeypatch.setattr(wmod, "_water_shader", None)


def test_splat_carries_coverage_in_blue_and_beach_on_water_edge_tiles(shore, monkeypatch):
    from game.graphics import env_grade, ursina_terrain_splat as mod

    monkeypatch.setattr(env_grade, "ENV_SPLAT_ON", True)
    monkeypatch.setattr(env_grade, "ENV_ROADS_ON", True)
    mod.reset_state()
    tiles = _tiles(32, 32, (10, 10, 16, 16))
    zone_idx, zone_blend, zone_ids = mod.build_zone_grids(32, 32, 16, 16)
    splat, _ = mod.compose_splat_arrays(tiles, (), zone_idx, zone_blend, zone_ids)
    blue = splat[..., 2].astype(np.float32) / 255.0
    assert blue[12, 12] > 0.9 and blue[2, 2] == 0.0
    sand = splat[..., 1].astype(np.float32) / 255.0
    assert sand[10, 12] == pytest.approx(mod.SHORE_SAND_NEAR, abs=0.02), "edge water tile = beach"
    assert sand[12, 12] == 0.0, "open water interior stays clean"
