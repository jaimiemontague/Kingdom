"""
Navigation helpers for entity movement around blocking tiles + buildings.

The game uses a tile grid (see `game/world.py`) but entities move in world-space.
These helpers bridge the gap by computing A* paths that avoid building footprints,
then stepping entities along those waypoints.
"""

from __future__ import annotations

import math
import os
from typing import Iterable, Optional, Tuple, List
import time
import time as _time

from config import TILE_SIZE
from game.systems.pathfinding import find_path, find_path_to_any, grid_to_world_path, blocked_tiles_for
from game.systems import perf_stats

# Mythos S5 (astar-burst-cap-tile-goals): chase goals key on the goal TILE so a
# target moving within one tile no longer invalidates the path every tick, and
# far-target replans commit longer. "0" restores pixel-keyed goals (A/B hatch).
_ASTAR_TILE_GOALS = os.environ.get("KINGDOM_ASTAR_TILE_GOALS", "1") != "0"
# Commit window for far chase targets (> _FAR_GOAL_TILES tiles away).
_FAR_GOAL_TILES = 6
_FAR_GOAL_COMMIT_MS = 1000


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


class PathfindingBudget:
    """Deterministic per-frame pathfinding budget.

    Budget is measured in A* node expansions, not wall-clock time.
    This ensures identical gameplay regardless of hardware speed.
    Wall-clock timing is still collected for perf metrics but does
    not gate whether a path request is served.

    Mythos S5 (astar-burst-cap-tile-goals): caps lowered 24->8 plans and
    24k->8k expansions per tick. The old budget legally allowed aligned replan
    bursts to pack 6-7.5ms of A* into ONE tick (the measured sim-side hitch
    signature); the deferred-return contract (compute_path_worldpoints -> None,
    callers keep their old path / direct-steer) amortizes the overflow across
    ticks. Env-overridable for A/B: KINGDOM_ASTAR_MAX_PLANS / _MAX_EXPANSIONS.
    """

    MAX_PLANS_PER_FRAME: int = _env_int("KINGDOM_ASTAR_MAX_PLANS", 8)           # was 24
    MAX_EXPANSIONS_PER_FRAME: int = _env_int("KINGDOM_ASTAR_MAX_EXPANSIONS", 8_000)  # was 24_000

    def __init__(self) -> None:
        self._frame_plans: int = 0
        self._frame_expansions: int = 0
        # Metrics only (not used for budget decisions):
        self._frame_ms_used: float = 0.0
        self._pending_queue: list = []  # [(entity_id, world, buildings, sx, sy, gx, gy)]

    def begin_frame(self) -> None:
        """Call at start of each simulation frame to reset budget."""
        self._frame_plans = 0
        self._frame_expansions = 0
        self._frame_ms_used = 0.0

    def budget_available(self) -> bool:
        """Check if there's budget remaining this frame."""
        return (
            self._frame_plans < self.MAX_PLANS_PER_FRAME
            and self._frame_expansions < self.MAX_EXPANSIONS_PER_FRAME
        )

    def record_plan(self, expansions: int, wall_ms: float = 0.0) -> None:
        """Record one completed path plan.

        Args:
            expansions: Number of A* nodes expanded (from find_path return).
            wall_ms: Wall-clock time for metrics only.
        """
        self._frame_plans += 1
        self._frame_expansions += expansions
        self._frame_ms_used += wall_ms

    def enqueue(self, entity_id, world, buildings, sx, sy, gx, gy):
        """Queue a replan request for next frame when budget is exhausted."""
        # Don't duplicate - replace existing entry for same entity
        for i, item in enumerate(self._pending_queue):
            if item[0] == entity_id:
                self._pending_queue[i] = (entity_id, world, buildings, sx, sy, gx, gy)
                return
        self._pending_queue.append((entity_id, world, buildings, sx, sy, gx, gy))

    def drain_pending(self) -> list:
        """Return and clear pending requests from last frame (to be processed this frame within budget)."""
        pending = self._pending_queue
        self._pending_queue = []
        return pending


# Global singleton
_pathfinding_budget = PathfindingBudget()


def get_pathfinding_budget() -> PathfindingBudget:
    return _pathfinding_budget


def _occupied_tiles(buildings: Iterable) -> set[tuple[int, int]]:
    return blocked_tiles_for(buildings)


def best_adjacent_tile(world, buildings: list, building, from_x: float, from_y: float) -> Optional[tuple[int, int]]:
    """
    Pick a walkable, unoccupied tile adjacent to a building footprint.
    Prefer the tile closest to the requester (from_x/from_y).
    """
    gx = getattr(building, "grid_x", None)
    gy = getattr(building, "grid_y", None)
    size = getattr(building, "size", None)
    if gx is None or gy is None or not size:
        return None

    blocked = _occupied_tiles(buildings)
    candidates: list[tuple[int, int]] = []

    # Ring around footprint (4-neighborhood around perimeter)
    for x in range(gx - 1, gx + size[0] + 1):
        candidates.append((x, gy - 1))
        candidates.append((x, gy + size[1]))
    for y in range(gy, gy + size[1]):
        candidates.append((gx - 1, y))
        candidates.append((gx + size[0], y))

    # Filter to walkable + not occupied
    filtered: list[tuple[int, int]] = []
    for cx, cy in candidates:
        if (cx, cy) in blocked:
            continue
        if not world.is_walkable(cx, cy):
            continue
        filtered.append((cx, cy))

    if not filtered:
        return None

    # Choose closest to requester in world-space
    def dist2(tile: tuple[int, int]) -> float:
        wx = tile[0] * TILE_SIZE + TILE_SIZE / 2
        wy = tile[1] * TILE_SIZE + TILE_SIZE / 2
        dx = wx - from_x
        dy = wy - from_y
        return dx * dx + dy * dy

    filtered.sort(key=dist2)
    return filtered[0]


# WK155 R3: bounded lookahead for the opted-in nonhero string-pull. Each anchor
# certifies at most this many candidate waypoints ahead, keeping the validator
# cost linear; a conservative subset of the full pull, never a permissive one.
_STRING_PULL_LOOKAHEAD = 16


def string_pull_worldpoints(world, buildings, start_xy, points):
    """Supercover string-pull for opted-in NONHERO waypoint lists only.

    Starting at the actor's actual (possibly off-center) XY, keep the farthest
    waypoint within a bounded lookahead whose whole segment passes
    ``is_legal_motion_segment`` — which walks every traversed tile and both
    orthogonal building-corner cells, so no diagonal shortcut can cross a
    footprint. Where no longer segment is certified the original waypoints are
    retained unchanged (fail-closed; the validator never authorizes a shortcut
    the planner did not already prove legal). The final waypoint is always
    preserved, so partial-prefix endpoints and goal identity survive.
    """
    if world is None or len(points) < 2:
        return points
    pulled = []
    anchor = start_xy
    index, count = 0, len(points)
    while index < count:
        chosen = None
        for probe in range(min(count - 1, index + _STRING_PULL_LOOKAHEAD), index, -1):
            if is_legal_motion_segment(world, buildings, anchor, points[probe]):
                chosen = probe
                break
        if chosen is None:
            # No longer segment certified: retain the original next waypoint.
            pulled.append(points[index])
            anchor = points[index]
            index += 1
        else:
            pulled.append(points[chosen])
            anchor = points[chosen]
            index = chosen + 1
    return pulled


def compute_path_worldpoints(
    world,
    buildings: list,
    start_x: float,
    start_y: float,
    goal_x: float,
    goal_y: float,
    *,
    strict_building_corners: bool = False,
    allow_partial: bool = False,
    nonhero_profile: bool = False,
) -> list[tuple[float, float]] | None:
    """Compute an A* path (world-space waypoints) avoiding solid buildings.

    Returns:
        list: the path, or [] when the bounded query finds no usable route.
        None: DEFERRED -- the per-frame budget is exhausted. The caller MUST
              keep its existing ``path`` and retry next frame. Do NOT treat
              None as failure and do NOT assign it to ``entity.path``.
        allow_partial: opt into a strict legal prefix on the expansion limit;
              its endpoint may precede the goal. Default callers keep full paths.
        nonhero_profile: WK155 R3 explicit nonhero opt-in (enemies/guards/
              collectors): octile heuristic with an isolated solver cache key,
              plus supercover string-pulling of the returned waypoints. The
              smoothed list is built fresh per call and never cached/shared.
              Hero/legacy callers that do not pass it are byte-identical.
    """
    budget = get_pathfinding_budget()

    # Budget exhausted -> defer (do NOT return [], which callers would assign,
    # wiping a still-valid path and looking like 'no path found').
    if not budget.budget_available():
        return None

    start = world.world_to_grid(start_x, start_y)
    goal = world.world_to_grid(goal_x, goal_y)
    limits = {}
    if allow_partial:
        # The opted-in progress query never spends beyond either existing cap.
        distance = abs(start[0] - goal[0]) + abs(start[1] - goal[1])
        limits = dict(allow_partial=True)
        max_expansions = min(8000, max(800, distance * 12),
                             budget.MAX_EXPANSIONS_PER_FRAME - budget._frame_expansions)
    else:
        max_expansions = 8000

    if nonhero_profile:
        limits["octile"] = True

    # Wall-clock timing for metrics only (does NOT gate budget)
    t0 = time.perf_counter()
    grid_path, expansions = find_path(
        world, start, goal, buildings=buildings, max_expansions=max_expansions,
        strict_building_corners=strict_building_corners, **limits,
    )
    t1 = time.perf_counter()
    wall_ms = (t1 - t0) * 1000.0

    # Record using deterministic expansion count
    budget.record_plan(expansions, wall_ms)

    # Update perf stats (observability)
    perf_stats.pathfinding.calls += 1
    perf_stats.pathfinding.total_ms += wall_ms
    perf_stats.pathfinding.total_expansions += expansions
    if not grid_path:
        perf_stats.pathfinding.failures += 1
        return []

    points = grid_to_world_path(grid_path)
    if nonhero_profile:
        points = string_pull_worldpoints(world, buildings, (start_x, start_y), points)
    return points


def trim_passed_start_waypoint(path: list, x: float, y: float) -> None:
    """Avoid walking backward to a tile center already passed during a chase."""
    if len(path) < 2:
        return
    ax, ay = path[0]
    bx, by = path[1]
    if (x - ax) * (bx - ax) + (y - ay) * (by - ay) > 0:
        path.pop(0)


def step_towards(x: float, y: float, tx: float, ty: float, speed: float, dt: float) -> tuple[float, float, bool]:
    """Move a point towards (tx, ty) at speed (px/sec), returns (x, y, reached)."""
    dx = tx - x
    dy = ty - y
    dist = math.sqrt(dx * dx + dy * dy)
    if dist < 1e-6:
        return tx, ty, True
    move_dist = speed * dt
    if move_dist >= dist:
        return tx, ty, True
    return x + (dx / dist) * move_dist, y + (dy / dist) * move_dist, False


# At most three tile checks per crossing, plus the starting tile. A normal
# simulation step crosses zero or one cell; anomalous long steps fail closed.
_SEGMENT_MAX_CROSSINGS = 128


def is_legal_motion_segment(world, buildings, start, end, *, include_buildings: bool = True) -> bool:
    """Pure bounded supercover query for the actual next step, not its far goal."""
    from game.sim.placement import is_legal_tile
    if world is None or not all(math.isfinite(value) for value in (*start, *end)):
        return False
    # Terrain-only queries must not replace the shared footprint/path cache.
    blocked = blocked_tiles_for(buildings) if include_buildings else set()
    x, y = world.world_to_grid(*start)
    gx, gy = world.world_to_grid(*end)
    if not is_legal_tile(world, blocked, (x, y)):
        return False
    dx, dy = end[0] - start[0], end[1] - start[1]
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    inf = float("inf")
    tx = (((x + (sx > 0)) * TILE_SIZE - start[0]) / dx) if dx else inf
    ty = (((y + (sy > 0)) * TILE_SIZE - start[1]) / dy) if dy else inf
    dtx = TILE_SIZE / abs(dx) if dx else inf
    dty = TILE_SIZE / abs(dy) if dy else inf
    for _ in range(_SEGMENT_MAX_CROSSINGS):
        if (x, y) == (gx, gy):
            return True
        if min(tx, ty) >= 1.0:
            # At t=1, use the endpoint's half-open tile directly. A negative
            # axis must not step past an exact boundary into an unvisited cell.
            return is_legal_tile(world, blocked, (gx, gy))
        if abs(tx - ty) <= 1e-12:
            # A diagonal may not cut either orthogonal obstacle at its corner.
            if not (is_legal_tile(world, blocked, (x + sx, y)) and
                    is_legal_tile(world, blocked, (x, y + sy))):
                return False
            x, y = x + sx, y + sy
            tx, ty = tx + dtx, ty + dty
        elif tx < ty:
            x, tx = x + sx, tx + dtx
        else:
            y, ty = y + sy, ty + dty
        if not is_legal_tile(world, blocked, (x, y)):
            return False
    return False


def follow_path(entity, dt: float, arrive_radius: float = 10.0, *,
                world=None, buildings=None, validate_step: bool = False) -> bool:
    """
    Step an entity along its `path` list of world-space waypoints.
    Returns True if the entity reached the end of the path (or has no path).
    arrive_radius: consider waypoint reached when within this many px (reduces overshoot jitter).
    validate_step: check current geometry before a coordinate write; preserve a
    corner waypoint when consuming it early would make the next segment unsafe.
    """
    path: List[Tuple[float, float]] = getattr(entity, "path", None) or []
    if not path:
        return True

    tx, ty = path[0]
    speed = getattr(entity, "speed", 1.5)
    x, y, reached = step_towards(getattr(entity, "x"), getattr(entity, "y"), tx, ty, speed, dt)
    if validate_step and not is_legal_motion_segment(world, buildings, (entity.x, entity.y), (x, y)):
        entity.path = []
        entity._path_goal = None
        return False
    entity.x = x
    entity.y = y

    if reached or (abs(entity.x - tx) + abs(entity.y - ty)) <= arrive_radius:
        if (validate_step and not reached and len(path) > 1
                and not is_legal_motion_segment(world, buildings, (x, y), path[1])):
            # Preserve the waypoint until its center when the normal early pop
            # would cut the next corner. Legal shortcuts keep legacy arithmetic.
            return False
        # Consume waypoint
        path.pop(0)
        entity.path = path

    return not bool(entity.path)


def advance_along_path_to(
    entity,
    world,
    buildings,
    goal_x: float,
    goal_y: float,
    dt: float,
    now_ms_val: int,
    *,
    validate_step: bool = False,
    allow_partial: bool = False,
    nonhero_profile: bool = False,
) -> None:
    """Replan-and-follow a path toward (goal_x, goal_y), with a direct-steer fallback.

    WK72 W2: behavior-preserving extraction of the path-follow block copy-pasted in
    ``Enemy.update`` and ``SkeletonArcher.update``. The logic is reproduced byte-for-byte
    from those sites; ``now_ms_val`` is the caller's already-computed ``now_ms()`` reading.

    Commitment: when chasing moving targets, stick to current path to avoid jitter.
    Replan only if no path, or (goal changed AND commitment window expired), and only
    once the replan throttle (``_next_replan_ms``) has elapsed. A ``None`` from
    ``compute_path_worldpoints`` means the per-frame budget is exhausted (deferred):
    keep the existing path and retry next frame. Without a usable path, take only
    a bounded, geometry-checked step toward the target. ``validate_step`` also
    checks a path candidate before committing it; existing callers default off.

    NOTE: ``game/entities/guard.py`` deliberately does NOT use this helper -- its block
    omits the ``_next_replan_ms`` throttle and follows the path unconditionally (no
    direct-steer fallback). Unifying it would change guard behavior, so it is left inline.
    """
    if not hasattr(entity, "path"):
        entity.path = []
        entity._path_goal = None
    if _ASTAR_TILE_GOALS:
        # Mythos S5: key the goal on its TILE (the same quantization Hero.update
        # already uses, hero.py:501) so a chase target moving within one tile
        # never invalidates the committed path. Pixel-keyed goals made every
        # chasing enemy replan each 500ms commit expiry (~4.3 plans/tick at the
        # swarm, aligning into 6-7.5ms single-tick A* bursts).
        goal_key = world.world_to_grid(goal_x, goal_y)
    else:
        goal_key = (int(goal_x), int(goal_y))
    path_commit = int(getattr(entity, "_path_commit_until_ms", 0) or 0)
    has_path = bool(getattr(entity, "path", None))
    # Commitment: when chasing moving targets, stick to current path to avoid jitter.
    # Replan only if no path, or (goal changed AND commitment window expired).
    want_replan = (
        (not has_path) or (getattr(entity, "_path_goal", None) != goal_key and now_ms_val >= path_commit)
    ) and now_ms_val >= int(getattr(entity, "_next_replan_ms", 0) or 0)
    if want_replan:
        # WK155 R3: the nonhero opt-in is passed only when set, so legacy/hero
        # call shapes (and their pinned kwargs) stay byte-identical.
        profile_options = {"nonhero_profile": True} if nonhero_profile else {}
        budget = get_pathfinding_budget()
        plans_before = budget._frame_plans
        expansions_before = budget._frame_expansions
        if validate_step:
            progress_options = {"allow_partial": True} if allow_partial else {}
            _new_path = compute_path_worldpoints(
                world, buildings, entity.x, entity.y, goal_x, goal_y,
                strict_building_corners=True, **progress_options, **profile_options,
            )
        else:
            _new_path = compute_path_worldpoints(world, buildings, entity.x, entity.y, goal_x, goal_y,
                                                 **profile_options)
        if nonhero_profile:
            # WK155 R3 passive ranged/nonhero plan attribution (W3-RANGED-APPROACH):
            # generic query inputs/outcome retained on the entity for offline
            # readback by the 12-owned observers. Never read by simulation
            # decisions; derived only from deterministic sim state.
            _plan_target = getattr(entity, "target", None)
            entity._nonhero_plan_attribution = {
                "now_ms": int(now_ms_val),
                "requested_goal_tile": list(world.world_to_grid(goal_x, goal_y)),
                "effective_endpoint_tile": (list(world.world_to_grid(*_new_path[-1]))
                                            if _new_path else None),
                "reason": ("deferred" if _new_path is None else
                           "failed" if not _new_path else "planned"),
                "frame_plans_spent": budget._frame_plans - plans_before,
                "frame_expansions_spent": budget._frame_expansions - expansions_before,
                "target_identity": (getattr(_plan_target, "hero_id", None)
                                    or getattr(_plan_target, "entity_id", None)),
                "state": str(getattr(getattr(entity, "state", None), "name", "")),
                "commit_until_ms": int(getattr(entity, "_path_commit_until_ms", 0) or 0),
                "next_replan_ms": int(getattr(entity, "_next_replan_ms", 0) or 0),
                "allow_partial": bool(allow_partial),
            }
        if _new_path is not None:
            entity._path_failed = not _new_path
            if allow_partial or hasattr(entity, "_path_partial"):
                from game.sim.placement import is_legal_tile
                requested_goal = world.world_to_grid(goal_x, goal_y)
                entity._path_partial = bool(
                    allow_partial and validate_step and _new_path
                    and world.world_to_grid(*_new_path[-1]) != requested_goal
                    # An invalid endpoint's existing perimeter recovery is a
                    # completed approach, not a capped progress prefix.
                    and is_legal_tile(world, blocked_tiles_for(buildings), requested_goal)
                )
                if nonhero_profile and entity._path_partial:
                    entity._nonhero_plan_attribution["reason"] = "capped_partial"
            # An off-center actor may not safely skip its starting tile center.
            # Check the whole shortcut, not just this frame's tiny first step.
            if (not validate_step or len(_new_path) < 2 or
                    is_legal_motion_segment(world, buildings, (entity.x, entity.y), _new_path[1])):
                trim_passed_start_waypoint(_new_path, entity.x, entity.y)
            entity.path = _new_path
            entity._path_goal = goal_key
            commit_ms = getattr(entity, "_path_commit_duration_ms", 500)
            if _ASTAR_TILE_GOALS:
                # Far targets (> ~6 tiles) commit longer — precision cornering
                # is irrelevant until the chaser closes in, and the longer
                # window halves steady-state replan demand at the swarm.
                _dx = float(goal_x) - float(entity.x)
                _dy = float(goal_y) - float(entity.y)
                if (_dx * _dx + _dy * _dy) > float(TILE_SIZE * _FAR_GOAL_TILES) ** 2:
                    commit_ms = max(int(commit_ms), _FAR_GOAL_COMMIT_MS)
            entity._path_commit_until_ms = now_ms_val + commit_ms
            if not entity.path:
                entity._next_replan_ms = now_ms_val + 800
            else:
                entity._next_replan_ms = now_ms_val + 150
        # else: deferred -- keep existing path, retry next frame

    if entity.path:
        if validate_step:
            candidate = step_towards(entity.x, entity.y, *entity.path[0],
                                     getattr(entity, "speed", 1.5), dt)[:2]
            if not is_legal_motion_segment(world, buildings, (entity.x, entity.y), candidate):
                # Reject before any coordinate assignment or waypoint consumption.
                # Only this unusable route is invalidated; replan timing is retained.
                entity.path = []
                entity._path_goal = None
                if hasattr(entity, "_path_partial"):
                    entity._path_partial = False
                return
        follow_path(entity, dt)
    else:
        safe_exterior_step(entity, world, buildings, (goal_x, goal_y), dt)





def _footprint(building):
    gx, gy = getattr(building, "grid_x", None), getattr(building, "grid_y", None)
    size = getattr(building, "size", None)
    return (gx, gy, *size) if gx is not None and gy is not None and size else None


def invalidate_movement_after_relocation(entity) -> None:
    """Discard stale routes only; never touch combat, targets or task state."""
    if hasattr(entity, "path"):
        entity.path = []
    if hasattr(entity, "_path_goal"):
        entity._path_goal = None
    if hasattr(entity, "_path_partial"):
        entity._path_partial = False
    for name in ("_path_commit_until_ms", "_next_replan_ms", "_path_last_replan_ms"):
        if hasattr(entity, name):
            setattr(entity, name, 0)
    if hasattr(entity, "_exterior_destination_cache"):
        entity._exterior_destination_cache = None


def resolve_spawn_position(world, buildings, building, legacy_point, *, stable_key=""):
    """Pure preflight: no slot consumption, entity construction or RNG."""
    from game.sim.placement import repair_perimeter_point
    footprint = _footprint(building)
    if world is None:
        return legacy_point
    if footprint is None:
        from game.sim.placement import is_legal_point
        return legacy_point if is_legal_point(world, blocked_tiles_for(buildings), legacy_point) else None
    return repair_perimeter_point(
        world, blocked_tiles_for(buildings), footprint, legacy_point,
        stable_key=str(stable_key), slot_counter=int(getattr(building, "_exterior_slot_counter", 0)),
    )


def commit_spawn_position(entity, building, point, legacy_point) -> None:
    repaired = point != legacy_point
    moved = (entity.x, entity.y) != point
    entity.x, entity.y = point
    if repaired:
        building._exterior_slot_counter = int(getattr(building, "_exterior_slot_counter", 0)) + 1
        invalidate_movement_after_relocation(entity)
        if moved:
            entity._relocation_seq = int(getattr(entity, "_relocation_seq", 0)) + 1


def repair_spawn_position(entity, world, buildings, building) -> bool:
    """False leaves coordinates, slot counter and route state unchanged."""
    legacy = (entity.x, entity.y)
    key = (getattr(entity, "hero_id", None) or getattr(entity, "entity_id", None)
           or getattr(entity, "giver_id", None) or type(entity).__name__)
    point = resolve_spawn_position(world, buildings, building, legacy, stable_key=key)
    if point is None:
        return False
    commit_spawn_position(entity, building, point, legacy)
    return True


def repair_exterior_destination(world, buildings, building, legacy_point, from_x, from_y):
    """Repair-only approach query. None means retry, never an unsafe center goal.

    Existing legal points cost no search. A replacement needs a bounded reachable
    route; queries do not consume spawn/exit slots or mutate any actor.
    """
    from game.sim.placement import is_legal_point
    if world is None:
        return legacy_point
    blocked = blocked_tiles_for(buildings)
    if is_legal_point(world, blocked, legacy_point):
        return legacy_point
    path = compute_perimeter_grid_path(world, buildings, building, from_x, from_y)
    if not path:
        return None
    gx, gy = path[-1]
    return gx * TILE_SIZE + TILE_SIZE / 2, gy * TILE_SIZE + TILE_SIZE / 2


def compute_perimeter_grid_path(world, buildings, building, from_x, from_y):
    """Bounded recovery to any reachable side. None defers, [] means no route."""
    from game.sim.placement import footprint_perimeter
    footprint = _footprint(building)
    if footprint is None or not all(math.isfinite(value) for value in (from_x, from_y)):
        return []
    budget = get_pathfinding_budget()
    if not budget.budget_available():
        return None
    remaining = min(1024, max(0, budget.MAX_EXPANSIONS_PER_FRAME - budget._frame_expansions))
    candidates = list(footprint_perimeter(footprint))
    candidates.sort(key=lambda tile: (tile[0] * TILE_SIZE + TILE_SIZE / 2 - from_x) ** 2
                    + (tile[1] * TILE_SIZE + TILE_SIZE / 2 - from_y) ** 2)
    path, used = find_path_to_any(
        world, world.world_to_grid(from_x, from_y), candidates,
        buildings, max_expansions=remaining,
    )
    budget.record_plan(used)
    return path


def move_exterior_towards(entity, world, buildings, point, dt, *, validate_step: bool = False) -> bool:
    """Exterior worker/departure movement without unsafe direct-failure steering."""
    if point is None:
        return False
    if world is None:
        return entity.move_towards(*point, dt)
    goal = world.world_to_grid(*point)
    if getattr(entity, "_path_goal", None) != goal:
        entity.path = []
    if not getattr(entity, "path", None) or getattr(entity, "_path_goal", None) != goal:
        from game.sim.timebase import now_ms
        now = int(now_ms())
        if now >= int(getattr(entity, "_next_exterior_replan_ms", 0)):
            if validate_step:
                new_path = compute_path_worldpoints(world, buildings, entity.x, entity.y, *point,
                                                    strict_building_corners=True)
            else:
                new_path = compute_path_worldpoints(world, buildings, entity.x, entity.y, *point)
            if new_path is not None:
                entity.path = new_path
                entity._path_goal = goal
                entity._next_exterior_replan_ms = now + 200
                if not new_path:
                    entity._exterior_destination_cache = None
    if getattr(entity, "path", None):
        follow_path(entity, dt, arrive_radius=0, world=world, buildings=buildings, validate_step=validate_step)
    return entity.distance_to(*point) < 5


def exterior_destination_for(entity, world, buildings, building, legacy_point):
    """Entity-side cached query; failed queries retry on simulation time only."""
    from game.sim.timebase import now_ms
    from game.sim.placement import is_legal_point
    if world is None:
        return legacy_point
    blocked = blocked_tiles_for(buildings)
    cached = getattr(entity, "_exterior_destination_cache", None)
    now = int(now_ms())
    if (cached and cached[0] is world and cached[1] is building
            and cached[2] == legacy_point and cached[3] is blocked):
        if cached[4] is not None and is_legal_point(world, blocked, cached[4]):
            return cached[4]
        if cached[4] is None and now < cached[5]:
            return None
    point = repair_exterior_destination(world, buildings, building, legacy_point, entity.x, entity.y)
    entity._exterior_destination_cache = (world, building, legacy_point, blocked, point, now + 250)
    return point


def safe_exterior_step(entity, world, buildings, point, dt) -> bool:
    """A failed path permits at most one checked half-tile step, never a wall jump."""
    from game.sim.placement import is_legal_point, is_legal_tile
    if world is None:
        return entity.move_towards(*point, dt)
    if dt <= 0:
        return False
    blocked = blocked_tiles_for(buildings)
    start = entity.x, entity.y
    if not is_legal_point(world, blocked, start):
        return False
    speed = min(max(0.0, float(entity.speed)), TILE_SIZE / (2 * dt))
    x, y, reached = step_towards(*start, *point, speed, dt)
    if not is_legal_point(world, blocked, (x, y)):
        return False
    sx, sy = world.world_to_grid(*start)
    gx, gy = world.world_to_grid(x, y)
    if sx != gx and sy != gy and not (
        is_legal_tile(world, blocked, (sx, gy)) and is_legal_tile(world, blocked, (gx, sy))
    ):
        return False
    entity.x, entity.y = x, y
    return reached
