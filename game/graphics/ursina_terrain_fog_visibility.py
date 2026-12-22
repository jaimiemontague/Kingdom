"""Which bits of the land are drawn: hidden where nobody has been, skipped outside the view.

Plants, rocks and paths are instances (``owner.scatter``): the view rectangle picks which are sent to
the graphics card and the shader hides those on unseen ground. The per-Entity machinery below serves
the few props that are still scene nodes (``track_visibility_gated_terrain``).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import config
from game.graphics.ursina_environment import _set_static_prop_fog_tint
from game.world import Visibility

if TYPE_CHECKING:
    from ursina import Entity
    from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab

TERRAIN_CHUNK_SIZE = 16  # MIRROR of ursina_terrain_fog_collab.TERRAIN_CHUNK_SIZE (L47); do NOT back-import (cycle). Keep in sync.


def _apply_prop_visibility_state(
    owner,
    ent: Entity,
    *,
    fog_visible: bool | None = None,
    chunk_visible: bool | None = None,
) -> None:
    """WK58 Phase 1 Fix 1A: compose fog and chunk visibility into ent.enabled.

    Fog sync writes only ``_ks_fog_visible``; chunk culling writes only
    ``_ks_chunk_visible``. The entity is enabled iff both bits are True.
    This prevents the two systems from fighting each other's enabled state
    and keeps the invariant after ``/revealmap`` (fog flips all props
    visible but out-of-frustum chunks must stay hidden).
    """
    if fog_visible is not None:
        ent._ks_fog_visible = bool(fog_visible)
    if chunk_visible is not None:
        ent._ks_chunk_visible = bool(chunk_visible)
    should_enable = bool(getattr(ent, "_ks_fog_visible", True)) and bool(
        getattr(ent, "_ks_chunk_visible", True)
    )
    if getattr(ent, "_ks_prop_enabled", None) is not should_enable:
        try:
            ent.enabled = should_enable
        except (AssertionError, Exception):
            pass
        ent._ks_prop_enabled = should_enable


def track_visibility_gated_terrain(owner, ent: Entity, tx: int, ty: int) -> None:
    """Register vertical terrain props that should disappear only in unexplored fog."""
    # Vertical props must draw after the ground-fog quad; otherwise their tops can be clipped
    # by fog that is visually behind them at shallow perspective camera angles.
    ent.render_queue = 1
    # WK58 Phase 1 Fix 1A: initialize both visibility bits so the composed
    # state starts hidden (fog hasn't revealed) but assumes chunk-visible
    # until the first cull pass narrows it.
    ent._ks_fog_visible = False
    ent._ks_chunk_visible = True
    key = (int(tx), int(ty))
    owner._r._visibility_gated_terrain.append((ent, key[0], key[1]))
    owner._r._visibility_gated_terrain_by_tile.setdefault(key, []).append(ent)


def untrack_visibility_gated_terrain(owner, ent: Entity) -> None:
    """Remove a terrain prop from fog bookkeeping when its Entity is destroyed.

    Without this, ``sync_dynamic_trees`` / ``sync_log_stacks`` leave zombie entries in
    ``_visibility_gated_*``. Those lists grow forever and each fog revision revisits dead
    NodePaths — progressively slower FPS during longer sessions.
    """
    owner._r._visibility_gated_terrain = [
        row for row in owner._r._visibility_gated_terrain if row[0] is not ent
    ]
    bt = owner._r._visibility_gated_terrain_by_tile
    empty_keys: list[tuple[int, int]] = []
    for key, lst in list(bt.items()):
        filtered = [e for e in lst if e is not ent]
        if filtered:
            bt[key] = filtered
        else:
            empty_keys.append(key)
    for key in empty_keys:
        bt.pop(key, None)


def sync_terrain_prop_tile_visibility(owner, ent: Entity, vis: Visibility) -> None:
    # WK58 Phase 1 Fix 1A: write only the fog bit; chunk visibility is owned
    # by ``cull_terrain_chunks`` and composed via ``_apply_prop_visibility_state``.
    is_visible = vis != Visibility.UNSEEN
    _apply_prop_visibility_state(owner, ent, fog_visible=is_visible)
    if is_visible:
        try:
            seen_mult = float(getattr(config, "URSINA_SEEN_PROP_FOG_MULT", 0.5))
        except Exception:
            seen_mult = 0.5
        _set_static_prop_fog_tint(ent, seen_mult if vis == Visibility.SEEN else 1.0)


def sync_visibility_gated_terrain(owner, world, fog_revision: int) -> None:
    """Hide tall terrain props only in UNSEEN fog so they cannot protrude into unknown territory."""
    engine_rev = int(fog_revision)
    if owner._r._terrain_visibility_revision_seen == engine_rev:
        return

    if getattr(world, 'fog_disabled', False):
        # WK58 Phase 1 Fix 1A: /revealmap fully reveals the map.  Reset
        # BOTH visibility bits so every tracked prop is enabled at the end
        # of this sync; the next cull pass (same frame in production) will
        # narrow ``chunk_visible`` back down for out-of-frustum tiles.
        # Mirrors the player-visible semantics of /revealmap: "show
        # everything for an instant, then frustum culling re-applies".
        for ent, tx, ty in owner._r._visibility_gated_terrain:
            _apply_prop_visibility_state(
                owner, ent, fog_visible=True, chunk_visible=True
            )
            _set_static_prop_fog_tint(ent, 1.0)
        owner._r._terrain_visible_tiles_seen = None
        owner._r._terrain_visibility_revision_seen = engine_rev
        return

    current_visible = set(getattr(world, "_currently_visible", set()) or set())
    if owner._r._terrain_visible_tiles_seen is None:
        for ent, tx, ty in owner._r._visibility_gated_terrain:
            if 0 <= ty < world.height and 0 <= tx < world.width:
                vis = world.visibility[ty][tx]
            else:
                vis = Visibility.UNSEEN
            sync_terrain_prop_tile_visibility(owner, ent, vis)
    else:
        changed_tiles = owner._r._terrain_visible_tiles_seen ^ current_visible
        for tx, ty in changed_tiles:
            ents = owner._r._visibility_gated_terrain_by_tile.get((int(tx), int(ty)))
            if not ents:
                continue
            if 0 <= ty < world.height and 0 <= tx < world.width:
                vis = world.visibility[ty][tx]
            else:
                vis = Visibility.UNSEEN
            for ent in ents:
                sync_terrain_prop_tile_visibility(owner, ent, vis)
    owner._r._terrain_visible_tiles_seen = current_visible
    owner._r._terrain_visibility_revision_seen = engine_rev


def reset_world_fog_state(owner) -> None:
    """Forget every fog/visibility cache derived from the previous ``World``.

    Restart bug (2026-12): ``engine.restart_session`` builds a NEW ``World``
    (same seed, so the same tiles and the same terrain props), but this
    renderer, its terrain props and their fog bits outlive the session.
    ``sync_visibility_gated_terrain`` takes a delta path keyed on
    ``_terrain_visible_tiles_seen`` (the old world's currently-VISIBLE set), so
    props on tiles the dead session had explored (SEEN, not VISIBLE) were never
    revisited and stayed shown. Resetting the caches to their construction
    values makes the next frame behave like a fresh launch: one full prop pass
    against the new world's grid, a fog texture re-upload, a full chunk-cull
    pass and one tree-growth rescale pass.

    Called only when the snapshot's ``World`` object changes (not per frame).
    """
    owner._r._terrain_visibility_revision_seen = -1
    owner._r._terrain_visible_tiles_seen = None
    owner._r._fog_revision_seen = -1
    owner._last_cull_fog_revision = -1
    owner._last_growth_by_tile = None


def _build_terrain_chunks(owner) -> None:
    """Group terrain entities into spatial chunks for frustum culling."""
    chunks: dict[tuple[int, int], list] = {}
    for entry in owner._r._visibility_gated_terrain:
        ent, tx, ty = entry
        cx = tx // TERRAIN_CHUNK_SIZE
        cy = ty // TERRAIN_CHUNK_SIZE
        key = (cx, cy)
        if key not in chunks:
            chunks[key] = []
        chunks[key].append(entry)
    owner._terrain_chunks = chunks
    owner._visible_chunks = set(chunks.keys())  # All visible initially
    owner._chunks_built = True


def cull_terrain_chunks(owner, visible_rect: tuple[int, int, int, int], world) -> None:
    """Enable/disable terrain chunks based on camera frustum.

    WK58 Phase 1 Fix 1A: writes only the ``_ks_chunk_visible`` bit on tracked
    props.  ``ent.enabled`` is composed against ``_ks_fog_visible`` inside
    ``_apply_prop_visibility_state``.  When the fog revision has advanced
    since this method last ran (e.g. just after ``/revealmap`` re-enabled
    every prop in ``sync_visibility_gated_terrain``), the full chunk mask
    is re-applied so out-of-frustum chunks stay hidden even when the
    camera is stationary and the chunk set is unchanged.

    Called every frame from renderer.update().
    """
    # WK158 W6 stretch: advance the merged-water ripple clock (one scalar
    # shader input on one entity; pause-consistent presentation clock) and
    # lazily bind the live fog texture. No-op when KINGDOM_ENV_WATER is off
    # or the map has no water.
    try:
        from game.graphics import ursina_water as _water_mod

        _water_mod.update_water(owner._r)
    except Exception:
        pass

    if not getattr(owner, '_chunks_built', False):
        return

    # Include just the pin's neighborhood, never the intervening terrain.
    new_visible: set[tuple[int, int]] = set()
    for rect in (visible_rect, getattr(owner._r, "_watch_visible_rect", None)):
        if rect is None:
            continue
        min_tx, min_ty, max_tx, max_ty = rect
        for cx in range(min_tx // TERRAIN_CHUNK_SIZE, max_tx // TERRAIN_CHUNK_SIZE + 1):
            for cy in range(min_ty // TERRAIN_CHUNK_SIZE, max_ty // TERRAIN_CHUNK_SIZE + 1):
                if (cx, cy) in owner._terrain_chunks:
                    new_visible.add((cx, cy))

    # WK58 Phase 1 Fix 1A: when the fog revision changed since last cull,
    # the sync pass may have flipped every prop visible (full reveal) or
    # may have enabled new tiles whose chunk is out of frustum.  Iterate
    # ALL chunks once and set ``chunk_visible`` so the composed enabled
    # state is consistent regardless of camera delta.  This is the
    # invariant the WK58-BUG-001 repro test exercises.
    current_fog_rev = int(getattr(owner._r, "_terrain_visibility_revision_seen", -1))
    if current_fog_rev != owner._last_cull_fog_revision:
        for chunk_key, entries in owner._terrain_chunks.items():
            is_visible = chunk_key in new_visible
            for ent, tx, ty in entries:
                _apply_prop_visibility_state(owner, ent, chunk_visible=is_visible)
        owner._last_cull_fog_revision = current_fog_rev
    else:
        # Steady-state delta path: only chunks that changed visibility
        # need their composed state updated.
        became_hidden = owner._visible_chunks - new_visible
        for chunk_key in became_hidden:
            for ent, tx, ty in owner._terrain_chunks[chunk_key]:
                _apply_prop_visibility_state(owner, ent, chunk_visible=False)

        became_visible = new_visible - owner._visible_chunks
        for chunk_key in became_visible:
            for ent, tx, ty in owner._terrain_chunks[chunk_key]:
                _apply_prop_visibility_state(owner, ent, chunk_visible=True)

    owner._visible_chunks = new_visible

    owner.scatter.show(*(r for r in (visible_rect, getattr(owner._r, "_watch_visible_rect", None)) if r is not None))
