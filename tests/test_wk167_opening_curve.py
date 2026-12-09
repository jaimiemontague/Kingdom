"""WK167: NORMAL opening-curve retune — structural guards for the new levers.

Evidence basis (wk164 Playtest Lab, .cursor/plans/evidence/wk164_playtest/ +
wk167 probes under .cursor/plans/evidence/wk167_opening/): with the W0-B
shared envelope all five lairs synchronized onset at t=75s and dumped 34-36
alive enemies by minute 2 (5/10 NORMAL seeds lost the castle before minute 5).
WK167 adds two levers in game/systems/lairs.py:

  * LAIR_OPENING_STAGGER_SECONDS — lair i runs the dormancy+ramp envelope
    shifted i*stagger seconds later (slot stamped at placement, stable under
    lair removal);
  * LAIR_OPENING_ALIVE_CAP — while the (unstaggered) ramp window is open,
    lairs collectively hold once their simultaneously-alive spawn count
    reaches the cap (difficulty-scaled so HARD keeps a higher ceiling).

Both levers disabled (0) must reproduce the W0-B envelope exactly — asserted
below so the wk152 suite and this one can never drift apart silently.
"""

from types import SimpleNamespace

import pytest

import game.systems.lairs as lairs_mod
from game.systems.lairs import LairSystem


def recording_lair(slot=None, spawn=None):
    steps = []
    lair = SimpleNamespace(
        hp=100,
        update=lambda dt, world, buildings: steps.append(dt) or (spawn() if spawn else []),
    )
    if slot is not None:
        lair.opening_stagger_index = slot
    return lair, steps


class FakeEnemy:
    def __init__(self):
        self.is_alive = True


@pytest.fixture
def clock(monkeypatch):
    box = [0]
    monkeypatch.setattr("game.systems.lairs.sim_now_ms", lambda: box[0])
    return box


@pytest.fixture
def envelope(monkeypatch):
    """Pin a known envelope so assertions are value-independent of config."""
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_DORMANT_SECONDS", 100.0)
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_RAMP_END_SECONDS", 500.0)
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_INITIAL_RATE", 0.4)
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_STAGGER_SECONDS", 0.0)
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_ALIVE_CAP", 0)


# ---------------------------------------------------------------------------
# Stagger lever
# ---------------------------------------------------------------------------

def test_stagger_shifts_each_lairs_onset(clock, envelope, monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_STAGGER_SECONDS", 30.0)
    system = LairSystem(world=None)
    lair0, steps0 = recording_lair(slot=0)
    lair1, steps1 = recording_lair(slot=1)
    system.lairs = [lair0, lair1]

    clock[0] = 100_000          # lair0 active, lair1 (offset 30 s) still dormant
    system.spawn_enemies(0.1, [])
    assert steps0 == [pytest.approx(0.1 * 0.4)]
    assert steps1 == []

    clock[0] = 129_999          # one tick before lair1's onset
    system.spawn_enemies(0.1, [])
    assert len(steps1) == 0

    clock[0] = 130_000          # lair1 activates at its own initial rate
    system.spawn_enemies(0.1, [])
    assert steps1 == [pytest.approx(0.1 * 0.4)]
    # lair0 is 30 s into its ramp while lair1 starts at the bottom.
    assert steps0[-1] == pytest.approx(0.1 * (0.4 + 0.6 * (30.0 / 400.0)))
    assert steps0[-1] > steps1[-1]


def test_stagger_slot_survives_lair_removal(clock, envelope, monkeypatch):
    """Cleared lairs are removed from self.lairs (sim_engine castle-loss path);
    the survivor must keep its own placement slot, not inherit slot 0."""
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_STAGGER_SECONDS", 60.0)
    system = LairSystem(world=None)
    lair0, _ = recording_lair(slot=0)
    lair1, steps1 = recording_lair(slot=1)
    system.lairs = [lair0, lair1]
    system.lairs.remove(lair0)   # cleared lair removed mid-session

    clock[0] = 120_000           # slot 1 onset is 100+60=160 s; must stay dormant
    system.spawn_enemies(0.1, [])
    assert steps1 == []
    clock[0] = 160_000
    system.spawn_enemies(0.1, [])
    assert steps1 == [pytest.approx(0.1 * 0.4)]


def test_dormant_lair_accumulates_no_timer_debt_under_stagger(clock, envelope, monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_STAGGER_SECONDS", 45.0)
    system = LairSystem(world=None)
    lair1, steps1 = recording_lair(slot=1)
    system.lairs = [lair1]
    for t in (100_000, 125_000, 144_999):   # window where slot 1 is dormant
        clock[0] = t
        system.spawn_enemies(60.0, [])      # huge dt must not bank debt
    assert steps1 == []
    clock[0] = 145_000
    system.spawn_enemies(0.02, [])
    assert steps1 == [pytest.approx(0.02 * 0.4)]


def test_ramp_is_monotonic_per_lair(clock, envelope, monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_STAGGER_SECONDS", 20.0)
    system = LairSystem(world=None)
    lair, steps = recording_lair(slot=2)
    system.lairs = [lair]
    for t_ms in (140_000, 200_000, 350_000, 540_000, 700_000):
        clock[0] = t_ms
        system.spawn_enemies(0.1, [])
    assert steps == sorted(steps)
    assert steps[-1] == pytest.approx(0.1)   # full rate after ramp end + offset


# ---------------------------------------------------------------------------
# W0-B parity when both levers are neutral
# ---------------------------------------------------------------------------

def test_neutral_levers_reproduce_w0b_envelope(clock, envelope):
    system = LairSystem(world=None)
    lair, steps = recording_lair()           # no slot attr -> enumerate fallback
    system.lairs = [lair]
    expected = []
    for t_ms, rate in ((100_000, 0.4), (300_000, 0.7), (500_000, 1.0), (900_000, 1.0)):
        clock[0] = t_ms
        system.spawn_enemies(0.1, [])
        expected.append(pytest.approx(0.1 * rate))
    assert steps == expected


def test_difficulty_still_composes_with_the_envelope(clock, envelope):
    difficulty = SimpleNamespace(get_multiplier=lambda key: 2.0)
    system = LairSystem(world=None, difficulty=difficulty)
    lair, steps = recording_lair(slot=0)
    system.lairs = [lair]
    clock[0] = 100_000
    system.spawn_enemies(0.1, [])
    assert steps == [pytest.approx(0.1 * 0.4 / 2.0)]


# ---------------------------------------------------------------------------
# Opening alive-cap lever
# ---------------------------------------------------------------------------

def _cap_system(monkeypatch, cap, difficulty=None):
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_ALIVE_CAP", cap)
    return LairSystem(world=None, difficulty=difficulty)


def test_cap_holds_lairs_and_releases_without_burst(clock, envelope, monkeypatch):
    system = _cap_system(monkeypatch, cap=2)
    pool = []

    def make_enemy():
        e = FakeEnemy()
        pool.append(e)
        return [e]

    lair, steps = recording_lair(slot=0, spawn=make_enemy)
    system.lairs = [lair]

    clock[0] = 150_000
    assert len(system.spawn_enemies(0.1, [])) == 1
    assert len(system.spawn_enemies(0.1, [])) == 1
    # Cap reached: the lair is held — update() not called, so no timer debt.
    held_steps = len(steps)
    assert system.spawn_enemies(0.1, []) == []
    assert system.spawn_enemies(60.0, []) == []
    assert len(steps) == held_steps
    # Kill one tracked enemy -> exactly one slot frees, no burst.
    pool[0].is_alive = False
    assert len(system.spawn_enemies(0.1, [])) == 1
    assert system.spawn_enemies(0.1, []) == []


def test_cap_counts_only_simultaneous_alive_not_cumulative(clock, envelope, monkeypatch):
    system = _cap_system(monkeypatch, cap=1)
    lair, _ = recording_lair(slot=0, spawn=lambda: [FakeEnemy()])
    system.lairs = [lair]
    clock[0] = 150_000
    total = 0
    for _ in range(5):
        out = system.spawn_enemies(0.1, [])
        total += len(out)
        for e in out:
            e.is_alive = False            # each pack dies before the next tick
    assert total == 5                      # cumulative spawns unlimited


def test_cap_window_closes_at_ramp_end(clock, envelope, monkeypatch):
    system = _cap_system(monkeypatch, cap=1)
    lair, _ = recording_lair(slot=0, spawn=lambda: [FakeEnemy()])
    system.lairs = [lair]
    clock[0] = 150_000
    assert len(system.spawn_enemies(0.1, [])) == 1
    assert system.spawn_enemies(0.1, []) == []      # capped inside the window
    clock[0] = 500_000                               # ramp end: window closes
    assert len(system.spawn_enemies(0.1, [])) == 1   # cap no longer applies
    assert system._opening_spawned_alive == []       # tracking released


def test_cap_scales_with_difficulty_so_hard_stays_harder(envelope, monkeypatch):
    monkeypatch.setattr(lairs_mod, "LAIR_OPENING_ALIVE_CAP", 20)
    normal = LairSystem(world=None, difficulty=SimpleNamespace(get_multiplier=lambda k: 1.0))
    hard = LairSystem(world=None, difficulty=SimpleNamespace(get_multiplier=lambda k: 1.5))
    easy = LairSystem(world=None, difficulty=SimpleNamespace(get_multiplier=lambda k: 0.6))
    assert normal._opening_cap() == 20
    assert hard._opening_cap() == 30
    assert easy._opening_cap() == 12
    assert easy._opening_cap() < normal._opening_cap() < hard._opening_cap()


def test_cap_disabled_is_truly_inert(clock, envelope, monkeypatch):
    system = _cap_system(monkeypatch, cap=0)
    lair, _ = recording_lair(slot=0, spawn=lambda: [FakeEnemy()])
    system.lairs = [lair]
    clock[0] = 150_000
    for _ in range(10):
        assert len(system.spawn_enemies(0.1, [])) == 1
    assert system._opening_spawned_alive == []


# ---------------------------------------------------------------------------
# Shipped wk167 values (config.py) — the measured NORMAL opening floor
# ---------------------------------------------------------------------------

def test_shipped_wk167_opening_values():
    """Pin the wk167 retune (acceptance matrices under
    .cursor/plans/evidence/wk167_opening/: BEFORE defensive median castle
    loss at sim-minute ~3.3, AFTER ~13+ with 3/10 full 20-min survivals;
    remaining sub-15-min deaths are warband- (wk137, sacred) and
    wave-table- (wk160 lane) sourced, not lair-sourced)."""
    import config
    assert config.LAIR_OPENING_DORMANT_SECONDS == 120.0
    assert config.LAIR_OPENING_RAMP_END_SECONDS == 900.0
    assert config.LAIR_OPENING_INITIAL_RATE == 0.35
    assert config.LAIR_OPENING_STAGGER_SECONDS == 35.0
    assert config.LAIR_OPENING_ALIVE_CAP == 20


def test_dormancy_stays_at_or_above_the_digest_boundary():
    """The wk65 600-tick pin and the wk67 300-tick digest are only guaranteed
    byte-identical while NO lair can act inside the first 10.2 s. Dormancy
    >= 75 s (the W0-B floor) keeps that window untouched with huge margin —
    never lower it below 75 without re-baselining those suites."""
    import config
    assert config.LAIR_OPENING_DORMANT_SECONDS >= 75.0
    assert config.LAIR_OPENING_RAMP_END_SECONDS > config.LAIR_OPENING_DORMANT_SECONDS
    assert 0.0 < config.LAIR_OPENING_INITIAL_RATE <= 1.0
    assert config.LAIR_OPENING_STAGGER_SECONDS >= 0.0
    assert config.LAIR_OPENING_ALIVE_CAP >= 0
