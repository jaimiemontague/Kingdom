"""Peasant houses: crooked box frames filled with daub on a field-stone footing, under shingle, thatch or clay."""
from kit import (CLAY, DARK_STONE, IRON, M, OLD_TIMBER, PLASTER, SHINGLE, STONE, THATCH, TIMBER, Build, mix, tint)
from roster import model

W, D = 2.30, 2.40           # outside of the walls
FOOT, EAVE, TOP = .46, 1.72, 3.10
FRONT = D / 2


def cottage(seed, *, roof, tiles, daub, frame, door_x=-.30, shutters, fallen=.10, stack=STONE, mirror=1):
    b = Build(seed)
    stone = STONE + DARK_STONE[:2]
    # Footing: big stones first, their gaps packed small.
    b.courses(b.rect(W + .10, D + .10), -.22, FOOT, stone, course=.21, length=.36, proud=.055)
    b.box((0, FOOT / 2, 0), (W - .25, FOOT, D - .25), M.earth("#5a5042"), bevel=0)

    # Four walls. The front has the door and one window, each side one window.
    dx = door_x * mirror
    wx = .58 * mirror
    hole_door = (dx - .30, 0, dx + .30, .95)
    with b.at((0, FOOT, FRONT)):
        b.plaster(W, EAVE - FOOT - .10, daub, holes=[hole_door, (wx - .22, .42, wx + .22, .94)], fallen=fallen)
    with b.at((0, FOOT, -FRONT), rot=(0, 180, 0)):
        b.plaster(W, EAVE - FOOT - .10, daub, fallen=fallen * 1.6)
    for side in (1, -1):
        with b.at((side * W / 2, FOOT, 0), rot=(0, 90 * side, 0)):
            b.plaster(D, EAVE - FOOT, daub, gable=TOP - EAVE - .06, holes=[(-.20, .46, .20, .96)], fallen=fallen)

    # The frame stands proud of the daub. No two timbers match.
    t = .15
    for x in (-1, 1):
        for z in (-1, 1):
            b.beam((x * (W / 2 - .05), FOOT - .02, z * (FRONT - .05)), (x * (W / 2 - .05) + b.vary(.03), EAVE + .04, z * (FRONT - .05)), frame, size=(.19, .19))
    for z in (-1, 1):
        f = z * (FRONT + .015)
        b.beam((-W / 2 - .06, FOOT + .05, f), (W / 2 + .06, FOOT + .05 + b.vary(.02), f), frame, size=(.14, t))
        b.beam((-W / 2 - .14, EAVE - .13, f - z * .03), (W / 2 + .14, EAVE - .13 + b.vary(.02), f - z * .03), frame, size=(.15, .12))
        if z < 0:
            for x in (-.40, .36):
                b.beam((x, FOOT, f), (x + b.vary(.04), EAVE, f), frame, size=(.12, .12))
            b.beam((-W / 2 + .1, FOOT + .1, f), (-.46, EAVE - .1, f), frame, size=(.12, .10), bow=.05)
            b.beam((W / 2 - .1, FOOT + .1, f), (.42, EAVE - .1, f), frame, size=(.12, .10), bow=.05)
    b.beam((dx + .47 * mirror, FOOT, FRONT + .015), (dx + .47 * mirror, EAVE, FRONT + .015), frame, size=(.11, .12))
    b.beam((dx - .45 * mirror, FOOT + .1, FRONT + .012), (-W / 2 * mirror + .14 * mirror, EAVE - .12, FRONT + .012), frame, size=(.11, .10), bow=.05)
    for side in (1, -1):
        with b.at((side * (W / 2 + .015), 0, 0), rot=(0, 90 * side, 0)):
            b.beam((-D / 2, FOOT + .05, 0), (D / 2, FOOT + .05, 0), frame, size=(.14, t))
            b.beam((-D / 2 - .05, EAVE, 0), (D / 2 + .05, EAVE + b.vary(.03), 0), frame, size=(.17, t))
            for x in (-.42, .42):
                b.beam((x, FOOT, 0), (x + b.vary(.03), EAVE, 0), frame, size=(.12, .12))
            b.beam((-D / 2 + .12, FOOT + .12, -.005), (-.50, EAVE - .1, -.005), frame, size=(.12, .10), bow=.06)
            b.beam((D / 2 - .12, FOOT + .12, -.005), (.50, EAVE - .1, -.005), frame, size=(.12, .10), bow=.06)
            b.beam((0, EAVE, 0), (0, TOP - .12, 0), frame, size=(.13, .12))
            b.beam((-.62, EAVE + .48, 0), (.62, EAVE + .46, 0), frame, size=(.12, .11))
            b.window((0, FOOT + .71, 0), .40, .50, frame=frame, panes=(2, 3), shutters=shutters if side == mirror else None)

    b.door((dx, FOOT - .20, FRONT + .01), .58, 1.13, TIMBER, frame=frame, ajar=0)
    b.window((wx, FOOT + .68, FRONT + .01), .44, .52, frame=frame, panes=(2, 3), shutters=shutters)
    b.slab((dx, -.04, FRONT + .34), (.98, .16, .50))

    # Roof: gables to the sides, eaves front and back.
    over, eave_z, eave_y = W / 2 + .20, FRONT + .20, EAVE - .16
    b.slope((-over, eave_y, eave_z), (over, eave_y, eave_z), (over, TOP, 0), (-over, TOP, 0), tiles, kind=roof, sag=.10, seed=seed)
    b.slope((over, eave_y, -eave_z), (-over, eave_y, -eave_z), (-over, TOP, 0), (over, TOP, 0), tiles, kind=roof, sag=.10, seed=seed + 3, missing=.03)
    b.ridge((-over - .02, TOP + (.02 if roof != "thatch" else 0), 0), (over + .02, TOP + (.02 if roof != "thatch" else 0), 0), tiles, kind=roof, sag=.10)
    for side in (1, -1):
        for z in (1, -1):       # barge boards and rafter feet
            b.beam((side * (over - .02), eave_y - .10, z * (eave_z + .02)), (side * (over - .02), TOP - .07, z * .03), frame, size=(.05, .17), face=(0, 1, 0), bow=.015)
    for z in (1, -1):
        for i in range(6):
            x = -W / 2 + .12 + i * (W - .24) / 5
            b.beam((x, EAVE + .12, z * (FRONT - .10)), (x, eave_y - .04, z * (eave_z - .04)), frame, size=(.08, .09))

    # A stack that has settled, on the end away from the door.
    b.chimney((.70 * mirror, TOP - .75, -.42), .42, .42, 1.02, stack, lean=-2.0 * mirror)

    # What a family leaves against its walls.
    b.firewood((-.72 * mirror, 0, -FRONT - .28), .95, .62, .36)
    b.barrel((W / 2 * mirror + .02 * mirror, 0, FRONT + .24), .17, .46, open_top=M.plain("#27333a"))
    b.box((-.94 * mirror, .10, FRONT + .20), (.34, .20, .20), M.wood("#5b4a38"), rot=(0, 8, 3), bevel=.02)
    b.tufts([(-W / 2 - .06, FRONT), (-W / 2 - .06, -FRONT - .06), (W / 2 + .06, -FRONT - .06), (W / 2 + .06, FRONT)], 24, .30)
    b.tufts([(wx - .5, FRONT + .10), (wx + .4, FRONT + .10)], 7, .28)
    for i in range(7):
        a = b.rng.choice((-1, 1))
        b.boulder((a * (W / 2 + .12 + b.rng.random() * .12), 0, b.vary(1.2)), b.rng.uniform(.10, .22), faces=6, detail=0)
    return b


@model("buildings/house.glb")
def house():
    return cottage(3, roof="shingle", tiles=SHINGLE, daub=PLASTER, frame=TIMBER, shutters=[M.wood("#5d5f4c"), M.wood("#54573f")])


@model("buildings/house_b.glb")
def house_b():
    return cottage(8, roof="thatch", tiles=THATCH, daub=M.plaster("#a89a7e"), frame=OLD_TIMBER, shutters=OLD_TIMBER, mirror=-1, fallen=.16)


@model("buildings/house_c.glb")
def house_c():
    return cottage(21, roof="clay", tiles=CLAY, daub=M.plaster("#a68f70"), frame=TIMBER, shutters=[M.wood("#6a4a38"), M.wood("#5e4434")], stack=DARK_STONE)
