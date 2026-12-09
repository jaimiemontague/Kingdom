"""WK155 R3 (Agent 09) — displayed-distance gait for the shared resolver.

Live gait must advance min(norm(displayed own delta), norm(displayed ground
delta)) / stride with fractional accumulation on the actual latest
consecutive-step window and the engine blend; pure shoves/stuck MOVING and
repeated frames advance nothing; ordinary clip switches (and the Collector
walk/return pair) retain phase; deterministic captures use the separately
declared completed-sim-ms own-gated branch.
"""
from __future__ import annotations

import pytest

import config
from game.graphics.animation import AnimationClip
from game.graphics.unit_motion_resolver import UnitMotionResolver
from game.sim.render_dto import UnitDTO

TICK_MS = 50


def unit(eid="u1", kind="hero", x=100.0, y=100.0, **kw):
    base = dict(entity_id=eid, kind=kind, x=x, y=y, facing=1, is_alive=True,
                hp=100.0, max_hp=100.0, size=20, state_name="MOVING",
                anim_trigger=None, anim_trigger_seq=0, motion_epoch=2)
    base.update(kw)
    return UnitDTO(**base)


def clip(n=8, ft=0.1, loop=True):
    return AnimationClip(frames=[object()] * n, frame_time_sec=ft, loop=loop)


class Walker:
    """Drives one unit through sim ticks + rendered frames like the engine."""

    def __init__(self, resolver, eid="h1", kind="hero", x=100.0, y=100.0, **kw):
        self.res = resolver
        self.eid, self.kind, self.kw = eid, kind, kw
        self.x, self.y = x, y
        self.tick_id, self.sim_ms = 0, 0
        self.samples: list[tuple[int, float, float]] = []
        self.prev_ground = None

    def advance_tick(self, own=(0.0, 0.0), push=(0.0, 0.0)):
        self.prev_ground = (self.sim_ms, self.x, self.y)
        self.tick_id += 1
        self.sim_ms += TICK_MS
        self.x += own[0] + push[0]
        self.y += own[1] + push[1]
        self.samples = (self.samples + [(self.sim_ms, own[0], own[1])])[-3:]

    def dto(self, **extra):
        kw = dict(self.kw)
        kw.update(extra)
        return unit(self.eid, self.kind, self.x, self.y,
                    own_motion_samples=tuple(self.samples),
                    previous_ground_sample=self.prev_ground, **kw)

    def frame(self, blend, resolve=True, **extra):
        self.res.begin_frame(tick_id=self.tick_id, blend=blend,
                             render_time_ms=self.sim_ms + blend * TICK_MS,
                             sim_time_ms=self.sim_ms, paused=False)
        if resolve:
            return self.res._update_unit(self.dto(**extra))
        return None


def test_live_gait_advances_displayed_own_travel_over_stride():
    res = UnitMotionResolver()
    w = Walker(res)  # warrior: stride 32 px/loop, 8-frame walk
    walk = clip(8)
    w.frame(0.0)  # first sight: appearance tick credits nothing
    assert res.gait_frame(w.dto(), walk) == 0
    for _ in range(2):
        w.advance_tick(own=(8.0, 0.0))
        w.frame(0.0)
        w.frame(0.5)
        w.frame(1.0)
    rec = res._records[w.eid]
    assert rec.phase_px == pytest.approx(16.0)
    # 16 px of 32-px loop over 8 frames -> frame 4; fractional accumulation.
    assert res.gait_frame(w.dto(), walk) == 4
    # Mid-blend displays a fractional step of the live window.
    w.advance_tick(own=(8.0, 0.0))
    w.frame(0.5)
    assert res._records[w.eid].phase_px == pytest.approx(20.0)


def test_pure_shove_and_stuck_moving_do_not_walk():
    res = UnitMotionResolver()
    w = Walker(res)
    w.frame(0.0)
    # Pure separation shove: ground moves, own delta is zero.
    for _ in range(3):
        w.advance_tick(own=(0.0, 0.0), push=(8.0, 0.0))
        w.frame(1.0)
    assert res._records[w.eid].phase_px == 0.0
    # Stuck MOVING: neither own nor ground movement.
    for _ in range(3):
        w.advance_tick()
        w.frame(1.0)
    assert res._records[w.eid].phase_px == 0.0
    # Shove on top of own motion credits only the own part (min of norms).
    w.advance_tick(own=(4.0, 0.0), push=(6.0, 0.0))
    w.frame(1.0)
    assert res._records[w.eid].phase_px == pytest.approx(4.0)


def test_repeated_frames_without_new_blend_add_nothing():
    res = UnitMotionResolver()
    w = Walker(res)
    w.frame(0.0)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(0.5)
    before = res._records[w.eid].phase_px
    for _ in range(5):  # repeated rendered frames at the same blend
        w.frame(0.5)
    assert res._records[w.eid].phase_px == before


def test_ordinary_clip_switch_and_collector_walk_return_share_phase():
    res = UnitMotionResolver()
    w = Walker(res, eid="tc", kind="tax_collector")
    walk, ret = clip(10), clip(10)
    w.frame(0.0)
    for _ in range(2):
        w.advance_tick(own=(8.0, 0.0))
        w.frame(1.0)
    idx_walk = res.gait_frame(w.dto(), walk)
    # Stationary idle interval retains phase (ordinary clip switch).
    for _ in range(4):
        w.advance_tick()
        w.frame(1.0, state_name="IDLE")
    assert res.gait_frame(w.dto(), walk) == idx_walk
    # walk and return share the retained phase (10-frame mixed sheet).
    assert res.gait_frame(w.dto(), ret) == idx_walk
    assert idx_walk == 5  # 16 px / 32 stride * 10 frames


def test_multi_tick_drain_credits_only_the_latest_actual_step():
    res = UnitMotionResolver()
    w = Walker(res)
    w.frame(0.0)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0)
    # Two sim ticks drain between rendered frames: the resolver's window is
    # the timestamped previous-ground sample -> current (one actual step).
    w.advance_tick(own=(8.0, 0.0))
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0)
    assert res._records[w.eid].phase_px == pytest.approx(16.0)  # 8 + 8, not 24


def test_teleport_snap_and_epoch_reset_never_enter_gait():
    res = UnitMotionResolver()
    w = Walker(res)
    w.frame(0.0)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0)
    # Teleport-range step (> 3 tiles) is a forced snap: no credit.
    w.advance_tick(own=(200.0, 0.0))
    w.frame(1.0)
    assert res._records[w.eid].phase_px == pytest.approx(8.0)
    # Exceptional reset (relocation/layer/interior bump motion_epoch):
    # positional history resets and transfer distance never enters gait.
    w.advance_tick(own=(8.0, 0.0))
    rec = w.frame(1.0, motion_epoch=4)
    assert rec.phase_px == 0.0


def test_hide_reveal_gap_reanchors_without_crediting_hidden_travel():
    res = UnitMotionResolver()
    w = Walker(res)
    w.frame(0.0)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0)
    phase = res._records[w.eid].phase_px
    # Unit culled/hidden for two rendered frames while it kept moving.
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0, resolve=False)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0, resolve=False)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(0.0)  # reveal: window re-anchors, no hidden-travel burst
    assert res._records[w.eid].phase_px == phase


def test_deterministic_gait_uses_completed_sim_ms_with_own_motion_gating(monkeypatch):
    monkeypatch.setattr(config, "DETERMINISTIC_SIM", True, raising=False)
    res = UnitMotionResolver()
    w = Walker(res)
    walk = clip(8, ft=0.1)
    w.frame(0.0)
    for _ in range(3):  # 3 moving ticks -> 150 completed own-gated sim-ms
        w.advance_tick(own=(8.0, 0.0))
        w.frame(1.0)
    assert res._records[w.eid].det_ms == pytest.approx(150.0)
    assert res.gait_frame(w.dto(), walk) == 1
    for _ in range(4):  # stationary / shoved ticks are gated out
        w.advance_tick(push=(8.0, 0.0))
        w.frame(1.0)
    assert res._records[w.eid].det_ms == pytest.approx(150.0)
    assert res.gait_frame(w.dto(), walk) == 1


def test_unmeasured_kind_without_stride_declines_gait():
    res = UnitMotionResolver()
    w = Walker(res, eid="w1", kind="enemy", enemy_type="wolf")
    w.frame(0.0)
    w.advance_tick(own=(8.0, 0.0))
    w.frame(1.0)
    # Wolf has no declared stride in the locked art table: the resolver
    # honestly declines and the caller keeps the time-based player.
    assert res.gait_frame(w.dto(), clip(8)) is None
