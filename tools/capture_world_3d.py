"""Real in-game captures of the buildings and the land (needs this machine's GPU).

    .venv\\Scripts\\python.exe tools\\capture_world_3d.py town               # one of every building round the castle
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py lairs              # every lair
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py sites              # every landmark
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py stages --progress .3   # half-built buildings
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py ruins              # what fallen buildings leave
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py walls              # the first town wall and its gates
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py land --zone darkwood    # woods, hills, canyon, meadow
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py shore
    .venv\\Scripts\\python.exe tools\\capture_world_3d.py show --types inn,house --span 7

Camera options as in capture_units_3d.py. ``--crowd`` puts heroes and monsters in the
picture for scale; ``--visited`` lights the windows; ``--select`` selects the first building.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

from capture_units_3d import HEROES, MONSTERS, ROOT, T, _enemy, _hero, add_camera_options, play

TOWN = ("warrior_guild", "marketplace", "inn", "ranger_guild", "blacksmith", "rogue_guild", "trading_post", "wizard_guild",
        "guardhouse", "temple", "farm", "herald_post", "house", "food_stand", "house", "house", "house")
LAIRS = ("goblin_camp", "wolf_den", "skeleton_crypt", "spider_nest", "bandit_camp")


def _building(engine, kind, x, y):
    """Any building by type, also the ones a player cannot place."""
    made = engine.building_factory.create(kind, x, y)
    if made is None:
        from game.content.buildings import building_class_for
        from game.entities import lair, neutral_buildings
        from game.entities.buildings import castle

        names = {"castle": castle, "house": neutral_buildings, "farm": neutral_buildings}
        cls = building_class_for(kind) or getattr(names.get(kind, lair), "".join(w.title() for w in kind.split("_")))
        made = cls(x, y)
    return made


def _rows(engine, types, x0, y0, *, wide, gap=1):
    """Set buildings out in rows on real ground. Returns them."""
    made, x, y, deep = [], x0, y0, 0
    for kind in types:
        b = _building(engine, kind, 0, 0)
        w, h = b.size
        if x > x0 and x + w > x0 + wide:
            x, y, deep = x0, y + deep + gap, 0
        b = _building(engine, kind, x, y)
        x, deep = x + w + gap, max(deep, h)
        b.is_constructed = True
        if hasattr(b, "is_discovered"):
            b.is_discovered = True
        made.append(b)
    taken = {(b.grid_x + i, b.grid_y + j) for b in made for i in range(b.size[0]) for j in range(b.size[1])}
    from game.world import TileType

    for i, j in taken:
        engine.world.tiles[j][i] = TileType.GRASS
    engine.buildings[:] = [b for b in engine.buildings if b not in made and not taken & {
        (b.grid_x + i, b.grid_y + j) for i in range(b.size[0]) for j in range(b.size[1])}] + made
    return made


def _middle(made):
    xs = [b.grid_x for b in made] + [b.grid_x + b.size[0] for b in made]
    ys = [b.grid_y for b in made] + [b.grid_y + b.size[1] for b in made]
    return (min(xs) + max(xs)) * T / 2, (min(ys) + max(ys)) * T / 2, max(max(xs) - min(xs), (max(ys) - min(ys)) * 1.9) + 2.0


def _steep(engine, castle, wide):
    """The most sloping ground near the castle that anybody would still build on."""
    from game.graphics.terrain_height import raw_heights
    from game.world import TileType

    best = None
    for y in range(castle.grid_y - 40, castle.grid_y + 40, 2):
        for x in range(castle.grid_x - 40, castle.grid_x + 40, 2):
            i, j = np.meshgrid(range(wide), range(5))
            if any(engine.world.tiles[y + b][x + a] == TileType.WATER for a, b in zip(i.flat, j.flat)):
                continue
            h = raw_heights((x + i).ravel(), -(y + j).ravel()).reshape(5, wide)
            step = np.ptp(h[:3], axis=0).mean()
            if step < .75 and (best is None or step > best[0]):
                best = (step, x, y)
    print("slope: %.2f tiles of drop over 3" % best[0])
    return best[1], best[2]


def _find_land(engine, castle, zone, want):
    """The spot in a zone (or near the castle) with the most of one kind of tile around it."""
    from game.world import TileType
    from game.world_zones import get_zone

    tile = getattr(TileType, want.upper())
    cx, cy = castle.grid_x + 1, castle.grid_y + 1
    best = None
    for y in range(8, engine.world.height - 8, 3):
        for x in range(8, engine.world.width - 8, 3):
            z = get_zone(x, y, cx, cy)
            if zone and (z.zone_id if z else "") != zone:
                continue
            n = sum(engine.world.tiles[j][i] == tile for j in range(y - 5, y + 6) for i in range(x - 7, x + 8))
            score = min(n, 60) - .05 * math.hypot(x - cx, y - cy)
            if best is None or score > best[0]:
                best = (score, x, y)
    return best[1], best[2]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", choices=("town", "lairs", "sites", "stages", "ruins", "walls", "land", "shore", "show"))
    add_camera_options(ap)
    ap.add_argument("--types", default="house", help="show: building types, comma separated")
    ap.add_argument("--wide", type=float, default=0, help="tiles per row")
    ap.add_argument("--progress", type=float, default=.3, help="stages: how far the work has got, 0 to 1")
    ap.add_argument("--zone", default="", help="land: castle_town, darkwood, mountains or canyon_land")
    ap.add_argument("--look", default="", help="tiles right,down to move the camera's aim")
    ap.add_argument("--crowd", action="store_true")
    ap.add_argument("--visited", action="store_true")
    ap.add_argument("--select", action="store_true")
    ap.add_argument("--hurt", type=float, default=1.0, help="share of health left")
    ap.add_argument("--state", default="whole", choices=("whole", "open", "staked", "ruined"), help="walls")
    ap.add_argument("--slope", action="store_true", help="show, stages, lairs, sites: on the most sloping ground near the castle")
    ap.add_argument("--flags", action="store_true", help="plant a bounty and a go-there flag, and let arrows and spells fly")
    ap.add_argument("--name", default="")
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots" / "world_3d"))
    args = ap.parse_args()

    def stage(engine, castle):
        made, x0, y0 = [], castle.grid_x, castle.grid_y
        if args.scene == "town":
            half = TOWN[:8]
            made = _rows(engine, half, x0 - 9, y0 + 5, wide=args.wide or 21)
            made += _rows(engine, TOWN[8:], x0 - 9, y0 + 8, wide=args.wide or 21)
            made.append(castle)
        elif args.scene == "walls":
            town = engine.sim.town_defenses()
            plan = town.survey().propose()
            town.order(plan)
            for s in list(town.work):
                if args.state != "staked":
                    town.finish(s)
            if args.state == "whole":
                town.toggle(town.gates[0])
            for i, s in enumerate(dict.fromkeys(town.by_tile.values())):
                if args.state == "open":
                    s.lift = 1.0
                elif args.state == "ruined":
                    s.hp = (0, s.max_hp * .3, s.max_hp)[i // 3 % 3]
            gate = town.gates[0]
            (ax, ay), _ = gate.tiles
            cx, cy, span = (ax + 1) * T, (ay + .5) * T, 12.0
        elif args.scene in ("land", "shore"):
            x, y = _find_land(engine, castle, args.zone, "water" if args.scene == "shore" else "tree")
            cx, cy, span = x * T, y * T, 18.0
        else:
            from game.entities.poi import POI_DEFINITIONS

            types, wide = {"lairs": (LAIRS, 9), "sites": (tuple(sorted(POI_DEFINITIONS)), 17),
                           "stages": (("castle", "house", "inn", "marketplace", "herald_post", "food_stand", "temple", "farm"), 13),
                           "ruins": (("house", "house", "inn", "blacksmith", "guardhouse", "temple"), 13),
                           "show": (tuple(args.types.split(",")), 12)}[args.scene]
            x, y = _steep(engine, castle, 9) if args.slope else (x0 - 6, y0 + 6)
            made = _rows(engine, types, x, y, wide=args.wide or wide)
            if args.scene == "stages":
                for b in made:          # work done is hit points gained
                    b.is_constructed, b.construction_started = args.progress >= 1, args.progress > 0
        if made:
            cx, cy, span = _middle(made)
        for b in made:
            b.hp = max(1, round(b.max_hp * (args.progress if args.scene == "stages" else args.hurt)))
        if args.scene == "ruins":
            from game.entities.rubble import RubbleRecord, make_rubble_id

            engine.sim.rubble_records.extend(RubbleRecord(
                record_id=make_rubble_id(), center_x=b.center_x, center_y=b.center_y, grid_x=b.grid_x, grid_y=b.grid_y, building_type=b.building_type,
                width_tiles=b.size[0], height_tiles=b.size[1], created_ms=0, duration_ms=10**9) for b in made)
            engine.buildings[:] = [b for b in engine.buildings if b not in made]
            made = []
        if args.look:
            dx, dy = map(float, args.look.split(","))
            cx, cy = cx + dx * T, cy + dy * T
        pins = []
        if args.crowd:
            engine.heroes = [_hero(k, 0, 0) for k in HEROES]
            engine.enemies = [_enemy(k, 0, 0) for k in MONSTERS]
            pins = [(u, cx + (i % 6 - 2.5) * T * 1.3, cy + (i // 6 + .3) * T * 1.6) for i, u in enumerate(engine.heroes + engine.enemies)]
        if args.visited and made:
            from game.graphics import ursina_building_sync as sync

            sync.occupied_buildings = lambda snapshot: {b.entity_id for b in snapshot.building_dtos}
        if args.flags:
            engine.bounty_system.check_claims = lambda heroes: []       # nobody takes them while they pose
            for i, kind in enumerate(("explore", "goto", "explore")):
                engine.bounty_system.place_bounty(cx + (i - 1) * 2.2 * T, cy + T * 1.2, 60 + 90 * i, kind)
        lairs = [b for b in engine.buildings if getattr(b, "is_lair", False)]

        def pin():
            for b in lairs:
                b.spawn_timer = 0
            engine.enemies = [u for u, *_ in pins if u in engine.enemies] if pins else []
            if args.flags and engine.vfx_system is not None and len(engine.vfx_system.get_active_projectiles()) < 9:
                for i, kind in enumerate(("arrow", "magic", "heal")):
                    engine.vfx_system._spawn_projectile(cx - 2 * T, cy + (2 + i * .4) * T, cx + 2 * T, cy + (2 + i * .4) * T, kind, None, 3)
            for u, x, y in pins:
                u.x, u.y, u.target, u.hp = x, y, None, u.max_hp
            if args.select and made:
                engine.selected_building = made[0]
        return pin, cx, cy, span

    play(args.name or args.scene + (f"_{args.zone}" if args.zone else ""), stage, args)


if __name__ == "__main__":
    main()
