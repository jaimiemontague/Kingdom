"""Bounded presentation copies of combat feedback; never authoritative state."""
from __future__ import annotations

from collections import deque
from itertools import count
from math import isfinite
from types import MappingProxyType

from game.sim.snapshot import PresentationEvent

_SESSION_IDS = count(1)
PRESENTATION_EVENT_CAPACITY = 512
_EVENT_TYPES = frozenset({
    "hero_attack", "hero_attack_lair", "enemy_attack_landed", "hero_heal",
    "enemy_killed", "enemy_died", "hero_died", "building_destroyed",
    "castle_destroyed", "lair_cleared", "ranged_projectile", "projectile_impact",
    "boss_encounter_started", "boss_phase_changed", "boss_ability_telegraphed",
    "boss_ability_resolved", "boss_defeated",
    # WK161 (W9): real motive switches -> pooled overhead barks (render-only).
    "motive_changed",
})
_FIELDS = frozenset({
    "attacker", "attacker_id", "target", "target_id", "target_kind", "attack_seq",
    "damage", "applied_damage", "crit", "is_ranged", "enemy_type", "enemy",
    "x", "y", "from_x", "from_y", "to_x", "to_y", "layer", "amount",
    "applied_heal", "healer_id", "hero", "hero_id", "enemy_id", "name",
    "hero_class", "facing", "size", "is_inside_building", "killer_type",
    "gold", "gold_split", "xp", "enemy_name", "building_id", "building_type",
    "w", "h", "projectile_id", "projectile_kind", "color", "size_px",
    "boss_id", "boss_type", "ability_id", "ability_name", "current_phase",
    "previous_phase", "current_phase_title", "telegraph_ms", "resolve_at_ms",
    "shape", "range_tiles", "angle_degrees", "origin_position", "target_position",
    "direction", "position", "target_hero_id", "target_hero_name", "warning_event",
    "impact_event", "detail", "status", "hit_count", "hit_hero_ids",
    "killed_hero_ids", "spawned_count", "spawned_enemy_ids", "lair_type",
    # WK161 motive_changed payload (plain strings; hero_id/hero/x/y/layer above).
    "motive", "from_motive", "phase", "phrase", "bark", "partner", "partner_id",
})
_INVALID = object()


def _freeze(value, depth=0):
    if value is None or type(value) in (bool, int):
        return value
    if isinstance(value, str):
        return str(value)[:512]
    if type(value) is float:
        return value if isfinite(value) else _INVALID
    if isinstance(value, (tuple, list)) and depth < 3:
        values = tuple(_freeze(item, depth + 1) for item in value[:128])
        return values if all(item is not _INVALID for item in values) else _INVALID
    return _INVALID


def _visible_at_emit(world, event):
    point = None
    for x_key, y_key in (("x", "y"), ("from_x", "from_y"), ("to_x", "to_y")):
        if x_key in event and y_key in event:
            point = (event[x_key], event[y_key])
            break
    if point is None:
        point = event.get("origin_position", event.get("position"))
    try:
        x, y = float(point[0]), float(point[1])
        return isfinite(x) and isfinite(y) and bool(world.is_tile_visible_at(x, y))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        return False


class CombatPresentationBridge:
    """Read-only ring snapshots survive repeated frame builds and skipped renders."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.session_id = next(_SESSION_IDS)
        self._events = deque(maxlen=PRESENTATION_EVENT_CAPACITY)
        self._cached_events = ()
        self._cache_dirty = False
        self._sequence = 0
        # Retention evictions include already-consumed history. Consumers detect
        # actual missed deliveries from their sequence gap, not this count alone.
        self.retention_evictions = 0
        self._render_time_ms = 0.0

    def capture(self, event, world, *, now_ms=0):
        event_type = event.get("type")
        if event_type not in _EVENT_TYPES:
            return
        payload = {}
        for key in _FIELDS.intersection(event):
            value = _freeze(event[key])
            if value is not _INVALID:
                payload[key] = value
        payload.setdefault("layer", 0)
        try:
            at_ms = int(event.get("time_ms", now_ms))
        except (TypeError, ValueError, OverflowError):
            at_ms = int(now_ms)
        self._sequence += 1
        if len(self._events) == PRESENTATION_EVENT_CAPACITY:
            self.retention_evictions += 1
        self._events.append(PresentationEvent(
            seq=self._sequence, type=str(event_type), time_ms=max(0, at_ms),
            visible_at_emit=_visible_at_emit(world, event),
            payload=MappingProxyType(payload),
        ))
        self._cache_dirty = True

    def snapshot(self):
        if self._cache_dirty:
            self._cached_events = tuple(self._events)
            self._cache_dirty = False
        return self._cached_events

    def render_time_ms(self, sim_time_ms, blend, step_seconds, *, frozen):
        # A defeat can arrive after the last rendered frame: include the last
        # completed sim tick even while frozen, without advancing the accumulator.
        candidate = float(sim_time_ms)
        if not frozen:
            candidate += max(0.0, min(1.0, float(blend))) * max(0.0, float(step_seconds)) * 1000.0
        self._render_time_ms = max(self._render_time_ms, candidate)
        return self._render_time_ms
