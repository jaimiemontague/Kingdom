"""Mouse input — mechanical extraction of InputHandler.handle_mousedown / handle_mousemove.

WK77 Round B-2e: ``handle_mousedown`` and ``handle_mousemove`` moved verbatim from
``game/input_handler.py`` (WK69/WK75/WK76 pure-move pattern). Each takes the live
``InputHandler`` as ``ih``; the body is the original method body with ``self.``
rewritten to ``ih.`` (``self.commands`` -> ``ih.commands``,
``self._clear_hero_selection()`` -> ``ih._clear_hero_selection()``,
``self.select_building_for_placement`` -> ``ih.select_building_for_placement``).
``game/input_handler.py`` keeps 1-line delegating wrappers. Behavior is byte-identical.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from config import BOUNTY_REWARD_LOW, ZOOM_STEP
from game.ui.micro_view_manager import ViewMode

if TYPE_CHECKING:
    from game.input_handler import InputHandler


def _ursina_unit_pick_pos(c, fallback):
    """Virtual HUD pixel under the pointer — the space the Ursina unit pick uses.

    In the Ursina viewer a WORLD click's ``event.pos`` is the floor-ray hit
    re-expressed as pygame-camera coords ``((wx_sim - camera_x) * zoom, ...)``
    (``ursina_app_input._engine_screen_pos_for_pointer``) — right for the
    world-rect building fallback, but NOT the virtual HUD pixel space that
    ``ursina_pick.pick_unit_at_screen`` projects displayed sprites into (the
    same space ``hover_query`` is fed). Falls back to ``fallback`` when the
    input manager cannot supply a pointer (duck-typed fixtures).
    """
    try:
        pos = c.input_manager.get_mouse_pos()
        return (int(pos[0]), int(pos[1]))
    except Exception:
        return fallback


def handle_mousedown(ih: "InputHandler", event):
    """Handle mouse clicks."""
    c = ih.commands

    # WK160 item 5: the session-outcome modal is topmost and consumes ALL
    # clicks while visible — Restart/Quit are the only actions (checked before
    # the pause menu, which can sit beneath it). Restart is queued and applied
    # at the frame-safe point in lifecycle.tick_simulation.
    _eng = getattr(c, "_engine", c)  # EngineCommandHub stores the live engine
    _dm = getattr(_eng, "defeat_modal", None)
    # `is True`: modal visibility is a real bool; duck-typed/Mock command
    # fixtures (which return truthy auto-attributes) must not trip the gate.
    if _dm is not None and getattr(_dm, "visible", False) is True:
        if event.button == 1:
            _dm_action = _dm.handle_click(event.pos)
            if _dm_action == "restart":
                _restart = getattr(_eng, "request_restart", None)
                if callable(_restart):
                    _restart()
            elif _dm_action == "quit":
                c.running = False
        return

    # W10 welcome card (wired with the WK160 modal stack): modal while visible
    # — difficulty pills / Begin consume the click; nothing leaks to the world.
    _wc = getattr(_eng, "welcome_card", None)
    if _wc is not None and getattr(_wc, "visible", False) is True:
        if event.button == 1:
            _wc.handle_click(event.pos)
        return

    # Menu input handling (takes priority)
    if c.pause_menu.visible:
        if event.button == 1:  # Left click
            action = c.pause_menu.handle_click(event.pos)
            if action == "resume":
                c.pause_menu.close()
                c.paused = False
            elif action == "quit":
                c.running = False
            elif action and action.startswith("graphics_select_"):
                # Graphics page selection (already handled in PauseMenu.handle_click)
                pass
            elif action == "audio_slider_drag":
                # Audio slider drag (already handled in PauseMenu.handle_mousemove)
                pass
        return  # Consume all input when menu is open

    editor = getattr(c.hud, "wall_editor", None)
    if getattr(editor, "visible", False) is True:
        if event.button == 1:
            editor.click(event.pos)
        return

    # While paused (without menu), allow only modal overlays (memorial / building interior) LMB,
    # plus LMB that lands inside a visible building panel so its buttons (Enter/Demolish/Hire/
    # research/etc.) still work when paused for a non-modal reason (e.g. speed-control pause).
    # WK68 H1: world-selection clicks stay blocked — the building panel consumes (returns True
    # for) any click inside its bounds before world pick is reached, so only panel-area clicks
    # pass through here.
    if c.paused and not c.pause_menu.visible:
        mc = getattr(c.hud, "memorial_card", None)
        bio = getattr(c.hud, "building_interior_overlay", None)
        mem_vis = mc is not None and getattr(mc, "visible", False)
        bio_vis = bio is not None and getattr(bio, "visible", False)
        bp = getattr(c, "building_panel", None)
        panel_hit = False
        if event.button == 1 and bp is not None and getattr(bp, "visible", False):
            panel_rect = pygame.Rect(
                int(getattr(bp, "panel_x", 0)),
                int(getattr(bp, "panel_y", 0)),
                int(getattr(bp, "panel_width", 0)),
                int(getattr(bp, "panel_height", 0)),
            )
            panel_hit = panel_rect.collidepoint(event.pos)
        if event.button != 1 or not (mem_vis or bio_vis or panel_hit):
            return

    _cp = getattr(c.hud, "_chat_panel", None)
    _chat_on = _cp is not None and getattr(_cp, "is_active", lambda: False)()

    # Mouse wheel zoom (older pygame uses buttons 4/5)
    if event.button == 4:
        if not _chat_on:
            c.zoom_by(ZOOM_STEP)
        return
    if event.button == 5:
        if not _chat_on:
            c.zoom_by(1.0 / ZOOM_STEP)
        return

    if event.button == 1:  # Left click
        # UI clicks should consume input before world selection.
        ui_pos = event.pos
        if getattr(c, "_ursina_viewer", False) is True and (
            ih.pending_bounty_reward is not None or getattr(c.building_panel, "visible", False) is True
        ):
            # A projected floor hit may overlap a purchase button at some
            # zooms. Only the actual HUD pointer can activate the panel.
            ui_pos = _ursina_unit_pick_pos(c, event.pos)
        action = None
        try:
            gs = c.get_game_state()
            if hasattr(c.hud, "handle_sidebar_split_pointer_down"):
                down_fn = c.hud.handle_sidebar_split_pointer_down
                if down_fn(ui_pos, gs) is True:
                    return
            if hasattr(c.hud, "handle_click"):
                action = c.hud.handle_click(ui_pos, gs)
                if action == "quit":
                    c.running = False
                    return
                if action == "close_selection":
                    ih._clear_hero_selection()
                    c.building_panel.deselect()
                    c.selected_building = None
                    c.selected_peasant = None
                    c.selected_enemy = None
                    return
                if action in ("pin_hero", "unpin_hero", "recall_pinned_hero"):
                    if hasattr(c, "apply_hud_pin_action"):
                        c.apply_hud_pin_action(action)
                    return
                if action in (
                    "open_memorial",
                    "close_memorial_unpause",
                    "expand_watch_card",
                    "open_building_interior",
                    "close_building_interior_unpause",
                    "confirm_demolish",
                ):
                    if hasattr(c, "apply_hud_pin_action"):
                        c.apply_hud_pin_action(action)
                    return
                if action == "watch_card_chevron_toggle":
                    return
                if action == "sidebar_split_drag":
                    return
                if action in ("chat_band_close", "chat_band_open", "chat_panel_click", "placement_hint_click"):
                    return
                # WK135: inventory window — modal click consumed / open request.
                if action in ("inventory_click", "interior_click"):
                    return
                if action == "quest_tracker_click":
                    return
                # WK166: Quest Journal modal consumed the click.
                if action == "quest_journal_click":
                    return
                if isinstance(action, dict) and action.get("type") == "open_inventory":
                    hero = action.get("hero")
                    inv = getattr(c.hud, "inventory_panel", None)
                    if inv is not None and hero is not None:
                        inv.open(hero)
                    return
                if isinstance(action, dict) and action.get("type") == "select_hero_at_world":
                    c.try_select_hero_at_world(float(action.get("wx", 0.0)), float(action.get("wy", 0.0)))
                    return
                if action == "exit_interior":
                    if getattr(c, "micro_view", None) is not None:
                        if getattr(c, "audio_system", None) is not None:
                            c.audio_system.stop_interior_ambient()
                        c.micro_view.exit_interior()
                    return
                if action == "exit_quest":
                    if getattr(c, "micro_view", None) is not None:
                        c.micro_view.exit_quest()
                    return
                if isinstance(action, dict) and action.get("type") == "send_guild_chat":
                    c.hud.building_interior_overlay.chat.submit(c)
                    return
                if isinstance(action, dict) and action.get("type") == "start_conversation":
                    hero = action.get("hero")
                    if hero is not None:
                        interior = getattr(c.hud, "building_interior_overlay", None)
                        if getattr(interior, "visible", False) is True:
                            if interior.talk_to(hero, c.hud._chat_panel, gs.get("llm_available", True)):
                                return
                            c.apply_hud_pin_action("close_building_interior_unpause")
                        c.selected_hero = hero
                        c.building_panel.deselect()
                        c.selected_building = None
                        # WK61-R4-BUG-007: Chat opens conversation only — never pin.
                        # If this hero is already pinned, expand the watch-card chat band.
                        hid = str(getattr(hero, "hero_id", "") or "").strip()
                        pin_slot = getattr(c.hud, "_pin_slot", None)
                        if hid and pin_slot is not None and pin_slot.hero_id == hid:
                            c.hud._watch_card_expanded = True
                            c.hud._chat_visible = True
                    chat_panel = getattr(c.hud, "_chat_panel", None)
                    if chat_panel is not None and hero is not None:
                        chat_panel.start_conversation(hero)
                    return
                if isinstance(action, dict) and action.get("type") == "select_hero":
                    hero = action.get("hero")
                    if hero is not None:
                        c.selected_hero = hero
                        c.selected_building = None
                    return
                if action == "end_conversation":
                    ih._clear_hero_selection()
                    return
                if action == "build_menu_toggle":
                    # Open Build Catalog (centered grid) — same UI as castle "Build Buildings"
                    if c.build_catalog_panel.visible:
                        c.build_catalog_panel.close()
                    else:
                        c.build_catalog_panel.open()
                    return
                if action == "hire_hero":
                    c.try_hire_hero()
                    return
                if action == "place_bounty":
                    ih.arm_bounty_placement(BOUNTY_REWARD_LOW)
                    return
                if action == "place_goto_flag":
                    c.place_goto_flag()
                    return
                # WK160 alert pack: castle-alarm chip / boss bar / radar ping
                # clicks center the camera. Only reached when no HUD element
                # consumed the click (action is None keeps every existing
                # route byte-identical).
                if action is None:
                    _alert_pack = getattr(_eng, "alert_pack", None)
                    if _alert_pack is not None and _alert_pack.handle_click(ui_pos, gs):
                        return
        except Exception:
            pass

        try:
            mc = getattr(c.hud, "memorial_card", None)
            bio = getattr(c.hud, "building_interior_overlay", None)
            if mc is not None and getattr(mc, "visible", False):
                return
            if bio is not None and getattr(bio, "visible", False):
                return
        except Exception:
            pass

        # WK7 (partial): drag-to-windowed — top-bar click drops to windowed without touching SDL2.
        # (Live window-drag via pygame._sdl2 after switch caused immediate crashes on Windows.)
        try:
            display_mode = str(getattr(c, "display_mode", "windowed") or "windowed").strip().lower()
            if (not action) and display_mode in ("borderless", "fullscreen"):
                x, y = int(ui_pos[0]), int(ui_pos[1])
                if y <= 40:
                    quit_rect = getattr(c.hud, "quit_rect", None)
                    if not (quit_rect and quit_rect.collidepoint((x, y))):
                        c.request_display_settings("windowed", getattr(c, "window_size", None))
                        return
        except Exception:
            pass

        # Debug panel close/consume
        try:
            if getattr(c.debug_panel, "visible", False) and hasattr(c.debug_panel, "handle_click"):
                if c.debug_panel.handle_click(ui_pos):
                    return
        except Exception:
            pass

        # Perf overlay close/consume
        try:
            if c.show_perf and hasattr(c, "_perf_close_rect") and c._perf_close_rect and c._perf_close_rect.collidepoint(ui_pos):
                c.show_perf = False
                return
        except Exception:
            pass

        # Check if clicking on building list panel first (if visible)
        if c.building_list_panel.visible:
            result = c.building_list_panel.handle_click(ui_pos, c.economy, c.buildings)
            if result:  # Building type string
                ih.select_building_for_placement(result)
                return
            # Click outside panel - close it
            c.building_list_panel.close()
            return

        # Check if clicking on build catalog panel (castle-driven)
        if c.build_catalog_panel.visible:
            building_type = c.build_catalog_panel.handle_click(ui_pos, c.economy, c.buildings)
            if building_type:
                ih.select_building_for_placement(building_type)
                return
            # Click outside catalog - close it
            c.build_catalog_panel.close()
            return

        # wk13/wk14: left-click on world map while in interior or quest view → exit that view, then continue
        gs = c.get_game_state()
        micro_view = getattr(c, "micro_view", None)
        right_panel_rect = gs.get("right_panel_rect")
        mode = getattr(micro_view, "mode", None) if micro_view else None
        if (
            micro_view is not None
            and right_panel_rect is not None
            and not right_panel_rect.collidepoint(ui_pos)
        ):
            if mode == ViewMode.INTERIOR:
                if getattr(c, "audio_system", None) is not None:
                    c.audio_system.stop_interior_ambient()
                micro_view.exit_interior()
            elif mode == ViewMode.QUEST:
                micro_view.exit_quest()
            # Ensure chat is exited if we close the interior/quest view by clicking out
            chat_panel = getattr(c.hud, "_chat_panel", None)
            if chat_panel is not None:
                chat_panel.end_conversation()

        # Check if clicking on building panel
        if c.building_panel.visible:
            result = c.building_panel.handle_click(ui_pos, c.economy, c.get_game_state())
            if not c.building_panel.visible:
                c.selected_building = None  # the panel's X also drops the world selection
            if isinstance(result, dict) and result.get("type") == "wall_action":
                c.building_panel.walls.activate(_eng, result["action"])
                return
            if isinstance(result, dict) and result.get("type") == "open_build_catalog":
                # Open build catalog from castle
                c.build_catalog_panel.open()
                return
            elif isinstance(result, dict) and result.get("type") == "demolish_building":
                building = result.get("building")
                if building and building in c.buildings and building.building_type != "castle":
                    dco = getattr(c.hud, "demolish_confirm_overlay", None)
                    if dco is not None:
                        dco.show(building)
                return
            elif isinstance(result, dict) and result.get("type") == "enter_building":
                building = result.get("building")
                bio = getattr(c.hud, "building_interior_overlay", None)
                if bio is not None and building is not None:
                    bio.show(building, engine=_eng)
                    if hasattr(c, "apply_hud_pin_action"):
                        c.apply_hud_pin_action("open_building_interior")
                return
            elif isinstance(result, dict) and result.get("type") == "hire_hero":
                building = result.get("building")
                if building is not None:
                    c.selected_building = building  # target THIS guild
                c.try_hire_hero()
                return
            elif result:  # Other panel clicks (True)
                return

        if ih.pending_bounty_reward is not None:
            if getattr(c.hud, "_left_split_drag_kind", None) is None:
                # WK159: pass the HUD's armed preview as the stale-target expectation so a
                # target destroyed between preview and click is a no-charge failure.
                probe = getattr(c.hud, "last_bounty_probe", None) or {}
                _ex = getattr(c, "place_bounty_ex", None)
                if callable(_ex):
                    res = _ex(
                        screen_pos=event.pos,
                        reward=ih.pending_bounty_reward,
                        expected_kind={"attack": "attack_lair", "defend": "defend_building"}.get(
                            probe.get("kind"), "explore"
                        ),
                        expected_target_id=probe.get("target_id") or None,
                    )
                    placed = bool(res.get("ok")) if isinstance(res, dict) else bool(res)
                else:
                    placed = c.place_bounty(screen_pos=event.pos, reward=ih.pending_bounty_reward)
                if placed:
                    ih.cancel_bounty_placement()
            return
        if c.building_menu.selected_building:
            # wk173 U2b: in the 3D viewer only a click whose ray hit the MAP is a
            # placement attempt. A click on non-button HUD chrome (speed widget,
            # a toast, a panel background) used to fall through here and place
            # at a tile derived from the 2D camera math — an unrelated spot.
            if getattr(c, "_ursina_viewer", False) is True and getattr(
                c, "_ursina_pointer_world_sim", None
            ) is None:
                return
            # Try to place building
            pos = c.building_menu.get_placement()
            if pos:
                c.place_building(pos[0], pos[1])
            else:
                # wk173 U2b: an invalid spot used to fail silently with the
                # placement still armed — say why; stay armed for another try.
                from game.input import placement
                placement.report_blocked_placement(ih)
        elif getattr(c.hud, "_left_split_drag_kind", None) is not None:
            # WK61-R11 BUG-005: block world pick/placement while sidebar split drag is active.
            return
        else:
            if getattr(getattr(_eng, "world", None), "fortifications", None):
                from game.ui.wall_planner import inspect_section
                if inspect_section(_eng, event.pos):
                    return
            # WK61-R4-BUG-002: Ursina screen-space pick before floor-ray distance checks.
            # WK156: in the Ursina viewer the screen pick is AUTHORITATIVE for
            # actors — the old world-distance fallbacks (try_select_hero/guard/
            # peasant/enemy) could select fog-hidden or interior actors that the
            # displayed-pose pick correctly rejected. Buildings keep their
            # world-rect fallback, and a miss still clears the selection; the
            # watch-card/world-coordinate actions (select_hero_at_world) are a
            # separate HUD path and are unaffected.
            # Hero click-select regression fix: the screen pick gets the VIRTUAL
            # pointer pixel, not event.pos (projected sim coords for world
            # clicks — every unit pick missed once WK156 dropped the
            # world-distance fallbacks that used to mask the mismatch).
            if getattr(c, "_ursina_viewer", False):
                if c.try_ursina_select_unit_at_screen(_ursina_unit_pick_pos(c, event.pos)):
                    c.building_panel.deselect()
                    c.selected_building = None
                elif c.try_select_building(event.pos):
                    ih._clear_hero_selection()
                    c.selected_peasant = None
                else:
                    # Clicked on empty space
                    ih._clear_hero_selection()
                    c.building_panel.deselect()
                    c.selected_building = None
                    c.selected_peasant = None
                    c.selected_enemy = None
            elif c.try_select_hero(event.pos):
                c.building_panel.deselect()
                c.selected_building = None
                c.selected_peasant = None
            elif c.try_select_tax_collector(event.pos):
                c.building_panel.deselect()
                c.selected_building = None
                c.selected_peasant = None
            elif c.try_select_guard(event.pos):
                c.building_panel.deselect()
                c.selected_building = None
                c.selected_peasant = None
            elif c.try_select_peasant(event.pos):
                ih._clear_hero_selection()
            elif c.try_select_enemy(event.pos):
                ih._clear_hero_selection()
                c.building_panel.deselect()
            elif c.try_select_building(event.pos):
                ih._clear_hero_selection()
                c.selected_peasant = None
            else:
                # Clicked on empty space
                ih._clear_hero_selection()
                c.building_panel.deselect()
                c.selected_building = None
                c.selected_peasant = None
                c.selected_enemy = None

    elif event.button == 3:  # Right click
        # Indirect-control game: no direct hero commands.
        pass


def handle_mousemove(ih: "InputHandler", event):
    """Handle mouse movement."""
    c = ih.commands
    try:
        c._last_ui_cursor_pos = (int(event.pos[0]), int(event.pos[1]))
    except Exception:
        pass

    editor = getattr(c.hud, "wall_editor", None)
    if getattr(editor, "visible", False) is True:
        buttons = getattr(event, "buttons", None) or getattr(getattr(event, "raw_event", None), "buttons", None)
        editor.move(event.pos, bool(buttons and buttons[0]))
        return

    # Menu slider dragging (only while LMB held — matches pygame.buttons / Ursina mouse.left)
    if c.pause_menu.visible:
        lmb_held = True
        if getattr(event, "buttons", None) is not None:
            lmb_held = bool(event.buttons[0])
        elif getattr(event, "raw_event", None) is not None:
            re = event.raw_event
            if hasattr(re, "buttons") and re.buttons is not None:
                lmb_held = bool(re.buttons[0])
        else:
            try:
                import pygame

                lmb_held = bool(pygame.mouse.get_pressed()[0])
            except Exception:
                lmb_held = True
        c.pause_menu.handle_mousemove(event.pos, lmb_held=lmb_held)
        return  # Consume mouse movement when menu is open

    # Borderless drag live-drag handling (only when already in windowed and past mode-switch cooldown)
    if getattr(c, "_borderless_drag_active", False) and c._borderless_drag_window_offset is not None:
        skip_frames = int(getattr(c, "_skip_event_processing_frames", 0) or 0)
        if skip_frames > 0:
            # Do not touch SDL2 window during cooldown after set_mode(); can crash on Windows.
            pass
        elif str(getattr(c, "display_mode", "windowed")).strip().lower() == "windowed":
            try:
                import pygame._sdl2
                sdl_window = pygame._sdl2.Window.from_display_module()
                if sdl_window:
                    new_x = event.pos[0] + c._borderless_drag_window_offset[0]
                    new_y = event.pos[1] + c._borderless_drag_window_offset[1]
                    sdl_window.position = (new_x, new_y)
            except (ImportError, AttributeError):
                pass
            except Exception:
                # Avoid repeated crashes: clear drag state on any error
                c._borderless_drag_active = False
                c._borderless_drag_start_pos = None
                c._borderless_drag_window_offset = None

    if c.building_menu.selected_building:
        wptr = getattr(c, "_ursina_pointer_world_sim", None)
        if wptr is not None:
            c.building_menu.update_preview_world_pixels(
                wptr[0], wptr[1], c.world, c.buildings
            )
        else:
            c.building_menu.update_preview(
                event.pos,
                c.world,
                c.buildings,
                (c.camera_x, c.camera_y),
                zoom=c.zoom,
            )

    move_fn = getattr(c.hud, "handle_sidebar_split_pointer_move", None)
    if callable(move_fn):
        gs = c.get_game_state()
        if move_fn(event.pos, gs) is True:
            bp = getattr(c, "building_panel", None)
            fn = getattr(bp, "on_request_ursina_hud_upload", None) if bp else None
            if callable(fn):
                fn()

    # Update building list panel hover state
    if c.building_list_panel.visible:
        c.building_list_panel.update_hover(event.pos, c.economy, c.buildings)

    # Update building panel hover state
    c.building_panel.update_hover(_ursina_unit_pick_pos(c, event.pos)
                                  if getattr(c, "_ursina_viewer", False) is True else event.pos)

    # Update build catalog panel hover state
    if c.build_catalog_panel.visible:
        c.build_catalog_panel.update_hover(event.pos)
