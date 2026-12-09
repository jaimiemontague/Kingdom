"""WK155 R3 enemy-present separation phase 2 — amended policy mechanics (R3fix).

Pins the accepted policy radii/pair thresholds/smoothstep/cadence/attack-skip
semantics together with the R3fix ordinary-cap amendment: the committed
ordinary aggregate is bounded by the ABSOLUTE W2 cap ``120*dt`` alone (the
own-travel budget no longer gates force — budget starvation failed the locked
after-measurements; see .cursor/plans/evidence/wk155_separation_r3fix/).
The qualified own-travel interval machinery (checkpoints, incarnation tokens,
transfer/relocation/recovery invalidation, consume-at-every-scheduled-
opportunity, no banking) is retained UNCHANGED as observational exposure
diagnostics and is pinned here as such.
"""
from types import SimpleNamespace

import math
import pytest

from game.sim.separation import (
    _BODY_RADIUS_PX,
    _PHASE2_CELL_PX,
    _pair_threshold_px,
    _phase_half,
    apply_entity_separation,
    phase2_diagnostics,
)

DT = 0.05  # 20 Hz simulation update
ABS_CAP = 120.0 * DT  # 6.0 px absolute W2 bound per committed vector


def _world(walkable=True):
    return SimpleNamespace(width=200, height=200,
                           is_walkable=(lambda x, y: walkable) if isinstance(walkable, bool)
                           else walkable)


def _actor(x, y, key, id_field="hero_id", **kwargs):
    data = {
        "x": float(x), "y": float(y), id_field: key, "is_alive": True, "layer": 0,
        "is_inside_building": False, "is_inside_castle": False, "is_captured": False,
        "state": SimpleNamespace(name="MOVING"), "target_position": None, "path": [],
    }
    data.update(kwargs)
    return SimpleNamespace(**data)


def _hero(x, y, key, hero_class="warrior", **kwargs):
    return _actor(x, y, key, hero_class=hero_class, **kwargs)


def _enemy(x, y, key, enemy_type="goblin", windup=0, **kwargs):
    return _actor(x, y, key, id_field="entity_id", enemy_type=enemy_type,
                  attack_windup_seq=windup, **kwargs)


def _sim(heroes=(), enemies=(), peasants=(), guards=(), collector=None,
         buildings=(), world=None):
    return SimpleNamespace(
        heroes=list(heroes), enemies=list(enemies), peasants=list(peasants),
        guards=list(guards), quest_givers=[], tax_collector=collector,
        buildings=list(buildings), world=world or _world(), _sim_now_ms=0)


def _step(sim, dt=DT):
    sim._sim_now_ms += int(dt * 1000)
    apply_entity_separation(sim, dt)


def _key_with_half(prefix, want, id_field="hero_id"):
    """Deterministically pick a stable key whose phase half equals ``want``."""
    index = 0
    while True:
        key = f"{prefix}{index}"
        probe = SimpleNamespace(**{id_field: key})
        if _phase_half(probe, 0) == want:
            return key
        index += 1


def _far_enemy():
    """A present enemy far outside every grid neighbourhood under test."""
    return _enemy(5000.0, 5000.0, "far-enemy")


def _smoothstep_magnitude(distance, pair_r, dt=DT):
    q = max(0.0, min(1.0, 1.0 - distance / pair_r))
    s = q * q * (3.0 - 2.0 * q)
    return pair_r * 250.0 * dt * s


def test_radius_table_matches_accepted_policy_exactly():
    assert _BODY_RADIUS_PX == {
        "warrior": 5.58,
        "ranger": 6.2,
        "rogue": 6.2,
        "wizard": 4.34,
        "cleric": 3.7199999999999998,
        "goblin": 3.5,
        "spider": 10.5,
        "goblin_warchief": 4.666666666666666,
        "guard": 4.5,
        "peasant": 4.62,
        "peasant_builder": 4.62,
        "tax_collector": 7.9799999999999995,
    }
    # Grid cell covers the largest declared pair threshold (spider+spider).
    assert _PHASE2_CELL_PX == 21.0


def test_pair_thresholds_hero_hero_and_unmeasured_stay_16():
    assert _pair_threshold_px("hero", "warrior", "hero", "ranger") == 16.0
    assert _pair_threshold_px("hero", "warrior", "hero", "warrior") == 16.0
    # Known non-hero-hero pairs use the declared body-proxy sum.
    assert _pair_threshold_px("hero", "warrior", "enemy", "goblin") == pytest.approx(5.58 + 3.5)
    assert _pair_threshold_px("enemy", "spider", "enemy", "spider") == 21.0
    assert _pair_threshold_px("tax_collector", "tax_collector", "enemy", "goblin") == pytest.approx(
        7.9799999999999995 + 3.5)
    # Any pair containing an unmeasured kind falls back to 16px.
    assert _pair_threshold_px("enemy", "skeleton", "guard", "guard") == 16.0
    assert _pair_threshold_px("enemy", "wolf", "hero", "warrior") == 16.0


def test_ordinary_force_applies_without_own_motion_under_absolute_cap():
    """R3fix amendment: a stationary overlapping pair separates immediately.

    Pre-amendment, zero own travel meant zero ordinary budget and the pair
    stayed glued (the measured starvation failure). Now each scheduled
    opportunity commits the smoothstep request bounded by the absolute cap.
    """
    a = _hero(108.0, 100.0, _key_with_half("a", 0))
    b = _hero(100.0, 100.0, _key_with_half("b", 1))
    sim = _sim([a, b], enemies=[_far_enemy()])
    # tick 0: a scheduled; d=8 under the 16px hero-hero threshold, requested
    # smoothstep 100px, committed exactly the 6px absolute cap.
    _step(sim)
    assert (a.x, a.y) == (114.0, 100.0)
    assert (b.x, b.y) == (100.0, 100.0)
    # tick 1: b scheduled; d=14 -> request 8.59375px -> capped at 6px.
    _step(sim)
    assert (b.x, b.y) == (94.0, 100.0)
    # Pair now 20px apart: no further force on later opportunities.
    before = (a.x, a.y, b.x, b.y)
    _step(sim)
    _step(sim)
    assert (a.x, a.y, b.x, b.y) == before
    diag = phase2_diagnostics(sim)
    assert diag["applied_nonzero"] == 2
    assert diag["committed_px"] == pytest.approx(12.0)
    assert diag["ordinary_capped"] == 2
    # Diagnostic overlay: both pushes had zero own-travel budget — exactly the
    # pushes the pre-amendment policy would have suppressed.
    assert diag["ordinary_zero_budget"] == 2
    assert diag["own_budget_px_consumed"] == 0.0


def test_smoothstep_request_below_cap_commits_exact_uncapped_value():
    a = _hero(115.5, 100.0, _key_with_half("a", 0))
    b = _hero(100.0, 100.0, _key_with_half("b", 1))
    sim = _sim([a, b], enemies=[_far_enemy()])
    _step(sim)  # a scheduled; grazing overlap d=15.5 of 16
    expected = _smoothstep_magnitude(15.5, 16.0)
    assert expected < ABS_CAP
    assert a.x == pytest.approx(115.5 + expected)
    assert a.y == 100.0
    diag = phase2_diagnostics(sim)
    assert diag["ordinary_uncapped"] == 1
    assert diag["committed_px"] == pytest.approx(expected)


def test_budget_diagnostics_consume_every_opportunity_and_never_gate_force():
    """The retained interval accounting is observational only (R3fix)."""
    a = _hero(108.0, 100.0, _key_with_half("a", 0))
    b = _hero(100.0, 100.0, _key_with_half("b", 1))
    sim = _sim([a, b], enemies=[_far_enemy()])
    _step(sim)      # tick 0: a scheduled with ZERO budget -> still pushed 6px
    assert a.x == 114.0
    a.x += 50.0
    _step(sim)      # tick 1 (a unscheduled): interval +50 accumulates
    a.x -= 50.0
    _step(sim)      # tick 2: a scheduled; diagnostic sum of norms = 100
    diag = phase2_diagnostics(sim)
    # Consumed at the scheduled opportunity, never banked, never read by the
    # force law: the tick-2 commit is the capped 6px regardless of the 100px.
    assert diag["own_budget_px_consumed"] == pytest.approx(100.0)
    assert a.x == pytest.approx(120.0)
    assert diag["committed_px"] == pytest.approx(12.0)
    # The zero-budget overlay counted only the tick-0 push (tick-2 had 100px).
    assert diag["ordinary_zero_budget"] == 1


def test_opportunity_consumed_on_zero_force_without_neighbours():
    a = _hero(100.0, 100.0, _key_with_half("a", 0))
    b = _hero(400.0, 400.0, _key_with_half("b", 0))  # far: no pair force
    sim = _sim([a, b], enemies=[_far_enemy()])
    _step(sim)
    for _ in range(4):
        a.x += 5.0
        _step(sim)
    diag = phase2_diagnostics(sim)
    # Budgets were consumed at zero-force opportunities, never banked.
    assert diag["own_budget_px_consumed"] == pytest.approx(20.0)
    assert diag["ordinary_zero_request"] >= 2
    assert diag["applied_nonzero"] == 0


def test_pending_enemy_windup_skips_ordinary_pair_force_until_cleared():
    half_1 = _key_with_half("a", 1)
    a = _hero(104.0, 100.0, half_1)
    windup_enemy = _enemy(100.0, 100.0, _key_with_half("e", 0, "entity_id"), windup=3)
    sim = _sim([a], enemies=[windup_enemy])
    _step(sim)          # tick 0: enemy scheduled; its pair with a is skipped
    _step(sim)          # tick 1: a scheduled; pair skipped (authoritative windup)
    assert (a.x, a.y) == (104.0, 100.0)
    assert (windup_enemy.x, windup_enemy.y) == (100.0, 100.0)
    diag = phase2_diagnostics(sim)
    assert diag["attack_skip_pairs"] >= 2
    assert diag["applied_nonzero"] == 0
    # R3fix: once the windup clears, the next scheduled opportunity applies
    # the capped force immediately — no own-motion warm-up is required.
    windup_enemy.attack_windup_seq = 0
    _step(sim)          # tick 2: enemy scheduled; warrior-goblin pair 9.08px,
    # d=4 -> requested 66.85px -> absolute cap commits exactly 6px.
    assert windup_enemy.x == pytest.approx(94.0)
    assert windup_enemy.y == 100.0
    assert phase2_diagnostics(sim)["ordinary_capped"] >= 1


def test_promoted_transfer_marker_invalidates_the_diagnostic_budget_once():
    a = _hero(100.0, 100.0, _key_with_half("a", 1))
    b = _hero(400.0, 400.0, _key_with_half("b", 0))  # far: diagnostics only
    sim = _sim([a, b], enemies=[_far_enemy()])
    _step(sim)                      # tick 0
    a.x += 5.0
    a._motion_transfer_seq = 1      # transfer commit inside the same interval
    _step(sim)                      # tick 1: a scheduled; interval unknown -> 0
    diag = phase2_diagnostics(sim)
    assert diag["budget_invalidations"] >= 1
    consumed_after_invalidation = diag["own_budget_px_consumed"]
    assert consumed_after_invalidation == pytest.approx(0.0)
    # Invalidation is one-shot: later clean intervals are credited again.
    a.x += 5.0                      # clean own interval
    _step(sim)                      # tick 2: accumulate (a unscheduled)
    _step(sim)                      # tick 3: a scheduled, consumes 5
    assert phase2_diagnostics(sim)["own_budget_px_consumed"] == pytest.approx(5.0)


def test_relocation_seq_invalidates_the_diagnostic_budget():
    a = _hero(100.0, 100.0, _key_with_half("a", 1))
    b = _hero(400.0, 400.0, _key_with_half("b", 0))
    sim = _sim([a, b], enemies=[_far_enemy()])
    _step(sim)
    a.x += 5.0
    a._relocation_seq = 1           # exceptional move in the same interval
    _step(sim)
    diag = phase2_diagnostics(sim)
    assert diag["budget_invalidations"] >= 1
    assert diag["own_budget_px_consumed"] == pytest.approx(0.0)


def test_recovery_within_the_phase_invalidates_and_relocates_legally():
    # All tiles legal except a's own tile; a is attempting movement.
    blocked_tile = (5, 5)
    world = _world(lambda x, y: (x, y) != blocked_tile)
    a = _hero(5.5 * 32, 5.5 * 32, _key_with_half("a", 0),
              target_position=(700.0, 700.0), path=[(700.0, 700.0)])
    b = _hero(400.0, 100.0, _key_with_half("b", 0))
    sim = _sim([a, b], enemies=[_far_enemy()], world=world)
    _step(sim)                       # recovery records the trapped actor
    sim._sim_now_ms += 6000          # exceed the 5000ms no-progress grace
    _step(sim)                       # recovery relocates within this phase
    assert getattr(a, "_relocation_seq", 0) == 1
    assert world.is_walkable(int(a.x // 32), int(a.y // 32))
    assert (a.x % 32, a.y % 32) == (16.0, 16.0)  # exact legal tile centre
    diag = phase2_diagnostics(sim)
    assert diag["recovery_invalidations"] == 1


def test_stable_alternating_halves_give_10_opportunities_per_actor_second():
    actors = [_hero(100.0 + 200.0 * i, 100.0, f"rate{i}") for i in range(4)]
    sim = _sim(actors, enemies=[_far_enemy()])
    for _ in range(20):              # exactly 1 simulated second at 20 Hz
        _step(sim)
    diag = phase2_diagnostics(sim)
    assert diag["calls"] == 20
    # 5 exterior actors (4 heroes + the far enemy) x 10 opportunities/sec.
    assert diag["opportunities"] == 50


def test_collector_late_movement_is_counted_at_the_next_phase():
    collector = _actor(100.0, 100.0, _key_with_half("c", 0, "entity_id"),
                       id_field="entity_id")
    a = _hero(400.0, 400.0, _key_with_half("a", 0))
    sim = _sim([a], enemies=[_far_enemy()], collector=collector)
    _step(sim)                       # tick 0: collector opportunity (zero budget)
    collector.x += 4.0               # late movement AFTER the separation return
    _step(sim)                       # tick 1: counted at this entry, unspent yet
    record = sim._separation_phase2.records[id(collector)]
    assert record.pending_own_px == pytest.approx(4.0)
    _step(sim)                       # tick 2: collector opportunity consumes it
    assert sim._separation_phase2.records[id(collector)].pending_own_px == 0.0
    assert phase2_diagnostics(sim)["own_budget_px_consumed"] == pytest.approx(4.0)


def test_blocked_push_slides_to_the_legal_axis_and_full_veto_commits_nothing():
    from game.sim.placement import is_legal_point
    from game.systems.pathfinding import blocked_tiles_for, invalidate_blocked_cache

    def run(buildings):
        invalidate_blocked_cache()
        a = _hero(31.0, 31.0, _key_with_half("a", 0))
        b = _hero(27.0, 27.0, _key_with_half("b", 1))
        sim = _sim([a, b], enemies=[_far_enemy()],
                   buildings=buildings,
                   world=SimpleNamespace(width=100, height=100,
                                         is_walkable=lambda x, y: True))
        _step(sim)              # tick 0: a scheduled; capped 6px push attempt
        invalidate_blocked_cache()
        return a, b, sim

    def building(gx, gy):
        return SimpleNamespace(grid_x=gx, grid_y=gy, size=(1, 1), is_constructed=True)

    # Diagonal target tile blocked -> slide along the legal x axis only.
    a, b, sim = run([building(1, 1)])
    assert a.y == 31.0 and a.x == pytest.approx(31.0 + 6.0 / math.sqrt(2.0))
    assert is_legal_point(sim.world, blocked_tiles_for(sim.buildings), (a.x, a.y))
    assert phase2_diagnostics(sim)["veto_slide"] == 1
    # Both slide axes blocked -> the committed segment is empty (full veto).
    a, b, sim = run([building(1, 1), building(0, 1), building(1, 0)])
    assert (a.x, a.y) == (31.0, 31.0)
    diag = phase2_diagnostics(sim)
    assert diag["veto_zeroed"] == 1
    assert diag["committed_px"] == 0


def test_interior_captured_and_cross_layer_pairs_apply_no_force():
    for exception in ("building", "castle", "captured", "layer"):
        a = _hero(108.0, 100.0, _key_with_half("a", 1))
        b = _hero(100.0, 100.0, _key_with_half("b", 0))
        if exception == "building":
            b.is_inside_building = True
        elif exception == "castle":
            b.is_inside_castle = True
        elif exception == "captured":
            b.is_captured = True
        else:
            b.layer = 1
        sim = _sim([a, b], enemies=[_far_enemy()])
        _step(sim)
        a.x += 5.0
        _step(sim)      # a scheduled; the excluded pair stays inert
        assert (a.x, a.y, b.x, b.y) == (113.0, 100.0, 100.0, 100.0)
