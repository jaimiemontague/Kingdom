"""WK154 engine legal placement/recovery and primitive interpolation contracts."""
from types import SimpleNamespace

import pygame
import pytest

from config import TILE_SIZE, BUILDING_COSTS
from game.engine import GameEngine
from game.engine_facades.actions import place_building, try_hire_hero
from game.entities.hero import Hero
from game.sim.placement import is_legal_point
from game.sim.relocation import (
    plan_placement_relocations, prepare_building_exits, relocate_entity, retry_destroyed_exits,
)
from game.sim.render_dto import unit_dto_from
from game.sim.separation import apply_entity_separation, _recover_trapped
from game.systems.pathfinding import blocked_tiles_for, invalidate_blocked_cache


def _world(walkable=True):
    return SimpleNamespace(width=100, height=100, is_walkable=lambda x, y: walkable)


def _building(gx, gy, width=1, height=1):
    return SimpleNamespace(grid_x=gx, grid_y=gy, size=(width, height), is_constructed=True)


def _unit(x, y, key="unit", **kwargs):
    data = dict(x=x, y=y, hero_id=key, is_alive=True, layer=0,
                is_inside_building=False, is_inside_castle=False, is_captured=False,
                state=SimpleNamespace(name="MOVING"), target_position=(700, 700), path=[])
    data.update(kwargs)
    return SimpleNamespace(**data)


def _sim(units, buildings=(), world=None):
    return SimpleNamespace(heroes=units, enemies=[], guards=[], peasants=[], quest_givers=[],
                           tax_collector=None, buildings=list(buildings),
                           world=world or _world(), _sim_now_ms=0)


@pytest.fixture(autouse=True)
def _cache_hygiene():
    invalidate_blocked_cache()
    yield
    invalidate_blocked_cache()
    from tests.test_wk67_ai_boundary import _clear_global_render_caches
    _clear_global_render_caches()
    pygame.quit()


def test_ordinary_legal_separation_keeps_exact_legacy_positions():
    a, b = _unit(100., 100., "a"), _unit(108., 100., "b")
    sim = _sim([a, b])
    apply_entity_separation(sim, .05)
    assert (a.x, a.y, b.x, b.y) == (94., 100., 114., 100.)
    assert not hasattr(a, "_relocation_seq")
    before = (a.x, a.y, b.x, b.y)
    apply_entity_separation(sim, .05)  # Existing every-other-call cadence.
    assert (a.x, a.y, b.x, b.y) == before


def test_blocked_diagonal_push_slides_along_legal_axis():
    a, b = _unit(31., 31., "a"), _unit(27., 27., "b")
    sim = _sim([a, b], [_building(1, 1)])
    apply_entity_separation(sim, .05)
    assert a.x > 31 and a.y == 31
    assert is_legal_point(sim.world, blocked_tiles_for(sim.buildings), (a.x, a.y))
    assert not hasattr(a, "_relocation_seq")


def test_push_drops_when_both_axis_slides_are_blocked():
    a, b = _unit(31., 31., "a"), _unit(27., 27., "b")
    sim = _sim([a, b], [_building(1, 1), _building(0, 1), _building(1, 0)])
    apply_entity_separation(sim, .05)
    assert (a.x, a.y) == (31., 31.)


def test_coincident_pair_separates_symmetrically_and_deterministically():
    def run():
        a, b = _unit(100., 100., "a"), _unit(100., 100., "b")
        apply_entity_separation(_sim([a, b]), .05)
        return a.x, a.y, b.x, b.y
    ax, ay, bx, by = run()
    assert (ax, ay) != (bx, by)
    assert ax + bx == pytest.approx(200)
    assert ay + by == pytest.approx(200)
    assert run() == (ax, ay, bx, by)


@pytest.mark.parametrize("exception", ["captured", "building", "castle", "layer"])
def test_interior_captured_and_other_layer_do_not_push_surface_unit(exception):
    a, b = _unit(100., 100., "a"), _unit(100., 100., "b")
    if exception == "captured":
        b.is_captured = True
    elif exception == "building":
        b.is_inside_building = True
    elif exception == "castle":
        b.is_inside_castle = True
    else:
        b.layer = -1
    apply_entity_separation(_sim([a, b]), .05)
    assert (a.x, a.y, b.x, b.y) == (100., 100., 100., 100.)


def test_lone_trapped_mover_recovers_after_grace_preserving_windup_and_task():
    actor = _unit(6.5*TILE_SIZE, 6.5*TILE_SIZE, attack_windup_seq=7,
                  attack_windup_resolve_ms=9000, attack_cooldown=1.2,
                  _path_goal=(6, 6), _path_last_replan_ms=1234, path=[(200, 200)])
    task = actor.target_position
    sim = _sim([actor], [_building(5, 5, 3, 3)])
    _recover_trapped(sim)
    sim._sim_now_ms = 5000
    _recover_trapped(sim)
    assert (actor.x, actor.y) == (208., 208.)
    sim._sim_now_ms = 5501
    _recover_trapped(sim)
    assert is_legal_point(sim.world, blocked_tiles_for(sim.buildings), (actor.x, actor.y))
    assert actor._relocation_seq == 1
    assert actor.path == [] and actor._path_goal is None
    assert actor.target_position is task
    assert (actor.attack_windup_seq, actor.attack_windup_resolve_ms, actor.attack_cooldown) == (7, 9000, 1.2)


def test_waiting_without_movement_intent_is_not_failed_motion():
    actor = _unit(208., 208., state=SimpleNamespace(name="WAITING"), target_position=None)
    sim = _sim([], [_building(5, 5, 3, 3)])
    sim.tax_collector = actor
    for now in (0, 5501, 11002):
        sim._sim_now_ms = now
        _recover_trapped(sim)
    assert (actor.x, actor.y) == (208., 208.)
    assert not hasattr(actor, "_relocation_seq")
    assert sim._placement_recovery_records == {}


def test_real_progress_restarts_recovery_grace_and_attempts_are_bounded():
    actors = [_unit(208., 208., str(i)) for i in range(12)]
    sim = _sim(actors, [_building(5, 5, 3, 3)])
    _recover_trapped(sim)
    actors[0].x += 2
    sim._sim_now_ms = 5501
    _recover_trapped(sim)
    assert sum(hasattr(actor, "_relocation_seq") for actor in actors) == 8
    assert not hasattr(actors[0], "_relocation_seq")
    sim._sim_now_ms = 6001
    _recover_trapped(sim)
    assert sum(hasattr(actor, "_relocation_seq") for actor in actors) == 11


def test_placement_preflight_reserves_distinct_destinations_without_mutation():
    actors = [_unit(208., 208., str(i)) for i in range(3)]
    sim = _sim(actors)
    planned = plan_placement_relocations(sim, (5, 5, 3, 3))
    assert len(planned) == 3
    assert len({point for _entity, point in planned}) == 3
    assert all((a.x, a.y) == (208., 208.) and not hasattr(a, "_relocation_seq") for a in actors)


def test_impossible_preflight_has_no_partial_moves():
    actor = _unit(208., 208.)
    assert plan_placement_relocations(_sim([actor], world=_world(False)), (5, 5, 3, 3)) is None
    assert (actor.x, actor.y) == (208., 208.)
    assert not hasattr(actor, "_relocation_seq")


def test_failed_placement_preflight_neither_charges_nor_constructs():
    actor = _unit(208., 208.)
    sim = _sim([actor], world=_world(False))
    messages = []
    engine = SimpleNamespace(
        sim=sim, world=sim.world, buildings=sim.buildings, audio_system=None,
        building_menu=SimpleNamespace(selected_building="house"),
        hud=SimpleNamespace(add_message=lambda *args: messages.append(args)),
        economy=SimpleNamespace(buy_building=lambda _: pytest.fail("charged before legal preflight")),
        building_factory=SimpleNamespace(create=lambda *args: pytest.fail("created before legal preflight")),
    )
    place_building(engine, 6, 6)
    assert (actor.x, actor.y) == (208., 208.) and sim.buildings == []
    assert messages


def test_failed_hire_preflight_does_not_consume_constructor_or_payment(monkeypatch):
    from game.engine_facades import actions
    guild = _building(5, 5, 3, 4)
    guild.building_type = "temple"
    guild.center_x, guild.center_y = 208., 224.
    guild.can_hire = lambda: True
    guild.hire_hero = lambda: pytest.fail("guild charged on failed preflight")
    engine = SimpleNamespace(
        world=_world(False), buildings=[guild], selected_building=guild,
        audio_system=None, hud=SimpleNamespace(add_message=lambda *args: None),
        economy=SimpleNamespace(can_afford_hero=lambda: True,
                                hire_hero=lambda: pytest.fail("economy charged on failed preflight")),
    )
    monkeypatch.setattr(actions, "Hero", lambda *args, **kwargs: pytest.fail("constructor consumed before safe preflight"))
    try_hire_hero(engine)


def test_relocation_revision_changes_only_on_committed_position_change():
    actor = _unit(100., 100.)
    assert not relocate_entity(actor, (100., 100.))
    assert not hasattr(actor, "_relocation_seq")
    assert relocate_entity(actor, (132., 100.))
    assert actor._relocation_seq == 1
    assert not relocate_entity(actor, (132., 100.))
    assert actor._relocation_seq == 1


def test_paused_placement_updates_dto_without_advancing_tick_or_blend():
    engine = GameEngine(headless=True)
    engine.audio_system = None
    engine.tick_simulation(.08)
    engine.paused = True
    hero = Hero(20.5*TILE_SIZE, 20.5*TILE_SIZE, hero_id="placement")
    hero.path = [(hero.x, hero.y)]
    engine.heroes.append(hero)
    for y in range(3, 40):
        for x in range(3, 40):
            engine.world.set_tile(x, y, 0)
    engine.building_menu.selected_building = "temple"
    engine.economy.player_gold = 10000
    old = engine.build_presentation_frame()
    engine.place_building(20, 20)
    new = engine.build_presentation_frame()
    dto = next(u for u in engine.build_snapshot().hero_dtos if u.entity_id == "placement")
    assert (new.sim_tick_id, new.sim_blend_fraction, new.render_time_ms) == (
        old.sim_tick_id, old.sim_blend_fraction, old.render_time_ms)
    assert (dto.x, dto.y) == (hero.x, hero.y)
    assert dto.relocation_seq == 1 and hero.path == []
    assert is_legal_point(engine.world, blocked_tiles_for(engine.buildings), (hero.x, hero.y))
    assert engine.economy.player_gold == 10000 - BUILDING_COSTS["temple"]


def test_inside_building_id_is_primitive_stable_and_default_safe():
    hero = Hero(100., 100., hero_id="occupant")
    hero.inside_building = SimpleNamespace(entity_id="building_7", center_x=100., center_y=100.)
    assert unit_dto_from(hero, "hero").inside_building_id == "building_7"
    hero.inside_building = None
    assert unit_dto_from(hero, "hero").inside_building_id is None


def test_destroyed_exit_retries_only_after_footprint_removal():
    building = _building(5, 5, 3, 4)
    buildings = [building]
    calls = []
    hero = SimpleNamespace(_pending_building_exit=None)
    def bind(world, current_buildings):
        assert current_buildings is buildings
    def pop(force_retry=False):
        calls.append((force_retry, building in buildings))
        hero._pending_building_exit = building if building in buildings else None
    hero.bind_navigation_context = bind
    hero.pop_out_of_building = pop
    hero.detach_destroyed_exit = lambda b: pytest.fail("legal post-removal exit must not detach")
    pending = prepare_building_exits([hero], _world(), buildings)
    buildings.remove(building)
    retry_destroyed_exits(pending, building, _world(), buildings)
    assert calls == [(False, True), (True, False)]
    assert hero._pending_building_exit is None


@pytest.mark.parametrize("presentation_cleanup", [False, True])
def test_real_destruction_releases_occupant_when_removed_footprint_is_only_legal_ground(
        monkeypatch, presentation_cleanup):
    engine = GameEngine(headless=True)
    engine.audio_system = None
    building = engine.building_factory.create("temple", 20, 20)
    building.set_event_bus(engine.event_bus)
    engine.buildings.append(building)
    hero = Hero(building.center_x, building.center_y, hero_id="trapped_occupant")
    hero.is_inside_building = True
    hero.inside_building = building
    building.occupants.append(hero)
    engine.heroes.append(hero)
    width, height = building.size
    monkeypatch.setattr(engine.world, "is_walkable",
                        lambda x, y: 20 <= x < 20 + width and 20 <= y < 20 + height)
    exits = []
    engine.event_bus.subscribe("hero_exited_building", exits.append)
    building.hp = 0
    if presentation_cleanup:
        engine._cleanup_destroyed_buildings(emit_messages=False)
    else:
        engine.sim._cleanup_destroyed_buildings()
    engine._flush_event_bus()
    assert building not in engine.buildings and hero not in building.occupants
    assert not hero.is_inside_building and hero.inside_building is None
    assert hero._pending_building_exit is None
    assert is_legal_point(engine.world, blocked_tiles_for(engine.buildings), (hero.x, hero.y))
    assert len(exits) == 1
