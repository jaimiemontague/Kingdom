"""Pure-geometry HUD layout computation extracted from game.ui.hud.

HUDLayout holds the computed rectangles for all major HUD regions.
HUDLayoutManager computes a HUDLayout from screen dimensions and game state
without touching rendering, hit testing, or action routing.

Introduced in wk62 architecture cleanup (Agent 08).
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

# Re-export the layout constants so both hud.py and external callers can use them.
# These are authoritative; hud.py should import from here.

LEFT_COL_W = 246  # WK130: 224 -> 246 (+10% sidebar width; minimap follows via RADAR_MINIMAP_W)
RADAR_MINIMAP_H = 180
RADAR_MINIMAP_W = LEFT_COL_W
RECALL_BTN_W = 180
MEMORIAL_BTN_W = 90
# Left-column main-panel minimum height (relocated from hud.py in WK98; hud.py re-imports+re-exports it).
HERO_LEFT_MIN_H = 80
# WK121: when BOTH a main (building/hero) menu AND the watch card are open, the main
# menu must keep at least this much height so the watch card can never maximize over /
# evict it. Well above HERO_LEFT_MIN_H (which is only the absolute clamp for a
# genuinely too-short column); chosen to keep the header + first stat rows readable.
MAIN_MENU_MIN_PRESENT_H = 160
# Left-column split-handle sizes + default split fractions (relocated from hud.py in WK99; hud re-imports+re-exports).
LEFT_SPLIT_HANDLE_H = 4
LEFT_SPLIT_HANDLE_HIT_H = 8
LEFT_SPLIT_DEFAULT_FRAC_MAIN = 0.55
LEFT_SPLIT_DEFAULT_FRAC_WATCH = 0.45
LEFT_SPLIT_DEFAULT_FRAC_MAIN_SOLO = 0.72
# Hero-menu in-column chat split sizing (relocated from hud.py in WK101; hud re-imports+re-exports HERO_MENU_CHAT_MIN_H + HERO_MENU_HERO_MIN_H for test_wk61_r9).
HERO_MENU_CHAT_GAP = 4
HERO_MENU_CHAT_MIN_H = 190  # WK130: 152 -> 190 (bigger usable chat)
HERO_MENU_CHAT_PREFERRED_H = 280  # WK130: 220 -> 280
# WK130: fraction of the left column the in-column chat band may claim (was inline 0.38).
HERO_MENU_CHAT_MAX_FRAC = 0.45
HERO_MENU_HERO_MIN_H = 120


@dataclass(slots=True)
class HUDLayout:
    """Computed screen-space rectangles for major HUD regions.

    All values are pygame.Rect instances in screen (surface) coordinates.
    """

    top_bar: pygame.Rect
    bottom_bar: pygame.Rect
    left_panel: pygame.Rect
    right_panel: pygame.Rect
    minimap: pygame.Rect
    command_bar: pygame.Rect
    speed_control: pygame.Rect
    recall_button: pygame.Rect
    memorial_button: pygame.Rect


class HUDLayoutManager:
    """Computes HUDLayout from screen dimensions and theme values.

    This class holds no rendering state. It only does geometry.
    """

    def compute(
        self,
        screen_w: int,
        screen_h: int,
        *,
        top_bar_h: int = 48,
        bottom_bar_h: int = 96,
        margin: int = 8,
        gutter: int = 8,
    ) -> HUDLayout:
        """Compute layout rectangles from screen dimensions and theme metrics.

        Parameters
        ----------
        screen_w, screen_h:
            Current surface / framebuffer size.
        top_bar_h, bottom_bar_h, margin, gutter:
            Theme-derived spacing values.

        Returns
        -------
        HUDLayout with all rectangles populated.
        """
        # Right panel is retired (WK52 R4) -- width is always 0.
        right_w = 0

        top = pygame.Rect(0, 0, screen_w, top_bar_h)
        bottom = pygame.Rect(0, screen_h - bottom_bar_h, screen_w, bottom_bar_h)
        right = pygame.Rect(
            screen_w - right_w,
            top_bar_h,
            right_w,
            max(0, screen_h - top_bar_h - bottom_bar_h),
        )

        minimap = pygame.Rect(
            0,
            screen_h - int(RADAR_MINIMAP_H),
            int(RADAR_MINIMAP_W),
            int(RADAR_MINIMAP_H),
        )

        # Left panel spans from top bar to minimap top (actual content allocation
        # is handled by the left-column segment logic inside HUD, which depends on
        # game state like selected hero/building).  We expose the full available
        # rectangle here; HUD subdivides it.
        left = pygame.Rect(
            0,
            top_bar_h,
            LEFT_COL_W,
            max(0, minimap.y - top_bar_h),
        )

        # Speed control bar
        speed_bar_w = 200
        speed_bar_h = 50
        speed_gap_above_bar = 4
        speed_rect = pygame.Rect(
            screen_w - speed_bar_w - margin - 100,
            bottom.y - speed_bar_h - speed_gap_above_bar,
            speed_bar_w,
            speed_bar_h,
        )

        # Bottom-bar button row
        btn_h = max(32, bottom_bar_h - 2 * margin)
        btn_y = bottom.y + margin

        recall = pygame.Rect(minimap.right + gutter, btn_y, RECALL_BTN_W, btn_h)
        memorial = pygame.Rect(recall.right + gutter, btn_y, MEMORIAL_BTN_W, btn_h)

        cmd_x = memorial.right + gutter
        # Speed controls sit above this row; reserving their horizontal space
        # here squeezed every command to ~35px in a 1024px window.
        cmd_w = max(0, screen_w - margin - cmd_x)
        command = pygame.Rect(cmd_x, btn_y, cmd_w, btn_h)

        return HUDLayout(
            top_bar=top,
            bottom_bar=bottom,
            left_panel=left,
            right_panel=right,
            minimap=minimap,
            command_bar=command,
            speed_control=speed_rect,
            recall_button=recall,
            memorial_button=memorial,
        )
