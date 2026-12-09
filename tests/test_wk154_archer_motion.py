"""Real ranged-update movement at the measured Agrela south edge."""
from types import SimpleNamespace

import pytest

from game.entities.enemy import Enemy, SkeletonArcher
from game.sim import timebase
from game.systems import navigation as nav, pathfinding


class Grid:
    width = height = 256

    def __init__(self, blocked=()): self.blocked = set(blocked)

    def world_to_grid(self, x, y): return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


class WatchedArcher(SkeletonArcher):
    def __setattr__(self, key, value):
        if key in ('x', 'y') and 'writes' in self.__dict__:
            self.writes.append((key, value))
        super().__setattr__(key, value)


class WatchedPath(list):
    pops = 0

    def pop(self, *args):
        self.pops += 1
        return super().pop(*args)


@pytest.fixture(autouse=True)
def navigation_state(monkeypatch):
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 11000)
    monkeypatch.setattr(nav, '_pathfinding_budget', nav.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()


def target(x, y): return SimpleNamespace(x=x, y=y, hp=100, is_alive=True, layer=0)


def edge_actor(branch):
    # Measured legal spawn point and unchanged Agrela footprint, seed11 e137/b81.
    actor = WatchedArcher(3619.974248, 3843.409143)
    temple = SimpleNamespace(grid_x=112, grid_y=117, size=(3, 3), hp=1000,
        center_x=3632, center_y=3792, building_type='temple', layer=0, is_targetable=True)
    actor.target = target(actor.x, 3400 if branch != 'kite' else actor.y + 10)
    actor.writes = []
    if branch == 'fallback': actor._kite_attempts = actor._max_kite_attempts
    return actor, temple


def test_approach_rejects_retained_temple_entry_before_write_or_waypoint_pop():
    actor, temple = edge_actor('approach')
    world = Grid()
    original = actor.x, actor.y
    route = actor.path = WatchedPath([(3616, 3824), (3616, 3792)])
    actor._path_goal = world.world_to_grid(actor.target.x, actor.target.y)
    actor.update(.05, [actor.target], [], [temple], world=world)
    assert (actor.x, actor.y) == original and actor.writes == []
    assert route == [(3616, 3824), (3616, 3792)] and route.pops == 0
    assert actor.path == [] and nav.get_pathfinding_budget()._frame_plans == 0


def test_attempt_limit_direct_temple_entry_defers_safely_without_plan_or_write():
    actor, temple = edge_actor('fallback')
    original = actor.x, actor.y
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    actor.update(.05, [actor.target], [], [temple], world=Grid())
    assert (actor.x, actor.y) == original and actor.writes == []
    assert actor._kite_attempts == actor._max_kite_attempts
    assert actor.path == [] and actor._obstacle_route is not None
    assert actor._next_replan_ms == 0 and budget._frame_plans == budget.MAX_PLANS_PER_FRAME


def test_kite_rejects_retained_temple_entry_before_write_or_waypoint_pop():
    actor, temple = edge_actor('kite')
    original = actor.x, actor.y
    route = actor.path = WatchedPath([(3616, 3824), (3616, 3792)])
    actor._path_goal = (int(actor.x), int(actor.y - actor.min_range * .5))
    actor.update(.05, [actor.target], [], [temple], world=Grid())
    assert (actor.x, actor.y) == original and actor.writes == []
    assert route == [(3616, 3824), (3616, 3792)] and route.pops == 0
    assert actor.path == [] and actor._path_goal is None
    assert nav.get_pathfinding_budget()._frame_plans == 0
    assert actor._kite_attempts == 1 and actor._kite_reposition_cooldown_ms == 800
    assert actor._kite_commit_until_ms == 11500


@pytest.mark.parametrize('deferred', [True, False])
def test_empty_kite_plan_never_falls_back_through_temple(deferred, monkeypatch):
    actor, temple = edge_actor('kite')
    original = actor.x, actor.y
    budget = nav.get_pathfinding_budget()
    if deferred:
        budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    else:
        def failed(*args, **kwargs):
            budget.record_plan(7)
            return []
        monkeypatch.setattr(nav, 'compute_path_worldpoints', failed)
    actor.update(.05, [actor.target], [], [temple], world=Grid())
    assert (actor.x, actor.y) == original and actor.writes == []
    assert actor.path == [] and actor._kite_attempts == 1
    assert actor._kite_reposition_cooldown_ms == 800 and actor._kite_commit_until_ms == 11500
    assert budget._frame_plans == (budget.MAX_PLANS_PER_FRAME if deferred else 1)


@pytest.mark.parametrize('branch', ['approach', 'kite', 'fallback'])
def test_legal_retained_or_direct_step_preserves_original_arithmetic_and_policy(branch):
    actor = WatchedArcher(3619.974248, 3843.409143)
    actor.target = target(actor.x, 3400 if branch != 'kite' else actor.y + 10)
    actor.attack_cooldown = 731
    if branch == 'fallback':
        actor._kite_attempts = actor._max_kite_attempts
        expected = SimpleNamespace(x=actor.x, y=actor.y, speed=actor.speed)
        Enemy.move_towards(expected, actor.target.x, actor.target.y, .05)
        point = expected.x, expected.y
    else:
        actor.path = WatchedPath([(3616, 3824), (3616, 3792)])
        actor._path_goal = ((int(actor.x), int(actor.y - actor.min_range*.5)) if branch == 'kite'
                            else Grid().world_to_grid(actor.target.x, actor.target.y))
        point = nav.step_towards(actor.x, actor.y, *actor.path[0], actor.speed, .05)[:2]
    actor.update(.05, [actor.target], [], [], world=Grid())
    assert (actor.x, actor.y) == point and actor.attack_cooldown == 681
    assert nav.get_pathfinding_budget()._frame_plans == 0 and actor.attack_windup_seq == 0
    assert actor._kite_attempts == (5 if branch == 'fallback' else 1 if branch == 'kite' else 0)


@pytest.mark.parametrize('deferred', [True, False])
def test_legal_empty_kite_fallback_keeps_exact_direct_arithmetic(deferred, monkeypatch):
    actor, _ = edge_actor('kite')
    budget = nav.get_pathfinding_budget()
    if deferred: budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    else: monkeypatch.setattr(nav, 'compute_path_worldpoints', lambda *a, **kw: [])
    expected = SimpleNamespace(x=actor.x, y=actor.y, speed=actor.speed)
    Enemy.move_towards(expected, actor.x, actor.y - actor.min_range * .5, .05)
    actor.update(.05, [actor.target], [], [], world=Grid())
    assert (actor.x, actor.y) == (expected.x, expected.y)


def test_new_kite_plan_keeps_start_center_step_and_uses_strict_shared_budget(monkeypatch):
    actor, _ = edge_actor('kite')
    calls, compute = [], nav.compute_path_worldpoints
    def watch(*args, **kwargs):
        result = compute(*args, **kwargs)
        calls.append((kwargs, list(result)))
        return result
    monkeypatch.setattr(nav, 'compute_path_worldpoints', watch)
    point = nav.step_towards(actor.x, actor.y, 3632, 3856, actor.speed, .05)[:2]
    actor.update(.05, [actor.target], [], [], world=Grid())
    assert (actor.x, actor.y) == point  # Preserve existing untrimmed kite start center.
    assert calls[0][0] == {'strict_building_corners': True}
    assert nav.get_pathfinding_budget()._frame_plans == 1


def test_attempt_limit_detour_cannot_be_undone_by_next_direct_step(monkeypatch):
    actor = WatchedArcher(3860.9358416746054, 4641.192465730205)
    actor.target = target(4000, 4224)
    actor._kite_attempts = actor._max_kite_attempts
    actor.path = [(3792, 4848), (3824, 4816), (3856, 4784)]
    actor._path_goal = (125, 132)
    world = Grid({(120, 144)})
    first = actor.path[0]
    distance = actor.distance_to(*first)
    for tick in range(20):
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 11000 + tick*50)
        before = actor.x, actor.y
        actor.update(.05, [actor.target], [], [], world=world)
        assert nav.is_legal_motion_segment(world, [], before, (actor.x, actor.y))
        assert actor.distance_to(*first) == pytest.approx(distance - actor.speed*.05*(tick+1))
        assert actor._obstacle_route is not None
    assert nav.get_pathfinding_budget()._frame_plans == 0 and actor._kite_attempts == 5


@pytest.mark.parametrize('branch', ['approach', 'kite', 'fallback'])
def test_no_world_legacy_motion_stays_exact(branch):
    actor, _ = edge_actor(branch)
    expected = SimpleNamespace(x=actor.x, y=actor.y, speed=actor.speed)
    point = (actor.x, actor.y - actor.min_range*.5) if branch == 'kite' else (actor.target.x, actor.target.y)
    Enemy.move_towards(expected, *point, .05)
    actor.update(.05, [actor.target], [], [])
    assert (actor.x, actor.y) == (expected.x, expected.y)


def test_deferred_kite_replan_preserves_legal_old_route_and_goal():
    actor, temple = edge_actor('kite')
    route = actor.path = WatchedPath([(3632, 3856), (3664, 3856)])
    actor._path_goal = ('old', 'goal')
    expected = nav.step_towards(actor.x, actor.y, *route[0], actor.speed, .05)[:2]
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    actor.update(.05, [actor.target], [], [temple], world=Grid())
    assert (actor.x, actor.y) == expected and actor.path is route and route.pops == 0
    assert actor._path_goal == ('old', 'goal') and budget._frame_plans == budget.MAX_PLANS_PER_FRAME


def test_failed_kite_retries_on_existing_timer_and_stops_at_existing_attempt_cap(monkeypatch):
    actor, temple = edge_actor('kite')
    original = actor.x, actor.y
    actor.attack_cooldown = 100000  # Hold combat while observing the existing movement decision timer.
    budget, calls = nav.get_pathfinding_budget(), []
    def failed(*args, **kwargs):
        calls.append(kwargs)
        budget.record_plan(7)
        return []
    monkeypatch.setattr(nav, 'compute_path_worldpoints', failed)
    for tick in range(6):
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 11000 + tick*800)
        budget.begin_frame()
        actor.update(.8, [actor.target], [], [temple], world=Grid())
        assert (actor.x, actor.y) == original and actor.writes == []
        assert actor._kite_attempts == min(5, tick+1)
        assert budget._frame_plans == (1 if tick < 5 else 0)
    assert len(calls) == 5 and all(call == {'strict_building_corners': True} for call in calls)
    assert actor._kite_commit_until_ms == 14700


def test_failed_attempt_limit_detour_uses_backoff_then_retries_legal_plan(monkeypatch):
    actor, temple = edge_actor('fallback')
    original, world = (actor.x, actor.y), Grid()
    compute, calls = nav.compute_path_worldpoints, []
    def fail_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            nav.get_pathfinding_budget().record_plan(7)
            return []
        return compute(*args, **kwargs)
    monkeypatch.setattr(nav, 'compute_path_worldpoints', fail_once)
    actor.update(.05, [actor.target], [], [temple], world=world)
    assert (actor.x, actor.y) == original and actor.writes == []
    assert actor._next_replan_ms == 11800 and actor._obstacle_route is not None
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 11050)
    actor.update(.05, [actor.target], [], [temple], world=world)
    assert len(calls) == 1 and (actor.x, actor.y) == original and actor.writes == []
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 11800)
    actor.update(.05, [actor.target], [], [temple], world=world)
    assert len(calls) == 2 and (actor.x, actor.y) != original
    assert nav.is_legal_motion_segment(world, [temple], original, (actor.x, actor.y))


@pytest.mark.parametrize('branch', ['approach', 'fallback'])
def test_actual_bounded_route_reaches_ranged_attack_band_without_temple_entry(branch, monkeypatch):
    actor, temple = edge_actor(branch)
    world = Grid()
    for tick in range(200):
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 11000 + tick*50)
        nav.get_pathfinding_budget().begin_frame()
        before = actor.x, actor.y
        actor.update(.05, [actor.target], [], [temple], world=world)
        assert nav.is_legal_motion_segment(world, [temple], before, (actor.x, actor.y))
        assert nav.get_pathfinding_budget()._frame_plans <= 1
        if actor.attack_windup_seq:
            break
    assert actor.attack_windup_seq == 1 and actor.distance_to(actor.target.x, actor.target.y) <= actor.attack_range
    assert actor._obstacle_route is None


def test_archer_detour_clears_on_target_layer_transition_without_combat_reset():
    actor, temple = edge_actor('fallback')
    world = Grid()
    actor._obstacle_route = (actor.target, world, 0, 0, 11000)
    actor.target.layer = -1
    actor.attack_cooldown = 731
    actor.update(.05, [actor.target], [], [], world=world)
    assert actor.target is None and actor._obstacle_route is None
    assert actor.attack_cooldown == 681 and actor.attack_windup_seq == 0
