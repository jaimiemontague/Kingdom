"""WK155 R3 (05): nonhero caller contracts — collector/goblin keys, throttles,
frozen M1 arrival bounds, and the passive ranged-failure plan attribution.

Hero defaults are untouched: the attribution record and the nonhero profile
exist only where a call site explicitly opted in.
"""
import math
from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.entities import Castle, Hero, TaxCollector, CollectorState
from game.entities.buildings.base import Building
from game.entities.enemy import Goblin
from game.sim import timebase
from game.systems import navigation as nav, pathfinding as paths

TICK_MS = 50
DT = TICK_MS / 1000.0

# Frozen before-record arrival bounds (m1_before_binding.json) — not recomputed.
GOBLIN_BOUNDS_MS = {"cardinal": 12378, "diagonal": 17091, "detour": 18340}
COLLECTOR_BOUNDS_MS = {"cardinal": 11667, "diagonal": 16085, "detour": 17335}


class FlatGrid:
    width = height = 32

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


def point(tile):
    return ((tile[0] + .5) * TILE_SIZE, (tile[1] + .5) * TILE_SIZE)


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


def build_m1(kind, layout):
    start_tile, goal_tile = ((4, 8), (20, 8)) if layout == "cardinal" else ((4, 4), (20, 20))
    world, buildings = FlatGrid(), []
    if layout == "detour":
        obstacle = Building(11, 10, "temple")
        obstacle.size = (3, 3)
        buildings.append(obstacle)
    economy = SimpleNamespace(player_gold=0, total_tax_collected=0)
    if kind == "goblin":
        target = Hero(*point(goal_tile), "warrior", hero_id="wk155-r3-target")
        actor = Goblin(*point(start_tile))
        actor.target = target
        advance = lambda: actor.update(DT, [target], [], buildings, guards=[], world=world)
        arrived = lambda: actor.distance_to(target.x, target.y) <= actor.attack_range
    else:
        home = Castle(*goal_tile)
        home.is_constructed = True
        buildings.append(home)
        actor = TaxCollector(home)
        actor.x, actor.y = point(start_tile)
        actor._needs_departure_repair = False
        actor.state, actor.carried_gold = CollectorState.RETURNING, 25
        advance = lambda: actor.update(DT, buildings, economy, world=world)
        arrived = lambda: economy.total_tax_collected == 25 and actor.carried_gold == 0
    return world, buildings, actor, advance, arrived


@pytest.mark.parametrize("kind,layout,bound_ms", [
    ("goblin", "cardinal", GOBLIN_BOUNDS_MS["cardinal"]),
    ("goblin", "diagonal", GOBLIN_BOUNDS_MS["diagonal"]),
    ("goblin", "detour", GOBLIN_BOUNDS_MS["detour"]),
    ("collector", "cardinal", COLLECTOR_BOUNDS_MS["cardinal"]),
    ("collector", "diagonal", COLLECTOR_BOUNDS_MS["diagonal"]),
    ("collector", "detour", COLLECTOR_BOUNDS_MS["detour"]),
])
def test_m1_cases_stay_legal_and_arrive_within_frozen_bounds(kind, layout, bound_ms):
    world, buildings, actor, advance, arrived = build_m1(kind, layout)
    arrival_ms = None
    for index in range(bound_ms // TICK_MS):
        before = (actor.x, actor.y)
        tick(index, advance)
        assert nav.is_legal_motion_segment(world, buildings, before, (actor.x, actor.y))
        if arrived():
            arrival_ms = (index + 1) * TICK_MS
            break
    assert arrival_ms is not None and arrival_ms <= bound_ms


def test_collector_goal_is_tile_keyed_and_does_not_replan_within_tile():
    world, buildings, actor, advance, _ = build_m1("collector", "cardinal")
    plans = []
    for index in range(12):
        tick(index, advance)
        plans.append(nav.get_pathfinding_budget()._frame_plans)
    assert isinstance(actor._path_goal, tuple) and len(actor._path_goal) == 2
    assert all(0 <= v < FlatGrid.width for v in actor._path_goal)  # tile key
    # One real plan on the first tick; the stable tile goal never replans after.
    assert plans[0] >= 1 and sum(plans[1:]) == 0


def test_collector_failed_plans_wait_on_the_measured_throttle(monkeypatch):
    world, buildings, actor, advance, _ = build_m1("collector", "cardinal")
    attempts = []

    def failing(*args, **kwargs):
        attempts.append(kwargs)
        nav.get_pathfinding_budget().record_plan(2)
        return []

    monkeypatch.setattr(nav, "compute_path_worldpoints", failing)
    for index in range(15):  # 750 ms < the 800 ms failure throttle
        tick(index, advance)
    assert len(attempts) == 1
    assert attempts[0].get("nonhero_profile") is True
    for index in range(15, 18):
        tick(index, advance)
    assert len(attempts) == 2
    # Failure stayed an attempted failure: [] assigned, never faked as arrival.
    assert actor.path == [] and actor.state == CollectorState.RETURNING


def test_collector_deferred_plan_keeps_existing_route():
    world, buildings, actor, advance, _ = build_m1("collector", "cardinal")
    tick(0, advance)
    existing = list(actor.path)
    assert existing
    actor._path_goal = (0, 0)  # force a replan want
    timebase.set_sim_now_ms(2 * TICK_MS)
    budget = nav.get_pathfinding_budget()
    budget.begin_frame()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    advance()
    assert actor.path and actor.path[-1] == existing[-1]  # deferred kept the route


def test_enemy_replan_writes_passive_attribution_record():
    # Detour geometry: the goblin direct-steers long-distance until the temple
    # blocks the straight segment; the obstacle-route replan then writes the
    # passive attribution record (no extra planner query, no new cohort).
    world, buildings, actor, advance, _ = build_m1("goblin", "detour")
    record = None
    recorded_at = None
    for index in range(GOBLIN_BOUNDS_MS["detour"] // TICK_MS):
        tick(index, advance)
        record = getattr(actor, "_nonhero_plan_attribution", None)
        if record is not None:
            recorded_at = (index + 1) * TICK_MS
            break
    assert record is not None
    assert record["reason"] in ("planned", "capped_partial")
    assert record["requested_goal_tile"] == [20, 20]
    assert record["effective_endpoint_tile"] is not None
    assert record["frame_plans_spent"] == 1
    assert record["frame_expansions_spent"] > 0
    assert record["target_identity"] == "wk155-r3-target"
    assert record["now_ms"] == recorded_at


def test_attribution_reports_failed_and_deferred_without_extra_queries():
    world = FlatGrid()
    entity = SimpleNamespace(x=16.0, y=16.0, speed=90.0, path=[], _path_goal=None,
                             _next_replan_ms=0, _path_commit_until_ms=0,
                             state=None, target=None)
    # Attempted failure: goal outside the walkable grid -> [] with one plan.
    nav.advance_along_path_to(entity, world, [], -500.0, -500.0, DT, 1000,
                              validate_step=True, nonhero_profile=True)
    record = entity._nonhero_plan_attribution
    assert record["reason"] == "failed" and record["effective_endpoint_tile"] is None
    assert record["frame_plans_spent"] == 1
    # Deferred: budget exhausted -> None, zero spend, existing path retained.
    entity.path = [(48.0, 16.0)]
    entity._path_goal = ("stale",)
    entity._next_replan_ms = 0
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    nav.advance_along_path_to(entity, world, [], 300.0, 16.0, 0.0, 2000,
                              validate_step=True, nonhero_profile=True)
    record = entity._nonhero_plan_attribution
    assert record["reason"] == "deferred"
    assert record["frame_plans_spent"] == 0 and record["frame_expansions_spent"] == 0
    assert entity.path == [(48.0, 16.0)]


def test_default_callers_never_grow_an_attribution_record():
    world = FlatGrid()
    entity = SimpleNamespace(x=16.0, y=16.0, speed=90.0, path=[], _path_goal=None,
                             _next_replan_ms=0, _path_commit_until_ms=0,
                             state=None, target=None)
    nav.advance_along_path_to(entity, world, [], 300.0, 16.0, DT, 1000,
                              validate_step=True)
    assert not hasattr(entity, "_nonhero_plan_attribution")
    # Hero-shaped direct planner call: no profile, no record, legacy cache key.
    hero_path = nav.compute_path_worldpoints(world, [], 16, 16, 300, 16,
                                             strict_building_corners=True)
    assert hero_path and ("octile_strict", (0, 0), (9, 0)) not in paths._PATH_CACHE
