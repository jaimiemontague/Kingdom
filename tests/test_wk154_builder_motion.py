"""Builder resource/home travel uses legal detours and reaches work/return outcomes."""
from types import SimpleNamespace

import pytest

from config import BUILDER_CHOP_DURATION_S, BUILDER_HARVEST_DURATION_S
from game.entities.builder_peasant import BuilderPeasant, BuilderPeasantPhase as Phase
from game.entities.buildings.base import Building
from game.entities.buildings.castle import Castle
from game.entities.neutral_buildings import House
from game.entities.peasant import Peasant
from game.sim import timebase
from game.systems import navigation as nav, pathfinding
from game.world import TileType, Visibility


class Grid:
    width = height = 64

    def __init__(self, tree=(13, 2), blocked=()):
        self.tree, self.blocked = tree, set(blocked)
        self.visibility = [[Visibility.SEEN] * self.width for _ in range(self.height)]

    def world_to_grid(self, x, y): return int(x // 32), int(y // 32)
    def get_tile(self, x, y): return TileType.TREE if (x, y) == self.tree else TileType.GRASS
    def tree_growth_lookup(self, x, y): return 1.0
    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) != self.tree and (x, y) not in self.blocked


class WatchedBuilder(BuilderPeasant):
    def __setattr__(self, key, value):
        if key in ('x', 'y') and 'writes' in self.__dict__:
            self.writes.append((key, value))
        super().__setattr__(key, value)


@pytest.fixture(autouse=True)
def isolated_navigation(monkeypatch):
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10000)
    monkeypatch.setattr(nav, '_pathfinding_budget', nav.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()


def scene(phase, *, obstacle=True):
    world = Grid(tree=(13, 2) if phase == Phase.MOVE_TO_TREE else None)
    castle = Castle(12, 1) if phase == Phase.RETURN_TO_CASTLE else Castle(2, 20)
    plot = House(20, 20, is_constructed=False)
    temple = Building(3, 1, 'temple')
    temple.size = (3, 3)
    actor = WatchedBuilder(16, 80, castle=castle, target_building=plot)
    actor.phase = phase
    if phase == Phase.MOVE_TO_TREE: actor._target_tree_tile = world.tree
    actor.writes = []
    buildings = [castle, plot] + ([temple] if obstacle else [])
    return actor, world, castle, temple, dict(world=world, buildings=buildings, castle=castle)


def advance(actor, state, monkeypatch, tick, dt=.1):
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10000 + round(tick*dt*1000))
    nav.get_pathfinding_budget().begin_frame()
    actor.update(dt, state)


@pytest.mark.parametrize('phase', [Phase.MOVE_TO_TREE, Phase.RETURN_TO_CASTLE])
def test_real_travel_avoids_intervening_temple_and_reaches_actual_outcome(phase, monkeypatch):
    actor, world, castle, temple, state = scene(phase)
    obstacles = [b for b in state['buildings'] if phase != Phase.RETURN_TO_CASTLE or b is not castle]
    for tick in range(180):
        before = actor.x, actor.y
        advance(actor, state, monkeypatch, tick)
        assert nav.is_legal_motion_segment(world, obstacles, before, (actor.x, actor.y))
        assert nav.get_pathfinding_budget()._frame_plans <= 1
        if actor.phase != phase: break
    if phase == Phase.MOVE_TO_TREE:
        assert actor.phase == Phase.CHOPPING and actor._target_tree_tile == (13, 2)
        assert actor.distance_to(432, 80) <= 32*1.2 and actor.wood_inventory == 0
    else:
        assert castle.size == (3, 3) and actor.phase == Phase.DESPAWN and actor.should_despawn
        assert actor.distance_to(castle.center_x, castle.center_y) <= 32*1.5
    assert getattr(actor, '_travel_route', None) is None
    assert actor.path == []  # Work/despawn must not retain this completed detour.


@pytest.mark.parametrize('phase', [Phase.MOVE_TO_TREE, Phase.RETURN_TO_CASTLE])
def test_open_legal_direct_arithmetic_preserves_task_and_zero_plans(phase):
    actor, _, castle, _, state = scene(phase, obstacle=False)
    goal = (432, 80) if phase == Phase.MOVE_TO_TREE else (castle.center_x, castle.center_y)
    expected = SimpleNamespace(x=actor.x, y=actor.y, speed=actor.speed)
    Peasant.move_towards(expected, *goal, .1)
    task, tree = actor.target_building, actor._target_tree_tile
    actor.update(.1, state)
    assert (actor.x, actor.y) == (expected.x, expected.y)
    assert actor.phase == phase and actor.target_building is task and actor._target_tree_tile == tree
    assert nav.get_pathfinding_budget()._frame_plans == 0


@pytest.mark.parametrize('phase', [Phase.MOVE_TO_TREE, Phase.RETURN_TO_CASTLE])
@pytest.mark.parametrize('deferred', [True, False])
def test_unsafe_step_holds_without_write_and_preserves_none_vs_failed_backoff(phase, deferred, monkeypatch):
    actor, world, _, _, state = scene(phase)
    actor.x = 94
    actor.writes.clear()
    before = actor.x, actor.y
    budget = nav.get_pathfinding_budget()
    if deferred:
        budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    else:
        def failed(*args, **kwargs):
            budget.record_plan(7)
            return []
        monkeypatch.setattr(nav, 'compute_path_worldpoints', failed)
    actor.update(.1, state)
    assert (actor.x, actor.y) == before and actor.writes == []
    assert actor.phase == phase and actor._travel_route is not None
    assert actor._next_replan_ms == (0 if deferred else 10800)
    assert budget._frame_plans == (budget.MAX_PLANS_PER_FRAME if deferred else 1)
    assert actor._chop_timer_s == actor._harvest_timer_s == actor.wood_inventory == 0


def test_failed_route_retries_after_existing_backoff_then_progresses(monkeypatch):
    actor, world, _, _, state = scene(Phase.MOVE_TO_TREE)
    actor.x = 94
    actor.writes.clear()
    before, calls, compute = (actor.x, actor.y), [], nav.compute_path_worldpoints
    def fail_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            nav.get_pathfinding_budget().record_plan(7)
            return []
        return compute(*args, **kwargs)
    monkeypatch.setattr(nav, 'compute_path_worldpoints', fail_once)
    actor.update(.1, state)
    assert len(calls) == 1 and (actor.x, actor.y) == before and actor.writes == []
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10799)
    actor.update(.1, state)
    assert len(calls) == 1 and (actor.x, actor.y) == before
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10800)
    actor.update(.1, state)
    assert len(calls) == 2 and (actor.x, actor.y) != before
    assert nav.is_legal_motion_segment(world, state['buildings'], before, (actor.x, actor.y))


def test_resource_arrival_keeps_chop_harvest_durations_and_yield(monkeypatch):
    actor, world, _, _, state = scene(Phase.MOVE_TO_TREE)
    chops, harvests = [], []
    def chop(x, y):
        chops.append((x, y)); world.tree = None
        return 1.0
    def harvest(x, y):
        harvests.append((x, y)); return 10
    state['lumber_ops'] = SimpleNamespace(chop_tree_at=chop, harvest_log_at=harvest)
    for tick in range(180):
        advance(actor, state, monkeypatch, tick)
        if actor.phase == Phase.CHOPPING: break
    assert actor.phase == Phase.CHOPPING and chops == harvests == []
    point = actor.x, actor.y
    actor.update(BUILDER_CHOP_DURATION_S - .01, state)
    assert actor.phase == Phase.CHOPPING and chops == []
    actor.update(.01, state)
    assert actor.phase == Phase.HARVESTING and chops == [(13, 2)] and actor.wood_inventory == 0
    actor.update(BUILDER_HARVEST_DURATION_S - .01, state)
    assert harvests == [] and actor.phase == Phase.HARVESTING
    actor.update(.01, state)
    assert harvests == [(13, 2)] and actor.wood_inventory == 10 and actor.phase == Phase.MOVE_TO_PLOT
    assert (actor.x, actor.y) == point and actor._target_tree_tile is None


def test_home_exception_never_exempts_another_building_at_same_location(monkeypatch):
    actor, world, castle, _, state = scene(Phase.RETURN_TO_CASTLE, obstacle=False)
    actor.x, actor.y = castle.world_x - 2, castle.center_y
    other = Building(castle.grid_x, castle.grid_y, 'temple')
    other.size = castle.size
    state['buildings'].append(other)
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    point = actor.x, actor.y
    actor.writes.clear()
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == [] and not actor.should_despawn


def test_stale_home_identity_cannot_exempt_live_replacement_castle():
    actor, world, old_castle, _, state = scene(Phase.RETURN_TO_CASTLE, obstacle=False)
    live_castle = Castle(old_castle.grid_x, old_castle.grid_y)
    state['buildings'] = [live_castle]
    actor.x, actor.y = old_castle.world_x - 2, old_castle.center_y
    actor.writes.clear()
    nav.get_pathfinding_budget()._frame_plans = nav.get_pathfinding_budget().MAX_PLANS_PER_FRAME
    point = actor.x, actor.y
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == [] and not actor.should_despawn


def test_own_home_exception_still_checks_terrain():
    actor, world, castle, _, state = scene(Phase.RETURN_TO_CASTLE, obstacle=False)
    actor.x, actor.y = castle.world_x - 2, castle.center_y
    world.blocked.add((castle.grid_x, int(castle.center_y//32)))
    actor.writes.clear()
    nav.get_pathfinding_budget()._frame_plans = nav.get_pathfinding_budget().MAX_PLANS_PER_FRAME
    point = actor.x, actor.y
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == [] and not actor.should_despawn


def test_resource_route_does_not_exempt_own_castle():
    actor, world, _, _, state = scene(Phase.MOVE_TO_TREE, obstacle=False)
    castle = actor.castle = Castle(3, 1)
    state['buildings'] = [castle]
    actor.x = castle.world_x - 2
    actor.writes.clear()
    nav.get_pathfinding_budget()._frame_plans = nav.get_pathfinding_budget().MAX_PLANS_PER_FRAME
    point = actor.x, actor.y
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == [] and actor.phase == Phase.MOVE_TO_TREE


def test_missing_home_has_no_footprint_exemption_or_crash():
    actor, world, _, _, state = scene(Phase.RETURN_TO_CASTLE, obstacle=False)
    actor.castle = None
    obstacle = Building(1, 1, 'temple'); obstacle.size = (1, 1)
    state['buildings'] = [obstacle]
    actor.x, actor.y = 65, 48
    actor.writes.clear()
    nav.get_pathfinding_budget()._frame_plans = nav.get_pathfinding_budget().MAX_PLANS_PER_FRAME
    point = actor.x, actor.y
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == []


def test_no_world_home_movement_and_close_snap_keep_legacy_arithmetic():
    actor, _, castle, _, _ = scene(Phase.RETURN_TO_CASTLE)
    actor.x, actor.y = castle.center_x + 2, castle.center_y
    actor.update(0, {})
    assert (actor.x, actor.y) == (castle.center_x, castle.center_y)
    assert actor.phase == Phase.DESPAWN and actor.should_despawn


def test_actual_no_space_plan_holds_then_reaches_tree_after_space_opens(monkeypatch):
    actor, world, _, _, state = scene(Phase.MOVE_TO_TREE)
    actor.x = 94
    world.blocked = {(x, y) for x in range(1, 4) for y in range(1, 4) if (x, y) != (2, 2)}
    point = actor.x, actor.y
    actor.writes.clear()
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == [] and actor._path_failed
    assert nav.get_pathfinding_budget()._frame_plans == 1 and actor._next_replan_ms == 10800
    world.blocked.clear()
    for tick in range(8, 188):
        before = actor.x, actor.y
        advance(actor, state, monkeypatch, tick)
        assert nav.is_legal_motion_segment(world, state['buildings'], before, (actor.x, actor.y))
        if actor.phase == Phase.CHOPPING: break
    assert actor.phase == Phase.CHOPPING and actor._target_tree_tile == (13, 2)


def test_destroyed_home_has_no_terminal_exemption():
    actor, world, castle, _, state = scene(Phase.RETURN_TO_CASTLE, obstacle=False)
    actor.x, actor.y = castle.world_x - 2, castle.center_y
    castle.hp = 0
    actor.writes.clear()
    nav.get_pathfinding_budget()._frame_plans = nav.get_pathfinding_budget().MAX_PLANS_PER_FRAME
    point = actor.x, actor.y
    actor.update(.1, state)
    assert (actor.x, actor.y) == point and actor.writes == [] and not actor.should_despawn


def test_live_home_close_snap_preserves_zero_dt_terminal_behavior():
    actor, world, castle, _, state = scene(Phase.RETURN_TO_CASTLE, obstacle=False)
    actor.x, actor.y = castle.center_x + 2, castle.center_y
    actor.update(0, state)
    assert (actor.x, actor.y) == (castle.center_x, castle.center_y)
    assert actor.phase == Phase.DESPAWN and actor.should_despawn
    assert nav.get_pathfinding_budget()._frame_plans == 0


def test_relocation_or_clock_reset_invalidates_held_route_without_losing_task(monkeypatch):
    actor, world, _, _, state = scene(Phase.MOVE_TO_TREE)
    actor.x = 94
    nav.get_pathfinding_budget()._frame_plans = nav.get_pathfinding_budget().MAX_PLANS_PER_FRAME
    actor.update(.1, state)
    original = actor._travel_route
    task, tree = actor.target_building, actor._target_tree_tile
    actor._relocation_seq = 1
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 1000)
    actor.update(.1, state)
    assert actor._travel_route is not original
    assert actor._travel_route[4:] == (1, 1000)
    assert actor.target_building is task and actor._target_tree_tile is tree and actor.phase == Phase.MOVE_TO_TREE
    assert actor.wood_inventory == actor._chop_timer_s == actor._harvest_timer_s == 0
