"""WK118: the per-frame update() loop extracted from ursina_app.py's run() (owner-arg
pure-move). UrsinaApp.run() keeps a thin update() shim that calls run_frame(self, time.dt).
Byte-faithful move — no behavior change.

WK156 / W4 (Agent 09): the camera is now advanced in ONE pre-render phase
(``ursina_app_camera.update_camera_rig``) between the sim tick and
``renderer.update``, so frustum culling/LOD always consume THIS frame's lens
and pose (the old pan/terrain-clamp block ran post-render, one frame late, and
the EditorCamera's autonomous update ran after the whole frame). Deferred LMB
clicks now keep their real input-callback timestamps (a queue instead of the
old collapsing bool) for double-click follow recognition. Clicks are still
processed BEFORE the camera advances, so pick geometry resolves against the
last completed displayed lens/pose — the image the player actually clicked.
"""
from __future__ import annotations

import os
import time as pytime
from typing import TYPE_CHECKING

from ursina import mouse

from game.graphics.ursina_input_debug import is_ursina_debug_input_enabled, print_wk20_input_line
from game.input_manager import InputEvent

if TYPE_CHECKING:  # one-way edge: ursina_app imports THIS module (lazily in the shim)
    from game.graphics.ursina_app import UrsinaApp  # noqa: F401


def _ensure_igloop_bracket(owner) -> None:
    """Mythos S0 (`gate-measurement-harness`): bracket Panda's ``igLoop`` task with two
    tiny taskMgr tasks at sort 49/51. ``igLoop`` (stock ShowBase sort 50) is the C++
    cull + draw + buffer-swap + vsync/present wait — the whole "dt minus run_frame CPU"
    block the slowlog could never attribute. The post task (sort 51) stores the elapsed
    ms on ``owner._igloop_last_ms`` (read by run_frame's [frameavg]/[slowframe2] lines —
    one frame stale there, since this frame's igLoop runs AFTER run_frame returns) and
    appends an ``igloop`` stage sample for the KINGDOM_URSINA_FPS_PROBE summary/soak CSV.

    Installed lazily on the first instrumented frame; dead-by-default — run_frame only
    calls this when KINGDOM_FPS_SLOWLOG or KINGDOM_URSINA_FPS_PROBE is set. One-time
    sanity check: if igLoop is not found at sort 50 (non-stock taskMgr), the bracket is
    NOT installed (a misplaced bracket would attribute the wrong tasks).
    """
    if getattr(owner, "_igloop_bracket_installed", False):
        return
    owner._igloop_bracket_installed = True
    owner._igloop_last_ms = 0.0
    try:
        from direct.task.TaskManagerGlobal import taskMgr
        from direct.task import Task

        ig_tasks = taskMgr.getTasksNamed("igLoop")
        ig_sort = ig_tasks[0].getSort() if ig_tasks else None
        if ig_sort != 50:
            print(
                f"[mythos] igloop bracket NOT installed (igLoop sort={ig_sort!r}, expected 50)",
                flush=True,
            )
            return

        state = {"t0": 0.0}

        def _igloop_pre(task):
            state["t0"] = pytime.perf_counter()
            return Task.cont

        def _igloop_post(task):
            t0 = state["t0"]
            if t0 > 0.0:
                owner._igloop_last_ms = (pytime.perf_counter() - t0) * 1000.0
                try:
                    owner._record_fps_probe_stage_ms("igloop", t0)
                except Exception:
                    pass
            return Task.cont

        taskMgr.add(_igloop_pre, "kingdom-igloop-pre", sort=49)
        taskMgr.add(_igloop_post, "kingdom-igloop-post", sort=51)
        print("[mythos] igloop bracket installed (sorts 49/51 around igLoop@50)", flush=True)
    except Exception as exc:
        print(f"[mythos] igloop bracket install failed: {exc}", flush=True)


def run_frame(owner: "UrsinaApp", dt) -> None:
    # WK122 perf: one-time gc.freeze() after the static scene is built. The terrain mesh
    # + ~2083 tree objects + initial buildings build lazily on the first renderer.update,
    # so wait ~90 frames (a few seconds) before freezing — comfortably after the one-time
    # build but while few transient objects exist. freeze() moves the long-lived static
    # heap into the permanent generation, excluding it from every subsequent gen2 scan.
    # Behavior-preserving: new per-frame DTOs are created AFTER the freeze and still collect.
    if not owner._gc_frozen:
        owner._gc_frame_count += 1
        if owner._gc_frame_count >= 90:
            import gc
            gc.collect()
            gc.freeze()  # move the static terrain/tree/startup heap to the permanent gen — excluded from future gen2 scans
            owner._gc_frozen = True

    # WK122 (diagnostic, env-gated, dead-by-default): per-frame timing logger.
    # NO-OP unless KINGDOM_FPS_SLOWLOG is set — changes NO behavior.
    _slowlog = os.environ.get("KINGDOM_FPS_SLOWLOG", "") not in ("", "0")
    _slow_t0 = pytime.perf_counter() if _slowlog else 0.0
    _d_tick = 0.0
    _d_renderer = 0.0
    _d_hudrender = 0.0
    _d_hudupload = 0.0
    # Mythos S0 (`gate-measurement-harness`): time the previously-untracked blocks.
    # ``_d_cam`` sums the three camera/fog/pointer CPU sub-blocks inside run_frame
    # (canvas-sync + pointer-motion pre-tick; zoom/FOV mid-block; pan/terrain-clamp/
    # auto-follow/zone-fog post-HUD) and the igLoop bracket (installed below) covers
    # the Panda cull/draw/swap/present wait OUTSIDE run_frame. Both are dead-by-default
    # behind the SAME existing env flags (KINGDOM_FPS_SLOWLOG / KINGDOM_URSINA_FPS_PROBE).
    _timing = _slowlog or bool(getattr(owner, "_fps_probe_enabled", False))
    _d_cam = 0.0
    if _timing and not getattr(owner, "_igloop_bracket_installed", False):
        _ensure_igloop_bracket(owner)
    _cam_t0 = pytime.perf_counter() if _timing else 0.0

    eng = owner.engine

    # WK22 R3: dynamic HUD resolution — match pygame surface to Ursina window (no fixed 1080p GPU stretch).
    owner._sync_headless_ui_canvas_to_window()

    # 1) Motion every frame (HUD hover, building preview validity).
    owner._queue_pointer_motion_event()
    # 2) Same-frame click(s) after motion (placement reads preview_valid).
    # WK156: the old ``_pending_lmb`` bool collapsed multiple clicks in one
    # frame and lost their timing; the queue keeps each click's input-callback
    # timestamp + pointer so double-click follow recognizes REAL input time.
    # Clicks are processed BEFORE the camera phase advances the lens/pose, so
    # picking resolves against the last completed displayed frame.
    _clicks = getattr(owner, "_pending_lmb_clicks", None)
    _pending_clicks: list = []
    if _clicks:
        _pending_clicks = _clicks[:4]  # bounded per frame
        _clicks.clear()
    elif getattr(owner, "_pending_lmb", False):  # legacy bool compatibility
        owner._pending_lmb = False
        _pending_clicks = [(pytime.perf_counter(), owner._virtual_screen_pos())]
    for _t_click, _vpos_click in _pending_clicks:
        vpos = owner._virtual_screen_pos()
        hud = getattr(eng, "hud", None)
        if hud is not None and hasattr(hud, "handle_sidebar_split_pointer_down"):
            try:
                if not getattr(hud, "wall_editor", None):
                    hud.handle_sidebar_split_pointer_down(vpos, eng.get_game_state())
            except Exception:
                pass
        pos = owner._pointer_event_pos()
        if not owner._sidebar_split_drag_active():
            try:
                from game.graphics.ursina_pick import note_pending_click

                note_pending_click(_t_click, _vpos_click)
            except Exception:
                pass
            owner.input_manager.queue_event(
                InputEvent(type="MOUSEDOWN", button=1, pos=pos, key=None)
            )
        if is_ursina_debug_input_enabled():
            from config import TILE_SIZE

            _p, kind, hit, wx_sim, wy_sim = owner._engine_screen_pos_for_pointer()
            tile = None
            if hit is not None:
                tile = (int(wx_sim // TILE_SIZE), int(wy_sim // TILE_SIZE))
            print_wk20_input_line(
                raw_sx=float(mouse.x),
                raw_sy=float(mouse.y),
                pygame_x=owner.input_manager.get_mouse_pos()[0],
                pygame_y=owner.input_manager.get_mouse_pos()[1],
                ui_hit=kind,
                world_xz=hit,
                tile=tile,
            )

    if _timing:  # close cam sub-block 1 (canvas sync + pointer motion + pending click)
        _d_cam += (pytime.perf_counter() - _cam_t0) * 1000.0

    _stage_t0 = pytime.perf_counter()
    owner.engine.tick_simulation(dt)
    owner._record_fps_probe_stage_ms("tick_simulation", _stage_t0)
    if _slowlog:
        _d_tick = (pytime.perf_counter() - _stage_t0) * 1000.0
    owner.engine._last_frame_dt_ms = float(dt or 0.0) * 1000.0

    if getattr(owner, "_worker_scale_shot_reattach", 0) > 0:
        owner._worker_scale_shot_reattach -= 1
        owner._install_worker_scale_comparison_shot()

    # WK31: EMA of 1/dt for F2 overlay — pygame clock FPS is not Panda3D/GPU FPS in this mode.
    try:
        d = float(dt or 0.0)
        if d > 1e-9:
            inst = 1.0 / d
            prev = getattr(eng, "_ursina_window_fps_ema", None)
            if prev is None:
                eng._ursina_window_fps_ema = inst
            else:
                eng._ursina_window_fps_ema = prev * 0.92 + inst * 0.08
    except Exception:
        pass
    owner._record_fps_probe_sample(float(dt or 0.0))

    # Pause menu Quit sets engine.running = False; Pygame's engine.run() exits the process —
    # Ursina must stop app.run() explicitly or the window stays open forever.
    if not getattr(owner.engine, "running", True):
        try:
            from ursina import application

            application.quit()
        except Exception:
            import sys

            sys.exit(0)
        return

    # WK30 debug: auto-screenshot + auto-exit for prefab iteration.
    if (
        not owner._auto_exit_triggered
        and owner._auto_exit_deadline_sec > 0.0
    ):
        owner._auto_exit_elapsed += float(dt or 0.0)
        if owner._auto_exit_elapsed >= owner._auto_exit_deadline_sec:
            owner._auto_exit_triggered = True
            owner._maybe_auto_screenshot_then_quit()
            return

    if _timing:  # open cam sub-block 2 (WK156: the whole pre-render camera phase)
        _cam_t0 = pytime.perf_counter()

    # WK156: ONE camera phase per render frame — managed EditorCamera update
    # (RMB orbit / MMB pan), Q/E + wheel zoom easing with cursor anchoring,
    # yaw-relative WASD/edge pan with damping + map bounds, focus glide,
    # double-click follow, layer transitions, terrain clamp, zone fog and the
    # renderer layer publication — BEFORE build_snapshot/renderer.update so
    # frustum culling and LOD consume this frame's camera. Runs even when the
    # sim is paused (camera is presentation; sim/animation clocks stay frozen)
    # and even on zero-sim-tick frames.
    try:
        from game.graphics import ursina_app_camera as _cam_mod

        _cam_mod.update_camera_rig(owner, dt)
    except Exception as _cam_exc:
        if not getattr(owner, "_cam_rig_error_logged", False):
            owner._cam_rig_error_logged = True
            print(f"[wk156-camera] update_camera_rig error: {_cam_exc!r}", flush=True)

    # WK158 W6: publish the zone-fog lerp's current color to the shared
    # ``u_horizonColor`` render-root uniform, the clear color, and the sky
    # card. Cheap per frame (one tuple compare); the set_shader_input /
    # texture regen only fire when the color moves > 1/255 on a channel
    # (zone transitions). update_zone_fog_color itself ran inside
    # update_camera_rig above; this block only CONSUMES its output, so the
    # frozen wk156 camera files stay untouched.
    try:
        _zc = getattr(owner, "_zone_fog_current", None)
        _applied = getattr(owner, "_horizon_applied", None)
        if _zc is not None and (
            _applied is None
            or abs(_zc[0] - _applied[0]) > (1.0 / 255.0)
            or abs(_zc[1] - _applied[1]) > (1.0 / 255.0)
            or abs(_zc[2] - _applied[2]) > (1.0 / 255.0)
        ):
            owner._horizon_applied = (_zc[0], _zc[1], _zc[2])
            from game.graphics import env_grade as _env_grade
            from game.graphics import ursina_sky as _ursina_sky

            # Round 2: ONE display pipeline — the desaturated haze horizon
            # feeds the fog target, the sky card AND the clear color, so the
            # terrain/foliage fade and the sky backdrop stay seamless.
            _disp = _env_grade.display_horizon_rgb(*_zc)
            _env_grade.set_global_horizon_color(*_disp)
            _ursina_sky.update_sky_card(getattr(owner, "_sky_card", None), _disp)
            try:
                from panda3d.core import LVecBase4f as _LV4

                owner.app.setBackgroundColor(_LV4(_disp[0], _disp[1], _disp[2], 1))
            except Exception:
                pass
    except Exception:
        pass

    if _timing:  # close cam sub-block 2
        _d_cam += (pytime.perf_counter() - _cam_t0) * 1000.0

    _stage_t0 = pytime.perf_counter()
    snapshot = owner.engine.build_snapshot()
    # WK133 fix (Agent 09): the sim's build_snapshot does not export quest
    # givers (RenderSnapshot has no field for them), so the Ursina quest-giver
    # sync — wired in BOTH renderer branches since WK126 T8 — always iterated
    # an empty tuple and the NPC + "!" marker never rendered. Attach frozen
    # value-copies render-side (sim lane untouched / digest-safe); no-op when
    # no givers exist. See ursina_unit_sync.attach_quest_giver_states.
    from game.graphics.ursina_unit_sync import attach_quest_giver_states
    attach_quest_giver_states(snapshot, owner.engine)
    # WK67 Move 4 / L6: presentation timing/camera/selection are no longer on
    # the sim snapshot — build the per-frame presentation state and pass both.
    frame = owner.engine.build_presentation_frame()
    watch = getattr(eng, "_ursina_watch_view", None)
    if watch is not None:
        owner.renderer._watch_visible_rect = watch.prepare(eng, snapshot)
    owner.renderer.update(snapshot, frame)
    # wk173 G1: 3D placement ghost (armed building footprint, validity-tinted from
    # the SAME BuildingMenu.preview_valid the click uses) + bounty cursor disc.
    # Read-only UI state; one persistent entity set; never raises.
    from game.graphics.ursina_placement_ghost import sync_placement_ghost
    sync_placement_ghost(owner)
    owner._record_fps_probe_stage_ms("ursina_renderer", _stage_t0)
    if _slowlog:
        _d_renderer = (pytime.perf_counter() - _stage_t0) * 1000.0

    # WK58 Agent 10 (cross-domain, scoped): auto-reveal hook for perf_render_benchmark
    # and tools/run_ursina_capture_once.py --reveal-map. Fires once when env flag is set.
    if (
        not getattr(owner, "_auto_reveal_done", False)
        and os.environ.get("KINGDOM_URSINA_REVEAL_ON_START", "").strip() == "1"
    ):
        owner._auto_reveal_done = True
        owner.engine.process_command("/revealmap")

    _stage_t0 = pytime.perf_counter()
    owner.engine.render_pygame()
    owner._record_fps_probe_stage_ms("pygame_hud_render", _stage_t0)
    if _slowlog:
        _d_hudrender = (pytime.perf_counter() - _stage_t0) * 1000.0
    _stage_t0 = pytime.perf_counter()
    owner._refresh_ui_overlay_texture()
    owner._record_fps_probe_stage_ms("hud_texture_upload", _stage_t0)
    if _slowlog:
        _d_hudupload = (pytime.perf_counter() - _stage_t0) * 1000.0
    # Fullscreen ↔ windowed toggles with a static HUD skip texture upload; still resync filter.
    owner._sync_hud_texture_filter_mode(owner._hud_composite_texture)

    # WK156: pan / layer lerp / terrain clamp / pinned auto-follow / zone fog
    # moved INTO the pre-render camera phase above so the renderer never culls
    # against a stale pose. Nothing camera-flavored may run past this point.

    if _timing:
        # Record the per-frame ``cam`` stage sample for the FPS probe
        # (synthetic started_at because the stage is the SUM of the two
        # non-contiguous sub-blocks; the recorder computes now - started_at).
        owner._record_fps_probe_stage_ms("cam", pytime.perf_counter() - _d_cam / 1000.0)

    # WK122 (diagnostic, env-gated, dead-by-default): per-frame timing summary.
    if _slowlog:
        _total_ms = (pytime.perf_counter() - _slow_t0) * 1000.0
        _dt_ms = float(dt or 0.0) * 1000.0
        _cpu_sum = _d_tick + _d_renderer + _d_hudrender + _d_hudupload
        _untracked = _total_ms - _cpu_sum
        # Mythos S0: igLoop time is measured by the sort-49/51 bracket AROUND the base
        # frame step, so the freshest completed value is the PREVIOUS frame's (this
        # frame's igLoop runs after run_frame returns). Negligible drift over the
        # 120-frame [frameavg] window.
        _igl_prev = float(getattr(owner, "_igloop_last_ms", 0.0) or 0.0)
        eng = owner.engine
        try:
            _ne = len([e for e in getattr(eng, "enemies", []) if getattr(e, "is_alive", True)])
        except Exception:
            _ne = -1
        _nb = len(getattr(eng, "buildings", []) or [])
        _nh = len(getattr(eng, "heroes", []) or [])
        # rolling accumulators for a periodic summary
        owner._slowlog_frames = getattr(owner, "_slowlog_frames", 0) + 1
        owner._slowlog_accum = getattr(owner, "_slowlog_accum", None) or {"dt":0.0,"tick":0.0,"rend":0.0,"hudr":0.0,"hudu":0.0,"untr":0.0,"cam":0.0,"igl":0.0}
        a = owner._slowlog_accum
        a["dt"] += _dt_ms; a["tick"] += _d_tick; a["rend"] += _d_renderer
        a["hudr"] += _d_hudrender; a["hudu"] += _d_hudupload; a["untr"] += _untracked
        a["cam"] = a.get("cam", 0.0) + _d_cam; a["igl"] = a.get("igl", 0.0) + _igl_prev
        # Per-slow-frame line (frames slower than ~40ms = sub-25fps)
        if _dt_ms > 40.0:
            print(f"[slowframe] dt={_dt_ms:.1f}ms run_frame_cpu={_total_ms:.1f} tick={_d_tick:.1f} rend={_d_renderer:.1f} hudR={_d_hudrender:.1f} hudU={_d_hudupload:.1f} cam={_d_cam:.1f} untracked={_untracked:.1f} | enemies={_ne} buildings={_nb} heroes={_nh}", flush=True)
            print(f"[slowframe2] gpu_or_ursina={_dt_ms - _total_ms:.1f}ms (dt - run_frame_cpu) igl_prev={_igl_prev:.1f}ms", flush=True)
        # Periodic rolling summary every 120 frames
        if owner._slowlog_frames % 120 == 0:
            n = 120.0
            print(f"[frameavg] over {int(n)}f: dt={a['dt']/n:.1f}ms (=~{1000.0*n/max(a['dt'],1e-6):.1f}fps) | tick={a['tick']/n:.1f} rend={a['rend']/n:.1f} hudR={a['hudr']/n:.1f} hudU={a['hudu']/n:.1f} cam={a.get('cam',0.0)/n:.1f} igl={a.get('igl',0.0)/n:.1f} untracked={a['untr']/n:.1f} | E={_ne} B={_nb}", flush=True)
            for k in a: a[k] = 0.0
