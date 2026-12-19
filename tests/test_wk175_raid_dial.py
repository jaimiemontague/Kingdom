"""wk175 raid-intensity dial: wiring only (the balance lives in config + the probe)."""
from __future__ import annotations

import types

import pytest

import config
from game.systems import lairs as lairs_mod
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.systems.lairs import LairSystem


def _system(level=DifficultyLevel.NORMAL, dial=None) -> LairSystem:
    ls = LairSystem(None, DifficultySystem(default_level=level))
    if dial is not None:
        ls.raid_dial = dial
    return ls


def test_default_dial_changes_nothing(monkeypatch):
    monkeypatch.delenv("KINGDOM_RAID_INTENSITY", raising=False)
    ls = _system()
    assert ls.raid_dial == 1.0
    assert ls.raid_intensity() == 1.0
    assert ls.max_alive_enemies() == config.MAX_ALIVE_ENEMIES
    for value in (0, 1, 7, 17, 70):
        assert ls._scaled_by_intensity(value) == value


def test_env_sets_the_launch_value(monkeypatch):
    monkeypatch.setenv("KINGDOM_RAID_INTENSITY", "2.5")
    assert _system().raid_dial == 2.5
    monkeypatch.setenv("KINGDOM_RAID_INTENSITY", "nonsense")
    assert _system().raid_dial == 1.0


def test_dial_scales_budget_party_and_global_ceiling():
    ls = _system(dial=2.0)
    assert ls._scaled_by_intensity(17) == 34
    assert ls._scaled_by_intensity(8) == 16
    full = config.LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY["normal"]
    assert ls.max_alive_enemies() == config.MAX_ALIVE_ENEMIES + full
    # Below 1.0 the global ceiling is never lowered; a party never rounds to 0.
    low = _system(dial=0.25)
    assert low.max_alive_enemies() == config.MAX_ALIVE_ENEMIES
    assert low._scaled_by_intensity(1) == 1


def test_difficulty_base_multiplies_the_dial(monkeypatch):
    monkeypatch.setitem(lairs_mod.LAIR_RAID_INTENSITY_BY_DIFFICULTY, "hard", 1.5)
    ls = _system(DifficultyLevel.HARD, dial=2.0)
    assert ls.raid_intensity() == pytest.approx(3.0)


def test_steps_walk_the_notches_and_clamp():
    ls = _system(dial=1.0)
    steps = list(config.LAIR_RAID_INTENSITY_STEPS)
    i = steps.index(1.0)
    assert ls.step_raid_dial(+1) == steps[i + 1]
    assert ls.step_raid_dial(-1) == 1.0
    assert ls.step_raid_dial(-1) == steps[i - 1]
    for _ in range(40):
        ls.step_raid_dial(+1)
    assert ls.raid_dial == steps[-1]
    for _ in range(40):
        ls.step_raid_dial(-1)
    assert ls.raid_dial == steps[0]
    # An off-grid launch value steps to the nearest notch in that direction.
    ls.raid_dial = 1.1
    assert ls.step_raid_dial(+1) == 1.25
    ls.raid_dial = 1.1
    assert ls.step_raid_dial(-1) == 1.0


def test_f6_f7_hotkeys_step_the_dial_and_tell_the_player():
    from game.input.keyboard import handle_keydown

    ls = _system(dial=1.0)
    messages = []
    hud = types.SimpleNamespace(
        add_message=lambda text, color=None: messages.append(text), _chat_panel=None,
    )
    engine = types.SimpleNamespace(
        sim=types.SimpleNamespace(lair_system=ls), hud=hud,
        defeat_modal=None, welcome_card=None, _command_mode=False,
    )
    commands = types.SimpleNamespace(
        _engine=engine, hud=hud, _command_mode=False, paused=False,
        pause_menu=types.SimpleNamespace(visible=False),
    )
    ih = types.SimpleNamespace(commands=commands)
    handle_keydown(ih, types.SimpleNamespace(key="f7"))
    assert ls.raid_dial == 1.25
    handle_keydown(ih, types.SimpleNamespace(key="f6"))
    handle_keydown(ih, types.SimpleNamespace(key="f6"))
    assert ls.raid_dial == 0.75
    assert messages and "Raid intensity" in messages[-1]
