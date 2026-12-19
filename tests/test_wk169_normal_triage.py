"""WK169 — NORMAL-difficulty session-survivability triage (three scoped levers).

Lever 1 (opening all-hands window, ai/task_router.py): the wk161
    commitment-resist rule is INACTIVE for the first 150 sim-s; a committed
    hero recalled inside the window keeps the wk161 resume note, and the
    resume check agrees with the gate (no tick-by-tick alternation).
Lever 2 (NORMAL late-arc moderation, game/systems/wave_events.py +
    game/systems/spawner.py): elite-raider cadence and the late HP-ramp cap
    are difficulty-keyed — EASY 4 / NORMAL 3 / HARD 2 (every Nth table wave)
    and EASY 1.2 / NORMAL 1.35 / HARD 1.6 (ramp cap); systems built without a
    DifficultySystem keep the wk160 values (2 / 1.6). Strict EASY < NORMAL <
    HARD ordering is pinned.
Lever 3 (NORMAL table-wave column size, game/systems/wave_events.py):
    scheduled table waves at NORMAL spawn 0.75x columns (boss-class entries
    and the scripted opener never resized; EASY/HARD/no-difficulty keep the
    wk160 columns); per-wave counts and EASY <= NORMAL < HARD pinned.
Sacred, re-pinned here at NORMAL: the scripted 0:30 Goblin Warband (11
    goblins + 1 Warchief, no elite, no ramp) is untouched by every lever.

Evidence: .cursor/plans/evidence/wk169_triage/ (declared_values.json was
written before any lever measurement).
"""
from __future__ import annotations

from math import hypot
from types import SimpleNamespace

import pytest

from config import TILE_SIZE
from game.entities.enemy import ENEMY_STATS, Goblin
from game.entities.hero import HeroState
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.systems.difficulty import DifficultyLevel, DifficultySystem
from game.systems.protocol import SystemContext


# ---------------------------------------------------------------------------
# Minimal fakes (same shape as tests/test_wk161_hero_believability.py)
# ---------------------------------------------------------------------------

class _Hero:
    def __init__(self, hero_id, x, y, *, hp=100, max_hp=100):
        self.hero_id = hero_id
        self.name = hero_id
        self.x = float(x)
        self.y = float(y)
        self.hp = hp
        self.max_hp = max_hp
        self.state = HeroState.IDLE
        self.target = None
        self.target_position = None
        self.intent = "idle"
        self.home_building = None
        self.is_inside_building = False
        self.is_alive = True

    @property
    def health_percent(self):
        return float(self.hp) / float(self.max_hp)

    def distance_to(self, x, y):
        return hypot(self.x - float(x), self.y - float(y))

    def set_target_position(self, x, y):
        self.target_position = (float(x), float(y))
        self.state = HeroState.MOVING


class _Building:
    def __init__(self, x, y, *, hp=1000, max_hp=1000, threatened=False):
        self.building_type = "castle"
        self.center_x = float(x)
        self.center_y = float(y)
        self.hp = hp
        self.max_hp = max_hp
        self.threatened = threatened
        self.is_under_attack = False


def _router_ai(calls):
    return SimpleNamespace(
        record_decision=lambda hero, **kw: calls.append(("decision", kw.get("action"))),
        set_intent=lambda hero, intent: setattr(hero, "intent", intent),
        defense_behavior=SimpleNamespace(building_threatened=lambda view, b, r: getattr(b, "threatened", False)),
    )


def _chain(hero_id):
    return {"chain_id": 7, "chain_type": "blackbanners_toll", "name": "The Blackbanner's Toll",
            "status": "active", "assigned_hero_id": hero_id, "current_phase_id": "scout_fortress",
            "current_phase_title": "Scout the Fortress", "target_name": "Blackbanner Fortress",
            "target_position": (90 * TILE_SIZE, 10 * TILE_SIZE), "phases": ()}


def _view(castle, heroes, chains=()):
    return SimpleNamespace(world=None, buildings=[castle], heroes=list(heroes), pois=[], enemies=[],
                           bounties=[], castle=castle, commands=None, quest_chains=tuple(chains))


@pytest.fixture(autouse=True)
def _quiet_daily_life():
    from ai.behaviors import daily_life

    daily_life.reset_ambient_memory()
    yield
    daily_life.reset_ambient_memory()


# ---------------------------------------------------------------------------
# Lever 1 — opening all-hands window
# ---------------------------------------------------------------------------

def test_opening_window_constant_is_150_sim_seconds():
    from ai import task_router

    assert task_router._RECALL_RESIST_OPENING_GRACE_MS == 150_000
    # The wk161 rule's own constants are untouched.
    assert task_router._RECALL_LOCAL_TILES == 10.0
    assert task_router._RECALL_CRITICAL_HP_PCT == 0.5


@pytest.mark.parametrize("now_ms, resists", [
    (0, False), (30_000, False), (120_000, False), (149_999, False),   # inside the window
    (150_000, True), (200_000, True), (1_800_000, True),               # wk161 rule active
])
def test_far_chain_assignee_answers_recall_only_inside_window(monkeypatch, now_ms, resists):
    from ai import task_router

    monkeypatch.setattr(task_router, "sim_now_ms", lambda: now_ms)
    calls = []
    castle = _Building(10 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("q1", 40 * TILE_SIZE, 10 * TILE_SIZE)  # 30 tiles out, castle healthy
    view = _view(castle, [hero], chains=(_chain("q1"),))
    assert task_router._recall_gate(_router_ai(calls), hero, view, castle, now_ms,
                                    recall_kind="castle") is resists
    if resists:
        assert ("decision", "resist_recall") in calls
        assert getattr(hero, "_recall_resume", None) is None
    else:
        # Recalled inside the window: no resist decision, and the wk161 resume
        # note is kept so the chain leg picks up after the threat clears.
        assert ("decision", "resist_recall") not in calls
        assert hero._recall_resume["kind"] == "chain"
        assert hero._recall_resume["recall"] == "castle"


def test_bounty_commitment_is_recalled_inside_window(monkeypatch):
    from ai import task_router

    monkeypatch.setattr(task_router, "sim_now_ms", lambda: 60_000)
    monkeypatch.setattr(task_router.bounty_pursuit, "bounty_commitment_active",
                        lambda hero, view, now_ms=None: True)
    castle = _Building(10 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("b1", 45 * TILE_SIZE, 10 * TILE_SIZE)
    hero.target = {"type": "bounty", "bounty_id": 3}
    calls = []
    assert task_router._recall_gate(_router_ai(calls), hero, _view(castle, [hero]), castle, 60_000,
                                    recall_kind="castle") is False
    assert hero._recall_resume["kind"] == "bounty"
    # Home-guild recall follows the same window.
    hero2 = _Hero("b2", 45 * TILE_SIZE, 10 * TILE_SIZE)
    hero2.target = {"type": "bounty", "bounty_id": 4}
    assert task_router._recall_gate(_router_ai(calls), hero2, _view(castle, [hero2]), castle, 60_000,
                                    recall_kind="home") is False
    assert hero2._recall_resume["recall"] == "home"


def test_uncommitted_heroes_unchanged_inside_window(monkeypatch):
    from ai import task_router

    monkeypatch.setattr(task_router, "sim_now_ms", lambda: 30_000)
    castle = _Building(10 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("u1", 60 * TILE_SIZE, 10 * TILE_SIZE)
    calls = []
    assert task_router._recall_gate(_router_ai(calls), hero, _view(castle, [hero]), castle, 30_000,
                                    recall_kind="castle") is False
    assert calls == [] and getattr(hero, "_recall_resume", None) is None


def test_resume_check_agrees_with_gate_inside_window(monkeypatch):
    """Inside the window a recalled FAR assignee must wait for the threat to
    clear (else gate-recall and resume would alternate tick by tick); past
    the window the wk161 behavior (far hero may resume while the castle is
    merely threatened) is unchanged."""
    from ai import task_router

    castle = _Building(10 * TILE_SIZE, 10 * TILE_SIZE, threatened=True)
    calls = []
    ai = _router_ai(calls)

    def _recalled_far_hero(now_ms):
        monkeypatch.setattr(task_router, "sim_now_ms", lambda: now_ms)
        hero = _Hero("r1", 40 * TILE_SIZE, 10 * TILE_SIZE)
        hero._recall_resume = {"kind": "chain", "chain_id": "7", "name": "x", "at_ms": now_ms, "recall": "castle"}
        hero.target = {"type": "defend_castle"}
        hero.state = HeroState.MOVING
        return hero

    inside = _recalled_far_hero(100_000)
    view = _view(castle, [inside], chains=(_chain("r1"),))
    assert task_router._maybe_resume_after_recall(ai, inside, view, 100_000) is False
    assert inside._recall_resume is not None  # still pending, waits for the threat to clear

    # Same far hero past the window: the wk161 rule says the threat is not real
    # for it, so the resume proceeds even though the castle is threatened.
    monkeypatch.setattr("ai.behaviors.llm_bridge._quest_chain_move_to_phase", lambda ai, hero, chain: True)
    after = _recalled_far_hero(200_000)
    view2 = _view(castle, [after], chains=(_chain("r1"),))
    assert task_router._maybe_resume_after_recall(ai, after, view2, 200_000) is True
    assert after._recall_resume is None


def test_recall_gate_still_inert_without_commitments_digest_shape():
    """No chains, no bounties (the WK67 digest world): untouched by lever 1."""
    from ai import task_router

    castle = _Building(10 * TILE_SIZE, 10 * TILE_SIZE)
    for now_ms in (1_000, 200_000):
        hero = _Hero("d1", 60 * TILE_SIZE, 10 * TILE_SIZE)
        calls = []
        assert task_router._recall_gate(_router_ai(calls), hero, _view(castle, [hero]), castle, now_ms,
                                        recall_kind="castle") is False
        assert calls == [] and getattr(hero, "_recall_resume", None) is None


# ---------------------------------------------------------------------------
# Lever 2 — NORMAL late-arc moderation (declared values + ordering)
# ---------------------------------------------------------------------------

def _diff(level):
    return DifficultySystem(level)


def test_declared_lever2_values():
    from game.systems import spawner, wave_events

    assert spawner.LATE_RAMP_HP_CAP_BY_DIFFICULTY == {"easy": 1.2, "normal": 1.35, "hard": 1.6}
    assert wave_events.ELITE_SEED_EVERY_N_TABLE_WAVES_BY_DIFFICULTY == {"easy": 4, "normal": 3, "hard": 2}
    # wk160 legacy values kept for the no-difficulty path (unit fixtures) == HARD.
    assert spawner.LATE_RAMP_HP_CAP == 1.6
    assert wave_events.ELITE_SEED_EVERY_N_TABLE_WAVES == 2
    assert spawner.late_ramp_hp_cap(None) == 1.6
    assert wave_events.elite_seed_every_n(None) == 2
    # Ramp window unchanged.
    assert spawner.LATE_RAMP_START_SEC == 600.0 and spawner.LATE_RAMP_FULL_SEC == 1800.0


def test_difficulty_ordering_easy_lt_normal_lt_hard():
    from game.systems.spawner import late_game_hp_scale, late_ramp_hp_cap
    from game.systems.wave_events import elite_seed_every_n

    easy, normal, hard = (_diff(DifficultyLevel.EASY), _diff(DifficultyLevel.NORMAL),
                          _diff(DifficultyLevel.HARD))
    assert late_ramp_hp_cap(easy) < late_ramp_hp_cap(normal) < late_ramp_hp_cap(hard)
    # Elite frequency (1 in N) strictly increases with difficulty.
    assert 1 / elite_seed_every_n(easy) < 1 / elite_seed_every_n(normal) < 1 / elite_seed_every_n(hard)
    # And the realized HP scale is ordered at every point past minute 10.
    for t in (601.0, 900.0, 1200.0, 1800.0, 3600.0):
        e, n, h = (late_game_hp_scale(t, late_ramp_hp_cap(d)) for d in (easy, normal, hard))
        assert 1.0 < e < n < h


def test_normal_ramp_curve_points():
    from game.systems.spawner import late_game_hp_scale, late_ramp_hp_cap

    cap = late_ramp_hp_cap(_diff(DifficultyLevel.NORMAL))
    assert cap == 1.35
    assert late_game_hp_scale(0.0, cap) == 1.0
    assert late_game_hp_scale(600.0, cap) == 1.0
    assert abs(late_game_hp_scale(1200.0, cap) - 1.175) < 1e-9
    assert abs(late_game_hp_scale(1800.0, cap) - 1.35) < 1e-9
    assert abs(late_game_hp_scale(7200.0, cap) - 1.35) < 1e-9


def test_tier_is_read_live_from_the_difficulty_system():
    from game.systems.spawner import late_ramp_hp_cap
    from game.systems.wave_events import elite_seed_every_n

    d = _diff(DifficultyLevel.NORMAL)
    assert (late_ramp_hp_cap(d), elite_seed_every_n(d)) == (1.35, 3)
    d.set_difficulty(DifficultyLevel.HARD)
    assert (late_ramp_hp_cap(d), elite_seed_every_n(d)) == (1.6, 2)
    # A bare DifficultyLevel works too.
    assert late_ramp_hp_cap(DifficultyLevel.EASY) == 1.2


class _OpenWorld:
    width = height = 250

    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


@pytest.mark.parametrize("level, cap", [
    (DifficultyLevel.EASY, 1.2), (DifficultyLevel.NORMAL, 1.35), (DifficultyLevel.HARD, 1.6),
])
def test_trickle_spawner_uses_tier_cap(level, cap):
    from game.systems.spawner import EnemySpawner

    set_sim_seed(5)
    diff = _diff(level)
    spawner = EnemySpawner(_OpenWorld(), difficulty=diff)
    spawner.initial_no_spawn_ms = 0
    spawner.elapsed_ms = 1_800_000.0  # minute 30: full cap
    spawner._spawned_first_wave_archer = True
    spawner.total_spawned = 1
    spawner.spawn_timer = 10 ** 9
    spawned = spawner.spawn(0.001, buildings=[])
    assert spawned
    hp_mult = diff.get_multiplier("enemy_hp")
    for e in spawned:
        base = ENEMY_STATS[e.enemy_type].hp
        tier_hp = max(1, int(round(base * hp_mult))) if hp_mult != 1.0 else base
        assert e.max_hp == max(1, int(round(tier_hp * cap)))


def _wave_ctx():
    return SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                         economy=SimpleNamespace(player_gold=0), event_bus=EventBus())


def test_normal_table_wave_ramped_to_1_35_at_minute_30():
    from game.systems.wave_events import WaveEventDef, WaveEventSystem

    set_sim_seed(7)
    waves = WaveEventSystem(difficulty=_diff(DifficultyLevel.NORMAL))
    ctx = _wave_ctx()
    waves.elapsed_sec = 1800.0
    waves._initial_wave_done = True
    waves._next_table_index = 1000
    raid = WaveEventDef("Goblin Raid", 99.0, [(Goblin, 4)], "random_edge", 40)
    waves._spawn_wave(raid, ctx, advance_table=False)
    while waves._pending_spawns:
        waves.update(ctx, 0.0)
    goblins = [e for e in ctx.enemies if e.enemy_type == "goblin" and not getattr(e, "is_elite", False)]
    assert goblins
    assert all(e.max_hp == max(1, int(round(ENEMY_STATS["goblin"].hp * 1.35))) for e in goblins)


def _elite_indices(level, indices=range(0, 13)):
    from game.systems.wave_events import WaveEventDef, WaveEventSystem

    out = []
    for index in indices:
        set_sim_seed(7)
        waves = WaveEventSystem(difficulty=_diff(level) if level is not None else None)
        ctx = _wave_ctx()
        waves._initial_wave_done = True
        waves._next_table_index = index
        waves._spawn_wave(WaveEventDef("Test Wave", 99.0, [(Goblin, 6)], "random_edge", 40), ctx)
        ticks = 0
        while waves._pending_spawns and ticks < 200:
            waves.update(ctx, 0.0)
            ticks += 1
        if any(getattr(e, "is_elite", False) for e in ctx.enemies):
            out.append(index)
    return out


def test_elite_cadence_per_tier():
    assert _elite_indices(DifficultyLevel.HARD) == [0, 2, 4, 6, 8, 10, 12]      # wk160 unchanged
    assert _elite_indices(DifficultyLevel.NORMAL) == [0, 3, 6, 9, 12]           # every 3rd
    assert _elite_indices(DifficultyLevel.EASY) == [0, 4, 8, 12]                # every 4th
    assert _elite_indices(None) == [0, 2, 4, 6, 8, 10, 12]                      # legacy path


def test_first_goblin_raid_keeps_its_elite_at_normal():
    """Declared semantics: the wk160 phase (index % N == 0) is unchanged, so the
    first scheduled raid (table index 0, 2:00) is elite-seeded on every tier."""
    for level in (DifficultyLevel.EASY, DifficultyLevel.NORMAL, DifficultyLevel.HARD):
        assert 0 in _elite_indices(level, indices=(0,))


# ---------------------------------------------------------------------------
# Sacred: the 0:30 Goblin Warband at NORMAL is untouched by every lever
# ---------------------------------------------------------------------------

def test_normal_warband_composition_timing_and_stats_untouched():
    from game.systems import wave_events as we

    set_sim_seed(7)
    waves = we.WaveEventSystem(difficulty=_diff(DifficultyLevel.NORMAL))
    seen = []

    class _RecordingBus:  # stamps each emit with the wave clock (EventBus queues until flush)
        def emit(self, ev):
            seen.append((round(waves.elapsed_sec, 2), ev.get("type"), ev.get("name")))

    bus = _RecordingBus()
    ctx = SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                        economy=SimpleNamespace(player_gold=0), event_bus=bus)
    dt = 0.05
    while waves.elapsed_sec < 30.1:
        waves.update(ctx, dt)
    ticks = 0
    while waves._pending_spawns and ticks < 400:
        waves.update(ctx, dt)
        ticks += 1
    goblins = [e for e in ctx.enemies if e.enemy_type == "goblin"]
    chiefs = [e for e in ctx.enemies if e.enemy_type == "goblin_warchief"]
    assert len(goblins) == we._initial_cfg.goblin_count  # wk175: 5 (goblin HP 2.5x)
    assert len(chiefs) == 1
    assert not any(getattr(e, "is_elite", False) for e in ctx.enemies)
    assert all(e.max_hp == ENEMY_STATS["goblin"].hp for e in goblins)               # no ramp, no resize
    assert chiefs[0].max_hp == ENEMY_STATS["goblin_warchief"].hp
    warn = [t for t, kind, name in seen if kind == "wave_incoming" and name == "Goblin Warband"]
    assert warn and abs(warn[0] - (we._initial_cfg.trigger_sec - we.INITIAL_WAVE_WARNING_LEAD_SEC)) <= dt + 1e-9
    assert we._initial_cfg.trigger_sec == 30.0


# ---------------------------------------------------------------------------
# Lever 3 — NORMAL table-wave column size (measured; see wave_events.py notes)
# ---------------------------------------------------------------------------

def _fire_table_index(level, index):
    """Fire the REAL scheduled table wave at ``index`` and count its births by type."""
    from game.systems.wave_events import WaveEventSystem

    set_sim_seed(7)
    waves = WaveEventSystem(difficulty=_diff(level) if level is not None else None)
    ctx = _wave_ctx()
    waves._initial_wave_done = True
    waves._next_table_index = index
    event_def = waves._current_event_def()
    waves._spawn_wave(event_def, ctx)  # advance_table=True: the scheduled path
    ticks = 0
    while waves._pending_spawns and ticks < 400:
        waves.update(ctx, 0.0)
        ticks += 1
    counts = {}
    for e in ctx.enemies:
        counts[e.enemy_type] = counts.get(e.enemy_type, 0) + 1
    return event_def.name, counts


def test_declared_lever3_values():
    from game.systems.wave_events import TABLE_WAVE_COUNT_MULT_BY_DIFFICULTY, table_wave_count_mult

    assert TABLE_WAVE_COUNT_MULT_BY_DIFFICULTY == {"easy": 1.0, "normal": 0.75, "hard": 1.0}
    assert table_wave_count_mult(None) == 1.0
    assert table_wave_count_mult(_diff(DifficultyLevel.NORMAL)) == 0.75


NORMAL_COLUMNS = {
    0: ("Goblin Raid", {"goblin": 6}),
    1: ("Wolf Pack", {"wolf": 4, "goblin": 3}),
    2: ("Skeleton Patrol", {"skeleton": 4, "skeleton_archer": 3}),
    3: ("Spider Swarm", {"spider": 9, "goblin": 3}),
    4: ("Bandit Ambush", {"bandit": 4, "skeleton_archer": 3}),
    5: ("Goblin Horde", {"goblin": 12, "wolf": 3}),
    6: ("Boss Wave", {"bandit_lord": 2, "bandit": 6}),       # boss entries never resized
    7: ("Demon Siege", {"demon_overlord": 1, "skeleton": 4}),
}


@pytest.mark.parametrize("index", sorted(NORMAL_COLUMNS))
def test_normal_table_columns(index):
    name, counts = _fire_table_index(DifficultyLevel.NORMAL, index)
    assert (name, counts) == NORMAL_COLUMNS[index]


def test_legacy_and_hard_columns_unchanged():
    # No difficulty (unit fixtures) and HARD keep the wk160 columns.
    assert _fire_table_index(None, 0) == ("Goblin Raid", {"goblin": 8})
    assert _fire_table_index(None, 5) == ("Goblin Horde", {"goblin": 16, "wolf": 4})
    assert _fire_table_index(DifficultyLevel.HARD, 0) == ("Goblin Raid", {"goblin": 12})


@pytest.mark.parametrize("index", range(0, 16))
def test_column_size_ordering_easy_le_normal_lt_hard(index):
    totals = {}
    for level in (DifficultyLevel.EASY, DifficultyLevel.NORMAL, DifficultyLevel.HARD):
        _, counts = _fire_table_index(level, index)
        totals[level] = sum(counts.values())
    assert totals[DifficultyLevel.EASY] <= totals[DifficultyLevel.NORMAL] < totals[DifficultyLevel.HARD]


def test_unscheduled_spawn_wave_path_is_never_resized():
    """advance_table=False (the scripted opener path / direct drives) keeps the
    full column even at NORMAL."""
    from game.systems.wave_events import WaveEventDef, WaveEventSystem

    set_sim_seed(7)
    waves = WaveEventSystem(difficulty=_diff(DifficultyLevel.NORMAL))
    ctx = _wave_ctx()
    waves._initial_wave_done = True
    waves._next_table_index = 1000
    waves._spawn_wave(WaveEventDef("Direct", 99.0, [(Goblin, 8)], "random_edge", 40), ctx, advance_table=False)
    while waves._pending_spawns:
        waves.update(ctx, 0.0)
    assert sum(1 for e in ctx.enemies if e.enemy_type == "goblin") == 8


def test_direct_scheduled_path_drive_of_a_custom_def_is_not_resized():
    """The resize lives in _current_event_def (the scheduled table), so a
    custom definition driven straight through _spawn_wave — advance_table=True
    included (the wk137 direction tests do this) — keeps its full column."""
    from game.entities.enemy import Wolf
    from game.systems.wave_events import WaveEventDef, WaveEventSystem

    set_sim_seed(7)
    waves = WaveEventSystem(difficulty=_diff(DifficultyLevel.NORMAL))
    ctx = _wave_ctx()
    waves._initial_wave_done = True
    waves._spawn_wave(WaveEventDef("Goblin Horde", 99.0, [(Goblin, 16), (Wolf, 4)], "all_edges", 100), ctx)
    ticks = 0
    while waves._pending_spawns and ticks < 400:
        waves.update(ctx, 0.0)
        ticks += 1
    assert len(ctx.enemies) == 20


def test_cycle_waves_are_resized_after_escalation():
    # Table index 8 = cycle 1 Goblin Raid: 8 * 1.5 = 12, then NORMAL 0.75 -> 9.
    assert _fire_table_index(DifficultyLevel.NORMAL, 8) == ("Goblin Raid", {"goblin": 9})
    assert _fire_table_index(None, 8) == ("Goblin Raid", {"goblin": 12})
