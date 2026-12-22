"""Keeps the sun's shadow picture (sun_shadow.SunMap) in step with the game, once per frame."""
from __future__ import annotations

from math import hypot

from game.graphics.sun_shadow import SunMap, shadows_changed, sun_shadows_env_enabled

_FOG_PATIENCE = 20      # frames between redraws that only uncover new ground


def _buildings_drawn(entities) -> tuple:
    return tuple(e._ks_serial for e in entities.values() if getattr(e, "_ks_serial", None) is not None and e.enabled)


def sync_sun(r, world, rect, fog_revision: int) -> None:
    """``rect``: tiles in view (left, top, right, bottom)."""
    sun = getattr(r, "_sun_map", None)
    if sun is False:
        return
    if sun is None:
        r._sun_map = False
        if not sun_shadows_env_enabled():
            return
        from direct.showbase.ShowBaseGlobal import base
        from ursina import scene

        try:
            sun = r._sun_map = SunMap(base, scene)
        except Exception as e:      # an old graphics card: play on without shadows
            print(f"[sun] no shadows: {e}")
            return
        r._sun_buildings = r._sun_unseen = None
        r._sun_fog_revision, r._sun_waited = -1, 0

    drawn = _buildings_drawn(r._entities)
    if drawn != r._sun_buildings:
        r._sun_buildings = drawn
        shadows_changed()
    r._sun_waited += 1
    if fog_revision != r._sun_fog_revision and r._sun_waited >= _FOG_PATIENCE:
        r._sun_fog_revision, r._sun_waited = fog_revision, 0
        unseen = sum(row.count(0) for row in world.visibility)      # Visibility.UNSEEN == 0
        if unseen != r._sun_unseen:
            r._sun_unseen = unseen
            shadows_changed()

    from game.graphics.terrain_height import get_terrain_height, is_initialized

    x0, y0, x1, y1 = rect
    x, z = (x0 + x1 + 1) / 2, -(y0 + y1 + 1) / 2
    drawing = sun.view(x, get_terrain_height(x, z) if is_initialized() else 0.0, z, hypot(x1 - x0 + 1, y1 - y0 + 1) / 2)
    if drawing:
        r._terrain_fog.scatter.shade(*drawing)
