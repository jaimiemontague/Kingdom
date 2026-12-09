"""Repair-only exterior AI goals, retry lifecycle and wide-building arrival."""
from types import SimpleNamespace

import pytest

from ai.basic_ai import BasicAI
from ai.behaviors import defense, movement, recovery
from ai.behaviors.view_compat import as_ai_view
from config import TILE_SIZE
from game.entities.hero import Hero, HeroState
from game.sim.ai_view import WorldView
from game.sim.placement import footprint_perimeter, is_legal_point
from game.sim.timebase import set_sim_now_ms
from game.systems import navigation, pathfinding


class Grid:
    width = height = 32

    def __init__(self):
        self.forbidden = set()
        self.visibility = [[2] * self.width for _ in range(self.height)]

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.forbidden

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)


def site(size=(3, 4), kind="temple", x=10, y=10):
    return SimpleNamespace(
        grid_x=x, grid_y=y, size=size, building_type=kind,
        center_x=(x + size[0] / 2) * TILE_SIZE,
        center_y=(y + size[1] / 2) * TILE_SIZE,
        hp=100, max_hp=100, is_constructed=True, is_neutral=True,
        is_under_attack=True, layer=0,
    )


@pytest.fixture
def setup_route():
    set_sim_now_ms(1_000)
    pathfinding.invalidate_blocked_cache()
    navigation.get_pathfinding_budget().begin_frame()
    world = Grid()
    building = site()
    hero = Hero(TILE_SIZE * 6, TILE_SIZE * 12, hero_id="wk154_ai", name="Route hero")
    hero.next_meal_due_ms = 999_999
    hero.home_building = building
    ai = BasicAI(llm_brain=None)
    ai._ai_rng = SimpleNamespace(random=lambda: 0.0)
    view = {"world": world, "buildings": [building], "enemies": [], "heroes": [hero]}
    yield ai, hero, world, building, view
    set_sim_now_ms(None)


def _defend(kind, ai, hero, view, building):
    if kind == "castle":
        defense.defend_castle(ai, hero, view, building)
    elif kind == "home":
        defense.defend_home_building(ai, hero, view)
    elif kind == "economic":
        building.building_type = "farm"
        assert defense.defend_economic_building_warrior(ai, hero, view)
    else:
        assert defense.defend_neutral_building_if_visible(ai, hero, view)


@pytest.mark.parametrize("kind", ["castle", "home", "economic", "neutral"])
def test_all_defense_goals_preserve_legal_legacy_pixels_and_path(setup_route, kind):
    ai, hero, world, _, view = setup_route
    building = site((2, 2))
    # Preserve noncentral fractional coordinates as well as the two-wide edge.
    building.center_x += 0.125
    building.center_y += 0.25
    view["buildings"] = [building]
    hero.home_building = building
    hero.path = [(1.25, 2.5)]
    hero._path_goal = (4, 5)
    budget = navigation.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    _defend(kind, ai, hero, view, building)
    assert hero.target_position == (building.center_x + TILE_SIZE, building.center_y)
    assert hero.path == [(1.25, 2.5)] and hero._path_goal == (4, 5)
    assert budget._frame_plans == budget.MAX_PLANS_PER_FRAME
    assert not hasattr(building, "_exterior_slot_counter")


@pytest.mark.parametrize("kind", ["castle", "home", "economic", "neutral"])
def test_all_defense_goals_repair_illegal_three_by_four_points(setup_route, kind):
    ai, hero, world, building, view = setup_route
    hero.path = [(building.center_x, building.center_y)]
    hero._path_goal = (11, 12)
    hero.attack_seq, hero.attack_cooldown = 23, 731
    _defend(kind, ai, hero, view, building)
    assert is_legal_point(world, pathfinding.blocked_tiles_for([building]), hero.target_position)
    assert hero.target_position != (building.center_x + TILE_SIZE, building.center_y)
    assert hero.path == [] and hero._path_goal is None
    assert (hero.attack_seq, hero.attack_cooldown) == (23, 731)
    assert not hasattr(building, "_exterior_slot_counter")


def test_repeated_defense_uses_cached_repair_with_fresh_world_views(setup_route):
    ai, hero, world, building, view = setup_route
    view["world"] = WorldView(world)
    defense.defend_home_building(ai, hero, view)
    point = hero.target_position
    plans = navigation.get_pathfinding_budget()._frame_plans
    hero.path = [(50, 60), point]
    hero._path_goal = world.world_to_grid(*point)
    view["world"] = WorldView(world)
    defense.defend_home_building(ai, hero, view)
    assert hero.target_position == point and hero.path == [(50, 60), point]
    assert navigation.get_pathfinding_budget()._frame_plans == plans


def test_retreat_next_tick_keeps_repair_and_arrives_at_wide_castle(setup_route):
    ai, hero, world, _, view = setup_route
    building = site((3, 3), "castle")
    view["buildings"] = [building]
    defense.start_retreat(ai, hero, view)
    point = hero.target_position
    assert hero.state == HeroState.RETREATING
    assert is_legal_point(world, pathfinding.blocked_tiles_for([building]), point)
    recovery.handle_retreating(ai, hero, as_ai_view(view))
    assert hero.target_position == point and hero.state == HeroState.RETREATING
    hero.x, hero.y = point
    assert hero.distance_to(building.center_x, building.center_y) >= TILE_SIZE * 2
    recovery.handle_retreating(ai, hero, as_ai_view(view))
    assert hero.state == HeroState.IDLE


def test_temple_home_arrives_at_repaired_point_not_at_far_start(setup_route):
    ai, hero, _, building, view = setup_route
    defense.defend_home_building(ai, hero, view)
    point = hero.target_position
    assert hero.state == HeroState.MOVING
    hero.x, hero.y = point
    assert hero.distance_to(building.center_x, building.center_y) > TILE_SIZE * 2
    defense.defend_home_building(ai, hero, view)
    assert hero.state == HeroState.IDLE


def test_retreat_retains_next_ticks_nearest_building_and_potion_policy(setup_route):
    ai, hero, world, _, view = setup_route
    far = site((3, 3), "castle", x=20)
    near = site((2, 2), "marketplace")
    view["buildings"] = [far, near]
    defense.start_retreat(ai, hero, view)
    assert hero._ai_exterior_route.building is far
    hero.hp = hero.max_hp // 2
    hero.potions = 1
    recovery.handle_retreating(ai, hero, as_ai_view(view))
    assert hero._ai_exterior_route.building is near
    assert hero.potions == 0
    assert is_legal_point(world, pathfinding.blocked_tiles_for(view["buildings"]), hero.target_position)


def _block_perimeter(world, building):
    world.forbidden.update(footprint_perimeter((building.grid_x, building.grid_y, *building.size)))


def _start_blocked_approach(hero, world, building, view):
    _block_perimeter(world, building)
    movement.route_to_building(hero, world, view["buildings"], building)
    assert hero.target_position is None
    # Production callers publish the task AFTER asking for the route.
    hero.target = {"type": "shopping", "marketplace": building}
    hero.state = HeroState.MOVING


def test_no_space_route_retries_on_sim_time_and_resumes_after_unblock(setup_route):
    ai, hero, world, building, view = setup_route
    _start_blocked_approach(hero, world, building, view)
    target = hero.target
    plans = navigation.get_pathfinding_budget()._frame_plans
    movement.handle_moving(ai, hero, view)
    world.forbidden.clear()
    set_sim_now_ms(1_249)
    movement.handle_moving(ai, hero, view)
    assert hero.target_position is None and hero.target is target
    assert navigation.get_pathfinding_budget()._frame_plans == plans
    set_sim_now_ms(1_250)
    navigation.get_pathfinding_budget().begin_frame()
    movement.handle_moving(ai, hero, view)
    assert hero.target is target and hero.state == HeroState.MOVING
    assert is_legal_point(world, pathfinding.blocked_tiles_for([building]), hero.target_position)
    assert not hasattr(building, "_exterior_slot_counter")


@pytest.mark.parametrize("kind", ["home", "retreat"])
def test_defense_and_retreat_no_space_retry_are_bounded(setup_route, kind):
    ai, hero, world, building, view = setup_route
    if kind == "retreat":
        building.building_type = "castle"
        run = lambda: recovery.handle_retreating(ai, hero, as_ai_view(view))
        hero.state = HeroState.RETREATING
    else:
        run = lambda: defense.defend_home_building(ai, hero, view)
    _block_perimeter(world, building)
    run()
    plans = navigation.get_pathfinding_budget()._frame_plans
    for _ in range(4):
        run()
    assert hero.target_position is None
    assert navigation.get_pathfinding_budget()._frame_plans == plans
    world.forbidden.clear()
    set_sim_now_ms(1_250)
    navigation.get_pathfinding_budget().begin_frame()
    run()
    assert is_legal_point(world, pathfinding.blocked_tiles_for([building]), hero.target_position)


@pytest.mark.parametrize("change", ["task", "goal", "building", "captured", "inside", "layer", "world"])
def test_pending_route_cannot_revive_after_lifecycle_or_task_change(setup_route, change):
    ai, hero, world, building, view = setup_route
    _start_blocked_approach(hero, world, building, view)
    movement.handle_moving(ai, hero, view)  # Bind the final published task.
    if change == "task":
        hero.target = {"type": "patrol"}
    elif change == "goal":
        hero.target_position = (999, 888)
    elif change == "building":
        view["buildings"] = []
    elif change == "captured":
        hero.is_captured = True
    elif change == "inside":
        hero.is_inside_building = True
    elif change == "layer":
        hero.layer = -1
    else:
        view["world"] = Grid()
    world.forbidden.clear()
    set_sim_now_ms(1_250)
    expected = hero.target_position
    movement.handle_moving(ai, hero, view)
    assert hero._ai_exterior_route is None
    assert hero.target_position == expected


def test_different_task_published_before_first_retry_does_not_bind_old_route(setup_route):
    ai, hero, world, building, view = setup_route
    _start_blocked_approach(hero, world, building, view)
    hero.target = {"type": "direct_prompt", "action": "move"}
    world.forbidden.clear()
    set_sim_now_ms(1_250)
    movement.handle_moving(ai, hero, view)
    assert hero._ai_exterior_route is None and hero.target_position is None


def test_cached_waypoint_rechecks_topology_and_terrain_before_arrival(setup_route):
    ai, hero, world, building, view = setup_route
    defense.defend_home_building(ai, hero, view)
    old_point = hero.target_position
    hero.x, hero.y = old_point
    world.forbidden.add(world.world_to_grid(*old_point))
    assert not movement.repaired_destination_reached(
        hero, world, view["buildings"], building,
        (building.center_x + TILE_SIZE, building.center_y), mode="defense",
    )
    defense.defend_home_building(ai, hero, view)
    assert hero.target_position != old_point
    assert hero.state == HeroState.MOVING


def test_repaired_arrival_cannot_complete_from_inside_footprint(setup_route):
    ai, hero, world, building, view = setup_route
    defense.defend_home_building(ai, hero, view)
    point = hero.target_position
    # Just across the west footprint edge, close to the exterior waypoint.
    hero.x = building.grid_x * TILE_SIZE + 0.25
    hero.y = point[1]
    assert hero.distance_to(*point) < TILE_SIZE * 1.5
    assert not is_legal_point(world, pathfinding.blocked_tiles_for([building]), (hero.x, hero.y))
    assert not movement.repaired_destination_reached(
        hero, world, view["buildings"], building,
        (building.center_x + TILE_SIZE, building.center_y), mode="defense",
    )


def test_republished_defense_task_still_retries_after_threat_priority_ends(setup_route):
    ai, hero, world, building, view = setup_route
    _block_perimeter(world, building)
    defense.defend_castle(ai, hero, view, building)
    first_task = hero.target
    defense.defend_castle(ai, hero, view, building)
    assert hero.target is not first_task
    world.forbidden.clear()
    set_sim_now_ms(1_250)
    movement.handle_moving(ai, hero, view)
    assert hero.target_position is not None


def test_same_task_dictionary_retarget_cannot_reuse_pending_route(setup_route):
    ai, hero, world, building, view = setup_route
    _start_blocked_approach(hero, world, building, view)
    movement.handle_moving(ai, hero, view)
    # This clone compares equal but is not the selected live building.
    hero.target["marketplace"] = SimpleNamespace(**vars(building))
    world.forbidden.clear()
    set_sim_now_ms(1_250)
    movement.handle_moving(ai, hero, view)
    assert hero._ai_exterior_route is None and hero.target_position is None


def test_generic_patrol_only_binds_the_selected_ambient_building(setup_route):
    from ai.behaviors.daily_life import get_ambient_memory
    ai, hero, world, building, view = setup_route
    _start_blocked_approach(hero, world, building, view)
    hero.target = {"type": "patrol"}
    memory = get_ambient_memory(hero)
    previous = memory.get("active_target_ref")
    try:
        memory["active_target_ref"] = building
        movement.handle_moving(ai, hero, view)
        assert hero._ai_exterior_route is not None
        hero.target = {"type": "patrol"}  # a distinct later order
        movement.handle_moving(ai, hero, view)
        assert hero._ai_exterior_route is None
    finally:
        memory["active_target_ref"] = previous


def test_exhausted_budget_defers_without_replacing_a_legal_legacy_path(setup_route):
    ai, hero, world, building, view = setup_route
    budget = navigation.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    defense.defend_home_building(ai, hero, view)
    assert hero.target_position is None
    assert budget._frame_plans == budget.MAX_PLANS_PER_FRAME
    budget.begin_frame()
    defense.defend_home_building(ai, hero, view)
    assert hero.target_position is None  # bounded retry even after budget reset
    set_sim_now_ms(1_250)
    defense.defend_home_building(ai, hero, view)
    assert hero.target_position is not None
