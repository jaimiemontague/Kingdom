"""wk203: the rectangle on the ground around the selected building.

Clicking a building opened its panel but left the 3D world unchanged, so there
was no way to see WHICH building was selected. This draws one bright, dark-edged
rectangle around it.

* **Outside the mesh.** The rectangle encloses the tile footprint AND the rendered
  model (measured once per building entity), because Hearthwood roofs and yards
  can overhang the footprint.
* **On the ground.** Every vertex is lifted from the terrain height below it, and a
  depth offset keeps the strip off the ground mesh. Where a building or tree stands
  in front of the line it stays faintly visible, so a building deep in the town
  still shows a whole rectangle.
* **Readable at any zoom.** Zoom is FOV-based, so the line gets wider as the camera
  zooms out (``marker_screen_scale``), in coarse steps.

Whether it shows follows the building's own render entity: no entity, or a hidden
one (destroyed, undiscovered, underground camera, off screen), means no rectangle.
That covers a restarted session too, without a second set of visibility rules.

Cost: one Entity for the whole game. The mesh is rebuilt only when the selection,
the model or the zoom step changes; other frames do a few compares.
"""
from __future__ import annotations

import math

from game.graphics import placement_feedback_math as pfm

# Near-white cyan, like the selected-hero silhouette: not the rope-yellow
# construction outline, not the green / red / orange placement ghost.
_LINE_RGBA = (0.72, 0.98, 1.0, 1.0)
_EDGE_RGBA = (0.02, 0.07, 0.12, 0.85)

_BEHIND_ALPHA = 0.35  # the part hidden by buildings and trees

_GAP_WU = 0.12      # clear ground between the model and the line
_LINE_WU = 0.15     # line width at the default zoom
_EDGE_WU = 0.05     # dark edge on each side of the line at the default zoom
_LIFT_WU = 0.10
_SAMPLES_PER_UNIT = 2
_BIN = "ground_marker"
_WIDTH_STEP = 1.2   # ratio between two neighbouring line widths


def line_scale(fov_deg: float) -> float:
    """Line-width multiplier for this FOV, snapped to ``_WIDTH_STEP`` ratios."""
    k = pfm.marker_screen_scale(fov_deg, lo=0.6, hi=2.9, quantum=0.0)
    return round(_WIDTH_STEP ** round(math.log(k, _WIDTH_STEP)), 4)


def outline_bounds(footprint, model=None, gap: float = _GAP_WU) -> tuple[float, float, float, float]:
    """``(min_x, max_x, min_z, max_z)`` around the footprint and the model, plus ``gap``."""
    x0, x1, z0, z1 = footprint
    xs, zs = [x0, x1], [z0, z1]
    if model is not None:
        xs += model[:2]
        zs += model[2:]
    return min(xs) - gap, max(xs) + gap, min(zs) - gap, max(zs) + gap


def build_outline_mesh(bounds, height_fn, scale: float = 1.0):
    """Terrain-hugging rectangle growing OUTWARD from ``bounds``: dark, bright, dark.

    Returns flat ``(vertices, triangles, colors)`` for ``ursina.Mesh``.
    """
    x0, x1, z0, z1 = bounds
    edge, line = _EDGE_WU * scale, _LINE_WU * scale
    offsets = (0.0, edge, edge + line, 2.0 * edge + line)
    nx = max(1, math.ceil((x1 - x0) * _SAMPLES_PER_UNIT))
    nz = max(1, math.ceil((z1 - z0) * _SAMPLES_PER_UNIT))
    # Unit-square walk around the rectangle; the same walk on every ring mitres the corners.
    walk = [(i / nx, 0.0) for i in range(nx)] + [(1.0, j / nz) for j in range(nz)]
    walk += [(1.0 - i / nx, 1.0) for i in range(nx)] + [(0.0, 1.0 - j / nz) for j in range(nz)]

    rings = []
    for o in offsets:
        ax, az = x0 - o, z0 - o
        w, d = x1 - x0 + 2.0 * o, z1 - z0 + 2.0 * o
        ring = [(ax + u * w, az + v * d) for u, v in walk]
        rings.append([(x, float(height_fn(x, z)) + _LIFT_WU, z) for x, z in ring])

    verts: list[float] = []
    tris: list[int] = []
    cols: list[float] = []
    n = len(walk)
    for strip, rgba in enumerate((_EDGE_RGBA, _LINE_RGBA, _EDGE_RGBA)):
        base = len(verts) // 3
        for ring in (rings[strip], rings[strip + 1]):  # own vertices: hard colour edges
            for p in ring:
                verts.extend(p)
                cols.extend(rgba)
        for i in range(n):
            a, b = base + i, base + (i + 1) % n
            tris.extend((a, b, b + n, a, b + n, a + n))
    return verts, tris, cols


def _model_bounds(ent):
    """World ``(min_x, max_x, min_z, max_z)`` of the rendered model, without its HP bar."""
    if getattr(ent, "_ks_billboard_configured", False):
        return None  # a camera-facing sprite has no ground extent
    from ursina import scene

    hp_bar = getattr(ent, "_ks_hp_bar", None)
    pieces = [c for c in ent.children if c is not hp_bar] if ent._ks_building_mode == "prefab" else [ent]
    found = [b for b in (p.get_tight_bounds(scene) for p in pieces) if b]
    if not found:
        return None
    return (min(lo.x for lo, _ in found), max(hi.x for _, hi in found),
            min(lo.z for lo, _ in found), max(hi.z for _, hi in found))


def _make_entity():
    from panda3d.core import CullBinEnums, CullBinManager, DepthTestAttrib, TransparencyAttrib
    from ursina import Entity, Mesh
    from ursina.shaders import unlit_shader

    from game.graphics.ursina_scene_ignore import mark_scene_ignore

    ent = Entity(model=Mesh(mode="triangle"), shader=unlit_shader, double_sided=True,
                 collision=False, enabled=False)
    ent.setTransparency(TransparencyAttrib.M_alpha)
    ent.set_depth_write(False)
    ent.setDepthOffset(5)  # above the construction outline (4)
    # Between Panda's opaque (20) and transparent (30) bins: over the ground and
    # buildings, under the unit sprites, so a hero standing on the line covers it.
    bins = CullBinManager.get_global_ptr()
    if bins.find_bin(_BIN) == -1:
        bins.add_bin(_BIN, CullBinEnums.BT_fixed, 25)
    ent.set_bin(_BIN, 0)
    ent.setLightOff(1)
    ent.hide(0b0001)  # no shadow-map cast
    # The same mesh again, faint, only where something stands in front of it.
    behind = ent.attach_new_node("selection_outline_behind")
    ent.model.generate()  # creates the geom node; Ursina's own colour scale sits above it
    behind.attach_new_node(ent.model.geomNode)
    behind.set_attrib(DepthTestAttrib.make(DepthTestAttrib.M_greater))
    behind.set_alpha_scale(_BEHIND_ALPHA)
    mark_scene_ignore(ent)
    return ent


class SelectedBuildingOutline:
    """Owns the one outline entity; ``sync`` runs every frame."""

    def __init__(self) -> None:
        self.entity = None
        self._around = None  # the building entity the mesh was built around
        self._shape = None  # its transform and the line scale at that time

    def sync(self, building, building_entity, fov_deg: float) -> None:
        if building is None or building_entity is None or not building_entity.enabled:
            if self.entity is not None and self.entity.enabled:
                self.entity.enabled = False
            return
        if self.entity is None:
            self.entity = _make_entity()
        # A new construction stage swaps the entity, so this also catches a changed model.
        shape = (getattr(building_entity, "_ks_last_position", None),
                 getattr(building_entity, "_ks_last_scale", None), line_scale(fov_deg))
        if building_entity is not self._around or shape != self._shape:
            self._rebuild(building, building_entity, shape[-1])
            self._around, self._shape = building_entity, shape
        if not self.entity.enabled:
            self.entity.enabled = True

    def _rebuild(self, building, building_entity, scale: float) -> None:
        from game.graphics.ursina_site_outline import _height_fn

        footprint = pfm.footprint_world_bounds(*pfm.site_outline_key(building))
        bounds = outline_bounds(footprint, _model_bounds(building_entity))
        mesh = self.entity.model
        mesh.vertices, mesh.triangles, mesh.colors = build_outline_mesh(bounds, _height_fn(), scale)
        mesh.generate()


def sync_selected_building_outline(r, building) -> None:
    """Per-frame entry point; ``r`` is the renderer, ``building`` the selected one or None."""
    outline = getattr(r, "_selected_building_outline", None)
    if outline is None:
        if building is None:
            return
        outline = r._selected_building_outline = SelectedBuildingOutline()
    from ursina import camera

    entity = None if building is None else r._entities.get(building.entity_id)
    outline.sync(building, entity, camera.fov)
