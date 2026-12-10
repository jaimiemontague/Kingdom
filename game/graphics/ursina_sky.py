"""WK158 W6 — gradient sky card (KINGDOM_ENV_SKY, default on).

A single camera-parented quad with a 1x128 vertical gradient texture
(zenith -> horizon), drawn in the ``background`` bin with depth test/write
off, so the world renders over it and the map edge fades into the same
horizon color the terrain fog uses (``u_horizonColor``, zone-fog lerped).

Per-frame cost: one full-screen textured quad (~0.1-0.3 ms fill on the iGPU,
no CPU work). The gradient texture regenerates ONLY when the zone-fog color
moves by more than 1/255 on any channel (zone transitions — a few times a
session; 128px upload).

KINGDOM_ENV_SKY=0 keeps the legacy flat clear color and creates nothing.
"""
from __future__ import annotations

from game.graphics import env_grade

_GRADIENT_H = 128


def _gradient_image(horizon_rgb: tuple[float, float, float]):
    from PIL import Image

    zr, zg, zb = env_grade.SKY_ZENITH_RGB
    hr, hg, hb = horizon_rgb
    img = Image.new("RGBA", (2, _GRADIENT_H))
    px = img.load()
    for y in range(_GRADIENT_H):
        t = y / float(_GRADIENT_H - 1)  # 0 = top (zenith) -> 1 = bottom (horizon)
        # ease toward the horizon so the band sits low, like real haze
        tt = t * t
        r = int(255 * ((1.0 - tt) * zr + tt * hr))
        g = int(255 * ((1.0 - tt) * zg + tt * hg))
        b = int(255 * ((1.0 - tt) * zb + tt * hb))
        for x in range(2):
            px[x, y] = (r, g, b, 255)
    return img


def create_sky_card():
    """Create the camera-parented gradient card. Returns the Entity or None."""
    if not env_grade.ENV_SKY_ON:
        return None
    try:
        from ursina import Entity, camera
        from ursina.shaders import unlit_shader

        from game.graphics.ursina_scene_ignore import mark_scene_ignore

        ent = Entity(
            parent=camera,
            model="quad",
            z=100.0,
            # Covers the widest lens the camera rig uses (fov <= 95 at aspect
            # <= 2.4): 2 * 100 * tan(47.5 deg) * 2.4 ~= 523 -> 600 w/ margin.
            scale=(600.0, 600.0, 1.0),
            shader=unlit_shader,
            collision=False,
            add_to_scene_entities=False,
        )
        ent.set_bin("background", 0)
        ent.set_depth_test(False)
        ent.set_depth_write(False)
        try:
            ent.hide(0b0001)  # match other renderer-managed overlay quads
        except Exception:
            pass
        mark_scene_ignore(ent)
        update_sky_card(
            ent, env_grade.display_horizon_rgb(*env_grade.LEGACY_SKY_RGB), force=True
        )
        return ent
    except Exception:
        return None


def update_sky_card(ent, horizon_rgb, force: bool = False) -> None:
    """Retexture the card when the horizon color perceptibly changes."""
    if ent is None:
        return
    try:
        rgb = (float(horizon_rgb[0]), float(horizon_rgb[1]), float(horizon_rgb[2]))
        last = getattr(ent, "_ks_sky_horizon", None)
        if not force and last is not None and all(
            abs(a - b) <= (1.0 / 255.0) for a, b in zip(rgb, last)
        ):
            return
        from ursina import Texture

        tex = Texture(_gradient_image(rgb))
        try:
            tex.filtering = True
        except Exception:
            pass
        ent.texture = tex
        ent._ks_sky_horizon = rgb
    except Exception:
        pass
