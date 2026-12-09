"""HUD status-message log, extracted from game.ui.hud (WK102).

Append/expire/draw the short status messages (e.g. combat-kill notices) shown at
the top of the screen. add_message FIFO-caps at 5; update() prunes entries older
than hud.message_duration (3000ms); render_messages draws the stack at
top_bar_height+10. All message STATE (hud.messages, hud.message_duration) and the
fonts (hud.font_small) live on the HUD instance and are reached here via the ``hud``
argument; HUD keeps 1-line delegating wrappers (exact names: add_message, update,
render_messages -- update() is called every frame by engine.py). Acyclic: hud.py
imports this module lazily inside the wrappers; this module imports only pygame +
config.COLOR_WHITE (config does NOT import game.ui) + game.ui.widgets (leaf module,
no hud import) + HUD under TYPE_CHECKING.

Mythos S3 (hud-compose-trims): render_messages re-ran ``font.render`` for every
visible message EVERY frame; it now reuses the bounded global text-surface cache
(``TextLabel.get_surface``, game/ui/widgets.py) keyed (font, text, color) — same
pixels, ~zero per-frame cost while the message list is unchanged.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pygame

from config import COLOR_WHITE
from game.ui.widgets import TextLabel

if TYPE_CHECKING:
    from game.ui.hud import HUD


_KILL_MESSAGE = re.compile(r"^(.+) slew a (.+)! \(\+(\d+)g, \+(\d+)xp\)$")


def add_message(hud: "HUD", text: str, color: tuple[int, int, int] = COLOR_WHITE) -> None:
    now = pygame.time.get_ticks()
    kill = _KILL_MESSAGE.fullmatch(text)
    if kill:
        hero, enemy, gold, xp = kill.groups()
        key = (hero, enemy)
        for message in reversed(hud.messages):
            if message.get("kill_key") == key and now - message["time"] < 2000:
                message["count"] += 1
                message["gold"] += int(gold)
                message["xp"] += int(xp)
                plural = "wolves" if enemy == "wolf" else enemy + ("es" if enemy.endswith("s") else "s")
                message["text"] = (f"{hero} slew {message['count']} {plural}! "
                                   f"(+{message['gold']}g, +{message['xp']}xp)")
                message["time"] = now
                return
        entry = _append_message(hud, text, color, 1, hud.message_duration)
        entry.update(kill_key=key, count=1, gold=int(gold), xp=int(xp))
        return
    # Keep the simulation's legacy message contract. The contextual lifecycle
    # banner supersedes its generic failure line only when that consumer is bound.
    if getattr(hud, "_lifecycle_event_bus", None) is not None and text == "A quest failed — the reward is forfeit.":
        return
    crisis = text.startswith("GAME OVER") or "low health" in text.lower()
    add_priority_message(hud, text, color, 3 if crisis else 0,
                         6000 if crisis else hud.message_duration)


def _append_message(hud, text, color, priority, duration):
    entry = {"text": text, "color": color, "time": pygame.time.get_ticks(),
             "priority": priority, "duration": duration}
    hud.messages.append(entry)
    if len(hud.messages) > 5:
        # Equal-priority messages retain the old FIFO behavior.
        lowest = min(range(len(hud.messages)), key=lambda i: hud.messages[i].get("priority", 0))
        hud.messages.pop(lowest)
    return entry


def add_priority_message(hud, text, color, priority, duration):
    now = pygame.time.get_ticks()
    for message in hud.messages:
        if message["text"] == text and now - message["time"] < 500:
            message["priority"] = max(priority, message.get("priority", 0))
            return
    _append_message(hud, text, color, priority, duration)


def update_messages(hud: "HUD") -> None:
    current_time = pygame.time.get_ticks()
    hud.messages = [msg for msg in hud.messages if current_time - msg["time"] < msg.get("duration", hud.message_duration)]


def render_messages(hud: "HUD", surface: pygame.Surface, left_rect: pygame.Rect | None = None) -> None:
    y_offset = hud.top_bar_height + 10 + getattr(hud, "_toast_banner_height", 0)
    x_offset = 10
    if left_rect and left_rect.width > 0:
        x_offset = left_rect.right + 10
    for msg in sorted(hud.messages, key=lambda message: -message.get("priority", 0)):
        color = msg["color"]
        if isinstance(color, (tuple, list)) and len(color) == 3:
            # Cached path (mythos hud-compose-trims): identical to font.render —
            # TextLabel.get_surface calls the same render on first miss.
            text = TextLabel.get_surface(hud.font_small, msg["text"], color)
        else:
            # Exotic color objects (alpha, pygame.Color) keep the direct render.
            text = hud.font_small.render(msg["text"], True, color)
        surface.blit(text, (x_offset, y_offset))
        y_offset += 18
