"""
Carry tax payments from town buildings to the castle.
"""
import math
from enum import Enum, auto
from config import (
    TILE_SIZE,
    TAX_COLLECTION_INTERVAL_SEC,
    TAX_COLLECTOR_REST_AFTER_RETURN_SEC,
    TAX_COLLECTOR_RETRY_SEC,
    TAX_COLLECTOR_NICE_HAUL_GOLD,
)


class CollectorState(Enum):
    WAITING = auto()           # At castle, looking for work (go out immediately if any guild has gold)
    MOVING_TO_GUILD = auto()
    COLLECTING = auto()
    RETURNING = auto()
    RESTING_AT_CASTLE = auto()


class TaxCollector:
    """Visit funded buildings and return the proceeds to the treasury."""
    
    def __init__(self, castle, serial: int = 1):
        self.entity_id = f"tax_collector_{serial}"
        self.castle = castle
        self.x = castle.center_x
        self.y = castle.center_y
        self.home_x = castle.center_x
        self.home_y = castle.center_y
        
        self.state = CollectorState.WAITING
        self._needs_departure_repair = True
        self.path = []
        self._path_goal = None
        self._next_replan_ms = 0
        self._retry_stops = {}
        self.target_guild = None
        self.guilds_to_visit = []
        
        self.speed = 90.0  # px/sec (baked: old 1.5 * 60)
        self.size = 14
        self.color = (218, 165, 32)  # Gold color
        
        # Collection timing (wk15: from config for pacing)
        self.collection_interval = float(TAX_COLLECTION_INTERVAL_SEC)
        self.time_since_last_collection = 0
        self.collection_delay = 1.0  # Time spent at each guild
        self.collection_timer = 0

        # Rest at castle after a good return (only time we sit at castle)
        self.rest_after_return_sec = float(TAX_COLLECTOR_REST_AFTER_RETURN_SEC)
        self.nice_haul_gold = int(TAX_COLLECTOR_NICE_HAUL_GOLD)
        self.rest_timer = 0.0
        
        # Gold being carried
        self.carried_gold = 0
        self.total_collected = 0
        self._render_anim_trigger: str | None = None
        self._anim_trigger_seq: int = 0  # WK66 Move 1a: monotonic one-shot trigger counter
    
    def distance_to(self, x: float, y: float) -> float:
        return math.sqrt((self.x - x) ** 2 + (self.y - y) ** 2)

    @property
    def render_state(self) -> "TaxCollector":
        """Render accessor used by render-side systems."""
        return self
    
    def move_towards(self, target_x: float, target_y: float, dt: float) -> bool:
        """Move towards target. Returns True if reached."""
        dx = target_x - self.x
        dy = target_y - self.y
        dist = math.sqrt(dx * dx + dy * dy)
        
        if dist < 5:
            self.x = target_x
            self.y = target_y
            return True
        
        move_dist = self.speed * dt
        self.x += (dx / dist) * move_dist
        self.y += (dy / dist) * move_dist
        return False

    def _sorted_tax_targets(self, buildings: list, reserved=None) -> tuple[list, list]:
        """
        Return (rich_targets, all_tax_targets) sorted by distance from collector.
        rich_targets have stored_tax_gold > 0.
        """
        if self._retry_stops:
            from game.sim.timebase import now_ms
            now = now_ms()
            self._retry_stops = {tile: until for tile, until in self._retry_stops.items() if until > now}
        rich_targets = []
        all_targets = []
        for b in buildings:
            if not hasattr(b, "collect_taxes"):
                continue
            if getattr(b, "hp", 1) <= 0:
                continue
            if reserved and (b.grid_x, b.grid_y) in reserved:
                continue
            if self._retry_stops and (b.grid_x, b.grid_y) in self._retry_stops:
                continue
            all_targets.append(b)
            if getattr(b, "stored_tax_gold", 0) > 0:
                rich_targets.append(b)

        key_fn = lambda b: self.distance_to(getattr(b, "center_x", self.x), getattr(b, "center_y", self.y))
        all_targets.sort(key=key_fn)
        rich_targets.sort(key=key_fn)
        return rich_targets, all_targets

    @staticmethod
    def _is_live_tax_target(building, buildings: list) -> bool:
        """WK170c: a stop is still worth walking to only while it stands.

        ``building_lifecycle`` (and ``CleanupManager``) null ``target_guild``
        when the guild is destroyed, and a queued ``guilds_to_visit`` entry can
        be destroyed before the collector gets there.
        """
        if building is None or getattr(building, "hp", 1) <= 0:
            return False
        if not hasattr(building, "collect_taxes"):
            return False
        return any(b is building for b in buildings)

    def _advance_round(self, buildings: list) -> None:
        """WK170c: move to the next standing stop, else finish the round.

        Pre-fix, a destroyed target left the collector in MOVING_TO_GUILD with
        ``target_guild=None``. ``update`` only acts on that state while a target
        is set, so the collector froze on the spot (walk pose, no rounds, no
        deposits) for the rest of the session. Now: skip dead queued stops,
        then go home if carrying gold, else back to WAITING (which re-plans).
        """
        self.path = []
        self._path_goal = None
        self._next_replan_ms = 0
        # Reorder from this stop instead of zigzagging across the castle
        # between buildings that happen to be the same distance from home.
        self.guilds_to_visit.sort(key=lambda b: self.distance_to(b.center_x, b.center_y))
        while self.guilds_to_visit:
            nxt = self.guilds_to_visit.pop(0)
            if self._is_live_tax_target(nxt, buildings):
                self.target_guild = nxt
                self.state = CollectorState.MOVING_TO_GUILD
                return
        self.target_guild = None
        self.state = CollectorState.RETURNING if self.carried_gold > 0 else CollectorState.WAITING

    def _approach(self, site, dt, world, buildings) -> bool:
        """Stay on the solved route, even when a different side becomes closer."""
        if world is None:
            return self.move_towards(site.center_x, site.center_y, dt)

        from game.sim.timebase import now_ms
        from game.systems.navigation import (
            best_adjacent_tile, compute_path_worldpoints, compute_perimeter_grid_path,
            follow_path, grid_to_world_path,
        )

        if not self.path:
            now = now_ms()
            if now < self._next_replan_ms:
                return False
            # Try the common short route first. A walkable tile can be
            # isolated. Keep a failed goal across a deferred recovery query.
            if self._path_goal is None:
                tile = best_adjacent_tile(world, buildings, site, self.x, self.y)
                if tile is not None:
                    tx, ty = ((v + 0.5) * TILE_SIZE for v in tile)
                    path = compute_path_worldpoints(
                        world, buildings, self.x, self.y, tx, ty,
                        strict_building_corners=True, nonhero_profile=True,
                    )
                    if path is None:
                        return False
                    self.path, self._path_goal = path, tile

            if not self.path and self._path_goal is not None:
                route = compute_perimeter_grid_path(world, buildings, site, self.x, self.y)
                if route is None:
                    return False
                # Only switch for a different entrance. If both solvers
                # picked the failed tile, respect the normal retry delay.
                if route and route[-1] != self._path_goal:
                    self.path = grid_to_world_path(route)
                    self._path_goal = route[-1]

            if not self.path:
                self._path_goal = None
                if self.state == CollectorState.RETURNING:
                    # Never discard the cargo or deposit from across the map.
                    self._next_replan_ms = now + 800
                else:
                    self._retry_stops[site.grid_x, site.grid_y] = now + TAX_COLLECTOR_RETRY_SEC * 1000
                    self._advance_round(buildings)
                return False
            self._next_replan_ms = now + 150

        goal = self.path[-1]
        # Keep normal corner smoothing, but walk the final few pixels to
        # the stop rather than popping the last waypoint outside pickup range.
        follow_path(self, dt, arrive_radius=0 if len(self.path) == 1 else 10,
                    world=world, buildings=buildings, validate_step=True)
        if self._path_goal is not None and self.distance_to(*goal) < 5:
            self.path = []
            self._path_goal = None
            self._next_replan_ms = 0
            return True
        return False

    def recall(self) -> bool:
        """Release stops and head home before retiring. Return True if already home."""
        if self.state == CollectorState.RETURNING:
            return False
        if not self.carried_gold and (
            self._needs_departure_repair or self.state == CollectorState.RESTING_AT_CASTLE
        ):
            return True
        self.guilds_to_visit.clear()
        self.target_guild = None
        self.path = []
        self._path_goal = None
        self._next_replan_ms = 0
        self.state = CollectorState.RETURNING
        return False

    def update(self, dt: float, buildings: list, economy, world=None, *, reserved=None, waiting=1):
        """Run one collection step, crediting the treasury only at the castle."""
        if self.state == CollectorState.RESTING_AT_CASTLE:
            self.rest_timer += dt
            if self.rest_timer >= self.rest_after_return_sec:
                self.rest_timer = 0.0
                self.state = CollectorState.WAITING
            return

        if self.state == CollectorState.WAITING:
            rich_targets, all_targets = self._sorted_tax_targets(buildings, reserved)
            if not rich_targets:
                self.time_since_last_collection += dt
                # Patrol empty buildings between payments.
                if not all_targets or self.time_since_last_collection < min(self.collection_interval, 8.0):
                    return
            # Split unclaimed stops between idle collectors in roster order.
            # Keep the full building list for navigation and obstacle checks.
            route = rich_targets or all_targets
            if waiting > 1:
                route = route[:(len(route) + waiting - 1) // waiting]
            if reserved is not None:
                reserved.update((b.grid_x, b.grid_y) for b in route)
            self.guilds_to_visit = route
            self.target_guild = self.guilds_to_visit.pop(0)
            self.state = CollectorState.MOVING_TO_GUILD
            self.time_since_last_collection = 0.0

        elif self.state == CollectorState.MOVING_TO_GUILD:
            if not self._is_live_tax_target(self.target_guild, buildings):
                # WK170c: destroyed (or cleared) stop — never idle in a walk state.
                self._advance_round(buildings)
                return
            if world is not None and self._needs_departure_repair:
                from game.systems.navigation import repair_spawn_position
                if not repair_spawn_position(self, world, buildings, self.castle):
                    return
                self._needs_departure_repair = False
            if self._approach(self.target_guild, dt, world, buildings):
                self.state = CollectorState.COLLECTING
                self.collection_timer = 0

        elif self.state == CollectorState.COLLECTING:
            self.collection_timer += dt
            
            if self.collection_timer >= self.collection_delay:
                # Collect gold from this guild
                if self._is_live_tax_target(self.target_guild, buildings):
                    gold = self.target_guild.collect_taxes()
                    self.carried_gold += gold
                    self.total_collected += gold

                # More (standing) guilds to visit? Otherwise only return to the
                # castle if we have taxes to deposit; else keep working outside.
                # WK170c: _advance_round skips stops destroyed since planning.
                self._advance_round(buildings)
        
        elif self.state == CollectorState.RETURNING:
            if self._approach(self.castle, dt, world, buildings):
                # Deposit gold to player
                deposited = self.carried_gold
                if deposited > 0:
                    economy.player_gold += deposited
                    economy.total_tax_collected += deposited
                    self.carried_gold = 0
                # Rest at castle only after returning a nice haul; otherwise go straight back out
                if deposited >= self.nice_haul_gold:
                    self.state = CollectorState.RESTING_AT_CASTLE
                    self.rest_timer = 0.0
                else:
                    self.state = CollectorState.WAITING

