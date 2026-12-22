"""The lake: murky, wind-ruffled water over a stony bed.

One mesh over all WATER tiles plus a ring of the land beside them. The shader cuts the shore along a
smooth curve (ursina_shoreline.py) and never blends with what is behind: it draws the lake bed itself,
bent by the ripples, and lets it sink into the dark with depth. The sky lies on the flat parts, the
sun glitters on the slopes, trees and walls throw their shadow, and a thin line of foam laps the stones.

``u_time`` is the shared presentation clock: ripples stop when the game is paused.
"""
from __future__ import annotations

import os

from game.graphics import env_grade
from game.graphics.env_grade import SUN_DIR_WORLD, SUNNY_GLSL
from game.graphics.sun_shadow import SUNLIT_GLSL

WATER_ENV_ON: bool = str(os.environ.get("KINGDOM_ENV_WATER", "1")).strip().lower() in (
    "1", "true", "yes", "on",
)

WATER_DEEP_RGB = (0.090, 0.230, 0.285)
WATER_MURK_RGB = (0.185, 0.340, 0.320)      # what the light has to get through
WATER_FOAM_RGB = (0.82, 0.86, 0.84)
WATER_DEPTH_NORM = 2.0          # world units below surface that read as "deep"

_water_shader = None

_VERTEX = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;     // tiles from the north-west corner
in vec4 p3d_Color;              // shore mask, depth
out vec3 at;
out vec2 tile;
out vec4 v_attr;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    at = p3d_Vertex.xyz;
    tile = p3d_MultiTexCoord0;
    v_attr = p3d_Color;
}
"""


def _fragment() -> str:
    from game.graphics import ursina_shoreline as shore
    from game.graphics.terrain_fog_shader import HAZE_GLSL, SHINGLE, TILES_PER_REPEAT, TURF

    smooth = shore.shoreline_enabled()
    cut = shore.SHORE_CUT
    return f"""#version 330
uniform sampler2DArray ground;
uniform sampler2DArray surfaces;
uniform sampler2D shore_field;
uniform sampler2D sightMap;
uniform vec2 sightScale;
uniform mat4 p3d_ViewMatrixInverse;
uniform vec3 u_horizonColor;
uniform float u_time;
in vec3 at;
in vec2 tile;
in vec4 v_attr;
out vec4 fragColor;
{SUNLIT_GLSL}{HAZE_GLSL}{SUNNY_GLSL}
const vec3 SUN = vec3{SUN_DIR_WORLD};

float hash(vec2 c) {{ return fract(sin(dot(c, vec2(127.1, 311.7))) * 43758.5453); }}

// Smooth noise: its slope along x and z.
vec2 ripple(vec2 p) {{
    vec2 c = floor(p), f = p - c;
    vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0), du = 30.0 * f * f * (f * (f - 2.0) + 1.0);
    float a = hash(c), b = hash(c + vec2(1.0, 0.0)), d = hash(c + vec2(0.0, 1.0)), e = hash(c + 1.0);
    return du * vec2(mix(b - a, e - d, u.y), mix(d - a, e - b, u.x));
}}

void main() {{
    vec2 map = at.xz * sightScale;
    float cov = {"texture(shore_field, map).r" if smooth else "1.0 - 0.5 * v_attr.r"};
    if (cov < {cut:.3f}) discard;
    float offshore = clamp((cov - {cut:.3f}) / {1 - cut:.3f}, 0.0, 1.0);
    float depth = offshore * (0.35 + 0.65 * clamp(v_attr.g, 0.0, 1.0));

    vec2 w = at.xz + 0.35 * ripple(at.xz * 0.7 + u_time * 0.11);        // bends the crests
    vec2 wave = ripple(w * vec2(0.55, 1.0) * 1.1 + vec2(0.32, 0.45) * u_time) * 0.42
              + ripple(w * vec2(1.0, 0.6) * 2.7 + vec2(-0.55, 0.62) * u_time) * 0.34
              + ripple(w * 6.3 + vec2(0.9, -1.1) * u_time) * 0.24
              + ripple(w * 13.0 + vec2(-1.7, -1.2) * u_time) * 0.12;
    wave *= 0.55 + 0.9 * smoothstep(-0.2, 0.5, ripple(at.xz * 0.09 + u_time * 0.03).x);        // gusts and calm
    wave *= 0.35 + 0.65 * smoothstep(0.0, 0.35, offshore);
    vec3 N = normalize(vec3(-wave.x * 0.26, 1.0, -wave.y * 0.26));
    vec3 eye = p3d_ViewMatrixInverse[3].xyz;
    vec3 V = normalize(eye - at);
    float lit = 0.45 + 0.55 * sunlit(at, 1.0);

    // The bed, seen through the water.
    vec2 b = (at.xz + wave * 0.16 - V.xz * depth * 0.5) / {TILES_PER_REPEAT:.1f};
    vec3 bed = texture(ground, vec3(b, {float(SHINGLE)})).rgb;
    float weed = smoothstep(0.55, 0.72, texture(ground, vec3(b * 0.21, {float(TURF)})).a) * smoothstep(0.10, 0.45, offshore);
    bed = sunny(mix(bed, vec3(0.105, 0.135, 0.060), weed * 0.75) * 0.80);
    vec3 through = exp(-depth * vec3(5.6, 4.0, 4.4));
    vec3 body = mix(vec3{WATER_MURK_RGB}, vec3{WATER_DEEP_RGB}, smoothstep(0.1, 0.8, depth));
    vec3 col = mix(body, bed, through) * lit;

    // Sky on top.
    vec3 R = reflect(-V, N);
    float fresnel = 0.025 + 0.975 * pow(1.0 - max(dot(V, N), 0.0), 5.0);
    vec3 sky = mix(vec3(0.82, 0.87, 0.88), vec3(0.46, 0.62, 0.76), smoothstep(0.1, 0.9, R.y));
    col = mix(col, sky, clamp(fresnel * 1.2 + 0.04, 0.0, 1.0) * (0.6 + 0.4 * lit));
    col += vec3(1.0, 0.94, 0.80) * pow(max(dot(R, SUN), 0.0), 90.0) * 0.45 * smoothstep(0.7, 1.0, lit);

    // Foam laps the stones.
    float froth = texture(surfaces, vec3(at.xz * 0.9 + wave * 0.05, 7.0)).z;
    float lap = 0.5 + 0.5 * sin(u_time * 1.3 - offshore * 26.0 + froth * 2.5);
    float foam = smoothstep(0.17, 0.0, offshore) * smoothstep(0.40, 0.72, froth * 0.65 + lap * 0.45);
    col = mix(col, vec3{WATER_FOAM_RGB} * lit, foam * 0.62);
    col *= 0.62 + 0.38 * smoothstep(0.0, 0.05, offshore);

    vec4 mist = texture(sightMap, map);
    col = mix(col, mist.rgb, mist.a);
    fragColor = vec4(haze(col, at, map, eye), 1.0);
}}
"""


def _get_water_shader():
    global _water_shader
    if _water_shader is None:
        from ursina.shader import Shader

        _water_shader = Shader(name="kingdom_water_shader", language=Shader.GLSL, vertex=_VERTEX, fragment=_fragment())
    return _water_shader


def water_env_enabled() -> bool:
    return WATER_ENV_ON


def collect_water_mesh_data(
    world, water_y: float, *, include_shore_ring: bool = False
) -> tuple[list, list, list, list] | None:
    """Pure geometry: (vertices, triangles, uvs, colors) for the merged mesh.

    UVs carry tile-space coords; vertex color r = shore mask, g = depth
    factor. Returns None when the map has no water.

    WK170d: ``include_shore_ring`` appends one quad per LAND tile touching water
    (8-neighbourhood) after the water tiles, so the smooth shoreline cut-out can
    round concave stair-step corners outward; the shader discards the rest.
    Depth always reads the UNCARVED heightmap (the shoreline bank carve must not
    retint the authored lake palette).
    """
    from game.world import TileType

    tw, th = int(world.width), int(world.height)
    tiles = world.tiles
    try:
        from game.graphics.terrain_height import get_raw_terrain_height as get_terrain_height
        from game.graphics.terrain_height import is_initialized

        heights_ok = is_initialized()
    except Exception:
        heights_ok = False

    def is_water(tx: int, ty: int) -> bool:
        if tx < 0 or ty < 0 or tx >= tw or ty >= th:
            return False
        return int(tiles[ty][tx]) == int(TileType.WATER)

    def is_shore_ring(tx: int, ty: int) -> bool:
        if is_water(tx, ty):
            return False
        return any(
            is_water(tx + dx, ty + dy)
            for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy
        )

    verts: list[tuple[float, float, float]] = []
    tris: list[int] = []
    uvs: list[tuple[float, float]] = []
    cols: list[tuple[float, float, float, float]] = []

    import config
    from game.graphics.ursina_coords import SCALE

    ts = int(config.TILE_SIZE)
    tile_w = float(ts) / SCALE

    def emit_tile(tx: int, ty: int) -> None:
        base = len(verts)
        for ci, (fx, fy) in enumerate(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            wx = (tx + fx) * tile_w
            wz = -(ty + fy) * tile_w
            verts.append((wx, water_y, wz))
            uvs.append((tx + fx, ty + fy))
            # shore: any of the 4 tiles sharing this corner is land
            cx, cy = tx + (1 if fx else -1), ty + (1 if fy else -1)
            shore = 0.0
            for qx, qy in ((tx, ty), (cx, ty), (tx, cy), (cx, cy)):
                if not is_water(qx, qy):
                    shore = 1.0
                    break
            depth = 0.5
            if heights_ok:
                try:
                    h = get_terrain_height(wx, wz)
                    depth = max(0.0, min(1.0, (water_y - h) / WATER_DEPTH_NORM))
                except Exception:
                    pass
            cols.append((shore, depth, 0.0, 1.0))
        # two triangles, same winding as the ground mesh
        tris.extend([base + 0, base + 1, base + 3])
        tris.extend([base + 1, base + 2, base + 3])

    water_tiles: list[tuple[int, int]] = []
    for ty in range(th):
        for tx in range(tw):
            if not is_water(tx, ty):
                continue
            water_tiles.append((tx, ty))
            emit_tile(tx, ty)

    if not water_tiles:
        return None
    if include_shore_ring:
        ring = {
            (tx + dx, ty + dy)
            for tx, ty in water_tiles
            for dy in (-1, 0, 1) for dx in (-1, 0, 1)
            if 0 <= tx + dx < tw and 0 <= ty + dy < th
        }
        for tx, ty in sorted(ring, key=lambda p: (p[1], p[0])):
            if is_shore_ring(tx, ty):
                emit_tile(tx, ty)
    return verts, tris, uvs, cols


def build_water(owner, world, water_y: float):
    """Create the merged water entity (or None). Called from build_3d_terrain."""
    # WK170d: smooth shoreline (KINGDOM_ENV_SHORELINE) — shore ring quads + a
    # slightly lifted surface so the water never z-fights the clamped lake bed.
    from game.graphics import ursina_shoreline as _shore

    shore_field = _shore.current_field() if _shore.shoreline_enabled() else None
    data = collect_water_mesh_data(world, water_y, include_shore_ring=shore_field is not None)
    if data is None:
        return None
    try:
        from panda3d.core import TransparencyAttrib
        from ursina import Entity, Mesh, color

        from game.graphics.ursina_scene_ignore import mark_scene_ignore

        verts, tris, uvs, cols = data
        if shore_field is not None:
            lift = float(_shore.SHORE_SURFACE_LIFT)
            verts = [(x, y + lift, z) for (x, y, z) in verts]
        mesh = Mesh(vertices=verts, triangles=tris, uvs=uvs, colors=cols, mode="triangle")
        ent = Entity(
            model=mesh,
            color=color.white,
            collision=False,
            double_sided=True,
            shader=_get_water_shader(),
            add_to_scene_entities=False,
        )
        ent.model.set_transparency(TransparencyAttrib.M_none, 1)
        mark_scene_ignore(ent)
        from game.graphics.ursina_terrain_splat import ground_texture
        from game.graphics.world_model_node import surface_texture

        ent.set_shader_input("u_time", 0.0)
        ent.set_shader_input("ground", ground_texture())
        ent.set_shader_input("surfaces", surface_texture())
        if shore_field is not None:
            ent.set_shader_input("shore_field", _shore.upload_field_texture(shore_field))
        owner._r._water_entity = ent
        return ent
    except Exception:
        return None


def update_water(renderer) -> None:
    """Per frame: advance the ripple clock (stops when the game is paused)."""
    ent = getattr(renderer, "_water_entity", None)
    if ent is None:
        return
    try:
        from game.graphics.ursina_units_anim import anim_clock_seconds

        t = anim_clock_seconds(
            int(getattr(renderer, "_frame_tick_id", 0) or 0),
            paused=bool(getattr(renderer, "_frame_paused", False)),
        )
        ent.set_shader_input("u_time", float(t % 3600.0))
    except Exception:
        pass
