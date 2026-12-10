#!/usr/bin/env python3
"""Pilot client: send ONE command to the running pilot game and print a JSON reply.

Every invocation blocks until the game acknowledges (or reports clearly that the
game process is gone / not answering). See PILOT.md for the full manual.

    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py start            # boot + wait until ready
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py frame            # -> PNG path
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py click 812 455 --frame
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py key enter
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py step 2
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py quit
    .venv\\Scripts\\python.exe tools\\human_playtest\\pilot.py selftest         # scripted smoke; nonzero on failure

Exit codes: 0 ok | 1 refused / bad arguments | 2 no session / game not running |
            3 game died during the command | 4 timed out waiting for the game
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tools.human_playtest import protocol as P  # noqa: E402

PILOT_GAME = _HERE / "pilot_game.py"
VENV_PY = _ROOT / ".venv" / "Scripts" / "python.exe"


def _out(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, default=str) + "\n")
    sys.stdout.flush()


def _game_python() -> str:
    return str(VENV_PY) if VENV_PY.is_file() else sys.executable


# ---------------------------------------------------------------------------
# local image helpers (no game round-trip)
# ---------------------------------------------------------------------------

def make_grid(png: str, step: int = 100) -> str:
    from PIL import Image, ImageDraw

    src = Path(png)
    img = Image.open(src).convert("RGB")
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    w, h = img.size
    for x in range(0, w, step):
        major = x % (step * 2) == 0
        d.line((x, 0, x, h), fill=(255, 255, 0, 110 if major else 60), width=1)
        d.text((x + 2, 2), str(x), fill=(255, 255, 0, 255))
        d.text((x + 2, h - 12), str(x), fill=(255, 255, 0, 255))
    for y in range(0, h, step):
        major = y % (step * 2) == 0
        d.line((0, y, w, y), fill=(255, 255, 0, 110 if major else 60), width=1)
        d.text((2, y + 2), str(y), fill=(255, 255, 0, 255))
        d.text((w - 30, y + 2), str(y), fill=(255, 255, 0, 255))
    out = Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
    dst = src.with_name(f"{src.stem}_grid{step}.png")
    out.save(dst, compress_level=3)
    return str(dst)


def make_zoom(png: str, x: int, y: int, w: int, h: int, scale: int = 3) -> dict:
    from PIL import Image

    src = Path(png)
    img = Image.open(src).convert("RGB")
    W, H = img.size
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(W, x0 + int(w)), min(H, y0 + int(h))
    if x1 <= x0 or y1 <= y0:
        raise P.CommandRefused("zoom box is empty / outside the image")
    s = max(1, min(8, int(scale)))
    crop = img.crop((x0, y0, x1, y1)).resize(((x1 - x0) * s, (y1 - y0) * s), Image.Resampling.NEAREST)
    dst = src.with_name(f"{src.stem}_zoom_{x0}_{y0}_{x1 - x0}x{y1 - y0}_s{s}.png")
    crop.save(dst, compress_level=3)
    return {"path": str(dst), "box": [x0, y0, x1 - x0, y1 - y0], "scale": s,
            "to_frame": f"frame_x = {x0} + zoom_x/{s}; frame_y = {y0} + zoom_y/{s}"}


# ---------------------------------------------------------------------------
# session start / wait
# ---------------------------------------------------------------------------

def _tail(path: Path, n: int = 25) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return lines[-n:]
    except OSError:
        return []


def wait_ready(session_dir: Path, pid: int | None, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    sfile = session_dir / P.SESSION_FILE_NAME
    while time.monotonic() < deadline:
        info = P.read_json(sfile)
        if info:
            pid = pid or info.get("pid")
            st = info.get("status")
            if st == "ready":
                return info
            if st in ("exited", "crashed"):
                raise P.GameNotRunning(f"game {st} during boot: {info.get('exit_reason')}")
        if pid and not P.pid_alive(pid):
            raise P.GameNotRunning(f"game process {pid} exited during boot")
        time.sleep(0.5)
    raise P.CommandTimeout(f"game not ready after {timeout:.0f}s")


def start_game(ns: argparse.Namespace) -> dict:
    root = Path(ns.session_root).resolve() if ns.session_root else P.DEFAULT_SESSION_ROOT
    stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    name = f"{stamp}_{ns.pace}" + (f"_{ns.session_name}" if ns.session_name else "")
    session_dir = root / name
    session_dir.mkdir(parents=True, exist_ok=True)
    cmd = [_game_python(), str(PILOT_GAME), "--session-dir", str(session_dir), "--pace", ns.pace,
           "--width", str(ns.width), "--height", str(ns.height)]
    if getattr(ns, "fullscreen", False):
        cmd.append("--fullscreen")
    else:
        cmd.append("--windowed" if ns.windowed else "--offscreen")
    for flag in ("annotate", "audio", "llm", "playtest_start", "returning_player", "fps_overlay",
                 "allow_dev", "oracle"):
        if getattr(ns, flag, False):
            cmd.append("--" + flag.replace("_", "-"))
    if ns.seed is not None:
        cmd += ["--seed", str(ns.seed)]
    if ns.llm and ns.provider:
        cmd += ["--provider", ns.provider]
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    log_path = session_dir / "game.log"
    log = open(log_path, "w", encoding="utf-8", errors="replace")
    kwargs: dict = {"cwd": str(_ROOT), "env": env, "stdin": subprocess.DEVNULL, "stdout": log,
                    "stderr": subprocess.STDOUT, "close_fds": True}
    proc = None
    if sys.platform == "win32":
        base_flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        for flags in (base_flags | 0x01000000, base_flags):  # try CREATE_BREAKAWAY_FROM_JOB first
            try:
                proc = subprocess.Popen(cmd, creationflags=flags, **kwargs)
                break
            except OSError:
                proc = None
        if proc is None:
            proc = subprocess.Popen(cmd, **kwargs)
    else:
        proc = subprocess.Popen(cmd, start_new_session=True, **kwargs)
    log.close()
    try:
        info = wait_ready(session_dir, proc.pid, ns.timeout)
    except P.PilotError as exc:
        exc.args = (f"{exc}; game.log tail:\n" + "\n".join(_tail(log_path)),)
        raise
    return {"started": True, "session_dir": str(session_dir), "pid": info.get("pid"), "port": info.get("port"),
            "pace": info.get("pace"), "window": info.get("window"), "resolution": info.get("resolution"),
            "game_log": str(log_path), "frames_dir": info.get("frames_dir")}


def kill_game(info: dict) -> dict:
    pid = info.get("pid")
    if not pid or not P.pid_alive(pid):
        return {"killed": False, "note": f"pid {pid} not running"}
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        os.kill(int(pid), 9)
    time.sleep(0.5)
    try:
        info2 = dict(info)
        info2.update({"status": "crashed", "exit_reason": "killed by pilot.py kill"})
        P.write_json_atomic(Path(info["session_dir"]) / P.SESSION_FILE_NAME, info2)
    except Exception:
        pass
    return {"killed": not P.pid_alive(pid), "pid": pid}


# ---------------------------------------------------------------------------
# command dispatch
# ---------------------------------------------------------------------------

def _timeout_for(cmd: str, args: dict, override: float | None) -> float:
    if override:
        return float(override)
    if cmd in ("step", "wait"):
        amt = str(args.get("amount", "1")).lower().rstrip("s")
        try:
            secs = float(amt[:-1]) / 20.0 if amt.endswith("t") else float(amt)
        except ValueError:
            secs = 1.0
        return 90.0 + secs * 12.0
    if cmd == "hold":
        return 60.0 + float(args.get("seconds", 1.0)) * 12.0
    return 90.0


def build_args(ns: argparse.Namespace) -> tuple[str, dict]:
    c = ns.cmd
    if c == "frame":
        return c, {"annotate": bool(ns.annotate)}
    if c == "move":
        return c, {"x": ns.x, "y": ns.y}
    if c == "click":
        return c, {"x": ns.x, "y": ns.y, "button": ns.button}
    if c == "dclick":
        return c, {"x": ns.x, "y": ns.y}
    if c == "drag":
        return c, {"x1": ns.x1, "y1": ns.y1, "x2": ns.x2, "y2": ns.y2, "button": ns.button, "frames": ns.frames}
    if c == "wheel":
        return c, {"notches": ns.notches}
    if c in ("key", "keydown", "keyup"):
        return c, {"key": ns.key}
    if c == "hold":
        return c, {"key": ns.key, "seconds": ns.seconds}
    if c == "text":
        return c, {"text": ns.text}
    if c in ("step", "wait"):
        return c, {"amount": ns.amount, "annotate": bool(getattr(ns, "annotate", False))}
    return c, {}


def run_command(ns: argparse.Namespace) -> int:
    info = P.load_session(ns.session)
    cmd, args = build_args(ns)
    result = P.send_command(info, cmd, args, timeout=_timeout_for(cmd, args, ns.timeout))
    out = {"ok": True, "cmd": cmd, "result": result}
    if getattr(ns, "grid", 0) and result.get("path"):
        out["grid_path"] = make_grid(result["path"], ns.grid)
    if getattr(ns, "frame", False) and cmd not in ("frame", "step", "wait", "quit", "status"):
        fr = P.send_command(info, "frame", {"annotate": bool(getattr(ns, "annotate", False))}, timeout=90.0)
        out["frame"] = fr
        if getattr(ns, "grid", 0):
            out["grid_path"] = make_grid(fr["path"], ns.grid)
    if cmd == "quit":
        pid = info.get("pid")
        deadline = time.monotonic() + 30.0
        while pid and P.pid_alive(pid) and time.monotonic() < deadline:
            time.sleep(0.25)
        out["exited"] = not (pid and P.pid_alive(pid))
    _out(out)
    return 0


# ---------------------------------------------------------------------------
# selftest: the scripted acceptance smoke (oracle stands in for the pilot's eyes)
# ---------------------------------------------------------------------------

def _diff_fraction(a: str, b: str, thresh: int = 24) -> float:
    from PIL import Image, ImageChops

    A = Image.open(a).convert("L")
    B = Image.open(b).convert("L")
    if A.size != B.size:
        return 1.0
    hist = ImageChops.difference(A, B).histogram()
    return sum(hist[thresh:]) / float(A.size[0] * A.size[1])


def _view_vs_frame(view_png: str, frame_png: str, content_rect) -> dict:
    """Downscale the view's content area to the frame size and compare (0..255 mean abs diff)."""
    from PIL import Image, ImageChops, ImageStat

    V = Image.open(view_png).convert("RGB")
    F = Image.open(frame_png).convert("RGB")
    if content_rect:
        x, y, w, h = content_rect
        V = V.crop((x, y, x + w, y + h))
    V = V.resize(F.size, Image.Resampling.BILINEAR)
    diff = ImageStat.Stat(ImageChops.difference(V, F).convert("L")).mean[0]
    bright = ImageStat.Stat(V.convert("L")).mean[0]
    return {"mean_abs_diff": round(diff, 2), "view_mean_brightness": round(bright, 1)}


def run_selftest(ns: argparse.Namespace) -> int:
    checks: list[dict] = []
    evidence: dict[str, str] = {}

    def check(name: str, ok: bool, detail=None) -> bool:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"[selftest] {'PASS' if ok else 'FAIL'} {name} {'' if detail is None else detail}", flush=True)
        return bool(ok)

    start_ns = argparse.Namespace(
        session_root=ns.session_root, pace="step", windowed=ns.windowed, fullscreen=ns.fullscreen,
        width=1600, height=900,
        annotate=True, audio=False, llm=False, provider="", playtest_start=True, returning_player=False,
        fps_overlay=False, allow_dev=False, oracle=True, seed=ns.seed,
        session_name="selftest_fullscreen" if ns.fullscreen else "selftest",
        timeout=ns.timeout,
    )
    info = None
    exit_code = 1
    try:
        started = start_game(start_ns)
        check("boot: game ready (step pace)", True, started["session_dir"])
        info = P.load_session(started["session_dir"])
        send = lambda c, a=None, t=120.0: P.send_command(info, c, a or {}, timeout=t)  # noqa: E731

        st = send("status")
        check("status: fixed 1600x900", st.get("resolution") == [1600, 900], st.get("resolution"))
        if ns.fullscreen:
            view = st.get("view") or {}
            mon = view.get("monitor") or {}
            check("fullscreen: monitor-sized view open; game buffer stays 1600x900 offscreen",
                  st.get("window") == "fullscreen" and view.get("state") == "open"
                  and st.get("window_type") == "offscreen" and mon.get("width", 0) > 0,
                  {"window": st.get("window"), "window_type": st.get("window_type"), "view": view})
        check("status: step pace + welcome card pauses sim", st.get("pace") == "step" and st.get("sim_paused") is True,
              {"pace": st.get("pace"), "sim_paused": st.get("sim_paused")})

        f0 = send("frame")
        evidence["01_boot_welcome_card"] = f0["path"]
        check("frame: PNG written at 1600x900", Path(f0["path"]).is_file() and f0.get("size") == [1600, 900], f0["path"])

        send("key", {"key": "enter"})   # real hotkey: welcome card Begin
        st = send("status")
        check("key enter: welcome card dismissed, sim unpaused", st.get("sim_paused") is False,
              {"sim_paused": st.get("sim_paused"), "speed": st.get("speed_label")})

        t0 = send("status")["sim"]["tick"]
        time.sleep(1.5)
        t1 = send("status")["sim"]["tick"]
        check("step pace: sim frozen while the pilot thinks", t0 == t1, {"tick_before": t0, "tick_after": t1})

        s = send("step", {"amount": "2"}, 300.0)
        evidence["02_after_step2"] = s["path"]
        check("step 2: sim advanced and frame captured", s["step"]["ticks_advanced"] > 0, s["step"])

        target = None
        for attempt in range(4):
            orc = send("oracle")
            if orc.get("heroes"):
                target = orc["heroes"][0]
                break
            send("key", {"key": "space"})
            send("step", {"amount": "1"}, 300.0)
        if not check("oracle: a clickable hero is on screen", target is not None, target):
            raise RuntimeError("no hero on screen")
        hx, hy = target["px"]

        send("move", {"x": 800, "y": 450} if abs(hx - 800) > 60 or abs(hy - 450) > 60 else {"x": 300, "y": 300})
        fa = send("frame")
        evidence["03_before_hero_click"] = fa["path"]
        send("click", {"x": hx, "y": hy, "button": "left"})
        fb = send("frame")
        evidence["04_after_hero_click"] = fb["path"]
        sel = send("oracle").get("selected_hero_id")
        check("click hero: engine selected the clicked hero", sel == target["id"], {"clicked": target, "selected": sel})
        frac = _diff_fraction(fa["path"], fb["path"])
        check("click hero: frame visibly changed (selection UI)", frac > 0.002, {"changed_fraction": round(frac, 5)})

        send("key", {"key": "backtick"})   # real hotkey: pause toggle
        st = send("status")
        fc = send("frame")
        evidence["05_after_pause_hotkey"] = fc["path"]
        check("key backtick: speed control paused", st.get("speed_multiplier") == 0.0 and st.get("sim_paused") is True,
              {"speed": st.get("speed_label"), "mult": st.get("speed_multiplier")})
        frac2 = _diff_fraction(fb["path"], fc["path"], thresh=16)
        check("key backtick: frame visibly changed (speed widget)", frac2 > 0.00002, {"changed_fraction": round(frac2, 6)})

        # Coordinate contract: click the speed widget's '>>>' (Normal) button at the
        # position documented in PILOT.md - it must resume the game at Normal.
        send("click", {"x": 1428, "y": 784, "button": "left"})
        st = send("status")
        fd = send("frame")
        evidence["06_documented_hud_click_normal"] = fd["path"]
        check("documented HUD coords: click '>>>' at (1428,784) resumes Normal",
              st.get("speed_label") == "Normal" and st.get("sim_paused") is False,
              {"speed": st.get("speed_label"), "sim_paused": st.get("sim_paused")})

        if ns.fullscreen:
            vs = send("viewshot")
            evidence["07_fullscreen_view_monitor_res"] = vs["path"]
            mon = (vs.get("view") or {}).get("monitor") or {}
            vstat = _view_vs_frame(vs["path"], fd["path"], (vs.get("view") or {}).get("content_rect_px"))
            check("fullscreen: view PNG is monitor-sized and mirrors the 1600x900 frame",
                  vs.get("size") == [mon.get("width"), mon.get("height")] and vstat["mean_abs_diff"] < 12.0,
                  {"view_size": vs.get("size"), **vstat})

        q = send("quit")
        pid = info.get("pid")
        deadline = time.monotonic() + 30.0
        while pid and P.pid_alive(pid) and time.monotonic() < deadline:
            time.sleep(0.25)
        final = P.read_json(Path(info["session_dir"]) / P.SESSION_FILE_NAME) or {}
        check("quit: process exited cleanly", not P.pid_alive(pid) and final.get("status") == "exited",
              {"status": final.get("status"), "reason": final.get("exit_reason"), "quit_reply": bool(q)})
        exit_code = 0 if all(c["ok"] for c in checks) else 1
    except P.PilotError as exc:
        check("selftest aborted", False, f"{type(exc).__name__}: {exc}")
    except Exception as exc:
        check("selftest aborted", False, f"{type(exc).__name__}: {exc}")
    finally:
        if info and info.get("pid") and P.pid_alive(info.get("pid")):
            kill_game(info)
    _out({"ok": exit_code == 0, "selftest": checks, "evidence": evidence,
          "session_dir": (info or {}).get("session_dir")})
    return exit_code


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--session", default=None, help="session dir (default: current_session.json)")
    common.add_argument("--timeout", type=float, default=None, help="client timeout seconds")
    common.add_argument("--frame", action="store_true", help="capture a frame after the command succeeds")
    common.add_argument("--annotate", action="store_true", help="mark last click + pointer on the captured frame")
    common.add_argument("--grid", type=int, default=0, metavar="N", help="also write a copy with an N-px coordinate grid")

    ap = argparse.ArgumentParser(description="Kingdom pilot client (see tools/human_playtest/PILOT.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_start_opts(p):
        p.add_argument("--pace", choices=("step", "realtime"), default="step")
        g = p.add_mutually_exclusive_group()
        g.add_argument("--windowed", dest="windowed", action="store_true")
        g.add_argument("--offscreen", dest="windowed", action="store_false")
        g.add_argument("--fullscreen", dest="fullscreen", action="store_true",
                       help="fullscreen view on the primary monitor (coordinates stay 1600x900)")
        p.set_defaults(windowed=False, fullscreen=False)
        p.add_argument("--width", type=int, default=P.DEFAULT_WIDTH)
        p.add_argument("--height", type=int, default=P.DEFAULT_HEIGHT)
        p.add_argument("--audio", action="store_true")
        p.add_argument("--llm", action="store_true")
        p.add_argument("--provider", default="")
        p.add_argument("--playtest-start", action="store_true")
        p.add_argument("--returning-player", action="store_true")
        p.add_argument("--fps-overlay", action="store_true")
        p.add_argument("--allow-dev", action="store_true")
        p.add_argument("--oracle", action="store_true", help=argparse.SUPPRESS)
        p.add_argument("--seed", type=int, default=None)
        p.add_argument("--session-root", default="")
        p.add_argument("--session-name", default="")

    p = sub.add_parser("start", parents=[common], help="boot the real game with the bridge; wait until ready")
    add_start_opts(p)
    sub.add_parser("wait-ready", parents=[common], help="wait until the current session is ready")
    sub.add_parser("status", parents=[common], help="resolution / pace / speed / paused / pointer / clocks")
    sub.add_parser("frame", parents=[common], help="capture the current rendered frame to a PNG")
    p = sub.add_parser("move", parents=[common], help="move the pointer (hover)")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p = sub.add_parser("click", parents=[common], help="move + click a mouse button")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.add_argument("button", nargs="?", default="left", choices=("left", "right", "middle"))
    p = sub.add_parser("dclick", parents=[common], help="double-click (left) - e.g. follow a hero")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p = sub.add_parser("drag", parents=[common], help="press at P1, move to P2, release")
    for k in ("x1", "y1", "x2", "y2"):
        p.add_argument(k, type=int)
    p.add_argument("button", nargs="?", default="left", choices=("left", "right", "middle"))
    p.add_argument("--frames", type=int, default=12, help="frames spent moving (default 12 = 0.2 s)")
    p = sub.add_parser("wheel", parents=[common], help="mouse wheel notches (+ up/zoom in, - down/zoom out)")
    p.add_argument("notches", type=int)
    for name, hlp in (("key", "press + release a key (modifiers: shift+b, ctrl+b)"),
                      ("keydown", "press and keep holding a key"),
                      ("keyup", "release a held key")):
        p = sub.add_parser(name, parents=[common], help=hlp)
        p.add_argument("key")
    p = sub.add_parser("hold", parents=[common], help="hold a key for N seconds of play (e.g. hold w 1.5)")
    p.add_argument("key")
    p.add_argument("seconds", type=float)
    p = sub.add_parser("text", parents=[common], help="type text on the keyboard (only into an open text field!)")
    p.add_argument("text")
    for name in ("step", "wait"):
        p = sub.add_parser(name, parents=[common], help="let play time pass then capture a frame: '2' = 2 s, '40t' = 40 sim ticks")
        p.add_argument("amount", nargs="?", default="1")
    sub.add_parser("viewshot", parents=[common],
                   help="--fullscreen sessions: save what the human sees (monitor resolution; not for clicking)")
    sub.add_parser("quit", parents=[common], help="quit the game cleanly")
    sub.add_parser("kill", parents=[common], help="force-kill a hung game process")
    p = sub.add_parser("zoom", help="LOCAL: crop + upscale a region of a PNG for close inspection")
    p.add_argument("png")
    for k in ("x", "y", "w", "h"):
        p.add_argument(k, type=int)
    p.add_argument("--scale", type=int, default=3)
    p = sub.add_parser("grid", help="LOCAL: write a copy of a PNG with a labelled pixel grid")
    p.add_argument("png")
    p.add_argument("--step", type=int, default=100)
    p = sub.add_parser("selftest", help="scripted acceptance smoke (boots its own session); nonzero on failure")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--windowed", action="store_true")
    g.add_argument("--fullscreen", action="store_true", help="run the smoke in a --fullscreen session")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--session-root", default="")
    p.add_argument("--timeout", type=float, default=300.0, help="boot timeout seconds")
    return ap


def main(argv=None) -> int:
    ns = build_parser().parse_args(argv)
    try:
        if ns.cmd == "start":
            if ns.timeout is None:
                ns.timeout = 300.0
            _out({"ok": True, "cmd": "start", "result": start_game(ns)})
            return 0
        if ns.cmd == "wait-ready":
            info = P.load_session(ns.session)
            ready = wait_ready(Path(info["session_dir"]), info.get("pid"), ns.timeout or 300.0)
            _out({"ok": True, "cmd": "wait-ready", "result": {k: ready.get(k) for k in
                  ("session_dir", "pid", "port", "pace", "window", "resolution", "status")}})
            return 0
        if ns.cmd == "kill":
            _out({"ok": True, "cmd": "kill", "result": kill_game(P.load_session(ns.session))})
            return 0
        if ns.cmd == "zoom":
            _out({"ok": True, "cmd": "zoom", "result": make_zoom(ns.png, ns.x, ns.y, ns.w, ns.h, ns.scale)})
            return 0
        if ns.cmd == "grid":
            _out({"ok": True, "cmd": "grid", "result": {"path": make_grid(ns.png, ns.step)}})
            return 0
        if ns.cmd == "selftest":
            return run_selftest(ns)
        return run_command(ns)
    except P.PilotError as exc:
        _out({"ok": False, "cmd": ns.cmd, "error": str(exc), "error_type": type(exc).__name__})
        return exc.exit_code
    except KeyboardInterrupt:
        _out({"ok": False, "cmd": ns.cmd, "error": "interrupted"})
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
