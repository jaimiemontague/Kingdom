"""Build the original low-poly Kingdom miniatures. No DCC or external packs required.

Run with the repository Python. Coordinates are in sculpt units (Y up, +Z
towards the viewer). Each piece is rigidly weighted to a pivot. The GLBs
contain ordinary glTF skinning, vertex colours and animation channels, so
they can also be opened and animated independently of the game.
"""
import json
import math
from pathlib import Path
import struct

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "assets" / "models"
ROSTER = {
    "heroes": "warrior ranger rogue wizard cleric",
    "workers": "guard peasant peasant_builder tax_collector herald",
    "enemies": "goblin goblin_warchief skeleton skeleton_archer bandit bandit_lord zombie demon_overlord wolf spider dragon",
}
DARK, INK, WOOD, BOOT = "332638", "191a2d", "a56033", "503044"
STEEL, SILVER, LIGHT, GOLD, SUN = "557091", "a0c4de", "e2f7ff", "ec9b32", "ffdd68"
RED, BONE, SKIN, MOSS, MINT = "c32a42", "ffe5b3", "ea9962", "7daa3e", "68ffdb"

# Mantle, lining, edging. Echo the colours and equipment in the guild portraits.
HERO_OUTFIT = {
    "warrior": ("be263b", "791f39", "e7ae55"),
    "ranger": ("448950", "244d3c", "deba68"),
    "rogue": ("473860", "9b2441", "a39abc"),
    "wizard": ("53439e", "372858", "d6a354"),
    "cleric": ("216059", "934521", "e99948"),
}


class Figure:
    def __init__(self, name):
        self.name = name
        self.positions, self.normals, self.colors, self.weights = [], [], [], []
        self.pivots = {}
        self.bind("body", (0, 0, 0))

    def bind(self, name, pivot=None):
        if pivot is not None:
            self.pivots[name] = pivot
        self.bone = list(self.pivots).index(name)

    def face(self, color, *points):
        # Flat normals keep the small facets readable. Wind faces outwards.
        a, b, c = np.array(points[:3], float)
        n = np.cross(b-a, c-a)
        norm = np.linalg.norm(n)
        if norm < 1e-6:
            return
        rgb = [round(255 * (v/255)**2.2) for v in bytes.fromhex(color)]
        for i in range(1, len(points)-1):
            self.positions.extend([points[0], points[i], points[i+1]])
            self.normals.extend([n/norm]*3)
            self.colors.extend([rgb+[255]]*3)
            self.weights.extend([[self.bone, 0, 0, 0]]*3)

    def rings(self, color, rows, sides=8):
        """Stack offset elliptical rings from bottom to top."""
        angles = [(2*i+1)*math.pi/sides for i in range(sides)]
        loops = [[(x+rx*math.sin(t), y, z+rz*math.cos(t)) for t in angles]
                 for x, y, z, rx, rz in rows]
        self.face(color, *reversed(loops[0]))
        for lo, hi in zip(loops, loops[1:]):
            for i in range(sides):
                self.face(color, lo[i-1], lo[i], hi[i], hi[i-1])
        self.face(color, *loops[-1])

    def gem(self, color, pos, r, sides=7):
        x,y,z = pos
        w,h,d = r
        self.rings(color, [(x,y-h,z,w*.54,d*.54), (x,y,z,w,d),
                           (x,y+h*.75,z,w*.77,d*.77), (x,y+h,z,w*.4,d*.4)], sides)

    def block(self, color, pos, r):
        x,y,z = pos
        w,h,d = r
        self.rings(color, [(x,y-h,z,w*1.4142,d*1.4142), (x,y+h,z,w*1.4142,d*1.4142)], 4)

    def rod(self, color, a, b, r, tip=None, sides=6):
        a, b = np.array(a, float), np.array(b, float)
        axis = (b-a)/np.linalg.norm(b-a)
        v = np.cross(axis, [0,0,1] if abs(axis[2]) < .85 else [0,1,0])
        v /= np.linalg.norm(v)
        u = np.cross(axis, v)
        circle = [v*math.cos(t)+u*math.sin(t) for t in np.arange(sides)*math.tau/sides]
        top = r if tip is None else tip
        bottom, end = [a+r*p for p in circle], [b+top*p for p in circle]
        self.face(color, *reversed(bottom))
        for i in range(sides):
            self.face(color, bottom[i-1], bottom[i], end[i], end[i-1])
        self.face(color, *end)

    def horn(self, x, y, z, sign, color=BONE):
        elbow = x+sign*3, y+1.4, z
        self.rod(color,(x,y,z),elbow,2,1.4)
        self.rod(color,elbow,(x+sign*3.8,y+5.5,z+.9),1.55,.05)

    def eyes(self, y, z, color=INK, brow=False):
        for s in (-1,1):
            self.block(color,(2.4*s,y,z),(.79,1.32,.58))
            self.block(LIGHT,(2.4*s-.23,y+.65,z+.6),(.32,.36,.1))
            if brow:
                self.rod(DARK,(1*s,y+1.2,z+.4),(4*s,y+2.2,z-.25),.66)

    def blade(self, x, y, z, length, color=LIGHT):
        self.rod(BOOT,(x,y-3,z),(x+1,y+3,z),.8)
        self.rod(GOLD,(x-2,y+3.3,z),(x+4,y+2.6,z),.78)
        self.rod(color,(x+1,y+3,z),(x+3,y+length,z),1.98,1.05,4)
        self.rod(color,(x+3,y+length,z),(x+3.55,y+length+3,z),1.08,.025,4)

    def shield(self, color):
        self.rod(GOLD,(-8,15,5),(-8,15,6.6),6.9,6.3,10)
        self.rod(color,(-8,15,6.55),(-8,15,7.85),5.55,4.6,10)
        self.rod(SUN,(-8,15,7.88),(-8,15,9.4),2.65,.6,4)
        for s in (-1,1):
            self.gem(SUN,(-8+s*5,15,7.3),(.7,.7,.7),4)

    def weapon(self, kind):
        if kind == "sword":
            self.blade(10,15,3,14)
        if kind == "dagger":
            self.blade(10,15,3,9)
        if kind == "bow":
            points = [(9,4,3),(13,8,3),(15,15,3),(13,22,3),(9,26,3)]
            for i,(a,b) in enumerate(zip(points,points[1:])):
                self.rod(GOLD if i in (0,3) else WOOD,a,b,.94)
            self.rod(BONE,points[0],points[-1],.3, sides=4)
            self.rod(BOOT,(14.6,13,3),(14.6,17,3),1.2)
            self.bind("arrow",(10,15,4))
            self.rod(BONE,(4,15,4),(16,15,4),.43)
            self.rod(LIGHT,(16,15,4),(19,15,4),1.35,.02,4)
        if kind in ("spear","scroll"):
            self.rod(WOOD,(12,2,3),(12,30,3),.89)
            for h in (5,23,28):
                self.rod(GOLD,(12,h,3),(12,h+1,3),1.24)
            if kind=="scroll":
                self.rod(BONE,(12,10,3),(12,23,3),1.9)
                self.rod(RED,(12,15,3),(12,18,3),2.15)
                self.gem(GOLD,(12,16,5),(1.6,1.8,1))
            else:
                self.rod(SILVER,(12,29,3),(12,36,3),2.45,.02,4)
        if kind in ("axe","hammer","pick"):
            self.rod(WOOD,(10,11,3),(13,26,3),1)
            self.rod(GOLD,(12,20,3),(12.5,22,3),1.3)
            if kind=="hammer":
                self.block(STEEL,(13,24,3),(4.6,2.7,2))
                self.block(SILVER,(16.5,24,3),(1,3,2.2))
            elif kind=="pick":
                for s in (-1,1):
                    self.rod(SILVER,(13,24,3),(13+6*s,22,3),1.9,.3)
            else:
                self.rod(STEEL,(10,24,3),(17,23,3),2,4,6)
                self.rod(LIGHT,(16.8,23,3),(18.5,22.8,3),4.1,3.75)
                self.rod(SUN,(13,25,3),(13,29,3),1.25,.05)
        if kind=="bag":
            self.gem(WOOD,(10,11.7,4),(4.7,4.9,3.8))
            self.rod(GOLD,(10,14,4),(10,15.6,4),3)
            self.gem(SUN,(10,11,7.5),(2,2,.6),6)

    def hero(self):
        """Adult silhouettes at the same foot and crown heights as the town units."""
        name = self.name
        cloth, lining, trim = HERO_OUTFIT[name]
        plate = name == "warrior"
        robed = name in ("wizard", "cleric")
        leather, brass = "60372c", "dc9b4c"
        # The mantle flares behind the legs. Leave a gap between the boots.
        hem = {"wizard": 3.7, "cleric": 6.5, "rogue": 10}.get(name, 7.5)
        tunic = {"wizard": 4, "cleric": 11.5}.get(name, 13)
        self.rings(lining, [(-1.5,hem,-4.4,6.7,1.2),(-.5,17,-3.4,5,1.6),
                            (0,28,-1.9,5.7,1.8)])
        self.rings(cloth, [(0,tunic,0,5.35,3.45),(0,17,0,4.1,2.8),
                           (0,20,0,3.45,2.45),(0,26,0,5.25,3.05),(0,28,0,3.2,2.3)])
        if name == "cleric":
            # A tapered leather apron leaves the knees free on long strides.
            self.rings(lining, [(0,8.6,3.9,.48,.25),(0,11,3.8,2.67,.42),
                                (0,17.55,3,2.05,.43)],6)
            for s in (-1,1):
                self.rod(trim,(0,8.7,4.21),(s*2.31,11.12,4.02),.25,.32,4)
            self.gem("99af49",(.6,13.3,4.08),(.66,1.6,.31),4)
        elif name == "wizard":
            self.rings(trim, [(0,4.1,0,5.38,3.5),(0,4.8,0,5.35,3.48)])
            for s in (-1,1):
                self.rod(lining,(s*1.6,5,3.72),(s*.65,17.7,3.27),.87,.65,4)
                self.rod(trim,(s*2.1,5,4.1),(s*1,17.7,3.62),.26,.18,4)
        if plate:
            self.rings("516785", [(0,19,0,3.75,2.7),(0,24,.3,5,3.5),
                                  (0,26,.3,5.25,3.2),(0,28,0,3.3,2.2)])
            for s in (-1,1):
                self.rod(SILVER,(0,22,3.9),(s*4.35,25,2.3),.46,.68,4)
                self.rod("37415c",(s*2,17,0),(s*3,14,.5),2.3,2.05)
        else:
            self.rod(leather,(-3.4,19.7,2),(3.8,27.7,2.25),.76)
            self.rod(leather,(-1.8,21,3),(2.7,26,3.3),.85)
        self.rings(leather, [(0,17.45,0,4.25,3.07),(0,19.4,0,3.92,2.97)])
        self.block(brass,(.1,18.4,3), (1.2,.89,.35))
        self.block(DARK,(.1,18.4,3.4),(.62,.42,.12))
        if name == "ranger":
            # Angle the quiver to show above the opposite shoulder.
            self.rod(leather,(-1,18,-3),(-5.7,30.8,-3),2.1,2.35)
            self.rod(brass,(-5.65,30.4,-3),(-5.95,31.2,-3),2.42)
            for j in range(3):
                x, y = -9.3 + j*1.45, 35+j*.8
                self.rod(WOOD,(-6.5+j,30,-3),(x,y,-3),.25,sides=4)
                self.rod(BONE,(x+.7,y-2,-3),(x,y,-3),.57,.34,4)
        # Raised collar, folded scarf and clasp.
        self.rings(lining, [(0,25,.65,3.65,3.4),(0,27,0,6.2,4.05),(0,29,0,3.7,3)])
        self.rings(cloth, [(0,26,.75,4.2,3.5),(0,28,.3,5.9,4),(0,30,0,3.15,2.9)])
        if name == "cleric":
            self.oak_mantle()
        else:
            self.gem(trim,(2.5,26.6,4.1),(1.13,1.24,.55),6)
        for s, side in ((-1,"left"),(1,"right")):
            hip = s*2.05
            foot = s*(3.05 if name != "rogue" else 3.55)
            self.bind(side+"_leg",(hip,16,0))
            self.rod("332b3b",(hip,16,0),(foot,8.5,.35),2.08,1.62)
            self.rings("394968" if plate else "472e31",
                       [(foot,1.3,.1,1.52,1.7),(foot,4,0,1.42,1.5),
                        (foot,7,0,1.93,1.92),(foot,9.2,.4,1.8,1.72)],6)
            self.rod(SILVER if plate else leather,(foot,8,.45),(foot,9.5,.45),2.02,2.12)
            self.rings("392631",[(foot,0,1,2.15,3.16),(foot,1.65,1,2.07,3.08),
                                  (foot,2.9,0,1.53,1.88)],6)
            self.rod(INK,(foot,0,1),(foot,.52,1),2.25,2.2)
            if plate:
                self.gem("718ba7",(foot,9,1.5),(1.87,2,1.36),5)
            self.bind(side+"_arm",(s*4.45,26.3,0))
            elbow = (s*6.4,21.25,0)
            hand = (s*(8.55 if robed and s>0 else 7.05),18.6,4.35)
            self.rod("38465e" if plate else cloth,(s*4.75,26.1,0),elbow,1.98,1.46)
            self.rings("8399b5" if plate else cloth,[(s*5.8,23.9,.1,2.36,2.57),
                       (s*5.5,26.35,0,2.52,2.65),(s*4.7,27.47,0,1.57,1.95)],6)
            self.rod(trim,(s*5.8,23.75,0),(s*5.8,24.4,0),2.45,2.5)
            self.rod("52657f" if plate else leather,elbow,hand,1.77,1.22)
            self.gem("412932",hand,(1.48,1.68,1.42),6)
            if s == 1 or name == "rogue":
                self.hero_weapon(hand, s)
            elif plate:
                self.kite_shield()
            elif name == "cleric":
                # A stoppered flask of herbs hangs from the gloved hand.
                self.rod(leather,(-7,16.2,5),(-7,18.5,5),.64)
                self.rod(brass,(-7,16.1,5),(-7,16.9,5),.97)
                self.gem("84c342",(-7,14.9,5),(1.63,1.74,1.39),6)
                self.gem("edffaf",(-7.59,15.35,6.2),(.42,.61,.24),5)
            elif name == "wizard":
                self.block(leather,(-6.75,18.1,5.1),(2.55,3.65,1.1))
                self.block(BONE,(-6.75,18.1,6.3),(2.2,3.22,.32))
                self.block(lining,(-6.75,18.1,6.8),(2.45,3.44,.26))
                self.gem(brass,(-6.75,18.1,7.1),(1.05,1.65,.32),4)
        self.bind("head",(0,29,0))
        if plate:
            self.visor()
        elif name == "cleric":
            self.cowl(lining, leather, trim)
            self.branch_crown()
        else:
            self.cowl(cloth, lining, trim)

    def oak_mantle(self):
        # Overlapping folded leaves taper out over the shoulders. Keep their
        # roots behind the clasp and the tips clear of the swinging elbows.
        for s in (-1,1):
            for i, color in enumerate(("738134","b3ad41","819428","c6b954")):
                x = 2.65 + 1.46*i
                y = 21.2 + .94*i
                base = (s*(.6+i),27.4,3.93)
                tip = (s*(x+1.25),y,4)
                ridge = (s*x,y+2.86,5.35)
                outer = (s*(x+1.65),y+2.47,4.25)
                inner = (s*(x-1.58),y+1.83,4.25)
                left, right = (inner,outer) if s>0 else (outer,inner)
                self.face(color,base,left,ridge)
                self.face(color,left,tip,ridge)
                self.face(color,ridge,tip,right)
                self.face(color,ridge,right,base)
        self.gem("d88941",(0,25.5,5.64),(1.92,2.17,.64),7)
        self.gem("30dcb5",(0,25.5,6.27),(1.34,1.65,.69),6)
        self.gem("c2fff0",(-.37,26.14,6.96),(.4,.52,.18),4)
        self.gem("854624",(-2.6,16.8,3.3),(1.86,2.11,1.25),5)
        self.rod("e19a51",(-4.25,17.36,4.43),(-1.09,17.21,4.54),.26)

    def branch_crown(self):
        for s in (-1,1):
            # Branches grow out of the leather hood, leaving the face dark.
            fork = (s*6.01,37.3,1.8)
            self.rod("9d5527",(s*3.61,34.83,1.7),fork,1.04,.76)
            self.rod("e89e51",fork,(s*5.07,41.7,1.48),.87,.08)
            self.rod("bf7342",fork,(s*7.96,38.48,1.81),.74,.57)
            self.rod("edb967",(s*7.96,38.48,1.81),(s*8.42,40.94,1.69),.64,.05)
            self.rod("9fa539",(s*4.52,35.7,2),(s*7.68,35.02,1.86),.91,.06,4)
            self.rod("c3ffbb",(s*1.17,33.13,5.88),(s*2.37,33.46,5.54),.36,.17,4)

    def root_staff(self, hand):
        x, y, z = hand
        # Bent hardwood forks around a piece of raw jade.
        self.rod("804125",(x-.41,1.4,z),hand,.49,.89)
        self.rod("a05a2f",hand,(10.87,28,z),.93,.76)
        self.rod("d88743",(9.05,y+2,z),(9.37,y+3.12,z),1.06)
        self.rod("91512d",(10.87,28,z),(10.04,30.74,z),.81,1.09)
        self.gem("25be96",(10.94,33.43,z),(2.17,2.84,1.93),5)
        self.rod("a3ffca",(10.06,32.51,z+1.7),(10.96,35.85,z+1),.81,.07,4)
        for s in (-1,1):
            bend = (10.94+s*2.28,32.82,z+.71)
            self.rod("b16932",(10.04,30.23,z),bend,1.07,.62)
            self.rod("e2a655",bend,(10.9+s*1.63,36.25+s,z+.41),.68,.06)
        self.rod("96b338",(11.7,31.64,z),(15.37,33.03,z),1.2,.04,4)

    def kite_shield(self):
        # A folded steel ridge catches the light along the tapered shield.
        for color, z, scale in (("d9a554",6.1,1),("a02337",6.55,.85)):
            self.rings(color,[(-7.65,18-6.6*scale,z,.34,.22),
                              (-7.65,18-2.65*scale,z,4.1*scale,.94),
                              (-7.65,18+4.2*scale,z,5.15*scale,1.14),
                              (-7.65,18+5.8*scale,z,1.85*scale,.8)],6)
        for s in (-1,1):
            self.rod("ffe1a1",(-7.65,16.8,7.8),(-7.65+s*2.95,20.9,7.47),.59,.19,4)
        self.rod(GOLD,(-7.65,14.25,7.55),(-7.65,19.3,7.8),.18,.59,4)

    def hero_weapon(self, hand, sign):
        x,y,z = hand
        if self.name in ("warrior","rogue"):
            # The blade is narrow in profile with a contrasting central bevel.
            reach = 16.4 if self.name == "warrior" else 9.4
            lean = sign*(3.8 if self.name == "warrior" else 5.5)
            guard = (x+sign*.65,y+2.6,z)
            tip = (x+lean,y+reach,z)
            self.rod(BOOT,(x-sign*.67,y-2.55,z),guard,.53)
            self.gem(GOLD,(x-sign*.67,y-2.55,z),(.73,.86,.74),5)
            self.rod(GOLD,(x-1.9,y+2.6+.62*sign,z),(x+3.1,y+2.6-.62*sign,z),.49,.46)
            self.rod(SILVER,guard,tip,1.26,.03,4)
            self.rod(LIGHT,(guard[0]-.35,guard[1],z+.62),tip,.51,.02,4)
        elif self.name == "ranger":
            points = [(4.1,5.1,z),(8.05,9.6,z),(8.51,14.3,z),hand,
                      (8.51,23,z),(8.05,27.35,z),(4.1,32.3,z)]
            for i,(a,b) in enumerate(zip(points,points[1:])):
                self.rod("deb677" if i in (0,5) else WOOD,a,b,.48 if i in (0,5) else .76)
            self.rod(BONE,points[0],points[-1],.18,sides=4)
            self.bind("arrow",hand)
            self.rod(BONE,(3.9,y,5.8),(12.4,y,5.8),.27,sides=4)
            self.rod(SILVER,(12.4,y,5.8),(15,y,5.8),.87,.01,4)
        elif self.name == "cleric":
            self.root_staff(hand)
        else:
            self.rod("895030",(x,1.4,z),(x,33.2,z),.55,.72)
            for h in (2,21,29,32):
                self.rod(GOLD,(x,h,z),(x,h+.86,z),.87)
            for s in (-1,1):
                self.rod(GOLD,(x,30,z),(x+s*2.57,34.7,z),.75,.17)
            self.gem("38b8ee",(x,35,z),(1.86,3.6,1.85),5)
            self.rod("d2ffff",(x-.8,34,z+1.4),(x,37.8,z+.6),.46,.07)

    def visor(self):
        # A closed sallet with a recessed sight slit and fluted cheek plates.
        self.rings("5b6983",[(0,28.1,0,2.7,3),(0,31,0,4.3,4.2),(0,35,0,4.56,4.6),
                             (0,37.3,-.1,3.28,3.51),(0,38.2,0,1.25,1.6)],10)
        self.rings(INK,[(0,31,.3,4.36,4.55),(0,34.26,.3,4.52,4.53)])
        self.rings("c7964b",[(0,33.76,0,4.93,5.46),(0,34.6,0,4.75,5.18)],10)
        self.rings("9aabc1",[(0,28.6,.6,2.35,3.6),(0,31.9,.5,4.46,4.76),
                              (0,32.47,.5,4.45,4.8)],8)
        for x in (-2.5,-1.35,1.35,2.5):
            self.rod("252638",(x*.83,29.8,4.65-.23*abs(x)),(x,31.8,5.46-.21*abs(x)),.26)
        self.rod(LIGHT,(0,28.95,4.3),(0,32.47,5.19),.3,.48,4)
        self.rod(SILVER,(0,37.85,1.6),(0,34.62,4.78),.47,.54,4)
        self.rod(GOLD,(0,37.75,0),(0,39,0),1.18)
        plume = [(0,39,0),(-2.7,40.4,-.6),(-6.7,38,-1.3),(-8.55,32.5,-2)]
        for i,(a,b) in enumerate(zip(plume,plume[1:])):
            self.rod("bd2438",a,b,1.33 if i==0 else 1.85,.1 if i==2 else 1.93)
        self.rod("ef4a46",(-1.1,41.1,.92),(-7.2,38.4,-.6),.67,.21,4)

    def cowl(self, cloth, lining, trim):
        # A deep opening under the hood keeps the face in shadow like the
        # painted guild portraits, with light confined to the folded rim.
        wizard = self.name == "wizard"
        hood = "39316e" if wizard else cloth
        edge = trim if self.name != "rogue" else "a63751"
        self.rings(hood,[(0,27.7,-1,5.3,4.35),(0,32,-.15,5.35,4.95),
                         (0,36,-.2,4.65,4.9),(-.5,38.4,-.55,3.3,3.35),
                         (-2.6,39.55,-2.25,.8,.8)],9)
        self.rings("211a29",[(0,28,2.6,2.16,2.36),(0,32,3.25,3.9,2.55),
                              (0,34.4,3.15,3.66,2.5),(0,36.63,2.7,.4,2.72)])
        if wizard:
            self.rings(cloth,[(0,34.45,0,7.1,7.1),(0,35.23,0,7.4,7.3),
                              (0,36,0,4.85,5),(0,39.7,0,3.1,3.3),(-4.8,41.6,-.5,.38,.46)],10)
            self.rings("b0865c",[(0,35.85,0,5.06,5.2),(0,36.85,0,4.61,4.81)])
            self.gem("a57aff",(0,36.4,5.13),(1.12,1.23,.62),5)
            self.rings("c2bccc",[(0,24,5,.23,.25),(0,29,4.6,2.57,1.48),
                                   (0,31.9,4.45,3.1,1.15)],6)
        else:
            for s in (-1,1):
                self.rod(edge,(0,36.65,5.18),(s*3.91,34.1,4.6),.52,.38)
                self.rod(edge,(s*3.91,34.1,4.6),(s*3.67,30.35,4.18),.4,.21)
            self.rings(lining,[(0,26.22,2.25,2.5,2.6),(0,29.1,1.85,4.74,3.91),
                               (0,31.65,2.5,3.41,3.14)],7)
            self.rod(cloth,(-3.8,31.6,4.5),(2.7,28.65,5.25),.69,.4)
            self.rod(lining,(3.6,31.6,4.5),(-3.18,29.36,5.15),.56,.49)

    def humanoid(self):
        name = self.name
        if name in HERO_OUTFIT:
            self.hero()
            return
        cloth, trim, weapon = OUTFIT[name]
        metal = name in ("guard","goblin_warchief","bandit_lord","demon_overlord")
        bone = name.startswith("skeleton")
        goblin = name.startswith("goblin")
        demon = name=="demon_overlord"
        skin = BONE if bone else MOSS if goblin else "82b783" if name=="zombie" else RED if demon else SKIN
        robes = name in ("tax_collector","herald")
        if name in ("bandit_lord","herald","goblin_warchief"):
            self.rings(cloth,[(0,6,-6,8.2,2.6),(0,21,-3,6.4,2)])
        self.rings(cloth,[(0,6 if robes else 9,0,7.1,4.8),(0,15,0,5.3,4),
                          (0,20,0,6.7,4.7),(0,22,0,4,3)])
        self.rings(trim,[(0,6 if robes else 9,0,7.25,5),(0,7 if robes else 10,0,7.05,5)])
        self.rod(BOOT,(0,12,0),(0,14,0),6.1)
        self.block(GOLD,(0,13,6),(1.75,1.35,.6))
        self.block(DARK,(0,13,6.6),(.8,.6,.1))
        if metal:
            self.gem(STEEL if not demon else DARK,(0,18,1),(6.8,4,4.4))
            self.rod(trim,(-5,20,4),(0,16,5),.9)
            self.rod(trim,(5,20,4),(0,16,5),.9)
        elif bone:
            for y in (16,18,20):
                self.rod(BONE,(-4,y,4),(4,y,4),.7)
            self.block(BONE,(0,18,4),(.8,3.6,.8))
        else:
            self.rod(BOOT,(-4,15,4),(5,21,4),1)
        self.rod(trim,(0,20,0),(0,23,0),6.8,5.8)
        self.gem(SUN,(0,21,5.9),(1.55,1.65,.85),4)
        for s, side in ((-1,"left"),(1,"right")):
            x=3.45*s
            self.bind(side+"_leg",(x,10,0))
            self.rod(BONE if bone else DARK,(x,3,0),(x,11,0),1.65 if bone else 2.58)
            self.block(BOOT,(x,2,1.1),(2.8,2,3.68))
            self.block(INK,(x,.5,1.1),(3,.5,3.73))
            self.rod(trim if metal else WOOD,(x,3,0),(x,5,0),2.7)
            self.bind(side+"_arm",(s*6,20,0))
            self.rod(BONE if bone else cloth,(s*6,20,0),(s*9,15,3),2.8 if not bone else 1.4,1.9)
            self.gem(SILVER if metal else cloth,(s*6.7,20,1),(3.6,3.25,3.8))
            self.gem(BOOT if metal else skin,(s*9.6,14.9,3),(2.6,2.75,2.7))
            if s==1:
                self.weapon(weapon)
            elif name in ("guard","bandit_lord","skeleton","goblin_warchief"):
                self.shield(cloth)
            elif robes:
                self.block(BOOT,(-8,15,5),(3.7,4.45,1.4))
                self.block(BONE,(-8,15,6.45),(3.12,3.92,.7))
                self.block(cloth,(-8,15,7.3),(3.32,3.95,.38))
                self.block(SUN,(-8,15,7.8),(.9,2,.3))
        if name=="tax_collector":
            self.bind("coin",(10,12,4))
            self.rod(SUN,(10,12,3),(10,12,4),2.25,2.25,9)
        self.bind("head",(0,23,0))
        hood = name == "skeleton_archer"
        if hood:
            self.gem(cloth,(0,28,-1),(9.6,9.7,8.6))
            self.rod(cloth,(0,33,-2),(-5,37,-5),5.6,.4)
        self.gem(skin,(0,28,1),(7.2,6.85,6.68),9)
        if bone:
            self.block(BONE,(0,24,4),(4,2,3))
            for s in (-1,1):
                self.gem(INK,(s*2.8,29,6.8),(2.3,2.4,1.2))
                self.gem("ff5133",(s*2.5,29,8),(.65,.75,.35))
                self.block(DARK,(s*1.7,23.4,7.05),(.4,1,.3))
            self.gem(INK,(0,26,7.4),(.76,1,.44))
        elif name != "guard":
            self.eyes(28.5,7.56, SUN if demon else INK, goblin or demon or name in ("zombie","bandit","bandit_lord"))
            self.gem(skin,(0,26.5,7.28),(1.4,1.2,1.24))
        if goblin or demon:
            for s in (-1,1):
                self.rod(skin,(s*5.6,28,0),(s*13,31.7,0),3.2,.08)
                self.rod(BONE,(s*3,23.2,6),(s*3.5,26.8,7.4),1.1,.08)
        if name=="bandit":
            self.rings(trim,[(0,21,4,4,3.8),(0,25,4,7,4.6),(0,26.3,4,6.6,4.5)])
        if metal:
            steel = DARK if demon else STEEL
            self.rings(steel,[(0,30,0,8.3,8.4),(0,34,0,7.65,7.3),(0,36,0,4,4)])
            self.rod(trim,(0,30,0),(0,32,0),8.7,8.45,10)
            if name=="guard":
                self.rod(INK,(0,25,0),(0,30,0),8.05)
                self.rings(SILVER,[(0,21,0,5,6),(0,25,0,8.4,8.7),(0,26.5,0,8.45,8.8)])
                self.block(SILVER,(0,28,8.1),(.95,3.1,.84))
                for s in (-1,1):
                    self.gem(MINT,(s*3.4,28,7.6),(1.35,.66,.45))
                    self.block(INK,(s*2.5,24.1,7.44),(.45,1.37,.56))
                self.rod(SILVER,(0,36,0),(0,32,7),1.3)
            else:
                for s in (-1,1):
                    self.horn(s*5,34,0,s,SUN if demon else BONE)
                self.rod(SUN,(0,33,6),(0,40,6),2.22,.05)
                self.gem(RED,(0,32,8),(1.8,2.2,1.1),4)
        elif name in ("bandit","zombie","goblin"):
            self.rod(cloth,(0,30.7,0),(0,33,0),7.9)
            self.gem(BOOT,(0,33,0),(7.72,3.1,7.7))
            self.rod(cloth,(-6,31,0),(-12,28,-1),1.9,.2)
        elif not bone and not hood:
            self.rod(trim,(0,31.3,0),(0,32.9,0),9.7)
            self.gem(cloth,(-1,33.5,0),(8,3.8,7.3))
            if name in ("tax_collector","herald"):
                self.rod(BONE,(-4,33,0),(-9,41,0),2,.2)
                self.rod(BOOT,(-.2,26,8),(-4,25,7),1.15,.65)
                self.rod(BOOT,(.2,26,8),(4,25,7),1.15,.65)

    def beast(self):
        if self.name == "spider":
            self.gem("62338d",(-4,18,-3),(11,10,10))
            for s in (-1,1):
                self.rod("ff4751",(-4,20,7),(-4+s*4,24,6),1.4)
                for i in range(4):
                    self.bind(f"leg{s}_{i}",(0,14,0))
                    out = s*(17-2*i)
                    knee = (out, 21-2*i, -8+i*5)
                    self.rod("7146a0",(0,14,0),knee,2.25,1.5)
                    self.rod("3b215c",knee,(out+s*(4-i),2,-9+i*6),1.95,.3)
                    self.gem("c476ee",knee,(2,2,2),5)
            self.bind("head",(3,14,6))
            self.gem("392554",(3,14,7),(9,7,7))
            for s in (-1,1):
                for i in (1,2):
                    self.gem("ff3347",(3+s*i*2.84,15+i,14-i),(2.25/i,2.6/i,1.9))
                self.rod(BONE,(3+s*3,11,12),(3+s*2,6,15),1.55,.14)
            return
        dragon = self.name == "dragon"
        coat = "c83631" if dragon else "647998"
        mane = "842036" if dragon else "374365"
        belly = GOLD if dragon else "dce6ed"
        self.gem(coat,(-2,14,0),(12,7.8,6.7))
        self.gem(belly,(3,13,4),(6,6,3.7))
        self.bind("tail",(-11,14,0))
        self.rod(coat,(-11,14,0),(-17,16,-1),3.1,3.5)
        self.rod(mane,(-17,16,-1),(-21,23,-1),3.5,.12)
        for s in (-1,1):
            for x in (-9,5):
                z=s*4
                self.bind(f"paw{s}_{x}",(x,14,z))
                self.rod(coat,(x,14,z),(x-1,7,z),3.8,2.36)
                self.rod(mane,(x-1,7,z),(x,2,z),2.55,1.65)
                self.block(mane,(x+1,1.8,z),(2.85,1.65,2.2))
                self.rod(BONE,(x+3,2,z),(x+5,.5,z),1,.1)
            if dragon:
                self.bind(f"wing{s}",(-3,17,3*s))
                a,b,c,d,e = (-4,17,3*s),(-8,34,6*s),(-20,37,8*s),(-17,28,9*s),(-14,22,9*s)
                self.face("f68b36",a,b,c)
                self.face("ffba36",a,c,d)
                self.face("bb3548",a,d,e)
                for p,q in ((a,b),(b,c),(b,d),(b,e)):
                    self.rod(mane,p,q,1.15,.5)
        self.bind("head",(6,15,0))
        self.gem(mane,(6,20,0),(9,9,7.5))
        self.gem(coat,(10,22,1),(7.8,6.7,7.2))
        for s in (-1,1):
            self.rod(mane,(7,26,4*s),(4,33,6*s),3.25,.1)
            if dragon:
                self.horn(9,27,4*s,-1)
            self.gem(SUN if dragon else "ff7830",(13,23,1+s*5.8),(1.9,1.16,.92))
            self.rod(mane,(10,25.6,1+s*5.8),(15,24,1+s*5.4),.91)
        self.gem(INK,(15,18,3),(5,2.57,4.41))
        self.gem(belly,(15,20,3),(5.9,2.45,4.7))
        self.gem(mane if dragon else INK,(19,21,3),(2.4,1.65,2.67))
        for x in (13,17):
            self.rod(BONE,(x,19,7),(x,16.6,7),1,.09)


OUTFIT = {
    "guard": ("25519c",SILVER,"spear"),
    "tax_collector": ("9f2858",GOLD,"bag"), "herald": ("3156c5",GOLD,"scroll"),
    "peasant": ("ce8839",BONE,"pick"), "peasant_builder": ("258558","bedd61","hammer"),
    "goblin": ("b5442d",WOOD,"dagger"), "goblin_warchief": ("a92626",GOLD,"axe"),
    "skeleton": (DARK,BOOT,"sword"), "skeleton_archer": ("46365e",RED,"bow"),
    "bandit": ("ac3637",RED,"dagger"), "bandit_lord": ("782637",GOLD,"sword"),
    "zombie": ("70648a","495138",""), "demon_overlord": ("3c244d","ff711e","axe"),
}


def pose(name, joint, clip, t):
    """Return relative XYZ displacement and in-plane joint rotation in degrees."""
    step = math.sin(t*math.tau) if clip in ("walk","return") else 0
    breathe = math.sin(t*math.tau) if clip in ("idle","inside") else 0
    swing = math.sin(t*math.pi) if clip in ("attack","work") else 0
    flinch = math.sin(t*math.pi) if clip=="hurt" else 0
    fall = t if clip=="dead" else 0
    side = -1 if joint.startswith("left") else 1
    if joint=="body":
        if name in ("spider","dragon","wolf"):
            return (1.4*swing-1.5*flinch, .52*abs(step)-3*fall,0,2*flinch-2*swing+8*fall)
        # A falling figure lands across the base of the cell. The animated
        # root travels towards the feet to keep the entire silhouette in view.
        return (1.6*swing-2*flinch+19*fall, .52*abs(step)+13*fall, 0, 5*flinch-6*swing-1.5*step+85*fall)
    if joint=="head":
        return (1.6*swing,.65*breathe-.85*abs(step)-1.5*flinch-(2 if clip=="rest" else 0),0,2*breathe+6*flinch-6*swing)
    if joint.endswith("_leg") or joint.startswith(("paw","leg")):
        if name in HERO_OUTFIT:
            # Longer legs swing from the hips. Offset in depth so the boots
            # pass one another without crossing in the atlas projection.
            stride = side*step
            return (0, 2.05*max(0,stride)-.45*abs(step), 2.05*stride, 3.65*stride)
        if joint.startswith("paw"):
            side = (-1 if joint[3]=="-" else 1)*(-1 if "_-" in joint else 1)
        if joint.startswith("leg"):
            side = (-1 if joint[3]=="-" else 1)*(-1 if int(joint[-1])%2 else 1)
        lift = max(0,side*step)
        return (side*2*step,2*lift,0,side*10*step)
    if joint.endswith("_arm"):
        angle = -side*(5 if name in HERO_OUTFIT else 11)*step
        if side>0:
            if name in ("ranger","skeleton_archer"):
                return (swing*1.5,2*swing,0,angle+8*swing)
            if name in ("cleric","wizard"):
                return (.65*swing,2.4*swing,0,angle-7*swing)
            if name=="tax_collector" and clip=="collect":
                angle = 14*math.sin(math.pi*t)
            angle += swing*(38*math.cos(math.pi*t)-12)
        return (0,.4*breathe+(.8 if clip=="return" else 0),0,angle)
    if joint=="arrow" and clip=="attack":
        return (-5*math.sin(math.pi*t*1.5) if t<.66 else 0, 2*swing,0,0)
    if joint.startswith("wing"):
        return (0,0,0, 3*step+3*breathe+14*swing*(1 if joint=="wing1" else -1))
    if joint=="coin":
        return (6*(1-t), 16*math.sin(math.pi*t)+7*(1-t), 6,0) if clip=="collect" else (0,0,0,0)
    return (0,0,0,9*step+6*breathe+18*swing)


def save(model, path):
    # Rigid skin, joints expressed in local coordinates under the root.
    names = list(model.pivots)
    pivots = np.array(list(model.pivots.values()),float)
    binary = bytearray()
    views, accessors = [], []

    def add(data, kind="VEC3", dtype="<f4", normalized=False):
        array = np.ascontiguousarray(data, dtype=dtype)
        binary.extend(b"\0"*(-len(binary)%4))
        views.append(dict(buffer=0, byteOffset=len(binary), byteLength=array.nbytes))
        binary.extend(array.tobytes())
        a = dict(bufferView=len(views)-1, componentType=5126 if dtype=="<f4" else 5121,
                 count=len(array), type=kind)
        if normalized:
            a["normalized"] = True
        if kind in ("VEC3","SCALAR"):
            a.update(min=array.min(0).reshape(-1).tolist(),max=array.max(0).reshape(-1).tolist())
        accessors.append(a)
        return len(accessors)-1

    geometry = dict(POSITION=add(model.positions),NORMAL=add(model.normals),
                    COLOR_0=add(model.colors,"VEC4","u1",True),
                    JOINTS_0=add(model.weights,"VEC4","u1"),
                    WEIGHTS_0=add([[255,0,0,0]]*len(model.weights),"VEC4","u1",True))
    nodes = [dict(name=n,translation=list(model.pivots[n])) for n in names]
    nodes[0]["children"] = list(range(1,len(names)))
    nodes.append(dict(name=model.name,mesh=0,skin=0))
    inv = np.repeat(np.eye(4)[None,:,:],len(names),axis=0)
    inv[:,3,:3] = -pivots
    skin = dict(joints=list(range(len(names))),inverseBindMatrices=add(inv,"MAT4"),skeleton=0)
    animations = []
    clips = {"idle":(6,.145),"walk":(8,.092),"attack":(8,.079),"hurt":(4,.063),"dead":(4,.105)}
    if path.parent.name=="heroes":
        clips["inside"] = (5,.16)
    if model.name in ("peasant","peasant_builder"):
        clips["work"]=(8,.115)
    if model.name=="tax_collector":
        del clips["attack"]
        clips.update(collect=(10,.1),rest=(4,.19), **{"return":(8,.092)})
    for action,(count,dt) in clips.items():
        loop = action in ("walk","idle","inside","work","return","rest")
        times = add(np.arange(count)*dt,"SCALAR")
        samplers, channels = [], []
        for i,joint in enumerate(names):
            poses = np.array([pose(model.name,joint,action,k/(count if loop else count-1)) for k in range(count)])
            angles = np.radians(poses[:,3])/2
            rot = np.stack((angles*0,angles*0,np.sin(angles),np.cos(angles)),axis=1)
            for name,values,kind in (("translation",poses[:,:3]+pivots[i],"VEC3"),("rotation",rot,"VEC4")):
                if i and np.allclose(values,values[0]) and np.allclose(poses,0):
                    continue
                channels.append(dict(sampler=len(samplers),target=dict(node=i,path=name)))
                samplers.append(dict(input=times,output=add(values,kind)))
        animations.append(dict(name=action,samplers=samplers,channels=channels,extras=dict(loop=loop)))
    gltf = dict(asset=dict(version="2.0",generator="Kingdom Miniatures"),scene=0,
                scenes=[dict(nodes=[0,len(names)])], nodes=nodes,skins=[skin],
                meshes=[dict(primitives=[dict(attributes=geometry,material=0)])],
                materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=.86))],
                animations=animations,accessors=accessors,bufferViews=views,buffers=[dict(byteLength=len(binary))])
    data = json.dumps(gltf,separators=(",",":")).encode()
    data += b" "*(-len(data)%4)
    path.write_bytes(struct.pack("<4sIII4s",b"glTF",2,28+len(data)+len(binary),len(data),b"JSON")
                     +data+struct.pack("<I4s",len(binary),b"BIN\0")+binary)


if __name__=="__main__":
    for group, keys in ROSTER.items():
        for key in keys.split():
            figure = Figure(key)
            if key in HERO_OUTFIT or key in OUTFIT:
                figure.humanoid()
            else:
                figure.beast()
            save(figure, ROOT/group/(key+".glb"))
