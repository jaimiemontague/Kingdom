"""
Entity/building cleanup coordination for GameEngine.
"""
from typing import TYPE_CHECKING

from config import COLOR_RED, TILE_SIZE
from game.events import GameEventType
from game.sim.tax_collection import collectors_for
from game.entities.rubble import RubbleRecord, make_rubble_id
from game.sim.timebase import now_ms as sim_now_ms

if TYPE_CHECKING:
    from game.engine import GameEngine


class CleanupManager:
    """Centralize building destruction cleanup rules."""

    def __init__(self, engine: "GameEngine"):
        self.engine = engine

    def cleanup_destroyed_buildings(self, emit_messages: bool = True):
        """
        Remove buildings at hp <= 0 (except castle) and clear all references.

        This method is idempotent (safe to call multiple times per tick).
        """
        engine = self.engine

        # Collect destroyed buildings first (avoid modifying list during iteration)
        destroyed = [b for b in engine.buildings if b.hp <= 0 and getattr(b, "building_type", None) != "castle"]

        if not destroyed:
            return

        # Collect building destruction events for debris spawning
        destruction_events = []

        for building in destroyed:
            # WK18-BUG-002: Eject occupants to adjacent tile before removing building
            from game.sim.relocation import prepare_building_exits, retry_destroyed_exits
            pending_exits = prepare_building_exits(
                getattr(building, "occupants", ()), engine.world, engine.buildings)

            # Capture building position/type for debris before removal
            building_x = getattr(building, "center_x", getattr(building, "x", 0.0))
            building_y = getattr(building, "center_y", getattr(building, "y", 0.0))
            building_type = getattr(building, "building_type", "unknown")

            # Emit auto-demolish message (red, warning) unless suppressed
            if emit_messages:
                building_name = building_type.replace("_", " ").title()
                engine.hud.add_message(f"{building_name} destroyed", COLOR_RED)

            # 1. Remove from primary lists
            if building in engine.buildings:
                engine.buildings.remove(building)
            if getattr(building, "is_lair", False) and building in getattr(engine.lair_system, "lairs", []):
                engine.lair_system.lairs.remove(building)
            retry_destroyed_exits(pending_exits, building, engine.world, engine.buildings)

            # 2. Clear selection via presentation-layer SelectionState (WK63)
            building_eid = getattr(building, "entity_id", None)
            was_selected = (
                building_eid
                and hasattr(engine, "selection")
                and engine.selection.selected_building_id == building_eid
            )
            if building_eid and hasattr(engine, "selection"):
                engine.selection.on_entity_destroyed(building_eid)
            if was_selected and hasattr(engine, "building_panel"):
                try:
                    engine.building_panel.deselect()
                except Exception:
                    pass

            # 3. Clear entity target references
            for hero in engine.heroes:
                if getattr(hero, "target", None) is building:
                    hero.target = None
                # Hero target dict with bounty_ref
                target = getattr(hero, "target", None)
                if isinstance(target, dict) and target.get("type") == "bounty":
                    bounty_ref = target.get("bounty_ref")
                    if bounty_ref and getattr(bounty_ref, "target", None) is building:
                        hero.target = None

            for enemy in engine.enemies:
                if getattr(enemy, "target", None) is building:
                    enemy.target = None

            for peasant in engine.peasants:
                if getattr(peasant, "target_building", None) is building:
                    peasant.target_building = None

            for collector in collectors_for(engine):
                if getattr(collector, "target_guild", None) is building:
                    collector.target_guild = None

            for guard in engine.guards:
                if getattr(guard, "target", None) is building:
                    guard.target = None

            # 4. Clear home_building references
            for hero in engine.heroes:
                if getattr(hero, "home_building", None) is building:
                    hero.home_building = None

            for guard in engine.guards:
                if getattr(guard, "home_building", None) is building:
                    guard.home_building = None

            # 5. Clear bounty target references
            for bounty in getattr(engine.bounty_system, "bounties", []):
                if getattr(bounty, "target", None) is building:
                    bounty.target = None

            # WK61-FEAT-004: Spawn rubble record for destroyed building.
            rubble_size = getattr(building, "size", (1, 1))
            rubble = RubbleRecord(
                record_id=make_rubble_id(),
                center_x=float(building_x),
                center_y=float(building_y),
                grid_x=int(getattr(building, "grid_x", 0)),
                grid_y=int(getattr(building, "grid_y", 0)),
                width_tiles=int(rubble_size[0]),
                height_tiles=int(rubble_size[1]),
                building_type=str(building_type),
                created_ms=int(sim_now_ms()),
            )
            # Append to SimEngine rubble list (engine.sim is the SimEngine).
            sim = getattr(engine, "sim", None)
            if sim is not None and hasattr(sim, "rubble_records"):
                sim.rubble_records.append(rubble)

            # Emit building destruction event for debris spawning.
            building_w = getattr(building, "width", 0) or (getattr(building, "size", (1, 1))[0] * TILE_SIZE)
            building_h = getattr(building, "height", 0) or (getattr(building, "size", (1, 1))[1] * TILE_SIZE)
            destruction_events.append({
                "type": GameEventType.BUILDING_DESTROYED.value,
                "time_ms": int(getattr(self.engine, "_sim_now_ms", 0)),
                "building_id": str(getattr(building, "entity_id", "")),
                "layer": int(getattr(building, "layer", 0)),
                "x": float(building_x),
                "y": float(building_y),
                "building_type": building_type,
                "w": int(building_w),  # Footprint width in pixels
                "h": int(building_h),  # Footprint height in pixels
            })

        # EventBus subscribers (Audio/VFX) handle downstream processing.
        if destruction_events and hasattr(engine, "event_bus"):
            engine.event_bus.emit_batch(destruction_events)
