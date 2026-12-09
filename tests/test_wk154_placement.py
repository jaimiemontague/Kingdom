"""WK154 shared placement geometry contracts and bounded recovery search."""
from types import SimpleNamespace

from config import TILE_SIZE
from game.sim.placement import (
    footprint_perimeter, is_legal_point, nearest_legal_tile, repair_perimeter_point,
)


def _world(unwalkable=()):
    return SimpleNamespace(width=100, height=100,
                           is_walkable=lambda x, y: (x, y) not in unwalkable)


def _blocked(footprint):
    gx, gy, width, height = footprint
    return {(x, y) for y in range(gy, gy + height) for x in range(gx, gx + width)}


def test_legal_legacy_float_point_is_not_snapped_or_copied():
    footprint = (10, 10, 2, 2)
    legacy = (12 * TILE_SIZE + 0.125, 11 * TILE_SIZE + 0.75)
    assert repair_perimeter_point(_world(), _blocked(footprint), footprint, legacy,
                                  stable_key="hero", slot_counter=71) is legacy


def test_rectangular_perimeter_keeps_legacy_nearest_tie_order():
    ring = footprint_perimeter((5, 5, 3, 4))
    assert ring[:4] == ((4, 4), (4, 9), (5, 4), (5, 9))
    assert ring[-4:] == ((4, 7), (8, 7), (4, 8), (8, 8))
    assert len(ring) == len(set(ring)) == 18


def test_illegal_three_wide_exit_repairs_outside_all_footprints():
    footprint = (5, 5, 3, 4)
    blocked = _blocked(footprint) | {(8, 7), (8, 8)}
    legacy = (7.5 * TILE_SIZE, 7 * TILE_SIZE)
    assert not is_legal_point(_world(), blocked, legacy)
    first = repair_perimeter_point(_world(), blocked, footprint, legacy,
                                   stable_key="hero", slot_counter=0)
    second = repair_perimeter_point(_world(), blocked, footprint, legacy,
                                    stable_key="hero", slot_counter=1)
    assert is_legal_point(_world(), blocked, first)
    assert is_legal_point(_world(), blocked, second)
    assert first != second


def test_nearest_fallback_row_major_ties_bounds_and_terrain():
    assert nearest_legal_tile(_world(), {(5, 5)}, (5, 5)) == (5, 4)
    assert nearest_legal_tile(_world({(5, 4)}), {(5, 5)}, (5, 5)) == (4, 5)
    assert not is_legal_point(_world(), set(), (-0.1, 32.0))
    assert not is_legal_point(_world(), set(), (float("nan"), 32.0))


def test_all_blocked_fallback_has_explicit_failure_and_fixed_bound():
    calls = []
    world = SimpleNamespace(width=100, height=100,
                            is_walkable=lambda x, y: calls.append((x, y)) or False)
    assert nearest_legal_tile(world, set(), (50, 50)) is None
    assert len(calls) == len(set(calls)) == 545
