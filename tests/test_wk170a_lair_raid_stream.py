"""WK170a — Lair War Parties: living lairs stream raiders at the player's base.

Contract under test (game/systems/lairs.py WK170a block; knobs config.LAIR_RAID_*):
  * Inert before the tier's raid start (early storm: NORMAL 1:30 / HARD 1:15 /
    EASY 15:00 since WK174 — wk172a: 3:00 / 2:30 — all far past the WK67
    300-tick digest window); the sacred opening constants are untouched and a
    lair never raids before its own war front opens (WK174: raid start + slot *
    front stagger, decoupled from the wk167 ambient wake-up; see also
    tests/test_wk174_earlier_war_parties.py).
  * Cadence: each awake live lair musters one party per tier interval,
    phase-offset by its placement slot; same seed/setup -> byte-identical
    schedule (no RNG).
  * Composition is lair-typed (config rosters), difficulty-scaled, and slopes
    from the tier's start fraction to the full party at full storm (EASY /
    revert switch: 50% -> 100% over LAIR_RAID_RAMP_SECONDS).
  * Raid intent: every raider's target is the player building nearest its lair
    (never a hero/lair); struck raiders fight back, leash back to the march.
  * Destroying a lair stops its stream (un-departed members dropped).
  * Caps: live + pending raiders <= the (sloped) tier cap; <= 1 raider released
    per call and it is FIRST in the returned list (SimEngine keeps
    result[:free_slots]).
  * Raiders run on their own budget: the ambient (defender-share) spawn
    sequence — including the wk167 opening alive-cap window — is identical with
    or without the stream.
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
    raid_full_storm_sec,
    raid_interval_sec,
    raid_front_open_sec,
    raid_party_size,
    raid_start_sec,
    raid_storm_progress,
)

WK67_DIGEST_TICKS = 300

# The fixtures run the NORMAL tier: its first muster (early storm) and the
# moment its slope reaches the full wk170g storm.
RAID_START = raid_start_sec(DifficultyLevel.NORMAL)
FULL_STORM = raid_full_storm_sec(DifficultyLevel.NORMAL)
_TIERS = (DifficultyLevel.EASY, DifficultyLevel.NORMAL, DifficultyLevel.HARD)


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
    # WK173 (owner ruling 2026-12-15): the global ceiling is 120 (was 80, where
    # HARD's 90 was unreachable). Every tier's raider plateau now sits at/below
    # it; SimEngine still admits every lair spawn under MAX_ALIVE_ENEMIES.
    assert config.MAX_ALIVE_ENEMIES == 120
    for tier in ("easy", "normal", "hard"):
        assert cap[tier] <= config.MAX_ALIVE_ENEMIES, tier
    for lair_type in ("goblin_camp", "wolf_den", "skeleton_crypt", "spider_nest", "bandit_camp"):
        assert LAIR_RAID_ROSTERS[lair_type], lair_type


def test_early_storm_knobs_declared_and_difficulty_ordered():
    assert config.LAIR_RAID_EARLY_STORM_ENABLED is True
    start = config.LAIR_RAID_START_SECONDS_BY_DIFFICULTY
    full = config.LAIR_RAID_FULL_STORM_SECONDS_BY_DIFFICULTY
    party = config.LAIR_RAID_SLOPE_PARTY_FRACTION_BY_DIFFICULTY
    capf = config.LAIR_RAID_SLOPE_CAP_FRACTION_BY_DIFFICULTY
    for tier in ("easy", "normal", "hard"):
        assert full[tier] >= start[tier]
        assert 0.0 < party[tier] <= 1.0 and 0.0 < capf[tier] <= 1.0
    # HARD marches first and starts its slope meaner; EASY keeps the late storm.
    # WK174: "meaner" is compared in absolute monsters, not fractions — the tiers
    # have different caps (70 / 90) and party scales (5 / 7), and the WK174 NORMAL
    # refit (earlier start, busier opening) put NORMAL's start fractions above
    # HARD's while HARD's first-muster budget and parties stay >= NORMAL's (and
    # HARD's budget stays strictly above NORMAL's at every second:
    # test_difficulty_ordering_holds_at_every_minute_mark / the WK174 module).
    assert start["hard"] <= start["normal"] < start["easy"]
    normal, hard = DifficultyLevel.NORMAL, DifficultyLevel.HARD
    assert raid_alive_cap(hard, raid_start_sec(hard)) > raid_alive_cap(normal, raid_start_sec(normal))
    for n in (2, 3, 4):
        assert raid_party_size(n, hard, raid_start_sec(hard)) >= raid_party_size(n, normal, raid_start_sec(normal)), n
    # EASY is exactly the wk170g late shape (900 s, 50% -> 100% over 60 s, flat cap).
    assert start["easy"] == LAIR_RAID_START_SECONDS == LAIR_OPENING_RAMP_END_SECONDS
    assert full["easy"] == LAIR_RAID_START_SECONDS + LAIR_RAID_RAMP_SECONDS
    assert party["easy"] == 0.5 and capf["easy"] == 1.0
    # NORMAL/HARD reach the full storm by the old 15:00 cliff (slope, not cliff).
    assert full["normal"] <= LAIR_OPENING_RAMP_END_SECONDS
    assert full["hard"] <= LAIR_OPENING_RAMP_END_SECONDS


def test_sacred_opening_constants_untouched():
    assert LAIR_OPENING_DORMANT_SECONDS == 120.0
    assert LAIR_OPENING_RAMP_END_SECONDS == 900.0
    assert LAIR_OPENING_INITIAL_RATE == 0.35
    assert LAIR_OPENING_STAGGER_SECONDS == 35.0
    assert LAIR_OPENING_ALIVE_CAP == 20
    assert config.MAX_ALIVE_ENEMIES == 120  # wk173 owner ruling (was 80)
    # WK174: war fronts open on their OWN schedule (raid_front_open_sec), so the
    # NORMAL/HARD stream now starts BEFORE any lair's ambient wake-up (it used
    # to wait for it); the ambient envelope constants above stay sacred.
    assert raid_start_sec(DifficultyLevel.NORMAL) < LAIR_OPENING_DORMANT_SECONDS
    assert raid_start_sec(DifficultyLevel.HARD) < LAIR_OPENING_DORMANT_SECONDS
    # The wk170g late shape (revert switch / EASY) still starts at the window end.
    assert LAIR_RAID_START_SECONDS == LAIR_OPENING_RAMP_END_SECONDS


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
    # Slope: the tier's start fraction of the party at its first muster, the
    # full party at full storm (EASY: half -> full over its 60 s ramp).
    for d in (easy, normal, hard):
        tier = d.current.value
        full = raid_party_size(4, d)
        frac = config.LAIR_RAID_SLOPE_PARTY_FRACTION_BY_DIFFICULTY[tier]
        assert raid_party_size(4, d, raid_start_sec(d)) == max(1, math.floor(full * frac + 0.5))
        assert raid_party_size(4, d, raid_full_storm_sec(d)) == full
    assert raid_party_size(4, easy, 900.0) == max(1, math.floor(raid_party_size(4, easy) * 0.5 + 0.5))
    assert raid_party_size(4, easy, 960.0) == raid_party_size(4, easy)


# ---------------------------------------------------------------------------
# Digest inertness
# ---------------------------------------------------------------------------

def test_stream_inert_before_start_and_far_past_digest_window():
    # The WK67 digest scenario is 300 ticks (~5 s); the earliest tier start
    # (WK174: HARD 1:15) is ~15x past it.
    for tier in _TIERS:
        assert raid_start_sec(tier) * SIM_TICK_HZ > 10 * WK67_DIGEST_TICKS
    system, buildings, bus, _castle, _farm = _setup()
    for sec in (0.0, WK67_DIGEST_TICKS / SIM_TICK_HZ, RAID_START - 0.25):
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
    released = _drive(system, buildings, 0.0, RAID_START + 400.0)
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
    # WK174: the last war front to open (slot 4), on its own schedule.
    all_awake = raid_front_open_sec(4, DifficultyLevel.NORMAL)
    end = all_awake + 3 * interval + 1.0
    _drive(system, buildings, 0.0, end)
    by_lair: dict[str, list[float]] = {}
    for d in _departures(bus):
        by_lair.setdefault(d["lair_type"], []).append(d["time_ms"] / 1000.0)
    assert len(by_lair) == 5, by_lair
    slots = {system._raid_key(l).split(":")[0]: int(l.opening_stagger_index) for l in system.lairs}
    for lair_type, times in by_lair.items():
        slot = slots[lair_type]
        # A lair's war front opens on its phase grid at the first due pulse once
        # its own front-open time has passed (WK174: raid start + slot * front
        # stagger, decoupled from the wk167 ambient wake-up; pulses due before
        # it were skipped, not banked: no debt burst).
        phase = RAID_START + slot * interval / 5.0
        t0 = times[0]
        k = math.floor((t0 - phase) / interval + 1e-9)
        assert k >= 0 and 0.0 <= t0 - (phase + k * interval) <= 0.3, (lair_type, times)
        opens = raid_front_open_sec(slot, DifficultyLevel.NORMAL)
        assert opens - 1e-6 <= t0 < opens + interval + 0.3, (lair_type, times)
        for a, b in zip(times, times[1:]):
            assert b - a == pytest.approx(interval, abs=0.3)
    # Once every lair is awake the town sees one party every interval/5 from
    # alternating lairs — a rhythm, not a dump.
    late = sorted((t, lt) for lt, times in by_lair.items() for t in times if t >= all_awake + interval)
    assert len(late) >= 5
    for (a, la), (b, lb) in zip(late, late[1:]):
        assert b - a == pytest.approx(interval / 5, abs=0.3)
        assert la != lb


def test_party_members_depart_together_lair_typed():
    system, buildings, bus, _c, _f = _setup(lair_classes=(SpiderNest,))
    released = _drive(system, buildings, RAID_START, RAID_START + 2.0, dt=1.0 / SIM_TICK_HZ)
    raiders = [(sec, e) for sec, e in released if getattr(e, "lair_raider", False)]
    full = raid_party_size(4, system.difficulty, RAID_START)
    assert full == max(1, math.floor(raid_party_size(4, system.difficulty)
                                     * config.LAIR_RAID_SLOPE_PARTY_FRACTION_BY_DIFFICULTY["normal"] + 0.5))
    assert len(raiders) == full  # the first NORMAL spider party, on the slope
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
    released = _drive(system, buildings, RAID_START, RAID_START + 1.0,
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
    released = _drive(system, buildings, RAID_START, RAID_START + 0.1,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raider = next(e for _s, e in released if getattr(e, "lair_raider", False))
    objective = raider._raid_objective
    sec = RAID_START + 0.2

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
    released = _drive(system, buildings, RAID_START, RAID_START + 0.1,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raider = next(e for _s, e in released if getattr(e, "lair_raider", False))
    first = raider._raid_objective
    first.hp = 0  # destroyed by someone else while the raider is still far out
    _clock(RAID_START + 0.2)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert raider._raid_objective is not first
    assert raider._raid_objective.hp > 0
    assert raider.target is raider._raid_objective
    assert raider in system.live_raiders()

    # Now the raider is IN town when its objective falls -> free-roam (untracked).
    second = raider._raid_objective
    raider.x, raider.y = second.center_x + TILE_SIZE, second.center_y
    second.hp = 0
    _clock(RAID_START + 0.3)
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
    _clock(RAID_START)
    system.spawn_enemies(1.0 / SIM_TICK_HZ, buildings)
    assert system.pending_raiders() >= 1
    goblin_camp.hp = 0
    system.lairs.remove(goblin_camp)  # building_lifecycle cleanup contract
    released = _drive(system, buildings, RAID_START + 0.1,
                      RAID_START + 4 * interval)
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
    full_cap = raid_alive_cap(system.difficulty)
    seen_max = 0
    over_slope = []

    def check(sec, got):
        nonlocal seen_max
        raiders = [e for e in got if getattr(e, "lair_raider", False)]
        assert len(raiders) <= 1
        if raiders:
            assert got[0] is raiders[0]
        live = len(system.live_raiders()) + system.pending_raiders()
        # The sloped budget binds at every instant of the early storm.
        assert live <= raid_alive_cap(system.difficulty, sec), sec
        if sec < FULL_STORM - 30.0 and live > 0:
            over_slope.append(live / raid_alive_cap(system.difficulty, sec))
        seen_max = max(seen_max, len(system.live_raiders()))

    # Raiders never die here: the stream must ride the slope and saturate at the
    # full cap, never past it.
    _drive(system, buildings, RAID_START, FULL_STORM + 120.0,
           dt=0.1, kill_raiders=False, on_tick=check)
    # Fills to (nearly) the full cap: only a top-up smaller than half a party is held.
    assert 0.9 * full_cap <= seen_max <= full_cap
    assert max(over_slope) <= 1.0


def test_raiders_inside_opening_window_never_consume_the_opening_ambient_cap():
    # Early storm: the war parties march while the wk167 opening window is
    # still open; they run on their own sloped budget, so the opening's ambient
    # alive cap keeps measuring ambient (defender-share) lair spawns only.
    assert RAID_START < LAIR_OPENING_RAMP_END_SECONDS
    system, buildings, _bus, _c, _f = _setup()
    opening_cap = system._opening_cap()

    def check(sec, got):
        # wk167 contract: overshoot bounded by one ambient pack (<= 4).
        assert len(system._opening_spawned_alive) <= opening_cap + 4
        assert not any(getattr(e, "lair_raider", False) for e in system._opening_spawned_alive)

    _drive(system, buildings, 0.0, RAID_START + 250.0, dt=0.1, kill_raiders=False, on_tick=check)
    raiders = system.live_raiders()
    assert raiders
    assert not any(any(r is e for e in system._opening_spawned_alive) for r in raiders)
    # Raiders stack ON TOP of the ambient cap (their own budget), bounded by it.
    assert len(raiders) + system.pending_raiders() <= raid_alive_cap(system.difficulty, RAID_START + 250.0)


def test_a_lair_never_raids_before_its_own_war_front_opens():
    # WK174: was "before its own wk167 wake-up"; the war front now opens on its
    # own schedule (raid start + slot * front stagger), one lair at a time.
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY["normal"]
    normal = DifficultyLevel.NORMAL
    system, buildings, bus, _c, _f = _setup()
    _drive(system, buildings, 0.0, raid_front_open_sec(4, normal) + interval + 1.0)
    slots = {system._raid_key(l).split(":")[0]: int(l.opening_stagger_index) for l in system.lairs}
    seen = set()
    for dep in _departures(bus):
        t = dep["time_ms"] / 1000.0
        assert t >= RAID_START
        assert t >= raid_front_open_sec(slots[dep["lair_type"]], normal) - 1e-6, dep
        seen.add(dep["lair_type"])
    assert len(seen) == 5  # every front opens once its own time comes


def test_stream_disabled_flag(monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_STREAM_ENABLED", False)
    system, buildings, bus, _c, _f = _setup()
    released = _drive(system, buildings, RAID_START, RAID_START + 200.0)
    assert not any(getattr(e, "lair_raider", False) for _s, e in released)
    assert _departures(bus) == []


def test_ambient_defender_share_identical_with_and_without_stream(monkeypatch):
    # From t=0 through the whole wk167 opening window (ambient alive cap live)
    # and past the end of the early-storm slope.
    def ambient(enabled):
        monkeypatch.setattr(lairs_mod, "LAIR_RAID_STREAM_ENABLED", enabled)
        system, buildings, _bus, _c, _f = _setup(seed=171)
        released = _drive(system, buildings, 0.0, FULL_STORM + 120.0, dt=0.1)
        return [(sec, type(e).__name__, e.x, e.y) for sec, e in released
                if not getattr(e, "lair_raider", False)]

    with_stream = ambient(True)
    without = ambient(False)
    assert with_stream == without
    assert len(with_stream) > 0
    # Covers the opening: WK174 war fronts open (1:30) before the first ambient
    # wake-up (2:00), and the comparison runs from t=0 through the window end.
    assert RAID_START < LAIR_OPENING_DORMANT_SECONDS <= min(sec for sec, *_rest in with_stream)
    assert min(sec for sec, *_rest in with_stream) < LAIR_OPENING_RAMP_END_SECONDS


def test_lair_risen_after_stream_start_gets_one_interval_of_grace():
    interval = LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY["normal"]
    system, buildings, bus, _c, _f = _setup(lair_classes=(GoblinCamp,))
    _drive(system, buildings, RAID_START, RAID_START + 5.0)
    risen = SpiderNest(MAP_WIDTH // 2 - 60, MAP_HEIGHT // 2)
    risen.opening_stagger_index = 0          # wk160 regrowth contract
    risen.regrown_at_sec = RAID_START + 5.0
    system.lairs.append(risen)
    buildings.append(risen)
    t0 = RAID_START + 5.0
    _drive(system, buildings, t0, t0 + interval - 1.0)
    assert not [d for d in _departures(bus) if d["lair_type"] == "spider_nest"]
    _drive(system, buildings, t0 + interval - 1.0, t0 + interval + 1.0)
    assert len([d for d in _departures(bus) if d["lair_type"] == "spider_nest"]) == 1


def test_objective_removed_from_world_without_dying_is_replaced():
    system, buildings, _bus, castle, farm = _setup(lair_classes=(GoblinCamp,))
    released = _drive(system, buildings, RAID_START, RAID_START + 0.1,
                      dt=1.0 / SIM_TICK_HZ, kill_raiders=False)
    raider = next(e for _s, e in released if getattr(e, "lair_raider", False))
    gone = raider._raid_objective
    buildings.remove(gone)  # e.g. demolished: leaves the roster with hp > 0
    _clock(RAID_START + 0.2)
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
    _drive(system, buildings, RAID_START, RAID_START + 2.5 * interval)
    assert _departures(bus) == []
    assert system.pending_raiders() == 0
    assert system._raid_pulses_held_siege >= 2
    castle.is_under_attack = False           # siege lifted: resumes ON schedule, no burst
    t = RAID_START + 2.5 * interval
    _drive(system, buildings, t, RAID_START + 3 * interval - 0.5)
    assert _departures(bus) == []
    _drive(system, buildings, RAID_START + 3 * interval - 0.5,
           RAID_START + 3 * interval + 0.5)
    assert len(_departures(bus)) == 1


def test_top_up_smaller_than_half_a_party_is_held_not_dribbled():
    system, buildings, bus, _c, _f = _setup(lair_classes=(GoblinCamp,))
    cap = raid_alive_cap(system.difficulty)
    full = raid_party_size(3, system.difficulty)
    min_party = max(1, math.floor(full * config.LAIR_RAID_MIN_PARTY_FRACTION + 0.5))
    t = FULL_STORM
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

def _volume_soak(level, end_sec=1800.0, dt=1.0 / 20.0, raider_life=45.0, ambient_life=60.0,
                 start_sec=0.0):
    """Drive the real LairSystem (5 lairs, ambient + raids) from ``start_sec`` to
    ``end_sec`` under SimEngine's admission rule: one shared MAX_ALIVE_ENEMIES
    ceiling, the returned list sliced to the free slots (so the raider placed
    first always gets one). Attrition is deterministic: every admitted monster
    dies a fixed time after birth (heroes/towers stand-in). Returns (system,
    bus, samples) with samples = [(sec, live_raiders, live_total)] once per sim
    second. From t=0 the whole early-storm slope is inside the soak."""
    system, buildings, bus, _castle, _farm = _setup(difficulty=level)
    alive: list[tuple[object, float]] = []
    samples = []
    sec = start_sec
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


_SOAKS: dict = {}


def _soak(level):
    """One deterministic 0 -> 1800 s soak per tier, shared by the tests below."""
    if level not in _SOAKS:
        _SOAKS[level] = _volume_soak(level)
    return _SOAKS[level]


def _window_mean(samples, end_sec, col=1, width=30):
    vals = [row[col] for row in samples if end_sec - width < row[0] <= end_sec]
    return sum(vals) / max(1, len(vals))


@pytest.mark.parametrize("level", [DifficultyLevel.EASY, DifficultyLevel.NORMAL, DifficultyLevel.HARD])
def test_sustained_raider_plateau_and_pulse_cadence_to_1800s(level):
    system, bus, samples = _soak(level)
    diff = system.difficulty
    cap = raid_alive_cap(diff)
    effective = min(cap, config.MAX_ALIVE_ENEMIES)
    start = raid_start_sec(diff)
    full_at = raid_full_storm_sec(diff)

    # Nothing marches before the tier's start.
    assert all(r == 0 for sec, r, _t in samples if sec < start)
    # Plateau (the wk170g targets): reached by ~2.5 sim-min after the slope
    # tops out, then sustained to 1800 s.
    reached = next((sec for sec, r, _t in samples if r >= 0.8 * effective), None)
    assert reached is not None and reached - full_at <= 150.0, (level, reached)
    plateau = [r for sec, r, _t in samples if sec >= full_at + 150.0]
    assert statistics.median(plateau) >= 0.8 * effective, (level, statistics.median(plateau), effective)
    assert max(plateau) <= cap
    assert all(t <= config.MAX_ALIVE_ENEMIES for _s, _r, t in samples)  # shared ceiling always binds

    # Cadence: each lair pulses on its own phase grid (start + slot*interval/5 +
    # k*interval) across the WHOLE slope. A party never leaves early, and never
    # more than once per grid window (no burst debt) — distinct, legible waves.
    # It may leave LATE only while the shared ceiling is saturated (SimEngine
    # skips the lair call then).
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
        # Every party — on the slope and at the plateau — is at least half of
        # the party due at that moment (wave feel, never a 1-2 monster dribble).
        due = raid_party_size(len(LAIR_RAID_ROSTERS[dep["lair_type"]]), diff, t)
        assert dep["party_size"] >= max(1, math.floor(due * config.LAIR_RAID_MIN_PARTY_FRACTION + 0.5)), dep
        assert dep["party_size"] <= due
    for key, ks in windows.items():
        assert ks == sorted(set(ks)), (key, ks)  # one pulse per lair per interval, max
    # Every lair keeps pulsing for the whole soak (no starvation of any lair).
    assert len(windows) == 5
    # The opening pulses (before the field saturates) land exactly on the grid.
    assert on_grid >= 5


# ---------------------------------------------------------------------------
# Early storm: the 15:00 cliff is now a slope (Jaimie live verdict 2026-12-10)
# ---------------------------------------------------------------------------

def _expected_budget(tier: str, sec: float) -> int:
    """The configured ramp, recomputed from config (independent of lairs.py)."""
    start = config.LAIR_RAID_START_SECONDS_BY_DIFFICULTY[tier]
    full_at = config.LAIR_RAID_FULL_STORM_SECONDS_BY_DIFFICULTY[tier]
    if sec < start:
        return 0
    progress = 1.0 if full_at <= start else min(1.0, max(0.0, (sec - start) / (full_at - start)))
    level = progress ** config.LAIR_RAID_SLOPE_EXPONENT_BY_DIFFICULTY[tier]
    f0 = config.LAIR_RAID_SLOPE_CAP_FRACTION_BY_DIFFICULTY[tier]
    cap = LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY[tier]
    return max(1, math.floor(cap * (f0 + (1.0 - f0) * level) + 0.5))


def _budget(level, sec: float) -> int:
    """Raid budget in force at ``sec`` (0 while the tier's stream is inert)."""
    return raid_alive_cap(level, sec) if sec >= raid_start_sec(level) else 0


@pytest.mark.parametrize("sec", [90.0, 180.0, 300.0, 600.0, 900.0])
def test_raider_pressure_matches_the_configured_ramp(sec):
    normal = DifficultyLevel.NORMAL
    # The budget function is the configured linear ramp ...
    assert _budget(normal, sec) == _expected_budget("normal", sec)
    assert raid_storm_progress(normal, sec) == pytest.approx(
        (sec - RAID_START) / (FULL_STORM - RAID_START))
    # ... and the soaked field rides it: never above it, and (once the five
    # fronts are open) carrying most of it.
    _system, _bus, samples = _soak(normal)
    live = [r for s, r, _t in samples if sec - 30.0 < s <= sec + 1.0]
    budget_hi = _budget(normal, min(sec + 1.0, 1800.0))
    assert max(live) <= budget_hi
    if sec >= RAID_START + 120.0:
        assert _window_mean(samples, sec) >= 0.5 * _budget(normal, sec), (sec, _window_mean(samples, sec))
    # Shipped NORMAL slope (pinned). WK174 (start 1:30): 17 @ 1:30 -> 17 @ 3:00 ->
    # 19 @ 5:00 -> 34 @ 10:00 -> 70 @ 15:00 (wk172a: 0 until 13 @ 3:00 -> 16 @ 5:00
    # -> 37 @ 10:00 -> 70 @ 15:00).
    assert {90.0: 17, 180.0: 17, 300.0: 19, 600.0: 34, 900.0: 70}[sec] == _budget(normal, sec)


def test_ramp_is_monotonic_and_reaches_the_full_storm():
    for level in _TIERS:
        start, full_at = raid_start_sec(level), raid_full_storm_sec(level)
        caps = [_budget(level, float(s)) for s in range(0, 1801, 5)]
        assert caps == sorted(caps), level
        assert _budget(level, full_at) == raid_alive_cap(level)
        sizes = [raid_party_size(3, level, float(s)) for s in range(int(start), 1801, 5)]
        assert sizes == sorted(sizes), level
        assert raid_party_size(3, level, full_at) == raid_party_size(3, level)


def test_difficulty_ordering_holds_at_every_minute_mark():
    easy, normal, hard = _TIERS
    for minute in range(0, 31):
        sec = minute * 60.0
        b = [_budget(level, sec) for level in _TIERS]
        assert b[0] <= b[1] <= b[2], (minute, b)
        if sec >= RAID_START:
            assert b[1] < b[2], (minute, b)           # HARD strictly meaner once NORMAL marches
        if RAID_START <= sec < raid_start_sec(easy):
            assert b[0] < b[1], (minute, b)           # EASY strictly gentler before its 15:00 storm
        if sec >= raid_start_sec(easy):
            assert b[0] < b[1], (minute, b)
        for n in (2, 3, 4):
            sizes = [raid_party_size(n, lvl, sec) if sec >= raid_start_sec(lvl) else 0 for lvl in _TIERS]
            assert sizes[0] <= sizes[1] <= sizes[2], (minute, n, sizes)
    # And the soaked fields keep the order at every minute mark (30-s means).
    # (Half-a-monster tolerance: pulse phase noise between two 30-s windows.)
    # WK173 (ceiling 80 -> 120): in this attrition-only stub NORMAL and HARD both
    # fill the SHARED MAX_ALIVE_ENEMIES ceiling with ambient + raiders, so their
    # all-monster totals (col 2) tie at the ceiling to within ~1 monster of
    # pulse/hold noise (at 80 both sat pinned at ~79-80). A col-2 mean at/above
    # 95% of the ceiling therefore counts as saturated (clamped); below it the
    # order must hold. Live raiders (col 1) are never clamped.
    saturated = 0.95 * config.MAX_ALIVE_ENEMIES
    soaks = [_soak(level)[2] for level in _TIERS]
    for minute in range(1, 30):
        for col in (1, 2):   # live raiders, all live lair-sourced monsters
            m = [_window_mean(s, minute * 60.0, col=col) for s in soaks]
            if col == 2:
                m = [min(v, saturated) for v in m]
            assert m[0] <= m[1] + 0.5 and m[1] <= m[2] + 0.5, (minute, col, m)


def test_easy_keeps_the_late_storm():
    easy = DifficultyLevel.EASY
    system, buildings, bus, _c, _f = _setup(difficulty=easy)
    _drive(system, buildings, 0.0, raid_start_sec(easy) - 0.25, dt=0.5)
    assert _departures(bus) == []
    assert raid_start_sec(easy) == LAIR_RAID_START_SECONDS


def test_revert_switch_restores_the_wk170g_late_shape(monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_RAID_EARLY_STORM_ENABLED", False)
    for level in _TIERS:
        assert raid_start_sec(level) == LAIR_RAID_START_SECONDS
        assert raid_full_storm_sec(level) == LAIR_RAID_START_SECONDS + LAIR_RAID_RAMP_SECONDS
        assert raid_alive_cap(level, LAIR_RAID_START_SECONDS) == raid_alive_cap(level)
        full = raid_party_size(4, level)
        assert raid_party_size(4, level, LAIR_RAID_START_SECONDS) == max(1, math.floor(full * 0.5 + 0.5))
    system, buildings, bus, _c, _f = _setup()
    _drive(system, buildings, 0.0, LAIR_RAID_START_SECONDS - 0.25, dt=0.5)
    assert _departures(bus) == []
