"""Terrain fragment shader with fog-of-war overlay (WK53 R3) + WK158 W6 pass.

Samples the grass albedo texture (tiled) and a fog-of-war texture (1px-per-tile,
bilinear filtered) in the same draw call. The fog texture is alpha-blended over
the terrain color, giving pixel-perfect fog conformance to the terrain surface
with zero additional geometry or z-fighting.

The fog texture UV (``v_fog_uv``) maps [0,1] across the entire map extent, while
the grass UV (``uvs``) tiles at the configured tiles_per_repeat rate.

WK158 W6 (Agent 09, env-gated — see game/graphics/env_grade.py for every knob
and constant):

* **Lambert** (KINGDOM_ENV_LIGHTING): the mesh's per-vertex normals (computed
  since WK53 but never consumed) drive a vertex-stage shade term against the
  one documented world sun. Normalized so FLAT ground (ny=1) keeps exactly
  today's brightness — only slopes change. Zero added fragment ALU beyond one
  multiply.
* **Distance fog** (KINGDOM_ENV_FOG): exponential fog factor from view-space
  depth, computed per-vertex, mixed toward ``u_horizonColor`` per-fragment.
  ``u_horizonColor`` is bound at Panda's render root (env_grade) so the
  zone-fog lerp retargets every consuming shader with one call.
* **World-edge fade** (KINGDOM_ENV_EDGE_FADE): the outer ~6 tiles of the map
  fade into the horizon color, killing the hard silhouette cut at zoom-out.
* **Surface splat** (KINGDOM_ENV_SPLAT): two 1px-per-tile RGBA textures
  (``surface_splat``: R=dirt weight, G=sand weight; ``surface_tint``:
  RGB=ground tint multiplier stored as value/2, A unused), sampled with the
  existing ``v_fog_uv``. Dirt/sand albedos are the shipped-but-unreferenced
  Kenney ground PNGs tiled with the same ``uvs`` as grass. Composed/uploaded
  by game/graphics/ursina_terrain_splat.py (numpy, build-time + rare
  building-placement refreshes — never per frame).

All W6 features are compile-time gated: with the knobs off the generated GLSL
is functionally identical to the WK53 shader (no extra samplers declared, no
extra ALU), so the legacy A/B capture is exact.

Sampler naming: custom samplers (``fog_texture``, ``surface_splat``,
``surface_tint``, ``dirt_texture``, ``sand_texture``) are deliberately NOT
``p3d_*`` names (reserved Panda auto-inputs — rule 11).
"""
from __future__ import annotations

from ursina.shader import Shader
from ursina.vec2 import Vec2

from game.graphics import env_grade

_LAMBERT = bool(env_grade.ENV_LIGHTING_ON)
_FOG = bool(env_grade.ENV_FOG_ON)
_EDGE = bool(env_grade.ENV_EDGE_FADE_ON)
_SPLAT = bool(env_grade.ENV_SPLAT_ON)

_SUN = env_grade.SUN_DIR_WORLD
_AMB = float(env_grade.TERRAIN_AMBIENT)
_DIF = float(env_grade.TERRAIN_DIFFUSE)
_FOG_DENSITY = float(env_grade.ENV_FOG_DENSITY)
_EDGE_W = float(env_grade.EDGE_FADE_UV)

_NEED_HORIZON = _FOG or _EDGE

# WK170d: wet-sand band above the smooth lake waterline (shore coverage in splat B).
try:
    from game.graphics import ursina_shoreline as _shoreline

    _WET = _SPLAT and bool(_shoreline.shoreline_enabled())
    _WET_START = float(_shoreline.WET_BAND_START)
    _WET_ISO = float(_shoreline.SHORE_ISO)
    _WET_DARKEN = float(_shoreline.WET_DARKEN)
except Exception:
    _WET = False

# ---------------------------------------------------------------------------
# Vertex shader
# ---------------------------------------------------------------------------
_vert_parts: list[str] = ["""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uvs;
out vec2 v_fog_uv;
uniform vec2 texture_scale;
uniform vec2 texture_offset;
uniform vec2 fog_uv_scale;
uniform vec2 fog_uv_offset;
in vec4 p3d_Color;
out vec4 vertex_color;
"""]
if _LAMBERT:
    _vert_parts.append("""
in vec3 p3d_Normal;
out float v_shade;
""")
if _FOG:
    _vert_parts.append("""
uniform mat4 p3d_ModelViewMatrix;
out float v_fog_factor;
""")
_vert_parts.append("""
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uvs = (p3d_MultiTexCoord0 * texture_scale) + texture_offset;
    v_fog_uv = p3d_MultiTexCoord0 * fog_uv_scale + fog_uv_offset;
    vertex_color = p3d_Color;
""")
if _SPLAT:
    # Only the grass sample uses vertex_color. Dirt and sand keep their own colors.
    r, g, b = env_grade.GRASS_BASE_TINT
    _vert_parts.append(f"    vertex_color.rgb *= vec3({r:.4f}, {g:.4f}, {b:.4f});\n")
if _LAMBERT:
    _vert_parts.append(
        f"""
    // WK158: one documented world sun (env_grade.SUN_DIR_WORLD); flat ground == 1.0.
    vec3 sunDir = vec3({_SUN[0]:.4f}, {_SUN[1]:.4f}, {_SUN[2]:.4f});
    float ndotl = max(dot(normalize(p3d_Normal), sunDir), 0.0);
    v_shade = {_AMB:.4f} + {_DIF:.4f} * ndotl;
"""
    )
if _FOG:
    _vert_parts.append(
        f"""
    // WK158: exponential distance fog from view-space depth (per-vertex exp),
    // starting beyond the gameplay camera range (env_grade.ENV_FOG_START) so
    // the top-down view stays crisp and only real distance hazes.
    vec3 viewPos = (p3d_ModelViewMatrix * p3d_Vertex).xyz;
    float fog_d = max(0.0, length(viewPos) - {env_grade.ENV_FOG_START:.2f});
    v_fog_factor = 1.0 - exp(-{_FOG_DENSITY:.6f} * fog_d);
"""
    )
_vert_parts.append("}\n")

# ---------------------------------------------------------------------------
# Fragment shader
# ---------------------------------------------------------------------------
_frag_parts: list[str] = ["""#version 140
uniform sampler2D p3d_Texture0;
uniform sampler2D fog_texture;
uniform vec4 p3d_ColorScale;
in vec2 uvs;
in vec2 v_fog_uv;
out vec4 fragColor;
in vec4 vertex_color;

uniform vec2 cave_entrance_0;
uniform vec2 cave_entrance_1;
uniform vec2 cave_entrance_2;
uniform vec2 cave_entrance_3;
uniform vec2 cave_entrance_4;
uniform vec2 cave_entrance_5;
uniform vec2 cave_entrance_6;
uniform vec2 cave_entrance_7;
uniform float cave_hole_radius;
uniform float cave_edge_width;
"""]
if _LAMBERT:
    _frag_parts.append("in float v_shade;\n")
if _FOG:
    _frag_parts.append("in float v_fog_factor;\n")
if _NEED_HORIZON:
    _frag_parts.append("uniform vec3 u_horizonColor;\n")
if _SPLAT:
    _frag_parts.append("""
uniform sampler2D surface_splat;
uniform sampler2D surface_tint;
uniform sampler2D dirt_texture;
uniform sampler2D sand_texture;
""")
_frag_parts.append("""
void main() {
    vec4 terrain = texture(p3d_Texture0, uvs) * p3d_ColorScale * vertex_color;
""")
if _SPLAT:
    _frag_parts.append("""
    // WK158: per-tile surface splat (dirt roads / worn ground / shoreline sand)
    // + zone tint breakup. Tint is stored as multiplier/2 (0.5 == neutral 1.0).
    vec4 spl = texture(surface_splat, v_fog_uv);
    vec3 alb = mix(terrain.rgb, texture(dirt_texture, uvs).rgb, spl.r);
    alb = mix(alb, texture(sand_texture, uvs).rgb, spl.g);
""")
    if _WET:
        _frag_parts.append(
            f"""
    // WK170d: damp sand darkens toward the smooth waterline (shore coverage in B).
    alb *= 1.0 - {_WET_DARKEN:.3f} * smoothstep({_WET_START:.3f}, {_WET_ISO:.3f}, spl.b);
"""
        )
    _frag_parts.append("""
    alb *= texture(surface_tint, v_fog_uv).rgb * 2.0;
    terrain.rgb = alb;
""")
if _LAMBERT:
    _frag_parts.append("""
    terrain.rgb *= v_shade;
""")
_frag_parts.append("""
    vec4 fog = texture(fog_texture, v_fog_uv);

    // WK58 W6 Fix 4.A (Agent 03): the cave-entrance discard / edge-fade math
    // is dead at runtime — ``update_cave_entrance_shader`` returns early
    // (terrain_fog_collab.py:1337+) and the default uniforms pin all 8
    // entrances at (99, 99) with cave_hole_radius=0. Wave-5 profile flagged
    // ~1.6M fragments/frame paying for 8 distance() calls + a min chain on
    // an integrated GPU. Wrap the whole block in a runtime guard so the GLSL
    // compiler can dead-code-eliminate it while ``cave_hole_radius == 0.0``
    // (the steady-state path). When the underground feature ships and pins
    // a non-zero radius, the original behaviour returns unchanged.
    float cave_edge = 1.0;
    if (cave_hole_radius > 0.0) {
        float d0 = distance(v_fog_uv, cave_entrance_0);
        float d1 = distance(v_fog_uv, cave_entrance_1);
        float d2 = distance(v_fog_uv, cave_entrance_2);
        float d3 = distance(v_fog_uv, cave_entrance_3);
        float d4 = distance(v_fog_uv, cave_entrance_4);
        float d5 = distance(v_fog_uv, cave_entrance_5);
        float d6 = distance(v_fog_uv, cave_entrance_6);
        float d7 = distance(v_fog_uv, cave_entrance_7);
        float min_d = min(min(min(d0, d1), min(d2, d3)), min(min(d4, d5), min(d6, d7)));

        if (min_d < cave_hole_radius) discard;

        if (cave_edge_width > 0.0 && min_d < cave_hole_radius + cave_edge_width) {
            cave_edge = (min_d - cave_hole_radius) / cave_edge_width;
        }
    }

    vec3 final_rgb = mix(terrain.rgb, fog.rgb, fog.a);
    final_rgb *= cave_edge;
""")
if _FOG:
    _frag_parts.append("""
    final_rgb = mix(final_rgb, u_horizonColor, v_fog_factor);
""")
if _EDGE:
    _frag_parts.append(
        f"""
    // WK158: world-edge fade - the outer map tiles dissolve into the horizon.
    float edge_d = min(min(v_fog_uv.x, 1.0 - v_fog_uv.x), min(v_fog_uv.y, 1.0 - v_fog_uv.y));
    float edge_f = 1.0 - smoothstep(0.0, {_EDGE_W:.5f}, edge_d);
    final_rgb = mix(final_rgb, u_horizonColor, edge_f);
"""
    )
_frag_parts.append("""
    fragColor = vec4(final_rgb, 1.0);
}
""")

TERRAIN_VERTEX_SRC = "".join(_vert_parts)
TERRAIN_FRAGMENT_SRC = "".join(_frag_parts)

terrain_fog_shader = Shader(
    name="terrain_fog_shader",
    language=Shader.GLSL,
    vertex=TERRAIN_VERTEX_SRC,
    fragment=TERRAIN_FRAGMENT_SRC,
    default_input={
        "texture_scale": Vec2(1, 1),
        "texture_offset": Vec2(0.0, 0.0),
        "fog_uv_scale": Vec2(1, 1),
        "fog_uv_offset": Vec2(0.0, 0.0),
        "cave_entrance_0": Vec2(99.0, 99.0),
        "cave_entrance_1": Vec2(99.0, 99.0),
        "cave_entrance_2": Vec2(99.0, 99.0),
        "cave_entrance_3": Vec2(99.0, 99.0),
        "cave_entrance_4": Vec2(99.0, 99.0),
        "cave_entrance_5": Vec2(99.0, 99.0),
        "cave_entrance_6": Vec2(99.0, 99.0),
        "cave_entrance_7": Vec2(99.0, 99.0),
        "cave_hole_radius": 0.0,
        "cave_edge_width": 0.0,
    },
)
