from __future__ import annotations

import pygame
import pytest

from game.engine import GameEngine
from game.sim.timebase import set_sim_now_ms
from tools.screenshot_scenarios import Shot, get_scenario


@pytest.fixture(autouse=True)
def _pygame_session():
    set_sim_now_ms(0)
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()
    set_sim_now_ms(0)


def test_wk147_goto_flag_verify_scenario_registers_visual_proof_shots() -> None:
    engine = GameEngine(headless=True, headless_ui=True)

    shots = get_scenario(engine, "wk147_goto_flag_verify", seed=3)

    assert all(isinstance(shot, Shot) for shot in shots)
    assert [shot.filename for shot in shots] == [
        "wk147_goto_flag__01_command_bar_button.png",
        "wk147_goto_flag__02_marker_comparison.png",
        "wk147_goto_flag__03_center_error_overlay.png",
    ]
    assert [shot.meta["proof"] for shot in shots if shot.meta is not None] == [
        "goto_command_bar_button",
        "goto_marker_distinct_from_normal_bounty",
        "hud_show_center_error",
    ]
    assert all(callable(shot.apply) for shot in shots)

    bounty_types = {str(getattr(b, "bounty_type", "")) for b in engine.bounty_system.bounties}
    assert bounty_types == {"explore", "goto"}
    assert any(getattr(b, "reward", 0) == 10 and getattr(b, "bounty_type", "") == "goto" for b in engine.bounty_system.bounties)

    shots[0].apply(engine)
    assert engine.screenshot_hide_ui is False

    shots[1].apply(engine)
    assert engine.screenshot_hide_ui is True

    shots[2].apply(engine)
    assert engine.screenshot_hide_ui is False
    assert "Go-To Flag" in getattr(engine.hud, "_center_error_text", "")
