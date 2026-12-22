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

WK171: a burning building's fire anchors to its RENDERED structure (tight
bounds of its model pieces, low clutter and overlays excluded — see
``structure_fire_anchor``), seated in the upper body and pulled toward the
camera in the vertex shader so the building's own walls don't hide it; it used
to hang at the sim footprint centre above the entity's highest vertex.
"""
from __future__ import annotations

from functools import lru_cache
import math
import os
import struct
import zlib

import numpy as np

FIRE_VFX_ON: bool = str(os.environ.get("KINGDOM_FIRE_VFX", "1")).strip().lower() not in (
    "0", "false", "no", "off",
)

MAX_FIRE_INSTANCES = 1536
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


ROOF_SPOTS = 9      # most places one building burns at once


@lru_cache(maxsize=None)
def roof_spots(path: str) -> tuple:
    """Well spread points on the upper surfaces of a World Forge building, in its own metres."""
    from game.graphics.world_model_asset import LEAF, read_world_model
    from game.paths import PROJECT_ROOT

    model = read_world_model(PROJECT_ROOT / path)
    faces = model.indices.reshape(-1, 3)
    faces = faces[(model.vertices["surface"][faces[:, 0], 0] & LEAF) == 0]
    corners = model.vertices["vertex"][faces].astype(float)
    across = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = np.linalg.norm(across, axis=1)
    middle = corners.mean(1)
    lying = np.abs(across[:, 1]) > .45 * area
    roof = middle[lying & (area > .02) & (middle[:, 1] > .42 * corners[..., 1].max())]
    if not len(roof):
        return ()
    low, high = roof[:, [0, 2]].min(0), roof[:, [0, 2]].max(0)
    inside = np.abs(roof[:, [0, 2]] - (low + high) / 2) <= .36 * (high - low)       # not out on the eaves
    roof = roof[inside.all(1)] if inside.all(1).any() else roof
    chosen = [roof[np.argmax(roof[:, 1] - .3 * np.hypot(roof[:, 0], roof[:, 2]))]]
    reach = np.linalg.norm(roof - chosen[0], axis=1)
    while len(chosen) < ROOF_SPOTS and reach.max() > .5:       # always the point furthest from the fires so far
        chosen.append(roof[np.argmax(reach)])
        reach = np.minimum(reach, np.linalg.norm(roof - chosen[-1], axis=1))
    return tuple(map(tuple, chosen))


def _roof_fire(spots, width, depth, hp_ratio, key):
    severity = max(0.0, min(1.0, (BURN_HP_RATIO - float(hp_ratio)) / BURN_HP_RATIO))
    s = _seed(key)
    count = max(2, round(len(spots) * (.45 + .55 * severity)))
    size = (.62 + .40 * severity) * min(1.25, max(.75, min(width, depth) / 2.2))
    out = []
    middle = [sum(p[i] for p in spots) / len(spots) for i in range(3)]
    for i, (x, y, z) in enumerate(spots[:count]):
        own = (s + i * .381) % 1.0
        tall = size * (.6 + .75 * own)
        out.append((x, y - .10 * tall, z, tall, own, 1.0, KIND_FLAME, 1.05))
        out.append((x + .16 * tall, y - .10 * tall, z - .05, tall * .66, (own + .47) % 1.0, .95, KIND_FLAME, 1.15))
        out.append((x, y + .3 * tall, z, tall * 2.1, own, .55, KIND_GLOW, 1.0))
        out.append((x, y + .1, z, tall, own, 1.0, KIND_EMBER, 1.0))
        out.append((x, y + .1, z, tall, (own + .5) % 1.0, 1.0, KIND_EMBER, 1.0))
        out.append((x, y + .55 * tall, z, size * .95, (own + .29) % 1.0, 1.0, KIND_SMOKE, 1.0))
    for i in range(3):
        out.append((middle[0], middle[1] + .5 * size, middle[2], size * 1.35, (s + .33 * i) % 1.0, 1.0, KIND_SMOKE, 1.0))
    return out


FLAME_WIDTH = 0.62  # flame tongue width / height ratio for burning buildings


def burning_instances(cx, cz, roof_y, width_w, depth_w, hp_ratio, key, *, pull=0.0, spots=()):
    """Instances for a burning building: flames spread over its roof by damage.

    ``(cx, cz)`` / ``width_w`` x ``depth_w`` describe the burning body (WK171:
    the rendered structure, see ``structure_fire_anchor``); flames, embers and
    smoke spread over that ellipse, so a long body (inn, temple) burns along
    its length instead of in a disc sized by its short side.

    ``pull`` > 0 (WK171) seats the fire INSIDE the structure yet keeps it in
    view: the vertex shader moves those quads that far toward the camera along
    each vertex's own view ray — depth only, the on-screen position is exact —
    so the building's own walls/roof do not swallow its flames. It travels in
    the last instance float as ``-pull`` (that slot is the flame width ratio,
    always > 0, and unused by embers/smoke); ``pull == 0`` is the legacy layout.

    ``spots`` are points on the building's own roof (``roof_spots``). With them the fire
    burns there, more of them as the damage grows, and nothing has to be pulled forward.
    """
    if spots:
        return _roof_fire(spots, width_w, depth_w, hp_ratio, key)
    sev = max(0.0, min(1.0, (BURN_HP_RATIO - float(hp_ratio)) / BURN_HP_RATIO))
    s = _seed(key)
    span_x, span_z = max(0.6, float(width_w)), max(0.6, float(depth_w))
    span = min(span_x, span_z)
    n = 2 + int(round(sev * 2.0)) + (1 if width_w * depth_w > 5.0 else 0)
    size = (0.62 + 0.45 * sev) * min(1.35, max(0.8, span / 2.0))
    pull = max(0.0, float(pull))
    flame_w = -pull if pull > 0.0 else FLAME_WIDTH
    misc_w = -pull if pull > 0.0 else 1.0
    out = []
    for i in range(n):
        a = (i + s) / n * math.tau
        r = 0.12 + 0.18 * ((i * 0.618 + s) % 1.0)
        fx, fz = cx + math.cos(a) * r * span_x, cz + math.sin(a) * r * span_z
        fs = size * (0.75 + 0.5 * (((i + 1) * 0.381 + s) % 1.0))
        out.append((fx, roof_y - 0.12, fz, fs, (s + i * 0.173) % 1.0, 0.85 + 0.15 * sev, KIND_FLAME, flame_w))
    out.append((cx, roof_y + size * 0.3, cz, size * 3.4, s, 0.75 + 0.25 * sev, KIND_GLOW, 1.0))
    for i in range(6 + int(sev * 4)):
        out.append((cx + math.cos(i * 2.4) * span_x * 0.18, roof_y, cz + math.sin(i * 2.4) * span_z * 0.18,
                    size * 1.1, (s + 0.11 + i * 0.137) % 1.0, 1.0, KIND_EMBER, misc_w))
    for i in range(3):
        out.append((cx + (i - 1) * span_x * 0.15, roof_y + size * 0.8, cz, size * 1.4,
                    (s + 0.29 * i) % 1.0, 0.9, KIND_SMOKE, misc_w))
    return out


# WK171 (Sovereign playtest: "fire should appear more centered in the building
# structure — on windmills/farms ... it's like the fire isn't even associated
# with the building"). Burning fires used to anchor at the SIM footprint centre
# at the single highest vertex of the whole entity subtree (incl. the damage HP
# bar quad): a farm's windmill tower sits in one corner of its 3x2 footprint
# and its sail tip is the top, so the fire hung in the air beside/above it.
# Now the anchor comes from the rendered pieces' bounds.
STRUCTURE_TOP_FRAC = 0.5  # a piece is "structure" if its top reaches the upper half
SEAT_FRAC = 0.78          # flames seat at this fraction of the structure height
# View-ray pull (world units) for fire seated inside a structure: enough to clear
# the body's own near face from any camera yaw (~half its longest XZ extent,
# plus the pitch slack), capped so it never vaults far in front of the building.
PULL_FRAC, PULL_MIN, PULL_MAX = 0.65, 0.3, 2.0


def structure_fire_anchor(bounds):
    """Pure: rendered piece AABBs -> burning-fire anchor on the visual structure.

    ``bounds`` is an iterable of ``((lo_x, lo_y, lo_z), (hi_x, hi_y, hi_z))`` in
    world space, one per opaque model piece (overlays excluded by the caller).
    Low clutter (crops, fences, barrels, carts beside a tall body) is dropped:
    only pieces whose top reaches ``STRUCTURE_TOP_FRAC`` of the building height
    count. Returns ``(cx, seat_y, cz, width, depth, top_y)`` — the footprint-
    area-weighted centre of those pieces, the flame seat at ``SEAT_FRAC`` of the
    height (upper body / roof), and their XZ extents — or ``None``.
    """
    boxes = []
    for lo, hi in bounds or ():
        try:
            box = (float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2]))
        except (TypeError, ValueError, IndexError):
            continue
        if all(math.isfinite(v) for v in box) and box[3] >= box[0] and box[4] >= box[1] and box[5] >= box[2]:
            boxes.append(box)
    if not boxes:
        return None
    ground = min(b[1] for b in boxes)
    top = max(b[4] for b in boxes)
    height = top - ground
    cut = ground + STRUCTURE_TOP_FRAC * height
    body = [b for b in boxes if b[4] >= cut - 1e-6]
    wsum = sx = sz = 0.0
    for b in body:
        w = (b[3] - b[0] + 0.1) * (b[5] - b[2] + 0.1)
        wsum += w
        sx += w * (b[0] + b[3]) * 0.5
        sz += w * (b[2] + b[5]) * 0.5
    x0, x1 = min(b[0] for b in body), max(b[3] for b in body)
    z0, z1 = min(b[2] for b in body), max(b[5] for b in body)
    cx = min(x1, max(x0, sx / wsum))
    cz = min(z1, max(z0, sz / wsum))
    return (cx, ground + SEAT_FRAC * height, cz, x1 - x0, z1 - z0, top)


# Building overlay children that are not part of the rendered structure (the
# damage HP bar especially — it is a child quad 1.5 above the root).
_OVERLAY_ATTRS = ("_ks_hp_bar", "_ks_label", "_ks_hp_bg", "_ks_hp_fg", "_ks_name_label",
                  "_ks_gold_label", "_ks_rest_label", "_ks_tc_gold", "_ks_quest_marker")


def entity_piece_bounds(ent) -> list:
    """World AABBs of a building entity's opaque model pieces (overlays excluded)."""
    from ursina import scene

    skip = {id(getattr(ent, attr, None)) for attr in _OVERLAY_ATTRS}
    nodes = []
    if getattr(ent, "model", None) is not None:
        nodes.append(ent.model)  # single-mesh building (or sprite fallback quad)
    for child in list(getattr(ent, "children", ()) or ()):
        if id(child) in skip or getattr(child, "billboard", False):
            continue
        if getattr(child, "model", None) is None or not getattr(child, "enabled", True):
            continue
        nodes.append(child)
    out = []
    for node in nodes:
        try:
            bounds = node.get_tight_bounds(scene)
        except Exception:
            bounds = None
        if not bounds:
            continue
        lo, hi = bounds
        out.append(((lo.x, lo.y, lo.z), (hi.x, hi.y, hi.z)))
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
    // WK171: b.w < 0 marks a burning-structure instance; -b.w is its view-ray
    // pull (see burning_instances). Flames then use the fixed 0.62 width ratio.
    float pull = b.w < 0.0 ? -b.w : 0.0;
    if (kind < 0.5) {
        // Flame tongue: anchored at its base, leans with the camera for readability.
        vec3 up = normalize(mix(vec3(0.0, 1.0, 0.0), camUp, 0.35));
        float flick = 1.0 + 0.10 * sin(t * 11.0 + seed * 31.0) + 0.06 * sin(t * 17.3 + seed * 7.0);
        float w = size * (b.w > 0.0 ? b.w : 0.62) * (1.0 + 0.06 * sin(t * 9.0 + seed * 13.0));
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
    } else if (pull > 0.0) {
        // Structure fire seated inside the building: move each vertex along its
        // own view ray toward the eye (depth only — the projection is unchanged)
        // so the burning building's walls/roof don't swallow its flames.
        vec4 v = p3d_ModelViewMatrix * vec4(world, 1.0);
        v.xyz += normalize(-v.xyz) * pull;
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
float fbm(vec2 p) {
    return vnoise(p) * 0.54 + vnoise(p * 2.03 + 3.7) * 0.29 + vnoise(p * 4.1 + 9.2) * 0.17;
}
void main() {
    float seed = vParams.x;
    float inten = vParams.y;
    float kind = vParams.z;
    float phase = vParams.w;
    float t = fireTime;
    float r = length(vec2(vUV.x * 0.5, vUV.y - 0.5)) * 2.0;
    if (kind < 0.5) {
        // Fire is hot gas torn upwards: drawn-out noise rising through a body that narrows, with holes and loose
        // tatters near the top. The bed glows yellow, the ragged edges dull red.
        float y = vUV.y;
        vec2 q = vec2(vUV.x * 1.5 + seed * 17.0, y * 1.25 - t * 1.35 + seed * 5.0);
        q.x += (vnoise(vec2(q.x * 1.3, q.y * 1.1 + 7.0)) - 0.5) * 1.1 * y;
        float n = fbm(q * vec2(2.0, 1.45));
        float fine = fbm(q * vec2(5.5, 3.2) + 11.0);
        float x = vUV.x + (vnoise(vec2(seed * 31.0, y * 1.3 - t * 1.1)) - 0.5) * 0.9 * y;
        float half_width = 0.78 * (1.0 - 0.72 * y) * smoothstep(-0.10, 0.14, y);
        float body = 1.0 - abs(x) / max(half_width, 0.02);
        float f = body * 0.85 + (n - 0.5) * (0.9 + 1.7 * y) + (fine - 0.5) * 0.45 - y * 0.55 + 0.06;
        f *= smoothstep(1.0, 0.72, y) * smoothstep(0.0, 0.07, y) * smoothstep(1.0, 0.82, abs(vUV.x));
        if (f < 0.02) discard;
        float heat = f * (1.35 - 0.75 * y);
        vec3 col = mix(vec3(0.30, 0.035, 0.008), vec3(0.86, 0.22, 0.025), smoothstep(0.03, 0.26, heat));
        col = mix(col, vec3(1.0, 0.52, 0.10), smoothstep(0.24, 0.52, heat));
        col = mix(col, vec3(1.0, 0.82, 0.42), smoothstep(0.52, 0.95, heat));
        float a = smoothstep(0.02, 0.30, f) * inten;
        fragColor = vec4(col * a, a * 0.55);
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
        float curl = fbm(vUV * vec2(1.6, 3.2) + vec2(seed * 23.0, seed * 7.0 - t * 0.25));
        float s = smoothstep(0.30, 1.05, (1.0 - r) + curl * 0.75);
        float a = s * min(1.0, 3.0 * (1.0 - r)) * smoothstep(0.0, 0.18, phase) * (1.0 - phase) * 0.62 * inten;
        fragColor = vec4(mix(vec3(0.10, 0.09, 0.085), vec3(0.27, 0.25, 0.24), curl) * a, a);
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


FORGED_FIRE_SIZE = {"campfire": 0.85, "basket": 0.75}       # metres across


class FireVFXRenderer:
    """One instanced draw for every visible fire; repacks only on source change."""

    def __init__(self) -> None:
        self._node = None
        self._data = None
        self._initialized = False
        self._last_sources: tuple = ()
        self._count = 0
        self._anchor_cache: dict = {}
        self._burn_anchor_cache: dict = {}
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
        from panda3d.core import Point3
        from ursina import scene

        anchors = []
        for index, (child, kind, *spot) in enumerate(pieces):
            if spot:        # a World Forge model says where its fire burns
                x, y, z = scene.get_relative_point(child, Point3(*spot[0]))
                size = FORGED_FIRE_SIZE[kind] * child.get_scale(scene).get_y()
                anchors.append((x, y, z, size, f"{getattr(ent, '_ks_prefab_source', '')}:{index}:{transform[0]}",
                                "brazier" if kind == "basket" else kind, y + 0.02))
                continue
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
                self._burning_sources(snapshot, sources, roof_fn, building_entities)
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

    def _burn_anchor(self, eid, ent):
        """Visual-structure anchor for a burning building; cached by transform.

        Recomputed only when the entity object, its synced position/scale or its
        prefab changes (same dirty keys the building sync maintains), so the
        steady-state per-frame cost is one dict lookup per burning building.
        """
        key = (getattr(ent, "_ks_last_position", None), getattr(ent, "_ks_last_scale", None),
               getattr(ent, "_ks_prefab_path", None))
        cached = self._burn_anchor_cache.get(eid)
        if cached and cached[0] is ent and cached[1] == key:
            return cached[2]
        anchor = structure_fire_anchor(entity_piece_bounds(ent)), self._roof(ent)
        self._burn_anchor_cache[eid] = (ent, key, anchor)
        return anchor

    @staticmethod
    def _roof(ent) -> tuple:
        """The entity's ``roof_spots`` in the world; nothing for a building that is not one World Forge model."""
        for child in getattr(ent, "children", None) or ():
            path = getattr(child, "_ks_world_model", None)
            if path:
                from panda3d.core import Point3
                from ursina import scene

                spots = (scene.get_relative_point(child, Point3(*spot)) for spot in roof_spots(path))
                return tuple((round(p.x, 3), round(p.y, 3), round(p.z, 3)) for p in spots)
        return ()

    def _burning_sources(self, snapshot, sources, roof_fn, building_entities=None) -> None:
        from game.graphics.combat_feedback import visible_at
        from game.graphics.ursina_coords import SCALE, sim_px_to_world_xz

        world = getattr(snapshot, "world", None)
        ents = building_entities or {}
        burning = set()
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
            ent = ents.get(eid)
            anchor, spots = self._burn_anchor(eid, ent) if ent is not None else (None, ())
            if ent is not None:
                burning.add(eid)
            pull = 0.0
            if anchor is not None:
                # WK171: seat the fire on the rendered structure (see structure_fire_anchor).
                wx, roof, wz, w_w, d_w, _top = anchor
                pull = min(PULL_MAX, max(PULL_MIN, PULL_FRAC * max(w_w, d_w)))
            else:
                # No rendered entity yet (first frame) — legacy sim-footprint anchor.
                wx, wz = sim_px_to_world_xz(dto.center_x, dto.center_y)
                roof = roof_fn(eid) if roof_fn is not None else None
                if roof is None:
                    from game.graphics.terrain_height import get_terrain_height

                    roof = get_terrain_height(wx, wz) + 1.2
                w_w, d_w = float(dto.width) / SCALE, float(dto.height) / SCALE
            # Damage quantized to 5% steps: repack on visible severity changes only,
            # not on every hit (buildings under siege take damage every tick).
            sources.append(("burn", round(wx, 3), round(float(roof), 3), round(wz, 3),
                            round(float(w_w), 3), round(float(d_w), 3),
                            round(math.floor(ratio * 20.0) / 20.0, 2), eid, round(pull, 3), spots))
        if len(self._burn_anchor_cache) > len(burning):
            for key in tuple(self._burn_anchor_cache):
                if key not in burning:
                    del self._burn_anchor_cache[key]

    def _pack(self, sources) -> None:
        instances: list = []
        for src in sources:
            if src[0] == "amb":
                _, x, y, z, size, key, kind, ground_y = src
                instances.extend(campfire_instances(x, y, z, size, key, kind, ground_y=ground_y))
            else:
                _, x, roof, z, w, d, ratio, eid, pull, spots = src
                instances.extend(burning_instances(x, z, roof, w, d, ratio, eid, pull=pull, spots=spots))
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
        self._burn_anchor_cache.clear()
        self._last_sources = ()
        self._count = 0
