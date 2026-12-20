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


def test_scatter_uses_authored_palette_with_legacy_fallback(monkeypatch):
    from game.graphics import ursina_environment as env

    monkeypatch.setattr(env, "_ENV_TREE_MODELS", None)
    monkeypatch.setattr(env, "_ENV_SCATTER_MODELS", None)
    trees = env._environment_tree_model_list()
    grass, props = env._environment_grass_and_doodad_model_lists()
    assert trees and grass and props
    assert {Path(p).name for p in trees + grass + props} == {
        p.name for p in (MODELS / "environment").glob("*_hearthwood.glb")
    }
    legacy = ["tree_pine.glb", "tree_oak.obj"]
    assert env._hearthwood_palette(legacy) == legacy


def test_instancing_preserves_bark_and_leaf_colors(monkeypatch):
    import gltf
    from panda3d.core import GeomVertexReader, InternalName, NodePath
    from game.graphics import env_grade
    from game.graphics.instanced_nature_renderer import _bake_per_geom_material_to_vertex_colors

    def palette(node):
        data = node.get_geom(0).get_vertex_data()
        reader = GeomVertexReader(data, InternalName.get_color())
        return {tuple(reader.get_data4f()) for _ in range(data.get_num_rows())}

    path = MODELS / "environment" / "tree_oak_hearthwood.glb"
    mesh = NodePath(gltf.load_model(path.as_posix())).find("**/+GeomNode").node()
    original = palette(mesh)
    batch = mesh.make_copy()
    monkeypatch.setattr(env_grade, "ENV_GRADE_ON", False)
    monkeypatch.setattr(env_grade, "nature_value_multiplier", lambda: 0.6)
    _bake_per_geom_material_to_vertex_colors(batch)
    assert palette(mesh) == original
    tinted = palette(batch)
    assert len(tinted) == len(original) > 1
    for r, g, b, a in original:
        expected = pytest.approx((r * 0.6, g * 0.6, b * 0.6, a), abs=1 / 255)
        assert any(c == expected for c in tinted)
