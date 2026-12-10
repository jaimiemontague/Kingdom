"""WK162 / W10 — story-chain under-strength warning (Agent 08).

The wk166 chain pills already carry description/reward/prereq/strength text;
this round adds ONLY the live-roster warning: "3 heroes recommended — you
have 1" when the living roster is below the chain's recommended strength.
Derivation: explicit integer def field when one exists (defensive read),
else the wk166 difficulty_tier banding (<=2 -> 1, <=4 -> 2, else 3).
"""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.content.quest_chains import (
    ASHWINGS_HOARD_NAME,
    BLACKBANNERS_TOLL,
    RELIC_OF_THE_OLD_SHRINE,
)
from game.sim.timebase import set_sim_now_ms
from game.ui.quest_create_panel import QuestCreatePanel

_ = ASHWINGS_HOARD_NAME  # imported to keep the content module honest about names


@pytest.fixture(autouse=True)
def _pygame_session():
    pygame.init()
    pygame.display.set_mode((1, 1))
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    pygame.quit()


def _panel_with(heroes_alive: int, definition) -> QuestCreatePanel:
    panel = QuestCreatePanel(1280, 720)
    heroes = [SimpleNamespace(is_alive=True) for _ in range(heroes_alive)]
    heroes.append(SimpleNamespace(is_alive=False))  # the fallen never count
    panel._sim = SimpleNamespace(
        heroes=heroes,
        quest_chain_system=SimpleNamespace(
            chains=[], get_definition=lambda _ct, _d=definition: _d),
    )
    return panel


def test_tier5_chain_warns_3_recommended_you_have_1():
    panel = _panel_with(1, BLACKBANNERS_TOLL)  # difficulty_tier=5 -> 3 heroes
    warning = panel._understrength_warning("blackbanners_toll")
    assert warning == "3 heroes recommended — you have 1"


def test_warning_clears_when_roster_is_strong_enough():
    panel = _panel_with(3, BLACKBANNERS_TOLL)
    assert panel._understrength_warning("blackbanners_toll") == ""


def test_tier2_chain_needs_one_hero():
    panel = _panel_with(0, RELIC_OF_THE_OLD_SHRINE)  # tier=2 -> 1 hero
    assert (panel._understrength_warning("relic_of_the_old_shrine")
            == "1 hero recommended — you have 0")
    panel2 = _panel_with(1, RELIC_OF_THE_OLD_SHRINE)
    assert panel2._understrength_warning("relic_of_the_old_shrine") == ""


def test_explicit_def_field_wins_over_tier_banding():
    definition = SimpleNamespace(recommended_heroes=4, difficulty_tier=1)
    panel = _panel_with(2, definition)
    assert panel._understrength_warning("any") == "4 heroes recommended — you have 2"


def test_string_strength_fields_fall_back_to_tier():
    # wk166's recommended_strength is prose when present — never parsed as a count.
    definition = SimpleNamespace(recommended_strength="a veteran hero", difficulty_tier=5)
    panel = _panel_with(1, definition)
    assert panel._understrength_warning("any") == "3 heroes recommended — you have 1"


def test_missing_definition_stays_silent():
    panel = QuestCreatePanel(1280, 720)
    panel._sim = SimpleNamespace(
        heroes=[], quest_chain_system=SimpleNamespace(chains=[]))
    assert panel._understrength_warning("blackbanners_toll") == ""


def test_render_paints_the_amber_warning_line():
    panel = _panel_with(1, BLACKBANNERS_TOLL)
    panel.post = SimpleNamespace(entity_id="post", center_x=0.0, center_y=0.0)
    panel.visible = True
    economy = SimpleNamespace(player_gold=500)
    surface_short = pygame.Surface((1280, 720))
    panel.render(surface_short, economy)
    short_bytes = pygame.image.tobytes(surface_short, "RGB")
    # Same panel with a full roster: the warning rows disappear.
    panel._sim.heroes = [SimpleNamespace(is_alive=True) for _ in range(5)]
    surface_full = pygame.Surface((1280, 720))
    panel.render(surface_full, economy)
    assert pygame.image.tobytes(surface_full, "RGB") != short_bytes
