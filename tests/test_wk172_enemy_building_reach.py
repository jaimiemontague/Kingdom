"""WK172 — enemies must reach a building's footprint edge before damaging it.

Sovereign directive (live playtest 2026-12-10): "enemies damage buildings from
too far away — they should get closer to make it more realistic."

Root cause: ``Enemy.update`` gated building hits on the distance to the cached
APPROACH TILE center (``attack_range`` = 1.2 tiles around a tile that is itself
half a tile off the wall), so a melee monster coming from outside swung from
~1.8 tiles off the footprint with an empty tile between it and the wall.
``SkeletonArcher`` measured its 6-tile range to the building CENTER (~5.4 tiles
off the wall). Both are now measured to the footprint RECT edge:

* melee: enter 0.8 tile (every adjacent-tile center qualifies: 16 px on a side,
  22.6 px at a corner), stay/impact 1.25 tiles (hysteresis);
* ranged: enter min(attack_range, 4 tiles), stay/impact +0.5 tile.
"""
from __future__ import annotations

import math

import pytest

from game.entities.buildings.base import Building
from game.entities.buildings.castle import Castle
from game.entities.buildings.types import BuildingType
from game.entities.enemy import (
    ENEMY_MELEE_BUILDING_REACH_EXIT_PX,
    ENEMY_MELEE_BUILDING_REACH_PX,
    ENEMY_RANGED_BUILDING_REACH_PX,
    ENEMY_RANGED_BUILDING_REACH_SLACK_PX,
    EnemyState,
    Goblin,
    SkeletonArcher,
    footprint_edge_distance,
)
from game.sim import timebase
from game.systems import navigation as nav, pathfinding as paths

TILE = 32
DT = 1 / 60


class Grid:
    width = height = 250

    def __init__(self, blocked=()):
        self.blocked = set(blocked)

    def world_to_grid(self, x, y):
        return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 10000)
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())
    paths.invalidate_blocked_cache()
    yield
    paths.invalidate_blocked_cache()


class Clock:
    def __init__(self, monkeypatch, start=10000):
        self.mp = monkeypatch
        self.ms = start

    def tick(self, enemy, buildings, world, dt=DT):
        self.ms += int(round(dt * 1000))
        self.mp.setattr(timebase, "_SIM_NOW_MS", self.ms)
        nav.get_pathfinding_budget().begin_frame()
        enemy.update(dt, [], [], buildings, world=world)


def edge(enemy, building):
    return footprint_edge_distance(enemy.x, enemy.y, building)


# Castle(10, 10): footprint x/y 320..416 px, center (368, 368).
_SIDE_TILE_CENTER = (368.0, 432.0)    # tile (11, 13): 16 px below the south wall
_CORNER_TILE_CENTER = (432.0, 432.0)  # tile (13, 13): 22.6 px off the SE corner


def test_footprint_edge_distance_is_rect_not_center():
    castle = Castle(10, 10)
    assert footprint_edge_distance(368, 368, castle) == 0.0          # inside
    assert footprint_edge_distance(*_SIDE_TILE_CENTER, castle) == 16.0
    assert footprint_edge_distance(*_CORNER_TILE_CENTER, castle) == pytest.approx(math.hypot(16, 16))
    assert footprint_edge_distance(368, 368, object()) is None       # not a footprint
    # Every adjacent-tile center must qualify, or a unit parked on its approach
    # tile could never swing.
    assert math.hypot(16, 16) < ENEMY_MELEE_BUILDING_REACH_PX < TILE
    assert ENEMY_MELEE_BUILDING_REACH_PX < ENEMY_MELEE_BUILDING_REACH_EXIT_PX


def test_melee_out_of_reach_does_not_damage_and_closes_to_the_wall(monkeypatch):
    """The pre-fix bug geometry: 50 px off the wall, inside the old approach-tile radius."""
    world, castle = Grid(), Castle(10, 10)
    enemy = Goblin(368.0, 466.0)
    enemy.target = castle
    clock = Clock(monkeypatch)
    hp = castle.hp
    clock.tick(enemy, [castle], world, dt=0)
    assert enemy._approach_pos == _SIDE_TILE_CENTER
    # Old contract would have swung right here (34 px from the approach tile).
    assert enemy.distance_to(*enemy._approach_pos) <= enemy.attack_range
    assert edge(enemy, castle) == pytest.approx(50.0)
    assert enemy.state is EnemyState.MOVING and not enemy.attack_windup_seq

    prev = edge(enemy, castle)
    windup_edge = None
    for _ in range(600):
        pending = enemy.attack_windup_seq
        clock.tick(enemy, [castle], world)
        cur = edge(enemy, castle)
        if windup_edge is None:
            if enemy.attack_windup_seq:
                windup_edge = cur
            else:
                # Out of reach: never in attack state, never damaged, always closing.
                assert enemy.state is EnemyState.MOVING
                assert castle.hp == hp
                assert cur < prev
        prev = cur
        if pending and not enemy.attack_windup_seq:
            break
    assert windup_edge is not None and windup_edge <= ENEMY_MELEE_BUILDING_REACH_PX
    assert castle.hp < hp
    landed, = enemy.drain_combat_events()
    assert landed["target_id"] == castle.entity_id
    assert edge(enemy, castle) <= ENEMY_MELEE_BUILDING_REACH_EXIT_PX


@pytest.mark.parametrize("point", [_SIDE_TILE_CENTER, _CORNER_TILE_CENTER], ids=["side", "corner"])
def test_melee_at_footprint_edge_damages(monkeypatch, point):
    world, castle = Grid(), Castle(10, 10)
    enemy = Goblin(*point)
    enemy.target = castle
    hp = castle.hp
    enemy.update(0, [], [], [castle], world=world)
    assert enemy.state is EnemyState.ATTACKING and enemy.attack_windup_seq == 1
    assert castle.hp == hp  # the swing has a tell
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms)
    enemy.update(0.35, [], [], [castle], world=world)
    assert castle.hp < hp and (enemy.x, enemy.y) == point


def test_melee_hysteresis_holds_in_reach_then_recloses(monkeypatch):
    world, castle = Grid(), Castle(10, 10)
    enemy = Goblin(*_SIDE_TILE_CENTER)
    enemy.target = castle
    enemy.update(0, [], [], [castle], world=world)
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms)
    enemy.update(0.35, [], [], [castle], world=world)
    assert not enemy.attack_windup_seq and enemy.attack_cooldown > 0
    # Crowd nudge to 35 px: past the enter radius, inside the exit radius ->
    # still in reach, stands its ground (no step back toward the wall).
    enemy.y = 416.0 + 35.0
    point = (enemy.x, enemy.y)
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms + 17)
    enemy.update(DT, [], [], [castle], world=world)
    assert enemy.state is EnemyState.ATTACKING and (enemy.x, enemy.y) == point
    # Pushed past the exit radius: out of reach -> closes again.
    enemy.y = 416.0 + ENEMY_MELEE_BUILDING_REACH_EXIT_PX + 2.0
    before = edge(enemy, castle)
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms + 34)
    nav.get_pathfinding_budget().begin_frame()
    enemy.update(DT, [], [], [castle], world=world)
    assert enemy.state is EnemyState.MOVING and edge(enemy, castle) < before


def test_melee_swing_is_discarded_when_pushed_off_the_wall_before_impact(monkeypatch):
    world, castle = Grid(), Castle(10, 10)
    enemy = Goblin(*_SIDE_TILE_CENTER)
    enemy.target = castle
    hp = castle.hp
    enemy.update(0, [], [], [castle], world=world)
    assert enemy.attack_windup_seq == 1
    enemy.y = 416.0 + ENEMY_MELEE_BUILDING_REACH_EXIT_PX + 5.0
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms)
    enemy.update(0.35, [], [], [castle], world=world)
    assert castle.hp == hp and not enemy.attack_windup_seq
    assert enemy.drain_combat_events() == ()


def _marketplace():
    # 2x2 at (10, 10): footprint 320..384 px, center (352, 352).
    return Building(10, 10, BuildingType.MARKETPLACE)


def test_ranged_respects_bounded_building_reach_and_stays_ranged(monkeypatch):
    world, market = Grid(), _marketplace()
    enemy = SkeletonArcher(384.0 + 4.6 * TILE, 352.0)  # 4.6 tiles off the east wall
    enemy.target = market
    hp = market.hp
    # Old contract: 5.6 tiles to the CENTER is inside the 6-tile range.
    assert enemy.distance_to(market.center_x, market.center_y) <= enemy.attack_range
    assert enemy.building_reach_px() == ENEMY_RANGED_BUILDING_REACH_PX < enemy.attack_range
    clock = Clock(monkeypatch)
    prev = edge(enemy, market)
    windup_edge = None
    for _ in range(600):
        pending = enemy.attack_windup_seq
        clock.tick(enemy, [market], world)
        cur = edge(enemy, market)
        if windup_edge is None:
            if enemy.attack_windup_seq:
                windup_edge = cur
            else:
                assert enemy.state is EnemyState.MOVING and market.hp == hp
                assert cur < prev
        prev = cur
        if pending and not enemy.attack_windup_seq:
            break
    assert windup_edge is not None
    # Fired from a bounded bow-shot, still well outside melee: ranged stays ranged.
    assert enemy.min_range < windup_edge <= ENEMY_RANGED_BUILDING_REACH_PX
    assert market.hp < hp
    event = enemy._last_ranged_event
    assert event is not None and event["type"] == "ranged_projectile"
    assert (event["to_x"], event["to_y"]) == (market.center_x, market.center_y)


def test_ranged_building_reach_hysteresis(monkeypatch):
    world, market = Grid(), _marketplace()
    enemy = SkeletonArcher(384.0 + 3.5 * TILE, 352.0)
    enemy.target = market
    hp = market.hp
    enemy.update(0, [], [], [market], world=world)
    assert enemy.state is EnemyState.ATTACKING and enemy.attack_windup_seq == 1
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms)
    enemy.update(0.5, [], [], [market], world=world)
    assert market.hp < hp
    # Between the enter and exit radii: keeps shooting position.
    enemy.x = 384.0 + ENEMY_RANGED_BUILDING_REACH_PX + ENEMY_RANGED_BUILDING_REACH_SLACK_PX / 2
    point = (enemy.x, enemy.y)
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms + 17)
    enemy.update(DT, [], [], [market], world=world)
    assert enemy.state is EnemyState.ATTACKING and (enemy.x, enemy.y) == point
    # Past the exit radius: closes again.
    enemy.x = 384.0 + ENEMY_RANGED_BUILDING_REACH_PX + ENEMY_RANGED_BUILDING_REACH_SLACK_PX + 4
    before = edge(enemy, market)
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", enemy.attack_windup_resolve_ms + 34)
    nav.get_pathfinding_budget().begin_frame()
    enemy.update(DT, [], [], [market], world=world)
    assert enemy.state is EnemyState.MOVING and edge(enemy, market) < before


def test_unit_targets_keep_center_attack_range_contract():
    """Heroes/peasants are not footprints: the 1.2-tile center range is unchanged."""
    from game.entities.hero import Hero

    world = Grid()
    enemy = Goblin(500.0, 500.0)
    hero = Hero(500.0 + enemy.attack_range - 1.0, 500.0, "warrior", hero_id="wk172_h")
    enemy.target = hero
    enemy.update(0, [hero], [], [], world=world)
    assert enemy.attack_windup_seq == 1 and enemy._building_reach_target is None
