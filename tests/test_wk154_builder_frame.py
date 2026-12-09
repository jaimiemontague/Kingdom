"""Independent clock/budget controls for the direct builder fixture repair."""
from types import SimpleNamespace

import pygame
import pytest

from game.sim import timebase
from game.systems import navigation


@pytest.fixture
def parent_clock_and_budget():
    old_clock = timebase._SIM_NOW_MS
    old_budget = navigation.get_pathfinding_budget()
    parent_budget = navigation.PathfindingBudget()
    parent_budget.record_plan(17)
    timebase.set_sim_now_ms(777)
    navigation._pathfinding_budget = parent_budget
    try:
        yield
        # unit_sim_frame's monkeypatch finalizer runs before this outer fixture.
        assert timebase._SIM_NOW_MS == 777
        assert navigation.get_pathfinding_budget() is parent_budget
        assert parent_budget._frame_plans == 1
        assert parent_budget._frame_expansions == 17
    finally:
        timebase.set_sim_now_ms(old_clock)
        navigation._pathfinding_budget = old_budget


def test_one_frame_shares_clock_and_defers_excess_actor_paths(
    parent_clock_and_budget, unit_sim_frame,
):
    world = SimpleNamespace(
        width=16, height=16,
        is_walkable=lambda x, y: 0 <= x < 16 and 0 <= y < 16,
        world_to_grid=lambda x, y: (int(x // 32), int(y // 32)),
    )
    budget = navigation.get_pathfinding_budget()
    results = []
    with unit_sim_frame(.2):
        for _ in range(budget.MAX_PLANS_PER_FRAME + 1):
            results.append(navigation.compute_path_worldpoints(world, [], 16, 16, 112, 16))
            assert timebase.now_ms() == 200  # More actors do not advance time.
    assert all(results[:-1])
    assert results[-1] is None  # The shared limit is still enforced.
    assert budget._frame_plans == budget.MAX_PLANS_PER_FRAME
    with unit_sim_frame(.05):
        assert timebase.now_ms() == 250
        assert navigation.compute_path_worldpoints(world, [], 16, 16, 112, 16)
    assert budget._frame_plans == 1


def test_real_scheduler_releases_builder_deadline_and_deferred_budget(unit_sim_frame, monkeypatch):
    """Actual scheduler + SimEngine + builder: no unit-frame helper is invoked."""
    from game.engine import GameEngine
    from game.entities.builder_peasant import BuilderPeasant
    from game.entities.neutral_buildings import House
    from game.world import TileType, Visibility

    monkeypatch.setattr(timebase, "_TIME_MULTIPLIER", 1.0)
    engine = GameEngine(headless=True)
    timebase.set_time_multiplier(1.0)
    sim = engine.sim
    castle = next(b for b in sim.buildings if b.building_type == "castle")
    plot = House(144, 138, is_constructed=False)
    sim.buildings = [castle, plot]
    sim.heroes = []
    sim.enemies = []
    sim.guards = []
    for y in range(136, 145):
        for x in range(136, 149):
            sim.world.set_tile(x, y, TileType.GRASS)
            sim.world.visibility[y][x] = Visibility.VISIBLE
            sim._tree_growth_by_tile.pop((x, y), None)
    builder = BuilderPeasant(138.5 * 32, 138.5 * 32, castle=castle, target_building=plot)
    builder._next_exterior_replan_ms = 200
    sim.peasants = [builder]
    initial = builder.x, builder.y
    original_update = builder.update
    records = []

    def observe_and_apply_one_frame_pressure(dt, state):
        budget = navigation.get_pathfinding_budget()
        before_plans = budget._frame_plans
        now = timebase.now_ms()
        if now == 200:
            # Explicitly model earlier actors consuming this frame's allowance.
            budget.record_plan(budget.MAX_EXPANSIONS_PER_FRAME)
        original_update(dt, state)
        records.append((now, before_plans, (builder.x, builder.y), bool(builder.path)))

    monkeypatch.setattr(builder, "update", observe_and_apply_one_frame_pressure)
    try:
        for _ in range(6):
            engine.tick_simulation(.05)
        assert [r[0] for r in records] == [50, 100, 150, 200, 250, 300]
        assert all(r[1] == 0 for r in records)
        assert all(r[2] == initial and not r[3] for r in records[:4])
        # The first successful path consumes its current-tile starting waypoint.
        assert records[4][3]
        assert records[5][2] != initial and records[5][3]
        assert sim._sim_now_ms == 300 and engine._sim_tick_counter == 6
    finally:
        pygame.quit()
