"""Boss content registry for reusable named encounters."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class BossAbilityDef:
    """Static description of one boss ability."""

    ability_id: str
    display_name: str
    trigger: str
    cooldown_ms: int
    telegraph_ms: int
    payload: dict[str, object] = field(default_factory=dict)
    max_uses: int | None = None


@dataclass(frozen=True, slots=True)
class BossPhaseDef:
    """Static description of a boss phase."""

    phase_id: str
    starts_below_hp_pct: float
    title: str
    abilities: tuple[str, ...]
    on_enter_event: str | None = None
    add_spawn_budget: int = 0


@dataclass(frozen=True, slots=True)
class BossDef:
    """Static description of a named boss encounter."""

    boss_type: str
    display_name_template: str
    base_enemy_type: str
    difficulty_tier: int
    phases: tuple[BossPhaseDef, ...]
    abilities: tuple[BossAbilityDef, ...]
    loot_table_id: str
    weakness_tags: tuple[str, ...] = ()
    memory_tags: tuple[str, ...] = ()


WARCHIEF_WAR_BANNER = BossAbilityDef(
    ability_id="war_banner",
    display_name="War Banner",
    trigger="phase_start",
    cooldown_ms=0,
    telegraph_ms=0,
    payload={
        "attack_bonus": 2,
        "radius_tiles": 4.5,
        "courage_bonus": 1,
    },
)

WARCHIEF_RALLY = BossAbilityDef(
    ability_id="rally",
    display_name="Rally",
    trigger="hp_below",
    cooldown_ms=6_000,
    telegraph_ms=1_200,
    payload={
        # WK160 item 1 (decision D7): rally re-arms on the declared 6 s
        # cooldown with at most max_uses total uses; nearby_limit raised
        # 4 -> 6 so re-arms stay meaningful once the first pack is up.
        "spawn_cap": 3,
        "nearby_limit": 6,
        "radius_tiles": 5.0,
        "spawn_enemy_type": "goblin",
    },
    max_uses=3,
)

WARCHIEF_WAR_BANNER_PHASE = BossPhaseDef(
    phase_id="war_banner",
    starts_below_hp_pct=1.0,
    title="War Banner",
    abilities=("war_banner",),
)

WARCHIEF_RALLY_PHASE = BossPhaseDef(
    phase_id="rally",
    starts_below_hp_pct=0.5,
    title="Rally",
    abilities=("rally",),
    on_enter_event="boss_phase_changed",
    add_spawn_budget=3,
)

WARCHIEF_BOSS_DEF = BossDef(
    boss_type="goblin_warchief",
    display_name_template="The Goblin Warchief",
    base_enemy_type="goblin_warchief",
    difficulty_tier=1,
    phases=(WARCHIEF_WAR_BANNER_PHASE, WARCHIEF_RALLY_PHASE),
    abilities=(WARCHIEF_WAR_BANNER, WARCHIEF_RALLY),
    loot_table_id="goblin_warchief_boss_loot",
    weakness_tags=("focus-fire", "burst"),
    memory_tags=("defeated_by", "killed_hero"),
)

THE_GOBLIN_WARCHIEF = WARCHIEF_BOSS_DEF

RUSK_TOLL_BANNER = BossAbilityDef(
    ability_id="toll_banner",
    display_name="Toll Banner",
    trigger="phase_start",
    cooldown_ms=0,
    telegraph_ms=0,
    payload={
        "attack_bonus": 2,
        "radius_tiles": 4.5,
        "courage_bonus": 1,
        "buff_enemy_type": "bandit",
        "announce_on_register": True,
    },
)

RUSK_SMOKE_RETREAT = BossAbilityDef(
    ability_id="smoke_retreat",
    display_name="Smoke Retreat",
    trigger="hp_below",
    cooldown_ms=6_000,
    telegraph_ms=1_200,
    payload={
        "defense_bonus": 2,
        "speed_multiplier": 1.15,
        "announce_on_phase_change": True,
    },
)

RUSK_TOLL_BANNER_PHASE = BossPhaseDef(
    phase_id="toll_banner",
    starts_below_hp_pct=1.0,
    title="Toll Banner",
    abilities=("toll_banner",),
)

RUSK_SMOKE_RETREAT_PHASE = BossPhaseDef(
    phase_id="smoke_retreat",
    starts_below_hp_pct=0.5,
    title="Smoke Retreat",
    abilities=("smoke_retreat",),
    on_enter_event="boss_phase_changed",
)

RUSK_BLACKBANNER_BOSS_DEF = BossDef(
    boss_type="bandit_lord",
    display_name_template="Rusk Blackbanner",
    base_enemy_type="bandit_lord",
    difficulty_tier=2,
    phases=(RUSK_TOLL_BANNER_PHASE, RUSK_SMOKE_RETREAT_PHASE),
    abilities=(RUSK_TOLL_BANNER, RUSK_SMOKE_RETREAT),
    loot_table_id="bandit_lord_boss_loot",
    weakness_tags=("focus-fire", "burst", "anti-armor"),
    memory_tags=("defeated_by", "killed_hero"),
)

# ---------------------------------------------------------------------------
# WK160 item 4 — boss identity separation.
#
# BOSS_DEFS is keyed by enemy_type, so before this round EVERY bandit_lord
# (Boss Wave x2-3, Bandit Fortress POI) was registered with Rusk's def and
# renamed "Rusk Blackbanner", diluting the WK141 named encounter and letting
# any wave lord prime Blackbanner revenge state. The registry now maps
# bandit_lord to this GENERIC "Bandit Warlord" def; the named Rusk def stays
# exported and is resolved ONLY for the Blackbanner chain's own boss (see
# BossEncounterSystem._definition_for_boss).
# ---------------------------------------------------------------------------

WARLORD_BANNER = BossAbilityDef(
    ability_id="warlord_banner",
    display_name="Raider's Banner",
    trigger="phase_start",
    cooldown_ms=0,
    telegraph_ms=0,
    payload={
        "attack_bonus": 2,
        "radius_tiles": 4.5,
        "courage_bonus": 1,
        "buff_enemy_type": "bandit",
    },
)

WARLORD_RETREAT = BossAbilityDef(
    ability_id="warlord_retreat",
    display_name="Fighting Retreat",
    trigger="hp_below",
    cooldown_ms=6_000,
    telegraph_ms=1_200,
    payload={
        "defense_bonus": 2,
        "speed_multiplier": 1.15,
    },
)

WARLORD_BANNER_PHASE = BossPhaseDef(
    phase_id="warlord_banner",
    starts_below_hp_pct=1.0,
    title="Raider's Banner",
    abilities=("warlord_banner",),
)

WARLORD_RETREAT_PHASE = BossPhaseDef(
    phase_id="warlord_retreat",
    starts_below_hp_pct=0.5,
    title="Fighting Retreat",
    abilities=("warlord_retreat",),
    on_enter_event="boss_phase_changed",
)

BANDIT_WARLORD_BOSS_DEF = BossDef(
    boss_type="bandit_lord",
    display_name_template="Bandit Warlord",
    base_enemy_type="bandit_lord",
    difficulty_tier=2,
    phases=(WARLORD_BANNER_PHASE, WARLORD_RETREAT_PHASE),
    abilities=(WARLORD_BANNER, WARLORD_RETREAT),
    loot_table_id="bandit_lord_boss_loot",
    weakness_tags=("focus-fire", "burst", "anti-armor"),
    memory_tags=("defeated_by", "killed_hero"),
)


# ---------------------------------------------------------------------------
# WK160 item 4 — Demon Overlord gets a telegraphed ground slam.
#
# Reuses the cooldown-cone runtime (Ashwing's fire-breath path) with
# angle_degrees=360 so the "cone" is a full circle around the overlord:
# authoritative geometry + impact come from _resolve_cooldown_ability, so the
# heavy hit is always announced 1.4 s ahead (no untelegraphed 42-damage hits:
# payload damage 30 * the 7/5 monster scale = 42, now with a dodge window).
# Same-layer targeting is enforced by the shared cone/target helpers.
# ---------------------------------------------------------------------------

DEMON_GROUND_SLAM = BossAbilityDef(
    ability_id="demon_ground_slam",
    display_name="Ground Slam",
    trigger="cooldown",
    cooldown_ms=10_000,
    telegraph_ms=1_400,
    payload={
        "shape": "circle",
        "range": 3.5,
        "damage": 30,
        "angle_degrees": 360.0,
        "telegraph_id": "ground_slam",
        "warning_event": "demon_slam_telegraph",
        "impact_event": "demon_slam_impact",
    },
)

DEMON_OVERLORD_WRATH_PHASE = BossPhaseDef(
    phase_id="overlord_wrath",
    starts_below_hp_pct=1.0,
    title="Overlord's Wrath",
    abilities=("demon_ground_slam",),
)

DEMON_OVERLORD_BOSS_DEF = BossDef(
    boss_type="demon_overlord",
    display_name_template="The Demon Overlord",
    base_enemy_type="demon_overlord",
    difficulty_tier=5,
    phases=(DEMON_OVERLORD_WRATH_PHASE,),
    abilities=(DEMON_GROUND_SLAM,),
    loot_table_id="demon_overlord_boss_loot",
    weakness_tags=("ranged", "spread-out"),
    memory_tags=("defeated_by", "killed_hero"),
)


ASHWING_FIRE_BREATH = BossAbilityDef(
    ability_id="ashwing_fire_breath",
    display_name="Fire Breath",
    trigger="cooldown",
    cooldown_ms=9_000,
    telegraph_ms=1_400,
    payload={
        "shape": "cone",
        "range": 9.0,
        "damage": 24,
        "angle_degrees": 60.0,
        "status": "scorched",
        "telegraph_id": "fire_breath",
        "warning_event": "dragon_fire_telegraph",
        "impact_event": "dragon_fire_impact",
    },
)

ASHWING_SLEEPING_HOARD_PHASE = BossPhaseDef(
    phase_id="sleeping_hoard",
    starts_below_hp_pct=1.0,
    title="Sleeping Hoard",
    abilities=(),
)

ASHWING_AIR_AND_FIRE_PHASE = BossPhaseDef(
    phase_id="air_and_fire",
    starts_below_hp_pct=0.7,
    title="Air and Fire",
    abilities=("ashwing_fire_breath",),
    on_enter_event="boss_phase_changed",
)

ASHWING_BOSS_DEF = BossDef(
    boss_type="dragon",
    display_name_template="Ashwing the Red",
    base_enemy_type="dragon",
    difficulty_tier=6,
    phases=(ASHWING_SLEEPING_HOARD_PHASE, ASHWING_AIR_AND_FIRE_PHASE),
    abilities=(ASHWING_FIRE_BREATH,),
    loot_table_id="ashwing_hoard_loot",
    weakness_tags=("preparation", "fire-warding", "burst"),
    memory_tags=("defeated_by", "killed_hero"),
)

# WK160 item 4: the enemy_type-keyed registry holds only GENERIC identities.
# Named bosses (Rusk Blackbanner, Ashwing the Red) are granted exclusively by
# their quest chains via an explicit per-entity def (boss_def attribute /
# chain marker), never by the type registry.
BOSS_DEFS: dict[str, BossDef] = {
    WARCHIEF_BOSS_DEF.boss_type: WARCHIEF_BOSS_DEF,
    BANDIT_WARLORD_BOSS_DEF.boss_type: BANDIT_WARLORD_BOSS_DEF,
    DEMON_OVERLORD_BOSS_DEF.boss_type: DEMON_OVERLORD_BOSS_DEF,
}


def get_boss_def(boss_type: str) -> BossDef:
    """Look up a boss definition by boss type."""
    return BOSS_DEFS[str(boss_type)]


def boss_def_for_enemy_type(enemy_type: str) -> BossDef | None:
    """Return a boss definition for an enemy type, if one exists."""
    return BOSS_DEFS.get(str(enemy_type))
