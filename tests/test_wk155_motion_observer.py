"""Bounded controls for W3 measurement; none changes simulation behavior."""
from copy import deepcopy
from contextlib import contextmanager
import json
import math
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import pytest

from tools.motion_quality_state import IndependentM2Trace, digest
from tools.probe_motion_quality import (
    FlatGrid, MotionObserver, independent_segment, independent_segment_cells,
    compare_neutrality_traces,
)


@pytest.fixture(autouse=True, scope="module")
def _pristine_pathfinding_module_caches():
    """WK155 r3_final integrated-gate fix (third recurrence of the wk163 Task-B
    leak class): suite modules that plan real routes on test-local worlds
    (test_wk154_bounded_route_progress, test_wk154_exterior_motion, and
    historically test_wk155_motion_retention) leave game.systems.pathfinding's
    MODULE-GLOBAL caches (notably _PATH_CACHE_WORLD) referencing test objects;
    the independent M2 attach below then rightly faults on the unregistered
    foreign world type. Restore the pristine import-time cache state once
    before this module and again after it — isolation at the consumer covers
    every past and future leaker; no reorder, no skip, no production change.
    The monotonic _BUILDINGS_REVISION counter is deliberately left alone.
    """
    from game.systems import pathfinding

    def reset():
        pathfinding._PATH_CACHE.clear()
        pathfinding._PATH_CACHE_WORLD = None
        pathfinding._BLOCKED_CACHE = set()
        pathfinding._BLOCKED_CACHE_KEY = ()

    reset()
    yield
    reset()


@pytest.mark.parametrize('start,end,expected',[
    ((16,16),(80,16),{(0,0),(1,0),(2,0)}),
    ((16,16),(48,48),{(0,0),(1,0),(0,1),(1,1)}),
    ((32,32),(16,16),{(0,0),(1,0),(0,1),(1,1)}),
    ((16,16),(32,32),{(0,0),(1,1)}),
    ((32,16),(32,80),{(1,0),(1,1),(1,2)}),
    ((48,16),(32,16),{(1,0)}),
    ((32,16),(16,16),{(1,0),(0,0)}),
    ((32,32),(32,32),{(1,1)}),
])
def test_exact_independent_segment_cells(start,end,expected):
    assert set(independent_segment_cells(start,end,32))==expected


def test_geometry_checks_interior_corner_building_and_terrain():
    world=FlatGrid(32)
    corner=SimpleNamespace(grid_x=1,grid_y=0,size=(1,1))
    assert independent_segment(world,[corner],(16,16),(48,48),32)['legal'] is False
    assert independent_segment(world,[corner],(16,16),(16,48),32)['legal'] is True
    world.is_walkable=lambda x,y:(x,y)!=(0,1)
    assert independent_segment(world,[],(16,16),(48,48),32)['legal'] is False
    assert independent_segment(world,[],(-1,16),(16,16),32)['legal'] is False


@pytest.mark.parametrize('end',[(float('nan'),16),(32*130,16)])
def test_geometry_does_not_call_unobserved_out_of_bound_path_legal(end):
    assert independent_segment(FlatGrid(32),[],(16,16),end,32)['legal'] is None


def tiny_contract():
    return {'classes':{},'actor_external_fields':[],'exclusions':{},'certified_sections':[],
            'status':'STATIC_CANDIDATE_NOT_APPROVED'}


def test_exact_encoding_detects_ulp_dictionary_order_and_unknown_objects():
    sink=IndependentM2Trace(tiny_contract())
    assert digest(sink.encode(1.0,'a'))!=digest(sink.encode(math.nextafter(1.0,2.0),'b'))
    assert sink.encode({'x':1,'y':2},'a')!=sink.encode({'y':2,'x':1},'b')
    sink.encode(object(),'unknown')
    assert sink.faults==[{'path':'unknown','reason':'unregistered type builtins.object'}]


def test_rng_capture_preserves_cached_gaussian_and_alias():
    rng=random.Random(3);rng.gauss(0,1);before=rng.getstate()
    sink=IndependentM2Trace(tiny_contract())
    first=sink.encode(rng,'first');second=sink.encode(rng,'second')
    assert first==second and len(sink.records)==1
    payload=sink.object_record(rng,first['ref'])
    assert payload['complete_state']==sink.encode(before,'expected')
    assert rng.getstate()==before


def test_effective_navigation_caps_are_serialized_without_walltime():
    from game.systems.navigation import PathfindingBudget
    fields=['_frame_plans','_frame_expansions','_pending_queue']
    contract=tiny_contract();contract['classes']={'game.systems.navigation.PathfindingBudget':fields}
    contract['exclusions']={'game.systems.navigation.PathfindingBudget':{'_frame_ms_used':'walltime only'}}
    budget=PathfindingBudget();sink=IndependentM2Trace(contract)
    first=sink.object_record(budget,'budget')
    budget._frame_ms_used=12345.0
    assert sink.object_record(budget,'budget')==first
    budget.MAX_PLANS_PER_FRAME=7
    assert sink.object_record(budget,'budget')['fields']['effective_caps']['MAX_PLANS_PER_FRAME']==7


def test_real_event_bus_tap_records_reentrant_delivery_and_restores_bindings():
    from game.events import EventBus
    from ai.basic_ai import BasicAI
    class EventOnlyTrace(IndependentM2Trace):
        def capture(self,engine):
            return {'sim_ms':0}
    bus=EventBus();received=[]
    def consumer(event):
        received.append(event['type'])
        if event['type']=='first':bus.emit({'type':'second','amount':2})
    bus.subscribe('*',consumer)
    original_subscribers=list(bus._subscribers)
    engine=SimpleNamespace(headless=True,sim=SimpleNamespace(event_bus=bus,ai_controller=BasicAI(None)))
    sink=EventOnlyTrace(tiny_contract())
    with sink.attach(engine):
        bus.emit({'type':'first','amount':1});bus.emit({'not_an_event':True});bus.flush()
        assert received==['first','second']
        assert len(sink.emitted)==len(sink.delivered)==2
        assert bus._queue==[] and sink.faults==[]
    assert 'emit' not in vars(bus) and bus._subscribers==original_subscribers


def test_event_serializer_fault_is_retained_despite_bus_exception_boundary():
    from game.events import EventBus
    from ai.basic_ai import BasicAI
    class EventOnlyTrace(IndependentM2Trace):
        def capture(self,engine):return {'sim_ms':0}
    bus=EventBus();sink=EventOnlyTrace(tiny_contract())
    engine=SimpleNamespace(headless=True,sim=SimpleNamespace(event_bus=bus,ai_controller=BasicAI(None)))
    with sink.attach(engine):
        bus.emit({'type':'unregistered_payload','payload':object()});bus.flush()
    assert sink.faults and bus._queue==[]
    assert not sink.envelope(observed=False,provenance={})['comparison_ready']


@pytest.fixture
def controlled_hero():
    from game.entities.hero import Hero
    from game.sim.timebase import set_sim_now_ms
    set_sim_now_ms(0)
    hero=Hero(336,336,'warrior',hero_id='wk155-control',name='Control')
    sim=SimpleNamespace(_sim_now_ms=0,heroes=[hero],enemies=[],peasants=[],guards=[],
                        quest_givers=[],tax_collector=None)
    yield hero,sim
    set_sim_now_ms(None)


def step_at(sim,operation):
    from game.sim.timebase import set_sim_now_ms
    sim._sim_now_ms+=50;set_sim_now_ms(sim._sim_now_ms);operation()


@pytest.mark.parametrize('operation', ['layer_roundtrip','capture_roundtrip','rest_roundtrip'])
def test_actual_same_step_roundtrip_is_transfer_even_when_flags_return(controlled_hero,operation):
    from game.entities.buildings.base import Building
    hero,sim=controlled_hero
    building=Building(10,10,'warrior_guild')
    def change():
        if operation=='layer_roundtrip':hero.begin_descent('controlled',10,10);hero.begin_ascent()
        elif operation=='capture_roundtrip':hero.begin_capture(captured_at_ms=50);hero.release_capture(rescued_at_ms=50)
        else:hero.start_resting_at_building(building);hero.pop_out_of_building()
    previous_profile=sys.getprofile()
    with MotionObserver(sim) as observer:
        observer.step(lambda:step_at(sim,change))
    assert sys.getprofile() is previous_profile
    assert observer.rows[-1]['category']=='transfer'
    assert observer.rows[-1]['own_delta_provisional'] is None
    assert len(observer.transfers)>=2
    assert not hero.is_captured and hero.layer==0 and not hero.is_inside_building


def test_between_update_real_relocation_is_not_lost(controlled_hero):
    from game.sim.relocation import relocate_entity
    hero,sim=controlled_hero
    with MotionObserver(sim) as observer:
        relocate_entity(hero,(400,400))
        observer.step(lambda:step_at(sim,lambda:None))
    assert observer.rows[-1]['category']=='transfer'
    assert any(not row['during_update'] for row in observer.transfers)


def test_unmarked_between_update_move_is_unknown(controlled_hero):
    hero,sim=controlled_hero
    with MotionObserver(sim) as observer:
        observer.step(lambda:step_at(sim,lambda:None))
        hero.x+=32
        observer.step(lambda:step_at(sim,lambda:None))
    assert observer.rows[-1]['category']=='unknown_transfer_or_attribution'
    assert not observer.rows[-1]['own_motion_eligible']


def test_failed_real_exit_is_pending_not_a_committed_transfer(controlled_hero):
    from game.entities.buildings.base import Building
    hero,sim=controlled_hero;building=Building(10,10,'warrior_guild')
    world=FlatGrid(32);world.is_walkable=lambda x,y:False
    hero._navigation_world=world;hero._navigation_buildings=[building]
    hero.start_resting_at_building(building)
    with MotionObserver(sim) as observer:
        observer.step(lambda:step_at(sim,hero.pop_out_of_building))
    assert hero.is_inside_building and hero._pending_building_exit is building
    assert observer.rows[-1]['category']=='interior_or_captured'
    assert not observer.transfers


def test_neutrality_rejects_uncertified_coverage_without_running_a_cohort():
    with pytest.raises((AssertionError,KeyError)):
        compare_neutrality_traces({'comparison_ready':False},{'comparison_ready':False})


def actual_contract():
    return json.loads((Path(__file__).parents[1]/'tools/motion_quality_state_contract.json').read_text())


def test_private_route_retry_and_partial_state_changes_are_visible(controlled_hero):
    hero,_=controlled_hero
    hero.path=[(10,10),(11,10)];hero._path_partial=True
    sink=IndependentM2Trace(actual_contract())
    before=sink.object_record(hero,'hero')
    hero._path_partial=False
    assert digest(sink.object_record(hero,'hero'))!=digest(before)
    hero._path_partial=True;hero.path[1]=(11,11)
    assert digest(sink.object_record(hero,'hero'))!=digest(before)
    assert not sink.faults


def test_actual_archer_address_key_uses_stable_actor_reference(controlled_hero):
    from game.entities.enemy import SkeletonArcher
    hero,_=controlled_hero;archer=SkeletonArcher(400,400)
    archer.target=hero;archer._kite_target_key=id(hero)
    sink=IndependentM2Trace(actual_contract());key=sink.register(hero,'heroes')
    state=sink.object_record(archer,'archer')
    assert state['fields']['_kite_target_key']=={'address_relation':key}
    assert state['fields']['target']=={'ref':key}
    archer._kite_target_key=-1
    state=sink.object_record(archer,'archer')
    assert state['fields']['_kite_target_key']['coverage_fault']['reason']=='unresolved source-defined target address'


def test_equal_copies_do_not_hide_actual_movement_identity_relations(controlled_hero):
    from ai.behaviors.hunger import _MealRoute
    from game.systems import pathfinding
    hero,_=controlled_hero
    buildings=[];blocked=set();visibility=[[True]]
    world=SimpleNamespace(blocked_tree_tiles=blocked,visibility=visibility)
    sim=SimpleNamespace(world=world,_blocked_tree_tiles=blocked,buildings=buildings,heroes=[hero])
    hero._navigation_buildings=buildings;hero.target={'type':'patrol'}
    hero._meal_service_route=_MealRoute(hero.target,None,visibility,None,250)
    sink=IndependentM2Trace(actual_contract());key=sink.register(hero,'heroes')
    initial=sink.named_relations(sim)
    assert initial[key]['_meal_service_route']=={'task_is_target':True,'world_token_is_current':True}
    hero._navigation_buildings=list(buildings)
    hero._meal_service_route.task=dict(hero.target)
    hero._meal_service_route.world_token=deepcopy(visibility)
    world.blocked_tree_tiles=set(blocked)
    copied=sink.named_relations(sim)
    assert copied!=initial
    assert copied[key]['navigation_buildings_is_current'] is False
    assert copied[key]['_meal_service_route']=={'task_is_target':False,'world_token_is_current':False}
    assert copied['world_tree_set_is_sim_set'] is False


def test_profiler_suspension_preserves_actual_update_and_final_flush(monkeypatch):
    from game.engine import GameEngine
    from game.events import EventBus
    from game.sim.timebase import set_sim_now_ms
    from tools.probe_motion_quality import run_mixed
    calls=[];inside_update=[]
    original_update=GameEngine.update;original_flush=EventBus.flush
    def checked_update(engine,dt):
        active=sys.getprofile()
        assert getattr(active,'__func__',None) is MotionObserver._profile
        inside_update.append(active);calls.append('update_start')
        try:return original_update(engine,dt)
        finally:
            assert sys.getprofile() is active
            calls.append('update_end');inside_update.pop()
    def checked_flush(bus):
        if inside_update:
            assert sys.getprofile() is inside_update[-1]
            calls.append('flush')
        return original_flush(bus)
    class CheckedTrace(IndependentM2Trace):
        def __call__(self,engine):
            assert sys.getprofile() is None and not inside_update
            calls.append('sink')
            return super().__call__(engine)
    monkeypatch.setattr(GameEngine,'update',checked_update)
    monkeypatch.setattr(EventBus,'flush',checked_flush)
    previous=sys.getprofile();sink=CheckedTrace(actual_contract())
    try:
        result=run_mixed(3,observed=True,independent_trace_sink=sink,max_steps=1)
        assert result['completed_steps']==1 and not sink.faults
        assert calls[0]=='update_start' and calls[-2:]==['update_end','sink']
        assert 'flush' in calls[1:-2] and len(sink.steps)==1
    finally:
        set_sim_now_ms(None)
    assert sys.getprofile() is previous


def test_sink_exception_restores_exact_profile_and_keeps_between_step_hooks(controlled_hero):
    from tools.probe_motion_quality import sample_independent_state
    from game.sim.relocation import relocate_entity
    hero,sim=controlled_hero
    def broken_sink(engine):
        assert sys.getprofile() is None
        raise ValueError('controlled sink failure')
    prior=sys.getprofile()
    with MotionObserver(sim) as observer:
        active=sys.getprofile()
        with pytest.raises(ValueError,match='controlled sink failure'):
            sample_independent_state(SimpleNamespace(sim=sim),broken_sink,observer)
        assert sys.getprofile() is active
        relocate_entity(hero,(400,400))
        assert observer.transfers and observer.transfers[-1]['during_update'] is False
    assert sys.getprofile() is prior


def test_unobserved_sink_and_observer_refusal_preserve_prior_profiler(controlled_hero):
    from tools.probe_motion_quality import sample_independent_state
    _,sim=controlled_hero
    prior=sys.getprofile()
    def unrelated_profile(frame,event,result):pass
    sys.setprofile(unrelated_profile)
    try:
        def sink(engine):
            assert sys.getprofile() is unrelated_profile
            return 'original result'
        assert sample_independent_state(None,sink,None)=='original result'
        with pytest.raises(AssertionError,match='another profiler'):
            MotionObserver(sim).__enter__()
        assert sys.getprofile() is unrelated_profile
    finally:sys.setprofile(prior)


@pytest.mark.parametrize('initial_fault',[True,False])
def test_coverage_fault_stops_before_next_update_and_retains_partial(monkeypatch,tmp_path,controlled_hero,initial_fault):
    import tools.probe_motion_quality as probe
    import game.engine as engine_module
    _,sim=controlled_hero
    updates=[]
    class FakeEngine:
        def __init__(self,**kwargs):self.sim=sim
        def update(self,dt):updates.append(dt);step_at(sim,lambda:None)
    class FaultTrace:
        def __init__(self):self.faults=[];self.steps=[];self.initial=None
        @contextmanager
        def attach(self,engine):
            self.initial={'sim_ms':sim._sim_now_ms}
            if initial_fault:self.faults.append({'path':'controlled','reason':'initial'})
            yield self
        def __call__(self,engine):
            self.faults.append({'path':'controlled','reason':'post_update'})
            row={'sim_ms':sim._sim_now_ms,'coverage_faults':list(self.faults)}
            self.steps.append(row)
            return row
    sink=FaultTrace()
    monkeypatch.setattr(engine_module,'GameEngine',FakeEngine)
    monkeypatch.setattr(probe,'build_mixed_fixture',lambda engine:{'castle_grid':[0,0]})
    with pytest.raises(probe.M2CoverageFault):
        probe.run_mixed(3,observed=False,independent_trace_sink=sink,max_steps=4,progress_dir=tmp_path)
    assert len(updates)==(0 if initial_fault else 1)
    assert len(sink.steps)==len(updates) and sink.faults
    assert sys.getprofile() is None
    partial=json.loads((tmp_path/'partial_neutrality_trace.json').read_text())
    assert partial['purpose']=='failed_partial_state_only'
    assert partial['comparison_ready'] is False and partial['acceptance'] is None
    assert partial['coverage_faults']==sink.faults and partial['steps']==sink.steps
    assert partial['progress']['completed_positive_updates']==len(updates)
    assert partial['progress']['snapshot_count']==len(sink.steps)
    assert partial['progress']['error']['type']=='M2CoverageFault'
    latest=json.loads((tmp_path/'progress_latest_snapshot.json').read_text())
    assert latest['diagnostic_checkpoint_only'] is True
    assert latest['snapshot_index']==len(sink.steps)
    phases=[json.loads(line)['phase'] for line in (tmp_path/'progress.jsonl').read_text().splitlines()]
    assert phases==['initial','failed']


def test_real_lazy_profile_cache_preserves_stale_values_order_and_record_sharing(controlled_hero):
    from dataclasses import replace
    from game.sim.hero_profile import build_hero_profile_snapshot
    hero,_=controlled_hero
    assert not hasattr(hero,'_profile_sorted_cache')
    late=hero.remember_known_place(place_type='marketplace',display_name='Later',tile=(2,2),
                                  world_pos=(80,80),sim_time_ms=20,place_id='later')
    early=hero.remember_known_place(place_type='inn',display_name='Earlier',tile=(1,1),
                                   world_pos=(48,48),sim_time_ms=10,place_id='earlier')
    memory=hero.record_profile_memory(event_type='controlled',sim_time_ms=25,summary='Known memory')
    snapshot=build_hero_profile_snapshot(hero,None,now_ms=50)
    cache=hero._profile_sorted_cache
    assert cache==(hero._profile_memory_version,(early,late),(memory,))
    assert snapshot.known_places is cache[1] and snapshot.recent_memory is cache[2]
    sink=IndependentM2Trace(actual_contract())
    encoded=sink.object_record(hero,'hero')['fields']['_profile_sorted_cache']
    assert not sink.faults
    assert encoded['tuple'][1]['tuple']==[sink.encode(early,'early'),sink.encode(late,'late')]
    assert encoded['tuple'][2]['tuple']==[sink.encode(memory,'memory')]
    assert sink.encode(hero.known_places[early.place_id],'live')==encoded['tuple'][1]['tuple'][0]
    build_hero_profile_snapshot(hero,None,now_ms=50)
    assert hero._profile_sorted_cache is cache
    hero.record_profile_memory(event_type='new',sim_time_ms=30,summary='Cache must become stale')
    assert hero._profile_memory_version!=cache[0]
    assert sink.object_record(hero,'hero')['fields']['_profile_sorted_cache']==encoded
    assert hero._profile_sorted_cache is cache  # Serializer never refreshes the producer cache.
    build_hero_profile_snapshot(hero,None,now_ms=50)
    fresh=hero._profile_sorted_cache
    refreshed=sink.object_record(hero,'hero')['fields']['_profile_sorted_cache']
    assert refreshed!=encoded and fresh[0]==hero._profile_memory_version
    hero._profile_sorted_cache=(fresh[0],tuple(reversed(fresh[1])),fresh[2])
    assert sink.object_record(hero,'hero')['fields']['_profile_sorted_cache']!=refreshed
    hero._profile_sorted_cache=(fresh[0],(replace(early),late),fresh[2])
    assert sink.object_record(hero,'hero')['fields']['_profile_sorted_cache']!=refreshed
    assert not sink.faults


def test_real_cleric_heal_and_exterior_slot_lazy_fields_are_retained(controlled_hero):
    from game.entities.hero import Hero
    from game.entities.buildings.base import Building
    from game.systems.cleric_heal import ClericHealSystem
    from game.systems.navigation import commit_spawn_position
    hero,_=controlled_hero;hero.hp=1
    cleric=Hero(hero.x+10,hero.y,'cleric',hero_id='control-cleric',name='Cleric')
    events=[];ClericHealSystem()._run_heals([cleric,hero],events.append)
    assert hero.hp>1 and cleric._heal_seq==1 and events
    building=Building(10,10,'warrior_guild')
    commit_spawn_position(hero,building,(400,400),(hero.x,hero.y))
    sink=IndependentM2Trace(actual_contract())
    assert sink.object_record(cleric,'cleric')['fields']['_heal_seq']==1
    assert sink.object_record(building,'building')['fields']['_exterior_slot_counter']==1
    assert not sink.faults


@pytest.mark.parametrize('family',['hero','goblin','spider','archer'])
def test_common_death_marker_is_retained_and_gates_actual_event_once(controlled_hero,family):
    from game.entities.enemy import Goblin,Spider,SkeletonArcher
    from game.events import EventBus
    from game.sim.combat_feedback import emit_new_deaths
    hero,_=controlled_hero
    unit=hero if family=='hero' else {'goblin':Goblin,'spider':Spider,'archer':SkeletonArcher}[family](400,400)
    unit.hp=0;bus=EventBus()
    sim=SimpleNamespace(heroes=[unit] if family=='hero' else [],
                        enemies=[] if family=='hero' else [unit],event_bus=bus,_sim_now_ms=50)
    sink=IndependentM2Trace(actual_contract())
    assert not hasattr(unit,'_presentation_death_notified')
    before=sink.object_record(unit,'unit')
    emit_new_deaths(sim)
    after=sink.object_record(unit,'unit')
    assert after['fields']['_presentation_death_notified'] is True and after!=before
    assert len(bus._queue)==1
    emit_new_deaths(sim)
    assert len(bus._queue)==1 and sink.object_record(unit,'unit')==after
    unit._presentation_death_notified=False
    assert sink.object_record(unit,'unit')!=after
    emit_new_deaths(sim)
    assert len(bus._queue)==2 and unit._presentation_death_notified is True
    assert not sink.faults
