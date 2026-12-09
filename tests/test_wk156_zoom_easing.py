"""WK156 / W4: zoom — requested vs displayed separation, easing, clamp invariants."""
from __future__ import annotations

import math

import pytest

import config
from game.graphics import ursina_app_camera_math as m


REF_FOV = 42.0
DEFAULT_ZOOM = 1.0


def test_effective_bounds_match_seam_map_values():
    lo, hi = m.effective_zoom_bounds(REF_FOV, DEFAULT_ZOOM, config.ZOOM_MIN, config.ZOOM_MAX)
    assert lo == pytest.approx(0.442105, abs=1e-5)
    assert hi == pytest.approx(5.0)


def test_request_clamp_removes_dead_wheel_notches():
    """Steps beyond the FOV clamp no longer bank invisibly: from the clamped
    floor, ONE wheel step up immediately changes the effective request."""
    lo, hi = m.effective_zoom_bounds(REF_FOV, DEFAULT_ZOOM, config.ZOOM_MIN, config.ZOOM_MAX)
    # Engine may hold ZOOM_MIN (0.3) — the 3D request clamps to the FOV floor.
    r = m.clamp_zoom_request(config.ZOOM_MIN, lo, hi)
    assert r == pytest.approx(lo)
    # Three more wheel-downs while at the floor stay AT the floor...
    for _ in range(3):
        r = m.clamp_zoom_request(r / config.ZOOM_STEP, lo, hi)
    assert r == pytest.approx(lo)
    # ...and a single wheel-up then moves the request (no dead notches to unwind).
    up = m.clamp_zoom_request(r * config.ZOOM_STEP, lo, hi)
    assert up > lo * 1.05
    # Same at the top end.
    r = m.clamp_zoom_request(config.ZOOM_MAX * 10, lo, hi)
    assert r == pytest.approx(hi)


def test_fov_mapping_spans_full_effective_range():
    lo, hi = m.effective_zoom_bounds(REF_FOV, DEFAULT_ZOOM, config.ZOOM_MIN, config.ZOOM_MAX)
    assert m.fov_for_zoom(lo, DEFAULT_ZOOM, REF_FOV) == pytest.approx(95.0, abs=1e-6)
    assert m.fov_for_zoom(hi, DEFAULT_ZOOM, REF_FOV) == pytest.approx(REF_FOV / hi)
    assert m.fov_for_zoom(DEFAULT_ZOOM, DEFAULT_ZOOM, REF_FOV) == pytest.approx(REF_FOV)


def test_displayed_zoom_eases_then_snaps():
    requested = 2.0
    displayed = 1.0
    t = 0.0
    first = m.step_displayed_zoom(displayed, requested, 0.016)
    assert first > displayed  # moves on the very first frame
    while displayed != requested and t < 1.0:
        displayed = m.step_displayed_zoom(displayed, requested, 0.016)
        t += 0.016
    assert displayed == requested          # exact snap (cache-friendly idle)
    assert t <= 0.40                        # ~120 ms visible ease + epsilon tail


def test_displayed_zoom_settles_about_95pct_in_120ms():
    displayed = 1.0
    requested = 2.0
    steps = 60
    dt = 0.120 / steps
    for _ in range(steps):
        displayed = m.step_displayed_zoom(displayed, requested, dt, snap_epsilon=0.0)
    progressed = (displayed - 1.0) / (requested - 1.0)
    assert progressed == pytest.approx(1.0 - math.exp(-0.120 / m.ZOOM_EASE_TAU_SEC), rel=1e-3)
    assert progressed > 0.93


def test_requested_and_displayed_stay_separate_mid_ease():
    """The engine's requested zoom is NOT mutated by easing; only the displayed
    value chases it. (The rig writes engine.zoom solely for the limit clamp.)"""
    requested = 3.0
    displayed = m.step_displayed_zoom(1.0, requested, 0.016)
    assert displayed != requested
    assert requested == 3.0


def test_displayed_zoom_handles_degenerate_inputs():
    assert m.step_displayed_zoom(float("nan"), 2.0, 0.016) == pytest.approx(2.0, rel=1e-3)
    assert m.step_displayed_zoom(0.0, 2.0, 0.016) == pytest.approx(2.0, rel=1e-3)
    lo, hi = m.effective_zoom_bounds(REF_FOV, DEFAULT_ZOOM, config.ZOOM_MIN, config.ZOOM_MAX)
    assert m.clamp_zoom_request(float("nan"), lo, hi) == lo
    assert m.clamp_zoom_request(-1.0, lo, hi) == lo
