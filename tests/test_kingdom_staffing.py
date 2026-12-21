"""Player speed, hiring, collector routes, and rehousing across construction."""
from types import SimpleNamespace

import pygame
import pytest

import config
from game.engine import GameEngine
from game.entities import Hero
from game.entities import buildings as halls
from game.entities.hero import HeroState
from game.entities.tax_collector import CollectorState
from game.sim.hero_housing import rehouse_heroes
from game.sim.relocation import unit_roster
from game.sim.tax_collection import collector_target
from game.sim.timebase import get_time_multiplier, set_time_multiplier
from game.ui.speed_control import SPEED_SYMBOLS, SPEED_TIERS, SpeedControlBar


@pytest.fixture
def engine():
    game = GameEngine(headless=True)
    game.audio_system = None
    yield game
    set_time_multiplier(config.DEFAULT_SPEED_TIER)
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    _clear_global_render_caches()
    pygame.quit()


def test_speed_buttons_advance_the_clock_as_labeled(engine):
    assert get_time_multiplier() == config.SPEED_NORMAL == 1.0
    bar = SpeedControlBar(SimpleNamespace())
    bar.set_rect(pygame.Rect(0, 0, 208, 50))
    for index, (speed, symbol) in enumerate(zip(SPEED_TIERS, SPEED_SYMBOLS)):
        assert bar.handle_click((index * 42 + 20, 15))
        assert get_time_multiplier() == speed
        expected = 0 if symbol == "II" else float(symbol.removesuffix("x"))
        start = engine.sim._sim_now_ms
        for _ in range(60):
            engine.tick_simulation(1 / 60)
        elapsed = engine.sim._sim_now_ms - start
        assert abs(elapsed - expected * 1000) <= engine._FIXED_SIM_DT * 1000


def test_hall_capacity_and_slot_release_follow_config(monkeypatch):
    monkeypatch.setattr(config, "GUILD_MAX_HEROES", 3)
    monkeypatch.setattr(config, "TEMPLE_AND_WIZARD_MAX_HEROES", 2)
    for name in halls.__all__:
        if not (name.endswith("Guild") or name.startswith("Temple")):
            continue
        hall = getattr(halls, name)(1, 2)
        cap = 2 if name.startswith("Temple") or name == "WizardGuild" else 3
        assert hall.max_heroes == cap
        for _ in range(cap + 1):
            hall.hire_hero()
        assert not hall.can_hire() and hall.heroes_hired == cap
        hall.on_hero_death()
        assert hall.can_hire()


def test_collector_groups_round_up_and_keep_initial_service(monkeypatch):
    monkeypatch.setattr(config, "HEROES_PER_TAX_COLLECTOR", 3)
    assert [collector_target(n) for n in range(8)] == [1, 1, 1, 1, 2, 2, 2, 3]


def test_collectors_split_stops_and_return_gold_once(engine, monkeypatch):
    monkeypatch.setattr(config, "HEROES_PER_TAX_COLLECTOR", 1)
    sim = engine.sim
    sim.heroes = [Hero(200, 200), Hero(240, 200)]
    # Isolate the deposits from the town's ongoing passive production.
    shops = [b for b in sim.buildings if hasattr(b, "can_hire")]
    sim.buildings[:] = [sim.tax_collector.castle, *shops]
    for b in shops:
        b.add_tax_gold(11)
    events = []
    sim.event_bus.subscribe("tax_delivered", events.append)
    start = sim.economy.player_gold
    engine.update(.05)
    a, b = sim.tax_collectors
    stops = [stop for tc in (a, b) for stop in [tc.target_guild, *tc.guilds_to_visit]]
    assert len(stops) == len(set(stops)) == len(shops)
    assert a.target_guild is not None and b.target_guild is not None
    assert {w for key, w in unit_roster(sim) if key.startswith("tax_collector")} == {a, b}
    assert [d.entity_id for d in engine.build_snapshot().tax_collector_dtos] == [a.entity_id, b.entity_id]
    assert a.entity_id != b.entity_id
    engine.selected_hero = b
    assert engine.selected_hero is b
    # Track both real return paths, including the retiring collector.
    for _ in range(200):
        if b.carried_gold:
            break
        engine.update(.05)
    assert b.carried_gold > 0
    assert engine.get_game_state()["pending_tax_breakdown"]["collector"] == a.carried_gold + b.carried_gold
    sim.heroes[-1].hp = 0
    engine.update(.05)
    assert b.state == CollectorState.RETURNING or b not in sim.tax_collectors
    for _ in range(300):
        if len(sim.tax_collectors) == 1 and sim.economy.total_tax_collected >= 11 * len(shops):
            break
        engine.update(.05)
    assert sim.tax_collectors == [a]
    assert engine.selected_hero is None
    assert sum(event["amount"] for event in events) == sim.economy.total_tax_collected
    assert sim.economy.player_gold - start == 11 * len(shops)


def _member(sim, hall, kind="ranger"):
    hero = Hero(hall.center_x + 80, hall.center_y, hero_class=kind)
    hero.home_building = hall
    hall.hire_hero()
    sim.heroes.append(hero)
    return hero


@pytest.mark.parametrize("demolish", [False, True])
def test_loss_rehouses_in_order_then_inn_then_roaming(engine, demolish):
    sim = engine.sim
    old = next(b for b in sim.buildings if b.building_type == "ranger_guild")
    other = halls.RangerGuild(130, 120)
    other.heroes_hired = other.max_heroes - 1
    inn = halls.Inn(130, 127)
    inn.max_occupants = 1
    sim.buildings.extend([other, inn])
    first, second, third = [_member(sim, old) for _ in range(3)]
    first.start_resting()
    second.gold = 0
    second.target = {"type": "going_home"}
    second.state = HeroState.MOVING
    second.target_position = (old.x, old.y)
    before = sim.economy.player_gold
    old.hp = 0
    (engine if demolish else sim)._cleanup_destroyed_buildings()
    assert first.home_building is other and not other.can_hire()
    assert not first.is_inside_building and first not in old.occupants
    assert second.home_building is inn and second.target_position is None
    assert second.should_go_home_to_rest() and second.start_resting()
    assert second in inn.occupants and not second.needs_inn_check_in
    assert third.home_building is None
    assert sim.displaced_heroes == [second, third]
    assert sim.economy.player_gold == before
    inn.hp = 0
    sim._cleanup_destroyed_buildings()
    assert second.home_building is None and not second.is_inside_building
    assert sim.displaced_heroes == [second, third]


def test_opening_in_existing_guild_frees_site_for_next_waiting_hero(engine):
    sim = engine.sim
    old = next(b for b in sim.buildings if b.building_type == "ranger_guild")
    other = halls.RangerGuild(130, 120)
    site = halls.RangerGuild(135, 124)
    site.mark_unconstructed()
    site.max_heroes = other.max_heroes = 1
    inn = halls.Inn(130, 127)
    inn.max_occupants = 1
    sim.buildings.extend([other, site, inn])
    member = _member(sim, other)
    a, b = _member(sim, old), _member(sim, old)
    assert a.start_resting_at_building(inn)
    old.hp = 0
    sim._cleanup_destroyed_buildings()
    assert a.reserved_guild is site and a.home_building is inn
    assert not a.needs_inn_check_in and b.home_building is None
    member.hp = 0
    engine.update(.05)
    assert a.home_building is other and a.reserved_guild is None
    assert sim.displaced_heroes == [b] and b.reserved_guild is site
    assert not site.can_hire() and not other.can_hire()


def test_placement_reserves_immediately_and_promotes_only_on_completion(engine):
    sim = engine.sim
    old = next(b for b in sim.buildings if b.building_type == "ranger_guild")
    waiting = _member(sim, old)
    old.hp = 0
    sim._cleanup_destroyed_buildings()
    engine.paused = True
    engine.building_menu.selected_building = "ranger_guild"
    engine.place_building(20, 20)
    new = sim.buildings[-1]
    assert not new.is_constructed and new.heroes_hired == 1
    assert waiting.reserved_guild is new and waiting.home_building is None
    rehouse_heroes(sim)
    assert new.heroes_hired == 1
    new.apply_work(1, 1)
    engine.paused = False
    engine.update(.05)
    assert waiting.home_building is new and new.heroes_hired == 1
    assert waiting.reserved_guild is None and not sim.displaced_heroes


def test_reservations_survive_inn_loss_and_release_on_death_or_site_loss(engine):
    sim = engine.sim
    old = next(b for b in sim.buildings if b.building_type == "ranger_guild")
    a, b = _member(sim, old), _member(sim, old)
    site = halls.RangerGuild(135, 124)
    site.mark_unconstructed()
    site.max_heroes = 1
    inn = halls.Inn(130, 120)
    sim.buildings.extend([site, inn])
    old.hp = 0
    sim._cleanup_destroyed_buildings()
    assert a.reserved_guild is site and b.reserved_guild is None
    assert a.home_building is b.home_building is inn
    inn.hp = 0
    sim._cleanup_destroyed_buildings()
    assert a.home_building is None and a.reserved_guild is site
    a.hp = 0
    engine.update(.05)
    assert sim.displaced_heroes == [b] and b.reserved_guild is site
    assert not site.can_hire()
    site.hp = 0
    sim._cleanup_destroyed_buildings()
    assert b.home_building is None and b.reserved_guild is None
    assert sim.displaced_heroes == [b]
