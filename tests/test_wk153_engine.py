"""W1 feedback delivery, genuine deaths and presentation-time contracts."""
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest

from game.engine import GameEngine
from game.engine_facades.combat_feedback import CombatPresentationBridge
from game.events import EventBus
from game.sim.combat_feedback import emit_new_deaths
from game.sim.render_dto import unit_dto_from
from game.sim.timebase import set_time_multiplier


def _world(visible=True):
    return SimpleNamespace(is_tile_visible_at=lambda x, y: visible and x >= 0 and y >= 0)


def _dead(kind="enemy", **kwargs):
    values = dict(is_alive=False, is_captured=False, x=64, y=96, entity_id="enemy:1",
                  enemy_type="goblin", hero_id="hero:1", hero_class="ranger",
                  name="Mara", layer=0, facing=-1, size=18)
    values.update(kwargs)
    return SimpleNamespace(**values)


def test_ring_preserves_multi_tick_events_and_frame_reads_are_nondestructive():
    bus = EventBus()
    bridge = CombatPresentationBridge()
    bus.subscribe("*", lambda event: bridge.capture(event, _world()))
    for tick in range(4):
        bus.emit({"type": "hero_attack", "time_ms": tick * 50, "x": 64, "y": 64,
                  "target_id": "enemy:1", "applied_damage": tick + 1})
        bus.flush()
    first = bridge.snapshot()
    assert bridge.snapshot() is first
    assert [event.seq for event in first] == [1, 2, 3, 4]
    assert [event.payload["applied_damage"] for event in first] == [1, 2, 3, 4]
    assert all(event.visible_at_emit for event in first)


def test_ring_copies_allowed_primitives_and_rejects_live_references():
    bridge = CombatPresentationBridge()
    direction = [1.0, 0.0]
    event = {"type": "boss_ability_telegraphed", "time_ms": 0,
             "origin_position": (64, 64), "direction": direction,
             "lair_obj": object(), "target": object()}
    bridge.capture(event, _world())
    frozen = bridge.snapshot()[0]
    direction[0] = -1
    event["origin_position"] = (0, 0)
    assert frozen.payload["direction"] == (1.0, 0.0)
    assert frozen.payload["origin_position"] == (64, 64)
    assert "lair_obj" not in frozen.payload and "target" not in frozen.payload
    with pytest.raises(TypeError):
        frozen.payload["layer"] = -1
    with pytest.raises(FrozenInstanceError):
        frozen.time_ms = 1


@pytest.mark.parametrize("point,visible", [((64, 64), True), ((-1, 64), False),
                                          ((float("nan"), 64), False)])
def test_event_visibility_fails_closed_and_is_frozen(point, visible):
    bridge = CombatPresentationBridge()
    world = _world()
    bridge.capture({"type": "enemy_died", "x": point[0], "y": point[1]}, world)
    world.is_tile_visible_at = lambda *_: not visible
    assert bridge.snapshot()[0].visible_at_emit is visible


def test_terminal_event_without_position_survives_with_no_visible_birth():
    bridge = CombatPresentationBridge()
    bridge.capture({"type": "boss_defeated", "boss_id": "boss:1"}, _world())
    assert bridge.snapshot()[0].payload["boss_id"] == "boss:1"
    assert bridge.snapshot()[0].visible_at_emit is False


def test_ring_bounds_are_independent_of_authoritative_event_delivery_and_reset():
    bridge = CombatPresentationBridge()
    bus = EventBus()
    delivered = []
    bus.subscribe("*", lambda event: bridge.capture(event, _world()))
    bus.subscribe("*", delivered.append)
    for index in range(700):
        bus.emit({"type": "enemy_attack_landed", "time_ms": index, "x": 1, "y": 1})
    bus.flush()
    assert len(delivered) == 700
    assert len(bridge.snapshot()) == 512
    assert bridge.snapshot()[0].seq == 189
    assert bridge.retention_evictions == 188
    session = bridge.session_id
    bridge.reset()
    assert bridge.session_id != session and bridge.snapshot() == ()
    bridge.capture({"type": "hero_heal", "x": 1, "y": 1}, _world())
    assert bridge.snapshot()[0].seq == 1


def test_effect_clock_pause_never_rewinds_and_includes_defeat_tick():
    bridge = CombatPresentationBridge()
    assert bridge.render_time_ms(100, .8, .1, frozen=False) == 180
    assert bridge.render_time_ms(100, 0, .05, frozen=True) == 180
    assert bridge.render_time_ms(100, 1, .1, frozen=True) == 180
    # Defeat arrives in a later completed tick and must remain drawable while paused.
    assert bridge.render_time_ms(200, .9, .1, frozen=True) == 200
    assert bridge.render_time_ms(200, .2, .1, frozen=False) == 220


def test_death_evidence_is_reward_independent_once_and_does_not_remove_units():
    hero, enemy = _dead("hero"), _dead()
    bus = EventBus()
    events = []
    bus.subscribe("*", events.append)
    sim = SimpleNamespace(heroes=[hero], enemies=[enemy], event_bus=bus, _sim_now_ms=50)
    emit_new_deaths(sim)
    emit_new_deaths(sim)
    bus.flush()
    assert [event["type"] for event in events] == ["enemy_died", "hero_died"]
    assert events[0]["enemy_id"] == "enemy:1" and events[0]["facing"] == -1
    assert events[1]["hero_class"] == "ranger" and events[1]["time_ms"] == 50
    assert sim.enemies == [enemy] and sim.heroes == [hero]
    assert not hasattr(hero, "_guild_death_processed")


def test_late_tower_death_is_observed_without_duplicate_or_false_capture_death():
    enemy = _dead(is_alive=True)
    revived = _dead("hero", is_alive=True)
    captured = _dead("hero", is_captured=True)
    bus = EventBus()
    events = []
    bus.subscribe("*", events.append)
    sim = SimpleNamespace(heroes=[revived, captured], enemies=[enemy], event_bus=bus, _sim_now_ms=50)
    emit_new_deaths(sim)
    enemy.is_alive = False  # Late guardhouse damage, after the normal cleanup site.
    emit_new_deaths(sim)
    bus.flush()
    assert len(events) == 1 and events[0]["type"] == "enemy_died"
    sim.enemies.clear()  # A disappearing DTO/list entry is never death evidence.
    emit_new_deaths(sim)
    bus.flush()
    assert len(events) == 1


def test_windup_dto_is_a_value_copy_with_legacy_defaults():
    enemy = _dead(is_alive=True, attack_windup_seq=3, attack_windup_started_ms=100,
                  attack_windup_resolve_ms=450, attack_windup_target_x=10,
                  attack_windup_target_y=20)
    dto = unit_dto_from(enemy, "enemy")
    enemy.attack_windup_resolve_ms = 0
    assert dto.attack_windup_resolve_ms == 450 and dto.attack_windup_seq == 3
    assert dto.attack_windup_target_x == 10.0
    legacy = unit_dto_from(_dead(), "enemy")
    assert legacy.attack_windup_seq == 0 and legacy.attack_windup_target_x is None


def test_real_engine_exports_events_and_paused_clock_without_draining():
    engine = GameEngine(headless=True)
    set_time_multiplier(1.0)
    try:
        engine.sim._sim_now_ms = 100
        engine._sim_accumulator = .025
        engine.event_bus.emit({"type": "hero_attack", "target_id": "enemy:1",
                               "applied_damage": 4, "x": 64, "y": 64, "time_ms": 100})
        engine._flush_event_bus()
        first = engine.build_presentation_frame()
        second = engine.build_presentation_frame()
        assert first.presentation_events is second.presentation_events
        assert first.presentation_events[-1].payload["target_id"] == "enemy:1"
        assert first.render_time_ms == 125
        assert engine.build_snapshot().sim_time_ms == 100
        engine.paused = True
        engine._sim_accumulator = .04
        assert engine.build_presentation_frame().render_time_ms == 125
        engine.paused = False
        set_time_multiplier(0)
        assert engine.build_presentation_frame().render_time_ms == 125
    finally:
        set_time_multiplier(1)


def test_engine_vfx_hook_orders_update_then_impact_and_preserves_legacy_api():
    engine = GameEngine.__new__(GameEngine)
    engine.sim = SimpleNamespace(_sim_now_ms=400, world=_world())
    engine._combat_presentation = CombatPresentationBridge()
    calls = []

    class NewVFX:
        def update(self, dt, *, now_ms):
            calls.append((dt, now_ms))

        def drain_presentation_events(self):
            assert calls == [(.05, 400)]
            return ({"type": "projectile_impact", "time_ms": 400,
                     "projectile_id": 7, "x": 64, "y": 64},)

    engine.vfx_system = NewVFX()
    engine._advance_vfx_presentation(.05)
    assert engine._combat_presentation.snapshot()[0].payload["projectile_id"] == 7
    engine.vfx_system = SimpleNamespace(update=lambda dt: calls.append(dt))
    engine._advance_vfx_presentation(.1)
    assert calls[-1] == .1


def test_audio_presentation_tick_runs_at_speed_zero_and_device_failure_is_nonfatal():
    engine = GameEngine(headless=True)
    calls = []
    engine.audio_system = SimpleNamespace(
        update_presentation=lambda: calls.append(1),
        set_listener_view=lambda *args: None,
        update_enemy_ambient=lambda *args: None,
    )
    set_time_multiplier(0)
    try:
        engine.paused = True
        before = engine.sim._sim_now_ms
        engine.tick_simulation(.02)
        assert calls == [1] and engine.sim._sim_now_ms == before
        def fail():
            raise RuntimeError("device disappeared")
        engine.audio_system.update_presentation = fail
        engine.tick_simulation(.02)
        assert engine.sim._sim_now_ms == before
    finally:
        set_time_multiplier(1)
