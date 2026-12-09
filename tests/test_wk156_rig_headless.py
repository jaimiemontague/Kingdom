"""WK156 / W4: headless drive of the LIVE camera phase (``update_camera_rig``).

Drives the real rig function with a stub owner/EditorCamera (no window, no
GPU): edge-scroll pan with the 120 ms damping, settle-to-zero, map-bounds
clamp with outward-velocity clear, displayed-zoom easing + dead-notch request
clamp, the 50 ms dt clamp under a hitch, the ~250 ms focus glide, pause-menu
suppression of pan AND the managed EditorCamera update, follow tracking to the
displayed pose, and the cancel/clear lifecycle.
"""
from __future__ import annotations

import os
import types

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

pygame.init()

from game.graphics import ursina_app_camera as cm


class _IM:
    def __init__(self):
        self.mouse_pos = (960, 540)
        self.focused = True
        self.inside = True

    def is_mouse_focused(self):
        return self.focused

    def pointer_in_window(self):
        return self.inside

    def get_mouse_pos(self):
        return self.mouse_pos

    def virtual_screen_size(self):
        return (1920, 1080)


class _EC:
    def __init__(self):
        self.x = 125.0
        self.z = -125.0
        self.rotation_y = 0.0
        self.ignore = False
        self.target_z = 0.0
        self.updates = 0

    def update(self):
        self.updates += 1


def _mk_engine(menu_visible=False):
    return types.SimpleNamespace(
        zoom=1.0,
        default_zoom=1.0,
        paused=False,
        pause_menu=types.SimpleNamespace(visible=menu_visible),
        hud=None,
        _command_mode=False,
        zoom_by=lambda f: None,
        _find_hero_by_id=lambda hid: None,
        _combat_presentation=types.SimpleNamespace(session_id=1),
    )


def _mk_owner(eng):
    return types.SimpleNamespace(
        engine=eng,
        input_manager=_IM(),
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


def _point_at(owner, px, py, kind="world"):
    owner.input_manager.mouse_pos = (px, py)
    owner._pointer_cache_result = ((px, py), kind, None, 0.0, 0.0)


def test_edge_scroll_pans_west_with_managed_ec_update():
    owner = _mk_owner(_mk_engine())
    _point_at(owner, 10, 540)  # left edge
    for _ in range(60):
        cm.update_camera_rig(owner, 1 / 60)
    ec = owner._editor_camera
    assert ec.updates == 60                 # managed update ran once per frame
    assert ec.ignore is True                # autonomous update stays disabled
    assert ec.x < 95.0                       # ~55 wu/s westward after damping
    assert abs(ec.z + 125.0) < 1e-6          # pure west, no drift


def test_velocity_settles_to_exact_zero_after_release():
    owner = _mk_owner(_mk_engine())
    _point_at(owner, 10, 540)
    for _ in range(60):
        cm.update_camera_rig(owner, 1 / 60)
    _point_at(owner, 960, 540)  # release
    for _ in range(70):
        cm.update_camera_rig(owner, 1 / 60)
    assert owner._cam_pan_vel == (0.0, 0.0)  # exact settle keeps caches warm


def test_map_bound_stops_pivot_and_clears_outward_velocity():
    owner = _mk_owner(_mk_engine())
    _point_at(owner, 0, 540)
    for _ in range(600):
        cm.update_camera_rig(owner, 1 / 60)
    assert owner._editor_camera.x == 0.0
    assert owner._cam_pan_vel[0] == 0.0      # no sticky overshoot at the edge


def test_edge_scroll_suppressed_over_hud_and_unfocused():
    owner = _mk_owner(_mk_engine())
    _point_at(owner, 10, 540, kind="ui")     # pointer over opaque HUD chrome
    for _ in range(30):
        cm.update_camera_rig(owner, 1 / 60)
    assert owner._editor_camera.x == 125.0
    _point_at(owner, 10, 540, kind="world")
    owner.input_manager.focused = False      # alt-tabbed
    for _ in range(30):
        cm.update_camera_rig(owner, 1 / 60)
    assert owner._editor_camera.x == 125.0


def test_displayed_zoom_eases_and_requests_clamp_to_effective_floor():
    eng = _mk_engine()
    owner = _mk_owner(eng)
    cm.update_camera_rig(owner, 1 / 60)
    eng.zoom = 2.0
    for _ in range(5):
        cm.update_camera_rig(owner, 1 / 60)
    assert 1.0 < owner._cam_displayed_zoom < 2.0   # requested vs displayed split
    for _ in range(60):
        cm.update_camera_rig(owner, 1 / 60)
    assert owner._cam_displayed_zoom == 2.0
    eng.zoom = 0.3                                   # below the FOV-95 floor
    cm.update_camera_rig(owner, 1 / 60)
    assert eng.zoom == pytest.approx(0.4421052631578947)  # no dead notches


def test_hitch_frame_pans_at_most_50ms_worth():
    owner = _mk_owner(_mk_engine())
    _point_at(owner, 10, 540)
    cm.update_camera_rig(owner, 0.5)  # one 500 ms hitch frame
    moved = 125.0 - owner._editor_camera.x
    assert moved <= 55.0 * 0.05 + 1e-6


def test_focus_glide_takes_about_250ms_and_cancels_follow():
    owner = _mk_owner(_mk_engine())
    cm.update_camera_rig(owner, 1 / 60)
    owner._cam_follow.begin("h9", 1)
    cm._recenter_editor_camera_to_sim_xy(owner, 6400.0, 6400.0)  # world (200,-200)
    assert not owner._cam_follow.active
    assert owner._cam_focus_glide is not None
    frames = 0
    while owner._cam_focus_glide is not None and frames < 60:
        cm.update_camera_rig(owner, 1 / 60)
        frames += 1
    ec = owner._editor_camera
    assert ec.x == pytest.approx(200.0) and ec.z == pytest.approx(-200.0)
    assert 10 <= frames <= 20  # ~250 ms at 60 fps


def test_focus_snap_env_hatch(monkeypatch):
    monkeypatch.setenv("KINGDOM_URSINA_FOCUS_SNAP", "1")
    owner = _mk_owner(_mk_engine())
    cm.update_camera_rig(owner, 1 / 60)
    cm._recenter_editor_camera_to_sim_xy(owner, 6400.0, 6400.0)
    assert owner._cam_focus_glide is None
    assert owner._editor_camera.position == cm.Vec3(200.0, 0.0, -200.0)


def test_pause_menu_freezes_pan_and_managed_ec_update():
    owner = _mk_owner(_mk_engine(menu_visible=True))
    _point_at(owner, 10, 540)
    for _ in range(30):
        cm.update_camera_rig(owner, 1 / 60)
    assert owner._editor_camera.x == 125.0
    assert owner._editor_camera.updates == 0


def test_follow_tracks_displayed_pose_then_clears_on_death():
    eng = _mk_engine()
    hero = types.SimpleNamespace(hero_id="h5", x=1600.0, y=1600.0, is_alive=True, hp=10)
    eng._find_hero_by_id = lambda hid: hero if hid == "h5" else None
    owner = _mk_owner(eng)
    dto = types.SimpleNamespace(entity_id="h5")
    owner.renderer = types.SimpleNamespace(
        _instanced_unit_renderer=types.SimpleNamespace(
            label_sources=[("hero", dto, (50.0, 0.5, -50.0))]
        ),
        _camera_active_layer=0,
    )
    cm.update_camera_rig(owner, 1 / 60)
    owner._cam_follow.begin("h5", 1)
    for _ in range(120):
        cm.update_camera_rig(owner, 1 / 60)
    ec = owner._editor_camera
    assert abs(ec.x - 50.0) < 1.0 and abs(ec.z + 50.0) < 1.0
    hero.is_alive = False
    cm.update_camera_rig(owner, 1 / 60)
    assert not owner._cam_follow.active


def test_wasd_press_cancels_follow(monkeypatch):
    eng = _mk_engine()
    hero = types.SimpleNamespace(hero_id="h5", x=1600.0, y=1600.0, is_alive=True, hp=10)
    eng._find_hero_by_id = lambda hid: hero if hid == "h5" else None
    owner = _mk_owner(eng)
    cm.update_camera_rig(owner, 1 / 60)
    owner._cam_follow.begin("h5", 1)

    class _HK(dict):
        def __missing__(self, k):
            return 1 if k == "w" else 0

        def get(self, k, d=0):
            return 1 if k == "w" else 0

    monkeypatch.setattr(cm, "held_keys", _HK())
    cm.update_camera_rig(owner, 1 / 60)
    assert not owner._cam_follow.active


def test_relocation_jump_snaps_pivot_immediately():
    eng = _mk_engine()
    hero = types.SimpleNamespace(hero_id="h5", x=1600.0, y=1600.0, is_alive=True, hp=10)
    eng._find_hero_by_id = lambda hid: hero if hid == "h5" else None
    owner = _mk_owner(eng)
    dto = types.SimpleNamespace(entity_id="h5")
    feed = [("hero", dto, (50.0, 0.5, -50.0))]
    owner.renderer = types.SimpleNamespace(
        _instanced_unit_renderer=types.SimpleNamespace(label_sources=feed),
        _camera_active_layer=0,
    )
    cm.update_camera_rig(owner, 1 / 60)
    owner._cam_follow.begin("h5", 1)
    for _ in range(10):
        cm.update_camera_rig(owner, 1 / 60)
    feed[0] = ("hero", dto, (120.0, 0.5, -30.0))  # forced relocation (> 3 wu jump)
    cm.update_camera_rig(owner, 1 / 60)
    ec = owner._editor_camera
    assert ec.x == pytest.approx(120.0) and ec.z == pytest.approx(-30.0)
    assert owner._cam_pan_vel == (0.0, 0.0)
