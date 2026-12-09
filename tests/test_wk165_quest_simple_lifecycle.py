"""WK165 simple-quest lifecycle tests (Agent 05).

Audit items:
- P1-9: accepted quests can no longer dangle forever — capture fails loudly,
  the watchdog emits QUEST_STALLED + re-pins (raid_lair-style, generalized),
  and the timeout fails the quest with reason "expired".
- P2-13 (D8): expired/no-fault failures refund 50% of the escrow exactly
  once; hero death/capture forfeits.
- P2-14: QUEST_HERO_RETURNED is now emitted FOR REAL on post-completion home
  arrival (decision of record: emit, not delete the consumer).
- Digest rail: the empty system remains a true no-op.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.events import EventBus, GameEventType
from game.sim.timebase import set_sim_now_ms
from game.systems.economy import EconomySystem
from game.systems.protocol import SystemContext
from game.systems.quest import (
    QUEST_STALLED_EVENT,
    QuestSystem,
    _QUEST_EXPIRE_GRACE_MS,
    _QUEST_STALL_BUDGET_MS,
)


@pytest.fixture(autouse=True)
def _sim_time_reset():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)


class _Hero:
    def __init__(self, *, hero_id="wk165_q1", name="Astra", x=0.0, y=0.0):
        self.hero_id = hero_id
        self.name = name
        self.x = float(x)
        self.y = float(y)
        self.hp = 100
        self.max_hp = 100
        self.gold = 0
        self.is_alive = True
        self.is_captured = False
        self.home_building = None

    def add_gold(self, amount):
        self.gold += int(amount)


class _FakePoi:
    def __init__(self, x=640.0, y=640.0):
        self.entity_id = "poi_wk165"
        self.center_x = float(x)
        self.center_y = float(y)
        self.x = float(x)
        self.y = float(y)
        self.hp = 100


def _sink(bus: EventBus) -> list[dict]:
    events: list[dict] = []
    bus.subscribe("*", events.append)
    return events


def _ctx(*, heroes=(), buildings=(), bus=None, economy=None, castle=None):
    return SystemContext(
        heroes=list(heroes),
        enemies=[],
        buildings=list(buildings),
        world=None,
        economy=economy,
        event_bus=bus,
        castle=castle,
    )


class _ExplosiveContext:
    def __getattr__(self, name):
        raise AssertionError(f"empty QuestSystem.update must not touch ctx: {name}")


def test_empty_quest_system_update_is_a_true_noop():
    qs = QuestSystem()
    qs.update(_ExplosiveContext(), 1 / 60)
    assert qs.quests == []


def test_captured_hero_fails_quest_with_hero_captured_and_forfeits():
    qs = QuestSystem()
    bus = EventBus()
    events = _sink(bus)
    economy = EconomySystem()
    assert economy.fund_quest(100)
    gold_after_escrow = economy.player_gold

    hero = _Hero()
    poi = _FakePoi()
    quest = qs.create_quest("b1", "find_poi", poi, 100)
    quest.accept(hero)

    hero.is_captured = True
    qs.update(_ctx(heroes=[hero], buildings=[poi], bus=bus, economy=economy), 1 / 60)
    bus.flush()

    failed = [e for e in events if e["type"] == GameEventType.QUEST_FAILED.value]
    assert len(failed) == 1
    assert failed[0]["reason"] == "hero_captured"
    assert failed[0]["hero"] == "Astra" and failed[0]["hero_id"] == "wk165_q1"
    assert failed[0]["refund"] == 0, "capture forfeits (hero at fault)"
    assert economy.player_gold == gold_after_escrow


def test_accepted_quest_watchdog_stalls_then_expires_with_half_refund():
    from game.entities.hero import Hero, HeroState

    qs = QuestSystem()
    bus = EventBus()
    events = _sink(bus)
    economy = EconomySystem()
    assert economy.fund_quest(100)
    gold_after_escrow = economy.player_gold

    hero = Hero(0.0, 0.0, hero_id="wk165_real", name="Borin")
    poi = _FakePoi(640.0, 640.0)
    set_sim_now_ms(1_000)
    quest = qs.create_quest("b1", "find_poi", poi, 100)
    quest.accept(hero)
    ctx = _ctx(heroes=[hero], buildings=[poi], bus=bus, economy=economy)

    budget = _QUEST_STALL_BUDGET_MS["find_poi"]

    # Budget breach -> one QUEST_STALLED + the generalized re-pin remediation.
    set_sim_now_ms(1_000 + budget + 1)
    qs.update(ctx, 1 / 60)
    bus.flush()
    stalls = [e for e in events if e["type"] == QUEST_STALLED_EVENT]
    assert len(stalls) == 1
    assert stalls[0]["reason"] == "quest_timeout"
    assert stalls[0]["quest_id"] == quest.quest_id
    assert hero.state == HeroState.MOVING, "re-pin points the idle hero at the goal"
    assert hero.target_position == (poi.center_x, poi.center_y)

    # Stall is emitted once, not every tick.
    qs.update(ctx, 1 / 60)
    bus.flush()
    assert len([e for e in events if e["type"] == QUEST_STALLED_EVENT]) == 1

    # Grace elapses -> expired + 50% refund, exactly once.
    set_sim_now_ms(1_000 + budget + _QUEST_EXPIRE_GRACE_MS + 2)
    qs.update(ctx, 1 / 60)
    bus.flush()
    failed = [e for e in events if e["type"] == GameEventType.QUEST_FAILED.value]
    assert len(failed) == 1 and failed[0]["reason"] == "expired"
    assert failed[0]["refund"] == 50
    assert economy.player_gold == gold_after_escrow + 50
    qs.update(ctx, 1 / 60)
    assert economy.player_gold == gold_after_escrow + 50


def test_hero_death_still_forfeits_full_escrow():
    qs = QuestSystem()
    bus = EventBus()
    events = _sink(bus)
    economy = EconomySystem()
    assert economy.fund_quest(80)
    gold_after_escrow = economy.player_gold

    hero = _Hero()
    poi = _FakePoi()
    quest = qs.create_quest("b1", "find_poi", poi, 80)
    quest.accept(hero)
    hero.is_alive = False
    qs.update(_ctx(heroes=[hero], buildings=[poi], bus=bus, economy=economy), 1 / 60)
    bus.flush()
    failed = [e for e in events if e["type"] == GameEventType.QUEST_FAILED.value]
    assert len(failed) == 1 and failed[0]["reason"] == "hero_died"
    assert failed[0]["refund"] == 0
    assert economy.player_gold == gold_after_escrow


def test_quest_hero_returned_emitted_on_real_home_arrival_once():
    qs = QuestSystem()
    bus = EventBus()
    events = _sink(bus)
    hero = _Hero(x=640.0, y=640.0)
    hero.home_building = SimpleNamespace(center_x=0.0, center_y=0.0)
    poi = _FakePoi(640.0, 640.0)
    set_sim_now_ms(1_000)
    quest = qs.create_quest("b1", "find_poi", poi, 60)
    quest.accept(hero)
    ctx = _ctx(heroes=[hero], buildings=[poi], bus=bus)

    # Hero is at the POI -> completes; still far from home -> no return yet.
    qs.update(ctx, 1 / 60)
    bus.flush()
    assert quest.completed is True
    returned = [e for e in events if e["type"] == GameEventType.QUEST_HERO_RETURNED.value]
    assert returned == []

    set_sim_now_ms(2_000)
    qs.update(ctx, 1 / 60)
    bus.flush()
    assert [e for e in events if e["type"] == GameEventType.QUEST_HERO_RETURNED.value] == []

    # Hero walks home -> the event fires exactly once, with names.
    hero.x, hero.y = TILE_SIZE, 0.0
    set_sim_now_ms(3_000)
    qs.update(ctx, 1 / 60)
    bus.flush()
    returned = [e for e in events if e["type"] == GameEventType.QUEST_HERO_RETURNED.value]
    assert len(returned) == 1
    assert returned[0]["hero"] == "Astra"
    assert returned[0]["quest_id"] == quest.quest_id

    set_sim_now_ms(4_000)
    qs.update(ctx, 1 / 60)
    bus.flush()
    assert len([e for e in events if e["type"] == GameEventType.QUEST_HERO_RETURNED.value]) == 1


def test_slay_quest_timeout_applies_without_repin():
    """slay_enemy_type has no goal position: no re-pin, but the timeout still
    bounds it (audit P1-9 — no more eternal dangles)."""
    qs = QuestSystem()
    bus = EventBus()
    events = _sink(bus)
    hero = _Hero()
    set_sim_now_ms(1_000)
    quest = qs.create_quest("b1", "slay_enemy_type", "goblin", 90, count=3)
    quest.accept(hero)
    ctx = _ctx(heroes=[hero], bus=bus)

    budget = _QUEST_STALL_BUDGET_MS["slay_enemy_type"]
    set_sim_now_ms(1_000 + budget + _QUEST_EXPIRE_GRACE_MS + 2)
    qs.update(ctx, 1 / 60)  # first breach tick: QUEST_STALLED (stall-before-fail)
    qs.update(ctx, 1 / 60)  # grace already elapsed: expired
    bus.flush()
    stalls = [e for e in events if e["type"] == QUEST_STALLED_EVENT]
    assert len(stalls) == 1
    failed = [e for e in events if e["type"] == GameEventType.QUEST_FAILED.value]
    assert len(failed) == 1 and failed[0]["reason"] == "expired"
