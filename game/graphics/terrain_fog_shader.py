"""The ground: turf, forest litter, trodden earth, roads, shingle and bare rock, in sun and shadow.

Each kind of ground is one layer of ``ground.png`` (painted by tools/world_forge/ground.py): its colour
in full sunlight, and its height. Heights decide who wins where two kinds meet, so grass grows in
from the edge of a road and stones stick out of the mud, instead of one picture fading into the other.

Where each kind lies comes from textures of one texel per tile (ursina_terrain_splat.py); the lookup
wanders a little, so no edge follows the tile grid. On top lie the sun's shadows (sun_shadow.py),
the fog of war (``sightMap``, bound for the whole scene) and the haze in the distance.
"""
from __future__ import annotations

from ursina.shader import Shader

from game.graphics import env_grade
from game.graphics.env_grade import SUN_DIR_WORLD, SUNNY_GLSL
from game.graphics.sun_shadow import SUNLIT_GLSL
from game.graphics.ursina_shoreline import SHORE_ISO, WET_BAND_START, WET_DARKEN

TILES_PER_REPEAT = 4.0
SHADE = 0.65                # how bright ground in full shadow is, next to ground in full sun
TURF, LITTER, EARTH, ROAD, SHINGLE, CRAG = range(6)

TERRAIN_VERTEX_SRC = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
out vec3 at;
out vec3 up;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    at = (p3d_ModelMatrix * p3d_Vertex).xyz;
    up = p3d_Normal;
}
"""

# Distance haze and the soft end of the world, shared with the water.
HAZE_GLSL = f"""
vec3 haze(vec3 col, vec3 at, vec2 map, vec3 eye) {{
    float far = max(0.0, distance(at, eye) - {env_grade.ENV_FOG_START:.2f});
    col = mix(col, u_horizonColor, {1.0 if env_grade.ENV_FOG_ON else 0.0} * (1.0 - exp(-{env_grade.ENV_FOG_DENSITY:.6f} * far)));
    vec2 rim = min(map, 1.0 - map);
    return mix(u_horizonColor, col, max({0.0 if env_grade.ENV_EDGE_FADE_ON else 1.0}, smoothstep(0.0, {env_grade.EDGE_FADE_UV:.5f}, min(rim.x, rim.y))));
}}
"""

TERRAIN_FRAGMENT_SRC = f"""#version 330
uniform sampler2DArray ground;
uniform sampler2D surface_splat;    // road, shingle, shore, forest litter
uniform sampler2D surface_rough;    // trodden earth, bare rock
uniform sampler2D surface_tint;     // half the colour the land is multiplied with
uniform sampler2D sightMap;
uniform vec2 sightScale;
uniform mat4 p3d_ViewMatrixInverse;
uniform vec3 u_horizonColor;
in vec3 at;
in vec3 up;
out vec4 fragColor;
{SUNLIT_GLSL}{HAZE_GLSL}{SUNNY_GLSL}
const vec3 SUN = vec3{SUN_DIR_WORLD};
//                         turf                     litter                   earth                    road                     shingle                  crag
const vec3 GLAD[6] = vec3[](vec3(1.25, 1.29, 1.11), vec3(1.30, 1.20, 1.04), vec3(1.18, 1.12, 1.03), vec3(1.20, 1.16, 1.08), vec3(1.10, 1.07, 1.00), vec3(1.20, 1.18, 1.13));

vec4 layer(int kind, vec2 p) {{ return texture(ground, vec3(p, float(kind))) * vec4(GLAD[kind], 1.0); }}

float speck(vec2 c) {{ return fract(sin(dot(c, vec2(127.1, 311.7))) * 43758.5453); }}

// Smooth, cloudy noise, 0 to 1.
float puff(vec2 p) {{
    vec2 c = floor(p), f = p - c;
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(speck(c), speck(c + vec2(1.0, 0.0)), f.x), mix(speck(c + vec2(0.0, 1.0)), speck(c + 1.0), f.x), f.y);
}}

// Lay one kind of ground over what is there: all of it at share 1, only its high parts at less.
void cover(inout vec4 land, vec4 top, float share) {{
    float s = share * 2.0 - 1.0;
    land = mix(land, top, smoothstep(-0.22, 0.22, s + (top.a - land.a) * 0.9 * (1.0 - abs(s))));
}}

// Cloud over unknown land drifts: thicker here than there.
float cloud(vec2 p) {{ return 0.88 + 0.26 * (puff(p * 0.11) * 0.5 + puff(p.yx * 0.27 + 7.0) * 0.3 + puff(p * 0.61 + 3.0) * 0.2); }}

void main() {{
    vec2 map = at.xz * sightScale;
    vec4 mist = texture(sightMap, map);
    vec3 eye = p3d_ViewMatrixInverse[3].xyz;
    if (mist.a > 0.995) {{                // nobody has been here: do not paint what cannot be seen
        fragColor = vec4(haze(mist.rgb * cloud(at.xz), at, map, eye), 1.0);
        return;
    }}
    vec2 p = at.xz / {TILES_PER_REPEAT:.1f};
    vec2 q = mat2(0.80, 0.60, -0.60, 0.80) * p * 0.83 + 0.37;       // turned and stretched: hides the repeat
    vec2 slow = vec2(layer({EARTH}, p * 0.113).a, layer({ROAD}, p.yx * 0.127).a) - 0.5;
    float patchy = layer({LITTER}, p * 0.031 + 0.21).a * 0.6 + layer({TURF}, q * 0.057).a * 0.4;
    float swap = smoothstep(0.38, 0.62, layer({SHINGLE}, p * 0.071).a + slow.x * 0.4);

    vec2 here = map + slow * 1.5 * abs(sightScale);
    vec4 what = texture(surface_splat, here);
    vec4 rough = texture(surface_rough, here);
    vec3 N = normalize(up);

    vec4 land = mix(layer({TURF}, p), layer({TURF}, q), swap);
    // Lush here, thin and dry there.
    float dry = smoothstep(0.42, 0.68, patchy);
    land.rgb *= mix(vec3(1.12, 1.08, 1.10), vec3(1.34, 1.16, 1.02), dry);
    cover(land, mix(layer({LITTER}, p), layer({LITTER}, q), swap), what.a);
    cover(land, layer({EARTH}, q), max(rough.r, dry * dry * 0.34));
    float steep = smoothstep(0.84, 0.66, N.y + slow.y * 0.10);
    vec4 crag = mix(layer({CRAG}, p), layer({CRAG}, q), swap);
    if (N.y < 0.9) {{                    // cliffs are painted from the side, or the picture would smear
        vec3 face = normalize(cross(dFdx(at), dFdy(at)) + 1e-9);        // N is rounded over, the real face is steeper
        vec3 w = pow(abs(N) * 0.35 + abs(face) * 0.65, vec3(5.0));
        vec2 side = vec2(0.0, 0.31);
        crag = (crag * w.y + layer({CRAG}, at.zy * 0.42 + side) * w.x + layer({CRAG}, at.xy * 0.42 + side.yx) * w.z) / (w.x + w.y + w.z);
    }}
    cover(land, crag, max(rough.g, steep));
    cover(land, layer({SHINGLE}, p), what.g);
    // A road is mud with stones trodden into it.
    cover(land, layer({EARTH}, p * 1.3) * vec4(0.92, 0.90, 0.88, 1.0), what.r * 1.15);
    cover(land, layer({ROAD}, p * 2.1), what.r * (0.70 + 0.55 * slow.x));

    vec3 col = sunny(land.rgb * texture(surface_tint, map).rgb * 2.0);
    col *= 1.0 - {WET_DARKEN * 1.5:.3f} * smoothstep({WET_BAND_START:.3f}, {SHORE_ISO:.3f}, texture(surface_splat, map).b);
    float key = max(dot(N, SUN), 0.0) / SUN.y;
    if (key > 0.0) key *= sunlit(at, 1.0);
    col = ease(col * (SKYLIGHT * {SHADE:.3f} * (0.7 + 0.3 * N.y) + SUNLIGHT * {1 - SHADE:.3f} * key));

    if (mist.a > 0.5) mist.rgb *= mix(1.0, cloud(at.xz), mist.a * 2.0 - 1.0);
    fragColor = vec4(haze(mix(col, mist.rgb, mist.a), at, map, eye), 1.0);
}}
"""

terrain_fog_shader = Shader(name="terrain_fog_shader", language=Shader.GLSL,
                            vertex=TERRAIN_VERTEX_SRC, fragment=TERRAIN_FRAGMENT_SRC, default_input={})
