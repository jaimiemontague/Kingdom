"""Bounded W1 native effects: one particle draw, one glyph draw, one ghost draw.

GPU resources are initialized once. Particle bytes change only on admission;
shader time advances flight/fades. Fog uses a revision-gated one-byte tile grid.
Sixteen reusable terrain-conforming decal meshes are edited only on a new tell.
"""
from __future__ import annotations

import math
import struct
import zlib

import numpy as np
from panda3d.core import (ColorBlendAttrib, Geom, GeomEnums, GeomNode,
                          GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, NodePath, OmniBoundingVolume,
                          Shader, Texture, TransparencyAttrib)

import config
from game.graphics.combat_feedback import (
    CombatFeedback, MAX_PARTICLES, MAX_GHOSTS, MAX_NUMBERS, MAX_DECALS, visible_at,
)
from game.graphics import combat_vfx_shaders as shaders
from game.graphics.terrain_height import get_terrain_height
from game.graphics.ursina_coords import SCALE, sim_px_to_world_xz

MAX_GLYPHS = MAX_NUMBERS * 8
PARTICLE_STRIDE = 64
DECAL_GRID = 12


def _draw_node(name, capacity, texels, shader, *, subdivisions=1):
    """Allocate one fixed geometry and optional data texture at initialization."""
    from ursina import scene
    vdata = GeomVertexData(name, GeomVertexFormat.get_v3t2(), GeomEnums.UH_dynamic)
    vdata.set_num_rows((subdivisions + 1) ** 2)
    vertex, uv = GeomVertexWriter(vdata, "vertex"), GeomVertexWriter(vdata, "texcoord")
    for y in range(subdivisions + 1):
        for x in range(subdivisions + 1):
            vertex.add_data3(x / subdivisions - 0.5, y / subdivisions - 0.5, 0)
            uv.add_data2(x / subdivisions, 1.0 - y / subdivisions)
    triangles = GeomTriangles(GeomEnums.UH_static)
    row = subdivisions + 1
    for y in range(subdivisions):
        for x in range(subdivisions):
            a = y * row + x
            triangles.add_vertices(a, a + 1, a + row + 1)
            triangles.add_vertices(a, a + row + 1, a + row)
    geom = Geom(vdata)
    geom.add_primitive(triangles)
    node = GeomNode(name)
    node.add_geom(geom)
    node.set_bounds(OmniBoundingVolume())
    node.set_final(True)
    path = NodePath(node)
    path.reparent_to(scene)
    path.set_shader(shader)
    path.set_two_sided(True)
    path.set_depth_write(False)
    path.set_transparency(TransparencyAttrib.M_alpha)
    path.set_bin("transparent", 3)
    data = None
    if texels:
        data = Texture(name + "_data")
        data.setup_buffer_texture(capacity * texels, Texture.T_float, Texture.F_rgba32, GeomEnums.UH_dynamic)
        data.set_ram_image(bytes(capacity * texels * 16))
        path.set_shader_input("effectData", data)
        path.set_instance_count(0)
    else:
        path.hide()
    return path, data, vdata


class InstancedVFXRenderer:
    def __init__(self):
        self.feedback = CombatFeedback()
        self._initialized = False
        self._nodes = []
        self._decal_nodes = []
        self._decal_keys = [None] * MAX_DECALS
        self._particle_cursor = 0
        self._particle_count = 0
        self._particle_end = 0.0
        self._world = None
        self._fog_revision = -1
        self._last_time = -1.0
        self._session = None
        self._zoom_ratio = 1.0
        self._selected_id = None
        self.head_lifts = {}        # shared by the unit renderer: extra height over tall 3D bodies
        self.particle_uploads = 0
        self.particle_overwrites = 0
        self._slot_ends = [0.0] * MAX_PARTICLES
        self._building_roofs = {}

    def _ensure_initialized(self):
        if self._initialized:
            return
        from game.graphics.instanced_unit_shader import instanced_unit_shader
        from game.graphics.unit_atlas import UnitAtlasBuilder
        self._particles, self._particle_data, _ = _draw_node(
            "combat_particles", MAX_PARTICLES, 4,
            Shader.make(Shader.SL_GLSL, shaders.PARTICLE_VERTEX, shaders.PARTICLE_FRAGMENT))
        self._particles.set_attrib(ColorBlendAttrib.make(
            ColorBlendAttrib.M_add, ColorBlendAttrib.O_one, ColorBlendAttrib.O_one_minus_incoming_alpha))
        self._numbers, self._number_data, _ = _draw_node(
            "combat_numbers", MAX_GLYPHS, 3,
            Shader.make(Shader.SL_GLSL, shaders.NUMBER_VERTEX, shaders.NUMBER_FRAGMENT))
        self._numbers.set_depth_test(False)
        self._numbers.set_bin("fixed", 111)
        self._glyph_texture = self._make_glyph_texture()
        self._numbers.set_shader_input("glyphAtlas", self._glyph_texture._texture)
        self._ghosts, self._ghost_data, _ = _draw_node(
            "combat_ghosts", MAX_GHOSTS, 3, instanced_unit_shader._shader)
        # The existing unit shader uses instanceData, not the generic helper name.
        self._ghosts.set_shader_input("instanceData", self._ghost_data)
        self._atlas = UnitAtlasBuilder.get()
        self._atlas_texture = self._atlas.get_ursina_texture()
        self._ghosts.set_texture(self._atlas_texture._texture, 1)
        self._ghosts.set_bin("transparent", 2)
        self._visibility = Texture("combat_visibility")
        self._visibility.setup_2d_texture(1, 1, Texture.T_unsigned_byte, Texture.F_red)
        self._visibility.set_ram_image(bytes(1))
        self._visibility.set_minfilter(Texture.FT_nearest)
        self._visibility.set_magfilter(Texture.FT_nearest)
        decal_shader = Shader.make(Shader.SL_GLSL, shaders.DECAL_VERTEX, shaders.DECAL_FRAGMENT)
        for index in range(MAX_DECALS):
            node, _, vdata = _draw_node(f"combat_decal_{index}", 0, 0, decal_shader, subdivisions=DECAL_GRID)
            node.set_bin("transparent", 0)
            node.set_shader_input("visibilityGrid", self._visibility)
            node.set_shader_input("tileWorldSize", float(config.TILE_SIZE) / SCALE)
            self._decal_nodes.append((node, vdata))
        self._particles.set_shader_input("visibilityGrid", self._visibility)
        self._particles.set_shader_input("tileWorldSize", float(config.TILE_SIZE) / SCALE)
        self._particles.set_shader_input("effectNow", 0.0)
        self._particles.set_shader_input("activeLayer", 0.0)
        self._numbers.set_shader_input("effectNow", 0.0)
        self._nodes = [self._particles, self._numbers, self._ghosts]
        self._nodes.extend(item[0] for item in self._decal_nodes)
        for node in self._nodes:
            node.hide()
        self._initialized = True

    @staticmethod
    def _make_glyph_texture():
        import pygame
        from game.graphics.font_cache import get_font
        from game.graphics.terrain_texture_bridge import TerrainTextureBridge
        surface = pygame.Surface((24 * 13, 32), pygame.SRCALPHA)
        font = get_font(32)
        for index, character in enumerate("0123456789-+$"):
            glyph = font.render(character, True, (255, 255, 255))
            shadow = font.render(character, True, (0, 0, 0))
            x, y = index * 24 + (24 - glyph.get_width()) // 2, (32 - glyph.get_height()) // 2
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
                surface.blit(shadow, (x + dx, y + dy))
            surface.blit(glyph, (x, y))
        return TerrainTextureBridge.surface_to_texture(surface, cache_key="combat_digits_v1")

    def update(self, snapshot, frame, *, active_layer=0, building_entities=None):
        zoom = float(getattr(frame, "zoom", 1.0)) / max(0.01, float(getattr(frame, "default_zoom", 1.0)))
        self._zoom_ratio = zoom
        selected = getattr(frame, "selected_hero", None)
        self._selected_id = getattr(selected, "hero_id", None) or getattr(selected, "entity_id", None)
        self.feedback.update(snapshot, frame, active_layer=active_layer, zoom_ratio=zoom)
        if not self.feedback.enabled:
            if self._initialized:
                for node in self._nodes:
                    node.hide()
            return
        self._ensure_initialized()
        now = self.feedback.now_ms / 1000.0
        world = snapshot.world
        session = getattr(frame, "presentation_session_id", None)
        if world is not self._world or session != self._session or now < self._last_time:
            self._world, self._session = world, session
            self._particle_cursor = self._particle_count = 0
            self._particle_end = 0.0
            self._slot_ends[:] = [0.0] * MAX_PARTICLES
            self._building_roofs.clear()
            self._decal_keys[:] = [None] * MAX_DECALS
            self._fog_revision = -1
            self._visibility.setup_2d_texture(world.width, world.height, Texture.T_unsigned_byte, Texture.F_red)
        self._last_time = now
        revision = int(getattr(snapshot, "fog_revision", 0))
        if self._fog_revision != revision:
            # Rows intentionally retain sim-Y order; shader addresses integer tile coordinates.
            self._visibility.set_ram_image(np.asarray(world.visibility, dtype=np.uint8).tobytes())
            self._fog_revision = revision
        self._particles.set_shader_input("effectNow", now)
        self._particles.set_shader_input("activeLayer", float(active_layer))
        for key in tuple(self._building_roofs):
            if key not in self.feedback._building_buckets:
                del self._building_roofs[key]
        self._pack_particle_births(now, building_entities)
        if now < self._particle_end:
            self._particles.show()
            self._particles.set_instance_count(self._particle_count)
        else:
            self._particles.hide()
        self._pack_ghosts(world, active_layer)
        self._pack_numbers(world, active_layer, now)
        self._sync_decals(world, active_layer, now)

    def _building_roof(self, building_id, entities):
        """Cache actual opaque-model roof height; never move simulation footprints."""
        entity = entities.get(building_id) if entities else None
        if entity is None:
            return None
        transform = (getattr(entity, "_ks_last_position", None), getattr(entity, "_ks_last_scale", None))
        cached = self._building_roofs.get(building_id)
        if cached and cached[0] is entity and cached[1] == transform:
            return cached[2]
        from ursina import scene
        bounds = entity.get_tight_bounds(scene)
        if bounds is None:
            return None
        roof = float(bounds[1].y)
        self._building_roofs[building_id] = (entity, transform, roof)
        return roof

    def _pack_particle_births(self, now, building_entities=None):
        if not self.feedback.bursts:
            return
        buf = memoryview(self._particle_data.modify_ram_image())
        self.particle_uploads += 1
        for burst in self.feedback.bursts:
            roof = self._building_roof(burst.building_id, building_entities) if burst.building_id else None
            smoke = burst.kind in ("smoke", "dust", "death")
            # WK170d: "fire" bursts are now bright buoyant sparks; the flame body
            # itself is the procedural ursina_fire_vfx tongue over the roof.
            color = {"heal": (.25, .9, .35), "magic": (.7, .25, 1.0),
                     "smoke": (.25, .23, .22), "dust": (.6, .5, .35),
                     "death": (.65, .62, .55), "fire": (1.0, .62, .16),
                     "crit": (1.0, .85, .3)}.get(burst.kind, (1.0, .65, .2))
            for index in range(burst.count):
                # Stateless integer mixer: effects never touch simulation/global RNG.
                seed = zlib.crc32(f"{burst.seed}:{index}:{burst.kind}".encode("ascii"))
                u, v = (seed & 65535) / 65535.0, (seed >> 16) / 65535.0
                angle = u * math.tau
                if burst.kind == "fire":
                    angle = (index + u) / max(1, burst.count) * math.tau
                spread = burst.spread_px * math.sqrt(v)
                x = burst.x + math.cos(angle) * spread
                y = burst.y + math.sin(angle) * spread
                wx, wz = sim_px_to_world_xz(x, y)
                life = (1.0 + v * .4) if burst.kind == "smoke" else (.35 + v * .35)
                if burst.kind == "dust":
                    life = .7 + v * .25
                born = burst.born_ms / 1000.0
                if now >= born + life:
                    continue
                lift = 3.0 if burst.kind == "smoke" else .45
                height = (roof + (.3 if burst.kind == "smoke" else .08)) if roof is not None else get_terrain_height(wx, wz) + lift
                size = .16 + .1 * v if smoke else .055 + .035 * v
                if burst.kind == "smoke":
                    size = .35 + .1 * v
                elif burst.kind == "dust":
                    size = .32 + .12 * v
                if burst.kind == "fire":
                    size = .07 + .04 * v
                speed = .2 if smoke else .3 if burst.kind == "fire" else .8
                slot = self._particle_cursor
                if self._slot_ends[slot] > now:
                    self.particle_overwrites += 1
                self._slot_ends[slot] = born + life
                offset = slot * PARTICLE_STRIDE
                struct.pack_into("16f", buf, offset,
                                 wx, height, wz, born,
                                 math.cos(angle) * speed, .5 + v * .7, -math.sin(angle) * speed, life,
                                 *color, size, 1.0 if smoke else 2.0 if burst.kind == "fire" else 0.0, float(burst.layer),
                                 0.0 if smoke else .6 if burst.kind == "fire" else -.8, 2.5 if smoke else -.4)
                self._particle_cursor = (slot + 1) % MAX_PARTICLES
                self._particle_count = min(MAX_PARTICLES, self._particle_count + 1)
                self._particle_end = max(self._particle_end, born + life)

    def _pack_ghosts(self, world, active_layer):
        if not self.feedback.ghosts:
            self._ghosts.hide()
            return
        from game.graphics.hero_sprites import HeroSpriteLibrary
        from game.graphics.enemy_sprites import EnemySpriteLibrary
        from game.graphics.unit_atlas import FRAME_SIZE
        from game.graphics.instanced_unit_renderer import HERO_SCALE, enemy_billboard_scale, solid_model
        count = 0
        buf = memoryview(self._ghost_data.modify_ram_image())
        for ghost in self.feedback.ghosts:
            if solid_model(ghost.sprite):
                continue        # the instanced unit renderer draws the 3D body
            if not visible_at(world, ghost.x, ghost.y, ghost.layer, active_layer):
                continue
            lib = HeroSpriteLibrary if ghost.kind == "hero" else EnemySpriteLibrary
            clips = lib.clips_for(ghost.sprite, size=FRAME_SIZE)
            clip = clips.get("dead")
            if clip is None:
                continue
            age = self.feedback.now_ms - ghost.born_ms
            if ghost.kind != "hero" and age > 450.0:
                continue        # only a 3D body lies there long enough to need the rest
            # Play all shipped dead frames within the first 450ms, then hold the hero corpse.
            index = min(len(clip.frames) - 1, int(age / min(450.0, ghost.life_ms) * len(clip.frames)))
            uv = self._atlas.lookup_uv(ghost.kind, ghost.sprite, "dead", index)
            if ghost.facing < 0:
                uv = (uv[0] + uv[2], uv[1], -uv[2], uv[3])
            wx, wz = sim_px_to_world_xz(ghost.x, ghost.y)
            scale = HERO_SCALE if ghost.kind == "hero" else enemy_billboard_scale(ghost.size)
            opacity = max(.001, min(1.0, (ghost.life_ms - age) / 180.0))
            struct.pack_into("12f", buf, count * 48,
                             wx, get_terrain_height(wx, wz) + scale * .5, wz, scale,
                             *uv, scale, 0.0, opacity, 0.0)
            count += 1
        self._ghosts.set_instance_count(count)
        self._ghosts.show() if count else self._ghosts.hide()

    def _pack_numbers(self, world, active_layer, now):
        if not self.feedback.numbers:
            self._numbers.hide()
            return
        buf = memoryview(self._number_data.modify_ram_image())
        from game.graphics.instanced_unit_renderer import HERO_SCALE, enemy_billboard_scale
        from game.graphics.visual_specs import HERO_SPEC, ENEMY_SPEC
        count = 0
        for number in self.feedback.numbers:
            if not visible_at(world, number.x, number.y, number.layer, active_layer):
                continue
            prefix = {"damage": "-", "heal": "+", "gold": "$"}[number.kind]
            label = prefix + str(number.amount)
            tint = ((1.0, .35, .25) if number.crit else (1.0, .94, .85)) if number.kind == "damage" else (
                (.3, 1.0, .45) if number.kind == "heal" else (1.0, .83, .2))
            scale = .40 if number.crit else .32
            wx, wz = sim_px_to_world_xz(number.x, number.y)
            history = self.feedback._hp.get(number.entity_id)
            kind = history[3] if history else number.anchor_kind
            size = history[4] if history else 18
            unit_scale = HERO_SCALE if kind == "hero" else enemy_billboard_scale(size)
            spec = HERO_SPEC if kind == "hero" else ENEMY_SPEC
            selected = number.entity_id == self._selected_id
            name_shown = self._zoom_ratio >= .8 or selected
            if number.kind == "gold":
                lift = .35  # Killed target has no live name/bar to clear.
            elif name_shown:
                lift = spec.label_y * unit_scale + (.12 if selected else 0.0) + .36
                if selected:
                    lift += .2 * (min(2.5, max(1.15, 1.0 / max(.3, self._zoom_ratio))) - 1.0)
            else:
                lift = spec.hp_bar_y * unit_scale + .22
            lift += self.head_lifts.get(number.entity_id, 0.0)
            if number.kind == "heal":
                lift += .28
            for index, char in enumerate(label):
                glyph = "0123456789-+$".index(char)
                struct.pack_into("12f", buf, count * 48,
                                 wx, get_terrain_height(wx, wz) + unit_scale * .5, wz, number.born_ms / 1000.0,
                                 scale * .75, scale, (index - (len(label) - 1) * .5) * scale * .50, float(glyph),
                                 *tint, lift)
                count += 1
        self._numbers.set_shader_input("effectNow", now)
        self._numbers.set_instance_count(count)
        self._numbers.show() if count else self._numbers.hide()

    def _sync_decals(self, world, active_layer, now):
        for index, (node, vdata) in enumerate(self._decal_nodes):
            if index >= len(self.feedback.decals):
                node.hide()
                self._decal_keys[index] = None
                continue
            decal = self.feedback.decals[index]
            if not visible_at(world, decal.x, decal.y, decal.layer, active_layer):
                node.hide()
                continue
            key = (decal.boss_id, decal.ability_id, decal.born_ms, decal.impact)
            if self._decal_keys[index] != key:
                vertex = GeomVertexWriter(vdata, "vertex")
                uv = GeomVertexWriter(vdata, "texcoord")
                for gy in range(DECAL_GRID + 1):
                    for gx in range(DECAL_GRID + 1):
                        dx, dz = gx / DECAL_GRID * 2.0 - 1.0, gy / DECAL_GRID * 2.0 - 1.0
                        wx, wz = sim_px_to_world_xz(decal.x + dx * decal.radius_px, decal.y - dz * decal.radius_px)
                        vertex.set_data3(wx, get_terrain_height(wx, wz) + .035, wz)
                        uv.set_data2(gx / DECAL_GRID, gy / DECAL_GRID)
                node.set_shader_input("decalShape", (decal.dx, -decal.dy,
                    math.cos(math.radians(decal.angle_degrees * .5)), 1.0 if decal.shape == "circle" else 0.0))
                self._decal_keys[index] = key
            node.set_shader_input("decalTiming", (decal.born_ms / 1000.0, decal.end_ms / 1000.0, now, 1.0 if decal.impact else 0.0))
            node.show()

    def destroy(self):
        for node in self._nodes:
            node.remove_node()
        self._nodes.clear()
        self._decal_nodes.clear()
        self.feedback.clear()
        self._building_roofs.clear()
        self._initialized = False

    def presentation_diagnostics(self):
        """Read-only primitive snapshot for QA/perf tools; never normal player UI."""
        from types import MappingProxyType
        state = self.feedback
        now = state.now_ms / 1000.0
        return MappingProxyType({
            "session_id": self._session,
            "render_time_ms": state.now_ms,
            "last_event_seq": state._last_seq,
            "missed_event_sequences": state.missed_event_sequences,
            "particles_live": sum(end > now for end in self._slot_ends),
            "particle_slots": self._particle_count,
            "particle_capacity": MAX_PARTICLES,
            "particle_births_this_frame": state._births,
            "particle_births_dropped": state.dropped_births,
            "particle_overwrites": self.particle_overwrites,
            "particle_uploads": self.particle_uploads,
            "ghosts_live": len(state.ghosts), "ghosts_dropped": state.dropped_ghosts,
            "numbers_live": len(state.numbers), "numbers_dropped": state.dropped_numbers,
            "decals_live": len(state.decals), "decals_dropped": state.dropped_decals,
            "gpu_nodes": len(self._nodes),
            "tracked_units": len(state._hp),
            "building_emitters": len(state._building_buckets),
            "building_roof_cache": len(self._building_roofs),
        })

    def set_options(self, *, enabled=None, numbers=None):
        """Small08 integration seam; settings never alter events or simulation."""
        state = self.feedback
        if enabled is not None:
            state.enabled = bool(enabled)
            if not state.enabled:
                state.ghosts.clear()
                state.numbers.clear()
                state.decals.clear()
                state.flashes.clear()
                state.bursts.clear()
                state._hp.clear()
                state._hurt_seq.clear()
                state._building_buckets.clear()
                self._building_roofs.clear()
                self._particle_end = 0.0
                self._particle_cursor = self._particle_count = 0
                self._slot_ends[:] = [0.0] * MAX_PARTICLES
                if self._initialized:
                    for node in self._nodes:
                        node.hide()
        if numbers is not None:
            state.numbers_enabled = bool(numbers)
            if not state.numbers_enabled:
                state.numbers.clear()
