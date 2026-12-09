"""The audit's pruned ground must share the production authored-row convention."""
import json
from types import SimpleNamespace as NS

import pytest


def test_audit_ground_query_matches_authored_north_south_rows(monkeypatch):
    import ursina
    from tools import capture_clipping_audit as audit
    from game.graphics import terrain_height as heights
    from game.graphics import ursina_terrain_build as terrain
    from game.graphics import ursina_scene_ignore as scene_ignore
    from game.graphics.ursina_renderer import SCALE
    from config import TILE_SIZE

    # Restore module state even if this runs between other terrain tests.
    for name in ('_heightmap', '_grid_w', '_grid_h', '_world_w', '_world_h',
                 '_world_origin_x', '_world_origin_z', '_rows_toward_negative_z'):
        monkeypatch.setattr(heights, name, getattr(heights, name))
    heights.clear_heightmap()
    monkeypatch.setattr(ursina, 'Entity', lambda **kwargs: NS(**kwargs))
    monkeypatch.setattr(scene_ignore, 'mark_scene_ignore', lambda entity: None)
    monkeypatch.setattr(terrain, 'build_3d_terrain', terrain.build_3d_terrain)
    hmap = [[0., 1., 2.], [10., 11., 12.], [20., 21., 22.]]
    original = json.dumps(hmap)
    world = NS(width=4, height=2, heightmap=hmap, heightmap_grid_w=3, heightmap_grid_h=3)
    mesh_calls, chunk_calls = [], []
    owner = NS(_r=NS(_terrain_entity=None),
               _build_terrain_ground_mesh=lambda *args: mesh_calls.append(args),
               _build_terrain_chunks=lambda: chunk_calls.append(True))
    audit._install_audit_ground_pruning()
    terrain.build_3d_terrain(owner, world, [])
    width = world.width * TILE_SIZE / SCALE
    depth = world.height * TILE_SIZE / SCALE
    assert heights.get_terrain_height(width / 2, 0) == pytest.approx(1.)
    assert heights.get_terrain_height(width / 2, -depth / 4) == pytest.approx(6.)
    assert heights.get_terrain_height(width / 2, -depth) == pytest.approx(21.)
    assert json.dumps(hmap) == original
    assert len(mesh_calls) == len(chunk_calls) == 1
    # Existing-ground early return must remain a no-op.
    terrain.build_3d_terrain(owner, world, [])
    assert len(mesh_calls) == len(chunk_calls) == 1
