"""Grass, flowers, bushes and mushrooms: the small growth that covers the whole map.

Tens of thousands of these are drawn, so nearly everything is a few painted cards. They are seen from
above, so cards lean outward and show their flat side to the sky, like growth that has been rained on.
Sculpted in metres, exported at a third of that. Triangles are counted: a card is 2, a curled one 4.
"""
from math import cos, pi, radians, sin

from kit import M, Build, mix, tint
from roster import model
from roster.stones import ROCK, crag

SCALE = .333
TURF = ["#4f6033", "#485a2f", "#576839", "#41532b"]      # measured against the painted turf: a shade lighter than what they stand on
DRY = ["#5c6340", "#555d3b", "#636843"]
EARS = ["#5e6242", "#565b3d"]


def lean(b, spray, at, yaw, tilt, size, color, *, curl=0.0, sway=.6, shelter=0.0, low=-.03):
    """One spray growing out of ``at`` (x, z) towards ``yaw``, its tip ``tilt`` degrees above the ground, flat side up."""
    a, t = radians(yaw), radians(tilt)
    out = (sin(a), 0, cos(a))
    w, h = size if isinstance(size, tuple) else (size * 1.1, size)
    b.card(spray, (at[0], low, at[1]), (out[0] * cos(t), sin(t), out[2] * cos(t)), w, h, tint(M.plain(color), 1 + b.vary(.10)),
           face=(-out[0] * sin(t), cos(t) + .02, -out[2] * sin(t)), normal=(out[0] * .25, 1, out[2] * .25), sway=sway, shelter=shelter, curl=curl, reach=0)


# ---- grass: at most 14 triangles ---------------------------------------------------------
# Low cards lean out and cover the ground; two or three stand up in the middle and give the clump its height.
@model("environment/grass_tuft_0_hearthwood.glb", scale=SCALE)
def thick():
    """Rank grass nobody has grazed."""
    b = Build(3)
    for x, z, yaw, tilt, size, c in ((-.16, .02, 290, 24, .56, 3), (.16, .04, 65, 26, .56, 1), (.05, -.05, 160, 24, .50, 3), (-.10, -.05, 215, 28, .50, 1),
                                     (-.16, .0, 330, 62, .46, 0), (.17, .0, 110, 66, .46, 2), (.0, .03, 25, 72, .48, 0)):
        lean(b, "grass", (x, z), yaw, tilt, size, TURF[c])
    return b


@model("environment/grass_tuft_1_hearthwood.glb", scale=SCALE)
def dry():
    """Thin and bleached, on poor soil."""
    b = Build(5)
    for x, z, yaw, tilt, size, c in ((-.12, .0, 275, 26, .50, DRY[1]), (.10, .03, 80, 30, .50, TURF[1]), (.0, -.03, 170, 34, .42, DRY[0]),
                                     (-.08, .02, 350, 58, .42, DRY[2]), (.12, .0, 60, 68, .44, DRY[0])):
        lean(b, "grass", (x, z), yaw, tilt, (size * .86, size), c)
    return b


@model("environment/grass_tuft_2_hearthwood.glb", scale=SCALE)
def seeding():
    """Going to seed: stalks of ears standing over green growth."""
    b = Build(7)
    for x, z, yaw, tilt, size, spray, c in ((-.18, .02, 285, 25, .58, "grass", TURF[1]), (.18, -.02, 80, 25, .58, "grass", TURF[3]), (.02, .06, 5, 28, .46, "grass", TURF[1]),
                                            (.0, -.06, 185, 28, .46, "grass", TURF[3]), (-.12, .0, 320, 60, .50, "hay", EARS[1]), (.14, .02, 75, 66, .52, "hay", EARS[0]),
                                            (.02, .0, 200, 70, .44, "grass", TURF[0])):
        lean(b, spray, (x, z), yaw, tilt, size, c)
    return b


@model("environment/grass_tuft_3_hearthwood.glb", scale=SCALE)
def trodden():
    """Walked flat one way, with a few blades getting up again."""
    b = Build(9)
    for x, z, yaw, tilt, size, c in ((-.30, .06, 78, 10, .60, 3), (-.08, -.08, 102, 13, .60, 1), (.04, .08, 62, 14, .52, 0), (-.20, -.02, 255, 18, .46, 1),
                                     (.10, .0, 95, 22, .50, 0), (-.08, .03, 350, 50, .38, 2), (.12, -.04, 170, 56, .36, 0)):
        lean(b, "grass", (x, z), yaw, tilt, size, TURF[c])
    return b


# ---- flowers: at most 40 -------------------------------------------------------------------
# Seen from above and from far away, so the blossoms are open, face the sky and are larger than life.
def blossom(b, at, size, colors, heart, petals=5):
    """One open flower, tipped any way. One triangle a petal, with a gap between them."""
    x, y, z = at
    turn, tip, color = b.rng.random() * 6, (b.vary(.35), b.vary(.35)), b.rng.choice(colors)
    rim = []
    for k in range(petals * 2):
        a, r = turn + (k // 2 + (.12, .88)[k % 2]) * 2 * pi / petals, size * (1 + b.vary(.12))
        rim.append((x + r * sin(a), y + r * (.22 + tip[0] * sin(a) + tip[1] * cos(a)), z + r * cos(a)))
    b.solid([at, *rim], [(0, 1 + 2 * k, 2 + 2 * k) for k in range(petals)], M.plain(color),
            paint=lambda p, c: mix(c, heart, 1.0) if abs(p[0] - x) + abs(p[2] - z) < .01 else c, ao=0, dirt=0)
    normals = b.parts[-1]["normals"]
    normals[normals[:, 1] < 0] *= -1        # Blender cannot tell the face of a petal from its back: up is the face


def patch(b, kinds, count, rx, rz):
    """Blossoms over a low bed of leaves. kinds = [(size, petals, colours, heart)], taken in turn."""
    for i in range(6):
        a = i * 2.4
        k, tilt = ((.35, 60), (.8, 34), (1.0, 26))[i % 3]
        lean(b, "grass", (rx * sin(a) * k, rz * cos(a) * k), a * 180 / pi, tilt, .74 * b.rng.uniform(.62, .84), b.rng.choice(TURF))
    for i in range(count):
        a, k = i * 2.4 + b.vary(.35), ((i + .6) / count) ** .5 * 1.25
        size, petals, colors, heart = kinds[i % len(kinds)]
        blossom(b, (rx * sin(a) * k, .40 - .17 * k + b.vary(.05), rz * cos(a) * k), size * b.rng.uniform(.82, 1.15), colors, heart, petals)
    return b


DAISY = (.100, 5, ("#ece6d8", "#e4ddcc", "#f0ebe0"), "#c9971f")
BUTTERCUP = (.076, 4, ("#d9b030", "#e0bb3c"), "#b98a1c")
POPPY = (.108, 4, ("#c8513a", "#d15f42"), "#4a2a22")
CORNFLOWER = (.090, 5, ("#5f74bd", "#6c80c8", "#7a78c2"), "#3f4a8c")


@model("environment/flower_patch_0_hearthwood.glb", scale=SCALE)
def daisies():
    return patch(Build(11), [DAISY, DAISY, BUTTERCUP], 6, .46, .28)


@model("environment/flower_patch_1_hearthwood.glb", scale=SCALE)
def poppies():
    return patch(Build(12), [POPPY, BUTTERCUP, DAISY], 6, .44, .30)


@model("environment/flower_wild_hearthwood.glb", scale=SCALE)
def cornflowers():
    return patch(Build(13), [CORNFLOWER, CORNFLOWER, DAISY], 5, .34, .26)


# ---- bushes: 150, the rock 300 ----------------------------------------------------------------
def cane(b, start, end, height, r=.015, color="#54432f"):
    """A bramble cane: up, over, and rooting again at the far end."""
    (x0, z0), (x1, z1) = start, end
    b.tube([(x0, -.05, z0), ((x0 * .6 + x1 * .4), height, (z0 * .6 + z1 * .4)), (x1, height * .25, z1)], [r, r * .8, r * .4], M.bark(color), sides=3, per=1, cap=(False, False))


def thicket(b, spray, count, radii, size, colors, *, low=.0):
    """Sprays over a low dome, flat side to the sky, dark inside: a bush seen from above."""
    rx, ry, rz = radii
    for i in range(count):
        a, up = 2 * pi * (i * .618 % 1), (1 - (i + .5) / count) ** .8         # evenly over the dome, without rows
        k = (1 - up * up) ** .5
        d = (sin(a) * k, up, cos(a) * k)
        s = size * b.rng.uniform(.80, 1.2)
        way = (d[0] + b.vary(.5), .30 + up * .4 + b.vary(.25), d[2] + b.vary(.5))
        at = (d[0] * rx - way[0] * s * .45, low + d[1] * ry - way[1] * s * .40, d[2] * rz - way[2] * s * .45)
        b.card(spray, at, way, s, s, tint(M.plain(b.rng.choice(colors)), b.rng.uniform(.82, 1.18)), face=(d[0] * .8, 1, d[2] * .8), normal=(d[0], d[1] + .5, d[2]),
               shelter=.42 * (1 - up), sway=.35, reach=0)


def bloom(b, at, size, color, heart="#8f8a4e"):
    """One open flower: five petals round a hollow, tipped any way. 10 triangles."""
    x, y, z = at
    turn, tip = b.rng.random() * 6, (b.vary(.5), b.vary(.5))
    rim = []
    for k in range(10):
        a, r = turn + pi * k / 5, size * ((.80, 1.0)[k % 2] + b.vary(.14))
        rim.append((x + r * sin(a), y + .012 + r * (.25 + tip[0] * sin(a) + tip[1] * cos(a)), z + r * cos(a)))
    b.solid([at, *rim], [(0, 1 + k, 1 + (k + 1) % 10) for k in range(10)], M.plain(color), paint=lambda p, c: mix(c, heart, .7) if abs(p[0] - x) + abs(p[2] - z) < .01 else c, ao=.2, dirt=.4)


@model("environment/bush_bloom_hearthwood.glb", scale=SCALE)
def bramble():
    """A bramble patch: arching canes, dull leaves, the last few blooms."""
    b = Build(17)
    for s, e, h in (((-.05, .0), (-.62, .22), .58), ((.05, -.05), (.62, -.16), .62), ((.0, .05), (.26, .46), .56)):
        cane(b, s, e, h)
    thicket(b, "ivy", 26, (.44, .46, .30), .40, ["#434f2b", "#4c5831", "#3b4727", "#525a34"])
    thicket(b, "birch", 8, (.50, .50, .36), .34, ["#59643a", "#505b33"])
    for x, y, z in ((-.28, .52, .12), (.12, .58, .12), (.36, .46, .16), (-.05, .50, .28)):
        bloom(b, (x, y, z), .036, b.rng.choice(("#c4bbae", "#bda9a4", "#b8b2a0")))
    return b


@model("environment/bush_fern_hearthwood.glb", scale=SCALE)
def bracken():
    """Bracken: fronds arching out of one crown, new ones upright, last year's lying rusty round the foot."""
    b = Build(19)
    for i in range(7):
        a = i * 360 / 7 + b.vary(14)
        lean(b, "fern", (0, 0), a, 9 + b.vary(4), (.40, .56), b.rng.choice(("#6a5036", "#5d4731", "#73593a")), sway=.15)
    for i in range(11):
        a = i * 360 / 11 + b.vary(20)
        lean(b, "fern", (.03 * sin(radians(a)), .03 * cos(radians(a))), a, 55 + b.vary(14), (.44, .88 * b.rng.uniform(.72, 1.12)), b.rng.choice(("#4c5832", "#444f2d", "#545f38")), curl=.26, sway=.5)
    for i in range(6):
        a = i * 60 + 20 + b.vary(24)
        lean(b, "fern", (0, 0), a, 78 + b.vary(8), (.44, 1.16 * b.rng.uniform(.78, 1.08)), b.rng.choice(("#56623a", "#4d5834", "#5c653e")), curl=.24, sway=.7)
    return b


@model("environment/bush_rock_hearthwood.glb", scale=SCALE)
def scrub_rock():
    """Low scrub growing over a stone that breaks through it."""
    b = Build(23)
    crag(b, (.06, 0, .0), (.80, .40, .64), ROCK[1], chips=9, square=.70, rot=(4, 200, -6))
    crag(b, (-.44, 0, .26), (.32, .20, .28), ROCK[0], chips=5, worn=0, square=.72)
    green = ["#48532e", "#505b33", "#414c29", "#565f38"]
    for x, y, z, yaw, tilt in ((-.40, .02, -.10, 250, 44), (-.36, .02, .12, 290, 30), (-.20, .24, -.12, 80, 22), (.10, .36, -.20, 330, 12), (.40, .02, .20, 60, 40), (.46, .02, -.10, 100, 42),
                              (.26, .30, -.22, 250, 14), (-.02, .02, .34, 0, 30), (.24, .02, .34, 20, 34), (-.14, .34, -.04, 40, 8), (.06, .02, -.40, 180, 46), (-.30, .02, -.30, 215, 44),
                              (.34, .28, .0, 300, 14), (-.14, .02, .34, 330, 40)):
        for spray, s in (("ivy", .34), ("birch", .40)):
            lean(b, spray, (x + b.vary(.06), z + b.vary(.05)), yaw + b.vary(40), tilt + b.vary(12), s * b.rng.uniform(.8, 1.15), b.rng.choice(green), sway=.3, shelter=.10, low=y)
    for x, z, yaw in ((-.44, .34, 320), (.34, .38, 30), (.52, -.04, 95), (-.30, -.38, 210)):
        lean(b, "grass", (x, z), yaw, 28, .38, b.rng.choice(TURF))
    return b


# ---- mushrooms: 300 -------------------------------------------------------------------------------
def mushroom(b, at, tall, wide, *, lean_=(0, 0), open_=1.0):
    """A brown cap over a pale stalk. open_: 1 spread wide, 0 still a button. 41 triangles."""
    x, y, z = at
    cap = b.pick([M.leather(c) for c in ("#6a4d31", "#725537", "#5b412a", "#785c3c")], .10)
    lump, dome, n = b.rng.random() * 6, wide * (1.05 - .25 * open_), 7
    tip = (x + lean_[0], y + tall, z + lean_[1])
    b.limb([((x, y - .04, z), wide * .22), (tip, wide * .16)], M.plain("#94866c"), sides=3, cap=(False, False), fade=(.60, 1.0), dirt=.5)
    with b.at(tip, rot=(lean_[1] * 110 + b.vary(8), b.rng.uniform(0, 360), -lean_[0] * 110 + b.vary(8))):
        verts = []
        for v, k in ((-dome * .34, .94), (0, 1.0), (dome * .48, .64)):
            for a in (2 * pi * i / n for i in range(n)):
                q = wide * k * (1 + .08 * sin(2 * a + lump) + .05 * sin(3 * a + lump))
                verts.append((q * sin(a), v, q * cos(a)))
        verts.append((0, dome * .66, 0))
        faces = [(n * j + i, n * j + (i + 1) % n, n * j + n + (i + 1) % n, n * j + n + i) for j in range(2) for i in range(n)] + [(2 * n + i, 2 * n + (i + 1) % n, 3 * n) for i in range(n)]
        b.solid(verts, faces, cap, crease=75, dirt=.6, edge=.3,
                paint=lambda p, c: tint(c, .55) if p[1] > dome * .6 else tint(c, .84) if p[1] > dome * .2 else c if p[1] > -dome * .1 else mix(c, "#9c8b69", .60))      # dark crown, pale rim


@model("environment/mushroom_hearthwood.glb", scale=SCALE)
def mushrooms():
    """Honey fungus: a crowd of brown caps on what is left of a stump."""
    b = Build(27)
    with b.at(scale=1.2):
        sides, rows = 7, [(-.10, .30), (.10, .20), (.36, .16)]
        verts = [(r * sin(a) * q - .04, y + (b.rng.uniform(-.14, .22) if y > .3 else 0), r * cos(a) * q - .10) for y, r in rows for a, q in ((2 * pi * k / sides, 1 + b.vary(.12)) for k in range(sides))]
        verts.append((-.04, .20, -.10))
        b.solid(verts, [(sides * j + k, sides * j + (k + 1) % sides, sides * j + sides + (k + 1) % sides, sides * j + sides + k) for j in range(2) for k in range(sides)]
                + [(2 * sides + k, 2 * sides + (k + 1) % sides, 3 * sides) for k in range(sides)], [M.bark("#574a3c"), M.wood("#54432f")], face_colors=[0] * 2 * sides + [1] * sides, crease=44, dirt=1.3)
        for at, tall, wide, tip, open_ in (((.02, .30, -.02), .30, .190, (.03, .08), 1), ((-.16, .20, .0), .24, .145, (-.09, .06), .8), ((.16, .16, .02), .22, .130, (.11, .05), .7),
                                           ((-.06, .06, .12), .20, .120, (-.03, .12), .9), ((.14, -.02, .24), .16, .105, (.03, .03), .5), ((-.30, -.02, .24), .11, .070, (-.02, .02), .1)):
            mushroom(b, at, tall, wide, lean_=tip, open_=open_)
    for x, z, yaw in ((-.34, -.10, 260), (.30, -.14, 110), (.0, .38, 20), (-.34, .20, 300), (.40, .14, 70)):
        lean(b, "grass", (x, z), yaw, 30, .34, b.rng.choice(TURF))
    return b
