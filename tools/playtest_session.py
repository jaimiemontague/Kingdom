"""WK164 Playtest Lab — headless scripted-sovereign session runner (Agent 12).

Runs a full N-sim-minute Kingdom session headless with a declarative sovereign
script, taps EVERY event-bus event plus per-minute telemetry into one JSONL
timeline, and prints a final ``PLAYTEST_SUMMARY_JSON={...}`` marker line.
Companion report compiler: ``tools/playtest_report.py``.

Usage (PowerShell, repo root):

    # One 35-sim-min quest-focused session, seed 3 (auto re-execs itself in a
    # SIM_SEED-pinned subprocess — one engine per process, always):
    .venv\\Scripts\\python.exe tools\\playtest_session.py --seed 3 --minutes 35 --script quest_focused --out .cursor\\plans\\evidence\\wk164_playtest\\s3\\timeline.jsonl

    # 10-seed x 35-min acceptance matrix (sequential subprocesses + reports):
    .venv\\Scripts\\python.exe tools\\playtest_session.py --matrix "3,11,23,37,41,53,67,71,83,97" --minutes 35 --script quest_focused --out-root .cursor\\plans\\evidence\\wk164_playtest\\matrix_quest

    # Determinism proof (same seed twice -> identical fingerprint):
    .venv\\Scripts\\python.exe tools\\playtest_session.py --seed 7 --minutes 2 --script passive_baseline --fingerprint --out tmp\\fp_a.jsonl

    # Long-horizon canary (10 sim-min, 1 seed, report + detector readout; the
    # qa_smoke `--playtest-smoke` stage shells to this once the PM promotes it):
    .venv\\Scripts\\python.exe tools\\playtest_session.py --smoke

Timeline record kinds (one JSON object per line, each stamped sim_ms + tick):
    {"kind":"session", ...}   header: seed/script/config snapshot
    {"kind":"event",   ...}   every bus event (scalars only; live refs scrubbed)
    {"kind":"command", ...}   each scripted sovereign action w/ result + preconditions
    {"kind":"minute",  ...}   per-sim-minute telemetry row (WK127 idle-bug standard)
    {"kind":"session_end", ...}

Determinism / non-invasiveness contract (wk164 handoff + harness inventory):
    * SIM_SEED + DETERMINISTIC_SIM pinned in the child env BEFORE config import;
      exactly one GameEngine per process (module nav/path caches make in-process
      reruns diverge). The CLI refuses to run a session in an unpinned process
      and re-execs itself instead.
    * BasicAI(llm_brain=None); LLM_PROVIDER=mock + *_API_KEY stripped in child.
    * Read-only taps; no wall-clock reads inside the loop; the only sim writes
      are the scripted sovereign actions themselves (the real player seams).
    * Event tap is bulletproof: the bus swallows subscriber exceptions, so any
      internal tap error increments ``tap_errors`` and the session FAILS LOUD
      (exit 3) instead of yielding a silently thin timeline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
import traceback

# Headless-friendly defaults; harmless for the parent/matrix process, required
# for the child before any game import (all game imports below are lazy).
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

SUMMARY_MARKER = "PLAYTEST_SUMMARY_JSON="
SCRIPTS_DIR = os.path.join(_REPO_ROOT, "tools", "playtest_scripts")

# Telemetry constants (wk127 idle-bug standard + handoff spec).
NEAR_ANCHOR_TILES = 6          # "near-anchor" radius for the idle-share detector
PRESSURE_RADIUS_TILES = 20     # enemies within N tiles of the castle = pressure
_MAX_DEPTH = 3                 # scalarizer recursion cap
_MAX_ITEMS = 16                # scalarizer list cap
_MAX_KEYS = 32                 # scalarizer dict-key cap
_MAX_STR = 400                 # scalarizer string cap

VERBS = ("hire", "build", "bounty", "quest", "chain", "gold")

DEFAULT_MATRIX_SEEDS = "3,11,23,37,41,53,67,71,83,97"


# ---------------------------------------------------------------------------
# Scalar-only event copier (pitfall 10 / roadmap QA item 4)
# ---------------------------------------------------------------------------

def scalarize(value, depth: int = 0):
    """Copy ``value`` keeping scalars only; live object refs become '<ref:T>'.

    Never raises for any input (poisoned payloads, circular lists, NaN floats,
    non-string keys). Tested explicitly in tests/test_wk164_playtest_lab.py.
    """
    try:
        if value is None or isinstance(value, (bool, int, str)):
            if isinstance(value, str) and len(value) > _MAX_STR:
                return value[:_MAX_STR] + "..."
            return value
        if isinstance(value, float):
            return value if math.isfinite(value) else repr(value)
        if depth >= _MAX_DEPTH:
            return "<depth-capped>"
        if isinstance(value, (list, tuple)):
            out = [scalarize(v, depth + 1) for v in list(value)[:_MAX_ITEMS]]
            if len(value) > _MAX_ITEMS:
                out.append("<+%d more>" % (len(value) - _MAX_ITEMS))
            return out
        if isinstance(value, dict):
            out = {}
            for i, (k, v) in enumerate(value.items()):
                if i >= _MAX_KEYS:
                    out["<truncated>"] = True
                    break
                out[str(k)[:64]] = scalarize(v, depth + 1)
            return out
        return "<ref:%s>" % type(value).__name__
    except Exception:
        return "<unscalarizable>"


def scalarize_event(event: dict) -> dict:
    """Scalar-only copy of a bus event dict (keys coerced to str, capped)."""
    out = {}
    try:
        items = list(event.items())
    except Exception:
        return {"type": "<unreadable-event>"}
    for i, (k, v) in enumerate(items):
        if i >= _MAX_KEYS:
            out["<truncated>"] = True
            break
        out[str(k)[:64]] = scalarize(v, 1)
    return out


class JsonlWriter:
    """Streaming JSONL writer; counts lines; never buffers the whole timeline."""

    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        self._fh = open(path, "w", encoding="utf-8", newline="\n")
        self.path = path
        self.lines = 0

    def write(self, record: dict) -> None:
        self._fh.write(json.dumps(record, ensure_ascii=False, allow_nan=False))
        self._fh.write("\n")
        self.lines += 1

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


class TimelineTap:
    """Subscribe to ``event_bus.subscribe('*', tap)``; writes event records.

    The bus sandboxes subscriber exceptions (game/events.py:121-125), so a
    buggy tap would silently thin the timeline. This tap therefore (a) never
    lets its sanitizer raise, and (b) counts any internal failure in
    ``tap_errors`` so the session can FAIL LOUD at exit.
    """

    def __init__(self, writer: JsonlWriter, clock, tick_ref):
        self._writer = writer
        self._clock = clock          # () -> sim_ms int
        self._tick_ref = tick_ref    # () -> current tick int
        self.events = 0
        self.tap_errors = 0
        self.counts_by_type: dict[str, int] = {}
        self.deaths = 0
        self.dead_hero_ids: list[str] = []

    def __call__(self, event) -> None:
        try:
            payload = scalarize_event(event if isinstance(event, dict) else {"raw": event})
            etype = str(payload.get("type", "") or "")
            record = {
                "kind": "event",
                "sim_ms": int(self._clock()),
                "tick": int(self._tick_ref()),
                "type": etype,
            }
            for k, v in payload.items():
                if k not in record:
                    record[k] = v
            self._writer.write(record)
            self.events += 1
            self.counts_by_type[etype] = self.counts_by_type.get(etype, 0) + 1
            if etype == "hero_died":
                self.deaths += 1
                hid = str(payload.get("hero_id", "") or "")
                if hid:
                    self.dead_hero_ids.append(hid)
        except Exception as exc:  # fail-loud accounting; never raise into the bus
            self.tap_errors += 1
            try:
                self._writer.write({
                    "kind": "event",
                    "type": "__tap_error__",
                    "sim_ms": 0,
                    "tick": 0,
                    "error": repr(exc)[:200],
                })
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Sovereign script loading + scheduling
# ---------------------------------------------------------------------------

def resolve_script(script: str | None) -> tuple[str, list[dict]]:
    """Resolve a script name/path -> (name, validated command list).

    ``None`` means the passive baseline (no commands). Validation is strict and
    happens BEFORE the session starts (fail loud, not 35 minutes in).
    """
    if not script:
        return ("passive_baseline", [])
    path = script
    if not os.path.isfile(path):
        candidate = os.path.join(SCRIPTS_DIR, script if script.endswith(".json") else script + ".json")
        if os.path.isfile(candidate):
            path = candidate
        else:
            raise SystemExit(f"[playtest] script not found: {script!r} (tried {candidate!r})")
    with open(path, "r", encoding="utf-8") as fh:
        doc = json.load(fh)
    commands = doc.get("commands", doc if isinstance(doc, list) else None)
    if not isinstance(commands, list):
        raise SystemExit(f"[playtest] script {path!r}: expected a 'commands' list")
    validated = []
    for i, cmd in enumerate(commands):
        if not isinstance(cmd, dict):
            raise SystemExit(f"[playtest] script {path!r} command #{i}: not an object")
        verb = str(cmd.get("verb", "") or "")
        if verb not in VERBS:
            raise SystemExit(f"[playtest] script {path!r} command #{i}: unknown verb {verb!r} (allowed: {VERBS})")
        try:
            at_min = float(cmd.get("at_sim_min"))
        except (TypeError, ValueError):
            raise SystemExit(f"[playtest] script {path!r} command #{i}: bad at_sim_min {cmd.get('at_sim_min')!r}")
        if at_min < 0:
            raise SystemExit(f"[playtest] script {path!r} command #{i}: negative at_sim_min")
        args = cmd.get("args", {})
        if not isinstance(args, dict):
            raise SystemExit(f"[playtest] script {path!r} command #{i}: args must be an object")
        validated.append({"at_sim_min": at_min, "verb": verb, "args": args})
    name = str(doc.get("name") or os.path.splitext(os.path.basename(path))[0]) if isinstance(doc, dict) else os.path.splitext(os.path.basename(path))[0]
    return (name, validated)


class ScriptScheduler:
    """Fires each command exactly once when sim time reaches at_sim_min."""

    def __init__(self, commands: list[dict]):
        self._commands = sorted(
            (dict(c, at_ms=int(round(float(c["at_sim_min"]) * 60_000.0))) for c in commands),
            key=lambda c: (c["at_ms"],),
        )
        self._idx = 0

    @property
    def remaining(self) -> int:
        return len(self._commands) - self._idx

    def due(self, sim_ms: int) -> list[dict]:
        fired = []
        while self._idx < len(self._commands) and self._commands[self._idx]["at_ms"] <= sim_ms:
            fired.append(self._commands[self._idx])
            self._idx += 1
        return fired


# ---------------------------------------------------------------------------
# Sovereign command executor (real player seams only)
# ---------------------------------------------------------------------------

class CommandExecutor:
    """Executes script verbs through the real engine facades / sim seams.

    Preconditions are checked explicitly and recorded; a failed command is a
    LOUD timeline record (result='failed' + reason), never a silent skip.
    """

    def __init__(self, engine, writer: JsonlWriter, clock, tick_ref):
        self.engine = engine
        self.writer = writer
        self._clock = clock
        self._tick_ref = tick_ref
        self.ok = 0
        self.failed = 0

    # -- helpers ----------------------------------------------------------

    def _castle(self):
        return next(
            (b for b in self.engine.buildings if getattr(b, "building_type", None) == "castle"),
            None,
        )

    def _first_giver_id(self):
        givers = getattr(self.engine.sim, "quest_givers", []) or []
        return str(givers[0].giver_id) if givers else None

    def _living_lairs(self):
        lairs = getattr(self.engine.sim.lair_system, "lairs", []) or []
        return [l for l in lairs if getattr(l, "hp", 0) > 0]

    def _nearest_living_lair(self):
        castle = self._castle()
        lairs = self._living_lairs()
        if not lairs or castle is None:
            return None
        cx, cy = float(castle.center_x), float(castle.center_y)
        return min(
            lairs,
            key=lambda l: (
                (float(getattr(l, "center_x", getattr(l, "x", 0.0))) - cx) ** 2
                + (float(getattr(l, "center_y", getattr(l, "y", 0.0))) - cy) ** 2,
                str(getattr(l, "entity_id", "")),
            ),
        )

    def _pick_explore_far_tile(self, dist_tiles: int):
        """Deterministically pick an UNSEEN tile ~dist_tiles from the castle."""
        from game.world import Visibility

        world = self.engine.world
        castle = self._castle()
        if castle is None:
            return None
        cgx, cgy = int(castle.grid_x), int(castle.grid_y)
        vis = world.visibility
        w, h = int(world.width), int(world.height)
        directions = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))
        for d in (dist_tiles, dist_tiles + 5, max(8, dist_tiles - 5), dist_tiles + 10, max(8, dist_tiles - 10)):
            for dx, dy in directions:
                tx, ty = cgx + dx * d, cgy + dy * d
                if 0 <= tx < w and 0 <= ty < h and vis[ty][tx] == Visibility.UNSEEN:
                    return (tx, ty)
        # Fallback: first in-bounds tile at the requested ring, seen or not.
        for dx, dy in directions:
            tx, ty = cgx + dx * dist_tiles, cgy + dy * dist_tiles
            if 0 <= tx < w and 0 <= ty < h:
                return (tx, ty)
        return None

    # -- verb implementations ----------------------------------------------

    def _do_hire(self, args: dict) -> dict:
        from config import HERO_HIRE_COST
        from game.engine_facades import actions

        econ = self.engine.economy
        guilds = [
            b for b in self.engine.buildings
            if getattr(b, "building_type", "") in ("warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild", "temple")
            and getattr(b, "is_constructed", True)
        ]
        pre = {
            "gold": int(econ.player_gold),
            "hire_cost": int(HERO_HIRE_COST),
            "guilds_constructed": len(guilds),
            "guild_with_capacity": any(
                (not hasattr(g, "can_hire")) or g.can_hire() for g in guilds
            ),
        }
        before = len(self.engine.heroes)
        actions.try_hire_hero(self.engine)
        after = len(self.engine.heroes)
        if after > before:
            hero = self.engine.heroes[-1]
            return {
                "result": "ok",
                "preconditions": pre,
                "hero_id": str(getattr(hero, "hero_id", "")),
                "hero_name": str(getattr(hero, "name", "")),
                "hero_class": str(getattr(hero, "hero_class", "")),
                "gold_after": int(econ.player_gold),
            }
        reason = "unknown"
        if not pre["guilds_constructed"]:
            reason = "no_constructed_guild"
        elif not pre["guild_with_capacity"]:
            reason = "guild_full"
        elif pre["gold"] < pre["hire_cost"]:
            reason = "cannot_afford"
        else:
            reason = "spawn_position_unavailable"
        return {"result": "failed", "reason": reason, "preconditions": pre}

    def _do_build(self, args: dict) -> dict:
        from game.systems.pathfinding import invalidate_blocked_cache

        bt = str(args.get("building_type", "herald_post"))
        econ = self.engine.economy
        castle = self._castle()
        if castle is None:
            return {"result": "failed", "reason": "no_castle"}
        gx = int(castle.grid_x) + int(args.get("grid_dx", 6))
        gy = int(castle.grid_y) + int(args.get("grid_dy", 2))
        pre = {"gold": int(econ.player_gold), "building_type": bt, "grid_x": gx, "grid_y": gy}
        if not econ.can_afford_building(bt):
            return {"result": "failed", "reason": "cannot_afford", "preconditions": pre}
        if not econ.buy_building(bt):
            return {"result": "failed", "reason": "buy_building_refused", "preconditions": pre}
        building = self.engine.building_factory.create(bt, gx, gy)
        if building is None:
            # Refund so the ledger stays honest (loudly logged).
            from config import BUILDING_COSTS
            cost = int(BUILDING_COSTS.get(bt, 0))
            econ.player_gold += cost
            econ.transaction_log.append({"type": "playtest_build_refund", "building": bt, "amount": cost})
            return {"result": "failed", "reason": "factory_create_failed", "preconditions": pre}
        # Soak pattern (wk126): instantly constructed; the real giver-spawn hook
        # scans buildings on the next sim tick.
        if hasattr(building, "is_constructed"):
            building.is_constructed = True
        if hasattr(building, "construction_started"):
            building.construction_started = True
        if hasattr(building, "max_hp"):
            building.hp = building.max_hp
        self.engine.buildings.append(building)
        if hasattr(building, "set_event_bus"):
            building.set_event_bus(self.engine.event_bus)
        try:
            w, h = getattr(building, "size", (2, 2))
            self.engine.sim.remove_trees_in_footprint(gx, gy, int(w), int(h))
        except Exception:
            pass
        invalidate_blocked_cache()
        return {
            "result": "ok",
            "preconditions": pre,
            "entity_id": str(getattr(building, "entity_id", "")),
            "gold_after": int(econ.player_gold),
        }

    def _do_bounty(self, args: dict) -> dict:
        from config import TILE_SIZE
        from game.events import GameEventType

        econ = self.engine.economy
        reward = int(args.get("reward", 60))
        btype = str(args.get("bounty_type", "explore"))
        target_spec = args.get("target", {"dx_tiles": 10, "dy_tiles": 0})
        pre = {"gold": int(econ.player_gold), "reward": reward, "bounty_type": btype}
        target_obj = None
        if btype == "attack_lair" or target_spec == "nearest_lair":
            lair = self._nearest_living_lair()
            if lair is None:
                return {"result": "failed", "reason": "no_living_lair", "preconditions": pre}
            target_obj = lair if btype == "attack_lair" else None
            x = float(getattr(lair, "center_x", getattr(lair, "x", 0.0)))
            y = float(getattr(lair, "center_y", getattr(lair, "y", 0.0)))
        else:
            castle = self._castle()
            if castle is None:
                return {"result": "failed", "reason": "no_castle", "preconditions": pre}
            x = float(castle.center_x) + float(target_spec.get("dx_tiles", 10)) * TILE_SIZE
            y = float(castle.center_y) + float(target_spec.get("dy_tiles", 0)) * TILE_SIZE
        if not econ.add_bounty(reward):
            return {"result": "failed", "reason": "cannot_afford", "preconditions": pre}
        bounty = self.engine.bounty_system.place_bounty(x, y, reward, btype, target=target_obj)
        # Mirror the production seam (actions.place_bounty) for timeline parity.
        self.engine.event_bus.emit({
            "type": GameEventType.BOUNTY_PLACED.value,
            "x": float(x),
            "y": float(y),
        })
        return {
            "result": "ok",
            "preconditions": pre,
            "bounty_id": int(getattr(bounty, "bounty_id", 0)),
            "x": round(x, 1),
            "y": round(y, 1),
            "gold_after": int(econ.player_gold),
        }

    def _do_quest(self, args: dict) -> dict:
        sim = self.engine.sim
        econ = self.engine.economy
        qtype = str(args.get("quest_type", "slay_enemy_type"))
        reward = int(args.get("reward", 60))
        count = int(args.get("count", 1))
        giver_id = args.get("giver_id") or self._first_giver_id()
        pre = {
            "gold": int(econ.player_gold),
            "reward": reward,
            "quest_type": qtype,
            "giver_count": len(getattr(sim, "quest_givers", []) or []),
            "giver_id": giver_id,
        }
        if giver_id is None:
            return {"result": "failed", "reason": "no_quest_giver (constructed herald_post required)", "preconditions": pre}
        target = None
        target_desc = None
        if qtype == "raid_lair":
            target = self._nearest_living_lair()
            if target is None:
                return {"result": "failed", "reason": "no_living_lair", "preconditions": pre}
            target_desc = str(getattr(target, "entity_id", ""))
        elif qtype == "slay_enemy_type":
            target = str(args.get("target", "goblin"))
            target_desc = target
        elif qtype == "find_poi":
            pois = getattr(sim, "pois", []) or []
            undiscovered = [p for p in pois if not getattr(p, "is_discovered", False)]
            pool = undiscovered or pois
            if not pool:
                return {"result": "failed", "reason": "no_poi_on_map", "preconditions": pre}
            castle = self._castle()
            cx = float(castle.center_x) if castle else 0.0
            cy = float(castle.center_y) if castle else 0.0
            target = min(
                pool,
                key=lambda p: (
                    (float(getattr(p, "center_x", getattr(p, "x", 0.0))) - cx) ** 2
                    + (float(getattr(p, "center_y", getattr(p, "y", 0.0))) - cy) ** 2,
                    str(getattr(p, "entity_id", "")),
                ),
            )
            target_desc = str(getattr(target, "entity_id", ""))
        elif qtype == "explore_far":
            target = self._pick_explore_far_tile(int(args.get("dist_tiles", 40)))
            if target is None:
                return {"result": "failed", "reason": "no_explore_tile_found", "preconditions": pre}
            target_desc = "%d,%d" % target
        else:
            return {"result": "failed", "reason": f"unknown_quest_type:{qtype}", "preconditions": pre}

        quest = sim.create_quest(giver_id, qtype, target, reward, count=count)
        if quest is None:
            reason = "cannot_afford_escrow" if pre["gold"] < reward else "create_quest_refused"
            return {"result": "failed", "reason": reason, "preconditions": pre, "target": target_desc}
        return {
            "result": "ok",
            "preconditions": pre,
            "quest_id": int(quest.quest_id),
            "target": target_desc,
            "gold_after": int(econ.player_gold),
        }

    def _do_chain(self, args: dict) -> dict:
        sim = self.engine.sim
        chain_type = str(args.get("chain_type", "blackbanners_toll"))
        giver_id = args.get("giver_id") or self._first_giver_id()
        living_heroes = sum(1 for h in self.engine.heroes if getattr(h, "is_alive", False))
        pre = {
            "chain_type": chain_type,
            "giver_count": len(getattr(sim, "quest_givers", []) or []),
            "giver_id": giver_id,
            "living_heroes": living_heroes,
        }
        if giver_id is None:
            return {"result": "failed", "reason": "no_quest_giver (constructed herald_post required)", "preconditions": pre}
        chain = sim.create_quest_chain(giver_id, chain_type, hero_id=None, auto_accept=True)
        if chain is None:
            return {"result": "failed", "reason": "create_quest_chain_refused", "preconditions": pre}
        return {
            "result": "ok",
            "preconditions": pre,
            "chain_id": int(getattr(chain, "chain_id", 0)),
            "status": str(getattr(chain, "status", "")),
            "assigned_hero_id": getattr(chain, "assigned_hero_id", None),
            "phase_id": str(getattr(chain, "current_phase_id", "")),
        }

    def _do_gold(self, args: dict) -> dict:
        amount = int(args.get("amount", 0))
        econ = self.engine.economy
        econ.player_gold += amount
        econ.transaction_log.append({"type": "playtest_gold_injection", "amount": amount})
        return {"result": "ok", "amount": amount, "gold_after": int(econ.player_gold)}

    # -- dispatch -----------------------------------------------------------

    def execute(self, cmd: dict) -> None:
        verb = cmd["verb"]
        impl = getattr(self, f"_do_{verb}")
        outcome = impl(dict(cmd.get("args", {})))
        record = {
            "kind": "command",
            "sim_ms": int(self._clock()),
            "tick": int(self._tick_ref()),
            "at_sim_min": cmd["at_sim_min"],
            "verb": verb,
            "args": scalarize(cmd.get("args", {}), 1),
        }
        record.update(scalarize(outcome, 0) if not isinstance(outcome, dict) else {k: scalarize(v, 1) for k, v in outcome.items()})
        self.writer.write(record)
        if outcome.get("result") == "ok":
            self.ok += 1
        else:
            self.failed += 1
            print(f"[playtest] COMMAND FAILED @{cmd['at_sim_min']}min {verb}: "
                  f"{outcome.get('reason', '?')}", file=sys.stderr)


# ---------------------------------------------------------------------------
# The session loop (child process only)
# ---------------------------------------------------------------------------

def _assert_pinned_child(seed: int) -> None:
    env_seed = os.environ.get("SIM_SEED")
    if env_seed != str(seed):
        raise SystemExit(
            f"[playtest] FATAL: child process requires SIM_SEED={seed} in the env "
            f"BEFORE config import (got {env_seed!r}). Run without --child to let "
            f"the CLI re-exec itself correctly."
        )
    if os.environ.get("DETERMINISTIC_SIM") != "1":
        raise SystemExit("[playtest] FATAL: child requires DETERMINISTIC_SIM=1 in the env.")


def run_session(args) -> int:
    """Run one headless session in THIS (env-pinned) process. Returns exit code."""
    t_wall0 = time.perf_counter()
    seed = int(args.seed)
    _assert_pinned_child(seed)

    # Lazy game imports: env is pinned, config reads SIM_SEED now.
    import config
    import ai.basic_ai as basic_ai
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.sim.determinism import set_sim_seed
    from game.sim.timebase import now_ms
    from game.systems.difficulty import DifficultyLevel

    assert int(config.SIM_SEED) == seed, (
        f"config.SIM_SEED={config.SIM_SEED} != --seed {seed}; env was not pinned before import"
    )
    assert not config.DEV_MODE, "KINGDOM_DEV_MODE must be OFF for a judged session"

    # WK67/WK127/WK137 seeding pattern: both RNG streams, re-pinned post-construction.
    set_sim_seed(seed)
    basic_ai._AI_RNG.seed(seed)
    engine = GameEngine(headless=True, playtest_start=bool(args.playtest_start))
    engine.ai_controller = BasicAI(llm_brain=None)   # zero LLM code in the loop
    engine.ai_controller._ai_rng.seed(seed)
    set_sim_seed(seed)  # SimEngine.__init__ re-seeds from config; re-pin (wk127)

    forced = engine.sim.difficulty_system.set_difficulty(DifficultyLevel.NORMAL)
    assert forced and engine.sim.difficulty_system.current == DifficultyLevel.NORMAL, (
        "failed to force NORMAL difficulty"
    )

    script_name, commands = resolve_script(args.script)
    tick_hz = int(config.SIM_TICK_HZ)
    dt = 1.0 / float(tick_hz)
    ticks_per_min = tick_hz * 60
    total_ticks = int(round(float(args.minutes) * ticks_per_min))

    writer = JsonlWriter(args.out)
    tick_box = {"tick": 0}
    tap = TimelineTap(writer, now_ms, lambda: tick_box["tick"])
    engine.event_bus.subscribe("*", tap)   # BEFORE first update: catches setup queue

    scheduler = ScriptScheduler(commands)
    executor = CommandExecutor(engine, writer, now_ms, lambda: tick_box["tick"])

    writer.write({
        "kind": "session",
        "sim_ms": int(now_ms()),
        "tick": 0,
        "seed": seed,
        "minutes_planned": float(args.minutes),
        "script": script_name,
        "script_commands": scalarize(commands, 0),
        "playtest_start": bool(args.playtest_start),
        "difficulty": "normal",
        "sim_tick_hz": tick_hz,
        "starting_gold": int(engine.economy.player_gold),
        "hero_hire_cost": int(config.HERO_HIRE_COST),
        "map": [int(config.MAP_WIDTH), int(config.MAP_HEIGHT)],
        "fingerprint_enabled": bool(args.fingerprint),
    })

    fp_hash = hashlib.sha256() if args.fingerprint else None
    castle = next((b for b in engine.buildings if getattr(b, "building_type", None) == "castle"), None)

    minute = MinuteSampler(engine, writer, castle)
    end_reason = "completed"
    ticks_done = 0

    from game.entities.hero import HeroState  # states compared by identity below

    for tick in range(1, total_ticks + 1):
        tick_box["tick"] = tick
        for cmd in scheduler.due(int(now_ms())):
            executor.execute(cmd)
        engine.update(dt)
        ticks_done = tick
        minute.sample_tick(HeroState)
        if fp_hash is not None:
            _fingerprint_tick(fp_hash, engine)
        if tick % ticks_per_min == 0:
            minute.emit_row(tick, int(now_ms()))
        if getattr(engine, "paused", False) or getattr(engine, "_castle_loss_handled", False):
            end_reason = "castle_destroyed_pause"
            if tick % ticks_per_min != 0:
                minute.emit_row(tick, int(now_ms()), partial=True)
            break

    wall_s = round(time.perf_counter() - t_wall0, 2)
    summary = {
        "status": "ok" if tap.tap_errors == 0 else "tap_error",
        "seed": seed,
        "script": script_name,
        "end_reason": end_reason,
        "minutes_completed": round(ticks_done / float(ticks_per_min), 3),
        "ticks": ticks_done,
        "sim_ms": int(now_ms()),
        "events": tap.events,
        "tap_errors": tap.tap_errors,
        "minute_rows": minute.rows_written,
        "commands_ok": executor.ok,
        "commands_failed": executor.failed,
        "commands_unfired": scheduler.remaining,
        "hero_deaths": tap.deaths,
        "final_gold": int(engine.economy.player_gold),
        "explored_seen_tiles": minute.last_seen_tiles,
        "pois_discovered": minute.last_pois_discovered,
        "fingerprint": fp_hash.hexdigest() if fp_hash is not None else None,
        "timeline": os.path.abspath(args.out).replace("\\", "/"),
        "wall_s": wall_s,
    }
    writer.write({"kind": "session_end", "sim_ms": int(now_ms()), "tick": ticks_done,
                  "reason": end_reason, **{k: v for k, v in summary.items() if k != "timeline"}})
    writer.close()
    print(SUMMARY_MARKER + json.dumps(summary, ensure_ascii=False))
    if tap.tap_errors:
        print(f"[playtest] FAIL-LOUD: {tap.tap_errors} tap error(s) — timeline integrity compromised",
              file=sys.stderr)
        return 3
    return 0


def _fingerprint_tick(h, engine) -> None:
    """WK67 per-hero tuple digest shape (tests/test_wk67_ai_boundary.py::_ai_digest)."""
    for hero in sorted(engine.sim.heroes, key=lambda x: getattr(x, "hero_id", "")):
        target = getattr(hero, "target", None)
        target_type = target.get("type") if isinstance(target, dict) else str(target)
        h.update(repr((
            getattr(hero, "hero_id", ""),
            round(hero.x, 3),
            round(hero.y, 3),
            str(getattr(hero, "state", None)),
            str(getattr(hero, "current_intent", "")),
            str(target_type),
            int(getattr(hero, "gold", 0)),
        )).encode())
    econ = engine.sim.economy
    h.update(repr((
        len(econ.transaction_log),
        econ.total_spent_by_heroes,
        engine.sim.spawner.wave_number,
    )).encode())


_MOTIVE_FN_UNRESOLVED = object()
_motive_fn = _MOTIVE_FN_UNRESOLVED


def _resolve_motive_fn():
    """``ai.behaviors.daily_life.describe_hero_motive`` or None (cached).

    Resolved lazily + defensively: the function lands with the WK161
    believability wave, so the Lab must work both before and after it exists.
    """
    global _motive_fn
    if _motive_fn is _MOTIVE_FN_UNRESOLVED:
        try:
            import ai.behaviors.daily_life as _daily_life

            fn = getattr(_daily_life, "describe_hero_motive", None)
            _motive_fn = fn if callable(fn) else None
        except Exception:
            _motive_fn = None
    return _motive_fn


def hero_intent_fields(hero) -> tuple[str, str]:
    """``(intent, motive_phrase)`` for a per-minute hero row (WK168 Lab fix).

    The old column read ``hero.current_intent`` — an attribute Hero never had,
    so the column was always empty (findings ledger item 3). Hero must NOT grow
    ``current_intent``: the WK67 digest hashes ``getattr(hero, "current_intent",
    "")`` and a real attribute would move it. Instead: the read-only
    ``describe_hero_motive(hero)`` motive token (e.g. ``quest_chain``,
    ``social_linger``) + its panel phrase; fall back to the ``hero.intent``
    string when the function is absent, raises, or has nothing better (None).
    The token keeps the report's ``"quest_chain" in intent`` convergence
    detector working (fallback intents read ``pursuing_quest_chain``).
    """
    fallback = str(getattr(hero, "intent", "") or "")
    fn = _resolve_motive_fn()
    if fn is None:
        return fallback, ""
    try:
        info = fn(hero)
    except Exception:
        return fallback, ""
    if not isinstance(info, dict):
        return fallback, ""
    motive = str(info.get("motive", "") or "")
    phrase = str(info.get("phrase", "") or "")
    return (motive or fallback), phrase


class MinuteSampler:
    """Per-tick accumulators -> one per-sim-minute telemetry row (wk127 standard)."""

    def __init__(self, engine, writer: JsonlWriter, castle):
        self.engine = engine
        self.writer = writer
        self.castle = castle
        self.rows_written = 0
        self.last_seen_tiles = 0
        self.last_pois_discovered = 0
        self._minute_index = 0
        self._tx_count_prev = len(engine.economy.transaction_log)
        self._gold_prev = int(engine.economy.player_gold)
        self._acc: dict[str, dict] = {}   # hero_id -> accumulators

    # -- per-tick ---------------------------------------------------------

    def sample_tick(self, HeroState) -> None:
        from config import TILE_SIZE
        near_sq = (NEAR_ANCHOR_TILES * TILE_SIZE) ** 2
        castle = self.castle
        for hero in self.engine.sim.heroes:
            hid = str(getattr(hero, "hero_id", ""))
            acc = self._acc.get(hid)
            if acc is None:
                acc = self._acc[hid] = {
                    "ticks": 0, "idle": 0, "idle_near": 0, "toggles": 0,
                    "last_state": None, "x0": float(hero.x), "y0": float(hero.y),
                }
            acc["ticks"] += 1
            state = getattr(hero, "state", None)
            if state is not acc["last_state"]:
                if acc["last_state"] is not None:
                    acc["toggles"] += 1
                acc["last_state"] = state
            if state is HeroState.IDLE:
                acc["idle"] += 1
                anchor = getattr(hero, "home_building", None) or castle
                if anchor is not None:
                    ax = float(getattr(anchor, "center_x", getattr(anchor, "x", 0.0)))
                    ay = float(getattr(anchor, "center_y", getattr(anchor, "y", 0.0)))
                    if (float(hero.x) - ax) ** 2 + (float(hero.y) - ay) ** 2 <= near_sq:
                        acc["idle_near"] += 1

    # -- per-minute ---------------------------------------------------------

    def emit_row(self, tick: int, sim_ms: int, partial: bool = False) -> None:
        from config import (
            BOUNTY_REWARD_LOW,
            BUILDING_COSTS,
            HERO_HIRE_COST,
            TILE_SIZE,
        )
        from game.world import Visibility

        engine = self.engine
        sim = engine.sim
        econ = engine.economy
        self._minute_index += 1

        # Fog / exploration
        seen = 0
        visible = 0
        for row in engine.world.visibility:
            for v in row:
                if v >= Visibility.SEEN:
                    seen += 1
                    if v == Visibility.VISIBLE:
                        visible += 1
        self.last_seen_tiles = seen

        pois = getattr(sim, "pois", []) or []
        pois_discovered = sum(1 for p in pois if getattr(p, "is_discovered", False))
        self.last_pois_discovered = pois_discovered

        # Threat
        castle = self.castle
        enemies_alive = 0
        enemies_near = 0
        enemy_types: dict[str, int] = {}
        pressure_sq = (PRESSURE_RADIUS_TILES * TILE_SIZE) ** 2
        for e in sim.enemies:
            if not getattr(e, "is_alive", False):
                continue
            enemies_alive += 1
            et = str(getattr(e, "enemy_type", "?"))
            enemy_types[et] = enemy_types.get(et, 0) + 1
            if castle is not None:
                if (float(e.x) - float(castle.center_x)) ** 2 + (float(e.y) - float(castle.center_y)) ** 2 <= pressure_sq:
                    enemies_near += 1

        lair_rows = [
            {
                "id": str(getattr(l, "entity_id", "")),
                "type": str(getattr(l, "building_type", "")),
                "hp": int(getattr(l, "hp", 0)),
                "max_hp": int(getattr(l, "max_hp", 0)),
            }
            for l in (getattr(sim.lair_system, "lairs", []) or [])
        ]

        # Bounties — refresh responder metrics at minute cadence (observe_sync
        # precedent; update_ui_metrics otherwise only runs on the render path).
        bounty_rows = []
        try:
            if hasattr(sim.bounty_system, "update_ui_metrics"):
                sim.bounty_system.update_ui_metrics(sim.heroes, sim.enemies, sim.buildings)
            for b in sim.bounty_system.get_unclaimed_bounties():
                bounty_rows.append({
                    "id": int(getattr(b, "bounty_id", 0)),
                    "type": str(getattr(b, "bounty_type", "")),
                    "reward": int(getattr(b, "reward", 0)),
                    "age_s": round(max(0, sim_ms - int(getattr(b, "created_time_ms", sim_ms))) / 1000.0, 1),
                    "responders": int(getattr(b, "responders", 0) or 0),
                })
        except Exception as exc:
            bounty_rows = [{"error": repr(exc)[:120]}]

        # Quest funnel snapshots
        quest_rows = [
            {
                "id": int(q.quest_id),
                "type": str(q.quest_type),
                "is_open": bool(q.is_open),
                "accepted_by": q.accepted_by,
                "progress": int(getattr(q, "progress", 0)),
                "count": int(getattr(q, "count", 1)),
                "reward": int(q.reward),
                "created_ms": int(getattr(q, "created_time_ms", 0)),
            }
            for q in sim.quest_system.get_active_quests()
        ]
        chain_rows = [
            {
                "id": int(c.chain_id),
                "type": str(c.chain_type),
                "status": str(c.status),
                "phase_id": str(c.current_phase_id),
                "phase_index": int(c.current_phase_index),
                "assigned_hero_id": c.assigned_hero_id,
                "offered_at_ms": int(c.offered_at_ms),
                "phase_started_ms": int(c.current_phase_started_ms),
            }
            for c in getattr(sim.quest_chain_system, "chains", [])
        ]

        # Heroes (wk127 idle-bug standard: per-minute per-hero movement)
        hero_rows = []
        live_ids = set()
        for hero in sim.heroes:
            hid = str(getattr(hero, "hero_id", ""))
            live_ids.add(hid)
            acc = self._acc.get(hid) or {"ticks": 0, "idle": 0, "idle_near": 0, "toggles": 0,
                                         "x0": float(hero.x), "y0": float(hero.y)}
            ticks = max(1, acc["ticks"])
            disp_tiles = math.hypot(float(hero.x) - acc["x0"], float(hero.y) - acc["y0"]) / float(TILE_SIZE)
            ld = getattr(hero, "last_decision", None)
            action = None
            if isinstance(ld, dict):
                action = ld.get("action")
            elif ld is not None:
                action = getattr(ld, "action", None)
            dist_castle = None
            if castle is not None:
                dist_castle = round(
                    math.hypot(float(hero.x) - float(castle.center_x),
                               float(hero.y) - float(castle.center_y)) / float(TILE_SIZE), 2)
            intent, motive_phrase = hero_intent_fields(hero)
            hero_rows.append({
                "id": hid,
                "name": str(getattr(hero, "name", "")),
                "class": str(getattr(hero, "hero_class", "")),
                "x": round(float(hero.x), 1),
                "y": round(float(hero.y), 1),
                "hp": int(getattr(hero, "hp", 0)),
                "max_hp": int(getattr(hero, "max_hp", 0)),
                "level": int(getattr(hero, "level", 1)),
                "gold": int(getattr(hero, "gold", 0)),
                "state": str(getattr(getattr(hero, "state", None), "name", getattr(hero, "state", ""))),
                "intent": intent,
                "motive_phrase": motive_phrase,
                "action": scalarize(action, 2),
                "disp_tiles": round(disp_tiles, 2),
                "idle_share": round(acc["idle"] / ticks, 3),
                "idle_near_anchor_share": round(acc["idle_near"] / ticks, 3),
                "state_toggles": int(acc["toggles"]),
                "dist_castle_tiles": dist_castle,
            })
        # Reset accumulators for the next minute (drop culled heroes).
        self._acc = {}

        # Economy
        tx_log = econ.transaction_log
        new_tx = [scalarize(t, 1) for t in tx_log[self._tx_count_prev:]]
        gold = int(econ.player_gold)
        gold_delta = gold - self._gold_prev
        self._gold_prev = gold
        self._tx_count_prev = len(tx_log)

        givers = getattr(sim, "quest_givers", []) or []
        guilds = [
            b for b in sim.buildings
            if getattr(b, "building_type", "") in ("warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild", "temple")
            and getattr(b, "is_constructed", True)
        ]
        herald_cost = int(BUILDING_COSTS.get("herald_post", 150))
        affordable = []
        if gold >= HERO_HIRE_COST and any((not hasattr(g, "can_hire")) or g.can_hire() for g in guilds):
            affordable.append("hire")
        if gold >= int(BOUNTY_REWARD_LOW):
            affordable.append("bounty")
        if gold >= herald_cost:
            affordable.append("build_herald_post")
        if givers and gold >= 60:
            affordable.append("quest")
        if givers:
            affordable.append("chain")

        self.writer.write({
            "kind": "minute",
            "minute": self._minute_index,
            "partial": bool(partial),
            "sim_ms": int(sim_ms),
            "tick": int(tick),
            "gold": gold,
            "gold_delta": gold_delta,
            "tx_count": len(tx_log),
            "tx_new": new_tx,
            "total_spent_by_heroes": int(econ.total_spent_by_heroes),
            "total_tax_collected": int(getattr(econ, "total_tax_collected", 0)),
            "wave_number": int(getattr(sim.spawner, "wave_number", 0)),
            "enemies_alive": enemies_alive,
            "enemies_near_castle": enemies_near,
            "enemy_types": enemy_types,
            "seen_tiles": seen,
            "visible_tiles": visible,
            "pois_discovered": pois_discovered,
            "pois_total": len(pois),
            "lairs": lair_rows,
            "bounties": bounty_rows,
            "quests": quest_rows,
            "chains": chain_rows,
            "chains_completed": len(getattr(sim.quest_chain_system, "completed_chains", [])),
            "chains_failed": len(getattr(sim.quest_chain_system, "failed_chains", [])),
            "quest_givers": len(givers),
            "quest_givers_open": sum(1 for g in givers if getattr(g, "is_open", False)),
            "buildings": len(sim.buildings),
            "heroes_alive": sum(1 for h in sim.heroes if getattr(h, "is_alive", False)),
            "heroes": hero_rows,
            "affordable_verbs": affordable,
        })
        self.rows_written += 1


# ---------------------------------------------------------------------------
# Parent orchestration (re-exec + matrix)
# ---------------------------------------------------------------------------

def make_child_env(seed: int) -> dict:
    env = dict(os.environ)
    env["SIM_SEED"] = str(int(seed))
    env["DETERMINISTIC_SIM"] = "1"
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    env["LLM_PROVIDER"] = "mock"
    env["PYTHON_DOTENV_DISABLED"] = "1"
    local_appdata = env.get("LOCALAPPDATA") or os.path.join(_REPO_ROOT, "tmp")
    env.setdefault("PYTHONPYCACHEPREFIX", os.path.join(local_appdata, "Kingdom", "pycache"))
    for k in ("KINGDOM_DEV_MODE", "KINGDOM_PLAYTEST_START", "KINGDOM_FAST_DT_SCALING", "SIM_TICK_HZ"):
        env.pop(k, None)
    for k in [k for k in env if k.endswith("_API_KEY")]:
        env.pop(k, None)
    return env


def _child_argv(args, seed: int, out_path: str) -> list[str]:
    argv = [
        sys.executable, "-m", "tools.playtest_session", "--child",
        "--seed", str(seed),
        "--minutes", str(args.minutes),
        "--out", out_path,
    ]
    if args.script:
        argv += ["--script", args.script]
    if args.playtest_start:
        argv.append("--playtest-start")
    if args.fingerprint:
        argv.append("--fingerprint")
    return argv


def _run_child(args, seed: int, out_path: str, log_prefix: str | None = None) -> dict:
    """Spawn one env-pinned child session; parse its summary marker."""
    t0 = time.perf_counter()
    proc = subprocess.run(
        _child_argv(args, seed, out_path),
        capture_output=True, text=True, env=make_child_env(seed),
        timeout=float(args.seed_timeout), cwd=_REPO_ROOT,
    )
    wall = round(time.perf_counter() - t0, 1)
    summary = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith(SUMMARY_MARKER):
            try:
                summary = json.loads(line[len(SUMMARY_MARKER):])
            except json.JSONDecodeError:
                summary = None
    if log_prefix:
        with open(log_prefix + "_stdout.log", "w", encoding="utf-8") as fh:
            fh.write(proc.stdout or "")
        with open(log_prefix + "_stderr.log", "w", encoding="utf-8") as fh:
            fh.write(proc.stderr or "")
    return {
        "seed": seed,
        "returncode": proc.returncode,
        "wall_s": wall,
        "summary": summary,
        "stdout_tail": (proc.stdout or "")[-800:] if summary is None else "",
        "stderr_tail": (proc.stderr or "")[-800:] if proc.returncode != 0 else "",
    }


def run_matrix(args) -> int:
    seeds = [int(s) for s in str(args.matrix).replace(" ", "").split(",") if s]
    out_root = os.path.abspath(args.out_root or os.path.join(
        _REPO_ROOT, ".cursor", "plans", "evidence", "wk164_playtest",
        f"matrix_{args.script or 'passive_baseline'}"))
    os.makedirs(out_root, exist_ok=True)
    print(f"[playtest] matrix: {len(seeds)} seeds x {args.minutes} sim-min "
          f"script={args.script or 'passive_baseline'} -> {out_root}")
    results = []
    jobs = max(1, int(args.jobs))
    if jobs == 1:
        for seed in seeds:
            seed_dir = os.path.join(out_root, f"seed_{seed}")
            os.makedirs(seed_dir, exist_ok=True)
            res = _run_child(args, seed, os.path.join(seed_dir, "timeline.jsonl"),
                             log_prefix=os.path.join(seed_dir, "session"))
            results.append(res)
            status = (res["summary"] or {}).get("status", "NO-SUMMARY")
            print(f"[playtest]   seed {seed}: rc={res['returncode']} status={status} wall={res['wall_s']}s")
    else:
        from concurrent.futures import ThreadPoolExecutor
        def _one(seed):
            seed_dir = os.path.join(out_root, f"seed_{seed}")
            os.makedirs(seed_dir, exist_ok=True)
            return _run_child(args, seed, os.path.join(seed_dir, "timeline.jsonl"),
                              log_prefix=os.path.join(seed_dir, "session"))
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(_one, seeds))
        for res in results:
            status = (res["summary"] or {}).get("status", "NO-SUMMARY")
            print(f"[playtest]   seed {res['seed']}: rc={res['returncode']} status={status} wall={res['wall_s']}s")

    matrix_summary = {
        "seeds": seeds,
        "minutes": float(args.minutes),
        "script": args.script or "passive_baseline",
        "results": results,
        "total_wall_s": round(sum(r["wall_s"] for r in results), 1),
        "failures": [r["seed"] for r in results if r["returncode"] != 0],
    }
    with open(os.path.join(out_root, "matrix_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(matrix_summary, fh, indent=2)
    print(f"[playtest] matrix wall-clock total: {matrix_summary['total_wall_s']}s; "
          f"failures: {matrix_summary['failures'] or 'none'}")

    if not args.no_report:
        from tools import playtest_report
        playtest_report.generate_for_directory(out_root)
        print(f"[playtest] reports written under {out_root}")
    return 1 if matrix_summary["failures"] else 0


def run_smoke(args) -> int:
    """Long-horizon canary: 10 sim-min, seed 3, passive baseline + report.

    Exits non-zero on harness-integrity failure (session crash, tap errors,
    missing rows) or any chain/quest stall detector hit (structurally absent
    in a passive run — their firing means a harness regression). Intended as
    the body of a future qa_smoke ``--playtest-smoke`` stage (PM promotion
    decision; qa_smoke.py is not editable in wk164 r1).
    """
    out_root = os.path.abspath(os.path.join(
        _REPO_ROOT, ".cursor", "plans", "evidence", "wk164_playtest", "smoke"))
    seed_dir = os.path.join(out_root, "seed_3")
    os.makedirs(seed_dir, exist_ok=True)
    args.minutes = 10.0
    args.script = args.script or "passive_baseline"
    res = _run_child(args, 3, os.path.join(seed_dir, "timeline.jsonl"),
                     log_prefix=os.path.join(seed_dir, "session"))
    summary = res["summary"] or {}
    print(f"[playtest-smoke] rc={res['returncode']} status={summary.get('status')} "
          f"wall={res['wall_s']}s minutes={summary.get('minutes_completed')}")
    if res["returncode"] != 0 or summary.get("status") != "ok":
        print("[playtest-smoke] FAIL: session did not complete cleanly", file=sys.stderr)
        return 1
    expected_rows = 10 if summary.get("end_reason") == "completed" else 1
    if int(summary.get("minute_rows", 0)) < expected_rows:
        print(f"[playtest-smoke] FAIL: expected >= {expected_rows} minute rows "
              f"(end_reason {summary.get('end_reason')})", file=sys.stderr)
        return 1
    from tools import playtest_report
    report = playtest_report.generate_report(os.path.join(seed_dir, "timeline.jsonl"), seed_dir)
    kinds = sorted({a["kind"] for a in report.get("anomalies", [])})
    print(f"[playtest-smoke] detector kinds fired: {kinds or 'none'}")
    hard = [k for k in kinds if k in ("chain_phase_stall", "quest_offer_stall", "quest_dangling")]
    if hard:
        print(f"[playtest-smoke] FAIL: impossible-detector hit in passive run: {hard}", file=sys.stderr)
        return 1
    print(f"[playtest-smoke] PASS (wall {res['wall_s']}s; report {seed_dir})")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--minutes", type=float, default=35.0)
    ap.add_argument("--out", default=None, help="timeline JSONL path (single-session mode)")
    ap.add_argument("--script", default=None,
                    help="script name under tools/playtest_scripts/ or a JSON path")
    ap.add_argument("--playtest-start", action="store_true",
                    help="use the dense playtest_quick_start opening")
    ap.add_argument("--fingerprint", action="store_true",
                    help="compute the WK67-shape per-tick repeatability hash")
    ap.add_argument("--matrix", default=None,
                    help=f'comma-separated seed list, e.g. "{DEFAULT_MATRIX_SEEDS}"')
    ap.add_argument("--out-root", default=None, help="matrix output directory")
    ap.add_argument("--jobs", type=int, default=1, help="parallel children (matrix mode)")
    ap.add_argument("--seed-timeout", type=float, default=3600.0,
                    help="per-child wall-clock timeout (s)")
    ap.add_argument("--no-report", action="store_true",
                    help="matrix mode: skip report generation")
    ap.add_argument("--smoke", action="store_true",
                    help="10-sim-min single-seed canary + detector readout")
    ap.add_argument("--child", action="store_true",
                    help=argparse.SUPPRESS)  # internal: env already pinned
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.smoke:
        return run_smoke(args)
    if args.matrix:
        return run_matrix(args)
    if args.out is None:
        args.out = os.path.join(
            _REPO_ROOT, ".cursor", "plans", "evidence", "wk164_playtest",
            f"session_seed{args.seed}", "timeline.jsonl")
    if args.child:
        try:
            return run_session(args)
        except SystemExit:
            raise
        except BaseException:
            traceback.print_exc()
            print(SUMMARY_MARKER + json.dumps({"status": "error", "seed": int(args.seed)}))
            return 1
    # Not a pinned child: re-exec ourselves with the env pinned (one engine per
    # process, SIM_SEED before config import — pitfalls 1/2).
    proc = subprocess.run(
        _child_argv(args, int(args.seed), args.out),
        env=make_child_env(int(args.seed)), cwd=_REPO_ROOT,
        timeout=float(args.seed_timeout),
    )
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
