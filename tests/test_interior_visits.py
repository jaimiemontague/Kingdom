"""Drive the paused room through HUD coordinates, including nested menus."""
from types import SimpleNamespace

import pygame
import pytest

import config
from game.engine import GameEngine
from game.entities.buildings import (Blacksmith, HeraldPost, Inn, Marketplace, Palace,
                                     RangerGuild, RESEARCH_UNLOCKS, WizardGuild)
from game.entities.hero import Hero
from game.input_manager import InputEvent
from game.sim.determinism import get_rng
from game.systems.economy import EconomySystem
from game.ui.building_interior_overlay import BuildingInteriorOverlay
from game.ui.interior_hosts import BEERS, HOSTS, RoomGame, host_for
from game.ui.theme import UITheme


class Visit:
    def __init__(self, engine):
        self.engine = engine
        self.room = engine.hud.building_interior_overlay
        self.surface = pygame.Surface((640, 480))

    def enter(self, building):
        eng = self.engine
        if building not in eng.buildings:
            eng.buildings.append(building)
        eng.selected_building = building
        eng.building_panel.select_building(building, eng.heroes)
        self.room.show(building, engine=eng)
        eng.apply_hud_pin_action("open_building_interior")
        self.render()

    def render(self):
        self.room.render(self.surface, (0, 0))
        hits = list(self.room._buttons.values())
        for r in hits:
            assert self.room._bounds.contains(r)
            assert len(r.collidelistall(hits)) == 1

    def click(self, key):
        target = self.room._buttons[key] if isinstance(key, str) else key
        self.engine.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=target.center))
        self.render()

    def escape(self):
        self.engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
        self.render()


@pytest.fixture
def visit():
    engine = GameEngine(headless=False, headless_ui=True)
    engine.welcome_card.visible = False
    engine.paused = False
    engine.economy.player_gold = 10000
    try:
        yield Visit(engine)
    finally:
        pygame.quit()


def test_talk_order_toast_and_remember_casks(visit, monkeypatch):
    engine, room = visit.engine, visit.room
    inn = Inn(12, 11)
    hero = Hero(0, 0, name="Linden", hero_id="guest")
    hero.enter_building_briefly(inn)
    engine.heroes.append(hero)
    visit.enter(inn)
    visit.click("barkeep")
    visit.click("story")
    visit.click("follow")
    assert room.visit.message == room.visit.host.ending
    visit.click("report")
    assert hero.name in room.visit.message
    visit.escape()
    assert engine.paused and room.visible
    monkeypatch.setattr(config, "INN_BEER_PRICE", 3)
    visit.click(next(r for r, item in room._item_rects if item.icon == "ale"))
    assert 4 <= len(BEERS) <= 6
    start = engine.economy.player_gold
    till, pocket = inn.drink_income_gold, hero.gold
    for i, (name, _, _) in enumerate(BEERS):
        visit.click(f"pour:{i}")
        assert room.visit.drink == name
        assert engine.economy.transaction_log[-1]["item"] == name
        assert engine.economy.player_gold == start - (i + 1) * config.INN_BEER_PRICE
        visit.click("toast")
        assert hero.name in room.visit.message
        visit.click("bar")
    assert inn.drink_income_gold == till + len(BEERS) * config.INN_BEER_PRICE
    assert hero.gold == pocket
    visit.escape()
    visit.escape()
    assert not engine.paused
    visit.enter(inn)
    assert len(room.visit.book.tasted) == len(BEERS)
    visit.click("bar")
    stale = room._buttons["pour:0"]
    engine.economy.player_gold = config.INN_BEER_PRICE - 1
    visit.click(stale)
    assert "pour:0" not in room._buttons and room.visit.page == "bar"
    assert engine.economy.player_gold == config.INN_BEER_PRICE - 1


def test_recruit_charges_once_and_never_spills_into_another_guild(visit):
    eng, room = visit.engine, visit.room
    guild = next(b for b in eng.buildings if b.building_type == "warrior_guild")
    other = RangerGuild(20, 20)
    eng.buildings.append(other)
    visit.enter(guild)
    visit.click(next(r for r, item in room._item_rects if item.icon == "warrior"))
    before = eng.economy.player_gold
    visit.click("hire")
    assert eng.heroes[-1].home_building is guild
    assert eng.heroes[-1].name in room.visit.message
    assert eng.economy.player_gold == before - config.HERO_HIRE_COST
    assert eng.paused and room.visible
    guild.heroes_hired = guild.max_heroes
    visit.click("hire")  # stale target
    assert "hire" not in room._buttons
    assert other.heroes_hired == 0 and eng.economy.player_gold == before - config.HERO_HIRE_COST
    visit.escape()
    visit.escape()
    eng.economy.player_gold = 0
    visit.enter(other)
    visit.click("roster")
    assert "hire" not in room._buttons


def test_market_and_palace_upgrades_and_timed_research(visit, monkeypatch):
    eng = visit.engine
    market = Marketplace(21, 21)
    market.potions_researched = False
    visit.enter(market)
    visit.click("manage")
    before = eng.economy.player_gold
    price = market.get_upgrade_cost()
    visit.click("upgrade")
    assert market.income_upgraded
    visit.click("potions")
    assert market.research_in_progress == "potions"
    assert eng.economy.player_gold == before - price - config.POTION_RESEARCH_COST
    monkeypatch.setitem(RESEARCH_UNLOCKS, "Weapon Upgrades", False)
    smith = Blacksmith(25, 21)
    visit.enter(smith)
    visit.click("manage")
    visit.click("Weapon Upgrades")
    assert smith.research_in_progress == "Weapon Upgrades"
    assert "Armor Upgrades" not in visit.room._buttons
    palace = Palace(30, 21)
    visit.enter(palace)
    visit.click("manage")
    visit.click("upgrade")
    assert palace.level == 2 and eng.paused


def test_castle_orders_and_nested_modals(visit):
    eng, room = visit.engine, visit.room
    castle = eng.sim._castle_building()
    visit.enter(castle)
    visit.click("manage")
    assert "demolish" not in room._buttons
    visit.click("tier")
    assert eng.sim.castle_tier_state()["tier"] == 2
    visit.click("tax")
    visit.click("rate:low")
    assert eng.economy.tax_stance == "low"
    visit.click("walls")
    visit.click("wall:edit")
    assert eng.hud.wall_editor.visible
    visit.escape()
    assert eng.paused and room.visit.page == "walls"
    visit.escape()
    visit.click("build")
    assert eng.build_catalog_panel.visible
    visit.escape()
    assert room.visible and eng.paused and not eng.build_catalog_panel.visible
    visit.click("build")
    catalog = eng.build_catalog_panel
    visit.click(catalog._get_building_rect(0))
    assert eng.building_menu.selected_building == catalog.placeable_buildings[0]
    assert not room.visible and not eng.paused


def test_quest_and_demolition_return_to_room(visit):
    eng, room = visit.engine, visit.room
    post = HeraldPost(11, 11)
    visit.enter(post)
    visit.click("quest")
    quest = eng.building_panel.quest_create_panel
    assert quest.visible and quest.post is post
    visit.click(quest.type_rects["explore_far"])
    before = eng.economy.player_gold
    visit.click(quest.confirm_rect)
    assert not quest.visible and eng.economy.player_gold < before
    assert room.visible and eng.paused
    visit.click("manage")
    visit.click("journal")
    assert eng.hud.quest_journal.visible
    visit.escape()
    visit.click("demolish")
    confirm = eng.hud.demolish_confirm_overlay
    assert confirm.visible
    eng.render()
    visit.click(confirm._cancel_rect)
    assert not confirm.visible and room.visible and post in eng.buildings
    visit.click("demolish")
    eng.render()
    visit.click(confirm._confirm_rect)
    assert not room.visible and not eng.paused and post not in eng.buildings


def test_hosts_have_playable_games_and_use_no_world_draws():
    before = get_rng().getstate()
    for host in [*HOSTS.values(), host_for("goblin_camp")]:
        game = RoomGame(host, 1)
        if host.stages:
            for _, solution, *_ in host.stages:
                wrong = next(i for i, answer in enumerate(game.answers) if answer != solution)
                game.choose(wrong)
                assert not game.finished and game.hint
                game.choose(game.answers.index(solution))
            assert game.finished and game.won
        elif host.game == "memory":
            game.choose(0)
            for rune in game.spell:
                game.choose(game.runes.index(rune))
            assert game.finished and game.won
        elif host.game == "forge":
            for target in game.targets:
                while game.total < target:
                    game.choose(0)
                while game.total > target:
                    game.choose(1)
                game.choose(2)
            assert game.finished and game.won
        else:
            while not game.finished:
                game.choose(0)
            assert game.total >= 12
    assert get_rng().getstate() == before


def test_seals_and_dialogue_work_without_llm_and_reset_on_new_kingdom():
    pygame.init()
    surface = pygame.Surface((640, 480))
    engine = SimpleNamespace(economy=EconomySystem())
    room = BuildingInteriorOverlay(UITheme())
    room.show(WizardGuild(1, 1), engine=engine)

    def click(name):
        room.render(surface, (0, 0))
        room.handle_click(room._buttons[name].center)

    click("portrait")
    click("play")
    game = room.visit.game
    click("answer:0")
    for rune in game.spell:
        click(f"answer:{game.runes.index(rune)}")
    click("book")
    room.render(surface)
    assert room.visit.book.seals == {game.host.portrait}
    room.show(Inn(2, 3), engine=engine)
    assert room.visit.book.seals == {game.host.portrait}
    engine.economy = EconomySystem()
    room.show(Inn(2, 3), engine=engine)
    assert not room.visit.book.seals
