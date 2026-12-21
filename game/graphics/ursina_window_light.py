"""Warm glass and reflected light for occupied Hearthwood buildings.

The town meshes have one material. Their window panes and lantern glass
share a paint swatch, distinct from the brass trim. Bake a small, shared
model-space light field from that paint so even curved towers catch spill
without adding point lights, extra draws or per-frame geometry changes.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from panda3d.core import GeomVertexFormat, Shader, Texture, Vec3

from game.graphics import env_grade
from game.graphics.inside_building_presentation import ENTRY_FADE_MS, MAX_TRACKED_HEROES


def occupied_buildings(snapshot) -> set[str]:
    """Use actual visits, including overflow visitors missing from a full roster."""
    occupied = {
        h.inside_building_id for h in getattr(snapshot, "hero_dtos", ())[:MAX_TRACKED_HEROES]
        if h.is_alive and h.is_inside_building and h.inside_building_id and h.layer == 0
    }
    if any(p.is_alive and p.is_inside_castle for p in getattr(snapshot, "peasant_dtos", ())):
        for b in snapshot.building_dtos:
            if b.building_type == "castle":
                occupied.add(b.entity_id)
                break
    return occupied


_GLASS = (255, 190, 71)
_BRASS = (255, 188, 79)
_AWNINGS = {"buildings/marketplace.glb", "buildings/trading_post.glb", "buildings/food_stand.glb"}
_CAP_LOW, _CAP_HIGH = 1.2, 1.7
_SIZE = 40
_PITCH = 0.24
_FIELDS = {}


def _light_field(model, awning):
    mesh = model.find("**/+GeomNode")
    if mesh.is_empty():
        return None
    data = mesh.node().get_geom(0).get_vertex_data().convert_to(GeomVertexFormat.get_v3c4())
    vertices = np.frombuffer(data.get_array(0), dtype=[("pos", "3f"), ("rgba", "4u1")])
    rgb = vertices["rgba"][:, :3]
    sources = np.all(rgb == _GLASS, axis=1)
    if awning:
        # The two brass caps at the canopy edge stand in for shop lanterns.
        # Exclude the hardware on the doors below and the flagpoles above.
        height = vertices["pos"] @ np.asarray(Vec3.up(), dtype=np.float32)
        sources |= np.all(rgb == _BRASS, axis=1) & (height > _CAP_LOW) & (height < _CAP_HIGH)
    points = vertices["pos"][sources]
    if not len(points):
        return None

    center = (points.min(axis=0) + points.max(axis=0)) * 0.5
    cells = np.floor((points - center) / _PITCH + _SIZE / 2).astype(int)
    # Max blending keeps a many-sided arch as bright as a simple pane.
    field = np.zeros((_SIZE,) * 3, dtype=np.uint8)
    z, y, x = np.ogrid[-5:6, -5:6, -5:6]
    glow = (255 * np.exp(-(x*x + y*y + z*z) / 4.0)).astype(np.uint8)
    for i, j, k in np.unique(cells.clip(5, _SIZE - 6), axis=0):
        region = field[k-5:k+6, j-5:j+6, i-5:i+6]
        np.maximum(region, glow, out=region)

    tex = Texture("window spill")
    tex.setup_3d_texture(_SIZE, _SIZE, _SIZE, Texture.T_unsigned_byte, Texture.F_red)
    tex.set_ram_image(field.tobytes())
    tex.set_minfilter(Texture.FT_linear)
    tex.set_magfilter(Texture.FT_linear)
    tex.set_wrap_u(Texture.WM_clamp)
    tex.set_wrap_v(Texture.WM_clamp)
    tex.set_wrap_w(Texture.WM_clamp)
    return tex, tuple(map(float, center))


def window_field(model, rel):
    if rel not in _FIELDS:
        _FIELDS[rel] = _light_field(model, rel in _AWNINGS)
    return _FIELDS[rel]


def prepare_windows(root, piece, rel):
    field = window_field(piece.model, rel)
    if field is None:
        return
    tex, center = field
    piece.set_shader_input("windowSpill", tex)
    piece.set_shader_input("windowCenter", center)
    piece.set_shader_input("awningUp", Vec3.up() if rel in _AWNINGS else Vec3(0))
    root._ks_window_piece = piece
    root._ks_window_level = None
    root._ks_window_fade = None


def sync_windows(root, building, occupied, now_ms, *, snap=False):
    piece = getattr(root, "_ks_window_piece", None)
    if piece is None:
        return
    visible = building.tile_visible and building.is_constructed and building.hp > 0
    target = float(building.entity_id in occupied) if visible else None
    previous = root._ks_window_level
    if previous == target:
        if root._ks_window_fade is not None:
            root._ks_window_fade = None
        return
    # Never replay an unseen visit when the view returns, even on pause.
    # Only actual arrivals and departures use the hero's entry fade clock.
    level = target
    if previous is not None and visible and not snap:
        fade = root._ks_window_fade
        if fade is None or fade[0] != target:
            fade = root._ks_window_fade = (target, now_ms, previous)
        elapsed = now_ms - fade[1]
        if 0 <= elapsed < ENTRY_FADE_MS:
            level = fade[2] + (target - fade[2]) * (elapsed / ENTRY_FADE_MS)
            if level == previous:
                return
    if level == target:
        root._ks_window_fade = None
    # The child Entity is private to this instance. Leave the loader's
    # shared geometry, the temple plinth and world-space labels alone.
    if level:
        if not previous:
            piece.set_shader(_lit_shader(), 1)
        piece.set_shader_input("lampLevel", level)
    elif previous:
        piece.clear_shader()
    root._ks_window_level = level


@lru_cache(maxsize=1)
def _lit_shader():
    # Match the normal factor-lit material outside the pools of light.
    if env_grade.ENV_LIGHTING_ON:
        normal = "mat3(p3d_ModelMatrix)"
        sun, fill = env_grade.SUN_DIR_WORLD, env_grade.FILL_DIR_WORLD
    else:
        normal = "p3d_NormalMatrix"
        sun, fill = (0.4, 0.7, -0.5), (-0.3, 0.4, 0.6)
    return Shader.make(Shader.SL_GLSL, vertex=f"""
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix, p3d_ModelMatrix;
uniform mat3 p3d_NormalMatrix;
uniform vec3 windowCenter, awningUp;
in vec4 p3d_Vertex, p3d_Color;
in vec3 p3d_Normal;
out vec3 uvw, normal;
out vec4 paint;
out float glass;
void main() {{
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    normal = normalize({normal} * p3d_Normal);
    paint = p3d_Color;
    float height = dot(p3d_Vertex.xyz, awningUp);
    bool lamp = height > {_CAP_LOW} && height < {_CAP_HIGH} && distance(paint.rgb, vec3{_BRASS} / 255.0) < 0.01;
    glass = float(lamp || distance(paint.rgb, vec3{_GLASS} / 255.0) < 0.01);
    uvw = (p3d_Vertex.xyz - windowCenter) / {_SIZE * _PITCH} + 0.5;
}}
""", fragment=f"""
#version 150
uniform vec4 p3d_ColorScale;
uniform sampler3D windowSpill;
uniform float lampLevel;
in vec3 uvw, normal;
in vec4 paint;
in float glass;
out vec4 fragColor;
void main() {{
    vec3 n = normalize(normal);
    float key = max(dot(n, normalize(vec3{sun})), 0.0);
    float fill = max(dot(n, normalize(vec3{fill})), 0.0);
    vec4 base = paint * p3d_ColorScale;
    vec3 wall = base.rgb * (0.38 + 0.48 * key + 0.18 * fill);
    float spill = texture(windowSpill, uvw).r;
    vec3 reflected = vec3(0.32, 0.155, 0.037) * spill * (0.5 + base.rgb);
    vec3 pane = vec3(1.0, 0.81, 0.32) + spill * vec3(0.0, 0.12, 0.23);
    fragColor = vec4(mix(wall, mix(wall + reflected, pane, glass), lampLevel), base.a);
}}
""")
