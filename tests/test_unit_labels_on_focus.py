"""Unit name/gold labels show only on mouse-over or selection.

Jaimie 2026-12-19: "the names of all the units is showing at all times as is
their gold amount and those are getting in the way, so lets make that info
only show on mouse over or when selected". Knob:
``config.UNIT_LABELS_ON_FOCUS_ONLY`` (True = focus labels only).
"""
from types import SimpleNamespace

import pytest

from game.graphics import instanced_unit_labels as labels


class _Label:
    """Stand-in for a pooled ursina ``Text`` (no window needed)."""

    def __init__(self):
        self.text = ""
        self._enabled = True
        self.depth_test = True

    def set_depth_test(self, enabled):
        self.depth_test = enabled


def _pool(monkeypatch, *, focus_only=True, reserve_ok=True):
    pool = labels.InstancedUnitLabelPool(max_labels=16, focus_only=focus_only)

    def create_label():
        pool._created_total += 1
        return _Label()

    monkeypatch.setattr(pool, "_create_label", create_label)
    monkeypatch.setattr(pool, "_begin_layout", lambda enabled=True: pool._occupied_rects.clear())
    monkeypatch.setattr(pool, "_reserve_label", lambda *a, **k: reserve_ok)
    return pool


def _sources():
    return [
        ("hero", SimpleNamespace(entity_id="h1", name="Aldric", gold=40, taxed_gold=5), (0, 0, 1)),
        ("hero", SimpleNamespace(entity_id="h2", name="Brina", gold=12), (1, 0, 1)),
        ("enemy", SimpleNamespace(entity_id="e1", name="", enemy_type="giant_spider"), (2, 0, 1)),
        ("tax_collector", SimpleNamespace(entity_id="tc", carried_gold=30), (3, 0, 1)),
        ("peasant", SimpleNamespace(entity_id="p1", render_worker_type="peasant"), (4, 0, 1)),
    ]


def _texts(pool):
    return {key: lbl.text for key, lbl in pool._assigned.items()}


def test_no_labels_without_hover_or_selection(monkeypatch):
    pool = _pool(monkeypatch)
    for _ in range(3):
        pool.sync(_sources(), zoom_ratio=1.0)
    assert pool.active_label_count == 0
    assert pool.pool_entity_count == 0  # no Text node is ever created


@pytest.mark.parametrize("zoom", [1.0, 0.3])
def test_hovered_hero_shows_name_and_gold_at_any_zoom(monkeypatch, zoom):
    pool = _pool(monkeypatch)
    pool.sync(_sources(), zoom_ratio=zoom, hovered_id="h2")
    assert _texts(pool) == {("h2", "name"): "Brina", ("h2", "gold"): "$12"}
    # Drawn on top of trees and buildings, like the selection.
    assert all(lbl.depth_test is False for lbl in pool._assigned.values())


def test_hover_moves_on_and_off(monkeypatch):
    pool = _pool(monkeypatch)
    pool.sync(_sources(), zoom_ratio=1.0, hovered_id="e1")
    assert _texts(pool) == {("e1", "name"): "Giant Spider"}
    pool.sync(_sources(), zoom_ratio=1.0, hovered_id="tc")
    assert _texts(pool) == {("tc", "name"): "Tax Collector", ("tc", "gold"): "$30"}
    pool.sync(_sources(), zoom_ratio=1.0)
    assert pool.active_label_count == 0
    assert pool.pool_entity_count == 2  # nodes reused, never churned


def test_selected_and_hovered_both_show_even_when_crowded(monkeypatch):
    # Every projected rectangle collides: focus labels must still show.
    pool = _pool(monkeypatch, reserve_ok=False)
    pool.sync(_sources(), zoom_ratio=1.0, selected_id="h1", hovered_id="h2")
    assert _texts(pool) == {
        ("h1", "name"): "[ Aldric ]",
        ("h1", "gold"): "$40(+5)",
        ("h2", "name"): "Brina",
        ("h2", "gold"): "$12",
    }
    assert pool._assigned[("h1", "name")].color == labels._SELECTED_COLOR


def test_hovering_the_selected_unit_labels_it_once(monkeypatch):
    pool = _pool(monkeypatch)
    pool.sync(_sources(), zoom_ratio=1.0, selected_id="h1", hovered_id="h1")
    assert set(pool._assigned) == {("h1", "name"), ("h1", "gold")}


def test_always_on_mode_still_labels_nearby_units(monkeypatch):
    pool = _pool(monkeypatch, focus_only=False)
    pool.sync(_sources(), zoom_ratio=1.0)
    assert ("h1", "name") in pool._assigned
    assert ("p1", "name") in pool._assigned
    # Zoomed out the old LOD hides them, but the hovered unit still shows.
    pool.sync(_sources(), zoom_ratio=0.3, hovered_id="e1")
    assert set(pool._assigned) == {("e1", "name")}


def test_knob_selects_the_mode(monkeypatch):
    import config

    monkeypatch.setattr(config, "UNIT_LABELS_ON_FOCUS_ONLY", True)
    assert labels.InstancedUnitLabelPool(max_labels=4)._focus_only is True
    monkeypatch.setattr(config, "UNIT_LABELS_ON_FOCUS_ONLY", False)
    assert labels.InstancedUnitLabelPool(max_labels=4)._focus_only is False


def test_hovered_unit_id_reads_the_hover_target():
    from game.graphics import ursina_app_hover as hv

    owner = SimpleNamespace()
    assert hv.hovered_unit_id(owner) is None
    owner._hover_state = {"target": ("enemy", "e1")}
    assert hv.hovered_unit_id(owner) == "e1"
    owner._hover_state["target"] = None
    assert hv.hovered_unit_id(owner) is None


def test_renderer_forwards_hovered_id_to_the_label_pool():
    from game.graphics.ursina_renderer import UrsinaRenderer

    calls = []
    renderer = object.__new__(UrsinaRenderer)
    renderer._instanced_unit_renderer = SimpleNamespace(label_sources=_sources())
    renderer._instanced_label_pool = SimpleNamespace(sync=lambda src, **kw: calls.append(kw))
    renderer._hovered_unit_id = "e1"
    frame = SimpleNamespace(zoom=1.0, default_zoom=1.0, selected_hero=SimpleNamespace(hero_id="h1"))
    renderer._sync_instanced_unit_labels(frame)
    assert calls[0]["hovered_id"] == "e1"
    assert calls[0]["selected_id"] == "h1"
