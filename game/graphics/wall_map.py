"""Map-scale fallback for the pygame world and watch map."""

import pygame

from config import TILE_SIZE as T
from game.ui.kingdom_chrome import BRASS, MINT, CORAL


def draw_walls(surface, town, offset):
    def draw(t, color, width):
        r = pygame.Rect(t[0] * T - offset[0], t[1] * T - offset[1], T, T)
        if not surface.get_rect().colliderect(r):
            return
        pygame.draw.rect(surface, (48, 45, 45), r.inflate(-2, -2), width + 2 if width else 0, 4)
        pygame.draw.rect(surface, color, r.inflate(-4, -4), width, 3)

    if town.preview:
        gates = {p for pair in town.preview.gates for p in pair}
        for tile in town.preview.boundary:
            draw(tile, BRASS if tile in gates else MINT, 4)
    for tile, section in town.by_tile.items():
        if not section.built:
            draw(tile, MINT, 2)
        elif section.hp:
            color = CORAL if section.locked else BRASS if section.gate else (172, 164, 149)
            draw(tile, color, 3 if section.lift else 0)
        else:
            draw(tile, (142, 97, 78), 2)
