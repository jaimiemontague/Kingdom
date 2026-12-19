"""WK174: the natural lair-hunting drive opens at 2:00 sim (owner directive).

Owner (2026-12-16): heroes "mostly just sit around wandering aimlessly" -> "heroes can
have a lair hunting drive after 2:00." ai/lair_hunting.py now ramps from ZERO at 2:00
to full at 8:00 (was 8:00 -> 18:00).

Pins: the exact timing contract (inert through 119_999 ms, zero desire AT 2:00, live
right after, half at 5:00, full from 8:00); the ramp feeding the initiative
probability at the new times; early-game readiness (a lone level-1 hero never goes
solo and never calls a muster alone); and the opening-grace interaction (a hunt
member recalled before 2:30 answers the castle recall, past 2:30 it resists like any
far-afield commitment). The WK67 digest rail (first-statement clock gate) is pinned
in tests/test_wk170b_lair_hunting.py.
"""
from __future__ import annotations

import pytest

from ai import lair_hunting as lh
from config import TILE_SIZE
from tests.test_wk170b_lair_hunting import (
    _Bus,
    _Castle,
    _Hero,
    _Lair,
    _ai,
    _arrive,
    _den,
    _fixed_threat_table,  # noqa: F401  (autouse: fixed pre-wk175 threat table)
    _party,
    _view,
)


@pytest.fixture(autouse=True)
def _enabled(monkeypatch):
    monkeypatch.setattr(lh, "LAIR_HUNT_ENABLED", True)


@pytest.fixture
def always_roll(monkeypatch):
    monkeypatch.setattr(lh, "initiative_roll", lambda hero_id, bucket: 0.0)


def test_timing_contract_is_two_to_eight_minutes():
    assert lh.HUNT_RAMP_START_MS == 2 * 60_000 == 120_000
    assert lh.HUNT_RAMP_FULL_MS == 8 * 60_000 == 480_000
    expected = {
        0: 0.0,
        5_000: 0.0,
        119_999: 0.0,
        120_000: 0.0,
        300_000: 0.5,
        480_000: 1.0,
        480_001: 1.0,
        18 * 60_000: 1.0,
    }
    for now, ramp in expected.items():
        assert lh.hunt_ramp(now) == pytest.approx(ramp, abs=1e-9), now
    # Linear in between: 3:30 is a quarter of the way.
    assert lh.hunt_ramp(210_000) == pytest.approx(0.25, abs=1e-9)
    assert 0.0 < lh.hunt_ramp(120_001) < 1e-5


def test_drive_is_inert_before_two_minutes_and_live_right_after(always_roll):
    castle = _Castle()
    heroes = _party(6, level=3)
    view = _view(heroes, [_Lair()], castle, bus=_Bus())
    ai = _ai()
    for hero in heroes:
        assert lh.tick(ai, hero, view, 119_999) is False
    assert not hasattr(ai, "_lair_hunt_registry")  # nothing read, nothing written
    assert view.commands._sim.event_bus.events == []
    # AT 2:00 the gate opens but desire is still zero: rolls happen, nothing fires.
    for hero in heroes:
        assert lh.tick(ai, hero, view, 120_000) is False
    reg = ai._lair_hunt_registry
    assert reg.hunts == [] and reg.stats.get("rolls", 0) == len(heroes)
    assert reg.stats.get("roll_hits", 0) == 0
    # The next evaluation bucket (5 s later) carries a non-zero ramp: the drive is live.
    leader = heroes[0]
    assert lh.tick(ai, leader, view, 120_000 + lh.EVAL_INTERVAL_MS) is True
    hunt = leader._lair_hunt
    assert hunt is not None and hunt.phase == "muster"
    events = [e for e in view.commands._sim.event_bus.events if e.get("type") == "lair_hunt"]
    assert [e["phase"] for e in events] == ["called"] and events[0]["time_ms"] == 125_000


@pytest.mark.parametrize("roll, fires", [(0.0599, True), (0.0601, False)])
def test_ramp_scales_initiative_at_five_minutes(monkeypatch, roll, fires):
    """At 5:00 a warrior's per-evaluation probability is 0.12 x 1.0 x 0.5 = 0.06."""
    monkeypatch.setattr(lh, "initiative_roll", lambda hero_id, bucket: roll)
    castle = _Castle()
    heroes = _party(6, level=3)
    view = _view(heroes, [_Lair()], castle, bus=_Bus())
    ai = _ai()
    leader = heroes[0]
    assert leader.hero_class == "warrior"
    assert lh.tick(ai, leader, view, 300_000) is fires
    assert (getattr(leader, "_lair_hunt", None) is not None) is fires


@pytest.mark.parametrize("difficulty", [lh.DIFFICULTY_NORMAL, lh.DIFFICULTY_HARD])
@pytest.mark.parametrize("potions", [0, 1])
def test_lone_level_one_hero_is_never_solo_ready(difficulty, potions):
    lairs = [
        _Lair("camp", "goblin_camp", hp=325, interval=6.0),
        _Lair("den", "wolf_den", hp=325, interval=5.5),
        _Lair("nest", "spider_nest", hp=325, interval=5.0),
        _Lair("crypt", "skeleton_crypt", size=(3, 3), hp=400, interval=8.0),
        _Lair("bandits", "bandit_camp", size=(3, 3), hp=400, interval=7.5),
    ]
    for cls in ("warrior", "ranger", "rogue", "wizard"):
        rookie = _Hero(f"{cls}1", cls, level=1, potions=potions)
        for lair in lairs:
            verdict = lh.assess([rookie], lair, (), difficulty)
            assert verdict.ratio < lh.SOLO_RATIO, (cls, lair.building_type, verdict)
            assert verdict.ratio < lh.READY_RATIO, (cls, lair.building_type, verdict)


def test_lone_level_one_hero_calls_no_hunt_early(always_roll):
    """No recruits around: no solo plan, no one-hero muster (a party needs >= 2)."""
    castle = _Castle()
    rookie = _Hero("rookie", "warrior", x=12 * TILE_SIZE, y=9.5 * TILE_SIZE, level=1)
    lairs = [_Lair("camp", "goblin_camp"), _den(gx=40), _Lair("nest", "spider_nest", gx=30, interval=5.0)]
    view = _view([rookie], lairs, castle, bus=_Bus())
    ai = _ai()
    for now in (125_000, 300_000, 480_000):
        assert lh.tick(ai, rookie, view, now) is False
    reg = ai._lair_hunt_registry
    assert reg.hunts == [] and getattr(rookie, "_lair_hunt", None) is None
    assert reg.stats.get("roll_hits", 0) == 3 and reg.stats.get("no_plan", 0) == 3
    assert lh.plan_hunt(ai, reg, rookie, view, 300_000) is None


def test_real_level_one_heroes_need_a_party_for_the_softest_lair():
    """Real Hero entities at hire level: alone never ready; the model wants company."""
    from game.entities.hero import Hero

    den = _den()
    rookies = [Hero(0.0, 0.0, hero_class="warrior", hero_id=f"r{i}", name=f"R{i}") for i in range(5)]
    assert all(int(getattr(h, "level", 1)) == 1 for h in rookies)
    assert lh.assess(rookies[:1], den).ratio < lh.READY_RATIO
    ratios = [lh.assess(rookies[:n], den).ratio for n in range(1, 6)]
    assert ratios == sorted(ratios)  # each extra member only helps


def _marching_party(ai, view, heroes, now):
    for hero in heroes:
        lh.tick(ai, hero, view, now)
    hunt = heroes[0]._lair_hunt
    assert hunt is not None and hunt.phase == "muster"
    for hero in list(hunt.members.values()):
        _arrive(hero)
    lh.tick(ai, heroes[0], view, now + 1_000)
    assert hunt.phase == "march"
    return hunt


def test_early_hunt_answers_castle_recall_inside_the_opening_grace(always_roll):
    from ai import task_router

    assert task_router._RECALL_RESIST_OPENING_GRACE_MS == 150_000
    castle = _Castle()
    lair = _den(gx=80)
    heroes = _party(6, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    hunt = _marching_party(ai, view, heroes, 125_000)
    first, second = list(hunt.members.values())[:2]
    for member in (first, second):
        member.x, member.y = 60 * TILE_SIZE, 9 * TILE_SIZE  # far afield (> 10 tiles)
    assert lh.recall_commitment(first)["kind"] == "lair_hunt"
    calls = []
    ai2 = _ai(calls)
    # 2:10 — inside the wk169 opening grace: the castle recall wins (defense first),
    # and the member keeps a resume note.
    assert task_router._recall_gate(ai2, first, view, castle, 130_000, recall_kind="castle") is False
    assert first._recall_resume["kind"] == "lair_hunt"
    assert (first.hero_id, "resist_recall") not in calls
    # 2:31 — past the grace, far from a healthy castle: resists like any commitment.
    assert task_router._recall_gate(ai2, second, view, castle, 151_000, recall_kind="castle") is True
    assert (second.hero_id, "resist_recall") in calls


def test_threatened_castle_blocks_an_early_call(always_roll):
    castle = _Castle()
    castle.threatened = True
    heroes = _party(6, level=3)
    view = _view(heroes, [_Lair()], castle, bus=_Bus())
    ai = _ai()
    for now in (125_000, 180_000, 300_000):
        for hero in heroes:
            assert lh.tick(ai, hero, view, now) is False
    assert ai._lair_hunt_registry.hunts == []
