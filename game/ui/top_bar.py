"""Top-bar rendering for HUD statistics and quit action."""

from __future__ import annotations

from typing import Any

import pygame

from config import COLOR_GOLD, COLOR_RED, COLOR_WHITE
from game.content.elite_affixes import get_elite_affix_def
from game.ui import sovereign_seams
from game.ui.widgets import Button, TextLabel, Tooltip


class TopBar:
    """Render top-bar metrics and quit button."""

    def __init__(
        self,
        theme,
        *,
        frame_outer: tuple[int, int, int],
        sep_color: tuple[int, int, int],
        button_tex_normal: str,
        button_tex_hover: str,
        button_tex_pressed: str,
        button_slice_border: int,
    ) -> None:
        self.theme = theme
        self._frame_outer = frame_outer
        self._sep_color = sep_color
        self._button_tex_normal = button_tex_normal
        self._button_tex_hover = button_tex_hover
        self._button_tex_pressed = button_tex_pressed
        self._button_slice_border = int(button_slice_border)
        self._quit_button = Button(
            rect=pygame.Rect(0, 0, 1, 1),
            text="Quit",
            font=self.theme.font_small,
        )
        self.quit_rect: pygame.Rect | None = None
        # WK159: always None since the legacy boss text panel retired (the
        # banner lane and alert pack still read this attribute defensively).
        self.boss_panel_rect: pygame.Rect | None = None
        # WK159 item 6/4 — income legibility + Decrees chip (hit rects read by HUD).
        self.gold_text_rect: pygame.Rect | None = None   # coin-toast fallback anchor
        self.income_rect: pygame.Rect | None = None
        self.stash_rect: pygame.Rect | None = None
        self.decrees_rect: pygame.Rect | None = None
        self._decrees_button = Button(
            rect=pygame.Rect(0, 0, 1, 1),
            text="Decrees",
            font=self.theme.font_small,
        )
        self._money_tooltip = Tooltip((40, 40, 50), (80, 80, 100), alpha=240)
        self._money_tooltip_text = ""

    @staticmethod
    def _truncate(font: pygame.font.Font, text: str, max_px: int) -> str:
        s = str(text or "")
        if max_px <= 0 or font.size(s)[0] <= max_px:
            return s
        while s and font.size(s + "...")[0] > max_px:
            s = s[:-1]
        return s + "..."

    @staticmethod
    def _read_snapshots_from_system(system: Any, *getter_names: str) -> tuple[Any, ...]:
        if system is None:
            return ()
        for getter_name in getter_names:
            getter = getattr(system, getter_name, None)
            if not callable(getter):
                continue
            try:
                values = getter()
            except Exception:
                continue
            try:
                return tuple(values or ())
            except TypeError:
                return (values,)
        return ()

    def _active_boss_snapshots(self, game_state: dict) -> tuple[Any, ...]:
        sim = game_state.get("sim") or getattr(game_state.get("engine"), "sim", None)
        system = getattr(sim, "boss_encounter_system", None)
        return self._read_snapshots_from_system(
            system,
            "get_active_boss_snapshots",
            "get_active_boss_views",
            "get_active_boss_encounters",
        )

    def _active_elite_snapshots(self, game_state: dict) -> tuple[Any, ...]:
        sim = game_state.get("sim") or getattr(game_state.get("engine"), "sim", None)
        system = getattr(sim, "boss_encounter_system", None)
        return self._read_snapshots_from_system(
            system,
            "get_active_elite_snapshots",
            "get_active_elite_views",
            "get_active_elites",
        )

    @staticmethod
    def _primary_boss_snapshot(bosses: tuple[Any, ...]) -> Any | None:
        if not bosses:
            return None

        def _priority(snapshot: Any) -> tuple[int, float]:
            status = str(getattr(snapshot, "status", "") or "")
            active_rank = 0 if status == "active" else 1
            try:
                hp_pct = float(getattr(snapshot, "hp_pct", 0.0) or 0.0)
            except Exception:
                hp_pct = 1.0
            return active_rank, hp_pct

        return min(bosses, key=_priority)

    @staticmethod
    def _elite_marker_hint(affix_ids: tuple[str, ...]) -> str:
        markers: list[str] = []
        for affix_id in affix_ids:
            try:
                affix = get_elite_affix_def(str(affix_id))
            except Exception:
                continue
            marker = str(
                getattr(affix, "spawn_marker", "") or getattr(affix, "display_name", "") or affix_id
            ).strip()
            if marker and marker not in markers:
                markers.append(marker)
            if len(markers) >= 2:
                break
        return "/".join(markers)

    def _boss_status_lines(self, game_state: dict) -> tuple[tuple[str, pygame.font.Font, tuple[int, int, int]], ...]:
        bosses = self._active_boss_snapshots(game_state)
        elites = self._active_elite_snapshots(game_state)
        if not bosses and not elites:
            return ()

        lines: list[tuple[str, pygame.font.Font, tuple[int, int, int]]] = []
        boss = self._primary_boss_snapshot(bosses)
        if boss is not None:
            boss_name = str(getattr(boss, "name", "") or getattr(boss, "boss_type", "Boss")).strip()
            if len(bosses) > 1:
                boss_name = f"{boss_name} +{len(bosses) - 1}"
            boss_color = (230, 210, 130) if str(getattr(boss, "status", "") or "") == "active" else (190, 190, 200)
            lines.append((boss_name, self.theme.font_body, boss_color))

            phase_title = str(getattr(boss, "current_phase_title", "") or "").strip()
            if not phase_title:
                phase_title = str(getattr(boss, "current_phase", "") or "phase").replace("_", " ").title()
            hp_pct = max(0, min(100, int(round(float(getattr(boss, "hp_pct", 0.0) or 0.0) * 100.0))))
            telegraph = str(getattr(boss, "latest_telegraph", "") or "").strip()
            status = str(getattr(boss, "status", "") or "active").replace("_", " ").title()
            if telegraph:
                detail = f"Phase: {phase_title} | HP: {hp_pct}% | Tell: {telegraph.replace('_', ' ').title()}"
            else:
                detail = f"Phase: {phase_title} | HP: {hp_pct}% | Status: {status}"
            lines.append((detail, self.theme.font_small, (210, 210, 220)))

            if elites:
                elite = elites[0]
                affix_ids = tuple(str(affix_id) for affix_id in getattr(elite, "affixes", ()) or ())
                hint = self._elite_marker_hint(affix_ids)
                elite_count = len(elites)
                if hint:
                    elite_line = f"Elites: {elite_count} | {hint}"
                else:
                    elite_line = f"Elites: {elite_count}"
                lines.append((elite_line, self.theme.font_small, (180, 185, 195)))
        else:
            elite_count = len(elites)
            elite_line = f"Elites: {elite_count}"
            if elites:
                elite = elites[0]
                affix_ids = tuple(str(affix_id) for affix_id in getattr(elite, "affixes", ()) or ())
                hint = self._elite_marker_hint(affix_ids)
                if hint:
                    elite_line = f"Elites: {elite_count} | {hint}"
            lines.append(("Elite Forces", self.theme.font_body, (230, 210, 130)))
            lines.append((elite_line, self.theme.font_small, (180, 185, 195)))

        return tuple(lines)

    def _render_boss_status_panel(self, surface: pygame.Surface, top_rect: pygame.Rect, game_state: dict) -> None:
        # RETIRED (WK159, superseded by game/ui/alert_pack.py's boss HP bar).
        # No call site remains — kept for exactly one release in case a lane
        # still binds it by name; delete in the next sprint.
        self.boss_panel_rect = None
        lines = self._boss_status_lines(game_state)
        if not lines:
            return

        panel_w = min(360, max(0, surface.get_width() - int(self.theme.margin) * 2))
        if panel_w <= 0:
            return

        title_font = self.theme.font_body
        body_font = self.theme.font_small
        pad_x = 10
        pad_y = 8
        gap = 2
        line_heights = [font.get_height() for _, font, _ in lines]
        panel_h = pad_y * 2 + sum(line_heights) + max(0, len(lines) - 1) * gap
        panel_h = max(panel_h, title_font.get_height() + body_font.get_height() + pad_y * 2)
        panel_x = int(surface.get_width() - panel_w - int(self.theme.margin))
        panel_y = int(top_rect.bottom + 4)
        if panel_x < int(self.theme.margin):
            panel_x = int(self.theme.margin)

        panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)
        self.boss_panel_rect = panel_rect
        pygame.draw.rect(surface, self.theme.panel_bg, panel_rect)
        pygame.draw.rect(surface, self._frame_outer, panel_rect, 2)
        inner = panel_rect.inflate(-4, -4)
        if inner.width > 0 and inner.height > 0:
            pygame.draw.rect(surface, self.theme.panel_border, inner, 1)
            pygame.draw.line(
                surface,
                self._sep_color,
                (inner.left + 1, inner.top + 1),
                (inner.right - 2, inner.top + 1),
                1,
            )
            pygame.draw.line(
                surface,
                self._sep_color,
                (inner.left + 1, inner.top + 1),
                (inner.left + 1, inner.bottom - 2),
                1,
            )

        inner_x = panel_rect.x + pad_x
        inner_y = panel_rect.y + pad_y
        inner_w = max(0, panel_rect.width - pad_x * 2)
        for idx, (text, font, color) in enumerate(lines):
            shadow = (20, 20, 24) if idx == 0 else (24, 24, 30)
            TextLabel.render(
                surface,
                font,
                self._truncate(font, text, inner_w),
                (inner_x, inner_y),
                color,
                shadow_color=shadow,
            )
            inner_y += font.get_height() + (gap if idx < len(lines) - 1 else 0)

    def _render_quit_button(self, surface: pygame.Surface, top_rect: pygame.Rect) -> pygame.Rect:
        label_surf = TextLabel.get_surface(self.theme.font_small, "Quit", (240, 240, 240))
        pad_x = 10
        pad_y = 6
        w = int(label_surf.get_width() + pad_x * 2)
        h = int(label_surf.get_height() + pad_y * 2)
        x = int(top_rect.right - w - int(self.theme.margin))
        y = int(top_rect.y + (top_rect.height - h) // 2)
        self._quit_button.rect = pygame.Rect(x, y, w, h)
        self._quit_button.text = "Quit"
        self._quit_button.render(
            surface,
            pygame.mouse.get_pos(),
            texture_normal=self._button_tex_normal,
            texture_hover=self._button_tex_hover,
            texture_pressed=self._button_tex_pressed,
            slice_border=self._button_slice_border,
            bg_normal=(55, 40, 40),
            bg_hover=(70, 45, 45),
            bg_pressed=(75, 55, 55),
            border_outer=(0x14, 0x14, 0x19),
            border_inner=(0x50, 0x50, 0x64),
            border_highlight=(0x6B, 0x6B, 0x84),
            text_shadow_color=(20, 20, 25),
        )
        return pygame.Rect(self._quit_button.rect)

    def render(self, surface: pygame.Surface, top_rect: pygame.Rect, game_state: dict) -> pygame.Rect:
        # Header strip for subtle depth.
        pygame.draw.rect(surface, (30, 30, 40), (top_rect.x, top_rect.y, top_rect.width, 6))

        gold = int(game_state.get("gold", 0) or 0)
        heroes = game_state.get("heroes", [])
        enemies = game_state.get("enemies", [])
        alive_heroes = sum(1 for hero in heroes if getattr(hero, "is_alive", True))
        alive_enemies = sum(1 for enemy in enemies if getattr(enemy, "is_alive", True))
        wave = int(game_state.get("wave", 1) or 1)

        items = [
            (f"Gold: {gold}", COLOR_GOLD),
            (f"Heroes: {alive_heroes}", (230, 230, 230)),
            (f"Enemies: {alive_enemies}", COLOR_RED),
            (f"Wave: {wave}", (230, 230, 230)),
        ]
        x = int(self.theme.margin)
        icon_size = 6
        icon_pad = 6
        item_gap = int(self.theme.gutter) * 2
        text_h = TextLabel.get_surface(self.theme.font_title, "Ag", COLOR_WHITE).get_height()
        y = int((top_rect.height - text_h) // 2)

        self.gold_text_rect = None
        for idx, (label, icon_color) in enumerate(items):
            text_font = self.theme.font_title if idx == 0 else self.theme.font_body
            text_surf = TextLabel.get_surface(text_font, label, COLOR_GOLD if idx == 0 else COLOR_WHITE if idx != 2 else COLOR_RED)
            icon_y = int(y + (text_surf.get_height() - icon_size) // 2)
            pygame.draw.rect(surface, icon_color, (x, icon_y, icon_size, icon_size))
            text_x = int(x + icon_size + icon_pad)
            surface.blit(text_surf, (text_x, y + 1))
            if idx == 0:
                # WK159 item 6: coin-toast anchor when no castle screen-pos is usable.
                self.gold_text_rect = pygame.Rect(text_x, y + 1, text_surf.get_width(), text_surf.get_height())
            x = int(text_x + text_surf.get_width() + item_gap)
            if idx < len(items) - 1:
                sep_x = int(x - (item_gap // 2))
                pygame.draw.line(surface, self._sep_color, (sep_x, top_rect.y + 10), (sep_x, top_rect.bottom - 10), 1)

        x = self._render_money_readouts(surface, top_rect, game_state, x, y, item_gap)

        pygame.draw.line(surface, self._frame_outer, (top_rect.x, top_rect.bottom - 1), (top_rect.right, top_rect.bottom - 1), 1)
        self.quit_rect = self._render_quit_button(surface, top_rect)
        self._render_decrees_chip(surface, top_rect, game_state)
        # WK159: the legacy 16px boss TEXT panel is RETIRED — the W8 alert
        # pack's top-center boss HP bar (game/ui/alert_pack.py: phase pips +
        # tell flash) supersedes it. boss_panel_rect stays None so the banner
        # lane (hud_toasts) and the alert pack's legacy-dodge read it as gone.
        # _render_boss_status_panel is kept (uncalled) for one release below.
        self.boss_panel_rect = None
        self._render_money_tooltip(surface, game_state)
        return pygame.Rect(self.quit_rect)

    # ------------------------------------------------------------------
    # WK159 item 6 — income/min + pending-stash readouts (seam-defensive)
    # ------------------------------------------------------------------

    def _render_money_readouts(
        self, surface: pygame.Surface, top_rect: pygame.Rect, game_state: dict,
        x: int, y: int, item_gap: int,
    ) -> int:
        """Income/min + pending (undelivered) tax stash after the core counters.

        Reads WK159 read-models by name (sovereign_seams); while the engine seam
        is absent the readout renders dimmed with an em-dash + a "pending"
        hover tooltip — layout stays complete either way.
        """
        self.income_rect = None
        self.stash_rect = None
        self._money_tooltip_text = ""
        income = sovereign_seams.read_income_per_min(game_state)
        stash, stash_source = sovereign_seams.read_pending_stash(game_state)

        sep_x = int(x - (item_gap // 2))
        pygame.draw.line(surface, self._sep_color, (sep_x, top_rect.y + 10), (sep_x, top_rect.bottom - 10), 1)

        entries = [
            (
                "income",
                f"Income: +${income}/min" if income is not None else "Income: —/min",
                (170, 215, 140) if income is not None else (130, 130, 140),
                (110, 190, 90) if income is not None else (90, 90, 100),
                "Delivered tax per sim-minute"
                if income is not None
                else f"Income/min — {sovereign_seams.PENDING_REASON.lower()}",
            ),
            (
                "stash",
                f"Stash: ${stash}" if stash is not None else "Stash: —",
                (225, 195, 120) if stash is not None else (130, 130, 140),
                (200, 160, 60) if stash is not None else (90, 90, 100),
                "Undelivered tax (in buildings + collectors)"
                if stash is not None
                else f"Pending stash — {sovereign_seams.PENDING_REASON.lower()}",
            ),
        ]
        _ = stash_source  # local fallback is faithful sim truth; no visual split
        icon_size = 6
        icon_pad = 6
        for key, label, color, icon_color, tip in entries:
            text_surf = TextLabel.get_surface(self.theme.font_body, label, color)
            # Overflow guard: never run under the Decrees chip / Quit button.
            if x + icon_size + icon_pad + text_surf.get_width() > top_rect.right - 200:
                break
            icon_y = int(y + (text_surf.get_height() - icon_size) // 2)
            pygame.draw.rect(surface, icon_color, (x, icon_y, icon_size, icon_size))
            text_x = int(x + icon_size + icon_pad)
            surface.blit(text_surf, (text_x, y + 1))
            rect = pygame.Rect(x, y, icon_size + icon_pad + text_surf.get_width(), text_surf.get_height() + 2)
            if key == "income":
                self.income_rect = rect
            else:
                self.stash_rect = rect
            setattr(self, f"_{key}_tooltip_text", tip)
            x = int(text_x + text_surf.get_width() + item_gap)
        return x

    def _render_money_tooltip(self, surface: pygame.Surface, game_state: dict) -> None:
        cursor = (game_state or {}).get("ui_cursor_pos")
        if cursor is None or len(cursor) < 2:
            cursor = pygame.mouse.get_pos()
        pos = (int(cursor[0]), int(cursor[1]))
        tip = ""
        if self.income_rect is not None and self.income_rect.collidepoint(pos):
            tip = str(getattr(self, "_income_tooltip_text", "") or "")
        elif self.stash_rect is not None and self.stash_rect.collidepoint(pos):
            tip = str(getattr(self, "_stash_tooltip_text", "") or "")
        self._money_tooltip_text = tip
        self._money_tooltip.set_text(self.theme.font_small, tip, (230, 230, 230))
        if tip:
            self._money_tooltip.render(surface, pos[0] + 12, pos[1] + 16)

    # ------------------------------------------------------------------
    # WK159 item 4 — Decrees chip (opens game/ui/decree_panel.DecreePanel)
    # ------------------------------------------------------------------

    def _render_decrees_chip(self, surface: pygame.Surface, top_rect: pygame.Rect, game_state: dict) -> None:
        state = sovereign_seams.read_decree_state(game_state or {})
        active = bool(state.get("active"))
        # Plain ASCII: the default pygame font has no flag glyph (no tofu).
        label = f"Decrees {state['remaining_s']}s" if active else "Decrees"
        label_surf = TextLabel.get_surface(self.theme.font_small, label, (240, 240, 240))
        pad_x, pad_y = 10, 6
        w = int(label_surf.get_width() + pad_x * 2)
        h = int(label_surf.get_height() + pad_y * 2)
        quit_rect = self.quit_rect or pygame.Rect(top_rect.right - 60, top_rect.y, 50, h)
        x = int(quit_rect.left - w - int(self.theme.gutter))
        y_pos = int(top_rect.y + (top_rect.height - h) // 2)
        self._decrees_button.rect = pygame.Rect(x, y_pos, w, h)
        self._decrees_button.text = label
        self._decrees_button.render(
            surface,
            pygame.mouse.get_pos(),
            texture_normal=self._button_tex_pressed if active else self._button_tex_normal,
            texture_hover=self._button_tex_hover,
            texture_pressed=self._button_tex_pressed,
            slice_border=self._button_slice_border,
            bg_normal=(120, 62, 30) if active else (45, 48, 62),
            bg_hover=(150, 80, 40) if active else (62, 66, 84),
            bg_pressed=(140, 74, 36) if active else (70, 74, 92),
            border_outer=(0x14, 0x14, 0x19),
            border_inner=(0x50, 0x50, 0x64),
            border_highlight=(255, 170, 90) if active else (0x6B, 0x6B, 0x84),
            text_color=(255, 224, 160) if active else (240, 240, 240),
            text_shadow_color=(20, 20, 25),
        )
        self.decrees_rect = pygame.Rect(self._decrees_button.rect)
