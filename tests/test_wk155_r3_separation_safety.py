"""WK155 R3 separation safety exceptions + exact legacy no-enemy branch.

The W2 exact-coincidence escape and bounded trapped recovery stay separate at
their accepted bounds: a zero own-motion ordinary cap never disables them, a
coincident neighbour never uncaps unrelated ordinary force, and resolution is
measured on actual committed swept segments, never on a single accepted
endpoint. The no-enemy branch keeps the byte-exact legacy behavior.
"""
from types import SimpleNamespace

import math
import pytest

from game.sim.separation import (
    _phase_half,
    apply_entity_separation,
    phase2_diagnostics,
)

DT = 0.05


def _world():
    return SimpleNamespace(width=400, height=400, is_walkable=lambda x, y: True)


def _actor(x, y, key, id_field="hero_id", **kwargs):
    data = {
        "x": float(x), "y": float(y), id_field: key, "is_alive": True, "layer": 0,
        "is_inside_building": False, "is_inside_castle": False, "is_captured": False,
        "state": SimpleNamespace(name="MOVING"), "target_position": None, "path": [],
    }
    data.update(kwargs)
    return SimpleNamespace(**data)


def _sim(heroes=(), enemies=(), world=None):
    return SimpleNamespace(
        heroes=list(heroes), enemies=list(enemies), peasants=[], guards=[],
        quest_givers=[], tax_collector=None, buildings=[],
        world=world or _world(), _sim_now_ms=0)


def _step(sim, dt=DT):
    sim._sim_now_ms += int(dt * 1000)
    apply_entity_separation(sim, dt)


def _key_with_half(prefix, want, id_field="hero_id"):
    index = 0
    while True:
        key = f"{prefix}{index}"
        if _phase_half(SimpleNamespace(**{id_field: key}), 0) == want:
            return key
        index += 1


def _far_enemy():
    return _actor(5000.0, 5000.0, "far-enemy", id_field="entity_id",
                  enemy_type="goblin", attack_windup_seq=0)


def test_coincidence_escape_works_with_zero_own_budget_and_makes_real_progress():
    a = _actor(100.0, 100.0, _key_with_half("a", 0))
    b = _actor(100.0, 100.0, _key_with_half("b", 1))
    sim = _sim([a, b], enemies=[_far_enemy()])
    segments = []
    for _ in range(4):
        before = (a.x, a.y, b.x, b.y)
        _step(sim)
        segments.append((math.hypot(a.x - before[0], a.y - before[1]),
                         math.hypot(b.x - before[2], b.y - before[3])))
    # Actual committed swept segments: each bounded by the absolute 120*dt cap.
    assert all(sa <= 6.0 + 1e-9 and sb <= 6.0 + 1e-9 for sa, sb in segments)
    # Real progress, not a single ineffective nudge: the pair is separated and
    # stays separated (first scheduled escape commits a full 6px legally).
    distance = math.hypot(a.x - b.x, a.y - b.y)
    assert distance >= 6.0 - 1e-9
    assert (a.x, a.y) != (b.x, b.y)
    assert phase2_diagnostics(sim)["coincidence_pushes"] >= 1


def test_coincidence_escape_applies_even_during_authoritative_windup():
    # The safety exception is separate from the attack-skip: an exactly
    # coincident pair still escapes while a windup is pending.
    a = _actor(100.0, 100.0, _key_with_half("a", 0))
    winding = _actor(100.0, 100.0, _key_with_half("w", 1, "entity_id"),
                     id_field="entity_id", enemy_type="goblin",
                     attack_windup_seq=4)
    sim = _sim([a], enemies=[winding])
    _step(sim)  # tick 0: a scheduled; coincidence escape despite the windup
    assert math.hypot(a.x - 100.0, a.y - 100.0) == pytest.approx(6.0)
    assert phase2_diagnostics(sim)["coincidence_pushes"] == 1


def test_coincident_neighbour_cannot_push_a_commit_past_the_absolute_cap():
    # R3fix: the ordinary component toward the 8px neighbour now applies (it
    # is capped at 6px on its own), the coincidence escape stays separate,
    # and the COMBINED committed vector still respects the absolute W2 bound:
    # a coincident neighbour can never push a commit past 120*dt.
    a = _actor(100.0, 100.0, _key_with_half("a", 0))
    coincident = _actor(100.0, 100.0, _key_with_half("c", 1))
    near = _actor(108.0, 100.0, _key_with_half("n", 1))
    sim = _sim([a, coincident, near], enemies=[_far_enemy()])
    _step(sim)  # tick 0: a scheduled
    moved = math.hypot(a.x - 100.0, a.y - 100.0)
    assert moved == pytest.approx(6.0)
    diag = phase2_diagnostics(sim)
    assert diag["coincidence_pushes"] >= 1
    assert diag["ordinary_capped"] >= 1    # ordinary component capped first
    assert diag["absolute_capped"] >= 1    # combined vector capped to 6px
    # Diagnostic overlay: this push would have been ordinary-suppressed by the
    # pre-amendment zero-own budget.
    assert diag["ordinary_zero_budget"] >= 1


def test_no_enemy_branch_is_the_exact_legacy_path():
    a = _actor(100.0, 100.0, "a")
    b = _actor(108.0, 100.0, "b")
    sim = _sim([a, b])  # no enemies at all
    _step(sim)
    # Byte-exact legacy force math and cadence (same pin as test_wk154_engine).
    assert (a.x, a.y, b.x, b.y) == (94.0, 100.0, 114.0, 100.0)
    before = (a.x, a.y, b.x, b.y)
    _step(sim)  # legacy every-other-call cadence skip
    assert (a.x, a.y, b.x, b.y) == before
    # Phase 2 never ran: no registry attribute, no diagnostics.
    assert not hasattr(sim, "_separation_phase2")
    assert phase2_diagnostics(sim) == {}


def test_first_enemy_present_call_applies_capped_force_immediately():
    # Branch transition semantics for the canonical first-enemy tick (R3fix):
    # fresh phase records mean unknown DIAGNOSTIC budgets, but the committed
    # ordinary force no longer waits for an own-motion warm-up — the first
    # enemy-present call pushes a still-overlapping scheduled actor under the
    # absolute cap. (The WK67 canonical digest scenario holds no enemies, so
    # this branch never runs there.)
    a = _actor(100.0, 100.0, _key_with_half("a", 0))
    b = _actor(102.0, 100.0, _key_with_half("b", 1))
    sim = _sim([a, b])
    _step(sim)   # legacy push: capped 6px each way -> 94 / 108 (d = 14 < 16)
    assert (a.x, a.y, b.x, b.y) == (94.0, 100.0, 108.0, 100.0)
    _step(sim)   # legacy cadence skip
    sim.enemies.append(_far_enemy())
    _step(sim)   # first phase-2 call, tick 2: half-0 actor (a) scheduled;
    # d=14 -> requested 8.59375px -> committed exactly the 6px absolute cap.
    assert (a.x, a.y, b.x, b.y) == (88.0, 100.0, 108.0, 100.0)
    diag = phase2_diagnostics(sim)
    assert diag["applied_nonzero"] == 1
    assert diag["intervals_unknown"] >= 2      # fresh records, unknown intervals
    assert diag["ordinary_zero_budget"] == 1   # pre-amendment would have blocked
    # When the enemies clear, the exact legacy branch resumes on the shared
    # cadence counter: tick 3 is odd parity (skip), tick 4 is even; the pair
    # is 20px apart by then, so the legacy pass applies no further force.
    sim.enemies.clear()
    _step(sim)   # tick 3: legacy cadence skip
    _step(sim)   # tick 4: legacy pass, no overlapping pair remains
    assert (a.x, a.y, b.x, b.y) == (88.0, 100.0, 108.0, 100.0)


def test_dead_and_pruned_actors_drop_their_phase_records():
    a = _actor(100.0, 100.0, _key_with_half("a", 0))
    b = _actor(140.0, 100.0, _key_with_half("b", 1))
    sim = _sim([a, b], enemies=[_far_enemy()])
    _step(sim)
    assert len(sim._separation_phase2.records) == 3
    b.is_alive = False
    _step(sim)
    assert len(sim._separation_phase2.records) == 2
    # A revived/replaced actor re-anchors with an unknown (zero) budget.
    b.is_alive = True
    b.x += 5.0
    _step(sim)
    record = sim._separation_phase2.records[id(b)]
    assert record.pending_own_px == 0.0
