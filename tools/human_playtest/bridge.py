"""In-game side of the human-parity pilot bridge (runs inside the game process).

ZERO game-code edits: everything here attaches from outside at runtime.

Seams used (all read-only to game files):

* Window: ``game.graphics.ursina_app.Ursina`` (the module-level name UrsinaApp
  calls) is wrapped to inject ``size=(W, H)`` and ``window_type``
  ('offscreen' | 'onscreen'). An offscreen buffer never emits Panda's
  ``aspectRatioChanged`` window event, so the one-time UI-lens sizing a real
  window gets on open is fired explicitly (``window.update_aspect_ratio()``).
* Pointer: the pilot owns a virtual pointing device. Ursina's ``Mouse.x/.y/
  .position`` class properties (normally read from the OS pointer through
  ``base.win.get_pointer``) return the pilot pointer, and ``Mouse.update``
  computes velocity/delta from it (RMB-orbit / MMB-pan need velocity). The
  OS cursor is never read or moved (no SendInput).
* Input injection: Panda3D messenger events - exactly what a real
  ButtonThrower throws - into Ursina's FIRST handler ``Ursina.input``:
  ``buttonDown``/``buttonUp`` (mouse1-3, wheel_up/down, named keys),
  ``raw-<k>``/``raw-<k>-up`` (letters/digits; Ursina only accepts these raw),
  and ``keystroke`` (text). Downstream (held_keys, ``__main__.input`` ->
  ``ursina_app_input._handle_ursina_input`` -> deferred click queue ->
  ``game/input/mouse.py`` / ``keyboard.py``, entity inputs, ``mouse.input``) is
  byte-identical to human play.
* Frame pacing: ``game.graphics.ursina_app_frame.run_frame`` (module attribute
  looked up per frame by UrsinaApp.run's update shim) is wrapped so the bridge
  decides which loop iterations run a game frame, and a Panda task at sort 55
  (after igLoop@50 renders) drives command jobs and captures PNGs.
* Step pacing: ``engine.tick_simulation`` is wrapped on the INSTANCE so input /
  observation frames pass dt=0 (events, camera, HUD still process - the sim
  accumulator does not grow), while ``step`` frames pass the real fixed dt.
  The Panda clock runs in non-real-time mode (dt == 1/60 every frame) and
  ``pygame.time.get_ticks`` (HUD message/toast timers only - the sim never
  reads it) is virtualized to advance 1000/60 ms per game frame, so the world
  is genuinely frozen while the pilot thinks.

The pilot channel returns ONLY pixels, pointer, resolution, clocks and
paused/speed state. Privileged sim data goes to referee.jsonl (referee.py).
"""
from __future__ import annotations

import hmac
import json
import os
import queue
import secrets
import socket
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from tools.human_playtest import protocol as P
from tools.human_playtest.referee import RefereeLog

FRAME_HZ = 60
FRAME_DT = 1.0 / FRAME_HZ

MOVE_SETTLE_FRAMES = 3     # pointer arrives, hover/preview update before anything else
CLICK_HOLD_FRAMES = 2      # ~33 ms button hold
CLICK_SETTLE_FRAMES = 6    # panels/selection rings draw
KEY_SETTLE_FRAMES = 6
WHEEL_SETTLE_FRAMES = 15   # displayed-zoom easing
WARMUP_FRAMES = 120        # world/terrain build + camera settle before 'ready'
MAX_STEP_SECONDS = 600.0
MAX_HOLD_SECONDS = 30.0
MAX_WHEEL_NOTCHES = 20
MAX_DRAG_FRAMES = 240
MAX_TEXT_CHARS = 200
IDLE_BLOCK_OFFSCREEN_S = 0.10
IDLE_BLOCK_WINDOWED_S = 0.05

# --- key vocabulary ---------------------------------------------------------------
# Ursina only honours letters/digits via Panda's raw-<k> events (main.py keyboard_keys).
URSINA_RAW_KEYS = set("1234567890qwertyuiopasdfghjklzxcvbnm")
KEY_ALIASES = {
    "esc": "escape", "escape": "escape", "return": "enter", "enter": "enter",
    "space": "space", "spacebar": "space", "tab": "tab", "backspace": "backspace",
    "delete": "delete", "del": "delete", "insert": "insert", "home": "home", "end": "end",
    "pageup": "page_up", "page_up": "page_up", "pgup": "page_up",
    "pagedown": "page_down", "page_down": "page_down", "pgdn": "page_down",
    "up": "arrow_up", "down": "arrow_down", "left": "arrow_left", "right": "arrow_right",
    "backquote": "`", "backtick": "`", "grave": "`", "`": "`",
    "minus": "-", "-": "-", "equals": "=", "equal": "=", "=": "=",
    "lbracket": "[", "[": "[", "rbracket": "]", "]": "]",
    "semicolon": ";", ";": ";", "apostrophe": "'", "quote": "'", "'": "'",
    "comma": ",", ",": ",", "period": ".", "dot": ".", ".": ".",
    "slash": "/", "/": "/", "backslash": "\\", "\\": "\\",
}
for _i in range(1, 13):
    KEY_ALIASES[f"f{_i}"] = f"f{_i}"
# US-layout shifted characters -> (base key). A human types '+' as shift+'='.
SHIFTED_CHARS = {
    "+": "=", "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7",
    "*": "8", "(": "9", ")": "0", "_": "-", "{": "[", "}": "]", "|": "\\", ":": ";",
    '"': "'", "<": ",", ">": ".", "?": "/", "~": "`",
}
UNSHIFT_TO_SHIFTED = {v: k for k, v in SHIFTED_CHARS.items()}
MODIFIERS = {"shift": "shift", "ctrl": "control", "control": "control", "alt": "alt"}
# Real keyboards send both the generic and the left-hand modifier button.
MODIFIER_BUTTONS = {"shift": ("shift", "lshift"), "control": ("control", "lcontrol"), "alt": ("alt", "lalt")}
MOUSE_BUTTONS = {"left": "mouse1", "middle": "mouse2", "right": "mouse3"}
# Developer overlays (F1 debug panel, F2 perf, F4 dev tools/AI log) expose sim internals.
DEV_KEYS = {"f1", "f2", "f4"}


class Refusal(Exception):
    """A pilot command that is invalid or outside the no-cheat boundary."""


@dataclass
class KeySpec:
    mods: tuple[str, ...]          # panda modifier names ('shift', 'control', 'alt')
    key: str                       # panda button name ('escape', 'b', '`', 'f3', ...)
    char: str | None               # keystroke char a real keyboard would also emit

    @property
    def label(self) -> str:
        return "+".join([*self.mods, self.key])


def parse_key_spec(spec: str, typing: bool = False) -> KeySpec:
    """Parse 'b', 'shift+b', 'ctrl+b', 'esc', 'f3', 'backtick', '+', ...

    ``typing=False`` (hotkeys): 'B' means the B key - use 'shift+b' for Shift.
    ``typing=True`` (text): 'B' is typed as Shift+b, like a keyboard.
    """
    raw = str(spec if typing else (spec or "").strip())
    if not raw:
        raise Refusal("empty key name")
    if not typing and len(raw) == 1 and raw.isalpha():
        raw = raw.lower()
    mods: list[str] = []
    rest = raw
    while True:
        low = rest.lower()
        for name, panda in MODIFIERS.items():
            if low.startswith(name + "+") and len(rest) > len(name) + 1:
                if panda not in mods:
                    mods.append(panda)
                rest = rest[len(name) + 1:]
                break
        else:
            break
    if rest.lower() in MODIFIERS and not mods:
        return KeySpec(mods=(), key=MODIFIERS[rest.lower()], char=None)
    if len(rest) == 1 and rest in SHIFTED_CHARS:
        if "shift" not in mods:
            mods.append("shift")
        rest = SHIFTED_CHARS[rest]
    key = rest if len(rest) == 1 else rest.lower()
    if len(key) == 1 and key.isalpha():
        if key.isupper() and "shift" not in mods:
            mods.append("shift")
        key = key.lower()
    if key in KEY_ALIASES:
        key = KEY_ALIASES[key]
    elif not (len(key) == 1 and (key.isalnum())):
        raise Refusal(f"unknown key name {spec!r} (see PILOT.md key vocabulary)")
    char: str | None = None
    if "control" not in mods and "alt" not in mods:
        if key == "space":
            char = " "
        elif len(key) == 1 and key.isprintable():
            if "shift" in mods:
                char = key.upper() if key.isalpha() else UNSHIFT_TO_SHIFTED.get(key)
            else:
                char = key
    return KeySpec(mods=tuple(mods), key=key, char=char)


# --- job instructions ---------------------------------------------------------------
@dataclass
class Frames:
    n: int
    sim: bool = False   # step pacing: may the sim tick during these frames?


@dataclass
class Capture:
    annotate: bool = False


@dataclass
class Iterations:
    """Wait N main-loop iterations WITHOUT running game frames (renders only)."""
    n: int = 1


@dataclass
class Request:
    cmd: str
    args: dict
    req_id: str
    received_wall: float = field(default_factory=time.time)
    done: threading.Event = field(default_factory=threading.Event)
    sent: threading.Event = field(default_factory=threading.Event)
    response: dict | None = None


@dataclass
class Job:
    req: Request
    gen: object
    seq: int
    started_mono: float = field(default_factory=time.monotonic)
    frames_left: int = 0
    iters_left: int = 0
    sim_open: bool = False
    capture: Capture | None = None


class VirtualPointer:
    """The pilot's pointing device: window-pixel position + Ursina Mouse patches."""

    def __init__(self, width: int, height: int):
        self.width = int(width)
        self.height = int(height)
        self.x = float(width // 2)
        self.y = float(height // 2)

    def _win(self) -> tuple[float, float, float]:
        try:
            from ursina import window

            w, h = float(window.size[0]), float(window.size[1])
            if w > 0 and h > 0:
                return w, h, w / h
        except Exception:
            pass
        return float(self.width), float(self.height), self.width / float(self.height)

    def set(self, x: float, y: float) -> None:
        w, h, _ar = self._win()
        self.x = max(0.0, min(w - 1.0, float(x)))
        self.y = max(0.0, min(h - 1.0, float(y)))

    def install(self) -> None:
        from ursina import Vec3, window
        from ursina import mouse as ursina_mouse

        ptr = self
        cls = type(ursina_mouse)

        def get_x(_m):
            w, _h, ar = ptr._win()
            return ((ptr.x / w) - 0.5) * ar

        def get_y(_m):
            _w, h, _ar = ptr._win()
            return 0.5 - (ptr.y / h)

        def set_x(_m, value):
            w, _h, ar = ptr._win()
            ptr.set((float(value) / ar + 0.5) * w, ptr.y)

        def set_y(_m, value):
            _w, h, _ar = ptr._win()
            ptr.set(ptr.x, (0.5 - float(value)) * h)

        def get_pos(m):
            return Vec3(get_x(m), get_y(m), 0)

        def set_pos(m, value):
            set_x(m, value[0])
            set_y(m, value[1])

        def update(m):
            # Replaces Ursina's OS-pointer poll: same velocity/delta math, fed by
            # the pilot pointer; no collider raycast (Kingdom has no colliders -
            # picking is analytic in ursina_pick.py).
            if not m.enabled:
                m.velocity = Vec3(0, 0, 0)
                return
            x, y = get_x(m), get_y(m)
            m.moving = (x != m.prev_x) or (y != m.prev_y)
            if m.moving:
                m.velocity = Vec3(x - m.prev_x, (y - m.prev_y) / float(window.aspect_ratio or 1.0), 0)
            else:
                m.velocity = Vec3(0, 0, 0)
            if m.left or m.right or m.middle:
                m.delta = Vec3(x - m.start_x, y - m.start_y, 0)
            m.prev_x, m.prev_y = x, y

        cls.x = property(get_x, set_x)
        cls.y = property(get_y, set_y)
        cls.position = property(get_pos, set_pos)
        cls.is_outside = property(lambda _m: False)
        cls.update = update


class InputInjector:
    """Throws the same Panda3D messenger events a real ButtonThrower would."""

    def __init__(self):
        from direct.showbase.MessengerGlobal import messenger

        self._messenger = messenger
        self.held: dict[str, int] = {}  # panda name -> refcount (pilot-held buttons)

    def _send(self, event: str, params: list | None = None) -> None:
        self._messenger.send(event, params or [])

    def button(self, name: str, down: bool) -> None:
        if name in URSINA_RAW_KEYS:
            # Real keyboards fire both; Ursina ignores the non-raw letter event.
            self._send("buttonDown" if down else "buttonUp", [name])
            self._send(f"raw-{name}" if down else f"raw-{name}-up")
        else:
            self._send("buttonDown" if down else "buttonUp", [name])
        if down:
            self.held[name] = self.held.get(name, 0) + 1
        else:
            self.held.pop(name, None)

    def keystroke(self, ch: str) -> None:
        self._send("keystroke", [ch])

    def modifier(self, panda_mod: str, down: bool) -> None:
        for name in MODIFIER_BUTTONS.get(panda_mod, (panda_mod,)):
            self.button(name, down)

    def held_names(self) -> list[str]:
        return sorted(self.held)


class FullscreenView:
    """Borderless, monitor-sized window that MIRRORS the 1600x900 game buffer.

    The game keeps rendering into its offscreen buffer exactly as in --offscreen
    mode (same window.size, HUD canvas, pick math and capture path), so the
    pilot's coordinate contract cannot change. Each rendered game frame is
    GPU-copied into a texture (RTMCopyTexture) and drawn, scaled and letterboxed,
    on this window. Nothing here changes the monitor's display mode, and the
    window has NO input devices attached: the human's mouse/keyboard cannot reach
    the game. Alt+Tab / minimize / closing this view never affect the game or its
    captures. A cyan crosshair shows where the pilot is pointing (live view only;
    never in captured PNGs).
    """

    BANNER_SECONDS = 8.0
    # Windows' compositor throttles every windowed present to the display refresh
    # (measured: a trivial Panda loop drops from ~1700 to ~60-76 fps with a
    # visible 2560x1440 window). Presenting the view every game frame therefore
    # capped the GAME at ~20 fps. The view is only presented when its content
    # changed, at most PRESENT_HZ times a second, with trailing presents so the
    # final frame of a step always reaches the screen; game frames in between run
    # at full speed.
    PRESENT_HZ = 30.0
    TRAILING_PRESENTS = 2
    KEEPALIVE_S = 1.0

    def __init__(self, bridge: "PilotBridge"):
        self.bridge = bridge
        self.win = None
        self.tex = None
        self.card = None
        self.marker = None
        self.banner = None
        self.state = "not opened"
        self.monitor: dict = {}
        self.content_rect_px: list[int] = []
        self._hw = self._hh = 1.0
        self._opened_mono = 0.0
        self._active = True
        self._pending = True
        self._force = False
        self._trailing = 0
        self._last_present = 0.0
        self._last_marker: tuple | None = None
        self.presents = 0

    def open(self, base) -> None:
        from panda3d.core import (
            Camera, CardMaker, GraphicsOutput, LineSegs, NodePath, OrthographicLens, Point3,
            SamplerState, TextNode, Texture, TransparencyAttrib, WindowProperties,
        )
        from ursina import window

        mon = getattr(window, "main_monitor", None)
        if mon is not None:
            mx, my, mw, mh = int(mon.x), int(mon.y), int(mon.width), int(mon.height)
        else:
            mx, my, mw, mh = 0, 0, 1920, 1080
        self.monitor = {"x": mx, "y": my, "width": mw, "height": mh}

        tex = Texture("kingdom-pilot-view")
        tex.setMinfilter(SamplerState.FT_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        base.win.addRenderTexture(tex, GraphicsOutput.RTMCopyTexture)
        self.tex = tex

        props = WindowProperties()
        props.setTitle("Kingdom Sim - PILOT VIEW (AI playing; your input is ignored)")
        props.setUndecorated(True)
        props.setOrigin(mx, my)
        props.setSize(mw, mh)
        props.setFixedSize(True)
        win = base.openWindow(props=props, type="onscreen", gsg=base.win.getGsg(),
                              makeCamera=False, keepCamera=False, requireWindow=True,
                              name="kingdom-pilot-view")
        if win is None:
            raise RuntimeError("could not open the fullscreen view window")
        win.setClearColor((0, 0, 0, 1))
        win.setClearColorActive(True)
        win.setSort(100)  # render after the game buffer copies this frame's image
        self.win = win

        # Square-unit 2D scene: right in [-aspect, aspect], up in [-1, 1]. Ursina sets
        # 'coordinate-system y-up-left', so every position uses Point3.rfu(right,
        # forward, up) (never raw x/y/z) and layering uses a fixed bin, not depth.
        aspect = mw / float(mh)
        content = self.bridge.width / float(self.bridge.height)
        hh = min(1.0, aspect / content)
        hw = hh * content
        self._hw, self._hh = hw, hh
        cw, ch = int(round(hw / aspect * mw)), int(round(hh * mh))
        self.content_rect_px = [(mw - cw) // 2, (mh - ch) // 2, cw, ch]

        root = NodePath("kingdom-pilot-view-root")
        root.setDepthTest(False)
        root.setDepthWrite(False)
        cam = Camera("kingdom-pilot-view-cam")
        lens = OrthographicLens()
        lens.setFilmSize(2.0 * aspect, 2.0)
        lens.setNearFar(-100, 100)
        cam.setLens(lens)
        dr = win.makeDisplayRegion()
        dr.setCamera(root.attachNewNode(cam))

        cm = CardMaker("kingdom-pilot-view-card")
        cm.setFrame(-hw, hw, -hh, hh)
        self.card = root.attachNewNode(cm.generate())
        self.card.setTexture(tex)
        self.card.setBin("fixed", 0)

        px = 2.0 / mh  # one screen pixel in scene units
        ls = LineSegs("kingdom-pilot-pointer")
        ls.setThickness(2.0)
        ls.setColor(0.25, 1.0, 1.0, 1.0)
        for (a, b) in (((-14, 0), (-4, 0)), ((4, 0), (14, 0)), ((0, -14), (0, -4)), ((0, 4), (0, 14))):
            ls.moveTo(Point3.rfu(a[0] * px, 0, a[1] * px))
            ls.drawTo(Point3.rfu(b[0] * px, 0, b[1] * px))
        self.marker = root.attachNewNode(ls.create())
        self.marker.setBin("fixed", 10)

        tn = TextNode("kingdom-pilot-banner")
        tn.setText("PILOT VIEW - the AI is playing. Your mouse/keyboard are ignored here.\n"
                   "Alt+Tab to switch away (the session keeps running). It closes when the pilot quits.")
        tn.setAlign(TextNode.ACenter)
        tn.setTextColor(1, 1, 1, 1)
        tn.setCardColor(0, 0, 0, 0.7)
        tn.setCardAsMargin(0.6, 0.6, 0.3, 0.3)
        self.banner = root.attachNewNode(tn)
        self.banner.setScale(0.035)
        self.banner.setPos(Point3.rfu(0, 0, hh - 0.32))
        self.banner.setTransparency(TransparencyAttrib.MAlpha)
        self.banner.setBin("fixed", 20)
        self._opened_mono = time.monotonic()
        self.state = "open"

    def request_present(self) -> None:
        self._force = True

    def _set_active(self, on: bool) -> None:
        if on != self._active:
            self.win.setActive(bool(on))
            self._active = bool(on)
        if on:
            self.presents += 1

    def update(self, game_frame_ran: bool = False) -> None:
        if self.win is None or self.state != "open":
            return
        try:
            if not self.win.isValid() or not self.win.getProperties().getOpen():
                self._closed_by_user()
                return
            try:
                from panda3d.core import TextureStage

                self.card.setTexScale(TextureStage.getDefault(), self.tex.getTexScale())
            except Exception:
                pass
            from panda3d.core import Point3

            ptr = self.bridge.pointer
            right = -self._hw + (ptr.x + 0.5) / float(self.bridge.width) * 2.0 * self._hw
            up = self._hh - (ptr.y + 0.5) / float(self.bridge.height) * 2.0 * self._hh
            dirty = bool(game_frame_ran)
            mk = (round(right, 5), round(up, 5))
            if mk != self._last_marker:
                self._last_marker = mk
                self.marker.setPos(Point3.rfu(right, 0, up))
                dirty = True
            if self.banner is not None and time.monotonic() - self._opened_mono > self.BANNER_SECONDS:
                self.banner.removeNode()
                self.banner = None
                dirty = True
            if dirty:
                self._pending = True
            now = time.monotonic()
            if self._force or (self._pending and now - self._last_present >= 1.0 / self.PRESENT_HZ):
                self._force = self._pending = False
                self._trailing = self.TRAILING_PRESENTS
                self._last_present = now
                self._set_active(True)
            elif not self._pending and self._trailing > 0:
                self._trailing -= 1
                self._last_present = now
                self._set_active(True)
            elif now - self._last_present >= self.KEEPALIVE_S:
                self._last_present = now
                self._set_active(True)
            else:
                self._set_active(False)
        except Exception as exc:
            self.state = f"error: {exc!r}"[:200]

    def _closed_by_user(self) -> None:
        self.state = "closed by user (game continues offscreen)"
        try:
            from ursina import application

            application.base.win.clearRenderTextures()
            application.base.graphicsEngine.removeWindow(self.win)
        except Exception:
            pass
        self.win = None

    def screenshot(self, path: Path) -> list[int]:
        from panda3d.core import Filename, PNMImage

        if self.win is None or self.state != "open":
            raise Refusal(f"fullscreen view is not open ({self.state})")
        if not self._active:
            raise RuntimeError("view did not render this iteration (internal pacing error)")
        tex = self.win.getScreenshot()
        if tex is None:
            raise RuntimeError("view readback failed")
        img = PNMImage()
        if not tex.store(img) or not img.write(Filename.fromOsSpecific(str(path))):
            raise RuntimeError("view PNG write failed")
        return [int(img.getXSize()), int(img.getYSize())]

    def info(self) -> dict:
        out = {"state": self.state, "monitor": self.monitor, "content_rect_px": self.content_rect_px,
               "presents": self.presents, "present_hz_max": self.PRESENT_HZ,
               "strategy": "borderless monitor-sized mirror of the 1600x900 game buffer (no display-mode change)"}
        try:
            from ursina import application

            bw = application.base.win
            t = self.tex
            out["geometry"] = {
                "buffer_size": [bw.getXSize(), bw.getYSize()],
                "buffer_fb_size": [bw.getFbXSize(), bw.getFbYSize()],
                "tex_size": [t.getXSize(), t.getYSize()],
                "tex_pad": [t.getPadXSize(), t.getPadYSize()],
                "tex_scale": [round(t.getTexScale()[0], 4), round(t.getTexScale()[1], 4)],
            }
            if self.win is not None:
                vp = self.win.getProperties()
                dr = self.win.getDisplayRegion(self.win.getNumDisplayRegions() - 1)
                out["geometry"].update({
                    "view_size": [self.win.getXSize(), self.win.getYSize()],
                    "view_fb_size": [self.win.getFbXSize(), self.win.getFbYSize()],
                    "view_props": [vp.getXOrigin(), vp.getYOrigin(), vp.getXSize(), vp.getYSize()],
                    "view_dr_px": [dr.getPixelWidth(), dr.getPixelHeight()],
                    "view_dr_dims": [round(v, 3) for v in dr.getDimensions()],
                    "view_regions": self.win.getNumDisplayRegions(),
                })
        except Exception as exc:
            out["geometry"] = f"unavailable: {exc!r}"[:120]
        return out


class PilotBridge:
    def __init__(self, opts):
        self.opts = opts
        self.width = int(opts.width)
        self.height = int(opts.height)
        self.pace = str(opts.pace)
        self.fullscreen = bool(getattr(opts, "fullscreen", False))
        # Fullscreen renders the game OFFSCREEN (identical code path) + a mirror view.
        self.windowed = bool(opts.windowed) and not self.fullscreen
        self.display = "fullscreen" if self.fullscreen else ("windowed" if self.windowed else "offscreen")
        self.view: FullscreenView | None = None
        self.view_error: str | None = None
        self.session_dir = Path(opts.session_dir).resolve()
        self.frames_dir = self.session_dir / "frames"
        self.frames_dir.mkdir(parents=True, exist_ok=True)
        self.session_root = Path(opts.session_root).resolve() if getattr(opts, "session_root", None) else self.session_dir.parent
        self.token = secrets.token_hex(16)
        self.pointer = VirtualPointer(self.width, self.height)
        self.injector: InputInjector | None = None
        self.referee = RefereeLog(self.session_dir / "referee.jsonl")
        self._transcript_fh = open(self.session_dir / "transcript.jsonl", "a", encoding="utf-8", newline="\n")
        self.cmd_q: "queue.Queue[Request]" = queue.Queue()
        self.owner = None
        self.attached = False
        self.ready = False
        self.job: Job | None = None
        self.cmd_seq = 0
        self.frame_seq = 0
        self.game_frames = 0
        self.loop_iters = 0
        self.last_frame_path: str | None = None
        self.last_click: dict | None = None
        self._orig_run_frame = None
        self._orig_tick = None
        self._frame_active = True     # warmup frames run
        self._sim_open = False
        self._ran_game_frame = False
        self._window_active = True
        self._render_was_active = True
        self._warmup_left = int(getattr(opts, "warmup_frames", WARMUP_FRAMES))
        self._virtual_ticks_ms: float | None = None
        self._real_get_ticks = None
        self._quit_req: Request | None = None
        self._stopping = threading.Event()
        self._started_mono = time.monotonic()
        self._started_utc = _utc()
        self._server: CommandServer | None = None
        self.session_info: dict = {}

    # ------------------------------------------------------------------ boot
    def install_pre_boot(self) -> None:
        """Patch window creation + pointer BEFORE main.py builds UrsinaApp."""
        from panda3d.core import loadPrcFileData

        if not getattr(self.opts, "audio", False):
            loadPrcFileData("kingdom-pilot", "audio-library-name null")
        import game.graphics.ursina_app as ursina_app_mod

        orig_ursina = ursina_app_mod.Ursina
        size = (self.width, self.height)
        window_type = "onscreen" if self.windowed else "offscreen"

        def pilot_ursina(*args, **kwargs):
            kwargs["size"] = size
            kwargs["window_type"] = window_type
            return orig_ursina(*args, **kwargs)

        ursina_app_mod.Ursina = pilot_ursina
        self.pointer.install()

        from game.graphics import ursina_app_frame

        self._orig_run_frame = ursina_app_frame.run_frame
        bridge = self

        def pilot_run_frame(owner, dt):
            bridge._run_frame(owner, dt)

        ursina_app_frame.run_frame = pilot_run_frame

        self._server = CommandServer(self)
        self._server.start()
        self._write_session("booting")
        self.referee.write({
            "kind": "session",
            "pace": self.pace,
            "window": self.display,
            "resolution": [self.width, self.height],
            "seed": os.environ.get("SIM_SEED", "1"),
            "playtest_start": os.environ.get("KINGDOM_PLAYTEST_START", "") == "1",
            "llm": bool(getattr(self.opts, "llm", False)),
            "allow_dev": bool(getattr(self.opts, "allow_dev", False)),
            "oracle": bool(getattr(self.opts, "oracle", False)),
            "pid": os.getpid(),
        })

    def _attach(self, owner) -> None:
        """First game frame: wire engine-instance wrappers, clock, tasks."""
        self.attached = True
        self.owner = owner
        from direct.task.TaskManagerGlobal import taskMgr
        from ursina import application, window

        self.injector = InputInjector()
        base = application.base
        if application.window_type == "offscreen":
            # A real window gets this on its first aspectRatioChanged event.
            window.update_aspect_ratio()
            if self.fullscreen:
                try:
                    self.view = FullscreenView(self)
                    self.view.open(base)
                except Exception as exc:  # keep the session usable; report it
                    self.view_error = f"{type(exc).__name__}: {exc}"
                    self._log("fullscreen view failed (session continues offscreen):\n" + traceback.format_exc())
        else:
            self._isolate_real_input(base)
            try:
                from panda3d.core import WindowProperties

                props = WindowProperties()
                props.setFixedSize(True)
                props.setTitle("Kingdom Sim - PILOT SESSION (AI playing; real input disabled)")
                base.win.requestProperties(props)
            except Exception:
                pass
        # The pilot's virtual device is always focused and inside the window
        # (like a human playing); never leak the OS focus/cursor state into it.
        im = owner.input_manager
        im.is_mouse_focused = lambda: True
        im.pointer_in_window = lambda: True

        eng = owner.engine
        self._orig_tick = eng.tick_simulation
        bridge = self

        def pilot_tick_simulation(dt):
            if bridge.pace == "step" and not bridge._sim_open:
                dt = 0.0
            return bridge._orig_tick(dt)

        eng.tick_simulation = pilot_tick_simulation

        if self.pace == "step":
            from panda3d.core import ClockObject

            clk = ClockObject.getGlobalClock()
            clk.setMode(ClockObject.MNonRealTime)
            clk.setFrameRate(FRAME_HZ)
            import pygame

            self._real_get_ticks = pygame.time.get_ticks
            self._virtual_ticks_ms = float(self._real_get_ticks())

            def virtual_get_ticks():
                return int(bridge._virtual_ticks_ms)

            pygame.time.get_ticks = virtual_get_ticks
        else:
            # Realtime: honour the game's own intended frame cap (UrsinaApp's
            # KINGDOM_FPS_CAP, default 60). Its prc 'clock-mode limited' does not
            # bind for an offscreen buffer (measured ~190 fps uncapped) - GPU-polite.
            try:
                cap = float(os.environ.get("KINGDOM_FPS_CAP", "").strip() or 60.0)
            except ValueError:
                cap = 60.0
            if cap > 0:
                from panda3d.core import ClockObject

                clk = ClockObject.getGlobalClock()
                clk.setMode(ClockObject.MLimited)
                clk.setFrameRate(cap)

        taskMgr.add(self._post_render_task, "kingdom-pilot-post-render", sort=55)
        self.referee.attach(eng)
        if self.fullscreen:
            self.session_info["view"] = self._view_info()
            self._write_session("booting")
        self._log(f"attached: pace={self.pace} window={self.display} "
                  f"size={tuple(window.size)} port={self._server.port if self._server else None}")

    @staticmethod
    def _isolate_real_input(base) -> None:
        """Windowed watch mode: detach the OS ButtonThrowers so a click or keypress
        on the visible window can never reach the pilot's game."""
        try:
            for np in base.dataRoot.findAllMatches("**/+ButtonThrower"):
                np.detachNode()
        except Exception as exc:
            print(f"[pilot] input isolation failed: {exc!r}", flush=True)

    # ------------------------------------------------------------------ frame hooks
    def _run_frame(self, owner, dt) -> None:
        if not self.attached:
            self._attach(owner)
        if self.pace == "step" and not self._frame_active:
            return  # frozen world: no game frame this loop iteration
        if self._virtual_ticks_ms is not None:
            self._virtual_ticks_ms += 1000.0 * FRAME_DT
        self._ran_game_frame = True
        self.game_frames += 1
        self._orig_run_frame(owner, dt)

    def _post_render_task(self, task):
        from direct.task import Task

        try:
            self._post_render()
        except Exception:
            self._log("post-render error:\n" + traceback.format_exc())
        if self.view is not None:
            # live mirror: throttled present, pointer crosshair, banner, user-closed detection
            self.view.update(bool(getattr(self, "_iter_ran", False)))
        if self._quit_req is not None and self._quit_req.done.is_set():
            self._finish_quit()
        return Task.cont

    def _post_render(self) -> None:
        self.loop_iters += 1
        ran = self._ran_game_frame
        self._ran_game_frame = False
        self._iter_ran = ran
        self._render_was_active = self._window_active
        if ran:
            self.referee.on_frame()

        if not self.ready:
            if ran:
                self._warmup_left -= 1
            if self._warmup_left <= 0:
                self._mark_ready()
            else:
                self._frame_active = True
                self._sim_open = False
                return

        job = self.job
        if job is not None:
            if job.capture is not None:
                if self._render_was_active:
                    value = self._capture(job.capture)
                    job.capture = None
                    self._drive(job, value)
            elif job.frames_left > 0 and ran:
                job.frames_left -= 1
                if job.frames_left == 0:
                    self._drive(job, None)
            elif job.iters_left > 0:
                job.iters_left -= 1
                if job.iters_left == 0:
                    self._drive(job, None)

        if self.job is None and self._quit_req is None:
            self._serve_next()

        self._compute_activity()

    def _compute_activity(self) -> None:
        job = self.job
        if self.pace == "realtime":
            self._frame_active = True
            self._sim_open = True
            self._set_window_active(True)
            return
        active = bool(job is not None and job.frames_left > 0)
        self._frame_active = active
        self._sim_open = bool(active and job.sim_open)
        need_render = active or self.windowed or (job is not None and job.capture is not None) or not self.ready
        self._set_window_active(need_render)

    def _set_window_active(self, active: bool) -> None:
        if active == self._window_active:
            return
        try:
            from ursina import application

            application.base.win.setActive(bool(active))
            self._window_active = bool(active)
        except Exception:
            self._window_active = True

    def _serve_next(self) -> None:
        if self.pace == "step":
            block = IDLE_BLOCK_OFFSCREEN_S if self.display == "offscreen" else IDLE_BLOCK_WINDOWED_S
            try:
                req = self.cmd_q.get(timeout=block)
            except queue.Empty:
                return
        else:
            try:
                req = self.cmd_q.get_nowait()
            except queue.Empty:
                return
        self._start(req)

    # ------------------------------------------------------------------ jobs
    def _start(self, req: Request) -> None:
        self.cmd_seq += 1
        seq = self.cmd_seq
        handler = getattr(self, f"_cmd_{req.cmd}", None)
        if handler is None:
            self._reply(Job(req, None, seq), ok=False, error=f"unknown command {req.cmd!r}")
            return
        try:
            out = handler(dict(req.args or {}))
        except Refusal as exc:
            self._reply(Job(req, None, seq), ok=False, error=str(exc))
            return
        except Exception as exc:
            self._log(traceback.format_exc())
            self._reply(Job(req, None, seq), ok=False, error=f"{type(exc).__name__}: {exc}")
            return
        if isinstance(out, dict) or out is None:
            self._reply(Job(req, None, seq), ok=True, result=out or {})
            if req.cmd == "quit":
                self._quit_req = req  # exits once the reply is on the wire
            return
        job = Job(req, out, seq)
        self.job = job
        self._drive(job, None)

    def _drive(self, job: Job, value) -> None:
        while True:
            try:
                instr = job.gen.send(value)
            except StopIteration as stop:
                self.job = None
                self._reply(job, ok=True, result=stop.value or {})
                return
            except Refusal as exc:
                self.job = None
                self._reply(job, ok=False, error=str(exc))
                return
            except Exception as exc:
                self.job = None
                self._log(traceback.format_exc())
                self._reply(job, ok=False, error=f"{type(exc).__name__}: {exc}")
                return
            if isinstance(instr, Frames):
                job.frames_left = max(1, int(instr.n))
                job.sim_open = bool(instr.sim)
                return
            if isinstance(instr, Iterations):
                job.iters_left = max(1, int(instr.n))
                return
            if isinstance(instr, Capture):
                # Jobs only run inside the post-render pass, and every handler
                # yields Frames(...) after injecting input, so the image rendered
                # this iteration is current - IF the buffer was active for it.
                # (Offscreen step mode parks the buffer while idle; then one
                # extra render of the unchanged world is requested first.)
                if self._render_was_active:
                    value = self._capture(instr)
                    continue
                job.capture = instr
                return
            raise RuntimeError(f"bad job instruction {instr!r}")

    def _reply(self, job: Job, ok: bool, result: dict | None = None, error: str | None = None) -> None:
        req = job.req
        elapsed_ms = int((time.monotonic() - job.started_mono) * 1000)
        resp = {"v": P.PROTOCOL_VERSION, "id": req.req_id, "ok": bool(ok)}
        if ok:
            resp["result"] = result or {}
        else:
            resp["error"] = str(error or "failed")
        req.response = resp
        req.done.set()
        try:
            self._transcript_fh.write(json.dumps({
                "seq": job.seq, "wall_utc": _utc(), "cmd": req.cmd, "args": req.args,
                "ok": bool(ok), "elapsed_ms": elapsed_ms,
                ("result" if ok else "error"): (result if ok else error),
            }, default=str) + "\n")
            self._transcript_fh.flush()
        except Exception:
            pass
        if req.cmd not in ("status",):
            self.referee.pilot_command(job.seq, req.cmd, req.args, ok, result if ok else error)
            if req.cmd not in ("frame", "oracle"):
                self.referee.snapshot(f"after_cmd:{req.cmd}")

    # ------------------------------------------------------------------ capture
    def _capture(self, instr: Capture) -> dict:
        from PIL import Image
        from ursina import application

        base = application.base
        tex = base.win.getScreenshot()
        if tex is None:
            raise RuntimeError("framebuffer readback failed (getScreenshot returned None)")
        w, h = int(tex.getXSize()), int(tex.getYSize())
        raw = tex.getRamImageAs("RGB").get_data()
        img = Image.frombytes("RGB", (w, h), bytes(raw)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        annotate = bool(instr.annotate or getattr(self.opts, "annotate", False))
        if annotate:
            self._annotate(img)
        self.frame_seq += 1
        path = self.frames_dir / f"frame_{self.frame_seq:04d}.png"
        img.save(path, compress_level=3)
        self.last_frame_path = str(path)
        return {
            "path": str(path),
            "frame": self.frame_seq,
            "size": [w, h],
            "annotated": annotate,
            **self._clocks(),
            "pointer": self._pointer_xy(),
        }

    def _annotate(self, img) -> None:
        from PIL import ImageDraw

        d = ImageDraw.Draw(img)
        if self.last_click:
            x, y = self.last_click["x"], self.last_click["y"]
            d.ellipse((x - 10, y - 10, x + 10, y + 10), outline=(255, 40, 40), width=2)
            d.line((x - 16, y, x - 4, y), fill=(255, 40, 40), width=2)
            d.line((x + 4, y, x + 16, y), fill=(255, 40, 40), width=2)
            d.line((x, y - 16, x, y - 4), fill=(255, 40, 40), width=2)
            d.line((x, y + 4, x, y + 16), fill=(255, 40, 40), width=2)
            d.text((x + 12, y + 10), f"click#{self.last_click['n']} ({x},{y})", fill=(255, 60, 60))
        px, py = self._pointer_xy()
        d.line((px - 6, py, px + 6, py), fill=(40, 255, 255), width=1)
        d.line((px, py - 6, px, py + 6), fill=(40, 255, 255), width=1)

    # ------------------------------------------------------------------ helpers
    def _pointer_xy(self) -> list[int]:
        return [int(round(self.pointer.x)), int(round(self.pointer.y))]

    def _clocks(self) -> dict:
        eng = self.owner.engine if self.owner is not None else None
        try:
            from game.sim.timebase import now_ms

            sim_ms = int(now_ms())
        except Exception:
            sim_ms = -1
        return {
            "sim": {"ms": sim_ms, "tick": int(getattr(eng, "_sim_tick_counter", -1) or 0)},
            "wall_utc": _utc(),
            "wall_epoch": round(time.time(), 3),
            "game_frames": self.game_frames,
        }

    def _xy(self, args: dict, kx: str = "x", ky: str = "y") -> tuple[int, int]:
        try:
            x = int(round(float(args[kx])))
            y = int(round(float(args[ky])))
        except (KeyError, TypeError, ValueError):
            raise Refusal(f"need integer pixel coordinates {kx},{ky}")
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise Refusal(f"({x},{y}) is outside the {self.width}x{self.height} frame")
        return x, y

    def _sim_paused(self) -> tuple[bool, float, str]:
        from game.sim.timebase import get_time_multiplier

        eng = self.owner.engine
        mult = float(get_time_multiplier())
        menu = bool(getattr(getattr(eng, "pause_menu", None), "visible", False))
        paused = bool(getattr(eng, "paused", False)) or menu or mult <= 0.0
        label = "Paused" if mult <= 0.0 else _speed_label(mult)
        return paused, mult, label

    def _button_name(self, args: dict) -> str:
        b = str(args.get("button", "left") or "left").lower()
        if b not in MOUSE_BUTTONS:
            raise Refusal(f"button must be one of {sorted(MOUSE_BUTTONS)}")
        return MOUSE_BUTTONS[b]

    def _check_key_allowed(self, ks: KeySpec) -> None:
        if getattr(self.opts, "allow_dev", False):
            return
        if ks.key in DEV_KEYS:
            raise Refusal(f"{ks.key.upper()} opens a developer overlay that shows sim internals "
                          "(no-cheat boundary). Restart the game with --allow-dev to permit it.")
        if ks.key == "/" or ks.char == "/":
            raise Refusal("'/' starts developer console commands (/gold, /reveal, ...) - "
                          "outside the no-cheat boundary. Restart with --allow-dev to permit it.")

    def _key_down(self, ks: KeySpec) -> None:
        inj = self.injector
        for m in ks.mods:
            inj.modifier(m, True)
        if ks.key in MODIFIER_BUTTONS:
            inj.modifier(ks.key, True)
        else:
            inj.button(ks.key, True)
        if ks.char is not None:
            inj.keystroke(ks.char)

    def _key_up(self, ks: KeySpec) -> None:
        inj = self.injector
        if ks.key in MODIFIER_BUTTONS:
            inj.modifier(ks.key, False)
        else:
            inj.button(ks.key, False)
        for m in reversed(ks.mods):
            inj.modifier(m, False)

    def _press(self, ks: KeySpec, hold_frames: int = 1):
        self._key_down(ks)
        yield Frames(max(1, hold_frames))
        self._key_up(ks)

    # ------------------------------------------------------------------ commands
    def _cmd_status(self, args: dict) -> dict:
        from ursina import application, window

        paused, mult, label = self._sim_paused()
        return {
            "resolution": [int(window.size[0]), int(window.size[1])],
            "window": self.display,
            "window_type": application.window_type,
            **({"view": self._view_info()} if self.fullscreen else {}),
            "pace": self.pace,
            "sim_paused": paused,
            "speed_multiplier": mult,
            "speed_label": label,
            "pointer": self._pointer_xy(),
            "held": self.injector.held_names() if self.injector else [],
            "frames_captured": self.frame_seq,
            "last_frame": self.last_frame_path,
            "session_dir": str(self.session_dir),
            "uptime_s": round(time.monotonic() - self._started_mono, 1),
            **self._clocks(),
        }

    def _cmd_frame(self, args: dict):
        info = yield Capture(annotate=bool(args.get("annotate", False)))
        return info

    def _cmd_move(self, args: dict):
        x, y = self._xy(args)
        self.pointer.set(x, y)
        yield Frames(MOVE_SETTLE_FRAMES)
        return {"pointer": self._pointer_xy()}

    def _cmd_click(self, args: dict):
        x, y = self._xy(args)
        btn = self._button_name(args)
        self.pointer.set(x, y)
        yield Frames(MOVE_SETTLE_FRAMES)
        self.injector.button(btn, True)
        yield Frames(CLICK_HOLD_FRAMES)
        self.injector.button(btn, False)
        n = (self.last_click or {}).get("n", 0) + 1
        self.last_click = {"x": x, "y": y, "button": args.get("button", "left"), "n": n}
        yield Frames(CLICK_SETTLE_FRAMES)
        return {"clicked": [x, y], "button": args.get("button", "left"), "pointer": self._pointer_xy()}

    def _cmd_dclick(self, args: dict):
        x, y = self._xy(args)
        self.pointer.set(x, y)
        yield Frames(MOVE_SETTLE_FRAMES)
        inj = self.injector
        inj.button("mouse1", True)
        yield Frames(1)
        inj.button("mouse1", False)
        inj.button("mouse1", True)   # second press ~1 frame later (well inside 300 ms)
        yield Frames(1)
        inj.button("mouse1", False)
        n = (self.last_click or {}).get("n", 0) + 1
        self.last_click = {"x": x, "y": y, "button": "left-double", "n": n}
        yield Frames(CLICK_SETTLE_FRAMES)
        return {"double_clicked": [x, y], "pointer": self._pointer_xy()}

    def _cmd_drag(self, args: dict):
        x1, y1 = self._xy(args, "x1", "y1")
        x2, y2 = self._xy(args, "x2", "y2")
        btn = self._button_name(args)
        frames = int(args.get("frames", 12) or 12)
        frames = max(2, min(MAX_DRAG_FRAMES, frames))
        self.pointer.set(x1, y1)
        yield Frames(MOVE_SETTLE_FRAMES)
        self.injector.button(btn, True)
        yield Frames(1)
        for i in range(1, frames + 1):
            t = i / float(frames)
            self.pointer.set(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
            yield Frames(1)
        self.injector.button(btn, False)
        yield Frames(CLICK_SETTLE_FRAMES)
        return {"dragged": [[x1, y1], [x2, y2]], "button": args.get("button", "left"), "frames": frames,
                "pointer": self._pointer_xy()}

    def _cmd_wheel(self, args: dict):
        try:
            n = int(args.get("notches", 1))
        except (TypeError, ValueError):
            raise Refusal("wheel needs an integer notch count (+ = scroll up, - = scroll down)")
        if n == 0 or abs(n) > MAX_WHEEL_NOTCHES:
            raise Refusal(f"wheel notches must be 1..{MAX_WHEEL_NOTCHES} (or negative)")
        name = "wheel_up" if n > 0 else "wheel_down"
        for _ in range(abs(n)):
            self.injector.button(name, True)
            self.injector.button(name, False)
            yield Frames(1)
        yield Frames(WHEEL_SETTLE_FRAMES)
        return {"wheel": n, "pointer": self._pointer_xy()}

    def _cmd_key(self, args: dict):
        ks = parse_key_spec(args.get("key", ""))
        self._check_key_allowed(ks)
        yield from self._press(ks, hold_frames=1)
        yield Frames(KEY_SETTLE_FRAMES)
        return {"key": ks.label}

    def _cmd_keydown(self, args: dict):
        ks = parse_key_spec(args.get("key", ""))
        self._check_key_allowed(ks)
        self._key_down(ks)
        yield Frames(1)
        return {"held": self.injector.held_names()}

    def _cmd_keyup(self, args: dict):
        ks = parse_key_spec(args.get("key", ""))
        self._key_up(ks)
        yield Frames(KEY_SETTLE_FRAMES)
        return {"held": self.injector.held_names()}

    def _cmd_hold(self, args: dict):
        ks = parse_key_spec(args.get("key", ""))
        self._check_key_allowed(ks)
        try:
            secs = float(args.get("seconds", 1.0))
        except (TypeError, ValueError):
            raise Refusal("hold needs seconds")
        if not (0.0 < secs <= MAX_HOLD_SECONDS):
            raise Refusal(f"hold seconds must be in (0, {MAX_HOLD_SECONDS:g}]")
        yield from self._press(ks, hold_frames=max(1, int(round(secs * FRAME_HZ))))
        yield Frames(KEY_SETTLE_FRAMES)
        return {"held_key": ks.label, "seconds": secs}

    def _cmd_text(self, args: dict):
        text = str(args.get("text", ""))
        if not text:
            raise Refusal("text is empty")
        if len(text) > MAX_TEXT_CHARS:
            raise Refusal(f"text longer than {MAX_TEXT_CHARS} chars")
        if "/" in text and not getattr(self.opts, "allow_dev", False):
            raise Refusal("'/' starts developer console commands - outside the no-cheat boundary "
                          "(restart with --allow-dev to permit it).")
        specs = []
        for ch in text:
            if ch == " ":
                specs.append(KeySpec(mods=(), key="space", char=" "))
                continue
            try:
                ks = parse_key_spec(ch, typing=True)
            except Refusal:
                ks = None
            if ks is None or ks.char != ch:
                raise Refusal(f"cannot type {ch!r} on a US keyboard layout")
            specs.append(ks)
        for ks in specs:
            yield from self._press(ks, hold_frames=1)
        yield Frames(KEY_SETTLE_FRAMES)
        return {"typed_chars": len(text)}

    def _cmd_step(self, args: dict):
        spec = str(args.get("amount", "1") or "1").strip().lower()
        eng = self.owner.engine
        tick0 = int(getattr(eng, "_sim_tick_counter", 0) or 0)
        clocks0 = self._clocks()
        frames_run = 0
        if spec.endswith("t"):
            try:
                ticks = int(spec[:-1])
            except ValueError:
                raise Refusal("step ticks must look like '40t'")
            if not (1 <= ticks <= int(MAX_STEP_SECONDS * 20)):
                raise Refusal("step ticks out of range")
            stall = 0
            while int(getattr(eng, "_sim_tick_counter", 0) or 0) - tick0 < ticks:
                before = int(getattr(eng, "_sim_tick_counter", 0) or 0)
                yield Frames(1, sim=True)
                frames_run += 1
                stall = 0 if int(getattr(eng, "_sim_tick_counter", 0) or 0) > before else stall + 1
                if stall >= 4 * FRAME_HZ:  # sim paused (welcome card / menu / speed 0)
                    break
        else:
            try:
                secs = float(spec[:-1] if spec.endswith("s") else spec)
            except ValueError:
                raise Refusal("step amount must be seconds ('2', '0.5s') or ticks ('40t')")
            if not (0.0 < secs <= MAX_STEP_SECONDS):
                raise Refusal(f"step seconds must be in (0, {MAX_STEP_SECONDS:g}]")
            if self.pace == "realtime":
                t_end = time.monotonic() + secs
                while time.monotonic() < t_end:
                    yield Frames(1)
                    frames_run += 1
            else:
                frames_run = max(1, int(round(secs * FRAME_HZ)))
                yield Frames(frames_run, sim=True)
        info = yield Capture(annotate=bool(args.get("annotate", False)))
        paused, mult, label = self._sim_paused()
        info["step"] = {
            "frames": frames_run,
            "play_seconds": round(frames_run * FRAME_DT, 3),
            "ticks_advanced": int(getattr(eng, "_sim_tick_counter", 0) or 0) - tick0,
            "sim_ms_advanced": info["sim"]["ms"] - clocks0["sim"]["ms"],
            "sim_paused": paused,
            "speed_label": label,
        }
        return info

    def _cmd_wait(self, args: dict):
        return self._cmd_step(args)

    def _cmd_quit(self, args: dict) -> dict:
        return {"quitting": True, **self._clocks()}

    def _view_info(self) -> dict:
        if self.view is not None:
            return self.view.info()
        return {"state": f"failed: {self.view_error}" if self.view_error else "not opened"}

    def _cmd_viewshot(self, args: dict):
        """Fullscreen only: save what the human sees (the scaled mirror window).

        Pixels only, at the MONITOR's resolution - for verification / show-and-tell.
        Play from 'frame' PNGs: their 1600x900 coordinates are the ones you click.
        Forces one view present (a loop iteration, NOT a game frame - pure read),
        then reads the view's back buffer right after it rendered.
        """
        if self.view is None or self.view.win is None:
            raise Refusal(f"viewshot needs a --fullscreen session with an open view ({self._view_info()['state']})")
        self.view.request_present()
        yield Iterations(1)   # the view renders the current game image this iteration
        self.frame_seq += 1
        path = self.frames_dir / f"view_{self.frame_seq:04d}.png"
        size = self.view.screenshot(path)
        return {"path": str(path), "frame": self.frame_seq, "size": size, **self._clocks(),
                "view": self.view.info(), "note": "monitor-resolution view; click using frame PNG coordinates"}

    def _cmd_oracle(self, args: dict) -> dict:
        """PRIVILEGED (selftest only): where heroes project on screen + selection.

        Exists so the automated selftest can stand in for the pilot's eyes. It is
        refused unless the game was started with --oracle; never use it to play.
        """
        if not getattr(self.opts, "oracle", False):
            raise Refusal("oracle is a privileged selftest hook (start the game with --oracle)")
        from game.graphics import ursina_pick as UP
        from game.graphics.ursina_app_input import _pixel_hits_opaque_ui

        owner = self.owner
        eng = owner.engine
        iur = getattr(owner.renderer, "_instanced_unit_renderer", None)
        sources = list(getattr(iur, "label_sources", ()) or ())
        vw, vh = owner.input_manager.virtual_screen_size()
        gs = eng.get_game_state()
        heroes = []
        for kind, dto, pos in sources:
            if kind != "hero":
                continue
            c = UP._project_world_to_virtual(pos[0], pos[1], pos[2], vw, vh)
            if c is None:
                continue
            vx, vy = int(round(c[0])), int(round(c[1]))
            if not (80 <= vx < vw - 80 and 80 <= vy < vh - 80):
                continue
            if _pixel_hits_opaque_ui(owner, vx, vy):
                continue
            if eng.hud.virtual_pointer_in_hud_chrome((vx, vy), eng.screen, gs):
                continue
            heroes.append({"id": str(dto.entity_id), "px": [vx, vy]})
        sel = getattr(eng, "selected_hero", None)
        wc = getattr(eng, "welcome_card", None)
        return {
            "privileged": True,
            "heroes": heroes,
            "selected_hero_id": str(getattr(sel, "hero_id", "")) if sel is not None else None,
            "welcome_visible": bool(getattr(wc, "visible", False)),
        }

    # ------------------------------------------------------------------ lifecycle
    def _mark_ready(self) -> None:
        self.ready = True
        self._write_session("ready")
        self._log(f"READY session={self.session_dir} port={self._server.port if self._server else None}")

    def _finish_quit(self) -> None:
        req = self._quit_req
        if req is not None:
            req.sent.wait(timeout=3.0)
        self.shutdown("quit command")
        from ursina import application

        application.quit()

    def shutdown(self, reason: str, crashed: bool = False) -> None:
        if self._stopping.is_set():
            return
        self._stopping.set()
        try:
            if self.owner is not None:
                self.referee.snapshot("session_end")
            self.referee.write({"kind": "session_end", "reason": reason, "crashed": bool(crashed),
                                "frames_captured": self.frame_seq, "commands": self.cmd_seq,
                                "game_frames": self.game_frames, "tap_errors": self.referee.tap_errors})
        except Exception:
            pass
        self.referee.close()
        try:
            self._transcript_fh.close()
        except Exception:
            pass
        try:
            self._write_session("crashed" if crashed else "exited", exit_reason=reason)
        except Exception:
            pass
        if self._server is not None:
            self._server.stop()

    def _write_session(self, status: str, **extra) -> None:
        info = {
            "protocol": P.PROTOCOL_VERSION,
            "status": status,
            "session_dir": str(self.session_dir),
            "frames_dir": str(self.frames_dir),
            "referee_log": str(self.session_dir / "referee.jsonl"),
            "transcript": str(self.session_dir / "transcript.jsonl"),
            "port": self._server.port if self._server else None,
            "token": self.token,
            "pid": os.getpid(),
            "pace": self.pace,
            "window": self.display,
            "resolution": [self.width, self.height],
            "started_utc": self._started_utc,
            "updated_utc": _utc(),
            "python": sys.executable,
        }
        info.update(self.session_info)
        info.update(extra)
        if status == "ready":
            self.session_info["ready_utc"] = _utc()
            info["ready_utc"] = self.session_info["ready_utc"]
        P.write_json_atomic(self.session_dir / P.SESSION_FILE_NAME, info)
        try:
            P.write_json_atomic(self.session_root / P.CURRENT_SESSION_NAME, info)
        except Exception:
            pass

    @staticmethod
    def _log(msg: str) -> None:
        print(f"[pilot] {msg}", flush=True)


class CommandServer(threading.Thread):
    """Accepts one JSON-lines request per connection; the main thread executes it."""

    def __init__(self, bridge: PilotBridge):
        super().__init__(name="kingdom-pilot-server", daemon=True)
        self.bridge = bridge
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.sock.settimeout(0.5)
        self.port = int(self.sock.getsockname()[1])
        self._stop_evt = threading.Event()

    def stop(self) -> None:
        self._stop_evt.set()
        try:
            self.sock.close()
        except OSError:
            pass

    def run(self) -> None:
        while not self._stop_evt.is_set():
            try:
                conn, _addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._serve_conn, args=(conn,), name="kingdom-pilot-conn", daemon=True).start()

    def _serve_conn(self, conn: socket.socket) -> None:
        req = None
        try:
            conn.settimeout(10.0)
            buf = bytearray()
            while b"\n" not in buf and len(buf) < 1_000_000:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buf.extend(chunk)
            line = bytes(buf).split(b"\n", 1)[0]
            msg = json.loads(line.decode("utf-8"))
            rid = str(msg.get("id", ""))
            if not hmac.compare_digest(str(msg.get("token", "")), self.bridge.token):
                self._send(conn, {"v": P.PROTOCOL_VERSION, "id": rid, "ok": False, "error": "bad session token"})
                return
            cmd = str(msg.get("cmd", "")).strip().lower()
            args = msg.get("args") or {}
            if not isinstance(args, dict):
                args = {}
            req = Request(cmd=cmd, args=args, req_id=rid)
            self.bridge.cmd_q.put(req)
            while not req.done.wait(timeout=0.5):
                if self._stop_evt.is_set():
                    self._send(conn, {"v": P.PROTOCOL_VERSION, "id": rid, "ok": False,
                                      "error": "game is shutting down"})
                    return
            self._send(conn, req.response or {"v": P.PROTOCOL_VERSION, "id": rid, "ok": False, "error": "no response"})
        except Exception as exc:
            try:
                self._send(conn, {"v": P.PROTOCOL_VERSION, "id": None, "ok": False, "error": f"bad request: {exc}"})
            except Exception:
                pass
        finally:
            if req is not None:
                req.sent.set()
            try:
                conn.close()
            except OSError:
                pass

    @staticmethod
    def _send(conn: socket.socket, obj: dict) -> None:
        conn.sendall((json.dumps(obj, default=str) + "\n").encode("utf-8"))


def _speed_label(mult: float) -> str:
    try:
        import config

        names = dict(getattr(config, "SPEED_TIER_NAMES", {}) or {})
        for k, v in names.items():
            if abs(float(k) - float(mult)) < 1e-6:
                return str(v)
    except Exception:
        pass
    return f"x{mult:g}"


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
