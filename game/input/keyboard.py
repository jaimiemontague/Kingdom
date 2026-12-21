"""Keyboard input — mechanical extraction of InputHandler.handle_keydown.

WK77 Round B-2e: ``handle_keydown`` moved verbatim from ``game/input_handler.py``
(WK69/WK75/WK76 pure-move pattern). Takes the live ``InputHandler`` as ``ih``; the
body is the original method body with ``self.`` rewritten to ``ih.``.
``game/input_handler.py`` keeps a 1-line delegating wrapper. Behavior is byte-identical.

The WK70 W2 build-hotkey reverse-map ``BUILD_HOTKEY_TO_TYPE`` lives on
``game/input_handler.py`` (single source) and is imported here for the hotkey branch.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pygame

from config import DEFAULT_SPEED_TIER, GOTO_FLAG_HOTKEY, ZOOM_STEP
from game.sim.timebase import get_time_multiplier, set_time_multiplier
from game.ui.micro_view_manager import ViewMode
from game.ui.speed_control import SPEED_TIERS

if TYPE_CHECKING:
    from game.input_handler import InputHandler


_DEBUG_URSINA_INPUT = os.environ.get("KINGDOM_URSINA_DEBUG_INPUT", "").strip() == "1"


def handle_keydown(ih: "InputHandler", event):
    """Handle keyboard input."""
    # WK70 W2 reverse hotkey map lives on input_handler (single source); lazy-import to
    # avoid a top-level game.input_handler import (no cycle — the wrapper imports us lazily).
    from game.input_handler import BUILD_HOTKEY_TO_TYPE
    c = ih.commands

    # WK160 item 5: while the session-outcome modal is up, the keyboard is
    # inert — Esc must NOT dismiss into a dead kingdom (Restart/Quit clicks
    # only). F12 screenshots stay available for capture evidence.
    _eng = getattr(c, "_engine", c)  # EngineCommandHub stores the live engine
    _dm = getattr(_eng, "defeat_modal", None)
    # `is True`: modal visibility is a real bool; duck-typed/Mock command
    # fixtures (which return truthy auto-attributes) must not trip the gate.
    if _dm is not None and getattr(_dm, "visible", False) is True:
        if event.key == 'f12':
            c.capture_screenshot()
        return

    # W10 welcome card: modal keyboard path (1/2/3 pick, Enter begins); it
    # consumes everything else so hotkeys can't act on an unstarted session.
    _wc = getattr(_eng, "welcome_card", None)
    if _wc is not None and getattr(_wc, "visible", False) is True:
        if event.key == 'f12':
            c.capture_screenshot()
            return
        _wc.handle_key(event.key)
        return

    editor = getattr(getattr(_eng, "hud", None), "wall_editor", None)
    if getattr(editor, "visible", False) is True:
        if event.key in ("esc", "escape"):
            editor.close()
        elif event.key == "f12":
            c.capture_screenshot()
        return

    # wk173 U2c: Esc precedence, topmost first — a confirm overlay's Cancel,
    # then the open pause menu (its own key: resume), then an ARMED placement
    # (bounty or building: Esc cancels it, free, and does NOT open the menu).
    # Only when nothing is armed does Esc fall through to the panel chain and
    # finally open the pause menu.
    interior = getattr(getattr(_eng, "hud", None), "building_interior_overlay", None)
    if event.key in ("esc", "escape"):
        _dco = getattr(getattr(_eng, "hud", None), "demolish_confirm_overlay", None)
        if _dco is not None and getattr(_dco, "visible", False) is True:
            _dco.hide()
            return
        _pm = getattr(c, "pause_menu", None)
        if _pm is not None and getattr(_pm, "visible", False) is True:
            _pm.close()
            c.paused = False
            return
        if getattr(interior, "visible", False) is True:
            if getattr(interior, "chat", None) is not None:
                interior.close_chat()
            else:
                c.apply_hud_pin_action("close_building_interior_unpause")
            return
        if ih.cancel_bounty_placement():
            return
        _bm = getattr(c, "building_menu", None)
        _armed = getattr(_bm, "selected_building", None)
        if isinstance(_armed, str) and _armed:
            _bm.cancel_selection()
            return

    if getattr(interior, "visible", False) is True and getattr(interior, "chat", None) is not None:
        if event.key in ("enter", "return", "keypad enter") or getattr(
            getattr(event, "raw_event", None), "key", None
        ) in (pygame.K_RETURN, pygame.K_KP_ENTER):
            interior.chat.submit(c)
            return
        if event.key == "f12":
            c.capture_screenshot()
            return
        if not interior.chat.available:
            return

    # --- Universal command mode input (Enter to open, typed text captured) ---
    if getattr(c, '_command_mode', False):
        # Command mode active: consume all keystrokes for typing
        if event.key in ('enter', '13'):
            cmd = getattr(c, '_command_buffer', '')
            if cmd:
                c.process_command(cmd)
            c._command_mode = False
            c._command_buffer = ''
            return
        elif event.key == 'esc':
            c._command_mode = False
            c._command_buffer = ''
            return
        elif event.key in ('backspace', '8'):
            c._command_buffer = c._command_buffer[:-1]
            return
        else:
            # Try to extract the typed character from the raw pygame event
            raw = getattr(event, 'raw_event', None)
            ch = None
            if raw is not None:
                ch = getattr(raw, 'unicode', None)
            if ch and ch.isprintable():
                c._command_buffer += ch
            elif event.key and len(event.key) == 1 and event.key.isprintable():
                c._command_buffer += event.key
            return

    # ESC menu takes priority
    if event.key == 'esc':
        # WK135: the hero inventory window closes first.
        _inv = getattr(getattr(c, "hud", None), "inventory_panel", None)
        if _inv is not None and getattr(_inv, "visible", False):
            _inv.close()
            return

        # WK159: the Royal Decrees panel closes next.
        _dp = getattr(getattr(c, "hud", None), "decree_panel", None)
        if _dp is not None and getattr(_dp, "visible", False):
            _dp.close()
            return

        # WK166: the Quest Journal closes next.
        _qj = getattr(getattr(c, "hud", None), "quest_journal", None)
        if _qj is not None and getattr(_qj, "visible", False):
            _qj.close()
            return

        # WK126-T9: the quest-create modal (Herald's Post) closes first.
        _bp = getattr(c, "building_panel", None)
        _qcp = getattr(_bp, "quest_create_panel", None) if _bp is not None else None
        if _qcp is not None and getattr(_qcp, "visible", False):
            _qcp.close()
            return

        from game.ui.micro_view_manager import ViewMode
        micro_view = getattr(c, "micro_view", None)
        mode = getattr(micro_view, "mode", None) if micro_view else None

        # wk18: If in HERO_FOCUS, exit chat then hero focus (same order as _clear_hero_selection)
        if mode == ViewMode.HERO_FOCUS:
            chat_panel = getattr(c.hud, "_chat_panel", None)
            if chat_panel is not None and getattr(chat_panel, "is_active", lambda: False)():
                chat_panel.end_conversation()
            if micro_view:
                micro_view.exit_hero_focus()
            return

        # wk14: close chat first if active
        chat_panel = getattr(c.hud, "_chat_panel", None)
        if chat_panel is not None and getattr(chat_panel, "is_active", lambda: False)():
            chat_panel.end_conversation()
            return
        # wk13/wk14: exit interior or quest view (before opening pause menu)
        micro_view = getattr(c, "micro_view", None)
        mode = getattr(micro_view, "mode", None) if micro_view else None
        if micro_view is not None and mode == ViewMode.INTERIOR:
            if getattr(c, "audio_system", None) is not None:
                c.audio_system.stop_interior_ambient()
            micro_view.exit_interior()
            return
        if micro_view is not None and mode == ViewMode.QUEST:
            micro_view.exit_quest()
            return
        if c.pause_menu.visible:
            # Close menu (resume game)
            c.pause_menu.close()
            c.paused = False
        else:
            # Open menu (pause game)
            c.pause_menu.open()
            c.paused = True
            # Also close building panels when opening menu
            if c.building_list_panel.visible:
                c.building_list_panel.close()
                c.building_menu.cancel_selection()
            if c.building_menu.selected_building:
                c.building_menu.cancel_selection()
        return  # Consume ESC when menu is involved

    # wk14: when chat is active, consume ALL keystrokes (typing, Enter, etc.)
    # Must run before pause/menu checks so chat works even at low speed tiers.
    # Ursina queues InputEvent(KEYDOWN) without pygame raw_event — use generic key path.
    chat_panel = getattr(c.hud, "_chat_panel", None)
    if chat_panel is not None and getattr(chat_panel, "is_active", lambda: False)():
        trace_input = _DEBUG_URSINA_INPUT and getattr(ih, "_debug_chat_input_count", 0) < 64
        input_length_before = len(getattr(chat_panel, "_input_text", "")) if trace_input else 0
        result = None
        if event.raw_event:
            result = chat_panel.handle_keydown(event.raw_event)
        else:
            mods = (
                c.input_manager.get_key_mods()
                if getattr(c, "input_manager", None)
                else {}
            )
            result = chat_panel.handle_generic_keydown(event.key, mods)
        if result == "send_message":
            text = getattr(chat_panel, "get_pending_message", lambda: "")()
            if text and getattr(chat_panel, "hero_target", None) is not None:
                c.send_player_message(chat_panel.hero_target, text)
        elif result == "end_conversation":
            chat_panel.end_conversation()
        if trace_input:
            ih._debug_chat_input_count = getattr(ih, "_debug_chat_input_count", 0) + 1
            print(
                f"[input-debug] stage=chat-consume raw={bool(event.raw_event)} "
                f"key_len={len(event.key or '')} paused={bool(c.paused)} "
                f"before={input_length_before} after={len(getattr(chat_panel, '_input_text', ''))} "
                f"sent={result == 'send_message'}",
                flush=True,
            )
        return

    # Block world input when menu is open
    if c.pause_menu.visible:
        return

    # wk173 U2d: any other blocking modal (demolish confirm, memorial card,
    # building interior, ...) owns the keyboard too — gameplay and camera
    # hotkeys are inert; only screenshots stay available.
    from game.input.modal_state import blocking_modal_open
    if blocking_modal_open(_eng):
        if event.key == 'f12':
            c.capture_screenshot()
        return

    # Block world camera/zoom input while paused (even if menu not visible).
    if c.paused:
        return

    # Enter key opens universal command mode (when no chat panel is active)
    if event.key in ('enter', '13'):
        c._command_mode = True
        c._command_buffer = ''
        return

    if event.key == 'tab':
        # Toggle right-side panel
        if hasattr(c.hud, "toggle_right_panel"):
            c.hud.toggle_right_panel()
        return

    if event.key == str(GOTO_FLAG_HOTKEY).lower():
        c.place_goto_flag()
        return

    # WK70 W2: build hotkeys (1-8 + t + u) via the derived reverse-map (was an if/elif
    # chain). Keys are lowercased to match event.key; see BUILD_HOTKEY_TO_TYPE above.
    # WK114 Round B: the 8 WK34 "zombie" building types (gnome_hovel/elven_bungalow/
    # dwarven_settlement/ballista_tower/wizard_tower/fairgrounds/library/royal_gardens)
    # were deleted; their old hotkeys (G/E/V/Y/O/F/I/R) are now free.
    elif event.key in BUILD_HOTKEY_TO_TYPE:
        ih.select_building_for_placement(BUILD_HOTKEY_TO_TYPE[event.key])

    elif event.key == 'h':
        # Hire a hero
        c.try_hire_hero()

    elif event.key == 'i':
        # WK135: toggle the inventory window for the selected hero.
        # 'i' is free — WK114 Round B deleted the zombie building types whose
        # hotkeys included I (library), so BUILD_HOTKEY_TO_TYPE no longer has it.
        inv = getattr(c.hud, "inventory_panel", None)
        if inv is not None:
            if getattr(inv, "visible", False):
                inv.close()
            else:
                hero = getattr(c, "selected_hero", None)
                if hero is not None and hasattr(hero, "backpack"):
                    inv.open(hero)

    elif event.key == 'c':
        # WK159: toggle the Royal Decrees panel (C, registered in F3/help).
        dp = getattr(c.hud, "decree_panel", None)
        if dp is not None:
            dp.toggle()

    elif event.key == 'j':
        # WK166: toggle the Quest Journal (registered in the F3 help overlay).
        qj = getattr(c.hud, "quest_journal", None)
        if qj is not None:
            qj.toggle()

    elif event.key == 'space':
        # Center view on castle and reset to starting zoom
        c.center_on_castle(reset_zoom=True)

    elif event.key == 'f1':
        # Toggle debug panel
        c.debug_panel.toggle()
    elif event.key == 'f2':
        # Toggle perf overlay
        c.show_perf = not c.show_perf
    elif event.key == 'f3':
        # Toggle HUD help/controls overlay
        if hasattr(c.hud, "toggle_help"):
            c.hud.toggle_help()
    elif event.key == 'f4':
        # WK18: Toggle Dev Tools overlay (AI/LLM log)
        if hasattr(c, "dev_tools_panel") and hasattr(c.dev_tools_panel, "toggle"):
            c.dev_tools_panel.toggle()

    elif event.key in ('f6', 'f7'):
        # wk175 raid-intensity dial (gameplay-testing knob): F6 down, F7 up.
        _sim = getattr(_eng, "sim", None)
        _ls = getattr(_sim, "lair_system", None) or getattr(_eng, "lair_system", None)
        if _ls is not None and callable(getattr(_ls, "step_raid_dial", None)):
            _ls.step_raid_dial(1 if event.key == 'f7' else -1)
            _hud = getattr(c, "hud", None)
            if _hud is not None and hasattr(_hud, "add_message"):
                # The dial reads relative to the difficulty's tuned default (x1).
                _hud.add_message(
                    f"Raid intensity x{_ls.raid_dial:g}  (F6 less / F7 more)",
                    (255, 150, 80),
                )

    elif event.key == 'f12':
        # Manual screenshot capture
        c.capture_screenshot()

    elif event.key == 'b':
        ih.arm_bounty_placement()

    elif event.key == 'p':
        # Use potion for selected hero
        if c.selected_hero and getattr(c.selected_hero, "is_alive", False) and hasattr(c.selected_hero, "use_potion"):
            if c.selected_hero.use_potion():
                c.hud.add_message(f"{c.selected_hero.name} used a potion!", (100, 255, 100))

    # Zoom controls (+/- and keypad)
    elif event.key in ('=', '+'):
        c.zoom_by(ZOOM_STEP)
    elif event.key in ('-',):
        c.zoom_by(1.0 / ZOOM_STEP)

    # Speed controls (wk12 Chronos): [ slower, ] faster, ` pause toggle
    elif event.key == '`':
        current = get_time_multiplier()
        if current <= 0.0:
            before = getattr(c, "_speed_before_pause", None) or DEFAULT_SPEED_TIER
            set_time_multiplier(before)
        else:
            c._speed_before_pause = current
            set_time_multiplier(0.0)
    elif event.key == '[':
        current = get_time_multiplier()
        idx = next((i for i, m in enumerate(SPEED_TIERS) if abs(m - current) < 0.01), 0)
        idx = max(0, idx - 1)
        set_time_multiplier(SPEED_TIERS[idx])
    elif event.key == ']':
        current = get_time_multiplier()
        idx = next((i for i, m in enumerate(SPEED_TIERS) if abs(m - current) < 0.01), len(SPEED_TIERS) - 1)
        idx = min(len(SPEED_TIERS) - 1, idx + 1)
        set_time_multiplier(SPEED_TIERS[idx])
