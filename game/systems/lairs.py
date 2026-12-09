"""
Lair system: places monster lairs in the world and updates them to spawn enemies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from config import (
    MAP_WIDTH,
    MAP_HEIGHT,
    LAIR_INITIAL_COUNT,
    LAIR_MIN_DISTANCE_FROM_CASTLE_TILES,
    LAIR_OPENING_DORMANT_SECONDS,
    LAIR_OPENING_RAMP_END_SECONDS,
    LAIR_OPENING_INITIAL_RATE,
)
from game.entities.lair import GoblinCamp, WolfDen, SkeletonCrypt, SpiderNest, BanditCamp, MonsterLair
from game.sim.determinism import get_rng
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.protocol import GameSystem, SystemContext
from game.systems.pathfinding import invalidate_blocked_cache

if TYPE_CHECKING:
    from game.systems.difficulty import DifficultySystem


@dataclass
class LairSpawnSpec:
    lair_cls: type[MonsterLair]
    weight: int


DEFAULT_LAIR_SPECS: list[LairSpawnSpec] = [
    LairSpawnSpec(GoblinCamp, 5),
    LairSpawnSpec(WolfDen, 4),
    LairSpawnSpec(SkeletonCrypt, 2),
    LairSpawnSpec(SpiderNest, 4),
    LairSpawnSpec(BanditCamp, 2),
]


class LairSystem(GameSystem):
    def __init__(self, world, difficulty: "DifficultySystem | None" = None,
                 *, opening_start_ms: int | None = None):
        self.world = world
        self.difficulty = difficulty
        self.lairs: list[MonsterLair] = []
        # Deterministic stream for lair placement / type selection.
        self.rng = get_rng("lair_system")
        # Engines pass their session origin explicitly because their public clock
        # is published only after all systems have been constructed.
        self._opening_start_ms = int(sim_now_ms() if opening_start_ms is None else opening_start_ms)

    def _distance_tiles(self, ax: int, ay: int, bx: int, by: int) -> float:
        dx = ax - bx
        dy = ay - by
        return (dx * dx + dy * dy) ** 0.5

    def _overlaps_existing(self, gx: int, gy: int, size: tuple[int, int], buildings: list) -> bool:
        for b in buildings or []:
            if getattr(b, "hp", 1) <= 0:
                continue
            for dx in range(size[0]):
                for dy in range(size[1]):
                    if hasattr(b, "occupies_tile") and b.occupies_tile(gx + dx, gy + dy):
                        return True
        return False

    def _pick_lair_type(self) -> type[MonsterLair]:
        bag: list[type[MonsterLair]] = []
        for spec in DEFAULT_LAIR_SPECS:
            bag.extend([spec.lair_cls] * max(1, int(spec.weight)))
        rng = getattr(self, "rng", get_rng("lair_system"))
        return rng.choice(bag)

    def spawn_initial_lairs(self, buildings: list, castle) -> list[MonsterLair]:
        """
        Create and register initial lairs, also appending them to `buildings`.
        """
        castle_gx = getattr(castle, "grid_x", MAP_WIDTH // 2)
        castle_gy = getattr(castle, "grid_y", MAP_HEIGHT // 2)

        created: list[MonsterLair] = []
        tries = 0
        max_tries = LAIR_INITIAL_COUNT * 250

        # Try to ensure early variety: prefer unique lair types until we've placed at least
        # `min(LAIR_INITIAL_COUNT, len(DEFAULT_LAIR_SPECS))` distinct lairs (if placement allows).
        want_unique = min(int(LAIR_INITIAL_COUNT), len(DEFAULT_LAIR_SPECS))
        used: set[type[MonsterLair]] = set()

        while len(created) < LAIR_INITIAL_COUNT and tries < max_tries:
            tries += 1
            lair_cls = self._pick_lair_type()
            if len(used) < want_unique and lair_cls in used:
                continue

            # Create a temp at (0,0) to read size, then discard if invalid
            tmp = lair_cls(0, 0)
            w, h = tmp.size

            rng = getattr(self, "rng", get_rng("lair_system"))
            gx = rng.randint(1, max(1, MAP_WIDTH - w - 2))
            gy = rng.randint(1, max(1, MAP_HEIGHT - h - 2))

            if not self.world.is_buildable(gx, gy, w, h):
                continue
            if self._overlaps_existing(gx, gy, (w, h), buildings):
                continue
            if self._distance_tiles(gx, gy, castle_gx, castle_gy) < LAIR_MIN_DISTANCE_FROM_CASTLE_TILES:
                continue

            lair = lair_cls(gx, gy)
            self.lairs.append(lair)
            buildings.append(lair)
            invalidate_blocked_cache()
            created.append(lair)
            used.add(lair_cls)

        print(f"[LairSystem] Placed {len(created)} lairs: "
              f"{[(l.grid_x, l.grid_y, type(l).__name__) for l in created]}")
        return created

    def update(self, ctx: SystemContext, dt: float) -> None:
        """Protocol update hook that appends spawned lair enemies to shared context."""
        spawned = self.spawn_enemies(dt, ctx.buildings)
        if spawned:
            ctx.enemies.extend(spawned)

    def spawn_enemies(self, dt: float, buildings: list) -> list:
        """
        Update lairs; return a list of newly spawned enemies.

        Lairs are stored both in `self.lairs` and in the shared `buildings` list.
        WK60: applies difficulty multipliers to lair spawn intervals and enemy stats.
        """
        elapsed_sec = max(0.0, (int(sim_now_ms()) - self._opening_start_ms) / 1000.0)
        if elapsed_sec < LAIR_OPENING_DORMANT_SECONDS:
            # Do not accumulate a timer debt that bursts on the activation tick.
            return []
        ramp_span = max(1.0, LAIR_OPENING_RAMP_END_SECONDS - LAIR_OPENING_DORMANT_SECONDS)
        ramp_progress = min(1.0, (elapsed_sec - LAIR_OPENING_DORMANT_SECONDS) / ramp_span)
        rate = LAIR_OPENING_INITIAL_RATE + (1.0 - LAIR_OPENING_INITIAL_RATE) * ramp_progress
        # Difficulty still composes with the session-relative opening envelope.
        effective_dt = dt * rate
        if self.difficulty is not None:
            interval_mult = self.difficulty.get_multiplier("spawn_interval")
            if interval_mult > 0:
                # Higher interval_mult = slower spawns → divide dt by it so the timer ticks slower
                effective_dt /= interval_mult

        spawned = []
        for lair in list(self.lairs):
            if lair.hp <= 0:
                continue
            new_enemies = lair.update(effective_dt, self.world, buildings)
            spawned.extend(new_enemies)

        # WK60: apply difficulty HP/damage multipliers to newly spawned lair enemies
        # WK72: scaling consolidated into DifficultySystem.apply_to_enemy
        if spawned and self.difficulty is not None:
            for enemy in spawned:
                self.difficulty.apply_to_enemy(enemy)

        return spawned





