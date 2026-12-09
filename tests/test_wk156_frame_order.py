"""WK156 / W4: structural pins — camera updates BEFORE renderer culling, one owner.

These are source-order pins in the spirit of the WK113/118 seam tests: the
live frame loop cannot be GPU-verified headlessly, but the ordering contract
(camera phase between tick and renderer.update; nothing camera-flavored after
renderer.update; the EditorCamera's autonomous update disabled in favor of the
managed pre-render call) is a static property of the source.
"""
from __future__ import annotations

import inspect
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import game.graphics.ursina_app_camera as camera_mod
import game.graphics.ursina_app_frame as frame_mod


def _frame_src() -> str:
    return inspect.getsource(frame_mod.run_frame)


def test_camera_phase_runs_after_tick_and_before_renderer():
    src = _frame_src()
    i_tick = src.index("tick_simulation(dt)")
    i_cam = src.index("update_camera_rig(owner, dt)")
    i_rend = src.index("owner.renderer.update(")
    assert i_tick < i_cam < i_rend, (
        "camera phase must run between the sim tick and renderer.update so "
        "culling/LOD consume THIS frame's camera"
    )


def test_no_camera_writes_after_renderer_update():
    src = _frame_src()
    tail = src[src.index("owner.renderer.update(") :]
    for marker in (
        "held_keys",
        "ecam.",
        "camera.x",
        "camera.y",
        "camera.z",
        "world_position =",
        "update_zone_fog_color",
        "_camera_transition",
        "update_camera_rig",
    ):
        assert marker not in tail, f"camera-flavored write {marker!r} after renderer.update"


def test_clicks_are_processed_before_the_camera_advances():
    """Click geometry must resolve against the last completed displayed frame."""
    src = _frame_src()
    i_click = src.index("_pending_lmb")
    i_cam = src.index("update_camera_rig(owner, dt)")
    assert i_click < i_cam


def test_editor_camera_autonomous_update_is_disabled():
    setup_src = inspect.getsource(camera_mod._setup_ursina_camera_for_castle)
    assert "ec.ignore = True" in setup_src, (
        "EditorCamera must be removed from ursina's post-frame entity update "
        "(the second movement owner) — the rig drives ec.update() pre-render"
    )
    rig_src = inspect.getsource(camera_mod.update_camera_rig)
    assert "ec.update()" in rig_src


def test_rig_runs_every_frame_including_pause():
    """run_frame has no pause gate around the camera phase (sim clocks freeze
    inside tick_simulation; camera presentation stays responsive)."""
    src = _frame_src()
    cam_call_at = src.index("update_camera_rig(owner, dt)")
    running_gate = src.index('getattr(owner.engine, "running", True)')
    # The only early returns before the camera phase are engine-quit and
    # auto-exit — not pause.
    pre = src[:cam_call_at]
    assert "eng.paused" not in pre.replace("not eng.paused", "")
    assert running_gate < cam_call_at


def test_pointer_cache_key_includes_displayed_lens_and_surfaces():
    import game.graphics.ursina_app_input as input_mod

    src = inspect.getsource(input_mod._engine_screen_pos_for_pointer)
    for marker in ("_cam_fov", "_win_size", "_virt_size", "_camera_active_layer"):
        assert marker in src, f"stationary-pointer cache key missing {marker}"
