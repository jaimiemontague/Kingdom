"""Player speed controls and the simulation clock."""
from types import SimpleNamespace

import pygame
import pytest

import config
from game.engine import GameEngine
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
