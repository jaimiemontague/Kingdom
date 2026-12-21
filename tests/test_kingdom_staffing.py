"""Player speed and collector routes."""
from types import SimpleNamespace

import pygame
import pytest

import config
from game.engine import GameEngine
from game.entities import Hero
from game.entities.tax_collector import CollectorState
from game.sim.relocation import unit_roster
from game.sim.tax_collection import collector_target
from game.sim.timebase import get_time_multiplier, set_time_multiplier
from game.ui.speed_control import SPEED_SYMBOLS, SPEED_TIERS, SpeedControlBar


@pytest.fixture
def engine():
    game = GameEngine(headless=True)
    game.audio_system = None
    yield game
    set_time_multiplier(config.DEFAULT_SPEED_TIER)
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    _clear_global_render_caches()
    pygame.quit()


def test_speed_buttons_advance_the_clock_as_labeled(engine):
    assert get_time_multiplier() == config.SPEED_NORMAL == 1.0
    bar = SpeedControlBar(SimpleNamespace())
    bar.set_rect(pygame.Rect(0, 0, 208, 50))
    for index, (speed, symbol) in enumerate(zip(SPEED_TIERS, SPEED_SYMBOLS)):
        assert bar.handle_click((index * 42 + 20, 15))
        assert get_time_multiplier() == speed
        expected = 0 if symbol == "II" else float(symbol.removesuffix("x"))
        start = engine.sim._sim_now_ms
        for _ in range(60):
            engine.tick_simulation(1 / 60)
        elapsed = engine.sim._sim_now_ms - start
        assert abs(elapsed - expected * 1000) <= engine._FIXED_SIM_DT * 1000


def test_collector_groups_round_up_and_keep_initial_service(monkeypatch):
    monkeypatch.setattr(config, "HEROES_PER_TAX_COLLECTOR", 3)
    assert [collector_target(n) for n in range(8)] == [1, 1, 1, 1, 2, 2, 2, 3]


def test_collectors_split_stops_and_return_gold_once(engine, monkeypatch):
    monkeypatch.setattr(config, "HEROES_PER_TAX_COLLECTOR", 1)
    sim = engine.sim
    sim.heroes = [Hero(200, 200), Hero(240, 200)]
    # Isolate the deposits from the town's ongoing passive production.
    shops = [b for b in sim.buildings if hasattr(b, "can_hire")]
    sim.buildings[:] = [sim.tax_collector.castle, *shops]
    for b in shops:
        b.add_tax_gold(11)
    events = []
    sim.event_bus.subscribe("tax_delivered", events.append)
    start = sim.economy.player_gold
    engine.update(.05)
    a, b = sim.tax_collectors
    stops = [stop for tc in (a, b) for stop in [tc.target_guild, *tc.guilds_to_visit]]
    assert len(stops) == len(set(stops)) == len(shops)
    assert a.target_guild is not None and b.target_guild is not None
    assert {w for key, w in unit_roster(sim) if key.startswith("tax_collector")} == {a, b}
    assert [d.entity_id for d in engine.build_snapshot().tax_collector_dtos] == [a.entity_id, b.entity_id]
    assert a.entity_id != b.entity_id
    engine.selected_hero = b
    assert engine.selected_hero is b
    # Track both real return paths, including the retiring collector.
    for _ in range(200):
        if b.carried_gold:
            break
        engine.update(.05)
    assert b.carried_gold > 0
    assert engine.get_game_state()["pending_tax_breakdown"]["collector"] == a.carried_gold + b.carried_gold
    sim.heroes[-1].hp = 0
    engine.update(.05)
    assert b.state == CollectorState.RETURNING or b not in sim.tax_collectors
    for _ in range(300):
        if len(sim.tax_collectors) == 1 and sim.economy.total_tax_collected >= 11 * len(shops):
            break
        engine.update(.05)
    assert sim.tax_collectors == [a]
    assert engine.selected_hero is None
    assert sum(event["amount"] for event in events) == sim.economy.total_tax_collected
    assert sim.economy.player_gold - start == 11 * len(shops)
