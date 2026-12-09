"""Floating quest tracker for the main HUD.

The tracker is UI-only: it reads existing quest/quest-chain snapshots and never
writes simulation state. It provides the top-right expanded/compact/hidden
status text and exposes marker positions for the radar minimap.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pygame

from config import TILE_SIZE
from game.ui.quest_view_panel import QuestViewPanel, quest_target_label
from game.ui.widgets import TextLabel


_CHAIN_STATUS_LABELS = {
    "offered": "Offered",
    "active": "Active",
    "completed": "Completed",
    "failed": "Failed",
}

_QUEST_TYPE_LABELS = {
    "raid_lair": "Raid Lair",
    "slay_enemy_type": "Slay Enemies",
    "find_poi": "Find POI",
    "explore_far": "Explore Far",
}


@dataclass(slots=True, frozen=True)
class QuestTrackerItem:
    key: str
    name: str
    status: str
    step_index: int
    step_count: int
    step_title: str
    target_name: str
    target_position: tuple[float, float] | None
    kind: str = "chain"
    # WK166: assigned hero + reward lines; stall reason (wk165 field, read by
    # name with graceful absence — empty until the sim provides it).
    hero_name: str = ""
    reward_gold: int = 0
    stall_reason: str = ""


# WK166: a finished quest/chain card stays pinned on the tracker ~20 s.
_FINISHED_PIN_MS = 20000
_OUTCOME_COLORS = {
    "completed": (120, 215, 120),
    "failed": (235, 120, 120),
}


def _truncate(font: pygame.font.Font, text: str, max_px: int) -> str:
    s = str(text or "")
    if max_px <= 0 or font.size(s)[0] <= max_px:
        return s
    while s and font.size(s + "...")[0] > max_px:
        s = s[:-1]
    return s + "..."


def _status_label(status: str) -> str:
    key = str(status or "").strip().lower()
    return _CHAIN_STATUS_LABELS.get(key, key.replace("_", " ").title() or "Unknown")


def _target_position_from_object(target: Any) -> tuple[float, float] | None:
    if target is None:
        return None
    if isinstance(target, (tuple, list)) and len(target) >= 2:
        try:
            return (
                (float(target[0]) + 0.5) * float(TILE_SIZE),
                (float(target[1]) + 0.5) * float(TILE_SIZE),
            )
        except Exception:
            return None
    for x_name, y_name in (("center_x", "center_y"), ("x", "y")):
        x = getattr(target, x_name, None)
        y = getattr(target, y_name, None)
        if x is not None and y is not None:
            try:
                return float(x), float(y)
            except Exception:
                pass
    gx = getattr(target, "grid_x", None)
    gy = getattr(target, "grid_y", None)
    if gx is None or gy is None:
        return None
    size = getattr(target, "size", (1, 1)) or (1, 1)
    try:
        sx = float(size[0])
        sy = float(size[1])
    except Exception:
        sx = sy = 1.0
    try:
        return (float(gx) + sx * 0.5) * float(TILE_SIZE), (float(gy) + sy * 0.5) * float(TILE_SIZE)
    except Exception:
        return None


def _target_position_from_phase(phase: Any | None, chain: Any) -> tuple[float, float] | None:
    for source in (phase, chain):
        if source is None:
            continue
        pos = getattr(source, "target_position", None)
        if isinstance(pos, (tuple, list)) and len(pos) >= 2:
            try:
                return float(pos[0]), float(pos[1])
            except Exception:
                pass
    return None


def active_quest_tracker_items(game_state: dict[str, Any]) -> tuple[QuestTrackerItem, ...]:
    items: list[QuestTrackerItem] = []

    for chain in QuestViewPanel._active_chain_snapshots_from(game_state):
        phases = tuple(getattr(chain, "phases", ()) or ())
        current_phase, current_index = QuestViewPanel._chain_current_phase(chain)
        step_count = max(1, len(phases))
        step_index = max(1, min(step_count, int(current_index) + 1))
        step_title = str(
            getattr(current_phase, "title", "")
            or getattr(chain, "current_phase_title", "")
            or "Next step"
        ).strip()
        target_name = str(
            getattr(current_phase, "target_name", "")
            or getattr(chain, "target_name", "")
            or ""
        ).strip()
        chain_id = str(getattr(chain, "chain_id", "") or "")
        chain_type = str(getattr(chain, "chain_type", "") or "quest_chain")
        stall_reason = str(getattr(chain, "stall_reason", "") or "")
        status_key = str(getattr(chain, "status", "") or "")
        if not stall_reason and status_key == "stalled":
            stall_reason = "stalled"
        items.append(
            QuestTrackerItem(
                key=f"chain:{chain_type}:{chain_id}",
                name=str(getattr(chain, "name", "") or chain_type.replace("_", " ").title()),
                status=_status_label(status_key),
                step_index=step_index,
                step_count=step_count,
                step_title=step_title,
                target_name=target_name,
                target_position=_target_position_from_phase(current_phase, chain),
                kind="chain",
                hero_name=QuestViewPanel._hero_name_from_id(
                    game_state, getattr(chain, "assigned_hero_id", None)
                ),
                reward_gold=int(QuestViewPanel._chain_reward_gold(game_state, chain) or 0),
                stall_reason=stall_reason,
            )
        )

    for quest in QuestViewPanel._active_quests_from(game_state):
        qtype = str(getattr(quest, "quest_type", "") or "")
        type_label = _QUEST_TYPE_LABELS.get(qtype, qtype.replace("_", " ").title() or "Quest")
        target_name = quest_target_label(quest)
        if getattr(quest, "is_open", False):
            status = "Open"
        else:
            who = str(getattr(quest, "accepted_by_name", "") or "Hero")
            status = f"Accepted: {who}"
            if qtype == "slay_enemy_type":
                status += f" {int(getattr(quest, 'progress', 0))}/{int(getattr(quest, 'count', 1))}"
        items.append(
            QuestTrackerItem(
                key=f"quest:{getattr(quest, 'quest_id', id(quest))}",
                name=type_label,
                status=status,
                step_index=1,
                step_count=1,
                step_title=target_name,
                target_name=target_name,
                target_position=_target_position_from_object(getattr(quest, "target", None)),
                kind="quest",
                hero_name="" if getattr(quest, "is_open", False)
                else str(getattr(quest, "accepted_by_name", "") or ""),
                reward_gold=int(getattr(quest, "reward", 0) or 0),
                stall_reason=str(getattr(quest, "stall_reason", "") or ""),
            )
        )

    return tuple(items)


def quest_marker_signature(game_state: dict[str, Any]) -> tuple[tuple[str, int, int], ...]:
    signature: list[tuple[str, int, int]] = []
    for item in active_quest_tracker_items(game_state):
        pos = item.target_position
        if pos is None:
            continue
        signature.append((item.key, int(round(float(pos[0]))), int(round(float(pos[1])))))
    return tuple(signature)


class QuestTrackerOverlay:
    """Top-right text-only quest tracker with expanded/compact/hidden modes."""

    def __init__(self, theme) -> None:
        self.theme = theme
        self.mode = "expanded"
        self.hit_rect: pygame.Rect | None = None
        self.toggle_rect: pygame.Rect | None = None
        self.close_rect: pygame.Rect | None = None
        self.reopen_rect: pygame.Rect | None = None
        self._last_primary_key: str = ""
        # WK166: finished quest cards pinned ~20 s with outcome color (pushed by
        # hud_notifications on quest/chain completed/failed events).
        self._finished: list[dict] = []

    def push_finished(self, name: str, outcome: str, reward_gold: int = 0,
                      hero_name: str = "", reason: str = "") -> None:
        outcome_key = "completed" if str(outcome).lower() == "completed" else "failed"
        entry = {
            "name": str(name or "Quest"),
            "outcome": outcome_key,
            "reward_gold": int(reward_gold or 0),
            "hero_name": str(hero_name or ""),
            "reason": str(reason or ""),
            "until_ms": pygame.time.get_ticks() + _FINISHED_PIN_MS,
        }
        self._finished = [f for f in self._finished if f["name"] != entry["name"]]
        self._finished.append(entry)
        del self._finished[:-3]  # at most 3 pinned finished cards

    def _live_finished(self) -> list[dict]:
        now = pygame.time.get_ticks()
        self._finished = [f for f in self._finished if f["until_ms"] > now]
        return self._finished

    def active_hit_rect(self) -> pygame.Rect | None:
        if self.mode == "hidden":
            return self.reopen_rect
        return self.hit_rect

    def handle_click(self, pos: tuple[int, int]) -> bool:
        point = (int(pos[0]), int(pos[1]))
        if self.mode == "hidden":
            if self.reopen_rect is not None and self.reopen_rect.collidepoint(point):
                self.mode = "expanded"
                return True
            return False
        if self.close_rect is not None and self.close_rect.collidepoint(point):
            self.mode = "hidden"
            return True
        if self.toggle_rect is not None and self.toggle_rect.collidepoint(point):
            self.mode = "compact" if self.mode == "expanded" else "expanded"
            return True
        if self.mode == "compact" and self.hit_rect is not None and self.hit_rect.collidepoint(point):
            self.mode = "expanded"
            return True
        return self.hit_rect is not None and self.hit_rect.collidepoint(point)

    def _boss_offset_y(self, game_state: dict[str, Any]) -> int:
        top_bar = game_state.get("hud_top_bar")
        if top_bar is None:
            return 0
        lines_fn = getattr(top_bar, "_boss_status_lines", None)
        if not callable(lines_fn):
            return 0
        try:
            lines = tuple(lines_fn(game_state) or ())
        except Exception:
            return 0
        if not lines:
            return 0
        heights = []
        for _text, font, _color in lines:
            try:
                heights.append(int(font.get_height()))
            except Exception:
                heights.append(int(self.theme.font_small.get_height()))
        return 8 + 8 * 2 + sum(heights) + max(0, len(heights) - 1) * 2

    def _draw_line(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        right_x: int,
        y: int,
        color: tuple[int, int, int],
        max_w: int,
    ) -> pygame.Rect:
        shown = _truncate(font, text, max_w)
        surf = TextLabel.get_surface(font, shown, color)
        shadow = TextLabel.get_surface(font, shown, (10, 12, 18))
        x = int(right_x - surf.get_width())
        surface.blit(shadow, (x + 1, y + 1))
        surface.blit(surf, (x, y))
        return pygame.Rect(x, y, surf.get_width(), surf.get_height())

    def render(self, surface: pygame.Surface, game_state: dict[str, Any], top_rect: pygame.Rect) -> None:
        self.hit_rect = None
        self.toggle_rect = None
        self.close_rect = None
        self.reopen_rect = None

        items = active_quest_tracker_items(game_state)
        finished = self._live_finished()
        if not items and not finished:
            self._last_primary_key = ""
            return

        primary = items[0] if items else None
        if primary is not None and primary.key != self._last_primary_key:
            self._last_primary_key = primary.key
            if self.mode == "hidden":
                self.mode = "expanded"

        margin = int(getattr(self.theme, "margin", 10))
        right_x = int(surface.get_width() - margin)
        y = int(top_rect.bottom + 10 + self._boss_offset_y(game_state))
        max_w = min(430, max(180, surface.get_width() - margin * 2))

        if self.mode == "hidden" and primary is not None:
            font = self.theme.font_small
            rect = self._draw_line(surface, font, "Quests", right_x, y, (170, 175, 190), max_w)
            self.reopen_rect = rect.inflate(14, 10)
            # WK166: pinned finished cards stay visible even while hidden.
            yy = rect.bottom + 4
            for card in finished:
                yy = self._draw_finished_card(surface, card, right_x, yy, max_w) + 2
            return

        lines: list[tuple[pygame.font.Font, str, tuple[int, int, int]]] = []
        if primary is not None and self.mode == "compact":
            lines.append((self.theme.font_body, f"Quest: {primary.name}", (235, 220, 150)))
        elif primary is not None:
            lines.append((self.theme.font_body, f"Quest: {primary.name}", (235, 220, 150)))
            lines.append(
                (
                    self.theme.font_small,
                    f"Step {primary.step_index}/{primary.step_count}: {primary.step_title}",
                    (225, 230, 235),
                )
            )
            # WK166: assigned hero + reward are visible outside the modal.
            lines.append(
                (
                    self.theme.font_small,
                    f"Hero: {primary.hero_name}" if primary.hero_name else "Hero: Unassigned",
                    (170, 205, 235) if primary.hero_name else (170, 175, 190),
                )
            )
            if primary.reward_gold > 0:
                lines.append((self.theme.font_small, f"Reward: ${primary.reward_gold}", (225, 200, 120)))
            if primary.target_name:
                lines.append((self.theme.font_small, f"Target: {primary.target_name}", (195, 210, 210)))
            lines.append((self.theme.font_small, f"Status: {primary.status}", (190, 195, 210)))
            if primary.stall_reason:
                stall = primary.stall_reason.replace("_", " ")
                lines.append((self.theme.font_small, f"STALLED: {stall}", (255, 176, 86)))
            if len(items) > 1:
                lines.append((self.theme.font_small, f"+{len(items) - 1} more active", (170, 175, 190)))

        text_right_x = right_x - 44
        drawn: list[pygame.Rect] = []
        yy = y
        for font, text, color in lines:
            drawn.append(self._draw_line(surface, font, text, text_right_x, yy, color, max_w - 44))
            yy += int(font.get_height()) + 2

        # WK166: finished cards pinned ~20 s with outcome color.
        for card in finished:
            rect = self._draw_finished_card(surface, card, text_right_x, yy + 2, max_w - 44)
            drawn.append(rect)
            yy = rect.bottom + 2

        if primary is not None:
            control_font = self.theme.font_small
            toggle_text = "-" if self.mode == "expanded" else "+"
            close_text = "X"
            close_surf = TextLabel.get_surface(control_font, close_text, (220, 180, 180))
            toggle_surf = TextLabel.get_surface(control_font, toggle_text, (210, 210, 225))
            cy = y
            close_x = right_x - close_surf.get_width()
            toggle_x = close_x - 16 - toggle_surf.get_width()
            for text, color, x in (
                (toggle_text, (210, 210, 225), toggle_x),
                (close_text, (220, 180, 180), close_x),
            ):
                shadow = TextLabel.get_surface(control_font, text, (10, 12, 18))
                surf = TextLabel.get_surface(control_font, text, color)
                surface.blit(shadow, (x + 1, cy + 1))
                surface.blit(surf, (x, cy))

            self.toggle_rect = pygame.Rect(toggle_x - 5, cy - 5, toggle_surf.get_width() + 10, toggle_surf.get_height() + 10)
            self.close_rect = pygame.Rect(close_x - 5, cy - 5, close_surf.get_width() + 10, close_surf.get_height() + 10)

        if drawn:
            union = drawn[0].copy()
            for rect in drawn[1:]:
                union.union_ip(rect)
            if self.toggle_rect is not None:
                union.union_ip(self.toggle_rect)
            if self.close_rect is not None:
                union.union_ip(self.close_rect)
            self.hit_rect = union.inflate(12, 8)

    def _draw_finished_card(
        self,
        surface: pygame.Surface,
        card: dict,
        right_x: int,
        y: int,
        max_w: int,
    ) -> pygame.Rect:
        color = _OUTCOME_COLORS.get(card["outcome"], (200, 200, 210))
        verb = "completed" if card["outcome"] == "completed" else "failed"
        bits = [f"{card['name']} {verb}"]
        if card["hero_name"]:
            bits.append(card["hero_name"])
        if card["outcome"] == "completed" and card["reward_gold"] > 0:
            bits.append(f"+${card['reward_gold']}")
        elif card["reason"]:
            bits.append(card["reason"])
        rect = self._draw_line(
            surface, self.theme.font_small, " - ".join(bits), right_x, y, color, max_w
        )
        return rect
