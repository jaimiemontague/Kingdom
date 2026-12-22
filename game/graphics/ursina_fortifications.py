"""The town wall, put together from World Forge pieces (tools/world_forge/roster/walls.py), one per tile.

Pieces of an 8 x 8 tile block are merged into one mesh, rebuilt only when something in the block is
built, broken, mended or locked. Straight pieces lean with the ground, so the wall runs on without
steps or gaps. The portcullis moves, so each gate has a node of its own for it.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from game.graphics.terrain_height import get_terrain_height
from game.graphics.world_model_asset import LEAF

GOLD = (1.0, .745, .278, 1.0)
MINT = (.384, .925, .776, 1.0)
CHUNK = 8               # tiles
PIER_EVERY = 5          # tiles
ARCH_TOP = 1.55         # where the raised portcullis disappears into the gatehouse


def _pick(tile, choices):
    """The same choice for the same tile every time."""
    x, y = tile
    return choices[((x * 73856093) ^ (y * 19349663)) % 65521 % len(choices)]


def turned(vertices, out):
    """World Forge vertices turned so that their front looks towards ``out`` = (x, z), one of the four directions."""
    ox, oz = out
    v = vertices.copy()
    for part in ("vertex", "normal"):
        x, z = vertices[part][:, 0], vertices[part][:, 2]
        v[part][:, 0], v[part][:, 2] = -oz * x - ox * z, ox * x - oz * z
    if ox:      # wood grain that ran along X now runs along Z; see ``along`` in world_model_shader
        kind = v["surface"][:, 0]
        grain = (kind & LEAF) == 0
        kind[grain] ^= 48
    return v


def _joined(boundary, tile):
    x, y = tile
    return ((x - 1, y) in boundary or (x + 1, y) in boundary), ((x, y - 1) in boundary or (x, y + 1) in boundary)


def wall_piece(tile, section, ring) -> tuple[str, tuple[int, int]] | None:
    """Which model stands on this tile, and the direction (world x, z) its outside faces. A gate has its own."""
    x, y = tile
    across, along = _joined(ring.boundary, tile)
    if section.gate:
        return None
    if across and along:
        name = ("wall_stakes_corner" if not section.built else _pick(tile, ("wall_ruin_a", "wall_ruin_b")) if not section.hp
                else "wall_corner_broken" if section.hp * 2 < section.max_hp else "wall_corner")
        # The corner's two arms are its right-hand side and its front.
        arms = {(dx, -dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (x + dx, y + dy) in ring.boundary}
        out = next((o for o in ((0, -1), (1, 0), (0, 1), (-1, 0)) if {o, (-o[1], o[0])} <= arms), (0, -1))
        return name, out
    sides = ((0, 1), (0, -1)) if across or not along else ((1, 0), (-1, 0))
    dx, dy = next((d for d in sides if (x + d[0], y + d[1]) not in ring.interior), sides[0])
    if not section.built:
        name = "wall_stakes"
    elif not section.hp:
        name = _pick(tile, ("wall_ruin_a", "wall_ruin_b"))
    elif section.hp * 2 < section.max_hp:
        name = _pick(tile, ("wall_broken_a", "wall_broken_b"))
    elif (x if dy else y) % PIER_EVERY == 0:
        name = "wall_pier"
    else:
        name = _pick(tile, ("wall_a", "wall_a", "wall_b", "wall_a", "wall_a", "wall_c", "wall_a"))
    return name, (dx, -dy)


def gate_place(section, ring):
    """Middle of the gateway (x, z) and the direction its outside faces."""
    (tx, ty), (u, v) = section.tiles
    sides = ((1, 0), (-1, 0)) if tx == u else ((0, 1), (0, -1))
    dx, dy = next((d for d in sides if (tx + d[0], ty + d[1]) not in ring.interior), sides[0])
    return (tx + u + 1) / 2, -(ty + v + 1) / 2, (dx, -dy)


class _Mesh:
    """Pieces joined into one."""

    def __init__(self):
        self.vertices, self.indices, self.count = [], [], 0

    def add(self, name, x, z, out, *, lean=True):
        from game.graphics.world_model_node import world_model

        model = world_model(f"assets/models/walls/{name}.glb")
        v = turned(model.vertices, out)
        spot = v["vertex"]
        if lean:            # the wall runs at right angles to ``out``
            run = spot[:, 0] * -out[1] + spot[:, 2] * out[0]
            a, b = (get_terrain_height(x - out[1] * s, z + out[0] * s) for s in (-.5, .5))
            spot[:, 1] += (a + b) / 2 + run * (b - a)
        else:
            spot[:, 1] += get_terrain_height(x, z)
        spot[:, 0] += x
        spot[:, 2] += z
        self.vertices.append(v)
        self.indices.append(model.indices.astype(np.uint32) + self.count)
        self.count += len(v)

    def node(self, parent):
        from panda3d.core import GeomNode, LVecBase3f, NodePath

        from game.graphics.sun_shadow import cast_shadow
        from game.graphics.world_model_node import dress, make_geom, world_model

        holder = GeomNode("town wall")
        if self.count:
            holder.add_geom(make_geom(np.concatenate(self.vertices), np.concatenate(self.indices), "town wall"))
        node = dress(NodePath(holder))
        node.set_shader_input("lampLevel", 1.0)         # the gate's lanterns always burn
        node.set_shader_input("lampColor", LVecBase3f(*world_model("assets/models/walls/gate.glb").glow))
        cast_shadow(node)
        node.reparent_to(parent)
        return node


def _portcullis(x, y, z, out, parent):
    from math import atan2, degrees

    from panda3d.core import GeomNode, NodePath

    from game.graphics.world_model_node import dress, world_model_geom

    holder = GeomNode("portcullis")
    holder.add_geom(world_model_geom("assets/models/walls/gate_portcullis.glb"))
    node = dress(NodePath(holder))
    node.reparent_to(parent)
    node.set_pos(x, y, z)
    node.set_hpr(-degrees(atan2(out[0], -out[1])), 0, 0)
    return node


def raise_portcullis(node, ground, lift):
    """Slide it up; what would stick out of the gatehouse roof is squeezed in under it."""
    height = 1.17
    node.set_y(ground + lift)
    node.set_sy(min(1.0, max(.05, (ARCH_TOP - lift) / height)))


def _plan_lines(plan):
    """Where the wall would go, before the player says yes: bars seen through everything."""
    from ursina import Entity, Mesh, color
    from ursina.shaders import unlit_shader

    corners = [(a, b, c) for a in (-.5, .5) for b in (0, 1) for c in (-.5, .5)]
    sides = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
    light = (.52, .68, .45, 1.02, .63, .57)
    points, paints, order = [], [], []
    gates = {t for pair in plan.gates for t in pair}
    for tile in sorted(plan.boundary):
        across, along = _joined(plan.boundary, tile)
        x, z, thin = tile[0] + .5, -tile[1] - .5, .56 if tile in gates else .23
        w, d, y = .92 if across else thin, .92 if along else thin, get_terrain_height(x, z) + .1
        for side, k in zip(sides, light):
            i = len(points)
            points += [(x + corners[c][0] * w, y + corners[c][1] * .12, z + corners[c][2] * d) for c in side]
            paints += [tuple(min(1.0, v * k) for v in (GOLD if tile in gates else MINT)[:3]) + (1.0,)] * 4
            order += [i, i + 1, i + 2, i, i + 2, i + 3]
    node = Entity(model=Mesh(vertices=points, triangles=order, colors=paints), shader=unlit_shader, color=color.white,
                  texture="white_cube", double_sided=True, collision=False, add_to_scene_entities=False)
    node.hide(0b0001)
    node.set_depth_test(False)
    node.set_depth_write(False)
    node.set_bin("fixed", 7)
    return node


class FortificationView:
    def __init__(self):
        self.world = None
        self.revision = -1
        self.chunks = {}        # block -> (what stood in it when it was built, node)
        self.bars = {}          # gate -> [node, ground height, lift shown]
        self.preview = None
        self.ghost = None

    def _clear(self):
        from ursina import destroy

        for _, node in self.chunks.values():
            node.remove_node()
        for node, *_ in self.bars.values():
            node.remove_node()
        if self.ghost is not None:
            destroy(self.ghost)
        if self.chunks:
            from game.graphics.sun_shadow import shadows_changed

            shadows_changed()
        self.__init__()

    def sync(self, world, town, fog_revision, layer):
        if world is not self.world or layer:
            self._clear()
            self.world = world
        if not town or layer:
            return
        if self.preview is not town.preview:
            from ursina import destroy

            if self.ghost is not None:
                destroy(self.ghost)
                self.ghost = None
            self.preview = town.preview
            if self.preview:
                self.ghost = _plan_lines(self.preview)
        if town.revision != self.revision:
            self._rebuild(town)
            self.revision = town.revision
        for gate, bars in self.bars.items():
            if gate.lift != bars[2]:
                bars[2] = gate.lift
                raise_portcullis(bars[0], bars[1], gate.lift)

    def _rebuild(self, town):
        from ursina import scene

        from game.graphics.sun_shadow import shadows_changed

        groups = defaultdict(list)
        for (x, y), s in town.by_tile.items():
            groups[x // CHUNK, y // CHUNK].append(((x, y), s.built, s.hp > 0, s.hp * 2 < s.max_hp, s.locked))
        if town.quarry:
            groups.setdefault(tuple(i // CHUNK for i in town.quarry), [])
        for key, signature in groups.items():
            old = self.chunks.get(key)
            if old and old[0] == signature:
                continue
            if old:
                old[1].remove_node()
            mesh = _Mesh()
            for tile, *_ in signature:
                section = town.by_tile[tile]
                ring = town.rings[section.ring - 1]
                piece = wall_piece(tile, section, ring)
                if piece:
                    name, out = piece
                    mesh.add(name, tile[0] + .5, -tile[1] - .5, out, lean="corner" not in name)
                elif tile == section.tiles[0]:
                    self._gate(mesh, section, ring, scene)
            if town.quarry and tuple(i // CHUNK for i in town.quarry) == key:
                mesh.add("quarry", town.quarry[0] + .5, -town.quarry[1] - .5, (0, -1), lean=False)
            self.chunks[key] = signature, mesh.node(scene)
            shadows_changed()

    def _gate(self, mesh, section, ring, scene):
        if section in self.bars:
            self.bars.pop(section)[0].remove_node()
        x, z, out = gate_place(section, ring)
        if not section.built or not section.hp:
            mesh.add("gate_ruin" if section.built else "gate_stakes", x, z, out, lean=False)
            return
        mesh.add("gate", x, z, out, lean=False)
        mesh.add("gate_banners_locked" if section.locked else "gate_banners_open", x, z, out, lean=False)
        ground = get_terrain_height(x, z)
        bars = _portcullis(x, ground, z, out, scene)
        raise_portcullis(bars, ground, section.lift)
        self.bars[section] = [bars, ground, section.lift]
