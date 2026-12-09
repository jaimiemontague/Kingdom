"""Bounty input is a paid map placement, with free arming and cancellation."""

from types import SimpleNamespace
from unittest.mock import Mock

import pygame
import pytest

from config import BOUNTY_REWARD_HIGH, BOUNTY_REWARD_LOW, BOUNTY_REWARD_MED
from game.engine import GameEngine
from game.game_commands import EngineCommandHub
from game.input_handler import InputHandler
from game.input_manager import InputEvent
from game.systems.bounty import BountySystem
from game.systems.economy import EconomySystem


def _engine(*, ursina=False, gold=1000):
    economy = EconomySystem()
    economy.player_gold = gold
    cursor = [400, 300]
    hud = SimpleNamespace(
        _chat_panel=None,
        add_message=Mock(),
        handle_click=Mock(return_value=None),
        virtual_pointer_in_hud_chrome=Mock(
            side_effect=lambda pos, surface, state: pos[0] < 230 or pos[1] < 80 or pos[1] >= 620
        ),
    )
    eng = SimpleNamespace(
        hud=hud,
        economy=economy,
        bounty_system=BountySystem(),
        event_bus=SimpleNamespace(emit=Mock()),
        audio_system=None,
        input_manager=SimpleNamespace(
            get_mouse_pos=lambda: tuple(cursor),
            get_key_mods=Mock(return_value={}),
        ),
        screen=pygame.Surface((1000, 700), pygame.SRCALPHA),
        world=SimpleNamespace(width=256, height=256),
        sim=SimpleNamespace(get_game_state=Mock(return_value={})),
        ai_controller=SimpleNamespace(llm_brain=None),
        building_menu=SimpleNamespace(selected_building=None),
        building_panel=SimpleNamespace(visible=False, deselect=Mock()),
        building_list_panel=SimpleNamespace(visible=False, close=Mock()),
        build_catalog_panel=SimpleNamespace(visible=False, close=Mock()),
        debug_panel=SimpleNamespace(visible=False),
        pause_menu=SimpleNamespace(visible=False, open=Mock()),
        paused=False,
        show_perf=False,
        selected_hero=None,
        selected_building=None,
        selected_peasant=None,
        selected_enemy=None,
        _command_mode=False,
        _command_buffer="",
        _ursina_viewer=ursina,
        _ursina_pointer_world_sim=None,
        camera_x=100,
        camera_y=200,
        zoom=2,
        buildings=[],
    )
    eng.building_menu.cancel_selection = lambda: setattr(eng.building_menu, "selected_building", None)
    eng.building_menu.select_building = lambda value: setattr(eng.building_menu, "selected_building", value)
    eng.screen_to_world = lambda x, y: (eng.camera_x + x / eng.zoom, eng.camera_y + y / eng.zoom)
    eng.pointer_world_xy = lambda pos: GameEngine.pointer_world_xy(eng, pos)
    eng.place_bounty = lambda **kwargs: GameEngine.place_bounty(eng, **kwargs)
    eng.get_game_state = lambda: GameEngine.get_game_state(eng)
    for target in ("hero", "tax_collector", "guard", "peasant", "enemy", "building"):
        setattr(eng, f"try_select_{target}", Mock(return_value=False))
    eng.input_handler = InputHandler(EngineCommandHub(eng))
    eng.test_cursor = cursor
    return eng


def _click(eng, pos, *, action=None, virtual_pos=None):
    eng.test_cursor[:] = virtual_pos if virtual_pos is not None else pos
    eng.hud.handle_click.return_value = action
    eng.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=pos))


def _arm(eng, mods=None):
    eng.input_manager.get_key_mods.return_value = mods or {}
    eng.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="b"))


def test_button_arm_cancel_and_rearm_are_free_and_export_ui_state():
    eng = _engine()
    eng.input_manager.get_key_mods.return_value = {"ctrl": True}
    _click(eng, (700, 650), action="place_bounty")

    state = eng.get_game_state()
    assert state["placing_bounty"] is True
    assert state["pending_bounty_reward"] == BOUNTY_REWARD_LOW
    assert eng.economy.player_gold == 1000
    assert not eng.bounty_system.bounties

    eng.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
    assert eng.get_game_state()["placing_bounty"] is False
    assert eng.get_game_state()["pending_bounty_reward"] is None
    eng.pause_menu.open.assert_not_called()
    assert not eng.economy.transaction_log

    _arm(eng)
    assert eng.input_handler.pending_bounty_reward == BOUNTY_REWARD_LOW
    assert eng.economy.player_gold == 1000


@pytest.mark.parametrize(
    "mods,reward",
    [({}, BOUNTY_REWARD_LOW), ({"shift": True}, BOUNTY_REWARD_MED), ({"ctrl": True}, BOUNTY_REWARD_HIGH)],
)
def test_keyboard_tiers_pay_once_at_clicked_location_after_modifiers_release(mods, reward):
    eng = _engine()
    _arm(eng, mods)
    assert eng.economy.player_gold == 1000
    eng.input_manager.get_key_mods.return_value = {}

    _click(eng, (600, 400))
    assert eng.economy.player_gold == 1000 - reward
    assert len(eng.bounty_system.bounties) == 1
    bounty = eng.bounty_system.bounties[0]
    assert (bounty.x, bounty.y, bounty.reward) == (400, 400, reward)
    assert eng.input_handler.pending_bounty_reward is None
    assert eng.economy.transaction_log == [{"type": "bounty_placed", "amount": reward}]
    eng.event_bus.emit.assert_called_once()

    _click(eng, (600, 400))
    assert len(eng.bounty_system.bounties) == 1
    assert eng.economy.player_gold == 1000 - reward


@pytest.mark.parametrize("pos", [(100, 300), (400, 40), (400, 650), (-1, 300), (1001, 300)])
def test_ui_padding_and_outside_window_never_spend(pos):
    eng = _engine()
    _arm(eng)
    _click(eng, pos)
    assert eng.economy.player_gold == 1000
    assert not eng.bounty_system.bounties
    assert eng.input_handler.pending_bounty_reward == BOUNTY_REWARD_LOW


def test_placement_hint_click_is_consumed_without_spending():
    eng = _engine()
    _arm(eng)
    _click(eng, (600, 500), action="placement_hint_click")
    assert not eng.economy.transaction_log
    assert eng.input_handler.pending_bounty_reward == BOUNTY_REWARD_LOW


def test_unaffordable_click_retains_mode_and_can_be_cancelled_for_free():
    eng = _engine(gold=BOUNTY_REWARD_LOW - 1)
    _arm(eng)
    _click(eng, (600, 400))
    assert not eng.bounty_system.bounties
    assert eng.economy.player_gold == BOUNTY_REWARD_LOW - 1
    assert eng.input_handler.pending_bounty_reward == BOUNTY_REWARD_LOW
    assert "Not enough gold" in eng.hud.add_message.call_args.args[0]
    eng.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
    assert eng.input_handler.pending_bounty_reward is None


def test_ursina_rejects_ui_fallback_and_uses_world_hit_not_virtual_pixel():
    eng = _engine(ursina=True)
    _arm(eng)
    _click(eng, (600, 400))
    assert not eng.economy.transaction_log

    eng._ursina_pointer_world_sim = (1234.5, 678.25)
    _click(eng, (100, 300))  # Stale world hit must not override current UI chrome.
    assert not eng.economy.transaction_log

    _click(eng, (600, 400))
    bounty = eng.bounty_system.bounties[0]
    assert (bounty.x, bounty.y) == (1234.5, 678.25)
    assert eng.economy.player_gold == 1000 - BOUNTY_REWARD_LOW


def test_building_and_bounty_placement_are_mutually_exclusive():
    eng = _engine(gold=10000)
    eng.building_menu.selected_building = "house"
    _arm(eng)
    assert eng.building_menu.selected_building is None
    assert eng.input_handler.select_building_for_placement("house") is True
    assert eng.building_menu.selected_building == "house"
    assert eng.input_handler.pending_bounty_reward is None
    assert not eng.economy.transaction_log


def test_ursina_map_coordinates_cannot_trigger_a_ui_button_while_placing():
    eng = _engine(ursina=True)
    _arm(eng)
    eng._ursina_pointer_world_sim = (1234.5, 678.25)
    eng.hud.handle_click.side_effect = lambda pos, state: "place_bounty" if pos == (50, 30) else None

    _click(eng, (50, 30), virtual_pos=(600, 400))

    assert len(eng.bounty_system.bounties) == 1
    assert eng.economy.player_gold == 1000 - BOUNTY_REWARD_LOW
    assert eng.input_handler.pending_bounty_reward is None
    assert eng.hud.handle_click.call_args.args[0] == (600, 400)


def test_ursina_floor_beyond_map_is_not_a_paid_placement():
    eng = _engine(ursina=True)
    _arm(eng)
    eng._ursina_pointer_world_sim = (-10, 300)

    _click(eng, (600, 400))

    assert not eng.economy.transaction_log
    assert eng.input_handler.pending_bounty_reward == BOUNTY_REWARD_LOW
