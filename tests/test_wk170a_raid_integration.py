"""WK170a — live-engine check: war parties actually march on the player's base.

Unit tests (test_wk170a_lair_raid_stream.py) pin the schedule/caps/intent
contract on a stub world; this drives the real headless GameEngine so the real
Enemy.update movement (long-distance stepping + obstacle detours on the real
map) carries each raider toward its objective. The lair system's session origin
is shifted back past the wk167 opening window so the stream is live at t=0; the
run stops before the 0:30 scripted warband so nothing else can end the session.
"""

from __future__ import annotations

import math
import os

# Silent by contract: this module constructs a GameEngine (no real audio/video device).
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from config import LAIR_RAID_START_SECONDS, SIM_TICK_HZ, TILE_SIZE  # noqa: E402
from game.engine import GameEngine  # noqa: E402


def _dist(a_x, a_y, b_x, b_y) -> float:
    return math.hypot(float(a_x) - float(b_x), float(a_y) - float(b_y))


def test_raiders_march_on_the_base_in_a_live_engine(monkeypatch):
    # This bare engine has no heroes, so ambient monsters keep the castle "under
    # attack" and the siege hold (pinned separately in the unit module) would
    # hold most parties; disable it here to measure the march itself.
    import game.systems.lairs as lairs_mod
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_HOLD_WHILE_CASTLE_UNDER_ATTACK", False)
    engine = GameEngine(headless=True)
    sim = engine.sim
    lair_system = sim.lair_system
    assert lair_system.lairs, "the world must place lairs"
    lair_system._opening_start_ms -= int(LAIR_RAID_START_SECONDS * 1000) + 1000

    dt = 1.0 / float(SIM_TICK_HZ)
    first_seen: dict[str, tuple[int, float, object]] = {}
    marched: list[tuple[float, float, float]] = []  # (tracked_s, start_d, end_d)
    ticks = int(28 * SIM_TICK_HZ)
    for tick in range(1, ticks + 1):
        engine.update(dt)
        for raider in lair_system.live_raiders():
            objective = raider._raid_objective
            assert objective is not None and not getattr(objective, "is_lair", False)
            assert getattr(objective, "building_type", None) is not None
            if raider.entity_id not in first_seen:
                first_seen[raider.entity_id] = (
                    tick, _dist(raider.x, raider.y, objective.center_x, objective.center_y), objective)
                # Released into the live roster (never constructed-then-dropped).
                assert any(raider is e for e in sim.enemies)

    assert len(first_seen) >= 3, "parties must depart within the first lair intervals"
    for raider in lair_system.live_raiders():
        tick0, d0, objective0 = first_seen[raider.entity_id]
        tracked_s = (ticks - tick0) / float(SIM_TICK_HZ)
        if tracked_s < 6.0 or raider._raid_objective is not objective0:
            continue
        d1 = _dist(raider.x, raider.y, objective0.center_x, objective0.center_y)
        marched.append((tracked_s, d0, d1))
        # Every marching raider closes on its objective at >= half its speed
        # (detours + brief leashed fights allowed), or is already at the walls.
        expected = 0.5 * float(raider.speed) * tracked_s
        assert d0 - d1 >= min(expected, d0 - 3 * TILE_SIZE), (raider.enemy_type, tracked_s, d0, d1)
    assert marched, "at least one raider tracked long enough to measure its march"
