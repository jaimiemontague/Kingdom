"""WK158 W6 — sky/horizon capture patch (import before main).

Registered Ursina capture scenario ``wk158_sky_horizon`` (see
``tools/screenshot_scenarios.py:URSINA_CAPTURE_SCENARIOS``). The default
capture framing is too top-down (~39 deg rig pitch) to ever show the W6 sky
card / horizon fog / world-edge fade — this patch tilts the wk156
EditorCamera rig to a LOW pitch so the frame contains sky + horizon + the
map edge, and widens the lens by lowering ``engine.zoom``.

The patch only writes the rig pose (re-stamped after every sim tick so the
camera-feel systems cannot ease it back); it touches no sim state and no
renderer internals. PM framing knobs (env, no code edits):

  KINGDOM_WK158_SKY_PITCH   rig pitch degrees (default 13.0 — low oblique;
                            try 8-20; the default gameplay rig sits at ~39)
  KINGDOM_WK158_SKY_YAW     rig yaw degrees (default 25.0; rotate to aim at
                            a biome/map edge of interest)
  KINGDOM_WK158_SKY_ZOOM    engine.zoom override (default 0.6 — wider than
                            default; lower = wider lens, more horizon)

Scenario env (set by run_ursina_capture_once, not here):
KINGDOM_URSINA_REVEAL_ON_START=1 (fog opened so the edge fade reads) and
KINGDOM_URSINA_FPS_OVERLAY=0 (clean presentation frame). Run WITHOUT
reveal for the fog-of-war-dominant void-vs-horizon comparison shot.

Agent 09 (wk158 W6); tools/ is Agent 12's domain — flagged for review, same
pattern as the existing wk67/wk122 capture patches.
"""
from __future__ import annotations

import os


def _f(name: str, default: float) -> float:
    try:
        raw = os.environ.get(name, "").strip()
        return float(raw) if raw else float(default)
    except Exception:
        return float(default)


def _apply_sky_pose(app) -> None:
    try:
        from ursina import Vec3

        pitch = _f("KINGDOM_WK158_SKY_PITCH", 13.0)
        yaw = _f("KINGDOM_WK158_SKY_YAW", 25.0)
        ec = getattr(app, "_editor_camera", None)
        if ec is not None:
            ec.rotation = Vec3(pitch, yaw, 0.0)
    except Exception:
        pass


def apply_patch() -> None:
    from game.graphics import ursina_app as ua

    orig_init = ua.UrsinaApp.__init__

    def patched_init(self, ai_controller_factory):
        orig_init(self, ai_controller_factory)

        try:
            zoom = _f("KINGDOM_WK158_SKY_ZOOM", 0.6)
            if zoom > 0:
                self.engine.zoom = zoom
        except Exception:
            pass
        _apply_sky_pose(self)

        orig_tick = self.engine.tick_simulation

        def patched_tick(dt):
            result = orig_tick(dt)
            _apply_sky_pose(self)
            return result

        self.engine.tick_simulation = patched_tick
        print(
            "[wk158-sky-capture] rig pitch="
            f"{_f('KINGDOM_WK158_SKY_PITCH', 13.0):.1f} "
            f"yaw={_f('KINGDOM_WK158_SKY_YAW', 25.0):.1f} "
            f"zoom={_f('KINGDOM_WK158_SKY_ZOOM', 0.6):.2f}",
            flush=True,
        )

    ua.UrsinaApp.__init__ = patched_init


apply_patch()
