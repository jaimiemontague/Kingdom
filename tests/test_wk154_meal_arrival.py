"""Real meal producer, movement and transaction agree on legal service points."""
import math

import pytest

from ai.basic_ai import BasicAI
from ai.behaviors import hunger, movement
from config import FOOD_MEAL_COST_GOLD, HUNGER_INTERVAL_MS, TILE_SIZE
from game.entities.hero import Hero, HeroState
from game.entities.neutral_buildings import FoodStand
from game.events import EventBus
from game.sim.placement import is_legal_point
from game.sim.timebase import set_sim_now_ms
from game.systems import navigation, pathfinding
from game.world import TileType, World


@pytest.fixture
def meal(monkeypatch):
    # Use actual World navigation/walkability on a small deterministic grass map.
    monkeypatch.setattr("game.world.MAP_WIDTH", 32)
    monkeypatch.setattr("game.world.MAP_HEIGHT", 32)
    monkeypatch.setattr(World, "generate_terrain", lambda self: None)
    monkeypatch.setattr(World, "generate_heightmap", lambda self: None)
    set_sim_now_ms(100_000)
    pathfinding.invalidate_blocked_cache()
    world = World()
    world.visibility = [[2] * world.width for _ in range(world.height)]
    stand = FoodStand(10, 10)
    hero = Hero(stand.center_x + 96, stand.center_y + 96,
                hero_id="wk154_meal", name="Meal arrival")
    hero.gold = 40
    hero.next_meal_due_ms = 0
    ai = BasicAI(llm_brain=None)
    view = {"world": world, "buildings": [stand], "enemies": [], "heroes": [hero]}
    bus = EventBus()
    events = []
    bus.subscribe("hero_ate", events.append)
    hero._event_bus = bus
    hero.bind_navigation_context(world, view["buildings"])
    yield ai, hero, stand, world, view, bus, events
    pathfinding.invalidate_blocked_cache()
    set_sim_now_ms(None)


def _tick(meal, now):
    ai, hero, _, world, view, bus, _ = meal
    set_sim_now_ms(now)
    navigation.get_pathfinding_budget().begin_frame()
    before = (hero.x, hero.y)
    ai.update_hero(hero, .017, view)
    hero.update(.017, view)
    bus.flush()
    assert navigation.is_legal_motion_segment(world, view["buildings"], before, (hero.x, hero.y))


def test_diagonal_goal_is_replaced_by_a_service_eligible_point(meal):
    ai, hero, stand, world, view, _, _ = meal
    hero.x, hero.y = stand.center_x + TILE_SIZE, stand.center_y + TILE_SIZE
    assert hero.distance_to(stand.center_x, stand.center_y) == pytest.approx(math.sqrt(2) * TILE_SIZE)
    assert hero.buy_meal_at_food_stand(stand) is False
    legacy = navigation.best_adjacent_tile(world, view["buildings"], stand, hero.x, hero.y)
    assert legacy == (11, 11)  # General adjacency policy remains unchanged.
    hunger.go_to_food_stand(ai, hero, stand, view)
    assert math.dist(hero.target_position, (stand.center_x, stand.center_y)) <= TILE_SIZE
    assert is_legal_point(world, pathfinding.blocked_tiles_for(view["buildings"]), hero.target_position)


def test_generic_48px_arrival_does_not_finish_a_remote_meal(meal):
    ai, hero, stand, _, view, _, _ = meal
    hero.x, hero.y = stand.center_x + TILE_SIZE * 2, stand.center_y
    hunger.go_to_food_stand(ai, hero, stand, view)
    task = hero.target
    assert hero.distance_to(*hero.target_position) <= TILE_SIZE * 1.5
    assert not hero._is_at_food_stand(stand)
    movement.handle_moving(ai, hero, view)
    assert hero.target is task and hero.target_position is not None
    assert hero.state == HeroState.MOVING and hero.gold == 40 and hero.hunger_urgent


@pytest.mark.parametrize("offset", [(96, 96), (-96, 96), (96, -96), (-96, -96), (96, 0)])
def test_actual_ai_and_navigation_buy_exactly_once_from_exterior(meal, offset):
    ai, hero, stand, _, view, bus, events = meal
    hero.x, hero.y = stand.center_x + offset[0], stand.center_y + offset[1]
    origin = (hero.x, hero.y)
    for now in range(100_017, 110_001, 17):
        _tick(meal, now)
        if events:
            break
    assert len(events) == 1, (hero.x, hero.y, hero.target_position, hero.path)
    assert (hero.x, hero.y) != origin and hero._is_at_food_stand(stand)
    assert hero.gold == 40 - FOOD_MEAL_COST_GOLD
    assert hero.next_meal_due_ms == now + HUNGER_INTERVAL_MS
    assert hero.target is None and hero.target_position is None and hero.state == HeroState.IDLE
    assert not hero.is_inside_building
    for _ in range(3):
        assert not hunger.tick_meal_hunger(ai, hero, view)
        assert not hunger.handle_meal_arrival(ai, hero, view)
    bus.flush()
    assert len(events) == 1 and hero.gold == 40 - FOOD_MEAL_COST_GOLD


@pytest.mark.parametrize("blocker", ["terrain", "building"])
def test_blocked_closest_service_point_chooses_another_legal_side(meal, blocker):
    ai, hero, stand, world, view, _, _ = meal
    hero.x, hero.y = stand.center_x + 96, stand.center_y
    if blocker == "terrain":
        world.set_tile(11, 10, TileType.WATER)
    else:
        view["buildings"].append(FoodStand(11, 10))
    hunger.go_to_food_stand(ai, hero, stand, view)
    assert hero.target_position != (stand.center_x + TILE_SIZE, stand.center_y)
    assert is_legal_point(world, pathfinding.blocked_tiles_for(view["buildings"]), hero.target_position)
    assert math.dist(hero.target_position, (stand.center_x, stand.center_y)) <= TILE_SIZE


def test_no_service_space_holds_and_retries_on_sim_time(meal, monkeypatch):
    ai, hero, stand, world, view, _, events = meal
    for tile in [(10, 9), (10, 11), (9, 10), (11, 10)]:
        world.set_tile(*tile, TileType.WATER)
    calls = []
    original = world.is_walkable
    monkeypatch.setattr(world, "is_walkable", lambda x, y: (calls.append((x, y)), original(x, y))[1])
    hunger.go_to_food_stand(ai, hero, stand, view)
    assert hero.target_position is None
    task, origin, queried = hero.target, (hero.x, hero.y), len(calls)
    assert 0 < queried <= 8
    for now in range(100_001, 100_250):
        set_sim_now_ms(now)
        hunger.tick_meal_hunger(ai, hero, view)
    assert len(calls) == queried and hero.target is task and (hero.x, hero.y) == origin
    world.set_tile(11, 10, TileType.GRASS)
    set_sim_now_ms(100_250)
    hunger.tick_meal_hunger(ai, hero, view)
    assert hero.target is task and hero.target_position == (stand.center_x + TILE_SIZE, stand.center_y)
    assert len(calls) <= queried + 8 and hero.gold == 40
    monkeypatch.setattr(world, "is_walkable", original)
    for now in range(100_267, 110_001, 17):
        _tick(meal, now)
        if events:
            break
    assert len(events) == 1 and hero.gold == 40 - FOOD_MEAL_COST_GOLD


@pytest.mark.parametrize("invalid", ["removed", "dead", "replaced", "unconstructed"])
def test_selected_stand_lifecycle_cancels_without_purchase(meal, invalid):
    ai, hero, stand, _, view, bus, events = meal
    hunger.go_to_food_stand(ai, hero, stand, view)
    if invalid == "removed":
        view["buildings"].clear()
    elif invalid == "replaced":
        view["buildings"][:] = [FoodStand(10, 10)]
    elif invalid == "dead":
        stand.hp = 0
    else:
        stand.is_constructed = False
    hunger.tick_meal_hunger(ai, hero, view)
    assert hero.target is None and hero.target_position is None and not hero.path
    bus.flush()
    assert hero.gold == 40 and hero.hunger_urgent and events == []


def test_new_task_cannot_resume_previous_blocked_meal(meal):
    ai, hero, stand, world, view, _, _ = meal
    for tile in [(10, 9), (10, 11), (9, 10), (11, 10)]:
        world.set_tile(*tile, TileType.WATER)
    hunger.go_to_food_stand(ai, hero, stand, view)
    hero.target = {"type": "direct_prompt"}
    hero.target_position = (144., 144.)
    task = hero.target
    set_sim_now_ms(101_000)
    hunger.tick_meal_hunger(ai, hero, view)
    assert hero.target is task and hero.target_position == (144., 144.)


def test_replacement_meal_task_uses_its_own_stand(meal):
    ai, hero, stand, world, view, _, _ = meal
    for tile in [(10, 9), (10, 11), (9, 10), (11, 10)]:
        world.set_tile(*tile, TileType.WATER)
    hunger.go_to_food_stand(ai, hero, stand, view)
    assert hero.target_position is None
    other = FoodStand(20, 20)
    view["buildings"].append(other)
    hero.target = {"type": "buy_meal", "food_stand": other}
    replacement = hero.target
    hunger.tick_meal_hunger(ai, hero, view)
    assert hero.target is replacement
    assert math.dist(hero.target_position, (other.center_x, other.center_y)) <= TILE_SIZE


def test_new_building_on_service_goal_selects_another_legal_side(meal):
    ai, hero, stand, world, view, _, _ = meal
    hero.x, hero.y = stand.center_x + 96, stand.center_y
    hunger.go_to_food_stand(ai, hero, stand, view)
    original_goal = hero.target_position
    view["buildings"].append(FoodStand(11, 10))
    set_sim_now_ms(100_250)
    hunger.tick_meal_hunger(ai, hero, view)
    assert hero.target_position != original_goal
    assert is_legal_point(world, pathfinding.blocked_tiles_for(view["buildings"]), hero.target_position)
    assert math.dist(hero.target_position, (stand.center_x, stand.center_y)) <= TILE_SIZE


def test_general_waypoint_arrival_stays_48px(meal):
    ai, hero, _, _, view, _, _ = meal
    hero.state = HeroState.MOVING
    hero.target = {"type": "patrol"}
    hero.target_position = (hero.x + 40, hero.y)
    movement.handle_moving(ai, hero, view)
    assert hero.state == HeroState.IDLE and hero.target_position is None
