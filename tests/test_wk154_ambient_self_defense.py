"""Default-AI ambient travel reacts to actual local threats without stealing tasks."""
from dataclasses import replace
from types import SimpleNamespace
import pytest

from ai.basic_ai import BasicAI
from ai.behaviors import daily_life
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.entities.building import Building
from game.entities.neutral_buildings import FoodStand
from game.events import EventBus
from game.sim.ai_view import AiGameView
from game.sim.timebase import set_sim_now_ms
from game.systems.combat import CombatSystem
from game.systems.protocol import SystemContext
from game.systems.quest import QuestGiverAiInfo, QuestSystem
from config import TILE_SIZE


@pytest.fixture
def scene():
    set_sim_now_ms(10_000)
    hero = Hero(320, 320, hero_class="ranger", hero_id="wk154_reflex", name="Explorer")
    hero.next_meal_due_ms = 999_999
    hero.last_llm_decision_time = 10_000
    hero.gold = 30
    hero.target = {"type": "explore_frontier"}
    hero.set_target_position(800, 320)
    ai = BasicAI(llm_brain=None)
    ai.hero_zones[hero.name] = (hero.x, hero.y)
    yield ai, hero
    daily_life._AMBIENT_MEMORY.pop(hero.hero_id, None)
    set_sim_now_ms(None)


def enemy(hero, distance=30):
    return Enemy(hero.x + distance, hero.y, "goblin")


def view(hero, enemies=(), allies=(), buildings=()):
    return AiGameView(world=None, heroes=(hero, *allies), enemies=tuple(enemies),
                      buildings=tuple(buildings), castle=None, bounties=(), pois=(),
                      player_gold=0, wave=0)


def test_default_explorer_retaliates_after_real_enemy_windup_and_landed_hit(scene):
    ai, hero = scene
    attacker = enemy(hero)
    attacker.target = hero
    attacker.update(0, [hero], [], [])
    started = attacker.attack_windup_seq
    deadline = attacker.attack_windup_resolve_ms
    set_sim_now_ms(deadline)
    attacker.update((deadline - 10_000) / 1000, [hero], [], [])
    incoming = attacker.drain_combat_events()
    assert incoming and incoming[-1]["target_id"] == hero.hero_id
    hp_after_hit = hero.hp
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is attacker and hero.state == HeroState.FIGHTING
    outgoing = CombatSystem().process_combat([hero], [attacker], [])
    assert any(e["type"] == "hero_attack" and e["applied_damage"] > 0 for e in outgoing)
    assert hero.hp == hp_after_hit and attacker.attack_seq == started


def test_acquisition_does_not_restart_pending_enemy_windup_or_hero_cooldown(scene):
    ai, hero = scene
    attacker = enemy(hero)
    attacker.target = hero
    attacker.update(0, [hero], [], [])
    windup = (attacker.attack_windup_seq, attacker.attack_windup_started_ms,
              attacker.attack_windup_resolve_ms, attacker.attack_cooldown)
    hero.attack_cooldown = 723
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is attacker and hero.attack_cooldown == 723
    assert windup == (attacker.attack_windup_seq, attacker.attack_windup_started_ms,
                      attacker.attack_windup_resolve_ms, attacker.attack_cooldown)
    commit = hero._target_commit_until_ms
    for now in range(10_017, 10_300, 17):
        set_sim_now_ms(now)
        ai.update_hero(hero, .017, view(hero, [attacker]))
        assert hero.target is attacker and hero.state == HeroState.FIGHTING
    assert hero._target_commit_until_ms == commit


@pytest.mark.parametrize("task", ["patrol", "explore_frontier", "journey_explore", "visit_poi"])
def test_explicit_ambient_types_can_interrupt(scene, task):
    ai, hero = scene
    hero.target = {"type": task}
    attacker = enemy(hero)
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is attacker


@pytest.mark.parametrize("distance,engages", [(80., True), (80.0001, False)])
def test_direct_range_boundary_uses_exact_2_5_tiles(scene, distance, engages):
    ai, hero = scene
    attacker = enemy(hero, distance)
    original = hero.target
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is (attacker if engages else original)


def test_equal_distance_targets_preserve_roster_order(scene):
    ai, hero = scene
    first, second = enemy(hero, 40), enemy(hero, -40)
    ai.update_hero(hero, .017, view(hero, [first, second]))
    assert hero.target is first


def test_direct_threat_precedes_ally_assistance_and_ally_ties_are_stable(scene):
    ai, hero = scene
    first = Hero(hero.x + 150, hero.y, name="First ally", hero_id="wk154_first")
    second = Hero(hero.x - 150, hero.y, name="Second ally", hero_id="wk154_second")
    first_enemy, second_enemy = enemy(first, 30), enemy(second, -30)
    first.state, first.target = HeroState.FIGHTING, first_enemy
    second.state, second.target = HeroState.FIGHTING, second_enemy
    original, original_goal = hero.target, hero.target_position
    ai.update_hero(hero, .017, view(hero, [second_enemy, first_enemy], [first, second]))
    assert hero.target is first_enemy  # Ally roster order resolves equal distances.
    hero.target, hero.target_position, hero.state = original, original_goal, HeroState.MOVING
    direct = enemy(hero, 80)
    ai.update_hero(hero, .017, view(hero, [first_enemy, second_enemy, direct], [first, second]))
    assert hero.target is direct


def test_actual_melee_pursuit_reaches_a_hit_without_resuming_exploration(scene):
    ai, _ = scene
    hero = Hero(320, 320, hero_id="wk154_melee", name="Melee")
    hero.next_meal_due_ms = 999_999
    hero.last_llm_decision_time = 10_000
    hero.target = {"type": "explore_frontier"}
    hero.set_target_position(800, 320)
    ai.hero_zones[hero.name] = (320, 320)
    attacker = enemy(hero, 75)
    snapshot = view(hero, [attacker])
    combat = CombatSystem()
    hits = []
    for now in range(10_000, 12_000, 17):
        set_sim_now_ms(now)
        ai.update_hero(hero, .017, snapshot)
        assert not isinstance(hero.target, dict)
        hero.update(.017, {"world": None, "buildings": []})
        hits.extend(e for e in combat.process_combat([hero], [attacker], []) if e["type"] == "hero_attack")
        if hits:
            break
    assert hits and hits[0]["applied_damage"] > 0
    assert hero.distance_to(attacker.x, attacker.y) <= hero.attack_range


@pytest.mark.parametrize("invalid", ["dead", "layer", "captured", "inside", "castle"])
def test_invalid_near_enemy_does_not_interrupt(scene, invalid):
    ai, hero = scene
    attacker = enemy(hero)
    if invalid == "dead": attacker.hp = 0
    elif invalid == "layer": attacker.layer = -1
    else: setattr(attacker, {"captured": "is_captured", "inside": "is_inside_building", "castle": "is_inside_castle"}[invalid], True)
    original = hero.target
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is original


@pytest.mark.parametrize("task", ["direct_prompt", "bounty", "quest_offer", "going_home", "shopping", "rest_inn", "get_drink", "buy_meal", "defend_castle", "guard_home", "defend_neutral"])
def test_nonambient_commitments_do_not_acquire_reflex_enemy(scene, task):
    ai, hero = scene
    hero.target = {"type": task}
    attacker = enemy(hero)
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is not attacker


@pytest.mark.parametrize("payload", [{"quest_chain_id": "chain"}, {"rescue_id": "rescue"}, {"bounty_id": "bounty"}])
def test_poi_quest_and_rescue_metadata_are_protected(scene, payload):
    ai, hero = scene
    original = hero.target = {"type": "visit_poi", **payload}
    ai.update_hero(hero, .017, view(hero, [enemy(hero)]))
    assert hero.target is original


@pytest.mark.parametrize("condition", ["retreating", "captured", "inside", "dead"])
def test_ineligible_actor_never_acquires_reflex(scene, condition):
    ai, hero = scene
    if condition == "retreating": hero.state = HeroState.RETREATING
    elif condition == "captured": hero.is_captured = True
    elif condition == "inside": hero.is_inside_building = True
    else: hero.hp = 0; hero.state = HeroState.DEAD
    attacker = enemy(hero)
    ai.update(.017, [hero], view(hero, [attacker]))
    assert hero.target is not attacker


@pytest.mark.parametrize("distance,engages", [(192., True), (192.0001, False)])
def test_assists_actual_fighting_ally_within_exact_six_tiles(scene, distance, engages):
    ai, hero = scene
    ally = Hero(hero.x + distance, hero.y, name="Ally", hero_id="wk154_ally")
    attacker = enemy(ally, 30)
    ally.state, ally.target = HeroState.FIGHTING, attacker
    original = hero.target
    ai.update_hero(hero, .017, view(hero, [attacker], [ally]))
    assert hero.target is (attacker if engages else original)


@pytest.mark.parametrize("invalid", ["idle", "dead", "layer", "captured", "inside", "enemy_removed", "enemy_layer", "enemy_out_of_ally_range"])
def test_assistance_requires_active_ally_and_actual_engagement(scene, invalid):
    ai, hero = scene
    ally = Hero(hero.x + 150, hero.y, name="Ally", hero_id="wk154_ally")
    attacker = enemy(ally, 30)
    ally.state, ally.target = HeroState.FIGHTING, attacker
    roster = [attacker]
    if invalid == "idle": ally.state = HeroState.IDLE
    elif invalid == "dead": ally.hp = 0
    elif invalid == "layer": ally.layer = -1
    elif invalid == "captured": ally.is_captured = True
    elif invalid == "inside": ally.is_inside_building = True
    elif invalid == "enemy_removed": roster = []
    elif invalid == "enemy_layer": attacker.layer = -1
    else: attacker.x = ally.x + ally.attack_range + .01
    original = hero.target
    ai.update_hero(hero, .017, view(hero, roster, [ally]))
    assert hero.target is original


def test_urgent_hunger_still_claims_the_tick_before_ambient_reflex(scene):
    ai, hero = scene
    stand = FoodStand(20, 20)
    hero.next_meal_due_ms = 0
    ai.update_hero(hero, .017, view(hero, [enemy(hero)], buildings=[stand]))
    assert hero.target == {"type": "buy_meal", "food_stand": stand}


def test_wounded_still_exploring_can_defend_then_existing_retreat_priority_runs(scene):
    ai, hero = scene
    hero.hp = max(1, int(hero.max_hp * .2))
    hero.potions = 0
    attacker = enemy(hero)
    snapshot = view(hero, [attacker])
    ai.update_hero(hero, .017, snapshot)
    assert hero.target is attacker and hero.state == HeroState.FIGHTING
    set_sim_now_ms(20_000)
    ai.update_hero(hero, .017, snapshot)
    assert hero.state == HeroState.RETREATING


@pytest.mark.parametrize("invalid", ["removed", "dead", "layer", "inside"])
def test_reflex_target_cleanup_allows_later_ordinary_travel(scene, invalid):
    ai, hero = scene
    attacker = enemy(hero)
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is attacker
    roster = [attacker]
    if invalid == "removed": roster = []
    elif invalid == "dead": attacker.hp = 0
    elif invalid == "layer": attacker.layer = -1
    else: attacker.is_inside_building = True
    # No new threat is published after removal/death; ordinary travel can resume.
    snapshot = view(hero, roster)
    ai.update_hero(hero, .017, snapshot)
    assert hero.target is not attacker
    assert getattr(hero, "_ambient_defense_target", None) is None
    if invalid in ("removed", "dead", "layer"):
        for _ in range(3): ai.update_hero(hero, .017, view(hero))
        assert hero.state == HeroState.MOVING and isinstance(hero.target, dict)


def test_cleanup_does_not_erase_a_replacement_player_task(scene):
    ai, hero = scene
    attacker = enemy(hero)
    ai.update_hero(hero, .017, view(hero, [attacker]))
    replacement = hero.target = {"type": "direct_prompt"}
    hero.set_target_position(800, 320)
    ai.update_hero(hero, .017, view(hero))
    assert hero.target is replacement and hero.target_position == (800, 320)


def test_layer_transition_does_not_restore_old_surface_travel(scene):
    from ai.behaviors.movement import release_invalid_ambient_defense_target
    ai, hero = scene
    attacker = enemy(hero)
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is attacker
    hero.layer = -1
    release_invalid_ambient_defense_target(hero, view(hero, [attacker]))
    assert hero.target is None and hero.target_position is None
    assert hero.state == HeroState.IDLE and hero._ambient_defense_target is None


def test_existing_live_combat_target_is_not_replaced_by_nearer_enemy(scene):
    ai, hero = scene
    committed, nearer = enemy(hero, 100), enemy(hero, 20)
    hero.target, hero.state = committed, HeroState.FIGHTING
    ai.update_hero(hero, .017, view(hero, [nearer, committed]))
    assert hero.target is committed


def _accept_real_quest(scene, kind):
    """Actual default no-LLM offer -> Quest.accept -> objective producer."""
    from ai.behaviors.quest_offer import begin_quest_offer_decision
    ai, hero = scene
    system, bus = QuestSystem(), EventBus()
    poi = Building(20, 20, "poi_shrine")
    quest = system.create_quest("herald", kind, poi if kind == "find_poi" else (20, 20), 100)
    snapshot = replace(view(hero, buildings=[poi]),
                       quests=(quest.to_ai_info(),),
                       quest_givers=(QuestGiverAiInfo("herald", hero.x, hero.y, True, 48),),
                       commands=SimpleNamespace(_sim=SimpleNamespace(quest_system=system, event_bus=bus)))
    begin_quest_offer_decision(ai, hero, "herald", snapshot)
    assert quest.accepted_by == hero.hero_id
    assert hero.state == HeroState.MOVING
    assert hero.target_position == quest.get_goal_position()
    # Refresh exactly as SimEngine's published active-quest view does next tick.
    snapshot = replace(snapshot, quests=tuple(q.to_ai_info() for q in system.get_active_quests()), quest_givers=())
    return system, quest, snapshot, bus


@pytest.mark.parametrize("kind", ["find_poi", "explore_far"])
@pytest.mark.parametrize("threat", ["direct", "ally"])
def test_actual_accepted_quest_task_goal_and_commit_survive_reflex_candidates(scene, kind, threat):
    ai, hero = scene
    _, quest, snapshot, _ = _accept_real_quest(scene, kind)
    original, goal = hero.target, hero.target_position
    commit = getattr(hero, "_frontier_commit_until_ms", 0)
    if threat == "direct":
        attacker = enemy(hero)
        snapshot = replace(snapshot, enemies=(attacker,))
    else:
        ally = Hero(hero.x + 150, hero.y, hero_id="quest_ally", name="Quest ally")
        attacker = enemy(ally, 30)
        ally.target, ally.state = attacker, HeroState.FIGHTING
        snapshot = replace(snapshot, enemies=(attacker,), heroes=(hero, ally))
    ai.update_hero(hero, .017, snapshot)
    assert hero.target is original and hero.target_position == goal
    assert getattr(hero, "_frontier_commit_until_ms", 0) == commit
    assert quest.accepted_by == hero.hero_id and not quest.completed and not quest.failed


@pytest.mark.parametrize("kind", ["find_poi", "explore_far"])
@pytest.mark.parametrize("ended", ["complete", "fail", "removed"])
def test_ended_real_quest_does_not_permanently_shield_old_travel(scene, kind, ended):
    ai, hero = scene
    system, quest, snapshot, bus = _accept_real_quest(scene, kind)
    original, origin = hero.target, (hero.x, hero.y)
    if ended == "complete":
        hero.x, hero.y = quest.get_goal_position()
        revealed = SimpleNamespace(width=32, height=32, visibility=[[2] * 32 for _ in range(32)])
        ctx = SystemContext([hero], [], list(snapshot.buildings), revealed, None, bus)
        system.update(ctx, .017)
        assert quest.completed
        hero.x, hero.y = origin
    elif ended == "fail":
        system._fail(quest, bus, reason="cancelled")
        assert quest.failed
    else:
        system.quests.remove(quest)
    assert hero.target is original  # Same producer task, no synthetic replacement.
    attacker = enemy(hero)
    snapshot = replace(snapshot, quests=tuple(q.to_ai_info() for q in system.get_active_quests()), enemies=(attacker,))
    ai.update_hero(hero, .017, snapshot)
    assert hero.target is attacker


@pytest.mark.parametrize("kind", ["find_poi", "explore_far"])
def test_active_old_quest_does_not_shield_a_new_ambient_task_or_restore_old_quest(scene, kind):
    ai, hero = scene
    _, _, snapshot, _ = _accept_real_quest(scene, kind)
    accepted_task = hero.target
    ambient = hero.target = dict(accepted_task)  # New ambient leg, even at identical goal.
    goal = hero.target_position
    attacker = enemy(hero)
    ai.update_hero(hero, .017, replace(snapshot, enemies=(attacker,)))
    assert hero.target is attacker
    ai.update_hero(hero, .017, snapshot)
    assert hero.target is ambient and hero.target is not accepted_task
    assert hero.target_position == goal


@pytest.mark.parametrize("kind", ["find_poi", "explore_far"])
def test_real_quest_acceptance_replaces_reflex_without_restoring_ambient_trip(scene, kind):
    ai, hero = scene
    attacker = enemy(hero)
    ai.update_hero(hero, .017, view(hero, [attacker]))
    assert hero.target is attacker
    # The prior fight is finished; an offer accepted before the next AI tick
    # must supersede that reflex marker, like other actual task replacements.
    hero.state = HeroState.IDLE
    _, _, snapshot, _ = _accept_real_quest(scene, kind)
    accepted_task, goal = hero.target, hero.target_position
    ai.update_hero(hero, .017, replace(snapshot, enemies=(attacker,)))
    assert hero.target is accepted_task and hero.target_position == goal
    assert getattr(hero, "_ambient_defense_target", None) is None
