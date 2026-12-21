"""Building lights follow physical occupancy, independently for each prefab."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import gltf
from panda3d.core import NodePath
import pytest

from game.graphics import ursina_window_light as lights
from game.sim.render_dto import building_dto_from, unit_dto_from


def test_lights_follow_visits_and_castle_shelter():
    from game.entities import Castle, Hero, Inn, Peasant

    inn, castle = Inn(4, 6), Castle(8, 8)
    a, b = Hero(0, 0, hero_id="a"), Hero(0, 0, hero_id="b")
    worker = Peasant(0, 0)
    a.home_building = inn

    def occupied():
        return lights.occupied_buildings(SimpleNamespace(
            hero_dtos=tuple(unit_dto_from(h, "hero") for h in (a, b)),
            peasant_dtos=(unit_dto_from(worker, "peasant"),),
            building_dtos=tuple(building_dto_from(x) for x in (inn, castle)),
        ))

    assert not occupied()
    a.enter_building_briefly(inn)
    b.enter_building_briefly(inn)
    assert occupied() == {inn.entity_id}
    a.pop_out_of_building()
    assert occupied() == {inn.entity_id}
    worker.is_inside_castle = True
    b.pop_out_of_building()
    assert occupied() == {castle.entity_id}
    worker.hp = 0
    assert not occupied()


def test_fade_pauses_reverses_and_resets_without_touching_empty_neighbor():
    from game.entities import Inn

    inn = replace(building_dto_from(Inn(2, 2), tile_visible=True), is_constructed=True)
    other = replace(inn, entity_id="other")
    occupied = {inn.entity_id}
    piece = Mock()
    root = SimpleNamespace(_ks_window_piece=piece, _ks_window_level=None, _ks_window_fade=None)
    dt = lights.ENTRY_FADE_MS
    lights.sync_windows(root, other, occupied, 0)
    assert not piece.mock_calls
    lights.sync_windows(root, inn, occupied, dt)
    lights.sync_windows(root, inn, occupied, 1.5 * dt)
    assert 0 < root._ks_window_level < 1
    piece.reset_mock()
    lights.sync_windows(root, inn, occupied, 1.5 * dt)
    lights.sync_windows(root, inn, set(), 1.5 * dt)
    assert not piece.mock_calls
    lights.sync_windows(root, inn, set(), 3 * dt)
    piece.clear_shader.assert_called_once()
    lights.sync_windows(root, inn, occupied, 4 * dt)
    lights.sync_windows(root, inn, occupied, 5 * dt)
    assert root._ks_window_level == 1
    piece.reset_mock()
    lights.sync_windows(root, inn, occupied, 6 * dt)
    assert not piece.mock_calls
    lights.sync_windows(root, inn, set(), 6 * dt, snap=True)
    assert root._ks_window_level == 0
    for condition in (dict(tile_visible=False), dict(hp=0), dict(is_constructed=False)):
        lights.sync_windows(root, inn, occupied, 7 * dt, snap=True)
        piece.reset_mock()
        lights.sync_windows(root, replace(inn, **condition), occupied, 7 * dt)
        piece.clear_shader.assert_called_once()
        assert not root._ks_window_level


@pytest.mark.parametrize("name", [
    "castle", "inn", "warrior_guild", "wizard_guild", "rogue_guild", "ranger_guild",
    "temple", "blacksmith", "marketplace", "trading_post", "food_stand", "guardhouse",
    "herald_post", "farm", "house", "house_b", "house_c",
])
def test_town_model_has_localized_window_or_lantern_light(name):
    rel = f"buildings/{name}.glb"
    path = Path(__file__).resolve().parents[1] / "assets" / "models" / rel
    model = NodePath(gltf.load_model(path.as_posix()))
    field = lights.window_field(model, rel)
    assert lights.window_field(model, rel) is field
    texture, _ = field
    pixels = bytes(texture.get_ram_image())
    assert min(pixels) == 0 < max(pixels)
