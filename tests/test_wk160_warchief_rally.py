"""WK160 item 1 (decision D7) — Warchief Rally re-arm honors the declared 6 s cooldown.

Before this round the rally telegraph timestamp never cleared after resolution,
so the declared ``cooldown_ms=6000`` never ran and Rally fired exactly once.
These tests prove the new contract:

  * max_uses=3, nearby_limit=6, spawn_cap=3 (payload contract).
  * Uses 2 and 3 begin ONLY after the full 6 s cooldown measured from the
    previous resolution; after 3 consumed uses Rally never fires again.
  * A REJECTED resolution (nearby goblins >= nearby_limit) consumes no use and
    draws no spawn RNG.
  * A NO-SPACE resolution (every birth slot illegal) consumes no use, draws no
    spawn RNG, and constructs nothing — and the rally re-arms afterwards.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from game.content.bosses import WARCHIEF_RALLY
from game.entities.enemy import Goblin, GoblinWarchief
import game.entities.enemy as enemy_module
from game.sim.timebase import set_sim_now_ms
import game.systems.boss_encounter as boss_module
from game.systems.boss_encounter import BossEncounterSystem
from game.systems.pathfinding import invalidate_blocked_cache
from game.systems.protocol import SystemContext


class Grid:
    width = height = 250

    def __init__(self, *, open_tiles=None):
        self.open_tiles = open_tiles  # None = everything walkable

    def is_walkable(self, x, y):
        return (0 <= x < self.width and 0 <= y < self.height
                and (self.open_tiles is None or (x, y) in self.open_tiles))


class CountingRng:
    """Stub spawn RNG so RNG consumption is directly observable."""

    def __init__(self, start=0):
        self.start = start
        self.calls = []

    def randrange(self, stop):
        self.calls.append(stop)
        return self.start


@pytest.fixture(autouse=True)
def _reset_clock_and_ids(monkeypatch):
    monkeypatch.setattr(enemy_module, "_next_enemy_id", 0)
    invalidate_blocked_cache()
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    invalidate_blocked_cache()


def _arm(world, *, nearby_count=0, rng_start=0):
    boss = GoblinWarchief(3200.0, 3200.0)
    nearby = [Goblin(boss.x + 8.0 * (i + 1), boss.y) for i in range(nearby_count)]
    events: list[dict] = []
    bus = SimpleNamespace(emit=events.append)
    ctx = SystemContext(heroes=[], enemies=[boss, *nearby], buildings=[],
                        world=world, economy=None, event_bus=bus)
    system = BossEncounterSystem()
    system.register_boss(boss, event_bus=bus, now_ms=1000)
    boss.take_damage(int(boss.max_hp * 0.5) + 1)
    set_sim_now_ms(2000)
    system.update(ctx, 0.05)  # phase change -> rally telegraph begins at 2000
    state = next(iter(system._boss_states.values()))
    state.spawn_rng = CountingRng(rng_start)
    return system, state, ctx, events


def _tick(system, ctx, at_ms):
    set_sim_now_ms(at_ms)
    system.update(ctx, 0.05)


def _telegraphs(events):
    return [e for e in events
            if e["type"] == "boss_ability_telegraphed" and e.get("ability_id") == "rally"]


def _resolves(events):
    return [e for e in events
            if e["type"] == "boss_ability_resolved" and e.get("ability_id") == "rally"]


def _goblin_count(ctx):
    return sum(1 for e in ctx.enemies
               if getattr(e, "enemy_type", "") == "goblin" and getattr(e, "is_alive", False))


# ---------------------------------------------------------------------------
# Payload contract
# ---------------------------------------------------------------------------

def test_rally_def_contract_d7():
    assert WARCHIEF_RALLY.cooldown_ms == 6_000
    assert WARCHIEF_RALLY.telegraph_ms == 1_200
    assert WARCHIEF_RALLY.max_uses == 3
    assert int(WARCHIEF_RALLY.payload["nearby_limit"]) == 6
    assert int(WARCHIEF_RALLY.payload["spawn_cap"]) == 3


# ---------------------------------------------------------------------------
# Re-arm lifecycle: three uses, each gated by the full 6 s cooldown
# ---------------------------------------------------------------------------

def test_rally_rearms_and_stops_after_three_uses():
    system, state, ctx, events = _arm(Grid(), nearby_count=0)
    assert state.telegraph_resolves_at_ms == 3200

    # Use 1 resolves at 3200 and spawns spawn_cap goblins.
    _tick(system, ctx, 3200)
    assert len(_resolves(events)) == 1
    assert _resolves(events)[0]["spawned_count"] == 3
    assert state.rally_uses_done == 1

    # No re-telegraph before resolve + 6000 = 9200.
    for t in (3250, 5000, 9150):
        _tick(system, ctx, t)
    assert len(_telegraphs(events)) == 1

    # Use 2 telegraphs at >= 9200, resolves 1200 ms later.
    _tick(system, ctx, 9200)
    assert len(_telegraphs(events)) == 2
    gap = _telegraphs(events)[1]["time_ms"] - _resolves(events)[0]["time_ms"]
    assert gap >= 6000
    _tick(system, ctx, 10400)
    assert len(_resolves(events)) == 2
    assert _resolves(events)[1]["spawned_count"] == 3
    assert state.rally_uses_done == 2

    # Thin the field so use 3 is not rejected by the nearby_limit.
    killed = 0
    for e in ctx.enemies:
        if getattr(e, "enemy_type", "") == "goblin" and killed < 4:
            e.hp = 0
            killed += 1

    for t in (12000, 16350):
        _tick(system, ctx, t)
    assert len(_telegraphs(events)) == 2  # still cooling down (10400 + 6000 = 16400)
    _tick(system, ctx, 16400)
    assert len(_telegraphs(events)) == 3
    _tick(system, ctx, 17600)
    assert len(_resolves(events)) == 3
    assert state.rally_uses_done == 3

    # Max uses consumed: no fourth telegraph ever, even with a clear field.
    for e in ctx.enemies:
        if getattr(e, "enemy_type", "") == "goblin":
            e.hp = 0
    for t in (24000, 60000, 120000):
        _tick(system, ctx, t)
    assert len(_telegraphs(events)) == 3
    assert len(_resolves(events)) == 3
    assert state.rally_uses_done == 3


def test_every_use_gap_is_at_least_the_declared_cooldown():
    system, state, ctx, events = _arm(Grid(), nearby_count=0)
    t = 2000
    while len(_resolves(events)) < 3 and t < 120000:
        t += 50
        _tick(system, ctx, t)
        # Keep the field thin so no use is rejected.
        goblins = [e for e in ctx.enemies
                   if getattr(e, "enemy_type", "") == "goblin" and getattr(e, "is_alive", False)]
        for e in goblins[3:]:
            e.hp = 0
    resolves = _resolves(events)
    telegraphs = _telegraphs(events)
    assert len(resolves) == 3 and len(telegraphs) == 3
    for i in (1, 2):
        assert telegraphs[i]["time_ms"] - resolves[i - 1]["time_ms"] >= 6000


# ---------------------------------------------------------------------------
# Rejected resolution (nearby >= limit): no use, no RNG
# ---------------------------------------------------------------------------

def test_rejected_rally_consumes_no_use_and_no_rng():
    system, state, ctx, events = _arm(Grid(), nearby_count=6)

    _tick(system, ctx, 3200)
    assert len(_resolves(events)) == 1
    assert _resolves(events)[0]["spawned_count"] == 0
    assert _resolves(events)[0]["nearby_goblin_count"] == 6
    assert state.spawn_rng.calls == []          # no RNG on a rejected use
    assert state.rally_uses_done == 0           # no use consumed
    assert _goblin_count(ctx) == 6              # nothing spawned

    # Thin the field; the rally re-arms after the cooldown and the FULL 3 uses
    # are still available.
    for e in ctx.enemies:
        if getattr(e, "enemy_type", "") == "goblin":
            e.hp = 0
    for t in (4000, 9150):
        _tick(system, ctx, t)
    assert len(_telegraphs(events)) == 1
    _tick(system, ctx, 9200)
    assert len(_telegraphs(events)) == 2
    _tick(system, ctx, 10400)
    assert len(_resolves(events)) == 2
    assert _resolves(events)[1]["spawned_count"] == 3
    assert state.rally_uses_done == 1
    assert state.spawn_rng.calls == [8]


# ---------------------------------------------------------------------------
# No-space resolution: no use, no RNG, no constructor — and it re-arms
# ---------------------------------------------------------------------------

def test_no_space_rally_consumes_nothing_and_rearms(monkeypatch):
    world = Grid(open_tiles=set())
    system, state, ctx, events = _arm(world, nearby_count=0)
    next_id = enemy_module._next_enemy_id
    roster = list(ctx.enemies)

    def must_not_construct(*args, **kwargs):
        pytest.fail("No-space Rally must preflight before constructing a Goblin")

    monkeypatch.setattr(boss_module, "Goblin", must_not_construct)
    _tick(system, ctx, 3200)
    assert len(_resolves(events)) == 1
    assert _resolves(events)[0]["spawned_count"] == 0
    assert ctx.enemies == roster
    assert enemy_module._next_enemy_id == next_id
    assert state.spawn_rng.calls == []          # no RNG on a no-space use
    assert state.rally_uses_done == 0           # no use consumed
    monkeypatch.setattr(boss_module, "Goblin", Goblin)

    # Open the world: the SAME use fires again after the cooldown.
    world.open_tiles = None
    _tick(system, ctx, 9200)
    assert len(_telegraphs(events)) == 2
    _tick(system, ctx, 10400)
    assert len(_resolves(events)) == 2
    assert _resolves(events)[1]["spawned_count"] == 3
    assert state.rally_uses_done == 1
    assert state.spawn_rng.calls == [8]
