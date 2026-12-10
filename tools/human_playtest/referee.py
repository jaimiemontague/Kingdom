"""Referee log: privileged sim telemetry for POST-GAME scoring only.

Writes ``<session_dir>/referee.jsonl``. The pilot channel never reads or returns
any of this (no command exposes it) — it exists so a human or a scoring script
can grade the session afterwards (deaths, gold curve, what got selected, how
long the pilot took to find things).

Record kinds (one JSON object per line, flushed per line so a crash keeps it):
    session      header (mode, window, resolution, seed, flags)
    event        every engine event-bus event, scalars only
    selection    selection changes (hero / building / enemy / peasant)
    snapshot     periodic state sample (every 5 sim-seconds + after each command)
    pilot_cmd    each pilot command with its (pilot-visible) result summary
    session_end  final snapshot + exit reason

Read-only by contract: the tap subscribes to ``event_bus.subscribe("*", ...)``
(the bus sandboxes subscriber exceptions) and the samplers only getattr.
"""
from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

_MAX_DEPTH = 3
_MAX_ITEMS = 16
_MAX_KEYS = 32
_MAX_STR = 300
SNAPSHOT_EVERY_SIM_MS = 5000


def scalarize(value, depth: int = 0):
    """Scalar-only copy; live object references become '<ref:Type>'. Never raises."""
    try:
        if value is None or isinstance(value, (bool, int)):
            return value
        if isinstance(value, str):
            return value if len(value) <= _MAX_STR else value[:_MAX_STR] + "..."
        if isinstance(value, float):
            return value if math.isfinite(value) else repr(value)
        if depth >= _MAX_DEPTH:
            return "<depth>"
        if isinstance(value, (list, tuple)):
            out = [scalarize(v, depth + 1) for v in list(value)[:_MAX_ITEMS]]
            if len(value) > _MAX_ITEMS:
                out.append(f"<+{len(value) - _MAX_ITEMS} more>")
            return out
        if isinstance(value, dict):
            out = {}
            for i, (k, v) in enumerate(value.items()):
                if i >= _MAX_KEYS:
                    out["<truncated>"] = True
                    break
                out[str(k)[:64]] = scalarize(v, depth + 1)
            return out
        hid = getattr(value, "hero_id", None)
        if hid is not None:
            return f"<hero:{hid}>"
        return f"<ref:{type(value).__name__}>"
    except Exception:
        return "<unscalarizable>"


def _sim_ms() -> int:
    try:
        from game.sim.timebase import now_ms

        return int(now_ms())
    except Exception:
        return -1


def _hero_summary(h) -> dict:
    return {
        "id": str(getattr(h, "hero_id", "") or ""),
        "name": str(getattr(h, "name", "") or ""),
        "class": str(getattr(h, "hero_class", "") or ""),
        "level": scalarize(getattr(h, "level", None)),
        "hp": scalarize(getattr(h, "hp", None)),
        "max_hp": scalarize(getattr(h, "max_hp", None)),
        "gold": scalarize(getattr(h, "gold", None)),
        "alive": bool(getattr(h, "is_alive", False)),
        "state": str(getattr(getattr(h, "state", None), "name", getattr(h, "state", "")) or ""),
        "x": round(float(getattr(h, "x", 0.0) or 0.0), 1),
        "y": round(float(getattr(h, "y", 0.0) or 0.0), 1),
    }


class RefereeLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a", encoding="utf-8", newline="\n")
        self._lock = threading.Lock()
        self._engine = None
        self._tapped_bus = None
        self._last_selection: tuple | None = None
        self._next_snapshot_ms = 0
        self.events = 0
        self.tap_errors = 0
        self.closed = False

    # -- writing ---------------------------------------------------------------
    def write(self, record: dict) -> None:
        if self.closed:
            return
        try:
            rec = {"wall_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **record}
            line = json.dumps(rec, ensure_ascii=False, allow_nan=False, default=str)
        except Exception as exc:  # never break the game for a log line
            line = json.dumps({"kind": "__referee_error__", "error": repr(exc)[:200]})
        with self._lock:
            try:
                self._fh.write(line + "\n")
                self._fh.flush()
            except Exception:
                pass

    def close(self) -> None:
        with self._lock:
            self.closed = True
            try:
                self._fh.close()
            except Exception:
                pass

    # -- engine attachment -----------------------------------------------------
    def attach(self, engine) -> None:
        self._engine = engine
        self._ensure_tap()

    def _ensure_tap(self) -> None:
        """(Re)subscribe if the engine swapped its event bus (e.g. after Restart)."""
        eng = self._engine
        bus = getattr(eng, "event_bus", None) if eng is not None else None
        if bus is None or bus is self._tapped_bus:
            return
        try:
            bus.subscribe("*", self._on_event)
            self._tapped_bus = bus
            self.write({"kind": "tap", "sim_ms": _sim_ms(), "note": "subscribed to event bus"})
        except Exception as exc:
            self.write({"kind": "__referee_error__", "error": f"subscribe failed: {exc!r}"[:200]})

    def _on_event(self, event) -> None:
        try:
            payload = scalarize(event if isinstance(event, dict) else {"raw": event}, 0)
            rec = {"kind": "event", "sim_ms": _sim_ms(), "tick": self._tick()}
            if isinstance(payload, dict):
                for k, v in payload.items():
                    rec.setdefault(k, v)
            self.write(rec)
            self.events += 1
        except Exception as exc:
            self.tap_errors += 1
            self.write({"kind": "__tap_error__", "error": repr(exc)[:200]})

    def _tick(self) -> int:
        try:
            return int(getattr(self._engine, "_sim_tick_counter", -1))
        except Exception:
            return -1

    # -- per-frame sampling (main thread) --------------------------------------
    def on_frame(self) -> None:
        eng = self._engine
        if eng is None:
            return
        try:
            self._ensure_tap()
            sel = self._selection_key(eng)
            if sel != self._last_selection:
                self._last_selection = sel
                self.write({"kind": "selection", "sim_ms": _sim_ms(), "tick": self._tick(), **self._selection_dict(eng)})
            now = _sim_ms()
            if now >= self._next_snapshot_ms:
                self._next_snapshot_ms = (now // SNAPSHOT_EVERY_SIM_MS + 1) * SNAPSHOT_EVERY_SIM_MS
                self.snapshot("periodic")
        except Exception as exc:
            self.tap_errors += 1
            self.write({"kind": "__referee_error__", "error": repr(exc)[:200]})

    @staticmethod
    def _selection_key(eng) -> tuple:
        h = getattr(eng, "selected_hero", None)
        b = getattr(eng, "selected_building", None)
        e = getattr(eng, "selected_enemy", None)
        p = getattr(eng, "selected_peasant", None)
        return (
            getattr(h, "hero_id", None) if h is not None else None,
            id(b) if b is not None else None,
            id(e) if e is not None else None,
            id(p) if p is not None else None,
        )

    @staticmethod
    def _selection_dict(eng) -> dict:
        h = getattr(eng, "selected_hero", None)
        b = getattr(eng, "selected_building", None)
        e = getattr(eng, "selected_enemy", None)
        p = getattr(eng, "selected_peasant", None)
        return {
            "hero": _hero_summary(h) if h is not None else None,
            "building": (
                {
                    "type": str(getattr(b, "building_type", "") or ""),
                    "hp": scalarize(getattr(b, "hp", None)),
                    "constructed": scalarize(getattr(b, "is_constructed", None)),
                    "grid": [scalarize(getattr(b, "grid_x", None)), scalarize(getattr(b, "grid_y", None))],
                }
                if b is not None
                else None
            ),
            "enemy": (
                {"type": str(getattr(e, "enemy_type", "") or type(e).__name__), "hp": scalarize(getattr(e, "hp", None))}
                if e is not None
                else None
            ),
            "peasant": bool(p is not None),
        }

    def snapshot(self, reason: str) -> None:
        eng = self._engine
        if eng is None:
            return
        try:
            from game.sim.timebase import get_time_multiplier

            heroes = list(getattr(eng, "heroes", []) or [])
            enemies = [e for e in (getattr(eng, "enemies", []) or []) if getattr(e, "is_alive", True)]
            buildings = list(getattr(eng, "buildings", []) or [])
            btypes: dict[str, int] = {}
            for b in buildings:
                k = str(getattr(b, "building_type", "") or "?")
                btypes[k] = btypes.get(k, 0) + 1
            etypes: dict[str, int] = {}
            for e in enemies:
                k = str(getattr(e, "enemy_type", "") or type(e).__name__)
                etypes[k] = etypes.get(k, 0) + 1
            econ = getattr(eng, "economy", None)
            sim = getattr(eng, "sim", None)
            self.write({
                "kind": "snapshot",
                "reason": reason,
                "sim_ms": _sim_ms(),
                "tick": self._tick(),
                "gold": scalarize(getattr(econ, "player_gold", None)),
                "speed_multiplier": float(get_time_multiplier()),
                "engine_paused": bool(getattr(eng, "paused", False)),
                "wave": scalarize(getattr(getattr(sim, "spawner", None), "wave_number", None)),
                "heroes": [_hero_summary(h) for h in heroes[:40]],
                "hero_count_alive": sum(1 for h in heroes if getattr(h, "is_alive", False)),
                "enemies_alive": len(enemies),
                "enemy_types": etypes,
                "buildings": btypes,
                "peasants": len(getattr(eng, "peasants", []) or []),
            })
        except Exception as exc:
            self.tap_errors += 1
            self.write({"kind": "__referee_error__", "error": f"snapshot: {exc!r}"[:200]})

    def pilot_command(self, seq: int, cmd: str, args: dict, ok: bool, summary) -> None:
        self.write({
            "kind": "pilot_cmd",
            "seq": int(seq),
            "sim_ms": _sim_ms(),
            "tick": self._tick(),
            "cmd": cmd,
            "args": scalarize(args, 0),
            "ok": bool(ok),
            "result": scalarize(summary, 0),
        })
