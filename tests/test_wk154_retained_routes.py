"""Measured retained Hero route safety and removed enemy-target lifecycle."""
from types import SimpleNamespace
import pytest
from game.entities.hero import Hero, HeroState
from game.entities.enemy import Skeleton, SkeletonArcher, EnemyState
from game.entities.builder_peasant import BuilderPeasant, BuilderPeasantPhase
from game.entities.buildings.castle import Castle
from game.entities.neutral_buildings import House
from game.sim import timebase
from game.systems import navigation as nav, pathfinding
from game.world import Visibility


class Grid:
    width=height=250
    def __init__(self, blocked=()):
        self.blocked=set(blocked)
        self.visibility=[[Visibility.SEEN]*self.width for _ in range(self.height)]
    def world_to_grid(self,x,y): return int(x//32),int(y//32)
    def is_walkable(self,x,y): return 0<=x<250 and 0<=y<250 and (x,y) not in self.blocked


class WatchedHero(Hero):
    def __setattr__(self,key,value):
        if key in ('x','y') and 'writes' in self.__dict__: self.writes.append((key,value))
        super().__setattr__(key,value)


class WatchedPath(list):
    def __init__(self,*args): super().__init__(*args); self.pops=0
    def pop(self,*args): self.pops+=1; return super().pop(*args)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(timebase,'_SIM_NOW_MS',133994)
    monkeypatch.setattr(nav,'_pathfinding_budget',nav.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()


def measured_hero():
    world=Grid({(145,143),(147,141),(146,144)})
    hero=WatchedHero(4656.902834121972,4575.125410230297,'ranger',hero_id='wk137_bp_h1')
    hero.state,hero.target,hero.target_position=HeroState.MOVING,{'type':'buy_meal'},(4112.,4240.)
    hero.path=WatchedPath([(4688,4592),(4688,4560),(4656,4528)])
    hero._path_goal=world.world_to_grid(*hero.target_position)
    hero.writes=[]
    return hero,world


def test_exact_seed37_retained_step_rejected_before_write_or_pop():
    hero,world=measured_hero()
    point=(hero.x,hero.y);path=hero.path
    hero.update(1/60,dict(world=world,buildings=[]))
    assert (hero.x,hero.y)==point and hero.writes==[] and path.pops==0
    assert not hero.path and hero._path_goal is None
    assert nav.get_pathfinding_budget()._frame_plans==0
    assert hero.target=={'type':'buy_meal'} and hero.target_position==(4112.,4240.)


def test_rejected_hero_route_replans_and_reaches_original_goal_legally(monkeypatch):
    hero,world=measured_hero()
    goal=hero.target_position
    for tick in range(700):
        monkeypatch.setattr(timebase,'_SIM_NOW_MS',133994+tick*17)
        nav.get_pathfinding_budget().begin_frame()
        point=(hero.x,hero.y)
        hero.update(1/60,dict(world=world,buildings=[]))
        assert nav.is_legal_motion_segment(world,[],point,(hero.x,hero.y))
        assert nav.get_pathfinding_budget()._frame_plans<=1
        if hero.distance_to(*goal)<3: break
    assert hero.distance_to(*goal)<3
    assert hero.target_position==goal and hero.target=={'type':'buy_meal'}


def test_terrain_only_hero_query_preserves_populated_footprint_and_path_cache():
    hero,world=measured_hero()
    building=SimpleNamespace(grid_x=150,grid_y=140,size=(2,2),is_constructed=True)
    route,_=pathfinding.find_path(world,(140,140),(143,140),buildings=[building])
    assert route and pathfinding._PATH_CACHE
    cached=dict(pathfinding._PATH_CACHE);blocked=pathfinding._BLOCKED_CACHE
    hero.update(1/60,dict(world=world,buildings=[building]))
    assert pathfinding._PATH_CACHE==cached and pathfinding._BLOCKED_CACHE is blocked
    assert pathfinding._BLOCKED_CACHE=={(150,140),(151,140),(150,141),(151,141)}
    # Default callers retain footprint rejection; the opt-out changes no defaults.
    assert not nav.is_legal_motion_segment(world,[building],(4798,4496),(4802,4496))
    assert nav.is_legal_motion_segment(world,[building],(4798,4496),(4802,4496),include_buildings=False)
    assert pathfinding._PATH_CACHE==cached and pathfinding._BLOCKED_CACHE is blocked


@pytest.mark.parametrize('dt',[0,1/60,.1,.5])
def test_legal_retained_path_keeps_exact_legacy_arithmetic_and_consumption(dt):
    hero,world=measured_hero();world.blocked.clear()
    expected=SimpleNamespace(x=hero.x,y=hero.y,speed=hero.speed,path=list(hero.path))
    nav.follow_path(expected,dt)
    hero.update(dt,dict(world=world,buildings=[]))
    assert (hero.x,hero.y,hero.path)==(expected.x,expected.y,expected.path)
    assert nav.get_pathfinding_budget()._frame_plans==0


@pytest.mark.parametrize('deferred',[True,False])
def test_rejected_hero_route_keeps_existing_none_vs_failed_retry_contract(deferred,monkeypatch):
    hero,world=measured_hero();point=(hero.x,hero.y)
    hero.update(1/60,dict(world=world,buildings=[]))
    assert (hero.x,hero.y)==point
    old=hero._path_last_replan_ms
    if deferred: nav.get_pathfinding_budget()._frame_plans=nav.PathfindingBudget.MAX_PLANS_PER_FRAME
    else:
        def fail(*args,**kwargs): nav.get_pathfinding_budget().record_plan(2); return []
        monkeypatch.setattr(nav,'compute_path_worldpoints',fail)
    hero.update(1/60,dict(world=world,buildings=[]))
    assert hero._path_last_replan_ms==(old if deferred else timebase.now_ms())
    assert nav.is_legal_motion_segment(world,[],point,(hero.x,hero.y))


def builder():
    castle=Castle(124,124)
    target=BuilderPeasant(4022.027091909922,3969.7431651785528,castle=castle,target_building=House(120,120,is_constructed=False))
    return target


@pytest.mark.parametrize('kind',[Skeleton,SkeletonArcher])
@pytest.mark.parametrize('replacement',[False,True])
def test_removed_alive_target_is_not_retained_or_validated_by_same_id(kind,replacement):
    target=builder();enemy=kind(target.x,target.y-190);enemy.target=target
    enemy.update(0,[],[target],[],world=None)
    target.phase=BuilderPeasantPhase.RETURN_TO_CASTLE;target.update(0,{})
    assert target.should_despawn and target.is_alive
    roster=[]
    if replacement:
        other=builder();other.entity_id=target.entity_id;roster=[other]
    enemy.update(0,[],roster,[],world=None)
    # Existing cancellation consumes its update; the following dispatch retargets.
    assert target.hp==40 and not enemy.attack_windup_seq
    enemy.update(0,[],roster,[],world=None)
    assert enemy.target is not target
    if replacement: assert enemy.target is other
    else: assert enemy.target is None and enemy.state==EnemyState.IDLE


@pytest.mark.parametrize('kind',[Skeleton,SkeletonArcher])
@pytest.mark.parametrize('replacement',[False,True])
def test_pending_attack_cannot_damage_removed_target_or_same_id_replacement(kind,replacement,monkeypatch):
    target=builder();enemy=kind(target.x,target.y-(20 if kind is Skeleton else 190));enemy.target=target
    enemy.update(0,[],[target],[],world=None)
    assert enemy.attack_windup_seq==1
    cooldown=enemy.attack_cooldown
    # Removal alone is enough: identity, not a class/flag/ID special case.
    roster=[]
    if replacement:
        other=builder();other.entity_id=target.entity_id;roster=[other]
    monkeypatch.setattr(timebase,'_SIM_NOW_MS',timebase.now_ms()+500)
    enemy.update(.5,[],roster,[],world=None)
    assert target.hp==40 and not enemy.drain_combat_events()
    if replacement: assert other.hp==40
    assert enemy.attack_cooldown==cooldown-500


def test_live_target_keeps_priority_windup_and_damage(monkeypatch):
    first,second=builder(),builder()
    enemy=Skeleton(first.x,first.y-20)
    enemy.update(0,[],[first,second],[],world=None)
    assert enemy.target is first and enemy.attack_windup_seq==1
    monkeypatch.setattr(timebase,'_SIM_NOW_MS',timebase.now_ms()+500)
    enemy.update(.5,[],[first,second],[],world=None)
    assert first.hp<40 and second.hp==40 and len(enemy.drain_combat_events())==1


@pytest.mark.parametrize('kind',[Skeleton,SkeletonArcher])
def test_roster_identity_rejects_removed_alive_object_without_despawn_flag(kind):
    from game.entities.peasant import Peasant
    original=Peasant(4000,4000);replacement=Peasant(4000,4000)
    replacement.entity_id=original.entity_id
    enemy=kind(4000,3500);enemy.target=original
    enemy.update(0,[],[original],[],world=None)
    assert enemy.target is original and original.is_alive
    enemy.update(0,[],[replacement],[],world=None)
    assert enemy.target is replacement and original.is_alive


def test_pending_despawn_builder_is_not_newly_acquired_from_uncleaned_roster():
    first,second=builder(),builder();first.should_despawn=True
    second.x+=10
    enemy=Skeleton(first.x,first.y-20)
    enemy.update(0,[],[first,second],[],world=None)
    assert enemy.target is second and enemy.attack_windup_seq==1


def test_exact_skeleton_geometry_live_target_keeps_detour_progress(monkeypatch):
    world=Grid({(169,74),(169,75),(169,76),(170,76),(169,77),(170,77)})
    target=builder();enemy=Skeleton(5440.020908301295,2417.939205380605);enemy.target=target
    enemy.path=[(5456,2384),(5488,2416),(5488,2448),(5488,2480),(5488,2512)]
    enemy._path_goal=(125,124)
    for tick in range(120):
        monkeypatch.setattr(timebase,'_SIM_NOW_MS',163693+tick*17)
        nav.get_pathfinding_budget().begin_frame()
        point=(enemy.x,enemy.y)
        enemy.update(1/60,[],[target],[],world=world)
        assert nav.is_legal_motion_segment(world,[],point,(enemy.x,enemy.y))
        assert enemy.target is target
    assert enemy.y>2470 and len(enemy.path)<3
