"""WK174: hero regroup reflex (ai/behaviors/tactics.py).

Owner directive: "heroes too dumb, shouldnt be attacking the entire goblin party
1v10, should instead flee until more heroes are around".

Pins: the odds model (a level-1 hero vs a goblin war party is hopeless, a veteran
vs a spider pack is not; allies and towers raise the odds; monsters busy with a
building weigh less), the reflex (a hopeless engagement becomes a regroup toward
allies / the Castle, it re-engages once friends are around, it never flees a
threatened Castle, it respects the hunt module), stability (hysteresis, minimum
commitment, a hard cap on regroup time), the LLM seams (a "fight" answer cannot
force a hopeless solo charge, "retreat" still retreats, the fallback stops saying
"fight", the context odds are truthful), the kill switch, and the digest rail.
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai.basic_ai import BasicAI
from ai.behaviors import tactics
from config import TILE_SIZE
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.sim.timebase import set_sim_now_ms

_REPO = Path(__file__).resolve().parents[1]
T0 = 5 * 60_000  # well past the 10 s digest rail


# ---------------------------------------------------------------------------
# Fixtures / helpers (real Hero / Enemy entities, stub view)
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clock_and_switch(monkeypatch):
    monkeypatch.setattr(tactics, "REGROUP_ENABLED", True)
    set_sim_now_ms(T0)
    yield
    set_sim_now_ms(None)


def _hero(hid, x, y, *, cls="warrior", level=1, potions=0):
    hero = Hero(float(x), float(y), hero_class=cls, hero_id=hid, name=hid.title())
    for _ in range(level - 1):
        hero.level_up()
    hero.potions = int(potions)
    return hero


# Fixture monsters keep fixed HP (the pre-wk175 values) so these tests check the
# odds model's thresholds with known inputs; monster HP itself is balance
# (config.py, wk175) and is measured with tools/raid_pressure_probe.py.
_FIXTURE_HP = {"goblin": 40, "spider": 18}


def _goblins(n, x, y, *, target=None, etype="goblin"):
    out = []
    for i in range(n):
        enemy = Enemy(float(x) + (i % 3) * 10.0, float(y) + (i // 3) * 10.0, etype)
        if etype in _FIXTURE_HP:
            enemy.hp = enemy.max_hp = _FIXTURE_HP[etype]
        enemy.target = target
        out.append(enemy)
    return out


class _Castle:
    building_type = "castle"
    is_lair = False
    layer = 0

    def __init__(self, x=0.0, y=0.0, *, under_attack=False, hp=500):
        self.center_x = float(x)
        self.center_y = float(y)
        self.x, self.y = self.center_x, self.center_y
        self.grid_x = int(x // TILE_SIZE) - 1
        self.grid_y = int(y // TILE_SIZE) - 1
        self.size = (3, 3)
        self.hp = hp
        self.max_hp = 500
        self.is_under_attack = under_attack
        self.is_constructed = True


class _Guardhouse:
    building_type = "guardhouse"
    is_lair = False
    layer = 0
    arrow_damage = 12
    arrow_cooldown_sec = 2.0
    is_constructed = True

    def __init__(self, x, y):
        self.center_x, self.center_y = float(x), float(y)
        self.x, self.y = self.center_x, self.center_y
        self.grid_x, self.grid_y = int(x // TILE_SIZE), int(y // TILE_SIZE)
        self.size = (2, 2)
        self.hp = 250
        self.max_hp = 250
        self.attack_range = 8 * TILE_SIZE


def _view(heroes, enemies, castle=None, buildings=()):
    blds = list(buildings)
    if castle is not None and castle not in blds:
        blds.append(castle)
    return SimpleNamespace(heroes=tuple(heroes), enemies=tuple(enemies), buildings=tuple(blds), castle=castle,
                           world=None, commands=None, bounties=(), quests=(), quest_chains=(), pois=(),
                           player_gold=0, wave=0)


def _ai():
    return BasicAI(llm_brain=None)


def _engage(hero, enemy):
    hero.target = enemy
    hero.set_target_position(enemy.x, enemy.y)


def _tick(ai, hero, heroes, enemies, castle, now, buildings=()):
    set_sim_now_ms(now)
    return tactics.tick(ai, hero, _view(heroes, enemies, castle, buildings), now)


FAR_CASTLE = (200 * TILE_SIZE, 0.0)  # the wilds: the Castle is 200 tiles away


# ---------------------------------------------------------------------------
# Odds model
# ---------------------------------------------------------------------------

def test_level1_vs_goblin_war_party_is_hopeless_veteran_vs_spiders_is_fine():
    rookie = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=rookie)
    odds = tactics.assess_hero(rookie, [rookie], party)
    assert odds.verdict == "hopeless" and odds.ratio < tactics.HOPELESS_RATIO
    assert odds.threat_n == 8 and odds.allies_n == 0

    veteran = _hero("veteran", 0, 0, level=9)
    spiders = _goblins(5, 2 * TILE_SIZE, 0, target=veteran, etype="spider")
    vodds = tactics.assess_hero(veteran, [veteran], spiders)
    assert vodds.ratio >= tactics.FAVORABLE_RATIO, vodds

    one = _goblins(1, 2 * TILE_SIZE, 0, target=rookie)
    assert tactics.assess_hero(rookie, [rookie], one).ratio >= tactics.ENGAGE_RATIO


def test_model_is_deterministic_and_monotonic_in_pack_size():
    hero = _hero("h", 0, 0, level=3)
    ratios = []
    for n in range(1, 9):
        pack = _goblins(n, 2 * TILE_SIZE, 0, target=hero)
        a = tactics.assess_hero(hero, [hero], pack)
        b = tactics.assess_hero(hero, [hero], pack)
        assert a == b
        ratios.append(a.ratio)
    assert all(x > y for x, y in zip(ratios, ratios[1:])), ratios


def test_allies_and_towers_raise_the_odds_busy_monsters_weigh_less():
    hero = _hero("h", 0, 0)
    pack = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    alone = tactics.assess_hero(hero, [hero], pack)
    friends = [_hero(f"f{i}", -TILE_SIZE, i * 8.0) for i in range(11)]
    together = tactics.assess_hero(hero, [hero] + friends, pack)
    assert together.allies_n == 11 and together.ratio > alone.ratio
    assert together.ratio >= tactics.ENGAGE_RATIO

    tower = _Guardhouse(3 * TILE_SIZE, 0)
    towered = tactics.assess_hero(hero, [hero], pack, [tower])
    assert towered.tower_dps > 0 and towered.ratio > alone.ratio

    castle = _Castle(40 * TILE_SIZE, 0)
    busy = _goblins(8, 2 * TILE_SIZE, 0, target=castle)
    assert tactics.assess_hero(hero, [hero], busy).ratio > alone.ratio


def test_allies_converging_on_the_same_pack_count_as_support():
    hero = _hero("h", 0, 0)
    pack = _goblins(4, 2 * TILE_SIZE, 0, target=hero)
    # 10 tiles from the pack: out of the 6-tile support radius, but already
    # committed to one of its monsters (on the way into the same fight).
    runners = [_hero(f"r{i}", 12 * TILE_SIZE, 3 * TILE_SIZE + i * 10.0, level=3) for i in range(3)]
    idle = [_hero(f"i{i}", 12 * TILE_SIZE, -3 * TILE_SIZE - i * 10.0, level=3) for i in range(3)]
    assert tactics.assess_hero(hero, [hero] + idle, pack).allies_n == 0
    for r in runners:
        r.target = pack[0]
        r.state = HeroState.MOVING
    converging = tactics.assess_hero(hero, [hero] + runners + idle, pack)
    assert converging.allies_n == 3
    assert converging.ratio > tactics.assess_hero(hero, [hero] + idle, pack).ratio


def test_a_friend_at_the_heros_back_but_far_from_the_pack_does_not_count():
    hero = _hero("h", 0, 0)
    pack = _goblins(4, 5 * TILE_SIZE, 0, target=hero)  # the pack 5 tiles east
    behind = _hero("b", -5 * TILE_SIZE, 0, level=5)     # 5 tiles west: 10 tiles from the pack
    beside = _hero("s", -2 * TILE_SIZE, 0, level=5)     # 2 tiles west: 7 tiles from the pack
    assert tactics.assess_hero(hero, [hero, behind], pack).allies_n == 0
    assert tactics.assess_hero(hero, [hero, beside], pack).allies_n == 1


def test_retreating_or_fleeing_allies_do_not_count_as_support():
    hero = _hero("h", 0, 0)
    pack = _goblins(6, 2 * TILE_SIZE, 0, target=hero)
    ally = _hero("a", -TILE_SIZE, 0)
    ally.state = HeroState.RETREATING
    inside = _hero("b", -TILE_SIZE, 10)
    inside.is_inside_building = True
    assert tactics.assess_hero(hero, [hero, ally, inside], pack).allies_n == 0


def test_threshold_ordering_gives_hysteresis():
    assert tactics.COLLAPSE_RATIO < tactics.HOPELESS_RATIO < tactics.ENGAGE_RATIO < tactics.FAVORABLE_RATIO
    assert tactics.MIN_REGROUP_MS < tactics.MAX_REGROUP_MS <= 60_000
    assert tactics.MIN_ENGAGE_MS >= tactics.ASSESS_INTERVAL_MS


# ---------------------------------------------------------------------------
# Reflex
# ---------------------------------------------------------------------------

def test_hopeless_engagement_becomes_a_regroup_toward_the_castle():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, T0) is True
    task = hero.target
    assert isinstance(task, dict) and task["type"] == "regroup" and task["rally"] == "castle"
    assert hero.state == HeroState.MOVING
    assert hero.target_position is not None and hero.target_position[0] > hero.x  # toward the Castle
    assert hero.intent == "regrouping"
    assert hero.last_decision.action == "regroup"
    assert "8 goblins" in hero.last_decision.reason and "Castle" in hero.last_decision.reason
    # Legible on the hero panel through the existing motive phrase.
    from ai.behaviors.daily_life import describe_hero_motive

    info = describe_hero_motive(hero, now_ms=T0)
    assert info["phrase"].startswith("Falling back to the Castle") and info["motive"] == "regroup"


def test_winnable_engagement_is_left_alone():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("h", 0, 0)
    one = _goblins(1, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, one[0])
    assert _tick(ai, hero, [hero], one, castle, T0) is False
    assert hero.target is one[0]


def test_rally_prefers_the_nearest_allied_group_that_makes_the_odds_acceptable():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(4, 2 * TILE_SIZE, 0, target=hero)
    lone = _hero("lone", -8 * TILE_SIZE, 0)  # nearer, but alone: not enough
    group = [_hero(f"g{i}", -20 * TILE_SIZE, i * 12.0, level=3) for i in range(5)]
    heroes = [hero, lone] + group
    _engage(hero, party[0])
    assert _tick(ai, hero, heroes, party, castle, T0) is True
    assert hero.target["rally"] == "allies"
    assert "group" in hero.target["rally_name"]
    assert hero.target_position[0] < -15 * TILE_SIZE


def test_rally_never_runs_through_the_pack():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 3 * TILE_SIZE, 0, target=hero)
    behind = [_hero(f"b{i}", 12 * TILE_SIZE, i * 12.0, level=4) for i in range(6)]
    _engage(hero, party[0])
    _tick(ai, hero, [hero] + behind, party, castle, T0)
    assert hero.target["rally"] != "allies"  # the only group stands past the war party


def test_regroup_rejoins_the_fight_when_friends_are_around():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(4, 3 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, T0)
    assert tactics.is_regrouping(hero)
    # Friends arrive (next to the hero), the threat is close: back into the fight.
    friends = [_hero(f"f{i}", hero.x - TILE_SIZE, hero.y + i * 10.0, level=2) for i in range(5)]
    now = T0 + tactics.MIN_REGROUP_MS + tactics.ASSESS_INTERVAL_MS
    _tick(ai, hero, [hero] + friends, party, castle, now)
    assert not tactics.is_regrouping(hero)
    assert hero.target in party
    reg = ai._regroup_registry
    assert reg.history[-1]["end_reason"] == "rejoined_fight"
    assert [k for _ms, _h, k in reg.switches] == ["regroup", "reengage"]
    # Minimum commitment: the friends walk off and two goblins fall; alone vs the
    # last two the odds are "hopeless" (< HOPELESS) but above COLLAPSE: no flip
    # inside MIN_ENGAGE_MS ...
    for g in party[2:]:
        g.hp = 0
    party[1].hp = 30  # wounded: alone vs these two the hero sits between COLLAPSE and HOPELESS
    hero.target = party[0]
    alone = tactics.assess_hero(hero, [hero], party)
    assert tactics.REJOIN_COLLAPSE_RATIO <= alone.ratio < tactics.HOPELESS_RATIO, alone
    # (a rejoined fight commits for MIN_REJOIN_MS: the rout-cascade damper)
    for dt in range(100, tactics.MIN_REJOIN_MS - 50, 250):  # ticking (no engagement gap)
        assert _tick(ai, hero, [hero], party, castle, now + dt) is False
        assert hero.target is party[0]
    # ... after it, a hero left alone in a hopeless fight falls back again.
    assert _tick(ai, hero, [hero], party, castle, now + tactics.MIN_REJOIN_MS + 600) is True
    assert tactics.is_regrouping(hero)


def test_allies_already_fighting_the_pack_mean_no_flight_at_all():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(4, 3 * TILE_SIZE, 0)
    fighters = [_hero(f"f{i}", 4 * TILE_SIZE, i * 10.0, level=3) for i in range(4)]
    for f, g in zip(fighters, party):
        f.target = g
        f.state = HeroState.FIGHTING
        g.target = f
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero] + fighters, party, castle, T0) is False
    assert hero.target is party[0]


def test_threatened_castle_is_a_last_stand():
    ai = _ai()
    castle = _Castle(0.0, 0.0, under_attack=True)
    hero = _hero("rookie", 4 * TILE_SIZE, 0)
    party = _goblins(8, 6 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, T0) is False
    assert hero.target is party[0]


def test_regrouping_hero_turns_to_fight_when_the_castle_comes_under_attack():
    ai = _ai()
    castle = _Castle(12 * TILE_SIZE, 0.0)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, -2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, T0)
    hero.x = 6 * TILE_SIZE  # walked toward the Castle
    castle.is_under_attack = True
    raider = _goblins(1, 13 * TILE_SIZE, 0, target=castle)[0]
    view = _view([hero], party + [raider], castle)
    set_sim_now_ms(T0 + tactics.ASSESS_INTERVAL_MS)
    # Handed to the router's castle tier this same tick (tick returns False) ...
    assert tactics.tick(ai, hero, view, T0 + tactics.ASSESS_INTERVAL_MS) is False
    assert not tactics.is_regrouping(hero)
    reg = ai._regroup_registry
    assert reg.history[-1]["end_reason"] == "last_stand_town"
    assert [k for _ms, _h, k in reg.switches] == ["regroup", "reengage"]
    # ... whose defend_castle engages the monster nearest the Castle.
    ai.defense_behavior.defend_castle(ai, hero, view, castle)
    assert hero.target is raider


def test_hero_already_at_its_fallback_rally_stands_its_ground():
    ai = _ai()
    castle = _Castle(0.0, 0.0)
    hero = _hero("rookie", TILE_SIZE, 0)  # next to the (unthreatened) Castle
    # A pack hunting the hero from 8 tiles out (the Castle is not threatened yet).
    party = _goblins(8, 9 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, T0) is False


def test_cornered_by_faster_monsters_far_from_help_fights():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    wolves = _goblins(6, TILE_SIZE, 0, target=hero, etype="wolf")
    assert wolves[0].speed > hero.speed
    _engage(hero, wolves[0])
    assert _tick(ai, hero, [hero], wolves, castle, T0) is False


def test_threat_left_ends_the_regroup_and_cap_bounds_it():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    _tick(ai, hero, [hero], party, castle, T0)
    for g in party:
        g.x = -40 * TILE_SIZE  # the war party marched off
    _tick(ai, hero, [hero], party, castle, T0 + tactics.ASSESS_INTERVAL_MS)
    assert not tactics.is_regrouping(hero)
    assert ai._regroup_registry.history[-1]["end_reason"] == "threat_left"
    assert hero.target is None

    # Cap: a pack that keeps shadowing the hero cannot keep it fleeing past MAX_REGROUP_MS.
    ai2 = _ai()
    hero2 = _hero("rookie2", 0, 0)
    party2 = _goblins(8, 4 * TILE_SIZE, 0, target=castle)
    _engage(hero2, party2[0])
    _tick(ai2, hero2, [hero2], party2, castle, T0)
    assert tactics.is_regrouping(hero2)
    now = T0
    while tactics.is_regrouping(hero2) and now < T0 + 120_000:
        now += tactics.ASSESS_INTERVAL_MS
        _tick(ai2, hero2, [hero2], party2, castle, now)
    assert now - T0 <= tactics.MAX_REGROUP_MS + tactics.ASSESS_INTERVAL_MS
    assert ai2._regroup_registry.history[-1]["end_reason"] == "timeout"


def test_dead_hero_closes_its_episode():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    other = _hero("other", 50 * TILE_SIZE, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    _tick(ai, hero, [hero, other], party, castle, T0)
    hero.hp = 0
    _tick(ai, other, [hero, other], party, castle, T0 + 16)
    assert ai._regroup_registry.history[-1]["end_reason"] == "died_fleeing"


def test_lair_hunt_members_are_left_to_their_hunt():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("hunter", 0, 0)
    hero._lair_hunt = SimpleNamespace(ended=False, phase="march")
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, T0) is False
    assert hero.target is party[0]


def test_retreating_or_resting_heroes_are_not_touched():
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    hero.state = HeroState.RETREATING
    hero.target = party[0]
    assert _tick(ai, hero, [hero], party, castle, T0) is False


def test_reflex_is_inert_before_the_digest_rail_and_under_the_kill_switch(monkeypatch):
    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    assert _tick(ai, hero, [hero], party, castle, tactics.REGROUP_START_MS - 1) is False
    assert not hasattr(ai, "_regroup_registry")
    monkeypatch.setattr(tactics, "REGROUP_ENABLED", False)
    assert _tick(ai, hero, [hero], party, castle, T0) is False
    assert hero.target is party[0]


def test_kill_switch_env_is_read_at_import():
    code = "import ai.behaviors.tactics as t; print(t.REGROUP_ENABLED)"
    env = dict(os.environ, KINGDOM_HERO_REGROUP="0", SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(_REPO), env=env,
                         timeout=120)
    assert out.stdout.strip().splitlines()[-1] == "False", out.stderr[-2000:]


def test_digest_rail_gate_is_the_first_statement_and_hook_precedes_engage_tiers():
    src = (_REPO / "ai" / "behaviors" / "tactics.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "tick")
    first = fn.body[1] if isinstance(fn.body[0], ast.Expr) else fn.body[0]  # skip the docstring
    assert isinstance(first, ast.If) and "REGROUP_START_MS" in ast.unparse(first.test)
    assert tactics.REGROUP_START_MS > 300 * 1000 // 60  # outlives the 300-tick (5 s) digest window
    router = (_REPO / "ai" / "task_router.py").read_text(encoding="utf-8")
    hook = router.index("tactics.tick(ai, hero, view, int(sim_now_ms()))")
    assert hook < router.index("ai.defense_behavior.defend_castle(ai, hero, view, castle)")
    assert hook < router.index("ai.handle_fighting(hero, view)")


# ---------------------------------------------------------------------------
# LLM / fallback seams
# ---------------------------------------------------------------------------

def _legacy_state(heroes, enemies, castle):
    return {"heroes": heroes, "enemies": enemies, "buildings": [castle], "castle": castle, "bounties": [],
            "pois": [], "world": None, "quest_chains": []}


def test_fallback_never_answers_fight_when_hopeless():
    from ai.prompt_templates import FALLBACK_DECISIONS, get_fallback_decision

    base = {
        "hero": {"id": "h"}, "inventory": {"potions": 0}, "shop_items": [],
        "situation": {"critical_health": False, "low_health": False, "in_combat": True, "can_shop": False,
                      "enemies_nearby": True, "hunger_urgent": False, "can_afford_meal": False},
    }
    assert get_fallback_decision(base) == FALLBACK_DECISIONS["enemies_nearby"]  # legacy (no odds key)
    hopeless = {**base, "situation": {**base["situation"], "odds": {"verdict": "hopeless"}}}
    decision = get_fallback_decision(hopeless)
    assert decision["action"] == "retreat" and decision["target"] == "allies"
    even = {**base, "situation": {**base["situation"], "odds": {"verdict": "even"}}}
    assert get_fallback_decision(even)["action"] == "fight"


def test_context_odds_are_truthful_not_a_head_count(monkeypatch):
    from ai.context_builder import ContextBuilder

    castle = _Castle(*FAR_CASTLE)
    rookie = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=rookie)
    ctx = ContextBuilder.build_hero_context(rookie, _legacy_state([rookie], party, castle))
    assert ctx["situation"]["odds"]["verdict"] == "hopeless"
    assert ctx["situation"]["odds"]["enemies_in_fight"] == 8
    assert ctx["situation"]["outnumbered"] is True

    # A veteran facing three spiders is "outnumbered" by head-count, not by odds.
    vet = _hero("vet", 0, 0, level=9)
    spiders = _goblins(3, 2 * TILE_SIZE, 0, target=vet, etype="spider")
    vctx = ContextBuilder.build_hero_context(vet, _legacy_state([vet], spiders, castle))
    assert vctx["situation"]["outnumbered"] is False
    assert vctx["situation"]["odds"]["verdict"] == "favorable"

    monkeypatch.setattr(tactics, "REGROUP_ENABLED", False)
    legacy = ContextBuilder.build_hero_context(vet, _legacy_state([vet], spiders, castle))
    assert "odds" not in legacy["situation"] and legacy["situation"]["outnumbered"] is True


def test_llm_fight_cannot_force_a_hopeless_solo_charge():
    from ai.behaviors.llm_bridge import apply_llm_decision

    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    view = _view([hero], party, castle)
    _engage(hero, party[0])  # already closing on the war party
    apply_llm_decision(ai, hero, {"action": "fight", "reasoning": "Charge!"}, view, source="llm", context={})
    assert tactics.is_regrouping(hero) and hero.state != HeroState.FIGHTING
    assert hero.last_decision.reason.startswith("Overruled")
    # While regrouping, a repeated "fight" is overruled again (no charge).
    apply_llm_decision(ai, hero, {"action": "fight"}, view, source="llm", context={})
    assert tactics.is_regrouping(hero) and hero.target["type"] == "regroup"

    # Not engaged yet: the answer applies, and the engagement it leads to is vetted
    # by the watch on its very first assessment.
    idle = _hero("idle", 0, 0)
    pack = _goblins(8, 2 * TILE_SIZE, 0, target=idle)
    apply_llm_decision(ai, idle, {"action": "fight"}, _view([idle], pack, castle), source="llm", context={})
    assert idle.state == HeroState.FIGHTING and not tactics.is_regrouping(idle)
    _engage(idle, pack[0])
    assert _tick(ai, idle, [idle], pack, castle, T0) is True and tactics.is_regrouping(idle)

    # A winnable fight still fights.
    hero2 = _hero("vet", 0, 0, level=9)
    spiders = _goblins(3, 2 * TILE_SIZE, 0, target=hero2, etype="spider")
    apply_llm_decision(ai, hero2, {"action": "fight"}, _view([hero2], spiders, castle), source="llm", context={})
    assert hero2.state == HeroState.FIGHTING and not tactics.is_regrouping(hero2)


def test_llm_retreat_still_works_and_other_answers_wait_while_regrouping():
    from ai.behaviors.llm_bridge import apply_llm_decision

    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    _tick(ai, hero, [hero], party, castle, T0)
    assert tactics.is_regrouping(hero)
    view = _view([hero], party, castle)
    apply_llm_decision(ai, hero, {"action": "explore"}, view, source="llm", context={})
    assert tactics.is_regrouping(hero) and hero.target["type"] == "regroup"
    assert hero.last_decision.reason.startswith("Deferred while regrouping")
    apply_llm_decision(ai, hero, {"action": "retreat", "target": "castle"}, view, source="llm", context={})
    assert hero.state == HeroState.RETREATING
    _tick(ai, hero, [hero], party, castle, T0 + 16)
    assert not tactics.is_regrouping(hero)
    assert ai._regroup_registry.history[-1]["end_reason"] == "interrupted:retreating"


def test_fallback_retreat_toward_allies_runs_as_a_regroup():
    from ai.behaviors.llm_bridge import apply_llm_decision
    from ai.prompt_templates import FALLBACK_DECISIONS

    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    apply_llm_decision(ai, hero, dict(FALLBACK_DECISIONS["outmatched_regroup"]), _view([hero], party, castle),
                       source="fallback", context={})
    assert tactics.is_regrouping(hero) and hero.state == HeroState.MOVING


def test_refused_fallback_regroup_fights_like_the_legacy_answer():
    from ai.behaviors.llm_bridge import apply_llm_decision
    from ai.prompt_templates import FALLBACK_DECISIONS

    ai = _ai()
    castle = _Castle(0.0, 0.0, under_attack=True)  # a siege: last stand for heroes nearby
    hero = _hero("rookie", 6 * TILE_SIZE, 0)
    party = _goblins(8, 8 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    apply_llm_decision(ai, hero, dict(FALLBACK_DECISIONS["outmatched_regroup"]), _view([hero], party, castle),
                       source="fallback", context={})
    assert not tactics.is_regrouping(hero)
    # Exactly the legacy "fight" answer: no health retreat out of the Castle's fight.
    assert hero.state == HeroState.FIGHTING and hero.target is party[0]
    assert hero.last_decision.reason.startswith("Holding the line")
    assert ai._regroup_registry.stats.get("decision_refused:castle_last_stand", 0) >= 1
    # A badly wounded hero still gets the classic health retreat.
    hero.hp = int(hero.max_hp * 0.3)
    apply_llm_decision(ai, hero, dict(FALLBACK_DECISIONS["outmatched_regroup"]), _view([hero], party, castle),
                       source="fallback", context={})
    assert hero.state == HeroState.RETREATING


def test_siege_widens_the_last_stand_and_pulls_the_rally_to_the_castle():
    ai = _ai()
    castle = _Castle(0.0, 0.0)
    hero = _hero("rookie", 15 * TILE_SIZE, 0)
    party = _goblins(8, 17 * TILE_SIZE, 0, target=hero)
    group = [_hero(f"g{i}", 15 * TILE_SIZE + i * 12.0, -15 * TILE_SIZE, level=4) for i in range(6)]  # north
    _engage(hero, party[0])
    # Calm castle: 15 tiles out is not a last stand; the allied group is the rally.
    assert _tick(ai, hero, [hero] + group, party, castle, T0) is True
    assert hero.target["rally"] == "allies"
    # Castle besieged: 15 tiles is inside the siege radius -> stand and fight.
    ai2 = _ai()
    hero2 = _hero("rookie2", 15 * TILE_SIZE, 0)
    party2 = _goblins(8, 17 * TILE_SIZE, 0, target=hero2)
    _engage(hero2, party2[0])
    castle.is_under_attack = True
    assert _tick(ai2, hero2, [hero2] + group, party2, castle, T0) is False
    # Castle merely threatened (monster near it) and the hero 15 tiles out: regroup,
    # but to the Castle, where the kingdom's fight is.
    castle.is_under_attack = False
    raider = _goblins(1, TILE_SIZE * 2, 0, target=castle)
    ai3 = _ai()
    hero3 = _hero("rookie3", 15 * TILE_SIZE, 0)
    party3 = _goblins(8, 17 * TILE_SIZE, 0, target=hero3)
    _engage(hero3, party3[0])
    assert _tick(ai3, hero3, [hero3] + group, party3 + raider, castle, T0) is True
    assert hero3.target["rally"] == "castle"


def test_player_chat_order_ends_the_regroup():
    from ai.behaviors.llm_bridge import apply_llm_decision

    ai = _ai()
    castle = _Castle(*FAR_CASTLE)
    hero = _hero("rookie", 0, 0)
    party = _goblins(8, 2 * TILE_SIZE, 0, target=hero)
    _engage(hero, party[0])
    _tick(ai, hero, [hero], party, castle, T0)
    apply_llm_decision(ai, hero, {"action": "explore"}, _view([hero], party, castle), source="chat", context={})
    assert not tactics.is_regrouping(hero)
    assert ai._regroup_registry.history[-1]["end_reason"] == "interrupted:player_order"
