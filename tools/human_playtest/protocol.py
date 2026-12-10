"""Shared protocol helpers for the human-parity pilot bridge.

Transport: one TCP connection per command on 127.0.0.1, JSON-lines.

    client -> game : {"v": 1, "id": "<uuid>", "token": "<session token>",
                      "cmd": "<name>", "args": {...}}\\n
    game -> client : {"v": 1, "id": "<uuid>", "ok": true,  "result": {...}}\\n
                 or  {"v": 1, "id": "<uuid>", "ok": false, "error": "<msg>"}\\n

The game process publishes its port/token/pid in ``<session_dir>/session.json``
and mirrors it to ``<session_root>/current_session.json`` so the client can find
the latest session without arguments.

This module must stay import-light (stdlib only, no game/ursina imports): the
pilot client imports it on every invocation.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import uuid
from pathlib import Path

PROTOCOL_VERSION = 1

REPO_ROOT = Path(__file__).resolve().parents[2]
# docs/screenshots/ is gitignored repo-wide (generated capture artifacts).
DEFAULT_SESSION_ROOT = REPO_ROOT / "docs" / "screenshots" / "human_playtest"
CURRENT_SESSION_NAME = "current_session.json"
SESSION_FILE_NAME = "session.json"

DEFAULT_WIDTH = 1600
DEFAULT_HEIGHT = 900


class PilotError(Exception):
    """Base class for client-side failures. ``exit_code`` maps to the CLI."""

    exit_code = 1


class CommandRefused(PilotError):
    exit_code = 1


class NoSession(PilotError):
    exit_code = 2


class GameNotRunning(PilotError):
    exit_code = 2


class GameDied(PilotError):
    exit_code = 3


class CommandTimeout(PilotError):
    exit_code = 4


# ---------------------------------------------------------------------------
# Small file helpers (OneDrive-tolerant: retry transient sharing violations)
# ---------------------------------------------------------------------------

def write_json_atomic(path: os.PathLike | str, obj: dict, retries: int = 8) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, indent=2, sort_keys=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            tmp.write_text(data, encoding="utf-8")
            os.replace(tmp, path)
            return
        except OSError as exc:  # sharing violation (sync client / AV scanner)
            last_exc = exc
            time.sleep(0.05 * (attempt + 1))
    try:
        tmp.unlink(missing_ok=True)
    except OSError:
        pass
    if last_exc is not None:
        raise last_exc


def read_json(path: os.PathLike | str, retries: int = 5) -> dict | None:
    path = Path(path)
    for attempt in range(retries):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            time.sleep(0.05 * (attempt + 1))
    return None


# ---------------------------------------------------------------------------
# Process liveness (never os.kill(pid, 0) on Windows: that TERMINATES the pid)
# ---------------------------------------------------------------------------

def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    pid = int(pid)
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# ---------------------------------------------------------------------------
# Session discovery
# ---------------------------------------------------------------------------

def current_session_path(session_root: os.PathLike | str | None = None) -> Path:
    root = Path(session_root) if session_root else DEFAULT_SESSION_ROOT
    return root / CURRENT_SESSION_NAME


def load_session(session: os.PathLike | str | None = None) -> dict:
    """Resolve a session dict from a session dir, a session.json path, or 'current'."""
    if session:
        p = Path(session)
        if p.is_dir():
            p = p / SESSION_FILE_NAME
        info = read_json(p)
        if info is None:
            raise NoSession(f"no session file at {p}")
        return info
    pointer = current_session_path()
    info = read_json(pointer)
    if info is None:
        raise NoSession(
            f"no current session ({pointer} missing). Start one with: "
            r".venv\Scripts\python.exe tools\human_playtest\pilot.py start"
        )
    # The pointer may lag the live session file; prefer the live one.
    live = read_json(Path(info.get("session_dir", "")) / SESSION_FILE_NAME) if info.get("session_dir") else None
    return live or info


# ---------------------------------------------------------------------------
# Client request
# ---------------------------------------------------------------------------

def _recv_line(sock: socket.socket, deadline: float, pid: int | None, poll: float = 1.0) -> bytes:
    buf = bytearray()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            if pid and not pid_alive(pid):
                raise GameDied(f"game process {pid} exited while the command was running")
            raise CommandTimeout("no reply from the game before the client timeout")
        sock.settimeout(min(poll, remaining))
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            if pid and not pid_alive(pid):
                raise GameDied(f"game process {pid} exited while the command was running")
            continue
        except OSError as exc:
            if pid and not pid_alive(pid):
                raise GameDied(f"game process {pid} exited while the command was running") from exc
            raise GameDied(f"connection to the game broke: {exc}") from exc
        if not chunk:
            if pid and not pid_alive(pid):
                raise GameDied(f"game process {pid} exited while the command was running")
            raise GameDied("the game closed the connection without replying")
        buf.extend(chunk)
        nl = buf.find(b"\n")
        if nl >= 0:
            return bytes(buf[:nl])


def send_command(info: dict, cmd: str, args: dict | None = None, timeout: float = 60.0) -> dict:
    """Send one command to the running game and block until its reply.

    Raises GameNotRunning / GameDied / CommandTimeout / CommandRefused.
    Returns the ``result`` dict on success.
    """
    pid = info.get("pid")
    port = info.get("port")
    status = str(info.get("status", ""))
    if status in ("exited", "crashed"):
        raise GameNotRunning(
            f"session {info.get('session_dir')} has status '{status}'"
            f" ({info.get('exit_reason', 'no reason recorded')})"
        )
    if pid and not pid_alive(pid):
        raise GameNotRunning(
            f"game process {pid} is not running (session {info.get('session_dir')},"
            f" last status '{status}'). Check game.log in the session dir."
        )
    if not port:
        raise GameNotRunning(f"session {info.get('session_dir')} has no port yet (status '{status}')")
    req_id = uuid.uuid4().hex[:12]
    payload = {
        "v": PROTOCOL_VERSION,
        "id": req_id,
        "token": info.get("token", ""),
        "cmd": cmd,
        "args": args or {},
    }
    deadline = time.monotonic() + float(timeout)
    try:
        sock = socket.create_connection(("127.0.0.1", int(port)), timeout=5.0)
    except OSError as exc:
        if pid and not pid_alive(pid):
            raise GameNotRunning(f"game process {pid} is not running") from exc
        raise GameNotRunning(f"cannot connect to the game on port {port}: {exc}") from exc
    try:
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        line = _recv_line(sock, deadline, pid)
    finally:
        try:
            sock.close()
        except OSError:
            pass
    try:
        resp = json.loads(line.decode("utf-8"))
    except ValueError as exc:
        raise PilotError(f"malformed reply from the game: {line[:200]!r}") from exc
    if resp.get("id") not in (req_id, None):
        raise PilotError("reply id mismatch")
    if not resp.get("ok", False):
        raise CommandRefused(str(resp.get("error", "command failed")))
    return resp.get("result", {}) or {}
