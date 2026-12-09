"""Chat panel clicks must not reach the world selection route."""

from types import SimpleNamespace
from unittest.mock import Mock

import pygame
import pytest

from game.input_handler import InputHandler
from game.input_manager import InputEvent
from game.ui.chat_panel import ChatPanel
from game.ursina_input_manager import ursina_text_to_input_event


def _chat_commands(*, paused=False, pinned=False):
    hero = SimpleNamespace(hero_id="chat_hero", conversation_history=[])
    chat = ChatPanel(SimpleNamespace(font_small=None))
    chat.start_conversation(hero)
    chat_rect = pygame.Rect(0, 100, 260, 300)
    hud = SimpleNamespace(
        _chat_panel=chat,
        _pin_slot=SimpleNamespace(hero_id=hero.hero_id if pinned else None),
        handle_click=Mock(side_effect=lambda pos, gs: chat.handle_click(pos, chat_rect)),
    )
    commands = SimpleNamespace(
        hud=hud,
        selected_hero=hero,
        selected_building=None,
        selected_enemy=None,
        selected_peasant=None,
        paused=paused,
        pause_menu=SimpleNamespace(visible=False),
        get_game_state=Mock(return_value={}),
        building_panel=SimpleNamespace(visible=False, deselect=Mock()),
        building_list_panel=SimpleNamespace(visible=False),
        build_catalog_panel=SimpleNamespace(visible=False),
        building_menu=SimpleNamespace(selected_building=None),
        debug_panel=SimpleNamespace(visible=False),
        show_perf=False,
        try_select_hero=Mock(return_value=False),
        try_select_tax_collector=Mock(return_value=False),
        try_select_guard=Mock(return_value=False),
        try_select_peasant=Mock(return_value=False),
        try_select_enemy=Mock(return_value=False),
        try_select_building=Mock(return_value=False),
        send_player_message=Mock(),
        try_hire_hero=Mock(),
    )
    return commands, chat, hero


@pytest.mark.parametrize("paused", [False, True])
@pytest.mark.parametrize("pinned", [False, True])
def test_chat_surface_click_preserves_selection_and_keyboard_delivery(paused, pinned):
    commands, chat, hero = _chat_commands(paused=paused, pinned=pinned)
    handler = InputHandler(commands)

    handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=(50, 250)))

    assert commands.selected_hero is hero
    assert chat.hero_target is hero
    assert commands.hud._pin_slot.hero_id == (hero.hero_id if pinned else None)
    commands.try_select_hero.assert_not_called()
    commands.building_panel.deselect.assert_not_called()
    if not paused:
        commands.hud.handle_click.assert_called_once()

    handler.handle_keydown(InputEvent(type="KEYDOWN", key="h"))
    assert chat._input_text == "h"
    commands.try_hire_hero.assert_not_called()
    handler.handle_keydown(InputEvent(type="KEYDOWN", key="enter"))
    commands.send_player_message.assert_called_once_with(hero, "h")


def test_empty_world_click_still_deselects_and_ends_chat():
    commands, chat, _ = _chat_commands()

    InputHandler(commands).handle_mousedown(
        InputEvent(type="MOUSEDOWN", button=1, pos=(500, 250))
    )

    commands.try_select_hero.assert_called_once_with((500, 250))
    commands.try_select_building.assert_called_once_with((500, 250))
    assert commands.selected_hero is None
    assert not chat.is_active()
    commands.building_panel.deselect.assert_called_once()


@pytest.mark.parametrize("paused", [False, True])
def test_ursina_text_preserves_case_unicode_space_and_punctuation(paused):
    commands, chat, hero = _chat_commands(paused=paused)
    handler = InputHandler(commands)

    for character in "Hi, héro!":
        event = ursina_text_to_input_event(character)
        assert event is not None
        handler.handle_keydown(event)

    assert chat._input_text == "Hi, héro!"
    commands.try_hire_hero.assert_not_called()
    handler.handle_keydown(InputEvent(type="KEYDOWN", key="backspace"))
    handler.handle_keydown(InputEvent(type="KEYDOWN", key="enter"))
    commands.send_player_message.assert_called_once_with(hero, "Hi, héro")


def test_ursina_text_reaches_existing_command_buffer():
    commands, _, _ = _chat_commands()
    commands._command_mode = True
    commands._command_buffer = ""
    handler = InputHandler(commands)

    for character in "Hello!":
        handler.handle_keydown(ursina_text_to_input_event(character))

    assert commands._command_buffer == "Hello!"
    commands.try_hire_hero.assert_not_called()


@pytest.mark.parametrize("text", ["", "\n", "\r", "\t", "\x08", "\x7f", "two"])
def test_ursina_text_ignores_control_keys_and_non_character_payloads(text):
    assert ursina_text_to_input_event(text) is None


def test_chat_input_debug_is_bounded_and_does_not_log_text(monkeypatch, capsys):
    from game.input import keyboard

    monkeypatch.setattr(keyboard, "_DEBUG_URSINA_INPUT", True)
    commands, _, _ = _chat_commands(paused=True)
    handler = InputHandler(commands)
    for _ in range(70):
        handler.handle_keydown(ursina_text_to_input_event("Z"))

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 64
    assert "stage=chat-consume raw=True key_len=0 paused=True before=0 after=1 sent=False" in lines[0]
    assert all("Z" not in line for line in lines)
