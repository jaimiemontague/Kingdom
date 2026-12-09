"""Obstacle-route commitment fixes the measured detour/direct two-frame cycle."""
from types import SimpleNamespace

import pytest

from game.entities.enemy import Enemy, EnemyState
from game.sim import timebase
from game.systems import navigation as nav, pathfinding


class Grid:
    width = height = 200

    def __init__(self, blocked=()):
        self.blocked = set(blocked)

    def world_to_grid(self, x, y):
        return int(x // 32), int(y // 32)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


def target(x=1000, y=16):
    return SimpleNamespace(x=x, y=y, hp=100, is_alive=True, layer=0)


@pytest.fixture(autouse=True)
def fresh_navigation(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 10000)
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()


def test_exact_seed41_cycle_becomes_continuous_legal_detour_and_arrival(monkeypatch):
    world = Grid({(120, 144)})
    enemy = Enemy(3860.9358416746054, 4641.192465730205, "goblin")
    enemy.target = target(4000, 4224)
    enemy.path = [(3792, 4848), (3824, 4816), (3856, 4784), (3888, 4752), (3920, 4720)]
    enemy._path_goal = (125, 132)
    start, first = (enemy.x, enemy.y), enemy.path[0]
    initial_distance = enemy.distance_to(*first)
    for tick in range(20):
        monkeypatch.setattr(timebase, "_SIM_NOW_MS", 90032 + tick * 17)
        nav.get_pathfinding_budget().begin_frame()
        before = enemy.x, enemy.y
        enemy.update(1 / 60, [enemy.target], [], [], world=world)
        assert nav.is_legal_motion_segment(world, [], before, (enemy.x, enemy.y))
        assert enemy.distance_to(*first) < initial_distance - tick * 1.5
        assert enemy._obstacle_route is not None and nav.get_pathfinding_budget()._frame_plans == 0
    assert enemy.distance_to(*start) == pytest.approx(30)
    # Continue through completion of the detour and actual combat-range arrival.
    completed = False
    for tick in range(20, 1000):
        monkeypatch.setattr(timebase, "_SIM_NOW_MS", 90032 + tick * 17)
        nav.get_pathfinding_budget().begin_frame()
        before = enemy.x, enemy.y
        enemy.update(1 / 60, [enemy.target], [], [], world=world)
        assert nav.is_legal_motion_segment(world, [], before, (enemy.x, enemy.y))
        completed |= enemy._obstacle_route is None
        if enemy.state == EnemyState.ATTACKING:
            break
    assert completed and enemy.state == EnemyState.ATTACKING and enemy._obstacle_route is None


@pytest.mark.parametrize("deferred", [True, False])
def test_empty_deferred_or_failed_plan_preserves_commitment(monkeypatch, deferred):
    world, enemy = Grid({(1, 0)}), Enemy(16, 16, "goblin")
    enemy.target = target()
    budget = nav.get_pathfinding_budget()
    if deferred:
        budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    else:
        monkeypatch.setattr(nav, "compute_path_worldpoints", lambda *args, **kwargs: [])
    for tick in range(2):
        monkeypatch.setattr(timebase, "_SIM_NOW_MS", 10000 + tick * 17)
        enemy.update(.5, [enemy.target], [], [], world=world)
        assert (enemy.x, enemy.y) == (16, 16) and enemy._obstacle_route is not None
    if deferred:
        assert budget._frame_plans == budget.MAX_PLANS_PER_FRAME and enemy._next_replan_ms == 0
    else:
        assert enemy._path_failed


@pytest.mark.parametrize("boundary", ["target", "removed", "dead_target", "captured", "world", "layer", "relocated", "clock_reset"])
def test_commitment_does_not_survive_invalid_target_or_lifecycle_boundary(monkeypatch, boundary):
    world, enemy = Grid(), Enemy(16, 16, "goblin")
    enemy.target = target()
    original = enemy.target
    enemy._obstacle_route = (original, world, 0, 0, 10000)
    roster = [original]
    if boundary == "target":
        enemy.target = target(1000, 48)
        roster = [enemy.target]
    elif boundary == "removed":
        roster = []
    elif boundary == "dead_target":
        original.is_alive, original.hp = False, 0
    elif boundary == "captured":
        original.is_captured = True
    elif boundary == "world":
        world = Grid()
    elif boundary == "layer":
        enemy.layer = -1
    elif boundary == "relocated":
        enemy._relocation_seq = 1
    elif boundary == "clock_reset":
        monkeypatch.setattr(timebase, "_SIM_NOW_MS", 0)
    enemy.update(1 / 60, roster, [], [], world=world)
    assert enemy._obstacle_route is None


def test_attack_arrival_and_own_death_clear_commitment_without_cooldown_change():
    world, enemy = Grid(), Enemy(16, 16, "goblin")
    enemy.target = target(36, 16)
    enemy._obstacle_route = (enemy.target, world, 0, 0, 10000)
    enemy.attack_cooldown = 731
    enemy.update(.1, [enemy.target], [], [], world=world)
    assert enemy._obstacle_route is None and enemy.attack_cooldown == 631
    enemy._obstacle_route = (enemy.target, world, 0, 0, 10000)
    enemy.take_damage(10000)
    assert enemy._obstacle_route is None


def test_moving_same_target_uses_existing_goal_commit_and_shared_budget(monkeypatch):
    world, enemy = Grid(), Enemy(16, 16, "goblin")
    enemy.target = target()
    enemy.path, enemy._path_goal = [(48, 16), (80, 16)], (31, 0)
    enemy._path_commit_until_ms = 11000
    enemy._obstacle_route = (enemy.target, world, 0, 0, 10000)
    enemy.target.x = 1032
    enemy.update(1 / 60, [enemy.target], [], [], world=world)
    assert enemy._path_goal == (31, 0) and nav.get_pathfinding_budget()._frame_plans == 0
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 11001)
    enemy.update(1 / 60, [enemy.target], [], [], world=world)
    assert enemy._path_goal == (32, 0) and nav.get_pathfinding_budget()._frame_plans == 1
    assert enemy._obstacle_route is not None


def test_unobstructed_direct_motion_never_activates_commitment():
    world, enemy = Grid(), Enemy(16, 16, "goblin")
    enemy.target = target(1024, 128)
    expected = nav.step_towards(enemy.x, enemy.y, 1024, 128, enemy.speed, .1)[:2]
    enemy.update(.1, [enemy.target], [], [], world=world)
    assert (enemy.x, enemy.y) == expected and enemy._obstacle_route is None
    assert nav.get_pathfinding_budget()._frame_plans == 0
