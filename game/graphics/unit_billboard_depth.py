"""Depth reference for upright actors without changing their readable projection.

The existing camera-facing card determines XY, UVs and the art-foot anchor. Its
depth uses the vertical plane through that foot at ordinary viewing angles.
Near top-down, a readable upright card would imply unbounded physical height;
smoothly retaining the original card depth there preserves roof occlusion.
"""

UPRIGHT_DEPTH_GLSL = """
vec4 uprightActorDepth(vec4 clip, vec4 viewVertex, vec4 viewFoot,
                       vec3 worldUpInView, mat4 projection) {
    vec3 up = normalize(worldUpInView);
    // Full correction through 60 degrees (2x upright height compensation),
    // smoothly off by acos(.25), about 75.52 degrees (4x compensation).
    // This avoids treating a top-down readable sprite as a roof-piercing giant.
    float uprightWeight = smoothstep(0.25, 0.5, abs(up.y));
    if (uprightWeight <= 0.0) return clip;
    vec3 normal = cross(vec3(1.0, 0.0, 0.0), up);
    float denominator = dot(normal, viewVertex.xyz);
    float numerator = dot(normal, viewFoot.xyz);
    // Keep the ray/plane intersection homogeneous. Parallel rays then map to
    // infinity without division by zero; intersections behind the camera map
    // beyond its clip interval. Only a plane through the camera is undefined.
    vec4 depthClip = projection * vec4(viewVertex.xyz * numerator, denominator);
    if (abs(numerator) > 0.00001 && abs(depthClip.w) > 0.00001) {
        clip.z = mix(clip.z, depthClip.z / depthClip.w * clip.w, uprightWeight);
    }
    return clip;
}
"""
