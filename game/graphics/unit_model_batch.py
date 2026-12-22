"""Draw every 3D character of one type with a single instanced draw call.

Per frame: ``begin()``, one ``add()`` per visible unit, ``flush()``. All types
share one buffer of per-unit data; each type's node only knows where its run of
units starts. Skinning happens on the GPU, so Python's cost per unit is a tuple.
"""
from __future__ import annotations

import numpy as np
from panda3d.core import (ColorWriteAttrib, CullBinEnums, CullBinManager, DepthTestAttrib, Geom, GeomEnums, GeomNode, GeomTriangles,
                          GeomVertexArrayFormat, GeomVertexData, GeomVertexFormat, NodePath,
                          OmniBoundingVolume, SamplerState, StencilAttrib, Texture, TransparencyAttrib)

from game.graphics.unit_model_asset import UnitModel, load_model, read_surfaces
from game.graphics.unit_model_shader import INSTANCE_TEXELS, SHADE, make_shader

MAX_UNITS = 1024
# Opaque, but after the ground markers (25), so a hero standing on the selection
# rectangle covers it; before every transparent effect (30).
_BIN = "unit_models"


def _stencil(test, on_pass) -> StencilAttrib:
    keep = StencilAttrib.SO_keep
    return StencilAttrib.make(True, test, keep, keep, on_pass, 1, 1, 1)


_UNMARK = _stencil(StencilAttrib.M_always, StencilAttrib.SO_zero)
_MARK = _stencil(StencilAttrib.M_always, StencilAttrib.SO_replace)
_UNMARKED = _stencil(StencilAttrib.M_not_equal, StencilAttrib.SO_keep)


def _vertex_format() -> GeomVertexFormat:
    array = GeomVertexArrayFormat()
    array.add_column("vertex", 3, Geom.NT_float32, Geom.C_point)
    array.add_column("normal", 3, Geom.NT_float32, Geom.C_normal)
    array.add_column("color", 4, Geom.NT_uint8, Geom.C_color)
    array.add_column("skin", 4, Geom.NT_float32, Geom.C_other)
    array.add_column("surface", 4, Geom.NT_uint8, Geom.C_other)
    fmt = GeomVertexFormat()
    fmt.add_array(array)
    return GeomVertexFormat.register_format(fmt)


def _buffer_texture(name: str, texels: int, usage) -> Texture:
    tex = Texture(name)
    tex.setup_buffer_texture(texels, Texture.T_float, Texture.F_rgba32, usage)
    return tex


def _surface_texture() -> Texture:
    """Weave, grain, scratches and grime, one layer per material. Mipmaps keep distant units calm."""
    size, rows = read_surfaces()
    tex = Texture("unit_surfaces")
    tex.setup_2d_texture_array(size, size, len(rows) // size, Texture.T_unsigned_byte, Texture.F_rgba8)
    memoryview(tex.modify_ram_image()).cast("B")[:] = rows[..., [2, 1, 0, 3]].tobytes()     # Panda keeps BGRA
    tex.set_minfilter(SamplerState.FT_linear_mipmap_linear)
    tex.set_magfilter(SamplerState.FT_linear)
    tex.set_wrap_u(SamplerState.WM_repeat)
    tex.set_wrap_v(SamplerState.WM_repeat)
    tex.set_anisotropic_degree(4)
    return tex


def _with_shade(model: UnitModel) -> tuple[np.ndarray, np.ndarray]:
    """The mesh plus one flat patch on the ground: a soft shadow for free in the same draw call."""
    patch = np.zeros(4, model.vertices.dtype)
    # It lies under the hips, so a falling body takes its shadow along. The normal holds the hips' resting place.
    hips = next((model.joints.index(j) for j in ("hips", "body", "pelvis") if j in model.joints), 0)
    skin = model.vertices["skin"]
    around = model.vertices["vertex"][(skin[:, 0] == hips) & (skin[:, 2] < .5)]
    patch["skin"][:, :2] = hips
    patch["normal"] = around.mean(axis=0) if len(around) else 0
    reach = min(model.radius, model.height * .6) * 1.25
    for i, (x, z) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        patch[i]["vertex"] = x * reach, .02 / model.world_scale, z * reach
        patch[i]["surface"] = SHADE, 255 * (x > 0), 255 * (z > 0), 0
    n = len(model.vertices)
    return np.concatenate([model.vertices, patch]), np.concatenate([[n, n + 1, n + 2, n, n + 2, n + 3], model.indices])


class _Draw:
    """One character type's GPU geometry, bone table and node."""

    __slots__ = ("model", "geom_node", "node", "count")

    def __init__(self, model: UnitModel, parent, shader, unit_data, surfaces):
        self.model = model
        self.count = 0
        vdata = GeomVertexData(model.name, _vertex_format(), GeomEnums.UH_static)
        vertices, indices = _with_shade(model)
        vdata.unclean_set_num_rows(len(vertices))
        vdata.modify_array_handle(0).copy_data_from(vertices.tobytes())
        tris = GeomTriangles(GeomEnums.UH_static)
        wide = len(vertices) > 65535
        tris.set_index_type(GeomEnums.NT_uint32 if wide else GeomEnums.NT_uint16)
        index = tris.modify_vertices()
        index.unclean_set_num_rows(len(indices))
        index.modify_handle().copy_data_from(indices.astype("<u4" if wide else "<u2").tobytes())
        tris.close_primitive()
        geom = Geom(vdata)
        geom.add_primitive(tris)
        self.geom_node = GeomNode(f"units_{model.name}")
        self.geom_node.add_geom(geom)
        # Unit positions live in a buffer Panda's culler cannot see.
        self.geom_node.set_bounds(OmniBoundingVolume())
        self.geom_node.set_final(True)
        bones = _buffer_texture(f"bones_{model.name}", len(model.bones) * 3, GeomEnums.UH_static)
        memoryview(bones.modify_ram_image()).cast("B")[:] = model.bones.astype("<f4").tobytes()
        self.node = NodePath(self.geom_node)
        self.node.reparent_to(parent)
        self.node.set_shader(shader)
        self.node.set_shader_input("unitData", unit_data)
        self.node.set_shader_input("boneData", bones)
        self.node.set_shader_input("surfaces", surfaces)
        self.node.set_shader_input("detailScale", model.world_scale / 0.57)
        self.node.set_shader_input("jointCount", float(len(model.joints)))
        self.node.set_shader_input("firstUnit", 0.0)
        bins = CullBinManager.get_global_ptr()
        if bins.find_bin(_BIN) == -1:
            bins.add_bin(_BIN, CullBinEnums.BT_fixed, 26)
        self.node.set_bin(_BIN, 0)
        self.node.hide()


class UnitModelBatch:
    def __init__(self, parent=None):
        self._parent = parent
        self._draws: dict[str, _Draw | None] = {}
        self._pending: dict[str, list] = {}
        self._shader = None
        self._data = None
        self._surfaces = None
        self._ghost = None          # the selected hero's see-through copy
        self._ghost_name = None
        self._selected = None
        self.dropped = 0

    def _draw_for(self, name: str) -> _Draw | None:
        if name not in self._draws:
            model = load_model(name)
            if model is None:
                self._draws[name] = None
            else:
                if self._shader is None:
                    if self._parent is None:
                        from ursina import scene
                        self._parent = scene
                    self._shader = make_shader()
                    self._data = _buffer_texture("unit_model_data", MAX_UNITS * INSTANCE_TEXELS,
                                                 GeomEnums.UH_dynamic)
                    self._surfaces = _surface_texture()
                self._draws[name] = _Draw(model, self._parent, self._shader, self._data, self._surfaces)
        return self._draws[name]

    def model(self, name: str) -> UnitModel | None:
        """The model to pose for ``name``; None means use the billboard."""
        draw = self._draw_for(name)
        return None if draw is None else draw.model

    def prewarm(self, names, gsg=None) -> int:
        """Load and upload types before play so a first spawn never hitches."""
        ready = [d for d in map(self._draw_for, names) if d is not None]
        if gsg is not None:
            for draw in ready:
                draw.node.prepare_scene(gsg)
        return len(ready)

    def begin(self) -> None:
        for units in self._pending.values():
            units.clear()
        self._selected = None

    def add(self, name, x, y, z, scale, cos_yaw, sin_yaw, frame_a, frame_b, blend,
            flash=0.0, opacity=1.0, selected=False, variety=0.0) -> None:
        """variety: 0..1, fixed per unit; moves its stains and shifts its colours a little."""
        units = self._pending.get(name)
        if units is None:
            self._draw_for(name)
            units = self._pending[name] = []
        if selected:
            self._selected = (name, len(units))
        units.append((x, y, z, scale, cos_yaw, sin_yaw, flash, opacity, frame_a, frame_b, blend, variety))

    def flush(self) -> int:
        rows = []
        first = {}
        for name, draw in self._draws.items():
            if draw is None:
                continue
            units = self._pending.get(name, ())
            room = MAX_UNITS - len(rows)
            if len(units) > room:
                self.dropped += len(units) - room
                units = units[:room]
            count = len(units)
            if count:
                first[name] = len(rows)
                draw.node.set_shader_input("firstUnit", float(len(rows)))
                rows.extend(units)
            if count != draw.count:
                # Panda treats an instance count of 0 as "not instanced".
                draw.node.set_instance_count(count)
                draw.node.show() if count else draw.node.hide()
                draw.count = count
        if rows:
            data = np.array(rows, "<f4").tobytes()
            memoryview(self._data.modify_ram_image()).cast("B")[:len(data)] = data
        self._sync_selected(first)
        return len(rows)

    def _sync_selected(self, first) -> None:
        chosen = self._selected
        if chosen is None or chosen[0] not in first:
            if self._ghost is not None:
                self._ghost.hide()
            return
        name, offset = chosen
        if self._ghost_name != name:
            if self._ghost is not None:
                self._ghost.remove_node()
            self._ghost = self._parent.attach_new_node("selected_hero_outline")
            hidden = make_shader(occluded=True)
            for sort, (shader, depth, stencil, colour) in enumerate((
                    # Mark the pixels where the hero is in plain view, so a cloak behind
                    # their own bow never counts as hidden.
                    (self._shader, DepthTestAttrib.M_always, _UNMARK, False),
                    (self._shader, DepthTestAttrib.M_less_equal, _MARK, False),
                    # Tint the rest in two steps, so overlapping limbs and plates colour
                    # each pixel once: the depth of what is hidden, then what matches it.
                    (hidden, DepthTestAttrib.M_greater, _UNMARKED, False),
                    (hidden, DepthTestAttrib.M_equal, _UNMARKED, True))):
                node = self._draws[name].node.copy_to(self._ghost)
                node.set_shader(shader)
                node.set_attrib(DepthTestAttrib.make(depth))
                node.set_attrib(stencil)
                node.set_bin("fixed", 100 + sort)
                node.set_instance_count(1)
                node.show()
                node.set_depth_write(depth == DepthTestAttrib.M_greater)
                if colour:
                    node.set_transparency(TransparencyAttrib.M_alpha)
                else:
                    node.set_attrib(ColorWriteAttrib.make(ColorWriteAttrib.C_off))
            self._ghost_name = name
        for node in self._ghost.children:
            node.set_shader_input("firstUnit", float(first[name] + offset))
        self._ghost.show()

    def destroy(self) -> None:
        for draw in self._draws.values():
            if draw is not None:
                draw.node.remove_node()
        if self._ghost is not None:
            self._ghost.remove_node()
            self._ghost = None
        self._draws.clear()
        self._pending.clear()
