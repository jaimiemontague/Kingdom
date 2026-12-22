"""Building lights follow physical occupancy, independently for each prefab."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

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
    lamps = Mock()
    root = SimpleNamespace(_ks_has_lamps=True, set_shader_input=lamps, _ks_window_level=None, _ks_window_fade=None)
    dt = lights.ENTRY_FADE_MS
    lights.sync_windows(root, other, occupied, 0)
    assert not lamps.mock_calls
    lights.sync_windows(root, inn, occupied, dt)
    lights.sync_windows(root, inn, occupied, 1.5 * dt)
    assert 0 < root._ks_window_level < 1
    lamps.reset_mock()
    lights.sync_windows(root, inn, occupied, 1.5 * dt)
    lights.sync_windows(root, inn, set(), 1.5 * dt)
    assert not lamps.mock_calls
    lights.sync_windows(root, inn, set(), 3 * dt)
    lamps.assert_called_once_with("lampLevel", 0.0)
    lights.sync_windows(root, inn, occupied, 4 * dt)
    lights.sync_windows(root, inn, occupied, 5 * dt)
    assert root._ks_window_level == 1
    lamps.reset_mock()
    lights.sync_windows(root, inn, occupied, 6 * dt)
    assert not lamps.mock_calls
    lights.sync_windows(root, inn, set(), 6 * dt, snap=True)
    assert root._ks_window_level == 0
    for condition in (dict(tile_visible=False), dict(hp=0), dict(is_constructed=False)):
        lights.sync_windows(root, inn, occupied, 7 * dt, snap=True)
        lamps.reset_mock()
        lights.sync_windows(root, replace(inn, **condition), occupied, 7 * dt)
        lamps.assert_called_once_with("lampLevel", 0.0)
        assert not root._ks_window_level


def test_witch_fires_burn_in_lairs_nobody_visits():
    from game.entities import Inn

    lair = replace(building_dto_from(Inn(2, 2), tile_visible=True), is_constructed=True, is_lair=True)
    lamps = Mock()
    root = SimpleNamespace(_ks_has_lamps=True, set_shader_input=lamps, _ks_window_level=None, _ks_window_fade=None)
    lights.sync_windows(root, lair, set(), 0)
    lamps.assert_called_once_with("lampLevel", 1.0)


@pytest.mark.parametrize("name", [
    "castle", "inn", "warrior_guild", "wizard_guild", "rogue_guild", "ranger_guild",
    "temple", "blacksmith", "marketplace", "trading_post", "food_stand", "guardhouse",
    "herald_post", "farm", "house", "house_b", "house_c",
])
def test_town_buildings_have_lamps_that_light_only_what_is_near(name):
    from game.graphics.world_model_asset import GLASS, read_world_model

    model = read_world_model(Path(__file__).resolve().parents[1] / "assets" / "models" / "buildings" / f"{name}.glb")
    assert model.has_lamps and max(model.glow) == pytest.approx(1)
    light = model.vertices["color"][(model.vertices["surface"][:, 0] & GLASS) == 0, 3]
    assert light.min() == 0 < 60 < light.max()
