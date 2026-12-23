"""One surface shader for every building, wall, tree, rock and prop from the World Forge.

Same idea and same light as the characters (``unit_model_shader``): flat paint plus a material
number becomes a used surface. Each material has its own tile of bumps, tone and wear, projected
from three sides. On top come weather marks at the size of the thing itself: rain runs down the
walls, mud splashed up from the ground, moss where it stays damp, silvered timber, rust.

Leaves, grass and straw are cards cut out of a sheet of painted sprays. They move in the wind and
let some sun through. Windows and lanterns glow when somebody is home (``lampLevel``), and the
light they throw on the wall around them is baked into the colour's alpha.

``sightMap`` is the fog of war, one texel per tile: what heroes cannot see now lies in mist, and
plants on ground nobody has seen are not drawn at all.
"""
from __future__ import annotations

from functools import lru_cache

from game.graphics import env_grade
from game.graphics.env_grade import FILL_DIR_WORLD, SUN_DIR_WORLD
from game.graphics.sun_shadow import SUNLIT_GLSL
from game.graphics.world_model_asset import GLASS, LEAF

_BODY = f"""
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec4 p3d_Color;
in vec2 p3d_MultiTexCoord0;
in vec4 surface;                    // material and flags, shelter, wear (leaves: sway), dirt
uniform float osg_FrameTime;

out vec4 paint;                     // colour, lamplight
out vec3 rest;                      // world-sized position on the model
out vec3 restNormal;
out vec3 at;
out vec2 leafUv;
out vec3 state;                     // shelter, wear, dirt
flat out mat3 toWorld;
flat out int material;
flat out float variety;             // 0..1, so no two houses weather alike
out float above;                    // height over the ground the thing stands on

vec3 wind(vec3 p, float sway) {{
    float t = osg_FrameTime;
    float gust = sin(p.x * 0.45 + p.z * 0.30 + t * 0.9) * 0.6 + sin(p.x * 1.7 - p.z * 1.3 + t * 2.3) * 0.4;
    float flutter = sin(dot(p, vec3(9.0, 13.0, 11.0)) + t * 6.0);
    return vec3(0.030, -0.008, 0.018) * sway * gust + vec3(0.006, 0.005, 0.006) * sway * flutter;
}}

vec4 place(vec3 origin, mat3 turn, float size) {{
    vec3 local = turn * p3d_Vertex.xyz;
    at = origin + local;
    material = int(surface.x + 0.5);
    state = surface.yzw / 255.0;
    if ((material & {LEAF}) != 0) at += wind(at, state.y);
    rest = p3d_Vertex.xyz * size;
    restNormal = p3d_Normal;
    toWorld = turn / size;
    paint = p3d_Color;
    leafUv = p3d_MultiTexCoord0;
    above = p3d_MultiTexCoord0.y * size;
    variety = fract(sin(dot(floor(origin.xz * 4.0), vec2(12.9898, 78.233))) * 43758.5453
                    + ((material & {LEAF}) == 0 ? p3d_MultiTexCoord0.x : 0.0));
    return vec4(at, 1.0);
}}
"""

# A building: an ordinary node in the scene.
VERTEX = f"""#version 330
uniform mat4 p3d_ModelMatrix;
uniform mat4 p3d_ViewProjectionMatrix;
{_BODY}
void main() {{
    mat3 turn = mat3(p3d_ModelMatrix);
    gl_Position = p3d_ViewProjectionMatrix * place(p3d_ModelMatrix[3].xyz, turn, length(turn[1]));
}}
"""

# A forest: one draw call, one texel per tree. Each is turned its own way.
INSTANCED_VERTEX = f"""#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform samplerBuffer instanceData;     // world position, scale
uniform sampler2D sightMap;
uniform vec2 sightScale;
{_BODY}
void main() {{
    vec4 tree = texelFetch(instanceData, gl_InstanceID);
    float a = 6.2832 * fract(sin(dot(tree.xz, vec2(41.31, 17.77))) * 9173.13);
    float c = cos(a) * tree.w, s = sin(a) * tree.w;
    gl_Position = p3d_ModelViewProjectionMatrix * place(tree.xyz, mat3(c, 0.0, s, 0.0, tree.w, 0.0, -s, 0.0, c), tree.w);
    if (textureLod(sightMap, tree.xz * sightScale, 0.0).a > 0.9) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}}
"""

_FOG = f"""
    float far = max(0.0, distance(at, eye) - {env_grade.ENV_FOG_START:.2f});
    float haze = 1.0 - exp(-{env_grade.ENV_FOG_DENSITY:.6f} * far);
    lit = mix(lit, u_horizonColor, haze * haze);
""" if env_grade.ENV_FOG_ON else ""

FRAGMENT = f"""#version 330
#extension GL_ARB_sample_shading : enable
uniform sampler2DArray surfaces;
uniform sampler2D foliage;
uniform mat4 p3d_ViewMatrixInverse;
uniform vec4 p3d_ColorScale;
uniform vec3 u_horizonColor;
uniform sampler2D sightMap;         // fog of war: its colour and how much it hides
uniform vec2 sightScale;
uniform float lampLevel;            // 0 dark, 1 somebody is home
uniform vec3 lampColor;
uniform float battered;             // 0 sound, 1 nearly down
in vec4 paint;
in vec3 rest;
in vec3 restNormal;
in vec3 at;
in vec2 leafUv;
in vec3 state;
flat in mat3 toWorld;
flat in int material;
flat in float variety;
in float above;
out vec4 fragColor;
{SUNLIT_GLSL}{env_grade.SUNNY_GLSL}
const vec3 SUN = vec3{SUN_DIR_WORLD};
const vec3 FILL = vec3{FILL_DIR_WORLD};
const float SPOILED = {env_grade.GRIME:.3f};
const float GRIME = 15.0;
const float EARTH = 13.0;

//                               plain cloth leather metal plaster straw wood  bone  stone clay  slate rock  bark  earth masonry
const float REPEAT[15] = float[]( 1.6,  4.6,  2.6,   1.9,  1.10,  1.9,  1.8,  2.4,  1.9,  2.3,  2.0,  0.62, 1.25, 1.10, 0.80);
const float RELIEF[15] = float[]( 0.20, 0.70, 0.80,  0.55, 0.70,  1.05, 0.95, 0.75, 1.00, 0.85, 0.95, 1.15, 1.20, 0.95, 1.10);
const float TONE[15]   = float[]( 0.30, 0.80, 1.00,  0.85, 1.00,  1.10, 1.05, 1.00, 1.05, 1.05, 1.05, 1.10, 1.00, 1.05, 1.00);
const float FILTH[15]  = float[]( 0.25, 0.90, 0.80,  0.70, 0.95,  0.55, 0.70, 0.90, 0.80, 0.75, 0.60, 0.60, 0.45, 0.30, 0.85);
const float RUNS[15]   = float[]( 0.00, 0.40, 0.00,  0.20, 1.00,  0.10, 0.45, 0.20, 0.70, 0.35, 0.40, 0.55, 0.15, 0.00, 0.85);
const float MOSS[15]   = float[]( 0.00, 0.00, 0.00,  0.00, 0.30,  0.75, 0.40, 0.25, 0.85, 0.75, 0.80, 1.00, 0.90, 0.60, 0.85);
// What each material looks like in good light: honey timber, golden thatch, warm stone, red tiles, blue slate.
const vec3 GLAD[15] = vec3[](vec3(1.02), vec3(1.07, 1.02, 0.99), vec3(1.10, 1.01, 0.92), vec3(1.04), vec3(1.38, 1.32, 1.18),
    vec3(1.20, 1.10, 0.90), vec3(1.30, 1.13, 0.93), vec3(1.05, 1.03, 0.98), vec3(1.12, 1.07, 0.97), vec3(1.17, 1.02, 0.92),
    vec3(0.96, 1.03, 1.12), vec3(1.06, 1.04, 0.99), vec3(1.12, 1.02, 0.90), vec3(1.14, 1.05, 0.90), vec3(1.12, 1.07, 0.97));

vec4 project(vec3 p, vec3 w, float layer, out vec3 lean) {{
    vec4 a = texture(surfaces, vec3(p.zy, layer));
    vec4 b = texture(surfaces, vec3(p.xz, layer));
    vec4 c = texture(surfaces, vec3(p.xy, layer));
    vec2 la = a.xy * 2.0 - 1.0, lb = b.xy * 2.0 - 1.0, lc = c.xy * 2.0 - 1.0;
    lean = w.x * vec3(0.0, la.y, la.x) + w.y * vec3(lb.x, 0.0, lb.y) + w.z * vec3(lc.x, lc.y, 0.0);
    return a * w.x + b * w.y + c * w.z;
}}

// Which way the grain runs: up, along Z, along X, or down a slope that faces X.
vec3 along(vec3 v, int axis) {{ return axis == 0 ? v : axis == 1 ? v.xzy : axis == 2 ? v.yxz : v.zxy; }}
vec3 back(vec3 v, int axis) {{ return axis == 3 ? v.yzx : along(v, axis); }}

void cover(float alpha) {{
#ifdef GL_ARB_sample_shading
    float grain = fract(52.9829189 * fract(dot(floor(gl_FragCoord.xy), vec2(0.06711056, 0.00583715))));
    int n = max(gl_NumSamples, 1);
    int filled = n == 1 ? int(alpha + 0.5) : int(alpha * float(n) + grain * 0.8);
    if (filled <= 0) discard;
    gl_SampleMask[0] = filled >= n ? -1 : (1 << filled) - 1;
#else
    if (alpha < 0.5) discard;
#endif
}}

void main() {{
    vec3 eye = p3d_ViewMatrixInverse[3].xyz;
    float shelter = state.x, dirt = state.z * 2.0 * SPOILED;
    vec3 lit;

    if ((material & {LEAF}) != 0) {{
        vec4 leaf = texture(foliage, leafUv);
        vec2 dx = dFdx(leafUv) * 2048.0, dy = dFdy(leafUv) * 2048.0;
        float blur = max(0.0, 0.5 * log2(max(dot(dx, dx), dot(dy, dy)) + 1e-6));
        float a = leaf.a * (1.0 + 0.24 * blur);             // small leaves shrink away in the mipmaps
        vec3 flat_ = cross(dFdx(at), dFdy(at));             // a card seen edge-on is only a streak: let it go
        a *= smoothstep(0.06, 0.26, abs(dot(normalize(flat_ + 1e-9), normalize(eye - at))));
        cover(clamp((a - 0.42) / max(fwidth(a), 0.02) + 0.5, 0.0, 1.0));
        vec3 N = normalize(toWorld * restNormal);
        vec3 col = sunny(paint.rgb * leaf.rgb * 2.0) * vec3(1.10, 1.18, 0.94);
        col *= 1.0 + (variety - 0.5) * vec3(0.20, 0.10, 0.06);
        col = mix(col, dot(col, vec3(0.35, 0.5, 0.15)) * vec3(0.62, 0.52, 0.42), battered * 0.7);     // singed
        float sun = dot(N, SUN);
        float open_ = sunlit(at + N * 0.05, 1.0) * (1.0 - 0.65 * shelter);
        float key = max(sun * 0.75 + 0.25, 0.0) * open_;
        lit = col * (SKYLIGHT * (0.45 + 0.14 * N.y + 0.16 * max(dot(N, FILL), 0.0)) + SUNLIGHT * 0.72 * key) * (1.0 - 0.38 * shelter);
        // Sun through the leaf, seen from its dark side.
        lit += col * vec3(0.95, 1.05, 0.35) * max(-dot(normalize(eye - at), SUN) * 0.5 + 0.35, 0.0) * open_ * 0.24;
    }} else {{
#ifdef GL_ARB_sample_shading
        gl_SampleMask[0] = -1;
#endif
        int kind = min(material & 15, 14), axis = (material >> 4) & 3;
        float worn = state.y - 0.5;
        vec3 n0 = normalize(restNormal);
        vec3 w = abs(n0);
        w = w * w * w * w;
        w /= w.x + w.y + w.z;
        vec3 shift = variety * vec3(3.1, 0.0, 5.3);
        vec3 lean, sag, damp;
        vec4 fine = project(along(rest, axis) * REPEAT[kind] + shift, along(w, axis), float(kind), lean);
        lean = back(lean, axis);
        vec4 mark = project(rest * 0.55 + shift, w, GRIME, sag);
        vec4 runs = project(rest * vec3(1.9, 0.22, 1.9) + shift.zyx, w, GRIME, damp);
        float tone = (fine.z * 2.0 - 1.0) * TONE[kind];
        tone *= tone < 0.0 ? 0.55 : 0.85;    // gaps and cracks are there to be seen, not to blacken the wall
        float blot = mark.z - 0.5;
        vec3 N = toWorld * normalize(n0 + lean * RELIEF[kind] + sag * 0.16);
        vec3 up = normalize(toWorld * n0);
        float wall = 1.0 - abs(up.y);

        // ---- paint, then what the weather has done to it
        vec3 col = sunny(paint.rgb) * GLAD[kind];
        float grey = dot(col, vec3(0.35, 0.5, 0.15));
        col *= 1.0 + (variety - 0.5) * vec3(0.14, 0.11, 0.07) + blot * 0.10;
        float bare = smoothstep(0.05, 0.28, worn + (fine.w - 0.5) * 0.22);
        float soak = FILTH[kind] * dirt;
        if (kind == 6) {{                    // timber silvers where sun and rain reach it
            float silver = (0.18 + 0.42 * max(up.y, 0.0) + 0.30 * bare) * (1.0 - shelter) * smoothstep(0.25, 0.75, mark.w + 0.15);
            col = mix(col, vec3(grey * 1.16 + 0.045) * vec3(1.02, 0.985, 0.92), silver * min(1.0, dirt));
        }}
        else if (kind == 1) col = mix(col, vec3(grey) * vec3(1.12, 1.06, 0.94), 0.12 + 0.18 * max(up.y, 0.0) + 0.16 * bare);
        else if (kind == 5) col = mix(col, vec3(grey) * vec3(1.02, 0.99, 0.92), 0.30 * smoothstep(0.35, 0.75, mark.w) * min(1.0, dirt));
        else if (kind == 8 || kind == 14 || kind == 11 || kind == 9 || kind == 10) col = mix(col, col * 1.22 + 0.045, bare * 0.70);
        else if (kind == 2) col = mix(col, col * 1.25 + vec3(0.10, 0.075, 0.05), bare * 0.75);
        col *= 1.0 + tone;
        float metal = kind == 3 ? 1.0 : 0.0;
        if (kind == 3) {{                    // iron rusts, brass and gold only tarnish
            vec3 spoiled = mix(vec3(0.33, 0.185, 0.105), paint.rgb * vec3(0.46, 0.42, 0.33), smoothstep(0.10, 0.28, paint.r - paint.b));
            float rust = smoothstep(0.32, 0.90, fine.w * 0.75 + shelter * 0.55 + blot * 0.85) * min(1.0, soak * 1.3) * (1.0 - bare);
            col = mix(col, spoiled * (1.0 + tone), rust * 0.88);
            metal = 1.0 - rust * 0.88;
        }}
        // Rain draws dirt down the walls; folds and corners keep it.
        float run = smoothstep(0.42, 0.86, runs.w * 0.75 + runs.z * 0.45) * wall * RUNS[kind];
        float stain = clamp((shelter * 0.85 + blot * 0.75 + (mark.w - 0.45) * 0.40) * soak + run * 0.55 * min(1.0, dirt), 0.0, 1.0);
        col = mix(col, col * vec3(0.64, 0.57, 0.48), stain * 0.78);
        // Mud splashed up from the ground.
        float splash = clamp((0.13 * min(dirt, 1.6) + blot * 0.16 + (runs.w - 0.5) * 0.10 - above) / 0.10, 0.0, 1.0);
        splash *= (0.35 + 0.65 * wall) * min(1.0, soak + 0.15) * 0.80;
        if (kind != 13 && kind != 11 && kind != 12) col = mix(col, vec3(0.490, 0.390, 0.270) * (1.0 + tone * 0.5 + blot * 0.6), splash);
        // Moss likes level, damp, shaded places.
        float green = MOSS[kind] * dirt * (0.62 * max(up.y, 0.0) + 0.30 * max(-dot(up, SUN), 0.0) + 0.42 * shelter + 0.30 * smoothstep(0.35, 0.0, above));
        green = smoothstep(0.42, 0.72, green * 0.62 + (mark.w - 0.5) * 0.85 + blot * 0.45 + (fine.w - 0.5) * 0.18) * min(1.0, 2.5 * MOSS[kind] * dirt);
        if (green > 0.01) {{
            vec3 tuft;
            vec4 turf = project(rest * 2.6, w, EARTH, tuft);
            N = mix(N, toWorld * normalize(n0 + tuft * 1.2), green * 0.8);
            col = mix(col, mix(vec3(0.255, 0.325, 0.110), vec3(0.440, 0.500, 0.185), turf.w) * (0.75 + turf.z * 0.55), green * 0.86);
            metal *= 1.0 - green;
        }}
        if (battered > 0.0) {{               // soot and scorch from below
            float burn = smoothstep(0.72, 0.18, mark.z * 0.95 + runs.w * 0.28 + (fine.w - 0.5) * 0.24);
            col = mix(col * (1.0 - 0.24 * battered), vec3(0.150, 0.122, 0.100) * (1.0 + tone), burn * 0.70 * battered);
        }}
        N = normalize(N);

        // ---- light
        float sun = dot(N, SUN);
        float key = max(sun, 0.0);
        if (key > 0.0) key *= sunlit(at + up * 0.02, max(dot(up, SUN), 0.0));
        vec3 shade = SKYLIGHT * (0.46 + 0.12 * N.y + 0.19 * max(dot(N, FILL), 0.0)) + SUNLIGHT * 0.72 * key;
        lit = col * shade;
        vec3 V = normalize(eye - at);
        vec3 R = reflect(-V, N);
        if (metal > 0.0) {{
            vec3 around = mix(vec3(0.15, 0.155, 0.11), mix(vec3(0.97, 0.97, 0.95), vec3(0.57, 0.63, 0.70), smoothstep(0.1, 0.9, R.y)),
                              smoothstep(-0.30, 0.25, R.y));
            vec3 plate = col * (0.10 + 0.32 * shade + 0.72 * around * (1.0 - 0.75 * shelter));
            plate += (col * 0.6 + 0.4) * pow(max(dot(R, SUN), 0.0), 30.0) * 0.6 * key;
            lit = mix(lit, plate, metal);
        }}
        if ((material & {GLASS}) != 0) {{    // old, uneven panes: sky in them by day, a lamp behind them when lit
            float sky = smoothstep(-0.2, 0.9, R.y) * (0.55 + 0.45 * mark.z);
            lit = mix(paint.rgb * 0.30, vec3(0.50, 0.57, 0.62), 0.45 * sky) + pow(max(dot(R, SUN), 0.0), 40.0) * 0.5;
            float ember = step(paint.g, paint.r * 0.5);     // coals and hellfire never go out
            vec3 glow = paint.rgb / max(max(paint.r, paint.g), max(paint.b, 0.01)) * (0.80 + 0.40 * mark.z);
            if (ember > 0.0) {{                              // black crust, hottest in the cracks
                float heat = smoothstep(0.62, 0.30, fine.w * 0.6 + runs.w * 0.4 + max(up.y, 0.0) * 0.10);
                glow = mix(vec3(0.075, 0.06, 0.055), glow * vec3(1.0, 0.72 + 0.55 * heat, 1.0), 0.18 + 0.82 * heat);
            }}
            lit = mix(lit, glow, max(lampLevel, ember));
        }} else {{
            lit += lampColor * lampColor * vec3(0.52, 0.52, 0.58) * paint.a * lampLevel * (0.35 + col);
        }}
    }}
    lit = ease(lit) * mix(vec3(1.0), p3d_ColorScale.rgb, 0.35);
    vec4 mist = texture(sightMap, at.xz * sightScale);
    lit = mix(lit, mist.rgb, mist.a * 0.85);
{_FOG}
    fragColor = vec4(lit, 1.0);
}}
"""

# The sun's own view, for the shadow map: position only, plus the leaves' outline.
SHADOW_FRAGMENT = f"""#version 330
uniform sampler2D foliage;
in vec2 leafUv;
flat in int material;
out vec4 fragColor;
void main() {{
    if ((material & {LEAF}) != 0 && texture(foliage, leafUv).a < 0.45) discard;
    fragColor = vec4(1.0);
}}
"""


@lru_cache(maxsize=None)
def world_shader(*, instanced: bool = False, shadow: bool = False):
    from panda3d.core import Shader

    return Shader.make(Shader.SL_GLSL, vertex=INSTANCED_VERTEX if instanced else VERTEX,
                       fragment=SHADOW_FRAGMENT if shadow else FRAGMENT)
