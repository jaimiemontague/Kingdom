"""The World Forge models on disk and the instanced scatter that draws most of them (no window needed)."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from game.graphics.world_model_asset import FOLIAGE, GENERATOR, LEAF, SURFACES, is_world_model, read_world_model
from game.graphics.world_model_shader import FRAGMENT
from game.graphics.world_scatter import WorldScatter

ROOT = Path(__file__).resolve().parents[1]
MODELS = [p for d in ("buildings", "environment", "walls") for p in sorted((ROOT / "assets/models" / d).glob("*.glb")) if is_world_model(p)]


def test_all_town_buildings_lairs_landmarks_and_plants_are_forged():
    names = {p.stem for p in MODELS}
    assert len(names) > 100
    for path in (ROOT / "assets/models/environment").glob("*_hearthwood.glb"):
        assert path.stem in names
    for path in (ROOT / "assets/prefabs/buildings").glob("*.json"):
        prefab = json.loads(path.read_text(encoding="utf-8"))
        if "Kingdom Hearthwood" in prefab.get("attribution", ()):
            for piece in prefab["pieces"]:
                assert Path(piece["model"]).stem in names, path.name


@pytest.mark.parametrize("path", MODELS, ids=lambda p: p.stem)
def test_model_is_sound(path):
    model = read_world_model(path)
    v, faces = model.vertices, model.indices.reshape(-1, 3)
    assert len(v) and len(faces) and faces.max() < len(v)
    assert np.isfinite(v["vertex"]).all() and np.isfinite(v["normal"]).all()
    assert np.allclose(np.linalg.norm(v["normal"], axis=1), 1, atol=.02)
    kind = v["surface"][:, 0]
    solid = (kind & LEAF) == 0
    assert (kind[solid] & 15).max(initial=0) < 15, "15 is the dirt layer, not a material"
    # Every triangle is one material: the shader cannot blend two numbers.
    assert (kind[faces] == kind[faces[:, :1]]).all()
    assert len(faces) < 90_000
    json.dumps(model.fires)


def test_scatter_tufts_stay_cheap():
    for path in MODELS:
        if path.stem.startswith(("grass", "flower")):
            assert len(read_world_model(path).indices) // 3 <= 40, path.stem


def test_every_material_has_a_tile_and_the_loader_refuses_other_files():
    from PIL import Image

    w, h = Image.open(SURFACES).size
    assert h == 16 * w and Image.open(FOLIAGE).size[0] == Image.open(FOLIAGE).size[1]
    assert "sampler2DArray" in FRAGMENT and GENERATOR
    other = ROOT / "assets/models/environment/tree_oak.glb"
    if other.is_file():
        assert not is_world_model(other)
        with pytest.raises(ValueError):
            read_world_model(other)


# ---- scatter --------------------------------------------------------------------------------

@pytest.fixture
def scatter(monkeypatch):
    from game.graphics import world_scatter

    monkeypatch.setattr(world_scatter, "shadows_changed", lambda: None)
    return WorldScatter()


TREE, TUFT = "assets/models/environment/tree_oak_hearthwood.glb", "assets/models/environment/grass_tuft_0_hearthwood.glb"


def _seen(scatter, model, *rects):
    return sorted(tuple(row[:3]) for row in scatter._kinds[model].within(rects))


def test_things_can_be_added_resized_and_removed(scatter):
    trees = [scatter.add(TREE, i, 0, -i, 1, (i, i)) for i in range(200)]
    assert len(scatter) == scatter.count("tree") == 200
    scatter.resize(trees[7], .5)
    scatter.remove(trees[8])
    rows = scatter._kinds[TREE].within([(6, 6, 9, 9)])
    assert sorted((r[0], r[3]) for r in rows.tolist()) == [(6, 1), (7, .5), (9, 1)]
    assert (8, 8) not in scatter.tiles("tree")
    again = scatter.add(TREE, 50, 0, 0, 1, (50, 0))
    assert again != trees[8] and scatter._kinds[TREE].count == 200, "the freed row is used again"


def test_only_what_stands_in_the_view_is_drawn_and_twice_in_none(scatter):
    for x in range(40):
        scatter.add(TREE, x, 0, 0, 1, (x, 0))
    assert len(_seen(scatter, TREE, (0, 0, 9, 9))) == 10
    assert len(_seen(scatter, TREE, (0, 0, 9, 9), (5, 0, 12, 0))) == 13


def test_grass_is_sown_in_bulk_and_mown_where_a_house_is_built(scatter):
    scatter.add(TREE, 3, 0, -3, 1, (3, 3))
    single = scatter.add(TUFT, 1, 0, 1, 1, (1, 1))
    tiles = np.array([(x, y) for x in range(20) for y in range(20)])
    scatter.sow(TUFT, np.c_[tiles[:, 0], np.zeros(400), -tiles[:, 1], np.ones(400)], tiles)
    everywhere = (0, 0, 99, 99)
    assert len(_seen(scatter, TUFT, everywhere)) == 401
    scatter.mow({(3, 3), (3, 4), (1, 1)})
    left = _seen(scatter, TUFT, everywhere)
    assert len(left) == 397 and (3, 0, -3) not in left
    assert len(_seen(scatter, TREE, everywhere)) == 1, "trees are not grass"
    scatter.remove(single)
    scatter.sow(TUFT, np.zeros((0, 4)), np.zeros((0, 2)))
    assert len(_seen(scatter, TUFT, everywhere)) == 397


def test_turf_repeats_and_keeps_off_bare_ground(scatter):
    from game.graphics.ursina_terrain_build import TUFTS_PER_TILE, sow_turf

    grassy = np.ones((60, 60), np.float32)
    grassy[:, 30:] = .1
    sow_turf(scatter, [TUFT], grassy, barred={(4, 5)})
    kind = scatter._kinds[TUFT]
    x, y = kind.tiles[:kind.count].T
    assert 60 * 30 * .5 < kind.count < 60 * 30 * TUFTS_PER_TILE
    assert x.max() < 30 and not ((x == 4) & (y == 5)).any()
    assert (np.floor(kind.rows[:kind.count, 0]) == x).all() and (np.floor(-kind.rows[:kind.count, 2]) == y).all()
    other = WorldScatter()
    sow_turf(other, [TUFT], grassy, barred={(4, 5)})
    assert np.array_equal(other._kinds[TUFT].rows, kind.rows)


# ---- half-built and damaged houses ----------------------------------------------------------

def test_half_built_is_not_the_same_as_half_burnt():
    from game.graphics.ursina_building_sync import building_state

    looks = {(done, hp): building_state(NS(is_constructed=done, hp=hp, max_hp=100)) for done in (False, True) for hp in (1, 30, 90)}
    assert {looks[False, hp] for hp in (1, 30, 90)} == {"construction"}
    assert [looks[True, hp] for hp in (1, 30, 90)] == ["damaged", "damaged", "built"]
