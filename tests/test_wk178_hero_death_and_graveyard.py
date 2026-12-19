"""wk178: hero death knell + death notice + graveyards (Jaimie, 2026-12-19).

"We need clear sounds indicating that a hero has died ... a unique sound that only
means the hero died"; "say the hero's name, their level and class, so like 'Level
3 ranger, has died'"; "every 15 heroes that died or so, it'd make a graveyard that
would be around town and occasionally pump out a skeleton or a zombie ... do it
for every 20 heroes."
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pytest  # noqa: E402

import config  # noqa: E402
from game.audio.contract import (  # noqa: E402
    ALWAYS_AUDIBLE_EVENTS,
    AUDIO_EVENT_MAP,
    SOUND_COOLDOWNS_MS,
    STINGER_PRIORITIES,
)
from game.entities.enemy import ENEMY_STATS, Skeleton, Zombie  # noqa: E402
from game.entities.lair import Graveyard  # noqa: E402
from game.events import EventBus  # noqa: E402
from game.sim.timebase import set_sim_now_ms  # noqa: E402
from game.systems.graveyards import GraveyardSystem  # noqa: E402
from game.ui.hud_notifications import hero_death_text  # noqa: E402
from game.world import TileType  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def teardown_function(_fn):
    set_sim_now_ms(0)


# ---------------------------------------------------------------------------
# Death knell
# ---------------------------------------------------------------------------

def test_hero_death_has_its_own_sound_and_nothing_else_uses_it():
    assert AUDIO_EVENT_MAP["hero_died"] == "hero_death"
    users = [event for event, key in AUDIO_EVENT_MAP.items() if key == "hero_death"]
    assert users == ["hero_died"]
    assert "hero_died" in ALWAYS_AUDIBLE_EVENTS  # heard even under fog
    assert "hero_death" in STINGER_PRIORITIES  # rides a stinger channel
    assert SOUND_COOLDOWNS_MS["hero_death"] >= 1000  # a wipe tolls, it doesn't jangle


def test_knell_asset_is_shipped_registered_and_attributed():
    assert (REPO / "assets/audio/sfx/hero_death.ogg").is_file()
    manifest = json.loads((REPO / "tools/assets_manifest.json").read_text(encoding="utf-8"))
    assert "hero_death" in manifest["audio"]["sfx"]
    assert "kingdom_wk178" in (REPO / "assets/ATTRIBUTION.md").read_text(encoding="utf-8")
    assert (REPO / "assets/audio/third_party/kingdom_wk178/generate.py").is_file()


# ---------------------------------------------------------------------------
# Death notice
# ---------------------------------------------------------------------------

def test_death_notice_names_level_and_class():
    text = hero_death_text({"name": "Aldric", "level": 3, "hero_class": "ranger", "killer_type": "goblin"})
    assert text == "Aldric, Level 3 Ranger, has died - slain by a goblin."
    assert hero_death_text({"name": "Brina", "level": 7, "hero_class": "wizard",
                            "killer_type": "orc_brute"}) == "Brina, Level 7 Wizard, has died - slain by an orc brute."
    # Payloads without level/class still read cleanly.
    assert hero_death_text({"name": "Cora"}) == "Cora has died."


def test_death_event_carries_the_level_and_counts_toward_graveyards():
    from game.sim.combat_feedback import emit_new_deaths

    bus = EventBus()
    seen = []
    bus.subscribe("hero_died", seen.append)
    hero = SimpleNamespace(is_alive=False, x=1.0, y=2.0, hero_id="h1", name="Aldric",
                           hero_class="ranger", level=4)
    sim = SimpleNamespace(enemies=[], heroes=[hero], event_bus=bus, _sim_now_ms=1234,
                          graveyard_system=GraveyardSystem())
    emit_new_deaths(sim)
    emit_new_deaths(sim)  # one-shot: never counted twice
    bus.flush()
    assert len(seen) == 1 and seen[0]["level"] == 4 and seen[0]["hero_class"] == "ranger"
    assert sim.graveyard_system.hero_deaths == 1


# ---------------------------------------------------------------------------
# Zombie
# ---------------------------------------------------------------------------

def test_zombie_is_a_slow_tough_undead_with_art():
    z = Zombie(0.0, 0.0)
    assert z.enemy_type == "zombie"
    assert z.max_hp == ENEMY_STATS["zombie"].hp == config.ZOMBIE_HP
    assert z.speed < ENEMY_STATS["skeleton"].speed  # a shambler
    for action in ("idle", "walk", "attack", "hurt", "dead"):
        frames = list((REPO / "assets/sprites/enemies/zombie" / action).glob("frame_*.png"))
        assert frames, action


# ---------------------------------------------------------------------------
# Graveyards
# ---------------------------------------------------------------------------

class _World:
    """Open grass with one road running east-west through the town."""

    def __init__(self, road_y: int):
        self.road_y = road_y

    def get_tile(self, x, y):
        return TileType.PATH if y == self.road_y else TileType.GRASS

    def is_buildable(self, gx, gy, w, h):
        return 1 <= gx and 1 <= gy and gx + w < config.MAP_WIDTH - 1 and gy + h < config.MAP_HEIGHT - 1

    def is_walkable(self, x, y):
        return 0 <= x < config.MAP_WIDTH and 0 <= y < config.MAP_HEIGHT


class _Castle:
    building_type = "castle"

    def __init__(self, gx, gy):
        self.grid_x, self.grid_y = gx, gy
        self.size = (3, 3)
        self.hp = 500


def _sim():
    cx, cy = config.MAP_WIDTH // 2, config.MAP_HEIGHT // 2
    castle = _Castle(cx, cy)
    bus = EventBus()
    return SimpleNamespace(
        buildings=[castle], world=_World(road_y=cy + 1), event_bus=bus, _sim_now_ms=600_000,
        lair_system=SimpleNamespace(lairs=[], _opening_start_ms=0),
        graveyard_system=GraveyardSystem(),
    ), castle, bus


def test_nineteen_deaths_raise_nothing_the_twentieth_raises_a_graveyard_near_town():
    sim, castle, bus = _sim()
    risen = []
    bus.subscribe("graveyard_risen", risen.append)
    gs = sim.graveyard_system
    for _ in range(config.GRAVEYARD_DEATHS_PER_GRAVEYARD - 1):
        gs.note_hero_death()
    assert gs.update(sim) is None and sim.lair_system.lairs == []
    gs.note_hero_death()
    gy = gs.update(sim)
    assert isinstance(gy, Graveyard)
    assert gs.update(sim) is None  # one per threshold
    assert sim.lair_system.lairs == [gy] and gy in sim.buildings
    # Around town: within the configured ring (+ one widening step at most).
    ccx, ccy = castle.grid_x + 1.5, castle.grid_y + 1.5
    dist = math.hypot(gy.grid_x + 1.5 - ccx, gy.grid_y + 1.5 - ccy)
    assert config.GRAVEYARD_MIN_DIST_TILES - 2 <= dist <= config.GRAVEYARD_MAX_DIST_TILES + 2
    # Never on the road, never on top of the castle.
    assert not any(sim.world.get_tile(gy.grid_x + dx, gy.grid_y + dy) == TileType.PATH
                   for dx in range(3) for dy in range(3))
    assert not GraveyardSystem._crowded(gy.grid_x, gy.grid_y, [castle])
    bus.flush()
    assert risen and risen[0]["hero_deaths"] == config.GRAVEYARD_DEATHS_PER_GRAVEYARD


def test_every_twenty_deaths_adds_another_up_to_the_cap():
    sim, _castle, _bus = _sim()
    gs = sim.graveyard_system
    for _ in range(config.GRAVEYARD_DEATHS_PER_GRAVEYARD * (config.GRAVEYARD_MAX + 3)):
        gs.note_hero_death()
    for _ in range(config.GRAVEYARD_MAX + 5):
        gs.update(sim)
    assert len(sim.lair_system.lairs) == config.GRAVEYARD_MAX
    spots = {(g.grid_x, g.grid_y) for g in sim.lair_system.lairs}
    assert len(spots) == config.GRAVEYARD_MAX  # no two on the same ground


def test_graveyard_raises_one_undead_at_a_time_and_holds_at_its_cap():
    gy = Graveyard(10, 10)
    assert gy.is_lair and gy.raid_roster() == ()
    world = _World(road_y=-5)
    out = []
    for _ in range(int(config.GRAVEYARD_SPAWN_INTERVAL_SEC * 2 * config.GRAVEYARD_MAX_ALIVE) + 5):
        got = gy.update(1.0, world, [gy])
        assert len(got) <= 1
        assert all(isinstance(e, (Skeleton, Zombie)) for e in got)
        out.extend(got)
    assert len(out) == config.GRAVEYARD_MAX_ALIVE  # held while they all still walk
    for e in out:
        e.hp = 0
    more = []
    for _ in range(int(config.GRAVEYARD_SPAWN_INTERVAL_SEC) + 1):
        more.extend(gy.update(1.0, world, [gy]))
    assert len(more) == 1  # resumes once its dead are gone
    kinds = {type(e).__name__ for e in out + more}
    assert kinds <= {"Skeleton", "Zombie"}


def test_graveyards_never_send_war_parties():
    from game.systems.difficulty import DifficultySystem
    from game.systems.lairs import LairSystem

    ls = LairSystem(_World(road_y=-5), DifficultySystem(), opening_start_ms=0, event_bus=EventBus())
    castle = _Castle(config.MAP_WIDTH // 2, config.MAP_HEIGHT // 2)
    castle.is_targetable = True
    castle.is_constructed = True
    castle.center_x = (castle.grid_x + 1.5) * config.TILE_SIZE
    castle.center_y = (castle.grid_y + 1.5) * config.TILE_SIZE
    gy = Graveyard(castle.grid_x + 10, castle.grid_y)
    ls.lairs.append(gy)
    for sec in range(60, 400, 5):
        set_sim_now_ms(sec * 1000)
        ls._muster_raid_parties(float(sec), [castle, gy])
    assert ls._raid_pending == [] and ls._raid_parties_total == 0


def test_hostile_graveyard_prefab_exists_and_is_wired_by_type():
    p = REPO / "assets/prefabs/buildings/lair_graveyard_v1.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["building_type"] == "graveyard" and data["footprint_tiles"] == [3, 3]
    models = REPO / "assets/models"
    for piece in data["pieces"]:
        assert (models / piece["model"]).is_file(), piece["model"]
    assert config.BUILDING_SIZES["graveyard"] == (3, 3)


@pytest.mark.slow
def test_twenty_real_hero_deaths_raise_a_graveyard_in_a_live_engine():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    from game.engine import GameEngine
    from game.entities.hero import Hero

    engine = GameEngine(headless=True, playtest_start=False)
    sim = engine.sim
    castle = next(b for b in sim.buildings if getattr(b, "building_type", None) == "castle")
    for i in range(config.GRAVEYARD_DEATHS_PER_GRAVEYARD):
        h = Hero(castle.center_x, castle.center_y + 200, hero_class="warrior", hero_id=f"gy{i}", name=f"Fallen{i}")
        h.hp = 0
        sim.heroes.append(h)
    engine.update(1.0 / config.SIM_TICK_HZ)
    graves = [b for b in sim.buildings if getattr(b, "building_type", None) == "graveyard"]
    assert len(graves) == 1 and graves[0] in sim.lair_system.lairs
    assert sim.graveyard_system.hero_deaths == config.GRAVEYARD_DEATHS_PER_GRAVEYARD
