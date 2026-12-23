"""GPU skinning, surface detail and lighting for instanced 3D characters.

Lighting uses the same world sun and fill as the building meshes
(``kenney_material``), so a hero standing by a guild belongs to the same scene.

The models carry flat paint plus a material number. This shader turns that into a
used surface: each material's own weave, grain, scratches or rings (tiles in
``surfaces.png``, projected from three sides in the sculpted pose, so they stay
put while the body moves), then mud from the ground up, stains in the folds,
bare worn edges and rust. Mipmaps fade the fine detail out with distance; the
large marks stay. ``variety`` slides the marks and shifts the colours per unit,
so no two goblins are equally filthy.
"""
from __future__ import annotations

from game.graphics.env_grade import FILL_DIR_WORLD, GRIME, SUN_DIR_WORLD, SUNNY_GLSL

INSTANCE_TEXELS = 3
SHADE = 15          # material number of the soft dark patch under every unit's feet

VERTEX = f"""#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrixInverse;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec4 p3d_Color;
in vec4 skin;                       // joint a, joint b, weight of b, glow
in vec4 surface;                    // material, shelter, wear, dirt (bytes)

uniform samplerBuffer unitData;     // {INSTANCE_TEXELS} texels per unit
uniform samplerBuffer boneData;     // 3 texels per joint per frame
uniform float firstUnit;
uniform float jointCount;
uniform float detailScale;          // model metres to the shared scale of the surface tiles

out vec3 albedo;
out vec3 restPos;
out vec3 restNormal;
out mat3 toWorld;
out vec3 toEye;
out vec4 state;                     // glow, shelter, wear, dirt
out float lift;                     // height above the ground right now
flat out int material;
flat out vec3 flashOpacityVariety;

void addBone(inout vec4 r0, inout vec4 r1, inout vec4 r2, float frame, float joint, float w) {{
    if (w <= 0.0) return;
    int at = (int(frame) * int(jointCount) + int(joint)) * 3;
    r0 += texelFetch(boneData, at) * w;
    r1 += texelFetch(boneData, at + 1) * w;
    r2 += texelFetch(boneData, at + 2) * w;
}}

void main() {{
    int base = (int(firstUnit) + gl_InstanceID) * {INSTANCE_TEXELS};
    vec4 place = texelFetch(unitData, base);        // world position, scale
    vec4 turn = texelFetch(unitData, base + 1);     // cos yaw, sin yaw, hit flash, opacity
    vec4 pose = texelFetch(unitData, base + 2);     // frame a, frame b, blend, variety

    vec4 r0 = vec4(0.0), r1 = vec4(0.0), r2 = vec4(0.0);
    float b = skin.z, t = pose.z;
    addBone(r0, r1, r2, pose.x, skin.x, (1.0 - t) * (1.0 - b));
    addBone(r0, r1, r2, pose.x, skin.y, (1.0 - t) * b);
    addBone(r0, r1, r2, pose.y, skin.x, t * (1.0 - b));
    addBone(r0, r1, r2, pose.y, skin.y, t * b);

    vec4 v = vec4(p3d_Vertex.xyz, 1.0);
    vec3 p = vec3(dot(r0, v), dot(r1, v), dot(r2, v)) * place.w;
    p = vec3(turn.x * p.x - turn.y * p.z, p.y, turn.y * p.x + turn.x * p.z);
    vec3 at = p + place.xyz;

    gl_Position = p3d_ModelViewProjectionMatrix * vec4(at, 1.0);
    if (int(surface.x + 0.5) == {SHADE}) {{           // stays on the ground, under the hips
        vec4 hips = vec4(p3d_Normal, 1.0);
        p = (p3d_Vertex.xyz + vec3(dot(r0, hips) - hips.x, 0.0, dot(r2, hips) - hips.z)) * place.w;
        at = vec3(turn.x * p.x - turn.y * p.z, p.y, turn.y * p.x + turn.x * p.z) + place.xyz;
        gl_Position = p3d_ModelViewProjectionMatrix * vec4(at, 1.0);
    }}
    mat3 posed = transpose(mat3(r0.xyz, r1.xyz, r2.xyz));
    toWorld = mat3(turn.x, 0.0, turn.y, 0.0, 1.0, 0.0, -turn.y, 0.0, turn.x) * posed;
    toEye = p3d_ModelViewMatrixInverse[3].xyz - at;
    restPos = p3d_Vertex.xyz * detailScale;
    restNormal = p3d_Normal;
    albedo = p3d_Color.rgb;
    material = int(surface.x + 0.5);
    state = vec4(skin.w, surface.yzw / 255.0);
    lift = p.y;
    flashOpacityVariety = vec3(turn.zw, pose.w);
}}
"""

FRAGMENT = f"""#version 330
#extension GL_ARB_sample_shading : enable
uniform sampler2DArray surfaces;
in vec3 albedo;
in vec3 restPos;
in vec3 restNormal;
in mat3 toWorld;
in vec3 toEye;
in vec4 state;
in float lift;
flat in int material;
flat in vec3 flashOpacityVariety;
out vec4 fragColor;

const mat4 bayer = mat4(0.0, 12.0, 3.0, 15.0, 8.0, 4.0, 11.0, 7.0,
                        2.0, 14.0, 1.0, 13.0, 10.0, 6.0, 9.0, 5.0);
const vec3 SUN = vec3{SUN_DIR_WORLD};
const vec3 FILL = vec3{FILL_DIR_WORLD};
const float SPOILED = {GRIME:.3f};
const float GRIME = 10.0;
{SUNNY_GLSL}
//                              plain cloth leather metal skin  fur   wood  bone  hide  mail
const float REPEAT[10] = float[](2.5,  7.0,  2.9,   2.1,  6.5,  3.1,  2.8,  3.0,  2.4,  4.6);
const float RELIEF[10] = float[](0.25, 0.75, 0.85,  0.60, 0.40, 0.95, 0.90, 0.80, 1.00, 1.10);
const float TONE[10]   = float[](0.30, 0.85, 1.05,  0.85, 0.42, 1.05, 1.00, 1.00, 0.95, 1.15);
const float FILTH[10]  = float[](0.15, 1.00, 0.85,  0.70, 0.30, 0.80, 0.85, 1.00, 0.80, 0.70);
const float SHINE[10]  = float[](0.10, 0.00, 0.16,  0.00, 0.07, 0.03, 0.03, 0.06, 0.14, 0.00);

// One surface tile seen from three sides. Returns lean (rg unused), tone and wear.
vec4 project(vec3 p, vec3 w, float layer, out vec3 lean) {{
    vec4 a = texture(surfaces, vec3(p.zy, layer));
    vec4 b = texture(surfaces, vec3(p.xz, layer));
    vec4 c = texture(surfaces, vec3(p.xy, layer));
    vec2 la = a.xy * 2.0 - 1.0, lb = b.xy * 2.0 - 1.0, lc = c.xy * 2.0 - 1.0;
    lean = w.x * vec3(0.0, la.y, la.x) + w.y * vec3(lb.x, 0.0, lb.y) + w.z * vec3(lc.x, lc.y, 0.0);
    return a * w.x + b * w.y + c * w.z;
}}

vec3 along(vec3 v, int axis) {{ return axis == 0 ? v : axis == 1 ? v.xzy : v.yxz; }}

void main() {{
    if (material == {SHADE}) {{        // state.xy runs -1..1 across the patch
        vec2 out_ = state.yz * 2.0 - 1.0;
        float dark = 0.52 * (1.0 - smoothstep(0.10, 1.0, length(out_))) * flashOpacityVariety.y;
        float grain = (bayer[int(gl_FragCoord.x) & 3][int(gl_FragCoord.y) & 3] + 0.5) / 16.0;
        // Fill only some of the pixel's edge-smoothing samples: soft, with no blending or sorting.
        // Without edge smoothing there is no shadow; dots would look worse than nothing.
#ifdef GL_ARB_sample_shading
        int filled = gl_NumSamples < 4 ? 0 : int(dark * float(gl_NumSamples) + grain);
        if (filled == 0) discard;
        gl_SampleMask[0] = (1 << filled) - 1;
#else
        discard;
#endif
        fragColor = vec4(0.035, 0.045, 0.030, 1.0);
        return;
    }}
#ifdef GL_ARB_sample_shading
    gl_SampleMask[0] = -1;
#endif
    // Dissolve instead of alpha blending: units stay in the opaque pass and
    // never sort wrongly against each other.
    ivec2 cell = ivec2(gl_FragCoord.xy) & 3;
    if (flashOpacityVariety.y <= (bayer[cell.x][cell.y] + 0.5) / 16.0) discard;

    int kind = material & 15, axis = material >> 4;
    float glow = state.x, shelter = state.y, worn = state.z - 0.5, dirt = state.w * 2.0 * SPOILED;
    vec3 paint = mix(sunny(albedo), albedo, glow);
    float variety = flashOpacityVariety.z;

    vec3 n0 = normalize(restNormal);
    vec3 w = abs(n0);
    w = w * w * w * w;
    w /= w.x + w.y + w.z;
    vec3 lean, sag;
    vec4 fine = project(along(restPos, axis) * REPEAT[kind], along(w, axis), float(kind), lean);
    lean = along(lean, axis);
    vec4 mark = project(restPos * 0.62 + variety * vec3(3.1, 0.37, 5.3), w, GRIME, sag);
    float tone = (fine.z * 2.0 - 1.0) * TONE[kind];
    tone *= tone < 0.0 ? 0.60 : 0.88;
    float blot = mark.z - 0.5;
    vec3 N = normalize(toWorld * normalize(n0 + lean * RELIEF[kind] + sag * 0.30));

    // ---- paint, then what the road has done to it
    vec3 col = paint;
    col *= 1.0 + (variety - 0.5) * vec3(0.16, 0.12, 0.05);
    float wear = fine.w;
    float bare = smoothstep(0.05, 0.28, worn + (wear - 0.5) * 0.22);
    float soak = FILTH[kind] * dirt * (1.0 - glow);
    if (kind == 1) {{                // cloth fades in the sun and rubs pale on its folds
        col = mix(col, vec3(dot(col, vec3(0.35, 0.5, 0.15))) * vec3(1.12, 1.06, 0.94), 0.10 + 0.16 * max(n0.y, 0.0) + 0.16 * bare);
    }}
    else if (kind == 2) col = mix(col, col * 1.25 + vec3(0.10, 0.075, 0.05), bare * 0.75);
    else if (kind == 6) col = mix(col, col * 1.15 + vec3(0.10, 0.085, 0.06), bare * 0.6);
    col *= 1.0 + tone;
    float metal = kind == 3 ? 1.0 : kind == 9 ? 0.75 : 0.0;
    if (metal > 0.0) {{
        // Iron rusts, brass and gold only tarnish.
        vec3 spoiled = mix(vec3(0.33, 0.185, 0.105), paint * vec3(0.52, 0.47, 0.37), smoothstep(0.10, 0.28, paint.r - paint.b));
        float rust = smoothstep(0.38, 0.95, wear * 0.75 + shelter * 0.55 + blot * 0.85) * min(1.0, soak * 1.1) * (1.0 - bare);
        col = mix(col, spoiled * (1.0 + tone), rust * 0.85);
        metal *= 1.0 - rust * 0.85;
        col = mix(col, paint * 1.30 + 0.05, bare * 0.55);
    }}
    float stain = clamp((shelter * 0.95 + blot * 0.95 + (mark.w - 0.42) * 0.45) * soak, 0.0, 1.0);
    col = mix(col, col * vec3(0.62, 0.55, 0.47), stain * 0.80);
    // Mud: solid at the feet, breaking up towards the knee, flecks above.
    float tide = (0.30 * min(dirt, 1.6) + blot * 0.42 - restPos.y) / 0.20;
    float mud = clamp(tide, 0.0, 1.0) * 0.82 + smoothstep(0.80, 0.95, mark.w) * smoothstep(1.05, 0.25, restPos.y) * 0.55;
    mud = clamp(mud * soak, 0.0, 0.88);
    col = mix(col, vec3(0.490, 0.390, 0.270) * (1.0 + tone * 0.5 + blot * 0.7), mud);
    metal *= 1.0 - mud;

    // ---- light
    float sun = dot(N, SUN);
    float key = max(sun, 0.0);
    float soft = kind == 4 || kind == 8 ? max(sun * 0.80 + 0.20, 0.0) : key;     // skin lets a little light round the corner
    vec3 shade = SKYLIGHT * (0.47 + 0.12 * N.y + 0.20 * max(dot(N, FILL), 0.0)) + SUNLIGHT * 0.70 * soft;
    shade *= mix(0.70, 1.0, smoothstep(-0.02, 0.20, lift));      // the ground's own shadow round the feet
    vec3 V = normalize(toEye);
    vec3 R = reflect(-V, N);
    vec3 lit = col * shade;
    float glint = max(dot(R, SUN), 0.0);
    lit += (SHINE[kind] * (1.0 - mud)) * pow(glint, 14.0) * vec3(1.0, 0.95, 0.85);
    if (metal > 0.0) {{
        // Steel shows its surroundings: pale sky above, dark ground below.
        vec3 around = mix(vec3(0.15, 0.155, 0.11), mix(vec3(0.97, 0.97, 0.95), vec3(0.57, 0.63, 0.70), smoothstep(0.1, 0.9, R.y)),
                          smoothstep(-0.30, 0.25, R.y));
        vec3 plate = col * (0.10 + 0.32 * shade + 0.72 * around * (1.0 - 0.75 * shelter));
        plate += (col * 0.6 + 0.4) * vec3(1.0, 0.95, 0.84) * (pow(glint, 30.0) * 0.75) * (0.55 + tone);
        lit = mix(lit, plate, metal);
    }}
    float edge = 1.0 - abs(dot(V, N));
    lit += edge * edge * edge * (0.5 + 0.5 * N.y) * (col * 0.28 + vec3(0.030, 0.038, 0.050));
    lit = mix(ease(lit), albedo * 1.25, glow);
    // A hit whitens the body but keeps its light and shadow, so the shape still reads.
    fragColor = vec4(mix(lit, 0.42 + 0.58 * shade, flashOpacityVariety.x * 0.85), 1.0);
}}
"""

# The selected hero, drawn again only where something else hides them. Their depth
# is pulled a little towards the camera, so a hem in the grass or a toe in the
# ground does not count as hidden.
OCCLUDED_VERTEX = VERTEX.replace(
    "uniform float firstUnit;", "uniform float firstUnit;\nuniform mat4 p3d_ProjectionMatrix;\nuniform mat4 p3d_ModelViewMatrix;").replace(
    "    mat3 posed", """    vec4 seen = p3d_ModelViewMatrix * vec4(at, 1.0);
    seen.z += 0.3;
    vec4 pulled = p3d_ProjectionMatrix * seen;
    gl_Position.z = pulled.z / pulled.w * gl_Position.w;
    if (int(surface.x + 0.5) == 15) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    mat3 posed""")
OCCLUDED_FRAGMENT = """#version 330
out vec4 fragColor;
void main() { fragColor = vec4(0.22, 0.86, 1.0, 0.62); }
"""


def make_shader(*, occluded: bool = False):
    from panda3d.core import Shader

    return Shader.make(Shader.SL_GLSL, vertex=OCCLUDED_VERTEX if occluded else VERTEX,
                       fragment=OCCLUDED_FRAGMENT if occluded else FRAGMENT)
