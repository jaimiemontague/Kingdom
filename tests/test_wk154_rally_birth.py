"""Real Rally resolution must publish only legal reinforcement births."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from config import TILE_SIZE
import game.entities.enemy as enemy_module
from game.entities.enemy import Goblin, GoblinWarchief
from game.entities.neutral_buildings import Farm
from game.sim.timebase import set_sim_now_ms
import game.systems.boss_encounter as boss_module
from game.systems.boss_encounter import BossEncounterSystem
from game.systems.pathfinding import invalidate_blocked_cache
from game.systems.protocol import SystemContext


class Grid:
    width = height = 250

    def __init__(self, *, blocked=(), open_tiles=None):
        self.blocked = set(blocked)
        self.open_tiles = open_tiles
        self.checks = 0

    def is_walkable(self, x, y):
        self.checks += 1
        return (0 <= x < self.width and 0 <= y < self.height
                and (x, y) not in self.blocked
                and (self.open_tiles is None or (x, y) in self.open_tiles))


class OffsetRng:
    def __init__(self, start):
        self.start = start
        self.calls = []

    def randrange(self, stop):
        self.calls.append(stop)
        return self.start


@pytest.fixture(autouse=True)
def isolated_ids_and_clock(monkeypatch):
    monkeypatch.setattr(enemy_module, "_next_enemy_id", 0)
    invalidate_blocked_cache()
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    invalidate_blocked_cache()


def arm_rally(world, *, boss_xy=(3606.0235417762615, 3849.0686345169165),
              buildings=(), start=7, nearby_count=4):
    # WK160 D7: nearby_limit rose 4 -> 6; nearby_count default rose 2 -> 4 so
    # spawn_count stays 2 and every legacy position/count expectation holds.
    boss = GoblinWarchief(*boss_xy)
    nearby = [Goblin(boss.x + index, boss.y) for index in range(nearby_count)]
    events = []
    bus = SimpleNamespace(emit=events.append)
    ctx = SystemContext(heroes=[], enemies=[boss, *nearby], buildings=list(buildings),
                        world=world, economy=None, event_bus=bus)
    system = BossEncounterSystem()
    system.register_boss(boss, event_bus=bus, now_ms=1000)
    boss.take_damage(int(boss.max_hp * 0.5) + 1)
    set_sim_now_ms(2000)
    system.update(ctx, 0.05)
    state = next(iter(system._boss_states.values()))
    state.spawn_rng = OffsetRng(start)
    assert state.telegraph_resolves_at_ms == 3200
    return system, state, ctx, events


def resolve(system, state, ctx, events):
    before = len(ctx.enemies)
    set_sim_now_ms(3200)
    system.update(ctx, 0.05)
    spawned = ctx.enemies[before:]
    resolved = [event for event in events if event["type"] == "boss_ability_resolved"]
    assert len(resolved) == 1
    assert resolved[0]["time_ms"] == 3200
    assert resolved[0]["spawned_count"] == len(spawned)
    assert resolved[0]["spawned_enemy_ids"] == tuple(enemy.entity_id for enemy in spawned)
    assert state.telegraph_resolved
    # WK160 D7: the spawn RNG is drawn ONLY when at least one birth slot is
    # legal (no-space resolutions consume neither a use nor a draw).
    assert state.spawn_rng.calls == ([8] if spawned else [])
    return spawned, resolved[0]


def assert_legal_birth(world, buildings, x, y):
    """Independent half-open footprint check, including unfinished plots."""
    gx, gy = int(x // TILE_SIZE), int(y // TILE_SIZE)
    assert 0 <= gx < world.width and 0 <= gy < world.height
    assert world.is_walkable(gx, gy)
    for building in buildings:
        if not building.is_alive:
            continue
        width, height = building.size
        assert not (building.grid_x <= gx < building.grid_x + width
                    and building.grid_y <= gy < building.grid_y + height)


def test_actual_farm_rally_birth_is_legal_before_constructor(monkeypatch):
    world = Grid()
    farm = Farm(112, 121)
    farm.is_constructed = True
    farm.hp = farm.max_hp
    system, state, ctx, events = arm_rally(world, buildings=[farm])
    original_goblin = boss_module.Goblin
    births = []

    def checked_constructor(x, y):
        assert_legal_birth(world, ctx.buildings, x, y)
        births.append((x, y))
        return original_goblin(x, y)

    monkeypatch.setattr(boss_module, "Goblin", checked_constructor)
    spawned, event = resolve(system, state, ctx, events)
    assert len(spawned) == 2 and births == [(enemy.x, enemy.y) for enemy in spawned]
    assert births[0] != (3638.0235417762615, 3881.0686345169165)
    assert births[1] == (3574.0235417762615, 3849.0686345169165)
    assert event["nearby_goblin_count"] == 4


def test_building_added_during_telegraph_blocks_birth_even_before_construction():
    world = Grid()
    system, state, ctx, events = arm_rally(world)
    farm = Farm(112, 121, is_constructed=False)
    assert not farm.is_constructed and farm.hp == 1
    ctx.buildings.append(farm)
    spawned, _ = resolve(system, state, ctx, events)
    assert len(spawned) == 2
    for enemy in spawned:
        assert_legal_birth(world, ctx.buildings, enemy.x, enemy.y)


@pytest.mark.parametrize("boss_xy,start,blocked", [
    ((160.25, 160.75), 1, {(6, 5)}),
    ((7984.25, 160.75), 1, set()),
    ((1.0, 1.0), 0, {(0, 0)}),
])
def test_rally_repairs_terrain_and_world_edges(boss_xy, start, blocked):
    world = Grid(blocked=blocked)
    system, state, ctx, events = arm_rally(world, boss_xy=boss_xy, start=start)
    spawned, _ = resolve(system, state, ctx, events)
    assert len(spawned) == 2
    for enemy in spawned:
        assert_legal_birth(world, ctx.buildings, enemy.x, enemy.y)


def test_no_space_omits_slots_without_ids_and_resolves_once(monkeypatch):
    world = Grid(open_tiles=set())
    system, state, ctx, events = arm_rally(world)
    roster = list(ctx.enemies)
    next_id = enemy_module._next_enemy_id

    def must_not_construct(*args, **kwargs):
        pytest.fail("No-space Rally must preflight before constructing a Goblin")

    monkeypatch.setattr(boss_module, "Goblin", must_not_construct)
    spawned, event = resolve(system, state, ctx, events)
    assert spawned == [] and event["spawned_enemy_ids"] == ()
    assert ctx.enemies == roster and enemy_module._next_enemy_id == next_id
    # WK160 D7: the RNG-free preflight probes the full 8-slot ring (bounded).
    assert world.checks <= 8 * (545 + 1)
    world.open_tiles = None
    for now in (3201, 4000, 10000):
        set_sim_now_ms(now)
        system.update(ctx, 0.05)
    assert ctx.enemies == roster and enemy_module._next_enemy_id == next_id
    # WK160 D7: no-space consumed no RNG and no use; the rally re-armed after
    # the 6 s cooldown (telegraph at 10000) but has not resolved again yet.
    assert state.spawn_rng.calls == []
    assert state.rally_uses_done == 0
    assert sum(event["type"] == "boss_ability_resolved" for event in events) == 1


def test_partial_no_space_retains_slot_order_and_reports_only_actual_birth():
    # First (+1,+1) tile is18 rings away; second (-1,0) is15 rings away.
    world = Grid(open_tiles={(34, 50)})
    system, state, ctx, events = arm_rally(world, boss_xy=(1608.25, 1608.75))
    next_id = enemy_module._next_enemy_id
    spawned, event = resolve(system, state, ctx, events)
    assert len(spawned) == 1
    assert (spawned[0].x, spawned[0].y) == (1104.0, 1616.0)
    assert enemy_module._next_enemy_id == next_id + 1
    assert event["spawned_count"] == 1


@pytest.mark.parametrize("world", [None, Grid()])
def test_legal_legacy_floats_deadline_and_order_are_preserved(world):
    system, state, ctx, events = arm_rally(world)
    set_sim_now_ms(3199)
    before = len(ctx.enemies)
    system.update(ctx, 0.05)
    assert len(ctx.enemies) == before and state.spawn_rng.calls == []
    spawned, _ = resolve(system, state, ctx, events)
    assert [(enemy.x, enemy.y) for enemy in spawned] == [
        (3638.0235417762615, 3881.0686345169165),
        (3574.0235417762615, 3849.0686345169165),
    ]
