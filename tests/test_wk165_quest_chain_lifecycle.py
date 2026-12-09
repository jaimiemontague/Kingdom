"""WK165 quest-chain lifecycle overhaul tests (Agent 05).

Covers the audit register items owned by r1_05_lifecycle_overhaul:
- P0-1: uniform kill-time defeat facts (Ashwing included; guard/tower kills
  via ENEMY_DIED; out-of-phase kills never stall — complete-when-current or
  content-declared skip).
- P0-2: rescuer death re-offers once, then the captive is RELEASED walking
  home (no permanent statues); rescue offer expiry releases too.
- P0-3 (consumer side): detection is cull-order independent — every test here
  that kills via the bus REMOVES the corpse from ctx.enemies first.
- P1-7: live *_target_position refresh each tick while the target lives.
- P1-10: offered chains expire re-offerable.
- P1-11: Ashwing launch REQUIRES a real dragon-cave POI (honest refusal).
- P2-13: launch escrow + D8 refunds, exactly-once per ordering.
- P2-16: revenge accept re-checks boss-alive even with ctx None.
- P2-17 (consumer side): BOSS_DEFEATED defeated_by_* killer attribution.
- P2-18: bounded archives.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from game.events import EventBus, GameEventType
from game.content.quest_chains import (
    ASHWINGS_HOARD,
    BLACKBANNERS_TOLL,
    PREPARE_HUNT,
    RELIC_OF_THE_OLD_SHRINE,
    SCOUT_DRAGON_CAVE,
    SCOUT_FORTRESS,
    INTERCEPT_TOLL_TAKER,
    SLAY_ASHWING,
    CLAIM_HOARD,
)
from game.entities.poi import POI_DEFINITIONS, PointOfInterest
from game.sim.timebase import set_sim_now_ms
from game.systems.economy import EconomySystem
from game.systems.protocol import SystemContext
from game.systems.quest_chain import (
    ASHWING_LAUNCH_REFUSAL_TEXT,
    QUEST_CHAIN_STALLED_EVENT,
    QuestChainSystem,
    _OFFER_EXPIRY_MS,
    _PHASE_BUDGETS_MS,
)


@pytest.fixture(autouse=True)
def _sim_time_reset():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)


class _Hero:
    def __init__(self, *, hero_id="wk165_h1", name="Astra", x=0.0, y=0.0, hp=100, max_hp=100):
        self.hero_id = hero_id
        self.name = name
        self.x = float(x)
        self.y = float(y)
        self.hp = hp
        self.max_hp = max_hp
        self.gold = 0
        self.is_alive = True
        self.is_captured = False
        self.buffs: list = []

    def distance_to(self, x, y):
        return ((self.x - x) ** 2 + (self.y - y) ** 2) ** 0.5

    def add_gold(self, amount):
        self.gold += int(amount)

    def apply_or_refresh_buff(self, name, atk_delta=0, def_delta=0, duration_s=1.0, now_ms=None):
        self.buffs.append((name, atk_delta, def_delta, duration_s))


def _recording_sink(bus: EventBus) -> list[dict]:
    events: list[dict] = []
    bus.subscribe("*", events.append)
    return events


def _ctx(*, heroes=(), enemies=(), pois=(), buildings=(), castle=None, bus=None, economy=None):
    return SystemContext(
        heroes=list(heroes),
        enemies=list(enemies),
        buildings=list(buildings),
        world=None,
        economy=economy,
        event_bus=bus,
        pois=list(pois),
        castle=castle,
    )


def _cave_and_shrine():
    cave = PointOfInterest(20, 12, POI_DEFINITIONS["poi_dragon_cave"])
    shrine = PointOfInterest(10, 12, POI_DEFINITIONS["poi_shrine"])
    return cave, shrine


def _fortress():
    return SimpleNamespace(
        entity_id="poi_blackbanner_fortress",
        poi_type="poi_bandit_fortress",
        poi_def=SimpleNamespace(display_name="Bandit Fortress"),
        x=160.0, y=160.0, center_x=160.0, center_y=160.0,
    )


# ---------------------------------------------------------------------------
# P0-1: out-of-phase Ashwing kill (guard/tower style: ENEMY_DIED, corpse culled)
# ---------------------------------------------------------------------------

def test_ashwing_killed_out_of_phase_by_nonhero_never_stalls_the_chain():
    system = QuestChainSystem()
    bus = EventBus()
    hero = _Hero()
    cave, shrine = _cave_and_shrine()
    ctx = _ctx(heroes=[hero], pois=[cave, shrine], bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_ashwings_hoard(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    assert chain is not None and chain.current_phase_id == SCOUT_DRAGON_CAVE

    # Scout completes -> Ashwing spawns, PREPARE_HUNT becomes current.
    hero.x, hero.y = float(cave.center_x), float(cave.center_y)
    set_sim_now_ms(2_000)
    system.update(ctx, 1 / 60)
    assert chain.current_phase_id == PREPARE_HUNT
    dragon = ctx.enemies[0]

    # Guards/towers kill the dragon OUT OF PHASE: no ENEMY_KILLED (hero) event,
    # only the one-shot enemy_died fact — and the corpse is CULLED before the
    # next quest tick (cull-order independence, audit P0-3).
    bus.emit({
        "type": GameEventType.ENEMY_DIED.value,
        "enemy_id": str(dragon.entity_id),
        "enemy_type": "dragon",
        "name": "Ashwing the Red",
        "time_ms": 2_500,
        "x": float(dragon.x), "y": float(dragon.y),
    })
    bus.flush()
    ctx.enemies.clear()  # corpse gone — the old liveness poll would stall forever

    assert chain.facts["boss_target_defeated"] is True
    assert chain.facts["boss_target_defeated_at_ms"] == 2_500

    # PREPARE_HUNT skip-completes (skip_when_fact), SLAY completes on the fact,
    # and the chain lands on CLAIM_HOARD — no stall, no corpse needed.
    set_sim_now_ms(3_000)
    system.update(ctx, 1 / 60)
    set_sim_now_ms(3_100)
    system.update(ctx, 1 / 60)
    assert chain.current_phase_id == CLAIM_HOARD

    hero.x, hero.y = float(cave.center_x), float(cave.center_y)
    set_sim_now_ms(3_200)
    system.update(ctx, 1 / 60)
    assert chain.status == "completed"


def test_toll_taker_guard_kill_out_of_phase_completes_intercept_when_current():
    system = QuestChainSystem()
    bus = EventBus()
    hero = _Hero(x=0.0, y=0.0)
    fortress = _fortress()
    castle = SimpleNamespace(
        entity_id="castle", name="Castle", x=480.0, y=320.0,
        center_x=480.0, center_y=320.0, building_type="castle", hp=100,
    )
    ctx = _ctx(heroes=[hero], pois=[fortress], buildings=[castle], castle=castle, bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_blackbanners_toll(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    elite = next(e for e in ctx.enemies if getattr(e, "elite_story_name", ""))
    assert chain.current_phase_id == SCOUT_FORTRESS

    # The elite dies while SCOUT is still current (out of phase), killed by a
    # guard (ENEMY_DIED only), corpse culled immediately.
    bus.emit({
        "type": GameEventType.ENEMY_DIED.value,
        "enemy_id": str(elite.entity_id),
        "enemy_type": "bandit",
        "name": str(elite.name),
        "time_ms": 1_500,
    })
    bus.flush()
    ctx.enemies.remove(elite)
    assert chain.facts["elite_target_defeated"] is True

    # Scout completes -> INTERCEPT becomes current and completes IMMEDIATELY
    # from the kill-time fact (complete-when-current).
    hero.x, hero.y = 160.0, 160.0
    set_sim_now_ms(2_000)
    system.update(ctx, 1 / 60)
    assert chain.current_phase_id == INTERCEPT_TOLL_TAKER
    set_sim_now_ms(2_100)
    system.update(ctx, 1 / 60)
    assert chain.facts["elite_target_defeated"] is True
    assert chain.current_phase_index == 2  # ASSAULT_GATE


def test_boss_defeated_event_killer_attribution_uses_defeated_by_fields():
    system = QuestChainSystem()
    bus = EventBus()
    hero = _Hero()
    cave, shrine = _cave_and_shrine()
    ctx = _ctx(heroes=[hero], pois=[cave, shrine], bus=bus)
    set_sim_now_ms(1_000)
    chain = system.start_ashwings_hoard(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    hero.x, hero.y = float(cave.center_x), float(cave.center_y)
    set_sim_now_ms(1_100)
    system.update(ctx, 1 / 60)
    dragon = ctx.enemies[0]

    bus.emit({
        "type": GameEventType.BOSS_DEFEATED.value,
        "boss_id": str(dragon.entity_id),
        "boss_type": "dragon",
        "name": "Ashwing the Red",
        "defeated_by_hero_id": "wk165_h1",
        "defeated_by_hero_name": "Astra",
        "time_ms": 1_200,
    })
    bus.flush()
    assert chain.facts["boss_target_defeated"] is True
    assert chain.facts["boss_target_defeated_by_hero_id"] == "wk165_h1"
    assert chain.facts["boss_target_defeated_by_hero_name"] == "Astra"


# ---------------------------------------------------------------------------
# P1-7: live target positions refresh per tick while the target lives
# ---------------------------------------------------------------------------

def test_live_target_position_refreshes_while_the_target_roams():
    system = QuestChainSystem()
    bus = EventBus()
    hero = _Hero(x=999.0, y=999.0)
    fortress = _fortress()
    ctx = _ctx(heroes=[hero], pois=[fortress], bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_blackbanners_toll(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    elite = next(e for e in ctx.enemies if getattr(e, "elite_story_name", ""))
    first_pos = chain.facts["elite_target_position"]

    elite.x += 96.0
    elite.y += 64.0
    set_sim_now_ms(1_100)
    system.update(ctx, 1 / 60)
    assert chain.facts["elite_target_position"] != first_pos
    assert chain.facts["elite_target_position"] == (float(elite.x), float(elite.y))


# ---------------------------------------------------------------------------
# P0-2 / handoff #2: stall watchdog + hero-loss re-offer + offer expiry
# ---------------------------------------------------------------------------

def test_phase_watchdog_emits_stalled_and_rearms_bounded():
    system = QuestChainSystem()
    bus = EventBus()
    events = _recording_sink(bus)
    hero = _Hero(x=0.0, y=0.0)
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    shrine = PointOfInterest(5, 5, POI_DEFINITIONS["poi_shrine"])
    ctx = _ctx(heroes=[hero], pois=[ruins, shrine], bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_relic_of_the_old_shrine(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    budget = _PHASE_BUDGETS_MS["scout_location"]

    set_sim_now_ms(1_000 + budget + 1)
    system.update(ctx, 1 / 60)
    bus.flush()
    stalls = [e for e in events if e["type"] == QUEST_CHAIN_STALLED_EVENT]
    assert len(stalls) == 1
    assert stalls[0]["chain_id"] == chain.chain_id
    assert stalls[0]["reason"] == "phase_timeout"

    # Within the next budget window: no re-emission (bounded, not every tick).
    set_sim_now_ms(1_000 + budget + 5_000)
    system.update(ctx, 1 / 60)
    bus.flush()
    assert len([e for e in events if e["type"] == QUEST_CHAIN_STALLED_EVENT]) == 1

    # After another full budget: one more (still bounded; history records once).
    set_sim_now_ms(1_000 + 2 * budget + 2)
    system.update(ctx, 1 / 60)
    bus.flush()
    assert len([e for e in events if e["type"] == QUEST_CHAIN_STALLED_EVENT]) == 2
    assert len([r for r in chain.history if r["event"] == "chain_stalled"]) == 1


def test_hero_loss_reoffers_to_next_best_and_resumes_phase():
    system = QuestChainSystem()
    bus = EventBus()
    events = _recording_sink(bus)
    hero = _Hero(hero_id="h_dead", name="Doomed")
    backup = _Hero(hero_id="h_backup", name="Backup", x=32.0, y=0.0)
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    shrine = PointOfInterest(5, 5, POI_DEFINITIONS["poi_shrine"])
    ctx = _ctx(heroes=[hero, backup], pois=[ruins, shrine], bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_relic_of_the_old_shrine(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)

    # Progress one phase so resume semantics are observable.
    hero.x = float(ruins.center_x)
    hero.y = float(ruins.center_y)
    set_sim_now_ms(2_000)
    system.update(ctx, 1 / 60)
    assert chain.current_phase_index == 1

    hero.is_alive = False
    set_sim_now_ms(3_000)
    system.update(ctx, 1 / 60)
    bus.flush()
    assert chain.status == "offered"
    assert chain.facts["reoffer_pending"] is True
    stalls = [e for e in events if e["type"] == QUEST_CHAIN_STALLED_EVENT]
    assert stalls and stalls[-1]["reason"] == "hero_lost"

    # Next tick self-assigns the nearest healthy hero and RESUMES phase 1.
    set_sim_now_ms(3_100)
    system.update(ctx, 1 / 60)
    assert chain.status == "active"
    assert chain.assigned_hero_id == "h_backup"
    assert chain.current_phase_index == 1, "re-offer must not reset chain progress"


def test_hero_loss_with_no_replacement_fails_after_window_and_forfeits_escrow():
    system = QuestChainSystem()
    bus = EventBus()
    economy = EconomySystem()
    hero = _Hero(hero_id="h_dead")
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    ctx = _ctx(heroes=[hero], pois=[ruins], bus=bus, economy=economy)

    gold_before = economy.player_gold
    set_sim_now_ms(1_000)
    chain = system.start_relic_of_the_old_shrine(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    assert economy.player_gold == gold_before - RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold

    hero.is_alive = False
    set_sim_now_ms(2_000)
    system.update(ctx, 1 / 60)  # re-offer window opens
    assert chain.status == "offered"
    set_sim_now_ms(2_000 + 60_000 + 1)
    system.update(ctx, 1 / 60)  # window elapses, nobody healthy
    assert chain.status == "failed"
    assert chain.history[-1]["reason"] == "hero_lost"
    # Hero death FORFEITS the escrow (D8) — and settlement is exactly-once.
    assert economy.player_gold == gold_before - RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold
    system.update(ctx, 1 / 60)
    assert economy.player_gold == gold_before - RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold


def test_offered_chain_expires_reofferable_with_half_escrow_refund():
    system = QuestChainSystem()
    bus = EventBus()
    economy = EconomySystem()
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    ctx = _ctx(pois=[ruins], bus=bus, economy=economy)

    gold_before = economy.player_gold
    set_sim_now_ms(1_000)
    chain = system.offer_relic_of_the_old_shrine(ctx=ctx, event_bus=bus, now_ms=1_000)
    assert chain is not None and chain.status == "offered"
    escrow = RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold
    assert economy.player_gold == gold_before - escrow

    set_sim_now_ms(1_000 + _OFFER_EXPIRY_MS + 1)
    system.update(ctx, 1 / 60)
    assert chain.status == "failed"
    assert chain.history[-1]["reason"] == "expired"
    assert economy.player_gold == gold_before - escrow + escrow // 2
    # exactly-once under repeated ticks
    system.update(ctx, 1 / 60)
    assert economy.player_gold == gold_before - escrow + escrow // 2
    # re-offerable: a fresh offer goes through immediately
    fresh = system.offer_relic_of_the_old_shrine(ctx=ctx, event_bus=bus)
    assert fresh is not None and fresh.chain_id != chain.chain_id


# ---------------------------------------------------------------------------
# P2-13: remaining escrow orderings (completion consume; deferred settlement)
# ---------------------------------------------------------------------------

def test_completion_consumes_escrow_no_refund():
    system = QuestChainSystem()
    bus = EventBus()
    economy = EconomySystem()
    hero = _Hero()
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    shrine = PointOfInterest(5, 5, POI_DEFINITIONS["poi_shrine"])
    ctx = _ctx(heroes=[hero], pois=[ruins, shrine], bus=bus, economy=economy)

    gold_before = economy.player_gold
    set_sim_now_ms(1_000)
    chain = system.start_relic_of_the_old_shrine(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    escrow = RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold

    # Drive scout -> collect -> deliver by walking the hero.
    for target, t in ((ruins, 2_000), (ruins, 3_000), (shrine, 4_000)):
        hero.x, hero.y = float(target.center_x), float(target.center_y)
        set_sim_now_ms(t)
        system.update(ctx, 1 / 60)
    assert chain.status == "completed"
    assert chain.facts["escrow_settled"] is True
    assert chain.facts["escrow_refund_gold"] == 0
    assert economy.player_gold == gold_before - escrow
    # Relic blessing payoff: the courier got the buff fact.
    assert any(b[0] == "Blessing of the Old Shrine" for b in hero.buffs)
    system.update(ctx, 1 / 60)
    assert economy.player_gold == gold_before - escrow


def test_target_missing_failure_refunds_half_even_when_settled_deferred():
    system = QuestChainSystem()
    bus = EventBus()
    economy = EconomySystem()
    hero = _Hero()
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    ctx = _ctx(heroes=[hero], pois=[ruins], bus=bus, economy=economy)

    gold_before = economy.player_gold
    set_sim_now_ms(1_000)
    chain = system.start_relic_of_the_old_shrine(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    escrow = RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold

    # Terminal transition arrives through a ctx-less path (event handler style):
    system.fail_chain(chain, ctx=None, event_bus=bus, now_ms=2_000, reason="target_missing")
    assert chain.status == "failed"
    # No economy in scope at failure time -> queued, nothing paid yet.
    assert economy.player_gold == gold_before - escrow
    # The next economy-carrying tick pays exactly once.
    system.update(ctx, 1 / 60)
    assert economy.player_gold == gold_before - escrow + escrow // 2
    system.update(ctx, 1 / 60)
    assert economy.player_gold == gold_before - escrow + escrow // 2


def test_insufficient_treasury_refuses_chain_launch():
    system = QuestChainSystem()
    bus = EventBus()
    economy = EconomySystem()
    economy.player_gold = RELIC_OF_THE_OLD_SHRINE.launch_escrow_gold - 1
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    ctx = _ctx(pois=[ruins], bus=bus, economy=economy)

    chain = system.offer_relic_of_the_old_shrine(ctx=ctx, event_bus=bus)
    assert chain is None
    assert system.chains == []


# ---------------------------------------------------------------------------
# P1-11: Ashwing honest refusal without a dragon cave
# ---------------------------------------------------------------------------

def test_ashwing_launch_without_cave_refuses_honestly_no_fallback_spawn():
    system = QuestChainSystem()
    bus = EventBus()
    events = _recording_sink(bus)
    shrine = PointOfInterest(5, 5, POI_DEFINITIONS["poi_shrine"])
    ctx = _ctx(pois=[shrine], bus=bus)  # shrine present, NO dragon cave

    chain = system.offer_ashwings_hoard(ctx=ctx, event_bus=bus)
    bus.flush()
    assert chain is None
    assert system.chains == []
    hud = [e for e in events if e["type"] == GameEventType.HUD_MESSAGE.value]
    assert hud and hud[0]["text"] == ASHWING_LAUNCH_REFUSAL_TEXT


# ---------------------------------------------------------------------------
# P2-16: revenge accept re-checks boss-alive even with ctx None
# ---------------------------------------------------------------------------

def test_revenge_accept_refuses_dead_boss_with_ctx_none():
    system = QuestChainSystem()
    bus = EventBus()
    fallen = _Hero(hero_id="h_fallen", name="Fallen")
    boss = SimpleNamespace(
        entity_id="boss_rusk_1", name="Rusk Blackbanner", enemy_type="bandit_lord",
        x=100.0, y=100.0, is_alive=True, hero_id="",
    )
    chain = system.record_blackbanner_revenge(boss=boss, hero=fallen, event_bus=bus, now_ms=1_000)
    assert chain is not None and chain.status == "offered"

    # The boss dies (any killer); the kill-time fact lands via the bus.
    system._ensure_defeat_event_hooks(bus)
    bus.emit({
        "type": GameEventType.ENEMY_DIED.value,
        "enemy_id": "boss_rusk_1",
        "enemy_type": "bandit_lord",
        "name": "Rusk Blackbanner",
        "time_ms": 2_000,
    })
    bus.flush()
    assert chain.facts["boss_target_defeated"] is True

    avenger = _Hero(hero_id="h_avenger", name="Avenger")
    # ctx is None — the fact alone must refuse the accept (no 220g payday).
    assert system.accept_chain(chain.chain_id, None, hero=avenger, event_bus=bus) is False
    assert chain.status == "offered"


# ---------------------------------------------------------------------------
# P0-2: rescuer death -> one re-offer -> captive release (no statues)
# ---------------------------------------------------------------------------

def _captured_rescue_fixture(system: QuestChainSystem, bus: EventBus):
    captive = _Hero(hero_id="h_captive", name="Captive", x=50.0, y=50.0)
    rescuer = _Hero(hero_id="h_rescuer", name="Rescuer", x=0.0, y=0.0)
    fortress = _fortress()
    ctx = _ctx(heroes=[captive, rescuer], pois=[fortress], bus=bus)

    # Minimal real-ish capture protocol on the stub.
    def begin_capture(**kwargs):
        from game.sim.contracts import HeroCaptureState
        captive.is_captured = True
        state = HeroCaptureState(
            hero_id="h_captive", hero_name="Captive",
            captor_boss_id=kwargs.get("captor_boss_id", ""),
            captor_boss_name=kwargs.get("captor_boss_name", ""),
            captor_boss_type=kwargs.get("captor_boss_type", ""),
            location_id=kwargs.get("location_id", ""),
            location_name=kwargs.get("location_name", ""),
            source_chain_id=kwargs.get("source_chain_id", ""),
            source_chain_type=kwargs.get("source_chain_type", ""),
            captured_at_ms=int(kwargs.get("captured_at_ms", 0)),
            status="captured",
        )
        captive.capture_state = state
        return state

    released = {"count": 0}

    def release_capture(*, rescued_at_ms=None):
        captive.is_captured = False
        released["count"] += 1
        return captive.capture_state

    captive.begin_capture = begin_capture
    captive.release_capture = release_capture

    toll = system.offer_blackbanners_toll(ctx=ctx, hero=captive, event_bus=bus, now_ms=1_000)
    system.accept_chain(toll.chain_id, hero=captive, event_bus=bus, now_ms=1_000)
    boss = SimpleNamespace(
        entity_id="boss_rusk_2", name="Rusk Blackbanner", enemy_type="bandit_lord",
        x=160.0, y=160.0, is_alive=True,
    )
    system.capture_blackbanner_hero(
        captive, killer=boss, source_chain=toll, ctx=ctx, event_bus=bus, now_ms=1_500
    )
    rescue = next(c for c in system.chains if c.chain_type == "blackbanner_rescue")
    return ctx, captive, rescuer, rescue, released


def test_rescuer_death_reoffers_once_then_releases_the_captive():
    system = QuestChainSystem()
    bus = EventBus()
    set_sim_now_ms(1_000)
    ctx, captive, rescuer, rescue, released = _captured_rescue_fixture(system, bus)

    assert system.accept_chain(rescue.chain_id, ctx, hero=rescuer, event_bus=bus, now_ms=2_000)
    rescuer.is_alive = False
    set_sim_now_ms(3_000)
    system.update(ctx, 1 / 60)
    # One re-offer granted — not an instant orphaning failure.
    assert rescue.status == "offered"
    assert rescue.facts["reoffer_pending"] is True
    assert captive.is_captured is True

    # No other healthy hero exists (captive is captured) -> window elapses ->
    # the captive is RELEASED walking home with the escape fact (NO statue).
    set_sim_now_ms(3_000 + 60_000 + 1)
    system.update(ctx, 1 / 60)
    assert rescue.status == "failed"
    assert captive.is_captured is False
    assert released["count"] == 1
    assert rescue.facts["captive_escaped"] is True
    assert any(r["event"] == "captive_escaped" for r in rescue.history)
    assert system.get_active_captured_hero_snapshots() == ()


def test_expired_rescue_offer_releases_the_captive():
    system = QuestChainSystem()
    bus = EventBus()
    set_sim_now_ms(1_000)
    ctx, captive, _rescuer, rescue, released = _captured_rescue_fixture(system, bus)
    assert rescue.status == "offered"

    set_sim_now_ms(1_500 + _OFFER_EXPIRY_MS + 1)
    system.update(ctx, 1 / 60)
    assert rescue.status == "failed"
    failed_records = [r for r in rescue.history if r["event"] == "chain_failed"]
    assert failed_records and failed_records[0]["reason"] == "expired"
    assert captive.is_captured is False
    assert released["count"] == 1
    assert rescue.facts["captive_escaped"] is True


def test_completed_rescue_buffs_the_rescued_hero():
    system = QuestChainSystem()
    bus = EventBus()
    set_sim_now_ms(1_000)
    ctx, captive, rescuer, rescue, released = _captured_rescue_fixture(system, bus)

    assert system.accept_chain(rescue.chain_id, ctx, hero=rescuer, event_bus=bus, now_ms=2_000)
    # Rescuer reaches the captive's held location.
    target = rescue.facts.get("origin_target_position") or (160.0, 160.0)
    rescuer.x, rescuer.y = float(target[0]), float(target[1])
    set_sim_now_ms(2_500)
    system.update(ctx, 1 / 60)
    assert rescue.status == "completed"
    assert released["count"] == 1
    assert captive.is_captured is False
    assert rescue.facts["captive_escaped"] is False
    assert any(b[0] == "Rescued Resolve" for b in captive.buffs)


# ---------------------------------------------------------------------------
# Payoffs: Bane of Blackbanner title
# ---------------------------------------------------------------------------

def test_blackbanner_completion_awards_bane_of_blackbanner_title():
    system = QuestChainSystem()
    bus = EventBus()
    hero = _Hero()
    fortress = _fortress()
    castle = SimpleNamespace(
        entity_id="castle", name="Castle", x=480.0, y=320.0,
        center_x=480.0, center_y=320.0, building_type="castle", hp=100,
    )
    ctx = _ctx(heroes=[hero], pois=[fortress], buildings=[castle], castle=castle, bus=bus)

    set_sim_now_ms(1_000)
    chain = system.start_blackbanners_toll(ctx=ctx, hero=hero, event_bus=bus, now_ms=1_000)
    assert chain.facts["reward_title"] == "Bane of Blackbanner"

    # March the chain: scout -> intercept -> gate -> boss -> claim.
    hero.x, hero.y = 160.0, 160.0
    set_sim_now_ms(1_100)
    system.update(ctx, 1 / 60)
    elite = next(e for e in ctx.enemies if getattr(e, "elite_story_name", ""))
    elite.hp = 0
    set_sim_now_ms(1_200)
    system.update(ctx, 1 / 60)
    hero.x, hero.y = chain.facts["gate_target_position"]
    set_sim_now_ms(1_300)
    system.update(ctx, 1 / 60)
    boss = next(e for e in ctx.enemies if getattr(e, "enemy_type", "") == "bandit_lord")
    boss.hp = 0
    set_sim_now_ms(1_400)
    system.update(ctx, 1 / 60)
    hero.x, hero.y = castle.center_x, castle.center_y
    set_sim_now_ms(1_500)
    system.update(ctx, 1 / 60)

    assert chain.status == "completed"
    assert getattr(hero, "current_title", "") == "Bane of Blackbanner"
    assert "Bane of Blackbanner" in getattr(hero, "earned_titles", [])


# ---------------------------------------------------------------------------
# P2-18: bounded archives
# ---------------------------------------------------------------------------

def test_archived_chain_lists_are_capped_at_twenty():
    system = QuestChainSystem()
    bus = EventBus()
    ruins = PointOfInterest(30, 30, POI_DEFINITIONS["poi_ancient_ruins"])
    ctx = _ctx(pois=[ruins], bus=bus)
    for i in range(25):
        chain = system.offer_relic_of_the_old_shrine(ctx=ctx, event_bus=bus, now_ms=1_000 + i)
        system.fail_chain(chain, ctx=ctx, event_bus=bus, now_ms=2_000 + i, reason="abandoned")
    assert len(system.failed_chains) == 20
    # Oldest dropped, newest kept.
    assert system.failed_chains[-1].failed_at_ms == 2_024
