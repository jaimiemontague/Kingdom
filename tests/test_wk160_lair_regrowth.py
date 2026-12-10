"""WK160 item 3 — late-game lair regrowth (declared caps/timers).

Contract under test (see game/systems/lairs.py WK160 block):
  * Regrowth checks begin only once the wk167 opening window has closed
    (LAIR_REGROWTH_START_SEC == LAIR_OPENING_RAMP_END_SECONDS == 900 s).
  * At most ONE new lair per LAIR_REGROWTH_INTERVAL_SEC (240 s) check, and
    only while fewer than LAIR_REGROWTH_MIN_LIVE (3) lairs are alive.
  * New lairs rise at least LAIR_REGROWTH_MIN_DIST_TILES (40) from the castle,
    are announced via a "lair_regrown" bus event (+ hud_message), and join
    self.lairs/buildings alive — so attack-lair bounties can target them.
  * At most LAIR_REGROWTH_SESSION_CAP (5) regrown lairs per session.
  * The frozen opening block is untouched: no regrowth before 900 s.
"""

from __future__ import annotations

import math

from config import LAIR_OPENING_RAMP_END_SECONDS, MAP_HEIGHT, MAP_WIDTH
from game.entities.lair import GoblinCamp
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.sim.timebase import set_sim_now_ms
from game.systems.lairs import (
    LAIR_REGROWTH_INTERVAL_SEC,
    LAIR_REGROWTH_MIN_DIST_TILES,
    LAIR_REGROWTH_MIN_LIVE,
    LAIR_REGROWTH_SESSION_CAP,
    LAIR_REGROWTH_START_SEC,
    LairSystem,
)


class BuildableWorld:
    width = MAP_WIDTH
    height = MAP_HEIGHT

    def is_buildable(self, gx, gy, w, h):
        return 1 <= gx and 1 <= gy and gx + w < self.width - 1 and gy + h < self.height - 1

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


class Castle:
    building_type = "castle"
    is_alive = True

    def __init__(self):
        self.grid_x = MAP_WIDTH // 2
        self.grid_y = MAP_HEIGHT // 2
        self.hp = 1000

    def occupies_tile(self, gx, gy):
        return self.grid_x <= gx < self.grid_x + 3 and self.grid_y <= gy < self.grid_y + 3


def _system(now_sec: float, live_lairs: int = 2):
    set_sim_seed(9)
    set_sim_now_ms(int(now_sec * 1000))
    bus = EventBus()
    system = LairSystem(BuildableWorld(), opening_start_ms=0, event_bus=bus)
    castle = Castle()
    buildings = [castle]
    for i in range(live_lairs):
        lair = GoblinCamp(5 + 4 * i, 5)
        system.lairs.append(lair)
        buildings.append(lair)
    return system, buildings, bus, castle


def _events(bus, ev_type):
    return [e for e in bus._queue if e.get("type") == ev_type]


def teardown_function(_fn):
    set_sim_now_ms(0)


def test_regrowth_constants_declared():
    assert LAIR_REGROWTH_START_SEC == float(LAIR_OPENING_RAMP_END_SECONDS) == 900.0
    assert LAIR_REGROWTH_INTERVAL_SEC == 240.0
    assert LAIR_REGROWTH_MIN_LIVE == 3
    assert LAIR_REGROWTH_MIN_DIST_TILES == 40
    assert LAIR_REGROWTH_SESSION_CAP == 5


def test_regrows_one_lair_when_below_three_live_after_window():
    system, buildings, bus, castle = _system(now_sec=901.0, live_lairs=2)
    before = len(system.lairs)
    system.spawn_enemies(0.016, buildings)

    assert len(system.lairs) == before + 1
    new_lair = system.lairs[-1]
    assert new_lair.hp > 0
    assert new_lair in buildings                      # bounty/world-targetable
    dist = math.hypot(new_lair.grid_x - castle.grid_x, new_lair.grid_y - castle.grid_y)
    assert dist >= LAIR_REGROWTH_MIN_DIST_TILES

    regrown = _events(bus, "lair_regrown")
    assert len(regrown) == 1
    assert regrown[0]["entity_id"] == str(new_lair.entity_id)
    assert regrown[0]["lair_type"] == new_lair.building_type
    assert _events(bus, "hud_message"), "regrowth must announce itself on the HUD"


def test_no_regrowth_with_three_or_more_live():
    system, buildings, bus, _castle = _system(now_sec=901.0, live_lairs=3)
    system.spawn_enemies(0.016, buildings)
    assert len(system.lairs) == 3
    assert _events(bus, "lair_regrown") == []


def test_no_regrowth_before_window_closes():
    system, buildings, bus, _castle = _system(now_sec=500.0, live_lairs=0)
    system.spawn_enemies(0.016, buildings)
    assert system.lairs == []
    assert _events(bus, "lair_regrown") == []


def test_regrowth_cadence_is_240s_and_single_shot():
    system, buildings, bus, _castle = _system(now_sec=901.0, live_lairs=0)
    system.spawn_enemies(0.016, buildings)
    assert len(system.lairs) == 1                     # first check regrows one

    # Still below the live floor, but inside the same 240 s window: nothing.
    for sec in (905.0, 1000.0, 1139.0):
        set_sim_now_ms(int(sec * 1000))
        system.spawn_enemies(0.016, buildings)
    assert len(system.lairs) == 1

    # Next check moment (900 + 240 = 1140): exactly one more.
    set_sim_now_ms(int(1141.0 * 1000))
    system.spawn_enemies(0.016, buildings)
    assert len(system.lairs) == 2
    assert len(_events(bus, "lair_regrown")) == 2


def test_session_cap_of_five_regrown_lairs():
    system, buildings, bus, _castle = _system(now_sec=901.0, live_lairs=0)
    sec = 901.0
    for _ in range(8):  # 8 cadence windows, killing everything in between
        system.spawn_enemies(0.016, buildings)
        for lair in system.lairs:
            lair.hp = 0
        sec += LAIR_REGROWTH_INTERVAL_SEC
        set_sim_now_ms(int(sec * 1000))
    assert system._regrown_total <= LAIR_REGROWTH_SESSION_CAP
    assert len(_events(bus, "lair_regrown")) == LAIR_REGROWTH_SESSION_CAP
