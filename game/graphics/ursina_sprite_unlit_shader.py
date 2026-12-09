"""
Unlit shader for textured billboards with alpha cutout (WK21 R3).

Default unlit_shader multiplies RGBA but does not discard fully-transparent
texels; with SRCALPHA sprites that can read as dark outlines ("black stick
figures"). This variant discards low-alpha fragments so filled sprite pixels
blend correctly.
"""
from __future__ import annotations

from ursina.shader import Shader
from ursina.vec2 import Vec2
from game.graphics.unit_billboard_depth import UPRIGHT_DEPTH_GLSL

sprite_unlit_shader = Shader(
    name="sprite_unlit_shader",
    language=Shader.GLSL,
    vertex="""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uvs;
uniform vec2 texture_scale;
uniform vec2 texture_offset;
in vec4 p3d_Color;
out vec4 vertex_color;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uvs = (p3d_MultiTexCoord0 * texture_scale) + texture_offset;
    vertex_color = p3d_Color;
}
""",
    fragment="""#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform float hitFlash;
uniform float spriteOpacity;
in vec2 uvs;
out vec4 fragColor;
in vec4 vertex_color;

void main() {
    vec4 t = texture(p3d_Texture0, uvs) * p3d_ColorScale * vertex_color;
    if (t.a < 0.08) {
        discard;
    }
    fragColor = vec4(mix(t.rgb, vec3(1.0), clamp(hitFlash, 0.0, 1.0)), t.a * spriteOpacity);
}
""",
    default_input={
        "hitFlash": 0.0,
        "spriteOpacity": 1.0,
        "texture_scale": Vec2(1, 1),
        "texture_offset": Vec2(0.0, 0.0),
    },
)


# Kept separate: native NodePath users of the generic sprite shader (including
# the selected silhouette) do not receive Ursina's default_input dictionary.
unit_sprite_unlit_shader = Shader(
    name="unit_sprite_unlit_shader",
    language=Shader.GLSL,
    vertex="""#version 130
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ViewMatrix;
uniform mat4 p3d_ProjectionMatrix;
uniform float unitFootFraction;
uniform vec3 unitFootWorld;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uvs;
uniform vec2 texture_scale;
uniform vec2 texture_offset;
in vec4 p3d_Color;
out vec4 vertex_color;

""" + UPRIGHT_DEPTH_GLSL + """
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    if (unitFootFraction >= 0.0) {
        gl_Position = uprightActorDepth(gl_Position,
            p3d_ModelViewMatrix * p3d_Vertex,
            p3d_ViewMatrix * vec4(unitFootWorld, 1.0),
            (p3d_ViewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz, p3d_ProjectionMatrix);
    }
    uvs = (p3d_MultiTexCoord0 * texture_scale) + texture_offset;
    vertex_color = p3d_Color;
}
""",
    fragment=sprite_unlit_shader.fragment,
    default_input={**sprite_unlit_shader.default_input, "unitFootFraction": -1.0,
                   "unitFootWorld": (0.0, 0.0, 0.0)},
)
