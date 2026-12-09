"""Temple placement support: real triangle extrema, flat identity, and isolation."""
from types import SimpleNamespace as NS
import json
import pytest
from game.graphics import terrain_height as heights
from game.graphics.ursina_prefabs import _terrain_triangle_height_range, _sync_temple_slope_support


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


def _instance():
    # A closed masonry block, thin forward road, real doorway threshold and
    # freestanding statue. The door's decorative negative trim is not a floor.
    pieces = [
        ('foundation', ((0., -.5, -1.), (1., .05, 0.)), -.5, 1.1),
        ('road', ((.4, 0., -1.5), (.6, .0275, -1.)), 0., 1.1),
        ('door', ((.4, 0., -1.1), (.6, 1.1, -1.)), 0., 1.1),
        ('statue', ((1.2, -.06, -1.4), (1.4, 1., -1.2)), 0., 1.2),
    ]
    return NS(scale=(1., 1., 1.), _ks_temple_support_pieces=tuple(
        {'role':role, 'bounds':bounds, 'y':y, 'scale_y':sy,
         'entity':NS(y=y, scale_y=sy)} for role,bounds,y,sy in pieces))


def _transforms(ent):
    return tuple((p['entity'].y, p['entity'].scale_y) for p in ent._ks_temple_support_pieces)


def test_flat_identity_top_fixed_support_instance_isolation_and_reset():
    flat = [[2.]*5 for _ in range(5)]
    heights.init_heightmap(flat, 5, 5, 2, 2, rows_toward_negative_z=True)
    hill, untouched = _instance(), _instance()
    original = _transforms(hill)
    assert _sync_temple_slope_support(hill, 0., 0., 2.) == 0.
    assert _transforms(hill) == original

    slope = [[2.+.25*(x/2)+.5*(z/2) for x in range(5)] for z in range(5)]
    before = json.dumps(slope)
    heights.init_heightmap(slope, 5, 5, 2, 2, rows_toward_negative_z=True)
    lift = _sync_temple_slope_support(hill, 0., 0., 2.)
    # The forward road requires more lift than the main blocks or doorway.
    assert lift == pytest.approx(.8725)
    for part in hill._ks_temple_support_pieces:
        child = part['entity']
        if part['role'] in ('foundation', 'road'):
            lo, hi = part['bounds']
            ratio = child.scale_y / part['scale_y']
            assert child.y + (hi[1]-part['y'])*ratio == pytest.approx(hi[1])
            bottom = 2.+lift+child.y+(lo[1]-part['y'])*ratio
            ground_min = _terrain_triangle_height_range(lo[0],hi[0],lo[2],hi[2])[0]
            assert bottom <= ground_min + 1e-8
        else:
            assert child.scale_y == part['scale_y']  # Never stretch door/statue.
    assert _transforms(untouched) == original
    settled = _transforms(hill)
    assert _sync_temple_slope_support(hill, 0., 0., 2.) == lift
    assert _transforms(hill) == settled  # No cumulative extension on repeated sync.
    assert json.dumps(slope) == before

    heights.init_heightmap(flat, 5, 5, 2, 2, rows_toward_negative_z=True)
    assert _sync_temple_slope_support(hill, 0., 0., 2.) == 0.
    assert _transforms(hill) == original  # Repositioning restores pristine data.


def test_unrelated_prefabs_have_no_support_or_transform_changes():
    ent = NS(scale=(1.,1.,1.))
    heights.init_heightmap([[0.,2.],[1.,3.]], 2, 2, 1, 1, rows_toward_negative_z=True)
    assert _sync_temple_slope_support(ent, .5, -.5, 1.) == 0.
    assert vars(ent) == {'scale':(1.,1.,1.)}
