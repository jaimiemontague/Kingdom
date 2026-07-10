"""Quest tracker overlay and radar marker coverage."""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from config import MAP_HEIGHT, MAP_WIDTH, TILE_SIZE
from game.sim.contracts import QuestChainPhaseSnapshot, QuestChainSnapshot
from game.ui.hud_radar import _compose_radar_overlay, world_to_radar
from game.ui.quest_tracker_overlay import QuestTrackerOverlay, active_quest_tracker_items
from game.ui.theme import UITheme


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def _chain_snapshot() -> QuestChainSnapshot:
    target = (float(MAP_WIDTH * TILE_SIZE) * 0.5, float(MAP_HEIGHT * TILE_SIZE) * 0.5)
    phases = (
        QuestChainPhaseSnapshot(
            phase_id="scout",
            title="Scout the Pass",
            objective_type="scout_location",
            status="completed",
            assigned_hero_id="hero_1",
            target_id="old_pass",
            target_name="Old Pass",
            target_position=target,
        ),
        QuestChainPhaseSnapshot(
            phase_id="rescue",
            title="Rescue the Captive",
            objective_type="rescue_hero",
            status="active",
            assigned_hero_id="hero_1",
            target_id="bandit_fort",
            target_name="Bandit Fort",
            target_position=target,
        ),
        QuestChainPhaseSnapshot(
            phase_id="return",
            title="Return to the Castle",
            objective_type="deliver_item",
            status="upcoming",
            assigned_hero_id="hero_1",
            target_id="castle",
            target_name="Castle",
            target_position=(64.0, 64.0),
        ),
    )
    return QuestChainSnapshot(
        chain_id=147,
        chain_type="blackbanner_rescue",
        name="Break the Blackbanner Cells",
        status="active",
        assigned_hero_id="hero_1",
        current_phase_id="rescue",
        current_phase_title="Rescue the Captive",
        current_objective_type="rescue_hero",
        target_id="bandit_fort",
        target_name="Bandit Fort",
        target_position=target,
        phases=phases,
    )


def test_tracker_items_show_current_step_full_arc_and_target_position():
    item = active_quest_tracker_items({"quest_chains": (_chain_snapshot(),)})[0]

    assert item.name == "Break the Blackbanner Cells"
    assert item.step_index == 2
    assert item.step_count == 3
    assert item.step_title == "Rescue the Captive"
    assert item.target_name == "Bandit Fort"
    assert item.target_position == (float(MAP_WIDTH * TILE_SIZE) * 0.5, float(MAP_HEIGHT * TILE_SIZE) * 0.5)


def test_overlay_click_controls_expand_compact_hide_and_reopen():
    theme = UITheme()
    overlay = QuestTrackerOverlay(theme)
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    game_state = {"quest_chains": (_chain_snapshot(),)}
    top = pygame.Rect(0, 0, 1280, 48)

    overlay.render(surface, game_state, top)
    assert overlay.mode == "expanded"
    assert overlay.toggle_rect is not None
    assert overlay.handle_click(overlay.toggle_rect.center) is True
    assert overlay.mode == "compact"

    overlay.render(surface, game_state, top)
    assert overlay.close_rect is not None
    assert overlay.handle_click(overlay.close_rect.center) is True
    assert overlay.mode == "hidden"

    overlay.render(surface, game_state, top)
    assert overlay.reopen_rect is not None
    assert overlay.handle_click(overlay.reopen_rect.center) is True
    assert overlay.mode == "expanded"


def test_radar_overlay_draws_quest_target_marker():
    surface = pygame.Surface((130, 110), pygame.SRCALPHA)
    inner = pygame.Rect(5, 5, 120, 100)
    hud = SimpleNamespace(
        _pin_slot=SimpleNamespace(hero_id=None),
        _radar_terrain_cache_key=None,
        _radar_terrain_surface=None,
    )
    game_state = {
        "quest_chains": (_chain_snapshot(),),
        "world": None,
        "buildings": [],
        "heroes": [],
        "enemies": [],
    }

    _compose_radar_overlay(hud, surface, inner, game_state)

    expected = world_to_radar(
        float(MAP_WIDTH * TILE_SIZE) * 0.5,
        float(MAP_HEIGHT * TILE_SIZE) * 0.5,
        pygame.Rect(5, 5, 120, 100),
        MAP_WIDTH * TILE_SIZE,
        MAP_HEIGHT * TILE_SIZE,
    )
    pixels = [
        surface.get_at((x, y))[:3]
        for x in range(expected[0] - 6, expected[0] + 7)
        for y in range(expected[1] - 6, expected[1] + 7)
        if 0 <= x < surface.get_width() and 0 <= y < surface.get_height()
    ]
    assert any(r > 230 and g > 185 and b < 100 for r, g, b in pixels)
