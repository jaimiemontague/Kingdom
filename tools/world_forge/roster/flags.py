"""The flags a ruler plants: a bounty (ochre, a coin sewn on) and a plain "go there" (sea green, deeply split)."""
from math import cos, pi, sin

from kit import DARK_STONE, IRON, M, OLD_TIMBER, ROPE, STONE, Build, ragged, smoothstep
from roster import model
from roster.stones import crag

SCALE = .333
POLE = 4.5              # metres; the reward is written above 1.5 tiles


def planted(seed, dye, trim, *, wide, tall, notch, badge):
    b = Build(seed)
    b.beam((0, -.3, 0), (.03, POLE, 0), OLD_TIMBER, size=(.15, .15), bow=.012, wear=.02, taper=.72)
    b.lathe([(.075, POLE - .10), (.085, POLE - .02), (.045, POLE + .06), (.062, POLE + .14), (.012, POLE + .46)], IRON, sides=8)
    for i in range(5):          # stones heaped round its foot
        a = 2 * pi * i / 5 + b.vary(.3)
        crag(b, (.27 * sin(a), 0, .25 * cos(a)), (b.rng.uniform(.26, .42), b.rng.uniform(.18, .32), b.rng.uniform(.26, .38)), b.pick(STONE + DARK_STONE[:2]), chips=6)
    top = POLE - .16

    def cloth(u, v, lift=0.0):
        """u along the flag from the pole, v down it."""
        wear = notch * (1 - abs(2 * v - 1)) + .10 * ragged(v, 9, seed)
        x = .07 + u * wide * (1 - wear * smoothstep(.45, 1, u))
        y = top - v * tall * (1 - .10 * u) - .16 * u * u - .05 * sin(5 * u + seed)
        return x, y, .17 * u ** .7 * sin(5.6 * u + 1.3 * v + seed) + lift

    def sewn(r0, r1, side):
        def at(u, v):
            r, a = r0 + (r1 - r0) * v, 2 * pi * u
            return cloth(.36 + r * sin(a) / wide, .5 + r * cos(a) / tall, side * .024)
        return at

    dyed, hem = M.cloth(dye), M.cloth(trim)
    b.sheet(cloth, 14, 10, .014, [dyed, hem], colors=lambda u, v: int(v < .10 or v > .90), dirt=1.25)
    for side in (-1, 1):
        for r0, r1 in badge:
            b.sheet(sewn(r0, r1, side), 14, 1, .008, hem, dirt=1.1)
    for y in (top - .06, top - tall / 2, top - tall + .10):
        b.ring((.015, y, 0), .10, .020, ROPE, sides=9, tube=4, height=.05)
    return b


@model("environment/bounty_flag_hearthwood.glb", scale=SCALE)
def bounty():
    return planted(5, "#bd8a22", "#5c2a1a", wide=2.35, tall=1.50, notch=.34, badge=((.30, .42), (.02, .19)))


@model("environment/goto_flag_hearthwood.glb", scale=SCALE)
def go_there():
    return planted(8, "#2c8f80", "#d2c9a8", wide=2.0, tall=1.95, notch=.52, badge=((.22, .40),))
