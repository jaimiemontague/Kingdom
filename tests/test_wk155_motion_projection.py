"""Actual movement/transfer producers and passive-observer projection controls."""
from dataclasses import asdict, FrozenInstanceError
from types import SimpleNamespace

import pytest

from game.entities.hero import Hero, HeroState
from game.sim.motion_presentation import MotionPresentation
from game.sim.render_dto import unit_dto_from
from game.sim.timebase import set_sim_now_ms, set_time_multiplier
from game.sim_engine import SimEngine
from tools.probe_motion_quality import FlatGrid, MotionObserver


@pytest.fixture
def scene():
    set_sim_now_ms(0)
    sim = SimpleNamespace(_sim_now_ms=0, heroes=[], enemies=[], peasants=[], guards=[],
                          quest_givers=[], tax_collector=None, world=FlatGrid(32),
                          buildings=[], _motion_presentation=MotionPresentation())
    def hero(x=336, y=336, name=None):
        actor = Hero(x, y, 'warrior', hero_id=name or f'projection-{len(sim.heroes)}')
        sim.heroes.append(actor)
        return actor
    yield sim, hero
    set_sim_now_ms(None)


def step(sim, early=lambda: None, late=lambda: None, dt=.05):
    sim._motion_presentation.begin(sim)
    sim._sim_now_ms += round(dt * 1000)
    set_sim_now_ms(sim._sim_now_ms)
    early()
    SimEngine._apply_entity_separation(sim, dt)
    late()
    sim._motion_presentation.finish(sim)


def project(sim, actor, kind='hero'):
    motion = sim._motion_presentation.project(actor, kind, sim._sim_now_ms, world=sim.world)
    return unit_dto_from(actor, kind, motion=motion)


@pytest.mark.parametrize('moving', [False, True])
def test_actual_hero_move_and_committed_shove_match_passive_observer(scene, moving):
    sim, hero = scene
    actor = hero()
    hero(344, 336)
    with MotionObserver(sim) as observer:
        observer.step(lambda: step(sim, early=lambda: actor.move_towards(500,336,.05) if moving else None))
    row = next(row for row in observer.rows if row['incarnation'] == observer.identity(actor))
    dto = project(sim, actor)
    assert any(abs(v) > 0 for v in row['separation_delta'])
    assert dto.own_motion_samples[-1] == pytest.approx((50, *row['own_delta_provisional']))
    assert dto.own_motion_total_px == pytest.approx(row['own_delta_provisional'])
    assert (dto.own_motion_total_px != (0.0,0.0)) is moving
    assert dto.previous_ground_sample is None  # Initial state was not a completed update.


@pytest.mark.parametrize('outcome', ['slide', 'veto'])
def test_real_legal_push_commit_not_request_is_subtracted(scene, outcome):
    sim, hero = scene
    actor = hero(31,31)
    hero(26,26)
    sim.world.is_walkable = (lambda x,y:(x,y)!=(1,1)) if outcome=='slide' else (lambda x,y:(x,y)==(0,0))
    with MotionObserver(sim) as observer:
        observer.step(lambda: step(sim))
    push = next(p for p in observer.pushes if p['incarnation']==observer.identity(actor))
    assert push['accepted'] != push['requested']
    assert push['endpoint_commit_verified']
    assert project(sim, actor).own_motion_samples == ((50,0.0,0.0),)


def test_uncommitted_push_return_is_not_subtracted(scene):
    from game.sim.separation import _legal_push
    sim, hero = scene
    actor = hero()
    step(sim, early=lambda:_legal_push(sim.world,set(),actor,2,3))
    assert (actor.x,actor.y)==(336,336)
    assert project(sim,actor).own_motion_total_px==(0.0,0.0)


def test_real_collector_late_update_matches_passive_motion(scene):
    from game.entities.building import Castle
    from game.entities.tax_collector import TaxCollector, CollectorState
    from game.systems.navigation import get_pathfinding_budget
    sim, hero = scene
    hero(900,900)
    castle = Castle(3,3)
    sim.buildings = [castle]
    actor = sim.tax_collector = TaxCollector(castle)
    actor.x,actor.y=600,600
    actor.state=CollectorState.RETURNING
    actor._needs_departure_repair=False
    economy=SimpleNamespace(player_gold=0,total_tax_collected=0)
    with MotionObserver(sim) as observer:
        for _ in range(2):
            get_pathfinding_budget().begin_frame()
            before=(sim._sim_now_ms,actor.x,actor.y)
            observer.step(lambda:step(sim,late=lambda:actor.update(.05,sim.buildings,economy,sim.world)))
    row=next(r for r in reversed(observer.rows) if r['incarnation']==observer.identity(actor))
    dto=project(sim,actor,'tax_collector')
    assert any(abs(v)>0 for v in row['own_delta_provisional'])
    assert dto.own_motion_samples[-1]==pytest.approx((100,*row['own_delta_provisional']))
    assert dto.previous_ground_sample==before


def test_recovery_discards_the_whole_interval_not_only_recovery_vector(scene):
    from game.entities.building import Building
    from game.sim.relocation import unit_roster
    sim,hero=scene
    actor=hero()
    sim.buildings=[Building(10,10,'projection_control')]
    actor.state,actor.target_position=HeroState.MOVING,(500,500)
    key=next(k for k,e in unit_roster(sim) if e is actor)
    sim._placement_recovery_records={key:{'entity':actor,'progress_ms':0,'position':(336,336)}}
    sim._sim_now_ms=6000
    with MotionObserver(sim) as observer:
        observer.step(lambda:step(sim))
    assert actor._relocation_seq>0 and (actor.x,actor.y)!=(336,336)
    assert observer.rows[-1]['category']=='transfer'
    dto=project(sim,actor)
    assert dto.own_motion_total_px is None and dto.own_motion_samples==()
    assert dto.previous_ground_sample is None


def test_actual_same_update_indoor_entry_exit_invalidates_matching_final_flags(scene):
    from game.entities.building import Building
    sim,hero=scene
    actor=hero()
    building=Building(20,20,'projection_control')
    sim.buildings=[building]
    actor.bind_navigation_context(sim.world,sim.buildings)
    step(sim)
    old=project(sim,actor)
    def transfer():
        actor.enter_building_briefly(building)
        actor.pop_out_of_building()
    step(sim,late=transfer)
    assert not actor.is_inside_building
    assert actor._motion_transfer_seq>=2
    dto=project(sim,actor)
    assert dto.motion_epoch!=old.motion_epoch
    assert dto.own_motion_total_px is None and dto.previous_ground_sample is None
    step(sim,early=lambda:actor.move_towards(actor.x+100,actor.y,.05))
    assert project(sim,actor).own_motion_samples[-1][1]>0


@pytest.mark.parametrize('count',[2,4])
def test_unobserved_multiple_steps_keep_latest_actual_ground_and_three_samples(scene,count):
    sim,hero=scene
    actor=hero()
    step(sim)
    for i in range(count):
        before=(sim._sim_now_ms,actor.x,actor.y)
        step(sim,early=lambda:actor.move_towards(actor.x+100,actor.y,.05))
    dto=project(sim,actor)
    assert dto.previous_ground_sample==before
    assert len(dto.own_motion_samples)==min(3,count+1)
    assert [s[0] for s in dto.own_motion_samples]==list(range(max(1,count-1)*50,(count+2)*50,50))
    assert dto.own_motion_samples[-1][0]==sim._sim_now_ms


def test_actual_variable_steps_and_zero_dt_do_not_invent_fifty_ms(scene):
    sim,hero=scene
    actor=hero()
    step(sim,dt=0)
    assert project(sim,actor).own_motion_samples==()
    step(sim,dt=.017)
    assert project(sim,actor).previous_ground_sample is None
    step(sim,dt=.1)
    dto=project(sim,actor)
    assert dto.previous_ground_sample==(17,336.0,336.0)
    assert dto.own_motion_samples==((17,0.0,0.0),(117,0.0,0.0))


@pytest.mark.parametrize('reset',['relocation','layer_roundtrip','world','clock','unmarked_position'])
def test_between_step_reset_is_visible_in_pure_projection(scene,reset):
    from game.sim.relocation import relocate_entity
    sim,hero=scene
    actor=hero()
    step(sim)
    step(sim)
    old=project(sim,actor)
    if reset=='relocation':relocate_entity(actor,(700,700))
    elif reset=='layer_roundtrip':
        actor.begin_descent('real_transition_control',0,0)
        actor.begin_ascent()
    elif reset=='world':sim.world=FlatGrid(32)
    elif reset=='clock':sim._sim_now_ms=0
    else:actor.x+=1
    record=sim._motion_presentation._records[id(actor)]
    before=dict(vars(record))
    for _ in range(3):
        dto=project(sim,actor)
        assert dto.motion_epoch!=old.motion_epoch
        assert dto.own_motion_total_px is None and dto.own_motion_samples==()
        assert dto.previous_ground_sample is None
    assert vars(record)==before


def test_actor_reuse_and_death_prune_bounded_records(scene):
    sim,hero=scene
    actor=hero(name='reused')
    step(sim)
    epoch=project(sim,actor).motion_epoch
    for _ in range(12):
        actor.hp=0
        sim.heroes=[]
        step(sim)
        assert not sim._motion_presentation._records
        actor=hero(name='reused')
        step(sim)
        assert project(sim,actor).motion_epoch!=epoch
        epoch=project(sim,actor).motion_epoch
        assert len(sim._motion_presentation._records)==1


@pytest.mark.parametrize('kind',['hero','enemy','guard','peasant','tax_collector'])
def test_dto_cooldown_units_defaults_and_primitives_do_not_write_back(kind):
    entity=SimpleNamespace(x=1,y=2,attack_cooldown=0.123456789,
                           attack_cooldown_max=1.23456789,attack_seq=7,
                           _last_strike_time_ms=0)
    before=dict(vars(entity))
    dto=unit_dto_from(entity,kind)
    scale=1000 if kind=='guard' else 1
    assert dto.attack_cooldown_remaining_ms==entity.attack_cooldown*scale
    assert dto.attack_cooldown_duration_ms==entity.attack_cooldown_max*scale
    assert dto.attack_seq==7 and dto.last_strike_time_ms==0
    assert dto.own_motion_total_px is None and dto.previous_ground_sample is None
    assert vars(entity)==before
    with pytest.raises(FrozenInstanceError):dto.motion_epoch=9
    assert unit_dto_from(SimpleNamespace(x=0,y=0),kind).last_strike_time_ms==-1


@pytest.fixture
def engine():
    import pygame
    from game.engine import GameEngine
    from tools.probe_motion_quality import build_mixed_fixture
    engine=GameEngine(headless=True)
    engine.audio_system=None
    build_mixed_fixture(engine)
    set_time_multiplier(1.0)
    yield engine
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    _clear_global_render_caches()
    pygame.quit()


def test_actual_full_engine_m2_projection_matches_passive_four_steps(engine):
    from tools.probe_motion_quality import roster
    sim=engine.sim
    with MotionObserver(sim) as observer:
        for tick in range(4):
            prior={id(e):(sim._sim_now_ms,e.x,e.y) for e in roster(sim).values()}
            observer.step(lambda:engine.update(.05))
            snap=engine.build_snapshot()
            dtos={d.entity_id:d for d in (*snap.hero_dtos,*snap.enemy_dtos,*snap.peasant_dtos,*snap.guard_dtos)}
            for kind_entity,entity in roster(sim).items():
                rows=[r for r in observer.rows if r['time_ms']==sim._sim_now_ms and r['incarnation']==observer.identity(entity)]
                if not rows or rows[-1].get('own_delta_provisional') is None:continue
                row=rows[-1]
                kind=kind_entity.split(':')[0]
                dto=snap.tax_collector_dto if kind=='tax_collector' else dtos[unit_dto_from(entity,kind).entity_id]
                if row['before']['inside'] or row['after']['inside']:continue
                assert dto.own_motion_samples[-1]==pytest.approx((sim._sim_now_ms,*row['own_delta_provisional']),abs=1e-6)
                if tick and dto.previous_ground_sample is not None:
                    assert dto.previous_ground_sample==prior[id(entity)]
                assert len(dto.own_motion_samples)<=3
            state_before={k:dict(vars(v)) for k,v in sim._motion_presentation._records.items()}
            assert engine.build_snapshot().hero_dtos==snap.hero_dtos
            assert state_before=={k:vars(v) for k,v in sim._motion_presentation._records.items()}


def test_actual_scheduler_jump_and_paused_relocation_keep_latest_ground(engine):
    from game.sim.relocation import relocate_entity
    actor=engine.heroes[0]
    engine.tick_simulation(.05)
    engine.tick_simulation(.2)
    assert engine._last_frame_sim_ticks==4
    dto=next(d for d in engine.build_snapshot().hero_dtos if d.entity_id==actor.hero_id)
    assert dto.previous_ground_sample[0]==engine.sim._sim_now_ms-50
    old=asdict(dto)
    engine.paused=True
    before_clock=(engine.sim._sim_now_ms,engine._sim_tick_counter)
    assert relocate_entity(actor,(actor.x+32,actor.y))
    engine.tick_simulation(.2)
    dto=next(d for d in engine.build_snapshot().hero_dtos if d.entity_id==actor.hero_id)
    assert (engine.sim._sim_now_ms,engine._sim_tick_counter)==before_clock
    assert dto.relocation_seq>old['relocation_seq']
    assert dto.motion_epoch!=old['motion_epoch']
    assert dto.previous_ground_sample is None and dto.own_motion_total_px is None


def test_actual_end_flush_transfer_suppresses_pre_flush_history(engine):
    actor=engine.heroes[0]
    engine.update(.05)
    home=actor.home_building
    engine.event_bus.subscribe('projection_transfer',lambda event:actor.enter_building_briefly(home))
    engine.event_bus.emit({'type':'projection_transfer'})
    engine.update(.05)
    dto=next(d for d in engine.build_snapshot().hero_dtos if d.entity_id==actor.hero_id)
    assert actor.is_inside_building and dto.is_inside_building
    assert dto.own_motion_total_px is None and dto.previous_ground_sample is None
