"""Per-frame misc-prop sync (projectiles + bounty flags + rubble) for the Ursina renderer.

WK90, Round B-7. Pure-move of the three isolated "misc prop" per-frame sync
methods out of ``game/graphics/ursina_renderer.py``:

* ``sync_snapshot_projectiles`` â€” VFX arrow billboards (was ``_sync_snapshot_projectiles``)
* ``sync_snapshot_bounties``    â€” 3D bounty flag assemblies (was ``_sync_snapshot_bounties``)
* ``sync_snapshot_rubble``      â€” destroyed-building rubble rocks (was ``_sync_snapshot_rubble``)

Each function takes the ``UrsinaRenderer`` instance as ``r`` and reads/writes its
state (``r._projectile_tex``, ``r._entity_render``, ``r._bounty_entities``,
``r._rubble_entities``) exactly as the original methods read ``self.*``. The
bounty-flag visual constants that lived as class attributes
(``_BOUNTY_POLE_HEIGHT`` etc.) are read via ``r.`` since they remain on the
renderer class. ``UrsinaRenderer`` keeps 1-line delegating wrappers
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
from game.graphics.ursina_environment import _environment_model_path
from game.graphics.terrain_height import get_terrain_height, is_initialized as _terrain_height_ok

if TYPE_CHECKING:
    from game.graphics.ursina_renderer import UrsinaRenderer
    from game.sim.snapshot import SimStateSnapshot

# Projectile billboard constants â€” recomputed here identically to the
# ursina_renderer module-level values (config-derived, no renderer import needed).
_US = float(getattr(config, "UNIT_SPRITE_PIXELS", config.TILE_SIZE)) / float(config.TILE_SIZE)
ENEMY_SCALE = 0.5 * _US
# Ranged VFX billboards â€” smaller than unit sprites, readable in perspective.
# 0.3 was large in playtest; 25% of that keeps arrows visible (snapshot + depth fix) without dominating the frame.
PROJECTILE_BILLBOARD_SCALE = 0.15
# Vertical lift: match enemy sprite center (ENEMY_SCALE*0.5) so arrows aren't drawn under terrain.
PROJECTILE_BILLBOARD_Y = ENEMY_SCALE * 0.5

_BOUNTY_GOLD_COLOR = color.rgb(1.0, 0.84, 0.0)
_GOTO_BOUNTY_FLAG_COLOR = color.rgb(0.08, 0.92, 0.78)
_GOTO_BOUNTY_TEXT_COLOR = color.rgb(0.72, 1.0, 0.86)

# wk173 G2: reward-label Text scale (Ursina ``Text.scale``, local to the marker root).
# The pre-wk173 label used ``world_scale = 0.15`` — ~1/60 of a hero name label
# (Text scale ~9.3), i.e. a glyph ~0.004 world units tall: the "$60" never rendered
# visibly at any zoom (pilot p1 frame_0019).
_BOUNTY_TEXT_SCALE = 20.0
_GOTO_TEXT_SCALE = 22.0
# Ground disc that seats the marker on its exact spot (gold / goto cyan, translucent).
_BOUNTY_RING_ALPHA = 0.55
# Render-on-top bins (fixed bin draws after opaque + transparent world geometry;
# overlay labels use fixed,110). The marker is a UI-grade affordance: a bounty set
# on/behind a building must not be hidden by its walls.
_BOUNTY_RING_BIN = 103
_BOUNTY_POLE_BIN = 105
_BOUNTY_FLAG_BIN = 106


def _bounty_type_key(bounty: object) -> str:
    return str(getattr(bounty, "bounty_type", "explore") or "explore").lower()


def _bounty_marker_style(
    bounty: object,
    reward: int,
    base_flag_scale: tuple[float, float, float],
) -> tuple[tuple[object, ...], str, object, object, tuple[float, float, float], float, float]:
    # Tuple: (style_key, label, flag_color, text_color, flag_scale,
    #         flag_gap_x [head-local gap between pole and pennant], text_scale).
    if _bounty_type_key(bounty) == "goto":
        return (
            ("goto",),
            "GO",
            _GOTO_BOUNTY_FLAG_COLOR,
            _GOTO_BOUNTY_TEXT_COLOR,
            (base_flag_scale[0] * 0.82, base_flag_scale[1] * 1.42, base_flag_scale[2]),
            0.0,
            _GOTO_TEXT_SCALE,
        )
    return (
        ("normal", int(reward)),
        f"${int(reward)}",
        _BOUNTY_GOLD_COLOR,
        _BOUNTY_GOLD_COLOR,
        base_flag_scale,
        0.0,
        _BOUNTY_TEXT_SCALE,
    )


def _apply_bounty_marker_style(
    flag,
    reward_text,
    *,
    style_key: tuple[object, ...],
    label: str,
    flag_color,
    text_color,
    flag_scale: tuple[float, float, float],
    text_scale: float,
) -> None:
    if (
        getattr(flag, "_ks_bounty_style_key", None) == style_key
        and getattr(reward_text, "_ks_bounty_style_key", None) == style_key
    ):
        return
    flag.color = flag_color
    flag.scale = Vec3(*flag_scale)
    reward_text.text = label
    reward_text.color = text_color
    # wk173: local scale under the (screen-steady scaled) marker root — the old
    # ``world_scale = 0.15`` made the label microscopic.
    reward_text.scale = text_scale
    _fit_reward_plate(reward_text)
    flag._ks_bounty_style_key = style_key
    reward_text._ks_bounty_style_key = style_key


def _fit_reward_plate(reward_text) -> None:
    """wk173: dark backing plate behind the reward label (refit on text change only)."""
    from game.graphics.ursina_placement_ghost import fit_label_plate

    fit_label_plate(reward_text)


def sync_snapshot_projectiles(r: "UrsinaRenderer", snapshot: "SimStateSnapshot", active_ids: set) -> None:
    # Projectiles â€” VFX billboards. Arrows (WK5) plus WK124 magic (wizard spell)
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
    """Create/update/remove the 3D bounty marker for each unclaimed bounty.

    wk173 G2 (pilot p1 frame_0019 "no bounty flag visible"): the pre-wk173 marker
    WAS synced, but it was a 0.6-unit pole + a 0.18x0.12 pennant (a ~2 px dot at
    the default zoom), depth-tested so a bounty set at/behind a building vanished
    inside its walls, and its ``$reward`` Text used ``world_scale = 0.15`` (~1/60 of
    a hero name label) so the reward never rendered legibly at any zoom.

    Now each bounty is ONE marker root seated on the terrain at the bounty point,
    with children: a translucent ground disc (marks the exact spot), the pole, and
    a camera-facing head at the pole top carrying the pennant + the reward label.
    The marker draws on top of world geometry (fixed bins, depth test off) and the
    root is scaled by :func:`placement_feedback_math.marker_screen_scale` so it stays
    a steady, readable size from the default zoom out to fully zoomed out.

    Per frame per bounty: attribute reads + tuple compares; the root position is
    written only when the bounty point changes, its scale only when the quantized
    zoom factor changes, the style only when reward/type change. Lifecycle is the
    same as before: markers are created once per bounty id and destroyed when the
    bounty is claimed/cancelled/expired (leaves the unclaimed set).
    """
    import ursina

    from game.graphics import placement_feedback_math as _pfm

    # WK66 Move 3 / WK68 R3: consume frozen BountyDTOs (``bounty_dtos`` is always present).
    bounties = _pfm.active_bounties(getattr(snapshot, "bounty_dtos", ()) or ())
    active_bounty_ids: set = set()
    if bounties:
        try:
            from ursina import camera as _camera

            k = _pfm.marker_screen_scale(float(_camera.fov))
        except Exception:
            k = 1.0
    else:
        k = 1.0

    pole_h = float(r._BOUNTY_POLE_HEIGHT)
    pole_r = float(r._BOUNTY_POLE_RADIUS)
    for b in bounties:
        bid = b.bounty_id
        active_bounty_ids.add(bid)
        reward = int(getattr(b, "reward", 0))
        (
            style_key,
            label,
            flag_color,
            text_color,
            flag_scale,
            flag_gap_x,
            text_scale,
        ) = _bounty_marker_style(b, reward, r._BOUNTY_FLAG_SCALE)

        parts = r._bounty_entities.get(bid)
        if parts is None:
            # root (positioned/scaled) -> ring, pole, head(billboard) -> flag, text
            root = Entity(model=None)
            ring = Entity(
                parent=root,
                model="circle",
                color=color.rgba(flag_color[0], flag_color[1], flag_color[2], _BOUNTY_RING_ALPHA),
                rotation_x=90,
                y=0.04,
                scale=float(r._BOUNTY_RING_DIAMETER),
                shader=unlit_shader,
                double_sided=True,
            )
            pole = Entity(
                parent=root,
                model="cube",
                color=color.rgb(0.42, 0.26, 0.10),  # brown
                scale=Vec3(pole_r * 2, pole_h, pole_r * 2),
                y=pole_h * 0.5,
                shader=unlit_shader,
            )
            head = Entity(parent=root, y=pole_h, billboard=True)
            flag = Entity(
                parent=head,
                model="quad",
                color=flag_color,
                scale=Vec3(*flag_scale),
                shader=unlit_shader,
                double_sided=True,
            )
            reward_text = Text(
                text=label,
                parent=head,
                origin=(0, 0),
                scale=text_scale,
                color=text_color,
                billboard=True,
            )
            reward_text.y = float(r._BOUNTY_TEXT_OFFSET_Y)
            from panda3d.core import TransparencyAttrib

            for ent, sort in ((ring, _BOUNTY_RING_BIN), (pole, _BOUNTY_POLE_BIN), (flag, _BOUNTY_FLAG_BIN)):
                ent.set_depth_test(False)
                ent.set_depth_write(False)
                ent.set_bin("fixed", sort)
                ent.setLightOff(1)
                ent.hide(0b0001)  # no shadow-map cast
            ring.setTransparency(TransparencyAttrib.M_alpha)
            # Overlay contract (WK124): always_on_top + depth off + fixed,110 + scene-ignore.
            from game.graphics.ursina_unit_overlays import configure_ks_overlay

            configure_ks_overlay(reward_text)
            _fit_reward_plate(reward_text)
            flag._ks_bounty_style_key = style_key
            reward_text._ks_bounty_style_key = style_key

            # Mythos S1 (`scene-entities-ignore`): renderer-managed props, no update/input.
            for ent in (root, ring, pole, head, flag):
                mark_scene_ignore(ent)

            parts = [root, ring, pole, head, flag, reward_text]
            r._bounty_entities[bid] = parts
        root, ring, pole, head, flag, reward_text = parts

        # Seat the root on the terrain at the bounty point (only when it moves).
        bxy = (float(getattr(b, "x", 0)), float(getattr(b, "y", 0)))
        if getattr(root, "_ks_bxy", None) != bxy:
            wx, wz = sim_px_to_world_xz(bxy[0], bxy[1])
            terrain_y = get_terrain_height(wx, wz) if _terrain_height_ok() else 0.0
            root.position = Vec3(wx, terrain_y, wz)
            root._ks_bxy = bxy
        if getattr(root, "_ks_marker_k", None) != k:
            root.scale = k
            root._ks_marker_k = k

        if getattr(flag, "_ks_bounty_style_key", None) != style_key or getattr(flag, "_ks_flag_pos_key", None) != style_key:
            # Pennant hangs off the pole top, to the right in screen space.
            flag.position = Vec3(
                pole_r + flag_gap_x + flag_scale[0] * 0.5,
                -(flag_scale[1] * 0.5 + float(r._BOUNTY_FLAG_OFFSET_Y)),
                0,
            )
            flag._ks_flag_pos_key = style_key
            ring.color = color.rgba(flag_color[0], flag_color[1], flag_color[2], _BOUNTY_RING_ALPHA)
        _apply_bounty_marker_style(
            flag,
            reward_text,
            style_key=style_key,
            label=label,
            flag_color=flag_color,
            text_color=text_color,
            flag_scale=flag_scale,
            text_scale=text_scale,
        )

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


def _rubble_model(r: "UrsinaRenderer", model_path: str):
    """Keep rubble's six templates independent of flattened static geometry.

    Ursina's GLB cache shallow-copies NodePaths. Static terrain batching can
    bake transforms into those shared nodes, so reload pristine asset geometry
    once per kind for this renderer and clone from our detached template.
    """
    if not model_path.endswith((".glb", ".gltf")):
        return model_path
    from copy import deepcopy
    import gltf
    from panda3d.core import NodePath
    from game.paths import PROJECT_ROOT
    from ursina import application

    cache = getattr(r, "_rubble_model_templates", None)
    if cache is None:
        cache = r._rubble_model_templates = {}
    if model_path not in cache:
        settings = gltf.GltfSettings()
        settings.no_srgb = getattr(application, "gltf_no_srgb", False)
        cache[model_path] = NodePath(gltf.load_model(
            str(PROJECT_ROOT / model_path), gltf_settings=settings))
    return deepcopy(cache[model_path])


def sync_snapshot_rubble(r: "UrsinaRenderer", snapshot: "SimStateSnapshot") -> None:
    """Create/destroy rubble entity groups from snapshot.rubble_records.

    NOTE: the original ``_sync_snapshot_rubble(self, ...)`` method used the local
    name ``r`` for each rubble *record*; here the renderer is ``r``, so the
    per-record loop variable is renamed ``rec`` to avoid shadowing. This is a
    local-name-only change â€” the logic is byte-for-byte identical.
    """
    import ursina as _ursina
    import random as _random

    rubble_records = getattr(snapshot, 'rubble_records', ())
    active_ids = {rec.record_id for rec in rubble_records}

    # Remove expired rubble
    for rid in list(r._rubble_entities.keys()):
        if rid not in active_ids:
            for ent in r._rubble_entities[rid]:
                _ursina.destroy(ent)
            del r._rubble_entities[rid]

    # Create new rubble
    for rec in rubble_records:
        if rec.record_id in r._rubble_entities:
            continue  # already rendered

        entities = []
        # Convert grid position to world position using the same
        # coordinate system as buildings (sim pixels -> Ursina X/Z).
        ts = float(config.TILE_SIZE)
        center_px_x = rec.grid_x * ts + (rec.width_tiles * ts) * 0.5
        center_px_y = rec.grid_y * ts + (rec.height_tiles * ts) * 0.5
        wx, wz = sim_px_to_world_xz(center_px_x, center_px_y)

        # Place 3 small rock models scattered within footprint
        rng = _random.Random(rec.record_id)  # deterministic per rubble
        footprint_world = rec.width_tiles * 0.5  # half-extent in world units

        _rock_stems = [
            'rock_smallA', 'rock_smallB', 'rock_smallC',
            'rock_smallD', 'rock_smallE', 'rock_smallF',
        ]

        timber = rec.building_type in ("house", "farm", "marketplace", "ranger_guild")
        rubble_tint = color.rgb(.45, .31, .19) if timber else color.rgb(.6, .55, .5)
        for _i in range(3):
            offset_x = rng.uniform(-footprint_world * 0.3, footprint_world * 0.3)
            offset_z = rng.uniform(-footprint_world * 0.3, footprint_world * 0.3)
            rock_stem = rng.choice(_rock_stems)
            rock_model = _environment_model_path(rock_stem)
            rock_scale = rng.uniform(0.8, 1.5)
            rock_rot = rng.uniform(0, 360)

            rock = Entity(
                model=_rubble_model(r, rock_model),
                position=(wx + offset_x,
                          (get_terrain_height(wx + offset_x, wz + offset_z)
                           if _terrain_height_ok() else 0.0) + 0.1,
                          wz + offset_z),
                scale=rock_scale,
                rotation_y=rock_rot,
                color=rubble_tint,  # type-aware timber versus masonry dust
            )
            # Mythos S1 (`scene-entities-ignore`): static prop â€” no update/input.
            mark_scene_ignore(rock)
            entities.append(rock)

        r._rubble_entities[rec.record_id] = entities
