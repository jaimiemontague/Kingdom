"""W1 attack draws follow the live session seed without consuming its RNG."""

import random

import pytest

from game.entities.hero import Hero
from game.sim import determinism


@pytest.fixture(autouse=True)
def isolate_seed(monkeypatch):
    monkeypatch.setattr(determinism, '_BASE_SEED', 1)
    monkeypatch.setattr(determinism, '_GLOBAL_RNG', random.Random(1))


def hero():
    return Hero(0, 0, hero_id='wk148_friendly', name='Seed test')


def attacks(actor, count=40):
    return [(actor.compute_attack_damage(), actor._last_attack_crit) for _ in range(count)]


def test_reseed_and_fresh_session_replay_with_new_world_variation():
    determinism.set_sim_seed(11)
    original = attacks(hero())
    determinism.set_sim_seed(23)
    assert attacks(hero()) != original
    determinism.set_sim_seed(11)
    assert attacks(hero()) == original


def test_attack_reads_committed_seed_after_hero_construction():
    determinism.set_sim_seed(23)
    existing = hero()
    determinism.set_sim_seed(11)
    assert existing.compute_attack_damage() == 9
    assert attacks(existing) == attacks_after_first(hero())


def attacks_after_first(actor):
    actor.compute_attack_damage()
    return attacks(actor)


def test_getter_observes_existing_32_bit_seed_normalization():
    determinism.set_sim_seed((1 << 32) + 11)
    assert determinism.get_sim_seed() == 11
    assert hero().compute_attack_damage() == 9


def test_attack_neither_consumes_nor_depends_on_global_rng_progress():
    determinism.set_sim_seed(11)
    first = hero()
    second = hero()  # Hero construction has existing personality RNG draws.
    before_global, before_sim = random.getstate(), determinism.get_rng().getstate()
    expected = attacks(first)
    assert random.getstate() == before_global
    assert determinism.get_rng().getstate() == before_sim
    for _ in range(100):
        determinism.get_rng().random()
    after_external_draws = determinism.get_rng().getstate()
    assert attacks(second) == expected
    assert determinism.get_rng().getstate() == after_external_draws
