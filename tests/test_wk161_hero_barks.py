"""WK161 (W9) — pooled overhead motive barks (render-only layer).

Headless contract tests for game/graphics/hero_barks.py and its wiring into
InstancedUnitLabelPool + the presentation-event bridge whitelist. Live visual
verification is a Ursina capture (see .cursor/plans/evidence/wk161/).
"""

from __future__ import annotations

from types import MappingProxyType, SimpleNamespace

from game.engine_facades.combat_feedback import CombatPresentationBridge
from game.graphics.hero_barks import HeroBarkLayer


class _Node:
    def __init__(self):
        self.text = ""
        self._enabled = True
        self.color = None
        self.scale = None
        self.world_position = None

    @property
    def enabled(self):
        return self._enabled

    @enabled.setter
    def enabled(self, value):
        self._enabled = bool(value)


def _event(seq, hero_id, bark, t, partner=""):
    return SimpleNamespace(seq=seq, type="motive_changed", time_ms=t, visible_at_emit=True,
                           payload=MappingProxyType({"hero_id": hero_id, "bark": bark, "partner": partner}))


def _src(hid, x=0.0):
    return ("hero", SimpleNamespace(entity_id=hid), (x, 0.0, 0.0))


def _layer(**kw):
    created = []

    def factory():
        node = _Node()
        created.append(node)
        return node

    layer = HeroBarkLayer(text_factory=factory, colors=("c", "s", "f"), **kw)
    return layer, created


def test_bark_shows_for_selected_and_expires_after_ttl():
    layer, created = _layer(ttl_ms=4000)
    layer.ingest((_event(1, "h1", "Off to the Inn!", 1000),), session_id=1)
    layer.sync([_src("h1")], render_time_ms=1500, zoom_ratio=1.0, selected_id="h1")
    assert layer.active_barks() == {"h1": "Off to the Inn!"}
    layer.sync([_src("h1")], render_time_ms=4600, zoom_ratio=1.0, selected_id="h1")
    assert created[0].color == "f"  # fading in the last 700 ms
    layer.sync([_src("h1")], render_time_ms=5000, zoom_ratio=1.0, selected_id="h1")
    assert layer.active_barks() == {}
    assert created[0].enabled is False


def test_pause_freezes_bark_and_events_are_consumed_once():
    layer, _ = _layer(ttl_ms=4000)
    events = (_event(1, "h1", "To the Old Shrine!", 1000),)
    for _ in range(50):  # paused: same ring + frozen render clock every frame
        layer.ingest(events, session_id=1)
        layer.sync([_src("h1")], render_time_ms=2000, zoom_ratio=1.0, selected_id="h1")
    assert layer.active_barks() == {"h1": "To the Old Shrine!"}
    assert layer.ingested_total == 1


def test_zoom_lod_nearby_cap_and_selected_floor():
    layer, _ = _layer(nearby=2)
    events = tuple(_event(i + 1, f"h{i}", f"bark {i}", 1000) for i in range(5))
    layer.ingest(events, session_id=1)
    sources = [_src(f"h{i}", x=i) for i in range(5)]
    layer.sync(sources, render_time_ms=1200, zoom_ratio=1.0, selected_id="h4")
    assert set(layer.active_barks()) == {"h0", "h1", "h4"}  # selected + nearest 2
    layer.sync(sources, render_time_ms=1300, zoom_ratio=0.5, selected_id="h4")
    assert set(layer.active_barks()) == {"h4"}  # LOD off: selected only (>= 0.45)
    layer.sync(sources, render_time_ms=1400, zoom_ratio=0.3, selected_id="h4")
    assert layer.active_barks() == {}  # hidden at max zoom-out


def test_pool_is_bounded_and_reused():
    layer, created = _layer(max_barks=3, nearby=10)
    for frame in range(20):
        events = tuple(_event(frame * 10 + i + 1, f"h{i}", f"b{frame}", 1000 + frame * 100) for i in range(6))
        layer.ingest(events, session_id=1)
        layer.sync([_src(f"h{i}", x=i) for i in range(6)], render_time_ms=1000 + frame * 100 + 50,
                   zoom_ratio=1.0, selected_id=None)
        assert layer.active_bark_count <= 3
    assert len(created) == 3 and layer.pool_entity_count == 3


def test_restart_session_clears_barks():
    layer, created = _layer()
    layer.ingest((_event(5, "h1", "Heading home.", 1000),), session_id=1)
    layer.sync([_src("h1")], render_time_ms=1100, zoom_ratio=1.0, selected_id="h1")
    assert layer.active_barks()
    layer.ingest((), session_id=2)  # new presentation session (restart)
    layer.sync([_src("h1")], render_time_ms=50, zoom_ratio=1.0, selected_id="h1")
    assert layer.active_barks() == {}
    assert created[0].enabled is False


def test_absent_hero_shows_nothing():
    layer, created = _layer()
    layer.ingest((_event(1, "inside", "Time for a drink!", 1000),), session_id=1)
    layer.sync([_src("other")], render_time_ms=1100, zoom_ratio=1.0, selected_id="inside")
    assert layer.active_barks() == {} and created == []


def test_presentation_bridge_carries_motive_changed_plain_payload():
    bridge = CombatPresentationBridge()
    world = SimpleNamespace(is_tile_visible_at=lambda x, y: True)
    bridge.capture({"type": "motive_changed", "hero_id": "h1", "hero": "Aldric", "motive": "social_linger",
                    "phase": "moving", "phrase": "Off to the Inn", "bark": "Off to the Inn!", "partner": "",
                    "x": 10.0, "y": 20.0, "time_ms": 7000, "target_ref": object()}, world, now_ms=7000)
    (event,) = bridge.snapshot()
    assert event.type == "motive_changed" and event.time_ms == 7000
    assert event.payload["bark"] == "Off to the Inn!" and event.payload["hero_id"] == "h1"
    assert "target_ref" not in event.payload  # live refs never cross


def test_label_pool_routes_frame_events_to_barks(monkeypatch):
    from game.graphics import instanced_unit_labels as labels

    pool = labels.InstancedUnitLabelPool(max_labels=8)
    made = []

    def factory():
        node = _Node()
        node.set_depth_test = lambda enabled: None
        made.append(node)
        return node

    pool._barks._text_factory = factory
    pool._barks._colors = ("c", "s", "f")
    monkeypatch.setattr(pool, "_create_label", factory)
    monkeypatch.setattr(pool, "_begin_layout", lambda enabled=True: pool._occupied_rects.clear())
    monkeypatch.setattr(pool, "_reserve_label", lambda *a, **k: True)
    sources = [("hero", SimpleNamespace(entity_id="h1", name="Aldric", gold=0), (0.0, 0.0, 0.0))]
    pool.sync(sources, zoom_ratio=1.0, selected_id="h1",
              presentation_events=(_event(1, "h1", "Off to the Inn!", 1000),),
              render_time_ms=1200.0, presentation_session_id=1)
    assert pool._barks.active_barks() == {"h1": "Off to the Inn!"}
    # Legacy callers (no render clock) get no barks and no errors.
    pool2 = labels.InstancedUnitLabelPool(max_labels=8)
    monkeypatch.setattr(pool2, "_create_label", factory)
    monkeypatch.setattr(pool2, "_begin_layout", lambda enabled=True: None)
    monkeypatch.setattr(pool2, "_reserve_label", lambda *a, **k: True)
    pool2.sync(sources, zoom_ratio=1.0, selected_id="h1")
    assert pool2._barks.active_barks() == {}
