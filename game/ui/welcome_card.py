"""WK162 / W10 "The First Ten Minutes" — Welcome card (Agent 08).

A fresh play session starts PAUSED on this 3-line modal so a brand-new player
gets the survival loop before the 30 s Goblin Warband:

    1. press H now to hire at least HIRE_TARGET (12) heroes before the 0:30
       warband (the starting guilds already hire — no building needed),
    2. steer them with B (bounty) / N (Go-To flag),
    3. Space recenters on the castle; F3 / the '?' chip lists every control.

It also carries the Easy/Normal/Hard pick. The pick writes the AUTHORITATIVE
difficulty state (``game.systems.difficulty.DifficultySystem``) the moment a
pill is clicked — i.e. BEFORE play starts — so the 30 s opening already runs
at the chosen difficulty (there is no parallel UI-only difficulty copy).
"Begin" re-applies the selection defensively and unpauses.

Headless / QA bypass (``should_show_welcome``):
    * ``KINGDOM_SKIP_WELCOME=1`` — never show (explicit override).
    * ``KINGDOM_SKIP_WELCOME=0`` — always show (capture rigs).
    * unset — default-ON skip under ``DETERMINISTIC_SIM=1`` or pytest
      (``PYTEST_CURRENT_TEST``), mirroring ``game/events.py``
      ``_strict_subscriber_faults``: every existing fixture, digest scenario,
      soak and playtest child is untouched without edits.

First-run help surfacing: a tiny presentation-only marker file under the
save dir parent (``%APPDATA%/KingdomSim``) records that the welcome card has
been seen once. On the very first Begin the card asks the HUD for a 6 s
tip-class message pointing at F3 (``hud_messages.add_tip_message``); the
persistent ``HelpChip`` ('?') stays available in every session.

Determinism: presentation-only. No sim writes besides the explicit player
actions (difficulty set + engine pause flag — the same seams the pause menu
and ESC keyboard path already use). No RNG, no wall-clock reads into sim.

Wiring (engine.py / hud.py are W8/W7-owned — exact requests in the wk162
report; this module is self-contained and capture/test-driven until then):
    * engine session start: ``card = WelcomeCard(w, h, difficulty_system=...,
      engine=engine); card.maybe_open_fresh_session()``
    * input: while ``card.visible`` route clicks to ``card.handle_click`` and
      keydowns to ``card.handle_key`` (both consume everything — modal).
    * hud render tail: ``card.render(surface, mouse_pos)`` and
      ``help_chip.render(surface, mouse_pos)`` + click routing to
      ``help_chip.handle_click(pos, hud)``.
"""

from __future__ import annotations

import json
import os

import pygame

from config import BOUNTY_REWARD_LOW, HERO_HIRE_COST, INITIAL_WAVE
from game.ui.royal_objectives import HIRE_TARGET
from game.ui.theme import UITheme
from game.ui.widgets import ModalPanel, NineSlice

# ---------------------------------------------------------------------------
# Copy (single source so tests + captures assert the exact player-facing text)
# ---------------------------------------------------------------------------

WELCOME_TITLE = "Welcome, Sovereign"


def _clock(seconds: float) -> str:
    """Sim-seconds as the m:ss a player reads off the wave countdown."""
    total = max(0, int(round(float(seconds))))
    return f"{total // 60}:{total % 60:02d}"


# WK173 U1d: the old "press H ($100 at a guild)" read as "build a guild
# first" — the starting guilds already hire, so the line says press H NOW and
# names the real need (the 0:30 warband beats a small army; see HIRE_TARGET).
WELCOME_GUIDANCE_LINES: tuple[str, ...] = (
    f"Goblins attack at {_clock(INITIAL_WAVE.trigger_sec)} — press H now to hire "
    f"at least {HIRE_TARGET} heroes (${HERO_HIRE_COST} each).",
    f"Guide them: B places a bounty (${BOUNTY_REWARD_LOW}+), N plants a Go-To flag.",
    "Space recenters on your castle. F3 (or the ? chip) lists every control.",
)

# Matches the pause-menu difficulty page copy (game/ui/pause_menu.py).
DIFFICULTY_CHOICES: tuple[tuple[str, str, str], ...] = (
    ("easy", "Easy", "Slower spawns, weaker enemies"),
    ("normal", "Normal", "Balanced challenge"),
    ("hard", "Hard", "Faster spawns, tougher enemies"),
)

BEGIN_LABEL = "Begin"
FIRST_RUN_F3_TIP = "Tip: press F3 any time for the full controls list."


# ---------------------------------------------------------------------------
# Headless / QA bypass gate
# ---------------------------------------------------------------------------

def should_show_welcome() -> bool:
    """True when a fresh session should open on the welcome card.

    ``KINGDOM_SKIP_WELCOME=1`` forces skip, ``=0`` forces show; unset defaults
    to SKIP under DETERMINISTIC_SIM / pytest so every existing headless
    fixture, digest scenario and playtest child behaves exactly as before.
    """
    override = os.getenv("KINGDOM_SKIP_WELCOME", "")
    if override == "1":
        return False
    if override == "0":
        return True
    if os.getenv("DETERMINISTIC_SIM", "0") == "1":
        return False
    if "PYTEST_CURRENT_TEST" in os.environ:
        return False
    return True


# ---------------------------------------------------------------------------
# First-run marker (presentation-only; never read by sim code)
# ---------------------------------------------------------------------------

def _first_run_marker_path() -> str:
    from game.paths import get_save_dir

    return str(get_save_dir().parent / "ui_first_run.json")


def is_first_run() -> bool:
    """True until :func:`mark_first_run_seen` persists the marker.

    ``KINGDOM_FORCE_FIRST_RUN=1`` forces True (capture rigs); any filesystem
    error reads as "not first run" so a locked profile can never re-pester.
    """
    if os.getenv("KINGDOM_FORCE_FIRST_RUN", "") == "1":
        return True
    try:
        return not os.path.isfile(_first_run_marker_path())
    except Exception:
        return False


def mark_first_run_seen() -> None:
    if os.getenv("KINGDOM_FORCE_FIRST_RUN", "") == "1":
        return  # capture rigs stay "first run"; never persist from a rig
    try:
        path = _first_run_marker_path()
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"welcome_seen": True}, fh)
    except Exception:
        pass  # purely presentational; losing the marker only re-shows a hint


# ---------------------------------------------------------------------------
# '?' help chip (persistent, tiny; toggles the existing F3 overlay)
# ---------------------------------------------------------------------------

class HelpChip:
    """Small circular '?' chip that toggles ``hud.show_help`` on click.

    Rendered to the LEFT of the HUD's existing "F3: Help" hint (top-right,
    below the top bar) so it never covers the help overlay itself.
    """

    SIZE = 20

    def __init__(self) -> None:
        self.rect: pygame.Rect | None = None
        self._font = pygame.font.Font(None, 18)
        self._label = self._font.render("?", True, (235, 225, 180))

    def layout(self, screen_width: int, top_bar_height: int) -> pygame.Rect:
        self.rect = pygame.Rect(
            int(screen_width) - self.SIZE - 8, int(top_bar_height) + 6,
            self.SIZE, self.SIZE,
        )
        return self.rect

    def render(self, surface: pygame.Surface, mouse_pos: tuple[int, int] | None = None,
               *, top_bar_height: int = 48, help_open: bool = False) -> None:
        rect = self.layout(surface.get_width(), int(top_bar_height))
        hovered = bool(mouse_pos and rect.collidepoint(mouse_pos))
        bg = (82, 74, 46) if (hovered or help_open) else (46, 46, 60)
        pygame.draw.circle(surface, bg, rect.center, self.SIZE // 2)
        pygame.draw.circle(surface, (200, 180, 110) if (hovered or help_open) else (110, 110, 130),
                           rect.center, self.SIZE // 2, 1)
        surface.blit(self._label, (rect.centerx - self._label.get_width() // 2,
                                   rect.centery - self._label.get_height() // 2))

    def handle_click(self, pos: tuple[int, int], hud) -> bool:
        if self.rect is not None and self.rect.collidepoint(pos):
            if hud is not None and hasattr(hud, "toggle_help"):
                hud.toggle_help()
            return True
        return False


# ---------------------------------------------------------------------------
# The welcome card modal
# ---------------------------------------------------------------------------

class WelcomeCard:
    """Centered 3-line welcome modal with difficulty pick + Begin."""

    PANEL_W = 560
    PANEL_H = 312

    def __init__(self, screen_width: int, screen_height: int, *,
                 difficulty_system=None, engine=None, hud=None) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.visible = False
        self.begin_completed = False
        self._shown_once = False
        self.theme = UITheme()
        self.difficulty_system = difficulty_system
        self.engine = engine
        self.hud = hud
        self._panel_tex_modal = "assets/ui/kingdomsim_ui_cc0/panels/panel_modal.png"
        self._button_tex_normal = "assets/ui/kingdomsim_ui_cc0/buttons/button_normal.png"
        self._button_tex_hover = "assets/ui/kingdomsim_ui_cc0/buttons/button_hover.png"
        self._button_slice_border = 6

        self.modal = ModalPanel(
            screen_width=self.screen_width,
            screen_height=self.screen_height,
            panel_width=self.PANEL_W,
            panel_height=self.PANEL_H,
            texture_path=self._panel_tex_modal,
            slice_border=8,
        )

        self.selected_level_key: str = self._current_level_key()
        self.difficulty_rects: dict[str, pygame.Rect] = {}
        self.begin_rect: pygame.Rect | None = None
        self._mouse_pos: tuple[int, int] = (0, 0)
        self._was_paused_before_open = False

    # -- session lifecycle ---------------------------------------------------

    def _current_level_key(self) -> str:
        ds = self.difficulty_system
        current = getattr(getattr(ds, "current", None), "value", None)
        return str(current) if current in {k for k, _l, _d in DIFFICULTY_CHOICES} else "normal"

    def maybe_open_fresh_session(self) -> bool:
        """Open once per session, honoring the headless/QA bypass gate."""
        if self._shown_once or not should_show_welcome():
            return False
        self.open()
        return True

    def open(self) -> None:
        self.visible = True
        self._shown_once = True
        self.begin_completed = False
        self.selected_level_key = self._current_level_key()
        engine = self.engine
        if engine is not None:
            self._was_paused_before_open = bool(getattr(engine, "paused", False))
            engine.paused = True  # same presentation seam the ESC menu uses

    def _apply_difficulty(self, level_key: str) -> None:
        """Write the pick into the AUTHORITATIVE DifficultySystem immediately."""
        self.selected_level_key = str(level_key)
        ds = self.difficulty_system
        if ds is None or getattr(ds, "locked", False):
            return
        try:
            from game.systems.difficulty import DifficultyLevel

            ds.set_difficulty(DifficultyLevel(self.selected_level_key))
        except Exception:
            pass  # unknown key: keep the system's current level

    def begin(self) -> None:
        """Apply the (already-authoritative) pick, unpause, fire first-run tip."""
        self._apply_difficulty(self.selected_level_key)
        self.visible = False
        self.begin_completed = True
        engine = self.engine
        if engine is not None:
            engine.paused = False
        first = is_first_run()
        mark_first_run_seen()
        if first:
            hud = self.hud or getattr(engine, "hud", None)
            if hud is not None and hasattr(hud, "messages"):
                from game.ui import hud_messages

                hud_messages.add_tip_message(hud, FIRST_RUN_F3_TIP)

    # -- input (modal: consumes everything while visible) --------------------

    def handle_click(self, pos: tuple[int, int]) -> bool:
        if not self.visible:
            return False
        for key, rect in self.difficulty_rects.items():
            if rect.collidepoint(pos):
                self._apply_difficulty(key)
                return True
        if self.begin_rect is not None and self.begin_rect.collidepoint(pos):
            self.begin()
            return True
        return True  # clicks never leak to the world while the card is up

    def handle_key(self, key: str) -> bool:
        """Keyboard path: 1/2/3 pick difficulty, Enter begins. Consumes all."""
        if not self.visible:
            return False
        key = str(key).lower()
        picks = {"1": "easy", "2": "normal", "3": "hard"}
        if key in picks:
            self._apply_difficulty(picks[key])
            return True
        if key in ("enter", "return", "13", "kp_enter"):
            self.begin()
            return True
        return True  # Space/B/N/etc. stay guidance, not actions, until Begin

    def update_hover(self, pos: tuple[int, int]) -> None:
        self._mouse_pos = (int(pos[0]), int(pos[1]))

    def on_resize(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.modal.screen_width = self.screen_width
        self.modal.screen_height = self.screen_height
        self.modal._backdrop_cache = None

    # -- render ---------------------------------------------------------------

    def _pill(self, surface: pygame.Surface, rect: pygame.Rect, text: str, *,
              selected: bool) -> None:
        hovered = rect.collidepoint(self._mouse_pos)
        tex = self._button_tex_hover if (hovered or selected) else self._button_tex_normal
        if not NineSlice.render(surface, rect, tex, border=self._button_slice_border):
            pygame.draw.rect(surface, (70, 80, 100) if (hovered or selected) else (50, 50, 65), rect)
        border = (220, 190, 90) if selected else ((120, 130, 160) if hovered else self.theme.panel_border)
        pygame.draw.rect(surface, border, rect, 2 if selected else 1)
        label = self.theme.font_body.render(text, True, self.theme.text)
        surface.blit(label, (rect.centerx - label.get_width() // 2,
                             rect.centery - label.get_height() // 2))

    def render(self, surface: pygame.Surface, mouse_pos: tuple[int, int] | None = None) -> None:
        if not self.visible:
            return
        if mouse_pos is not None:
            self.update_hover(mouse_pos)
        w, h = surface.get_size()
        if (w, h) != (self.screen_width, self.screen_height):
            self.on_resize(w, h)
        # Short windows: keep the card inside the screen.
        self.modal.panel_height = min(self.PANEL_H, max(300, self.screen_height - 24))
        self.modal.panel_width = min(self.PANEL_W, max(420, self.screen_width - 40))

        self.modal.render_backdrop(surface)
        self.modal.render_panel(surface)
        panel_rect = self.modal.get_panel_rect()
        pad = 18
        x = panel_rect.x + pad
        inner_w = panel_rect.width - pad * 2

        # Title
        title = self.theme.font_title.render(WELCOME_TITLE, True, (235, 215, 150))
        shadow = self.theme.font_title.render(WELCOME_TITLE, True, (20, 20, 30))
        y = panel_rect.y + 16
        surface.blit(shadow, (panel_rect.centerx - title.get_width() // 2 + 1, y + 1))
        surface.blit(title, (panel_rect.centerx - title.get_width() // 2, y))
        y += title.get_height() + 10

        # The 3 guidance lines
        for line in WELCOME_GUIDANCE_LINES:
            surf = self.theme.font_body.render(line, True, (225, 225, 235))
            surface.blit(surf, (x, y))
            y += surf.get_height() + 6
        y += 8

        # Difficulty pick
        label = self.theme.font_body.render("Choose your challenge:", True, (210, 210, 225))
        surface.blit(label, (x, y))
        y += label.get_height() + 6
        self.difficulty_rects = {}
        gap = 8
        pill_w = (inner_w - gap * (len(DIFFICULTY_CHOICES) - 1)) // len(DIFFICULTY_CHOICES)
        for i, (key, text, _desc) in enumerate(DIFFICULTY_CHOICES):
            rect = pygame.Rect(x + i * (pill_w + gap), y, pill_w, 34)
            self._pill(surface, rect, text, selected=(key == self.selected_level_key))
            self.difficulty_rects[key] = rect
        y += 34 + 4
        desc_text = next((d for k, _t, d in DIFFICULTY_CHOICES if k == self.selected_level_key), "")
        desc = self.theme.font_small.render(desc_text, True, (150, 150, 165))
        surface.blit(desc, (panel_rect.centerx - desc.get_width() // 2, y))
        y += desc.get_height() + 12

        # Begin
        begin = pygame.Rect(panel_rect.centerx - 90, y, 180, 36)
        self._pill(surface, begin, BEGIN_LABEL, selected=False)
        self.begin_rect = pygame.Rect(begin)
        y = begin.bottom + 8

        foot = self.theme.font_small.render(
            "The realm waits, paused, until you press Begin.", True, (140, 140, 155))
        surface.blit(foot, (panel_rect.centerx - foot.get_width() // 2, y))
