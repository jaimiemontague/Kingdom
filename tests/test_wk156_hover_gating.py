"""WK156 / W4: hover — pointer-change gating, revalidation, never-hidden-actors."""
from __future__ import annotations

import os
import types

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from game.graphics import ursina_app_hover as hv


class _Ring:
    def __init__(self):
        self.enabled = False
        self.position = None
        self.scale = None


class _IM:
    def __init__(self):
        self.mouse_pos = (960, 540)

    def is_mouse_focused(self):
        return True

    def pointer_in_window(self):
        return True

    def get_mouse_pos(self):
        return self.mouse_pos

    def virtual_screen_size(self):
        return (1920, 1080)


def _mk_owner(feed):
    eng = types.SimpleNamespace(
        pause_menu=types.SimpleNamespace(visible=False),
        hud=None,
        paused=False,
        building_menu=types.SimpleNamespace(selected_building=None),
        input_handler=types.SimpleNamespace(pending_bounty_reward=None),
    )
    owner = types.SimpleNamespace(
        engine=eng,
        input_manager=_IM(),
        renderer=types.SimpleNamespace(
            _instanced_unit_renderer=types.SimpleNamespace(label_sources=feed)
        ),
        _pointer_cache_result=((960, 540), "world", None, 0.0, 0.0),
    )
    return owner


def _prime_ring(owner):
    state = hv._ensure_state(owner)
    state["ring"] = _Ring()
    return state


def test_hover_queries_on_pointer_change_and_sets_target(monkeypatch):
    dto = types.SimpleNamespace(entity_id="h1")
    owner = _mk_owner([("hero", dto, (1.0, 0.4, -1.0))])
    state = _prime_ring(owner)
    calls = []

    def fake_query(ptr, *, virtual_w, virtual_h, max_candidates):
        calls.append(ptr)
        return ("hero", "h1", (1.0, 0.4, -1.0), 0.465)

    import game.graphics.ursina_pick as up

    monkeypatch.setattr(up, "hover_query", fake_query)
    hv.update_hover(owner)
    assert state["target"] == ("hero", "h1")
    assert state["ring"].enabled is True
    # Same pointer + same camera signature: NO second broad query this frame.
    monkeypatch.setattr(hv, "_camera_sig", lambda: state["last_cam_sig"])
    before = len(calls)
    monkeypatch.setattr(
        up, "_project_world_to_virtual", lambda *a: (960.0, 540.0)
    )
    monkeypatch.setattr(up, "unit_half_extents_wu", lambda k, d: (0.465, 0.465))
    hv.update_hover(owner)
    assert len(calls) == before  # gated: only cheap revalidation ran
    assert state["ring"].enabled is True


def test_hover_clears_when_target_leaves_displayed_feed(monkeypatch):
    """Death / fog / interior / layer-hide remove the unit from the feed —
    revalidation must clear the ring (no stale hover on hidden actors)."""
    dto = types.SimpleNamespace(entity_id="h1")
    feed = [("hero", dto, (1.0, 0.4, -1.0))]
    owner = _mk_owner(feed)
    state = _prime_ring(owner)
    import game.graphics.ursina_pick as up

    monkeypatch.setattr(
        up,
        "hover_query",
        lambda ptr, **k: ("hero", "h1", (1.0, 0.4, -1.0), 0.465),
    )
    hv.update_hover(owner)
    assert state["target"] == ("hero", "h1")
    feed.clear()  # unit despawned / fogged / entered a building
    monkeypatch.setattr(hv, "_camera_sig", lambda: state["last_cam_sig"])
    hv.update_hover(owner)
    assert state["target"] is None
    assert state["ring"].enabled is False


def test_hover_suppressed_over_hud_menus_pause_and_placement():
    dto = types.SimpleNamespace(entity_id="h1")
    cases = [
        lambda o: setattr(o.engine.pause_menu, "visible", True),
        lambda o: setattr(o.engine, "paused", True),
        lambda o: setattr(o.engine.building_menu, "selected_building", "inn"),
        lambda o: setattr(o.engine.input_handler, "pending_bounty_reward", 50),
        lambda o: setattr(o, "_pointer_cache_result", ((5, 5), "ui", None, 0.0, 0.0)),
    ]
    for mutate in cases:
        owner = _mk_owner([("hero", dto, (1.0, 0.4, -1.0))])
        state = _prime_ring(owner)
        state["target"] = ("hero", "h1")
        state["ring"].enabled = True
        mutate(owner)
        hv.update_hover(owner)
        assert state["target"] is None
        assert state["ring"].enabled is False


def test_recorded_budget_constants():
    """The seam map requires the actual cap/refresh rate to be declared."""
    assert hv.HOVER_MAX_CANDIDATES == 160
    assert hv.HOVER_REFRESH_SEC == 0.15
