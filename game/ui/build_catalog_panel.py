"""
Castle-driven Build Catalog panel (WK7).

Centered modal catalog showing all placeable buildings with thumbnails, name, cost, hotkey.
Click-to-place functionality.
"""
from __future__ import annotations

import pygame
from game.ui.widgets import ModalPanel, NineSlice, load_image_cached
from game.ui.theme import UITheme
from game.graphics.font_cache import get_font
from config import (
    BUILDING_COSTS, BUILDING_COLORS, BUILDING_SIZES,
    BUILDING_PREREQUISITES, BUILDING_CONSTRAINTS,
    COLOR_WHITE, COLOR_RED, COLOR_GREEN, COLOR_UI_BG, COLOR_UI_BORDER
)
from game.content.buildings import BUILDING_DEFS


# WK70 W2: placeable list (ordered by placeable_order) + hotkeys are DERIVED from the
# single-source BUILDING_DEFS instead of hand-maintained here. These are imported by
# building_list_panel.py and input_handler.py so there is exactly one copy. Byte-identical
# to the pre-WK70 dict/list (guarded by tests/test_wk70_building_registry.py).

# Placeable buildings in display order (exclude castle, palace, auto-spawn).
PLACEABLE_BUILDINGS = [
    k for k, d in sorted(BUILDING_DEFS.items(), key=lambda kv: kv[1].placeable_order)
    if d.placeable
]

# Hotkey mapping for building types ({building_type: hotkey}).
BUILDING_HOTKEYS = {
    k: d.hotkey for k, d in BUILDING_DEFS.items() if d.placeable and d.hotkey
}

# WK162 / W10: one-line role text per placeable building (Agent 08). Truthful
# to CURRENT mechanics only (verified against the entity classes / systems in
# the wk162 round):
#   * guilds/temple hire via the H seam (game/entities/buildings/guilds.py,
#     temples.py); wizard spells + cleric heals are the WK124 class behaviors.
#   * marketplace: potions/gear shop + passive taxable stash
#     (economic.py::Marketplace.update).
#   * blacksmith: discounted gear + weapon/armor research (economic.py).
#   * inn: INN_REST_RECOVERY_RATE fast rest + entry-fee drink income, and the
#     hungry-hero meal loop (hero hunger / buy_meal — the wk154 r22 food
#     service behavior).
#   * trading post: flat passive income (economic.py::TradingPost.update).
#   * guardhouse: spawns up to 3 guards + arrow volleys at 8 tiles
#     (defensive.py::Guardhouse).
#   * herald post: quest giver spawns beside it; quests + story chains
#     (special.py::HeraldPost + quest systems).
BUILDING_ROLE_TEXT: dict[str, str] = {
    "warrior_guild": "Hire warrior heroes (H) — your tough melee front line.",
    "ranger_guild": "Hire ranger heroes (H) — ranged scouts who roam far and reveal the map.",
    "rogue_guild": "Hire rogue heroes (H) — light melee adventurers.",
    "wizard_guild": "Hire wizard heroes (H) — fragile casters with long-range spells.",
    "marketplace": "Heroes buy potions and gear here; it stores taxable income.",
    "blacksmith": "Sells heroes discounted gear; research unlocks weapon/armor upgrades.",
    "inn": "Heroes rest and heal fast here, buying food and drink with their gold.",
    "trading_post": "Steady passive gold for the treasury from trade.",
    "temple": "Hire cleric heroes (H) — healers who mend wounded allies.",
    "guardhouse": "Garrisons up to 3 guards and fires arrows at enemies within 8 tiles.",
    "herald_post": "A herald offers your posted quests and story chains to heroes.",
}


def building_role_text(building_type: str) -> str:
    """Role line for the catalog. Prefers a future ``role_text`` field on the
    single-source BUILDING_DEFS entry (defensive read — nothing defines it
    today) and falls back to the hand-authored table above."""
    d = BUILDING_DEFS.get(building_type)
    role = str(getattr(d, "role_text", "") or "") if d is not None else ""
    return role or BUILDING_ROLE_TEXT.get(building_type, "")


class BuildCatalogPanel:
    """Centered modal catalog for selecting buildings to place."""
    
    def __init__(self, screen_width: int, screen_height: int):
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.visible = False
        self.theme = UITheme()
        self._panel_tex_modal = "assets/ui/kingdomsim_ui_cc0/panels/panel_modal.png"
        self._button_tex_normal = "assets/ui/kingdomsim_ui_cc0/buttons/button_normal.png"
        self._button_tex_hover = "assets/ui/kingdomsim_ui_cc0/buttons/button_hover.png"
        self._button_slice_border = 6
        self._title_surf = self.theme.font_title.render("Build Buildings", True, self.theme.text)
        self._title_shadow = self.theme.font_title.render("Build Buildings", True, (20, 20, 30))
        
        # Modal panel
        self.modal = ModalPanel(
            screen_width=screen_width,
            screen_height=screen_height,
            panel_width=560,
            panel_height=620,
            texture_path=self._panel_tex_modal,
            slice_border=8,
        )
        
        # Get list of placeable buildings (derived from BUILDING_DEFS; see PLACEABLE_BUILDINGS).
        self.placeable_buildings = list(PLACEABLE_BUILDINGS)
        
        # Grid layout
        self.cols = 3
        self.thumbnail_size = 48
        self.row_height = 72
        self.padding = 10
        self.header_height = 44
        
        # Track hovered building
        self.hovered_building = None
    
    def open(self):
        """Open the catalog."""
        self.visible = True
        self.hovered_building = None
    
    def close(self):
        """Close the catalog."""
        self.visible = False
        self.hovered_building = None

    def on_resize(self, screen_width: int, screen_height: int):
        """Update modal sizing after a window resize."""
        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.modal.screen_width = self.screen_width
        self.modal.screen_height = self.screen_height
        # Clear cached backdrop so it matches new size
        self.modal._backdrop_cache = None
    
    def _get_building_availability(self, building_type: str, economy, buildings: list) -> tuple[bool, str]:
        """Check if building is available (affordable, prerequisites met, no conflicts)."""
        # Check affordability
        cost = BUILDING_COSTS.get(building_type, 0)
        if economy.player_gold < cost:
            return False, f"Need ${cost} (have ${economy.player_gold})"
        
        # Check prerequisites
        prereqs = BUILDING_PREREQUISITES.get(building_type, [])
        for prereq in prereqs:
            if not any(b.building_type == prereq for b in buildings):
                prereq_name = prereq.replace("_", " ").title()
                return False, f"Requires: {prereq_name}"
        
        # Check constraints (conflicts)
        constraints = BUILDING_CONSTRAINTS.get(building_type, [])
        for constraint in constraints:
            if any(b.building_type == constraint for b in buildings):
                constraint_name = constraint.replace("_", " ").title()
                return False, f"Cannot build: {constraint_name} exists"
        
        return True, ""
    
    def _get_building_rect(self, index: int) -> pygame.Rect:
        """Get rectangle for building at index in grid layout."""
        panel_rect = self.modal.get_panel_rect()
        col = index % self.cols
        row = index // self.cols
        
        x = panel_rect.x + self.padding + col * (panel_rect.width // self.cols)
        y = panel_rect.y + self.header_height + self.padding + row * self.row_height
        
        return pygame.Rect(x, y, panel_rect.width // self.cols - self.padding * 2, self.row_height - self.padding)
    
    def handle_click(self, pos: tuple[int, int], economy, buildings: list) -> str | None:
        """
        Handle mouse click.
        Returns building_type string if clicked on available building, None otherwise.
        """
        if not self.visible:
            return None
        
        # Check close button (top-right)
        panel_rect = self.modal.get_panel_rect()
        header_rect = pygame.Rect(panel_rect.x + 8, panel_rect.y + 8, panel_rect.width - 16, self.header_height)
        close_rect = pygame.Rect(header_rect.right - 28, header_rect.y + (header_rect.height - 20) // 2, 20, 20)
        if close_rect.collidepoint(pos):
            self.close()
            return None
        
        # Check building grid
        for i, building_type in enumerate(self.placeable_buildings):
            rect = self._get_building_rect(i)
            if rect.collidepoint(pos):
                available, reason = self._get_building_availability(building_type, economy, buildings)
                if available:
                    self.close()
                    return building_type
        
        return None
    
    def update_hover(self, pos: tuple[int, int]):
        """Update hovered building."""
        if not self.visible:
            self.hovered_building = None
            return
        
        self.hovered_building = None
        for i, building_type in enumerate(self.placeable_buildings):
            rect = self._get_building_rect(i)
            if rect.collidepoint(pos):
                self.hovered_building = (i, building_type)
                break
    
    def render(self, surface: pygame.Surface, economy, buildings: list):
        """Render the catalog."""
        if not self.visible:
            return
        
        # Backdrop
        self.modal.render_backdrop(surface)
        
        # Panel
        self.modal.render_panel(surface)
        panel_rect = self.modal.get_panel_rect()
        header_rect = pygame.Rect(panel_rect.x + 8, panel_rect.y + 8, panel_rect.width - 16, self.header_height)
        if not NineSlice.render(surface, header_rect, self._button_tex_normal, border=self._button_slice_border):
            pygame.draw.rect(surface, (45, 45, 60), header_rect)
            pygame.draw.rect(surface, self.theme.panel_border, header_rect, 1)
        pygame.draw.line(surface, self.theme.panel_border, (header_rect.left, header_rect.bottom), (header_rect.right, header_rect.bottom), 1)
        
        # Title
        title_x = header_rect.x + 12
        title_y = header_rect.y + (header_rect.height - self._title_surf.get_height()) // 2
        surface.blit(self._title_shadow, (title_x + 1, title_y + 1))
        surface.blit(self._title_surf, (title_x, title_y))
        
        # Close button (X)
        close_rect = pygame.Rect(header_rect.right - 28, header_rect.y + (header_rect.height - 20) // 2, 20, 20)
        close_bg = (70, 70, 80) if close_rect.collidepoint(pygame.mouse.get_pos()) else (50, 50, 60)
        if not NineSlice.render(surface, close_rect, self._button_tex_hover if close_rect.collidepoint(pygame.mouse.get_pos()) else self._button_tex_normal, border=self._button_slice_border):
            pygame.draw.rect(surface, close_bg, close_rect)
            pygame.draw.rect(surface, self.theme.panel_border, close_rect, 1)
        close_x = self.theme.font_small.render("X", True, self.theme.text)
        surface.blit(close_x, (close_rect.centerx - close_x.get_width() // 2, close_rect.centery - close_x.get_height() // 2))
        
        # Building grid
        for i, building_type in enumerate(self.placeable_buildings):
            rect = self._get_building_rect(i)
            available, reason = self._get_building_availability(building_type, economy, buildings)
            is_hovered = (self.hovered_building and self.hovered_building[0] == i)
            
            # Row background
            bg_color = (70, 80, 100) if is_hovered else (50, 50, 65)
            if not available:
                bg_color = (45, 35, 35)  # Darker red tint for unavailable
            pygame.draw.rect(surface, bg_color, rect)
            border_color = (120, 130, 160) if (is_hovered and available) else self.theme.panel_border
            pygame.draw.rect(surface, border_color, rect, 2 if is_hovered else 1)
            
            # Thumbnail (prefer building sprite; fallback to color swatch)
            thumb_x = rect.x + 8
            thumb_y = rect.y + (rect.height - self.thumbnail_size) // 2
            thumb_rect = pygame.Rect(thumb_x, thumb_y, self.thumbnail_size, self.thumbnail_size)
            sprite_path = f"assets/sprites/buildings/{building_type}/built/frame_000.png"
            sprite = load_image_cached(sprite_path, (self.thumbnail_size, self.thumbnail_size))
            if sprite is not None:
                if not available:
                    sprite = sprite.copy()
                    sprite.fill((120, 120, 120, 160), special_flags=pygame.BLEND_RGBA_MULT)
                surface.blit(sprite, thumb_rect.topleft)
            else:
                building_color = BUILDING_COLORS.get(building_type, (100, 100, 100))
                if not available:
                    building_color = tuple(c // 2 for c in building_color)  # Darken unavailable
                pygame.draw.rect(surface, building_color, thumb_rect)
            pygame.draw.rect(surface, (200, 200, 220), thumb_rect, 2)
            
            # Building name
            name = building_type.replace("_", " ").title()
            name_text = self.theme.font_body.render(name, True, self.theme.text if available else (150, 100, 100))
            surface.blit(name_text, (thumb_x + self.thumbnail_size + 12, rect.y + 8))
            
            # Cost and hotkey
            cost = BUILDING_COSTS.get(building_type, 0)
            hotkey = BUILDING_HOTKEYS.get(building_type, "")
            info_text = f"${cost}"
            if hotkey:
                info_text += f" • [{hotkey}]"
            cost_color = COLOR_GREEN if available else COLOR_RED
            info_surf = self.theme.font_small.render(info_text, True, cost_color)
            surface.blit(info_surf, (thumb_x + self.thumbnail_size + 12, rect.y + 28))
            
            # Availability reason (if unavailable)
            if not available and reason:
                reason_surf = self.theme.font_small.render(reason, True, (200, 150, 150))
                surface.blit(reason_surf, (thumb_x + self.thumbnail_size + 12, rect.y + 44))

        # WK162: role footer — one-line role text for the hovered building
        # (grid cells are ~166 px wide, far too narrow for a readable sentence,
        # so the full-width footer strip carries the line instead).
        footer = pygame.Rect(panel_rect.x + 12, panel_rect.bottom - 54, panel_rect.width - 24, 42)
        pygame.draw.rect(surface, (32, 34, 46), footer)
        pygame.draw.rect(surface, self.theme.panel_border, footer, 1)
        if self.hovered_building:
            _idx, hovered_type = self.hovered_building
            name = hovered_type.replace("_", " ").title()
            name_surf = self.theme.font_small.render(name, True, (230, 210, 145))
            surface.blit(name_surf, (footer.x + 8, footer.y + 5))
            role = building_role_text(hovered_type)
            if role:
                role_surf = self.theme.font_small.render(role, True, (200, 205, 215))
                surface.blit(role_surf, (footer.x + 8, footer.y + 22))
        else:
            hint = self.theme.font_small.render(
                "Hover a building to see its role.", True, (150, 150, 165))
            surface.blit(hint, (footer.x + 8, footer.y + (footer.height - hint.get_height()) // 2))
