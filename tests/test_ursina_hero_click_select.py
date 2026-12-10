"""Hero click-select regression — drives the REAL Ursina click → pick → selection chain.

Bug (live playtest): in the default Ursina renderer, clicking a hero never
selected it (nor any other unit — only buildings, which use a world-rect path).

Root cause: a native Ursina WORLD click reaches ``handle_mousedown`` with
``event.pos`` = the floor-ray hit re-expressed as pygame-camera coords
``((wx_sim - camera_x) * zoom, ...)`` (``ursina_app_input._engine_screen_pos_for_pointer``),
but ``ursina_pick.pick_unit_at_screen`` projects the displayed sprites into
VIRTUAL HUD pixels. Since WK61-R4 the screen pick was fed ``event.pos`` and
always missed; the floor-ray ``try_select_hero``/``guard``/``peasant``/``enemy``
fallbacks did the real selecting. WK156 (8b605e43) made the screen pick
authoritative and removed those fallbacks → every unit click became a miss.

These tests use a REAL Panda3D perspective lens + camera NodePath (no stubbed
projection), the real ``UrsinaInputManager`` pointer mapping, the real floor
ray (``pick_world_xz_on_floor_y0``) and pointer router
(``_engine_screen_pos_for_pointer`` → the exact MOUSEDOWN ``pos`` run_frame
queues), the real ``InputHandler``/``EngineCommandHub``/``mouse.handle_mousedown``,
the real selection facade and the real displayed-pose ``pick_unit_at_screen``.
Only the Ursina globals (``application.base``/``camera``/``mouse``/``window``)
are swapped for that headless lens/camera.
"""
from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import Mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import math

import pygame
import pytest
import ursina
from panda3d.core import LensNode, NodePath, PerspectiveLens, Point3, Vec3
from ursina import application

from game import ursina_input_manager as uim
from game.engine import GameEngine
from game.engine_facades import selection
from game.entities import Hero, Peasant
from game.game_commands import EngineCommandHub
from game.graphics import terrain_height
from game.graphics import ursina_app_input as uai
from game.graphics import ursina_pick as up
from game.graphics.ursina_coords import sim_px_to_world_xz
from game.graphics.visual_specs import unit_visual_spec
from game.input.mouse import _ursina_unit_pick_pos
from game.input_handler import InputHandler
from game.input_manager import InputEvent
from game.sim.render_dto import unit_dto_from

# Native window != virtual HUD canvas so the window→virtual scaling is exercised.
WIN_W, WIN_H = 1280, 720
VIRT_W, VIRT_H = 1920, 1080


@pytest.fixture(autouse=True)
def _clean_click_state():
    up.clear_pending_clicks()
    up.drain_hero_pick_events()
    yield
    up.clear_pending_clicks()
    up.drain_hero_pick_events()


def _displayed_pos(ent, kind: str) -> tuple[float, float, float]:
    """Billboard center as the instanced renderer draws it on flat terrain."""
    wx, wz = sim_px_to_world_xz(float(ent.x), float(ent.y))
    return (wx, unit_visual_spec(kind).scale_y * 0.5, wz)


class _Scene:
    """Headless Ursina stand-in: real lens/camera, real pointer + click routing."""

    def __init__(self, monkeypatch, *, units=(), buildings=()):
        # --- real Panda3D camera looking down at the play area (~48° pitch) ---
        self.render = NodePath("render")
        self.cam = self.render.attach_new_node("camera")
        self.cam.set_pos(103.0, 22.0, -120.0)
        self.cam.look_at(Point3(104.0, 0.0, -100.0), Vec3(0.0, 1.0, 0.0))
        lens = PerspectiveLens()
        lens.set_aspect_ratio(WIN_W / WIN_H)
        lens.set_fov(40.0)
        lens_node = LensNode("lens", lens)
        self.mouse = SimpleNamespace(x=0.0, y=0.0, left=False, right=False)
        window = SimpleNamespace(size=(WIN_W, WIN_H), aspect_ratio=WIN_W / WIN_H)
        camera = SimpleNamespace(
            lens_node=lens_node,
            get_net_transform=self.cam.get_net_transform,
            world_position=tuple(self.cam.get_pos(self.render)),
            world_rotation=tuple(self.cam.get_hpr(self.render)),
            fov=40.0,
        )
        monkeypatch.setattr(
            application,
            "base",
            SimpleNamespace(camera=self.cam, render=self.render, camLens=lens),
            raising=False,
        )
        monkeypatch.setattr(ursina, "camera", camera, raising=False)
        monkeypatch.setattr(ursina, "mouse", self.mouse, raising=False)
        monkeypatch.setattr(ursina, "window", window, raising=False)
        monkeypatch.setattr(uim, "mouse", self.mouse)
        monkeypatch.setattr(uim, "window", window)
        # Flat floor: no heightmap refinement leaking in from other tests.
        monkeypatch.setattr(terrain_height, "is_initialized", lambda: False)

        # --- engine double wired through the REAL input/selection stack ---
        heroes = [u for k, u in units if k == "hero"]
        peasants = [u for k, u in units if k == "peasant"]
        eng = SimpleNamespace(
            hud=SimpleNamespace(
                _chat_panel=None,
                add_message=Mock(),
                handle_click=Mock(return_value=None),
                virtual_pointer_in_hud_chrome=Mock(return_value=False),
            ),
            input_manager=uim.UrsinaInputManager((VIRT_W, VIRT_H)),
            screen=pygame.Surface((VIRT_W, VIRT_H), pygame.SRCALPHA),  # fully transparent HUD
            pause_menu=SimpleNamespace(visible=False),
            paused=False,
            show_perf=False,
            debug_panel=SimpleNamespace(visible=False),
            micro_view=None,
            building_menu=SimpleNamespace(selected_building=None),
            building_panel=SimpleNamespace(visible=False, deselect=Mock(), select_building=Mock()),
            building_list_panel=SimpleNamespace(visible=False),
            build_catalog_panel=SimpleNamespace(visible=False),
            heroes=heroes,
            enemies=[],
            peasants=peasants,
            guards=[],
            tax_collector=None,
            buildings=list(buildings),
            selected_hero=None,
            selected_building=None,
            selected_peasant=None,
            selected_enemy=None,
            window_width=VIRT_W,
            window_height=VIRT_H,
            zoom=1.0,
            camera_x=0.0,
            camera_y=0.0,
            _ursina_viewer=True,
            _ursina_pointer_world_sim=None,
        )
        eng.get_game_state = lambda: {}
        eng.screen_to_world = lambda x, y: (eng.camera_x + x / eng.zoom, eng.camera_y + y / eng.zoom)
        eng.pointer_world_xy = lambda pos: GameEngine.pointer_world_xy(eng, pos)
        eng.try_ursina_select_unit_at_screen = lambda pos: selection.try_ursina_select_unit_at_screen(eng, pos)
        eng.try_select_building = lambda pos: selection.try_select_building(eng, pos)
        eng.input_handler = InputHandler(EngineCommandHub(eng))
        self.eng = eng

        # --- the renderer's displayed-pose feed (what was drawn last frame) ---
        renderer = SimpleNamespace(
            _instanced_unit_renderer=SimpleNamespace(
                label_sources=[(k, unit_dto_from(u, k), _displayed_pos(u, k)) for k, u in units]
            ),
            _camera_active_layer=0,
        )
        monkeypatch.setattr(up, "_pick_env_provider", lambda: (eng, renderer))

        # UrsinaApp owner state the pointer router reads/writes.
        self.owner = SimpleNamespace(
            engine=eng,
            input_manager=eng.input_manager,
            _pointer_cache_key=None,
            _pointer_cache_result=None,
            _pointer_cache_world_sim=None,
            _camera_active_layer=0,
        )

    def virtual_px_of(self, world_pt) -> tuple[int, int]:
        c = up._project_world_to_virtual(world_pt[0], world_pt[1], world_pt[2], VIRT_W, VIRT_H)
        assert c is not None, "test point must be in front of the camera"
        vx, vy = int(round(c[0])), int(round(c[1]))
        assert 0 <= vx < VIRT_W and 0 <= vy < VIRT_H, "test point must be on screen"
        return vx, vy

    def click_virtual(self, vpos, *, t_click: float = 1.0):
        """Native LMB at virtual pixel ``vpos``, routed exactly like ursina_app_frame.run_frame."""
        vx, vy = vpos
        self.mouse.x = (vx / VIRT_W - 0.5) * (WIN_W / WIN_H)
        self.mouse.y = 0.5 - vy / VIRT_H
        assert tuple(self.eng.input_manager.get_mouse_pos()) == (vx, vy)
        self.owner._pointer_cache_key = None
        pos, kind, _hit, _wx, _wy = uai._engine_screen_pos_for_pointer(self.owner)
        assert kind == "world", "click must land on the 3D map, not HUD chrome"
        up.note_pending_click(t_click, (vx, vy))
        self.eng.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=pos))
        return pos


def test_world_click_on_displayed_hero_selects_it(monkeypatch):
    hero = Hero(3200.0, 3264.0, hero_class="warrior")
    scene = _Scene(monkeypatch, units=[("hero", hero)])
    vpos = scene.virtual_px_of(_displayed_pos(hero, "hero"))

    event_pos = scene.click_virtual(vpos, t_click=42.5)

    # Fixture sanity: the MOUSEDOWN pos really is in a different space from the
    # virtual pixel (projected sim coords) — the mismatch the regression hid in.
    assert math.dist(event_pos, vpos) > 200.0
    assert scene.eng.selected_hero is hero
    assert scene.eng.selected_building is None
    scene.eng.building_panel.deselect.assert_called()
    # The successful hero pick feeds double-click follow with the real click meta.
    assert up.drain_hero_pick_events() == [(hero.hero_id, 42.5, vpos)]


def test_world_click_on_displayed_peasant_selects_it(monkeypatch):
    """Same shared pick path for non-hero units (peasant/guard/enemy/tax collector)."""
    hero = Hero(3000.0, 3000.0, hero_class="ranger")
    peasant = Peasant(3330.0, 3220.0)
    scene = _Scene(monkeypatch, units=[("hero", hero), ("peasant", peasant)])
    scene.eng.selected_hero = hero

    scene.click_virtual(scene.virtual_px_of(_displayed_pos(peasant, "peasant")))

    assert scene.eng.selected_peasant is peasant
    assert scene.eng.selected_hero is None


def test_world_click_on_building_keeps_world_hit_fallback(monkeypatch):
    """No unit under the pointer → buildings still resolve from the floor-ray world hit."""
    ground = (98.0, 0.0, -98.0)  # sim (3136, 3136)
    building = SimpleNamespace(get_rect=lambda: pygame.Rect(3104, 3104, 64, 64))
    far_hero = Hero(3500.0, 3500.0, hero_class="warrior")
    scene = _Scene(monkeypatch, units=[("hero", far_hero)], buildings=[building])

    scene.click_virtual(scene.virtual_px_of(ground))

    assert scene.eng.selected_building is building
    scene.eng.building_panel.select_building.assert_called_once_with(building, scene.eng.heroes)
    assert scene.eng.selected_hero is None


def test_world_click_on_empty_ground_clears_selection(monkeypatch):
    hero = Hero(3200.0, 3264.0, hero_class="warrior")
    scene = _Scene(monkeypatch, units=[("hero", hero)])
    scene.eng.selected_hero = hero

    scene.click_virtual(scene.virtual_px_of((96.0, 0.0, -94.0)))  # open ground, ~6 wu from the hero

    assert scene.eng.selected_hero is None
    assert up.drain_hero_pick_events() == []


def test_unit_pick_pos_falls_back_without_a_pointer_source():
    assert _ursina_unit_pick_pos(SimpleNamespace(), (7, 9)) == (7, 9)
    c = SimpleNamespace(input_manager=SimpleNamespace(get_mouse_pos=lambda: (640.4, 360.6)))
    assert _ursina_unit_pick_pos(c, (7, 9)) == (640, 360)
