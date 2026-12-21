"""Guild speech bubble. ChatPanel owns the transcript, typing and reply delivery."""
from __future__ import annotations

import pygame

from game.ui.chat_panel import _wrap_text
from game.ui.widgets import TextLabel

_INK = (31, 21, 17)
_PAPER = (255, 237, 201)
_GOLD = (246, 193, 108)
_FAINT = (203, 184, 159)
_BRONZE = (151, 105, 60)


class GuildChat:
    def __init__(self, panel, available):
        self.panel = panel
        self.available = available
        self.drafts = {}
        self.close_rect = self.send_rect = self.bubble = None
        self._history_key = None
        self._lines = []
        self._offset = self._limit = 0

    def talk_to(self, hero):
        panel = self.panel
        if panel.hero_target is hero:
            return
        if panel.hero_target is not None:
            self.drafts[panel.hero_target.hero_id] = panel._input_text
        panel.start_conversation(hero)
        panel._input_text = self.drafts.pop(hero.hero_id, "")
        self._history_key = None

    def scroll(self, steps):
        self._offset = max(0, min(self._limit, self._offset + steps * 2))

    def _ready(self):
        return (self.available and not self.panel.waiting_for_response
                and pygame.time.get_ticks() >= self.panel.next_send_ms)

    def submit(self, commands):
        # Keep a draft intact if Enter was pressed before the reply/cooldown.
        if self._ready() and self.panel.submit_draft():
            commands.send_player_message(self.panel.hero_target, self.panel.get_pending_message())

    def _transcript(self, font, width):
        panel = self.panel
        history = panel.conversation_history
        petition = getattr(panel.hero_target, "petition", "") if self.available else ""
        key = (font, width, len(history), id(history[-1]) if history else None, panel.waiting_for_response, petition)
        if self._history_key == key:
            return
        self._history_key = key
        self._offset = 0
        lines = []
        if petition:
            history = panel._display_history(panel.hero_target, history)
        for entry in history:
            player = entry.get("role") == "player"
            for line in _wrap_text(font, entry.get("text", ""), width):
                lines.append((line, _GOLD if player else _PAPER, player))
            if entry.get("direct_hint"):
                for line in _wrap_text(font, entry["direct_hint"], width):
                    lines.append((line, (163, 222, 186), False))
        if panel.waiting_for_response:
            lines.append((panel._thinking_text("..."), _FAINT, False))
        if not lines:
            lines.append(("What would you like to ask?" if self.available else
                          "Hero conversations require the LLM to be enabled.", _FAINT, False))
        self._lines = lines

    def render(self, surface, bounds, anchor, foot, mouse, font, title):
        """Draw separately from the cached room so typing never repaints the backdrop."""
        compact = foot < 100
        pad = 12 if compact else 17
        width = min(530, bounds.w - 2 * pad - 12)
        bottom = anchor.top - 14
        top = max(bounds.top + (76 if compact else 98), bottom - 190)
        x = max(bounds.left + pad, min(anchor.centerx - width // 2, bounds.right - width - pad))
        bubble = self.bubble = pygame.Rect(x, top, width, bottom - top)
        pygame.draw.rect(surface, (13, 9, 7), bubble.move(0, 4), border_radius=12)
        pygame.draw.rect(surface, _INK, bubble, border_radius=12)
        pygame.draw.rect(surface, _GOLD, bubble, 2, border_radius=12)
        cx = max(bubble.left + 19, min(anchor.centerx, bubble.right - 19))
        tail = [(cx - 11, bottom - 3), (anchor.centerx, bottom + 10), (cx + 11, bottom - 3)]
        pygame.draw.polygon(surface, _INK, tail)
        pygame.draw.lines(surface, _GOLD, False, tail, 2)
        self.close_rect = pygame.Rect(bubble.right - 33, top + 5, 26, 25)
        close = self.close_rect
        if close.collidepoint(mouse):
            pygame.draw.rect(surface, (100, 63, 34), close, border_radius=5)
        for sign in (-1, 1):
            pygame.draw.line(surface, _PAPER, (close.centerx - 5, close.centery - 5 * sign),
                             (close.centerx + 5, close.centery + 5 * sign), 2)
        panel = self.panel
        hero = panel.hero_target
        label = f"{hero.name}    /    {hero.hero_class.title()}  Lv. {hero.level}"
        name = TextLabel.get_surface(title, label, _GOLD)
        surface.blit(name, (x + pad, top + 18 - name.get_height() // 2),
                     (0, 0, width - pad - 40, name.get_height()))
        pygame.draw.line(surface, _BRONZE, (x + pad, top + 34), (bubble.right - pad, top + 34))
        self._transcript(font, width - 2 * pad - 6)
        step = font.get_linesize() + 3
        count = max(1, (bubble.height - 49) // step)
        self._limit = max(0, len(self._lines) - count)
        self._offset = min(self._limit, self._offset)
        start = self._limit - self._offset
        for i, (text, color, player) in enumerate(self._lines[start:start + count]):
            line = TextLabel.get_surface(font, text, color)
            tx = bubble.right - pad - 4 - line.get_width() if player else x + pad
            surface.blit(line, (tx, top + 41 + i * step))
        if self._limit:
            track = bubble.height - 52
            thumb = max(8, track * count // len(self._lines))
            y = top + 41 + round((track - thumb) * start / self._limit)
            pygame.draw.rect(surface, _BRONZE, (bubble.right - 8, y, 3, thumb), border_radius=1)

        entry = pygame.Rect(bounds.x + pad + 6, bounds.bottom - foot + 7,
                            bounds.w - 2 * pad - 108, 36 if compact else 43)
        self.send_rect = pygame.Rect(entry.right + 9, entry.top, 87, entry.height)
        pygame.draw.rect(surface, (14, 11, 10), entry, border_radius=5)
        pygame.draw.rect(surface, _BRONZE, entry, 1, border_radius=5)
        draft = panel._input_text
        pending = panel.waiting_for_response
        placeholder = "Type a message..." if self.available else "Chat unavailable"
        text = TextLabel.get_surface(font, draft or placeholder, _PAPER if draft else _FAINT)
        tx = min(entry.left + 10, entry.right - 13 - text.get_width())
        old = surface.get_clip()
        surface.set_clip(entry.inflate(-12, 0))
        surface.blit(text, (tx, entry.centery - text.get_height() // 2))
        if self.available and pygame.time.get_ticks() % 1000 < 500:
            caret = tx + text.get_width() + 2 if draft else tx - 2
            pygame.draw.line(surface, _GOLD, (caret, entry.centery - 9), (caret, entry.centery + 9))
        surface.set_clip(old)
        ready = self._ready() and bool(draft.strip())
        button = self.send_rect
        fill = _GOLD if ready else (60, 44, 32)
        pygame.draw.rect(surface, fill, button, border_radius=5)
        if ready and button.collidepoint(mouse):
            pygame.draw.rect(surface, _PAPER, button, 2, border_radius=5)
        caption = TextLabel.get_surface(font, "Send", _INK if ready else _FAINT)
        surface.blit(caption, caption.get_rect(center=button.center))
        hint = "Enter to send" if self.available else "Chat offline"
        if pending:
            hint = "Waiting for reply"
        elif self.available and not self._ready():
            hint = "Send available shortly"
        if self._limit:
            hint += "    /    Scroll for history"
        hint += "    /    Esc to end chat"
        help_line = TextLabel.get_surface(font, hint, _FAINT)
        surface.blit(help_line, (entry.left, entry.bottom + 7))
