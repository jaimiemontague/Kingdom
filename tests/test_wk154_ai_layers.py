"""Real default-AI acquisition/retention must agree with combat layer legality."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from ai.basic_ai import BasicAI
from ai.behaviors import combat, daily_life, defense, exploration, movement
from ai.behaviors.targeting import release_cross_layer_target
from game.entities.enemy import Enemy
from game.entities.hero import Hero, HeroState
from game.sim.ai_view import AiGameView
from game.sim.contracts import BossEncounterSnapshot
from game.sim.timebase import set_sim_now_ms


@pytest.fixture
def scene():
    set_sim_now_ms(1_000)
    hero = Hero(320, 320, hero_id="wk154_layers", name="Layer hero")
    hero.next_meal_due_ms = 999_999
    hero.last_llm_decision_time = 1_000
    ai = BasicAI(llm_brain=None)
    ai.hero_zones[hero.name] = (hero.x, hero.y)
    yield ai, hero
    daily_life._AMBIENT_MEMORY.pop(hero.hero_id, None)
    set_sim_now_ms(None)


def enemy(x, layer=0):
    actor = Enemy(x, 320, "goblin")
    actor.layer = layer
    return actor


def view(hero, enemies, gate="idle"):
    site = SimpleNamespace(
        center_x=320, center_y=320, x=320, y=320, hp=100,
        building_type="farm" if gate == "economic" else "guild",
        is_under_attack=True, is_neutral=gate in ("economic", "neutral"),
        layer=hero.layer,
    )
    if gate == "home":
        hero.home_building = site
    return AiGameView(
        world=None, heroes=(hero,), enemies=tuple(enemies),
        buildings=() if gate == "idle" else (site,),
        castle=site if gate == "castle" else None,
        bounties=(), pois=(), player_gold=0, wave=0,
    )


@pytest.mark.parametrize("layer", [0, -1])
@pytest.mark.parametrize("gate", ["castle", "home", "economic", "neutral", "idle"])
def test_real_update_rejects_closer_other_layer_and_preserves_tie_order(scene, layer, gate):
    ai, hero = scene
    hero.layer = layer
    wrong = enemy(hero.x, -1 if layer == 0 else 0)
    first, second = enemy(hero.x + 60, layer), enemy(hero.x + 60, layer)
    snapshot = view(hero, [wrong, first, second], gate)
    ai.update_hero(hero, 1 / 60, snapshot)
    assert hero.target is first
    assert hero._target_commit_until_ms > 1_000


@pytest.mark.parametrize("state", [HeroState.MOVING, HeroState.FIGHTING])
@pytest.mark.parametrize("gate", ["castle", "home", "economic", "neutral", "idle"])
def test_real_update_releases_layer_changed_target_before_priority_return(scene, state, gate):
    ai, hero = scene
    stale = enemy(hero.x + 10)
    legal = enemy(hero.x + 60)
    hero.state, hero.target = state, stale
    hero.target_position = (stale.x, stale.y)
    hero._target_commit_until_ms = 50_000
    hero.intent = "engaging_enemy"
    snapshot = view(hero, [stale, legal], gate)
    # The already-built view carries the authoritative entity, not a stale DTO.
    stale.layer = -1
    assert snapshot.enemies[0].layer == -1
    ai.update_hero(hero, 1 / 60, snapshot)
    assert hero.target is legal
    assert hero.target_position != (stale.x, stale.y)
    assert 1_000 < hero._target_commit_until_ms < 50_000


@pytest.mark.parametrize("gate", ["castle", "home", "economic", "neutral"])
def test_valid_target_commitment_is_unchanged(scene, gate):
    ai, hero = scene
    committed, closer = enemy(hero.x + 60), enemy(hero.x + 1)
    hero.state, hero.target = HeroState.MOVING, committed
    hero.target_position = (committed.x, committed.y)
    hero._target_commit_until_ms = 50_000
    ai.update_hero(hero, 1 / 60, view(hero, [closer, committed], gate))
    assert hero.target is committed
    assert hero._target_commit_until_ms == 50_000
    assert hero.target_position == (committed.x, committed.y)


@pytest.mark.parametrize("handler", [combat.handle_fighting, movement.handle_moving])
def test_direct_state_handler_drops_impossible_pursuit_only(scene, handler):
    ai, hero = scene
    stale = enemy(hero.x + 200, -1)
    hero.state = HeroState.FIGHTING if handler is combat.handle_fighting else HeroState.MOVING
    hero.target, hero.target_position = stale, (stale.x, stale.y)
    hero._target_commit_until_ms = 50_000
    hero._bounty_pick_cooldown_until_ms = 77_000
    handler(ai, hero, view(hero, [stale]))
    assert hero.target is None
    assert hero.target_position is None
    assert hero.state == HeroState.IDLE
    assert hero._target_commit_until_ms == 0
    assert hero._bounty_pick_cooldown_until_ms == 77_000


def test_no_legal_enemy_does_not_reacquire_through_idle(scene):
    ai, hero = scene
    stale = enemy(hero.x + 60, -1)
    hero.state, hero.target = HeroState.MOVING, stale
    hero.target_position = (stale.x, stale.y)
    hero._target_commit_until_ms = 50_000
    snapshot = view(hero, [stale])
    for _ in range(3):
        ai.update_hero(hero, 1 / 60, snapshot)
        assert hero.target is not stale
        assert hero.intent != "engaging_enemy"
        assert hero._target_commit_until_ms == 0


def test_ambient_live_enemy_candidates_and_revenge_retention_are_layer_valid(scene):
    ai, hero = scene
    legal, wrong = enemy(hero.x + 256), enemy(hero.x + 256, -1)
    candidates = daily_life.build_daily_life_candidates(ai, hero, view(hero, [wrong, legal]), now_ms=10_000)
    patrol = next(c for c in candidates if c.motive == "monster_patrol")
    assert patrol.target_ref is legal
    memory = dict(active_motive="revenge_hero", active_target_ref=wrong,
                  active_target_xy=(wrong.x, wrong.y), active_primitive="move_enemy")
    assert not daily_life._reapply_ambient_target(ai, hero, view(hero, [wrong]), memory, now_ms=10_000)


def test_missing_layer_retains_surface_semantics(scene):
    ai, hero = scene
    target = enemy(hero.x + 60)
    del target.layer
    ai.update_hero(hero, 1 / 60, view(hero, [target]))
    assert hero.target is target


@pytest.mark.parametrize("task", ["bounty", "direct_prompt", "going_home", "portal", "exit"])
def test_layer_release_leaves_destination_tasks_and_commitments_untouched(scene, task):
    _, hero = scene
    hero.layer = -1
    target = {"type": task, "target_ref": enemy(400)}
    hero.target, hero.target_position = target, (400, 320)
    hero.state = HeroState.MOVING
    hero._target_commit_until_ms = 50_000
    assert not release_cross_layer_target(hero)
    assert hero.target is target
    assert hero.target_position == (400, 320)
    assert hero.state == HeroState.MOVING
    assert hero._target_commit_until_ms == 50_000


def test_boss_snapshot_layer_resolves_only_through_live_view_entity_id(scene):
    ai, hero = scene
    hero.layer = -1
    legal, wrong = enemy(hero.x + 384, -1), enemy(hero.x + 384, 0)

    def snapshot(actor):
        return BossEncounterSnapshot(
            boss_id=actor.entity_id, boss_type="goblin", name="Boss", status="active",
            current_phase="one", current_phase_title="One", hp_pct=1.0,
            position=(actor.x, actor.y),
        )

    good, bad = snapshot(legal), snapshot(wrong)
    unknown = replace(good, boss_id="unresolved")
    state = replace(view(hero, [wrong, legal]), boss_encounters=(bad, unknown, good))
    candidates = daily_life.build_daily_life_candidates(ai, hero, state, now_ms=10_000)
    patrol = next(c for c in candidates if c.motive == "monster_patrol")
    assert patrol.target_ref is good
    legal.layer = 0
    assert not any(c.motive == "monster_patrol" for c in
                   daily_life.build_daily_life_candidates(ai, hero, state, now_ms=10_000))
