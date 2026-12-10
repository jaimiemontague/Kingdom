"""WK170d — Ursina capture patch for the three owner-playtest visual fixes.

Registered Ursina capture scenarios (``tools/screenshot_scenarios.py``):

* ``wk170d_combat_alpha`` (``KINGDOM_WK170D_SCENE=combat``) — a row of units held
  in their DAMAGE / DEATH poses so the "black square behind units" bug is in
  frame: goblin hurt (control), wolf hurt, wolf death GHOST (the real W1
  combat-VFX ghost path), peasant hurt, peasant dead pose.
* ``wk170d_coast`` (``KINGDOM_WK170D_SCENE=coast``) — fixed oblique camera on the
  lake's diagonal shoreline (where tile stair-steps read worst).
* ``wk170d_fire`` (``KINGDOM_WK170D_SCENE=fire``) — the starting Ranger Guild
  (its prefab carries an ambient campfire pit) beside a constructed guild held at
  15% HP so the building-burning VFX is live.
* ``wk171_fire_anchor`` (``KINGDOM_WK170D_SCENE=fire_anchor``) — every burnable
  building type held at 15% HP (farm/windmill, three house variants, market,
  guilds, inn, smith, temple, palace ...) + a full-HP Ranger Guild campfire
  control; frame one with ``KINGDOM_WK171_FIRE_FOCUS`` (see ``_FIRE_ANCHOR_LAYOUT``).

Presentation-only capture harness (same pattern as wk67/wk124/wk133 patches):
unit positions / hp / held anim clips are re-pinned after each sim tick so the
scene is tick-count independent. No import-time env mutation.

PM framing knobs (env, no code edits):
  KINGDOM_WK170D_CAM_SPAN   world units across the frame (scene default)
  KINGDOM_WK170D_CAM_ELEV   elevation factor (* back distance; default 0.8)
  KINGDOM_WK170D_COAST_DIR  shoreline compass direction from the lake centre
                            in degrees (0 = east, 90 = south; default 45 = SE)
  KINGDOM_WK170D_FOCUS_TILE "tx,ty" override of the scene's camera focus
  KINGDOM_WK170D_DEBUG      1 = print pause/clock/VFX diagnostics every 10 ticks

Agent 09 lane work (wk170d); tools/ additions are additive — flagged for Agent 12.
"""
from __future__ import annotations

import math
import os

from config import MAP_HEIGHT, MAP_WIDTH, TILE_SIZE

_SCENE = str(os.environ.get("KINGDOM_WK170D_SCENE", "combat")).strip().lower()
_HELD_CLIPS: dict[str, str] = {}


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return float(default)
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return float(default)


def _stable_id(entity) -> str:
    return str(
        getattr(entity, "hero_id", None)
        or getattr(entity, "entity_id", None)
        or id(entity)
    )


def _reveal_all(world) -> None:
    vis = getattr(world, "visibility", None)
    if not isinstance(vis, list):
        return
    try:
        for y in range(len(vis)):
            row = vis[y]
            for x in range(len(row)):
                row[x] = 2
        if hasattr(world, "_currently_visible"):
            world._currently_visible = {
                (x, y) for y in range(len(vis)) for x in range(len(vis[y]))
            }
    except Exception:
        return


def _btype(b) -> str:
    bt = getattr(b, "building_type", "")
    return str(getattr(bt, "value", bt) or "").strip().lower()


def _castle_grid(engine) -> tuple[int, int]:
    castle = next((b for b in getattr(engine, "buildings", []) if _btype(b) == "castle"), None)
    if castle is None:
        return MAP_WIDTH // 2, MAP_HEIGHT // 2
    return int(castle.grid_x), int(castle.grid_y)


def _clear_units(engine) -> None:
    engine.enemies = []
    engine.peasants = []
    engine.guards = []
    engine.heroes = []
    try:
        engine.bounty_system.bounties = []
    except Exception:
        pass
    for attr in ("selected_hero", "selected_peasant", "selected_building"):
        if hasattr(engine, attr):
            setattr(engine, attr, None)
    if hasattr(engine, "screenshot_hide_ui"):
        engine.screenshot_hide_ui = True


def _disable_spawner(engine) -> None:
    sim = getattr(engine, "sim", None)
    spawner = getattr(sim, "spawner", None) if sim is not None else None
    if spawner is not None:
        for attr in ("spawn_interval", "spawn_interval_sec", "spawn_timer"):
            if hasattr(spawner, attr):
                try:
                    setattr(spawner, attr, 1.0e9)
                except Exception:
                    pass
    neutral = getattr(engine, "neutral_building_system", None)
    if neutral is not None and hasattr(neutral, "spawn_interval_sec"):
        try:
            neutral.spawn_interval_sec = 1.0e9
        except Exception:
            pass


def _disable_fps_overlay() -> None:
    try:
        from ursina import window

        if getattr(window, "fps_counter", None) is not None:
            window.fps_counter.enabled = False
    except Exception:
        pass


def _frame_camera(px: float, py: float, span: float, elev: float, lift: float = 0.35) -> None:
    from ursina import Vec3, camera

    from game.graphics.ursina_coords import sim_px_to_world_xz

    cx, cz = sim_px_to_world_xz(px, py)
    try:
        from game.graphics.terrain_height import get_terrain_height, is_initialized

        look_y = (get_terrain_height(cx, cz) if is_initialized() else 0.0) + lift
    except Exception:
        look_y = lift
    hfov = math.radians(float(camera.fov))
    d = (span * 0.5) / max(1e-6, math.tan(hfov * 0.5))
    camera.position = Vec3(cx, look_y + d * elev, cz - d)
    camera.look_at(Vec3(cx, look_y, cz))


# ---------------------------------------------------------------------------
# Held-clip hook (presentation only): lock the displayed clip for tagged ids.
# ---------------------------------------------------------------------------


def _install_clip_hold() -> None:
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer

    if getattr(InstancedUnitRenderer, "_wk170d_hold_installed", False):
        return
    orig = InstancedUnitRenderer._resolve_unit_anim_clip_frame

    def patched(self, dto, clips, base_clip_fn):
        held = _HELD_CLIPS.get(str(dto.entity_id))
        if held and held in clips:
            n = len(getattr(clips[held], "frames", ()) or ())
            return held, max(0, min(n - 1, n // 2))
        return orig(self, dto, clips, base_clip_fn)

    InstancedUnitRenderer._resolve_unit_anim_clip_frame = patched
    InstancedUnitRenderer._wk170d_hold_installed = True


# ---------------------------------------------------------------------------
# Scenes
# ---------------------------------------------------------------------------


def _setup_combat(app):
    from game.entities.enemy import Enemy
    from game.entities.peasant import Peasant

    engine = app.engine
    _clear_units(engine)
    cgx, cgy = _castle_grid(engine)
    engine.buildings = [b for b in engine.buildings if _btype(b) == "castle"]
    row_y = (cgy + 5) * TILE_SIZE + TILE_SIZE / 2.0
    xs = [(cgx - 1 + i) * TILE_SIZE + TILE_SIZE / 2.0 for i in range(5)]
    goblin = Enemy(xs[0], row_y, enemy_type="goblin")
    wolf = Enemy(xs[1], row_y, enemy_type="wolf")
    p_hurt = Peasant(xs[3], row_y)
    p_dead = Peasant(xs[4], row_y)
    units = [(goblin, xs[0], "hurt", 0.6), (wolf, xs[1], "hurt", 0.6),
             (p_hurt, xs[3], "hurt", 0.6), (p_dead, xs[4], "dead", 0.6)]
    for ent, _x, clip, _hp in units:
        _HELD_CLIPS[_stable_id(ent)] = clip
    engine.enemies = [goblin, wolf]
    engine.peasants = [p_hurt, p_dead]
    ghost_pos = (xs[2], row_y)
    _install_clip_hold()

    def pin():
        for ent, x, _clip, hp_frac in units:
            ent.x, ent.y = x, row_y
            try:
                ent.hp = max(1, int(ent.max_hp * hp_frac))
            except Exception:
                pass
            if hasattr(ent, "target"):
                ent.target = None
        if list(engine.enemies) != [goblin, wolf]:
            engine.enemies = [goblin, wolf]
        if list(engine.peasants) != [p_hurt, p_dead]:
            engine.peasants = [p_hurt, p_dead]
        engine.heroes = []
        _pin_wolf_ghost(app, ghost_pos)

    mid = (xs[2], row_y)
    return pin, mid, _env_float("KINGDOM_WK170D_CAM_SPAN", 6.0), 0.35


def _pin_wolf_ghost(app, pos) -> None:
    """Keep ONE real W1 death ghost (enemy wolf) alive in the combat-VFX pool."""
    renderer = getattr(app, "renderer", None)
    vfx = getattr(renderer, "_combat_vfx", None) if renderer is not None else None
    if vfx is None:
        return
    from game.graphics.combat_feedback import Ghost

    fb = vfx.feedback
    if any(g.entity_id == "wk170d_wolf_ghost" for g in fb.ghosts):
        return
    fb.ghosts.append(Ghost("wk170d_wolf_ghost", "enemy", "wolf", float(pos[0]), float(pos[1]),
                           1, 18, 0, float(fb.now_ms) - 1000.0, 1.0e12))


def _lake_shore_point(world, direction_deg: float) -> tuple[float, float]:
    from game.world import TileType

    pts = [(x, y) for y in range(world.height) for x in range(world.width)
           if int(world.tiles[y][x]) == int(TileType.WATER)]
    if not pts:
        return MAP_WIDTH * TILE_SIZE / 2.0, MAP_HEIGHT * TILE_SIZE / 2.0
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    dx, dy = math.cos(math.radians(direction_deg)), math.sin(math.radians(direction_deg))
    best = max(pts, key=lambda p: (p[0] - cx) * dx + (p[1] - cy) * dy)
    return (best[0] + 0.5) * TILE_SIZE, (best[1] + 0.5) * TILE_SIZE


def _setup_coast(app):
    engine = app.engine
    _clear_units(engine)
    px, py = _lake_shore_point(engine.world, _env_float("KINGDOM_WK170D_COAST_DIR", 45.0))

    def pin():
        _clear_units(engine)

    return pin, (px, py), _env_float("KINGDOM_WK170D_CAM_SPAN", 12.0), 0.0


def _setup_fire(app):
    engine = app.engine
    _clear_units(engine)
    ranger = next((b for b in engine.buildings if _btype(b) == "ranger_guild"), None)
    if ranger is None:
        ranger = engine.building_factory.create("ranger_guild", 119, 124)
        engine.buildings.append(ranger)
    burning = engine.building_factory.create("rogue_guild", int(ranger.grid_x), int(ranger.grid_y) + 4)
    for b in (ranger, burning):
        if hasattr(b, "is_constructed"):
            b.is_constructed = True
        for attr in ("construction_complete", "is_built", "built"):
            if hasattr(b, attr):
                try:
                    setattr(b, attr, True)
                except Exception:
                    pass
    engine.buildings.append(burning)

    def pin():
        _clear_units(engine)
        # The game boots paused; fire is a time-based effect, so let the
        # presentation clock run (units are cleared every tick, spawners off).
        engine.paused = False
        try:
            burning.hp = max(1, int(burning.max_hp * 0.15))
            ranger.hp = ranger.max_hp
        except Exception:
            pass

    mid = ((ranger.grid_x + 1.0) * TILE_SIZE, (ranger.grid_y + 3.5) * TILE_SIZE)
    return pin, mid, _env_float("KINGDOM_WK170D_CAM_SPAN", 9.0), 0.6


# ---------------------------------------------------------------------------
# WK171 fire-anchor gallery: every burnable building type held at 15% HP so the
# burning-building fire is live on each; a full-HP Ranger Guild keeps its
# ambient campfire pit in frame as the non-building-fire regression control.
#
#   KINGDOM_WK171_FIRE_FOCUS  building key to frame (see _FIRE_ANCHOR_LAYOUT;
#                             "wide" = row 1 overview, "row2" / "row3" = the
#                             other rows). Default "wide".
#   KINGDOM_WK171_FIRE_DUMP   1 = print one geometry diagnostic per placed
#                             building (sim centre vs rendered bounds vs the
#                             fire source tuple) after the scene settles.
# ---------------------------------------------------------------------------

# key -> (building_type, dx, dy) offsets in tiles from the castle grid origin.
_FIRE_ANCHOR_LAYOUT = {
    "farm": ("farm", -13, 6),
    "house_a": ("house", 1, 14),  # columns re-picked so the three variants all show
    "house_b": ("house", 3, 14),
    "house_c": ("house", 5, 14),
    "marketplace": ("marketplace", 1, 6),
    "warrior_guild": ("warrior_guild", 4, 6),
    "ranger_guild": ("ranger_guild", 7, 6),  # FULL HP: ambient campfire control
    "inn": ("inn", -10, 10),
    "blacksmith": ("blacksmith", -6, 10),
    "trading_post": ("trading_post", -3, 10),
    "food_stand": ("food_stand", 0, 10),
    "guardhouse": ("guardhouse", 2, 10),
    "herald_post": ("herald_post", 5, 10),
    "wizard_guild": ("wizard_guild", 8, 10),
    "rogue_guild": ("rogue_guild", 11, 10),
    "temple": ("temple", -10, 14),
    "palace": ("palace", -5, 14),
}
_FIRE_ANCHOR_UNBURNT = {"ranger_guild"}
_FIRE_ANCHOR_SPANS = {"farm": 7.0, "inn": 6.5, "temple": 8.0, "palace": 7.5, "wizard_guild": 6.5,
                      "blacksmith": 6.0}
# Camera look-at height above terrain (tall bodies framed on their middle).
_FIRE_ANCHOR_LIFTS = {"farm": 2.2, "temple": 2.0, "wizard_guild": 2.0, "inn": 1.6, "blacksmith": 1.5,
                      "palace": 1.5}


def _make_building(engine, btype: str, gx: int, gy: int):
    if btype in ("house", "farm", "food_stand"):
        from game.entities.neutral_buildings import Farm, FoodStand, House

        return {"house": House, "farm": Farm, "food_stand": FoodStand}[btype](gx, gy, is_constructed=True)
    return engine.building_factory.create(btype, gx, gy)


def _house_variant_cols(row_gy: int, start_gx: int) -> list[int]:
    """Three grid columns >= start_gx whose house hash picks variants a, b, c."""
    from game.graphics.ursina_prefabs import _house_variant_index

    cols: dict[int, int] = {}
    gx = start_gx
    while len(cols) < 3 and gx < start_gx + 64:
        cols.setdefault(_house_variant_index(gx, row_gy, 3), gx)
        gx += 2  # one empty tile between houses
    return [cols[i] for i in sorted(cols)] if len(cols) == 3 else []


def _setup_fire_anchor(app):
    engine = app.engine
    _clear_units(engine)
    cgx, cgy = _castle_grid(engine)
    castle = [b for b in engine.buildings if _btype(b) == "castle"]
    engine.buildings = list(castle)
    placed: dict[str, object] = {}
    house_row = cgy + 14
    house_cols = _house_variant_cols(house_row, cgx + 1)
    print(f"[wk171-fire] castle=({cgx},{cgy}) house_cols={house_cols}", flush=True)
    for key, (btype, dx, dy) in _FIRE_ANCHOR_LAYOUT.items():
        gx, gy = cgx + dx, cgy + dy
        if key.startswith("house_") and len(house_cols) == 3:
            gx = house_cols["abc".index(key[-1])]
        b = _make_building(engine, btype, gx, gy)
        if b is None:
            print(f"[wk171-fire] could not create {btype}", flush=True)
            continue
        for attr in ("is_constructed", "construction_complete", "is_built", "built"):
            if hasattr(b, attr):
                try:
                    setattr(b, attr, True)
                except Exception:
                    pass
        try:
            b.construction_progress = 1.0
        except Exception:
            pass
        engine.buildings.append(b)
        placed[key] = b

    def pin():
        _clear_units(engine)
        engine.paused = False  # fire is time-based; the scene has no units
        for key, b in placed.items():
            try:
                if key in _FIRE_ANCHOR_UNBURNT:
                    b.hp = b.max_hp
                else:
                    b.hp = max(1, int(b.max_hp * 0.15))
            except Exception:
                pass

    focus = str(os.environ.get("KINGDOM_WK171_FIRE_FOCUS", "wide")).strip().lower()
    lift = 0.6
    if focus in placed:
        b = placed[focus]
        mid = (float(b.center_x), float(b.center_y))
        span = _FIRE_ANCHOR_SPANS.get(focus, 5.0)
        lift = _FIRE_ANCHOR_LIFTS.get(focus, 1.0)
    else:
        row = {"row1": 6, "row2": 10, "row3": 14}.get(focus, 10)
        mid = ((cgx + 0.0) * TILE_SIZE, (cgy + row + 1.0) * TILE_SIZE)
        span = 28.0 if focus == "wide" else 16.0
    span = _env_float("KINGDOM_WK170D_CAM_SPAN", span)
    app._wk171_fire_placed = placed
    return pin, mid, span, lift


def _dump_fire_anchor(app) -> None:
    """One-shot geometry diagnostic: sim centre vs rendered bounds vs fire source."""
    from ursina import scene

    from game.graphics.ursina_coords import sim_px_to_world_xz

    r = getattr(app, "renderer", None)
    if r is None:
        return
    fire = getattr(r, "_fire_vfx", None)
    vfx = getattr(r, "_combat_vfx", None)
    burn_src = {s[-1]: s for s in (getattr(fire, "_last_sources", ()) or ()) if s and s[0] == "burn"}
    for key, b in getattr(app, "_wk171_fire_placed", {}).items():
        eid = str(getattr(b, "entity_id", ""))
        ent = r._entities.get(eid)
        wx, wz = sim_px_to_world_xz(float(b.center_x), float(b.center_y))
        line = f"[wk171-fire] {key:14s} sim_center=({wx:.2f},{wz:.2f})"
        if ent is None:
            print(line + " NO ENTITY", flush=True)
            continue
        try:
            lo, hi = ent.get_tight_bounds(scene)
            line += (f" root_bounds x[{lo.x:.2f},{hi.x:.2f}] y[{lo.y:.2f},{hi.y:.2f}]"
                     f" z[{lo.z:.2f},{hi.z:.2f}] root_centre=({(lo.x + hi.x) / 2:.2f},{(lo.z + hi.z) / 2:.2f})")
        except Exception as exc:  # pragma: no cover - diagnostic only
            line += f" bounds_err={exc!r}"
        hp_bar = getattr(ent, "_ks_hp_bar", None)
        line += f" hp_bar={'yes' if hp_bar is not None else 'no'}"
        roofs = getattr(vfx, "_building_roofs", {}) if vfx is not None else {}
        if eid in roofs:
            line += f" legacy_roof={roofs[eid][2]:.2f}"
        src = burn_src.get(eid)
        if src is not None:
            line += f" fire_src={src[1:-1]}"
        print(line, flush=True)
        try:
            for child in list(ent.children):
                if getattr(child, "model", None) is None:
                    continue
                clo, chi = child.get_tight_bounds(scene)
                name = str(getattr(child.model, "name", "") or "")[:34]
                tag = " HP_BAR" if child is hp_bar else ""
                print(f"[wk171-fire]    piece {name:34s} x[{clo.x:.2f},{chi.x:.2f}] y[{clo.y:.2f},{chi.y:.2f}]"
                      f" z[{clo.z:.2f},{chi.z:.2f}]{tag}", flush=True)
        except Exception:
            pass


_SCENES = {"combat": _setup_combat, "coast": _setup_coast, "fire": _setup_fire,
           "fire_anchor": _setup_fire_anchor}


def apply_patch() -> None:
    from game.graphics import ursina_app as ua

    orig_init = ua.UrsinaApp.__init__

    def patched_init(self, ai_controller_factory):
        orig_init(self, ai_controller_factory)
        _disable_fps_overlay()
        _reveal_all(self.engine.world)
        _disable_spawner(self.engine)
        setup = _SCENES.get(_SCENE, _setup_combat)
        pin, (px, py), span, lift = setup(self)
        focus = str(os.environ.get("KINGDOM_WK170D_FOCUS_TILE", "")).strip()
        if focus:  # "tx,ty" (floats ok) — reframe on any tile without code edits
            try:
                fx, fy = (float(v) for v in focus.split(","))
                px, py = fx * TILE_SIZE, fy * TILE_SIZE
            except Exception:
                pass
        elev = _env_float("KINGDOM_WK170D_CAM_ELEV", 0.8)
        pin()
        _frame_camera(px, py, span, elev, lift)
        orig_tick = self.engine.tick_simulation

        debug = str(os.environ.get("KINGDOM_WK170D_DEBUG", "0")).strip() == "1"
        ticks = {"n": 0}

        def patched_tick(dt):
            if debug and ticks["n"] == 0:
                print("[wk170d-debug] first patched tick", flush=True)
            result = orig_tick(dt)
            try:
                pin()
                _frame_camera(px, py, span, elev, lift)
            except Exception:
                if debug:
                    import traceback

                    traceback.print_exc()
            ticks["n"] += 1
            if (_SCENE == "fire_anchor" and ticks["n"] == 240
                    and str(os.environ.get("KINGDOM_WK171_FIRE_DUMP", "0")).strip() == "1"):
                _dump_fire_anchor(self)
            if debug and ticks["n"] % 10 == 0:
                r = getattr(self, "renderer", None)
                vfx = getattr(r, "_combat_vfx", None) if r is not None else None
                diag = dict(vfx.presentation_diagnostics()) if vfx is not None else None
                try:
                    from game.sim.timebase import get_time_multiplier as _gtm
                except Exception:
                    _gtm = lambda: "?"  # noqa: E731
                eng = self.engine
                print(f"[wk170d-debug] tick={ticks['n']} paused={getattr(eng, 'paused', None)} "
                      f"menu={getattr(getattr(eng, 'pause_menu', None), 'visible', None)} "
                      f"mult={_gtm()} sim_ms={getattr(getattr(eng, 'sim', None), '_sim_now_ms', None)} "
                      f"rt={diag and diag.get('render_time_ms')} parts={diag and diag.get('particles_live')}",
                      flush=True)
            return result

        self.engine.tick_simulation = patched_tick
        print(f"[wk170d-capture] scene={_SCENE} focus=({px:.0f},{py:.0f}) span={span} elev={elev}",
              flush=True)

    ua.UrsinaApp.__init__ = patched_init


apply_patch()
