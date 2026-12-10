"""WK170d — procedural animated fire (KINGDOM_FIRE_VFX, default on; presentation-only).

Owner playtest: "the fire animations could use a bit of an overhaul". Before:
a burning building (<25% HP) emitted ~3 tiny orange round particles per 200 ms
(``combat_feedback`` "fire" bursts) and every prefab campfire / fire basket was
a static, flameless model.

Now ONE hardware-instanced draw renders every fire in view:

* **flame tongues** — camera-facing, vertically anchored quads whose fragment
  shader builds a flickering teardrop from two octaves of scrolling value noise
  with a white-yellow core -> orange -> deep-red rim ramp;
* **glow** — a soft additive warm halo around each fire (cheap "light");
* **ground light pool** — a flickering warm disc on the ground under campfires
  and braziers;
* **embers** — tiny sparks that rise, drift and fade, animated analytically in
  the vertex shader (no CPU per-particle work);
* **smoke wisps** — slow soft grey puffs above burning roofs / campfires.

Sources: prefab pieces whose model is a campfire / fire basket
(``ursina_prefabs`` tags them as ``_ks_fire_pieces`` on the building root) and
constructed buildings below ``BURN_HP_RATIO`` (flames spread over the rendered
roof, sized by damage). All animation runs on the presentation clock
(``frame.render_time_ms`` — frozen on pause, deterministic in captures); seeds
are crc32 of stable ids, never sim RNG. Instance data is repacked only when the
source set changes; per frame the CPU cost is one float shader input.
"""
from __future__ import annotations

import math
import os
import struct
import zlib

FIRE_VFX_ON: bool = str(os.environ.get("KINGDOM_FIRE_VFX", "1")).strip().lower() not in (
    "0", "false", "no", "off",
)

MAX_FIRE_INSTANCES = 768
FIRE_TEXELS = 2
BURN_HP_RATIO = 0.25  # matches combat_feedback's existing fire threshold

KIND_FLAME, KIND_GLOW, KIND_EMBER, KIND_SMOKE, KIND_POOL = 0.0, 1.0, 2.0, 3.0, 4.0

# Prefab piece model basenames that carry a live fire.
_FIRE_MODELS = {
    "campfire-pit.glb": "campfire",
    "campfire-stand.glb": "campfire",
    "campfire-fishing-stand.glb": "campfire",
    "campfire_logs.glb": "campfire",
    "campfire_stones.glb": "campfire",
    "campfire_bricks.glb": "campfire",
    "campfire_planks.glb": "campfire",
    "fire-basket-graveyard.glb": "brazier",
    "fire-basket.glb": "brazier",
}


def fire_kind_for_model(rel: str) -> str | None:
    name = str(rel or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return _FIRE_MODELS.get(name)


def _seed(key: str) -> float:
    return (zlib.crc32(key.encode("utf-8", "replace")) & 0xFFFF) / 65535.0


# ---------------------------------------------------------------------------
# Pure source -> instance layout (headless-testable)
# ---------------------------------------------------------------------------


def campfire_instances(x, y, z, size, key, kind="campfire", *, ground_y=None):
    """Instances for one ambient fire anchored at its fuel top ``(x, y, z)``.

    ``ground_y`` places the warm light pool on the rendered ground (never under it).
    """
    s = _seed(key)
    pool_y = (y - size * 0.05) if ground_y is None else float(ground_y)
    out = []
    if kind == "brazier":
        out.append((x, y, z, size * 1.05, s, 1.0, KIND_FLAME, 0.62))
        out.append((x, y + size * 0.35, z, size * 3.6, s, 0.9, KIND_GLOW, 1.0))
        out.append((x, pool_y, z, size * 3.0, s, 0.75, KIND_POOL, 1.0))
        out.append((x, y, z, size * 1.0, s, 1.0, KIND_EMBER, 1.0))
        out.append((x, y, z, size * 1.0, (s + 0.37) % 1.0, 1.0, KIND_EMBER, 1.0))
        out.append((x, y, z, size * 1.0, (s + 0.71) % 1.0, 1.0, KIND_EMBER, 1.0))
        return out
    # campfire: a main tongue + two smaller side tongues, glow, light pool, embers, wisp
    off = size * 0.16
    ang = s * math.tau
    out.append((x, y, z, size * 1.15, s, 1.0, KIND_FLAME, 0.60))
    out.append((x + math.cos(ang) * off, y, z + math.sin(ang) * off, size * 0.78,
                (s + 0.31) % 1.0, 0.95, KIND_FLAME, 0.58))
    out.append((x - math.cos(ang) * off, y, z - math.sin(ang) * off, size * 0.66,
                (s + 0.63) % 1.0, 0.9, KIND_FLAME, 0.56))
    out.append((x, y + size * 0.35, z, size * 4.0, s, 0.9, KIND_GLOW, 1.0))
    out.append((x, pool_y, z, size * 3.4, s, 0.95, KIND_POOL, 1.0))
    for i in range(4):
        out.append((x, y, z, size, (s + 0.13 + i * 0.23) % 1.0, 1.0, KIND_EMBER, 1.0))
    out.append((x, y + size * 0.9, z, size * 0.8, (s + 0.5) % 1.0, 0.6, KIND_SMOKE, 1.0))
    return out


def burning_instances(cx, cz, roof_y, width_w, depth_w, hp_ratio, key):
    """Instances for a burning building: flames spread over its roof by damage."""
    sev = max(0.0, min(1.0, (BURN_HP_RATIO - float(hp_ratio)) / BURN_HP_RATIO))
    s = _seed(key)
    span = max(0.6, min(width_w, depth_w))
    n = 2 + int(round(sev * 2.0)) + (1 if width_w * depth_w > 5.0 else 0)
    size = (0.62 + 0.45 * sev) * min(1.35, max(0.8, span / 2.0))
    out = []
    for i in range(n):
        a = (i + s) / n * math.tau
        r = (0.12 + 0.18 * ((i * 0.618 + s) % 1.0)) * span
        fx, fz = cx + math.cos(a) * r, cz + math.sin(a) * r
        fs = size * (0.75 + 0.5 * (((i + 1) * 0.381 + s) % 1.0))
        out.append((fx, roof_y - 0.12, fz, fs, (s + i * 0.173) % 1.0, 0.85 + 0.15 * sev, KIND_FLAME, 0.62))
    out.append((cx, roof_y + size * 0.3, cz, size * 3.4, s, 0.75 + 0.25 * sev, KIND_GLOW, 1.0))
    for i in range(6 + int(sev * 4)):
        out.append((cx + math.cos(i * 2.4) * span * 0.18, roof_y, cz + math.sin(i * 2.4) * span * 0.18,
                    size * 1.1, (s + 0.11 + i * 0.137) % 1.0, 1.0, KIND_EMBER, 1.0))
    for i in range(3):
        out.append((cx + (i - 1) * span * 0.15, roof_y + size * 0.8, cz, size * 1.4,
                    (s + 0.29 * i) % 1.0, 0.9, KIND_SMOKE, 1.0))
    return out


# ---------------------------------------------------------------------------
# Shader
# ---------------------------------------------------------------------------

FIRE_VERTEX = """#version 330
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ProjectionMatrix;
uniform samplerBuffer fireData;
uniform float fireTime;
in vec4 p3d_Vertex;
out vec2 vUV;
out vec4 vParams;
void main() {
    int base = gl_InstanceID * 2;
    vec4 a = texelFetch(fireData, base);
    vec4 b = texelFetch(fireData, base + 1);
    vec3 pos = a.xyz;
    float size = a.w;
    float seed = b.x;
    float kind = b.z;
    float t = fireTime;
    vec3 camRight = vec3(p3d_ModelViewMatrix[0][0], p3d_ModelViewMatrix[1][0], p3d_ModelViewMatrix[2][0]);
    vec3 camUp = vec3(p3d_ModelViewMatrix[0][1], p3d_ModelViewMatrix[1][1], p3d_ModelViewMatrix[2][1]);
    vec2 q = p3d_Vertex.xy;
    float phase = 0.0;
    vec3 world;
    if (kind < 0.5) {
        // Flame tongue: anchored at its base, leans with the camera for readability.
        vec3 up = normalize(mix(vec3(0.0, 1.0, 0.0), camUp, 0.35));
        float flick = 1.0 + 0.10 * sin(t * 11.0 + seed * 31.0) + 0.06 * sin(t * 17.3 + seed * 7.0);
        float w = size * b.w * (1.0 + 0.06 * sin(t * 9.0 + seed * 13.0));
        world = pos + camRight * q.x * w + up * (q.y + 0.5) * size * flick;
    } else if (kind < 1.5) {
        float s = size * (1.0 + 0.07 * sin(t * 7.0 + seed * 5.0) + 0.04 * sin(t * 13.0 + seed));
        world = pos + camRight * q.x * s + camUp * q.y * s;
    } else if (kind < 2.5) {
        // Ember: rises, drifts and loops on its own clock (analytic — no CPU state).
        float rate = 0.55 + fract(seed * 7.13) * 0.55;
        phase = fract(t * rate + seed * 3.0);
        vec3 drift = vec3(sin(seed * 12.9), 0.0, cos(seed * 78.2)) * 0.35 * size * phase;
        drift.x += sin(t * 3.0 + seed * 9.0) * 0.05 * size;
        vec3 c = pos + drift + vec3(0.0, phase * size * 2.1 + size * 0.2, 0.0);
        float s = size * 0.075 * (1.0 - 0.55 * phase);
        world = c + camRight * q.x * s + camUp * q.y * s;
    } else if (kind < 3.5) {
        float rate = 0.16 + fract(seed * 3.7) * 0.08;
        phase = fract(t * rate + seed);
        vec3 c = pos + vec3(sin(seed * 4.1 + phase * 2.0) * 0.3 * phase, phase * size * 2.4,
                            cos(seed * 2.3) * 0.2 * phase) * size;
        float s = size * (0.30 + 0.85 * phase);
        world = c + camRight * q.x * s + camUp * q.y * s;
    } else {
        float s = size * (1.0 + 0.05 * sin(t * 8.0 + seed * 3.0));
        world = pos + vec3(q.x * s, 0.0, q.y * s);
    }
    gl_Position = p3d_ModelViewProjectionMatrix * vec4(world, 1.0);
    if (kind > 0.5 && kind < 1.5) {
        // Glow halo: pull toward the camera by ~its radius so the ground it
        // straddles never depth-clips a hard arc into the soft disc.
        vec4 v = p3d_ModelViewMatrix * vec4(world, 1.0);
        v.xyz += normalize(-v.xyz) * size * 0.55;
        gl_Position = p3d_ProjectionMatrix * v;
    }
    vUV = vec2(q.x * 2.0, q.y + 0.5);
    vParams = vec4(seed, b.y, kind, phase);
}
"""

FIRE_FRAGMENT = """#version 330
uniform float fireTime;
in vec2 vUV;
in vec4 vParams;
out vec4 fragColor;
float hash21(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
void main() {
    float seed = vParams.x;
    float inten = vParams.y;
    float kind = vParams.z;
    float phase = vParams.w;
    float t = fireTime;
    float r = length(vec2(vUV.x * 0.5, vUV.y - 0.5)) * 2.0;
    if (kind < 0.5) {
        vec2 p = vUV;
        float n1 = vnoise(vec2(p.x * 2.2 + seed * 17.0, p.y * 3.0 - t * 2.6 + seed * 5.0));
        float n2 = vnoise(vec2(p.x * 5.0 - seed * 9.0, p.y * 6.5 - t * 4.3));
        float n = n1 * 0.65 + n2 * 0.35;
        float sway = (n - 0.5) * 0.85 * p.y + sin(t * 3.1 + seed * 11.0) * 0.10 * p.y;
        float x = abs(p.x + sway);
        // Rounded foot (narrow, fading in from the fuel) -> widest low -> tapering tip.
        float width = 0.92 * pow(max(1.0 - p.y, 0.0), 0.62) * (0.80 + 0.40 * n)
                    * (0.55 + 0.45 * smoothstep(0.0, 0.28, p.y));
        float body = 1.0 - smoothstep(width * 0.30, width, x);
        float tip = 1.0 - smoothstep(0.42 + 0.42 * n, 1.0, p.y);
        float foot = smoothstep(0.0, 0.24, p.y + (n - 0.5) * 0.10);
        // Licking tongues: the upper flame tears into separate wisps.
        float tongues = smoothstep(0.18, 0.58, n2 * 0.75 + (1.0 - p.y) * 0.80);
        float f = body * tip * foot * tongues;
        if (f < 0.015) discard;
        float heat = f * (1.18 - p.y * 0.75);
        vec3 col = mix(vec3(0.62, 0.07, 0.02), vec3(1.0, 0.42, 0.05), smoothstep(0.06, 0.42, heat));
        col = mix(col, vec3(1.0, 0.80, 0.36), smoothstep(0.50, 0.86, heat));
        col = mix(col, vec3(1.0, 0.97, 0.82), smoothstep(0.86, 1.06, heat));
        float a = smoothstep(0.015, 0.22, f) * inten;
        fragColor = vec4(col * a * 1.2, a * 0.6);
    } else if (kind < 1.5) {
        if (r > 1.0) discard;
        float g = pow(1.0 - r, 2.0);
        float flick = 0.82 + 0.10 * sin(t * 9.0 + seed * 4.0) + 0.08 * sin(t * 15.0 + seed * 9.0);
        float a = g * 0.50 * inten * flick;
        // Tiny non-zero alpha: M_alpha drops alpha==0 fragments (implicit alpha test).
        fragColor = vec4(vec3(1.0, 0.52, 0.16) * a, a * 0.05);
    } else if (kind < 2.5) {
        if (r > 1.0) discard;
        float e = (1.0 - r) * (1.0 - phase) * inten;
        vec3 col = mix(vec3(1.0, 0.30, 0.04), vec3(1.0, 0.88, 0.45), 1.0 - phase);
        fragColor = vec4(col * e * 1.8, e * 0.05);
    } else if (kind < 3.5) {
        if (r > 1.0) discard;
        float s = pow(1.0 - r, 1.4);
        float a = s * smoothstep(0.0, 0.18, phase) * (1.0 - phase) * 0.55 * inten;
        fragColor = vec4(vec3(0.24, 0.22, 0.21) * a, a);
    } else {
        if (r > 1.0) discard;
        float g = pow(1.0 - r, 1.5);
        float flick = 0.80 + 0.12 * sin(t * 8.0 + seed * 3.0) + 0.08 * sin(t * 13.7);
        float a = g * 0.42 * inten * flick;
        fragColor = vec4(vec3(1.0, 0.50, 0.14) * a, a * 0.05);
    }
}
"""


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------


class FireVFXRenderer:
    """One instanced draw for every visible fire; repacks only on source change."""

    def __init__(self) -> None:
        self._node = None
        self._data = None
        self._initialized = False
        self._last_sources: tuple = ()
        self._count = 0
        self._anchor_cache: dict = {}
        self.uploads = 0

    def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        from panda3d.core import ColorBlendAttrib, Shader

        from game.graphics.instanced_vfx_renderer import _draw_node

        shader = Shader.make(Shader.SL_GLSL, FIRE_VERTEX, FIRE_FRAGMENT)
        self._node, self._data, _ = _draw_node("fire_vfx", MAX_FIRE_INSTANCES, FIRE_TEXELS, shader)
        self._node.set_shader_input("fireData", self._data)
        self._node.set_shader_input("fireTime", 0.0)
        self._node.set_attrib(ColorBlendAttrib.make(
            ColorBlendAttrib.M_add, ColorBlendAttrib.O_one, ColorBlendAttrib.O_one_minus_incoming_alpha))
        self._node.hide()
        self._initialized = True

    # -- source gathering ------------------------------------------------

    def _ambient_anchors(self, ent) -> list:
        """(x, y, z, size, key, kind) per fire piece of a prefab root; cached by transform."""
        pieces = getattr(ent, "_ks_fire_pieces", None)
        if not pieces:
            return []
        transform = (getattr(ent, "_ks_last_position", None), getattr(ent, "_ks_last_scale", None),
                     tuple(ent.get_pos()) if hasattr(ent, "get_pos") else None)
        cached = self._anchor_cache.get(id(ent))
        if cached and cached[0] is ent and cached[1] == transform:
            return cached[2]
        from ursina import scene

        anchors = []
        for index, (child, kind) in enumerate(pieces):
            try:
                bounds = child.get_tight_bounds(scene)
            except Exception:
                bounds = None
            if not bounds:
                continue
            lo, hi = bounds
            w = max(float(hi.x - lo.x), float(hi.z - lo.z))
            h = float(hi.y - lo.y)
            if kind == "brazier":
                y = float(hi.y) - h * 0.08
                size = max(0.16, min(0.7, w * 0.9))
            else:
                y = float(lo.y) + h * 0.40
                size = max(0.34, min(1.0, w * 0.95))
            cx, cz = float(lo.x + hi.x) * 0.5, float(lo.z + hi.z) * 0.5
            ground = None
            try:
                from game.graphics.terrain_height import get_terrain_height, is_initialized

                if is_initialized():
                    ground = float(get_terrain_height(cx, cz))
            except Exception:
                ground = None
            anchors.append((cx, y, cz, size,
                            f"{getattr(ent, '_ks_prefab_source', '')}:{index}:{transform[0]}", kind,
                            max(float(lo.y), ground if ground is not None else float(lo.y)) + 0.03))
        self._anchor_cache[id(ent)] = (ent, transform, anchors)
        return anchors

    def update(self, snapshot, frame, *, active_layer=0, building_entities=None,
               roof_fn=None, burning_enabled=True) -> None:
        if not FIRE_VFX_ON:
            return
        self._ensure_initialized()
        now = float(getattr(frame, "render_time_ms", 0.0) or 0.0) / 1000.0
        sources: list = []
        if int(active_layer) == 0:
            ents = building_entities or {}
            live = set()
            for ent in ents.values():
                if not getattr(ent, "_ks_fire_pieces", None):
                    continue
                live.add(id(ent))
                if not getattr(ent, "enabled", True):
                    continue
                for x, y, z, size, key, kind, ground_y in self._ambient_anchors(ent):
                    sources.append(("amb", round(x, 3), round(y, 3), round(z, 3), round(size, 3), key, kind,
                                    round(ground_y, 3)))
            for key in tuple(self._anchor_cache):
                if key not in live:
                    del self._anchor_cache[key]
            if burning_enabled:
                self._burning_sources(snapshot, sources, roof_fn)
        src = tuple(sources)
        if src != self._last_sources:
            self._last_sources = src
            self._pack(src)
        self._node.set_shader_input("fireTime", now % 3600.0)
        if self._count:
            self._node.set_instance_count(self._count)
            self._node.show()
        else:
            self._node.hide()

    def _burning_sources(self, snapshot, sources, roof_fn) -> None:
        from game.graphics.combat_feedback import visible_at
        from game.graphics.ursina_coords import SCALE, sim_px_to_world_xz

        world = getattr(snapshot, "world", None)
        for dto in getattr(snapshot, "building_dtos", ()):
            try:
                if not dto.is_constructed or dto.hp <= 0 or dto.max_hp <= 0:
                    continue
                ratio = float(dto.hp) / float(dto.max_hp)
                if ratio >= BURN_HP_RATIO:
                    continue
                if not visible_at(world, dto.center_x, dto.center_y, 0, 0):
                    continue
            except Exception:
                continue
            eid = str(dto.entity_id)
            wx, wz = sim_px_to_world_xz(dto.center_x, dto.center_y)
            roof = roof_fn(eid) if roof_fn is not None else None
            if roof is None:
                from game.graphics.terrain_height import get_terrain_height

                roof = get_terrain_height(wx, wz) + 1.2
            # Damage quantized to 5% steps: repack on visible severity changes only,
            # not on every hit (buildings under siege take damage every tick).
            sources.append(("burn", round(wx, 3), round(float(roof), 3), round(wz, 3),
                            round(float(dto.width) / SCALE, 3), round(float(dto.height) / SCALE, 3),
                            round(math.floor(ratio * 20.0) / 20.0, 2), eid))

    def _pack(self, sources) -> None:
        instances: list = []
        for src in sources:
            if src[0] == "amb":
                _, x, y, z, size, key, kind, ground_y = src
                instances.extend(campfire_instances(x, y, z, size, key, kind, ground_y=ground_y))
            else:
                _, x, roof, z, w, d, ratio, eid = src
                instances.extend(burning_instances(x, z, roof, w, d, ratio, eid))
        instances = instances[:MAX_FIRE_INSTANCES]
        if instances:
            buf = memoryview(self._data.modify_ram_image())
            for i, inst in enumerate(instances):
                struct.pack_into("8f", buf, i * 32, *inst)
            self.uploads += 1
        self._count = len(instances)

    def destroy(self) -> None:
        if self._node is not None:
            self._node.remove_node()
        self._node = None
        self._initialized = False
        self._anchor_cache.clear()
        self._last_sources = ()
        self._count = 0
