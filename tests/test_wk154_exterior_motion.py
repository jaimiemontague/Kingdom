"""Actual exterior callers reject retained crossings and complete their tasks."""
from types import SimpleNamespace
import pytest
from game.entities.hero import Hero,HeroState
from game.entities.peasant import Peasant
from game.entities.builder_peasant import BuilderPeasant,BuilderPeasantPhase as Phase
from game.entities.guard import Guard,GuardState
from game.entities.tax_collector import TaxCollector,CollectorState
from game.entities.enemy import Goblin
from game.entities.buildings.base import Building
from game.entities.buildings.castle import Castle
from game.entities.buildings.guilds import WarriorGuild
from game.entities.neutral_buildings import House
from game.sim import timebase
from game.systems import navigation as nav,pathfinding
from game.world import Visibility


class Grid:
    width=height=64
    def __init__(self):
        self.blocked=set();self.closed=False
        self.visibility=[[Visibility.SEEN]*64 for _ in range(64)]
    def world_to_grid(self,x,y): return int(x//32),int(y//32)
    def is_walkable(self,x,y): return not self.closed and 0<=x<64 and 0<=y<64 and (x,y) not in self.blocked


class Path(list):
    def __init__(self,*args): super().__init__(*args);self.pops=0
    def pop(self,*args): self.pops+=1;return super().pop(*args)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(timebase,'_SIM_NOW_MS',10000)
    monkeypatch.setattr(nav,'_pathfinding_budget',nav.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()


def step(actor,run,world,buildings,monkeypatch,tick,dt=.1):
    monkeypatch.setattr(timebase,'_SIM_NOW_MS',10000+round(tick*dt*1000))
    nav.get_pathfinding_budget().begin_frame();before=(actor.x,actor.y)
    run(dt)
    assert nav.is_legal_motion_segment(world,buildings,before,(actor.x,actor.y))


def caller(kind):
    world=Grid();castle=Castle(2,20);plot=House(12,1,is_constructed=False)
    obstacle=Building(3,1,'temple');obstacle.size=(3,3)
    buildings=[castle,plot,obstacle]
    economy=SimpleNamespace(player_gold=0,total_tax_collected=0)
    if kind=='worker':
        plot.requires_builder_peasant=False
        actor=Peasant(94,80);actor.target_building=plot
        run=lambda dt:actor.update(dt,dict(world=world,buildings=buildings,castle=castle))
    elif kind in ('builder','waiting_builder'):
        actor=BuilderPeasant(94,80,castle=castle,target_building=plot)
        actor.phase=Phase.MOVE_TO_PLOT if kind=='builder' else Phase.WAIT_ON_PLOT_NO_TREES
        actor.wood_inventory=100
        run=lambda dt:actor.update(dt,dict(world=world,buildings=buildings,castle=castle))
    elif kind=='guard':
        actor=Guard(94,80);target=Goblin(270,80);actor.target=target
        # WK155 R3: guard goals are purpose-tagged tile keys; seed the retained
        # route in the current format so the rejection contract (not the
        # pixel->tile key migration replan) is what this exercises.
        actor.path=Path([(112,80),(240,80)]);actor._path_goal=('chase',*world.world_to_grid(270,80))
        run=lambda dt:actor.update(dt,[target],world,buildings)
        return actor,world,buildings,run,target,economy
    else:
        guild=WarriorGuild(12,1)
        if kind=='collector_return': castle=Castle(12,1);buildings[:]=[castle,obstacle]
        else: buildings[:]=[castle,guild,obstacle]
        actor=TaxCollector(castle);actor.x,actor.y=94,80;actor._needs_departure_repair=False
        actor.state=CollectorState.RETURNING if kind=='collector_return' else CollectorState.MOVING_TO_GUILD
        actor.target_guild=None if kind=='collector_return' else guild
        actor.carried_gold=12 if kind=='collector_return' else 0
        site=castle if kind=='collector_return' else guild
        tile=nav.best_adjacent_tile(world,buildings,site,actor.x,actor.y)
        goal=((tile[0]+.5)*32,(tile[1]+.5)*32)
        # WK155 R3: collector goals are tile-keyed now.
        actor._path_goal=world.world_to_grid(*goal);actor.path=Path([(112,80),goal])
        run=lambda dt:actor.update(dt,buildings,economy,world)
        return actor,world,buildings,run,site,economy
    point=nav.exterior_destination_for(actor,world,buildings,plot,(plot.center_x,plot.center_y))
    actor.path=Path([(112,80),point]);actor._path_goal=world.world_to_grid(*point)
    return actor,world,buildings,run,plot,economy


@pytest.mark.parametrize('kind',['worker','builder','waiting_builder','guard','collector_out','collector_return'])
def test_actual_retained_route_rejects_crossing_before_waypoint_pop(kind):
    actor,world,buildings,run,_,_=caller(kind)
    before=(actor.x,actor.y);path=actor.path
    nav.get_pathfinding_budget().begin_frame();run(.1)
    assert (actor.x,actor.y)==before and path.pops==0
    assert not actor.path and actor._path_goal is None


@pytest.mark.parametrize('kind',['worker','builder','waiting_builder','guard','collector_out','collector_return'])
def test_actual_callers_replan_and_reach_work_combat_or_collection(kind,monkeypatch):
    actor,world,buildings,run,site,economy=caller(kind)
    for tick in range(400):
        step(actor,run,world,buildings,monkeypatch,tick)
        if kind in ('worker','builder') and site.is_constructed: break
        if kind=='waiting_builder' and actor._adjacent_to_building(site): break
        if kind=='guard' and site.hp<site.max_hp: break
        if kind=='collector_out' and actor.state==CollectorState.COLLECTING: break
        if kind=='collector_return' and economy.player_gold==12: break
    if kind in ('worker','builder'): assert site.is_constructed
    elif kind=='waiting_builder': assert actor._adjacent_to_building(site) and actor.phase==Phase.WAIT_ON_PLOT_NO_TREES
    elif kind=='guard': assert site.hp<site.max_hp and actor.state==GuardState.ATTACKING
    elif kind=='collector_out': assert actor.state==CollectorState.COLLECTING
    else:
        assert economy.player_gold==economy.total_tax_collected==12 and actor.carried_gold==0
        for _ in range(5):run(.1)
        assert economy.player_gold==12


def test_hero_old_corner_step_rejects_then_strict_route_progresses(monkeypatch):
    world=Grid();building=Building(3,1,'warrior_guild');building.size=(2,2)
    hero=Hero(95.5563491861017,95.5563491861017,hero_id='corner_control')
    hero.state=HeroState.MOVING;hero.target_position=(240,112)
    hero.path=Path([(112,112),(144,112),(240,112)]);hero._path_goal=(7,3)
    point=(hero.x,hero.y);path=hero.path
    hero.update(1/60,dict(world=world,buildings=[building]))
    assert (hero.x,hero.y)==point and path.pops==0
    for tick in range(250):
        step(hero,lambda dt:hero.update(dt,dict(world=world,buildings=[building])),world,[building],monkeypatch,tick,1/60)
        if hero.distance_to(240,112)<3:break
    assert hero.distance_to(240,112)<3


def test_refuge_trip_checks_other_buildings_then_departs_to_actual_work(monkeypatch):
    world=Grid();castle=Castle(12,1)
    obstacle=Building(3,1,'temple');obstacle.size=(3,3)
    buildings=[castle,obstacle];worker=Peasant(16,80)
    state=dict(world=world,buildings=buildings,castle=castle)
    for tick in range(300):
        castle.last_damage_time_ms=10000+tick*100
        step(worker,lambda dt:worker.update(dt,state),world,[obstacle],monkeypatch,tick)
        if worker.is_inside_castle:break
    assert worker.is_inside_castle and (worker.x,worker.y)==(castle.center_x,castle.center_y)
    plot=House(12,8,is_constructed=False);plot.requires_builder_peasant=False;buildings.append(plot)
    worker.update(.1,state)
    assert not worker.is_inside_castle
    assert nav.is_legal_motion_segment(world,buildings,(worker.x,worker.y),(worker.x,worker.y))
    for tick in range(300,600):
        step(worker,lambda dt:worker.update(dt,state),world,buildings,monkeypatch,tick)
        if plot.is_constructed:break
    assert plot.is_constructed


def test_refuge_departure_without_space_keeps_interior_state_and_retries():
    world=Grid();castle=Castle(12,1);plot=House(12,8,is_constructed=False)
    worker=Peasant(castle.center_x,castle.center_y);worker.is_inside_castle=True
    state=dict(world=world,buildings=[castle,plot],castle=castle);point=(worker.x,worker.y)
    world.closed=True;worker.update(.1,state)
    assert worker.is_inside_castle and (worker.x,worker.y)==point and not getattr(worker,'_relocation_seq',0)
    world.closed=False;worker.update(.1,state)
    assert not worker.is_inside_castle and worker._relocation_seq==1


def test_collector_roundtrip_collects_and_deposits_once(monkeypatch):
    world=Grid();castle=Castle(2,1);guild=WarriorGuild(12,1);guild.stored_tax_gold=42
    obstacle=Building(7,1,'temple');obstacle.size=(3,3)
    buildings=[castle,guild,obstacle];actor=TaxCollector(castle)
    economy=SimpleNamespace(player_gold=0,total_tax_collected=0)
    for tick in range(600):
        monkeypatch.setattr(timebase,'_SIM_NOW_MS',10000+tick*100);nav.get_pathfinding_budget().begin_frame()
        before=(actor.x,actor.y);revision=getattr(actor,'_relocation_seq',0)
        actor.update(.1,buildings,economy,world)
        if getattr(actor,'_relocation_seq',0)==revision and actor.state!=CollectorState.WAITING and tick>1:
            assert nav.is_legal_motion_segment(world,buildings,before,(actor.x,actor.y))
        if economy.player_gold:break
    assert economy.player_gold==economy.total_tax_collected==actor.total_collected==42
    assert guild.stored_tax_gold==actor.carried_gold==0
    for _ in range(5):actor.update(.1,buildings,economy,world)
    assert economy.player_gold==42


@pytest.mark.parametrize('kind',['worker','builder','waiting_builder','guard','collector_out','collector_return'])
def test_unobstructed_retained_steps_keep_original_arithmetic(kind):
    actor,world,buildings,run,_,_=caller(kind)
    buildings[:]=[b for b in buildings if b.building_type!='temple']
    expected=SimpleNamespace(x=actor.x,y=actor.y,speed=actor.speed,path=list(actor.path))
    nav.follow_path(expected,.1,arrive_radius=0 if kind in ('worker','builder','waiting_builder') else 10)
    run(.1)
    assert (actor.x,actor.y,actor.path)==(expected.x,expected.y,expected.path)


@pytest.mark.parametrize('kind',['guard','collector_out','collector_return'])
def test_deferred_goal_change_keeps_legal_old_route(kind):
    actor,world,buildings,run,_,_=caller(kind)
    buildings[:]=[b for b in buildings if b.building_type!='temple']
    # WK155 R3: a changed goal in the CURRENT key format (guard keys carry
    # their destination purpose) with an exhausted budget must defer and keep
    # following the retained legal route.
    stale=('chase',-1,-1) if kind=='guard' else (-1,-1)
    actor._path_goal=stale
    old=actor.path
    nav.get_pathfinding_budget()._frame_plans=nav.PathfindingBudget.MAX_PLANS_PER_FRAME
    run(.01)
    assert actor.path is old and actor.x>94
    assert actor._path_goal==stale
    assert nav.get_pathfinding_budget()._frame_plans==nav.PathfindingBudget.MAX_PLANS_PER_FRAME


def test_checked_follower_keeps_waypoint_when_early_pop_would_cut_corner():
    world=Grid();obstacle=Building(3,2,'temple');obstacle.size=(1,1)
    actor=SimpleNamespace(x=78.,y=78.,speed=60.,path=Path([(80,80),(112,112)]),_path_goal=(3,3))
    path=actor.path
    nav.follow_path(actor,.01,world=world,buildings=[obstacle],validate_step=True)
    assert actor.path is path and path.pops==0
    assert actor.x>78 and actor.y>78
    # Default unvalidated clients retain their exact historic early-pop behavior.
    other=SimpleNamespace(x=78.,y=78.,speed=60.,path=Path([(80,80),(112,112)]))
    nav.follow_path(other,.01)
    assert other.path==[(112,112)]


def test_hero_far_obstacle_route_cannot_be_undone_by_next_direct_step(monkeypatch):
    world=Grid();obstacle=Building(3,1,'temple');obstacle.size=(3,3)
    hero=Hero(94,80,hero_id='far_route');hero.state=HeroState.MOVING;hero.target_position=(1104,80)
    goal=hero.target_position
    for tick in range(600):
        step(hero,lambda dt:hero.update(dt,dict(world=world,buildings=[obstacle])),world,[obstacle],monkeypatch,tick,.05)
        if hero.distance_to(*goal)<3:break
    assert hero.distance_to(*goal)<3 and hero.target_position==goal


@pytest.mark.parametrize('held_by',['budget','throttle'])
def test_hero_far_detour_survives_empty_deferred_or_throttled_route(held_by,monkeypatch):
    world=Grid();obstacle=Building(3,1,'temple');obstacle.size=(3,3)
    hero=Hero(94,80,hero_id='far_wait');hero.state=HeroState.MOVING;hero.target_position=(1104,80)
    if held_by=='budget':nav.get_pathfinding_budget()._frame_plans=nav.PathfindingBudget.MAX_PLANS_PER_FRAME
    else:hero._path_last_replan_ms=timebase.now_ms()
    point=(hero.x,hero.y)
    hero.update(.05,dict(world=world,buildings=[obstacle]))
    assert (hero.x,hero.y)==point and hero._direct_obstacle_route is not None
    for tick in range(1,600):
        step(hero,lambda dt:hero.update(dt,dict(world=world,buildings=[obstacle])),world,[obstacle],monkeypatch,tick,.05)
        if hero.distance_to(1104,80)<3:break
    assert hero.distance_to(1104,80)<3


def test_actual_placement_blocks_retained_builder_route_without_relocating_exterior_actor(monkeypatch):
    from game.engine import GameEngine
    import pygame
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    engine=GameEngine(headless=True);engine.audio_system=None
    try:
        for y in range(15,32):
            for x in range(15,32):engine.world.set_tile(x,y,0)
        castle=next(b for b in engine.buildings if b.building_type=='castle')
        plot=House(25,20,is_constructed=False);engine.buildings.append(plot)
        actor=BuilderPeasant(638,656,castle=castle,target_building=plot)
        actor.phase=Phase.MOVE_TO_PLOT;actor.wood_inventory=100;engine.peasants.append(actor)
        point=nav.exterior_destination_for(actor,engine.world,engine.buildings,plot,(plot.center_x,plot.center_y))
        actor.path=Path([(656,656),point]);actor._path_goal=engine.world.world_to_grid(*point)
        original=(actor.x,actor.y);path=actor.path
        engine.building_menu.selected_building='temple';engine.economy.player_gold=10000
        engine.place_building(20,20)
        assert (actor.x,actor.y)==original and not getattr(actor,'_relocation_seq',0)
        actor.update(.1,dict(world=engine.world,buildings=engine.buildings,castle=castle))
        assert (actor.x,actor.y)==original and path.pops==0
        for tick in range(400):
            step(actor,lambda dt:actor.update(dt,dict(world=engine.world,buildings=engine.buildings,castle=castle)),
                 engine.world,engine.buildings,monkeypatch,tick)
            if plot.is_constructed:break
        assert plot.is_constructed and not getattr(actor,'_relocation_seq',0)
    finally:
        _clear_global_render_caches();pygame.quit()


def test_public_builder_spawn_departs_transactionally_after_bounded_no_space_retry(monkeypatch):
    world=Grid();castle=Castle(4,4);plot=House(12,4,is_constructed=False)
    actor=BuilderPeasant.spawn_from_castle(castle=castle,target_building=plot)
    state=dict(world=world,buildings=[castle,plot],castle=castle)
    calls=[];original=nav.repair_spawn_position
    def observed(*args):calls.append(timebase.now_ms());return original(*args)
    monkeypatch.setattr(nav,'repair_spawn_position',observed)
    world.closed=True;point=(actor.x,actor.y);actor.update(.1,state)
    assert actor._needs_departure_repair and (actor.x,actor.y)==point and calls==[10000]
    assert not getattr(actor,'_relocation_seq',0) and actor.phase==Phase.MOVE_TO_PLOT
    world.closed=False;monkeypatch.setattr(timebase,'_SIM_NOW_MS',10249);actor.update(.1,state)
    assert calls==[10000] and (actor.x,actor.y)==point
    monkeypatch.setattr(timebase,'_SIM_NOW_MS',10250);actor.update(.1,state)
    assert calls==[10000,10250] and not actor._needs_departure_repair and actor._relocation_seq==1
    assert nav.is_legal_motion_segment(world,state['buildings'],(actor.x,actor.y),(actor.x,actor.y))
    assert actor.target_building is plot and actor.wood_inventory==0


def test_already_preflighted_builder_departure_keeps_coordinates_and_counters():
    world=Grid();castle=Castle(4,4);plot=House(12,4,is_constructed=False)
    actor=BuilderPeasant.spawn_from_castle(castle=castle,target_building=plot)
    buildings=[castle,plot]
    assert nav.repair_spawn_position(actor,world,buildings,castle)
    before=(actor.x,actor.y,actor._relocation_seq,castle._exterior_slot_counter)
    actor.update(0,dict(world=world,buildings=buildings,castle=castle))
    assert (actor.x,actor.y,actor._relocation_seq,castle._exterior_slot_counter)==before
    assert not actor._needs_departure_repair


def test_cancelled_public_builder_can_finish_own_home_without_departure():
    world=Grid();castle=Castle(4,4);plot=House(12,4,is_constructed=False)
    actor=BuilderPeasant.spawn_from_castle(castle=castle,target_building=plot)
    plot.hp=0;point=(actor.x,actor.y)
    actor.update(0,dict(world=world,buildings=[castle,plot],castle=castle))
    assert actor.phase==Phase.DESPAWN and actor.should_despawn and (actor.x,actor.y)==point
    assert not getattr(actor,'_relocation_seq',0)
