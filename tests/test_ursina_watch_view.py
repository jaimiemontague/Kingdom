"""Exercise the GPU watch-card lifecycle without opening a window."""

from types import SimpleNamespace as NS
from unittest.mock import Mock

import pygame
import pytest

from game.graphics.ursina_coords import SCALE
from game.graphics.ursina_frustum import entity_in_view
from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab
from game.graphics.ursina_watch_view import HeroWatchView
from game.ui.pin_slot import PinSlot


@pytest.fixture
def watch():
    pin = PinSlot()
    pin.pin("ranger", 0)
    hero = NS(entity_id="ranger", x=88 * SCALE, y=88 * SCALE, layer=0, hp=20,
              is_inside_building=False, inside_building_center=None, inside_building_id=None)
    engine = NS(hud=NS(_pin_slot=pin, _watch_card_expanded=False), screenshot_hide_ui=False)
    snapshot = NS(hero_dtos=(hero,), sim_time_ms=100)
    renderer = NS(_frame_visible_rect=(0, 0, 8, 8),
                  _instanced_unit_renderer=NS(label_sources=[("hero", hero, (87.9, 1.5, -88))]))
    view = HeroWatchView(None, renderer)
    view._buffer, view._quad, view._camera, view._lens = Mock(), Mock(), Mock(), Mock()
    return view, engine, snapshot, renderer


def test_pin_keeps_only_its_neighborhood_visible_and_respects_fog(watch):
    view, engine, snapshot, renderer = watch
    renderer._watch_visible_rect = view.prepare(engine, snapshot)
    assert entity_in_view(renderer, 2 * SCALE, 2 * SCALE)
    assert entity_in_view(renderer, 88 * SCALE, 88 * SCALE)
    assert not entity_in_view(renderer, 42 * SCALE, 42 * SCALE)
    terrain = UrsinaTerrainFogCollab(renderer)
    terrain._chunks_built = True
    tree, hidden = NS(_ks_fog_visible=True), NS(_ks_fog_visible=False)
    terrain._terrain_chunks = {(0, 0): [], (2, 2): [], (5, 5): [(tree, 88, 88), (hidden, 89, 89)]}
    renderer._terrain_visibility_revision_seen = 1
    terrain.cull_terrain_chunks(renderer._frame_visible_rect, None)
    assert terrain._visible_chunks == {(0, 0), (5, 5)}
    assert tree.enabled and not hidden.enabled
    engine.hud._pin_slot.unpin()
    renderer._watch_visible_rect = view.prepare(engine, snapshot)
    terrain.cull_terrain_chunks(renderer._frame_visible_rect, None)
    assert not tree.enabled
    assert not entity_in_view(renderer, 88 * SCALE, 88 * SCALE)


def test_camera_tracks_displayed_pose_and_clicks_use_cached_sample(watch):
    view, engine, snapshot, renderer = watch
    hud = engine.hud
    screen = pygame.Surface((800, 600), pygame.SRCALPHA)
    screen.fill("black")
    rect = pygame.Rect(2, 70, 242, 160)
    hero = snapshot.hero_dtos[0]
    view.prepare(engine, snapshot)
    view.present(screen, hud, rect, 10)
    view._camera.look_at.assert_called_once_with(*renderer._instanced_unit_renderer.label_sources[0][2])
    assert screen.get_at(rect.center).a == 0
    assert screen.get_at(rect.topleft).a == 255
    assert screen.get_at((rect.right, rect.centery)).a == 255
    center = hud.watch_card_map_world_center
    assert center == (hero.x, hero.y)
    hero.x += 5
    snapshot.sim_time_ms += 10
    view.prepare(engine, snapshot)
    view.present(screen, hud, rect, 10)
    view._buffer.set_active.assert_called_with(False)
    assert hud.watch_card_map_world_center == center
    rect.height //= 2
    view.present(screen, hud, rect, 10)
    view._buffer.set_active.assert_called_with(True)
    assert hud.watch_card_map_world_center == (hero.x, hero.y)
    hero.is_inside_building = True
    hero.inside_building_id = "guild"
    hero.inside_building_center = (90 * SCALE, 89 * SCALE)
    view.prepare(engine, snapshot)
    view.present(screen, hud, rect, 10)
    assert hud.watch_card_map_world_center == hero.inside_building_center


@pytest.mark.parametrize("reason", ["collapse", "death", "hide_ui", "unpin"])
def test_inactive_card_stops_drawing_and_releases_culling_rect(watch, reason):
    view, engine, snapshot, _ = watch
    view.prepare(engine, snapshot)
    view.present(pygame.Surface((800, 600), pygame.SRCALPHA), engine.hud, pygame.Rect(2, 70, 242, 160), 10)
    engine.hud._pin_slot._just_pinned = False
    engine.hud._watch_card_expanded = reason != "collapse"
    engine.screenshot_hide_ui = reason == "hide_ui"
    if reason == "death":
        snapshot.hero_dtos[0].hp = 0
    if reason == "unpin":
        engine.hud._pin_slot.unpin()
    assert view.prepare(engine, snapshot) is None
    view._buffer.set_active.assert_called_with(False)
    view._quad.hide.assert_called_once()
