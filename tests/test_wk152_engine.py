"""W0 engine seams: launchers survive a tick, loss/death are one-shot, presentation stays separate."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from config import HERO_HIRE_COST
from game.engine import GameEngine
from game.engine_facades.actions import try_hire_hero
from game.engine_facades.camera_display import EngineCameraDisplay
from game.entities.buildings.base import Building
from game.entities.hero import Hero
from game.entities.quest_giver import QuestGiver
from game.events import EventBus, GameEventType
from game.sim.separation import apply_entity_separation
from game.sim.timebase import set_sim_now_ms, set_time_multiplier
from game.sim_engine import SimEngine


@pytest.fixture(autouse=True)
def _clock():
    set_sim_now_ms(0)
    yield
    set_sim_now_ms(0)
    set_time_multiplier(0.5)


def _post_sim():
    sim = SimEngine()
    sim.setup_initial_state()
    post = Building(10, 10, "herald_post")
    post.is_constructed = True
    sim.buildings.append(post)
    giver = QuestGiver(post)
    sim.quest_givers.append(giver)
    # WK165 (quest audit P1-11): Ashwing's Hoard now refuses to launch without a real
    # dragon-cave POI, so the fixture guarantees one regardless of seeded placement.
    from game.entities.poi import POI_DEFINITIONS, PointOfInterest
    if not any(getattr(p, "poi_type", "") == "poi_dragon_cave" for p in sim.pois):
        sim.pois.append(PointOfInterest(20, 12, POI_DEFINITIONS["poi_dragon_cave"]))
    return sim, giver


@pytest.mark.parametrize("chain_type", ["relic_of_the_old_shrine", "blackbanners_toll", "ashwings_hoard"])
def test_unassigned_chain_offer_survives_ticks(chain_type):
    sim, giver = _post_sim()
    sim.heroes.clear()
    chain = sim.create_quest_chain(giver.giver_id, chain_type)
    assert chain.status == "offered"
    for tick in range(3):
        set_sim_now_ms(50 * (tick + 1))
        sim.quest_chain_system.update(sim._build_system_context(), 0.05)
    assert chain.status == "offered"
    assert chain.assigned_hero_id is None
    assert giver.is_open
    assert chain in sim.quest_chain_system.chains


def test_chain_auto_assigns_nearest_healthy_hero_and_progresses():
    sim, giver = _post_sim()
    dead = Hero(giver.x, giver.y, hero_id="dead")
    dead.hp = 0
    captive = Hero(giver.x, giver.y, hero_id="captive")
    captive.is_captured = True
    wounded = Hero(giver.x, giver.y, hero_id="wounded")
    wounded.hp = 1
    near_b = Hero(giver.x + 64, giver.y, hero_id="near_b")
    near_a = Hero(giver.x + 64, giver.y, hero_id="near_a")
    far = Hero(giver.x + 128, giver.y, hero_id="far")
    sim.heroes = [dead, captive, wounded, near_b, far, near_a]
    chain = sim.create_quest_chain(giver.giver_id, "relic_of_the_old_shrine")
    assert chain.assigned_hero_id == "near_a"
    sim.quest_chain_system.update(sim._build_system_context(), 0.05)
    assert chain.status == "active"
    near_a.x, near_a.y = chain.facts["origin_target_position"]
    sim.quest_chain_system.update(sim._build_system_context(), 0.05)
    assert chain.current_phase_index == 1
    assert chain.facts["relic_scouted"] is True


@pytest.mark.parametrize("invalid", ["dead", "captured"])
def test_explicit_ineligible_chain_hero_is_rejected(invalid):
    sim, giver = _post_sim()
    hero = Hero(giver.x, giver.y, hero_id="chosen")
    if invalid == "dead":
        hero.hp = 0
    else:
        hero.is_captured = True
    sim.heroes = [hero]
    assert sim.create_quest_chain(giver.giver_id, "relic_of_the_old_shrine", hero_id="chosen") is None
    assert sim.quest_chain_system.chains == []


def test_explicit_wounded_hero_is_respected():
    sim, giver = _post_sim()
    hero = Hero(giver.x, giver.y, hero_id="chosen")
    hero.hp = 1
    sim.heroes = [hero]
    chain = sim.create_quest_chain(giver.giver_id, "relic_of_the_old_shrine", hero_id="chosen")
    assert chain.assigned_hero_id == "chosen"
    assert chain.status == "active"


@pytest.mark.parametrize("selected_full", [False, True])
def test_hire_falls_through_full_guild(selected_full):
    engine = GameEngine(headless=True)
    messages = []
    engine.hud = SimpleNamespace(add_message=lambda *args: messages.append(args))
    guilds = [b for b in engine.buildings if hasattr(b, "can_hire")]
    first, available = guilds[:2]
    first.heroes_hired = first.max_heroes
    engine.selected_building = first if selected_full else None
    engine.economy.player_gold = HERO_HIRE_COST
    before = len(engine.heroes)
    try_hire_hero(engine)
    assert len(engine.heroes) == before + 1
    assert engine.heroes[-1].home_building is available
    assert engine.economy.player_gold == 0
    assert all("full" not in text for text, _color in messages)


def test_hire_reports_full_only_when_every_guild_is_full():
    engine = GameEngine(headless=True)
    messages = []
    engine.hud = SimpleNamespace(add_message=lambda *args: messages.append(args))
    for guild in engine.buildings:
        if hasattr(guild, "can_hire"):
            guild.heroes_hired = guild.max_heroes
    engine.economy.player_gold = HERO_HIRE_COST
    count = len(engine.heroes)
    try_hire_hero(engine)
    assert len(engine.heroes) == count
    assert engine.economy.player_gold == HERO_HIRE_COST
    assert messages[-1][0] == "Guild is full!"


def test_castle_loss_emits_once_pauses_and_freezes_sim_clock():
    engine = GameEngine(headless=True)
    losses, messages = [], []
    engine.event_bus.subscribe(GameEventType.CASTLE_DESTROYED, losses.append)
    engine.event_bus.subscribe(GameEventType.HUD_MESSAGE, messages.append)
    castle = next(b for b in engine.buildings if b.building_type == "castle")
    castle.hp = 0
    engine.update(0.05)
    assert engine.paused
    assert len(losses) == 1
    assert losses[0]["x"] == castle.center_x
    clock = engine.sim._sim_now_ms
    engine.update(0.05)
    assert engine.sim._sim_now_ms == clock
    # A forced lower-level tick still cannot re-emit the terminal event.
    engine.sim.update(0.05, engine.get_game_state())
    engine._flush_event_bus()
    assert len(losses) == 1
    assert sum("GAME OVER" in event["text"] for event in messages) == 1


def test_dead_hero_event_and_guild_release_happen_once():
    engine = GameEngine(headless=True)
    guild = next(b for b in engine.buildings if b.building_type == "warrior_guild")
    hero = Hero(guild.center_x, guild.center_y, hero_id="fallen", name="Aldous")
    hero.home_building = guild
    guild.heroes_hired = 1
    hero.hp = 0
    hero._last_killer_type = "wolf"
    engine.heroes.append(hero)
    deaths = []
    engine.event_bus.subscribe(GameEventType.HERO_DIED, deaths.append)
    for _ in range(2):
        engine.sim._dead_entity_dirty = True
        engine.update(0.05)
    assert guild.heroes_hired == 0
    assert deaths == [{
        "type": "hero_died", "hero_id": "fallen", "name": "Aldous",
        "x": hero.x, "y": hero.y, "killer_type": "wolf",
        # W1 additive actual-death sprite metadata; original payload is retained.
        "time_ms": 50, "hero_class": "warrior", "facing": 1, "layer": 0,
        "size": hero.size, "is_inside_building": False,
        "level": 1,  # wk178: the death notice names the hero's level
    }]


def test_castle_hidden_peasant_neither_pushes_nor_is_pushed():
    hidden = SimpleNamespace(x=100.0, y=100.0, is_alive=True, is_inside_castle=True)
    outside = SimpleNamespace(x=105.0, y=100.0, is_alive=True)
    sim = SimpleNamespace(heroes=[outside], peasants=[hidden], enemies=[], guards=[], tax_collector=None)
    apply_entity_separation(sim, 0.05)
    assert (hidden.x, hidden.y) == (100.0, 100.0)
    assert (outside.x, outside.y) == (105.0, 100.0)


def test_castle_recenter_calls_ursina_rig_and_keeps_2d_state():
    seen = []
    castle = SimpleNamespace(building_type="castle", hp=10, center_x=1200.0, center_y=1000.0)
    engine = SimpleNamespace(
        buildings=[castle], zoom=2.0, default_zoom=1.0,
        window_width=800, window_height=600, camera_x=0, camera_y=0,
        _ursina_recenter_fn=lambda x, y: seen.append((x, y)),
    )
    EngineCameraDisplay(engine).center_on_castle()
    assert seen == [(1200.0, 1000.0)]
    assert engine.zoom == 1.0
    assert (engine.camera_x, engine.camera_y) == (800.0, 700.0)


def test_engine_sets_particle_mode_before_dispatching_first_event():
    order = []
    vfx = SimpleNamespace(
        set_world_particles_enabled=lambda enabled: order.append(("mode", enabled)),
        on_event=lambda event: order.append(("event", event["type"])),
    )
    bus = EventBus()
    bus.subscribe("*", vfx.on_event)
    engine = SimpleNamespace(vfx_system=vfx, event_bus=bus, audio_system=None, _ursina_skip_world_render=True)
    bus.emit({"type": "hero_attack"})
    GameEngine._flush_event_bus(engine)
    assert order == [("mode", False), ("event", "hero_attack")]
    engine._ursina_skip_world_render = False
    GameEngine._flush_event_bus(engine)
    assert order[-1] == ("mode", True)

