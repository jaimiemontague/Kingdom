"""wk181 (Jaimie 2026-12-19: "the market needs to generate more taxable gold").

Wiring only; the amounts are balance and live in config:
- MARKETPLACE_SALE_TAX_MULT scales the market's cut of hero purchases (and
  only the market's), capped at the whole price; 1.0 is the old behaviour.
- the passive trickle draws once per MARKETPLACE_PASSIVE_TAX_INTERVAL_MS.
"""
from __future__ import annotations

import config
from game.entities.buildings.economic import Blacksmith, Marketplace
from game.entities.hero import Hero
from game.sim import timebase
from game.sim.timebase import set_sim_now_ms

_POTION = {"name": "Healing Potion", "type": "potion", "price": 40, "effect": 50}
_SWORD = {"name": "Iron Sword", "type": "weapon", "price": 48, "attack": 5}


def _buyer(gold: int = 500) -> Hero:
    hero = Hero(0.0, 0.0, name="Buyer")
    hero.gold = gold
    hero.potions = 0
    return hero


def test_market_keeps_the_multiplied_cut_and_hero_pays_the_same_price() -> None:
    market = Marketplace(0, 0)
    hero = _buyer()
    assert hero.buy_item(dict(_POTION), shop_building=market) is True
    rate = min(1.0, config.TAX_RATE * config.MARKETPLACE_SALE_TAX_MULT)
    assert market.stored_tax_gold == int(40 * rate)
    assert hero.gold == 500 - 40


def test_multiplier_one_restores_the_plain_tax_rate(monkeypatch) -> None:
    monkeypatch.setattr(config, "MARKETPLACE_SALE_TAX_MULT", 1.0)
    market = Marketplace(0, 0)
    assert _buyer().buy_item(dict(_POTION), shop_building=market) is True
    assert market.stored_tax_gold == int(40 * config.TAX_RATE)


def test_cut_is_capped_at_the_whole_price(monkeypatch) -> None:
    monkeypatch.setattr(config, "MARKETPLACE_SALE_TAX_MULT", 50.0)
    market = Marketplace(0, 0)
    assert _buyer().buy_item(dict(_POTION), shop_building=market) is True
    assert market.stored_tax_gold == 40


def test_blacksmith_cut_is_unchanged(monkeypatch) -> None:
    monkeypatch.setattr(config, "MARKETPLACE_SALE_TAX_MULT", 3.0)
    smith = Blacksmith(0, 0)
    assert _buyer().buy_item(dict(_SWORD), shop_building=smith) is True
    assert smith.stored_tax_gold == int(48 * config.TAX_RATE)


def test_passive_trickle_draws_once_per_interval(monkeypatch) -> None:
    # snapshot the published sim clock so teardown restores it
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", timebase._SIM_NOW_MS)
    interval = int(config.MARKETPLACE_PASSIVE_TAX_INTERVAL_MS)
    set_sim_now_ms(0)
    market = Marketplace(0, 0)
    set_sim_now_ms(interval - 1)
    market.update(0.1)
    assert market.stored_tax_gold == 0
    set_sim_now_ms(interval)
    market.update(0.1)
    first = market.stored_tax_gold
    assert config.MARKETPLACE_PASSIVE_TAX_MIN <= first <= config.MARKETPLACE_PASSIVE_TAX_MAX
    set_sim_now_ms(interval * 2 - 1)
    market.update(0.1)
    assert market.stored_tax_gold == first
    set_sim_now_ms(interval * 2)
    market.update(0.1)
    assert market.stored_tax_gold > first
