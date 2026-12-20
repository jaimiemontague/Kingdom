"""Health feedback and selected hero identity in the HUD."""
import pygame
import pytest

from game.graphics.interior_art import headshot
from game.ui.widgets import HPBar


@pytest.mark.parametrize("team", [(60, 210, 90), (230, 50, 50)])
def test_team_hp_fill_only_shrinks(team):
    bar = pygame.Surface((100, 8))
    colors = {"good": team, "warn": (240, 180, 30), "bad": (255, 0, 255)}
    for hp in (100, 40, 10):
        HPBar.render(bar, bar.get_rect(), hp, 100, colors)
        row = [bar.get_at((x, 4))[:3] for x in range(1, 99)]
        assert row[0] == team
        assert row.count(team) == min(hp - 1, len(row))
    HPBar.render(bar, bar.get_rect(), 10, 100, colors, progress=True)
    assert bar.get_at((2, 4))[:3] == colors["bad"]


def test_headshots_follow_selected_hero_in_hud():
    from game.entities.hero import Hero
    from game.ui.hud import HUD

    pygame.init()
    surface = pygame.Surface((1280, 800))
    hud = HUD(*surface.get_size())
    portraits = set()
    for role in ("warrior", "ranger", "rogue", "wizard", "cleric"):
        hero = Hero(10, 10, hero_class=role, hero_id=role, name="Long Name of the Silver Tower")
        hud.render(surface, dict(heroes=[hero], selected_hero=hero, hero_profiles_by_id={}, gold=10))
        face = headshot(role)
        assert face is headshot(role) and face.get_height() == face.get_width()
        header = surface.subsurface(hud._last_left_rect)
        pixels = pygame.image.tobytes(face, "RGB")
        # Locate the framed square within the top-left padding.
        assert any(pygame.image.tobytes(header.subsurface((x, y), face.get_size()), "RGB") == pixels
                   for y in range(18) for x in range(18)
                   if header.get_at((x, y)) == face.get_at((0, 0)))
        portraits.add(pixels)
    assert len(portraits) == 5
