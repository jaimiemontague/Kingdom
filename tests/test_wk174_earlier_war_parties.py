"""WK174 — earlier war parties (owner directive 2026-12-16: "starting at 3:00 is
too late for war parties").

Contract under test (game/systems/lairs.py raid stream; config WK174 knobs in the
"WK170a — Lair War Parties" block):

  * The first war party musters at 1:30 NORMAL / 1:15 HARD; EASY keeps 15:00.
    The revert switch (LAIR_RAID_EARLY_STORM_ENABLED = False) restores 15:00 at
    every tier with a schedule byte-identical to the pre-WK174 code (embedded
    digests captured from the pre-change tree on the same fixture).
  * War fronts open on their OWN schedule (raid start + placement slot * the
    tier's front stagger), decoupled from the wk167 ambient wake-up
    (2:00 / 2:35 / 3:10 / 3:45 / 4:20), one at a time, never early.
  * Nothing departs before the tier's start; the ambient (wk167 opening) spawn
    stream is byte-identical to the pre-WK174 code; the raid stream makes zero
    RNG draws.
  * The mid/late storm (6:00 .. 15:00 alive-raider budget) stays within +-10% of
    the wk172a curve; the first muster still reads as a war party.
"""

from __future__ import annotations

import hashlib
import math
import os
import random

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")  # silent by contract

import pytest  # noqa: E402

import config  # noqa: E402
import game.systems.lairs as lairs_mod  # noqa: E402
from config import (  # noqa: E402
    LAIR_OPENING_DORMANT_SECONDS,
    LAIR_OPENING_STAGGER_SECONDS,
    LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY,
    LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY,
    LAIR_RAID_ROSTERS,
    LAIR_RAID_START_SECONDS,
    SIM_TICK_HZ,
)
from game.events import EventBus  # noqa: E402
from game.entities.lair import BanditCamp, GoblinCamp, SkeletonCrypt, SpiderNest, WolfDen  # noqa: E402
from game.sim.determinism import set_sim_seed  # noqa: E402
from game.sim.timebase import set_sim_now_ms  # noqa: E402
from game.systems.difficulty import DifficultyLevel, DifficultySystem  # noqa: E402
from game.systems.lairs import (  # noqa: E402
    LairSystem,
    raid_alive_cap,
    raid_front_open_sec,
    raid_front_stagger_sec,
    raid_party_size,
    raid_start_sec,
)

EASY, NORMAL, HARD = DifficultyLevel.EASY, DifficultyLevel.NORMAL, DifficultyLevel.HARD
_TIERS = (EASY, NORMAL, HARD)
_LAIRS = (GoblinCamp, WolfDen, SkeletonCrypt, SpiderNest, BanditCamp)
WK67_DIGEST_TICKS = 300


# ---------------------------------------------------------------------------
# Fixture (same geometry as tests/test_wk170a_lair_raid_stream.py::_setup, so
# the pre-WK174 digests below were captured on exactly this world).
# ---------------------------------------------------------------------------

class OpenWorld:
    width = config.MAP_WIDTH
    height = config.MAP_HEIGHT

    def is_buildable(self, gx, gy, w, h):
        return 1 <= gx and 1 <= gy and gx + w < self.width - 1 and gy + h < self.height - 1

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


class PlayerBuilding:
    def __init__(self, gx, gy, building_type="castle", size=(3, 3), hp=500):
        self.grid_x = gx
        self.grid_y = gy
        self.size = size
        self.building_type = building_type
        self.hp = hp
        self.max_hp = hp
        self.layer = 0
        self.is_constructed = True
        self.is_under_attack = False

    @property
    def is_alive(self):
        return self.hp > 0

    @property
    def is_targetable(self):
        return self.hp > 0

    @property
    def center_x(self):
        return (self.grid_x + self.size[0] / 2) * config.TILE_SIZE

    @property
    def center_y(self):
        return (self.grid_y + self.size[1] / 2) * config.TILE_SIZE

    def occupies_tile(self, gx, gy):
        return (self.grid_x <= gx < self.grid_x + self.size[0]
                and self.grid_y <= gy < self.grid_y + self.size[1])


def _clock(sec: float) -> None:
    set_sim_now_ms(int(round(sec * 1000)))


def teardown_function(_fn):
    set_sim_now_ms(0)


def _setup(difficulty=NORMAL, seed=170, lair_classes=_LAIRS):
    set_sim_seed(seed)
    _clock(0.0)
    bus = EventBus()
    system = LairSystem(OpenWorld(), difficulty=DifficultySystem(difficulty),
                        opening_start_ms=0, event_bus=bus)
    system._regrown_total = lairs_mod.LAIR_REGROWTH_SESSION_CAP  # isolate from wk160 regrowth
    mw, mh = config.MAP_WIDTH, config.MAP_HEIGHT
    castle = PlayerBuilding(mw // 2, mh // 2, "castle")
    farm = PlayerBuilding(mw // 2 + 8, mh // 2, "farm", size=(2, 2), hp=150)
    buildings = [castle, farm]
    for i, cls in enumerate(lair_classes):
        ang = 2.0 * math.pi * i / max(1, len(lair_classes))
        lair = cls(int(mw // 2 + 60 * math.cos(ang)), int(mh // 2 + 60 * math.sin(ang)))
        lair.opening_stagger_index = i
        system.lairs.append(lair)
        buildings.append(lair)
    return system, buildings, bus


def _drive(system, buildings, start_sec, end_sec, dt=0.25, on_tick=None):
    """Advance the lair system (raiders die on release); returns [(sec, enemy)]."""
    out = []
    sec = start_sec
    while sec < end_sec:
        _clock(sec)
        got = system.spawn_enemies(dt, buildings)
        for e in got:
            out.append((round(sec, 3), e))
            if getattr(e, "lair_raider", False):
                e.hp = 0
        if on_tick is not None:
            on_tick(sec, got)
        sec += dt
    return out


def _departures(bus):
    return [e for e in bus._queue if e.get("type") == "lair_raid_departed"]


def _slot_of(system):
    return {str(l.building_type): int(l.opening_stagger_index) for l in system.lairs}


def _wake_sec(slot: int) -> float:
    """The lair's wk167 AMBIENT wake-up (unchanged by WK174)."""
    return LAIR_OPENING_DORMANT_SECONDS + slot * LAIR_OPENING_STAGGER_SECONDS


def _sha1(rows) -> str:
    return hashlib.sha1(repr(rows).encode("utf-8")).hexdigest()


def _digests(level, end_sec):
    system, buildings, bus = _setup(difficulty=level)
    released = _drive(system, buildings, 0.0, end_sec)
    deps = [(d["time_ms"], d["lair_type"], d["party_size"], d["objective_type"]) for d in _departures(bus)]
    raiders = [(s, type(e).__name__, e.x, e.y) for s, e in released if getattr(e, "lair_raider", False)]
    ambient = [(s, type(e).__name__, e.x, e.y) for s, e in released if not getattr(e, "lair_raider", False)]
    return {"deps": (len(deps), _sha1(deps)), "raiders": (len(raiders), _sha1(raiders)),
            "ambient": (len(ambient), _sha1(ambient))}


# Captured from the PRE-WK174 tree (wk173 working tree, 2026-12-16) on the
# fixture above, seed 170, dt 0.25, 0 -> 1100 s: (count, sha1(repr(rows))).
_PRE_WK174_SWITCH_OFF = {
    "easy": {"deps": (32, "28742573d9b5b571361b061b33989b2d0e17bbe5"),
             "raiders": (348, "c4a1780fb3a382fab7470dacf730a2014e6e98d3"),
             "ambient": (252, "3cdbdc3bc3d639e8b487fd90a7c8db8b1c82ffc8")},
    "normal": {"deps": (36, "be6531a80dd51c8293a2715fa90b9d685c92ede8"),
               "raiders": (497, "4cfd449c856dffe4b5ca54f6ba9af17d4b2a0813"),
               "ambient": (386, "2cb6ece53a51a1dea06ee2d5297125b5cb4cc6ed")},
    "hard": {"deps": (46, "926d4c87db6b29928358f8a9c6d521a3b34e3901"),
             "raiders": (763, "675d7f1fdd6bc0ebb0d7286f0c71d49eee953fef"),
             "ambient": (537, "f3c8d61198fbc6e0b633cd9ac341b474bd987637")},
}
# Ambient (non-raider) lair spawns 0 -> 400 s, pre-WK174 tree: (count, sha1).
_PRE_WK174_AMBIENT_400 = {
    "easy": (13, "0ba59ad03ae50002b8c3055c3d2cbae4d92a2f33"),
    "normal": (20, "f568405b66a48e7cb2a662cc3940b769eeabe073"),
    "hard": (31, "72239087b3d2c65611052cfecaf0b5f74486948a"),
}

# wk172a alive-raider budget (the shipped curve before WK174) at the mid/late marks.
_WK172A_BUDGET = {
    "normal": {360: 19, 480: 27, 600: 37, 720: 49, 900: 70},
    "hard": {360: 31, 480: 40, 600: 52, 720: 66, 900: 90},
}


# ---------------------------------------------------------------------------
# Knobs
# ---------------------------------------------------------------------------

def test_wk174_start_times_and_front_stagger_knobs():
    assert config.LAIR_RAID_EARLY_STORM_ENABLED is True
    start = config.LAIR_RAID_START_SECONDS_BY_DIFFICULTY
    assert start == {"easy": 900.0, "normal": 90.0, "hard": 75.0}
    assert raid_start_sec(NORMAL) == 90.0
    assert raid_start_sec(HARD) == 75.0
    assert raid_start_sec(EASY) == 900.0 == LAIR_RAID_START_SECONDS
    stagger = config.LAIR_RAID_FRONT_STAGGER_SECONDS_BY_DIFFICULTY
    assert stagger["easy"] == 0.0  # EASY: every front opens with its 15:00 storm (unchanged)
    for tier in ("normal", "hard"):
        # ~30-35 s band; = interval + interval/5 so each front opens ON its pulse grid.
        assert 25.0 <= stagger[tier] <= 35.0, tier
        iv = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY[tier]
        assert stagger[tier] == pytest.approx(iv + iv / config.LAIR_INITIAL_COUNT), tier
    # Still far past the WK67 300-tick (~5 s) digest window.
    for tier in _TIERS:
        assert raid_start_sec(tier) * SIM_TICK_HZ > 10 * WK67_DIGEST_TICKS


# ---------------------------------------------------------------------------
# First muster per tier; nothing before it
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("level,expected", [(NORMAL, 90.0), (HARD, 75.0), (EASY, 900.0)])
def test_first_war_party_musters_at_the_tier_start(level, expected):
    system, buildings, bus = _setup(difficulty=level)
    released = _drive(system, buildings, 0.0, expected + 5.0)
    deps = _departures(bus)
    assert deps, level
    first = deps[0]["time_ms"] / 1000.0
    assert expected <= first <= expected + 0.25, (level, first)
    assert all(d["time_ms"] / 1000.0 >= expected for d in deps)
    assert deps[0]["lair_type"] == "goblin_camp"  # slot 0 opens the first front
    raiders = [(s, e) for s, e in released if getattr(e, "lair_raider", False)]
    assert raiders and min(s for s, _e in raiders) >= expected


@pytest.mark.parametrize("level", [NORMAL, HARD])
def test_war_parties_march_while_every_lair_is_still_ambient_dormant(level):
    # Before 2:00 no lair has woken for its AMBIENT stream (wk167), yet the
    # NORMAL/HARD fronts are already open: everything returned is a raider.
    start = raid_start_sec(level)
    assert start < LAIR_OPENING_DORMANT_SECONDS
    system, buildings, bus = _setup(difficulty=level)
    released = _drive(system, buildings, 0.0, LAIR_OPENING_DORMANT_SECONDS - 0.25, dt=1.0 / 20.0)
    assert released, level
    assert all(getattr(e, "lair_raider", False) for _s, e in released)
    assert system._opening_spawned_alive == []
    assert _departures(bus)


# ---------------------------------------------------------------------------
# Decoupled war fronts open one at a time
# ---------------------------------------------------------------------------

_EXPECTED_FRONTS = {
    NORMAL: [90.0, 123.6, 157.2, 190.8, 224.4],   # 1:30 / 2:04 / 2:37 / 3:11 / 3:44
    HARD: [75.0, 101.4, 127.8, 154.2, 180.6],     # 1:15 / 1:41 / 2:08 / 2:34 / 3:01
}


@pytest.mark.parametrize("level", [NORMAL, HARD])
def test_war_fronts_open_one_at_a_time_on_their_own_schedule(level):
    stagger = raid_front_stagger_sec(level)
    opens = [raid_front_open_sec(slot, level) for slot in range(5)]
    assert opens == pytest.approx(_EXPECTED_FRONTS[level])
    # Decoupled from the wk167 ambient wake-up: every front opens BEFORE its
    # lair's ambient stream wakes (the old gate held them all shut until 2:00+).
    for slot, t in enumerate(opens):
        assert t < _wake_sec(slot), (slot, t)
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY[level.value]
    system, buildings, bus = _setup(difficulty=level)
    _drive(system, buildings, 0.0, opens[-1] + interval + 1.0)
    slots = _slot_of(system)
    first_by_slot: dict[int, float] = {}
    for d in _departures(bus):
        t = d["time_ms"] / 1000.0
        slot = slots[d["lair_type"]]
        # Never before its own front opens.
        assert t >= opens[slot] - 1e-6, (d["lair_type"], t, opens[slot])
        first_by_slot.setdefault(slot, t)
    assert sorted(first_by_slot) == [0, 1, 2, 3, 4]
    firsts = [first_by_slot[s] for s in range(5)]
    for slot, t in enumerate(firsts):
        assert opens[slot] <= t <= opens[slot] + 0.25, (slot, t, opens[slot])  # opens ON its pulse
    # One by one: strictly increasing, one stagger apart.
    for a, b in zip(firsts, firsts[1:]):
        assert b - a == pytest.approx(stagger, abs=0.3)
    # Before slot k's front opens, only slots < k have marched.
    for k in range(1, 5):
        early = {slots[d["lair_type"]] for d in _departures(bus) if d["time_ms"] / 1000.0 < opens[k]}
        assert early == set(range(k)), (k, early)


# ---------------------------------------------------------------------------
# Revert switch / EASY: byte-identical to the pre-WK174 code
# ---------------------------------------------------------------------------

def test_switch_off_restores_the_15_00_storm_at_every_tier(monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_EARLY_STORM_ENABLED", False)
    for level in _TIERS:
        assert raid_start_sec(level) == LAIR_RAID_START_SECONDS == 900.0
        for slot in range(5):
            # wk170g rule: the later of the stream start and the lair's wk167 wake-up.
            assert raid_front_open_sec(slot, level) == max(900.0, _wake_sec(slot)) == 900.0


@pytest.mark.parametrize("tier", ["easy", "normal", "hard"])
def test_switch_off_schedule_is_byte_identical_to_pre_wk174(monkeypatch, tier):
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_EARLY_STORM_ENABLED", False)
    level = DifficultyLevel(tier)
    got = _digests(level, 1100.0)
    assert got == _PRE_WK174_SWITCH_OFF[tier], (tier, got)


def test_easy_with_early_storm_on_is_byte_identical_to_pre_wk174():
    assert config.LAIR_RAID_EARLY_STORM_ENABLED is True
    assert _digests(EASY, 1100.0) == _PRE_WK174_SWITCH_OFF["easy"]


# ---------------------------------------------------------------------------
# Ambient opening stream untouched; zero RNG
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("tier", ["easy", "normal", "hard"])
def test_ambient_opening_stream_byte_identical_to_pre_wk174(tier):
    # Raid stream ON (WK174 early fronts marching): the ambient lair spawns over
    # the wk167 opening are exactly the pre-WK174 sequence.
    level = DifficultyLevel(tier)
    assert _digests(level, 400.0)["ambient"] == _PRE_WK174_AMBIENT_400[tier]


def _rng_draw_counter(monkeypatch):
    """Count every draw on any random.Random instance (all game streams)."""
    counter = {"n": 0}
    orig_random = random.Random.random
    orig_bits = random.Random.getrandbits

    def _random(self):
        counter["n"] += 1
        return orig_random(self)

    def _bits(self, k):
        counter["n"] += 1
        return orig_bits(self, k)

    monkeypatch.setattr(random.Random, "random", _random)
    monkeypatch.setattr(random.Random, "getrandbits", _bits)
    return counter


@pytest.mark.parametrize("level", [NORMAL, HARD])
def test_raid_stream_makes_zero_rng_draws(monkeypatch, level):
    # (1) The raid-only window (front opens .. 2:00, ambient still dormant): no draws at all.
    system, buildings, bus = _setup(difficulty=level)
    _drive(system, buildings, 0.0, raid_start_sec(level) - 0.25)
    counter = _rng_draw_counter(monkeypatch)
    global_state = random.getstate()
    released = _drive(system, buildings, raid_start_sec(level), LAIR_OPENING_DORMANT_SECONDS - 0.25)
    assert any(getattr(e, "lair_raider", False) for _s, e in released)
    assert counter["n"] == 0
    assert random.getstate() == global_state
    monkeypatch.undo()

    # (2) Over the whole opening (ambient live too), the stream adds zero draws.
    def draws(enabled):
        monkeypatch.setattr(lairs_mod, "LAIR_RAID_STREAM_ENABLED", enabled)
        system, buildings, _bus = _setup(difficulty=level)
        c = _rng_draw_counter(monkeypatch)
        _drive(system, buildings, 0.0, 400.0)
        n = c["n"]
        monkeypatch.undo()
        return n

    with_stream, without = draws(True), draws(False)
    assert with_stream == without


# ---------------------------------------------------------------------------
# Budget: busier opening, mid/late storm where it was
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("tier", ["normal", "hard"])
def test_mid_late_budget_within_10_percent_of_wk172a(tier):
    level = DifficultyLevel(tier)
    for sec, old in _WK172A_BUDGET[tier].items():
        new = raid_alive_cap(level, float(sec))
        assert abs(new - old) <= 0.10 * old, (tier, sec, new, old)
    assert raid_alive_cap(level, 900.0) == LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY[tier]


def test_first_muster_reads_as_a_war_party_with_a_small_budget():
    for level in (NORMAL, HARD):
        start = raid_start_sec(level)
        for lair_type, roster in LAIR_RAID_ROSTERS.items():
            assert raid_party_size(len(roster), level, start) >= 4, (level, lair_type)
    # Pinned first-muster shape: NORMAL 17 raiders (goblin 8 / spider 10 / bandit 5),
    # HARD 18 (8 / 11 / 6). (The opening is budget-bound: 11 at 1:30 only lifted the
    # 2:00-4:00 near-castle density 1.5x in tmp/wk174_raids; 17 gives ~2.2x.)
    assert raid_alive_cap(NORMAL, raid_start_sec(NORMAL)) == 17
    assert raid_alive_cap(HARD, raid_start_sec(HARD)) == 18
    assert [raid_party_size(n, NORMAL, 90.0) for n in (3, 4, 2)] == [8, 10, 5]
    assert [raid_party_size(n, HARD, 75.0) for n in (3, 4, 2)] == [8, 11, 6]
    # Still a slope, not a wall: far below the full storm (70 / 90).
    assert raid_alive_cap(NORMAL, 90.0) <= 0.25 * LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY["normal"]
    # The opening is busier than wk172a: a raid budget exists from 1:30 (was 0 until 3:00).
    for sec in (90.0, 120.0, 150.0, 179.0):
        assert raid_alive_cap(NORMAL, sec) > 0
    # HARD strictly meaner than NORMAL at every second once NORMAL marches.
    for s in range(90, 1801):
        assert raid_alive_cap(HARD, float(s)) > raid_alive_cap(NORMAL, float(s)), s
