"""Real scheduler pause freezes tick/blend as well as authoritative sim time."""
from types import SimpleNamespace

import pytest

from config import DEFAULT_SPEED_TIER
from game.engine import GameEngine
from game.sim.timebase import set_time_multiplier


@pytest.fixture
def engine():
    engine = GameEngine(headless=True)
    set_time_multiplier(1.0)
    yield engine
    set_time_multiplier(DEFAULT_SPEED_TIER)


@pytest.mark.parametrize("pause_kind", ["engine", "menu", "speed"])
def test_real_paused_frames_preserve_tick_blend_and_resume_without_backlog(engine, monkeypatch, pause_kind):
    engine.tick_simulation(.08)
    initial = engine.build_presentation_frame()
    assert initial.sim_tick_id == 1
    assert initial.sim_blend_fraction == pytest.approx(.6)
    before = (engine._sim_accumulator, engine._FIXED_SIM_DT, engine.sim._sim_now_ms)
    if pause_kind == "engine":
        engine.paused = True
    elif pause_kind == "menu":
        engine.pause_menu.visible = True  # Independent menu gate is also respected.
    else:
        set_time_multiplier(0)

    calls = {name: 0 for name in ("input", "audio", "chat", "camera")}
    def count(name):
        calls[name] += 1
    monkeypatch.setattr(engine, "handle_events", lambda: count("input"))
    monkeypatch.setattr(engine, "_poll_conversation_response", lambda: count("chat"))
    monkeypatch.setattr(engine, "update_camera", lambda dt: count("camera"))
    engine.audio_system = SimpleNamespace(
        update_presentation=lambda: count("audio"),
        set_listener_view=lambda *args: None,
        update_enemy_ambient=lambda *args: None,
    )
    notifications = []
    engine.event_bus.subscribe("paused_action", notifications.append)
    engine.event_bus.emit({"type": "paused_action"})
    for _ in range(30):
        engine.tick_simulation(1.0)
        frame = engine.build_presentation_frame()
        assert engine._last_frame_sim_ticks == 0
        assert frame.sim_tick_id == initial.sim_tick_id
        assert frame.sim_blend_fraction == initial.sim_blend_fraction
        assert frame.render_time_ms == initial.render_time_ms
        assert (engine._sim_accumulator, engine._FIXED_SIM_DT, engine.sim._sim_now_ms) == before
    assert calls == {"input": 30, "audio": 30, "chat": 30,
                     "camera": 0 if pause_kind == "menu" else 30}
    assert len(notifications) == 1

    engine.paused = False
    engine.pause_menu.visible = False
    set_time_multiplier(1)
    engine.tick_simulation(.021)
    assert engine._last_frame_sim_ticks == 1
    assert engine._sim_tick_counter == 2
    assert engine.sim._sim_now_ms == before[2] + 50
    assert engine._sim_accumulator == pytest.approx(.001)


def test_input_pause_is_applied_before_accumulation_and_input_resume_ticks_once(engine, monkeypatch):
    monkeypatch.setattr(engine, "handle_events", lambda: setattr(engine, "paused", True))
    engine.tick_simulation(.2)
    assert engine._sim_tick_counter == 0 and engine._sim_accumulator == 0
    monkeypatch.setattr(engine, "handle_events", lambda: setattr(engine, "paused", False))
    engine.tick_simulation(.05)
    assert engine._sim_tick_counter == 1 and engine.sim._sim_now_ms == 50


def test_defeat_during_first_tick_stops_catchup_and_resume_has_no_queued_ticks(engine):
    castle = next(b for b in engine.buildings if b.building_type == "castle")
    castle.hp = 0
    engine.tick_simulation(.2)
    assert engine.paused
    assert engine._last_frame_sim_ticks == 1
    assert engine._sim_tick_counter == 1 and engine.sim._sim_now_ms == 50
    assert engine._sim_accumulator == 0
    engine.tick_simulation(10)
    assert engine._sim_tick_counter == 1 and engine.sim._sim_now_ms == 50
    castle.hp = castle.max_hp
    engine.paused = False
    engine.tick_simulation(.05)
    assert engine._last_frame_sim_ticks == 1
    assert engine._sim_tick_counter == 2 and engine.sim._sim_now_ms == 100


def test_paused_commands_refresh_building_snapshot_and_selection_without_fake_tick(engine, monkeypatch):
    engine.paused = True
    building = next(b for b in engine.buildings if b.building_type != "castle")
    engine.selected_building = building
    old = engine.build_snapshot()
    destroyed = []
    engine.event_bus.subscribe("building_destroyed", destroyed.append)
    actions = []
    def queued_demolition():
        if not actions:
            actions.append(1)
            building.hp = 0
            engine._cleanup_destroyed_buildings(emit_messages=False)
    monkeypatch.setattr(engine, "handle_events", queued_demolition)
    engine.tick_simulation(.1)
    new = engine.build_snapshot()
    frame = engine.build_presentation_frame()
    assert len(new.building_dtos) == len(old.building_dtos) - 1
    assert engine.selected_building is None and frame.selected_building is None
    assert len(destroyed) == 1
    assert frame.sim_tick_id == 0 and new.sim_time_ms == 0
