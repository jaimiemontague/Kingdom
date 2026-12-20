"""Castle building panel renderer.

WK159 item 5 (Agent 08): adds the castle tier display, the "Upgrade Castle"
button and the Low/Normal/High tax-stance 3-chip control. Both controls read
the W7 engine seams defensively through game/ui/sovereign_seams and render
disabled-with-reason while the seams are absent. Click routing lives in
game/ui/building_panel.py (handle_click / update_hover).
"""

from __future__ import annotations

import pygame

from config import COLOR_GOLD, COLOR_GREEN, COLOR_WHITE
from game.ui import sovereign_seams
from game.ui.widgets import Button, HPBar

TIER_NAMES = {1: "Keep", 2: "Castle", 3: "Palace"}


class CastlePanelRenderer:
    """Renderer for castle-specific panel content."""

    def render(
        self,
        panel,
        surface: pygame.Surface,
        building,
        heroes: list,
        y: int,
        economy,
    ) -> int:
        hp_text = panel.font_normal.render(
            f"HP: {int(getattr(building, 'hp', 0))}/{int(getattr(building, 'max_hp', 0))}",
            True,
            COLOR_WHITE,
        )
        surface.blit(hp_text, (10, y))
        y += 25

        bar_rect = pygame.Rect(10, y, panel.panel_width - 20, 12)
        HPBar.render(
            surface,
            bar_rect,
            int(getattr(building, "hp", 0)),
            int(getattr(building, "max_hp", 1)),
            color_scheme={
                "bg": (60, 60, 60),
                "good": COLOR_GREEN,
                "border": COLOR_WHITE,
            },
        )
        y += 20

        alive_heroes = [hero for hero in heroes if hero.is_alive]
        total_text = panel.font_normal.render(f"Kingdom Heroes: {len(alive_heroes)}", True, COLOR_WHITE)
        surface.blit(total_text, (10, y))
        y += 25

        local_rect = pygame.Rect(10, y, panel.panel_width - 20, 32)
        button = Button(
            rect=local_rect,
            text="Build Buildings",
            font=panel.font_normal,
            enabled=True,
        )
        hover = bool(panel.build_catalog_button_hovered)
        button.render(
            surface,
            mouse_pos=pygame.mouse.get_pos() if hover else None,
            bg_normal=(60, 80, 100),
            bg_hover=(70, 100, 120),
            bg_pressed=(75, 105, 130),
            border_outer=(20, 20, 25),
            border_inner=(80, 80, 100),
            border_highlight=(107, 107, 132),
            text_color=COLOR_WHITE,
            text_shadow_color=(20, 20, 30),
        )
        panel.build_catalog_button_rect = pygame.Rect(
            panel.panel_x + local_rect.x,
            panel.panel_y + local_rect.y - panel.menu_scroll_px,
            local_rect.width,
            local_rect.height,
        )
        y += local_rect.height + 10

        # WK159 item 5 — AFTER the committed Build Buildings action so the
        # primary verb stays above the fold at 1024x576 (card scrolls, G1).
        from game.ui.wall_planner import render_controls
        y = render_controls(panel, surface, y)
        y = self._render_tier_and_upgrade(panel, surface, building, y, economy)
        y = self._render_tax_stance(panel, surface, y, economy)
        return y

    # ------------------------------------------------------------------
    # WK159 item 5 — tier display + Upgrade Castle (seam-defensive)
    # ------------------------------------------------------------------

    def _seam_state(self, panel, economy) -> dict:
        gs = getattr(panel, "seam_game_state", None)
        if isinstance(gs, dict) and gs:
            return gs
        return {"economy": economy}

    def _render_tier_and_upgrade(self, panel, surface: pygame.Surface, building, y: int, economy) -> int:
        gs = self._seam_state(panel, economy)
        up = sovereign_seams.read_castle_upgrade(gs, building)

        pygame.draw.line(surface, (80, 80, 100), (10, y), (panel.panel_width - 10, y))
        y += 8

        tier = int(up["tier"])
        tier_name = TIER_NAMES.get(tier, f"Tier {tier}")
        tier_text = panel.font_normal.render(f"Castle Tier: {tier} — {tier_name}", True, COLOR_GOLD)
        surface.blit(tier_text, (10, y))
        y += 24

        cost = up["next_cost"]
        gold = int(getattr(economy, "player_gold", 0) or 0) if economy is not None else 0
        affordable = cost is None or gold >= int(cost)
        enabled = bool(up["can_upgrade"]) and up["action"] is not None and affordable

        if not up["present"]:
            btn_text = "Upgrade Castle (pending)"
        elif cost is not None:
            btn_text = f"Upgrade Castle  ${int(cost)}"
        else:
            btn_text = "Upgrade Castle"

        local_rect = pygame.Rect(10, y, panel.panel_width - 20, 30)
        button = Button(rect=local_rect, text=btn_text, font=panel.font_small, enabled=enabled)
        button.render(
            surface,
            mouse_pos=pygame.mouse.get_pos() if (enabled and getattr(panel, "castle_upgrade_hovered", False)) else None,
            enabled=enabled,
            bg_normal=(130, 100, 40),
            bg_hover=(165, 128, 52),
            bg_pressed=(150, 115, 46),
            bg_disabled=(80, 80, 80),
            border_outer=(20, 20, 25),
            border_inner=(80, 80, 100),
            border_highlight=(107, 107, 132),
            text_color=COLOR_WHITE,
            text_disabled_color=(120, 120, 120),
        )
        panel.castle_upgrade_button_rect = None
        if enabled:
            panel.castle_upgrade_button_rect = pygame.Rect(
                panel.panel_x + local_rect.x,
                panel.panel_y + local_rect.y - panel.menu_scroll_px,
                local_rect.width,
                local_rect.height,
            )
        y += local_rect.height + 4

        reason = str(up["reason"] or "")
        if not reason and not affordable and cost is not None:
            reason = f"Need ${int(cost)} (have ${gold})"
        if reason and not enabled:
            sub = panel.font_small.render(reason, True, (190, 150, 120))
            surface.blit(sub, (12, y))
            y += sub.get_height() + 4
        y += 6
        return y

    # ------------------------------------------------------------------
    # WK159 item 5 — Low/Normal/High tax stance chips (seam-defensive)
    # ------------------------------------------------------------------

    def _render_tax_stance(self, panel, surface: pygame.Surface, y: int, economy) -> int:
        gs = self._seam_state(panel, economy)
        st = sovereign_seams.read_tax_stance(gs)
        enabled = bool(st["available"])
        current = st["current"] or "normal"

        pygame.draw.line(surface, (80, 80, 100), (10, y), (panel.panel_width - 10, y))
        y += 8
        title = panel.font_normal.render("Tax Stance", True, COLOR_WHITE)
        surface.blit(title, (10, y))
        y += 22

        panel.tax_stance_rects = {}
        chip_gap = 4
        chip_w = (panel.panel_width - 20 - chip_gap * 2) // 3
        chip_h = 24
        cx = 10
        for stance in sovereign_seams.TAX_STANCES:
            selected = stance == current
            local = pygame.Rect(cx, y, chip_w, chip_h)
            if enabled:
                bg = (95, 78, 30) if selected else (45, 45, 60)
                border = COLOR_GOLD if selected else (80, 80, 100)
                text_col = COLOR_WHITE if selected else (205, 205, 215)
            else:
                bg = (70, 62, 40) if selected else (58, 58, 64)
                border = (150, 130, 80) if selected else (80, 80, 90)
                text_col = (150, 150, 155)
            hovered = enabled and getattr(panel, "tax_stance_hovered", None) == stance
            if hovered and not selected:
                bg = (62, 66, 84)
            pygame.draw.rect(surface, bg, local)
            pygame.draw.rect(surface, border, local, 2 if selected else 1)
            label = panel.font_small.render(stance.title(), True, text_col)
            surface.blit(label, (local.x + (local.width - label.get_width()) // 2,
                                 local.y + (local.height - label.get_height()) // 2))
            if enabled:
                panel.tax_stance_rects[stance] = pygame.Rect(
                    panel.panel_x + local.x,
                    panel.panel_y + local.y - panel.menu_scroll_px,
                    local.width,
                    local.height,
                )
            cx += chip_w + chip_gap
        y += chip_h + 4

        effect = sovereign_seams.TAX_STANCE_EFFECTS.get(current, "")
        if effect:
            eff = panel.font_small.render(effect, True, (180, 180, 180))
            surface.blit(eff, (12, y))
            y += eff.get_height() + 2
        if not enabled:
            sub = panel.font_small.render(str(st["reason"] or sovereign_seams.PENDING_REASON), True, (190, 150, 120))
            surface.blit(sub, (12, y))
            y += sub.get_height() + 2
        y += 6
        return y
