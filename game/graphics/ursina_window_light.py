"""Lamps in the windows of buildings somebody is visiting.

Which panes glow, and how much of that light each brick around them catches, is baked into the
models (world_forge/kit.py); the shader only needs to know how bright the lamps are: ``lampLevel``.
"""
from __future__ import annotations

from game.graphics.inside_building_presentation import ENTRY_FADE_MS, MAX_TRACKED_HEROES


def occupied_buildings(snapshot) -> set[str]:
    """Use actual visits, including overflow visitors missing from a full roster."""
    occupied = {
        h.inside_building_id for h in getattr(snapshot, "hero_dtos", ())[:MAX_TRACKED_HEROES]
        if h.is_alive and h.is_inside_building and h.inside_building_id and h.layer == 0
    }
    if any(p.is_alive and p.is_inside_castle for p in getattr(snapshot, "peasant_dtos", ())):
        for b in snapshot.building_dtos:
            if b.building_type == "castle":
                occupied.add(b.entity_id)
                break
    return occupied


def sync_windows(root, building, occupied, now_ms, *, snap=False):
    if not getattr(root, "_ks_has_lamps", False):
        return
    visible = building.tile_visible and building.is_constructed and building.hp > 0
    # Lairs and landmarks light themselves: witch fire, runes, embers.
    home = building.entity_id in occupied or building.is_lair or building.is_poi
    target = float(home) if visible or building.is_poi or building.is_lair else None
    previous = root._ks_window_level
    if previous == target:
        root._ks_window_fade = None
        return
    # Never replay an unseen visit when the view returns, even on pause.
    # Only actual arrivals and departures use the hero's entry fade clock.
    level = target
    if previous is not None and visible and not snap:
        fade = root._ks_window_fade
        if fade is None or fade[0] != target:
            fade = root._ks_window_fade = (target, now_ms, previous)
        elapsed = now_ms - fade[1]
        if 0 <= elapsed < ENTRY_FADE_MS:
            level = fade[2] + (target - fade[2]) * (elapsed / ENTRY_FADE_MS)
            if level == previous:
                return
    if level == target:
        root._ks_window_fade = None
    if (level or 0.0) != (previous or 0.0):
        root.set_shader_input("lampLevel", float(level or 0.0))
    root._ks_window_level = level
