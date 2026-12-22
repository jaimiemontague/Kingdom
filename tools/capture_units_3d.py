"""Real in-game captures of the 3D characters (needs this machine's GPU).

    .venv\\Scripts\\python.exe tools\\capture_units_3d.py parade              # the whole roster, standing
    .venv\\Scripts\\python.exe tools\\capture_units_3d.py battle --shots 8    # a live fight, several moments
    .venv\\Scripts\\python.exe tools\\capture_units_3d.py travel              # heroes and monsters on the move
    .venv\\Scripts\\python.exe tools\\capture_units_3d.py falls --shots 6     # everyone dies at once
    .venv\\Scripts\\python.exe tools\\capture_units_3d.py work --shots 4      # peasants raising a building
    .venv\\Scripts\\python.exe tools\\capture_units_3d.py focus --hud         # selection, herald, see-through hero

Options: --span (tiles across the frame), --elev (camera steepness), --yaw,
--every (seconds between shots), --speed, --out. Runs the normal game with a
scripted scene and quits by itself.
"""
from __future__ import annotations

import argparse
from functools import partial
import math
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
for key, value in (("KINGDOM_URSINA_REVEAL_ON_START", "1"), ("KINGDOM_URSINA_EDITORCAMERA", "0"),
                   ("KINGDOM_URSINA_DISABLE_NEUTRAL_SPAWN", "1"), ("KINGDOM_URSINA_FPS_OVERLAY", "0"),
                   ("KINGDOM_SKIP_WELCOME", "1")):
    os.environ.setdefault(key, "0" if key.startswith("KINGDOM_URSINA_REVEAL") and "--mist" in sys.argv else value)

HEROES = ("warrior", "ranger", "rogue", "wizard", "cleric")
MONSTERS = ("goblin", "wolf", "skeleton", "skeleton_archer", "spider", "bandit", "zombie")
BOSSES = ("goblin_warchief", "bandit_lord", "demon_overlord", "dragon")
T = 32.0


def _enemy(kind, x, y):
    from game.entities import enemy as e

    classes = {c.__name__.lower(): c for c in vars(e).values() if isinstance(c, type) and issubclass(c, e.Enemy)}
    return classes[kind.replace("_", "")](x, y)


def _hero(kind, x, y):
    from game.entities.hero import Hero

    return Hero(x, y, kind)


def _parade(engine, cx, cy):
    """Every unit in rows, re-pinned each tick so nobody wanders off."""
    from game.entities.guard import Guard
    from game.entities.peasant import Peasant

    spots = []

    def place(unit, col, row):
        spots.append((unit, cx + col * T * 1.35, cy + row * T * 1.5))
        return unit

    engine.heroes = [place(_hero(k, 0, 0), i - 2, 0) for i, k in enumerate(HEROES)]
    engine.guards = [place(Guard(0, 0), -3.2, 0)]
    peasants = [place(Peasant(0, 0), 3.2, 0), place(Peasant(0, 0), 4.3, 0)]
    peasants[1].render_worker_type = "peasant_builder"
    engine.peasants = peasants
    engine.enemies = [place(_enemy(k, 0, 0), i - 3, 1) for i, k in enumerate(MONSTERS)]
    engine.enemies += [place(_enemy(k, 0, 0), i * 2 - 3, 2.6) for i, k in enumerate(BOSSES)]

    def pin():
        for unit, x, y in spots:
            unit.x, unit.y = x, y
            unit.hp = unit.max_hp
            unit.target = None
    return pin


def _battle(engine, cx, cy):
    engine.heroes = [_hero(k, cx + (i - 2) * T * 1.2, cy + (i % 2) * T * .8) for i, k in enumerate(HEROES + ("warrior",))]
    engine.enemies = [_enemy(k, cx + (i - 3) * T * 1.2, cy + T * (3.2 + i % 2)) for i, k in enumerate(MONSTERS)]
    engine.enemies.append(_enemy("goblin_warchief", cx, cy + T * 5))

    def pin():
        for hero in engine.heroes:
            hero.hp = max(hero.hp, hero.max_hp * .5)
    return pin


def _travel(engine, cx, cy):
    """Everyone runs a loop so the gait and turning can be judged."""
    engine.heroes = [_hero(k, 0, 0) for k in HEROES]
    engine.enemies = [_enemy(k, 0, 0) for k in MONSTERS + BOSSES]
    movers = [(u, u.speed) for u in engine.heroes + engine.enemies]
    state = {"t": 0.0}

    def pin():
        from game.sim.timebase import now_ms

        t = now_ms() / 1000.0
        for i, (unit, speed) in enumerate(movers):
            ring = T * (1.6 + 1.15 * (i % 4))
            a = t * speed / ring + i * 1.7
            unit.x, unit.y = cx + ring * math.cos(a), cy + ring * math.sin(a)
            unit.hp, unit.target = unit.max_hp, None
        state["t"] = t
    return pin


def _falls(engine, cx, cy):
    """The parade stands until the first shot, then everyone is struck down."""
    stand = _parade(engine, cx, cy)
    doomed = engine.heroes + engine.enemies + engine.guards + engine.peasants
    state = {"done": False}

    def pin():
        if not getattr(engine, "capture_started", False):
            stand()
        elif not state["done"]:
            state["done"] = True
            for unit in doomed:
                unit.take_damage(100000)
    return pin


def _work(engine, cx, cy):
    """Two peasants raising a market from the ground."""
    from game.entities.peasant import Peasant

    site = engine.building_factory.create("marketplace", int(cx / T) - 1, int(cy / T))
    site.mark_unconstructed()
    engine.buildings.append(site)
    engine.peasants = [Peasant(cx - T * 3, cy + T), Peasant(cx + T * 3, cy + T * 2)]
    return lambda: None


def _focus(engine, cx, cy, *, pick="hidden"):
    """A selected hero passing behind a building, a herald at their post, a doorway."""
    post = engine.building_factory.create("herald_post", int(cx / T) + 3, int(cy / T) + 1)
    post.is_constructed = True
    engine.buildings.append(post)
    front = min((b for b in engine.buildings if b is not post), key=lambda b: math.hypot(b.center_x - cx, b.center_y - cy))
    hidden, open_ = _hero("warrior", 0, 0), _hero("ranger", 0, 0)
    engine.heroes = [hidden, open_]
    spots = ((hidden, front.center_x + 6, front.center_y - T * .9), (open_, cx, cy + T))

    def pin():
        for hero, x, y in spots:
            hero.x, hero.y, hero.target = x, y, None
            hero.hp = hero.max_hp
        chosen = engine.selected_hero = hidden if pick == "hidden" else open_
        if engine.hud._pin_slot.hero_id != chosen.hero_id:      # Hero Watch card (with --hud)
            engine.hud._pin_slot.pin(chosen.hero_id, 0)
            engine.hud._watch_card_expanded = True
    return pin


def add_camera_options(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--span", type=float, default=0.0, help="tiles across the frame")
    ap.add_argument("--elev", type=float, default=0.8, help="camera height per tile of distance")
    ap.add_argument("--yaw", type=float, default=0.0)
    ap.add_argument("--shots", type=int, default=1)
    ap.add_argument("--every", type=float, default=0.25)
    ap.add_argument("--wait", type=float, default=2.5, help="seconds of play before the first shot")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--msaa", type=int, default=None, help="edge smoothing samples per pixel (default: the game's)")
    ap.add_argument("--hud", action="store_true", help="keep the HUD in the picture")
    ap.add_argument("--mist", action="store_true", help="fog of war as in play: clear near the aim, misty further out, unknown beyond")


def play(name: str, stage, args) -> None:
    """Run the real game with a staged scene, take the shots and quit.

    ``stage(engine, castle)`` sets the scene and returns (pin, x, y, tiles across):
    ``pin`` runs round every sim tick, x and y are sim pixels to look at.
    """
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # Ursina and Panda look for assets beside the script that was started.
    sys.argv = [str(ROOT / "main.py"), "--renderer", "ursina", "--no-llm"]
    from panda3d.core import Filename, getModelPath
    getModelPath().prependDirectory(Filename.fromOsSpecific(str(ROOT)))
    if args.msaa is not None:
        os.environ["KINGDOM_MSAA"] = str(args.msaa)
    from ursina import application as app
    app.asset_folder = ROOT

    from game.graphics import ursina_app as ua
    from game.graphics.ursina_app_debug_probe import _save_window_screenshot_sync
    from game.graphics.ursina_coords import sim_px_to_world_xz

    original = ua.UrsinaApp.__init__

    def patched(self, ai_controller_factory):
        original(self, ai_controller_factory)
        from ursina import Vec3, application, camera, scene, Entity, window

        engine = self.engine
        window.fps_counter.enabled = False
        for row in engine.world.visibility:
            row[:] = [2] * len(row)
        castle = next(b for b in engine.buildings if str(getattr(b.building_type, "value", b.building_type)) == "castle")
        engine.peasants, engine.guards, engine.heroes, engine.enemies = [], [], [], []
        engine.sim.spawner.spawn_interval = 1e9
        pin, cx, cy, span = stage(engine, castle)
        if args.mist:
            for j, row in enumerate(engine.world.visibility):
                for i in range(len(row)):
                    away = math.hypot(i + .5 - cx / T, j + .5 - cy / T)
                    row[i] = 2 if away < 9 else 1 if away < 19 + 3 * math.sin(i * .5) else 0
            engine._fog_revision += 1
        span = args.span or span
        engine.screenshot_hide_ui = not args.hud
        pin()
        tick = engine.tick_simulation

        def ticked(dt):
            engine.paused = False
            pin()
            result = tick(dt)
            pin()
            return result
        engine.tick_simulation = ticked
        if args.speed != 1.0:
            from game.sim.timebase import set_time_multiplier
            set_time_multiplier(args.speed)
        clock = {"t": 0.0, "shot": 0, "frame": 0}

        def frame():
            from game.graphics.terrain_height import get_terrain_height
            from ursina import time

            x, z = sim_px_to_world_xz(cx, cy)
            y = get_terrain_height(x, z) + .4
            d = span * .5 / math.tan(math.radians(camera.fov) * .5)
            a = math.radians(args.yaw)
            camera.world_position = Vec3(x + d * math.sin(a), y + d * args.elev, z - d * math.cos(a))
            camera.look_at(Vec3(x, y, z))
            clock["frame"] += 1
            if clock["frame"] > 30:         # the first frames load for seconds and are not complete yet
                clock["t"] += time.dt
            engine.capture_started = clock["t"] >= args.wait
            if clock["t"] >= args.wait + clock["shot"] * args.every:
                path = out / f"{name}_{clock['shot']:02d}.png"
                _save_window_screenshot_sync(application.base, str(path))
                print("wrote", path, flush=True)
                clock["shot"] += 1
                if clock["shot"] >= args.shots:
                    application.quit()
        driver = Entity(parent=scene)
        driver.update = frame

    ua.UrsinaApp.__init__ = patched
    import main as game_main

    game_main.main()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", choices=("parade", "battle", "travel", "falls", "work", "focus"))
    add_camera_options(ap)
    ap.add_argument("--pick", choices=("hidden", "open"), default="hidden", help="focus: the hero to select")
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots" / "units_3d"))
    args = ap.parse_args()

    def stage(engine, castle):
        cx, cy = (castle.grid_x + 2) * T, (castle.grid_y + 8.5) * T
        scenes = {      # build, tiles across, tiles below the castle gate to aim at
            "parade": (_parade, 13.0, 1.6), "battle": (_battle, 11.0, 1.6), "travel": (_travel, 13.0, 0.0),
            "falls": (_falls, 13.0, 1.6), "work": (_work, 8.0, 1.0),
            "focus": (partial(_focus, pick=args.pick), 10.0, -1.0)}
        build, span, lift = scenes[args.scene]
        return build(engine, cx, cy), cx, cy + lift * T, span

    play(args.scene, stage, args)


if __name__ == "__main__":
    main()
