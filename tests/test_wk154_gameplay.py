"""WK154 gameplay placement, transactional exit and bounded navigation contracts."""
from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.entities.hero import Hero
from game.entities.peasant import Peasant
from game.entities.tax_collector import CollectorState, TaxCollector
from game.sim.placement import is_legal_point
from game.sim.timebase import set_sim_now_ms
from game.systems import navigation, pathfinding


class Grid:
    width = height = 16

    def __init__(self, forbidden=()):
        self.forbidden = set(forbidden)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.forbidden

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)


def building(x=4, y=4, size=(3, 4), kind="temple"):
    result = SimpleNamespace(
        grid_x=x, grid_y=y, size=size, building_type=kind, entity_id="b-stage",
        center_x=(x + size[0] / 2) * TILE_SIZE,
        center_y=(y + size[1] / 2) * TILE_SIZE,
        is_constructed=True, is_under_attack=False, hp=100, max_hp=100,
        occupants=[], exit_count=0,
    )
    result.on_hero_enter = lambda hero: result.occupants.append(hero)

    def exit_hero(hero):
        result.exit_count += 1
        if hero in result.occupants:
            result.occupants.remove(hero)

    result.on_hero_exit = exit_hero
    return result


def resting_hero(site, world, buildings):
    hero = Hero(0, 0, hero_id="wk154_exit")
    hero.home_building = site
    hero.bind_navigation_context(world, buildings)
    hero.start_resting_at_building(site)
    return hero


@pytest.fixture(autouse=True)
def fresh_navigation():
    set_sim_now_ms(0)
    pathfinding.invalidate_blocked_cache()
    navigation.get_pathfinding_budget().begin_frame()
    yield
    set_sim_now_ms(None)


def test_legal_two_wide_exit_preserves_exact_legacy_point_and_counter():
    world, site = Grid(), building(size=(2, 2))
    hero = resting_hero(site, world, [site])
    expected = (site.center_x + TILE_SIZE, site.center_y)
    assert hero.pop_out_of_building() is site
    assert (hero.x, hero.y) == expected
    assert site.exit_count == 1 and hero not in site.occupants
    assert not hasattr(site, "_exterior_slot_counter")
    assert not hasattr(hero, "_relocation_seq")


def test_three_by_four_exit_repairs_once_without_resetting_combat():
    world, site = Grid(), building()
    hero = resting_hero(site, world, [site])
    hero.attack_cooldown, hero.attack_seq = 731, 23
    hero.path, hero._path_goal = [(999, 999)], (31, 31)
    assert hero.pop_out_of_building() is site
    assert is_legal_point(world, pathfinding.blocked_tiles_for([site]), (hero.x, hero.y))
    assert site._exterior_slot_counter == 1 and hero._relocation_seq == 1
    assert hero.attack_cooldown == 731 and hero.attack_seq == 23
    assert hero.path == [] and hero._path_goal is None


def test_captured_exit_does_not_apply_surface_repair_or_consume_slot():
    world, site = Grid(), building()
    hero = resting_hero(site, world, [site])
    hero.is_captured = True
    original = hero.x, hero.y
    assert hero.pop_out_of_building(force_retry=True) is None
    assert (hero.x, hero.y) == original and site.exit_count == 0
    assert not hasattr(site, "_exterior_slot_counter")


def test_no_space_exit_is_transactional_and_retries_without_slot_consumption():
    world = Grid((x, y) for x in range(16) for y in range(16))
    site = building()
    hero = resting_hero(site, world, [site])
    original = (hero.x, hero.y)
    assert hero.pop_out_of_building() is None
    assert hero.is_inside_building and hero.inside_building is site
    assert hero in site.occupants and site.exit_count == 0
    assert (hero.x, hero.y) == original and not hasattr(site, "_exterior_slot_counter")
    world.forbidden.clear()
    assert hero.pop_out_of_building() is None  # explicit retry cadence
    set_sim_now_ms(251)
    assert hero._retry_pending_building_exit()
    assert site.exit_count == 1 and site._exterior_slot_counter == 1


def test_destroyed_footprint_retry_and_detached_retry_release_occupants_once():
    world = Grid((x, y) for x in range(16) for y in range(16))
    site = building()
    hero = resting_hero(site, world, [site])
    assert hero.pop_out_of_building() is None
    hero.bind_navigation_context(world, [])
    assert hero.pop_out_of_building(force_retry=True) is None
    hero.detach_destroyed_exit(site)
    assert not hero.is_inside_building and hero.inside_building is None
    assert site.exit_count == 1 and not hero.can_attack
    world.forbidden.clear()
    set_sim_now_ms(251)
    assert hero._retry_pending_building_exit()
    assert site.exit_count == 1 and hero._pending_building_exit is None


def test_spawn_preflight_and_failure_never_mutate_or_consume_counter():
    world = Grid((x, y) for x in range(16) for y in range(16))
    site = building()
    actor = SimpleNamespace(x=site.center_x, y=site.center_y, entity_id="g-stage", path=[(9, 9)])
    legacy = actor.x, actor.y
    assert navigation.resolve_spawn_position(world, [site], site, legacy) is None
    assert not navigation.repair_spawn_position(actor, world, [site], site)
    assert (actor.x, actor.y) == legacy and actor.path == [(9, 9)]
    assert not hasattr(site, "_exterior_slot_counter")


def test_legal_destination_query_returns_exact_float_with_exhausted_budget():
    world, site = Grid(), building(size=(2, 2))
    point = (site.center_x + TILE_SIZE + 0.125, site.center_y + 0.25)
    budget = navigation.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    before = budget._frame_plans, budget._frame_expansions
    assert navigation.repair_exterior_destination(world, [site], site, point, 0, 0) is point
    assert (budget._frame_plans, budget._frame_expansions) == before


def test_invalid_destination_requires_reachability_and_is_bounded():
    site = building()
    allowed = {(0, 0), (3, 3)}  # separate legal anchor and perimeter cell
    world = Grid((x, y) for x in range(16) for y in range(16) if (x, y) not in allowed)
    assert navigation.repair_exterior_destination(
        world, [site], site, (site.center_x, site.center_y), 16, 16,
    ) is None
    assert navigation.get_pathfinding_budget()._frame_expansions <= 1024
    assert not hasattr(site, "_exterior_slot_counter")


def test_successful_legacy_route_and_cache_are_unchanged():
    world = Grid()
    expected = [(0, 0), (1, 0), (2, 0), (3, 0)]
    assert pathfinding.find_path(world, (0, 0), (3, 0))[0] == expected
    assert pathfinding.find_path(world, (0, 0), (3, 0)) == (expected, 0)


def test_failed_interior_start_escapes_containing_footprint_not_neighbor():
    world = Grid()
    site = building(3, 3)
    neighbor = building(6, 3, (1, 4), "house")
    route, used = pathfinding.find_path(world, (4, 4), (9, 4), [site, neighbor])
    assert route[0] == (4, 4) and route[-1] == (9, 4)
    assert used <= 800
    assert not any(x == 6 and 3 <= y < 7 for x, y in route)
    assert all(abs(ax - bx) + abs(ay - by) == 1 for (ax, ay), (bx, by) in zip(route, route[1:]))


def test_endpoint_recovery_never_exceeds_expansion_allowance():
    world, site = Grid(), building(3, 3)
    route, used = pathfinding.find_path(world, (4, 4), (9, 4), [site], max_expansions=1)
    assert route == [] and used <= 1


def test_building_corner_rule_is_explicit_and_default_route_stays_identical():
    world, obstacle = Grid(), building(0, 1, (1, 1), "house")
    assert pathfinding.find_path(world, (0, 0), (1, 1), [obstacle])[0] == [(0, 0), (1, 1)]
    strict, _ = pathfinding.find_path(world, (0, 0), (1, 1), [obstacle], strict_building_corners=True)
    assert strict == [(0, 0), (1, 0), (1, 1)]


def test_collector_initial_wait_is_unchanged_and_first_departure_repairs():
    world, castle = Grid(), building(size=(3, 3), kind="castle")
    collector = TaxCollector(castle)
    original = collector.x, collector.y
    economy = SimpleNamespace(player_gold=0, total_tax_collected=0)
    for _ in range(11):
        collector.update(0.5, [castle], economy, world)
    assert collector.state == CollectorState.WAITING
    assert (collector.x, collector.y) == original and collector._needs_departure_repair
    guild = building(10, 4, (2, 2), "warrior_guild")
    guild.stored_tax_gold = 10
    guild.collect_taxes = lambda: 10
    collector.update(0.1, [castle, guild], economy, world)
    collector.update(0.1, [castle, guild], economy, world)
    assert not collector._needs_departure_repair
    assert is_legal_point(world, pathfinding.blocked_tiles_for([castle, guild]), (collector.x, collector.y))


def test_worker_can_work_from_wide_edge_but_not_inside():
    site = building()
    worker = Peasant((site.grid_x - 0.5) * TILE_SIZE, site.center_y)
    worker._exterior_work_required = True
    assert worker._adjacent_to_building(site)
    worker.x, worker.y = site.center_x, site.center_y
    assert not worker._adjacent_to_building(site)


@pytest.mark.parametrize("size", [(2, 2), (3, 4)])
def test_worker_constructs_from_legal_corner_for_small_and_wide_footprints(size):
    world, site = Grid(), building(size=size)
    site.is_constructed = False
    site.construction_started = False
    worked = []
    site.apply_work = lambda dt, **kwargs: worked.append(dt)
    worker = Peasant((site.grid_x - 0.5) * TILE_SIZE, (site.grid_y - 0.5) * TILE_SIZE)
    worker.update(0.1, {"world": world, "buildings": [site], "castle": None})
    assert worked == [0.1]
    assert is_legal_point(world, pathfinding.blocked_tiles_for([site]), (worker.x, worker.y))


def test_failed_path_step_rejects_building_and_diagonal_corner_even_at_large_dt():
    world, obstacle = Grid(), building(1, 0, (1, 1), "house")
    actor = Peasant(TILE_SIZE - 1, TILE_SIZE - 1)
    before = actor.x, actor.y
    assert not navigation.safe_exterior_step(actor, world, [obstacle], (TILE_SIZE * 3, TILE_SIZE * 3), 10)
    assert (actor.x, actor.y) == before
    navigation.safe_exterior_step(actor, world, [], (TILE_SIZE * 3, TILE_SIZE * 3), 10)
    assert 0 < actor.distance_to(*before) <= TILE_SIZE / 2 + 1e-9


@pytest.mark.parametrize("transition", ["rest", "brief", "capture", "descent", "ascent", "world"])
def test_ai_exterior_retry_is_invalidated_by_committed_hero_transitions(transition):
    world, site = Grid(), building()
    hero = Hero(0, 0, hero_id="wk154_transition")
    hero.bind_navigation_context(world, [site])
    hero._ai_exterior_route = {"pending": True}
    if transition == "rest":
        assert hero.start_resting_at_building(site)
    elif transition == "brief":
        hero.enter_building_briefly(site)
    elif transition == "capture":
        hero.begin_capture()
    elif transition == "descent":
        hero.begin_descent("cave", 0, 0)
    elif transition == "ascent":
        hero.begin_ascent()
    else:
        hero.bind_navigation_context(Grid(), [site])
    assert hero._ai_exterior_route is None


def test_uncommitted_rest_and_repeated_context_keep_ai_exterior_retry():
    world, site = Grid(), building()
    hero = Hero(0, 0, hero_id="wk154_transition_keep")
    hero.bind_navigation_context(world, [site])
    pending = hero._ai_exterior_route = {"pending": True}
    hero.bind_navigation_context(world, [site])
    assert hero._ai_exterior_route is pending
    site.is_under_attack = True
    assert not hero.start_resting_at_building(site)
    assert hero._ai_exterior_route is pending


def test_neutral_new_house_food_farm_and_replacement_builders_spawn_outside():
    from game.entities.buildings.base import Building
    from game.systems.neutral_buildings import NeutralBuildingSystem
    world = Grid()
    world.width = world.height = 128
    world.is_buildable = lambda x, y, w, h: 0 <= x and 0 <= y and x + w <= 128 and y + h <= 128
    castle = Building(50, 50, "castle")
    system = NeutralBuildingSystem(world)
    heroes = [SimpleNamespace(is_alive=True) for _ in range(6)]
    buildings, peasants = [castle], []
    for _ in range(3):
        system.tick(6.0, buildings, heroes, peasants, castle)
    assert sorted(str(p.target_building.building_type) for p in peasants) == ["farm", "food_stand", "house"]
    assert all(is_legal_point(world, pathfinding.blocked_tiles_for(buildings), (p.x, p.y)) for p in peasants)
    initial = tuple(peasants)
    initial[0].hp = 0
    plot = initial[0].target_building
    system.tick(0.1, buildings, heroes, peasants, castle)
    replacement = next(p for p in peasants if p not in initial)
    assert replacement.target_building is plot
    assert is_legal_point(world, pathfinding.blocked_tiles_for(buildings), (replacement.x, replacement.y))
    assert castle._exterior_slot_counter == 4


def test_no_space_neutral_builder_waits_without_allocating_then_retries(monkeypatch):
    from game.entities.builder_peasant import BuilderPeasant
    from game.entities.neutral_buildings import House
    from game.systems.neutral_buildings import NeutralBuildingSystem
    world = Grid((x, y) for x in range(16) for y in range(16))
    castle, plot = building(kind="castle"), House(1, 1, is_constructed=False)
    system = NeutralBuildingSystem(world)
    peasants, buildings = [], [castle, plot]
    calls = []
    original = BuilderPeasant.spawn_from_castle
    def spawn(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)
    monkeypatch.setattr(BuilderPeasant, "spawn_from_castle", spawn)
    system.tick(0.1, buildings, [], peasants, castle)
    assert peasants == [] and calls == []
    assert not hasattr(castle, "_exterior_slot_counter")
    world.forbidden.clear()
    system.tick(0.1, buildings, [], peasants, castle)
    assert len(peasants) == len(calls) == 1
    assert castle._exterior_slot_counter == 1
    assert is_legal_point(world, pathfinding.blocked_tiles_for(buildings), (peasants[0].x, peasants[0].y))


def test_exterior_worker_keeps_route_when_budget_deferred_and_retries_next_frame():
    world, site = Grid(), building()
    worker = Peasant(16, 16)
    point = (48, 16)
    budget = navigation.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    before = worker.x, worker.y
    assert not navigation.move_exterior_towards(worker, world, [site], point, 0.1)
    assert (worker.x, worker.y) == before
    assert not getattr(worker, "_next_exterior_replan_ms", 0)
    budget.begin_frame()
    navigation.move_exterior_towards(worker, world, [site], point, 0.1)
    assert worker.path
    set_sim_now_ms(100)
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    navigation.move_exterior_towards(worker, world, [site], point, 0.1)
    assert worker.x > before[0] and worker.y == before[1]
