"""WK160 — defeat modal + alert pack UI battery (real HUD/bus/click paths).

Follows the wk152/wk166 harness pattern (SDL dummy, real pygame surfaces,
real EventBus). Covers:

- defeat modal: shown once over the paused world, stats + Chronicle teaser,
  Restart/Quit are the only actions, Esc is inert, stray clicks consumed;
- engine UI path: castle destroyed -> modal visible; Restart click queues the
  frame-safe restart; the rebuilt HUD is bound to the new bus;
- alert pack: castle-HP one-shots (50% / 25%) in the committed notification
  lane without preempting quest criticals, click-to-center chip, wave
  direction from payload AND from actual spawn positions, radar ping /
  arrow click-to-center, boss bar with phase pips + tell flash.
"""

from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from config import DEFAULT_SPEED_TIER
from game.events import EventBus
from game.sim.timebase import set_sim_now_ms, set_time_multiplier
from game.ui import hud_notifications
from game.ui.alert_pack import AlertPack, compass_name
from game.ui.defeat_modal import DefeatModal, format_survived
from game.ui.hud import HUD


@pytest.fixture(autouse=True)
def ui(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_time_multiplier(DEFAULT_SPEED_TIER)
    set_sim_now_ms(0)
    pygame.quit()


def _outcome(**overrides):
    base = dict(
        result="defeat",
        reason="castle_destroyed",
        sim_time_ms=754000,
        heroes_lost=(
            {"name": "Aldous", "hero_class": "warrior", "level": 3, "killer": "goblin_warchief"},
            {"name": "Brina", "hero_class": "ranger", "level": 2, "killer": "wolf"},
        ),
        bosses_slain=("Goblin Warchief",),
        gold_taxes=412,
        gold_treasury=1337,
        quests_completed=2,
        quests_failed=1,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _chronicle():
    return [
        ("completed", "Raid the Lair", "Cora", ""),
        ("failed", "Blackbanner's Toll", "Aldous", "hero fell"),
    ]


# ---------------------------------------------------------------------------
# Defeat modal
# ---------------------------------------------------------------------------

def test_format_survived():
    assert format_survived(0) == "0:00"
    assert format_survived(754000) == "12:34"
    assert format_survived(3723000) == "1:02:03"


@pytest.mark.parametrize("size", [(1024, 576), (1920, 1080)])
def test_defeat_modal_buttons_and_click_consumption(size):
    modal = DefeatModal(*size)
    modal.show(_outcome(), _chronicle())
    assert modal.visible
    surface = pygame.Surface(size)
    surface.fill((38, 56, 45))
    modal.render(surface)
    # Buttons live inside the panel, horizontally side by side.
    assert modal.restart_rect is not None and modal.quit_rect is not None
    assert modal.restart_rect.right <= modal.quit_rect.left
    assert modal._panel_rect.contains(modal.restart_rect)
    assert modal._panel_rect.contains(modal.quit_rect)
    # Click routing: buttons act, everything else is consumed (None).
    assert modal.handle_click(modal.restart_rect.center) == "restart"
    assert modal.handle_click(modal.quit_rect.center) == "quit"
    assert modal.handle_click((5, 5)) is None
    assert modal.handle_click(modal._panel_rect.topleft) is None


def test_modal_victory_variant_renders():
    modal = DefeatModal(1024, 576)
    modal.show(_outcome(result="victory", reason="survive_time"))
    surface = pygame.Surface((1024, 576))
    modal.render(surface)
    assert modal.visible


def test_modal_hide_clears_outcome_reference():
    modal = DefeatModal(1024, 576)
    modal.show(_outcome(), _chronicle())
    modal.hide()
    assert not modal.visible and modal.outcome is None and modal._chronicle == []


# ---------------------------------------------------------------------------
# Engine UI path (headless_ui): modal lifecycle + input routing
# ---------------------------------------------------------------------------

def _ui_engine():
    from game.engine import GameEngine

    return GameEngine(headless=False, headless_ui=True)


def _defeat(engine):
    castle = next(b for b in engine.buildings if b.building_type == "castle")
    castle.hp = 0
    engine.event_bus.emit({"type": "castle_destroyed", "building_type": "castle"})
    engine._flush_event_bus()


def test_engine_defeat_shows_modal_once_and_restart_rebinds_hud():
    engine = _ui_engine()
    old_hud, old_bus = engine.hud, engine.event_bus
    engine.event_bus.emit({"type": "hero_died", "name": "Aldous", "hero_id": "h1",
                           "hero_class": "warrior"})
    engine._flush_event_bus()
    _defeat(engine)
    assert engine.defeat_modal.visible
    assert engine.outcome is not None and engine.paused
    shown = engine.defeat_modal.outcome
    # Latch is idempotent: a second castle event does not re-show/replace.
    engine.event_bus.emit({"type": "castle_destroyed"})
    engine._flush_event_bus()
    assert engine.defeat_modal.outcome is shown

    engine.restart_session()
    assert not engine.defeat_modal.visible
    assert engine.hud is not old_hud
    assert engine.hud._lifecycle_event_bus is engine.event_bus
    assert engine.event_bus is not old_bus
    # Old-session bus events cannot touch the new HUD.
    old_bus.emit({"type": "hero_died", "name": "Ghost"})
    old_bus.flush()
    assert not engine.hud.messages
    engine.event_bus.emit({"type": "hero_died", "name": "New Hero", "hero_id": "h9"})
    engine._flush_event_bus()
    assert any("New Hero" in m["text"] for m in engine.hud.messages)


def test_escape_is_inert_while_modal_visible():
    from game.input import keyboard

    engine = _ui_engine()
    _defeat(engine)
    assert engine.defeat_modal.visible
    keyboard.handle_keydown(engine.input_handler, SimpleNamespace(key="esc", raw_event=None))
    # No pause-menu escape hatch into a dead kingdom: modal stays, menu stays closed.
    assert engine.defeat_modal.visible
    assert not engine.pause_menu.visible
    assert engine.paused
    # Other world keys are swallowed too (space would recenter; harmless check:
    # command mode must not open).
    keyboard.handle_keydown(engine.input_handler, SimpleNamespace(key="enter", raw_event=None))
    assert not engine._command_mode


def test_mouse_restart_and_quit_route_through_modal():
    from game.input import mouse

    engine = _ui_engine()
    _defeat(engine)
    modal = engine.defeat_modal
    surface = pygame.Surface((engine.window_width, engine.window_height))
    modal.render(surface)  # ensure layout
    # Stray click: consumed, nothing queued.
    mouse.handle_mousedown(engine.input_handler, SimpleNamespace(button=1, pos=(4, 4)))
    assert not engine._pending_restart and modal.visible
    # Restart click: queued for the frame-safe point, applied by tick_simulation.
    mouse.handle_mousedown(
        engine.input_handler, SimpleNamespace(button=1, pos=modal.restart_rect.center))
    assert engine._pending_restart
    old_sim = engine.sim
    engine.tick_simulation(0.05)
    assert engine.sim is not old_sim and engine.outcome is None
    # Quit click on a fresh defeat stops the loop.
    _defeat(engine)
    engine.defeat_modal.render(surface)
    mouse.handle_mousedown(
        engine.input_handler,
        SimpleNamespace(button=1, pos=engine.defeat_modal.quit_rect.center))
    assert engine.running is False


# ---------------------------------------------------------------------------
# Alert pack — castle alarm
# ---------------------------------------------------------------------------

def _castle(hp, max_hp=500):
    return SimpleNamespace(building_type="castle", hp=hp, max_hp=max_hp,
                           center_x=800.0, center_y=640.0, is_alive=True,
                           is_under_attack=False, grid_x=24, grid_y=19, size=(3, 3))


def _bound_hud(size=(1024, 576)) -> HUD:
    """HUD with the notification lane live (engine always binds the bus)."""
    hud = HUD(*size)
    hud.bind_event_bus(EventBus())
    return hud


def _render_pack(pack, hud, game_state, size=(1024, 576)):
    surface = pygame.Surface(size, pygame.SRCALPHA)
    pack.render(surface, game_state, hud)
    return surface


def test_castle_alarm_one_shots_at_50_and_25():
    hud = _bound_hud()
    pack = AlertPack()
    state = {"buildings": [_castle(240)], "sim_now_ms": 1000}
    _render_pack(pack, hud, state)
    crit = [b for b in hud._lifecycle_queue if b["priority"] >= 3]
    assert len(crit) == 1 and "under siege" in crit[0]["text"]
    # Re-render: still one (one-shot latch).
    _render_pack(pack, hud, state)
    assert len([b for b in hud._lifecycle_queue if b["priority"] >= 3]) == 1
    # Chip is visible below 50% and centers the camera on click.
    assert pack._castle_chip_rect is not None
    centered = []
    state["engine"] = SimpleNamespace(center_camera_on_world_pos=lambda x, y: centered.append((x, y)))
    assert pack.handle_click(pack._castle_chip_rect.center, state)
    assert centered == [(800.0, 640.0)]
    # Falling under 25% fires the second, louder one-shot.
    state["buildings"] = [_castle(100)]
    _render_pack(pack, hud, state)
    texts = [b["text"] for b in hud._lifecycle_queue if b["priority"] >= 3]
    assert any("FALLING" in t for t in texts)
    # Hysteresis: repaired above 60% re-arms the 50% alarm.
    state["buildings"] = [_castle(400)]
    _render_pack(pack, hud, state)
    assert pack._castle_chip_rect is None  # chip gone when healthy
    # (230/500 = 46% — distinct copy, so the lane's text-dedup is not hit.)
    state["buildings"] = [_castle(230)]
    _render_pack(pack, hud, state)
    texts = [b["text"] for b in hud._lifecycle_queue if b["priority"] >= 3]
    assert any("under siege - 46%" in t for t in texts)
    assert sum("under siege" in t for t in texts) == 2


def test_castle_alarm_never_preempts_live_quest_critical():
    hud = _bound_hud()
    # A live quest-critical banner occupies the lane.
    hud_notifications.queue_banner(hud, "Quest failed - Cora: hero fell.", (255, 130, 130), 3,
                                   duration_ms=8000)
    current = hud_notifications.current_banner(hud)
    assert current is not None and "Quest failed" in current["text"]
    pack = AlertPack()
    _render_pack(pack, hud, {"buildings": [_castle(240)]})
    # The alarm queued critically but did NOT evict the live quest banner.
    assert hud._lifecycle_current is current
    assert any("under siege" in b["text"] for b in hud._lifecycle_queue)


# ---------------------------------------------------------------------------
# Alert pack — wave direction
# ---------------------------------------------------------------------------

def test_compass_name_octants():
    assert compass_name(0, -1) == "NORTH"
    assert compass_name(1, -1) == "NORTH-EAST"
    assert compass_name(1, 0) == "EAST"
    assert compass_name(-1, 1) == "SOUTH-WEST"


def test_wave_direction_from_payload_edge():
    hud = _bound_hud()
    bus = EventBus()
    pack = AlertPack()
    pack.bind(bus)
    bus.emit({"type": "wave_incoming", "name": "Goblin Raid", "seconds": 10,
              "deadline_ms": 10000, "direction": "top"})
    bus.flush()
    _render_pack(pack, hud, {"buildings": [_castle(500)], "enemies": []})
    assert pack._wave_direction == "NORTH"
    assert any("from the NORTH" in b["text"] for b in hud._lifecycle_queue)
    # Direction banner shares the lane politely: priority 2, below criticals.
    banner = next(b for b in hud._lifecycle_queue if "from the NORTH" in b["text"])
    assert banner["priority"] == 2


def test_wave_direction_derived_from_actual_spawn_positions():
    hud = _bound_hud()
    bus = EventBus()
    pack = AlertPack()
    pack.bind(bus)
    bus.emit({"type": "wave_incoming", "name": "Wolf Pack", "seconds": 10, "deadline_ms": 9000})
    bus.flush()
    castle = _castle(500)
    state = {"buildings": [castle], "enemies": [], "sim_now_ms": 1000}
    _render_pack(pack, hud, state)  # snapshots the known-enemy set (empty)
    assert pack._wave_direction == ""
    spawns = [SimpleNamespace(entity_id=f"e{i}", x=castle.center_x + 900.0,
                              y=castle.center_y - 900.0) for i in range(3)]
    state["enemies"] = spawns
    set_sim_now_ms(2000)
    state["sim_now_ms"] = 2000
    _render_pack(pack, hud, state)
    assert pack._wave_direction == "NORTH-EAST"
    assert pack._wave_anchor is not None
    assert any("Wolf Pack attacks from the NORTH-EAST" in b["text"]
               for b in hud._lifecycle_queue)
    assert pack.radar_signature(state) != ()
    # wave_cleared retires the arrow + direction state.
    bus.emit({"type": "wave_cleared", "name": "Wolf Pack", "reward": 50})
    bus.flush()
    assert pack.radar_signature(state) == ()


def test_stale_bus_wave_events_are_inert_after_rebind():
    old, new = EventBus(), EventBus()
    pack = AlertPack()
    pack.bind(old)
    pack.bind(new)
    old.emit({"type": "wave_incoming", "name": "Ghost Wave", "deadline_ms": 5000})
    old.flush()
    assert pack._wave_name == ""
    new.emit({"type": "wave_incoming", "name": "Real Wave", "deadline_ms": 5000})
    new.flush()
    assert pack._wave_name == "Real Wave"


# ---------------------------------------------------------------------------
# Alert pack — radar pings + boss bar
# ---------------------------------------------------------------------------

def test_under_attack_radar_pings_click_to_center():
    hud = HUD(1024, 576)
    pack = AlertPack()
    hud._radar_inner_rect = pygame.Rect(20, 460, 100, 100)
    farm = SimpleNamespace(building_type="farm", is_under_attack=True, is_alive=True,
                           center_x=2400.0, center_y=2400.0)
    centered = []
    state = {
        "buildings": [_castle(500), farm],
        "engine": SimpleNamespace(center_camera_on_world_pos=lambda x, y: centered.append((x, y))),
    }
    _render_pack(pack, hud, state)
    assert len(pack._ping_screen) == 1
    sx, sy, wx, wy = pack._ping_screen[0]
    assert pack.handle_click((sx, sy), state)
    assert centered == [(2400.0, 2400.0)]
    # A click elsewhere on the radar is NOT hijacked.
    assert not pack.handle_click((hud._radar_inner_rect.right - 1,
                                  hud._radar_inner_rect.top + 1), state)


def _boss_snapshot(**overrides):
    base = dict(boss_id="b1", boss_type="goblin_warchief", name="Goblin Warchief",
                status="active", current_phase="rally", current_phase_title="Rally",
                hp_pct=0.42, position=(1600.0, 900.0), latest_telegraph="")
    base.update(overrides)
    return SimpleNamespace(**base)


def test_boss_bar_renders_with_phase_pips_and_click_centers():
    hud = HUD(1024, 576)
    pack = AlertPack()
    snapshot = _boss_snapshot()
    sim = SimpleNamespace(boss_encounter_system=SimpleNamespace(
        get_active_boss_snapshots=lambda: [snapshot]))
    centered = []
    state = {"sim": sim, "buildings": [],
             "engine": SimpleNamespace(center_camera_on_world_pos=lambda x, y: centered.append((x, y)))}
    _render_pack(pack, hud, state)
    assert pack.boss_bar_rect is not None
    # goblin_warchief def has 2 phases; "rally" is index 1.
    assert pack._phase_pips(snapshot) == (1, 2)
    assert pack.handle_click(pack.boss_bar_rect.center, state)
    assert centered == [(1600.0, 900.0)]


def test_boss_bar_tell_flash_and_absent_boss_draws_nothing():
    hud = HUD(1024, 576)
    pack = AlertPack()
    # Telegraphing boss renders (flash path) without error.
    sim = SimpleNamespace(boss_encounter_system=SimpleNamespace(
        get_active_boss_snapshots=lambda: [_boss_snapshot(latest_telegraph="war_banner")]))
    _render_pack(pack, hud, {"sim": sim, "buildings": []})
    assert pack.boss_bar_rect is not None
    # No boss -> no bar, no stale click rect.
    sim_empty = SimpleNamespace(boss_encounter_system=SimpleNamespace(
        get_active_boss_snapshots=lambda: []))
    _render_pack(pack, hud, {"sim": sim_empty, "buildings": []})
    assert pack.boss_bar_rect is None


# ---------------------------------------------------------------------------
# W10 welcome card wiring (fold-in to the WK160 modal stack)
# ---------------------------------------------------------------------------

def test_welcome_card_auto_skips_under_pytest():
    engine = _ui_engine()
    # Self-gating: pytest/DETERMINISTIC_SIM sessions never see the card, so
    # every existing fixture/digest is untouched.
    assert engine.welcome_card is not None
    assert not engine.welcome_card.visible
    assert not engine.paused
    # Fresh session: welcome and defeat modal are mutually exclusive states.
    assert not engine.defeat_modal.visible


def test_welcome_card_flow_then_restart_skips_and_preserves_difficulty(monkeypatch):
    from game.input import keyboard

    monkeypatch.setenv("KINGDOM_SKIP_WELCOME", "0")  # force-show (capture rig gate)
    engine = _ui_engine()
    card = engine.welcome_card
    assert card is not None and card.visible
    assert engine.paused  # same presentation pause seam as the ESC menu
    # Welcome-up means NO defeat modal (fresh session) — the no-coexist half.
    assert not engine.defeat_modal.visible
    # Keyboard is modal: world hotkeys can't act on an unstarted session.
    keyboard.handle_keydown(engine.input_handler, SimpleNamespace(key="b", raw_event=None))
    assert engine.input_handler.pending_bounty_reward is None
    # 3 picks Hard, Enter begins.
    keyboard.handle_keydown(engine.input_handler, SimpleNamespace(key="3", raw_event=None))
    keyboard.handle_keydown(engine.input_handler, SimpleNamespace(key="enter", raw_event=None))
    assert not card.visible and card.begin_completed
    assert not engine.paused
    assert str(engine.difficulty_system.current.value) == "hard"

    # Defeat after play: defeat modal up, welcome stays down (other half).
    _defeat(engine)
    assert engine.defeat_modal.visible
    assert not engine.welcome_card.visible

    # Restart is NOT a fresh session: the card stays closed and the player's
    # difficulty pick carries into the NEW sim's DifficultySystem.
    engine.restart_session()
    assert engine.welcome_card is not None
    assert not engine.welcome_card.visible
    assert not engine.paused
    assert str(engine.difficulty_system.current.value) == "hard"


def test_welcome_card_mouse_begin_and_defeat_modal_precedence(monkeypatch):
    from game.input import mouse

    monkeypatch.setenv("KINGDOM_SKIP_WELCOME", "0")
    engine = _ui_engine()
    card = engine.welcome_card
    surface = pygame.Surface((engine.window_width, engine.window_height))
    card.render(surface)  # layout rects
    # Stray click is consumed by the card (no world selection while unstarted).
    mouse.handle_mousedown(engine.input_handler, SimpleNamespace(button=1, pos=(4, 300)))
    assert card.visible and engine.selected_building is None
    # Begin starts the session.
    mouse.handle_mousedown(engine.input_handler,
                           SimpleNamespace(button=1, pos=card.begin_rect.center))
    assert not card.visible and not engine.paused

    # Input precedence: if both were ever visible, the defeat modal wins the
    # click (it is checked first in game/input/mouse.py).
    _defeat(engine)
    engine.welcome_card.open()  # artificial — cannot happen in real flow
    engine.defeat_modal.render(surface)
    mouse.handle_mousedown(
        engine.input_handler,
        SimpleNamespace(button=1, pos=engine.defeat_modal.restart_rect.center))
    assert engine._pending_restart
    engine.welcome_card.visible = False  # undo the artificial open


def test_welcome_card_resize_follows_window():
    engine = _ui_engine()
    card = engine.welcome_card
    card.on_resize(1024, 576)
    assert (card.screen_width, card.screen_height) == (1024, 576)
    card.open()
    surface = pygame.Surface((1920, 1080))
    card.render(surface)  # render self-heals to the live surface size
    assert (card.screen_width, card.screen_height) == (1920, 1080)
    card.begin()
    assert not card.visible
