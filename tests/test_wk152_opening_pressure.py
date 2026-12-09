"""Session-relative lair opening envelope, pulled forward from W8.

WK167 KNOWING RE-PIN (authorized path — see the wk167 round prompt):
The W0-B envelope numbers originally pinned here (dormant 75 s, ramp end
360 s, initial rate 0.5) were retuned from wk164 Playtest Lab evidence
(.cursor/plans/evidence/wk164_playtest/ + wk167_opening/): all five lairs
synchronized onset at t=75 s and poured 73-110 enemies/min into minutes 2-6,
losing the castle before sim-minute 5 on 5/10 NORMAL seeds. Shipped wk167
values: dormant 120 s, ramp end 900 s, initial rate 0.35 (plus the new
stagger/cap levers covered by tests/test_wk167_opening_curve.py).

The STRUCTURAL assertions are unchanged from wk152: dormancy banks no timer
debt, the ramp is monotonic between pinned boundaries, difficulty composes
multiplicatively (HARD stays harder), and session-origin handling is intact.
Only the literal envelope numbers moved.
"""

from types import SimpleNamespace

import pytest

from game.systems.lairs import LairSystem
from game.entities.lair import GoblinCamp


def recording_lair():
    steps = []
    return SimpleNamespace(hp=100, update=lambda dt, world, buildings: steps.append(dt) or []), steps


def test_dormancy_does_not_bank_timer_debt(monkeypatch):
    clock = [0]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    system = LairSystem(world=None)
    lair, steps = recording_lair()
    system.lairs = [lair]
    for time_ms in (0, 60_000, 119_999):
        clock[0] = time_ms
        assert system.spawn_enemies(60.0, []) == []
    assert steps == []
    clock[0] = 120_000
    system.spawn_enemies(0.02, [])
    assert steps == [pytest.approx(0.02 * 0.35)]


@pytest.mark.parametrize('elapsed_ms,rate', [(120_000, 0.35), (510_000, 0.675),
                                           (900_000, 1.0), (1_200_000, 1.0)])
def test_opening_rate_boundaries_and_difficulty_compose(monkeypatch, elapsed_ms, rate):
    clock = [0]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    difficulty = SimpleNamespace(get_multiplier=lambda key: 2.0)
    system = LairSystem(world=None, difficulty=difficulty)
    lair, steps = recording_lair()
    system.lairs = [lair]
    clock[0] = elapsed_ms
    system.spawn_enemies(0.1, [])
    assert steps == [pytest.approx(0.1 * rate / 2.0)]


def test_new_session_gets_its_own_origin_even_without_global_clock_reset(monkeypatch):
    clock = [200_000]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    system = LairSystem(world=None)
    lair, steps = recording_lair()
    system.lairs = [lair]
    clock[0] = 319_999
    system.spawn_enemies(1, [])
    assert steps == []
    clock[0] = 320_000
    system.spawn_enemies(0.1, [])
    assert steps == [pytest.approx(0.1 * 0.35)]


def test_explicit_engine_origin_does_not_read_stale_or_unpublished_global_clock(monkeypatch):
    def unexpected_clock_read():
        pytest.fail('explicit session origin must bypass the global clock')
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', unexpected_clock_read)
    system = LairSystem(world=None, opening_start_ms=0)
    lair, steps = recording_lair()
    system.lairs = [lair]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: 120_000)
    system.spawn_enemies(0.1, [])
    assert steps == [pytest.approx(0.1 * 0.35)]


def test_real_lair_waits_one_paced_interval_after_activation(monkeypatch):
    clock = [0]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    system = LairSystem(world=SimpleNamespace(is_walkable=lambda x, y: True))
    lair = GoblinCamp(10, 10)
    system.lairs = [lair]
    spawned_enemy = SimpleNamespace(is_alive=True)
    monkeypatch.setattr(lair, 'spawn_enemies', lambda x, y: [spawned_enemy])
    clock[0] = 119_999
    assert system.spawn_enemies(60.0, [lair]) == []
    assert lair.spawn_timer == 0.0
    clock[0] = 120_000
    assert system.spawn_enemies(0.0, [lair]) == []
    # GoblinCamp interval 6.0 s at the wk167 envelope (0.35 ramping over
    # 120->900 s) needs 17 one-second paced ticks: cumulative effective dt
    # crosses 6.0 at t=137 s (see wk167 evidence README).
    for second in range(121, 137):
        clock[0] = second * 1000
        assert system.spawn_enemies(1.0, [lair]) == []
    clock[0] = 137_000
    assert system.spawn_enemies(1.0, [lair]) == [spawned_enemy]


def test_new_world_after_clock_reset_does_not_inherit_previous_opening(monkeypatch):
    clock = [0]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    first = LairSystem(world=object())
    old_lair, old_steps = recording_lair()
    first.lairs = [old_lair]
    clock[0] = 400_000
    first.spawn_enemies(0.1, [])
    # 400 s into the wk167 ramp: 0.35 + 0.65 * (280/780) of the base rate.
    assert old_steps == [pytest.approx(0.1 * (0.35 + 0.65 * (280.0 / 780.0)))]
    clock[0] = 0
    second = LairSystem(world=object())
    new_lair, new_steps = recording_lair()
    second.lairs = [new_lair]
    clock[0] = 60_000
    second.spawn_enemies(0.1, [])
    assert new_steps == []


def test_engine_new_session_passes_zero_origin_before_publishing_clock(monkeypatch):
    from game.sim_engine import SimEngine

    monkeypatch.setattr('game.sim.timebase._SIM_NOW_MS', 400_000)
    sim = SimEngine()
    assert sim.lair_system._opening_start_ms == sim._sim_now_ms == 0
    lair, steps = recording_lair()
    sim.lair_system.lairs = [lair]
    monkeypatch.setattr('game.sim.timebase._SIM_NOW_MS', 119_999)
    sim.lair_system.spawn_enemies(0.1, [])
    assert steps == []
