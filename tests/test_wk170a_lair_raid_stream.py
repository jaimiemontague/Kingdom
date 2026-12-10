"""WK170a — Lair War Parties: living lairs stream raiders at the player's base.

Contract under test (game/systems/lairs.py WK170a block; knobs config.LAIR_RAID_*):
  * Inert before LAIR_RAID_START_SECONDS (== the wk167 opening-window end, far
    past the WK67 300-tick digest window); the sacred opening constants are
    untouched.
  * Cadence: each live lair musters one party per tier interval, phase-offset by
    its placement slot; same seed/setup -> byte-identical schedule (no RNG).
  * Composition is lair-typed (config rosters), difficulty-scaled, ramps 50% ->
    100% over LAIR_RAID_RAMP_SECONDS.
  * Raid intent: every raider's target is the player building nearest its lair
    (never a hero/lair); struck raiders fight back, leash back to the march.
  * Destroying a lair stops its stream (un-departed members dropped).
  * Caps: live + pending raiders <= tier cap; <= 1 raider released per call and
    it is FIRST in the returned list (SimEngine keeps result[:free_slots]).
  * The ambient (defender-share) spawn sequence is identical with or without
    the stream.
"""

from __future__ import annotations

import math
import os
import statistics

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")  # silent by contract

import pytest  # noqa: E402

import config  # noqa: E402
import game.systems.lairs as lairs_mod
from config import (
    LAIR_OPENING_ALIVE_CAP,
    LAIR_OPENING_DORMANT_SECONDS,
    LAIR_OPENING_INITIAL_RATE,
    LAIR_OPENING_RAMP_END_SECONDS,
    LAIR_OPENING_STAGGER_SECONDS,
    LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY,
    LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY,
    LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY,
    LAIR_RAID_RAMP_SECONDS,
    LAIR_RAID_ROSTERS,
    LAIR_RAID_START_SECONDS,
    MAP_HEIGHT,
    MAP_WIDTH,
    SIM_TICK_HZ,
    TILE_SIZE,
)
from game.entities.enemy import Bandit, Goblin, Skeleton, SkeletonArcher, Spider, Wolf
from game.entities.lair import BanditCamp, GoblinCamp, SkeletonCrypt, SpiderNest, WolfDen
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.sim.timebase import set_sim_now_ms
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.systems.lairs import (
    LairSystem,
    raid_alive_cap,
    raid_interval_sec,
    raid_party_size,
)

WK67_DIGEST_TICKS = 300


# ---------------------------------------------------------------------------
# Fixtures / stubs
# ---------------------------------------------------------------------------

class OpenWorld:
    width = MAP_WIDTH
    height = MAP_HEIGHT

    def is_buildable(self, gx, gy, w, h):
        return 1 <= gx and 1 <= gy and gx + w < self.width - 1 and gy + h < self.height - 1

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


class PlayerBuilding:
    """Minimal player-side building (the raid objective contract)."""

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
        return (self.grid_x + self.size[0] / 2) * TILE_SIZE

    @property
    def center_y(self):
        return (self.grid_y + self.size[1] / 2) * TILE_SIZE

    def occupies_tile(self, gx, gy):
        return (self.grid_x <= gx < self.grid_x + self.size[0]
                and self.grid_y <= gy < self.grid_y + self.size[1])


class Unit:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.hp = 50
        self.layer = 0

    @property
    def is_alive(self):
        return self.hp > 0


def _clock(sec: float) -> None:
    set_sim_now_ms(int(round(sec * 1000)))


def teardown_function(_fn):
    set_sim_now_ms(0)


def _setup(lair_classes=(GoblinCamp, WolfDen, SkeletonCrypt, SpiderNest, BanditCamp),
           difficulty=DifficultyLevel.NORMAL, seed=170):
    set_sim_seed(seed)
    _clock(0.0)
    bus = EventBus()
    diff = DifficultySystem(difficulty) if difficulty is not None else None
    system = LairSystem(OpenWorld(), difficulty=diff, opening_start_ms=0, event_bus=bus)
    # Isolate the stream from wk160 regrowth (small fixtures sit below its live floor).
    system._regrown_total = lairs_mod.LAIR_REGROWTH_SESSION_CAP
    castle = PlayerBuilding(MAP_WIDTH // 2, MAP_HEIGHT // 2, "castle")
    farm = PlayerBuilding(MAP_WIDTH // 2 + 8, MAP_HEIGHT // 2, "farm", size=(2, 2), hp=150)
    buildings = [castle, farm]
    # Lairs on a ring ~60 tiles out, placement slot = list order (wk167 contract).
    for i, cls in enumerate(lair_classes):
        ang = 2.0 * math.pi * i / max(1, len(lair_classes))
        gx = int(MAP_WIDTH // 2 + 60 * math.cos(ang))
        gy = int(MAP_HEIGHT // 2 + 60 * math.sin(ang))
        lair = cls(gx, gy)
        lair.opening_stagger_index = i
        system.lairs.append(lair)
        buildings.append(lair)
    return system, buildings, bus, castle, farm


def _drive(system, buildings, start_sec, end_sec, dt=0.25, kill_raiders=True, on_tick=None):
    """Advance the lair system; returns [(sec, enemy)] for every returned enemy."""
    out = []
    sec = start_sec
    while sec < end_sec:
        _clock(sec)
        got = system.spawn_enemies(dt, buildings)
        for e in got:
            out.append((round(sec, 3), e))
        if kill_raiders:
            for e in got:
                if getattr(e, "lair_raider", False):
                    e.hp = 0
        if on_tick is not None:
            on_tick(sec, got)
        sec += dt
    return out


def _departures(bus):
    return [e for e in bus._queue if e.get("type") == "lair_raid_departed"]


# ---------------------------------------------------------------------------
# Declared knobs + sacred constants
# ---------------------------------------------------------------------------

def test_knobs_declared_and_difficulty_ordered():
    assert config.LAIR_RAID_STREAM_ENABLED is True
    # Crank verdict: the siege hold would collapse a 60-75 raider storm; it stays a knob.
    assert config.LAIR_RAID_HOLD_WHILE_CASTLE_UNDER_ATTACK is False
    assert 0.0 < config.LAIR_RAID_MIN_PARTY_FRACTION <= 1.0
    iv = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY
    sc = LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY
    cap = LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY
    # EASY gentler (slower, smaller, fewer) < NORMAL < HARD meaner.
    assert iv["easy"] > iv["normal"] > iv["hard"] > 0
    assert sc["easy"] < sc["normal"] < sc["hard"]
    assert cap["easy"] < cap["normal"] < cap["hard"]
    # The global ceiling is never raised (FPS envelope = the 80-monster swarm) and
    # NORMAL's raider plateau sits at/below it. HARD's cap may exceed it on paper:
    # SimEngine admits every lair spawn under MAX_ALIVE_ENEMIES, which binds first.
    assert config.MAX_ALIVE_ENEMIES == 80
    assert cap["normal"] <= config.MAX_ALIVE_ENEMIES
    for lair_type in ("goblin_camp", "wolf_den", "skeleton_crypt", "spider_nest", "bandit_camp"):
        assert LAIR_RAID_ROSTERS[lair_type], lair_type


def test_sacred_opening_constants_untouched():
    assert LAIR_OPENING_DORMANT_SECONDS == 120.0
    assert LAIR_OPENING_RAMP_END_SECONDS == 900.0
    assert LAIR_OPENING_INITIAL_RATE == 0.35
    assert LAIR_OPENING_STAGGER_SECONDS == 35.0
    assert LAIR_OPENING_ALIVE_CAP == 20
    assert config.MAX_ALIVE_ENEMIES == 80
    # The stream only ramps in after the opening window.
    assert LAIR_RAID_START_SECONDS >= LAIR_OPENING_RAMP_END_SECONDS


def test_lair_typed_rosters_and_tier_sizes():
    assert GoblinCamp(5, 5).raid_roster() == (Goblin, Goblin, Goblin)
    assert WolfDen(5, 5).raid_roster() == (Wolf, Wolf, Wolf)
    assert SkeletonCrypt(5, 5).raid_roster() == (Skeleton, SkeletonArcher, Skeleton)
    assert SpiderNest(5, 5).raid_roster() == (Spider,) * 4
    assert BanditCamp(5, 5).raid_roster() == (Bandit, Bandit)
    easy = DifficultySystem(DifficultyLevel.EASY)
    normal = DifficultySystem(DifficultyLevel.NORMAL)
    hard = DifficultySystem(DifficultyLevel.HARD)
    for d in (easy, normal, hard):
        scale = LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY[d.current.value]
        for n in (2, 3, 4):
            assert raid_party_size(n, d) == max(1, math.floor(n * scale + 0.5))
    # Bigger parties as the tier hardens.
    assert raid_party_size(3, easy) < raid_party_size(3, normal) < raid_party_size(3, hard)
    assert raid_interval_sec(easy) > raid_interval_sec(normal) > raid_interval_sec(hard)
    assert raid_alive_cap(easy) < raid_alive_cap(normal) < raid_alive_cap(hard)
    # Ramp: half party at the stream start, full party after the ramp.
    full = raid_party_size(4, normal)
    assert raid_party_size(4, normal, LAIR_RAID_START_SECONDS) == max(1, math.floor(full * 0.5 + 0.5))
    assert raid_party_size(4, normal, LAIR_RAID_START_SECONDS + LAIR_RAID_RAMP_SECONDS) == full


# ---------------------------------------------------------------------------
# Digest inertness
# ---------------------------------------------------------------------------

def test_stream_inert_before_start_and_far_past_digest_window():
    # The WK67 digest scenario is 300 ticks; the stream cannot exist inside it.
    assert LAIR_RAID_START_SECONDS * SIM_TICK_HZ > 100 * WK67_DIGEST_TICKS
    system, buildings, bus, _castle, _farm = _setup()
    for sec in (0.0, WK67_DIGEST_TICKS / SIM_TICK_HZ, 200.0, 600.0, LAIR_RAID_START_SECONDS - 0.25):
        _clock(sec)
        got = system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
        assert not any(getattr(e, "lair_raider", False) for e in got)
    assert system.pending_raiders() == 0
    assert system.live_raiders() == []
    assert _departures(bus) == []
    assert system._raid_next_sec == {}


# ---------------------------------------------------------------------------
# Cadence + determinism
# ---------------------------------------------------------------------------

def _schedule(seed):
    system, buildings, bus, _c, _f = _setup(seed=seed)
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 400.0)
    deps = [(d["time_ms"], d["lair_type"], d["party_size"], d["objective_type"]) for d in _departures(bus)]
    rel = [(sec, type(e).__name__, round(e.x, 1), round(e.y, 1))
           for sec, e in released if getattr(e, "lair_raider", False)]
    return deps, rel


def test_same_seed_same_raid_schedule():
    a = _schedule(seed=170)
    b = _schedule(seed=170)
    assert a == b
    assert len(a[0]) > 0 and len(a[1]) > 0


def test_cadence_is_phase_offset_per_lair_and_one_interval_apart():
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY["normal"]
    system, buildings, bus, _c, _f = _setup()
    _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 3 * interval + 1.0)
    by_lair: dict[str, list[float]] = {}
    for d in _departures(bus):
        by_lair.setdefault(d["lair_type"], []).append(d["time_ms"] / 1000.0)
    assert len(by_lair) == 5, by_lair
    firsts = sorted(times[0] for times in by_lair.values())
    # Phase offsets interval/5 apart -> a party every ~14 s at NORMAL, not a dump.
    gaps = [b - a for a, b in zip(firsts, firsts[1:])]
    for gap in gaps:
        assert gap == pytest.approx(interval / 5, abs=0.3)
    for times in by_lair.values():
        for a, b in zip(times, times[1:]):
            assert b - a == pytest.approx(interval, abs=0.3)


def test_party_members_depart_together_lair_typed():
    system, buildings, bus, _c, _f = _setup(lair_classes=(SpiderNest,))
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS + LAIR_RAID_RAMP_SECONDS,
                      LAIR_RAID_START_SECONDS + LAIR_RAID_RAMP_SECONDS + 2.0, dt=1.0 / SIM_TICK_HZ)
    raiders = [(sec, e) for sec, e in released if getattr(e, "lair_raider", False)]
    full = raid_party_size(4, system.difficulty)
    assert len(raiders) == full  # full NORMAL spider party post-ramp
    assert all(isinstance(e, Spider) for _sec, e in raiders)
    # One per tick: the whole party is out within `full` consecutive ticks.
    secs = [sec for sec, _e in raiders]
    assert max(secs) - min(secs) <= full / SIM_TICK_HZ + 1e-6
    # Same departure tile (pure geometry, no RNG), on the side facing the objective.
    assert len({(e.x, e.y) for _s, e in raiders}) == 1
    lair = system.lairs[0]
    obj = raiders[0][1]._raid_objective
    d_spawn = math.hypot(raiders[0][1].x - obj.center_x, raiders[0][1].y - obj.center_y)
    d_lair = math.hypot(lair.center_x - obj.center_x, lair.center_y - obj.center_y)
    assert d_spawn < d_lair


# ---------------------------------------------------------------------------
# Raid intent
# ---------------------------------------------------------------------------

def test_raiders_target_the_base_building_nearest_their_lair():
    system, buildings, bus, castle, farm = _setup(lair_classes=(GoblinCamp,))
    # Put the farm on the lair's side of town: it is the nearest base building.
    lair = system.lairs[0]
    farm.grid_x = (castle.grid_x + lair.grid_x) // 2
    farm.grid_y = (castle.grid_y + lair.grid_y) // 2
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 1.0,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raiders = [e for _s, e in released if getattr(e, "lair_raider", False)]
    assert raiders
    for r in raiders:
        assert r.target is farm
        assert r._raid_objective is farm
        assert r.raid_lair_type == "goblin_camp"
        assert not getattr(r.target, "is_lair", False)
    dep = _departures(bus)[0]
    assert dep["objective_type"] == "farm"
    assert dep["lair_type"] == "goblin_camp"


def test_struck_raider_fights_back_then_leashes_to_the_march():
    system, buildings, _bus, castle, farm = _setup(lair_classes=(GoblinCamp,))
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 0.1,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raider = next(e for _s, e in released if getattr(e, "lair_raider", False))
    objective = raider._raid_objective
    sec = LAIR_RAID_START_SECONDS + 0.2

    # Struck while marching -> target cleared so Enemy.update rescans the threat.
    raider.hp -= 5
    _clock(sec)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider.target is None

    # Enemy picked a hero right next to it -> the fight holds (within leash).
    hero = Unit(raider.x + TILE_SIZE * 2, raider.y)
    raider.target = hero
    sec += 0.1
    _clock(sec)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider.target is hero

    # The hero runs off past the leash -> back on the march to the objective.
    hero.x = raider.x + TILE_SIZE * (config.LAIR_RAID_LEASH_TILES + 4)
    sec += 0.1
    _clock(sec)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider.target is objective

    # Re-engage cooldown: an immediate hit does not yank it off the march again.
    raider.hp -= 1
    sec += 0.1
    _clock(sec)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider.target is objective


def test_objective_falls_far_away_reroutes_near_it_frees():
    system, buildings, _bus, castle, farm = _setup(lair_classes=(GoblinCamp,))
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 0.1,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raider = next(e for _s, e in released if getattr(e, "lair_raider", False))
    first = raider._raid_objective
    first.hp = 0  # destroyed by someone else while the raider is still far out
    _clock(LAIR_RAID_START_SECONDS + 0.2)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider._raid_objective is not first
    assert raider._raid_objective.hp > 0
    assert raider.target is raider._raid_objective
    assert raider in system.live_raiders()

    # Now the raider is IN town when its objective falls -> free-roam (untracked).
    second = raider._raid_objective
    raider.x, raider.y = second.center_x + TILE_SIZE, second.center_y
    second.hp = 0
    _clock(LAIR_RAID_START_SECONDS + 0.3)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider not in system.live_raiders()


# ---------------------------------------------------------------------------
# Lair death stops the stream
# ---------------------------------------------------------------------------

def test_destroying_a_lair_stops_its_stream():
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY["normal"]
    system, buildings, bus, _c, _f = _setup(lair_classes=(GoblinCamp, SpiderNest))
    goblin_camp = system.lairs[0]
    # First goblin party is mustered; kill the camp before all members depart.
    _clock(LAIR_RAID_START_SECONDS)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert system.pending_raiders() >= 1
    goblin_camp.hp = 0
    system.lairs.remove(goblin_camp)  # building_lifecycle cleanup contract
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS + 0.1,
                      LAIR_RAID_START_SECONDS + 4 * interval)
    raiders = [e for _s, e in released if getattr(e, "lair_raider", False)]
    assert raiders, "the surviving spider nest keeps streaming"
    assert all(e.raid_lair_type == "spider_nest" for e in raiders)
    later = [d for d in _departures(bus) if d["lair_type"] == "goblin_camp"]
    assert len(later) == 1  # only the party mustered before the camp fell


# ---------------------------------------------------------------------------
# Caps
# ---------------------------------------------------------------------------

def test_raid_cap_one_release_per_call_and_raiders_first():
    system, buildings, _bus, _c, _f = _setup()
    cap = raid_alive_cap(system.difficulty)
    seen_max = 0

    def check(sec, got):
        nonlocal seen_max
        raiders = [e for e in got if getattr(e, "lair_raider", False)]
        assert len(raiders) <= 1
        if raiders:
            assert got[0] is raiders[0]
        live = len(system.live_raiders()) + system.pending_raiders()
        assert live <= cap
        seen_max = max(seen_max, len(system.live_raiders()))

    # Raiders never die here: the stream must saturate at the cap, never past it.
    _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 600.0,
           dt=0.1, kill_raiders=False, on_tick=check)
    # Fills to (nearly) the cap: only a top-up smaller than half a party is held.
    assert 0.9 * cap <= seen_max <= cap


def test_stream_inside_opening_window_would_count_against_opening_cap(monkeypatch):
    # Robustness: if a designer ever moves the start inside the wk167 window,
    # raiders share the opening alive cap instead of stacking on top of it.
    start = LAIR_OPENING_DORMANT_SECONDS + 5.0
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_START_SECONDS", start)
    system, buildings, _bus, _c, _f = _setup()
    opening_cap = system._opening_cap()
    peak = 0

    def check(sec, got):
        nonlocal peak
        # wk167 contract: overshoot bounded by one ambient pack (<= 4).
        assert len(system._opening_spawned_alive) <= opening_cap + 4
        peak = max(peak, len(system._opening_spawned_alive))

    _drive(system, buildings, start, start + 250.0, dt=0.1, kill_raiders=False, on_tick=check)
    raiders = system.live_raiders()
    assert raiders
    assert all(any(r is e for e in system._opening_spawned_alive) for r in raiders)
    assert peak >= opening_cap  # the shared cap actually bound


def test_stream_disabled_flag(monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_STREAM_ENABLED", False)
    system, buildings, bus, _c, _f = _setup()
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 200.0)
    assert not any(getattr(e, "lair_raider", False) for _s, e in released)
    assert _departures(bus) == []


def test_ambient_defender_share_identical_with_and_without_stream(monkeypatch):
    def ambient(enabled):
        monkeypatch.setattr(lairs_mod, "LAIR_RAID_STREAM_ENABLED", enabled)
        system, buildings, _bus, _c, _f = _setup(seed=171)
        released = _drive(system, buildings, LAIR_RAID_START_SECONDS - 30.0,
                          LAIR_RAID_START_SECONDS + 200.0, dt=0.1)
        return [(sec, type(e).__name__, e.x, e.y) for sec, e in released
                if not getattr(e, "lair_raider", False)]

    with_stream = ambient(True)
    without = ambient(False)
    assert with_stream == without
    assert len(with_stream) > 0


def test_lair_risen_after_stream_start_gets_one_interval_of_grace():
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY["normal"]
    system, buildings, bus, _c, _f = _setup(lair_classes=(GoblinCamp,))
    _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 5.0)
    risen = SpiderNest(MAP_WIDTH // 2 - 60, MAP_HEIGHT // 2)
    risen.opening_stagger_index = 0          # wk160 regrowth contract
    risen.regrown_at_sec = LAIR_RAID_START_SECONDS + 5.0
    system.lairs.append(risen)
    buildings.append(risen)
    t0 = LAIR_RAID_START_SECONDS + 5.0
    _drive(system, buildings, t0, t0 + interval - 1.0)
    assert not [d for d in _departures(bus) if d["lair_type"] == "spider_nest"]
    _drive(system, buildings, t0 + interval - 1.0, t0 + interval + 1.0)
    assert len([d for d in _departures(bus) if d["lair_type"] == "spider_nest"]) == 1


def test_objective_removed_from_world_without_dying_is_replaced():
    system, buildings, _bus, castle, farm = _setup(lair_classes=(GoblinCamp,))
    released = _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 0.1,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raider = next(e for _s, e in released if getattr(e, "lair_raider", False))
    gone = raider._raid_objective
    buildings.remove(gone)  # e.g. demolished: leaves the roster with hp > 0
    _clock(LAIR_RAID_START_SECONDS + 0.2)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider._raid_objective is not gone
    assert raider._raid_objective in buildings
    assert raider.target is raider._raid_objective


def test_parties_held_while_castle_under_attack_without_debt(monkeypatch):
    # Knob behaviour (default OFF since the crank verdict) stays correct when enabled.
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_HOLD_WHILE_CASTLE_UNDER_ATTACK", True)
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY["normal"]
    system, buildings, bus, castle, _farm = _setup(lair_classes=(GoblinCamp,))
    castle.is_under_attack = True            # castle being hit (3 s recent-damage window)
    _drive(system, buildings, LAIR_RAID_START_SECONDS, LAIR_RAID_START_SECONDS + 2.5 * interval)
    assert _departures(bus) == []
    assert system.pending_raiders() == 0
    assert system._raid_pulses_held_siege >= 2
    castle.is_under_attack = False           # siege lifted: resumes ON schedule, no burst
    t = LAIR_RAID_START_SECONDS + 2.5 * interval
    _drive(system, buildings, t, LAIR_RAID_START_SECONDS + 3 * interval - 0.5)
    assert _departures(bus) == []
    _drive(system, buildings, LAIR_RAID_START_SECONDS + 3 * interval - 0.5,
           LAIR_RAID_START_SECONDS + 3 * interval + 0.5)
    assert len(_departures(bus)) == 1


def test_top_up_smaller_than_half_a_party_is_held_not_dribbled():
    system, buildings, bus, _c, _f = _setup(lair_classes=(GoblinCamp,))
    cap = raid_alive_cap(system.difficulty)
    full = raid_party_size(3, system.difficulty)
    min_party = max(1, math.floor(full * config.LAIR_RAID_MIN_PARTY_FRACTION + 0.5))
    t = LAIR_RAID_START_SECONDS + LAIR_RAID_RAMP_SECONDS
    # Pretend the field already holds cap - (min_party - 1) live raiders.
    fillers = [Goblin(0.0, 0.0) for _ in range(cap - (min_party - 1))]
    for f in fillers:
        f._raid_born_sec = t
        f._raid_objective = _c
        f._raid_hp_seen = f.hp
        f.lair_raider = True
    system._raiders = list(fillers)
    _drive(system, buildings, t, t + 1.0, dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    assert _departures(bus) == []                 # room < half a party: held
    assert system._raid_pulses_held_cap >= 1
    fillers[0].hp = 0                             # one more slot -> room == min_party
    interval = raid_interval_sec(system.difficulty)
    _drive(system, buildings, t + interval, t + interval + 1.0, dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    deps = _departures(bus)
    assert len(deps) == 1 and deps[0]["party_size"] == min_party


# ---------------------------------------------------------------------------
# Sustained volume (crank verdict): headless soak to 1800 s sim
# ---------------------------------------------------------------------------

def _volume_soak(level, end_sec=1800.0, dt=1.0 / 20.0, raider_life=45.0, ambient_life=60.0):
    """Drive the real LairSystem (5 lairs, ambient + raids) to ``end_sec`` under
    SimEngine's admission rule: one shared MAX_ALIVE_ENEMIES ceiling, the
    returned list sliced to the free slots (so the raider placed first always
    gets one). Attrition is deterministic: every admitted monster dies a fixed
    time after birth (heroes/towers stand-in). Returns (system, bus, samples)
    with samples = [(sec, live_raiders, live_total)] once per sim second."""
    system, buildings, bus, _castle, _farm = _setup(difficulty=level)
    alive: list[tuple[object, float]] = []
    samples = []
    sec = LAIR_RAID_START_SECONDS - 30.0
    next_sample = sec
    while sec < end_sec:
        _clock(sec)
        for enemy, death in alive:
            if death <= sec:
                enemy.hp = 0
        alive = [(e, d) for e, d in alive if d > sec]
        free = config.MAX_ALIVE_ENEMIES - len(alive)
        if free > 0:
            got = system.spawn_enemies(dt, buildings)
            for enemy in got[:free]:
                life = raider_life if getattr(enemy, "lair_raider", False) else ambient_life
                alive.append((enemy, sec + life))
            for enemy in got[free:]:
                enemy.hp = 0   # constructed-then-dropped by the slice (ambient only)
        if sec >= next_sample:
            raiders = sum(1 for e, _d in alive if getattr(e, "lair_raider", False))
            samples.append((sec, raiders, len(alive)))
            next_sample += 1.0
        sec += dt
    return system, bus, samples


@pytest.mark.parametrize("level", [DifficultyLevel.EASY, DifficultyLevel.NORMAL, DifficultyLevel.HARD])
def test_sustained_raider_plateau_and_pulse_cadence_to_1800s(level):
    system, bus, samples = _volume_soak(level)
    diff = system.difficulty
    cap = raid_alive_cap(diff)
    effective = min(cap, config.MAX_ALIVE_ENEMIES)
    start = LAIR_RAID_START_SECONDS

    # Plateau: reached within ~2 sim-min of the stream start, then sustained to 1800 s.
    reached = next((sec for sec, r, _t in samples if r >= 0.8 * effective), None)
    assert reached is not None and reached - start <= 150.0, (level, reached)
    plateau = [r for sec, r, _t in samples if sec >= start + 150.0]
    assert statistics.median(plateau) >= 0.8 * effective, (level, statistics.median(plateau), effective)
    assert max(plateau) <= cap
    assert all(t <= config.MAX_ALIVE_ENEMIES for _s, _r, t in samples)  # ceiling never raised

    # Cadence: each lair pulses on its own phase grid (start + slot*interval/5 +
    # k*interval). A party never leaves early, and never more than once per grid
    # window (no burst debt) — distinct, legible waves. It may leave LATE only
    # while the shared ceiling is saturated (SimEngine skips the lair call then).
    interval = raid_interval_sec(diff)
    slots = {system._raid_key(l): int(l.opening_stagger_index) for l in system.lairs}
    deps = _departures(bus)
    assert len(deps) >= 5 * 3
    windows: dict[str, list[int]] = {}
    on_grid = 0
    for dep in deps:
        t = dep["time_ms"] / 1000.0
        key = next(k for k in slots if k.startswith(dep["lair_type"] + ":"))
        phase = start + slots[key] * interval / 5.0
        k = math.floor((t - phase) / interval + 1e-9)
        assert k >= 0 and t >= phase + k * interval - 1e-6, (dep["lair_type"], t)  # never early
        windows.setdefault(key, []).append(k)
        if t - (phase + k * interval) <= 0.06:
            on_grid += 1
        # Post-ramp parties are at least half a full party (wave feel at the plateau).
        if t >= start + LAIR_RAID_RAMP_SECONDS:
            full = raid_party_size(len(LAIR_RAID_ROSTERS[dep["lair_type"]]), diff)
            assert dep["party_size"] >= max(1, math.floor(full * config.LAIR_RAID_MIN_PARTY_FRACTION + 0.5))
    for key, ks in windows.items():
        assert ks == sorted(set(ks)), (key, ks)  # one pulse per lair per interval, max
    # Every lair keeps pulsing for the whole soak (no starvation of any lair).
    assert len(windows) == 5
    # The opening pulses (before the field saturates) land exactly on the grid.
    assert on_grid >= 5
