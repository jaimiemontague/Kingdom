"""Shadows the sun throws from buildings and trees across the ground, the walls and each other.

The sun never moves and neither do buildings, so there is no need to redraw shadows every frame.
``SunMap`` keeps one depth picture of the area around the view as the sun sees it. It is drawn
again only when the view has moved on to ground it does not cover, or when something that
casts a shadow has been built, felled or uncovered.

Every shader that includes ``SUNLIT_GLSL`` can ask ``sunlit(worldPosition, facing)``.
Before the first picture exists the answer is always "yes".
"""
from __future__ import annotations

from math import ceil, floor
import os

from game.graphics.env_grade import SUN_DIR_WORLD

SUN_BIT = 1 << 20           # camera mask bit: only shadow casters show it
SIZE = 4096
_STEP = 8.0                 # world units; the picture moves in whole steps so shadow edges never crawl
_DEEP = 90.0                # how far above and below the ground the sun's camera sees

SUNLIT_GLSL = """
uniform sampler2DShadow sunMap;
uniform mat4 sunView;               // world to picture, 0..1
uniform vec4 sunSoft;               // edge softness (picture units), depth slack, world size of one texel

float sunlit(vec3 p, float facing) {
    vec3 s = (sunView * vec4(p + vec3%r * sunSoft.z * 1.5, 1.0)).xyz;
    vec2 rim = min(s.xy, 1.0 - s.xy);
    float inside = clamp(min(rim.x, rim.y) * 24.0, 0.0, 1.0);
    if (inside <= 0.0 || s.z >= 1.0) return 1.0;
    s.z -= sunSoft.y * (1.0 + 2.5 * (1.0 - facing));
    float turn = 6.2832 * fract(52.9829189 * fract(dot(floor(gl_FragCoord.xy), vec2(0.06711056, 0.00583715))));
    float sum = 0.0;
    for (int i = 0; i < 8; i++) {
        float a = turn + float(i) * 2.39996, r = sqrt((float(i) + 0.5) / 8.0) * sunSoft.x;
        sum += texture(sunMap, vec3(s.xy + r * vec2(cos(a), sin(a)), s.z));
    }
    return mix(1.0, sum / 8.0, inside);
}
""" % (SUN_DIR_WORLD,)


def sun_shadows_env_enabled() -> bool:
    """On by default. ``KINGDOM_SUN_SHADOWS=0`` turns the shadows off."""
    return os.environ.get("KINGDOM_SUN_SHADOWS", "1").strip().lower() not in ("0", "false", "no", "off")


def bind_no_shadows(root) -> None:
    """Give shaders under ``root`` a valid, empty shadow picture."""
    from panda3d.core import LMatrix4f, LVecBase4f, SamplerState, Texture

    tex = Texture("no shadows")
    tex.setup_2d_texture(1, 1, Texture.T_float, Texture.F_depth_component)
    tex.set_clear_color((1, 1, 1, 1))
    tex.clear_image()
    tex.set_minfilter(SamplerState.FT_shadow)
    tex.set_magfilter(SamplerState.FT_shadow)
    root.set_shader_input("sunMap", tex)
    root.set_shader_input("sunView", LMatrix4f(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 9, 9, 9, 1))
    root.set_shader_input("sunSoft", LVecBase4f(0, 0, 0, 0))


def cast_shadow(node, *, instanced: bool = False) -> None:
    """Let ``node`` (World Forge geometry) throw a shadow."""
    from panda3d.core import BitMask32

    node.show_through(BitMask32(SUN_BIT))
    node.set_tag("sun", "forest" if instanced else "solid")


_changes = 0


def shadows_changed() -> None:
    """Call when anything that throws a shadow appears, goes, moves or comes into view."""
    global _changes
    _changes += 1


class SunMap:
    def __init__(self, base, root, size: int = SIZE):
        from panda3d.core import (BitMask32, Camera, ColorWriteAttrib, FrameBufferProperties, GraphicsOutput, GraphicsPipe,
                                  OrthographicLens, RenderState, SamplerState, ShaderAttrib, Texture, WindowProperties)

        from game.graphics.world_model_shader import world_shader

        self.root = root
        self.size = size
        self.covers = None          # (step x, step z, radius) of the picture we have
        self.drawn = 0
        self._seen = -1
        self.texture = Texture("sun map")
        self.texture.set_format(Texture.F_depth_component24)
        self.texture.set_minfilter(SamplerState.FT_shadow)
        self.texture.set_magfilter(SamplerState.FT_shadow)
        self.texture.set_wrap_u(SamplerState.WM_clamp)
        self.texture.set_wrap_v(SamplerState.WM_clamp)
        fb = FrameBufferProperties()
        fb.set_depth_bits(24)
        self.buffer = base.graphicsEngine.make_output(
            base.pipe, "sun map", -200, fb, WindowProperties.size(size, size),
            GraphicsPipe.BF_refuse_window | GraphicsPipe.BF_fb_props_optional, base.win.get_gsg(), base.win)
        if self.buffer is None:
            raise RuntimeError("no off-screen buffer for the sun map")
        self.buffer.add_render_texture(self.texture, GraphicsOutput.RTM_bind_or_copy, GraphicsOutput.RTP_depth)
        self.buffer.set_clear_color_active(False)
        self.buffer.set_clear_depth_active(True)
        self.buffer.set_active(False)
        self.lens = OrthographicLens()
        cam = Camera("sun", self.lens)
        cam.set_scene(root)
        cam.set_camera_mask(BitMask32(SUN_BIT))
        cam.set_initial_state(RenderState.make(ColorWriteAttrib.make(ColorWriteAttrib.C_off), 1000))
        cam.set_tag_state_key("sun")
        cam.set_tag_state("solid", RenderState.make(ShaderAttrib.make(world_shader(shadow=True), 1000), 1000))
        cam.set_tag_state("forest", RenderState.make(ShaderAttrib.make(world_shader(shadow=True, instanced=True), 1000), 1000))
        self.camera = root.attach_new_node(cam)
        region = self.buffer.make_display_region()
        region.set_camera(self.camera)
        region.set_sort(0)
        root.hide(BitMask32(SUN_BIT))
        eye = base.camNode                      # the player must not see what only the sun should
        eye.set_camera_mask(eye.get_camera_mask() & ~BitMask32(SUN_BIT))

    def destroy(self, base) -> None:
        base.graphicsEngine.remove_window(self.buffer)
        self.camera.remove_node()
        bind_no_shadows(self.root)

    def view(self, x: float, y: float, z: float, radius: float) -> tuple[float, float, float] | None:
        """Call once a frame: make sure ground within ``radius`` of (x, z) is covered.

        Returns (x, z, reach) in the frames where the picture is being drawn again, else None."""
        self.buffer.set_active(False)
        reach = 2.0 ** (ceil(2 * _log2(max(12.0, radius) * 1.25)) / 2)      # steps of 1.4x: zooming rarely changes it
        have = self.covers
        if have and self._seen == _changes and reach == have[2] and max(abs(x - have[0]), abs(z - have[1])) <= reach - radius:
            return None
        cx, cz = (floor(v / _STEP + .5) * _STEP for v in (x, z))
        self._aim(cx, y, cz, reach)
        self.covers = (cx, cz, reach)
        self._seen = _changes
        self.drawn += 1
        return self.covers

    def _aim(self, x, y, z, reach) -> None:
        from panda3d.core import LMatrix4f, LVecBase4f

        sx, sy, sz = SUN_DIR_WORLD
        self.camera.set_pos(x + sx * _DEEP, y + sy * _DEEP, z + sz * _DEEP)
        self.camera.look_at(x, y, z)
        self.lens.set_film_size(2 * reach, 2 * reach)
        self.lens.set_near_far(1.0, 2 * _DEEP + 2 * reach)
        half = LMatrix4f(.5, 0, 0, 0, 0, .5, 0, 0, 0, 0, .5, 0, .5, .5, .5, 1)
        self.root.set_shader_input("sunView", self.root.get_mat(self.camera) * self.lens.get_projection_mat() * half)
        texel = 2 * reach / self.size
        soft = max(1.6 * texel, .035) / (2 * reach)
        self.root.set_shader_input("sunSoft", LVecBase4f(soft, 1.2 * texel / (2 * _DEEP + 2 * reach), texel, 0))
        self.root.set_shader_input("sunMap", self.texture)
        self.buffer.set_active(True)        # draws in the next frame; ``view`` puts it back to sleep


def _log2(v):
    from math import log2

    return log2(v)
