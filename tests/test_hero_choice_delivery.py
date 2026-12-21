"""Exercise delayed autonomous orders through the live request and movement paths."""

from types import SimpleNamespace

import pytest

from ai.basic_ai import BasicAI
from ai.behaviors.llm_bridge import apply_llm_decision, request_llm_decision
from ai.behaviors.view_compat import as_ai_view
from ai.decision_moments import moment_validity_window_ms
from ai.task_router import _deliver_pending_llm_reply
from config import TILE_SIZE
from game.entities import Inn
from game.entities.hero import Hero, HeroState
from game.sim.timebase import set_sim_now_ms


class Mailbox:
    provider_name = "mock"
    reply = None

    def request_decision(self, name, context):
        self.context = context

    def get_decision(self, name):
        answer, self.reply = self.reply, None
        return answer


@pytest.fixture
def field():
    set_sim_now_ms(10_000)
    try:
        hero = Hero(20.5 * TILE_SIZE, 20.5 * TILE_SIZE, name="Freya", hero_id="choice")
        hero.state = HeroState.IDLE
        world = SimpleNamespace(width=64, height=64, is_walkable=lambda x, y: True,
                                world_to_grid=lambda x, y: (int(x // TILE_SIZE), int(y // TILE_SIZE)))
        yield BasicAI(Mailbox()), hero, dict(world=world, heroes=[hero], buildings=[], enemies=[])
    finally:
        set_sim_now_ms(None)


def _request_during_patrol(field, task="patrol"):
    ai, hero, state = field
    request_llm_decision(ai, hero, state)
    assert hero.pending_llm_decision
    hero.target = {"type": task}
    hero.set_target_position(15 * TILE_SIZE, 14 * TILE_SIZE)
    set_sim_now_ms(11_000)
    ai.update_hero(hero, 0.05, state)
    assert hero.state == HeroState.MOVING
    return hero.target_position


@pytest.mark.parametrize("task,heading,dx,dy", [
    ("patrol", "NE", 1, -1), ("explore_frontier", "south-west", -1, 1),
])
def test_delayed_compass_reply_redirects_a_walking_hero(field, task, heading, dx, dy):
    ai, hero, state = field
    prior = _request_during_patrol(field, task)
    assert hero.pending_llm_decision
    ai.llm_brain.reply = {"action": "explore", "target": heading, "world_x": -900, "world_y": -900}
    set_sim_now_ms(11_600)
    ai.update_hero(hero, 0.05, state)
    assert not hero.pending_llm_decision and hero.target_position != prior
    assert hero.target["type"] == "explore_frontier"
    x, y = hero.target_position
    assert (x - hero.x) * dx > 0 and (y - hero.y) * dy > 0


def test_directed_scouting_avoids_obstructions(field):
    ai, hero, state = field
    apply_llm_decision(ai, hero, {"action": "explore", "target": "east"}, state)
    blocked = state["world"].world_to_grid(*hero.target_position)
    state["world"].is_walkable = lambda x, y: (x, y) != blocked
    apply_llm_decision(ai, hero, {"action": "explore", "target": "east"}, state)
    assert hero.target_position[0] > hero.x
    assert state["world"].world_to_grid(*hero.target_position) != blocked


def test_delayed_choice_cannot_interrupt_an_accepted_expedition(field):
    ai, hero, state = field
    prior = _request_during_patrol(field, "explore_frontier")
    hero._accepted_quest_trip = (3, hero.target)
    ai.llm_brain.reply = {"action": "explore", "target": "south"}
    view = SimpleNamespace(**state, quests=[SimpleNamespace(quest_id=3, accepted_by=hero.hero_id)],
                           castle=None, bounties=[], pois=[], quest_chains=[], player_gold=0)
    ai.update_hero(hero, 0.05, view)
    assert hero.target_position == prior and not hero.pending_llm_decision


def test_stale_provider_fallback_cannot_replace_patrol(field):
    ai, hero, state = field
    prior = _request_during_patrol(field)
    ai.llm_brain.reply = {"action": "explore", "target": "NE", "decision_source": "fallback"}
    set_sim_now_ms(10_001 + moment_validity_window_ms("idle_seeking_activity"))
    _deliver_pending_llm_reply(ai, hero, as_ai_view(state))
    assert hero.target_position == prior
    assert hero._stale_llm_replies_dropped == 1


def test_old_idle_choice_does_not_turn_hero_away_from_combat(field):
    ai, hero, state = field
    _request_during_patrol(field)
    hero.state = HeroState.FIGHTING
    hero.target = enemy = SimpleNamespace(is_alive=True)
    apply_llm_decision(ai, hero, {"action": "explore", "target": "south"}, state)
    assert hero.state == HeroState.FIGHTING and hero.target is enemy


def _remember_inn(hero, inn):
    return hero.remember_known_place(
        place_type="inn", display_name="Inn", tile=(inn.grid_x, inn.grid_y),
        world_pos=(inn.center_x, inn.center_y), sim_time_ms=10_000,
    ).place_id


def test_exact_live_site_wins_over_closer_namesake_then_cancels_when_lost(field):
    ai, hero, state = field
    near, far = Inn(25, 25), Inn(39, 39)
    state["buildings"] = [near, far]
    _remember_inn(hero, near)
    place_id = _remember_inn(hero, far)
    _request_during_patrol(field)
    ai.llm_brain.reply = {"action": "move_to", "target": place_id}
    ai.update_hero(hero, 0.05, state)
    assert hero.target["target_ref"] is far
    assert hero.target_position[0] > near.center_x and hero.llm_move_request is None
    state["buildings"].remove(far)
    ai.update_hero(hero, 0.05, state)
    assert not (isinstance(hero.target, dict) and hero.target.get("target_ref") is far)


@pytest.mark.parametrize("failure", ["unknown", "demolished", "invented"])
def test_move_to_rejects_unverified_sites(field, failure):
    ai, hero, state = field
    inn = Inn(40, 40)
    state["buildings"].append(inn)
    requested = "inn"
    if failure == "demolished":
        requested = _remember_inn(hero, inn)
        inn.hp = 0
    elif failure == "invented":
        requested = _remember_inn(hero, inn) + "0"
    apply_llm_decision(ai, hero, {"action": "move_to", "target": requested}, state)
    assert hero.last_decision.action == "explore"
    assert not hero.last_llm_action["target"]
    assert hero.llm_move_request is None
