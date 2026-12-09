"""W1 shader sources. Custom inputs deliberately avoid Panda's p3d_* namespace."""

FOG_GLSL = """
uniform sampler2D visibilityGrid;
uniform float tileWorldSize;
bool visibleWorld(vec2 xz) {
    ivec2 tile = ivec2(floor(vec2(xz.x, -xz.y) / tileWorldSize));
    ivec2 bounds = textureSize(visibilityGrid, 0);
    if (any(lessThan(tile, ivec2(0))) || any(greaterThanEqual(tile, bounds))) return false;
    return texelFetch(visibilityGrid, tile, 0).r > (1.5 / 255.0);
}
"""

PARTICLE_VERTEX = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform samplerBuffer effectData;
uniform float effectNow;
uniform float activeLayer;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 particleUV;
out vec2 worldXZ;
out vec4 particleColor;
out float particleKind;
void main() {
    int base = gl_InstanceID * 4;
    vec4 birth = texelFetch(effectData, base);
    vec4 flight = texelFetch(effectData, base + 1);
    vec4 appearance = texelFetch(effectData, base + 2);
    vec4 style = texelFetch(effectData, base + 3);
    float age = effectNow - birth.w;
    if (age < 0.0 || age >= flight.w || abs(style.y - activeLayer) > 0.1) {
        gl_Position = vec4(2,2,2,1); particleColor = vec4(0); return;
    }
    float fraction = age / flight.w;
    vec3 pos = birth.xyz + flight.xyz * age;
    pos.y += style.z * age * age;
    float size = appearance.w * (1.0 + fraction * style.w);
    vec3 right = vec3(p3d_ModelViewMatrix[0][0], p3d_ModelViewMatrix[1][0], p3d_ModelViewMatrix[2][0]);
    vec3 up = vec3(p3d_ModelViewMatrix[0][1], p3d_ModelViewMatrix[1][1], p3d_ModelViewMatrix[2][1]);
    float height = size * (style.x > 1.5 ? 1.8 : 1.0);
    gl_Position = p3d_ModelViewProjectionMatrix * vec4(pos + right * p3d_Vertex.x * size + up * p3d_Vertex.y * height, 1);
    particleUV = p3d_MultiTexCoord0 * 2.0 - 1.0;
    worldXZ = pos.xz;
    particleColor = vec4(appearance.rgb, (1.0 - fraction) * (1.0 - fraction));
    particleKind = style.x;
}
"""

PARTICLE_FRAGMENT = """#version 330
in vec2 particleUV;
in vec2 worldXZ;
in vec4 particleColor;
in float particleKind;
out vec4 fragColor;
""" + FOG_GLSL + """
void main() {
    if (particleColor.a <= 0.0 || !visibleWorld(worldXZ)) discard;
    float radius = length(particleUV);
    if (radius > 1.0) discard;
    float alpha = particleColor.a * (1.0 - smoothstep(0.15, 1.0, radius));
    // Premultiplied smoke occludes softly; low-alpha sparks add light in the same draw.
    if (particleKind > 0.5 && particleKind < 1.5) {
        alpha *= 0.4;
        fragColor = vec4(particleColor.rgb * alpha, alpha);
    } else {
        fragColor = vec4(particleColor.rgb * alpha, alpha * 0.15);
    }
}
"""

NUMBER_VERTEX = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform samplerBuffer effectData;
uniform float effectNow;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 glyphUV;
out vec4 glyphColor;
void main() {
    int base = gl_InstanceID * 3;
    vec4 posBorn = texelFetch(effectData, base);
    vec4 shape = texelFetch(effectData, base + 1);
    vec4 tint = texelFetch(effectData, base + 2);
    float age = max(0.0, effectNow - posBorn.w);
    vec3 right = vec3(p3d_ModelViewMatrix[0][0], p3d_ModelViewMatrix[1][0], p3d_ModelViewMatrix[2][0]);
    vec3 up = vec3(p3d_ModelViewMatrix[0][1], p3d_ModelViewMatrix[1][1], p3d_ModelViewMatrix[2][1]);
    vec3 pos = posBorn.xyz + up * (tint.w + age * 0.22 + p3d_Vertex.y * shape.y) + right * (shape.z + p3d_Vertex.x * shape.x);
    gl_Position = p3d_ModelViewProjectionMatrix * vec4(pos, 1);
    glyphUV = vec2((shape.w + p3d_MultiTexCoord0.x) / 13.0, 1.0 - p3d_MultiTexCoord0.y);
    glyphColor = vec4(tint.rgb, clamp((0.9 - age) / 0.3, 0.0, 1.0));
}
"""

NUMBER_FRAGMENT = """#version 330
uniform sampler2D glyphAtlas;
in vec2 glyphUV;
in vec4 glyphColor;
out vec4 fragColor;
void main() {
    vec4 glyph = texture(glyphAtlas, glyphUV);
    if (glyph.a < 0.05 || glyphColor.a <= 0.0) discard;
    fragColor = vec4(glyph.rgb * glyphColor.rgb, glyph.a * glyphColor.a);
}
"""

DECAL_VERTEX = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 decalUV;
out vec2 worldXZ;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    decalUV = p3d_MultiTexCoord0 * 2.0 - 1.0;
    worldXZ = p3d_Vertex.xz;
}
"""

DECAL_FRAGMENT = """#version 330
uniform vec4 decalShape; // direction x/z, cos half-angle, circle flag
uniform vec4 decalTiming; // born, end, now, impact flag
in vec2 decalUV;
in vec2 worldXZ;
out vec4 fragColor;
""" + FOG_GLSL + """
void main() {
    if (!visibleWorld(worldXZ) || decalTiming.z >= decalTiming.y) discard;
    float radius = length(decalUV);
    if (radius > 1.0) discard;
    float directionDot = dot(normalize(decalUV + vec2(0.00001)), decalShape.xy);
    if (decalShape.w < 0.5 && directionDot < decalShape.z) discard;
    float progress = clamp((decalTiming.z - decalTiming.x) / max(0.001, decalTiming.y - decalTiming.x), 0.0, 1.0);
    float rim = smoothstep(0.9, 0.96, radius);
    if (decalShape.w < 0.5) rim = max(rim, 1.0 - smoothstep(decalShape.z, decalShape.z + 0.06, directionDot));
    float pulse = 0.5 + 0.5 * sin((decalTiming.z - decalTiming.x) * 18.0);
    vec3 tint = decalShape.w > 0.5 ? vec3(0.85, 0.6, 0.15) : vec3(1.0, 0.18, 0.06);
    float alpha = (0.12 + 0.12 * pulse + 0.38 * rim) * (decalTiming.w > 0.5 ? (1.0 - progress) : 1.0);
    fragColor = vec4(tint, alpha);
}
"""
