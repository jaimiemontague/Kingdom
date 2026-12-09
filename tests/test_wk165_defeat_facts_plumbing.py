"""WK165 r1_03 — defeat-fact plumbing contract pins (audit P0-1, P0-3, P1-6, P2-17, P2-21).

Agent 03 emission-contract tests for sprint wk165_quest_saga_a:

1. ``enemy_died`` one-shot facts fire for EVERY enemy death (guard/tower kills
   included), pre-cull, with a self-contained payload
   (enemy_id/enemy_type/name/x/y [+ killer_kind]).
2. ``BOSS_DEFEATED`` exposes the killer under the canonical names the quest
   handlers read (``hero_id`` / ``hero``), with the legacy
   ``defeated_by_hero_id`` / ``defeated_by_hero_name`` spellings kept as
   aliases — fixed at the contract level in ``EventBus.emit``, no double-emit.
3. Characterization: a REAL ``SimEngine.update`` tick kills a chain-relevant
   enemy with no hero involvement, the dead-entity cull rebinds
   ``sim.enemies`` (the P0-3 alias is broken on purpose by rebuilding the
   system ctx post-cull), and a minimal stub subscriber still detects the
   death via events alone.
4. Quest-critical subscriber faults fail LOUD under DETERMINISTIC_SIM/tests
   (re-raise) and are fault-latched in production; render/audio swallow
   semantics unchanged.
5. ``_nearest_healthy_chain_hero`` never double-books a hero already assigned
   to another live chain.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from game.entities.buildings.base import Building
from game.entities.enemy import Enemy
from game.entities.hero import Hero
from game.entities.quest_giver import QuestGiver
from game.events import EventBus, GameEventType
from game.sim.combat_feedback import emit_new_deaths
from game.sim.timebase import set_sim_now_ms
from game.sim_engine import SimEngine


@pytest.fixture(autouse=True)
def _sim_time_reset():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)


def _dead_enemy(name: str = "Rusk Blackbanner", enemy_type: str = "bandit_lord") -> Enemy:
    enemy = Enemy(400.0, 416.0, enemy_type)
    enemy.name = name
    enemy.take_damage(10**9)  # direct kill: NO hero, so no ENEMY_KILLED fires
    assert not enemy.is_alive
    return enemy


def _stub_sim(*enemies: Enemy) -> SimpleNamespace:
    return SimpleNamespace(
        enemies=list(enemies),
        heroes=[],
        event_bus=EventBus(),
        _sim_now_ms=1234,
    )


def _drain(bus: EventBus) -> list[dict]:
    received: list[dict] = []
    bus.subscribe("*", received.append)
    bus.flush()
    return received


# ---------------------------------------------------------------------------
# 1. enemy_died coverage + payload (P0-1 second half)
# ---------------------------------------------------------------------------

def test_enemy_died_fires_once_for_non_hero_kills_with_self_contained_payload():
    enemy = _dead_enemy()
    sim = _stub_sim(enemy)

    emit_new_deaths(sim)
    emit_new_deaths(sim)  # one-shot: a second sweep must not re-emit

    events = [e for e in _drain(sim.event_bus) if e["type"] == GameEventType.ENEMY_DIED.value]
    assert len(events) == 1
    event = events[0]
    # Self-contained identity contract: subscribers are delivered post-cull and
    # must never need a container lookup.
    assert event["enemy_id"] == str(enemy.entity_id)
    assert event["enemy_type"] == "bandit_lord"
    assert event["name"] == "Rusk Blackbanner"
    assert event["x"] == pytest.approx(400.0)
    assert event["y"] == pytest.approx(416.0)
    assert event["time_ms"] == 1234
    assert event["killer_kind"] == ""  # attribution optional; absent -> ""


def test_enemy_died_killer_kind_passes_through_when_stamped():
    enemy = _dead_enemy(name="Toll-Taker", enemy_type="bandit")
    enemy._last_killer_kind = "guard"
    sim = _stub_sim(enemy)

    emit_new_deaths(sim)

    (event,) = [e for e in _drain(sim.event_bus) if e["type"] == GameEventType.ENEMY_DIED.value]
    assert event["killer_kind"] == "guard"


# ---------------------------------------------------------------------------
# 2. BOSS_DEFEATED killer contract (P2-17)
# ---------------------------------------------------------------------------

def test_boss_defeated_killer_is_exposed_under_canonical_handler_names():
    bus = EventBus()
    # Exactly what game/systems/boss_encounter.py:record_defeated_by emits.
    bus.emit(
        {
            "type": GameEventType.BOSS_DEFEATED.value,
            "boss_id": "enemy_77",
            "boss_type": "bandit_lord",
            "name": "Rusk Blackbanner",
            "defeated_by_hero_id": "hero_a",
            "defeated_by_hero_name": "Astra",
            "time_ms": 10,
        }
    )
    (event,) = _drain(bus)
    # The names the quest-chain defeat handler reads (quest_chain.py ~1320).
    assert event["hero_id"] == "hero_a"
    assert event["hero"] == "Astra"
    # Legacy spellings stay present and equal — single emit, no double-emission.
    assert event["defeated_by_hero_id"] == "hero_a"
    assert event["defeated_by_hero_name"] == "Astra"


def test_boss_defeated_alias_is_symmetric_and_never_invents_a_killer():
    bus = EventBus()
    bus.emit(
        {
            "type": GameEventType.BOSS_DEFEATED.value,
            "boss_id": "enemy_78",
            "hero_id": "hero_b",
            "hero": "Borin",
        }
    )
    bus.emit(
        {
            "type": GameEventType.BOSS_DEFEATED.value,
            "boss_id": "enemy_79",
            "defeated_by_hero_id": None,  # unattributed defeat stays unattributed
            "defeated_by_hero_name": "",
        }
    )
    canonical, unattributed = _drain(bus)
    assert canonical["defeated_by_hero_id"] == "hero_b"
    assert canonical["defeated_by_hero_name"] == "Borin"
    assert "hero_id" not in unattributed
    assert "hero" not in unattributed


def test_alias_normalization_touches_only_boss_defeated():
    bus = EventBus()
    bus.emit({"type": GameEventType.ENEMY_KILLED.value, "defeated_by_hero_id": "hero_x"})
    (event,) = _drain(bus)
    assert "hero_id" not in event


# ---------------------------------------------------------------------------
# 3. Characterization: real engine tick, alias broken on purpose (P0-3)
# ---------------------------------------------------------------------------

def test_defeat_detection_survives_post_cull_ctx_rebuild_via_events_alone():
    sim = SimEngine()
    sim.setup_initial_state()
    castle = next(b for b in sim.buildings if getattr(b, "building_type", None) == "castle")

    rusk = Enemy(400.0, 416.0, "bandit_lord")
    rusk.name = "Rusk Blackbanner"
    rusk._last_killer_kind = "guard"
    sim.enemies.append(rusk)

    # Minimal stand-in for 05's chain fact-stamping subscriber: reads ONLY the
    # payload, never a container (the post-cull delivery makes lookups
    # unsupported by contract).
    stamped: dict[str, dict] = {}
    hero_kill_events: list[dict] = []
    sim.event_bus.subscribe(
        GameEventType.ENEMY_DIED,
        lambda e: stamped.__setitem__(str(e.get("enemy_id")), dict(e)),
        critical=True,
    )
    sim.event_bus.subscribe(GameEventType.ENEMY_KILLED, hero_kill_events.append)

    rusk.take_damage(10**9)  # guard/tower-kill stand-in: no hero, no ENEMY_KILLED
    assert not rusk.is_alive

    gs = {"castle": castle, "buildings": sim.buildings, "world": sim.world, "sim": sim}
    sim.update(1.0 / 60.0, gs)

    # The dead-entity cull ran and rebound sim.enemies: rebuilding the system
    # ctx post-cull (the refactor the stale alias used to break) shows no
    # corpse anywhere.
    post_cull_ctx = sim._build_system_context()
    assert rusk not in post_cull_ctx.enemies
    assert rusk not in sim.enemies

    # Delivery order contract: subscribers run at the engine's frame-end
    # flush, strictly post-cull.
    assert str(rusk.entity_id) not in stamped
    sim.event_bus.flush()

    fact = stamped[str(rusk.entity_id)]
    assert fact["name"] == "Rusk Blackbanner"
    assert fact["enemy_type"] == "bandit_lord"
    assert fact["x"] == pytest.approx(400.0)
    assert fact["y"] == pytest.approx(416.0)
    assert fact["killer_kind"] == "guard"
    # No hero kill happened: ENEMY_KILLED stayed silent for this death, so the
    # chain-relevant fact above came from enemy_died alone (P0-1 second half).
    assert not any(e.get("enemy_id") == str(rusk.entity_id) for e in hero_kill_events)
    # The quest-critical subscriber ran clean: nothing latched.
    assert sim.event_bus.subscriber_faults == []


# ---------------------------------------------------------------------------
# 4. Quest-critical subscriber loudness (P2-21, bounded)
# ---------------------------------------------------------------------------

def test_critical_subscriber_fault_raises_under_tests():
    bus = EventBus()

    def boom(event):
        raise RuntimeError("chain hook broke")

    bus.subscribe(GameEventType.ENEMY_DIED, boom, critical=True)
    bus.emit({"type": GameEventType.ENEMY_DIED.value})

    with pytest.raises(RuntimeError, match="chain hook broke"):
        bus.flush()
    assert bus.subscriber_faults and bus.subscriber_faults[0]["critical"] is True
    bus.flush()  # queue was cleared on raise: later flushes are clean


def test_mark_critical_owner_escalates_bound_subscribers():
    class _QuestChainStub:
        def handler(self, event):
            raise RuntimeError("defeat hook broke")

    stub = _QuestChainStub()
    bus = EventBus()
    bus.subscribe(GameEventType.BOSS_DEFEATED, stub.handler)  # registered plain
    bus.mark_critical_owner(stub)  # engine-side escalation (sim_engine wiring)
    bus.emit({"type": "boss_defeated"})

    with pytest.raises(RuntimeError, match="defeat hook broke"):
        bus.flush()


def test_non_critical_fault_is_swallowed_but_latched_and_later_subscribers_run():
    bus = EventBus()
    seen: list[dict] = []

    def render_boom(event):
        raise ValueError("render boom")

    bus.subscribe("enemy_died", render_boom)
    bus.subscribe("enemy_died", seen.append)
    bus.emit({"type": "enemy_died"})

    bus.flush()  # no raise: production sandbox preserved for render/audio

    assert len(seen) == 1
    (fault,) = bus.subscriber_faults
    assert fault["event_type"] == "enemy_died"
    assert fault["critical"] is False
    assert "render boom" in fault["error"]


def test_critical_fault_is_latched_not_raised_when_strict_forced_off(monkeypatch):
    monkeypatch.setenv("KINGDOM_EVENT_STRICT", "0")  # production semantics
    bus = EventBus()

    def boom(event):
        raise RuntimeError("quiet in production")

    bus.subscribe("enemy_died", boom, critical=True)
    bus.emit({"type": "enemy_died"})

    bus.flush()  # swallow — but never silently

    (fault,) = bus.subscriber_faults
    assert fault["critical"] is True
    assert "quiet in production" in fault["error"]


# ---------------------------------------------------------------------------
# 5. Assignment seam: no double-booking (P1-6)
# ---------------------------------------------------------------------------

def _sim_with_post():
    sim = SimEngine()
    post = Building(10, 10, "herald_post")
    post.is_constructed = True
    post.construction_started = True
    sim.buildings.append(post)
    giver = QuestGiver(post)
    sim.quest_givers.append(giver)
    return sim, giver


def test_second_chain_launch_books_the_next_hero_not_the_assigned_one():
    sim, giver = _sim_with_post()
    hero_a = Hero(float(giver.x) + 10.0, float(giver.y), hero_id="hero_a", name="Astra")
    hero_b = Hero(float(giver.x) + 200.0, float(giver.y), hero_id="hero_b", name="Borin")
    sim.heroes.extend([hero_a, hero_b])

    first = sim.create_quest_chain(giver.giver_id, "blackbanners_toll")
    assert first is not None
    assert first.assigned_hero_id == "hero_a"  # nearest healthy hero

    second = sim.create_quest_chain(giver.giver_id, "relic_of_the_old_shrine")
    assert second is not None
    assert second.assigned_hero_id == "hero_b"  # hero_a is already booked


def test_exhausted_hero_pool_falls_back_to_offer_instead_of_double_booking():
    sim, giver = _sim_with_post()
    hero_a = Hero(float(giver.x) + 10.0, float(giver.y), hero_id="hero_a", name="Astra")
    sim.heroes.append(hero_a)

    first = sim.create_quest_chain(giver.giver_id, "blackbanners_toll")
    assert first is not None and first.assigned_hero_id == "hero_a"

    second = sim.create_quest_chain(giver.giver_id, "relic_of_the_old_shrine")
    assert second is not None
    assert second.status == "offered"  # waits for a recruit; never double-books
    assert str(second.assigned_hero_id or "") == ""


def test_live_chain_assigned_hero_ids_helper_contract():
    sim = SimEngine()
    assert sim._live_chain_assigned_hero_ids() == set()  # no chains: inert

    sim.quest_chain_system.chains.extend(
        [
            SimpleNamespace(status="active", assigned_hero_id="h_active"),
            SimpleNamespace(status="offered", assigned_hero_id="h_offered"),
            SimpleNamespace(status="offered", assigned_hero_id=""),
            SimpleNamespace(status="completed", assigned_hero_id="h_done"),
            SimpleNamespace(status="failed", assigned_hero_id="h_failed"),
        ]
    )
    assert sim._live_chain_assigned_hero_ids() == {"h_active", "h_offered"}
