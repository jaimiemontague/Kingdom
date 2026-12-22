"""Fog of war as a texture of one texel per tile, and the tile grid for debugging.

Every world shader reads the texture (``sightMap``, bound on the scene): the ground is covered where
nobody has been and misty where nobody is now; buildings and plants likewise.
"""
from __future__ import annotations

import os
from typing import TYPE_CHECKING

import numpy as np
import pygame
import config
from ursina import Entity, color
from ursina.shaders import unlit_shader

from game.graphics.terrain_texture_bridge import TerrainTextureBridge
from game.graphics.ursina_coords import SCALE, sim_px_to_world_xz
from game.world import Visibility

if TYPE_CHECKING:
    from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab

FOG_TEX_BRIDGE_KEY = "kingdom_ursina_fog_overlay"


def write_fog_rgba(
    buf: bytearray,
    visibility,
    width: int,
    height: int,
    seen_alpha: int,
    unseen_rgb: tuple[int, int, int] = (51, 51, 58),
    seen_rgb: tuple[int, int, int] = (51, 51, 58),
) -> None:
    """Fill the reusable RGBA buffer, byte-identical to the former tile loop.

    Texture row zero is map-south because sim Y maps to negative world Z.
    Unknown visibility values retain the opaque UNSEEN color, as the old
    lookup did. NumPy performs the two masks in bulk; no Python work per tile
    on fog changes.

    WK158 W6: callers may retint UNSEEN/SEEN (``env_grade.fow_colors()`` —
    charcoal -> blue-slate behind KINGDOM_ENV_FOW_TINT). Defaults keep the
    legacy charcoal so existing callers/tests are unchanged.
    """
    pixels = np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 4)
    rows = np.asarray(visibility, dtype=np.int16)[::-1]
    ur, ug, ub = unseen_rgb
    sr, sg, sb = seen_rgb
    pixels[:] = (ur, ug, ub, 255)
    pixels[rows == int(Visibility.SEEN)] = (sr, sg, sb, max(0, min(255, seen_alpha)))
    pixels[rows == int(Visibility.VISIBLE)] = (0, 0, 0, 0)


def ensure_fog_overlay(owner, world, fog_revision: int) -> None:
    """Refresh the texture when ``engine._fog_revision`` moved on (a revealer crossed a tile)."""
    r = owner._r
    if r._terrain_entity is None or int(fog_revision) == getattr(r, "_fog_revision_seen", -1):
        return
    tw, th = int(world.width), int(world.height)
    need = tw * th * 4
    if r._fog_tile_buf is None or len(r._fog_tile_buf) != need:
        r._fog_tile_buf = bytearray(need)
    from game.graphics import env_grade

    unseen, seen = env_grade.fow_colors()
    write_fog_rgba(r._fog_tile_buf, world.visibility, tw, th, int(config.URSINA_FOG_SEEN_ALPHA), unseen, seen)
    surf = r._fog_full_surf = pygame.image.frombuffer(r._fog_tile_buf, (tw, th), "RGBA")
    tex = TerrainTextureBridge.refresh_surface_texture(surf, cache_key=FOG_TEX_BRIDGE_KEY)
    if tex is None:
        return      # not marked as seen, so the next frame tries again
    if tex is not getattr(r, "_sight_texture", None):       # later refreshes change this same texture
        from ursina import scene

        from game.graphics.world_model_node import set_sight

        tex.filtering = True        # soft edges instead of a grid of tiles
        tile = float(config.TILE_SIZE) / SCALE
        set_sight(scene, tex._texture, tw * tile, th * tile)
        r._sight_texture = tex
    r._fog_revision_seen = int(fog_revision)


def ensure_grid_debug_overlay(owner, world, buildings) -> None:
    """WK30 debug: draw tile gridlines on the terrain when ``KINGDOM_URSINA_GRID_DEBUG=1``.

    Off by default. When enabled, renders one line-mesh Entity spanning a
    configurable square region around the castle (smaller than the full map so the
    lines read clearly from a close camera). The region size in tiles is controlled
    by ``KINGDOM_URSINA_GRID_DEBUG_TILES`` (default 20). Slightly above ``y=0`` to
    avoid z-fighting with the terrain quad.
    """
    if os.environ.get("KINGDOM_URSINA_GRID_DEBUG") != "1":
        if owner._r._grid_debug_entity is not None:
            try:
                import ursina as u

                u.destroy(owner._r._grid_debug_entity)
            except Exception:
                pass
            owner._r._grid_debug_entity = None
        return
    if owner._r._grid_debug_entity is not None:
        return
    try:
        from ursina import Mesh
    except Exception:
        return

    tw, th = int(world.width), int(world.height)
    ts = int(config.TILE_SIZE)

    try:
        radius_tiles = int(os.environ.get("KINGDOM_URSINA_GRID_DEBUG_TILES", "") or "0")
    except ValueError:
        radius_tiles = 0
    # Anchor on the castle for debug focus; fall back to map center.
    castle = next(
        (
            b
            for b in (buildings or [])
            if getattr(b, "building_type", None) == "castle"
        ),
        None,
    )
    if castle is not None:
        cx_tiles = int(castle.grid_x) + int(castle.size[0]) // 2
        cy_tiles = int(castle.grid_y) + int(castle.size[1]) // 2
    else:
        cx_tiles = tw // 2
        cy_tiles = th // 2

    if radius_tiles <= 0:
        tx_lo, tx_hi = 0, tw
        ty_lo, ty_hi = 0, th
    else:
        tx_lo = max(0, cx_tiles - radius_tiles)
        tx_hi = min(tw, cx_tiles + radius_tiles + 1)
        ty_lo = max(0, cy_tiles - radius_tiles)
        ty_hi = min(th, cy_tiles + radius_tiles + 1)

    y = 0.02  # just above terrain to avoid z-fighting; still below building meshes.
    x_min_world = (tx_lo * ts) / SCALE
    x_max_world = (tx_hi * ts) / SCALE
    z_max_world = -(ty_lo * ts) / SCALE
    z_min_world = -(ty_hi * ts) / SCALE

    verts: list[tuple[float, float, float]] = []
    for tx in range(tx_lo, tx_hi + 1):
        x = (tx * ts) / SCALE
        verts.append((x, y, z_min_world))
        verts.append((x, y, z_max_world))
    for ty in range(ty_lo, ty_hi + 1):
        z = -(ty * ts) / SCALE
        verts.append((x_min_world, y, z))
        verts.append((x_max_world, y, z))

    grid_mesh = Mesh(vertices=verts, mode="line", thickness=2.5)
    owner._r._grid_debug_entity = Entity(
        model=grid_mesh,
        color=color.rgba(1.0, 0.95, 0.3, 0.95),
        shader=unlit_shader,
        collider=None,
    )
    try:
        from panda3d.core import TransparencyAttrib

        owner._r._grid_debug_entity.setTransparency(TransparencyAttrib.M_alpha)
    except Exception:
        pass
    owner._r._grid_debug_entity.set_depth_write(False)
    # Render above the terrain quad but below fog and billboards.
    owner._r._grid_debug_entity.render_queue = 3
    # Mythos S1 (`scene-entities-ignore`): debug overlay — no update/input.
    mark_scene_ignore(owner._r._grid_debug_entity)
