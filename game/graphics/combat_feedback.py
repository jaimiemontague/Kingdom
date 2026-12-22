"""Bounded, render-owned combat feedback. All clocks are simulation milliseconds.

Event delivery is monotonic, read-only and replay-safe. Disappearance is NEVER
death evidence. This module owns no Panda resources and never mutates a DTO.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os

from config import TILE_SIZE
from game.sim.snapshot import collector_dtos
from game.world import Visibility

MAX_PARTICLES = 2048
MAX_PARTICLE_BIRTHS = 96
MAX_GHOSTS = 24
MAX_NUMBERS = 40
MAX_DECALS = 16
MAX_TRACKED_UNITS = 2048
MAX_BUILDING_EMITTERS = 256
HIT_FLASH_MS = 120.0
NUMBER_LIFE_MS = 900.0
ENEMY_CORPSE_MS = 1700.0    # long enough to see a 3D body fall and settle
NUMBER_AGGREGATE_MS = 250
ZOOM_OUT_INTENSITY = 0.6
BOSS_TYPES = frozenset(("goblin_warchief", "bandit_lord", "demon_overlord", "dragon"))


def enabled_env(name: str, default: str = "1") -> bool:
    return os.environ.get(name, default).strip().lower() not in ("0", "false", "off", "no")


def visible_at(world, x: float, y: float, layer: int, active_layer: int) -> bool:
    if layer != active_layer or not math.isfinite(x) or not math.isfinite(y):
        return False
    if world is None:
        return False
    tx, ty = int(x // TILE_SIZE), int(y // TILE_SIZE)
    return (0 <= tx < world.width and 0 <= ty < world.height
            and world.visibility[ty][tx] == Visibility.VISIBLE)


@dataclass(slots=True)
class Ghost:
    entity_id: str
    kind: str
    sprite: str
    x: float
    y: float
    facing: int
    size: int
    layer: int
    born_ms: float
    life_ms: float


@dataclass(slots=True)
class Number:
    entity_id: str
    kind: str
    amount: int
    x: float
    y: float
    layer: int
    born_ms: float
    bucket: int
    crit: bool = False
    anchor_kind: str = "enemy"


@dataclass(slots=True)
class Decal:
    boss_id: str
    ability_id: str
    shape: str
    x: float
    y: float
    dx: float
    dy: float
    radius_px: float
    angle_degrees: float
    layer: int
    born_ms: float
    end_ms: float
    impact: bool = False


@dataclass(slots=True)
class Burst:
    x: float
    y: float
    layer: int
    born_ms: float
    kind: str
    count: int
    seed: int
    spread_px: float = 0.0
    building_id: str = ""


class CombatFeedback:
    """One instance per renderer/session; fixed visual admission budgets.

    Python records are created on births, not Panda Entity/Text/texture objects.
    Transient dictionaries are capped and scratch containers are reused.
    """

    def __init__(self, *, enabled: bool | None = None, numbers: bool | None = None):
        self.enabled = enabled_env("KINGDOM_COMBAT_VFX") if enabled is None else enabled
        self.numbers_enabled = enabled_env("KINGDOM_COMBAT_NUMBERS") if numbers is None else numbers
        self.ghosts: list[Ghost] = []
        self.numbers: list[Number] = []
        self.decals: list[Decal] = []
        self.bursts: list[Burst] = []
        self.flashes: dict[str, float] = {}
        self._hp: dict[str, tuple] = {}
        self._accounted: dict[str, float] = {}
        self._hurt_seq: dict[str, int] = {}
        self._seen: set[str] = set()
        self._building_buckets: dict[str, int] = {}
        self._kill_tiles: list[tuple[float, float]] = []
        self._stale: list[str] = []
        self._last_seq = 0
        self._world = None
        self._session = None
        self.now_ms = 0.0
        self._births = 0
        self._intensity = 1.0
        self.dropped_births = 0
        self.dropped_numbers = 0
        self.dropped_ghosts = 0
        self.dropped_decals = 0
        self.missed_event_sequences = 0

    def clear(self):
        for container in (self.ghosts, self.numbers, self.decals, self.bursts,
                          self.flashes, self._hp, self._accounted, self._hurt_seq,
                          self._building_buckets, self._kill_tiles, self._seen):
            container.clear()
        self._last_seq = 0
        self.now_ms = 0.0

    def flash(self, entity_id: str) -> float:
        return max(0.0, min(1.0, (self.flashes.get(entity_id, 0.0) - self.now_ms) / HIT_FLASH_MS))

    def _burst(self, x, y, layer, born, kind, count, seed, spread=0.0, building_id=""):
        life = 1400.0 if kind == "smoke" else 1000.0 if kind == "dust" else 750.0
        if self.now_ms - born >= life:
            return
        requested = max(1, int(count * self._intensity))
        count = min(requested, MAX_PARTICLE_BIRTHS - self._births)
        self.dropped_births += requested - count
        if count <= 0:
            return
        self._births += count
        self.bursts.append(Burst(x, y, layer, born, kind, count, seed, spread, building_id))

    def _number(self, entity_id, kind, amount, x, y, layer, born, crit=False, anchor_kind="enemy"):
        amount = int(amount)
        if not self.numbers_enabled or amount <= 0 or self.now_ms - born >= NUMBER_LIFE_MS:
            return
        bucket = int(born // NUMBER_AGGREGATE_MS)
        for number in self.numbers:
            if (number.entity_id, number.kind, number.bucket) == (entity_id, kind, bucket):
                number.amount = min(999999, number.amount + amount)
                number.crit |= crit
                return
        if len(self.numbers) >= MAX_NUMBERS:
            self.dropped_numbers += 1
            return
        self.numbers.append(Number(entity_id, kind, min(999999, amount), x, y, layer, born, bucket, crit, anchor_kind))

    def _event(self, event, world, active_layer):
        p = event.payload
        kind = event.type
        born = float(event.time_ms)
        # Terminal records must clear stale geometry even when the boss is hidden.
        boss_id = str(p.get("boss_id", ""))
        if kind in ("boss_defeated", "boss_phase_changed", "boss_ability_resolved"):
            self.decals[:] = [d for d in self.decals if d.boss_id != boss_id]
        if not self.enabled or not bool(getattr(event, "visible_at_emit", False)):
            return
        try:
            x, y = p.get("x"), p.get("y")
            if x is None or y is None:
                origin = p.get("origin_position")
                if not isinstance(origin, (tuple, list)) or len(origin) != 2:
                    return
                x, y = origin
            x, y = float(x), float(y)
            layer = int(p.get("layer", 0))
        except (TypeError, ValueError, OverflowError):
            return
        if not visible_at(world, x, y, layer, active_layer):
            return
        seq = int(event.seq)
        if kind in ("hero_attack", "hero_attack_lair", "enemy_attack_landed"):
            target = str(p.get("target_id", ""))
            damage = max(0, int(p.get("applied_damage", 0)))
            crit = bool(p.get("crit", False))
            if target and damage:
                self._accounted[target] = self._accounted.get(target, 0) + damage
                if self.now_ms - born < HIT_FLASH_MS and (target in self.flashes or len(self.flashes) < MAX_TRACKED_UNITS):
                    self.flashes[target] = max(self.flashes.get(target, 0), born + HIT_FLASH_MS)
                if kind != "enemy_attack_landed" or p.get("target_kind") == "hero":
                    self._number(target, "damage", damage, x, y, layer, born, crit, str(p.get("target_kind", "enemy")))
                if not p.get("is_ranged", False):
                    self._burst(x, y, layer, born, "crit" if crit else "hit", 12 if crit else 6, seq)
        elif kind == "hero_heal":
            target = str(p.get("target_id", ""))
            amount = max(0, int(p.get("applied_heal", 0)))
            if target and amount:
                self._accounted[target] = self._accounted.get(target, 0) - amount
                self._number(target, "heal", amount, x, y, layer, born, anchor_kind="hero")
        elif kind == "enemy_killed":
            # Reward and death are separate: no ghost/puff from this legacy event.
            self._number(str(p.get("enemy_id", "")) or f"reward:{seq}", "gold",
                         p.get("gold", 0), x, y, layer, born)
        elif kind in ("enemy_died", "hero_died"):
            hero = kind == "hero_died"
            eid = str(p.get("hero_id" if hero else "enemy_id", ""))
            life = 2500.0 if hero else ENEMY_CORPSE_MS
            if not eid or p.get("is_inside_building", False) or self.now_ms - born >= life:
                return
            if any(g.entity_id == eid for g in self.ghosts):
                return
            if len(self.ghosts) < MAX_GHOSTS:
                sprite = str(p.get("hero_class" if hero else "enemy_type", "warrior" if hero else "goblin"))
                self.ghosts.append(Ghost(eid, "hero" if hero else "enemy", sprite.lower().split(".")[-1],
                                         x, y, int(p.get("facing", 1)), int(p.get("size", 18)), layer, born, life))
            else:
                self.dropped_ghosts += 1
            if not any((x - ox) ** 2 + (y - oy) ** 2 <= TILE_SIZE ** 2 for ox, oy in self._kill_tiles):
                self._kill_tiles.append((x, y))
                self._burst(x, y, layer, born, "death", 12, seq)
        elif kind == "projectile_impact":
            pkind = str(p.get("projectile_kind", "arrow"))
            self._burst(x, y, layer, born, "heal" if pkind == "heal" else "magic" if pkind == "magic" else "hit", 8, seq)
        elif kind in ("building_destroyed", "castle_destroyed"):
            spread = min(96.0, max(float(p.get("w", 32)), float(p.get("h", 32)))) / 2.0
            self._burst(x, y, layer, born, "dust", 24, seq, spread)
        elif kind in ("boss_ability_telegraphed", "boss_ability_resolved"):
            shape = str(p.get("shape", ""))
            if shape not in ("cone", "circle") or not boss_id:
                return
            impact = kind == "boss_ability_resolved"
            end = born + 350.0 if impact else float(p.get("resolve_at_ms", born))
            if self.now_ms >= end:
                return
            direction = p.get("direction") or (1.0, 0.0)
            dx, dy = float(direction[0]), float(direction[1])
            length = math.hypot(dx, dy)
            if length <= 1e-6:
                dx, dy, length = 1.0, 0.0, 1.0
            self.decals[:] = [d for d in self.decals if d.boss_id != boss_id]
            if len(self.decals) < MAX_DECALS:
                self.decals.append(Decal(boss_id, str(p.get("ability_id", "")), shape, x, y,
                                        dx / length, dy / length, min(640.0, max(0.0, float(p.get("range_tiles", 0))) * TILE_SIZE),
                                        max(1.0, min(180.0, float(p.get("angle_degrees", 60)))),
                                        layer, born, end, impact))
            else:
                self.dropped_decals += 1

    def update(self, snapshot, frame, *, active_layer=0, zoom_ratio=1.0):
        world = snapshot.world
        session = getattr(frame, "presentation_session_id", None)
        now = float(getattr(frame, "render_time_ms", getattr(snapshot, "sim_time_ms", 0)))
        if world is not self._world or session != self._session or now < self.now_ms:
            self.clear()
            self._world, self._session = world, session
        self.now_ms = now
        self.bursts.clear()
        self._accounted.clear()
        self._kill_tiles.clear()
        self._births = 0
        self._intensity = ZOOM_OUT_INTENSITY if zoom_ratio < 0.8 else 1.0
        # Slice assignment keeps the externally held pools stable.
        self.ghosts[:] = [g for g in self.ghosts if now < g.born_ms + g.life_ms]
        self.numbers[:] = [n for n in self.numbers if now < n.born_ms + NUMBER_LIFE_MS]
        self.decals[:] = [d for d in self.decals if now < d.end_ms]
        self._stale.clear()
        self._stale.extend(k for k, expiry in self.flashes.items() if expiry <= now)
        for key in self._stale:
            del self.flashes[key]
        for event in getattr(frame, "presentation_events", ()):
            if event.seq <= self._last_seq:
                continue
            self.missed_event_sequences += max(0, event.seq - self._last_seq - 1)
            self._last_seq = event.seq
            self._event(event, world, active_layer)
        if not self.enabled:
            return
        self._seen.clear()
        for field in ("hero_dtos", "enemy_dtos", "peasant_dtos", "guard_dtos"):
            for dto in getattr(snapshot, field, ()):
                self._observe_unit(dto, world, active_layer)
        for tax in collector_dtos(snapshot):
            self._observe_unit(tax, world, active_layer)
        for table in (self._hp, self._hurt_seq):
            self._stale.clear()
            self._stale.extend(k for k in table if k not in self._seen)
            for key in self._stale:
                del table[key]
        self._seen.clear()
        bucket = int(now // 200)
        for dto in getattr(snapshot, "building_dtos", ()):
            eid = str(dto.entity_id)
            if len(self._seen) >= MAX_BUILDING_EMITTERS:
                break
            if not dto.is_constructed or dto.hp <= 0 or dto.max_hp <= 0 or dto.hp / dto.max_hp >= 0.5:
                continue
            if not visible_at(world, dto.center_x, dto.center_y, 0, active_layer):
                continue
            self._seen.add(eid)
            if self._building_buckets.get(eid) == bucket:
                continue
            self._building_buckets[eid] = bucket
            # No emission backlog after a hitch; one bounded birth per visible bucket.
            self._burst(dto.center_x, dto.center_y, 0, now, "smoke", 2, bucket, min(dto.width, dto.height) * 0.2, eid)
            if dto.hp / dto.max_hp < 0.25:
                self._burst(dto.center_x, dto.center_y, 0, now, "fire", 3, bucket + 123, min(dto.width, dto.height) * 0.2, eid)
        self._stale.clear()
        self._stale.extend(k for k in self._building_buckets if k not in self._seen)
        for key in self._stale:
            del self._building_buckets[key]

    def _observe_unit(self, dto, world, active_layer):
        eid = str(dto.entity_id)
        if not eid or len(self._seen) >= MAX_TRACKED_UNITS:
            return
        self._seen.add(eid)
        layer = int(getattr(dto, "layer", 0))
        visible = bool(dto.is_alive and not dto.is_inside_building and
                       visible_at(world, dto.x, dto.y, layer, active_layer))
        old = self._hp.get(eid)
        hp, max_hp = float(dto.hp), float(dto.max_hp)
        if visible and old is not None and old[2] and old[1] == max_hp:
            residual = int(round(old[0] - hp - self._accounted.get(eid, 0)))
            readable_damage = dto.kind == "hero" or getattr(dto, "enemy_type", "") in BOSS_TYPES
            if residual and (residual < 0 or readable_damage):
                self._number(eid, "damage" if residual > 0 else "heal", abs(residual),
                             dto.x, dto.y, layer, self.now_ms, anchor_kind=dto.kind)
        self._hp[eid] = (hp, max_hp, visible, dto.kind, getattr(dto, "size", 18))
        seq = int(dto.anim_trigger_seq or 0)
        old_seq = self._hurt_seq.get(eid)
        # Sequence-only hurt is an old-producer fallback, never stacked on a hit event.
        if (visible and old_seq is not None and seq != old_seq and dto.anim_trigger == "hurt"
                and eid not in self._accounted and (eid in self.flashes or len(self.flashes) < MAX_TRACKED_UNITS)):
            self.flashes[eid] = self.now_ms + HIT_FLASH_MS
        self._hurt_seq[eid] = seq
