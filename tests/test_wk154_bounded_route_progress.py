"""Capped retained enemy detours must make legal progress on captured geometry."""
from pathlib import Path
from types import SimpleNamespace
import base64
import hashlib
import json
import math
import zlib

import pytest

from game.entities.enemy import Goblin, Spider, SkeletonArcher, EnemyState
from game.entities.hero import Hero
from game.sim import timebase
from game.systems import navigation as nav, pathfinding as paths


FIXTURE_PATH = Path(__file__).parent / 'fixtures/wk154_bounded_route_progress/captured_cases.json'
CAPTURED = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))


class Grid:
    width = height = 250

    def __init__(self, blocked=(), *, open_tiles=None):
        self.blocked = set(blocked)
        self.open_tiles = open_tiles

    def world_to_grid(self, x, y):
        return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return (0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked
                and (self.open_tiles is None or (x, y) in self.open_tiles))


def captured_case(case):
    geometry = CAPTURED['geometries'][case['geometry']]
    terrain = zlib.decompress(base64.b64decode(geometry['walkable_zlib_base64']))
    assert hashlib.sha256(terrain).hexdigest() == geometry['walkable_sha256']
    world = Grid()
    world.width, world.height = geometry['width'], geometry['height']
    world.blocked = {(x, y) for y in range(world.height) for x in range(world.width)
                     if not terrain[y * world.width + x]}
    buildings = [SimpleNamespace(grid_x=row['grid_x'], grid_y=row['grid_y'], size=tuple(row['size']),
                                entity_id=row['id'], building_type=row['type'],
                                is_constructed=row['constructed'], hp=row['hp'])
                 for row in geometry['buildings']]
    target = Hero(*case['goal'], 'warrior', hero_id=case['target_id'])
    enemy = (Goblin if case['enemy_type'] == 'goblin' else Spider)(*case['start'])
    enemy.entity_id = case['actor_id']
    enemy.target = target
    return world, buildings, enemy, target


def blocked_tiles(buildings):
    return {(building.grid_x + x, building.grid_y + y) for building in buildings
            for x in range(building.size[0]) for y in range(building.size[1])}


def assert_legal_grid_path(world, buildings, path):
    blocked = blocked_tiles(buildings)
    for x, y in path:
        assert world.is_walkable(x, y) and (x, y) not in blocked
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        assert max(abs(ax - bx), abs(ay - by)) == 1
        if ax != bx and ay != by:
            assert world.is_walkable(ax, by) and (ax, by) not in blocked
            assert world.is_walkable(bx, ay) and (bx, ay) not in blocked


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10000)
    monkeypatch.setattr(nav, '_pathfinding_budget', nav.PathfindingBudget())
    paths.invalidate_blocked_cache()
    yield
    paths.invalidate_blocked_cache()


@pytest.mark.parametrize('case', CAPTURED['cases'], ids=lambda case: case['case_id'])
def test_captured_static_target_makes_legal_progress_and_reaches_attack_range(case, monkeypatch):
    world, buildings, enemy, target = captured_case(case)
    legacy, expansions = paths.find_path(world, tuple(case['start_tile']), tuple(case['goal_tile']), buildings,
                                        strict_building_corners=True)
    assert legacy == [] and expansions == case['effective_cap']
    original_target = target.x, target.y
    original_start = enemy.x, enemy.y
    first_partial_end = None
    consumed_partial = False
    total_plans = 0
    for tick in range(5000):
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', case['time_ms'] + tick * 17)
        budget = nav.get_pathfinding_budget()
        budget.begin_frame()
        before = enemy.x, enemy.y
        was_partial = bool(getattr(enemy, '_path_partial', False))
        had_path = bool(getattr(enemy, 'path', None))
        enemy.update(1 / 60, [target], [], buildings, world=world)
        after = enemy.x, enemy.y
        assert nav.is_legal_motion_segment(world, buildings, before, after)
        assert math.dist(before, after) <= enemy.speed / 60 + 1e-8
        assert (target.x, target.y) == original_target and enemy.target is target
        assert not getattr(enemy, '_relocation_seq', 0)
        assert budget._frame_plans <= 1 and budget._frame_expansions <= budget.MAX_EXPANSIONS_PER_FRAME
        total_plans += budget._frame_plans
        if tick == 0:
            # WK155 R3: enemies now plan with the admissible octile opt-in and
            # string-pulled waypoints. On captured geometry where the cap still
            # binds, the exact capped-partial contract is unchanged; where the
            # better-guided search completes the SAME legal detour within the
            # cap, the route must be full, cheaper, and goal-exact. Pulled
            # waypoints are supercover-certified segments, not grid-adjacent
            # steps, so legality is asserted on the actual motion segments.
            assert budget._frame_expansions <= case['effective_cap']
            assert enemy.path
            if getattr(enemy, '_path_partial', False):
                assert budget._frame_expansions == case['effective_cap']
                first_partial_end = world.world_to_grid(*enemy.path[-1])
                assert first_partial_end != tuple(case['goal_tile'])
            else:
                assert world.world_to_grid(*enemy.path[-1]) == tuple(case['goal_tile'])
            chain = [(enemy.x, enemy.y)] + [tuple(point) for point in enemy.path]
            assert all(nav.is_legal_motion_segment(world, buildings, a, b)
                       for a, b in zip(chain, chain[1:]))
        if was_partial and had_path and not enemy.path:
            consumed_partial = True
            assert enemy._obstacle_route is not None  # Prefix completion is not final arrival.
        if tick == 180:
            assert math.dist(original_start, after) > 64
        if enemy.state is EnemyState.ATTACKING:
            break
    if first_partial_end is not None:
        # The cap bound on this capture: the prefix must be consumed as
        # progress (never arrival) before later plans finish the approach.
        assert consumed_partial and total_plans >= 2
    else:
        assert total_plans >= 1  # full octile route within the cap
    assert enemy.state is EnemyState.ATTACKING and enemy.distance_to(*original_target) <= enemy.attack_range
    assert enemy._obstacle_route is None


def target(x=1000, y=16):
    return SimpleNamespace(x=x, y=y, hp=100, is_alive=True, layer=0, hero_id='static_target')


def retained_enemy(world):
    enemy = Goblin(16, 16)
    enemy.target = target()
    enemy.path = [(48, 16), (80, 16)]
    enemy._path_goal = world.world_to_grid(enemy.target.x, enemy.target.y)
    enemy._path_partial = True
    enemy._obstacle_route = (enemy.target, world, 0, 0, 10000)
    return enemy


def test_partial_prefix_is_strictly_closer_legal_deterministic_and_never_cached_as_full():
    world = Grid(blocked={(4, 2)})
    buildings = [SimpleNamespace(grid_x=2, grid_y=0, size=(1, 2))]
    kwargs = dict(max_expansions=12, strict_building_corners=True)
    results = [paths.find_path(world, (0, 0), (20, 10), buildings, allow_partial=True, **kwargs)
               for _ in range(2)]
    assert results[0] == results[1]
    path, spent = results[0]
    assert spent == 12 and len(path) >= 2 and path[-1] != (20, 10)
    assert paths.heuristic(path[-1], (20, 10)) < paths.heuristic((0, 0), (20, 10))
    assert_legal_grid_path(world, buildings, path)
    assert ('strict_corners', (0, 0), (20, 10)) not in paths._PATH_CACHE
    assert paths.find_path(world, (0, 0), (20, 10), buildings, **kwargs) == ([], 12)
    # The permissive legacy corner mode cannot opt into partial movement.
    assert paths.find_path(world, (0, 0), (20, 10), buildings,
                           max_expansions=12, allow_partial=True) == ([], 12)


@pytest.mark.parametrize('terrain,buildings,goal', [
    (set(), [], (8, 5)),
    (set(), [SimpleNamespace(grid_x=0, grid_y=1, size=(1, 1))], (1, 1)),
    ({(3, y) for y in range(5)}, [SimpleNamespace(grid_x=6, grid_y=5, size=(2, 2))], (10, 8)),
])
def test_completed_route_keeps_exact_path_expansions_and_cache(terrain, buildings, goal):
    world = Grid(terrain)
    expected = paths.find_path(world, (0, 0), goal, buildings, strict_building_corners=True)
    assert expected[0][-1] == goal
    paths.invalidate_blocked_cache()
    actual = paths.find_path(world, (0, 0), goal, buildings, strict_building_corners=True, allow_partial=True)
    assert actual == expected
    cached = paths.find_path(world, (0, 0), goal, buildings, strict_building_corners=True)
    assert cached == (expected[0], 0)


def test_exhausted_open_set_and_no_improving_prefix_are_truthful_failures():
    world = Grid(blocked={(3, y) for y in range(9)})
    world.width = world.height = 9
    path, spent = paths.find_path(world, (2, 4), (4, 4), [],
                                  strict_building_corners=True, allow_partial=True)
    assert path == [] and 0 < spent < 800  # Disconnected components, open set exhausted.
    assert paths.find_path(world, (2, 4), (4, 4), [], max_expansions=5,
                           strict_building_corners=True, allow_partial=True) == ([], 5)
    assert paths.find_path(Grid(), (0, 0), (20, 10), [], max_expansions=1,
                           strict_building_corners=True, allow_partial=True) == ([], 1)


@pytest.mark.parametrize('kind', ['plans', 'expansions'])
def test_budget_deferral_preserves_partial_route_and_retry_deadline(kind):
    world = Grid()
    enemy = retained_enemy(world)
    enemy._path_goal = (99, 99)  # Replan wanted for the current target.
    old_path = list(enemy.path)
    budget = nav.get_pathfinding_budget()
    if kind == 'plans':
        budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    else:
        budget._frame_expansions = budget.MAX_EXPANSIONS_PER_FRAME
    before_budget = budget._frame_plans, budget._frame_expansions
    enemy.update(0, [enemy.target], [], [], world=world)
    assert enemy.path == old_path and enemy._path_partial and enemy._obstacle_route is not None
    assert enemy._next_replan_ms == 0 and (budget._frame_plans, budget._frame_expansions) == before_budget


def test_opted_in_query_spends_only_remaining_shared_expansions():
    world = Grid()
    budget = nav.get_pathfinding_budget()
    assert budget.MAX_PLANS_PER_FRAME == 8 and budget.MAX_EXPANSIONS_PER_FRAME == 8000
    budget._frame_expansions = 7993
    result = nav.compute_path_worldpoints(world, [], 16, 16, 656, 336,
                                          strict_building_corners=True, allow_partial=True)
    assert result and result[-1] != (656, 336)
    assert budget._frame_plans == 1 and budget._frame_expansions == 8000
    assert nav.compute_path_worldpoints(world, [], 16, 16, 656, 336,
                                        strict_building_corners=True, allow_partial=True) is None
    assert budget._frame_plans == 1 and budget._frame_expansions == 8000


def test_failed_retained_query_uses_existing_backoff_not_partial_success(monkeypatch):
    world = Grid(blocked={(1, 0), (0, 1)})
    enemy = Goblin(16, 16)
    enemy.target = target()
    enemy.update(.5, [enemy.target], [], [], world=world)
    assert enemy._path_failed and not enemy._path_partial and enemy._next_replan_ms == 10800
    assert enemy._obstacle_route is not None and (enemy.x, enemy.y) == (16, 16)
    plans = nav.get_pathfinding_budget()._frame_plans
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10799)
    enemy.update(.5, [enemy.target], [], [], world=world)
    assert nav.get_pathfinding_budget()._frame_plans == plans


@pytest.mark.parametrize('obstacle', ['terrain', 'building'])
def test_changed_geometry_rejects_partial_step_then_replans_after_removal(monkeypatch, obstacle):
    world = Grid()
    enemy = retained_enemy(world)
    buildings = []
    if obstacle == 'terrain':
        world.blocked.add((1, 0))
    else:
        buildings.append(SimpleNamespace(grid_x=1, grid_y=0, size=(1, 1)))
    enemy.update(.5, [enemy.target], [], buildings, world=world)
    assert (enemy.x, enemy.y) == (16, 16) and enemy.path == [] and enemy._path_goal is None
    assert not enemy._path_partial and enemy._obstacle_route is not None
    assert nav.get_pathfinding_budget()._frame_plans == 0
    world.blocked.clear()
    buildings.clear()
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10017)
    enemy.update(1 / 60, [enemy.target], [], buildings, world=world)
    # Preserve the legacy start-center consumption: movement begins next tick.
    assert enemy.path and not enemy._path_partial
    assert nav.get_pathfinding_budget()._frame_plans == 1
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10034)
    nav.get_pathfinding_budget().begin_frame()
    enemy.update(1 / 60, [enemy.target], [], buildings, world=world)
    assert enemy.x > 16 and nav.get_pathfinding_budget()._frame_plans == 0


@pytest.mark.parametrize('boundary', ['target', 'removed', 'same_id', 'dead_target', 'captured',
                                      'interior', 'target_layer', 'world', 'layer', 'relocated', 'clock_reset'])
def test_partial_path_cannot_survive_target_or_lifecycle_invalidation(monkeypatch, boundary):
    world = Grid()
    enemy = retained_enemy(world)
    original = enemy.target
    roster = [original]
    if boundary == 'target':
        enemy.target = target(1000, 48)
        roster = [enemy.target]
    elif boundary == 'removed':
        roster = []
    elif boundary == 'same_id':
        roster = [target()]
        assert roster[0].hero_id == original.hero_id and roster[0] is not original
    elif boundary == 'dead_target':
        original.is_alive, original.hp = False, 0
    elif boundary == 'captured':
        original.is_captured = True
    elif boundary == 'interior':
        original.is_inside_building = True
    elif boundary == 'target_layer':
        original.layer = -1
    elif boundary == 'world':
        world = Grid()
    elif boundary == 'layer':
        enemy.layer = -1
    elif boundary == 'relocated':
        enemy._relocation_seq = 1
        nav.invalidate_movement_after_relocation(enemy)
    elif boundary == 'clock_reset':
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 0)
    enemy.update(0, roster, [], [], world=world)
    assert enemy.path == [] and not enemy._path_partial and enemy._obstacle_route is None


def test_invalid_goal_perimeter_recovery_is_not_marked_partial():
    world = Grid()
    building = SimpleNamespace(grid_x=2, grid_y=0, size=(3, 3))
    enemy = Goblin(16, 16)
    nav.advance_along_path_to(enemy, world, [building], 112, 48, 0, 10000,
                              validate_step=True, allow_partial=True)
    assert enemy.path and not enemy._path_partial
    assert world.world_to_grid(*enemy.path[-1]) != (3, 1)


@pytest.mark.parametrize('transition', ['same_live_target', 'dead', 'removed', 'same_id_replacement'])
def test_actual_partial_attack_arrival_releases_old_route_before_retarget(monkeypatch, transition):
    case = CAPTURED['cases'][0]
    world, buildings, enemy, original = captured_case(case)
    # Captured buildings supply geometry; this transition isolates hero targeting.
    for building in buildings:
        building.center_x = (building.grid_x + building.size[0] / 2) * 32
        building.center_y = (building.grid_y + building.size[1] / 2) * 32
        building.is_targetable = False
    now = case['time_ms']

    def step(roster, pre_spend=0):
        nonlocal now
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', now)
        nav.get_pathfinding_budget().begin_frame()
        if pre_spend:
            # WK155 R3: the octile opt-in completes this capture's detour within
            # its cap, so tighten the SHARED remaining frame budget to force a
            # genuine capped partial — the release contract under test is about
            # partial-arrival cleanup, not this capture's search cost.
            nav.get_pathfinding_budget()._frame_expansions = pre_spend
        before = enemy.x, enemy.y
        enemy.update(1 / 60, roster, [], buildings, world=world)
        assert nav.is_legal_motion_segment(world, buildings, before, (enemy.x, enemy.y))
        now += 17

    step([original], pre_spend=7500)
    assert enemy._path_partial and enemy.path and enemy._obstacle_route is not None
    old_goal = enemy._path_goal
    deadlines = enemy._path_commit_until_ms, enemy._next_replan_ms
    original.x, original.y = enemy.x + 1, enemy.y
    step([original])
    assert enemy.state is EnemyState.ATTACKING and enemy._obstacle_route is None
    assert enemy.path == [] and enemy._path_goal is None and not enemy._path_partial
    assert (enemy._path_commit_until_ms, enemy._next_replan_ms) == deadlines
    if transition == 'same_live_target':
        sequence = enemy.attack_windup_seq
        step([original])
        assert enemy.target is original and enemy.attack_windup_seq == sequence
        assert enemy.path == [] and not enemy._path_partial
        return
    if transition == 'dead':
        original.hp = 0
    replacement = Hero(enemy.x - 96, enemy.y, 'warrior',
                       hero_id=original.hero_id if transition == 'same_id_replacement' else 'replacement')
    step([replacement])  # Existing windup cancellation consumes its update.
    before = enemy.x, enemy.y
    step([replacement])
    assert enemy.target is replacement and now < deadlines[0]
    assert enemy.x < before[0] and not enemy._path_partial and enemy._path_goal != old_goal
    assert nav.get_pathfinding_budget()._frame_plans == 0  # Preserve the existing 150ms throttle.


def ranged_partial_fixture():
    world = Grid()
    enemy = SkeletonArcher(400, 400)
    enemy.target = target(401, 400)
    enemy.path = [(432, 400), (464, 400)]
    enemy._path_goal = (50, 50)
    enemy._path_partial = True
    enemy._path_commit_until_ms = 11000
    enemy._next_replan_ms = 10150
    enemy._obstacle_route = (enemy.target, world, 0, 0, 10000)
    return world, enemy


@pytest.mark.parametrize('mode', ['attack', 'stand_and_shoot', 'kite', 'deferred_kite'])
def test_ranged_deliberate_transition_discards_only_abandoned_partial(mode):
    world, enemy = ranged_partial_fixture()
    old_path, old_goal = list(enemy.path), enemy._path_goal
    if mode == 'attack':
        enemy._kite_commit_until_ms = 11000
    elif mode == 'stand_and_shoot':
        enemy._kite_attempts = enemy._max_kite_attempts
    elif mode == 'deferred_kite':
        nav.get_pathfinding_budget()._frame_plans = nav.PathfindingBudget.MAX_PLANS_PER_FRAME
    enemy.update(0, [enemy.target], [], [], world=world)
    assert not enemy._path_partial and enemy._obstacle_route is None
    assert (enemy._path_commit_until_ms, enemy._next_replan_ms) == (11000, 10150)
    if mode == 'kite':
        assert enemy.path != old_path and enemy._path_goal != old_goal
        assert nav.get_pathfinding_budget()._frame_plans == 1
    else:
        assert enemy.path == [] and enemy._path_goal is None
    if mode in ('attack', 'stand_and_shoot'):
        assert enemy.state is EnemyState.ATTACKING and enemy.attack_windup_seq == 1


@pytest.mark.parametrize('kind,mode', [(Goblin, 'attack'), (SkeletonArcher, 'attack'),
                                      (SkeletonArcher, 'stand_and_shoot'), (SkeletonArcher, 'deferred_kite')])
def test_deliberate_release_preserves_existing_full_path_and_timers(kind, mode):
    world, template = ranged_partial_fixture()
    enemy = kind(400, 400)
    enemy.target = template.target
    enemy.path, enemy._path_goal = list(template.path), template._path_goal
    enemy._path_partial = False
    enemy._path_commit_until_ms, enemy._next_replan_ms = 11000, 10150
    enemy._obstacle_route = (enemy.target, world, 0, 0, 10000)
    if mode == 'attack' and kind is SkeletonArcher:
        enemy._kite_commit_until_ms = 11000
    elif mode == 'stand_and_shoot':
        enemy._kite_attempts = enemy._max_kite_attempts
    elif mode == 'deferred_kite':
        nav.get_pathfinding_budget()._frame_plans = nav.PathfindingBudget.MAX_PLANS_PER_FRAME
    enemy.update(0, [enemy.target], [], [], world=world)
    assert enemy.path == template.path and enemy._path_goal == template._path_goal
    assert not enemy._path_partial and (enemy._path_commit_until_ms, enemy._next_replan_ms) == (11000, 10150)
    assert (enemy._obstacle_route is not None) == (mode == 'deferred_kite')


@pytest.mark.parametrize('boundary', ['no_target', 'dead_update', 'lethal_damage'])
def test_terminal_release_clears_abandoned_partial(boundary):
    world = Grid()
    enemy = retained_enemy(world)
    if boundary == 'lethal_damage':
        enemy.take_damage(enemy.hp + 1)
    else:
        if boundary == 'no_target':
            enemy.target = None
        else:
            enemy.hp = 0
        enemy.update(0, [], [], [], world=world)
    assert enemy._obstacle_route is None and not enemy._path_partial
    assert enemy.path == [] and enemy._path_goal is None

