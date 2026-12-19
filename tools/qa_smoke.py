"""
QA smoke runner (headless).

Gates:
  python tools/qa_smoke.py --quick   # per change: determinism guard + unit tests
                                     # (parallel, `slow` deselected) + smoke profiles
                                     # (parallel). Budget ~2 min.
  python tools/qa_smoke.py --full    # before a commit: same, slow tests included.

Single profile:
  python tools/qa_smoke.py --seconds 30 --heroes 20 --seed 3

wk175: the old --quick ran the whole suite serially then 15 profiles one by one
(~27 min). Tests now run under pytest-xdist and profiles run concurrently.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OBSERVE = PROJECT_ROOT / "tools" / "observe_sync.py"
DETERMINISM_GUARD = PROJECT_ROOT / "tools" / "determinism_guard.py"
TESTS_DIR = PROJECT_ROOT / "tests"


def _run_determinism_guard(*, title: str) -> int:
    if not DETERMINISM_GUARD.exists():
        print(f"\n[qa_smoke] === {title} ===")
        print(f"[qa_smoke] WARN: missing {DETERMINISM_GUARD}; skipping determinism guard")
        return 0

    cmd = [sys.executable, str(DETERMINISM_GUARD)]
    print(f"\n[qa_smoke] === {title} ===")
    print("[qa_smoke] cmd:", " ".join(cmd))
    completed = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    print(f"[qa_smoke] exit_code={completed.returncode}")
    return int(completed.returncode)


def _profile_env_cmd(args_list: list[str]) -> tuple[dict, list[str]]:
    env = os.environ.copy()
    seed_parser = argparse.ArgumentParser(add_help=False)
    seed_parser.add_argument("--seed", type=int, default=3)
    seed_args, _ = seed_parser.parse_known_args(args_list)
    # Config and module-level RNG streams bind at import, before observe.main().
    env["DETERMINISTIC_SIM"] = "1"
    env["SIM_SEED"] = str(seed_args.seed)
    # Extra safety for headless environments (Windows + CI runners).
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("SDL_AUDIODRIVER", "dummy")
    return env, [sys.executable, str(OBSERVE), *args_list]


def _run_profile(args_list: list[str], *, title: str) -> int:
    env, cmd = _profile_env_cmd(args_list)
    print(f"\n[qa_smoke] === {title} ===")
    print("[qa_smoke] cmd:", " ".join(cmd))
    completed = subprocess.run(cmd, env=env, cwd=str(PROJECT_ROOT))
    print(f"[qa_smoke] exit_code={completed.returncode}")
    return int(completed.returncode)


def _run_profiles_parallel(profiles: list[tuple[str, list[str]]]) -> int:
    """Run every profile concurrently; print a one-line verdict each, full output on failure."""
    print(f"\n[qa_smoke] === smoke profiles ({len(profiles)}, parallel) ===")

    def one(item: tuple[str, list[str]]) -> tuple[str, int, float, str, str]:
        title, args_list = item
        env, cmd = _profile_env_cmd(args_list)
        t0 = time.perf_counter()
        completed = subprocess.run(
            cmd, env=env, cwd=str(PROJECT_ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        out = (completed.stdout or "") + (completed.stderr or "")
        return title, int(completed.returncode), time.perf_counter() - t0, " ".join(cmd), out

    rc = 0
    with ThreadPoolExecutor(max_workers=len(profiles)) as pool:
        for title, prc, secs, cmd_text, out in pool.map(one, profiles):
            verdict = "ok" if prc == 0 else f"FAIL rc={prc}"
            print(f"[qa_smoke]   {verdict:<10} {secs:5.1f}s  {title}")
            if prc != 0:
                print(f"[qa_smoke]   cmd: {cmd_text}")
                print(out[-6000:])
                rc = rc or prc
    print(f"[qa_smoke] exit_code={rc}")
    return rc


def _run_pytest(*, title: str, include_slow: bool) -> int:
    cmd = [sys.executable, "-m", "pytest", str(TESTS_DIR), "-q", "-rs"]
    if importlib.util.find_spec("xdist") is not None:
        # worksteal: idle workers take queued tests from busy ones, so the slow
        # soaks (sorted first by tests/conftest.py) spread across workers instead
        # of running back to back in the first worker's initial chunk.
        cmd += ["-n", "auto", "--dist", "worksteal"]
    else:
        print("[qa_smoke] WARN: pytest-xdist missing (pip install -r requirements.txt); running serially")
    if not include_slow:
        cmd += ["-m", "not slow"]
    print(f"\n[qa_smoke] === {title} ===")
    print("[qa_smoke] cmd:", " ".join(cmd))
    env = os.environ.copy()
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("SDL_AUDIODRIVER", "dummy")
    completed = subprocess.run(cmd, cwd=str(PROJECT_ROOT), env=env)
    print(f"[qa_smoke] exit_code={completed.returncode}")
    return int(completed.returncode)


def main() -> int:
    ap = argparse.ArgumentParser(description="Run headless QA smoke profiles")
    ap.add_argument("--seconds", type=float, default=12.0, help="simulation duration per profile")
    ap.add_argument("--heroes", type=int, default=10, help="number of warrior heroes (base)")
    ap.add_argument("--seed", type=int, default=3, help="rng seed")
    ap.add_argument("--realtime", action="store_true", help="advance pygame clock similarly to realtime")
    ap.add_argument("--quick", action="store_true",
                    help="fast gate: determinism guard + unit tests (no slow) + smoke profiles, all parallel")
    ap.add_argument("--full", action="store_true",
                    help="full gate: like --quick but runs the slow tests too (before a commit)")
    ap.add_argument("--llm", action="store_true", help="include mock-LLM path (single profile mode only)")
    ap.add_argument("--no-enemies", action="store_true", help="disable enemies (single profile mode only)")
    ap.add_argument("--bounty", action="store_true", help="add an explore bounty (single profile mode only)")
    ap.add_argument("--log-every", type=int, default=180, help="log cadence in ticks (single profile mode only)")
    ns = ap.parse_args()

    if not OBSERVE.exists():
        print(f"[qa_smoke] ERROR: missing {OBSERVE}")
        return 2

    if ns.quick or ns.full:
        gate_t0 = time.perf_counter()
        profiles: list[tuple[str, list[str]]] = []
        base = [
            "--seconds",
            str(ns.seconds),
            "--heroes",
            str(ns.heroes),
            "--seed",
            str(ns.seed),
            "--log-every",
            "240",
            "--qa",
        ]
        if ns.realtime:
            base.append("--realtime")

        # Include bounties so QA can assert at least one responder.
        profiles.append(("base (enemies, construction, combat, bounty)", [*base, "--bounty"]))
        profiles.append(("bounty scenario preset (responders/claim)", [*base, "--no-enemies", "--scenario", "intent_bounty"]))
        # WK2 deterministic repro (Build A): stuck detection + deterministic recovery must fire at least once.
        profiles.append(("WK2 hero_stuck_repro (stuck+recovery counters)", [*base, "--no-enemies", "--scenario", "hero_stuck_repro"]))
        profiles.append(("no-enemies (economy/shopping isolation)", [*base, "--no-enemies"]))
        profiles.append(("mock-LLM enabled (decision plumbing)", [*base, "--llm", "--realtime", "--bounty"]))
        # wk12 Chronos: speed_scaling — verify sim runs correctly at each non-pause tier.
        # Use sim-time equivalence: seconds = 12/mult so each run gets ~12 sim seconds (bounty can claim).
        for mult in (0.1, 0.25, 0.5, 1.0):
            sim_seconds = 12.0 / max(0.01, mult)
            profiles.append(
                (
                    f"speed_scaling {mult}x",
                    [
                        "--seconds", str(sim_seconds),
                        "--heroes", str(ns.heroes),
                        "--seed", str(ns.seed),
                        "--log-every", "240",
                        "--qa",
                        "--bounty",
                        "--speed-multiplier", str(mult),
                    ],
                )
            )
        # wk13 Living Interiors: interior_view — MicroViewManager enter/exit no-crash + occupancy assertions.
        profiles.append(
            ("interior_view (MicroViewManager + occupancy)", [*base, "--scenario", "interior_view"])
        )
        # wk14 Persona and Presence: quest_panel — enter_quest/exit_quest no-crash; conversation — mock request/response no-crash.
        profiles.append(
            ("quest_panel (MicroViewManager QUEST mode)", [*base, "--scenario", "quest_panel"])
        )
        profiles.append(
            ("conversation (mock request/response cycle)", [*base, "--llm", "--scenario", "conversation"])
        )
        profiles.append(
            (
                "direct_prompt_integration (WK50 Phase 2B mock + validator + exec)",
                [
                    "--seconds",
                    "1",
                    "--heroes",
                    "1",
                    "--seed",
                    str(ns.seed),
                    "--log-every",
                    "9999",
                    "--scenario",
                    "direct_prompt_integration",
                    "--no-enemies",
                ],
            )
        )

        rc = 0
        # Determinism is a release gate: fail fast if someone reintroduced wall-clock/RNG into sim logic.
        rc = _run_determinism_guard(title="determinism_guard (static)")
        if rc != 0:
            print("\n[qa_smoke] DONE:", f"FAIL (rc={rc})")
            return rc

        # Unit tests are part of the mandatory verification gate.
        if TESTS_DIR.exists():
            label = "pytest (all tests, parallel)" if ns.full else "pytest (fast tests, parallel; slow deselected)"
            rc = _run_pytest(title=label, include_slow=bool(ns.full))
            if rc != 0:
                print("\n[qa_smoke] DONE:", f"FAIL (rc={rc})")
                return rc
        else:
            print(f"\n[qa_smoke] === pytest (unit tests) ===")
            print(f"[qa_smoke] ERROR: missing test directory: {TESTS_DIR}")
            print("\n[qa_smoke] DONE: FAIL (rc=2)")
            return 2

        rc = _run_profiles_parallel(profiles)

        elapsed = time.perf_counter() - gate_t0
        print(f"\n[qa_smoke] elapsed {elapsed:.0f}s ({'full' if ns.full else 'quick'} gate)")
        print("[qa_smoke] DONE:", "PASS" if rc == 0 else f"FAIL (rc={rc})")
        return rc

    # Single-profile mode (fully configurable)
    args_list = [
        "--seconds",
        str(ns.seconds),
        "--heroes",
        str(ns.heroes),
        "--seed",
        str(ns.seed),
        "--log-every",
        str(ns.log_every),
    ]
    if ns.realtime:
        args_list.append("--realtime")
    if ns.no_enemies:
        args_list.append("--no-enemies")
    if ns.bounty:
        args_list.append("--bounty")
    if ns.llm:
        args_list.append("--llm")

    rc = _run_profile(args_list, title="custom")
    print("\n[qa_smoke] DONE:", "PASS" if rc == 0 else f"FAIL (rc={rc})")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())


