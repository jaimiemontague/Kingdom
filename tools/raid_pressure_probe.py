"""Raid pressure probe: how many monsters does the player see around the town?

wk175. Runs real headless sessions (BasicAI, no LLM) in parallel subprocesses,
one per seed, with a scripted keeper that hires toward a hero target every
second and rebuilds razed starting guilds. Samples once per sim-second and
prints per-minute means across seeds:

  near20      enemies within 20 tiles of the castle (what the player sees
              around town at the default zoom; the number Jaimie judges)
  near12      enemies within 12 tiles (at the walls)
  quiet20%    percent of samples with no enemies within 20 tiles
  raid20      lair raiders within 20 tiles, excluding the scripted warband
  raiders     lair war-party raiders alive anywhere
  alive       all enemies alive anywhere
  heroes      heroes alive
  deaths      hero deaths during that minute
  gold        treasury
  castle      castle HP

The keeper is a weak stand-in for a human (no bounties, no building), so read
survival numbers as a floor, not as "how hard it feels".

Usage (repo root, PowerShell):
  .venv\\Scripts\\python.exe tools\\raid_pressure_probe.py --difficulty normal --minutes 12
  .venv\\Scripts\\python.exe tools\\raid_pressure_probe.py --intensity 2.0 --seeds 3,11,23,37
  .venv\\Scripts\\python.exe tools\\raid_pressure_probe.py --json out.json   # also save raw
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SEEDS = (3, 11, 23, 37, 41, 53, 67, 83)
NEAR_TILES = 20.0
WALL_TILES = 12.0
COLS = ["sim_sec", "near20", "near12", "raiders", "alive", "heroes", "deaths", "gold", "castle_hp", "raid20"]


def _apply_overrides(pairs: list, config, lairs_mod) -> None:
    """--set NAME=VALUE / NAME.key=VALUE (VALUE is JSON) on config + lairs module.

    Dict entries (``LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY.normal=140``) mutate the
    shared dict, so every importer sees them; scalars are set on both modules.
    """
    for pair in pairs:
        name, _, raw = pair.partition("=")
        value = json.loads(raw)
        base, _, key = name.partition(".")
        if key:
            getattr(config, base)[key] = value
        else:
            setattr(config, base, value)
            if hasattr(lairs_mod, base):
                setattr(lairs_mod, base, value)


# --------------------------------------------------------------------------
# Child: one seed, one session
# --------------------------------------------------------------------------

def _child(args) -> int:
    seed = int(args.seed)
    if os.environ.get("SIM_SEED") != str(seed) or os.environ.get("DETERMINISTIC_SIM") != "1":
        raise SystemExit("child needs SIM_SEED and DETERMINISTIC_SIM=1 in its env")
    sys.path.insert(0, str(REPO))
    import config
    import game.systems.lairs as lairs_mod
    _apply_overrides(json.loads(args.overrides or "[]"), config, lairs_mod)
    import ai.basic_ai as basic_ai
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.engine_facades import actions
    from game.sim.determinism import set_sim_seed
    from game.sim.timebase import now_ms
    from game.systems.difficulty import DifficultyLevel

    set_sim_seed(seed)
    basic_ai._AI_RNG.seed(seed)
    engine = GameEngine(headless=True, playtest_start=False)
    engine.ai_controller = BasicAI(llm_brain=None)
    engine.ai_controller._ai_rng.seed(seed)
    set_sim_seed(seed)
    level = {"easy": DifficultyLevel.EASY, "normal": DifficultyLevel.NORMAL,
             "hard": DifficultyLevel.HARD}[args.difficulty]
    assert engine.sim.difficulty_system.set_difficulty(level)
    sim = engine.sim
    sim.lair_system.raid_dial = float(args.intensity)

    castle = next(b for b in engine.buildings if getattr(b, "building_type", None) == "castle")
    cx, cy = float(castle.center_x), float(castle.center_y)
    if args.immortal_castle:
        _orig_take_damage = castle.take_damage

        def _immortal(amount, *a, **k):
            _orig_take_damage(amount, *a, **k)
            castle.hp = castle.max_hp
            return False

        castle.take_damage = _immortal
    ts = float(config.TILE_SIZE)
    econ = engine.economy
    deaths = [0]
    engine.event_bus.subscribe("hero_died", lambda e: deaths.__setitem__(0, deaths[0] + 1))

    guild_sites = [(bt, gx, gy) for bt, gx, gy in config.STARTING_BUILDINGS
                   if bt in ("warrior_guild", "ranger_guild")]

    def heroes_alive() -> int:
        return sum(1 for h in engine.heroes if getattr(h, "is_alive", False))

    def keeper() -> None:
        for bt, gx, gy in guild_sites:
            standing = any(getattr(b, "building_type", "") == bt and (
                getattr(b, "hp", 0) > 0 or not getattr(b, "is_constructed", True))
                for b in engine.buildings)
            if not standing and econ.can_afford_building(bt):
                engine.building_menu.selected_building = bt
                actions.place_building(engine, gx, gy)
        guard = 0
        while (int(econ.player_gold) >= int(config.HERO_HIRE_COST)
               and heroes_alive() < args.hero_target and guard < 20):
            guard += 1
            before = len(engine.heroes)
            actions.try_hire_hero(engine)
            if len(engine.heroes) <= before:
                break

    # Use the fixed step that tick_simulation feeds to update in live play.
    # SIM_TICK_HZ controls frame timing and can differ from the gameplay rate.
    dt = engine._FIXED_SIM_DT
    tick_hz = round(1.0 / dt)
    total = int(round(args.minutes * 60 * tick_hz))
    rows = []
    end = "completed"
    last_deaths = 0
    for tick in range(1, total + 1):
        if tick == 1 or tick % tick_hz == 0:
            keeper()
        engine.update(dt)
        if tick % tick_hz == 0:
            alive = [e for e in sim.enemies if getattr(e, "is_alive", False)]
            d = [math.hypot(e.x - cx, e.y - cy) / ts for e in alive]
            rows.append([
                round(int(now_ms()) / 1000.0, 2),
                sum(1 for x in d if x <= NEAR_TILES),
                sum(1 for x in d if x <= WALL_TILES),
                sum(1 for e in alive if getattr(e, "lair_raider", False)),
                len(alive),
                heroes_alive(),
                deaths[0] - last_deaths,
                int(econ.player_gold),
                int(castle.hp),
                sum(1 for e, dist in zip(alive, d) if dist <= NEAR_TILES and getattr(e, "lair_raider", False)),
            ])
            last_deaths = deaths[0]
        if getattr(castle, "hp", 1) <= 0:
            end = "castle_lost"
            break
    out = {"seed": seed, "difficulty": args.difficulty, "intensity": float(args.intensity),
           "effective_intensity": sim.lair_system.raid_intensity(),
           "hero_target": args.hero_target, "end": end,
           "end_sim_sec": round(int(now_ms()) / 1000.0, 2), "cols": COLS, "rows": rows}
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    return 0


# --------------------------------------------------------------------------
# Controller: seeds in parallel, per-minute table
# --------------------------------------------------------------------------

def _run_seed(seed: int, ns, out_dir: str) -> dict:
    out = os.path.join(out_dir, f"seed{seed}.json")
    env = dict(os.environ, SIM_SEED=str(seed), DETERMINISTIC_SIM="1",
               SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYTHON_DOTENV_DISABLED="1")
    cmd = [sys.executable, str(Path(__file__).resolve()), "--child", "--seed", str(seed),
           "--difficulty", ns.difficulty, "--minutes", str(ns.minutes),
           "--intensity", str(ns.intensity), "--hero-target", str(ns.hero_target), "--out", out,
           "--overrides", json.dumps(ns.set or [])]
    if ns.immortal_castle:
        cmd.append("--immortal-castle")
    proc = subprocess.run(cmd, cwd=str(REPO), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not os.path.exists(out):
        raise RuntimeError(f"seed {seed} failed rc={proc.returncode}\n{proc.stdout[-2000:]}{proc.stderr[-4000:]}")
    with open(out, encoding="utf-8") as fh:
        return json.load(fh)


def _fmt_t(sec: float) -> str:
    return "%d:%02d" % (int(sec // 60), int(sec % 60))


def summarize(runs: list[dict], minutes: float) -> str:
    idx = {c: i for i, c in enumerate(COLS)}
    lines = []
    marks = [m for m in (1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30) if m <= minutes + 1e-9]
    head = "minute     " + "".join(f"{m:>7}" for m in marks)
    lines.append(head)
    for name in ("near20", "near12", "quiet20%", "raid20", "raiders", "alive", "heroes", "deaths", "gold", "castle_hp"):
        cells = []
        for m in marks:
            vals = []
            for r in runs:
                win = [row for row in r["rows"] if (m - 1) * 60 < row[idx["sim_sec"]] <= m * 60]
                if not win:
                    continue
                if name == "deaths":
                    vals.append(sum(row[idx[name]] for row in win))
                elif name == "quiet20%":
                    vals.append(100 * statistics.fmean(row[idx["near20"]] == 0 for row in win))
                else:
                    vals.append(statistics.fmean(row[idx[name]] for row in win))
            cells.append(f"{statistics.fmean(vals):7.1f}" if vals else "    n/a")
        lines.append(f"{name:<11}" + "".join(cells))
    alive_n = [sum(1 for r in runs if r["end"] != "castle_lost" or r["end_sim_sec"] > (m - 1) * 60)
               for m in marks]
    lines.append(f"{'(seeds in)':<11}" + "".join(f"{n:7d}" for n in alive_n))
    arrivals = [next((row[idx["sim_sec"]] for row in run["rows"] if row[idx["raid20"]]), None)
                for run in runs]
    seen = [sec for sec in arrivals if sec is not None]
    if seen:
        lines.append(f"first lair raider within 20 tiles: median {statistics.median(seen):.1f}s "
                     f"({len(seen)}/{len(runs)} seeds with contact)")
    lost = sorted(r["end_sim_sec"] for r in runs if r["end"] == "castle_lost")
    lines.append(f"castle lost on {len(lost)}/{len(runs)} seeds"
                 + (": " + " ".join(_fmt_t(t) for t in lost) if lost else ""))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--difficulty", default="normal", choices=["easy", "normal", "hard"])
    ap.add_argument("--minutes", type=float, default=12.0)
    ap.add_argument("--intensity", type=float, default=1.0, help="raid dial (as F6/F7 in game)")
    ap.add_argument("--hero-target", type=int, default=16, help="keeper hires toward this many heroes")
    ap.add_argument("--seeds", default=",".join(str(s) for s in DEFAULT_SEEDS))
    ap.add_argument("--json", default=None, help="also write the raw runs here")
    ap.add_argument("--immortal-castle", action="store_true",
                    help="castle cannot fall: measures the monster curve past a weak keeper's loss")
    ap.add_argument("--set", action="append", default=None, metavar="NAME=JSON",
                    help="config override for a what-if, e.g. LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY.normal=140")
    ap.add_argument("--overrides", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--seed", type=int, default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out", default=None, help=argparse.SUPPRESS)
    ns = ap.parse_args()
    if ns.child:
        return _child(ns)

    seeds = [int(s) for s in ns.seeds.split(",") if s.strip()]
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="raid_probe_") as tmp:
        with ThreadPoolExecutor(max_workers=min(len(seeds), os.cpu_count() or 4)) as pool:
            runs = list(pool.map(lambda s: _run_seed(s, ns, tmp), seeds))
    eff = runs[0].get("effective_intensity", ns.intensity) if runs else ns.intensity
    print(f"raid_pressure_probe: {ns.difficulty}, dial x{ns.intensity:g} (effective x{eff:g}), "
          f"keeper -> {ns.hero_target} heroes, {len(seeds)} seeds, {ns.minutes:g} sim-min "
          f"{'IMMORTAL castle, ' if ns.immortal_castle else ''}[{time.perf_counter() - t0:.0f}s]")
    for pair in ns.set or []:
        print(f"  set {pair}")
    print(summarize(runs, ns.minutes))
    if ns.json:
        with open(ns.json, "w", encoding="utf-8") as fh:
            json.dump(runs, fh)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
