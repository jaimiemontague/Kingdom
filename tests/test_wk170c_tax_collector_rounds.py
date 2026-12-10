"""WK170c — tax collector must never freeze when a stop is destroyed (Agent 06 lane).

Owner playtest (Ursina, --no-llm): "Same thing with tax collector" — the
collector stood still in a walk pose for the rest of the session.

ROOT CAUSE (35-sim-min realistic soak, tmp/wk170c/before): when the building
the collector is walking to is destroyed, ``game/sim/building_lifecycle.py``
(and ``CleanupManager``) null ``tax_collector.target_guild`` but leave
``state == MOVING_TO_GUILD``. ``TaxCollector.update`` only acted on that state
while ``target_guild`` was truthy, so the collector froze on the spot forever
(seed 3: last collection at minute 5, then 26 frozen minutes labelled
``MOVING_TO_GUILD|g=-``; seed 11: last at minute 9, 23 frozen minutes).
Queued ``guilds_to_visit`` stops could also be destroyed before arrival.

FIX (game/entities/tax_collector.py): a MOVING_TO_GUILD tick with a dead /
cleared / no-longer-present stop advances the round (next standing stop, else
RETURNING with gold, else WAITING which re-plans); COLLECTING skips dead
queued stops the same way.

These tests FAIL pre-fix (frozen collector) and pass post-fix.
"""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("DETERMINISTIC_SIM", "1")

import pygame

from config import SIM_TICK_HZ
from game.entities.tax_collector import CollectorState, TaxCollector


class _Castle:
    center_x = 100.0
    center_y = 100.0
    hp = 500


class _Guild:
    def __init__(self, x: float, gold: int = 10):
        self.center_x = x
        self.center_y = 100.0
        self.hp = 100
        self.stored_tax_gold = gold

    def collect_taxes(self) -> int:
        g, self.stored_tax_gold = self.stored_tax_gold, 0
        return g


class _Economy:
    player_gold = 0
    total_tax_collected = 0


def test_cleared_target_advances_to_next_standing_stop():
    """Unit (no world): lifecycle-style target clear + a dead queued stop."""
    castle = _Castle()
    tc = TaxCollector(castle)
    dead_queued = _Guild(300.0)
    live = _Guild(400.0)
    gone = _Guild(200.0)
    buildings = [live, dead_queued]
    tc.state = CollectorState.MOVING_TO_GUILD
    tc.target_guild = None          # what building_lifecycle does on destroy
    tc.guilds_to_visit = [dead_queued, live]
    dead_queued.hp = 0              # destroyed before the collector got there
    tc.update(1.0 / SIM_TICK_HZ, buildings, _Economy())
    assert tc.state == CollectorState.MOVING_TO_GUILD and tc.target_guild is live, (
        "collector did not advance past a cleared target / dead queued stop "
        f"(state={tc.state}, target={tc.target_guild})"
    )

    # Target removed from the building list (not merely nulled): same rule.
    tc.target_guild = gone
    tc.guilds_to_visit = []
    tc.carried_gold = 7
    tc.update(1.0 / SIM_TICK_HZ, buildings, _Economy())
    assert tc.state == CollectorState.RETURNING and tc.target_guild is None, (
        "collector carrying gold should head home when its last stop is gone"
    )

    tc.state = CollectorState.MOVING_TO_GUILD
    tc.target_guild = None
    tc.carried_gold = 0
    tc.update(1.0 / SIM_TICK_HZ, buildings, _Economy())
    assert tc.state == CollectorState.WAITING, "empty-handed collector should re-plan (WAITING)"


def _build_engine():
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.sim.determinism import set_sim_seed

    engine = GameEngine(headless=True)
    set_sim_seed(20261210)
    engine.ai_controller = BasicAI(llm_brain=None)
    engine.sim.spawner.spawn = lambda dt, *, buildings=None, **_kw: []  # type: ignore[assignment]
    engine.sim.lair_system.spawn_enemies = lambda dt, buildings: []  # type: ignore[assignment]
    return engine


def test_destroyed_stop_mid_trip_does_not_freeze_collector():
    """Engine-level: destroy the stop the collector is walking to (real
    lifecycle path, hp=0) and require the round to continue.

    Pre-fix: MOVING_TO_GUILD with target_guild=None forever (0 visits after).
    """
    pygame.init()
    try:
        engine = _build_engine()
        tc = engine.sim.tax_collector
        dt = 1.0 / float(SIM_TICK_HZ)

        victim = None
        for _ in range(int(SIM_TICK_HZ * 60)):
            engine.update(dt)
            engine.enemies.clear()
            t = getattr(tc, "target_guild", None)
            if (tc.state == CollectorState.MOVING_TO_GUILD and t is not None
                    and getattr(t, "building_type", None) != "castle"
                    and tc.distance_to(t.center_x, t.center_y) > 48):
                victim = t
                break
        assert victim is not None, "collector never set out on a round within 60 sim-s"
        victim.hp = 0  # destroyed while the collector is en route

        visits_after = 0
        frozen_ticks = 0
        max_frozen_ticks = 0
        prev_state = tc.state
        for _ in range(int(SIM_TICK_HZ * 45)):
            engine.update(dt)
            engine.enemies.clear()
            if prev_state == CollectorState.COLLECTING and tc.state != CollectorState.COLLECTING:
                visits_after += 1
            prev_state = tc.state
            if tc.state == CollectorState.MOVING_TO_GUILD and tc.target_guild is None:
                frozen_ticks += 1
                max_frozen_ticks = max(max_frozen_ticks, frozen_ticks)
            else:
                frozen_ticks = 0

        print(f"WK170C_TC victim={getattr(victim, 'building_type', '?')} "
              f"visits_after={visits_after} max_frozen_ticks={max_frozen_ticks} state={tc.state}")
        assert max_frozen_ticks <= 2, (
            f"collector sat in MOVING_TO_GUILD with no target for {max_frozen_ticks} ticks "
            "after its stop was destroyed (pre-fix: forever)"
        )
        assert visits_after >= 1, (
            "collector completed no collection in 45 sim-s after its stop was destroyed "
            "(pre-fix: frozen, 0 visits)"
        )
    finally:
        try:
            pygame.quit()
        except Exception:
            pass
