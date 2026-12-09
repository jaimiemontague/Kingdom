"""Billboard clip/frame helpers for units (WK41 mechanical split)."""

from __future__ import annotations

import time

from game.graphics.animation import AnimationClip
from game.graphics.worker_sprites import WorkerSpriteLibrary
from game.sim.timebase import get_time_multiplier

import config

# WK67 Round A-2 (Wave 5): the sim advances one ``_sim_tick_counter`` per fixed
# sim tick (``GameEngine._FIXED_SIM_DT`` seconds). Under DETERMINISTIC_SIM/capture
# we derive the within-clip anim clock from that tick id instead of wall-clock, so
# a given sim tick ALWAYS selects the same frame index → byte-reproducible captures.
# Keep this in sync with ``GameEngine._FIXED_SIM_DT`` (20 Hz sim rate).
_SIM_TICK_SECONDS = 1.0 / 20.0


_live_clock_wall: float | None = None
_live_clock_value = 0.0
_live_clock_paused = False


def anim_clock_seconds(frame_tick_id: int, *, paused: bool = False) -> float:
    """Shared animation clock; deterministic captures keep the fixed tick basis.

    Live animation uses wall elapsed with paused intervals removed. Remembering
    the previous pause state prevents a jump when resuming an inactive window.
    This clock is presentation-only and never advances simulation time.
    """
    if config.DETERMINISTIC_SIM:
        return float(int(frame_tick_id)) * _SIM_TICK_SECONDS
    global _live_clock_wall, _live_clock_value, _live_clock_paused
    wall = time.perf_counter()
    frozen = paused or get_time_multiplier() == 0
    if _live_clock_wall is None or wall < _live_clock_wall:
        _live_clock_value = wall
    elif not frozen and not _live_clock_paused:
        _live_clock_value += wall - _live_clock_wall
    _live_clock_wall = wall
    _live_clock_paused = frozen
    return _live_clock_value


def facing_state_from_dto(dto, previous: tuple[int, float] | None) -> tuple[int, float]:
    """Target-first facing with a half-pixel movement deadband shared by both paths."""
    cur_x = float(dto.x)
    facing, anchor_x = previous if previous is not None else (1, cur_x)
    target_x = getattr(dto, "target_x", None)
    if target_x is not None and abs(float(target_x) - cur_x) > 0.5:
        return (1 if float(target_x) >= cur_x else -1, cur_x)
    if abs(cur_x - anchor_x) > 0.5:
        return (1 if cur_x >= anchor_x else -1, cur_x)
    # Retain the anchor so slow movement accumulates past the deadband.
    return facing, anchor_x


def _frame_index_for_clip(clip: AnimationClip, elapsed: float) -> tuple[int, bool]:
    """Match ``AnimationPlayer`` timing: non-looping finishes after n frame-times."""
    n = len(clip.frames)
    ft = clip.frame_time_sec
    if n == 0:
        return 0, True
    if ft <= 0:
        return 0, False
    if clip.loop:
        cycle = n * ft
        if cycle <= 0:
            return 0, False
        t = elapsed % cycle
        idx = int(t / ft) % n
        return idx, False
    steps = int(elapsed / ft)
    if steps >= n:
        return n - 1, True
    return steps, False


def _hero_base_clip(hero) -> str:
    if bool(getattr(hero, "is_inside_building", False)):
        return "inside"
    state = getattr(hero, "state", None)
    state_name = str(getattr(state, "name", state))
    if state_name in ("MOVING", "RETREATING"):
        return "walk"
    return "idle"


def _enemy_base_clip(enemy) -> str:
    state = getattr(enemy, "state", None)
    state_name = str(getattr(state, "name", state))
    return "walk" if state_name == "MOVING" else "idle"


def _guard_base_clip(guard) -> str:
    """Locomotion clip for guards; must match WorkerRenderer guard mapping (game/graphics/renderers/worker_renderer.py)."""
    state = getattr(guard, "state", None)
    state_name = str(getattr(state, "name", state))
    if state_name == "DEAD":
        return "dead"
    if state_name == "ATTACKING":
        return "attack"
    if state_name == "MOVING":
        return "walk"
    return "idle"


def _peasant_base_clip(peasant) -> str:
    """Locomotion clip for peasants / builder peasants; must match WorkerRenderer peasant branch."""
    if not getattr(peasant, "is_alive", True):
        return "dead"
    state = getattr(peasant, "state", None)
    state_name = str(getattr(state, "name", state))
    if state_name == "DEAD":
        return "dead"
    if state_name == "WORKING":
        return "work"
    if state_name == "MOVING":
        return "walk"
    return "idle"


def _tax_collector_base_clip(tc) -> str:
    """Locomotion clip for tax collector; must match WorkerRenderer tax_collector branch."""
    state = getattr(tc, "state", None)
    state_name = str(getattr(state, "name", state))
    if state_name == "COLLECTING":
        return "collect"
    if state_name == "RETURNING":
        return "return"
    if state_name == "MOVING_TO_GUILD":
        return "walk"
    if state_name == "RESTING_AT_CASTLE":
        return "rest"
    return "idle"


def _worker_idle_surface(worker_type: str):
    wt = str(worker_type or "peasant").lower()
    sz = int(getattr(config, "UNIT_SPRITE_PIXELS", 32))
    clips = WorkerSpriteLibrary.clips_for(wt, size=sz)
    return clips["idle"].frames[0]


# WK68 R2 (Agent 09): DTO-driven base-clip selection. Mirrors the per-type live-entity
# helpers above (_hero_base_clip / _enemy_base_clip / _guard_base_clip /
# _peasant_base_clip / _tax_collector_base_clip) byte-for-byte, but reads the frozen
# UnitDTO (state_name / is_inside_building / is_alive) instead of a live entity. ``dto.kind``
# routes to the matching branch; the worker kinds split on dto.kind (peasant/guard/tax).
def base_clip_from_dto(dto) -> str:
    kind = getattr(dto, "kind", "")
    state_name = str(getattr(dto, "state_name", "") or "")
    if kind == "hero":
        if bool(getattr(dto, "is_inside_building", False)):
            return "idle"
        if state_name in ("MOVING", "RETREATING"):
            return "walk"
        return "idle"
    if kind == "enemy":
        return "walk" if state_name == "MOVING" else "idle"
    if kind == "guard":
        if state_name == "DEAD":
            return "dead"
        if state_name == "ATTACKING":
            # WK155 R3 (Agent 09): a guard engaged between strikes holds the
            # ready/idle stance. The ATTACKING state used to loop the whole
            # merged 21-frame attack sheet (including the ineligible bow
            # frames); actual landed strikes now play via the shared resolver
            # (sword segments 0/1 only, impact-first).
            return "idle"
        if state_name == "MOVING":
            return "walk"
        return "idle"
    if kind == "tax_collector":
        if state_name == "COLLECTING":
            return "collect"
        if state_name == "RETURNING":
            return "return"
        if state_name == "MOVING_TO_GUILD":
            return "walk"
        if state_name == "RESTING_AT_CASTLE":
            return "rest"
        return "idle"
    # peasant / peasant_builder
    if not bool(getattr(dto, "is_alive", True)):
        return "dead"
    if state_name == "DEAD":
        return "dead"
    if state_name == "WORKING":
        return "work"
    if state_name == "MOVING":
        return "walk"
    return "idle"


def facing_from_dto(r, dto) -> int:
    """Update renderer-owned facing from the frozen DTO, never the sim entity.

    WK155 R3 (Agent 09): when the renderer carries the shared render-only
    motion resolver (production path — created in ``UrsinaRenderer.update``),
    facing follows the R3 contract: committed combat target / pending windup
    first, bounded landed-only evidence where no committed coordinate exists,
    then three-distinct-sample movement facing with 0.5 px deadband and
    150 sim-ms dwell. Fixtures without a resolver keep the legacy deadband
    behavior (``facing_state_from_dto``).
    """
    resolver = getattr(r, "_motion_resolver", None)
    if resolver is not None:
        return resolver.facing(dto)
    eid = dto.entity_id
    previous = r._unit_facing_state.get(eid)
    state = facing_state_from_dto(dto, previous)
    r._unit_facing_state[eid] = state
    return state[0]


def compute_anim_frame(r, obj_id, entity, unit_type: str, class_key: str, base_clip_fn=None) -> tuple:
    """Compute current animation clip name and frame index.

    The within-clip elapsed uses :func:`anim_clock_seconds` — wall-clock
    ``perf_counter`` in normal play, sim-tick-derived under DETERMINISTIC_SIM
    (WK67 Wave 5) so dynamic-scene captures are byte-reproducible.
    """
    # WK66 Move 1a: read the one-shot trigger + the sim's monotonic
    # anim_trigger_seq and play when the seq advances vs our renderer-owned
    # last-seen value, instead of clearing the trigger on the entity. The
    # renderer no longer writes _ursina_anim_trigger/_render_anim_trigger back.
    # WK68 R2 (Agent 09): ``entity`` is now a frozen UnitDTO. The DTO carries
    # ``anim_trigger``/``anim_trigger_seq`` (the live entity exposed
    # ``_render_anim_trigger``/``_ursina_anim_trigger``/``_anim_trigger_seq``);
    # read the DTO names first, falling back to the legacy entity attrs so any
    # non-DTO caller still works.
    trigger = (
        getattr(entity, "anim_trigger", None)
        or getattr(entity, "_ursina_anim_trigger", None)
        or getattr(entity, "_render_anim_trigger", None)
    )
    trigger_seq = int(
        getattr(entity, "anim_trigger_seq", None)
        if getattr(entity, "anim_trigger_seq", None) is not None
        else getattr(entity, "_anim_trigger_seq", 0) or 0
    )

    # WK68 R2 (Agent 09): base clip from the DTO (default path); legacy callers
    # may still pass a base_clip_fn that reads a live entity.
    base = base_clip_fn(entity) if base_clip_fn is not None else base_clip_from_dto(entity)
    st = r._unit_anim_state.get(obj_id)
    # WK67 Wave 5: under DETERMINISTIC_SIM/capture this is sim-tick-derived
    # (byte-reproducible); otherwise wall-clock perf_counter (live play unchanged).
    now = anim_clock_seconds(
        getattr(r, "_frame_tick_id", 0), paused=bool(getattr(r, "_frame_paused", False))
    )
    last_seq = st.get("last_seq", -1) if st is not None else -1
    # WK155 R3 (Agent 09): the shared render-only resolver owns strike poses
    # (windup anticipation + landed impact/suffix/bounded-hold from the locked
    # single-hit segment pool) and consumes the triggers it supersedes. It
    # falls back to the legacy half-clip windup pose for kinds without an
    # eligible segment. Fixtures without a resolver keep the old behavior.
    resolver = getattr(r, "_motion_resolver", None)
    if resolver is not None:
        pending = resolver.strike_clip_frame(entity, r._get_cached_clips(unit_type, class_key))
    else:
        from game.graphics.projectile_presentation import windup_frame
        pending = windup_frame(entity, r._get_cached_clips(unit_type, class_key), getattr(r, "_render_time_ms", 0.0))
    if pending is not None:
        state = r._unit_anim_state.setdefault(obj_id, {})
        state.update(clip=base, base=base, oneshot=False, t0=now, last_seq=trigger_seq)
        return pending

    if resolver is not None and trigger and trigger_seq != last_seq:
        filtered = resolver.filter_trigger(entity, str(trigger))
        if filtered is None:
            # Consumed by the resolver (attack-owned kind, or a hurt flinch
            # during an active strike): record the seq so the stale trigger
            # is never replayed later.
            trigger = None
            if st is not None:
                st["last_seq"] = trigger_seq

    if trigger and trigger_seq != last_seq:
        tname = str(trigger)
        clips = r._get_cached_clips(unit_type, class_key)
        if tname in clips:
            r._unit_anim_state[obj_id] = {
                "clip": tname,
                "t0": now,
                "base": base,
                "oneshot": not clips[tname].loop,
                "last_seq": trigger_seq,
            }
            st = r._unit_anim_state[obj_id]
        elif st is not None:
            # Unknown clip name: still record the seq so we don't re-evaluate it.
            st["last_seq"] = trigger_seq

    if st is None:
        r._unit_anim_state[obj_id] = {
            "clip": base, "t0": now, "base": base, "oneshot": False,
            "last_seq": trigger_seq,
        }
        st = r._unit_anim_state[obj_id]
    else:
        st["base"] = base
        if st.get("oneshot"):
            clips = r._get_cached_clips(unit_type, class_key)
            oc = clips.get(st["clip"])
            if oc:
                elapsed_done = now - st["t0"]
                _i, finished = _frame_index_for_clip(oc, elapsed_done)
                if finished:
                    st["clip"] = base
                    st["t0"] = now
                    st["oneshot"] = False
        if not st.get("oneshot"):
            if st["clip"] != base:
                st["clip"] = base
                st["t0"] = now

    clip_name = st["clip"]
    clips = r._get_cached_clips(unit_type, class_key)
    clip = clips.get(clip_name)
    if clip is None:
        return base, 0
    # WK155 R3 (Agent 09): locomotion clips advance by actual displayed travel
    # (live) or completed own-gated sim-ms (deterministic captures) via the
    # shared resolver — phase is retained across ordinary clip switches and
    # the Collector's walk/return pair. Non-locomotion clips keep the
    # time-based player; kinds without a declared stride keep it too.
    if resolver is not None and clip_name in ("walk", "return"):
        gait_idx = resolver.gait_frame(entity, clip)
        if gait_idx is not None:
            return clip_name, gait_idx
    elapsed = now - st["t0"]
    idx, _fin = _frame_index_for_clip(clip, elapsed)
    return clip_name, idx
