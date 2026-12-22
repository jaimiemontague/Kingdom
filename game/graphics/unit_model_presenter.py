"""Choose each 3D character's pose, heading and blend, then hand it to the batch.

Presentation only: it reads frozen ``UnitDTO`` facts plus the shared
``UnitMotionResolver`` and keeps a little per-unit state (heading, current clip).
Nothing here touches the simulation.

* **Travel** plays by distance covered, so planted feet stay planted. Whether a
  unit runs depends on it really moving, not on its state name, so a blocked unit
  stands instead of running on the spot.
* **Blows** are timed backwards from the hit. An enemy's locked wind-up, or the
  end of a hero's cooldown, says when the hit comes; the swing's last stretch
  plays at natural speed into it and follows through afterwards.
* **Heading** turns smoothly toward the committed target, else along the path.
"""
from __future__ import annotations

from math import atan2, cos, exp, pi, sin

import config
from game.graphics.unit_model_batch import UnitModelBatch

TILE = float(config.TILE_SIZE)
FADE_MS = 130.0
STRIKE_FADE_MS = 70.0
TURN_TAU_MS = 75.0
SNAP_PART = 0.45            # share of the wind-up that always plays at natural speed
RUN_ON_PX_S, RUN_OFF_PX_S = 18.0, 9.0
CORPSE_FADE_MS = 350.0
_KEEP_FRAMES = 240          # headings outlive their unit long enough for its death


class _Unit:
    __slots__ = ("frame", "ms", "yaw", "aimed", "travel", "speed", "moving", "clip", "clip_s", "row", "from_row",
                 "fade_ms", "fade_len", "strike_seq", "strike_ms", "pending", "pending_end", "trigger", "hurt_ms", "offset")

    def __init__(self, dto, travel):
        self.frame = 0
        self.ms = None
        self.yaw = 0.0
        self.aimed = False
        self.travel = travel
        self.speed = 0.0
        self.moving = False
        self.clip = None
        self.clip_s = 0.0
        self.row = self.from_row = 0
        self.fade_ms, self.fade_len = -1e9, 1.0
        # A blow that landed before this unit came into view is not replayed.
        self.strike_seq = int(dto.attack_seq or 0) - (1 if dto.attack_windup_seq else 0)
        self.strike_ms = -1e9
        self.pending, self.pending_end = 0, 0.0
        self.trigger = int(dto.anim_trigger_seq or 0)
        self.hurt_ms = -1e9
        # Stable per unit, so a crowd does not breathe in step.
        self.offset = sum(map(ord, str(dto.entity_id))) * 0.137 % 1.0


class UnitModelPresenter:
    def __init__(self, batch: UnitModelBatch | None = None):
        self.batch = batch if batch is not None else UnitModelBatch()
        self._units: dict[str, _Unit] = {}
        self._frame = 0
        self._now = 0.0
        self._sim_ms = 0.0
        self._clock = 0.0
        self._resolver = None

    # ---- frame --------------------------------------------------------------
    def begin(self, resolver, *, render_ms: float, sim_ms: float, clock_s: float) -> None:
        if render_ms < self._now:
            self._units.clear()         # a new or reloaded session
        self._frame += 1
        self._resolver, self._now, self._sim_ms, self._clock = resolver, render_ms, sim_ms, clock_s
        self.batch.begin()
        if self._frame % _KEEP_FRAMES == 0:
            old = self._frame - _KEEP_FRAMES
            self._units = {k: u for k, u in self._units.items() if u.frame >= old}

    def has(self, name: str) -> bool:
        return self.batch.model(name) is not None

    def head_height(self, name: str, size: float = 1.0) -> float:
        """World height of a standing body's head."""
        model = self.batch.model(name)
        return model.top * model.world_scale * size

    def end(self) -> int:
        return self.batch.flush()

    # ---- drawing --------------------------------------------------------------
    def draw(self, dto, name, x, ground_y, z, base_clip, *, size=1.0, flash=0.0, opacity=1.0, selected=False) -> None:
        model = self.batch.model(name)
        rec = self._resolver.record(dto)
        travel = rec.phase_px if rec is not None else 0.0
        unit = self._units.get(dto.entity_id)
        if unit is None:
            unit = self._units[dto.entity_id] = _Unit(dto, travel)
        scale = model.world_scale * size
        self._measure(unit, travel)
        clip_name, t = self._choose(unit, dto, model, base_clip, scale)
        self._turn(unit, dto, clip_name.startswith("attack"))
        self._submit(unit, model, clip_name, t, x, ground_y, z, scale, flash, opacity, selected)

    def draw_corpse(self, ghost, x, ground_y, z, *, size=1.0) -> None:
        """The fall, then a short rest, then the body dissolves."""
        model = self.batch.model(ghost.sprite)
        unit = self._units.get(ghost.entity_id)
        if unit is None:
            unit = self._units[ghost.entity_id] = _Unit(_NO_HISTORY, 0.0)
            unit.yaw = 0.6 if ghost.facing >= 0 else -0.6
        age = self._now - ghost.born_ms
        clip = model.clip("dead")
        opacity = min(1.0, max(0.0, (ghost.life_ms - age) / CORPSE_FADE_MS))
        self._submit(unit, model, "dead", age / (clip.seconds * 1000.0), x, ground_y, z,
                     model.world_scale * size, 0.0, opacity, False)

    def draw_still(self, key, name, x, ground_y, z, *, clip="idle", yaw=0.0) -> None:
        """Someone with no simulation behind them (the herald at the quest post)."""
        model = self.batch.model(name)
        unit = self._units.get(key)
        if unit is None:
            unit = self._units[key] = _Unit(_NO_HISTORY, 0.0)
            unit.yaw = yaw
        self._submit(unit, model, clip, self._clock / model.clip(clip).seconds, x, ground_y, z, model.world_scale,
                     0.0, 1.0, False)

    def _submit(self, unit, model, clip_name, t, x, y, z, scale, flash, opacity, selected) -> None:
        a, b, mix = model.clip(clip_name, clip_name.rstrip("2")).rows(t)
        if clip_name != unit.clip:
            if unit.clip is not None:
                unit.from_row = unit.row
                unit.fade_ms = self._now
                unit.fade_len = STRIKE_FADE_MS if clip_name.startswith("attack") else FADE_MS
            unit.clip = clip_name
        near = a if mix < 0.5 else b
        fade = (self._now - unit.fade_ms) / unit.fade_len
        if fade < 1.0:
            a, b, mix = unit.from_row, near, fade * fade * (3.0 - 2.0 * fade)
        unit.row = near
        unit.frame = self._frame
        unit.ms = self._now
        self.batch.add(model.name, x, y, z, scale, cos(unit.yaw), sin(unit.yaw), a, b, mix, flash, opacity, selected,
                       unit.offset)

    # ---- decisions --------------------------------------------------------------
    def _measure(self, unit, travel) -> None:
        moved, unit.travel = travel - unit.travel, travel
        dt = 0.0 if unit.ms is None else self._now - unit.ms
        if dt <= 0.0:
            return
        if dt > 400.0 or moved < 0.0:       # was hidden, or its motion history restarted
            unit.speed = 0.0
        else:
            unit.speed += (moved * 1000.0 / dt - unit.speed) * (1.0 - exp(-dt / 90.0))
        unit.moving = unit.speed > (RUN_OFF_PX_S if unit.moving else RUN_ON_PX_S)

    def _choose(self, unit, dto, model, base, scale) -> tuple[str, float]:
        trigger = None
        if int(dto.anim_trigger_seq or 0) != unit.trigger:
            unit.trigger = int(dto.anim_trigger_seq or 0)
            trigger = dto.anim_trigger
        swing = self._strike(unit, dto, model, trigger)
        if swing is not None:
            return swing
        if trigger == "hurt":
            unit.hurt_ms = self._now
        if base == "dead":
            return "dead", 1.0
        if unit.moving:
            name = "return" if base == "return" and "return" in model.clips else "walk"
            return name, unit.travel / (model.stride * scale * TILE) + unit.offset
        hurt = model.clips.get("hurt")
        if hurt is not None and self._now - unit.hurt_ms < hurt.seconds * 1000.0:
            return "hurt", (self._now - unit.hurt_ms) / (hurt.seconds * 1000.0)
        name = base if base in model.clips and base not in ("walk", "return") else "idle"
        return name, self._clock / model.clips[name].seconds + unit.offset

    def _strike(self, unit, dto, model, trigger) -> tuple[str, float] | None:
        if "attack" not in model.clips:
            return None
        now = self._now
        if dto.kind == "enemy":
            seq = int(dto.attack_windup_seq or 0)
            landed = self._resolver.landed(dto.entity_id)
            if landed is not None and landed[0] > unit.strike_seq:
                unit.strike_seq, unit.strike_ms = landed[0], min(now, landed[1])
            elif not seq and unit.pending > unit.strike_seq and now >= unit.pending_end:
                unit.strike_seq, unit.strike_ms = unit.pending, unit.pending_end     # swung and missed
            unit.pending, unit.pending_end = seq, float(dto.attack_windup_resolve_ms or 0)
        else:
            seq = int(dto.attack_seq or 0)
            if seq > unit.strike_seq:
                struck = float(dto.last_strike_time_ms)
                unit.strike_ms = min(now, struck) if 0 <= now - struck < 400.0 else now
            elif trigger == "attack":       # a heal or other cast with no attack behind it
                unit.strike_ms = now
            unit.strike_seq = seq
        upcoming = unit.pending if dto.kind == "enemy" else unit.strike_seq + 1
        name, clip, hit, total = self._swing(model, unit.strike_seq)
        after = hit + now - unit.strike_ms
        if now >= unit.strike_ms and after < total:
            return name, after / total
        name, clip, hit, total = self._swing(model, upcoming)
        if dto.kind == "enemy":
            start, end = float(dto.attack_windup_started_ms or 0), unit.pending_end
            if not unit.pending or end <= start:
                return None
            length = end - start
            rate = min(1.0, length / hit)
            snap = SNAP_PART * hit * rate
            left = max(0.0, end - now)
            if left <= snap:
                at = hit - left / rate
            else:
                u = min(1.0, max(0.0, (now - start) / max(1.0, length - snap)))
                at = hit * (1.0 - SNAP_PART) * u * (2.0 - u)
            return name, at / total
        if unit.moving or dto.committed_target_x is None or dto.kind not in ("hero", "guard"):
            return None
        wait = float(dto.attack_cooldown_remaining_ms or 0.0)
        if wait <= 0.0:                     # ready, but nothing in reach yet
            return None
        left = max(0.0, wait - max(0.0, now - self._sim_ms))
        return (name, (hit - left) / total) if left < hit else None

    @staticmethod
    def _swing(model, seq):
        name = "attack2" if seq % 2 and "attack2" in model.clips else "attack"
        clip = model.clips[name]
        total = clip.seconds * 1000.0
        return name, clip, max(1.0, (clip.impact or 0.5) * total), total

    def _turn(self, unit, dto, striking) -> None:
        dx = dy = 0.0
        if dto.committed_target_x is not None and dto.committed_target_y is not None and (striking or not unit.moving):
            dx, dy = dto.committed_target_x - dto.x, dto.committed_target_y - dto.y
        elif striking and (hit := self._resolver.landed(dto.entity_id)) is not None and self._now - hit[1] < 900.0:
            dx, dy = hit[2] - dto.x, hit[3] - dto.y
        elif unit.moving:
            for _ms, sx, sy in dto.own_motion_samples:
                dx, dy = dx + sx, dy + sy
        if dx * dx + dy * dy < 0.25:
            if not unit.aimed:              # never moved yet: stand at an easy angle to the camera
                unit.yaw, unit.aimed = (unit.offset - 0.5) * 1.8, True
            return
        want = atan2(dx, dy)
        if not unit.aimed or unit.ms is None or self._now - unit.ms > 400.0:
            unit.yaw, unit.aimed = want, True
            return
        gap = (want - unit.yaw + pi) % (2.0 * pi) - pi
        unit.yaw += gap * (1.0 - exp(-max(0.0, self._now - unit.ms) / TURN_TAU_MS))


class _NoHistory:
    attack_seq = attack_windup_seq = anim_trigger_seq = 0
    entity_id = "x"


_NO_HISTORY = _NoHistory()
