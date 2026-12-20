"""WK156 / W4: pointer-change-gated hover indicator (Agent 09, solo wave).

A single pooled ground ring under the unit the pointer is over, computed with
the SAME displayed-pose projection + eligibility as clicking (``ursina_pick``):
fog-hidden, interior, wrong-layer and entry-fade actors are never in the
candidate feed, so hover can never reveal them. Broad candidate work is gated
on pointer/camera/projection change plus a low-rate refresh; between queries
only the CURRENT target is cheaply revalidated (one projection), so a
stationary pointer over a moving unit cannot retain a stale hover.

Recorded budget (per the W4 seam map): at most ``HOVER_MAX_CANDIDATES`` feed
entries per query (the feed packs heroes first, then enemies/workers) and a
full re-query at most every ``HOVER_REFRESH_SEC`` while pointer+camera are
still. The ring is one reused Entity (no per-frame allocation); clicking stays
synchronous and never consults hover state.

Visual tunables: ``_RING_RGBA`` (soft gold, alpha 0.45) and the 2.2x diameter
pad over the projected sprite half-width.
"""
from __future__ import annotations

import time as pytime

HOVER_REFRESH_SEC: float = 0.15
HOVER_MAX_CANDIDATES: int = 160
_RING_RGBA = (1.0, 0.9, 0.63, 0.45)  # soft gold, ursina 0-1 float channels
_RING_DIAMETER_MUL: float = 2.2
_RING_MIN_SCALE: float = 0.5


def _ensure_state(owner) -> dict:
    state = getattr(owner, "_hover_state", None)
    if state is None:
        state = {
            "target": None,          # (kind, entity_id)
            "ring": None,            # Entity | False (creation failed) | None
            "last_ptr": None,
            "last_cam_sig": None,
            "last_query_t": -1e9,
        }
        owner._hover_state = state
    return state


def hovered_unit_id(owner) -> str | None:
    """Stable render id of the unit under the pointer, or None."""
    state = getattr(owner, "_hover_state", None)
    target = state.get("target") if state else None
    return str(target[1]) if target else None


def clear_hover(owner) -> None:
    state = getattr(owner, "_hover_state", None)
    if state is None:
        return
    state["target"] = None
    ring = state.get("ring")
    if ring:
        try:
            ring.enabled = False
        except Exception:
            pass


def _camera_sig():
    try:
        from ursina import camera

        wp = camera.world_position
        wr = camera.world_rotation
        return (
            round(float(wp.x), 3), round(float(wp.y), 3), round(float(wp.z), 3),
            round(float(wr.x), 2), round(float(wr.y), 2), round(float(wr.z), 2),
            round(float(camera.fov), 3),
        )
    except Exception:
        return None


def _get_ring(owner, state):
    ring = state.get("ring")
    if ring is None:
        try:
            from ursina import Entity, color
            from ursina.shaders import unlit_shader

            ring = Entity(
                model="circle",
                color=color.rgba(*_RING_RGBA) if hasattr(color, "rgba") else None,
                rotation_x=90,
                scale=1.0,
                enabled=False,
                shader=unlit_shader,
                collision=False,
            )
            try:
                from game.graphics.ursina_scene_ignore import mark_scene_ignore

                mark_scene_ignore(ring)  # no update/input — skip the entity walk
            except Exception:
                pass
        except Exception:
            ring = False  # creation failed once — never retry per frame
        state["ring"] = ring
    return ring or None


def _ring_ground_y(wx: float, wz: float) -> float:
    try:
        from game.graphics.terrain_height import get_terrain_height, is_initialized

        if is_initialized():
            return float(get_terrain_height(wx, wz)) + 0.05
    except Exception:
        pass
    return 0.05


def _show_ring(owner, state, world_pos, half_w_wu: float) -> None:
    ring = _get_ring(owner, state)
    if ring is None:
        return
    wx, _wy, wz = world_pos
    try:
        ring.position = (wx, _ring_ground_y(wx, wz), wz)
        ring.scale = max(_RING_MIN_SCALE, float(half_w_wu) * _RING_DIAMETER_MUL)
        ring.enabled = True
    except Exception:
        pass


def _displayed_entry(owner, entity_id: str):
    """Current displayed feed entry for one id (bounded linear scan)."""
    renderer = getattr(owner, "renderer", None)
    iur = getattr(renderer, "_instanced_unit_renderer", None)
    for kind, dto, pos in getattr(iur, "label_sources", ()) or ():
        if str(getattr(dto, "entity_id", "")) == entity_id:
            return kind, dto, pos
    return None


def update_hover(owner) -> None:
    """Per-frame hover maintenance. Called from the camera phase (post-lens)."""
    state = _ensure_state(owner)
    eng = owner.engine

    # Suppression: menus/modal capture, chat, placement modes, pointer off the
    # world, window unfocused / pointer outside the native window.
    pause_menu_visible = bool(getattr(getattr(eng, "pause_menu", None), "visible", False))
    hud = getattr(eng, "hud", None)
    modal = bool(getattr(getattr(hud, "memorial_card", None), "visible", False)) or bool(
        getattr(getattr(hud, "building_interior_overlay", None), "visible", False)
    )
    placing = bool(getattr(getattr(eng, "building_menu", None), "selected_building", None))
    bounty = getattr(getattr(eng, "input_handler", None), "pending_bounty_reward", None) is not None
    cache = getattr(owner, "_pointer_cache_result", None)
    pointer_kind = str(cache[1]) if cache else ""
    im = owner.input_manager
    try:
        focused = bool(im.is_mouse_focused()) and bool(im.pointer_in_window())
    except Exception:
        focused = False
    if (
        pause_menu_visible
        or modal
        or placing
        or bounty
        or pointer_kind != "world"
        or not focused
        or bool(getattr(eng, "paused", False))
    ):
        clear_hover(owner)
        return

    ptr = tuple(im.get_mouse_pos())
    cam_sig = _camera_sig()
    now = pytime.perf_counter()
    changed = ptr != state["last_ptr"] or cam_sig != state["last_cam_sig"]

    if changed or (now - state["last_query_t"]) >= HOVER_REFRESH_SEC:
        state["last_ptr"] = ptr
        state["last_cam_sig"] = cam_sig
        state["last_query_t"] = now
        try:
            from game.graphics.ursina_pick import hover_query

            vw, vh = im.virtual_screen_size()
            hit = hover_query(ptr, virtual_w=vw, virtual_h=vh, max_candidates=HOVER_MAX_CANDIDATES)
        except Exception:
            hit = None
        if hit is None:
            clear_hover(owner)
            return
        kind, entity_id, pos, half_w = hit
        state["target"] = (kind, entity_id)
        _show_ring(owner, state, pos, half_w)
        return

    # Cheap per-frame revalidation of the CURRENT target only: still rendered
    # (alive/visible/exterior/right layer — absence from the feed means no),
    # and the stationary pointer is still within its padded hit area.
    target = state.get("target")
    if target is None:
        return
    entry = _displayed_entry(owner, target[1])
    if entry is None:
        clear_hover(owner)
        return
    kind, dto, pos = entry
    try:
        from game.graphics.ursina_pick import (
            PICK_NEAR_PAD_PX,
            _project_world_to_virtual,
            unit_half_extents_wu,
        )

        vw, vh = im.virtual_screen_size()
        center = _project_world_to_virtual(pos[0], pos[1], pos[2], vw, vh)
        if center is None:
            clear_hover(owner)
            return
        hw_wu, _hh_wu = unit_half_extents_wu(str(kind), dto)
        dx = float(ptr[0]) - center[0]
        dy = float(ptr[1]) - center[1]
        # Generous retention radius: the moving sprite keeps hover only while
        # the pointer plausibly still covers it (full query resumes on change).
        keep_px = 48.0 + PICK_NEAR_PAD_PX
        if (dx * dx + dy * dy) > keep_px * keep_px:
            clear_hover(owner)
            return
        _show_ring(owner, state, (float(pos[0]), float(pos[1]), float(pos[2])), hw_wu)
    except Exception:
        clear_hover(owner)
