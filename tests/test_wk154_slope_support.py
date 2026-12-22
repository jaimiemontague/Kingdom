"""Buildings on sloping ground: exact height of the land under them, how far they are raised, and their footings."""
from types import SimpleNamespace as NS
import json
import numpy as np
import pytest
from game.graphics import terrain_height as heights
from game.graphics.ursina_prefabs import _terrain_triangle_height_range, slope_lift


@pytest.fixture(autouse=True)
def release_height_query():
    yield
    heights.clear_heightmap()


def test_rectangle_crossing_mesh_diagonal_uses_triangle_peak_without_mutation():
    heightmap = [[0., 10.], [10., 0.]]
    before = json.dumps(heightmap)
    heights.init_heightmap(heightmap, 2, 2, 1, 1, rows_toward_negative_z=True)
    # The diagonal has height10. Bilinear interpolation would only reach5.
    assert _terrain_triangle_height_range(.4, .6, -.6, -.4) == pytest.approx((8., 10.))
    assert _terrain_triangle_height_range(.2, .2, -.3, -.3) == pytest.approx((5., 5.))
    assert json.dumps(heightmap) == before
    heights.init_heightmap(heightmap, 2, 2, 1, 1, world_origin_z=-1)
    assert _terrain_triangle_height_range(.4, .6, -.6, -.4) == pytest.approx((8., 10.))


def test_a_building_on_a_slope_stands_half_way_up_it_and_on_the_flat_not_at_all():
    ent = NS()
    heights.init_heightmap([[2.] * 5 for _ in range(5)], 5, 5, 2, 2, rows_toward_negative_z=True)
    assert slope_lift(ent, 1., -1., 1., 1., 2.) == 0.
    slope = [[2. + .5 * x / 2 for x in range(5)] for z in range(5)]
    before = json.dumps(slope)
    heights.init_heightmap(slope, 5, 5, 2, 2, rows_toward_negative_z=True)
    middle = heights.get_terrain_height(1., -1.)
    lift = slope_lift(ent, 1., -1., 1., 1., middle)
    assert lift == pytest.approx(.125)         # its uphill wall is .25 above the middle
    assert slope_lift(ent, 1., -1., 1., 1., middle) == lift
    assert slope_lift(ent, .5, -1., 1., 1., heights.get_terrain_height(.5, -1.)) == pytest.approx(.125)
    assert json.dumps(slope) == before
    heights.clear_heightmap()
    assert slope_lift(NS(), 1., -1., 1., 1., 0.) == 0.


def test_footings_go_down_into_the_ground_and_nothing_else_moves():
    from pathlib import Path

    from game.graphics.world_model_asset import LEAF, read_world_model
    from game.graphics.world_model_node import FOOTING, on_footings

    path = Path(__file__).resolve().parents[1] / "assets/models/buildings/house.glb"
    was = read_world_model(path).vertices
    now = on_footings(was)
    down = was["vertex"][:, 1] - now["vertex"][:, 1]
    buried = (was["vertex"][:, 1] < -.12) & ((was["surface"][:, 0] & LEAF) == 0)
    assert buried.any() and np.allclose(down[buried], FOOTING, atol=1e-5) and not down[~buried].any()
    assert np.array_equal(was["vertex"][:, ::2], now["vertex"][:, ::2])
