"""A transactional preview copies state without using entropy or the source stream."""
import random

import pytest

from game.sim import determinism


@pytest.mark.parametrize('seed', [0, 3, 2**64 + 11])
@pytest.mark.parametrize('advance', [0, 17])
@pytest.mark.parametrize('cached_gaussian', [False, True])
def test_clone_preserves_complete_state_and_never_draws_or_seeds_from_entropy(
    monkeypatch, seed, advance, cached_gaussian
):
    source = random.Random(seed)
    for _ in range(advance):
        source.random()
    if cached_gaussian:
        source.gauss(0, 1)
    state = source.getstate()
    expected = random.Random(0)
    expected.setstate(state)  # Exact pre-R35 preview construction.
    global_state = random.getstate()
    sim_global_state = determinism.get_rng().getstate()
    seeds = []
    original_seed = random.Random.seed

    def checked_seed(self, value=None, version=2):
        seeds.append(value)
        assert value == 0  # No default seed(None) / OS entropy branch.
        return original_seed(self, value, version=version)

    def source_mutation_forbidden(*args, **kwargs):
        pytest.fail('Cloning/preview must not draw from or mutate its source')

    monkeypatch.setattr(random.Random, 'seed', checked_seed)
    monkeypatch.setattr(source, 'random', source_mutation_forbidden)
    monkeypatch.setattr(source, 'getrandbits', source_mutation_forbidden)
    monkeypatch.setattr(source, 'setstate', source_mutation_forbidden)
    preview = determinism.clone_rng(source)
    assert preview is not source and preview.getstate() == state
    assert seeds == [0]
    assert [preview.random() for _ in range(20)] == [expected.random() for _ in range(20)]
    assert preview.getrandbits(80) == expected.getrandbits(80)
    assert preview.gauss(1, 2) == expected.gauss(1, 2)
    assert preview.getstate() == expected.getstate()
    assert source.getstate() == state
    assert random.getstate() == global_state
    assert determinism.get_rng().getstate() == sim_global_state
