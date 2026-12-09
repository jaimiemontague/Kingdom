#!/usr/bin/env python3
"""Persistent multi-angle Ursina capture for the WK150 clipping evidence audit.

PowerShell examples from the repository root::

    python tools/capture_clipping_audit.py --dry-run
    python tools/capture_clipping_audit.py --proof --overwrite
    python tools/capture_clipping_audit.py --full --overwrite

The full run advances exactly 24,000 fixed 50ms updates in one Ursina process and
captures after every 60th update.  Camera changes are staged for one rendered frame
before the framebuffer is read, so capture work never advances the simulation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("docs/screenshots/wk150_unit_building_clipping_audit")
MANIFEST_SCHEMA = "wk150-clipping-audit-1.0"
LOCKED_CAPTURE_RESOLUTION = (1536, 864)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="WK150 persistent Ursina clipping-audit capture")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Build and validate the fixture without Ursina")
    mode.add_argument("--proof", action="store_true", help="Capture eight angle/elevation proof PNGs")
    mode.add_argument("--full", action="store_true", help="Capture the full 20-minute/400-shot evidence set")
    parser.add_argument("--out", default="", help="Run root; proof defaults to a proof subdirectory")
    parser.add_argument("--warmup-frames", type=int, default=30, help="Presentation-only frames before fixed updates")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing this tool's prior output files")
    return parser.parse_args()


def _resolve_out(raw: str) -> Path:
    path = Path(raw)
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _prepare_output(out_dir: Path, *, overwrite: bool) -> tuple[Path, Path, Path]:
    raw_dir = out_dir / "raw"
    manifest_path = out_dir / "manifest.json"
    candidates_path = out_dir / "candidates.csv"
    existing = [manifest_path, candidates_path]
    if raw_dir.is_dir():
        existing.extend(raw_dir.glob("*.png"))
    if any(path.exists() for path in existing) and not overwrite:
        raise FileExistsError(f"Output already exists under {out_dir}; pass --overwrite")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    if overwrite:
        # Delete only files owned by this tool, never the directory recursively.
        manifest_path.unlink(missing_ok=True)
        candidates_path.unlink(missing_ok=True)
        for path in raw_dir.glob("*.png"):
            path.unlink()
    return raw_dir, manifest_path, candidates_path


def _save_framebuffer(path: Path) -> tuple[bool, int, int]:
    """Read the already-rendered framebuffer once; do not force extra render frames."""
    try:
        from panda3d.core import Filename, PNMImage
        from ursina import application

        base = getattr(application, "base", None)
        if base is None or getattr(base, "win", None) is None:
            return False, 0, 0
        texture = base.win.getScreenshot()
        if texture is None:
            return False, 0, 0
        image = PNMImage()
        if not texture.store(image):
            return False, 0, 0
        path.parent.mkdir(parents=True, exist_ok=True)
        ok = bool(image.write(Filename.fromOsSpecific(str(path.resolve()))))
        return ok, int(image.getXSize()), int(image.getYSize())
    except Exception as exc:
        print(f"[clipping-audit] framebuffer capture failed: {exc}", flush=True)
        return False, 0, 0


def _sim_px_to_world(sim_x: float, sim_y: float) -> tuple[float, float]:
    from game.graphics.ursina_renderer import sim_px_to_world_xz

    wx, wz = sim_px_to_world_xz(float(sim_x), float(sim_y))
    return float(wx), float(wz)


def _apply_camera(
    engine: Any,
    fixture: Any,
    pose: Any,
    *,
    focus_override: tuple[float, float] | None = None,
    yaw_override: float | None = None,
    span_override: float | None = None,
) -> dict[str, Any]:
    import math
    from ursina import Vec3, camera
    from game.graphics.terrain_height import get_terrain_height, is_initialized
    from tools.clipping_audit_scenario import TILE_SIZE, pose_focus_sim_xy

    sim_x, sim_y = focus_override or pose_focus_sim_xy(engine, fixture, pose)
    focus_x, focus_z = _sim_px_to_world(sim_x, sim_y)
    try:
        focus_y = float(get_terrain_height(focus_x, focus_z)) if is_initialized() else 0.0
    except Exception:
        focus_y = 0.0

    yaw_deg = float(pose.yaw_deg if yaw_override is None else yaw_override)
    span_tiles = float(pose.span_tiles if span_override is None else span_override)
    span_world = span_tiles * float(TILE_SIZE) / 32.0
    half_fov = math.radians(float(camera.fov)) * 0.5
    distance = (span_world * 0.5) / max(1e-6, math.tan(half_fov))
    pitch = math.radians(float(pose.pitch_deg))
    yaw = math.radians(yaw_deg)
    horizontal = max(0.25, distance * math.cos(pitch))
    height = max(0.5, distance * math.sin(pitch))
    cam_x = focus_x + math.sin(yaw) * horizontal
    cam_z = focus_z - math.cos(yaw) * horizontal
    camera.position = Vec3(cam_x, focus_y + height, cam_z)
    camera.look_at(Vec3(focus_x, focus_y, focus_z))
    # The audit disables EditorCamera.update, which normally enforces this policy.
    # look_at alone carries prior roll into later poses and can invert billboards.
    camera.world_rotation_z = 0
    return {
        "focus_sim_x": round(sim_x, 3),
        "focus_sim_y": round(sim_y, 3),
        "focus_world": [round(focus_x, 5), round(focus_y, 5), round(focus_z, 5)],
        "position_world": [round(cam_x, 5), round(focus_y + height, 5), round(cam_z, 5)],
        "rotation": [round(float(v), 5) for v in camera.rotation],
        "yaw_deg": yaw_deg,
        "pitch_deg": float(pose.pitch_deg),
        "span_tiles": span_tiles,
        "focus_kind": str(pose.focus_kind),
        "fov": round(float(camera.fov), 5),
    }


def _hide_world_overlays(app: Any) -> None:
    """Keep evidence world-clean without changing unit/building draw modes."""
    try:
        app.ui_overlay.enabled = False
    except Exception:
        pass
    try:
        from ursina import window
        window.fps_counter.enabled = False
    except Exception:
        pass
    renderer = getattr(app, "renderer", None)
    if renderer is None:
        return
    try:
        renderer.status_text.enabled = False
    except Exception:
        pass
    attrs = (
        "_ks_hp_bg", "_ks_hp_fg", "_ks_name_label", "_ks_gold_label",
        "_ks_rest_label", "_ks_tc_gold", "_ks_hp_bar", "_ks_label", "_ks_quest_marker",
    )
    for entity in list(getattr(renderer, "_entities", {}).values()):
        for attr in attrs:
            child = getattr(entity, attr, None)
            if child is not None:
                try:
                    child.enabled = False
                except Exception:
                    pass
    pool = getattr(renderer, "_instanced_label_pool", None)
    labels = list(getattr(pool, "_assigned", {}).values()) if pool is not None else []
    for label in labels:
        try:
            label.enabled = False
        except Exception:
            pass
    hp_node = getattr(getattr(renderer, "_instanced_unit_renderer", None), "_hp_bar_geom_node", None)
    if hp_node is not None:
        try:
            hp_node.set_instance_count(0)
            hp_node.hide()
        except Exception:
            pass


def _candidate_key(row: dict[str, Any]) -> str:
    return f"{row['unit_id']}|{row['building_type']}|{row['building_grid_x']}|{row['building_grid_y']}"


def _building_type_key(building: Any) -> str:
    raw = getattr(building, "building_type", "")
    return str(getattr(raw, "value", raw) or "").strip().lower()


def _candidate_focus(engine: Any, row: dict[str, Any]) -> tuple[float, float]:
    hero = next(hero for hero in engine.heroes if str(hero.hero_id) == row["unit_id"])
    building = next(
        building for building in engine.buildings
        if _building_type_key(building) == row["building_type"]
        and int(building.grid_x) == int(row["building_grid_x"])
        and int(building.grid_y) == int(row["building_grid_y"])
    )
    return (
        (float(hero.x) + float(building.center_x)) * 0.5,
        (float(hero.y) + float(building.center_y)) * 0.5,
    )


def _candidate_camera_overrides(
    engine: Any,
    row: dict[str, Any],
    *,
    fallback_yaw: float,
) -> tuple[tuple[float, float], float, float]:
    """Return centered focus, hero-side azimuth, and footprint-aware span."""
    from config import TILE_SIZE

    hero = next(hero for hero in engine.heroes if str(hero.hero_id) == row["unit_id"])
    building = next(
        building for building in engine.buildings
        if _building_type_key(building) == row["building_type"]
        and int(building.grid_x) == int(row["building_grid_x"])
        and int(building.grid_y) == int(row["building_grid_y"])
    )
    focus = (
        (float(hero.x) + float(building.center_x)) * 0.5,
        (float(hero.y) + float(building.center_y)) * 0.5,
    )
    dx = float(hero.x) - float(building.center_x)
    dy = float(hero.y) - float(building.center_y)
    if abs(dx) + abs(dy) > 1e-6:
        # Camera sits on the unit's side of the structure. A deterministic 12°
        # offset avoids exact facade-edge alignment while keeping the pair visible.
        yaw = (math.degrees(math.atan2(dx, dy)) + 12.0) % 360.0
    else:
        yaw = float(fallback_yaw)
    width, height = (int(value) for value in getattr(building, "size", (1, 1)))
    separation_tiles = math.hypot(dx, dy) / float(TILE_SIZE)
    btype = _building_type_key(building)
    tall_floor = 18.0 if btype == "castle" or btype == "palace" or btype.startswith("temple") else 0.0
    guild_floor = 14.0 if btype.endswith("_guild") else 0.0
    span = max(
        10.0,
        tall_floor,
        guild_floor,
        max(width, height) * 4.0 + 6.0,
        separation_tiles * 2.0 + 8.0,
    )
    return focus, yaw, min(span, 24.0)


def _choose_target_candidate(
    candidates: list[dict[str, Any]],
    state: dict[str, Any],
    *,
    shot_index: int,
    focus_kind: str,
) -> dict[str, Any] | None:
    if not candidates:
        return None
    last_seen = state["target_candidate_last_seen"]
    type_counts = state["target_building_type_counts"]
    eligible = [
        row for row in candidates
        if shot_index - int(last_seen.get(_candidate_key(row), -10_000)) >= 20
    ] or candidates
    if focus_kind == "smallest_clearance":
        selected = min(eligible, key=lambda row: float(row["ground_anchor_signed_clearance_tiles"]))
    elif focus_kind == "dense_heroes":
        from tools.clipping_audit_scenario import _dense_hero_focus
        dense_x, dense_y = _dense_hero_focus(state["engine"])
        selected = min(
            eligible,
            key=lambda row: (
                (float(row["unit_x"]) - dense_x) ** 2 + (float(row["unit_y"]) - dense_y) ** 2,
                type_counts.get(row["building_type"], 0),
                float(row["ground_anchor_signed_clearance_tiles"]),
            ),
        )
    else:
        selected = min(
            eligible,
            key=lambda row: (
                not bool(row["ground_anchor_overlap_candidate"]),
                type_counts.get(row["building_type"], 0),
                float(row["ground_anchor_signed_clearance_tiles"]),
            ),
        )
    last_seen[_candidate_key(selected)] = shot_index
    btype = selected["building_type"]
    type_counts[btype] = type_counts.get(btype, 0) + 1
    return selected


def _add_building_render_modes(engine: Any, renderer: Any, candidates: list[dict[str, Any]]) -> None:
    from game.graphics.ursina_prefabs import _is_3d_mesh_building, _resolve_prefab_path

    entities = getattr(renderer, "_entities", {})
    by_location = {
        (_building_type_key(building), int(building.grid_x), int(building.grid_y)): building
        for building in engine.buildings
    }
    for row in candidates:
        building = by_location.get(
            (row["building_type"], int(row["building_grid_x"]), int(row["building_grid_y"]))
        )
        entity_key = getattr(building, "entity_id", id(building)) if building is not None else None
        entity = entities.get(entity_key) if entity_key is not None else None
        mode = str(getattr(entity, "_ks_building_mode", "") or "")
        if mode.lower() in {"", "unknown", "unresolved"} and building is not None:
            btype = _building_type_key(building)
            if _resolve_prefab_path(btype, building) is not None:
                mode = "prefab"
            elif _is_3d_mesh_building(btype, building):
                mode = "mesh_3d"
            else:
                mode = "billboard"
        row["building_render_mode"] = mode or "unresolved"


def _build_contact_sheet(raw_dir: Path, outputs: list[dict[str, Any]], out_path: Path) -> None:
    from PIL import Image, ImageDraw

    thumb_w, thumb_h = 384, 216
    sheet = Image.new("RGB", (thumb_w * 5, (thumb_h + 26) * 4), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)
    for index, output in enumerate(outputs):
        with Image.open(raw_dir / output["filename"]) as source:
            image = source.convert("RGB")
            image.thumbnail((thumb_w, thumb_h))
        x = (index % 5) * thumb_w
        y = (index // 5) * (thumb_h + 26)
        sheet.paste(image, (x, y))
        draw.text((x + 5, y + thumb_h + 4), f"{output['index']:02d} {output['pose_key']}", fill=(240, 240, 240))
    sheet.save(out_path)


def _install_audit_ground_pruning() -> None:
    """Keep the production heightmapped ground but omit non-building nature props."""
    from ursina import Entity
    import config
    from game.graphics import ursina_terrain_build
    from game.graphics.ursina_renderer import SCALE
    from game.graphics.ursina_scene_ignore import mark_scene_ignore

    def build_audit_ground(owner, world, _buildings) -> None:
        if owner._r._terrain_entity is not None:
            return
        from game.graphics.terrain_height import init_heightmap, is_initialized

        width, height = int(world.width), int(world.height)
        tile_size = int(config.TILE_SIZE)
        world_width = (width * tile_size) / SCALE
        world_height = (height * tile_size) / SCALE
        root = Entity(name="wk150_audit_ground")
        mark_scene_ignore(root)
        heightmap = getattr(world, "heightmap", None)
        grid_w = int(getattr(world, "heightmap_grid_w", 0) or 0)
        grid_h = int(getattr(world, "heightmap_grid_h", 0) or 0)
        has_heightmap = heightmap is not None and grid_w >= 2 and grid_h >= 2
        if has_heightmap and not is_initialized():
            init_heightmap(
                heightmap=heightmap,
                grid_w=grid_w,
                grid_h=grid_h,
                world_w=world_width,
                world_h=world_height,
                world_origin_x=0.0,
                world_origin_z=0.0,
                rows_toward_negative_z=True,
            )
        owner._build_terrain_ground_mesh(
            root, world, width, height, tile_size, world_width, world_height, has_heightmap
        )
        owner._r._terrain_entity = root
        owner._build_terrain_chunks()
        print("[clipping-audit] audit ground built; nature/path-mesh scatter suppressed", flush=True)

    ursina_terrain_build.build_3d_terrain = build_audit_ground


def _write_candidates(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "shot_index", "filename", "sim_tick", "sim_ms", "pose_key",
        "unit_id", "unit_name", "unit_class", "unit_x", "unit_y",
        "building_type", "building_grid_x", "building_grid_y",
        "ground_anchor_signed_clearance_tiles", "intentional_inside_presentation",
        "ground_anchor_inside_footprint", "ground_anchor_overlap_candidate",
        "building_render_mode",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _finalize_manifest(state: dict[str, Any]) -> None:
    from tools.clipping_audit_scenario import validate_fixture

    # Final validation checks stable counts/homes/buildings. Heroes are expected
    # to converge and may share tiles after 1,200 simulated seconds; distinct/outside
    # placement is an initial-fixture invariant, not a final-position invariant.
    final_fixture = validate_fixture(state["engine"], check_initial_positions=False)
    expected = int(state["target_shots"])
    outputs = state["outputs"]
    if len(outputs) != expected:
        raise AssertionError(f"Expected {expected} outputs, got {len(outputs)}")
    for output in outputs:
        path = state["raw_dir"] / output["filename"]
        if not path.is_file() or _sha256(path) != output["sha256"]:
            raise AssertionError(f"PNG integrity failed: {path}")
        if not isinstance(output.get("candidates"), list) or any(
            not isinstance(row, dict) for row in output["candidates"]
        ):
            raise AssertionError(f"Candidate JSON schema failed: {output['filename']}")
        invalid_modes = [
            row.get("building_render_mode")
            for row in output["candidates"]
            if str(row.get("building_render_mode", "")).strip().lower()
            not in {"prefab", "mesh_3d", "billboard"}
        ]
        if invalid_modes:
            raise AssertionError(
                f"Candidate building render mode unresolved in {output['filename']}: {invalid_modes[:5]}"
            )
    resolutions = {
        (int(output["resolution"]["width"]), int(output["resolution"]["height"]))
        for output in outputs
    }
    if len(resolutions) != 1:
        raise AssertionError(f"Capture resolution drift: {sorted(resolutions)}")
    observed_width, observed_height = next(iter(resolutions))
    if (observed_width, observed_height) != LOCKED_CAPTURE_RESOLUTION:
        raise AssertionError(
            "Capture resolution must be locked to "
            f"{LOCKED_CAPTURE_RESOLUTION[0]}x{LOCKED_CAPTURE_RESOLUTION[1]}, "
            f"got {observed_width}x{observed_height}"
        )
    if state["mode"] == "full":
        from tools.clipping_audit_scenario import FULL_SHOTS, FULL_TICKS

        if not (
            int(state["sim_tick"]) == int(state["target_ticks"]) == FULL_TICKS == 24_000
            and expected == len(outputs) == FULL_SHOTS == 400
        ):
            raise AssertionError(
                "Full-run terminal contract failed: "
                f"sim_tick={state['sim_tick']} target_ticks={state['target_ticks']} "
                f"target_shots={expected} completed_shots={len(outputs)}"
            )
        per_minute: dict[int, list[str]] = {}
        for output in outputs:
            per_minute.setdefault(int(output["sim_minute"]), []).append(output["pose_key"])
        if sorted(per_minute) != list(range(1, 21)):
            raise AssertionError(f"Minute coverage differs: {sorted(per_minute)}")
        if any(len(keys) != 20 or len(set(keys)) != 20 for keys in per_minute.values()):
            raise AssertionError("Every full-run minute must contain all 20 unique poses")
    manifest = {
        "schema_version": MANIFEST_SCHEMA,
        "status": "complete",
        "mode": state["mode"],
        "seed": state["seed"],
        "actual_config_seed": state["actual_config_seed"],
        "fixed_dt": state["fixed_dt"],
        "capture_every_ticks": state["capture_every_ticks"],
        "target_ticks": state["target_ticks"],
        "completed_ticks": state["sim_tick"],
        "simulated_seconds": round(state["sim_tick"] * state["fixed_dt"], 3),
        "target_shots": expected,
        "completed_shots": len(outputs),
        "observed_resolution": {"width": observed_width, "height": observed_height},
        "run_dir": state["out_dir"].name,
        "raw_relpath": "raw",
        "candidates_relpath": state["candidates_path"].name,
        "fixture_initial": state["initial_fixture"],
        "fixture_final": final_fixture,
        "pose_catalog": state["pose_catalog"],
        "rubric": {
            "connected_overlap_threshold": "4x4 pixels",
            "eroded_core_overlap_threshold_pct": 2.0,
            "inside_building_excluded_globally": True,
        },
        "world_clean": {
            "hud": "hidden", "modals": "hidden", "minimap": "hidden",
            "toasts": "hidden", "debug": "hidden", "unit_labels": "hidden",
            "unit_gold": "hidden", "unit_hp": "hidden",
        },
        "presentation_pruning": {
            "heightmapped_ground": "kept",
            "buildings": "kept",
            "unit_billboards": "kept",
            "terrain_nature_props": "suppressed",
            "per_tile_path_water_meshes": "suppressed; tile colors remain in ground mesh",
            "reason": "Remove non-building visual noise and avoid missing-environment-asset startup churn.",
        },
        "target_candidate_cooldown_shots": 20,
        "target_building_type_counts": state["target_building_type_counts"],
        "candidate_metric_contract": {
            "anchor": "hero ground-contact point",
            "building_shape": "axis-aligned occupied tile rectangle",
            "clearance_units": "tiles; negative means anchor is inside rectangle",
            "not_measured": "unit navigation radius or full visual silhouette footprint",
        },
        "proof_near_clearance_coverage_request": state.get("proof_near_clearance_coverage_request"),
        "outputs": outputs,
    }
    if state["mode"] == "proof":
        contact_sheet = state["out_dir"] / "proof_contact_sheet.png"
        _build_contact_sheet(state["raw_dir"], outputs, contact_sheet)
        manifest["proof_contact_sheet"] = contact_sheet.name
    state["manifest_path"].write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    _write_candidates(state["candidates_path"], state["candidate_csv_rows"])
    print(
        f"[clipping-audit] COMPLETE mode={state['mode']} ticks={state['sim_tick']} "
        f"shots={len(outputs)} manifest={state['manifest_path']}",
        flush=True,
    )


def _install_capture_patch(ns: argparse.Namespace, out_dir: Path) -> None:
    import config
    from tools.clipping_audit_scenario import (
        CAMERA_POSES,
        CAPTURE_EVERY_TICKS,
        FIXED_DT,
        FULL_SHOTS,
        FULL_TICKS,
        PROOF_POSE_INDICES,
        SEED,
        build_fixture,
        candidate_rows,
        validate_fixture,
    )
    from game.graphics import ursina_app as ua

    _install_audit_ground_pruning()

    raw_dir, manifest_path, candidates_path = _prepare_output(out_dir, overwrite=bool(ns.overwrite))
    mode = "full" if ns.full else "proof"
    pose_indices = tuple(range(len(CAMERA_POSES))) if ns.full else PROOF_POSE_INDICES
    target_shots = FULL_SHOTS if ns.full else len(pose_indices)
    target_ticks = FULL_TICKS if ns.full else target_shots * CAPTURE_EVERY_TICKS
    if int(config.SIM_SEED) != SEED:
        raise AssertionError(f"WK150 requires SIM_SEED={SEED}, actual config seed={config.SIM_SEED}")
    orig_init = ua.UrsinaApp.__init__

    def patched_init(self, ai_controller_factory):
        print(f"[clipping-audit] Ursina init begin mode={mode}", flush=True)
        # The production prewarm scans every prefab variant and can dominate a short
        # proof on a cold cache. Proof mode lets the 60 actual fixture buildings warm
        # naturally; the full evidence run retains production prewarm behavior.
        if mode == "proof":
            from game.graphics import ursina_prefabs

            original_prewarm = ursina_prefabs.prewarm_building_prefab_models
            ursina_prefabs.prewarm_building_prefab_models = lambda: 0
            try:
                orig_init(self, ai_controller_factory)
            finally:
                ursina_prefabs.prewarm_building_prefab_models = original_prewarm
        else:
            orig_init(self, ai_controller_factory)
        print("[clipping-audit] Ursina init complete; building fixture", flush=True)
        from game.sim.timebase import set_time_multiplier
        from ursina import application

        set_time_multiplier(1.0)
        fixture = build_fixture(self.engine)
        initial_fixture = validate_fixture(self.engine)
        state: dict[str, Any] = {
            "mode": mode,
            "seed": SEED,
            "actual_config_seed": int(config.SIM_SEED),
            "fixed_dt": FIXED_DT,
            "capture_every_ticks": CAPTURE_EVERY_TICKS,
            "target_ticks": target_ticks,
            "target_shots": target_shots,
            "pose_indices": pose_indices,
            "pose_catalog": [
                {
                    "index": index + 1,
                    "key": pose.key,
                    "label": pose.label,
                    "yaw_deg": pose.yaw_deg,
                    "pitch_deg": pose.pitch_deg,
                    "span_tiles": pose.span_tiles,
                    "focus_kind": pose.focus_kind,
                }
                for index, pose in enumerate(CAMERA_POSES)
            ],
            "engine": self.engine,
            "fixture": fixture,
            "initial_fixture": initial_fixture,
            "warmup_remaining": max(0, int(ns.warmup_frames)),
            "sim_tick": 0,
            "pending": None,
            "outputs": [],
            "candidate_csv_rows": [],
            "target_candidate_last_seen": {},
            "target_building_type_counts": {},
            "out_dir": out_dir,
            "raw_dir": raw_dir,
            "manifest_path": manifest_path,
            "candidates_path": candidates_path,
        }
        orig_tick = self.engine.tick_simulation

        original_renderer_update = self.renderer.update

        def clean_renderer_update(*args, **kwargs):
            result = original_renderer_update(*args, **kwargs)
            _hide_world_overlays(self)
            return result

        self.renderer.update = clean_renderer_update
        _hide_world_overlays(self)

        def capture_pending() -> bool:
            pending = state["pending"]
            if pending is None:
                return True
            path = raw_dir / pending["filename"]
            _hide_world_overlays(self)
            ok, width, height = _save_framebuffer(path)
            if not ok:
                print(f"[clipping-audit] FAILED screenshot {path}", flush=True)
                application.quit()
                return False
            pending["resolution"] = {"width": width, "height": height}
            pending["sha256"] = _sha256(path)
            pending["candidate_count"] = len(pending["candidates"])
            from ursina import camera
            pending["camera"]["effective_position_world"] = [
                round(float(value), 5) for value in camera.world_position
            ]
            pending["camera"]["effective_rotation"] = [
                round(float(value), 5) for value in camera.world_rotation
            ]
            pending["camera"]["effective_fov"] = round(float(camera.fov), 5)
            _add_building_render_modes(self.engine, self.renderer, pending["candidates"])
            state["outputs"].append(pending)
            for row in pending["candidates"]:
                csv_row = {
                    "shot_index": pending["index"],
                    "filename": pending["filename"],
                    "sim_tick": pending["sim_tick"],
                    "sim_ms": pending["sim_ms"],
                    "pose_key": pending["pose_key"],
                    **row,
                }
                state["candidate_csv_rows"].append(csv_row)
            print(
                f"[clipping-audit] shot={pending['index']}/{target_shots} "
                f"tick={pending['sim_tick']} pose={pending['pose_key']} candidates={len(pending['candidates'])}",
                flush=True,
            )
            state["pending"] = None
            return True

        def patched_tick(_render_dt):
            if state["pending"] is not None:
                if state["pending"]["settle_frames_remaining"] > 0:
                    state["pending"]["settle_frames_remaining"] -= 1
                    return 0.0, 0.0
                if not capture_pending():
                    return 0.0, 0.0
            if state["sim_tick"] >= target_ticks:
                try:
                    _finalize_manifest(state)
                except Exception as exc:
                    print(f"[clipping-audit] final validation failed: {exc}", flush=True)
                    raise
                application.quit()
                return 0.0, 0.0
            if state["warmup_remaining"] > 0:
                state["warmup_remaining"] -= 1
                return 0.0, 0.0

            before = int(getattr(self.engine, "_sim_tick_counter", 0))
            result = orig_tick(FIXED_DT)
            after = int(getattr(self.engine, "_sim_tick_counter", 0))
            advanced = after - before
            if advanced != 1:
                raise AssertionError(f"Expected exactly one fixed tick, advanced={advanced}")
            state["sim_tick"] += 1

            if state["sim_tick"] % CAPTURE_EVERY_TICKS == 0:
                shot_index = state["sim_tick"] // CAPTURE_EVERY_TICKS
                pose_index = pose_indices[(shot_index - 1) % len(pose_indices)]
                pose = CAMERA_POSES[pose_index]
                candidates = candidate_rows(self.engine)
                target_candidate = None
                focus_override = None
                yaw_override = None
                span_override = None
                if pose.focus_kind in {"dense_heroes", "smallest_clearance", "priority_candidate"}:
                    target_candidate = _choose_target_candidate(
                        candidates, state, shot_index=shot_index, focus_kind=pose.focus_kind
                    )
                    if target_candidate is not None:
                        focus_override, yaw_override, span_override = _candidate_camera_overrides(
                            self.engine, target_candidate, fallback_yaw=float(pose.yaw_deg)
                        )
                camera_meta = _apply_camera(
                    self.engine,
                    fixture,
                    pose,
                    focus_override=focus_override,
                    yaw_override=yaw_override,
                    span_override=span_override,
                )
                sim_seconds = state["sim_tick"] * FIXED_DT
                filename = (
                    f"shot_{shot_index:04d}_m{int((sim_seconds - 0.001) // 60) + 1:02d}_"
                    f"s{int(sim_seconds % 60):02d}_{pose.key}.png"
                )
                state["pending"] = {
                    "index": shot_index,
                    "filename": filename,
                    "pose_index": pose_index + 1,
                    "pose_key": pose.key,
                    "pose_label": pose.label,
                    "sim_tick": state["sim_tick"],
                    "sim_ms": int(round(sim_seconds * 1000.0)),
                    "sim_minute": int((sim_seconds - 0.001) // 60) + 1,
                    "sim_second": round(sim_seconds % 60.0, 3),
                    "seed": SEED,
                    "entity_counts": {
                        "buildings": len(self.engine.buildings),
                        "heroes": len(self.engine.heroes),
                        "enemies": len(self.engine.enemies),
                        "peasants": len(self.engine.peasants),
                        "guards": len(self.engine.guards),
                    },
                    "camera": camera_meta,
                    "candidates": candidates,
                    "target_candidate": target_candidate,
                    "settle_frames_remaining": 2,
                }
                if mode == "proof" and state.get("proof_near_clearance_coverage_request") is None and candidates:
                    pair = candidates[0]
                    state["proof_near_clearance_coverage_request"] = {
                        "candidate_key": _candidate_key(pair),
                        "normal_view": "normal_n",
                        "low_view": "low_n",
                        "verified_same_pair": False,
                        "note": "Requested base-wide normal and northern low-sector coverage; not same-tick verified.",
                    }
            return result

        self.engine.tick_simulation = patched_tick
        print(
            f"[clipping-audit] fixture ready mode={mode} buildings=60 heroes=30 "
            f"target_ticks={target_ticks} target_shots={target_shots}",
            flush=True,
        )

    ua.UrsinaApp.__init__ = patched_init


def _dry_run() -> int:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    import config
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.sim.determinism import set_sim_seed
    from tools.clipping_audit_scenario import CAMERA_POSES, SEED, build_fixture, validate_fixture

    if int(config.SIM_SEED) != SEED:
        raise AssertionError(f"WK150 requires SIM_SEED={SEED}, actual config seed={config.SIM_SEED}")
    set_sim_seed(SEED)
    engine = GameEngine()
    engine.ai_controller = BasicAI(llm_brain=None)
    fixture = build_fixture(engine)
    summary = validate_fixture(engine)
    result = {
        "status": "PASS",
        "seed": SEED,
        "actual_config_seed": int(config.SIM_SEED),
        "fixture": summary,
        "district_bounds": fixture.district_bounds,
        "pose_count": len(CAMERA_POSES),
        "pose_keys": [pose.key for pose in CAMERA_POSES],
    }
    print(json.dumps(result, indent=2))
    return 0


def main() -> int:
    ns = _parse_args()
    os.environ["DETERMINISTIC_SIM"] = "1"
    os.environ["SIM_SEED"] = "3"
    os.environ["KINGDOM_URSINA_EDITORCAMERA"] = "0"
    os.environ["KINGDOM_URSINA_REVEAL_ON_START"] = "1"
    os.environ["KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN"] = "1"
    os.environ.setdefault("KINGDOM_VSYNC", "0")
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    if ns.dry_run:
        return _dry_run()

    default_out = DEFAULT_OUT / "proof" if ns.proof else DEFAULT_OUT
    out_dir = _resolve_out(ns.out or str(default_out))
    import __main__

    # Must be set before importing any Ursina module: application.asset_folder
    # is latched during import from the launcher's directory.
    __main__.__file__ = str(PROJECT_ROOT / "main.py")
    sys.argv = [str(PROJECT_ROOT / "main.py"), "--renderer", "ursina", "--no-llm"]
    print(f"[clipping-audit] installing patch out={out_dir}", flush=True)
    _install_capture_patch(ns, out_dir)
    import main as kingdom_main

    print("[clipping-audit] entering Ursina main loop", flush=True)
    kingdom_main.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
