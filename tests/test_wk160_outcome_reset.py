"""WK160 item 5 — GameOutcome latch + Restart reset-isolation battery.

Headless, in-process proofs (the fresh-process determinism pin lives in
tests/test_wk68_determinism_reset.py::test_restart_session_matches_fresh_process_digest):

- defeat latches ONE GameOutcome (idempotent) and pauses;
- the outcome record captures actual session stats (hero losses, bosses,
  taxes, quest tallies) from real bus events;
- the victory seam latches and cannot be overwritten by a later defeat;
- restart_session clears the latch, selection, counters, pending callbacks and
  creates one new seeded session on a fresh bus/sim clock;
- the old session's event bus is inert after restart (no cross-session leaks);
- a restarted session's ticked state is byte-equal to a freshly constructed
  engine's (same process, same seed);
- request_restart is applied at the frame-safe point in tick_simulation.
"""

from __future__ import annotations

import pygame
import pytest

from config import DEFAULT_SPEED_TIER
from game.engine import GameEngine
from game.events import GameEventType
from game.sim.timebase import get_time_multiplier, set_sim_now_ms, set_time_multiplier


@pytest.fixture(autouse=True)
def headless_env(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    yield
    set_time_multiplier(DEFAULT_SPEED_TIER)
    set_sim_now_ms(0)
    pygame.quit()


def _build(**kwargs) -> GameEngine:
    return GameEngine(headless=True, **kwargs)


def _castle(engine: GameEngine):
    return next(b for b in engine.buildings if getattr(b, "building_type", None) == "castle")


def _destroy_castle(engine: GameEngine) -> None:
    _castle(engine).hp = 0
    engine.event_bus.emit({"type": GameEventType.CASTLE_DESTROYED.value, "building_type": "castle"})
    engine._flush_event_bus()


def _tick(engine: GameEngine, ticks: int) -> None:
    for _ in range(ticks):
        engine.update(0.05)


def _session_fingerprint(engine: GameEngine) -> tuple:
    """Deterministic primitive digest of the live session state."""

    def unit_row(u):
        return (
            type(u).__name__,
            round(float(getattr(u, "x", 0.0)), 4),
            round(float(getattr(u, "y", 0.0)), 4),
            int(getattr(u, "hp", 0)),
            str(getattr(u, "state", "")),
        )

    return (
        int(engine.sim._sim_now_ms),
        int(engine.economy.player_gold),
        int(engine.economy.total_tax_collected),
        tuple(
            (str(getattr(b, "building_type", "")), int(b.grid_x), int(b.grid_y), int(b.hp))
            for b in engine.buildings
        ),
        tuple(unit_row(h) for h in engine.heroes),
        tuple(unit_row(e) for e in engine.enemies),
        tuple(unit_row(p) for p in engine.peasants),
        tuple(unit_row(g) for g in engine.guards),
    )


# ---------------------------------------------------------------------------
# Latch semantics
# ---------------------------------------------------------------------------

def test_defeat_latches_one_outcome_and_pauses():
    engine = _build()
    _tick(engine, 20)
    assert engine.outcome is None and not engine.paused
    _destroy_castle(engine)
    first = engine.outcome
    assert first is not None
    assert first.result == "defeat" and first.reason == "castle_destroyed"
    assert first.sim_time_ms == engine.sim._sim_now_ms
    assert engine.paused and engine._castle_loss_handled
    # Second castle event / direct latch call: the first record wins.
    engine.event_bus.emit({"type": GameEventType.CASTLE_DESTROYED.value})
    engine._flush_event_bus()
    engine._latch_outcome("defeat", "castle_destroyed_again")
    assert engine.outcome is first


def test_outcome_captures_actual_session_stats():
    engine = _build()
    bus = engine.event_bus
    bus.emit({"type": "hero_died", "name": "Aldous", "hero_id": "h1",
              "hero_class": "warrior", "killer_type": "goblin_warchief"})
    bus.emit({"type": "hero_died", "name": "Brina", "hero_id": "h2",
              "hero_class": "ranger", "killer_type": "wolf"})
    bus.emit({"type": "boss_defeated", "name": "Goblin Warchief", "boss_id": "b1"})
    bus.emit({"type": "quest_completed", "quest_id": 1, "name": "Raid the Lair"})
    bus.emit({"type": "quest_chain_failed", "chain_id": 2, "name": "Blackbanner's Toll",
              "reason": "hero_died"})
    engine._flush_event_bus()
    engine.economy.total_tax_collected = 412
    _destroy_castle(engine)
    outcome = engine.outcome
    assert [h["name"] for h in outcome.heroes_lost] == ["Aldous", "Brina"]
    assert outcome.heroes_lost[0]["hero_class"] == "warrior"
    assert outcome.bosses_slain == ("Goblin Warchief",)
    assert outcome.gold_taxes == 412
    assert outcome.quests_completed == 1
    assert outcome.quests_failed == 1


def test_victory_seam_latches_and_defeat_cannot_overwrite():
    engine = _build()
    _tick(engine, 10)
    engine.record_victory("survive_time")
    outcome = engine.outcome
    assert outcome is not None and outcome.result == "victory"
    assert outcome.reason == "survive_time"
    assert engine.paused
    _destroy_castle(engine)
    assert engine.outcome is outcome  # the first latch wins


# ---------------------------------------------------------------------------
# Restart isolation
# ---------------------------------------------------------------------------

def test_restart_clears_session_state_and_reseeds():
    engine = _build()
    _tick(engine, 60)
    # Contaminate the session: selection, stats, speed tier, defeat.
    if engine.heroes:
        engine.selected_hero = engine.heroes[0]
    engine.event_bus.emit({"type": "hero_died", "name": "Aldous", "hero_id": "h1"})
    engine._flush_event_bus()
    set_time_multiplier(0.0)
    _destroy_castle(engine)
    old_sim, old_bus = engine.sim, engine.event_bus

    engine.restart_session()

    assert engine.sim is not old_sim and engine.event_bus is not old_bus
    assert engine.outcome is None
    assert not engine.paused and not engine._castle_loss_handled
    assert not engine._pending_restart
    assert engine.sim._sim_now_ms == 0
    assert engine._sim_accumulator == 0.0 and engine._sim_tick_counter == 0
    assert get_time_multiplier() == DEFAULT_SPEED_TIER
    # Selection cleared (ID-based SelectionState replaced).
    assert engine.selected_hero is None and engine.selected_building is None
    # Session stats reset with the new bus.
    assert engine._session_stats.heroes_lost == []
    # New castle at full HP; entity lists are the fresh initial state.
    assert _castle(engine).hp == _castle(engine).max_hp
    assert engine.heroes == [] and engine.enemies == []
    # Class/module-global ID counters were re-run by the reset contract.
    from game.systems.bounty import Bounty
    from game.systems.quest import Quest
    assert Bounty._NEXT_ID == 1 and Quest._NEXT_ID == 1
    # The new session ticks cleanly.
    _tick(engine, 20)
    assert engine.sim._sim_now_ms == 1000


def test_old_bus_is_inert_after_restart():
    engine = _build()
    _destroy_castle(engine)
    old_bus = engine.event_bus
    engine.restart_session()
    # Events on the DEAD session's bus must not touch the new session's
    # stats recorder or re-latch an outcome.
    old_bus.emit({"type": "hero_died", "name": "Ghost Hero"})
    old_bus.emit({"type": GameEventType.CASTLE_DESTROYED.value})
    old_bus.flush()
    assert engine._session_stats.heroes_lost == []
    assert engine.outcome is None and not engine.paused


def test_restarted_session_matches_fresh_engine_in_process():
    """Restart == fresh construction, proven on ticked state in ONE process.

    (The fresh-PROCESS equivalence is pinned by the extended wk68 suite; this
    complements it with a full entity/economy fingerprint after real ticks.)
    """
    engine = _build()
    _tick(engine, 150)
    engine.event_bus.emit({"type": "hero_died", "name": "Aldous", "hero_id": "h1"})
    engine._flush_event_bus()
    _destroy_castle(engine)
    engine.restart_session()
    _tick(engine, 200)
    restarted = _session_fingerprint(engine)

    fresh = _build()
    _tick(fresh, 200)
    fresh_fp = _session_fingerprint(fresh)

    assert restarted == fresh_fp, (
        "Restarted session diverged from a freshly constructed same-seed "
        "engine after 200 ticks — Restart leaked old-session state."
    )


def test_request_restart_is_applied_at_frame_safe_point():
    engine = _build()
    _destroy_castle(engine)
    old_sim = engine.sim
    engine.request_restart()
    assert engine.sim is old_sim  # queued, not yet applied
    engine.tick_simulation(0.05)  # frame-safe point applies it
    assert engine.sim is not old_sim
    assert engine.outcome is None and not engine.paused
    # And the loop keeps running normally afterwards.
    engine.tick_simulation(0.05)
    assert engine.sim._sim_now_ms > 0
