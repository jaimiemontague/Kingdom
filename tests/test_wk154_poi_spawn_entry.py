"""Real POI producer/event/engine entry contracts; no recovery masks bad births."""
import pytest
import json
from random import Random

from config import TILE_SIZE
from game.entities.hero import Hero
from game.entities.poi import PointOfInterest, POI_DEFINITIONS
from game.sim.determinism import get_rng
from game.sim_engine import SimEngine
from game.world import World, TileType
import game.entities.enemy as enemy_module
import game.sim_engine as engine_module


@pytest.fixture
def sim(monkeypatch):
    monkeypatch.setattr(World, 'generate_terrain', lambda self: None)
    monkeypatch.setattr(World, 'generate_heightmap', lambda self: None)
    value = SimEngine()
    value.world.width = value.world.height = 48
    value.world.tiles = [[TileType.GRASS] * 48 for _ in range(48)]
    value.poi_interaction_system._sim_engine = value
    value.event_bus.subscribe('poi_combat_triggered', value._on_poi_combat_triggered)
    value._test_spawn_rngs = []
    original_rng = engine_module.get_rng
    def tracked_rng(tag=None):
        rng = original_rng(tag)
        if tag == 'poi_combat_spawn':
            value._test_spawn_rngs.append(rng)
        return rng
    monkeypatch.setattr(engine_module, 'get_rng', tracked_rng)
    return value


def add_poi(sim, kind='poi_abandoned_camp', gx=20, gy=20):
    poi = PointOfInterest(gx, gy, POI_DEFINITIONS[kind])
    poi.is_discovered = True
    sim.pois.append(poi)
    sim.buildings.append(poi)
    hero = Hero((gx - .5) * TILE_SIZE, poi.center_y, hero_id='poi_tester', name='Tester')
    sim.heroes.append(hero)
    return poi, hero


def interact(sim):
    sim.poi_interaction_system.check_interactions(
        sim.heroes, sim.pois, sim.world, sim.economy, sim.event_bus, 1 / 60)


def assert_legal(sim, enemy):
    gx, gy = int(enemy.x // TILE_SIZE), int(enemy.y // TILE_SIZE)
    assert 0 <= gx < sim.world.width and 0 <= gy < sim.world.height
    assert sim.world.is_walkable(gx, gy)
    assert all(not (b.grid_x <= gx < b.grid_x + b.size[0]
                    and b.grid_y <= gy < b.grid_y + b.size[1]) for b in sim.buildings)


@pytest.mark.parametrize('kind,count', [('poi_abandoned_camp', 2), ('poi_ruined_outpost', 3)])
def test_actual_producer_defenders_enter_legally(sim, kind, count):
    add_poi(sim, kind)
    interact(sim)
    assert not sim.enemies  # real EventBus is queued
    sim.event_bus.flush()
    assert len(sim.enemies) == count
    for enemy in sim.enemies:
        assert_legal(sim, enemy)


def test_actual_producer_no_space_does_not_consume_defenders_or_rng(sim):
    add_poi(sim)
    sim.world.tiles = [[TileType.WATER] * 48 for _ in range(48)]
    rng = get_rng('poi_combat_spawn')
    state = rng.getstate()
    interact(sim)
    sim.event_bus.flush()
    assert sim.enemies == []
    assert rng.getstate() == state
    assert sim._test_spawn_rngs[-1].getstate() == state


def test_second_hero_cannot_claim_outpost_before_event_flush(sim):
    poi, hero = add_poi(sim, 'poi_ruined_outpost')
    sim.heroes.append(Hero(hero.x, hero.y, hero_id='poi_second', name='Second'))
    interact(sim)
    assert not poi.grants_vision
    assert not sim.enemies


def queued_event(sim):
    return next(e for e in sim.event_bus._queue if e['type'] == 'poi_combat_triggered')


def retry(sim, now, dt=.017):
    sim._sim_now_ms = now
    sim._retry_poi_combat_spawns(dt)


def block_world(sim):
    sim.world.tiles = [[TileType.WATER] * sim.world.width for _ in range(sim.world.height)]


def test_no_space_reopens_once_without_ids_rng_or_retrigger(sim):
    poi, _ = add_poi(sim)
    block_world(sim)
    rng = get_rng('poi_combat_spawn')
    state, next_id = rng.getstate(), enemy_module._next_enemy_id
    interact(sim)
    event = dict(queued_event(sim))
    sim.event_bus.emit(dict(event))
    sim.event_bus.flush()
    assert len(sim._poi_spawn_pending) == 1
    assert enemy_module._next_enemy_id == next_id
    assert sim._test_spawn_rngs[-1].getstate() == state
    sim.world.tiles[19][20] = TileType.GRASS
    retry(sim, 499)
    retry(sim, 500, dt=0)
    assert not sim.enemies and rng.getstate() == state
    retry(sim, 500)
    assert len(sim.enemies) == 2 and poi.interaction_count == 1
    assert poi._combat_spawn_status == 'committed'
    assert not sim._poi_spawn_pending and not sim._poi_spawn_requests
    committed_rng = sim._test_spawn_rngs[-1]
    committed_state = committed_rng.getstate()
    calls = len(sim._test_spawn_rngs)
    sim.event_bus.emit(event)
    sim.event_bus.flush()
    retry(sim, 1500)
    interact(sim)
    sim.event_bus.flush()
    assert len(sim.enemies) == 2 and committed_rng.getstate() == committed_state
    assert len(sim._test_spawn_rngs) == calls
    assert enemy_module._next_enemy_id == next_id + 2
    for enemy in sim.enemies:
        assert_legal(sim, enemy)


def test_entire_batch_preflight_before_first_constructor(sim, monkeypatch):
    add_poi(sim)
    block_world(sim)
    rng = get_rng('poi_combat_spawn')
    rng.seed(0)
    original_rng = engine_module.get_rng
    monkeypatch.setattr(engine_module, 'get_rng', lambda tag=None:
                        rng if tag == 'poi_combat_spawn' else original_rng(tag))
    # Candidate1 tile(21,21) can reach this tile at radius16; candidate2
    # tile(20,20) cannot. Neither has any legal footprint perimeter tile.
    sim.world.tiles[21][37] = TileType.GRASS
    state, next_id = rng.getstate(), enemy_module._next_enemy_id
    interact(sim)
    sim.event_bus.flush()
    assert not sim.enemies
    assert enemy_module._next_enemy_id == next_id and rng.getstate() == state
    sim.world.tiles[21][35] = TileType.GRASS
    retry(sim, 500)
    assert len(sim.enemies) == 2
    for enemy in sim.enemies:
        assert_legal(sim, enemy)


@pytest.mark.parametrize('change', ['remove_building', 'remove_poi', 'dead', 'replacement',
                                   'new_activation', 'moved', 'world_swap', 'reset'])
def test_pending_source_lifecycle_cancels_without_stray_birth(sim, change):
    poi, _ = add_poi(sim, 'poi_ruined_outpost')
    block_world(sim)
    interact(sim)
    event = dict(queued_event(sim))
    sim.event_bus.flush()
    rng = get_rng('poi_combat_spawn')
    state, next_id = rng.getstate(), enemy_module._next_enemy_id
    if change == 'remove_building':
        sim.buildings.remove(poi)
    elif change == 'remove_poi':
        sim.pois.remove(poi)
    elif change == 'dead':
        poi.hp = 0
    elif change == 'replacement':
        replacement = PointOfInterest(poi.grid_x, poi.grid_y, poi.poi_def)
        replacement.entity_id = poi.entity_id
        sim.buildings[:] = [replacement]
        sim.pois[:] = [replacement]
    elif change == 'new_activation':
        poi.interaction_count += 1
    elif change == 'moved':
        poi.grid_x += 1
    elif change == 'world_swap':
        sim.world = World()
    else:
        sim._reset_poi_combat_spawns()
    retry(sim, 500)
    sim.event_bus.emit(event)
    sim.event_bus.flush()
    assert not sim.enemies and not sim._poi_spawn_pending and not sim._poi_spawn_requests
    assert rng.getstate() == state and enemy_module._next_enemy_id == next_id
    assert poi._combat_spawn_status == 'cancelled' and not poi.grants_vision


def test_old_event_cannot_survive_engine_reinitialization(sim):
    poi, _ = add_poi(sim)
    interact(sim)
    old_event = dict(queued_event(sim))
    old_session = old_event['poi_spawn_session']
    SimEngine.__init__(sim)
    sim._on_poi_combat_triggered(old_event)
    assert not sim.enemies and sim._poi_spawn_session != old_session
    assert poi._combat_spawn_status == 'cancelled'


@pytest.mark.parametrize('invalid', ['missing', 'foreign_poi', 'wrong_session', 'wrong_activation'])
def test_invalid_delivery_does_not_consume_actual_pending_event(sim, invalid):
    poi, _ = add_poi(sim)
    interact(sim)
    event = dict(queued_event(sim))
    if invalid == 'missing':
        event.pop('poi_spawn_request_id')
    elif invalid == 'foreign_poi':
        event['poi'] = PointOfInterest(poi.grid_x, poi.grid_y, poi.poi_def)
    elif invalid == 'wrong_session':
        event['poi_spawn_session'] += 1
    else:
        event['poi_spawn_activation'] += 1
    rng = get_rng('poi_combat_spawn')
    state = rng.getstate()
    sim._on_poi_combat_triggered(event)
    assert not sim.enemies and rng.getstate() == state
    sim.event_bus.flush()
    assert len(sim.enemies) == 2


def test_depleted_live_well_retains_once_only_monster_outcome(sim):
    poi, _ = add_poi(sim, 'poi_mysterious_well')
    sim.poi_interaction_system._rng.seed(0)  # actual one-time monster branch
    block_world(sim)
    interact(sim)
    event = dict(queued_event(sim))
    assert event['interaction_type'] == 'well'
    expected = event['spawn_count']
    outcome_state = sim.poi_interaction_system._rng.getstate()
    sim.event_bus.flush()
    assert poi.is_depleted and poi._combat_spawn_status == 'pending' and not sim.enemies
    sim.world.tiles[19][20] = TileType.GRASS
    retry(sim, 500)
    assert len(sim.enemies) == expected
    interact(sim)
    sim.event_bus.flush()
    assert len(sim.enemies) == expected
    assert sim.poi_interaction_system._rng.getstate() == outcome_state


def test_outpost_waits_for_pending_then_preserves_existing_clear_rule(sim):
    poi, _ = add_poi(sim, 'poi_ruined_outpost')
    block_world(sim)
    interact(sim)
    sim.event_bus.flush()
    sim.poi_interaction_system.tick_cooldowns(sim.pois, 60)
    interact(sim)
    assert not poi.grants_vision
    sim.world.tiles[19][20] = TileType.GRASS
    retry(sim, 500)
    sim.poi_interaction_system.tick_cooldowns(sim.pois, 60)
    interact(sim)
    assert not poi.grants_vision
    for enemy in sim.enemies:
        enemy.hp = 0
    sim.poi_interaction_system.tick_cooldowns(sim.pois, 60)
    interact(sim)
    assert poi.grants_vision and poi.interaction_count == 2


def test_pending_rotation_bounds_attempts_and_does_not_starve_second_request(sim):
    first, _ = add_poi(sim, gx=6, gy=6)
    second, _ = add_poi(sim, gx=38, gy=38)
    block_world(sim)
    interact(sim)
    sim.event_bus.flush()
    assert len(sim._poi_spawn_pending) == 2
    sim.world.tiles[37][38] = TileType.GRASS
    retry(sim, 500)
    assert not sim.enemies  # only first encounter attempted
    retry(sim, 517)
    assert len(sim.enemies) == 2 and second._combat_spawn_status == 'committed'
    assert first._combat_spawn_status == 'pending'
    rng = get_rng('poi_combat_spawn')
    preview = Random(0)
    preview.setstate(rng.getstate())
    for _ in range(4):
        preview.random()
    sim.world.tiles[5][6] = TileType.GRASS
    retry(sim, 1000)
    # Tagged RNGs are fresh per get_rng call in the existing implementation.
    assert len(sim.enemies) == 4 and sim._test_spawn_rngs[-1].getstate() == preview.getstate()


def test_current_footprints_rechecked_on_retry(sim):
    add_poi(sim)
    block_world(sim)
    interact(sim)
    sim.event_bus.flush()
    sim.world.tiles[19][20] = TileType.GRASS
    obstruction = PointOfInterest(20, 19, POI_DEFINITIONS['poi_mysterious_well'])
    sim.buildings.append(obstruction)
    retry(sim, 500)
    assert not sim.enemies
    sim.buildings.remove(obstruction)
    retry(sim, 1000)
    assert len(sim.enemies) == 2
    for enemy in sim.enemies:
        assert_legal(sim, enemy)


def test_registered_legal_candidates_preserve_legacy_order_coordinates_and_rng(sim):
    poi, _ = add_poi(sim)
    poi.interaction_count = 1
    types = ['skeleton', 'goblin', 'bandit']
    origin = (5.5 * TILE_SIZE, 5.5 * TILE_SIZE)
    rng = get_rng('poi_combat_spawn')
    preview = Random(0)
    preview.setstate(rng.getstate())
    expected = [(origin[0] + (preview.random() - .5) * TILE_SIZE,
                 origin[1] + (preview.random() - .5) * TILE_SIZE) for _ in types]
    metadata = sim._begin_poi_combat_spawn(poi, len(types), types, origin)
    sim._on_poi_combat_triggered({'poi': poi, **metadata})
    assert [e.enemy_type for e in sim.enemies] == types
    assert [(e.x, e.y) for e in sim.enemies] == expected
    assert sim._test_spawn_rngs[-1].getstate() == preview.getstate()


def test_added_event_and_poi_metadata_are_primitive_and_registry_is_engine_owned(sim):
    poi, _ = add_poi(sim)
    interact(sim)
    event = queued_event(sim)
    metadata = {k: v for k, v in event.items() if k.startswith('poi_spawn_')}
    assert metadata and all(type(v) is int for v in metadata.values())
    marker = {k: v for k, v in vars(poi).items() if k.startswith('_combat_spawn_')}
    assert all(type(v) in (int, str) for v in marker.values())
    json.dumps([metadata, marker])
    request = sim._poi_spawn_requests[event['poi_spawn_request_id']]
    assert request['poi'] is poi and request['world'] is sim.world


def test_real_engine_update_retries_only_after_sim_interval(sim):
    add_poi(sim)
    block_world(sim)
    interact(sim)
    sim.event_bus.flush()
    sim.world.tiles[19][20] = TileType.GRASS
    def context():
        return sim.get_game_state(
            screen_w=800, screen_h=600, display_mode='windowed', window_size=(800, 600),
            placing_building_type=None, debug_ui=False, micro_view_mode=None,
            micro_view_building=None, micro_view_quest_hero=None, micro_view_quest_data=None,
            right_panel_rect=None, llm_available=False, ui_cursor_pos=(0, 0))
    sim.update(.499, context())
    assert not sim.enemies
    sim.update(.001, context())
    assert len(sim.enemies) == 2
