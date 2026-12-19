"""wk173 (3D placement feedback lane): pure maths for the Ursina placement ghost,
the construction-site outline and the screen-steady bounty marker.

No ``ursina`` / Panda3D import here, so every rule is unit-testable headlessly:

* :func:`placement_ghost_state` — the tint decision. It mirrors the EXACT order of
  the real placement path so the green ghost never promises a placement the click
  would refuse: ``game/input/mouse.py`` only calls ``place_building`` when
  ``BuildingMenu.get_placement()`` returns a position (i.e. ``preview_valid`` — the
  very flag :meth:`BuildingMenu.can_place` computed for this pointer tile), then
  ``engine_facades/actions.place_building`` refuses a castle-tier-gated type and
  finally an unaffordable one (``Economy.buy_building``: ``gold >= cost``).
* :func:`footprint_world_bounds` / :func:`build_footprint_mesh` — the tile-snapped
  footprint (sim tiles -> Ursina X/Z) as a terrain-conforming fill + edge-strip mesh.
* :func:`marker_screen_scale` — keeps world-space markers/labels a steady on-screen
  size across the FOV-based zoom (``fov = ref_fov / (zoom/default_zoom)``).

Rendering only: nothing here reads or writes sim state.
"""
from __future__ import annotations

import math
from typing import Callable

import config
from game.graphics.ursina_coords import sim_px_to_world_xz

# ---------------------------------------------------------------------------
# Ghost tint decision
# ---------------------------------------------------------------------------
GHOST_VALID = "valid"
GHOST_BLOCKED = "blocked"
GHOST_UNAFFORDABLE = "unaffordable"
GHOST_GATED = "gated"

# Ursina 0-1 float RGB per ghost state. Green = a click places it; red = the spot
# itself is refused (BuildingMenu.can_place); amber = the spot is fine but the
# click will still be refused (castle-tier cap / not enough gold).
GHOST_RGB: dict[str, tuple[float, float, float]] = {
    GHOST_VALID: (0.30, 1.00, 0.40),
    GHOST_BLOCKED: (1.00, 0.24, 0.20),
    # Orange, not yellow: must not read as the rope-coloured construction-site outline.
    GHOST_UNAFFORDABLE: (1.00, 0.50, 0.10),
    GHOST_GATED: (1.00, 0.50, 0.10),
}


def placement_ghost_state(
    *,
    preview_valid: bool,
    gold: int,
    cost: int,
    gate_allowed: bool = True,
) -> str:
    """Return the ghost state for the armed building at the current pointer tile.

    Order == the click path (see module docstring): spot validity first (a red
    ghost is the only state where the click is silently ignored), then the
    castle-tier gate, then affordability.
    """
    if not preview_valid:
        return GHOST_BLOCKED
    if not gate_allowed:
        return GHOST_GATED
    if int(gold) < int(cost):
        return GHOST_UNAFFORDABLE
    return GHOST_VALID


def ghost_label_text(state: str, cost: int) -> str:
    """Short world label drawn above the ghost (2D-preview parity: it shows ``$cost``)."""
    if state == GHOST_VALID:
        return f"${int(cost)}"
    if state == GHOST_UNAFFORDABLE:
        return f"Need ${int(cost)}"
    if state == GHOST_GATED:
        return "Castle tier cap"
    return "Blocked"


# ---------------------------------------------------------------------------
# Footprint geometry
# ---------------------------------------------------------------------------
def footprint_world_bounds(
    grid_x: int,
    grid_y: int,
    w_tiles: int,
    h_tiles: int,
    *,
    tile_size: float | None = None,
) -> tuple[float, float, float, float]:
    """World bounds ``(x0, x1, z0, z1)`` of a tile footprint.

    ``(grid_x, grid_y)`` is the footprint's TOP-LEFT tile (== ``BuildingMenu.
    preview_grid_pos`` == the building's ``grid_x/grid_y``); it spans ``w_tiles``
    along sim +x and ``h_tiles`` along sim +y. Sim +y maps to world -Z, so
    ``z1 < z0``. Same mapping the building renderer uses (``sim_px_to_world_xz``).
    """
    ts = float(config.TILE_SIZE if tile_size is None else tile_size)
    w = max(1, int(w_tiles))
    h = max(1, int(h_tiles))
    x0, z0 = sim_px_to_world_xz(int(grid_x) * ts, int(grid_y) * ts)
    x1, z1 = sim_px_to_world_xz((int(grid_x) + w) * ts, (int(grid_y) + h) * ts)
    return x0, x1, z0, z1


def footprint_center_world(bounds: tuple[float, float, float, float]) -> tuple[float, float]:
    x0, x1, z0, z1 = bounds
    return (x0 + x1) * 0.5, (z0 + z1) * 0.5


def build_footprint_mesh(
    bounds: tuple[float, float, float, float],
    height_fn: Callable[[float, float], float],
    *,
    samples_per_unit: int = 2,
    lift: float = 0.04,
    edge: float = 0.12,
    fill_alpha: float = 0.30,
    edge_alpha: float = 1.0,
) -> tuple[list[float], list[int], list[float]]:
    """Terrain-conforming footprint mesh: a translucent fill grid + 4 opaque edge strips.

    Returns flat ``(vertices, triangles, colors)`` lists ready for ``ursina.Mesh``
    (vertex colors are white; the entity color tints them). Every vertex sits
    ``lift`` above ``height_fn(x, z)`` so the quad hugs slopes instead of floating
    or sinking; edge strips sit a hair higher than the fill. Edge strips are inset
    INSIDE the footprint so the outline never claims a neighbouring tile.
    """
    x0, x1, z0, z1 = (float(v) for v in bounds)
    sx = x1 - x0
    sz = z1 - z0
    nx = max(1, int(math.ceil(abs(sx) * max(1, int(samples_per_unit)))))
    nz = max(1, int(math.ceil(abs(sz) * max(1, int(samples_per_unit)))))

    verts: list[float] = []
    tris: list[int] = []
    cols: list[float] = []

    def _add_vertex(x: float, z: float, y_extra: float, alpha: float) -> int:
        idx = len(verts) // 3
        verts.extend((x, float(height_fn(x, z)) + lift + y_extra, z))
        cols.extend((1.0, 1.0, 1.0, alpha))
        return idx

    # --- fill grid -------------------------------------------------------
    base = len(verts) // 3
    for j in range(nz + 1):
        z = z0 + sz * (j / nz)
        for i in range(nx + 1):
            x = x0 + sx * (i / nx)
            _add_vertex(x, z, 0.0, fill_alpha)
    row = nx + 1
    for j in range(nz):
        for i in range(nx):
            a = base + j * row + i
            b = a + 1
            c = a + row + 1
            d = a + row
            tris.extend((a, b, c, a, c, d))

    # --- edge strips (inset inside the footprint) -------------------------
    e = max(0.0, min(float(edge), abs(sx) * 0.5, abs(sz) * 0.5))
    if e > 0.0:
        in_x = math.copysign(e, sx)  # inward offset along x from the x0 side
        in_z = math.copysign(e, sz)  # inward offset along z from the z0 side

        def _strip(ax: float, az: float, bx: float, bz: float, ox: float, oz: float, n: int) -> None:
            first = len(verts) // 3
            for k in range(n + 1):
                t = k / n
                px = ax + (bx - ax) * t
                pz = az + (bz - az) * t
                _add_vertex(px, pz, 0.006, edge_alpha)
                _add_vertex(px + ox, pz + oz, 0.006, edge_alpha)
            for k in range(n):
                o0 = first + 2 * k
                i0 = o0 + 1
                o1 = o0 + 2
                i1 = o0 + 3
                tris.extend((o0, o1, i1, o0, i1, i0))

        _strip(x0, z0, x1, z0, 0.0, in_z, nx)   # sim-top edge
        _strip(x0, z1, x1, z1, 0.0, -in_z, nx)  # sim-bottom edge
        _strip(x0, z0, x0, z1, in_x, 0.0, nz)   # sim-left edge
        _strip(x1, z0, x1, z1, -in_x, 0.0, nz)  # sim-right edge

    return verts, tris, cols


def max_height_over(
    bounds: tuple[float, float, float, float],
    height_fn: Callable[[float, float], float],
) -> float:
    """Highest of the footprint's corner + centre heights (label anchor)."""
    x0, x1, z0, z1 = bounds
    cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
    return max(
        float(height_fn(x, z))
        for x, z in ((x0, z0), (x1, z0), (x0, z1), (x1, z1), (cx, cz))
    )


# ---------------------------------------------------------------------------
# Screen-steady marker scale
# ---------------------------------------------------------------------------
REFERENCE_FOV_DEG = 42.0  # ursina_app_camera sets camera.fov = 42 at default zoom


def marker_screen_scale(
    fov_deg: float,
    *,
    reference_fov_deg: float = REFERENCE_FOV_DEG,
    lo: float = 0.6,
    hi: float = 2.6,
    quantum: float = 0.02,
) -> float:
    """World-scale multiplier that keeps a marker ~constant on screen across zoom.

    Zoom is FOV-based, so a world object's on-screen size is proportional to
    ``1 / tan(fov/2)``; multiplying its world size by ``tan(fov/2)/tan(ref/2)``
    cancels that. Clamped (markers still shrink a little zoomed in and grow when
    zoomed out) and quantized so per-frame dirty-gates only fire on real changes.
    """
    try:
        f = float(fov_deg)
    except (TypeError, ValueError):
        return 1.0
    if not (0.5 < f < 179.0):
        return 1.0
    ref = math.tan(math.radians(float(reference_fov_deg)) * 0.5)
    k = math.tan(math.radians(f) * 0.5) / max(ref, 1e-6)
    k = max(float(lo), min(float(hi), k))
    if quantum > 0:
        k = round(k / quantum) * quantum
    return round(k, 4)


# ---------------------------------------------------------------------------
# Construction-site outline bookkeeping
# ---------------------------------------------------------------------------
def site_outline_wanted(dto) -> bool:
    """A PLAYER-placed building that is not yet constructed gets a plot outline.

    Auto-grown neutral buildings (houses/farms/food stands the sim places itself)
    are excluded: the outline is purchase feedback, not town-growth clutter.
    """
    if bool(getattr(dto, "is_constructed", True)):
        return False
    if (
        bool(getattr(dto, "is_lair", False))
        or bool(getattr(dto, "is_poi", False))
        or bool(getattr(dto, "is_neutral", False))
    ):
        return False
    if float(getattr(dto, "hp", 1) or 0) <= 0:
        return False
    return str(getattr(dto, "building_type", "") or "").lower() != "castle"


def site_outline_key(dto) -> tuple[int, int, int, int]:
    """Footprint identity of a site: ``(grid_x, grid_y, w_tiles, h_tiles)``."""
    size = getattr(dto, "size", None) or (0, 0)
    w, h = int(size[0] or 0), int(size[1] or 0)
    if w <= 0 or h <= 0:
        ts = float(config.TILE_SIZE)
        w = max(1, int(round(float(getattr(dto, "width", ts) or ts) / ts)))
        h = max(1, int(round(float(getattr(dto, "height", ts) or ts) / ts)))
    return int(getattr(dto, "grid_x", 0) or 0), int(getattr(dto, "grid_y", 0) or 0), w, h


def plan_site_outlines(
    existing: dict,
    building_dtos,
) -> tuple[list[tuple[str, tuple[int, int, int, int]]], list[str]]:
    """Diff wanted sites against the outlines already drawn.

    ``existing`` maps ``entity_id -> footprint key`` of outlines currently alive.
    Returns ``(to_build, to_remove)``: ``to_build`` lists (id, key) that need a
    (re)built mesh (new site or moved footprint); ``to_remove`` lists ids whose
    building finished construction, died, or left the snapshot.
    """
    wanted: dict[str, tuple[int, int, int, int]] = {}
    for dto in building_dtos or ():
        if not site_outline_wanted(dto):
            continue
        wanted[str(getattr(dto, "entity_id", ""))] = site_outline_key(dto)
    to_build = [(eid, key) for eid, key in wanted.items() if existing.get(eid) != key]
    to_remove = [eid for eid in existing if eid not in wanted]
    return to_build, to_remove


# ---------------------------------------------------------------------------
# Bounty marker bookkeeping
# ---------------------------------------------------------------------------
def active_bounties(bounty_dtos) -> list:
    """Unclaimed bounties with a usable id, in snapshot order."""
    out = []
    for b in bounty_dtos or ():
        if getattr(b, "bounty_id", None) is None:
            continue
        if bool(getattr(b, "claimed", False)):
            continue
        out.append(b)
    return out


def stale_bounty_ids(existing_ids, active_ids) -> set:
    """Marker ids to tear down: claimed/cancelled/expired bounties."""
    return set(existing_ids) - set(active_ids)
