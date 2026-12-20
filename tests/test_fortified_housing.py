"""Civilian growth uses ordered wall footprints, including custom outlines."""
from types import SimpleNamespace

import pytest

from config import BUILDING_SIZES
from game.entities.buildings.castle import Castle
from game.entities.neutral_buildings import House
from game.systems.neutral_buildings import NeutralBuildingSystem
from game.world import TileType, World


def rectangle(left, top, right, bottom):
    whole = {(x, y) for x in range(left, right + 1) for y in range(top, bottom + 1)}
    interior = frozenset((x, y) for x, y in whole if left < x < right and top < y < bottom)
    return SimpleNamespace(interior=interior, boundary=frozenset(whole - interior))


def settlement(*rings):
    world = World.__new__(World)
    world.width = world.height = 80
    world.tiles = [[TileType.GRASS] * world.width for _ in range(world.height)]
    world.fortifications = SimpleNamespace(
        rings=list(rings), reserved_tiles=set().union(*(r.boundary for r in rings)))
    return NeutralBuildingSystem(world), Castle(29, 29)


def test_newest_wall_uses_spare_land_before_nearer_outside_site():
    first = rectangle(26, 26, 34, 34)
    second = rectangle(23, 23, 51, 37)
    system, castle = settlement(first, second)
    # All interior land except the road and one remote plot is occupied.
    world = system.world
    for x, y in second.interior:
        world.set_tile(x, y, TileType.PATH if y == 30 else TileType.WATER)
    world.set_tile(47, 27, TileType.GRASS)
    buildings = [castle]
    heroes = [SimpleNamespace(is_alive=True)]
    system.tick(system.spawn_interval_sec, buildings, heroes, [], castle)
    plot = buildings[-1]
    assert plot.building_type == "house"
    assert (plot.grid_x, plot.grid_y) == (47, 27)
    assert len(world.fortifications.rings) == 2


def test_full_town_spills_past_old_radius_without_changing_the_wall():
    ring = rectangle(10, 10, 50, 50)
    system, castle = settlement(ring)
    for tile in ring.interior:
        system.world.set_tile(*tile, TileType.PATH)
    for kind in ("house", "food_stand", "farm"):
        x, y = system._fortified_spot(system.world.fortifications, kind, castle, [castle])
        w, h = BUILDING_SIZES[kind]
        footprint = {(i, j) for i in range(x, x + w) for j in range(y, y + h)}
        assert footprint.isdisjoint(ring.interior | ring.boundary)
    assert system.world.fortifications.rings == [ring]


@pytest.mark.parametrize("obstacle", [None, "building", "wall", "water"])
def test_inside_farm_needs_a_whole_farm_of_clearance_on_every_side(obstacle):
    # One grass opening between the rings fits exactly one farm plus its margins.
    w, h = BUILDING_SIZES["farm"]
    first = rectangle(26, 26, 34, 34)
    x, y = 35, 26
    outer = rectangle(22, 22, x + 3*w, 38)
    system, castle = settlement(first, outer)
    buildings = [castle]
    for tx, ty in outer.interior:
        if not (x <= tx < x + 3*w and y <= ty < y + 3*h):
            system.world.set_tile(tx, ty, TileType.WATER)
    if obstacle == "building":
        buildings.append(House(x, y))
    elif obstacle == "wall":
        first.boundary |= {(x, y)}
    elif obstacle == "water":
        system.world.set_tile(x + 3*w - 1, y + 3*h - 1, TileType.WATER)
    spot = system._fortified_spot(system.world.fortifications, "farm", castle, buildings)
    if obstacle:
        assert spot is not None and spot not in outer.interior
    else:
        assert spot == (x + w, y + h)


def test_pending_exterior_house_rechecks_newly_available_interior_space():
    ring = rectangle(24, 24, 36, 36)
    system, castle = settlement(ring)
    system._pending_plot = ("house", 21, 21)
    spot = system._fortified_spot(system.world.fortifications, "house", castle, [castle])
    assert spot in ring.interior
