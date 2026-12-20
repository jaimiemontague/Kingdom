"""
WK60 Feature 1: Wave Events System (Make It Fun).

Fires named siege events on a timer, layered on top of the existing trickle spawner.
Every N minutes a themed burst of enemies spawns from a map edge with a pre-warning
emitted via EventBus so the HUD (Agent 08, R2) can show a toast.

Integration:
    - ``WaveEventSystem`` follows the ``GameSystem`` protocol (update(ctx, dt)).
    - Emits ``wave_incoming`` (10 s before) and ``wave_cleared`` events on the EventBus.
    - Reads difficulty multipliers from a shared ``DifficultySystem`` instance.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from config import (
    MAP_WIDTH,
    MAP_HEIGHT,
    MAX_ALIVE_ENEMIES,
    TILE_SIZE,
    WAVE_EVENT as _wave_cfg,
    INITIAL_WAVE as _initial_cfg,
)
from game.entities.enemy import (
    Goblin,
    GoblinWarchief,
    Wolf,
    Skeleton,
    SkeletonArcher,
    Spider,
    Bandit,
    BanditLord,
    DemonOverlord,
)
from game.content.elite_affixes import spawn_elite_enemy
from game.sim.determinism import get_rng
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.protocol import GameSystem, SystemContext
from game.systems.spawner import apply_late_game_hp_ramp, difficulty_key, spawn_stagger_cap

if TYPE_CHECKING:
    from game.systems.difficulty import DifficultySystem


# ---------------------------------------------------------------------------
# Wave event table
# ---------------------------------------------------------------------------

@dataclass
class WaveEventDef:
    """Static definition of a single wave event."""
    name: str
    minute: float
    composition: list[tuple[type, int]]  # (EnemyClass, count) pairs
    direction: str  # "random_edge" | "nearest_lair" | "all_edges"
    reward_gold: int = 50


# WK160 item 2: table waves route through the wk137 deterministic clustered
# placement (one anchor per spawn edge, each enemy jittered around its
# column's anchor) so raids arrive as COLUMNS instead of a strung-out
# per-enemy-edge trickle. Slightly looser than the scripted opener's jitter
# (2) so bigger waves don't stack on one tile.
TABLE_WAVE_CLUSTER_JITTER_TILES = 3

# WK160 item 4: elite raiders are seeded into every Nth table wave (interval
# 1.75 min * 2 = ~3.5 min cadence) to fill the 0:30 -> 12:30 named-boss gap.
# Waves that already contain a boss-class enemy are never elite-seeded, and
# boss-class plan entries are never turned into elites.
# Since WK169 this is the HARD-tier cadence and the legacy path for systems
# built without a DifficultySystem (unit fixtures); live sessions read
# ELITE_SEED_EVERY_N_TABLE_WAVES_BY_DIFFICULTY below.
ELITE_SEED_EVERY_N_TABLE_WAVES = 2

# WK169 lever 2 — NORMAL-tier late-arc moderation (findings ledger #9; declared
# before measurement, .cursor/plans/evidence/wk169_triage/). Same phase rule
# as wk160 (table index % N == 0, so the first Goblin Raid keeps its elite at
# every tier); only N is difficulty-keyed. Elite frequency is strictly ordered
# EASY (1 in 4) < NORMAL (1 in 3) < HARD (1 in 2, the wk160 value).
ELITE_SEED_EVERY_N_TABLE_WAVES_BY_DIFFICULTY: dict[str, int] = {
    "easy": 4,
    "normal": 3,
    "hard": 2,
}

# Boss-class enemy constructors: never trimmed in overflow, never elite-seeded.
_BOSS_CLASSES = (GoblinWarchief, BanditLord, DemonOverlord)


def elite_seed_every_n(difficulty=None) -> int:
    """WK169: elite-raider cadence (every Nth scheduled table wave) for ``difficulty``.

    None / unknown tier -> the legacy ELITE_SEED_EVERY_N_TABLE_WAVES.
    """
    key = difficulty_key(difficulty)
    if key is None:
        return int(ELITE_SEED_EVERY_N_TABLE_WAVES)
    return max(1, int(ELITE_SEED_EVERY_N_TABLE_WAVES_BY_DIFFICULTY.get(key, ELITE_SEED_EVERY_N_TABLE_WAVES)))


# WK169 lever 3 — scheduled table-wave COLUMN SIZE per tier, applied where the
# scheduled definitions are built (WaveEventSystem._current_event_def, after
# the cycle escalation; max(1, round()) per entry) so direct _spawn_wave drives
# and the scripted opener never see it. NORMAL-only knob chosen from the measured pressure
# composition (wk169_triage probes): the 2:00 Goblin Raid column (8 + its
# elite) killed 3-5 heroes at 2:45-3:06 on the 4-6-min seeds, lairs then
# finished the survivors. Declared ladder 0.875 -> 0.75; 0.875 did not move the
# mid-band robustly (8-min, 46 seeds: 13 -> 10 losses with 2 new ones), 0.75
# did (13 -> 5, none new). Boss-class entries and the scripted Goblin Warband
# are never resized; EASY/HARD keep the wk160 columns (1.0). NORMAL columns:
# Goblin Raid 8->6, Wolf Pack 6+4->4+3, Skeleton Patrol 6+4->4+3, Spider Swarm
# 12+4->9+3, Bandit Ambush 6+4->4+3, Goblin Horde 16+4->12+3, Boss Wave 2 lords
# (kept) + 8->6, Demon Siege 1 overlord (kept) + 6->4.
TABLE_WAVE_COUNT_MULT_BY_DIFFICULTY: dict[str, float] = {
    "easy": 1.0,
    "normal": 0.75,
    "hard": 1.0,
}


def table_wave_count_mult(difficulty=None) -> float:
    """WK169: column-size multiplier for scheduled table waves (1.0 if None/unknown)."""
    key = difficulty_key(difficulty)
    if key is None:
        return 1.0
    return float(TABLE_WAVE_COUNT_MULT_BY_DIFFICULTY.get(key, 1.0))

# WK160 D9 (Director decision; wk162 novice matrix evidence): the scripted
# initial Goblin Warband's WARNING leads its spawn by ~25 s (emission at ~5 s
# session time for the shipped 30 s trigger) instead of the generic 10 s —
# novices lost the castle 48-61 s in, and an earlier warning is the only
# D9-sanctioned lever (never a later/weaker wave). Spawn timing/composition
# are byte-untouched; the payload keeps the honest sim-time deadline (B14).
# Table-wave warning leads are unchanged (still WAVE_EVENT.warning_seconds).
INITIAL_WAVE_WARNING_LEAD_SEC = 25.0


# Starting wave table (values from the plan -- will be tuned in Phase 2)
_WAVE_TABLE: list[WaveEventDef] = [
    WaveEventDef("Goblin Raid",       3.0,  [(Goblin, 8)],                              "random_edge",  40),
    WaveEventDef("Wolf Pack",         5.5,  [(Wolf, 6), (Goblin, 4)],                   "random_edge",  55),
    WaveEventDef("Skeleton Patrol",   8.0,  [(Skeleton, 6), (SkeletonArcher, 4)],       "random_edge",  70),
    WaveEventDef("Spider Swarm",     11.0,  [(Spider, 12), (Goblin, 4)],                 "random_edge",  60),
    WaveEventDef("Bandit Ambush",    14.0,  [(Bandit, 6), (SkeletonArcher, 4)],         "random_edge",  80),
    WaveEventDef("Goblin Horde",     17.0,  [(Goblin, 16), (Wolf, 4)],                   "all_edges",   100),
    WaveEventDef("Boss Wave",        20.0,  [(BanditLord, 2), (Bandit, 8)],             "random_edge", 150),
    WaveEventDef("Demon Siege",      25.0,  [(DemonOverlord, 1), (Skeleton, 6)],        "all_edges",   250),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _edge_position(rng, edge: str) -> tuple[float, float]:
    """Return a world-coordinate spawn position on the given map edge."""
    if edge == "top":
        gx = rng.randint(2, MAP_WIDTH - 3)
        gy = 1
    elif edge == "bottom":
        gx = rng.randint(2, MAP_WIDTH - 3)
        gy = MAP_HEIGHT - 2
    elif edge == "left":
        gx = 1
        gy = rng.randint(2, MAP_HEIGHT - 3)
    else:  # right
        gx = MAP_WIDTH - 2
        gy = rng.randint(2, MAP_HEIGHT - 3)
    return (gx * TILE_SIZE + TILE_SIZE // 2, gy * TILE_SIZE + TILE_SIZE // 2)


def _jitter_around_anchor(rng, agx: int, agy: int, count: int,
                          jitter_tiles: int) -> list[tuple[float, float]]:
    """``count`` world positions in a +/- ``jitter_tiles`` box around a tile anchor.

    Shared core of both clustered placements: each enemy is the ``(agx, agy)`` tile
    anchor plus a small deterministic per-axis jitter (``rng.randint``), clamped to
    the playable interior, then converted to world coords. The RNG draw pattern (two
    ``randint`` per enemy when jitter > 0) is identical for the edge and the near
    variant — only the anchor differs.
    """
    j = max(0, int(jitter_tiles))
    out: list[tuple[float, float]] = []
    for _ in range(count):
        jx = rng.randint(-j, j) if j else 0
        jy = rng.randint(-j, j) if j else 0
        gx = max(1, min(MAP_WIDTH - 2, agx + jx))
        gy = max(1, min(MAP_HEIGHT - 2, agy + jy))
        out.append((gx * TILE_SIZE + TILE_SIZE // 2, gy * TILE_SIZE + TILE_SIZE // 2))
    return out


def _clustered_positions(rng, edge: str, count: int, jitter_tiles: int) -> list[tuple[float, float]]:
    """WK137 r2: ``count`` spawn positions tightly clustered around ONE edge anchor.

    One ``_edge_position`` anchor is drawn, then each enemy is jittered around it
    (+/- ``jitter_tiles``), so the whole wave arrives as a pack from the same edge and
    focus-fires the hero line — instead of the strung-out trickle a per-enemy edge
    draw produced (diagnosed at 222t initial spread, heroes mopped up at full HP).
    Used ONLY by the scripted initial wave's ``direction="clustered_edge"``; table
    waves never reach here, so their RNG draw order is untouched.
    """
    ax, ay = _edge_position(rng, edge)
    agx = int(round((ax - TILE_SIZE // 2) / TILE_SIZE))
    agy = int(round((ay - TILE_SIZE // 2) / TILE_SIZE))
    return _jitter_around_anchor(rng, agx, agy, count, jitter_tiles)


def _near_anchor_tile(rng, castle_gx: int, castle_gy: int,
                      dist_tiles: int) -> tuple[int, int]:
    """WK137 r3: a tile anchor ``dist_tiles`` from the castle along a random bearing.

    Draws ONE continuous bearing ``theta`` in [0, 2*pi) via ``rng.uniform`` (one RNG
    draw — continuous so the 10-seed matrix gets varied approach directions, not just
    4/8 compass picks), places the anchor at ``castle + dist*(cos, sin)``, then clamps
    the tile inside the playable interior leaving a 2-tile margin so the +/- jitter box
    still lands in-bounds. Spawning a short distance from the castle (instead of the map
    edge) makes the pack engage while heroes are still level 1 — the regime the plan's
    balance math assumed.
    """
    theta = rng.uniform(0.0, 2.0 * math.pi)
    d = max(1, int(dist_tiles))
    agx = int(round(castle_gx + d * math.cos(theta)))
    agy = int(round(castle_gy + d * math.sin(theta)))
    agx = max(2, min(MAP_WIDTH - 3, agx))
    agy = max(2, min(MAP_HEIGHT - 3, agy))
    return agx, agy


def _castle_center_tile(ctx) -> tuple[int, int]:
    """Locate the castle centre as a tile coordinate (mirrors the spawner lookup).

    Prefers ``ctx.castle`` (already resolved by the sim's context builder), falls back
    to scanning ``ctx.buildings`` for a ``building_type == "castle"``, and finally to
    the map centre if no castle exists (matches ``EnemySpawner._get_first_wave_spawn_position``).
    """
    castle = getattr(ctx, "castle", None)
    if castle is None:
        castle = next(
            (b for b in getattr(ctx, "buildings", []) or []
             if getattr(b, "building_type", None) == "castle"),
            None,
        )
    if castle is not None:
        cx = getattr(castle, "center_x", None)
        cy = getattr(castle, "center_y", None)
        if cx is not None and cy is not None:
            return (int(round(cx / TILE_SIZE)), int(round(cy / TILE_SIZE)))
    return (MAP_WIDTH // 2, MAP_HEIGHT // 2)


# ---------------------------------------------------------------------------
# WaveEventSystem
# ---------------------------------------------------------------------------

class WaveEventSystem(GameSystem):
    """
    Fires scheduled wave events and manages the warning -> spawn -> clear lifecycle.
    """

    def __init__(self, difficulty: "DifficultySystem | None" = None):
        self.difficulty = difficulty
        self.rng = get_rng("wave_events")
        self.elapsed_sec: float = 0.0
        self._next_table_index: int = 0
        self._cycle_count: int = 0  # how many times the table has cycled
        self._warning_emitted: bool = False
        self._active_wave_enemies: list = []
        self._active_wave_def: WaveEventDef | None = None
        self._active_wave_reward: int = 0
        self._wave_clear_checked: bool = False
        # WK128: stagger wave bursts — queued (enemy_cls, wx, wy) plans released a
        # few constructions per tick (cap 0 = legacy single-tick burst).
        self.stagger_cap: int = spawn_stagger_cap()
        self._pending_spawns: list[tuple] = []
        self._pending_slot_reservation = None
        # WK160 item 2: waves whose schedule slot has passed but whose
        # survivors (or queued births) are still outstanding. Tracked so the
        # schedule never stalls on stragglers while clear rewards stay owed.
        self._straggler_waves: list[dict] = []
        # WK160 (alert-pack fold-in): directional geometry pre-drawn at
        # WARNING time so wave_incoming can carry a first-class direction/
        # origin. The draws come from this system's PRIVATE "wave_events"
        # stream in the same relative order they previously occurred at spawn
        # time (jitters still draw at spawn), so the stream stays
        # byte-identical; the spawn consumes the cached geometry.
        self._prepared_geometry: dict | None = None
        # WK137: scripted initial assault (fires once, before the scheduled table).
        self._initial_wave_done: bool = False
        self.commander = None
        self._initial_warning_emitted: bool = False

    # ------------------------------------------------------------------
    # Protocol
    # ------------------------------------------------------------------

    def update(self, ctx: SystemContext, dt: float) -> None:
        self.elapsed_sec += dt
        elapsed_min = self.elapsed_sec / 60.0

        # WK160 item 2: straggler waves keep constructing/clearing on their
        # own so the schedule below can never stall on their survivors.
        if self._straggler_waves:
            self._update_straggler_waves(ctx)

        # WK128: release queued wave spawns a few per tick.
        if self._pending_spawns:
            self._drain_pending_spawns(ctx)

        # WK137: one-shot scripted initial assault (independent of the WK60 table).
        self._update_initial_wave(ctx)

        event_def = self._current_event_def()
        if event_def is None:
            # All events exhausted and not cycling? Shouldn't happen but be safe.
            return

        target_minute = event_def.minute
        warning_before = _wave_cfg.warning_seconds / 60.0  # 10 s in minutes

        # Emit warning
        if not self._warning_emitted and elapsed_min >= (target_minute - warning_before):
            self._warning_emitted = True
            # WK160: pre-draw the wave's edge/anchor so the warning carries a
            # first-class direction + origin (alert-pack contract).
            geometry = self._prepare_wave_geometry(
                ("table", self._next_table_index), event_def.direction, ctx)
            payload = {
                "type": "wave_incoming",
                "name": event_def.name,
                "seconds": _wave_cfg.warning_seconds,
                "deadline_ms": int(sim_now_ms() + max(0.0, target_minute * 60.0 - self.elapsed_sec) * 1000),
            }
            payload.update(self._geometry_payload_fields(geometry, event_def.direction))
            ctx.event_bus.emit(payload)

        # Spawn the wave. WK160 item 2: a due wave fires ON TIME — if the
        # previous wave still has survivors or queued births, it is retired
        # to the straggler list (its clear reward stays owed) instead of
        # blocking the schedule indefinitely.
        if elapsed_min >= target_minute:
            if self._active_wave_def is not None:
                self._retire_active_wave_to_stragglers()
            self._spawn_wave(event_def, ctx,
                             geometry_key=("table", self._next_table_index))

        # Check for wave clear (not while staggered spawns are still queued)
        if self._active_wave_def is not None and not self._wave_clear_checked and not self._pending_spawns:
            alive = [e for e in self._active_wave_enemies if getattr(e, "is_alive", False)]
            if len(alive) == 0:
                self._wave_clear_checked = True
                reward = self._active_wave_reward
                # Deposit gold to player treasury
                if hasattr(ctx.economy, "player_gold"):
                    ctx.economy.player_gold += reward
                ctx.event_bus.emit({
                    "type": "wave_cleared",
                    "name": self._active_wave_def.name,
                    "reward": reward,
                })
                ctx.event_bus.emit({
                    "type": "hud_message",
                    "text": f"Wave Cleared! +{reward} Gold",
                    "color": (255, 215, 0),
                })
                # Reset for next wave
                self._active_wave_def = None
                self._active_wave_enemies = []
                self._active_wave_reward = 0

    # ------------------------------------------------------------------
    # Read-only queries (presentation seams: no state writes, no RNG)
    # ------------------------------------------------------------------

    def initial_wave_cleared(self) -> bool:
        """WK173: True once the WK137 scripted opener (the Goblin Warband) has
        spawned and none of its enemies or queued births remain.

        Covers both places the opener can live: the active-wave slot, and the
        WK160 straggler list (a table wave that comes due while warband
        survivors are still alive retires the warband there).
        """
        if not self._initial_wave_done:
            return False
        name = _initial_cfg.name
        active = self._active_wave_def
        if active is not None and active.name == name:
            return False
        return not any(
            getattr(record.get("event_def"), "name", None) == name
            for record in self._straggler_waves
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _update_initial_wave(self, ctx: SystemContext) -> None:
        """WK137: one-shot scripted wave at INITIAL_WAVE.trigger_sec (sim-seconds).

        Digest guard: before the warning moment this does float compares only —
        no RNG draws, no state writes (WK67 window is ticks 0-300 = 5 sim-sec;
        warning fires at trigger-10s=20s, spawn at 30s, both outside it).
        """
        if self._initial_wave_done or not _initial_cfg.enabled:
            return
        trigger = _initial_cfg.trigger_sec
        if (not self._initial_warning_emitted
                and self.elapsed_sec >= trigger - INITIAL_WAVE_WARNING_LEAD_SEC):
            # WK160 D9: earlier warning, same spawn. `seconds` reports the
            # ACTUAL remaining lead at emission and deadline_ms stays the
            # honest sim-time deadline, so HUD countdowns remain exact for
            # any KINGDOM_INITIAL_WAVE_SEC override (env semantics unchanged).
            self._initial_warning_emitted = True
            remaining_sec = max(0.0, trigger - self.elapsed_sec)
            # WK160: pre-draw the clustered_near bearing so even the scripted
            # opener's warning points at the real approach direction.
            geometry = self._prepare_wave_geometry("initial", "clustered_near", ctx)
            payload = {
                "type": "wave_incoming",
                "name": _initial_cfg.name,
                "seconds": remaining_sec,
                "deadline_ms": int(sim_now_ms() + remaining_sec * 1000),
            }
            payload.update(self._geometry_payload_fields(geometry, "clustered_near"))
            ctx.event_bus.emit(payload)
        if self.elapsed_sec >= trigger and self._active_wave_def is None:
            event_def = WaveEventDef(
                name=_initial_cfg.name,
                minute=trigger / 60.0,
                composition=[(Goblin, _initial_cfg.goblin_count), (GoblinWarchief, 1)],
                direction="clustered_near",
                reward_gold=_initial_cfg.reward_gold,
            )
            self._spawn_wave(event_def, ctx, advance_table=False, geometry_key="initial")
            self._initial_wave_done = True
            ctx.event_bus.emit({
                "type": "hud_message",
                "text": "The Goblin Warchief leads the assault!",
                "color": (255, 80, 80),
            })

    @staticmethod
    def _tile_to_world(agx: int, agy: int) -> tuple[float, float]:
        return (agx * TILE_SIZE + TILE_SIZE // 2, agy * TILE_SIZE + TILE_SIZE // 2)

    def _prepare_wave_geometry(self, key, direction: str, ctx: SystemContext) -> dict:
        """Pre-draw an upcoming wave's edge/bearing at WARNING time (WK160).

        Only the directional draws move earlier; they come from the private
        "wave_events" stream in the exact order the spawn path used to draw
        them, and _spawn_wave consumes the cache instead of redrawing, so the
        stream sequence is unchanged. Waves spawned without a prior warning
        (direct calls, tests) still draw at spawn time.
        """
        edges = ["top", "bottom", "left", "right"]
        if direction == "clustered_near":
            castle_gx, castle_gy = _castle_center_tile(ctx)
            anchor = _near_anchor_tile(
                self.rng, castle_gx, castle_gy, _initial_cfg.spawn_dist_tiles)
            geometry = {"key": key, "direction": direction, "edges": [],
                        "anchors": [anchor]}
        elif direction == "all_edges":
            anchors = []
            for edge in edges:
                ax, ay = _edge_position(self.rng, edge)
                anchors.append((int(round((ax - TILE_SIZE // 2) / TILE_SIZE)),
                                int(round((ay - TILE_SIZE // 2) / TILE_SIZE))))
            geometry = {"key": key, "direction": direction, "edges": list(edges),
                        "anchors": anchors}
        else:  # random_edge (and the nearest_lair fallback)
            chosen = self.rng.choice(edges)
            ax, ay = _edge_position(self.rng, chosen)
            geometry = {"key": key, "direction": direction, "edges": [chosen],
                        "anchors": [(int(round((ax - TILE_SIZE // 2) / TILE_SIZE)),
                                     int(round((ay - TILE_SIZE // 2) / TILE_SIZE)))]}
        self._prepared_geometry = geometry
        return geometry

    def _geometry_payload_fields(self, geometry: dict | None, direction: str) -> dict:
        """Additive wave_incoming fields the WK160 alert pack consumes by name
        (direction / edge / origin / spawn anchors)."""
        fields: dict = {"direction": direction}
        if not geometry:
            return fields
        edges = list(geometry.get("edges") or ())
        anchors = [self._tile_to_world(agx, agy)
                   for agx, agy in (geometry.get("anchors") or ())]
        if len(edges) == 1:
            # Single-column wave: the chosen edge IS the direction.
            fields["direction"] = edges[0]
            fields["edge"] = edges[0]
        if len(anchors) == 1:
            # One column: an exact pre-spawn origin for the banner compass.
            fields["origin"] = anchors[0]
            fields["anchor"] = anchors[0]
            fields["spawn_positions"] = (anchors[0],)
        elif edges:
            # all_edges: no single honest origin — name the edges instead so
            # the pack's position-derived fallback stays authoritative.
            fields["edges"] = tuple(edges)
        return fields

    def _take_prepared_geometry(self, key) -> dict | None:
        """Consume the warning-time geometry when it matches this spawn."""
        geometry = self._prepared_geometry
        if key is None:
            return None
        self._prepared_geometry = None
        if geometry is not None and geometry.get("key") == key:
            return geometry
        return None

    def _resize_table_columns(self, composition: list[tuple[type, int]]) -> list[tuple[type, int]]:
        """WK169 lever 3: the scheduled table's column size for this tier.

        Applied where scheduled table definitions are built (here), so direct
        ``_spawn_wave`` drives of custom definitions and the scripted opener
        are never resized. Boss-class entries keep their count. 1.0 returns
        the composition object untouched (the wk160 path, byte-identical).
        """
        column_mult = table_wave_count_mult(self.difficulty)
        if column_mult == 1.0:
            return composition
        return [
            (cls, count if (isinstance(cls, type) and issubclass(cls, _BOSS_CLASSES))
             else max(1, int(round(count * column_mult))))
            for cls, count in composition
        ]

    def _current_event_def(self) -> WaveEventDef | None:
        """Return the next wave event definition, cycling with escalation after the table ends."""
        if self._next_table_index < len(_WAVE_TABLE):
            base = _WAVE_TABLE[self._next_table_index]
            minute = _wave_cfg.first_event_minute + self._next_table_index * _wave_cfg.interval_minutes
            return WaveEventDef(
                name=base.name,
                minute=minute,
                composition=self._resize_table_columns(base.composition),
                direction=base.direction,
                reward_gold=base.reward_gold,
            )
        # Cycle: replay the table with increasing count multipliers
        cycle_idx = (self._next_table_index - len(_WAVE_TABLE)) % len(_WAVE_TABLE)
        base = _WAVE_TABLE[cycle_idx]
        # Each full cycle adds +0.5x to enemy counts
        cycle_num = 1 + (self._next_table_index - len(_WAVE_TABLE)) // len(_WAVE_TABLE)
        count_mult = 1.0 + cycle_num * 0.5
        # Compute the minute for this cycling event
        last_minute = _wave_cfg.first_event_minute + (len(_WAVE_TABLE) - 1) * _wave_cfg.interval_minutes
        extra_minutes = (self._next_table_index - len(_WAVE_TABLE) + 1) * _wave_cfg.interval_minutes
        new_minute = last_minute + extra_minutes
        new_comp = [(cls, max(1, int(round(count * count_mult)))) for cls, count in base.composition]
        new_comp = self._resize_table_columns(new_comp)  # WK169 lever 3 (after the cycle escalation)
        return WaveEventDef(
            name=base.name,
            minute=new_minute,
            composition=new_comp,
            direction=base.direction,
            reward_gold=int(base.reward_gold * (1.0 + cycle_num * 0.25)),
        )

    def _reserve_wave_spawn_slots(self, ctx: SystemContext, needed: int, wave_cap: int) -> None:
        """Free enemy slots deterministically so wave spawns are not truncated to zero.

        WK160 item 2: bosses and elites are NEVER trimmed in overflow — only
        ordinary live enemies are freed, so the trim may free fewer slots than
        requested when the field is boss/elite heavy.
        """
        if needed <= 0:
            return
        alive_count = len([e for e in ctx.enemies if getattr(e, "is_alive", False)])
        room = max(0, wave_cap - alive_count)
        if room >= needed:
            return
        slots_to_free = needed - room
        freed = 0
        trimmed: list = []
        for enemy in ctx.enemies:
            if (freed < slots_to_free
                    and getattr(enemy, "is_alive", False)
                    and not getattr(enemy, "is_boss", False)
                    and not getattr(enemy, "is_elite", False)):
                freed += 1
                continue
            trimmed.append(enemy)
        ctx.enemies[:] = trimmed

    @staticmethod
    def _plan_entry_protected(entry: tuple) -> bool:
        """Boss-class constructors and elite-seeded entries survive truncation."""
        enemy_cls = entry[0]
        if isinstance(enemy_cls, type) and issubclass(enemy_cls, _BOSS_CLASSES):
            return True
        return len(entry) > 3 and entry[3] is not None

    @classmethod
    def _truncate_plan(cls, pending: list[tuple], remaining: int) -> list[tuple]:
        """WK160 item 2: keep at most ``remaining`` entries, but NEVER drop a
        boss-class or elite-seeded entry (bosses/elites are not trimmed in
        overflow, in either direction)."""
        if remaining >= len(pending):
            return pending
        protected_total = sum(1 for entry in pending if cls._plan_entry_protected(entry))
        normal_budget = max(0, remaining - protected_total)
        kept: list[tuple] = []
        for entry in pending:
            if cls._plan_entry_protected(entry):
                kept.append(entry)
            elif normal_budget > 0:
                kept.append(entry)
                normal_budget -= 1
        return kept

    def _drain_plan(
        self,
        ctx: SystemContext,
        pending: list[tuple],
        reservation: tuple | None,
        enemies_out: list,
        limit: int,
    ) -> tuple[list[tuple], tuple | None]:
        """Construct at most ``limit`` queued births from one wave's plan.

        Shared by the active wave and straggler waves. Preserves the W2
        transactional no-space contract: a blocked head constructs nothing,
        pops nothing, trims nothing, and keeps the plan in order.
        """
        from game.systems.spawner import resolve_enemy_birth_position
        emitted = 0
        while pending and emitted < limit:
            entry = pending[0]
            enemy_cls, wx, wy = entry[0], entry[1], entry[2]
            elite_key = entry[3] if len(entry) > 3 else None
            point = resolve_enemy_birth_position(ctx.world, ctx.buildings, (wx, wy))
            if point is None:
                break  # No constructor, queue pop, slot trimming or completion.
            if reservation is not None:
                needed, wave_cap = reservation
                self._reserve_wave_spawn_slots(ctx, needed, wave_cap)
                alive_count = sum(bool(getattr(e, "is_alive", False)) for e in ctx.enemies)
                remaining = max(0, wave_cap - alive_count)
                pending = self._truncate_plan(pending, remaining)
                reservation = None
                # The head may have changed (or vanished) in truncation —
                # restart the loop so the surviving head is re-resolved.
                continue
            enemy = enemy_cls(*point)
            # Apply difficulty HP/damage multipliers to newly spawned wave enemies
            # WK72: scaling consolidated into DifficultySystem.apply_to_enemy
            if self.difficulty is not None:
                self.difficulty.apply_to_enemy(enemy)
            if elite_key is not None and not getattr(enemy, "is_boss", False):
                # WK160 item 4: deterministic elite raider (isolated RNG stream
                # keyed by the wave slot; see game/content/elite_affixes.py).
                spawn_elite_enemy(
                    enemy,
                    nearby_enemies=tuple(enemies_out),
                    now_ms=int(sim_now_ms()),
                    spawn_key=str(elite_key),
                )
            # WK160 item 3: late-game HP ramp (no-op before minute 10).
            # WK169: tier cap from this system's DifficultySystem.
            apply_late_game_hp_ramp(enemy, self.elapsed_sec, self.difficulty)
            if self.commander:
                self.commander.dispatch(enemy, "wave")
            ctx.enemies.append(enemy)
            enemies_out.append(enemy)
            pending.pop(0)
            emitted += 1
        return pending, reservation

    def _drain_pending_spawns(self, ctx: SystemContext) -> None:
        """WK128: construct and register at most ``stagger_cap`` queued enemies."""
        cap = self.stagger_cap
        limit = len(self._pending_spawns) if cap <= 0 else cap
        self._pending_spawns, self._pending_slot_reservation = self._drain_plan(
            ctx,
            self._pending_spawns,
            self._pending_slot_reservation,
            self._active_wave_enemies,
            limit,
        )

    def _retire_active_wave_to_stragglers(self) -> None:
        """WK160 item 2: move the still-live active wave out of the schedule's
        way. Its survivors, queued births and clear reward remain tracked."""
        self._straggler_waves.append({
            "event_def": self._active_wave_def,
            "enemies": self._active_wave_enemies,
            "reward": self._active_wave_reward,
            "pending": self._pending_spawns,
            "reservation": self._pending_slot_reservation,
        })
        self._active_wave_def = None
        self._active_wave_enemies = []
        self._active_wave_reward = 0
        self._pending_spawns = []
        self._pending_slot_reservation = None
        self._wave_clear_checked = False

    def _update_straggler_waves(self, ctx: SystemContext) -> None:
        """Drain straggler plans and pay out waves that finally cleared."""
        cap = self.stagger_cap
        for record in list(self._straggler_waves):
            if record["pending"]:
                limit = len(record["pending"]) if cap <= 0 else cap
                record["pending"], record["reservation"] = self._drain_plan(
                    ctx, record["pending"], record["reservation"],
                    record["enemies"], limit,
                )
            if record["pending"]:
                continue
            if any(getattr(e, "is_alive", False) for e in record["enemies"]):
                continue
            reward = int(record["reward"])
            if hasattr(ctx.economy, "player_gold"):
                ctx.economy.player_gold += reward
            ctx.event_bus.emit({
                "type": "wave_cleared",
                "name": record["event_def"].name,
                "reward": reward,
            })
            ctx.event_bus.emit({
                "type": "hud_message",
                "text": f"Wave Cleared! +{reward} Gold",
                "color": (255, 215, 0),
            })
            self._straggler_waves.remove(record)

    def _spawn_wave(self, event_def: WaveEventDef, ctx: SystemContext, *,
                    advance_table: bool = True, geometry_key=None) -> None:
        """Plan and register enemies for a wave event (construction staggered).

        ``geometry_key`` (WK160): consume the directional geometry pre-drawn at
        warning time under the same key, instead of redrawing it here. Callers
        without a warning (tests, direct drives) pass None and draw at spawn.
        """
        prepared = self._take_prepared_geometry(geometry_key)
        self._active_wave_def = event_def
        self._wave_clear_checked = False

        # Difficulty multiplier on enemy counts
        count_mult = 1.0
        if self.difficulty is not None:
            count_mult = self.difficulty.get_multiplier("wave_event_count")

        # Determine spawn positions based on direction
        edges = ["top", "bottom", "left", "right"]
        plan: list[tuple] = []
        if event_def.direction == "clustered_near":
            # WK137 r3: scripted-initial-wave-only path — the cluster spawns a short
            # DISTANCE (spawn_dist_tiles) from the castle along a random bearing, then
            # jitters each enemy around that near-anchor. This makes the pack engage
            # the hero line ~35-40 s in, while heroes are still level 1 (the regime the
            # plan's balance math assumed) instead of after a ~30 s edge-to-town march
            # that lets rangers level up to 140-160 hp. Separate branch so the
            # random_edge/all_edges RNG draw order below is byte-identical for table
            # waves. RNG draw order here: ONE uniform (bearing) then two randint per
            # enemy (the cluster jitter).
            if prepared is not None and prepared.get("anchors"):
                # WK160: the bearing was already drawn at warning time.
                agx, agy = prepared["anchors"][0]
            else:
                castle_gx, castle_gy = _castle_center_tile(ctx)
                agx, agy = _near_anchor_tile(
                    self.rng, castle_gx, castle_gy, _initial_cfg.spawn_dist_tiles)
            total = sum(max(1, int(round(bc * count_mult)))
                        for _, bc in event_def.composition)
            cluster = _jitter_around_anchor(
                self.rng, agx, agy, total, _initial_cfg.cluster_jitter_tiles)
            idx = 0
            for enemy_cls, base_count in event_def.composition:
                adjusted_count = max(1, int(round(base_count * count_mult)))
                for _ in range(adjusted_count):
                    wx, wy = cluster[idx]
                    idx += 1
                    plan.append((enemy_cls, wx, wy, None))
        elif event_def.direction == "clustered_edge":
            # WK137 r2: scripted-initial-wave-only path — ONE edge anchor, all enemies
            # jittered tightly around it so the wave engages as a pack. Separate branch
            # so the random_edge/all_edges RNG draw order below is byte-identical.
            chosen_edge = self.rng.choice(edges)
            total = sum(max(1, int(round(bc * count_mult)))
                        for _, bc in event_def.composition)
            cluster = _clustered_positions(
                self.rng, chosen_edge, total, _initial_cfg.cluster_jitter_tiles)
            idx = 0
            for enemy_cls, base_count in event_def.composition:
                adjusted_count = max(1, int(round(base_count * count_mult)))
                for _ in range(adjusted_count):
                    wx, wy = cluster[idx]
                    idx += 1
                    plan.append((enemy_cls, wx, wy, None))
        else:
            # WK160 item 2: table waves use the wk137 deterministic clustered
            # placement — ONE anchor per spawn edge, every enemy jittered
            # around its column's anchor — so raids arrive as columns that
            # engage together instead of a strung-out per-enemy trickle.
            # Construction stays WK128-staggered; W2 footprint legality and
            # the transactional no-space contract are enforced at birth time
            # in _drain_plan (resolve_enemy_birth_position).
            anchors: list[tuple[int, int]] = []
            if prepared is not None and prepared.get("anchors"):
                # WK160: edges/anchors were already drawn at warning time.
                anchors = list(prepared["anchors"])
            else:
                if event_def.direction == "all_edges":
                    spawn_edges = list(edges)
                else:
                    # random_edge (and the nearest_lair fallback): ONE edge
                    # draw, same stream position as the legacy per-enemy path.
                    spawn_edges = [self.rng.choice(edges)]
                for edge in spawn_edges:
                    ax, ay = _edge_position(self.rng, edge)
                    anchors.append((
                        int(round((ax - TILE_SIZE // 2) / TILE_SIZE)),
                        int(round((ay - TILE_SIZE // 2) / TILE_SIZE)),
                    ))
            jitter = TABLE_WAVE_CLUSTER_JITTER_TILES
            for enemy_cls, base_count in event_def.composition:
                adjusted_count = max(1, int(round(base_count * count_mult)))
                for i in range(adjusted_count):
                    agx, agy = anchors[i % len(anchors)]
                    (position,) = _jitter_around_anchor(self.rng, agx, agy, 1, jitter)
                    plan.append((enemy_cls, position[0], position[1], None))

        # WK160 item 4: seed ONE elite raider into every Nth scheduled table
        # wave (~3.5 min cadence) unless the wave already fields a boss-class
        # enemy. The scripted initial wave (advance_table=False) is exempt.
        # WK169: N is difficulty-keyed (elite_seed_every_n).
        if (advance_table
                and plan
                and self._next_table_index % elite_seed_every_n(self.difficulty) == 0
                and not any(isinstance(cls, type) and issubclass(cls, _BOSS_CLASSES)
                            for cls, _ in event_def.composition)):
            enemy_cls, wx, wy, _ = plan[0]
            plan[0] = (enemy_cls, wx, wy,
                       f"wk160_wave_elite:{self._next_table_index}:{event_def.name}")

        # Add to shared enemy list (wave events can exceed normal cap by overflow factor).
        # WK61-R11: reserve slots so themed compositions (e.g. Wolf Pack) are not dropped.
        wave_cap = int(MAX_ALIVE_ENEMIES * _wave_cfg.max_enemy_cap_overflow)
        needed = len(plan)
        # Preserve the existing reservation policy, but only commit it once an
        # actual first birth can proceed. A blocked wave must not trim live units.
        self._pending_slot_reservation = (needed, wave_cap)

        self._active_wave_enemies = []
        self._active_wave_reward = event_def.reward_gold
        self._pending_spawns.extend(plan)
        # Release the first batch on the fire tick (all of it in burst mode).
        self._drain_pending_spawns(ctx)

        if advance_table:
            # Advance index for next wave
            self._next_table_index += 1
            self._warning_emitted = False

        # Emit HUD toast
        ctx.event_bus.emit({
            "type": "hud_message",
            "text": f"INCOMING: {event_def.name}!",
            "color": (255, 100, 100),
        })
