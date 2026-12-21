"""Building interior stock, presence, presentation and input routing."""

from types import SimpleNamespace

import pygame
import pytest

from game.content import items
from game.entities.buildings import Blacksmith, Inn, Marketplace, RESEARCH_UNLOCKS
from game.entities.buildings.castle import Castle
from game.entities.hero import Hero
from game.entities.peasant import Peasant
from game.graphics import interior_art
from game.input_manager import InputEvent
from game.ui.building_interior_overlay import BuildingInteriorOverlay, _building_interior_heading
from game.ui.interior_content import exhibits
from game.ui.theme import UITheme


def test_heading_formats_type():
    c = Castle(2, 2)
    h = _building_interior_heading(c)
    assert "Castle" in h
    assert "Interior" in h


def test_overlay_show_hide_and_close_click():
    pygame.init()
    theme = UITheme()
    ov = BuildingInteriorOverlay(theme)
    b = Castle(1, 1)
    h = Hero(10.0, 10.0, hero_class="warrior", hero_id="in1", name="Innie")
    b.occupants = [h]

    ov.show(b)
    assert ov.visible
    surf = pygame.Surface((640, 480))
    ov.render(surf)
    assert ov._close_rect is not None
    assert ov.handle_click((ov._close_rect.centerx, ov._close_rect.centery)) is True
    ov.hide()
    assert not ov.visible


@pytest.fixture
def room():
    pygame.init()
    return BuildingInteriorOverlay(UITheme())


def test_market_follows_this_stalls_stock_and_potion_research(room):
    market = Marketplace(1, 1)
    market.items.clear()
    market.potions_researched = False
    surface = pygame.Surface((640, 480))
    room.show(market)
    room.render(surface)
    assert not room._item_rects
    market.potion_price += 1
    market.potions_researched = True
    room.render(surface)
    [(hit, entry)] = room._item_rects
    assert entry.icon == "healing_potion"
    assert entry.price == f"{market.potion_price} gold"
    assert str(market.get_available_items()[0]["effect"]) in entry.stat
    room.handle_click(hit.center)
    room.render(surface, (0, 0))
    assert room._selection == entry
    market.potions_researched = False
    room.render(surface)
    assert not room._item_rects and room._selection is None


@pytest.mark.parametrize("branch, unlocked", [
    ("Weapon Upgrades", items.BLACKSMITH_WEAPON_RESEARCH_STOCK),
    ("Armor Upgrades", items.BLACKSMITH_ARMOR_RESEARCH_STOCK),
])
def test_smith_inventory_changes_only_on_completed_research(monkeypatch, branch, unlocked):
    for key in ("Weapon Upgrades", "Armor Upgrades"):
        monkeypatch.setitem(RESEARCH_UNLOCKS, key, False)
    smith = Blacksmith(1, 1)
    other = Blacksmith(2, 1)
    assert smith.research(branch, SimpleNamespace(player_gold=10000))
    assert [e.icon for e in exhibits(smith)] == list(items.BLACKSMITH_BASE_STOCK)
    smith.advance_research(smith.research_started_ms + smith.research_duration_ms)
    stock = other.get_available_items()
    shown = exhibits(other)
    assert [e.icon for e in shown] == [s["id"] for s in stock]
    assert {e.icon for e in shown if branch in e.source} == set(unlocked)
    for entry, listing in zip(shown, stock):
        assert "Tier" in entry.source
        assert entry.price == f"{listing['price']} gold"
        assert str(listing.get("attack", listing.get("defense"))) in entry.stat


@pytest.mark.parametrize("size", [(640, 480), (1024, 576), (1920, 1080)])
def test_all_market_goods_and_visitors_are_distinct_click_targets(room, size):
    market = Marketplace(1, 1)
    for i in range(market.max_occupants):
        Hero(0, 0, hero_id=f"v{i}", name=f"Hero {i}").enter_building_briefly(market)
    room.show(market)
    surface = pygame.Surface(size)
    room.render(surface)
    assert room._bounds.contains(room._close_rect)
    assert surface.get_rect().contains(room._bounds)
    assert [x.icon for _, x in room._item_rects] == [x["id"] for x in market.get_available_items()]
    assert [p for _, p in room._visitor_rects] == market.occupants
    hits = [r for r, _ in room._item_rects + room._visitor_rects] + [room._close_rect]
    assert all(room._bounds.contains(r) and len(r.collidelistall(hits)) == 1 for r in hits)
    for rect, entry in room._item_rects:
        room.handle_click(rect.center)
        assert room._selection is entry
    for rect, person in room._visitor_rects:
        assert room.handle_click(rect.center) == {"type": "start_conversation", "hero": person}
    room.show(Inn(1, 2))
    assert not room.handle_click(rect.center)
    assert room._selection is None


def test_full_roster_and_sheltered_workers(room):
    inn = Inn(1, 1)
    guests = [Hero(0, 0, hero_id=f"guest{i}") for i in range(inn.max_occupants + 1)]
    for hero in guests:
        hero.enter_building_briefly(inn)
    worker = Peasant(0, 0)
    worker.is_inside_castle = True
    engine = SimpleNamespace(heroes=guests, peasants=[worker])
    surface = pygame.Surface((1024, 576))
    room.show(inn, engine=engine)
    room.render(surface)
    assert [p for _, p in room._visitor_rects] == guests
    guests[-1].inside_building = None
    room.render(surface)
    assert [p for _, p in room._visitor_rects] == guests[:-1]
    room.show(Castle(1, 1), engine=engine)
    room.render(surface)
    [(rect, visitor)] = room._visitor_rects
    assert visitor is worker
    room.handle_click(rect.center)
    assert room._selection is worker
    room.render(surface, (0, 0))


def test_interior_art_covers_current_catalogue():
    for key in (*items.MARKETPLACE_STOCK, *items.BLACKSMITH_BASE_STOCK,
                *items.BLACKSMITH_WEAPON_RESEARCH_STOCK, *items.BLACKSMITH_ARMOR_RESEARCH_STOCK,
                "healing_potion", "ale", "bed", "gold", *interior_art.PORTRAITS):
        assert interior_art.icon(key, 64) is not None
    for key in interior_art._ROOM_CELLS:
        assert interior_art._room(key).get_width() > 0
    for role in interior_art.PORTRAITS[:-1]:
        figure = interior_art.visitor(role, 100, False)
        assert figure.get_flags() & pygame.SRCALPHA and figure.get_bounding_rect().w > 0


def test_castle_inspection_has_a_button_without_granting_hero_entry(room):
    from game.ui.building_panel import BuildingPanel

    castle = Castle(1, 1)
    panel = BuildingPanel(1280, 900)
    panel.select_building(castle, [])
    surface = pygame.Surface((1280, 900))
    economy = SimpleNamespace(player_gold=0)
    panel.render(surface, [], economy, left_rect=pygame.Rect(0, 48, 360, 800))
    assert panel.enter_building_button_rect is None
    assert panel.handle_click(panel.view_interior_button_rect.center, economy, {}) == {
        "type": "enter_building", "building": castle,
    }
    castle.is_constructed = False
    panel.render(surface, [], economy, left_rect=pygame.Rect(0, 48, 360, 800))
    assert panel.view_interior_button_rect is None


def test_interior_owns_clicks_and_escape_and_keeps_market_chat_inside():
    from game.engine import GameEngine

    engine = GameEngine(headless=False, headless_ui=True)
    try:
        market = next(b for b in engine.buildings if b.building_type == "marketplace")
        hero = Hero(0, 0, hero_id="inside", name="Guest")
        engine.heroes.append(hero)
        hero.enter_building_briefly(market)
        engine.selected_building = market
        engine.building_panel.select_building(market, engine.heroes)
        hud = engine.hud
        room = hud.building_interior_overlay
        surface = pygame.Surface((640, 480))
        for paused in (True, False):
            engine.paused = paused
            room.show(market, engine=engine)
            engine.apply_hud_pin_action("open_building_interior")
            room.render(surface)
            rect, item = room._item_rects[0]
            hud._last_left_rect = rect.copy()
            hud._left_split_handle_rects = {"main": rect.copy()}
            engine.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=rect.center))
            assert room.visible and engine.paused and room._selection == item
            if paused:
                engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
                assert not room.visible and engine.paused
                assert not engine.pause_menu.visible
        target = room._visitor_rects[0][0].center
        engine.input_handler.handle_mousedown(InputEvent(type="MOUSEDOWN", button=1, pos=target))
        assert room.visible and engine.paused
        assert room.chat.panel.hero_target is hero and hud._chat_panel.hero_target is hero
        assert engine.selected_building is market
        engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
        assert room.visible and room.chat is None
        engine.input_handler.handle_keydown(InputEvent(type="KEYDOWN", key="esc"))
        assert not room.visible and not engine.paused
    finally:
        pygame.quit()
