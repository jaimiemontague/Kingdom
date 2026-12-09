"""
Guard unit spawned by guardhouses/palace for basic defense.
"""

import math
from enum import Enum, auto
from config import TILE_SIZE
from game.sim.timebase import now_ms

# Monotonic entity ID allocation (deterministic: follows spawn order).
_next_guard_id = 0


def _allocate_guard_id() -> str:
    global _next_guard_id
    _next_guard_id += 1
    return f"g{_next_guard_id:08d}"


class GuardState(Enum):
    IDLE = auto()
    MOVING = auto()
    ATTACKING = auto()
    DEAD = auto()


class Guard:
    """Simple defensive unit: patrols around home, engages nearby enemies."""

    def __init__(self, x: float, y: float, home_building=None):
        self.entity_id: str = _allocate_guard_id()
        self.x = x
        self.y = y
        self.home_building = home_building
        self.home_x = x
        self.home_y = y

        # Stats
        self.max_hp = 40  # WK61-TUNE: halved from 80 (guards are expendable sentries)
        self.hp = self.max_hp
        self.attack_power = 8
        self.speed = 120.0  # px/sec (baked: old 2.0 * 60)

        # Combat
        self.attack_cooldown = 0.0
        self.attack_cooldown_max = 1.2  # seconds
        self.attack_seq = 0
        self._last_strike_time_ms = -1
        self.attack_range = TILE_SIZE * 1.4
        self.aggro_range = TILE_SIZE * 6.0

        # AI
        self.state = GuardState.IDLE
        self.target = None
        self.target_position = None
        self._path_goal = None
        self._path_commit_until_ms = 0
        self._path_commit_duration_ms = 500
        self._next_replan_ms = 0  # WK155 R3: measured replan throttle (150/800 ms)

        # Visual
        self.size = 14
        self.color = (120, 120, 160)
        self._anim_trigger_seq: int = 0  # WK66 Move 1a: monotonic one-shot trigger counter

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    @property
    def health_percent(self) -> float:
        return self.hp / self.max_hp if self.max_hp else 0.0

    @property
    def render_state(self) -> "Guard":
        """Render accessor used by render-side systems."""
        return self

    def distance_to(self, x: float, y: float) -> float:
        return math.sqrt((self.x - x) ** 2 + (self.y - y) ** 2)

    def take_damage(self, amount: int) -> bool:
        self.hp = max(0, self.hp - amount)
        if self.hp <= 0:
            self.state = GuardState.DEAD
            return True
        # One-shot hurt clip on billboard paths (_compute_anim_frame / instancing).
        setattr(self, "_render_anim_trigger", "hurt")
        # WK66 Move 1a: sim-owned monotonic counter (see Hero._queue_render_animation).
        self._anim_trigger_seq = int(getattr(self, "_anim_trigger_seq", 0)) + 1
        return False

    def move_towards(self, target_x: float, target_y: float, dt: float) -> bool:
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.sqrt(dx * dx + dy * dy)
        if dist < 3:
            self.x = target_x
            self.y = target_y
            return True
        if dist > 0:
            move_dist = self.speed * dt
            self.x += (dx / dist) * move_dist
            self.y += (dy / dist) * move_dist
        return False

    def _sync_home(self):
        if self.home_building is not None:
            self.home_x = getattr(self.home_building, "center_x", self.home_x)
            self.home_y = getattr(self.home_building, "center_y", self.home_y)

    def find_target(self, enemies: list):
        best = None
        best_dist = float("inf")
        for e in enemies or []:
            if not getattr(e, "is_alive", False):
                continue
            if int(getattr(e, "layer", 0)) != int(getattr(self, "layer", 0)):
                continue
            dist = self.distance_to(e.x, e.y)
            if dist <= self.aggro_range and dist < best_dist:
                best_dist = dist
                best = e
        self.target = best
        return best

    def update(self, dt: float, enemies: list, world=None, buildings: list = None):
        if not self.is_alive:
            return

        self._sync_home()
        self._home_navigation_blocked = False
        if world is not None and self.home_building is not None:
            from game.systems.navigation import exterior_destination_for
            point = exterior_destination_for(self, world, buildings or [], self.home_building,
                                             (self.home_x, self.home_y))
            self._home_navigation_blocked = point is None
            if point is not None:
                self.home_x, self.home_y = point

        # Cooldown tick
        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)

        # Validate target
        if self.target is not None and hasattr(self.target, "is_alive") and not self.target.is_alive:
            self.target = None
        if (self.target is not None
                and int(getattr(self.target, "layer", 0)) != int(getattr(self, "layer", 0))):
            self.target = None

        # Acquire
        if self.target is None:
            self.find_target(enemies)

        # If no target, return home if wandered
        if self.target is None:
            if getattr(self, "_home_navigation_blocked", False):
                self.state = GuardState.IDLE
                self.target_position = None
                return
            dist_home = self.distance_to(self.home_x, self.home_y)
            if dist_home > TILE_SIZE * 2:
                # WK155 R3 (W3-GUARD-HOME): actually execute the home travel.
                # The reproduced defect set MOVING + target_position and
                # returned before any movement. Arrival stays this 2-tile
                # distance band on a later update — path exhaustion is never
                # treated as having arrived.
                self.state = GuardState.MOVING
                self.target_position = (self.home_x, self.home_y)
                if world is not None:
                    self._advance_guard_route(world, buildings or [], dt, self.target_position, "home")
                else:
                    self.move_towards(self.target_position[0], self.target_position[1], dt)
            else:
                self.state = GuardState.IDLE
                self.target_position = None
            return

        # Engage
        dist = self.distance_to(self.target.x, self.target.y)
        if dist <= self.attack_range:
            self.state = GuardState.ATTACKING
            if self.attack_cooldown <= 0:
                killed = self.target.take_damage(self.attack_power)
                self.attack_seq += 1
                self._last_strike_time_ms = int(now_ms())
                if killed:
                    self.target = None
                self.attack_cooldown = self.attack_cooldown_max
        else:
            self.state = GuardState.MOVING
            self.target_position = (self.target.x, self.target.y)
            if world is not None:
                self._advance_guard_route(world, buildings or [], dt, self.target_position, "chase")
            else:
                self.move_towards(self.target_position[0], self.target_position[1], dt)

    def _advance_guard_route(self, world, buildings, dt: float, dest, purpose: str) -> None:
        """Guard-local strict route block shared by chase and home travel.

        WK155 R3: extracted from the existing strict chase path/follow code and
        reused by the home branch (W3-GUARD-HOME). Deliberately NOT the enemy
        ``advance_along_path_to`` helper — that would add a different
        direct-steer fallback. Changes limited to the declared ones: tile-keyed
        stable goals tagged with their destination purpose, the explicit
        nonhero octile/string-pull opt-in, and a measured replan policy
        (150 ms after a usable route / 800 ms after an attempted failure,
        mirroring the existing shared-helper cadence). A deferred plan (None)
        keeps the existing path; an attempted failure ([]) stays a failure and
        waits for the throttled retry. A purpose or goal change invalidates the
        stale route instead of walking it toward the wrong destination.
        """
        from game.systems.navigation import compute_path_worldpoints, follow_path
        if not hasattr(self, "path"):
            self.path = []
        now_ms_val = int(now_ms())
        goal_key = (purpose, *world.world_to_grid(dest[0], dest[1]))
        previous_goal = getattr(self, "_path_goal", None)
        if (previous_goal is not None and getattr(self, "path", None)
                and (not isinstance(previous_goal, tuple) or len(previous_goal) < 1
                     or previous_goal[0] != purpose)):
            # Destination purpose changed (e.g. chase -> home): never keep
            # walking an enemy route toward home or vice versa.
            self.path = []
            self._path_goal = None
        path_commit = int(getattr(self, "_path_commit_until_ms", 0) or 0)
        has_path = bool(getattr(self, "path", None))
        # Commitment: stick to current path to avoid jitter when chasing moving enemy.
        want_replan = ((not has_path) or (
            getattr(self, "_path_goal", None) != goal_key and now_ms_val >= path_commit
        )) and now_ms_val >= int(getattr(self, "_next_replan_ms", 0) or 0)
        if want_replan:
            _new_path = compute_path_worldpoints(
                world, buildings, self.x, self.y, dest[0], dest[1],
                strict_building_corners=True, nonhero_profile=True,
            )
            if _new_path is not None:
                self.path = _new_path
                self._path_goal = goal_key
                self._path_commit_until_ms = now_ms_val + getattr(self, "_path_commit_duration_ms", 500)
                self._next_replan_ms = now_ms_val + (800 if not _new_path else 150)
            # else: deferred -- keep existing path, retry next frame
        follow_path(self, dt, world=world, buildings=buildings, validate_step=True)


