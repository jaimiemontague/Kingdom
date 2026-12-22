"""
Translates the GameEngine simulation state into Ursina 3D entities.

Perspective view: floor plane is X/Z (Y up). Simulation pixels (x, y) map to
(world_x, world_z) with world_z = -px_y / SCALE so screen-north stays intuitive
(PM WK19 decision).

v1.5 Sprint 1.2 (Agent 03): Terrain is built from discrete 3D meshes under
``assets/models/environment/`` (grass/path_stone road tiles + water tint + tree/rock props), parented
under one root Entity — no TileSpriteLibrary bake or terrain atlas.

Most buildings use BuildingSpriteLibrary on a single billboard quad; **castle**, **house**,
and **lair** (if no ``lair_v1.json`` prefab) use static 3D meshes from ``assets/models/environment/`` (v1.5 Sprint 2.1). When ``lair_v1.json`` exists, lairs use the prefab path (Graveyard kitbash).
WK30 (Agent 03): for any building whose ``building_type`` resolves to an existing
``assets/prefabs/buildings/<file>.json`` (see ``_PREFAB_BUILDING_TYPE_TO_FILE`` + the
``<building_type>_v1.json`` convention fallback), the prefab path loads **by default**
via multi-piece instantiation, overriding the static mesh / billboard path. Explicit
opt-out: set ``KINGDOM_URSINA_PREFAB_TEST=0`` to force the legacy render path for all
buildings (any other value or unset = prefabs on). Piece clusters are **auto-centered**
on the sim footprint-center and **fit-scaled** so their visible extent stays inside the
sim footprint (schema v0.2). Optional debug: set ``KINGDOM_URSINA_GRID_DEBUG=1`` to draw
tile gridlines on the terrain.
Units use pixel-art billboards (Hero/Enemy/Worker sprite libraries).

v1.5 Sprint 1.2 (Agent 09): Scene lighting (AmbientLight + shadow-casting
DirectionalLight) is created in ``UrsinaRenderer.__init__`` so untextured 3D
terrain/props read with simple flat-shaded dimensionality.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING
from game.sim.snapshot import collector_dtos

import pygame
import config
from ursina import Entity, Vec2, Vec3, color, Text, scene, camera
from ursina.lights import AmbientLight, DirectionalLight
from ursina.shaders import lit_with_shadows_shader, unlit_shader

from game.graphics.animation import AnimationClip
from game.graphics.building_sprites import BuildingSpriteLibrary
from game.graphics.enemy_sprites import EnemySpriteLibrary
from game.graphics.hero_sprites import HeroSpriteLibrary, HeroSpriteSpec
from game.graphics.terrain_texture_bridge import TerrainTextureBridge
from game.graphics.ursina_sprite_unlit_shader import sprite_unlit_shader, unit_sprite_unlit_shader
from game.graphics.vfx import get_projectile_billboard_surface
from game.graphics.visual_specs import (
    HERO_SPEC, ENEMY_SPEC, PEASANT_SPEC, GUARD_SPEC, TAX_COLLECTOR_SPEC,
)
from game.graphics.ursina_unit_overlays import (
    configure_ks_overlay as _configure_ks_overlay_impl,
    sync_ks_facing_overlay as _sync_ks_facing_overlay_impl,
    ensure_ks_name_label as _ensure_ks_name_label_impl,
    free_entity_overlays as _free_entity_overlays,
    sync_hp_bar,
    sync_hero_gold_label,
    sync_hero_rest_label,
    sync_hero_overlays_facing,
    sync_unit_overlays_facing,
)
from game.graphics.worker_sprites import WorkerSpriteLibrary
# WK87 (Agent 09): the tax-overlay public API + building world-space UI moved to
# ursina_building_ui.py (pure module-function move). Re-export the names callers/tests
# import from this module (ursina_app + engine lifecycle call set_tax_gold_overlay_held;
# tests import building_tax_overlay_snapshot / _building_gold_overlay_y /
# _building_gold_overlay_world_y / _prefab_local_top_y / _sync_building_worldspace_ui).
# The building-sync call sites below call _sync_building_worldspace_ui /
# _maybe_log_tax_overlay_debug as bare names, resolved by this import. Leaf import —
# ursina_building_ui does NOT import ursina_renderer (no cycle).
from game.graphics.ursina_building_ui import (  # noqa: F401
    set_tax_gold_overlay_held,
    is_tax_gold_overlay_held,
    building_tax_overlay_snapshot,
    _prefab_local_top_y,
    _building_gold_overlay_y,
    _building_gold_overlay_world_y,
    _sync_building_worldspace_ui,
    _maybe_log_tax_overlay_debug,
)
from game.world import TileType, Visibility

if TYPE_CHECKING:
    from game.sim.snapshot import (
        PresentationFrameState,
        RenderSnapshot,
        SimStateSnapshot,
    )

# Fallback tint when hero class is unresolved or texture upload fails — match Warrior shirt (HeroSpriteSpec).
COLOR_HERO = color.rgb(180 / 255.0, 45 / 255.0, 45 / 255.0)
COLOR_ENEMY = color.red
COLOR_BUILDING = color.light_gray
COLOR_CASTLE = color.gold
COLOR_LAIR = color.brown


# 1 world unit along the floor == 1 tile == 32 px (scale lives in ursina_coords)
from game.graphics.ursina_coords import SCALE, px_to_world, sim_px_to_world_xz

# WK65 Round 0: env scale constants live in ursina_environment.py (the single source
# imported by ursina_terrain_fog_collab.py). The unused renderer-local copies of
# TERRAIN/TREE/ROCK/GRASS_SCATTER/GROUND_PROP_*_SCALE were deleted (verified zero callers).

# Pixel billboard height in world units; scales with UNIT_SPRITE_PIXELS so larger raster reads larger on screen.
_US = float(getattr(config, "UNIT_SPRITE_PIXELS", config.TILE_SIZE)) / float(config.TILE_SIZE)
UNIT_BILLBOARD_SCALE = 0.62 * _US

# Stable bridge keys — never use id(surface) alone for multi-megapixel sheets (see terrain_texture_bridge).
_FOG_TEX_KEY = "kingdom_ursina_fog_overlay"

ENEMY_SCALE = 0.5 * _US
_WB = float(getattr(config, "URSINA_WORKER_BILLBOARD_BASE", 0.42))
_WYM = float(getattr(config, "URSINA_WORKER_BILLBOARD_Y_SCALE_MUL", 0.55))
PEASANT_SCALE_XZ = _WB * _US
PEASANT_SCALE_Y = PEASANT_SCALE_XZ * _WYM
GUARD_SCALE_XZ = 0.5 * _US
GUARD_SCALE_Y = GUARD_SPEC.scale_y

# Ranged VFX billboards — smaller than unit sprites, readable in perspective.
# 0.3 was large in playtest; 25% of that keeps arrows visible (snapshot + depth fix) without dominating the frame.
PROJECTILE_BILLBOARD_SCALE = 0.15
# Vertical lift: match enemy sprite center (ENEMY_SCALE*0.5) so arrows aren't drawn under terrain.
PROJECTILE_BILLBOARD_Y = ENEMY_SCALE * 0.5

# Debug toggle: render all POIs regardless of discovery state (dev/testing aid).
_debug_show_pois = os.environ.get("KINGDOM_DEBUG_SHOW_ALL_POIS", "").strip().lower() in ("1", "true", "yes")
# WK87 (Agent 09): _debug_tax_overlay / _tax_overlay_debug_last_print moved to
# game/graphics/ursina_building_ui.py with the tax-overlay functions.

# ---------------------------------------------------------------------------
# R5 Phase 2 (Agent 03): Building label display names for native Ursina text
# ---------------------------------------------------------------------------
_BUILDING_LABEL_MAP: dict[str, str] = {
    "castle": "CASTLE",
    "warrior_guild": "WARRIORS",
    "ranger_guild": "RANGERS",
    "rogue_guild": "ROGUES",
    "wizard_guild": "WIZARDS",
    "market": "MARKET",
    "blacksmith": "SMITH",
    "inn": "INN",
    "trading_post": "TRADE",
    "guard_tower": "GUARDS",
    "house": "HOUSE",
    "farm": "FARM",
    "palace": "PALACE",
    # Temples
    "temple_agrela": "AGRELA",
    "temple_dauros": "DAUROS",
    "temple_fervus": "FERVUS",
    "temple_helia": "HELIA",
    "temple_krolm": "KROLM",
    "temple_lunord": "LUNORD",
    "temple_krypta": "KRYPTA",
}

# WK87 (Agent 09): _tax_gold_overlay_held state + set_tax_gold_overlay_held /
# is_tax_gold_overlay_held / building_tax_overlay_snapshot / _prefab_local_top_y /
# _building_gold_overlay_y / _building_gold_overlay_world_y moved VERBATIM to
# game/graphics/ursina_building_ui.py and re-exported above.


def _configure_ks_overlay(ent) -> None:
    """Depth-off + on-top so labels/HP/gold overlays are not hidden by terrain or prefabs.

    WK62: delegates to ``ursina_unit_overlays.configure_ks_overlay``.
    """
    _configure_ks_overlay_impl(ent)


def _sync_ks_facing_overlay(child, facing: float) -> None:
    """Keep overlay readable when the parent billboard uses negative scale_x for facing.

    WK62: delegates to ``ursina_unit_overlays.sync_ks_facing_overlay``.
    """
    _sync_ks_facing_overlay_impl(child, facing)


def _ensure_ks_name_label(
    ent,
    attr: str,
    text: str,
    *,
    y: float = 0.55,
    scale: float = 10,
    label_color=None,
) -> None:
    """WK62: delegates to ``ursina_unit_overlays.ensure_ks_name_label``."""
    _ensure_ks_name_label_impl(ent, attr, text, y=y, scale=scale, label_color=label_color)


# WK87 (Agent 09): _sync_building_worldspace_ui / _maybe_log_tax_overlay_debug moved
# VERBATIM to game/graphics/ursina_building_ui.py and re-exported above; the
# building-sync call sites below call them as bare names resolved by that import.


def _unit_raster_px() -> int:
    return int(getattr(config, "UNIT_SPRITE_PIXELS", config.TILE_SIZE))

# ---------------------------------------------------------------------------
# Helpers imported from focused sub-modules (extracted WK41, wired WK42)
# ---------------------------------------------------------------------------
from game.graphics.ursina_environment import (
    PROJECT_ROOT,
    _environment_model_path,
    _grass_scatter_jitter,
    _grass_density_budget,
    _grass_tile_selected,
    _grass_clump_offset,
    _environment_mesh_priority,
    _dedupe_env_rels_by_stem,
    _is_grass_scatter_stem,
    _is_doodad_scatter_stem,
    _stem_is_flower_ground_scatter,
    _stem_is_log_or_mushroom_ground_scatter,
    _environment_grass_and_doodad_model_lists,
    _environment_tree_model_list,
    _scatter_model_index,
    _building_occupied_tiles,
    _apply_kenney_scatter_mesh_shading_only,
    _finalize_kenney_scatter_entity,
    _set_static_prop_fog_tint,
    _visibility_signature,
)
from game.graphics.ursina_prefabs import (
    _PREFAB_FIT_INSET,
    _building_type_str,
    _footprint_tiles,
    _is_3d_mesh_building,
    _mesh_kind_for_building,
    _building_3d_origin_y,
    _footprint_scale_3d,
    _building_height_y,
    _stage_prefab_path_candidates,
    _plot_prefab_candidates,
    _first_existing,
    _first_existing_groups,
    _resolve_construction_staged_prefab,
    _resolve_prefab_path,
    _load_prefab_instance,
)
from game.graphics.ursina_units_anim import (
    anim_clock_seconds,
    _frame_index_for_clip,
    _guard_base_clip,
    _hero_base_clip,
    _enemy_base_clip,
    _peasant_base_clip,
    _tax_collector_base_clip,
    # WK89 Round B-6 (Agent 09): the unit-anim-frame computation now lives in
    # ursina_units_anim.py. Re-export the DTO base-clip selector so any importer of
    # ``ursina_renderer._base_clip_from_dto`` keeps working.
    base_clip_from_dto as _base_clip_from_dto,
)

from game.graphics.terrain_height import get_terrain_height, is_initialized as _terrain_height_ok
from game.graphics.unit_atlas import UnitAtlasBuilder, ATLAS_SIZE, FRAME_SIZE


from game.graphics.ursina_entity_render_collab import UrsinaEntityRenderCollab
from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab

class UrsinaRenderer:
    def __init__(self, world):
        self._combat_numbers_enabled = None
        self._world = world

        # Entity mappings: simulation object id() -> Ursina Entity
        self._entities = {}
        # WK44 Stage 2: dynamic trees keyed by tile (tx,ty) for growth scaling.
        self._tree_entities: dict[tuple[int, int], Entity] = {}
        # WK46 Stage 3: log pile entities keyed by tile (tx,ty).
        self._log_stack_entities: dict[tuple[int, int], Entity] = {}
        # WK55: POI mystery "?" marker entities, keyed by POI id().
        self._poi_mystery_markers: dict[int, Entity] = {}
        # WK60 Feature 7: Bounty flag 3D entities, keyed by bounty_id.
        self._bounty_entities: dict[int, list[Entity]] = {}
        # WK61-FEAT-004: Rubble entity groups, keyed by RubbleRecord.record_id.
        self._rubble_entities: dict[int, list] = {}

        # R4: sim interpolation state for linear position interpolation
        self._frame_blend: float = 0.0
        self._frame_tick_id: int = -1

        # v1.5: parent Entity for per-tile 3D terrain meshes (see _build_3d_terrain).
        self._terrain_entity: Entity | None = None
        # WK53 R3: the heightmap-displaced ground mesh — fog shader updates target this.
        self._terrain_ground_entity: Entity | None = None
        # WK58 W8 (4.C): handle for Panda3D GeoMipTerrain when
        # KINGDOM_URSINA_GEOMIPTERRAIN=1. None when the custom Mesh path is
        # active. Renderer.update() calls handle.update_lod() once per frame
        # to refresh LOD blocks against the camera focal point.
        self._geomip_terrain_handle: object | None = None

        # WK30 debug: tile-gridline overlay entity (populated once when env flag is set).
        self._grid_debug_entity: Entity | None = None

        # Fog-of-war overlay quad (WK22): matches pygame render_fog tints per visibility tile.
        self._fog_entity: Entity | None = None
        self._fog_full_surf: pygame.Surface | None = None
        # RGBA tile buffer reused for fog rebuilds (WK22 R3 perf: avoid 22k pygame.set_at calls).
        self._fog_tile_buf: bytearray | None = None
        self._visibility_gated_terrain: list[tuple[Entity, int, int]] = []
        self._visibility_gated_terrain_by_tile: dict[tuple[int, int], list[Entity]] = {}
        self._terrain_visibility_revision_seen = -1
        self._terrain_visible_tiles_seen: set[tuple[int, int]] | None = None
        # The World the fog/visibility caches above describe. Restart swaps in
        # a new World; update() resets those caches when the identity changes.
        self._fog_world = None

        # The shared HUD owns the player status bar. Keep the old native
        # diagnostics opt-in so they cannot duplicate/overlap that bar.
        self.status_text = None
        if os.environ.get("KINGDOM_URSINA_DEBUG_STATUS", "").strip().lower() in ("1", "true", "yes"):
            self.status_text = Text(
                text="Kingdom Sim - Ursina Viewer",
                position=(-0.85, 0.40),
                scale=0.7,
                color=color.white,
                background=True,
            )
        # Mythos S1 (`scene-entities-ignore`): renderer-managed Text (mutated via
        # .text writes only) — no update/input; skip it in ursina's entity walk.
        from game.graphics.ursina_scene_ignore import mark_scene_ignore as _mark_scene_ignore
        if self.status_text is not None:
            _mark_scene_ignore(self.status_text)

        # WK22 R3: per-sim-object billboard animation (wall clock). WK66: each entry
        # also tracks "last_seq" — the sim's anim_trigger_seq we last played — so a
        # one-shot plays once per new trigger without writing back to the entity.
        self._unit_anim_state: dict = {}
        # WK68 R2 (Agent 09): renderer-owned movement-facing scratch, keyed by the
        # stable render entity_id (string). Replaces the old write-back of
        # ``_ks_facing`` / ``_ks_last_x`` onto the live sim entity (which the renderer
        # no longer holds — it reads frozen DTOs). Value: (facing, movement_anchor_x).
        self._unit_facing_state: dict[str, tuple[int, float]] = {}
        # WK66 L2: renderer-owned record of POIs force-revealed by debug mode
        # (KINGDOM_DEBUG_SHOW_ALL_POIS), keyed by stable entity_id. Replaces the
        # old renderer writes of b.is_discovered / world.visibility = SEEN.
        self._debug_revealed_pois: dict[str, bool] = {}
        # WK23: single shared GPU texture for VFX projectiles (arrow-shaped, not yellow fallback).
        self._projectile_tex = None
        # Atlas renderer: cached clips metadata per (unit_type, class_key).
        self._clips_cache: dict[tuple[str, str], dict] = {}

        # --- v1.5: base lighting for 3D meshes (flat-shaded, optional shadows) ---
        self._directional_light = None
        self._shadow_bounds_initialized = False
        self._setup_scene_lighting()

        self._terrain_fog = UrsinaTerrainFogCollab(self)
        self._entity_render = UrsinaEntityRenderCollab(self)

        # WK57 Wave 3: layer visibility state (camera layer set each frame by UrsinaApp).
        # WK80 (Agent 09): the underground RENDER state (_underground_mgr / cave-shader rev /
        # _underground_lights) was removed — its render body died in WK65 (early-return
        # _sync_underground_meshes, since deleted in WK80). The SIM-side dungeon
        # (poi_interaction._handle_dungeon) is unaffected; restore from git (WK57) to revive.
        self._camera_active_layer: int = 0  # set each frame by UrsinaApp

    def _setup_scene_lighting(self) -> None:
        """Dim gray-blue ambient + warm directional sun; directional casts shadow maps when enabled.

        Billboards keep unlit_shader + shadow-mask hide; lit 3D terrain/props use default_shader
        from UrsinaApp (lit_with_shadows when URSINA_DIRECTIONAL_SHADOWS is True).
        """
        try:
            from ursina import color as ucolor

            world = self._world
            tw, th = int(world.width), int(world.height)
            ts = float(config.TILE_SIZE)
            cx_px = tw * ts * 0.5
            cy_px = th * ts * 0.5
            cx, cz = sim_px_to_world_xz(cx_px, cy_px)

            # Slightly cool ambient so untextured meshes are not silhouette-black.
            AmbientLight(parent=scene, color=ucolor.rgba(0.34, 0.38, 0.44, 1.0))

            _shadows = bool(getattr(config, "URSINA_DIRECTIONAL_SHADOWS", False))
            sm = int(getattr(config, "URSINA_SHADOW_MAP_SIZE", 768))
            sm = max(256, min(2048, sm))

            dl = DirectionalLight(
                parent=scene,
                shadows=_shadows,
                shadow_map_resolution=Vec2(sm, sm),
                color=ucolor.rgba(0.98, 0.95, 0.88, 1.0),
            )
            # Downward angled sun toward map center (same framing as prior UrsinaApp setup).
            dl.position = Vec3(cx + 55.0, 95.0, cz + 40.0)
            dl.look_at(Vec3(cx, 0.0, cz))
            self._directional_light = dl
        except Exception:
            self._directional_light = None

    # ------------------------------------------------------------------
    # Atlas-based UV rendering (WK59 perf): single shared texture, UV offsets
    # ------------------------------------------------------------------

    def _get_cached_clips(self, unit_type: str, class_key: str) -> dict:
        """Return cached animation clips metadata. Avoids per-frame clips_for() calls."""
        cache_key = (unit_type, class_key)
        if cache_key not in self._clips_cache:
            size = _unit_raster_px()
            if unit_type == "hero":
                self._clips_cache[cache_key] = HeroSpriteLibrary.clips_for(class_key, size=size)
            elif unit_type == "enemy":
                self._clips_cache[cache_key] = EnemySpriteLibrary.clips_for(class_key, size=size)
            else:
                self._clips_cache[cache_key] = WorkerSpriteLibrary.clips_for(class_key, size=size)
        return self._clips_cache[cache_key]

    def _facing_from_dto(self, dto) -> int:
        # WK89 Round B-6 (Agent 09): pure-move to ursina_units_anim.py behind this
        # delegating wrapper. The movement scratch (``_unit_facing_state``) stays on
        # the renderer; the function reads it via ``r``. Call sites unchanged.
        from game.graphics import ursina_units_anim
        return ursina_units_anim.facing_from_dto(self, dto)

    def _compute_anim_frame(self, obj_id, entity, unit_type: str, class_key: str, base_clip_fn=None) -> tuple:
        # WK89 Round B-6 (Agent 09): pure-move to ursina_units_anim.py behind this
        # delegating wrapper. The per-entity anim-state FSM (``_unit_anim_state``) and
        # the sim-tick id (``_frame_tick_id``, the WK67 sim-tick anim clock basis) stay
        # on the renderer; the function reads them via ``r``. Call sites unchanged.
        from game.graphics import ursina_units_anim
        return ursina_units_anim.compute_anim_frame(self, obj_id, entity, unit_type, class_key, base_clip_fn)

    def _sync_unit_atlas_billboard(
        self, ent, obj_id, entity, unit_type: str, class_key: str,
        base_clip_fn, tint_col, scale_xyz, pos_xyz, shader
    ) -> None:
        """Update a unit billboard using atlas UV coords instead of per-frame texture swap."""
        if shader is sprite_unlit_shader:
            shader = unit_sprite_unlit_shader
        # Configure the generic billboard state before selecting the unit shader:
        # that helper assigns its own shader and its UV defaults.
        if not getattr(ent, "_ks_billboard_configured", False):
            ent.billboard = True
            UrsinaEntityRenderCollab.apply_pixel_billboard_settings(ent)
            ent._ks_billboard_configured = True
        atlas = UnitAtlasBuilder.get()
        atlas_tex = atlas.get_ursina_texture()

        # Set atlas texture once (on first frame or if missing)
        if getattr(ent, "_ks_atlas_tex_set", False) is False:
            # Apply shader defaults before atlas UV inputs; setting a new shader
            # afterwards would reset texture_scale/offset to its generic defaults.
            UrsinaEntityRenderCollab.set_shader_if_changed(ent, shader)
            ent.texture = atlas_tex
            ent.texture_scale = (FRAME_SIZE / ATLAS_SIZE, FRAME_SIZE / ATLAS_SIZE)
            ent._ks_atlas_tex_set = True

        # --- Phase 1: Position interpolation (runs every frame) ---
        # Advance the interpolation window on sim tick boundaries, not on
        # position change — otherwise stationary entities never converge
        # (prev stays stale and blend cycling causes visual oscillation).
        relocation_seq = int(getattr(entity, "relocation_seq", 0))
        if getattr(ent, "_ks_relocation_seq", relocation_seq) != relocation_seq:
            ent._ks_prev_sim_pos = ent._ks_curr_sim_pos = pos_xyz
            ent._ks_last_tick_id = self._frame_tick_id
        ent._ks_relocation_seq = relocation_seq
        last_tick = getattr(ent, "_ks_last_tick_id", -1)
        if last_tick != self._frame_tick_id:
            ent._ks_prev_sim_pos = getattr(ent, "_ks_curr_sim_pos", pos_xyz)
            ent._ks_curr_sim_pos = pos_xyz
            ent._ks_last_tick_id = self._frame_tick_id

        prev_sim = getattr(ent, "_ks_prev_sim_pos", pos_xyz)
        curr_sim = getattr(ent, "_ks_curr_sim_pos", pos_xyz)

        dx = curr_sim[0] - prev_sim[0]
        dy = curr_sim[1] - prev_sim[1]
        dz = curr_sim[2] - prev_sim[2]
        dist_sq = dx * dx + dy * dy + dz * dz

        if dist_sq < 0.0001 or dist_sq > 9.0:
            interp_pos = curr_sim
        else:
            t = self._frame_blend
            interp_pos = (
                prev_sim[0] + dx * t,
                prev_sim[1] + dy * t,
                prev_sim[2] + dz * t,
            )

        from game.graphics.unit_ground_anchor import anchored_center, depth_foot_fraction
        # Ursina's billboard=True uses a one-unit eye offset. Preserve that
        # existing screen projection, but anchor depth to the real ground point.
        depth_foot = (interp_pos[0], interp_pos[1] - float(scale_xyz[1]) * .5 + .025, interp_pos[2])
        if getattr(ent, "_ks_depth_foot", None) != depth_foot:
            ent.set_shader_input("unitFootWorld", depth_foot)
            ent._ks_depth_foot = depth_foot
        interp_pos = anchored_center(interp_pos, float(scale_xyz[1]), unit_type, class_key)

        if getattr(ent, "_ks_last_pos", None) != interp_pos:
            ent.position = interp_pos
            ent._ks_last_pos = interp_pos

        # --- Phase 2: Appearance updates (skippable when unchanged) ---
        clip_name, frame_idx = self._compute_anim_frame(
            obj_id, entity, unit_type, class_key, base_clip_fn
        )

        feedback = getattr(getattr(self, "_combat_vfx", None), "feedback", None)
        flash = feedback.flash(str(obj_id)) if feedback else 0.0
        ent.set_shader_input("hitFlash", flash)
        ent.set_shader_input("spriteOpacity", float(getattr(ent, "_ks_entry_opacity", 1.0)))
        appearance_key = (clip_name, frame_idx, scale_xyz)
        if getattr(ent, '_ks_last_appearance_key', None) == appearance_key:
            return
        ent._ks_last_appearance_key = appearance_key

        # Update UV offset
        uv = atlas.lookup_uv(unit_type, class_key, clip_name, frame_idx)
        new_offset = (uv[0], 1.0 - uv[1] - uv[3])
        if getattr(ent, "_ks_last_uv_offset", None) != new_offset:
            ent.texture_offset = new_offset
            ent._ks_last_uv_offset = new_offset

        # Update scale (with guard)
        if getattr(ent, "_ks_last_scale", None) != scale_xyz:
            ent.scale = scale_xyz
            ent._ks_last_scale = scale_xyz

        # Color (with guard)
        target_color = color.white if atlas_tex is not None else tint_col
        if getattr(ent, "_ks_last_color", None) != target_color:
            ent.color = target_color
            ent._ks_last_color = target_color

        UrsinaEntityRenderCollab.set_shader_if_changed(ent, shader)
        ent.set_shader_input("unitFootFraction", depth_foot_fraction(unit_type, class_key))

    # ------------------------------------------------------------------
    # Camera frustum culling helpers (WK59 perf: skip off-screen entities)
    # ------------------------------------------------------------------

    def _get_visible_tile_rect(self) -> tuple[int, int, int, int]:
        from game.graphics import ursina_frustum
        return ursina_frustum.get_visible_tile_rect(self)

    def _entity_in_view(self, sim_x, sim_y):
        from game.graphics import ursina_frustum
        return ursina_frustum.entity_in_view(self, sim_x, sim_y)

    def update(self, snapshot: "RenderSnapshot", frame: "PresentationFrameState | None" = None):
        """Called every frame by the Ursina app loop.

        WK67 Move 4 / L6: presentation timing (``sim_blend_fraction``/``sim_tick_id``)
        is no longer on the sim ``snapshot`` — it arrives on ``frame`` (a
        :class:`~game.sim.snapshot.PresentationFrameState`). ``frame`` defaults to a
        neutral ``PresentationFrameState()`` so callers that don't drive interpolation
        keep working; the real Ursina app loop always passes the engine-built frame.
        """
        if frame is None:
            from game.sim.snapshot import PresentationFrameState

            frame = PresentationFrameState()

        try:
            from game.types import HeroClass
        except Exception:
            HeroClass = None

        # WK58 Wave 5 (Agent 10) — per-stage profiling. Off by default; enable with
        # KINGDOM_URSINA_STAGE_PROFILE=1 to record per-substage ms in self._stage_ms_samples.
        # Removed/disabled by default before reporting done.
        _stage_profile = os.environ.get("KINGDOM_URSINA_STAGE_PROFILE", "0") == "1"
        if _stage_profile:
            if not hasattr(self, "_stage_ms_samples"):
                self._stage_ms_samples: dict[str, list[float]] = {}
            _stage_samples = self._stage_ms_samples
            _perf = time.perf_counter
            def _rec(name, t0):
                _stage_samples.setdefault(name, []).append((_perf() - t0) * 1000.0)
            _t0 = _perf()
        else:
            _rec = None
            _t0 = 0.0

        self._ensure_shadow_bounds_once()
        if _stage_profile: _rec("01_ensure_shadow_bounds_once", _t0); _t0 = time.perf_counter()

        # R4: cache sim interpolation state for this frame.
        # WK67 Move 4 / L6: these are presentation timing — read from ``frame``, not snapshot.
        self._frame_blend = float(getattr(frame, 'sim_blend_fraction', 0.0))
        self._frame_tick_id = int(getattr(frame, 'sim_tick_id', 0))
        self._frame_paused = bool(getattr(frame, "paused", False))
        selected = getattr(frame, "selected_hero", None)
        selected_key = getattr(selected, "hero_id", None) or getattr(selected, "entity_id", None)
        self._selected_unit_id = str(selected_key) if selected_key is not None else None

        self._render_time_ms = float(getattr(frame, "render_time_ms", getattr(snapshot, "sim_time_ms", 0)))
        self._projectile_extra_seconds = max(0.0, self._render_time_ms - float(getattr(snapshot, "sim_time_ms", 0))) / 1000.0

        # WK155 R3 (Agent 09): shared render-only gait/facing/strike resolver.
        # One per renderer session; consumes the W3-R2 DTO motion projections
        # plus the W1 landed presentation events. Never reads live entities.
        if not hasattr(self, "_motion_resolver"):
            from game.graphics.unit_motion_resolver import UnitMotionResolver
            self._motion_resolver = UnitMotionResolver()
        self._motion_resolver.begin_frame(
            tick_id=self._frame_tick_id,
            blend=self._frame_blend,
            render_time_ms=self._render_time_ms,
            sim_time_ms=int(getattr(snapshot, "sim_time_ms", 0)),
            paused=self._frame_paused,
            session_id=getattr(frame, "presentation_session_id", None),
            events=getattr(frame, "presentation_events", ()),
        )

        # WK59 perf: cache visible tile rect for frustum culling this frame
        self._frame_visible_rect = self._get_visible_tile_rect()
        if _stage_profile: _rec("02_get_visible_tile_rect", _t0); _t0 = time.perf_counter()

        world = getattr(snapshot, "world", None) or self._world
        # Restart (engine.restart_session) builds a NEW World while this renderer
        # and its terrain props persist: drop the dead session's fog caches so
        # props it explored don't stay visible. One identity compare per frame.
        if world is not self._fog_world:
            self._fog_world = world
            self._terrain_fog.reset_world_fog_state()
        fog_revision = int(getattr(snapshot, "fog_revision", 0))
        # WK68 R2 (Agent 09): feed the one-time terrain build the frozen BuildingDTOs.
        # _building_occupied_tiles reads b.grid_x/grid_y/size — now carried by the DTO.
        self._terrain_fog.build_3d_terrain(world, getattr(snapshot, "building_dtos", ()))
        # WK58 W8 (4.C): per-frame LOD refresh for the GeoMipTerrain display
        # path (env-flag gated; handle is None when the custom Mesh path is
        # active, so this is a cheap attribute read in the default case).
        _gmt = getattr(self, "_geomip_terrain_handle", None)
        if _gmt is not None:
            _gmt.update_lod()
        if _stage_profile: _rec("03_build_3d_terrain", _t0); _t0 = time.perf_counter()
        self._terrain_fog.sync_dynamic_trees(world, getattr(snapshot, "trees", ()) or ())
        if _stage_profile: _rec("04_sync_dynamic_trees", _t0); _t0 = time.perf_counter()
        self._terrain_fog.sync_log_stacks(world, getattr(snapshot, "log_stacks", ()) or ())
        if _stage_profile: _rec("05_sync_log_stacks", _t0); _t0 = time.perf_counter()
        self._terrain_fog.ensure_fog_overlay(world, fog_revision)
        if _stage_profile: _rec("06_ensure_fog_overlay", _t0); _t0 = time.perf_counter()
        self._terrain_fog.sync_visibility_gated_terrain(world, fog_revision)
        if _stage_profile: _rec("07_sync_visibility_gated_terrain", _t0); _t0 = time.perf_counter()
        self._terrain_fog.cull_terrain_chunks(self._frame_visible_rect, world)
        if _stage_profile: _rec("08_cull_terrain_chunks", _t0); _t0 = time.perf_counter()
        # WK68 R2 (Agent 09): grid-debug overlay reads b.building_type=="castle" — DTO ok.
        self._terrain_fog.ensure_grid_debug_overlay(world, getattr(snapshot, "building_dtos", ()))
        if _stage_profile: _rec("09_ensure_grid_debug_overlay", _t0); _t0 = time.perf_counter()

        walls = getattr(world, "fortifications", None)
        if walls is not None or hasattr(self, "_fortification_view"):
            if not hasattr(self, "_fortification_view"):
                from game.graphics.ursina_fortifications import FortificationView

                self._fortification_view = FortificationView()
            self._fortification_view.sync(world, walls, fog_revision, self._camera_active_layer)

        if not hasattr(self, "_combat_vfx"):
            from game.graphics.instanced_vfx_renderer import InstancedVFXRenderer
            self._combat_vfx = InstancedVFXRenderer()
            choice = getattr(self, "_combat_numbers_enabled", None)
            if choice is not None:
                self._combat_vfx.set_options(numbers=choice)
        # Built after this call, so numbers use the previous frame's heights.
        self._combat_vfx.head_lifts = getattr(
            getattr(self, "_instanced_unit_renderer", None), "head_lifts", None) or {}
        self._combat_vfx.update(snapshot, frame, active_layer=self._camera_active_layer,
                                building_entities=self._entities)
        # WK170d: procedural animated fire (prefab campfires/braziers + burning
        # roofs) — one instanced draw, presentation clock, render-only.
        if not hasattr(self, "_fire_vfx"):
            from game.graphics.ursina_fire_vfx import FireVFXRenderer
            self._fire_vfx = FireVFXRenderer()
        _vfx = self._combat_vfx
        self._fire_vfx.update(
            snapshot, frame, active_layer=self._camera_active_layer,
            building_entities=self._entities,
            roof_fn=lambda eid, _v=_vfx, _e=self._entities: _v._building_roof(eid, _e),
            burning_enabled=bool(_vfx.feedback.enabled),
        )

        # WK47 Wave 2b / Mythos S6: hardware-instanced units (snapshot → buffer
        # texture). DEFAULT ON (`inst-default-flip`): the WK123 C7 set_two_sided
        # fix solved the historical invisibility bug, and Mythos S6 closed the
        # parity gaps that blocked the flip (instanced HP bars, pooled zoom-LOD
        # name/gold labels, terrain-Y, non-uniform guard/peasant scales, WK124
        # magic/heal projectile kinds, layer gate, terrain-following shadows,
        # legacy linear sim-blend interpolation). Set KINGDOM_URSINA_INSTANCING=0
        # for the legacy per-Entity billboard fallback (kept fully working).
        # The mode is LATCHED on the first frame — no per-frame env reads and no
        # mid-session path mixing.
        if self._instancing_enabled():
            if not hasattr(self, "_instanced_unit_renderer"):
                from game.graphics.instanced_unit_renderer import InstancedUnitRenderer

                self._instanced_unit_renderer = InstancedUnitRenderer()
            active_ids: set[int] = set()
            self._sync_snapshot_buildings(snapshot, world, active_ids)
            self._sync_construction_site_outlines(snapshot)
            self._sync_selected_building_outline(frame)
            self._sync_inside_building_presentation(snapshot, frame)
            # WK67 Wave 5: forward the sim tick so the instanced anim FSM uses the
            # SAME tick basis as the legacy path (deterministic captures under
            # DETERMINISTIC_SIM; wall-clock otherwise).
            # Mythos S6: also forward the sim blend fraction (`inst-linear-interp`
            # — legacy-parity linear interpolation), the camera layer gate, and
            # the frustum test (pooled-label budget goes to on-screen units).
            unit_ids = self._instanced_unit_renderer.update(
                snapshot,
                self._frame_tick_id,
                sim_blend=self._frame_blend,
                active_layer=self._camera_active_layer,
                in_view=self._entity_in_view,
                paused=self._frame_paused,
                selected_id=self._selected_unit_id,
                feedback=self._combat_vfx.feedback,
                render_time_ms=self._render_time_ms,
                projectile_extra_seconds=self._projectile_extra_seconds,
                inside_presentation=self._inside_presentation,
                # WK155 R3: landed evidence + session identity for the shared
                # render-only motion resolver inside the instanced path.
                presentation_events=getattr(frame, "presentation_events", ()),
                presentation_session_id=getattr(frame, "presentation_session_id", None),
            )
            active_ids.update(unit_ids)
            # Mythos S4+S6 (`label-zoom-lod-pooled`): pooled name/gold Text labels
            # positioned on the instanced units; zoom-LOD culls them when zoomed
            # out (selected hero exempt). Bounded pool — C1-leak compliant.
            self._sync_instanced_unit_labels(frame)
            self._sync_selected_hero_silhouette(snapshot)
            # Projectiles draw inside ``InstancedUnitRenderer`` (wk48); skip legacy Entities.
            # Bounty markers + rubble piles are Entity-based and independent of the
            # unit-draw path, so sync them here too (same calls/order as the legacy
            # path below) — otherwise they'd vanish under instancing.
            # WK126 T8 (Agent 09): quest-giver NPC + "!" marker render via the
            # classic Entity path (WK133 PM decision of record), so — like
            # bounties — they must sync in BOTH branches.
            self._sync_snapshot_quest_givers(snapshot, active_ids)
            self._sync_snapshot_bounties(snapshot, active_ids)
            self._sync_snapshot_rubble(snapshot)
            self._update_debug_status_text(snapshot)
            self._destroy_removed_entities(active_ids)
            return

        active_ids = set()
        self._sync_snapshot_buildings(snapshot, world, active_ids)
        self._sync_construction_site_outlines(snapshot)
        self._sync_selected_building_outline(frame)
        self._sync_inside_building_presentation(snapshot, frame)
        if _stage_profile: _rec("10_sync_snapshot_buildings", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_heroes(snapshot, active_ids, HeroClass)
        if _stage_profile: _rec("12_sync_snapshot_heroes", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_enemies(snapshot, world, active_ids)
        if _stage_profile: _rec("13_sync_snapshot_enemies", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_peasants(snapshot, active_ids)
        if _stage_profile: _rec("14_sync_snapshot_peasants", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_guards(snapshot, active_ids)
        if _stage_profile: _rec("15_sync_snapshot_guards", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_tax_collector(snapshot, active_ids)
        if _stage_profile: _rec("16_sync_snapshot_tax_collector", _t0); _t0 = time.perf_counter()
        self._sync_unit_overlay_depth(snapshot)
        self._sync_selected_hero_silhouette(snapshot)
        self._sync_snapshot_quest_givers(snapshot, active_ids)
        if _stage_profile: _rec("16b_sync_snapshot_quest_givers", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_projectiles(snapshot, active_ids)
        if _stage_profile: _rec("17_sync_snapshot_projectiles", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_bounties(snapshot, active_ids)
        if _stage_profile: _rec("17b_sync_snapshot_bounties", _t0); _t0 = time.perf_counter()
        self._sync_snapshot_rubble(snapshot)
        if _stage_profile: _rec("17c_sync_snapshot_rubble", _t0); _t0 = time.perf_counter()
        self._update_debug_status_text(snapshot)
        if _stage_profile: _rec("18_update_debug_status_text", _t0); _t0 = time.perf_counter()
        self._destroy_removed_entities(active_ids)
        if _stage_profile: _rec("19_destroy_removed_entities", _t0)

    def _sync_unit_overlay_depth(self, snapshot) -> None:
        groups = (getattr(snapshot, "hero_dtos", ()), getattr(snapshot, "enemy_dtos", ()),
                  getattr(snapshot, "peasant_dtos", ()), getattr(snapshot, "guard_dtos", ()),
                  collector_dtos(snapshot))
        for group in groups:
            for dto in group:
                if dto is None: continue
                ent = self._entities.get(dto.entity_id)
                if ent is None: continue
                for attr in ("_ks_hp_bg", "_ks_hp_fg", "_ks_name_label", "_ks_gold_label", "_ks_tc_gold"):
                    child = getattr(ent, attr, None)
                    if child is None: continue
                    test = dto.entity_id != self._selected_unit_id and attr != "_ks_tc_gold"
                    if getattr(child, "_ks_depth_test", None) != test:
                        child.set_depth_test(test)
                        child._ks_depth_test = test

    def _sync_selected_hero_silhouette(self, snapshot) -> None:
        from game.graphics.selected_hero_silhouette import SelectedHeroSilhouette
        from game.graphics.combat_feedback import visible_at
        if not hasattr(self, "_selected_silhouette"):
            self._selected_silhouette = SelectedHeroSilhouette()
        hero = next((h for h in getattr(snapshot, "hero_dtos", ())
                     if h.entity_id == self._selected_unit_id), None)
        visual = None
        atlas = UnitAtlasBuilder.get()
        if (hero is not None and hero.is_alive and not hero.is_inside_building
                and self._entity_in_view(hero.x, hero.y)
                and visible_at(snapshot.world, hero.x, hero.y, hero.layer, self._camera_active_layer)):
            if self._instancing_enabled():
                visual = self._instanced_unit_renderer.selected_visual
            else:
                ent = self._entities.get(hero.entity_id)
                if ent is not None and ent.enabled:
                    offset = ent.texture_offset
                    uv = (float(offset[0]), 1.0-float(offset[1])-FRAME_SIZE/ATLAS_SIZE,
                          FRAME_SIZE/ATLAS_SIZE, FRAME_SIZE/ATLAS_SIZE)
                    if ent.scale_x < 0:
                        uv = (uv[0]+uv[2],uv[1],-uv[2],uv[3])
                    visual = (tuple(ent.position),float(ent.scale_y),uv)
        self._selected_silhouette.sync(visual,atlas.get_ursina_texture())

    def _sync_inside_building_presentation(self, snapshot, frame) -> None:
        from game.graphics.inside_building_presentation import InsideBuildingPresentation
        if not hasattr(self, "_inside_presentation"):
            self._inside_presentation = InsideBuildingPresentation()
        self._inside_presentation.update(snapshot, self._render_time_ms,
            self._camera_active_layer, getattr(frame, "presentation_session_id", 0),
            self._entities, self._selected_unit_id)

    def set_combat_numbers_enabled(self, enabled: bool) -> None:
        """Apply the session UI choice before or after native FX initialization."""
        self._combat_numbers_enabled = bool(enabled)
        effects = getattr(self, "_combat_vfx", None)
        if effects is not None:
            effects.set_options(numbers=self._combat_numbers_enabled)

    def _instancing_enabled(self) -> bool:
        """Latched instanced-unit-path gate (Mythos S6 `inst-default-flip`).

        Reads ``KINGDOM_URSINA_INSTANCING`` ONCE (default "1" = instanced; "0"
        = legacy per-Entity fallback) and latches the mode for the session —
        per-frame env reads allowed mid-session path flips, which would mix
        Entity and instanced unit state. ``getattr`` default keeps bare
        ``object.__new__`` test renderers working.
        """
        en = getattr(self, "_instancing_mode_latched", None)
        if en is None:
            from game.graphics.instanced_unit_renderer import instanced_units_env_enabled

            en = bool(instanced_units_env_enabled())
            self._instancing_mode_latched = en
            try:
                print(f"[mythos] instancing={'on' if en else 'off(legacy)'}", flush=True)
            except Exception:
                pass
        return en

    def _sync_instanced_unit_labels(self, frame) -> None:
        """Mythos S4+S6 (`label-zoom-lod-pooled`): pooled name/gold labels.

        Feeds the bounded Text pool from ``InstancedUnitRenderer.label_sources``
        (built from the SAME blended positions packed into the instance buffer)
        with the per-frame zoom ratio, the selected unit's stable id and the
        hovered unit's stable id (published by the camera phase's hover pass,
        which runs before ``update``). With ``UNIT_LABELS_ON_FOCUS_ONLY`` those
        two are the only units labelled.
        """
        iur = getattr(self, "_instanced_unit_renderer", None)
        sources = getattr(iur, "label_sources", ()) if iur is not None else ()
        pool = getattr(self, "_instanced_label_pool", None)
        if pool is None:
            from game.graphics.instanced_unit_labels import InstancedUnitLabelPool

            pool = InstancedUnitLabelPool()
            self._instanced_label_pool = pool
        zoom = float(getattr(frame, "zoom", 1.0) or 1.0)
        default_zoom = float(getattr(frame, "default_zoom", 1.0) or 1.0) or 1.0
        sel = getattr(frame, "selected_hero", None)
        selected_id = None
        if sel is not None:
            selected_id = str(
                getattr(sel, "hero_id", None) or getattr(sel, "entity_id", None) or id(sel)
            )
        # WK161 (W9): the frame's presentation-event ring + render clock feed
        # the bounded overhead motive-bark layer inside the label pool.
        pool.sync(
            sources,
            head_lifts=getattr(iur, "head_lifts", None) or {},
            zoom_ratio=zoom / default_zoom,
            selected_id=selected_id,
            hovered_id=getattr(self, "_hovered_unit_id", None),
            presentation_events=getattr(frame, "presentation_events", ()),
            render_time_ms=float(getattr(frame, "render_time_ms", 0.0) or 0.0),
            presentation_session_id=getattr(frame, "presentation_session_id", None),
        )

    def _ensure_shadow_bounds_once(self) -> None:
        if (
            not self._shadow_bounds_initialized
            and self._directional_light is not None
        ):
            try:
                self._directional_light.update_bounds(scene)
            except Exception:
                pass
            self._shadow_bounds_initialized = True

    def _sync_snapshot_buildings(self, snapshot: "SimStateSnapshot", world, active_ids: set) -> None:
        # WK91 (Agent 09): pure-moved to ursina_building_sync.sync_snapshot_buildings.
        from game.graphics import ursina_building_sync
        return ursina_building_sync.sync_snapshot_buildings(self, snapshot, world, active_ids)

    def _sync_construction_site_outlines(self, snapshot: "SimStateSnapshot") -> None:
        # wk173 G3: rope-coloured footprint under placed-but-unbuilt buildings so a
        # fresh site is visible from the frame it is placed (plot stakes alone read
        # as nothing at default zoom). Render-only; see ursina_site_outline.py.
        from game.graphics import ursina_site_outline
        return ursina_site_outline.sync_construction_site_outlines(self, snapshot)

    def _sync_selected_building_outline(self, frame: "PresentationFrameState") -> None:
        # wk203: bright ground rectangle around the selected building. Runs after the
        # building sync, whose entities it measures. See ursina_selection_outline.py.
        from game.graphics import ursina_selection_outline
        return ursina_selection_outline.sync_selected_building_outline(self, frame.selected_building)

    def _sync_snapshot_heroes(self, snapshot: "SimStateSnapshot", active_ids: set, HeroClass) -> None:
        # WK92 (Agent 09): pure-moved to ursina_unit_sync.sync_snapshot_heroes.
        from game.graphics import ursina_unit_sync
        return ursina_unit_sync.sync_snapshot_heroes(self, snapshot, active_ids, HeroClass)

    def _sync_snapshot_enemies(self, snapshot: "SimStateSnapshot", world, active_ids: set) -> None:
        # WK92 (Agent 09): pure-moved to ursina_unit_sync.sync_snapshot_enemies.
        from game.graphics import ursina_unit_sync
        return ursina_unit_sync.sync_snapshot_enemies(self, snapshot, world, active_ids)

    def _sync_snapshot_peasants(self, snapshot: "SimStateSnapshot", active_ids: set) -> None:
        # WK92 (Agent 09): pure-moved to ursina_unit_sync.sync_snapshot_peasants.
        from game.graphics import ursina_unit_sync
        return ursina_unit_sync.sync_snapshot_peasants(self, snapshot, active_ids)

    def _sync_snapshot_guards(self, snapshot: "SimStateSnapshot", active_ids: set) -> None:
        # WK92 (Agent 09): pure-moved to ursina_unit_sync.sync_snapshot_guards.
        from game.graphics import ursina_unit_sync
        return ursina_unit_sync.sync_snapshot_guards(self, snapshot, active_ids)

    def _sync_snapshot_quest_givers(self, snapshot: "SimStateSnapshot", active_ids: set) -> None:
        # WK126 T8 (Agent 09): quest-giver NPC billboard + yellow "!" offer marker.
        # Classic Entity path (PM decision) — called from BOTH update branches.
        from game.graphics import ursina_unit_sync
        return ursina_unit_sync.sync_snapshot_quest_givers(self, snapshot, active_ids)

    def _sync_snapshot_tax_collector(self, snapshot: "SimStateSnapshot", active_ids: set) -> None:
        # WK92 (Agent 09): pure-moved to ursina_unit_sync.sync_snapshot_tax_collector.
        from game.graphics import ursina_unit_sync
        return ursina_unit_sync.sync_snapshot_tax_collector(self, snapshot, active_ids)


    def _sync_snapshot_projectiles(self, snapshot: "SimStateSnapshot", active_ids: set) -> None:
        # WK90 (Agent 09): pure-moved to ursina_misc_props_sync.sync_snapshot_projectiles.
        from game.graphics import ursina_misc_props_sync
        return ursina_misc_props_sync.sync_snapshot_projectiles(self, snapshot, active_ids)

    # ------------------------------------------------------------------
    # WK60 Feature 7: Bounty flag 3D rendering
    # ------------------------------------------------------------------
    # Constants for bounty flag visual elements (read by
    # ursina_misc_props_sync.sync_snapshot_bounties via ``r._BOUNTY_*``).
    # wk173 G2: sized for the DEFAULT zoom (world units at marker scale 1.0; the
    # marker root is screen-steady scaled by placement_feedback_math.marker_screen_scale).
    # Pre-wk173 values (0.6 pole / 0.18x0.12 pennant / 0.15 world-scale text) drew a
    # ~2 px dot with an invisible "$reward" at the default zoom.
    _BOUNTY_POLE_HEIGHT = 1.5
    _BOUNTY_POLE_RADIUS = 0.05
    _BOUNTY_FLAG_SCALE = (0.75, 0.48, 0.01)
    _BOUNTY_FLAG_OFFSET_Y = 0.02  # pennant top sits just below the pole top
    _BOUNTY_TEXT_OFFSET_Y = 0.42  # reward label centre above the pole top (head-local)
    _BOUNTY_RING_DIAMETER = 0.9   # ground disc marking the exact bounty spot

    def _sync_snapshot_bounties(self, snapshot: "SimStateSnapshot", active_ids: set) -> None:
        # WK90 (Agent 09): pure-moved to ursina_misc_props_sync.sync_snapshot_bounties.
        from game.graphics import ursina_misc_props_sync
        return ursina_misc_props_sync.sync_snapshot_bounties(self, snapshot, active_ids)

    # ------------------------------------------------------------------
    # WK61-FEAT-004: Rubble rendering (destroyed building debris)
    # ------------------------------------------------------------------

    def _sync_snapshot_rubble(self, snapshot: "SimStateSnapshot") -> None:
        # WK90 (Agent 09): pure-moved to ursina_misc_props_sync.sync_snapshot_rubble.
        from game.graphics import ursina_misc_props_sync
        return ursina_misc_props_sync.sync_snapshot_rubble(self, snapshot)

    def _update_debug_status_text(self, snapshot: "SimStateSnapshot") -> None:
        if getattr(self, "status_text", None) is None:
            return
        # WK68 R2 (Agent 09): counts from the frozen DTO tuples (same values as the live
        # tuples — equal length; hero alive-filter mirrors the live read).
        heroes_alive = len([h for h in getattr(snapshot, "hero_dtos", ()) if getattr(h, "is_alive", True)])
        enemies_alive = len(getattr(snapshot, "enemy_dtos", ()))
        status_text = (
            f"Gold: {getattr(snapshot, 'gold', 0)}  |  Heroes: {heroes_alive}  |  "
            f"Enemies: {enemies_alive}  |  Buildings: {len(getattr(snapshot, 'building_dtos', ())) }"
        )
        if self.status_text.text != status_text:
            self.status_text.text = status_text


    def _destroy_removed_entities(self, active_ids: set) -> None:
        dead_ids = set(self._entities.keys()) - active_ids
        for obj_id in dead_ids:
            self._unit_anim_state.pop(obj_id, None)
            # WK68 R2 (Agent 09): drop the entity_id-keyed facing scratch too (units only;
            # a no-op miss for building/projectile keys). Prevents unbounded growth.
            self._unit_facing_state.pop(obj_id, None)
            policy = getattr(self, "_hp_bar_policy", None)
            if policy is not None:
                policy.forget(obj_id)
            ent = self._entities.pop(obj_id)
            # WK123 C1 leak fix: free the unit's detached overlay child nodes
            # (HP bar / name / gold / rest / tax-gold) BEFORE destroying the parent.
            # ursina.destroy(parent) does NOT cascade to regular .children, so the
            # overlays would otherwise orphan into scene.entities forever and the
            # per-frame entity walk would grow without bound with cumulative deaths.
            _free_entity_overlays(ent)
            import ursina

            ursina.destroy(ent)

