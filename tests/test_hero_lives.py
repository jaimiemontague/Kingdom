"""Recreate the marketplace encounter, loss, recruitment and relationship arcs."""
from types import SimpleNamespace

import config
from game.entities.hero import Hero
from game.events import EventBus
from game.sim.hero_profile import build_hero_profile_snapshot
from game.systems.hero_lives import HeroLives, life_context, remember, trust


def _hero(name, role="ranger"):
    hero = Hero(0, 0, hero_class=role, name=name, hero_id=f"h_{name}")
    hero.personality = "balanced and reliable"
    return hero


def _start(*heroes):
    sim = SimpleNamespace(heroes=list(heroes), event_bus=EventBus())
    paper = []
    lives = HeroLives(sim, paper.append)
    lives.update(0)
    return lives, paper


def _event(lives, kind, **data):
    bus = lives.sim.event_bus
    bus.emit(dict(type=kind, **data))
    bus.flush()
    assert not bus.subscriber_faults


def _visit(hero, room):
    hero.inside_building = room
    hero.is_inside_building = room is not None


def test_biographies_are_stable_and_feed_profile_without_map_promises():
    a, b = _hero("Freya"), _hero("Nova", "cleric")
    assert life_context(a) == {}
    _start(a, b)
    second = _hero("Freya")
    _start(second)
    assert life_context(a) == life_context(second)
    assert a.life.origin != b.life.origin
    assert not a.life.news and not a.life.memories
    profile = build_hero_profile_snapshot(a)
    assert profile.narrative.personal_goal == a.life.goal
    assert profile.narrative.origin_hint == a.life.origin
    assert not profile.known_places
    remember(a, "encounter", "I met Nova.", 1)
    dto = life_context(a)
    dto["memories"].clear()
    assert a.life.memories == ["I met Nova."]


def test_freya_remembers_real_conversation_loss_and_close_call(monkeypatch):
    monkeypatch.setattr(config, "HERO_LIFE_WITNESS_TILES", 5)
    f, n, distant, below = map(_hero, ("Freya", "Nova", "Aldric", "Brock"))
    lives, paper = _start(f, n, distant, below)
    market = SimpleNamespace(building_type="marketplace", grid_x=3, grid_y=5)
    _visit(f, market)
    _visit(n, market)
    n.life.news.append("Nova reached level 2.")
    _event(lives, "motive_changed", hero_id=f.hero_id, phase="dwell", partner_id=n.hero_id)
    assert "Nova" in f.life.memories[-1] and "Marketplace" in f.life.memories[-1]
    assert "Freya" in n.life.memories[-1]
    assert n.life.news[-1] in f.life.news
    _visit(f, None)
    _visit(n, None)
    n.hp = 0
    distant.x = config.TILE_SIZE * 6
    below.layer = -1
    f.hp = 1
    _event(lives, "hero_died", hero_id=n.hero_id, name=n.name, hero_class=n.hero_class, x=0, y=0)
    lives.update(3_000)
    assert f.life.loss == n.name and f.life.mood == "grieving"
    assert n.name in f.life.goal
    assert any(m.event_type == "near_death" for m in f.profile_memory)
    assert not distant.life.loss and not distant.life.news
    assert not below.life.loss and not below.life.news
    assert any(n.name in line for line in paper)
    recruit = _hero("Asha")
    lives.sim.heroes.append(recruit)
    lives.update(4_000)
    assert any(n.name in fact for fact in recruit.life.news)
    assert not recruit.life.loss
    lives.update(200_000)
    assert f.life.mood != "grieving"
    assert f.life.loss == n.name


def test_only_the_same_room_can_pass_news_and_a_visit_is_not_counted_every_tick():
    a, b = _hero("Otto"), _hero("Joy")
    lives, _ = _start(a, b)
    _visit(a, SimpleNamespace(building_type="inn", grid_x=2, grid_y=4))
    _visit(b, SimpleNamespace(building_type="inn", grid_x=2, grid_y=3))
    a.life.news.append("Otto defeated a goblin.")
    lives.update(3_000)
    assert not b.life.news
    _visit(b, a.inside_building)
    lives.update(5_000)
    assert b.life.news == a.life.news
    initial = a.life.ties.copy()
    lives.update(6_000)
    assert initial == a.life.ties
    assert initial[b.hero_id] > 0


def test_competition_can_become_friendship_and_the_party_ends_when_one_dies(monkeypatch):
    monkeypatch.setattr(config, "HERO_LIFE_PARTY_AFFINITY", 2)
    a, b = _hero("Quinn", "warrior"), _hero("Evan", "warrior")
    a.personality = "brave and aggressive"
    lives, paper = _start(a, b)
    _event(lives, "hero_attack", attacker_id=a.hero_id, target_id="e1")
    _event(lives, "hero_attack", attacker_id=b.hero_id, target_id="e2")
    assert not a.life.ties
    _event(lives, "hero_attack", attacker_id=b.hero_id, target_id="e1")
    assert a.life.rival == b.name and b.life.ties[a.hero_id] < 0
    lives.bond(a, b, 8)
    assert not a.life.rival and not b.life.rival
    assert a.life.party and a.life.party == b.life.party
    assert a.life.companion == b.name and b.life.companion_id == a.hero_id
    assert any(a.life.party in line for line in paper)
    b.hp = 0
    _event(lives, "hero_died", hero_id=b.hero_id, name=b.name, x=1, y=1)
    assert not a.life.party and not a.life.companion and not a.life.companion_id


def test_healing_paid_bounties_and_losses_fill_real_memories():
    a, b = _hero("Grace", "cleric"), _hero("Jo")
    lives, _ = _start(a, b)
    _event(lives, "hero_heal", healer_id=a.hero_id, target_id=b.hero_id, applied_heal=0)
    assert not a.life.ties
    _event(lives, "hero_heal", healer_id=a.hero_id, target_id=b.hero_id, applied_heal=22)
    assert b.life.ties[a.hero_id] > 0
    assert any(a.name in text for text in b.life.memories)
    _event(lives, "bounty_claimed", hero_id=b.hero_id, reward=150, paid=40)
    assert b.life.trust > 0
    assert "40 gold" in b.life.memories[-1]
    trust(b, -100)
    lives.update(1_000)
    assert b.life.mood == "wary"
    _event(lives, "lair_cleared", hero=b.name, lair_type="goblin_camp")
    for i in range(50):
        b.record_profile_memory(event_type="discovered_place", summary=f"Place {i}", sim_time_ms=2_000+i)
    assert any("cleared the goblin camp" in text for text in life_context(b)["memories"])
