"""Prefab resolution, construction staging, and prefab JSON instantiation (WK41 mechanical split)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import config
from ursina import Entity, Vec3

from game.graphics.ursina_environment import PROJECT_ROOT

_PREFAB_BUILDINGS_DIR = PROJECT_ROOT / "assets" / "prefabs" / "buildings"

H_CASTLE = 2.2
H_BUILDING_3X3 = 1.6
H_BUILDING_2X2 = 1.4
H_BUILDING_1X1 = 0.9
H_LAIR = 1.0

BUILDING_3D_HOUSE_XZ_INSET = 0.88
BUILDING_3D_CASTLE_XZ_INSET = 0.98
BUILDING_3D_LAIR_XZ_INSET = 0.94

_PREFAB_FIT_INSET = 1.0

_PREFAB_BUILDING_TYPE_TO_FILE: dict[str, str] = {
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

# WK158 W6 (KINGDOM_ENV_PREFAB_VARIANTS, default on — Agent 15's frozen
# wk158 deliverable, round r1_15_prefab_authoring): guild identity variants
# (_v2 = v1 pieces verbatim + appended identity props). Construction stages
# resolve through the shared *_build_20/50_v1 ladders via the existing
# ``_stage_prefab_path_candidates`` core fallback (warrior_guild_v2 ->
# warrior_guild_build_20_v1.json).
_PREFAB_GUILD_V2_OVERRIDES: dict[str, str] = {
    "warrior_guild": "warrior_guild_v2.json",
    "rogue_guild": "rogue_guild_v2.json",
    "ranger_guild": "ranger_guild_v2.json",
    "wizard_guild": "wizard_guild_v2.json",
}

# Deterministic peasant-house variants (same 1x1 footprint). Picked by a
# graphics-local hash of the building GRID position — render-only, never sim
# RNG — so a given house keeps its look for the whole session and across
# re-syncs.
_PREFAB_HOUSE_VARIANTS: tuple[str, ...] = (
    "peasant_house_small_v1.json",
    "peasant_house_small_b_v1.json",
    "peasant_house_small_c_v1.json",
)

_ENV_PREFAB_VARIANTS_ON: bool | None = None


def _prefab_variants_enabled() -> bool:
    """KINGDOM_ENV_PREFAB_VARIANTS (default on), read once per process."""
    global _ENV_PREFAB_VARIANTS_ON
    if _ENV_PREFAB_VARIANTS_ON is None:
        try:
            from game.graphics.env_grade import ENV_PREFAB_VARIANTS_ON as _flag
            _ENV_PREFAB_VARIANTS_ON = bool(_flag)
        except Exception:
            _ENV_PREFAB_VARIANTS_ON = True
    return _ENV_PREFAB_VARIANTS_ON


def _house_variant_index(grid_x: int, grid_y: int, n: int) -> int:
    """Graphics-local position hash -> stable variant index (never sim RNG)."""
    if n <= 1:
        return 0
    h = (int(grid_x) * 92837111 ^ int(grid_y) * 689287499 ^ 0x9E3779B9) & 0xFFFFFFFF
    return int(h % n)


def _building_type_str(bt) -> str:
    if bt is None:
        return ""
    return str(getattr(bt, "value", bt) or "")


def _building_is_lair(building) -> bool:
    """True for monster lairs — works for BOTH a live building and a frozen BuildingDTO.

    WK68 R2 (Agent 09): the legacy duck-type check ``hasattr(building, "stash_gold")``
    is WRONG for a BuildingDTO, because the DTO carries a ``stash_gold`` int field on
    EVERY building (0 for non-lairs) → ``hasattr`` is always True, which would mis-detect
    the castle/guilds as lairs. The DTO instead carries ``has_stash_gold`` (a faithful
    mirror of the live ``hasattr(b, "stash_gold")``). Prefer that flag when present, else
    fall back to the live ``hasattr``. ``is_lair`` is set on every real lair (live + DTO),
    so this is byte-equivalent to the old check for live buildings and correct for DTOs.
    """
    return bool(
        getattr(building, "is_lair", False)
        or getattr(building, "has_stash_gold", hasattr(building, "stash_gold"))
    )


def _footprint_tiles(building_type) -> tuple[int, int]:
    key = getattr(building_type, "value", building_type)
    return config.BUILDING_SIZES.get(key, (2, 2))


def _is_3d_mesh_building(bts: str, building) -> bool:
    """Castle, peasant house, and monster lairs render as lit 3D meshes (not sprite billboards)."""
    if _building_is_lair(building):  # WK68 R2: DTO-safe lair check (see _building_is_lair)
        return True
    return bts in ("castle", "house")


def _mesh_kind_for_building(bts: str, building) -> str:
    if _building_is_lair(building):  # WK68 R2: DTO-safe lair check (see _building_is_lair)
        return "lair"
    if bts == "castle":
        return "castle"
    return "house"


def _building_3d_origin_y(model_path: str, sy: float) -> float:
    """Ursina ``cube`` is centered on its local origin; scale ``sy`` is the world height."""
    if model_path == "cube":
        return sy * 0.5
    return 0.0


def _footprint_scale_3d(
    mesh_kind: str, fx: float, fz: float, hy: float
) -> tuple[float, float, float]:
    """Fill sim footprint in XZ with small insets so adjacent 1×1 houses do not overlap meshes."""
    ix = iz = 1.0
    if mesh_kind == "house":
        ix = iz = BUILDING_3D_HOUSE_XZ_INSET
    elif mesh_kind == "castle":
        ix = iz = BUILDING_3D_CASTLE_XZ_INSET
    elif mesh_kind == "lair":
        ix = iz = BUILDING_3D_LAIR_XZ_INSET
    return (fx * ix, hy, fz * iz)


def _building_height_y(
    tw: int, th: int, building_type, is_lair: bool, is_castle: bool
) -> float:
    if is_castle:
        return H_CASTLE
    if is_lair:
        return H_LAIR
    if tw >= 3 and th >= 3:
        return H_BUILDING_3X3
    if tw == 1 and th == 1:
        return H_BUILDING_1X1
    return H_BUILDING_2X2


def _stage_prefab_path_candidates(base_prefab: Path, stage: str) -> list[Path]:
    """Intermediate JSON candidates: prefer ``<stem>_build_<stage>_v1`` (e.g. inn_v2 → inn_v2_build_20_v1)."""
    stem = base_prefab.stem
    out: list[Path] = []
    seen: set[str] = set()

    def add(p: Path) -> None:
        s = str(p)
        if s not in seen:
            seen.add(s)
            out.append(p)

    add(_PREFAB_BUILDINGS_DIR / f"{stem}_build_{stage}_v1.json")
    m = re.match(r"^(.+)_v(\d+)$", stem)
    if m:
        core, ver = m.group(1), m.group(2)
        add(_PREFAB_BUILDINGS_DIR / f"{core}_build_{stage}_v{ver}.json")
        # Some assets were authored as v1 even when the "final" prefab is v2+.
        # Example: farm_v2.json uses farm_build_20_v1.json / farm_build_50_v1.json.
        add(_PREFAB_BUILDINGS_DIR / f"{core}_build_{stage}_v1.json")
        # WK158 W6: single-letter identity variants (peasant_house_small_b_v1)
        # share the base family's construction-stage ladder
        # (peasant_house_small_build_20_v1.json) — a variant without its own
        # stage files must never skip construction staging.
        mv = re.match(r"^(.+)_[a-z]$", core)
        if mv:
            base_core = mv.group(1)
            add(_PREFAB_BUILDINGS_DIR / f"{base_core}_build_{stage}_v{ver}.json")
            add(_PREFAB_BUILDINGS_DIR / f"{base_core}_build_{stage}_v1.json")
    return out


def _plot_prefab_candidates(tw: int, th: int) -> list[Path]:
    """Ordered plot prefab paths: exact ``plot_wxh`` first, then sensible larger plot fallbacks (WK32 r2)."""
    w, h = int(tw), int(th)
    out: list[Path] = []
    seen: set[str] = set()

    def add(p: Path) -> None:
        s = str(p)
        if s not in seen:
            seen.add(s)
            out.append(p)

    add(_PREFAB_BUILDINGS_DIR / f"plot_{w}x{h}_v1.json")
    wc = max(1, min(3, w))
    hc = max(1, min(3, h))
    if (wc, hc) != (w, h):
        add(_PREFAB_BUILDINGS_DIR / f"plot_{wc}x{hc}_v1.json")
    side = max(1, min(3, max(w, h)))
    add(_PREFAB_BUILDINGS_DIR / f"plot_{side}x{side}_v1.json")
    for sq in (3, 2, 1):
        add(_PREFAB_BUILDINGS_DIR / f"plot_{sq}x{sq}_v1.json")
    return out


def _first_existing(paths: list[Path]) -> Path | None:
    for p in paths:
        if p.is_file():
            return p
    return None


def _first_existing_groups(groups: list[list[Path]]) -> Path | None:
    for grp in groups:
        hit = _first_existing(grp)
        if hit is not None:
            return hit
    return None


def _resolve_construction_staged_prefab(
    building,
    base_prefab: Path,
    tw: int,
    th: int,
) -> Path:
    """WK32 (rev 2026-04-18): stage prefab from ``construction_progress`` + file fallback."""
    if bool(getattr(building, "is_constructed", True)):
        return base_prefab
    prog = float(getattr(building, "construction_progress", 0.0) or 0.0)
    prog = min(1.0, max(0.0, prog))
    if prog >= 1.0:
        return base_prefab

    plot_cands = _plot_prefab_candidates(tw, th)
    c20 = _stage_prefab_path_candidates(base_prefab, "20")
    c50 = _stage_prefab_path_candidates(base_prefab, "50")
    base_list = [base_prefab] if base_prefab.is_file() else []

    at_plot = prog <= 1e-9
    if at_plot:
        groups = [plot_cands, c50, c20, base_list]
    elif prog < 0.5:
        groups = [c20, c50, base_list, plot_cands]
    elif prog < 1.0:
        groups = [c50, base_list, c20, plot_cands]
    else:
        groups = [base_list]

    picked = _first_existing_groups(groups) if groups else None
    if picked is not None:
        return picked
    if base_prefab.is_file():
        return base_prefab
    if plot_cands:
        return plot_cands[0]
    return base_prefab


def _resolve_prefab_path(bts: str, building) -> Path | None:
    """WK30: default-on prefab resolution by ``building_type``.

    WK158 W6 (KINGDOM_ENV_PREFAB_VARIANTS, default on — Agent 15's wk158
    prefab deliverable):

    * lairs resolve per monster type: ``lair_<building_type>_v1.json``
      (goblin_camp / wolf_den / skeleton_crypt / spider_nest / bandit_camp)
      when the file exists, else the legacy ``lair_v1.json`` (unknown/future
      lair types keep working).
    * guilds resolve to their ``_v2`` identity variants.
    * houses pick deterministically over the three variants via a graphics-
      local hash of the building grid position (never sim RNG).
    """
    if os.environ.get("KINGDOM_URSINA_PREFAB_TEST") == "0":
        return None
    if not bts:
        return None
    variants_on = _prefab_variants_enabled()
    if _building_is_lair(building):  # WK68 R2: DTO-safe lair check (see _building_is_lair)
        if variants_on and bts:
            typed = _PREFAB_BUILDINGS_DIR / f"lair_{bts}_v1.json"
            if typed.is_file():
                return typed
        p = _PREFAB_BUILDINGS_DIR / "lair_v1.json"
        return p if p.is_file() else None
    if variants_on:
        if bts == "house":
            gx = int(getattr(building, "grid_x", 0) or 0)
            gy = int(getattr(building, "grid_y", 0) or 0)
            filename = _PREFAB_HOUSE_VARIANTS[
                _house_variant_index(gx, gy, len(_PREFAB_HOUSE_VARIANTS))
            ]
            path = _PREFAB_BUILDINGS_DIR / filename
            if path.is_file():
                return path
            # fall through to the legacy mapping if a variant file is missing
        v2 = _PREFAB_GUILD_V2_OVERRIDES.get(bts)
        if v2 is not None:
            path = _PREFAB_BUILDINGS_DIR / v2
            if path.is_file():
                return path
    filename = _PREFAB_BUILDING_TYPE_TO_FILE.get(bts) or f"{bts}_v1.json"
    path = _PREFAB_BUILDINGS_DIR / filename
    return path if path.is_file() else None


def _terrain_triangle_height_range(x0, x1, z0, z1):
    """Exact extrema of the terrain triangles clipped to an XZ rectangle.

    This is a presentation query only. Bilinear sampling misses extrema where
    the mesh diagonal crosses a support edge; never flatten the sim heightmap.
    """
    import math
    from game.graphics import terrain_height as heights

    hmap = heights._heightmap
    if hmap is None or heights._grid_w < 2 or heights._grid_h < 2:
        return (0.0, 0.0)
    sx = (heights._grid_w - 1) / heights._world_w
    sz = (heights._grid_h - 1) / heights._world_h
    direction = -1 if heights._rows_toward_negative_z else 1
    xs = [(v - heights._world_origin_x) * sx for v in (x0, x1)]
    zs = [direction * (v - heights._world_origin_z) * sz for v in (z0, z1)]
    ax, bx = (max(0., min(heights._grid_w - 1., v)) for v in sorted(xs))
    az, bz = (max(0., min(heights._grid_h - 1., v)) for v in sorted(zs))

    def clip(points, axis, boundary, greater):
        clipped = []
        for previous, current in zip(points[-1:] + points[:-1], points):
            pin = previous[axis] >= boundary if greater else previous[axis] <= boundary
            cin = current[axis] >= boundary if greater else current[axis] <= boundary
            if pin != cin:
                t = (boundary - previous[axis]) / (current[axis] - previous[axis])
                clipped.append(tuple(a + (b-a)*t for a, b in zip(previous, current)))
            if cin:
                clipped.append(current)
        return clipped

    values = []
    for gz in range(min(int(math.floor(az)), heights._grid_h-2), min(int(math.floor(bz)), heights._grid_h-2)+1):
        for gx in range(min(int(math.floor(ax)), heights._grid_w-2), min(int(math.floor(bx)), heights._grid_w-2)+1):
            a = (gx, gz, hmap[gz][gx])
            b = (gx+1, gz, hmap[gz][gx+1])
            c = (gx, gz+1, hmap[gz+1][gx])
            d = (gx+1, gz+1, hmap[gz+1][gx+1])
            for triangle in ([a, b, c], [b, d, c]):
                for axis, boundary, greater in ((0, ax, True), (0, bx, False), (1, az, True), (1, bz, False)):
                    if not triangle:
                        break
                    triangle = clip(triangle, axis, boundary, greater)
                values.extend(p[2] for p in triangle)
    return (min(values), max(values)) if values else (0.0, 0.0)


def _sync_temple_slope_support(ent, wx, wz, terrain_y):
    """Seat only the temple family's existing per-instance support geometry."""
    from game.graphics import terrain_height as heights

    pieces = getattr(ent, "_ks_temple_support_pieces", ())
    if not pieces or not heights.is_initialized():
        return 0.0
    sx, sy, sz = (float(v) for v in ent.scale)
    key = (wx, wz, terrain_y, sx, sy, sz, id(heights._heightmap),
           heights._world_origin_x, heights._world_origin_z,
           heights._world_w, heights._world_h, heights._rows_toward_negative_z)
    if getattr(ent, "_ks_temple_support_key", None) == key:
        return ent._ks_temple_support_lift
    ranges = []
    lift = 0.0
    for piece in pieces:
        lo, hi = piece["bounds"]
        low, high = _terrain_triangle_height_range(wx+lo[0]*sx, wx+hi[0]*sx,
                                                   wz+lo[2]*sz, wz+hi[2]*sz)
        ranges.append((low, high))
        if piece["role"] in ("foundation", "road", "door"):
            # Preserve the authored flat embedding of the door trim. The
            # service threshold is the doorway wall's bottom, not its decal.
            datum = lo[1] if piece["role"] == "door" else hi[1]
            lift = max(lift, high - terrain_y - datum*sy)
    if lift < 1e-5:
        lift = 0.0
    for piece, (low, high) in zip(pieces, ranges):
        child = piece["entity"]
        py, original_sy = piece["y"], piece["scale_y"]
        lo, hi = piece["bounds"]
        new_y, new_sy = py, original_sy
        if piece["role"] in ("foundation", "road"):
            bottom = min(lo[1], (low - terrain_y - lift) / sy)
            old_height = hi[1] - lo[1]
            if old_height > 1e-6 and bottom < lo[1] - 1e-5:
                ratio = (hi[1] - bottom) / old_height
                new_sy = original_sy * ratio
                new_y = hi[1] - (hi[1] - py) * ratio
        elif piece["role"] == "statue" and lift > 0:
            # These freestanding props are outside the plinth and road. Seat
            # them with their original small embed; keep their silhouette.
            new_y = py + (high - terrain_y - lift) / sy
        if abs(float(child.y) - new_y) > 1e-6:
            child.y = new_y
        if abs(float(child.scale_y) - new_sy) > 1e-6:
            child.scale_y = new_sy
    ent._ks_temple_support_key = key
    ent._ks_temple_support_lift = lift
    ent._ks_temple_support_state = {"lift": lift, "piece_count": len(pieces)}
    return lift


def _load_prefab_instance(prefab_path: Path, world_pos: Vec3) -> Entity:
    """Instantiate a prefab JSON as a container Entity with one child model per piece."""
    from game.graphics.prefab_texture_overrides import (
        apply_prefab_texture_override,
        parse_object_uv_scale_field,
    )
    from game.graphics.kenney_material import (
        _apply_gltf_color_and_shading,
        apply_kenney_pack_color_tint_to_entity,
        pack_extent_multiplier_for_rel,
    )
    from game.graphics.ursina_fire_vfx import fire_kind_for_model
    from game.graphics.ursina_window_light import prepare_windows

    raw = json.loads(prefab_path.read_text(encoding="utf-8"))
    pieces = raw.get("pieces") or []
    ga = float(raw.get("ground_anchor_y", 0.0))
    authored_ft_raw = raw.get("footprint_tiles", [1, 1]) or [1, 1]
    try:
        authored_w = float(authored_ft_raw[0])
        authored_d = float(authored_ft_raw[1])
    except (TypeError, ValueError, IndexError):
        authored_w = authored_d = 1.0

    if isinstance(world_pos, Vec3):
        wp = (world_pos.x, world_pos.y, world_pos.z)
    else:
        wp = (float(world_pos[0]), float(world_pos[1]), float(world_pos[2]))

    xs = [float(pp.get("pos", [0, 0, 0])[0]) for pp in pieces] or [0.0]
    zs = [float(pp.get("pos", [0, 0, 0])[2]) for pp in pieces] or [0.0]
    min_x, max_x = min(xs), max(xs)
    min_z, max_z = min(zs), max(zs)
    centroid_x = (min_x + max_x) * 0.5
    centroid_z = (min_z + max_z) * 0.5
    spread_x = max_x - min_x
    spread_z = max_z - min_z

    root = Entity(position=wp, collider=None)
    # Mythos S1 (`scene-entities-ignore`): prefab root + pieces are renderer-managed
    # (no update/input) — skip them in ursina's per-frame entity walk. A prefab pile of
    # 50-100 buildings x ~5-26 pieces dominates scene.entities otherwise.
    from game.graphics.ursina_scene_ignore import mark_scene_ignore as _mark_scene_ignore
    _mark_scene_ignore(root)
    root._ks_prefab_container = True
    root._ks_ground_anchor_y = ga
    root._ks_prefab_source = str(prefab_path)
    root._ks_prefab_authored_ft = (authored_w, authored_d)
    root._ks_prefab_xz_spread = (spread_x, spread_z)
    root._ks_prefab_xz_centroid = (centroid_x, centroid_z)
    # A single merged building mesh has no separate door piece. The prefab
    # can supply a threshold in local, centered footprint coordinates.
    entry = raw.get("entry_xz")
    if entry is not None:
        root._ks_entry_xz = (float(entry[0]), float(entry[1]))
    temple_support = prefab_path.name in {
        "temple_v1.json", "temple_build_20_v1.json", "temple_build_50_v1.json",
    }
    support_pieces = []

    models_root = PROJECT_ROOT / "assets" / "models"

    for piece in pieces:
        rel = str(piece.get("model", "")).replace("\\", "/").lstrip("/")
        if not rel:
            continue
        abs_model = models_root / rel
        if not abs_model.is_file():
            continue
        model_str = f"assets/models/{rel}"
        ppos = piece.get("pos", [0, 0, 0])
        prot = piece.get("rot", [0, 0, 0])
        psc = piece.get("scale", [1, 1, 1])
        pf = pack_extent_multiplier_for_rel(rel)
        cpos_x = float(ppos[0]) - centroid_x
        cpos_z = float(ppos[2]) - centroid_z
        child = Entity(
            parent=root,
            model=model_str,
            position=(cpos_x, float(ppos[1]), cpos_z),
            rotation=(float(prot[0]), float(prot[1]), float(prot[2])),
            scale=(
                float(psc[0]) * pf,
                float(psc[1]) * pf,
                float(psc[2]) * pf,
            ),
            collider=None,
            double_sided=True,
        )
        if "door" in rel.lower() and not hasattr(root, "_ks_door_piece"):
            root._ks_door_piece = child  # presentation anchor from authored geometry
        # WK170d: campfire / fire-basket pieces get a live procedural flame
        # (game/graphics/ursina_fire_vfx.py reads these anchors; render-only).
        _fire_kind = fire_kind_for_model(rel)
        if _fire_kind is not None:
            if not hasattr(root, "_ks_fire_pieces"):
                root._ks_fire_pieces = []
            root._ks_fire_pieces.append((child, _fire_kind))
        child.collision = False
        child.set_bin("opaque", 0)
        _mark_scene_ignore(child)  # Mythos S1: piece children — no update/input
        try:
            child.set_depth_test(True)
            child.set_depth_write(True)
        except Exception:
            pass
        try:
            if child.model is not None:
                _apply_gltf_color_and_shading(
                    child.model,
                    debug_materials=False,
                    model_label=rel,
                )
                apply_kenney_pack_color_tint_to_entity(child, rel)
        except Exception:
            pass
        try:
            apply_prefab_texture_override(
                child,
                piece.get("texture_override"),
                piece.get("texture_override_mode"),
                object_uv_scale=parse_object_uv_scale_field(piece.get("texture_override_object_scale")),
            )
        except Exception:
            pass

        if entry is not None and rel.startswith("buildings/") and child.model is not None:
            prepare_windows(root, child, rel)
        if temple_support:
            role = {
                "wall-block-half-fantasy-town.glb": "foundation",
                "road-fantasy-town.glb": "road",
                "wall-doorway-round-fantasy-town.glb": "door",
                "statue_obelisk.glb": "statue",
            }.get(Path(rel).name)
            if role:
                bounds = child.get_tight_bounds(root)
                if bounds:
                    # Local Entity transforms only; never alter cached model
                    # vertices or copy a previously extended stage/template.
                    support_pieces.append({"entity": child, "role": role,
                        "bounds": tuple(tuple(float(v) for v in point) for point in bounds),
                        "y": float(child.y), "scale_y": float(child.scale_y)})
    if support_pieces:
        root._ks_temple_support_pieces = tuple(support_pieces)
    return root


def _collect_prefab_building_model_strings() -> list[str]:
    """Enumerate every unique ``assets/models/<rel>`` piece-model string across ALL building prefabs.

    Globs every ``*.json`` in ``_PREFAB_BUILDINGS_DIR`` (final + plot_* + *_build_20/50_* +
    lair/poi variants), parses each prefab, and collects the de-duplicated set of model
    strings exactly as ``_load_prefab_instance`` builds them (normalize backslashes,
    ``lstrip("/")``, skip pieces whose ``models_root / rel`` is not an on-disk file).

    This is the GPU-free, testable core of :func:`prewarm_building_prefab_models`.
    Returns a sorted list for deterministic ordering.
    """
    models_root = PROJECT_ROOT / "assets" / "models"
    seen: set[str] = set()
    for path in sorted(_PREFAB_BUILDINGS_DIR.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            # Unreadable / malformed prefab JSON — skip, keep scanning the rest.
            continue
        for piece in raw.get("pieces") or []:
            rel = str(piece.get("model", "")).replace("\\", "/").lstrip("/")
            if not rel:
                continue
            if not (models_root / rel).is_file():
                continue
            seen.add(f"assets/models/{rel}")
    return sorted(seen)


def prewarm_building_prefab_models() -> int:
    """Pre-load every building-prefab piece model into Panda3D's loader cache at startup.

    Behavior-preserving startup optimization: the FIRST ``Entity(model=str)`` for a given
    model cold-parses its .glb/.obj on the render thread (a single-frame stall). Neutral
    buildings spawn during gameplay (~every 6s) and cross construction bands
    (plot -> build_20 -> build_50 -> final), each swapping prefabs with up to ~26 pieces,
    so the first spawn of each type would otherwise hitch. Loading each unique piece model
    once here moves that parse off the gameplay hot path.

    Uses the SAME ``ursina.load_model`` mechanism that ``Entity(model=...)`` uses, so the
    populated cache key matches the in-game lookup. Each load is wrapped in try/except so a
    failure (e.g. headless / no GL context) never blocks startup.

    Returns the count of models successfully warmed (for logging).
    """
    from ursina import load_model
    from game.graphics.ursina_window_light import window_field

    warmed = 0
    for model_str in _collect_prefab_building_model_strings():
        try:
            model = load_model(model_str, use_deepcopy=False)
            if model is not None and model_str.startswith("assets/models/buildings/"):
                window_field(model, model_str.removeprefix("assets/models/"))
            warmed += 1
        except Exception:
            # Skip any model that fails to load (missing GL context, bad mesh, etc.).
            continue
    return warmed
