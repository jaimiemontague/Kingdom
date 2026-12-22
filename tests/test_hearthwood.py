"""Integration checks for the town prefabs and the instanced forest."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


MODELS = Path(__file__).resolve().parents[1] / "assets" / "models"


@pytest.mark.parametrize("kind", [
    "house", "castle", "palace", "warrior_guild", "wizard_guild", "ranger_guild",
    "rogue_guild", "guardhouse", "temple", "blacksmith", "herald_post", "farm",
    "inn", "marketplace", "food_stand", "trading_post",
])
def test_build_stages_keep_lot_and_have_real_meshes(kind, monkeypatch):
    import config
    from game.graphics import ursina_prefabs as prefabs

    monkeypatch.delenv("KINGDOM_URSINA_PREFAB_TEST", raising=False)
    monkeypatch.setattr(prefabs, "_ENV_PREFAB_VARIANTS_ON", True)
    building = SimpleNamespace(building_type=kind, is_lair=False, grid_x=4, grid_y=3,
                               is_constructed=False)
    base = prefabs._resolve_prefab_path(kind, building)
    width, depth = config.BUILDING_SIZES[kind]
    models = set()
    for progress in (0.2, 0.5, 1.0):
        building.construction_progress = progress
        path = prefabs._resolve_construction_staged_prefab(building, base, width, depth)
        prefab = json.loads(path.read_text(encoding="utf-8"))
        assert prefab["footprint_tiles"] == [width, depth]
        model = prefab["pieces"][0]["model"]
        assert (MODELS / model).is_file()
        models.add(model)
        if progress == 1.0:
            x, z = prefab["entry_xz"]
            assert abs(x) <= width / 2 and abs(z) <= depth / 2
    assert len(models) == 3


def test_door_threshold_tracks_scaled_building(monkeypatch):
    import ursina
    from panda3d.core import NodePath
    from game.graphics import terrain_height
    from game.graphics.inside_building_presentation import InsideBuildingPresentation

    class Building(NodePath):
        pass

    scene = NodePath("world")
    monkeypatch.setattr(ursina, "scene", scene)
    monkeypatch.setattr(terrain_height, "get_terrain_height", lambda x, z: x + z)
    hall = Building("hall")
    hall.reparent_to(scene)
    hall.set_pos(2, 0, 4)
    hall.set_scale(2, 1, 3)
    hall._ks_entry_xz = (0.25, -0.5)
    assert InsideBuildingPresentation._door_position(hall, None) == pytest.approx((2.5, 5, 2.5))


def test_only_forged_plants_and_stones_are_scattered(monkeypatch):
    from game.graphics import ursina_environment as env
    from game.graphics.world_model_asset import read_world_model

    monkeypatch.setattr(env, "_ENV_TREE_MODELS", None)
    monkeypatch.setattr(env, "_ENV_SCATTER_MODELS", None)
    trees = env._environment_tree_model_list()
    grass, props = env._environment_grass_and_doodad_model_lists()
    assert trees and grass and props
    names = {Path(p).stem for p in trees + grass + props}
    assert all(n.endswith("_hearthwood") for n in names)
    assert not names & {"campfire_hearthwood", "log_stack_hearthwood", "rubble_0_hearthwood", "path_stone_hearthwood"}
    for path in trees + grass + props:
        read_world_model(MODELS.parents[1] / path)
    legacy = ["tree_pine.glb", "tree_oak.obj"]
    assert env._hearthwood_palette(legacy) == legacy
