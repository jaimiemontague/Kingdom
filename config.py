"""
Configuration settings for the Kingdom Sim game.
"""
from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


# WK60: Starting Buildings (Feature 6 Ã¢â‚¬â€ Make It Fun)
# Pre-constructed buildings placed around castle at game start.
# Each entry: (building_type, grid_x, grid_y)
# Castle is at (124, 124) 3x3 footprint, occupying tiles (124-126, 124-126).
# All starting buildings are 2x2.
STARTING_BUILDINGS = [
    ("warrior_guild", 128, 124),   # East of castle
    ("ranger_guild", 119, 124),    # West of castle (2 tiles gap)
    ("marketplace", 124, 128),     # South of castle
    ("food_stand", 127, 128),      # WK61-R11: east of marketplace (>=2 tile gap)
    ("guardhouse", 124, 131),      # Further south
]

# WK60: Guild Hero Cap (Feature 3 Ã¢â‚¬â€ Make It Fun)
GUILD_MAX_HEROES = 6
TEMPLE_AND_WIZARD_MAX_HEROES = 4
HEROES_PER_TAX_COLLECTOR = 6  # One collector from the start, then round up.

# WK60: Guardhouse Arrow Config (Feature 5 Ã¢â‚¬â€ Make It Fun)
GUARDHOUSE_ARROW_RANGE_TILES = 8.0
GUARDHOUSE_ARROW_DAMAGE = 12
GUARDHOUSE_ARROW_COOLDOWN = 2.0
GUARDHOUSE_ARROWS_PER_SHOT = 2  # WK61-TUNE-002: fire 2 arrows per volley
GUARDHOUSE_MAX_HP = 250  # WK61-R4-BUG-006: defensive structure HP for combat/UI state

# WK61-R4-BUG-005: heroes shop when mostly healthy (not only at 100% after WK61 HP tuning).
SHOP_MIN_HEALTH_FRACTION = 0.85

# WK61-TUNE-003: Hero rest recovery rates (5x guild, 7x inn from WK60 baseline)
GUILD_REST_RECOVERY_RATE = 0.05   # was 0.01 default (~2.5 HP/sec)
INN_REST_RECOVERY_RATE = 0.14     # was 0.02 (~7.0 HP/sec)

# WK61-FEAT-007: Enemy building priority range (enemies within this many tiles of a
# building strongly prefer attacking buildings over chasing heroes)
ENEMY_BUILDING_PRIORITY_RANGE_TILES = 10


@dataclass(frozen=True)
class DifficultyConfig:
    """WK60: Difficulty system tuning knobs (Feature 8 Ã¢â‚¬â€ Make It Fun)."""
    default_difficulty: str = "normal"  # easy, normal, hard
    easy_spawn_interval_mult: float = 1.5
    easy_enemy_count_mult: float = 0.6
    easy_enemy_hp_mult: float = 0.7
    easy_enemy_damage_mult: float = 0.7
    hard_spawn_interval_mult: float = 0.7
    hard_enemy_count_mult: float = 1.5
    hard_enemy_hp_mult: float = 1.15
    hard_enemy_damage_mult: float = 1.3


@dataclass(frozen=True)
class WaveEventConfig:
    """WK60: Wave events system tuning knobs (Feature 1 Ã¢â‚¬â€ Make It Fun)."""
    first_event_minute: float = 2.0   # WK61-R10: was 3.0
    interval_minutes: float = 1.75    # WK61-R10: was 2.5
    warning_seconds: float = 10.0
    max_enemy_cap_overflow: float = 1.5  # wave events can temporarily exceed MAX_ALIVE_ENEMIES by this factor


@dataclass(frozen=True)
class InitialWaveConfig:
    """WK137: scripted first assault Ã¢â‚¬â€ fires once at trigger_sec, independent of the WK60 table.

    trigger_sec/goblin_count read env overrides so QA and the PM capture rig can
    re-time / re-size the wave without code edits (KINGDOM_INITIAL_WAVE_SEC=3 for captures).
    """
    enabled: bool = True
    trigger_sec: float = float(os.getenv("KINGDOM_INITIAL_WAVE_SEC", "30.0"))  # sim-seconds
    goblin_count: int = int(os.getenv("KINGDOM_INITIAL_WAVE_GOBLINS", "5"))   # wk175: 11 -> 5 (goblin HP 40 -> 100 keeps the wave's total HP); WK147 lever
    reward_gold: int = 60
    name: str = "Goblin Warband"
    # WK137 r2: clustered-spawn jitter half-width (tiles). 0 = all enemies on one
    # tile (hardest focus-fire); larger = looser pack. The initial wave lands in a
    # +/- cluster_jitter_tiles box around ONE edge anchor so it engages the hero
    # line as a focus-firing pack instead of the r1 strung-out trickle (diagnosed
    # at 222-tile initial spread -> heroes mopped up at full HP; clustered ~4 tiles).
    # Env-tunable for the QA sweep (KINGDOM_INITIAL_WAVE_JITTER).
    cluster_jitter_tiles: int = int(os.getenv("KINGDOM_INITIAL_WAVE_JITTER", "2"))
    # WK137 r3: spawn DISTANCE (tiles) from the castle centre for the initial wave's
    # "clustered_near" placement. r2 spawned at the map edge (~125 tiles away) so the
    # wave needed ~30 s to cross the map; rangers leveled up off fog-reveal XP during
    # that march (level_up = +20 max_hp + FULL HEAL) and met the wave at 140-160 hp,
    # making the plan's level-1 (60 hp) balance math unreachable. Spawning the cluster
    # a short bearing-and-distance from the castle makes the pack engage ~35-40 s while
    # heroes are still level 1. Keep >= ENEMY_BUILDING_PRIORITY_RANGE_TILES (10) + a few
    # tiles so the wave does not materialise inside the town. Env: KINGDOM_INITIAL_WAVE_DIST.
    # r3 tuned to 29 (measured IN-PROCESS, the QA probe/pytest path). At
    # goblin_count=10/jitter=2 this lands the engagement ~32-35 s while heroes are still
    # ~level 1, and the 10-seed matrix passes BOTH the H=10 band (9/10 wins, 1.00 mean
    # deaths <= 1.5) AND the H=8 band (10/10 wins, 1.30 in [1.0,4.5]) Ã¢â‚¬â€ the H=8 band that
    # r2's edge-spawn (0.60 deaths) could NOT reach. It also keeps the QA pytest hard-gate
    # green (3-seed [11,23,37] H=10 mean 1.00 <= 1.5). The H=6 "hard-matched" band stays
    # unreachable with the dist/jitter/count levers: hero deaths scale TOGETHER across
    # hero counts (dispersion-driven), so making the wave lethal to 6 clumped heroes
    # over-kills the 10-hero line first Ã¢â‚¬â€ that needs a Sovereign lever (hero pre-wave
    # leveling cap / +1 warchief / band revision). See the r3 log for the full sweep.
    # Closer distances (<=25) over-kill the 10-line (H=10 > 1.5); farther (>=32) let
    # rangers level up so H=8 falls below 1.0 Ã¢â‚¬â€ 29 is the narrow band that hits both.
    spawn_dist_tiles: int = int(os.getenv("KINGDOM_INITIAL_WAVE_DIST", "29"))


DIFFICULTY = DifficultyConfig()
WAVE_EVENT = WaveEventConfig()
INITIAL_WAVE = InitialWaveConfig()

# WK61-R10: economy pacing (playtest polish)
# Larger payments at the existing town cadence avoid extra collector trips.
# In a 16-hero opening, town growth and the market each supply roughly half
# the increase in treasury deliveries. Prices and hero taxes are unchanged.
NEUTRAL_TAX_PER_MINUTE = {"house": 13.5, "farm": 18.0, "food_stand": 30.0}
NEUTRAL_TAX_BATCH_GOLD = 3
TRADING_POST_INCOME_INTERVAL_SEC = 5.0
ECONOMY_TAX_RATE_MULT = 1.4  # optional shop-sale multiplier; not applied to global TAX_RATE

# WK61-R10: spawner pacing
SPAWNER_INITIAL_NO_SPAWN_MS = 1500
SPAWNER_FIRST_WAVE_INTERVAL_MS = 3500
SPAWNER_EXTRA_SPAWN_DELAY_MS = 5000
SPAWNER_GOBLIN_INTERVAL_MULT = 2

# WK61-R10: hero hunger meals at food stands
HUNGER_INTERVAL_MS = 60_000  # WK61-R12: 1 min for faster playtest feedback
FOOD_MEAL_COST_GOLD = 5
FOOD_MEAL_HUNGER_RESET = True

# Passive market production goes into the shop until collected. Upgrading
# one shop accelerates its payout clock without changing the per-sale tax.
MARKETPLACE_PASSIVE_TAX_INTERVAL_MS = 30_000
MARKETPLACE_PASSIVE_TAX_MIN = 76
MARKETPLACE_PASSIVE_TAX_MAX = 174
MARKETPLACE_UPGRADE_COST = 750
MARKETPLACE_UPGRADE_RATE_MULT = 1.5
# Market sales use a multiple of the normal tax cut, capped at the price.
MARKETPLACE_SALE_TAX_MULT = 2.0


# Speed tiers (wk12 Chronos: 5-tier player-facing speed control)
SPEED_PAUSE = 0.0
SPEED_SUPER_SLOW = 0.2
SPEED_SLOW = 0.5
SPEED_NORMAL = 1.0
SPEED_FAST = 2.0
DEFAULT_SPEED_TIER = SPEED_NORMAL
SPEED_TIER_NAMES = {
    SPEED_PAUSE: "Paused",
    SPEED_SUPER_SLOW: "Super Slow",
    SPEED_SLOW: "Slow",
    SPEED_NORMAL: "Normal",
    SPEED_FAST: "Fast",
}


# Research timer (wk15: timed research for Marketplace/Blacksmith/Library)
RESEARCH_POTIONS_DURATION_MS = 30_000  # 30s for potions
RESEARCH_DURATION_MS_PER_100_GOLD = 10_000  # e.g. 200 cost = 20s, 300 = 30s

# Flat module-level config constants (the canonical surface consumers import).
# Window settings
WINDOW_WIDTH = 1920
WINDOW_HEIGHT = 1080
FPS = 60
PROTOTYPE_VERSION = "1.6.1"
GAME_TITLE = "Kingdom Sim (Prototype v1.6.1) Ã¢â‚¬â€ Items, Inventory, & Quests"
DEFAULT_BORDERLESS = True

# Determinism / simulation settings (env-driven; read at import time)
DETERMINISTIC_SIM = os.getenv("DETERMINISTIC_SIM", "0") == "1"
SIM_TICK_HZ = int(os.getenv("SIM_TICK_HZ", str(FPS)))
SIM_SEED = int(os.getenv("SIM_SEED", "1"))
EARLY_PACING_NUDGE_MODE = os.getenv("EARLY_PACING_NUDGE_MODE", "auto")

# Map settings
TILE_SIZE = 32
MAP_WIDTH = 250
MAP_HEIGHT = 250

# 2D unit sprite raster size (PNG scale for heroes/enemies/workers). Simulation grid stays TILE_SIZE px/tile.
UNIT_SPRITE_PIXELS = int(os.getenv("KINGDOM_UNIT_SPRITE_PX", "48"))
# World scale stays independent of texture resolution. The 48px option
# keeps the old atlas memory budget for lower-end systems.
UNIT_ATLAS_CELL_PX = 48 if os.getenv("KINGDOM_LOW_MEMORY_ATLAS") == "1" else 96

# Ursina 3D: worker billboards (see ``ursina_renderer.PEASANT_SCALE_*``).
# The miniatures share a square projection. Env: KINGDOM_URSINA_WORKER_SCALE,
# KINGDOM_URSINA_WORKER_Y_MUL.
# Default 0.42 Ã¢â€°Ë† 1.5Ãƒâ€” the prior 0.28 pass (readability vs heroes); tune with env / Y_MUL as needed.
URSINA_WORKER_BILLBOARD_BASE = float(os.getenv("KINGDOM_URSINA_WORKER_SCALE", "0.42"))
URSINA_WORKER_BILLBOARD_Y_SCALE_MUL = float(os.getenv("KINGDOM_URSINA_WORKER_Y_MUL", "1.0"))

# WK46 Stage 3: Lumberjack builders (local wood, per BuilderPeasant).
BUILDER_CHOP_DURATION_S = 5.0
BUILDER_HARVEST_DURATION_S = 5.0
BUILDER_WOOD_COST_HOUSE = 10
BUILDER_WOOD_COST_FOOD_STAND = 10
BUILDER_WOOD_COST_FARM = 20
BUILDER_MIN_CHOP_GROWTH = 0.50

# Camera / view settings
CAMERA_SPEED_PX_PER_SEC = 900
CAMERA_EDGE_MARGIN_PX = 40
ZOOM_MIN = 0.3
ZOOM_MAX = 5.0
ZOOM_STEP = 1.15

# Colors
COLOR_GRASS = (34, 139, 34)
COLOR_WATER = (65, 105, 225)
COLOR_PATH = (139, 119, 101)
COLOR_TREE = (0, 100, 0)
COLOR_UI_BG = (40, 40, 50)
COLOR_UI_BORDER = (80, 80, 100)
COLOR_GOLD = (255, 215, 0)
COLOR_WHITE = (255, 255, 255)
COLOR_BLACK = (0, 0, 0)
COLOR_RED = (220, 20, 60)
COLOR_GREEN = (50, 205, 50)
COLOR_BLUE = (70, 130, 180)

# Building settings
# WK70 Round C-1 (Move 10 / kills L7): these 4 maps are now DERIVED back-compat views of
# the single source of truth `game.content.buildings.BUILDING_DEFS`. They are byte-identical
# (keys + values) to the pre-WK70 hand-authored dicts (guarded by
# tests/test_wk70_building_registry.py). Edit BUILDING_DEFS, not these. Membership rules:
#   COSTS/MAX_OCCUPANTS  -> exclude lairs (they hit Building.__init__ defaults), include POIs
#   SIZES/COLORS         -> include lairs + POIs
# Import is safe: BUILDING_DEFS imports nothing from game.entities at load time (config is a
# leaf imported by ~152 files, including the game.entities/game.systems graph, so it must not
# import that graph back). The BuildingType-coverage assert lives in game.content.buildings,
# which validates against a standalone load of game/entities/buildings/types.py (a pure enum,
# no config dependency) Ã¢â‚¬â€ see assert_building_type_coverage() there, run at its import.
from game.content.buildings import BUILDING_DEFS

BUILDING_COSTS = {k: d.cost for k, d in BUILDING_DEFS.items() if not d.is_lair}
BUILDING_SIZES = {k: d.size for k, d in BUILDING_DEFS.items()}          # incl. lairs + POIs
BUILDING_COLORS = {k: d.color for k, d in BUILDING_DEFS.items()}       # incl. lairs + POIs

# Building constraints (mutually exclusive buildings)
BUILDING_CONSTRAINTS = {}

# Building prerequisites (required buildings)
BUILDING_PREREQUISITES = {
    "temple": [],
}

# Inn economy (WK18): entry and loiter fees; heroes with gold < 1 are ejected
INN_ENTRY_FEE = 2
INN_LOITER_FEE_GOLD_PER_SEC = 0.5

# Max heroes that can be inside a building at once (0 = not enterable in this sprint)
# WK70: derived view of BUILDING_DEFS (excludes lairs, which hit Building.__init__ default 8).
BUILDING_MAX_OCCUPANTS = {
    k: d.max_occupants for k, d in BUILDING_DEFS.items() if not d.is_lair
}

# Fog: player building line-of-sight (WK34; SimEngine `GameEngine` / `SimEngine._update_fog_of_war`)
# All constructed player buildings (excl. castle, neutrals, lairs) get a revealer at the
# building center. Guild hiring halls use 3D prefabs that often read slightly past the
# logical 2Ãƒâ€”2 sim footprint in Ursina, so fog can look "hugged" to the mesh; the extra
# is additive and tunable.
PLAYER_BUILDING_VISION_TILES = 3
PLAYER_GUILD_TYPES = frozenset({"warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild"})
PLAYER_GUILD_EXTRA_VISION_TILES = 2

# Hero settings
# WK60: doubled from 50 (Feature 4 Ã¢â‚¬â€ Make It Fun). WK174 L2 (owner directive
# 2026-12-16, "I should always feel like I need more heroes and never have enough
# gold to afford them"): 100 -> 300, so a replacement costs ~a minute of income
# instead of ~15 s. The UI reads this constant (hire button, H hotkey, welcome
# card). STARTING_GOLD scales with it (16 hires). ONE-LINE REVERT: 100.
HERO_HIRE_COST = 300
HERO_BASE_HP = 60  # WK61-TUNE-004: reduced from 100 (heroes fragile early, tough with levels)
HERO_BASE_ATTACK = 10
HERO_BASE_DEFENSE = 5
# Below this fraction (inclusive), a safe place to heal beats a call to arms.
HERO_EMERGENCY_RETREAT_HP_FRACTION = 0.20
# WK174 L1 (owner ruling 2026-12-16, "the no free full heal sounds like a good
# idea"): a level-up heals only the max HP it adds (+20), no longer a full heal,
# so a wounded hero who levels mid-fight stays wounded. ONE-LINE REVERT: True
# restores the old full heal on level-up.
HERO_LEVEL_UP_FULL_HEAL = False
HERO_SPEED = 120.0  # px/sec (baked: old 2 * 60)

# WK124-T3a: Wizard ranged identity (spell attack). Wizard-gated in Hero.__init__
# / Hero.get_ranged_spec Ã¢â‚¬â€ these never alter ranger/cleric/warrior values.
WIZARD_ATTACK_RANGE_TILES = 4.5   # spell stand-off range (tiles); * TILE_SIZE = px
WIZARD_SPELL_COLOR = (170, 90, 230)  # arcane purple magic projectile tint (RGB)
WIZARD_SPELL_SIZE_PX = 4             # magic projectile billboard size (px)

# WK124-T4a: Cleric heal tuning (ClericHealSystem reads these).
CLERIC_HEAL_RADIUS_TILES = 4        # heal an allied hero within this radius (tiles)
CLERIC_HEAL_AMOUNT = 8             # HP restored per heal
CLERIC_HEAL_COOLDOWN_MS = 2500      # per-cleric cooldown between heals (sim-ms)
CLERIC_HEAL_MIN_TARGET_PCT = 0.85   # only heal allies below this health fraction

# Enemy settings
# WK149: exact 1.40x outgoing monster-damage scale.  Keep this as a rational
# pair so integer combat never depends on floating-point or banker's rounding.
# Enemy difficulty is composed first; the final outgoing hit is scaled once.
MONSTER_DAMAGE_SCALE_NUMERATOR = 7
MONSTER_DAMAGE_SCALE_DENOMINATOR = 5

GOBLIN_HP = 100  # wk175: 40 -> 100 (see the monster HP note below)
GOBLIN_ATTACK = 7
GOBLIN_SPEED = 90.0  # px/sec (baked: old 1.5 * 60)
GOBLIN_SPAWN_INTERVAL = 3500   # wk15: lower = more frequent waves (was 5000)

# Global ceiling on simultaneously-alive enemies (SimEngine admission rule for
# trickle + lair spawns; wave events may overflow it by
# WAVE_EVENT.max_enemy_cap_overflow, i.e. 1.5x = 180).
# WK61-R12: raised from 48 for doubled wave counts (-> 80).
# WK173 (owner ruling 2026-12-15, "raise the enemy limit to 120"): 80 -> 120.
# wk175: 120 -> 220 so the new NORMAL/HARD raider caps (160/190) fit under it
# with room for ambient lair defenders (Jaimie's monster targets, 2026-12-19).
MAX_ALIVE_ENEMIES = 220

# Additional enemy types (lairs)
# wk175 monster HP x5 (Jaimie 2026-12-19: "some like spiders need like 5x the
# hp", "watching low level rangers one-shot them is not satisfying"; after the
# spider change: "spiders hp is great now. wolfs, skeletons, and probably others
# need the same, evaluate all npcs as compared to spiders"). Every hostile got
# the spider's 5x so their relative toughness is unchanged: spider 18 -> 90,
# wolf 30 -> 150, goblin 40 -> 200, skeleton archer 40 -> 200, bandit 42 -> 210,
# skeleton 55 -> 275, goblin warchief (2x goblin) 80 -> 400, bandit lord
# 300 -> 1500, demon overlord 500 -> 2500, dragon 650 -> 3250. Attack, speed,
# XP and gold are unchanged.
SPIDER_HP = 90
BANDIT_HP = 105
BANDIT_LORD_HP = 750
DEMON_OVERLORD_HP = 1250
DRAGON_HP = 1625
WOLF_HP = 90
# wk178 graveyard undead: a slow, tough shambler (spider-referenced like the
# rest: ~15 hits from a fresh ranger, hits like a bandit, walks at 60% of one).
ZOMBIE_HP = 150
ZOMBIE_ATTACK = 10
ZOMBIE_SPEED = 60.0  # px/sec
WOLF_ATTACK = 6
WOLF_SPEED = 138.0  # px/sec (baked: old 2.3 * 60)

SKELETON_HP = 140  # wk175: 55 -> 140
SKELETON_ATTACK = 9
SKELETON_SPEED = 66.0  # px/sec (baked: old 1.1 * 60)

# Skeleton Archer (ranged kiter)
SKELETON_ARCHER_HP = 90  # wk175: 40 -> 90
SKELETON_ARCHER_ATTACK = 6
SKELETON_ARCHER_SPEED = 81.0  # px/sec (baked: old 1.35 * 60)
SKELETON_ARCHER_ATTACK_RANGE_TILES = 6.0
SKELETON_ARCHER_MIN_RANGE_TILES = 2.0
SKELETON_ARCHER_ATTACK_COOLDOWN_MS = 1400

# WK147: Go-To Flag (cheap local hero nudge; implemented as bounty_type="goto").
GOTO_FLAG_COST = 10
GOTO_FLAG_ATTRACT_RADIUS_TILES = 15
GOTO_FLAG_STRONG_RADIUS_TILES = 5
GOTO_FLAG_BUILDING_PROXIMITY_TILES = 5
GOTO_FLAG_HOTKEY = "n"

# Lair settings (release tuning)
# (~2/3 reduction from 6 -> 2)
LAIR_INITIAL_COUNT = 5   # WK60: raised from 4 for more early pressure

# Optional enemy commander. Only the approach to town and eligible regrowth
# sites are discretionary. Time is simulation time, including at Fast speed.
COMMANDER_INTERVAL_MS = 60_000
COMMANDER_REPLY_WINDOW_MS = 15_000
COMMANDER_RALLY_RADIUS_TILES = 12
COMMANDER_ARRIVAL_TILES = 2
COMMANDER_STUCK_MS = 6_000
# WK167 NORMAL opening-curve retune (evidence: wk164 Playtest Lab +
# .cursor/plans/evidence/wk167_opening/). The W0-B envelope (75/360/0.5, no
# stagger, no cap) synchronized all five lairs at t=75 s and dumped 36-42
# enemies in the first active minute (73-110/min by minutes 2-6) onto a
# garrison the 0:30 warband had just mauled: 5/10 NORMAL Lab seeds lost the
# castle before sim-minute 5. Difficulty still composes multiplicatively in
# game/systems/lairs.py, so HARD remains ~1.43x faster at every instant.
LAIR_OPENING_DORMANT_SECONDS = 120.0   # wk167: was 75.0 (W0-B)
LAIR_OPENING_RAMP_END_SECONDS = 900.0  # wk167: was 360.0 (W0-B)
LAIR_OPENING_INITIAL_RATE = 0.35       # wk167: was 0.5 (W0-B)
# WK167 NEW levers (0 = disabled).
# Per-lair onset stagger: lair i starts its dormancy+ramp envelope i*stagger
# seconds later (slot stamped at placement), so the five lairs no longer
# synchronize their onset: 2:00 / 2:35 / 3:10 / 3:45 / 4:20.
LAIR_OPENING_STAGGER_SECONDS = 35.0
# Cap on simultaneous ALIVE lair-sourced attackers while the opening ramp runs
# (scaled by difficulty enemies_per_wave multiplier in LairSystem._opening_cap:
# NORMAL 20 / HARD 30 / EASY 12). Negative-feedback: lairs hold only while the
# standing lair swarm is uncleared, and release without burst debt.
LAIR_OPENING_ALIVE_CAP = 20
LAIR_MIN_DISTANCE_FROM_CASTLE_TILES = 15  # WK60: reduced from 18 (lairs feel closer, more threatening)

# --- wk178 graveyards (Jaimie 2026-12-19: Majesty-style "every 15 heroes that
# died or so, it'd make a graveyard that would be around town and occasionally
# pump out a skeleton or a zombie ... do it for every 20 heroes").
# Every GRAVEYARD_DEATHS_PER_GRAVEYARD hero deaths raise one graveyard on open
# ground GRAVEYARD_MIN..MAX_DIST_TILES from the castle. It is a lair (heroes can
# raze it, bounties can target it) that never sends war parties: every
# GRAVEYARD_SPAWN_INTERVAL_SEC it raises one skeleton or zombie, holding while
# GRAVEYARD_MAX_ALIVE of its undead still walk.
GRAVEYARD_DEATHS_PER_GRAVEYARD = 20
GRAVEYARD_MAX = 6
GRAVEYARD_SPAWN_INTERVAL_SEC = 40.0
GRAVEYARD_MAX_ALIVE = 4
GRAVEYARD_MIN_DIST_TILES = 7
GRAVEYARD_MAX_DIST_TILES = 16
GRAVEYARD_STASH_GOLD = 60
LAIR_STASH_GROWTH_PER_SPAWN = 8
ROGUE_LAIR_GOLD_THRESHOLD = 100

# WK170a Ã¢â‚¬â€ Lair War Parties ("the lairs pump out raiders"; diagnosis:
# tmp/wk170a/diagnosis.md). Ambient lair spawns have NO objective Ã¢â‚¬â€ global-
# nearest targeting turns them into hero hunters in the wilds, so the stream
# that reaches the town is stragglers. Living lairs now ALSO muster a small,
# lair-typed war party on a cadence; its members leave together from the lair
# side facing the kingdom, march on the player building nearest that lair,
# fight back when struck (leashed), and free-roam only once their objective
# falls. Destroying a lair ends its parties. The wk167 opening is untouched:
# the stream starts when the opening window closes and ramps in. Bounded by its
# own concurrent cap and the global MAX_ALIVE_ENEMIES (80 -> 120 in wk173).
LAIR_RAID_STREAM_ENABLED = True
# wk170g LATE shape (every tier): stream starts when the opening window closes,
# party size 50% -> 100% over the first minute, flat alive cap. Since the early
# storm below it is EASY's shape and the whole-game fallback when the early storm
# is switched off.
LAIR_RAID_START_SECONDS = LAIR_OPENING_RAMP_END_SECONDS  # 900 s
LAIR_RAID_RAMP_SECONDS = 60.0  # "the storm arrives": party size 50% -> 100% over the first minute
# --- early storm (Jaimie live-playtest verdict 2026-12-10, UNSEALS the pre-15:00
# window: "not enough monsters, you've been surviving for several minutes with
# just a few [heroes], you should be dead by now" / "you should NEED to
# [rebuild guilds and recruit more heroes] to survive"). Evidence: on NORMAL,
# minutes ~1:40-5:00 sat at 0-3 enemies after the 0:30 Goblin Warband, then the
# full storm landed as a cliff at 15:00. NORMAL/HARD lairs now start marching
# war parties in minute 3 and the storm climbs a (gently convex) slope to the
# full wk170g storm at 15:00 - a slope, not a cliff. The cadence (interval/5
# between parties, alternating directions) is the wk170g rhythm from the first
# party on; what ramps is party size and the alive-raider budget. Measured
# (tmp/early_storm/, subprocess A/B pairs, NORMAL): 8 warriors hired at 0:00
# and left alone now fall in minutes 4-8 (8/9 seeds that survive the warband;
# 6/9 held past 12:00 before); a player who only re-hires toward 12 heroes
# survives 20:00 on 6/8 seeds (4/4 canonical; the old cliff: 6/8, 2/4), and one
# who also REBUILDS razed guilds survives 8/8. Raiders keep their OWN budget
# (never the wk167 opening ambient cap), so the opening's ambient lair spawns are
# byte-identical with or without the stream. A lair still sends nothing before
# its own wk167 staggered wake-up (2:00 / 2:35 / 3:10 / 3:45 / 4:20), so the
# five war fronts open one by one. EASY keeps the late 15:00 storm (a newcomer
# still gets a life); the 0:30 warband, wk137 bands and LAIR_OPENING_* are
# untouched. ONE-LINE REVERT: set False -> the wk170g shape at every tier.
# --- WK174 (owner directive 2026-12-16, after playing Normal: "starting at 3:00
# is too late for war parties"): the first war party now musters at 1:30 NORMAL /
# 1:15 HARD (EASY unchanged at 15:00), and each lair's war front opens on its OWN
# schedule (LAIR_RAID_FRONT_STAGGER_SECONDS_BY_DIFFICULTY below) instead of
# waiting for its wk167 ambient wake-up Ã¢â‚¬â€ that gate held every front shut until
# 2:00+, so moving the start alone did nothing. The slope start fractions and
# exponents below were refit so the 6:00-15:00 alive-raider budget stays within
# +-10% of the wk172a curve; what got busier is the opening (1:30-5:00). Measured
# (tmp/wk174_raids/, 8 seeds, LLM off, heroes' lair-hunt drive 2:00 -> 8:00): with
# re-hiring toward 12 heroes, enemies within 20 tiles of the castle over 2:00-4:00
# rose 2.4 -> 5.4 and the first raider comes within 12 tiles of the castle at
# 1:43-2:26 (was 3:08-3:31), while 20:00 survival held (6/8 -> 6/8; also 6/8 ->
# 6/8 when razed guilds are rebuilt). The wk167 ambient opening (LAIR_OPENING_*)
# is byte-identical. The one-line revert above still restores the wk170g shape.
LAIR_RAID_EARLY_STORM_ENABLED = True
# --- wk175 (Jaimie 2026-12-19, after five "not enough monsters" verdicts; targets
# for monsters within ~20 tiles of the castle on NORMAL: 5-10 by minute 2, 15-25
# by minute 5, 40+ by minute 10). Measured on tools/raid_pressure_probe.py
# (near20 ~= 0.45 x the alive-raider budget at 5:00, ~0.3 at 10:00), so NORMAL's
# budget now reads 18 at 1:00 -> 32 at 5:00 -> 60 at 10:00 -> 96 at 15:00
# (was 17 -> 19 -> 34 -> 70) with 2.5x tougher monsters (monster HP note near
# GOBLIN_HP), parties leave at 80% size from the first muster,
# and all five war fronts open within ~22 s of 1:00 instead of one every 34 s.
# HARD sits above NORMAL everywhere; EASY is untouched (not yet ruled on).
# The F6/F7 raid-intensity dial (LAIR_RAID_INTENSITY_*) scales this whole curve.
# History of the earlier shapes (wk170a/g, wk172a, wk174) is in git.
LAIR_RAID_START_SECONDS_BY_DIFFICULTY = {"easy": 900.0, "normal": 60.0, "hard": 52.0}
# WK174: war-front stagger (sim-seconds). Early storm: the lair in placement slot
# i opens its war front at the tier start + i * stagger, decoupled from its wk167
# ambient wake-up (2:00 / 2:35 / 3:10 / 3:45 / 4:20, unchanged), so the five fronts
# still open one by one. NORMAL/HARD = interval + interval/5 (28+5.6 / 22+4.4) so
# each front opens exactly on its own pulse grid: NORMAL 1:30 / 2:04 / 2:37 / 3:11
# / 3:44, HARD 1:15 / 1:41 / 2:08 / 2:34 / 3:01. EASY 0.0: every front opens with
# its 15:00 storm, as before (every lair woke long before 15:00).
# wk175: stagger = interval / 5, so every front opens exactly on its lair's first
# pulse (NORMAL 1:00 / 1:04 / 1:08 / 1:12 / 1:16; HARD 0:52 .. 1:05). HARD starts
# at 52 s, not 50: the tests keep every start > 10x the WK67 300-tick window.
LAIR_RAID_FRONT_STAGGER_SECONDS_BY_DIFFICULTY = {"easy": 0.0, "normal": 4.0, "hard": 3.2}
# The slope reaches the full wk170g storm here (party scale + alive cap below).
# EASY = 900 + LAIR_RAID_RAMP_SECONDS (its 60 s ramp, unchanged).
LAIR_RAID_FULL_STORM_SECONDS_BY_DIFFICULTY = {"easy": 960.0, "normal": 900.0, "hard": 900.0}
# Party size at the first muster as a fraction of the full party, sloping to 1.0
# at full storm. wk172a: NORMAL 0.35 -> goblin/wolf/crypt 5, spider 7, bandit 4 at
# 3:00 (big enough to read as a war party). WK174: NORMAL 0.5 -> 8 / 10 / 5 at
# 1:30 (bigger opening pushes reach the town); HARD 0.4 (unchanged) -> 8 / 11 / 6
# at 1:15, still >= NORMAL's. EASY 0.5 = its wk170g ramp.
# Smaller opening parties allow recovery after the warband. Hard has the larger
# base party scale and still sends more attackers on its first pulse.
LAIR_RAID_SLOPE_PARTY_FRACTION_BY_DIFFICULTY = {"easy": 0.5, "normal": 0.62, "hard": 0.46}
# Alive-raider budget at the first muster as a fraction of the tier cap, sloping
# to 1.0 at full storm. This is the pressure dial of the slope (production runs
# well ahead of it, so the field rides the budget). wk172a (start 3:00 / 2:30):
# NORMAL 0.18 of the 70 cap: 13 raiders at 3:00 -> 16 at 5:00 -> 27 at 8:00 -> 37
# at 10:00 -> 49 at 12:00 -> 70 at 15:00; HARD 0.24 of 90: 22 at 2:30 -> 27 at
# 5:00 -> 40 at 8:00 -> 66 at 12:00 -> 90.
# WK174 refit (start 1:30 / 1:15; 6:00-15:00 within +-10% of wk172a):
# NORMAL 0.24: 17 at 1:30 -> 17 at 3:00 -> 19 at 5:00 -> 20 at 6:00 -> 26 at 8:00
# -> 34 at 10:00 -> 46 at 12:00 -> 70 at 15:00. The opening is budget-bound (the
# field rides the budget and pulses are held at it), so the 2:00-4:00 pressure is
# this start value: 0.15 (11 raiders) only lifted near-castle density 1.5x; 0.24
# with the bigger parties above gives ~2.2x. HARD 0.2: 18 at 1:15 -> 20 at 3:00 ->
# 26 at 5:00 -> 30 at 6:00 -> 40 at 8:00 -> 52 at 10:00 -> 66 at 12:00 -> 90 at
# 15:00 (strictly above NORMAL at every second). EASY 1.0 = flat (wk170g).
# wk175: NORMAL 0.19 of 96 = 18 raiders at 1:00; HARD 0.2 of 143 = 29 at 0:52.
LAIR_RAID_SLOPE_CAP_FRACTION_BY_DIFFICULTY = {"easy": 1.0, "normal": 0.15, "hard": 0.12}
# Slope shape: level = start + (1 - start) * progress ** exponent (1.0 = linear),
# applied to both party size and budget. 1.6 = gently convex: the early fronts
# bite (a few heroes die), the middle stays holdable by a recruiting player, the
# last minutes climb into the storm. Measured: linear (1.0, cap 0.15) had the
# re-hiring 12-hero player losing the castle at ~13:45 on 3/8 NORMAL seeds;
# 1.6 held all four canonical seeds to 22:00 (2.0 let one static-8 seed hold to
# 10:08 - too soft). WK174: with the slope now starting at 1:30 / 1:15, NORMAL
# 2.45 (flat near its 0.24 start through ~6:00, then the climb) / HARD 1.65 keep
# the 6:00-15:00 budget within +-10% of that wk172a 1.6 curve (NORMAL 20/26/34/46/70
# vs 19/27/37/49/70; HARD 30/40/52/66/90 vs 31/40/52/66/90).
# wk175: NORMAL 1.4 -> budget 18 / 32 / 60 / 96 at 1:00 / 5:00 / 10:00 / 15:00;
# HARD 1.3 -> 29 / 52 / 93 / 143.
LAIR_RAID_SLOPE_EXPONENT_BY_DIFFICULTY = {"easy": 1.0, "normal": 1.4, "hard": 1.5}
# --- wk170a crank (Jaimie live-playtest verdict 2026-12-10: "not nearly enough
# monsters, needs like 10-100x more production from lairs"). Sized so the alive
# plateau holds near the cap in REAL sessions: by 15:00 heroes have typically
# razed 1-3 of the 5 lairs and kill a raider ~30 s after it leaves, so each LIVE
# lair must out-produce attrition on its own. Nominal production with all 5
# lairs alive: easy 112, normal 161, hard 286 raiders/min (first ship: 6.7 /
# 11.3 / 24 -> ~17x / ~14x / ~12x); the alive cap below bounds the field, so
# surplus production only means faster refills, never more monsters.
# Seconds between one lair's war parties (lairs are phase-offset so the base
# sees a distinct party every interval/5 s from alternating directions:
# easy 6.4 s, normal 5.6 s, hard 4.4 s).
# wk175: NORMAL 28 -> 20 (more production mid-game; measured +8% near town at 5:00),
# HARD 22 -> 16 so HARD still pulses faster than NORMAL.
LAIR_RAID_INTERVAL_SEC_BY_DIFFICULTY = {"easy": 32.0, "normal": 20.0, "hard": 16.0}
# Party size = round(len(roster) * scale); the rosters below are the scale-1.0 party.
# wk175: every tier x0.6 (was 4 / 5 / 7) when monster HP went up 2.5x, measured
# with tools/raid_pressure_probe.py (16-hero hire-only keeper, 8 seeds, NORMAL):
# ~5 monsters near town at minute 2, ~21 at 5, ~30 at 7-8, ~2 hero deaths a
# minute, gold 100-350 from minute 4; that weak keeper loses 7/8 castles by
# ~10:00 (x0.5: 4/8). Full parties (goblin/wolf/crypt/spider/bandit):
# easy 7/7/7/10/5, normal 9/9/9/12/6, hard 16/16/16/21/11.
LAIR_RAID_PARTY_SCALE_BY_DIFFICULTY = {"easy": 2.4, "normal": 3.0, "hard": 5.25}
# Target plateau of simultaneously-alive raiders (all lairs); mustering never
# exceeds it. NOTE: every lair spawn (raiders included) is admitted under the
# SimEngine-wide MAX_ALIVE_ENEMIES (120 since wk173, all difficulties), so the
# realised plateau is <= 120 minus trickle/ambient/wave occupancy. At 80 that
# ceiling bound first and HARD's 90 was unreachable; at 120 it sits above every
# tier's cap here, so HARD's 90 is reachable (these caps are unchanged).
# wk175: NORMAL 70 -> 96, HARD 90 -> 143, EASY 38 -> 23 (the curve's 160 / 190 /
# 38 x0.6, see the party-scale note above). MAX_ALIVE_ENEMIES is 220 so the dial
# has headroom above every raider cap.
LAIR_RAID_ALIVE_CAP_BY_DIFFICULTY = {"easy": 23, "normal": 96, "hard": 143}
# Wave legibility at the plateau: a due party only departs if at least this
# fraction of it fits under the cap; otherwise that pulse is held (no debt), so
# top-ups arrive as real groups instead of a 1-2 monster dribble.
LAIR_RAID_MIN_PARTY_FRACTION = 0.5
# Negative feedback (first ship's NORMAL-safety lever): while the castle is under
# attack (Building.is_under_attack, 3 s recent-damage window Ã¢â‚¬â€ never is_damaged),
# due parties are held. OFF since the crank verdict: with a 60-75 raider storm
# the castle is under attack almost continuously and the hold would collapse
# the stream. Flip to True to restore the first-ship behaviour.
LAIR_RAID_HOLD_WHILE_CASTLE_UNDER_ATTACK = False
# Lair-type-appropriate party rosters (enemy_type names; cycled for bigger parties).
LAIR_RAID_ROSTERS = {
    "goblin_camp": ("goblin", "goblin", "goblin"),
    "wolf_den": ("wolf", "wolf", "wolf"),
    "skeleton_crypt": ("skeleton", "skeleton_archer", "skeleton"),
    "spider_nest": ("spider", "spider", "spider", "spider"),
    "bandit_camp": ("bandit", "bandit"),
}
LAIR_RAID_LEASH_TILES = 6.0  # a struck raider fights back, but resumes the march past this
LAIR_RAID_REENGAGE_COOLDOWN_SEC = 1.5  # after a leash snap-back, ignore hits this long
LAIR_RAID_RELEASE_TILES = 12.0  # objective fell with the raider this close -> free-roam in town
LAIR_RAID_TRACK_MAX_SEC = 300.0  # raiders older than this revert to ordinary monsters
# --- WK174 L3 (owner directive 2026-12-16: "constant struggle to keep enough
# heroes alive"; leveled heroes shrug off every monster but goblins): war-party
# raiders hit HEROES harder as the session goes on. A raider released at
# session-second t carries hero_hit_mult = min(MAX, 1 + rate * max(0, t - START)
# / 60) and multiplies its raw hit on a HERO by it (before the hero's defense,
# which is untouched; buildings, the castle and every other target take the
# unchanged hit; NOT a damage floor). Deterministic, no RNG. ONE-LINE REVERT:
# set every rate to 0.0 (mult stays exactly 1.0 -> zero effect).
# NORMAL: x1.0 until 4:00, x1.6 at 9:00, x2.0 (cap) from 12:20. EASY and HARD
# 0.0 (EASY stays forgiving; HARD already loses by ~8-13 min and must not get
# harder from this lever).
LAIR_RAID_HERO_HIT_RAMP_PER_MIN_BY_DIFFICULTY = {"easy": 0.0, "normal": 0.12, "hard": 0.0}
LAIR_RAID_HERO_HIT_RAMP_START_SECONDS = 240.0
LAIR_RAID_HERO_HIT_RAMP_MAX_MULT = 2.0
# --- wk175 raid-intensity dial (Jaimie 2026-12-19: "good idea to add a dial,
# even if thats just for gameplay testing purposes - this would allow me to more
# quickly establish a fun flow of monsters for each difficulty").
# Effective intensity = LAIR_RAID_INTENSITY_BY_DIFFICULTY[tier] x the player's
# dial (F6 down / F7 up in game; launch value from env KINGDOM_RAID_INTENSITY,
# default 1.0). It multiplies war-party size and the alive-raider budget at
# every point of the curve, and lifts the global enemy ceiling
# (MAX_ALIVE_ENEMIES) by the same extra raider budget so ambient and trickle
# monsters are not crowded out. 1.0 = exactly the curve above.
# Per-difficulty bake point for a value Jaimie settles on with the dial (the
# wk175 x0.6 tuning was folded into the party scales and caps above, so these
# read 1.0).
LAIR_RAID_INTENSITY_BY_DIFFICULTY = {"easy": 1.0, "normal": 1.0, "hard": 1.0}
LAIR_RAID_INTENSITY_STEPS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.0)

# --- unit labels on demand (Jaimie 2026-12-19: "the names of all the units is
# showing at all times as is their gold amount and those are getting in the way,
# so lets make that info only show on mouse over or when selected").
# True: name/gold labels draw only over the hovered unit and the selected unit.
# False: the old always-on labels over the nearest units (hidden when zoomed out).
UNIT_LABELS_ON_FOCUS_ONLY = True

# --- WK22 Ursina 3D viewer (directional shadows; lower = faster GPU) ---
# Shadow maps + lit_with_shadows_shader are expensive; default off for playable FPS (WK31).
# Enable for screenshots: KINGDOM_URSINA_DIRECTIONAL_SHADOWS=1 (or set True here for local dev).
URSINA_DIRECTIONAL_SHADOWS = False
_ursina_shadow_env = os.environ.get("KINGDOM_URSINA_DIRECTIONAL_SHADOWS", "").strip().lower()
if _ursina_shadow_env in ("1", "true", "yes", "on"):
    URSINA_DIRECTIONAL_SHADOWS = True
elif _ursina_shadow_env in ("0", "false", "no", "off"):
    URSINA_DIRECTIONAL_SHADOWS = False
# When shadows are on, smaller maps cost less GPU (128Ã¢â‚¬â€œ2048). Default a step down from 512 (WK31).
URSINA_SHADOW_MAP_SIZE = 384
_ursina_sm_env = os.environ.get("KINGDOM_URSINA_SHADOW_MAP_SIZE", "").strip()
if _ursina_sm_env.isdigit():
    URSINA_SHADOW_MAP_SIZE = max(128, min(2048, int(_ursina_sm_env)))
# Grass/path scatter: 1 = legacy (every tile), 2 = place small grass doodad on a coarse grid (~4x fewer props).
URSINA_TERRAIN_SCATTER_STRIDE = 2
_ts_env = os.environ.get("KINGDOM_URSINA_TERRAIN_SCATTER_STRIDE", "").strip()
if _ts_env.isdigit():
    URSINA_TERRAIN_SCATTER_STRIDE = max(1, min(8, int(_ts_env)))

# --- WK33 terrain readability tuning (Ursina renderer) ---
# Lift environment scatter (trees/grass/rocks) after the WK32 "dark pass".
URSINA_ENV_SCATTER_BRIGHTNESS = 1.2
try:
    _sb_env = float(os.environ.get("KINGDOM_URSINA_ENV_SCATTER_BRIGHTNESS", "").strip() or "0")
except Exception:
    _sb_env = 0.0
if _sb_env > 0:
    # Clamp to avoid blowing out white materials.
    URSINA_ENV_SCATTER_BRIGHTNESS = max(0.5, min(2.0, _sb_env))

# Explored (SEEN) fog tuning knobs.
URSINA_FOG_SEEN_ALPHA = 0x80  # WK53: ~0.5 alpha (was 0xAA); darker grey mist over explored tiles
_seen_a_env = os.environ.get("KINGDOM_URSINA_FOG_SEEN_ALPHA", "").strip()
try:
    _seen_a_i = int(_seen_a_env) if _seen_a_env else -1
except Exception:
    _seen_a_i = -1
if 0 <= _seen_a_i <= 255:
    URSINA_FOG_SEEN_ALPHA = _seen_a_i

# How much to darken vertical props (trees/rocks/grass clumps) in explored-but-not-visible fog.
URSINA_SEEN_PROP_FOG_MULT = 0.5
try:
    _spf_env = float(os.environ.get("KINGDOM_URSINA_SEEN_PROP_FOG_MULT", "").strip() or "0")
except Exception:
    _spf_env = 0.0
if _spf_env > 0:
    URSINA_SEEN_PROP_FOG_MULT = max(0.1, min(1.0, _spf_env))
# Legacy (WK23): Ursina fog no longer throttles on this Ã¢â‚¬â€ stale 3D fog desynced from minimap/pygame.
URSINA_FOG_MIN_UPDATE_INTERVAL_SEC = 0.12
# Legacy: Ursina HUD GPU upload is now skipped via row-sampled CRC when pixels are unchanged (ursina_app).
URSINA_UI_UPLOAD_INTERVAL_SEC = 0.10
LAIR_BOUNTY_COST = 90

# Bounty reward bands (player-paid; cost == reward). Used by Engine input + early pacing nudge.
BOUNTY_REWARD_LOW = 25
BOUNTY_REWARD_MED = 60
BOUNTY_REWARD_HIGH = 150

# ---------------------------------------------------------------------------
# WK159 item 2/3 Ã¢â‚¬â€ typed-bounty lifecycle (engine lane). SIM-TIME values.
# ---------------------------------------------------------------------------
# Unclaimed player-funded bounties expire after this many sim-minutes with a
# 50% no-fault refund (user escrow policy: no-fault 50%; hero death forfeit).
BOUNTY_EXPIRY_SIM_MIN = 6.0
BOUNTY_EXPIRY_REFUND_FRACTION = 0.5
# Explore bounties pay the hero in full ONLY when placed on a not-yet-VISIBLE
# tile (captured at placement). On already-visible ground the hero collects
# this fraction and the remainder returns to the treasury at claim time Ã¢â‚¬â€
# stops "drop gold next to a loiterer" being optimal.
BOUNTY_VISIBLE_TILE_PAYOUT_FRACTION = 0.5
# ATTACK_LAIR cost scales with the lair's threat_level: cost = base * level.
LAIR_BOUNTY_TIER_COST_MULT = 1.0  # per threat_level multiplier (cost = LAIR_BOUNTY_COST * level * mult)
# DEFEND_BUILDING settlement: when the threat clears and the building survived,
# the claim goes to the assigned hero if alive within this many tiles, else the
# nearest alive hero inside it; with no hero present the escrow refunds 50%.
DEFEND_BOUNTY_CLAIM_RADIUS_TILES = 8
# The threat must stay cleared this long (sim-ms) before a defend bounty settles.
DEFEND_BOUNTY_SETTLE_GRACE_MS = 5_000

# ---------------------------------------------------------------------------
# WK159 item 1 Ã¢â‚¬â€ probe-informed passive-income caps (rule of record).
# Probe: .cursor/plans/evidence/wk159_economy_probe/ Ã¢â‚¬â€ at-source rates were
# ~60 g/min per trading post (direct treasury, zero risk) and ~80 g/min per
# marketplace (stash; raid-vulnerable), both LINEAR in building count; 3
# trading posts matched the entire rest of the tax economy (1260 vs 1346 g,
# seed 23, 13 sim-min). Chosen rule: DIMINISHING RETURNS per building type by
# construction order (entity_id order, deterministic). The FIRST instance is
# exactly unchanged (no retune of the accepted single-building baseline).
# Applied engine-side in SimEngine._update_buildings:
#   trading_post : income_amount 10 / 8 / 5 / 2 g per interval (1.0/0.75/0.5/0.25)
#   marketplace  : passive stash accrual scaled 1.0/0.75/0.5/0.25 (floor int)
# ---------------------------------------------------------------------------
PASSIVE_INCOME_DIMINISHING_LADDER = (1.0, 0.75, 0.5, 0.25)  # 4th+ uses the last entry

# ---------------------------------------------------------------------------
# WK126 Ã¢â‚¬â€ Player-placed quest-giving NPCs (Herald's Post). Agent 05 owns ALL of
# these this sprint; Agents 06/07/08/09 READ them. Cooldowns/commit windows are
# SIM-TIME ms (game.sim.timebase.now_ms): they freeze on pause + scale with FAST.
# ---------------------------------------------------------------------------
HERALD_POST_COST = 150            # gold to place the building (Agent 07 building def consumes)
HERALD_POST_HOTKEY = "9"          # free build hotkey (1-8/T/U taken; see game/content/buildings.py)
QUEST_REWARD_LOW = 60
QUEST_REWARD_MED = 140
QUEST_REWARD_HIGH = 280
QUEST_DECLINE_COOLDOWN_MS = 900_000   # 15 SIM-minutes; per hero, per giver
QUEST_APPROACH_COOLDOWN_MS = 25_000   # min sim-time between a hero's approach attempts
QUEST_APPROACH_CHANCE = 0.15          # "occasionally" Ã¢â‚¬â€ only rolled when a candidate exists (digest rule)
QUEST_OFFER_COMMIT_MS = 12_000        # anti-thrash commit while walking to the NPC
QUEST_MIN_ACCEPT_HEALTH_PCT = 0.65    # don't go quest-shopping while hurt (matches bounty)
QUEST_GIVER_INTERACT_PX = TILE_SIZE * 2  # arrival radius at the NPC (2 tiles)
QUEST_SLAY_DEFAULT_COUNT = 5          # default N for slay_enemy_type
QUEST_EXPLORE_REVEAL_RADIUS_TILES = 3  # explore_far completion radius

# Economy settings
# wk15: +40% from 1500 for pacing (2100 = 21 hires at 100). WK174 L2: kept at
# 21 hires at the new 300 hire cost: 16 fill both starting guilds for the 0:30
# warband and 5 replace its casualties, exactly as 2100 did at 100. (16 hires =
# 4800 left no reserve: HARD's warband kills 3-9 heroes in minute one and the
# keeper lost the castle before 6:00 on 3/4 HARD seeds.) ONE-LINE REVERT: 2100.
STARTING_GOLD = 6300

# Castle fortification orders. A 22 x 22 ring with four 2-tile gates costs 800g.
WALL_GOLD_PER_TILE = 8
WALL_GATE_GOLD = 48
WALL_TOWN_RADIUS = 12
WALL_INITIAL_MARGIN = 4
WALL_OUTER_MARGIN = 8
WALL_HP = 220
WALL_GATE_HP = 340
WALL_GATE_TRAVEL_S = 0.55
WALL_CREW_SIZE = 6
WALL_STONE_PER_LOAD = 6
WALL_MINE_S = 2.0
WALL_BUILD_S = 1.55
WALL_REPAIR_DELAY_S = 9.0
WALL_ALARM_S = 6.0
WALL_RESPONSE_RADIUS = 12
WALL_DEFENDER_MIN_HEALTH = 0.60
WALL_GATE_STONE = 4
WALL_GATE_HOLD_S = 0.8
TAX_RATE = 0.25      # 25% (hero/lair gold uses this; monster gold increased separately for pacing)
TAX_COLLECTION_INTERVAL_SEC = 45.0  # wk15: collector runs more often (was 60s hardcoded)
# WK61-R6: building types with ``stored_tax_gold`` / ``has_tax_stash_data`` for hold-G overlay.
TAX_STASH_BUILDING_TYPES = frozenset({
    "marketplace",
    "blacksmith",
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
    "house",
    "farm",
    "food_stand",
})
# WK61-R6: player buildings without tax stash (overlay should skip / return None).
NON_TAX_STASH_BUILDING_TYPES = frozenset({
    "castle",
    "palace",
    "inn",
    "trading_post",
    "guardhouse",
})
TAX_COLLECTOR_REST_AFTER_RETURN_SEC = 5.0  # Brief break after returning a nice haul
TAX_COLLECTOR_RETRY_SEC = 8.0  # Revisit an inaccessible stop after other collections
TAX_COLLECTOR_NICE_HAUL_GOLD = 20  # Gold deposited >= this triggers the short rest

# LLM settings (env-driven; read at import time)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")  # openai, claude, gemini, grok, mock
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROK_API_KEY = os.getenv("GROK_API_KEY", "")

# Hero lives and the realm's storyteller. One planning turn per kingdom, not per hero.
KINGDOM_STORIES = os.getenv("KINGDOM_STORIES", "1").strip().lower() not in {"0", "off", "false"}
KINGDOM_DIRECTOR_MODEL = os.getenv("KINGDOM_DIRECTOR_MODEL", "gpt-6-terra").strip()
HERO_LIFE_SAMPLE_MS = 500
HERO_LIFE_WITNESS_TILES = 7
HERO_LIFE_PARTY_AFFINITY = 3
STORY_DIRECTOR_INTERVAL_MS = 60_000
STORY_PLAN_INTERVAL_MS = 22_000
STORY_REPLY_WINDOW_MS = 12_000
STORY_TRIP_TIMEOUT_MS = 155_000
STORY_HERO_COOLDOWN_MS = 55_000
STORY_PETITION_INTERVAL_MS = 100_000
STORY_PETITION_TIMEOUT_MS = 55_000
STORY_TARGET_COOLDOWN_MS = 150_000
STORY_MIN_HEALTH = 0.70
STORY_MAX_GROUPS = 2

# LLM decision settings
LLM_DECISION_COOLDOWN = 2000
LLM_TIMEOUT = 5.0
HEALTH_THRESHOLD_FOR_DECISION = 0.5

# wk14 Persona and Presence: conversation mode
CONVERSATION_COOLDOWN_MS = 2000
CONVERSATION_HISTORY_LIMIT = 20
# WK136: conversations get generous reasoning-model headroom (gpt-5 family can
# spend many seconds on reasoning tokens before emitting text). Autonomous hero
# decisions keep the snappy LLM_TIMEOUT above Ã¢â‚¬â€ heroes must not stall Ã¢â‚¬â€ but a
# player waiting in the chat panel sees a "thinking" indicator, so 30s is fine.
CONVERSATION_TIMEOUT = 30.0

# WK6: Ranger exploration bias toward black fog
RANGER_EXPLORE_BLACK_FOG_BIAS = 0.7  # 0.0-1.0: probability of picking frontier vs random wander (default 0.7 = 70% frontier)
RANGER_FRONTIER_SCAN_RADIUS_TILES = 10  # Maximum radius (in tiles) to scan for black fog frontier tiles
RANGER_FRONTIER_COMMIT_MS = 4000  # Commitment window (sim-time ms) to prevent rapid re-targeting of exploration goals
# WK124-T6: ranger late-game roam (added here so Agent 06 only READS config).
# Used only when the LOCAL frontier scan returns empty (never inside the 300-tick
# WK67 digest window), so these are digest-safe.
RANGER_GLOBAL_FRONTIER_STRIDE_TILES = 8  # coarse whole-map frontier scan stride (tiles)
RANGER_REROAM_COMMIT_MS = 8000           # longer commit when roaming to a distant frontier (sim-ms)

# --- WK53 Terrain Elevation (Agent 03: terrain_height.py + heightmap generation) ---
# Maximum terrain elevation in world units (Ursina Y).
# WK53 R3: reduced from 8.0 to 5.0 for less extreme peaks after flatness bias.
TERRAIN_HEIGHT_SCALE = 5.0
# Perlin noise frequency for large rolling hills.
TERRAIN_HILL_FREQUENCY = 0.04
# Perlin noise frequency for medium mountain ridges.
TERRAIN_MOUNTAIN_FREQUENCY = 0.10
# Perlin noise frequency for fine rocky detail.
TERRAIN_DETAIL_FREQUENCY = 0.25
# Slope angle (degrees) that counts as a cliff (future: pathfinding impassable).
TERRAIN_CLIFF_THRESHOLD = 45.0
# Fixed Y for water tile surfaces (world units). Water tiles clamp to this height.
TERRAIN_WATER_LEVEL = 1.0
# Radius (in tiles) around castle center that is flattened to a plateau.
TERRAIN_CASTLE_FLAT_RADIUS = 4
# WK53 R3: Flatness exponent Ã¢â‚¬â€ power curve applied to raw [0,1] noise before scaling.
# Values > 1.0 push low noise toward zero (flat). 2.5 gives ~60-70% flat terrain.
TERRAIN_FLATNESS_EXPONENT = 2.5

# ---------- Underground / Vertical Stacking (WK57) ----------
UNDERGROUND_DEPTH = 10.0
UNDERGROUND_CEILING_Y = -2.0
UNDERGROUND_CAVE_NOISE_AMP = 1.5
UNDERGROUND_CAVE_NOISE_FREQ = 0.3
UNDERGROUND_HOLE_RADIUS_TILES = 2.5
UNDERGROUND_HOLE_EDGE_TILES = 1.0
UNDERGROUND_TORCH_COLOR = (1.0, 0.75, 0.4)
UNDERGROUND_TORCH_INTENSITY = 0.8
UNDERGROUND_TORCH_ATTENUATION = (1.0, 0.22, 0.08)
UNDERGROUND_AMBIENT_COLOR = (0.08, 0.06, 0.1)
UNDERGROUND_AMBIENT_ALPHA = 1.0
UNDERGROUND_FOG_DENSITY = 0.015
UNDERGROUND_CAMERA_TRANSITION_SPEED = 8.0
UNDERGROUND_MAX_ENTRANCES_SHADER = 8
UNDERGROUND_HERO_DESCENT_SPEED = 4.0
UNDERGROUND_CHAMBER_SPACING = 3
UNDERGROUND_CORRIDOR_WIDTH = 2
UNDERGROUND_ROCK_TEXTURE = "assets/textures/rock_ground.png"

# WK55: POI Discovery range (tiles). Slightly less than hero vision (7) so the
# hero sees the mystery marker before the POI flips to discovered.
POI_DISCOVERY_RANGE_TILES = 5

# WK6: Bounty targeting in black fog
BOUNTY_BLACK_FOG_DISTANCE_PENALTY = 1.2  # Distance multiplier for bounties in black fog (uncertainty penalty, but never exclusion)

# ---------- WK60: Dev Mode (Feature 9 Ã¢â‚¬â€ Make It Fun) ----------
DEV_MODE = os.getenv("KINGDOM_DEV_MODE", "0") == "1"
if DEV_MODE:
    HERO_HIRE_COST = 0
    STARTING_GOLD = 999_999
    GUILD_MAX_HEROES = 999
    TEMPLE_AND_WIZARD_MAX_HEROES = GUILD_MAX_HEROES
    print("*** DEV MODE ACTIVE Ã¢â‚¬â€ free heroes, infinite gold ***")

