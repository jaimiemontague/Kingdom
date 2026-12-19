"""WK173 S3 — no duplicate hero names in a session.

Live pilot session (2026-12-10): three heroes named "Nova" hired in one batch,
plus a second Cedric and two Brocks. Contract under test:

  * HARD CONSTRAINT: the seeded RNG stream is unchanged — exactly ONE
    ``get_rng().choice(HERO_NAMES)`` per unnamed hero, in the same place in the
    call order; collisions resolve deterministically with NO extra draws
    (``game.entities.hero.unique_hero_name``: linear probe from the drawn index,
    then "<name> II", "<name> III", ... once the pool is exhausted);
  * explicit ``name=`` always wins (tests / tools / scenarios untouched);
  * the session registry (``SimEngine.hero_names_used``) remembers dead heroes
    even after their TTL cull, and Restart starts a fresh registry;
  * the real hire path (``actions.try_hire_hero``) hands out 60 unique names.
"""

from __future__ import annotations

import os

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest  # noqa: E402

import game.entities.hero as hero_mod  # noqa: E402
from game.entities.hero import HERO_NAMES, Hero, unique_hero_name  # noqa: E402
from game.sim.determinism import get_rng, set_sim_seed  # noqa: E402


# ---------------------------------------------------------------------------
# Pure resolver
# ---------------------------------------------------------------------------

def test_free_drawn_name_is_kept():
    for name in HERO_NAMES:
        assert unique_hero_name(name, set()) == name
        assert unique_hero_name(name, {n for n in HERO_NAMES if n != name}) == name


def test_collision_linear_probes_from_the_drawn_index_and_wraps():
    assert unique_hero_name("Brock", {"Brock"}) == "Aria"            # next in list
    assert unique_hero_name("Brock", {"Brock", "Aria"}) == "Theron"  # skips used
    assert unique_hero_name("Nova", {"Nova"}) == "Brock"             # wraps to the front


def test_exhausted_pool_takes_roman_suffixes_starting_at_the_drawn_name():
    taken = set(HERO_NAMES)
    assert unique_hero_name("Nova", taken) == "Nova II"
    assert unique_hero_name("Cedric", taken) == "Cedric II"
    taken |= {"Nova II"}
    assert unique_hero_name("Nova", taken) == "Brock II"
    taken |= {f"{n} II" for n in HERO_NAMES}
    assert unique_hero_name("Kira", taken) == "Kira III"
    taken |= {f"{n} III" for n in HERO_NAMES}
    assert unique_hero_name("Kira", taken) == "Kira IV"


def test_resolver_is_draw_free():
    set_sim_seed(4242)
    before = get_rng().getstate()
    unique_hero_name("Nova", set(HERO_NAMES) | {f"{n} II" for n in HERO_NAMES})
    assert get_rng().getstate() == before


# ---------------------------------------------------------------------------
# Hero construction: RNG stream + explicit names
# ---------------------------------------------------------------------------

class _CountingRng:
    """Proxy for the global RNG that counts every draw method call."""

    def __init__(self, inner):
        self._inner = inner
        self.calls: list[str] = []

    def __getattr__(self, attr):
        target = getattr(self._inner, attr)
        if callable(target) and attr in ("choice", "random", "randint", "uniform", "randrange",
                                         "sample", "shuffle", "choices", "gauss"):
            def wrapped(*args, **kwargs):
                self.calls.append(attr)
                return target(*args, **kwargs)
            return wrapped
        return target


def test_draw_count_per_unnamed_hero_unchanged_by_collisions(monkeypatch):
    real_get_rng = hero_mod.get_rng

    def counted(taken):
        set_sim_seed(77)
        proxy = _CountingRng(real_get_rng())
        monkeypatch.setattr(hero_mod, "get_rng", lambda tag=None: proxy if tag is None else real_get_rng(tag))
        Hero(0.0, 0.0, hero_class="warrior", taken_names=taken)
        monkeypatch.setattr(hero_mod, "get_rng", real_get_rng)
        return proxy.calls

    baseline = counted(None)
    assert baseline[0] == "choice"  # the single name draw comes first, as before
    # Worst cases: every base name taken, and every base + "II" name taken.
    assert counted(set(HERO_NAMES)) == baseline
    assert counted(set(HERO_NAMES) | {f"{n} II" for n in HERO_NAMES}) == baseline


@pytest.mark.parametrize("seed", [1, 3, 11, 173])
def test_seeded_stream_and_personality_identical_with_or_without_collision(seed):
    set_sim_seed(seed)
    plain = Hero(0.0, 0.0, hero_class="warrior")
    plain_state = get_rng().getstate()

    set_sim_seed(seed)
    resolved = Hero(0.0, 0.0, hero_class="warrior", taken_names={plain.name})
    assert get_rng().getstate() == plain_state          # same number of draws
    assert resolved.personality == plain.personality    # next draw unaffected
    assert resolved.name != plain.name
    assert resolved.name == unique_hero_name(plain.name, {plain.name})


def test_explicit_name_wins_even_if_taken():
    set_sim_seed(5)
    h = Hero(0.0, 0.0, hero_class="ranger", name="Nova")
    plain_state = get_rng().getstate()
    set_sim_seed(5)
    h_taken = Hero(0.0, 0.0, hero_class="ranger", name="Nova", taken_names=set(HERO_NAMES))
    assert h.name == h_taken.name == "Nova"
    assert h.personality == h_taken.personality
    assert get_rng().getstate() == plain_state  # taken_names is ignored for explicit names


def test_sixty_sequential_unnamed_constructions_are_unique():
    set_sim_seed(9)
    taken: set[str] = set()
    names = []
    for _ in range(60):
        h = Hero(0.0, 0.0, hero_class="warrior", taken_names=taken)
        names.append(h.name)
        taken.add(h.name)
    assert len(set(names)) == 60
    # The first 16 hires exhaust the base pool before any suffix appears.
    assert set(names[:16]) == set(HERO_NAMES)
    assert all(" " in n for n in names[16:])


def test_without_taken_names_behaviour_is_unchanged():
    # Call sites that thread nothing (tests, tools) keep the exact old result.
    set_sim_seed(21)
    a = [Hero(0.0, 0.0).name for _ in range(30)]
    # Replay the pre-wk173 draw order by hand: name, then personality.
    set_sim_seed(21)
    expected = []
    rng = get_rng()
    for _ in range(30):
        expected.append(rng.choice(HERO_NAMES))
        rng.choice(["brave and aggressive", "cautious and strategic",
                    "greedy but cowardly", "balanced and reliable"])
    assert a == expected
    assert len(set(a)) < len(a)  # duplicates DO happen without a registry (the bug)


# ---------------------------------------------------------------------------
# Real hire path (headless GameEngine)
# ---------------------------------------------------------------------------

def _hire_ready_engine():
    from game.engine import GameEngine

    engine = GameEngine(headless=True)
    for b in engine.buildings:
        if hasattr(b, "can_hire"):
            b.max_heroes = 1000
    engine.economy.player_gold = 1_000_000
    return engine


def test_sixty_hires_through_the_real_hire_path_have_unique_names():
    from game.engine_facades.actions import try_hire_hero

    engine = _hire_ready_engine()
    start = len(engine.heroes)
    for _ in range(60):
        try_hire_hero(engine)
    hired = engine.heroes[start:]
    assert len(hired) == 60
    names = [h.name for h in hired]
    assert len(set(names)) == 60, sorted(names)
    assert set(names) <= engine.sim.hero_names_used


def test_dead_and_culled_hero_name_is_not_reused_and_restart_resets():
    from game.engine_facades.actions import try_hire_hero

    engine = _hire_ready_engine()
    try_hire_hero(engine)
    first = engine.heroes[-1]
    fallen = first.name
    # Die and be TTL-culled from the roster: the registry still remembers it.
    first.hp = 0
    engine.sim.heroes = [h for h in engine.sim.heroes if h is not first]
    assert all(h.name != fallen for h in engine.heroes)
    for _ in range(15):  # the other 15 base names
        try_hire_hero(engine)
    later = [h.name for h in engine.heroes]
    assert fallen not in later  # pool exhausted before the dead hero's name is reused
    try_hire_hero(engine)
    assert engine.heroes[-1].name.endswith(" II")

    engine.restart_session()
    assert engine.sim.hero_names_used == set()


def test_failed_hire_does_not_register_a_name(monkeypatch):
    from game.engine_facades import actions

    engine = _hire_ready_engine()
    import game.systems.navigation as nav
    monkeypatch.setattr(nav, "repair_spawn_position", lambda *a, **k: False)
    before = set(engine.sim.hero_names_used)
    count = len(engine.heroes)
    rng_before = get_rng().getstate()
    actions.try_hire_hero(engine)
    assert get_rng().getstate() != rng_before  # the Hero WAS constructed (name drawn) ...
    assert len(engine.heroes) == count         # ... but the hire was refused
    assert engine.sim.hero_names_used == before
