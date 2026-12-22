"""The food stand: a sagging striped awning on crooked poles, a loaded counter, and stew on the coals beside it."""
from math import cos, pi, sin

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, TIMBER, Build, mix, ragged, rough
from mathutils import Vector
from roster import model

LEFT, RIGHT, FRONT, RIDGE_Z, BACK = -1.40, .78, .66, -.34, -.98      # the awning; the pot stands in the open to its right
COUNTER = 1.06
RED, CREAM = M.cloth("#6f3b30"), M.cloth("#8f8366")
CRUST = [M.leather(c) for c in ("#8f6238", "#7c5230", "#9c7044", "#855832")]
SAUSAGE = [M.plain(c) for c in ("#6e3a2b", "#7a4433", "#5f3026")]
WICKER = [M.straw(c) for c in ("#7d6846", "#6e5b3d", "#8b7550")]


def awning(u, v):
    """The cloth: a hem hanging in front, up over the ridge pole, down again behind. u left to right, v front to back."""
    droop = sin(pi * u)
    front = Vector((0, 2.02 - .20 * u - .11 * droop, FRONT))
    top = Vector((0, 2.38 + .14 * u - .08 * droop, RIDGE_Z))
    back = Vector((0, 1.86 + .05 * u - .08 * droop, BACK))
    if v < .10:
        t = 1 - v / .10
        p = front + Vector((0, -t * (.13 + .06 * abs(sin(6 * pi * u)) - .17 * ragged(u, 11, 2.2)), .03 * t + .02 * t * sin(19 * u)))
    else:
        a, b, t = (front, top, (v - .10) / .50) if v < .60 else (top, back, (v - .60) / .40)
        p = a.lerp(b, t) - Vector((0, (.09 + .05 * droop) * sin(pi * t), 0))
    p.y += .022 * rough((u * 2.2, v * 2, 4), .30)
    p.x = LEFT + (RIGHT - LEFT) * u + .015 * sin(9 * v)
    return p


def stained(p, color):
    """Rain has carried the soot and the dye downhill; the ridge and the hem are the dirtiest."""
    low = min(1.0, max(0.0, (2.12 - p[1]) / .35))
    return mix(color, "#443a2a", min(.72, max(0.0, .30 * low + .34 * rough((p[0] * 1.6, p[1], p[2] * .7), .45, 2) + .12)))


def patch(b, u0, v0, du, dv, color, skew=.03):
    """A piece sewn over a hole: follows the cloth a finger's breadth above it."""
    def on(u, v):
        p, q = u0 + du * u + skew * v, v0 + dv * v + .4 * skew * u
        out = (awning(p + .02, q) - awning(p, q)).cross(awning(p, q + .02) - awning(p, q)).normalized()
        jag = Vector((rough((u, v, u0 + 3), .3), rough((u, v, v0 + 9), .3), 0)) * .012
        return awning(p + jag.x, q + jag.y) + out * (.013 if out.y > 0 else -.013)
    b.sheet(on, 4, 4, .010, color, dirt=1.4, paint=stained)


def shelter(b):
    b.sheet(awning, 24, 14, .014, [CREAM, RED], colors=lambda u, v: int(u * 8) % 2, dirt=1.6, paint=stained)
    patch(b, .16, .20, .15, .20, M.cloth("#6f5b41"))
    patch(b, .61, .34, .16, .13, M.cloth("#77684a"), -.03)
    patch(b, .43, .13, .12, .11, M.cloth("#5a4334"), .02)
    # Poles cut from the hedge: none straight, one spliced, the ridge pole sagging with the cloth.
    b.log((LEFT - .14, 2.35, RIDGE_Z), (RIGHT + .16, 2.50, RIDGE_Z + .02), .042, "#6b5945", sides=7, bow=.02)
    for x, z, h, lean in ((LEFT + .06, RIDGE_Z, 2.54, -.05), (RIGHT - .06, RIDGE_Z, 2.64, .06), (LEFT + .05, FRONT - .02, 2.08, .05), (RIGHT - .05, FRONT - .02, 1.88, -.04)):
        mid = (x + lean + b.vary(.03), h * .5, z + b.vary(.05))
        b.limb([((x + lean * .4, -.25, z), .052), (mid, .046), ((x, h, z), .036)], b.pick([M.bark("#6b5945"), M.bark("#5c4c3b"), M.bark("#766450")]), sides=7, crease=60, grain="y", dent=(.012, .2))
        b.ring((x, min(h - .09, 2.38 + .08 * (x > 0)), z), .052, .016, ROPE, height=.07, sides=8, tube=4)
    b.log((RIGHT - .11, .55, FRONT + .03), (RIGHT - .02, 1.45, FRONT + .03), .032, "#7c6a52", sides=6)      # a splint on the split pole
    for y in (.68, 1.32):
        b.ring((RIGHT - .07, y, FRONT + .01), .072, .014, ROPE, height=.05, sides=8, tube=4)
    for x, tie in ((LEFT + .05, -.12), (RIGHT - .05, .10)):
        b.tube([(x, 1.93, FRONT), (x + tie, .85, FRONT + .20), (x + tie * 1.3, -.02, FRONT + .30)], .011, ROPE, sides=4, per=1)
        b.beam((x + tie * 1.3, -.1, FRONT + .32), (x + tie * 1.3, .12, FRONT + .28), TIMBER, size=(.045, .045))
    b.log((LEFT, 1.82, FRONT - .08), (RIGHT, 1.70, FRONT - .08), .028, "#6b5945", sides=6)      # the rail the meat hangs from
    with b.at(((LEFT + RIGHT) / 2, -.05, BACK + .14), rot=(-3, 180, 0)):
        b.planks(RIGHT - LEFT - .12, 1.42, OLD_TIMBER, board=.22, missing=.06, uneven=.10, back=False)
        for y in (.35, 1.15):
            b.beam((-1.0, y, .06), (1.0, y + b.vary(.05), .06), TIMBER, size=(.09, .04))


def loaf(b, at, length, yaw=0, round_=False):
    x, y, z = at
    w = length * (.44 if round_ else .27)
    with b.at((x, y + w * .62, z), rot=(0, yaw, b.vary(3))):
        b.ball((0, 0, 0), (length / 2, w * .66, w), b.pick(CRUST), sides=10, rows=6, dent=(.014, .10), square=2.5,
               paint=lambda p, c: mix(c, "#b09a78", min(.55, max(0.0, p[1] / w * .5 + .4 * rough(p, .09, length)))))        # flour on top
        for k in range(3):          # slashed before baking, dark in the cut
            b.box(((k - 1) * length * .22, w * .62 - .022 * abs(k - 1), 0), (.024, .022, w * 1.15), M.leather("#553218"), rot=(0, 28, 0), bevel=.004)


def pie(b, at, r, cut=False):
    x, y, z = at
    b.lathe([(r * .80, 0), (r * .98, .06), (r * 1.06, .075), (r * .98, .095), (r * .80, .10), (r * .4, .125), (.01, .13)], b.pick(CRUST), center=at, sides=16, crease=50,
            shape=lambda a, t: 1 + (.04 * sin(8 * a) if .3 < t < .6 else 0))
    for a in (20, 110):
        b.box((x, y + .122, z), (r * .7, .012, .018), M.plain("#3b2016"), rot=(0, a, 0), bevel=0)


def cheese(b, at, r, h, gone=1.1, yaw=0):
    """A wheel with a wedge cut out of it."""
    outline = [(0, 0)] + [(r * cos(a), r * sin(a)) for a in (gone + (2 * pi - gone) * k / 12 for k in range(13))]
    with b.at((at[0], at[1] + h / 2, at[2]), rot=(-90, 0, 0)), b.at(rot=(0, 0, yaw)):
        b.plate(outline, h, M.plain("#9d8850"), bevel=.012)
    if gone < .2:       # a whole one still has its rind
        b.ring((at[0], at[1] + h / 2, at[2]), r, .010, M.leather("#7c5a34"), height=h * .8, sides=14, tube=4)


def links(b, a, c, n, drop, r=.036):
    """Sausages hung in a loop from ``a`` to ``c``."""
    A, C = Vector(a), Vector(c)
    pts, rad = [], []
    for i in range(n * 4 + 1):
        t = i / (n * 4)
        pts.append(A.lerp(C, t) - Vector((0, drop * (1 - (2 * t - 1) ** 2), 0)) + Vector((0, 0, b.vary(.012))))
        rad.append(.008 if i % 4 == 0 else r * b.rng.uniform(.92, 1.08))
    b.tube(pts, rad, b.pick(SAUSAGE), sides=6, per=1, crease=70)


def ham(b, at, size=.30):
    x, y, z = at
    b.tube([(x, y + size * .75, z), (x, y + size * .3, z)], .010, ROPE, sides=4, per=1)
    b.limb([((x, y + size * .45, z), size * .07), ((x, y + size * .2, z), size * .11), ((x + .01, y - size * .15, z), size * .28), ((x + .02, y - size * .45, z), size * .33), ((x + .01, y - size * .66, z), size * .16)],
           M.plain("#74392c"), sides=9, crease=75, dent=(.012, .12), cap_color=M.leather("#8d6a4e"))


def basket(b, at, r, h, *, fill=None, handle=False, tilt=0):
    """Coiled wicker with whatever is in it: fill = (colours, size of each, how many)."""
    with b.at(at, rot=(tilt, b.rng.random() * 90, 0)):
        rows = 6
        prof = [(r * (.72 + .28 * i / rows / 2) * (1.05 if i % 2 else .97), h * i / rows / 2) for i in range(rows * 2 + 1)]
        b.lathe(prof, b.pick(WICKER), sides=12, crease=70, cap_color=M.plain("#241c13"))
        b.ring((0, h, 0), r * 1.0, .020, b.pick(WICKER), sides=12, tube=5)
        if handle:
            b.tube([(-r, h, 0), (-r * .7, h + r * .8, 0), (0, h + r * 1.1, 0), (r * .7, h + r * .8, 0), (r, h, 0)], .016, b.pick(WICKER), sides=5, per=2)
        if fill:
            colors, size, n = fill
            for i in range(n):      # laid out in a spiral, heaped in the middle
                q = ((i + .5) / n) ** .5
                a = i * 2.4
                c = (sin(a) * r * .82 * q, h + size * .2 + (1 - q) * r * .45, cos(a) * r * .82 * q)
                b.ball(c, size * b.rng.uniform(.85, 1.1), b.pick(colors, .16), sides=7, rows=5, rot=(b.vary(40), 0, b.vary(40)), square=2.2)


def counter(b):
    x0, x1 = LEFT + .10, RIGHT - .16
    mid, z = (x0 + x1) / 2, .52
    for i, d in enumerate((-.19, 0, .19)):
        b.beam((x0 - .05 + b.vary(.05), COUNTER - .03, z + d), (x1 + .05 + b.vary(.06), COUNTER - .035 + b.vary(.02), z + d), OLD_TIMBER, size=(.185, .060), face=(0, 1, 0), bow=.006)
    for x in (x0 + .12, mid, x1 - .12):
        for s in (-1, 1):
            b.beam((x + b.vary(.02), -.15, z + s * .20), (x, COUNTER - .06, z + s * .12), TIMBER, size=(.075, .075))
    with b.at((mid, .10, z + .19)):
        b.planks(x1 - x0 - .08, COUNTER - .20, OLD_TIMBER, board=.21, across=True, uneven=.05, gap=.022, back=False)
    b.box((mid + .52, .55, z + .255), (.34, .30, .03), b.pick(TIMBER), rot=(0, 0, 7), bevel=.006)      # a mended board

    def runner(u, v):       # red cloth thrown over the counter, hem in rags
        x = mid - .42 + .62 * u + .02 * sin(6 * v)
        if v < .5:
            return x, COUNTER + .014, z - .24 + .56 * v / .5
        t = (v - .5) / .5
        return x, COUNTER + .010 - t * (.52 - .16 * ragged(u, 6, 1.4)), z + .32 + .02 * sin(8 * u) * t + .015 * t
    b.sheet(runner, 8, 8, .012, [RED, CREAM], colors=lambda u, v: int(u < .13 or u > .87), dirt=1.3)

    y = COUNTER + .005
    loaf(b, (x0 + .22, y, .60), .40, 12)
    loaf(b, (x0 + .24, y, .43), .36, -8)
    loaf(b, (x0 + .23, y + .13, .52), .36, 20)
    loaf(b, (x0 + .55, y, .42), .26, 30, True)
    pie(b, (mid - .22, y + .01, .63), .125)
    pie(b, (mid + .06, y + .01, .56), .135)
    pie(b, (mid - .12, y + .01, .39), .115)
    cheese(b, (mid + .44, y, .45), .165, .12, 1.1, 215)
    cheese(b, (mid + .40, y + .12, .43), .12, .09, .05)
    with b.at((mid + .50, y, .64), rot=(0, 25, 0)):        # the wedge, and the knife that cut it
        b.solid([(-.08, 0, 0), (.08, 0, -.05), (.08, 0, .05), (-.08, .10, 0), (.08, .10, -.05), (.08, .10, .05)], [(0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)], M.plain("#a58d50"))
        b.box((.02, .010, .11), (.17, .008, .032), M.metal("#7b7e80"), bevel=0)
        b.box((.15, .014, .11), (.09, .022, .026), TIMBER[1], bevel=.004)
    for i, (x, zz) in enumerate(((x1 - .20, .62), (x1 - .07, .52), (x1 - .13, .38))):      # bowls and an ale jug
        if i == 1:
            b.lathe([(.055, 0), (.085, .06), (.08, .13), (.045, .18), (.05, .22), (.04, .22)], M.clay("#6d4a38"), center=(x, y, zz), sides=10, crease=50)
        else:
            b.lathe([(.04, 0), (.085, .06), (.09, .075), (.075, .06), (.02, .02)], b.pick(OLD_TIMBER), center=(x, y, zz), sides=10, crease=40)


def kitchen(b, x=1.10, z=.34):
    """Stew over an iron fire basket, hung from three poles."""
    apex = Vector((x, 1.62, z - .04))
    for a in (.5, 2.5, 4.4):
        foot = Vector((x + sin(a) * .33, -.10, z + cos(a) * .36))
        b.log(foot, apex + (apex - foot) * .10, .028, b.rng.choice(("#6b5945", "#5c4c3b")), sides=6)
    b.ring(apex - Vector((0, .02, 0)), .055, .018, ROPE, height=.08, sides=8, tube=4)
    b.tube([apex - Vector((0, .04, 0)), (x, 1.02, z)], .012, IRON, sides=4, per=1)
    for k in range(8):          # the fire basket
        a = 2 * pi * k / 8
        b.tube([(x + sin(a) * .15, .06, z + cos(a) * .15), (x + sin(a) * .23, .32, z + cos(a) * .23)], .011, IRON, sides=4, per=1)
    for y, r in ((.08, .16), (.30, .225)):
        b.ring((x, y, z), r, .013, IRON, sides=12, tube=4)
    for a in (.4, 2.5, 4.6):
        b.tube([(x + sin(a) * .14, .10, z + cos(a) * .14), (x + sin(a) * .20, -.08, z + cos(a) * .20)], .015, IRON, sides=4, per=1)
    for k in range(10):
        a, r = k * 2.4, .17 * (k / 10) ** .5
        b.boulder((x + sin(a) * r, .17 + b.rng.random() * .05, z + cos(a) * r), .10, M.glass("#7d2c12") if k in (2, 5) else M.plain("#231d1a"), faces=5, detail=-1, sink=0)
    b.fire((x, .26, z - .04), "basket")
    black = M.metal("#3a3a3a")
    b.lathe([(.05, .48), (.17, .52), (.235, .64), (.23, .76), (.195, .83), (.225, .88), (.205, .885), (.175, .83)], black, center=(x, 0, z), sides=14, crease=45, dent=(.008, .12), cap=(True, False))
    b.lathe([(.165, .79), (.172, .815), (.10, .83), (.01, .832)], M.leather("#6b472b"), center=(x, 0, z), sides=12, dent=(.012, .06))
    for k, c in enumerate(("#a5673a", "#8a7b4c", "#7c4a34", "#a08c62")):
        b.ball((x + .10 * sin(k * 1.7), .83, z + .10 * cos(k * 1.7)), (.035, .022, .030), M.plain(c), sides=6, rows=4)
    b.tube([(x - .20, .85, z), (x - .15, 1.02, z), (x, 1.07, z), (x + .15, 1.02, z), (x + .20, .85, z)], .012, IRON, sides=4, per=2)
    b.tube([(x + .06, .82, z + .06), (x + .22, 1.08, z + .16)], .014, b.pick(OLD_TIMBER), sides=5, per=1)       # ladle


@model("buildings/food_stand.glb")
def food_stand():
    b = Build(6)
    shelter(b)
    counter(b)
    kitchen(b)
    rail = 1.74
    links(b, (-1.12, rail, .59), (-.82, rail, .59), 4, .30)
    links(b, (-.84, rail, .60), (-.60, rail, .60), 3, .24)
    ham(b, (-.36, 1.52, .59), .30)
    links(b, (-.14, rail, .59), (.10, rail, .59), 4, .32)
    for x in (.28, .40):          # onions, plaited
        for k in range(6):
            b.ball((x + b.vary(.02), 1.66 - k * .058, .59 + b.vary(.02)), .042 - .002 * k, b.pick([M.leather("#a07848"), M.leather("#8d6238")]), sides=6, rows=5)

    apples = [M.plain(c) for c in ("#6b2f25", "#75402b", "#80683a", "#5f2a22")]
    roots = [M.earth(c) for c in ("#86704f", "#75603f", "#93805f", "#7a5a44")]
    basket(b, (-1.10, 0, .96), .19, .24, fill=(apples, .055, 17), tilt=10)
    basket(b, (-.68, 0, .97), .17, .18, fill=(roots, .062, 13), tilt=12)
    for k in range(3):
        b.tuft((-.72 + .05 * k, .22, .92), .17, "#4d5a33", spray="fern", n=2, lean=.9, reach=0)
    b.sack((.60, 0, .92), .40, "#8b7b5e", rot=(0, 20, -6))
    b.sack((1.16, 0, -.42), .46, "#7d6e54", rot=(0, -30, 5))
    b.barrel((1.10, 0, -.80), .19, .52)
    b.crate((-1.02, 0, -.40), (.42, .34, .38), rot=(0, 8, 0))
    b.tufts([(LEFT, BACK), (RIGHT, BACK), (1.3, -.9)], 10, .30)
    b.tufts([(LEFT, -.6), (LEFT, .6)], 5, .26)
    b.slab((.02, -.10, .98), (.62, .13, .26), DARK_STONE[1])
    return b
