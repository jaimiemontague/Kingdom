"""
Ursina-specific implementation of the InputManager interface.
Translates Ursina's input state (held_keys, mouse) into our generic InputEvent paradigm.
"""
import pygame
from ursina import held_keys, mouse, window
from game.input_manager import InputManager, InputEvent

# Headless Ursina + Pygame HUD uses a fixed virtual framebuffer (see GameEngine headless_ui).
_DEFAULT_VIRTUAL_SCREEN = (1920, 1080)

# Ursina/Panda key name → generic key (matches PygameInputManager / handle_keydown).
_URSINA_KEY_MAP = {
    'escape': 'esc',
    'space': 'space',
    'tab': 'tab',
    'enter': 'enter',
    'backspace': 'backspace',
    'equals': '=',
    'plus': '+',
    'minus': '-',
    'backquote': '`',
    'left bracket': '[',
    'right bracket': ']',
    # Note: '1'–'9', 'a'–'z', 'f1'–'f12' are usually identical in both systems.
}


def ursina_key_to_input_event(key: str) -> InputEvent | None:
    """Translate Ursina ``input(key)`` string to one engine InputEvent, or None to ignore."""
    ks = str(key).strip()
    kl = ks.lower()

    if kl.endswith(' hold'):
        return None
    # Do not treat mouse wheel events as key-up releases ('scroll up' ends with ' up').
    if kl.endswith(' up') and kl not in (
        'page up',
        'gamepad dpad up',
        'scroll up',
    ):
        return None

    if kl in ('left mouse down', 'right mouse down', 'middle mouse down',
              'left mouse up', 'right mouse up', 'middle mouse up', 'double click'):
        return None
    if kl == 'scroll up':
        return InputEvent(type='WHEEL', wheel_y=1)
    if kl == 'scroll down':
        return InputEvent(type='WHEEL', wheel_y=-1)
    if 'mouse' in kl or 'gamepad' in kl or 'arrow' in kl:
        return None

    if kl in _URSINA_KEY_MAP:
        return InputEvent(type='KEYDOWN', key=_URSINA_KEY_MAP[kl])
    # Function keys
    if len(kl) <= 3 and kl.startswith('f') and kl[1:].isdigit():
        return InputEvent(type='KEYDOWN', key=kl)
    # Single printable character (letters, digits, symbols like / ? ! etc.)
    if len(ks) == 1:
        if ks.isalpha():
            return InputEvent(type='KEYDOWN', key=ks.lower())
        if ks.isprintable():
            return InputEvent(type='KEYDOWN', key=ks)
    return None


def ursina_text_to_input_event(text: str) -> InputEvent | None:
    """Bridge one Ursina text character through the existing SDL text route.

    Text callbacks preserve layout, case, and Unicode; raw key names cannot.
    Control keys still travel through ``ursina_key_to_input_event``.
    """
    if not isinstance(text, str) or len(text) != 1 or not text.isprintable():
        return None
    return InputEvent(
        type='KEYDOWN',
        key='',
        raw_event=pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UNKNOWN, unicode=text),
    )


class UrsinaInputManager(InputManager):
    def __init__(self, virtual_screen_size: tuple[int, int] = _DEFAULT_VIRTUAL_SCREEN):
        # We need to queue events since Ursina handles events via callbacks 
        # (input(key) function) rather than a pollable event queue.
        # However, for our engine, we will try to mimic standard key states.
        self._event_queue = []
        # PM WK20: fixed virtual resolution; map window pixels → engine.screen (stretch).
        self._virtual_w = max(1, int(virtual_screen_size[0]))
        self._virtual_h = max(1, int(virtual_screen_size[1]))
        
        # We'll hook into Ursina's global input callback if needed later, 
        # but for an MVP headless viewer, we might not even need to generate dynamic 
        # mousedown/up events, just state-based polling.

    def set_virtual_screen_size(self, size: tuple[int, int]) -> None:
        """Match engine.screen / HUD size when Ursina window is resized (WK22 R3 dynamic canvas)."""
        self._virtual_w = max(1, int(size[0]))
        self._virtual_h = max(1, int(size[1]))

    def virtual_screen_size(self) -> tuple[int, int]:
        """Current virtual HUD canvas size (the space ``get_mouse_pos`` maps into)."""
        return (self._virtual_w, self._virtual_h)

    def queue_event(self, event: InputEvent):
        """Called by Ursina's input() hook to push events to the engine."""
        self._event_queue.append(event)

    def get_events(self) -> list[InputEvent]:
        # Return and clear the queue
        events = list(self._event_queue)
        self._event_queue.clear()
        return events

    def get_mouse_pos(self) -> tuple[int, int]:
        """Map Ursina window pointer → pygame-style pixels on the virtual engine.screen.

        Ursina (see ursina.mouse.Mouse): x = ((px/W) - 0.5) * aspect_ratio,
        y = -((py/H) - 0.5). Invert to window pixels, then scale to engine HUD size (matches ``engine.screen``).
        """
        if not window:
            return (0, 0)
        W = int(window.size[0])
        H = int(window.size[1])
        if W <= 0 or H <= 0:
            return (0, 0)
        ar = float(window.aspect_ratio)
        if ar <= 1e-9:
            ar = 1.0
        mx = float(mouse.x)
        my = float(mouse.y)
        # Inverse of Ursina's mapping from pixel → normalized
        px_x = (mx / ar + 0.5) * W
        px_y = (0.5 - my) * H
        px_x = max(0.0, min(float(W - 1), px_x))
        px_y = max(0.0, min(float(H - 1), px_y))
        ew, eh = self._virtual_w, self._virtual_h
        sx = int(round(px_x * ew / W))
        sy = int(round(px_y * eh / H))
        sx = max(0, min(ew - 1, sx))
        sy = max(0, min(eh - 1, sy))
        return (sx, sy)

    def is_key_pressed(self, key_str: str) -> bool:
        # Map our generic key back to Ursina's key names if necessary
        ursina_key = key_str
        for u_key, gen_key in _URSINA_KEY_MAP.items():
            if gen_key == key_str:
                ursina_key = u_key
                break
                
        return bool(held_keys.get(ursina_key, 0))

    def is_mouse_focused(self) -> bool:
        """True only while the native window is actually in the foreground.

        WK156: the old ``return True`` stub made alt-tab/unfocused edge
        scrolling possible (the pointer coordinates are clamped to the window
        edge, so a lost-focus pointer looks permanently parked on an edge).
        Falls back to True when no native window exists (headless/tests).
        """
        try:
            from ursina import application

            base = getattr(application, "base", None)
            win = getattr(base, "win", None) if base is not None else None
            if win is None:
                return True
            props = win.get_properties()
            return bool(props.get_foreground())
        except Exception:
            return True

    def pointer_in_window(self) -> bool:
        """True only while the OS pointer is inside the native window.

        ``get_mouse_pos`` clamps to the window edges, so this is the only
        reliable "pointer actually present" signal for edge scrolling.
        Falls back to True when no mouse watcher exists (headless/tests).
        """
        try:
            from ursina import application

            base = getattr(application, "base", None)
            mw = getattr(base, "mouseWatcherNode", None) if base is not None else None
            if mw is None:
                return True
            return bool(mw.hasMouse())
        except Exception:
            return True

    def get_key_mods(self) -> dict:
        return {
            'ctrl': bool(held_keys.get('control', 0) or held_keys.get('left control', 0)),
            'shift': bool(held_keys.get('shift', 0) or held_keys.get('left shift', 0)),
            'alt': bool(held_keys.get('alt', 0) or held_keys.get('left alt', 0))
        }

