"""WK156 / W4: double-click follow — recognition, cancel-on-pan, death/session clears."""
from __future__ import annotations

import os
import types

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from game.graphics import ursina_app_camera_math as m


# ---------------------------------------------------------------------------
# double-click recognition (real input timestamps + pointer travel)
# ---------------------------------------------------------------------------
def test_double_click_same_hero_within_window():
    t = m.DoubleClickTracker()
    assert t.feed("h1", 10.000, (100, 100)) is False
    assert t.feed("h1", 10.200, (103, 102)) is True  # 200 ms, 3.6 px travel


def test_double_click_rejects_slow_second_click():
    t = m.DoubleClickTracker()
    t.feed("h1", 10.0, (100, 100))
    assert t.feed("h1", 10.5, (100, 100)) is False  # 500 ms > 300 ms window


def test_double_click_rejects_pointer_travel():
    t = m.DoubleClickTracker()
    t.feed("h1", 10.0, (100, 100))
    assert t.feed("h1", 10.1, (110, 100)) is False  # 10 px > 6 px window


def test_single_clicks_on_different_heroes_never_follow():
    t = m.DoubleClickTracker()
    assert t.feed("h1", 10.00, (100, 100)) is False
    assert t.feed("h2", 10.10, (100, 100)) is False  # different hero resets
    assert t.feed("h2", 10.20, (100, 100)) is True   # but h2+h2 still works


def test_triple_click_fires_exactly_once():
    t = m.DoubleClickTracker()
    t.feed("h1", 10.00, (0, 0))
    assert t.feed("h1", 10.10, (0, 0)) is True
    assert t.feed("h1", 10.20, (0, 0)) is False  # consumed — no re-trigger chain


# ---------------------------------------------------------------------------
# follow state: identity, relocation snap, clear semantics
# ---------------------------------------------------------------------------
def test_follow_keeps_stable_identity_not_objects():
    f = m.FollowState()
    f.begin("h7", session_id=42)
    assert f.active and f.hero_id == "h7" and f.session_id == 42
    f.clear()
    assert not f.active and f.hero_id is None and f.last_target is None


def test_follow_snap_on_relocation_jump():
    f = m.FollowState()
    f.begin("h1", 1)
    _, _, snapped = f.update_target(10.0, -10.0)
    assert snapped is False  # first sample never snaps
    _, _, snapped = f.update_target(10.2, -10.1)
    assert snapped is False  # ordinary movement
    _, _, snapped = f.update_target(30.0, -40.0)
    assert snapped is True   # relocation/motion-epoch jump > 3 wu → re-anchor


# ---------------------------------------------------------------------------
# live resolver: death / removal / session change / displayed-pose preference
# ---------------------------------------------------------------------------
def _owner_with_feed(feed):
    return types.SimpleNamespace(
        renderer=types.SimpleNamespace(
            _instanced_unit_renderer=types.SimpleNamespace(label_sources=feed)
        )
    )


def _engine(session, hero):
    return types.SimpleNamespace(
        _combat_presentation=types.SimpleNamespace(session_id=session),
        _find_hero_by_id=lambda hid: hero if hero is not None and str(getattr(hero, "hero_id", "")) == str(hid) else None,
    )


def _hero(hid, x=320.0, y=640.0, alive=True, hp=50):
    return types.SimpleNamespace(hero_id=hid, x=x, y=y, is_alive=alive, hp=hp)


def test_resolver_uses_displayed_pose_when_rendered():
    from game.graphics.ursina_app_camera import _resolve_follow_target

    f = m.FollowState()
    f.begin("h1", session_id=7)
    dto = types.SimpleNamespace(entity_id="h1")
    owner = _owner_with_feed([("hero", dto, (12.5, 0.4, -8.25))])
    eng = _engine(7, _hero("h1"))
    assert _resolve_follow_target(owner, eng, f) == (12.5, -8.25)


def test_resolver_falls_back_to_sim_pose_when_not_rendered():
    from game.graphics.ursina_app_camera import _resolve_follow_target

    f = m.FollowState()
    f.begin("h1", session_id=7)
    owner = _owner_with_feed([])
    eng = _engine(7, _hero("h1", x=320.0, y=640.0))
    # sim px -> world: (320/32, -640/32)
    assert _resolve_follow_target(owner, eng, f) == (10.0, -20.0)


def test_resolver_clears_on_death_removal_and_session_change():
    from game.graphics.ursina_app_camera import _resolve_follow_target

    f = m.FollowState()
    f.begin("h1", session_id=7)
    owner = _owner_with_feed([])
    assert _resolve_follow_target(owner, _engine(7, _hero("h1", alive=False)), f) is None
    assert _resolve_follow_target(owner, _engine(7, _hero("h1", hp=0)), f) is None
    assert _resolve_follow_target(owner, _engine(7, None), f) is None       # removed
    assert _resolve_follow_target(owner, _engine(8, _hero("h1")), f) is None  # new session


# ---------------------------------------------------------------------------
# pan-cancel contract: intent, not movement — including input held at a bound
# ---------------------------------------------------------------------------
def test_pan_input_at_bound_is_still_manual_intent():
    """Velocity may be zeroed at a map bound, but the pressed key remains a
    cancel signal: the cancel test in the rig keys off the INPUT vector, which
    combine_pan_input keeps nonzero regardless of the bound clamp."""
    ix, iz = m.combine_pan_input(-1.0, 0.0, 0.0, 0.0)
    assert (ix, iz) != (0.0, 0.0)
    x, z, vx, vz = m.clamp_pivot_and_velocity(0.0, -10.0, -55.0, 0.0, (0.0, 250.0, -250.0, 0.0))
    assert vx == 0.0          # movement suppressed...
    assert (ix, iz) != (0.0, 0.0)  # ...but the intent signal survives
