"""Gameplay checks for collector routing, visits and tax handoffs."""
from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.entities.buildings.castle import Castle
from game.entities.buildings.economic import Marketplace
from game.entities.buildings.guilds import WarriorGuild
from game.entities.hero import Hero
from game.entities.tax_collector import CollectorState, TaxCollector
from game.sim import timebase
from game.sim.placement import footprint_perimeter
from game.systems import navigation, pathfinding


class Town:
    width = height = 32

    def __init__(self):
        self.blocked = set()
        self.castle = Castle(2, 9)
        self.shop = Marketplace(12, 10)
        self.shop.add_tax_gold(30)
        self.buildings = [self.castle, self.shop]
        self.treasury = SimpleNamespace(player_gold=0, total_tax_collected=0)
        self.actor = TaxCollector(self.castle)
        self.actor.x, self.actor.y = 7.5 * TILE_SIZE, 10.5 * TILE_SIZE
        self.actor._needs_departure_repair = False

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked

    def advance(self, seconds):
        for _ in range(seconds * 10):
            timebase.set_sim_now_ms(timebase.now_ms() + 100)
            navigation.get_pathfinding_budget().begin_frame()
            before = self.actor.x, self.actor.y
            self.actor.update(.1, self.buildings, self.treasury, self)
            assert navigation.is_legal_motion_segment(self, self.buildings, before, (self.actor.x, self.actor.y))


@pytest.fixture
def town(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 10000)
    monkeypatch.setattr(navigation, "_pathfinding_budget", navigation.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()
    yield Town()
    pathfinding.invalidate_blocked_cache()


def test_isolated_nearest_tile_still_collects_and_delivers(town):
    # The shop's nearest tile is legal but cut off by terrain on three sides.
    town.blocked.update({(10, 10), (11, 9), (11, 11)})
    assert navigation.best_adjacent_tile(town, town.buildings, town.shop, town.actor.x, town.actor.y) == (11, 10)
    town.advance(20)
    assert town.treasury.player_gold == town.treasury.total_tax_collected == 30
    assert town.shop.stored_tax_gold == town.actor.carried_gold == 0


def test_sealed_stop_does_not_block_other_payments_and_is_retried(town):
    town.blocked.update(footprint_perimeter((12, 10, *town.shop.size)))
    guild = WarriorGuild(7, 20)
    guild.add_tax_gold(18)
    town.buildings.append(guild)
    town.advance(25)
    assert town.treasury.player_gold == 18
    assert town.shop.stored_tax_gold == 30
    town.blocked.clear()
    town.advance(45)
    assert town.treasury.player_gold == town.treasury.total_tax_collected == 48


def test_blocked_castle_keeps_cargo_until_reachable(town):
    town.blocked.update(footprint_perimeter((2, 9, *town.castle.size)))
    town.advance(15)
    assert town.actor.state == CollectorState.RETURNING
    assert town.actor.carried_gold == 30
    assert town.treasury.player_gold == 0
    town.blocked.clear()
    town.advance(10)
    assert town.treasury.player_gold == town.treasury.total_tax_collected == 30
    assert town.actor.carried_gold == 0


@pytest.mark.parametrize("rest", [False, True])
def test_visits_hand_in_withheld_tax_once_without_spending_it(town, rest):
    hero = Hero(0, 0)
    guild = WarriorGuild(7, 20)
    hero.home_building = guild
    hero.add_gold(100)
    spendable, reserved = hero.gold, hero.taxed_gold
    assert reserved > 0
    if rest:
        assert hero.start_resting_at_building(guild)
        assert guild.stored_tax_gold == reserved
    else:
        hero.enter_building_briefly(town.shop)
        assert town.shop.stored_tax_gold == 30 + reserved
    hero.transfer_taxes_to_home()
    assert guild.stored_tax_gold + town.shop.stored_tax_gold == 30 + reserved
    assert hero.gold == spendable and hero.taxed_gold == 0
    assert town.treasury.player_gold == 0


def test_unavailable_building_cannot_take_taxes(town):
    hero = Hero(0, 0)
    hero.taxed_gold = 24
    town.shop.is_constructed = False
    hero.transfer_taxes_to(town.shop)
    town.shop.is_constructed = True
    town.shop.hp = 0
    hero.transfer_taxes_to(town.shop)
    hero.transfer_taxes_to(town.castle)
    assert hero.taxed_gold == 24
    assert town.shop.stored_tax_gold == 30


def test_idle_shopper_uses_health_policy_and_only_seeks_useful_gear(town, monkeypatch):
    from ai.behaviors import exploration, shopping
    from game.entities.buildings.economic import Blacksmith

    hero = Hero(0, 0)
    hero.hp = hero.max_hp * .9
    hero.gold = 500
    hero.potions = hero.max_potions
    hero.weapon = hero.armor = None
    ai = SimpleNamespace(shopping_behavior=shopping, _debug_log=lambda msg: None)
    view = SimpleNamespace(world=None, buildings=town.buildings)
    monkeypatch.setattr(exploration, "SHOP_MIN_HEALTH_FRACTION", .95)
    assert not exploration._idle_shopping(ai, hero, view)
    monkeypatch.setattr(exploration, "SHOP_MIN_HEALTH_FRACTION", .8)
    assert exploration._idle_shopping(ai, hero, view)
    assert hero.target["marketplace"] is town.shop
    smith = Blacksmith(7, 20)
    town.buildings.append(smith)
    assert exploration._idle_shopping(ai, hero, view)
    assert hero.target["blacksmith"] is smith
    hero.weapon = {"attack": 999}
    hero.armor = {"defense": 999}
    assert not exploration._idle_shopping(ai, hero, view)
    hero.gold = 0
    hero.weapon = hero.armor = None
    assert not exploration._idle_shopping(ai, hero, view)


def test_collector_catches_one_coin_and_carries_a_purse():
    import pygame
    from game.graphics.worker_sprites import WorkerSpriteLibrary

    clips = WorkerSpriteLibrary.clips_for("tax_collector")
    collect = clips["collect"]
    assert not collect.loop
    assert len({pygame.image.tobytes(f, "RGBA") for f in collect.frames}) > 1
    assert len(clips["return"].frames) == len(clips["walk"].frames)
    for walking, laden in zip(clips["walk"].frames, clips["return"].frames):
        assert pygame.image.tobytes(walking, "RGBA") != pygame.image.tobytes(laden, "RGBA")
