"""Exercise the actual AI dispatcher, movement, occupancy and timed exits."""
import pytest

import config
from ai.basic_ai import BasicAI
from ai.behaviors import daily_life, recovery
from ai.behaviors.view_compat import as_ai_view
from config import TILE_SIZE as T
from game.entities.buildings import Castle, Inn, Marketplace, RangerGuild
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.sim.timebase import set_sim_now_ms
from game.systems import navigation, pathfinding
from game.systems.combat import CombatSystem


class _Town:
    width = height = 32
    visibility = [[2] * 32 for _ in range(32)]

    def world_to_grid(self, x, y):
        return int(x // T), int(y // T)

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


@pytest.fixture
def town():
    set_sim_now_ms(30_000)
    pathfinding.invalidate_blocked_cache()
    navigation.get_pathfinding_budget().begin_frame()
    guild, market, castle = RangerGuild(12, 12), Marketplace(13, 19), Castle(5, 8)
    hero = Hero(9.5 * T, 12.5 * T, "ranger", hero_id="visitor", name="Rowan")
    hero.home_building = guild
    hero.last_llm_decision_time = 30_000
    hero.next_meal_due_ms = 999_999
    hero.potions = hero.gold = 0
    state = dict(world=_Town(), heroes=[hero], buildings=[castle, guild, market], castle=castle, enemies=[])
    hero.bind_navigation_context(state["world"], state["buildings"])
    yield BasicAI(), hero, guild, market, state
    daily_life.reset_ambient_memory(hero.hero_id)
    set_sim_now_ms(None)


def _step(ai, hero, state, tick):
    set_sim_now_ms(30_000 + round(tick * 1000 / 60))
    navigation.get_pathfinding_budget().begin_frame()
    ai.update_hero(hero, 1 / 60, state)
    hero.update(1 / 60, state)


@pytest.mark.parametrize("siege", [True, False])
def test_critical_ranger_breaks_contact_and_heals_despite_recall(town, siege):
    ai, hero, guild, _, state = town
    enemy = Enemy(9 * T, 12.5 * T)
    state["enemies"].append(enemy)
    if siege:
        state["castle"].last_damage_time_ms = 30_000
    hero.hp = initial = max(1, int(hero.max_hp * 0.09))
    hero.state, hero.target = HeroState.FIGHTING, enemy
    hero.pending_llm_decision = True
    hero.potions, hero._next_potion_ms = 1, 40_000  # a carried potion is not necessarily usable
    combat = CombatSystem()
    for tick in range(120):
        _step(ai, hero, state, tick)
        if tick == 0:
            assert hero.state == HeroState.RETREATING
            assert not hero.is_inside_building and not hero.pending_llm_decision
        assert hero.state in (HeroState.RETREATING, HeroState.RESTING)
        assert hero.target is None
        combat.process_combat([hero], [enemy], state["buildings"])
    assert hero.attack_seq == 0 and hero.potions == 1
    assert hero.hp > initial and hero.inside_building is guild and guild.occupants == [hero]


def test_emergency_threshold_and_potion_precedence(town, monkeypatch):
    ai, hero, _, _, state = town
    hero.hp = hero.max_hp // 3
    view = as_ai_view(state)
    monkeypatch.setattr(config, "HERO_EMERGENCY_RETREAT_HP_FRACTION", hero.health_percent / 2)
    assert not recovery.try_emergency_retreat(ai, hero, 0.01, view)
    monkeypatch.setattr(config, "HERO_EMERGENCY_RETREAT_HP_FRACTION", hero.health_percent)
    hero.potions = 1
    assert not recovery.try_emergency_retreat(ai, hero, 0.01, view)
    assert hero.potions == 0 and hero.health_percent > config.HERO_EMERGENCY_RETREAT_HP_FRACTION
    hero.hp = hero.max_hp // 3
    assert recovery.try_emergency_retreat(ai, hero, 0.01, view)


def test_emergency_refuge_lost_on_the_way(town):
    ai, hero, guild, _, state = town
    hero.hp = 1
    _step(ai, hero, state, 0)
    assert hero._ai_exterior_route.building is guild
    guild.last_damage_time_ms = 30_000
    for tick in range(1, 90):
        _step(ai, hero, state, tick)
        if hero.is_inside_building:
            break
    assert hero.inside_building is state["castle"] and not guild.occupants
    assert hero in state["castle"].occupants
    hero.pop_out_of_building()
    assert not state["castle"].occupants


def test_castle_shelter_does_not_create_casual_visitor_slots(town):
    ai, hero, _, _, state = town
    state["buildings"] = [state["castle"]]
    candidates = daily_life.build_daily_life_candidates(ai, hero, state)
    assert not any(c.motive in {"social_linger", "opportunity_check", "safe_rest"} for c in candidates)


def test_busy_pathfinder_does_not_force_a_last_stand(town):
    ai, hero, _, _, state = town
    hero.hp = 1
    hero.state = HeroState.FIGHTING
    hero.target = Enemy(hero.x, hero.y)
    state["enemies"].append(hero.target)
    budget = navigation.get_pathfinding_budget()
    budget._frame_plans = budget.MAX_PLANS_PER_FRAME
    try:
        ai.update_hero(hero, 1 / 60, state)
        assert hero.target is None and hero.state == HeroState.RETREATING
        assert hero.target_position and not hero.is_inside_building
    finally:
        budget.begin_frame()


def _visit(ai, hero, state, building, motive):
    candidate = daily_life.AmbientCandidate(
        motive, "visit:" + building.entity_id, (building.center_x, building.center_y), "patrol", building,
    )
    daily_life._apply_ambient_candidate(
        ai, hero, as_ai_view(state), candidate, now_ms=30_000, significance=30,
        previous_motive="", previous_target_key="", reason="initial_selection", significance_delta=0,
    )
    for tick in range(240):
        _step(ai, hero, state, tick)
        if hero.state != HeroState.MOVING:
            return tick
    pytest.fail("never reached the building")


def test_browsing_is_a_real_visit_without_a_purchase(town):
    ai, hero, _, market, state = town
    arrival = _visit(ai, hero, state, market, "opportunity_check")
    assert arrival > 0 and market.occupants == [hero]
    assert not hero.pending_task and not hero.can_attack
    end = arrival + int(hero.inside_timer * 60)
    for tick in range(arrival + 1, end):
        _step(ai, hero, state, tick)
        assert hero.inside_building is market and hero.is_inside_building
        assert daily_life.describe_hero_motive(hero)["phrase"] == "Browsing the Marketplace"
    hero.update(0.1, state)
    assert not hero.is_inside_building and not market.occupants
    assert not hero.pending_task and hero.potions == 0
    assert (daily_life.describe_hero_motive(hero) or {}).get("phase") != "dwell"


def test_guild_chat_requires_two_actual_visitors(town):
    ai, hero, guild, _, state = town
    friend = Hero(hero.x, hero.y, hero_id="friend", name="Aldric")
    state["heroes"].append(friend)
    friend.enter_building_briefly(guild, duration_sec=10)
    _visit(ai, hero, state, guild, "social_linger")
    assert guild.occupants == [friend, hero]
    assert daily_life.describe_hero_motive(hero)["phrase"] == "Chatting with Aldric at the Ranger Guild"
    friend.pop_out_of_building()
    assert "Aldric" not in daily_life.describe_hero_motive(hero)["phrase"]
    hero.pop_out_of_building()
    assert (daily_life.describe_hero_motive(hero) or {}).get("phase") != "dwell"


def test_inn_drink_keeps_its_original_timer_and_payment(town):
    ai, hero, _, _, state = town
    inn = Inn(8, 16)
    state["buildings"].append(inn)
    hero.gold = 80
    hero.target = {"type": "get_drink", "inn": inn}
    hero.set_target_position(inn.center_x, inn.center_y - 1.5 * T)
    daily_life.note_legacy_dice_trip(ai, hero, as_ai_view(state), "drink", inn)
    hero.x, hero.y = hero.target_position
    _step(ai, hero, state, 0)
    timer = hero.inside_timer
    _step(ai, hero, state, 1)
    assert hero.inside_building is inn and 0 < hero.inside_timer < timer
    assert daily_life.describe_hero_motive(hero)["phase"] == "dwell"
    assert hero.pending_task == "get_drink"
    hero.update(timer, state)
    before = hero.gold
    ai.update_hero(hero, 1 / 60, state)
    assert hero.gold < before and not hero.pending_task and not inn.occupants


@pytest.mark.parametrize("closed", ["full", "construction", "destroyed", "removed", "unreachable"])
def test_failed_visit_never_displays_an_indoor_activity(town, closed):
    ai, hero, _, market, state = town
    if closed == "full":
        market.occupants.extend([object() for _ in range(market.max_occupants)])
    elif closed == "construction":
        market.is_constructed = False
    elif closed == "destroyed":
        market.hp = 0
    elif closed == "removed":
        state["buildings"].remove(market)
    if closed == "unreachable":
        mem = daily_life.get_ambient_memory(hero)
        mem.update(active_motive="opportunity_check", active_target_ref=market, trip_issued=True,
                   active_target_xy=(market.center_x, market.center_y), active_primitive="patrol")
        assert daily_life.mark_trip_reached_unreachable(hero)
        assert daily_life.try_daily_life(ai, hero, state)
    else:
        _visit(ai, hero, state, market, "opportunity_check")
    assert not hero.is_inside_building and hero not in market.occupants
    assert (daily_life.describe_hero_motive(hero) or {}).get("phase") != "dwell"
