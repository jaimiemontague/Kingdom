"""Read-only building threat predicate shared by gameplay and hero AI."""

from config import TILE_SIZE


def building_threatened(building, enemies, radius_tiles: int = 6) -> bool:
    """Recent damage or a living nearby enemy, never permanent missing HP."""
    if getattr(building, "is_under_attack", False):
        return True
    radius = TILE_SIZE * radius_tiles
    cx, cy = building.center_x, building.center_y
    for enemy in enemies:
        if getattr(enemy, "is_alive", False) and enemy.distance_to(cx, cy) < radius:
            return True
    return False
