"""Restart must not leak the dead session's explored doodads into the new one.

Bug (Jaimie, 2026-12): after a defeat -> Restart, terrain doodads (rocks, rock
spires, grass, path stones...) revealed by fog-of-war exploration in the
PREVIOUS session were still visible in the new session.

Root cause: ``engine.restart_session`` builds a NEW ``World`` (same
``SIM_SEED`` => identical tiles, so the Ursina terrain props are built once and
reused), but the renderer's fog caches outlived the session.
``sync_visibility_gated_terrain`` takes a delta path keyed on
``_terrain_visible_tiles_seen`` — the OLD world's currently-VISIBLE set — so a
prop on a tile the dead session had explored (SEEN, not VISIBLE) was never
revisited and kept ``enabled=True``. The fog-texture cache
(``_fog_revision_seen``) had the same shape: a new-session fog revision equal
to the dead session's last one skipped the re-upload.

Fix: ``UrsinaRenderer.update`` resets the world-keyed fog caches
(``UrsinaTerrainFogCollab.reset_world_fog_state``) on the first frame a
different ``World`` object arrives — one identity compare per frame.

Headless: real ``GameEngine`` snapshots/frames go through the REAL
``UrsinaRenderer.update`` terrain/fog block (terrain build stubbed, frustum
rect = whole map) with fake prop entities; the frame ends at the first
GPU-bound stage (combat VFX). Pattern: tests/test_terrain_perf.py fakes +
tests/test_wk160_outcome_reset.py restart flow.
"""

from __future__ import annotations

import pygame
import pytest

import config
import game.graphics.ursina_fog_overlay as ufo
import game.graphics.ursina_frustum as ursina_frustum
import game.graphics.ursina_terrain_fog_visibility as tfv
from config import DEFAULT_SPEED_TIER
from game.engine import GameEngine
from game.graphics.ursina_renderer import UrsinaRenderer
from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab
from game.sim.timebase import set_sim_now_ms, set_time_multiplier
from game.world import Visibility

FOG_BATCH = 8  # production static props are batched per 8x8 fog cell, anchored at its center


@pytest.fixture(autouse=True)
def headless_env(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    # The sun and the scene's shader inputs need a window.
    from game.graphics import ursina_sun_sync, world_model_node

    monkeypatch.setattr(ursina_sun_sync, "sync_sun", lambda *a: None)
    monkeypatch.setattr(world_model_node, "set_sight", lambda *a: None)
    # Tint writes need a real ursina color; only enabled-state matters here.
    monkeypatch.setattr(tfv, "_set_static_prop_fog_tint", lambda *a, **k: None)
    # Frustum = whole map, so prop.enabled == fog bit.
    monkeypatch.setattr(
        ursina_frustum, "get_visible_tile_rect", lambda r: (0, 0, 10_000, 10_000)
    )
    # The real terrain build needs a GPU; props are tracked by hand below.
    monkeypatch.setattr(UrsinaTerrainFogCollab, "build_3d_terrain", lambda self, w, b: None)
    yield
    set_time_multiplier(DEFAULT_SPEED_TIER)
    set_sim_now_ms(0)
    pygame.quit()


class _Prop:
    """Stand-in for a terrain doodad / static fog-batch parent Entity."""

    def __init__(self) -> None:
        self.enabled = True
        self.render_queue = 0


class _FrameStop(Exception):
    pass


class _StopAtCombatVfx:
    """First GPU-bound stage after the terrain/fog block: end the frame there."""

    def update(self, *args, **kwargs):
        raise _FrameStop


class _GroundStub:
    def __init__(self) -> None:
        self.inputs: dict = {}

    def setShaderInput(self, name, value) -> None:  # noqa: N802 - Panda API name
        self.inputs[name] = value


class _FogTexStub:
    filtering = False
    _texture = object()


def _bare_renderer(engine: GameEngine, *, fog_texture: bool = False):
    """A bare UrsinaRenderer carrying the state its terrain/fog block reads, with
    one fake prop per production fog-batch anchor tile. Returns (renderer, props)."""
    r = object.__new__(UrsinaRenderer)
    r._world = engine.sim.world
    r._fog_world = None
    r._entities = {}
    r._camera_active_layer = 0
    r._shadow_bounds_initialized = True
    r._directional_light = None
    r._grid_debug_entity = None
    r._fog_entity = None
    r._fog_tile_buf = None
    r._fog_full_surf = None
    # ``_terrain_entity`` None keeps ensure_fog_overlay (GPU texture upload) out
    # of the prop test; the fog-texture test stubs the upload instead.
    r._terrain_entity = object() if fog_texture else None
    r._terrain_ground_entity = _GroundStub() if fog_texture else None
    r._tree_entities = {}
    r._log_stack_entities = {}
    r._visibility_gated_terrain = []
    r._visibility_gated_terrain_by_tile = {}
    r._terrain_visibility_revision_seen = -1
    r._terrain_visible_tiles_seen = None
    r._combat_vfx = _StopAtCombatVfx()
    r._terrain_fog = UrsinaTerrainFogCollab(r)
    world = engine.sim.world
    props: dict[tuple[int, int], _Prop] = {}
    for ty in range(FOG_BATCH // 2, world.height, FOG_BATCH):
        for tx in range(FOG_BATCH // 2, world.width, FOG_BATCH):
            prop = _Prop()
            props[(tx, ty)] = prop
            r._terrain_fog.track_visibility_gated_terrain(prop, tx, ty)
    r._terrain_fog._build_terrain_chunks()
    return r, props


def _render_frame(r, engine: GameEngine) -> None:
    """One production render frame through the real terrain/fog block."""
    snapshot = engine.build_snapshot()
    frame = engine.build_presentation_frame()
    with pytest.raises(_FrameStop):
        r.update(snapshot, frame)


def _tick(engine: GameEngine, r, ticks: int) -> None:
    for _ in range(ticks):
        engine.update(0.05)
        _render_frame(r, engine)


def _explore_far_from_castle(engine: GameEngine, r) -> None:
    """A hero-sized revealer walks a long diagonal away from the castle (the same
    ``World.update_visibility`` call the sim fog pass makes), so the walked tiles
    end up SEEN (explored, no longer in view)."""
    world = engine.sim.world
    castle = next(b for b in engine.buildings if getattr(b, "building_type", None) == "castle")
    ts = float(config.TILE_SIZE)
    for step in range(60):
        hx = castle.center_x + step * ts
        hy = castle.center_y + step * ts * 0.5
        world.update_visibility([(castle.center_x, castle.center_y, 10), (hx, hy, 7)])
        engine.sim._fog_revision += 1
        _render_frame(r, engine)


def _vis(world, tile) -> Visibility:
    tx, ty = tile
    return world.visibility[ty][tx]


def test_restart_hides_doodads_explored_in_the_dead_session(monkeypatch):
    resets = []
    original_reset = UrsinaTerrainFogCollab.reset_world_fog_state

    def _spy_reset(self):
        resets.append(self)
        return original_reset(self)

    monkeypatch.setattr(UrsinaTerrainFogCollab, "reset_world_fog_state", _spy_reset)

    engine = GameEngine(headless=True)
    r, props = _bare_renderer(engine)
    _tick(engine, r, 20)
    _explore_far_from_castle(engine, r)
    _tick(engine, r, 20)
    old_world = engine.sim.world

    # Precondition: the dead session shows doodads on tiles it explored.
    explored_shown = [
        t for t, p in props.items() if _vis(old_world, t) == Visibility.SEEN and p.enabled
    ]
    assert len(explored_shown) >= 5, "exploration walk should leave SEEN doodads on screen"
    resets_in_dead_session = len(resets)

    engine.restart_session()
    new_world = engine.sim.world
    assert new_world is not old_world
    # Premise for reusing the built terrain props: same seed => identical tiles.
    assert [list(map(int, row)) for row in new_world.tiles] == [
        list(map(int, row)) for row in old_world.tiles
    ]
    _tick(engine, r, 20)

    leaked = [
        t for t in explored_shown if _vis(new_world, t) == Visibility.UNSEEN and props[t].enabled
    ]
    assert not leaked, (
        f"{len(leaked)} doodad(s) explored in the dead session are still shown in the "
        f"restarted session on tiles it has not explored: {leaked[:8]}"
    )
    for tile, prop in props.items():
        assert prop.enabled is (_vis(new_world, tile) != Visibility.UNSEEN), tile
    # Steady state stays cheap: one reset per World (first frame), never per frame.
    assert resets_in_dead_session == 1
    assert len(resets) == 2, "exactly one reset for the new World"

    # A restarted session looks exactly like a fresh launch on the same World.
    fresh, fresh_props = _bare_renderer(engine)
    _render_frame(fresh, engine)
    assert {t: p.enabled for t, p in props.items()} == {
        t: p.enabled for t, p in fresh_props.items()
    }


def test_restart_reuploads_fog_texture_even_when_revisions_collide(monkeypatch):
    """Ground fog: the dead session's last fog revision can equal one the new
    session reaches; the revision early-out must not keep the old grid."""
    uploaded = []
    original_write = ufo.write_fog_rgba

    def _spy_write(buf, visibility, *args, **kwargs):
        uploaded.append(visibility)
        return original_write(buf, visibility, *args, **kwargs)

    monkeypatch.setattr(ufo, "write_fog_rgba", _spy_write)
    monkeypatch.setattr(
        ufo.TerrainTextureBridge,
        "refresh_surface_texture",
        lambda surf, *, cache_key: _FogTexStub(),
    )

    engine = GameEngine(headless=True)
    r, _props = _bare_renderer(engine, fog_texture=True)
    _tick(engine, r, 5)
    _explore_far_from_castle(engine, r)
    old_world = engine.sim.world
    dead_rev = int(engine.sim._fog_revision)
    assert uploaded and uploaded[-1] is old_world.visibility

    engine.restart_session()
    engine.sim._fog_revision = dead_rev  # collide with the dead session's last revision
    uploaded.clear()
    _render_frame(r, engine)

    assert uploaded, "restart must rebuild the fog texture from the new World"
    assert uploaded[-1] is engine.sim.world.visibility


def test_reset_world_fog_state_restores_construction_values():
    class _R:
        pass

    r = _R()
    r._terrain_visibility_revision_seen = 41
    r._terrain_visible_tiles_seen = {(1, 1)}
    r._fog_revision_seen = 41
    collab = UrsinaTerrainFogCollab(r)
    collab._last_cull_fog_revision = 41
    collab._last_growth_by_tile = {(2, 2): 1.0}

    collab.reset_world_fog_state()

    assert r._terrain_visibility_revision_seen == -1
    assert r._terrain_visible_tiles_seen is None
    assert r._fog_revision_seen == -1
    assert collab._last_cull_fog_revision == -1
    assert collab._last_growth_by_tile is None
