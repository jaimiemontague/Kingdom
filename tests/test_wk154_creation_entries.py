"""Actual creation transactions preserve legal plans and defer blocked births."""
from types import SimpleNamespace
import random

import pytest

from config import MAP_WIDTH, MAP_HEIGHT, TILE_SIZE
from game.entities.hero import Hero, HeroState
from game.entities.enemy import Goblin, GoblinWarchief
import game.entities.enemy as enemy_module
import game.entities.buildings.base as building_module
from game.entities.buildings.castle import Castle
from game.entities.neutral_buildings import House, FoodStand
from game.entities.buildings.base import Building
from game.events import EventBus
from game.sim.placement import is_legal_point
from game.systems.pathfinding import blocked_tiles_for, invalidate_blocked_cache
from game.systems.neutral_buildings import NeutralBuildingSystem
from game.systems.spawner import EnemySpawner
from game.systems.wave_events import WaveEventSystem, WaveEventDef
import game.systems.wave_events as waves_module


class Grid:
    width, height = MAP_WIDTH, MAP_HEIGHT
    def __init__(self):
        self.closed = False
        self.blocked = set()
        self.open_tiles = None
        self.plot = None
        self.checks = 0
    def is_walkable(self, x, y):
        self.checks += 1
        return (0 <= x < self.width and 0 <= y < self.height and not self.closed
                and (x,y) not in self.blocked and (self.open_tiles is None or (x,y) in self.open_tiles))
    def is_buildable(self, x,y,w,h):
        return (x,y)==self.plot


@pytest.fixture(autouse=True)
def isolate_ids(monkeypatch):
    monkeypatch.setattr(enemy_module, '_next_enemy_id', 0)
    monkeypatch.setattr(building_module, '_next_building_id', 0)
    invalidate_blocked_cache()


def context(world, buildings=(), heroes=()):
    return SimpleNamespace(world=world, buildings=list(buildings), heroes=list(heroes),
                           peasants=[], enemies=[], guards=[], quest_givers=[], tax_collector=None,
                           economy=SimpleNamespace(player_gold=0), event_bus=EventBus())


def neutral_case(kind):
    world=Grid();castle=Castle(30,30)
    world.plot=(23,23) if kind=='farm' else (28,28)
    heroes=[Hero(100,100,hero_id=f'creation_{i}') for i in range(3)]
    ctx=context(world,[castle],heroes)
    if kind in ('food_stand','farm'):
        ctx.buildings.extend(House(50+i*3,50) for i in range(3))
    if kind=='farm':ctx.buildings.append(FoodStand(60,60))
    system=NeutralBuildingSystem(world);system.rng=random.Random(19)
    return system,ctx,castle


@pytest.mark.parametrize('kind',['house','food_stand','farm'])
def test_neutral_tick_preflights_two_stationary_fighting_occupants(kind):
    system,ctx,castle=neutral_case(kind)
    gx,gy=ctx.world.plot
    a,b=ctx.heroes[:2]
    for i,hero in enumerate((a,b)):
        hero.x,hero.y=gx*TILE_SIZE+10+i,gy*TILE_SIZE+12
        hero.state=HeroState.FIGHTING
        hero.target=ctx.heroes[2]
    before=[(h.state,h.target,h.hp) for h in (a,b)]
    system.update(ctx,6)
    plot=ctx.buildings[-1]
    assert plot.building_type==kind and (plot.grid_x,plot.grid_y)==(gx,gy)
    assert not plot.is_constructed and plot.hp==1
    assert all(is_legal_point(ctx.world,blocked_tiles_for(ctx.buildings),(h.x,h.y)) for h in (a,b))
    assert (int(a.x//32),int(a.y//32))!=(int(b.x//32),int(b.y//32))
    assert [(h.state,h.target,h.hp) for h in (a,b)]==before
    assert [h._relocation_seq for h in (a,b)]==[1,1]


def configured_spawner(world):
    system=EnemySpawner(world);system.rng=random.Random(41)
    system.initial_no_spawn_ms=0;system.first_wave_interval_ms=100
    system.spawn_interval=100;system._spawned_first_wave_archer=True;system.total_spawned=1
    return system


def test_actual_normal_trickle_repairs_blocked_birth_before_constructor(monkeypatch):
    world=Grid();world.blocked.add((0,20));system=configured_spawner(world)
    monkeypatch.setattr(system,'get_spawn_position',lambda:(16.,656.))
    actor,=system.spawn(.1,buildings=[])
    assert is_legal_point(world,set(),(actor.x,actor.y))
    assert (actor.x,actor.y)==(16.,624.)


@pytest.mark.parametrize('direction',['clustered_near','random_edge','all_edges'])
def test_wave_actual_plan_does_not_construct_or_trim_live_actors_without_space(direction,monkeypatch):
    world=Grid();world.closed=True;ctx=context(world)
    ctx.enemies=[GoblinWarchief(80,80),Goblin(80,80),Goblin(80,80),Goblin(80,80)]
    survivors=list(ctx.enemies);before_ids=enemy_module._next_enemy_id
    monkeypatch.setattr(waves_module,'MAX_ALIVE_ENEMIES',2)
    waves=WaveEventSystem();waves.rng=random.Random(29);waves.stagger_cap=2
    event=WaveEventDef('blocked',0,[(Goblin,2),(GoblinWarchief,1)],direction,25)
    waves._spawn_wave(event,ctx)
    assert ctx.enemies==survivors and enemy_module._next_enemy_id==before_ids
    assert len(waves._pending_spawns)==3 and waves._active_wave_enemies==[]
    assert waves._active_wave_def is event and ctx.economy.player_gold==0


@pytest.mark.parametrize('kind',['house','food_stand','farm'])
def test_plot_no_space_reserves_no_partial_move_or_constructor_and_resumes_same_choice(kind):
    system,ctx,castle=neutral_case(kind);gx,gy=ctx.world.plot
    a,b=ctx.heroes[:2]
    for actor in (a,b):actor.x,actor.y=(gx+.5)*32,(gy+.5)*32
    # One possible relocation succeeds in the pure plan; the second cannot fit.
    ctx.world.open_tiles={(gx,gy-1)}
    before=(list(ctx.buildings),list(ctx.peasants),building_module._next_building_id,
            [(h.x,h.y,h.state,h.target) for h in (a,b)])
    system.update(ctx,6)
    rng=system.rng.getstate();pending=system._pending_plot
    assert pending==(kind,gx,gy)
    assert (ctx.buildings,ctx.peasants,building_module._next_building_id,
            [(h.x,h.y,h.state,h.target) for h in (a,b)])==before
    assert all(not getattr(h,'_relocation_seq',0) for h in (a,b))
    assert not getattr(castle,'_exterior_slot_counter',0)
    for dt in (.1,5.9,6):system.update(ctx,dt)
    assert system.rng.getstate()==rng and system._pending_plot==pending
    assert building_module._next_building_id==before[2]
    ctx.world.open_tiles=None
    system.update(ctx,6)
    assert len(ctx.buildings)==len(before[0])+1 and system._pending_plot is None
    assert (ctx.buildings[-1].grid_x,ctx.buildings[-1].grid_y)==(gx,gy)
    assert system.rng.getstate()==rng and [h._relocation_seq for h in (a,b)]==[1,1]
    assert len(ctx.peasants)==1
    system.update(ctx,0)
    assert len(ctx.buildings)==len(before[0])+1 and len(ctx.peasants)==1


@pytest.mark.parametrize('roster',['enemies','peasants','guards','quest_givers','tax_collector'])
def test_full_context_protects_each_real_nonhero_roster(roster):
    from game.entities.peasant import Peasant
    from game.entities.guard import Guard
    from game.entities.quest_giver import QuestGiver
    from game.entities.tax_collector import TaxCollector
    system,ctx,castle=neutral_case('house');gx,gy=ctx.world.plot
    makers={'enemies':lambda:Goblin(0,0),'peasants':lambda:Peasant(0,0),
            'guards':lambda:Guard(0,0,castle),'quest_givers':lambda:QuestGiver(castle),
            'tax_collector':lambda:TaxCollector(castle)}
    actor=makers[roster]();actor.x,actor.y=(gx+.5)*32,(gy+.5)*32
    setattr(ctx,roster,actor if roster=='tax_collector' else [actor])
    system.update(ctx,6)
    assert actor._relocation_seq==1
    assert is_legal_point(ctx.world,blocked_tiles_for(ctx.buildings),(actor.x,actor.y))


@pytest.mark.parametrize('flag,value',[('is_inside_building',True),('is_captured',True),
                                     ('layer',-1),('hp',0),('is_inside_castle',True)])
def test_plot_keeps_intentional_interior_captured_other_layer_and_dead_actor(flag,value):
    system,ctx,_=neutral_case('house');gx,gy=ctx.world.plot
    actor=ctx.heroes[0];actor.x,actor.y=(gx+.5)*32,(gy+.5)*32;setattr(actor,flag,value)
    point=(actor.x,actor.y)
    system.update(ctx,6)
    assert ctx.buildings[-1].building_type=='house' and (actor.x,actor.y)==point
    assert not getattr(actor,'_relocation_seq',0)


def test_stale_unpublished_plot_rechecks_geometry_before_retry():
    system,ctx,_=neutral_case('house');gx,gy=ctx.world.plot
    ctx.heroes[0].x,ctx.heroes[0].y=(gx+.5)*32,(gy+.5)*32
    ctx.world.closed=True;system.update(ctx,6)
    assert system._pending_plot is not None
    obstacle=Building(gx,gy,'temple');ctx.buildings.append(obstacle)
    ctx.world.closed=False;before=len(ctx.buildings)
    system.update(ctx,6)
    assert len(ctx.buildings)==before and system._pending_plot is None


@pytest.mark.parametrize('cap',[0,1,4])
def test_normal_no_space_retains_plans_rng_ids_counters_until_bounded_drain(cap):
    world=Grid();world.closed=True;system=configured_spawner(world)
    system.enemies_per_wave=5;system.stagger_cap=cap
    assert system.spawn(.1,buildings=[])==[]
    plans=list(system._pending_spawns);rng=system.rng.getstate();ids=enemy_module._next_enemy_id
    # total_spawned has always counted plans at the interval boundary, not births.
    count=system.total_spawned;system.spawn_interval=100000
    assert len(plans)==5 and count==6 and ids==0 and system.spawn_timer==0
    for _ in range(3):
        world.checks=0
        assert system.spawn(.05,buildings=[])==[]
        assert world.checks<=546
        assert system._pending_spawns==plans and system.rng.getstate()==rng
        assert enemy_module._next_enemy_id==ids and system.total_spawned==count
    assert system.spawn_timer==150
    world.closed=False;actors=[];sizes=[]
    while system._pending_spawns:
        batch=system.spawn(0,buildings=[]);sizes.append(len(batch));actors+=batch
    assert [(type(e),e.x,e.y) for e in actors]==plans
    assert sizes==([5] if cap==0 else [1]*5 if cap==1 else [4,1])
    assert system.rng.getstate()==rng and enemy_module._next_enemy_id==ids+5
    assert system.total_spawned==count and system.spawn_timer==150
    assert system.spawn(0,buildings=[])==[]


@pytest.mark.parametrize('source',['normal','wave'])
@pytest.mark.parametrize('obstruction',['water','tree','building'])
def test_queued_birth_rechecks_changed_current_geometry(source,obstruction):
    from game.world import World, TileType
    # Use the actual terrain predicate, including mature-tree growth semantics,
    # without invoking procedural generation for this focused birth transaction.
    world=World.__new__(World);world.width=world.height=64
    world.tiles=[[TileType.GRASS]*64 for _ in range(64)]
    world.blocked_tree_tiles=None;world.tree_growth_lookup=lambda x,y:1.0
    ctx=context(world)
    system=configured_spawner(world) if source=='normal' else WaveEventSystem()
    system.stagger_cap=1
    # Existing stored plans, before a later tree or building occupies the next tile.
    system._pending_spawns=[(Goblin,656.25,656.75),(GoblinWarchief,688.25,656.75)]
    if source=='normal':first=system.spawn(0,buildings=ctx.buildings)
    else:system._drain_pending_spawns(ctx);first=list(ctx.enemies)
    assert (first[0].x,first[0].y)==(656.25,656.75)
    if obstruction=='building':
        obstacle=Building(21,20,'house');ctx.buildings=[obstacle]
    else:world.set_tile(21,20,TileType.WATER if obstruction=='water' else TileType.TREE)
    if source=='normal':second=system.spawn(0,buildings=ctx.buildings)
    else:system._drain_pending_spawns(ctx);second=ctx.enemies[1:]
    assert len(second)==1 and isinstance(second[0],GoblinWarchief)
    assert is_legal_point(world,blocked_tiles_for(ctx.buildings),(second[0].x,second[0].y))
    assert (second[0].x,second[0].y)!=(688.25,656.75) and system._pending_spawns==[]


@pytest.mark.parametrize('source',['normal','wave'])
def test_blocked_head_after_partial_batch_holds_later_plans_in_order(source):
    world=Grid();world.open_tiles={(10,10),(10,11)};ctx=context(world)
    system=configured_spawner(world) if source=='normal' else WaveEventSystem()
    system.stagger_cap=4
    plans=[(Goblin,336.,336.),(GoblinWarchief,1616.,1616.),(Goblin,336.,368.)]
    system._pending_spawns=list(plans)
    if source=='normal':actors=system.spawn(0,buildings=[])
    else:system._drain_pending_spawns(ctx);actors=list(ctx.enemies)
    assert len(actors)==1 and system._pending_spawns==plans[1:] and enemy_module._next_enemy_id==1
    world.open_tiles=None
    if source=='normal':actors+=system.spawn(0,buildings=[])
    else:system._drain_pending_spawns(ctx);actors=list(ctx.enemies)
    assert [(type(e),e.x,e.y) for e in actors]==plans and system._pending_spawns==[]


def test_explicit_empty_geometry_list_checks_birth_but_omitted_standalone_context_is_legacy():
    world=Grid();world.closed=True
    a=configured_spawner(world);b=configured_spawner(world)
    plan=(Goblin,16.,16.);a._pending_spawns=[plan];b._pending_spawns=[plan]
    actor,=a.spawn(0)
    assert (actor.x,actor.y)==(16.,16.)
    assert b.spawn(0,buildings=[])==[] and b._pending_spawns==[plan]


@pytest.mark.parametrize('initial',[False,True])
def test_actual_wave_no_space_keeps_one_plan_until_each_birth_then_rewards_once(initial):
    world=Grid();world.closed=True;ctx=context(world)
    waves=WaveEventSystem();waves.rng=random.Random(67);waves.stagger_cap=2
    if initial:
        waves.update(ctx,waves_module._initial_cfg.trigger_sec)
        assert waves._initial_wave_done and waves._next_table_index==0
    else:
        waves._initial_wave_done=True
        waves.update(ctx,waves_module._wave_cfg.first_event_minute*60)
        assert waves._next_table_index==1
    plans=list(waves._pending_spawns);rng=waves.rng.getstate();ids=enemy_module._next_enemy_id
    active=waves._active_wave_def;reward=waves._active_wave_reward
    messages=list(ctx.event_bus._queue)
    assert plans and ctx.enemies==[] and waves._active_wave_enemies==[] and ids==0
    for _ in range(4):
        waves.update(ctx,.05)
        assert waves._pending_spawns==plans and waves.rng.getstate()==rng
        assert ctx.enemies==[] and ctx.economy.player_gold==0
        assert not waves._wave_clear_checked and waves._active_wave_def is active
        assert list(ctx.event_bus._queue)==messages and enemy_module._next_enemy_id==ids
    world.closed=False
    while waves._pending_spawns:waves.update(ctx,.05)
    # WK160 item 4: wave plan entries carry a 4th field (elite seed key);
    # compare the construction-relevant (cls, x, y) projection.
    assert [(type(e),e.x,e.y) for e in ctx.enemies]==[p[:3] for p in plans]
    assert enemy_module._next_enemy_id==ids+len(plans) and waves.rng.getstate()==rng
    for actor in ctx.enemies:actor.hp=0
    waves.update(ctx,0);waves.update(ctx,0)
    assert ctx.economy.player_gold==reward
    assert sum(e['type']=='wave_cleared' for e in ctx.event_bus._queue)==1
