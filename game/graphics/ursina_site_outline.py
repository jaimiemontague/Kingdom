"""wk173 G3: construction-site plot outline for placed-but-unbuilt buildings.

Root cause (pilot p1 frame_0007): a freshly placed building (``mark_unconstructed``:
``is_constructed=False``, ``hp=1``, ``construction_progress == 0``) renders the
WK32 plot prefab (``assets/prefabs/buildings/plot_<w>x<h>_v1.json`` — four thin
wooden stakes + four pebble-sized ``resource-stone`` pieces) under the
construction grey tint (0.72, 0.72, 0.65), with no footprint, no label, and a
1-HP bar whose width is ~0. At the default camera zoom the stakes are ~2 px wide
grey lines on grey-green ground, so the site reads as nothing until a builder
peasant arrives and the build_20 scaffold swaps in.

Fix (no new models): keep the existing plot prefab + construction stages, and
draw the same terrain-conforming footprint mesh the placement ghost uses
(``placement_feedback_math.build_footprint_mesh``) in a warm "surveyor rope"
colour under every unconstructed building, from the very frame it is placed
until it finishes construction (or is destroyed / leaves the snapshot). The
ghost's green footprint therefore turns into a rope-coloured plot at the same
place on click — immediate confirmation that the purchase went through.

Depth-tested (scaffolds and builders correctly occlude it) with a depth offset
so it never z-fights the ground. Cost: one Entity per construction SITE (a
handful at most), mesh built once per site (rebuilt only if its footprint
changes). Per frame: one pass over ``building_dtos`` reading ``is_constructed``
(+ the dict diff in :func:`plan_site_outlines`) — no per-frame allocation per
building beyond that, Panda frustum-culls the outlines itself.
"""
from __future__ import annotations

from game.graphics import placement_feedback_math as pfm

_SITE_RGB = (1.0, 0.84, 0.42)
_SITE_FILL_ALPHA = 0.16
_SITE_EDGE_ALPHA = 0.95
_SITE_EDGE_WU = 0.10
_SITE_LIFT = 0.10


def _height_fn():
    try:
        from game.graphics.terrain_height import get_terrain_height, is_initialized

        if is_initialized():
            return get_terrain_height
    except Exception:
        pass
    return lambda _x, _z: 0.0


def _make_outline_entity(key):
    from panda3d.core import TransparencyAttrib
    from ursina import Entity, Mesh, color
    from ursina.shaders import unlit_shader

    gx, gy, w, h = key
    verts, tris, cols = pfm.build_footprint_mesh(
        pfm.footprint_world_bounds(gx, gy, w, h),
        _height_fn(),
        lift=_SITE_LIFT,
        edge=_SITE_EDGE_WU,
        fill_alpha=_SITE_FILL_ALPHA,
        edge_alpha=_SITE_EDGE_ALPHA,
    )
    ent = Entity(
        model=Mesh(vertices=verts, triangles=tris, colors=cols, mode="triangle"),
        color=color.rgba(*_SITE_RGB, 1.0),
        shader=unlit_shader,
        double_sided=True,
        collision=False,
    )
    ent.setTransparency(TransparencyAttrib.M_alpha)
    ent.set_depth_write(False)
    ent.setDepthOffset(4)
    ent.set_bin("transparent", 0)
    ent.setLightOff(1)
    ent.hide(0b0001)  # no shadow-map cast
    try:
        from game.graphics.ursina_scene_ignore import mark_scene_ignore

        mark_scene_ignore(ent)
    except Exception:
        pass
    ent._ks_site_key = key
    return ent


def sync_construction_site_outlines(r, snapshot) -> None:
    """Create/remove plot outlines so every unconstructed building shows its footprint.

    State lives on the renderer: ``r._site_outlines`` (entity_id -> Entity) and
    ``r._site_outline_keys`` (entity_id -> footprint key). Never raises.
    """
    outlines = getattr(r, "_site_outlines", None)
    if outlines is None:
        outlines = r._site_outlines = {}
        r._site_outline_keys = {}
        r._site_outline_layer_on = True
    keys = r._site_outline_keys
    try:
        to_build, to_remove = pfm.plan_site_outlines(keys, getattr(snapshot, "building_dtos", ()))
    except Exception:
        return
    if to_remove:
        import ursina as _u

        for eid in to_remove:
            ent = outlines.pop(eid, None)
            keys.pop(eid, None)
            if ent is not None:
                try:
                    _u.destroy(ent)
                except Exception:
                    pass
    layer_on = int(getattr(r, "_camera_active_layer", 0) or 0) == 0
    for eid, key in to_build:
        old = outlines.pop(eid, None)
        if old is not None:
            try:
                import ursina as _u

                _u.destroy(old)
            except Exception:
                pass
        try:
            ent = _make_outline_entity(key)
        except Exception as exc:  # pragma: no cover - GPU path
            if not getattr(r, "_site_outline_error_logged", False):
                r._site_outline_error_logged = True
                print(f"[wk173-site] outline creation failed: {exc!r}", flush=True)
            keys[eid] = key  # do not retry every frame
            continue
        ent.enabled = layer_on
        outlines[eid] = ent
        keys[eid] = key
    # Surface-only (buildings hide when the camera is underground).
    if layer_on != getattr(r, "_site_outline_layer_on", True):
        r._site_outline_layer_on = layer_on
        for ent in outlines.values():
            ent.enabled = layer_on
