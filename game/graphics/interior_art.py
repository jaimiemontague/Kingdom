"""Cached HUD art. The room plates and interactive objects are separate layers."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pygame

_ROOT = Path(__file__).resolve().parents[2] / "assets" / "ui" / "interiors"
_ROOMS = {
    "shops": ("blacksmith", "marketplace"),
    "halls": ("inn", "castle"),
    "guilds": ("warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild"),
    "town": ("temple", "guardhouse", "house", "trading_post"),
    "commons": ("herald_post", "food_stand", "farm", "skeleton_crypt"),
    "wilds": ("poi_bandit_fortress", "poi_cave_entrance", "poi_mine_entrance", "poi_demon_portal"),
}
_ROOM_CELLS = {key: (name, len(keys) // 2, i)
               for name, keys in _ROOMS.items() for i, key in enumerate(keys)}
_SHARED = {
    "palace": "castle", "poi_wizard_tower": "wizard_guild",
    "bandit_camp": "poi_bandit_fortress", "goblin_camp": "poi_bandit_fortress",
    "spider_nest": "poi_cave_entrance", "wolf_den": "poi_cave_entrance",
    "graveyard": "skeleton_crypt",
}
PORTRAITS = ("warrior", "ranger", "rogue", "wizard", "cleric", "peasant")
ITEM_ICONS = (
    "healing_potion", "dagger", "short_bow", "apprentice_staff",
    "iron_sword", "long_bow", "poison_dagger", "steel_sword",
    "wizard_staff", "leather_armor", "chain_mail", "mithril_blade",
    "plate_armor", "ale", "bed", "gold",
)


@lru_cache(maxsize=3)
def _atlas(name: str) -> pygame.Surface:
    return pygame.image.load(str(_ROOT / f"{name}.png"))


def _cell(name: str, columns: int, rows: int, index: int) -> pygame.Surface:
    atlas = _atlas(name)
    w, h = atlas.get_size()
    y, x = divmod(index, columns)
    # Trim the joins, including the odd center scanline in the wide atlases.
    return atlas.subsurface(x * w // columns + 3, y * h // rows + 3,
                            w // columns - 6, h // rows - 6)


def _room(kind: str) -> pygame.Surface:
    key = "temple" if kind.startswith("temple_") else _SHARED.get(kind, kind)
    name, columns, index = _ROOM_CELLS.get(key, _ROOM_CELLS["house"])
    return _cell(name, columns, 2, index)


@lru_cache(maxsize=4)
def backdrop(kind: str, width: int, height: int) -> pygame.Surface:
    """Compose once on entry/resize, keeping the pixel scale stable across rooms."""
    try:
        src = _room(kind)
    except (OSError, pygame.error):
        from game.graphics.interior_sprites import InteriorSpriteLibrary
        return InteriorSpriteLibrary.get_background(kind, width, height)
    # Fit the original camera view without stretching the scene.
    crop = pygame.Rect(0, 0, width, height).fit(src.get_rect())
    size = (max(1, width // 2), max(1, height // 2))
    small = pygame.transform.smoothscale(src.subsurface(crop), size)
    scene = pygame.transform.scale(small, (width, height))
    shade = pygame.Surface((1, height), pygame.SRCALPHA)
    for y in range(height):
        top = max(0, 1 - y / min(185, height * 0.42)) ** 0.65
        foot = max(0, 1 - (height - y) / (height * 0.36))
        shade.set_at((0, y), (13, 9, 9, int(222 * top + 194 * foot)))
    scene.blit(pygame.transform.scale(shade, (width, height)), (0, 0))
    return scene


# Square helmet-to-shoulder cuts in visitors.png. Frame each silhouette separately
# to keep the plume, quiver, and wide hat inside the portrait.
_FACE_CROPS = {
    "warrior": (38, 22, 318),
    "ranger": (441, 35, 312),
    "rogue": (838, 34, 308),
    "wizard": (1208, 29, 326),
    "cleric": (1610, 35, 315),
}


@lru_cache(maxsize=12)
def headshot(role: str, size: int = 48) -> pygame.Surface | None:
    """Cached square portrait for the selected hero's header."""
    if role not in _FACE_CROPS:
        return None
    x, y, side = _FACE_CROPS[role]
    try:
        src = _atlas("visitors").subsurface(x, y, side, side)
    except (OSError, pygame.error, ValueError):
        return None
    image = pygame.transform.smoothscale(src, (size, size))
    face = pygame.Surface((size, size))
    face.fill((17, 24, 35))
    face.blit(image, (0, 0))
    pygame.draw.rect(face, (203, 155, 88), face.get_rect(), 1)
    return face


@lru_cache(maxsize=48)
def visitor(role: str, width: int, facing_left: bool) -> pygame.Surface | None:
    """An illustration from helmet to belt, anchored behind the nameplate."""
    if role not in PORTRAITS[:-1]:
        return None
    try:
        sheet = _atlas("visitors")
    except (OSError, pygame.error):
        return None
    edges = (0, 400, 785, 1168, 1557, 1942)
    i = PORTRAITS.index(role)
    src = sheet.subsurface(edges[i], 32, edges[i + 1] - edges[i], 577)
    size = (width, round(width * src.get_height() / src.get_width()))
    portrait = pygame.transform.smoothscale(src, size)
    # The wizard faces the opposite way on the plate.
    if facing_left != (role == "wizard"):
        portrait = pygame.transform.flip(portrait, True, False)
    return portrait


@lru_cache(maxsize=96)
def icon(key: str, size: int) -> pygame.Surface | None:
    try:
        if key in PORTRAITS:
            src = _cell("portraits", 3, 2, PORTRAITS.index(key))
        elif key in ITEM_ICONS:
            src = _cell("items", 4, 4, ITEM_ICONS.index(key))
        elif key in ("meal", "dispatch") or key.startswith("poi_"):
            room = _room({"meal": "food_stand", "dispatch": "herald_post"}.get(key, key))
            src = room.subsurface(pygame.Rect(0, 0, 1, 1).fit(room.get_rect()))
        else:
            return None
    except (OSError, pygame.error):
        return None
    return pygame.transform.smoothscale(src, (size, size))


@lru_cache(maxsize=32)
def host_portrait(index: int, size: int) -> pygame.Surface:
    """The resident staff have their own atlas, separate from visiting heroes."""
    return pygame.transform.smoothscale(_cell("hosts", 4, 4, index), (size, size))
