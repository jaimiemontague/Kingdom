"""Hungry movers retain live combat targets just as they retain combat tasks."""

from types import SimpleNamespace

import pytest

from ai.basic_ai import BasicAI
from ai.behaviors import hunger
from config import TILE_SIZE
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.entities.lair import MonsterLair
from game.entities.neutral_buildings import FoodStand
from game.sim.timebase import set_sim_now_ms
from game.systems.combat import CombatSystem


@pytest.fixture
def hungry_mover():
    set_sim_now_ms(600_000)
    stand = FoodStand(20, 20)
    hero = Hero(0.0, 0.0, hero_id="wk153_hungry", name="Hungry mover")
    hero.gold = 40
    hero.next_meal_due_ms = 100_000
    hero.state = HeroState.MOVING
    hero.target_position = (TILE_SIZE * 10, TILE_SIZE * 10)
    ai = BasicAI(llm_brain=None)
    view = {"buildings": [stand], "enemies": [], "heroes": [hero], "world": None}
    try:
        yield ai, hero, view, stand
    finally:
        set_sim_now_ms(None)


def _add_target(view, kind):
    if kind == "lair":
        target = MonsterLair(2, 2, "skeleton_crypt", spawn_interval_sec=60, stash_gold=0)
        view["buildings"].append(target)
    else:
        target = Enemy(TILE_SIZE * 3, TILE_SIZE * 3, "goblin")
        view["enemies"].append(target)
    return target


@pytest.mark.parametrize("kind", ["lair", "enemy"])
def test_live_combat_object_gets_same_protection_as_committed_task(hungry_mover, kind):
    ai, hero, view, _ = hungry_mover
    target = _add_target(view, kind)
    original_position = hero.target_position
    for representation in ({"type": "bounty", "target_ref": target}, target):
        hero.target = representation
        assert hunger.maybe_redirect_for_meal(ai, hero, view) is False
        assert hero.target is representation
        assert hero.target_position == original_position
        assert hero.state == HeroState.MOVING
        assert hero.hunger_urgent


@pytest.mark.parametrize("kind", ["lair", "enemy"])
@pytest.mark.parametrize("invalid", ["dead", "removed", "layer", "captured", "inside"])
def test_invalid_live_target_releases_hungry_mover(hungry_mover, kind, invalid):
    ai, hero, view, stand = hungry_mover
    target = _add_target(view, kind)
    hero.target = target
    assert hunger.maybe_redirect_for_meal(ai, hero, view) is False
    if invalid == "dead":
        target.hp = 0
    elif invalid == "removed":
        view["buildings" if kind == "lair" else "enemies"].remove(target)
    elif invalid == "layer":
        target.layer = -1
    elif invalid == "captured":
        target.is_captured = True
    else:
        target.is_inside_building = True
    assert hunger.maybe_redirect_for_meal(ai, hero, view) is True
    assert hero.target == {"type": "buy_meal", "food_stand": stand}


@pytest.mark.parametrize("target_type", ["bounty", "direct_prompt", "defend_castle", "defend_neutral", "going_home", "rest_inn", "quest_offer", "buy_meal"])
def test_existing_protected_dict_tasks_are_unchanged(hungry_mover, target_type):
    ai, hero, view, _ = hungry_mover
    target = {"type": target_type}
    hero.target = target
    assert hunger.maybe_redirect_for_meal(ai, hero, view) is False
    assert hero.target is target


@pytest.mark.parametrize("target_type", ["patrol", "explore_frontier", "visit_poi", "get_drink", "shopping"])
def test_discretionary_dict_tasks_still_yield_to_food(hungry_mover, target_type):
    ai, hero, view, stand = hungry_mover
    hero.target = {"type": target_type}
    assert hunger.maybe_redirect_for_meal(ai, hero, view) is True
    assert hero.target == {"type": "buy_meal", "food_stand": stand}


@pytest.mark.parametrize("noncombat", ["building", "friendly", "none"])
def test_noncombat_objects_do_not_suppress_food(hungry_mover, noncombat):
    ai, hero, view, stand = hungry_mover
    hero.target = {
        "building": stand,
        "friendly": SimpleNamespace(is_alive=True, layer=0),
        "none": None,
    }[noncombat]
    assert hunger.maybe_redirect_for_meal(ai, hero, view) is True
    assert hero.target == {"type": "buy_meal", "food_stand": stand}


def test_hungry_raid_target_survives_ai_tick_and_reaches_real_combat(hungry_mover):
    ai, hero, view, _ = hungry_mover
    lair = _add_target(view, "lair")
    lair.hp = 2
    hero.x = lair.center_x - TILE_SIZE * 1.5
    hero.y = lair.center_y
    hero.target = lair
    hero.target_position = (hero.x, hero.y)
    ai.update_hero(hero, 1 / 60, view)
    assert hero.target is lair
    events = CombatSystem().process_combat([hero], [], view["buildings"])
    assert lair.hp == 0
    assert any(event["type"] == "hero_attack_lair" for event in events)
    assert hero.hunger_urgent


def test_idle_hungry_hero_still_seeks_food(hungry_mover):
    ai, hero, view, stand = hungry_mover
    hero.state = HeroState.IDLE
    hero.target = None
    assert hunger.tick_meal_hunger(ai, hero, view) is True
    assert hero.target == {"type": "buy_meal", "food_stand": stand}
