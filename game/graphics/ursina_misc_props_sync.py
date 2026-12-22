"""Per-frame misc-prop sync (projectiles + bounty flags + rubble) for the Ursina renderer.

WK90, Round B-7. Pure-move of the three isolated "misc prop" per-frame sync
methods out of ``game/graphics/ursina_renderer.py``:

* ``sync_snapshot_projectiles`` — VFX arrow billboards (was ``_sync_snapshot_projectiles``)
* ``sync_snapshot_bounties``    — 3D bounty flag assemblies (was ``_sync_snapshot_bounties``)
* ``sync_snapshot_rubble``      — what is left of destroyed buildings (was ``_sync_snapshot_rubble``)

Each function takes the ``UrsinaRenderer`` instance as ``r`` and reads/writes its
state (``r._projectile_tex``, ``r._entity_render``, ``r._bounty_entities``,
``r._rubble_entities``). ``UrsinaRenderer`` keeps 1-line delegating wrappers
(``_sync_snapshot_projectiles`` / ``_sync_snapshot_bounties`` /
``_sync_snapshot_rubble``) that import this module lazily, so the ``update()``
pipeline call sites are unchanged and there is no import cycle (this module never
imports ``ursina_renderer`` at module top). Leaf deps only.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import config
from game.graphics.combat_feedback import visible_at
from game.graphics.projectile_presentation import projectile_pose
from ursina import Entity, Vec3, color, Text, scene
from ursina.shaders import unlit_shader

from game.graphics.terrain_texture_bridge import TerrainTextureBridge
from game.graphics.ursina_scene_ignore import mark_scene_ignore
from game.graphics.ursina_sprite_unlit_shader import sprite_unlit_shader
from game.graphics.vfx import (
    get_projectile_billboard_surface,
    get_magic_billboard_surface,
    get_heal_billboard_surface,
)
from game.graphics.ursina_coords import sim_px_to_world_xz
from game.graphics.terrain_height import get_terrain_height, is_initialized as _terrain_height_ok

if TYPE_CHECKING:
    from game.graphics.ursina_renderer import UrsinaRenderer
    from game.sim.snapshot import SimStateSnapshot

# Projectile billboard constants — recomputed here identically to the
# ursina_renderer module-level values (config-derived, no renderer import needed).
_US = float(getattr(config, "UNIT_SPRITE_PIXELS", config.TILE_SIZE)) / float(config.TILE_SIZE)
ENEMY_SCALE = 0.5 * _US
# Ranged VFX billboards — smaller than unit sprites, readable in perspective.
# 0.3 was large in playtest; 25% of that keeps arrows visible (snapshot + depth fix) without dominating the frame.
PROJECTILE_BILLBOARD_SCALE = 0.15
# Vertical lift: match enemy sprite center (ENEMY_SCALE*0.5) so arrows aren't drawn under terrain.
PROJECTILE_BILLBOARD_Y = ENEMY_SCALE * 0.5

_BOUNTY_GOLD_COLOR = color.rgb(1.0, 0.84, 0.0)
_GOTO_BOUNTY_TEXT_COLOR = color.rgb(0.72, 1.0, 0.86)

# wk173 G2: reward-label Text scale (Ursina ``Text.scale``, local to the marker root).
# The pre-wk173 label used ``world_scale = 0.15`` — ~1/60 of a hero name label
# (Text scale ~9.3), i.e. a glyph ~0.004 world units tall: the "$60" never rendered
# visibly at any zoom (pilot p1 frame_0019).
_BOUNTY_TEXT_SCALE = 20.0
_GOTO_TEXT_SCALE = 22.0
_BOUNTY_FLAG = "assets/models/environment/bounty_flag_hearthwood.glb"
_GOTO_FLAG = "assets/models/environment/goto_flag_hearthwood.glb"


def _bounty_type_key(bounty: object) -> str:
    return str(getattr(bounty, "bounty_type", "explore") or "explore").lower()


def _bounty_marker_style(bounty: object, reward: int) -> tuple[str, str, object, float]:
    """(flag model, label, label colour, label size)"""
    if _bounty_type_key(bounty) == "goto":
        return _GOTO_FLAG, "GO", _GOTO_BOUNTY_TEXT_COLOR, _GOTO_TEXT_SCALE
    return _BOUNTY_FLAG, f"${int(reward)}", _BOUNTY_GOLD_COLOR, _BOUNTY_TEXT_SCALE


def _plant_flag(root, model: str) -> None:
    """Hang the flag under ``root``, drawn in front of the world and never hidden by fog of war: it is the player's own mark."""
    from panda3d.core import DepthOffsetAttrib

    from game.graphics.world_model_node import clear_sight, set_sight, world_model_node

    flag = world_model_node(model, shadow=False)        # its size follows the zoom, so its shadow would be redrawn all the time
    # Everything further than a step from the camera lies behind .9, so the flag keeps its own depth and still wins.
    flag.set_attrib(DepthOffsetAttrib.make(0, 0.0, 0.9))
    set_sight(flag, clear_sight(), 1.0, 1.0)
    flag.reparent_to(root)


def _fit_reward_plate(reward_text) -> None:
    """wk173: dark backing plate behind the reward label (refit on text change only)."""
    from game.graphics.ursina_placement_ghost import fit_label_plate

    fit_label_plate(reward_text)


def sync_snapshot_projectiles(r: "UrsinaRenderer", snapshot: "SimStateSnapshot", active_ids: set) -> None:
    # Projectiles — VFX billboards. Arrows (WK5) plus WK124 magic (wizard spell)
    # and heal (cleric) orbs. Each texture is generated ONCE and cached on the
    # renderer (FPS guardrail: no per-frame surface/texture regeneration).
    if r._projectile_tex is None:
        psurf = get_projectile_billboard_surface()
        r._projectile_tex = TerrainTextureBridge.surface_to_texture(
            psurf, cache_key=("ursina", "projectile_arrow_billboard_v1")
        )
    if getattr(r, "_magic_tex", None) is None:
        msurf = get_magic_billboard_surface()
        r._magic_tex = TerrainTextureBridge.surface_to_texture(
            msurf, cache_key=("ursina", "projectile_magic_billboard_v1")
        )
    if getattr(r, "_heal_tex", None) is None:
        hsurf = get_heal_billboard_surface()
        r._heal_tex = TerrainTextureBridge.surface_to_texture(
            hsurf, cache_key=("ursina", "projectile_heal_billboard_v1")
        )
    ptex = r._projectile_tex
    for proj in getattr(snapshot, "vfx_projectiles", ()) or ():
        px, py, arc = projectile_pose(proj, getattr(r, "_projectile_extra_seconds", 0.0))
        world = getattr(snapshot, "world", None)
        if world is not None and not visible_at(world, px, py, int(getattr(proj, "layer", 0)), getattr(r, "_camera_active_layer", 0)):
            continue
        # Pick the billboard texture by projectile kind ("arrow" default).
        pkind = getattr(proj, "kind", "arrow")
        if pkind == "magic":
            tex = r._magic_tex
        elif pkind == "heal":
            tex = r._heal_tex
        else:
            tex = ptex
        s = PROJECTILE_BILLBOARD_SCALE
        facing = -1 if float(getattr(proj, "to_x", proj.x)) < float(getattr(proj, "from_x", proj.x)) else 1
        ent, obj_id = r._entity_render.get_or_create_entity(
            proj,
            key=("projectile", getattr(proj, "projectile_id", 0) or id(proj)),
            model="quad",
            col=color.white,
            scale=(s, s, 1),
            texture=tex,
            billboard=True,
        )
        if not getattr(ent, "_ks_billboard_configured", False):
            ent.model = "quad"
            ent.billboard = True
            r._entity_render.apply_pixel_billboard_settings(ent)
            ent._ks_billboard_configured = True
        # Draw above the floor plane: tiny Y (s*0.5) caused depth-fighting with terrain; stack with units.
        if not getattr(ent, "_ks_projectile_depth", False):
            ent.set_depth_test(False)
            ent.render_queue = 2
            ent._ks_projectile_depth = True
        wx, wz = sim_px_to_world_xz(px, py)
        proj_terrain_y = get_terrain_height(wx, wz) if _terrain_height_ok() else 0.0
        r._entity_render.sync_billboard_entity(
            ent,
            tex=tex,
            tint_col=color.white,
            scale_xyz=(s * facing, s, 1),
            pos_xyz=(wx, proj_terrain_y + PROJECTILE_BILLBOARD_Y + arc, wz),
            shader=sprite_unlit_shader,
        )
        active_ids.add(obj_id)


def sync_snapshot_bounties(r: "UrsinaRenderer", snapshot: "SimStateSnapshot", active_ids: set) -> None:
    """One planted flag per unclaimed bounty, its reward written above it.

    The root stands on the ground at the bounty point and is scaled by
    :func:`placement_feedback_math.marker_screen_scale`, so the flag keeps a readable size at every
    zoom; it turns with the camera so the cloth is never seen edge-on. Everything is written only
    when it changes. Made once per bounty, gone when the bounty is claimed, cancelled or expired.
    """
    import ursina

    from game.graphics import placement_feedback_math as _pfm

    bounties = _pfm.active_bounties(getattr(snapshot, "bounty_dtos", ()) or ())
    if not bounties and not r._bounty_entities:
        return
    active_bounty_ids: set = set()
    k, yaw = 1.0, 0
    if bounties:
        try:
            k = _pfm.marker_screen_scale(float(ursina.camera.fov))
            yaw = round(float(ursina.camera.world_rotation_y))
        except Exception:
            pass
    for b in bounties:
        bid = b.bounty_id
        active_bounty_ids.add(bid)
        style = _bounty_marker_style(b, int(getattr(b, "reward", 0)))
        parts = r._bounty_entities.get(bid)
        if parts is None:
            root = Entity(model=None)
            _plant_flag(root, style[0])
            head = Entity(parent=root, y=float(r._BOUNTY_POLE_HEIGHT), billboard=True)
            reward_text = Text(text=style[1], parent=head, origin=(0, 0), scale=style[3], color=style[2], billboard=True)
            reward_text.y = float(r._BOUNTY_TEXT_OFFSET_Y)
            # Overlay contract (WK124): always_on_top + depth off + fixed,110 + scene-ignore.
            from game.graphics.ursina_unit_overlays import configure_ks_overlay

            configure_ks_overlay(reward_text)
            _fit_reward_plate(reward_text)
            reward_text._ks_label = style[1]
            for ent in (root, head):        # no update or input of their own
                mark_scene_ignore(ent)
            parts = r._bounty_entities[bid] = [root, head, reward_text]
        root, head, reward_text = parts

        bxy = (float(getattr(b, "x", 0)), float(getattr(b, "y", 0)))
        if getattr(root, "_ks_bxy", None) != bxy:
            wx, wz = sim_px_to_world_xz(bxy[0], bxy[1])
            root.position = Vec3(wx, get_terrain_height(wx, wz) if _terrain_height_ok() else 0.0, wz)
            root._ks_bxy = bxy
        if getattr(root, "_ks_marker_k", None) != k:
            root.scale = k
            root._ks_marker_k = k
        if getattr(root, "_ks_yaw", None) != yaw:
            root.rotation_y = yaw
            root._ks_yaw = yaw
        if reward_text._ks_label != style[1]:
            reward_text.text = style[1]
            _fit_reward_plate(reward_text)
            reward_text._ks_label = style[1]

    # Remove markers for claimed / cancelled / expired bounties.
    for bid in _pfm.stale_bounty_ids(r._bounty_entities.keys(), active_bounty_ids):
        parts = r._bounty_entities.pop(bid)
        # ursina.destroy does not cascade to children: free leaves first
        # (incl. the reward label's backing plate) so nothing orphans (WK123 C1).
        for part in reversed(parts):
            plate = getattr(part, "_ks_label_plate", None)
            if plate is not None:
                try:
                    ursina.destroy(plate)
                except Exception:
                    pass
                part._ks_label_plate = None
            try:
                ursina.destroy(part)
            except Exception:
                pass


TIMBER_BUILDINGS = ("house", "farm", "marketplace", "ranger_guild", "inn", "food_stand", "trading_post", "herald_post", "rogue_guild")
# Heaps in assets/models/environment: 0 corner of a wall, 1 crossed beams, 2 roof, 3 chimney, 4 daub panel, 5 doorway.
_TIMBER_HEAPS = (1, 2, 4, 1, 2, 3)
_STONE_HEAPS = (0, 3, 5, 0, 2, 1)


def rubble_heaps(rec) -> list[tuple[str, float, float, float]]:
    """What a fallen building leaves: (model, tiles right of its corner, tiles down, size). The same for the same record."""
    from random import Random

    rng = Random(rec.record_id)
    kinds = _TIMBER_HEAPS if rec.building_type in TIMBER_BUILDINGS else _STONE_HEAPS
    wide, deep = rec.width_tiles, rec.height_tiles
    heaps = []
    for j in range(2 * deep):
        for i in range(2 * wide):
            x, y = (i + rng.uniform(.25, .75)) / 2, (j + rng.uniform(.25, .75)) / 2
            middle = 1 - max(abs(2 * x / wide - 1), abs(2 * y / deep - 1))      # highest where the most came down
            kind, size, gap = rng.choice(kinds), rng.uniform(.95, 1.35) + .7 * middle, rng.random()
            if heaps and gap > .62 + .5 * middle:
                continue
            heaps.append((f"assets/models/environment/rubble_{kind}_hearthwood.glb", x, y, size))
    return heaps


def sync_snapshot_rubble(r: "UrsinaRenderer", snapshot: "SimStateSnapshot") -> None:
    """Heaps of wall, beam and roof where a building fell, for as long as the sim keeps its record."""
    records = getattr(snapshot, "rubble_records", ())
    if not records and not r._rubble_entities:
        return
    scatter = r._terrain_fog.scatter
    keep = {rec.record_id for rec in records}
    for rid in [rid for rid in r._rubble_entities if rid not in keep]:
        for thing in r._rubble_entities.pop(rid):
            scatter.remove(thing)
    for rec in records:
        if rec.record_id in r._rubble_entities:
            continue
        things = r._rubble_entities[rec.record_id] = []
        for model, right, down, size in rubble_heaps(rec):
            tx, ty = rec.grid_x + right, rec.grid_y + down
            x, z = sim_px_to_world_xz(tx * config.TILE_SIZE, ty * config.TILE_SIZE)
            ground = get_terrain_height(x, z) if _terrain_height_ok() else 0.0
            things.append(scatter.add(model, x, ground, z, size, (int(tx), int(ty))))
