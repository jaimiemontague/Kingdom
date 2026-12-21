"""Exercise actual Hearthwood meshes without opening a window."""

from types import SimpleNamespace

import pytest

from game.graphics import ursina_fortifications as walls
from game.systems.fortifications import Section


@pytest.mark.parametrize("tiles", [((2, 4), (3, 4)), ((2, 4), (2, 5))])
def test_gate_standards_change_without_recoloring_the_stone(tiles, monkeypatch):
    monkeypatch.setattr(walls, "get_terrain_height", lambda x, z: 0.)
    monkeypatch.setattr(walls.Blocks, "entity", lambda mesh: SimpleNamespace(mesh=mesh))
    gate = Section(tiles, 1, "West", 100, hp=100, built=True)
    auto, locked = walls.Blocks(), walls.Blocks()
    bars = auto.gate(gate)
    gate.locked = True
    locked.gate(gate)
    assert auto.vertices == locked.vertices
    assert auto.colors != locked.colors
    assert set(auto.colors) & set(locked.colors)
    for mesh in (auto, locked, bars.mesh):
        assert len(mesh.vertices) == len(mesh.colors)
        assert len(mesh.indices) % 3 == 0
        assert set(mesh.indices) == set(range(len(mesh.vertices)))


def test_corner_damage_and_repair_rebuild_the_same_stonework(monkeypatch):
    monkeypatch.setattr(walls, "get_terrain_height", lambda x, z: 0.)
    tile = (4, 4)
    boundary = {tile, (3, 4), (4, 5)}
    corner = Section((tile,), 1, "East", 100, built=True)

    def shape(hp):
        corner.hp = hp
        mesh = walls.Blocks()
        mesh.span(tile, corner, boundary)
        return mesh.vertices, mesh.colors

    original = shape(100)
    damaged = shape(25)
    rubble = shape(0)
    assert original == shape(100)
    assert max(y for _, y, _ in rubble[0]) < max(y for _, y, _ in damaged[0])
    assert max(y for _, y, _ in damaged[0]) < max(y for _, y, _ in original[0])
