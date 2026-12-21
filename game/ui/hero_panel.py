"""Selected-hero panel renderer extracted from HUD."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import pygame

from config import COLOR_GOLD, COLOR_GREEN, COLOR_WHITE
from game.entities.guard import Guard
from game.entities.tax_collector import TaxCollector
from game.sim.hero_profile import compact_target_label
from game.sim.timebase import now_ms as sim_now_ms
from game.graphics.interior_art import headshot
from game.ui.hud_layout import HERO_LEFT_MIN_H
from game.ui.widgets import HPBar, TextLabel
from game.ui.chat_panel import _wrap_text

MAX_PANEL_CHARS = 48


@lru_cache(maxsize=128)
def _sheet_rows(font, text, width):
    # Measurement and the visible card use the same narrow column.
    return tuple(_wrap_text(font, text, width))


def truncate_panel_line(text: str, max_chars: int = MAX_PANEL_CHARS) -> str:
    """Single-line truncation for narrow hero panel."""
    s = str(text or "").replace("\n", " ").strip()
    if len(s) <= max_chars:
        return s
    return s[: max(0, max_chars - 1)].rstrip() + "…"


def format_gear_line(prefix: str, name: str, bonus: int = 0) -> str:
    """WK131: compact equip-slot line, e.g. ``"W: Iron Sword (+5)"``."""
    label = str(name or "").strip() or "None"
    if int(bonus or 0):
        return f"{prefix}: {label} (+{int(bonus)})"
    return f"{prefix}: {label}"


def format_accessory_mods(mods: dict | None) -> str:
    """WK131: short non-zero stat-mod summary for an accessory dict
    (``{"attack","defense","speed","max_hp"}``), e.g. ``"+2 atk, +2 def"``."""
    if not isinstance(mods, dict):
        return ""
    parts: list[str] = []
    atk = int(mods.get("attack", 0) or 0)
    dfs = int(mods.get("defense", 0) or 0)
    spd = float(mods.get("speed", 0.0) or 0.0)
    mhp = int(mods.get("max_hp", 0) or 0)
    if atk:
        parts.append(f"+{atk} atk")
    if dfs:
        parts.append(f"+{dfs} def")
    if spd:
        parts.append(f"+{spd:g} spd")
    if mhp:
        parts.append(f"+{mhp} hp")
    return ", ".join(parts)


def fit_panel_line(font: pygame.font.Font, text: str, max_width: int) -> str:
    """WK131: pixel-true single-line fit — ellipsize ``text`` so its rendered
    width with ``font`` stays within ``max_width`` (char-count truncation alone
    can overflow the 246px hero-panel column with wide glyphs)."""
    s = str(text or "")
    if max_width <= 0 or font.size(s)[0] <= max_width:
        return s
    while len(s) > 1 and font.size(s + "…")[0] > max_width:
        s = s[:-1]
    return s.rstrip() + "…"


def wrap_bag_names(names, max_chars: int = 38, max_lines: int = 3) -> list[str]:
    """WK131: word-wrap backpack item names (comma-joined) into short lines that
    fit the narrow hero-panel column. Caps at ``max_lines`` with an ellipsis."""
    items = [str(n).strip() for n in (names or ()) if str(n).strip()]
    if not items:
        return []
    lines: list[str] = []
    cur = ""
    for nm in items:
        candidate = nm if not cur else f"{cur}, {nm}"
        if not cur or len(candidate) <= max_chars:
            cur = candidate
        else:
            lines.append(cur)
            cur = nm
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1] + ", …"
    return [truncate_panel_line(line, max_chars) for line in lines]


def intent_label_from_slug(intent: str) -> str:
    """Readable intent sentence from snake_case profile intent slug."""
    raw = str(intent or "").strip()
    if not raw:
        return "Idle"
    mapping = {
        "idle": "Idle",
        "pursuing_bounty": "Pursuing bounty",
        "shopping": "Shopping",
        "returning_to_safety": "Returning to safety",
        "engaging_enemy": "Engaging enemy",
        "defending_building": "Defending building",
        "attacking_lair": "Attacking lair",
    }
    if raw in mapping:
        return mapping[raw]
    return raw.replace("_", " ").title()


def activity_label_from_state(state: str, target: str = "") -> str:
    """Describe observed activity, separately from the last recorded intent."""
    current = str(state or "").strip().upper()
    if current == "MOVING" and str(target or "").strip() == "goal:patrol":
        return "Patrolling"
    return current.replace("_", " ").capitalize() if current else "Unknown"


# Generic intent-refresh records ("idle - moving") that used to overwrite the
# real ambient decision in the "Last decision" line.
_GENERIC_DECISION_REASONS = frozenset({"moving", "no urgent goal"})


def hero_motive_description(hero: Any) -> dict[str, Any] | None:
    """WK161 (W9): the AI's read-only motive semantics for ``hero``.

    Maps the hero's REAL ambient motive / task / dwell to a readable phrase
    ("Scouting the Old Shrine", "Off to the Inn", "Heading home to rest")
    instead of the generic "Moving / Intent: Idle". Agent 06 owns the
    semantics (``ai.behaviors.daily_life.describe_hero_motive``); this panel
    only reads them. Never raises; None means "use the state label".
    """
    try:
        from ai.behaviors.daily_life import describe_hero_motive
    except Exception:
        return None
    try:
        info = describe_hero_motive(hero, now_ms=int(sim_now_ms()))
    except Exception:
        return None
    if not isinstance(info, dict) or not str(info.get("phrase", "") or "").strip():
        return None
    return info


class HeroPanel:
    """Render detailed selected-hero information."""

    def __init__(
        self,
        theme,
        *,
        frame_inner: tuple[int, int, int],
        frame_highlight: tuple[int, int, int],
    ) -> None:
        self.theme = theme
        self._frame_inner = frame_inner
        self._frame_highlight = frame_highlight
        self.font_tiny = pygame.font.Font(None, 16)
        self.menu_scroll_px = 0
        self._menu_scroll_hero_key: str | None = None
        self._menu_max_scroll = 0
        self._measure_surface = None
        self._petition_rect = None
        # WK115 BUG 1: natural full content height of the last-rendered hero card
        # (header + body + small bottom pad, clamped >= HERO_LEFT_MIN_H, NOT clamped
        # to the viewport). Lets the left-column solo layout size the card to its
        # content instead of a fixed fraction. 0 = not yet rendered.
        self.last_content_height = 0
        # WK61-FEAT-005: Chat button state
        self._chat_button_rect: pygame.Rect | None = None
        self._chat_button_visible: bool = False
        # WK135: Inventory button state (same pattern as the Chat button).
        self._inventory_button_rect: pygame.Rect | None = None
        self._inventory_button_visible: bool = False
        self._current_hero = None

    def handle_click(self, mouse_pos: tuple[int, int]) -> dict | None:
        """Check for chat/inventory button clicks. Returns action dict or None."""
        if (self._petition_rect and self._petition_rect.collidepoint(mouse_pos)
                and getattr(self._current_hero, "petition", "")):
            return {"type": "start_conversation", "hero": self._current_hero}
        if (
            self._chat_button_rect is not None
            and self._chat_button_visible
            and self._current_hero is not None
            and self._chat_button_rect.collidepoint(mouse_pos)
        ):
            return {"type": "start_conversation", "hero": self._current_hero}
        # WK135: Inventory button (below Chat) opens the inventory window.
        if (
            self._inventory_button_rect is not None
            and self._inventory_button_visible
            and self._current_hero is not None
            and self._inventory_button_rect.collidepoint(mouse_pos)
        ):
            return {"type": "open_inventory", "hero": self._current_hero}
        return None

    def apply_menu_scroll(self, wheel_y: int) -> bool:
        if wheel_y == 0 or self._menu_max_scroll <= 0:
            return False
        self.menu_scroll_px -= wheel_y * 24
        self.menu_scroll_px = max(0, min(self.menu_scroll_px, self._menu_max_scroll))
        return True

    def measure_content_height(
        self,
        hero,
        rect: pygame.Rect,
        *,
        debug_ui: bool = False,
        hero_profile: Any | None = None,
    ) -> int:
        """Render to a scratch surface (tall rect, no scroll/clip) just to learn the
        natural content height, so the caller can size the on-screen card to its content
        on the SAME frame (WK115 BUG 1). Returns ``last_content_height``.

        The follow-up real ``render()`` at the final rect re-establishes the on-screen
        click rects / scroll state, so the measure pass's side effects are harmless.
        """
        if rect.width <= 0:
            return int(self.last_content_height or 0)
        # Tall scratch rect so nothing clips/scrolls during measurement.
        tall = pygame.Rect(int(rect.x), int(rect.y), int(rect.width), 4000)
        size = (tall.right, tall.bottom)
        if self._measure_surface is None or self._measure_surface.get_size() != size:
            self._measure_surface = pygame.Surface(size, pygame.SRCALPHA)
        # Tall content always fits in this pass. Don't reset the player's scroll
        # to zero before the visible pass, especially on split watch cards.
        saved = self.menu_scroll_px, self._menu_max_scroll, self._menu_scroll_hero_key
        try:
            self.render(
                self._measure_surface,
                hero,
                tall,
                right_close_rect=None,
                debug_ui=debug_ui,
                hero_profile=hero_profile,
            )
        except Exception:
            pass
        finally:
            self.menu_scroll_px, self._menu_max_scroll, self._menu_scroll_hero_key = saved
        return int(self.last_content_height or 0)

    def _draw_section_divider(self, surface: pygame.Surface, x: int, y: int, width: int) -> None:
        if width <= 0:
            return
        pygame.draw.line(surface, self._frame_inner, (x, y), (x + width, y), 1)
        pygame.draw.line(surface, self._frame_highlight, (x, y + 1), (x + width, y + 1), 1)

    def _right_panel_top_pad(self, rect: pygame.Rect, right_close_rect: pygame.Rect | None) -> int:
        pad = int(self.theme.margin)
        if right_close_rect is not None and right_close_rect.colliderect(rect):
            pad = max(pad, int(right_close_rect.height) + int(self.theme.gutter))
        return pad

    def _compute_hero_intent(self, hero) -> str:
        try:
            if hasattr(hero, "get_intent_snapshot"):
                snap = hero.get_intent_snapshot(now_ms=int(sim_now_ms()))
                if isinstance(snap, dict):
                    intent = str(snap.get("intent", "") or "")
                    if intent:
                        return intent_label_from_slug(intent)
        except Exception:
            pass

        try:
            if isinstance(getattr(hero, "target", None), dict) and hero.target.get("type") == "bounty":
                bounty_type = hero.target.get("bounty_type", "bounty")
                if bounty_type == "attack_lair":
                    return "Attacking lair (bounty)"
                if bounty_type == "defend_building":
                    return "Defending building (bounty)"
                return "Pursuing bounty"
        except Exception:
            pass

        state = str(getattr(getattr(hero, "state", None), "name", "") or "").upper()
        if state == "FIGHTING":
            return "Engaging enemy"
        if state == "SHOPPING":
            return "Shopping"
        if state == "RETREATING":
            return "Returning to safety"
        if state == "RESTING":
            return "Resting"
        if state == "MOVING":
            return "Moving"
        if state == "IDLE":
            return "Idle"
        return state.title() if state else "Idle"

    @staticmethod
    def _ambient_decision_line(hero: Any, decision_line: str, motive_info: dict[str, Any]) -> str:
        """WK161: replace the generic "idle - moving" refresh record with the
        hero's real ambient choice (same phrase the bark announced)."""
        try:
            last = None
            if hasattr(hero, "get_intent_snapshot"):
                snap = hero.get_intent_snapshot(now_ms=int(sim_now_ms()))
                if isinstance(snap, dict):
                    last = snap.get("last_decision")
            generic = True
            if isinstance(last, dict):
                action = str(last.get("action", "") or "")
                reason = str(last.get("reason", "") or "").strip().lower()
                generic = action in ("idle", "") and reason in _GENERIC_DECISION_REASONS
            if not generic:
                return decision_line
            since = int(motive_info.get("since_ms", 0) or 0)
            age = max(0.0, (float(sim_now_ms()) - float(since)) / 1000.0) if since > 0 else None
            text = str(motive_info["phrase"])
            return f"Last decision: {text}" + (f" ({age:.0f}s ago)" if age is not None else "")
        except Exception:
            return decision_line

    def _format_last_decision(
        self, hero: Any, *, last_decision_override: dict[str, Any] | None = None
    ) -> tuple[str, tuple[int, int, int]]:
        action = None
        target = ""
        reason = ""
        age_s = None

        ld0 = last_decision_override if isinstance(last_decision_override, dict) else None
        if ld0 is not None:
            action = ld0.get("action", None)
            reason_raw = ld0.get("reason", "")
            reason = reason_raw if isinstance(reason_raw, str) else ""
            age_ms = ld0.get("age_ms", None)
            if age_ms is not None:
                try:
                    age_s = max(0.0, float(age_ms) / 1000.0)
                except Exception:
                    age_s = None

        try:
            if action is None and hasattr(hero, "get_intent_snapshot"):
                snap = hero.get_intent_snapshot(now_ms=int(sim_now_ms()))
                if isinstance(snap, dict):
                    last_decision = snap.get("last_decision", None)
                    if isinstance(last_decision, dict):
                        action = last_decision.get("action", None)
                        reason_raw = last_decision.get("reason", "")
                        reason = reason_raw if isinstance(reason_raw, str) else ""
                        age_ms = last_decision.get("age_ms", None)
                        if age_ms is not None:
                            try:
                                age_s = max(0.0, float(age_ms) / 1000.0)
                            except Exception:
                                age_s = None
        except Exception:
            pass

        try:
            legacy = getattr(hero, "last_llm_action", None) or {}
            if isinstance(legacy, dict):
                action = action or legacy.get("action", None)
                target_raw = legacy.get("target", "")
                target = target_raw if isinstance(target_raw, str) else ""
                if not reason:
                    reason_raw = legacy.get("reasoning", "")
                    reason = reason_raw if isinstance(reason_raw, str) else ""
        except Exception:
            pass

        if not action:
            return "Last decision: (none yet)", (150, 150, 150)

        if age_s is None:
            try:
                t_ms = int(getattr(hero, "last_llm_decision_time", 0) or 0)
                if t_ms > 0:
                    age_s = max(0.0, (float(sim_now_ms()) - float(t_ms)) / 1000.0)
            except Exception:
                age_s = None

        parts = [str(action)]
        if target:
            parts.append(f"-> {target}")
        if age_s is not None:
            parts.append(f"({age_s:.0f}s ago)")
        head = " ".join(parts)

        reason = (reason or "").strip().replace("\n", " ")
        if reason:
            if len(reason) > 70:
                reason = reason[:67].rstrip() + "..."
            return f"Last decision: {head} - {reason}", COLOR_WHITE
        return f"Last decision: {head}", COLOR_WHITE

    def _render_tax_collector(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        tc: TaxCollector,
        *,
        right_close_rect: pygame.Rect | None = None,
    ) -> None:
        """Render left-panel content for selected Tax Collector (wk16)."""
        panel_width = int(rect.width)
        panel_x = int(rect.x)
        panel_y = int(rect.y)
        pad = self._right_panel_top_pad(rect, right_close_rect)
        y = panel_y + pad
        bar_width = panel_width - (pad * 2)

        header_h = 28
        header_rect = pygame.Rect(panel_x + 6, panel_y + pad - 4, panel_width - 12, header_h)
        pygame.draw.rect(surface, (35, 35, 45), header_rect)
        pygame.draw.rect(surface, self._frame_inner, header_rect, 1)
        pygame.draw.line(
            surface,
            self._frame_highlight,
            (header_rect.left + 1, header_rect.top + 1),
            (header_rect.right - 2, header_rect.top + 1),
            1,
        )
        TextLabel.render(
            surface,
            self.theme.font_title,
            "Tax Collector",
            (panel_x + pad, header_rect.y + (header_rect.height - self.theme.font_title.get_height()) // 2),
            COLOR_WHITE,
            shadow_color=(20, 20, 30),
        )
        y = header_rect.bottom + 6

        state_name = str(getattr(tc.state, "name", "UNKNOWN")).replace("_", " ").title()
        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Status: {state_name}",
            (panel_x + pad, y),
            (200, 200, 200),
            shadow_color=(25, 25, 35),
        )
        y += self.theme.font_small.get_height() + 6

        self._draw_section_divider(surface, panel_x + pad, y, bar_width)
        y += 6
        TextLabel.render(
            surface,
            self.theme.font_small,
            "Gold",
            (panel_x + pad, y),
            (180, 180, 200),
            shadow_color=(20, 20, 30),
        )
        y += self.theme.font_small.get_height() + 4
        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Carried: {int(getattr(tc, 'carried_gold', 0))}",
            (panel_x + pad, y),
            COLOR_GOLD,
            shadow_color=(25, 25, 35),
        )
        y += 14
        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Total collected: {int(getattr(tc, 'total_collected', 0))}",
            (panel_x + pad, y),
            (220, 220, 220),
            shadow_color=(25, 25, 35),
        )
        y += self.theme.font_small.get_height()
        # WK115 BUG 1: content-size the solo card (header top to last line + pad).
        self.last_content_height = max(HERO_LEFT_MIN_H, int(y) - panel_y + 8)

    def _render_guard(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        guard: Guard,
        *,
        right_close_rect: pygame.Rect | None = None,
    ) -> None:
        """Render left-panel content for selected Guard."""
        panel_width = int(rect.width)
        panel_x = int(rect.x)
        panel_y = int(rect.y)
        pad = self._right_panel_top_pad(rect, right_close_rect)
        y = panel_y + pad
        bar_width = panel_width - (pad * 2)

        header_h = 28
        header_rect = pygame.Rect(panel_x + 6, panel_y + pad - 4, panel_width - 12, header_h)
        pygame.draw.rect(surface, (35, 35, 45), header_rect)
        pygame.draw.rect(surface, self._frame_inner, header_rect, 1)
        pygame.draw.line(
            surface,
            self._frame_highlight,
            (header_rect.left + 1, header_rect.top + 1),
            (header_rect.right - 2, header_rect.top + 1),
            1,
        )
        TextLabel.render(
            surface,
            self.theme.font_title,
            "Guard",
            (panel_x + pad, header_rect.y + (header_rect.height - self.theme.font_title.get_height()) // 2),
            COLOR_WHITE,
            shadow_color=(20, 20, 30),
        )
        y = header_rect.bottom + 6

        post_name = "Guard"
        home = getattr(guard, "home_building", None)
        if home is not None and hasattr(home, "building_type"):
            btype = str(getattr(home, "building_type", "") or "").replace("_", " ").title()
            post_name = f"Post: {btype}" if btype else "Guard"
        TextLabel.render(
            surface,
            self.theme.font_small,
            post_name,
            (panel_x + pad, y),
            (200, 200, 200),
            shadow_color=(25, 25, 35),
        )
        y += self.theme.font_small.get_height() + 6

        state_name = str(getattr(getattr(guard, "state", None), "name", "IDLE")).replace("_", " ").title()
        TextLabel.render(
            surface,
            self.theme.font_small,
            f"State: {state_name}",
            (panel_x + pad, y),
            (200, 200, 200),
            shadow_color=(25, 25, 35),
        )
        y += self.theme.font_small.get_height() + 6

        self._draw_section_divider(surface, panel_x + pad, y, bar_width)
        y += 6
        TextLabel.render(
            surface,
            self.theme.font_small,
            "Vitals",
            (panel_x + pad, y),
            (180, 180, 200),
            shadow_color=(20, 20, 30),
        )
        y += self.theme.font_small.get_height() + 4

        hp_line = f"HP: {int(getattr(guard, 'hp', 0))}/{int(getattr(guard, 'max_hp', 1))}"
        TextLabel.render(
            surface,
            self.theme.font_small,
            hp_line,
            (panel_x + pad, y),
            COLOR_WHITE,
            shadow_color=(25, 25, 35),
        )
        y += self.theme.font_small.get_height() + 6

        bar_rect = pygame.Rect(panel_x + pad, y, bar_width, 8)
        HPBar.render(
            surface,
            bar_rect,
            int(getattr(guard, "hp", 0)),
            int(max(1, getattr(guard, "max_hp", 1))),
            color_scheme={
                "bg": (60, 60, 60),
                "good": COLOR_GREEN,
                "border": (20, 20, 25),
            },
        )
        y += bar_rect.height + 6

        atk = int(getattr(guard, "attack_power", 0))
        TextLabel.render(
            surface,
            self.theme.font_small,
            f"ATK: {atk}",
            (panel_x + pad, y),
            (220, 220, 220),
            shadow_color=(25, 25, 35),
        )
        y += self.theme.font_small.get_height()
        # WK115 BUG 1: content-size the solo card (header top to last line + pad).
        self.last_content_height = max(HERO_LEFT_MIN_H, int(y) - panel_y + 8)

    def _render_plan(self, surface, hero, x, y, width, viewport, chat_open):
        """The sim supplies the actual plan and petition. Never promote model prose to a lead."""
        font = self.theme.font_small
        step = font.get_height() + 3
        petition = getattr(hero, "petition", "")
        if petition and not chat_open:
            wrapped = _sheet_rows(font, petition, width - 18)
            card = pygame.Rect(x, y + 2, width, (len(wrapped) + 1) * step + 14)
            self._petition_rect = card.clip(viewport)
            hovered = self._petition_rect.collidepoint(pygame.mouse.get_pos())
            pygame.draw.rect(surface, (84, 63, 36) if hovered else (59, 46, 32), card, border_radius=4)
            pygame.draw.rect(surface, (210, 158, 84), card, 1, border_radius=4)
            ty = card.top + 7
            for row in wrapped:
                TextLabel.render(surface, font, row, (x + 9, ty), (255, 237, 201))
                ty += step
            TextLabel.render(surface, font, "Chat to reply  /  yes, no or wait", (x + 9, ty + 2), (255, 204, 110))
            y = card.bottom + 7
        plan = getattr(hero, "story_plan", "")
        reason = getattr(hero, "plan_reason", "") if plan else ""
        goal = hero.life.goal
        if goal and goal.lower() in reason.lower():
            reason = ""
        for label, value in (("Plan", plan), ("Why", reason), ("Goal", goal)):
            if not value:
                continue
            TextLabel.render(surface, font, label, (x, y), (159, 241, 217), shadow_color=(40, 41, 41))
            for row in _sheet_rows(font, value, width - 35):
                TextLabel.render(surface, font, row, (x + 35, y), (247, 242, 229), shadow_color=(40, 41, 41))
                y += step
            y += 3
        return y + 4

    def _render_personal(self, surface, life, x, y, width):
        font = self.theme.font_small
        step = font.get_height() + 3
        width -= 16
        x += 8
        origin = _sheet_rows(font, life.origin, width)
        ties = [(label, _sheet_rows(font, name, width - 76))
                for label, name in (("Party", life.party), ("Companion", life.companion),
                                    ("Rival", life.rival)) if name]
        news = _sheet_rows(font, life.news[-1], width - 10) if life.news else ()
        line_count = 1 + len(origin) + sum(len(rows) for _, rows in ties) + len(news)
        card = pygame.Rect(x - 8, y, width + 16, 18 + line_count * step + 5 * bool(ties) + 5 * bool(news))
        pygame.draw.rect(surface, (30, 40, 51), card, border_radius=4)
        y += 8
        trust = int(getattr(life, "trust", 0) or 0)
        feeling = "Trusts you" if trust > 0 else "Wary of you" if trust < 0 else "Neutral to you"
        color = (147, 214, 187) if trust >= 0 else (246, 166, 148)
        trust_x = x + width - font.size(feeling)[0]
        outlook = f"{life.mood.capitalize()} {life.stage}"
        TextLabel.render(surface, font, fit_panel_line(font, outlook, trust_x - x - 4), (x, y), (238, 191, 103))
        TextLabel.render(surface, font, feeling, (trust_x, y), color)
        y += step + 3
        for row in origin:
            TextLabel.render(surface, font, row, (x, y), (238, 233, 219))
            y += step
        if ties:
            y += 5
        for label, rows in ties:
            TextLabel.render(surface, font, label, (x, y), (159, 177, 202))
            for row in rows:
                TextLabel.render(surface, font, row, (x + 76, y), (228, 234, 242))
                y += step
        if news:
            y += 5
            pygame.draw.line(surface, (85, 152, 149), (x, y), (x, y + len(news) * step - 3), 2)
            for row in news:
                TextLabel.render(surface, font, row, (x + 8, y), (151, 208, 207))
                y += step
        return card.bottom + 6

    def _render_standard_hero(
        self,
        surface: pygame.Surface,
        hero: Any,
        rect: pygame.Rect,
        *,
        hero_profile: Any | None,
        right_close_rect: pygame.Rect | None,
        debug_ui: bool,
        chat_open: bool,
    ) -> None:
        """Main hero sheet — prefers ``hero_profile`` when present (WK49 read model)."""
        panel_width = int(rect.width)
        panel_x = int(rect.x)
        panel_y = int(rect.y)
        pad = self._right_panel_top_pad(rect, right_close_rect)
        y = panel_y + pad
        bar_width = panel_width - (pad * 2)

        prof = hero_profile

        hid = ""
        pname = str(getattr(hero, "name", "Hero"))
        hc = str(getattr(hero, "hero_class", "hero")).replace("_", " ")
        class_line = f"{hc.title()} Lv.{int(getattr(hero, 'level', 1) or 1)}"
        personality = str(getattr(hero, "personality", "") or "").strip()

        xp_val = int(getattr(hero, "xp", 0) or 0)
        xp_need = max(1, int(getattr(hero, "xp_to_level", 100) or 100))
        hp_v = int(getattr(hero, "hp", 0) or 0)
        max_hp_v = max(1, int(getattr(hero, "max_hp", 1) or 1))

        atk_s = getattr(hero, "attack", 0)
        atk_v = int(atk_s() if callable(atk_s) else atk_s)
        def_s = getattr(hero, "defense", 0)
        def_v = int(def_s() if callable(def_s) else def_s)

        gold_v = int(getattr(hero, "gold", 0) or 0)
        tax_v = int(getattr(hero, "taxed_gold", 0) or 0)
        potion_count = int(getattr(hero, "potions", 0))
        weapon_name = hero.weapon["name"] if getattr(hero, "weapon", None) else "Fists"
        armor_name = hero.armor["name"] if getattr(hero, "armor", None) else "None"
        # WK131: equip-slot key stats + accessory + backpack.
        wpn_raw = getattr(hero, "weapon", None)
        weapon_bonus = int(wpn_raw.get("attack", 0) or 0) if isinstance(wpn_raw, dict) else 0
        arm_raw = getattr(hero, "armor", None)
        armor_bonus = int(arm_raw.get("defense", 0) or 0) if isinstance(arm_raw, dict) else 0
        acc_raw = getattr(hero, "accessory", None)
        if isinstance(acc_raw, dict):
            accessory_name = str(acc_raw.get("name", "") or "")
            accessory_mods = format_accessory_mods(acc_raw)
        elif acc_raw is not None:  # tolerate an ItemDef-shaped accessory
            accessory_name = str(getattr(acc_raw, "name", "") or "")
            accessory_mods = format_accessory_mods(
                {
                    "attack": getattr(acc_raw, "attack", 0),
                    "defense": getattr(acc_raw, "defense", 0),
                    "speed": getattr(acc_raw, "speed", 0.0),
                    "max_hp": getattr(acc_raw, "max_hp", 0),
                }
            )
        else:
            accessory_name = ""
            accessory_mods = ""
        bag_raw = getattr(hero, "backpack", None) or ()
        bag_names = [str(getattr(it, "name", it)) for it in bag_raw]
        bag_capacity = int(getattr(hero, "backpack_capacity", 5) or 5)

        intent_display = self._compute_hero_intent(hero)
        state_display = str(getattr(getattr(hero, "state", None), "name", "IDLE"))
        target_display = compact_target_label(hero) if prof is None else str(getattr(prof, "current_target", "") or "")

        ld_override = None
        locations_line = ""

        known_places_live = 0
        plc_discovered_stat = 0
        tiles_r = atk_k = btc = gearn = buys = 0
        memories: tuple[Any, ...] = ()

        if prof is not None:
            try:
                idn = getattr(prof, "identity", None)
                pname = str(getattr(idn, "name", pname))
                hid = str(getattr(idn, "hero_id", "") or "").strip()
                hc = str(getattr(idn, "hero_class", "") or hc).replace("_", " ")
                personality = str(getattr(idn, "personality", "") or "").strip()
                class_line = f"{hc.title()} Lv.{int(getattr(idn, 'level', 1) or 1)}"
            except Exception:
                hid = ""

            try:
                pr = getattr(prof, "progression", None)
                if pr is not None:
                    xp_val = int(getattr(pr, "xp", xp_val))
                    xp_need = max(1, int(getattr(pr, "xp_to_level", xp_need)))
            except Exception:
                pass

            try:
                vit = getattr(prof, "vitals", None)
                if vit is not None:
                    hp_v = int(getattr(vit, "hp", hp_v))
                    max_hp_v = max(1, int(getattr(vit, "max_hp", max_hp_v)))
                    atk_v = int(getattr(vit, "attack", atk_v))
                    def_v = int(getattr(vit, "defense", def_v))
            except Exception:
                pass

            try:
                inv = getattr(prof, "inventory", None)
                if inv is not None:
                    gold_v = int(getattr(inv, "gold", gold_v))
                    tax_v = int(getattr(inv, "taxed_gold", tax_v))
                    potion_count = int(getattr(inv, "potions", potion_count))
                    wpn = getattr(inv, "weapon_name", "")
                    arm = getattr(inv, "armor_name", "")
                    if str(wpn or "").strip():
                        weapon_name = str(wpn)
                        weapon_bonus = int(getattr(inv, "weapon_attack", weapon_bonus) or 0)
                    if str(arm or "").strip():
                        armor_name = str(arm)
                        armor_bonus = int(getattr(inv, "armor_defense", armor_bonus) or 0)
                    # WK131: accessory name + backpack names from the snapshot
                    # (stat mods stay sourced from the live hero accessory dict).
                    acc_n = str(getattr(inv, "accessory_name", "") or "").strip()
                    if acc_n:
                        accessory_name = acc_n
                    bag_snap = getattr(inv, "backpack", None)
                    if bag_snap is not None:
                        bag_names = [str(n) for n in bag_snap]
            except Exception:
                pass

            try:
                ld_override = getattr(prof, "last_decision", None)
                ci = getattr(prof, "current_intent", "")
                cs = getattr(prof, "current_state", "")
                if str(ci):
                    intent_display = intent_label_from_slug(str(ci))
                if str(cs):
                    state_display = str(cs)
                locations_line = truncate_panel_line(
                    f"{getattr(prof, 'current_location', '')} | {getattr(prof, 'current_target', '')}"
                )
            except Exception:
                ld_override = None

            try:
                kpr = getattr(prof, "known_places", None)
                known_places_live = len(tuple(kpr or ()))
            except Exception:
                known_places_live = 0

            try:
                cr = getattr(prof, "career", None)
                if cr is not None:
                    tiles_r = int(getattr(cr, "tiles_revealed", 0))
                    plc_discovered_stat = int(getattr(cr, "places_discovered", 0))
                    atk_k = int(getattr(cr, "enemies_defeated", 0))
                    btc = int(getattr(cr, "bounties_claimed", 0))
                    gearn = int(getattr(cr, "gold_earned", 0))
                    buys = int(getattr(cr, "purchases_made", 0))
            except Exception:
                pass

            try:
                memories = tuple(getattr(prof, "recent_memory", ()) or ())
            except Exception:
                memories = ()

        muted = (150, 150, 155)
        line_skip_sm = self.theme.font_small.get_height()
        line_skip_tiny = self.font_tiny.get_height()

        # Keep the portrait, name and class together above the scrollable sheet.
        portrait = headshot(hc.lower()) if panel_width >= 180 else None
        header_rect = pygame.Rect(panel_x + 6, panel_y + pad - 4, panel_width - 12, 58)
        pygame.draw.rect(surface, (25, 35, 49), header_rect)
        pygame.draw.rect(surface, self._frame_inner, header_rect, 1)
        tx = header_rect.left + 5
        if portrait is not None:
            surface.blit(portrait, (tx, header_rect.top + 5))
            tx += portrait.get_width() + 8
        # The pin and close buttons occupy the right end of the first line.
        name_width = max(1, header_rect.right - tx - 52)
        font = self.theme.font_title
        if font.size(pname)[0] > name_width:
            font = self.theme.font_body
        TextLabel.render(surface, font, fit_panel_line(font, pname, name_width),
                         (tx, header_rect.top + 17 - font.get_height() // 2), COLOR_WHITE)
        TextLabel.render(surface, self.theme.font_small,
                         fit_panel_line(self.theme.font_small, class_line, max(1, header_rect.right - tx - 4)),
                         (tx, header_rect.top + 40 - line_skip_sm // 2), (238, 191, 103))
        y = header_rect.bottom + 4

        sk = str(getattr(hero, "hero_id", "") or "") or str(id(hero))
        if self._menu_scroll_hero_key != sk:
            self._menu_scroll_hero_key = sk
            self.menu_scroll_px = 0
        body_start = int(y)
        viewport_top = body_start
        viewport_h = max(0, int(rect.bottom) - viewport_top)
        viewport = pygame.Rect(int(panel_x), int(viewport_top), int(panel_width), int(viewport_h))
        scroll_off = int(self.menu_scroll_px)
        prev_clip = surface.get_clip()
        # Clip on the first frame too, before the scroll extent is known. This
        # prevents long text and newly expanded content escaping the rail.
        if viewport_h > 0 and viewport.width > 0:
            surface.set_clip(viewport)

        if debug_ui and hid and hid not in {"", "?"}:
            TextLabel.render(
                surface,
                self.font_tiny,
                truncate_panel_line(f"id:{hid}", 44),
                (panel_x + pad, y - scroll_off),
                muted,
                shadow_color=(20, 20, 30),
            )
            y += line_skip_tiny + 2

        if personality:
            TextLabel.render(
                surface,
                self.font_tiny,
                truncate_panel_line(f"Pers: {personality}"),
                (panel_x + pad, y - scroll_off),
                (210, 210, 235),
                shadow_color=(20, 20, 30),
            )
            y += line_skip_tiny + 4

        # The sim's current state/target describe observed activity. Its recorded
        # intent can lag behind that state, so never label intent as "Now".
        activity = activity_label_from_state(state_display, target_display)
        # WK161 (W9 visible motive): prefer the AI's real motive phrase over
        # the bare state ("Moving") and, for ambient motives, over the generic
        # "Intent: Idle" that the intent refresh writes for every walk.
        motive_info = hero_motive_description(hero)
        if motive_info is not None:
            activity = str(motive_info["phrase"])
            label = str(motive_info.get("intent_label", "") or "")
            if label and intent_display in ("Idle", "Moving", ""):
                intent_display = label
        for activity_line in _wrap_text(self.theme.font_body, f"Activity: {activity}", bar_width)[:2]:
            TextLabel.render(surface, self.theme.font_body, activity_line,
                             (panel_x + pad, y - scroll_off), (230, 210, 135))
            y += self.theme.font_body.get_height() + 2
        lost = getattr(hero, "displaced_from", None)
        if lost:
            hall = str(getattr(lost, "value", lost)).replace("_", " ").title()
            lodging = "Lodging at the Inn" if hero.home_building else "No lodging"
            membership = f"{hall} slot reserved" if hero.reserved_guild else f"Seeking a {hall}"
            for line in (lodging, *_wrap_text(self.theme.font_small, membership, bar_width)):
                TextLabel.render(surface, self.theme.font_small, line,
                                 (panel_x + pad, y - scroll_off), (238, 191, 103))
                y += line_skip_sm + 2
        life = getattr(hero, "life", None)
        if life is not None:
            y = self._render_plan(surface, hero, panel_x + pad, y - scroll_off,
                                  bar_width, viewport, chat_open) + scroll_off
        if life is None or debug_ui:
            decision_line, decision_color = self._format_last_decision(
                hero, last_decision_override=ld_override if isinstance(ld_override, dict) else None
            )
            if motive_info is not None and motive_info.get("ambient"):
                decision_line = self._ambient_decision_line(hero, decision_line, motive_info)
            reason_lines = _wrap_text(self.theme.font_small, decision_line, bar_width)
            for index, reason_line in enumerate(reason_lines[:3]):
                if index == 2 and len(reason_lines) > 3:
                    reason_line = fit_panel_line(self.theme.font_small, reason_line + " ...", bar_width)
                TextLabel.render(surface, self.theme.font_small, reason_line,
                                 (panel_x + pad, y - scroll_off), decision_color)
                y += line_skip_sm + 2
            TextLabel.render(surface, self.theme.font_small,
                             fit_panel_line(self.theme.font_small, f"Intent: {intent_display}", bar_width),
                             (panel_x + pad, y - scroll_off), muted)
            y += line_skip_sm + 8

        TextLabel.render(
            surface,
            self.font_tiny,
            f"XP {xp_val}/{xp_need}",
            (panel_x + pad, y - scroll_off),
            (180, 200, 255),
            shadow_color=(20, 20, 30),
        )
        y += line_skip_tiny + 4
        xp_bar = pygame.Rect(panel_x + pad, y - scroll_off, bar_width, 7)
        HPBar.render(
            surface,
            xp_bar,
            xp_val,
            xp_need,
            progress=True,
            color_scheme={
                "bg": (45, 50, 62),
                "good": (120, 170, 230),
                "warn": (150, 190, 240),
                "bad": (90, 120, 170),
                "border": (20, 22, 30),
            },
        )
        y += xp_bar.height + 8

        TextLabel.render(
            surface,
            self.theme.font_small,
            f"HP: {hp_v}/{max_hp_v}",
            (panel_x + pad, y - scroll_off),
            COLOR_WHITE,
            shadow_color=(25, 25, 35),
        )
        y += line_skip_sm + 4

        hp_bar_rect = pygame.Rect(panel_x + pad, y - scroll_off, bar_width, 8)
        HPBar.render(
            surface,
            hp_bar_rect,
            hp_v,
            max_hp_v,
            color_scheme={
                "bg": (60, 60, 60),
                "good": COLOR_GREEN,
                "border": (20, 20, 25),
            },
        )
        y += hp_bar_rect.height + 6

        if life is not None:
            y = self._render_personal(surface, life, panel_x + pad, y - scroll_off, bar_width) + scroll_off
        self._draw_section_divider(surface, panel_x + pad, y - scroll_off, bar_width)
        y += 6
        TextLabel.render(
            surface,
            self.theme.font_small,
            "Vitals",
            (panel_x + pad, y - scroll_off),
            (180, 180, 200),
            shadow_color=(20, 20, 30),
        )
        y += line_skip_sm + 4
        TextLabel.render(
            surface,
            self.theme.font_small,
            truncate_panel_line(f"ATK: {atk_v}  DEF: {def_v}"),
            (panel_x + pad, y - scroll_off),
            (220, 220, 220),
            shadow_color=(25, 25, 35),
        )
        y += 14

        self._draw_section_divider(surface, panel_x + pad, y - scroll_off, bar_width)
        y += 6
        TextLabel.render(
            surface,
            self.theme.font_small,
            "Economy",
            (panel_x + pad, y - scroll_off),
            (180, 180, 200),
            shadow_color=(20, 20, 30),
        )
        y += line_skip_sm + 4

        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Gold: {gold_v}",
            (panel_x + pad, y - scroll_off),
            COLOR_GOLD,
            shadow_color=(25, 25, 35),
        )
        y += 14

        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Taxed: {tax_v}",
            (panel_x + pad, y - scroll_off),
            (220, 180, 90),
            shadow_color=(25, 25, 35),
        )
        y += 14

        self._draw_section_divider(surface, panel_x + pad, y - scroll_off, bar_width)
        y += 6
        TextLabel.render(
            surface,
            self.theme.font_small,
            "Gear",
            (panel_x + pad, y - scroll_off),
            (180, 180, 200),
            shadow_color=(20, 20, 30),
        )
        # WK135: discoverability hint — right-aligned on the Gear header line.
        inv_hint = "(I) Inventory"
        hint_w = self.font_tiny.size(inv_hint)[0]
        TextLabel.render(
            surface,
            self.font_tiny,
            inv_hint,
            (panel_x + pad + bar_width - hint_w, y - scroll_off),
            (150, 165, 200),
            shadow_color=(20, 20, 30),
        )
        y += line_skip_sm + 4

        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Potions: {potion_count}",
            (panel_x + pad, y - scroll_off),
            COLOR_GREEN,
            shadow_color=(25, 25, 35),
        )
        y += 14

        TextLabel.render(
            surface,
            self.theme.font_small,
            fit_panel_line(self.theme.font_small, format_gear_line("W", weapon_name, weapon_bonus), bar_width),
            (panel_x + pad, y - scroll_off),
            COLOR_WHITE,
            shadow_color=(25, 25, 35),
        )
        y += 14
        TextLabel.render(
            surface,
            self.theme.font_small,
            fit_panel_line(self.theme.font_small, format_gear_line("A", armor_name, armor_bonus), bar_width),
            (panel_x + pad, y - scroll_off),
            COLOR_WHITE,
            shadow_color=(25, 25, 35),
        )
        y += 14
        # WK131: accessory slot (name + non-zero stat mods).
        acc_line = f"Acc: {accessory_name}" if accessory_name else "Acc: None"
        if accessory_name and accessory_mods:
            acc_line = f"Acc: {accessory_name} ({accessory_mods})"
        TextLabel.render(
            surface,
            self.theme.font_small,
            fit_panel_line(self.theme.font_small, acc_line, bar_width),
            (panel_x + pad, y - scroll_off),
            COLOR_WHITE,
            shadow_color=(25, 25, 35),
        )
        y += 14
        # WK131: backpack ("Bag: n/cap" + wrapped item names underneath).
        TextLabel.render(
            surface,
            self.theme.font_small,
            f"Bag: {len(bag_names)}/{bag_capacity}",
            (panel_x + pad, y - scroll_off),
            (200, 200, 210),
            shadow_color=(25, 25, 35),
        )
        y += 14
        for bag_line in wrap_bag_names(bag_names):
            TextLabel.render(
                surface,
                self.font_tiny,
                " " + fit_panel_line(self.font_tiny, bag_line, max(0, bar_width - 6)),
                (panel_x + pad, y - scroll_off),
                (185, 190, 200),
                shadow_color=(20, 20, 30),
            )
            y += line_skip_tiny + 1
        if bag_names:
            y += 3  # WK131: breathing room between bag names and the divider

        self._draw_section_divider(surface, panel_x + pad, y - scroll_off, bar_width)
        y += 6
        if locations_line and (life is None or debug_ui):
            TextLabel.render(
                surface,
                self.font_tiny,
                fit_panel_line(self.font_tiny, locations_line, bar_width),
                (panel_x + pad, y - scroll_off),
                (210, 220, 245),
                shadow_color=(18, 18, 26),
            )
            y += line_skip_tiny + 4

        if prof is not None:
            if debug_ui:
                car = fit_panel_line(self.font_tiny,
                    f"Career rnd{tiles_r} plc{plc_discovered_stat} atk{atk_k} btc{btc} +g{gearn} buy{buys}", bar_width
                )

                TextLabel.render(
                    surface,
                    self.font_tiny,
                    car,
                    (panel_x + pad, y - scroll_off),
                    muted,
                    shadow_color=(18, 18, 26),
                )
                y += line_skip_tiny + 2

            tail = memories[-3:] if len(memories) > 3 else memories
            if not tail:
                TextLabel.render(
                    surface,
                    self.font_tiny,
                    truncate_panel_line("Memory: none yet"),
                    (panel_x + pad, y - scroll_off),
                    muted,
                    shadow_color=(18, 18, 26),
                )
                y += line_skip_tiny + 2
            else:
                TextLabel.render(surface, self.theme.font_small, "Recent memories",
                                 (panel_x + pad, y - scroll_off), (255, 222, 162), shadow_color=(40, 41, 41))
                y += line_skip_sm + 4
                for entry in reversed(tail):
                    summary = getattr(entry, "summary", "")
                    if not summary:
                        continue
                    pygame.draw.circle(surface, (158, 232, 213), (panel_x + pad + 2, y - scroll_off + 5), 2)
                    for row in _sheet_rows(self.theme.font_small, summary, bar_width - 10):
                        TextLabel.render(surface, self.theme.font_small, row,
                                         (panel_x + pad + 10, y - scroll_off), (237, 238, 242),
                                         shadow_color=(40, 41, 41))
                        y += line_skip_sm + 3
                    y += 3

            TextLabel.render(
                surface,
                self.font_tiny,
                truncate_panel_line(f"Known places: {known_places_live}"),
                (panel_x + pad, y - scroll_off),
                (175, 200, 180),
                shadow_color=(18, 18, 26),
            )
            y += line_skip_tiny + 4
        else:
            try:
                if bool(getattr(hero, "is_inside_building", False)):
                    inside_building = getattr(hero, "inside_building", None)
                    building_name = None
                    if inside_building is not None:
                        building_name = getattr(inside_building, "building_type", None) or inside_building.__class__.__name__
                    inside_line = f"Inside: {str(building_name).replace('_', ' ').title()}" if building_name else "Inside: yes"
                    TextLabel.render(surface, self.font_tiny, truncate_panel_line(inside_line), (panel_x + pad, y - scroll_off), (220, 220, 255))
                    y += 14
            except Exception:
                pass

        # WK61-FEAT-005: Chat button at bottom of hero info
        self._current_hero = hero
        y += 6
        chat_btn_w = panel_width - (pad * 2)
        chat_btn_h = 26
        chat_btn_screen_y = y - scroll_off
        chat_btn_rect_raw = pygame.Rect(panel_x + pad, chat_btn_screen_y, chat_btn_w, chat_btn_h)
        # Store the on-screen rect for hit testing; also track whether the button
        # is actually inside the visible viewport (scroll may push it off-screen).
        self._chat_button_rect = pygame.Rect(chat_btn_rect_raw)
        btn_bottom = chat_btn_screen_y + chat_btn_h
        btn_visible = (chat_btn_screen_y < viewport.bottom and btn_bottom > viewport.top)
        self._chat_button_visible = btn_visible
        # Button background
        mouse_pos = pygame.mouse.get_pos()
        hovered = btn_visible and chat_btn_rect_raw.collidepoint(mouse_pos)
        btn_bg = (80, 150, 240) if hovered else (60, 120, 200)
        pygame.draw.rect(surface, btn_bg, chat_btn_rect_raw)
        pygame.draw.rect(surface, self._frame_inner, chat_btn_rect_raw, 1)
        # Button text
        chat_txt = self.theme.font_small.render("Chat", True, (255, 255, 255))
        txt_x = chat_btn_rect_raw.x + (chat_btn_rect_raw.width - chat_txt.get_width()) // 2
        txt_y = chat_btn_rect_raw.y + (chat_btn_rect_raw.height - chat_txt.get_height()) // 2
        surface.blit(chat_txt, (txt_x, txt_y))
        y += chat_btn_h + 4

        # WK135: Inventory button directly below Chat (same rect/hover/hit pattern).
        inv_btn_h = 26
        inv_btn_screen_y = y - scroll_off
        inv_btn_rect_raw = pygame.Rect(panel_x + pad, inv_btn_screen_y, chat_btn_w, inv_btn_h)
        self._inventory_button_rect = pygame.Rect(inv_btn_rect_raw)
        inv_bottom = inv_btn_screen_y + inv_btn_h
        inv_visible = (inv_btn_screen_y < viewport.bottom and inv_bottom > viewport.top)
        self._inventory_button_visible = inv_visible
        inv_hovered = inv_visible and inv_btn_rect_raw.collidepoint(mouse_pos)
        inv_bg = (170, 130, 60) if inv_hovered else (140, 105, 45)
        pygame.draw.rect(surface, inv_bg, inv_btn_rect_raw)
        pygame.draw.rect(surface, self._frame_inner, inv_btn_rect_raw, 1)
        inv_txt = self.theme.font_small.render("Inventory (I)", True, (255, 255, 255))
        surface.blit(
            inv_txt,
            (
                inv_btn_rect_raw.x + (inv_btn_rect_raw.width - inv_txt.get_width()) // 2,
                inv_btn_rect_raw.y + (inv_btn_rect_raw.height - inv_txt.get_height()) // 2,
            ),
        )
        y += inv_btn_h + 8

        def _finish_body_scroll() -> None:
            content_h = int(y) - body_start
            vh = max(0, viewport_h)
            self._menu_max_scroll = max(0, content_h - vh) if vh > 0 else 0
            self.menu_scroll_px = max(0, min(self.menu_scroll_px, self._menu_max_scroll))
            if self._menu_max_scroll and vh > 20:
                thumb = max(18, vh * vh // content_h)
                top = viewport_top + (vh - thumb) * self.menu_scroll_px // self._menu_max_scroll
                pygame.draw.rect(surface, (139, 147, 166), (viewport.right - 6, top, 3, thumb))
            # WK115 BUG 1: natural full height the card needs to show everything =
            # from the panel top (panel_y) down to the bottom of the last drawn
            # element (y), plus a small bottom pad. NOT clamped to the viewport.
            self.last_content_height = max(HERO_LEFT_MIN_H, int(y) - panel_y + 8)
            surface.set_clip(prev_clip)

        if not debug_ui:
            _finish_body_scroll()
            return

        now_ms = int(sim_now_ms())
        try:
            snapshot = hero.get_stuck_snapshot(now_ms=now_ms) if hasattr(hero, "get_stuck_snapshot") else None
            if isinstance(snapshot, dict) and bool(snapshot.get("stuck_active", False)):
                reason = str(snapshot.get("stuck_reason", "") or "stuck").strip()
                attempts = int(snapshot.get("unstuck_attempts", 0) or 0)
                stuck_since = snapshot.get("stuck_since_ms", None)
                if stuck_since is not None:
                    try:
                        stuck_s = max(0.0, (float(now_ms) - float(stuck_since)) / 1000.0)
                        stuck_line = f"STUCK: {reason} ({stuck_s:.1f}s, attempts {attempts})"
                    except Exception:
                        stuck_line = f"STUCK: {reason} (attempts {attempts})"
                else:
                    stuck_line = f"STUCK: {reason} (attempts {attempts})"
                TextLabel.render(surface, self.font_tiny, truncate_panel_line(stuck_line), (panel_x + pad, y - scroll_off), (255, 180, 100))
                y += 14
        except Exception:
            pass

        try:
            can_attack = getattr(hero, "can_attack", None)
            if isinstance(can_attack, bool) and not can_attack:
                reason = str(getattr(hero, "attack_blocked_reason", "") or "").strip()
                line = f"ATK BLOCKED: {reason}" if reason else "ATK BLOCKED"
                TextLabel.render(surface, self.font_tiny, truncate_panel_line(line), (panel_x + pad, y - scroll_off), (255, 160, 160))
        except Exception:
            pass

        _finish_body_scroll()

    def render_focus_top(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        hero: Any,
        *,
        hero_profile: Any | None = None,
    ) -> None:
        """HERO_FOCUS top-half: richer profile/memory without touching chat rectangle."""
        if rect.width <= 0 or rect.height <= 0:
            return

        inset = pygame.Rect(rect.x + 4, rect.y + 6, rect.width - 8, rect.height - 10)
        if inset.height > 0:
            pygame.draw.rect(surface, (32, 32, 44), inset)
            pygame.draw.rect(surface, self._frame_inner, inset, 1)

        px, py = int(inset.x) + int(self.theme.margin), int(inset.y) + 4
        y = py
        line_h = max(13, self.font_tiny.get_height() + 1)
        muted = (150, 150, 160)
        teal = (180, 210, 235)

        name = str(getattr(hero, "name", "Hero"))
        if hero_profile is not None:
            try:
                idn = getattr(hero_profile, "identity", None)
                if idn is not None:
                    name = str(getattr(idn, "name", name))
            except Exception:
                pass

        TextLabel.render(
            surface,
            self.theme.font_small,
            truncate_panel_line(f"Hero focus: {name}", max_chars=54),
            (px, y),
            COLOR_WHITE,
            shadow_color=(15, 15, 22),
        )
        y += line_h + 4

        if hero_profile is None:
            TextLabel.render(surface, self.font_tiny, "Profile unavailable (legacy)", (px, y), muted)
            return

        nar = getattr(hero_profile, "narrative", None)
        width = inset.right - px - int(self.theme.margin)
        if nar is not None:
            emo = str(getattr(nar, "emotional_state", "") or "").strip()
            goal = str(getattr(nar, "personal_goal", "") or "").strip()
            outlook = " · ".join(item for item in (emo.capitalize(), goal) if item)
            for text in (getattr(hero, "story_plan", ""), outlook):
                for line in _sheet_rows(self.font_tiny, text, width):
                    if y + line_h >= inset.bottom - 6:
                        return
                    TextLabel.render(surface, self.font_tiny, line, (px, y), teal, shadow_color=(15, 15, 22))
                    y += line_h + 2
            if y + 2 * line_h >= inset.bottom - 6:
                return

        try:
            kpl = tuple(getattr(hero_profile, "known_places", ()) or ())[-6:]
        except Exception:
            kpl = ()

        TextLabel.render(surface, self.font_tiny, "Places", (px, y), muted, shadow_color=(15, 15, 22))
        y += line_h
        if not kpl:
            TextLabel.render(surface, self.font_tiny, " none listed", (px, y), muted, shadow_color=(15, 15, 22))
            y += line_h
        else:
            for p in kpl:
                if y + line_h >= inset.bottom - 6:
                    break
                dn = fit_panel_line(self.font_tiny, f" • {getattr(p, 'display_name', '') or ''}", width)
                TextLabel.render(surface, self.font_tiny, dn, (px, y), (200, 210, 200), shadow_color=(15, 15, 22))
                y += line_h - 1

        y += 2
        if y + line_h >= inset.bottom - 4:
            return

        try:
            mem = tuple(getattr(hero_profile, "recent_memory", ()) or ())[-10:]
        except Exception:
            mem = ()

        TextLabel.render(surface, self.font_tiny, "Memory", (px, y), muted, shadow_color=(15, 15, 22))
        y += line_h
        if not mem:
            TextLabel.render(surface, self.font_tiny, " empty", (px, y), muted, shadow_color=(15, 15, 22))
            return

        for m in mem:
            if y + line_h >= inset.bottom - 6:
                break
            ms = str(getattr(m, "summary", "") or "")
            if not ms:
                continue
            TextLabel.render(surface, self.font_tiny, fit_panel_line(self.font_tiny, f" ·{ms}", width),
                             (px, y), (210, 210, 218), shadow_color=(15, 15, 22))
            y += line_h - 1

    def render(
        self,
        surface: pygame.Surface,
        hero,
        rect: pygame.Rect,
        *,
        right_close_rect: pygame.Rect | None = None,
        debug_ui: bool = False,
        hero_profile: Any | None = None,
        chat_open: bool = False,
    ) -> None:
        self._petition_rect = None
        if isinstance(hero, TaxCollector):
            self._render_tax_collector(surface, rect, hero, right_close_rect=right_close_rect)
            return
        if isinstance(hero, Guard):
            self._render_guard(surface, rect, hero, right_close_rect=right_close_rect)
            return

        self._render_standard_hero(
            surface,
            hero,
            rect,
            hero_profile=hero_profile,
            right_close_rect=right_close_rect,
            debug_ui=debug_ui,
            chat_open=chat_open,
        )
