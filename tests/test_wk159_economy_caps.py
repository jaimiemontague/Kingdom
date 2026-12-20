"""WK159 item 1 — probe-informed passive-income caps (rule of record).

Diminishing returns by construction order per building type
(config.PASSIVE_INCOME_DIMINISHING_LADDER = 1.0/0.75/0.5/0.25). The FIRST
instance of each type is exactly unchanged — the accepted single-building
baseline is not retuned; only spam diminishes.
"""
from __future__ import annotations

import config
import pygame
import pytest

from game.building_factory import BuildingFactory
from game.engine import GameEngine


@pytest.fixture()
def engine():
    eng = GameEngine(headless=True)
    try:
        yield eng
    finally:
        pygame.quit()


def _construct(sim, building_type: str, gx: int, gy: int):
    b = BuildingFactory().create(building_type, gx, gy)
    assert b is not None
    b.is_constructed = True
    b.construction_started = True
    b.hp = b.max_hp
    sim.buildings.append(b)
    return b


def _run_sim_seconds(engine, seconds: float, keep_alive=()):
    sim = engine.sim
    target = sim._sim_now_ms + int(seconds * 1000)
    while sim._sim_now_ms < target:
        sim.enemies.clear()  # isolate the faucet from combat destruction
        engine.update(0.5)
        for b in keep_alive:
            b.hp = b.max_hp


def test_trading_post_income_diminishes_by_construction_order(engine):
    sim = engine.sim
    posts = [
        _construct(sim, "trading_post", 132, 126),
        _construct(sim, "trading_post", 132, 120),
        _construct(sim, "trading_post", 116, 130),
        _construct(sim, "trading_post", 136, 130),
    ]
    per_building: dict[str, int] = {}

    def tap(event):
        per_building[event["building_id"]] = per_building.get(event["building_id"], 0) + int(event["amount"])

    sim.event_bus.subscribe("trading_post_income", tap)
    _run_sim_seconds(engine, config.TRADING_POST_INCOME_INTERVAL_SEC * 1.2, keep_alive=posts)
    amounts = [per_building.get(str(p.entity_id), 0) for p in posts]
    assert amounts == [10, 8, 5, 2], amounts
    # The attribute itself carries the capped rate (UI panel reads it).
    assert [p.income_amount for p in posts] == [10, 8, 5, 2]


def test_single_trading_post_pays_once_per_configured_interval(engine):
    sim = engine.sim
    post = _construct(sim, "trading_post", 132, 126)
    seen = []
    sim.event_bus.subscribe("trading_post_income", lambda e: seen.append(int(e["amount"])))
    assert post.income_interval == config.TRADING_POST_INCOME_INTERVAL_SEC
    _run_sim_seconds(engine, post.income_interval * 1.2, keep_alive=[post])
    assert seen == [post.income_amount]


def test_marketplace_passive_accrual_diminishes(engine, monkeypatch):
    from game.entities.buildings import economic

    # Give all three shops the same draw so this checks the actual ladder.
    monkeypatch.setattr(economic, "MARKETPLACE_PASSIVE_TAX_MIN", 101)
    monkeypatch.setattr(economic, "MARKETPLACE_PASSIVE_TAX_MAX", 101)
    sim = engine.sim
    sim.tax_collector = None  # measure the stash at source
    first = next(b for b in sim.buildings if b.building_type == "marketplace")
    second = _construct(sim, "marketplace", 132, 126)
    third = _construct(sim, "marketplace", 132, 120)
    markets = [first, second, third]
    start = {id(m): int(m.stored_tax_gold) for m in markets}
    _run_sim_seconds(engine, config.MARKETPLACE_PASSIVE_TAX_INTERVAL_MS * 1.2 / 1000, keep_alive=markets)
    deltas = [int(m.stored_tax_gold) - start[id(m)] for m in markets]
    assert deltas == [int(101 * mult) for mult in config.PASSIVE_INCOME_DIMINISHING_LADDER[:3]]
