"""GPU skinning and lighting for instanced 3D characters.

Lighting uses the same world sun, fill and response curve as the building meshes
(``kenney_material``), so a hero standing by a guild belongs to the same scene.
Characters get a soft cool rim on top, because they are small and constantly
crossing grass, dirt and stone.
"""
from __future__ import annotations

from game.graphics.env_grade import FILL_DIR_WORLD, SUN_DIR_WORLD

INSTANCE_TEXELS = 3

VERTEX = f"""#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec4 p3d_Color;
in vec4 skin;                       // joint a, joint b, weight of b, glow

uniform samplerBuffer unitData;     // {INSTANCE_TEXELS} texels per unit
uniform samplerBuffer boneData;     // 3 texels per joint per frame
uniform float firstUnit;
uniform float jointCount;

out vec3 worldNormal;
out vec3 viewNormal;
out vec3 albedo;
flat out vec2 flashOpacity;
out float glow;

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
    vec4 pose = texelFetch(unitData, base + 2);     // frame a, frame b, blend, unused

    vec4 r0 = vec4(0.0), r1 = vec4(0.0), r2 = vec4(0.0);
    float b = skin.z, t = pose.z;
    addBone(r0, r1, r2, pose.x, skin.x, (1.0 - t) * (1.0 - b));
    addBone(r0, r1, r2, pose.x, skin.y, (1.0 - t) * b);
    addBone(r0, r1, r2, pose.y, skin.x, t * (1.0 - b));
    addBone(r0, r1, r2, pose.y, skin.y, t * b);

    vec4 v = vec4(p3d_Vertex.xyz, 1.0);
    vec3 p = vec3(dot(r0, v), dot(r1, v), dot(r2, v)) * place.w;
    vec3 n = vec3(dot(r0.xyz, p3d_Normal), dot(r1.xyz, p3d_Normal), dot(r2.xyz, p3d_Normal));
    p = vec3(turn.x * p.x - turn.y * p.z, p.y, turn.y * p.x + turn.x * p.z);
    n = vec3(turn.x * n.x - turn.y * n.z, n.y, turn.y * n.x + turn.x * n.z);

    gl_Position = p3d_ModelViewProjectionMatrix * vec4(p + place.xyz, 1.0);
    worldNormal = n;
    viewNormal = mat3(p3d_ModelViewMatrix) * n;
    albedo = p3d_Color.rgb;
    glow = skin.w;
    flashOpacity = turn.zw;
}}
"""

FRAGMENT = f"""#version 330
in vec3 worldNormal;
in vec3 viewNormal;
in vec3 albedo;
flat in vec2 flashOpacity;
in float glow;
out vec4 fragColor;

const mat4 bayer = mat4(0.0, 12.0, 3.0, 15.0, 8.0, 4.0, 11.0, 7.0,
                        2.0, 14.0, 1.0, 13.0, 10.0, 6.0, 9.0, 5.0);

void main() {{
    // Dissolve instead of alpha blending: units stay in the opaque pass and
    // never sort wrongly against each other.
    ivec2 cell = ivec2(gl_FragCoord.xy) & 3;
    if (flashOpacity.y <= (bayer[cell.x][cell.y] + 0.5) / 16.0) discard;

    vec3 N = normalize(worldNormal);
    float key = max(dot(N, vec3{SUN_DIR_WORLD}), 0.0);
    float fill = max(dot(N, vec3{FILL_DIR_WORLD}), 0.0);
    float shade = 0.44 + 0.54 * key + 0.18 * fill;
    vec3 col = albedo * shade;
    float edge = 1.0 - abs(normalize(viewNormal).z);
    float rim = edge * edge * edge * (0.55 + 0.45 * N.y);
    col += rim * (albedo * 0.45 + vec3(0.07, 0.085, 0.11));
    col = mix(col, albedo * 1.25, glow);
    // A hit whitens the body but keeps its light and shadow, so the shape still reads.
    fragColor = vec4(mix(col, vec3(0.42 + 0.58 * shade), flashOpacity.x * 0.85), 1.0);
}}
"""

# The selected hero, drawn again only where something else hides them. Their depth
# is pulled a little towards the camera, so a hem in the grass or a toe in the
# ground does not count as hidden.
OCCLUDED_VERTEX = VERTEX.replace(
    "uniform float firstUnit;", "uniform float firstUnit;\nuniform mat4 p3d_ProjectionMatrix;").replace(
    "    worldNormal = n;", """    vec4 seen = p3d_ModelViewMatrix * vec4(p + place.xyz, 1.0);
    seen.z += 0.3;
    vec4 pulled = p3d_ProjectionMatrix * seen;
    gl_Position.z = pulled.z / pulled.w * gl_Position.w;
    worldNormal = n;""")
OCCLUDED_FRAGMENT = """#version 330
out vec4 fragColor;
void main() { fragColor = vec4(0.22, 0.86, 1.0, 0.62); }
"""


def make_shader(*, occluded: bool = False):
    from panda3d.core import Shader

    return Shader.make(Shader.SL_GLSL, vertex=OCCLUDED_VERTEX if occluded else VERTEX,
                       fragment=OCCLUDED_FRAGMENT if occluded else FRAGMENT)
