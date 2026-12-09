"""Instanced billboard shader for unit rendering (wk47 R2a)."""
from __future__ import annotations

from ursina.shader import Shader
from ursina.vec2 import Vec2
from game.graphics.unit_billboard_depth import UPRIGHT_DEPTH_GLSL

instanced_unit_shader = Shader(
    name="instanced_unit_shader",
    language=Shader.GLSL,
    vertex="""#version 330

uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ProjectionMatrix;

in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uvs;
out float hitFlash;
out float spriteOpacity;

/* Panda buffer texture from Texture.setup_buffer_texture → samplerBuffer (not sampler1D). */
uniform samplerBuffer instanceData;

""" + UPRIGHT_DEPTH_GLSL + """
void main() {
    /* Mythos S6 (`inst-parity-gap-fixes`): 3 texels per instance —
       texel0 = pos + signed x-scale, texel1 = uv region,
       texel2 = (y_scale, hit_flash, opacity, foot_lift) so guards (0.5 x 0.7) and peasants
       (0.42 x 0.231) keep their legacy non-uniform proportions. */
    int base = gl_InstanceID * 3;
    vec4 posScale = texelFetch(instanceData, base);
    vec4 uvRegion = texelFetch(instanceData, base + 1);
    vec4 extra = texelFetch(instanceData, base + 2);

    hitFlash = clamp(extra.y, 0.0, 1.0);
    spriteOpacity = extra.z > 0.0 ? extra.z : 1.0;
    vec3 instancePos = posScale.xyz;
    /* Negative w: projectile flag — billboard uses magnitude only (wk48 shadows skip via sign). */
    float scaleX = abs(posScale.w);
    /* Defensive: a zero/unset texel2 falls back to the uniform x-scale. */
    float scaleY = (extra.x > 0.0) ? extra.x : scaleX;

    vec3 camRight = vec3(
        p3d_ModelViewMatrix[0][0],
        p3d_ModelViewMatrix[1][0],
        p3d_ModelViewMatrix[2][0]);
    vec3 camUp = vec3(
        p3d_ModelViewMatrix[0][1],
        p3d_ModelViewMatrix[1][1],
        p3d_ModelViewMatrix[2][1]);

    vec3 worldPos = instancePos
        + camRight * p3d_Vertex.x * scaleX
        + camUp * p3d_Vertex.y * scaleY;

    gl_Position = p3d_ModelViewProjectionMatrix * vec4(worldPos, 1.0);
    // Zero foot lift keeps projectiles and W1 death ghosts on their own contract.
    if (extra.w > 0.0) {
        vec4 viewVertex = p3d_ModelViewMatrix * vec4(worldPos, 1.0);
        vec4 viewFoot = p3d_ModelViewMatrix * vec4(instancePos - camUp * extra.w, 1.0);
        gl_Position = uprightActorDepth(gl_Position, viewVertex, viewFoot,
            (p3d_ModelViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz, p3d_ProjectionMatrix);
    }
    /* WK128 V-orientation parity with the legacy texture_offset path: the
       instanced quad's texcoords are authored TOP-DOWN (tc.y = 0 at the top
       vertex, 1 at the bottom — see _create_instanced_quad), so the sprite's
       top row must sample v = 1 - uvRegion.y and the bottom row
       v = 1 - uvRegion.y - uvRegion.w (Ursina uploads pygame surfaces
       FLIP_TOP_BOTTOM, putting the atlas' pygame-top at high GL v). The old
       mapping `(1 - y - w) + tc.y * w` applied the legacy bottom-up offset on
       top of the already-flipped tcoords — a double flip that rendered EVERY
       atlas sprite upside-down. */
    float _vTop = 1.0 - uvRegion.y;
    uvs = vec2(uvRegion.x + p3d_MultiTexCoord0.x * uvRegion.z,
               _vTop - p3d_MultiTexCoord0.y * uvRegion.w);
}
""",
    fragment="""#version 330
uniform sampler2D p3d_Texture0;
in vec2 uvs;
in float hitFlash;
in float spriteOpacity;
out vec4 fragColor;

void main() {
    vec4 texColor = texture(p3d_Texture0, uvs);
    if (texColor.a < 0.08) {
        discard;
    }
    fragColor = vec4(mix(texColor.rgb, vec3(1.0), hitFlash), texColor.a * spriteOpacity);
}
""",
    default_input={
        "texture_scale": Vec2(1, 1),
        "texture_offset": Vec2(0.0, 0.0),
    },
)

instanced_unit_shader.compile(shader_includes=False)
