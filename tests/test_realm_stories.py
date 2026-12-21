"""Integration checks for the director, real destinations and player-visible claims."""
from concurrent.futures import Future
from copy import copy
import json
from types import SimpleNamespace

import pytest

import config
from ai import storyteller
from ai.basic_ai import BasicAI
from ai.story_dialogue import response
from game.engine import GameEngine
from game.engine_facades import actions
from game.entities.hero import HeroState
from game.sim.timebase import set_sim_now_ms
from game.systems.expeditions import bearing, center, label, slug
from game.systems.hero_memory import stable_place_id


class Script:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def request_story(self, prompt, brief, *, director):
        self.calls.append((director, prompt, json.loads(brief)))
        result = Future()
        result.set_result(json.dumps(self.answers.pop(0)))
        return result


@pytest.fixture
def game(monkeypatch):
    monkeypatch.setattr(config, "KINGDOM_STORIES", True)
    engine = GameEngine(headless=True, playtest_start=False)
    engine.ai_controller = BasicAI()
    for _ in range(3):
        actions.try_hire_hero(engine)
    stories = engine.sim.stories
    stories.lives.update(0)
    yield engine, stories, *engine.heroes[:2]
    set_sim_now_ms(None)


def _offer(s, hero, lead, *, ask=False, ally=None):
    options = {str(ally.hero_id): ally} if ally else {}
    choice = {"choice": lead.key, "petition": ask, "supplies": False,
              "ally": str(ally.hero_id) if ally else ""}
    brain = Script({"answer": "join"})
    s._resolve(("propose", hero, [lead], options), choice, brain)
    if ally and s.turn:
        turn, s.turn = s.turn, None
        s._resolve(turn.payload, turn.read(0), brain)


def _trail(s, monkeypatch):
    sim = s.sim
    site = sim.lair_system.lairs[0]
    x, y = center(site)
    enemy = SimpleNamespace(x=x, y=y, layer=0, is_alive=True, raid_source_id=str(site.entity_id),
                            raid_lair_type=slug(site))
    monkeypatch.setattr(sim, "enemies", [enemy])
    monkeypatch.setattr(sim, "_tile_currently_visible", lambda *_: False)
    s._read_tracks()
    assert not s.trails
    monkeypatch.setattr(sim, "_tile_currently_visible", lambda *_: True)
    enemy.raid_source_id = "invented"
    s._read_tracks()
    assert not s.trails
    enemy.raid_source_id = str(site.entity_id)
    s._read_tracks()
    lead = s._leads()[str(site.entity_id)]
    assert lead.direction == bearing(center(s.castle), center(site))
    assert lead.kind == "trail" and label(site).lower() not in lead.objective.lower()
    return lead


def test_scripted_wave_is_never_evidence_for_an_aligned_camp(game, monkeypatch):
    _, s, *_ = game
    site = s.sim.lair_system.lairs[0]
    s._wave({"name": "Goblin wave", "origin": center(site)})
    assert bearing(center(s.castle), center(site)) in s.news[0]
    assert not s.trails and "camp" not in s.news[0].lower()
    assert not any(lead.kind == "trail" for lead in s._leads().values())
    lead = _trail(s, monkeypatch)
    site.hp = 0
    s._read_tracks()
    assert lead.key not in s.trails and lead.key not in s._leads()


def test_director_and_hero_cannot_publish_prose_or_create_a_destination(game):
    _, s, hero, _ = game
    brain = Script({"tradition": "Moon Tower", "theme": "quiet", "hero": "fake",
                    "history": "Find the Moon Tower north of here"})
    history = s.history
    s._direct(brain)
    s._direct(brain)
    assert brain.calls[0][0] and s.theme == "quiet" and not s.cast
    assert s.history == history
    lead = next(iter(s._leads().values()))
    s._resolve(("propose", hero, [lead], {}), {"choice": "Moon Tower", "reason": "Moon Tower"}, None)
    assert s.expeditions[0].source == "system" and s.expeditions[0].lead is lead
    assert "Moon Tower" not in str((s.news, hero.story_plan, hero.plan_reason, hero.life.memories))
    assert response(s, hero, "What's the history of this place?") == history
    assert "Moon Tower" not in response(s, hero, "What's new?", "There's a Moon Tower at 22, 53.")


def test_scout_checks_the_warned_approach_without_promising_a_camp(game):
    _, s, hero, _ = game
    lead = next(l for l in s._leads().values() if l.kind == "survey")
    assert not lead.site.is_discovered
    s._wave({"name": "Goblin Raid", "origin": lead.anchor})
    _offer(s, hero, lead)
    assert not s.expeditions
    s._all_clear({"name": "Other battle"})
    assert s.alarm
    s._all_clear({"name": "Goblin Raid"})
    _offer(s, hero, lead)
    assert lead.direction in hero.plan_reason and "alarm" in hero.plan_reason
    assert label(lead.site) not in hero.story_plan
    assert "camp" not in hero.story_plan and not s.trails
    assert response(s, hero, "Can you go northeast?") is None
    trip, = s.expeditions
    trip.advance("report", 500)
    hero.state = HeroState.RESTING
    hero.is_inside_building = True
    hero.inside_building = trip.home
    hero.x, hero.y = center(trip.home)
    assert trip.update(s.sim, 600) == "reported"


def test_inert_landmark_cannot_start_or_finish_a_survey(game):
    _, s, hero, _ = game
    lead = next(l for l in s._leads().values() if l.kind == "survey")
    _offer(s, hero, lead, ask=True)
    assert hero.petition
    s.sim.pois.remove(lead.site)
    assert lead.site in s.sim.buildings and lead.key not in s._leads()
    assert "withdrawn" in s.answer(hero, "yes")
    assert not s.expeditions


def test_site_replacement_between_offer_acceptance_and_return(game):
    engine, s, hero, _ = game
    lead = next(l for l in s._leads().values() if l.kind == "watch")
    buildings = s.sim.buildings
    i = buildings.index(lead.site)
    buildings[i] = copy(lead.site)
    assert not lead.valid(buildings)
    _offer(s, hero, lead)
    assert not s.expeditions
    buildings[i] = lead.site
    _offer(s, hero, lead, ask=True)
    assert hero.petition
    lead.site.hp = 0
    assert "withdrawn" in response(s, hero, "yes")
    assert not hero.petition and not hero.story_plan and not s.expeditions
    assert hero.life.trust == 0 and not s.stats["reported"]


def test_withdrawal_leaves_an_intervening_player_order_intact(game):
    _, s, hero, _ = game
    lead = next(iter(s._leads().values()))
    _offer(s, hero, lead)
    order = hero.target = {"type": "direct_prompt"}
    hero.state = HeroState.MOVING
    lead.site.hp = 0
    s.update(500)
    assert hero.target is order and not hero.story_plan and not s.stats["reported"]


def test_invitation_consent_petition_and_party_report(game):
    _, s, hero, friend = game
    lead = next(l for l in s._leads().values() if l.kind == "watch")
    _offer(s, hero, lead, ask=True, ally=friend)
    trip, = s.expeditions
    assert friend.name in hero.petition and friend._personal_plan is trip
    assert response(s, hero, "wait") and trip.phase == "asking"
    assert response(s, hero, "go ahead!") and trip.phase == "meet"
    assert hero.life.trust == 1
    hero.x, hero.y = friend.x, friend.y = trip.rally
    trip.update(s.sim, 100)
    assert trip.together and trip.phase == "out"
    hero.x, hero.y = friend.x, friend.y = lead.destination
    trip.update(s.sim, 500)
    assert trip.phase == "observe" and not trip.finding
    trip.update(s.sim, 9_000)
    assert trip.phase == "report" and not s.stats["reported"]
    hero.x, hero.y = trip.rally
    hero.state = HeroState.FIGHTING
    assert not trip.update(s.sim, 9_500)
    hero.state = HeroState.IDLE
    s.update(10_000)
    assert s.stats["reported"] == 1 and hero.name in s.news[0]
    assert not hero.story_plan and not friend.story_plan
    assert hero.life.ties[str(friend.hero_id)] > 0


def test_companion_can_decline_and_sovereign_can_refuse(game):
    _, s, hero, friend = game
    lead = next(iter(s._leads().values()))
    ally_id = str(friend.hero_id)
    brain = Script({"answer": "decline"})
    s._resolve(("propose", hero, [lead], {ally_id: friend}),
               {"choice": lead.key, "ally": ally_id, "petition": True}, brain)
    s._resolve(s.turn.payload, s.turn.read(10), brain)
    assert not s.expeditions[0].friend and friend.name not in hero.petition
    assert "declined" in friend.life.memories[-1]
    assert response(s, hero, "no") and hero.life.trust == -1
    assert not s.expeditions and not hero.petition


def test_fog_and_death_prevent_new_reports_and_stale_chat_directions(game, monkeypatch):
    _, s, hero, _ = game
    lead = _trail(s, monkeypatch)
    # Remove the test witness before building general AI context.
    s.sim.enemies.clear()
    _offer(s, hero, lead)
    trip, = s.expeditions
    hero.x, hero.y = lead.destination
    trip.update(s.sim, 100)
    monkeypatch.setattr(s.sim, "_tile_currently_visible", lambda *_: False)
    assert trip.update(s.sim, 3_000) == "unconfirmed"
    assert not trip.finding
    monkeypatch.setattr(s.sim, "_tile_currently_visible", lambda *_: True)
    assert not trip.update(s.sim, 3_500) and trip.phase == "report"
    assert lead.direction in trip.finding
    site = lead.site
    question = f"Where is the {label(site)}?"
    key = stable_place_id(slug(site), site.grid_x, site.grid_y)
    hero.known_places[key] = SimpleNamespace(is_destroyed=False)
    monkeypatch.setattr(s.sim, "_tile_ever_seen", lambda *_: True)
    assert lead.direction in response(s, hero, question)
    site.hp = 0
    hero.x, hero.y = trip.rally
    s.update(4_000)
    assert "haven't confirmed" in response(s, hero, question)
    assert not s.expeditions and not s.stats["reported"]


def test_invalid_delayed_replies_are_bounded():
    future = Future()
    turn = storyteller.Turn(future, 90, ())
    assert turn.read(40) is None
    assert turn.read(91) == {} and future.cancelled()
    for result in ('[]', '{"choice":{"x":200}}', 'not JSON', 'x' * 1025):
        future = Future()
        future.set_result(result)
        assert storyteller.Turn(future, 90, ()).read(50) == {}
