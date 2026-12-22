"""UrsinaTerrainFogCollab — stateful facade / state-container for the Ursina terrain renderer.

WK109 end-state: after the god-file decomposition this class is just ``__init__`` (which
holds the ``_r`` reference + chunk/instanced/batch ``__slots__`` state) plus thin delegating
wrappers. The behavior lives in focused leaf modules — ``ursina_terrain_growth_sync``,
``ursina_terrain_fog_visibility``, ``ursina_terrain_ground_mesh``, ``ursina_terrain_build``,
and ``ursina_fog_overlay`` — which read/write the state via ``owner.*``. ``ursina_renderer.py``
constructs this class and calls its public methods.
"""

from __future__ import annotations

TERRAIN_CHUNK_SIZE = 16  # tiles per chunk edge for frustum culling


class UrsinaTerrainFogCollab:
    """Terrain root + fog quad + visibility-gated props + optional grid overlay."""

    __slots__ = ("_r", "scatter", "_tree_sync_tick_counter", "_last_growth_by_tile",
                 "_terrain_chunks", "_visible_chunks", "_chunks_built",
                 "_last_cull_fog_revision")

    def __init__(self, renderer) -> None:
        from game.graphics.world_scatter import WorldScatter

        self._r = renderer
        self.scatter = WorldScatter()       # trees, grass, flowers, rocks, path stones, log piles
        self._tree_sync_tick_counter = 0
        self._last_growth_by_tile = None
        self._terrain_chunks: dict[tuple[int, int], list] = {}
        self._visible_chunks: set[tuple[int, int]] = set()
        self._chunks_built = False
        # WK58 Phase 1 Fix 1A: track fog revision against which chunk_visible
        # bits were last applied. When sync advances the fog revision, the next
        # cull pass re-iterates all chunks once to refresh chunk_visible so the
        # composition invariant ``ent.enabled = fog_visible AND chunk_visible``
        # is maintained after /revealmap even when the camera is stationary.
        self._last_cull_fog_revision: int = -1

    def ensure_fog_overlay(self, world, fog_revision: int) -> None:
        from game.graphics import ursina_fog_overlay
        return ursina_fog_overlay.ensure_fog_overlay(self, world, fog_revision)

    def _apply_prop_visibility_state(self, ent, *, fog_visible=None, chunk_visible=None) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility._apply_prop_visibility_state(
            self, ent, fog_visible=fog_visible, chunk_visible=chunk_visible
        )

    def track_visibility_gated_terrain(self, ent, tx: int, ty: int) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility.track_visibility_gated_terrain(self, ent, tx, ty)

    def untrack_visibility_gated_terrain(self, ent) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility.untrack_visibility_gated_terrain(self, ent)

    def sync_terrain_prop_tile_visibility(self, ent, vis) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility.sync_terrain_prop_tile_visibility(self, ent, vis)

    def sync_visibility_gated_terrain(self, world, fog_revision: int) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility.sync_visibility_gated_terrain(self, world, fog_revision)

    def reset_world_fog_state(self) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility.reset_world_fog_state(self)

    def _build_terrain_chunks(self) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility._build_terrain_chunks(self)

    def cull_terrain_chunks(self, visible_rect, world) -> None:
        from game.graphics import ursina_terrain_fog_visibility
        return ursina_terrain_fog_visibility.cull_terrain_chunks(self, visible_rect, world)

    def ensure_grid_debug_overlay(self, world, buildings) -> None:
        from game.graphics import ursina_fog_overlay
        return ursina_fog_overlay.ensure_grid_debug_overlay(self, world, buildings)

    def build_3d_terrain(self, world, buildings) -> None:
        from game.graphics import ursina_terrain_build
        return ursina_terrain_build.build_3d_terrain(self, world, buildings)

    def _build_terrain_ground_mesh(
        self, root, world, tw: int, th: int, ts: int,
        w_world: float, d_world: float, has_heightmap: bool,
    ) -> None:
        from game.graphics import ursina_terrain_ground_mesh
        return ursina_terrain_ground_mesh._build_terrain_ground_mesh(
            self, root, world, tw, th, ts, w_world, d_world, has_heightmap
        )

    def sync_dynamic_trees(self, world, snapshot_trees) -> None:
        from game.graphics import ursina_terrain_growth_sync
        return ursina_terrain_growth_sync.sync_dynamic_trees(self, world, snapshot_trees)

    def sync_log_stacks(self, world, snapshot_log_stacks) -> None:
        from game.graphics import ursina_terrain_growth_sync
        return ursina_terrain_growth_sync.sync_log_stacks(self, world, snapshot_log_stacks)
