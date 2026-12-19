"""WK173 S1 — the Herald's Post is never a lair war-party objective.

Owner ruling 2026-12-15 ("herald's post probably shouldn't be an enemy
objective"): live referee logs showed war parties departing with
``objective_type: "herald_post"``. Contract under test (game/systems/lairs.py):

  * ``_is_raid_objective`` rejects a standing, targetable Herald's Post;
  * ``_pick_raid_objective`` skips it even when it is the building nearest the
    lair, picking the next valid building (the castle here);
  * a mustered party never departs with ``objective_type == "herald_post"``;
  * already-assigned state re-picks: a PENDING member whose objective is a Post
    (``_release_raiders`` re-validation) and a MARCHING raider whose objective is
    a Post (``_maintain_raiders`` re-validation) — far from it AND inside the
    12-tile release radius (a standing Post did not "fall", so the raider is
    never released into town still targeting it);
  * incidental behaviour is untouched: ``Enemy.find_target``'s nearest-threat
    scan may still choose a Post (only explicit objective picking changed).
"""

from __future__ import annotations

import math
import os

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from config import LAIR_RAID_RELEASE_TILES, MAP_HEIGHT, MAP_WIDTH, SIM_TICK_HZ, TILE_SIZE  # noqa: E402
import game.systems.lairs as lairs_mod  # noqa: E402
from game.entities.buildings.castle import Castle  # noqa: E402
from game.entities.buildings.special import HeraldPost  # noqa: E402
from game.entities.enemy import Goblin  # noqa: E402
from game.entities.lair import GoblinCamp  # noqa: E402
from game.events import EventBus  # noqa: E402
from game.sim.determinism import set_sim_seed  # noqa: E402
from game.sim.timebase import set_sim_now_ms  # noqa: E402
from game.systems.difficulty import DifficultyLevel, DifficultySystem  # noqa: E402
from game.systems.lairs import LairSystem, raid_start_sec  # noqa: E402

RAID_START = raid_start_sec(DifficultyLevel.NORMAL)
DT = 1.0 / SIM_TICK_HZ


class OpenWorld:
    width = MAP_WIDTH
    height = MAP_HEIGHT

    def is_buildable(self, gx, gy, w, h):
        return 1 <= gx and 1 <= gy and gx + w < self.width - 1 and gy + h < self.height - 1

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


def _clock(sec: float) -> None:
    set_sim_now_ms(int(round(sec * 1000)))


def teardown_function(_fn):
    set_sim_now_ms(0)


def _setup():
    """Castle at map centre, one goblin camp 60 tiles east, and a Herald's Post
    halfway between them (so the Post is the building NEAREST the lair)."""
    set_sim_seed(173)
    _clock(0.0)
    bus = EventBus()
    system = LairSystem(OpenWorld(), difficulty=DifficultySystem(DifficultyLevel.NORMAL),
                        opening_start_ms=0, event_bus=bus)
    system._regrown_total = lairs_mod.LAIR_REGROWTH_SESSION_CAP  # isolate from wk160 regrowth
    cx, cy = MAP_WIDTH // 2, MAP_HEIGHT // 2
    castle = Castle(cx, cy)
    lair = GoblinCamp(cx + 60, cy)
    lair.opening_stagger_index = 0
    post = HeraldPost(cx + 30, cy)
    system.lairs.append(lair)
    buildings = [castle, post, lair]
    return system, buildings, bus, castle, post, lair


def _departures(bus):
    return [e for e in bus._queue if e.get("type") == "lair_raid_departed"]


def _dist_sq(building, x, y):
    return (building.center_x - x) ** 2 + (building.center_y - y) ** 2


def _release_one_raider(system, buildings):
    """Drive from the first muster until one raider departs; return it."""
    sec = RAID_START
    while sec < RAID_START + 2.0:
        _clock(sec)
        for enemy in system.spawn_enemies(DT, buildings):
            if getattr(enemy, "lair_raider", False):
                return enemy, sec
        sec += DT
    raise AssertionError("no raider departed")


def test_fixture_post_is_a_live_targetable_building_nearest_the_lair():
    system, buildings, _bus, castle, post, lair = _setup()
    assert post.building_type == "herald_post"
    assert post.hp > 0 and post.is_targetable and int(getattr(post, "layer", 0) or 0) == 0
    # The Post really is the closer building, so only the exclusion can skip it.
    assert _dist_sq(post, lair.center_x, lair.center_y) < _dist_sq(castle, lair.center_x, lair.center_y)


def test_herald_post_is_never_a_raid_objective():
    system, _buildings, _bus, castle, post, _lair = _setup()
    assert LairSystem._is_raid_objective(post) is False
    assert LairSystem._is_raid_objective(castle) is True
    assert "herald_post" in lairs_mod._RAID_EXCLUDED_OBJECTIVE_TYPES


def test_picker_skips_post_nearest_the_lair_and_picks_the_castle():
    system, buildings, _bus, castle, post, lair = _setup()
    assert system._pick_raid_objective(lair.center_x, lair.center_y, buildings) is castle
    # Even standing right on top of the Post, the picker never returns it.
    assert system._pick_raid_objective(post.center_x, post.center_y, buildings) is castle
    # A Post-only town has no raid objective at all (the party is not mustered).
    assert system._pick_raid_objective(lair.center_x, lair.center_y, [post, lair]) is None


def test_mustered_party_marches_on_the_castle_not_the_post():
    system, buildings, bus, castle, post, _lair = _setup()
    raider, _sec = _release_one_raider(system, buildings)
    deps = _departures(bus)
    assert deps, "a party should have mustered"
    assert all(d["objective_type"] != "herald_post" for d in deps)
    assert deps[0]["objective_type"] == "castle"
    assert raider._raid_objective is castle
    assert raider.target is castle


def test_pending_member_holding_a_post_objective_repicks_on_release():
    # _release_raiders re-validation (pre-wk173 pending state).
    system, buildings, _bus, castle, post, lair = _setup()
    _clock(RAID_START)
    system._raid_seeded = True
    system._raid_next_sec[system._raid_key(lair)] = RAID_START + 1000.0  # no new muster
    system._raid_pending = [(lair, Goblin, post)]
    out = system._release_raiders(RAID_START, buildings)
    assert len(out) == 1
    raider = out[0]
    assert raider._raid_objective is castle
    assert raider.target is castle


def _assign_post(raider, post):
    """Pre-wk173 marching state: objective AND sticky target are the Post."""
    raider._raid_objective = post
    raider.target = post
    raider._raid_hp_seen = int(raider.hp)


def test_marching_raider_far_from_its_post_objective_repicks():
    system, buildings, _bus, castle, post, _lair = _setup()
    raider, sec = _release_one_raider(system, buildings)
    _assign_post(raider, post)
    far = (LAIR_RAID_RELEASE_TILES + 10) * TILE_SIZE
    assert math.hypot(raider.x - post.center_x, raider.y - post.center_y) > far
    _clock(sec + DT)
    system.spawn_enemies(DT, buildings)
    assert raider._raid_objective is castle
    assert raider.target is castle
    assert raider in system.live_raiders()


def test_marching_raider_inside_release_radius_of_post_repicks_not_freed():
    system, buildings, _bus, castle, post, _lair = _setup()
    raider, sec = _release_one_raider(system, buildings)
    _assign_post(raider, post)
    raider.x, raider.y = post.center_x + TILE_SIZE, post.center_y  # well inside 12 tiles
    _clock(sec + DT)
    system.spawn_enemies(DT, buildings)
    # A standing Post did not "fall": the raider stays a tracked raider and
    # turns to the castle instead of free-roaming while still targeting the Post.
    assert raider in system.live_raiders()
    assert raider._raid_objective is castle
    assert raider.target is castle


def test_objective_that_falls_near_raider_still_frees_it():
    # Regression guard: the wk170a "objective fell in town -> free-roam" rule is
    # unchanged for ordinary objectives.
    system, buildings, _bus, castle, _post, _lair = _setup()
    raider, sec = _release_one_raider(system, buildings)
    assert raider._raid_objective is castle
    raider.x, raider.y = castle.center_x + TILE_SIZE, castle.center_y
    castle.hp = 0
    _clock(sec + DT)
    system.spawn_enemies(DT, buildings)
    assert raider not in system.live_raiders()


def test_incidental_nearest_threat_scan_may_still_hit_the_post():
    # Only explicit objective picking changed: an ordinary monster standing next
    # to the Post (nothing else around) still attacks it.
    _system, _buildings, _bus, _castle, post, _lair = _setup()
    goblin = Goblin(post.center_x + TILE_SIZE, post.center_y)
    assert goblin.find_target([], [], [post], guards=[]) is post
