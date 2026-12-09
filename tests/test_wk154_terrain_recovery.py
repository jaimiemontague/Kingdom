"""WK154 sustained failed-motion recovery on terrain and world bounds."""
from types import SimpleNamespace

import pytest

from game.sim import separation as candidate
from game.sim.placement import is_legal_point
from game.systems.pathfinding import invalidate_blocked_cache


def unit(key="a", **overrides):
    fields = dict(x=208., y=208., hero_id=key, is_alive=True, layer=0,
                  is_inside_building=False, is_inside_castle=False, is_captured=False,
                  state=SimpleNamespace(name="MOVING"), target_position=None, path=[],
                  _path_failed=True, _path_goal=(6, 6), attack_windup_seq=7,
                  attack_windup_resolve_ms=9000, attack_cooldown=1.2)
    fields.update(overrides)
    return SimpleNamespace(**fields)


def sim_for(actors, walkable=lambda x, y: (x, y) != (6, 6)):
    world = SimpleNamespace(width=100, height=100, is_walkable=walkable)
    return SimpleNamespace(heroes=actors, enemies=[], guards=[], peasants=[],
                           quest_givers=[], tax_collector=None, buildings=[],
                           world=world, _sim_now_ms=0)


def recover_at(sim, now):
    sim._sim_now_ms = now
    candidate._recover_trapped(sim)


@pytest.fixture(autouse=True)
def cache_hygiene():
    invalidate_blocked_cache()
    yield
    invalidate_blocked_cache()


@pytest.mark.parametrize("origin", [(208., 208.), (-16., 208.), (3216., 208.)])
def test_terrain_and_bounds_recover_only_after_existing_grace(origin):
    actor = unit(x=origin[0], y=origin[1])
    sim = sim_for([actor])
    for now in (0, 5000):
        recover_at(sim, now)
        assert (actor.x, actor.y) == origin
        assert not hasattr(actor, "_relocation_seq")
    recover_at(sim, 5501)
    assert is_legal_point(sim.world, set(), (actor.x, actor.y))
    assert actor._relocation_seq == 1 and actor._path_goal is None
    assert (actor.attack_windup_seq, actor.attack_windup_resolve_ms, actor.attack_cooldown) == (7, 9000, 1.2)


@pytest.mark.parametrize("override", [
    {"is_inside_building": True}, {"is_inside_castle": True},
    {"is_captured": True}, {"layer": -1}, {"is_alive": False},
    {"state": SimpleNamespace(name="WAITING")},
    {"state": SimpleNamespace(name="ATTACKING")},
])
def test_terrain_recovery_keeps_existing_exclusions(override):
    actor = unit(**override)
    sim = sim_for([actor])
    for now in (0, 5501, 11002):
        recover_at(sim, now)
    assert (actor.x, actor.y) == (208., 208.)
    assert not hasattr(actor, "_relocation_seq")
    assert sim._placement_recovery_records == {}


def test_legal_anchor_never_starts_recovery_timer():
    actor = unit(x=240.)
    sim = sim_for([actor])
    for now in (0, 5501, 11002):
        recover_at(sim, now)
    assert (actor.x, actor.y) == (240., 208.)
    assert not hasattr(actor, "_relocation_seq")
    assert sim._placement_recovery_records == {}


def test_actual_progress_restarts_terrain_recovery_grace():
    actor = unit()
    sim = sim_for([actor])
    recover_at(sim, 0)
    actor.x += 2
    recover_at(sim, 5501)
    recover_at(sim, 10501)
    assert (actor.x, actor.y) == (210., 208.)
    assert not hasattr(actor, "_relocation_seq")
    recover_at(sim, 11001)
    assert actor._relocation_seq == 1


def test_terrain_recovery_retains_eight_attempt_cap_and_cadence():
    actors = [unit(str(i)) for i in range(12)]
    sim = sim_for(actors)
    recover_at(sim, 0)
    recover_at(sim, 5501)
    assert sum(hasattr(actor, "_relocation_seq") for actor in actors) == 8
    recover_at(sim, 6000)
    assert sum(hasattr(actor, "_relocation_seq") for actor in actors) == 8
    recover_at(sim, 6001)
    assert all(actor._relocation_seq == 1 for actor in actors)


def test_impossible_search_rotates_fairly_without_mutation(monkeypatch):
    import game.sim.placement as placement
    actors = [unit(str(i), x=32.*i+16.) for i in range(12)]
    sim = sim_for(actors, walkable=lambda x, y: False)
    origins = []
    original = placement.nearest_legal_tile

    def observed(world, blocked, origin):
        origins.append(origin)
        return original(world, blocked, origin)

    monkeypatch.setattr(placement, "nearest_legal_tile", observed)
    recover_at(sim, 0)
    recover_at(sim, 5501)
    assert origins == [(i, 6) for i in range(8)]
    recover_at(sim, 6001)
    assert origins[8:12] == [(i, 6) for i in range(8, 12)]
    assert sim._placement_recovery_failures == 16
    assert all((actor.x, actor.y) == (32.*i+16., 208.) for i, actor in enumerate(actors))
    assert all(not hasattr(actor, "_relocation_seq") for actor in actors)


def test_legal_push_arithmetic_remains_identical():
    actor = unit(x=100., y=100.)
    world = sim_for([]).world
    assert candidate._legal_push(world, set(), actor, 1.25, -.75) == (1.25, -.75)
