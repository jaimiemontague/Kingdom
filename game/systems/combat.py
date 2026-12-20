"""
Combat system for handling attacks and damage.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from config import TILE_SIZE
from game.events import GameEventType
from game.systems.protocol import GameSystem, SystemContext
from game.types import EnemyType
from game.sim.timebase import now_ms as sim_now_ms
from game.entities.combat_feedback import combat_id


class CombatSystem(GameSystem):
    """Manages combat between heroes and enemies."""

    def __init__(self):
        self.combat_log = []
        self._emitted_events: list[dict] = []

    def _hero_can_attack(self, hero) -> bool:
        """
        WK2 contract: combat must hard-gate attack execution when hero.can_attack is False.
        Fallback for older heroes: do not allow attacks while inside buildings.
        """
        if getattr(hero, "is_captured", False):
            return False
        if hasattr(hero, "can_attack"):
            try:
                return bool(getattr(hero, "can_attack"))
            except Exception:
                return not bool(getattr(hero, "is_inside_building", False))
        return not bool(getattr(hero, "is_inside_building", False))

    @staticmethod
    def _same_layer(attacker, target) -> bool:
        """Legacy entities without layer metadata belong to the surface."""
        return int(getattr(attacker, "layer", 0)) == int(getattr(target, "layer", 0))

    @staticmethod
    def _hit_metadata(hero, target, hp_before: int, target_kind: str) -> dict:
        return {
            "time_ms": int(sim_now_ms()), "attacker_id": combat_id(hero),
            "target_id": combat_id(target), "target_kind": target_kind,
            "attack_seq": int(getattr(hero, "attack_seq", 0)),
            "applied_damage": max(0, hp_before - max(0, int(getattr(target, "hp", hp_before)))),
            "crit": bool(getattr(hero, "_last_attack_crit", False)),
            "is_ranged": bool(getattr(hero, "is_ranged_attacker", False)),
            "layer": int(getattr(target, "layer", 0)),
        }

    @staticmethod
    def _hero_in_combat_state(hero) -> bool:
        """Check if hero is in a state that permits attacking.

        Heroes should only attack when they are actively engaged in combat
        (FIGHTING state) or have an explicit enemy/lair target they are pursuing.
        This prevents attack animations from playing while walking/idle with
        no combat intent.
        """
        from game.entities.hero import HeroState

        state = getattr(hero, "state", None)

        # No state attribute means legacy/test hero — allow attacks (backwards compat).
        if state is None:
            return True

        if state == HeroState.CAPTURED:
            return False

        if state == HeroState.FIGHTING:
            return True

        # Allow attacks if hero has an explicit enemy target (chasing).
        # This covers the brief frames between entering range and AI setting FIGHTING.
        target = getattr(hero, "target", None)
        if target is not None and hasattr(target, "is_alive") and getattr(target, "is_alive", False):
            return True

        # Allow attacks if hero is targeting a lair (explicit lair assault).
        if target is not None and getattr(target, "is_lair", False):
            return True

        return False

    @staticmethod
    def _normalize_enemy_type(enemy_type: object) -> str:
        enum_value = getattr(enemy_type, "value", None)
        if isinstance(enum_value, str):
            return enum_value
        value = str(enemy_type)
        try:
            return EnemyType(value).value
        except ValueError:
            return value

    @staticmethod
    def _emit_event(emit_event: Callable[[dict], None], event_type: GameEventType, payload: dict) -> None:
        payload["type"] = event_type.value
        emit_event(payload)

    @staticmethod
    def _hero_has_lair_in_strike_range(hero) -> bool:
        """True when the hero is explicitly close enough to hit their lair target."""
        lair = getattr(hero, "target", None)
        if not getattr(lair, "is_lair", False):
            return False
        if getattr(lair, "hp", 0) <= 0:
            return False
        if not CombatSystem._same_layer(hero, lair):
            return False
        lair_x = float(getattr(lair, "center_x", getattr(lair, "x", 0.0)))
        lair_y = float(getattr(lair, "center_y", getattr(lair, "y", 0.0)))
        return hero.distance_to(lair_x, lair_y) <= (float(getattr(hero, "attack_range", 0.0)) + TILE_SIZE)

    def update(self, ctx: SystemContext, dt: float) -> None:
        """
        Protocol entrypoint: process combat and emit events through EventBus.
        """
        _ = dt
        self._emitted_events.clear()

        def emit_and_queue(event: dict):
            self._emitted_events.append(event)
            if ctx.event_bus is not None:
                ctx.event_bus.emit(event)

        self._run_combat(ctx.heroes, ctx.enemies, ctx.buildings, emit_and_queue,
                         getattr(getattr(ctx, 'world', None), 'fortifications', None))

    def get_emitted_events(self) -> list[dict]:
        """Events emitted by the most recent update() call."""
        return self._emitted_events

    def process_combat(self, heroes: list, enemies: list, buildings: list) -> list:
        """
        Backward-compatible API used by tooling paths.
        """
        events: list[dict] = []
        self._run_combat(heroes, enemies, buildings, events.append)
        return events

    def _run_combat(self, heroes: list, enemies: list, buildings: list, emit_event: Callable[[dict], None], walls=None) -> None:
        """Shared combat implementation for both update() and process_combat()."""

        # Heroes attacking enemies
        for hero in heroes:
            if not hero.is_alive:
                continue
            if hero.attack_cooldown > 0:
                continue

            # Only allow attacks when hero is in an active combat state.
            # Prevents attack animations from firing while walking/idle with no target.
            if not self._hero_in_combat_state(hero):
                continue

            # P0 hard gate: no damage while hero is inside a building.
            if not self._hero_can_attack(hero):
                # Optional breadcrumb for debug/QA counters (kept internal; non-contract).
                try:
                    hero.attack_blocked_reason = getattr(hero, "attack_blocked_reason", "") or "inside_building"
                    hero._inside_attack_blocks = int(getattr(hero, "_inside_attack_blocks", 0) or 0) + 1
                except Exception:
                    pass
                continue

            if self._hero_has_lair_in_strike_range(hero):
                continue

            # Find closest enemy in range
            closest_enemy = None
            closest_dist = float('inf')

            for enemy in enemies:
                if not enemy.is_alive:
                    continue
                if not self._same_layer(hero, enemy):
                    continue
                dist = hero.distance_to(enemy.x, enemy.y)
                if dist <= hero.attack_range and dist < closest_dist:
                    if walls and walls.barrier(hero, enemy):
                        continue
                    closest_dist = dist
                    closest_enemy = enemy

            if closest_enemy:
                # If the enemy is currently targeting a building, being attacked should make it retarget the attacker.
                # This prevents enemies from mindlessly chewing on buildings while a hero hits them.
                if getattr(closest_enemy, "target", None) is not None and hasattr(closest_enemy.target, "building_type"):
                    closest_enemy.target = hero

                # Register this hero as an attacker for gold distribution
                if hasattr(closest_enemy, 'register_attacker'):
                    closest_enemy.register_attacker(hero)

                # Attack!
                damage = hero.attack
                if hasattr(hero, "compute_attack_damage"):
                    try:
                        damage = hero.compute_attack_damage(closest_enemy)
                    except TypeError:
                        damage = hero.compute_attack_damage()
                hp_before = int(getattr(closest_enemy, "hp", 0))
                killed = closest_enemy.take_damage(damage)
                hit_metadata = self._hit_metadata(hero, closest_enemy, hp_before, "enemy")
                hero.attack_cooldown = hero.attack_cooldown_max

                # Allow hero to trigger visuals/audio (animations, etc.)
                if hasattr(hero, "on_attack_landed"):
                    try:
                        hero.on_attack_landed(closest_enemy, damage, killed)
                    except TypeError:
                        # Backwards-compatible signature
                        hero.on_attack_landed()

                self._emit_event(emit_event, GameEventType.HERO_ATTACK, {
                    **hit_metadata,
                    "attacker": hero.name,
                    "target": self._normalize_enemy_type(getattr(closest_enemy, "enemy_type", "")),
                    "damage": damage,
                    "x": closest_enemy.x,
                    "y": closest_enemy.y,
                })

                # WK5: Emit ranged projectile event for ranged attackers
                if getattr(hero, "is_ranged_attacker", False):
                    spec = None
                    if hasattr(hero, "get_ranged_spec"):
                        try:
                            spec = hero.get_ranged_spec()
                        except Exception:
                            spec = None

                    kind = (spec or {}).get("kind", "arrow")
                    color = (spec or {}).get("color", (200, 200, 200))
                    size = (spec or {}).get("size_px", 2)  # Build B: default 2px for readability

                    self._emit_event(emit_event, GameEventType.RANGED_PROJECTILE, {
                        "time_ms": hit_metadata["time_ms"],
                        "layer": int(getattr(hero, "layer", 0)),
                        "target_id": combat_id(closest_enemy),
                        "attack_seq": hit_metadata["attack_seq"],
                        "from_x": float(hero.x),
                        "from_y": float(hero.y),
                        "to_x": float(closest_enemy.x),
                        "to_y": float(closest_enemy.y),
                        "projectile_kind": kind,
                        "color": color,
                        "size_px": size,
                    })

                if killed:
                    # Distribute gold among all heroes who participated or are nearby
                    gold_recipients = self.get_gold_recipients(
                        closest_enemy, heroes
                    )

                    if gold_recipients:
                        gold_per_hero = closest_enemy.gold_reward // len(gold_recipients)
                        remainder = closest_enemy.gold_reward % len(gold_recipients)

                        for i, recipient in enumerate(gold_recipients):
                            # First recipient gets any remainder
                            gold_share = gold_per_hero + (1 if i == 0 and remainder > 0 else 0)
                            recipient.add_gold(gold_share)

                        self._emit_event(emit_event, GameEventType.ENEMY_KILLED, {
                            "time_ms": hit_metadata["time_ms"],
                            "layer": int(getattr(closest_enemy, "layer", 0)),
                            "hero": hero.name,
                            "hero_id": str(getattr(hero, "hero_id", "") or ""),
                            "enemy": self._normalize_enemy_type(getattr(closest_enemy, "enemy_type", "")),
                            "enemy_type": self._normalize_enemy_type(getattr(closest_enemy, "enemy_type", "")),
                            "enemy_id": str(getattr(closest_enemy, "entity_id", "") or ""),
                            "enemy_name": str(getattr(closest_enemy, "name", "") or self._normalize_enemy_type(getattr(closest_enemy, "enemy_type", ""))),
                            "gold": closest_enemy.gold_reward,
                            "xp": closest_enemy.xp_reward,
                            "gold_split": len(gold_recipients),
                            "x": closest_enemy.x,
                            "y": closest_enemy.y,
                        })

                    # XP goes to the killer only
                    hero.add_xp(closest_enemy.xp_reward)

        # Heroes attacking lairs (only if explicitly targeting one)
        for hero in heroes:
            if not getattr(hero, "is_alive", False):
                continue
            if getattr(hero, "attack_cooldown", 0) > 0:
                continue
            if not self._hero_in_combat_state(hero):
                continue
            if not self._hero_can_attack(hero):
                try:
                    hero.attack_blocked_reason = getattr(hero, "attack_blocked_reason", "") or "inside_building"
                    hero._inside_attack_blocks = int(getattr(hero, "_inside_attack_blocks", 0) or 0) + 1
                except Exception:
                    pass
                continue

            lair = getattr(hero, "target", None)
            if not getattr(lair, "is_lair", False):
                continue
            if getattr(lair, "hp", 0) <= 0:
                continue
            if not self._same_layer(hero, lair):
                continue

            # Use center distance with a small slack for footprint.
            dist = hero.distance_to(lair.center_x, lair.center_y)
            if dist > (hero.attack_range + TILE_SIZE) or (walls and walls.barrier(hero, lair)):
                continue

            damage = hero.attack
            if hasattr(hero, "compute_attack_damage"):
                try:
                    damage = hero.compute_attack_damage(lair)
                except TypeError:
                    damage = hero.compute_attack_damage()

            # Record attacker if supported.
            killed = False
            hp_before = int(getattr(lair, "hp", 0))
            if hasattr(lair, "take_damage"):
                try:
                    killed = lair.take_damage(damage, attacker=hero)
                except TypeError:
                    killed = lair.take_damage(damage)

            hero.attack_cooldown = hero.attack_cooldown_max

            # WK6 Mid-Sprint: Add position for visibility-gated audio
            lair_x = float(getattr(lair, "center_x", getattr(lair, "x", 0.0)))
            lair_y = float(getattr(lair, "center_y", getattr(lair, "y", 0.0)))

            self._emit_event(emit_event, GameEventType.HERO_ATTACK_LAIR, {
                **self._hit_metadata(hero, lair, hp_before, "building"),
                "attacker": hero.name,
                "target": getattr(lair, "building_type", "lair"),
                "damage": damage,
                "x": lair_x,  # WK6 Mid-Sprint: Position for visibility gating
                "y": lair_y,  # WK6 Mid-Sprint: Position for visibility gating
            })

            # WK5: Emit ranged projectile event for ranged attackers attacking lairs
            if getattr(hero, "is_ranged_attacker", False):
                spec = None
                if hasattr(hero, "get_ranged_spec"):
                    try:
                        spec = hero.get_ranged_spec()
                    except Exception:
                        spec = None

                kind = (spec or {}).get("kind", "arrow")
                color = (spec or {}).get("color", (200, 200, 200))
                size = (spec or {}).get("size_px", 1)

                self._emit_event(emit_event, GameEventType.RANGED_PROJECTILE, {
                    "time_ms": int(sim_now_ms()),
                    "layer": int(getattr(hero, "layer", 0)),
                    "target_id": combat_id(lair),
                    "attack_seq": int(getattr(hero, "attack_seq", 0)),
                    "from_x": float(hero.x),
                    "from_y": float(hero.y),
                    "to_x": float(lair.center_x),
                    "to_y": float(lair.center_y),
                    "projectile_kind": kind,
                    "color": color,
                    "size_px": size,
                })

            if killed and not getattr(lair, "_cleared_emitted", False):
                setattr(lair, "_cleared_emitted", True)
                summary = {}
                if hasattr(lair, "on_cleared"):
                    summary = lair.on_cleared(hero)

                # WK6 Mid-Sprint: Add position for visibility-gated audio
                lair_x = float(getattr(lair, "center_x", getattr(lair, "x", 0.0)))
                lair_y = float(getattr(lair, "center_y", getattr(lair, "y", 0.0)))

                self._emit_event(emit_event, GameEventType.LAIR_CLEARED, {
                    "time_ms": int(sim_now_ms()),
                    "layer": int(getattr(lair, "layer", 0)),
                    "hero": hero.name,
                    "lair_type": getattr(lair, "building_type", "lair"),
                    "gold": summary.get("gold", 0),
                    "threat_level": summary.get("threat_level", 1),
                    "lair_obj": lair,
                    "x": lair_x,  # WK6 Mid-Sprint: Position for visibility gating
                    "y": lair_y,  # WK6 Mid-Sprint: Position for visibility gating
                })

        # Enemies attacking (handled in enemy update, but we track deaths here)
        for enemy in enemies:
            if not enemy.is_alive:
                continue

            # Enemy attacks are processed in enemy.update()
            # Here we just check for hero deaths
            pass

        # Check for building destruction
        for building in buildings:
            if (
                building.hp <= 0 and building.building_type == "castle"
                and not getattr(building, "_castle_destroyed_emitted", False)
            ):
                building._castle_destroyed_emitted = True
                self._emit_event(emit_event, GameEventType.CASTLE_DESTROYED, {
                    "time_ms": int(sim_now_ms()),
                    "layer": int(getattr(building, "layer", 0)),
                    "building_id": combat_id(building),
                    "building_type": "castle",
                    "w": int(getattr(building, "size", (1, 1))[0] * TILE_SIZE),
                    "h": int(getattr(building, "size", (1, 1))[1] * TILE_SIZE),
                    "x": float(getattr(building, "center_x", getattr(building, "x", 0.0))),
                    "y": float(getattr(building, "center_y", getattr(building, "y", 0.0))),
                })

    def get_enemies_in_range(self, x: float, y: float, range_dist: float, enemies: list) -> list:
        """Get all enemies within range of a position."""
        in_range = []
        for enemy in enemies:
            if enemy.is_alive:
                dist = math.sqrt((x - enemy.x) ** 2 + (y - enemy.y) ** 2)
                if dist <= range_dist:
                    in_range.append((enemy, dist))
        return sorted(in_range, key=lambda e: e[1])

    def get_nearest_enemy(self, x: float, y: float, enemies: list):
        """Get the nearest living enemy to a position."""
        nearest = None
        nearest_dist = float('inf')

        for enemy in enemies:
            if enemy.is_alive:
                dist = math.sqrt((x - enemy.x) ** 2 + (y - enemy.y) ** 2)
                if dist < nearest_dist:
                    nearest_dist = dist
                    nearest = enemy

        return nearest, nearest_dist if nearest else None

    def get_gold_recipients(self, enemy, heroes: list) -> list:
        """
        Get list of heroes who should receive gold from a kill.
        Includes heroes who attacked the enemy OR are within the same tile.
        """
        recipients = []
        attacker_names = getattr(enemy, 'attackers', set())

        for hero in heroes:
            if not hero.is_alive:
                continue

            # Check if hero attacked this enemy
            if hero.name in attacker_names:
                recipients.append(hero)
                continue

            # Check if hero is within the same tile (TILE_SIZE distance)
            dist = math.sqrt((hero.x - enemy.x) ** 2 + (hero.y - enemy.y) ** 2)
            if dist <= TILE_SIZE:
                recipients.append(hero)

        return recipients
