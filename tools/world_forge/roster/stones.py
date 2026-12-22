"""Stones, dead wood and small props lying about: rocks, flagstones, rubble, logs, fires.

Sculpted in metres, exported at a third of that. These are drawn by the thousand, so stones are not
lumps with thousands of dents: ``crag`` knocks flat pieces off a block and rounds the edges a little,
which is how field stone breaks, and the shader does the grain, cracks and moss.
"""
from math import cos, pi, radians, sin

import bmesh
from mathutils import Matrix, Vector

from kit import CLAY, DARK_STONE, IRON, M, OLD_TIMBER, SHINGLE, STONE, TIMBER, Build, mix, rgb, tint
from roster import model

SCALE = .333
ROCK = [M.rock(c) for c in ("#6d685d", "#5e5a52", "#777064", "#55524c")]
LICHEN = [M.rock("#8a8670"), M.rock("#7f7752")]
CHAR = "#26211d"
GREENS = ["#566038", "#4e5833", "#5f683f"]


def crag(b, at, size, color, *, chips=7, worn=.03, sink=.25, rot=None, square=.80, split=None, lichen=True, **kw):
    """A broken stone: a block of ``size`` metres (what shows above ground) with ``chips`` corners knocked off.

    worn: how far its edges are rounded (0: sharp, a third of the triangles). square: 1 a dressed block .. .6 a rough lump.
    split: (turn, offset, gap): cracked in two along an upright plane, one half settled and tilted."""
    x, y, z = size
    block = Vector((x / 2, y * (1 + sink) / 2, z / 2))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((x, y * (1 + sink), z, 1)))
    planes, spin = [], b.rng.random() * 6
    for i in range(chips):
        a = spin + 2 * pi * (i + b.rng.random() * .7) / chips
        d = Vector((sin(a), b.rng.choice((.25, .6, 1.0, 1.7)) + b.vary(.15), cos(a))).normalized()
        reach = sum(abs(d[k]) * block[k] for k in range(3))         # as far as the block's own corner
        planes.append((d * reach * min(.97, square + b.vary(.09)), d))
    halves = [planes]
    if split:
        turn, off, gap = split
        d = Vector((sin(radians(turn)), .12, cos(radians(turn)))).normalized()
        halves = [planes + [(d * (off - gap / 2), d)], planes + [(d * (off + gap / 2), -d)]]
    pull, shear = (1 - square) * b.rng.uniform(.2, .8), b.vary(1 - square)       # narrower at the top, and leaning
    paints = [color, tint(color, 1.12), tint(color, .88)] + ([mix(color, c, .55) for c in LICHEN] if lichen else [])
    with b.at(at, rot or (b.vary(7), b.rng.uniform(0, 360), b.vary(7))):
        for h, cuts in enumerate(halves):
            part = bm.copy()
            for co, no in cuts:
                bmesh.ops.bisect_plane(part, geom=part.verts[:] + part.edges[:] + part.faces[:], plane_co=co, plane_no=no, clear_outer=True)
            hull = bmesh.new()
            for v in part.verts:
                hull.verts.new(v.co)
            bmesh.ops.convex_hull(hull, input=hull.verts[:])
            bmesh.ops.dissolve_limit(hull, angle_limit=.03, verts=hull.verts[:], edges=hull.edges[:])
            hull.verts.index_update()
            slim = [1 - pull * (v.co.y / block.y) for v in hull.verts]
            verts = [Vector((v.co.x * k + shear * v.co.y, v.co.y + y * (1 - sink) / 2, v.co.z * k)) for v, k in zip(hull.verts, slim)]
            faces = [[v.index for v in f.verts] for f in hull.faces]
            tones = [(3 + b.rng.randrange(2)) if lichen and f.normal.y > .5 and b.rng.random() < .6 else b.rng.randrange(3) for f in hull.faces]
            with b.at((0, -.05 * y * h, 0), (b.vary(4) * h, 0, b.vary(4) * h)):
                b.solid(verts, faces, paints, face_colors=tones, bevel=worn, **{"crease": 34 if worn else 20, "edge": .9 if worn else .25, **kw})
            part.free()
            hull.free()
    bm.free()


def pebbles(b, places, size, colors=ROCK):
    """Small stones: [(x, z)], 20-odd triangles each."""
    for x, z in places:
        s = size * b.rng.uniform(.6, 1.3)
        crag(b, (x, 0, z), (s * 1.3, s * .62, s), b.pick(colors, .12), chips=4, worn=0, sink=.5, square=.76)


def sprigs(b, places, size=.34, spray="grass"):
    """Grass leaning away from the middle of the model: [(x, z)]. 2 triangles each."""
    for x, z in places:
        out = Vector((x, 0, z)).normalized()
        up = b.rng.uniform(.45, .9)
        b.card(spray, (x, -.03, z), (out.x, up, out.z), size * 1.1, size * b.rng.uniform(.8, 1.2), tint(M.plain(b.rng.choice(GREENS)), 1 + b.vary(.12)),
               face=(-out.x * up, 1, -out.z * up), normal=(out.x * .3, 1, out.z * .3), sway=.5, reach=0)


# ---- rocks ---------------------------------------------------------------------------------
@model("environment/rock_small_hearthwood.glb", scale=SCALE)
def ledge():
    """A low tilted stone, a piece fallen off it."""
    b = Build(41)
    crag(b, (-.08, 0, -.06), (.88, .50, .72), ROCK[0], chips=9, rot=(-8, 20, 12), square=.72)
    crag(b, (.30, 0, .28), (.40, .24, .34), ROCK[1], chips=6, worn=0, rot=(10, 60, -14), square=.72)
    pebbles(b, [(-.36, .32), (.04, .46), (.46, -.04)], .14)
    sprigs(b, [(-.46, -.10), (-.14, .38), (.38, -.30), (.48, .16), (-.20, -.42)])
    return b


@model("environment/rock_tall_hearthwood.glb", scale=SCALE)
def standing():
    """A leaning shard, cracked through, with its own splinters round the foot."""
    b = Build(44)
    crag(b, (.03, 0, -.06), (.76, 1.06, .66), ROCK[1], chips=8, rot=(5, 25, -9), split=(70, .05, .04), square=.70)
    crag(b, (-.34, 0, .24), (.42, .38, .36), ROCK[0], chips=5, worn=0, rot=(-12, 40, 20), square=.72)
    crag(b, (.30, 0, .36), (.40, .18, .30), ROCK[2], chips=5, worn=0, square=.72)
    pebbles(b, [(-.04, .50), (.48, .0)], .14)
    sprigs(b, [(-.44, -.12), (.10, .36), (.42, .10), (-.18, .46), (.22, -.44)], .38)
    return b


@model("environment/stone_small_hearthwood.glb", scale=SCALE)
def fieldstones():
    """Stones a plough turned up: a handful, weathered round, half sunk."""
    b = Build(47)
    crag(b, (-.22, 0, -.14), (.64, .42, .52), ROCK[2], chips=6, worn=.045, sink=.35, square=.70)
    crag(b, (.24, 0, .14), (.54, .30, .46), ROCK[0], chips=5, worn=.045, sink=.35, square=.70)
    for x, z, s, c in ((.26, -.34, .30, 1), (-.20, .32, .32, 3)):
        crag(b, (x, 0, z), (s, s * .55, s * .8), ROCK[c], chips=5, worn=0, square=.70)
    pebbles(b, [(.54, -.06), (-.54, .16)], .13)
    sprigs(b, [(.02, .30), (.52, .04), (-.46, .14), (.05, -.42), (.24, .48)], .32)
    return b


@model("environment/rock_hearthwood.glb", scale=SCALE)
def boulder():
    """A field boulder too big to move, split by frost long ago."""
    b = Build(54)
    crag(b, (-.08, 0, -.10), (2.10, 1.20, 1.66), ROCK[0], chips=12, worn=.05, rot=(3, 14, -4), split=(64, .20, .10), square=.72)
    crag(b, (.84, 0, .56), (.62, .42, .52), ROCK[1], chips=6, worn=0, rot=(14, 30, -18), square=.72)
    crag(b, (-.86, 0, .60), (.50, .26, .42), ROCK[2], chips=5, worn=0, square=.72)
    pebbles(b, [(.34, .90), (-.36, .88), (1.10, -.10)], .20)
    sprigs(b, [(-1.0, .16), (-.60, .80), (.10, .82), (.60, .84), (1.06, .22), (-.70, -.76), (.60, -.80), (.24, .70)], .46)
    sprigs(b, [(-.96, .40), (.98, -.36)], .52, "fern")
    return b


def flag(b, at, size, color, *, sides=6, yaw=0.0, rise=.10):
    """A flat worn stone let into the ground: only its top and rounded edge show. 3 triangles a side."""
    n, (x0, z0) = sides, at
    slope, verts = (b.vary(.09), b.vary(.09)), []
    ring = [(a, b.rng.uniform(.80, 1.12)) for a in (2 * pi * (k + b.vary(.30)) / n for k in range(n))]
    for k, y in ((1.0, -.05), (.84, rise)):
        for a, r in ring:
            x, z = size[0] / 2 * r * k * sin(a), size[1] / 2 * r * k * cos(a)
            verts.append((x, y + (x * slope[0] + z * slope[1] + b.vary(.008)) * (y > 0), z))
    verts.append((b.vary(.03), rise - .014, b.vary(.03)))       # hollowed by feet
    with b.at((x0, 0, z0), (0, yaw, 0)):
        b.solid(verts, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)] + [(n + k, n + (k + 1) % n, 2 * n) for k in range(n)], color, crease=44, dirt=.7, edge=.3)


@model("environment/path_stone_hearthwood.glb", scale=SCALE)
def flagstones():
    """What is left of the paving: a few flags with cobbles between them, sunk in the dirt."""
    b = Build(59)
    flags = [M.stone(c) for c in ("#756a58", "#675d4e", "#7c705d", "#6d624f")]
    for x, z, w, d, yaw, n in ((-.86, .16, .84, .64, 10, 7), (-.20, -.32, .74, .58, -14, 6), (.34, .26, .92, .60, 6, 7), (1.04, -.22, .62, .60, 30, 6)):
        flag(b, (x, z), (w, d), b.pick(flags), sides=n, yaw=yaw, rise=.07 + b.vary(.015))
    for x, z, s in ((-.30, .30, .30), (-.10, .62, .24), (.36, -.46, .32), (.66, -.60, .22), (1.14, .34, .32), (-1.16, -.34, .28), (-.78, -.46, .24), (.14, -.74, .18), (-1.34, .40, .18)):
        flag(b, (x, z), (s, s * .84), b.pick(flags, .16), sides=5, yaw=b.vary(90), rise=.05 + b.vary(.015))
    return b


# ---- what is left of a building ----------------------------------------------------------------
def heap(b, radii, height, color="#6a6154", *, sides=9, foot=-.40):
    """Dust, mortar and crumbs, or ash, piled up under the bigger pieces."""
    rx, rz = radii
    spin = b.rng.random() * 6
    verts = []
    for y, k in ((foot, 1.25), (height * .60, .70), (height, .26)):
        for i in range(sides):
            a, q = 2 * pi * i / sides, k * (1 + .13 * sin(3 * i + spin) + b.vary(.05))
            verts.append((rx * q * sin(a), y + b.vary(.12) * height * (y > 0), rz * q * cos(a)))
    faces = [(sides * j + i, sides * j + (i + 1) % sides, sides * j + sides + (i + 1) % sides, sides * j + sides + i) for j in range(2) for i in range(sides)]
    b.solid(verts, faces + [tuple(range(2 * sides, 3 * sides))], M.earth(color), crease=60, dirt=FRESH)


def burnt(b, a, z, size, color="#4d3b2c", *, splinter=.16, sides=5, from_=.15):
    """A timber that broke and burned: sound wood at ``a``, black splinters at ``z``. from_: where the black begins."""
    a, z = Vector(a), Vector(z)
    way = (z - a).normalized()
    side = way.cross(Vector((0, 1, .01))).normalized()
    up = side.cross(way)
    verts = []
    for t, k in ((0, 1.0), (.55, 1.04), (.86, .92), (1.0, .50)):
        for i in range(sides):
            q = 2 * pi * (i + .5) / sides
            far = b.rng.uniform(-.8, 1) * splinter if t == 1.0 else b.vary(.02)
            verts.append(a + (z - a) * t + way * far + (side * cos(q) + up * sin(q)) * size * .62 * k * (1 + b.vary(.08)))
    verts.append(a + (z - a) * .84)         # the splinters stand round a hollow
    faces = [(sides * j + i, sides * j + (i + 1) % sides, sides * j + sides + (i + 1) % sides, sides * j + sides + i) for j in range(3) for i in range(sides)]
    faces += [tuple(range(sides))] + [(3 * sides + i, 3 * sides + (i + 1) % sides, 4 * sides) for i in range(sides)]
    b.solid(verts, faces, M.wood(color), crease=30, dirt=FRESH,
            paint=lambda p, c: mix(c, CHAR, min(1, max(0, ((Vector(p) - a).dot(way) / (z - a).length - from_) * 2.4))))


DUSTY = [mix(c, "#5f5040", k) for c in STONE for k in (.35, .60)] + [mix(c, "#33291f", .58) for c in DARK_STONE[:3]]     # fresh ruins: mortar dust and soot, no moss yet
FRESH = .42


def blocks(b, places, colors=DUSTY, *, tumbled=24, chips=3):
    """Building stones, once square: [(x, y, z, size)] or with a turn at the end. y: height of the underside. About 20 triangles each."""
    for x, y, z, s, *yaw in places:
        crag(b, (x, y, z), (s * b.rng.uniform(1.0, 1.65), s * b.rng.uniform(.58, .86), s), b.pick(colors, .20), chips=chips, worn=0, sink=0, square=.80, lichen=False,
             rot=(b.vary(tumbled), yaw[0] if yaw else b.rng.uniform(0, 360), b.vary(tumbled)), dirt=FRESH)


def rubble(seed, dust="#6a6154", height=.22):
    b = Build(seed)
    heap(b, (.47, .45), height, dust)
    return b


@model("environment/rubble_0_hearthwood.glb", scale=SCALE)
def fallen_corner():
    """A stub of wall still standing, the rest at its feet."""
    b = rubble(61)
    blocks(b, [(-.27, .02, -.17, .26, 8), (.08, .02, -.21, .24, -4), (-.11, .20, -.19, .26, 3), (-.30, .37, -.18, .20, 12)], tumbled=4, chips=2)
    burnt(b, (.44, .06, .26), (.0, .54, -.06), .11)
    blocks(b, [(-.30, .06, .26, .24), (.34, .04, -.10, .20), (.0, .13, .16, .17), (.16, .08, .36, .13), (-.08, .03, .42, .15), (.42, .0, .02, .12), (-.46, .02, .06, .13)])
    return b


@model("environment/rubble_1_hearthwood.glb", scale=SCALE)
def crossed_beams():
    """Roof timbers that came down across each other."""
    b = rubble(62, "#5d554a", .26)
    burnt(b, (-.50, .02, .22), (.36, .50, -.16), .14, splinter=.20)
    burnt(b, (.46, .06, .34), (-.26, .44, -.30), .12)
    burnt(b, (.08, .12, .50), (.0, .36, -.10), .09, "#574534")
    blocks(b, [(-.28, .08, -.14, .25), (.32, .04, -.32, .22), (.10, .18, .06, .15), (-.10, .02, -.42, .17), (.44, .02, .04, .14), (-.30, .04, .40, .18), (.26, .08, .26, .11), (-.06, .06, .46, .11)])
    return b


def shingles(b, places, colors, size=(.17, .022, .30), loose=28):
    for x, y, z, yaw in places:
        b.box((x, y, z), size, b.pick(colors, .18), rot=(b.vary(loose), yaw + b.vary(loose * .6), b.vary(loose)), bevel=0, dirt=FRESH, edge=.3)


@model("environment/rubble_2_hearthwood.glb", scale=SCALE)
def fallen_roof():
    """A corner of the roof come down whole, rafters charred, half its shingles still nailed on."""
    b = rubble(63, "#5a5146", .20)
    for x in (-.26, .18):
        burnt(b, (x + .03, -.02, .44), (x, .56, -.30), .085, "#5a4633", sides=4)
    with b.at((-.04, .055, .42), (38, 0, 0)):       # lying on the slope of the rafters
        shingles(b, [(x + b.vary(.03), .075 + .014 * row, -.12 - .18 * row + b.vary(.035), 0) for row in range(3) for x in (-.30, -.12, .06, .24)[row % 2:4 - row // 2] if (row, x) != (1, .06)], SHINGLE, loose=8)
    shingles(b, [(.36, .14, .30, 40), (-.40, .10, .28, -30), (.10, .06, .50, 70)], SHINGLE)
    blocks(b, [(-.30, .06, -.34, .24), (.20, .06, -.38, .22), (.42, .02, .12, .13), (-.20, .02, .50, .13)])
    return b


@model("environment/rubble_3_hearthwood.glb", scale=SCALE)
def fallen_chimney():
    """A chimney lying where it fell, still half in one piece, with its pot."""
    b = rubble(64, height=.20)
    with b.at((-.04, .12, -.04), (0, 28, 6)):
        for x, z, w, h, d in ((-.33, -.10, .27, .30, .22), (-.30, .14, .20, .24, .21), (-.08, -.13, .18, .26, .23), (-.06, .12, .25, .28, .24), (.17, -.12, .27, .22, .20), (.22, .13, .17, .19, .22)):
            crag(b, (x, 0, z), (w, h, d), b.pick(DUSTY, .16), chips=3, worn=0, sink=0, square=.80, lichen=False, rot=(b.vary(11), b.vary(14), b.vary(11)), dirt=FRESH)     # still bedded as they were laid
    blocks(b, [(.34, .05, -.26, .18), (-.22, .03, .40, .16), (.06, .02, -.44, .14), (.46, .0, .04, .11)])
    b.lathe([(.10, 0), (.085, .16), (.115, .21), (.065, .20)], b.pick(CLAY), center=(.32, .10, .24), rot=(78, 40, 0), sides=7, cap=(False, True), cap_color=M.plain("#16120e"), dirt=FRESH)
    shingles(b, [(.08, .07, .48, 80)], CLAY, (.14, .02, .20))
    return b


@model("environment/rubble_4_hearthwood.glb", scale=SCALE)
def fallen_wall():
    """A panel of daub leaning on its broken post, laths poking out of it."""
    b = rubble(65, "#5f5548", .22)
    burnt(b, (-.36, -.05, -.14), (-.30, .58, -.20), .13, splinter=.14, from_=.35)
    with b.at((.0, .16, .0), (30, 12, -8)):
        crag(b, (0, 0, .02), (.66, .075, .50), M.plaster("#8a7d66"), chips=7, worn=0, sink=0, square=.78, lichen=False, rot=(0, 0, 0), dirt=.6)
        for i in range(4):
            b.box((-.26 + i * .15 + b.vary(.03), .02, -.16), (.032, .018, .60 + b.vary(.12)), b.pick(OLD_TIMBER), rot=(0, b.vary(6), 0), bevel=0, dirt=FRESH)
    crag(b, (.34, .04, .36), (.30, .07, .24), M.plaster("#84775f"), chips=4, worn=0, sink=0, square=.8, lichen=False, rot=(8, 50, 14), dirt=.6)
    blocks(b, [(-.34, .04, .28, .22), (-.06, .04, .42, .16), (.42, .02, -.20, .20), (.04, .06, -.42, .18), (.48, .0, .10, .12)])
    burnt(b, (-.48, .08, .08), (.12, .12, .34), .08, sides=4)
    return b


@model("environment/rubble_5_hearthwood.glb", scale=SCALE)
def fallen_doorway():
    """The lintel stone lying across the heap, what is left of the door under it."""
    b = rubble(66, "#625a4e", .22)
    crag(b, (-.06, .17, -.10), (.86, .20, .24), DUSTY[4], chips=3, worn=.018, sink=0, square=.88, lichen=False, rot=(8, -24, 14), dirt=FRESH)
    with b.at((.10, .14, .20), (-52, 24, 6)):
        for i, (x, ln) in enumerate(((-.17, .50), (-.055, .62), (.06, .44), (.17, .54))):
            b.box((x, ln / 2 - .14, 0), (.105, ln, .035), mix(b.pick(TIMBER, .14), CHAR, .15 + .18 * i), rot=(0, 0, b.vary(3)), bevel=0, taper=(.7, 1), dirt=FRESH, edge=.3)
        b.box((0, .10, .028), (.44, .045, .014), IRON, bevel=0)
    burnt(b, (.44, .0, -.08), (-.16, .46, -.38), .11)
    blocks(b, [(-.36, .06, .22, .22), (.38, .04, -.34, .18), (-.42, .04, -.28, .17), (-.14, .03, .44, .15), (.46, .0, .20, .12)])
    return b


# ---- dead wood -----------------------------------------------------------------------------------
@model("environment/log_moss_hearthwood.glb", scale=SCALE)
def rotten_trunk():
    """A trunk that came down years ago: torn end, hollow heart, one snapped limb, shelves of fungus."""
    b = Build(71)
    bark, sides = M.bark("#5f5243"), 10
    rows = [(-1.03, .24, .02), (-.99, .30, .02), (-.66, .29, .0), (-.30, .33, -.03), (.05, .28, -.02), (.40, .30, .03), (.66, .29, .08), (.80, .27, .10)]
    n, verts = len(rows), []
    for i, (x, r, z) in enumerate(rows):
        for k in range(sides):
            a = 2 * pi * k / sides
            q = r * (1 + .10 * sin(2 * a + 1) + .09 * sin(3 * a + i * 1.7) + b.vary(.05))
            far = (-.16, .10, -.04, .30, .02)[k % 5] + b.vary(.05) if i == n - 1 else 0        # the torn end
            verts.append((x + far, .24 + q * cos(a) * (.90 if cos(a) < 0 else 1), z + q * sin(a) * 1.08))
    verts += [(.50, .25 + .18 * cos(a), .06 + .19 * sin(a)) for a in (2 * pi * k / sides for k in range(sides))]        # and the hollow inside it
    faces = [(sides * i + k, sides * i + (k + 1) % sides, sides * (i + 1) + (k + 1) % sides, sides * (i + 1) + k) for i in range(n) for k in range(sides)]
    faces += [tuple(range(sides)), tuple(range(sides * n, sides * n + sides))]
    tones = [0] * sides * (n - 1) + [1] * sides + [2, 3]
    b.solid(verts, faces, [bark, M.wood("#6d5438"), M.wood("#66543f"), M.wood("#1d1611")], face_colors=tones, crease=44, grain="x", dirt=1.3)
    b.limb([((-.36, .40, .0), .13), ((-.40, .66, .10), .10), ((-.50, .95, .16), .055)], bark, sides=6, cap_color=M.wood("#66543f"), crease=60, dirt=1.3)
    b.tube([(.12, .36, .16), (.24, .44, .46), (.18, .26, .62)], [.055, .04, .012], M.bark("#6d6152"), sides=4, per=1)
    for x, y, z, r in ((.30, .36, .24, .15), (.44, .26, .28, .12), (.16, .24, .24, .10), (-.62, .36, .22, .14), (-.76, .26, .26, .10)):       # shelves, one above another
        m = 5
        rim = [(x + r * sin(q), y + b.vary(.012), z + r * .85 * cos(q)) for q in (-pi / 2 + pi * i / m for i in range(m + 1))]
        b.solid([*rim, (x, y + .05, z - .03), (x, y - .05, z - .03)], [(i, i + 1, m + 1) for i in range(m)] + [(i + 1, i, m + 2) for i in range(m)] + [(0, m + 1, m, m + 2)],
                [M.plain("#6f5638"), M.plain("#9a8a6c")], face_colors=[0] * m + [1] * m + [0], crease=50, dirt=.5,
                paint=lambda p, c, z=z, r=r: mix(c, "#a89a7c", max(0, min(.8, (p[2] - z) / r * 1.1))))       # pale growing edge
    sprigs(b, [(-1.0, .26), (-.60, .38), (-.10, .42), (.52, .42), (.92, .24), (-.80, -.34), (-.20, -.38), (.40, -.38)], .34)
    sprigs(b, [(-.84, .34), (.74, -.30), (.30, .46)], .46, "fern")
    return b


def billet(b, a, z, r, *, cut=1, yaw=0.0, bark="#5b4b3b"):
    """Firewood from ``a`` to ``z``. cut: 1 a round, 2 a half, 4 a quarter: bark outside, pale wood where the axe went."""
    a, z = Vector(a), Vector(z)
    way = (z - a).normalized()
    side = way.cross(Vector((0, 1, .01))).normalized()
    up = side.cross(way)
    n = {1: 6, 2: 4, 4: 2}[cut]
    arc = [yaw + 2 * pi / cut * i / n for i in range(n + (cut > 1))]
    ring = [(cos(q) * r * (1 + b.vary(.08)), sin(q) * r * (1 + b.vary(.08))) for q in arc] + ([(0, 0)] if cut == 4 else [])
    m, shrink = len(ring), b.rng.uniform(.88, 1.0)
    middle = Vector((sum(p[0] for p in ring), sum(p[1] for p in ring))) / m      # lies on its own middle, not on the tree's
    verts = [end + side * (x - middle.x) * k + up * (y - middle.y) * k for end, k in ((a, 1), (z, shrink)) for x, y in ring]
    faces = [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)] + [tuple(range(m)), tuple(range(m, 2 * m))]
    wood = b.pick([M.wood(c) for c in ("#8c7250", "#7f6647", "#776249", "#957a57")], .10)
    b.solid(verts, faces, [M.bark(tint(rgb(bark), 1 + b.vary(.18))), wood, tint(wood, 1.12)], face_colors=[0 if i < n else 1 for i in range(m)] + [2, 2], crease=36,
            grain="z" if abs(way.z) > .7 else None, ao=.6, dirt=.5, edge=.3)


@model("environment/log_stack_hearthwood.glb", scale=SCALE)
def woodpile():
    """A winter's firewood between stakes, ends to the front, and the block it was split on with the axe left in it."""
    b = Build(73)
    y, row = .11, 0
    while row < 4:
        n = 7 - row % 2 - 2 * (row == 3)
        for i in range(n):
            x = (i - (n - 1) / 2) * .245 + b.vary(.02) - (row == 3) * .12
            r = .134 * b.rng.uniform(.80, 1.06)
            cut = b.rng.choice((1, 1, 2, 4))
            billet(b, (x, y + b.vary(.012), -.98 + b.vary(.05)), (x + b.vary(.02), y + b.vary(.012), -.10 + b.vary(.07)), r * (1, 1.24, 0, 1.62)[cut - 1], cut=cut, yaw=b.rng.random() * 6 if row < 3 else -.6,
                   bark=b.rng.choice(("#5b4b3b", "#6a5a48", "#4d4034")))
        y += .222
        row += 1
    for x, z, h in ((-.90, -.22, 1.02), (-.89, -.84, .92), (.90, -.24, .90), (.91, -.82, 1.04)):
        b.beam((x * .99, -.25, z), (x * 1.03, h, z + b.vary(.04)), OLD_TIMBER, size=(.075, .075), wear=0, bow=0)
    # The block, hacked about, and the axe.
    b.limb([((.40, -.15, .56), .25), ((.40, .10, .56), .225), ((.41, .36, .56), .23)], M.bark("#5f4f3f"), sides=10, cap_color=M.wood("#6f5a40"), shape=lambda a, t: 1 + .06 * sin(3 * a) + .04 * sin(5 * a), crease=50, dirt=.35, edge=.2)
    with b.at((.38, .36, .54), (0, 62, 0)):
        b.beam((-.03, .06, 0), (-.62, .30, 0), "#8b7150", size=(.035, .05), wear=0, bow=.02)
        b.plate([(-.09, .12), (-.02, .13), (.06, -.03), (-.06, -.05), (-.10, .05)], .035, IRON, bevel=0)
    for (x0, z0), (x1, z1), cut, yaw in (((-.10, .40), (-.62, .58), 4, 2.4), ((-.34, .74), (.04, .96), 2, .2), ((-.72, .20), (-.80, .66), 4, 1.8), ((.78, .30), (.86, .74), 4, 2.0), ((-.52, .92), (-.12, .72), 4, 2.6)):
        billet(b, (x0, .06, z0), (x1, .06, z1), .16, cut=cut, yaw=yaw)
    for i in range(6):         # chips
        a, d = b.rng.random() * 2 * pi, b.rng.uniform(.28, .58)
        b.box((.40 + d * sin(a) * .8, .012, .56 + d * cos(a) * .8), (.09, .016, .045), b.pick(M.wood("#94795a"), .15), rot=(b.vary(14), b.vary(90), b.vary(14)), bevel=0)
    return b


# ---- fires --------------------------------------------------------------------------------------------
def embers(b, places, size):
    """Coals with the glow still in them: [(x, y, z)]."""
    for i, (x, y, z) in enumerate(places):
        s = size * b.rng.uniform(.75, 1.25)
        crag(b, (x, y, z), (s * 1.2, s * .8, s), M.glass("#8a2608") if i % 2 else M.rock("#2b2724"), chips=3, worn=0, sink=0, lichen=False, rot=(b.vary(30), b.vary(180), b.vary(30)), ao=.3, dirt=.2)


@model("environment/campfire_hearthwood.glb", scale=SCALE)
def campfire():
    """A ring of blackened stones, burnt-down branches fallen together over the coals."""
    b = Build(79)
    heap(b, (.50, .48), .09, "#4b4641", sides=10, foot=-.10)
    n = 10
    for i in range(n):
        if i == 3:              # one was kicked out of the ring
            crag(b, (.70, 0, .14), (.22, .13, .18), mix(STONE[1], "#4b4034", .30), chips=3, worn=0, lichen=False, dirt=.25)
            continue
        a = 2 * pi * i / n + b.vary(.09)
        s = b.rng.uniform(.24, .33)
        crag(b, (.56 * sin(a), 0, .54 * cos(a)), (s * 1.15, s * .74, s * .85), mix(b.pick(STONE, .10), "#4b4034", .30), chips=3, worn=0, sink=.3, square=.72, lichen=False, rot=(b.vary(10), a * 180 / pi, b.vary(10)), dirt=.25,
             paint=lambda p, c: mix(c, CHAR, max(0, min(.8, (.60 - (p[0] ** 2 + p[2] ** 2) ** .5) * 4))))
    for a, reach, tip, size in ((20, .60, .34, .095), (105, .44, .40, .085), (165, .56, .30, .10), (238, .46, .42, .08), (300, .64, .36, .09)):
        q = radians(a)
        burnt(b, (reach * sin(q), .10, reach * cos(q)), (-.05 * sin(q), tip, -.05 * cos(q)), size, splinter=.05, sides=5, from_=.05)
    embers(b, [(.16, .07, .18), (-.14, .07, .20), (.02, .08, .30), (-.22, .07, -.04), (.0, .10, .04), (.10, .08, .32), (-.06, .08, .10), (-.10, .07, .30)], .062)
    b.fire((0, .16, 0), "campfire")
    return b


@model("environment/fire_basket_hearthwood.glb", scale=SCALE)
def fire_basket():
    """A smith's rough iron cresset on one leg, heaped with coals."""
    b = Build(83)
    foot, top = 1.12, 1.66
    b.limb([((.03, .10, 0), .032), ((-.01, .62, .01), .028), ((0, foot, 0), .045)], IRON, sides=4, dirt=1.4)
    for k in range(3):
        a = 2 * pi * k / 3 + .5
        b.tube([(0, .34, 0), (.20 * sin(a), .20, .20 * cos(a)), (.38 * sin(a), -.06, .38 * cos(a))], .026, IRON, sides=4, per=1, dirt=1.6)

    def radius(y):
        return .13 + .19 * ((y - foot) / (top - foot)) ** .7
    for k in range(7):
        a = 2 * pi * k / 7 + b.vary(.05)
        tip = b.vary(.03)
        pts = [(r * sin(a), y, r * cos(a)) for y, r in ((foot, .03), (foot + .03, .13), (foot + .26, radius(foot + .26) + .01), (top + .02, .325), (top + .11 + tip, .39))]
        b.tube(pts, .016, IRON, sides=3, per=1, dirt=1.4)
    for y in (foot + .06, foot + .28, top - .02):
        b.ring((0, y, 0), radius(y) + .012, .010, IRON, height=.045, sides=7, tube=3, rot=(b.vary(3), 0, b.vary(3)), dirt=1.4)
    b.lathe([(.10, foot + .02), (.24, foot + .26), (.27, top - .12), (.10, top - .03)], M.rock("#262220"), sides=7, dirt=.2)
    embers(b, [(.15, top - .15, .10), (-.13, top - .15, .13), (.02, top - .14, .21), (-.17, top - .15, -.08), (.12, top - .15, -.14), (.20, top - .15, -.03), (-.05, top - .11, .12)], .080)
    for a, up in ((40, .30), (170, .24), (280, .32)):
        q = radians(a)
        burnt(b, (.30 * sin(q), top + up * .6, .30 * cos(q)), (-.08 * sin(q), top - .08, -.08 * cos(q)), .075, splinter=.02, sides=4, from_=.0)
    b.fire((0, top - .06, 0), "basket")
    return b
