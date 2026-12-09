"""One-shot actual-death evidence, independent of reward and removal policy."""
from __future__ import annotations

from game.events import GameEventType


def emit_new_deaths(sim):
    """Call before cleanup and after late damage sources; never postpone removal."""
    for kind, units in (("enemy", sim.enemies), ("hero", sim.heroes)):
        for unit in units:
            if getattr(unit, "is_alive", True) or getattr(unit, "is_captured", False):
                continue
            if getattr(unit, "_presentation_death_notified", False):
                continue
            unit._presentation_death_notified = True
            event = {
                "time_ms": int(sim._sim_now_ms),
                "x": float(unit.x), "y": float(unit.y),
                "facing": int(getattr(unit, "facing", 1)),
                "layer": int(getattr(unit, "layer", 0)),
                "size": int(getattr(unit, "size", 20)),
            }
            if kind == "hero":
                event.update({
                    "type": GameEventType.HERO_DIED.value,
                    "hero_id": str(getattr(unit, "hero_id", "")),
                    "name": str(getattr(unit, "name", "Hero")),
                    "hero_class": str(getattr(unit, "hero_class", "warrior")),
                    "is_inside_building": bool(getattr(unit, "is_inside_building", False)),
                    "killer_type": str(getattr(unit, "_last_killer_type", "") or ""),
                })
            else:
                enemy_type = str(getattr(unit, "enemy_type", "goblin"))
                event.update({
                    "type": GameEventType.ENEMY_DIED.value,
                    "enemy_id": str(getattr(unit, "entity_id", "")),
                    "enemy_type": enemy_type,
                    "name": str(getattr(unit, "name", "") or enemy_type),
                })
            sim.event_bus.emit(event)
