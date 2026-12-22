"""WK158 W6 — terrain surface-splat composition tests (pure numpy, headless)."""
from __future__ import annotations

import numpy as np
import pytest


def _grid(tw: int, th: int, fill: int = 0) -> np.ndarray:
    return np.full((th, tw), fill, dtype=np.int16)


class _B:
    def __init__(self, gx, gy, sw=2, sh=2, bt="farm"):
        self.grid_x, self.grid_y = gx, gy
        self.size = (sw, sh)
        self.building_type = bt


@pytest.fixture()
def splat_mod(monkeypatch):
    from game.graphics import env_grade, ursina_terrain_splat as mod

    monkeypatch.setattr(env_grade, "ENV_SPLAT_ON", True)
    monkeypatch.setattr(env_grade, "ENV_ROADS_ON", True)
    mod.reset_state()
    return mod


def _compose(mod, tiles, buildings=()):
    th, tw = tiles.shape
    zone_idx, zone_blend, zone_ids = mod.build_zone_grids(tw, th, tw // 2, th // 2)
    return mod.compose_splat_arrays(tiles, buildings, zone_idx, zone_blend, zone_ids)


def test_path_tiles_paint_dirt_with_soft_shoulders(splat_mod):
    from game.world import TileType

    tiles = _grid(32, 32, TileType.GRASS)
    tiles[16, 4:28] = TileType.PATH
    splat, rough, _ = _compose(splat_mod, tiles)
    dirt = splat[..., 0].astype(np.float32) / 255.0
    assert dirt[16, 16] >= 0.9, "road core is strong dirt"
    assert 0.05 < dirt[14, 16] < 0.9, "one tile off-road gets a soft shoulder"
    assert dirt[4, 16] == 0.0, "far grass stays clean"


def test_shoreline_sand_ring_hugs_water_and_water_itself_is_clean(splat_mod):
    from game.world import TileType

    tiles = _grid(32, 32, TileType.GRASS)
    tiles[10:16, 10:16] = TileType.WATER
    splat, rough, _ = _compose(splat_mod, tiles)
    sand = splat[..., 1].astype(np.float32) / 255.0
    dirt = splat[..., 0].astype(np.float32) / 255.0
    assert sand[9, 12] == pytest.approx(0.85, abs=0.02), "1-tile ring strong"
    assert sand[8, 12] == pytest.approx(0.40, abs=0.02), "2-tile ring soft"
    assert sand[12, 12] == 0.0 and dirt[12, 12] == 0.0, "open water carries no splat"
    assert sand[2, 2] == 0.0


def test_building_wear_paints_footprint_and_ring(splat_mod):
    from game.world import TileType

    tiles = _grid(24, 24, TileType.GRASS)
    splat, rough, _ = _compose(splat_mod, tiles, buildings=(_B(10, 10, 2, 2),))
    bare = _compose(splat_mod, tiles)[1][..., 0].astype(np.float32)
    worn = rough[..., 0].astype(np.float32)
    assert worn[10, 10] > worn[9, 10] > worn[8, 10], "most trodden under the walls, less further out"
    assert worn[9, 10] > 255 * 0.3 > bare[9, 10]
    assert np.array_equal(worn[:7], bare[:7]), "no wear three tiles out"
    assert splat[..., 0].max() == 0, "trodden earth is not road"


def test_composition_is_deterministic_and_tint_is_bounded(splat_mod):
    from game.world import TileType

    tiles = _grid(48, 48, TileType.GRASS)
    tiles[5:9, 5:9] = TileType.WATER
    tiles[24, :] = TileType.PATH
    a_splat, a_rough, a_tint = _compose(splat_mod, tiles, buildings=(_B(30, 30),))
    b_splat, b_rough, b_tint = _compose(splat_mod, tiles, buildings=(_B(30, 30),))
    assert np.array_equal(a_splat, b_splat)
    assert np.array_equal(a_rough, b_rough)
    assert np.array_equal(a_tint, b_tint)
    # tint is stored as multiplier/2: neutral 1.0 -> ~127; macro noise +-8%
    # and zone palettes keep it comfortably inside [0.7, 1.3] * 127.5.
    rgb = a_tint[..., :3].astype(np.float32)
    assert rgb.min() >= 0.70 * 127.5 - 1
    assert rgb.max() <= 1.30 * 127.5 + 1
    assert a_tint[..., 3].min() == 255


def test_building_signature_changes_on_placement_and_ignores_order(splat_mod):
    sig = splat_mod.building_footprint_signature
    a, b = _B(3, 4), _B(9, 2, 3, 3, "inn")
    assert sig([a, b]) == sig([b, a])
    assert sig([a]) != sig([a, b])
    assert sig([]) != sig([a])


def test_zone_grid_matches_world_zones_get_zone_samplewise(splat_mod):
    from game.world_zones import get_zone

    tw = th = 60
    cx = cy = 30
    zone_idx, _blend, zone_ids = splat_mod.build_zone_grids(tw, th, cx, cy)
    for tx, ty in [(30, 30), (0, 0), (30, 2), (59, 30), (30, 59), (5, 55), (55, 5), (30, 10), (12, 30)]:
        z = get_zone(tx, ty, cx, cy)
        expect = z.zone_id if z is not None else None
        got_i = int(zone_idx[ty, tx])
        got = zone_ids[got_i] if got_i >= 0 else None
        assert got == expect, (tx, ty, got, expect)


def test_roads_knob_off_leaves_path_tiles_clean(splat_mod, monkeypatch):
    from game.graphics import env_grade
    from game.world import TileType

    monkeypatch.setattr(env_grade, "ENV_ROADS_ON", False)
    tiles = _grid(16, 16, TileType.GRASS)
    tiles[8, :] = TileType.PATH
    splat, rough, _ = _compose(splat_mod, tiles)
    assert splat[..., 0].max() == 0, "no dirt painted when roads knob is off"


def test_grass_grows_on_turf_not_on_roads_stone_or_under_a_wood(splat_mod, monkeypatch):
    from game.world import TileType

    monkeypatch.setattr(splat_mod, "_upload_rgba", lambda layer, key: key)
    tiles = _grid(40, 40, TileType.GRASS)
    tiles[20, :] = TileType.PATH
    tiles[2:10, 2:10] = TileType.TREE
    splat_mod.get_zone_grids(type("World", (), {"width": 40, "height": 40}), ())
    assert splat_mod.grassiness() is None
    splat_mod._paint(tiles, (_B(30, 28),))
    grassy = splat_mod.grassiness()
    assert grassy[20, 20] < .1 and grassy[28, 30] < .5 and grassy[5, 5] < .5
    assert np.median(grassy[24:27]) > .8


def test_ground_repaint_clears_the_grass_under_a_new_building(splat_mod, monkeypatch):
    from types import SimpleNamespace as NS

    painted, mown = [], []
    monkeypatch.setattr(splat_mod, "_paint", lambda tiles, buildings: painted.append(len(buildings)))
    owner = NS(scatter=NS(mow=mown.append))
    splat_mod._state.bound = True
    splat_mod.maybe_refresh_buildings(owner, (_B(3, 4),))
    splat_mod.maybe_refresh_buildings(owner, (_B(3, 4),))
    assert painted == [1] and mown == [{(3, 4), (4, 4), (3, 5), (4, 5)}]
