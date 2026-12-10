#!/usr/bin/env python3
"""Boot the REAL Kingdom game (Ursina renderer, real HUD) with the pilot bridge attached.

Same startup path as ``main.py --renderer ursina --no-llm``; the bridge wraps
window creation, the pointer device, the per-frame loop and the sim tick from
outside (see bridge.py). Zero edits to game/, ai/, config.py, main.py.

Usually launched by the client (``pilot.py start``), which waits until the
session is ready. Direct launch (foreground, logs to this console):

    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot_game.py
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot_game.py --windowed --pace realtime
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot_game.py --fullscreen   # monitor-sized view; coords stay 1600x900

The session directory (frames/, session.json, transcript.jsonl, referee.jsonl)
defaults to docs/screenshots/human_playtest/<UTC stamp>_<pace>/ (gitignored).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Kingdom Sim with the human-parity pilot bridge attached.")
    ap.add_argument("--pace", choices=("step", "realtime"), default="step",
                    help="step: world frozen between commands, 'step N' advances (default). "
                         "realtime: game runs continuously; frames sample it live.")
    view = ap.add_mutually_exclusive_group()
    view.add_argument("--offscreen", dest="windowed", action="store_false",
                      help="render to an offscreen buffer - no window on the desktop (default)")
    view.add_argument("--windowed", dest="windowed", action="store_true",
                      help="show the game window so a human can watch (real mouse/keyboard input is disabled)")
    view.add_argument("--fullscreen", dest="fullscreen", action="store_true",
                      help="show the game fullscreen on the primary monitor for a human to watch: a borderless "
                           "monitor-sized view mirroring the unchanged 1600x900 game buffer (no display-mode "
                           "change; the view has no input devices)")
    ap.set_defaults(windowed=False, fullscreen=False)
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--session-dir", default="", help="session directory (default: auto under --session-root)")
    ap.add_argument("--session-root", default="", help="parent of auto session dirs (default docs/screenshots/human_playtest)")
    ap.add_argument("--session-name", default="", help="suffix for the auto session dir name")
    ap.add_argument("--annotate", action="store_true", help="mark the last click + pointer on every captured frame")
    ap.add_argument("--audio", action="store_true", help="real audio (default: silent - SDL dummy + Panda null audio)")
    ap.add_argument("--llm", action="store_true", help="enable LLM heroes (default: --no-llm, BasicAI only)")
    ap.add_argument("--provider", default="", help="LLM provider when --llm (passed to main.py)")
    ap.add_argument("--playtest-start", action="store_true", help="KINGDOM_PLAYTEST_START=1 (quick-start kingdom with heroes)")
    ap.add_argument("--seed", type=int, default=None, help="SIM_SEED for the session")
    ap.add_argument("--returning-player", action="store_true",
                    help="do not force the first-run experience (default forces it and never writes the first-run marker)")
    ap.add_argument("--fps-overlay", action="store_true", help="show Ursina's FPS counter (default: off in step pace)")
    ap.add_argument("--allow-dev", action="store_true",
                    help="permit developer overlays (F1/F2/F4) and '/' console commands (off = no-cheat boundary)")
    ap.add_argument("--oracle", action="store_true",
                    help="PRIVILEGED selftest hook: enables the 'oracle' command (hero screen positions). Never for real play.")
    ap.add_argument("--warmup-frames", type=int, default=120)
    return ap.parse_args(argv)


def _resolve_session_dir(ns: argparse.Namespace) -> tuple[Path, Path]:
    from tools.human_playtest import protocol as P

    root = Path(ns.session_root).resolve() if ns.session_root else P.DEFAULT_SESSION_ROOT
    if ns.session_dir:
        sdir = Path(ns.session_dir).resolve()
        if not ns.session_root:
            root = sdir.parent
    else:
        stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        name = f"{stamp}_{ns.pace}" + (f"_{ns.session_name}" if ns.session_name else "")
        sdir = root / name
    sdir.mkdir(parents=True, exist_ok=True)
    return sdir, root


def main(argv=None) -> int:
    ns = parse_args(argv)
    os.chdir(ROOT)
    # Run as a script, sys.path[0] is this package dir; game imports must resolve
    # from the repo root only (no accidental shadowing by bridge/protocol modules).
    here = Path(__file__).resolve().parent
    sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != here]
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    # --- environment BEFORE any game/ursina/config import -----------------------
    if not ns.audio:
        os.environ["SDL_AUDIODRIVER"] = "dummy"   # Jaimie's silent-testing rule
    if not ns.returning_player:
        os.environ["KINGDOM_FORCE_FIRST_RUN"] = "1"  # first-time-player UX; never persists the marker
    if ns.pace == "step" and not ns.fps_overlay:
        os.environ["KINGDOM_URSINA_FPS_OVERLAY"] = "0"  # bridge-paced FPS would be meaningless
    elif ns.fps_overlay:
        os.environ["KINGDOM_URSINA_FPS_OVERLAY"] = "1"
    if ns.playtest_start:
        os.environ["KINGDOM_PLAYTEST_START"] = "1"
    if ns.seed is not None:
        os.environ["SIM_SEED"] = str(int(ns.seed))
    # ursina.application.asset_folder = Path(sys.argv[0]).parent at ursina import time,
    # and main.py parses sys.argv - so this must be main.py's argv before any import.
    game_argv = [str(ROOT / "main.py"), "--renderer", "ursina"]
    if ns.llm:
        if ns.provider:
            game_argv += ["--provider", ns.provider]
    else:
        game_argv.append("--no-llm")
    sys.argv = game_argv
    # Panda3D derives $MAIN_DIR (first model-path entry) from the __main__ script.
    # The game's relative asset paths (e.g. assets/models/environment/tree_*.obj)
    # resolve against it, so it must be the repo root exactly as under main.py.
    from panda3d.core import ExecutionEnvironment, Filename

    ExecutionEnvironment.setEnvironmentVariable("MAIN_DIR", Filename.fromOsSpecific(str(ROOT)).getFullpath())

    session_dir, session_root = _resolve_session_dir(ns)
    ns.session_dir = str(session_dir)
    ns.session_root = str(session_root)

    from tools.human_playtest.bridge import PilotBridge

    bridge = PilotBridge(ns)
    bridge.install_pre_boot()
    print(f"[pilot] session dir: {session_dir}", flush=True)
    print(f"[pilot] booting real game: {' '.join(game_argv[1:])} pace={ns.pace} "
          f"window={'fullscreen' if ns.fullscreen else ('windowed' if ns.windowed else 'offscreen')} "
          f"{ns.width}x{ns.height}", flush=True)

    reason, crashed, code = "game loop returned", False, 0
    try:
        import main as kingdom_main

        kingdom_main.main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        reason = "quit" if code == 0 else f"exit code {code}"
        if bridge._stopping.is_set():
            reason = "quit command"
    except BaseException as exc:  # noqa: BLE001 - record any crash for the pilot
        crashed, code = True, 1
        reason = f"crashed: {type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        bridge.shutdown(reason, crashed=crashed)
    print(f"[pilot] exit: {reason}", flush=True)
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
