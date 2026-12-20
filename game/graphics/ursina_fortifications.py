"""Batched masonry. Only dirty spans rebuild. Gates animate by translation."""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

from game.graphics.terrain_height import get_terrain_height

STONE = (161, 156, 148)
CAP = (216, 202, 171)
BASE = (105, 105, 111)
WOOD = (112, 68, 40)
IRON = (59, 62, 73)
GOLD = (249, 181, 77)
MINT = (98, 236, 198)
RED = (213, 59, 43)


@lru_cache(maxsize=256)
def _tint(color, light):
    return tuple(min(1., c * light / 255) for c in color) + (1.,)


class Blocks:
    def __init__(self):
        self.vertices, self.colors, self.indices = [], [], []

    def box(self, x, y, z, width, height, depth, color):
        l, r = x - width/2, x + width/2
        b, t = y, y + height
        f, a = z - depth/2, z + depth/2
        corners = ((l,b,f), (r,b,f), (r,t,f), (l,t,f), (l,b,a), (r,b,a), (r,t,a), (l,t,a))
        for face, light in (((0,1,2,3), .88), ((4,5,6,7), .72), ((0,4,7,3), .66),
                            ((1,5,6,2), .81), ((3,2,6,7), 1.08), ((0,1,5,4), .54)):
            i = len(self.vertices)
            self.vertices.extend(corners[k] for k in face)
            self.colors.extend((_tint(color, light),) * 4)
            self.indices.extend((i, i+1, i+2, i, i+2, i+3))

    def entity(self, *, overlay=False):
        from ursina import Entity, Mesh, color
        from ursina.shaders import unlit_shader
        mesh = Mesh(vertices=self.vertices, triangles=self.indices, colors=self.colors)
        node = Entity(model=mesh, shader=unlit_shader, color=color.white, texture="white_cube",
                      double_sided=True, collision=False, add_to_scene_entities=False)
        node.hide(0b0001)
        if overlay:
            node.set_depth_test(False)
            node.set_depth_write(False)
            node.set_bin("fixed", 7)
        return node

    def span(self, tile, section, boundary):
        tx, ty = tile
        x, z = tx + .5, -ty - .5
        y = get_terrain_height(x, z)
        across = (tx-1, ty) in boundary or (tx+1, ty) in boundary
        along = (tx, ty-1) in boundary or (tx, ty+1) in boundary
        if not section.built:
            self.box(x, y+.055, z, .89 if across else .19, .075, .89 if along else .19,
                     GOLD if section.gate else MINT)
            return
        if not section.hp:
            self.box(x, y-.05, z, .85, .14, .65, BASE)
            for i in (-1, 1):
                self.box(x+i*.29, y+.04, z-i*.18, .31, .19, .3, STONE)
            return
        if section.gate:
            return
        corner = across and along
        w, d = (1.02 if across else .47), (1.02 if along else .47)
        damaged = section.hp * 2 < section.max_hp
        stone = (132, 117, 108) if damaged else STONE
        self.box(x, y-.24, z, w+.08, .44, d+.08, BASE)
        # Two courses with offset joints and a projecting coping.
        self.box(x, y+.18, z, w, .25, d, stone)
        if not corner:
            length = .35 if (tx+ty) % 2 else .65
            for offset, span, tint in ((length/2-.5, length, stone),
                                       (length/2, 1-length, (179, 171, 157))):
                self.box(x + (offset if across else 0), y+.435, z + (offset if along else 0),
                         span-.01 if across else w, .21, span-.01 if along else d, tint)
        else:
            self.box(x, y+.43, z, w, .215, d, stone)
        self.box(x, y+.63, z, w+.06, .11, d+.06, CAP)
        if not damaged:
            self.box(x, y+.74, z, .44, .21, .44, stone)
            self.box(x, y+.95, z, .46, .05, .46, CAP)
        if corner or (tx if across else ty) % 5 == 0:
            self.box(x, y-.12, z, .72, .93, .72, BASE)
            self.box(x, y+.81, z, .8, .15, .8, CAP)
            self.box(x, y+.96, z, .58, .19, .58, STONE)

    def gate(self, s):
        (tx, ty), (u, v) = s.tiles
        x, z = (tx+u+1)/2, -(ty+v+1)/2
        y = get_terrain_height(x, z)
        grille = Blocks()

        def beam(batch, offset, h, w, height, d, color):
            base = 0 if batch is grille else y
            if tx == u:
                batch.box(x, base+h, z+offset, d, height, w, color)
            else:
                batch.box(x+offset, base+h, z, w, height, d, color)

        for sign in (-1, 1):
            p = 1.23 * sign
            beam(self, p, -.25, .68, 1.68, .85, STONE)
            beam(self, p, -.18, .75, .47, .94, BASE)
            beam(self, p, 1.26, .77, .14, .95, CAP)
            beam(self, p, 1.4, .64, .22, .8, BASE)
            beam(self, p, 1.62, .68, .09, .86, CAP)
            beam(self, p, .83, .18, .25, .88, IRON)
            beam(self, p, 1.71, .36, .13, .51, STONE)
            # Banners on the two traffic faces make lock state legible
            # from either approach or from a rotated camera.
            banner = RED if s.locked else (40, 111, 161)
            beam(self, p, .44, .37, .68, .9, banner)
            beam(self, p, 1.09, .46, .07, .95, GOLD)
            beam(self, p, .53, .085, .39, .93, GOLD)
        beam(self, 0, 1.02, 1.88, .3, .59, WOOD)
        beam(self, 0, 1.32, 1.94, .12, .7, CAP)
        for p in (-.64, 0, .64):
            beam(self, p, 1.44, .32, .2, .54, STONE)
        beam(self, 0, .91, .38, .44, .63, RED if s.locked else (43, 99, 131))
        beam(self, 0, 1.04, .14, .14, .65, GOLD)
        for i in range(-4, 5):
            beam(grille, i*.205, -.02, .078, 1.1, .1, IRON)
        for h in (.18, .77):
            beam(grille, 0, h, 1.83, .11, .14, WOOD)
        beam(grille, 0, .42, .27, .24, .18, GOLD if not s.locked else RED)
        bars = grille.entity()
        bars.base_height = y
        bars.y = y
        bars.last_lift = 0.
        return bars


class FortificationView:
    def __init__(self):
        self.world = None
        self.revision = -1
        self.chunks = {}
        self.bars = {}
        self.preview = None
        self.ghost = None

    def sync(self, world, town, fog_revision, layer):
        from ursina import destroy
        if world is not self.world or layer:
            for _, node in self.chunks.values():
                destroy(node)
            for node in self.bars.values():
                destroy(node)
            if self.ghost is not None:
                destroy(self.ghost)
            self.__init__()
            self.world = world
        if not town or layer:
            return
        if self.preview is not town.preview:
            if self.ghost is not None:
                destroy(self.ghost)
                self.ghost = None
            self.preview = town.preview
            if self.preview:
                lines = Blocks()
                gates = {t for pair in self.preview.gates for t in pair}
                for i, j in sorted(self.preview.boundary):
                    x, z = i+.5, -j-.5
                    along = (i, j+1) in self.preview.boundary or (i, j-1) in self.preview.boundary
                    across = (i+1, j) in self.preview.boundary or (i-1, j) in self.preview.boundary
                    size = .56 if (i,j) in gates else .23
                    lines.box(x, get_terrain_height(x, z)+.1, z, .92 if across else size,
                              .12, .92 if along else size, GOLD if (i,j) in gates else MINT)
                self.ghost = lines.entity(overlay=True)
        if town.revision != self.revision:
            self._rebuild(town, destroy)
            self.revision = town.revision
        for gate, bars in self.bars.items():
            if gate.lift != bars.last_lift:
                bars.last_lift = gate.lift
                bars.y = bars.base_height + gate.lift
                bars.enabled = gate.lift < 1

    def _rebuild(self, town, destroy):
        groups = defaultdict(list)
        for (x, y), s in town.by_tile.items():
            groups[x // 8, y // 8].append(((x,y), s.built, s.hp > 0, s.hp * 2 < s.max_hp, s.locked))
        if town.quarry:
            groups.setdefault(tuple(i // 8 for i in town.quarry), [])
        for key, signature in groups.items():
            old = self.chunks.get(key)
            if old and old[0] == signature:
                continue
            if old:
                destroy(old[1])
            batch = Blocks()
            for tile, *_ in signature:
                section = town.by_tile[tile]
                batch.span(tile, section, town.rings[section.ring - 1].boundary)
                if section.gate and tile == section.tiles[0]:
                    if section in self.bars:
                        destroy(self.bars.pop(section))
                    if section.hp:
                        self.bars[section] = batch.gate(section)
            if town.quarry and tuple(i // 8 for i in town.quarry) == key:
                x, z = town.quarry[0]+.5, -town.quarry[1]-.5
                h = get_terrain_height(x, z)
                for i in range(3):
                    batch.box(x-.25+i*.2, h, z+.18-i*.15, .32, .23+i*.1, .34, CAP)
            self.chunks[key] = signature, batch.entity()
