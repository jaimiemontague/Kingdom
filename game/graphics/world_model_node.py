"""World Forge models as Panda geometry: shared meshes, shared textures, one shader."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from panda3d.core import (Geom, GeomEnums, GeomNode, GeomTriangles, GeomVertexArrayFormat, GeomVertexData, GeomVertexFormat,
                          LVecBase2f, LVecBase3f, NodePath, SamplerState, Texture, TransparencyAttrib)

from game.graphics.sun_shadow import bind_no_shadows, cast_shadow
from game.graphics.world_model_asset import FOLIAGE, LEAF, SURFACES, WorldModel, read_world_model
from game.paths import PROJECT_ROOT
from game.graphics.world_model_shader import world_shader

FOOTING = 3.0       # metres a building's walls go on below the ground (a tile is 3)


@lru_cache(maxsize=1)
def vertex_format() -> GeomVertexFormat:
    array = GeomVertexArrayFormat()
    array.add_column("vertex", 3, Geom.NT_float32, Geom.C_point)
    array.add_column("normal", 3, Geom.NT_float32, Geom.C_normal)
    array.add_column("color", 4, Geom.NT_uint8, Geom.C_color)
    array.add_column("texcoord", 2, Geom.NT_float32, Geom.C_texcoord)
    array.add_column("surface", 4, Geom.NT_uint8, Geom.C_other)
    fmt = GeomVertexFormat()
    fmt.add_array(array)
    return GeomVertexFormat.register_format(fmt)


def _pixels(path) -> np.ndarray:
    import pygame

    sheet = pygame.image.load(str(path))
    w, h = sheet.get_size()
    return np.frombuffer(pygame.image.tobytes(sheet, "RGBA"), np.uint8).reshape(h, w, 4)[..., [2, 1, 0, 3]]     # Panda keeps BGRA


def _filtered(tex, wrap):
    tex.set_minfilter(SamplerState.FT_linear_mipmap_linear)
    tex.set_magfilter(SamplerState.FT_linear)
    tex.set_wrap_u(wrap)
    tex.set_wrap_v(wrap)
    tex.set_anisotropic_degree(4)
    return tex


def tile_array(path, name) -> Texture:
    """Square tiles stacked in one picture, as a texture array."""
    rows = _pixels(path)
    size = rows.shape[1]
    tex = Texture(name)
    tex.setup_2d_texture_array(size, size, len(rows) // size, Texture.T_unsigned_byte, Texture.F_rgba8)
    memoryview(tex.modify_ram_image()).cast("B")[:] = rows.tobytes()
    return _filtered(tex, SamplerState.WM_repeat)


@lru_cache(maxsize=1)
def surface_texture() -> Texture:
    return tile_array(SURFACES, "world_surfaces")


@lru_cache(maxsize=1)
def foliage_texture() -> Texture:
    rows = _pixels(FOLIAGE)[::-1]
    tex = Texture("foliage")
    tex.setup_2d_texture(rows.shape[1], rows.shape[0], Texture.T_unsigned_byte, Texture.F_rgba8)
    memoryview(tex.modify_ram_image()).cast("B")[:] = rows.tobytes()
    _filtered(tex, SamplerState.WM_clamp)
    sampler = SamplerState(tex.default_sampler)
    sampler.set_max_lod(5)      # smaller than this, one spray would bleed into the next
    tex.set_default_sampler(sampler)
    return tex


def make_geom(vertices, indices, name="world") -> Geom:
    data = GeomVertexData(name, vertex_format(), GeomEnums.UH_static)
    data.unclean_set_num_rows(len(vertices))
    data.modify_array_handle(0).copy_data_from(vertices.tobytes())
    tris = GeomTriangles(GeomEnums.UH_static)
    wide = len(vertices) > 65535
    tris.set_index_type(GeomEnums.NT_uint32 if wide else GeomEnums.NT_uint16)
    index = tris.modify_vertices()
    index.unclean_set_num_rows(len(indices))
    index.modify_handle().copy_data_from(np.asarray(indices).astype("<u4" if wide else "<u2").tobytes())
    tris.close_primitive()
    geom = Geom(data)
    geom.add_primitive(tris)
    return geom


@lru_cache(maxsize=None)
def clear_sight() -> Texture:
    """A map with no fog of war on it."""
    clear = Texture("clear sight")
    clear.setup_2d_texture(1, 1, Texture.T_unsigned_byte, Texture.F_rgba8)
    clear.set_clear_color((0, 0, 0, 0))
    clear.clear_image()
    return clear


def prepare_world(root) -> None:
    """Defaults every World Forge shader under ``root`` relies on: no shadows yet, no fog of war, nobody home, no damage."""
    bind_no_shadows(root)
    set_sight(root, clear_sight(), 1.0, 1.0)
    root.set_shader_input("lampLevel", 0.0)
    root.set_shader_input("lampColor", LVecBase3f(1.0, .71, .30))
    root.set_shader_input("battered", 0.0)


def set_sight(root, texture, width: float, depth: float) -> None:
    """The fog of war over a map ``width`` x ``depth`` world units: one texel per tile, first row north (z = 0)."""
    root.set_shader_input("sightMap", texture)
    root.set_shader_input("sightScale", LVecBase2f(1.0 / width, -1.0 / depth))


def dress(node, *, instanced=False) -> NodePath:
    """Shader and textures for a node that holds World Forge geometry."""
    node.set_shader(world_shader(instanced=instanced))
    node.set_shader_input("surfaces", surface_texture())
    node.set_shader_input("foliage", foliage_texture())
    node.set_two_sided(True)
    node.set_transparency(TransparencyAttrib.M_none, 1)
    return node


def on_footings(vertices: np.ndarray) -> np.ndarray:
    """A building whose walls go on down into the ground, so that none hangs in the air where its lot slopes."""
    deep = (vertices["vertex"][:, 1] < -.12) & ((vertices["surface"][:, 0] & LEAF) == 0)
    vertices = vertices.copy()
    vertices["vertex"][deep, 1] -= FOOTING
    return vertices


@lru_cache(maxsize=None)
def _loaded(path: str) -> tuple[WorldModel, Geom]:
    file = PROJECT_ROOT / path
    model = read_world_model(file)
    return model, make_geom(on_footings(model.vertices) if file.parent.name == "buildings" else model.vertices, model.indices, model.name)


def world_model(path) -> WorldModel:
    return _loaded(str(path))[0]


def world_model_geom(path) -> Geom:
    return _loaded(str(path))[1]


def world_model_node(path, *, shadow=True) -> NodePath:
    """A new node for this model. The geometry behind it is shared."""
    model, geom = _loaded(str(path))
    node = GeomNode(model.name)
    node.add_geom(geom)
    path = dress(NodePath(node))
    path.set_shader_input("lampColor", LVecBase3f(*model.glow))
    if shadow:
        cast_shadow(path)
    return path
