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

WK162 / W10 additions (Agent 08; additive — the legacy API above is untouched):
``add_tip_message`` is the tip-class seam (priority 1, TIP_MESSAGE_DURATION_MS
= 6000 ms so guidance stays readable), and ``PreWaveHireNudge`` is the
pre-wave hire nudge: from ~8 sim-seconds, while the player has hired NOBODY, a
persistent "Hire heroes (H) — $100" banner renders until the first hire
(latched; it never returns after a death). Presentation-only: no sim writes,
no RNG; sim time via game.sim.timebase. Wiring (hud.py is W7-owned): HUD owns
one PreWaveHireNudge and calls ``nudge.render(hud, surface, game_state)`` in
the render tail (exact request in the wk162 report).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pygame

from config import COLOR_WHITE, HERO_HIRE_COST
from game.sim.timebase import now_ms as sim_now_ms
from game.ui.widgets import TextLabel

if TYPE_CHECKING:
    from game.ui.hud import HUD


_KILL_MESSAGE = re.compile(r"^(.+) slew a (.+)! \(\+(\d+)g, \+(\d+)xp\)$")

# WK162: tip-class messages stay readable ~6 s (was the generic 3 s cap).
TIP_MESSAGE_DURATION_MS = 6000
TIP_MESSAGE_COLOR = (220, 220, 255)

# WK162: the hire nudge arms at ~8 sim-seconds with zero heroes — BEFORE the
# 30 s Goblin Warband (today's bounty tip fires only after the wave spawns).
NUDGE_AT_SIM_MS = 8000
NUDGE_TEXT = f"Hire heroes (H) — ${HERO_HIRE_COST}"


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
    if text.endswith(" destroyed"):
        # Keep a building loss visible through a burst of ordinary kill notices.
        add_priority_message(hud, text, (255, 130, 108), 2, 6000)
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


def add_tip_message(hud: "HUD", text: str, color: tuple[int, int, int] = TIP_MESSAGE_COLOR) -> None:
    """WK162 tip-class message: guidance copy readable for ~6 s (priority 1)."""
    add_priority_message(hud, text, color, 1, TIP_MESSAGE_DURATION_MS)


class PreWaveHireNudge:
    """WK162 pre-wave hire nudge (persistent banner, not a timed message).

    Visible while ALL of these hold:
      * >= NUDGE_AT_SIM_MS of sim time since the HUD session started, and
      * the player has never hired a hero this session (latched off at the
        first hero observed — it does not come back when heroes die).

    Read-only over game_state; renders a steady banner under the top bar /
    toast lane. The existing wave toast keeps its own lane (the banner stacks
    below ``hud._toast_banner_height`` exactly like the message log).
    """

    def __init__(self) -> None:
        self._hired_latched = False
        self._banner_cache: "pygame.Surface | None" = None

    def active(self, hud: "HUD", game_state: dict) -> bool:
        if self._hired_latched:
            return False
        if list(game_state.get("heroes") or []):
            self._hired_latched = True
            return False
        elapsed = int(sim_now_ms()) - int(getattr(hud, "_session_start_ms", 0))
        return elapsed >= NUDGE_AT_SIM_MS

    def render(self, hud: "HUD", surface: pygame.Surface, game_state: dict) -> None:
        if not self.active(hud, game_state):
            return
        if self._banner_cache is None:
            font = hud.font_medium
            label = font.render(NUDGE_TEXT, True, (255, 225, 140))
            pad_x, pad_y = 16, 8
            banner = pygame.Surface(
                (label.get_width() + pad_x * 2, label.get_height() + pad_y * 2),
                pygame.SRCALPHA,
            )
            banner.fill((30, 24, 10, 235))
            pygame.draw.rect(banner, (230, 190, 90), banner.get_rect(), 2)
            banner.blit(label, (pad_x, pad_y))
            self._banner_cache = banner
        banner = self._banner_cache
        x = (surface.get_width() - banner.get_width()) // 2
        # Below the toast lane AND the message log (same stacking rule the POI
        # toasts use) so nothing overdraws the nudge or vice versa.
        y = (hud.top_bar_height + 12
             + int(getattr(hud, "_toast_banner_height", 0) or 0)
             + len(getattr(hud, "messages", []) or []) * 18)
        surface.blit(banner, (x, y))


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
        # Keep the feed legible over snow, sky and bright spell effects.
        rect = text.get_rect(topleft=(x_offset+7,y_offset))
        pygame.draw.rect(surface, (16,27,41), rect.inflate(14,3), border_radius=3)
        pygame.draw.line(surface, color, (x_offset+2,y_offset), (x_offset+2,rect.bottom-1), 2)
        surface.blit(text, rect)
        y_offset += max(18, rect.height+4)
