"""Actual neutral dispatch supplies the live full roster for plot preflight."""
from __future__ import annotations

import pygame
import pytest

from config import TILE_SIZE
from game.engine import GameEngine
from game.entities.hero import Hero
from game.entities.tax_collector import TaxCollector
from game.sim.timebase import set_time_multiplier
from game.systems.protocol import SystemContext


ROSTERS = ("heroes", "enemies", "peasants", "guards", "quest_givers")


@pytest.fixture
def engine(monkeypatch):
    engine = GameEngine(headless=True)
    engine.audio_system = None
    set_time_multiplier(1.0)
    monkeypatch.setattr(
        engine.world, "is_walkable",
        lambda x, y: 0 <= x < engine.world.width and 0 <= y < engine.world.height,
    )
    yield engine
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    _clear_global_render_caches()
    pygame.quit()


def test_current_system_context_has_every_live_placement_roster(engine):
    sim = engine.sim
    old = sim._build_system_context()
    for name in ROSTERS:
        setattr(sim, name, list(getattr(sim, name)))
    sim.buildings = list(sim.buildings)
    castle = next(b for b in sim.buildings if b.building_type == "castle")
    sim.tax_collector = TaxCollector(castle)
    current = sim._build_system_context()
    for name in (*ROSTERS, "buildings", "tax_collector"):
        assert getattr(current, name) is getattr(sim, name)
        assert getattr(current, name) is not getattr(old, name, None)
    assert current.world is sim.world


def test_legacy_context_constructor_keeps_optional_roster_defaults(engine):
    def make():
        return SystemContext([], [], [], engine.world, engine.economy, engine.sim.event_bus)

    first, second = make(), make()
    assert first.quest_givers == [] and first.tax_collector is None
    assert first.quest_givers is not second.quest_givers


@pytest.mark.parametrize("route", ["scheduler", "protocol"])
def test_actual_neutral_plot_preflight_sees_real_collector(engine, monkeypatch, route):
    sim = engine.sim
    castle = next(b for b in sim.buildings if b.building_type == "castle")
    sim.buildings = [castle]
    sim.heroes = [Hero(castle.center_x + 256, castle.center_y, "warrior")]
    sim.enemies = []
    sim.peasants = []
    sim.guards = []
    sim.quest_givers = []
    collector = TaxCollector(castle)
    sim.tax_collector = collector
    system = sim.neutral_building_system
    spot = system._find_spot(
        castle=castle, buildings=sim.buildings, size=(1, 1),
        min_r=3, max_r=10, shuffle_within_ring=False,
    )
    assert spot is not None
    monkeypatch.setattr(system, "_find_spot", lambda **_kwargs: spot)
    system._spawn_timer = system.spawn_interval_sec
    context = sim._build_system_context() if route == "protocol" else sim
    observed = []
    original = system.tick

    def observe(dt, buildings, heroes, peasants, home, **kwargs):
        # Set the exposed occupant at the actual publication boundary, after
        # earlier scheduler movement. It is absent from both legacy rosters.
        collector.x = (spot[0] + 0.5) * TILE_SIZE
        collector.y = (spot[1] + 0.5) * TILE_SIZE
        before = getattr(collector, "_relocation_seq", 0)
        passed = kwargs.get("placement_context")
        original(dt, buildings, heroes, peasants, home, **kwargs)
        plot = next(b for b in buildings if b.building_type == "house")
        observed.append((passed, before, getattr(collector, "_relocation_seq", 0)))
        assert not plot.occupies_tile(int(collector.x // TILE_SIZE), int(collector.y // TILE_SIZE))
        assert collector.castle is castle

    monkeypatch.setattr(system, "tick", observe)
    if route == "scheduler":
        previous_ms = sim._sim_now_ms
        engine.tick_simulation(0.05)
        assert sim._sim_now_ms == previous_ms + 50
    else:
        system.update(context, 0.05)

    assert len(observed) == 1
    passed, before, after = observed[0]
    assert passed is context
    assert after == before + 1
    for name in (*ROSTERS, "buildings", "tax_collector"):
        assert getattr(passed, name) is getattr(sim, name)
    assert len([b for b in sim.buildings if b.building_type == "house"]) == 1
