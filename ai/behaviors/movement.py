"""Shared hero movement-routing helpers extracted from ``BasicAI`` behaviors.

WK74 Round C-2b: the "route hero to a building" block (best_adjacent_tile ->
set target_position to the adjacent-tile center, else the building center) was
copy-pasted across exploration/shopping/hunger/basic_ai. ``route_to_building``
is the single canonical implementation (verbatim from the marketplace block in
``exploration.handle_idle``); every byte-identical site calls it instead.

WK83 Round D-3: the global MOVING-state dispatcher ``handle_moving`` (the
per-frame router that drives bounty claim/abandon, arrival dispatch, chase
zone-limiting, and enter-FIGHTING) moved here VERBATIM from
``ai/behaviors/bounty_pursuit.py``. It is not bounty code -- it is the
MOVING-state behavior that the 300-tick AI-decision digest hashes.
``bounty_pursuit.handle_moving`` is now a 1-line delegating shim so
``basic_ai``'s ``self.bounty_behavior.handle_moving(self, hero, view)`` caller is
unchanged. The two bounty_pursuit helpers it calls
(``_seed_direct_prompt_explore_bearing`` / ``_resolve_bounty_from_target``) are
imported LAZILY inside the function (``from ai.behaviors import bounty_pursuit``)
to avoid a module-load cycle (the shim imports movement lazily too).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from config import TILE_SIZE
from game.entities.enemy import footprint_edge_distance
from game.entities.hero import HeroState
from game.sim.timebase import now_ms as sim_now_ms
from game.sim.placement import is_legal_point
from game.systems.navigation import (
    best_adjacent_tile, invalidate_movement_after_relocation,
    repair_exterior_destination,
)
from game.systems.pathfinding import blocked_tiles_for

from ai.behaviors.view_compat import as_ai_view
from ai.behaviors.targeting import release_cross_layer_target, same_layer


_UNBOUND_ROUTE_TASK = object()
_EXTERIOR_RETRY_MS = 250  # Same sim-time retry cadence as building exits.
_AMBIENT_DEFENSE_TASKS = frozenset({"patrol", "explore_frontier", "journey_explore", "visit_poi"})
# WK165 (audit P1-8): how long after a LANDED hit a quest-chain visit_poi leg
# stays reflex-eligible (sim-ms). Chain legs are otherwise protected travel.
_CHAIN_LEG_HIT_WINDOW_MS = 4_000


def _active_exterior_actor(actor: Any) -> bool:
    return bool(getattr(actor, "is_alive", False)) and not any(
        getattr(actor, flag, False) for flag in ("is_captured", "is_inside_building", "is_inside_castle")
    )


def _reflex_enemy_valid(hero: Any, enemy: Any, view: Any) -> bool:
    return (getattr(enemy, "enemy_type", None) is not None
            and _active_exterior_actor(enemy) and same_layer(hero, enemy)
            and any(candidate is enemy for candidate in view.enemies))


def release_invalid_ambient_defense_target(hero: Any, view: Any) -> None:
    """Resume only the ambient trip interrupted by this reflex's vanished target."""
    target = getattr(hero, "_ambient_defense_target", None)
    if target is None:
        return
    still_ours = (hero.target is target and hero.state in (HeroState.MOVING, HeroState.FIGHTING)
                  and _active_exterior_actor(hero))
    if still_ours and _reflex_enemy_valid(hero, target, view):
        return
    resume = getattr(hero, "_ambient_defense_resume", None)
    hero._ambient_defense_target = None
    hero._ambient_defense_resume = None
    if still_ours and resume is not None:
        if int(getattr(hero, "layer", 0)) == resume[2]:
            hero.target, hero.target_position = resume[:2]
        else:
            # A layer transition must not revive an old surface destination.
            hero.target, hero.target_position = None, None
        hero._target_commit_until_ms = 0
        invalidate_movement_after_relocation(hero)
        hero.state = HeroState.MOVING if hero.target_position is not None else HeroState.IDLE


def _chain_leg_under_landed_attack(hero: Any, task: dict) -> bool:
    """WK165 (audit P1-8): True while this quest-chain leg is taking real hits.

    Pure deterministic reads/writes on hero-private fields, no RNG: the leg's
    (chain_id, phase_id) keys an HP watch; any HP DROP observed while the key
    matches counts as a landed attack and opens a short reflex window
    (``_CHAIN_LEG_HIT_WINDOW_MS``). A new leg (or chain phase) resets the
    watch. Inert unless the hero carries a quest_chain task (never true in the
    WK67 digest scenario — no chains exist there).
    """
    key = (str(task.get("quest_chain_id") or ""), str(task.get("quest_chain_phase_id") or ""))
    try:
        hp = int(getattr(hero, "hp", 0) or 0)
    except (TypeError, ValueError):
        hp = 0
    watch = getattr(hero, "_chain_leg_hp_watch", None)
    if not (isinstance(watch, tuple) and len(watch) == 2 and watch[0] == key):
        hero._chain_leg_hp_watch = (key, hp)
        hero._chain_leg_hit_ms = 0
        return False
    last_hp = int(watch[1])
    hero._chain_leg_hp_watch = (key, hp)
    now = int(sim_now_ms())
    if hp < last_hp:
        hero._chain_leg_hit_ms = now
        return True
    hit_ms = int(getattr(hero, "_chain_leg_hit_ms", 0) or 0)
    return hit_ms > 0 and (now - hit_ms) <= _CHAIN_LEG_HIT_WINDOW_MS


def _try_ambient_self_defense(ai: Any, hero: Any, view: Any) -> bool:
    """Interrupt ordinary travel for a local enemy or an ally's actual fight."""
    if hero.state != HeroState.MOVING or not _active_exterior_actor(hero):
        return False
    task = hero.target
    if not isinstance(task, dict) or task.get("type") not in _AMBIENT_DEFENSE_TASKS:
        return False
    # Herald quests share these untagged movement primitives. Protect only the
    # exact producer task while its published active quest belongs to this hero;
    # an old assignment must not shield a later unrelated ambient trip.
    accepted_trip = getattr(hero, "_accepted_quest_trip", None)
    if accepted_trip is not None:
        quest_id, quest_task = accepted_trip
        if task is quest_task and any(
            getattr(quest, "quest_id", None) == quest_id
            and getattr(quest, "accepted_by", None) == str(getattr(hero, "hero_id", ""))
            for quest in view.quests
        ):
            return False
        hero._accepted_quest_trip = None
    # POI travel also carries player quest-chain/rescue commitments. These are
    # not discretionary scouting, even though they share a movement primitive.
    # WK165 (audit P1-8): quest-CHAIN visit_poi legs lose the blanket exemption
    # — heroes no longer stroll through goblins while "on a quest". A chain leg
    # honors the reflex ONLY under LANDED attacks (HP actually dropping), with
    # direct threats <= 2.5 tiles; no ally-assist detours; below the survival
    # floor the leg breaks into retreat_to_heal instead of engaging. The leg
    # itself resumes through the existing _ambient_defense_resume machinery.
    # Bounty/rescue/simple-quest commitments keep the wk154 protection intact.
    chain_leg = "quest_chain_id" in task
    if chain_leg:
        if not _chain_leg_under_landed_attack(hero, task):
            return False
    elif any(key.startswith(("quest", "bounty", "rescue")) for key in task):
        return False
    nearby = [enemy for enemy in view.enemies
              if getattr(enemy, "enemy_type", None) is not None
              and _active_exterior_actor(enemy) and same_layer(hero, enemy)
              and hero.distance_to(enemy.x, enemy.y) <= TILE_SIZE * 2.5]
    target = min(nearby, key=lambda e: hero.distance_to(e.x, e.y), default=None)
    reason = "nearby enemy during ambient travel"
    if target is None:
        if chain_leg:
            return False  # chain heroes defend themselves; no assist detours
        allies = [ally for ally in view.heroes
                  if ally is not hero and _active_exterior_actor(ally)
                  and ally.state == HeroState.FIGHTING and same_layer(hero, ally)
                  and hero.distance_to(ally.x, ally.y) <= TILE_SIZE * 6
                  and _reflex_enemy_valid(hero, getattr(ally, "target", None), view)
                  and ally.distance_to(ally.target.x, ally.target.y) <= ally.attack_range]
        ally = min(allies, key=lambda a: hero.distance_to(a.x, a.y), default=None)
        if ally is None:
            return False
        target = ally.target
        reason = "nearby ally in active combat"
    elif chain_leg:
        reason = "landed attack during quest-chain travel"
        # WK165 (audit P1-8): retreat_to_heal stays reachable MID-LEG — below
        # the quest-chain survival floor (same gate the QUEST_CHAIN moment
        # uses) the hero breaks off to heal instead of engaging. Lazy import:
        # decision_moments reaches this module via ai.behaviors.shopping.
        from ai.decision_moments import _quest_chain_forced_retreat
        if _quest_chain_forced_retreat(
            hero, {"enemies": view.enemies, "buildings": view.buildings}
        ):
            from ai.behaviors.defense import start_retreat
            hero._ambient_defense_target = None
            hero._ambient_defense_resume = None
            ai.set_intent(hero, "returning_to_safety")
            ai.record_decision(
                hero, action="retreat_to_heal",
                reason="chain leg under landed attack below survival floor",
                intent="returning_to_safety", source="system",
                inputs_summary={"chain_id": str(task.get("quest_chain_id") or "")},
            )
            start_retreat(ai, hero, view)
            return True
    # Reuse the combat commitment/transition; only CombatSystem applies hits.
    from ai.behaviors.defense import engage
    hero._ambient_defense_resume = (task, hero.target_position, int(getattr(hero, "layer", 0)))
    hero._ambient_defense_target = target
    in_range = hero.distance_to(target.x, target.y) <= hero.attack_range
    engage(hero, target, int(sim_now_ms()), set_fighting=in_range, set_position=not in_range)
    ai.set_intent(hero, "engaging_enemy")
    ai.record_decision(hero, action="engage_enemy", reason=reason, intent="engaging_enemy",
                       source="system", inputs_summary={"enemy_id": getattr(target, "entity_id", "")})
    return True


@dataclass
class _ExteriorRoute:
    building: Any
    legacy: tuple
    point: tuple | None
    blocked: Any
    world_token: Any
    layer: int
    mode: str
    next_retry_ms: int
    task: Any
    task_snapshot: dict | None


def _world_token(world: Any) -> Any:
    # WorldView is rebuilt every tick; its public visibility grid is stable.
    return getattr(world, "visibility", world)


def _clear_exterior_route(hero: Any) -> None:
    if getattr(hero, "_ai_exterior_route", None) is not None:
        hero._ai_exterior_route = None


def _surface_route_active(hero: Any, world: Any, buildings: Any, route: _ExteriorRoute) -> bool:
    return (
        world is not None and route.world_token is _world_token(world)
        and getattr(hero, "layer", 0) == route.layer == 0
        and not any(getattr(hero, name, False) for name in (
            "is_captured", "is_inside_building", "is_inside_castle",
        ))
        and any(building is route.building for building in buildings)
        and getattr(route.building, "hp", 1) > 0
        and hero.target_position == route.point
    )


def exterior_destination(hero: Any, world: Any, buildings: Any, building: Any,
                         legacy: tuple, *, mode: str) -> tuple | None:
    """Resolve only illegal exterior goals; cache repairs and bounded retries."""
    if world is None or getattr(hero, "layer", 0) != 0:
        _clear_exterior_route(hero)
        return legacy
    if any(getattr(hero, name, False) for name in (
        "is_captured", "is_inside_building", "is_inside_castle",
    )):
        _clear_exterior_route(hero)
        return None
    blocked = blocked_tiles_for(buildings)
    if is_legal_point(world, blocked, legacy):
        _clear_exterior_route(hero)
        return legacy  # Preserve exact legal pixels and every existing path field.
    route = getattr(hero, "_ai_exterior_route", None)
    now = int(sim_now_ms())
    same_route = (
        route is not None and route.building is building and route.legacy == legacy
        and route.mode == mode and _surface_route_active(hero, world, buildings, route)
    )
    if same_route and mode != "approach":
        # Defense republishes its equivalent task dict on every priority pass.
        route.task = getattr(hero, "target", None)
        route.task_snapshot = dict(route.task) if isinstance(route.task, dict) else None
    if same_route and route.blocked is blocked:
        if (route.point is not None and is_legal_point(world, blocked, route.point)
                and (not getattr(hero, "_path_failed", False) or now < route.next_retry_ms)):
            return route.point
        if route.point is None and now < route.next_retry_ms:
            return None
    point = repair_exterior_destination(world, buildings, building, legacy, hero.x, hero.y)
    if hero.target_position != point or (point is None and getattr(hero, "path", None)):
        invalidate_movement_after_relocation(hero)
    target = getattr(hero, "target", None)
    task = route.task if same_route else (_UNBOUND_ROUTE_TASK if mode == "approach" else target)
    snapshot = route.task_snapshot if same_route else (dict(target) if isinstance(target, dict) else None)
    hero._ai_exterior_route = _ExteriorRoute(
        building, legacy, point, blocked, _world_token(world), getattr(hero, "layer", 0),
        mode, now + _EXTERIOR_RETRY_MS, task, snapshot,
    )
    return point


def repaired_destination_reached(hero: Any, world: Any, buildings: Any,
                                 building: Any, legacy: tuple, *, mode: str) -> bool:
    """Extend arrival only to the verified repair for this selected building."""
    route = getattr(hero, "_ai_exterior_route", None)
    if (route is None or route.building is not building or route.legacy != legacy
            or route.mode != mode or route.point is None or route.point == legacy
            or not _surface_route_active(hero, world, buildings, route)):
        return False
    blocked = blocked_tiles_for(buildings)
    if (not is_legal_point(world, blocked, route.point)
            or not is_legal_point(world, blocked, (hero.x, hero.y))):
        return False
    return hero.distance_to(*route.point) <= TILE_SIZE * 1.5


def _published_route_task_matches(hero: Any, route: _ExteriorRoute) -> bool:
    """Bind after route_to_building's callers publish their task dictionary."""
    target = getattr(hero, "target", None)
    if route.task is _UNBOUND_ROUTE_TASK:
        if not isinstance(target, dict):
            return False
        refs = [target[key] for key in (
            "building", "inn", "marketplace", "blacksmith", "shop_building", "food_stand", "target_ref",
        ) if target.get(key) is not None]
        if refs:
            if not any(ref is route.building for ref in refs):
                return False
        elif target.get("type") == "going_home":
            if getattr(hero, "home_building", None) is not route.building:
                return False
        elif target.get("type") == "patrol":
            # Ambient building visits publish a generic patrol task; its selected
            # building remains in ambient memory. An unrelated patrol cannot bind.
            from ai.behaviors.daily_life import get_ambient_memory
            if get_ambient_memory(hero).get("active_target_ref") is not route.building:
                return False
        else:
            return False
        route.task = target
        route.task_snapshot = dict(target)
    if target is not route.task:
        return False
    snapshot = route.task_snapshot
    if snapshot is None:
        return True
    # References must stay identical even when a replacement object compares equal.
    return target.keys() == snapshot.keys() and all(
        target[key] is value or (
            isinstance(value, (str, int, float, bool, type(None))) and target[key] == value
        )
        for key, value in snapshot.items()
    )


def _resume_exterior_route(hero: Any, view: Any) -> bool:
    """Retry a failed goal without completing or replacing its original task."""
    route = getattr(hero, "_ai_exterior_route", None)
    if route is None:
        return False
    if (not _surface_route_active(hero, view.world, view.buildings, route)
            or not _published_route_task_matches(hero, route)):
        _clear_exterior_route(hero)
        return False
    point = exterior_destination(
        hero, view.world, view.buildings, route.building, route.legacy, mode=route.mode,
    )
    hero.target_position = point
    return point is None


def building_open_for_visit(hero: Any, building: Any, *, shelter: bool = False) -> bool:
    """Check again at the door. Only an actual rest can use a site without visitor slots."""
    return (
        building is not None and same_layer(hero, building)
        and (shelter or getattr(building, "max_occupants", 1) > 0)
        and getattr(building, "is_constructed", True)
        and getattr(building, "hp", 1) > 0
        and not getattr(building, "is_under_attack", False)
        and not (hasattr(building, "is_full") and building.is_full())
    )


def at_building(hero: Any, building: Any) -> bool:
    """An adjacent tile, including the corner of a wide building, is close enough."""
    distance = footprint_edge_distance(hero.x, hero.y, building)
    if distance is None:
        return hero.distance_to(building.center_x, building.center_y) <= 2 * TILE_SIZE
    return distance <= TILE_SIZE


def route_to_building(hero: Any, world: Any, buildings: Any, building: Any) -> None:
    """Point ``hero.target_position`` at the best reachable tile beside ``building``.

    Preserve successful adjacent selection. A failed exterior query retries
    without falling back to a blocked building center. World-less fixtures
    retain their original center destination.
    Does NOT set ``hero.state`` or ``hero.target`` -- callers keep that.
    """
    if world:
        adj = best_adjacent_tile(world, buildings, building, hero.x, hero.y)
        if adj:
            _clear_exterior_route(hero)
            hero.target_position = (
                adj[0] * TILE_SIZE + TILE_SIZE / 2,
                adj[1] * TILE_SIZE + TILE_SIZE / 2,
            )
        else:
            hero.target_position = exterior_destination(
                hero, world, buildings, building,
                (building.center_x, building.center_y), mode="approach",
            )
            route = getattr(hero, "_ai_exterior_route", None)
            if route is not None:
                route.task = _UNBOUND_ROUTE_TASK
                route.task_snapshot = None
    else:
        _clear_exterior_route(hero)
        hero.target_position = (building.center_x, building.center_y)


def _poi_footprint_reached(hero: Any) -> bool:
    """WK170c: a visit_poi trip aimed at a POI arrives at the POI's footprint.

    POIs are buildings: their footprint tiles are blocked, so the walkable
    spot nearest a >= 4x4 POI's center is >= 2 tiles away and the 1.5-tile
    center radius can never be met (the hero ping-pongs at the footprint edge;
    3x3 only arrives on an exact-boundary float tie). Same reach contract as
    the WK168 quest sites: distance to the footprint reach hull, not the
    center. Only for >= 3x3 POIs (1x1/2x2 centers are reachable, and keeping
    their legacy test keeps arrivals inside the 2-tile POI interaction range)
    and only for trips whose destination lies within that POI's own footprint.
    """
    task = getattr(hero, "target", None)
    if not isinstance(task, dict) or task.get("type") != "visit_poi":
        return False
    poi = task.get("poi")
    if poi is None:
        poi = task.get("target_ref")
    if poi is None or getattr(poi, "poi_def", None) is None:
        return False
    from game.systems.quest import footprint_reach_point, footprint_reach_rect, footprint_tiles

    tiles = footprint_tiles(poi)
    if tiles is None or max(tiles[2], tiles[3]) < 3:
        return False
    rect = footprint_reach_rect(poi)
    if rect is None:
        return False
    tx, ty = float(hero.target_position[0]), float(hero.target_position[1])
    half = TILE_SIZE / 2.0
    if not (rect[0] - half <= tx <= rect[2] + half and rect[1] - half <= ty <= rect[3] + half):
        return False
    px, py = footprint_reach_point(hero, (tx, ty), rect)
    return hero.distance_to(px, py) <= TILE_SIZE * 1.5


def _route_end_reached_short_of_goal(hero: Any) -> bool:
    """WK170f: the hero walked its whole route and the goal tile is unreachable.

    ``Hero._route_short_goal`` = ``(goal_tile, stop_x, stop_y, refused_tile)`` is
    set when the route's final step into a blocked/unwalkable tile was refused
    (``Hero._note_refused_final_step``; stop = where the hero stopped). That is
    as close as the map allows: pre-fix the hero paced across the footprint edge
    until the WK170c 4 s net-progress detector ended the trip.
    Requires the SAME goal tile, an exhausted path, and the hero within half a
    tile of the route end, so a path wiped mid-route (repath ladder, relocation)
    never counts as arrival. The normal arrival tests run first.
    """
    short = getattr(hero, "_route_short_goal", None)
    if not short or getattr(hero, "path", None):
        return False
    tp = hero.target_position
    if (int(float(tp[0]) // TILE_SIZE), int(float(tp[1]) // TILE_SIZE)) != tuple(short[0]):
        return False
    return hero.distance_to(float(short[1]), float(short[2])) <= TILE_SIZE * 0.5


def handle_moving(ai: Any, hero: Any, view: Any) -> None:
    """Handle moving-state behaviors including bounty claim/abandon and arrivals."""
    # WK83 Round D-3: lazy import to avoid a module-load cycle. ``bounty_pursuit``
    # keeps the bounty scoring/pursuit helpers this dispatcher calls; its
    # ``handle_moving`` shim imports this module lazily in turn.
    from ai.behaviors import bounty_pursuit

    view = as_ai_view(view)
    buildings = view.buildings
    if release_cross_layer_target(hero):
        ai.refresh_intent(hero, view)
        return
    if _try_ambient_self_defense(ai, hero, view):
        return
    if _resume_exterior_route(hero, view):
        return
    bounty_pursuit._seed_direct_prompt_explore_bearing(hero)

    # Bounty pursuit: claim/abandon logic while walking.
    if hero.target and isinstance(hero.target, dict) and hero.target.get("type") == "bounty":
        bounty = bounty_pursuit._resolve_bounty_from_target(hero.target, view.bounties)
        if bounty is None:
            # Bounty vanished (claimed/cleaned up).
            hero.target = None
            hero.target_position = None
            hero.state = HeroState.IDLE
            return

        # Abandon invalid or already-claimed bounties.
        if getattr(bounty, "claimed", False) or (hasattr(bounty, "is_valid") and not bounty.is_valid(buildings, view.enemies)):
            if hasattr(bounty, "unassign") and getattr(bounty, "assigned_to", None) == hero.name:
                bounty.unassign()
            hero.target = None
            hero.target_position = None
            hero.state = HeroState.IDLE
            return

        # Timeout to avoid permanent lock.
        now_ms = sim_now_ms()
        started_ms = int(hero.target.get("started_ms", now_ms))
        if now_ms - started_ms > ai.bounty_max_pursue_ms:
            if hasattr(bounty, "unassign") and getattr(bounty, "assigned_to", None) == hero.name:
                bounty.unassign()
            hero.target = None
            hero.target_position = None
            hero.state = HeroState.IDLE
            return

        # Claim if we're close enough (works both in-game and in headless observer).
        goal_x, goal_y = (float(getattr(bounty, "x", hero.x)), float(getattr(bounty, "y", hero.y)))
        if hasattr(bounty, "get_goal_position"):
            goal_x, goal_y = bounty.get_goal_position(buildings)
        if hero.distance_to(goal_x, goal_y) <= float(ai.bounty_claim_radius_px):
            btype = str(getattr(bounty, "bounty_type", "explore") or "explore")

            # Typed bounties are not proximity-claimed.
            # For attack_lair: reaching the bounty transitions the hero to actually attack the lair.
            if btype == "attack_lair":
                lair = getattr(bounty, "target", None)
                if getattr(lair, "is_lair", False) and getattr(lair, "hp", 0) > 0:
                    hero.target = lair
                    world = view.world
                    if world:
                        adj = best_adjacent_tile(world, buildings, lair, hero.x, hero.y)
                        if adj:
                            hero.target_position = (
                                adj[0] * TILE_SIZE + TILE_SIZE / 2,
                                adj[1] * TILE_SIZE + TILE_SIZE / 2,
                            )
                        else:
                            hero.target_position = (
                                float(getattr(lair, "center_x", goal_x)),
                                float(getattr(lair, "center_y", goal_y)),
                            )
                    else:
                        hero.target_position = (
                            float(getattr(lair, "center_x", goal_x)),
                            float(getattr(lair, "center_y", goal_y)),
                        )
                    hero.state = HeroState.MOVING
                    # Best-effort breadcrumb for debugging/UX (no hard dependency).
                    setattr(hero, "_active_attack_lair_bounty_id", getattr(bounty, "bounty_id", None))
                    return

            if btype == "explore":
                if hasattr(bounty, "claim"):
                    bounty.claim(hero)
                hero.target = None
                hero.target_position = None
                hero.state = HeroState.IDLE
                return
            # Other typed bounties: don't auto-claim here; let their systems resolve completion.

    # Check if reached destination.
    if hero.target_position:
        dist = hero.distance_to(hero.target_position[0], hero.target_position[1])
        if dist <= TILE_SIZE * 1.5 or _poi_footprint_reached(hero):
            # WK64 (audit item 17): the reached-destination arrival dispatch was
            # extracted to ai/arrival_handlers.py (a TargetType-keyed registry).
            # dispatch_arrival consumes hero.target via coerce_task; it returns
            # True when a handler fully handled the arrival, and False for
            # bounty/live-entity/None targets so we fall through to the default
            # "arrived -> go IDLE" branch below (identical to pre-extraction).
            from ai.arrival_handlers import dispatch_arrival

            if dispatch_arrival(ai, hero, view):
                return
            if isinstance(hero.target, dict) and hero.target.get("type") == "patrol":
                from ai.behaviors.daily_life import arrive_for_visit

                if arrive_for_visit(ai, hero, view):
                    return
            # Default: arrived with no special handler -> go idle.
            hero.target_position = None
            hero.state = HeroState.IDLE
            return
        # WK170f: an ambient/explore trip whose goal tile cannot be entered ends
        # where its route ends (WK170c resolution: remembered as unreachable so
        # pickers skip it, ambient trip consumed with its normal dwell). Committed
        # work (bounty/quest/rescue/chain, live-entity targets) is untouched.
        if _route_end_reached_short_of_goal(hero):
            from ai.behaviors.stuck_recovery import _resolve_ambient_stall

            if _resolve_ambient_stall(ai, hero, int(sim_now_ms())):
                return

    # Only auto-engage if we're moving toward an enemy target (not patrolling/shopping/etc).
    if hero.target and isinstance(hero.target, dict):
        target_type = hero.target.get("type")
        # Don't interrupt these activities.
        if target_type in [
            "going_home",
            "shopping",
            "rest_inn",
            "get_drink",
            "patrol",
            "guard_home",
            "patrol_castle",
            "defend_castle",
            "direct_prompt",
            "bounty",
            "visit_poi",  # WK55: personality-driven POI visit
            "buy_meal",  # WK61-R10: hunger meal at food stand
        ]:
            return

    # If chasing an enemy, check if we've gone too far from our zone (8 tiles max).
    # WK61-FIX: exclude lair/building targets — only zone-limit enemy chases.
    # Buildings now have is_alive (WK61-BUG-003), so hasattr alone is too broad.
    if hero.target and hasattr(hero.target, "is_alive") and not getattr(hero.target, "is_lair", False) and not hasattr(hero.target, "building_type"):
        zone_x, zone_y = ai.exploration_behavior.assign_patrol_zone(ai, hero, view)
        dist_to_zone = math.sqrt((hero.x - zone_x) ** 2 + (hero.y - zone_y) ** 2)
        max_chase_dist = TILE_SIZE * 8

        if (dist_to_zone > max_chase_dist
                and getattr(hero.target, "entity_id", None) not in getattr(view, "wall_attackers", ())):
            ai._debug_log(f"{hero.name} -> too far from zone ({dist_to_zone:.0f}px), giving up chase")
            hero.target = None
            hero.target_position = None
            hero.state = HeroState.IDLE
            return

    # If we have an enemy target, check if we're in range to fight.
    # WK61-FIX: also enter FIGHTING for lair targets (is_lair) so heroes attack lairs.
    if hero.target and hasattr(hero.target, "is_alive") and hero.target.is_alive and (not hasattr(hero.target, "building_type") or getattr(hero.target, "is_lair", False)):
        dist = hero.distance_to(hero.target.x, hero.target.y)
        if dist <= hero.attack_range and not (
            hasattr(view.world, "wall_between") and view.world.wall_between(hero, hero.target)
        ):
            hero.state = HeroState.FIGHTING
            return
