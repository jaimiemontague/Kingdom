from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import MagicMock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from config import GOTO_FLAG_COST, GOTO_FLAG_HOTKEY
from game.input_handler import InputHandler
from game.input_manager import InputEvent
from game.ui.command_bar import CommandBar
from game.ui.hud import HUD
from game.ui.theme import UITheme


def _closed_pause_menu() -> SimpleNamespace:
    return SimpleNamespace(visible=False)


def _hud_without_chat(**kwargs) -> SimpleNamespace:
    return SimpleNamespace(_chat_panel=None, **kwargs)


def _command_bar() -> CommandBar:
    pygame.init()
    theme = UITheme()
    return CommandBar(
        theme,
        frame_inner=(80, 80, 100),
        frame_outer=(20, 20, 25),
        frame_highlight=(107, 107, 132),
        button_tex_normal="",
        button_tex_hover="",
        button_tex_pressed="",
        button_slice_border=6,
    )


def test_command_bar_exposes_goto_flag_button() -> None:
    bar = _command_bar()
    surface = pygame.Surface((760, 96))

    bar.render(surface, pygame.Rect(0, 0, 760, 80), mouse_pos=(-1, -1))

    assert bar._button_actions == [
        "build_menu_toggle",
        "hire_hero",
        "place_bounty",
        "place_goto_flag",
    ]
    goto_button = bar._buttons[-1]
    assert goto_button.text == "Go-To"
    assert goto_button.hotkey == str(GOTO_FLAG_HOTKEY).upper()
    assert f"${GOTO_FLAG_COST}" in goto_button.tooltip
    assert bar.handle_click(goto_button.rect.center) == "place_goto_flag"


def test_hotkey_n_invokes_place_goto_flag_command() -> None:
    place_goto_flag = MagicMock()
    cmd = SimpleNamespace(
        hud=_hud_without_chat(),
        pause_menu=_closed_pause_menu(),
        paused=False,
        place_goto_flag=place_goto_flag,
        _command_mode=False,
        _command_buffer="",
    )

    InputHandler(cmd).handle_keydown(InputEvent(type="KEYDOWN", key=str(GOTO_FLAG_HOTKEY).lower()))

    place_goto_flag.assert_called_once_with()


def test_mouse_command_bar_action_invokes_place_goto_flag() -> None:
    place_goto_flag = MagicMock()
    hud = _hud_without_chat(
        handle_click=MagicMock(return_value="place_goto_flag"),
        handle_sidebar_split_pointer_down=MagicMock(return_value=False),
    )
    cmd = SimpleNamespace(
        hud=hud,
        pause_menu=_closed_pause_menu(),
        paused=False,
        get_game_state=MagicMock(return_value={}),
        place_goto_flag=place_goto_flag,
    )

    InputHandler(cmd).handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=(320, 240)))

    place_goto_flag.assert_called_once_with()


def test_hud_center_error_renders_and_auto_dismisses() -> None:
    pygame.init()
    hud = HUD(800, 600)
    surface = pygame.Surface((800, 600))
    surface.fill((0, 0, 0))

    hud.show_center_error("Go-To Flag needs visible ground.", duration_ms=2500)
    hud._render_center_error(surface)

    center_band = pygame.Rect(160, 220, 480, 160)
    assert any(
        tuple(surface.get_at((x, y))[:3]) != (0, 0, 0)
        for y in range(center_band.top, center_band.bottom)
        for x in range(center_band.left, center_band.right)
    )

    hud._center_error_until_ms = pygame.time.get_ticks() - 1
    surface.fill((0, 0, 0))
    hud._render_center_error(surface)

    assert hud._center_error_text == ""
    assert not any(
        tuple(surface.get_at((x, y))[:3]) != (0, 0, 0)
        for y in range(center_band.top, center_band.bottom)
        for x in range(center_band.left, center_band.right)
    )
