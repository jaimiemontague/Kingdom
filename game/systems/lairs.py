"""
Lair system: places monster lairs in the world and updates them to spawn enemies.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from config import (
    MAP_WIDTH,
    MAP_HEIGHT,
    TILE_SIZE,
    LAIR_INITIAL_COUNT,
    LAIR_MIN_DISTANCE_FROM_CASTLE_TILES,
    LAIR_OPENING_DORMANT_SECONDS,
    LAIR_OPENING_RAMP_END_SECONDS,
    LAIR_OPENING_INITIAL_RATE,
    LAIR_OPENING_STAGGER_SECONDS,
    LAIR_OPENING_ALIVE_CAP,
    LAIR_STASH_GROWTH_PER_SPAWN,
    LAIR_RAID_STREAM_ENABLED,
    LAIR_RAID_START_SECONDS,
    LAIR_RAID_RAMP_SECONDS,
    LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY,
    LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY,
    LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY,
    LAIR_RAID_LEASH_TILES,
    LAIR_RAID_REENGAGE_COOLDOWN_SEC,
    LAIR_RAID_RELEASE_TILES,
    LAIR_RAID_TRACK_MAX_SEC,
    LAIR_RAID_HOLD_WHILE_CASTLE_UNDER_ATTACK,
    LAIR_RAID_MIN_PARTY_FRACTION,
    LAIR_RAID_EARLY_STORM_ENABLED,
    LAIR_RAID_START_SECONDS_BY_DIFFICULTY,
    LAIR_RAID_FULL_STORM_SECONDS_BY_DIFFICULTY,
    LAIR_RAID_SLOPE_PARTY_FRACTION_BY_DIFFICULTY,
    LAIR_RAID_SLOPE_CAP_FRACTION_BY_DIFFICULTY,
    LAIR_RAID_SLOPE_EXPONENT_BY_DIFFICULTY,
    LAIR_RAID_FRONT_STAGGER_SECONDS_BY_DIFFICULTY,
    LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY,
    LAIR_RAID_HERO_HIT_RAMP_START_SECONDS,
    LAIR_RAID_HERO_HIT_RAMP_MAX_MULT,
    LAIR_RAID_INTENSITY_BY_DIFFICULTY,
    LAIR_RAID_INTENSITY_STEPS,
    MAX_ALIVE_ENEMIES,
)
from game.entities.lair import (
    GoblinCamp, WolfDen, SkeletonCrypt, SpiderNest, BanditCamp, MonsterLair,
    raid_departure_tile,
)
from game.sim.determinism import get_rng
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.protocol import GameSystem, SystemContext
from game.systems.pathfinding import invalidate_blocked_cache
from game.systems.spawner import difficulty_key

if TYPE_CHECKING:
    from game.systems.difficulty import DifficultySystem


@dataclass
class LairSpawnSpec:
    lair_cls: type[MonsterLair]
    weight: int


DEFAULT_LAIR_SPECS: list[LairSpawnSpec] = [
    LairSpawnSpec(GoblinCamp, 5),
    LairSpawnSpec(WolfDen, 4),
    LairSpawnSpec(SkeletonCrypt, 2),
    LairSpawnSpec(SpiderNest, 4),
    LairSpawnSpec(BanditCamp, 2),
]


# ---------------------------------------------------------------------------
# WK160 item 3 — late-game lair regrowth (declared before measurement).
#
# Once the wk167 opening window has fully closed (LAIR_OPENING_RAMP_END_SECONDS
# = 900 s; the opening envelope itself is FROZEN and untouched here), the
# world stops going quiet after the player razes the map: every
# LAIR_REGROWTH_INTERVAL_SEC a single new lair rises IF fewer than
# LAIR_REGROWTH_MIN_LIVE lairs are alive, at least
# LAIR_REGROWTH_MIN_DIST_TILES from the castle, up to
# LAIR_REGROWTH_SESSION_CAP regrown lairs per session. Each regrowth is
# announced on the event bus ("lair_regrown" + hud_message) and the new lair
# joins self.lairs/buildings, so attack-lair bounties can target it.
# ---------------------------------------------------------------------------

LAIR_REGROWTH_START_SEC = float(LAIR_OPENING_RAMP_END_SECONDS)
LAIR_REGROWTH_INTERVAL_SEC = 240.0
LAIR_REGROWTH_MIN_LIVE = 3
LAIR_REGROWTH_MIN_DIST_TILES = 40
LAIR_REGROWTH_SESSION_CAP = 5
_REGROWTH_PLACEMENT_TRIES = 120


# ---------------------------------------------------------------------------
# WK170a — Lair War Parties (raid stream). Knobs: config.LAIR_RAID_*;
# diagnosis: tmp/wk170a/diagnosis.md.
#
# Ambient lair spawns keep their exact wk167 behaviour (they are the lair's
# "defender share": global-nearest hero hunters). ON TOP of that, from the
# tier's raid start (early storm: NORMAL 3:00 / HARD 2:30 / EASY 15:00; WK174:
# NORMAL 1:30 / HARD 1:15, EASY unchanged), every living lair whose war front
# has opened musters a lair-typed war party each
# LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY seconds (lairs phase-offset by their
# placement slot, so the town sees a party every interval/5 s from alternating
# directions). WK174: a lair's war front opens on its OWN schedule
# (raid_front_open_sec: raid start + slot * front stagger), decoupled from its
# wk167 ambient wake-up, which it used to wait for (that held every front shut
# until 2:00+). Party size and the alive-raider budget slope from the tier's
# start fractions to the full wk170g storm (raid_storm_level). Raiders
# have their own budget: they never consume the wk167 opening ambient cap, so
# the opening's ambient spawn sequence is identical with or without them. Party
# members:
#   * leave together from the lair side facing their objective (no RNG);
#   * march on the player building nearest the lair (raid objective) — the
#     Enemy's sticky target IS the objective, so the existing long-distance /
#     obstacle-detour movement carries them all the way (no enemy.py change);
#   * fight back when struck (target cleared -> Enemy rescans the nearest
#     threat), but snap back to the march once that fight leaves the leash;
#   * free-roam (ordinary monster) only after the objective falls with them
#     inside the town, or after LAIR_RAID_TRACK_MAX_SEC.
# Destroying a lair drops its un-departed members and ends its schedule.
# Bounded by LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY and the global MAX_ALIVE_ENEMIES
# (120 since wk173 — above every tier's raider cap, so HARD's 90 is reachable;
# see _RAID_RELEASE_PER_CALL); near the cap a pulse that cannot field at least
# LAIR_RAID_MIN_PARTY_FRACTION of its party is held, so top-ups stay waves —
# at every point of the slope (party and budget scale together).
# Zero RNG draws; inert before raid_start_sec() (WK174: >= 75 s — was >= 150 s —
# still far past the WK67 300-tick ~5 s digest window). Before the first ambient
# wake-up (LAIR_OPENING_DORMANT_SECONDS = 120 s) ONLY the raid stream runs; the
# ambient loop stays exactly as dormant as before.
# ---------------------------------------------------------------------------

# Correctness guarantee, not a tuning knob: SimEngine only calls spawn_enemies
# when >= 1 MAX_ALIVE slot is free and slices the result to the free slots, so
# releasing at most ONE raider per call — placed FIRST in the returned list —
# guarantees a raider is never constructed and then dropped. A party therefore
# departs over consecutive ticks (~17 ms apart at 60 Hz): together, to the eye.
_RAID_RELEASE_PER_CALL = 1

# Difficulty-less harnesses (unit fixtures) read the NORMAL tier.
_RAID_DEFAULT_TIER = "normal"

# WK173 S1 (owner ruling 2026-12-15: "herald's post probably shouldn't be an
# enemy objective"): building types a war party never MARCHES on. Raiders may
# still strike one incidentally (Enemy.find_target's nearest-threat scan), but
# the objective picker skips it, and a raider still holding one re-picks.
_RAID_EXCLUDED_OBJECTIVE_TYPES = frozenset({"herald_post"})


def _raid_tier(difficulty) -> str:
    key = difficulty_key(difficulty)
    return key if key in LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY else _RAID_DEFAULT_TIER


def raid_interval_sec(difficulty=None) -> float:
    """WK170a: seconds between one lair's war parties for ``difficulty``."""
    return max(1.0, float(LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY[_raid_tier(difficulty)]))


def _type_str(building_type) -> str:
    """Enum or str building_type -> its plain value ("ranger_guild")."""
    return str(getattr(building_type, "value", building_type))


def _round_half_up(value: float) -> int:
    return int(math.floor(float(value) + 0.5))


# wk170g late shape (LAIR_RAID_EARLY_STORM_ENABLED = False, and EASY's values):
# half-size parties at the start, flat alive cap.
_LATE_SHAPE_PARTY_FRACTION = 0.5
_LATE_SHAPE_CAP_FRACTION = 1.0


def raid_start_sec(difficulty=None) -> float:
    """Early storm: sim-second the first war party musters for ``difficulty``."""
    if not LAIR_RAID_EARLY_STORM_ENABLED:
        return float(LAIR_RAID_START_SECONDS)
    return float(LAIR_RAID_START_SECONDS_BY_DIFFICULTY[_raid_tier(difficulty)])


def raid_full_storm_sec(difficulty=None) -> float:
    """Early storm: sim-second the slope reaches the full wk170g storm (>= start)."""
    start = raid_start_sec(difficulty)
    if not LAIR_RAID_EARLY_STORM_ENABLED:
        return start + max(0.0, float(LAIR_RAID_RAMP_SECONDS))
    return max(start, float(LAIR_RAID_FULL_STORM_SECONDS_BY_DIFFICULTY[_raid_tier(difficulty)]))


# WK174: front-open comparisons tolerate float noise far below the 1 ms sim clock
# (a front stagger of interval + interval/5 lands exactly on the lair's pulse grid,
# which is accumulated by repeated addition).
_RAID_FRONT_EPS_SEC = 1e-6


def raid_front_stagger_sec(difficulty=None) -> float:
    """WK174: seconds between consecutive lairs' war-front openings (early storm)."""
    if not LAIR_RAID_EARLY_STORM_ENABLED:
        return 0.0
    return max(0.0, float(LAIR_RAID_FRONT_STAGGER_SECONDS_BY_DIFFICULTY.get(_raid_tier(difficulty), 0.0)))


def raid_front_open_sec(slot: int, difficulty=None) -> float:
    """WK174: sim-second the war front of the lair in placement ``slot`` opens.

    Early storm: raid_start_sec + slot * raid_front_stagger_sec — the lair's OWN
    schedule, independent of its wk167 ambient wake-up, so NORMAL/HARD fronts
    open one by one from the tier start (NORMAL 1:30 / 2:04 / 2:37 / 3:11 / 3:44).
    Revert switch (wk170g shape): the later of the stream start and the lair's
    wk167 ambient wake-up (the pre-WK174 rule).
    """
    slot = max(0, int(slot))
    start = raid_start_sec(difficulty)
    if not LAIR_RAID_EARLY_STORM_ENABLED:
        wake = float(LAIR_OPENING_DORMANT_SECONDS) + slot * max(0.0, float(LAIR_OPENING_STAGGER_SECONDS))
        return max(start, wake)
    return start + slot * raid_front_stagger_sec(difficulty)


def raid_hero_hit_mult(difficulty=None, elapsed_sec: float = 0.0) -> float:
    """WK174 L3: multiplier a raider released at session-second ``elapsed_sec``
    applies to its raw hit on a HERO (Enemy.do_attack; buildings untouched).

    1.0 before LAIR_RAID_HERO_HIT_RAMP_START_SECONDS, then +rate per sim-minute,
    capped at LAIR_RAID_HERO_HIT_RAMP_MAX_MULT. A 0.0 rate (the one-line revert,
    and EASY/HARD) returns exactly 1.0. Pure: no RNG, no state.
    """
    rate = float(LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY.get(_raid_tier(difficulty), 0.0))
    if rate <= 0.0:
        return 1.0
    over_min = max(0.0, float(elapsed_sec) - float(LAIR_RAID_HERO_HIT_RAMP_START_SECONDS)) / 60.0
    if over_min <= 0.0:
        return 1.0
    return min(max(1.0, float(LAIR_RAID_HERO_HIT_RAMP_MAX_MULT)), 1.0 + rate * over_min)


def raid_storm_progress(difficulty=None, elapsed_sec: float | None = None) -> float:
    """0.0 at the tier's raid start -> 1.0 at full storm (linear). None -> 1.0."""
    if elapsed_sec is None:
        return 1.0
    start = raid_start_sec(difficulty)
    span = raid_full_storm_sec(difficulty) - start
    if span <= 0.0:
        return 1.0 if float(elapsed_sec) >= start else 0.0
    return min(1.0, max(0.0, (float(elapsed_sec) - start) / span))


def raid_storm_level(difficulty=None, elapsed_sec: float | None = None) -> float:
    """Shaped slope position: progress ** exponent (linear when the exponent is 1)."""
    progress = raid_storm_progress(difficulty, elapsed_sec)
    if not LAIR_RAID_EARLY_STORM_ENABLED or progress >= 1.0:
        return progress
    exponent = max(0.05, float(LAIR_RAID_SLOPE_EXPONENT_BY_DIFFICULTY.get(_raid_tier(difficulty), 1.0)))
    return progress if exponent == 1.0 else progress ** exponent


def _slope_fractions(difficulty) -> tuple[float, float]:
    """(party fraction, alive-cap fraction) at the start of the tier's slope."""
    if not LAIR_RAID_EARLY_STORM_ENABLED:
        return (_LATE_SHAPE_PARTY_FRACTION, _LATE_SHAPE_CAP_FRACTION)
    tier = _raid_tier(difficulty)
    party = float(LAIR_RAID_SLOPE_PARTY_FRACTION_BY_DIFFICULTY[tier])
    cap = float(LAIR_RAID_SLOPE_CAP_FRACTION_BY_DIFFICULTY[tier])
    return (min(1.0, max(0.0, party)), min(1.0, max(0.0, cap)))


def raid_alive_cap(difficulty=None, elapsed_sec: float | None = None) -> int:
    """Max simultaneously-alive raiders (all lairs) for ``difficulty``.

    WK170a tier cap; early storm: sloped from the tier's start fraction to the
    full cap at raid_full_storm_sec. ``elapsed_sec=None`` reads the full cap.
    """
    full = max(0, int(LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY.get(_raid_tier(difficulty), 0)))
    if full <= 0 or elapsed_sec is None:
        return full
    start_fraction = _slope_fractions(difficulty)[1]
    level = raid_storm_level(difficulty, elapsed_sec)
    return max(1, _round_half_up(full * (start_fraction + (1.0 - start_fraction) * level)))


def raid_party_size(roster_len: int, difficulty=None, elapsed_sec: float | None = None) -> int:
    """WK170a: war-party size for a lair roster of ``roster_len`` (>= 1 when roster_len > 0).

    Tier scale (LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY) on the NORMAL roster,
    then the slope: the tier's start fraction at raid_start_sec -> 100% at
    raid_full_storm_sec (EASY / switch off: 50% -> 100% over
    LAIR_RAID_RAMP_SECONDS). ``elapsed_sec=None`` reads the full size.
    """
    if roster_len <= 0:
        return 0
    scale = float(LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY.get(_raid_tier(difficulty), 1.0))
    base = max(1, _round_half_up(roster_len * scale))
    if elapsed_sec is None:
        return base
    start_fraction = _slope_fractions(difficulty)[0]
    level = raid_storm_level(difficulty, elapsed_sec)
    return max(1, _round_half_up(base * (start_fraction + (1.0 - start_fraction) * level)))


def _env_raid_dial() -> float:
    """wk175: launch value of the raid-intensity dial (env KINGDOM_RAID_INTENSITY)."""
    raw = os.environ.get("KINGDOM_RAID_INTENSITY", "").strip()
    try:
        value = float(raw) if raw else 1.0
    except ValueError:
        value = 1.0
    return min(20.0, max(0.1, value))


class LairSystem(GameSystem):
    rebuild_types = {
        "goblin_camp": GoblinCamp, "wolf_den": WolfDen, "skeleton_crypt": SkeletonCrypt,
        "spider_nest": SpiderNest, "bandit_camp": BanditCamp,
    }

    def __init__(self, world, difficulty: "DifficultySystem | None" = None,
                 *, opening_start_ms: int | None = None, event_bus=None):
        self.world = world
        self.difficulty = difficulty
        self.lairs: list[MonsterLair] = []
        self.commander = None
        # Deterministic stream for lair placement / type selection.
        self.rng = get_rng("lair_system")
        # Engines pass their session origin explicitly because their public clock
        # is published only after all systems have been constructed.
        self._opening_start_ms = int(sim_now_ms() if opening_start_ms is None else opening_start_ms)
        # WK167: enemies spawned by lairs while the opening alive-cap window is
        # active; pruned by liveness each tick so the cap measures simultaneous
        # lair-sourced attackers. Cleared when the window closes.
        self._opening_spawned_alive: list = []
        # WK160 item 3: regrowth announcements (optional; None keeps the
        # standalone/legacy construction contract silent).
        self.event_bus = event_bus
        self._regrowth_next_check_sec: float = LAIR_REGROWTH_START_SEC
        self._regrown_total: int = 0
        # WK170a war parties (all inert until LAIR_RAID_START_SECONDS). Keys are
        # "<type>:<gx>:<gy>" (deterministic; lairs never overlap). Iteration is
        # always over self.lairs / list order, never over these dicts.
        self._raid_next_sec: dict[str, float] = {}
        self._raid_seeded: bool = False
        # Un-departed party members: (lair, enemy_cls, objective), FIFO.
        self._raid_pending: list[tuple] = []
        # Departed raiders still under raid intent (marching / engaged).
        self._raiders: list = []
        self._raid_parties_total: int = 0
        self._raiders_released_total: int = 0
        self._raid_announced: bool = False
        self._raid_pulses_held_siege: int = 0
        self._raid_pulses_held_cap: int = 0
        # wk175 raid-intensity dial (player/tester knob; F6/F7 in game).
        self.raid_dial: float = _env_raid_dial()

    # ------------------------------------------------------------------
    # wk175 raid-intensity dial
    # ------------------------------------------------------------------

    def raid_intensity(self) -> float:
        """Effective intensity: the difficulty's baked value x the player's dial."""
        base = float(LAIR_RAID_INTENSITY_BY_DIFFICULTY.get(_raid_tier(self.difficulty), 1.0))
        return max(0.0, base * float(self.raid_dial))

    def step_raid_dial(self, direction: int) -> float:
        """Move the dial one LAIR_RAID_INTENSITY_STEPS notch up (>0) or down (<0)."""
        steps = tuple(float(s) for s in LAIR_RAID_INTENSITY_STEPS)
        cur = float(self.raid_dial)
        if direction > 0:
            nxt = next((s for s in steps if s > cur + 1e-9), steps[-1])
        else:
            nxt = next((s for s in reversed(steps) if s < cur - 1e-9), steps[0])
        self.raid_dial = nxt
        return nxt

    def max_alive_enemies(self) -> int:
        """Global enemy ceiling: MAX_ALIVE_ENEMIES plus the dial's extra raider budget."""
        base = int(MAX_ALIVE_ENEMIES)
        intensity = self.raid_intensity()
        if intensity <= 1.0:
            return base
        full = int(LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY.get(_raid_tier(self.difficulty), 0))
        return base + max(0, _round_half_up(full * intensity) - full)

    def _scaled_by_intensity(self, value: int) -> int:
        intensity = self.raid_intensity()
        if intensity == 1.0:
            return value  # exact pre-dial arithmetic at the default
        return max(1, _round_half_up(value * intensity)) if value > 0 else value

    def _distance_tiles(self, ax: int, ay: int, bx: int, by: int) -> float:
        dx = ax - bx
        dy = ay - by
        return (dx * dx + dy * dy) ** 0.5

    def _overlaps_existing(self, gx: int, gy: int, size: tuple[int, int], buildings: list) -> bool:
        for b in buildings or []:
            if getattr(b, "hp", 1) <= 0:
                continue
            for dx in range(size[0]):
                for dy in range(size[1]):
                    if hasattr(b, "occupies_tile") and b.occupies_tile(gx + dx, gy + dy):
                        return True
        return False

    def _pick_lair_type(self) -> type[MonsterLair]:
        bag: list[type[MonsterLair]] = []
        for spec in DEFAULT_LAIR_SPECS:
            bag.extend([spec.lair_cls] * max(1, int(spec.weight)))
        rng = getattr(self, "rng", get_rng("lair_system"))
        return rng.choice(bag)

    def spawn_initial_lairs(self, buildings: list, castle) -> list[MonsterLair]:
        """
        Create and register initial lairs, also appending them to `buildings`.
        """
        castle_gx = getattr(castle, "grid_x", MAP_WIDTH // 2)
        castle_gy = getattr(castle, "grid_y", MAP_HEIGHT // 2)

        created: list[MonsterLair] = []
        tries = 0
        max_tries = LAIR_INITIAL_COUNT * 250

        # Try to ensure early variety: prefer unique lair types until we've placed at least
        # `min(LAIR_INITIAL_COUNT, len(DEFAULT_LAIR_SPECS))` distinct lairs (if placement allows).
        want_unique = min(int(LAIR_INITIAL_COUNT), len(DEFAULT_LAIR_SPECS))
        used: set[type[MonsterLair]] = set()

        while len(created) < LAIR_INITIAL_COUNT and tries < max_tries:
            tries += 1
            lair_cls = self._pick_lair_type()
            if len(used) < want_unique and lair_cls in used:
                continue

            # Create a temp at (0,0) to read size, then discard if invalid
            tmp = lair_cls(0, 0)
            w, h = tmp.size

            rng = getattr(self, "rng", get_rng("lair_system"))
            gx = rng.randint(1, max(1, MAP_WIDTH - w - 2))
            gy = rng.randint(1, max(1, MAP_HEIGHT - h - 2))

            if not self.world.is_buildable(gx, gy, w, h):
                continue
            if self._overlaps_existing(gx, gy, (w, h), buildings):
                continue
            if self._distance_tiles(gx, gy, castle_gx, castle_gy) < LAIR_MIN_DISTANCE_FROM_CASTLE_TILES:
                continue

            lair = lair_cls(gx, gy)
            # WK167: stable per-lair stagger slot (placement order). Stored on
            # the lair because cleared lairs are removed from self.lairs, which
            # would otherwise shift enumerate() offsets mid-session.
            lair.opening_stagger_index = len(created)
            self.lairs.append(lair)
            buildings.append(lair)
            invalidate_blocked_cache()
            created.append(lair)
            used.add(lair_cls)

        print(f"[LairSystem] Placed {len(created)} lairs: "
              f"{[(l.grid_x, l.grid_y, type(l).__name__) for l in created]}")
        return created

    def update(self, ctx: SystemContext, dt: float) -> None:
        """Protocol update hook that appends spawned lair enemies to shared context."""
        spawned = self.spawn_enemies(dt, ctx.buildings)
        if spawned:
            ctx.enemies.extend(spawned)

    def _opening_rate(self, elapsed_sec: float, lair_index: int) -> float:
        """Session-relative opening envelope for one lair (0.0 = still dormant).

        WK167: per-lair staggered onset. Lair ``i`` runs the same dormancy+ramp
        envelope shifted ``i * LAIR_OPENING_STAGGER_SECONDS`` later, so the five
        lairs no longer synchronize their full-rate onset into one minute-2 dump
        (wk164 Lab: 34-36 enemies alive at minute 2, castle dead before minute 5
        on 5/10 NORMAL seeds). Stagger 0 restores the shared W0-B envelope.
        """
        local = elapsed_sec - lair_index * max(0.0, float(LAIR_OPENING_STAGGER_SECONDS))
        if local < LAIR_OPENING_DORMANT_SECONDS:
            return 0.0
        ramp_span = max(1.0, LAIR_OPENING_RAMP_END_SECONDS - LAIR_OPENING_DORMANT_SECONDS)
        ramp_progress = min(1.0, (local - LAIR_OPENING_DORMANT_SECONDS) / ramp_span)
        return LAIR_OPENING_INITIAL_RATE + (1.0 - LAIR_OPENING_INITIAL_RATE) * ramp_progress

    def _opening_cap(self) -> int:
        """WK167: cap on simultaneous lair-sourced attackers during the opening.

        Scaled by the difficulty enemies_per_wave multiplier so HARD keeps a
        meaningfully higher ceiling (NORMAL cap N -> HARD ~1.5N, EASY ~0.6N).
        0 disables the cap.
        """
        cap = int(LAIR_OPENING_ALIVE_CAP)
        if cap <= 0:
            return 0
        if self.difficulty is not None:
            cap = max(1, int(round(cap * self.difficulty.get_multiplier("enemies_per_wave"))))
        return cap

    def spawn_enemies(self, dt: float, buildings: list) -> list:
        """
        Update lairs; return a list of newly spawned enemies.

        Lairs are stored both in `self.lairs` and in the shared `buildings` list.
        WK60: applies difficulty multipliers to lair spawn intervals and enemy stats.
        WK167: per-lair staggered opening envelope + opening alive-cap (see
        _opening_rate/_opening_cap); retuned from wk164 Playtest Lab evidence.
        """
        elapsed_sec = max(0.0, (int(sim_now_ms()) - self._opening_start_ms) / 1000.0)
        if elapsed_sec < LAIR_OPENING_DORMANT_SECONDS:
            # Do not accumulate a timer debt that bursts on the activation tick.
            # WK174: NORMAL/HARD war fronts open before any lair's ambient
            # wake-up (1:30 / 1:15), so ONLY the raid stream runs here (it is
            # inert — returns [] — before the tier start, and always on EASY /
            # with the revert switch). Ambient timers, the opening-cap
            # bookkeeping and regrowth stay exactly as dormant as before.
            return self._update_raid_stream(elapsed_sec, buildings)

        # WK160 item 3: late-game regrowth (inert until the opening window
        # closes; never touches the frozen opening envelope below).
        self._maybe_regrow_lair(elapsed_sec, buildings)
        # Difficulty still composes with the session-relative opening envelope.
        interval_div = 1.0
        if self.difficulty is not None:
            interval_mult = self.difficulty.get_multiplier("spawn_interval")
            if interval_mult > 0:
                # Higher interval_mult = slower spawns → divide dt by it so the timer ticks slower
                interval_div = interval_mult

        # WK167 opening alive-cap window: while the (unstaggered) ramp is still
        # running, lairs collectively hold once their alive spawn count reaches
        # the cap. Held lairs do not advance timers, so no burst debt releases
        # when the cap frees up. Overshoot is bounded to one lair's pack: the
        # count is re-checked before each lair update.
        cap = self._opening_cap()
        cap_window = cap > 0 and elapsed_sec < LAIR_OPENING_RAMP_END_SECONDS
        if cap_window:
            self._opening_spawned_alive = [
                e for e in self._opening_spawned_alive if getattr(e, "is_alive", False)
            ]
        elif self._opening_spawned_alive:
            self._opening_spawned_alive = []

        # WK170a: war parties (inert before raid_start_sec). Early storm: raiders
        # run on their OWN sloped budget and are never counted against the
        # opening ambient cap, so the ambient loop below reads exactly what it
        # would read without the stream.
        raiders_out = self._update_raid_stream(elapsed_sec, buildings)

        spawned = []
        for index, lair in enumerate(list(self.lairs)):
            if lair.hp <= 0:
                continue
            stagger_slot = int(getattr(lair, "opening_stagger_index", index))
            rate = self._opening_rate(elapsed_sec, stagger_slot)
            if rate <= 0.0:
                # This lair is still dormant (staggered onset): no timer debt.
                continue
            if cap_window and len(self._opening_spawned_alive) + len(spawned) >= cap:
                break
            new_enemies = lair.update(dt * rate / interval_div, self.world, buildings)
            for enemy in new_enemies:
                if self.difficulty is not None:
                    self.difficulty.apply_to_enemy(enemy)
                if self.commander:
                    # Take the starting HP snapshot after difficulty scaling.
                    self.commander.dispatch(enemy, self._raid_key(lair))
            spawned.extend(new_enemies)
        if cap_window and spawned:
            self._opening_spawned_alive.extend(spawned)

        # WK170a: raiders FIRST — SimEngine keeps result[:free_slots] (>= 1).
        if raiders_out:
            return raiders_out + spawned
        return spawned

    # ------------------------------------------------------------------
    # WK170a — war parties (raid stream)
    # ------------------------------------------------------------------

    @staticmethod
    def _raid_key(lair) -> str:
        return f"{lair.building_type}:{int(lair.grid_x)}:{int(lair.grid_y)}"

    @staticmethod
    def _is_excluded_objective_type(building) -> bool:
        """WK173 S1: a building type war parties never march on (Herald's Post)."""
        return _type_str(getattr(building, "building_type", None)) in _RAID_EXCLUDED_OBJECTIVE_TYPES

    @staticmethod
    def _is_raid_objective(building) -> bool:
        """A live, attackable, surface PLAYER-side building (never a lair/POI,
        never a WK173 S1 excluded type such as the Herald's Post)."""
        if building is None or getattr(building, "is_lair", False):
            return False
        if LairSystem._is_excluded_objective_type(building):
            return False
        if getattr(building, "hp", 0) <= 0:
            return False
        if not getattr(building, "is_targetable", False):
            return False
        return int(getattr(building, "layer", 0) or 0) == 0

    def _pick_raid_objective(self, x: float, y: float, buildings: list):
        """Nearest raid objective to (x, y); ties keep list order. None if none."""
        best = None
        best_d = None
        for b in buildings or []:
            if not self._is_raid_objective(b):
                continue
            dx = float(getattr(b, "center_x", 0.0)) - float(x)
            dy = float(getattr(b, "center_y", 0.0)) - float(y)
            d = dx * dx + dy * dy
            if best_d is None or d < best_d:
                best = b
                best_d = d
        return best

    def live_raiders(self) -> list:
        """WK170a: departed raiders still under raid intent (read-only copy)."""
        return [r for r in self._raiders if getattr(r, "is_alive", False)]

    def pending_raiders(self) -> int:
        """WK170a: mustered party members not yet departed."""
        return len(self._raid_pending)

    def _update_raid_stream(self, elapsed_sec: float, buildings: list) -> list:
        """Maintain marching raiders, muster due parties, release <= 1 raider."""
        if not LAIR_RAID_STREAM_ENABLED or elapsed_sec < raid_start_sec(self.difficulty):
            return []
        # Standalone/legacy harnesses drive this system without world geometry
        # (world=None); departures need real tile queries, so stay inert.
        if self.world is None or not hasattr(self.world, "is_walkable"):
            return []
        now_ms = int(sim_now_ms())
        self._maintain_raiders(elapsed_sec, now_ms, buildings)
        self._muster_raid_parties(elapsed_sec, buildings)
        return self._release_raiders(elapsed_sec, buildings)

    def _muster_raid_parties(self, elapsed_sec: float, buildings: list) -> None:
        interval = raid_interval_sec(self.difficulty)
        # Early storm: the alive-raider budget slopes up to the tier cap.
        # wk175: x the raid-intensity dial (1.0 -> unchanged).
        alive_cap = self._scaled_by_intensity(raid_alive_cap(self.difficulty, elapsed_sec))
        n_slots = max(1, int(LAIR_INITIAL_COUNT))
        start = raid_start_sec(self.difficulty)
        besieged = False
        if LAIR_RAID_HOLD_WHILE_CASTLE_UNDER_ATTACK:
            castle = next((b for b in buildings or []
                           if _type_str(getattr(b, "building_type", None)) == "castle"), None)
            besieged = castle is not None and bool(getattr(castle, "is_under_attack", False))
        for lair in list(self.lairs):
            if getattr(lair, "hp", 0) <= 0:
                continue
            if not callable(getattr(lair, "raid_roster", None)) or not lair.raid_roster():
                # WK174: not a war-party lair (every MonsterLair has a roster;
                # legacy/stub harness lairs do not). Now that fronts can open
                # before 2:00 such stubs meet the stream earlier: never muster.
                continue
            key = self._raid_key(lair)
            nxt = self._raid_next_sec.get(key)
            if nxt is None:
                if self._raid_seeded or getattr(lair, "regrown_at_sec", None) is not None:
                    # Risen after the stream began (wk160 regrowth): one full
                    # interval of grace before its first party.
                    nxt = float(elapsed_sec) + interval
                else:
                    slot = int(getattr(lair, "opening_stagger_index", 0)) % n_slots
                    nxt = start + slot * interval / n_slots
                self._raid_next_sec[key] = nxt
            if elapsed_sec < nxt:
                continue
            # Advance past 'now' without accruing burst debt (one party max).
            while nxt <= elapsed_sec:
                nxt += interval
            self._raid_next_sec[key] = nxt
            if not self._raid_front_open(lair, elapsed_sec):
                continue  # this lair's war front has not opened yet: no party, no debt
            if besieged:
                self._raid_pulses_held_siege += 1
                continue  # castle under attack: this party is held (no debt)

            roster = lair.raid_roster()
            size = self._scaled_by_intensity(raid_party_size(len(roster), self.difficulty, elapsed_sec))
            room = alive_cap - len(self._raiders) - len(self._raid_pending)
            min_party = max(1, _round_half_up(size * float(LAIR_RAID_MIN_PARTY_FRACTION)))
            if size <= 0 or room < min_party:
                self._raid_pulses_held_cap += 1
                continue  # held pulse (cap): no debt, the next one stays on schedule
            size = min(size, room)
            objective = self._pick_raid_objective(lair.center_x, lair.center_y, buildings)
            if objective is None:
                continue
            for i in range(size):
                self._raid_pending.append((lair, roster[i % len(roster)], objective))
            self._raid_parties_total += 1
            self._emit_raid_departed(lair, objective, size)
        self._raid_seeded = True

    def _raid_front_open(self, lair, elapsed_sec: float) -> bool:
        """WK174: has this lair's war front opened (see raid_front_open_sec)?"""
        slot = int(getattr(lair, "opening_stagger_index", 0))
        if not LAIR_RAID_EARLY_STORM_ENABLED:
            # wk170g shape (revert switch): the pre-WK174 gate, verbatim — the
            # lair's own wk167 staggered ambient wake-up.
            return self._opening_rate(elapsed_sec, slot) > 0.0
        return float(elapsed_sec) + _RAID_FRONT_EPS_SEC >= raid_front_open_sec(slot, self.difficulty)

    def _emit_raid_departed(self, lair, objective, size: int) -> None:
        if self.event_bus is None:
            return
        self.event_bus.emit({
            "type": "lair_raid_departed",
            "lair_type": _type_str(lair.building_type),
            "entity_id": str(getattr(lair, "entity_id", "")),
            "x": float(lair.center_x),
            "y": float(lair.center_y),
            "party_size": int(size),
            "objective_type": _type_str(getattr(objective, "building_type", "")),
            "objective_x": float(getattr(objective, "center_x", 0.0)),
            "objective_y": float(getattr(objective, "center_y", 0.0)),
            "parties_total": int(self._raid_parties_total),
            "time_ms": int(sim_now_ms()),
        })
        if not self._raid_announced:
            self._raid_announced = True
            self.event_bus.emit({
                "type": "hud_message",
                "text": "War parties march from the monster lairs!",
                "color": (255, 120, 80),
            })

    def _release_raiders(self, elapsed_sec: float, buildings: list) -> list:
        out: list = []
        while self._raid_pending and len(out) < _RAID_RELEASE_PER_CALL:
            lair, enemy_cls, objective = self._raid_pending[0]
            if getattr(lair, "hp", 0) <= 0 or not any(l is lair for l in self.lairs):
                # Lair destroyed: its un-departed members never leave.
                self._raid_pending = [p for p in self._raid_pending if p[0] is not lair]
                continue
            if not self._is_raid_objective(objective) or not any(b is objective for b in buildings or []):
                objective = self._pick_raid_objective(lair.center_x, lair.center_y, buildings)
                if objective is None:
                    self._raid_pending.pop(0)
                    continue
            tile = raid_departure_tile(
                self.world, buildings, lair,
                (float(objective.center_x), float(objective.center_y)))
            self._raid_pending.pop(0)
            if tile is None:
                continue  # boxed-in lair: this member is lost (as an ambient pack would be)
            raider = enemy_cls(tile[0] * TILE_SIZE + TILE_SIZE / 2,
                               tile[1] * TILE_SIZE + TILE_SIZE / 2)
            if self.difficulty is not None:
                self.difficulty.apply_to_enemy(raider)
            raider.lair_raider = True
            # WK174 L3: hero-hit ramp (1.0 when the knob is off -> no effect).
            raider.raid_hero_hit_mult = raid_hero_hit_mult(self.difficulty, elapsed_sec)
            raider.raid_lair_type = _type_str(lair.building_type)
            # A witnessed party is evidence for its own camp only, never a
            # replacement lair of the same type or a scripted wave.
            raider.raid_source_id = str(getattr(lair, "entity_id", "") or "")
            raider._raid_objective = objective
            raider._raid_hp_seen = int(raider.hp)
            raider._raid_reengage_ms = 0
            raider._raid_born_sec = float(elapsed_sec)
            raider.target = objective
            if self.commander:
                self.commander.dispatch(raider, self._raid_key(lair))
            lair.add_stash(LAIR_STASH_GROWTH_PER_SPAWN)
            self._raiders.append(raider)
            self._raiders_released_total += 1
            out.append(raider)
        return out

    @staticmethod
    def _target_point(target) -> tuple[float, float] | None:
        if getattr(target, "grid_x", None) is not None and hasattr(target, "center_x"):
            return (float(target.center_x), float(target.center_y))
        if hasattr(target, "x") and hasattr(target, "y"):
            return (float(target.x), float(target.y))
        return None

    def _maintain_raiders(self, elapsed_sec: float, now_ms: int, buildings: list) -> None:
        """Keep departed raiders on the march (engage-on-hit + leash)."""
        if not self._raiders:
            return
        leash_sq = (float(LAIR_RAID_LEASH_TILES) * TILE_SIZE) ** 2
        release_sq = (float(LAIR_RAID_RELEASE_TILES) * TILE_SIZE) ** 2
        cooldown_ms = int(float(LAIR_RAID_REENGAGE_COOLDOWN_SEC) * 1000)
        # Membership only (never iterated): an objective removed from the world
        # without hitting 0 hp (demolition) must not ping-pong with Enemy's own
        # inactive-target rescan.
        present = {id(b) for b in buildings or []}
        keep: list = []
        for raider in self._raiders:
            if not getattr(raider, "is_alive", False):
                continue
            if elapsed_sec - float(getattr(raider, "_raid_born_sec", elapsed_sec)) > LAIR_RAID_TRACK_MAX_SEC:
                continue  # reverts to an ordinary monster (also bounds silently-removed ones)
            objective = getattr(raider, "_raid_objective", None)
            if not self._is_raid_objective(objective) or id(objective) not in present:
                point = self._target_point(objective) if objective is not None else None
                # WK173 S1: an excluded-type objective (Herald's Post) did not
                # "fall" — always re-pick, never release into town still on it.
                if point is not None and not self._is_excluded_objective_type(objective):
                    dx = point[0] - float(raider.x)
                    dy = point[1] - float(raider.y)
                    if dx * dx + dy * dy <= release_sq:
                        continue  # objective fell with the raider in town: free-roam
                fresh = self._pick_raid_objective(raider.x, raider.y, buildings)
                if fresh is None:
                    continue
                if raider.target is None or raider.target is objective:
                    raider.target = fresh
                raider._raid_objective = objective = fresh
            hp = int(getattr(raider, "hp", 0))
            took_hit = hp < int(getattr(raider, "_raid_hp_seen", hp))
            raider._raid_hp_seen = hp
            target = raider.target
            if target is objective:
                if took_hit and now_ms >= int(getattr(raider, "_raid_reengage_ms", 0)):
                    # Fight back: Enemy.update rescans the nearest threat next tick.
                    raider.target = None
            elif target is not None:
                point = self._target_point(target)
                alive = bool(getattr(target, "is_alive", getattr(target, "hp", 1) > 0))
                far = True
                if point is not None:
                    dx = point[0] - float(raider.x)
                    dy = point[1] - float(raider.y)
                    far = dx * dx + dy * dy > leash_sq
                if not alive or far or getattr(target, "is_lair", False):
                    raider.target = objective
                    raider._raid_reengage_ms = now_ms + cooldown_ms
            keep.append(raider)
        self._raiders = keep

    # ------------------------------------------------------------------
    # WK160 item 3 — late-game regrowth
    # ------------------------------------------------------------------

    def _castle_tile(self, buildings: list) -> tuple[int, int]:
        castle = next(
            (b for b in buildings or []
             if getattr(b, "building_type", None) == "castle"),
            None,
        )
        if castle is not None:
            return (int(getattr(castle, "grid_x", MAP_WIDTH // 2)),
                    int(getattr(castle, "grid_y", MAP_HEIGHT // 2)))
        return (MAP_WIDTH // 2, MAP_HEIGHT // 2)

    def regrowth_upcoming(self, until_sec: float) -> bool:
        return self._regrown_total < LAIR_REGROWTH_SESSION_CAP and self._regrowth_next_check_sec <= until_sec

    @staticmethod
    def rebuild_radii():
        return range(LAIR_REGROWTH_MIN_DIST_TILES + 1, min(MAP_WIDTH, MAP_HEIGHT) // 2, 8)

    def valid_rebuild_site(self, gx, gy, size, buildings):
        w, h = size
        town = getattr(self.world, "fortifications", None)
        if town and town.rings and (gx, gy) in town.rings[-1].interior:
            return False
        return (1 <= gx <= MAP_WIDTH - w - 2 and 1 <= gy <= MAP_HEIGHT - h - 2
                and self._distance_tiles(gx, gy, *self._castle_tile(buildings)) >= LAIR_REGROWTH_MIN_DIST_TILES
                and self.world.is_buildable(gx, gy, w, h)
                and not self._overlaps_existing(gx, gy, size, buildings))

    def _regrowth_candidates(self):
        if self.commander and self.commander.rebuild:
            kind, gx, gy = self.commander.rebuild
            self.commander.rebuild = None
            yield self.rebuild_types[kind], gx, gy, (3, 3)
        # Preserve the original random fallback and draw order.
        rng = getattr(self, "rng", get_rng("lair_system"))
        for _ in range(_REGROWTH_PLACEMENT_TRIES):
            lair_cls = self._pick_lair_type()
            w, h = lair_cls(0, 0).size
            gx = rng.randint(1, max(1, MAP_WIDTH - w - 2))
            gy = rng.randint(1, max(1, MAP_HEIGHT - h - 2))
            yield lair_cls, gx, gy, (w, h)

    def _maybe_regrow_lair(self, elapsed_sec: float, buildings: list) -> "MonsterLair | None":
        """Regrow at most ONE lair per LAIR_REGROWTH_INTERVAL_SEC check.

        Conditions (all declared before measurement): the opening window has
        closed (>= LAIR_REGROWTH_START_SEC), fewer than LAIR_REGROWTH_MIN_LIVE
        lairs are alive, and fewer than LAIR_REGROWTH_SESSION_CAP lairs have
        been regrown this session. A missed check accrues no debt: the
        schedule simply advances past the gap (no multi-lair burst).
        """
        if elapsed_sec < self._regrowth_next_check_sec:
            return None
        # Advance the cadence past 'now' without accruing burst debt.
        while self._regrowth_next_check_sec <= elapsed_sec:
            self._regrowth_next_check_sec += LAIR_REGROWTH_INTERVAL_SEC

        if self._regrown_total >= LAIR_REGROWTH_SESSION_CAP:
            return None
        # Standalone/legacy harnesses drive this system without world geometry
        # (world=None); regrowth needs real placement queries, so stay inert.
        if self.world is None or not hasattr(self.world, "is_buildable"):
            return None
        live = [lair for lair in self.lairs if getattr(lair, "hp", 0) > 0]
        if len(live) >= LAIR_REGROWTH_MIN_LIVE:
            return None

        for lair_cls, gx, gy, size in self._regrowth_candidates():
            if not self.valid_rebuild_site(gx, gy, size, buildings):
                continue

            lair = lair_cls(gx, gy)
            # Post-window: slot 0 means the opening envelope reads full rate
            # (local time is already past the ramp end), never a fresh ramp.
            lair.opening_stagger_index = 0
            # WK170a: a freshly risen lair gets one raid interval of grace.
            lair.regrown_at_sec = float(elapsed_sec)
            self.lairs.append(lair)
            buildings.append(lair)
            invalidate_blocked_cache()
            self._regrown_total += 1

            if self.event_bus is not None:
                display = str(lair.building_type).replace("_", " ").title()
                self.event_bus.emit({
                    "type": "lair_regrown",
                    "lair_type": str(lair.building_type),
                    "entity_id": str(getattr(lair, "entity_id", "")),
                    "x": float(getattr(lair, "center_x", gx * 32)),
                    "y": float(getattr(lair, "center_y", gy * 32)),
                    "grid_x": int(gx),
                    "grid_y": int(gy),
                    "live_lairs": len(live) + 1,
                    "regrown_total": int(self._regrown_total),
                    "time_ms": int(sim_now_ms()),
                })
                self.event_bus.emit({
                    "type": "hud_message",
                    "text": f"A new {display} has risen in the wilds!",
                    "color": (255, 120, 80),
                })
            return lair
        return None





