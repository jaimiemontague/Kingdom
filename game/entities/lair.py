"""
Monster lairs: hostile world-structures that periodically spawn enemies and can be cleared.
"""

from __future__ import annotations

from typing import Optional

from config import (
    TILE_SIZE,
    LAIR_STASH_GROWTH_PER_SPAWN,
    LAIR_RAID_ROSTERS,
)
from game.entities.building import Building
from game.entities.enemy import Goblin, Wolf, Skeleton, SkeletonArcher, Spider, Bandit, Zombie
from game.sim.determinism import get_rng


# WK170a: enemy_type name -> constructor for the config-declared war-party
# rosters (LAIR_RAID_ROSTERS). Unknown names are skipped, never guessed.
RAID_ENEMY_CLASSES: dict[str, type] = {
    "goblin": Goblin,
    "wolf": Wolf,
    "skeleton": Skeleton,
    "skeleton_archer": SkeletonArcher,
    "spider": Spider,
    "bandit": Bandit,
}


def _occupied_tiles(buildings: list) -> set[tuple[int, int]]:
    blocked: set[tuple[int, int]] = set()
    for b in buildings or []:
        if getattr(b, "hp", 1) <= 0:
            continue
        gx = getattr(b, "grid_x", None)
        gy = getattr(b, "grid_y", None)
        size = getattr(b, "size", None)
        if gx is None or gy is None or not size:
            continue
        for dx in range(size[0]):
            for dy in range(size[1]):
                blocked.add((gx + dx, gy + dy))
    return blocked


def _adjacent_spawn_tile(world, buildings: list, lair: "MonsterLair") -> Optional[tuple[int, int]]:
    """Pick a walkable, unoccupied tile adjacent to the lair footprint."""
    gx = lair.grid_x
    gy = lair.grid_y
    w, h = lair.size
    blocked = _occupied_tiles(buildings)

    candidates: list[tuple[int, int]] = []
    # Ring around footprint
    for x in range(gx - 1, gx + w + 1):
        candidates.append((x, gy - 1))
        candidates.append((x, gy + h))
    for y in range(gy, gy + h):
        candidates.append((gx - 1, y))
        candidates.append((gx + w, y))

    rng = getattr(lair, "rng", None) or get_rng("lair_spawn_tiles")
    rng.shuffle(candidates)
    for cx, cy in candidates:
        if (cx, cy) in blocked:
            continue
        if not world.is_walkable(cx, cy):
            continue
        return (cx, cy)
    return None


def raid_departure_tile(world, buildings: list, lair: "MonsterLair",
                        toward: tuple[float, float]) -> Optional[tuple[int, int]]:
    """WK170a: the walkable, unoccupied tile in the lair's adjacent ring nearest ``toward``.

    War parties leave on the side of the lair facing their objective. Pure
    geometry — consumes NO RNG (the lair's own stream stays reserved for its
    ambient packs, so the ambient spawn sequence is identical with or without
    raids). Ties keep ring order (deterministic).
    """
    gx = lair.grid_x
    gy = lair.grid_y
    w, h = lair.size
    blocked = _occupied_tiles(buildings)
    candidates: list[tuple[int, int]] = []
    for x in range(gx - 1, gx + w + 1):
        candidates.append((x, gy - 1))
        candidates.append((x, gy + h))
    for y in range(gy, gy + h):
        candidates.append((gx - 1, y))
        candidates.append((gx + w, y))
    tx = float(toward[0])
    ty = float(toward[1])
    best = None
    best_d = None
    for cx, cy in candidates:
        if (cx, cy) in blocked:
            continue
        if not world.is_walkable(cx, cy):
            continue
        wx = cx * TILE_SIZE + TILE_SIZE / 2
        wy = cy * TILE_SIZE + TILE_SIZE / 2
        d = (wx - tx) * (wx - tx) + (wy - ty) * (wy - ty)
        if best_d is None or d < best_d:
            best_d = d
            best = (cx, cy)
    return best


class MonsterLair(Building):
    """
    Hostile structure that spawns enemies over time and stores a gold stash.

    Notes:
    - We intentionally make lairs non-targetable for enemies (so monsters don't attack lairs).
    - Heroes can damage lairs via CombatSystem additions.
    """

    is_lair = True

    def __init__(
        self,
        grid_x: int,
        grid_y: int,
        building_type: str,
        *,
        spawn_interval_sec: float,
        stash_gold: int,
        threat_level: int = 1,
    ):
        super().__init__(grid_x, grid_y, building_type)
        # Deterministic per-lair RNG stream (avoid cross-system call-order coupling).
        self.rng = get_rng(f"lair:{building_type}:{int(grid_x)}:{int(grid_y)}")
        self.spawn_interval_sec = float(spawn_interval_sec)
        self.spawn_timer = 0.0
        self.threat_level = int(threat_level)
        self.stash_gold = int(stash_gold)
        self._cleared_emitted = False
        self.last_attacker = None

        # Lairs are always "constructed" and block movement.
        self.is_constructed = True
        self.construction_started = True

        # Override default building HP.
        self.max_hp = 250 + (self.threat_level * 75)
        self.hp = self.max_hp

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    @property
    def is_targetable(self) -> bool:
        # Prevent enemies from selecting lairs as targets.
        return False

    def add_stash(self, amount: int):
        self.stash_gold = max(0, int(self.stash_gold) + int(amount))

    def update(self, dt: float, world, buildings: list) -> list:
        """Tick spawn timers; return list of newly spawned enemies."""
        if self.hp <= 0:
            return []

        self.spawn_timer += float(dt)
        if self.spawn_timer < self.spawn_interval_sec:
            return []

        self.spawn_timer = 0.0

        spawn_tile = _adjacent_spawn_tile(world, buildings, self)
        if spawn_tile is None:
            return []

        sx = spawn_tile[0] * TILE_SIZE + TILE_SIZE / 2
        sy = spawn_tile[1] * TILE_SIZE + TILE_SIZE / 2

        enemies = self.spawn_enemies(sx, sy)
        if enemies:
            self.add_stash(LAIR_STASH_GROWTH_PER_SPAWN * len(enemies))
        return enemies

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        """Override in subclasses."""
        return []

    def raid_roster(self) -> tuple[type, ...]:
        """WK170a: this lair type's NORMAL war-party roster (enemy constructors).

        Declared in config.LAIR_RAID_ROSTERS by building_type; LairSystem scales
        the party by difficulty and cycles the roster. Empty -> never raids.
        """
        bt = self.building_type
        names = LAIR_RAID_ROSTERS.get(str(getattr(bt, "value", bt)), ())
        return tuple(RAID_ENEMY_CLASSES[n] for n in names if n in RAID_ENEMY_CLASSES)

    def take_damage(self, amount: int, attacker=None) -> bool:
        """
        Take damage. Optionally record an attacker so clearing rewards can be attributed.
        Returns True if destroyed.
        """
        if attacker is not None:
            self.last_attacker = attacker
        return super().take_damage(amount)

    def on_cleared(self, hero) -> dict:
        """Award stash to the hero who cleared it. Returns a summary dict."""
        payout = int(self.stash_gold)
        self.stash_gold = 0
        if hero is not None and payout > 0:
            # Use add_gold so taxes apply consistently with combat rewards.
            if hasattr(hero, "add_gold"):
                hero.add_gold(payout)
            else:
                hero.gold = getattr(hero, "gold", 0) + payout
        return {"gold": payout, "threat_level": self.threat_level, "lair_type": self.building_type}


class GoblinCamp(MonsterLair):
    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(
            grid_x,
            grid_y,
            "goblin_camp",
            spawn_interval_sec=6.0,  # WK60: faster from 8.5s
            stash_gold=113,  # wk15: +50% for pacing (was 75)
            threat_level=1,
        )
        self.size = (2, 2)
        self.color = (120, 80, 40)

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        # WK60: larger packs — 50% x2, 30% x3, 20% x1
        r = self.rng.random()
        if r < 0.50:
            n = 2
        elif r < 0.80:
            n = 3
        else:
            n = 1
        return [Goblin(world_x, world_y) for _ in range(n)]


class WolfDen(MonsterLair):
    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(
            grid_x,
            grid_y,
            "wolf_den",
            spawn_interval_sec=5.5,  # WK60: faster from 7.5s
            stash_gold=90,   # wk15: +50% for pacing (was 60)
            threat_level=1,
        )
        self.size = (2, 2)
        self.color = (90, 90, 90)

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        # WK60: larger packs — 60% x2, 40% x3
        n = 2 if self.rng.random() < 0.6 else 3
        return [Wolf(world_x, world_y) for _ in range(n)]


class SkeletonCrypt(MonsterLair):
    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(
            grid_x,
            grid_y,
            "skeleton_crypt",
            spawn_interval_sec=8.0,  # WK60: faster from 10.5s
            stash_gold=180,  # wk15: +50% for pacing (was 120)
            threat_level=2,
        )
        self.size = (3, 3)
        self.color = (70, 60, 90)

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        # WK60: larger mixed packs — 60% x2 skel, 20% x2 archer, 20% x1 each
        r = self.rng.random()
        if r < 0.60:
            return [Skeleton(world_x, world_y) for _ in range(2)]
        elif r < 0.80:
            return [SkeletonArcher(world_x, world_y) for _ in range(2)]
        else:
            return [Skeleton(world_x, world_y), SkeletonArcher(world_x, world_y)]


class SpiderNest(MonsterLair):
    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(
            grid_x,
            grid_y,
            "spider_nest",
            spawn_interval_sec=5.0,  # WK60: faster from 7.0s
            stash_gold=98,   # wk15: +50% for pacing (was 65)
            threat_level=1,
        )
        self.size = (2, 2)
        self.color = (20, 20, 20)

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        # WK60: larger swarms — 50% x3, 30% x4, 20% x2
        r = self.rng.random()
        if r < 0.50:
            n = 3
        elif r < 0.80:
            n = 4
        else:
            n = 2
        return [Spider(world_x, world_y) for _ in range(n)]


class BanditCamp(MonsterLair):
    def __init__(self, grid_x: int, grid_y: int):
        super().__init__(
            grid_x,
            grid_y,
            "bandit_camp",
            spawn_interval_sec=7.5,  # WK60: faster from 10.0s
            stash_gold=180,  # wk15: +50% for pacing (was 120)
            threat_level=2,
        )
        self.size = (3, 3)
        self.color = (110, 70, 40)

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        # WK60: larger packs — 60% x2, 30% x1, 10% x3
        r = self.rng.random()
        if r < 0.60:
            n = 2
        elif r < 0.90:
            n = 1
        else:
            n = 3
        return [Bandit(world_x, world_y) for _ in range(n)]


class Graveyard(MonsterLair):
    """wk178: risen near the town every GRAVEYARD_DEATHS_PER_GRAVEYARD hero deaths.

    A lair in every other respect (heroes raze it, bounties target it, it keeps
    a stash), but it never sends war parties (no raid roster) and raises ONE
    skeleton or zombie per GRAVEYARD_SPAWN_INTERVAL_SEC, holding while
    GRAVEYARD_MAX_ALIVE of its own undead still walk.
    """

    def __init__(self, grid_x: int, grid_y: int):
        from config import GRAVEYARD_SPAWN_INTERVAL_SEC, GRAVEYARD_STASH_GOLD

        super().__init__(
            grid_x,
            grid_y,
            "graveyard",
            spawn_interval_sec=float(GRAVEYARD_SPAWN_INTERVAL_SEC),
            stash_gold=int(GRAVEYARD_STASH_GOLD),
            threat_level=2,
        )
        self.size = (3, 3)
        self.color = (80, 85, 95)
        self._risen: list = []

    def raid_roster(self) -> tuple[type, ...]:
        return ()  # graveyards never muster war parties

    def update(self, dt: float, world, buildings: list) -> list:
        from config import GRAVEYARD_MAX_ALIVE

        self._risen = [e for e in self._risen if getattr(e, "is_alive", False)]
        if len(self._risen) >= int(GRAVEYARD_MAX_ALIVE):
            return []  # hold: no timer debt while its undead still walk
        spawned = super().update(dt, world, buildings)
        self._risen.extend(spawned)
        return spawned

    def spawn_enemies(self, world_x: float, world_y: float) -> list:
        cls = Zombie if self.rng.random() < 0.5 else Skeleton
        return [cls(world_x, world_y)]
