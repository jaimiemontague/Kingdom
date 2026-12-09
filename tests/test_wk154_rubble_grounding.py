"""Rubble stays at its scatter sites and never inherits flattened model transforms."""
from types import SimpleNamespace as NS
import pytest


def test_rubble_templates_are_detached_clones_and_load_once(monkeypatch):
    import gltf
    from panda3d.core import CardMaker, NodePath
    from game.graphics.ursina_misc_props_sync import _rubble_model
    calls=[]
    def load(path, **kwargs):
        calls.append(path)
        maker=CardMaker('pristine-rock');maker.set_frame(-.2,.2,-.1,.1)
        return maker.generate()
    monkeypatch.setattr(gltf,'load_model',load)
    owner=NS()
    first=_rubble_model(owner,'assets/models/environment/rock_smallB.glb')
    first.set_pos(200,300,400)
    first.flatten_strong()
    second=_rubble_model(owner,'assets/models/environment/rock_smallB.glb')
    assert tuple(second.get_pos())==(0,0,0)
    assert first.node()!=second.node()
    assert len(calls)==1 and len(owner._rubble_model_templates)==1
    lo,hi=second.get_tight_bounds(second)
    assert lo.x==pytest.approx(-.2) and hi.x==pytest.approx(.2)


def test_rubble_scatter_samples_each_fragment_and_preserves_lifetime(monkeypatch):
    import ursina
    from game.graphics import ursina_misc_props_sync as props
    destroyed=[]
    monkeypatch.setattr(ursina,'destroy',destroyed.append)
    monkeypatch.setattr(props,'Entity',lambda **kwargs:NS(**kwargs))
    monkeypatch.setattr(props,'mark_scene_ignore',lambda entity:None)
    monkeypatch.setattr(props,'_rubble_model',lambda owner,path:path)
    monkeypatch.setattr(props,'_terrain_height_ok',lambda:True)
    monkeypatch.setattr(props,'get_terrain_height',lambda x,z:.2*x+.3*z)
    rec=NS(record_id=15300,grid_x=20,grid_y=20,width_tiles=2,height_tiles=2,building_type='house')
    owner=NS(_rubble_entities={})
    props.sync_snapshot_rubble(owner,NS(rubble_records=(rec,)))
    parts=owner._rubble_entities[15300]
    assert len(parts)==3
    assert len({round(part.position[1],5) for part in parts})==3
    for part in parts:
        x,y,z=part.position
        assert y==pytest.approx(.2*x+.3*z+.1)
    again=NS(_rubble_entities={})
    props.sync_snapshot_rubble(again,NS(rubble_records=(rec,)))
    assert [p.position for p in parts]==[p.position for p in again._rubble_entities[15300]]
    props.sync_snapshot_rubble(owner,NS(rubble_records=(rec,)))
    assert owner._rubble_entities[15300] is parts
    props.sync_snapshot_rubble(owner,NS(rubble_records=()))
    assert owner._rubble_entities=={} and destroyed==parts
