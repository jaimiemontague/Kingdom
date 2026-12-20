"""
Enemy entities.
"""
import math
from collections import deque
from dataclasses import dataclass
from enum import Enum, auto

# Monotonic entity ID allocation (deterministic: follows spawn order).
_next_enemy_id = 0


def _allocate_enemy_id() -> str:
    global _next_enemy_id
    _next_enemy_id += 1
    return f"e{_next_enemy_id:08d}"


from config import (
    TILE_SIZE, GOBLIN_HP, GOBLIN_ATTACK, GOBLIN_SPEED,
    WOLF_HP, WOLF_ATTACK, WOLF_SPEED, SPIDER_HP,
    ZOMBIE_HP, ZOMBIE_ATTACK, ZOMBIE_SPEED,
    BANDIT_HP, BANDIT_LORD_HP, DEMON_OVERLORD_HP, DRAGON_HP,
    SKELETON_HP, SKELETON_ATTACK, SKELETON_SPEED,
    SKELETON_ARCHER_HP, SKELETON_ARCHER_ATTACK, SKELETON_ARCHER_SPEED,
    SKELETON_ARCHER_ATTACK_RANGE_TILES, SKELETON_ARCHER_MIN_RANGE_TILES,
    SKELETON_ARCHER_ATTACK_COOLDOWN_MS,
    ENEMY_BUILDING_PRIORITY_RANGE_TILES,
    MONSTER_DAMAGE_SCALE_NUMERATOR, MONSTER_DAMAGE_SCALE_DENOMINATOR,
    COLOR_RED
)
from game.sim.timebase import now_ms
from game.entities.combat_feedback import combat_id, combat_position, landed_payload, target_kind


# WK172 building reach (Sovereign, live playtest 2026-12-10: "enemies damage
# buildings from too far away — they should get closer"). A hit on a building
# is gated on the distance from the attacker to the building's FOOTPRINT RECT
# (0 inside), never its center and never the cached approach tile: the old
# 1.2-tile radius around the adjacent approach tile let melee swing from ~1.8
# tiles off the wall, and the archer's 6-tile center radius reached ~5.4 tiles
# off it. Melee must stand in the adjacent tile ring nearly touching the wall
# (every adjacent-tile center qualifies: 16 px on a side, 22.6 px at a corner);
# ranged keeps a bounded bow-shot. Enter/exit hysteresis: a unit already in
# reach of THIS target stays in reach until it drifts past the exit radius, so
# crowd-separation nudges never flip it between swinging and re-closing.
ENEMY_MELEE_BUILDING_REACH_PX = TILE_SIZE * 0.8         # 25.6 px from the footprint edge
ENEMY_MELEE_BUILDING_REACH_EXIT_PX = TILE_SIZE * 1.25   # 40 px (impact + stay-in-reach)
ENEMY_RANGED_BUILDING_REACH_PX = TILE_SIZE * 4.0        # 128 px, capped by attack_range
ENEMY_RANGED_BUILDING_REACH_SLACK_PX = TILE_SIZE * 0.5  # exit = enter + 16 px


def footprint_rect_of(target) -> tuple[float, float, float, float] | None:
    """World-space ``(x0, y0, x1, y1)`` of a building footprint target, else None."""
    size = getattr(target, "size", None)
    gx = getattr(target, "grid_x", None)
    gy = getattr(target, "grid_y", None)
    if gx is None or gy is None or not isinstance(size, (tuple, list)) or len(size) != 2:
        return None
    x0 = float(gx) * TILE_SIZE
    y0 = float(gy) * TILE_SIZE
    return x0, y0, x0 + float(size[0]) * TILE_SIZE, y0 + float(size[1]) * TILE_SIZE


def footprint_edge_distance(x: float, y: float, target) -> float | None:
    """Distance from (x, y) to a footprint target's rect (0 inside); None otherwise."""
    rect = footprint_rect_of(target)
    if rect is None:
        return None
    x0, y0, x1, y1 = rect
    dx = max(x0 - x, 0.0, x - x1)
    dy = max(y0 - y, 0.0, y - y1)
    return math.sqrt(dx * dx + dy * dy)


def scale_monster_damage(amount: int) -> int:
    """Scale one final outgoing monster hit by the configured rational.

    Integer half-up rounding is expressed with integer arithmetic, so the result
    is deterministic and the scale can be applied after difficulty, aura, and
    elite modifiers without touching their composition.
    """
    damage = int(amount)
    if damage <= 0:
        return 0
    numerator = damage * int(MONSTER_DAMAGE_SCALE_NUMERATOR)
    denominator = int(MONSTER_DAMAGE_SCALE_DENOMINATOR)
    return max(1, (numerator + denominator // 2) // denominator)


@dataclass(frozen=True)
class EnemyStats:
    """Per-type stat block applied by ``Enemy.__init__`` (WK73 Round B-2b).

    Captures EVERY attribute the former stat-block subclasses (Goblin, Wolf,
    Skeleton, Spider, Bandit, BanditLord, DemonOverlord) set beyond the base
    ``Enemy.__init__`` defaults. Values are byte-identical to the pre-WK73
    subclasses; the WK67 AI-decision digest guards against any drift.

    ``name``/``is_boss``/``has_attackers`` are gated in ``__init__`` so that types
    which did NOT set them (e.g. wolf/skeleton) keep their exact attribute surface
    — ``self.name`` and ``self.is_boss`` are only created for boss types, and
    ``self.attackers`` only for types that had it.
    """
    hp: int
    attack_power: int
    speed: float
    xp_reward: int
    gold_reward: int
    color: tuple
    size: int
    has_attackers: bool = False
    is_boss: bool = False
    name: str | None = None


# Exact current per-type stat values (read verbatim from the former subclasses).
# Config-derived values (GOBLIN_HP etc.) are referenced here so the table stays
# config-driven exactly as the subclasses were. Goblin keeps GOBLIN_ATTACK * 2.
ENEMY_STATS: dict[str, "EnemyStats"] = {
    "goblin": EnemyStats(
        hp=GOBLIN_HP,
        attack_power=GOBLIN_ATTACK * 2,  # 2x damage (scaled back from 4x)
        speed=GOBLIN_SPEED,
        xp_reward=25,
        gold_reward=15,  # wk15: +50% for pacing (was 10)
        color=(139, 69, 19),  # Brown-ish green
        size=18,
        has_attackers=True,
    ),
    "wolf": EnemyStats(
        hp=WOLF_HP,
        attack_power=WOLF_ATTACK,
        speed=WOLF_SPEED,
        xp_reward=20,
        gold_reward=9,  # wk15: +50% for pacing (was 6)
        color=(160, 160, 160),
        size=18,
    ),
    "skeleton": EnemyStats(
        hp=SKELETON_HP,
        attack_power=SKELETON_ATTACK,
        speed=SKELETON_SPEED,
        xp_reward=35,
        gold_reward=21,  # wk15: +50% for pacing (was 14)
        color=(220, 220, 240),
        size=18,
    ),
    "spider": EnemyStats(
        # wk175 (Jaimie 2026-12-19: "some like spiders need like 5x the hp",
        # "watching low level rangers one-shot them is not satisfying"): 18 -> 90.
        hp=SPIDER_HP,
        attack_power=4,
        speed=156.0,  # px/sec (baked: old 2.6 * 60)
        xp_reward=18,
        gold_reward=8,  # wk15: +50% for pacing (was 5)
        color=(30, 30, 30),
        size=18,
        has_attackers=True,
    ),
    "bandit": EnemyStats(
        hp=BANDIT_HP,  # wk175: 42 -> 210
        attack_power=9,
        speed=102.0,  # px/sec (baked: old 1.7 * 60)
        xp_reward=32,
        gold_reward=18,  # wk15: +50% for pacing (was 12)
        color=(120, 80, 50),
        size=18,
        has_attackers=True,
    ),
    "zombie": EnemyStats(
        # wk178: graveyard undead (Jaimie: graveyards "pump out a skeleton or a zombie").
        hp=ZOMBIE_HP,
        attack_power=ZOMBIE_ATTACK,
        speed=ZOMBIE_SPEED,
        xp_reward=30,
        gold_reward=12,
        color=(110, 140, 100),
        size=18,
        has_attackers=True,
    ),
    "goblin_warchief": EnemyStats(
        # WK137: initial-wave boss — same chassis as goblin, 2x HP / 1.5x attack per spec.
        # Goblin's effective attack is GOBLIN_ATTACK * 2 == 10, so 1.5x => GOBLIN_ATTACK * 3 == 15.
        hp=GOBLIN_HP * 2,            # 400 (wk175: goblin 5x)
        attack_power=GOBLIN_ATTACK * 3,  # 15
        speed=GOBLIN_SPEED,          # 90.0
        xp_reward=50,
        gold_reward=40,
        color=(96, 48, 12),          # darker goblin brown — reads "elite" in 2D/procedural frames
        size=24,                     # 18 * 1.33 — renderer scales billboards by size/18 (WK137 T2)
        has_attackers=True,
        is_boss=True,
        name="The Goblin Warchief",
    ),
    "bandit_lord": EnemyStats(
        hp=BANDIT_LORD_HP,  # wk175: 300 -> 1500
        attack_power=20,
        speed=90.0,  # px/sec (baked: old 1.5 * 60)
        xp_reward=150,
        gold_reward=200,
        color=(180, 100, 30),
        size=28,
        has_attackers=True,
        is_boss=True,
        name="The Bandit Lord",
    ),
    "demon_overlord": EnemyStats(
        hp=DEMON_OVERLORD_HP,  # wk175: 500 -> 2500
        attack_power=30,
        speed=72.0,  # px/sec (baked: old 1.2 * 60)
        xp_reward=300,
        gold_reward=500,
        color=(200, 30, 30),
        size=32,
        has_attackers=True,
        is_boss=True,
        name="The Demon Overlord",
    ),
    "dragon": EnemyStats(
        # WK132: Dragon Cave boss — ~1.3x DemonOverlord (hp/atk/xp/gold).
        # Speed kept at the Overlord's 72 px/s: a faster AND stronger boss
        # would be un-kiteable for the level range that first finds the cave.
        hp=DRAGON_HP,  # wk175: 650 -> 3250
        attack_power=39,
        speed=72.0,
        xp_reward=390,
        gold_reward=650,
        color=(220, 60, 20),
        size=36,
        has_attackers=True,
        is_boss=True,
        name="The Dragon",
    ),
}


class EnemyState(Enum):
    IDLE = auto()
    MOVING = auto()
    ATTACKING = auto()
    DEAD = auto()


class Enemy:
    """Base enemy class."""
    
    def __init__(self, x: float, y: float, enemy_type: str = "goblin"):
        self.entity_id: str = _allocate_enemy_id()
        self.x = x
        self.y = y
        self.enemy_type = enemy_type
        
        # Stats (set by subclass)
        self.hp = 30
        self.max_hp = 30
        self.attack_power = 5
        self.speed = 90.0  # px/sec (baked: old 1.5 * 60)
        self.xp_reward = 25
        self.gold_reward = 15  # wk15: +50% for pacing (was 10)
        
        # AI State
        self.state = EnemyState.IDLE
        self.target = None

        # Navigation helpers: cache an "approach point" for building targets.
        # Without caching, the chosen adjacent tile can fluctuate every frame as the enemy moves,
        # which forces frequent A* replans and causes severe slowdown once enemies spawn.
        self._approach_target = None
        self._approach_pos = None  # (x, y) world-space
        self._approach_context = None
        self._next_replan_ms = 0  # backoff timer for pathfinding (prevents A* spam on no-path)
        # Commitment window: stick to current path for N ms to avoid jitter when chasing moving targets.
        self._path_commit_until_ms = 0
        self._path_commit_duration_ms = 500
        # Target/world/layer/relocation/clock token for a required obstacle detour.
        self._obstacle_route = None
        self._target_rosters = None  # Bound by update; standalone attack helpers have no roster context.
        
        # WK5: Ranged projectile event storage (for engine collection)
        self._last_ranged_event = None
        self.on_hero_killed = None
        self._hero_killed_hooks: list = []
        
        # Combat
        self.attack_cooldown = 0
        self.attack_seq = 0
        self.attack_windup_seq = 0
        self.attack_windup_started_ms = 0
        self.attack_windup_resolve_ms = 0
        self.attack_windup_target_x = None
        self.attack_windup_target_y = None
        self._windup_target = None
        self._windup_range_point = None
        # WK172: building this enemy is currently in reach of (enter/exit hysteresis).
        self._building_reach_target = None
        self._resolving_attack_windup = False
        self._combat_events = deque(maxlen=8)
        self.attack_cooldown_max = 1500  # ms between attacks
        self.attack_range = TILE_SIZE * 1.2
        # Named additive combat modifiers let boss/elite auras stack cleanly and
        # be cleared deterministically without mutating the base attack value.
        self.defense = 0
        self._attack_bonus_sources: dict[str, int] = {}
        self.attack_power_bonus = 0
        
        # WK57: Layer tracking (0 = surface, -1 = underground)
        self.layer = 0

        # Visual
        self.size = 18
        self.color = COLOR_RED
        self._render_anim_trigger: str | None = None
        self._anim_trigger_seq: int = 0  # WK66 Move 1a: monotonic one-shot trigger counter

        # WK73 Round B-2b: apply the per-type stat block (replaces the former
        # stat-block subclasses). Applied AFTER the base init above so the
        # resulting object is byte-identical to what the subclass set. Unknown
        # types (e.g. "skeleton_archer", which keeps its own __init__, or any
        # custom type) keep the base defaults exactly as before.
        s = ENEMY_STATS.get(enemy_type)
        if s is not None:
            self.hp = s.hp
            self.max_hp = s.hp
            self.attack_power = s.attack_power
            self.speed = s.speed
            self.xp_reward = s.xp_reward
            self.gold_reward = s.gold_reward
            self.color = s.color
            self.size = s.size
            if s.name is not None:
                self.name = s.name
            if s.is_boss:
                self.is_boss = True
            if s.has_attackers:
                # Track who has hit this enemy for gold distribution.
                self.attackers = set()  # Set of hero names who have hit this enemy

    @property
    def is_alive(self) -> bool:
        return self.hp > 0
    
    @property
    def health_percent(self) -> float:
        return self.hp / self.max_hp

    @property
    def render_state(self) -> "Enemy":
        """Render accessor used by render-side systems."""
        return self
    
    def take_damage(self, amount: int) -> bool:
        """Take damage, returns True if killed."""
        defense = int(getattr(self, "defense", 0) or 0)
        actual_damage = max(1, int(amount) - defense)
        self.hp = max(0, self.hp - actual_damage)
        self._sync_elite_frenzy_state()
        if self.hp <= 0:
            self._clear_attack_windup()
            self._release_obstacle_route()
            self.state = EnemyState.DEAD
            self._queue_render_animation("dead")
            return True
        self._queue_render_animation("hurt")
        return False

    def _sync_elite_frenzy_state(self) -> None:
        """Activate the frenzied bonus once the HP threshold is crossed."""
        if not getattr(self, "is_elite", False):
            return
        affixes = tuple(getattr(self, "elite_affix_ids", ()) or ())
        if "frenzied" not in affixes:
            return
        threshold = float(getattr(self, "elite_frenzy_threshold", 0.4) or 0.4)
        bonus = int(getattr(self, "elite_frenzy_attack_bonus", 0) or 0)
        if bonus <= 0 or not self.is_alive:
            return
        source = f"elite_frenzy:{getattr(self, 'entity_id', 'unknown')}"
        if self.health_percent <= threshold and source not in self._attack_bonus_sources:
            self.set_attack_bonus(source, bonus)
            self.elite_frenzy_active = True

    def _queue_render_animation(self, name: str) -> None:
        self._render_anim_trigger = str(name)
        # WK66 Move 1a: sim-owned monotonic counter (see Hero._queue_render_animation).
        self._anim_trigger_seq = int(getattr(self, "_anim_trigger_seq", 0)) + 1

    def register_attacker(self, hero):
        """Register a hero as having attacked this enemy (for gold distribution).

        WK73: lifted from the former per-subclass methods. Gated on ``attackers``
        existing so types that never had an ``attackers`` set (wolf/skeleton/
        skeleton_archer) keep their exact behavior — combat.py calls this via a
        ``hasattr`` guard, and ``get_gold_recipients`` reads ``attackers`` via
        ``getattr(..., set())``, so a no-op here is byte-identical to today.
        """
        if hasattr(self, "attackers"):
            self.attackers.add(hero.name)

    def add_hero_killed_hook(self, callback) -> None:
        """Register a callback that reacts when this enemy kills a hero."""
        if not callable(callback):
            return
        hooks = getattr(self, "_hero_killed_hooks", None)
        if hooks is None:
            hooks = []
            self._hero_killed_hooks = hooks
        if callback in hooks:
            return
        hooks.append(callback)

    def set_attack_bonus(self, source: str, bonus: int) -> None:
        """Set or replace a named attack bonus source."""
        key = str(source).strip()
        if not key:
            return
        self._attack_bonus_sources[key] = int(bonus)
        self.attack_power_bonus = self.get_attack_bonus()

    def clear_attack_bonus(self, source: str) -> None:
        """Remove a named attack bonus source if present."""
        key = str(source).strip()
        if not key:
            return
        self._attack_bonus_sources.pop(key, None)
        self.attack_power_bonus = self.get_attack_bonus()

    def clear_attack_bonuses_with_prefix(self, prefix: str) -> None:
        """Remove all named attack bonuses that share a prefix."""
        key_prefix = str(prefix).strip()
        if not key_prefix:
            return
        for key in [name for name in self._attack_bonus_sources if name.startswith(key_prefix)]:
            self._attack_bonus_sources.pop(key, None)
        self.attack_power_bonus = self.get_attack_bonus()

    def get_attack_bonus(self) -> int:
        """Total additive attack bonus from named sources."""
        return sum(int(value) for value in self._attack_bonus_sources.values())

    @property
    def effective_attack_power(self) -> int:
        """Current attack power including any aura / elite bonuses."""
        return int(self.attack_power) + self.get_attack_bonus()

    @property
    def outgoing_attack_damage(self) -> int:
        """Final raw hit damage after modifiers and the global monster scale."""
        return scale_monster_damage(self.effective_attack_power)

    def distance_to(self, x: float, y: float) -> float:
        """Calculate distance to a point."""
        return math.sqrt((self.x - x) ** 2 + (self.y - y) ** 2)

    def building_reach_px(self, *, sticky: bool = False) -> float:
        """WK172: max footprint-edge distance at which this enemy may hit a building.

        ``sticky`` selects the exit radius (already in reach of this target / a
        pending swing's impact check) instead of the enter radius.
        """
        if getattr(self, "is_ranged_attacker", False):
            enter = min(float(self.attack_range), ENEMY_RANGED_BUILDING_REACH_PX)
            return enter + ENEMY_RANGED_BUILDING_REACH_SLACK_PX if sticky else enter
        return ENEMY_MELEE_BUILDING_REACH_EXIT_PX if sticky else ENEMY_MELEE_BUILDING_REACH_PX

    def _update_building_reach(self, target, edge_px: float) -> bool:
        """Footprint-edge reach test with per-target enter/exit hysteresis."""
        sticky = getattr(self, "_building_reach_target", None) is target
        in_reach = edge_px <= self.building_reach_px(sticky=sticky)
        self._building_reach_target = target if in_reach else None
        return in_reach

    @staticmethod
    def _is_inside_building_target(target: object) -> bool:
        """Whether a target entity is currently inside any building."""
        try:
            return bool(getattr(target, "is_inside_building", False))
        except Exception:
            return False

    def _same_layer(self, target) -> bool:
        """Missing layer metadata denotes the surface, as at the hit boundary."""
        return int(getattr(target, "layer", 0)) == int(getattr(self, "layer", 0))

    def _needs_new_target(self) -> bool:
        """Return True when the current target is invalid for attacking."""
        if self.target is None:
            return True
        if not self._target_is_active(self.target):
            return True
        if not self._same_layer(self.target):
            return True
        if hasattr(self.target, "is_alive") and not self.target.is_alive:
            return True
        if getattr(self.target, "is_captured", False):
            return True
        if self._is_inside_building_target(self.target):
            return True
        return False

    def _target_is_active(self, target) -> bool:
        """An alive object removed from the simulation is no longer a target."""
        if getattr(target, "should_despawn", False):
            return False
        return self._target_rosters is None or any(
            unit is target for roster in self._target_rosters for unit in (roster or ())
        )
    
    def move_towards(self, target_x: float, target_y: float, dt: float):
        """Move towards a target position."""
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.sqrt(dx * dx + dy * dy)
        
        if dist > 0:
            move_dist = self.speed * dt
            if move_dist >= dist:
                self.x = target_x
                self.y = target_y
            else:
                self.x += (dx / dist) * move_dist
                self.y += (dy / dist) * move_dist
    
    def find_target(self, heroes: list, peasants: list, buildings: list, guards: list = None):
        """Find the nearest valid target (peasant, hero, guard, or targetable building)."""
        best_target = None
        best_dist = float('inf')

        # WK61-FEAT-007: Determine if enemy is near any player building.
        # When near town, strongly prefer attacking buildings over chasing heroes.
        building_priority_range = ENEMY_BUILDING_PRIORITY_RANGE_TILES * TILE_SIZE
        near_town = False
        for b in buildings:
            if b.hp > 0 and getattr(b, "is_targetable", False) and self._same_layer(b):
                if self.distance_to(b.center_x, b.center_y) < building_priority_range:
                    near_town = True
                    break

        # Check peasants that are NOT inside the castle
        for peasant in peasants or []:
            if not self._same_layer(peasant):
                continue
            if (getattr(peasant, "is_alive", False) and not getattr(peasant, "is_inside_castle", False)
                    and not getattr(peasant, "should_despawn", False)):
                dist = self.distance_to(peasant.x, peasant.y)
                if dist < best_dist:
                    best_dist = dist
                    best_target = peasant

        # Check heroes that are NOT inside buildings (covers resting/shopping/etc).
        for hero in heroes:
            if not self._same_layer(hero):
                continue
            if hero.is_alive and not bool(getattr(hero, "is_inside_building", False)) and not bool(getattr(hero, "is_captured", False)):
                dist = self.distance_to(hero.x, hero.y)
                if dist < best_dist:
                    best_dist = dist
                    best_target = hero

        # Check guards (always targetable)
        for guard in guards or []:
            if not self._same_layer(guard):
                continue
            if getattr(guard, "is_alive", False):
                dist = self.distance_to(guard.x, guard.y)
                if dist < best_dist:
                    best_dist = dist
                    best_target = guard

        # Check buildings — WK61: use stronger biases when near town
        # WK61-FIX: loosen other_bias so guilds/marketplace/blacksmith actually get attacked.
        # At 0.4 they almost never won against a nearby hero; 0.7 lets buildings within
        # ~70% of the hero distance be preferred.
        if near_town:
            castle_bias = 0.3
            neutral_bias = 0.3
            other_bias = 0.7
        else:
            castle_bias = 0.8
            neutral_bias = 0.9
            other_bias = 1.0

        for building in buildings:
            if not self._same_layer(building):
                continue
            if building.hp <= 0:
                continue
            if hasattr(building, "is_targetable") and not building.is_targetable:
                continue

            dist = self.distance_to(building.center_x, building.center_y)

            # Castle is always a valid fallback target
            if building.building_type == "castle" and dist < best_dist * castle_bias:
                best_dist = dist
                best_target = building
            # Neutral buildings (houses/farms/food stands)
            elif getattr(building, "is_neutral", False) and dist < best_dist * neutral_bias:
                best_dist = dist
                best_target = building
            # WK61: Other buildings (guilds, markets, etc.) — targetable when near town
            elif dist < best_dist * other_bias:
                best_dist = dist
                best_target = building

        self.target = best_target
        return best_target
    
    def _release_obstacle_route(self):
        """Discard an abandoned partial detour; leave legacy full paths alone."""
        self._obstacle_route = None
        if getattr(self, "_path_partial", False):
            self.path = []
            self._path_goal = None
            self._path_partial = False

    def _refresh_obstacle_route(self, world, heroes, peasants, buildings, guards, now_ms_val):
        """Shared lifecycle check for ordinary and ranged obstacle detours."""
        detour = self._obstacle_route
        if detour is not None:
            target, route_world, layer, relocation_seq, last_ms = detour
            if (self.target is not target or world is not route_world
                    or getattr(self, "layer", 0) != layer
                    or int(getattr(self, "_relocation_seq", 0)) != relocation_seq
                    or now_ms_val < last_ms or not self._legal_attack_target(target)
                    or not any(unit is target for roster in (heroes, peasants, buildings, guards)
                               for unit in (roster or ()))):
                self._release_obstacle_route()
            else:
                self._obstacle_route = (target, world, layer, relocation_seq, now_ms_val)

    def update(self, dt: float, heroes: list, peasants: list, buildings: list, guards: list = None, world=None):
        """Update enemy state and behavior."""
        if not self.is_alive:
            self._clear_attack_windup()
            self._release_obstacle_route()
            return

        now_ms_val = now_ms()
        self._walls = getattr(world, "fortifications", None)
        self._target_rosters = (heroes, peasants, buildings, guards)
        self._refresh_obstacle_route(world, heroes, peasants, buildings, guards, now_ms_val)
        
        # Update attack cooldown
        if self.attack_cooldown > 0:
            self.attack_cooldown -= dt * 1000

        if self._advance_attack_windup(int(now_ms_val)):
            return
        
        # Retarget if we don't have one, the target died, or the target moved inside a building.
        if self._needs_new_target():
            self.find_target(heroes, peasants, buildings, guards=guards)
        
        if self.target is None:
            self._release_obstacle_route()
            self.state = EnemyState.IDLE
            return
        
        if self._walls and self._walls.siege(self, dt, now_ms_val):
            return

        # Buildings expose x/y center aliases too; geometry takes precedence.
        target_size = getattr(self.target, "size", None)
        has_footprint = (getattr(self.target, "grid_x", None) is not None
                         and getattr(self.target, "grid_y", None) is not None
                         and isinstance(target_size, (tuple, list)) and len(target_size) == 2)
        is_unit_target = hasattr(self.target, "x") and not has_footprint
        if is_unit_target:
            # Moving targets: don't use cached building approach.
            self._approach_target = None
            self._approach_pos = None
            self._approach_context = None
            target_x, target_y = self.target.x, self.target.y
        else:
            # For buildings, approach an adjacent tile instead of walking through the footprint.
            # Cache the chosen approach point per target to avoid per-frame A* thrash.
            footprint = (self.target.grid_x, self.target.grid_y, *target_size) if has_footprint else None
            approach_context = (world, footprint, getattr(self.target, "layer", 0),
                                getattr(self, "layer", 0), int(getattr(self, "_relocation_seq", 0)))
            refresh_approach = self._approach_target is not self.target or not self._approach_pos
            if has_footprint and world is not None and not refresh_approach:
                from game.sim.placement import is_legal_point
                from game.systems.pathfinding import blocked_tiles_for
                refresh_approach = (
                    self._approach_context != approach_context
                    or not is_legal_point(world, blocked_tiles_for(buildings), self._approach_pos)
                )
            if refresh_approach:
                if world is not None:
                    from game.systems.navigation import best_adjacent_tile
                    adj = best_adjacent_tile(world, buildings, self.target, self.x, self.y)
                    if adj:
                        self._approach_pos = (
                            adj[0] * TILE_SIZE + TILE_SIZE / 2,
                            adj[1] * TILE_SIZE + TILE_SIZE / 2,
                        )
                    else:
                        self._approach_pos = (self.target.center_x, self.target.center_y)
                else:
                    self._approach_pos = (self.target.center_x, self.target.center_y)
                self._approach_target = self.target
                self._approach_context = approach_context

            target_x, target_y = self._approach_pos
        
        dist = self.distance_to(target_x, target_y)

        # WK172: a building is in reach only at its footprint edge (with
        # hysteresis); otherwise keep closing on the approach tile. Units keep
        # the center-distance attack_range contract unchanged.
        edge_px = None if is_unit_target else footprint_edge_distance(self.x, self.y, self.target)
        if edge_px is None:
            self._building_reach_target = None
            in_range = dist <= self.attack_range
        else:
            in_range = self._update_building_reach(self.target, edge_px)

        # Attack if in range
        if in_range:
            self._release_obstacle_route()
            self.state = EnemyState.ATTACKING
            self._start_attack_windup(int(now_ms_val),
                                     None if is_unit_target else (target_x, target_y))
        else:
            # Move towards target
            self.state = EnemyState.MOVING
            if world is not None:
                if self._obstacle_route is not None:
                    self._advance_obstacle_route(world, buildings, target_x, target_y, dt, now_ms_val)
                    return
                # Avoid long-distance A*: it is expensive on large maps and not needed until near the goal.
                # Preserve straight movement when its next segment is legal; an
                # obstacle uses the existing bounded path budget even at long range.
                if dist > TILE_SIZE * 12 or (getattr(self, "_long_distance_mode", False) and dist > TILE_SIZE * 10):
                    self._long_distance_mode = True
                    from game.systems.navigation import (
                        is_legal_motion_segment, step_towards,
                    )
                    candidate = step_towards(self.x, self.y, target_x, target_y, self.speed, dt)[:2]
                    if is_legal_motion_segment(world, buildings, (self.x, self.y), candidate):
                        self.move_towards(target_x, target_y, dt)
                    else:
                        self._obstacle_route = (
                            self.target, world, getattr(self, "layer", 0),
                            int(getattr(self, "_relocation_seq", 0)), now_ms_val,
                        )
                        self._advance_obstacle_route(world, buildings, target_x, target_y, dt, now_ms_val)
                    return
                self._long_distance_mode = False

                # Path around buildings/blocked tiles.
                # WK72 W2: shared replan-and-follow helper (byte-identical to former inline block).
                # WK155 R3: explicit nonhero opt-in (octile + supercover string-pull).
                from game.systems.navigation import advance_along_path_to
                advance_along_path_to(self, world, buildings, target_x, target_y, dt, now_ms_val,
                                      validate_step=True, nonhero_profile=True)
            else:
                self.move_towards(target_x, target_y, dt)

    def _advance_obstacle_route(self, world, buildings, x, y, dt, now_ms_val):
        """Finish the necessary detour instead of undoing it with direct steering."""
        from game.systems.navigation import advance_along_path_to, get_pathfinding_budget
        had_path = bool(getattr(self, "path", None))
        budget = get_pathfinding_budget()
        plans_before = budget._frame_plans
        advance_along_path_to(self, world, buildings, x, y, dt, now_ms_val,
                              validate_step=True, allow_partial=True, nonhero_profile=True)
        # Empty deferred/failed/rejected routes are not arrival. A consumed path
        # retains its goal; rejected candidates clear it before any coordinate write.
        if (not self.path and getattr(self, "_path_goal", None) is not None
                and not getattr(self, "_path_failed", False)
                and not getattr(self, "_path_partial", False)
                and (had_path or budget._frame_plans > plans_before)):
            self._release_obstacle_route()

    def _clear_attack_windup(self) -> None:
        self.attack_windup_seq = 0
        self.attack_windup_started_ms = 0
        self.attack_windup_resolve_ms = 0
        self.attack_windup_target_x = None
        self.attack_windup_target_y = None
        self._windup_target = None
        self._windup_range_point = None

    def _legal_attack_target(self, target) -> bool:
        return (target is not None and self.is_alive
                and self._target_is_active(target)
                and bool(getattr(target, "is_alive", getattr(target, "hp", 1) > 0))
                and not bool(getattr(target, "is_captured", False))
                and not bool(getattr(target, "is_inside_castle", False))
                and not self._is_inside_building_target(target)
                and self._same_layer(target))

    def _start_attack_windup(self, now: int, range_point=None) -> None:
        if self.attack_cooldown > 0 or self.attack_windup_seq or not self._legal_attack_target(self.target):
            return
        duration = {"wolf": 200, "skeleton": 500, "skeleton_archer": 500, "bandit": 500}.get(self.enemy_type, 350)
        if getattr(self, "is_boss", False) or self.enemy_type in ("goblin_warchief", "bandit_lord", "demon_overlord", "dragon"):
            duration = 700
        self.attack_seq += 1
        self.attack_windup_seq = self.attack_seq
        self.attack_windup_started_ms = int(now)
        self.attack_windup_resolve_ms = int(now) + duration
        self.attack_windup_target_x, self.attack_windup_target_y = combat_position(self.target)
        self._windup_target = self.target
        self._windup_range_point = range_point
        self.attack_cooldown = self.attack_cooldown_max
        self._queue_render_animation("attack")

    def _advance_attack_windup(self, now: int) -> bool:
        """Consume at most one pending swing and never move during its update."""
        if not self.attack_windup_seq:
            return False
        target = self._windup_target
        if self.target is not target or not self._legal_attack_target(target):
            self._clear_attack_windup()
            return True
        if now < self.attack_windup_resolve_ms:
            return True
        # Range is an impact-time requirement. A temporary separation nudge
        # during the tell must not discard the swing before its deadline.
        # WK172: building impacts are judged at the footprint edge (exit radius).
        edge_px = footprint_edge_distance(self.x, self.y, target)
        if edge_px is not None:
            out_of_reach = edge_px > self.building_reach_px(sticky=True)
        else:
            point = self._windup_range_point or combat_position(target)
            out_of_reach = self.distance_to(*point) > self.attack_range
        if out_of_reach:
            self._clear_attack_windup()
            return True
        self._clear_attack_windup()
        self._resolving_attack_windup = True
        try:
            self.do_attack()
        finally:
            self._resolving_attack_windup = False
        return True

    def drain_combat_events(self) -> tuple[dict, ...]:
        events = tuple(self._combat_events)
        self._combat_events.clear()
        return events

    def do_attack(self):
        """
        Perform an attack on the current target.
        
        WK5: For ranged attackers, stores ranged projectile event in _last_ranged_event
        for collection by engine.
        """
        target = self.target
        if target is None or not hasattr(target, "take_damage"):
            self._last_ranged_event = None
            return
        if not self._legal_attack_target(target):
            # Hard safety gate: never apply damage to heroes while they are inside buildings.
            self.target = None
            self._last_ranged_event = None
            return

        if target and hasattr(target, 'take_damage'):
            if not self._resolving_attack_windup:
                self.attack_seq += 1
                self._queue_render_animation("attack")
            # Scale only at the final hostile hit boundary.  Ranged attacks use
            # this same instant-hit path; their projectile event is visual only.
            damage = self.outgoing_attack_damage
            walls = getattr(self, "_walls", None)
            if walls and (section := walls.barrier(self, target)):
                walls.hit(section, damage, self)
                return
            # WK174 L3: a war-party raider's hit on a HERO grows with session
            # time (config LAIR_RAID_HERO_HIT_RAMP_*; stamped at release by
            # LairSystem). Applied before the hero's own defense; buildings and
            # every non-hero target take the unchanged hit. Exactly 1.0 (no
            # effect) for non-raiders and whenever the knob is off.
            hit_mult = float(getattr(self, "raid_hero_hit_mult", 1.0) or 1.0)
            if hit_mult != 1.0 and target_kind(target) == "hero":
                damage = max(1, int(math.floor(damage * hit_mult + 0.5)))
            hp_before = int(getattr(target, "hp", 0))
            target.take_damage(damage)
            attack_now_ms = int(now_ms())
            self._combat_events.append(landed_payload(
                self, target, damage, hp_before,
                attack_seq=self.attack_seq, time_ms=attack_now_ms,
            ))
            target_x, target_y = combat_position(target)

            if killed := not getattr(target, "is_alive", True):
                killed_target = target
                callbacks = list(getattr(self, "_hero_killed_hooks", None) or [])
                callback = getattr(self, "on_hero_killed", None)
                if callable(callback) and callback not in callbacks:
                    callbacks.append(callback)
                for callback in callbacks:
                    try:
                        callback(target, killer=self, now_ms=attack_now_ms)
                    except TypeError:
                        try:
                            callback(target, self, attack_now_ms)
                        except Exception:
                            pass
                    except Exception:
                        pass
                if not getattr(killed_target, "is_alive", True):
                    killed_target._last_killer_type = self.enemy_type
            
            # WK5: Emit ranged projectile event for ranged attackers
            if getattr(self, "is_ranged_attacker", False):
                spec = None
                if hasattr(self, "get_ranged_spec"):
                    try:
                        spec = self.get_ranged_spec()
                    except Exception:
                        spec = None
                
                kind = (spec or {}).get("kind", "arrow")
                color = (spec or {}).get("color", (200, 200, 200))
                size = (spec or {}).get("size_px", 2)  # Build B: default 2px for readability
                
                # Store event for engine collection (WK5: enemy attacks happen in update(), not combat system)
                self._last_ranged_event = {
                    "type": "ranged_projectile",
                    "time_ms": attack_now_ms,
                    "layer": int(self.layer),
                    "target_id": combat_id(target),
                    "attack_seq": self.attack_seq,
                    "from_x": float(self.x),
                    "from_y": float(self.y),
                    "to_x": target_x,
                    "to_y": target_y,
                    "projectile_kind": kind,
                    "color": color,
                    "size_px": size,
                }
            else:
                # Clear any stale event for non-ranged attackers
                self._last_ranged_event = None


class Goblin(Enemy):
    """Basic goblin enemy. WK73: stats now live in ENEMY_STATS["goblin"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "goblin")


class Zombie(Enemy):
    """wk178: slow, tough undead risen from a graveyard. Stats: ENEMY_STATS["zombie"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "zombie")


class GoblinWarchief(Enemy):
    """WK137 initial-wave boss. Stats: ENEMY_STATS["goblin_warchief"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "goblin_warchief")


class Wolf(Enemy):
    """Fast, low-HP enemy usually spawned from Wolf Dens. Stats: ENEMY_STATS["wolf"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "wolf")


class Skeleton(Enemy):
    """Tougher slow enemy spawned from Skeleton Crypts. Stats: ENEMY_STATS["skeleton"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "skeleton")


class SkeletonArcher(Enemy):
    """Ranged kiter enemy spawned from Skeleton Crypts. Maintains distance and attacks from range."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "skeleton_archer")
        self.hp = SKELETON_ARCHER_HP
        self.max_hp = SKELETON_ARCHER_HP
        self.attack_power = SKELETON_ARCHER_ATTACK
        self.speed = SKELETON_ARCHER_SPEED
        self.xp_reward = 35  # Same as skeleton
        self.gold_reward = 21  # wk15: +50% for pacing (was 14)
        self.color = (200, 200, 220)
        
        # Ranged attack settings
        self.attack_range = SKELETON_ARCHER_ATTACK_RANGE_TILES * TILE_SIZE
        self.min_range = SKELETON_ARCHER_MIN_RANGE_TILES * TILE_SIZE
        self.attack_cooldown_max = SKELETON_ARCHER_ATTACK_COOLDOWN_MS
        
        # WK5: Ranged attacker interface
        self.is_ranged_attacker = True
        
        # Kiting behavior state (deterministic, sim-time based)
        self._kite_commit_until_ms = 0  # Hysteresis: commit to current kite decision
        self._kite_reposition_cooldown_ms = 0  # Rate-limit reposition evaluations
        self._kite_reposition_interval_ms = 800  # Re-evaluate kite position every ~0.8s
        self._kite_attempts = 0  # Bounded attempts per target to avoid infinite loops
        self._max_kite_attempts = 5  # Fallback to stand-and-shoot after N attempts
        self._kite_target_key = None  # Track target for attempt counting

    def _approach_with_legal_detour(self, world, buildings, x, y, dt, now_ms_val):
        """Keep direct approach arithmetic until an obstacle requires a detour."""
        if world is None:
            self.move_towards(x, y, dt)
            return
        if self._obstacle_route is not None:
            self._advance_obstacle_route(world, buildings, x, y, dt, now_ms_val)
            return
        from game.systems.navigation import is_legal_motion_segment, step_towards
        candidate = step_towards(self.x, self.y, x, y, self.speed, dt)[:2]
        if is_legal_motion_segment(world, buildings, (self.x, self.y), candidate):
            self.move_towards(x, y, dt)
            return
        self._obstacle_route = (
            self.target, world, getattr(self, "layer", 0),
            int(getattr(self, "_relocation_seq", 0)), now_ms_val,
        )
        self._advance_obstacle_route(world, buildings, x, y, dt, now_ms_val)
    
    def update(self, dt: float, heroes: list, peasants: list, buildings: list, guards: list = None, world=None):
        """Override to add kiting behavior: maintain distance band with hysteresis/commitment."""
        if not self.is_alive:
            self._clear_attack_windup()
            self._release_obstacle_route()
            return
        now_ms_val = now_ms()
        self._walls = getattr(world, "fortifications", None)
        self._target_rosters = (heroes, peasants, buildings, guards)
        self._refresh_obstacle_route(world, heroes, peasants, buildings, guards, now_ms_val)
        
        # Update attack cooldown
        if self.attack_cooldown > 0:
            self.attack_cooldown -= dt * 1000
        
        # Update kite reposition cooldown
        if self._kite_reposition_cooldown_ms > 0:
            self._kite_reposition_cooldown_ms -= dt * 1000

        if self._advance_attack_windup(int(now_ms_val)):
            return
        
        # Retarget if we don't have one, the target died, or the target moved inside a building.
        if self._needs_new_target():
            self.find_target(heroes, peasants, buildings, guards=guards)
            # Reset kite state on new target
            if self.target is not None:
                target_key = id(self.target) if hasattr(self.target, 'x') else (getattr(self.target, 'center_x', 0), getattr(self.target, 'center_y', 0))
                if self._kite_target_key != target_key:
                    self._kite_target_key = target_key
                    self._kite_attempts = 0
                    self._kite_commit_until_ms = now_ms_val + 500  # Initial commitment window
        
        if self.target is None:
            self._release_obstacle_route()
            self.state = EnemyState.IDLE
            return

        if self._walls and self._walls.siege(self, dt, now_ms_val):
            return

        # Get target position
        if hasattr(self.target, 'x'):
            target_x, target_y = self.target.x, self.target.y
        else:
            target_x, target_y = self.target.center_x, self.target.center_y
        
        # WK172: a building's distance is its nearest wall (footprint edge), and
        # its reach is the bounded ranged building reach with hysteresis.
        edge_px = footprint_edge_distance(self.x, self.y, self.target)
        if edge_px is None:
            self._building_reach_target = None
            dist = self.distance_to(target_x, target_y)
            in_attack_range = dist <= self.attack_range
        else:
            dist = edge_px
            in_attack_range = self._update_building_reach(self.target, edge_px)

        # Kiting logic: maintain distance band (min_range to attack_range)
        # Use hysteresis/commitment to avoid jitter oscillation
        too_close = dist < self.min_range
        can_reposition = (self._kite_reposition_cooldown_ms <= 0 and 
                         now_ms_val >= self._kite_commit_until_ms)
        
        # If too many kite attempts, fallback to stand-and-shoot
        if self._kite_attempts >= self._max_kite_attempts:
            # Stand and shoot: attack if in range, otherwise move closer
            if in_attack_range:
                self._release_obstacle_route()
                self.state = EnemyState.ATTACKING
                self._start_attack_windup(int(now_ms_val))
            else:
                self.state = EnemyState.MOVING
                self._approach_with_legal_detour(world, buildings, target_x, target_y, dt, now_ms_val)
        # Normal kiting behavior
        elif too_close and can_reposition:
            # Too close: kite away
            if getattr(self, "_path_partial", False):
                self._release_obstacle_route()
            self._kite_attempts += 1
            self._kite_reposition_cooldown_ms = self._kite_reposition_interval_ms
            self._kite_commit_until_ms = now_ms_val + 500  # Commit to this decision
            
            # Calculate kite-away direction (away from target)
            dx = self.x - target_x
            dy = self.y - target_y
            kite_dist = math.sqrt(dx * dx + dy * dy)
            if kite_dist > 0:
                # Move away from target
                kite_x = self.x + (dx / kite_dist) * (self.min_range * 0.5)
                kite_y = self.y + (dy / kite_dist) * (self.min_range * 0.5)
                if world is not None:
                    from game.systems.navigation import (
                        compute_path_worldpoints, follow_path,
                        is_legal_motion_segment, step_towards,
                    )
                    if not hasattr(self, "path"):
                        self.path = []
                        self._path_goal = None
                    goal_key = (int(kite_x), int(kite_y))
                    if getattr(self, "_path_goal", None) != goal_key or not self.path:
                        _new_path = compute_path_worldpoints(
                            world, buildings, self.x, self.y, kite_x, kite_y,
                            strict_building_corners=True,
                        )
                        if _new_path is not None:
                            self.path = _new_path
                            self._path_goal = goal_key
                        # else: deferred -- keep existing path, retry next frame
                    if self.path:
                        candidate = step_towards(self.x, self.y, *self.path[0], self.speed, dt)[:2]
                        if is_legal_motion_segment(world, buildings, (self.x, self.y), candidate):
                            follow_path(self, dt)
                        else:
                            # Reject before coordinate writes or waypoint consumption.
                            self.path = []
                            self._path_goal = None
                    else:
                        candidate = step_towards(self.x, self.y, kite_x, kite_y, self.speed, dt)[:2]
                        if is_legal_motion_segment(world, buildings, (self.x, self.y), candidate):
                            self.move_towards(kite_x, kite_y, dt)
                else:
                    self.move_towards(kite_x, kite_y, dt)
                self.state = EnemyState.MOVING
        elif in_attack_range:
            # In attack range: attack
            self._release_obstacle_route()
            self.state = EnemyState.ATTACKING
            self._start_attack_windup(int(now_ms_val))
        else:
            # Too far: move closer (but respect min_range)
            self.state = EnemyState.MOVING
            # Move to optimal range (midpoint of min_range and attack_range)
            optimal_range = (self.min_range + self.attack_range) * 0.5
            # WK172: out of building reach always closes (the reach may sit
            # inside optimal_range; never idle "moving" short of the wall).
            if edge_px is not None or dist > optimal_range:
                # Move towards target
                if world is not None:
                    # WK72 W2: shared replan-and-follow helper (byte-identical to former inline block).
                    # WK155 R3: explicit nonhero opt-in (octile + supercover string-pull).
                    from game.systems.navigation import advance_along_path_to
                    advance_along_path_to(self, world, buildings, target_x, target_y, dt, now_ms_val,
                                          validate_step=True, nonhero_profile=True)
                else:
                    self.move_towards(target_x, target_y, dt)


class Spider(Enemy):
    """Fast, low-HP swarm enemy spawned from Spider Nests. Stats: ENEMY_STATS["spider"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "spider")


class Bandit(Enemy):
    """Mid-tier humanoid enemy spawned from Bandit Camps. Stats: ENEMY_STATS["bandit"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "bandit")


class BanditLord(Enemy):
    """WK58: Boss enemy at the Bandit Fortress POI. Stats: ENEMY_STATS["bandit_lord"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "bandit_lord")


class DemonOverlord(Enemy):
    """WK58: Boss enemy at the Demon Portal POI. Stats: ENEMY_STATS["demon_overlord"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "demon_overlord")


class Dragon(Enemy):
    """WK132: Boss enemy at the Dragon Cave POI. Stats: ENEMY_STATS["dragon"]."""

    def __init__(self, x: float, y: float):
        super().__init__(x, y, "dragon")

