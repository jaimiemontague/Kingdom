"""Shared presentation-only sprite pivot measured once per art kind.

A cell's opaque foot row, rather than its transparent canvas bottom, rests at
its ground point. Stable idle/walk metadata prevents animation-dependent bob.
"""
from functools import lru_cache
import os
from statistics import median

# Temporary A/B override; evaluated once and never affects sim coordinates.
FEET_ANCHOR_ENABLED = os.environ.get('KINGDOM_UNIT_FEET_ANCHOR', '1') != '0'

@lru_cache(maxsize=128)
def foot_fraction(unit_type: str, class_key: str) -> float:
    import config
    from game.graphics.hero_sprites import HeroSpriteLibrary
    from game.graphics.enemy_sprites import EnemySpriteLibrary
    from game.graphics.worker_sprites import WorkerSpriteLibrary
    import pygame
    library = {'hero': HeroSpriteLibrary, 'enemy': EnemySpriteLibrary}.get(unit_type, WorkerSpriteLibrary)
    clips = library.clips_for(class_key, size=int(config.UNIT_SPRITE_PIXELS))
    rows=[]
    for name in ('idle','walk'):
        clip=clips.get(name)
        for surface in getattr(clip,'frames',()):
            mask=pygame.mask.from_surface(surface, threshold=199)
            rects=mask.get_bounding_rects()
            if rects:
                rows.append(max(r.bottom for r in rects)/surface.get_height()-.5)
    return float(median(rows)) if rows else .5


def anchored_center(center, height: float, unit_type: str, class_key: str, *, up=None):
    """Adjust historical terrain+half-height center; no live/entity mutation."""
    if not FEET_ANCHOR_ENABLED:
        return tuple(center)
    if up is None:
        from ursina import camera
        up=camera.up
    lift=height*foot_fraction(unit_type,class_key)
    return (center[0]+float(up[0])*lift,
            center[1]-height*.5+float(up[1])*lift+.025,
            center[2]+float(up[2])*lift)


def depth_foot_fraction(unit_type: str, class_key: str) -> float:
    """The anchored local foot, or negative to retain historical billboard depth."""
    return foot_fraction(unit_type, class_key) if FEET_ANCHOR_ENABLED else -1.0
