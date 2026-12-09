"""Session-relative lair opening envelope, pulled forward from W8."""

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
    for time_ms in (0, 30_000, 74_999):
        clock[0] = time_ms
        assert system.spawn_enemies(60.0, []) == []
    assert steps == []
    clock[0] = 75_000
    system.spawn_enemies(0.02, [])
    assert steps == [pytest.approx(0.01)]


@pytest.mark.parametrize('elapsed_ms,rate', [(75_000, 0.5), (217_500, 0.75),
                                           (360_000, 1.0), (600_000, 1.0)])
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
    clock[0] = 274_999
    system.spawn_enemies(1, [])
    assert steps == []
    clock[0] = 275_000
    system.spawn_enemies(0.1, [])
    assert steps == [pytest.approx(0.05)]


def test_explicit_engine_origin_does_not_read_stale_or_unpublished_global_clock(monkeypatch):
    def unexpected_clock_read():
        pytest.fail('explicit session origin must bypass the global clock')
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', unexpected_clock_read)
    system = LairSystem(world=None, opening_start_ms=0)
    lair, steps = recording_lair()
    system.lairs = [lair]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: 75_000)
    system.spawn_enemies(0.1, [])
    assert steps == [pytest.approx(0.05)]


def test_real_lair_waits_one_paced_interval_after_activation(monkeypatch):
    clock = [0]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    system = LairSystem(world=SimpleNamespace(is_walkable=lambda x, y: True))
    lair = GoblinCamp(10, 10)
    system.lairs = [lair]
    spawned_enemy = object()
    monkeypatch.setattr(lair, 'spawn_enemies', lambda x, y: [spawned_enemy])
    clock[0] = 74_999
    assert system.spawn_enemies(60.0, [lair]) == []
    assert lair.spawn_timer == 0.0
    clock[0] = 75_000
    assert system.spawn_enemies(0.0, [lair]) == []
    for second in range(76, 87):
        clock[0] = second * 1000
        assert system.spawn_enemies(1.0, [lair]) == []
    clock[0] = 87_000
    assert system.spawn_enemies(1.0, [lair]) == [spawned_enemy]


def test_new_world_after_clock_reset_does_not_inherit_previous_opening(monkeypatch):
    clock = [0]
    monkeypatch.setattr('game.systems.lairs.sim_now_ms', lambda: clock[0])
    first = LairSystem(world=object())
    old_lair, old_steps = recording_lair()
    first.lairs = [old_lair]
    clock[0] = 400_000
    first.spawn_enemies(0.1, [])
    assert old_steps == [pytest.approx(0.1)]
    clock[0] = 0
    second = LairSystem(world=object())
    new_lair, new_steps = recording_lair()
    second.lairs = [new_lair]
    clock[0] = 30_000
    second.spawn_enemies(0.1, [])
    assert new_steps == []


def test_engine_new_session_passes_zero_origin_before_publishing_clock(monkeypatch):
    from game.sim_engine import SimEngine

    monkeypatch.setattr('game.sim.timebase._SIM_NOW_MS', 400_000)
    sim = SimEngine()
    assert sim.lair_system._opening_start_ms == sim._sim_now_ms == 0
    lair, steps = recording_lair()
    sim.lair_system.lairs = [lair]
    monkeypatch.setattr('game.sim.timebase._SIM_NOW_MS', 74_999)
    sim.lair_system.spawn_enemies(0.1, [])
    assert steps == []
