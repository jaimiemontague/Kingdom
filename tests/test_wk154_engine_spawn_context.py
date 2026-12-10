"""Actual scheduler/SimEngine dispatch supplies current first-wave geometry."""
from __future__ import annotations

import pygame
import pytest

from config import MAP_HEIGHT, MAP_WIDTH, TILE_SIZE
from game.engine import GameEngine
from game.entities.enemy import SkeletonArcher
from game.sim.timebase import set_time_multiplier
from game.systems import spawner as spawner_module


PREFERRED = (
    (MAP_WIDTH // 2) * TILE_SIZE + TILE_SIZE // 2,
    (MAP_HEIGHT // 2 - 10) * TILE_SIZE + TILE_SIZE // 2,
)


@pytest.fixture
def engine(monkeypatch):
    # Older standalone spawner tests replace this module reference directly.
    monkeypatch.setattr(spawner_module, "SkeletonArcher", SkeletonArcher)
    engine = GameEngine(headless=True)
    engine.audio_system = None
    set_time_multiplier(1.0)
    monkeypatch.setattr(
        engine.world, "is_walkable",
        lambda x, y: 0 <= x < engine.world.width and 0 <= y < engine.world.height,
    )
    engine.sim.spawner.initial_no_spawn_ms = 0
    engine.sim.spawner.first_wave_interval_ms = 1
    engine.sim.spawner.spawn_interval = 1_000_000
    yield engine
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    _clear_global_render_caches()
    pygame.quit()


def _castle(engine):
    return next(b for b in engine.buildings if b.building_type == "castle")


def _palace_at_first_point(engine):
    palace = engine.building_factory.create("palace", MAP_WIDTH // 2 - 1, MAP_HEIGHT // 2 - 12)
    assert palace is not None and palace.size == (3, 3)
    palace.is_constructed = True
    palace.construction_started = True
    palace.hp = palace.max_hp
    return palace


def _tick(engine):
    before_ms, before_tick = engine.sim._sim_now_ms, engine._sim_tick_counter
    engine.tick_simulation(.05)
    assert engine.sim._sim_now_ms == before_ms + 50
    assert engine._sim_tick_counter == before_tick + 1


def test_actual_engine_first_spawn_obeys_replaced_current_building_list(engine, monkeypatch):
    castle = _castle(engine)
    palace = _palace_at_first_point(engine)
    current = [castle, palace]
    engine.buildings = current  # Replacement occurs after spawner construction.
    seen = []
    spawn = engine.sim.spawner.spawn

    def observe(dt, *, buildings=None, **kw):
        seen.append(buildings)
        return spawn(dt, buildings=buildings, **kw)

    monkeypatch.setattr(engine.sim.spawner, "spawn", observe)
    _tick(engine)
    assert len(seen) == 1 and seen[0] is current
    assert len(engine.enemies) == 1 and isinstance(engine.enemies[0], SkeletonArcher)
    enemy = engine.enemies[0]
    assert (enemy.x, enemy.y) != PREFERRED
    gx, gy = engine.world.world_to_grid(enemy.x, enemy.y)
    assert engine.world.is_walkable(gx, gy)
    assert not any(b.occupies_tile(gx, gy) for b in current)
    assert engine.sim.spawner.total_spawned == 1


def test_actual_engine_keeps_legal_preferred_first_point_exact(engine):
    engine.buildings = [_castle(engine)]
    _tick(engine)
    assert len(engine.enemies) == 1 and isinstance(engine.enemies[0], SkeletonArcher)
    assert (engine.enemies[0].x, engine.enemies[0].y) == PREFERRED
    assert engine.sim.spawner.total_spawned == 1


def test_actual_engine_no_space_defers_then_uses_new_geometry_without_duplicate(engine, monkeypatch):
    castle = _castle(engine)
    engine.buildings = [castle, _palace_at_first_point(engine)]
    spawner = engine.sim.spawner
    rng_before = spawner.rng.getstate()
    monkeypatch.setattr(engine.world, "is_walkable", lambda x, y: False)
    _tick(engine)
    assert engine.enemies == []
    assert not spawner._spawned_first_wave_archer
    assert spawner.total_spawned == 0 and spawner.wave_number == 1
    assert spawner._pending_spawns == [] and spawner.rng.getstate() == rng_before
    assert spawner.spawn_timer >= 50

    engine.buildings = [castle]  # The next update must see this replacement.
    monkeypatch.setattr(
        engine.world, "is_walkable",
        lambda x, y: 0 <= x < engine.world.width and 0 <= y < engine.world.height,
    )
    _tick(engine)
    assert len(engine.enemies) == 1 and isinstance(engine.enemies[0], SkeletonArcher)
    assert (engine.enemies[0].x, engine.enemies[0].y) == PREFERRED
    assert spawner.total_spawned == 1 and spawner._spawned_first_wave_archer
    assert spawner._pending_spawns == []
    _tick(engine)
    assert len(engine.enemies) == 1 and spawner.total_spawned == 1
