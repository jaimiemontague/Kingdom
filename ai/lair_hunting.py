"""WK170b: natural lair-hunting drive (no bounty, no LLM).

Owner report: "heroes should probably go towards the lairs eventually. Especially
certain hero classes, like rangers and warriors ... depending on the difficulty and
their level, they may have to band up with other heroes to go fight them."

Diagnosis (tmp/wk170b/diagnosis.md): with no player bounty, BasicAI heroes never
touched a lair in 2 seeds x 15 min — the only lair paths were incidental (a
post-shopping solo journey with no readiness check that the castle recall always
interrupted; a daily-life lair candidate that live enemies always out-score).

This module is the BACKGROUND layer of lair pressure. Player levers (attack_lair
bounties, raid_lair quests, quest chains) always outrank it and their heroes are
never poached. Defense outranks it. It is driven from ONE router hook
(``task_router.update_hero`` -> :func:`tick`) plus two read-only seams
(:func:`recall_commitment`, :func:`member_defers_need`).

Design (all sim-time, no wall clock, no global ``random``):

* Timing — desire is ZERO before ``HUNT_RAMP_START_MS`` (2:00 sim) and ramps
  linearly to full at ``HUNT_RAMP_FULL_MS`` (8:00). WK174 owner directive ("heroes
  can have a lair hunting drive after 2:00"; was 8:00 -> 18:00). The very first
  statement of every entry point is the sim-clock gate, so the WK67 300-tick digest
  (5 s) is byte-identical: no read beyond the clock, no mutation, no RNG. Early
  hunts stay defense-first by construction: a threatened base blocks enlisting and
  pauses musters, and before 2:30 (the wk169 150 s opening grace in
  ``task_router``) a committed member answers every castle/home recall (no resist).
* Class affinity — warrior/ranger 1.0, rogue 0.45, wizard 0.35, cleric 0.0
  (clerics follow fights through their own support behavior).
* Readiness — :func:`assess` predicts the damage a party takes while razing a lair:
  the party focus-fires the structure (CombatSystem hits the lair, not the monsters,
  while it is in strike range), so damage = observed defenders' dps x T + the lair's
  spawn stream (dps growing linearly) x T^2/2, plus a mop-up of everything still
  standing when the lair falls. T = lair HP / party dps. The ratio
  ``party HP pool / expected damage`` is the readiness. Difficulty enters through the
  monsters themselves: observed defenders carry their difficulty-scaled stats, and the
  spawn stream is scaled by a difficulty read inferred from live monsters'
  ``attack_power`` vs their base (the AI view carries no difficulty field).
* Banding — an idle/patrolling martial hero rolls initiative at most every 5 s
  (p = 0.12 x affinity x ramp; stateless crc32 roll keyed on seed/hero/time bucket, no
  shared RNG stream). When it fires, the hero picks the best feasible
  discovered lair. Strong enough alone (ratio >= SOLO_RATIO) -> solo hunt. Otherwise
  it calls a MUSTER at a castle-side rally point toward the lair; free martial heroes
  nearby join; the party departs once the ARRIVED members clear READY_RATIO, or at the
  muster timeout with >= 2 arrived and TIMEOUT_RATIO margin; else it disbands. The
  party regroups at a staging point outside the lair, re-assesses, then assaults. A
  live re-assessment aborts the assault when the party is outmatched.
* Discovery — only lairs the kingdom has SEEN (fog) are hunted. When no known lair is
  feasible, a ranger whose roll fires TRACKS the nearest undiscovered lair (walks to a
  scout point inside hero vision): strong enough alone -> it becomes a solo hunt;
  otherwise the lair is reported ("scouted") for a later muster. The late-game probe
  (tmp/wk170b) showed every remaining lair 78-114 tiles out still in fog at 21:00 with
  L9-10 heroes idle — without tracking the drive died after the first nearby lairs.
* Commitment contract — tracking/marching/assaulting members report a ``lair_hunt``
  commitment to the wk161 recall gate, so they resist a generic recall exactly like a
  bounty does (only when far from a non-critical castle, never in the 150 s opening
  grace). A muster near the castle has no commitment: defense first.
* Pacing — at most one hunt at a time (two with 10+ living heroes), a party is at
  most half the living martial heroes (cap 5), a global cooldown between hunts, a
  per-hero cooldown after a hunt, a per-lair cooldown after a failed hunt.

Kill switch for A/B soaks: ``KINGDOM_LAIR_HUNT=0`` (read once at import).
"""

from __future__ import annotations

import math
import os
import zlib
from dataclasses import dataclass, field
from typing import Any

from config import (
    DIFFICULTY as _DIFFICULTY_CFG,
    MONSTER_DAMAGE_SCALE_DENOMINATOR,
    MONSTER_DAMAGE_SCALE_NUMERATOR,
    SKELETON_ARCHER_ATTACK,
    SKELETON_ARCHER_ATTACK_COOLDOWN_MS,
    SKELETON_ARCHER_HP,
    TILE_SIZE,
)
from game.entities.enemy import ENEMY_STATS
from game.entities.hero import HeroState
from game.sim.determinism import get_sim_seed
from game.systems.navigation import best_adjacent_tile

LAIR_HUNT_ENABLED = os.environ.get("KINGDOM_LAIR_HUNT", "1").strip().lower() not in {"0", "false", "off", "no"}

HUNT_TARGET_TYPE = "lair_hunt"
# Phases far from the castle that carry a wk161 recall-gate commitment.
COMMITTED_PHASES = ("track", "march", "assault")
# Classes that can TRACK an undiscovered lair (read the monsters' trail back to it).
TRACKER_CLASSES = frozenset({"ranger"})
TRACK_SCOUT_TILES = 5.0  # scout point this far outside the footprint (hero vision = 7 tiles)

# --- timing (sim-ms on the session clock) -----------------------------------------
# WK174 (owner directive 2026-12-16): drive from 2:00, full at 8:00 (was 8:00 -> 18:00).
HUNT_RAMP_START_MS = 2 * 60_000
HUNT_RAMP_FULL_MS = 8 * 60_000
EVAL_INTERVAL_MS = 5_000
INITIATIVE_P_PER_EVAL = 0.12  # x affinity x ramp; wk170b soak: 0.05 left one seed with zero calls in 25 min
NOT_FREE_RECHECK_MS = 1_000  # an ineligible hero is re-checked at most once per sim-second
GLOBAL_COOLDOWN_MS = 120_000
HERO_COOLDOWN_MS = 240_000
LAIR_FAIL_COOLDOWN_MS = 300_000
MUSTER_TIMEOUT_MS = 60_000
MUSTER_MAX_LIFETIME_MS = 180_000
REGROUP_TIMEOUT_MS = 25_000
MARCH_TIMEOUT_MS = 150_000
ASSAULT_TIMEOUT_MS = 120_000
ASSAULT_REASSESS_MS = 2_000
AWAY_GRACE_MS = 45_000
DIFFICULTY_CACHE_MS = 10_000

# --- class affinity (match the roster in game/entities/hero.py) --------------------
CLASS_AFFINITY = {"warrior": 1.0, "ranger": 1.0, "rogue": 0.45, "wizard": 0.35, "cleric": 0.0}

# --- readiness thresholds (party HP pool / expected damage) ------------------------
READY_RATIO = 2.0
SOLO_RATIO = 3.0
TIMEOUT_RATIO = 1.4
ABORT_RATIO = 0.75

INITIATE_MIN_HP_PCT = 0.85
JOIN_MIN_HP_PCT = 0.70
MEMBER_MIN_HP_PCT = 0.50
DROP_HP_PCT = 0.35
MAX_PARTY = 5
RECRUIT_RADIUS_TILES = 30.0
ARRIVE_TILES = 3.0
MUSTER_OFFSET_TILES = 6.0
STAGING_OFFSET_TILES = 7.0
DEFENDER_RADIUS_TILES = 6.0
ASSAULT_PRESENCE_TILES = 12.0
SKIRMISH_TILES = 2.5
NEED_DEFER_TILES = 10.0
POTION_VALUE = 0.75  # a carried potion counts as 75% of its heal (cooldown/overheal)
POTIONS_COUNTED = 3

# Mean pack per spawn tick, transcribed from game/entities/lair.py spawn_enemies.
_LAIR_PACKS: dict[str, tuple[tuple[str, float], ...]] = {
    "goblin_camp": (("goblin", 2.1),),
    "wolf_den": (("wolf", 2.4),),
    "skeleton_crypt": (("skeleton", 1.4), ("skeleton_archer", 0.6)),
    "spider_nest": (("spider", 3.1),),
    "bandit_camp": (("bandit", 1.8),),
    "graveyard": (("skeleton", 0.5), ("zombie", 0.5)),  # wk178: one undead per rise
}
_ENEMY_COOLDOWN_S_DEFAULT = 1.5
# (hp, attack_power, attack cooldown seconds) per enemy type at NORMAL.
_ENEMY_BASE: dict[str, tuple[float, float, float]] = {
    name: (float(stats.hp), float(stats.attack_power), _ENEMY_COOLDOWN_S_DEFAULT)
    for name, stats in ENEMY_STATS.items()
}
_ENEMY_BASE["skeleton_archer"] = (
    float(SKELETON_ARCHER_HP),
    float(SKELETON_ARCHER_ATTACK),
    float(SKELETON_ARCHER_ATTACK_COOLDOWN_MS) / 1000.0,
)


# ===================================================================================
# Pure scoring (deterministic, side-effect free)
# ===================================================================================

@dataclass(frozen=True)
class DifficultyRead:
    level: str
    hp_mult: float
    dmg_mult: float
    interval_mult: float


DIFFICULTY_NORMAL = DifficultyRead("normal", 1.0, 1.0, 1.0)
DIFFICULTY_EASY = DifficultyRead(
    "easy",
    float(_DIFFICULTY_CFG.easy_enemy_hp_mult),
    float(_DIFFICULTY_CFG.easy_enemy_damage_mult),
    float(_DIFFICULTY_CFG.easy_spawn_interval_mult),
)
DIFFICULTY_HARD = DifficultyRead(
    "hard",
    float(_DIFFICULTY_CFG.hard_enemy_hp_mult),
    float(_DIFFICULTY_CFG.hard_enemy_damage_mult),
    float(_DIFFICULTY_CFG.hard_spawn_interval_mult),
)


@dataclass(frozen=True)
class HuntAssessment:
    party_size: int
    party_dps: float
    pool: float
    time_to_raze_s: float
    expected_damage: float
    ratio: float


def class_affinity(hero: Any) -> float:
    return float(CLASS_AFFINITY.get(str(getattr(hero, "hero_class", "") or "").lower(), 0.0))


def hunt_ramp(now_ms: int) -> float:
    """0 before 2:00, linear to 1 at 8:00 (WK174 owner directive; was 8:00 -> 18:00)."""
    if now_ms < HUNT_RAMP_START_MS:
        return 0.0
    span = max(1, HUNT_RAMP_FULL_MS - HUNT_RAMP_START_MS)
    return min(1.0, float(now_ms - HUNT_RAMP_START_MS) / float(span))


def initiative_roll(hero_id: str, bucket: int) -> float:
    """Seeded, stateless uniform roll in [0, 1) (no shared RNG stream to perturb)."""
    key = f"{int(get_sim_seed())}:wk170b:{hero_id}:{int(bucket)}".encode("utf-8")
    return (zlib.crc32(key) & 0xFFFFFFFF) / 4294967296.0


def _hp_pct(hero: Any) -> float:
    try:
        max_hp = float(getattr(hero, "max_hp", 0) or 0)
        return float(getattr(hero, "hp", 0) or 0) / max_hp if max_hp > 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def hero_combat_stats(hero: Any) -> tuple[float, float, float]:
    """(damage per second, defense, HP pool incl. counted potions)."""
    attack = float(getattr(hero, "attack", 10) or 0)
    cooldown_s = max(0.25, float(getattr(hero, "attack_cooldown_max", 1000) or 1000) / 1000.0)
    defense = float(getattr(hero, "defense", 0) or 0)
    potions = min(POTIONS_COUNTED, max(0, int(getattr(hero, "potions", 0) or 0)))
    heal = float(getattr(hero, "potion_heal_amount", 50) or 50)
    pool = max(0.0, float(getattr(hero, "hp", 0) or 0)) + potions * heal * POTION_VALUE
    return attack / cooldown_s, defense, pool


def monster_hit(attack: float, defense: float) -> float:
    """Damage one monster hit deals a hero (MONSTER_DAMAGE_SCALE, then defense)."""
    scaled = round(float(attack) * MONSTER_DAMAGE_SCALE_NUMERATOR / MONSTER_DAMAGE_SCALE_DENOMINATOR)
    return float(max(1.0, scaled - float(defense)))


def _enemy_type(enemy: Any) -> str:
    et = getattr(enemy, "enemy_type", "")
    return str(getattr(et, "value", et) or "")


def infer_difficulty(enemies: Any) -> DifficultyRead:
    """Read the difficulty off the monsters (attack_power vs base; median)."""
    ratios: list[float] = []
    for enemy in enemies or ():
        if not getattr(enemy, "is_alive", False):
            continue
        if getattr(enemy, "is_boss", False) or getattr(enemy, "is_elite", False):
            continue
        base = _ENEMY_BASE.get(_enemy_type(enemy))
        if base is None or base[1] <= 0:
            continue
        try:
            ratios.append(float(getattr(enemy, "attack_power", base[1])) / base[1])
        except (TypeError, ValueError):
            continue
    if not ratios:
        return DIFFICULTY_NORMAL
    ratios.sort()
    median = ratios[len(ratios) // 2]
    if median <= 0.85:
        return DIFFICULTY_EASY
    if median >= 1.15:
        return DIFFICULTY_HARD
    return DIFFICULTY_NORMAL


def assess(heroes: Any, lair: Any, defenders: Any = (), difficulty: DifficultyRead = DIFFICULTY_NORMAL) -> HuntAssessment:
    """Predicted damage a party takes razing ``lair`` vs the party's HP pool."""
    party = [h for h in (heroes or ()) if h is not None]
    if not party:
        return HuntAssessment(0, 0.0, 0.0, math.inf, math.inf, 0.0)
    dps = 0.0
    pool = 0.0
    defense_sum = 0.0
    for hero in party:
        h_dps, h_def, h_pool = hero_combat_stats(hero)
        dps += h_dps
        pool += h_pool
        defense_sum += h_def
    avg_def = defense_sum / len(party)
    dps = max(0.1, dps)
    lair_hp = max(1.0, float(getattr(lair, "hp", 0) or 0))
    t_raze = lair_hp / dps

    def_dps = 0.0
    def_hp = 0.0
    for enemy in defenders or ():
        base = _ENEMY_BASE.get(_enemy_type(enemy), (40.0, 8.0, _ENEMY_COOLDOWN_S_DEFAULT))
        cooldown_s = max(0.25, float(getattr(enemy, "attack_cooldown_max", base[2] * 1000.0) or base[2] * 1000.0) / 1000.0)
        def_dps += monster_hit(float(getattr(enemy, "attack_power", base[1]) or base[1]), avg_def) / cooldown_s
        def_hp += max(0.0, float(getattr(enemy, "hp", base[0]) or 0))

    interval = max(0.5, float(getattr(lair, "spawn_interval_sec", 7.0) or 7.0) * difficulty.interval_mult)
    pack = _LAIR_PACKS.get(str(getattr(lair, "building_type", "") or ""))
    if pack is None:
        pack = (("goblin", 1.0 + float(getattr(lair, "threat_level", 1) or 1)),)
    pack_dps = 0.0
    pack_hp = 0.0
    for enemy_type, count in pack:
        hp, atk, cooldown_s = _ENEMY_BASE.get(enemy_type, (40.0, 8.0, _ENEMY_COOLDOWN_S_DEFAULT))
        scaled_atk = max(1.0, round(atk * difficulty.dmg_mult))
        pack_dps += count * monster_hit(scaled_atk, avg_def) / cooldown_s
        pack_hp += count * max(1.0, round(hp * difficulty.hp_mult))
    rate = 1.0 / interval
    dps_slope = pack_dps * rate
    damage_assault = def_dps * t_raze + dps_slope * t_raze * t_raze / 2.0
    hp_left = def_hp + pack_hp * rate * t_raze
    dps_left = def_dps + dps_slope * t_raze
    damage_mopup = dps_left * (hp_left / dps) / 2.0
    expected = damage_assault + damage_mopup
    return HuntAssessment(
        party_size=len(party),
        party_dps=round(dps, 3),
        pool=round(pool, 3),
        time_to_raze_s=round(t_raze, 3),
        expected_damage=round(expected, 3),
        ratio=round(pool / max(1.0, expected), 4),
    )


# ===================================================================================
# Hunt state
# ===================================================================================

@dataclass
class Hunt:
    hunt_id: int
    lair: Any
    lair_key: str
    lair_type: str
    lair_name: str
    leader_id: str
    phase: str  # "muster" | "march" | "assault"
    muster_xy: tuple
    staging_xy: tuple
    created_ms: int
    phase_started_ms: int
    muster_deadline_ms: int
    solo: bool = False
    members: dict = field(default_factory=dict)  # hero_id -> hero (join order)
    away_since: dict = field(default_factory=dict)
    regroup_started_ms: int | None = None
    next_reassess_ms: int = 0
    peak_size: int = 0
    ended: bool = False
    outcome: str = ""
    last_ratio: float = 0.0


class _Registry:
    def __init__(self, now_ms: int):
        self.hunts: list[Hunt] = []
        self.next_id = 1
        self.global_ready_ms = 0
        self.hero_ready_ms: dict[str, int] = {}
        self.lair_ready_ms: dict[str, int] = {}
        self.next_eval_ms: dict[str, int] = {}
        self.updated_ms = -1
        self.last_now_ms = int(now_ms)
        self.difficulty = DIFFICULTY_NORMAL
        self.difficulty_ms = -DIFFICULTY_CACHE_MS
        self.history: list[dict] = []
        # Initiative funnel telemetry (plain ints; read by probes/tests only).
        self.stats: dict[str, int] = {}


def _registry(ai: Any, now_ms: int) -> _Registry:
    reg = getattr(ai, "_lair_hunt_registry", None)
    if reg is not None and int(now_ms) + 1 < reg.last_now_ms:
        # Sim clock went backwards (session restart on a persistent controller).
        for hunt in reg.hunts:
            for hero in hunt.members.values():
                if getattr(hero, "_lair_hunt", None) is hunt:
                    hero._lair_hunt = None
        reg = None
    if reg is None:
        reg = _Registry(now_ms)
        ai._lair_hunt_registry = reg
    reg.last_now_ms = int(now_ms)
    return reg


def _hero_id(hero: Any) -> str:
    return str(getattr(hero, "hero_id", "") or getattr(hero, "name", "") or "")


def _lair_key(lair: Any) -> str:
    key = getattr(lair, "entity_id", None)
    if key:
        return str(key)
    return f"{getattr(lair, 'building_type', 'lair')}@{getattr(lair, 'grid_x', 0)},{getattr(lair, 'grid_y', 0)}"


def _lair_name(lair: Any) -> str:
    return str(getattr(lair, "building_type", "lair") or "lair").replace("_", " ").title()


def _xy(entity: Any) -> tuple[float, float]:
    return (
        float(getattr(entity, "center_x", getattr(entity, "x", 0.0)) or 0.0),
        float(getattr(entity, "center_y", getattr(entity, "y", 0.0)) or 0.0),
    )


def _dist_tiles(hero: Any, xy: tuple) -> float:
    return math.hypot(float(hero.x) - float(xy[0]), float(hero.y) - float(xy[1])) / float(TILE_SIZE)


def _same_layer(a: Any, b: Any) -> bool:
    return int(getattr(a, "layer", 0) or 0) == int(getattr(b, "layer", 0) or 0)


def _ttype(target: Any) -> str:
    return str(target.get("type", "") or "") if isinstance(target, dict) else ""


# ===================================================================================
# Read-only seams used by the task router
# ===================================================================================

def recall_commitment(hero: Any) -> dict | None:
    """The wk161 recall-gate commitment of a tracking/marching/assaulting member.

    None outside an active track/march/assault (a muster sits by the castle: defense first).
    Pure read; inert (None) for every hero that never joined a hunt.
    """
    hunt = getattr(hero, "_lair_hunt", None)
    if hunt is None or getattr(hunt, "ended", True) or getattr(hunt, "phase", "") not in COMMITTED_PHASES:
        return None
    return {"kind": HUNT_TARGET_TYPE, "hunt_id": int(hunt.hunt_id), "name": f"the hunt for the {hunt.lair_name}"}


def member_defers_need(hero: Any, anchor: Any) -> bool:
    """A tracking/marching/assaulting member (>= 50% HP) far from ``anchor`` (food stand)
    defers a NEW meal trip — the wk161 chain-assignee rule applied to hunts."""
    if recall_commitment(hero) is None or anchor is None:
        return False
    if _hp_pct(hero) < MEMBER_MIN_HP_PCT:
        return False
    try:
        return _dist_tiles(hero, _xy(anchor)) > NEED_DEFER_TILES
    except (AttributeError, TypeError, ValueError):
        return False


def describe_hunt(hero: Any) -> dict | None:
    """Panel-ready phrase for a party member (not yet wired into the hero panel)."""
    hunt = getattr(hero, "_lair_hunt", None)
    if hunt is None or getattr(hunt, "ended", True):
        return None
    phrase = {
        "muster": f"Mustering to hunt the {hunt.lair_name}",
        "track": f"Tracking monsters back to their {hunt.lair_name}",
        "march": f"Marching on the {hunt.lair_name}",
        "assault": f"Assaulting the {hunt.lair_name}",
    }.get(hunt.phase, f"Hunting the {hunt.lair_name}")
    return {"phrase": phrase, "motive": HUNT_TARGET_TYPE, "phase": hunt.phase, "hunt_id": int(hunt.hunt_id)}


# ===================================================================================
# Router hook
# ===================================================================================

def tick(ai: Any, hero: Any, view: Any, now_ms: int) -> bool:
    """Drive the natural lair hunt for ``hero``. True iff it handled the hero this tick.

    DIGEST RAIL: the sim-clock gate is the first statement — before 2:00 sim nothing
    else is read, nothing is written, no roll is taken.
    """
    if int(now_ms) < HUNT_RAMP_START_MS:
        return False
    if not LAIR_HUNT_ENABLED:
        return False
    now_ms = int(now_ms)
    reg = _registry(ai, now_ms)
    _update_hunts(ai, reg, view, now_ms)
    hunt = getattr(hero, "_lair_hunt", None)
    if hunt is not None:
        if hunt.ended or _hero_id(hero) not in hunt.members:
            hero._lair_hunt = None
            return False
        return _drive_member(ai, reg, hunt, hero, view, now_ms)
    return _maybe_enlist(ai, reg, hero, view, now_ms)


# ===================================================================================
# Eligibility
# ===================================================================================

def _base_threatened(ai: Any, view: Any, hero: Any = None) -> bool:
    defense = getattr(ai, "defense_behavior", None)
    threatened = getattr(defense, "building_threatened", None)
    castle = getattr(view, "castle", None)
    if castle is not None:
        if getattr(castle, "is_under_attack", False):
            return True
        if callable(threatened) and threatened(view, castle, 6):
            return True
    home = getattr(hero, "home_building", None) if hero is not None else None
    if home is not None and callable(threatened) and threatened(view, home, 5):
        return True
    return False


def _castle_critical(view: Any) -> bool:
    castle = getattr(view, "castle", None)
    if castle is None:
        return False
    try:
        return float(getattr(castle, "hp", 1) or 0) / max(1.0, float(getattr(castle, "max_hp", 1) or 1)) < 0.5
    except (TypeError, ValueError):
        return False


def _priority_commitment(hero: Any, view: Any, now_ms: int) -> str:
    """Why ``hero`` belongs to a player lever / survival flow (empty when free)."""
    target = getattr(hero, "target", None)
    ttype = _ttype(target)
    if ttype in ("bounty", "direct_prompt", "quest_offer", "defend_castle", "defend_neutral"):
        return ttype
    if isinstance(target, dict) and any(str(k).startswith(("quest", "bounty", "rescue")) for k in target):
        return "quest_task"
    from ai.behaviors import bounty_pursuit

    if bounty_pursuit.bounty_commitment_active(hero, view, now_ms=now_ms):
        return "bounty"
    from ai.quest_chain_context import assigned_active_chain

    if assigned_active_chain(hero, getattr(view, "quest_chains", ()) or ()) is not None:
        return "chain"
    hid = _hero_id(hero)
    for quest in getattr(view, "quests", ()) or ():  # active quests only (authoritative)
        if str(getattr(quest, "accepted_by", "") or "") == hid and hid:
            return "quest"
    if getattr(hero, "_pending_quest_offer", None):
        return "quest_offer"
    if getattr(hero, "_recall_resume", None):
        return "recall_resume"
    if getattr(hero, "is_captured", False) or getattr(hero, "state", None) == HeroState.CAPTURED:
        return "captured"
    return ""


def _free_for_hunt(ai: Any, reg: _Registry, hero: Any, view: Any, now_ms: int, *, min_hp_pct: float) -> bool:
    """A martial, healthy, uncommitted, idle-or-patrolling hero with a safe base."""
    if getattr(hero, "_personal_plan", None) is not None:
        return False
    if class_affinity(hero) <= 0.0 or not getattr(hero, "is_alive", False):
        return False
    if getattr(hero, "is_inside_building", False) or getattr(hero, "pending_llm_decision", False):
        return False
    state = getattr(hero, "state", None)
    target = getattr(hero, "target", None)
    if state == HeroState.IDLE:
        if target is not None and not isinstance(target, dict):
            return False  # live combat / lair target
    elif state == HeroState.MOVING:
        if _ttype(target) != "patrol":
            return False
    else:
        return False
    if getattr(hero, "_lair_hunt", None) is not None:
        return False
    if now_ms < int(reg.hero_ready_ms.get(_hero_id(hero), 0)):
        return False
    if _hp_pct(hero) < float(min_hp_pct):
        return False
    if getattr(hero, "hunger_urgent", False):
        return False
    should_rest = getattr(hero, "should_go_home_to_rest", None)
    if callable(should_rest):
        try:
            if should_rest():
                return False
        except Exception:
            return False
    if _priority_commitment(hero, view, now_ms):
        return False
    if _base_threatened(ai, view, hero):
        return False
    return True


def _lair_claimed_by_player(view: Any, lair: Any) -> bool:
    """A player lever (attack_lair bounty, raid_lair quest, quest chain) owns ``lair``."""
    key = _lair_key(lair)
    for bounty in getattr(view, "bounties", ()) or ():
        if getattr(bounty, "claimed", False):
            continue
        if str(getattr(bounty, "bounty_type", "") or "") == "attack_lair" and getattr(bounty, "target", None) is lair:
            return True
    for quest in getattr(view, "quests", ()) or ():
        if str(getattr(quest, "quest_type", "") or "") == "raid_lair" and str(getattr(quest, "target", "") or "") == key:
            return True
    for chain in getattr(view, "quest_chains", ()) or ():
        get = chain.get if isinstance(chain, dict) else (lambda k, d=None, _c=chain: getattr(_c, k, d))
        if str(get("status", "") or "").lower() not in ("active", "offered"):
            continue
        if str(get("target_id", "") or "") == key:
            return True
    return False


def _is_discovered(view: Any, lair: Any) -> bool:
    world = getattr(view, "world", None)
    vis = getattr(world, "visibility", None) if world is not None else None
    if vis is None:
        return True
    try:
        from game.world import Visibility

        cx, cy = _xy(lair)
        gx, gy = int(cx // TILE_SIZE), int(cy // TILE_SIZE)
        if not (0 <= gx < int(world.width) and 0 <= gy < int(world.height)):
            return False
        return vis[gy][gx] != Visibility.UNSEEN
    except Exception:
        return True


def _defenders(view: Any, lair: Any) -> list:
    cx, cy = _xy(lair)
    radius = DEFENDER_RADIUS_TILES * TILE_SIZE
    out = []
    for enemy in getattr(view, "enemies", ()) or ():
        if not getattr(enemy, "is_alive", False) or not _same_layer(enemy, lair):
            continue
        if math.hypot(float(enemy.x) - cx, float(enemy.y) - cy) <= radius:
            out.append(enemy)
    return out


def _difficulty(reg: _Registry, view: Any, now_ms: int) -> DifficultyRead:
    if now_ms - reg.difficulty_ms >= DIFFICULTY_CACHE_MS:
        reg.difficulty = infer_difficulty(getattr(view, "enemies", ()))
        reg.difficulty_ms = now_ms
    return reg.difficulty


def _martial_alive(view: Any) -> int:
    return sum(1 for h in getattr(view, "heroes", ()) or () if getattr(h, "is_alive", False) and class_affinity(h) > 0)


def party_cap(view: Any) -> int:
    """At most half the living martial heroes (cap MAX_PARTY): the town keeps living."""
    return max(1, min(MAX_PARTY, (_martial_alive(view) + 1) // 2))


def max_concurrent_hunts(view: Any) -> int:
    alive = sum(1 for h in getattr(view, "heroes", ()) or () if getattr(h, "is_alive", False))
    return 2 if alive >= 10 else 1


# ===================================================================================
# Enlisting: join an open muster, or roll initiative and call a hunt
# ===================================================================================

def _maybe_enlist(ai: Any, reg: _Registry, hero: Any, view: Any, now_ms: int) -> bool:
    if class_affinity(hero) <= 0.0:
        return False
    open_musters = [h for h in reg.hunts if h.phase == "muster" and not h.ended and len(h.members) < party_cap(view)]
    if open_musters:
        if _free_for_hunt(ai, reg, hero, view, now_ms, min_hp_pct=JOIN_MIN_HP_PCT):
            for hunt in open_musters:
                if _dist_tiles(hero, hunt.muster_xy) <= RECRUIT_RADIUS_TILES:
                    _join(ai, hunt, hero, view, now_ms)
                    return True
    if getattr(hero, "state", None) not in (HeroState.IDLE, HeroState.MOVING):
        return False  # (a MOVING hero is only free on a preemptible patrol leg)
    if len([h for h in reg.hunts if not h.ended]) >= max_concurrent_hunts(view):
        return False
    if now_ms < reg.global_ready_ms:
        return False
    hid = _hero_id(hero)
    if now_ms < int(reg.next_eval_ms.get(hid, 0)):
        return False
    if not _free_for_hunt(ai, reg, hero, view, now_ms, min_hp_pct=INITIATE_MIN_HP_PCT):
        _count(reg, "eval_not_free")
        reg.next_eval_ms[hid] = now_ms + NOT_FREE_RECHECK_MS
        return False
    reg.next_eval_ms[hid] = now_ms + EVAL_INTERVAL_MS
    p = INITIATIVE_P_PER_EVAL * class_affinity(hero) * hunt_ramp(now_ms)
    _count(reg, "rolls")
    if initiative_roll(hid, now_ms // EVAL_INTERVAL_MS) >= p:
        return False
    _count(reg, "roll_hits")
    plan = plan_hunt(ai, reg, hero, view, now_ms)
    if plan is None:
        # No KNOWN lair is feasible. A ranger may instead track an undiscovered
        # lair's monsters back to it, so the kingdom learns where it is.
        lair = plan_track(reg, hero, view, now_ms)
        if lair is None:
            _count(reg, "no_plan")
            return False
        _count(reg, "tracks")
        _launch_track(ai, reg, hero, view, now_ms, lair)
        return True
    _count(reg, "launches")
    _launch(ai, reg, hero, view, now_ms, plan)
    return True


def _count(reg: _Registry, key: str) -> None:
    reg.stats[key] = int(reg.stats.get(key, 0)) + 1


def plan_track(reg: _Registry, tracker: Any, view: Any, now_ms: int) -> Any | None:
    """Nearest (to the castle) live, UNDISCOVERED lair a ranger could track, or None."""
    if str(getattr(tracker, "hero_class", "") or "").lower() not in TRACKER_CLASSES:
        return None
    castle = getattr(view, "castle", None)
    anchor = _xy(castle) if castle is not None else (float(tracker.x), float(tracker.y))
    hunted = {h.lair_key for h in reg.hunts if not h.ended}
    best = None
    for lair in getattr(view, "buildings", ()) or ():
        if not getattr(lair, "is_lair", False) or float(getattr(lair, "hp", 0) or 0) <= 0:
            continue
        if not _same_layer(tracker, lair) or _is_discovered(view, lair):
            continue
        key = _lair_key(lair)
        if key in hunted or now_ms < int(reg.lair_ready_ms.get(key, 0)) or _lair_claimed_by_player(view, lair):
            continue
        lx, ly = _xy(lair)
        row = (math.hypot(lx - anchor[0], ly - anchor[1]), key, lair)
        if best is None or row[:2] < best[:2]:
            best = row
    return best[2] if best is not None else None


def plan_hunt(ai: Any, reg: _Registry, leader: Any, view: Any, now_ms: int) -> dict | None:
    """Best feasible discovered lair for ``leader`` (deterministic), or None."""
    castle = getattr(view, "castle", None)
    anchor = _xy(castle) if castle is not None else (float(leader.x), float(leader.y))
    diff = _difficulty(reg, view, now_ms)
    hunted = {h.lair_key for h in reg.hunts if not h.ended}
    recruits = [
        h for h in getattr(view, "heroes", ()) or ()
        if h is not leader
        and _free_for_hunt(ai, reg, h, view, now_ms, min_hp_pct=JOIN_MIN_HP_PCT)
        and _dist_tiles(h, anchor) <= RECRUIT_RADIUS_TILES
    ]
    def _strength(h: Any) -> float:
        h_dps, _h_def, h_pool = hero_combat_stats(h)
        # A slight preference for trusted companions when choosing recruits.
        # The subsequent survival assessment uses the real combat numbers.
        ties = getattr(getattr(leader, "life", None), "ties", {})
        return h_dps * h_pool * (1 + 0.02 * ties.get(_hero_id(h), 0))

    recruits.sort(key=lambda h: (-_strength(h), _hero_id(h)))
    cap = party_cap(view)
    best = None
    for lair in getattr(view, "buildings", ()) or ():
        if not getattr(lair, "is_lair", False) or float(getattr(lair, "hp", 0) or 0) <= 0:
            continue
        if not _same_layer(leader, lair):
            continue
        key = _lair_key(lair)
        if key in hunted or now_ms < int(reg.lair_ready_ms.get(key, 0)):
            continue
        if not _is_discovered(view, lair) or _lair_claimed_by_player(view, lair):
            continue
        defenders = _defenders(view, lair)
        solo = assess([leader], lair, defenders, diff)
        if solo.ratio >= SOLO_RATIO:
            party, verdict, is_solo = [leader], solo, True
        else:
            party = [leader]
            verdict = solo
            for recruit in recruits:
                if len(party) >= cap:
                    break
                party.append(recruit)
                verdict = assess(party, lair, defenders, diff)
                if verdict.ratio >= READY_RATIO:
                    break
            if verdict.ratio < READY_RATIO or len(party) < 2:
                continue
            is_solo = False
        dist = _dist_tiles(leader, _xy(lair))
        score = min(verdict.ratio, 4.0) / (1.0 + dist / 40.0)
        row = (score, key, lair, party, verdict, is_solo)
        # Highest score wins; ties break on the stable lair key (deterministic).
        if best is None or (-row[0], row[1]) < (-best[0], best[1]):
            best = row
    if best is None:
        return None
    score, key, lair, party, verdict, is_solo = best
    return {
        "lair": lair,
        "lair_key": key,
        "solo": bool(is_solo),
        "projected_party": [_hero_id(h) for h in party],
        "assessment": verdict,
        "difficulty": diff.level,
        "score": round(float(score), 4),
    }


# ===================================================================================
# Rally geometry
# ===================================================================================

def _snap_legal(view: Any, point: tuple) -> tuple:
    world = getattr(view, "world", None)
    if world is None or not hasattr(world, "is_walkable"):
        return (float(point[0]), float(point[1]))
    try:
        from game.sim.placement import is_legal_tile
        from game.systems.pathfinding import blocked_tiles_for

        blocked = blocked_tiles_for(getattr(view, "buildings", ()) or ())
        gx0, gy0 = int(point[0] // TILE_SIZE), int(point[1] // TILE_SIZE)
        for radius in range(0, 5):
            ring = sorted(
                {(gx0 + dx, gy0 + dy) for dx in range(-radius, radius + 1) for dy in range(-radius, radius + 1)
                 if max(abs(dx), abs(dy)) == radius},
                key=lambda t: ((t[0] - gx0) ** 2 + (t[1] - gy0) ** 2, t[1], t[0]),
            )
            for tile in ring:
                if is_legal_tile(world, blocked, tile):
                    return (tile[0] * TILE_SIZE + TILE_SIZE / 2.0, tile[1] * TILE_SIZE + TILE_SIZE / 2.0)
    except Exception:
        pass
    return (float(point[0]), float(point[1]))


def _offset_point(origin: tuple, toward: tuple, tiles: float) -> tuple:
    dx = float(toward[0]) - float(origin[0])
    dy = float(toward[1]) - float(origin[1])
    norm = math.hypot(dx, dy) or 1.0
    return (float(origin[0]) + dx / norm * tiles * TILE_SIZE, float(origin[1]) + dy / norm * tiles * TILE_SIZE)


def _half_extent_tiles(building: Any) -> float:
    size = getattr(building, "size", (2, 2)) or (2, 2)
    try:
        return max(float(size[0]), float(size[1])) / 2.0
    except (TypeError, ValueError, IndexError):
        return 1.0


def _rally_points(view: Any, leader: Any, lair: Any) -> tuple[tuple, tuple]:
    lair_xy = _xy(lair)
    castle = getattr(view, "castle", None)
    if castle is not None:
        castle_xy = _xy(castle)
        muster = _offset_point(castle_xy, lair_xy, _half_extent_tiles(castle) + MUSTER_OFFSET_TILES)
    else:
        castle_xy = (float(leader.x), float(leader.y))
        muster = castle_xy
    staging = _offset_point(lair_xy, castle_xy, _half_extent_tiles(lair) + STAGING_OFFSET_TILES)
    return _snap_legal(view, muster), _snap_legal(view, staging)


# ===================================================================================
# Lifecycle
# ===================================================================================

def _emit(view: Any, payload: dict) -> None:
    sink = getattr(view, "commands", None)
    sim = getattr(sink, "_sim", None)
    bus = getattr(sim, "event_bus", None) if sim is not None else None
    if bus is not None:
        bus.emit(payload)


def _bark(view: Any, hero: Any, now_ms: int, *, phrase: str, bark: str, reason: str) -> None:
    try:
        from ai.behaviors import daily_life

        daily_life.announce_commitment(view, hero, now_ms=now_ms, motive=HUNT_TARGET_TYPE,
                                       phrase=phrase, bark=bark, reason=reason)
    except Exception:
        pass


def _hunt_event(view: Any, hunt: Hunt, phase: str, now_ms: int, **extra: Any) -> None:
    lx, ly = _xy(hunt.lair)
    payload = {
        "type": "lair_hunt",
        "phase": phase,
        "hunt_id": int(hunt.hunt_id),
        "lair_id": hunt.lair_key,
        "lair_type": hunt.lair_type,
        "leader_id": hunt.leader_id,
        "solo": bool(hunt.solo),
        "members": [str(getattr(h, "name", "") or "") for h in hunt.members.values()],
        "member_ids": list(hunt.members.keys()),
        "party_size": len(hunt.members),
        "x": lx,
        "y": ly,
        "time_ms": int(now_ms),
    }
    payload.update(extra)
    _emit(view, payload)


def _record(ai: Any, hero: Any, action: str, reason: str, hunt: Hunt, now_ms: int, **summary: Any) -> None:
    recorder = getattr(ai, "record_decision", None)
    if not callable(recorder):
        return
    inputs = {"hunt_id": int(hunt.hunt_id), "lair": hunt.lair_key, "phase": hunt.phase}
    inputs.update(summary)
    recorder(hero, action=action, reason=reason, intent="attacking_lair", inputs_summary=inputs,
             source="system", now_ms=int(now_ms))


def _set_leg(hero: Any, hunt: Hunt, leg: str, xy: tuple) -> None:
    hero.target = {"type": HUNT_TARGET_TYPE, "hunt_id": int(hunt.hunt_id), "leg": leg, "lair_type": hunt.lair_type}
    hero.set_target_position(float(xy[0]), float(xy[1]))
    hero.state = HeroState.MOVING


def _strike_reach_px(hero: Any) -> float:
    """CombatSystem hits a targeted lair within attack_range + 1 tile of its center;
    keep a small margin so a planted hero is reliably inside it."""
    return float(getattr(hero, "attack_range", TILE_SIZE * 1.5) or TILE_SIZE * 1.5) + TILE_SIZE * 0.9


def _in_strike_reach(hero: Any, lair: Any) -> bool:
    lx, ly = _xy(lair)
    return hero.distance_to(lx, ly) <= _strike_reach_px(hero)


def _assault_tile(hero: Any, lair: Any, view: Any) -> tuple[int, int] | None:
    """Nearest walkable perimeter tile from which ``hero`` can actually strike ``lair``.

    ``navigation.best_adjacent_tile`` may return a CORNER of a 3x3 footprint, which
    sits 2.83 tiles from the center — outside melee strike reach (1.5 + 1 tiles):
    the probe soak pinned a solo warrior on such a corner for 100 s. Face tiles only
    when needed; deterministic tie-break on tile coords.
    """
    world = getattr(view, "world", None)
    gx, gy = getattr(lair, "grid_x", None), getattr(lair, "grid_y", None)
    size = getattr(lair, "size", None)
    if world is None or gx is None or gy is None or not size or not hasattr(world, "is_walkable"):
        return None
    try:
        from game.systems.pathfinding import blocked_tiles_for

        blocked = blocked_tiles_for(getattr(view, "buildings", ()) or ())
    except Exception:
        blocked = set()
    w, h = int(size[0]), int(size[1])
    lx, ly = _xy(lair)
    reach = _strike_reach_px(hero) - TILE_SIZE * 0.1
    best = None
    for tx in range(int(gx) - 1, int(gx) + w + 1):
        for ty in range(int(gy) - 1, int(gy) + h + 1):
            if int(gx) <= tx < int(gx) + w and int(gy) <= ty < int(gy) + h:
                continue  # inside the footprint
            if (tx, ty) in blocked or not (0 <= tx < int(world.width) and 0 <= ty < int(world.height)):
                continue
            if not world.is_walkable(tx, ty):
                continue
            cx, cy = tx * TILE_SIZE + TILE_SIZE / 2.0, ty * TILE_SIZE + TILE_SIZE / 2.0
            if math.hypot(cx - lx, cy - ly) > reach:
                continue
            key = (hero.distance_to(cx, cy), ty, tx)
            if best is None or key < best:
                best = key
    return (best[2], best[1]) if best is not None else None


def _point_at_lair(hero: Any, hunt: Hunt, view: Any) -> None:
    lair = hunt.lair
    goal = _xy(lair)
    tile = _assault_tile(hero, lair, view)
    if tile is None and getattr(view, "world", None) is not None:
        tile = best_adjacent_tile(getattr(view, "world"), list(getattr(view, "buildings", ()) or ()), lair, hero.x, hero.y)
    if tile:
        goal = (tile[0] * TILE_SIZE + TILE_SIZE / 2.0, tile[1] * TILE_SIZE + TILE_SIZE / 2.0)
    hero.target = lair
    hero.set_target_position(goal[0], goal[1])
    hero.state = HeroState.MOVING


def _plant_at_lair(hero: Any, hunt: Hunt) -> None:
    """In strike reach: stand and hit the lair (CombatSystem strikes a targeted lair
    in any state). Holding IDLE avoids the movement/arrival flapping of a melee hero
    whose range never reaches the footprint center; potions are drunk here because
    the planted hero skips handle_fighting."""
    hero.target = hunt.lair
    hero.target_position = None
    hero.state = HeroState.IDLE
    if _hp_pct(hero) < 0.6 and int(getattr(hero, "potions", 0) or 0) > 0:
        use = getattr(hero, "use_potion", None)
        if callable(use):
            use()


def _launch(ai: Any, reg: _Registry, leader: Any, view: Any, now_ms: int, plan: dict) -> Hunt:
    lair = plan["lair"]
    muster, staging = _rally_points(view, leader, lair)
    hunt = Hunt(
        hunt_id=reg.next_id,
        lair=lair,
        lair_key=plan["lair_key"],
        lair_type=str(getattr(lair, "building_type", "lair") or "lair"),
        lair_name=_lair_name(lair),
        leader_id=_hero_id(leader),
        phase="march" if plan["solo"] else "muster",
        muster_xy=muster,
        staging_xy=staging,
        created_ms=now_ms,
        phase_started_ms=now_ms,
        muster_deadline_ms=now_ms + MUSTER_TIMEOUT_MS,
        solo=bool(plan["solo"]),
    )
    reg.next_id += 1
    reg.hunts.append(hunt)
    hunt.members[_hero_id(leader)] = leader
    hunt.peak_size = 1
    leader._lair_hunt = hunt
    verdict: HuntAssessment = plan["assessment"]
    hunt.last_ratio = float(verdict.ratio)
    if hunt.solo:
        _set_leg(leader, hunt, "march", staging)
        bark = f"The {hunt.lair_name} is mine!"
        phrase = f"Setting out alone to raze the {hunt.lair_name}"
    else:
        _set_leg(leader, hunt, "muster", muster)
        bark = f"Who's with me? To the {hunt.lair_name}!"
        phrase = f"Rallying a party to hunt the {hunt.lair_name}"
    _record(ai, leader, "lair_hunt_call", phrase, hunt, now_ms, solo=hunt.solo,
            projected_ratio=verdict.ratio, projected_party=len(plan["projected_party"]))
    _hunt_event(view, hunt, "called", now_ms, projected_party=plan["projected_party"],
                projected_ratio=verdict.ratio, expected_damage=verdict.expected_damage,
                party_pool=verdict.pool, difficulty=plan["difficulty"],
                leader_level=int(getattr(leader, "level", 1) or 1),
                leader_class=str(getattr(leader, "hero_class", "") or ""))
    _bark(view, leader, now_ms, phrase=phrase, bark=bark, reason="lair_hunt_call")
    return hunt


def _launch_track(ai: Any, reg: _Registry, tracker: Any, view: Any, now_ms: int, lair: Any) -> Hunt:
    """Solo TRACK leg: walk to a scout point inside hero vision of the hidden lair."""
    castle = getattr(view, "castle", None)
    castle_xy = _xy(castle) if castle is not None else (float(tracker.x), float(tracker.y))
    scout = _snap_legal(view, _offset_point(_xy(lair), castle_xy, _half_extent_tiles(lair) + TRACK_SCOUT_TILES))
    hunt = Hunt(
        hunt_id=reg.next_id,
        lair=lair,
        lair_key=_lair_key(lair),
        lair_type=str(getattr(lair, "building_type", "lair") or "lair"),
        lair_name=_lair_name(lair),
        leader_id=_hero_id(tracker),
        phase="track",
        muster_xy=scout,
        staging_xy=scout,
        created_ms=now_ms,
        phase_started_ms=now_ms,
        muster_deadline_ms=now_ms,
        solo=True,
    )
    reg.next_id += 1
    reg.hunts.append(hunt)
    hunt.members[_hero_id(tracker)] = tracker
    hunt.peak_size = 1
    tracker._lair_hunt = hunt
    _set_leg(tracker, hunt, "track", scout)
    phrase = "Tracking monster sign into the wilds"
    _record(ai, tracker, "lair_hunt_track", phrase, hunt, now_ms)
    _hunt_event(view, hunt, "tracking", now_ms, leader_level=int(getattr(tracker, "level", 1) or 1),
                leader_class=str(getattr(tracker, "hero_class", "") or ""))
    _bark(view, tracker, now_ms, phrase=phrase, bark="These tracks lead somewhere...", reason="lair_hunt_track")
    return hunt


def _update_track(ai: Any, reg: _Registry, hunt: Hunt, view: Any, now_ms: int) -> None:
    if now_ms - hunt.phase_started_ms > MARCH_TIMEOUT_MS:
        _finish(ai, reg, hunt, view, now_ms, "aborted_track_timeout")
        return
    tracker = next(iter(hunt.members.values()))
    if not _is_discovered(view, hunt.lair) and _dist_tiles(tracker, hunt.staging_xy) > ARRIVE_TILES:
        return
    verdict = assess(list(hunt.members.values()), hunt.lair, _defenders(view, hunt.lair), _difficulty(reg, view, now_ms))
    hunt.last_ratio = float(verdict.ratio)
    _hunt_event(view, hunt, "tracked", now_ms, ratio=verdict.ratio, expected_damage=verdict.expected_damage,
                party_pool=verdict.pool)
    if verdict.ratio < SOLO_RATIO or _lair_claimed_by_player(view, hunt.lair):
        _finish(ai, reg, hunt, view, now_ms, "scouted")
        return
    # Strong enough alone: the scouting trip becomes a solo hunt.
    _muster, staging = _rally_points(view, tracker, hunt.lair)
    hunt.staging_xy = staging
    hunt.phase = "march"
    hunt.phase_started_ms = now_ms
    hunt.regroup_started_ms = None
    if getattr(tracker, "state", None) in (HeroState.IDLE, HeroState.MOVING) and not getattr(tracker, "is_inside_building", False):
        _set_leg(tracker, hunt, "march", staging)
    _bark(view, tracker, now_ms, phrase=f"Found the {hunt.lair_name}", bark=f"There's the {hunt.lair_name}!",
          reason="lair_hunt_tracked")


def _join(ai: Any, hunt: Hunt, hero: Any, view: Any, now_ms: int) -> None:
    hunt.members[_hero_id(hero)] = hero
    hunt.peak_size = max(hunt.peak_size, len(hunt.members))
    hero._lair_hunt = hunt
    _set_leg(hero, hunt, "muster", hunt.muster_xy)
    _record(ai, hero, "lair_hunt_join", f"Joining the hunt for the {hunt.lair_name}", hunt, now_ms)
    _hunt_event(view, hunt, "joined", now_ms, hero_id=_hero_id(hero),
                hero_class=str(getattr(hero, "hero_class", "") or ""),
                hero_level=int(getattr(hero, "level", 1) or 1))
    _bark(view, hero, now_ms, phrase=f"Joining the hunt for the {hunt.lair_name}",
          bark="Count me in!", reason="lair_hunt_join")


def _release_member(hero: Any, hunt: Hunt) -> None:
    if getattr(hero, "_lair_hunt", None) is hunt:
        hero._lair_hunt = None
    target = getattr(hero, "target", None)
    on_leg = _ttype(target) == HUNT_TARGET_TYPE and target.get("hunt_id") == hunt.hunt_id
    on_lair = target is hunt.lair
    if (on_leg or on_lair) and getattr(hero, "state", None) in (HeroState.IDLE, HeroState.MOVING, HeroState.FIGHTING):
        hero.target = None
        hero.target_position = None
        hero.state = HeroState.IDLE


def _drop(ai: Any, reg: _Registry, hunt: Hunt, hero: Any, view: Any, now_ms: int, reason: str) -> None:
    hid = _hero_id(hero)
    hunt.members.pop(hid, None)
    hunt.away_since.pop(hid, None)
    _release_member(hero, hunt)
    reg.hero_ready_ms[hid] = now_ms + HERO_COOLDOWN_MS // 2
    _hunt_event(view, hunt, "member_left", now_ms, hero_id=hid, reason=reason)


def _finish(ai: Any, reg: _Registry, hunt: Hunt, view: Any, now_ms: int, outcome: str) -> None:
    if hunt.ended:
        return
    hunt.ended = True
    hunt.outcome = outcome
    members = list(hunt.members.values())
    for hero in members:
        _release_member(hero, hunt)
        reg.hero_ready_ms[_hero_id(hero)] = now_ms + HERO_COOLDOWN_MS
    reg.global_ready_ms = max(reg.global_ready_ms, now_ms + GLOBAL_COOLDOWN_MS)
    if outcome not in ("cleared", "scouted"):
        reg.lair_ready_ms[hunt.lair_key] = now_ms + LAIR_FAIL_COOLDOWN_MS
    if hunt in reg.hunts:
        reg.hunts.remove(hunt)
    summary = {
        "hunt_id": int(hunt.hunt_id),
        "lair_id": hunt.lair_key,
        "lair_type": hunt.lair_type,
        "outcome": outcome,
        "solo": bool(hunt.solo),
        "party_size_end": len(members),
        "peak_size": int(hunt.peak_size),
        "started_ms": int(hunt.created_ms),
        "ended_ms": int(now_ms),
    }
    reg.history.append(summary)
    del reg.history[:-64]
    _hunt_event(view, hunt, "ended", now_ms, outcome=outcome, peak_size=int(hunt.peak_size),
                party_size_end=len(members), duration_ms=int(now_ms - hunt.created_ms))
    speaker = next(iter(members), None)
    if speaker is not None:
        if outcome == "cleared":
            _bark(view, speaker, now_ms, phrase=f"The {hunt.lair_name} is razed!",
                  bark=f"The {hunt.lair_name} is no more!", reason="lair_hunt_cleared")
        elif outcome == "scouted":
            _bark(view, speaker, now_ms, phrase=f"Found the {hunt.lair_name}; heading back for help",
                  bark=f"A {hunt.lair_name}! Too many for one blade.", reason="lair_hunt_scouted")
        elif outcome.startswith("aborted"):
            _bark(view, speaker, now_ms, phrase=f"Falling back from the {hunt.lair_name}",
                  bark="Fall back! Too many of them!", reason=f"lair_hunt_{outcome}")
    for hero in members:
        _record(ai, hero, "lair_hunt_end", f"Hunt for the {hunt.lair_name}: {outcome}", hunt, now_ms,
                outcome=outcome)


# ===================================================================================
# Per-tick hunt update (memoized once per sim-ms)
# ===================================================================================

def _member_on_task(hunt: Hunt, hero: Any) -> bool:
    target = getattr(hero, "target", None)
    if _ttype(target) == HUNT_TARGET_TYPE and target.get("hunt_id") == hunt.hunt_id:
        return True
    if target is hunt.lair:
        return True
    state = getattr(hero, "state", None)
    if state == HeroState.IDLE and (target is None or isinstance(target, dict)) and not getattr(hero, "is_inside_building", False):
        return True  # re-pointed by _drive_member on its next tick
    if target is not None and not isinstance(target, dict) and hasattr(target, "enemy_type") and getattr(target, "is_alive", False):
        anchor = {"muster": hunt.muster_xy, "track": hunt.staging_xy, "march": hunt.staging_xy}.get(
            hunt.phase, _xy(hunt.lair))
        return _dist_tiles(hero, anchor) <= 15.0 or _dist_tiles(hero, _xy(hunt.lair)) <= 15.0
    return False


def _update_hunts(ai: Any, reg: _Registry, view: Any, now_ms: int) -> None:
    if reg.updated_ms == now_ms:
        return
    dt = (now_ms - reg.updated_ms) if reg.updated_ms >= 0 else 0
    reg.updated_ms = now_ms
    if not reg.hunts:
        return
    threatened = _base_threatened(ai, view)
    critical = threatened and _castle_critical(view)
    live_heroes = getattr(view, "heroes", ()) or ()
    for hunt in list(reg.hunts):
        lair = hunt.lair
        if float(getattr(lair, "hp", 0) or 0) <= 0:
            _finish(ai, reg, hunt, view, now_ms, "cleared")
            continue
        if critical:
            _finish(ai, reg, hunt, view, now_ms, "recalled_castle_critical")
            continue
        for hid, hero in list(hunt.members.items()):
            reason = ""
            if not getattr(hero, "is_alive", False):
                reason = "fell"
            elif not any(h is hero for h in live_heroes):
                reason = "gone"
            elif _hp_pct(hero) < DROP_HP_PCT:
                reason = "wounded"
            else:
                commitment = _priority_commitment(hero, view, now_ms)
                if commitment and commitment not in ("defend_castle", "defend_neutral", "recall_resume"):
                    reason = f"called_away:{commitment}"
            if not reason:
                if _member_on_task(hunt, hero):
                    hunt.away_since.pop(hid, None)
                elif not (threatened and hunt.phase == "muster"):
                    since = hunt.away_since.setdefault(hid, now_ms)
                    if now_ms - since > AWAY_GRACE_MS:
                        reason = "drifted"
            if reason:
                _drop(ai, reg, hunt, hero, view, now_ms, reason)
        if not hunt.members:
            _finish(ai, reg, hunt, view, now_ms, "routed" if hunt.phase == "assault" else "disbanded_empty")
            continue
        if hunt.phase == "muster":
            _update_muster(ai, reg, hunt, view, now_ms, dt, threatened)
        elif hunt.phase == "track":
            _update_track(ai, reg, hunt, view, now_ms)
        elif hunt.phase == "march":
            _update_march(ai, reg, hunt, view, now_ms)
        elif hunt.phase == "assault":
            _update_assault(ai, reg, hunt, view, now_ms)


def _arrived(hunt: Hunt, xy: tuple) -> list:
    return [h for h in hunt.members.values() if _dist_tiles(h, xy) <= ARRIVE_TILES]


def _update_muster(ai: Any, reg: _Registry, hunt: Hunt, view: Any, now_ms: int, dt: int, threatened: bool) -> None:
    if _lair_claimed_by_player(view, hunt.lair):
        _finish(ai, reg, hunt, view, now_ms, "yielded_to_player")
        return
    if now_ms - hunt.created_ms > MUSTER_MAX_LIFETIME_MS:
        _finish(ai, reg, hunt, view, now_ms, "disbanded_stale")
        return
    if threatened:
        hunt.muster_deadline_ms += int(dt)  # paused: the kingdom comes first
        return
    arrived = _arrived(hunt, hunt.muster_xy)
    if not arrived:
        if now_ms >= hunt.muster_deadline_ms:
            _finish(ai, reg, hunt, view, now_ms, "disbanded_undermanned")
        return
    diff = _difficulty(reg, view, now_ms)
    verdict = assess(arrived, hunt.lair, _defenders(view, hunt.lair), diff)
    hunt.last_ratio = float(verdict.ratio)
    ready = (len(arrived) >= 2 and verdict.ratio >= READY_RATIO) or verdict.ratio >= SOLO_RATIO
    if ready:
        _depart(ai, hunt, view, now_ms, verdict, "ready")
        return
    if now_ms >= hunt.muster_deadline_ms:
        if len(arrived) >= 2 and verdict.ratio >= TIMEOUT_RATIO:
            _depart(ai, hunt, view, now_ms, verdict, "timeout_margin")
        else:
            _finish(ai, reg, hunt, view, now_ms, "disbanded_undermanned")


def _depart(ai: Any, hunt: Hunt, view: Any, now_ms: int, verdict: HuntAssessment, why: str) -> None:
    hunt.phase = "march"
    hunt.phase_started_ms = now_ms
    hunt.regroup_started_ms = None
    for hero in hunt.members.values():
        if getattr(hero, "state", None) in (HeroState.IDLE, HeroState.MOVING) and not getattr(hero, "is_inside_building", False):
            _set_leg(hero, hunt, "march", hunt.staging_xy)
    leader = hunt.members.get(hunt.leader_id) or next(iter(hunt.members.values()))
    _record(ai, leader, "lair_hunt_depart", f"Marching on the {hunt.lair_name}", hunt, now_ms,
            ratio=verdict.ratio, why=why)
    _hunt_event(view, hunt, "departed", now_ms, ratio=verdict.ratio, expected_damage=verdict.expected_damage,
                party_pool=verdict.pool, why=why)
    _bark(view, leader, now_ms, phrase=f"Marching on the {hunt.lair_name}",
          bark=f"Forward! To the {hunt.lair_name}!", reason="lair_hunt_depart")


def _update_march(ai: Any, reg: _Registry, hunt: Hunt, view: Any, now_ms: int) -> None:
    if now_ms - hunt.phase_started_ms > MARCH_TIMEOUT_MS:
        _finish(ai, reg, hunt, view, now_ms, "aborted_march_timeout")
        return
    arrived = _arrived(hunt, hunt.staging_xy)
    if not arrived:
        return
    if hunt.regroup_started_ms is None:
        hunt.regroup_started_ms = now_ms
    everyone = len(arrived) == len(hunt.members)
    if not everyone and now_ms - hunt.regroup_started_ms < REGROUP_TIMEOUT_MS:
        return
    verdict = assess(arrived, hunt.lair, _defenders(view, hunt.lair), _difficulty(reg, view, now_ms))
    hunt.last_ratio = float(verdict.ratio)
    if verdict.ratio < ABORT_RATIO:
        _finish(ai, reg, hunt, view, now_ms, "aborted_outmatched_at_staging")
        return
    hunt.phase = "assault"
    hunt.phase_started_ms = now_ms
    hunt.next_reassess_ms = now_ms + ASSAULT_REASSESS_MS
    for hero in hunt.members.values():
        if getattr(hero, "state", None) in (HeroState.IDLE, HeroState.MOVING) and not getattr(hero, "is_inside_building", False):
            _point_at_lair(hero, hunt, view)
    leader = hunt.members.get(hunt.leader_id) or next(iter(hunt.members.values()))
    _record(ai, leader, "lair_hunt_assault", f"Assaulting the {hunt.lair_name}", hunt, now_ms, ratio=verdict.ratio)
    _hunt_event(view, hunt, "assault", now_ms, ratio=verdict.ratio, arrived=len(arrived),
                expected_damage=verdict.expected_damage, party_pool=verdict.pool)
    _bark(view, leader, now_ms, phrase=f"Assaulting the {hunt.lair_name}", bark="Charge!",
          reason="lair_hunt_assault")


def _update_assault(ai: Any, reg: _Registry, hunt: Hunt, view: Any, now_ms: int) -> None:
    if now_ms - hunt.phase_started_ms > ASSAULT_TIMEOUT_MS:
        _finish(ai, reg, hunt, view, now_ms, "aborted_assault_timeout")
        return
    if now_ms < hunt.next_reassess_ms:
        return
    hunt.next_reassess_ms = now_ms + ASSAULT_REASSESS_MS
    lair_xy = _xy(hunt.lair)
    present = [h for h in hunt.members.values() if _dist_tiles(h, lair_xy) <= ASSAULT_PRESENCE_TILES]
    if not present:
        return
    verdict = assess(present, hunt.lair, _defenders(view, hunt.lair), _difficulty(reg, view, now_ms))
    hunt.last_ratio = float(verdict.ratio)
    hp_frac = float(getattr(hunt.lair, "hp", 0) or 0) / max(1.0, float(getattr(hunt.lair, "max_hp", 1) or 1))
    if verdict.ratio < ABORT_RATIO and hp_frac > 0.25:
        _finish(ai, reg, hunt, view, now_ms, "aborted_outmatched")


# ===================================================================================
# Driving one member
# ===================================================================================

def _skirmish(hero: Any, view: Any, now_ms: int) -> bool:
    """Fight through a monster that closes in on the way (party travel is not blind)."""
    best = None
    best_d = SKIRMISH_TILES * TILE_SIZE
    for enemy in getattr(view, "enemies", ()) or ():
        if getattr(enemy, "enemy_type", None) is None or not getattr(enemy, "is_alive", False):
            continue
        if not _same_layer(hero, enemy):
            continue
        d = hero.distance_to(enemy.x, enemy.y)
        if d <= best_d:
            best, best_d = enemy, d
    if best is None:
        return False
    from ai.behaviors.defense import engage

    in_range = best_d <= float(getattr(hero, "attack_range", TILE_SIZE * 1.5) or TILE_SIZE * 1.5)
    engage(hero, best, now_ms, set_fighting=in_range, set_position=not in_range)
    if not in_range:
        hero.state = HeroState.MOVING
    return True


def _take_player_bounty(ai: Any, reg: _Registry, hunt: Hunt, hero: Any, view: Any, now_ms: int) -> bool:
    """Player levers outrank the natural drive: an idle mustering member still gets
    the normal bounty pick (the one handle_idle would run). Taking one leaves the party."""
    if not (getattr(view, "bounties", None) or ()):
        return False
    behavior = getattr(ai, "bounty_behavior", None)
    take = getattr(behavior, "maybe_take_bounty", None)
    if not callable(take) or not hasattr(ai, "bounty_pick_cooldown_ms"):
        return False
    if not take(ai, hero, view):
        return False
    hid = _hero_id(hero)
    hunt.members.pop(hid, None)
    hunt.away_since.pop(hid, None)
    if getattr(hero, "_lair_hunt", None) is hunt:
        hero._lair_hunt = None
    _hunt_event(view, hunt, "member_left", now_ms, hero_id=hid, reason="called_away:bounty")
    return True


def _drive_member(ai: Any, reg: _Registry, hunt: Hunt, hero: Any, view: Any, now_ms: int) -> bool:
    if getattr(hero, "is_inside_building", False):
        return False
    state = getattr(hero, "state", None)
    if state not in (HeroState.IDLE, HeroState.MOVING):
        return False  # combat / retreat / rest / shopping own the hero right now
    target = getattr(hero, "target", None)
    on_leg = _ttype(target) == HUNT_TARGET_TYPE and target.get("hunt_id") == hunt.hunt_id
    if hunt.phase == "muster":
        should_rest = getattr(hero, "should_go_home_to_rest", None)
        if state == HeroState.IDLE and callable(should_rest) and should_rest():
            _drop(ai, reg, hunt, hero, view, now_ms, "needs_rest")
            return False
    elif _hp_pct(hero) < MEMBER_MIN_HP_PCT:
        _drop(ai, reg, hunt, hero, view, now_ms, "wounded")
        return False
    if hunt.phase == "assault":
        if target is hunt.lair or target is None or isinstance(target, dict):
            if _in_strike_reach(hero, hunt.lair):
                _plant_at_lair(hero, hunt)
                return True
            if state == HeroState.IDLE:
                _point_at_lair(hero, hunt, view)
                return True
        return False  # walking in, or a live enemy: movement / combat own the hero
    if state == HeroState.MOVING:
        if on_leg and _skirmish(hero, view, now_ms):
            return True
        return False
    # IDLE member: hold or (re)issue the current leg.
    if target is not None and not isinstance(target, dict):
        if getattr(target, "is_alive", False):
            return False  # a live combat target: the combat path owns it
    if _skirmish(hero, view, now_ms):
        return True
    if hunt.phase == "muster" and _take_player_bounty(ai, reg, hunt, hero, view, now_ms):
        return True
    leg_xy = hunt.muster_xy if hunt.phase == "muster" else hunt.staging_xy
    if _dist_tiles(hero, leg_xy) <= ARRIVE_TILES:
        if not on_leg:
            hero.target = {"type": HUNT_TARGET_TYPE, "hunt_id": int(hunt.hunt_id), "leg": hunt.phase,
                           "lair_type": hunt.lair_type}
        hero.target_position = None
        return True  # hold at the rally point
    _set_leg(hero, hunt, hunt.phase, leg_xy)
    return True
