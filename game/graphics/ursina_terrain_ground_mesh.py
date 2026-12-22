"""The ground mesh: one vertex every half tile, lifted to the height of the land."""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from panda3d.core import TransparencyAttrib
from ursina import Entity

from game.graphics.terrain_fog_shader import terrain_fog_shader

if TYPE_CHECKING:
    from game.graphics.ursina_terrain_fog_collab import UrsinaTerrainFogCollab


def _build_terrain_ground_mesh(
    owner, root, world, tw: int, th: int, ts: int,
    w_world: float, d_world: float, has_heightmap: bool,
) -> None:
    """Row 0 of the heightmap is north (world z = 0); further rows run toward negative z.

    A world without heights (its noise library cannot load) gets the same mesh, flat.
    """
    heights = world.heightmap if has_heightmap else [[0.0] * (2 * tw + 1)] * (2 * th + 1)
    gh, gw = len(heights), len(heights[0])

    # WK170d: presentation-only shoreline bank carve (ursina_shoreline); world.heightmap is never written.
    from game.graphics.terrain_height import get_shore_carve
    from game.graphics.ursina_shoreline import carved_grid, current_field

    if get_shore_carve() is not None:
        heights = carved_grid(heights, gw, gh, current_field())

    y = np.asarray(heights, dtype=np.float32)
    dx, dz = w_world / (gw - 1), d_world / (gh - 1)
    south, east = np.gradient(y, dz, dx)        # rise per world unit going south (-z) and east (+x)
    normal = np.stack([-east, np.ones_like(y), south], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    x, z = np.meshgrid(np.arange(gw) * dx, -np.arange(gh) * dz)
    corner = np.arange(gw * gh, dtype=np.int64).reshape(gh, gw)
    a, b, c, d = corner[:-1, :-1], corner[:-1, 1:], corner[1:, :-1], corner[1:, 1:]
    # Fold each square along its more level diagonal, or a cliff that runs aslant gets teeth like a saw.
    fold = (np.abs(y[:-1, :-1] - y[1:, 1:]) < np.abs(y[:-1, 1:] - y[1:, :-1]))[..., None]
    faces = np.where(fold, np.stack([a, b, d, a, d, c], axis=-1), np.stack([a, b, c, b, d, c], axis=-1)).reshape(-1)

    ground = Entity(parent=root, collision=False, shader=terrain_fog_shader, add_to_scene_entities=False)
    ground.model = _mesh(np.concatenate([np.stack([x, y, z], -1), normal], -1).reshape(-1, 6), faces)
    ground.set_two_sided(True)
    ground.model.set_transparency(TransparencyAttrib.M_none, 1)     # else Ursina's setting draws it over flames and smoke
    owner._r._terrain_ground_entity = ground


def _mesh(vertices, faces):
    from panda3d.core import (Geom, GeomEnums, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, NodePath)

    data = GeomVertexData("ground", GeomVertexFormat.get_v3n3(), GeomEnums.UH_static)
    data.unclean_set_num_rows(len(vertices))
    data.modify_array_handle(0).copy_data_from(np.ascontiguousarray(vertices, "<f4").tobytes())
    tris = GeomTriangles(GeomEnums.UH_static)
    tris.set_index_type(GeomEnums.NT_uint32)
    index = tris.modify_vertices()
    index.unclean_set_num_rows(len(faces))
    index.modify_handle().copy_data_from(faces.astype("<u4").tobytes())
    tris.close_primitive()
    geom = Geom(data)
    geom.add_primitive(tris)
    node = GeomNode("ground")
    node.add_geom(geom)
    return NodePath(node)
