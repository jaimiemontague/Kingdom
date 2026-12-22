"""wk203: the rectangle around the selected building (wiring, not pixels)."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from game.graphics import ursina_selection_outline as so


def _xz(verts):
    return verts[0::3], verts[2::3]


def test_outline_encloses_an_overhanging_model_and_the_footprint():
    footprint = (10.0, 12.0, -20.0, -22.0)  # x0, x1, z0, z1 (sim +y is world -Z)
    model = (9.5, 11.8, -22.4, -20.1)       # overhangs west and south only
    x0, x1, z0, z1 = so.outline_bounds(footprint, model, gap=0.1)
    assert (x0, x1, z0, z1) == pytest.approx((9.4, 12.1, -22.5, -19.9))
    assert so.outline_bounds(footprint, None, gap=0.0) == (10.0, 12.0, -22.0, -20.0)


def test_mesh_stays_outside_the_bounds_and_follows_the_ground():
    bounds = (0.0, 3.0, -2.0, 0.0)

    def height(x, z):
        return 0.5 * x - 0.2 * z

    verts, tris, cols = so.build_outline_mesh(bounds, height, 1.0)
    points = list(zip(verts[0::3], verts[1::3], verts[2::3]))
    for x, y, z in points:
        assert not (1e-6 < x < 3.0 - 1e-6 and -2.0 + 1e-6 < z < -1e-6), "line inside the building"
        assert y > height(x, z), "line sinks into the slope"
    assert len(cols) // 4 == len(points) and max(tris) < len(points)
    wide, _tris, _cols = so.build_outline_mesh(bounds, height, 2.0)
    assert min(_xz(wide)[0]) < min(_xz(verts)[0]), "a wider line grows outward"


def test_line_widens_as_the_camera_zooms_out():
    close, default, far = so.line_scale(12.0), so.line_scale(42.0), so.line_scale(95.0)
    assert close < default == 1.0 < far
    assert so.line_scale(42.0) == so.line_scale(42.5), "small zoom changes must not rebuild the mesh"


@pytest.fixture
def world(monkeypatch):
    """A renderer with two building entities, and an outline that counts rebuilds."""
    import ursina

    rebuilt: list = []
    monkeypatch.setattr(so, "_make_entity", lambda: SimpleNamespace(enabled=False))
    monkeypatch.setattr(so.SelectedBuildingOutline, "_rebuild",
                        lambda self, building, entity, scale: rebuilt.append((building.entity_id, scale)))
    camera = SimpleNamespace(fov=42.0)
    monkeypatch.setattr(ursina, "camera", camera)

    def entity():
        return SimpleNamespace(enabled=True, _ks_last_position=(0, 0, 0), _ks_last_scale=(1, 1, 1))

    r = SimpleNamespace(_entities={"castle": entity(), "house": entity()})
    return r, camera, rebuilt, entity


def test_outline_follows_the_selection(world):
    r, camera, rebuilt, entity = world
    castle, house = SimpleNamespace(entity_id="castle"), SimpleNamespace(entity_id="house")

    def shown(building) -> bool:
        so.sync_selected_building_outline(r, building)
        outline = getattr(r, "_selected_building_outline", None)
        return bool(outline and outline.entity and outline.entity.enabled)

    assert not shown(None)
    assert shown(castle) and shown(castle)
    assert rebuilt == [("castle", 1.0)], "an unchanged selection must not rebuild the mesh"
    assert shown(house) and rebuilt[-1][0] == "house"
    assert not shown(None)

    # A new construction stage or a new session swaps the render entity: measure again.
    r._entities["house"] = entity()
    assert shown(house) and len(rebuilt) == 3
    camera.fov = 95.0
    assert shown(house) and len(rebuilt) == 4 and rebuilt[-1][1] > 1.0

    # The building sync hides entities underground and in fog, and removes dead ones.
    r._entities["house"].enabled = False
    assert not shown(house)
    r._entities["house"].enabled = True
    assert shown(house)
    del r._entities["house"]
    assert not shown(house)


def test_panel_close_button_deselects_the_building():
    import pygame

    from game.engine import GameEngine
    from game.input_manager import InputEvent

    engine = GameEngine(headless=False, headless_ui=True)
    try:
        if engine.welcome_card is not None:
            engine.welcome_card.visible = False
        engine.paused = False
        castle = next(b for b in engine.buildings if b.building_type == "castle")
        engine.selected_building = castle
        panel = engine.building_panel
        panel.select_building(castle, engine.heroes)
        panel.render(pygame.Surface((1024, 640)), engine.heroes, engine.economy)
        pos = panel.close_button_rect.center
        engine.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=pos))
        assert not panel.visible
        assert engine.selected_building is None
    finally:
        pygame.quit()
