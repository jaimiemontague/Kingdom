"""Ordinary enemies must approach real building footprints before x/y aliases."""
from pathlib import Path
from types import SimpleNamespace
import base64
import hashlib
import json
import math
import zlib

import pytest

from game.entities.buildings.castle import Castle
from game.entities.buildings.base import Building
from game.entities.buildings.types import BuildingType
from game.entities.enemy import Spider, Goblin, SkeletonArcher
from game.entities.hero import Hero
from game.sim import timebase
from game.systems import navigation as nav, pathfinding as paths


FIXTURE = json.loads((Path(__file__).parent / 'fixtures/wk154_building_goal/captured_castle.json').read_text(encoding='utf-8'))


class Grid:
    width = height = 250

    def __init__(self, blocked=()):
        self.blocked = set(blocked)

    def world_to_grid(self, x, y):
        return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


def captured_case(case):
    geometry = FIXTURE['geometries'][case['geometry']]
    terrain = zlib.decompress(base64.b64decode(geometry['walkable_zlib_base64']))
    assert hashlib.sha256(terrain).hexdigest() == geometry['walkable_sha256']
    world = Grid()
    world.width, world.height = geometry['width'], geometry['height']
    world.blocked = {(x, y) for y in range(world.height) for x in range(world.width)
                     if not terrain[y * world.width + x]}
    castle = Castle(*case['target_geometry'][:2])
    castle.entity_id, castle.hp = case['target_id'], case['target_hp']
    assert castle.size == tuple(case['target_geometry'][2])
    buildings = []
    for row in geometry['buildings']:
        if row['id'] == castle.entity_id:
            buildings.append(castle)
        else:
            buildings.append(SimpleNamespace(grid_x=row['grid_x'], grid_y=row['grid_y'], size=tuple(row['size']),
                                             entity_id=row['id'], hp=row['hp'], is_constructed=row['constructed'],
                                             is_targetable=False))
    assert any(building is castle for building in buildings)
    enemy = Spider(*case['start'])
    enemy.entity_id = case['actor_id']
    enemy.target = castle
    return world, buildings, enemy, castle


def assert_legal_anchor(world, buildings, point):
    gx, gy = world.world_to_grid(*point)
    assert world.is_walkable(gx, gy)
    assert all(not (b.grid_x <= gx < b.grid_x + b.size[0]
                    and b.grid_y <= gy < b.grid_y + b.size[1]) for b in buildings)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10000)
    monkeypatch.setattr(nav, '_pathfinding_budget', nav.PathfindingBudget())
    paths.invalidate_blocked_cache()
    yield
    paths.invalidate_blocked_cache()


@pytest.mark.parametrize('case', FIXTURE['cases'], ids=lambda case: str(case['time_ms']))
def test_captured_spider_reaches_real_castle_and_lands_timed_exterior_hit(case, monkeypatch):
    world, buildings, enemy, castle = captured_case(case)
    assert (castle.x, castle.y) == (castle.center_x, castle.center_y) == tuple(case['goal'])
    hp = castle.hp
    tell = None
    total_plans = 0
    for tick in range(5000):
        now = case['time_ms'] + tick * 17
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', now)
        budget = nav.get_pathfinding_budget()
        budget.begin_frame()
        before = enemy.x, enemy.y
        pending = enemy.attack_windup_seq
        enemy.update(1 / 60, [], [], buildings, world=world)
        after = enemy.x, enemy.y
        assert enemy.target is castle and castle.hp > 0
        assert_legal_anchor(world, buildings, after)
        assert nav.is_legal_motion_segment(world, buildings, before, after)
        assert math.dist(before, after) <= enemy.speed / 60 + 1e-8
        assert not getattr(enemy, '_relocation_seq', 0)
        assert budget._frame_plans <= 1 and budget._frame_expansions <= 8000
        total_plans += budget._frame_plans
        if tick == 0:
            assert enemy._approach_target is castle
            assert world.world_to_grid(*enemy._approach_pos) == (127, 127)
        if pending:
            assert after == before  # Never move during an existing windup update.
        if enemy.attack_windup_seq and tell is None:
            tell = (enemy.attack_windup_started_ms, enemy.attack_windup_resolve_ms)
            assert tell == (now, now + 350)
            assert enemy._windup_range_point == enemy._approach_pos
            assert enemy._windup_range_point != (castle.x, castle.y)
            assert castle.hp == hp
        events = enemy.drain_combat_events()
        if events:
            landed, = events
            assert tell is not None and now == tell[0] + math.ceil(350 / 17) * 17
            assert landed['time_ms'] == now and landed['target_id'] == castle.entity_id
            assert landed['attack_seq'] == 1 and landed['applied_damage'] == hp - castle.hp > 0
            assert not enemy.attack_windup_seq and total_plans >= 1
            break
    else:
        pytest.fail('Captured Spider never reached and hit the real Castle')


def ordinary_case():
    world, castle = Grid(), Castle(10, 10)
    enemy = Spider(800, 800)
    enemy.target = castle
    return world, [castle], enemy, castle


def obstruction(x, y):
    return SimpleNamespace(grid_x=x, grid_y=y, size=(1, 1), hp=1,
                           is_targetable=False, is_constructed=False)


@pytest.mark.parametrize('change', ['terrain', 'added_plot', 'world', 'moved_target', 'resized_target',
                                    'layer', 'relocation', 'same_id_replacement'])
def test_cached_building_approach_revalidates_current_geometry_and_lifecycle(monkeypatch, change):
    world, buildings, enemy, castle = ordinary_case()
    calls = []
    choose = nav.best_adjacent_tile

    def watched(*args):
        result = choose(*args)
        calls.append(result)
        return result

    monkeypatch.setattr(nav, 'best_adjacent_tile', watched)
    enemy.update(0, [], [], buildings, world=world)
    old_point = enemy._approach_pos
    assert len(calls) == 1 and enemy._approach_target is castle
    for tick in range(3):
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10017 + tick * 17)
        enemy.update(0, [], [], buildings, world=world)
    assert len(calls) == 1  # Keep a still-legal approach stable.
    gx, gy = world.world_to_grid(*old_point)
    if change == 'terrain':
        world.blocked.add((gx, gy))
    elif change == 'added_plot':
        buildings.append(obstruction(gx, gy))
    elif change == 'world':
        world = Grid()
    elif change == 'moved_target':
        castle.grid_x += 3
    elif change == 'resized_target':
        castle.size = (5, 4)
    elif change == 'layer':
        castle.layer = enemy.layer = -1
    elif change == 'relocation':
        enemy.x = enemy.y = 100
        enemy._relocation_seq = 1
        nav.invalidate_movement_after_relocation(enemy)
    else:
        replacement = Castle(castle.grid_x, castle.grid_y)
        replacement.entity_id = castle.entity_id
        buildings[:] = [replacement]
        castle = replacement
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10068)
    enemy.update(0, [], [], buildings, world=world)
    assert len(calls) == 2 and enemy._approach_target is castle and enemy.target is castle
    assert_legal_anchor(world, buildings, enemy._approach_pos)
    if change in ('terrain', 'added_plot', 'moved_target', 'resized_target', 'relocation'):
        assert enemy._approach_pos != old_point
    assert enemy.attack_cooldown == 0 and not enemy.attack_windup_seq


def test_worldless_center_fallback_is_revalidated_when_geometry_becomes_available():
    world, buildings, enemy, castle = ordinary_case()
    enemy.update(0, [], [], buildings, world=None)
    assert enemy._approach_pos == (castle.x, castle.y)
    enemy.update(0, [], [], buildings, world=world)
    assert enemy._approach_pos != (castle.x, castle.y)
    assert_legal_anchor(world, buildings, enemy._approach_pos)


def test_no_legal_perimeter_remains_bounded_without_illegal_motion_or_hit(monkeypatch):
    from game.sim.placement import footprint_perimeter
    world, buildings, enemy, castle = ordinary_case()
    world.blocked.update(footprint_perimeter((castle.grid_x, castle.grid_y, *castle.size)))
    hp = castle.hp
    plans = 0
    for tick in range(300):
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10000 + tick * 50)
        budget = nav.get_pathfinding_budget()
        budget.begin_frame()
        point = enemy.x, enemy.y
        enemy.update(.05, [], [], buildings, world=world)
        assert_legal_anchor(world, buildings, (enemy.x, enemy.y))
        assert nav.is_legal_motion_segment(world, buildings, point, (enemy.x, enemy.y))
        assert budget._frame_plans <= 1 and budget._frame_expansions <= 1024
        plans += budget._frame_plans
    assert plans <= 20 and castle.hp == hp and not enemy.attack_windup_seq
    assert enemy.drain_combat_events() == ()


@pytest.mark.parametrize('factory', [Castle, lambda x, y: Building(x, y, BuildingType.MARKETPLACE)])
def test_actual_building_aliases_use_same_approach_for_windup_and_impact(factory, monkeypatch):
    world, building = Grid(), factory(10, 10)
    enemy = Spider(800, 800)
    enemy.target = building
    enemy.update(0, [], [], [building], world=world)
    enemy.x, enemy.y = enemy._approach_pos
    assert enemy.distance_to(building.x, building.y) > enemy.attack_range
    hp = building.hp
    enemy.update(0, [], [], [building], world=world)
    assert enemy._windup_range_point == enemy._approach_pos
    assert enemy.attack_windup_resolve_ms == 10350 and building.hp == hp
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10349)
    enemy.update(.349, [], [], [building], world=world)
    assert building.hp == hp and enemy.attack_windup_seq == 1
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10350)
    enemy.update(.001, [], [], [building], world=world)
    landed, = enemy.drain_combat_events()
    assert landed['target_id'] == building.entity_id and landed['applied_damage'] == hp - building.hp > 0


def test_live_hero_keeps_exact_direct_motion_and_dynamic_range_contract():
    world, buildings, enemy, castle = ordinary_case()
    enemy.update(0, [], [], buildings, world=world)
    hero = Hero(1600, 1600, 'warrior', hero_id='moving_hero')
    enemy.target = hero
    expected = nav.step_towards(enemy.x, enemy.y, hero.x, hero.y, enemy.speed, .1)[:2]
    enemy.update(.1, [hero], [], buildings, world=world)
    assert (enemy.x, enemy.y) == expected and nav.get_pathfinding_budget()._frame_plans == 0
    assert enemy._approach_target is None and enemy._approach_pos is None and enemy._approach_context is None
    hero.x, hero.y = enemy.x + 16, enemy.y
    enemy.update(0, [hero], [], buildings, world=world)
    assert enemy.attack_windup_seq == 1 and enemy._windup_range_point is None


@pytest.mark.parametrize('change', ['none', 'removed', 'same_id', 'dead', 'layer', 'attacker_outside'])
def test_building_pending_windup_preserves_identity_deadline_and_impact_range(monkeypatch, change):
    world, buildings, enemy, castle = ordinary_case()
    enemy.update(0, [], [], buildings, world=world)
    enemy.x, enemy.y = enemy._approach_pos
    enemy.update(0, [], [], buildings, world=world)
    assert enemy.attack_windup_seq == 1
    hp = castle.hp
    if change == 'removed':
        buildings.clear()
    elif change == 'same_id':
        replacement = Castle(10, 10)
        replacement.entity_id = castle.entity_id
        buildings[:] = [replacement]
    elif change == 'dead':
        castle.hp = 0
        hp = 0
    elif change == 'layer':
        castle.layer = -1
    elif change == 'attacker_outside':
        enemy.x += enemy.attack_range + .01
    point = enemy.x, enemy.y
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10349)
    enemy.update(.349, [], [], buildings, world=world)
    assert castle.hp == hp and (enemy.x, enemy.y) == point
    assert enemy.attack_cooldown == pytest.approx(1151)
    if change in ('none', 'attacker_outside'):
        assert enemy.attack_windup_seq == 1
        monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10350)
        enemy.update(.001, [], [], buildings, world=world)
    assert not enemy.attack_windup_seq
    if change == 'none':
        assert castle.hp < hp and len(enemy.drain_combat_events()) == 1
    else:
        assert castle.hp == hp and enemy.drain_combat_events() == ()


def test_archer_retains_center_target_and_existing_ranged_windup_policy(monkeypatch):
    world, castle = Grid(), Castle(10, 10)
    enemy = SkeletonArcher(0, 0)
    enemy.x, enemy.y = castle.x + (enemy.min_range + enemy.attack_range) / 2, castle.y
    enemy.target = castle
    point, hp = (enemy.x, enemy.y), castle.hp
    enemy.update(0, [], [], [castle], world=world)
    assert enemy._approach_target is None and enemy._windup_range_point is None
    assert enemy.attack_windup_resolve_ms == 10500
    monkeypatch.setattr(timebase, '_SIM_NOW_MS', 10500)
    enemy.update(.5, [], [], [castle], world=world)
    assert (enemy.x, enemy.y) == point and castle.hp < hp
    assert enemy._last_ranged_event['to_x'] == castle.x and enemy._last_ranged_event['to_y'] == castle.y

