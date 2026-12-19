"""One-shot actual-death evidence, independent of reward and removal policy.

WK165 defeat-fact emission contract (audit P0-1 / P0-3; pinned by
tests/test_wk165_defeat_facts_plumbing.py):

- Exactly one ``ENEMY_DIED`` fires for EVERY enemy death, regardless of killer
  (hero, guard, guardhouse arrow, or anything else) — the one-shot
  ``_presentation_death_notified`` flag is stamped while the corpse is still in
  ``sim.enemies``, strictly before the dead-entity cull can remove it
  (``SimEngine.update`` calls this pre-cull, and again after the late
  building-arrow damage source).
- The payload is SELF-CONTAINED: ``enemy_id`` / ``enemy_type`` / ``name`` /
  ``x`` / ``y`` / ``time_ms`` (+ optional ``killer_kind``). The engine flushes
  the event bus once per frame AFTER the sim tick, so subscribers always
  receive death events post-cull: looking the enemy up in ``sim.enemies`` /
  ``ctx.enemies`` at delivery time is unsupported — read the payload.
- ``killer_kind`` is best-effort attribution: present (non-empty) only when a
  damage source stamped ``_last_killer_kind`` on the enemy (e.g. "hero" /
  "guard" / "tower"); ``""`` otherwise. Chain-relevant death detection must
  not depend on it (guard/tower kills count — audit P0-1 second half).
"""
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
                graveyards = getattr(sim, "graveyard_system", None)
                if graveyards is not None:
                    graveyards.note_hero_death()  # wk178: every 20 raise a graveyard
                event.update({
                    "type": GameEventType.HERO_DIED.value,
                    "hero_id": str(getattr(unit, "hero_id", "")),
                    "name": str(getattr(unit, "name", "Hero")),
                    "hero_class": str(getattr(unit, "hero_class", "warrior")),
                    # wk178: the death notice reads "Aldric, Level 3 Ranger, has died".
                    "level": int(getattr(unit, "level", 1) or 1),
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
                    # WK165: optional killer attribution (see module docstring).
                    "killer_kind": str(getattr(unit, "_last_killer_kind", "") or ""),
                })
            sim.event_bus.emit(event)
