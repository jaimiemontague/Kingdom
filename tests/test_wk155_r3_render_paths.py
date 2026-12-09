"""WK155 R3 (Agent 09) — both native unit paths consume the SHARED resolver.

The legacy per-Entity path (``ursina_units_anim.compute_anim_frame`` /
``facing_from_dto``) and the instanced path
(``InstancedUnitRenderer._resolve_unit_anim_clip_frame`` / ``_facing_for_dto``)
must route strikes, gait and facing through one resolver implementation:
impact-first landed playback instead of the merged-sheet one-shot, consumed
attack triggers, distance-driven walk frames, and committed-target facing.
"""
from __future__ import annotations

from types import SimpleNamespace

from game.graphics.animation import AnimationClip
from game.graphics.instanced_unit_renderer import (
    InstancedUnitRenderer,
    _guard_base_clip_dto,
    _hero_base_clip_dto,
)
from game.graphics.unit_motion_resolver import UnitMotionResolver
from game.graphics.ursina_units_anim import base_clip_from_dto, compute_anim_frame, facing_from_dto
from game.sim.render_dto import UnitDTO

CLIPS = {
    "attack": AnimationClip(frames=[object()] * 28),
    "walk": AnimationClip(frames=[object()] * 8),
    "idle": AnimationClip(frames=[object()] * 6),
    "hurt": AnimationClip(frames=[object()] * 4, loop=False),
}
GUARD_CLIPS = {
    "attack": AnimationClip(frames=[object()] * 21),
    "walk": AnimationClip(frames=[object()] * 8),
    "idle": AnimationClip(frames=[object()] * 6),
}


def unit(eid="u1", kind="hero", x=100.0, y=100.0, **kw):
    base = dict(entity_id=eid, kind=kind, x=x, y=y, facing=1, is_alive=True,
                hp=100.0, max_hp=100.0, size=20, state_name="MOVING",
                anim_trigger=None, anim_trigger_seq=0, motion_epoch=2)
    base.update(kw)
    return UnitDTO(**base)


def legacy_renderer(resolver, clips):
    return SimpleNamespace(
        _unit_anim_state={}, _unit_facing_state={},
        _get_cached_clips=lambda ut, ck: clips,
        _frame_tick_id=0, _frame_paused=False, _render_time_ms=0.0,
        _motion_resolver=resolver,
    )


def instanced_renderer(resolver):
    inst = object.__new__(InstancedUnitRenderer)
    inst._unit_anim_state = {}
    inst._facing_by_id = {}
    inst._motion_resolver = resolver
    inst._frame_tick_id = 0
    inst._frame_paused = False
    inst._render_time_ms = 0.0
    return inst


def begin(resolver, r, *, tick, now, sim):
    resolver.begin_frame(tick_id=tick, blend=0.0, render_time_ms=now,
                         sim_time_ms=sim, paused=False)
    r._frame_tick_id = tick
    r._render_time_ms = now


def test_legacy_path_plays_impact_first_and_never_the_merged_one_shot():
    res = UnitMotionResolver()
    r = legacy_renderer(res, CLIPS)
    begin(res, r, tick=1, now=50.0, sim=50)
    hero = unit(attack_seq=0, attack_cooldown_duration_ms=1000.0)
    compute_anim_frame(r, "u1", hero, "hero", "warrior")
    struck = unit(attack_seq=1, anim_trigger="attack", anim_trigger_seq=1,
                  attack_cooldown_duration_ms=1000.0)
    begin(res, r, tick=2, now=100.0, sim=100)
    assert compute_anim_frame(r, "u1", struck, "hero", "warrior") == ("attack", 3)
    # The raw 'attack' trigger was consumed by the resolver: after the strike
    # window the FSM must NOT replay the 28-frame merged one-shot from 0.
    begin(res, r, tick=16, now=800.0, sim=800)
    clip_name, idx = compute_anim_frame(r, "u1", struck, "hero", "warrior")
    assert clip_name == "walk"


def test_instanced_guard_shows_only_sword_frames_and_idle_between_strikes():
    res = UnitMotionResolver()
    inst = instanced_renderer(res)
    begin(res, inst, tick=1, now=50.0, sim=50)
    guard = unit(kind="guard", state_name="ATTACKING", attack_seq=0,
                 attack_cooldown_duration_ms=1200.0, last_strike_time_ms=-1)
    name, idx = inst._resolve_unit_anim_clip_frame(guard, GUARD_CLIPS,
                                                   _guard_base_clip_dto)
    assert name == "idle"  # engaged-but-not-striking = ready stance
    struck = unit(kind="guard", state_name="ATTACKING", attack_seq=1,
                  attack_cooldown_duration_ms=1200.0, last_strike_time_ms=100)
    shown = set()
    for i, t in enumerate((100.0, 200.0, 300.0, 400.0, 500.0, 600.0), start=2):
        begin(res, inst, tick=i, now=t, sim=int(t))
        name, idx = inst._resolve_unit_anim_clip_frame(struck, GUARD_CLIPS,
                                                       _guard_base_clip_dto)
        if name == "attack":
            shown.add(idx)
    assert shown and all(i < 12 for i in shown)  # bow strip never rendered


def test_both_paths_share_distance_gait_for_walk_frames():
    res = UnitMotionResolver()
    r = legacy_renderer(res, CLIPS)
    inst = instanced_renderer(res)
    begin(res, r, tick=1, now=50.0, sim=50)
    inst._frame_tick_id, inst._render_time_ms = 1, 50.0
    walker = unit(own_motion_samples=((50, 8.0, 0.0),),
                  previous_ground_sample=(0, 92.0, 100.0))
    compute_anim_frame(r, "u1", walker, "hero", "warrior")
    # Two full displayed ticks of 8 px -> 16 px of a 32-px loop -> frame 4.
    for tick, (sim, x) in enumerate(((100, 108.0), (150, 116.0)), start=2):
        res.begin_frame(tick_id=tick, blend=1.0, render_time_ms=float(sim + 50),
                        sim_time_ms=sim, paused=False)
        r._frame_tick_id = inst._frame_tick_id = tick
        r._render_time_ms = inst._render_time_ms = float(sim + 50)
        moved = unit(x=x, own_motion_samples=((sim, 8.0, 0.0),),
                     previous_ground_sample=(sim - 50, x - 8.0, 100.0))
        legacy_result = compute_anim_frame(r, "u1", moved, "hero", "warrior")
        inst_result = inst._resolve_unit_anim_clip_frame(moved, CLIPS,
                                                         _hero_base_clip_dto)
        assert legacy_result == inst_result
    assert legacy_result == ("walk", 4)


def test_both_paths_share_committed_target_facing():
    res_a, res_b = UnitMotionResolver(), UnitMotionResolver()
    r = legacy_renderer(res_a, CLIPS)
    inst = instanced_renderer(res_b)
    for resolver in (res_a, res_b):
        resolver.begin_frame(tick_id=1, blend=0.0, render_time_ms=50.0,
                             sim_time_ms=50, paused=False)
    goblin = unit(kind="enemy", enemy_type="goblin", attack_windup_seq=2,
                  attack_seq=2, attack_windup_started_ms=0,
                  attack_windup_resolve_ms=350, attack_windup_target_x=40.0,
                  target_x=200.0)
    assert facing_from_dto(r, goblin) == -1
    assert inst._facing_for_dto(goblin) == -1
    # Hero building-goal target_x never commits facing on either path.
    hero = unit(eid="h2", kind="hero", target_x=40.0)
    assert facing_from_dto(r, hero) == 1
    assert inst._facing_for_dto(hero) == 1


def test_base_clip_mappers_agree_between_paths():
    for dto in (unit(kind="guard", state_name="ATTACKING"),
                unit(kind="guard", state_name="MOVING"),
                unit(kind="hero", state_name="RETREATING")):
        legacy = base_clip_from_dto(dto)
        inst = (_guard_base_clip_dto(dto) if dto.kind == "guard"
                else _hero_base_clip_dto(dto))
        assert legacy == inst
