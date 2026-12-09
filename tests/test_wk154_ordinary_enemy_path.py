"""Real Enemy.update controls for the observed unsafe ordinary retained leg."""
from types import SimpleNamespace

import pytest

from game.entities.enemy import Enemy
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


class WatchedEnemy(Enemy):
    def __setattr__(self, key, value):
        if key in ("x", "y") and "writes" in self.__dict__:
            self.writes.append((key, value))
        super().__setattr__(key, value)


class WatchedPath(list):
    pops = 0

    def pop(self, *args):
        self.pops += 1
        return super().pop(*args)


@pytest.fixture(autouse=True)
def fresh_navigation(monkeypatch):
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 41310)
    monkeypatch.setattr(nav, "_pathfinding_budget", nav.PathfindingBudget())
    pathfinding.invalidate_blocked_cache()


def retained_seed41_leg():
    enemy = WatchedEnemy(3850.3415952256223, 4574.7491004549565, "goblin")
    enemy.writes = []
    enemy.target = SimpleNamespace(x=4016, y=4240, hp=100, is_alive=True, layer=0)
    enemy.path = WatchedPath([(3728, 4816), (3728, 4784), (3760, 4752)])
    enemy._path_goal = (125, 132)
    enemy._next_replan_ms = 0
    enemy.attack_cooldown = 731
    return enemy


def test_real_ordinary_update_holds_unsafe_leg_then_replans_with_one_plan(monkeypatch):
    enemy, world = retained_seed41_leg(), Grid({(120, 143)})
    original, route, target = (enemy.x, enemy.y), enemy.path, enemy.target
    assert enemy.distance_to(target.x, target.y) < 32 * 12  # Ordinary, not far branch.
    enemy.update(1 / 60, [], [enemy.target], [], world=world)
    assert (enemy.x, enemy.y) == original and enemy.writes == []
    assert route == [(3728, 4816), (3728, 4784), (3760, 4752)] and route.pops == 0
    assert enemy.path == [] and nav.get_pathfinding_budget()._frame_plans == 0
    assert enemy.target is target and enemy.attack_cooldown == pytest.approx(731 - 1000 / 60)
    assert enemy.attack_windup_seq == 0
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 41327)
    enemy.update(1 / 60, [], [enemy.target], [], world=world)
    assert (enemy.x, enemy.y) != original
    assert nav.is_legal_motion_segment(world, [], original, (enemy.x, enemy.y))
    assert nav.get_pathfinding_budget()._frame_plans == 1
    assert enemy.target is target and enemy.attack_cooldown == pytest.approx(731 - 2000 / 60)


def test_real_ordinary_deferred_replan_keeps_budget_and_safe_fallback_contract(monkeypatch):
    enemy, world = retained_seed41_leg(), Grid({(120, 143)})
    enemy.update(1 / 60, [], [enemy.target], [], world=world)
    original = enemy.x, enemy.y
    budget = nav.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    observed = []
    compute = nav.compute_path_worldpoints

    def watched(*args, **kwargs):
        result = compute(*args, **kwargs)
        observed.append(result)
        return result

    monkeypatch.setattr(nav, "compute_path_worldpoints", watched)
    monkeypatch.setattr(timebase, "_SIM_NOW_MS", 41327)
    enemy.update(1 / 60, [], [enemy.target], [], world=world)
    assert observed == [None] and budget._frame_plans == budget.MAX_PLANS_PER_FRAME
    assert enemy.path == [] and enemy._next_replan_ms == 0
    # Existing bounded fallback may move if its actual step is safe; never claim
    # a deferred plan succeeded or allow the discarded unsafe waypoint through.
    assert nav.is_legal_motion_segment(world, [], original, (enemy.x, enemy.y))
    assert enemy.distance_to(*original) <= enemy.speed / 60 + 1e-9


def test_real_ordinary_legal_retained_step_preserves_arithmetic_and_cooldown():
    enemy = WatchedEnemy(16, 16, "goblin")
    enemy.target = SimpleNamespace(x=200, y=16, hp=100, is_alive=True, layer=0)
    enemy.path = WatchedPath([(48, 48), (80, 48)])
    enemy._path_goal = (6, 0)
    enemy.attack_cooldown = 731
    route, target = enemy.path, enemy.target
    expected = nav.step_towards(16, 16, 48, 48, enemy.speed, .1)[:2]
    enemy.update(.1, [], [enemy.target], [], world=Grid())
    assert (enemy.x, enemy.y) == expected and enemy.path is route and route.pops == 0
    assert enemy.target is target and enemy.attack_cooldown == 631
    assert enemy.attack_windup_seq == 0 and nav.get_pathfinding_budget()._frame_plans == 0
