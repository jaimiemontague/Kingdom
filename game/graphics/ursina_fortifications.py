"""Hearthwood fortifications. Bake painted masonry into the existing chunk meshes."""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from math import cos, pi, sin

from game.graphics.terrain_height import get_terrain_height

# Vertex paints from castle.glb and guardhouse.glb. The buildings have
# directional lighting, so bake similar shaded sides and bright tops here.
STONE = (204, 179, 153)
ASHLAR = ((199, 176, 155), STONE, (226, 203, 172), (185, 163, 143), (214, 190, 165))
CAP = (251, 228, 191)
TRIM = (229, 200, 163)
BASE = (89, 76, 89)
SLATE = (112, 98, 114)
MORTAR = (146, 123, 117)
WOOD = (107, 62, 42)
OAK = (182, 95, 47)
IRON = (61, 71, 91)
GOLD = (255, 190, 71)
MINT = (98, 236, 198)
RED = (184, 41, 41)
BLUE = (42, 120, 164)
CLAY = ((197, 74, 43), (229, 100, 51), (181, 58, 40), (211, 85, 43))
# Twelve faces with a flat front. Sample once for all turret bands.
RIM = tuple((sin((i-.5)*pi/6), cos((i-.5)*pi/6)) for i in range(12))


@lru_cache(maxsize=256)
def _tint(color, light):
    return tuple(min(1., c * light / 255) for c in color) + (1.,)


class Blocks:
    def __init__(self):
        self.vertices, self.colors, self.indices = [], [], []

    def quad(self, a, b, c, d, color, light):
        i = len(self.vertices)
        self.vertices.extend((a, b, c, d))
        self.colors.extend((_tint(color, light),) * 4)
        self.indices.extend((i, i+1, i+2, i, i+2, i+3))

    def box(self, x, y, z, width, height, depth, color):
        l, r = x - width/2, x + width/2
        b, t = y, y + height
        f, a = z - depth/2, z + depth/2
        self.quad((l,b,f), (r,b,f), (r,t,f), (l,t,f), color, .63)
        self.quad((l,b,a), (r,b,a), (r,t,a), (l,t,a), color, .57)
        self.quad((l,b,f), (l,b,a), (l,t,a), (l,t,f), color, .52)
        self.quad((r,b,f), (r,b,a), (r,t,a), (r,t,f), color, .68)
        self.quad((l,t,f), (r,t,f), (r,t,a), (l,t,a), color, 1.02)
        self.quad((l,b,f), (r,b,f), (r,b,a), (l,b,a), color, .45)

    def entity(self, *, overlay=False):
        from ursina import Entity, Mesh, color
        from ursina.shaders import unlit_shader
        mesh = Mesh(vertices=self.vertices, triangles=self.indices, colors=self.colors)
        node = Entity(model=mesh, shader=unlit_shader, color=color.white, texture="white_cube",
                      double_sided=True, collision=False, add_to_scene_entities=False)
        # Sample the neutral center of white_cube, not its gray outline.
        if not overlay:
            node.texture_offset = (.5, .5)
        node.hide(0b0001)
        if overlay:
            node.set_depth_test(False)
            node.set_depth_write(False)
            node.set_bin("fixed", 7)
        return node

    def turret(self, x, y, z, radius, height):
        """Faceted drums, recessed slate walk and pale crenels like the keep."""
        def band(bottom, top, scale, paint, lid=False):
            r = radius * scale
            for i, (u, v) in enumerate(RIM):
                a, b = RIM[i-1]
                light = round(.61 + .04*(a+u) - .015*(v+b), 2)
                self.quad((x+a*r, y+bottom, z+b*r), (x+u*r, y+bottom, z+v*r),
                          (x+u*r, y+top, z+v*r), (x+a*r, y+top, z+b*r), paint, light)
            if lid:
                # A fan of quads spans the dodecagon.
                for i in range(1, 11, 2):
                    self.quad(*((x+RIM[k][0]*r, y+top, z+RIM[k][1]*r)
                                for k in (0, i, i+1, i+2)), paint, 1.02)

        band(-.28, .20, 1.09, BASE, True)
        band(.19, .24, 1.06, TRIM, True)
        band(.23, height, 1., STONE)
        band(height-.19, height-.11, 1.04, BASE)
        band(height-.11, height-.045, 1.10, TRIM)
        band(height-.045, height, 1.10, SLATE, True)
        for i in range(8):
            u, v = sin(i*pi/4), cos(i*pi/4)
            def point(a, b, h):
                return (x + radius*(a*v+b*u), y+h, z + radius*(b*v-a*u))
            floor = [point(a,b,height) for a,b in ((-.22,.61), (.22,.61), (.22,1.08), (-.22,1.08))]
            top = [(px, py+.19, pz) for px,py,pz in floor]
            for j in range(4):
                self.quad(floor[j-1], floor[j], top[j], top[j-1], CAP, .53 if j%2 else .62)
            self.quad(*top, CAP, 1.02)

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
            for i, paint in enumerate((STONE, SLATE, TRIM, MORTAR)):
                self.box(x+(i-1.5)*.2, y+.04, z+(-1)**i*.16, .25, .11+.055*(i%3), .24, paint)
            return
        if section.gate:
            return
        damaged = section.hp * 2 < section.max_hp
        if across and along and not damaged:
            self.turret(x, y, z, .55, 1.02)
            return

        def block(offset, h, width, height, depth, paint):
            if across:
                self.box(x+offset, y+h, z, width, height, depth, paint)
            else:
                self.box(x, y+h, z+offset, depth, height, width, paint)

        # Split the visible faces at the joints. A second coplanar layer
        # would shimmer when the camera moves or zooms out.
        block(0, -.25, 1., .43, .55, BASE)
        block(0, .18, 1., .038, .51, TRIM)
        mortar = BASE if damaged else MORTAR

        def face(a, b, bottom, top, paint):
            low, high = y+bottom, y+top
            for side in (-1, 1):
                if across:
                    p = z + side*.234
                    self.quad((x+a,low,p), (x+b,low,p), (x+b,high,p), (x+a,high,p),
                              paint, .63 if side < 0 else .57)
                else:
                    p = x + side*.234
                    self.quad((p,low,z+a), (p,low,z+b), (p,high,z+b), (p,high,z+a),
                              paint, .52 if side < 0 else .68)

        # Close the ends, including exposed sides at a breach or a slope.
        for side in (-.5, .5):
            if across:
                p = x + side
                ends = (p, y+.218, z-.234), (p, y+.218, z+.234)
            else:
                p = z + side
                ends = (x-.234, y+.218, p), (x+.234, y+.218, p)
            a, b = ends
            self.quad(a, b, (b[0],y+.63,b[2]), (a[0],y+.63,a[2]), mortar, .55)

        seed = tx * 17 + ty * 29
        face(-.5, .5, .418, .43, mortar)
        for row, joints in enumerate(((-.5, 0., .5), (-.5, -.25, .25, .5))):
            bottom = .218 + row*.212
            for j, (a,b) in enumerate(zip(joints, joints[1:])):
                tone = (seed + row*3 + j*2) % len(ASHLAR)
                paint = (MORTAR if tone % 2 else SLATE) if damaged else ASHLAR[tone]
                face(a, a+.012, bottom, bottom+.2, mortar)
                face(a+.012, b, bottom, bottom+.2, paint)
        block(0, .63, 1., .055, .506, BASE)
        if damaged:
            block(0, .685, .94, .055, .52, MORTAR)
            if across and along:
                self.box(x, y-.22, z, .98, .89, .98, MORTAR)
            return
        block(0, .685, .997, .075, .55, TRIM)
        if (tx if across else ty) % 5 == 0:
            block(0, -.23, .57, .46, .71, BASE)
            block(0, .23, .49, .66, .64, STONE)
            block(0, .86, .54, .08, .69, BASE)
            block(0, .94, .58, .085, .73, CAP)
            block(0, 1.025, .33, .13, .42, TRIM)
            block(0, .42, .064, .28, .66, BASE)
        else:
            for offset in (-.25, .25):
                block(offset, .76, .255, .21, .31, CAP)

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

        # Work in gate-local coordinates. Both faces use the same decoration,
        # so the crest and gate state read from town and from the road.
        def point(p, h, d):
            return (x+d, y+h, z+p) if tx == u else (x+p, y+h, z+d)

        def panel(points, depth, paint, light=.64):
            for side in (-depth, depth):
                self.quad(*(point(p, h, side) for p, h in points), paint, light)

        for p in (-1.26, 1.26):
            self.turret(*point(p, 0, 0), .425, 1.55)
            banner = RED if s.locked else BLUE
            beam(self, p, 1.28, .53, .048, .91, GOLD)
            # Pointed standards with the keep's gold crown.
            panel(((p-.19,1.28), (p+.19,1.28), (p+.19,.68), (p-.19,.68)), .429, banner)
            panel(((p-.19,.68), (p+.19,.68), (p+.002,.58), (p-.002,.58)), .429, banner)
            panel(((p-.10,.86), (p+.10,.86), (p+.10,.94), (p-.10,.94)), .456, GOLD)
            for i in (-1,0,1):
                a = p + .068*i
                tip = p + .12*i
                panel(((a-.033,.94), (a+.033,.94), (tip+.003,1.07), (tip-.003,1.07)), .456, GOLD)

        # Shallow stone arch with individually painted voussoirs and a keystone.
        for i in range(9):
            a, b = (i-4.5)*pi/9, (i-3.5)*pi/9
            left, right = .91*sin(a), .91*sin(b)
            low, high = .74+.36*cos(a), .74+.36*cos(b)
            beam_top = 1.30
            panel(((left,low), (right,high), (right,beam_top), (left,beam_top)), .24, MORTAR)
            self.quad(point(left,low,-.24), point(right,high,-.24),
                      point(right,high,.24), point(left,low,.24), BASE, .5)
            panel(((left,low), (right,high), (right*1.15,high+.16*cos(b)),
                   (left*1.15,low+.16*cos(a))), .26, CAP if i%2 == 0 else STONE)
        beam(self, 0, 1.06, .22, .24, .55, TRIM)
        beam(self, 0, 1.3, 1.94, .087, .65, WOOD)
        # Short courses of fired clay echo the roof above the castle door.
        for side in (-1, 1):
            for row in range(3):
                eave = side*(.37-row*.12)
                h = 1.375 + row*.064
                for j in range(12):
                    a = -.96 + .16*j
                    self.quad(point(a,h,eave), point(a+.16,h,eave),
                              point(a+.16,h+.064,eave-side*.12), point(a,h+.064,eave-side*.12),
                              CLAY[(j*3 + row + j//4) % len(CLAY)], .82 if side < 0 else .71)
        beam(self, 0, 1.56, 1.9, .045, .09, CLAY[1])
        for i in range(-4, 5):
            beam(grille, i*.205, -.02, .068, 1.14, .097, IRON)
        for h in (.17, .71):
            beam(grille, 0, h, 1.82, .076, .14, WOOD)
            beam(grille, 0, h+.076, 1.82, .024, .14, OAK)
            for p in (-.62, 0, .62):
                beam(grille, p, h+.022, .043, .043, .20, GOLD)
        beam(grille, 0, .38, .239, .22, .18, RED if s.locked else GOLD)
        beam(grille, 0, .435, .057, .102, .255, IRON)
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
