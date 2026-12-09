"""WK155 R3 (Agent 09) — facing policy for the shared render-only resolver.

The committed-combat-target DTO fact (Agent 03, Director decision 1) has
priority, with the locked-windup DTO fields as bridge; ``target_x`` (possible
building/movement goal) is NEVER a combat commitment — bounded landed-only
fallback instead; ordinary movement facing requires three distinct actual
own-motion samples, a 0.5 sim-px cumulative deadband and a 150 sim-ms dwell;
repeated rendered frames cannot fabricate samples; pause freezes the dwell
clock.
"""
from __future__ import annotations

from types import SimpleNamespace

from game.graphics.unit_motion_resolver import UnitMotionResolver
from game.sim.render_dto import UnitDTO


def unit(eid="u1", kind="hero", x=100.0, y=100.0, **kw):
    base = dict(entity_id=eid, kind=kind, x=x, y=y, facing=1, is_alive=True,
                hp=100.0, max_hp=100.0, size=20, state_name="MOVING",
                anim_trigger=None, anim_trigger_seq=0, motion_epoch=2)
    base.update(kw)
    return UnitDTO(**base)


def begin(res, *, tick=1, blend=0.0, now=50.0, sim=50, paused=False, events=()):
    res.begin_frame(tick_id=tick, blend=blend, render_time_ms=now,
                    sim_time_ms=sim, paused=paused, events=events)


def samples_moving(dx, t0=50):
    return tuple((t0 + i * 50, dx, 0.0) for i in range(3))


def test_committed_target_fact_has_priority_over_movement():
    res = UnitMotionResolver()
    begin(res)
    dto = unit(kind="guard", committed_target_id="e1",
               committed_target_x=50.0, committed_target_y=100.0,
               target_x=200.0, own_motion_samples=samples_moving(2.0))
    assert res.facing(dto) == -1  # the authoritative fact wins, not motion
    begin(res, tick=2, now=100.0, sim=100)
    assert res.facing(unit(kind="guard", committed_target_id="e1",
                           committed_target_x=180.0,
                           committed_target_y=100.0)) == 1


def test_locked_windup_fields_bridge_a_missing_committed_projection():
    res = UnitMotionResolver()
    begin(res)
    dto = unit(kind="enemy", enemy_type="goblin",
               attack_windup_seq=3, attack_windup_started_ms=0,
               attack_windup_resolve_ms=350, attack_windup_target_x=50.0,
               attack_windup_target_y=100.0, target_x=200.0,
               own_motion_samples=samples_moving(2.0))
    assert res.facing(dto) == -1  # locked windup coordinate wins, not motion


def test_target_x_goal_is_never_a_combat_commitment():
    res = UnitMotionResolver()
    begin(res)
    # A flattened target_x may be a building/movement goal: without the
    # committed-combat-target fact it must NOT turn the unit (Director
    # decision 1 — landed-only fallback applies instead).
    assert res.facing(unit(kind="hero", target_x=50.0)) == 1
    assert res.facing(unit(eid="g1", kind="guard", target_x=50.0)) == 1
    assert res.facing(unit(eid="e1", kind="enemy", target_x=50.0)) == 1


def test_movement_needs_three_distinct_consistent_samples_and_deadband():
    res = UnitMotionResolver()
    begin(res)
    # Three consistent leftward samples past the deadband flip facing.
    assert res.facing(unit(own_motion_samples=samples_moving(-0.3))) == -1
    # Sub-deadband cumulative drift does not flip back.
    begin(res, tick=2, now=250.0, sim=250)
    assert res.facing(unit(own_motion_samples=samples_moving(0.1, t0=150))) == -1
    # Two distinct timestamps only (repeated frame cannot fabricate a third).
    res2 = UnitMotionResolver()
    begin(res2)
    s = ((50, -1.0, 0.0), (100, -1.0, 0.0), (100, -1.0, 0.0))
    assert res2.facing(unit(own_motion_samples=s)) == 1
    # Inconsistent signs inside the window are not a stable heading.
    res3 = UnitMotionResolver()
    begin(res3)
    s = ((50, -1.0, 0.0), (100, 0.4, 0.0), (150, -1.0, 0.0))
    assert res3.facing(unit(own_motion_samples=s)) == 1


def test_dwell_blocks_reversal_for_150_sim_ms_and_pause_freezes_it():
    res = UnitMotionResolver()
    begin(res, now=1000.0, sim=1000)
    assert res.facing(unit(own_motion_samples=samples_moving(-1.0, t0=900))) == -1
    # A full rightward window arriving 50 ms later is still inside the dwell.
    begin(res, tick=2, now=1050.0, sim=1050)
    right_a = samples_moving(1.0, t0=950)
    assert res.facing(unit(own_motion_samples=right_a)) == -1
    # Pause freezes presentation time: repeated paused frames never age the
    # dwell, no matter how many are rendered.
    for _ in range(10):
        begin(res, tick=2, now=1050.0, sim=1050, paused=True)
        assert res.facing(unit(own_motion_samples=right_a)) == -1
    # Once 150 sim-ms of presentation time actually pass, the flip lands.
    begin(res, tick=3, now=1160.0, sim=1100)
    assert res.facing(unit(own_motion_samples=samples_moving(1.0, t0=1000))) == 1


def test_hero_landed_event_gives_bounded_landed_only_facing():
    res = UnitMotionResolver()
    begin(res)
    hero = unit(kind="hero", attack_seq=0, attack_cooldown_duration_ms=1000.0)
    assert res.facing(hero) == 1
    event = SimpleNamespace(seq=1, type="hero_attack", time_ms=100,
                            visible_at_emit=True,
                            payload={"attacker_id": "u1", "attack_seq": 1,
                                     "x": 60.0, "y": 100.0})
    begin(res, tick=2, now=100.0, sim=100, events=(event,))
    struck = unit(kind="hero", attack_seq=1, attack_cooldown_duration_ms=1000.0)
    assert res.facing(struck) == -1  # faces the landed W1 target position
    # The hold is bounded by the strike playback window, not permanent.
    begin(res, tick=20, now=2000.0, sim=1000)
    assert res.facing(unit(kind="hero", attack_seq=1,
                           own_motion_samples=samples_moving(1.0, t0=900))) == 1


def test_pure_shove_never_turns():
    res = UnitMotionResolver()
    begin(res)
    shoved = unit(own_motion_samples=((50, 0.0, 0.0), (100, 0.0, 0.0),
                                      (150, 0.0, 0.0)))
    assert res.facing(shoved) == 1
    begin(res, tick=2, now=100.0, sim=100)
    assert res.facing(shoved) == 1
