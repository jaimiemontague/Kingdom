from dataclasses import replace
from types import SimpleNamespace as NS
import pytest
from game.graphics.inside_building_presentation import InsideBuildingPresentation, ENTRY_FADE_MS
from game.sim.render_dto import UnitDTO
from game.world import Visibility


def hero(**kw):
    data=dict(entity_id='h',kind='hero',x=40.,y=40.,facing=1,is_alive=True,hp=10,max_hp=10,size=18,state_name='IDLE',anim_trigger=None,anim_trigger_seq=0)
    data.update(kw);return UnitDTO(**data)


def test_entry_pause_hide_exit_and_fog_do_not_resurrect_fade(monkeypatch):
    p=InsideBuildingPresentation();monkeypatch.setattr(p,'_sync_badges',lambda *a:None)
    monkeypatch.setattr(p,'_door_position',lambda *a:(1.,0.,1.))
    world=NS(width=4,height=4,visibility=[[Visibility.VISIBLE]*4 for _ in range(4)])
    building=NS(enabled=True);entities={'b':building};h=hero()
    def update(h,now,layer=0,session=1):p.update(NS(hero_dtos=(h,),world=world),now,layer,session,entities)
    update(h,1000);inside=replace(h,is_inside_building=True,inside_building_id='b')
    update(inside,1050);assert p.fades['h'].opacity==1
    update(inside,1140);assert p.fades['h'].opacity==.5
    update(inside,1140);assert p.fades['h'].opacity==.5
    update(inside,1230);assert not p.fades and len(p.groups['b'])==1
    update(h,1250);assert not p.groups and not p.fades
    update(inside,1300);assert p.fades
    update(inside,1300,layer=1);assert not p.fades and not p.groups
    update(inside,1300);assert not p.fades # layer reveal cannot replay entry
    update(inside,0,session=2);assert not p.fades


def test_initial_inside_and_missing_stable_id_do_not_draw_facade_body(monkeypatch):
    p=InsideBuildingPresentation();monkeypatch.setattr(p,'_sync_badges',lambda *a:None)
    world=NS(width=4,height=4,visibility=[[Visibility.VISIBLE]*4 for _ in range(4)])
    p.update(NS(hero_dtos=(hero(is_inside_building=True),),world=world),1000,0,1,{'b':NS(enabled=True)})
    assert not p.fades and not p.groups


def test_measured_opaque_foot_row_resting_on_ground_for_tilted_camera():
    from game.graphics.unit_ground_anchor import anchored_center,foot_fraction
    up=(0,.8,.6);height=.93;ground=(2,3,4)
    center=anchored_center((2,3+height*.5,4),height,'hero','warrior',up=up)
    bottom=tuple(center[i]-up[i]*height*foot_fraction('hero','warrior') for i in range(3))
    assert bottom==pytest.approx((2,3.025,4))
