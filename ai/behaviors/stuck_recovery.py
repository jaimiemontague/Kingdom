"""Stuck detection and recovery extracted from ``BasicAI``."""

from __future__ import annotations

from typing import Any

from config import TILE_SIZE
from game.entities.hero import HeroState
from game.sim.hero_guardrails_tunables import (
    STUCK_DISPLACEMENT_TILES_THRESHOLD,
    STUCK_TIME_S,
    UNSTUCK_BACKOFF_S,
    UNSTUCK_MAX_ATTEMPTS_PER_TARGET,
)
from game.sim.timebase import now_ms as sim_now_ms

from ai.behaviors.view_compat import as_ai_view


# WK170c — oscillation-aware stall detection (ranger "tweaking" on a POI).
# The WK2 detector above counts any >= 0.25-tile displacement from its anchor
# as progress. A hero whose route ENDS INSIDE a building/POI footprint (A* may
# end on a blocked goal tile, and pathfinding.py remaps an unwalkable goal to
# the first terrain-walkable tile in a ring, which can be a footprint tile)
# walks to the footprint edge, follow_path(validate_step) refuses the step and
# clears the path, the replan returns the identical route, and the hero walks
# back to its tile center: a 16 px back-and-forth at full speed, forever. Every
# swing re-armed the WK2 anchor, so it never fired (measured: 23+ s loops on
# the seed-3 soak, MOVING|explore_frontier beside a treasure-cache POI).
# Net-progress check: a MOVING hero that has not left a 1-tile circle for
# OSC_STALL_MS while its goal tile is unchanged and still > 1.5 tiles away is
# stalled. Ambient/explore trips are then ended as "arrived as close as
# possible" (goal area remembered as unreachable so pickers skip it, ambient
# trip consumed with its normal dwell + cooldowns); every other task enters the
# existing WK2 repath/nudge/reset ladder. Sim-ms only, no RNG; needs 4 s of
# no net progress, so it is inert in the 300-tick WK67 digest window.
OSC_STALL_MS = 4_000
OSC_RADIUS_TILES = 1.0
OSC_ARRIVAL_TILES = 1.5
UNREACHABLE_TTL_MS = 90_000
UNREACHABLE_RADIUS_TILES = 2
_AMBIENT_STALL_TASKS = frozenset({"explore_frontier", "patrol", "visit_poi", "journey_explore"})


def unreachable_goal_blocked(hero: Any, gx: int, gy: int, now_ms: int | None = None) -> bool:
    """True when (gx, gy) lies in a goal area this hero recently found unreachable.

    Empty (the common case, and always before any stall) -> False with no work.
    """
    memo = getattr(hero, "_unreachable_goals", None)
    if not memo:
        return False
    now = int(sim_now_ms() if now_ms is None else now_ms)
    r = UNREACHABLE_RADIUS_TILES
    for (ux, uy), until in memo.items():
        if now < until and abs(int(gx) - ux) <= r and abs(int(gy) - uy) <= r:
            return True
    return False


def _remember_unreachable(hero: Any, tile: tuple[int, int], now_ms: int) -> None:
    memo = dict(getattr(hero, "_unreachable_goals", None) or {})
    memo = {k: v for k, v in memo.items() if v > now_ms}  # prune expired
    memo[(int(tile[0]), int(tile[1]))] = int(now_ms + UNREACHABLE_TTL_MS)
    hero._unreachable_goals = memo


def _reset_osc_anchor(hero: Any) -> None:
    if getattr(hero, "_osc_anchor", None) is not None:
        hero._osc_anchor = None


def _oscillation_stalled(hero: Any, now_ms: int) -> bool:
    """Track the net-progress anchor; True once the hero is stalled (see above)."""
    tp = getattr(hero, "target_position", None)
    hx, hy = float(hero.x), float(hero.y)
    goal_tile = (int(float(tp[0]) // TILE_SIZE), int(float(tp[1]) // TILE_SIZE))
    anchor = getattr(hero, "_osc_anchor", None)
    radius_px = float(TILE_SIZE) * OSC_RADIUS_TILES
    if (
        anchor is None
        or anchor[3] != goal_tile
        or (hx - anchor[0]) ** 2 + (hy - anchor[1]) ** 2 >= radius_px * radius_px
    ):
        hero._osc_anchor = (hx, hy, int(now_ms), goal_tile)
        return False
    if int(now_ms) - int(anchor[2]) < OSC_STALL_MS:
        return False
    gx, gy = float(tp[0]) - hx, float(tp[1]) - hy
    return gx * gx + gy * gy > (float(TILE_SIZE) * OSC_ARRIVAL_TILES) ** 2


def _resolve_ambient_stall(ai: Any, hero: Any, now_ms: int) -> bool:
    """End a stalled ambient/explore trip as reached-as-close-as-possible.

    Returns False (caller falls back to the WK2 ladder) for committed work:
    bounty/quest/rescue/chain payloads and live-entity targets.
    """
    task = getattr(hero, "target", None)
    if not isinstance(task, dict) or task.get("type") not in _AMBIENT_STALL_TASKS:
        return False
    if any(str(key).startswith(("quest", "bounty", "rescue")) for key in task):
        return False
    tp = hero.target_position
    goal_tile = (int(float(tp[0]) // TILE_SIZE), int(float(tp[1]) // TILE_SIZE))
    _remember_unreachable(hero, goal_tile, now_ms)
    try:
        from ai.behaviors import daily_life

        daily_life.mark_trip_reached_unreachable(hero)
    except Exception:  # pragma: no cover - ambient layer optional in fixtures
        pass
    hero.target = None
    hero.target_position = None
    hero.path = []
    hero._path_goal = None
    hero.state = HeroState.IDLE
    hero.stuck_active = False
    hero.stuck_since_ms = None
    hero.stuck_reason = "unreachable_goal"
    hero.unreachable_resolutions = int(getattr(hero, "unreachable_resolutions", 0) or 0) + 1
    _reset_osc_anchor(hero)
    record = getattr(ai, "record_decision", None)
    if callable(record):
        try:
            record(
                hero,
                action="unreachable_goal",
                reason="Could not get any closer; moving on",
                intent=getattr(hero, "intent", "idle") or "idle",
                inputs_summary={"task": str(task.get("type")), "goal_tile": goal_tile},
                source="system",
            )
        except Exception:  # pragma: no cover - telemetry must never break movement
            pass
    return True


def _stuck_target_key(hero: Any) -> tuple[Any, ...]:
    target = getattr(hero, "target", None)
    if isinstance(target, dict) and target.get("type") == "bounty":
        return ("bounty", target.get("bounty_id"), target.get("bounty_type"))
    if isinstance(target, dict):
        return ("dict", target.get("type"))
    if target is None:
        return ("none",)
    return ("obj", target.__class__.__name__)


def _update_stuck_and_recover(ai: Any, hero: Any, view: Any) -> None:
    """
    Detect "intends to move but no progress" using sim-time and apply deterministic recovery steps.

    Locked thresholds (from PM hub wk2_r1):
    - displacement < STUCK_DISPLACEMENT_TILES_THRESHOLD tiles
    - time >= STUCK_TIME_S
    - max attempts per target = UNSTUCK_MAX_ATTEMPTS_PER_TARGET
    - backoff = UNSTUCK_BACKOFF_S
    """
    view = as_ai_view(view)
    # Ignore while inside buildings; movement is intentionally paused.
    # Clear stuck state so we don't report "stuck" while a hero is intentionally hidden/paused.
    if bool(getattr(hero, "is_inside_building", False)):
        _reset_osc_anchor(hero)
        if bool(getattr(hero, "stuck_active", False)):
            hero.stuck_active = False
            hero.stuck_since_ms = None
            hero.stuck_reason = ""
        return

    state = getattr(hero, "state", None)
    if state not in (HeroState.MOVING, HeroState.RETREATING):
        # Not intending to move => not stuck.
        _reset_osc_anchor(hero)
        if bool(getattr(hero, "stuck_active", False)):
            hero.stuck_active = False
            hero.stuck_since_ms = None
            hero.stuck_reason = ""
        return
    if not getattr(hero, "target_position", None):
        _reset_osc_anchor(hero)
        return

    now_ms = int(sim_now_ms())

    # WK170c: net-progress (oscillation) stall — see module notes above. Only
    # task-driven travel (hero.target set) is checked; a bare scripted
    # target_position with no task keeps the exact legacy WK2 behaviour (the
    # WK66 fog-digest scenario pins one such scripted walk).
    osc_stalled = False
    if getattr(hero, "target", None) is not None:
        osc_stalled = _oscillation_stalled(hero, now_ms)
    else:
        _reset_osc_anchor(hero)
    if osc_stalled:
        if _resolve_ambient_stall(ai, hero, now_ms):
            return
        # Committed work: let the WK2 ladder run now instead of being re-armed
        # by every swing of the oscillation.
        anchor = getattr(hero, "_osc_anchor", None)
        if anchor is not None:
            hero.last_progress_ms = min(int(getattr(hero, "last_progress_ms", now_ms)), int(anchor[2]))

    # Initialize progress fields if missing.
    if not hasattr(hero, "last_progress_ms"):
        hero.last_progress_ms = now_ms
    if not hasattr(hero, "last_progress_pos"):
        hero.last_progress_pos = (float(getattr(hero, "x", 0.0)), float(getattr(hero, "y", 0.0)))

    last_px, last_py = getattr(hero, "last_progress_pos", (float(hero.x), float(hero.y)))
    dx = float(hero.x) - float(last_px)
    dy = float(hero.y) - float(last_py)
    dist_px = (dx * dx + dy * dy) ** 0.5

    displacement_thresh_px = float(TILE_SIZE) * float(STUCK_DISPLACEMENT_TILES_THRESHOLD)
    if dist_px >= displacement_thresh_px and not osc_stalled:
        hero.last_progress_ms = now_ms
        hero.last_progress_pos = (float(hero.x), float(hero.y))
        hero.stuck_active = False
        hero.stuck_since_ms = None
        hero.stuck_reason = ""
        hero._unstuck_attempts_for_target = 0
        hero._unstuck_target_key = None
        return

    if now_ms - int(getattr(hero, "last_progress_ms", now_ms)) < int(float(STUCK_TIME_S) * 1000.0):
        return

    # Mark stuck (contract fields).
    if not bool(getattr(hero, "stuck_active", False)):
        hero.stuck_active = True
        hero.stuck_since_ms = int(getattr(hero, "last_progress_ms", now_ms))
        hero.stuck_reason = "no_progress"

    # Backoff between attempts.
    last_attempt_ms = int(getattr(hero, "_last_unstuck_attempt_ms", 0) or 0)
    if now_ms - last_attempt_ms < int(float(UNSTUCK_BACKOFF_S) * 1000.0):
        return

    key = _stuck_target_key(hero)
    if getattr(hero, "_unstuck_target_key", None) != key:
        hero._unstuck_target_key = key
        hero._unstuck_attempts_for_target = 0

    attempt_idx = int(getattr(hero, "_unstuck_attempts_for_target", 0) or 0)
    if attempt_idx >= int(UNSTUCK_MAX_ATTEMPTS_PER_TARGET):
        # Fallback: drop target and return to idle patrol.
        hero.stuck_reason = "fallback_idle"
        hero.target = None
        hero.target_position = None
        hero.path = []
        hero._path_goal = None
        hero.state = HeroState.IDLE
        hero.stuck_active = False
        hero.stuck_since_ms = None
        return

    world = view.world
    buildings = view.buildings

    if attempt_idx == 0:
        # Step 1: force replanning.
        hero.stuck_reason = "repath"
        hero.path = []
        hero._path_goal = None
    elif attempt_idx == 1:
        # Step 2: nudge to an adjacent walkable tile (deterministic order).
        hero.stuck_reason = "nudge_adjacent"
        if world:
            gx, gy = world.world_to_grid(hero.x, hero.y)
            candidates = [(gx + 1, gy), (gx - 1, gy), (gx, gy + 1), (gx, gy - 1)]

            blocked = set()
            for building in buildings or []:
                if getattr(building, "hp", 1) <= 0:
                    continue
                if (
                    getattr(building, "building_type", "") != "castle"
                    and getattr(building, "is_constructed", True) is False
                ):
                    continue
                bgx = getattr(building, "grid_x", None)
                bgy = getattr(building, "grid_y", None)
                size = getattr(building, "size", None)
                if bgx is None or bgy is None or not size:
                    continue
                for dx0 in range(size[0]):
                    for dy0 in range(size[1]):
                        blocked.add((bgx + dx0, bgy + dy0))

            for cx, cy in candidates:
                if (cx, cy) in blocked:
                    continue
                if not world.is_walkable(cx, cy):
                    continue
                hero.target_position = (
                    cx * TILE_SIZE + TILE_SIZE / 2,
                    cy * TILE_SIZE + TILE_SIZE / 2,
                )
                hero.state = HeroState.MOVING
                break
    else:
        # Step 3: reset goal to an easy patrol objective.
        hero.stuck_reason = "reset_goal"
        hero.target = {"type": "patrol"}
        zone_x, zone_y = ai.exploration_behavior.assign_patrol_zone(ai, hero, view)
        hero.target_position = (zone_x, zone_y)
        hero.state = HeroState.MOVING

    hero._unstuck_attempts_for_target = attempt_idx + 1
    hero._last_unstuck_attempt_ms = now_ms
    hero.unstuck_attempts = int(getattr(hero, "unstuck_attempts", 0) or 0) + 1
