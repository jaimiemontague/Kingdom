"""Behavior regressions for W0 gameplay repairs (no renderer required)."""

from types import SimpleNamespace

import pytest

from config import INITIAL_WAVE, TILE_SIZE
from game.entities.enemy import Goblin, SkeletonArcher
from game.entities.hero import Hero, HeroState
from game.events import EventBus
from game.systems.bounty import Bounty
from game.systems import pathfinding


class Grid:
    width = height = 12

    def __init__(self, blocked=()):
        self.blocked = set(blocked)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked

    def world_to_grid(self, x, y):
        return int(x // TILE_SIZE), int(y // TILE_SIZE)


def footprint(x, y, size=(1, 1)):
    return SimpleNamespace(grid_x=x, grid_y=y, size=size, is_constructed=True)


def test_defend_bounty_ends_after_threat_not_after_full_repair(make_building):
    building = make_building(hp=90, max_hp=100)
    bounty = Bounty(0, 0, 100, "defend_building", building)
    assert not bounty.is_valid([building])
    building.is_under_attack = True
    assert bounty.is_valid([building])
    building.is_under_attack = False
    assert not bounty.is_valid([building])


def test_defend_bounty_sees_nearby_living_enemies(make_building):
    building = make_building(hp=100)
    enemy = Goblin(building.center_x + TILE_SIZE, building.center_y)
    bounty = Bounty(0, 0, 100, "defend_building", building)
    assert bounty.is_valid([building], [enemy])
    enemy.hp = 0
    assert not bounty.is_valid([building], [enemy])
    building.is_constructed = False
    assert bounty.is_valid([building], [enemy])
    building.hp = 0
    assert not bounty.is_valid([building], [enemy])


def test_bounty_ai_commitment_receives_enemy_context(make_building, monkeypatch):
    from ai.behaviors.bounty_pursuit import bounty_commitment_active

    building = make_building(hp=100)
    enemy = Goblin(building.center_x, building.center_y)
    bounty = Bounty(0, 0, 100, "defend_building", building)
    hero = SimpleNamespace(health_percent=1.0, state=HeroState.MOVING,
                           _bounty_commit_until_ms=10000,
                           target={"type": "bounty", "bounty_id": bounty.bounty_id})
    view = {"bounties": [bounty], "buildings": [building], "enemies": [enemy]}
    assert bounty_commitment_active(hero, view, now_ms=1)
    enemy.hp = 0
    assert not bounty_commitment_active(hero, view, now_ms=1)


def test_equal_count_replacement_and_geometry_mutation_refresh_footprints():
    old = footprint(4, 4, (2, 2))
    buildings = [old]
    assert (4, 4) in pathfinding._rebuild_blocked_cache(buildings)
    buildings[0] = footprint(7, 7, (2, 2))
    blocked = pathfinding._rebuild_blocked_cache(buildings)
    assert (4, 4) not in blocked and (7, 7) in blocked
    buildings[0].grid_x = 8
    assert (7, 7) not in pathfinding._rebuild_blocked_cache(buildings)
    assert pathfinding._rebuild_blocked_cache([]) == set()


def test_path_cache_isolated_between_worlds_with_different_corner_walkability():
    open_world = Grid()
    path, _ = pathfinding.find_path(open_world, (0, 0), (2, 2))
    assert (1, 1) in path
    corner_world = Grid({(1, 0)})
    new_path, expansions = pathfinding.find_path(corner_world, (0, 0), (2, 2))
    assert expansions > 0
    assert new_path[1] == (0, 1)


def test_enclosed_goal_rejected_without_expanding():
    obstacles = [footprint(5 + dx, 5 + dy) for dx in (-1, 0, 1)
                 for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
    assert pathfinding.find_path(Grid(), (0, 0), (5, 5), obstacles) == ([], 0)


def test_four_blocked_cardinals_do_not_reject_legal_diagonal():
    obstacles = [footprint(5 + dx, 5 + dy) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))]
    path, _ = pathfinding.find_path(Grid(), (0, 0), (5, 5), obstacles)
    assert path and path[-1] == (5, 5)


def test_enclosed_goal_still_reachable_directly_from_blocked_start():
    obstacles = [footprint(5 + dx, 5 + dy) for dx in (-1, 0, 1)
                 for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
    path, _ = pathfinding.find_path(Grid(), (4, 5), (5, 5), obstacles)
    assert path == [(4, 5), (5, 5)]


def test_unwalkable_start_preserves_legal_direct_goal_ingress():
    world = SimpleNamespace(is_walkable=lambda x, y: (x, y) == (1, 0))
    assert pathfinding.get_neighbors((0, 0), world) == [(1, 0)]
    path, _ = pathfinding.find_path(world, (0, 0), (1, 0))
    assert path == [(0, 0), (1, 0)]


def test_unwalkable_goal_remapped_to_start_is_already_reached():
    world = SimpleNamespace(is_walkable=lambda x, y: (x, y) == (0, 0))
    path, _ = pathfinding.find_path(world, (0, 0), (1, 0))
    assert path == [(0, 0)]


def test_construction_completion_invalidates_once():
    from game.entities.buildings.base import Building

    building = Building(2, 2, "warrior_guild")
    building.mark_unconstructed()
    before = pathfinding._BUILDINGS_REVISION
    assert building.apply_work(1000)
    assert pathfinding._BUILDINGS_REVISION == before + 1
    assert building.apply_work(1)
    assert pathfinding._BUILDINGS_REVISION == before + 1


def test_enemy_replan_does_not_step_backward_to_own_tile_center():
    from game.systems.navigation import advance_along_path_to, get_pathfinding_budget

    world = Grid()
    enemy = Goblin(TILE_SIZE * 2 + TILE_SIZE * 0.75, TILE_SIZE * 2 + TILE_SIZE / 2)
    before = enemy.x
    get_pathfinding_budget().begin_frame()
    advance_along_path_to(enemy, world, [], TILE_SIZE * 5 + TILE_SIZE / 2,
                          enemy.y, 0.05, 1000)
    assert enemy.x > before


def test_waypoint_trim_keeps_a_tile_center_still_ahead():
    from game.systems.navigation import trim_passed_start_waypoint

    path = [(16, 16), (48, 16)]
    trim_passed_start_waypoint(path, 8, 16)
    assert path == [(16, 16), (48, 16)]


@pytest.mark.parametrize("enemy_cls", [Goblin, SkeletonArcher])
def test_first_contact_has_reaction_window_even_after_long_approach(enemy_cls, monkeypatch):
    # W1 replaces the former one-time 400ms arm with each type's real windup.
    clock = [1000]
    monkeypatch.setattr("game.entities.enemy.now_ms", lambda: clock[0])
    enemy = enemy_cls(0, 0)
    target = SimpleNamespace(x=1000.0, y=0.0, hp=1000, is_alive=True, is_inside_building=False)
    hits = []
    target.take_damage = hits.append
    enemy.target = target
    if isinstance(enemy, SkeletonArcher):
        enemy._kite_attempts = enemy._max_kite_attempts
    enemy.update(1.0, [], [target], [])
    target.x, target.y = enemy.x + enemy.attack_range * 0.8, enemy.y
    clock[0] = 10000
    enemy.update(0, [], [target], [])
    duration = 500 if isinstance(enemy, SkeletonArcher) else 350
    assert enemy.attack_windup_resolve_ms == 10000 + duration
    assert not hits
    clock[0] += duration - 1
    enemy.update((duration - 1) / 1000, [], [target], [])
    assert not hits
    clock[0] += 1
    enemy.update(0.001, [], [target], [])
    assert len(hits) == 1
    clock[0] = 10000 + enemy.attack_cooldown_max
    enemy.update((enemy.attack_cooldown_max - duration) / 1000, [], [target], [])
    assert len(hits) == 1
    assert enemy.attack_windup_seq == 2
    clock[0] += duration
    enemy.update(duration / 1000, [], [target], [])
    assert len(hits) == 2


def test_fatal_enemy_hit_records_killer_type():
    target = SimpleNamespace(x=0, y=0, is_alive=True)
    target.take_damage = lambda _damage: setattr(target, "is_alive", False)
    enemy = Goblin(0, 0)
    enemy.target = target
    enemy.do_attack()
    assert target._last_killer_type == "goblin"


def test_capture_callback_prevents_fatal_enemy_metadata_on_living_target():
    target = SimpleNamespace(x=0, y=0, is_alive=True)
    target.take_damage = lambda _damage: setattr(target, "is_alive", False)
    enemy = Goblin(0, 0)
    enemy.target = target
    enemy.on_hero_killed = lambda hero, **kwargs: setattr(hero, "is_alive", True)
    enemy.do_attack()
    assert target.is_alive
    assert not hasattr(target, "_last_killer_type")


def test_retreat_discards_combat_target():
    from ai.behaviors.defense import start_retreat

    hero = SimpleNamespace(target=Goblin(0, 0), state=HeroState.FIGHTING)
    castle = SimpleNamespace(building_type="castle", center_x=160, center_y=160)
    start_retreat(None, hero, {"buildings": [castle]})
    assert hero.target is None
    assert hero.state == HeroState.RETREATING
    assert hero.target_position == (160, 160)


def test_fatal_dragon_cone_records_killer_type():
    from game.content.bosses import ASHWING_BOSS_DEF
    from game.entities.enemy import Dragon
    from game.sim.timebase import set_sim_now_ms
    from game.systems.boss_encounter import BossEncounterSystem
    from game.systems.protocol import SystemContext

    boss = Dragon(320, 320)
    hero = Hero(384, 320, name="Fire target")
    boss.target = hero
    bus = EventBus()
    ctx = SystemContext(heroes=[hero], enemies=[boss], buildings=[], world=None,
                        economy=SimpleNamespace(player_gold=0), event_bus=bus)
    system = BossEncounterSystem()
    try:
        set_sim_now_ms(1000)
        system.register_boss(boss, boss_def=ASHWING_BOSS_DEF, event_bus=bus, now_ms=1000)
        boss.hp = 450
        set_sim_now_ms(1100)
        system.update(ctx, 1 / 60)
        system.update(ctx, 1 / 60)
        hero.hp = 1
        set_sim_now_ms(2500)
        system.update(ctx, 1 / 60)
        assert not hero.is_alive
        assert hero._last_killer_type == "dragon"
    finally:
        set_sim_now_ms(0)


def test_potions_use_sim_time_and_do_not_consume_during_cooldown(monkeypatch):
    clock = [0]
    monkeypatch.setattr("game.entities.hero_economy.sim_now_ms", lambda: clock[0])
    hero = Hero(0, 0, name="Potion test")
    hero.hp, hero.max_hp, hero.potions = 1, 500, 3
    assert hero.use_potion()
    assert not hero.use_potion()
    clock[0] = 2999
    assert not hero.use_potion() and hero.potions == 2
    clock[0] = 3000
    assert hero.use_potion() and hero.potions == 1


def test_trickle_escalation_speeds_up_toward_eight_second_floor(make_world):
    from game.systems.spawner import EnemySpawner

    spawner = EnemySpawner(make_world())
    spawner.initial_no_spawn_ms = 0
    spawner._spawned_first_wave_archer = True
    spawner.stagger_cap = 0
    intervals = []
    for n in range(10):
        spawner.total_spawned = 9 + n * 10
        spawner.enemies_per_wave = 1
        before = spawner.spawn_interval
        spawner.spawn(before / 1000 + 0.001)
        assert spawner.spawn_interval <= before
        intervals.append(spawner.spawn_interval)
    assert intervals[-1] == 8000


@pytest.mark.parametrize("initial", [True, False])
def test_wave_warning_deadline_uses_remaining_simulation_time(monkeypatch, initial):
    import game.systems.wave_events as module
    from game.systems.protocol import SystemContext

    monkeypatch.setattr(module, "sim_now_ms", lambda: 100_000)
    waves = module.WaveEventSystem()
    target_sec = float(INITIAL_WAVE.trigger_sec) if initial else waves._current_event_def().minute * 60
    waves._initial_wave_done = not initial
    waves.elapsed_sec = target_sec - 8
    ctx = SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                        economy=SimpleNamespace(player_gold=0), event_bus=EventBus())
    waves.update(ctx, 0.5)
    warnings = [e for e in ctx.event_bus._queue if e.get("type") == "wave_incoming"]
    assert len(warnings) == 1
    assert warnings[0]["deadline_ms"] == 107_500
