"""WK154: prevent proven fast-path entry without changing legal motion."""
import math
from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.sim import timebase
from game.systems import navigation as nav
from game.world import Visibility


class Grid:
    width = height = 64

    def __init__(self, blocked=()):
        self.blocked = set(blocked)
        self.visibility = [[Visibility.UNSEEN] * self.width for _ in range(self.height)]
        self.checks = 0

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)

    def is_walkable(self, x, y):
        self.checks += 1
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


class ObservedActor:
    """A setter records forbidden transient writes, including write-then-rollback."""
    move_towards = Enemy.move_towards

    def __init__(self, x=16, y=16):
        self._x, self._y, self.speed = x, y, 96
        self.writes = []
        self.path = []
        self._path_goal = None

    @property
    def x(self):
        return self._x

    @x.setter
    def x(self, value):
        self.writes.append(("x", value))
        self._x = value

    @property
    def y(self):
        return self._y

    @y.setter
    def y(self, value):
        self.writes.append(("y", value))
        self._y = value


class ObservedPath(list):
    def __init__(self, values):
        super().__init__(values)
        self.pops = 0

    def pop(self, *args):
        self.pops += 1
        return super().pop(*args)


@pytest.fixture(autouse=True)
def isolated_navigation(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 10000)
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())


@pytest.mark.parametrize("kind", ["hero", "enemy"])
@pytest.mark.parametrize("dt", [1 / 60, 0.1, 1.0])
@pytest.mark.parametrize("target", [(1024, 128), (128, 1024), (1024, 1024)])
def test_legal_fast_motion_preserves_exact_arithmetic_without_a_plan(kind, dt, target):
    world = Grid()
    if kind == "hero":
        actor = Hero(128, 128, hero_id="wk154_direct")
        actor.state, actor.target_position = HeroState.MOVING, target
    else:
        actor = Enemy(128, 128, "goblin")
        actor.target = SimpleNamespace(x=target[0], y=target[1], hp=100, is_alive=True, layer=0)
    expected = ObservedActor(128, 128)
    expected.speed = actor.speed
    expected.move_towards(*target, dt)
    if kind == "hero":
        actor.update(dt, {"world": world, "buildings": []})
    else:
        actor.update(dt, [], [actor.target], [], world=world)
    assert (actor.x, actor.y) == (expected.x, expected.y)
    assert nav.get_pathfinding_budget()._frame_plans == 0
    assert not getattr(actor, "_relocation_seq", 0)


@pytest.mark.parametrize("kind", ["hero", "enemy"])
@pytest.mark.parametrize("deferred", [True, False])
def test_unsafe_fast_motion_uses_existing_route_budget_or_holds(kind, deferred):
    world = Grid({(1, 0)})
    budget = nav.get_pathfinding_budget()
    if deferred:
        budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    if kind == "hero":
        actor = Hero(16, 16, hero_id="wk154_direct_blocked")
        actor.state, actor.target_position = HeroState.MOVING, (1024, 16)
        actor.update(0.5, {"world": world, "buildings": []})
    else:
        actor = Enemy(16, 16, "goblin")
        actor.target = SimpleNamespace(x=1024, y=16, hp=100, is_alive=True, layer=0)
        actor.update(0.5, [], [actor.target], [], world=world)
    assert nav.is_legal_motion_segment(world, [], (16, 16), (actor.x, actor.y))
    if deferred:
        assert (actor.x, actor.y) == (16, 16)
        assert not getattr(actor, "_path_last_replan_ms", 0)
        assert not getattr(actor, "_next_replan_ms", 0)
    else:
        assert budget._frame_plans == 1
    assert not getattr(actor, "_relocation_seq", 0)


def test_segment_cannot_skip_terrain_or_footprints_or_cut_corners():
    world = Grid({(1, 0)})
    assert not nav.is_legal_motion_segment(world, [], (16, 16), (112, 16))
    assert not nav.is_legal_motion_segment(world, [], (31, 31), (34, 34))
    building = SimpleNamespace(grid_x=1, grid_y=0, size=(1, 1))
    assert not nav.is_legal_motion_segment(Grid(), [building], (31, 31), (34, 34))
    assert nav.is_legal_motion_segment(Grid(), [], (31, 31), (34, 34))
    assert not hasattr(building, "_exterior_slot_counter")


@pytest.mark.parametrize("point", [(math.nan, 0), (0, math.inf), (-1, 16), (2048, 16)])
def test_segment_rejects_nonfinite_or_out_of_bounds_points(point):
    world = Grid()
    assert not nav.is_legal_motion_segment(world, [], (16, 16), point)
    assert not nav.is_legal_motion_segment(world, [], point, (16, 16))
    if not all(math.isfinite(value) for value in point):
        assert world.checks == 0


def test_segment_has_fixed_work_bound_independent_of_goal_distance():
    world = Grid()
    world.width = world.height = 10000
    assert not nav.is_legal_motion_segment(world, [], (16, 16), (32000, 32000))
    assert world.checks <= 1 + 3 * nav._SEGMENT_MAX_CROSSINGS
    assert nav.get_pathfinding_budget()._frame_plans == 0


def test_rejected_path_candidate_never_writes_coordinates_or_consumes_waypoints():
    actor = ObservedActor(16, 16)
    route = ObservedPath([(112, 16), (144, 16)])
    actor.path, actor._path_goal = route, (4, 0)
    actor._path_commit_until_ms = 20000
    actor._next_replan_ms = 20000
    nav.advance_along_path_to(actor, Grid({(1, 0)}), [], 144, 16, 1, 10000,
                              validate_step=True)
    assert actor.writes == []
    assert route == [(112, 16), (144, 16)] and route.pops == 0
    assert actor.path == [] and actor._path_goal is None  # Invalidated, never followed.
    assert actor._next_replan_ms == 20000
    assert not hasattr(actor, "_relocation_seq")


def test_budget_defer_keeps_valid_route_and_does_not_stamp_replan(monkeypatch):
    actor = ObservedActor()
    route = ObservedPath([(80, 16), (112, 16)])
    actor.path, actor._path_goal, actor._next_replan_ms = route, (1, 0), 123
    monkeypatch.setattr(nav, "compute_path_worldpoints", lambda *args, **kwargs: None)
    nav.advance_along_path_to(actor, Grid(), [], 200, 16, 0.1, 10000, validate_step=True)
    assert actor.path is route and len(route) == 2 and route.pops == 0
    assert actor.x == 25.6 and actor.y == 16
    assert actor._next_replan_ms == 123 and actor._path_goal == (1, 0)


def test_budget_defer_with_unsafe_existing_route_never_consumes_it(monkeypatch):
    actor = ObservedActor()
    route = ObservedPath([(112, 16), (144, 16)])
    actor.path, actor._path_goal = route, (1, 0)
    monkeypatch.setattr(nav, "compute_path_worldpoints", lambda *args, **kwargs: None)
    nav.advance_along_path_to(actor, Grid({(1, 0)}), [], 200, 16, 1, 10000,
                              validate_step=True)
    assert actor.writes == [] and route.pops == 0
    assert route == [(112, 16), (144, 16)]
    assert not getattr(actor, "_next_replan_ms", 0)


def test_existing_callers_default_to_original_successful_path_semantics():
    actor = ObservedActor()
    route = ObservedPath([(112, 16), (144, 16)])
    actor.path, actor._path_goal = route, (4, 0)
    actor._path_commit_until_ms = 20000
    # No validation keyword: old successful paths retain their existing behavior.
    nav.advance_along_path_to(actor, Grid({(1, 0)}), [], 144, 16, 1, 10000)
    assert (actor.x, actor.y) == (112, 16)
    assert actor.path is route and route == [(144, 16)] and route.pops == 1


@pytest.mark.parametrize("start,end", [
    ((33, 31), (32, 32)), ((31, 33), (32, 32)),
    ((31, 31), (32, 32)), ((33, 33), (32, 32)),
    ((32.5, 31.5), (32, 32)),
    ((33, 31), (32.000001, 32)), ((33, 31), (31.999999, 32)),
])
def test_qa_exact_endpoint_boundary_reproductions_are_legal(start, end):
    assert nav.is_legal_motion_segment(Grid(), [], start, end)
    assert nav.get_pathfinding_budget()._frame_plans == 0


@pytest.mark.parametrize("sx,sy", [(1, 1), (1, -1), (-1, 1), (-1, -1)])
@pytest.mark.parametrize("offset", [0.25, 1.0, 31.0])
def test_reflected_endpoint_corner_keeps_half_open_destination(sx, sy, offset):
    world = Grid()
    start, end = (64 + sx * offset, 64 + sy * offset), (64, 64)
    assert nav.is_legal_motion_segment(world, [], start, end)
    assert nav.is_legal_motion_segment(world, [], end, start)
    assert not nav.is_legal_motion_segment(Grid({(2, 2)}), [], start, end)


def test_endpoint_never_queries_an_axis_cell_beyond_the_segment():
    class EndpointGrid(Grid):
        def is_walkable(self, x, y):
            assert (x, y) in {(1, 0), (1, 1)}, "queried a cell beyond the endpoint"
            return super().is_walkable(x, y)
    assert nav.is_legal_motion_segment(EndpointGrid(), [], (33, 31), (32, 32))
    # Neither of these cells belongs to the half-open start/end segment.
    assert nav.is_legal_motion_segment(Grid({(0, 0), (0, 1)}), [], (33, 31), (32, 32))


@pytest.mark.parametrize("start,end,blocked", [
    ((63, 63), (65, 65), (2, 1)),
    ((65, 65), (63, 63), (1, 2)),
    ((65, 63), (63, 65), (1, 1)),
    ((63, 65), (65, 63), (2, 2)),
])
def test_true_interior_corner_obstacle_remains_blocked(start, end, blocked):
    assert not nav.is_legal_motion_segment(Grid({blocked}), [], start, end)
    assert nav.is_legal_motion_segment(Grid(), [], start, end)


def test_endpoint_half_open_semantics_at_world_edges_and_blocked_destination():
    assert nav.is_legal_motion_segment(Grid(), [], (1, 31), (0, 32))
    assert not nav.is_legal_motion_segment(Grid({(0, 1)}), [], (1, 31), (0, 32))
    assert not nav.is_legal_motion_segment(Grid(), [], (2047, 31), (2048, 32))
