"""WK161 (W9 "Heroes You Believe") — pooled overhead motive barks.

Producer -> renderer path (render-only; never reads live sim entities):

    ai.behaviors.daily_life  --motive_changed-->  EventBus
    -> CombatPresentationBridge (bounded, frozen PresentationEvent ring)
    -> PresentationFrameState.presentation_events
    -> InstancedUnitLabelPool.sync(...)  -> HeroBarkLayer (this module)

``motive_changed`` is emitted only on REAL motive switches (holds never
re-emit), so a bark is a short shout that the hero changed its mind:
"Off to the Inn!", "To the Old Shrine!", "Shares a drink with Aldric".

Budget / safety contract (graphics lane):

* BOUNDED: at most ``KINGDOM_BARK_POOL`` (default 8) Text nodes, created
  lazily, never destroyed or grown past the cap (C1-leak compliant — the same
  stash/reuse pattern as ``InstancedUnitLabelPool``); the per-hero latest-bark
  table is capped too. No Text creation per frame once warm.
* WHO: the selected hero plus the nearest few on-screen heroes
  (``KINGDOM_BARK_NEARBY``, default 5) — the label pool's nearest-first order.
* TTL: ~4 s of render time (``KINGDOM_BARK_TTL_MS``). Render time is
  sim-derived, so a paused game freezes barks in place; FAST speed shortens
  their wall-clock life proportionally.
* ZOOM LOD: non-selected barks follow the name-label LOD (on >= 0.8, off <
  0.7 zoom ratio); the selected hero's bark survives down to 0.45 and is
  hidden at max zoom-out (ZOOM_MIN 0.3).
* RESTART: a new presentation session id (or a sequence regression) clears
  every bark and releases every node.
* Heroes absent from the label sources (inside a building, other layer,
  off-screen, dead) simply show nothing; their bark expires on its TTL.
"""
from __future__ import annotations

import os
from types import MappingProxyType
from typing import Any, Callable, Mapping, Sequence

BARK_EVENT_TYPE = "motive_changed"
_TABLE_CAP = 64
_MAX_BARK_CHARS = 48
_FADE_MS = 700.0
_SELECTED_FLOOR = 0.45
# Above the name label: one text line (~0.25 * scale_y at scale 10) + air.
_BARK_Y_ABOVE_NAME = 0.30
_BARK_SCALE = 9.0


def _env_int(name: str, default: int) -> int:
    try:
        raw = os.environ.get(name, "")
        return int(raw) if str(raw).strip() else int(default)
    except Exception:
        return int(default)


def _env_float(name: str, default: float) -> float:
    try:
        raw = os.environ.get(name, "")
        return float(raw) if str(raw).strip() else float(default)
    except Exception:
        return float(default)


def bark_colors():
    """(normal, social, faded) colors — resolved lazily (ursina import)."""
    from ursina import color

    return (
        color.rgba(1.0, 0.93, 0.72, 1.0),
        color.rgba(0.78, 1.0, 0.80, 1.0),
        color.rgba(1.0, 0.93, 0.72, 0.45),
    )


class HeroBarkLayer:
    """Bounded pool of overhead bark Text nodes keyed by hero id."""

    def __init__(
        self,
        *,
        max_barks: int | None = None,
        ttl_ms: float | None = None,
        nearby: int | None = None,
        text_factory: Callable[[], Any] | None = None,
        colors: tuple | None = None,
    ) -> None:
        self._max = max(1, int(max_barks if max_barks is not None else _env_int("KINGDOM_BARK_POOL", 8)))
        self._ttl = float(ttl_ms if ttl_ms is not None else _env_float("KINGDOM_BARK_TTL_MS", 4000.0))
        self._nearby = max(0, int(nearby if nearby is not None else _env_int("KINGDOM_BARK_NEARBY", 5)))
        self._text_factory = text_factory
        self._colors = colors
        self._lod_on = _env_float("KINGDOM_LABEL_ZOOM_LOD_ON", 0.8)
        self._lod_off = min(_env_float("KINGDOM_LABEL_ZOOM_LOD_OFF", 0.7), self._lod_on)
        self._lod_visible = False
        # hero_id -> (text, born_ms, seq, social)
        self._latest: dict[str, tuple[str, float, int, bool]] = {}
        self._last_seq = 0
        self._session: Any = None
        self._assigned: dict[str, Any] = {}
        self._free: list[Any] = []
        self._created_total = 0
        self._desired: dict[str, tuple] = {}
        self._stale: list[str] = []
        self._vec3: Any = None
        self.ingested_total = 0
        self.shown_total = 0

    # -- introspection ---------------------------------------------------
    @property
    def pool_entity_count(self) -> int:
        return self._created_total

    @property
    def active_bark_count(self) -> int:
        return len(self._assigned)

    def active_barks(self) -> dict[str, str]:
        """hero_id -> bark text currently displayed (tests / capture probes)."""
        return {hid: str(getattr(lbl, "text", "")) for hid, lbl in self._assigned.items()}

    # -- feed ----------------------------------------------------------------
    def _reset_session(self, session_id: Any) -> None:
        self._session = session_id
        self._latest.clear()
        self._last_seq = 0
        self._release_all()

    def ingest(self, events: Sequence | None, session_id: Any = None) -> None:
        """Consume new ``motive_changed`` presentation events (by sequence)."""
        if session_id != self._session:
            self._reset_session(session_id)
        if not events:
            return
        # The bridge ring is seq-ascending; walk back to the first unseen event
        # so a full 512-event ring costs only the new tail per frame.
        start = len(events)
        while start > 0 and int(getattr(events[start - 1], "seq", 0)) > self._last_seq:
            start -= 1
        if start == len(events):
            if events and int(getattr(events[-1], "seq", 0)) < self._last_seq:
                # Sequence regression without a session change: a fresh bridge.
                self._reset_session(session_id)
                start = 0
            else:
                return
        for idx in range(start, len(events)):
            event = events[idx]
            seq = int(getattr(event, "seq", 0))
            if seq <= self._last_seq:
                continue
            self._last_seq = seq
            if getattr(event, "type", None) != BARK_EVENT_TYPE:
                continue
            payload = getattr(event, "payload", None) or {}
            text = str(payload.get("bark", "") or "").strip()
            hero_id = str(payload.get("hero_id", "") or "")
            if not text or not hero_id:
                continue
            if len(text) > _MAX_BARK_CHARS:
                text = text[: _MAX_BARK_CHARS - 1].rstrip() + "…"
            social = bool(str(payload.get("partner", "") or ""))
            self._latest[hero_id] = (text, float(getattr(event, "time_ms", 0.0)), seq, social)
            self.ingested_total += 1
        if len(self._latest) > _TABLE_CAP:
            for hid, _entry in sorted(self._latest.items(), key=lambda kv: kv[1][2])[: len(self._latest) - _TABLE_CAP]:
                self._latest.pop(hid, None)

    # -- per-frame layout ----------------------------------------------------
    def _lod(self, zoom_ratio: float) -> bool:
        if self._lod_visible:
            if zoom_ratio < self._lod_off:
                self._lod_visible = False
        elif zoom_ratio >= self._lod_on:
            self._lod_visible = True
        return self._lod_visible

    def _new_text(self):
        if self._created_total >= self._max or self._text_factory is None:
            return None
        node = self._text_factory()
        if node is not None:
            self._created_total += 1
        return node

    def _release(self, hero_id: str) -> None:
        node = self._assigned.pop(hero_id, None)
        if node is None:
            return
        if getattr(node, "_enabled", True):
            node.enabled = False
        self._free.append(node)

    def _release_all(self) -> None:
        for hid in list(self._assigned):
            self._release(hid)

    def sync(
        self,
        ordered_sources: Sequence,
        *,
        render_time_ms: float,
        zoom_ratio: float,
        selected_id: str | None,
        up: tuple[float, float, float] = (0.0, 1.0, 0.0),
        reserve: Callable[..., bool] | None = None,
        hero_spec: Any = None,
        head_lifts: Mapping[str, float] = MappingProxyType({}),
    ) -> None:
        """Place barks for this frame over the nearest-first label sources."""
        now = float(render_time_ms)
        stale = self._stale
        stale.clear()
        for hid, (_text, born, _seq, _social) in self._latest.items():
            if now - born >= self._ttl or born - now > self._ttl:
                stale.append(hid)
        for hid in stale:
            self._latest.pop(hid, None)
        desired = self._desired
        desired.clear()
        if self._latest and ordered_sources:
            lod = self._lod(float(zoom_ratio))
            scale_y = float(getattr(hero_spec, "scale_y", 1.0) or 1.0)
            label_y = float(getattr(hero_spec, "label_y", 0.58) or 0.58)
            budget_nearby = self._nearby
            for kind, dto, pos in ordered_sources:
                if len(desired) >= self._max:
                    break
                if kind != "hero":
                    continue
                hid = str(getattr(dto, "entity_id", "") or "")
                entry = self._latest.get(hid)
                if entry is None:
                    continue
                selected = selected_id is not None and hid == selected_id
                if selected:
                    if float(zoom_ratio) < _SELECTED_FLOOR:
                        continue
                else:
                    if not lod or budget_nearby <= 0:
                        continue
                    budget_nearby -= 1
                text, born, _seq, social = entry
                emphasis = min(2.5, max(1.15, 1.0 / max(0.3, float(zoom_ratio)))) if selected else 1.0
                scale = _BARK_SCALE * scale_y * emphasis
                y_off = (label_y + _BARK_Y_ABOVE_NAME) * scale_y + (0.24 if selected else 0.0) + head_lifts.get(hid, 0.0)
                if not selected and reserve is not None and not reserve(text, scale, pos, y_off, up):
                    continue
                fading = (self._ttl - (now - born)) <= _FADE_MS
                desired[hid] = (text, scale, pos, y_off, social, fading)
        else:
            # Keep LOD hysteresis honest even on empty frames.
            self._lod(float(zoom_ratio))
        for hid in [h for h in self._assigned if h not in desired]:
            self._release(hid)
        if not desired:
            return
        vec3 = self._vec3
        if vec3 is None:
            try:
                from ursina import Vec3 as vec3
            except Exception:
                vec3 = tuple
            self._vec3 = vec3
        colors = self._colors
        if colors is None:
            try:
                colors = self._colors = bark_colors()
            except Exception:
                colors = self._colors = (None, None, None)
        for hid, (text, scale, pos, y_off, social, fading) in desired.items():
            node = self._assigned.get(hid)
            if node is None:
                node = self._free.pop() if self._free else self._new_text()
                if node is None:
                    continue  # pool exhausted: farthest barks skipped
                self._assigned[hid] = node
                self.shown_total += 1
            if not getattr(node, "_enabled", True):
                node.enabled = True
            if getattr(node, "text", None) != text:
                node.text = text
            clr = colors[2] if fading else (colors[1] if social else colors[0])
            if clr is not None and getattr(node, "_ks_bark_color", None) is not clr:
                node.color = clr
                node._ks_bark_color = clr
            if getattr(node, "_ks_bark_scale", None) != scale:
                node.scale = scale
                node._ks_bark_scale = scale
            x = pos[0] + up[0] * y_off
            y = pos[1] + up[1] * y_off
            z = pos[2] + up[2] * y_off
            node.world_position = vec3((x, y, z)) if vec3 is tuple else vec3(x, y, z)

    def destroy(self) -> None:
        try:
            import ursina as _u
        except Exception:
            _u = None
        for node in list(self._assigned.values()) + list(self._free):
            try:
                if _u is not None:
                    _u.destroy(node)
            except Exception:
                pass
        self._assigned.clear()
        self._free.clear()
        self._latest.clear()
        self._created_total = 0
