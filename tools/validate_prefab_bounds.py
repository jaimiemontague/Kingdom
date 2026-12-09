"""WK158 (W6) prefab bounds-vs-footprint validator — warn-first.

Reads every building prefab JSON under ``assets/prefabs/buildings/``, computes the
TRUE composed mesh bounds of each prefab (glTF/GLB accessor min/max + glTF node
transforms, under the authored per-piece transforms and the runtime pack extent
multiplier), replicates the runtime XZ auto-centering + footprint fit-scale from
``game/graphics/ursina_prefabs.py`` / ``ursina_entity_render_collab.py``, and reports
per-axis overhang beyond the declared ``footprint_tiles`` — per prefab and per
construction stage (each stage is its own prefab file).

Doors, ramps/stairs, flags/banners, roofs/overhangs and ground decals legitimately
differ from the wall box: pieces are CLASSIFIED (never resized) and overhang from
classified pieces is reported separately from structural overhang.

Warn-first contract (roadmap QA-track item 9):
  * default: exit 0 always (findings are printed as warnings/errors in the report);
  * ``--strict``: exit 1 if any error- or warn-level finding exists.

Also audits missing construction-stage ladders (``<stem>_build_20/50_v1.json``) for
constructible building types that already have a base prefab, and flags "thin"
stages (a stage file whose piece count or composed height exceeds its final prefab —
a stage should be a subset silhouette of the final building).

Ownership note (WK158 r1_15): authored by Agent 15 under the explicitly planned
15/12 shared QA item; ``tools/`` is Agent 12's domain — flagged for Agent 12 review.
The small building_type->file mapping below intentionally mirrors
``game/graphics/ursina_prefabs.py::_PREFAB_BUILDING_TYPE_TO_FILE`` (kept in sync by
review, not import, because importing that module pulls in ursina/window prc state).

Usage (PowerShell, repo root):
  .venv\\Scripts\\python.exe tools/validate_prefab_bounds.py --report
  .venv\\Scripts\\python.exe tools/validate_prefab_bounds.py --report --strict
  .venv\\Scripts\\python.exe tools/validate_prefab_bounds.py --prefab lair_v1 --report
  .venv\\Scripts\\python.exe tools/validate_prefab_bounds.py --json out.json
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREFAB_DIR = PROJECT_ROOT / "assets" / "prefabs" / "buildings"
MODELS_ROOT = PROJECT_ROOT / "assets" / "models"

# Mirrors game/graphics/ursina_prefabs.py (_PREFAB_FIT_INSET) — runtime fit inset.
PREFAB_FIT_INSET = 1.0

# Mirrors game/graphics/ursina_prefabs.py::_PREFAB_BUILDING_TYPE_TO_FILE (see module
# docstring for why this is a reviewed copy, not an import).
PREFAB_BUILDING_TYPE_TO_FILE: dict[str, str] = {
    "farm": "farm_v2.json",
    "food_stand": "food_stand_v2.json",
    "house": "peasant_house_small_v1.json",
    "inn": "inn_v2.json",
    "marketplace": "marketplace_v1.json",
    "blacksmith": "blacksmith_v1.json",
    "trading_post": "trading_post_v1.json",
    "ranger_guild": "ranger_guild_v1.json",
    "temple": "temple_v1.json",
    "temple_agrela": "temple_v1.json",
    "temple_dauros": "temple_v1.json",
    "temple_fervus": "temple_v1.json",
    "temple_krypta": "temple_v1.json",
    "temple_krolm": "temple_v1.json",
    "temple_helia": "temple_v1.json",
    "temple_lunord": "temple_v1.json",
    "palace": "castle_v1.json",
    "guardhouse": "guardhouse_v1.json",
}

# Lair building types short-circuit to lair prefabs at runtime (ursina_prefabs.py
# ``_resolve_prefab_path``); they are spawned pre-built, so no stage-ladder audit.
LAIR_TYPES = {"goblin_camp", "wolf_den", "skeleton_crypt", "spider_nest", "bandit_camp"}

# ---------------------------------------------------------------------------
# Piece classification (classify, don't resize — doors/ramps/flags/roofs differ)
# ---------------------------------------------------------------------------

_CLASS_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    # Foundation plinths intentionally embed below ground (the temple family's
    # slope-support system seats them at runtime); structural for XZ overhang,
    # exempt from the below-ground check.
    ("foundation", ("wall-block",)),
    ("door", ("door", "doorway", "gate")),
    ("ramp", ("stairs", "steps", "ramp", "ladder", "slope")),
    ("flag", ("banner", "flag")),
    ("roof", ("roof", "overhang", "chimney")),
    ("ground", ("road", "floor", "path", "patch-grass", "grass", "ground", "grave-border")),
    (
        "prop",
        (
            "barrel", "crate", "box", "cart", "bench", "lantern", "signpost", "sign",
            "tool-", "detail-", "bucket", "bottle", "pot", "urn", "candle", "pumpkin",
            "tent", "campfire", "bedroll", "workbench", "resource-", "fish", "stall",
            "rock", "stone", "tree", "pine", "trunk", "log", "shrub", "hedge", "fence",
            "statue", "pillar", "column", "gravestone", "cross", "coffin", "debris",
            "bone", "skull", "hay-bale", "lightpost", "fire-basket", "shovel", "wheel",
            "pulley", "mushroom", "obelisk", "altar", "cliff", "stump", "chest",
            "bricks", "planks", "poles", "water", "lily", "flower", "plant", "fountain",
        ),
    ),
]


def classify_piece(rel: str) -> str:
    """Return the visual role class for a piece model path (basename keywords)."""
    name = Path(str(rel).replace("\\", "/")).name.lower()
    for cls, keys in _CLASS_KEYWORDS:
        for k in keys:
            if k in name:
                return cls
    return "structural"


# ---------------------------------------------------------------------------
# glTF / GLB / OBJ model-local AABB extraction (stdlib only; accessor min/max)
# ---------------------------------------------------------------------------


def _mat4_identity() -> list[float]:
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def _mat4_mul(a: list[float], b: list[float]) -> list[float]:
    """Column-major 4x4 multiply: result = a @ b (glTF stores column-major)."""
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            s = 0.0
            for k in range(4):
                s += a[k * 4 + row] * b[col * 4 + k]
            out[col * 4 + row] = s
    return out


def _mat4_from_trs(node: dict) -> list[float]:
    if "matrix" in node:
        return [float(v) for v in node["matrix"]]
    t = node.get("translation", [0.0, 0.0, 0.0])
    q = node.get("rotation", [0.0, 0.0, 0.0, 1.0])  # x, y, z, w
    s = node.get("scale", [1.0, 1.0, 1.0])
    x, y, z, w = (float(v) for v in q)
    # Rotation matrix from quaternion (column-major 3x3 embedded in 4x4).
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    r = [
        1 - 2 * (yy + zz), 2 * (xy + wz), 2 * (xz - wy),
        2 * (xy - wz), 1 - 2 * (xx + zz), 2 * (yz + wx),
        2 * (xz + wy), 2 * (yz - wx), 1 - 2 * (xx + yy),
    ]
    sx, sy, sz = (float(v) for v in s)
    m = _mat4_identity()
    # columns = rotation columns scaled
    m[0], m[1], m[2] = r[0] * sx, r[1] * sx, r[2] * sx
    m[4], m[5], m[6] = r[3] * sy, r[4] * sy, r[5] * sy
    m[8], m[9], m[10] = r[6] * sz, r[7] * sz, r[8] * sz
    m[12], m[13], m[14] = (float(v) for v in t)
    return m


def _mat4_xform_point(m: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


class AABB:
    __slots__ = ("mn", "mx")

    def __init__(self) -> None:
        self.mn = [math.inf, math.inf, math.inf]
        self.mx = [-math.inf, -math.inf, -math.inf]

    def add_point(self, p: tuple[float, float, float]) -> None:
        for i in range(3):
            if p[i] < self.mn[i]:
                self.mn[i] = p[i]
            if p[i] > self.mx[i]:
                self.mx[i] = p[i]

    def add_aabb_transformed(self, mn, mx, mat: list[float] | None) -> None:
        corners = [
            (mn[0], mn[1], mn[2]), (mn[0], mn[1], mx[2]),
            (mn[0], mx[1], mn[2]), (mn[0], mx[1], mx[2]),
            (mx[0], mn[1], mn[2]), (mx[0], mn[1], mx[2]),
            (mx[0], mx[1], mn[2]), (mx[0], mx[1], mx[2]),
        ]
        for c in corners:
            self.add_point(_mat4_xform_point(mat, c) if mat is not None else c)

    @property
    def valid(self) -> bool:
        return self.mn[0] <= self.mx[0]


def _read_glb_json_and_bin(path: Path) -> tuple[dict, bytes | None]:
    data = path.read_bytes()
    if data[:4] == b"glTF":
        _magic, _version, _length = struct.unpack_from("<4sII", data, 0)
        offset = 12
        gltf_json: dict | None = None
        bin_chunk: bytes | None = None
        while offset + 8 <= len(data):
            chunk_len, chunk_type = struct.unpack_from("<I4s", data, offset)
            offset += 8
            chunk = data[offset : offset + chunk_len]
            offset += chunk_len
            # 4-byte alignment padding is included in chunk_len per spec.
            if chunk_type == b"JSON":
                gltf_json = json.loads(chunk.decode("utf-8"))
            elif chunk_type == b"BIN\x00":
                bin_chunk = chunk
        if gltf_json is None:
            raise ValueError(f"GLB file has no JSON chunk: {path}")
        return gltf_json, bin_chunk
    # Text glTF.
    return json.loads(data.decode("utf-8")), None


_COMPONENT_FMT = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
_COMPONENT_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}


def _accessor_min_max(
    gltf: dict, accessor_idx: int, bin_chunk: bytes | None, path: Path
) -> tuple[list[float], list[float]] | None:
    acc = gltf["accessors"][accessor_idx]
    if acc.get("min") is not None and acc.get("max") is not None:
        return [float(v) for v in acc["min"]], [float(v) for v in acc["max"]]
    # Fallback: scan the buffer (rare — glTF spec requires min/max for POSITION).
    if acc.get("type") != "VEC3":
        return None
    bv = gltf["bufferViews"][acc["bufferView"]]
    buf = gltf["buffers"][bv.get("buffer", 0)]
    if bin_chunk is not None and "uri" not in buf:
        raw = bin_chunk
    else:
        uri = buf.get("uri", "")
        if uri.startswith("data:"):
            import base64

            raw = base64.b64decode(uri.split(",", 1)[1])
        else:
            raw = (path.parent / uri).read_bytes()
    comp = acc["componentType"]
    fmt = _COMPONENT_FMT[comp]
    csize = _COMPONENT_SIZE[comp]
    count = int(acc["count"])
    stride = bv.get("byteStride") or (csize * 3)
    base = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    mn = [math.inf] * 3
    mx = [-math.inf] * 3
    for i in range(count):
        off = base + i * stride
        x, y, z = struct.unpack_from("<3" + fmt, raw, off)
        for j, v in enumerate((float(x), float(y), float(z))):
            mn[j] = min(mn[j], v)
            mx[j] = max(mx[j], v)
    return mn, mx


def _gltf_model_aabb(path: Path) -> AABB:
    gltf, bin_chunk = _read_glb_json_and_bin(path)
    out = AABB()
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])

    def walk(node_idx: int, parent_mat: list[float]) -> None:
        node = nodes[node_idx]
        mat = _mat4_mul(parent_mat, _mat4_from_trs(node))
        mesh_idx = node.get("mesh")
        if mesh_idx is not None:
            for prim in meshes[mesh_idx].get("primitives", []):
                pos_acc = (prim.get("attributes") or {}).get("POSITION")
                if pos_acc is None:
                    continue
                mm = _accessor_min_max(gltf, pos_acc, bin_chunk, path)
                if mm is not None:
                    out.add_aabb_transformed(mm[0], mm[1], mat)
        for child in node.get("children", []):
            walk(child, mat)

    scenes = gltf.get("scenes")
    if scenes:
        scene = gltf.get("scene", 0)
        roots = scenes[scene].get("nodes", [])
    else:
        roots = list(range(len(nodes)))
    for r in roots:
        walk(r, _mat4_identity())
    if not out.valid and meshes:
        # No scene graph — take raw accessor bounds.
        for mesh in meshes:
            for prim in mesh.get("primitives", []):
                pos_acc = (prim.get("attributes") or {}).get("POSITION")
                if pos_acc is None:
                    continue
                mm = _accessor_min_max(gltf, pos_acc, bin_chunk, path)
                if mm is not None:
                    out.add_aabb_transformed(mm[0], mm[1], None)
    return out


def _obj_model_aabb(path: Path) -> AABB:
    out = AABB()
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                parts = line.split()
                if len(parts) >= 4:
                    try:
                        out.add_point((float(parts[1]), float(parts[2]), float(parts[3])))
                    except ValueError:
                        continue
    return out


_MODEL_AABB_CACHE: dict[str, tuple[list[float], list[float]] | None] = {}


def model_local_aabb(rel: str) -> tuple[list[float], list[float]] | None:
    """Model-local AABB for ``assets/models/<rel>`` (cached), or None if unreadable."""
    key = str(rel)
    if key in _MODEL_AABB_CACHE:
        return _MODEL_AABB_CACHE[key]
    path = MODELS_ROOT / rel
    result: tuple[list[float], list[float]] | None = None
    try:
        if path.suffix.lower() in (".glb", ".gltf"):
            box = _gltf_model_aabb(path)
        elif path.suffix.lower() == ".obj":
            box = _obj_model_aabb(path)
        else:
            box = AABB()
        if box.valid:
            result = (box.mn, box.mx)
    except Exception:
        result = None
    _MODEL_AABB_CACHE[key] = result
    return result


# ---------------------------------------------------------------------------
# Piece transform — engine-exact Euler via panda3d compose_matrix (CS_yup_left)
# ---------------------------------------------------------------------------


def piece_matrix(pos, rot, scale) -> list[float]:
    """Column-major world matrix for a prefab piece, matching the Ursina runtime.

    Ursina maps ``Entity.rotation=(rx,ry,rz)`` to Panda HPR ``(-ry,-rx,rz)`` in the
    ``y-up-left`` coordinate system (ursina/entity.py rotation_setter +
    window.py 'coordinate-system y-up-left'). We use panda3d's compose_matrix with
    CS_yup_left so piece rotation math is engine-exact. Note: the source GLB mesh
    is measured in glTF space (right-handed y-up); the glTF->Panda handedness
    conversion can mirror WHICH side an asymmetric mesh overhangs, but per-axis
    overhang magnitudes are unaffected (warn-first tool; documented caveat).
    """
    from panda3d.core import CS_yup_left, LMatrix4f, LVecBase3f, compose_matrix

    m = LMatrix4f()
    compose_matrix(
        m,
        LVecBase3f(float(scale[0]), float(scale[1]), float(scale[2])),
        LVecBase3f(0.0, 0.0, 0.0),  # shear
        LVecBase3f(-float(rot[1]), -float(rot[0]), float(rot[2])),  # hpr
        LVecBase3f(float(pos[0]), float(pos[1]), float(pos[2])),
        CS_yup_left,
    )
    # Panda LMatrix4f is row-major with row-vector convention (p' = p * M);
    # convert to our column-major column-vector layout: same memory order works
    # because (p*M)_j = sum_i p_i M[i][j]  <=>  column-major col i row j = M[i][j].
    out = [0.0] * 16
    for i in range(4):
        for j in range(4):
            out[i * 4 + j] = m.get_cell(i, j)
    return out


def _pack_extent_multiplier(rel: str) -> float:
    """Runtime per-pack uniform scale (authoritative import; safe headless)."""
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        from game.graphics.kenney_material import pack_extent_multiplier_for_rel

        return float(pack_extent_multiplier_for_rel(rel))
    except Exception:
        return 1.0


# ---------------------------------------------------------------------------
# Prefab analysis
# ---------------------------------------------------------------------------


@dataclass
class Finding:
    severity: str  # "error" | "warn" | "info"
    code: str
    message: str
    prefab: str


@dataclass
class PrefabReport:
    file: str
    prefab_id: str = ""
    building_type: str = ""
    stage: str = "final"
    footprint: tuple[float, float] = (0.0, 0.0)
    config_footprint: tuple[int, int] | None = None
    piece_count: int = 0
    effective_wd: tuple[float, float] = (0.0, 0.0)
    fit_scale: tuple[float, float] = (0.0, 0.0)
    bounds_tiles: dict[str, float] = field(default_factory=dict)
    overhang_tiles: dict[str, float] = field(default_factory=dict)
    structural_overhang_tiles: dict[str, float] = field(default_factory=dict)
    y_min: float = 0.0
    y_max: float = 0.0
    worst_pieces: list[dict] = field(default_factory=list)
    skipped_pieces: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "file": self.file,
            "prefab_id": self.prefab_id,
            "building_type": self.building_type,
            "stage": self.stage,
            "footprint_tiles": list(self.footprint),
            "config_footprint_tiles": list(self.config_footprint) if self.config_footprint else None,
            "piece_count": self.piece_count,
            "effective_wd": list(self.effective_wd),
            "fit_scale": list(self.fit_scale),
            "bounds_tiles": self.bounds_tiles,
            "overhang_tiles": self.overhang_tiles,
            "structural_overhang_tiles": self.structural_overhang_tiles,
            "y_min": self.y_min,
            "y_max": self.y_max,
            "worst_pieces": self.worst_pieces,
            "skipped_pieces": self.skipped_pieces,
        }


def _stage_of(stem: str) -> str:
    if "_build_20_" in stem or stem.endswith("_build_20"):
        return "build_20"
    if "_build_50_" in stem or stem.endswith("_build_50"):
        return "build_50"
    if stem.startswith("plot_"):
        return "plot"
    return "final"


def _config_footprint(building_type: str) -> tuple[int, int] | None:
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        import config  # noqa: PLC0415

        size = config.BUILDING_SIZES.get(building_type)
        if size:
            return (int(size[0]), int(size[1]))
    except Exception:
        return None
    return None


def analyze_prefab(
    path: Path,
    *,
    structural_warn_tiles: float = 0.25,
    classified_warn_tiles: float = 0.75,
    below_ground_warn: float = 0.25,
) -> tuple[PrefabReport, list[Finding]]:
    """Compute composed bounds + overhang report for one prefab JSON."""
    findings: list[Finding] = []
    rep = PrefabReport(file=path.name)
    rep.stage = _stage_of(path.stem)

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # malformed JSON
        findings.append(Finding("error", "prefab_json_invalid", f"{path.name}: {e}", path.name))
        return rep, findings

    rep.prefab_id = str(raw.get("prefab_id", ""))
    rep.building_type = str(raw.get("building_type", ""))
    ft = raw.get("footprint_tiles") or [1, 1]
    try:
        fw, fd = float(ft[0]), float(ft[1])
    except (TypeError, ValueError, IndexError):
        findings.append(
            Finding("error", "footprint_invalid", f"{path.name}: footprint_tiles invalid: {ft!r}", path.name)
        )
        fw = fd = 1.0
    rep.footprint = (fw, fd)

    # Cross-check declared footprint vs config.BUILDING_SIZES (stage files inherit
    # the final footprint; plots use synthetic types — skip those).
    if rep.stage == "final" and rep.building_type and not rep.building_type.startswith("plot_"):
        cfg_ft = _config_footprint(rep.building_type)
        rep.config_footprint = cfg_ft
        if cfg_ft is not None and (int(fw), int(fd)) != cfg_ft:
            findings.append(
                Finding(
                    "warn",
                    "footprint_mismatch_config",
                    f"{path.name}: declared footprint {int(fw)}x{int(fd)} != config.BUILDING_SIZES"
                    f" {cfg_ft[0]}x{cfg_ft[1]} for '{rep.building_type}'",
                    path.name,
                )
            )

    pieces = raw.get("pieces") or []
    rep.piece_count = len(pieces)
    if not pieces:
        findings.append(Finding("warn", "pieces_empty", f"{path.name}: no pieces", path.name))
        return rep, findings

    # Runtime cluster math (mirror of _load_prefab_instance): centroid/spread from
    # piece POSITIONS only — this is exactly why mesh extents can overhang.
    xs = [float((p.get("pos") or [0, 0, 0])[0]) for p in pieces]
    zs = [float((p.get("pos") or [0, 0, 0])[2]) for p in pieces]
    centroid_x = (min(xs) + max(xs)) * 0.5
    centroid_z = (min(zs) + max(zs)) * 0.5
    spread_x = max(xs) - min(xs)
    spread_z = max(zs) - min(zs)
    authored_w, authored_d = fw, fd
    effective_w = max(float(authored_w), spread_x + 1.0)
    effective_d = max(float(authored_d), spread_z + 1.0)
    kx = (fw / max(effective_w, 1e-6)) * PREFAB_FIT_INSET
    kz = (fd / max(effective_d, 1e-6)) * PREFAB_FIT_INSET
    rep.effective_wd = (effective_w, effective_d)
    rep.fit_scale = (kx, kz)

    total = AABB()
    structural = AABB()
    per_piece: list[dict] = []

    for i, piece in enumerate(pieces):
        rel = str(piece.get("model", "")).replace("\\", "/").lstrip("/")
        if not rel:
            findings.append(Finding("error", "piece_model_empty", f"{path.name}: pieces[{i}] has no model", path.name))
            continue
        abs_model = MODELS_ROOT / rel
        if not abs_model.is_file():
            findings.append(
                Finding("error", "piece_model_missing", f"{path.name}: pieces[{i}] model not found: {rel}", path.name)
            )
            rep.skipped_pieces.append(rel)
            continue
        mm = model_local_aabb(rel)
        if mm is None:
            findings.append(
                Finding("error", "piece_model_unreadable", f"{path.name}: pieces[{i}] unreadable mesh: {rel}", path.name)
            )
            rep.skipped_pieces.append(rel)
            continue
        ppos = piece.get("pos") or [0, 0, 0]
        prot = piece.get("rot") or [0, 0, 0]
        psc = piece.get("scale") or [1, 1, 1]
        pf = _pack_extent_multiplier(rel)
        scale = (float(psc[0]) * pf, float(psc[1]) * pf, float(psc[2]) * pf)
        mat = piece_matrix(ppos, prot, scale)
        box = AABB()
        box.add_aabb_transformed(mm[0], mm[1], mat)
        cls = classify_piece(rel)
        # Piece bounds in FITTED tile space, relative to footprint center.
        px0 = (box.mn[0] - centroid_x) * kx
        px1 = (box.mx[0] - centroid_x) * kx
        pz0 = (box.mn[2] - centroid_z) * kz
        pz1 = (box.mx[2] - centroid_z) * kz
        over = max(
            0.0,
            max(px1 - fw / 2.0, -px0 - fw / 2.0, pz1 - fd / 2.0, -pz0 - fd / 2.0),
        )
        per_piece.append(
            {
                "model": rel,
                "class": cls,
                "overhang_tiles": round(over, 3),
                "y_min": round(box.mn[1], 3),
                "y_max": round(box.mx[1], 3),
            }
        )
        total.add_aabb_transformed(box.mn, box.mx, None)
        if cls in ("structural", "foundation"):
            structural.add_aabb_transformed(box.mn, box.mx, None)

        # Below-ground check (Y is NOT fit-scaled at runtime; ground = y 0 + anchor).
        if box.mn[1] < -below_ground_warn and cls not in ("ground", "door", "ramp", "foundation"):
            findings.append(
                Finding(
                    "warn",
                    "piece_below_ground",
                    f"{path.name}: pieces[{i}] ({rel}, {cls}) dips {abs(box.mn[1]):.2f} units below"
                    f" the ground anchor",
                    path.name,
                )
            )

    if not total.valid:
        findings.append(Finding("warn", "no_measurable_pieces", f"{path.name}: no measurable pieces", path.name))
        return rep, findings

    def overhang_dict(box: AABB) -> dict[str, float]:
        x0 = (box.mn[0] - centroid_x) * kx
        x1 = (box.mx[0] - centroid_x) * kx
        z0 = (box.mn[2] - centroid_z) * kz
        z1 = (box.mx[2] - centroid_z) * kz
        return {
            "x_neg": round(max(0.0, -x0 - fw / 2.0), 3),
            "x_pos": round(max(0.0, x1 - fw / 2.0), 3),
            "z_neg": round(max(0.0, -z0 - fd / 2.0), 3),
            "z_pos": round(max(0.0, z1 - fd / 2.0), 3),
        }

    rep.bounds_tiles = {
        "x_min": round((total.mn[0] - centroid_x) * kx, 3),
        "x_max": round((total.mx[0] - centroid_x) * kx, 3),
        "z_min": round((total.mn[2] - centroid_z) * kz, 3),
        "z_max": round((total.mx[2] - centroid_z) * kz, 3),
    }
    rep.y_min = round(total.mn[1], 3)
    rep.y_max = round(total.mx[1], 3)
    rep.overhang_tiles = overhang_dict(total)
    rep.structural_overhang_tiles = overhang_dict(structural) if structural.valid else {
        "x_neg": 0.0, "x_pos": 0.0, "z_neg": 0.0, "z_pos": 0.0,
    }
    per_piece.sort(key=lambda d: d["overhang_tiles"], reverse=True)
    rep.worst_pieces = per_piece[:3]

    worst_structural = max(rep.structural_overhang_tiles.values())
    worst_total = max(rep.overhang_tiles.values())
    if worst_structural > structural_warn_tiles:
        findings.append(
            Finding(
                "warn",
                "structural_overhang",
                f"{path.name}: STRUCTURAL pieces overhang footprint by {worst_structural:.2f} tiles"
                f" (warn > {structural_warn_tiles})",
                path.name,
            )
        )
    elif worst_total > classified_warn_tiles:
        findings.append(
            Finding(
                "warn",
                "classified_overhang_large",
                f"{path.name}: classified pieces (doors/roofs/props/...) overhang footprint by"
                f" {worst_total:.2f} tiles (warn > {classified_warn_tiles})",
                path.name,
            )
        )
    elif worst_total > 0.0:
        findings.append(
            Finding(
                "info",
                "classified_overhang",
                f"{path.name}: overhang {worst_total:.2f} tiles from classified pieces only (OK)",
                path.name,
            )
        )
    return rep, findings


# ---------------------------------------------------------------------------
# Stage-ladder audit (missing/thin construction stages)
# ---------------------------------------------------------------------------


def _stage_candidates(base: Path, stage: str) -> list[Path]:
    """Mirror of ursina_prefabs.py::_stage_prefab_path_candidates (reviewed copy)."""
    import re

    stem = base.stem
    out: list[Path] = []
    seen: set[str] = set()

    def add(p: Path) -> None:
        if str(p) not in seen:
            seen.add(str(p))
            out.append(p)

    add(PREFAB_DIR / f"{stem}_build_{stage}_v1.json")
    m = re.match(r"^(.+)_v(\d+)$", stem)
    if m:
        core, ver = m.group(1), m.group(2)
        add(PREFAB_DIR / f"{core}_build_{stage}_v{ver}.json")
        add(PREFAB_DIR / f"{core}_build_{stage}_v1.json")
    return out


def audit_stage_ladders(reports: dict[str, PrefabReport]) -> list[Finding]:
    """Missing build_20/build_50 ladders for constructible types; thin-stage checks."""
    findings: list[Finding] = []
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        import config  # noqa: PLC0415

        sizes = dict(config.BUILDING_SIZES)
    except Exception:
        sizes = {}

    seen_types: set[str] = set()
    for bts in sorted(sizes):
        if bts in LAIR_TYPES or bts.startswith("poi_") or bts in ("castle",):
            continue
        filename = PREFAB_BUILDING_TYPE_TO_FILE.get(bts) or f"{bts}_v1.json"
        base = PREFAB_DIR / filename
        if not base.is_file() or filename in seen_types:
            continue
        seen_types.add(filename)
        for stage in ("20", "50"):
            if not any(p.is_file() for p in _stage_candidates(base, stage)):
                findings.append(
                    Finding(
                        "warn",
                        "missing_stage_ladder",
                        f"{filename}: no build_{stage} stage prefab for constructible type"
                        f" '{bts}' (candidates: {', '.join(p.name for p in _stage_candidates(base, stage))})",
                        filename,
                    )
                )
        # Thin-stage checks: a stage should not out-build its final prefab.
        base_rep = reports.get(base.name)
        if base_rep is None:
            continue
        for stage in ("20", "50"):
            hit = next((p for p in _stage_candidates(base, stage) if p.is_file()), None)
            if hit is None:
                continue
            srep = reports.get(hit.name)
            if srep is None:
                continue
            if srep.piece_count > base_rep.piece_count:
                findings.append(
                    Finding(
                        "warn",
                        "stage_thicker_than_final",
                        f"{hit.name}: stage has MORE pieces ({srep.piece_count}) than final"
                        f" {base.name} ({base_rep.piece_count})",
                        hit.name,
                    )
                )
            if srep.y_max > base_rep.y_max + 0.15:
                findings.append(
                    Finding(
                        "warn",
                        "stage_taller_than_final",
                        f"{hit.name}: stage composed height {srep.y_max:.2f} exceeds final"
                        f" {base.name} height {base_rep.y_max:.2f}",
                        hit.name,
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def run(
    prefab_names: list[str] | None,
    *,
    strict: bool,
    report: bool,
    json_out: Path | None,
    prefab_dir: Path | None = None,
    structural_warn_tiles: float = 0.25,
    classified_warn_tiles: float = 0.75,
) -> int:
    pdir = prefab_dir or PREFAB_DIR
    paths = sorted(pdir.glob("*.json"))
    if prefab_names:
        wanted = {n.removesuffix(".json") for n in prefab_names}
        paths = [p for p in paths if p.stem in wanted]
        missing = wanted - {p.stem for p in paths}
        for m in sorted(missing):
            print(f"[validate_prefab_bounds] ERROR: prefab not found: {m}")
            return 2

    all_findings: list[Finding] = []
    reports: dict[str, PrefabReport] = {}
    for path in paths:
        rep, findings = analyze_prefab(
            path,
            structural_warn_tiles=structural_warn_tiles,
            classified_warn_tiles=classified_warn_tiles,
        )
        reports[path.name] = rep
        all_findings.extend(findings)

    if prefab_names is None and prefab_dir is None:
        # Full-tree run: also audit construction-stage ladders.
        all_findings.extend(audit_stage_ladders(reports))

    errors = [f for f in all_findings if f.severity == "error"]
    warns = [f for f in all_findings if f.severity == "warn"]
    infos = [f for f in all_findings if f.severity == "info"]

    if report:
        # Group by prefab family (stem without stage suffix) for per-stage reading.
        print(f"[validate_prefab_bounds] scanned {len(paths)} prefab JSONs under {pdir}")
        print(
            f"[validate_prefab_bounds] thresholds: structural>{structural_warn_tiles} tiles,"
            f" classified>{classified_warn_tiles} tiles (per side, fitted tile space)"
        )
        header = (
            f"{'prefab':44s} {'stage':9s} {'ft':7s} {'pieces':6s} "
            f"{'overhang(all) x-/x+/z-/z+':26s} {'overhang(structural)':22s} {'y_min':6s}"
        )
        print(header)
        print("-" * len(header))
        for name in sorted(reports, key=lambda n: (n.replace("_build_20", "~1").replace("_build_50", "~2"))):
            r = reports[name]
            ov = r.overhang_tiles or {}
            so = r.structural_overhang_tiles or {}

            def fmt(d: dict) -> str:
                if not d:
                    return "-"
                return "/".join(f"{d.get(k, 0.0):.2f}" for k in ("x_neg", "x_pos", "z_neg", "z_pos"))

            print(
                f"{name:44s} {r.stage:9s} {int(r.footprint[0])}x{int(r.footprint[1]):<5d} "
                f"{r.piece_count:<6d} {fmt(ov):26s} {fmt(so):22s} {r.y_min:<6.2f}"
            )
        print()
        for f in errors:
            print(f"  ERROR [{f.code}] {f.message}")
        for f in warns:
            print(f"  WARN  [{f.code}] {f.message}")
        for f in infos:
            print(f"  info  [{f.code}] {f.message}")
        print(
            f"[validate_prefab_bounds] findings: {len(errors)} errors, {len(warns)} warnings,"
            f" {len(infos)} info"
        )

    if json_out is not None:
        payload = {
            "prefab_dir": str(pdir),
            "thresholds": {
                "structural_warn_tiles": structural_warn_tiles,
                "classified_warn_tiles": classified_warn_tiles,
            },
            "reports": {k: v.to_json() for k, v in sorted(reports.items())},
            "findings": [
                {"severity": f.severity, "code": f.code, "message": f.message, "prefab": f.prefab}
                for f in all_findings
            ],
            "summary": {"errors": len(errors), "warnings": len(warns), "info": len(infos)},
        }
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"[validate_prefab_bounds] wrote JSON report: {json_out}")

    if strict and (errors or warns):
        print("[validate_prefab_bounds] STRICT: failing on warnings/errors")
        return 1
    # Warn-first: exit 0 (QA-track item 9 — the tool must never block before W6).
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prefab bounds-vs-footprint validator (warn-first, WK158).")
    ap.add_argument("--prefab", action="append", help="limit to prefab id(s) / filename stem(s)")
    ap.add_argument("--strict", action="store_true", help="exit 1 on any warning or error")
    ap.add_argument("--report", action="store_true", help="print per-prefab table + findings")
    ap.add_argument("--json", type=Path, default=None, help="write machine-readable JSON report")
    ap.add_argument("--prefab-dir", type=Path, default=None, help="override prefab directory (tests)")
    ap.add_argument("--structural-warn-tiles", type=float, default=0.25)
    ap.add_argument("--classified-warn-tiles", type=float, default=0.75)
    ns = ap.parse_args(argv)
    if not (ns.report or ns.json or ns.strict):
        ns.report = True
    return run(
        ns.prefab,
        strict=bool(ns.strict),
        report=bool(ns.report),
        json_out=ns.json,
        prefab_dir=ns.prefab_dir,
        structural_warn_tiles=float(ns.structural_warn_tiles),
        classified_warn_tiles=float(ns.classified_warn_tiles),
    )


if __name__ == "__main__":
    raise SystemExit(main())
