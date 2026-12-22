"""WK155 R3 — shared render-only gait / facing / strike resolver (Agent 09).

One resolver implementation consumed by BOTH native unit paths (the legacy
per-Entity billboard path in ``ursina_units_anim``/``ursina_renderer`` and the
instanced path in ``instanced_unit_renderer``). It is presentation-only: it
never reads live sim entities, never mutates sim state, draws no clock of its
own (all time arrives as the engine presentation clock ``render_time_ms``,
which freezes on pause) and uses no RNG.

Inputs (all additive W3-R2 DTO projections / existing frozen DTO fields):

* ``own_motion_samples``        — up to three completed-tick own-motion deltas
  ``(sim_ms, dx, dy)``; separation pushes are already excluded sim-side.
* ``previous_ground_sample``    — ``(sim_ms, x, y)`` of the previous completed
  ground sample, used for actual latest-step alignment when multiple sim
  ticks drain between rendered frames.
* ``motion_epoch``              — sim-side reset generation (relocation, layer
  or interior transitions, transfer, capture, death/reuse all bump it).
* ``attack_windup_*``           — the enemy's authoritative locked windup
  (seq / started_ms / resolve_ms / committed target xy).
* ``attack_seq`` / ``last_strike_time_ms`` / ``attack_cooldown_duration_ms``
  — authoritative landed-strike sequence + timing facts.
* W1 presentation events (``hero_attack`` / ``hero_attack_lair`` /
  ``enemy_attack_landed``) — the ONLY landed evidence for enemy impact and
  the bounded landed-only facing coordinates for heroes.

Declared policies (locked round contract, art table SHA b867a4a9…):

* LIVE gait advances ``min(norm(displayed own delta), norm(displayed ground
  delta)) / stride`` with fractional accumulation, where both norms share the
  actual latest consecutive-step window and the engine blend fraction. Pure
  shoves, stuck MOVING and repeated/paused frames advance neither gait nor
  movement facing. Ordinary clip switches (and Collector walk/return) retain
  phase; exceptional resets (epoch change, hide/reveal gaps, session/time
  regression, teleport-range snaps) re-anchor and never credit transfer
  distance.
* DETERMINISTIC gait (``config.DETERMINISTIC_SIM``) is a SEPARATE, explicitly
  time-based capture policy: it advances on completed simulation milliseconds
  gated by nonzero own motion. The two policies are not claimed to produce
  identical phase on unlike paths.
* Facing: a valid committed combat target / pending windup has priority.
  The committed coordinate is Agent 03's authoritative
  ``committed_target_id/x/y`` DTO fact (Director decision 1: set only on a
  locked windup or a valid committed combat target; ``target_x`` building /
  movement goals are NEVER projected into it), with the released R2 locked-
  windup DTO fields as the bridge where the projection is absent. Where no
  committed coordinate exists the bounded landed-only fallback applies (W1
  landed target positions held for the strike window). Ordinary movement
  facing needs three distinct actual own-motion samples with a consistent
  horizontal sign, a 0.5 sim-px cumulative deadband and a 150 sim-ms dwell.
  Repeated rendered frames cannot fabricate samples; ``target_x`` is never
  facing evidence.
* Strikes use the conservative single-hit segment pool below. Hero/Guard
  landed evidence begins at the impact pose (never anticipation after
  damage); enemy anticipation maps onto the segment prefix over the actual
  windup interval and reaches the impact pose only on landed evidence (the
  ``enemy_attack_landed`` event). Variants come from the existing sim
  sequences (enemy: the windup's trigger seq; guard: its landed attack_seq —
  the only authoritative per-strike sequence a guard owns). Playback is
  scaled to fit inside the real attack cooldown and holds the authored hold
  pose only for a short bounded window — never the full cooldown. Kinds
  without an eligible segment (Spider, unmeasured enemy types, workers)
  keep the bounded W1 fallback (legacy half-clip windup pose; no invented
  impact index). A hurt trigger never restarts or replays a strike.
"""
from __future__ import annotations

import math

import config
from game.graphics.projectile_presentation import windup_frame

TILE = float(getattr(config, "TILE_SIZE", 32))

# Gait window snap thresholds in SIM px — the sim-px equivalents of the
# displayed-position interpolation thresholds (INTERP_MIN_DIST_SQ = 1e-4,
# INTERP_SNAP_DIST_SQ = 9.0, both world-units²; 1 tile == 1 world unit).
GAIT_MIN_DIST_PX = 0.01 * TILE
GAIT_SNAP_DIST_PX = 3.0 * TILE

FACING_DEADBAND_PX = 0.5
FACING_DWELL_MS = 150.0
FACING_SAMPLES_REQUIRED = 3

# Bounded hold on the authored hold pose, in strike frame-steps (NOT the full
# cooldown — the round contract forbids a full-cooldown freeze).
STRIKE_HOLD_STEPS = 2
STRIKE_MIN_FRAME_MS = 20.0
# Own-motion gate for the deterministic completed-sim-ms gait branch.
DET_OWN_MOTION_EPS = 1e-6

LANDED_EVENT_TYPES = ("hero_attack", "hero_attack_lair", "enemy_attack_landed")
_LANDED_CAP = 512
_PRUNE_EVERY = 300

# ---------------------------------------------------------------------------
# Locked BEFORE art table (b867a4a9…) — strides + conservative strike pool.
# Strides are readable-cadence design compromises (sim px per full walk loop),
# not anatomical measurements. Segments are (start, length, impact_local,
# hold_local-or-None) within the shipped merged "attack" strip. Guard bow
# frames (12+) and all charged/combo/beam variants remain excluded. Kinds
# absent from either table honestly keep their existing time-based behavior.
# ---------------------------------------------------------------------------
STRIDE_PX_PER_LOOP: dict[str, float] = {
    "warrior": 32.0, "ranger": 32.0, "rogue": 32.0, "wizard": 32.0,
    "cleric": 32.0, "goblin": 24.0, "spider": 48.0, "goblin_warchief": 32.0,
    "guard": 32.0, "peasant": 24.0, "peasant_builder": 24.0,
    "tax_collector": 32.0,
}

ATTACK_SEGMENTS: dict[str, tuple[tuple[int, int, int, int | None], ...]] = {
    "warrior": ((0, 7, 3, 6),),
    "ranger": ((0, 9, 6, 8),),
    # Rogue: temporary bow art on melee gameplay (labeled WK155 mismatch);
    # same conservative single segment, no new projectile semantics.
    "rogue": ((0, 9, 6, 8),),
    # Wizard: local 2 is a low-confidence flare landmark; hold local 5.
    "wizard": ((0, 6, 2, 5),),
    # Cleric: no clean authored hold — finite suffix 4..8 then ordinary idle.
    "cleric": ((0, 9, 4, None),),
    "goblin": ((0, 6, 3, 5), (6, 6, 3, 5)),
    "goblin_warchief": ((0, 6, 3, 5), (6, 6, 3, 5)),
    # Melee guard: sword segments 0/1 only; bow segment (frames 12+) excluded.
    "guard": ((0, 6, 3, 5), (6, 6, 3, 5)),
}

# Clips whose frame index is driven by the distance gait (locomotion clips).
GAIT_CLIPS = ("walk", "return")


def class_key_for(dto) -> str:
    kind = str(getattr(dto, "kind", "") or "")
    if kind == "hero":
        return str(getattr(dto, "hero_class", "warrior") or "warrior").lower()
    if kind == "enemy":
        return str(getattr(dto, "enemy_type", "goblin") or "goblin").lower()
    if kind == "guard":
        return "guard"
    if kind == "tax_collector":
        return "tax_collector"
    if kind == "peasant":
        return str(getattr(dto, "render_worker_type", "peasant") or "peasant")
    return kind


class _Record:
    __slots__ = (
        "token", "frame_id",
        # gait window (sim px) — shares the engine blend with the displayed pose
        "win_tick", "win_px", "win_py", "win_cx", "win_cy",
        "win_own", "win_dist", "disp_t",
        "phase_px", "det_ms",
        # facing
        "facing", "facing_changed_ms", "hold_facing", "hold_until_ms",
        "eval_sample_ms", "eval_candidate",
        # strikes
        "seen_attack_seq", "pending_seq", "pending_variant",
        "strike_t0", "strike_frame_ms", "strike_impact", "strike_end",
        "strike_hold", "strike_total_ms",
        # cached per-kind params
        "class_key", "stride", "segs", "landed_at_commit",
    )

    def __init__(self, dto, token, class_key, frame_id):
        self.token = token
        self.frame_id = frame_id
        x, y = float(getattr(dto, "x", 0.0)), float(getattr(dto, "y", 0.0))
        self.win_tick = -1
        self.win_px = self.win_cx = x
        self.win_py = self.win_cy = y
        self.win_own = 0.0
        self.win_dist = 0.0
        self.disp_t = 1.0
        self.phase_px = 0.0
        self.det_ms = 0.0
        self.facing = 1 if int(getattr(dto, "facing", 1) or 1) >= 0 else -1
        self.facing_changed_ms = -1e18
        self.hold_facing = 0
        self.hold_until_ms = -1e18
        self.eval_sample_ms = -1
        self.eval_candidate = 0
        # Baseline the landed sequence at first sight — a strike that landed
        # before this unit was ever resolved is not replayed retroactively.
        # An enemy windup already pending at first sight may still land: its
        # seq was consumed at windup START, so step the baseline back one.
        seq = int(getattr(dto, "attack_seq", 0) or 0)
        if int(getattr(dto, "attack_windup_seq", 0) or 0):
            seq -= 1
        self.seen_attack_seq = seq
        self.pending_seq = 0
        self.pending_variant = 0
        self.strike_t0 = -1.0
        self.strike_frame_ms = 0.0
        self.strike_impact = 0
        self.strike_end = 0
        self.strike_hold = -1
        self.strike_total_ms = 0.0
        self.class_key = class_key
        self.stride = STRIDE_PX_PER_LOOP.get(class_key, 0.0)
        self.segs = ATTACK_SEGMENTS.get(class_key)
        self.landed_at_commit = getattr(dto, "kind", "") in ("hero", "guard")


class UnitMotionResolver:
    """Render-only per-unit motion/facing/strike state, keyed by stable id.

    Identity: ``entity_id`` + a token of (kind, class_key, layer, motion_epoch)
    — any token change is an exceptional reset. Session changes and
    presentation-time regression reset everything.
    """

    def __init__(self):
        self._records: dict[str, _Record] = {}
        self._landed: dict[str, tuple[int, float, float, float]] = {}
        self._last_event_seq = 0
        self._frame = 0
        self._tick = -1
        self._blend = 0.0
        self._render_ms = -1e18
        self._sim_ms = 0
        self._paused = False
        self._session = None

    # ------------------------------------------------------------------
    # Per-frame intake
    # ------------------------------------------------------------------
    def begin_frame(self, *, tick_id: int, blend: float, render_time_ms: float,
                    sim_time_ms: int, paused: bool = False, session_id=None,
                    events=()) -> None:
        render_time_ms = float(render_time_ms)
        if session_id != self._session or render_time_ms < self._render_ms:
            # New presentation session or time regression: drop all history.
            self._records.clear()
            self._landed.clear()
            self._last_event_seq = 0
            self._session = session_id
        self._frame += 1
        self._tick = int(tick_id)
        self._blend = min(1.0, max(0.0, float(blend)))
        self._render_ms = render_time_ms
        self._sim_ms = int(sim_time_ms)
        self._paused = bool(paused)
        # Landed evidence intake — monotonic, read-only, bounded.
        for event in events or ():
            seq = int(getattr(event, "seq", 0) or 0)
            if seq <= self._last_event_seq:
                continue
            self._last_event_seq = seq
            if getattr(event, "type", None) not in LANDED_EVENT_TYPES:
                continue
            p = getattr(event, "payload", None) or {}
            attacker = str(p.get("attacker_id", "") or "")
            if not attacker:
                continue
            try:
                x = float(p.get("x", 0.0))
                y = float(p.get("y", 0.0))
            except (TypeError, ValueError):
                x = y = 0.0
            self._landed[attacker] = (
                int(p.get("attack_seq", 0) or 0),
                float(getattr(event, "time_ms", 0) or 0), x, y,
            )
        if len(self._landed) > _LANDED_CAP or (self._frame % _PRUNE_EVERY) == 0:
            cutoff = self._render_ms - 2000.0
            stale = [k for k, v in self._landed.items() if v[1] < cutoff]
            for k in stale:
                del self._landed[k]
            dead = [k for k, r in self._records.items()
                    if r.frame_id < self._frame - _PRUNE_EVERY]
            for k in dead:
                del self._records[k]

    # ------------------------------------------------------------------
    # Raw evidence for the 3D character presenter
    # ------------------------------------------------------------------
    def record(self, dto):
        """This frame's motion record (``phase_px`` is own travel so far), or None."""
        return self._update_unit(dto)

    def landed(self, entity_id):
        """``(attack_seq, sim_ms, target_x, target_y)`` of the latest landed blow, or None."""
        return self._landed.get(entity_id)

    # ------------------------------------------------------------------
    # Per-unit update (idempotent per frame)
    # ------------------------------------------------------------------
    def _update_unit(self, dto) -> _Record | None:
        eid = getattr(dto, "entity_id", None)
        if not eid:
            return None
        key = class_key_for(dto)
        token = (getattr(dto, "kind", ""), key, int(getattr(dto, "layer", 0) or 0),
                 int(getattr(dto, "motion_epoch", 0) or 0))
        rec = self._records.get(eid)
        if rec is None or rec.token != token:
            rec = _Record(dto, token, key, self._frame)
            # No gait credit for the appearance/reset tick itself: the window
            # opens on the next sim tick (displayed pose snaps on creation).
            rec.win_tick = self._tick
            self._records[eid] = rec
            # Register an already-pending windup (variant selection) and any
            # fresh landed evidence; the attack_seq baseline above still
            # prevents replaying strikes that predate first sight.
            self._update_strike(rec, dto, self._render_ms)
            self._apply_facing(rec, dto)
            return rec
        if rec.frame_id == self._frame:
            return rec
        gap = rec.frame_id < self._frame - 1
        rec.frame_id = self._frame
        now = self._render_ms
        x, y = float(dto.x), float(dto.y)
        if gap:
            # Hide/reveal (cull, fog, layer skip): reset positional/heading/
            # swing history; retain the accumulated walk phase (its origin is
            # arbitrary) but never credit the hidden interval's travel.
            rec.win_tick = self._tick
            rec.win_px = rec.win_cx = x
            rec.win_py = rec.win_cy = y
            rec.win_own = rec.win_dist = 0.0
            rec.disp_t = 1.0
            rec.strike_t0 = -1.0
            rec.pending_seq = 0
            rec.hold_facing = 0
            rec.hold_until_ms = -1e18
        elif rec.win_tick != self._tick:
            # Sim tick advanced: credit the undisplayed remainder of the old
            # window, then open the actual latest consecutive-step window.
            if rec.win_dist > GAIT_MIN_DIST_PX and rec.disp_t < 1.0:
                rec.phase_px += (1.0 - rec.disp_t) * min(rec.win_own, rec.win_dist)
            samples = getattr(dto, "own_motion_samples", ()) or ()
            pg = getattr(dto, "previous_ground_sample", None)
            own = 0.0
            dist = 0.0
            px, py = x, y
            if samples:
                t_last, odx, ody = samples[-1]
                if int(t_last) == self._sim_ms and pg is not None:
                    own = math.hypot(float(odx), float(ody))
                    px, py = float(pg[1]), float(pg[2])
                    dist = math.hypot(x - px, y - py)
                    dt_ms = self._sim_ms - int(pg[0])
                    if own > DET_OWN_MOTION_EPS and 0 < dt_ms <= 1000:
                        # Deterministic branch: completed sim-ms, own-gated.
                        rec.det_ms += float(dt_ms)
            if dist > GAIT_SNAP_DIST_PX:
                # Forced snap / teleport-range step: transfer distance never
                # enters gait.
                own = dist = 0.0
                px, py = x, y
            rec.win_px, rec.win_py = px, py
            rec.win_cx, rec.win_cy = x, y
            rec.win_own, rec.win_dist = own, dist
            rec.win_tick = self._tick
            if dist <= GAIT_MIN_DIST_PX:
                # Displayed pose snaps immediately for sub-threshold windows:
                # credit whatever own travel is actually there, once.
                rec.phase_px += min(own, dist)
                rec.disp_t = 1.0
            else:
                rec.disp_t = 0.0
        # Per-frame displayed-fraction credit (live branch), shared blend.
        t = self._blend
        if rec.win_dist > GAIT_MIN_DIST_PX and t > rec.disp_t:
            rec.phase_px += (t - rec.disp_t) * min(rec.win_own, rec.win_dist)
            rec.disp_t = t
        self._update_strike(rec, dto, now)
        self._apply_facing(rec, dto)
        return rec

    # ------------------------------------------------------------------
    # Strikes
    # ------------------------------------------------------------------
    def _start_strike(self, rec: _Record, dto, seg, t0: float) -> None:
        start, length, impact_local, hold_local = seg
        impact = start + max(0, int(impact_local))
        end = start + max(0, int(length) - 1)
        if impact > end:
            impact = end
        steps = (end - impact + 1) + (STRIKE_HOLD_STEPS if hold_local is not None else 0)
        frame_ms = 100.0
        cooldown = float(getattr(dto, "attack_cooldown_duration_ms", 0.0) or 0.0)
        if cooldown > 0.0 and steps > 0:
            frame_ms = min(frame_ms, cooldown / float(steps))
        frame_ms = max(frame_ms, STRIKE_MIN_FRAME_MS)
        rec.strike_t0 = float(t0)
        rec.strike_frame_ms = frame_ms
        rec.strike_impact = impact
        rec.strike_end = end
        rec.strike_hold = (start + int(hold_local)) if hold_local is not None else -1
        rec.strike_total_ms = frame_ms * steps

    def _update_strike(self, rec: _Record, dto, now: float) -> None:
        segs = rec.segs
        if not segs:
            return
        eid = getattr(dto, "entity_id", "")
        if rec.landed_at_commit:
            # Hero/Guard: the sim increments attack_seq exactly at the landed
            # commit (guards also stamp _last_strike_time_ms). Landed evidence
            # begins at impact — no anticipation after damage.
            aseq = int(getattr(dto, "attack_seq", 0) or 0)
            if aseq > rec.seen_attack_seq:
                rec.seen_attack_seq = aseq
                variant = 0 if len(segs) == 1 else aseq % len(segs)
                t0 = now
                strike_ms = int(getattr(dto, "last_strike_time_ms", -1) or -1)
                if strike_ms >= 0:
                    t0 = min(now, float(strike_ms))
                ev = self._landed.get(eid)
                if ev is not None and ev[0] == aseq:
                    t0 = min(now, ev[1])
                    # Bounded landed-only facing evidence (heroes have no
                    # committed-target coordinate in the DTO).
                    if abs(ev[2] - float(dto.x)) > FACING_DEADBAND_PX:
                        rec.hold_facing = 1 if ev[2] >= float(dto.x) else -1
                self._start_strike(rec, dto, segs[variant], t0)
                rec.hold_until_ms = rec.strike_t0 + rec.strike_total_ms
            elif aseq < rec.seen_attack_seq:
                rec.seen_attack_seq = aseq
            return
        # Enemy: anticipation is the locked windup; impact needs the landed
        # event. attack_seq increments at windup START, never at the landing.
        wseq = int(getattr(dto, "attack_windup_seq", 0) or 0)
        if wseq:
            if rec.pending_seq != wseq:
                rec.pending_seq = wseq
                rec.pending_variant = int(getattr(dto, "anim_trigger_seq", 0) or 0) % len(segs)
        ev = self._landed.get(eid)
        if ev is not None and ev[0] > rec.seen_attack_seq:
            rec.seen_attack_seq = ev[0]
            variant = rec.pending_variant if rec.pending_seq == ev[0] else ev[0] % len(segs)
            seg = segs[variant]
            t0 = min(now, ev[1])
            self._start_strike(rec, dto, seg, t0)
            if now - t0 > rec.strike_total_ms:
                # Stale/late landed evidence beyond the playback window is
                # consumed without replaying a swing.
                rec.strike_t0 = -1.0
            else:
                if abs(ev[2] - float(dto.x)) > FACING_DEADBAND_PX:
                    rec.hold_facing = 1 if ev[2] >= float(dto.x) else -1
                rec.hold_until_ms = rec.strike_t0 + rec.strike_total_ms
        if not wseq and rec.pending_seq and rec.pending_seq <= rec.seen_attack_seq:
            rec.pending_seq = 0

    def _strike_active(self, rec: _Record, now: float) -> bool:
        return rec.strike_t0 >= 0.0 and rec.strike_t0 <= now < rec.strike_t0 + rec.strike_total_ms

    def strike_clip_frame(self, dto, clips):
        """Return ('attack', idx) when a strike/windup owns the pose, else None."""
        rec = self._update_unit(dto)
        if rec is None:
            return windup_frame(dto, clips, self._render_ms)
        if not rec.segs:
            # Bounded W1 fallback (Spider / unmeasured kinds): the legacy
            # half-clip windup pose; no invented impact index, no landed pose.
            return windup_frame(dto, clips, self._render_ms)
        clip = clips.get("attack")
        if clip is None or not clip.frames:
            return None
        last = len(clip.frames) - 1
        now = self._render_ms
        if self._strike_active(rec, now):
            step = int((now - rec.strike_t0) / rec.strike_frame_ms)
            idx = rec.strike_impact + step
            if idx > rec.strike_end:
                if rec.strike_hold < 0:
                    # Finite suffix with no clean hold (Cleric): back to
                    # ordinary ready/idle via the caller's base clip.
                    rec.strike_t0 = -1.0
                    return None
                idx = rec.strike_hold
            return "attack", min(idx, last)
        # Anticipation: committed windup maps onto the segment prefix and
        # never reaches the impact pose without landed evidence.
        wseq = int(getattr(dto, "attack_windup_seq", 0) or 0)
        if wseq:
            start_ms = float(getattr(dto, "attack_windup_started_ms", 0) or 0)
            end_ms = float(getattr(dto, "attack_windup_resolve_ms", 0) or 0)
            if end_ms <= start_ms:
                return None  # zero/invalid timestamps: no honest anticipation
            seg = rec.segs[rec.pending_variant if rec.pending_seq == wseq else 0]
            start, _length, impact_local, _hold = seg
            if impact_local <= 0:
                return None
            progress = min(1.0, max(0.0, (now - start_ms) / (end_ms - start_ms)))
            idx = start + min(impact_local - 1, int(progress * impact_local))
            return "attack", min(idx, last)
        return None

    def filter_trigger(self, dto, trigger):
        """Consume one-shot triggers the resolver owns.

        * 'attack' on a kind with an eligible segment pool — strikes are
          driven by authoritative seq/event evidence, never the raw trigger
          (an enemy's trigger fires at windup START, not at the landing).
        * any trigger while a strike is playing — a hurt flinch must not
          restart or interrupt the swing (damage stays visible via the W1
          hit flash); the consumed trigger is not replayed afterwards.
        """
        rec = self._update_unit(dto)
        if rec is None:
            return trigger
        if trigger == "attack" and rec.segs:
            return None
        if self._strike_active(rec, self._render_ms):
            return None
        return trigger

    # ------------------------------------------------------------------
    # Gait
    # ------------------------------------------------------------------
    def gait_frame(self, dto, clip):
        """Distance-driven frame index for locomotion clips, else None."""
        rec = self._update_unit(dto)
        if rec is None or rec.stride <= 0.0:
            return None
        frames = len(getattr(clip, "frames", ()) or ())
        if frames <= 0:
            return None
        if getattr(config, "DETERMINISTIC_SIM", False):
            ft = float(getattr(clip, "frame_time_sec", 0.1) or 0.1)
            if ft <= 0:
                return 0
            return int(rec.det_ms / (ft * 1000.0)) % frames
        return int((rec.phase_px / rec.stride) * frames) % frames

    # ------------------------------------------------------------------
    # Facing
    # ------------------------------------------------------------------
    def _committed_target_x(self, dto):
        # Director decision 1 (WK155 R3): the per-unit authoritative
        # committed-combat-target fact (Agent 03, game.sim.contracts.
        # committed_combat_target -> dto.committed_target_*) is THE facing
        # primitive. It is set only on actual combat commitment (locked
        # windup / valid committed combat target); ``target_x`` building or
        # movement goals are NEVER projected into it and are never used for
        # combat facing here.
        tx = getattr(dto, "committed_target_x", None)
        if tx is not None:
            return float(tx)
        # Bridge for a source without the projection: the locked windup
        # coordinates are themselves committed facts in the released R2 DTO.
        if int(getattr(dto, "attack_windup_seq", 0) or 0):
            tx = getattr(dto, "attack_windup_target_x", None)
            if tx is not None:
                return float(tx)
        # No committed coordinate: bounded landed-only evidence, then
        # ordinary movement facing (never ``target_x`` inference).
        return None

    def _apply_facing(self, rec: _Record, dto) -> None:
        now = self._render_ms
        x = float(dto.x)
        tx = self._committed_target_x(dto)
        if tx is not None and abs(tx - x) > FACING_DEADBAND_PX:
            f = 1 if tx >= x else -1
            if f != rec.facing:
                rec.facing = f
                rec.facing_changed_ms = now
            return
        if rec.hold_facing and now < rec.hold_until_ms:
            if rec.hold_facing != rec.facing:
                rec.facing = rec.hold_facing
                rec.facing_changed_ms = now
            return
        samples = getattr(dto, "own_motion_samples", ()) or ()
        if len(samples) < FACING_SAMPLES_REQUIRED:
            return
        newest = int(samples[-1][0])
        if newest == rec.eval_sample_ms:
            # Samples only change on completed sim ticks: reuse the cached
            # candidate (repeated rendered frames cannot fabricate samples,
            # and the per-frame facing path stays allocation-free).
            f = rec.eval_candidate
        else:
            rec.eval_sample_ms = newest
            rec.eval_candidate = 0
            s = samples[-FACING_SAMPLES_REQUIRED:]
            if len({int(item[0]) for item in s}) < FACING_SAMPLES_REQUIRED:
                return  # repeated/duplicated timestamps are not evidence
            sum_dx = float(s[0][1]) + float(s[1][1]) + float(s[2][1])
            if abs(sum_dx) <= FACING_DEADBAND_PX:
                return
            f = 1 if sum_dx > 0 else -1
            if not all(float(item[1]) * f > 0.0 for item in s):
                return
            rec.eval_candidate = f
        if f and f != rec.facing and (now - rec.facing_changed_ms) >= FACING_DWELL_MS:
            rec.facing = f
            rec.facing_changed_ms = now

    def facing(self, dto) -> int:
        rec = self._update_unit(dto)
        if rec is None:
            return 1 if int(getattr(dto, "facing", 1) or 1) >= 0 else -1
        return rec.facing
