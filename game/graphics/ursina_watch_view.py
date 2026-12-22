"""Pinned-hero camera. The world stays on the GPU, behind a window in the HUD."""

from __future__ import annotations

import math

import pygame

from game.graphics.terrain_height import get_terrain_height
from game.graphics.ursina_coords import SCALE, sim_px_to_world_xz


# Fixed, north-up framing independent of the player's pan, orbit and zoom.
_WIDTH = 6.0  # tiles
_PITCH = math.radians(55)
_RADIUS = math.ceil(_WIDTH / 2) + 4  # include tall props and building footprints


class HeroWatchView:
    def __init__(self, base, renderer):
        self._base = base
        self._renderer = renderer
        self._buffer = None
        self._quad = None
        self._hero = None
        self._key = None
        self._layout = None
        self._sample_ms = 0
        self._failed = False

    def _create_camera(self):
        from panda3d.core import Camera, FrameBufferProperties, OrthographicLens, Texture as PandaTexture
        from ursina import Entity, Texture, camera
        from ursina.shaders import unlit_shader

        # One reusable 2x target. Resizing the sidebar changes the film and
        # quad, never allocates another buffer or copies pixels back to Python.
        # Stencil and edge smoothing as in the main window, for the 3D characters.
        window = self._base.win.get_fb_properties()
        wanted = FrameBufferProperties()
        wanted.set_rgba_bits(8, 8, 8, 8)
        wanted.set_depth_bits(24)
        wanted.set_stencil_bits(window.get_stencil_bits())
        wanted.set_multisamples(window.get_multisamples())
        target = self._base.win.make_texture_buffer("hero-watch", 484, 320, PandaTexture("hero-watch"), False, wanted)
        if target is None:
            raise RuntimeError("could not allocate the watch camera buffer")
        self._buffer = target
        target.set_sort(-100)
        target.set_clear_color((0.12, 0.15, 0.20, 1))
        target.set_clear_color_active(True)
        self._lens = OrthographicLens()
        self._lens.set_near_far(0.1, 50)
        self._camera = self._base.render.attach_new_node(Camera("hero-watch", self._lens))
        target.make_display_region().set_camera(self._camera)
        self._quad = Entity(
            parent=camera.ui, model="quad", texture=Texture(target.get_texture(), filtering=True),
            shader=unlit_shader, add_to_scene_entities=False,
        )
        # The pygame HUD is in the transparent bin. Its frame, chat and any
        # modal above the cutout must always draw over this opaque picture.
        self._quad.set_bin("background", 0)
        self._quad.set_depth_test(False)
        self._quad.set_depth_write(False)

    def _hide(self):
        if self._key is not None:
            self._quad.hide()
            self._buffer.set_active(False)
            self._key = None

    def prepare(self, engine, snapshot) -> tuple[int, int, int, int] | None:
        """Resolve the pin before scene culling, using the renderer's snapshot."""
        hud = engine.hud
        pin = hud._pin_slot
        self._hero = None
        if (pin.hero_id and (hud._watch_card_expanded or pin._just_pinned)
                and not engine.screenshot_hide_ui and not self._failed):
            self._hero = next(
                (h for h in snapshot.hero_dtos if h.entity_id == pin.hero_id and h.hp > 0), None
            )
        if self._hero is None:
            self._hide()
            return None
        self._now = snapshot.sim_time_ms
        self._center = self._hero.inside_building_center or (self._hero.x, self._hero.y)
        tx, ty = int(self._center[0] / SCALE), int(self._center[1] / SCALE)
        return tx - _RADIUS, ty - _RADIUS, tx + _RADIUS, ty + _RADIUS

    def _focus_point(self):
        # Match the interpolated sprite, not the next sim tick. The label feed
        # starts with visible heroes and carries the exact GPU positions.
        hero = self._hero
        if not hero.is_inside_building:
            units = getattr(self._renderer, "_instanced_unit_renderer", None)
            if units is not None:
                for kind, dto, pos in units.label_sources:
                    if kind != "hero":
                        break
                    if dto.entity_id == hero.entity_id:
                        return pos
            else:
                entity = self._renderer._entities.get(hero.entity_id)
                if entity is not None and entity.enabled:
                    return entity.position
        # Heroes disappear inside. Keep their building in view instead.
        x, z = sim_px_to_world_xz(*self._center)
        return x, get_terrain_height(x, z) + 0.9, z

    def present(self, surface: pygame.Surface, hud, rect: pygame.Rect | None, hz: float) -> None:
        """Place the texture at the actual HUD slot and sample at watch-card cadence."""
        hero = self._hero
        if hero is None or rect is None or rect.width <= 4 or rect.height <= 4:
            self._hide()
            hud.watch_card_map_world_center = hud.watch_card_map_world_wh = None
            return
        if self._buffer is None:
            try:
                self._create_camera()
            except Exception as exc:
                if self._buffer is not None:
                    self._base.graphicsEngine.remove_window(self._buffer)
                self._failed = True
                print(f"[hero-watch] camera unavailable: {exc!r}", flush=True)
                return

        layout = (surface.get_size(), tuple(rect))
        if layout != self._layout:
            width, height = surface.get_size()
            self._quad.scale = (rect.width / height, rect.height / height)
            self._quad.position = (
                (rect.centerx - width / 2) / height, (height / 2 - rect.centery) / height, 0,
            )
            self._film_height = _WIDTH * rect.height / rect.width
            self._lens.set_film_size(_WIDTH, self._film_height)
            self._layout = layout

        key = (hero.entity_id, hero.layer, hero.inside_building_id, layout)
        due = (key != self._key or hz <= 0 or self._now < self._sample_ms
               or self._now - self._sample_ms >= 1000 / hz)
        self._buffer.set_active(due)
        if due:
            x, y, z = self._focus_point()
            self._camera.set_pos(x, y + 20 * math.sin(_PITCH), z - 20 * math.cos(_PITCH))
            self._camera.look_at(x, y, z)
            self._quad.show()
            self._key = key
            self._sample_ms = self._now
            # Map clicks to the displayed sample, including foreshortening.
            hud.watch_card_map_world_center = self._center
            hud.watch_card_map_world_wh = (_WIDTH * SCALE, self._film_height * SCALE / math.sin(_PITCH))

        surface.fill((0, 0, 0, 0), rect)
        pygame.draw.rect(surface, (109, 92, 65), rect, 1)
        pygame.draw.rect(surface, (34, 30, 38), rect.inflate(-2, -2), 1)
