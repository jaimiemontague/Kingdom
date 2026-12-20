"""Defense and retreat behavior extracted from ``BasicAI``."""

from __future__ import annotations

import os
from typing import Any

from config import TILE_SIZE
from game.entities.hero import HeroState
from game.sim.hero_guardrails_tunables import TARGET_COMMIT_WINDOW_S
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.building_threat import building_threatened as _shared_building_threatened

from ai.behaviors.movement import exterior_destination, repaired_destination_reached
from ai.behaviors.view_compat import as_ai_view
from ai.behaviors.targeting import same_layer

# Mythos S5 (ai-threat-cache-staggered, memo half): hero-INDEPENDENT threat
# scans (castle/home-guild ``building_threatened``, the under-attack
# economic/neutral building prefilters) used to be recomputed for every hero
# every tick — 24x identical work at the gate scenario. They are memoized on the
# AiGameView, which SimEngine rebuilds fresh each tick (sim_engine.update ->
# build_ai_view), so the memo's lifetime is exactly one tick. Enemy/building
# threat state does not mutate during the AI pass (combat/damage runs later in
# the tick), so the memoized value == a fresh scan at every decision point —
# exact equivalence, WK67 digest byte-identical (pinned by
# tests/test_mythos_sim_tick.py). Views that cannot host the memo (the
# slots-based legacy-dict adapter used by observe_sync/direct-prompt) silently
# fall back to uncached scans. KINGDOM_AI_THREAT_MEMO=0 disables (A/B hatch).
_THREAT_MEMO_ENABLED = os.environ.get("KINGDOM_AI_THREAT_MEMO", "1") != "0"


def _view_tick_memo(view: Any) -> dict | None:
    """Per-tick memo dict hosted on the AI view, or None when not memoizable."""
    if not _THREAT_MEMO_ENABLED:
        return None
    memo = getattr(view, "_mythos_tick_memo", None)
    if memo is None:
        memo = {}
        try:
            # AiGameView is a frozen dataclass — bypass its setattr guard.
            object.__setattr__(view, "_mythos_tick_memo", memo)
        except (AttributeError, TypeError):
            return None  # slots-based adapter (legacy dict path): no caching
    return memo


def _commit_until_ms(now_ms: int) -> int:
    """Anti-oscillation target-commit deadline (sim-time ms) from ``now_ms``.

    Reproduces the inline expression copy-pasted across the engage sites:
    ``int(now_ms + int(float(TARGET_COMMIT_WINDOW_S) * 1000.0))``.
    """
    return int(now_ms + int(float(TARGET_COMMIT_WINDOW_S) * 1000.0))


# ---------------------------------------------------------------------------
# WK159 item 4 — Call to Arms: READ-ONLY score-modifier consumption.
#
# The sim attaches a FROZEN RoyalDecreeSnapshot to the AiGameView ONLY while
# the decree is active AND a real threat exists (SimEngine.build_ai_view).
# These helpers read it with getattr and return zeros when absent, so with the
# decree off/inactive every value below is numerically identical to pre-WK159
# (WK67 digest byte-identical; pinned by tests/test_wk159_call_to_arms.py).
#
# WK151 rules honored here:
# * score modifiers only — the bonus raises the stochastic defend WILLINGNESS
#   threshold and widens the defend threat-scan radii; it NEVER retargets a
#   hero, never cancels a commitment, and never creates candidates.
# * zero RNG-order change — the willingness draw still fires exactly once per
#   found candidate; the bonus changes the threshold, not the draw count.
# ---------------------------------------------------------------------------

def _decree_defend_modifiers(view: Any) -> tuple[float, int]:
    """(willingness_bonus, radius_bonus_tiles) from the active decree, else (0.0, 0)."""
    decree = getattr(view, "royal_decree", None)
    if decree is None:
        return 0.0, 0
    try:
        return (
            float(getattr(decree, "defend_willingness_bonus", 0.0) or 0.0),
            int(getattr(decree, "defend_radius_bonus_tiles", 0) or 0),
        )
    except (TypeError, ValueError):
        return 0.0, 0


def engage(
    hero: Any,
    enemy: Any,
    now_ms: int,
    *,
    set_fighting: bool = False,
    set_position: bool = True,
) -> None:
    """Commit ``hero`` to ``enemy`` as a combat target (WK74 dedup helper).

    Consolidates the "engage enemy" block duplicated ~8x in this module:
    set the target, refresh the anti-oscillation commit window, and -- depending
    on the call site -- either flip to ``FIGHTING`` (in attack range) or steer the
    hero toward the enemy's position (out of range). Callers that need a specific
    ``hero.state`` (e.g. ``MOVING``) still set it themselves after the call.
    """
    hero.target = enemy
    hero._target_commit_until_ms = _commit_until_ms(now_ms)
    if set_fighting:
        hero.state = HeroState.FIGHTING
    if set_position:
        hero.set_target_position(enemy.x, enemy.y)


def answer_wall_alarm(hero, view):
    """Idle, healthy local heroes can answer without overriding other plans."""
    from config import WALL_DEFENDER_MIN_HEALTH, WALL_RESPONSE_RADIUS

    if (hero.state != HeroState.IDLE or hero.is_inside_building or hero.target is not None
            or hero.health_percent < WALL_DEFENDER_MIN_HEALTH):
        return False
    nearby = (e for e in view.enemies if e.entity_id in view.wall_attackers and same_layer(hero, e))
    enemy = min(nearby, key=lambda e: hero.distance_to(e.x, e.y), default=None)
    if enemy is None or hero.distance_to(enemy.x, enemy.y) > WALL_RESPONSE_RADIUS * TILE_SIZE:
        return False
    engage(hero, enemy, int(sim_now_ms()))
    hero.state = HeroState.MOVING
    return True


def building_threatened(view: Any, building: Any, radius_tiles: int) -> bool:
    """True iff ``building`` faces an ACTUAL threat: recently damaged
    (``is_under_attack``, the 3 s window that exists to prevent permanent
    "defend forever") OR a live enemy within ``radius_tiles`` of its center.

    WK127-T1: the task router gates the home/castle defend hijack on this
    instead of ``is_damaged`` (any missing HP, forever) — a chipped building
    with stalled repairs and no enemies must NOT statue its heroes.
    Deterministic, read-only: no RNG, no state writes.

    WK159 (Call to Arms): while the decree snapshot rides the view, the scan
    radius widens by its frozen ``defend_radius_bonus_tiles`` — heroes answer
    threats from farther out. Absent decree == pre-WK159 radius exactly.
    """
    view = as_ai_view(view)
    _wb, radius_bonus = _decree_defend_modifiers(view)
    effective_radius = int(radius_tiles) + int(radius_bonus)
    memo = _view_tick_memo(view)
    if memo is not None:
        key = ("threatened", id(building), int(effective_radius))
        hit = memo.get(key)
        if hit is None:
            hit = _building_threatened_scan(view, building, effective_radius)
            memo[key] = hit
        return hit
    return _building_threatened_scan(view, building, effective_radius)


def _building_threatened_scan(view: Any, building: Any, radius_tiles: int) -> bool:
    """The original uncached scan (see ``building_threatened``)."""
    return _shared_building_threatened(building, view.enemies, radius_tiles)


def _set_defense_destination(hero: Any, view: Any, building: Any) -> bool:
    """Keep the old exterior point unless it is illegal; report repaired arrival."""
    legacy = (building.center_x + TILE_SIZE, building.center_y)
    if repaired_destination_reached(
        hero, view.world, view.buildings, building, legacy, mode="defense",
    ):
        return True
    point = exterior_destination(
        hero, view.world, view.buildings, building, legacy, mode="defense",
    )
    if point is None:
        hero.target_position = None
        hero.state = HeroState.MOVING  # Same state as the original setter.
    else:
        hero.set_target_position(*point)
    return False


def defend_castle(ai: Any, hero: Any, view: Any, castle: Any) -> None:
    """Send hero to defend the castle when it is threatened (recently damaged
    or a live enemy nearby — see ``building_threatened``; WK127-T1 dropped the
    old chip-damage gate)."""
    view = as_ai_view(view)
    enemies = view.enemies

    # WK2 anti-oscillation: if currently committed to a valid combat target, don't thrash.
    now_ms = int(sim_now_ms())
    if now_ms < int(getattr(hero, "_target_commit_until_ms", 0) or 0):
        cur = getattr(hero, "target", None)
        if cur is not None and hasattr(cur, "is_alive") and getattr(cur, "is_alive", False) and same_layer(hero, cur):
            return

    target_enemy = None
    target_dist = float("inf")
    for enemy in enemies:
        if enemy.is_alive and same_layer(hero, enemy):
            dist_to_castle = enemy.distance_to(castle.center_x, castle.center_y)
            if dist_to_castle < target_dist:
                target_dist = dist_to_castle
                target_enemy = enemy

    if target_enemy:
        dist_to_hero = hero.distance_to(target_enemy.x, target_enemy.y)
        if dist_to_hero <= hero.attack_range:
            engage(hero, target_enemy, now_ms, set_fighting=True, set_position=False)
            return
        engage(hero, target_enemy, now_ms)
        hero.state = HeroState.MOVING
        return

    dist_to_castle = hero.distance_to(castle.center_x, castle.center_y)
    if dist_to_castle > TILE_SIZE * 3:
        hero.target = {"type": "defend_castle"}
        arrived = _set_defense_destination(hero, view, castle)
        hero.state = HeroState.IDLE if arrived else HeroState.MOVING
    else:
        hero.state = HeroState.IDLE


def defend_home_building(ai: Any, hero: Any, view: Any) -> None:
    """Hero defends their threatened home building (recently damaged or a live
    enemy nearby — see ``building_threatened``; WK127-T1 dropped the old
    chip-damage gate)."""
    view = as_ai_view(view)
    enemies = view.enemies

    # WK2 anti-oscillation: if currently committed to a valid combat target, don't thrash.
    now_ms = int(sim_now_ms())
    if now_ms < int(getattr(hero, "_target_commit_until_ms", 0) or 0):
        cur = getattr(hero, "target", None)
        if cur is not None and hasattr(cur, "is_alive") and getattr(cur, "is_alive", False) and same_layer(hero, cur):
            return

    if not hero.home_building:
        return

    building = hero.home_building

    nearest_enemy = None
    nearest_dist = float("inf")

    for enemy in enemies:
        if enemy.is_alive and same_layer(hero, enemy):
            dist_to_building = enemy.distance_to(building.center_x, building.center_y)
            if dist_to_building < TILE_SIZE * 5:
                dist_to_hero = hero.distance_to(enemy.x, enemy.y)
                if dist_to_hero < nearest_dist:
                    nearest_dist = dist_to_hero
                    nearest_enemy = enemy

    if nearest_enemy:
        if nearest_dist <= hero.attack_range:
            engage(hero, nearest_enemy, now_ms, set_fighting=True, set_position=False)
        else:
            engage(hero, nearest_enemy, now_ms)
    else:
        dist_to_home = hero.distance_to(building.center_x, building.center_y)
        if dist_to_home > TILE_SIZE * 2:
            if _set_defense_destination(hero, view, building):
                hero.state = HeroState.IDLE
        else:
            hero.state = HeroState.IDLE


# WK15: Economic building types warriors prioritize defending (neutral buildings that generate tax).
ECONOMIC_NEUTRAL_TYPES = ("farm", "food_stand")


def _attacked_economic_buildings(view: Any) -> list:
    """Hero-independent prefilter: under-attack economic buildings, in
    ``view.buildings`` order (memoized per tick — see ``_view_tick_memo``)."""
    memo = _view_tick_memo(view)
    if memo is not None:
        hit = memo.get("attacked_econ")
        if hit is not None:
            return hit
    out = []
    for building in view.buildings:
        bt = getattr(building, "building_type", None)
        if bt is not None and hasattr(bt, "value"):
            bt = bt.value
        if bt not in ECONOMIC_NEUTRAL_TYPES:
            continue
        if getattr(building, "hp", 0) <= 0:
            continue
        if not getattr(building, "is_under_attack", False):
            continue
        out.append(building)
    if memo is not None:
        memo["attacked_econ"] = out
    return out


def _attacked_neutral_buildings(view: Any) -> list:
    """Hero-independent prefilter: under-attack neutral buildings, in
    ``view.buildings`` order (memoized per tick — see ``_view_tick_memo``)."""
    memo = _view_tick_memo(view)
    if memo is not None:
        hit = memo.get("attacked_neutral")
        if hit is not None:
            return hit
    out = []
    for building in view.buildings:
        if not getattr(building, "is_neutral", False):
            continue
        if getattr(building, "hp", 0) <= 0:
            continue
        if not getattr(building, "is_under_attack", False):
            continue
        out.append(building)
    if memo is not None:
        memo["attacked_neutral"] = out
    return out


def defend_economic_building_warrior(ai: Any, hero: Any, view: Any) -> bool:
    """
    Warriors prioritize moving to defend nearby economic buildings (farm, food_stand) under attack.
    Runs only for warrior class; no randomness (always respond if in range).
    """
    view = as_ai_view(view)
    buildings = view.buildings
    enemies = view.enemies

    if not getattr(hero, "hero_class", "") == "warrior":
        return False

    # Don't interrupt explicit activities.
    if hero.target and isinstance(hero.target, dict):
        if hero.target.get("type") in ["going_home", "shopping"]:
            return False

    now_ms = int(sim_now_ms())
    if now_ms < int(getattr(hero, "_target_commit_until_ms", 0) or 0):
        cur = getattr(hero, "target", None)
        if cur is not None and hasattr(cur, "is_alive") and getattr(cur, "is_alive", False) and same_layer(hero, cur):
            return False

    # WK159 (Call to Arms): the decree widens the response radius (read-only
    # frozen modifier; 0 when absent — pre-WK159 value exactly).
    _wb, _radius_bonus = _decree_defend_modifiers(view)
    visibility_radius = TILE_SIZE * (8 + _radius_bonus)
    candidate = None
    candidate_dist = float("inf")
    # Mythos S5: the type/hp/under-attack filter is hero-independent — iterate
    # the per-tick prefiltered list (same buildings, same order) and keep only
    # the per-hero distance check here. Result is identical to the full loop.
    for building in _attacked_economic_buildings(view):
        dist = hero.distance_to(building.center_x, building.center_y)
        if dist <= visibility_radius and dist < candidate_dist:
            candidate = building
            candidate_dist = dist

    if not candidate:
        return False

    target_enemy = None
    target_dist = float("inf")
    for enemy in enemies:
        if not getattr(enemy, "is_alive", False) or not same_layer(hero, enemy):
            continue
        dist = enemy.distance_to(candidate.center_x, candidate.center_y)
        if dist < TILE_SIZE * 6 and dist < target_dist:
            target_enemy = enemy
            target_dist = dist

    if target_enemy:
        dist_to_hero = hero.distance_to(target_enemy.x, target_enemy.y)
        if dist_to_hero <= hero.attack_range:
            engage(hero, target_enemy, now_ms, set_fighting=True, set_position=False)
            return True
        engage(hero, target_enemy, now_ms)
        hero.state = HeroState.MOVING
        return True

    hero.target = {"type": "defend_neutral", "building": candidate}
    arrived = _set_defense_destination(hero, view, candidate)
    hero.state = HeroState.IDLE if arrived else HeroState.MOVING
    return True


def defend_neutral_building_if_visible(ai: Any, hero: Any, view: Any) -> bool:
    """
    If a neutral building is under attack within the hero's "visible" radius,
    the hero may choose to defend it depending on class.
    """
    view = as_ai_view(view)
    buildings = view.buildings
    enemies = view.enemies

    # Don't interrupt explicit activities like shopping/going_home.
    if hero.target and isinstance(hero.target, dict):
        if hero.target.get("type") in ["going_home", "shopping"]:
            return False

    # WK2 anti-oscillation: if currently committed to a valid combat target, don't thrash.
    now_ms = int(sim_now_ms())
    if now_ms < int(getattr(hero, "_target_commit_until_ms", 0) or 0):
        cur = getattr(hero, "target", None)
        if cur is not None and hasattr(cur, "is_alive") and getattr(cur, "is_alive", False) and same_layer(hero, cur):
            return False

    # WK159 (Call to Arms): read-only frozen decree modifiers — wider response
    # radius + raised willingness threshold. Both are 0 when no decree rides
    # the view, so the default path is numerically identical to pre-WK159.
    _willingness_bonus, _radius_bonus = _decree_defend_modifiers(view)
    visibility_radius = TILE_SIZE * (6 + _radius_bonus)
    # Class-based willingness to respond.
    cls = getattr(hero, "hero_class", "warrior")
    willingness = {
        "warrior": 1.0,
        "ranger": 0.85,
        "wizard": 0.75,
        "rogue": 0.55,
    }.get(cls, 0.8)
    # Clamped additive bonus; the RNG draw below still fires exactly once per
    # found candidate (threshold change only — zero RNG-order change).
    willingness = min(1.0, float(willingness) + _willingness_bonus)

    # Find closest attacked neutral building within visibility.
    # Mythos S5: the neutral/hp/under-attack filter is hero-independent —
    # iterate the per-tick prefiltered list (same buildings, same order) and
    # keep only the per-hero distance check here. Identical result; the RNG
    # willingness draw below still happens only when a candidate is found.
    candidate = None
    candidate_dist = float("inf")
    for building in _attacked_neutral_buildings(view):
        dist = hero.distance_to(building.center_x, building.center_y)
        if dist <= visibility_radius and dist < candidate_dist:
            candidate = building
            candidate_dist = dist

    if not candidate:
        return False

    # Stochastic willingness (keeps behavior varied and class-flavored).
    if ai._ai_rng.random() > float(willingness):
        return False

    # Find nearest enemy near that building.
    target_enemy = None
    target_dist = float("inf")
    for enemy in enemies:
        if not getattr(enemy, "is_alive", False) or not same_layer(hero, enemy):
            continue
        dist = enemy.distance_to(candidate.center_x, candidate.center_y)
        if dist < TILE_SIZE * 6 and dist < target_dist:
            target_enemy = enemy
            target_dist = dist

    if target_enemy:
        dist_to_hero = hero.distance_to(target_enemy.x, target_enemy.y)
        if dist_to_hero <= hero.attack_range:
            engage(hero, target_enemy, now_ms, set_fighting=True, set_position=False)
            return True
        engage(hero, target_enemy, now_ms)
        hero.state = HeroState.MOVING
        return True

    # If we can't find an enemy, move to the building to "investigate/defend".
    hero.target = {"type": "defend_neutral", "building": candidate}
    arrived = _set_defense_destination(hero, view, candidate)
    hero.state = HeroState.IDLE if arrived else HeroState.MOVING
    return True


def start_retreat(ai: Any, hero: Any, view: Any) -> None:
    """Start retreating to safety."""
    view = as_ai_view(view)
    hero.target = None
    hero.state = HeroState.RETREATING
    buildings = view.buildings

    for building in buildings:
        if building.building_type in ["castle", "marketplace"]:
            hero.target_position = exterior_destination(
                hero, view.world, buildings, building,
                (building.center_x, building.center_y), mode="retreat",
            )
            break
