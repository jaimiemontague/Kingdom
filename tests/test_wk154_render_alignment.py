"""W2 authored-row geometry and same-tick exceptional-relocation regressions."""
from types import SimpleNamespace as NS
import hashlib
import json
import pytest
from game.graphics import terrain_height as heights


def test_asymmetric_flat_pad_matches_authored_sim_rows_without_mutation(monkeypatch):
    import ursina
    from game.graphics import ursina_terrain_ground_mesh as mesh
    hmap = [[float(10*z+x) for x in range(9)] for z in range(7)]
    heights.flatten_footprint(hmap, 9, 7, 1, 0, 1, 1, margin_tiles=0)
    before = json.dumps(hmap)
    heights.init_heightmap(hmap,9,7,4,3,rows_toward_negative_z=True)
    try:
        for x,z in [(1.25,-.25),(1.5,-.5),(1.75,-.75)]:
            assert heights.get_terrain_height(x,z) == 13
        assert heights.get_terrain_height(1.5,-2.5) == 53
        capture={}
        monkeypatch.setenv('KINGDOM_URSINA_GEOMIPTERRAIN','0')
        monkeypatch.setattr(ursina,'Mesh',lambda **kw: capture.update(kw) or NS(**kw))
        class Entity:
            def __init__(self, **kw): self.__dict__.update(kw); self.inputs={}
            def set_shader_input(self,k,v): self.inputs[k]=v
        monkeypatch.setattr(mesh,'Entity',Entity)
        monkeypatch.setattr(mesh,'_apply_grass_texture',lambda *a,**kw:None)
        owner=NS(_r=NS())
        mesh._build_terrain_ground_mesh(owner,None,NS(heightmap=hmap,heightmap_grid_w=9,heightmap_grid_h=7),4,3,32,4,3,True)
        assert capture['vertices'][12] == (1.5,13,-.5)
        for i in range(0,len(capture['triangles']),3):
            a,b,c=[capture['vertices'][j] for j in capture['triangles'][i:i+3]]
            # Upward winding even on slopes: Y component of cross(B-A,C-A).
            assert (b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]) > 0
        assert all(n[1]>0 for n in capture['normals'])
        ent=owner._r._terrain_ground_entity
        # The buffer reversal AND Ursina's PIL flip make native row zero north.
        assert tuple(ent.inputs['fog_uv_offset']) == (0,0)
        assert ent.inputs['fog_uv_scale'][1] > 0
        assert json.dumps(hmap)==before
    finally:
        heights.clear_heightmap()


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


def test_geomip_row_orientation_keeps_authored_rows_and_source_bytes():
    from game.graphics.terrain_geomipterrain import build_heightfield_image
    hmap=[[0.,1.,2.],[3.,4.,5.],[6.,7.,8.]]
    before=json.dumps(hmap)
    image=build_heightfield_image(hmap,3,3,8,3,rows_toward_negative_z=True)
    assert image.get_gray(1,2)==pytest.approx(1/8,abs=.005)
    assert image.get_gray(1,0)==pytest.approx(7/8,abs=.005)
    assert json.dumps(hmap)==before
