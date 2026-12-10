"""WK170c — realistic idle/movement soak with per-unit telemetry (Agent 06 lane).

Reproduces the owner's live-playtest idle bugs headless under the WK127
standard (35 sim-min, NORMAL, enemies spawning, gold flowing, BasicAI with
llm_brain=None) and logs per-minute, per-unit position / displacement / task
labels plus rolling-window movement-pathology detectors for:

  * heroes (rangers at POIs: arrive<->re-issue oscillation on the POI tile)
  * peasants ("villagers": walk-in-place = walk-clip state with no progress)
  * the tax collector (walk-in-place / incomplete collection rounds)
  * guards (patrol coverage: distinct cells visited per 5-min window)

Usage (PowerShell, repo root):

    # 2 seeds x 35 sim-min, one SIM_SEED-pinned subprocess per seed:
    .venv\\Scripts\\python.exe tools\\playtest_scripts\\wk170c_idle_soak.py --seeds 3,11 --minutes 35 --out-dir tmp\\wk170c\\before

    # Single child run (what the parent spawns):
    .venv\\Scripts\\python.exe tools\\playtest_scripts\\wk170c_idle_soak.py --child --seed 3 --minutes 35 --out tmp\\wk170c\\before\\seed3.jsonl

Determinism: the parent never imports game code; each child pins SIM_SEED +
DETERMINISTIC_SIM before config import (sim-seed harness pitfall). Telemetry
taps are read-only; the only sim writes are the scripted sovereign commands
(hire / bounty) through the real seams (tools.playtest_session.CommandExecutor).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

SUMMARY_MARKER = "WK170C_SUMMARY_JSON="

# Rolling pathology window (ticks @60 Hz) and thresholds (sim px).
WINDOW_TICKS = 180                 # 3 sim-seconds
JITTER_MIN_PATH_PX = 24.0          # moved at least ~0.75 tile in the window...
JITTER_MAX_NET_PX = 10.0           # ...but ended < ~1/3 tile from where it started
STALL_MAX_PATH_PX = 2.0            # walk-clip state but essentially no motion
GUARD_CELL_TILES = 2               # guard coverage cell size (tiles)
POI_NEAR_TILES = 3.0

# Scripted sovereign: a realistic early build — rangers + warriors hired from
# the default-start guilds before the 0:30 wave, more hires as gold flows in,
# explore bounties. Hire verb takes {"guild": "<building_type>"}.
SCRIPT = [
    {"at_sim_min": 0.02, "verb": "hire", "args": {"guild": "ranger_guild"}},
    {"at_sim_min": 0.04, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 0.06, "verb": "hire", "args": {"guild": "ranger_guild"}},
    {"at_sim_min": 0.08, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 0.10, "verb": "hire", "args": {"guild": "ranger_guild"}},
    {"at_sim_min": 0.12, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 0.14, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 1.0, "verb": "hire", "args": {"guild": "ranger_guild"}},
    {"at_sim_min": 2.0, "verb": "bounty", "args": {"reward": 40, "bounty_type": "explore", "target": {"dx_tiles": 12, "dy_tiles": 6}}},
    {"at_sim_min": 3.0, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 5.0, "verb": "hire", "args": {"guild": "ranger_guild"}},
    {"at_sim_min": 8.0, "verb": "bounty", "args": {"reward": 60, "bounty_type": "explore", "target": {"dx_tiles": -14, "dy_tiles": 8}}},
    {"at_sim_min": 10.0, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 14.0, "verb": "hire", "args": {"guild": "ranger_guild"}},
    {"at_sim_min": 20.0, "verb": "bounty", "args": {"reward": 150, "bounty_type": "attack_lair", "target": "nearest_lair"}},
    {"at_sim_min": 24.0, "verb": "hire", "args": {"guild": "warrior_guild"}},
    {"at_sim_min": 30.0, "verb": "bounty", "args": {"reward": 60, "bounty_type": "explore", "target": {"dx_tiles": 0, "dy_tiles": -12}}},
] + [
    # A real sovereign spends idle treasury on heroes (baseline soak left
    # 1.7-2.7k gold unspent at 13 min). Failed hires (no gold / full guild)
    # are logged and harmless.
    {"at_sim_min": 2.5 + 2.0 * i, "verb": "hire",
     "args": {"guild": "ranger_guild" if i % 2 == 0 else "warrior_guild"}}
    for i in range(14)
]


# ---------------------------------------------------------------------------
# Labels (read-only)
# ---------------------------------------------------------------------------

def _enum_name(v) -> str:
    return str(getattr(v, "name", v))


def _hero_task_label(hero) -> str:
    t = getattr(hero, "target", None)
    if t is None:
        return "-"
    if isinstance(t, dict):
        return str(t.get("type", "dict"))
    return "ent:" + type(t).__name__


def _hero_walk(hero) -> bool:
    if getattr(hero, "is_inside_building", False):
        return False
    return _enum_name(getattr(hero, "state", "")) in ("MOVING", "RETREATING")


def _worker_walk(kind: str, unit) -> bool:
    st = _enum_name(getattr(unit, "state", ""))
    if kind == "tax_collector":
        return st in ("MOVING_TO_GUILD", "RETURNING")
    if kind == "peasant":
        if not getattr(unit, "is_alive", True):
            return False
        return st == "MOVING"
    if kind == "guard":
        return st == "MOVING"
    return st == "MOVING"


def _bt(b) -> str:
    if b is None:
        return "-"
    v = getattr(b, "building_type", None)
    return str(getattr(v, "value", v) or type(b).__name__)


# ---------------------------------------------------------------------------
# Per-unit tracker
# ---------------------------------------------------------------------------

class UnitTrack:
    __slots__ = (
        "uid", "kind", "cls", "prev", "prev_step", "min_start", "path_min", "rev_min",
        "walk_ticks", "walk_still_ticks", "state_flips", "label_flips", "prev_state",
        "prev_label", "labels", "states", "win", "jitter_windows", "stall_windows",
        "episodes", "cells_5min", "cells_min", "max_home_dist", "extra",
    )

    def __init__(self, uid: str, kind: str, cls: str):
        self.uid = uid
        self.kind = kind
        self.cls = cls
        self.prev = None
        self.prev_step = None
        self.min_start = None
        self.path_min = 0.0
        self.rev_min = 0
        self.walk_ticks = 0
        self.walk_still_ticks = 0
        self.state_flips = 0
        self.label_flips = 0
        self.prev_state = None
        self.prev_label = None
        self.labels: dict[str, int] = {}
        self.states: dict[str, int] = {}
        self.win: list = []       # (x, y, walk) ring for the rolling window
        self.jitter_windows = 0
        self.stall_windows = 0
        self.episodes: list = []
        self.cells_5min: set = set()
        self.cells_min: set = set()
        self.max_home_dist = 0.0
        self.extra: dict = {}

    def reset_minute(self):
        self.min_start = self.prev
        self.path_min = 0.0
        self.rev_min = 0
        self.walk_ticks = 0
        self.walk_still_ticks = 0
        self.state_flips = 0
        self.label_flips = 0
        self.labels = {}
        self.states = {}
        self.jitter_windows = 0
        self.stall_windows = 0
        self.cells_min = set()
        self.max_home_dist = 0.0
        self.extra = {}


class Telemetry:
    def __init__(self, engine, out_fh, tile: int, tick_hz: int):
        self.engine = engine
        self.out = out_fh
        self.tile = float(tile)
        self.tick_hz = int(tick_hz)
        self.tracks: dict[str, UnitTrack] = {}
        self.totals: dict = {
            "hero_poi_jitter_windows": 0, "hero_jitter_windows": 0,
            "peasant_jitter_windows": 0, "peasant_stall_windows": 0,
            "tc_jitter_windows": 0, "tc_stall_windows": 0,
            "guard_jitter_windows": 0, "guard_stall_windows": 0,
            "hero_poi_arrive_reissue": 0,
        }
        self.episode_log: list = []
        self.tc_prev_state = None
        self.tc_rounds = 0
        self.tc_rounds_min = 0
        self.tc_collect_visits = 0
        self.tc_collect_visits_min = 0
        self.guard_cells_5min: dict[str, set] = {}
        self.guard_windows: list = []
        self._poi_hero_prev: dict[str, tuple] = {}

    # -- unit enumeration ----------------------------------------------------
    def _units(self):
        sim = self.engine.sim
        for h in list(self.engine.heroes):
            if getattr(h, "is_alive", False):
                yield ("hero", str(getattr(h, "hero_id", id(h))), h)
        for p in list(sim.peasants):
            if getattr(p, "is_alive", False):
                yield ("peasant", str(getattr(p, "entity_id", id(p))), p)
        for g in list(sim.guards):
            if getattr(g, "is_alive", False):
                yield ("guard", str(getattr(g, "entity_id", id(g))), g)
        tc = getattr(sim, "tax_collector", None)
        if tc is not None:
            yield ("tax_collector", "tax_collector", tc)

    def _discovered_pois(self):
        out = []
        for poi in getattr(self.engine.sim, "pois", []) or []:
            if not getattr(poi, "is_discovered", False):
                continue
            d = getattr(poi, "poi_def", None)
            size = getattr(d, "size", (1, 1)) if d else (1, 1)
            cx = (poi.grid_x + size[0] / 2.0) * self.tile
            cy = (poi.grid_y + size[1] / 2.0) * self.tile
            out.append((poi, cx, cy, str(getattr(d, "poi_type", "poi"))))
        return out

    def _label(self, kind, u):
        st = _enum_name(getattr(u, "state", ""))
        if kind == "hero":
            lab = f"{st}|{_hero_task_label(u)}"
            if getattr(u, "is_inside_building", False):
                lab += "|inside"
            return st, lab
        if kind == "peasant":
            tb = _bt(getattr(u, "target_building", None))
            lab = f"{st}|tb={tb}|out={int(bool(getattr(u, '_idle_outside', False)))}|in={int(bool(getattr(u, 'is_inside_castle', False)))}"
            return st, lab
        if kind == "tax_collector":
            return st, f"{st}|g={_bt(getattr(u, 'target_guild', None))}"
        if kind == "guard":
            has_t = getattr(u, "target", None) is not None
            return st, f"{st}|t={int(has_t)}|wp={getattr(u, '_patrol_index', '-')}"
        return st, st

    # -- per tick ------------------------------------------------------------
    def sample(self, tick: int, sim_ms: int):
        pois = None
        seen = set()
        for kind, uid, u in self._units():
            seen.add(uid)
            tr = self.tracks.get(uid)
            if tr is None:
                cls = str(getattr(u, "hero_class", "")) if kind == "hero" else type(u).__name__
                tr = UnitTrack(uid, kind, cls)
                self.tracks[uid] = tr
            x, y = float(u.x), float(u.y)
            walk = _hero_walk(u) if kind == "hero" else _worker_walk(kind, u)
            if tr.prev is None:
                tr.prev = (x, y)
                tr.min_start = (x, y)
            px, py = tr.prev
            sx, sy = x - px, y - py
            step = math.hypot(sx, sy)
            # Teleports (enter/exit building, spawn repair) are not walking.
            if step > self.tile * 2:
                step = 0.0
                sx = sy = 0.0
            tr.path_min += step
            if step > 1e-6 and tr.prev_step is not None:
                if sx * tr.prev_step[0] + sy * tr.prev_step[1] < 0:
                    tr.rev_min += 1
            if step > 1e-6:
                tr.prev_step = (sx, sy)
            tr.prev = (x, y)
            if walk:
                tr.walk_ticks += 1
                if step < 1e-6:
                    tr.walk_still_ticks += 1
            st, lab = self._label(kind, u)
            if tr.prev_state is not None and st != tr.prev_state:
                tr.state_flips += 1
            if tr.prev_label is not None and lab != tr.prev_label:
                tr.label_flips += 1
            tr.prev_state = st
            tr.prev_label = lab
            tr.labels[lab] = tr.labels.get(lab, 0) + 1
            tr.states[st] = tr.states.get(st, 0) + 1

            if kind == "guard":
                cell = (int(x // (self.tile * GUARD_CELL_TILES)), int(y // (self.tile * GUARD_CELL_TILES)))
                tr.cells_min.add(cell)
                tr.cells_5min.add(cell)
                hb = getattr(u, "home_building", None)
                if hb is not None:
                    d = math.hypot(x - hb.center_x, y - hb.center_y) / self.tile
                    tr.max_home_dist = max(tr.max_home_dist, d)

            # rolling window
            tr.win.append((x, y, walk, step, lab))
            if len(tr.win) > WINDOW_TICKS:
                tr.win.pop(0)
            if len(tr.win) == WINDOW_TICKS and tick % (WINDOW_TICKS // 2) == 0:
                path = sum(w[3] for w in tr.win)
                net = math.hypot(tr.win[-1][0] - tr.win[0][0], tr.win[-1][1] - tr.win[0][1])
                walk_frac = sum(1 for w in tr.win if w[2]) / float(WINDOW_TICKS)
                labels_in_win = len({w[4] for w in tr.win})
                is_jitter = path >= JITTER_MIN_PATH_PX and net <= JITTER_MAX_NET_PX
                is_stall = walk_frac >= 0.9 and path <= STALL_MAX_PATH_PX
                near_poi = None
                if kind == "hero" and (is_jitter or is_stall):
                    if pois is None:
                        pois = self._discovered_pois()
                    best = None
                    for poi, cx, cy, ptype in pois:
                        d = math.hypot(x - cx, y - cy) / self.tile
                        if d <= POI_NEAR_TILES and (best is None or d < best[0]):
                            best = (d, ptype, int(poi.grid_x), int(poi.grid_y))
                    near_poi = best
                if is_jitter:
                    tr.jitter_windows += 1
                    key = {"hero": "hero_jitter_windows", "peasant": "peasant_jitter_windows",
                           "tax_collector": "tc_jitter_windows", "guard": "guard_jitter_windows"}[kind]
                    self.totals[key] += 1
                    if near_poi is not None:
                        self.totals["hero_poi_jitter_windows"] += 1
                if is_stall:
                    tr.stall_windows += 1
                    key = {"hero": None, "peasant": "peasant_stall_windows",
                           "tax_collector": "tc_stall_windows", "guard": "guard_stall_windows"}[kind]
                    if key:
                        self.totals[key] += 1
                if (is_jitter or is_stall) and len(self.episode_log) < 4000:
                    ep = {
                        "sim_s": round(sim_ms / 1000.0, 1), "uid": uid, "kind": kind, "cls": tr.cls,
                        "type": "jitter" if is_jitter else "stall",
                        "x": round(x, 1), "y": round(y, 1),
                        "tile": [int(x // self.tile), int(y // self.tile)],
                        "path_px": round(path, 1), "net_px": round(net, 1),
                        "walk_frac": round(walk_frac, 2), "labels_in_window": labels_in_win,
                        "label": lab,
                    }
                    if near_poi is not None:
                        ep["near_poi"] = {"d_tiles": round(near_poi[0], 2), "type": near_poi[1],
                                          "grid": [near_poi[2], near_poi[3]]}
                    if kind == "hero":
                        ep["ambient"] = self._ambient(u)
                    if kind in ("peasant", "tax_collector", "guard"):
                        tp = getattr(u, "target_position", None)
                        ep["target_position"] = [round(float(v), 1) for v in tp] if tp else None
                        ep["path_len"] = len(getattr(u, "path", []) or [])
                    self.episode_log.append(ep)

        # tax collector rounds
        tc = getattr(self.engine.sim, "tax_collector", None)
        if tc is not None:
            st = _enum_name(tc.state)
            if self.tc_prev_state == "COLLECTING" and st != "COLLECTING":
                self.tc_collect_visits += 1
                self.tc_collect_visits_min += 1
            if self.tc_prev_state == "RETURNING" and st != "RETURNING":
                self.tc_rounds += 1
                self.tc_rounds_min += 1
            self.tc_prev_state = st

    def _ambient(self, hero):
        try:
            from ai.behaviors import daily_life
            mem = daily_life._AMBIENT_MEMORY.get(daily_life._hero_key(hero))
            if not mem:
                return None
            return {
                "motive": str(mem.get("active_motive", "") or ""),
                "target": str(mem.get("active_target_key", "") or ""),
                "linger_until_ms": int(mem.get("linger_until_ms", 0) or 0),
                "dwell_motive": str(mem.get("dwell_motive", "") or ""),
                "visit_count": int(mem.get("visit_count", 0) or 0),
            }
        except Exception:
            return None

    # -- per minute ----------------------------------------------------------
    def emit_minute(self, minute: int, sim_ms: int):
        econ = self.engine.economy
        enemies = [e for e in self.engine.enemies if getattr(e, "is_alive", False)]
        rows = []
        for uid, tr in self.tracks.items():
            if tr.min_start is None or tr.prev is None or not tr.labels:
                continue  # never sampled, or dead/despawned (no ticks this minute)
            net = math.hypot(tr.prev[0] - tr.min_start[0], tr.prev[1] - tr.min_start[1])
            top = sorted(tr.labels.items(), key=lambda kv: -kv[1])[:3]
            row = {
                "uid": uid, "kind": tr.kind, "cls": tr.cls,
                "x": round(tr.prev[0], 1), "y": round(tr.prev[1], 1),
                "tile": [int(tr.prev[0] // self.tile), int(tr.prev[1] // self.tile)],
                "net_px": round(net, 1), "path_px": round(tr.path_min, 1),
                "reversals": tr.rev_min, "walk_ticks": tr.walk_ticks,
                "walk_still_ticks": tr.walk_still_ticks,
                "state_flips": tr.state_flips, "label_flips": tr.label_flips,
                "jitter_windows": tr.jitter_windows, "stall_windows": tr.stall_windows,
                "top_labels": top,
            }
            if tr.kind == "guard":
                row["cells_min"] = len(tr.cells_min)
                row["max_home_dist_tiles"] = round(tr.max_home_dist, 1)
            rows.append(row)
        tc = getattr(self.engine.sim, "tax_collector", None)
        rec = {
            "kind": "minute", "minute": minute, "sim_ms": sim_ms,
            "gold": int(econ.player_gold),
            "tax_total": int(getattr(econ, "total_tax_collected", 0) or 0),
            "enemies_alive": len(enemies),
            "heroes_alive": sum(1 for h in self.engine.heroes if getattr(h, "is_alive", False)),
            "pois_discovered": sum(1 for p in getattr(self.engine.sim, "pois", []) or [] if getattr(p, "is_discovered", False)),
            "tc": {
                "rounds_min": self.tc_rounds_min, "visits_min": self.tc_collect_visits_min,
                "rounds_total": self.tc_rounds, "visits_total": self.tc_collect_visits,
                "total_collected": int(getattr(tc, "total_collected", 0) or 0) if tc else 0,
            },
            "units": rows,
        }
        self.out.write(json.dumps(rec) + "\n")
        self.tc_rounds_min = 0
        self.tc_collect_visits_min = 0
        if minute % 5 == 0:
            gw = {}
            for uid, tr in self.tracks.items():
                if tr.kind == "guard":
                    gw[uid] = len(tr.cells_5min)
                    tr.cells_5min = set()
            self.guard_windows.append({"minute": minute, "cells_per_guard": gw})
            self.out.write(json.dumps({"kind": "guard_window", "minute": minute, "cells_per_guard": gw}) + "\n")
        for tr in self.tracks.values():
            tr.reset_minute()


# ---------------------------------------------------------------------------
# Child session
# ---------------------------------------------------------------------------

def install_module_overlay(overlay_dir: str) -> list[str]:
    """A/B support: serve selected repo modules from ``overlay_dir`` instead.

    Every ``*.py`` under ``overlay_dir`` (mirroring repo-relative paths, e.g.
    ``game/entities/guard.py``) replaces the same-named module at import time.
    Used to run a "before" variant (pre-fix sources from ``git show HEAD:...``)
    against the SAME working tree as the "after" variant, so concurrent edits
    elsewhere in a shared worktree are identical in both arms. Must run before
    any game import.
    """
    import importlib.abc
    import importlib.util

    mapping = {}
    root = os.path.abspath(overlay_dir)
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            if fn.endswith(".py"):
                rel = os.path.relpath(os.path.join(dirpath, fn), root)
                mod = rel[:-3].replace(os.sep, ".").replace("/", ".")
                mapping[mod] = os.path.join(dirpath, fn)

    class _OverlayFinder(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            src = mapping.get(fullname)
            if src is None:
                return None
            return importlib.util.spec_from_file_location(fullname, src)

    sys.meta_path.insert(0, _OverlayFinder())
    return sorted(mapping)


def run_child(args) -> int:
    t0 = time.perf_counter()
    seed = int(args.seed)
    if os.environ.get("SIM_SEED") != str(seed) or os.environ.get("DETERMINISTIC_SIM") != "1":
        raise SystemExit("[wk170c] child requires SIM_SEED/DETERMINISTIC_SIM pinned in env before import")
    overlaid = install_module_overlay(args.overlay) if getattr(args, "overlay", None) else []

    import config
    import ai.basic_ai as basic_ai
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.sim.determinism import set_sim_seed
    from game.sim.timebase import now_ms
    from game.systems.difficulty import DifficultyLevel
    from tools.playtest_session import CommandExecutor, JsonlWriter, ScriptScheduler

    assert int(config.SIM_SEED) == seed

    set_sim_seed(seed)
    basic_ai._AI_RNG.seed(seed)
    engine = GameEngine(headless=True)
    engine.ai_controller = BasicAI(llm_brain=None)
    engine.ai_controller._ai_rng.seed(seed)
    set_sim_seed(seed)
    assert engine.sim.difficulty_system.set_difficulty(DifficultyLevel.NORMAL)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    cmd_writer = JsonlWriter(os.path.splitext(args.out)[0] + "_commands.jsonl")
    tick_box = {"tick": 0}
    executor = CommandExecutor(engine, cmd_writer, now_ms, lambda: tick_box["tick"])
    orig_hire = executor._do_hire

    def _hire(a: dict) -> dict:
        want = a.get("guild")
        if want:
            g = next((b for b in engine.buildings if _bt(b) == want and getattr(b, "is_constructed", True)), None)
            engine.selected_building = g
        try:
            return orig_hire(a)
        finally:
            engine.selected_building = None

    executor._do_hire = _hire
    scheduler = ScriptScheduler(SCRIPT)

    # Optional harness-only survival floor (instance patch, no production edit):
    # a hit that would destroy the castle leaves it at 1 HP instead, so a
    # losing seed keeps simulating enemies + economy for the full window.
    # Counted and reported; off by default.
    floor_saves = {"n": 0}
    if getattr(args, "castle_floor", False):
        castle = next((b for b in engine.buildings if _bt(b) == "castle"), None)
        if castle is not None:
            _orig_td = castle.take_damage

            def _floored(amount, *a, **k):
                if castle.hp - amount < 1:
                    floor_saves["n"] += 1
                    amount = max(0, castle.hp - 1)
                return _orig_td(amount, *a, **k)

            castle.take_damage = _floored

    tick_hz = int(config.SIM_TICK_HZ)
    dt = 1.0 / float(tick_hz)
    ticks_per_min = tick_hz * 60
    total = int(round(float(args.minutes) * ticks_per_min))
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "session", "seed": seed, "minutes": float(args.minutes),
                             "difficulty": "normal", "script": "wk170c_inline",
                             "overlay_modules": overlaid}) + "\n")
        tel = Telemetry(engine, fh, int(config.TILE_SIZE), tick_hz)
        end = "completed"
        done = 0
        for tick in range(1, total + 1):
            tick_box["tick"] = tick
            for cmd in scheduler.due(int(now_ms())):
                executor.execute(cmd)
            engine.update(dt)
            done = tick
            tel.sample(tick, int(now_ms()))
            if tick % ticks_per_min == 0:
                tel.emit_minute(tick // ticks_per_min, int(now_ms()))
            if getattr(engine, "paused", False) or getattr(engine, "_castle_loss_handled", False):
                end = "castle_destroyed"
                break
        for ep in tel.episode_log:
            fh.write(json.dumps({"rec": "episode", **ep}) + "\n")
        summary = {
            "seed": seed, "end": end, "minutes_done": round(done / float(ticks_per_min), 2),
            "totals": tel.totals, "tc_rounds": tel.tc_rounds, "tc_visits": tel.tc_collect_visits,
            "tax_total": int(getattr(engine.economy, "total_tax_collected", 0) or 0),
            "guard_windows": tel.guard_windows,
            "commands_ok": executor.ok, "commands_failed": executor.failed,
            "castle_floor": bool(getattr(args, "castle_floor", False)),
            "castle_floor_saves": floor_saves["n"],
            "wall_s": round(time.perf_counter() - t0, 1),
        }
        fh.write(json.dumps({"kind": "summary", **summary}) + "\n")
    cmd_writer.close()
    print(SUMMARY_MARKER + json.dumps(summary))
    return 0


def _child_env(seed: int) -> dict:
    env = dict(os.environ)
    env.update({
        "SIM_SEED": str(int(seed)), "DETERMINISTIC_SIM": "1",
        "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy",
        "LLM_PROVIDER": "mock", "PYTHON_DOTENV_DISABLED": "1",
    })
    for k in ("KINGDOM_DEV_MODE", "KINGDOM_PLAYTEST_START", "KINGDOM_FAST_DT_SCALING", "SIM_TICK_HZ"):
        env.pop(k, None)
    for k in [k for k in env if k.endswith("_API_KEY")]:
        env.pop(k, None)
    return env


def run_parent(args) -> int:
    seeds = [int(s) for s in str(args.seeds).split(",") if s.strip()]
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    procs = []
    for s in seeds:
        out = os.path.join(out_dir, f"seed{s}.jsonl")
        argv = [sys.executable, os.path.abspath(__file__), "--child", "--seed", str(s),
                "--minutes", str(args.minutes), "--out", out]
        if args.castle_floor:
            argv.append("--castle-floor")
        if args.overlay:
            argv += ["--overlay", os.path.abspath(args.overlay)]
        log = open(os.path.join(out_dir, f"seed{s}_child.log"), "w", encoding="utf-8")
        procs.append((s, subprocess.Popen(argv, env=_child_env(s), cwd=_REPO_ROOT,
                                          stdout=subprocess.PIPE, stderr=log, text=True), log))
    results = {}
    rc = 0
    for s, p, log in procs:
        out, _ = p.communicate()
        log.close()
        summ = None
        for line in (out or "").splitlines():
            if line.startswith(SUMMARY_MARKER):
                summ = json.loads(line[len(SUMMARY_MARKER):])
        results[s] = {"returncode": p.returncode, "summary": summ}
        if p.returncode != 0 or summ is None:
            rc = 1
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
    print(json.dumps(results, indent=2))
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--child", action="store_true")
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--seeds", default="3,11")
    ap.add_argument("--minutes", type=float, default=35.0)
    ap.add_argument("--out", default=os.path.join("tmp", "wk170c", "seed.jsonl"))
    ap.add_argument("--out-dir", default=os.path.join("tmp", "wk170c", "run"))
    ap.add_argument("--castle-floor", action="store_true",
                    help="harness-only: castle cannot drop below 1 HP (counted)")
    ap.add_argument("--overlay", default=None,
                    help="dir of repo-relative .py files served instead of the tree's (A/B 'before' arm)")
    args = ap.parse_args(argv)
    return run_child(args) if args.child else run_parent(args)


if __name__ == "__main__":
    sys.exit(main())
