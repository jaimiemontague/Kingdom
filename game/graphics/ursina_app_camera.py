"""WK113: camera-control cluster extracted from ursina_app.py (owner-arg pure-move,
WK87-92/WK104-105 pattern). UrsinaApp keeps thin delegating wrappers; these functions
take the app instance as ``owner``. Byte-faithful move — no behavior change.

WK156 / W4 (Agent 09): adds the single pre-render camera phase
(``update_camera_rig``) — one yaw-relative pan path for WASD + edge scrolling
(FOV-scaled speed, ~120 ms velocity damping, 50 ms max input delta, map
bounds), the requested-vs-displayed zoom split with cursor-anchored easing,
the ~250 ms focus glide, and double-click hero follow. The EditorCamera's
autonomous post-frame update (the second movement owner — RMB orbit / MMB pan
/ dolly ran AFTER renderer culling) is disabled via ``ignore`` and driven
exactly once per render frame here, pre-cull, so culling/LOD always see this
frame's camera. Pure math/state lives in ``ursina_app_camera_math`` (headless).
"""
from __future__ import annotations

import math
import os
from typing import TYPE_CHECKING

import config
from ursina import EditorCamera, Vec2, Vec3, camera, held_keys, mouse

from game.graphics import ursina_app_camera_math as cam_math
from game.graphics.ursina_renderer import SCALE, sim_px_to_world_xz

if TYPE_CHECKING:  # avoid a runtime import cycle; UrsinaApp imports THIS module (lazily)
    from game.graphics.ursina_app import UrsinaApp  # noqa: F401

# WK156: cursor-anchored zoom — ignore absurd near-horizon floor-ray deltas
# (bounded fallback per the W4 seam map; the pivot never teleports off-map).
ZOOM_ANCHOR_MAX_SHIFT_WU: float = 50.0

# WK57/58: Zone-specific fog color hints
_ZONE_FOG_COLORS: dict[str, tuple[float, float, float]] = {
    "darkwood": (0.35, 0.55, 0.35),       # Greenish forest mist
    "mountains": (0.60, 0.70, 0.85),       # Cool blue mountain haze
    "canyon_land": (0.75, 0.60, 0.50),      # Warm reddish canyon dust
    "castle_town": (0.53, 0.72, 0.88),     # Default sky blue
}
_DEFAULT_FOG_COLOR: tuple[float, float, float] = (0.53, 0.72, 0.88)


def _setup_ursina_camera_for_castle(owner: "UrsinaApp") -> None:
    """Frame castle + surrounding tiles (PM WK20); do not sync 2D engine camera when 3D pans.

    WK32: **EditorCamera** (orbit/pan) is default-on for model viewer parity.
    ``KINGDOM_URSINA_EDITORCAMERA=0`` keeps the legacy world-space camera as a fallback.
    The EditorCamera pivot sits on the castle floor point, while the starting world pose is
    derived from the known-good legacy ``look_at`` framing.
    """
    castle = next(
        (
            b
            for b in owner.engine.buildings
            if getattr(b, "building_type", "") == "castle" and getattr(b, "hp", 1) > 0
        ),
        None,
    )
    if castle is not None:
        cx, cz = sim_px_to_world_xz(float(castle.center_x), float(castle.center_y))
    else:
        cx, cz = owner._map_center_xz

    camera.fov = 42
    span = 58.0
    # WK30 debug: when the prefab-test layout is active, frame the castle + prefab
    # row. Optional ``KINGDOM_URSINA_CAM_TOPDOWN=1`` to switch to a top-down shot.
    if os.environ.get("KINGDOM_URSINA_PREFAB_TEST_LAYOUT") == "1":
        cx += 10.5  # midpoint between castle center and east end of test row
        span = 32.0

    # WK32 debug: allow deterministic close oblique captures by focusing a single building.
    # Apply *after* the prefab-test layout default framing so focus can override it.
    focus_type = os.environ.get("KINGDOM_URSINA_CAM_FOCUS_BUILDING_TYPE", "").strip().lower()
    if focus_type:
        def _matches_focus(bt) -> bool:
            raw = bt
            try:
                s = str(raw or "").strip().lower()
            except Exception:
                s = ""
            if s == focus_type:
                return True
            # Accept enum-ish strings like "BuildingType.INN" or "inn_v2".
            if s.endswith(f".{focus_type}") or s.endswith(f"_{focus_type}") or s.endswith(focus_type):
                return True
            try:
                name = str(getattr(raw, "name", "") or "").strip().lower()
                if name == focus_type:
                    return True
            except Exception:
                pass
            return False

        target_b = next(
            (
                b
                for b in getattr(owner.engine, "buildings", [])
                if _matches_focus(getattr(b, "building_type", ""))
                and getattr(b, "hp", 1) > 0
            ),
            None,
        )
        if target_b is not None:
            cx, cz = sim_px_to_world_xz(float(target_b.center_x), float(target_b.center_y))
            try:
                span = float(os.environ.get("KINGDOM_URSINA_CAM_FOCUS_SPAN", "") or span)
            except Exception:
                pass
            print(
                f"[ursina-camera] focus={focus_type} cx={cx:.2f} cz={cz:.2f} span={span:.2f}",
                flush=True,
            )

    hfov = math.radians(float(camera.fov))
    d = (span * 0.5) / max(1e-6, math.tan(hfov * 0.5))
    elev = d * 0.8
    back = d

    # Perspective FOV that matches engine.zoom==default_zoom (single source of truth: engine.zoom).
    owner._ursina_reference_fov = float(camera.fov)

    editor_camera_env = os.environ.get("KINGDOM_URSINA_EDITORCAMERA", "").strip().lower()
    use_editor_camera = editor_camera_env not in ("0", "false", "no", "off")
    if not use_editor_camera:
        owner._editor_camera = None
        if os.environ.get("KINGDOM_URSINA_PREFAB_TEST_LAYOUT") == "1":
            if os.environ.get("KINGDOM_URSINA_CAM_TOPDOWN") == "1":
                camera.position = Vec3(cx, d * 1.6, cz)
                camera.look_at(Vec3(cx, 0, cz))
            else:
                # Deterministic oblique shot with optional yaw/pitch overrides.
                try:
                    yaw_deg = float(os.environ.get("KINGDOM_URSINA_CAM_YAW", "") or 0.0)
                except Exception:
                    yaw_deg = 0.0
                try:
                    pitch_mul = float(os.environ.get("KINGDOM_URSINA_CAM_PITCH_MUL", "") or 1.0)
                except Exception:
                    pitch_mul = 1.0
                try:
                    height_mul = float(os.environ.get("KINGDOM_URSINA_CAM_HEIGHT_MUL", "") or 0.85)
                except Exception:
                    height_mul = 0.85
                yaw_rad = math.radians(yaw_deg)
                back_mul = 0.7
                by = d * height_mul * max(0.0, pitch_mul)
                bx = math.sin(yaw_rad) * d * back_mul
                bz = math.cos(yaw_rad) * d * back_mul
                camera.position = Vec3(cx + bx, by, cz - bz)
                camera.look_at(Vec3(cx, 0, cz))
        else:
            camera.position = Vec3(cx, elev, cz - back)
            camera.look_at(Vec3(cx, 0, cz))
        owner._default_cam_state = {
            'cam_position': Vec3(camera.position),
            'cam_rotation': Vec3(camera.rotation),
            'cam_world_position': Vec3(camera.world_position),
        }
        owner._camera_orbit_locked = False
        _ensure_camera_feel_state(owner, reset=True)
        return

    target = Vec3(cx, 0.0, cz)
    debug_layout = os.environ.get("KINGDOM_URSINA_PREFAB_TEST_LAYOUT") == "1"
    rig_rotation: Vec3 | None = None
    rig_world_position = Vec3(cx, elev, cz - back)
    if not debug_layout:
        # Derive the initial rig rotation from the known-good legacy framing, then parent the
        # camera under EditorCamera for mouse orbit/pan. This avoids sign/axis drift between
        # Ursina's camera look_at and EditorCamera's pivot transform.
        camera.position = rig_world_position
        camera.look_at(target)
        rig_rotation = Vec3(camera.rotation)

    # EditorCamera: pivot on the castle floor point; the camera keeps the centered legacy
    # world position after the rig rotation is applied.
    ec = EditorCamera(
        zoom_speed=0.0,
        rotation_speed=200.0,
        pan_speed=Vec2(5, 5),
        ignore_scroll_on_ui=True,
    )
    ec.position = target
    if debug_layout:
        # Debug layout: fixed rig pitch (no look_at — avoids fighting ec.rotation for prefab shots).
        if os.environ.get("KINGDOM_URSINA_CAM_TOPDOWN") == "1":
            camera.position = Vec3(0.0, d * 1.6, -d * 0.02)
            ec.rotation = Vec3(89.0, 0.0, 0.0)
        else:
            cam_dist = d
            try:
                cam_dist = float(os.environ.get("KINGDOM_URSINA_CAM_DIST", "") or cam_dist)
            except Exception:
                cam_dist = d
            camera.position = Vec3(0.0, cam_dist * 0.85, -cam_dist * 0.7)
            try:
                pitch = float(os.environ.get("KINGDOM_URSINA_CAM_PITCH", "") or 40.0)
            except Exception:
                pitch = 40.0
            try:
                yaw = float(os.environ.get("KINGDOM_URSINA_CAM_YAW", "") or 0.0)
            except Exception:
                yaw = 0.0
            ec.rotation = Vec3(pitch, yaw, 0.0)
    else:
        camera.rotation = Vec3(0.0, 0.0, 0.0)
        if rig_rotation is not None:
            ec.rotation = rig_rotation
        # Exactly on the orbit axis. Keep even the shallowest surface orbit
        # clear of the highest ridge so the terrain guard never lifts the eye
        # off that axis. Prefab shots have their own deliberate local offsets.
        camera.position = Vec3(0, 0, -math.hypot(elev, back))
        owner._cam_min_pitch = math.degrees(
            math.asin(min(1.0, (config.TERRAIN_HEIGHT_SCALE + 1.01) / -camera.z))
        )
    # EditorCamera.__init__ snapshots camera.editor_position before parenting; on_enable can
    # leave stale state. Sync so orbit/pivot matches castle framing.
    try:
        camera.editor_position = camera.position
    except Exception:
        pass
    ec.target_z = camera.z
    owner._editor_camera = ec
    # WK156: ONE camera owner per frame. ``ignore=True`` removes EditorCamera
    # from ursina's post-run_frame entity update AND input dispatch: its RMB
    # orbit / MMB pan / z-lerp now run via the managed ``ec.update()`` call in
    # ``update_camera_rig`` (pre-cull), and its undocumented shift+P / shift+F /
    # alt+F shortcuts (competing orthographic-FOV/focus writes) are retired.
    ec.ignore = True
    owner._default_cam_state = {
        'ec_position': Vec3(ec.position),
        'ec_rotation': Vec3(ec.rotation),
        'cam_position': Vec3(camera.position),
        'cam_world_position': Vec3(camera.world_position),
        'target_z': ec.target_z,
    }
    owner._camera_orbit_locked = False
    _ensure_camera_feel_state(owner, reset=True)


def _recenter_editor_camera_to_sim_xy(owner: "UrsinaApp", sim_x: float, sim_y: float) -> None:
    """WK51: move EditorCamera pivot to follow recall / camera snap (sim pixel coords).

    WK156: ordinary focus (Space / pinned recall / castle focus) now requests a
    ~250 ms bounded glide from the CURRENT displayed pivot instead of a snap;
    repeated focus restarts from the current pose. Focus cancels any active
    follow and stale pan velocity. ``KINGDOM_URSINA_FOCUS_SNAP=1`` restores the
    instant snap (deterministic capture tooling).
    """
    wx, wz = sim_px_to_world_xz(float(sim_x), float(sim_y))
    ec = getattr(owner, "_editor_camera", None)
    if ec is None:
        return
    _ensure_camera_feel_state(owner)
    owner._cam_follow.clear()
    owner._cam_pan_vel = (0.0, 0.0)
    min_x, max_x, min_z, max_z = owner._cam_world_bounds
    tx = max(min_x, min(max_x, wx))
    tz = max(min_z, min(max_z, wz))
    if os.environ.get("KINGDOM_URSINA_FOCUS_SNAP", "").strip() == "1":
        owner._cam_focus_glide = None
        ec.position = Vec3(tx, 0.0, tz)
        return
    owner._cam_focus_glide = cam_math.FocusGlide(
        start_x=float(ec.x), start_z=float(ec.z), target_x=tx, target_z=tz
    )


def _reset_camera_to_default(owner: "UrsinaApp") -> None:
    state = getattr(owner, '_default_cam_state', None)
    if state is None:
        return

    if owner._camera_orbit_locked:
        owner._camera_orbit_locked = False
        ec = getattr(owner, '_editor_camera', None)
        if ec is not None:
            ec.rotation_speed = 200.0

    ec = getattr(owner, '_editor_camera', None)
    if ec is not None and state.get('ec_position') is not None:
        ec.position = Vec3(state['ec_position'])
        ec.rotation = Vec3(state['ec_rotation'])
        camera.position = Vec3(state['cam_position'])
        camera.world_position = Vec3(state['cam_world_position'])
        ec.target_z = state['target_z']
        try:
            camera.editor_position = camera.position
        except Exception:
            pass
    else:
        camera.position = Vec3(state['cam_position'])
        camera.world_position = Vec3(state['cam_world_position'])
        rot = state.get('cam_rotation')
        if rot is not None:
            camera.rotation = Vec3(rot)

    owner.engine.zoom = float(getattr(owner.engine, 'default_zoom', 1.0))
    _sync_ursina_camera_fov_from_zoom(owner)

    # WK156: Home is an explicit SNAP — clear pan velocity, focus glide,
    # follow, double-click state, hover, and snap displayed zoom to the
    # requested default so no stale ease/target returns next frame.
    _ensure_camera_feel_state(owner)
    owner._cam_pan_vel = (0.0, 0.0)
    owner._cam_focus_glide = None
    owner._cam_follow.clear()
    owner._cam_dclick.reset()
    owner._cam_displayed_zoom = float(owner.engine.zoom or 1.0)
    try:
        from game.graphics import ursina_app_hover
        ursina_app_hover.clear_hover(owner)
    except Exception:
        pass

    hud = getattr(owner.engine, 'hud', None)
    if hud:
        hud.add_message("Camera reset", (100, 200, 255))


def _toggle_camera_lock(owner: "UrsinaApp") -> None:
    owner._camera_orbit_locked = not getattr(owner, '_camera_orbit_locked', False)
    ec = getattr(owner, '_editor_camera', None)
    if ec is not None:
        ec.rotation_speed = 0.0 if owner._camera_orbit_locked else 200.0
    hud = getattr(owner.engine, 'hud', None)
    if hud:
        label = "Camera Lock: ON" if owner._camera_orbit_locked else "Camera Lock: OFF"
        hud.add_message(label, (100, 200, 255))


def _toggle_underground_camera(owner: "UrsinaApp") -> None:
    """WK57 Wave 4: Toggle camera between surface (layer 0) and underground (layer -1)."""
    if owner._camera_transitioning:
        return  # ignore while already transitioning
    if owner._camera_active_layer == 0:
        # Descend to underground
        from config import UNDERGROUND_DEPTH
        target_y = -(UNDERGROUND_DEPTH - 3.0)  # ~-7.0, above cave floor
        begin_camera_underground_transition(owner, target_y)
        print("Camera: Underground", flush=True)
        hud = getattr(owner.engine, 'hud', None)
        if hud:
            hud.add_message("Camera: Underground", (100, 200, 255))
    else:
        # Ascend to surface
        begin_camera_surface_transition(owner)
        print("Camera: Surface", flush=True)
        hud = getattr(owner.engine, 'hud', None)
        if hud:
            hud.add_message("Camera: Surface", (100, 200, 255))


def _sync_ursina_camera_fov_from_zoom(owner: "UrsinaApp") -> None:
    """Keep perspective FOV tied to engine.zoom so wheel, +/-, and Q/E match HUD/world mapping."""
    eng = owner.engine
    z = float(eng.zoom if eng.zoom else 1.0) / float(
        eng.default_zoom if getattr(eng, "default_zoom", None) else 1.0
    )
    z = max(z, 1e-6)
    ref = float(owner._ursina_reference_fov)
    camera.fov = max(8.0, min(95.0, ref / z))


def update_zone_fog_color(owner: "UrsinaApp", camera_world_x: float, camera_world_z: float) -> None:
    """Lerp atmospheric fog color toward the zone under the camera."""
    fog = owner._atmo_fog
    if fog is None:
        return
    try:
        from game.world_zones import get_zone
    except Exception:
        return

    # Convert camera world position to tile coords
    tile_x = int(camera_world_x * SCALE / float(config.TILE_SIZE))
    tile_z = int(-camera_world_z * SCALE / float(config.TILE_SIZE))

    # WK121: cache the castle tile center once. The cache assumes a static castle
    # center — grid_x/grid_y/size are set in Building.__init__ and never reassigned
    # (a destroyed castle would simply revert to the MAP_WIDTH/2 fallback here on a
    # subsequent process, but is not removed mid-cache; matches prior behavior since
    # the function already required hp > 0). Computed via the same next()/getattr
    # logic and default fallback the function has always used.
    if owner._zone_fog_castle_xy is None:
        castle_cx = int(config.MAP_WIDTH) // 2
        castle_cy = int(config.MAP_HEIGHT) // 2
        try:
            castle = next(
                (b for b in owner.engine.buildings
                 if getattr(b, "building_type", "") == "castle" and getattr(b, "hp", 1) > 0),
                None,
            )
            if castle is not None:
                castle_cx = int(getattr(castle, "grid_x", castle_cx)) + int(getattr(castle, "size", (1, 1))[0]) // 2
                castle_cy = int(getattr(castle, "grid_y", castle_cy)) + int(getattr(castle, "size", (1, 1))[1]) // 2
        except Exception:
            pass
        owner._zone_fog_castle_xy = (castle_cx, castle_cy)

    castle_cx, castle_cy = owner._zone_fog_castle_xy

    # WK121: only recompute the zone target when the camera crosses into a different
    # integer tile (castle center is cached above). Reuse the stored target otherwise.
    if (tile_x, tile_z) != owner._zone_fog_last_tile:
        zone = get_zone(tile_x, tile_z, castle_cx, castle_cy)
        zone_id = getattr(zone, "zone_id", None) if zone is not None else None
        target = _ZONE_FOG_COLORS.get(zone_id, _DEFAULT_FOG_COLOR) if zone_id else _DEFAULT_FOG_COLOR
        owner._zone_fog_target = target
        owner._zone_fog_last_tile = (tile_x, tile_z)

    # Lerp current color toward target for smooth transition
    cr, cg, cb = owner._zone_fog_current
    tr, tg, tb = owner._zone_fog_target
    lerp_speed = 0.02  # per-frame lerp factor — gradual over ~50 frames
    nr = cr + (tr - cr) * lerp_speed
    ng = cg + (tg - cg) * lerp_speed
    nb = cb + (tb - cb) * lerp_speed
    owner._zone_fog_current = (nr, ng, nb)

    # Apply only when the delta is perceptible (avoid per-frame setColor thrash)
    if abs(nr - cr) > 0.001 or abs(ng - cg) > 0.001 or abs(nb - cb) > 0.001:
        try:
            fog.setColor(nr, ng, nb, 1.0)
        except Exception:
            pass


def begin_camera_underground_transition(owner: "UrsinaApp", target_y: float) -> None:
    """Start smooth camera descent to underground level."""
    from config import UNDERGROUND_CAMERA_TRANSITION_SPEED
    owner._camera_surface_y = camera.y
    owner._camera_transition_target_y = target_y
    owner._camera_transition_speed = UNDERGROUND_CAMERA_TRANSITION_SPEED
    owner._camera_transitioning = True
    owner._camera_active_layer = -1


def begin_camera_surface_transition(owner: "UrsinaApp") -> None:
    """Start smooth camera ascent back to surface."""
    from config import UNDERGROUND_CAMERA_TRANSITION_SPEED
    if owner._camera_surface_y is not None:
        owner._camera_transition_target_y = owner._camera_surface_y
    else:
        owner._camera_transition_target_y = 30.0  # reasonable default
    owner._camera_transition_speed = UNDERGROUND_CAMERA_TRANSITION_SPEED
    owner._camera_transitioning = True
    owner._camera_active_layer = 0


# ---------------------------------------------------------------------------
# WK156 / W4: single pre-render camera phase
# ---------------------------------------------------------------------------

def _ensure_camera_feel_state(owner, reset: bool = False) -> None:
    """Lazily create (or reset) the W4 camera-feel presentation state."""
    if reset or not hasattr(owner, "_cam_follow"):
        owner._cam_pan_vel = (0.0, 0.0)
        owner._cam_focus_glide = None
        owner._cam_follow = cam_math.FollowState()
        owner._cam_dclick = cam_math.DoubleClickTracker()
        owner._cam_displayed_zoom = float(getattr(owner.engine, "zoom", 1.0) or 1.0)
        owner._cam_world_bounds = cam_math.map_world_bounds()
        owner._cam_zoom_bounds = cam_math.effective_zoom_bounds(
            float(getattr(owner, "_ursina_reference_fov", 42.0)),
            float(getattr(owner.engine, "default_zoom", 1.0) or 1.0),
            float(config.ZOOM_MIN),
            float(config.ZOOM_MAX),
        )


def _chat_active(eng) -> bool:
    if getattr(eng, "_command_mode", False):
        return True
    cp = getattr(getattr(eng, "hud", None), "_chat_panel", None)
    return cp is not None and getattr(cp, "is_active", lambda: False)()


def _modal_overlay_visible(eng) -> bool:
    hud = getattr(eng, "hud", None)
    if hud is None:
        return False
    mc = getattr(hud, "memorial_card", None)
    bio = getattr(hud, "building_interior_overlay", None)
    editor = getattr(hud, "wall_editor", None)
    return (bool(getattr(mc, "visible", False)) or bool(getattr(bio, "visible", False))
            or getattr(editor, "visible", False) is True)


def _presentation_session_id(eng):
    bridge = getattr(eng, "_combat_presentation", None)
    return getattr(bridge, "session_id", None) if bridge is not None else None


def _follow_displayed_xz(owner, hero_id: str) -> tuple[float, float] | None:
    """The followed hero's DISPLAYED ground XZ from the renderer's bounded feed."""
    renderer = getattr(owner, "renderer", None)
    iur = getattr(renderer, "_instanced_unit_renderer", None)
    for kind, dto, pos in getattr(iur, "label_sources", ()) or ():
        if kind == "hero" and str(getattr(dto, "entity_id", "")) == hero_id:
            return float(pos[0]), float(pos[2])
    return None


def _resolve_follow_target(owner, eng, follow) -> tuple[float, float] | None:
    """Live hero + session revalidation; None clears follow (death/removal/session)."""
    if follow.session_id != _presentation_session_id(eng):
        return None
    finder = getattr(eng, "_find_hero_by_id", None)
    hero = finder(follow.hero_id) if callable(finder) else None
    if hero is None or not getattr(hero, "is_alive", False):
        return None
    if int(getattr(hero, "hp", 0) or 0) <= 0:
        return None
    shown = _follow_displayed_xz(owner, follow.hero_id)
    if shown is not None:
        return shown
    # Legacy render path / hero inside a building: fall back to the sim pose
    # converted to world — never interpolate the authoritative unit position.
    return sim_px_to_world_xz(float(getattr(hero, "x", 0.0)), float(getattr(hero, "y", 0.0)))


def _project_surface_drag(ec, start_y: float) -> None:
    """Convert EditorCamera's screen-plane drag to the same shift on level ground."""
    # The editor translates along camera.up. Keeping that vertical displacement
    # accumulates a pivot high above (or below) the area the player can see.
    # Project it along the view ray, limiting the gain at grazing angles.
    dy = ec.y - start_y
    if dy:
        forward = ec.forward
        shift = dy / max(0.25, -forward.y)
        ec.x += forward.x * shift
        ec.z += forward.z * shift
        ec.y = start_y


def _terrain_on_line(origin, direction):
    """Intersect a line with the bounded height field, only during active zoom."""
    from game.graphics.terrain_height import get_terrain_height

    # A fixed number of samples regardless of map size or view distance.
    low, high = 0.0, float(config.TERRAIN_HEIGHT_SCALE)
    for _ in range(16):
        y = (low + high) * 0.5
        t = (y - origin.y) / direction.y
        x = origin.x + direction.x * t
        z = origin.z + direction.z * t
        h = get_terrain_height(x, z)
        if abs(y - h) < 1e-5:
            break
        if y < h:
            low = y
        else:
            high = y
    return Vec3(x, y, z)


def _surface_zoom_shift(pivot, new_fov: float) -> tuple[float, float]:
    """Keep the point under the cursor fixed even as the pivot climbs a hill."""
    from panda3d.core import CollisionRay
    from ursina import window

    ray = CollisionRay()
    mat = camera.get_net_transform().get_mat()
    u, v = mouse.x * 2 / window.aspect_ratio, mouse.y * 2
    ray.set_from_lens(camera.lens_node, u, v)
    before = mat.xform_vec(ray.get_direction()).normalized()
    camera.fov = new_fov
    ray.set_from_lens(camera.lens_node, u, v)
    after = mat.xform_vec(ray.get_direction()).normalized()
    if before.y >= -0.1 or after.y >= -0.1:
        return 0.0, 0.0  # No reliable ground anchor at the horizon.

    eye = camera.world_position
    anchor = _terrain_on_line(eye, before)
    # The eye must be on the new cursor ray through the old anchor. The
    # pivot lies on that same line translated by the fixed eye-to-pivot arm.
    target = _terrain_on_line(anchor + (pivot.position - eye), after)
    return target.x - pivot.x, target.z - pivot.z


def update_camera_rig(owner: "UrsinaApp", dt) -> None:
    """WK156: the ONE camera update per render frame, before renderer culling/LOD.

    Order: managed EditorCamera update (RMB orbit / MMB pan, pre-cull) →
    double-click follow recognition (real input timestamps from this tick's
    picks) → shared yaw-relative pan (WASD + edge, damped, dt-clamped) → focus
    glide / follow tracking → requested-zoom clamp + displayed-zoom easing with
    cursor anchoring → map-bounds pivot clamp → underground transition lerp →
    terrain clamp → pinned-hero layer auto-follow → target_z/layer/zone-fog
    publication → hover. Runs every render frame even with zero sim ticks, and
    while the sim is paused (camera is presentation; sim clocks stay frozen).
    """
    eng = owner.engine
    _ensure_camera_feel_state(owner)
    cdt = cam_math.clamp_dt(dt)

    ec = getattr(owner, "_editor_camera", None)
    pause_menu_visible = bool(getattr(getattr(eng, "pause_menu", None), "visible", False))
    modal = _modal_overlay_visible(eng)
    chat = _chat_active(eng)
    # wk173 U2d: welcome card / defeat modal / confirm overlays own the
    # keyboard too — held camera keys (WASD pan, Q/E zoom) are inert.
    from game.input.modal_state import blocking_modal_open

    blocking = blocking_modal_open(eng)
    im = owner.input_manager
    mmb = bool(getattr(mouse, "middle", False))
    orbiting = bool(getattr(mouse, "right", False)) and not getattr(owner, "_camera_orbit_locked", False)
    min_pitch = getattr(owner, "_cam_min_pitch", None)
    surface = (
        ec is not None and min_pitch is not None
        and owner._camera_active_layer == 0 and not owner._camera_transitioning
    )

    # (a) Managed EditorCamera update: pre-render RMB orbit / MMB drag-pan /
    # z-lerp. Its autonomous post-frame update is disabled (ignore=True) so
    # this is the only lens/pose writer; menus/modal capture freeze it.
    if ec is not None:
        if not getattr(ec, "ignore", False):
            ec.ignore = True  # survive on_enable re-runs — never two owners
        if not (pause_menu_visible or modal):
            # Disable the editor's RMB+WASD/QE flight and dolly. The game
            # already owns these keys, including while rotating or locked.
            if surface:
                move_speed = ec.move_speed
                ec.move_speed = 0.0
                if mmb:
                    start_y = ec.y
            try:
                ec.update()
            except Exception:
                pass
            finally:
                if surface:
                    ec.move_speed = move_speed
            if surface:
                pitch = ec.rotation_x
                if pitch < min_pitch or pitch > 90.0:
                    ec.rotation_x = max(min_pitch, min(90.0, pitch))
                if mmb:
                    _project_surface_drag(ec, start_y)

    # (b) Double-click follow recognition — drain this tick's hero screen-pick
    # events (paired with their REAL input-callback timestamps + pointer).
    follow = owner._cam_follow
    try:
        from game.graphics.ursina_pick import clear_pending_clicks, drain_hero_pick_events

        for hero_id, t_click, vpos in drain_hero_pick_events():
            if owner._cam_dclick.feed(hero_id, t_click, vpos):
                follow.begin(hero_id, _presentation_session_id(eng))
                owner._cam_focus_glide = None
                owner._cam_pan_vel = (0.0, 0.0)
                hud = getattr(eng, "hud", None)
                if hud:
                    hud.add_message("Camera: following hero (pan to cancel)", (100, 200, 255))
        clear_pending_clicks()  # unconsumed metas never pair with a later click
    except Exception:
        pass

    # (c) Zoom request: held Q/E (same multiplicative step + gating as pre-W4),
    # then clamp the REQUEST to the effective 3D limits so no wheel steps
    # accumulate dead behind the FOV 8..95 clamp.
    hk = held_keys
    allow_zoom = (
        not getattr(eng, "paused", False)
        and not pause_menu_visible
        and not chat
        and not blocking
    )
    if allow_zoom:
        zstep = float(config.ZOOM_STEP)
        rate = 3.0 * float(dt or 0.0)  # ~3 UI zoom steps/sec while held (pre-W4 feel)
        if hk.get("e", 0):
            eng.zoom_by(zstep**rate)
        if hk.get("q", 0):
            eng.zoom_by(zstep ** (-rate))
    lo, hi = owner._cam_zoom_bounds
    requested = cam_math.clamp_zoom_request(float(eng.zoom or 1.0), lo, hi)
    if requested != float(eng.zoom or 1.0):
        eng.zoom = requested  # engine.zoom stays the requested zoom (clamped)

    # (d) Shared pan input: keyboard + edge scrolling, one yaw-relative path.
    keys_blocked = chat or pause_menu_visible or modal or blocking
    kx = kz = 0.0
    if not keys_blocked and (surface or not orbiting):
        kx = (1.0 if hk["d"] else 0.0) - (1.0 if hk["a"] else 0.0)
        kz = (1.0 if hk["w"] else 0.0) - (1.0 if hk["s"] else 0.0)
    ex = ez = 0.0
    cache = getattr(owner, "_pointer_cache_result", None)
    pointer_kind = str(cache[1]) if cache else ""
    try:
        edge_allowed = cam_math.edge_scroll_allowed(
            window_focused=im.is_mouse_focused(),
            pointer_inside_window=im.pointer_in_window(),
            pointer_kind=pointer_kind,
            pause_menu_visible=pause_menu_visible,
            modal_overlay_visible=modal,
            chat_active=chat,
            sidebar_drag_active=bool(owner._sidebar_split_drag_active()),
        )
    except Exception:
        edge_allowed = False
    if edge_allowed and not (surface and (mmb or orbiting)):
        px, py = im.get_mouse_pos()
        vw, vh = im.virtual_screen_size()
        ex, ez = cam_math.edge_scroll_vector(px, py, vw, vh)
    ix, iz = cam_math.combine_pan_input(kx, kz, ex, ez)

    # Any intentional manual pan — keys, edge, MMB drag, or RMB+WASD/QE flight —
    # cancels follow and an in-flight focus glide immediately (even held
    # against a map bound: the INPUT is the intent, not the movement).
    rmb_flight = not surface and orbiting and bool(
        hk["w"] or hk["a"] or hk["s"] or hk["d"] or hk.get("q", 0) or hk.get("e", 0)
    )
    if ix != 0.0 or iz != 0.0 or mmb or rmb_flight:
        if follow.active:
            follow.clear()
            hud = getattr(eng, "hud", None)
            if hud:
                hud.add_message("Camera: follow canceled", (100, 200, 255))
        owner._cam_focus_glide = None

    # (e) Integrate the damped pan velocity on the floor pivot.
    pivot = ec if ec is not None else camera
    yaw = float(getattr(pivot, "rotation_y", 0.0) or 0.0)
    ref_fov = float(getattr(owner, "_ursina_reference_fov", 42.0))
    disp_fov = float(getattr(camera, "fov", ref_fov) or ref_fov)
    desired = cam_math.desired_pan_velocity(ix, iz, yaw, disp_fov, ref_fov)
    vel = cam_math.step_velocity(owner._cam_pan_vel, desired, cdt)
    if desired == (0.0, 0.0) and math.hypot(vel[0], vel[1]) < 0.05:
        vel = (0.0, 0.0)  # settle (<0.001 wu/frame): keeps the pointer cache warm
    if vel != (0.0, 0.0):
        pivot.x += vel[0] * cdt
        pivot.z += vel[1] * cdt
    owner._cam_pan_vel = vel

    # (f) Focus glide (~250 ms smoothstep; ordinary Space/recall/castle focus).
    glide = owner._cam_focus_glide
    if glide is not None:
        gx, gz, done = glide.step(cdt)
        pivot.x = gx
        pivot.z = gz
        if done:
            owner._cam_focus_glide = None

    # (g) Follow tracking: displayed hero ground pose, camera-side easing only.
    if follow.active:
        target = _resolve_follow_target(owner, eng, follow)
        if target is None:
            follow.clear()  # death / removal / session change
        else:
            tx, tz, snapped = follow.update_target(target[0], target[1])
            if snapped:
                # W2 relocation / W3 motion-epoch jump: re-anchor immediately,
                # never chase the stale coordinate.
                pivot.x = tx
                pivot.z = tz
                owner._cam_pan_vel = (0.0, 0.0)
            else:
                k = cam_math.exp_blend(cdt, cam_math.FOLLOW_TRACK_TAU_SEC)
                pivot.x += (tx - pivot.x) * k
                pivot.z += (tz - pivot.z) * k

    # (h) Displayed-zoom easing + FOV + cursor-anchored zoom.
    displayed = float(getattr(owner, "_cam_displayed_zoom", requested) or requested)
    new_disp = cam_math.step_displayed_zoom(displayed, requested, cdt)
    if new_disp != displayed or abs(
        cam_math.fov_for_zoom(new_disp, float(getattr(eng, "default_zoom", 1.0) or 1.0), ref_fov)
        - disp_fov
    ) > 1e-6:
        new_fov = cam_math.fov_for_zoom(
            new_disp, float(getattr(eng, "default_zoom", 1.0) or 1.0), ref_fov
        )
        anchor_ok = (
            pointer_kind == "world"
            and not pause_menu_visible
            and not modal
            and owner._cam_focus_glide is None
            and not follow.active
            and int(getattr(owner, "_camera_active_layer", 0)) == 0
            and not bool(getattr(owner, "_camera_transitioning", False))
        )
        if anchor_ok:
            try:
                anchor_ok = bool(im.is_mouse_focused()) and bool(im.pointer_in_window())
            except Exception:
                anchor_ok = False
        if anchor_ok:
            # Bounded fallback (seam map 4): a no-hit/near-horizon ray, a
            # missing lens, or an absurd delta leaves the zoom un-anchored but
            # NEVER aborts the camera phase or teleports the pivot.
            try:
                from game.graphics.ursina_pick import pick_world_xz_on_floor_y0

                if surface:
                    ddx, ddz = _surface_zoom_shift(pivot, new_fov)
                else:
                    pre = pick_world_xz_on_floor_y0()
                    camera.fov = new_fov
                    post = pick_world_xz_on_floor_y0()
                    ddx = ddz = 0.0
                    if pre is not None and post is not None:
                        ddx = pre[0] - post[0]
                        ddz = pre[1] - post[1]
                if math.hypot(ddx, ddz) <= ZOOM_ANCHOR_MAX_SHIFT_WU:
                    pivot.x += ddx
                    pivot.z += ddz
            except Exception:
                camera.fov = new_fov
        else:
            camera.fov = new_fov
    owner._cam_displayed_zoom = new_disp

    # (i) Map-bounds pivot clamp + sticky-overshoot velocity clear.
    cx, cz, cvx, cvz = cam_math.clamp_pivot_and_velocity(
        float(pivot.x), float(pivot.z), owner._cam_pan_vel[0], owner._cam_pan_vel[1],
        owner._cam_world_bounds,
    )
    if cx != float(pivot.x):
        pivot.x = cx
    if cz != float(pivot.z):
        pivot.z = cz
    owner._cam_pan_vel = (cvx, cvz)
    if surface:
        # Orbit around the actual terrain at the clamped focus, including
        # hills outside the castle plateau. Flat/no-heightmap maps return 0.
        from game.graphics.terrain_height import get_terrain_height

        height = get_terrain_height(cx, cz)
        if abs(pivot.y - height) > 1e-6:
            pivot.y = height

    # (j) WK57 Wave 3: camera layer transition lerp — smooth descent/ascent
    # between surface and underground. Runs before terrain clamp so we can
    # override the clamp during underground transitions. (Moved pre-render.)
    if owner._camera_transitioning and owner._camera_transition_target_y is not None:
        dy = owner._camera_transition_target_y - camera.y
        if abs(dy) < 0.5:
            camera.y = owner._camera_transition_target_y
            owner._camera_transitioning = False
            owner._camera_transition_target_y = None
        else:
            step = owner._camera_transition_speed * float(dt or 0.0)
            camera.y += step if dy > 0 else -step

    # (k) WK53 R3 camera terrain clamp (surface layer only — unchanged logic).
    if not owner._camera_transitioning and owner._camera_active_layer == 0:
        try:
            from game.graphics.terrain_height import get_terrain_height, is_initialized as _terrain_ok
            if _terrain_ok():
                cam_wx = float(camera.world_position.x)
                cam_wz = float(camera.world_position.z)
                ground_y = get_terrain_height(cam_wx, cam_wz)
                min_cam_y = ground_y + 1.0  # offset above ground for comfortable feel
                if float(camera.world_position.y) < min_cam_y:
                    camera.world_position = Vec3(cam_wx, min_cam_y, cam_wz)
        except Exception:
            pass

    # (l) WK57 Wave 4: auto-follow the PINNED hero across layer changes
    # (distinct from double-click follow; unchanged logic, moved pre-render).
    if not owner._camera_transitioning:
        try:
            _hud = getattr(eng, 'hud', None)
            _ps = getattr(_hud, '_pin_slot', None) if _hud else None
            _ph_id = getattr(_ps, 'hero_id', None) if _ps else None
            if _ph_id is not None:
                _ph = eng._find_hero_by_id(_ph_id)
                _ph_layer = getattr(_ph, 'layer', 0) if _ph is not None else 0
                _prev_layer = owner._hero_follow_last_layer
                if _prev_layer is not None and _ph_layer != _prev_layer:
                    if _ph_layer == -1 and owner._camera_active_layer == 0:
                        # Hero entered underground — follow
                        from config import UNDERGROUND_DEPTH
                        owner.begin_camera_underground_transition(-(UNDERGROUND_DEPTH - 3.0))
                        print("Camera: Auto-follow underground", flush=True)
                        if _hud:
                            _hud.add_message("Camera: Following hero underground", (100, 200, 255))
                    elif _ph_layer == 0 and owner._camera_active_layer == -1:
                        # Hero returned to surface — follow
                        owner.begin_camera_surface_transition()
                        print("Camera: Auto-follow surface", flush=True)
                        if _hud:
                            _hud.add_message("Camera: Following hero to surface", (100, 200, 255))
                owner._hero_follow_last_layer = _ph_layer
            else:
                owner._hero_follow_last_layer = None
        except Exception:
            pass

    # (m) Keep the EditorCamera dolly target aligned AFTER every pose write —
    # zoom is FOV-driven from engine.zoom, not trackball dolly, and capturing
    # target_z post-clamp stops the old lerp-back fight with the terrain clamp.
    if ec is not None:
        ec.target_z = camera.z

    # (n) Publish the camera layer for renderer visibility + zone fog color.
    _renderer = getattr(owner, 'renderer', None)
    if _renderer is not None:
        _renderer._camera_active_layer = owner._camera_active_layer
    try:
        update_zone_fog_color(
            owner,
            float(camera.world_position.x),
            float(camera.world_position.z),
        )
    except Exception:
        pass

    # (o) Pointer-change-gated hover (shares the pick geometry/eligibility).
    # The hovered unit's id is published to the renderer, whose label pool
    # shows names/gold only over the hovered and selected units.
    try:
        from game.graphics import ursina_app_hover
        ursina_app_hover.update_hover(owner)
        if _renderer is not None:
            _renderer._hovered_unit_id = ursina_app_hover.hovered_unit_id(owner)
    except Exception:
        pass
