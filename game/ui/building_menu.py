"""
Building placement menu and preview.
"""
import pygame
from config import (
    TILE_SIZE, BUILDING_SIZES, BUILDING_COLORS, BUILDING_COSTS,
    BUILDING_CONSTRAINTS, BUILDING_PREREQUISITES,
    COLOR_WHITE, COLOR_RED, COLOR_GREEN
)
from game.graphics.font_cache import get_font


class BuildingMenu:
    """Handles building selection and placement preview."""
    
    def __init__(self):
        self.selected_building = None
        self.preview_valid = False
        self.preview_grid_pos = (0, 0)
        
    def select_building(self, building_type: str):
        """Select a building type for placement."""
        self.selected_building = building_type
        
    def cancel_selection(self):
        """Cancel building selection."""
        self.selected_building = None
        
    def update_preview(self, mouse_pos: tuple, world, buildings: list, camera_offset: tuple, zoom: float = 1.0):
        """Update the preview position based on mouse."""
        if not self.selected_building:
            return
        
        cam_x, cam_y = camera_offset
        zoom = float(zoom) if zoom else 1.0
        world_x = (mouse_pos[0] / zoom) + cam_x
        world_y = (mouse_pos[1] / zoom) + cam_y
        
        # Snap to grid
        grid_x = int(world_x // TILE_SIZE)
        grid_y = int(world_y // TILE_SIZE)
        
        self.preview_grid_pos = (grid_x, grid_y)
        
        # Check if placement is valid
        size = BUILDING_SIZES.get(self.selected_building, (1, 1))
        self.preview_valid = self.can_place(grid_x, grid_y, size, world, buildings, self.selected_building)

    def update_preview_world_pixels(
        self,
        world_x: float,
        world_y: float,
        world,
        buildings: list,
    ):
        """Ursina: use floor-ray sim coordinates directly (avoids 2D camera vs EditorCamera drift)."""
        if not self.selected_building:
            return
        grid_x = int(world_x // TILE_SIZE)
        grid_y = int(world_y // TILE_SIZE)
        self.preview_grid_pos = (grid_x, grid_y)
        size = BUILDING_SIZES.get(self.selected_building, (1, 1))
        self.preview_valid = self.can_place(
            grid_x, grid_y, size, world, buildings, self.selected_building
        )

    def can_place(self, grid_x: int, grid_y: int, size: tuple, world, buildings: list, building_type: str = None) -> bool:
        """Check if a building can be placed at the given position."""
        building_type = building_type or self.selected_building
        if not building_type:
            return False
            
        # Check world bounds and terrain
        if not world.is_buildable(grid_x, grid_y, size[0], size[1]):
            return False
        
        # Check overlap with existing buildings
        for building in buildings:
            for dx in range(size[0]):
                for dy in range(size[1]):
                    if building.occupies_tile(grid_x + dx, grid_y + dy):
                        return False
        
        # Check constraints (mutually exclusive buildings)
        if building_type in BUILDING_CONSTRAINTS:
            for excluded_type in BUILDING_CONSTRAINTS[building_type]:
                for building in buildings:
                    if building.building_type == excluded_type:
                        return False
        
        # Check prerequisites (required buildings). Empty list = no prerequisite.
        if building_type in BUILDING_PREREQUISITES:
            required_types = BUILDING_PREREQUISITES[building_type]
            if required_types:
                has_prerequisite = False
                for building in buildings:
                    if building.building_type in required_types and building.is_constructed:
                        has_prerequisite = True
                        break
                if not has_prerequisite:
                    return False
        
        return True
    
    def placement_block_reason(self, world, buildings: list) -> str:
        """wk173 U2b: short player-facing reason the CURRENT preview spot is
        invalid (mirrors ``can_place`` order; read-only). Empty string when no
        cheap reason applies (or the spot is valid)."""
        building_type = self.selected_building
        if not building_type or world is None:
            return ""
        gx, gy = self.preview_grid_pos
        w, h = BUILDING_SIZES.get(building_type, (1, 1))
        try:
            from game.world import TileType

            ww = int(getattr(world, "width", 0) or 0)
            wh = int(getattr(world, "height", 0) or 0)
            if ww > 0 and wh > 0 and (gx < 0 or gy < 0 or gx + w > ww or gy + h > wh):
                return "off the map"
            tiles = [(gx + dx, gy + dy) for dy in range(h) for dx in range(w)]
            if any(world.get_tile(x, y) == TileType.WATER for x, y in tiles):
                return "water"
            if not world.is_buildable(gx, gy, w, h):
                return "trees in the way"
        except Exception:
            return ""
        for building in buildings or ():
            occupies = getattr(building, "occupies_tile", None)
            if callable(occupies) and any(occupies(x, y) for x, y in tiles):
                raw = getattr(building, "building_type", "") or ""
                name = str(getattr(raw, "value", raw)).replace("_", " ").strip().title()
                return f"{name} is in the way" if name else "space occupied"
        if not self.can_place(gx, gy, (w, h), world, buildings or [], building_type):
            return "requirements not met"
        return ""

    def get_placement(self) -> tuple:
        """Get the current preview position for placement."""
        if self.selected_building and self.preview_valid:
            return self.preview_grid_pos
        return None
    
    def render(self, surface: pygame.Surface, camera_offset: tuple = (0, 0)):
        """Render the building preview."""
        if not self.selected_building:
            return
        
        size = BUILDING_SIZES.get(self.selected_building, (1, 1))
        color = BUILDING_COLORS.get(self.selected_building, (128, 128, 128))
        
        cam_x, cam_y = camera_offset
        grid_x, grid_y = self.preview_grid_pos
        screen_x = grid_x * TILE_SIZE - cam_x
        screen_y = grid_y * TILE_SIZE - cam_y
        
        width = size[0] * TILE_SIZE
        height = size[1] * TILE_SIZE
        
        # Create semi-transparent surface
        preview_surf = pygame.Surface((width, height), pygame.SRCALPHA)
        
        # Fill with building color (semi-transparent)
        if self.preview_valid:
            preview_color = (*color, 150)
            border_color = COLOR_GREEN
        else:
            preview_color = (*COLOR_RED[:3], 150)
            border_color = COLOR_RED
        
        pygame.draw.rect(preview_surf, preview_color, (0, 0, width, height))
        pygame.draw.rect(preview_surf, border_color, (0, 0, width, height), 2)
        
        surface.blit(preview_surf, (screen_x, screen_y))
        
        # Draw cost
        cost = BUILDING_COSTS.get(self.selected_building, 0)
        font = get_font(20)
        cost_text = font.render(f"${cost}", True, COLOR_WHITE)
        surface.blit(cost_text, (screen_x + 5, screen_y + height + 5))

