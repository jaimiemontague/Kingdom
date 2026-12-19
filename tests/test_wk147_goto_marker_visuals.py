from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from config import GOTO_FLAG_COST
from game.graphics import ursina_misc_props_sync
from game.graphics.renderers.bounty_renderer import BountyRenderer


@pytest.fixture()
def pygame_surface():
    pygame.init()
    pygame.font.init()
    surface = pygame.Surface((180, 120), pygame.SRCALPHA)
    yield surface
    pygame.quit()


def _bounty(*, bounty_id: int, bounty_type: str, x: float = 50.0, y: float = 80.0):
    return SimpleNamespace(
        bounty_id=bounty_id,
        bounty_type=bounty_type,
        x=x,
        y=y,
        reward=75,
        claimed=False,
        responders=0,
        attractiveness_tier="low",
    )


def test_pygame_normal_bounty_marker_keeps_gold_triangle(pygame_surface) -> None:
    renderer = BountyRenderer()

    renderer.render_bounty(pygame_surface, _bounty(bounty_id=1, bounty_type="explore"))

    assert pygame_surface.get_at((60, 55))[:3] == (255, 215, 0)


def test_pygame_goto_bounty_marker_uses_cyan_split_tail(pygame_surface) -> None:
    renderer = BountyRenderer()

    renderer.render_bounty(pygame_surface, _bounty(bounty_id=2, bounty_type="goto"))

    assert pygame_surface.get_at((55, 56))[:3] == (34, 235, 204)


def test_ursina_goto_bounty_style_is_distinct_from_normal() -> None:
    base_scale = (0.18, 0.12, 0.01)

    normal = ursina_misc_props_sync._bounty_marker_style(
        _bounty(bounty_id=3, bounty_type="explore"),
        75,
        base_scale,
    )
    goto = ursina_misc_props_sync._bounty_marker_style(
        _bounty(bounty_id=4, bounty_type="goto"),
        GOTO_FLAG_COST,
        base_scale,
    )

    assert normal[0] == ("normal", 75)
    assert normal[1] == "$75"
    assert normal[4] == base_scale
    # wk173 G2: text scale is now a local Ursina Text.scale (was world_scale 0.15,
    # which rendered the "$reward" label ~1/60 the size of a hero name - invisible).
    assert normal[6] == ursina_misc_props_sync._BOUNTY_TEXT_SCALE
    assert normal[6] >= 10.0
    assert goto[0] == ("goto",)
    assert goto[1] == "GO"
    assert goto[4] != base_scale
    assert goto[6] > normal[6]
