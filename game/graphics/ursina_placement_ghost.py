"""wk173 G1: 3D placement ghost (building footprint) + bounty cursor marker.

Before wk173 the Ursina renderer showed nothing while a building was armed — the
2D pygame preview (``BuildingMenu.render``) is never drawn in the 3D view, so
placement was blind (pilot P0/P1 finding).

What this draws, per frame, from READ-ONLY UI state (no sim writes):

* **Building armed** (``engine.building_menu.selected_building``): a terrain-
  conforming quad covering the tile-snapped footprint at
  ``BuildingMenu.preview_grid_pos`` — the exact tile the click will use — tinted
  by :func:`placement_feedback_math.placement_ghost_state` from
  ``BuildingMenu.preview_valid`` (the same flag ``get_placement()`` gates the
  click on) + the castle-tier gate + affordability, so green never lies. A short
  label above it reads ``$cost`` / ``Blocked`` / ``Need $cost`` / ``Castle tier cap``.
* **Bounty armed** (``engine.input_handler.pending_bounty_reward``): a gold ground
  disc under the pointer (grey when the HUD's own bounty probe says ineligible).

Hidden whenever nothing is armed, the pointer is not over the world (HUD chrome,
pause menu, no floor hit), or the camera is on another layer.

Cost (FPS guardrails): ONE persistent footprint Entity + ONE pooled Text + ONE
disc Entity, created lazily on first use and never destroyed/re-created. Per
frame: a handful of attribute reads and tuple compares. The footprint mesh is
regenerated only when the snapped tile / building type changes (a <=~130-vertex
mesh), the tint/label only when the state changes, and the castle-tier gate is
re-queried only when its inputs change — no per-frame entity creation or
unbounded allocation.
"""
from __future__ import annotations

from game.graphics import placement_feedback_math as pfm

# Visual tunables -----------------------------------------------------------
_GHOST_FILL_ALPHA = 0.34
_GHOST_EDGE_ALPHA = 0.95
_GHOST_EDGE_WU = 0.12
_GHOST_LABEL_SCALE = 18.0       # Ursina Text scale at default zoom (hero names ~9.3)
_GHOST_LABEL_LIFT = 0.45        # world units above the footprint's highest corner
_GHOST_BIN_SORT = 104           # fixed bin: after world geometry, under labels (110)
_BOUNTY_DISC_RGBA = (1.0, 0.84, 0.10, 0.55)
_BOUNTY_DISC_INELIGIBLE_RGBA = (0.62, 0.62, 0.66, 0.45)
_BOUNTY_DISC_DIAMETER = 0.9     # world units at default zoom (screen-steady scaled)


def _height_fn():
    try:
        from game.graphics.terrain_height import get_terrain_height, is_initialized

        if is_initialized():
            return get_terrain_height
    except Exception:
        pass
    return lambda _x, _z: 0.0


class PlacementGhost:
    """Owns the persistent ghost entities. One instance per UrsinaApp."""

    def __init__(self) -> None:
        self._ghost = None          # Entity | False (creation failed) | None (not yet)
        self._label = None          # Text | False | None
        self._disc = None           # Entity | False | None
        self._mesh_key = None       # (building_type, gx, gy, w, h)
        self._tint_key = None
        self._label_text = None
        self._label_pos = None
        self._label_scale = None
        self._disc_rgba = None
        self._disc_pos = None
        self._disc_scale = None
        self._gate_key = None
        self._gate_allowed = True
        self._ghost_visible = False
        self._disc_visible = False
        self.last_state: str | None = None   # introspection (tests / debug)

    # ------------------------------------------------------------------
    # lazy entity creation (once)
    # ------------------------------------------------------------------
    def _ensure_ghost(self):
        if self._ghost is None:
            try:
                from panda3d.core import TransparencyAttrib
                from ursina import Entity, Mesh, color
                from ursina.shaders import unlit_shader

                ent = Entity(
                    model=Mesh(vertices=[], triangles=[], colors=[], mode="triangle", static=False),
                    color=color.rgba(1, 1, 1, 1),
                    shader=unlit_shader,
                    double_sided=True,
                    collision=False,
                    enabled=False,
                )
                ent.setTransparency(TransparencyAttrib.M_alpha)
                ent.set_depth_test(False)
                ent.set_depth_write(False)
                ent.set_bin("fixed", _GHOST_BIN_SORT)
                ent.setLightOff(1)
                ent.hide(0b0001)  # never cast into the shadow map
                self._mark_ignore(ent)
                self._ghost = ent
            except Exception as exc:  # pragma: no cover - GPU path
                self._ghost = False
                print(f"[wk173-ghost] ghost entity creation failed: {exc!r}", flush=True)
        return self._ghost or None

    def _ensure_label(self):
        if self._label is None:
            try:
                from ursina import Text, scene

                from game.graphics.ursina_unit_overlays import configure_ks_overlay

                lbl = Text(text=" ", parent=scene, origin=(0, 0), billboard=True)
                configure_ks_overlay(lbl)
                lbl.enabled = False
                self._label = lbl
            except Exception as exc:  # pragma: no cover - GPU path
                self._label = False
                print(f"[wk173-ghost] label creation failed: {exc!r}", flush=True)
        return self._label or None

    def _ensure_disc(self):
        if self._disc is None:
            try:
                from panda3d.core import TransparencyAttrib
                from ursina import Entity, color
                from ursina.shaders import unlit_shader

                disc = Entity(
                    model="circle",
                    color=color.rgba(*_BOUNTY_DISC_RGBA),
                    rotation_x=90,
                    shader=unlit_shader,
                    double_sided=True,
                    collision=False,
                    enabled=False,
                )
                disc.setTransparency(TransparencyAttrib.M_alpha)
                disc.set_depth_test(False)
                disc.set_depth_write(False)
                disc.set_bin("fixed", _GHOST_BIN_SORT)
                disc.hide(0b0001)
                self._mark_ignore(disc)
                self._disc = disc
            except Exception as exc:  # pragma: no cover - GPU path
                self._disc = False
                print(f"[wk173-ghost] bounty disc creation failed: {exc!r}", flush=True)
        return self._disc or None

    @staticmethod
    def _mark_ignore(ent) -> None:
        try:
            from game.graphics.ursina_scene_ignore import mark_scene_ignore

            mark_scene_ignore(ent)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # show / hide helpers (state-gated: no redundant enabled writes)
    # ------------------------------------------------------------------
    def _hide_ghost(self) -> None:
        if self._ghost_visible:
            self._ghost_visible = False
            if self._ghost:
                self._ghost.enabled = False
            if self._label:
                self._label.enabled = False
        self.last_state = None

    def _hide_disc(self) -> None:
        if self._disc_visible:
            self._disc_visible = False
            if self._disc:
                self._disc.enabled = False

    # ------------------------------------------------------------------
    # per-frame
    # ------------------------------------------------------------------
    def sync(self, owner) -> None:
        eng = getattr(owner, "engine", None)
        if eng is None:
            return
        layer = int(getattr(owner, "_camera_active_layer", 0) or 0)
        wptr = getattr(eng, "_ursina_pointer_world_sim", None)
        on_world = wptr is not None and layer == 0 and bool(getattr(eng, "_ursina_viewer", True))

        menu = getattr(eng, "building_menu", None)
        btype = getattr(menu, "selected_building", None) if menu is not None else None
        if btype and on_world:
            self._sync_building_ghost(eng, menu, str(btype))
        else:
            self._hide_ghost()

        ih = getattr(eng, "input_handler", None)
        armed_bounty = getattr(ih, "pending_bounty_reward", None) if ih is not None else None
        if armed_bounty is not None and on_world and not btype:
            self._sync_bounty_disc(eng, wptr)
        else:
            self._hide_disc()

    def _gate_allowed_for(self, eng, btype: str) -> bool:
        """Castle-tier gate (actions.place_building's first refusal), re-queried on change."""
        sim = getattr(eng, "sim", None)
        fn = getattr(sim, "building_gate_state", None)
        if not callable(fn):
            return True
        buildings = getattr(eng, "buildings", None) or ()
        key = (btype, len(buildings))
        if key != self._gate_key:
            self._gate_key = key
            try:
                self._gate_allowed = bool((fn(btype) or {}).get("allowed", True))
            except Exception:
                self._gate_allowed = True
        return self._gate_allowed

    def _sync_building_ghost(self, eng, menu, btype: str) -> None:
        import config

        ghost = self._ensure_ghost()
        if ghost is None:
            return
        gx, gy = getattr(menu, "preview_grid_pos", (0, 0)) or (0, 0)
        w, h = config.BUILDING_SIZES.get(btype, (1, 1))
        cost = int(config.BUILDING_COSTS.get(btype, 0) or 0)
        gold = int(getattr(getattr(eng, "economy", None), "player_gold", 0) or 0)
        state = pfm.placement_ghost_state(
            preview_valid=bool(getattr(menu, "preview_valid", False)),
            gold=gold,
            cost=cost,
            gate_allowed=self._gate_allowed_for(eng, btype),
        )
        self.last_state = state

        mesh_key = (btype, int(gx), int(gy), int(w), int(h))
        if mesh_key != self._mesh_key:
            # Snapped tile / type changed: rebuild the (small) footprint mesh once.
            self._mesh_key = mesh_key
            bounds = pfm.footprint_world_bounds(int(gx), int(gy), int(w), int(h))
            height_fn = _height_fn()
            verts, tris, cols = pfm.build_footprint_mesh(
                bounds,
                height_fn,
                edge=_GHOST_EDGE_WU,
                fill_alpha=_GHOST_FILL_ALPHA,
                edge_alpha=_GHOST_EDGE_ALPHA,
            )
            mesh = ghost.model
            mesh.vertices = verts
            mesh.triangles = tris
            mesh.colors = cols
            mesh.generate()
            # Label anchored over the footprint's sim-top (far, at the default camera)
            # edge midpoint so it sits just beyond the ghost instead of covering it.
            cx, _cz = pfm.footprint_center_world(bounds)
            far_z = bounds[2]
            self._label_pos = (cx, pfm.max_height_over(bounds, height_fn) + _GHOST_LABEL_LIFT, far_z)

        if state != self._tint_key:
            self._tint_key = state
            from ursina import color

            r, g, b = pfm.GHOST_RGB[state]
            ghost.color = color.rgba(r, g, b, 1.0)

        if not self._ghost_visible:
            ghost.enabled = True
            self._ghost_visible = True

        lbl = self._ensure_label()
        if lbl is None:
            return
        text = pfm.ghost_label_text(state, cost)
        if text != self._label_text:
            self._label_text = text
            from ursina import color

            lbl.text = text
            r, g, b = pfm.GHOST_RGB[state]
            # Light tint of the state colour on a dark plate: legible on any ground.
            lbl.color = color.rgba(0.55 + 0.45 * r, 0.55 + 0.45 * g, 0.55 + 0.45 * b, 1.0)
            fit_label_plate(lbl)
        scale = _GHOST_LABEL_SCALE * _screen_scale()
        if scale != self._label_scale:
            self._label_scale = scale
            lbl.scale = scale
        if self._label_pos is not None and getattr(lbl, "_ks_ghost_pos", None) != self._label_pos:
            from ursina import Vec3

            lbl.world_position = Vec3(*self._label_pos)
            lbl._ks_ghost_pos = self._label_pos
        if not getattr(lbl, "enabled", False):
            lbl.enabled = True

    def _sync_bounty_disc(self, eng, wptr) -> None:
        disc = self._ensure_disc()
        if disc is None:
            return
        from game.graphics.ursina_coords import sim_px_to_world_xz

        wx, wz = sim_px_to_world_xz(float(wptr[0]), float(wptr[1]))
        pos = (round(wx, 3), round(float(_height_fn()(wx, wz)) + 0.05, 3), round(wz, 3))
        if pos != self._disc_pos:
            self._disc_pos = pos
            disc.position = pos
        probe = getattr(getattr(eng, "hud", None), "last_bounty_probe", None) or {}
        rgba = _BOUNTY_DISC_RGBA if bool(probe.get("eligible", True)) else _BOUNTY_DISC_INELIGIBLE_RGBA
        if rgba != self._disc_rgba:
            self._disc_rgba = rgba
            from ursina import color

            disc.color = color.rgba(*rgba)
        scale = round(_BOUNTY_DISC_DIAMETER * _screen_scale(), 4)
        if scale != self._disc_scale:
            self._disc_scale = scale
            disc.scale = scale
        if not self._disc_visible:
            disc.enabled = True
            self._disc_visible = True


_PLATE_PAD = 0.012     # Text-local units (Text.size = 0.025 per line)
_PLATE_BIN_SORT = 109  # just under overlay text (fixed,110)


def fit_label_plate(lbl, *, alpha: float = 0.62) -> None:
    """Dark translucent backing plate behind a world-space overlay ``Text``.

    Created once per label (child of the Text, so it inherits its billboard,
    scale and enabled state); refitted only when the text changes (callers
    invoke this right after assigning ``lbl.text``). Draws in fixed,109 under the
    text's fixed,110 with depth test off. Never raises.
    """
    try:
        plate = getattr(lbl, "_ks_label_plate", None)
        if plate is None:
            from panda3d.core import TransparencyAttrib
            from ursina import Entity, color
            from ursina.shaders import unlit_shader

            plate = Entity(
                parent=lbl,
                model="quad",
                color=color.rgba(0.05, 0.05, 0.08, float(alpha)),
                shader=unlit_shader,
                z=0.01,
                double_sided=True,
            )
            plate.setTransparency(TransparencyAttrib.M_alpha)
            plate.set_depth_test(False)
            plate.set_depth_write(False)
            plate.set_bin("fixed", _PLATE_BIN_SORT)
            plate.setLightOff(1)
            plate.hide(0b0001)
            PlacementGhost._mark_ignore(plate)
            lbl._ks_label_plate = plate
        w = float(lbl.width) + _PLATE_PAD * 2.0
        h = float(lbl.height) + _PLATE_PAD
        plate.scale = (max(w, 0.01), max(h, 0.01), 1)
    except Exception:
        pass


def _screen_scale() -> float:
    try:
        from ursina import camera

        return pfm.marker_screen_scale(float(camera.fov))
    except Exception:
        return 1.0


def sync_placement_ghost(owner) -> None:
    """Per-frame entry point (called from ``ursina_app_frame.run_frame`` right after
    ``renderer.update``). Never raises: a failure logs once and disables the ghost."""
    ghost = getattr(owner, "_wk173_placement_ghost", None)
    if ghost is None:
        if getattr(owner, "_wk173_placement_ghost_failed", False):
            return
        ghost = PlacementGhost()
        owner._wk173_placement_ghost = ghost
    try:
        ghost.sync(owner)
    except Exception as exc:
        owner._wk173_placement_ghost = None
        owner._wk173_placement_ghost_failed = True
        print(f"[wk173-ghost] disabled after error: {exc!r}", flush=True)
