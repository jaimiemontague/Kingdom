"""wk178 graveyards: the fallen do not rest.

Jaimie (2026-12-19): Majesty "had a system where, every 15 heroes that died or
so, it'd make a graveyard that would be around town and occasionally pump out a
skeleton or a zombie ... do it for every 20 heroes."

Every GRAVEYARD_DEATHS_PER_GRAVEYARD hero deaths (counted by
game/sim/combat_feedback.emit_new_deaths, one count per actual death) one
Graveyard lair rises on open ground GRAVEYARD_MIN_DIST_TILES ..
GRAVEYARD_MAX_DIST_TILES from the castle, up to GRAVEYARD_MAX per session.
The graveyard joins the LairSystem (so it spawns through the normal lair loop,
renders as a lair, and heroes / bounties can raze it); see Graveyard in
game/entities/lair.py for its spawning rule.

Determinism: placement draws from its own "graveyards" RNG stream, and only
when a graveyard is due (never in the WK67 digest window: no hero dies there).
"""
from __future__ import annotations

import math

from config import (
    GRAVEYARD_DEATHS_PER_GRAVEYARD,
    GRAVEYARD_MAX,
    GRAVEYARD_MAX_DIST_TILES,
    GRAVEYARD_MIN_DIST_TILES,
    MAP_HEIGHT,
    MAP_WIDTH,
)
from game.entities.lair import Graveyard
from game.sim.determinism import get_rng
from game.systems.pathfinding import invalidate_blocked_cache

_SIZE = (3, 3)
_MARGIN = 1  # keep one free tile around it so roads and doors stay open
_TRIES_PER_RING = 160
_WIDEN_STEPS = 3  # if the ring is full, look further out (+6 tiles per step)
_REVEAL_RADIUS_TILES = 4  # the player sees it rise


class GraveyardSystem:
    def __init__(self) -> None:
        self.hero_deaths = 0
        self.graveyards_raised = 0
        self.placements_failed = 0

    def note_hero_death(self) -> None:
        self.hero_deaths += 1

    def graveyards_due(self) -> int:
        per = max(1, int(GRAVEYARD_DEATHS_PER_GRAVEYARD))
        return min(int(GRAVEYARD_MAX), self.hero_deaths // per)

    def update(self, sim) -> Graveyard | None:
        """Raise at most one graveyard per call when one is due."""
        if self.graveyards_raised + self.placements_failed >= self.graveyards_due():
            return None
        castle = next((b for b in sim.buildings
                       if str(getattr(getattr(b, "building_type", ""), "value",
                                      getattr(b, "building_type", ""))) == "castle"
                       and getattr(b, "hp", 0) > 0), None)
        world = getattr(sim, "world", None)
        if castle is None or world is None or not hasattr(world, "is_buildable"):
            self.placements_failed += 1
            return None
        spot = self._find_spot(sim, world, castle)
        if spot is None:
            self.placements_failed += 1  # no room: skip this one rather than retry every tick
            return None
        graveyard = Graveyard(spot[0], spot[1])
        graveyard.opening_stagger_index = 0  # past the opening window: full rate
        lair_system = sim.lair_system
        elapsed_sec = max(0.0, (int(sim._sim_now_ms) - int(getattr(lair_system, "_opening_start_ms", 0))) / 1000.0)
        graveyard.regrown_at_sec = elapsed_sec
        lair_system.lairs.append(graveyard)
        sim.buildings.append(graveyard)
        invalidate_blocked_cache()
        self._reveal(sim, world, graveyard)
        self.graveyards_raised += 1
        bus = getattr(sim, "event_bus", None)
        if bus is not None:
            bus.emit({
                "type": "graveyard_risen",
                "x": float(graveyard.center_x), "y": float(graveyard.center_y),
                "grid_x": int(spot[0]), "grid_y": int(spot[1]),
                "hero_deaths": int(self.hero_deaths),
                "graveyards": int(self.graveyards_raised),
                "time_ms": int(sim._sim_now_ms),
            })
            bus.emit({
                "type": "hud_message",
                "text": f"{self.hero_deaths} heroes have fallen - a graveyard rises near the town!",
                "color": (190, 170, 255),
            })
        return graveyard

    @staticmethod
    def _reveal(sim, world, graveyard) -> None:
        """Mark the ground around a new graveyard explored, so the player sees it
        rise (same fog bookkeeping as the /revealmap console command)."""
        reveal = getattr(world, "_reveal_circle", None)
        if not callable(reveal):
            return
        reveal(int(graveyard.grid_x) + 1, int(graveyard.grid_y) + 1, _REVEAL_RADIUS_TILES)
        sim._fog_revealers_snapshot = None
        sim._fog_revision = int(getattr(sim, "_fog_revision", 0)) + 1

    def _find_spot(self, sim, world, castle) -> tuple[int, int] | None:
        rng = get_rng("graveyards")
        cw, ch = getattr(castle, "size", (3, 3))
        cx = float(getattr(castle, "grid_x", MAP_WIDTH // 2)) + cw / 2.0
        cy = float(getattr(castle, "grid_y", MAP_HEIGHT // 2)) + ch / 2.0
        w, h = _SIZE
        lo, hi = float(GRAVEYARD_MIN_DIST_TILES), float(GRAVEYARD_MAX_DIST_TILES)
        live = [b for b in sim.buildings if getattr(b, "hp", 1) > 0]
        for step in range(_WIDEN_STEPS + 1):
            r_lo, r_hi = lo + 6.0 * step, hi + 6.0 * step
            for _ in range(_TRIES_PER_RING):
                ang = rng.random() * 2.0 * math.pi
                dist = r_lo + rng.random() * (r_hi - r_lo)
                gx = int(round(cx + dist * math.cos(ang) - w / 2.0))
                gy = int(round(cy + dist * math.sin(ang) - h / 2.0))
                if gx < 1 or gy < 1 or gx + w >= MAP_WIDTH - 1 or gy + h >= MAP_HEIGHT - 1:
                    continue
                if not world.is_buildable(gx, gy, w, h):
                    continue
                if self._on_road(world, gx, gy):
                    continue
                if self._crowded(gx, gy, live):
                    continue
                return gx, gy
        return None

    @staticmethod
    def _on_road(world, gx: int, gy: int) -> bool:
        get_tile = getattr(world, "get_tile", None)
        if not callable(get_tile):
            return False
        from game.world import TileType

        return any(get_tile(gx + dx, gy + dy) == TileType.PATH
                   for dy in range(_SIZE[1]) for dx in range(_SIZE[0]))

    @staticmethod
    def _crowded(gx: int, gy: int, buildings: list) -> bool:
        """True if any building overlaps the graveyard plus its free margin."""
        x0, y0 = gx - _MARGIN, gy - _MARGIN
        x1, y1 = gx + _SIZE[0] + _MARGIN, gy + _SIZE[1] + _MARGIN
        for b in buildings:
            bx, by = int(getattr(b, "grid_x", -999)), int(getattr(b, "grid_y", -999))
            bw, bh = getattr(b, "size", (1, 1))
            if bx < x1 and bx + int(bw) > x0 and by < y1 and by + int(bh) > y0:
                return True
        return False
