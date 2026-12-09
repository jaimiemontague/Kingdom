"""WK165 r1_06 — zombie-giver fix (audit P1-4) + chain-leg self-defense (P1-8).

* P1-4: a quest-giver whose ``is_open`` is lit only by an offered CHAIN has no
  simple quest behind it. Heroes no longer walk up to it (approach filter) and
  an arrival there stages NOTHING — no phantom reward-0 offer, no mock decline,
  no 15-min decline cooldown, no LLM consult.
* P1-8: quest-chain ``visit_poi`` legs lose the blanket self-defense exemption.
  Under LANDED attacks (HP actually dropping on the leg) the hero engages
  direct threats <= 2.5 tiles and resumes the leg via the existing
  ``_ambient_defense_resume`` machinery; below the chain survival floor the
  leg breaks into ``retreat_to_heal`` instead. No landed hit → the wk154
  protection is unchanged (committed travel, no detours, no assists).
"""

from __future__ import annotations

import os
from dataclasses import replace
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from ai.basic_ai import BasicAI
from ai.behaviors.quest_offer import begin_quest_offer_decision, maybe_approach_quest_giver
from config import TILE_SIZE
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.sim.ai_view import AiGameView
from game.sim.timebase import set_sim_now_ms
from game.systems.quest import QuestAiInfo, QuestGiverAiInfo, QuestSystem

NOW_MS = 10_000


# ---------------------------------------------------------------------------
# P1-4 — zombie giver
# ---------------------------------------------------------------------------

class _CountingRng:
    def __init__(self, value: float = 0.0):
        self.calls = 0
        self.value = float(value)

    def random(self) -> float:
        self.calls += 1
        return self.value


class _FakeBrain:
    provider_name = "mock"

    def __init__(self):
        self.requests: list = []
        self.popped = 0

    def get_decision(self, key):
        self.popped += 1
        return None

    def request_decision(self, key, context):
        self.requests.append((key, context))


class _OfferHero:
    """Minimal hero stub for the giver-approach paths (wk126 pattern)."""

    def __init__(self, x: float = 100.0, y: float = 100.0):
        self.name = "QuestHero"
        self.hero_id = "wk165_h1"
        self.x = x
        self.y = y
        self.health_percent = 1.0
        self.state = HeroState.IDLE
        self.intent = "idle"
        self.target = None
        self.target_position = None
        self.is_inside_building = False
        self.pending_llm_decision = False
        self.is_alive = True
        self._pending_quest_offer = None
        self._quest_decline_until_ms = {}
        self._quest_approach_cooldown_until_ms = 0
        self._quest_offer_commit_until_ms = 0
        self._frontier_commit_until_ms = 0

    def distance_to(self, x, y):
        return ((self.x - x) ** 2 + (self.y - y) ** 2) ** 0.5

    def set_target_position(self, x, y):
        self.target_position = (float(x), float(y))


def _giver_view(*, quests: tuple = (), sim=None):
    giver = QuestGiverAiInfo(
        giver_id="g_chain", x=200.0, y=100.0, is_open=True, interact_radius=48.0
    )
    return SimpleNamespace(
        world=None,
        heroes=(),
        enemies=(),
        buildings=(),
        bounties=(),
        pois=(),
        player_gold=0,
        castle=None,
        wave=0,
        quests=quests,
        quest_givers=(giver,),
        commands=None if sim is None else SimpleNamespace(_sim=sim),
    )


@pytest.fixture(autouse=True)
def _clock():
    set_sim_now_ms(NOW_MS)
    yield
    set_sim_now_ms(None)


def test_chain_only_open_giver_attracts_no_walkups_and_no_rng_draw():
    ai = BasicAI(llm_brain=None)
    rng = _CountingRng(0.0)  # would ALWAYS pass the occasionally-gate
    ai._ai_rng = rng
    hero = _OfferHero()

    assert maybe_approach_quest_giver(ai, hero, _giver_view(quests=())) is False
    assert hero.target is None
    assert rng.calls == 0  # filtered before the only RNG draw


def test_giver_with_a_real_open_quest_is_still_approached():
    ai = BasicAI(llm_brain=None)
    ai._ai_rng = _CountingRng(0.0)
    hero = _OfferHero()
    quest_info = QuestAiInfo(
        quest_id=1, giver_id="g_chain", quest_type="raid_lair", target="lair_001",
        reward=140, is_open=True, accepted_by=None, x=800.0, y=800.0, count=1, progress=0,
    )

    assert maybe_approach_quest_giver(ai, hero, _giver_view(quests=(quest_info,))) is True
    assert hero.target["type"] == "quest_offer"
    assert hero.target["giver_id"] == "g_chain"


def test_arrival_at_chain_only_giver_stages_nothing_and_arms_nothing():
    brain = _FakeBrain()
    ai = BasicAI(llm_brain=brain)
    hero = _OfferHero()

    begin_quest_offer_decision(ai, hero, "g_chain", _giver_view(quests=()))

    assert hero._pending_quest_offer is None          # no phantom reward-0 offer
    assert hero._quest_decline_until_ms == {}          # no decline cooldown armed
    assert brain.requests == [] and brain.popped == 0  # no consult kicked off


def test_arrival_with_a_real_quest_still_deterministically_accepts_without_llm():
    qs = QuestSystem()
    lair = SimpleNamespace(
        entity_id="lair_001", is_lair=True, hp=200,
        center_x=800.0, center_y=800.0, x=768.0, y=768.0, building_type="rat_lair",
    )
    quest = qs.create_quest("g_chain", "raid_lair", lair, 140)
    bus_events: list = []
    sim = SimpleNamespace(
        quest_system=qs, event_bus=SimpleNamespace(emit=lambda p: bus_events.append(dict(p)))
    )
    ai = BasicAI(llm_brain=None)
    hero = _OfferHero()
    view = _giver_view(quests=(quest.to_ai_info(),), sim=sim)
    view = SimpleNamespace(**{**view.__dict__, "buildings": (lair,)})

    begin_quest_offer_decision(ai, hero, "g_chain", view)

    assert quest.accepted_by == hero.hero_id
    assert hero.state == HeroState.MOVING
    assert any(e.get("type") == "quest_started" for e in bus_events)


# ---------------------------------------------------------------------------
# P1-8 — chain-leg self-defense under landed attacks
# ---------------------------------------------------------------------------

def _chain_task():
    return {
        "type": "visit_poi",
        "quest_chain_id": "9",
        "quest_chain_phase_id": "reach_camp",
        "quest_chain_phase_title": "Reach the Camp",
        "target_id": "poi_camp",
        "target_name": "Bandit Camp",
        "started_ms": NOW_MS,
    }


@pytest.fixture
def chain_scene():
    set_sim_now_ms(NOW_MS)
    hero = Hero(320, 320, hero_class="ranger", hero_id="wk165_chainleg", name="Pursuer")
    hero.next_meal_due_ms = 999_999
    hero.last_llm_decision_time = NOW_MS
    hero.gold = 30
    hero.target = _chain_task()
    hero.set_target_position(800, 320)
    ai = BasicAI(llm_brain=None)
    ai.hero_zones[hero.name] = (hero.x, hero.y)
    yield ai, hero
    set_sim_now_ms(None)


def _enemy(hero, distance=30.0):
    return Enemy(hero.x + distance, hero.y, "goblin")


def _ai_view(hero, enemies=(), allies=(), buildings=()):
    return AiGameView(world=None, heroes=(hero, *allies), enemies=tuple(enemies),
                      buildings=tuple(buildings), castle=None, bounties=(), pois=(),
                      player_gold=0, wave=0)


def test_chain_leg_without_landed_hit_keeps_wk154_protection(chain_scene):
    ai, hero = chain_scene
    attacker = _enemy(hero)
    original = hero.target
    for now in (NOW_MS, NOW_MS + 17, NOW_MS + 34):
        set_sim_now_ms(now)
        ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))
    assert hero.target is original  # protected: nearby enemy alone never detours


def test_chain_leg_engages_adjacent_enemy_after_landed_hit_then_resumes(chain_scene):
    ai, hero = chain_scene
    attacker = _enemy(hero)
    task = hero.target

    ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))  # seeds the HP watch
    assert hero.target is task
    hero.hp -= 10  # a LANDED hit on this leg
    set_sim_now_ms(NOW_MS + 17)
    ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))

    assert hero.target is attacker
    assert hero.intent == "engaging_enemy"
    assert hero._ambient_defense_resume is not None
    assert hero._ambient_defense_resume[0] is task

    # Threat removed → the EXISTING resumable-route machinery restores the leg.
    attacker.hp = 0
    set_sim_now_ms(NOW_MS + 34)
    ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))
    assert hero.target is task
    assert hero.target_position == (800.0, 320.0)
    assert hero.state == HeroState.MOVING
    assert hero._ambient_defense_target is None


def test_chain_leg_breaks_to_retreat_below_survival_floor(chain_scene):
    ai, hero = chain_scene
    hero.hp = max(1, int(hero.max_hp * 0.22))
    hero.potions = 0
    attacker = _enemy(hero)

    ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))  # seeds the HP watch
    hero.hp = max(1, hero.hp - 3)  # a LANDED hit while critical
    set_sim_now_ms(NOW_MS + 17)
    ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))

    assert hero.state == HeroState.RETREATING
    assert hero.intent == "returning_to_safety"
    assert getattr(hero.last_decision, "action", None) == "retreat_to_heal"
    assert hero._ambient_defense_target is None


def test_chain_leg_ignores_hits_from_beyond_reflex_range(chain_scene):
    ai, hero = chain_scene
    shooter = _enemy(hero, distance=TILE_SIZE * 5)  # outside the 2.5-tile reflex
    task = hero.target

    ai.update_hero(hero, 0.017, _ai_view(hero, [shooter]))
    hero.hp -= 6
    set_sim_now_ms(NOW_MS + 17)
    ai.update_hero(hero, 0.017, _ai_view(hero, [shooter]))

    assert hero.target is task  # keeps walking; no target in reflex range


def test_chain_leg_never_detours_to_assist_ally_fights(chain_scene):
    ai, hero = chain_scene
    ally = Hero(hero.x + 150, hero.y, name="Ally", hero_id="wk165_ally")
    ally_enemy = Enemy(ally.x + 30, ally.y, "goblin")
    ally.state, ally.target = HeroState.FIGHTING, ally_enemy
    task = hero.target

    ai.update_hero(hero, 0.017, _ai_view(hero, [ally_enemy], allies=[ally]))
    hero.hp -= 6  # even under landed attacks, chain heroes don't assist-detour
    set_sim_now_ms(NOW_MS + 17)
    ai.update_hero(hero, 0.017, _ai_view(hero, [ally_enemy], allies=[ally]))

    assert hero.target is task


def test_non_chain_quest_and_rescue_tasks_keep_blanket_protection(chain_scene):
    ai, hero = chain_scene
    for payload in ({"rescue_id": "rescue_1"}, {"bounty_id": "b1"}, {"quest_id": 4}):
        hero.target = {"type": "visit_poi", **payload}
        hero.set_target_position(800, 320)
        hero.state = HeroState.MOVING
        original = hero.target
        attacker = _enemy(hero)
        hero.hp -= 2  # even a landed hit does not unlock non-chain commitments
        ai.update_hero(hero, 0.017, _ai_view(hero, [attacker]))
        assert hero.target is original
