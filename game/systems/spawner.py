"""
Enemy spawning system.
"""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

from config import (
    TILE_SIZE,
    MAP_WIDTH,
    MAP_HEIGHT,
    GOBLIN_SPAWN_INTERVAL,
    SPAWNER_INITIAL_NO_SPAWN_MS,
    SPAWNER_FIRST_WAVE_INTERVAL_MS,
    SPAWNER_EXTRA_SPAWN_DELAY_MS,
    SPAWNER_GOBLIN_INTERVAL_MULT,
)
from game.entities.enemy import Goblin, Wolf, Skeleton, SkeletonArcher, Spider, Bandit
from game.sim.determinism import get_rng
from game.systems.protocol import GameSystem, SystemContext

if TYPE_CHECKING:
    from game.systems.difficulty import DifficultySystem


# WK60: weighted enemy pool for mixed-type trickle spawns (not Goblins-only).
# Weight shifts toward tougher enemies as game_time increases.
_ENEMY_POOL_EARLY = [
    (Goblin, 6),
    (Wolf, 3),
    (Spider, 2),
]
_ENEMY_POOL_MID = [
    (Goblin, 3),
    (Wolf, 3),
    (Spider, 3),
    (Skeleton, 2),
    (SkeletonArcher, 1),
]
_ENEMY_POOL_LATE = [
    (Goblin, 2),
    (Wolf, 2),
    (Spider, 2),
    (Skeleton, 3),
    (SkeletonArcher, 2),
    (Bandit, 2),
]


# WK128: stagger multi-enemy spawn bursts across consecutive sim ticks so a wave
# does not pay all entity-construction + first-scan cost in one tick (FPS spike).
# KINGDOM_SPAWN_STAGGER=0 restores the legacy single-tick burst; unset/other values
# enable staggering; an integer >= 2 overrides the per-tick creation cap.
_DEFAULT_STAGGER_CAP = 4


# ---------------------------------------------------------------------------
# WK160 item 2 — Agent-03-class soft-cap coordination (trickle spawn timers).
#
# Spawn-timer accumulation scales 0.5x once 60 enemies are alive, linearly down
# to 0x at 80 (the bounded-80 presentation cap). Below 60 the scale is exactly
# 1.0 and the accumulation expression is byte-identical to the legacy path, so
# the WK67/WK65 digest windows (0-1 enemies alive) are untouched. Timers that
# are held accrue NO debt — pressure resumes at normal cadence, never a burst.
# ---------------------------------------------------------------------------

SOFT_CAP_SCALE_START_ALIVE = 60
SOFT_CAP_SCALE_ZERO_ALIVE = 80
SOFT_CAP_SCALE_AT_START = 0.5


def soft_cap_spawn_scale(alive_count: int) -> float:
    """Timer scale for ``alive_count`` living enemies (1.0 / 0.5..0 / 0)."""
    alive = int(alive_count)
    if alive < SOFT_CAP_SCALE_START_ALIVE:
        return 1.0
    if alive >= SOFT_CAP_SCALE_ZERO_ALIVE:
        return 0.0
    span = SOFT_CAP_SCALE_ZERO_ALIVE - SOFT_CAP_SCALE_START_ALIVE
    return SOFT_CAP_SCALE_AT_START * (SOFT_CAP_SCALE_ZERO_ALIVE - alive) / span


# ---------------------------------------------------------------------------
# WK160 item 3 — late-game HP ramp (declared before measurement).
#
# Enemy max HP scales linearly from 1.0x at LATE_RAMP_START_SEC (minute 10,
# where the wk167 opening retune's ownership ends) to the LATE_RAMP_HP_CAP
# (1.6x) at LATE_RAMP_FULL_SEC (minute 30), then holds. Damage is untouched.
# Applied at spawn time (trickle spawner + wave events + their elites), after
# difficulty scaling. Lair trickle is intentionally NOT ramped: ambient
# mid-game pressure already shreds periphery buildings (findings ledger item
# 8), so the late climb comes from waves while ambient stays flat.
# ---------------------------------------------------------------------------

LATE_RAMP_START_SEC = 600.0
LATE_RAMP_FULL_SEC = 1800.0
# The wk160 cap. Since WK169 it is the HARD-tier value and the legacy path for
# callers that pass no DifficultySystem (unit fixtures); live sessions always
# have one and read LATE_RAMP_HP_CAP_BY_DIFFICULTY below.
LATE_RAMP_HP_CAP = 1.6

# ---------------------------------------------------------------------------
# WK169 lever 2 — NORMAL-tier late-arc moderation (findings ledger #9;
# declared before measurement, .cursor/plans/evidence/wk169_triage/).
# The ramp window (minute 10 -> 30, HP only) is unchanged; only the cap is
# difficulty-keyed, strictly ordered EASY < NORMAL < HARD. HARD keeps wk160.
# ---------------------------------------------------------------------------
LATE_RAMP_HP_CAP_BY_DIFFICULTY: dict[str, float] = {
    "easy": 1.2,
    "normal": 1.35,
    "hard": 1.6,
}


def difficulty_key(difficulty) -> str | None:
    """'easy' / 'normal' / 'hard' for a DifficultySystem or DifficultyLevel.

    Reads the LIVE level (``DifficultySystem.current``) so a mid-session
    difficulty change applies to the next spawn. None -> None (legacy path).
    """
    if difficulty is None:
        return None
    level = getattr(difficulty, "current", difficulty)
    return str(getattr(level, "value", level)).lower()


def late_ramp_hp_cap(difficulty=None) -> float:
    """The late-ramp HP cap for ``difficulty`` (legacy LATE_RAMP_HP_CAP if None/unknown)."""
    key = difficulty_key(difficulty)
    if key is None:
        return LATE_RAMP_HP_CAP
    return float(LATE_RAMP_HP_CAP_BY_DIFFICULTY.get(key, LATE_RAMP_HP_CAP))


def late_game_hp_scale(elapsed_sec: float, cap: float | None = None) -> float:
    """HP multiplier for an enemy spawned ``elapsed_sec`` into the session.

    ``cap`` (WK169): the ramp ceiling; None keeps the legacy LATE_RAMP_HP_CAP.
    """
    t = float(elapsed_sec)
    if t <= LATE_RAMP_START_SEC:
        return 1.0
    ceiling = LATE_RAMP_HP_CAP if cap is None else float(cap)
    progress = min(1.0, (t - LATE_RAMP_START_SEC) / (LATE_RAMP_FULL_SEC - LATE_RAMP_START_SEC))
    return 1.0 + (ceiling - 1.0) * progress


def apply_late_game_hp_ramp(enemy, elapsed_sec: float, difficulty=None) -> None:
    """Scale a freshly spawned enemy's max HP by the late-game ramp (HP only).

    ``difficulty`` (WK169): the spawning system's DifficultySystem; selects the
    tier cap. None keeps the wk160 legacy curve (cap LATE_RAMP_HP_CAP).
    """
    scale = late_game_hp_scale(elapsed_sec, late_ramp_hp_cap(difficulty))
    if scale == 1.0:
        return
    enemy.max_hp = max(1, int(round(enemy.max_hp * scale)))
    enemy.hp = enemy.max_hp


def spawn_stagger_cap() -> int:
    """Per-tick enemy creation cap. 0 = staggering disabled (burst mode)."""
    raw = os.environ.get("KINGDOM_SPAWN_STAGGER", "1").strip()
    try:
        val = int(raw)
    except ValueError:
        return _DEFAULT_STAGGER_CAP
    if val == 0:
        return 0
    if val >= 2:
        return val
    return _DEFAULT_STAGGER_CAP


def resolve_enemy_birth_position(world, buildings, point):
    """Preserve legal planned floats; repair invalid births without RNG or IDs."""
    if world is None or buildings is None:
        # Preserve the optional standalone schedule-only contract. Actual engine
        # and protocol callers always supply the live list (including empty).
        return point
    from game.sim.placement import is_legal_point, nearest_legal_tile
    from game.systems.pathfinding import blocked_tiles_for
    blocked = blocked_tiles_for(buildings)
    town = getattr(world, "fortifications", None)
    if town and town.rings:
        # A wave planned before the order may otherwise pop up in town.
        ring = town.rings[-1]
        tile = world.world_to_grid(*point)
        if tile in ring.interior or tile in ring.boundary:
            from game.systems.wall_plan import adjacent
            outside = (p for t in ring.boundary for p in adjacent(t)
                       if p not in ring.interior and p not in ring.boundary
                       and p not in blocked and world.is_walkable(*p))
            closest = min(outside, default=None, key=lambda p: (
                (p[0] - tile[0])**2 + (p[1] - tile[1])**2, p))
            if closest is None:
                return None
            return tuple((v + .5) * TILE_SIZE for v in closest)
    if is_legal_point(world, blocked, point):
        return point
    origin = (int(point[0] // TILE_SIZE), int(point[1] // TILE_SIZE))
    tile = nearest_legal_tile(world, blocked, origin, max_radius=16)
    if tile is None:
        return None
    return (tile[0] * TILE_SIZE + TILE_SIZE / 2, tile[1] * TILE_SIZE + TILE_SIZE / 2)


class EnemySpawner(GameSystem):
    """Manages enemy wave spawning."""

    def __init__(self, world, difficulty: "DifficultySystem | None" = None):
        self.world = world
        self.difficulty = difficulty
        # Deterministic stream for wave spawns.
        self.rng = get_rng("enemy_spawner")
        self.spawn_timer = 0
        # WK61-R10: faster first wave and shorter gaps between trickle waves.
        self.first_wave_interval_ms = SPAWNER_FIRST_WAVE_INTERVAL_MS
        self._spawned_first_wave_archer = False
        self.extra_spawn_delay_ms = SPAWNER_EXTRA_SPAWN_DELAY_MS
        self.spawn_interval = (
            GOBLIN_SPAWN_INTERVAL * SPAWNER_GOBLIN_INTERVAL_MULT + self.extra_spawn_delay_ms
        )
        self.elapsed_ms = 0
        self.initial_no_spawn_ms = SPAWNER_INITIAL_NO_SPAWN_MS
        self.wave_number = 1
        # WK60: raised cap from 4 to 6
        self.enemies_per_wave = 1
        self.total_spawned = 0
        self.enabled = True
        # WK128: queued (enemy_cls, x, y) plans released a few per tick (0 = burst).
        self.stagger_cap = spawn_stagger_cap()
        self._pending_spawns: list[tuple] = []

    def get_spawn_position(self) -> tuple:
        """Get a random spawn position at the edge of the map."""
        rng = getattr(self, "rng", get_rng("enemy_spawner"))
        edge = rng.choice(['top', 'bottom', 'left', 'right'])
        
        if edge == 'top':
            x = rng.randint(1, MAP_WIDTH - 2)
            y = 0
        elif edge == 'bottom':
            x = rng.randint(1, MAP_WIDTH - 2)
            y = MAP_HEIGHT - 1
        elif edge == 'left':
            x = 0
            y = rng.randint(1, MAP_HEIGHT - 2)
        else:  # right
            x = MAP_WIDTH - 1
            y = rng.randint(1, MAP_HEIGHT - 2)
        
        # Convert to world coordinates
        world_x = x * TILE_SIZE + TILE_SIZE // 2
        world_y = y * TILE_SIZE + TILE_SIZE // 2
        
        return world_x, world_y

    def _get_first_wave_spawn_position(self, buildings=None) -> tuple | None:
        """
        Deterministic spawn position near the map center (castle) so Wave 1 is visible quickly.
        """
        cx = MAP_WIDTH // 2
        cy = MAP_HEIGHT // 2
        if buildings is not None:
            from game.sim.placement import is_legal_tile, nearest_legal_tile
            from game.systems.pathfinding import blocked_tiles_for
            blocked = blocked_tiles_for(buildings)

        candidates = [
            (0, -10),
            (0, -8),
            (0, 10),
            (-10, 0),
            (10, 0),
            (0, -14),
            (0, 14),
        ]
        for dx, dy in candidates:
            gx = cx + dx
            gy = cy + dy
            if gx < 1 or gx >= MAP_WIDTH - 1 or gy < 1 or gy >= MAP_HEIGHT - 1:
                continue
            if buildings is not None:
                if not is_legal_tile(self.world, blocked, (gx, gy)):
                    continue
            elif hasattr(self.world, "is_walkable") and not self.world.is_walkable(gx, gy):
                continue
            return (gx * TILE_SIZE + TILE_SIZE // 2, gy * TILE_SIZE + TILE_SIZE // 2)

        if buildings is not None:
            # A blocked center must not entomb the first actor. This bounded,
            # stable search consumes no RNG; no-space is a deferred spawn.
            tile = nearest_legal_tile(self.world, blocked, (cx, cy), max_radius=16)
            if tile is None:
                return None
            return (tile[0] * TILE_SIZE + TILE_SIZE // 2, tile[1] * TILE_SIZE + TILE_SIZE // 2)

        # Preserve standalone legacy callers that supply no geometry context.
        return (cx * TILE_SIZE + TILE_SIZE // 2, cy * TILE_SIZE + TILE_SIZE // 2)
    
    def update(self, ctx: SystemContext, dt: float) -> None:
        """Protocol update hook that appends spawned enemies to the shared context."""
        alive = 0
        for enemy in ctx.enemies:
            if getattr(enemy, "is_alive", False):
                alive += 1
        spawned = self.spawn(dt, buildings=ctx.buildings, alive_enemies=alive)
        if spawned:
            ctx.enemies.extend(spawned)

    def _pick_enemy_class(self):
        """WK60: pick a weighted random enemy class based on elapsed game time."""
        minutes = self.elapsed_ms / 60_000.0
        if minutes < 5:
            pool = _ENEMY_POOL_EARLY
        elif minutes < 12:
            pool = _ENEMY_POOL_MID
        else:
            pool = _ENEMY_POOL_LATE
        bag = []
        for cls, w in pool:
            bag.extend([cls] * w)
        return self.rng.choice(bag)

    def spawn(self, dt: float, *, buildings=None, alive_enemies: int | None = None) -> list:
        """
        Update spawner and return list of newly spawned enemies.

        ``alive_enemies`` (WK160 item 2): current living-enemy count for the
        Agent-03-class soft cap — timer accumulation scales 0.5x at 60 alive
        down to 0x at 80. ``None`` (legacy callers) means no scaling.
        """
        if not self.enabled:
            return []

        # Warmup period: prevent early spawns for a bit.
        self.elapsed_ms += dt * 1000
        if self.elapsed_ms < self.initial_no_spawn_ms:
            return []

        # WK60: apply difficulty multiplier to spawn interval
        interval_mult = 1.0
        if self.difficulty is not None:
            interval_mult = self.difficulty.get_multiplier("spawn_interval")

        # WK160 item 2: soft-cap timer scaling. The scale-1.0 branch keeps the
        # legacy expression byte-identical (digest windows see < 60 alive).
        timer_scale = 1.0 if alive_enemies is None else soft_cap_spawn_scale(alive_enemies)
        if timer_scale != 1.0:
            self.spawn_timer += dt * 1000 * timer_scale
        else:
            self.spawn_timer += dt * 1000

        current_interval = self.first_wave_interval_ms if self.total_spawned == 0 else self.spawn_interval
        effective_interval = current_interval * interval_mult

        if self.spawn_timer >= effective_interval:
            first_position = None
            if not self._spawned_first_wave_archer:
                first_position = self._get_first_wave_spawn_position(buildings=buildings)
                if first_position is None:
                    # Retain the due wave without drawing/constructing or consuming
                    # any first-wave identity, count or pending queue entry.
                    return []
            self.spawn_timer = 0

            # WK60: apply difficulty multiplier to enemies per wave
            epw = self.enemies_per_wave
            if self.difficulty is not None:
                epw = max(1, int(round(epw * self.difficulty.get_multiplier("enemies_per_wave"))))

            # Plan enemies for this wave (positions/types drawn now so RNG order and
            # wave composition are identical to the legacy single-tick burst).
            for _ in range(epw):
                if not self._spawned_first_wave_archer:
                    x, y = first_position
                    enemy_cls = SkeletonArcher
                    self._spawned_first_wave_archer = True
                else:
                    x, y = self.get_spawn_position()
                    # WK60: mixed enemy types instead of Goblins-only
                    enemy_cls = self._pick_enemy_class()

                self._pending_spawns.append((enemy_cls, x, y))
                self.total_spawned += 1

            # Increase difficulty every few waves
            if self.total_spawned % 10 == 0:
                self.wave_number += 1
                # WK60: raised cap from 4 to 6
                self.enemies_per_wave = min(6, 1 + (self.wave_number // 3))
                # The floor must be below the opening interval so escalation speeds up.
                self.spawn_interval = max(8000, self.spawn_interval - 500)

        # WK128: release queued spawns, at most ``stagger_cap`` constructions per tick
        # (cap 0 = burst mode: construct everything queued this tick).
        if not self._pending_spawns:
            return []
        cap = self.stagger_cap
        limit = len(self._pending_spawns) if cap <= 0 else cap
        new_enemies = []
        while self._pending_spawns and len(new_enemies) < limit:
            enemy_cls, x, y = self._pending_spawns[0]
            point = resolve_enemy_birth_position(self.world, buildings, (x, y))
            if point is None:
                break  # Keep this immutable plan and its successors in order.
            enemy = enemy_cls(*point)
            # WK60: apply difficulty multipliers to enemy stats on spawn
            # WK72: scaling consolidated into DifficultySystem.apply_to_enemy
            if self.difficulty is not None:
                self.difficulty.apply_to_enemy(enemy)
            # WK160 item 3: late-game HP ramp (no-op before minute 10).
            # WK169: tier cap from this spawner's DifficultySystem.
            apply_late_game_hp_ramp(enemy, self.elapsed_ms / 1000.0, self.difficulty)
            self._pending_spawns.pop(0)
            new_enemies.append(enemy)

        return new_enemies
    
    def set_enabled(self, enabled: bool):
        """Enable or disable spawning."""
        self.enabled = enabled
        
    def reset(self):
        """Reset the spawner."""
        self.spawn_timer = 0
        self.elapsed_ms = 0
        self.wave_number = 1
        self.enemies_per_wave = 1
        self.total_spawned = 0
        self._spawned_first_wave_archer = False
        self._pending_spawns = []
        self.spawn_interval = (
            GOBLIN_SPAWN_INTERVAL * SPAWNER_GOBLIN_INTERVAL_MULT + SPAWNER_EXTRA_SPAWN_DELAY_MS
        )

