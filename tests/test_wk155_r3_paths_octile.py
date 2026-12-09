"""WK155 R3 (05): nonhero octile opt-in + supercover string-pull solver contracts.

The opt-in is explicit (``octile=True`` / ``nonhero_profile=True``): every
default/legacy/hero call shape stays byte-identical, keeps its own cache
entries, and keeps the None(deferred) vs [](attempted failure) contract and
the shared 8-plan/8000-expansion budget.
"""
import heapq
import math
from types import SimpleNamespace

import pytest

from game.systems import navigation as nav, pathfinding as paths


class Grid:
    width = height = 200

    def __init__(self, blocked=()):
        self.blocked = set(blocked)

    def world_to_grid(self, x, y):
        return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


def well(x, y, size=(1, 1)):
    return SimpleNamespace(grid_x=x, grid_y=y, size=size)


def route_cost(path):
    return sum(1.414 if (abs(a[0] - b[0]) + abs(a[1] - b[1])) == 2 else 1
               for a, b in zip(path, path[1:]))


def exact_optimal_cost(world, buildings, start, goal):
    """Small independent Dijkstra oracle on the same eight-way 1/1.414 edges."""
    blocked = {(b.grid_x + x, b.grid_y + y) for b in buildings
               for x in range(b.size[0]) for y in range(b.size[1])}
    legal = lambda p: world.is_walkable(*p) and p not in blocked
    if not legal(start) or not legal(goal):
        return None
    distances, queue = {start: 0.0}, [(0.0, start)]
    while queue:
        cost, point = heapq.heappop(queue)
        if cost != distances[point]:
            continue
        if point == goal:
            return cost
        x, y = point
        for dx, dy in ((-1, 0), (0, -1), (0, 1), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            nxt = (x + dx, y + dy)
            if not legal(nxt) or (dx and dy and (not legal((x + dx, y)) or not legal((x, y + dy)))):
                continue
            candidate = cost + (1.414 if dx and dy else 1)
            if candidate < distances.get(nxt, math.inf):
                distances[nxt] = candidate
                heapq.heappush(queue, (candidate, nxt))
    return None


@pytest.fixture(autouse=True)
def fresh_navigation(monkeypatch):
    paths.invalidate_blocked_cache()
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())


def test_octile_heuristic_uses_exact_1_414_and_is_admissible():
    # Definition: max + 0.414*min — the octile distance under 1/1.414 edges.
    assert paths.octile_heuristic((0, 0), (5, 0)) == 5
    assert paths.octile_heuristic((0, 0), (0, 7)) == 7
    assert paths.octile_heuristic((0, 0), (4, 4)) == pytest.approx(4 * 1.414)
    assert paths.octile_heuristic((2, 3), (10, 6)) == pytest.approx(8 + 0.414 * 3)
    # Admissible: never exceeds the exact optimal cost, including around blocks.
    world = Grid({(5, 5), (5, 6), (6, 5)})
    for start, goal in (((0, 0), (10, 10)), ((2, 9), (9, 2)), ((0, 5), (11, 6))):
        optimal = exact_optimal_cost(world, [], start, goal)
        assert paths.octile_heuristic(start, goal) <= optimal + 1e-9


@pytest.mark.parametrize("layout", ["open_diagonal", "detour", "cardinal"])
def test_octile_route_is_optimal_cost_and_never_worse_than_legacy(layout):
    if layout == "open_diagonal":
        world, buildings, start, goal = Grid(), [], (4, 4), (20, 20)
    elif layout == "detour":
        world, buildings, start, goal = Grid(), [well(11, 10, (3, 3))], (4, 4), (20, 20)
    else:
        world, buildings, start, goal = Grid(), [], (4, 8), (20, 8)
    legacy, legacy_spent = paths.find_path(world, start, goal, buildings,
                                           strict_building_corners=True)
    paths.invalidate_blocked_cache()
    octile, octile_spent = paths.find_path(world, start, goal, buildings,
                                           strict_building_corners=True, octile=True)
    assert legacy and octile
    assert octile[0] == start and octile[-1] == goal
    optimal = exact_optimal_cost(world, buildings, start, goal)
    assert route_cost(octile) == pytest.approx(optimal)
    assert route_cost(octile) <= route_cost(legacy) + 1e-9
    # Report-style invariant: expansions are recorded for both; no claim that
    # octile expands fewer nodes (handoff: "fewer expansions are not guaranteed").
    assert legacy_spent > 0 and octile_spent > 0


def test_octile_result_is_deterministic_across_fresh_caches():
    world, buildings = Grid({(9, 9)}), [well(12, 12, (2, 2))]
    first, _ = paths.find_path(world, (4, 4), (18, 17), buildings,
                               strict_building_corners=True, octile=True)
    paths.invalidate_blocked_cache()
    second, _ = paths.find_path(world, (4, 4), (18, 17), buildings,
                                strict_building_corners=True, octile=True)
    assert first == second and first


def test_octile_cache_entries_are_isolated_from_legacy_and_hero_keys():
    world = Grid()
    # Octile first: must NOT seed the legacy/strict caches a hero would read.
    octile, spent = paths.find_path(world, (0, 0), (6, 4), [],
                                    strict_building_corners=True, octile=True)
    assert octile and spent > 0
    assert ("octile_strict", (0, 0), (6, 4)) in paths._PATH_CACHE
    assert ("strict_corners", (0, 0), (6, 4)) not in paths._PATH_CACHE
    assert ((0, 0), (6, 4)) not in paths._PATH_CACHE
    legacy_strict, strict_spent = paths.find_path(world, (0, 0), (6, 4), [],
                                                  strict_building_corners=True)
    assert strict_spent > 0  # real search, not a cross-mode cache hit
    legacy_plain, plain_spent = paths.find_path(world, (0, 0), (6, 4), [])
    assert plain_spent > 0
    # And the reverse: the legacy entries never serve an octile request.
    paths._PATH_CACHE.pop(("octile_strict", (0, 0), (6, 4)))
    _, respent = paths.find_path(world, (0, 0), (6, 4), [],
                                 strict_building_corners=True, octile=True)
    assert respent > 0


def test_nonhero_profile_preserves_deferred_none_and_failure_empty():
    world = Grid()
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    before = budget._frame_expansions
    assert nav.compute_path_worldpoints(world, [], 16, 16, 300, 300,
                                        strict_building_corners=True,
                                        nonhero_profile=True) is None
    assert budget._frame_expansions == before  # deferred spends nothing
    budget.begin_frame()
    walled = Grid()
    walled.width = walled.height = 2
    walled.blocked.update({(0, 1), (1, 0)})
    assert nav.compute_path_worldpoints(walled, [], 16, 16, 48, 48,
                                        strict_building_corners=True,
                                        nonhero_profile=True) == []
    assert budget._frame_plans == 1  # attempted failure consumed one plan


def test_nonhero_profile_shares_the_eight_plan_budget():
    world = Grid()
    budget = nav.get_pathfinding_budget()
    assert budget.MAX_PLANS_PER_FRAME == 8
    for index in range(8):
        assert nav.compute_path_worldpoints(world, [], 16, 16, 480 + index * 32, 48,
                                            strict_building_corners=True,
                                            nonhero_profile=True) is not None
    assert nav.compute_path_worldpoints(world, [], 16, 16, 48, 480,
                                        strict_building_corners=True,
                                        nonhero_profile=True) is None


def test_string_pull_collapses_certified_corridor_but_keeps_goal():
    world = Grid()
    # Off-center start in a clear corridor: every intermediate tile center is
    # skippable because the whole supercover segment certifies.
    pulled = nav.compute_path_worldpoints(world, [], 20, 18, 16 + 6 * 32, 16,
                                          strict_building_corners=True,
                                          nonhero_profile=True)
    assert pulled and pulled[-1] == (16 + 6 * 32, 16)
    legacy = nav.compute_path_worldpoints(world, [], 20, 18, 16 + 6 * 32, 16,
                                          strict_building_corners=True)
    assert len(pulled) < len(legacy)
    # Every pulled segment must itself be supercover-legal from the start point.
    chain = [(20, 18)] + list(pulled)
    assert all(nav.is_legal_motion_segment(world, [], a, b) for a, b in zip(chain, chain[1:]))


def test_string_pull_never_cuts_a_building_corner():
    world, buildings = Grid(), [well(1, 0)]
    # Strict route around the footprint: (0,0) -> (0,1) -> (1,1).
    pulled = nav.compute_path_worldpoints(world, buildings, 16, 16, 48, 48,
                                          strict_building_corners=True,
                                          nonhero_profile=True)
    # The diagonal shortcut (16,16)->(48,48) passes the (1,0)/(0,1) corner and
    # must be rejected; the corner waypoint stays in the route.
    assert not nav.is_legal_motion_segment(world, buildings, (16, 16), (48, 48))
    assert (16, 48) in pulled and pulled[-1] == (48, 48)
    chain = [(16, 16)] + list(pulled)
    assert all(nav.is_legal_motion_segment(world, buildings, a, b)
               for a, b in zip(chain, chain[1:]))


def test_string_pull_fail_closed_keeps_forced_corners():
    # U-corridor around a solid 2x2-ish core: {(1,0),(1,1)} blocked. Any skip
    # across the U crosses a blocked cell and must be refused, so both corner
    # waypoints survive; only the certified collinear waypoints collapse.
    open_tiles = {(0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0)}
    world = Grid({(x, y) for x in range(4) for y in range(4)} - open_tiles)
    assert not nav.is_legal_motion_segment(world, [], (16, 16), (80, 16))
    assert not nav.is_legal_motion_segment(world, [], (16, 16), (80, 80))
    pulled = nav.compute_path_worldpoints(world, [], 16, 16, 80, 16,
                                          strict_building_corners=True,
                                          nonhero_profile=True)
    assert pulled == [(16, 80), (80, 80), (80, 16)]  # corners + goal retained
    chain = [(16, 16)] + list(pulled)
    assert all(nav.is_legal_motion_segment(world, [], a, b) for a, b in zip(chain, chain[1:]))


def test_string_pull_retains_uncertifiable_first_hop_unchanged():
    # An anchor standing on an illegal cell (old-trap escape) certifies NO
    # segment from that position, so the original first waypoint is retained
    # verbatim (never a shortcut authorized from an illegal anchor). Once the
    # anchor re-legalizes, collinear collapse is allowed again — and with a
    # second illegal pocket the remaining hops stay byte-identical too.
    world = Grid({(0, 0)})
    points = [(16, 48), (48, 48), (80, 48)]
    pulled = nav.string_pull_worldpoints(world, [], (16, 16), list(points))
    assert pulled[0] == (16, 48) and pulled[-1] == (80, 48)
    # Fully fail-closed variant: the only skip is the exact anti-diagonal
    # across the blocked (0,0) corner -> refused -> byte-identical route.
    bent = [(16, 48), (48, 48), (48, 16)]
    assert not nav.is_legal_motion_segment(world, [], (16, 48), (48, 16))
    assert nav.string_pull_worldpoints(world, [], (16, 16), list(bent)) == bent


def test_default_and_hero_call_shapes_stay_byte_identical():
    # The exact wk154-pinned hero/legacy shape: no profile kwarg -> unpulled
    # tile-center chain and the legacy Manhattan solver cache key.
    world, buildings = Grid(), [well(1, 0)]
    path = nav.compute_path_worldpoints(world, buildings, 16, 16, 48, 48,
                                        strict_building_corners=True)
    assert path == [(16, 16), (16, 48), (48, 48)]
    assert ("strict_corners", (0, 0), (1, 1)) in paths._PATH_CACHE
    assert not any(key[0] in ("octile", "octile_strict")
                   for key in paths._PATH_CACHE if isinstance(key[0], str))


def test_partial_prefix_endpoint_survives_string_pull():
    # Capped strict progress query: the prefix endpoint is the last waypoint
    # and must survive the pull (never turned into arrival or dropped).
    world = Grid()
    wall = [well(10, y) for y in range(0, 12)]
    entity = SimpleNamespace(x=16, y=16, speed=90, path=[], _path_goal=None,
                             _path_partial=False, _next_replan_ms=0,
                             _path_commit_until_ms=0)
    budget = nav.get_pathfinding_budget()
    budget._frame_expansions = budget.MAX_EXPANSIONS_PER_FRAME - 40  # tight cap
    nav.advance_along_path_to(entity, world, wall, 16 + 20 * 32, 16, 0.0, 10_000,
                              validate_step=True, allow_partial=True,
                              nonhero_profile=True)
    if entity.path:
        assert entity._path_partial is (world.world_to_grid(*entity.path[-1]) != (20, 0))
