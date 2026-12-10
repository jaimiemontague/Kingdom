"""WK170d — unit sprite frames must never carry an opaque/tinted canvas.

Owner playtest: wolves/peasants grew a "full black background square" while
taking damage or dying. Root cause: the shipped CC0 placeholder ``hurt``/``dead``
PNGs had the damage tint baked over the WHOLE 32x32 canvas (alpha 55 / 110),
which clears the billboard shaders' ``alpha < 0.08`` discard and premultiplies to
a dark quad in the SRCALPHA unit atlas. Every unit frame — shipped PNG or
procedural fallback — must keep its empty canvas fully transparent.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPRITES = ROOT / "assets" / "sprites"
# instanced_unit_shader / sprite_unlit_shader discard texels with alpha < 0.08.
DISCARD_ALPHA_8BIT = int(0.08 * 255)


def _unit_frame_paths() -> list[Path]:
    out: list[Path] = []
    for group in ("heroes", "enemies", "workers"):
        base = SPRITES / group
        if base.is_dir():
            out.extend(sorted(base.glob("*/*/*.png")))
    return out


def test_unit_frame_inventory_is_nonempty():
    assert len(_unit_frame_paths()) > 100


@pytest.mark.parametrize(
    "path", _unit_frame_paths(), ids=lambda p: "/".join(p.parts[-3:])
)
def test_shipped_unit_frame_corners_are_transparent(path):
    from PIL import Image

    im = Image.open(path).convert("RGBA")
    w, h = im.size
    corners = [im.getpixel(xy) for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    assert all(c[3] <= DISCARD_ALPHA_8BIT for c in corners), (
        f"{path.relative_to(ROOT)} has a non-transparent canvas corner {corners} — "
        "a baked full-frame tint renders as a square behind the unit"
    )


@pytest.mark.parametrize("folder", [
    "enemies/wolf/hurt", "enemies/wolf/dead", "workers/peasant/hurt", "workers/peasant/dead",
])
def test_repaired_frames_keep_their_silhouette(folder):
    """The fix keys out ONLY the baked canvas; the tinted silhouette survives."""
    import numpy as np
    from PIL import Image

    for path in sorted((SPRITES / folder).glob("*.png")):
        a = np.asarray(Image.open(path).convert("RGBA"))
        alpha = a[..., 3]
        assert set(np.unique(alpha).tolist()) <= {0, 255}, path
        opaque = int((alpha == 255).sum())
        assert 100 < opaque < 0.4 * alpha.size, (path, opaque)


@pytest.mark.parametrize("hero_class", ["warrior", "paladin_without_art"])
def test_procedural_hero_hurt_fallback_tints_silhouette_only(hero_class):
    import pygame

    from game.graphics.hero_sprites import HeroSpriteLibrary, HeroSpriteSpec

    spec = HeroSpriteSpec(size=32)
    frames = HeroSpriteLibrary._procedural_frames(
        hero_class, "hurt", HeroSpriteLibrary._class_color(spec, hero_class), spec
    )
    assert frames
    for frame in frames:
        alpha = pygame.surfarray.array_alpha(frame)
        assert frame.get_at((0, 0)).a == frame.get_at((31, 31)).a == 0
        assert 0 < int((alpha > 0).sum()) < 32 * 32 // 2
        assert not frame.get_locked()


@pytest.mark.parametrize("unit", ["wolf", "goblin"])
@pytest.mark.parametrize("action", ["hurt", "dead"])
def test_loaded_enemy_damage_clips_have_transparent_canvas(unit, action):
    from game.graphics.enemy_sprites import EnemySpriteLibrary

    for frame in EnemySpriteLibrary.clips_for(unit, size=32)[action].frames:
        w, h = frame.get_size()
        for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
            assert frame.get_at(xy).a <= DISCARD_ALPHA_8BIT, (unit, action, xy)
