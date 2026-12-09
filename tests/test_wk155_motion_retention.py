"""Real-producer controls for the R1l passive separation record additions."""
from types import SimpleNamespace

import pytest

from tools.probe_motion_quality import FlatGrid, MotionObserver


@pytest.fixture(autouse=True)
def _isolate_pathfinding_module_caches():
    """WK155 R3 fixed defect (order-dependent, reproduced on clean ae802278).

    These scenes plan real routes on test-local FlatGrid worlds, which leaves
    game.systems.pathfinding's MODULE-GLOBAL caches — notably
    _PATH_CACHE_WORLD, the cache validity token — referencing test-local
    objects after the test ends. A later in-process independent M2 attach
    (test_wk155_motion_observer.py::test_profiler_suspension_...) serializes
    those authoritative globals and correctly faults on the unregistered test
    type ('unregistered type tools.probe_motion_quality.FlatGrid'). Restore
    the module's pristine import-time cache state after every test; the
    monotonic _BUILDINGS_REVISION counter is deliberately left alone. Proper
    isolation, never reordering or skipping.
    """
    yield
    from game.systems import pathfinding
    pathfinding._PATH_CACHE.clear()
    pathfinding._PATH_CACHE_WORLD = None
    pathfinding._BLOCKED_CACHE = set()
    pathfinding._BLOCKED_CACHE_KEY = ()


@pytest.fixture
def scene():
    from game.entities.hero import Hero
    from game.sim.timebase import set_sim_now_ms

    set_sim_now_ms(0)
    sim = SimpleNamespace(_sim_now_ms=0, heroes=[], enemies=[], peasants=[],
                          guards=[], quest_givers=[], tax_collector=None,
                          world=FlatGrid(32), buildings=[])

    def hero(x, y):
        actor = Hero(x, y, 'warrior', hero_id=f'retention-{len(sim.heroes)}',
                     name='Retention control')
        sim.heroes.append(actor)
        return actor

    yield sim, hero
    set_sim_now_ms(None)


def advance(sim, operation):
    from game.sim.timebase import set_sim_now_ms

    sim._sim_now_ms += 50
    set_sim_now_ms(sim._sim_now_ms)
    operation()


def actor_record(observer, phase, actor):
    return next(row for row in phase['actors']
                if row['incarnation'] == observer.identity(actor))


@pytest.mark.parametrize('coincident', [False, True])
def test_push_receipt_joins_real_call_start_to_actual_commit(scene, coincident):
    from game.sim.separation import apply_entity_separation

    sim, hero = scene
    actors = [hero(336, 336), hero(336 if coincident else 344, 336)]
    starts = [(actor.x, actor.y) for actor in actors]
    with MotionObserver(sim) as observer:
        observer.step(lambda: advance(sim, lambda: apply_entity_separation(sim, .05)))
    phase, = observer.separation_phases
    assert phase['disposition'] == 'ordinary_pass'
    assert phase['ordinary_loop_entered'] and phase['ordinary_parity']
    assert phase['alive_count'] == phase['grid_actor_count'] == 2
    assert phase['transfer_cursor_entry'] == phase['transfer_cursor_return'] == 0
    assert phase['push_indices'] == [0, 1]
    assert len(observer.pushes) == 2
    for actor, start in zip(actors, starts):
        row = actor_record(observer, phase, actor)
        push, = [p for p in observer.pushes if p['incarnation'] == row['incarnation']]
        assert (actor.x, actor.y) != start
        assert push['call_start_xy'] == list(start) == row['entry_xy']
        assert row['post_recovery_pre_push_xy'] == list(start)
        assert push['separation_return_xy'] == row['return_xy'] == [actor.x, actor.y]
        assert [start[i] + push['accepted'][i] for i in (0, 1)] == pytest.approx(row['return_xy'])
        assert push['endpoint_commit_verified'] and push['commit_verified']
        assert push['unique_actor_pass'] and push['separation_phase_id'] == phase['phase_id']
        assert bool(push['coincidence_peers']) is coincident
        assert row['ordinary_application'] and row['push_attempts'] == 1


@pytest.mark.parametrize('outcome', ['slide', 'veto'])
def test_real_legality_result_preserves_attempt_even_when_slide_or_veto(scene, outcome):
    from game.sim.separation import apply_entity_separation

    sim, hero = scene
    actor = hero(31, 31)
    hero(26, 26)
    sim.world.is_walkable = (lambda x, y: (x, y) != (1, 1)) if outcome == 'slide' else (
        lambda x, y: (x, y) == (0, 0))
    with MotionObserver(sim) as observer:
        observer.step(lambda: advance(sim, lambda: apply_entity_separation(sim, .05)))
    push, = [p for p in observer.pushes if p['incarnation'] == observer.identity(actor)]
    assert all(component > 0 for component in push['requested'])
    assert push['accepted'] != push['requested']
    assert sum(component != 0 for component in push['accepted']) == (1 if outcome == 'slide' else 0)
    assert push['call_start_xy'] == [31, 31]
    assert push['separation_return_xy'] == [actor.x, actor.y]
    assert push['endpoint_commit_verified'] and push['unique_actor_pass']
    assert actor_record(observer, observer.separation_phases[0], actor)['push_attempts'] == 1


def test_zero_force_roster_and_skipped_cadence_are_distinct(scene):
    from game.entities.building import Building
    from game.sim.separation import apply_entity_separation

    sim, hero = scene
    hero(336, 336)
    hero(600, 600)
    interior = hero(700, 700)
    building = Building(23, 23, 'retention_control')
    sim.buildings = [building]
    assert interior.start_resting_at_building(building, duration_sec=30)
    with MotionObserver(sim) as observer:
        for _ in range(3):
            observer.step(lambda: advance(sim, lambda: apply_entity_separation(sim, .05)))
    assert not observer.pushes
    assert [p['disposition'] for p in observer.separation_phases] == [
        'ordinary_pass', 'cadence_skipped', 'ordinary_pass']
    assert [(p['tick_before'], p['tick_after']) for p in observer.separation_phases] == [(0, 1), (1, 2), (2, 3)]
    for phase in observer.separation_phases[::2]:
        assert phase['alive_count'] == 3 and phase['grid_actor_count'] == 2
        assert sum(row['ordinary_application'] for row in phase['actors']) == 2
        assert not actor_record(observer, phase, interior)['ordinary_application']
        assert actor_record(observer, phase, interior)['entry_flags']['inside']
        assert all(row['entry_xy'] == row['return_xy'] for row in phase['actors'])
    skipped = observer.separation_phases[1]
    assert not skipped['ordinary_loop_entered'] and not skipped['ordinary_parity']
    assert len(skipped['actors']) == 3  # Early return is not an empty live population.
    assert all(row['entry_flags']['alive'] for row in skipped['actors'])
    assert not any(row['ordinary_application'] for row in skipped['actors'])


def test_single_alive_actor_records_early_return_without_an_application(scene):
    from game.sim.separation import apply_entity_separation

    sim, hero = scene
    actor = hero(336, 336)
    with MotionObserver(sim) as observer:
        observer.step(lambda: advance(sim, lambda: apply_entity_separation(sim, .05)))
    phase, = observer.separation_phases
    assert phase['disposition'] == 'fewer_than_two_alive'
    assert phase['alive_roster_incarnations'] == [observer.identity(actor)]
    assert phase['alive_count'] == 1 and phase['grid_actor_count'] == 0
    assert not actor_record(observer, phase, actor)['ordinary_application']
    assert not phase['push_indices']


def test_recovery_retains_pre_and_post_transfer_stage_boundaries(scene):
    from game.entities.building import Building
    from game.entities.hero import HeroState
    from game.sim.relocation import unit_roster
    from game.sim.separation import apply_entity_separation

    sim, hero = scene
    actor = hero(336, 336)
    hero(800, 800)
    sim.buildings = [Building(10, 10, 'retention_control')]
    actor.state, actor.target_position = HeroState.MOVING, (400, 400)
    key = next(key for key, entity in unit_roster(sim) if entity is actor)
    sim._placement_recovery_records = {
        key: {'entity': actor, 'progress_ms': 0, 'position': (336, 336)}}
    sim._sim_now_ms = 6000
    with MotionObserver(sim) as observer:
        observer.step(lambda: advance(sim, lambda: apply_entity_separation(sim, .05)))
    phase, = observer.separation_phases
    row = actor_record(observer, phase, actor)
    assert row['entry_xy'] == [336, 336]
    assert row['post_recovery_pre_push_xy'] == row['return_xy'] == [actor.x, actor.y]
    assert row['return_xy'] != row['entry_xy']
    assert row['recovery_delta'] == [actor.x - 336, actor.y - 336]
    retained = observer.transfers[phase['transfer_cursor_entry']:phase['transfer_cursor_return']]
    assert phase['transfer_cursor_entry'] == 0 and phase['transfer_cursor_return'] > 0
    assert any(item['boundary'] == 'relocate_entity' and item['recovery']
               and item['incarnation'] == observer.identity(actor) for item in retained)
    motion = next(item for item in observer.rows if item['incarnation'] == observer.identity(actor))
    assert motion['category'] == 'transfer' and motion['own_delta_provisional'] is None
    assert row['push_attempts'] == 0


def test_collector_late_move_is_after_the_retained_separation_endpoint(scene):
    from game.entities.building import Castle
    from game.entities.tax_collector import TaxCollector, CollectorState
    from game.sim.separation import apply_entity_separation
    from game.systems.navigation import get_pathfinding_budget

    sim, hero = scene
    hero(900, 900)
    castle = Castle(3, 3)
    sim.buildings = [castle]
    collector = sim.tax_collector = TaxCollector(castle)
    collector.x, collector.y = 600, 600
    collector.state = CollectorState.RETURNING
    collector._needs_departure_repair = False
    get_pathfinding_budget().begin_frame()

    def update():
        apply_entity_separation(sim, .05)
        collector.update(.05, sim.buildings, SimpleNamespace(player_gold=0, total_tax_collected=0), sim.world)

    with MotionObserver(sim) as observer:
        observer.step(lambda: advance(sim, update))
    phase, = observer.separation_phases
    row = actor_record(observer, phase, collector)
    motion = next(item for item in observer.rows if item['incarnation'] == observer.identity(collector))
    assert row['entry_xy'] == row['return_xy'] == [600, 600]
    assert row['ordinary_application'] and row['push_attempts'] == 0
    assert motion['after']['xy'] == [collector.x, collector.y] != row['return_xy']
    assert motion['own_delta_provisional'] == [collector.x - 600, collector.y - 600]
    assert phase['transfer_cursor_entry'] == phase['transfer_cursor_return'] == 0


def test_returned_push_vector_alone_is_not_a_coordinate_commit(scene):
    from game.sim.separation import _legal_push

    sim, hero = scene
    actor = hero(336, 336)
    with MotionObserver(sim) as observer:
        observer.step(lambda: advance(sim, lambda: _legal_push(sim.world, set(), actor, 2, 3)))
    push, = observer.pushes
    assert push['accepted'] == [2, 3] and push['call_start_xy'] == [336, 336]
    assert (actor.x, actor.y) == (336, 336)
    assert not push['endpoint_commit_verified'] and not push['commit_verified']
    assert 'separation_phase_id' not in push
    assert not observer.separation_phases
