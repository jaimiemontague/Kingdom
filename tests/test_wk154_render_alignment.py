"""W2 authored-row geometry and same-tick exceptional-relocation regressions."""
from types import SimpleNamespace as NS
import json

import numpy as np

from game.graphics import terrain_height as heights


def test_ground_mesh_matches_the_authored_rows_and_faces_up(monkeypatch):
    from game.graphics import ursina_terrain_ground_mesh as ground

    hmap = [[float(10 * z + x) for x in range(9)] for z in range(7)]
    heights.flatten_footprint(hmap, 9, 7, 1, 0, 1, 1, margin_tiles=0)
    before = json.dumps(hmap)
    heights.init_heightmap(hmap, 9, 7, 4, 3, rows_toward_negative_z=True)
    made = {}

    class Entity:
        def __init__(self, **kw):
            pass

        def set_two_sided(self, on):
            pass

    monkeypatch.setattr(ground, "Entity", Entity)
    monkeypatch.setattr(ground, "_mesh", lambda v, f: made.update(v=v, f=f) or NS(set_transparency=lambda *a: None))
    try:
        for x, z in [(1.25, -.25), (1.5, -.5), (1.75, -.75)]:
            assert heights.get_terrain_height(x, z) == 13
        assert heights.get_terrain_height(1.5, -2.5) == 53
        ground._build_terrain_ground_mesh(NS(_r=NS()), None, NS(heightmap=hmap), 4, 3, 32, 4, 3, True)
        points, normals = made["v"][:, :3], made["v"][:, 3:]
        assert tuple(points[12]) == (1.5, 13, -.5)
        for x, y, z in points:
            assert heights.get_terrain_height(x, z) == y
        assert (normals[:, 1] > 0).all()
        a, b, c = np.moveaxis(points[made["f"].reshape(-1, 3)], 1, 0)
        assert (np.cross(b - a, c - a)[:, 1] > 0).all()
        assert json.dumps(hmap) == before
        # A cliff that runs aslant is folded along its edge, not across it.
        cliff = [[1.0 if x >= z else 0.0 for x in range(5)] for z in range(5)]
        ground._build_terrain_ground_mesh(NS(_r=NS()), None, NS(heightmap=cliff), 2, 2, 32, 2, 2, True)
        edges = {frozenset(map(int, e)) for t in made["f"].reshape(-1, 3) for e in zip(t, np.roll(t, 1))}
        assert all(frozenset((6 * i, 6 * i + 6)) in edges for i in range(4))
    finally:
        heights.clear_heightmap()


def test_many_heights_at_once_and_the_range_of_a_rectangle_agree_with_single_ones():
    hmap = [[float((7 * z + 3 * x * x) % 11) for x in range(9)] for z in range(7)]
    heights.init_heightmap(hmap, 9, 7, 4, 3, rows_toward_negative_z=True)
    try:
        x, z = np.random.default_rng(3).uniform((0, -3), (4, 0), (200, 2)).T
        assert np.allclose(heights.raw_heights(x, z), [heights.get_raw_terrain_height(*p) for p in zip(x, z)], atol=1e-4)
        low, high = heights.height_range(1, 1, 2, 2)
        inside = [heights.get_raw_terrain_height(a, -b) for a in np.linspace(1, 2, 9) for b in np.linspace(1, 2, 9)]
        assert low <= min(inside) and high >= max(inside)
    finally:
        heights.clear_heightmap()
    assert heights.height_range(0, 0, 3, 3) == (0, 0) and not heights.raw_heights(x, z).any()


def test_generic_increasing_z_queries_keep_legacy_default():
    heights.init_heightmap([[0,1],[10,11]],2,2,1,1,world_origin_z=-1)
    try:
        assert heights.get_terrain_height(.5,-.75)==3
    finally: heights.clear_heightmap()


def test_native_fog_upload_and_authored_mesh_rows_agree():
    from PIL import Image
    from ursina import Texture
    from game.world import Visibility
    from game.graphics.ursina_fog_overlay import write_fog_rgba
    # North visible, south unseen. Exercise the real PIL->Panda byte conversion.
    data=bytearray(16)
    write_fog_rgba(data,[[Visibility.VISIBLE]*2,[Visibility.UNSEEN]*2],2,2,128)
    texture=Texture(Image.frombytes('RGBA',(2,2),bytes(data)))
    native=bytes(texture._texture.get_ram_image_as('RGBA'))
    assert list(native[3::4])==[0,0,255,255]


def test_exceptional_relocation_snaps_same_tick_then_normal_lerp_resumes():
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer
    r=object.__new__(InstancedUnitRenderer); r._interp_pos_by_id={}
    call=r._interp_visual_position
    assert call('h',0,0,0,1,.6)==(0,0,0)
    assert call('h',1,0,0,2,.6)==(.6,0,0)
    assert call('h',2,0,0,2,.6,1)==(2,0,0)
    assert call('h',2,0,0,2,.6,1)==(2,0,0)
    assert call('h',3,0,0,3,.6,1)==(2.6,0,0)
