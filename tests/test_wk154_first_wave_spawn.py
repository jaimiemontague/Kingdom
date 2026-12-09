"""First trickle actor uses live footprint context without consuming blocked waves."""
import random
from types import SimpleNamespace

import pytest

from config import MAP_WIDTH, MAP_HEIGHT, TILE_SIZE
import game.entities.enemy as enemy_module
from game.entities.enemy import SkeletonArcher
from game.entities.buildings.base import Building
from game.systems import spawner as spawner_module
from game.systems.spawner import EnemySpawner
from game.systems.pathfinding import blocked_tiles_for, invalidate_blocked_cache
from game.sim.placement import is_legal_point


class Grid:
    width, height = MAP_WIDTH, MAP_HEIGHT
    def __init__(self, blocked=(), *, open=True):
        self.blocked, self.open, self.checks = set(blocked), open, 0
    def is_walkable(self, x, y):
        self.checks += 1
        return self.open and 0 <= x < self.width and 0 <= y < self.height and (x, y) not in self.blocked


@pytest.fixture(autouse=True)
def isolated_constructors(monkeypatch):
    # Older standalone spawner fixtures replace this module symbol directly.
    monkeypatch.setattr(spawner_module, 'SkeletonArcher', SkeletonArcher)
    monkeypatch.setattr(enemy_module, '_next_enemy_id', 0)
    invalidate_blocked_cache()


def configured(world=None):
    spawner = EnemySpawner(world or Grid())
    spawner.rng = random.Random(83)
    spawner.initial_no_spawn_ms = 0
    spawner.first_wave_interval_ms = 100
    return spawner


def footprint(x, y, size=(3, 3)):
    building = Building(x, y, 'palace')
    building.size = size
    return building


def preferred():
    return ((MAP_WIDTH // 2) * TILE_SIZE + TILE_SIZE // 2,
            (MAP_HEIGHT // 2 - 10) * TILE_SIZE + TILE_SIZE // 2)


def test_real_first_archer_avoids_measured_palace_footprint():
    spawner = configured()
    palace = footprint(124, 113)
    before_rng = spawner.rng.getstate()
    actor, = spawner.spawn(.1, buildings=[palace])
    assert isinstance(actor, SkeletonArcher)
    assert (actor.x, actor.y) == (4016, 3760)  # Next original preferred candidate.
    assert is_legal_point(spawner.world, blocked_tiles_for([palace]), (actor.x, actor.y))
    assert spawner.rng.getstate() == before_rng
    assert (spawner.total_spawned, spawner.wave_number, spawner.enemies_per_wave) == (1, 1, 1)


def test_legal_preferred_point_and_ordinary_timer_are_unchanged():
    spawner = configured()
    assert spawner.spawn(.099, buildings=[]) == []
    actor, = spawner.spawn(.001, buildings=[])
    assert isinstance(actor, SkeletonArcher) and (actor.x, actor.y) == preferred()
    assert spawner.spawn_timer == 0 and spawner._spawned_first_wave_archer
    assert spawner.spawn(0, buildings=[]) == [] and spawner.total_spawned == 1


def test_all_original_candidates_and_center_blocked_use_bounded_legal_fallback():
    cx, cy = MAP_WIDTH // 2, MAP_HEIGHT // 2
    offsets = [(0,-10),(0,-8),(0,10),(-10,0),(10,0),(0,-14),(0,14),(0,0)]
    world = Grid({(cx+dx, cy+dy) for dx,dy in offsets})
    spawner = configured(world)
    actor, = spawner.spawn(.1, buildings=[])
    assert (actor.x, actor.y) == (cx*TILE_SIZE+TILE_SIZE//2, (cy-1)*TILE_SIZE+TILE_SIZE//2)
    assert is_legal_point(world, set(), (actor.x,actor.y))
    assert world.checks <= 7 + 545 + 1  # Seven legacy candidates plus bounded radius16 search.


@pytest.mark.parametrize('cap', [0, 1, 4])
def test_no_space_defers_without_rng_id_counter_or_queue_consumption_then_resumes_once(cap):
    world = Grid(open=False)
    spawner = configured(world); spawner.stagger_cap = cap
    before_rng = spawner.rng.getstate()
    before_ids = enemy_module._next_enemy_id
    for _ in range(3):
        world.checks = 0
        assert spawner.spawn(.1, buildings=[]) == []
        assert world.checks <= 7 + 545
        assert spawner.rng.getstate() == before_rng and enemy_module._next_enemy_id == before_ids
        assert spawner.total_spawned == 0 and not spawner._spawned_first_wave_archer
        assert spawner.wave_number == 1 and spawner.enemies_per_wave == 1 and spawner._pending_spawns == []
    assert spawner.spawn_timer == 300 and spawner.elapsed_ms == 300
    world.open = True
    actor, = spawner.spawn(0, buildings=[])
    assert isinstance(actor, SkeletonArcher) and (actor.x,actor.y) == preferred()
    assert spawner.total_spawned == 1 and spawner.spawn_timer == 0
    assert enemy_module._next_enemy_id == before_ids + 1 and spawner.rng.getstate() == before_rng
    assert spawner.spawn(0, buildings=[]) == [] and spawner._pending_spawns == []


def test_live_replaced_building_list_releases_the_due_first_actor():
    spawner = configured()
    cover = footprint(MAP_WIDTH//2-16, MAP_HEIGHT//2-16, (33,33))
    assert spawner.spawn(.1, buildings=[cover]) == []
    actor, = spawner.spawn(0, buildings=[])
    assert (actor.x,actor.y) == preferred() and spawner.total_spawned == 1


def test_protocol_update_uses_current_context_buildings_each_time():
    spawner = configured()
    cover = footprint(MAP_WIDTH//2-16, MAP_HEIGHT//2-16, (33,33))
    context = SimpleNamespace(buildings=[cover], enemies=[])
    spawner.update(context, .1)
    assert context.enemies == [] and spawner.total_spawned == 0
    context.buildings = [footprint(124,113)]
    spawner.update(context, 0)
    actor, = context.enemies
    assert isinstance(actor,SkeletonArcher) and (actor.x,actor.y) == (4016,3760)


@pytest.mark.parametrize('cap', [0, 2, 4])
def test_blocked_preflight_preserves_rng_type_position_queue_and_escalation_order(cap):
    baseline = configured(); delayed = configured(Grid(open=False))
    for spawner in (baseline,delayed):
        spawner.enemies_per_wave = 10
        spawner.stagger_cap = cap
        spawner.spawn_interval = 1_000_000
    expected = baseline.spawn(.1, buildings=[])
    assert delayed.spawn(.1, buildings=[]) == []
    assert delayed.total_spawned == 0 and delayed.wave_number == 1
    delayed.world.open = True
    actual = delayed.spawn(0, buildings=[])
    lengths = [len(actual)]
    while baseline._pending_spawns or delayed._pending_spawns:
        assert len(baseline._pending_spawns) == len(delayed._pending_spawns)
        expected.extend(baseline.spawn(0, buildings=[]))
        batch = delayed.spawn(0, buildings=[]);actual.extend(batch);lengths.append(len(batch))
    signature = lambda actors: [(type(a).__name__, a.x, a.y, a.hp, a.attack_power) for a in actors]
    assert signature(actual) == signature(expected)
    assert delayed.rng.getstate() == baseline.rng.getstate()
    assert delayed.total_spawned == baseline.total_spawned == 10
    assert delayed.wave_number == baseline.wave_number == 2
    assert delayed.spawn_interval == baseline.spawn_interval and delayed.enemies_per_wave == baseline.enemies_per_wave
    assert lengths == ([10] if cap == 0 else ([2]*5 if cap == 2 else [4,4,2]))


def test_legal_no_context_caller_retains_original_preferred_point():
    spawner = configured()
    actor, = spawner.spawn(.1)
    assert isinstance(actor,SkeletonArcher) and (actor.x,actor.y) == preferred()


def test_reset_clears_a_deferred_first_wave_without_phantom_actor():
    spawner = configured(Grid(open=False))
    assert spawner.spawn(.1, buildings=[]) == []
    spawner.reset()
    assert spawner.elapsed_ms == spawner.spawn_timer == spawner.total_spawned == 0
    assert not spawner._spawned_first_wave_archer and spawner._pending_spawns == []
    spawner.world.open = True
    assert spawner.spawn(.099, buildings=[]) == []
    actor, = spawner.spawn(.001, buildings=[])
    assert isinstance(actor,SkeletonArcher) and spawner.total_spawned == 1


def test_disabled_spawner_does_not_resolve_or_consume_a_deferred_wave():
    spawner = configured(Grid(open=False))
    assert spawner.spawn(.1, buildings=[]) == []
    spawner.set_enabled(False)
    before = (spawner.elapsed_ms,spawner.spawn_timer,spawner.world.checks,spawner.rng.getstate())
    spawner.world.open = True
    assert spawner.spawn(10, buildings=[]) == []
    assert before == (spawner.elapsed_ms,spawner.spawn_timer,spawner.world.checks,spawner.rng.getstate())
    spawner.set_enabled(True)
    assert len(spawner.spawn(0, buildings=[])) == 1
