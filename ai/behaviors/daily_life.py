"""Deterministic hero daily-life ambient motive scoring.

This module stays AI-owned and keeps per-hero ambient memory keyed by
``hero.hero_id``. It chooses among non-urgent daily-life motives when the
existing idle priority checks have already fallen through.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import math
import zlib

from config import TILE_SIZE
from game.entities.buildings.types import BuildingType
from game.entities.hero import HeroState
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.navigation import best_adjacent_tile

from ai.behaviors.movement import at_building, building_open_for_visit, route_to_building
from ai.behaviors.poi_awareness import score_poi_for_personality
from ai.behaviors.view_compat import as_ai_view
from ai.behaviors.targeting import same_layer


_AMBIENT_MEMORY: dict[str, dict[str, Any]] = {}

_AMBIENT_TRACE_LIMIT = 20
_AMBIENT_SWITCH_THRESHOLD = 6.0
_AMBIENT_MIN_DWELL_MS = 8_000
_CRITICAL_HEALTH_BYPASS_PCT = 0.25

_CLUSTER_TILE_SPAN = 4
_RECENT_TARGET_COOLDOWN_MS = 45_000

# WK167 ambient arrive->re-issue flicker fix.
# movement.handle_moving's generic arrival branch clears an arrived hero to
# IDLE (target_position=None) WITHOUT consuming the ambient trip; daily_life
# previously re-issued the identical destination on the very next idle tick,
# producing up to 60 IDLE<->MOVING toggles per second for seconds at a time
# (proven in .cursor/plans/evidence/wk155_m3_investigation/ — flip logs show
# the same tile-center destination re-published every ~33 ms). The consume
# logic below detects that arrival on the daily_life side, marks the trip
# visited (cooldowns refreshed from arrival time) and holds the hero in a
# short linger instead of re-issuing. The radius mirrors movement's
# <=1.5-tile arrival test against the destination actually published to the
# hero (route_to_building publishes an adjacent tile, not the candidate
# center, so the issued destination is recorded at publish time).
_AMBIENT_ARRIVAL_RADIUS_TILES = 1.5
_AMBIENT_ARRIVE_LINGER_MS = 10_000

# WK161 (W9 "Heroes You Believe") — ambient throttle + trace hygiene.
# Alternatives are re-scored at most once per sim-second per hero; between
# evaluations an IDLE hero with a live motive simply re-publishes its current
# trip (a "hold") without rebuilding/rescoring every candidate. Holds are
# counted, not traced: the bounded 20-entry behavior_trace now records only
# real transitions (switches, arrivals, expiries). Critically hurt heroes are
# never throttled (the urgent safety bypass re-scores every call). Everything
# here sits behind the 6 s digest activation gate in ``try_daily_life``.
_AMBIENT_EVAL_INTERVAL_MS = 1_000

# WK161: an un-arrived trip expires this long after its commit_until_ms.
_AMBIENT_TRIP_EXPIRY_GRACE_MS = 30_000

# WK161 — the 6 s digest activation gate (WK67 canonical sample is ~5.1 s).
# Every WK161 behavior below (and the legacy-dice fold) is inert before it.
_DIGEST_ACTIVATION_GATE_MS = 6_000

# WK161 arrival dwell: the WK167 arrive-consume linger becomes a timed payoff
# AT the actual target. Deterministic 6-12 s per motive (crc32-salted — no RNG
# draw, so no other stream shifts).
_DWELL_RANGE_MS: dict[str, tuple[int, int]] = {
    "kingdom_roam": (6_000, 9_000),
    "wilderness_explore": (6_000, 8_000),
    "poi_scout": (8_000, 12_000),
    "monster_patrol": (6_000, 8_000),
    "rescue_hero": (6_000, 8_000),
    "revenge_hero": (6_000, 8_000),
    "safe_rest": (9_000, 12_000),
    "social_linger": (8_000, 12_000),
    "opportunity_check": (6_000, 10_000),
    "home_or_guild_time": (8_000, 12_000),
    "road_watch": (8_000, 12_000),
}
# Primitives whose arrival handler performs the payoff INSIDE the building
# (drink / inn rest / home rest): the visit itself is the dwell.
_INSIDE_PAYOFF_PRIMITIVES = frozenset({"get_drink", "rest_inn", "going_home"})
# These visits share the patrol movement task. Sightseeing and watch duty stay outside.
_BUILDING_VISITS = frozenset({"opportunity_check", "social_linger", "home_or_guild_time", "safe_rest"})
# Rest targets that used to "resolve home" (the generic going_home arrival
# teleported the hero into its home guild). WK161: rest AT them instead.
_REST_AT_TARGET_SLUGS = frozenset({
    "castle", "house", "temple", "temple_agrela", "temple_dauros", "temple_fervus",
    "temple_krypta", "temple_krolm", "temple_helia", "temple_lunord",
})

# WK161 legacy-dice fold: the idle drink (12%/tick) and POI (8%/tick) rolls
# get 60 s per-hero cooldowns, never fire inside a building or during an
# ambient dwell, and register as ambient trips. Pre-gate they are untouched.
_LEGACY_DICE_COOLDOWN_MS = 60_000

# WK161 social linger: social/inn clusters skip the crowding penalty and get a
# small co-linger bonus per hero already dwelling there (capped).
_SOCIAL_SLUGS = frozenset({
    "inn", "castle", "marketplace", "trading_post",
    "warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild",
})
_CO_LINGER_BONUS = 1.5
_CO_LINGER_BONUS_CAP = 3.0

_CLASS_BIAS: dict[str, dict[str, float]] = {
    "warrior": {
        "monster_patrol": 8.0,
        "rescue_hero": 2.0,
        "revenge_hero": 6.0,
        "road_watch": 5.0,
        "safe_rest": 4.0,
        "home_or_guild_time": 3.0,
        "kingdom_roam": 2.0,
        "social_linger": 1.0,
        "opportunity_check": 1.0,
        "poi_scout": 0.5,
        "wilderness_explore": 0.5,
    },
    "ranger": {
        "wilderness_explore": 10.0,
        "poi_scout": 7.0,
        "rescue_hero": 7.0,
        "revenge_hero": 2.0,
        "road_watch": 4.0,
        "kingdom_roam": 4.0,
        "monster_patrol": 3.0,
        "opportunity_check": 2.0,
        "safe_rest": 1.0,
        "social_linger": 0.0,
        "home_or_guild_time": 1.0,
    },
    "rogue": {
        "poi_scout": 9.0,
        "opportunity_check": 8.0,
        "rescue_hero": 4.0,
        "revenge_hero": 1.0,
        "kingdom_roam": 5.0,
        "social_linger": 3.0,
        "road_watch": 2.0,
        "wilderness_explore": 1.0,
        "monster_patrol": 1.0,
        "safe_rest": 0.5,
        "home_or_guild_time": 0.5,
    },
    "cleric": {
        "safe_rest": 9.0,
        "home_or_guild_time": 7.0,
        "social_linger": 6.0,
        "rescue_hero": 7.0,
        "revenge_hero": -4.0,
        "kingdom_roam": 2.0,
        "road_watch": 2.0,
        "opportunity_check": 1.0,
        "monster_patrol": 0.5,
        "poi_scout": 0.5,
        "wilderness_explore": 0.5,
    },
    "wizard": {
        "poi_scout": 6.0,
        "opportunity_check": 5.0,
        "rescue_hero": 2.0,
        "revenge_hero": 5.0,
        "wilderness_explore": 4.0,
        "kingdom_roam": 3.0,
        "social_linger": 2.0,
        "home_or_guild_time": 2.0,
        "safe_rest": 2.0,
        "road_watch": 1.0,
        "monster_patrol": 1.0,
    },
}

_PERSONALITY_BIAS: dict[str, dict[str, float]] = {
    "brave and aggressive": {
        "monster_patrol": 6.0,
        "road_watch": 4.0,
        "wilderness_explore": 2.0,
        "rescue_hero": 1.0,
        "revenge_hero": 5.0,
        "safe_rest": -4.0,
    },
    "cautious and strategic": {
        "safe_rest": 6.0,
        "home_or_guild_time": 4.0,
        "social_linger": 3.0,
        "rescue_hero": 4.0,
        "revenge_hero": -8.0,
        "monster_patrol": -5.0,
        "wilderness_explore": -2.0,
    },
    "greedy but cowardly": {
        "opportunity_check": 6.0,
        "poi_scout": 5.0,
        "kingdom_roam": 3.0,
        "social_linger": 1.0,
        "rescue_hero": 1.0,
        "revenge_hero": -6.0,
        "monster_patrol": -2.0,
    },
    "balanced and reliable": {
        "kingdom_roam": 4.0,
        "social_linger": 3.0,
        "road_watch": 2.0,
        "opportunity_check": 1.0,
        "rescue_hero": 3.0,
        "revenge_hero": 2.0,
    },
}

_MOTIVE_BASE_SCORE: dict[str, float] = {
    "kingdom_roam": 7.0,
    "wilderness_explore": 9.0,
    "poi_scout": 8.0,
    "monster_patrol": 8.5,
    "rescue_hero": 11.5,
    "revenge_hero": 12.5,
    "safe_rest": 6.0,
    "social_linger": 5.5,
    "opportunity_check": 6.5,
    "home_or_guild_time": 5.5,
    "road_watch": 5.5,
}

_MOTIVE_COMMIT_MS: dict[str, int] = {
    "kingdom_roam": 18_000,
    "wilderness_explore": 28_000,
    "poi_scout": 20_000,
    "monster_patrol": 20_000,
    "rescue_hero": 24_000,
    "revenge_hero": 26_000,
    "safe_rest": 24_000,
    "social_linger": 16_000,
    "opportunity_check": 16_000,
    "home_or_guild_time": 20_000,
    "road_watch": 18_000,
}

_MOTIVE_TARGET_COOLDOWN_MS: dict[str, int] = {
    "kingdom_roam": 60_000,
    "wilderness_explore": 90_000,
    "poi_scout": 75_000,
    "monster_patrol": 60_000,
    "rescue_hero": 90_000,
    "revenge_hero": 90_000,
    "safe_rest": 90_000,
    "social_linger": 45_000,
    "opportunity_check": 60_000,
    "home_or_guild_time": 75_000,
    "road_watch": 45_000,
}


def _set_ambient_intent(ai: Any, hero: Any, intent: str) -> None:
    """Set hero intent through BasicAI when present, else fall back safely."""
    setter = getattr(ai, "set_intent", None)
    if callable(setter):
        try:
            setter(hero, intent)
            return
        except Exception:
            pass
    setattr(hero, "intent", str(intent or "idle"))


def _record_ambient_decision(
    ai: Any,
    hero: Any,
    *,
    action: str,
    reason: str,
    intent: str,
    inputs_summary: dict[str, Any],
    now_ms: int,
) -> None:
    """Record a decision through BasicAI when available, else the hero contract."""
    recorder = getattr(ai, "record_decision", None)
    if callable(recorder):
        try:
            recorder(
                hero,
                action=action,
                reason=reason,
                intent=intent,
                inputs_summary=inputs_summary,
                source="heuristic",
                now_ms=now_ms,
            )
            return
        except Exception:
            pass

    hero_recorder = getattr(hero, "record_decision", None)
    if callable(hero_recorder):
        try:
            hero_recorder(
                action=action,
                reason=reason,
                now_ms=now_ms,
                context={
                    "intent": intent,
                    "source": "heuristic",
                    "inputs_summary": dict(inputs_summary),
                },
            )
        except Exception:
            pass


@dataclass(frozen=True, slots=True)
class AmbientCandidate:
    motive: str
    target_key: str
    target_xy: tuple[float, float]
    primitive: str
    target_ref: Any | None = None
    base_score: float = 0.0
    commit_ms: int = 0
    cooldown_ms: int = 0
    cluster_key: str = ""
    detail: str = ""


def reset_ambient_memory(hero_id: str | None = None) -> None:
    """Clear ambient memory for one hero or the whole module (test helper)."""
    if hero_id is None:
        _AMBIENT_MEMORY.clear()
        return
    _AMBIENT_MEMORY.pop(str(hero_id), None)


def get_ambient_memory(hero: Any) -> dict[str, Any]:
    """Return the mutable memory bucket for ``hero``."""
    key = _hero_key(hero)
    mem = _AMBIENT_MEMORY.get(key)
    if mem is None:
        mem = {
            "active_motive": "",
            "active_target_key": "",
            "active_target_xy": None,
            "active_primitive": "",
            "commit_until_ms": 0,
            "active_significance": 0.0,
            "last_switch_ms": 0,
            "switch_count": 0,
            "behavior_trace": [],
            "target_cooldowns": {},
            "motive_cooldowns": {},
            "motive_counts": {},
            "last_cluster_key": "",
            # WK167: ambient trip publication / arrival-consume bookkeeping.
            "trip_issued": False,
            "issued_target_position": None,
            "linger_until_ms": 0,
            # WK161: evaluation throttle + hold accounting (holds are not traced).
            "next_eval_ms": 0,
            "no_pick_until_ms": 0,
            "eval_count": 0,
            "hold_count": 0,
            "last_hold": None,
            # WK161: arrival dwell / payoff bookkeeping (read by the hero panel).
            "visit_count": 0,
            "dwell_motive": "",
            "dwell_target_key": "",
            "dwell_target_ref": None,
            "dwell_detail": "",
            "dwell_kind": "",
            "dwell_primitive": "",
            "dwell_started_ms": 0,
            "dwell_partner": "",
            # WK161: legacy dice cooldowns (sim-ms deadlines).
            "drink_roll_until_ms": 0,
            "poi_roll_until_ms": 0,
            # WK161: last real motive switch (event payload mirror for the panel).
            "last_motive_event": None,
            "motive_event_seq": 0,
        }
        _AMBIENT_MEMORY[key] = mem
    return mem


def get_ambient_snapshot(hero: Any) -> dict[str, Any]:
    """Test/UI-friendly snapshot of the current ambient memory."""
    mem = get_ambient_memory(hero)
    return {
        "hero_id": _hero_key(hero),
        "active_motive": str(mem.get("active_motive", "") or ""),
        "active_target_key": str(mem.get("active_target_key", "") or ""),
        "active_target_xy": mem.get("active_target_xy"),
        "active_primitive": str(mem.get("active_primitive", "") or ""),
        "commit_until_ms": int(mem.get("commit_until_ms", 0) or 0),
        "active_significance": float(mem.get("active_significance", 0.0) or 0.0),
        "last_switch_ms": int(mem.get("last_switch_ms", 0) or 0),
        "switch_count": int(mem.get("switch_count", 0) or 0),
        "behavior_trace": [dict(entry) for entry in list(mem.get("behavior_trace", []) or [])],
        "target_cooldowns": dict(mem.get("target_cooldowns", {}) or {}),
        "motive_cooldowns": dict(mem.get("motive_cooldowns", {}) or {}),
        "motive_counts": dict(mem.get("motive_counts", {}) or {}),
        "last_cluster_key": str(mem.get("last_cluster_key", "") or ""),
        "trip_issued": bool(mem.get("trip_issued", False)),
        "issued_target_position": mem.get("issued_target_position"),
        "linger_until_ms": int(mem.get("linger_until_ms", 0) or 0),
        "next_eval_ms": int(mem.get("next_eval_ms", 0) or 0),
        "eval_count": int(mem.get("eval_count", 0) or 0),
        "hold_count": int(mem.get("hold_count", 0) or 0),
        "last_hold": dict(mem["last_hold"]) if isinstance(mem.get("last_hold"), dict) else None,
        "visit_count": int(mem.get("visit_count", 0) or 0),
        "dwell_motive": str(mem.get("dwell_motive", "") or ""),
        "dwell_target_key": str(mem.get("dwell_target_key", "") or ""),
        "dwell_detail": str(mem.get("dwell_detail", "") or ""),
        "dwell_kind": str(mem.get("dwell_kind", "") or ""),
        "dwell_started_ms": int(mem.get("dwell_started_ms", 0) or 0),
        "dwell_partner": str(mem.get("dwell_partner", "") or ""),
        "drink_roll_until_ms": int(mem.get("drink_roll_until_ms", 0) or 0),
        "poi_roll_until_ms": int(mem.get("poi_roll_until_ms", 0) or 0),
        "last_motive_event": dict(mem["last_motive_event"]) if isinstance(mem.get("last_motive_event"), dict) else None,
    }


def build_daily_life_candidates(ai: Any, hero: Any, view: Any, *, now_ms: int | None = None) -> list[AmbientCandidate]:
    """Enumerate candidate ambient daily-life choices for ``hero``."""
    view = as_ai_view(view)
    if getattr(hero, "is_captured", False) or getattr(hero, "state", None) == HeroState.CAPTURED:
        return []
    now_ms = int(sim_now_ms() if now_ms is None else now_ms)
    buildings = list(getattr(view, "buildings", ()) or ())
    heroes = list(getattr(view, "heroes", ()) or ())
    pois = list(getattr(view, "pois", ()) or ())
    enemies = [e for e in (getattr(view, "enemies", ()) or ())
               if getattr(e, "is_alive", False) and same_layer(hero, e)]
    boss_encounters = list(getattr(view, "boss_encounters", ()) or ())
    if boss_encounters:
        # Snapshots omit layer; boss_id is the live enemy entity_id contract.
        # Resolve through the allowed view rather than treating a snapshot as
        # a surface entity. Keep snapshot order and scoring unchanged.
        legal_boss_ids = {str(getattr(e, "entity_id", "")) for e in enemies}
        boss_encounters = [b for b in boss_encounters
                           if str(getattr(b, "boss_id", "")) in legal_boss_ids]
    world = getattr(view, "world", None)
    castle = getattr(view, "castle", None)
    home = getattr(hero, "home_building", None)

    candidates: list[AmbientCandidate] = []

    roam_anchor = _pick_roam_anchor(hero, castle, buildings)
    if roam_anchor is not None:
        candidates.append(
            _candidate_for_building(
                hero,
                motive="kingdom_roam",
                primitive="patrol",
                building=roam_anchor,
                now_ms=now_ms,
                detail="kingdom landmark",
            )
        )

    frontier = _pick_frontier(hero, world)
    if frontier is not None:
        gx, gy = frontier
        target_xy = (gx * TILE_SIZE + TILE_SIZE / 2, gy * TILE_SIZE + TILE_SIZE / 2)
        candidates.append(
            AmbientCandidate(
                motive="wilderness_explore",
                target_key=f"frontier:{gx}:{gy}",
                target_xy=target_xy,
                primitive="explore_frontier",
                base_score=14.0 + min(16.0, _distance_tiles(hero, *target_xy)),
                commit_ms=_commit_ms(hero, "wilderness_explore", f"frontier:{gx}:{gy}"),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["wilderness_explore"],
                cluster_key=_cluster_key(*target_xy),
                detail="black-fog frontier",
            )
        )

    poi = _pick_poi(hero, pois)
    if poi is not None:
        poi_def = getattr(poi, "poi_def", None)
        pcx, pcy = _poi_center_world(poi)
        poi_score = score_poi_for_personality(hero, poi, dist_tiles=_distance_tiles(hero, pcx, pcy))
        candidates.append(
            AmbientCandidate(
                motive="poi_scout",
                target_key=_entity_key("poi", poi),
                target_xy=(pcx, pcy),
                primitive="visit_poi",
                target_ref=poi,
                base_score=10.0 + float(poi_score) * 18.0,
                commit_ms=_commit_ms(hero, "poi_scout", _entity_key("poi", poi)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["poi_scout"],
                cluster_key=_cluster_key(pcx, pcy),
                detail=str(getattr(poi_def, "display_name", "poi")),
            )
        )

    monster = _pick_monster_patrol_target(hero, enemies, buildings, boss_encounters)
    if monster is not None:
        mx, my = _target_center(monster)
        d_tiles = _distance_tiles(hero, mx, my)
        base = 12.0 + max(0.0, 16.0 - abs(d_tiles - 8.0))
        candidates.append(
            AmbientCandidate(
                motive="monster_patrol",
                target_key=_entity_key("threat", monster),
                target_xy=(mx, my),
                primitive="move_enemy",
                target_ref=monster,
                base_score=base,
                commit_ms=_commit_ms(hero, "monster_patrol", _entity_key("threat", monster)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["monster_patrol"],
                cluster_key=_cluster_key(mx, my),
                detail=str(getattr(monster, "name", getattr(monster, "building_type", "threat"))),
            )
        )

    rescue_opportunities = list(getattr(view, "rescue_opportunities", ()) or ())
    for rescue in rescue_opportunities:
        rescue_dict = rescue if isinstance(rescue, dict) else getattr(rescue, "to_dict", lambda: None)()
        if not isinstance(rescue_dict, dict):
            continue
        target_ref, target_xy, rescue_key, rescue_detail = _resolve_rescue_target(hero, rescue_dict, buildings, pois)
        if target_ref is None or target_xy is None:
            continue
        rx, ry = target_xy
        d_tiles = _distance_tiles(hero, rx, ry)
        base = 11.0 + max(0.0, 14.0 - abs(d_tiles - 10.0))
        candidates.append(
            AmbientCandidate(
                motive="rescue_hero",
                target_key=rescue_key or _entity_key("rescue", target_ref),
                target_xy=(rx, ry),
                primitive="visit_poi",
                target_ref=target_ref,
                base_score=base,
                commit_ms=_commit_ms(hero, "rescue_hero", rescue_key or _entity_key("rescue", target_ref)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["rescue_hero"],
                cluster_key=_cluster_key(rx, ry),
                detail=rescue_detail,
            )
        )

    revenge_opportunities = list(getattr(view, "revenge_opportunities", ()) or ())
    for revenge in revenge_opportunities:
        revenge_dict = revenge if isinstance(revenge, dict) else getattr(revenge, "to_dict", lambda: None)()
        if not isinstance(revenge_dict, dict):
            continue
        target_ref, target_xy, revenge_key, revenge_detail = _resolve_revenge_target(
            hero,
            revenge_dict,
            boss_encounters,
            enemies,
        )
        if target_ref is None or target_xy is None:
            continue
        rx, ry = target_xy
        d_tiles = _distance_tiles(hero, rx, ry)
        base = 24.0 + max(0.0, 18.0 - abs(d_tiles - 12.0))
        if getattr(target_ref, "boss_id", None) or getattr(target_ref, "boss_name", None):
            base += 4.0
        if getattr(hero, "hero_class", "") == "warrior":
            base += 2.0
        candidates.append(
            AmbientCandidate(
                motive="revenge_hero",
                target_key=revenge_key or _entity_key("revenge", target_ref),
                target_xy=(rx, ry),
                primitive="move_enemy",
                target_ref=target_ref,
                base_score=base,
                commit_ms=_commit_ms(hero, "revenge_hero", revenge_key or _entity_key("revenge", target_ref)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["revenge_hero"],
                cluster_key=_cluster_key(rx, ry),
                detail=revenge_detail,
            )
        )

    rest_target, rest_primitive = _pick_safe_rest_target(hero, castle, home, buildings)
    if rest_target is not None and rest_primitive == "going_home" and rest_target is not home:
        # WK161: a temple/castle/house that is not the hero's home is rested
        # AT (the generic going_home arrival resolved it to the home guild).
        rest_primitive = "rest_at_target"
    if rest_target is not None:
        rx, ry = _target_center(rest_target)
        d_tiles = _distance_tiles(hero, rx, ry)
        hp_pct = float(getattr(hero, "health_percent", 1.0) or 1.0)
        base = 12.0 + max(0.0, 18.0 - d_tiles)
        if hp_pct < 0.50:
            base += 14.0
        elif hp_pct < 0.80:
            base += 5.0
        candidates.append(
            AmbientCandidate(
                motive="safe_rest",
                target_key=_entity_key("rest", rest_target),
                target_xy=(rx, ry),
                primitive=rest_primitive,
                target_ref=rest_target,
                base_score=base,
                commit_ms=_commit_ms(hero, "safe_rest", _entity_key("rest", rest_target)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["safe_rest"],
                cluster_key=_cluster_key(rx, ry),
                detail=str(getattr(rest_target, "building_type", "rest")),
            )
        )

    social_target = _pick_social_target(hero, buildings)
    if social_target is not None:
        sx, sy = _target_center(social_target)
        d_tiles = _distance_tiles(hero, sx, sy)
        base = 8.0 + max(0.0, 12.0 - d_tiles)
        if _building_slug(social_target) == "inn" and float(getattr(hero, "gold", 0) or 0) >= 10.0:
            base += 3.0
        candidates.append(
            AmbientCandidate(
                motive="social_linger",
                target_key=_entity_key("social", social_target),
                target_xy=(sx, sy),
                primitive="get_drink" if _building_slug(social_target) == "inn" else "patrol",
                target_ref=social_target,
                base_score=base,
                commit_ms=_commit_ms(hero, "social_linger", _entity_key("social", social_target)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["social_linger"],
                cluster_key=_cluster_key(sx, sy),
                detail=str(getattr(social_target, "building_type", "social")),
            )
        )

    opportunity_target = _pick_opportunity_target(hero, buildings, view)
    if opportunity_target is not None:
        ox, oy = _target_center(opportunity_target)
        d_tiles = _distance_tiles(hero, ox, oy)
        base = 9.0 + max(0.0, 14.0 - d_tiles)
        if str(getattr(hero, "hero_class", "") or "") == "rogue":
            base += 4.0
        if float(getattr(hero, "gold", 0) or 0) >= 50.0:
            base += 2.0
        candidates.append(
            AmbientCandidate(
                motive="opportunity_check",
                target_key=_entity_key("opp", opportunity_target),
                target_xy=(ox, oy),
                primitive="patrol",
                target_ref=opportunity_target,
                base_score=base,
                commit_ms=_commit_ms(hero, "opportunity_check", _entity_key("opp", opportunity_target)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["opportunity_check"],
                cluster_key=_cluster_key(ox, oy),
                detail=str(getattr(opportunity_target, "building_type", "opportunity")),
            )
        )

    home_target = _pick_home_or_guild_target(hero, buildings, home)
    if home_target is not None:
        hx, hy = _target_center(home_target)
        d_tiles = _distance_tiles(hero, hx, hy)
        base = 8.0 + max(0.0, 16.0 - d_tiles)
        if getattr(hero, "damage_since_left_home", 0) >= 10:
            base += 4.0
        candidates.append(
            AmbientCandidate(
                motive="home_or_guild_time",
                target_key=_entity_key("home", home_target),
                target_xy=(hx, hy),
                primitive="going_home" if home_target is home or _building_slug(home_target) == "inn" else "patrol",
                target_ref=home_target,
                base_score=base,
                commit_ms=_commit_ms(hero, "home_or_guild_time", _entity_key("home", home_target)),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["home_or_guild_time"],
                cluster_key=_cluster_key(hx, hy),
                detail=str(getattr(home_target, "building_type", "home")),
            )
        )

    road_target = _pick_road_watch_point(hero, castle, buildings)
    if road_target is not None:
        rx, ry = road_target
        d_tiles = _distance_tiles(hero, rx, ry)
        base = 7.0 + max(0.0, 12.0 - abs(d_tiles - 6.0))
        candidates.append(
            AmbientCandidate(
                motive="road_watch",
                target_key=f"road:{int(rx)}:{int(ry)}",
                target_xy=(rx, ry),
                primitive="patrol",
                base_score=base,
                commit_ms=_commit_ms(hero, "road_watch", f"road:{int(rx)}:{int(ry)}"),
                cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["road_watch"],
                cluster_key=_cluster_key(rx, ry),
                detail="road waypoint",
            )
        )

    return candidates


def score_daily_life_candidate(
    ai: Any,
    hero: Any,
    candidate: AmbientCandidate,
    view: Any,
    *,
    now_ms: int | None = None,
    ignore_memory_penalties: bool = False,
) -> float:
    """Score one ambient candidate. Higher is better."""
    view = as_ai_view(view)
    now_ms = int(sim_now_ms() if now_ms is None else now_ms)
    mem = get_ambient_memory(hero)
    score = float(candidate.base_score)

    score += _CLASS_BIAS.get(str(getattr(hero, "hero_class", "") or ""), {}).get(candidate.motive, 0.0)
    score += _PERSONALITY_BIAS.get(str(getattr(hero, "personality", "") or ""), {}).get(candidate.motive, 0.0)

    hp_pct = float(getattr(hero, "health_percent", 1.0) or 1.0)
    if candidate.motive == "safe_rest":
        if hp_pct < 0.50:
            score += 20.0
        elif hp_pct < 0.80:
            score += 8.0
        else:
            score -= 2.0
    elif candidate.motive in {"monster_patrol", "wilderness_explore"} and hp_pct < 0.50:
        score -= 8.0
    elif candidate.motive == "rescue_hero":
        if hp_pct < 0.45:
            score -= 6.0
        elif hp_pct < 0.75:
            score += 4.0
        else:
            score += 10.0
    elif candidate.motive == "revenge_hero":
        if hp_pct < 0.60:
            score -= 10.0
        elif hp_pct < 0.80:
            score += 2.0
        else:
            score += 8.0
    elif candidate.motive in {"opportunity_check", "social_linger"} and hp_pct < 0.40:
        score -= 4.0

    if float(getattr(hero, "gold", 0) or 0) >= 50.0 and candidate.motive == "opportunity_check":
        score += 3.0
    if float(getattr(hero, "gold", 0) or 0) >= 10.0 and candidate.motive == "social_linger":
        score += 2.0

    # Distance shapers keep the motives visually distinct.
    dist_tiles = _distance_tiles(hero, *candidate.target_xy)
    if candidate.motive == "kingdom_roam":
        score += min(12.0, dist_tiles)
    elif candidate.motive == "wilderness_explore":
        score += min(18.0, dist_tiles)
    elif candidate.motive == "poi_scout":
        score += max(0.0, 12.0 - abs(dist_tiles - 8.0))
    elif candidate.motive == "monster_patrol":
        score += max(0.0, 14.0 - abs(dist_tiles - 10.0))
        if getattr(candidate.target_ref, "is_boss", False):
            score += 6.0
    elif candidate.motive == "safe_rest":
        score += max(0.0, 16.0 - dist_tiles)
    elif candidate.motive == "social_linger":
        score += max(0.0, 12.0 - dist_tiles)
    elif candidate.motive == "opportunity_check":
        score += max(0.0, 13.0 - dist_tiles)
    elif candidate.motive == "rescue_hero":
        score += max(0.0, 14.0 - abs(dist_tiles - 10.0))
    elif candidate.motive == "revenge_hero":
        score += max(0.0, 16.0 - abs(dist_tiles - 12.0))
    elif candidate.motive == "home_or_guild_time":
        score += max(0.0, 14.0 - dist_tiles)
    elif candidate.motive == "road_watch":
        score += max(0.0, 10.0 - abs(dist_tiles - 6.0))

    if not ignore_memory_penalties:
        recent_targets = dict(mem.get("target_cooldowns", {}) or {})
        recent_until = int(recent_targets.get(candidate.target_key, 0) or 0)
        if now_ms < recent_until:
            score -= 100.0

        motive_cooldowns = dict(mem.get("motive_cooldowns", {}) or {})
        motive_until = int(motive_cooldowns.get(candidate.motive, 0) or 0)
        if now_ms < motive_until:
            score -= 8.0

    if candidate.motive == "social_linger":
        # WK161 social linger that is social: heroes sharing this social spot
        # (heading there, dwelling there, or inside it) are company, not a
        # crowd — they are exempt from the crowding penalty, and those already
        # THERE add a small capped co-linger bonus. Unrelated heroes passing
        # through the cluster still spread the kingdom as before.
        score -= _crowding_penalty(candidate, hero, view, company_exempt=True, now_ms=now_ms)
        score += _co_linger_bonus(candidate, hero, view, now_ms=now_ms)
    else:
        score -= _crowding_penalty(candidate, hero, view)
    score += _stable_tiebreak(hero, candidate)
    return score


def _social_company_state(other: Any, candidate: AmbientCandidate, *, now_ms: int) -> str:
    """WK161: '' | 'heading' | 'present' — is ``other`` company at this social spot?"""
    ref = candidate.target_ref
    if _inside(other, ref):
        return "present"
    omem = _AMBIENT_MEMORY.get(_hero_key(other))
    if omem is None:
        return ""
    if (
        str(omem.get("active_motive", "") or "") == "social_linger"
        and str(omem.get("active_target_key", "") or "") == candidate.target_key
    ):
        return "heading"
    return ""


def _co_linger_bonus(candidate: AmbientCandidate, hero: Any, view: Any, *, now_ms: int) -> float:
    """WK161: +1.5 per other hero already at this social target, capped at +3."""
    bonus = 0.0
    for other in list(getattr(view, "heroes", ()) or ()):
        if other is hero or not getattr(other, "is_alive", True):
            continue
        if _social_company_state(other, candidate, now_ms=now_ms) == "present":
            bonus += _CO_LINGER_BONUS
            if bonus >= _CO_LINGER_BONUS_CAP:
                return _CO_LINGER_BONUS_CAP
    return bonus


def _find_active_ambient_candidate(candidates: list[AmbientCandidate], mem: dict[str, Any]) -> AmbientCandidate | None:
    active_motive = str(mem.get("active_motive", "") or "")
    active_target_key = str(mem.get("active_target_key", "") or "")
    if not active_motive or not active_target_key:
        return None
    for candidate in candidates:
        if candidate.motive == active_motive and candidate.target_key == active_target_key:
            return candidate
    return None


def _pick_best_ambient_candidate(
    ai: Any,
    hero: Any,
    view: Any,
    candidates: list[AmbientCandidate],
    *,
    now_ms: int,
    exclude: AmbientCandidate | None = None,
    motive: str | None = None,
    ignore_memory_penalties: bool = False,
) -> tuple[AmbientCandidate | None, float]:
    best: AmbientCandidate | None = None
    best_score = -1e9
    for candidate in candidates:
        if exclude is not None and candidate.motive == exclude.motive and candidate.target_key == exclude.target_key:
            continue
        if motive is not None and candidate.motive != motive:
            continue
        score = score_daily_life_candidate(
            ai,
            hero,
            candidate,
            view,
            now_ms=now_ms,
            ignore_memory_penalties=ignore_memory_penalties,
        )
        if score > best_score:
            best = candidate
            best_score = score
        elif best is not None and abs(score - best_score) < 1e-9 and candidate.target_key < best.target_key:
            best = candidate
            best_score = score
    return best, best_score


def _append_behavior_trace(
    mem: dict[str, Any],
    *,
    now_ms: int,
    from_motive: str,
    to_motive: str,
    reason: str,
    significance_delta: float,
    from_target_key: str = "",
    to_target_key: str = "",
) -> None:
    trace = list(mem.get("behavior_trace", []) or [])
    trace.append(
        {
            "t": int(now_ms),
            "from": str(from_motive or ""),
            "to": str(to_motive or ""),
            "reason": str(reason or ""),
            "significance_delta": round(float(significance_delta), 3),
            "from_target_key": str(from_target_key or ""),
            "to_target_key": str(to_target_key or ""),
        }
    )
    if len(trace) > _AMBIENT_TRACE_LIMIT:
        trace = trace[-_AMBIENT_TRACE_LIMIT:]
    mem["behavior_trace"] = trace


def _note_ambient_hold(mem: dict[str, Any], *, now_ms: int, reason: str, significance_delta: float) -> None:
    """WK161: count a hold and keep only the latest one (not in the trace)."""
    mem["hold_count"] = int(mem.get("hold_count", 0) or 0) + 1
    mem["last_hold"] = {
        "t": int(now_ms),
        "reason": str(reason or ""),
        "significance_delta": round(float(significance_delta), 3),
    }


def _finalize_ambient_selection(
    hero: Any,
    candidate: AmbientCandidate,
    *,
    now_ms: int,
    significance: float,
    previous_motive: str,
    previous_target_key: str,
    reason: str,
    significance_delta: float,
) -> None:
    mem = get_ambient_memory(hero)
    _write_ambient_memory(hero, candidate, now_ms=now_ms)
    if previous_motive or previous_target_key:
        if previous_motive != candidate.motive or previous_target_key != candidate.target_key:
            mem["switch_count"] = int(mem.get("switch_count", 0) or 0) + 1
    mem["last_switch_ms"] = int(now_ms)
    mem["active_significance"] = round(float(significance), 3)
    _append_behavior_trace(
        mem,
        now_ms=now_ms,
        from_motive=previous_motive,
        to_motive=candidate.motive,
        reason=reason,
        significance_delta=significance_delta,
        from_target_key=previous_target_key,
        to_target_key=candidate.target_key,
    )


def _continue_ambient_behavior(
    ai: Any,
    hero: Any,
    view: Any,
    candidate: AmbientCandidate,
    *,
    now_ms: int,
    current_significance: float,
    significance_delta: float,
    reason: str,
) -> bool:
    mem = get_ambient_memory(hero)
    if not _reapply_ambient_target(ai, hero, view, mem, now_ms=now_ms):
        return False
    mem["active_significance"] = round(float(current_significance), 3)
    # WK161: holds are counted, never traced — the bounded trace is reserved
    # for real transitions (it used to be flooded by repeated holds).
    _note_ambient_hold(mem, now_ms=now_ms, reason=reason, significance_delta=significance_delta)
    _record_ambient_decision(
        ai,
        hero,
        action=candidate.motive,
        reason=f"daily life hold: {candidate.motive} -> {candidate.detail or candidate.primitive} ({reason})",
        intent=getattr(hero, "intent", "idle") or "idle",
        inputs_summary={
            "motive": candidate.motive,
            "target_key": candidate.target_key,
            "target_xy": tuple(round(float(v), 3) for v in candidate.target_xy),
            "current_significance": round(float(current_significance), 3),
            "significance_delta": round(float(significance_delta), 3),
            "last_switch_ms": int(mem.get("last_switch_ms", 0) or 0),
            "switch_count": int(mem.get("switch_count", 0) or 0),
        },
        now_ms=now_ms,
    )
    return True


def _mark_trip_issued(hero: Any, mem: dict[str, Any]) -> None:
    """WK167: record the destination actually published to the hero.

    ``route_to_building`` publishes an adjacent-tile center rather than the
    candidate's building-center ``target_xy``, so arrival must be checked
    against what the hero was really sent to (mirrors movement's generic
    <=1.5-tile arrival branch).
    """
    tp = getattr(hero, "target_position", None)
    if isinstance(tp, (tuple, list)) and len(tp) == 2:
        mem["trip_issued"] = True
        mem["issued_target_position"] = (float(tp[0]), float(tp[1]))
    else:
        mem["trip_issued"] = False
        mem["issued_target_position"] = None


def _ambient_trip_arrived(hero: Any, mem: dict[str, Any]) -> bool:
    """WK167 arrival test, widened in WK161 to the ACTUAL target building.

    Arrived = within movement's 1.5-tile arrival radius of the destination
    published to the hero (WK167), OR inside the target building (drink/rest
    visits), OR within the building's footprint reach (an IDLE hero standing
    at the wall of its target building has arrived even if the exact
    adjacent-tile waypoint was cleared a step early).
    """
    target_xy = mem.get("active_target_xy")
    # WK170c: the stall detector (stuck_recovery) declared this trip reached as
    # close as the map allows (goal inside a footprint / unwalkable). Honored
    # only while the hero is still where that was declared.
    stall_xy = mem.get("arrived_unreachable_xy")
    if isinstance(stall_xy, (tuple, list)) and len(stall_xy) == 2:
        if _distance_tiles(hero, float(stall_xy[0]), float(stall_xy[1])) <= _AMBIENT_ARRIVAL_RADIUS_TILES:
            return True
    dest = mem.get("issued_target_position")
    if not (isinstance(dest, (tuple, list)) and len(dest) == 2):
        dest = target_xy
    if _distance_tiles(hero, float(dest[0]), float(dest[1])) <= _AMBIENT_ARRIVAL_RADIUS_TILES:
        return True
    ref = mem.get("active_target_ref", None)
    if ref is None:
        return False
    if getattr(hero, "is_inside_building", False) and getattr(hero, "inside_building", None) is ref:
        return True
    if getattr(ref, "building_type", None) is None or getattr(ref, "is_lair", False):
        return False
    size = getattr(ref, "size", None)
    try:
        half_tiles = max(float(size[0]), float(size[1])) / 2.0
    except (TypeError, ValueError, IndexError):
        half_tiles = 0.5
    cx, cy = _target_center(ref)
    return _distance_tiles(hero, cx, cy) <= half_tiles + _AMBIENT_ARRIVAL_RADIUS_TILES


def _dwell_ms(hero: Any, motive: str, target_key: str, visit_n: int) -> int:
    """WK161: deterministic 6-12 s dwell for an arrived ambient trip (no RNG)."""
    lo, hi = _DWELL_RANGE_MS.get(motive, (6_000, 12_000))
    salt = zlib.crc32(f"{_hero_key(hero)}:dwell:{motive}:{target_key}:{int(visit_n)}".encode("utf-8"))
    return int(lo + salt % max(1, (hi - lo + 1)))


def _arrival_payoff(
    view: Any,
    hero: Any,
    *,
    motive: str,
    primitive: str,
    ref: Any,
    target_key: str,
    visit_n: int,
) -> tuple[str, int]:
    """WK161: the timed payoff AT the actual target. Returns (kind, dwell_ms).

    * drink / inn rest / home rest: the arrival handler already performs the
      payoff inside the building — the visit itself is the dwell (remaining
      ``inside_timer`` while still inside, else nothing extra).
    * rest motives at a temple / castle / house that is not home: a wounded
      hero rests INSIDE that building (standard heal contract; the castle
      also takes the hero's taxes, as the direct-prompt castle rest does).
    * browsing and company: an actual timed visit, without buying anything.
    * outdoor activities: a deterministic 6-12 s dwell at the target.
    """
    inside = bool(getattr(hero, "is_inside_building", False))
    inside_ref = getattr(hero, "inside_building", None) if inside else None
    if primitive in _INSIDE_PAYOFF_PRIMITIVES:
        if inside_ref is not None and (ref is None or inside_ref is ref):
            remaining = int(max(0.0, float(getattr(hero, "inside_timer", 0.0) or 0.0)) * 1000.0)
            return ("drink" if primitive == "get_drink" else "inside_visit", remaining)
        return ("visit_done", 0)
    dwell_ms = _dwell_ms(hero, motive, target_key, visit_n)
    if motive not in _BUILDING_VISITS:
        return ("linger", dwell_ms)
    slug = _building_slug(ref)
    rest_here = (motive in {"safe_rest", "home_or_guild_time"}
                 and slug in _REST_AT_TARGET_SLUGS
                 and getattr(hero, "hp", 0) < getattr(hero, "max_hp", 0))
    # A stalled trip can be consumed far from the building. Never teleport the
    # hero into it or advertise a visit after the door has closed.
    if (inside or not building_open_for_visit(hero, ref, shelter=rest_here)
            or not any(b is ref for b in getattr(view, "buildings", ()))
            or not at_building(hero, ref)):
        return ("unavailable", 0)
    if rest_here:
        starter = getattr(hero, "start_resting_at_building", None)
        if callable(starter) and starter(ref):
            if slug == "castle":
                transfer = getattr(hero, "transfer_taxes_to_home", None)
                if callable(transfer):
                    transfer()
            return ("rest", 0)
        return ("unavailable", 0)
    hero.enter_building_briefly(ref, duration_sec=dwell_ms / 1000.0)
    return ("inside_visit", dwell_ms)


def _inside(hero: Any, building: Any) -> bool:
    return (building is not None and getattr(hero, "is_alive", True)
            and getattr(hero, "is_inside_building", False)
            and getattr(hero, "inside_building", None) is building)


def arrive_for_visit(ai: Any, hero: Any, view: Any) -> bool:
    """Finish an indoor patrol trip before the next idle decision can replace it."""
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    if (not mem or mem.get("active_motive") not in _BUILDING_VISITS
            or mem.get("issued_target_position") != hero.target_position
            or mem.get("active_primitive") in _INSIDE_PAYOFF_PRIMITIVES):
        return False
    ref = mem.get("active_target_ref")
    if ref is not None and not at_building(hero, ref) and hero.distance_to(*hero.target_position) > TILE_SIZE / 4:
        return True  # Keep walking to the door, even within the normal patrol arrival radius.
    hero.target_position = None
    hero.state = HeroState.IDLE
    return _consume_arrived_ambient_trip(ai, hero, mem, now_ms=int(sim_now_ms()), view=view)


def _consume_arrived_ambient_trip(ai: Any, hero: Any, mem: dict[str, Any], *, now_ms: int, view: Any = None) -> bool:
    """WK167 flicker fix: consume a published ambient trip that has arrived.

    movement.handle_moving's generic arrival branch clears the hero to IDLE
    (``target_position=None``) without consuming the ambient trip; without
    this consume step daily_life re-issued the identical destination on the
    next idle tick (IDLE<->MOVING up to 60x/s — see
    .cursor/plans/evidence/wk155_m3_investigation/). On arrival we mark the
    trip visited: refresh the target/motive cooldowns from arrival time,
    clear the active trip and start a short linger at the destination.
    Draw-neutral: no RNG is consumed here, and nothing below runs before the
    6s digest activation gate in ``try_daily_life``.

    WK161: the linger is now the arrival DWELL — a timed payoff at the actual
    target (see ``_arrival_payoff``): 6-12 s deterministic, rest INSIDE a
    temple/castle/house for wounded heroes, the inside drink/rest visit for
    inn/home trips, and a paired social bark when a friend is already there.
    """
    if not bool(mem.get("trip_issued", False)):
        return False
    motive = str(mem.get("active_motive", "") or "")
    target_xy = mem.get("active_target_xy")
    if not motive or not isinstance(target_xy, (tuple, list)) or len(target_xy) != 2:
        return False
    if getattr(hero, "state", None) != HeroState.IDLE:
        return False
    # Movement still owns an en-route hero; only an arrival (or a cleared
    # destination at the goal) is consumed here.
    if getattr(hero, "target_position", None):
        return False
    if not _ambient_trip_arrived(hero, mem):
        return False

    target_key = str(mem.get("active_target_key", "") or "")
    primitive = str(mem.get("active_primitive", "") or "")
    ref = mem.get("active_target_ref", None)
    detail = str(mem.get("active_detail", "") or "")
    cooldown_ms = int(_MOTIVE_TARGET_COOLDOWN_MS.get(motive, _RECENT_TARGET_COOLDOWN_MS))
    cooldowns = dict(mem.get("target_cooldowns", {}) or {})
    if target_key:
        cooldowns[target_key] = int(now_ms + cooldown_ms)
    motive_cooldowns = dict(mem.get("motive_cooldowns", {}) or {})
    motive_cooldowns[motive] = int(now_ms + cooldown_ms)
    visit_n = int(mem.get("visit_count", 0) or 0) + 1
    # Drop the residual pure-destination task dict so the dwelling hero reads
    # as cleanly idle. Task dicts with dedicated arrival/interaction handlers
    # (visit_poi, going_home, rest_inn, get_drink, ...) are left untouched.
    tgt = getattr(hero, "target", None)
    if isinstance(tgt, dict) and str(tgt.get("type", "") or "") in {"patrol", "explore_frontier"}:
        hero.target = None
    payoff_kind, dwell_ms = _arrival_payoff(
        view, hero, motive=motive, primitive=primitive, ref=ref, target_key=target_key, visit_n=visit_n,
    )
    partner = None
    if motive == "social_linger" and _inside(hero, ref):
        partner = min((other for other in view.heroes if other is not hero and _inside(other, ref)),
                      key=_hero_key, default=None)
    mem.update(
        {
            "active_motive": "",
            "active_target_key": "",
            "active_target_xy": None,
            "active_target_ref": None,
            "active_primitive": "",
            "active_detail": "",
            "commit_until_ms": 0,
            "active_significance": 0.0,
            "trip_issued": False,
            "issued_target_position": None,
            "arrived_unreachable_xy": None,
            "linger_until_ms": int(now_ms + max(0, int(dwell_ms))),
            "target_cooldowns": cooldowns,
            "motive_cooldowns": motive_cooldowns,
            "visit_count": visit_n,
            "dwell_motive": motive,
            "dwell_target_key": target_key,
            "dwell_target_ref": ref,
            "dwell_detail": detail,
            "dwell_primitive": primitive,
            "dwell_kind": payoff_kind,
            "dwell_started_ms": int(now_ms),
            "dwell_partner": str(getattr(partner, "name", "") or "") if partner is not None else "",
            "dwell_partner_ref": partner,
        }
    )
    _append_behavior_trace(
        mem,
        now_ms=now_ms,
        from_motive=motive,
        to_motive=motive,
        reason="arrived_consume",
        significance_delta=0.0,
        from_target_key=target_key,
        to_target_key=target_key,
    )
    if payoff_kind != "rest":
        _set_ambient_intent(ai, hero, "idle")
    _record_ambient_decision(
        ai,
        hero,
        action=motive,
        reason=f"daily life: arrived at {motive} destination; {payoff_kind}",
        intent=getattr(hero, "intent", "idle") or "idle",
        inputs_summary={
            "motive": motive,
            "target_key": target_key,
            "target_xy": tuple(round(float(v), 3) for v in target_xy),
            "linger_until_ms": int(mem.get("linger_until_ms", 0) or 0),
            "payoff": payoff_kind,
        },
        now_ms=now_ms,
    )
    # Arrival barks only where the payoff is worth announcing: a friend to
    # share the spot with, or rest finally taken AT a temple/castle/house.
    if partner is not None or payoff_kind == "rest":
        phrase, bark = _motive_phrases(
            motive, primitive, ref, detail, phase="dwell", hero=hero,
            partner_name=str(getattr(partner, "name", "") or "") if partner is not None else "",
            payoff=payoff_kind,
        )
        _emit_motive_event(
            view, hero, mem, motive=motive, from_motive=motive, phase="dwell", phrase=phrase, bark=bark,
            reason="paired_dwell" if partner is not None else "rest_at_target", target_key=target_key,
            now_ms=now_ms, partner=partner,
        )
    return True


def _ambient_linger_active(hero: Any, mem: dict[str, Any], *, now_ms: int) -> bool:
    """WK167: hold an arrived hero at its destination for the linger window."""
    if str(mem.get("active_motive", "") or ""):
        return False
    if now_ms >= int(mem.get("linger_until_ms", 0) or 0):
        return False
    if mem.get("dwell_kind") in {"inside_visit", "drink"} and not _inside(hero, mem.get("dwell_target_ref")):
        return False
    if getattr(hero, "state", None) != HeroState.IDLE:
        return False
    hp_pct = float(getattr(hero, "health_percent", 1.0) or 1.0)
    if hp_pct <= _CRITICAL_HEALTH_BYPASS_PCT:
        # Critically hurt heroes break the linger so safe_rest can be chosen.
        return False
    return True


def _inside_timed_visit(hero: Any) -> bool:
    """WK161: IDLE inside a building with a running visit timer (drink etc.)."""
    if not getattr(hero, "is_inside_building", False):
        return False
    if getattr(hero, "state", None) != HeroState.IDLE:
        return False
    try:
        return float(getattr(hero, "inside_timer", 0.0) or 0.0) > 0.0
    except (TypeError, ValueError):
        return False


def hold_indoor_visit(ai: Any, hero: Any, view: Any) -> bool:
    """Let the visit timer finish before assigning outdoor work or combat."""
    if hero.state != HeroState.SHOPPING and not _inside_timed_visit(hero):
        return False
    building = hero.inside_building
    if getattr(building, "is_under_attack", False):
        hero.pop_out_of_building()
        return True
    # The Inn has a dedicated arrival handler. Consume its ambient trip once
    # inside so the activity and companions match the room during the drink.
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    if mem and mem.get("active_primitive") == "get_drink" and mem.get("active_target_ref") is building:
        _consume_arrived_ambient_trip(ai, hero, mem, now_ms=int(sim_now_ms()), view=view)
    return True


def _active_target_still_valid(mem: dict[str, Any]) -> bool:
    """WK161: cheap liveness read for the throttled hold path (no scoring).

    A destroyed building / dead enemy / depleted POI forces a real evaluation
    so a hold never re-publishes a trip to something that no longer exists.
    """
    ref = mem.get("active_target_ref", None)
    if ref is None:
        return True
    if getattr(ref, "is_depleted", False):
        return False
    if hasattr(ref, "hp"):
        try:
            if float(getattr(ref, "hp", 1) or 0) <= 0:
                return False
        except (TypeError, ValueError):
            return False
    if hasattr(ref, "is_alive") and not bool(getattr(ref, "is_alive", True)):
        return False
    return True


def _ambient_trip_expired(mem: dict[str, Any], *, now_ms: int) -> bool:
    """WK161: commit_until_ms honored as the trip's expiry (plus fixed grace)."""
    commit_until = int(mem.get("commit_until_ms", 0) or 0)
    if commit_until <= 0 or not str(mem.get("active_motive", "") or ""):
        return False
    return int(now_ms) >= commit_until + _AMBIENT_TRIP_EXPIRY_GRACE_MS


def _expire_ambient_trip(ai: Any, hero: Any, mem: dict[str, Any], *, now_ms: int, reason: str = "commit_expired") -> None:
    """WK161: abandon an overdue (or lost) trip: cool its target, clear it, trace it."""
    motive = str(mem.get("active_motive", "") or "")
    target_key = str(mem.get("active_target_key", "") or "")
    cooldowns = dict(mem.get("target_cooldowns", {}) or {})
    if target_key:
        cooldowns[target_key] = int(now_ms + int(_MOTIVE_TARGET_COOLDOWN_MS.get(motive, _RECENT_TARGET_COOLDOWN_MS)))
    mem.update(
        {
            "active_motive": "",
            "active_target_key": "",
            "active_target_xy": None,
            "active_target_ref": None,
            "active_primitive": "",
            "active_detail": "",
            "commit_until_ms": 0,
            "active_significance": 0.0,
            "trip_issued": False,
            "issued_target_position": None,
            "arrived_unreachable_xy": None,
            "target_cooldowns": cooldowns,
        }
    )
    _append_behavior_trace(
        mem,
        now_ms=now_ms,
        from_motive=motive,
        to_motive="",
        reason=reason,
        significance_delta=0.0,
        from_target_key=target_key,
        to_target_key="",
    )
    _record_ambient_decision(
        ai,
        hero,
        action=motive or "daily_life",
        reason=(
            f"daily life: gave up on {motive} (commitment expired before arrival)"
            if reason == "commit_expired" else f"daily life: dropped {motive} ({reason})"
        ),
        intent=getattr(hero, "intent", "idle") or "idle",
        inputs_summary={"motive": motive, "target_key": target_key},
        now_ms=now_ms,
    )


def _hold_without_evaluation(ai: Any, hero: Any, view: Any, mem: dict[str, Any], *, now_ms: int) -> bool:
    """WK161: re-publish the live trip between throttled evaluations.

    No candidate enumeration, no scoring, no RNG, no trace entry — the hold is
    counted in ``hold_count``/``last_hold`` only.
    """
    if not _reapply_ambient_target(ai, hero, view, mem, now_ms=now_ms):
        return False
    _note_ambient_hold(mem, now_ms=now_ms, reason="throttled_hold", significance_delta=0.0)
    return True


def try_daily_life(ai: Any, hero: Any, view: Any) -> bool:
    """Choose or continue a deterministic ambient daily-life activity."""
    view = as_ai_view(view)
    if getattr(hero, "is_captured", False) or getattr(hero, "state", None) == HeroState.CAPTURED:
        return False
    now_ms = int(sim_now_ms())

    # Digest-safe activation gate: keep WK67's first few sim-seconds byte-stable
    # while the new ambient layer warms up later in play.
    if now_ms < _DIGEST_ACTIVATION_GATE_MS:
        return False

    # Never step on live bounty commitments.
    if getattr(hero, "target", None) and isinstance(getattr(hero, "target", None), dict):
        if getattr(hero.target, "get", lambda *_: None)("type") == "bounty":
            from ai.behaviors import bounty_pursuit

            if bounty_pursuit.bounty_commitment_active(hero, view, now_ms=now_ms):
                return False

    # WK161: an active quest-chain assignee has a job — no daily-life errands
    # (an Inn trip between legs used to walk the scout home). The task router
    # puts it straight back on its leg; resupply/survival use the chain moment.
    chains = getattr(view, "quest_chains", ()) or ()
    if chains:
        from ai.quest_chain_context import assigned_active_chain

        if assigned_active_chain(hero, chains) is not None:
            return False

    mem = get_ambient_memory(hero)

    # WK167 flicker fix: consume a published ambient trip that reached (or was
    # cleared at) its destination instead of re-issuing the identical
    # destination, then dwell at the visited spot (WK161: timed payoff).
    if _consume_arrived_ambient_trip(ai, hero, mem, now_ms=now_ms, view=view):
        return True
    # WK161: a hero inside a building on a timed visit (drink/shop) is mid-
    # payoff — ambient never re-routes it from inside (that re-issue is what
    # let rich heroes loop drink after drink without ever leaving the Inn).
    if _inside_timed_visit(hero):
        return True
    if _ambient_linger_active(hero, mem, now_ms=now_ms):
        return True

    # WK161 ambient throttle: alternatives are re-scored at most ~1/s. Between
    # evaluations a live trip is simply re-published (hold, not traced) and a
    # hero that found nothing worth doing falls straight through to patrol.
    # Critically hurt heroes always re-score (urgent safety bypass below).
    hp_now = float(getattr(hero, "health_percent", 1.0) or 1.0)
    if hp_now > _CRITICAL_HEALTH_BYPASS_PCT:
        if str(mem.get("active_motive", "") or ""):
            if (
                now_ms < int(mem.get("next_eval_ms", 0) or 0)
                and not _ambient_trip_expired(mem, now_ms=now_ms)
                and _active_target_still_valid(mem)
            ):
                if _hold_without_evaluation(ai, hero, view, mem, now_ms=now_ms):
                    return True
        elif now_ms < int(mem.get("no_pick_until_ms", 0) or 0):
            return False
    mem["next_eval_ms"] = int(now_ms + _AMBIENT_EVAL_INTERVAL_MS)
    mem["eval_count"] = int(mem.get("eval_count", 0) or 0) + 1

    candidates = build_daily_life_candidates(ai, hero, view, now_ms=now_ms)
    if not candidates:
        mem["no_pick_until_ms"] = int(now_ms + _AMBIENT_EVAL_INTERVAL_MS)
        return False

    current = _find_active_ambient_candidate(candidates, mem)
    # WK161: commit_until_ms is now an enforced deadline. A trip still being
    # re-published (hero IDLE short of its target) past its commitment window
    # plus a fixed grace is abandoned — target cooled, motive re-decided —
    # instead of being held forever toward a blocked/unreachable spot. Hurt
    # heroes keep the urgent-safety path below.
    if current is not None and hp_now > _CRITICAL_HEALTH_BYPASS_PCT and _ambient_trip_expired(mem, now_ms=now_ms):
        _expire_ambient_trip(ai, hero, mem, now_ms=now_ms)
        current = None
    elif current is None and str(mem.get("active_motive", "") or ""):
        # WK161: the remembered trip is no longer a candidate (target gone /
        # out of range / superseded) — drop it so memory (and the hero panel)
        # never keeps claiming a destination the hero abandoned.
        _expire_ambient_trip(ai, hero, mem, now_ms=now_ms, reason="trip_lost")
    if current is None:
        best, best_score = _pick_best_ambient_candidate(ai, hero, view, candidates, now_ms=now_ms)
        if best is None or best_score < 5.0:
            mem["no_pick_until_ms"] = int(now_ms + _AMBIENT_EVAL_INTERVAL_MS)
            return False
        _apply_ambient_candidate(
            ai,
            hero,
            view,
            best,
            now_ms=now_ms,
            significance=best_score,
            previous_motive=str(mem.get("active_motive", "") or ""),
            previous_target_key=str(mem.get("active_target_key", "") or ""),
            reason="initial_selection",
            significance_delta=0.0,
        )
        return True

    current_score = score_daily_life_candidate(
        ai,
        hero,
        current,
        view,
        now_ms=now_ms,
        ignore_memory_penalties=True,
    )
    best, best_score = _pick_best_ambient_candidate(ai, hero, view, candidates, now_ms=now_ms, exclude=current)

    hp_pct = float(getattr(hero, "health_percent", 1.0) or 1.0)
    if hp_pct <= _CRITICAL_HEALTH_BYPASS_PCT:
        if current.motive == "safe_rest":
            return _continue_ambient_behavior(
                ai,
                hero,
                view,
                current,
                now_ms=now_ms,
                current_significance=current_score,
                significance_delta=0.0,
                reason="urgent_safety_hold",
            )
        urgent_candidate, urgent_score = _pick_best_ambient_candidate(
            ai,
            hero,
            view,
            candidates,
            now_ms=now_ms,
            motive="safe_rest",
            ignore_memory_penalties=True,
        )
        if urgent_candidate is not None and urgent_candidate.target_key != current.target_key:
            _apply_ambient_candidate(
                ai,
                hero,
                view,
                urgent_candidate,
                now_ms=now_ms,
                significance=urgent_score,
                previous_motive=current.motive,
                previous_target_key=current.target_key,
                reason="urgent_safety_bypass",
                significance_delta=urgent_score - current_score,
            )
            return True

    if best is not None:
        dwell_ms = int(now_ms) - int(mem.get("last_switch_ms", 0) or 0)
        significance_delta = float(best_score - current_score)
        if significance_delta >= _AMBIENT_SWITCH_THRESHOLD and dwell_ms >= _AMBIENT_MIN_DWELL_MS:
            _apply_ambient_candidate(
                ai,
                hero,
                view,
                best,
                now_ms=now_ms,
                significance=best_score,
                previous_motive=current.motive,
                previous_target_key=current.target_key,
                reason="significance_overwhelm",
                significance_delta=significance_delta,
            )
            return True
        hold_reason = "commit_hold" if now_ms < int(mem.get("commit_until_ms", 0) or 0) else "hysteresis_hold"
        return _continue_ambient_behavior(
            ai,
            hero,
            view,
            current,
            now_ms=now_ms,
            current_significance=current_score,
            significance_delta=significance_delta,
            reason=hold_reason,
        )

    return _continue_ambient_behavior(
        ai,
        hero,
        view,
        current,
        now_ms=now_ms,
        current_significance=current_score,
        significance_delta=0.0,
        reason="stable_hold",
    )


def _apply_ambient_target(ai: Any, hero: Any, view: Any, candidate: AmbientCandidate) -> None:
    view = as_ai_view(view)
    buildings = list(getattr(view, "buildings", ()) or ())
    world = getattr(view, "world", None)
    target_ref = candidate.target_ref

    if candidate.motive == "wilderness_explore":
        hero.set_target_position(*candidate.target_xy)
        hero.target = {"type": "explore_frontier"}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")
    elif candidate.motive == "poi_scout":
        hero.set_target_position(*candidate.target_xy)
        hero.target = {"type": "visit_poi", "poi": target_ref}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")
    elif candidate.motive == "monster_patrol":
        hero.set_target_position(*candidate.target_xy)
        hero.target = target_ref
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "engaging_enemy" if getattr(target_ref, "is_alive", False) else "idle")
    elif candidate.motive == "rescue_hero":
        if target_ref is not None and _building_slug(target_ref) in {"castle", "inn", "house", "herald_post", "marketplace", "blacksmith", "trading_post"}:
            route_to_building(hero, world, buildings, target_ref)
        else:
            hero.set_target_position(*candidate.target_xy)
        hero.target = {
            "type": "visit_poi",
            "rescue_id": candidate.target_key,
            "target_location": candidate.detail,
            "target_ref": target_ref,
        }
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")
    elif candidate.motive == "revenge_hero":
        hero.target = target_ref
        hero.set_target_position(*candidate.target_xy)
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "engaging_enemy")
    elif candidate.motive == "safe_rest":
        if target_ref is not None:
            route_to_building(hero, world, buildings, target_ref)
        if _building_slug(target_ref) == "inn":
            hero.target = {"type": "rest_inn", "inn": target_ref}
        elif candidate.primitive == "rest_at_target":
            # WK161: walk to the ACTUAL rest target; the arrival-consume payoff
            # rests the hero there (see _arrival_payoff) instead of the
            # going_home arrival teleporting it into its home guild.
            hero.target = {"type": "patrol"}
        else:
            hero.target = {"type": "going_home"}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "returning_to_safety")
    elif candidate.motive == "social_linger":
        if target_ref is not None:
            route_to_building(hero, world, buildings, target_ref)
        if _building_slug(target_ref) == "inn":
            hero.target = {"type": "get_drink", "inn": target_ref}
        else:
            hero.target = {"type": "patrol"}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")
    elif candidate.motive == "opportunity_check":
        if target_ref is not None:
            route_to_building(hero, world, buildings, target_ref)
        hero.target = {"type": "patrol"}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")
    elif candidate.motive == "home_or_guild_time":
        if target_ref is not None:
            route_to_building(hero, world, buildings, target_ref)
        if target_ref is hero.home_building:
            hero.target = {"type": "going_home"}
            _set_ambient_intent(ai, hero, "returning_to_safety")
        elif _building_slug(target_ref) == "inn":
            hero.target = {"type": "rest_inn", "inn": target_ref}
            _set_ambient_intent(ai, hero, "returning_to_safety")
        else:
            hero.target = {"type": "patrol"}
            _set_ambient_intent(ai, hero, "idle")
        hero.state = HeroState.MOVING
    elif candidate.motive == "road_watch":
        hero.set_target_position(*candidate.target_xy)
        hero.target = {"type": "patrol"}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")
    else:  # kingdom_roam
        if target_ref is not None:
            route_to_building(hero, world, buildings, target_ref)
        hero.target = {"type": "patrol"}
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "idle")

def _apply_ambient_candidate(
    ai: Any,
    hero: Any,
    view: Any,
    candidate: AmbientCandidate,
    *,
    now_ms: int,
    significance: float,
    previous_motive: str,
    previous_target_key: str,
    reason: str,
    significance_delta: float,
) -> None:
    _apply_ambient_target(ai, hero, view, candidate)
    # WK167: remember the destination actually published to the hero so the
    # arrival-consume check matches movement's arrival test exactly.
    _mark_trip_issued(hero, get_ambient_memory(hero))
    # WK161 legacy-dice fold: an ambient Inn drink / POI visit also starts the
    # matching 60 s legacy-roll cooldown (one drink cadence, whichever source).
    _stamp_fold_cooldowns(get_ambient_memory(hero), candidate, now_ms=now_ms)
    _finalize_ambient_selection(
        hero,
        candidate,
        now_ms=now_ms,
        significance=significance,
        previous_motive=previous_motive,
        previous_target_key=previous_target_key,
        reason=reason,
        significance_delta=significance_delta,
    )
    mem = get_ambient_memory(hero)
    _record_ambient_decision(
        ai,
        hero,
        action=candidate.motive,
        reason=f"daily life: {candidate.motive} -> {candidate.detail or candidate.primitive} ({reason})",
        intent=getattr(hero, "intent", "idle") or "idle",
        inputs_summary={
            "motive": candidate.motive,
            "target_key": candidate.target_key,
            "target_xy": tuple(round(float(v), 3) for v in candidate.target_xy),
            "commit_until_ms": int(now_ms + int(candidate.commit_ms)),
            "active_significance": round(float(significance), 3),
            "significance_delta": round(float(significance_delta), 3),
            "last_switch_ms": int(mem.get("last_switch_ms", 0) or 0),
            "switch_count": int(mem.get("switch_count", 0) or 0),
        },
        now_ms=now_ms,
    )
    # WK161: real switch -> motive_changed (holds never reach this function).
    _announce_switch(
        view, hero, candidate, previous_motive=previous_motive, previous_target_key=previous_target_key,
        reason=reason, now_ms=now_ms,
    )


def _stamp_fold_cooldowns(mem: dict[str, Any], candidate: AmbientCandidate, *, now_ms: int) -> None:
    if candidate.primitive == "get_drink":
        mem["drink_roll_until_ms"] = int(now_ms + _LEGACY_DICE_COOLDOWN_MS)
    elif candidate.motive == "poi_scout":
        mem["poi_roll_until_ms"] = int(now_ms + _LEGACY_DICE_COOLDOWN_MS)


def _reapply_ambient_target(ai: Any, hero: Any, view: Any, mem: dict[str, Any], *, now_ms: int) -> bool:
    motive = str(mem.get("active_motive", "") or "")
    target_xy = mem.get("active_target_xy")
    target_ref = mem.get("active_target_ref", None)
    primitive = str(mem.get("active_primitive", "") or "")
    if not motive or not isinstance(target_xy, (tuple, list)) or len(target_xy) != 2:
        return False
    if motive in {"monster_patrol", "revenge_hero"} and target_ref is not None:
        if hasattr(target_ref, "enemy_type") or getattr(target_ref, "is_lair", False):
            if not same_layer(hero, target_ref):
                return False
    if motive == "revenge_hero" and target_ref is not None and not getattr(target_ref, "is_alive", False):
        return False
    if primitive in {"going_home", "rest_inn", "get_drink", "patrol", "rest_at_target"} and target_ref is not None:
        buildings = list(getattr(view, "buildings", ()) or ())
        world = getattr(view, "world", None)
        route_to_building(hero, world, buildings, target_ref)
    elif motive == "rescue_hero" and target_ref is not None:
        buildings = list(getattr(view, "buildings", ()) or ())
        world = getattr(view, "world", None)
        if _building_slug(target_ref) in {"castle", "inn", "house", "herald_post", "marketplace", "blacksmith", "trading_post"}:
            route_to_building(hero, world, buildings, target_ref)
            hero.target = {
                "type": "visit_poi",
                "rescue_id": str(mem.get("active_target_key", "") or ""),
                "target_location": str(getattr(target_ref, "name", "") or getattr(target_ref, "display_name", "") or ""),
                "target_ref": target_ref,
            }
        else:
            hero.set_target_position(float(target_xy[0]), float(target_xy[1]))
            hero.target = {
                "type": "visit_poi",
                "rescue_id": str(mem.get("active_target_key", "") or ""),
                "target_location": str(getattr(target_ref, "name", "") or getattr(target_ref, "display_name", "") or ""),
                "target_ref": target_ref,
            }
    elif motive == "revenge_hero" and target_ref is not None:
        hero.target = target_ref
        hero.set_target_position(float(target_xy[0]), float(target_xy[1]))
    else:
        hero.set_target_position(float(target_xy[0]), float(target_xy[1]))
    if motive in {"safe_rest", "home_or_guild_time"}:
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "returning_to_safety")
    elif motive == "revenge_hero":
        hero.state = HeroState.MOVING
        _set_ambient_intent(ai, hero, "engaging_enemy")
    else:
        hero.state = HeroState.MOVING
    # WK167: re-publication is also an issue event (route_to_building can pick
    # a fresh adjacent tile); track the destination the hero was just given.
    _mark_trip_issued(hero, mem)
    ai._debug_log(f"{hero.name} -> continuing ambient {motive}")
    return True


def _write_ambient_memory(hero: Any, candidate: AmbientCandidate, *, now_ms: int) -> None:
    mem = get_ambient_memory(hero)
    commit_until = int(now_ms + int(candidate.commit_ms))
    cooldowns = dict(mem.get("target_cooldowns", {}) or {})
    cooldowns[candidate.target_key] = int(now_ms + int(candidate.cooldown_ms))
    motive_cooldowns = dict(mem.get("motive_cooldowns", {}) or {})
    motive_cooldowns[candidate.motive] = int(now_ms + int(candidate.cooldown_ms))
    motive_counts = dict(mem.get("motive_counts", {}) or {})
    motive_counts[candidate.motive] = int(motive_counts.get(candidate.motive, 0) or 0) + 1
    mem.update(
        {
            "active_motive": candidate.motive,
            "active_target_key": candidate.target_key,
            "active_target_xy": tuple(float(v) for v in candidate.target_xy),
            "active_target_ref": candidate.target_ref,
            "active_primitive": candidate.primitive,
            "active_detail": candidate.detail,
            "active_source": "",
            "commit_until_ms": commit_until,
            "arrived_unreachable_xy": None,  # WK170c: fresh trip, fresh arrival test
            "target_cooldowns": cooldowns,
            "motive_cooldowns": motive_cooldowns,
            "motive_counts": motive_counts,
            "last_cluster_key": candidate.cluster_key,
        }
    )


def _entity_identity_strings(entity: Any) -> set[str]:
    values: set[str] = set()
    for attr in (
        "entity_id",
        "hero_id",
        "boss_id",
        "rescue_id",
        "revenge_id",
        "target_location_id",
        "captured_hero_id",
        "fallen_hero_id",
        "name",
        "display_name",
        "building_type",
        "poi_type",
        "captor_boss_id",
        "captor_boss_name",
        "captured_hero_name",
        "boss_name",
        "location_name",
        "target_location_name",
    ):
        value = str(getattr(entity, attr, "") or "").strip()
        if value:
            values.add(value.lower())
    poi_def = getattr(entity, "poi_def", None)
    if poi_def is not None:
        value = str(getattr(poi_def, "display_name", "") or "").strip()
        if value:
            values.add(value.lower())
    return values


def _pick_best_matching_entity(hero: Any, candidates: list[Any], labels: set[str]) -> Any | None:
    scored: list[tuple[float, str, Any]] = []
    for entity in candidates:
        if entity is None:
            continue
        if not _entity_identity_strings(entity).intersection(labels):
            continue
        x, y = _target_center(entity)
        scored.append((_distance_tiles(hero, x, y), _entity_key("story", entity), entity))
    if not scored:
        return None
    scored.sort(key=lambda row: (row[0], row[1]))
    return scored[0][2]


def _resolve_rescue_target(
    hero: Any,
    rescue: dict[str, Any],
    buildings: list[Any],
    pois: list[Any],
) -> tuple[Any | None, tuple[float, float] | None, str, str]:
    labels = {
        str(rescue.get("rescue_id", "")).strip().lower(),
        str(rescue.get("captured_hero_id", "")).strip().lower(),
        str(rescue.get("captured_hero_name", "")).strip().lower(),
        str(rescue.get("captor_boss_id", "")).strip().lower(),
        str(rescue.get("captor_boss_name", "")).strip().lower(),
        str(rescue.get("target_location_id", "")).strip().lower(),
        str(rescue.get("target_location_name", "")).strip().lower(),
    }
    labels.discard("")
    target = _pick_best_matching_entity(hero, [*buildings, *pois], labels)
    if target is None:
        return (None, None, "", "")
    tx, ty = _target_center(target)
    rescue_id = str(rescue.get("rescue_id", "") or rescue.get("captured_hero_id", "") or rescue.get("target_location_id", "") or "")
    detail = str(rescue.get("captured_hero_name", "") or rescue.get("target_location_name", "") or rescue_id or "rescue")
    return (target, (tx, ty), rescue_id, detail)


def _resolve_revenge_target(
    hero: Any,
    revenge: dict[str, Any],
    boss_encounters: list[Any],
    enemies: list[Any],
) -> tuple[Any | None, tuple[float, float] | None, str, str]:
    labels = {
        str(revenge.get("revenge_id", "")).strip().lower(),
        str(revenge.get("boss_id", "")).strip().lower(),
        str(revenge.get("boss_name", "")).strip().lower(),
        str(revenge.get("fallen_hero_id", "")).strip().lower(),
        str(revenge.get("fallen_hero_name", "")).strip().lower(),
        str(revenge.get("target_location_id", "")).strip().lower(),
        str(revenge.get("target_location_name", "")).strip().lower(),
    }
    labels.discard("")
    target = _pick_best_matching_entity(hero, [*boss_encounters, *enemies], labels)
    if target is None or not getattr(target, "is_alive", False):
        return (None, None, "", "")
    tx, ty = _target_center(target)
    revenge_id = str(revenge.get("revenge_id", "") or revenge.get("revenge_chain_id", "") or revenge.get("boss_id", "") or "")
    detail = str(revenge.get("boss_name", "") or revenge.get("fallen_hero_name", "") or revenge_id or "revenge")
    return (target, (tx, ty), revenge_id, detail)


def _candidate_for_building(
    hero: Any,
    *,
    motive: str,
    primitive: str,
    building: Any,
    now_ms: int,
    detail: str,
) -> AmbientCandidate:
    x, y = _target_center(building)
    d_tiles = _distance_tiles(hero, x, y)
    base = float(_MOTIVE_BASE_SCORE.get(motive, 5.0))
    if motive == "kingdom_roam":
        base += min(10.0, d_tiles)
    elif motive == "social_linger":
        base += max(0.0, 12.0 - d_tiles)
    elif motive == "opportunity_check":
        base += max(0.0, 14.0 - d_tiles)
    elif motive == "home_or_guild_time":
        base += max(0.0, 14.0 - d_tiles)
    elif motive == "safe_rest":
        base += max(0.0, 16.0 - d_tiles)
    return AmbientCandidate(
        motive=motive,
        target_key=_entity_key("building", building),
        target_xy=(x, y),
        primitive=primitive,
        target_ref=building,
        base_score=base,
        commit_ms=_commit_ms(hero, motive, _entity_key("building", building)),
        cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS[motive],
        cluster_key=_cluster_key(x, y),
        detail=detail,
    )


def _pick_roam_anchor(hero: Any, castle: Any, buildings: list[Any]) -> Any | None:
    anchors = [castle] if castle is not None else []
    anchors.extend(
        b
        for b in buildings
        if _building_slug(b) in {
            "inn",
            "marketplace",
            "blacksmith",
            "trading_post",
            "warrior_guild",
            "ranger_guild",
            "rogue_guild",
            "wizard_guild",
            "temple",
            "temple_agrela",
            "temple_dauros",
            "temple_fervus",
            "temple_krypta",
            "temple_krolm",
            "temple_helia",
            "temple_lunord",
            "guardhouse",
            "palace",
            "house",
            "farm",
            "food_stand",
            "herald_post",
        }
    )
    if not anchors:
        return None
    return _pick_best_by_score(hero, anchors, motive="kingdom_roam")


def _pick_frontier(hero: Any, world: Any) -> tuple[int, int] | None:
    if world is None:
        return None
    from ai.behaviors import exploration

    frontier = exploration._find_black_fog_frontier_tiles(world, hero, max_candidates=6)
    if not frontier:
        return None
    frontier.sort(key=lambda row: (-row[2], row[1], row[0]))
    gx, gy, _ = frontier[0]
    return (int(gx), int(gy))


def _pick_poi(hero: Any, pois: list[Any]) -> Any | None:
    if not pois:
        return None
    scored: list[tuple[float, str, Any]] = []
    for poi in pois:
        if not getattr(poi, "is_discovered", False) and not getattr(poi, "is_seen", False):
            continue
        if getattr(poi, "is_depleted", False):
            continue
        pcx, pcy = _poi_center_world(poi)
        score = score_poi_for_personality(hero, poi, dist_tiles=_distance_tiles(hero, pcx, pcy))
        scored.append((float(score), _entity_key("poi", poi), poi))
    if not scored:
        return None
    scored.sort(key=lambda row: (-row[0], row[1]))
    return scored[0][2]


def _pick_monster_patrol_target(
    hero: Any,
    enemies: list[Any],
    buildings: list[Any],
    boss_encounters: list[Any],
) -> Any | None:
    scored: list[tuple[float, str, Any]] = []
    for enemy in enemies:
        if not getattr(enemy, "is_alive", False):
            continue
        dist = _distance_tiles(hero, float(getattr(enemy, "x", 0.0)), float(getattr(enemy, "y", 0.0)))
        if dist < 5.0:
            continue
        score = 20.0 + max(0.0, 16.0 - abs(dist - 8.0))
        scored.append((score, _entity_key("enemy", enemy), enemy))
    for building in buildings:
        if not getattr(building, "is_lair", False) or not same_layer(hero, building):
            continue
        if int(getattr(building, "hp", 0) or 0) <= 0:
            continue
        dist = _distance_tiles(hero, float(getattr(building, "center_x", 0.0)), float(getattr(building, "center_y", 0.0)))
        score = 18.0 + max(0.0, 16.0 - abs(dist - 10.0))
        scored.append((score, _entity_key("lair", building), building))
    for boss in boss_encounters:
        if str(getattr(boss, "status", "") or "").lower() not in {"active", "engaged"}:
            continue
        bx, by = _target_center(boss)
        dist = _distance_tiles(hero, bx, by)
        if dist < 3.0:
            continue
        score = 18.0 + max(0.0, 14.0 - abs(dist - 12.0))
        scored.append((score, _entity_key("boss", boss), boss))
    if not scored:
        return None
    scored.sort(key=lambda row: (-row[0], row[1]))
    return scored[0][2]


def _pick_safe_rest_target(hero: Any, castle: Any, home: Any, buildings: list[Any]) -> tuple[Any | None, str]:
    candidates = [b for b in (home, castle, *buildings) if b is not None]
    scored: list[tuple[float, str, Any]] = []
    hp_pct = float(getattr(hero, "health_percent", 1.0) or 1.0)
    for building in candidates:
        slug = _building_slug(building)
        if slug not in {
            "castle",
            "inn",
            "house",
            "temple",
            "temple_agrela",
            "temple_dauros",
            "temple_fervus",
            "temple_krypta",
            "temple_krolm",
            "temple_helia",
            "temple_lunord",
        }:
            continue
        if not building_open_for_visit(hero, building, shelter=hp_pct < 1.0):
            continue
        dist = _distance_tiles(hero, float(getattr(building, "center_x", 0.0)), float(getattr(building, "center_y", 0.0)))
        score = 10.0 + max(0.0, 16.0 - dist)
        if hp_pct < 0.50:
            score += 12.0
        scored.append((score, _entity_key("rest", building), building))
    if not scored:
        return (None, "")
    scored.sort(key=lambda row: (-row[0], row[1]))
    target = scored[0][2]
    slug = _building_slug(target)
    return (target, "rest_inn" if slug == "inn" else "going_home")


def _pick_social_target(hero: Any, buildings: list[Any]) -> Any | None:
    candidates = []
    for building in buildings:
        slug = _building_slug(building)
        if slug not in _SOCIAL_SLUGS:
            continue
        if not building_open_for_visit(hero, building):
            continue
        candidates.append(building)
    if not candidates:
        return None
    return _pick_best_by_score(hero, candidates, motive="social_linger")


def _pick_opportunity_target(hero: Any, buildings: list[Any], view: Any) -> Any | None:
    candidates = []
    for building in buildings:
        slug = _building_slug(building)
        if slug not in {"castle", "herald_post", "marketplace", "blacksmith", "trading_post"}:
            continue
        if not building_open_for_visit(hero, building):
            continue
        candidates.append(building)
    if not candidates:
        return None
    return _pick_best_by_score(hero, candidates, motive="opportunity_check")


def _pick_home_or_guild_target(hero: Any, buildings: list[Any], home: Any) -> Any | None:
    if home is not None:
        return home
    if getattr(hero, "displaced_from", None):
        # A full hall or construction site is not a home. Leave roaming available.
        return None
    class_slug = str(getattr(hero, "hero_class", "") or "").lower()
    guild_slug = f"{class_slug}_guild" if class_slug else ""
    candidates = [b for b in buildings if _building_slug(b) == guild_slug]
    if not candidates:
        return None
    return _pick_best_by_score(hero, candidates, motive="home_or_guild_time")


def _pick_road_watch_point(hero: Any, castle: Any, buildings: list[Any]) -> tuple[float, float] | None:
    if castle is None:
        return None
    target = _pick_roam_anchor(hero, castle, buildings)
    if target is None:
        return (float(getattr(castle, "center_x", 0.0)), float(getattr(castle, "center_y", 0.0)))
    cx = float(getattr(castle, "center_x", 0.0))
    cy = float(getattr(castle, "center_y", 0.0))
    tx, ty = _target_center(target)
    # A deterministic point along the route between castle and target.
    mid_x = cx * 0.65 + tx * 0.35
    mid_y = cy * 0.65 + ty * 0.35
    return (mid_x, mid_y)


def _pick_best_by_score(hero: Any, items: list[Any], *, motive: str) -> Any | None:
    scored: list[tuple[float, str, Any]] = []
    for item in items:
        x, y = _target_center(item)
        dist = _distance_tiles(hero, x, y)
        score = _MOTIVE_BASE_SCORE.get(motive, 5.0) + max(0.0, 12.0 - dist)
        if motive == "kingdom_roam":
            score += dist
        elif motive == "social_linger":
            score += max(0.0, 10.0 - dist)
        elif motive == "opportunity_check":
            score += max(0.0, 14.0 - dist)
        elif motive == "home_or_guild_time":
            score += max(0.0, 14.0 - dist)
        elif motive == "safe_rest":
            score += max(0.0, 16.0 - dist)
        scored.append((score, _entity_key("target", item), item))
    if not scored:
        return None
    scored.sort(key=lambda row: (-row[0], row[1]))
    return scored[0][2]


def _crowding_penalty(
    candidate: AmbientCandidate,
    hero: Any,
    view: Any,
    *,
    company_exempt: bool = False,
    now_ms: int = 0,
) -> float:
    heroes = list(getattr(view, "heroes", ()) or ())
    if not heroes:
        return 0.0
    cluster = candidate.cluster_key
    if not cluster:
        return 0.0
    penalty = 0.0
    for other in heroes:
        if other is hero or not getattr(other, "is_alive", True):
            continue
        if company_exempt and _social_company_state(other, candidate, now_ms=now_ms):
            continue  # WK161: company at a social spot is not crowding
        other_key = _hero_active_cluster(other)
        if other_key == cluster:
            penalty += 6.0
        other_target_xy = _hero_active_target_xy(other)
        if other_target_xy is not None and _cluster_key(*other_target_xy) == cluster:
            penalty += 3.0
        if other_target_xy is not None:
            od = math.hypot(float(candidate.target_xy[0]) - float(other_target_xy[0]), float(candidate.target_xy[1]) - float(other_target_xy[1])) / float(TILE_SIZE)
            if od < 3.5:
                penalty += 2.0
    return penalty


def _hero_active_cluster(hero: Any) -> str:
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    if mem is not None:
        return str(mem.get("last_cluster_key", "") or "")
    return _cluster_key(*getattr(hero, "target_position", (0.0, 0.0))) if getattr(hero, "target_position", None) else ""


def _hero_active_target_xy(hero: Any) -> tuple[float, float] | None:
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    if mem is not None and isinstance(mem.get("active_target_xy"), (tuple, list)):
        xy = mem.get("active_target_xy")
        return (float(xy[0]), float(xy[1]))
    tp = getattr(hero, "target_position", None)
    if isinstance(tp, (tuple, list)) and len(tp) == 2:
        return (float(tp[0]), float(tp[1]))
    return None


def _stable_tiebreak(hero: Any, candidate: AmbientCandidate) -> float:
    salt = zlib.crc32(f"{_hero_key(hero)}:{candidate.target_key}:{candidate.motive}".encode("utf-8"))
    return (salt % 997) / 9970.0


def _commit_ms(hero: Any, motive: str, target_key: str) -> int:
    salt = zlib.crc32(f"{_hero_key(hero)}:{motive}:{target_key}".encode("utf-8"))
    base = int(_MOTIVE_COMMIT_MS.get(motive, 15_000))
    return base + int(salt % max(1, base // 3))


def _hero_key(hero: Any) -> str:
    key = str(getattr(hero, "hero_id", "") or getattr(hero, "name", "") or "")
    if key:
        return key
    return f"hero-{id(hero)}"


def _building_slug(building: Any) -> str:
    bt = getattr(building, "building_type", None)
    if hasattr(bt, "value"):
        bt = getattr(bt, "value", bt)
    return str(bt or "").lower()


def _entity_key(prefix: str, entity: Any) -> str:
    ident = getattr(entity, "entity_id", None)
    if ident is None:
        ident = getattr(entity, "hero_id", None)
    if ident is None:
        ident = getattr(entity, "name", None)
    if ident is None:
        ident = f"{int(getattr(entity, 'grid_x', 0) or 0)}:{int(getattr(entity, 'grid_y', 0) or 0)}"
    return f"{prefix}:{ident}"


def _target_center(entity: Any) -> tuple[float, float]:
    if entity is None:
        return (0.0, 0.0)
    pos = getattr(entity, "position", None)
    if isinstance(pos, (tuple, list)) and len(pos) == 2:
        return (float(pos[0]), float(pos[1]))
    return (
        float(getattr(entity, "center_x", getattr(entity, "x", 0.0))),
        float(getattr(entity, "center_y", getattr(entity, "y", 0.0))),
    )


def _poi_center_world(poi: Any) -> tuple[float, float]:
    poi_def = getattr(poi, "poi_def", None)
    size = getattr(poi_def, "size", (1, 1)) if poi_def else (1, 1)
    cx = (getattr(poi, "grid_x", 0) + size[0] / 2) * TILE_SIZE
    cy = (getattr(poi, "grid_y", 0) + size[1] / 2) * TILE_SIZE
    return (float(cx), float(cy))


def _distance_tiles(hero: Any, x: float, y: float) -> float:
    try:
        return float(hero.distance_to(float(x), float(y))) / float(TILE_SIZE)
    except Exception:
        return 0.0


def _cluster_key(x: float, y: float) -> str:
    return f"{int(float(x) // (TILE_SIZE * _CLUSTER_TILE_SPAN))}:{int(float(y) // (TILE_SIZE * _CLUSTER_TILE_SPAN))}"


# ---------------------------------------------------------------------------
# WK161 (W9 "Heroes You Believe") — motive semantics, motive_changed events,
# legacy-dice fold. Read-only phrase helpers are shared with the hero panel
# (``describe_hero_motive``) so the panel and the overhead barks never
# disagree. Phrases only name the hero's REAL target (building type / POI
# display name / enemy name / quest phase) — never an invented destination.
# ---------------------------------------------------------------------------

_PLACE_NAMES: dict[str, str] = {
    "inn": "Inn",
    "castle": "Castle",
    "marketplace": "Marketplace",
    "blacksmith": "Blacksmith",
    "trading_post": "Trading Post",
    "herald_post": "Herald's Post",
    "warrior_guild": "Warrior Guild",
    "ranger_guild": "Ranger Guild",
    "rogue_guild": "Rogue Guild",
    "wizard_guild": "Wizard Guild",
    "temple": "Temple",
    "temple_agrela": "Temple of Agrela",
    "temple_dauros": "Temple of Dauros",
    "temple_fervus": "Temple of Fervus",
    "temple_krypta": "Temple of Krypta",
    "temple_krolm": "Temple of Krolm",
    "temple_helia": "Temple of Helia",
    "temple_lunord": "Temple of Lunord",
    "guardhouse": "Guardhouse",
    "palace": "Palace",
    "house": "House",
    "farm": "Farm",
    "food_stand": "Food Stand",
}

# Readable intent labels per ambient motive (panel "Intent:" line).
MOTIVE_INTENT_LABELS: dict[str, str] = {
    "kingdom_roam": "Roaming the kingdom",
    "wilderness_explore": "Exploring",
    "poi_scout": "Scouting",
    "monster_patrol": "Hunting monsters",
    "rescue_hero": "Rescuing an ally",
    "revenge_hero": "Seeking revenge",
    "safe_rest": "Resting up",
    "social_linger": "Socializing",
    "opportunity_check": "Looking for work",
    "home_or_guild_time": "Going home",
    "road_watch": "Keeping watch",
}


def place_name(ref: Any, detail: str = "") -> str:
    """Display name of an ambient target (building / POI / enemy), real only."""
    if ref is not None:
        poi_def = getattr(ref, "poi_def", None)
        if poi_def is not None:
            name = str(getattr(poi_def, "display_name", "") or "").strip()
            if name:
                return name
        slug = _building_slug(ref)
        if slug:
            if getattr(ref, "is_lair", False):
                return slug.replace("_", " ").title()
            return _PLACE_NAMES.get(slug, slug.replace("_", " ").title())
        name = str(getattr(ref, "name", "") or "").strip()
        if name:
            return name
        etype = str(getattr(ref, "enemy_type", "") or "").strip()
        if etype:
            return etype.replace("_", " ").title()
    text = str(detail or "").strip()
    slug_text = text.lower()
    if slug_text in _PLACE_NAMES:
        return _PLACE_NAMES[slug_text]
    return text.replace("_", " ").title() if "_" in text else text


def _the(name: str) -> str:
    """'the Inn' / 'the Old Shrine' but not 'the Ashwing the Red'."""
    if not name:
        return "the spot"
    low = name.lower()
    if low.startswith("the ") or low.startswith("a "):
        return name
    return f"the {name}"


def _motive_phrases(
    motive: str,
    primitive: str,
    ref: Any,
    detail: str,
    *,
    phase: str,
    hero: Any = None,
    partner_name: str = "",
    payoff: str = "",
    source: str = "",
) -> tuple[str, str]:
    """(panel phrase, overhead bark) for a motive in a phase ('moving'|'dwell')."""
    place = place_name(ref, detail)
    slug = _building_slug(ref)
    home = getattr(hero, "home_building", None) if hero is not None else None
    dwell = phase == "dwell"
    if source == "drink" or (motive == "social_linger" and slug == "inn"):
        if dwell and partner_name:
            return (f"Sharing a drink with {partner_name}", f"Shares a drink with {partner_name}")
        if dwell:
            return ("Sharing a drink at the Inn", "Ahh, that hits the spot.")
        if source == "drink":
            return ("Off to the Inn for a drink", "Time for a drink!")
        return ("Off to the Inn", "Off to the Inn!")
    if motive == "social_linger":
        if dwell and partner_name:
            return (f"Chatting with {partner_name} at {_the(place)}", f"Chats with {partner_name}")
        if dwell:
            return (f"Passing the time at {_the(place)}", "")
        return (f"Off to {_the(place)} for company", f"Off to {_the(place)}.")
    if motive in {"safe_rest", "home_or_guild_time"}:
        is_home = ref is not None and ref is home
        if slug == "inn":
            return ("Resting at the Inn", "") if dwell else ("Off to the Inn to rest", "Need a rest.")
        if is_home or primitive == "going_home":
            return ("Resting at home", "") if dwell else ("Heading home to rest", "Heading home.")
        if dwell:
            if payoff == "rest":
                return (f"Resting at {_the(place)}", f"Rests at {_the(place)}.")
            if motive == "safe_rest":
                return (f"Recovering at {_the(place)}", "")
            return (f"Spending time at {_the(place)}", "")
        if motive == "safe_rest":
            hurt = hero is not None and int(getattr(hero, "hp", 0) or 0) < int(getattr(hero, "max_hp", 0) or 0)
            if hurt:
                return (f"Heading to {_the(place)} to rest", "Need a rest.")
            # Temperament (cautious clerics), not wounds: no false "need".
            return (f"Heading to {_the(place)} for a quiet moment", "A quiet moment.")
        return (f"Visiting {_the(place)}", f"Off to {_the(place)}.")
    if motive == "poi_scout":
        if dwell:
            return (f"Investigating {_the(place)}", "")
        return (f"Scouting {_the(place)}", f"To {_the(place)}!")
    if motive == "wilderness_explore":
        return ("Surveying the wilds", "") if dwell else ("Exploring the frontier", "Into the unknown!")
    if motive == "kingdom_roam":
        return (f"Taking in {_the(place)}", "") if dwell else (f"Strolling to {_the(place)}", f"Off to {_the(place)}.")
    if motive == "opportunity_check":
        return (f"Browsing {_the(place)}", "") if dwell else (f"Looking for work at {_the(place)}", f"Any work at {_the(place)}?")
    if motive == "road_watch":
        return ("Keeping watch on the road", "") if dwell else ("Watching the road", "I'll watch the road.")
    if motive == "monster_patrol":
        return (f"Hunting {_the(place)}", f"Hunting {_the(place)}!")
    if motive == "rescue_hero":
        who = str(detail or place or "an ally")
        return (f"Rescuing {who}", f"Hold on, {who}!")
    if motive == "revenge_hero":
        who = str(detail or place or "the killer")
        return (f"Seeking revenge on {who}", "For the fallen!")
    return (motive.replace("_", " ").capitalize(), "")


def _emit_motive_event(
    view: Any,
    hero: Any,
    mem: dict[str, Any],
    *,
    motive: str,
    from_motive: str,
    phase: str,
    phrase: str,
    bark: str,
    reason: str,
    target_key: str,
    now_ms: int,
    partner: Any = None,
) -> None:
    """WK161: publish a REAL motive switch (never a hold) as ``motive_changed``.

    Mirrors the record into ambient memory (``last_motive_event``) for the
    panel, and emits on the sim event bus through the sim-owned CommandSink
    (same seam as ai/behaviors/quest_offer.py). Plain-data payload only.
    """
    seq = int(mem.get("motive_event_seq", 0) or 0) + 1
    mem["motive_event_seq"] = seq
    partner_name = str(getattr(partner, "name", "") or "") if partner is not None else ""
    partner_id = str(getattr(partner, "hero_id", "") or "") if partner is not None else ""
    mem["last_motive_event"] = {
        "seq": seq,
        "t": int(now_ms),
        "motive": str(motive or ""),
        "from_motive": str(from_motive or ""),
        "phase": str(phase or ""),
        "phrase": str(phrase or ""),
        "bark": str(bark or ""),
        "reason": str(reason or ""),
        "target_key": str(target_key or ""),
        "partner": partner_name,
    }
    sink = getattr(view, "commands", None) if view is not None else None
    sim = getattr(sink, "_sim", None)
    bus = getattr(sim, "event_bus", None) if sim is not None else None
    if bus is None:
        return
    from game.events import GameEventType

    bus.emit(
        {
            "type": GameEventType.MOTIVE_CHANGED.value,
            "hero_id": str(getattr(hero, "hero_id", "") or ""),
            "hero": str(getattr(hero, "name", "") or ""),
            "motive": str(motive or ""),
            "from_motive": str(from_motive or ""),
            "phase": str(phase or ""),
            "phrase": str(phrase or ""),
            "bark": str(bark or ""),
            "reason": str(reason or ""),
            "target_key": str(target_key or ""),
            "partner": partner_name,
            "partner_id": partner_id,
            "x": float(getattr(hero, "x", 0.0) or 0.0),
            "y": float(getattr(hero, "y", 0.0) or 0.0),
            "layer": int(getattr(hero, "layer", 0) or 0),
            "time_ms": int(now_ms),
        }
    )


def _announce_switch(
    view: Any,
    hero: Any,
    candidate: AmbientCandidate,
    *,
    previous_motive: str,
    previous_target_key: str,
    reason: str,
    now_ms: int,
    source: str = "",
) -> None:
    """Emit ``motive_changed`` only when (motive, target) really changed."""
    if previous_motive == candidate.motive and previous_target_key == candidate.target_key:
        return
    mem = get_ambient_memory(hero)
    phrase, bark = _motive_phrases(
        candidate.motive, candidate.primitive, candidate.target_ref, candidate.detail,
        phase="moving", hero=hero, source=source,
    )
    _emit_motive_event(
        view, hero, mem, motive=candidate.motive, from_motive=previous_motive, phase="moving",
        phrase=phrase, bark=bark, reason=reason, target_key=candidate.target_key, now_ms=now_ms,
    )


def mark_trip_reached_unreachable(hero: Any) -> bool:
    """WK170c: the movement stall detector gave up on this hero's live trip.

    The destination is inside a footprint / unwalkable, so the WK167 arrival
    radius can never be met and the trip would be re-published forever. Mark it
    arrived at the hero's current spot: the next ``try_daily_life`` consumes it
    with the normal dwell + target/motive cooldowns, then the hero moves on.
    No RNG, no-op without a published ambient trip.
    """
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    if not mem or not str(mem.get("active_motive", "") or "") or not bool(mem.get("trip_issued", False)):
        return False
    mem["arrived_unreachable_xy"] = (float(getattr(hero, "x", 0.0)), float(getattr(hero, "y", 0.0)))
    return True


def legacy_dice_roll_allowed(hero: Any, kind: str) -> bool:
    """WK161 legacy-dice fold gate for exploration's idle drink/POI rolls.

    Pre-gate (< 6 s sim) this is ALWAYS True and touches nothing, so the WK67
    canonical replay draws the identical RNG sequence. Post-gate a roll is
    skipped (no RNG draw) while the hero is inside a building, while an
    ambient dwell is running, or inside the per-kind 60 s cooldown.
    """
    now_ms = int(sim_now_ms())
    if now_ms < _DIGEST_ACTIVATION_GATE_MS:
        return True
    if getattr(hero, "is_inside_building", False):
        return False
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    if mem is None:
        return True
    if not str(mem.get("active_motive", "") or "") and now_ms < int(mem.get("linger_until_ms", 0) or 0):
        return False
    key = "drink_roll_until_ms" if kind == "drink" else "poi_roll_until_ms"
    return now_ms >= int(mem.get(key, 0) or 0)


def note_legacy_dice_trip(ai: Any, hero: Any, view: Any, kind: str, ref: Any) -> None:
    """WK161: fold a fired legacy drink/POI roll into the ambient layer.

    Stamps the 60 s per-kind cooldown and registers the trip as the hero's
    active ambient motive (social_linger @Inn / poi_scout @POI) so arrival
    consume, dwell, cooldowns, the panel phrase and the bark all apply. Inert
    before the 6 s gate (the pre-gate roll path is byte-identical).
    """
    now_ms = int(sim_now_ms())
    if now_ms < _DIGEST_ACTIVATION_GATE_MS or ref is None:
        return
    mem = get_ambient_memory(hero)
    if kind == "drink":
        mem["drink_roll_until_ms"] = int(now_ms + _LEGACY_DICE_COOLDOWN_MS)
        tx, ty = _target_center(ref)
        candidate = AmbientCandidate(
            motive="social_linger",
            target_key=_entity_key("social", ref),
            target_xy=(tx, ty),
            primitive="get_drink",
            target_ref=ref,
            commit_ms=_commit_ms(hero, "social_linger", _entity_key("social", ref)),
            cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["social_linger"],
            cluster_key=_cluster_key(tx, ty),
            detail=str(getattr(ref, "building_type", "inn") or "inn"),
        )
    else:
        mem["poi_roll_until_ms"] = int(now_ms + _LEGACY_DICE_COOLDOWN_MS)
        tx, ty = _poi_center_world(ref) if getattr(ref, "poi_def", None) is not None else _target_center(ref)
        poi_def = getattr(ref, "poi_def", None)
        candidate = AmbientCandidate(
            motive="poi_scout",
            target_key=_entity_key("poi", ref),
            target_xy=(tx, ty),
            primitive="visit_poi",
            target_ref=ref,
            commit_ms=_commit_ms(hero, "poi_scout", _entity_key("poi", ref)),
            cooldown_ms=_MOTIVE_TARGET_COOLDOWN_MS["poi_scout"],
            cluster_key=_cluster_key(tx, ty),
            detail=str(getattr(poi_def, "display_name", "poi") if poi_def is not None else "poi"),
        )
    previous_motive = str(mem.get("active_motive", "") or "")
    previous_target_key = str(mem.get("active_target_key", "") or "")
    _mark_trip_issued(hero, mem)
    _finalize_ambient_selection(
        hero,
        candidate,
        now_ms=now_ms,
        significance=0.0,
        previous_motive=previous_motive,
        previous_target_key=previous_target_key,
        reason=f"legacy_{kind}_roll",
        significance_delta=0.0,
    )
    mem["next_eval_ms"] = int(now_ms + _AMBIENT_EVAL_INTERVAL_MS)
    mem["active_source"] = "drink" if kind == "drink" else "poi_roll"
    _announce_switch(
        view, hero, candidate, previous_motive=previous_motive, previous_target_key=previous_target_key,
        reason=f"legacy_{kind}_roll", now_ms=now_ms, source="drink" if kind == "drink" else "",
    )


def describe_hero_motive(hero: Any, *, now_ms: int | None = None) -> dict[str, Any] | None:
    """WK161 read-only semantics for the hero panel (Agent 08 reads, 06 owns).

    Returns ``{"phrase", "intent_label", "motive", "phase", "since_ms"}``
    describing what the hero is REALLY doing right now, or None when there is
    nothing better than the panel's own state label. Never mutates anything,
    never creates ambient memory, and only names real targets.
    """
    if hero is None:
        return None
    if now_ms is None:
        now_ms = int(sim_now_ms())
    state = getattr(hero, "state", None)
    target = getattr(hero, "target", None)
    ttype = str(target.get("type", "") or "") if isinstance(target, dict) else ""
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))

    def _out(phrase: str, label: str, motive: str, phase: str, since: int = 0) -> dict[str, Any]:
        # Only ambient motives / quest chains override the panel's intent
        # label; task/state phrases leave the (already precise) intent alone.
        override = label if phase in {"moving", "dwell"} or motive == "quest_chain" else ""
        return {
            "phrase": phrase,
            "intent_label": override,
            "motive": motive,
            "phase": phase,
            "since_ms": int(since),
            "ambient": phase in {"moving", "dwell"},
        }

    if state == HeroState.CAPTURED or getattr(hero, "is_captured", False):
        return None
    # Commitments first: they outrank ambient memory (which may be stale).
    if ttype == "visit_poi" and target.get("quest_chain_id"):
        title = str(target.get("quest_chain_phase_title", "") or target.get("quest_chain_phase_id", "") or "quest")
        tname = str(target.get("target_name", "") or "")
        return _out(f"Questing: {title}" + (f" ({tname})" if tname else ""), "Pursuing a quest chain", "quest_chain", "task")
    if ttype == "bounty":
        return None  # the bounty intent label is already precise
    if state == HeroState.FIGHTING:
        enemy = target if (target is not None and not isinstance(target, dict)) else None
        name = place_name(enemy) if enemy is not None else ""
        return _out(f"Fighting {_the(name)}" if name else "Fighting", "Engaging enemy", "combat", "state")
    if state == HeroState.RETREATING:
        return _out("Retreating to safety", "Returning to safety", "retreat", "state")
    if ttype == "regroup":
        # WK174 regroup reflex: "Falling back to Brina's group (8 goblins)".
        from ai.behaviors.tactics import describe as _describe_regroup

        phrase = _describe_regroup(hero)
        if phrase:
            return _out(phrase, "Regrouping", "regroup", "task")
    if ttype == "defend_castle":
        return _out("Defending the Castle", "Defending building", "defense", "task")
    if ttype == "defend_neutral":
        b = target.get("building")
        return _out(f"Defending {_the(place_name(b))}", "Defending building", "defense", "task")
    if state == HeroState.RESTING:
        b = getattr(hero, "inside_building", None) or getattr(hero, "home_building", None)
        if b is not None and b is getattr(hero, "home_building", None):
            return _out("Resting at home", "Resting", "rest", "state")
        return _out(f"Resting at {_the(place_name(b))}" if b is not None else "Resting", "Resting", "rest", "state")
    if state == HeroState.SHOPPING or ttype == "shopping":
        b = getattr(hero, "inside_building", None)
        if b is None and isinstance(target, dict):
            b = target.get("marketplace") or target.get("blacksmith")
            return _out(f"Heading to {_the(place_name(b))}" if b else "Going shopping", "Shopping", "shopping", "task")
        return _out(f"Shopping at {_the(place_name(b))}" if b is not None else "Shopping", "Shopping", "shopping", "task")
    if ttype == "buy_meal":
        return _out("Off to grab a meal", "Getting a meal", "meal", "task")
    if ttype == "quest_offer":
        return _out("Visiting the Herald's Post for work", "Seeking a quest", "quest_offer", "task")
    # Ambient daily life (the motive layer this sprint makes visible).
    if mem is not None:
        motive = str(mem.get("active_motive", "") or "")
        issued = mem.get("issued_target_position")
        tp = getattr(hero, "target_position", None)
        executing = (
            state == HeroState.MOVING
            and isinstance(issued, (tuple, list)) and isinstance(tp, (tuple, list))
            and abs(float(tp[0]) - float(issued[0])) <= 1.0 and abs(float(tp[1]) - float(issued[1])) <= 1.0
        ) or (state == HeroState.IDLE and not tp and now_ms < int(mem.get("next_eval_ms", 0) or 0))
        if motive and executing:
            phrase, _bark = _motive_phrases(
                motive, str(mem.get("active_primitive", "") or ""), mem.get("active_target_ref"),
                str(mem.get("active_detail", "") or ""), phase="moving", hero=hero,
                source=str(mem.get("active_source", "") or ""),
            )
            return _out(phrase, MOTIVE_INTENT_LABELS.get(motive, "Daily life"), motive, "moving",
                        int(mem.get("last_switch_ms", 0) or 0))
        dwell_motive = str(mem.get("dwell_motive", "") or "")
        if dwell_motive and _ambient_linger_active(hero, mem, now_ms=now_ms):
            partner = mem.get("dwell_partner_ref")
            partner_name = partner.name if _inside(partner, mem.get("dwell_target_ref")) else ""
            phrase, _bark = _motive_phrases(
                dwell_motive, str(mem.get("dwell_primitive", "") or ""), mem.get("dwell_target_ref"),
                str(mem.get("dwell_detail", "") or ""), phase="dwell", hero=hero,
                partner_name=partner_name, payoff=str(mem.get("dwell_kind", "") or ""),
            )
            return _out(phrase, MOTIVE_INTENT_LABELS.get(dwell_motive, "Daily life"), dwell_motive, "dwell",
                        int(mem.get("dwell_started_ms", 0) or 0))
    # Inside a building on a timed visit (drink / brief stop).
    if getattr(hero, "is_inside_building", False):
        b = getattr(hero, "inside_building", None)
        if _building_slug(b) == "inn":
            return _out("Having a drink at the Inn", "Socializing", "drink", "state")
        return _out(f"Inside {_the(place_name(b))}" if b is not None else "Inside", "Visiting", "inside", "state")
    if ttype == "get_drink":
        return _out("Off to the Inn for a drink", "Socializing", "drink", "task")
    if ttype == "rest_inn":
        return _out("Off to the Inn to rest", "Returning to safety", "rest", "task")
    if ttype == "going_home":
        return _out("Heading home to rest", "Returning to safety", "rest", "task")
    if ttype == "visit_poi":
        poi = target.get("poi") or target.get("target_ref")
        if poi is not None:
            return _out(f"Scouting {_the(place_name(poi))}", "Scouting", "poi_scout", "task")
    if ttype == "explore_frontier" or ttype == "journey_explore":
        return _out("Exploring the frontier", "Exploring", "explore", "task")
    if ttype == "direct_prompt":
        return _out("Following your orders", "Following orders", "direct_prompt", "task")
    if ttype == "patrol" and state == HeroState.MOVING:
        return _out("Patrolling", "Patrolling", "patrol", "task")
    return None


def announce_commitment(
    view: Any,
    hero: Any,
    *,
    now_ms: int,
    motive: str,
    phrase: str,
    bark: str,
    reason: str,
) -> None:
    """WK161: publish a commitment decision (e.g. a hero resisting the castle
    rally to finish its quest) as a ``motive_changed`` event.

    Called by the task router at most once per resist episode. Never creates
    ambient memory for a hero that has none (crowding reads treat "no memory"
    differently), and is inert before the digest activation gate.
    """
    if int(now_ms) < _DIGEST_ACTIVATION_GATE_MS:
        return
    mem = _AMBIENT_MEMORY.get(_hero_key(hero))
    scratch: dict[str, Any] = mem if mem is not None else {}
    _emit_motive_event(
        view, hero, scratch, motive=motive, from_motive=str(scratch.get("active_motive", "") or ""),
        phase="commitment", phrase=phrase, bark=bark, reason=reason, target_key="", now_ms=int(now_ms),
    )
