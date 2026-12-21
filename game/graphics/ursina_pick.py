"""
Perspective ray vs ground plane for Ursina / WK20 map picking.

Coordinate system matches WK19: floor X/Z, Y up; sim pixels relate via ursina_renderer.SCALE.

WK53 R4: When a heightmap is loaded, iteratively refine the ray-plane intersection
to account for terrain elevation. Without this, clicking on heroes/buildings
sitting on hills misses because the y=0 intersection projects to the wrong XZ.

WK156 / W4 (Agent 09): unit picking now prefers the renderer's DISPLAYED poses —
the blended, terrain/foot-anchored positions actually drawn last frame (the
instanced renderer's bounded ``label_sources`` feed) — projected through the
actual displayed lens, with a projected-sprite-size hit area instead of the old
fixed 42 px radius. Eligibility is inherited from the render feed (fog-hidden
enemies, wrong-layer, interior and entry-fade bodies are never in it), so a
native screen pick can no longer land on an actor the player cannot see.
Overlapping candidates resolve by the documented tie-break:
``exact visible-body hit → padded-nearby hit``, then HERO PREFERENCE among
overlapping eligible hits, then normalized center distance, then stable
(kind, entity_id). When no live renderer is installed (headless tests, legacy
per-Entity path) the pre-W4 live-position projection path still works and the
same ranking applies with the caller's ``pick_radius_px``.
"""
from __future__ import annotations

import math

from panda3d.core import CollisionRay, Point3, Vec3

# WK156: padded-nearby pick margin beyond the projected sprite half-diagonal,
# the minimum clickable half-extent for tiny far-zoom sprites, and the coarse
# center-distance reject used before the (more expensive) extent projections.
PICK_NEAR_PAD_PX: float = 12.0
PICK_MIN_HALF_PX: float = 6.0
PICK_COARSE_REJECT_PX: float = 160.0


def _intersect_ray_y_plane(ow, dw, y_level: float = 0.0):
    """Intersect a world-space ray with the horizontal plane at ``y_level``.

    Returns (x, z) or None if the ray is parallel or the hit is behind the camera.
    """
    if abs(dw.y) < 1e-8:
        return None
    t = (y_level - ow.y) / dw.y
    if t < 0:
        return None
    hit = ow + dw * t
    return (float(hit.x), float(hit.z))


def pick_world_xz_on_floor_y0() -> tuple[float, float] | None:
    """
    Cast a ray from the main camera through the current mouse position into the lens,
    intersect the terrain surface, return (world_x, world_z) in Ursina world space.

    WK53 R4: When a heightmap is active, performs iterative refinement (up to 3
    iterations) to converge on the terrain surface instead of the y=0 plane.
    This fixes hero/building click-selection on elevated terrain.

    Returns None if parallel to the plane, hit is behind the camera, or window missing.
    """
    from ursina import camera, mouse, window

    if not window:
        return None

    ray = CollisionRay()
    ray.set_from_lens(
        camera.lens_node,
        mouse.x * 2 / window.aspect_ratio,
        mouse.y * 2,
    )
    o = Point3(ray.get_origin())
    d = Vec3(ray.get_direction())
    mat = camera.get_net_transform().get_mat()
    ow = mat.xform_point(o)
    dw = mat.xform_vec(d)

    # Initial intersection at y=0
    result = _intersect_ray_y_plane(ow, dw, 0.0)
    if result is None:
        return None

    # If heightmap is available, refine the intersection to account for terrain elevation.
    # Without this, heroes on hills are un-clickable because the y=0 hit projects to
    # a different XZ than where the hero visually appears on screen.
    try:
        from game.graphics.terrain_height import get_terrain_height, is_initialized
        if is_initialized():
            wx, wz = result
            for _ in range(3):
                h = get_terrain_height(wx, wz)
                refined = _intersect_ray_y_plane(ow, dw, h)
                if refined is None:
                    break
                wx, wz = refined
            result = (wx, wz)
    except Exception:
        pass

    return result


def _billboard_y_offsets() -> dict[str, float]:
    """World-space Y offset from terrain to billboard center (matches UrsinaRenderer)."""
    import config

    us = float(getattr(config, "UNIT_SPRITE_PIXELS", config.TILE_SIZE)) / float(config.TILE_SIZE)
    unit = 0.62 * us
    wb = float(getattr(config, "URSINA_WORKER_BILLBOARD_BASE", 0.42)) * us
    wym = float(getattr(config, "URSINA_WORKER_BILLBOARD_Y_SCALE_MUL", 0.55))
    worker_y = wb * wym
    guard_y = 0.7 * us
    enemy = 0.5 * us
    return {
        "hero": unit * 0.5,
        "enemy": enemy * 0.5,
        "peasant": worker_y * 0.5,
        "guard": guard_y * 0.5,
        "tax_collector": worker_y * 0.5,
    }


def sim_xy_to_virtual_screen(
    sim_x: float,
    sim_y: float,
    billboard_y_offset: float,
    *,
    virtual_w: int,
    virtual_h: int,
    anchor_kind: str | None = None,
    anchor_class: str = "",
) -> tuple[float, float] | None:
    """Project a sim entity position to virtual HUD pixels (``input_manager.get_mouse_pos()``).

    NOT the space of an Ursina world click's ``InputEvent.pos`` (projected sim
    coords) — callers must pass the virtual pointer (see ``game/input/mouse.py``).
    """
    from game.graphics.ursina_coords import sim_px_to_world_xz

    wx, wz = sim_px_to_world_xz(sim_x, sim_y)
    wy = billboard_y_offset
    try:
        from game.graphics.terrain_height import get_terrain_height, is_initialized

        if is_initialized():
            wy = get_terrain_height(wx, wz) + billboard_y_offset
    except Exception:
        pass

    try:
        from ursina import application, window
        from panda3d.core import Point2, Point3
    except Exception:
        return None

    base = getattr(application, "base", None)
    if base is None or not window:
        return None

    try:
        if anchor_kind is not None:
            from game.graphics.unit_ground_anchor import anchored_center
            wx, wy, wz = anchored_center((wx, wy, wz), billboard_y_offset * 2, anchor_kind, anchor_class)
        world_pt = Point3(wx, wy, wz)
        cam_pt = base.camera.getRelativePoint(base.render, world_pt)
        ndc = Point2()
        if not base.camLens.project(cam_pt, ndc):
            return None
    except Exception:
        return None

    win_w = max(1, int(window.size[0]))
    win_h = max(1, int(window.size[1]))
    px_x = (float(ndc.x) + 1.0) * 0.5 * win_w
    px_y = (1.0 - float(ndc.y)) * 0.5 * win_h
    vx = px_x * float(virtual_w) / float(win_w)
    vy = px_y * float(virtual_h) / float(win_h)
    return (vx, vy)


# ---------------------------------------------------------------------------
# WK156: displayed-pose pick environment + click metadata + hero pick events
# ---------------------------------------------------------------------------

# Provider installed once by UrsinaApp: () -> (engine, renderer) | None.
_pick_env_provider = None

# Native LMB click metadata (input-callback wall time + virtual pointer), FIFO.
# Paired with the next world pick so double-click recognition keeps REAL input
# timestamps (the deferred one-frame click processing loses them otherwise).
_pending_click_meta: list[tuple[float, tuple[int, int]]] = []

# (hero_id, t_click_sec, (vx, vy)) for every successful hero screen pick this
# frame; drained by the camera rig for double-click follow recognition.
_hero_pick_events: list[tuple[str, float, tuple[int, int]]] = []


def install_pick_environment(provider) -> None:
    """Install the live (engine, renderer) provider for displayed-pose picking."""
    global _pick_env_provider
    _pick_env_provider = provider


def clear_pick_environment() -> None:
    global _pick_env_provider
    _pick_env_provider = None


def _pick_environment():
    if _pick_env_provider is None:
        return None
    try:
        return _pick_env_provider()
    except Exception:
        return None


def note_pending_click(t_sec: float, vpos: tuple[int, int]) -> None:
    """Record one native LMB press (callback timestamp + virtual pointer)."""
    if len(_pending_click_meta) < 8:
        _pending_click_meta.append((float(t_sec), (int(vpos[0]), int(vpos[1]))))


def clear_pending_clicks() -> None:
    _pending_click_meta.clear()


def drain_hero_pick_events() -> list[tuple[str, float, tuple[int, int]]]:
    events = list(_hero_pick_events)
    _hero_pick_events.clear()
    return events


def _record_pick_result(kind: str, stable_id: str) -> None:
    """Pair a successful world pick with its queued click's input metadata."""
    meta = _pending_click_meta.pop(0) if _pending_click_meta else None
    if kind == "hero" and meta is not None:
        _hero_pick_events.append((str(stable_id), meta[0], meta[1]))


def _stable_live_id(kind: str, ent) -> str:
    """The id the render feed keys this unit by (``UnitDTO.entity_id``).

    Must be the SAME function the snapshot uses, or the displayed-pose resolver
    can never map a feed entry back to its live entity. wk180: the tax
    collector has no hero_id/entity_id, so the DTO falls back to ``id(ent)``;
    the old ``f"{kind}:{id(ent)}"`` fallback here never matched it and the
    tax collector was unclickable in the 3D view.
    """
    from game.sim.render_dto import _stable_entity_id

    return _stable_entity_id(ent)


def unit_half_extents_wu(kind: str, dto_or_ent) -> tuple[float, float]:
    """Billboard half extents in world units for a unit kind (boss-size aware).

    Uses the shared ``unit_visual_spec`` registry (not the duplicated
    ``_billboard_y_offsets`` sizes) plus the existing per-enemy size scaling,
    so non-square workers and enlarged bosses get a correctly shaped hit area.
    """
    from game.graphics.visual_specs import unit_visual_spec

    spec = unit_visual_spec(kind)
    sx = float(spec.scale_x)
    sy = float(spec.scale_y)
    if kind == "enemy":
        try:
            from game.graphics.ursina_unit_sync import enemy_billboard_scale

            s = float(enemy_billboard_scale(int(getattr(dto_or_ent, "size", 18) or 18)))
            sx = sy = s
        except Exception:
            pass
    return sx * 0.5, sy * 0.5


def _project_world_to_virtual(
    wx: float, wy: float, wz: float, virtual_w: int, virtual_h: int
) -> tuple[float, float] | None:
    """Project a world point through the ACTUAL displayed lens to virtual pixels."""
    try:
        from ursina import application, window
        from panda3d.core import Point2
    except Exception:
        return None
    base = getattr(application, "base", None)
    if base is None or not window:
        return None
    try:
        cam_pt = base.camera.getRelativePoint(base.render, Point3(wx, wy, wz))
        ndc = Point2()
        if not base.camLens.project(cam_pt, ndc):
            return None
    except Exception:
        return None
    win_w = max(1, int(window.size[0]))
    win_h = max(1, int(window.size[1]))
    px_x = (float(ndc.x) + 1.0) * 0.5 * win_w
    px_y = (1.0 - float(ndc.y)) * 0.5 * win_h
    return (px_x * float(virtual_w) / win_w, px_y * float(virtual_h) / win_h)


def _camera_right_up_world():
    """World-space right/up unit vectors of the displayed camera (billboard plane)."""
    try:
        from ursina import application

        base = getattr(application, "base", None)
        if base is None:
            return None
        quat = base.camera.get_quat(base.render)
        return quat.get_right(), quat.get_up()
    except Exception:
        return None


def rank_pick_candidates(
    candidates: list[tuple[str, str, float, float, float, float, object]],
    screen_pos: tuple[float, float],
    near_pad_px: float = PICK_NEAR_PAD_PX,
) -> tuple[str, str, object] | None:
    """Pick the best candidate under the documented W4 tie-break. Pure/headless.

    ``candidates``: (kind, stable_id, center_x, center_y, half_w_px, half_h_px,
    payload). Tier 0 = click inside the projected sprite ellipse (exact visible
    body); tier 1 = within the padded half-diagonal. Order: tier, hero
    preference, normalized center distance, then stable (kind, id).
    Returns (kind, stable_id, payload) or None.
    """
    sx, sy = float(screen_pos[0]), float(screen_pos[1])
    best_key = None
    best = None
    for kind, stable_id, cx, cy, half_w, half_h, payload in candidates:
        hw = max(PICK_MIN_HALF_PX, float(half_w))
        hh = max(PICK_MIN_HALF_PX, float(half_h))
        dx = sx - float(cx)
        dy = sy - float(cy)
        dist = math.hypot(dx, dy)
        half_diag = math.hypot(hw, hh)
        inside = (dx / hw) ** 2 + (dy / hh) ** 2 <= 1.0
        if inside:
            tier = 0
        elif dist <= half_diag + float(near_pad_px):
            tier = 1
        else:
            continue
        key = (
            tier,
            0 if kind == "hero" else 1,
            dist / max(1e-6, half_diag),
            str(kind),
            str(stable_id),
        )
        if best_key is None or key < best_key:
            best_key = key
            best = (str(kind), str(stable_id), payload)
    return best


def _displayed_pick_candidates(
    screen_pos: tuple[float, float],
    *,
    virtual_w: int,
    virtual_h: int,
    id_resolver=None,
    max_candidates: int = 0,
) -> list[tuple[str, str, float, float, float, float, object]] | None:
    """Candidates from the renderer's displayed (blended/anchored) unit poses.

    Returns None when the displayed feed is unavailable (legacy render path or
    headless) so callers fall back to live-position projection. Eligibility
    (fog, layer, interior, entry-fade, frustum) is inherited from the frozen
    renderer's own gates — only units it actually drew are in the feed.
    """
    env = _pick_environment()
    if env is None:
        return None
    _engine, renderer = env
    iur = getattr(renderer, "_instanced_unit_renderer", None)
    sources = getattr(iur, "label_sources", None) if iur is not None else None
    if not sources:
        return None
    axes = _camera_right_up_world()
    sx, sy = float(screen_pos[0]), float(screen_pos[1])
    out: list[tuple[str, str, float, float, float, float, object]] = []
    count = 0
    for kind, dto, pos in sources:
        if max_candidates and count >= max_candidates:
            break
        count += 1
        stable_id = str(getattr(dto, "entity_id", "") or "")
        if not stable_id:
            continue
        payload = dto
        if id_resolver is not None:
            payload = id_resolver(kind, stable_id)
            if payload is None:
                continue  # no live entity → not selectable
        center = _project_world_to_virtual(pos[0], pos[1], pos[2], virtual_w, virtual_h)
        if center is None:
            continue
        cx, cy = center
        # Coarse reject before the extra extent projections.
        if abs(cx - sx) > PICK_COARSE_REJECT_PX or abs(cy - sy) > PICK_COARSE_REJECT_PX:
            continue
        hw_wu, hh_wu = unit_half_extents_wu(str(kind), dto)
        half_w_px = half_h_px = 0.0
        if axes is not None:
            cam_right, cam_up = axes
            edge_r = _project_world_to_virtual(
                pos[0] + cam_right.x * hw_wu,
                pos[1] + cam_right.y * hw_wu,
                pos[2] + cam_right.z * hw_wu,
                virtual_w,
                virtual_h,
            )
            edge_u = _project_world_to_virtual(
                pos[0] + cam_up.x * hh_wu,
                pos[1] + cam_up.y * hh_wu,
                pos[2] + cam_up.z * hh_wu,
                virtual_w,
                virtual_h,
            )
            if edge_r is not None:
                half_w_px = math.hypot(edge_r[0] - cx, edge_r[1] - cy)
            if edge_u is not None:
                half_h_px = math.hypot(edge_u[0] - cx, edge_u[1] - cy)
        out.append((str(kind), stable_id, cx, cy, half_w_px, half_h_px, payload))
    return out


def hover_query(
    screen_pos: tuple[float, float],
    *,
    virtual_w: int,
    virtual_h: int,
    max_candidates: int = 160,
) -> tuple[str, str, tuple[float, float, float], float] | None:
    """Shared-geometry hover lookup against the displayed feed (no live entities).

    Returns (kind, entity_id, displayed_world_pos, half_w_wu) or None. Bounded:
    at most ``max_candidates`` feed entries are considered (heroes first — the
    feed packs heroes before enemies/workers), and never touches click metadata.
    """
    env = _pick_environment()
    if env is None:
        return None
    _engine, renderer = env
    iur = getattr(renderer, "_instanced_unit_renderer", None)
    sources = getattr(iur, "label_sources", None) if iur is not None else None
    if not sources:
        return None
    cands = _displayed_pick_candidates(
        screen_pos, virtual_w=virtual_w, virtual_h=virtual_h, max_candidates=max_candidates
    )
    if not cands:
        return None
    best = rank_pick_candidates(cands, screen_pos)
    if best is None:
        return None
    kind, stable_id, dto = best
    for k, d, pos in sources:
        if str(getattr(d, "entity_id", "")) == stable_id:
            hw, _hh = unit_half_extents_wu(str(k), d)
            return (str(k), stable_id, (float(pos[0]), float(pos[1]), float(pos[2])), hw)
    return None


def pick_unit_at_screen(
    screen_pos: tuple[int, int],
    *,
    heroes=(),
    enemies=(),
    peasants=(),
    guards=(),
    tax_collector=None,
    tax_collectors=(),
    virtual_w: int = 1920,
    virtual_h: int = 1080,
    pick_radius_px: float = 42.0,
) -> tuple[str, object] | None:
    """Return (kind, entity) for the best live unit near ``screen_pos``.

    WK61-R4-BUG-002: floor-ray picking misses billboards on hills and at shallow
    camera angles; screen-space distance to projected sprite centers is reliable
    when clicking directly on visible units.

    WK156: prefers the renderer's displayed poses + projected sprite-size hit
    areas (see module docstring); falls back to live-position projection with
    ``pick_radius_px`` when the displayed feed is unavailable. Both paths share
    the documented ranking (exact-body tier, hero preference, normalized
    distance, stable (kind, id)). Successful hero picks are recorded (with the
    originating click's REAL input timestamp) for double-click follow.
    """
    # ---- entity lookup shared by both paths -------------------------------
    live_by_id: dict[tuple[str, str], object] = {}

    def _register(kind: str, ent) -> None:
        if ent is None or not getattr(ent, "is_alive", True):
            return
        if int(getattr(ent, "hp", 1) or 0) <= 0:
            return
        live_by_id[(kind, _stable_live_id(kind, ent))] = ent

    for h in heroes:
        _register("hero", h)
    for e in enemies:
        _register("enemy", e)
    for p in peasants:
        _register("peasant", p)
    for g in guards:
        _register("guard", g)
    if tax_collector is not None:
        tax_collectors = (tax_collector,)
    for worker in tax_collectors:
        _register("tax_collector", worker)

    # ---- preferred path: displayed poses + actual lens ---------------------
    def _resolve(kind: str, stable_id: str):
        return live_by_id.get((str(kind), str(stable_id)))

    cands = _displayed_pick_candidates(
        screen_pos, virtual_w=virtual_w, virtual_h=virtual_h, id_resolver=_resolve
    )
    if cands is not None:
        best = rank_pick_candidates(cands, screen_pos)
        if best is None:
            clear_pending_clicks()
            return None
        kind, stable_id, ent = best
        _record_pick_result(kind, stable_id)
        return (kind, ent)

    # ---- legacy fallback: live sim positions, fixed radius -----------------
    sx, sy = float(screen_pos[0]), float(screen_pos[1])
    yoffs = _billboard_y_offsets()
    legacy_cands: list[tuple[str, str, float, float, float, float, object]] = []

    env = _pick_environment()
    world = None
    active_layer = 0
    if env is not None:
        engine, renderer = env
        world = getattr(engine, "world", None)
        active_layer = int(getattr(renderer, "_camera_active_layer", 0) or 0)

    def _eligible_fallback(kind: str, ent) -> bool:
        """Mirror the displayed feed's fog/layer gates on the legacy path."""
        if int(getattr(ent, "layer", 0) or 0) != active_layer:
            return False
        if kind == "enemy" and world is not None:
            try:
                from game.graphics.combat_feedback import visible_at

                if not visible_at(
                    world,
                    float(getattr(ent, "x", 0.0)),
                    float(getattr(ent, "y", 0.0)),
                    int(getattr(ent, "layer", 0) or 0),
                    active_layer,
                ):
                    return False
            except Exception:
                pass
        return True

    def _consider(kind: str, ent, sim_x: float, sim_y: float) -> None:
        if ent is None or not getattr(ent, "is_alive", True):
            return
        if int(getattr(ent, "hp", 1) or 0) <= 0:
            return
        if env is not None and not _eligible_fallback(kind, ent):
            return
        raw_class = getattr(ent, "hero_class", "warrior") if kind == "hero" else getattr(ent, "enemy_type", "goblin")
        class_key = str(getattr(raw_class, "value", raw_class)).lower()
        if kind not in ("hero", "enemy"):
            class_key = "guard" if kind == "guard" else ("tax_collector" if kind == "tax_collector" else str(getattr(ent, "render_worker_type", "peasant")))
        offset = yoffs[kind]
        if kind == "enemy":
            offset *= max(1., min(2., float(getattr(ent, "size", 18) or 18) / 18.))
        pt = sim_xy_to_virtual_screen(
            sim_x,
            sim_y,
            offset,
            virtual_w=virtual_w,
            virtual_h=virtual_h,
            anchor_kind=kind if kind in ("hero", "enemy") else "worker",
            anchor_class=class_key,
        )
        if pt is None:
            return
        if abs(pt[0] - sx) > float(pick_radius_px) or abs(pt[1] - sy) > float(pick_radius_px):
            return
        # Legacy hit area: a circle of pick_radius_px — expressed as half
        # extents so the shared ranking (tiers/hero preference) applies.
        # half = r/sqrt(2) makes the ranking's half-diagonal == pick_radius_px,
        # preserving the pre-W4 "hit anywhere within the radius" contract; the
        # inner ellipse (r/sqrt(2) circle) plays the "exact body" tier.
        half = max(1e-6, float(pick_radius_px) / math.sqrt(2.0))
        legacy_cands.append(
            (kind, _stable_live_id(kind, ent), float(pt[0]), float(pt[1]), half, half, ent)
        )

    for h in heroes:
        if bool(getattr(h, "is_inside_building", False)) or getattr(h, "inside_building", None) is not None:
            continue
        _consider("hero", h, float(getattr(h, "x", 0.0)), float(getattr(h, "y", 0.0)))
    for e in enemies:
        _consider("enemy", e, float(getattr(e, "x", 0.0)), float(getattr(e, "y", 0.0)))
    for p in peasants:
        if bool(getattr(p, "is_inside_castle", False)):
            continue
        _consider("peasant", p, float(getattr(p, "x", 0.0)), float(getattr(p, "y", 0.0)))
    for g in guards:
        _consider("guard", g, float(getattr(g, "x", 0.0)), float(getattr(g, "y", 0.0)))
    for tax_collector in tax_collectors:
        _consider(
            "tax_collector",
            tax_collector,
            float(getattr(tax_collector, "x", 0.0)),
            float(getattr(tax_collector, "y", 0.0)),
        )

    # Legacy near-pad stays inside the caller's radius: the pre-W4 contract was
    # "no hit beyond pick_radius_px" and headless tests pin it.
    best = rank_pick_candidates(legacy_cands, screen_pos, near_pad_px=0.0)
    if best is None:
        clear_pending_clicks()
        return None
    kind, stable_id, ent = best
    # Distance cap: rank_pick_candidates pads by the half-diagonal; re-check the
    # strict circular radius to preserve the pre-W4 miss contract exactly.
    pt_dx = None
    for c in legacy_cands:
        if c[0] == kind and c[1] == stable_id:
            pt_dx = math.hypot(c[2] - sx, c[3] - sy)
            break
    if pt_dx is None or pt_dx > float(pick_radius_px):
        clear_pending_clicks()
        return None
    _record_pick_result(kind, stable_id)
    return (kind, ent)
