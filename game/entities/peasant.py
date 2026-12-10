"""
Peasant worker unit.

Peasants spawn from the castle and:
1) Build newly placed (unconstructed) buildings.
2) Repair damaged buildings (lowest % HP first).
3) If nothing to do, move inside the castle for protection.

Peasants are attackable and can die.
"""

import math
from enum import Enum, auto
from config import TILE_SIZE
from game.sim.motion_presentation import mark_motion_transfer

# Monotonic entity ID allocation (deterministic: follows spawn order).
_next_peasant_id = 0


def _allocate_peasant_id() -> str:
    global _next_peasant_id
    _next_peasant_id += 1
    return f"p{_next_peasant_id:08d}"


class PeasantState(Enum):
    IN_CASTLE = auto()
    MOVING = auto()
    WORKING = auto()
    DEAD = auto()
    # WK170c: standing at the idle spot outside the castle. Pre-fix an idle
    # peasant stayed in MOVING forever (walk clip / "Walking" label at rest).
    IDLE = auto()


# WK170c villager walk-in-place fix.
# Every legacy idle offset (<= 0.9 tile from the castle center) lies INSIDE the
# 3x3 castle footprint, so exterior_destination_for repaired all of them to the
# same "nearest perimeter tile" -> idle peasants shared one spot and crowd
# separation (16 px) pushed them apart while both walked back to it every tick:
# continuous sim-real back-and-forth ("walking in place"). The same tug-of-war
# happened at shared work spots, flipping WORKING<->MOVING. Idle spots are now
# per-slot tiles just outside the footprint, a peasant settles (IDLE) once
# there, and work starts from wherever the peasant first stands within reach.
_IDLE_RING_GAP_TILES = 0.5           # idle spot: footprint edge + this (tile centers)
_IDLE_ARRIVE_PX = 6.0                # settle when this close to the idle spot
_IDLE_SETTLED_DRIFT_PX = TILE_SIZE * 0.6   # settled peasants tolerate nudges up to this
_WORK_REACH_HYSTERESIS_PX = TILE_SIZE * 0.5  # extra reach while already WORKING


class Peasant:
    _spawn_counter = 0
    _idle_offsets = [
        (TILE_SIZE * 0.9, 0.0),
        (-TILE_SIZE * 0.9, 0.0),
        (0.0, TILE_SIZE * 0.9),
        (0.0, -TILE_SIZE * 0.9),
        (TILE_SIZE * 0.7, TILE_SIZE * 0.7),
        (-TILE_SIZE * 0.7, TILE_SIZE * 0.7),
        (TILE_SIZE * 0.7, -TILE_SIZE * 0.7),
        (-TILE_SIZE * 0.7, -TILE_SIZE * 0.7),
    ]

    def __init__(self, x: float, y: float):
        self.entity_id: str = _allocate_peasant_id()
        self.x = x
        self.y = y

        self.max_hp = 40
        self.hp = self.max_hp
        self.speed = 96.0  # px/sec (baked: old 1.6 * 60)
        self.size = 14

        self.state = PeasantState.MOVING
        self.target_building = None
        self.target_position = None
        self.is_inside_castle = False

        self.color = (200, 180, 120)

        # Deterministic idle slot so multiple peasants don't overlap.
        slot = Peasant._spawn_counter % len(Peasant._idle_offsets)
        Peasant._spawn_counter += 1
        self._idle_offset = Peasant._idle_offsets[slot]
        self._idle_outside = False
        self._refuge_route = None
        self._work_site = None  # WK170c: site of the current WORKING spell (reach hysteresis)
        self._render_anim_trigger: str | None = None
        self._anim_trigger_seq: int = 0  # WK66 Move 1a: monotonic one-shot trigger counter

    @property
    def is_alive(self) -> bool:
        return self.hp > 0

    @property
    def health_percent(self) -> float:
        return self.hp / self.max_hp if self.max_hp else 0.0

    @property
    def render_state(self) -> "Peasant":
        """Render accessor used by render-side systems."""
        return self

    def distance_to(self, x: float, y: float) -> float:
        return math.sqrt((self.x - x) ** 2 + (self.y - y) ** 2)

    def take_damage(self, amount: int) -> bool:
        self.hp = max(0, self.hp - amount)
        if self.hp <= 0:
            self.state = PeasantState.DEAD
            self._queue_render_animation("dead")
            return True
        self._queue_render_animation("hurt")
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
            if move_dist >= dist:
                self.x = target_x
                self.y = target_y
                return True
            else:
                self.x += (dx / dist) * move_dist
                self.y += (dy / dist) * move_dist
        return False

    def _adjacent_to_building(self, building, slack_px: float = 0.0) -> bool:
        # Keep old work reach, adding reachable exterior edges for wider footprints.
        # WK170c: ``slack_px`` widens both reach tests (hysteresis while WORKING).
        size = getattr(building, "size", None)
        if size and getattr(self, "_exterior_work_required", False):
            gx, gy = self.x // TILE_SIZE, self.y // TILE_SIZE
            if building.grid_x <= gx < building.grid_x + size[0] and building.grid_y <= gy < building.grid_y + size[1]:
                return False
        if self.distance_to(building.center_x, building.center_y) <= TILE_SIZE * 1.5 + slack_px:
            return True
        if not size or (max(size) <= 2 and not getattr(self, "_exterior_work_required", False)):
            return False
        left, top = building.grid_x * TILE_SIZE, building.grid_y * TILE_SIZE
        right, bottom = left + size[0] * TILE_SIZE, top + size[1] * TILE_SIZE
        dx = max(left - self.x, 0, self.x - right)
        dy = max(top - self.y, 0, self.y - bottom)
        return dx * dx + dy * dy <= (TILE_SIZE * 0.75 + slack_px) ** 2

    def _in_work_reach(self, building) -> bool:
        """WK170c: start work where the peasant first stands in reach; once
        WORKING on this site, tolerate crowd-separation nudges (hysteresis)
        instead of walking back to the shared exact spot every tick."""
        if building is None:
            return False
        working_here = self.state == PeasantState.WORKING and getattr(self, "_work_site", None) is building
        return self._adjacent_to_building(building, _WORK_REACH_HYSTERESIS_PX if working_here else 0.0)

    def _idle_spot(self, castle) -> tuple[float, float]:
        """WK170c: this peasant's idle tile just outside the castle footprint.

        The legacy slot offset only picks a direction (8 compass slots); the
        spot sits _IDLE_RING_GAP_TILES beyond the footprint edge on each
        nonzero axis, i.e. a distinct tile center per slot for odd-sized
        castles. Illegal spots are still repaired by exterior_destination_for.
        """
        ox, oy = self._idle_offset
        size = getattr(castle, "size", None) or (3, 3)
        half_w = float(size[0]) * TILE_SIZE / 2.0
        half_h = float(size[1]) * TILE_SIZE / 2.0
        gap = TILE_SIZE * _IDLE_RING_GAP_TILES
        sx = (ox > 0) - (ox < 0)
        sy = (oy > 0) - (oy < 0)
        return (castle.center_x + sx * (half_w + gap), castle.center_y + sy * (half_h + gap))

    def _eligible_regular_build_candidate(self, b) -> bool:
        """Player-placed scaffolding: unconstructed HP>0 sites regular peasants may work."""
        return (
            getattr(b, "is_constructed", True) is False
            and getattr(b, "hp", 0) > 0
            and not getattr(b, "requires_builder_peasant", False)  # WK43: neutral plots are builder-only
        )

    def _leave_castle(self, world, buildings, castle) -> bool:
        was_inside = self.is_inside_castle
        if world is not None:
            from game.systems.navigation import repair_spawn_position
            if not repair_spawn_position(self, world, buildings, castle):
                return False
        self.is_inside_castle = False
        self._refuge_route = None
        self.state = PeasantState.MOVING
        if was_inside:
            mark_motion_transfer(self)
        return True

    def _move_to_refuge(self, castle, world, buildings, dt) -> bool:
        from game.sim.timebase import now_ms
        from game.systems.navigation import is_legal_motion_segment, step_towards, move_exterior_towards
        # Only the intended live home is an interior destination. All other
        # footprints and terrain remain obstacles throughout this trip.
        obstacles = [b for b in buildings if b is not castle or getattr(castle, "hp", 0) <= 0]
        goal = (castle.center_x, castle.center_y)
        now = int(now_ms())
        key = (world, castle, int(getattr(self, "_relocation_seq", 0)))
        old = self._refuge_route
        if old is not None and (old[:3] != key or now < old[3]):
            self._refuge_route = None
            self.path = []
            self._path_goal = None
            self._next_exterior_replan_ms = 0
        if self._refuge_route is None:
            point = goal if self.distance_to(*goal) < 3 else step_towards(self.x, self.y, *goal, self.speed, dt)[:2]
            if is_legal_motion_segment(world, obstacles, (self.x, self.y), point):
                return self.move_towards(*goal, dt)
            self.path = []
            self._path_goal = None
        self._refuge_route = (*key, now)
        return move_exterior_towards(self, world, obstacles, goal, dt, validate_step=True)

    def _pick_build_target(self, buildings: list):
        """Pick an unconstructed site for regular peasants.

        Must not abandon an in-progress scaffold as soon as `construction_started` flips True:
        any *other* fresh foundation would previously sort ahead and pull workers toward a new
        corner site (often read as marching to origin). Prefer the current sticky target when
        still valid, then prioritize sites already being built, then oldest placement.
        """
        candidates = [b for b in buildings if self._eligible_regular_build_candidate(b)]
        if not candidates:
            return None
        sticky = self.target_building
        if sticky is not None:
            for b in candidates:
                if b is sticky:
                    return sticky
        candidates.sort(
            key=lambda b: (
                0 if getattr(b, "construction_started", False) else 1,
                getattr(b, "placed_time_ms", 0),
            )
        )
        return candidates[0]

    def _pick_repair_target(self, buildings: list):
        # Priority 2: repair constructed buildings that are damaged (lowest % HP first)
        candidates = [
            b
            for b in buildings
            if getattr(b, "is_constructed", True) is True and b.hp > 0 and b.hp < b.max_hp
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda b: (b.hp / b.max_hp))
        return candidates[0]

    def update(self, dt: float, game_state: dict):
        if not self.is_alive:
            return

        castle = game_state.get("castle")
        buildings = game_state.get("buildings", [])
        world = game_state.get("world")
        self._exterior_work_required = world is not None
        speed_mult = 1.0

        # Decide what to do each tick (simple, responsive)
        # Priority 1: repair castle if damaged
        castle_repair = castle if (castle and castle.hp > 0 and castle.hp < castle.max_hp) else None
        build_target = None if castle_repair else self._pick_build_target(buildings)
        repair_target = None
        if not castle_repair and not build_target:
            repair_target = self._pick_repair_target(buildings)

        # If something needs work, leave the castle immediately.
        if (castle_repair or build_target or repair_target) and self.is_inside_castle:
            if not self._leave_castle(world, buildings, castle):
                return

        if castle_repair:
            self.target_building = castle_repair
            self.target_position = (castle_repair.center_x, castle_repair.center_y)
            self._idle_outside = False
        elif build_target:
            self.target_building = build_target
            tx, ty = build_target.center_x, build_target.center_y
            self.target_position = (tx, ty)
            self._idle_outside = False
        elif repair_target:
            self.target_building = repair_target
            tx, ty = repair_target.center_x, repair_target.center_y
            self.target_position = (tx, ty)
            self._idle_outside = False
        else:
            # Priority 4: idle near the castle unless it's under attack.
            self.target_building = None
            if castle:
                if getattr(castle, "is_under_attack", False):
                    self._idle_outside = False
                    self.target_position = (castle.center_x, castle.center_y)
                else:
                    if self.is_inside_castle and not self._leave_castle(world, buildings, castle):
                        return
                    self._idle_outside = True
                    self.target_position = self._idle_spot(castle)
            else:
                self.target_position = None
                self._idle_outside = False


        # Keep deliberate castle refuge; repair exterior work/idle points only.
        if world is not None and self.target_position and (self.target_building or self._idle_outside):
            from game.systems.navigation import exterior_destination_for
            site = self.target_building or castle
            self.target_position = exterior_destination_for(
                self, world, buildings, site, self.target_position,
            )

        # If no target position, idle
        if not self.target_position:
            self.state = PeasantState.IN_CASTLE if self.is_inside_castle else PeasantState.IDLE
            return

        # WK170c: already within reach of the work site -> work from here; do
        # not keep walking to the (often shared) exact exterior spot.
        if self.target_building is not None and self._in_work_reach(self.target_building):
            self._refuge_route = None
            self.path = []
            self._do_work(speed_mult, dt)
            return

        # WK170c: settled at the idle spot -> stand (IDLE), tolerating small
        # crowd-separation nudges instead of walking back every tick.
        if self._idle_outside and self.target_building is None:
            d_idle = self.distance_to(self.target_position[0], self.target_position[1])
            if d_idle <= _IDLE_ARRIVE_PX or (
                self.state == PeasantState.IDLE and d_idle <= _IDLE_SETTLED_DRIFT_PX
            ):
                self._refuge_route = None
                self.path = []
                self.state = PeasantState.IDLE
                return

        # Move toward target
        if world is not None and (self.target_building or self._idle_outside):
            from game.systems.navigation import move_exterior_towards
            self._refuge_route = None
            reached = move_exterior_towards(self, world, buildings, self.target_position, dt, validate_step=True)
        elif world is not None and castle:
            reached = self._move_to_refuge(castle, world, buildings, dt)
        else:
            reached = self.move_towards(self.target_position[0], self.target_position[1], dt)

        # Handle inside-castle behavior
        if castle and self.target_building is None and not self._idle_outside:
            if reached or self.distance_to(castle.center_x, castle.center_y) < TILE_SIZE * 1.5:
                if world is not None:
                    from game.systems.navigation import is_legal_motion_segment
                    obstacles = [b for b in buildings if b is not castle or getattr(castle, "hp", 0) <= 0]
                    if not is_legal_motion_segment(world, obstacles, (self.x, self.y), (castle.center_x, castle.center_y)):
                        self.state = PeasantState.MOVING
                        return
                self._refuge_route = None
                motion_before = (self.x, self.y, self.is_inside_castle)
                self.is_inside_castle = True
                self.state = PeasantState.IN_CASTLE
                self.x = castle.center_x
                self.y = castle.center_y
                if motion_before != (self.x, self.y, self.is_inside_castle):
                    mark_motion_transfer(self)
                return

        # Work on building if adjacent
        if self.target_building and self._in_work_reach(self.target_building):
            self._do_work(speed_mult, dt)
            return

        if self._idle_outside and self.target_building is None and reached:
            self.state = PeasantState.IDLE  # WK170c: arrived at the idle spot
            return
        self.state = PeasantState.MOVING

    def _do_work(self, speed_mult: float, dt: float) -> None:
        """Build/repair the current target (body unchanged; WK170c extraction)."""
        self.state = PeasantState.WORKING
        self._work_site = self.target_building
        # Become targetable as soon as we begin building.
        if hasattr(self.target_building, "start_construction"):
            self.target_building.start_construction()
        if hasattr(self.target_building, "apply_work"):
            # Construction is fast (10x) to support rapid iteration; repairs remain at the base rate.
            is_constructed = getattr(self.target_building, "is_constructed", True)
            rate = (0.10 if not is_constructed else 0.01) * speed_mult
            done = self.target_building.apply_work(dt, percent_per_sec=rate)
            if done:
                self.target_building = None

    def _queue_render_animation(self, name: str) -> None:
        self._render_anim_trigger = str(name)
        # WK66 Move 1a: sim-owned monotonic counter (see Hero._queue_render_animation).
        self._anim_trigger_seq = int(getattr(self, "_anim_trigger_seq", 0)) + 1


