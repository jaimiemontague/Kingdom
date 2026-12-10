"""WK159 item 5 UI — castle tier display, Upgrade Castle, tax-stance chips.

Hit-tests + state routing + defensive absence for the castle card
(game/ui/building_renderers/castle_panel.py routed through
game/ui/building_panel.py). Binds to the landed engine seams by name:
game_state["castle_tier_state"] / sim.upgrade_castle() and
game_state["tax_stance"(_state)] / sim.set_tax_stance(stance).
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pygame
import pytest

from game.ui import sovereign_seams
from game.ui.building_panel import BuildingPanel


@pytest.fixture(autouse=True)
def pygame_ready(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def _castle():
    return SimpleNamespace(
        building_type="castle", hp=500, max_hp=500, level=1,
        is_lair=False, is_neutral=False, is_poi=False,
        max_occupants=0, is_constructed=True, grid_x=10, grid_y=10,
        center_x=336.0, center_y=336.0, size=(2, 2),
    )


def _economy(gold=1000):
    return SimpleNamespace(player_gold=gold)


def _tier_state(**over):
    state = {
        "tier": 1, "max_tier": 3, "upgrade_cost": 500,
        "can_upgrade": True, "affordable": True, "reason": None,
        "gates": {}, "next_gates": {}, "counts": {"guilds": 1, "temples": 0},
    }
    state.update(over)
    return state


def _render(panel, castle, economy, seam_state=None, size=(1024, 576)):
    panel.seam_game_state = seam_state or {}
    panel.select_building(castle, [])
    surface = pygame.Surface(size)
    panel.render(surface, [], economy, left_rect=pygame.Rect(0, 48, 246, 400))
    return surface


# ---------------------------------------------------------------------------
# Defensive absence: seams missing -> disabled with "pending" reason, no rects
# ---------------------------------------------------------------------------

def test_castle_card_pending_states_without_seams():
    panel = BuildingPanel(1024, 576)
    _render(panel, _castle(), _economy())
    # Upgrade disabled (no live hit-rect) and tax chips carry no rects.
    assert panel.castle_upgrade_button_rect is None
    assert panel.tax_stance_rects == {}
    # Clicks inside the card area are still consumed (True), never world clicks.
    assert panel.handle_click((123, 300), _economy(), {}) is True


def test_read_models_default_shapes_without_seams():
    up = sovereign_seams.read_castle_upgrade({}, _castle())
    assert up["present"] is False and up["can_upgrade"] is False
    assert up["reason"] == sovereign_seams.PENDING_REASON
    st = sovereign_seams.read_tax_stance({})
    assert st["available"] is False and st["current"] is None
    assert st["reason"] == sovereign_seams.PENDING_REASON


# ---------------------------------------------------------------------------
# Landed seams: tier display + upgrade action + stance chips
# ---------------------------------------------------------------------------

def test_upgrade_button_binds_to_sim_upgrade_castle():
    panel = BuildingPanel(1024, 576)
    upgrade = Mock(return_value={"ok": True})
    sim = SimpleNamespace(upgrade_castle=upgrade, set_tax_stance=Mock())
    gs = {
        "sim": sim, "engine": SimpleNamespace(sim=sim),
        "castle_tier_state": _tier_state(),
        "tax_stance": "normal",
        "economy": _economy(),
    }
    _render(panel, _castle(), _economy(), seam_state=gs)
    rect = panel.castle_upgrade_button_rect
    assert rect is not None
    assert panel.handle_click(rect.center, _economy(), gs) is True
    upgrade.assert_called_once_with()


def test_upgrade_disabled_reasons_are_player_readable():
    panel = BuildingPanel(1024, 576)
    sim = SimpleNamespace(upgrade_castle=Mock())
    gs = {"sim": sim, "castle_tier_state": _tier_state(
        tier=3, upgrade_cost=0, can_upgrade=False, affordable=False, reason="max_tier")}
    _render(panel, _castle(), _economy(), seam_state=gs)
    assert panel.castle_upgrade_button_rect is None  # disabled: no hit-rect
    up = sovereign_seams.read_castle_upgrade(gs, _castle())
    assert up["reason"] == "Max tier reached"

    gs = {"sim": sim, "castle_tier_state": _tier_state(
        can_upgrade=False, affordable=False, reason="insufficient_gold")}
    up = sovereign_seams.read_castle_upgrade(gs, _castle())
    assert up["reason"] == "Not enough gold"


def test_unaffordable_upgrade_never_gets_a_live_rect_even_if_marked_can_upgrade():
    panel = BuildingPanel(1024, 576)
    sim = SimpleNamespace(upgrade_castle=Mock())
    gs = {"sim": sim, "castle_tier_state": _tier_state(can_upgrade=True, upgrade_cost=500)}
    _render(panel, _castle(), _economy(gold=10), seam_state=gs)
    assert panel.castle_upgrade_button_rect is None


def test_tax_stance_chips_route_to_sim_set_tax_stance():
    panel = BuildingPanel(1024, 576)
    set_stance = Mock(return_value={"ok": True, "stance": "high"})
    sim = SimpleNamespace(set_tax_stance=set_stance, upgrade_castle=Mock())
    gs = {
        "sim": sim,
        "castle_tier_state": _tier_state(),
        "tax_stance": "normal",
        "tax_stance_state": {"stance": "normal", "rate": 0.25,
                             "stances": {"low": 0.15, "normal": 0.25, "high": 0.4}},
        "economy": _economy(),
    }
    _render(panel, _castle(), _economy(), seam_state=gs)
    assert set(panel.tax_stance_rects) == {"low", "normal", "high"}
    assert panel.handle_click(panel.tax_stance_rects["high"].center, _economy(), gs) is True
    set_stance.assert_called_once_with("high")


def test_tax_stance_effect_text_known_for_every_stance():
    for stance in sovereign_seams.TAX_STANCES:
        assert sovereign_seams.TAX_STANCE_EFFECTS[stance]


def test_castle_card_still_offers_build_catalog_button():
    """WK159 additions must not displace the committed castle actions."""
    panel = BuildingPanel(1024, 576)
    _render(panel, _castle(), _economy())
    rect = panel.build_catalog_button_rect
    assert rect is not None
    result = panel.handle_click(rect.center, _economy(), {})
    assert result == {"type": "open_build_catalog"}
