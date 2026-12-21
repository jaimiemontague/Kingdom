"""Deterministic exceptional placement, shared by commands and recovery.

Ordinary motion never calls this module. Presentation sees a primitive revision
so a paused command relocation can reset its interpolation anchors immediately.
"""
from __future__ import annotations

from config import TILE_SIZE
from game.sim.placement import repair_perimeter_point
from game.sim.tax_collection import collectors_for


def exposed_surface(entity) -> bool:
    return (
        bool(getattr(entity, "is_alive", True))
        and int(getattr(entity, "layer", 0)) == 0
        and not bool(getattr(entity, "is_inside_building", False))
        and not bool(getattr(entity, "is_inside_castle", False))
        and not bool(getattr(entity, "is_captured", False))
    )


def unit_roster(sim):
    """Existing simulation roster order; no RNG, object-address ordering or sort."""
    for kind, attr in (("hero", "heroes"), ("enemy", "enemies"),
                       ("peasant", "peasants"), ("guard", "guards"),
                       ("quest_giver", "quest_givers")):
        for index, entity in enumerate(getattr(sim, attr, ())):
            key = (getattr(entity, "hero_id", None) or getattr(entity, "entity_id", None)
                   or getattr(entity, "giver_id", None) or f"roster_{index}")
            yield f"{kind}:{key}", entity
    for index, collector in enumerate(collectors_for(sim)):
        key = "tax_collector" if index == 0 else f"tax_collector:{collector.entity_id}"
        yield key, collector


def relocate_entity(entity, point) -> bool:
    """Commit an exceptional position, preserving combat/tasks and old effects."""
    if (entity.x, entity.y) == point:
        return False
    from game.systems.navigation import invalidate_movement_after_relocation
    entity.x, entity.y = point
    invalidate_movement_after_relocation(entity)
    entity._relocation_seq = int(getattr(entity, "_relocation_seq", 0)) + 1
    return True


def plan_placement_relocations(sim, footprint):
    """Read-only preflight: return [(entity, point)] or None; never charge/spawn.

    Destinations are reserved in a temporary blocked set to avoid relocating
    several occupants into the same tile. Intentional interiors are untouched.
    """
    from game.systems.pathfinding import blocked_tiles_for
    world = getattr(sim, "world", None)
    if world is None:
        return None
    gx, gy, width, height = footprint
    future_blocked = set(blocked_tiles_for(sim.buildings))
    future_blocked.update((x, y) for y in range(gy, gy + height)
                          for x in range(gx, gx + width))
    plan = []
    for key, entity in unit_roster(sim):
        if not exposed_surface(entity):
            continue
        if not (gx * TILE_SIZE <= entity.x < (gx + width) * TILE_SIZE
                and gy * TILE_SIZE <= entity.y < (gy + height) * TILE_SIZE):
            continue
        point = repair_perimeter_point(
            world, future_blocked, footprint, (entity.x, entity.y),
            stable_key=key, slot_counter=0,
        )
        if point is None:
            return None
        plan.append((entity, point))
        future_blocked.add((int(point[0] // TILE_SIZE), int(point[1] // TILE_SIZE)))
    return plan


def prepare_building_exits(occupants, world, buildings):
    """Preserve normal pre-removal exits; bind current geometry for no-arg calls."""
    pending = []
    for hero in tuple(occupants):
        bind = getattr(hero, "bind_navigation_context", None)
        if callable(bind):
            bind(world, buildings)
        pop = getattr(hero, "pop_out_of_building", None)
        if callable(pop):
            pop()
        if getattr(hero, "_pending_building_exit", None) is not None:
            pending.append(hero)
    return pending


def retry_destroyed_exits(pending, building, world, buildings):
    """Retry after footprint removal, then detach impossible dead occupancy."""
    for hero in pending:
        bind = getattr(hero, "bind_navigation_context", None)
        if callable(bind):
            bind(world, buildings)
        hero.pop_out_of_building(force_retry=True)
        if getattr(hero, "_pending_building_exit", None) is building:
            hero.detach_destroyed_exit(building)
