"""WK160 W8 item 5 — full-screen session-outcome modal (defeat, optional victory).

Presentation-only. The modal consumes primitives captured at latch time (a
``GameOutcome``-shaped object plus pre-read Chronicle rows) and never holds live
sim references, so it stays valid while the game sits paused behind it and
cannot leak the old session across a Restart.

Contract (wk160 plan item 5):
- Shown once when the engine latches a ``GameOutcome`` (castle destroyed; or an
  explicit ``record_victory`` call). The game stays paused behind it.
- Shows actual survived time, hero losses (names), bosses slain, gold collected
  and the quest Chronicle (completed/failed history — the Quest Journal
  read-model rows, reused, no new sim state).
- Restart / Quit are the ONLY ways out. ``handle_click`` consumes every click
  while visible; Esc is swallowed upstream (game/input/keyboard.py) so the
  player is never silently dropped back into a dead kingdom.
"""

from __future__ import annotations

from typing import Any

import pygame


def format_survived(ms: int) -> str:
    """mm:ss (or h:mm:ss past the hour) from sim milliseconds."""
    total_s = max(0, int(ms) // 1000)
    h, rem = divmod(total_s, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


_DEFEAT_TITLE = "THE KINGDOM HAS FALLEN"
_VICTORY_TITLE = "VICTORY!"
_DEFEAT_ACCENT = (225, 70, 70)
_VICTORY_ACCENT = (255, 215, 80)
_PANEL_BG = (24, 22, 32)
_PANEL_BORDER = (80, 80, 110)
_TEXT = (225, 225, 235)
_TEXT_DIM = (170, 170, 185)
_OK_COLOR = (170, 220, 170)
_FAIL_COLOR = (255, 130, 130)
_RESTART_BG = (60, 90, 55)
_RESTART_BORDER = (150, 220, 130)
_QUIT_BG = (70, 45, 45)
_QUIT_BORDER = (200, 120, 120)

_MAX_HERO_ROWS = 6
_MAX_CHRONICLE_ROWS = 6


class DefeatModal:
    """Full-screen outcome modal with Restart / Quit as the only exits."""

    def __init__(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.visible = False
        self.outcome: Any | None = None
        self._chronicle: list[tuple[str, str, str, str]] = []  # (status, name, hero, reason)
        self._font_title = pygame.font.Font(None, 46)
        self._font_body = pygame.font.Font(None, 24)
        self._font_small = pygame.font.Font(None, 20)
        self._font_button = pygame.font.Font(None, 28)
        self.restart_rect: pygame.Rect | None = None
        self.quit_rect: pygame.Rect | None = None
        self._panel_rect: pygame.Rect | None = None
        self._dim_cache: pygame.Surface | None = None
        self._dim_cache_size: tuple[int, int] | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def show(self, outcome: Any, chronicle: list | tuple = ()) -> None:
        """Latch the modal visible with primitive copies of the outcome data.

        ``chronicle`` rows may be Quest Journal ``JournalEntry`` objects or
        plain (status, name, hero, reason) tuples; they are flattened to
        primitive strings here so no live read-model object is retained.
        """
        self.outcome = outcome
        self._chronicle = []
        for row in tuple(chronicle or ())[: _MAX_CHRONICLE_ROWS * 2]:
            if isinstance(row, (tuple, list)) and len(row) >= 2:
                status, name = str(row[0]), str(row[1])
                hero = str(row[2]) if len(row) > 2 else ""
                reason = str(row[3]) if len(row) > 3 else ""
            else:
                status = str(getattr(row, "status", "") or "")
                name = str(getattr(row, "name", "") or "Quest")
                hero = str(getattr(row, "hero_name", "") or "")
                reason = str(getattr(row, "outcome_reason", "") or "")
            self._chronicle.append((status, name, hero, reason))
        self.visible = True
        self._layout()

    def hide(self) -> None:
        self.visible = False
        self.outcome = None
        self._chronicle = []

    def on_resize(self, screen_width: int, screen_height: int) -> None:
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        if self.visible:
            self._layout()

    # ------------------------------------------------------------------
    # Input — Restart / Quit only; everything else is consumed.
    # ------------------------------------------------------------------

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        """Return "restart" / "quit" for the buttons; None (consumed) otherwise."""
        if not self.visible:
            return None
        if self.restart_rect is not None and self.restart_rect.collidepoint(pos):
            return "restart"
        if self.quit_rect is not None and self.quit_rect.collidepoint(pos):
            return "quit"
        return None

    # ------------------------------------------------------------------
    # Layout / render
    # ------------------------------------------------------------------

    def _content_rows(self) -> list[tuple[str, str, tuple[int, int, int]]]:
        """(kind, text, color) rows for the stats body."""
        o = self.outcome
        rows: list[tuple[str, str, tuple[int, int, int]]] = []
        survived = format_survived(int(getattr(o, "sim_time_ms", 0) or 0))
        rows.append(("stat", f"Time survived: {survived}", _TEXT))

        heroes_lost = tuple(getattr(o, "heroes_lost", ()) or ())
        rows.append(("stat", f"Heroes lost: {len(heroes_lost)}", _TEXT))
        for hero in heroes_lost[:_MAX_HERO_ROWS]:
            name = str(hero.get("name", "?") if isinstance(hero, dict) else hero)
            cls = str(hero.get("hero_class", "") if isinstance(hero, dict) else "")
            try:
                lvl = int(hero.get("level", 0) or 0) if isinstance(hero, dict) else 0
            except (TypeError, ValueError):
                lvl = 0
            suffix = ""
            if cls:
                suffix = f" ({cls.title()} {lvl})" if lvl > 0 else f" ({cls.title()})"
            rows.append(("sub", f"- {name}{suffix}", _FAIL_COLOR))
        if len(heroes_lost) > _MAX_HERO_ROWS:
            extra = len(heroes_lost) - _MAX_HERO_ROWS
            rows.append(("sub", f"- and {extra} more...", _TEXT_DIM))

        bosses = tuple(getattr(o, "bosses_slain", ()) or ())
        if bosses:
            rows.append(("stat", f"Bosses slain: {len(bosses)} - {', '.join(str(b) for b in bosses[:4])}"
                         + (" ..." if len(bosses) > 4 else ""), _VICTORY_ACCENT))
        else:
            rows.append(("stat", "Bosses slain: 0", _TEXT))

        rows.append(("stat", f"Gold collected in taxes: {int(getattr(o, 'gold_taxes', 0) or 0)}g", _TEXT))
        qc = int(getattr(o, "quests_completed", 0) or 0)
        qf = int(getattr(o, "quests_failed", 0) or 0)
        rows.append(("stat", f"Quests: {qc} completed / {qf} failed", _TEXT))

        if self._chronicle:
            rows.append(("head", "Chronicle of the Realm", _TEXT_DIM))
            shown = 0
            for status, name, hero, reason in self._chronicle:
                if shown >= _MAX_CHRONICLE_ROWS:
                    extra = len(self._chronicle) - shown
                    plural = "deed" if extra == 1 else "deeds"
                    rows.append(("sub", f"... and {extra} earlier {plural}", _TEXT_DIM))
                    break
                ok = status in ("completed",)
                mark = "+" if ok else "x"
                color = _OK_COLOR if ok else _FAIL_COLOR
                text = f"{mark} {name}"
                if hero:
                    text += f" - {hero}"
                if reason and not ok:
                    text += f" ({reason})"
                rows.append(("sub", text, color))
                shown += 1
        return rows

    def _layout(self) -> None:
        w, h = self.screen_width, self.screen_height
        rows = self._content_rows() if self.outcome is not None else []
        row_h = self._font_body.get_linesize()
        sub_h = self._font_small.get_linesize()
        body_h = 0
        for kind, _text, _color in rows:
            body_h += row_h if kind in ("stat", "head") else sub_h
        title_h = self._font_title.get_linesize()
        button_h = 44
        hint_h = self._font_small.get_linesize()
        pad = 22
        panel_h = pad + title_h + 10 + row_h + 8 + body_h + 14 + button_h + 8 + hint_h + pad
        panel_w = max(420, min(640, w - 80))
        panel_h = min(panel_h, h - 40)
        panel = pygame.Rect(0, 0, panel_w, panel_h)
        panel.center = (w // 2, h // 2)
        self._panel_rect = panel

        btn_w = min(190, (panel_w - pad * 2 - 16) // 2)
        by = panel.bottom - pad - hint_h - 8 - button_h
        self.restart_rect = pygame.Rect(panel.centerx - btn_w - 8, by, btn_w, button_h)
        self.quit_rect = pygame.Rect(panel.centerx + 8, by, btn_w, button_h)

    def render(self, surface: pygame.Surface) -> None:
        if not self.visible or self.outcome is None:
            return
        sw, sh = surface.get_size()
        if (sw, sh) != (self.screen_width, self.screen_height):
            self.on_resize(sw, sh)
        if self._panel_rect is None:
            self._layout()

        # Full-screen dim: the dead kingdom stays visible but clearly inert.
        if self._dim_cache is None or self._dim_cache_size != (sw, sh):
            dim = pygame.Surface((sw, sh), pygame.SRCALPHA)
            dim.fill((8, 6, 10, 185))
            self._dim_cache = dim
            self._dim_cache_size = (sw, sh)
        surface.blit(self._dim_cache, (0, 0))

        panel = self._panel_rect
        is_victory = str(getattr(self.outcome, "result", "defeat")) == "victory"
        accent = _VICTORY_ACCENT if is_victory else _DEFEAT_ACCENT
        pygame.draw.rect(surface, _PANEL_BG, panel)
        pygame.draw.rect(surface, accent, panel, 3)
        pygame.draw.rect(surface, _PANEL_BORDER, panel.inflate(-8, -8), 1)

        pad = 22
        y = panel.y + pad
        title = _VICTORY_TITLE if is_victory else _DEFEAT_TITLE
        tsurf = self._font_title.render(title, True, accent)
        surface.blit(tsurf, (panel.centerx - tsurf.get_width() // 2, y))
        y += self._font_title.get_linesize() + 10

        reason = str(getattr(self.outcome, "reason", "") or "").replace("_", " ")
        if is_victory:
            sub = "The scenario goal was achieved." if not reason else f"Goal achieved: {reason}."
        elif reason in ("", "castle destroyed"):
            sub = "The castle was destroyed."
        else:
            sub = f"The castle was destroyed. ({reason})"
        ssurf = self._font_body.render(sub, True, _TEXT_DIM)
        surface.blit(ssurf, (panel.centerx - ssurf.get_width() // 2, y))
        y += self._font_body.get_linesize() + 8

        row_h = self._font_body.get_linesize()
        sub_h = self._font_small.get_linesize()
        x_stat = panel.x + pad
        x_sub = panel.x + pad + 18
        clip_bottom = (self.restart_rect.top if self.restart_rect else panel.bottom) - 10
        for kind, text, color in self._content_rows():
            font = self._font_body if kind in ("stat", "head") else self._font_small
            step = row_h if kind in ("stat", "head") else sub_h
            if y + step > clip_bottom:
                break
            x = x_stat if kind in ("stat", "head") else x_sub
            surface.blit(font.render(text, True, color), (x, y))
            y += step

        # Buttons — the only exits. Esc is deliberately inert (keyboard.py).
        for rect, label, bg, border in (
            (self.restart_rect, "Restart", _RESTART_BG, _RESTART_BORDER),
            (self.quit_rect, "Quit", _QUIT_BG, _QUIT_BORDER),
        ):
            if rect is None:
                continue
            pygame.draw.rect(surface, bg, rect)
            pygame.draw.rect(surface, border, rect, 2)
            lsurf = self._font_button.render(label, True, (240, 240, 240))
            surface.blit(lsurf, (rect.centerx - lsurf.get_width() // 2,
                                 rect.centery - lsurf.get_height() // 2))

        hint = self._font_small.render(
            "Restart founds a new kingdom. Esc will not dismiss this.", True, _TEXT_DIM
        )
        hint_y = panel.bottom - pad - self._font_small.get_linesize() + 4
        surface.blit(hint, (panel.centerx - hint.get_width() // 2, hint_y))
