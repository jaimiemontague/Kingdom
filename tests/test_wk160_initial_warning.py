"""WK160 D9 — initial Goblin Warband warning leads its spawn by ~25 s.

Director decision backed by the wk162 novice matrix (H0/2/4 castle losses at
48-61 s): the warning window is the only sanctioned lever — the warning moves
EARLIER (~5 s session time for the shipped 30 s trigger) while spawn timing
and composition stay byte-untouched, and the payload keeps the honest
sim-time deadline (B14) so HUD countdowns remain exact. Table-wave warning
leads are unchanged (WAVE_EVENT.warning_seconds).
"""

from __future__ import annotations

from types import SimpleNamespace

from config import INITIAL_WAVE, WAVE_EVENT
from game.events import EventBus
from game.sim.determinism import set_sim_seed
from game.sim.timebase import now_ms as sim_now_ms, set_sim_now_ms
from game.systems.protocol import SystemContext
from game.systems.wave_events import INITIAL_WAVE_WARNING_LEAD_SEC, WaveEventSystem


def _make_ctx():
    return SystemContext(heroes=[], enemies=[], buildings=[], world=None,
                         economy=SimpleNamespace(player_gold=0), event_bus=EventBus())


def test_initial_warning_lead_constant_is_declared():
    assert INITIAL_WAVE_WARNING_LEAD_SEC == 25.0
    # Table waves keep the generic 10 s lead (unchanged by wk160).
    assert WAVE_EVENT.warning_seconds == 10.0


def test_initial_warning_fires_25s_before_the_unmoved_spawn():
    set_sim_seed(7)
    set_sim_now_ms(0)
    try:
        waves = WaveEventSystem()
        ctx = _make_ctx()
        events = ctx.event_bus._queue
        dt = 0.05

        warn_elapsed = None
        spawn_elapsed = None
        while waves.elapsed_sec < 40.0:
            waves.update(ctx, dt)
            set_sim_now_ms(int(waves.elapsed_sec * 1000))
            if warn_elapsed is None and any(
                    e.get("type") == "wave_incoming" for e in events):
                warn_elapsed = waves.elapsed_sec
            if spawn_elapsed is None and ctx.enemies:
                spawn_elapsed = waves.elapsed_sec

        trigger = float(INITIAL_WAVE.trigger_sec)
        assert warn_elapsed is not None, "no warning emitted"
        assert spawn_elapsed is not None, "initial wave never spawned"

        # Warning at ~trigger-25 (one tick of slack); spawn unmoved at ~trigger.
        assert abs(warn_elapsed - (trigger - INITIAL_WAVE_WARNING_LEAD_SEC)) <= 2 * dt
        assert trigger <= spawn_elapsed <= trigger + 1.0

        lead = spawn_elapsed - warn_elapsed
        assert lead >= INITIAL_WAVE_WARNING_LEAD_SEC - 0.5, (
            f"warning lead {lead:.1f}s < promised ~25s")

        warning = next(e for e in events if e.get("type") == "wave_incoming")
        assert warning["name"] == INITIAL_WAVE.name
        # B14 honest countdown: the payload carries the ACTUAL remaining lead
        # and a sim-time deadline consistent with it.
        assert abs(float(warning["seconds"]) - (trigger - warn_elapsed)) <= 2 * dt
        assert warning["deadline_ms"] <= int(trigger * 1000) + 100

        # WK160 alert-pack contract: the warning carries a first-class
        # direction + pre-drawn anchor, and the wave actually spawns there.
        assert warning["direction"] == "clustered_near"
        origin = warning["origin"]
        assert warning["anchor"] == origin and warning["spawn_positions"] == (origin,)
        from config import TILE_SIZE
        cen_x = sum(e.x for e in ctx.enemies) / len(ctx.enemies)
        cen_y = sum(e.y for e in ctx.enemies) / len(ctx.enemies)
        off_tiles = max(abs(cen_x - origin[0]), abs(cen_y - origin[1])) / TILE_SIZE
        assert off_tiles <= INITIAL_WAVE.cluster_jitter_tiles + 1, (
            f"warning origin is {off_tiles:.1f} tiles from the actual cluster")
    finally:
        set_sim_now_ms(0)


def test_table_wave_warning_names_the_actual_edge_and_anchor():
    from config import TILE_SIZE
    from game.systems.wave_events import TABLE_WAVE_CLUSTER_JITTER_TILES

    set_sim_seed(7)
    set_sim_now_ms(0)
    try:
        waves = WaveEventSystem()
        ctx = _make_ctx()
        waves._initial_wave_done = True  # isolate the WK60 table
        dt = 0.1
        while waves.elapsed_sec < 125.0:
            waves.update(ctx, dt)
        ticks = 0
        while waves._pending_spawns and ticks < 400:
            waves.update(ctx, dt)
            ticks += 1

        warning = next(e for e in ctx.event_bus._queue if e.get("type") == "wave_incoming")
        assert warning["direction"] in ("top", "bottom", "left", "right")
        assert warning["edge"] == warning["direction"]
        origin = warning["origin"]

        enemies = [e for e in ctx.enemies if getattr(e, "is_alive", False)]
        assert enemies, "table wave did not spawn"
        allowed = TABLE_WAVE_CLUSTER_JITTER_TILES + 1
        for e in enemies:
            off = max(abs(e.x - origin[0]), abs(e.y - origin[1])) / TILE_SIZE
            assert off <= allowed, (
                f"warning anchor is {off:.1f} tiles from a spawned column member")
    finally:
        set_sim_now_ms(0)


def test_short_env_trigger_still_warns_immediately_with_honest_deadline():
    """KINGDOM_INITIAL_WAVE_SEC semantics unchanged: a 3 s capture trigger
    warns on the first tick with the true (short) remaining lead."""
    import game.systems.wave_events as module
    from config import InitialWaveConfig

    set_sim_seed(7)
    set_sim_now_ms(0)
    original = module._initial_cfg
    try:
        module._initial_cfg = InitialWaveConfig(trigger_sec=3.0)
        waves = WaveEventSystem()
        ctx = _make_ctx()
        waves.update(ctx, 0.05)
        warnings = [e for e in ctx.event_bus._queue if e.get("type") == "wave_incoming"]
        assert len(warnings) == 1
        assert 0.0 <= float(warnings[0]["seconds"]) <= 3.0
        assert warnings[0]["deadline_ms"] <= int(sim_now_ms()) + 3000
    finally:
        module._initial_cfg = original
        set_sim_now_ms(0)
