"""Deterministic surface placement geometry.

Deterministic surface placement geometry. Callers supply current blocked tiles
and own entity/context mutation, counters, retries and layer selection.
"""
from __future__ import annotations

import math
import zlib
from collections.abc import Set

from config import TILE_SIZE

Tile = tuple[int, int]
Point = tuple[float, float]
Footprint = tuple[int, int, int, int]


def is_legal_tile(world, blocked_tiles: Set[Tile], tile: Tile) -> bool:
    x, y = tile
    return (
        0 <= x < world.width
        and 0 <= y < world.height
        and tile not in blocked_tiles
        and bool(world.is_walkable(x, y))
    )


def is_legal_point(world, blocked_tiles: Set[Tile], point: Point) -> bool:
    x, y = point
    if not (math.isfinite(x) and math.isfinite(y)):
        return False
    tile = (int(x // TILE_SIZE), int(y // TILE_SIZE))
    return is_legal_tile(world, blocked_tiles, tile)


def footprint_perimeter(footprint: Footprint) -> tuple[Tile, ...]:
    """Keep navigation.best_adjacent_tile's existing tie order, including corners."""
    gx, gy, width, height = footprint
    if width <= 0 or height <= 0:
        return ()
    candidates: list[Tile] = []
    for x in range(gx - 1, gx + width + 1):
        candidates.append((x, gy - 1))
        candidates.append((x, gy + height))
    for y in range(gy, gy + height):
        candidates.append((gx - 1, y))
        candidates.append((gx + width, y))
    return tuple(candidates)


def nearest_legal_tile(
    world, blocked_tiles: Set[Tile], origin: Tile, *, max_radius: int = 16
) -> Tile | None:
    """Manhattan rings, row-major ties; default examines at most545 cells."""
    ox, oy = origin
    for radius in range(max_radius + 1):
        for y in range(oy - radius, oy + radius + 1):
            dx = radius - abs(y - oy)
            left = (ox - dx, y)
            if is_legal_tile(world, blocked_tiles, left):
                return left
            if dx:
                right = (ox + dx, y)
                if is_legal_tile(world, blocked_tiles, right):
                    return right
    return None


def repair_perimeter_point(
    world,
    blocked_tiles: Set[Tile],
    footprint: Footprint,
    legacy: Point,
    *,
    stable_key: str,
    slot_counter: int,
) -> Point | None:
    """Keep legal legacy coordinates exactly; choose a bounded repair otherwise.

    This function is pure. Callers increment counters only after committing a
    repaired position, and must handle None without committing an illegal exit.
    """
    if is_legal_point(world, blocked_tiles, legacy):
        return legacy
    if not all(math.isfinite(value) for value in legacy):
        return None
    legal = [
        tile for tile in footprint_perimeter(footprint)
        if is_legal_tile(world, blocked_tiles, tile)
    ]
    if legal:
        index = (zlib.crc32(stable_key.encode("utf-8")) + slot_counter) % len(legal)
        chosen = legal[index]
    else:
        origin = (int(legacy[0] // TILE_SIZE), int(legacy[1] // TILE_SIZE))
        chosen = nearest_legal_tile(world, blocked_tiles, origin)
        if chosen is None:
            return None
    return (chosen[0] * TILE_SIZE + TILE_SIZE / 2,
            chosen[1] * TILE_SIZE + TILE_SIZE / 2)
