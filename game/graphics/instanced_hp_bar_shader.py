"""Instanced HP-bar shader (Mythos S6 ``inst-hp-bars``).

ONE camera-facing quad, hardware-instanced for every unit with hp>0, replaces
the legacy two-quad-per-unit Entity HP bar (``ursina_unit_overlays.sync_hp_bar``,
~144 scene nodes at the gate scenario) with a single draw call.

Per-instance data (2 RGBA32F texels in a buffer texture):

* texel0 = (world_x, world_y, world_z, fill_fraction) — the unit's BLENDED
  billboard-center position (same array that feeds the unit instance buffer,
  so bars never desync from sprites) + hp/max_hp;
* texel1 = (signed_width, bar_h, bar_y_offset, foot_lift) in WORLD units — the legacy
  parent-local ``UnitVisualSpec`` dims pre-multiplied by the unit billboard
  scale on the CPU (legacy bars are children of a scaled billboard parent).

Negative width denotes an enemy. The same upright depth calculation as
the sprite keeps foreground bars in front of roofs without drawing through
nearer buildings. Negative lift is reserved for the selection override.

Billboard math mirrors ``instanced_unit_shader`` (camRight/camUp from the
ModelView matrix); the bar's vertical offset rides camUp exactly like a child
of a legacy billboarded parent. Render state is set by the renderer to the
``configure_ks_overlay`` contract: bin ``fixed,110`` (WK124 — over buildings
at fixed,1 and inside-units at fixed,100), depth test on, writes off,
``set_two_sided(True)`` (the C7 invariant — single-sided camera-facing quads
backface-cull from the tilted RTS camera).
"""
from __future__ import annotations

from ursina.shader import Shader

from game.graphics.unit_billboard_depth import UPRIGHT_DEPTH_GLSL
from game.graphics.unit_health_bar_policy import ENEMY_HP, FRIENDLY_HP

instanced_hp_bar_shader = Shader(
    name="instanced_hp_bar_shader",
    language=Shader.GLSL,
    vertex="""#version 330

uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ProjectionMatrix;

in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;

out vec2 uvs;
out float fillFrac;
flat out int enemy;

/* Panda buffer texture from Texture.setup_buffer_texture -> samplerBuffer. */
uniform samplerBuffer instanceData;

""" + UPRIGHT_DEPTH_GLSL + """

void main() {
    int base = gl_InstanceID * 2;
    vec4 posFill = texelFetch(instanceData, base);
    vec4 dims = texelFetch(instanceData, base + 1);

    vec3 camRight = vec3(
        p3d_ModelViewMatrix[0][0],
        p3d_ModelViewMatrix[1][0],
        p3d_ModelViewMatrix[2][0]);
    vec3 camUp = vec3(
        p3d_ModelViewMatrix[0][1],
        p3d_ModelViewMatrix[1][1],
        p3d_ModelViewMatrix[2][1]);

    /* Anisotropic billboard: x scaled by bar width, y by bar height, plus the
       bar's vertical offset along camUp (legacy bars are children of a
       billboarded parent, so their local +y offset rides the camera up). */
    vec3 worldPos = posFill.xyz
        + camRight * p3d_Vertex.x * abs(dims.x)
        + camUp * (p3d_Vertex.y * dims.y + dims.z);

    gl_Position = p3d_ModelViewProjectionMatrix * vec4(worldPos, 1.0);
    // Only the selected hero bypasses world occlusion. Ordinary bars depth-test.
    if (dims.w < 0.0) {
        gl_Position.z = -0.999 * gl_Position.w;
    } else if (dims.w > 0.0) {
        vec4 viewVertex = p3d_ModelViewMatrix * vec4(worldPos, 1.0);
        vec4 viewFoot = p3d_ModelViewMatrix * vec4(posFill.xyz - camUp * dims.w, 1.0);
        gl_Position = uprightActorDepth(gl_Position, viewVertex, viewFoot,
            (p3d_ModelViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz, p3d_ProjectionMatrix);
    }
    uvs = p3d_MultiTexCoord0;
    fillFrac = posFill.w;
    enemy = int(dims.x < 0.0);
}
""",
    fragment=f"""#version 330

in vec2 uvs;
in float fillFrac;
flat in int enemy;
out vec4 fragColor;

void main() {{
    vec3 fill = enemy != 0 ? vec3{ENEMY_HP} : vec3{FRIENDLY_HP};
    vec3 col = uvs.x <= fillFrac ? fill : vec3(.09,.11,.16);
    fragColor = vec4(col, 1.0);
}}
""",
)

instanced_hp_bar_shader.compile(shader_includes=False)
