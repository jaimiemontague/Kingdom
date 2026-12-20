"""No network. Exercise both the live worker path and fixed simulation-time decisions."""
import json
from concurrent.futures import Future
from types import SimpleNamespace

import pytest

import config
from ai.llm_brain import LLMBrain
from game.console import process_command
from game.entities.building import Castle, Marketplace
from game.entities.enemy import Goblin, SkeletonArcher
from game.entities.lair import GoblinCamp, WolfDen
from game.events import EventBus
from game.sim.timebase import set_sim_now_ms
from game.sim_engine import SimEngine
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.systems.enemy_commander import EnemyCommander
from game.systems.lairs import LairSystem, LAIR_REGROWTH_START_SEC, raid_start_sec
from game.systems.protocol import SystemContext
from game.systems.wave_events import WaveEventSystem
from game.world import TileType


class OpenWorld:
    width, height = config.MAP_WIDTH, config.MAP_HEIGHT

    def get_tile(self, x, y):
        return TileType.GRASS

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def is_buildable(self, x, y, w, h):
        return self.is_walkable(x, y) and self.is_walkable(x + w - 1, y + h - 1)

    def world_to_grid(self, x, y):
        return int(x // config.TILE_SIZE), int(y // config.TILE_SIZE)


@pytest.fixture
def town():
    set_sim_now_ms(0)
    world = OpenWorld()
    lairs = LairSystem(world, opening_start_ms=0)
    cx, cy = world.width // 2, world.height // 2
    camp = GoblinCamp(cx - 30, cy)
    lairs.lairs.append(camp)
    ctx = SystemContext([], [], [Castle(cx, cy), camp], world, None, EventBus())
    lairs.commander = EnemyCommander()
    yield lairs, ctx, lairs.commander
    set_sim_now_ms(0)


def test_sim_time_cadence_and_late_reply_fallback(town):
    lairs, ctx, cmd = town
    calls = []

    def request(prompt, payload):
        calls.append(Future())
        return calls[-1]

    brain = SimpleNamespace(request_enemy_orders=request)
    cmd.update(brain, lairs, ctx)
    calls[0].set_result('{"rallies":{"wave":"W"}}')
    cmd.update(brain, lairs, ctx)
    assert len(calls) == 1 and not cmd.routes
    set_sim_now_ms(config.COMMANDER_REPLY_WINDOW_MS)
    cmd.update(brain, lairs, ctx)
    assert cmd.routes == {"wave": "W"}
    set_sim_now_ms(config.COMMANDER_INTERVAL_MS)
    cmd.update(brain, lairs, ctx)
    assert len(calls) == 2
    calls[1].set_running_or_notify_cancel()
    set_sim_now_ms(config.COMMANDER_INTERVAL_MS + config.COMMANDER_REPLY_WINDOW_MS)
    cmd.update(brain, lairs, ctx)
    calls[1].set_result('{"rallies":{"wave":"S"}}')
    cmd.update(brain, lairs, ctx)
    assert not cmd.routes and cmd.rebuild is None


@pytest.mark.parametrize("bad", [
    "not JSON", None, "[]", '{"rallies":{"wave":"W"},"target":"castle"}',
    '{"rallies":{"wave":[1,2]}}', '{"rallies":{"unknown":"N"}}',
    '{"rebuild":{"site":"N","type":"dragon"}}', '{"rebuild":{"type":"wolf_den","site":[0,0]}}',
])
def test_untrusted_orders_cannot_set_targets_or_invent_sites(town, bad):
    lairs, ctx, cmd = town
    cmd._briefing(lairs, ctx, 0)
    cmd._accept('{"rallies":{"wave":"W"}}')
    cmd._accept(bad)
    assert not cmd.routes and cmd.rebuild is None
    assert not ctx.enemies and len(lairs.lairs) == 1


def test_real_worker_and_toggle_have_no_effect_on_existing_hero_decisions(town, monkeypatch):
    lairs, ctx, cmd = town
    lairs.commander = None

    def complete(system_prompt, user_prompt, timeout):
        data = json.loads(user_prompt)
        assert data["castle"] and data["town"] and not data["rebuild_sites"]
        return '{"rallies":{"wild":"E","wave":"S"}}'

    provider = SimpleNamespace(name="stub", complete=complete)
    monkeypatch.setattr(LLMBrain, "_create_provider", lambda self: provider)
    brain = LLMBrain("openai")
    sim = SimpleNamespace(lair_system=lairs, wave_event_system=WaveEventSystem(), enemies=ctx.enemies,
                          ai_controller=SimpleNamespace(llm_brain=brain))
    engine = SimpleNamespace(sim=sim, ai_controller=sim.ai_controller)
    try:
        brain.responses["hero"] = {"action": "retreat"}
        assert SimEngine._update_enemy_commander(sim, ctx) is None
        process_command(engine, "/commander on")
        cmd = SimEngine._update_enemy_commander(sim, ctx)
        assert cmd.pending.result(timeout=2)
        set_sim_now_ms(config.COMMANDER_REPLY_WINDOW_MS)
        SimEngine._update_enemy_commander(sim, ctx)
        assert cmd.routes == {"wild": "E", "wave": "S"}
        sim.wave_event_system._drain_plan(ctx, [(Goblin, 320, 320, None)], None, [], 1)
        assert ctx.enemies[0]._rally
        process_command(engine, "/commander off")
        assert SimEngine._update_enemy_commander(sim, ctx) is None
        assert sim.wave_event_system.commander is None and ctx.enemies[0]._rally is None
        assert brain.responses == {"hero": {"action": "retreat"}}
    finally:
        brain.stop()


def test_mock_provider_leaves_commander_off():
    brain = LLMBrain("mock")
    try:
        brain.set_enemy_commander(True)
        assert not brain.enemy_commander_enabled
    finally:
        brain.stop()


def test_provider_exception_returns_normal_orders(town, monkeypatch):
    lairs, ctx, cmd = town

    def fail(**kwargs):
        raise TimeoutError

    monkeypatch.setattr(LLMBrain, "_create_provider", lambda self: SimpleNamespace(name="stub", complete=fail))
    brain = LLMBrain("openai")
    try:
        brain.set_enemy_commander(True)
        cmd.routes = {"wave": "N"}
        cmd.update(brain, lairs, ctx)
        assert cmd.pending.result(timeout=2) is None
        set_sim_now_ms(config.COMMANDER_REPLY_WINDOW_MS)
        cmd.update(brain, lairs, ctx)
        assert not cmd.routes and cmd.rebuild is None
    finally:
        brain.stop()


@pytest.mark.parametrize("tier", [DifficultyLevel.EASY, DifficultyLevel.HARD])
def test_ambient_orders_respect_scaled_hp_and_do_not_create_extra_monsters(town, tier):
    lairs, ctx, cmd = town
    lairs.difficulty = DifficultySystem()
    lairs.difficulty.set_difficulty(tier)
    camp = lairs.lairs[0]
    cmd._briefing(lairs, ctx, 0)
    cmd._accept(json.dumps({"rallies": {lairs._raid_key(camp): "NE"}}))
    set_sim_now_ms(int(config.LAIR_OPENING_DORMANT_SECONDS * 1000))
    assert not [e for e in lairs.spawn_enemies(0.01, ctx.buildings) if not getattr(e, "lair_raider", False)]
    camp.spawn_timer = camp.spawn_interval_sec
    pack = [e for e in lairs.spawn_enemies(0.01, ctx.buildings) if not getattr(e, "lair_raider", False)]
    assert pack and all(e._rally.hp == e.hp == e.max_hp for e in pack)


def test_commander_does_not_offer_road_footprints(town):
    lairs, ctx, cmd = town
    cmd.next_request_ms = int(LAIR_REGROWTH_START_SEC * 1000)
    cmd._briefing(lairs, ctx, 0)
    x, y = cmd.sites["N"]
    ctx.world.get_tile = lambda gx, gy: TileType.PATH if gy == y + 1 else TileType.GRASS
    cmd._briefing(lairs, ctx, 0)
    assert cmd.sites and all(not sy <= y + 1 <= sy + 2 for _, sy in cmd.sites.values())


def test_rebuild_order_cannot_override_live_or_session_cap(town):
    from game.systems.lairs import LAIR_REGROWTH_MIN_LIVE, LAIR_REGROWTH_SESSION_CAP
    lairs, ctx, cmd = town
    cmd.rebuild = ("wolf_den", 10, 10)
    for i in range(LAIR_REGROWTH_MIN_LIVE - 1):
        lairs.lairs.append(GoblinCamp(40 + 4 * i, 10))
    assert lairs._maybe_regrow_lair(LAIR_REGROWTH_START_SEC, ctx.buildings) is None
    lairs.lairs.clear()
    lairs._regrown_total = LAIR_REGROWTH_SESSION_CAP
    assert lairs._maybe_regrow_lair(lairs._regrowth_next_check_sec, ctx.buildings) is None


@pytest.mark.parametrize("block", [False, True])
def test_rebuild_respects_schedule_and_rechecks_site(town, block):
    lairs, ctx, cmd = town
    cmd.next_request_ms = int(LAIR_REGROWTH_START_SEC * 1000)
    cmd._briefing(lairs, ctx, 0)
    cmd._accept('{"rebuild":{"type":"wolf_den","site":"S"}}')
    site = cmd.sites["S"]
    if block:
        ctx.buildings.append(Marketplace(*site))
    assert lairs._maybe_regrow_lair(LAIR_REGROWTH_START_SEC - 1, ctx.buildings) is None
    built = lairs._maybe_regrow_lair(LAIR_REGROWTH_START_SEC, ctx.buildings)
    assert built is not None and built in ctx.buildings
    assert ((built.grid_x, built.grid_y) == site) is not block
    if not block:
        assert isinstance(built, WolfDen)
    assert lairs._maybe_regrow_lair(LAIR_REGROWTH_START_SEC, ctx.buildings) is None
    assert lairs._regrown_total == 1


def test_raider_keeps_birth_waypoint_then_picks_nearest_objective(town):
    lairs, ctx, cmd = town
    camp = lairs.lairs[0]
    cmd._briefing(lairs, ctx, 0)
    cmd._accept(json.dumps({"rallies": {lairs._raid_key(camp): "N"}}))
    set_sim_now_ms(round(raid_start_sec() * 1000))
    raider = lairs.spawn_enemies(0.016, ctx.buildings)[0]
    assert raider.lair_raider and raider.target is ctx.buildings[0]
    order = raider._rally
    cmd._accept("{}")
    initial_distance = raider.distance_to(order.x, order.y)
    assert cmd.march(raider, lairs, ctx.buildings, 0.1, order.progress_ms)
    assert raider.distance_to(order.x, order.y) < initial_distance
    assert raider._rally is order
    raider.x, raider.y = order.x, order.y
    tx, ty = cmd.points["N"]
    market = Marketplace(tx + 2, ty)
    market.construction_started = True
    ctx.buildings.append(market)
    assert not cmd.march(raider, lairs, ctx.buildings, 0.1, order.progress_ms + 1)
    assert raider._rally is None and raider.target is market and raider._raid_objective is market


@pytest.mark.parametrize("kind", [Goblin, SkeletonArcher])
def test_damage_or_stall_ends_approach_and_restores_normal_combat(town, kind):
    lairs, ctx, cmd = town
    cmd._briefing(lairs, ctx, 0)
    cmd._accept('{"rallies":{"wild":"E"}}')
    for hit in (True, False):
        enemy = kind(320, 320)
        cmd.dispatch(enemy, "wild")
        assert cmd.march(enemy, lairs, ctx.buildings, 0.01, 0)
        if hit:
            enemy.take_damage(1)
        assert not cmd.march(enemy, lairs, ctx.buildings, 0.01, 1 if hit else config.COMMANDER_STUCK_MS)
        assert enemy._rally is None
        enemy.update(0.01, [], [], ctx.buildings, world=ctx.world)
        assert enemy.target is ctx.buildings[0]
