"""Market production, once-only price and real scrollable building controls."""
from types import SimpleNamespace

import pygame
import pytest

import config
from game.entities.buildings import economic
from game.entities.buildings.economic import Marketplace
from game.sim import timebase
from game.ui.building_panel import BuildingPanel


@pytest.fixture
def shop(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 0)
    return Marketplace(2, 2)


def test_upgrade_preserves_partial_payment_and_only_speeds_this_market(shop, monkeypatch):
    other = Marketplace(9, 9)
    cost = config.MARKETPLACE_UPGRADE_COST
    treasury = SimpleNamespace(player_gold=cost * 2)
    shop.add_tax_gold(37)
    base = config.MARKETPLACE_PASSIVE_TAX_INTERVAL_MS
    faster = round(base / config.MARKETPLACE_UPGRADE_RATE_MULT)
    halfway = base // 2
    timebase.set_sim_now_ms(halfway)
    assert shop.upgrade(treasury)
    assert shop.passive_tax_interval_ms == faster < other.passive_tax_interval_ms == base
    assert shop.stored_tax_gold == 37
    assert not shop.upgrade(treasury)
    assert treasury.player_gold == cost

    monkeypatch.setattr(economic, "MARKETPLACE_PASSIVE_TAX_MIN", 29)
    monkeypatch.setattr(economic, "MARKETPLACE_PASSIVE_TAX_MAX", 29)
    next_payment = halfway + round(faster * (base - halfway) / base)
    for i in range(2):
        due = next_payment + i * faster
        timebase.set_sim_now_ms(due - 1)
        shop.update(0)
        assert shop.stored_tax_gold == 37 + i * 29
        timebase.set_sim_now_ms(due)
        shop.update(0)
        shop.update(0)
        assert shop.stored_tax_gold == 37 + (i + 1) * 29
    assert treasury.player_gold == cost  # Stash still needs collection.


def test_unavailable_upgrade_leaves_gold_and_clock_alone(shop):
    cost = shop.get_upgrade_cost()
    treasury = SimpleNamespace(player_gold=cost - 1)
    due = shop._passive_tax_next_ms
    assert not shop.upgrade(treasury)
    assert treasury.player_gold == cost - 1
    treasury.player_gold = cost
    shop.is_constructed = False
    assert not shop.upgrade(treasury)
    shop.is_constructed = True
    shop.hp = 0
    assert not shop.upgrade(treasury)
    assert treasury.player_gold == cost
    assert not shop.income_upgraded and shop._passive_tax_next_ms == due


def test_panel_upgrade_respects_scroll_funds_and_stale_selection(shop):
    pygame.font.init()
    cost = config.MARKETPLACE_UPGRADE_COST
    treasury = SimpleNamespace(player_gold=cost - 1)
    panel = BuildingPanel(1024, 768)
    panel.select_building(shop, [])
    surface = pygame.Surface((1024, 768))
    viewport = pygame.Rect(10, 50, 246, 240)

    def draw():
        panel.render(surface, [], treasury, left_rect=viewport)

    draw()
    assert panel.upgrade_button_rect is None
    treasury.player_gold = cost
    panel.apply_menu_scroll(-1)
    draw()
    pos = panel.upgrade_button_rect.center
    assert viewport.collidepoint(pos)
    assert panel.handle_click(pos, treasury, {"buildings": []})
    assert treasury.player_gold == cost
    assert panel.handle_click(pos, treasury, {"buildings": [shop]})
    assert shop.income_upgraded and treasury.player_gold == 0
    draw()
    assert panel.upgrade_button_rect is None
    assert panel.enter_building_button_rect is not None
