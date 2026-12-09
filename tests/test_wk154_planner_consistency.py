"""Validated routes must agree with segment checks without changing old callers."""
from types import SimpleNamespace

import pytest

from game.systems import navigation as nav, pathfinding as paths


class Grid:
    width = height = 200

    def __init__(self):
        self.blocked = set()

    def world_to_grid(self, x, y):
        return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


def well(x, y):
    return SimpleNamespace(grid_x=x, grid_y=y, size=(1, 1))


def actor(x, y):
    return SimpleNamespace(x=x, y=y, speed=90, path=[], _path_goal=None)


@pytest.fixture(autouse=True)
def fresh_navigation(monkeypatch):
    paths.invalidate_blocked_cache()
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())


@pytest.mark.parametrize("order", [(False, True, False, True), (True, False, True, False)])
def test_strict_and_legacy_caches_stay_distinct_in_both_orders(order):
    world, buildings = Grid(), [well(0, 1)]
    seen = set()
    for strict in order:
        path, spent = paths.find_path(world, (0, 0), (1, 1), buildings,
                                      strict_building_corners=strict)
        assert path == ([(0, 0), (1, 0), (1, 1)] if strict else [(0, 0), (1, 1)])
        assert (spent == 0) == (strict in seen)
        seen.add(strict)


@pytest.mark.parametrize("orthogonal", [(0, 1), (1, 0)])
def test_strict_cached_edge_replans_after_tree_matures_and_stays_legal_when_removed(orthogonal):
    world = Grid()
    for strict in (False, True):
        path, _ = paths.find_path(world, (0, 0), (1, 1), [], strict_building_corners=strict)
        assert path == [(0, 0), (1, 1)]
    world.blocked.add(orthogonal)  # Same world identity; only an orthogonal tile changes.
    legacy, spent = paths.find_path(world, (0, 0), (1, 1), [])
    assert legacy == [(0, 0), (1, 1)] and spent == 0  # Preserve old cache policy.
    strict, spent = paths.find_path(world, (0, 0), (1, 1), [], strict_building_corners=True)
    assert len(strict) == 3 and spent > 0
    points = paths.grid_to_world_path(strict)
    assert all(nav.is_legal_motion_segment(world, [], a, b) for a, b in zip(points, points[1:]))
    world.blocked.remove(orthogonal)
    unblocked, spent = paths.find_path(world, (0, 0), (1, 1), [], strict_building_corners=True)
    assert unblocked == strict and spent == 0  # A still-legal detour needs no reoptimization.


def test_strict_invalid_cache_replan_obeys_expansion_bound():
    world = Grid()
    paths.find_path(world, (0, 0), (1, 1), [], strict_building_corners=True)
    world.blocked.add((1, 0))
    path, spent = paths.find_path(world, (0, 0), (1, 1), [], max_expansions=1,
                                  strict_building_corners=True)
    assert path == [] and spent == 1
    assert ("strict_corners", (0, 0), (1, 1)) not in paths._PATH_CACHE


def test_changed_strict_cache_defers_before_search_when_frame_budget_is_full():
    world = Grid()
    nav.compute_path_worldpoints(world, [], 16, 16, 48, 48, strict_building_corners=True)
    world.blocked.add((1, 0))
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    before = budget._frame_expansions
    assert nav.compute_path_worldpoints(world, [], 16, 16, 48, 48,
                                       strict_building_corners=True) is None
    assert budget._frame_plans == budget.MAX_PLANS_PER_FRAME and budget._frame_expansions == before
    budget.begin_frame()
    path = nav.compute_path_worldpoints(world, [], 16, 16, 48, 48, strict_building_corners=True)
    assert path == [(16, 16), (16, 48), (48, 48)]
    assert budget._frame_plans == 1 and budget._frame_expansions > 0


def test_interleaved_strict_and_legacy_queries_use_one_shared_eight_plan_budget():
    world, buildings = Grid(), [well(0, 1)]
    budget = nav.get_pathfinding_budget()
    assert budget.MAX_PLANS_PER_FRAME == 8
    for index in range(8):
        assert nav.compute_path_worldpoints(world, buildings, 16, 16, 48, 48,
                                           strict_building_corners=bool(index % 2))
    assert budget._frame_plans == 8
    assert nav.compute_path_worldpoints(world, buildings, 16, 16, 48, 48,
                                       strict_building_corners=True) is None
    assert budget._frame_plans == 8


def test_attempted_impossible_strict_query_is_empty_not_deferred():
    world = Grid()
    world.width = world.height = 2
    world.blocked.update({(0, 1), (1, 0)})
    assert nav.compute_path_worldpoints(world, [], 16, 16, 48, 48,
                                       strict_building_corners=True) == []
    assert nav.get_pathfinding_budget()._frame_plans == 1


def test_full_shortcut_obstruction_keeps_start_center_even_if_tiny_first_step_is_legal(monkeypatch):
    world, buildings, unit = Grid(), [well(1, 0)], actor(31, 2)
    route = [(16, 16), (48, 48)]
    requests = []

    def planned(*args, **kwargs):
        requests.append(kwargs)
        return list(route)

    monkeypatch.setattr(nav, "compute_path_worldpoints", planned)
    assert nav.is_legal_motion_segment(world, buildings, (31, 2),
                                       nav.step_towards(31, 2, 48, 48, 90, .001)[:2])
    assert not nav.is_legal_motion_segment(world, buildings, (31, 2), (48, 48))
    nav.advance_along_path_to(unit, world, buildings, 48, 48, .001, 10000, validate_step=True)
    assert requests == [{"strict_building_corners": True}]
    assert unit.path == route and unit.x < 31 and unit.y > 2


def test_default_request_and_start_trim_remain_legacy(monkeypatch):
    unit, requests = actor(31, 2), []

    def planned(*args, **kwargs):
        requests.append(kwargs)
        return [(16, 16), (48, 48)]

    monkeypatch.setattr(nav, "compute_path_worldpoints", planned)
    nav.advance_along_path_to(unit, Grid(), [well(1, 0)], 48, 48, .001, 10000)
    assert requests == [{}] and unit.path == [(48, 48)] and unit.x > 31


def test_seed53_well_route_advances_with_legal_segments_without_rejection_loop():
    world, buildings = Grid(), [well(129, 98)]
    unit = actor(4160.702042976923, 3155.690150570406)
    legacy, _ = paths.find_path(world, (130, 98), (120, 116), buildings)
    points = paths.grid_to_world_path(legacy)
    assert not nav.is_legal_motion_segment(world, buildings, points[0], points[1])
    nav.trim_passed_start_waypoint(points, unit.x, unit.y)
    assert not nav.is_legal_motion_segment(world, buildings, (unit.x, unit.y),
                                           nav.step_towards(unit.x, unit.y, *points[0], 90, 1 / 60)[:2])
    for tick in range(240):
        nav.get_pathfinding_budget().begin_frame()
        before = unit.x, unit.y
        nav.advance_along_path_to(unit, world, buildings, 3856, 3728, 1 / 60,
                                  10000 + tick * 17, validate_step=True)
        assert (unit.x, unit.y) != before
        assert nav.is_legal_motion_segment(world, buildings, before, (unit.x, unit.y))
        assert nav.get_pathfinding_budget()._frame_plans <= 1
    assert unit.y > 3400
