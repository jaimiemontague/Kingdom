"""WK156 / W4: pan math — yaw-relative basis, FOV scaling, damping, dt clamp, bounds."""
from __future__ import annotations

import math

import pytest

import config
from game.graphics import ursina_app_camera_math as m


# --- dt clamp ---------------------------------------------------------------
@pytest.mark.parametrize(
    "raw,expected",
    [
        (0.016, 0.016),
        (0.050, 0.050),
        (0.200, 0.050),   # hitch: clamped to the 50 ms max input delta
        (10.0, 0.050),
        (0.0, 0.0),
        (-0.3, 0.0),      # never negative
        (float("nan"), 0.0),
        (float("inf"), 0.0),
        (None, 0.0),
    ],
)
def test_clamp_dt(raw, expected):
    assert m.clamp_dt(raw) == pytest.approx(expected)


# --- yaw-relative basis ------------------------------------------------------
def test_pan_basis_yaw_zero_matches_pre_w4_mapping():
    (fx, fz), (rx, rz) = m.pan_basis_from_yaw_deg(0.0)
    # W = +Z (north/up-screen), D = +X — the pre-W4 key mapping.
    assert (fx, fz) == pytest.approx((0.0, 1.0))
    assert (rx, rz) == pytest.approx((1.0, 0.0))


def test_pan_basis_rotates_with_yaw():
    (fx, fz), (rx, rz) = m.pan_basis_from_yaw_deg(90.0)
    assert (fx, fz) == pytest.approx((1.0, 0.0), abs=1e-9)   # forward now +X
    assert (rx, rz) == pytest.approx((0.0, -1.0), abs=1e-9)  # right now -Z
    (fx, fz), _ = m.pan_basis_from_yaw_deg(180.0)
    assert (fx, fz) == pytest.approx((0.0, -1.0), abs=1e-9)  # fully reversed


def test_equal_directional_meaning_after_orbit():
    """Pressing W always pans up-screen: the world vector follows the yaw."""
    for yaw in (0.0, 37.5, 90.0, 215.0, 359.0):
        vx, vz = m.desired_pan_velocity(0.0, 1.0, yaw, 42.0, 42.0)
        f, _ = m.pan_basis_from_yaw_deg(yaw)
        assert (vx, vz) == pytest.approx(
            (f[0] * m.PAN_REFERENCE_SPEED_WU, f[1] * m.PAN_REFERENCE_SPEED_WU)
        )


# --- diagonal normalization ----------------------------------------------------
def test_diagonals_do_not_accelerate():
    ix, iz = m.combine_pan_input(1.0, 1.0, 0.0, 0.0)
    assert math.hypot(ix, iz) == pytest.approx(1.0)
    # Corner edge + keys together still cap at unit magnitude per axis then norm.
    ix, iz = m.combine_pan_input(1.0, 1.0, 1.0, 1.0)
    assert math.hypot(ix, iz) == pytest.approx(1.0)


# --- FOV speed scaling -----------------------------------------------------------
def test_fov_scale_reference_is_unity():
    assert m.fov_pan_scale(42.0, 42.0) == pytest.approx(1.0)


def test_fov_scale_far_view_faster_near_view_slower():
    far = m.fov_pan_scale(95.0, 42.0)
    near = m.fov_pan_scale(8.0, 42.0)
    assert far > 2.0           # zoomed out traverses much more ground/sec
    assert near < 0.25         # zoomed in slows down proportionally
    assert far == pytest.approx(math.tan(math.radians(47.5)) / math.tan(math.radians(21.0)))


# --- velocity damping curve ---------------------------------------------------------
def test_velocity_damping_reaches_63pct_after_one_tau():
    vel = (0.0, 0.0)
    target = (55.0, 0.0)
    # Integrate exactly one time constant in small steps.
    steps = 120
    dt = m.PAN_VELOCITY_TAU_SEC / steps
    for _ in range(steps):
        vel = m.step_velocity(vel, target, dt)
    assert vel[0] / target[0] == pytest.approx(1.0 - math.exp(-1.0), rel=1e-3)


def test_velocity_decays_after_release():
    vel = (55.0, 0.0)
    for _ in range(120):
        vel = m.step_velocity(vel, (0.0, 0.0), m.PAN_VELOCITY_TAU_SEC / 30)
    # After 4 time constants: under 2% residual.
    assert abs(vel[0]) < 55.0 * 0.02


# --- map bounds ----------------------------------------------------------------------
def test_map_world_bounds_match_config_extents():
    min_x, max_x, min_z, max_z = m.map_world_bounds()
    # sim px -> world: x = px/32 (positive), z = -px/32 (negative).
    assert min_x == pytest.approx(0.0)
    assert max_x == pytest.approx(config.MAP_WIDTH * config.TILE_SIZE / 32.0)
    assert max_z == pytest.approx(0.0)
    assert min_z == pytest.approx(-config.MAP_HEIGHT * config.TILE_SIZE / 32.0)


def test_bounds_clamp_zeroes_outward_velocity_only():
    bounds = (0.0, 250.0, -250.0, 0.0)
    # Pressing west at the west bound: position clamps, outward vx clears.
    x, z, vx, vz = m.clamp_pivot_and_velocity(-5.0, -10.0, -30.0, 4.0, bounds)
    assert (x, z) == (0.0, -10.0)
    assert vx == 0.0 and vz == 4.0
    # Inward velocity at the bound is preserved (no sticky edge).
    x, z, vx, vz = m.clamp_pivot_and_velocity(0.0, -10.0, 12.0, 0.0, bounds)
    assert vx == 12.0
    # North-east corner.
    x, z, vx, vz = m.clamp_pivot_and_velocity(260.0, 3.0, 9.0, 9.0, bounds)
    assert (x, z) == (250.0, 0.0)
    assert vx == 0.0 and vz == 0.0


# --- focus glide ---------------------------------------------------------------------
def test_focus_glide_is_bounded_and_monotone():
    g = m.FocusGlide(start_x=0.0, start_z=0.0, target_x=10.0, target_z=-20.0)
    xs = []
    done = False
    t = 0.0
    while not done and t < 1.0:
        x, z, done = g.step(0.016)
        xs.append(x)
        t += 0.016
    assert done
    assert t <= m.FOCUS_GLIDE_SEC + 0.032  # ~250 ms, bounded
    assert xs == sorted(xs)                 # smoothstep: monotone approach
    assert xs[-1] == pytest.approx(10.0)
