"""WK156 / W4: picking — displayed poses, stubbed lens, hero preference, tie-break,
fog/interior exclusion, legacy radius contract, click-meta pairing."""
from __future__ import annotations

import os
import types

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from game.graphics import ursina_pick as up


# ---------------------------------------------------------------------------
# stubbed lens: world (x, y, z) -> virtual px via a fixed 10 px/world-unit map
# ---------------------------------------------------------------------------
_PX_PER_WU = 10.0


def _stub_project(wx, wy, wz, virtual_w, virtual_h):
    return (960.0 + wx * _PX_PER_WU, 540.0 - wz * _PX_PER_WU - wy * 0.0)


class _Vec:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


def _stub_axes():
    return _Vec(1.0, 0.0, 0.0), _Vec(0.0, 1.0, 0.0)


class _Ent:
    def __init__(self, eid, x=0.0, y=0.0, *, alive=True, hp=100, layer=0, size=18):
        self.entity_id = eid
        self.x = x
        self.y = y
        self.is_alive = alive
        self.hp = hp
        self.layer = layer
        self.size = size


class _Hero(_Ent):
    def __init__(self, hid, x=0.0, y=0.0, **kw):
        super().__init__(hid, x, y, **kw)
        self.hero_id = hid
        self.hero_class = "warrior"
        self.is_inside_building = False
        self.inside_building = None


def _dto(eid, size=18):
    return types.SimpleNamespace(entity_id=eid, size=size)


def _install_env(monkeypatch, label_sources, world=None, active_layer=0):
    renderer = types.SimpleNamespace(
        _instanced_unit_renderer=types.SimpleNamespace(label_sources=label_sources),
        _camera_active_layer=active_layer,
    )
    engine = types.SimpleNamespace(world=world)
    monkeypatch.setattr(up, "_pick_env_provider", lambda: (engine, renderer))
    monkeypatch.setattr(up, "_project_world_to_virtual", _stub_project)
    monkeypatch.setattr(up, "_camera_right_up_world", _stub_axes)
    return engine, renderer


@pytest.fixture(autouse=True)
def _clean_click_state():
    up.clear_pending_clicks()
    up.drain_hero_pick_events()
    yield
    up.clear_pending_clicks()
    up.drain_hero_pick_events()


# ---------------------------------------------------------------------------
# displayed-pose path
# ---------------------------------------------------------------------------
def test_moving_target_click_hits_displayed_not_live_position(monkeypatch):
    """The sprite the player SEES (blended displayed pose) is clickable even
    when the live sim position has already moved on."""
    hero = _Hero("h1", x=5000.0, y=5000.0)  # live sim pos: far away on screen
    displayed = ("hero", _dto("h1"), (3.0, 0.4, -2.0))  # what was drawn
    _install_env(monkeypatch, [displayed])
    click = _stub_project(3.0, 0.4, -2.0, 1920, 1080)
    hit = up.pick_unit_at_screen((int(click[0]), int(click[1])), heroes=[hero])
    assert hit == ("hero", hero)


def test_hero_preference_on_overlap(monkeypatch):
    hero = _Hero("h1")
    enemy = _Ent("e1")
    sources = [
        ("hero", _dto("h1"), (0.0, 0.4, 0.0)),
        ("enemy", _dto("e1"), (0.05, 0.4, 0.0)),  # enemy center CLOSER to click
    ]
    _install_env(monkeypatch, sources)
    cx, cy = _stub_project(0.05, 0.4, 0.0, 1920, 1080)
    hit = up.pick_unit_at_screen((int(cx), int(cy)), heroes=[hero], enemies=[enemy])
    assert hit == ("hero", hero)


def test_deterministic_tie_break_is_order_independent(monkeypatch):
    a = _Ent("e-aaa")
    b = _Ent("e-bbb")
    s1 = [("enemy", _dto("e-aaa"), (1.0, 0.4, 0.0)), ("enemy", _dto("e-bbb"), (1.0, 0.4, 0.0))]
    s2 = list(reversed(s1))
    click = _stub_project(1.0, 0.4, 0.0, 1920, 1080)
    pos = (int(click[0]), int(click[1]))
    _install_env(monkeypatch, s1)
    first = up.pick_unit_at_screen(pos, enemies=[a, b])
    _install_env(monkeypatch, s2)
    second = up.pick_unit_at_screen(pos, enemies=[b, a])
    assert first is not None and second is not None
    assert first[1].entity_id == second[1].entity_id == "e-aaa"  # stable id order


def test_fog_or_interior_hidden_actor_is_unpickable(monkeypatch):
    """An actor the renderer did NOT draw (fog/interior/layer/entry-fade — it
    is absent from the displayed feed) cannot be picked even with a live
    entity under the pointer."""
    hidden = _Ent("e-hidden", x=32.0, y=32.0)
    visible_hero = _Hero("h1")
    sources = [("hero", _dto("h1"), (20.0, 0.4, -20.0))]  # only the hero was drawn
    _install_env(monkeypatch, sources)
    # Click exactly where the HIDDEN enemy would project — displayed feed has
    # no entry there, so this is empty ground.
    cx, cy = _stub_project(1.0, 0.4, -1.0, 1920, 1080)
    assert up.pick_unit_at_screen((int(cx), int(cy)), heroes=[visible_hero], enemies=[hidden]) is None


def test_dead_or_stale_entity_in_feed_is_not_selected(monkeypatch):
    dead = _Hero("h1", alive=False, hp=0)
    sources = [("hero", _dto("h1"), (0.0, 0.4, 0.0))]
    _install_env(monkeypatch, sources)
    cx, cy = _stub_project(0.0, 0.4, 0.0, 1920, 1080)
    assert up.pick_unit_at_screen((int(cx), int(cy)), heroes=[dead]) is None


def test_boss_size_enlarges_hit_area(monkeypatch):
    boss = _Ent("boss", size=36)
    grunt = _Ent("grunt", size=18)
    base_hw, _ = up.unit_half_extents_wu("enemy", _dto("grunt", size=18))
    boss_hw, _ = up.unit_half_extents_wu("enemy", _dto("boss", size=36))
    assert boss_hw == pytest.approx(base_hw * 2.0)
    sources = [("enemy", _dto("boss", size=36), (0.0, 0.5, 0.0))]
    _install_env(monkeypatch, sources)
    cx, cy = _stub_project(0.0, 0.5, 0.0, 1920, 1080)
    # A click one grunt-half-width PLUS margin off-center still lands on the boss.
    off = int(boss_hw * _PX_PER_WU * 0.9)
    assert up.pick_unit_at_screen((int(cx) + off, int(cy)), enemies=[boss, grunt]) is not None


# ---------------------------------------------------------------------------
# click metadata pairing (double-click input timestamps)
# ---------------------------------------------------------------------------
def test_hero_pick_pairs_with_real_click_timestamp(monkeypatch):
    hero = _Hero("h1")
    _install_env(monkeypatch, [("hero", _dto("h1"), (0.0, 0.4, 0.0))])
    cx, cy = _stub_project(0.0, 0.4, 0.0, 1920, 1080)
    up.note_pending_click(123.456, (10, 20))
    hit = up.pick_unit_at_screen((int(cx), int(cy)), heroes=[hero])
    assert hit is not None
    events = up.drain_hero_pick_events()
    assert events == [("h1", 123.456, (10, 20))]
    assert up.drain_hero_pick_events() == []  # drained exactly once


def test_non_hero_pick_consumes_meta_without_event(monkeypatch):
    enemy = _Ent("e1")
    _install_env(monkeypatch, [("enemy", _dto("e1"), (0.0, 0.5, 0.0))])
    cx, cy = _stub_project(0.0, 0.5, 0.0, 1920, 1080)
    up.note_pending_click(5.0, (0, 0))
    assert up.pick_unit_at_screen((int(cx), int(cy)), enemies=[enemy]) is not None
    assert up.drain_hero_pick_events() == []


# ---------------------------------------------------------------------------
# legacy fallback path (no displayed feed): pre-W4 contract + new eligibility
# ---------------------------------------------------------------------------
def test_legacy_radius_contract_preserved(monkeypatch):
    monkeypatch.setattr(up, "_pick_env_provider", None)
    hero = _Hero("h1", 100.0, 200.0)
    monkeypatch.setattr(
        up,
        "sim_xy_to_virtual_screen",
        lambda sx, sy, yoff, virtual_w=1920, virtual_h=1080, anchor_kind=None, anchor_class="": (50.0, 60.0),
    )
    assert up.pick_unit_at_screen((52, 58), heroes=[hero], pick_radius_px=10.0) == ("hero", hero)
    # Hit anywhere within the radius (the pre-W4 circle), miss beyond it.
    assert up.pick_unit_at_screen((50, 69), heroes=[hero], pick_radius_px=10.0) == ("hero", hero)
    assert up.pick_unit_at_screen((50, 71), heroes=[hero], pick_radius_px=10.0) is None


def test_legacy_fallback_applies_fog_gate_for_enemies(monkeypatch):
    """When the displayed feed is unavailable, the legacy projection path now
    mirrors the fog gate instead of selecting a fog-hidden enemy."""
    from game.world import Visibility

    class _World:
        width = 4
        height = 4

        def __init__(self, visible):
            v = Visibility.VISIBLE if visible else Visibility.SEEN
            self.visibility = [[v] * 4 for _ in range(4)]

    enemy = _Ent("e1", x=48.0, y=48.0)  # tile (1,1)
    renderer = types.SimpleNamespace(_instanced_unit_renderer=None, _camera_active_layer=0)
    monkeypatch.setattr(
        up,
        "sim_xy_to_virtual_screen",
        lambda sx, sy, yoff, virtual_w=1920, virtual_h=1080, anchor_kind=None, anchor_class="": (50.0, 60.0),
    )
    engine_hidden = types.SimpleNamespace(world=_World(False))
    monkeypatch.setattr(up, "_pick_env_provider", lambda: (engine_hidden, renderer))
    assert up.pick_unit_at_screen((50, 60), enemies=[enemy], pick_radius_px=10.0) is None
    engine_visible = types.SimpleNamespace(world=_World(True))
    monkeypatch.setattr(up, "_pick_env_provider", lambda: (engine_visible, renderer))
    assert up.pick_unit_at_screen((50, 60), enemies=[enemy], pick_radius_px=10.0) == ("enemy", enemy)


# ---------------------------------------------------------------------------
# pure ranking
# ---------------------------------------------------------------------------
def test_rank_exact_body_beats_padded_near_hit():
    # Enemy body under the pointer; hero merely NEAR — the body hit wins even
    # against hero preference (preference only orders hits of the same tier).
    cands = [
        ("enemy", "e1", 100.0, 100.0, 20.0, 20.0, "E"),   # click inside
        ("hero", "h1", 140.0, 100.0, 20.0, 20.0, "H"),    # click outside, padded-near
    ]
    best = up.rank_pick_candidates(cands, (100.0, 100.0))
    assert best is not None and best[0] == "enemy"


def test_rank_min_half_extent_keeps_far_sprites_clickable():
    cands = [("hero", "h1", 100.0, 100.0, 0.5, 0.5, "H")]  # sub-pixel sprite
    best = up.rank_pick_candidates(cands, (103.0, 103.0))
    assert best is not None


# ---------------------------------------------------------------------------
# wk180: feed ids must round-trip to live entities for EVERY unit kind
# ---------------------------------------------------------------------------
def test_tax_collector_is_clickable_via_real_render_dto(monkeypatch):
    """wk180 (Jaimie: "i cant select the tax collector by clicking on him").

    The TaxCollector has no hero_id/entity_id, so the snapshot keys its DTO by
    the render_dto fallback. The picker's live-id lookup must use that same
    function, or the feed entry never resolves and the click falls through.
    Uses the REAL ``unit_dto_from`` so the two can't silently drift again.
    """
    from game.entities.tax_collector import TaxCollector
    from game.sim.render_dto import unit_dto_from

    castle = types.SimpleNamespace(center_x=400.0, center_y=300.0)
    tc = TaxCollector(castle)
    dto = unit_dto_from(tc, "tax_collector")
    _install_env(monkeypatch, [("tax_collector", dto, (1.0, 0.3, 1.0))])
    cx, cy = _stub_project(1.0, 0.3, 1.0, 1920, 1080)
    hit = up.pick_unit_at_screen((int(cx), int(cy)), tax_collector=tc)
    assert hit == ("tax_collector", tc)
