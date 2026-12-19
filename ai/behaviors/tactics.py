"""WK174: the regroup reflex -- heroes stop charging hopeless fights alone.

Owner directive (live play 2026-12-16, LLM heroes on): "heroes too dumb, shouldnt
be attacking the entire goblin party 1v10, should instead flee until more heroes
are around".

Before this module the only disengage was health-based (RETREATING / the
LOW_HEALTH_COMBAT moment): every engage site (idle 5-tile engage, castle / home /
neutral / warrior-economic defence, ambient self-defence, the LLM ``fight``
answer) charged whatever it saw, and ``handle_fighting`` chased the target until
one side died. A level-1 hero met a goblin war party of 8 alone and died.

This is a REFLEX below strategic decisions. It never chooses what a hero wants to
do; it only refuses to let a hero START or STAY in a fight it is predicted to lose
badly while alone, and walks it to help instead.

Odds model (pure, deterministic, side-effect free -- :func:`assess_hero`):

* Threat -- live, same-layer monsters within ``THREAT_RADIUS_TILES`` of the hero,
  plus any monster targeting the hero within ``THREAT_TARGETING_TILES``.
* Team -- the hero plus the allied heroes able to fight (outdoors, not retreating /
  resting / fleeing) who will actually be in THIS fight: within
  ``SUPPORT_RADIUS_TILES`` of any monster of the pack, converging on it (targeting
  one of its monsters within ``CONVERGE_TILES``), or beside the hero and within
  ``ALLY_REACH_TILES`` of the pack (a friend at the hero's back but far from the
  pack does not follow a charge). Static defences add their arrow damage when the
  pack stands inside their range (guardhouses).
* Fight estimate -- team dps (each hero's attack vs the monsters' defense over its
  attack cooldown) and pool (HP + up to 3 potions at 75%, the lair-hunt pool) vs
  each monster's real hit on the team (``outgoing_attack_damage`` - defense over
  its cooldown). Focus fire in random kill order gives the expected damage the
  team takes: sum_i w_i * dps_i * (hp_i + (H - hp_i) / 2) / team_dps (Lanchester:
  grows with the SQUARE of the pack). A monster busy with a building / another
  unit only joins when hit, so it weighs ``BUSY_WEIGHT``. ratio = pool / damage.
  A level-9 hero vs five spiders scores ~30; a level-1 hero vs eight goblins ~0.04.
* Hysteresis -- a NEW fight needs ``ENGAGE_RATIO`` (0.8); an ongoing fight is
  abandoned only below ``HOPELESS_RATIO`` (0.6) and not inside its first
  ``MIN_ENGAGE_MS`` unless it collapses below ``COLLAPSE_RATIO`` (a fight rejoined
  from a regroup: ``MIN_REJOIN_MS`` / ``REJOIN_COLLAPSE_RATIO``). A regroup lasts
  at least ``MIN_REGROUP_MS`` (unless allies are already fighting that threat) and
  at most ``MAX_REGROUP_MS``; it turns back into a fight at ``REENGAGE_RATIO``
  (1.2) once the threat is close.
* Rally -- while the Castle is in danger, the Castle. Otherwise the nearest allied
  group (``GROUP_RADIUS_TILES``) whose strength, joined with the hero, reaches
  ``REENGAGE_RATIO`` against the threat (and is not past the threat); otherwise
  the nearest guardhouse / the Castle.
* Last stand -- no regroup within ``LAST_STAND_CASTLE_TILES`` of a threatened
  Castle (``LAST_STAND_SIEGE_TILES`` while it is being hit or below half HP; a
  regrouping hero reaching that radius is handed to the router's castle tier),
  when the hero already stands at its fallback rally (nowhere better), when faster
  monsters are already on it and running to help would cost more than
  ``CORNERED_POOL_FRAC`` of its pool, or when a monster is on top of it at the
  rally. The town is still defended; only the lone charge disappears.

Integration: ONE router hook (``task_router.update_hero`` -> :func:`tick`) placed
before every engage tier, plus read-only/LLM seams (:func:`redirect_fight`,
:func:`start_regroup_from_decision`, :func:`defer_decision_while_regrouping`,
:func:`context_odds`). Members of an active lair hunt are governed by
``ai.lair_hunting`` and are never touched here.

DIGEST RAIL: the first statement of :func:`tick` is a sim-clock gate
(``REGROUP_START_MS`` = 10 s), so the WK67 300-tick (5 s) digest scenario is
byte-identical: nothing else is read, written or rolled before it. No RNG at all;
sim-time only.

Kill switch for A/B soaks: ``KINGDOM_HERO_REGROUP=0`` (read once at import).
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Any

from config import TILE_SIZE
from game.entities.hero import HeroState
from game.sim.timebase import now_ms as sim_now_ms

REGROUP_ENABLED = os.environ.get("KINGDOM_HERO_REGROUP", "1").strip().lower() not in {"0", "false", "off", "no"}

TARGET_TYPE = "regroup"
INTENT = "regrouping"

# --- timing (sim-ms) ----------------------------------------------------------------
REGROUP_START_MS = 10_000          # digest rail; no war party / warband exists this early
ASSESS_INTERVAL_MS = 250           # re-assessment cadence while engaged / regrouping
REPLAN_MS = 1_000                  # rally re-choice cadence while falling back
ENGAGEMENT_GAP_MS = 2_000          # a new target within this gap continues the same fight
MIN_ENGAGE_MS = 1_500              # an ongoing fight is kept at least this long ...
MIN_REJOIN_MS = 5_000              # ... a fight REJOINED from a regroup longer (rout-cascade damper)
MIN_REGROUP_MS = 3_000             # ... and a regroup lasts at least this long
MAX_REGROUP_MS = 45_000            # never flee/hold longer than this (no kiting forever)

# --- geometry (tiles) -----------------------------------------------------------------
THREAT_RADIUS_TILES = 6.0
THREAT_TARGETING_TILES = 10.0
SUPPORT_RADIUS_TILES = 6.0
CONVERGE_TILES = 12.0       # allies already targeting that pack count from this far
ALLY_REACH_TILES = 8.0      # an ally beside the hero counts only this close to the pack
GROUP_RADIUS_TILES = 5.0
RALLY_MAX_TILES = 45.0
ARRIVE_TILES = 2.5
REENGAGE_TILES = 7.0
FORGET_TILES = 12.0
LAST_STAND_CASTLE_TILES = 10.0     # Castle threatened (a monster within 6 tiles of it)
LAST_STAND_SIEGE_TILES = 20.0      # Castle actually under attack / below half HP
CASTLE_THREAT_TILES = 6
CORNERED_TILES = 2.5
UNSAFE_PATH_TILES = 3.5

# --- odds thresholds (team pool / expected damage) -------------------------------------
ENGAGE_RATIO = 0.8        # a NEW fight may start at or above this
REENGAGE_RATIO = 1.2      # a regroup turns back into a fight at or above this (rally target too)
HOPELESS_RATIO = 0.6      # an ongoing fight is abandoned below this
COLLAPSE_RATIO = 0.55     # ... even inside its minimum commitment below this
REJOIN_COLLAPSE_RATIO = 0.35  # ... and a rejoined fight only below this
EVEN_RATIO = 1.0          # LLM-facing verdict boundary ("outmatched" below, "even" above)
FAVORABLE_RATIO = 2.0
BUSY_WEIGHT = 0.7          # a monster busy elsewhere joins once hit (a hit pulls it)
CASTLE_CRITICAL_HP_PCT = 0.5
FAST_CHASER_SPEED_MULT = 1.05
CORNERED_POOL_FRAC = 0.5   # fleeing faster chasers to help must not cost more than this of the pool
POTION_HP_PCT = 0.5
POTION_VALUE = 0.75
POTIONS_COUNTED = 3
GUARDHOUSE_ARROWS_PER_VOLLEY = 2   # mirrors config.GUARDHOUSE_ARROWS_PER_SHOT (read lazily below)

_ALLY_EXCLUDED_STATES = frozenset({"RETREATING", "RESTING", "DEAD", "CAPTURED", "SHOPPING"})
_ENGAGED_STATES = (HeroState.IDLE, HeroState.MOVING, HeroState.FIGHTING)
# LLM/fallback actions that still apply while a hero is regrouping (survival only).
_PASS_THROUGH_ACTIONS = frozenset({"retreat", "retreat_to_heal", "use_potion", "fight"})


# ===================================================================================
# Small readers
# ===================================================================================

def _xy(entity: Any) -> tuple[float, float]:
    return (
        float(getattr(entity, "center_x", getattr(entity, "x", 0.0)) or 0.0),
        float(getattr(entity, "center_y", getattr(entity, "y", 0.0)) or 0.0),
    )


def _dist(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(float(ax) - float(bx), float(ay) - float(by))


def _layer(entity: Any) -> int:
    try:
        return int(getattr(entity, "layer", 0) or 0)
    except (TypeError, ValueError):
        return 0


def _state_name(hero: Any) -> str:
    state = getattr(hero, "state", None)
    return str(getattr(state, "name", state) or "")


def _hero_id(hero: Any) -> str:
    return str(getattr(hero, "hero_id", "") or getattr(hero, "name", "") or "")


def _is_live_enemy(target: Any) -> bool:
    return (
        target is not None
        and not isinstance(target, dict)
        and getattr(target, "enemy_type", None) is not None
        and bool(getattr(target, "is_alive", False))
        and not hasattr(target, "building_type")
    )


def _hp_pct(entity: Any) -> float:
    try:
        max_hp = float(getattr(entity, "max_hp", 0) or 0)
        return float(getattr(entity, "hp", 0) or 0) / max_hp if max_hp > 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def _enemy_label(enemies: Any) -> str:
    counts: dict[str, int] = {}
    for enemy in enemies or ():
        et = getattr(enemy, "enemy_type", "")
        et = str(getattr(et, "value", et) or "monster").replace("_", " ")
        counts[et] = counts.get(et, 0) + 1
    if not counts:
        return "monsters"
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    if len(counts) > 1:
        return "monsters"
    return top if top.endswith("s") else f"{top}s"


def _in_regroup(hero: Any) -> bool:
    ep = getattr(hero, "_regroup", None)
    return ep is not None and not getattr(ep, "ended", True)


def is_regrouping(hero: Any) -> bool:
    """Public read: True while ``hero`` is falling back / holding at a rally."""
    return _in_regroup(hero)


def _hunt_member(hero: Any) -> bool:
    hunt = getattr(hero, "_lair_hunt", None)
    return hunt is not None and not getattr(hunt, "ended", True)


def _eligible_ally(ally: Any, hero: Any) -> bool:
    """An allied hero able to stand in a fight right now."""
    if ally is hero or not getattr(ally, "is_alive", False):
        return False
    if getattr(ally, "is_inside_building", False) or getattr(ally, "is_captured", False):
        return False
    if _layer(ally) != _layer(hero):
        return False
    if _state_name(ally) in _ALLY_EXCLUDED_STATES:
        return False
    ep = getattr(ally, "_regroup", None)
    if ep is not None and not getattr(ep, "ended", True) and getattr(ep, "phase", "") == "move":
        return False  # falling back itself: not standing anywhere yet
    return True


# ===================================================================================
# Pure odds model
# ===================================================================================

@dataclass(frozen=True)
class Odds:
    ratio: float
    verdict: str
    threat_n: int
    engaged_n: int
    allies_n: int
    team_dps: float
    team_pool: float
    expected_damage: float
    tower_dps: float
    threat_xy: tuple | None
    nearest_threat_tiles: float


CLEAR = Odds(math.inf, "clear", 0, 0, 0, 0.0, 0.0, 0.0, 0.0, None, math.inf)


def verdict_for(ratio: float) -> str:
    if ratio == math.inf:
        return "clear"
    if ratio >= FAVORABLE_RATIO:
        return "favorable"
    if ratio >= EVEN_RATIO:
        return "even"
    if ratio >= HOPELESS_RATIO:
        return "outmatched"
    return "hopeless"


def hero_pool(hero: Any) -> float:
    potions = min(POTIONS_COUNTED, max(0, int(getattr(hero, "potions", 0) or 0)))
    heal = float(getattr(hero, "potion_heal_amount", 50) or 50)
    return max(0.0, float(getattr(hero, "hp", 0) or 0)) + potions * heal * POTION_VALUE


def hero_dps(hero: Any, enemy_defense: float = 0.0) -> float:
    attack = float(getattr(hero, "attack", 10) or 0)
    cooldown_s = max(0.25, float(getattr(hero, "attack_cooldown_max", 1000) or 1000) / 1000.0)
    return max(1.0, attack - float(enemy_defense)) / cooldown_s


def enemy_hit(enemy: Any) -> float:
    """Final raw hit one monster swing deals (before the target's defense)."""
    dmg = getattr(enemy, "outgoing_attack_damage", None)
    if dmg is None:
        from ai.lair_hunting import monster_hit

        return monster_hit(float(getattr(enemy, "attack_power", 5) or 5), 0.0)
    try:
        return float(dmg)
    except (TypeError, ValueError):
        return 5.0


def enemy_dps(enemy: Any, defense: float) -> float:
    cooldown_s = max(0.25, float(getattr(enemy, "attack_cooldown_max", 1500) or 1500) / 1000.0)
    return max(1.0, enemy_hit(enemy) - float(defense)) / cooldown_s


def tower_dps_at(buildings: Any, xy: tuple, layer: int = 0, enemy_defense: float = 0.0) -> float:
    """Arrow dps of static defences whose range covers ``xy`` (guardhouses)."""
    total = 0.0
    for b in buildings or ():
        dmg = getattr(b, "arrow_damage", None)
        if dmg is None:
            continue
        if float(getattr(b, "hp", 0) or 0) <= 0 or getattr(b, "is_constructed", True) is False:
            continue
        if _layer(b) != int(layer):
            continue
        rng = float(getattr(b, "attack_range", 0.0) or 0.0)
        bx, by = _xy(b)
        if rng <= 0 or _dist(bx, by, xy[0], xy[1]) > rng:
            continue
        try:
            from config import GUARDHOUSE_ARROWS_PER_SHOT as arrows
        except Exception:  # pragma: no cover - config always has it
            arrows = GUARDHOUSE_ARROWS_PER_VOLLEY
        cooldown = max(0.25, float(getattr(b, "arrow_cooldown_sec", 2.0) or 2.0))
        total += max(1.0, float(dmg) - float(enemy_defense)) * int(arrows) / cooldown
    return total


def fight_ratio(team: Any, enemies: Any, *, weights: Any = None, tower_dps: float = 0.0) -> tuple[float, float, float, float]:
    """(ratio, expected_damage, team_dps, team_pool) for ``team`` fighting ``enemies``."""
    team = [h for h in (team or ()) if h is not None]
    enemies = [e for e in (enemies or ()) if e is not None]
    if not enemies:
        return math.inf, 0.0, 0.0, sum(hero_pool(h) for h in team)
    if not team:
        return 0.0, math.inf, 0.0, 0.0
    if weights is None:
        weights = [1.0] * len(enemies)
    edef = sum(float(getattr(e, "defense", 0) or 0) for e in enemies) / len(enemies)
    tdef = sum(float(getattr(h, "defense", 0) or 0) for h in team) / len(team)
    dps = sum(hero_dps(h, edef) for h in team) + max(0.0, float(tower_dps))
    pool = sum(hero_pool(h) for h in team)
    hps = [max(1.0, float(getattr(e, "hp", 1) or 1)) for e in enemies]
    total_hp = sum(hps)
    damage = 0.0
    for enemy, hp, w in zip(enemies, hps, weights):
        damage += float(w) * enemy_dps(enemy, tdef) * (hp + (total_hp - hp) / 2.0)
    damage /= max(0.1, dps)
    return pool / max(1.0, damage), damage, dps, pool


def threat_set(hero: Any, enemies: Any) -> list:
    """Monsters this hero is facing: near it, or hunting it from a little further out."""
    hx, hy = float(hero.x), float(hero.y)
    near = THREAT_RADIUS_TILES * TILE_SIZE
    far = THREAT_TARGETING_TILES * TILE_SIZE
    layer = _layer(hero)
    out = []
    for enemy in enemies or ():
        if not _is_live_enemy(enemy) or _layer(enemy) != layer:
            continue
        d = _dist(hx, hy, enemy.x, enemy.y)
        if d <= near or (d <= far and getattr(enemy, "target", None) is hero):
            out.append(enemy)
    return out


def _centroid(enemies: Any) -> tuple[float, float] | None:
    enemies = list(enemies or ())
    if not enemies:
        return None
    return (sum(float(e.x) for e in enemies) / len(enemies), sum(float(e.y) for e in enemies) / len(enemies))


def _weights(enemies: Any, team: Any) -> list[float]:
    members = {id(h) for h in team}
    out = []
    for enemy in enemies:
        tgt = getattr(enemy, "target", None)
        out.append(1.0 if tgt is None or id(tgt) in members else BUSY_WEIGHT)
    return out


def assess_team(hero: Any, team: Any, threats: Any, buildings: Any = ()) -> Odds:
    """Odds of an explicit ``team`` (hero first) against ``threats``."""
    threats = list(threats or ())
    if not threats:
        return CLEAR
    team = list(team)
    cxy = _centroid(threats)
    edef = sum(float(getattr(e, "defense", 0) or 0) for e in threats) / len(threats)
    towers = tower_dps_at(buildings, cxy, _layer(hero), edef) if cxy is not None else 0.0
    weights = _weights(threats, team)
    ratio, damage, dps, pool = fight_ratio(team, threats, weights=weights, tower_dps=towers)
    hx, hy = float(hero.x), float(hero.y)
    nearest = min(_dist(hx, hy, e.x, e.y) for e in threats) / float(TILE_SIZE)
    engaged = sum(1 for w in weights if w >= 1.0)
    return Odds(
        ratio=round(ratio, 4) if ratio != math.inf else ratio,
        verdict=verdict_for(ratio),
        threat_n=len(threats),
        engaged_n=engaged,
        allies_n=max(0, len(team) - 1),
        team_dps=round(dps, 3),
        team_pool=round(pool, 3),
        expected_damage=round(damage, 3),
        tower_dps=round(towers, 3),
        threat_xy=cxy,
        nearest_threat_tiles=round(nearest, 2),
    )


def support_team(hero: Any, heroes: Any, threat_xy: tuple | None, threats: Any = ()) -> list:
    """The hero plus the allies who will actually be in this fight.

    An ally counts when it stands within ``SUPPORT_RADIUS_TILES`` of any monster of
    the pack (it is in the fight or will be drawn in), when it is converging on the
    pack (targeting one of its monsters within ``CONVERGE_TILES``), or when it is
    beside the hero (``SUPPORT_RADIUS_TILES``) AND within ``ALLY_REACH_TILES`` of
    the pack. A friend standing at the hero's back but far from the pack does NOT
    count: the hero would charge away from it (the regroup -> rejoin -> charge ->
    collapse thrash the soak showed).
    """
    hx, hy = float(hero.x), float(hero.y)
    radius = SUPPORT_RADIUS_TILES * TILE_SIZE
    reach = ALLY_REACH_TILES * TILE_SIZE
    converge = CONVERGE_TILES * TILE_SIZE
    pack = list(threats or ())
    if not pack and threat_xy is not None:
        pack_xy = [threat_xy]
    else:
        pack_xy = [(float(e.x), float(e.y)) for e in pack]
    pack_ids = {id(e) for e in pack}
    team = [hero]
    for ally in heroes or ():
        if not _eligible_ally(ally, hero):
            continue
        if not pack_xy:
            if _dist(hx, hy, ally.x, ally.y) <= radius:
                team.append(ally)
            continue
        d_pack = min(_dist(px, py, ally.x, ally.y) for px, py in pack_xy)
        if d_pack <= radius:
            team.append(ally)
        elif d_pack <= reach and _dist(hx, hy, ally.x, ally.y) <= radius:
            team.append(ally)
        elif d_pack <= converge and id(getattr(ally, "target", None)) in pack_ids:
            team.append(ally)
    return team


def assess_hero(hero: Any, heroes: Any, enemies: Any, buildings: Any = (), *, threats: Any = None) -> Odds:
    """Deterministic local odds for ``hero`` (pure read; see module docstring)."""
    threats = threat_set(hero, enemies) if threats is None else list(threats)
    if not threats:
        return CLEAR
    team = support_team(hero, heroes, _centroid(threats), threats)
    return assess_team(hero, team, threats, buildings)


def context_odds(hero: Any, game_state: dict) -> dict:
    """LLM-context facts (JSON-friendly) for ``hero``'s current odds."""
    try:
        odds = assess_hero(
            hero,
            game_state.get("heroes", []) or [],
            game_state.get("enemies", []) or [],
            game_state.get("buildings", []) or [],
        )
    except Exception:
        return {"verdict": "unknown", "ratio": None, "enemies_in_fight": 0, "allies_in_fight": 0}
    return {
        "verdict": odds.verdict,
        "ratio": None if odds.ratio == math.inf else round(float(odds.ratio), 2),
        "enemies_in_fight": int(odds.threat_n),
        "enemies_on_me": int(odds.engaged_n),
        "allies_in_fight": int(odds.allies_n),
    }


# ===================================================================================
# Episode state + telemetry registry
# ===================================================================================

@dataclass
class Engagement:
    since_ms: int
    last_seen_ms: int
    next_assess_ms: int
    fresh: bool = True
    from_regroup: bool = False


@dataclass
class RegroupEpisode:
    episode_id: int
    hero_id: str
    started_ms: int
    threats: list
    threat_n: int
    ratio_start: float
    rally_kind: str
    rally_name: str
    rally_ref: Any
    rally_xy: tuple
    phase: str = "move"  # "move" | "hold"
    next_assess_ms: int = 0
    next_replan_ms: int = 0
    ended: bool = False
    end_reason: str = ""
    ended_ms: int = 0
    task: dict = field(default_factory=dict)


class _Registry:
    def __init__(self, now_ms: int) -> None:
        self.next_id = 1
        self.active: dict[str, tuple[Any, RegroupEpisode]] = {}
        self.history: list[dict] = []
        self.switches: list[tuple[int, str, str]] = []  # (ms, hero_id, "regroup"|"reengage")
        self.stats: dict[str, int] = {}
        self.swept_ms = -1
        self.last_now_ms = int(now_ms)


def _registry(ai: Any, now_ms: int) -> _Registry:
    reg = getattr(ai, "_regroup_registry", None)
    if reg is not None and int(now_ms) + 1 < reg.last_now_ms:
        for hero, ep in reg.active.values():  # sim clock went backwards: session restart
            if getattr(hero, "_regroup", None) is ep:
                hero._regroup = None
        reg = None
    if reg is None:
        reg = _Registry(now_ms)
        ai._regroup_registry = reg
    reg.last_now_ms = int(now_ms)
    return reg


def _count(reg: _Registry, key: str) -> None:
    reg.stats[key] = int(reg.stats.get(key, 0)) + 1


def _sweep_dead(reg: _Registry, now_ms: int) -> None:
    """Close episodes whose hero died (BasicAI never ticks dead heroes)."""
    if reg.swept_ms == now_ms or not reg.active:
        reg.swept_ms = now_ms
        return
    reg.swept_ms = now_ms
    for hid, (hero, ep) in list(reg.active.items()):
        if not getattr(hero, "is_alive", False):
            _close(reg, hero, ep, now_ms, "died_fleeing")


def _close(reg: _Registry, hero: Any, ep: RegroupEpisode, now_ms: int, reason: str, **extra: Any) -> None:
    if ep.ended:
        return
    ep.ended = True
    ep.end_reason = reason
    ep.ended_ms = int(now_ms)
    reg.active.pop(ep.hero_id, None)
    if getattr(hero, "_regroup", None) is ep:
        hero._regroup = None
    row = {
        "episode_id": ep.episode_id,
        "hero_id": ep.hero_id,
        "hero_class": str(getattr(hero, "hero_class", "") or ""),
        "hero_level": int(getattr(hero, "level", 1) or 1),
        "start_ms": int(ep.started_ms),
        "end_ms": int(now_ms),
        "duration_ms": int(now_ms - ep.started_ms),
        "end_reason": reason,
        "rally_kind": ep.rally_kind,
        "threat_n": int(ep.threat_n),
        "ratio_start": float(ep.ratio_start),
    }
    row.update(extra)
    reg.history.append(row)
    del reg.history[:-4000]
    _count(reg, f"end:{reason}")


# ===================================================================================
# Rally choice + situation rules
# ===================================================================================

def _castle_danger(ai: Any, view: Any, castle: Any) -> str:
    """"siege" (being hit / below half HP), "threatened" (monster within 6 tiles), or ""."""
    if castle is None or float(getattr(castle, "hp", 0) or 0) <= 0:
        return ""
    if getattr(castle, "is_under_attack", False) or _hp_pct(castle) < CASTLE_CRITICAL_HP_PCT:
        return "siege"
    defense = getattr(ai, "defense_behavior", None)
    threatened = getattr(defense, "building_threatened", None)
    if callable(threatened):
        try:
            return "threatened" if threatened(view, castle, CASTLE_THREAT_TILES) else ""
        except Exception:
            return ""
    return ""


def _castle_last_stand(ai: Any, hero: Any, view: Any) -> bool:
    """The Castle needs every blade near it: no regroup inside its last-stand radius."""
    castle = getattr(view, "castle", None)
    danger = _castle_danger(ai, view, castle)
    if not danger:
        return False
    radius = LAST_STAND_SIEGE_TILES if danger == "siege" else LAST_STAND_CASTLE_TILES
    cx, cy = _xy(castle)
    return _dist(hero.x, hero.y, cx, cy) <= radius * TILE_SIZE


def _behind_threat(hero: Any, point: tuple, threat_xy: tuple | None) -> bool:
    """The rally lies past the threat: the straight walk to it crosses the pack.

    Only a pack AHEAD of the hero on that walk counts (projection strictly inside
    the segment); a pack behind the hero -- the usual case when falling back --
    never disqualifies a rally.
    """
    if threat_xy is None:
        return False
    hx, hy = float(hero.x), float(hero.y)
    dx, dy = float(point[0]) - hx, float(point[1]) - hy
    seg2 = dx * dx + dy * dy
    if seg2 <= 1e-9:
        return False
    t = ((float(threat_xy[0]) - hx) * dx + (float(threat_xy[1]) - hy) * dy) / seg2
    if t <= 0.0 or t >= 1.0:
        return False
    return _dist(threat_xy[0], threat_xy[1], hx + t * dx, hy + t * dy) <= UNSAFE_PATH_TILES * TILE_SIZE


def _building_name(building: Any) -> str:
    bt = getattr(building, "building_type", "")
    bt = str(getattr(bt, "value", bt) or "building")
    return "the " + bt.replace("_", " ").title()


def _building_point(hero: Any, view: Any, building: Any) -> tuple:
    world = getattr(view, "world", None)
    if world is not None:
        try:
            from game.systems.navigation import best_adjacent_tile

            adj = best_adjacent_tile(world, list(getattr(view, "buildings", ()) or ()), building, hero.x, hero.y)
            if adj:
                return (adj[0] * TILE_SIZE + TILE_SIZE / 2.0, adj[1] * TILE_SIZE + TILE_SIZE / 2.0)
        except Exception:
            pass
    return _xy(building)


@dataclass(frozen=True)
class Rally:
    kind: str  # "allies" | "castle" | "guardhouse"
    name: str
    ref: Any
    xy: tuple
    ratio: float


def choose_rally(hero: Any, view: Any, threats: Any, ai: Any = None) -> Rally | None:
    """Nearest allied group that makes the odds acceptable, else nearest defended building.

    While the Castle is in danger, the rally IS the Castle: that is where the
    kingdom's fight is (and every hero inside its radius makes a last stand).
    """
    threats = list(threats or ())
    threat_xy = _centroid(threats)
    hx, hy = float(hero.x), float(hero.y)
    heroes = list(getattr(view, "heroes", ()) or ())
    buildings = list(getattr(view, "buildings", ()) or ())
    castle = getattr(view, "castle", None)
    if castle is not None and _layer(castle) == _layer(hero) and _castle_danger(ai, view, castle):
        return Rally("castle", _building_name(castle), castle, _building_point(hero, view, castle), 0.0)
    allies = [a for a in heroes if _eligible_ally(a, hero)]
    allies.sort(key=lambda a: (_dist(hx, hy, a.x, a.y), _hero_id(a)))
    max_d = RALLY_MAX_TILES * TILE_SIZE
    group_r = GROUP_RADIUS_TILES * TILE_SIZE
    threat_r = THREAT_RADIUS_TILES * TILE_SIZE
    for anchor in allies:
        if _dist(hx, hy, anchor.x, anchor.y) > max_d:
            break
        if threat_xy is not None and _dist(anchor.x, anchor.y, *threat_xy) <= threat_r:
            continue  # inside the pack already (and the hero is still outmatched with them)
        if _behind_threat(hero, (float(anchor.x), float(anchor.y)), threat_xy):
            continue
        group = [a for a in allies if _dist(anchor.x, anchor.y, a.x, a.y) <= group_r]
        team = [hero] + group
        edef = sum(float(getattr(e, "defense", 0) or 0) for e in threats) / max(1, len(threats))
        towers = tower_dps_at(buildings, (float(anchor.x), float(anchor.y)), _layer(hero), edef)
        ratio, _dmg, _dps, _pool = fight_ratio(team, threats, weights=_weights(threats, team), tower_dps=towers)
        if ratio >= REENGAGE_RATIO:
            name = str(getattr(anchor, "name", "") or "allies")
            if len(group) > 1:
                name = f"{name}'s group"
            return Rally("allies", name, anchor, (float(anchor.x), float(anchor.y)), round(ratio, 4))
    # Fallback: the nearest defended building (guardhouse arrows / the Castle).
    best = None
    layer = _layer(hero)
    for b in buildings:
        if float(getattr(b, "hp", 0) or 0) <= 0 or _layer(b) != layer:
            continue
        bt = getattr(b, "building_type", "")
        bt = str(getattr(bt, "value", bt) or "")
        is_castle = bt == "castle"
        if not is_castle and getattr(b, "arrow_damage", None) is None:
            continue
        if not is_castle and getattr(b, "is_constructed", True) is False:
            continue
        bx, by = _xy(b)
        behind = _behind_threat(hero, (bx, by), threat_xy)
        key = (1 if behind else 0, _dist(hx, hy, bx, by), bt, bx, by)
        if best is None or key < best[0]:
            best = (key, b, "castle" if is_castle else "guardhouse")
    if best is None:
        return None
    building, kind = best[1], best[2]
    return Rally(kind, _building_name(building), building, _building_point(hero, view, building), 0.0)


def _fast_chasers(hero: Any, threats: Any) -> list:
    """Monsters on this hero that it cannot outrun."""
    hspeed = float(getattr(hero, "speed", 120.0) or 120.0)
    reach = CORNERED_TILES * TILE_SIZE
    out = []
    for enemy in threats or ():
        if getattr(enemy, "target", None) is not hero:
            continue
        if _dist(hero.x, hero.y, enemy.x, enemy.y) > reach:
            continue
        if float(getattr(enemy, "speed", 0.0) or 0.0) >= hspeed * FAST_CHASER_SPEED_MULT:
            out.append(enemy)
    return out


def _cornered(hero: Any, threats: Any, rally: Rally) -> bool:
    """Faster monsters are already on it and running to help would cost too much.

    Fast chasers keep hitting a fleeing hero that never hits back; the run to the
    rally is worth it only while that bill (their dps on this hero x travel time)
    stays under ``CORNERED_POOL_FRAC`` of its pool. Otherwise: stand and fight.
    """
    chasers = _fast_chasers(hero, threats)
    if not chasers:
        return False
    hspeed = max(1.0, float(getattr(hero, "speed", 120.0) or 120.0))
    travel_s = _dist(hero.x, hero.y, rally.xy[0], rally.xy[1]) / hspeed
    defense = float(getattr(hero, "defense", 0) or 0)
    bill = sum(enemy_dps(e, defense) for e in chasers) * travel_s
    return bill >= CORNERED_POOL_FRAC * max(1.0, hero_pool(hero))


def _on_top(hero: Any, threats: Any) -> bool:
    reach = CORNERED_TILES * TILE_SIZE
    return any(
        getattr(e, "target", None) is hero and _dist(hero.x, hero.y, e.x, e.y) <= reach for e in threats or ()
    )


# ===================================================================================
# Actions
# ===================================================================================

def _record(ai: Any, hero: Any, action: str, reason: str, *, intent: str, source: str = "system", **summary: Any) -> None:
    recorder = getattr(ai, "record_decision", None)
    if callable(recorder):
        try:
            recorder(hero, action=action, reason=reason, intent=intent, inputs_summary=dict(summary), source=source)
        except Exception:
            pass


def _bark(view: Any, hero: Any, now_ms: int, *, phrase: str, bark: str, reason: str) -> None:
    try:
        from ai.behaviors import daily_life

        daily_life.announce_commitment(view, hero, now_ms=now_ms, motive=TARGET_TYPE, phrase=phrase, bark=bark,
                                       reason=reason)
    except Exception:
        pass


def _engage_nearest(ai: Any, hero: Any, threats: Any, now_ms: int) -> bool:
    live = [e for e in threats or () if _is_live_enemy(e) and _layer(e) == _layer(hero)]
    if not live:
        return False
    enemy = min(live, key=lambda e: (_dist(hero.x, hero.y, e.x, e.y), str(getattr(e, "entity_id", ""))))
    from ai.behaviors.defense import engage

    in_range = _dist(hero.x, hero.y, enemy.x, enemy.y) <= float(getattr(hero, "attack_range", TILE_SIZE * 1.5))
    engage(hero, enemy, now_ms, set_fighting=in_range, set_position=not in_range)
    if not in_range:
        hero.state = HeroState.MOVING
    return True


def _set_task(hero: Any, ep: RegroupEpisode) -> None:
    ep.task = {
        "type": TARGET_TYPE,
        "episode": int(ep.episode_id),
        "rally": ep.rally_kind,
        "rally_name": ep.rally_name,
        "threat_n": int(ep.threat_n),
        "threat_label": ep.task.get("threat_label", "monsters") if ep.task else "monsters",
    }
    hero.target = ep.task


def _point_at_rally(hero: Any, ep: RegroupEpisode) -> None:
    tp = getattr(hero, "target_position", None)
    if tp is not None and _dist(tp[0], tp[1], ep.rally_xy[0], ep.rally_xy[1]) <= TILE_SIZE * 0.75:
        if hero.state != HeroState.MOVING:
            hero.state = HeroState.MOVING
        return
    hero.set_target_position(float(ep.rally_xy[0]), float(ep.rally_xy[1]))


def _start(ai: Any, reg: _Registry, hero: Any, view: Any, now_ms: int, threats: list, odds: Odds,
           rally: Rally, *, why: str, source: str = "system", reason_override: str = "") -> RegroupEpisode:
    ep = RegroupEpisode(
        episode_id=reg.next_id,
        hero_id=_hero_id(hero),
        started_ms=int(now_ms),
        threats=list(threats),
        threat_n=len(threats),
        ratio_start=float(odds.ratio) if odds.ratio != math.inf else 99.0,
        rally_kind=rally.kind,
        rally_name=rally.name,
        rally_ref=rally.ref,
        rally_xy=rally.xy,
        next_assess_ms=int(now_ms) + ASSESS_INTERVAL_MS,
        next_replan_ms=int(now_ms) + REPLAN_MS,
    )
    reg.next_id += 1
    label = _enemy_label(threats)
    ep.task = {"threat_label": label}
    reg.active[ep.hero_id] = (hero, ep)
    hero._regroup = ep
    hero._tactics_engagement = None
    reg.switches.append((int(now_ms), ep.hero_id, "regroup"))
    del reg.switches[:-8000]
    _count(reg, "start")
    _count(reg, f"start:{why}")
    _set_task(hero, ep)
    _point_at_rally(hero, ep)
    # Absorb the state/target change into the intent refresh now so the next
    # tick's refresh does not overwrite the decision recorded below.
    refresh = getattr(ai, "refresh_intent", None)
    if callable(refresh):
        refresh(hero, view)
    set_intent = getattr(ai, "set_intent", None)
    if callable(set_intent):
        set_intent(hero, INTENT)
    reason = reason_override or f"Outmatched by {len(threats)} {label}: falling back to {rally.name}"
    _record(ai, hero, TARGET_TYPE, reason, intent=INTENT, source=source, threats=len(threats),
            ratio=ep.ratio_start, allies=int(odds.allies_n), rally=rally.kind, why=why)
    bark = "Too many of them! Fall back!" if rally.kind != "allies" else f"Too many! To {str(getattr(rally.ref, 'name', '') or 'the others')}!"
    _bark(view, hero, now_ms, phrase=f"Falling back to {rally.name}", bark=bark, reason="regroup")
    return ep


def _finish(ai: Any, reg: _Registry, hero: Any, view: Any, ep: RegroupEpisode, now_ms: int, reason: str, *,
            engage_threats: Any = None, allies: int = 0, to_castle: bool = False) -> bool:
    """End ``ep``. Returns True iff the hero was re-engaged (the reflex owns this tick).

    ``to_castle``: the hero goes back to the fight through the router's castle tier
    (returns False so it runs this same tick); recorded as a re-engage switch.
    """
    _close(reg, hero, ep, now_ms, reason, allies_at_end=int(allies))
    target = getattr(hero, "target", None)
    if target is ep.task or (isinstance(target, dict) and target.get("type") == TARGET_TYPE):
        hero.target = None
        hero.target_position = None
        if hero.state in (HeroState.MOVING, HeroState.FIGHTING):
            hero.state = HeroState.IDLE
    if to_castle:
        hero._tactics_engagement = Engagement(since_ms=int(now_ms), last_seen_ms=int(now_ms),
                                              next_assess_ms=int(now_ms) + ASSESS_INTERVAL_MS, fresh=False,
                                              from_regroup=True)
        reg.switches.append((int(now_ms), ep.hero_id, "reengage"))
        _record(ai, hero, "defend_castle", "The Castle is under threat: back to defend it",
                intent="defending_building", why=reason)
        return False
    if engage_threats is not None and _engage_nearest(ai, hero, engage_threats, now_ms):
        # Re-assessed on the normal cadence; inside MIN_ENGAGE_MS only a collapse
        # (below COLLAPSE_RATIO) can turn it around again.
        hero._tactics_engagement = Engagement(since_ms=int(now_ms), last_seen_ms=int(now_ms),
                                              next_assess_ms=int(now_ms) + ASSESS_INTERVAL_MS, fresh=False,
                                              from_regroup=True)
        reg.switches.append((int(now_ms), ep.hero_id, "reengage"))
        refresh = getattr(ai, "refresh_intent", None)
        if callable(refresh):
            refresh(hero, view)
        set_intent = getattr(ai, "set_intent", None)
        if callable(set_intent):
            set_intent(hero, "engaging_enemy")
        text = {
            "rejoined_fight": "Friends at my side: back into the fight",
            "odds_recovered": "The odds have turned: attacking",
            "last_stand_town": "Nowhere left to fall back: standing my ground",
            "cornered": "Cornered: standing my ground",
            "timeout_cornered": "Cannot shake them: standing my ground",
        }.get(reason, "Back into the fight")
        _record(ai, hero, "engage_enemy", text, intent="engaging_enemy", why=reason, allies=int(allies))
        return True
    _record(ai, hero, "regroup_end", {
        "threat_left": "The danger has passed",
        "timeout": "Gave up waiting for help",
    }.get(reason, f"Stopped regrouping ({reason})"), intent=getattr(hero, "intent", "idle") or "idle", why=reason)
    return False


# ===================================================================================
# Router hook
# ===================================================================================

def _skip(hero: Any) -> bool:
    if getattr(hero, "is_captured", False) or getattr(hero, "is_inside_building", False):
        return True
    if not getattr(hero, "is_alive", False):
        return True
    return getattr(hero, "state", None) not in _ENGAGED_STATES


def tick(ai: Any, hero: Any, view: Any, now_ms: int) -> bool:
    """Run the regroup reflex for ``hero``. True iff the reflex owns the hero this tick.

    DIGEST RAIL: the sim-clock gate is the first statement -- before 10 s sim nothing
    is read, written or rolled.
    """
    if int(now_ms) < REGROUP_START_MS:
        return False
    if not REGROUP_ENABLED:
        return False
    now_ms = int(now_ms)
    reg = _registry(ai, now_ms)
    _sweep_dead(reg, now_ms)
    ep = getattr(hero, "_regroup", None)
    if ep is not None and not ep.ended:
        return _drive(ai, reg, hero, view, ep, now_ms)
    return _watch_engagement(ai, reg, hero, view, now_ms)


def _watch_engagement(ai: Any, reg: _Registry, hero: Any, view: Any, now_ms: int) -> bool:
    if _skip(hero) or _hunt_member(hero):
        hero_eng = getattr(hero, "_tactics_engagement", None)
        if hero_eng is not None:
            hero._tactics_engagement = None
        return False
    target = getattr(hero, "target", None)
    eng: Engagement | None = getattr(hero, "_tactics_engagement", None)
    if not _is_live_enemy(target) or _layer(target) != _layer(hero):
        if eng is not None and now_ms - eng.last_seen_ms > ENGAGEMENT_GAP_MS:
            hero._tactics_engagement = None
        return False
    if eng is None or now_ms - eng.last_seen_ms > ENGAGEMENT_GAP_MS:
        eng = Engagement(since_ms=now_ms, last_seen_ms=now_ms, next_assess_ms=now_ms, fresh=True)
        hero._tactics_engagement = eng
    eng.last_seen_ms = now_ms
    if now_ms < eng.next_assess_ms:
        return False
    eng.next_assess_ms = now_ms + ASSESS_INTERVAL_MS
    threats = threat_set(hero, view.enemies)
    if not any(e is target for e in threats):
        threats.append(target)  # the enemy it is chasing is part of the fight
    odds = assess_hero(hero, view.heroes, view.enemies, view.buildings, threats=threats)
    fresh = eng.fresh
    eng.fresh = False
    threshold = ENGAGE_RATIO if fresh else HOPELESS_RATIO
    if odds.ratio >= threshold:
        return False
    # Minimum commitment. A fight rejoined from a regroup commits longer and only
    # a real collapse turns it around: an ally starting to fall back drops out of
    # everyone's support, and without this damper one rout cascaded through the
    # group (regroup -> rejoin -> regroup every 2-3 s in the LLM-paced soak).
    if eng.from_regroup:
        min_ms, collapse = MIN_REJOIN_MS, REJOIN_COLLAPSE_RATIO
    else:
        min_ms, collapse = MIN_ENGAGE_MS, COLLAPSE_RATIO
    if not fresh and now_ms - eng.since_ms < min_ms and odds.ratio >= collapse:
        return False
    if _castle_last_stand(ai, hero, view):
        _count(reg, "hold_last_stand_castle")
        return False
    rally = choose_rally(hero, view, threats, ai)
    if rally is None:
        _count(reg, "hold_no_rally")
        return False
    if rally.kind != "allies" and _dist(hero.x, hero.y, rally.xy[0], rally.xy[1]) <= ARRIVE_TILES * TILE_SIZE * 1.6:
        _count(reg, "hold_at_fallback")
        return False  # already at the Castle / guardhouse: nowhere better to go
    if _cornered(hero, threats, rally):
        _count(reg, "hold_cornered")
        return False
    _start(ai, reg, hero, view, now_ms, threats, odds, rally, why="fresh" if fresh else "collapsed")
    return True


def _current_threats(hero: Any, view: Any, ep: RegroupEpisode) -> list:
    threats = threat_set(hero, view.enemies)
    seen = {id(e) for e in threats}
    forget = FORGET_TILES * TILE_SIZE
    for enemy in ep.threats:
        if id(enemy) in seen or not _is_live_enemy(enemy) or _layer(enemy) != _layer(hero):
            continue
        if _dist(hero.x, hero.y, enemy.x, enemy.y) <= forget:
            threats.append(enemy)
            seen.add(id(enemy))
    return threats


def _drive(ai: Any, reg: _Registry, hero: Any, view: Any, ep: RegroupEpisode, now_ms: int) -> bool:
    # Another system took the hero (health retreat, rest, shop, capture): let it.
    if _skip(hero) or _hunt_member(hero):
        _close(reg, hero, ep, now_ms, f"interrupted:{_state_name(hero).lower() or 'other'}")
        return False
    target = getattr(hero, "target", None)
    if target is not ep.task:
        # Retargeted outside the reflex (stuck-recovery reset, an applied decision).
        _close(reg, hero, ep, now_ms, "interrupted:retarget")
        return False
    set_intent = getattr(ai, "set_intent", None)
    if callable(set_intent) and getattr(hero, "intent", "") != INTENT:
        set_intent(hero, INTENT)
    if _hp_pct(hero) < POTION_HP_PCT and int(getattr(hero, "potions", 0) or 0) > 0:
        use = getattr(hero, "use_potion", None)
        if callable(use):
            use()
    if now_ms < ep.next_assess_ms:
        _keep_moving(hero, ep)
        return True
    ep.next_assess_ms = now_ms + ASSESS_INTERVAL_MS
    threats = _current_threats(hero, view, ep)
    elapsed = now_ms - ep.started_ms
    if not threats:
        return _finish(ai, reg, hero, view, ep, now_ms, "threat_left")
    if _castle_last_stand(ai, hero, view):
        # The Castle needs this blade: hand the hero to the castle tier (it engages
        # the monster nearest the Castle) instead of turning on the pack it fled.
        return _finish(ai, reg, hero, view, ep, now_ms, "last_stand_town", to_castle=True)
    cxy = _centroid(threats)
    team = support_team(hero, view.heroes, cxy, threats)
    odds = assess_team(hero, team, threats, view.buildings)
    members = {id(h) for h in team}
    allies_fighting = any(
        id(a) in members and a is not hero and any(getattr(a, "target", None) is e for e in threats)
        for a in team
    )
    close = odds.nearest_threat_tiles <= REENGAGE_TILES
    if odds.ratio >= REENGAGE_RATIO and (close or allies_fighting) and (elapsed >= MIN_REGROUP_MS or allies_fighting):
        reason = "rejoined_fight" if odds.allies_n > 0 else "odds_recovered"
        return _finish(ai, reg, hero, view, ep, now_ms, reason, engage_threats=threats, allies=odds.allies_n)
    if elapsed >= MAX_REGROUP_MS:
        if _on_top(hero, threats):
            return _finish(ai, reg, hero, view, ep, now_ms, "timeout_cornered", engage_threats=threats,
                           allies=odds.allies_n)
        return _finish(ai, reg, hero, view, ep, now_ms, "timeout")
    # Re-plan the rally (allies move; a group may form or dissolve).
    if now_ms >= ep.next_replan_ms:
        ep.next_replan_ms = now_ms + REPLAN_MS
        rally = choose_rally(hero, view, threats, ai)
        if rally is not None:
            if rally.ref is not ep.rally_ref or ep.phase == "move":
                if rally.ref is not ep.rally_ref:
                    ep.rally_kind, ep.rally_name, ep.rally_ref = rally.kind, rally.name, rally.ref
                    ep.phase = "move"
                    _set_task(hero, ep)
                ep.rally_xy = rally.xy
    # Hold/move hysteresis: arrive at ARRIVE_TILES, leave the hold only past twice that.
    arrive = ARRIVE_TILES * (2.0 if ep.phase == "hold" else 1.0) * TILE_SIZE
    at_rally = _dist(hero.x, hero.y, ep.rally_xy[0], ep.rally_xy[1]) <= arrive
    if at_rally:
        if _on_top(hero, threats) or _fast_chasers(hero, threats):
            reason = "last_stand_town" if ep.rally_kind != "allies" else "cornered"
            return _finish(ai, reg, hero, view, ep, now_ms, reason, engage_threats=threats, allies=odds.allies_n)
        if ep.phase != "hold":
            ep.phase = "hold"
            hero.target_position = None
            hero.state = HeroState.IDLE
            refresh = getattr(ai, "refresh_intent", None)
            if callable(refresh):
                refresh(hero, view)
            if callable(set_intent):
                set_intent(hero, INTENT)
            where = ep.rally_name
            _record(ai, hero, "regroup_hold",
                    f"Holding with {where} until the odds turn" if ep.rally_kind == "allies"
                    else f"Waiting for help at {where}", intent=INTENT, threats=len(threats),
                    ratio=float(odds.ratio), allies=int(odds.allies_n))
        return True
    if ep.phase == "hold":
        # The rally moved off (an ally walked on): follow it.
        ep.phase = "move"
    if _cornered(hero, threats, Rally(ep.rally_kind, ep.rally_name, ep.rally_ref, ep.rally_xy, 0.0)):
        return _finish(ai, reg, hero, view, ep, now_ms, "cornered", engage_threats=threats, allies=odds.allies_n)
    _keep_moving(hero, ep)
    return True


def _keep_moving(hero: Any, ep: RegroupEpisode) -> None:
    if ep.phase == "hold":
        if hero.state != HeroState.IDLE:
            hero.state = HeroState.IDLE
        if getattr(hero, "target_position", None) is not None:
            hero.target_position = None
        return
    _point_at_rally(hero, ep)


# ===================================================================================
# LLM / fallback seams
# ===================================================================================

def _start_from_decision(ai: Any, hero: Any, view: Any, now_ms: int, *, why: str, source: str,
                         reason_override: str = "") -> bool:
    """Start a regroup on a decision's say-so -- only when the odds really are hopeless."""
    reg = _registry(ai, now_ms)
    refused = _decision_refusal(ai, hero, view)
    if isinstance(refused, str):
        _count(reg, f"decision_refused:{refused}")
        return False
    threats, odds, rally = refused
    _start(ai, reg, hero, view, now_ms, threats, odds, rally, why=why, source=source,
           reason_override=reason_override)
    return True


def _decision_refusal(ai: Any, hero: Any, view: Any):
    """Why a decision-driven regroup must not start (str), else (threats, odds, rally)."""
    if _skip(hero) or _hunt_member(hero):
        return "busy"
    threats = threat_set(hero, view.enemies)
    target = getattr(hero, "target", None)
    if _is_live_enemy(target) and _layer(target) == _layer(hero) and not any(e is target for e in threats):
        threats.append(target)
    if not threats:
        return "no_threat"
    odds = assess_hero(hero, view.heroes, view.enemies, view.buildings, threats=threats)
    if odds.ratio >= HOPELESS_RATIO:
        return "not_hopeless"
    if _castle_last_stand(ai, hero, view):
        return "castle_last_stand"
    rally = choose_rally(hero, view, threats, ai)
    if rally is None:
        return "no_rally"
    if rally.kind != "allies" and _dist(hero.x, hero.y, rally.xy[0], rally.xy[1]) <= ARRIVE_TILES * TILE_SIZE * 1.6:
        return "at_fallback"
    if _cornered(hero, threats, rally):
        return "cornered"
    return threats, odds, rally


def redirect_fight(ai: Any, hero: Any, view: Any, *, reason: str = "", source: str = "llm") -> bool:
    """An LLM/fallback ``fight`` must not force a hopeless solo charge.

    True iff the reflex kept (or started) a regroup instead; the caller then skips
    its FIGHTING write. A hero with no live enemy target is left to the answer: any
    engagement it then makes is vetted by the watch on its first assessment (the
    same tick or the next). Inert before ``REGROUP_START_MS`` and under the kill switch.
    """
    now_ms = int(sim_now_ms())
    if now_ms < REGROUP_START_MS or not REGROUP_ENABLED:
        return False
    from ai.behaviors.view_compat import as_ai_view

    view = as_ai_view(view)
    if _in_regroup(hero):
        _record(ai, hero, "fight", f"Overruled: still outmatched, regrouping first ({reason or 'fight'})",
                intent=INTENT, source=source)
        return True
    if not _is_live_enemy(getattr(hero, "target", None)):
        return False
    return _start_from_decision(
        ai, hero, view, now_ms, why=f"{source}_fight", source=source,
        reason_override=f"Overruled: hopelessly outmatched, falling back to regroup ({reason or 'fight'})",
    )


def start_regroup_from_decision(ai: Any, hero: Any, view: Any, *, reason: str = "", source: str = "llm") -> bool:
    """A ``retreat`` toward allies (the hopeless-odds fallback) runs as a regroup."""
    now_ms = int(sim_now_ms())
    if now_ms < REGROUP_START_MS or not REGROUP_ENABLED:
        return False
    from ai.behaviors.view_compat import as_ai_view

    view = as_ai_view(view)
    if _in_regroup(hero):
        return True
    return _start_from_decision(ai, hero, view, now_ms, why=f"{source}_retreat", source=source,
                                reason_override=reason)


_AUTONOMOUS_SOURCES = frozenset({"llm", "mock", "fallback"})


def defer_decision_while_regrouping(ai: Any, hero: Any, action: str, *, reason: str = "", source: str = "llm") -> bool:
    """While regrouping, autonomous decisions other than survival wait (True = skip it).

    A player's direct order (chat) is never deferred: it ends the regroup and applies.
    """
    if not REGROUP_ENABLED or not _in_regroup(hero):
        return False
    if str(source or "") not in _AUTONOMOUS_SOURCES:
        ep = getattr(hero, "_regroup", None)
        now_ms = int(sim_now_ms())
        reg = _registry(ai, now_ms)
        if ep is not None:
            _close(reg, hero, ep, now_ms, "interrupted:player_order")
            if getattr(hero, "target", None) is ep.task:
                hero.target = None
        return False
    if str(action or "") in _PASS_THROUGH_ACTIONS:
        return False
    _record(ai, hero, str(action or "unknown"),
            f"Deferred while regrouping: {reason or str(action)}", intent=INTENT, source=source)
    return True


# ===================================================================================
# Panel phrase (read-only; consumed by daily_life.describe_hero_motive)
# ===================================================================================

def describe(hero: Any) -> str:
    target = getattr(hero, "target", None)
    if not isinstance(target, dict) or target.get("type") != TARGET_TYPE:
        return ""
    name = str(target.get("rally_name", "") or "help")
    n = int(target.get("threat_n", 0) or 0)
    label = str(target.get("threat_label", "") or "monsters")
    why = f" ({n} {label})" if n > 0 else ""
    if getattr(hero, "state", None) == HeroState.IDLE:
        if target.get("rally") == "allies":
            return f"Holding with {name}{why}"
        return f"Waiting for help at {name}{why}"
    return f"Falling back to {name}{why}"
