"""The town wall is put together from forged pieces: the right one on each tile, turned the right way."""
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from game.graphics import ursina_fortifications as walls
from game.graphics.world_model_asset import LEAF, read_world_model
from game.systems.fortifications import Section

PIECES = Path(__file__).resolve().parents[1] / "assets" / "models" / "walls"


def _ring(x0=2, y0=2, x1=9, y1=8):
    boundary = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if x in (x0, x1) or y in (y0, y1)}
    return NS(boundary=boundary, interior={(x, y) for x in range(x0 + 1, x1) for y in range(y0 + 1, y1)})


def _section(tile, **state):
    return Section((tile,), 1, "East", 100, **{"hp": 100, "built": True, **state})


def test_every_straight_piece_faces_out_of_the_town():
    ring = _ring()
    for tile, out in (((5, 2), (0, 1)), ((5, 8), (0, -1)), ((2, 5), (-1, 0)), ((9, 5), (1, 0))):
        assert walls.wall_piece(tile, _section(tile), ring)[1] == out     # world z runs north, tile y south


def test_corners_put_their_arms_along_the_wall():
    ring = _ring()
    for x, y in ((2, 2), (9, 2), (2, 8), (9, 8)):
        name, (ox, oz) = walls.wall_piece((x, y), _section((x, y)), ring)
        assert name == "wall_corner"
        for dx, dz in ((ox, oz), (-oz, ox)):
            assert (x + dx, y - dz) in ring.boundary


@pytest.mark.parametrize("tile", [(5, 2), (2, 2)])
def test_a_wall_shows_how_it_is_doing_and_mends_to_what_it_was(tile):
    ring, section, seen = _ring(), _section(tile, built=False, hp=0), []
    for built, hp in ((False, 0), (True, 100), (True, 30), (True, 0), (True, 100)):
        section.built, section.hp = built, hp
        seen.append(walls.wall_piece(tile, section, ring)[0])
        assert (PIECES / f"{seen[-1]}.glb").is_file()
    assert seen[1] == seen[4] and len(set(seen)) == 4
    tops = [read_world_model(PIECES / f"{name}.glb").vertices["vertex"][:, 1].max() for name in seen]
    assert tops[1] > tops[2] > tops[3]


@pytest.mark.parametrize("tiles, sides", [(((2, 4), (2, 5)), {(-1, 0)}), (((4, 2), (5, 2)), {(0, 1)})])
def test_gates_stand_across_their_two_tiles(tiles, sides):
    ring = _ring()
    gate = Section(tiles, 1, "West", 100, hp=100, built=True)
    assert walls.wall_piece(tiles[0], gate, ring) is None
    x, z, out = walls.gate_place(gate, ring)
    assert out in sides
    assert (x, z) == (sum(t[0] for t in tiles) / 2 + .5, -sum(t[1] for t in tiles) / 2 - .5)


def test_locking_a_gate_only_changes_its_banners():
    shown = []

    class Mesh:
        def add(self, name, *a, **k):
            shown.append(name)

    view = walls.FortificationView()
    ring = _ring()
    gate = Section(((2, 4), (2, 5)), 1, "West", 100, hp=100, built=True)
    bars = NS(set_y=lambda y: None, set_sy=lambda s: None, remove_node=lambda: None)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(walls, "_portcullis", lambda *a: bars)
        view._gate(Mesh(), gate, ring, None)
        gate.locked = True
        view._gate(Mesh(), gate, ring, None)
        gate.hp = 0
        view._gate(Mesh(), gate, ring, None)
    assert shown == ["gate", "gate_banners_open", "gate", "gate_banners_locked", "gate_ruin"]
    assert not view.bars, "nothing left to raise in a fallen gate"


@pytest.mark.parametrize("out", [(0, -1), (0, 1), (1, 0), (-1, 0)])
def test_turned_pieces_keep_their_shape_and_their_grain(out):
    piece = read_world_model(PIECES / "wall_a.glb").vertices
    made = walls.turned(piece, out)
    # What pointed at the viewer (-z in the game) now points out of the town.
    assert np.allclose(made["vertex"][:, 0] * out[0] + made["vertex"][:, 2] * out[1], -piece["vertex"][:, 2], atol=1e-6)
    assert np.allclose(np.linalg.norm(made["normal"], axis=1), np.linalg.norm(piece["normal"], axis=1))
    hard = (piece["surface"][:, 0] & LEAF) == 0
    grain = [(v["surface"][hard, 0] >> 4) & 3 for v in (piece, made)]
    lying = np.isin(grain[0], (1, 2))
    assert (grain[1][lying] == (3 - grain[0][lying] if out[0] else grain[0][lying])).all()


def test_portcullis_never_pokes_through_the_roof():
    placed = {}
    node = NS(set_y=lambda y: placed.update(y=y), set_sy=lambda s: placed.update(s=s))
    for lift in (0, .25, .5, .75, 1):
        walls.raise_portcullis(node, 3.0, lift)
        assert placed["y"] == 3 + lift and placed["y"] + 1.17 * placed["s"] <= 3 + walls.ARCH_TOP + .06
