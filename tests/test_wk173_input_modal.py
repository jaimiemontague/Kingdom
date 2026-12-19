"""wk173 U2a-U2d — input & modal correctness, driven through the REAL handlers.

Tickets (found by the AI pilot playing through pixels only):

* U2a  Create Quest: the target row that is displayed must BE the selection
       (default first candidate; follows its value when the list changes; an
       empty list selects nothing and says why).
* U2b  A click on a blocked spot while a building is armed says "Can't build
       there: <reason>" (same red message channel + ``ui_error`` sound as the
       no-funds case) and stays armed. In the 3D viewer a click on non-button
       HUD chrome is NOT a placement attempt (it used to place at an unrelated
       2D-camera tile).
* U2c  Esc cancels an armed building/bounty placement and only opens the pause
       menu when nothing is armed (the menu's own Esc then resumes).
* U2d  While a blocking modal is open (pause menu, welcome card, defeat modal,
       demolish confirm) camera + gameplay hotkeys are inert: the Ursina-direct
       Home/L/U, the InputHandler hotkey table, wheel zoom and the camera rig's
       held WASD/Q/E.

Keys enter exactly as in the shipped game: ``ursina_app_input._handle_ursina_input``
(the Ursina ``input(key)`` hook) → ``UrsinaInputManager``-style queue →
``InputHandler.process_events`` → ``game/input/keyboard.py``. Mouse clicks go through
``InputHandler.handle_mousemove`` + ``handle_mousedown`` with the floor-ray hit
published on the engine the way ``_engine_screen_pos_for_pointer`` does.
"""

from __future__ import annotations

import os
import types

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import pytest  # noqa: E402

import game.graphics.ursina_app_input as ursina_input  # noqa: E402
from config import TILE_SIZE  # noqa: E402
from game.engine import GameEngine  # noqa: E402
from game.entities.building import Building  # noqa: E402
from game.entities.lair import GoblinCamp  # noqa: E402
from game.graphics import ursina_app_camera as cam_mod  # noqa: E402
from game.input.modal_state import blocking_modal_open  # noqa: E402
from game.input_manager import InputEvent  # noqa: E402
from game.sim.timebase import get_time_multiplier, set_time_multiplier  # noqa: E402
from game.world import TileType  # noqa: E402

_GOLD_BORDER = (220, 190, 90)  # QuestCreatePanel selected-pill border
_TALL_LEFT_RECT = pygame.Rect(0, 48, 360, 900)


# --------------------------------------------------------------------------------------
# Harness: real GameEngine + the real Ursina key hook feeding its InputHandler
# --------------------------------------------------------------------------------------
class _QueueInputManager:
    """The UrsinaInputManager contract the hook + InputHandler use (no window)."""

    def __init__(self, mouse=(800, 400)):
        self._queue: list[InputEvent] = []
        self.mouse = mouse

    def queue_event(self, event):
        self._queue.append(event)

    def get_events(self):
        out, self._queue = self._queue, []
        return out

    def get_mouse_pos(self):
        return self.mouse

    def get_key_mods(self):
        return {"ctrl": False, "shift": False, "alt": False}

    def is_key_pressed(self, key):
        return False

    def is_mouse_focused(self):
        return True


@pytest.fixture
def rig(monkeypatch):
    speed_before = get_time_multiplier()
    eng = GameEngine(headless=False, headless_ui=True)
    eng.input_manager = _QueueInputManager()
    sounds: list[str] = []
    monkeypatch.setattr(eng.audio_system, "play_sfx", lambda name, *a, **k: sounds.append(name))
    camera_calls: list[str] = []
    owner = types.SimpleNamespace(
        engine=eng,
        input_manager=eng.input_manager,
        _text_input_trace_enabled=False,
        _toggle_camera_lock=lambda: camera_calls.append("lock"),
        _toggle_underground_camera=lambda: camera_calls.append("underground"),
        _reset_camera_to_default=lambda: camera_calls.append("home"),
    )
    try:
        yield types.SimpleNamespace(eng=eng, owner=owner, sounds=sounds, camera_calls=camera_calls)
    finally:
        set_time_multiplier(speed_before)
        pygame.quit()


def _press(rig, key: str) -> None:
    """One physical key press through the shipped Ursina input hook."""
    ursina_input._handle_ursina_input(rig.owner, key)
    rig.eng.input_handler.process_events()


def _messages(eng) -> list[str]:
    return [str(m.get("text", "")) for m in getattr(eng.hud, "messages", [])]


def _bt(building) -> str:
    raw = getattr(building, "building_type", "")
    return str(getattr(raw, "value", raw)).strip().lower()


def _castle(eng):
    return next(b for b in eng.buildings if _bt(b) == "castle")


# --------------------------------------------------------------------------------------
# U2c — Esc precedence
# --------------------------------------------------------------------------------------
def test_esc_cancels_armed_building_placement_and_does_not_open_menu(rig):
    eng = rig.eng
    _press(rig, "2")  # Marketplace hotkey
    assert eng.building_menu.selected_building == "marketplace"

    _press(rig, "escape")
    assert eng.building_menu.selected_building is None
    assert eng.pause_menu.visible is False
    assert eng.paused is False

    _press(rig, "escape")  # nothing armed -> the pause menu opens
    assert eng.pause_menu.visible is True and eng.paused is True

    _press(rig, "escape")  # the menu's own key resumes
    assert eng.pause_menu.visible is False and eng.paused is False


def test_esc_cancels_armed_bounty_and_does_not_open_menu(rig):
    eng = rig.eng
    _press(rig, "b")
    assert eng.input_handler.pending_bounty_reward is not None

    _press(rig, "escape")
    assert eng.input_handler.pending_bounty_reward is None
    assert eng.pause_menu.visible is False and eng.paused is False


def test_esc_dismisses_demolish_confirm_before_anything_else(rig):
    eng = rig.eng
    dco = eng.hud.demolish_confirm_overlay
    dco.show(_castle(eng))
    _press(rig, "escape")
    assert dco.visible is False
    assert eng.pause_menu.visible is False


# --------------------------------------------------------------------------------------
# U2d — a blocking modal makes camera + gameplay hotkeys inert
# --------------------------------------------------------------------------------------
def _open_modal(rig, which: str) -> None:
    eng = rig.eng
    if which == "pause_menu":
        _press(rig, "escape")
        assert eng.pause_menu.visible is True
    elif which == "welcome_card":
        eng.welcome_card.open()
    elif which == "defeat_modal":
        eng.defeat_modal.visible = True
        eng.paused = True
    elif which == "demolish_confirm":
        eng.hud.demolish_confirm_overlay.show(_castle(eng))
    else:  # pragma: no cover
        raise AssertionError(which)
    assert blocking_modal_open(eng)


def _close_modal(rig, which: str) -> None:
    eng = rig.eng
    if which == "pause_menu":
        _press(rig, "escape")
    elif which == "welcome_card":
        eng.welcome_card.begin()
    elif which == "defeat_modal":
        eng.defeat_modal.hide()
        eng.paused = False
    elif which == "demolish_confirm":
        eng.hud.demolish_confirm_overlay.hide()
    assert not blocking_modal_open(eng)


MODALS = ("pause_menu", "welcome_card", "defeat_modal", "demolish_confirm")


@pytest.mark.parametrize("which", MODALS)
def test_ursina_direct_camera_hotkeys_inert_while_modal_open(rig, which):
    _open_modal(rig, which)
    for key in ("l", "u", "home", "l"):
        _press(rig, key)
    assert rig.camera_calls == []  # typing in the Esc menu no longer toggles Camera Lock

    _close_modal(rig, which)
    _press(rig, "l")
    assert rig.camera_calls == ["lock"]  # gate is not over-broad


@pytest.mark.parametrize("which", MODALS)
def test_gameplay_hotkeys_inert_while_modal_open(rig, which):
    eng = rig.eng
    _open_modal(rig, which)
    gold = int(eng.economy.player_gold)
    heroes = len(eng.heroes)
    speed = get_time_multiplier()
    zoom = float(eng.zoom)
    for key in ("1", "2", "9", "t", "h", "b", "n", "c", "j", "i", "p", "space",
                "right bracket", "left bracket", "backquote", "equals", "minus", "f3", "tab"):
        _press(rig, key)
    assert eng.building_menu.selected_building is None
    assert eng.input_handler.pending_bounty_reward is None
    assert int(eng.economy.player_gold) == gold
    assert len(eng.heroes) == heroes
    assert get_time_multiplier() == speed
    assert float(eng.zoom) == zoom
    assert eng.hud.decree_panel.visible is False
    assert eng.hud.quest_journal.visible is False
    assert eng.hud.show_help is False
    assert blocking_modal_open(eng)  # none of those keys dismissed the modal


def test_wheel_does_not_zoom_world_behind_demolish_confirm(rig):
    eng = rig.eng
    _open_modal(rig, "demolish_confirm")
    zoom = float(eng.zoom)
    _press(rig, "scroll up")
    assert float(eng.zoom) == zoom
    _close_modal(rig, "demolish_confirm")
    _press(rig, "scroll up")
    assert float(eng.zoom) != zoom  # control: wheel zoom works with no modal


def test_hotkeys_work_again_after_modal_closes(rig):
    eng = rig.eng
    _open_modal(rig, "pause_menu")
    _press(rig, "2")
    assert eng.building_menu.selected_building is None
    _close_modal(rig, "pause_menu")
    _press(rig, "2")
    assert eng.building_menu.selected_building == "marketplace"


# Camera rig (held WASD / Q/E) — the shipped update_camera_rig with a stub owner.
class _HeldKeys(dict):
    def __init__(self, held):
        super().__init__()
        self._held = set(held)

    def __missing__(self, key):
        return 1 if key in self._held else 0

    def get(self, key, default=0):
        return 1 if key in self._held else 0


class _RigIM:
    def is_mouse_focused(self):
        return True

    def pointer_in_window(self):
        return True

    def get_mouse_pos(self):
        return (960, 540)

    def virtual_screen_size(self):
        return (1920, 1080)


class _EC:
    def __init__(self):
        self.x = 125.0
        self.z = -125.0
        self.rotation_y = 0.0
        self.ignore = False
        self.target_z = 0.0

    def update(self):
        pass


def _rig_owner(**modals):
    zooms: list[float] = []
    eng = types.SimpleNamespace(
        zoom=1.0,
        default_zoom=1.0,
        paused=False,
        pause_menu=types.SimpleNamespace(visible=False),
        welcome_card=types.SimpleNamespace(visible=bool(modals.get("welcome_card"))),
        defeat_modal=types.SimpleNamespace(visible=bool(modals.get("defeat_modal"))),
        hud=types.SimpleNamespace(
            demolish_confirm_overlay=types.SimpleNamespace(visible=bool(modals.get("demolish_confirm")))
        ),
        _command_mode=False,
        zoom_by=zooms.append,
        _find_hero_by_id=lambda hid: None,
        _combat_presentation=types.SimpleNamespace(session_id=1),
    )
    owner = types.SimpleNamespace(
        engine=eng,
        input_manager=_RigIM(),
        renderer=None,
        _editor_camera=_EC(),
        _ursina_reference_fov=42.0,
        _camera_orbit_locked=False,
        _camera_transitioning=False,
        _camera_transition_target_y=None,
        _camera_transition_speed=0.0,
        _camera_active_layer=0,
        _hero_follow_last_layer=None,
        _pointer_cache_result=((960, 540), "world", None, 0.0, 0.0),
        _sidebar_split_drag_active=lambda: False,
        update_zone_fog_color=lambda *a, **k: None,
        begin_camera_underground_transition=lambda *a, **k: None,
        begin_camera_surface_transition=lambda: None,
        _atmo_fog=None,
    )
    return owner, zooms


@pytest.mark.parametrize("which", ("welcome_card", "defeat_modal", "demolish_confirm"))
def test_camera_rig_held_keys_inert_while_modal_open(monkeypatch, which):
    monkeypatch.setattr(cam_mod, "held_keys", _HeldKeys({"w", "d", "e"}))
    owner, zooms = _rig_owner(**{which: True})
    for _ in range(30):
        cam_mod.update_camera_rig(owner, 1 / 60)
    assert owner._editor_camera.x == 125.0 and owner._editor_camera.z == -125.0
    assert zooms == []

    control, control_zooms = _rig_owner()
    for _ in range(30):
        cam_mod.update_camera_rig(control, 1 / 60)
    assert control._editor_camera.x != 125.0  # WASD pans with no modal
    assert control_zooms  # E zooms with no modal


# --------------------------------------------------------------------------------------
# U2b — blocked placement says why and stays armed
# --------------------------------------------------------------------------------------
def _world_click(eng, world_xy, *, screen=(800, 400)) -> None:
    """A 3D-viewer click: the floor-ray hit (or None over HUD chrome) is published
    on the engine, then MOUSEMOTION + MOUSEDOWN reach the real InputHandler."""
    eng._ursina_viewer = True
    eng._ursina_pointer_world_sim = world_xy
    eng.input_handler.handle_mousemove(InputEvent(type="MOUSEMOTION", pos=screen, buttons=(0, 0, 0)))
    eng.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=screen))


def _tile_world(gx, gy):
    return (gx * TILE_SIZE + 1.0, gy * TILE_SIZE + 1.0)


def _find_valid_tile(eng, building_type="marketplace"):
    castle = _castle(eng)
    menu = eng.building_menu
    for r in range(4, 20):
        for dx in range(-r, r + 1):
            for dy in (-r, r):
                gx, gy = int(castle.grid_x) + dx, int(castle.grid_y) + dy
                if menu.can_place(gx, gy, (2, 2), eng.world, eng.buildings, building_type):
                    return gx, gy
    raise AssertionError("no valid tile near the castle")


@pytest.mark.parametrize(
    "spot, reason",
    [("castle", "Castle is in the way"), ("water", "water"), ("off_map", "off the map")],
)
def test_blocked_spot_click_messages_reason_and_stays_armed(rig, spot, reason):
    eng = rig.eng
    _press(rig, "2")
    assert eng.building_menu.selected_building == "marketplace"
    gold = int(eng.economy.player_gold)
    n_buildings = len(eng.buildings)

    if spot == "castle":
        castle = _castle(eng)
        target = _tile_world(int(castle.grid_x), int(castle.grid_y))
    elif spot == "water":
        gx, gy = _find_valid_tile(eng)
        eng.world.set_tile(gx, gy, TileType.WATER)
        target = _tile_world(gx, gy)
    else:
        target = _tile_world(-4, -4)

    _world_click(eng, target)

    msgs = _messages(eng)
    assert msgs and msgs[-1] == f"Can't build there: {reason}"
    assert "ui_error" in rig.sounds  # same sound as "Not enough gold!"
    assert eng.building_menu.selected_building == "marketplace"  # still armed
    assert int(eng.economy.player_gold) == gold
    assert len(eng.buildings) == n_buildings


def test_valid_spot_click_still_places(rig):
    eng = rig.eng
    _press(rig, "2")
    gold = int(eng.economy.player_gold)
    gx, gy = _find_valid_tile(eng)
    _world_click(eng, _tile_world(gx, gy))
    assert eng.building_menu.selected_building is None
    assert int(eng.economy.player_gold) < gold
    assert any(m.startswith("Placed: Marketplace") for m in _messages(eng))
    assert not any(m.startswith("Can't build there") for m in _messages(eng))


def test_hud_chrome_click_is_not_a_placement_attempt(rig):
    """Speed widget / toast / panel background: kind "ui" → no floor hit. It must
    neither place (old bug: an unrelated 2D-camera tile) nor toast."""
    eng = rig.eng
    _press(rig, "2")
    gold = int(eng.economy.player_gold)
    n_buildings = len(eng.buildings)
    _world_click(eng, None, screen=(400, 300))
    assert int(eng.economy.player_gold) == gold
    assert len(eng.buildings) == n_buildings
    assert not any(m.startswith("Can't build there") for m in _messages(eng))
    assert eng.building_menu.selected_building == "marketplace"


# --------------------------------------------------------------------------------------
# U2a — Create Quest: the displayed target IS the selection
# --------------------------------------------------------------------------------------
def _qc_engine():
    eng = GameEngine(headless=False, headless_ui=True)
    vis = getattr(eng.world, "visibility", None) or []
    for row in vis:
        for x in range(len(row)):
            row[x] = 1  # SEEN: lairs count as discovered
    eng.buildings = [b for b in eng.buildings if not getattr(b, "is_lair", False)]
    castle = _castle(eng)
    post = Building(int(castle.grid_x) + 5, int(castle.grid_y) + 1, "herald_post")
    post.is_constructed = True
    post.construction_started = True
    eng.buildings.append(post)
    eng.economy.player_gold = 1000
    return eng, post


def _qc_render(eng):
    eng.building_panel.render(eng._qc_surface, eng.heroes, eng.economy, left_rect=_TALL_LEFT_RECT)


def _qc_open(eng, post):
    eng.selected_building = post
    eng.building_panel.select_building(post, eng.heroes)
    eng._qc_surface = pygame.Surface((1280, 720))
    _qc_render(eng)
    panel = eng.building_panel
    assert panel.handle_click(panel.create_quest_button_rect.center, eng.economy, eng.get_game_state()) is True
    qcp = panel.quest_create_panel
    _qc_render(eng)
    return qcp


def _qc_click(eng, pos):
    eng.building_panel.handle_click(pos, eng.economy, eng.get_game_state())
    _qc_render(eng)


def _row_border(eng, rect):
    return tuple(eng._qc_surface.get_at((rect.x, rect.y + rect.height // 2)))[:3]


def test_single_lair_is_selected_by_default_and_create_works():
    """The pilot's frame_0022: one 'Wolf Den' row shown, Create said 'Pick a target.'."""
    eng, post = _qc_engine()
    try:
        castle = _castle(eng)
        lair = GoblinCamp(int(castle.grid_x) + 14, int(castle.grid_y) + 6)
        eng.buildings.append(lair)
        qcp = _qc_open(eng, post)
        _qc_click(eng, qcp.type_rects["raid_lair"].center)
        assert len(qcp.target_rects) == 1
        assert qcp.target_index == 0
        assert _row_border(eng, qcp.target_rects[0]) == _GOLD_BORDER  # looks chosen AND is
        _qc_click(eng, qcp.confirm_rect.center)  # no row click
        assert qcp.feedback != "Pick a target."
        quests = eng.sim.quest_system.get_active_quests()
        assert len(quests) == 1 and quests[0].target is lair
    finally:
        pygame.quit()


def test_slay_defaults_first_enemy_and_type_switch_resets_to_first_row():
    eng, post = _qc_engine()
    try:
        qcp = _qc_open(eng, post)
        _qc_click(eng, qcp.type_rects["explore_far"].center)
        assert qcp.target_index == 0
        _qc_click(eng, qcp.target_rects[2].center)
        assert qcp.target_index == 2
        assert _row_border(eng, qcp.target_rects[2]) == _GOLD_BORDER
        assert _row_border(eng, qcp.target_rects[0]) != _GOLD_BORDER
        _qc_click(eng, qcp.type_rects["slay_enemy_type"].center)
        assert qcp.target_index == 0
        assert _row_border(eng, qcp.target_rects[0]) == _GOLD_BORDER
        _qc_click(eng, qcp.confirm_rect.center)
        quests = eng.sim.quest_system.get_active_quests()
        assert len(quests) == 1 and quests[0].quest_type == "slay_enemy_type"
        assert quests[0].target == "goblin"
    finally:
        pygame.quit()


def test_selection_follows_its_lair_when_the_list_changes():
    eng, post = _qc_engine()
    try:
        castle = _castle(eng)
        lair_a = GoblinCamp(int(castle.grid_x) + 14, int(castle.grid_y) + 6)
        lair_b = GoblinCamp(int(castle.grid_x) - 14, int(castle.grid_y) - 8)
        eng.buildings.extend([lair_a, lair_b])
        qcp = _qc_open(eng, post)
        _qc_click(eng, qcp.type_rects["raid_lair"].center)
        _qc_click(eng, qcp.target_rects[1].center)
        assert qcp.target_index == 1
        lair_a.hp = 0  # first row drops out of the list
        _qc_render(eng)
        assert len(qcp.target_rects) == 1
        assert qcp.target_index == 0  # same lair, new row
        assert _row_border(eng, qcp.target_rects[0]) == _GOLD_BORDER
        _qc_click(eng, qcp.confirm_rect.center)
        quests = eng.sim.quest_system.get_active_quests()
        assert len(quests) == 1 and quests[0].target is lair_b
    finally:
        pygame.quit()


def test_empty_candidate_list_selects_nothing_and_says_why():
    eng, post = _qc_engine()
    try:
        qcp = _qc_open(eng, post)
        _qc_click(eng, qcp.type_rects["raid_lair"].center)
        assert qcp.target_rects == []
        assert qcp.target_index is None
        _qc_click(eng, qcp.confirm_rect.center)
        assert qcp.feedback == "No discovered lairs yet — explore the map first."
        assert eng.sim.quest_system.get_active_quests() == []
    finally:
        pygame.quit()
