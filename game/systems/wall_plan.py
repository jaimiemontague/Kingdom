"""Pure surveys for the castle's two player-ordered defensive rings."""

from __future__ import annotations

from dataclasses import dataclass

import config
from game.world import TileType

Tile = tuple[int, int]
Gate = tuple[Tile, Tile]


class InvalidOutline(ValueError):
    """A player-facing reason why a survey cannot be built."""


@dataclass(frozen=True)
class WallPlan:
    boundary: frozenset[Tile]
    interior: frozenset[Tile]
    gates: tuple[Gate, ...]
    landings: frozenset[Tile]
    cost: int


def adjacent(tile):
    x, y = tile
    return (x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)


def rectangle(left, top, right, bottom):
    return frozenset(
        [(x, y) for x in range(left, right + 1) for y in (top, bottom)]
        + [(x, y) for y in range(top + 1, bottom) for x in (left, right)]
    )


def footprint(b):
    w, h = b.size
    return {(x, y) for x in range(b.grid_x, b.grid_x + w)
            for y in range(b.grid_y, b.grid_y + h)}


def flood(start, allowed):
    reached = {start}
    queue = [start]
    for tile in queue:
        for n in adjacent(tile):
            if n in allowed and n not in reached:
                reached.add(n)
                queue.append(n)
    return reached


def gate_lanes(pair):
    (x, y), (a, b) = pair
    dx, dy = a - x, b - y
    if abs(dx) + abs(dy) != 1:
        raise InvalidOutline("Gates need two adjacent tiles.")
    flanks = {(x - dx, y - dy), (a + dx, b + dy)}
    landings = {(i + sign * dy, j + sign * dx) for i, j in pair for sign in (-1, 1)}
    return flanks, landings


class Survey:
    def __init__(self, sim, rings):
        self.world = sim.world
        self.castle = sim._castle_building()
        if self.castle is None or self.castle.hp <= 0:
            raise InvalidOutline("A standing castle is required.")
        self.cx, self.cy = self.world.world_to_grid(self.castle.center_x, self.castle.center_y)
        self.rings = rings
        self.lots = [b for b in sim.buildings if getattr(b, "hp", 1) > 0]
        self.occupied = set().union(*(footprint(b) for b in self.lots))
        self.inner = set()
        for ring in rings:
            self.inner.update(ring.boundary)
            self.occupied.update(ring.boundary)
            self.occupied.update(ring.landings)

    def clear(self, tile):
        return tile not in self.occupied and self.world.get_tile(*tile) != TileType.WATER

    def road_gates(self, tiles):
        """Find the two road cells nearest each outer face, even after reshaping."""
        cx, cy = self.cx, self.cy
        gates = []
        for vertical in (True, False):
            for sign in (-1, 1):
                options = []
                for x, y in tiles:
                    other = (x, y + 1) if vertical else (x + 1, y)
                    depth = sign * (x - cx if vertical else y - cy)
                    if depth <= 0 or other not in tiles:
                        continue
                    pair = ((x, y), other)
                    flanks, lane = gate_lanes(pair)
                    if flanks <= tiles and not lane & tiles and all(map(self.clear, lane)):
                        options.append((abs(y - cy if vertical else x - cx), -depth, pair))
                if not options:
                    raise InvalidOutline("Leave four straight tiles and clear gate approaches on each side.")
                gates.append(min(options)[2])
        return tuple(gates)

    def validate(self, outline, gates=None):
        tiles = frozenset(outline)
        if not tiles or not all(map(self.clear, tiles)):
            raise InvalidOutline("Keep the line on land and clear of buildings and other walls.")
        if any(sum(n in tiles for n in adjacent(t)) != 2 for t in tiles):
            raise InvalidOutline("Close the outline with straight lines. Remove any branches.")
        if flood(min(tiles), tiles) != tiles:
            raise InvalidOutline("Use a single connected outline.")
        if any(n in self.occupied for t in tiles for n in adjacent(t)):
            raise InvalidOutline("Leave one open tile between walls and buildings.")
        xs, ys = zip(*tiles)
        area = {(x, y) for x in range(min(xs) + 1, max(xs))
                for y in range(min(ys) + 1, max(ys)) if (x, y) not in tiles}
        center = self.cx, self.cy
        if center not in area:
            raise InvalidOutline("Surround the castle.")
        inside = flood(center, area)
        if any(n not in inside and n not in tiles for t in inside for n in adjacent(t)):
            raise InvalidOutline("Surround the castle.")
        if not self.inner <= inside:
            raise InvalidOutline("Enclose the whole inner wall.")
        gates = tuple(gates) if gates is not None else self.road_gates(tiles)
        if len(gates) != 4:
            raise InvalidOutline("Keep four gates on this ring.")
        lanes, doors, posts = set(), set(), set()
        for pair in gates:
            flanks, lane = gate_lanes(pair)
            if (not flanks <= tiles or not set(pair) <= tiles or lane & tiles
                    or not all(map(self.clear, lane)) or len(lane & inside) != 2
                    or doors & flanks or set(pair) & (doors | posts)):
                raise InvalidOutline("Each gate needs a straight span with clear land on both sides.")
            lanes.update(lane)
            doors.update(pair)
            posts.update(flanks)
        # Test access with gates in automatic mode. A temporary lock is not
        # a permanent obstacle. Builders clear trees as they reach the work.
        floor = {p for p in inside if self.clear(p)}
        for ring in self.rings:
            floor.update(ring.landings)
            floor.update(p for pair in ring.gates for p in pair)
        exits = {n for t in footprint(self.castle) for n in adjacent(t) if n in floor}
        if not exits:
            raise InvalidOutline("Leave an exit from the castle.")
        reached = flood(min(exits), floor)
        if not lanes.intersection(inside) <= reached:
            raise InvalidOutline("Keep all four gates connected to town.")
        for x, y in tiles:
            if not any((x + i, y + j) in reached for i in (-1, 0, 1) for j in (-1, 0, 1)):
                raise InvalidOutline("Leave space inside for the wall crew.")
        cost = len(tiles - doors) * config.WALL_GOLD_PER_TILE + len(gates) * config.WALL_GATE_GOLD
        return WallPlan(tiles, frozenset(inside), gates, frozenset(lanes), cost)

    def propose(self):
        if len(self.rings) >= 2:
            raise InvalidOutline("Both rings have been ordered.")
        # Include the settled town, leaving isolated outposts and farms out
        # of the size calculation. New lots never cause an automatic order.
        cx, cy = self.cx, self.cy
        extent = {(cx, cy)}
        for b in self.lots:
            if (getattr(b, "is_lair", False) or hasattr(b, "poi_def")
                    or b.building_type in ("farm", "graveyard")):
                continue
            if max(abs(b.grid_x - cx), abs(b.grid_y - cy)) <= config.WALL_TOWN_RADIUS:
                extent.update(footprint(b))
        xs, ys = zip(*extent)
        margin = config.WALL_INITIAL_MARGIN + 1
        left, top = min(xs) - margin, min(ys) - margin
        right, bottom = max(xs) + margin, max(ys) + margin
        if self.inner:
            ix, iy = zip(*self.inner)
            m = config.WALL_OUTER_MARGIN
            left, top = min(left, min(ix) - m), min(top, min(iy) - m)
            right, bottom = max(right, max(ix) + m), max(bottom, max(iy) + m)

        self.default = rectangle(left, top, right, bottom)
        # Try the intended outline first, then slide the fewest sides.
        # Index obstructed cells once, so a lake at a corner can move two
        # sides together without re-running a flood fill for every offset.
        try:
            return self.validate(self.default)
        except InvalidOutline:
            pass
        reach = 22
        rows, columns = {}, {}
        for x in range(left - reach, right + reach + 1):
            for y in range(top - reach, bottom + reach + 1):
                if not self.clear((x, y)) or not all(map(self.clear, adjacent((x, y)))):
                    rows.setdefault(y, set()).add(x)
                    columns.setdefault(x, set()).add(y)
        shifts = (0, 1, -1, 2, -2, *range(3, reach + 1))
        def clear(index, key, lo, hi):
            return not any(lo <= n <= hi for n in index.get(key, ()))
        choices = []
        for up in shifts:
            north = top - up
            if not clear(rows, north, left + 2, right - 2):
                continue
            for down in shifts:
                south = bottom + down
                if not clear(rows, south, left + 2, right - 2):
                    continue
                def fits(x):
                    return (clear(columns, x, north, south)
                            and clear(rows, north, min(x, cx), max(x, cx))
                            and clear(rows, south, min(x, cx), max(x, cx)))
                west = next((left - d for d in shifts if fits(left - d)), None)
                east = next((right + d for d in shifts if fits(right + d)), None)
                if west is not None and east is not None:
                    price = abs(up) + abs(down) + abs(left - west) + abs(east - right)
                    choices.append((price, west, north, east, south))
        for _, *bounds in sorted(choices)[:12]:
            try:
                return self.validate(rectangle(*bounds))
            except InvalidOutline:
                continue
        raise InvalidOutline("No clear rectangle. Edit the outline to avoid obstacles.")
