"""Optional strategic advice. All spawning, movement and combat stay in the sim."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

from config import (
    COMMANDER_INTERVAL_MS, COMMANDER_REPLY_WINDOW_MS, COMMANDER_RALLY_RADIUS_TILES,
    COMMANDER_ARRIVAL_TILES, COMMANDER_STUCK_MS, TILE_SIZE,
)
from game.entities.enemy import EnemyState
from game.sim.placement import nearest_legal_tile
from game.sim.timebase import now_ms
from game.systems.navigation import advance_along_path_to, is_legal_motion_segment, step_towards
from game.systems.pathfinding import blocked_tiles_for
from game.world import TileType


_PROMPT = """Advise the monsters in a strategy game. Return only a JSON object.
Tiles are [x,y], east is +x, south is +y. Pick useful initial approaches to town.
Keep most attacks on their normal routes. Favor a small number of nearby
approaches that avoid concentrated heroes. Avoid sending units through town
to reach the far side. Repeat a source's direction to keep it next minute.
Use {"rallies":{"source_id":"NE"},"rebuild":{"type":"wolf_den","site":"S"}}.
Use only supplied source IDs, rally directions, rebuild types and site keys.
Routes apply to future spawns only. Omit sources for normal behavior. 'wave' is
the scheduled wave, 'wild' is the ordinary spawner. Omit rebuild if no sites.
Rebuilding is only a preference for the next legal replacement. You cannot
order attacks, name targets, move existing units, or change spawns."""

_DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def _ring(cx, cy, radius, offset=0.0):
    for i, name in enumerate(_DIRECTIONS):
        angle = i * math.pi / 4 + offset
        yield name, (cx + round(radius * math.sin(angle)), cy - round(radius * math.cos(angle)))


@dataclass
class _March:
    x: float
    y: float
    hp: int
    best_distance: float
    progress_ms: int


class EnemyCommander:
    """Session-local orders. The provider sees only a detached JSON briefing."""

    def __init__(self):
        self.next_request_ms = 0
        self.pending = None
        self.routes = {}
        self.rebuild = None
        self.status = "Waiting for first orders"

    def update(self, brain, lairs, ctx):
        now = now_ms()
        # Apply on a fixed simulation boundary, never on the provider thread.
        if self.pending is not None and now >= self.apply_ms:
            reply, self.pending = self.pending, None
            if reply.done() and not reply.cancelled():
                self._accept(reply.result())
            else:
                reply.cancel()
                self._accept(None)
        if now < self.next_request_ms:
            return
        self.next_request_ms = now + COMMANDER_INTERVAL_MS
        self.apply_ms = now + COMMANDER_REPLY_WINDOW_MS
        briefing = self._briefing(lairs, ctx, now)
        self.pending = brain.request_enemy_orders(_PROMPT, json.dumps(briefing, separators=(",", ":")))

    def _briefing(self, lairs, ctx, now):
        cx, cy = lairs._castle_tile(ctx.buildings)
        blocked = blocked_tiles_for(ctx.buildings)
        self.points = {}
        for name, pos in _ring(cx, cy, COMMANDER_RALLY_RADIUS_TILES):
            tile = nearest_legal_tile(ctx.world, blocked, pos, max_radius=3)
            if tile is not None:
                self.points[name] = tile
        self.sources = {"wild": None, "wave": None}
        for lair in lairs.lairs:
            if lair.hp > 0 and lair.raid_roster():
                self.sources[lairs._raid_key(lair)] = [lair.grid_x, lair.grid_y]

        self.sites = {}
        self.types = tuple(lairs.rebuild_types)
        if lairs.regrowth_upcoming((self.next_request_ms + COMMANDER_REPLY_WINDOW_MS) / 1000):
            # Reserve room for the largest allowed footprint. Check again at construction.
            for radius in lairs.rebuild_radii():
                # The cardinal axes run down the main roads. Look just beside them.
                for name, (x, y) in _ring(cx, cy, radius, offset=math.pi / 20):
                    if name in self.sites or not lairs.valid_rebuild_site(x, y, (3, 3), ctx.buildings):
                        continue
                    if any(ctx.world.get_tile(x + dx, y + dy) == TileType.PATH
                           for dx in range(3) for dy in range(3)):
                        continue
                    self.sites[name] = (x, y)
        return {
            "seconds": now // 1000, "castle": [cx, cy],
            "town": [[str(getattr(b.building_type, "value", b.building_type)), b.grid_x, b.grid_y]
                     for b in ctx.buildings if lairs._is_raid_objective(b)],
            "heroes": [[int(h.x // TILE_SIZE), int(h.y // TILE_SIZE)] for h in ctx.heroes
                       if h.is_alive and not getattr(h, "layer", 0)],
            "sources": self.sources, "rally_points": self.points, "current": self.routes,
            "rebuild_sites": self.sites, "rebuild_types": list(self.types) if self.sites else [],
        }

    def _accept(self, raw):
        self.routes = {}
        self.rebuild = None
        self.status = "Using normal monster AI"
        if not isinstance(raw, str) or len(raw) > 4096:
            return
        try:
            data = json.loads(raw.strip().removeprefix("```json").removesuffix("```"))
        except (ValueError, RecursionError):
            return
        if not isinstance(data, dict) or data.keys() - {"rallies", "rebuild"}:
            return
        routes = data.get("rallies", {})
        if not isinstance(routes, dict) or any(
            source not in self.sources or not isinstance(direction, str) or direction not in self.points
            for source, direction in routes.items()
        ):
            return
        choice = data.get("rebuild")
        if choice is not None:
            if not isinstance(choice, dict) or choice.keys() != {"type", "site"}:
                return
            kind, site = choice["type"], choice["site"]
            if not (isinstance(kind, str) and kind in self.types and isinstance(site, str) and site in self.sites):
                return
            self.rebuild = (kind, *self.sites[site])
        self.routes = routes
        self.status = f"{len(routes)} rally order{'s' if len(routes) != 1 else ''}"
        if self.rebuild:
            self.status += ", rebuild selected"

    def dispatch(self, enemy, source):
        """Copy one waypoint at birth. Later orders never redirect this unit."""
        direction = self.routes.get(source)
        if direction is None or direction not in self.points:
            return
        tx, ty = self.points[direction]
        x, y = (tx + 0.5) * TILE_SIZE, (ty + 0.5) * TILE_SIZE
        enemy._rally = _March(x, y, enemy.hp, enemy.distance_to(x, y), now_ms())

    @staticmethod
    def release(enemy):
        enemy._rally = None
        enemy.path = []
        enemy._path_goal = None
        enemy._path_partial = False
        enemy._next_replan_ms = 0
        enemy._path_commit_until_ms = 0

    def march(self, enemy, lairs, buildings, dt, now):
        """Return True only while this tick is spent walking to an initial waypoint."""
        order = getattr(enemy, "_rally", None)
        if order is None:
            return False
        distance = enemy.distance_to(order.x, order.y)
        if distance < order.best_distance - TILE_SIZE / 2:
            order.best_distance, order.progress_ms = distance, now
        arrived = distance <= COMMANDER_ARRIVAL_TILES * TILE_SIZE
        hit = enemy.hp < order.hp
        if arrived or hit or not enemy.is_alive or now - order.progress_ms >= COMMANDER_STUCK_MS:
            self.release(enemy)
            if hit:
                enemy.target = None  # normal combat AI retaliates immediately
            elif arrived and getattr(enemy, "lair_raider", False):
                # The same nearest-building rule, now from the approach point.
                enemy.target = enemy._raid_objective = lairs._pick_raid_objective(enemy.x, enemy.y, buildings)
            return False
        enemy.state = EnemyState.MOVING
        world = lairs.world
        candidate = step_towards(enemy.x, enemy.y, order.x, order.y, enemy.speed, dt)[:2]
        if not getattr(enemy, "path", None) and is_legal_motion_segment(
            world, buildings, (enemy.x, enemy.y), candidate
        ):
            enemy.move_towards(order.x, order.y, dt)
        else:
            advance_along_path_to(enemy, world, buildings, order.x, order.y, dt, now,
                                  validate_step=True, allow_partial=True, nonhero_profile=True)
        return True
