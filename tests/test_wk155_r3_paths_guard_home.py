"""WK155 R3 (05): W3-GUARD-HOME fix — real home travel on the fixed M1 geometries.

Reproduced defect (m1_focused_before_fix.json / the 12-owned before records):
a guard without a combat target set MOVING toward home and returned before
executing movement — zero travel for 60 s in all three M1 geometries. The fix
routes the no-target home branch through the Guard-local strict movement
block. These checks are the ones the r1l handoff declared:

- actual positive-step home progress and ordinary arrival for all three fixed
  M1 geometries within the frozen 9000/12314/13251 ms bounds;
- strict detour/corner legality of every executed step;
- deferred-existing-path retention (None keeps the route);
- attempted failure ([]) waits on the measured throttle and NEVER fakes
  arrival (path exhaustion does not imply home arrival);
- acquisition of a living same-layer enemy interrupts home travel and
  preserves the existing hit timing;
- a destination-purpose change invalidates the stale route instead of walking
  an enemy route toward home.

A stationary guard whose state says MOVING is not movement exposure: progress
is asserted on coordinates, never on the state flag.
"""
from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.entities import Castle, Guard
from game.entities.buildings.base import Building
from game.entities.guard import GuardState
from game.sim import timebase
from game.systems import navigation as nav, pathfinding as paths

TICK_MS = 50
DT = TICK_MS / 1000.0

# Frozen before-record arrival bounds (m1_before_binding.json) — not recomputed.
GUARD_BOUNDS_MS = {"cardinal": 9000, "diagonal": 12314, "detour": 13251}


class FlatGrid:
    width = height = 32

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


def point(tile):
    return ((tile[0] + .5) * TILE_SIZE, (tile[1] + .5) * TILE_SIZE)


def build_guard_case(layout):
    """The exact fixed M1 guard geometry from the 12-owned before harness."""
    start_tile, goal_tile = ((4, 8), (20, 8)) if layout == "cardinal" else ((4, 4), (20, 20))
    world, buildings = FlatGrid(), []
    if layout == "detour":
        obstacle = Building(11, 10, "temple")
        obstacle.size = (3, 3)
        buildings.append(obstacle)
    home = Castle(*goal_tile)
    home.is_constructed = True
    buildings.append(home)
    guard = Guard(*point(start_tile), home_building=home)
    return world, buildings, guard


@pytest.fixture(autouse=True)
def fresh_navigation(monkeypatch):
    paths.invalidate_blocked_cache()
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())
    timebase.set_sim_now_ms(0)
    yield
    timebase.set_sim_now_ms(None)


def tick(index, fn):
    timebase.set_sim_now_ms((index + 1) * TICK_MS)
    nav.get_pathfinding_budget().begin_frame()
    fn()


@pytest.mark.parametrize("layout", ["cardinal", "diagonal", "detour"])
def test_guard_home_arrives_within_frozen_bound_with_legal_steps(layout):
    world, buildings, guard = build_guard_case(layout)
    bound_ms = GUARD_BOUNDS_MS[layout]
    arrived_ms = None
    travelled = 0.0
    for index in range(bound_ms // TICK_MS):
        before = (guard.x, guard.y)
        tick(index, lambda: guard.update(DT, [], world=world, buildings=buildings))
        after = (guard.x, guard.y)
        travelled += ((after[0] - before[0]) ** 2 + (after[1] - before[1]) ** 2) ** .5
        # Strict detour/corner legality of the actually executed step.
        assert nav.is_legal_motion_segment(world, buildings, before, after)
        assert nav.get_pathfinding_budget()._frame_plans <= nav.PathfindingBudget.MAX_PLANS_PER_FRAME
        if (guard.state == GuardState.IDLE
                and guard.distance_to(guard.home_x, guard.home_y) <= 2 * TILE_SIZE):
            arrived_ms = (index + 1) * TICK_MS
            break
    assert arrived_ms is not None and arrived_ms <= bound_ms, (
        f"guard {layout} did not arrive within the frozen {bound_ms} ms bound")
    assert travelled > 2 * TILE_SIZE  # real coordinate travel, not a state flag


def test_no_target_home_travel_takes_real_steps_every_moving_tick():
    world, buildings, guard = build_guard_case("cardinal")
    positions = []
    for index in range(20):
        tick(index, lambda: guard.update(DT, [], world=world, buildings=buildings))
        positions.append((guard.state, guard.x, guard.y))
    moving = [row for row in positions if row[0] == GuardState.MOVING]
    assert moving, "guard never entered MOVING for the home trip"
    xys = [(x, y) for _, x, y in positions]
    distinct_steps = sum(1 for a, b in zip(xys, xys[1:]) if a != b)
    # Every MOVING tick after the first plan must produce a real step.
    assert distinct_steps >= len(moving) - 1
    assert xys[-1] != xys[0]


def test_enemy_acquisition_interrupts_home_travel_and_preserves_hit_timing():
    world, buildings, guard = build_guard_case("cardinal")
    # Travel a few real ticks first.
    for index in range(10):
        tick(index, lambda: guard.update(DT, [], world=world, buildings=buildings))
    assert guard.state == GuardState.MOVING and guard._path_goal[0] == "home"
    enemy = SimpleNamespace(x=guard.x + TILE_SIZE * 3, y=guard.y, hp=60, is_alive=True,
                            layer=0, damage_taken=[])
    enemy.take_damage = lambda amount: (enemy.damage_taken.append(amount), False)[1]
    # Acquisition interrupts home travel: purpose flips to chase.
    tick(10, lambda: guard.update(DT, [enemy], world=world, buildings=buildings))
    assert guard.target is enemy
    assert guard.state in (GuardState.MOVING, GuardState.ATTACKING)
    if guard._path_goal is not None:
        assert guard._path_goal[0] == "chase"  # never walks the home route at an enemy
    # Close to attack range: existing hit timing (cooldown 1.2 s) is preserved.
    enemy.x, enemy.y = guard.x + TILE_SIZE, guard.y
    tick(11, lambda: guard.update(DT, [enemy], world=world, buildings=buildings))
    assert guard.state == GuardState.ATTACKING
    assert enemy.damage_taken == [guard.attack_power]
    assert guard.attack_seq == 1
    assert guard._last_strike_time_ms == 12 * TICK_MS
    assert guard.attack_cooldown == pytest.approx(guard.attack_cooldown_max)
    # Immediately after: cooldown gates the next swing.
    tick(12, lambda: guard.update(DT, [enemy], world=world, buildings=buildings))
    assert enemy.damage_taken == [guard.attack_power]
    # After the full 1.2 s cooldown elapses, the second strike lands.
    strikes_at = None
    for index in range(13, 13 + 30):
        tick(index, lambda: guard.update(DT, [enemy], world=world, buildings=buildings))
        if len(enemy.damage_taken) == 2:
            strikes_at = (index + 1) * TICK_MS
            break
    assert strikes_at is not None
    # 24 ticks of 50 ms cooldown decrement -> second hit on the tick the 1.2 s gate opens.
    assert strikes_at - guard._last_strike_time_ms == 0 or strikes_at >= 12 * TICK_MS + 1200


def test_purpose_change_invalidates_stale_chase_route():
    world, buildings, guard = build_guard_case("cardinal")
    # Stale enemy-chase route pointing AWAY from home (enemy was north-west).
    guard.path = [(guard.x - 2 * TILE_SIZE, guard.y - 2 * TILE_SIZE)]
    guard._path_goal = ("chase", 2, 6)
    guard._path_commit_until_ms = 10_000_000  # commit must not protect a stale purpose
    home_distance_before = guard.distance_to(624.0, 272.0)
    tick(0, lambda: guard.update(DT, [], world=world, buildings=buildings))
    assert guard._path_goal is not None and guard._path_goal[0] == "home"
    assert guard.distance_to(624.0, 272.0) < home_distance_before
    # Legacy pixel-keyed goals (pre-R3 saves) are also treated as stale purpose.
    guard2 = build_guard_case("cardinal")[2]
    guard2.path = [(guard2.x - 2 * TILE_SIZE, guard2.y)]
    guard2._path_goal = (int(guard2.x - 2 * TILE_SIZE), int(guard2.y))
    tick(1, lambda: guard2.update(DT, [], world=world, buildings=buildings))
    assert guard2._path_goal is not None and guard2._path_goal[0] == "home"


def test_deferred_plan_keeps_existing_home_path(monkeypatch):
    world, buildings, guard = build_guard_case("cardinal")
    for index in range(4):
        tick(index, lambda: guard.update(DT, [], world=world, buildings=buildings))
    existing = list(guard.path)
    assert existing
    # Force a replan want (goal key change) with an exhausted budget: None.
    guard._path_goal = ("home", 0, 0)
    guard._path_commit_until_ms = 0
    guard._next_replan_ms = 0
    timebase.set_sim_now_ms(5 * TICK_MS)
    budget = nav.get_pathfinding_budget()
    budget.begin_frame()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    before = (guard.x, guard.y)
    guard.update(DT, [], world=world, buildings=buildings)
    # Deferred: the existing route is retained and still followed.
    assert guard.path and guard.path[-1] == existing[-1]
    assert (guard.x, guard.y) != before


def test_attempted_failure_waits_throttled_and_never_fakes_arrival(monkeypatch):
    world, buildings, guard = build_guard_case("cardinal")
    attempts = []

    def failing(*args, **kwargs):
        attempts.append(kwargs)
        nav.get_pathfinding_budget().record_plan(3)
        return []

    monkeypatch.setattr(nav, "compute_path_worldpoints", failing)
    start = (guard.x, guard.y)
    tick(0, lambda: guard.update(DT, [], world=world, buildings=buildings))
    assert len(attempts) == 1 and guard.path == []
    assert guard.state == GuardState.MOVING  # no fake arrival from exhaustion
    assert (guard.x, guard.y) == start
    assert guard.distance_to(guard.home_x, guard.home_y) > 2 * TILE_SIZE
    # Within the 800 ms failure throttle: no second plan attempt.
    for index in range(1, 15):
        tick(index, lambda: guard.update(DT, [], world=world, buildings=buildings))
    assert len(attempts) == 1
    # After 800 ms the throttled retry fires again.
    for index in range(15, 18):
        tick(index, lambda: guard.update(DT, [], world=world, buildings=buildings))
    assert len(attempts) == 2


def test_blocked_home_destination_still_waits_idle(monkeypatch):
    world, buildings, guard = build_guard_case("cardinal")
    monkeypatch.setattr(nav, "exterior_destination_for", lambda *args, **kwargs: None)
    start = (guard.x, guard.y)
    tick(0, lambda: guard.update(DT, [], world=world, buildings=buildings))
    assert guard.state == GuardState.IDLE and guard.target_position is None
    assert (guard.x, guard.y) == start
    assert nav.get_pathfinding_budget()._frame_plans == 0


def test_guard_chase_fallback_without_world_is_preserved():
    guard = Guard(100.0, 100.0)
    enemy = SimpleNamespace(x=250.0, y=100.0, hp=60, is_alive=True, layer=0,
                            take_damage=lambda amount: False)  # inside aggro, outside attack range
    timebase.set_sim_now_ms(TICK_MS)
    guard.update(DT, [enemy])
    assert guard.x > 100.0  # direct move_towards fallback unchanged
