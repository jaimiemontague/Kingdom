"""WK158 W6 stretch — merged lake water pass (KINGDOM_ENV_WATER, default on).

Replaces the per-tile flat unlit water quads with ONE merged mesh per map
(the worldgen carves a single lake; any number of disjoint WATER tiles still
lands in the same mesh/draw) and a small water shader:

* scrolling two-layer ripple from the shipped-but-unreferenced
  ``floor_ground_water.png`` (albedo modulation only — **no transparency /
  blend states**, so none of the WK128-class alpha pitfalls apply);
* depth tint from the heightmap delta below ``TERRAIN_WATER_LEVEL``
  (baked per-vertex at build — zero per-frame CPU);
* shore foam from a per-vertex shore mask (vertex adjacent to land), pulsed
  on the ripple clock;
* fog-of-war conformance by sampling the SAME fog texture the terrain
  shader uses (the bridge reuses one Texture object across revisions, so a
  single lazy bind tracks every fog update);
* exponential distance fog toward the shared ``u_horizonColor``.

WK170d (KINGDOM_ENV_SHORELINE, default on — see ``ursina_shoreline``): the
mesh gains a one-tile land ring, the surface lifts 0.015, and the fragment
discards outside a smooth per-fragment shore-coverage curve (still no blend
state) with coverage-driven shallows + lapping foam replacing the per-vertex
foam stripes. Knob off -> the WK158 shader text exactly.

The ripple clock is the shared presentation clock
(``ursina_units_anim.anim_clock_seconds`` — deterministic under captures,
freezes on pause/speed-0, never advances the sim). Per-frame cost: ONE float
``set_shader_input`` on one entity + the clock read (~microseconds); the
draw replaces N per-tile quads with 1 draw call (net win).

Zero worldgen change: reads ``world.tiles`` / heightmap ONLY. Legacy
per-tile quads return with KINGDOM_ENV_WATER=0.

Sampler names are custom (``water_texture``, ``fog_texture``) — never
``p3d_*`` (rule 11).
"""
from __future__ import annotations

import os

from game.graphics import env_grade

WATER_ENV_ON: bool = str(os.environ.get("KINGDOM_ENV_WATER", "1")).strip().lower() in (
    "1", "true", "yes", "on",
)

# Palette + motion constants (documented here; PM A/B via the knob).
WATER_DEEP_RGB = (0.13, 0.26, 0.48)
WATER_SHALLOW_RGB = (0.30, 0.54, 0.80)
WATER_FOAM_RGB = (0.85, 0.92, 0.96)
WATER_DEPTH_NORM = 2.0          # world units below surface that read as "deep"
WATER_UV_TILES_PER_REPEAT = 2.0  # match the ground albedo tiling density
WATER_SCROLL_A = (0.030, 0.021)  # uv/sec layer 1
WATER_SCROLL_B = (-0.017, 0.026)  # uv/sec layer 2
WATER_FOAM_PULSE_HZ = 0.35

_water_shader = None


def _shore_frag_parts() -> tuple[str, str]:
    """WK170d (KINGDOM_ENV_SHORELINE): smooth-coast cut-out + foam/shallows.

    Returns ``(declarations, body)``; the body replaces the legacy per-vertex
    foam. Empty strings when the shoreline pass is off (legacy shader text).
    """
    from game.graphics import ursina_shoreline as shore

    if not shore.shoreline_enabled():
        return "", ""
    cut = shore.SHORE_CUT
    band = shore.FOAM_BAND
    decl = "uniform sampler2D shore_field;\n"
    body = f"""
    // WK170d: one smooth coverage field (blurred WATER mask, bilinear) shapes the
    // coast: discard outside the curve (no blend state), lighter shallows and a
    // lapping foam line inside it. Replaces the per-vertex foam stripes.
    float cov = texture(shore_field, v_fog_uv).r;
    if (cov < {cut:.3f}) discard;
    float edge = 1.0 - smoothstep({cut:.3f}, {cut + band:.3f}, cov);
    col = mix(col, shallow * 1.16 + vec3(0.02, 0.05, 0.04), edge * 0.50);
    float lap = 0.5 + 0.5 * sin(6.2832 * ({WATER_FOAM_PULSE_HZ:.3f} * u_time) - cov * 38.0);
    float grain = 0.5 * (w1.r + w2.g);
    float line = smoothstep(0.55, 0.92, edge);
    float foam = clamp(line * (0.60 + 0.40 * lap) + edge * lap * smoothstep(0.45, 0.70, grain) * 0.45, 0.0, 1.0) * 0.72;
    col = mix(col, vec3({WATER_FOAM_RGB[0]:.3f}, {WATER_FOAM_RGB[1]:.3f}, {WATER_FOAM_RGB[2]:.3f}), foam);
"""
    return decl, body


def _get_water_shader():
    global _water_shader
    if _water_shader is not None:
        return _water_shader
    from ursina.shader import Shader

    shore_decl, shore_body = _shore_frag_parts()
    if shore_body:
        foam_body = shore_body
    else:
        foam_body = f"""
    float pulse = 0.55 + 0.45 * sin(6.2832 * ({WATER_FOAM_PULSE_HZ:.3f} * u_time) + (v_tile_uv.x + v_tile_uv.y) * 6.2832);
    float foam = clamp(v_attr.r * pulse, 0.0, 1.0) * 0.5;
    col = mix(col, vec3({WATER_FOAM_RGB[0]:.3f}, {WATER_FOAM_RGB[1]:.3f}, {WATER_FOAM_RGB[2]:.3f}), foam);
"""

    fog_on = env_grade.ENV_FOG_ON
    fog_vert = (
        f"""
    vec3 viewPos = (p3d_ModelViewMatrix * p3d_Vertex).xyz;
    float fog_d = max(0.0, length(viewPos) - {env_grade.ENV_FOG_START:.2f});
    v_fog_factor = 1.0 - exp(-{env_grade.ENV_FOG_DENSITY:.6f} * fog_d);
"""
        if fog_on
        else ""
    )
    fog_vert_decl = "uniform mat4 p3d_ModelViewMatrix;\nout float v_fog_factor;\n" if fog_on else ""
    fog_frag_decl = "in float v_fog_factor;\nuniform vec3 u_horizonColor;\n" if fog_on else ""
    fog_frag_body = "    col = mix(col, u_horizonColor, v_fog_factor);\n" if fog_on else ""

    _water_shader = Shader(
        name="kingdom_water_shader",
        language=Shader.GLSL,
        vertex=f"""#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;   /* tile-space coords (tx, ty incl. corner frac) */
in vec4 p3d_Color;            /* r = shore mask, g = depth factor */
uniform vec2 u_mapTiles;
out vec2 v_tile_uv;
out vec2 v_fog_uv;
out vec4 v_attr;
{fog_vert_decl}
void main() {{
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    v_tile_uv = p3d_MultiTexCoord0;
    v_fog_uv = vec2(p3d_MultiTexCoord0.x / u_mapTiles.x, p3d_MultiTexCoord0.y / u_mapTiles.y);
    v_attr = p3d_Color;
{fog_vert}}}
""",
        fragment=f"""#version 140
uniform sampler2D water_texture;
uniform sampler2D fog_texture;
uniform float u_time;
in vec2 v_tile_uv;
in vec2 v_fog_uv;
in vec4 v_attr;
out vec4 fragColor;
{fog_frag_decl}{shore_decl}
void main() {{
    vec2 base_uv = v_tile_uv / {WATER_UV_TILES_PER_REPEAT:.3f};
    vec3 w1 = texture(water_texture, base_uv + vec2({WATER_SCROLL_A[0]:.4f}, {WATER_SCROLL_A[1]:.4f}) * u_time).rgb;
    vec3 w2 = texture(water_texture, base_uv * 1.7 + vec2({WATER_SCROLL_B[0]:.4f}, {WATER_SCROLL_B[1]:.4f}) * u_time).rgb;
    float ripple = 0.5 * (w1.b + w2.b);

    float depthf = clamp(v_attr.g, 0.0, 1.0);
    vec3 shallow = vec3({WATER_SHALLOW_RGB[0]:.3f}, {WATER_SHALLOW_RGB[1]:.3f}, {WATER_SHALLOW_RGB[2]:.3f});
    vec3 deep = vec3({WATER_DEEP_RGB[0]:.3f}, {WATER_DEEP_RGB[1]:.3f}, {WATER_DEEP_RGB[2]:.3f});
    vec3 col = mix(shallow, deep, depthf) * (0.80 + 0.40 * ripple);
{foam_body}
    vec4 fow = texture(fog_texture, v_fog_uv);
    col = mix(col, fow.rgb, fow.a);
{fog_frag_body}    fragColor = vec4(col, 1.0);
}}
""",
    )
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
        from ursina import Entity, Mesh, Vec2, color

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
        mark_scene_ignore(ent)
        ent.set_shader_input("u_mapTiles", Vec2(float(world.width), float(world.height)))
        ent.set_shader_input("u_time", 0.0)
        # water albedo: the shipped Kenney texture, finally referenced
        from game.graphics.ursina_terrain_splat import _load_ground_detail_texture

        wtex = _load_ground_detail_texture("floor_ground_water.png")
        if wtex is None:
            from PIL import Image
            from ursina import Texture

            wtex = Texture(Image.new("RGBA", (2, 2), (70, 120, 190, 255)))
        ent.set_shader_input("water_texture", wtex)
        # fog texture: bind a fully-revealed placeholder now; the real bridge
        # texture object binds lazily on the first update after the overlay
        # exists (the bridge mutates ONE Texture in place thereafter).
        from PIL import Image
        from ursina import Texture

        ent.set_shader_input("fog_texture", Texture(Image.new("RGBA", (2, 2), (0, 0, 0, 0))))
        ent._ks_water_fog_bound = False
        if _shore.shoreline_enabled():
            # The shader declares shore_field whenever the knob is on: always bind
            # something (full coverage == legacy footprint) so it never samples unbound.
            stex = _shore.upload_field_texture(shore_field) if shore_field is not None else None
            if stex is None:
                stex = Texture(Image.new("RGBA", (2, 2), (255, 0, 0, 255)))
            ent.set_shader_input("shore_field", stex)
        try:
            env_grade.apply_global_shader_inputs()
        except Exception:
            pass
        owner._r._water_entity = ent
        return ent
    except Exception:
        return None


def update_water(renderer) -> None:
    """Per-frame: advance the ripple clock + lazily bind the live fog texture.

    Cost: one clock read + one scalar shader input. Pause-consistent via the
    shared presentation clock.
    """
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
        if not getattr(ent, "_ks_water_fog_bound", False):
            from game.graphics.terrain_texture_bridge import TerrainTextureBridge
            from game.graphics.ursina_fog_overlay import FOG_TEX_BRIDGE_KEY

            ftex = TerrainTextureBridge._cache.get(FOG_TEX_BRIDGE_KEY)
            if ftex is not None:
                ent.set_shader_input("fog_texture", ftex)
                ent._ks_water_fog_bound = True
    except Exception:
        pass
