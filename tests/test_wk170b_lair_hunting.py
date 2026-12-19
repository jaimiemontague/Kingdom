"""WK170b: natural lair-hunting drive (ai/lair_hunting.py).

Pins: affinity/readiness scoring determinism, bounty/quest/chain supremacy (a
committed hero is never poached, a player-claimed lair is never hunted), defense
supremacy (a threatened base suppresses hunts, a critical castle recalls them),
deterministic banding (muster -> march -> assault -> cleared), the muster timeout
paths, the wk161 recall-resist contract for marching parties, and the
opening-window inertness that keeps the WK67 digest byte-identical.
"""
from __future__ import annotations

import ast
import copy
from math import hypot
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai import lair_hunting as lh
from config import TILE_SIZE
from game.entities.hero import HeroState

_REPO = Path(__file__).resolve().parents[1]
T0 = 20 * 60_000  # well past the ramp (WK174: starts 2:00, full at 8:00)

# The hunt state machine is tested against a FIXED threat table (the pre-wk175
# monster HP); monster HP itself is balance (config.py) and is measured with
# tools/raid_pressure_probe.py. Import this fixture by name to use it elsewhere.
_FIXTURE_MONSTER_HP = {
    "goblin": 40.0, "wolf": 30.0, "skeleton": 55.0, "skeleton_archer": 40.0,
    "spider": 18.0, "bandit": 42.0, "goblin_warchief": 80.0, "bandit_lord": 300.0,
    "demon_overlord": 500.0, "dragon": 650.0,
}


@pytest.fixture(autouse=True)
def _fixed_threat_table(monkeypatch):
    for name, hp in _FIXTURE_MONSTER_HP.items():
        base = lh._ENEMY_BASE.get(name)
        if base is not None:
            monkeypatch.setitem(lh._ENEMY_BASE, name, (hp, base[1], base[2]))


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------

class _Hero:
    def __init__(self, hid, cls="warrior", x=0.0, y=0.0, *, level=1, hp=None, attack=None,
                 defense=None, potions=0):
        self.hero_id = hid
        self.name = hid.title()
        self.hero_class = cls
        self.x = float(x)
        self.y = float(y)
        self.level = int(level)
        self.max_hp = 60 + 20 * (self.level - 1)
        self.hp = self.max_hp if hp is None else int(hp)
        self.attack = (10 + 2 * (self.level - 1)) if attack is None else int(attack)
        self.defense = (5 + (self.level - 1)) if defense is None else int(defense)
        self.attack_cooldown_max = 1000
        self.attack_range = TILE_SIZE * 1.5
        self.potions = int(potions)
        self.potion_heal_amount = 50
        self.state = HeroState.IDLE
        self.target = None
        self.target_position = None
        self.is_alive = True
        self.is_inside_building = False
        self.layer = 0
        self.home_building = None
        self.pending_llm_decision = False
        self.hunger_urgent = False
        self.wants_rest = False
        self.decisions = []

    @property
    def health_percent(self):
        return float(self.hp) / float(self.max_hp)

    def distance_to(self, x, y):
        return hypot(self.x - float(x), self.y - float(y))

    def set_target_position(self, x, y):
        self.target_position = (float(x), float(y))
        self.state = HeroState.MOVING

    def should_go_home_to_rest(self):
        return bool(self.wants_rest)


class _Lair:
    is_lair = True

    def __init__(self, key="lair-1", btype="goblin_camp", gx=60, gy=8, size=(2, 2), hp=325, interval=6.0):
        self.entity_id = key
        self.building_type = btype
        self.grid_x = gx
        self.grid_y = gy
        self.size = size
        self.center_x = (gx + size[0] / 2.0) * TILE_SIZE
        self.center_y = (gy + size[1] / 2.0) * TILE_SIZE
        self.x = self.center_x
        self.y = self.center_y
        self.hp = hp
        self.max_hp = hp
        self.spawn_interval_sec = interval
        self.threat_level = 1
        self.layer = 0


def _den(**kw):
    """A wolf den: two level-3 heroes clear it (READY), one cannot (muster)."""
    return _Lair(kw.pop("key", "den"), "wolf_den", interval=5.5, **kw)


class _Castle:
    building_type = "castle"

    def __init__(self, gx=10, gy=8):
        self.grid_x = gx
        self.grid_y = gy
        self.size = (3, 3)
        self.center_x = (gx + 1.5) * TILE_SIZE
        self.center_y = (gy + 1.5) * TILE_SIZE
        self.hp = 1000
        self.max_hp = 1000
        self.is_under_attack = False
        self.threatened = False
        self.layer = 0


class _Enemy:
    def __init__(self, etype, x, y, attack_power, hp=40, **kw):
        self.enemy_type = etype
        self.x = float(x)
        self.y = float(y)
        self.attack_power = attack_power
        self.hp = hp
        self.max_hp = hp
        self.is_alive = True
        self.layer = 0
        for k, v in kw.items():
            setattr(self, k, v)


class _Bus:
    def __init__(self):
        self.events = []

    def emit(self, event):
        self.events.append(dict(event))


def _ai(calls=None):
    from ai.behaviors import bounty_pursuit

    calls = [] if calls is None else calls

    def _record(hero, **kw):
        calls.append((getattr(hero, "hero_id", ""), kw.get("action")))

    return SimpleNamespace(
        record_decision=_record,
        set_intent=lambda hero, intent: setattr(hero, "intent", intent),
        defense_behavior=SimpleNamespace(building_threatened=lambda view, b, r: bool(getattr(b, "threatened", False))),
        bounty_behavior=bounty_pursuit,
    )


def _view(heroes, lairs, castle, *, enemies=(), bounties=(), quests=(), chains=(), bus=None):
    commands = SimpleNamespace(_sim=SimpleNamespace(event_bus=bus)) if bus is not None else None
    return SimpleNamespace(world=None, heroes=list(heroes), enemies=list(enemies),
                           buildings=[castle, *lairs], bounties=list(bounties), quests=tuple(quests),
                           quest_chains=tuple(chains), castle=castle, pois=[], commands=commands)


def _party(n=4, level=3, x0=12.0):
    classes = ("warrior", "ranger", "warrior", "ranger", "rogue", "wizard")
    return [_Hero(f"h{i + 1}", classes[i % len(classes)], x=(x0 + i) * TILE_SIZE, y=9.5 * TILE_SIZE, level=level)
            for i in range(n)]


def _arrive(hero):
    """Simulate movement reaching the published target position."""
    if hero.target_position is not None:
        hero.x, hero.y = hero.target_position
    hero.target_position = None
    hero.state = HeroState.IDLE


@pytest.fixture
def always_roll(monkeypatch):
    monkeypatch.setattr(lh, "initiative_roll", lambda hero_id, bucket: 0.0)


@pytest.fixture(autouse=True)
def _enabled(monkeypatch):
    monkeypatch.setattr(lh, "LAIR_HUNT_ENABLED", True)


# ---------------------------------------------------------------------------
# Scoring: affinity, ramp, readiness, difficulty (pure + deterministic)
# ---------------------------------------------------------------------------

def test_class_affinity_matches_roster_and_ramp_is_eventual():
    aff = {c: lh.class_affinity(SimpleNamespace(hero_class=c)) for c in ("warrior", "ranger", "rogue", "wizard", "cleric")}
    assert aff["warrior"] == aff["ranger"] == 1.0
    assert 0.0 < aff["wizard"] < aff["rogue"] < 1.0
    assert aff["cleric"] == 0.0
    assert lh.class_affinity(SimpleNamespace(hero_class="peasant")) == 0.0
    # WK174 owner directive: zero before 2:00, linear to full at 8:00.
    assert lh.HUNT_RAMP_START_MS == 120_000
    assert lh.HUNT_RAMP_FULL_MS == 480_000
    assert lh.hunt_ramp(0) == 0.0
    assert lh.hunt_ramp(119_999) == 0.0
    assert lh.hunt_ramp(lh.HUNT_RAMP_START_MS - 1) == 0.0
    assert lh.hunt_ramp(120_000) == 0.0  # the drive opens at 2:00 with zero desire
    assert lh.hunt_ramp(300_000) == pytest.approx(0.5, abs=1e-9)  # 5:00
    mid = (lh.HUNT_RAMP_START_MS + lh.HUNT_RAMP_FULL_MS) // 2
    assert mid == 300_000
    assert lh.hunt_ramp(480_000) == 1.0  # 8:00
    assert lh.hunt_ramp(lh.HUNT_RAMP_FULL_MS) == 1.0
    assert lh.hunt_ramp(18 * 60_000) == 1.0
    assert lh.hunt_ramp(10 * lh.HUNT_RAMP_FULL_MS) == 1.0


def test_assessment_is_deterministic_and_monotonic():
    lair = _Lair()
    party3 = _party(3, level=3)
    a1 = lh.assess(party3, lair)
    a2 = lh.assess(copy.deepcopy(party3), copy.deepcopy(lair))
    assert a1 == a2  # frozen dataclass equality: bit-identical inputs -> identical verdict
    assert lh.assess(_party(4, level=3), lair).ratio > a1.ratio > lh.assess(_party(2, level=3), lair).ratio
    assert lh.assess(_party(3, level=5), lair).ratio > a1.ratio
    easy = lh.assess(party3, lair, (), lh.DIFFICULTY_EASY)
    hard = lh.assess(party3, lair, (), lh.DIFFICULTY_HARD)
    assert easy.ratio > a1.ratio > hard.ratio
    defenders = [_Enemy("goblin", lair.center_x, lair.center_y, 14) for _ in range(4)]
    assert lh.assess(party3, lair, defenders).ratio < a1.ratio


def test_readiness_level1_on_hard_never_suicides_veteran_on_easy_goes_alone():
    crypt = _Lair("crypt", "skeleton_crypt", size=(3, 3), hp=400, interval=8.0)
    rookie = _Hero("rookie", "warrior", level=1)
    verdict = lh.assess([rookie], crypt, (), lh.DIFFICULTY_HARD)
    assert verdict.ratio < lh.ABORT_RATIO  # not even close
    camp = _Lair("camp", "goblin_camp")
    veteran = _Hero("vet", "warrior", level=6, attack=24, defense=13, potions=2)
    assert lh.assess([veteran], camp, (), lh.DIFFICULTY_EASY).ratio >= lh.SOLO_RATIO
    # The same veteran on NORMAL needs company: the model scales with difficulty.
    assert lh.assess([veteran], camp, (), lh.DIFFICULTY_NORMAL).ratio < lh.SOLO_RATIO


def test_assessment_accepts_real_hero_entities():
    from game.entities.hero import Hero

    heroes = [Hero(0.0, 0.0, hero_class="warrior", hero_id=f"rh{i}", name=f"R{i}") for i in range(3)]
    verdict = lh.assess(heroes, _Lair())
    assert verdict.party_size == 3 and verdict.ratio > 0.0 and verdict.pool >= 3 * 60


def test_difficulty_is_read_off_the_monsters():
    assert lh.infer_difficulty([]) == lh.DIFFICULTY_NORMAL
    normal = [_Enemy("goblin", 0, 0, 14), _Enemy("wolf", 0, 0, 6)]
    easy = [_Enemy("goblin", 0, 0, 10), _Enemy("wolf", 0, 0, 4), _Enemy("spider", 0, 0, 3)]
    hard = [_Enemy("goblin", 0, 0, 18), _Enemy("wolf", 0, 0, 8)]
    assert lh.infer_difficulty(normal).level == "normal"
    assert lh.infer_difficulty(easy).level == "easy"
    assert lh.infer_difficulty(hard).level == "hard"
    boss = _Enemy("goblin", 0, 0, 99, is_boss=True)
    dead = _Enemy("goblin", 0, 0, 99)
    dead.is_alive = False
    assert lh.infer_difficulty([boss, dead, *normal]).level == "normal"


def test_initiative_roll_is_seeded_and_stateless():
    from game.sim.determinism import get_sim_seed, set_sim_seed

    original = get_sim_seed()
    try:
        set_sim_seed(3)
        a = [lh.initiative_roll("h1", b) for b in range(50)]
        b = [lh.initiative_roll("h1", b) for b in range(50)]
        assert a == b and all(0.0 <= x < 1.0 for x in a)
        assert len(set(a)) > 40  # varies by bucket
        set_sim_seed(11)
        assert [lh.initiative_roll("h1", b) for b in range(50)] != a
    finally:
        set_sim_seed(original)


def test_party_cap_is_half_the_martial_kingdom():
    castle = _Castle()
    assert lh.party_cap(_view(_party(4), [], castle)) == 2
    assert lh.party_cap(_view(_party(10), [], castle)) == 5
    clerics = [_Hero(f"c{i}", "cleric") for i in range(6)]
    assert lh.party_cap(_view(_party(2) + clerics, [], castle)) == 1


# ---------------------------------------------------------------------------
# Opening-window inertness (WK67 digest rail)
# ---------------------------------------------------------------------------

def test_tick_is_inert_before_the_ramp(always_roll):
    castle = _Castle()
    heroes = _party(4, level=9)
    lair = _Lair()
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    snapshots = [copy.deepcopy(h.__dict__) for h in heroes]
    # WK174: the gate is 2:00 (120_000 ms); 150_000 is now past it.
    for now in (0, 5_000, 60_000, 119_999, lh.HUNT_RAMP_START_MS - 1):
        for hero in heroes:
            assert lh.tick(ai, hero, view, now) is False
    assert not hasattr(ai, "_lair_hunt_registry")
    assert [h.__dict__ for h in heroes] == snapshots
    assert view.commands._sim.event_bus.events == []
    assert all(lh.recall_commitment(h) is None and not lh.member_defers_need(h, castle) for h in heroes)


def test_digest_rail_gate_is_the_first_statement_and_outlives_the_digest_window():
    tree = ast.parse((_REPO / "ai" / "lair_hunting.py").read_text(encoding="utf-8-sig"))
    tick = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "tick")
    body = [s for s in tick.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    first = body[0]
    assert isinstance(first, ast.If) and "HUNT_RAMP_START_MS" in ast.unparse(first.test)
    assert isinstance(first.body[0], ast.Return)
    # The WK67 digest runs 300 ticks at 1/60 s = 5 sim-s; the gate (WK174: 2:00) is
    # 24x later, so the digest window never reaches past the first statement.
    digest_window_ms = 300 * 1000 // 60
    assert digest_window_ms == 5_000
    assert lh.HUNT_RAMP_START_MS == 120_000
    assert lh.HUNT_RAMP_START_MS >= 20 * digest_window_ms
    router_src = (_REPO / "ai" / "task_router.py").read_text(encoding="utf-8-sig")
    assert "lair_hunting.tick(ai, hero, view, int(sim_now_ms()))" in router_src


# ---------------------------------------------------------------------------
# Banding: muster -> march -> assault -> cleared (deterministic)
# ---------------------------------------------------------------------------

def _run_banding_scenario():
    castle = _Castle()
    lair = _Lair()
    heroes = _party(6, level=3)
    bus = _Bus()
    view = _view(heroes, [lair], castle, bus=bus)
    calls = []
    ai = _ai(calls)
    now = T0
    leader = heroes[0]
    assert lh.tick(ai, leader, view, now) is True
    hunt = leader._lair_hunt
    assert hunt.phase == "muster" and not hunt.solo
    assert leader.target["type"] == lh.HUNT_TARGET_TYPE and leader.target["leg"] == "muster"
    for hero in heroes[1:]:
        lh.tick(ai, hero, view, now)
    joined = [h.hero_id for h in heroes if getattr(h, "_lair_hunt", None) is hunt]
    assert len(joined) == lh.party_cap(view) == 3  # half of 6 martial heroes
    # Arrive at the muster; the arrived party clears READY_RATIO -> depart.
    for hero in heroes:
        if getattr(hero, "_lair_hunt", None) is hunt:
            _arrive(hero)
    now += 1_000
    lh.tick(ai, leader, view, now)
    trace = [hunt.phase]
    if hunt.phase == "muster":
        return trace, bus, calls, hunt, heroes, lair, ai, view, now
    assert all(h.target["leg"] == "march" for h in hunt.members.values())
    for hero in hunt.members.values():
        _arrive(hero)
    now += 1_000
    lh.tick(ai, leader, view, now)
    trace.append(hunt.phase)
    assert hunt.phase == "assault"
    assert all(h.target is lair for h in hunt.members.values())
    lair.hp = 0
    now += 1_000
    lh.tick(ai, leader, view, now)
    trace.append(hunt.outcome)
    return trace, bus, calls, hunt, heroes, lair, ai, view, now


def _strip(events):
    return [(e.get("type"), e.get("phase"), e.get("motive"), tuple(e.get("member_ids", ())), e.get("outcome"))
            for e in events]


def test_banding_assembles_departs_assaults_and_clears_deterministically(always_roll):
    trace, bus, calls, hunt, heroes, lair, ai, view, now = _run_banding_scenario()
    assert trace == ["march", "assault", "cleared"]
    phases = [e["phase"] for e in bus.events if e.get("type") == "lair_hunt"]
    assert phases == ["called", "joined", "joined", "departed", "assault", "ended"]
    assert any(e.get("type") == "motive_changed" and e.get("motive") == "lair_hunt" for e in bus.events)
    reg = ai._lair_hunt_registry
    assert reg.hunts == [] and reg.history[-1]["outcome"] == "cleared" and reg.history[-1]["peak_size"] == 3
    for hero in heroes:
        assert getattr(hero, "_lair_hunt", None) is None
    members = [h for h in heroes if h.hero_id in reg.hero_ready_ms]
    assert len(members) == 3 and all(h.state == HeroState.IDLE and h.target is None for h in members)
    assert reg.global_ready_ms == now + lh.GLOBAL_COOLDOWN_MS
    assert lair.entity_id not in reg.lair_ready_ms  # a cleared lair needs no cooldown
    # Determinism: a fresh replay yields the identical event + decision trace.
    trace2, bus2, calls2, *_ = _run_banding_scenario()
    assert trace2 == trace and _strip(bus2.events) == _strip(bus.events) and calls2 == calls


def test_strong_hero_goes_alone(always_roll):
    castle = _Castle()
    den = _Lair("den", "wolf_den", interval=5.5)
    vet = _Hero("vet", "ranger", x=12 * TILE_SIZE, y=9 * TILE_SIZE, level=8, attack=26, defense=14, potions=3)
    view = _view([vet], [den], castle, bus=_Bus())
    ai = _ai()
    assert lh.tick(ai, vet, view, T0) is True
    hunt = vet._lair_hunt
    assert hunt.solo and hunt.phase == "march" and vet.target["leg"] == "march"


def test_muster_timeout_disbands_when_nobody_comes(always_roll):
    castle = _Castle()
    lair = _Lair()
    heroes = _party(6, level=3)
    leader = heroes[0]
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    # A muster is called only if recruits exist at plan time; they are free at call
    # time, then all go busy (meal trips) so nobody joins.
    assert lh.tick(ai, leader, view, T0) is True
    hunt = leader._lair_hunt
    for busy in heroes[1:]:
        busy.state = HeroState.MOVING
        busy.target = {"type": "buy_meal"}
        lh.tick(ai, busy, view, T0)
    assert list(hunt.members) == [leader.hero_id]
    _arrive(leader)
    now = T0 + 1_000
    lh.tick(ai, leader, view, now)
    assert hunt.phase == "muster"
    now = T0 + lh.MUSTER_TIMEOUT_MS + 1
    lh.tick(ai, leader, view, now)
    assert hunt.ended and hunt.outcome == "disbanded_undermanned"
    reg = ai._lair_hunt_registry
    assert reg.lair_ready_ms[lair.entity_id] == now + lh.LAIR_FAIL_COOLDOWN_MS
    assert leader._lair_hunt is None and leader.target is None and leader.state == HeroState.IDLE
    # Cooldowns: neither the hero nor the kingdom calls another hunt straight away.
    assert lh.tick(ai, leader, view, now + 1) is False


def test_outmatched_party_aborts_at_staging(always_roll):
    castle = _Castle()
    lair = _Lair()
    heroes = _party(6, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    lh.tick(ai, heroes[0], view, T0)
    hunt = heroes[0]._lair_hunt
    for hero in heroes[1:]:
        lh.tick(ai, hero, view, T0)
    for hero in list(hunt.members.values()):
        _arrive(hero)
    lh.tick(ai, heroes[0], view, T0 + 1_000)
    assert hunt.phase == "march"
    # A warband now camps at the lair: the staging re-assessment calls it off.
    view.enemies = [_Enemy("goblin", lair.center_x, lair.center_y, 14) for _ in range(12)]
    for hero in list(hunt.members.values()):
        _arrive(hero)
    ai._lair_hunt_registry.difficulty_ms = -10**9
    lh.tick(ai, heroes[0], view, T0 + 2_000)
    assert hunt.ended and hunt.outcome == "aborted_outmatched_at_staging"
    assert ai._lair_hunt_registry.lair_ready_ms[lair.entity_id] > T0


# ---------------------------------------------------------------------------
# Supremacy: player levers and commitments are never poached
# ---------------------------------------------------------------------------

def _bounty(lair=None, *, bounty_type="attack_lair", bid=7):
    return SimpleNamespace(bounty_id=bid, bounty_type=bounty_type, target=lair, claimed=False,
                           is_valid=lambda b, e: True, x=0.0, y=0.0)


def test_committed_heroes_are_never_recruited(always_roll):
    castle = _Castle()
    lair = _den()
    leader, bounty_hero, chain_hero, quest_hero, free = _party(5, level=3)
    bounty = _bounty(None, bounty_type="explore", bid=11)
    bounty_hero.state = HeroState.IDLE
    bounty_hero.target = {"type": "bounty", "bounty_id": 11, "bounty_type": "explore", "bounty_ref": bounty}
    bounty_hero._bounty_commit_until_ms = T0 + 60_000
    chain = {"chain_id": 3, "chain_type": "blackbanners_toll", "name": "Toll", "status": "active",
             "assigned_hero_id": chain_hero.hero_id, "current_phase_id": "p1", "phases": ()}
    quest = SimpleNamespace(quest_id=5, quest_type="find_poi", target="poi-1", accepted_by=quest_hero.hero_id,
                            is_open=False)
    view = _view([leader, bounty_hero, chain_hero, quest_hero, free], [lair], castle,
                 bounties=[bounty], chains=[chain], quests=[quest], bus=_Bus())
    ai = _ai()
    for h in (leader, bounty_hero, chain_hero, quest_hero, free):
        lh.tick(ai, h, view, T0)
    hunt = leader._lair_hunt
    assert hunt is not None
    assert set(hunt.members) == {leader.hero_id, free.hero_id}
    assert bounty_hero.target["type"] == "bounty"
    for h in (bounty_hero, chain_hero, quest_hero):
        assert getattr(h, "_lair_hunt", None) is None


def test_member_who_takes_a_bounty_is_released_from_the_party(always_roll):
    castle = _Castle()
    lair = _den()
    heroes = _party(4, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    for h in heroes:
        lh.tick(ai, h, view, T0)
    hunt = heroes[0]._lair_hunt
    joiner = next(h for h in hunt.members.values() if h is not heroes[0])
    bounty = _bounty(None, bounty_type="explore", bid=21)
    view.bounties = [bounty]
    joiner.target = {"type": "bounty", "bounty_id": 21, "bounty_type": "explore", "bounty_ref": bounty}
    joiner._bounty_commit_until_ms = T0 + 60_000
    lh.tick(ai, heroes[0], view, T0 + 500)
    assert joiner.hero_id not in hunt.members and getattr(joiner, "_lair_hunt", None) is None
    assert joiner.target["type"] == "bounty"  # untouched: the bounty owns this hero


def test_player_claimed_lair_is_never_hunted_and_a_muster_yields(always_roll):
    castle = _Castle()
    lair = _den()
    heroes = _party(4, level=3)
    ai = _ai()
    # attack_lair bounty on the only lair -> no plan
    view = _view(heroes, [lair], castle, bounties=[_bounty(lair)], bus=_Bus())
    reg = lh._registry(ai, T0)
    assert lh.plan_hunt(ai, reg, heroes[0], view, T0) is None
    # raid_lair quest (open or accepted) on it -> no plan
    quest = SimpleNamespace(quest_id=9, quest_type="raid_lair", target=lair.entity_id, accepted_by=None, is_open=True)
    view = _view(heroes, [lair], castle, quests=[quest], bus=_Bus())
    assert lh.plan_hunt(ai, reg, heroes[0], view, T0) is None
    # chain targeting it -> no plan
    chain = {"chain_id": 4, "status": "active", "assigned_hero_id": "someone-else", "target_id": lair.entity_id}
    view = _view(heroes, [lair], castle, chains=[chain], bus=_Bus())
    assert lh.plan_hunt(ai, reg, heroes[0], view, T0) is None
    # A muster already forming yields when the player places a bounty on its lair.
    view = _view(heroes, [lair], castle, bus=_Bus())
    for h in heroes:
        lh.tick(ai, h, view, T0)
    hunt = heroes[0]._lair_hunt
    assert hunt is not None and hunt.phase == "muster"
    view.bounties = [_bounty(lair)]
    lh.tick(ai, heroes[0], view, T0 + 500)
    assert hunt.ended and hunt.outcome == "yielded_to_player"
    assert all(getattr(h, "_lair_hunt", None) is None for h in heroes)


# ---------------------------------------------------------------------------
# Defense supremacy
# ---------------------------------------------------------------------------

def test_threatened_base_suppresses_hunts_and_pauses_musters(always_roll):
    castle = _Castle()
    lair = _den()
    heroes = _party(4, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    castle.threatened = True
    for h in heroes:
        assert lh.tick(ai, h, view, T0) is False
    assert ai._lair_hunt_registry.hunts == []
    # Threat clears: a muster forms; a new threat pauses it (no departure, deadline slides).
    castle.threatened = False
    for h in heroes:
        lh.tick(ai, h, view, T0 + 6_000)
    hunt = heroes[0]._lair_hunt
    assert hunt is not None and hunt.phase == "muster"
    deadline = hunt.muster_deadline_ms
    for hero in list(hunt.members.values()):
        _arrive(hero)
    castle.threatened = True
    lh.tick(ai, heroes[0], view, T0 + 7_000)
    lh.tick(ai, heroes[0], view, T0 + 9_000)
    assert hunt.phase == "muster" and hunt.muster_deadline_ms == deadline + 3_000
    # A critical castle recalls every hunt outright.
    castle.hp = 400
    lh.tick(ai, heroes[0], view, T0 + 10_000)
    assert hunt.ended and hunt.outcome == "recalled_castle_critical"


def test_home_threat_blocks_enlisting(always_roll):
    castle = _Castle()
    lair = _Lair()
    heroes = _party(4, level=3)
    guild = SimpleNamespace(building_type="warrior_guild", center_x=0.0, center_y=0.0, threatened=True)
    heroes[0].home_building = guild
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    assert lh.tick(ai, heroes[0], view, T0) is False


def test_marching_party_obeys_the_wk161_recall_contract(always_roll, monkeypatch):
    from ai import task_router

    castle = _Castle()
    lair = _den(gx=80)
    heroes = _party(4, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    for h in heroes:
        lh.tick(ai, h, view, T0)
    hunt = heroes[0]._lair_hunt
    member = heroes[0]
    # Muster phase: no commitment -> the castle recall wins (defense first).
    assert lh.recall_commitment(member) is None
    assert task_router._recall_gate(ai, member, view, castle, T0, recall_kind="castle") is False
    for hero in list(hunt.members.values()):
        _arrive(hero)
    lh.tick(ai, member, view, T0 + 1_000)
    assert hunt.phase == "march"
    # Far from a healthy castle: resists like a bounty, announces once.
    member.x, member.y = 60 * TILE_SIZE, 9 * TILE_SIZE
    member.state = HeroState.MOVING
    commitment = lh.recall_commitment(member)
    assert commitment["kind"] == "lair_hunt"
    calls = []
    ai2 = _ai(calls)
    assert task_router._recall_gate(ai2, member, view, castle, T0 + 2_000, recall_kind="castle") is True
    assert (member.hero_id, "resist_recall") in calls
    # Local to the castle, or castle critical: recalled (with a resume note).
    near = next(h for h in hunt.members.values() if h is not member)
    near.x, near.y = 14 * TILE_SIZE, 9 * TILE_SIZE
    assert task_router._recall_gate(ai2, near, view, castle, T0 + 2_000, recall_kind="castle") is False
    assert near._recall_resume["kind"] == "lair_hunt"
    castle.hp = 400
    assert task_router._recall_gate(ai2, member, view, castle, T0 + 2_000, recall_kind="castle") is False


def test_marching_member_defers_a_new_meal_far_from_the_stand(always_roll):
    castle = _Castle()
    lair = _den(gx=80)
    heroes = _party(4, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    for h in heroes:
        lh.tick(ai, h, view, T0)
    hunt = heroes[0]._lair_hunt
    stand = SimpleNamespace(center_x=castle.center_x, center_y=castle.center_y)
    assert lh.member_defers_need(heroes[0], stand) is False  # muster: no deferral
    for hero in list(hunt.members.values()):
        _arrive(hero)
    lh.tick(ai, heroes[0], view, T0 + 1_000)
    heroes[0].x = 60 * TILE_SIZE
    assert lh.member_defers_need(heroes[0], stand) is True
    heroes[0].hp = int(heroes[0].max_hp * 0.4)
    assert lh.member_defers_need(heroes[0], stand) is False  # wounded: eat/heal as usual


def test_kill_switch_disables_the_drive(always_roll, monkeypatch):
    monkeypatch.setattr(lh, "LAIR_HUNT_ENABLED", False)
    castle = _Castle()
    heroes = _party(4, level=3)
    view = _view(heroes, [_Lair()], castle, bus=_Bus())
    ai = _ai()
    assert all(lh.tick(ai, h, view, T0) is False for h in heroes)
    assert not hasattr(ai, "_lair_hunt_registry")


# ---------------------------------------------------------------------------
# Assault geometry: never pin a melee hero on a 3x3 corner (probe-soak bug)
# ---------------------------------------------------------------------------

def test_assault_tile_avoids_out_of_reach_corners(monkeypatch):
    import game.systems.pathfinding as pathfinding

    crypt = _Lair("crypt", "skeleton_crypt", gx=10, gy=10, size=(3, 3), hp=400, interval=8.0)
    footprint = {(x, y) for x in range(10, 13) for y in range(10, 13)}
    monkeypatch.setattr(pathfinding, "blocked_tiles_for", lambda buildings: set(footprint))
    world = SimpleNamespace(width=64, height=64, is_walkable=lambda gx, gy: True)
    view = SimpleNamespace(world=world, buildings=[crypt])
    # Melee hero standing exactly on the bottom-left diagonal corner tile (9, 13).
    hero = _Hero("m1", "warrior", x=9 * TILE_SIZE + 16, y=13 * TILE_SIZE + 16)
    assert not lh._in_strike_reach(hero, crypt)  # 2.83 tiles > 2.5 strike reach
    tile = lh._assault_tile(hero, crypt, view)
    assert tile is not None and tile != (9, 13)
    cx, cy = tile[0] * TILE_SIZE + 16, tile[1] * TILE_SIZE + 16
    assert hypot(cx - crypt.center_x, cy - crypt.center_y) <= lh._strike_reach_px(hero)
    # Deterministic: same inputs, same tile.
    assert lh._assault_tile(hero, crypt, view) == tile
    # A ranger reaches from anywhere on the ring (including corners).
    ranger = _Hero("r1", "ranger", x=hero.x, y=hero.y)
    ranger.attack_range = TILE_SIZE * 6
    assert lh._assault_tile(ranger, crypt, view) == (9, 13)


def test_planted_member_holds_and_strikes_in_reach(always_roll):
    castle = _Castle()
    lair = _den(gx=40)
    heroes = _party(4, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    for h in heroes:
        lh.tick(ai, h, view, T0)
    hunt = heroes[0]._lair_hunt
    for hero in list(hunt.members.values()):
        _arrive(hero)
    lh.tick(ai, heroes[0], view, T0 + 1_000)
    for hero in list(hunt.members.values()):
        _arrive(hero)
    lh.tick(ai, heroes[0], view, T0 + 2_000)
    assert hunt.phase == "assault"
    member = heroes[0]
    member.x, member.y = lair.center_x - 1.5 * TILE_SIZE, lair.center_y  # face tile: in reach
    member.state = HeroState.MOVING
    member.hp = int(member.max_hp * 0.55)
    member.potions = 1
    used = []
    member.use_potion = lambda: used.append(1) or True
    assert lh.tick(ai, member, view, T0 + 3_000) is True
    assert member.state == HeroState.IDLE and member.target is lair and member.target_position is None
    assert used == [1]  # planted heroes skip handle_fighting, so they drink here


# ---------------------------------------------------------------------------
# Discovery: only seen lairs are hunted; rangers track hidden ones
# ---------------------------------------------------------------------------

def _fog_world(monkeypatch, width=128, height=48):
    import game.systems.pathfinding as pathfinding
    from game.world import Visibility

    monkeypatch.setattr(pathfinding, "blocked_tiles_for", lambda buildings: set())
    grid = [[Visibility.UNSEEN for _ in range(width)] for _ in range(height)]
    world = SimpleNamespace(width=width, height=height, visibility=grid, is_walkable=lambda gx, gy: True)
    return world, Visibility


def _reveal(world, lair, Visibility):
    world.visibility[int(lair.center_y // TILE_SIZE)][int(lair.center_x // TILE_SIZE)] = Visibility.SEEN


def test_hidden_lair_is_tracked_by_a_ranger_and_scouted_when_too_strong(always_roll, monkeypatch):
    world, Visibility = _fog_world(monkeypatch)
    castle = _Castle()
    camp = _Lair(gx=90)  # goblin camp, hidden in fog
    heroes = _party(4, level=3)
    for h in heroes:
        h.hero_class = "warrior"
    view = _view(heroes, [camp], castle, bus=_Bus())
    view.world = world
    ai = _ai()
    # Warriors never track: no known lair -> no hunt.
    assert all(lh.tick(ai, h, view, T0) is False for h in heroes)
    ranger = _Hero("rgr", "ranger", x=13 * TILE_SIZE, y=9.5 * TILE_SIZE, level=3)
    view.heroes.append(ranger)
    assert lh.tick(ai, ranger, view, T0 + 6_000) is True
    hunt = ranger._lair_hunt
    assert hunt.phase == "track" and hunt.solo and ranger.target["leg"] == "track"
    assert lh.recall_commitment(ranger)["kind"] == "lair_hunt"  # far afield: committed
    # Arrive at the scout point (vision reveals the lair): an L3 ranger alone cannot
    # raze a goblin camp -> the lair is reported, not attacked.
    _arrive(ranger)
    _reveal(world, camp, Visibility)
    lh.tick(ai, ranger, view, T0 + 7_000)
    assert hunt.ended and hunt.outcome == "scouted"
    reg = ai._lair_hunt_registry
    assert camp.entity_id not in reg.lair_ready_ms  # known now; a muster may target it later
    phases = [e["phase"] for e in view.commands._sim.event_bus.events if e.get("type") == "lair_hunt"]
    assert phases == ["tracking", "tracked", "ended"]


def test_strong_tracker_turns_the_find_into_a_solo_hunt(always_roll, monkeypatch):
    world, Visibility = _fog_world(monkeypatch)
    castle = _Castle()
    den = _den(gx=90)
    ranger = _Hero("rgr", "ranger", x=13 * TILE_SIZE, y=9.5 * TILE_SIZE, level=8, attack=26, defense=14, potions=3)
    view = _view([ranger], [den], castle, bus=_Bus())
    view.world = world
    ai = _ai()
    assert lh.tick(ai, ranger, view, T0) is True
    hunt = ranger._lair_hunt
    assert hunt.phase == "track"
    _reveal(world, den, Visibility)  # spotted on the way
    lh.tick(ai, ranger, view, T0 + 1_000)
    assert hunt.phase == "march" and not hunt.ended and ranger.target["leg"] == "march"


def test_mustering_member_still_answers_a_new_player_bounty(always_roll, monkeypatch):
    import random

    from ai.behaviors import bounty_pursuit

    monkeypatch.setattr(bounty_pursuit, "sim_now_ms", lambda: T0 + 2_000)
    castle = _Castle()
    lair = _den()
    heroes = _party(4, level=3)
    view = _view(heroes, [lair], castle, bus=_Bus())
    ai = _ai()
    ai.bounty_pick_cooldown_ms = 2500
    ai.bounty_assign_ttl_ms = 15000
    ai._ai_rng = random.Random(3)
    for h in heroes:
        lh.tick(ai, h, view, T0)
    hunt = heroes[0]._lair_hunt
    member = heroes[0]
    _arrive(member)
    assert lh.tick(ai, member, view, T0 + 1_000) is True  # holding at the rally point
    assert member.target["type"] == lh.HUNT_TARGET_TYPE

    class _Bounty:
        bounty_id = 77
        bounty_type = "explore"
        reward = 200
        claimed = False
        target = None
        x, y = member.x + 3 * TILE_SIZE, member.y

        def is_available_for(self, name, now, ttl):
            return True

        def is_valid(self, buildings, enemies):
            return True

        def get_goal_position(self, buildings):
            return (self.x, self.y)

        def assign(self, name):
            self.assigned_to = name

    view.bounties = [_Bounty()]
    assert lh.tick(ai, member, view, T0 + 2_000) is True
    assert member.target["type"] == "bounty" and member.target["bounty_id"] == 77
    assert member.hero_id not in hunt.members and getattr(member, "_lair_hunt", None) is None
