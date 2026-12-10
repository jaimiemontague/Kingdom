"""WK159 item 4 — minimal Royal Decrees panel (Call to Arms surface).

Opened from the top-bar "Decrees" chip (see game/ui/top_bar.py; click routing in
game/ui/hud.py). Renders the Call to Arms decree with cost / duration / cooldown
state, an active-state burning banner, and disabled-with-reason treatment —
including the defensive "pending" state while the W7 engine seam is absent
(game/ui/sovereign_seams.read_decree_state).

All state reads go through sovereign_seams; this panel never mutates sim state —
the only side effect is invoking the engine's own ``issue`` seam on click.
"""

from __future__ import annotations

import pygame

from config import COLOR_GOLD, COLOR_WHITE
from game.ui import sovereign_seams
from game.ui.widgets import Button, NineSlice


PANEL_W = 312


class DecreePanel:
    """Minimal decree list anchored under the top-bar Decrees chip."""

    def __init__(self, theme, *, frame_outer, frame_inner, frame_highlight,
                 button_tex_normal: str, button_tex_hover: str,
                 button_tex_pressed: str, button_slice_border: int) -> None:
        self.theme = theme
        self._frame_outer = frame_outer
        self._frame_inner = frame_inner
        self._frame_highlight = frame_highlight
        self._button_tex_normal = button_tex_normal
        self._button_tex_hover = button_tex_hover
        self._button_tex_pressed = button_tex_pressed
        self._button_slice_border = int(button_slice_border)

        self.visible = False
        self.panel_rect: pygame.Rect | None = None
        self.call_button_rect: pygame.Rect | None = None
        self._call_button_enabled = False
        self._last_state: dict | None = None  # last normalized decree state (tests/report)

    # -- open/close -----------------------------------------------------

    def open(self) -> None:
        self.visible = True

    def close(self) -> None:
        self.visible = False
        self.panel_rect = None
        self.call_button_rect = None
        self._call_button_enabled = False

    def toggle(self) -> None:
        if self.visible:
            self.close()
        else:
            self.open()

    # -- input ------------------------------------------------------------

    def handle_click(self, pos: tuple[int, int], game_state: dict) -> bool:
        """Clicks inside the open panel. Returns True when consumed."""
        if not self.visible or self.panel_rect is None:
            return False
        if not self.panel_rect.collidepoint(pos):
            return False
        if (
            self._call_button_enabled
            and self.call_button_rect is not None
            and self.call_button_rect.collidepoint(pos)
        ):
            state = sovereign_seams.read_decree_state(game_state)
            issue = state.get("issue")
            if state.get("available") and callable(issue):
                try:
                    issue()
                except Exception:
                    pass
        return True

    # -- render -----------------------------------------------------------

    def _burning_banner(self, surface: pygame.Surface, rect: pygame.Rect, sim_now_ms: int) -> None:
        """Active-state burning banner: layered ember bands, sim-time flicker."""
        if rect.width <= 0 or rect.height <= 0:
            return
        banner = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        banner.fill((64, 22, 12, 235))
        phase = (int(sim_now_ms) // 250) % 2
        bands = [
            ((178, 58, 24), 0, rect.height),
            ((214, 96, 28), rect.height // 3, rect.height),
            ((244, 158, 54), (rect.height * 2) // 3, rect.height),
        ]
        for color, top, bottom in bands:
            step = 8
            for x in range(0, rect.width, step):
                # Deterministic per-column flame height (sim-time flicker only).
                wobble = ((x // step) * 7 + phase * 3) % 5
                y0 = max(0, top - wobble)
                pygame.draw.rect(banner, color, (x, y0, step - 1, bottom - y0))
        pygame.draw.rect(banner, (255, 210, 120), banner.get_rect(), 2)
        surface.blit(banner, rect.topleft)

    def render(self, surface: pygame.Surface, game_state: dict, anchor_rect: pygame.Rect | None) -> None:
        if not self.visible:
            self.panel_rect = None
            self.call_button_rect = None
            return

        state = sovereign_seams.read_decree_state(game_state or {})
        self._last_state = state
        sim_now = int((game_state or {}).get("sim_now_ms", 0) or 0)

        pad = 12
        row_h = 18
        banner_h = 34 if state["active"] else 0
        button_h = 32
        panel_h = pad * 2 + 24 + 4 + row_h * 3 + 6 + banner_h + (6 if banner_h else 0) + button_h + row_h
        panel_w = min(PANEL_W, max(200, surface.get_width() - 16))

        bar_h = int(getattr(self.theme, "top_bar_h", 48))
        top_y = (max(int(anchor_rect.bottom), bar_h) + 6) if anchor_rect is not None else bar_h + 6
        x = surface.get_width() - panel_w - 8
        if anchor_rect is not None:
            x = min(x, max(8, anchor_rect.right - panel_w))
        rect = pygame.Rect(int(x), int(top_y), int(panel_w), int(panel_h))
        self.panel_rect = rect

        panel = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        if not NineSlice.render(panel, panel.get_rect(), "assets/ui/kingdomsim_ui_cc0/panels/panel_modal.png",
                                border=8):
            panel.fill((28, 28, 40, 242))
        pygame.draw.rect(panel, self._frame_outer, panel.get_rect(), 2)
        inner = panel.get_rect().inflate(-4, -4)
        if inner.width > 0 and inner.height > 0:
            pygame.draw.rect(panel, self._frame_inner, inner, 1)

        y = pad
        title = self.theme.font_title.render("Royal Decrees", True, COLOR_GOLD)
        panel.blit(title, (pad, y))
        y += 24
        pygame.draw.line(panel, self._frame_inner, (pad, y), (rect.width - pad, y), 1)
        y += 4

        name = self.theme.font_body.render(str(state.get("name") or "Call to Arms"), True, COLOR_WHITE)
        panel.blit(name, (pad, y))
        y += row_h

        cost_txt = f"Cost: ${state['cost']}" if state["cost"] is not None else "Cost: —"
        dur_txt = f"Duration: {state['duration_s']}s" if state["duration_s"] is not None else "Duration: —"
        detail = self.theme.font_small.render(f"{cost_txt}   {dur_txt}", True, (200, 200, 210))
        panel.blit(detail, (pad, y))
        y += row_h

        if state["active"]:
            status_txt, status_col = f"ACTIVE — {state['remaining_s']}s remaining", (255, 190, 90)
        elif state["cooldown_s"] > 0:
            status_txt, status_col = f"Cooldown: ready in {state['cooldown_s']}s", (170, 180, 200)
        elif state["available"]:
            status_txt, status_col = "Ready — rally heroes to defense", (150, 230, 150)
        else:
            status_txt, status_col = state["reason"] or "Unavailable", (200, 160, 120)
        status = self.theme.font_small.render(status_txt, True, status_col)
        panel.blit(status, (pad, y))
        y += row_h + 6

        if state["active"]:
            self._burning_banner(panel, pygame.Rect(pad, y, rect.width - pad * 2, banner_h), sim_now)
            flame_lbl = self.theme.font_body.render("THE BANNERS BURN", True, (255, 236, 180))
            panel.blit(
                flame_lbl,
                (pad + (rect.width - pad * 2 - flame_lbl.get_width()) // 2,
                 y + (banner_h - flame_lbl.get_height()) // 2),
            )
            y += banner_h + 6

        enabled = bool(state["available"]) and not state["active"]
        self._call_button_enabled = enabled
        if state["active"]:
            btn_text = "Call to Arms (active)"
        elif state["cooldown_s"] > 0:
            btn_text = f"Call to Arms ({state['cooldown_s']}s)"
        elif not state["present"]:
            btn_text = "Call to Arms (pending)"
        else:
            btn_text = "Call to Arms"
        local_btn = pygame.Rect(pad, y, rect.width - pad * 2, button_h)
        button = Button(rect=local_btn, text=btn_text, font=self.theme.font_body, enabled=enabled)
        mouse = pygame.mouse.get_pos()
        rel_mouse = (mouse[0] - rect.x, mouse[1] - rect.y)
        button.render(
            panel,
            mouse_pos=rel_mouse if enabled else None,
            enabled=enabled,
            texture_normal=self._button_tex_normal,
            texture_hover=self._button_tex_hover,
            texture_pressed=self._button_tex_pressed,
            slice_border=self._button_slice_border,
            bg_normal=(120, 60, 30) if enabled else (70, 70, 80),
            bg_hover=(160, 84, 40),
            bg_pressed=(140, 74, 36),
            bg_disabled=(62, 62, 72),
            border_outer=self._frame_outer,
            border_inner=self._frame_inner,
            border_highlight=self._frame_highlight,
            text_color=COLOR_WHITE,
            text_disabled_color=(140, 140, 150),
        )
        self.call_button_rect = pygame.Rect(rect.x + local_btn.x, rect.y + local_btn.y,
                                            local_btn.width, local_btn.height)
        y += button_h + 2

        if not enabled and not state["active"]:
            reason_txt = state["reason"] or ("On cooldown" if state["cooldown_s"] > 0 else "")
            if reason_txt:
                reason = self.theme.font_small.render(reason_txt, True, (160, 160, 170))
                panel.blit(reason, (pad, y))

        surface.blit(panel, rect.topleft)
