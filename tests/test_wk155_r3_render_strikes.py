"""WK155 R3 (Agent 09) — conservative single-hit strike pool in the resolver.

Hero/Guard landed evidence begins at the impact pose; enemy anticipation maps
onto the actual windup and reaches impact only on landed evidence; variants
come from the existing sim sequences; playback fits the real cooldown with a
bounded hold (never a full-cooldown freeze); no merged-sheet spill, invented
hit, bow Guard or hurt restart; zero timestamps / skipped events / cancels /
missing art are handled honestly (bounded W1 fallback).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from game.graphics.animation import AnimationClip
from game.graphics.projectile_presentation import windup_frame
from game.graphics.unit_motion_resolver import (
    ATTACK_SEGMENTS,
    UnitMotionResolver,
)
from game.sim.render_dto import UnitDTO


def unit(eid="u1", kind="hero", x=100.0, y=100.0, **kw):
    base = dict(entity_id=eid, kind=kind, x=x, y=y, facing=1, is_alive=True,
                hp=100.0, max_hp=100.0, size=20, state_name="MOVING",
                anim_trigger=None, anim_trigger_seq=0, motion_epoch=2)
    base.update(kw)
    return UnitDTO(**base)


def clips_for(attack_frames):
    return {
        "attack": AnimationClip(frames=[object()] * attack_frames),
        "walk": AnimationClip(frames=[object()] * 8),
        "idle": AnimationClip(frames=[object()] * 6),
        "hurt": AnimationClip(frames=[object()] * 4, loop=False),
    }


def begin(res, *, tick=1, now=0.0, sim=0, events=()):
    res.begin_frame(tick_id=tick, blend=0.0, render_time_ms=now,
                    sim_time_ms=sim, paused=False, events=events)


def landed_event(seq, attacker, attack_seq, t, x=60.0, kind="enemy_attack_landed"):
    return SimpleNamespace(seq=seq, type=kind, time_ms=t, visible_at_emit=True,
                           payload={"attacker_id": attacker,
                                    "attack_seq": attack_seq, "x": x, "y": 100.0})


def frames_over(res, dto, clips, t0, until, step=50.0):
    out = []
    t = t0
    tick = 10
    while t <= until:
        begin(res, tick=tick, now=t, sim=int(t))
        out.append(res.strike_clip_frame(dto, clips))
        t += step
        tick += 1
    return out


def test_warrior_landed_playback_begins_at_impact_with_bounded_hold():
    res = UnitMotionResolver()
    begin(res)
    hero = unit(attack_seq=0, attack_cooldown_duration_ms=1000.0)
    assert res.strike_clip_frame(hero, clips_for(28)) is None  # baseline
    struck = unit(attack_seq=1, attack_cooldown_duration_ms=1000.0)
    begin(res, tick=2, now=100.0, sim=100)
    seq = frames_over(res, struck, clips_for(28), 100.0, 800.0, step=100.0)
    # Impact 3 -> suffix 4,5 -> hold 6 for two bounded steps, then released
    # back to base (never a full-cooldown freeze; cooldown runs to 1100).
    assert seq == [("attack", 3), ("attack", 4), ("attack", 5), ("attack", 6),
                   ("attack", 6), ("attack", 6), None, None]


def test_cleric_has_no_hold_and_returns_to_ordinary_idle():
    res = UnitMotionResolver()
    begin(res)
    cleric = unit(kind="hero", hero_class="cleric", attack_seq=0,
                  attack_cooldown_duration_ms=1000.0)
    assert res.strike_clip_frame(cleric, clips_for(9)) is None
    struck = unit(kind="hero", hero_class="cleric", attack_seq=1,
                  attack_cooldown_duration_ms=1000.0)
    begin(res, tick=2, now=100.0, sim=100)
    seq = frames_over(res, struck, clips_for(9), 100.0, 700.0, step=100.0)
    # Finite suffix 4..8 then ordinary ready/idle (no invented hold pose).
    assert seq == [("attack", 4), ("attack", 5), ("attack", 6), ("attack", 7),
                   ("attack", 8), None, None]


def test_playback_is_scaled_to_fit_a_short_cooldown():
    res = UnitMotionResolver()
    begin(res)
    res.strike_clip_frame(unit(attack_seq=0, attack_cooldown_duration_ms=300.0),
                          clips_for(28))
    struck = unit(attack_seq=1, attack_cooldown_duration_ms=300.0)
    begin(res, tick=2, now=100.0, sim=100)
    res.strike_clip_frame(struck, clips_for(28))
    rec = res._records["u1"]
    assert rec.strike_total_ms <= 300.0  # 6 steps * 50 ms
    assert rec.strike_frame_ms == pytest.approx(50.0)


def test_guard_uses_sword_segments_only_and_never_bow_frames():
    res = UnitMotionResolver()
    begin(res)
    guard = unit(kind="guard", state_name="ATTACKING", attack_seq=0,
                 attack_cooldown_duration_ms=1200.0, last_strike_time_ms=-1)
    assert res.strike_clip_frame(guard, clips_for(21)) is None
    shown = set()
    for seq_no, t0 in ((1, 100), (2, 2000)):
        struck = unit(kind="guard", state_name="ATTACKING", attack_seq=seq_no,
                      attack_cooldown_duration_ms=1200.0,
                      last_strike_time_ms=t0)
        for result in frames_over(res, struck, clips_for(21), t0, t0 + 600.0):
            if result is not None:
                shown.add(result[1])
    # Both alternating sword segments appear; the bow strip (12+) never does.
    assert shown and shown <= {3, 4, 5, 9, 10, 11}
    assert any(i >= 9 for i in shown) and any(i < 6 for i in shown)


def test_guard_attacking_base_clip_is_ready_stance_not_merged_sheet():
    from game.graphics.instanced_unit_renderer import _guard_base_clip_dto
    from game.graphics.ursina_units_anim import base_clip_from_dto

    guard = unit(kind="guard", state_name="ATTACKING")
    assert base_clip_from_dto(guard) == "idle"
    assert _guard_base_clip_dto(guard) == "idle"


def test_enemy_windup_maps_to_prefix_and_impact_needs_landed_evidence():
    res = UnitMotionResolver()
    c = clips_for(12)
    begin(res)
    goblin = unit(kind="enemy", enemy_type="goblin", attack_seq=5,
                  anim_trigger="attack", anim_trigger_seq=7,
                  attack_windup_seq=5, attack_windup_started_ms=1000,
                  attack_windup_resolve_ms=1350, attack_windup_target_x=60.0,
                  attack_windup_target_y=100.0,
                  attack_cooldown_duration_ms=800.0)
    begin(res, tick=2, now=1000.0, sim=1000)
    prefix = [res.strike_clip_frame(goblin, c)]
    for i, t in enumerate((1100.0, 1200.0, 1340.0, 1400.0), start=3):
        begin(res, tick=i, now=t, sim=int(t))
        prefix.append(res.strike_clip_frame(goblin, c))
    # Variant from the trigger seq (7 % 2 = 1 -> frames 6..11, impact local 3
    # = frame 9): the anticipation walks 6..8 and NEVER reaches 9 on the
    # windup alone, even past the deadline.
    assert prefix[0] == ("attack", 6)
    assert all(f is not None and 6 <= f[1] <= 8 for f in prefix)
    # Landed evidence (W1 event) finally reaches the impact pose, same variant.
    ev = landed_event(1, "u1", 5, 1400)
    begin(res, tick=8, now=1400.0, sim=1400, events=(ev,))
    cleared = unit(kind="enemy", enemy_type="goblin", attack_seq=5,
                   anim_trigger="attack", anim_trigger_seq=7,
                   attack_cooldown_duration_ms=800.0)
    assert res.strike_clip_frame(cleared, c) == ("attack", 9)


def test_cancelled_windup_returns_to_base_without_impact():
    res = UnitMotionResolver()
    c = clips_for(12)
    begin(res)
    goblin = unit(kind="enemy", enemy_type="goblin", attack_seq=5,
                  attack_windup_seq=5, attack_windup_started_ms=0,
                  attack_windup_resolve_ms=350, attack_windup_target_x=60.0)
    begin(res, tick=2, now=100.0, sim=100)
    assert res.strike_clip_frame(goblin, c) is not None
    cancelled = unit(kind="enemy", enemy_type="goblin", attack_seq=5)
    begin(res, tick=3, now=400.0, sim=400)
    assert res.strike_clip_frame(cancelled, c) is None  # no invented hit


def test_zero_windup_timestamps_and_stale_landed_events_are_honest():
    res = UnitMotionResolver()
    c = clips_for(12)
    begin(res)
    zero = unit(kind="enemy", enemy_type="goblin", attack_seq=3,
                attack_windup_seq=3, attack_windup_started_ms=0,
                attack_windup_resolve_ms=0)
    assert res.strike_clip_frame(zero, c) is None
    # A landed event far older than the playback window is consumed silently.
    res2 = UnitMotionResolver()
    begin(res2)
    res2.strike_clip_frame(unit(kind="enemy", enemy_type="goblin",
                                attack_seq=4), c)
    old = landed_event(1, "u1", 5, 100)
    begin(res2, tick=5, now=5000.0, sim=5000, events=(old,))
    late = unit(kind="enemy", enemy_type="goblin", attack_seq=5,
                attack_cooldown_duration_ms=800.0)
    assert res2.strike_clip_frame(late, c) is None


def test_hurt_does_not_restart_or_interrupt_an_active_strike():
    res = UnitMotionResolver()
    begin(res)
    res.strike_clip_frame(unit(attack_seq=0, attack_cooldown_duration_ms=1000.0),
                          clips_for(28))
    struck = unit(attack_seq=1, attack_cooldown_duration_ms=1000.0,
                  anim_trigger="hurt", anim_trigger_seq=3)
    begin(res, tick=2, now=100.0, sim=100)
    assert res.strike_clip_frame(struck, clips_for(28)) == ("attack", 3)
    assert res.filter_trigger(struck, "hurt") is None  # consumed, no restart
    # After the strike window the hurt flinch may play normally again.
    begin(res, tick=9, now=900.0, sim=900)
    idle = unit(attack_seq=1, anim_trigger="hurt", anim_trigger_seq=4)
    assert res.filter_trigger(idle, "hurt") == "hurt"


def test_attack_trigger_is_owned_by_resolver_for_eligible_kinds_only():
    res = UnitMotionResolver()
    begin(res)
    assert res.filter_trigger(unit(anim_trigger="attack", anim_trigger_seq=1),
                              "attack") is None
    wolf = unit(kind="enemy", enemy_type="wolf", anim_trigger="attack",
                anim_trigger_seq=1)
    assert res.filter_trigger(wolf, "attack") == "attack"


def test_missing_art_kinds_keep_the_bounded_w1_windup_fallback():
    res = UnitMotionResolver()
    c = clips_for(6)
    begin(res, now=200.0, sim=200)
    spider = unit(kind="enemy", enemy_type="spider", attack_seq=2,
                  attack_windup_seq=2, attack_windup_started_ms=0,
                  attack_windup_resolve_ms=400, attack_windup_target_x=60.0)
    assert res.strike_clip_frame(spider, c) == windup_frame(spider, c, 200.0)
    # A landed event cannot invent an impact index without authored art.
    ev = landed_event(1, "u1", 2, 400)
    begin(res, tick=3, now=400.0, sim=400, events=(ev,))
    done = unit(kind="enemy", enemy_type="spider", attack_seq=2)
    assert res.strike_clip_frame(done, c) is None


def test_first_sight_never_replays_an_old_strike_but_pending_windup_lands():
    res = UnitMotionResolver()
    begin(res, now=100.0, sim=100)
    veteran = unit(attack_seq=9, attack_cooldown_duration_ms=1000.0)
    assert res.strike_clip_frame(veteran, clips_for(28)) is None
    # An enemy first seen MID-windup may still land that strike.
    res2 = UnitMotionResolver()
    begin(res2, now=100.0, sim=100)
    gob = unit(kind="enemy", enemy_type="goblin", attack_seq=4,
               attack_windup_seq=4, attack_windup_started_ms=0,
               attack_windup_resolve_ms=350, attack_windup_target_x=60.0,
               attack_cooldown_duration_ms=800.0)
    assert res2.strike_clip_frame(gob, clips_for(12)) is not None
    ev = landed_event(1, "u1", 4, 350)
    begin(res2, tick=2, now=360.0, sim=360, events=(ev,))
    landed = unit(kind="enemy", enemy_type="goblin", attack_seq=4,
                  attack_cooldown_duration_ms=800.0)
    assert res2.strike_clip_frame(landed, clips_for(12)) == ("attack", 3)


def test_segment_table_matches_the_locked_art_table():
    # Locked BEFORE art table b867a4a9…: single-hit pool only, guard bow and
    # charged/combo/beam strips excluded, spider/workers absent.
    assert ATTACK_SEGMENTS["warrior"] == ((0, 7, 3, 6),)
    assert ATTACK_SEGMENTS["ranger"] == ATTACK_SEGMENTS["rogue"] == ((0, 9, 6, 8),)
    assert ATTACK_SEGMENTS["wizard"] == ((0, 6, 2, 5),)
    assert ATTACK_SEGMENTS["cleric"] == ((0, 9, 4, None),)
    assert (ATTACK_SEGMENTS["goblin"] == ATTACK_SEGMENTS["goblin_warchief"]
            == ATTACK_SEGMENTS["guard"] == ((0, 6, 3, 5), (6, 6, 3, 5)))
    for absent in ("spider", "peasant", "peasant_builder", "tax_collector",
                   "wolf", "skeleton", "skeleton_archer", "bandit"):
        assert absent not in ATTACK_SEGMENTS
