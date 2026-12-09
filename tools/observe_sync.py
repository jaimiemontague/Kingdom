"""
Headless "observer" runner to reproduce and measure hero clumping / synchronized behavior.

Runs a simplified simulation loop (no rendering) and prints:
- duplicate hero names (if any)
- per-hero state + target
- a simple clumping metric (avg pairwise distance)

Usage:
  python tools/observe_sync.py --seconds 20 --heroes 8 --seed 3
"""

import os
import sys
import argparse
import json
import math
import random
import subprocess
import time
from collections import Counter, deque
from pathlib import Path


def _configure_seed_environment(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--seed", type=int, default=3)
    args, _ = parser.parse_known_args(argv)
    declared = os.environ.get("SIM_SEED")
    if declared is not None and int(declared) != args.seed:
        raise ValueError(f"SIM_SEED={declared} disagrees with --seed {args.seed}")
    os.environ["SIM_SEED"] = str(args.seed)
    os.environ["DETERMINISTIC_SIM"] = "1"
    return args.seed


# WK167 (M3 protocol fix): the seed bootstrap MUST run unconditionally at
# module top. It previously sat behind ``if __name__ == "__main__":``, so
# module-mode runs (``import tools.observe_sync`` + ``main()`` / runpy) never
# exported SIM_SEED before the ``config`` import below and never called
# ``set_sim_seed`` before the ``ai``/``game`` imports — the AI RNG streams
# froze at base seed 1 while world streams used SIM_SEED (a chimera run; see
# .cursor/plans/evidence/wk155_m3_investigation/). Env names and ordering are
# unchanged for script runs, which stay byte-identical.
try:
    _configure_seed_environment(sys.argv[1:])
except ValueError as exc:
    raise SystemExit(f"[observe] seed configuration error: {exc}") from exc

# Headless pygame setup (safe for CI / no-window environments)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

# Ensure imports work when running as `python tools/observe_sync.py`
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import TILE_SIZE, MAP_WIDTH, MAP_HEIGHT, SIM_SEED  # noqa: E402
from game.sim.determinism import set_sim_seed  # noqa: E402
# Seed before World/AI modules create their independent RNG streams.
# WK167: unconditional (was ``if __name__ == "__main__":``) so module-mode
# runs seed the AI stream identically to script runs — see module-top note.
set_sim_seed(SIM_SEED)
from game.sim.timebase import set_sim_now_ms, set_time_multiplier, get_time_multiplier, now_ms  # noqa: E402
from game.world import World, TileType  # noqa: E402
from game.entities import Castle, WarriorGuild, RangerGuild, RogueGuild, WizardGuild, Marketplace, Hero, Goblin, Peasant  # noqa: E402
from game.systems.economy import EconomySystem  # noqa: E402
from game.systems.combat import CombatSystem  # noqa: E402
from game.systems.bounty import BountySystem  # noqa: E402
from game.systems.navigation import get_pathfinding_budget  # noqa: E402
from game.ui.micro_view_manager import MicroViewManager  # noqa: E402 (wk13 interior_view scenario)
from ai.basic_ai import BasicAI  # noqa: E402
from ai.context_builder import ContextBuilder  # noqa: E402 (wk14 conversation scenario)
from ai.llm_brain import LLMBrain  # noqa: E402


# WK167 M3 re-baseline (Director-authorized protocol correction; NOT tuning-to-after).
# The original M3 lock row was derived on an invalid "chimera" protocol (module-mode
# runs with the AI stream frozen at base seed 1 — see the module-top seed-bootstrap
# note and .cursor/plans/evidence/wk155_m3_investigation/), and the old
# >=5/s state-toggle bound was additionally miscalibrated: pre-fix seed 5 hit 6/s
# from ordinary idle-explore wander hops with NO flicker present. After the WK167
# ambient arrive->re-issue flicker fix (ai/behaviors/daily_life.py consume+linger),
# the properly-seeded script-mode matrix over seeds {1,2,3,4,5,7} measured:
#   max_state_toggles_1s  in {4,6,6,6,7,8}   (pre-fix: {12,60,60,6,60} + repro 60)
#   rest_state_toggles    in {37,41,41,49,50,53}  (pre-fix: 41..235)
# (evidence: .cursor/plans/evidence/wk167_flicker/after_fix1/). Corrected bounds =
# measured post-fix max + margin; both still catch every pre-fix flickering seed
# (weakest observed flicker burst was 12/s, totals 227-235). The residual 4-8/s
# term is the no-LLM fallback IDLE_SEEKING_ACTIVITY -> exploration.explore wander
# cadence (ai/decision_moments.py / ai/behaviors/llm_bridge.py), ticketed separately.
RANGER_REST_RAPID_INSIDE_TOGGLES_1S = 3   # unchanged
RANGER_REST_RAPID_POSITION_SNAPS_1S = 3   # unchanged
RANGER_REST_RAPID_STATE_TOGGLES_1S = 11   # was 5; fail at >= 11 (post-fix max 8)
RANGER_REST_MAX_TOTAL_STATE_TOGGLES = 80  # new; fail at > 80 (post-fix max 53)


def _run_direct_prompt_integration_pytest(root: Path) -> int:
    """WK50 R17: run integration tests for direct prompts (mock + ContextBuilder + validator + exec)."""
    test_path = root / "tests" / "test_direct_prompt_integration.py"
    if not test_path.is_file():
        print(f"[observe] direct_prompt_integration: missing {test_path}")
        return 2
    cmd = [sys.executable, "-m", "pytest", str(test_path), "-q", "--tb=short"]
    print("[observe] direct_prompt_integration:", " ".join(cmd))
    completed = subprocess.run(cmd, cwd=str(root))
    return int(completed.returncode)


def avg_pairwise_distance(objs) -> float:
    alive = [o for o in objs if getattr(o, "is_alive", True)]
    n = len(alive)
    if n < 2:
        return 0.0
    total = 0.0
    count = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = alive[i].x - alive[j].x
            dy = alive[i].y - alive[j].y
            total += math.sqrt(dx * dx + dy * dy)
            count += 1
    return total / max(count, 1)


def hero_target_label(hero) -> str:
    tgt = getattr(hero, "target", None)
    if tgt is None:
        return "-"
    if isinstance(tgt, dict):
        return tgt.get("type", "dict")
    if hasattr(tgt, "enemy_type"):
        return f"enemy:{tgt.enemy_type}"
    if hasattr(tgt, "building_type"):
        return f"building:{tgt.building_type}"
    return tgt.__class__.__name__


def hero_potions_summary(heroes) -> str:
    alive = [h for h in heroes if getattr(h, "is_alive", True)]
    counts = [getattr(h, "potions", 0) for h in alive]
    if not counts:
        return "potions=none"
    total = sum(counts)
    mx = max(counts)
    return f"potions_total={total} max={mx}"


def bounties_summary(bounty_system) -> str:
    try:
        total = len(getattr(bounty_system, "bounties", []))
        unclaimed = len(bounty_system.get_unclaimed_bounties())
        total_claimed = int(getattr(bounty_system, "total_claimed", 0))
        total_spent = int(getattr(bounty_system, "total_spent", 0))
        return f"bounties_unclaimed={unclaimed}/{total} claimed={total_claimed} spent={total_spent}"
    except Exception:
        return "bounties=?"


def place_intent_bounty_scenario(*, bounty_system, castle, seed: int) -> None:
    """
    Deterministic mini-scenario intended to exercise bounty placement + response/claim quickly.

    - One close explore bounty (reachable/claimable quickly)
    - One farther explore bounty (gives an additional incentive target)
    """
    rnd = random.Random(int(seed) + 101)

    base_x = float(getattr(castle, "center_x", 0.0))
    base_y = float(getattr(castle, "center_y", 0.0))

    # Close: ~5 tiles away.
    bx1 = base_x + float(TILE_SIZE) * 5.0
    by1 = base_y + float(TILE_SIZE) * 1.0
    bounty_system.place_bounty(bx1, by1, reward=60, bounty_type="explore")

    # Far: ~14 tiles away, slight randomization within a tile to avoid exact overlaps.
    bx2 = base_x + float(TILE_SIZE) * 14.0 + float(rnd.randint(-8, 8))
    by2 = base_y - float(TILE_SIZE) * 6.0 + float(rnd.randint(-8, 8))
    bounty_system.place_bounty(bx2, by2, reward=90, bounty_type="explore")


def _clear_and_cage_tile(world: World, grid_x: int, grid_y: int) -> None:
    """
    Force a deterministic "stuck" situation by surrounding a single walkable tile with blocking tiles.

    This makes any attempt to path out fail, independent of emergent AI choices.
    """
    # Clear a small area to grass so procedural terrain doesn't affect the repro.
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            world.set_tile(grid_x + dx, grid_y + dy, TileType.GRASS)

    # Ring at radius 1 is blocking.
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            world.set_tile(grid_x + dx, grid_y + dy, TileType.TREE)

    # Center stays walkable.
    world.set_tile(grid_x, grid_y, TileType.GRASS)


def _scenario_setup(
    *,
    scenario: str,
    seed: int,
    world: World,
    heroes: list,
    buildings: list,
    enemies: list,
    peasants: list,
    bounty_system: BountySystem,
    castle,
    market,
) -> None:
    """Apply deterministic scenario modifications (tools-only)."""
    if scenario == "hero_stuck_repro":
        if heroes:
            hx, hy = world.world_to_grid(float(heroes[0].x), float(heroes[0].y))
            _clear_and_cage_tile(world, hx, hy)
        return

    if scenario == "inside_combat_repro":
        if heroes:
            h = heroes[0]
            h.is_inside_building = True
            h.inside_building = market
            h.inside_timer = 0.0
            # Keep the hero inside (RESTING bypasses inside_timer pop-out).
            try:
                h.state = h.state.RESTING
            except Exception:
                pass

            # Ensure at least one enemy is within attack range.
            if not enemies:
                gx, gy = world.world_to_grid(float(h.x), float(h.y))
                ex, ey = world.grid_to_world(gx + 1, gy)
                enemies.append(Goblin(ex + TILE_SIZE / 2, ey + TILE_SIZE / 2))
        return

    if scenario == "ranger_guild_rest_stability":
        # WK148: reproduce the player-visible ranger flicker without relying on
        # combat timing. A previously damaged (but no longer under-attack)
        # guild is safe to enter. The pre-fix resting handler nevertheless
        # ejects the ranger merely because the guild has permanent chip damage,
        # creating an enter/exit loop several times per second.
        ranger_guild = next(
            (
                b
                for b in buildings
                if str(getattr(getattr(b, "building_type", None), "value", getattr(b, "building_type", "")))
                == "ranger_guild"
            ),
            None,
        )
        if ranger_guild is None:
            return

        # Keep terrain around the guild deterministic and traversable.
        width, height = getattr(ranger_guild, "size", (2, 2))
        for gy in range(int(ranger_guild.grid_y) - 3, int(ranger_guild.grid_y) + int(height) + 4):
            for gx in range(int(ranger_guild.grid_x) - 3, int(ranger_guild.grid_x) + int(width) + 4):
                world.set_tile(gx, gy, TileType.GRASS)

        ranger_guild.hp = max(1, int(getattr(ranger_guild, "max_hp", 200)) - 40)
        ranger_guild.last_damage_time_ms = None

        ranger = Hero(
            float(ranger_guild.center_x) + float(TILE_SIZE),
            float(ranger_guild.center_y),
            hero_class="ranger",
        )
        ranger.name = "WK148 Trace Ranger"
        ranger.debug_id = "wk148-ranger"
        ranger.home_building = ranger_guild
        ranger.hp = max(1, int(ranger.max_hp) - 12)
        ranger.hp_when_left_home = int(ranger.max_hp)
        ranger.damage_since_left_home = 12
        ranger.gold = 120
        ranger.state = ranger.state.IDLE
        ranger.target = None
        ranger.target_position = None
        heroes[:] = [ranger]
        enemies.clear()
        peasants.clear()
        try:
            bounty_system.bounties.clear()
        except Exception:
            pass
        return


def _smoke_micro_view_manager(buildings: list) -> bool:
    """
    wk13 Living Interiors: verify MicroViewManager enter_interior/exit_interior
    do not raise in headless. Building destruction path (exit_interior(reason='destroyed')) included.
    Returns True if all calls succeed.
    """
    try:
        mvm = MicroViewManager()
        # Pick first enterable building (max_occupants > 0).
        building = None
        for b in buildings:
            if getattr(b, "max_occupants", 0) > 0:
                building = b
                break
        if building is None:
            # No enterable building (e.g. minimal setup); still exercise API with any building.
            building = buildings[0] if buildings else None
        if building is None:
            return True
        mvm.enter_interior(building)
        mvm.exit_interior()
        mvm.enter_interior(building)
        # Simulate building destroyed while viewing; graceful exit.
        prev_hp = getattr(building, "hp", 200)
        prev_max = getattr(building, "max_hp", 200)
        if hasattr(building, "take_damage"):
            building.take_damage(max(prev_hp, 999))
        mvm.exit_interior(reason="destroyed")
        # Restore building for rest of sim (occupancy assertions, economy).
        if hasattr(building, "hp"):
            building.hp = prev_max
        if hasattr(building, "max_hp"):
            building.max_hp = prev_max
        return True
    except Exception:
        return False


def _smoke_quest_panel(heroes: list) -> bool:
    """
    wk14 Persona and Presence: verify MicroViewManager enter_quest/exit_quest
    do not raise in headless. Returns True if all calls succeed.
    """
    try:
        mvm = MicroViewManager()
        hero = heroes[0] if heroes else None
        if hero is None:
            return True
        mvm.enter_quest(hero, {})
        mvm.exit_quest()
        mvm.enter_quest(hero, {"title": "Test"})
        mvm.exit_quest()
        return True
    except Exception:
        return False


def _smoke_conversation(hero, game_state: dict, llm: LLMBrain) -> bool:
    """
    wk14 Persona and Presence: verify conversation request/response cycle with mock provider
    completes without crash. Returns True if no exception (response may or may not arrive in time).
    """
    try:
        context = ContextBuilder.build_hero_context(hero, game_state)
        llm.request_conversation(hero.name, context, [], "Hello")
        for _ in range(150):
            time.sleep(0.02)
            resp = llm.get_conversation_response(hero.name)
            if resp is not None:
                break
        return True
    except Exception:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--heroes", type=int, default=8)
    ap.add_argument("--rangers", type=int, default=0, help="number of ranger heroes to spawn (in addition to --heroes)")
    ap.add_argument("--rogues", type=int, default=0, help="number of rogue heroes to spawn")
    ap.add_argument("--wizards", type=int, default=0, help="number of wizard heroes to spawn")
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--log-every", type=int, default=60, help="log every N ticks (60 ~= 1s at 60fps)")
    ap.add_argument("--start-gold", type=int, default=120, help="starting spendable gold per hero")
    ap.add_argument("--potions", action="store_true", help="start with potions researched at the marketplace")
    ap.add_argument("--bounty", action="store_true", help="add one explore bounty to observe class-weighted pursuit")
    ap.add_argument(
        "--scenario",
        type=str,
        default="default",
        choices=[
            "default",
            "intent_bounty",
            "hero_stuck_repro",
            "inside_combat_repro",
            "ranger_guild_rest_stability",
            "interior_view",
            "quest_panel",
            "conversation",
            "direct_prompt_integration",
        ],
        help="deterministic test setup presets (default: default)",
    )
    ap.add_argument("--no-enemies", action="store_true", help="disable enemies (useful to isolate shopping/potions behavior)")
    ap.add_argument("--realtime", action="store_true", help="run the sim in (approx) real time so pygame ticks/cooldowns advance")
    ap.add_argument("--llm", action="store_true", help="enable LLM brain (mock provider) to observe decisions")
    ap.add_argument("--qa", action="store_true", help="enable QA assertions (nonzero exit on failure)")
    ap.add_argument(
        "--trace-out",
        type=str,
        default="",
        help="optional JSON trace artifact path (relative paths resolve from repo root)",
    )
    ap.add_argument("--qa-warmup-ticks", type=int, default=240, help="wait N ticks before starting QA assertions")
    ap.add_argument(
        "--speed-multiplier",
        type=float,
        default=1.0,
        help="simulation speed multiplier (0.1–4.0); applied to dt each tick (wk12 Chronos)",
    )
    args = ap.parse_args()

    if int(SIM_SEED) != int(args.seed):
        print(f"[observe] ERROR: imported SIM_SEED={SIM_SEED} disagrees with --seed {args.seed}")
        return 2
    set_sim_seed(args.seed)
    print(f"[observe] deterministic seed={args.seed}")

    if str(args.scenario) == "direct_prompt_integration":
        return _run_direct_prompt_integration_pytest(PROJECT_ROOT)

    random.seed(args.seed)

    # Apply speed multiplier before run (wk12 Chronos). Clamped inside set_time_multiplier.
    mult = max(0.0, min(4.0, float(args.speed_multiplier)))
    set_time_multiplier(mult)

    pygame.init()
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    # Drive sim-time deterministically (avoid dependence on wall-clock ticks).
    set_sim_now_ms(0)

    world = World()

    # Center-ish placement
    cx = MAP_WIDTH // 2 - 1
    cy = MAP_HEIGHT // 2 - 1
    castle = Castle(cx, cy)
    guild = WarriorGuild(cx - 6, cy + 4)
    ranger_guild = RangerGuild(cx - 6, cy + 8)
    rogue_guild = RogueGuild(cx - 10, cy + 4)
    wizard_guild = WizardGuild(cx - 10, cy + 8)
    market = Marketplace(cx + 6, cy + 4)
    market.potions_researched = bool(args.potions)

    buildings = [castle, guild, ranger_guild, rogue_guild, wizard_guild, market]

    # Simulate one newly placed (unconstructed) building to exercise peasant behavior.
    new_building = Marketplace(cx + 10, cy - 2)
    new_building.potions_researched = False
    if hasattr(new_building, "mark_unconstructed"):
        new_building.mark_unconstructed()
    buildings.append(new_building)

    heroes = []
    for _ in range(args.heroes):
        h = Hero(guild.center_x + TILE_SIZE, guild.center_y)
        h.home_building = guild
        h.gold = args.start_gold
        heroes.append(h)

    for _ in range(args.rangers):
        h = Hero(ranger_guild.center_x + TILE_SIZE, ranger_guild.center_y, hero_class="ranger")
        h.home_building = ranger_guild
        h.gold = args.start_gold
        heroes.append(h)

    for _ in range(args.rogues):
        h = Hero(rogue_guild.center_x + TILE_SIZE, rogue_guild.center_y, hero_class="rogue")
        h.home_building = rogue_guild
        h.gold = args.start_gold
        heroes.append(h)

    for _ in range(args.wizards):
        h = Hero(wizard_guild.center_x + TILE_SIZE, wizard_guild.center_y, hero_class="wizard")
        h.home_building = wizard_guild
        h.gold = args.start_gold
        heroes.append(h)

    # A dedicated tester hero near the new building to validate enemy retarget-on-hit.
    tester = Hero(new_building.center_x - TILE_SIZE * 1.0, new_building.center_y)
    tester.home_building = guild
    tester.gold = args.start_gold
    tester.state = tester.state.IDLE
    heroes.append(tester)

    enemies = []
    attacker = None
    if not args.no_enemies:
        # Enemies: one far (should NOT be perceived), one near (should be perceived occasionally)
        enemies = [
            Goblin(TILE_SIZE * 2, TILE_SIZE * 2),
            Goblin(castle.center_x + TILE_SIZE * 4, castle.center_y),
        ]
        # Force a goblin to start by attacking the new building, so we can verify retarget-on-hit.
        attacker = Goblin(new_building.center_x + TILE_SIZE * 0.5, new_building.center_y)
        attacker.target = new_building
        enemies.append(attacker)

    # One peasant to build/repair in the observer
    peasants = [Peasant(castle.center_x, castle.center_y)]

    bounty_system = BountySystem()
    if args.bounty:
        if args.qa:
            # QA runs need a bounty that a baseline warrior will actually take quickly.
            bx = min((MAP_WIDTH - 2) * TILE_SIZE, castle.center_x + TILE_SIZE * 6)
            by = castle.center_y
            bounty_system.place_bounty(bx, by, reward=140, bounty_type="explore")
        else:
            # Default observer: place far enough that warriors usually ignore it, but rangers consider it.
            bx = min((MAP_WIDTH - 2) * TILE_SIZE, castle.center_x + TILE_SIZE * 12)
            by = castle.center_y
            bounty_system.place_bounty(bx, by, reward=60, bounty_type="explore")
    if args.scenario == "intent_bounty":
        place_intent_bounty_scenario(bounty_system=bounty_system, castle=castle, seed=int(args.seed))

    # WK2 deterministic repro scenarios (tools-only setup).
    if args.scenario in ("hero_stuck_repro", "inside_combat_repro", "ranger_guild_rest_stability"):
        _scenario_setup(
            scenario=str(args.scenario),
            seed=int(args.seed),
            world=world,
            heroes=heroes,
            buildings=buildings,
            enemies=enemies,
            peasants=peasants,
            bounty_system=bounty_system,
            castle=castle,
            market=market,
        )

    # wk13 Living Interiors: smoke-test MicroViewManager enter/exit (no crash in headless).
    qa_interior_view_ok = True
    if args.scenario == "interior_view":
        qa_interior_view_ok = _smoke_micro_view_manager(buildings)

    # wk14 Persona and Presence: smoke-test quest panel enter/exit (no crash in headless).
    qa_quest_panel_ok = True
    if args.scenario == "quest_panel":
        qa_quest_panel_ok = _smoke_quest_panel(heroes)

    # Local view (unclaimed only); refreshed per tick.
    bounties = bounty_system.get_unclaimed_bounties()

    economy = EconomySystem()
    combat = CombatSystem()
    llm = LLMBrain(provider_name="mock") if args.llm else None
    ai = BasicAI(llm_brain=llm)

    # wk14 Persona and Presence: smoke-test conversation request/response with mock (only when --llm).
    qa_conversation_ok = True
    if args.scenario == "conversation" and llm is not None and heroes:
        game_state_0 = {
            "heroes": heroes,
            "peasants": peasants,
            "enemies": enemies,
            "buildings": buildings,
            "bounties": bounty_system.get_unclaimed_bounties(),
            "bounty_system": bounty_system,
            "castle": castle,
            "economy": economy,
            "world": world,
        }
        qa_conversation_ok = _smoke_conversation(heroes[0], game_state_0, llm)

    name_counts = Counter([h.name for h in heroes])
    dupes = {n: c for n, c in name_counts.items() if c > 1}
    if dupes:
        print("[observe] Duplicate hero names detected:", dupes)
    else:
        print("[observe] No duplicate hero names.")

    dt = 1.0 / 60.0
    ticks = int(args.seconds * 60)
    # Effective sim dt per tick (wk12 Chronos: multiplier scales sim advancement only).
    sim_dt = dt * get_time_multiplier()

    # Drive deterministic sim-time for code that reads "now" (bounties, etc).
    set_sim_now_ms(0)

    # QA assertion tracking (best-effort; will skip checks if features are not implemented yet)
    qa_bounty_exists = False
    qa_bounty_has_responder = False
    qa_any_intent_seen = False
    qa_intent_attr_present = False
    qa_bounty_responder_attr_present = False
    qa_explicit_responder_seen = False
    qa_explicit_responder_positive = False
    qa_seen_bounty_target = False

    # WK2 scenario counters (deterministic repro harness).
    scenario_counters = {
        "stuck_events": 0,
        "unstuck_attempts": 0,
        "inside_attack_blocks": 0,
        "max_stuck_ms": 0,
        "rest_entries": 0,
        "rest_exits": 0,
        "rest_inside_toggles": 0,
        "rest_state_toggles": 0,
        "rest_position_snaps": 0,
        "rest_teleport_violations": 0,
        "max_inside_toggles_1s": 0,
        "max_state_toggles_1s": 0,
        "max_position_snaps_1s": 0,
    }
    _prev_stuck_active: dict[int, bool] = {}
    _prev_unstuck_attempts: dict[int, int] = {}
    _any_can_attack_field = False
    _any_stuck_fields = False

    # wk12 Chronos: occupancy QA (conditional on Building having occupants or heroes_resting).
    _prev_hero_inside: dict[int, object] = {}  # id(hero) -> building or None
    qa_occupancy_violations: list[str] = []

    # WK148 ranger-rest temporal trace. Samples are taken after every 60 Hz sim
    # update. Three or more inside/outside toggles or >=0.75-tile position snaps
    # in a rolling second is rapid oscillation; a normal entry and eventual exit
    # are allowed. A >1.25-tile single-tick jump is a separate teleport fault.
    ranger_rest_hero = heroes[0] if str(args.scenario) == "ranger_guild_rest_stability" and heroes else None
    ranger_rest_initial_hp = int(getattr(ranger_rest_hero, "hp", 0)) if ranger_rest_hero is not None else 0
    ranger_rest_samples: list[dict] = []
    ranger_rest_prev: dict | None = None
    ranger_rest_inside_toggle_ticks: deque[int] = deque()
    ranger_rest_state_toggle_ticks: deque[int] = deque()
    ranger_rest_position_snap_ticks: deque[int] = deque()

    def _building_type_label(building) -> str:
        raw = getattr(building, "building_type", "") if building is not None else ""
        return str(getattr(raw, "value", raw) or "-")

    def _target_position_label(target_position) -> str:
        if not isinstance(target_position, (tuple, list)) or len(target_position) < 2:
            return "-"
        return f"({float(target_position[0]):.1f},{float(target_position[1]):.1f})"

    def _sample_ranger_rest(tick: int, sim_ms: int) -> None:
        nonlocal ranger_rest_prev
        hero = ranger_rest_hero
        if hero is None:
            return

        state_name = str(getattr(getattr(hero, "state", None), "name", getattr(hero, "state", "?")))
        inside = bool(getattr(hero, "is_inside_building", False))
        inside_building = getattr(hero, "inside_building", None)
        home = getattr(hero, "home_building", None)
        x = float(getattr(hero, "x", 0.0))
        y = float(getattr(hero, "y", 0.0))
        displacement_tiles = 0.0
        if ranger_rest_prev is not None:
            displacement_tiles = math.hypot(x - float(ranger_rest_prev["x"]), y - float(ranger_rest_prev["y"])) / float(TILE_SIZE)

        sample = {
            "tick": int(tick),
            "sim_time_ms": int(sim_ms),
            "x": x,
            "y": y,
            "displacement_tiles": displacement_tiles,
            "state": state_name,
            "hp": int(getattr(hero, "hp", 0)),
            "max_hp": int(getattr(hero, "max_hp", 0)),
            "damage_since_left_home": int(getattr(hero, "damage_since_left_home", 0)),
            "target": hero_target_label(hero),
            "target_position": list(getattr(hero, "target_position", None) or []),
            "inside": inside,
            "inside_building": _building_type_label(inside_building),
            "home_building": _building_type_label(home),
            "home_is_damaged": bool(getattr(home, "is_damaged", False)) if home is not None else False,
            "home_is_under_attack": bool(getattr(home, "is_under_attack", False)) if home is not None else False,
        }

        changed = ranger_rest_prev is None
        if ranger_rest_prev is not None:
            if inside != bool(ranger_rest_prev["inside"]):
                changed = True
                scenario_counters["rest_inside_toggles"] += 1
                if inside:
                    scenario_counters["rest_entries"] += 1
                else:
                    scenario_counters["rest_exits"] += 1
                ranger_rest_inside_toggle_ticks.append(int(tick))

            if state_name != str(ranger_rest_prev["state"]):
                changed = True
                scenario_counters["rest_state_toggles"] += 1
                ranger_rest_state_toggle_ticks.append(int(tick))

            rest_related_snap = displacement_tiles >= 0.75 and (
                inside != bool(ranger_rest_prev["inside"])
                or state_name == "RESTING"
                or str(ranger_rest_prev["state"]) == "RESTING"
            )
            if rest_related_snap:
                changed = True
                scenario_counters["rest_position_snaps"] += 1
                ranger_rest_position_snap_ticks.append(int(tick))
            if displacement_tiles > 1.25:
                scenario_counters["rest_teleport_violations"] += 1

        for window in (
            ranger_rest_inside_toggle_ticks,
            ranger_rest_state_toggle_ticks,
            ranger_rest_position_snap_ticks,
        ):
            while window and int(tick) - int(window[0]) >= 60:
                window.popleft()
        scenario_counters["max_inside_toggles_1s"] = max(
            int(scenario_counters["max_inside_toggles_1s"]), len(ranger_rest_inside_toggle_ticks)
        )
        scenario_counters["max_state_toggles_1s"] = max(
            int(scenario_counters["max_state_toggles_1s"]), len(ranger_rest_state_toggle_ticks)
        )
        scenario_counters["max_position_snaps_1s"] = max(
            int(scenario_counters["max_position_snaps_1s"]), len(ranger_rest_position_snap_ticks)
        )

        ranger_rest_samples.append(sample)
        # Keep console evidence readable: print every transition during the
        # first half-second (enough to expose repeated flicker), then one sample
        # per second. The JSON artifact retains every 60 Hz sample.
        if (changed and int(tick) < 30) or int(tick) % 60 == 0:
            print(
                "[ranger-rest] sample"
                f" tick={int(tick):04d} sim_ms={int(sim_ms):05d}"
                f" pos=({x:.1f},{y:.1f}) disp_tiles={displacement_tiles:.2f}"
                f" state={state_name} hp={sample['hp']}/{sample['max_hp']}"
                f" damage_since_left_home={sample['damage_since_left_home']}"
                f" target={sample['target']} target_pos={_target_position_label(sample['target_position'])}"
                f" inside={int(inside)} inside_building={sample['inside_building']}"
                f" home={sample['home_building']} damaged={int(sample['home_is_damaged'])}"
                f" under_attack={int(sample['home_is_under_attack'])}"
            )
        ranger_rest_prev = sample

    def _hero_intent_label(h) -> str:
        # Prefer new explicit intent if present.
        if hasattr(h, "intent"):
            return str(getattr(h, "intent") or "").strip()
        # Fallback: derive from target/state for current prototype.
        tgt = getattr(h, "target", None)
        if isinstance(tgt, dict):
            t = str(tgt.get("type", "")).strip()
            if t:
                return t
        st = getattr(getattr(h, "state", None), "name", "")
        return str(st or "").strip()

    def _bounty_responder_count(bs, hs) -> int:
        # Prefer explicit responder metadata if present.
        if hasattr(bs, "responders"):
            resp = getattr(bs, "responders", None)
            if isinstance(resp, (list, set, tuple)):
                return len(resp)
        if hasattr(bs, "responder_count"):
            try:
                return int(getattr(bs, "responder_count"))
            except Exception:
                return 0
        # Fallback: infer from hero targets + assignment.
        bid = getattr(bs, "bounty_id", None)
        count = 0
        for h in hs:
            if not getattr(h, "is_alive", True):
                continue
            tgt = getattr(h, "target", None)
            if isinstance(tgt, dict) and tgt.get("type") == "bounty":
                if bid is None:
                    # If no id, treat any bounty target as "responding"
                    count += 1
                elif tgt.get("bounty_id") == bid:
                    count += 1
        if getattr(bs, "assigned_to", None):
            # Ensure at least 1 responder when assigned.
            count = max(count, 1)
        return count

    # Scripted damage follows the same sim-time schedule at every speed.
    next_castle_damage_ms = 3000
    for t in range(ticks):
        # Advance deterministic sim time (ms) at 60Hz, scaled by speed multiplier (wk12 Chronos).
        set_sim_now_ms(int(t * sim_dt * 1000))
        if args.realtime:
            # Keep pygame's internal clock advancing similarly to the real game loop.
            pygame.time.delay(int(dt * 1000))
            pygame.event.pump()
        # When paused (multiplier 0), skip sim updates but still advance loop for realtime/cleanup.
        if sim_dt <= 0:
            continue

        # Match the live scheduler: planning limits apply to one simulation step.
        get_pathfinding_budget().begin_frame()

        # Keep bounties consistent with the live game: expose only unclaimed bounties.
        bounties = bounty_system.get_unclaimed_bounties()

        game_state = {
            "heroes": heroes,
            "peasants": peasants,
            "enemies": enemies,
            "buildings": buildings,
            "bounties": bounties,
            "bounty_system": bounty_system,
            "castle": castle,
            "economy": economy,
            "world": world,
        }

        ai.update(sim_dt, heroes, game_state)
        for h in heroes:
            h.update(sim_dt, game_state)
        for p in peasants:
            p.update(sim_dt, game_state)

        if str(args.scenario) == "ranger_guild_rest_stability":
            _sample_ranger_rest(t, int(now_ms()))

        # Populate bounty contract fields (responders/tier) before any claims/cleanup so QA can observe >0.
        if hasattr(bounty_system, "update_ui_metrics"):
            try:
                bounty_system.update_ui_metrics(heroes, enemies, buildings)
            except Exception:
                pass

        # Process combat so hero hits can trigger retarget logic in CombatSystem.
        combat.process_combat(heroes, enemies, buildings)

        # Process bounties similarly to the live game loop.
        bounty_system.check_claims(heroes)
        bounty_system.cleanup()

        # WK2 scenario metrics/counters (contract-aware, deterministic-friendly).
        # WK65: read the single authoritative sim clock (set above via
        # set_sim_now_ms, which is speed-multiplier-aware) instead of a second,
        # multiplier-blind clock. The old `int((t * 1000) / 60)` diverged from
        # hero.stuck_since_ms under a speed multiplier, corrupting max_stuck_ms.
        now_ms_val = int(now_ms())
        for h in heroes:
            hid = id(h)

            # Stuck signals (prefer locked contract fields if present).
            if hasattr(h, "stuck_active") or hasattr(h, "get_stuck_snapshot"):
                _any_stuck_fields = True
            stuck_active = bool(getattr(h, "stuck_active", False))
            if stuck_active and not _prev_stuck_active.get(hid, False):
                scenario_counters["stuck_events"] += 1
            _prev_stuck_active[hid] = stuck_active

            if stuck_active:
                stuck_since = getattr(h, "stuck_since_ms", None)
                if stuck_since is not None:
                    try:
                        dur = max(0, int(now_ms_val) - int(stuck_since))
                        scenario_counters["max_stuck_ms"] = max(int(scenario_counters["max_stuck_ms"]), dur)
                    except Exception:
                        pass

            # Count recovery attempts as deltas (handles resets per target).
            if hasattr(h, "unstuck_attempts"):
                prev = int(_prev_unstuck_attempts.get(hid, 0))
                cur = int(getattr(h, "unstuck_attempts", 0))
                if cur > prev:
                    scenario_counters["unstuck_attempts"] += int(cur - prev)
                _prev_unstuck_attempts[hid] = cur

            # Inside-combat gating counters:
            # Count times a hero is inside, cannot attack, and has an enemy in range while off cooldown.
            if getattr(h, "is_inside_building", False):
                if hasattr(h, "can_attack"):
                    _any_can_attack_field = True
                can_attack_val = bool(getattr(h, "can_attack", True))
                if (not can_attack_val) and getattr(h, "attack_cooldown", 0) <= 0:
                    for e in enemies:
                        if not getattr(e, "is_alive", True):
                            continue
                        try:
                            if h.distance_to(e.x, e.y) <= getattr(h, "attack_range", TILE_SIZE * 1.5):
                                scenario_counters["inside_attack_blocks"] += 1
                                break
                        except Exception:
                            continue

        # wk12 Chronos: occupancy assertions (when building has occupants or heroes_resting).
        if args.qa and sim_dt > 0:
            for h in heroes:
                if not getattr(h, "is_alive", True):
                    continue
                hid = id(h)
                inside = bool(getattr(h, "is_inside_building", False))
                building = getattr(h, "inside_building", None)
                prev_building = _prev_hero_inside.get(hid)
                _prev_hero_inside[hid] = building if inside else None

                if inside and building is not None:
                    # Hero entered or is inside: building must list them.
                    if hasattr(building, "get_occupant_count") and hasattr(building, "occupants"):
                        try:
                            cnt = building.get_occupant_count()
                            if cnt < 1:
                                qa_occupancy_violations.append(
                                    f"occupancy: hero inside but get_occupant_count()={cnt}"
                                )
                            if h not in building.occupants:
                                qa_occupancy_violations.append(
                                    "occupancy: hero inside but hero not in building.occupants"
                                )
                        except Exception as e:
                            qa_occupancy_violations.append(f"occupancy: get_occupant_count/occupants error: {e}")
                    elif hasattr(building, "heroes_resting"):
                        if h not in building.heroes_resting:
                            qa_occupancy_violations.append(
                                "occupancy: hero inside Inn but not in building.heroes_resting"
                            )
                elif prev_building is not None:
                    # Hero just exited: must not be in that building's list.
                    if hasattr(prev_building, "occupants"):
                        if h in prev_building.occupants:
                            qa_occupancy_violations.append(
                                "occupancy: hero exited but still in building.occupants"
                            )
                    if hasattr(prev_building, "heroes_resting"):
                        if h in prev_building.heroes_resting:
                            qa_occupancy_violations.append(
                                "occupancy: hero exited but still in building.heroes_resting"
                            )

        # QA assertions:
        # - Bounty existence/response should be tracked for the whole run (a bounty may be claimed before warmup).
        # - Intent checks are gated by warmup to give the AI time to transition.
        if args.qa:
            bounties_enabled = bool(args.bounty) or (str(args.scenario) == "intent_bounty")
            if bounties_enabled:
                qa_bounty_exists = qa_bounty_exists or (int(getattr(bounty_system, "total_spent", 0)) > 0)
                if int(getattr(bounty_system, "total_claimed", 0)) > 0:
                    qa_bounty_has_responder = True
                if bounties:
                    b0 = bounties[0]
                    qa_bounty_responder_attr_present = qa_bounty_responder_attr_present or (
                        hasattr(b0, "responders") or hasattr(b0, "responder_count")
                    )
                    # Track whether any hero ever explicitly targets a bounty. Some profiles may
                    # incidentally claim a bounty while chasing enemies without ever "responding"
                    # to it as a chosen goal; don't fail those runs on responder-count positivity.
                    for h in heroes:
                        if not getattr(h, "is_alive", True):
                            continue
                        tgt = getattr(h, "target", None)
                        if isinstance(tgt, dict) and tgt.get("type") == "bounty":
                            qa_seen_bounty_target = True
                            break
                    # If responder tracking exists, enforce that it becomes >0 at least once.
                    if hasattr(b0, "responders") or hasattr(b0, "responder_count"):
                        qa_explicit_responder_seen = True
                        if _bounty_responder_count(b0, heroes) > 0:
                            qa_explicit_responder_positive = True
                            qa_bounty_has_responder = True
                    else:
                        # Pre-responder-tracking fallback: infer from hero target/assignment.
                        if _bounty_responder_count(b0, heroes) > 0:
                            qa_bounty_has_responder = True

            if t >= int(args.qa_warmup_ticks):
                for h in heroes:
                    if not getattr(h, "is_alive", True):
                        continue
                    if hasattr(h, "intent"):
                        qa_intent_attr_present = True
                    if _hero_intent_label(h):
                        qa_any_intent_seen = True

        # Preserve the 1x script: 50+1 damage at 3s, then 1 every 3s of SIM time.
        # Outer ticks are speed-dependent and would keep slow runs under attack.
        while (not args.no_enemies) and now_ms() >= next_castle_damage_ms:
            if next_castle_damage_ms == 3000:
                castle.take_damage(50)
            castle.take_damage(1)
            next_castle_damage_ms += 3000

        if t % args.log_every == 0:
            apd = avg_pairwise_distance(heroes)
            nb = new_building
            nb_state = f"hp={int(getattr(nb,'hp',0))}/{int(getattr(nb,'max_hp',0))} started={getattr(nb,'construction_started',False)} built={getattr(nb,'is_constructed',True)} targetable={getattr(nb,'is_targetable',True)}"
            castle_state = f"castle_hp={int(getattr(castle,'hp',0))}/{int(getattr(castle,'max_hp',0))}"
            pot_state = hero_potions_summary(heroes)
            bstate = bounties_summary(bounty_system)
            print(f"[t={t:04d}] avg_pairwise_dist={apd:.1f}  alive={len([h for h in heroes if h.is_alive])}  {pot_state}  {bstate}  {castle_state}  new_building[{nb_state}]")
            for h in heroes[: min(8, len(heroes))]:
                hid = getattr(h, "debug_id", h.name)
                hcls = getattr(h, "hero_class", "?")
                print(
                    f"  - {hid:<12} cls={hcls:<7} state={h.state.name:<10} gold={h.gold:<4} pots={getattr(h,'potions',0):<2} pos=({h.x:6.1f},{h.y:6.1f}) tgt={hero_target_label(h)}"
                )
            for p in peasants:
                print(f"  - Peasant      state={getattr(p,'state',None).name if getattr(p,'state',None) else '?':<10} hp={p.hp}/{p.max_hp} inside_castle={getattr(p,'is_inside_castle',False)} pos=({p.x:6.1f},{p.y:6.1f})")
            if attacker is not None:
                # Show whether the forced building-attacker goblin has retargeted off the building.
                tgt = getattr(attacker, "target", None)
                tgt_label = "None"
                if tgt is not None:
                    if hasattr(tgt, "building_type"):
                        tgt_label = f"building:{tgt.building_type}"
                    elif hasattr(tgt, "hero_class"):
                        tgt_label = f"hero:{getattr(tgt,'name','?')}"
                    elif hasattr(tgt, "is_inside_castle"):
                        tgt_label = "peasant"
                    else:
                        tgt_label = tgt.__class__.__name__
                print(f"  - GoblinAttacker target={tgt_label}")

    if llm:
        llm.stop()
    pygame.quit()
    # Restore default time behavior for any subsequent runs in the same Python process.
    set_sim_now_ms(None)

    if ranger_rest_hero is not None:
        final_hp = int(getattr(ranger_rest_hero, "hp", 0))
        scenario_counters["rest_heal_delta"] = final_hp - int(ranger_rest_initial_hp)
        rapid = (
            int(scenario_counters["max_inside_toggles_1s"]) >= RANGER_REST_RAPID_INSIDE_TOGGLES_1S
            or int(scenario_counters["max_position_snaps_1s"]) >= RANGER_REST_RAPID_POSITION_SNAPS_1S
            or int(scenario_counters["max_state_toggles_1s"]) >= RANGER_REST_RAPID_STATE_TOGGLES_1S
        )
        scenario_counters["rest_rapid_oscillation_events"] = int(rapid)
        if str(args.trace_out).strip():
            trace_path = Path(str(args.trace_out).strip())
            if not trace_path.is_absolute():
                trace_path = PROJECT_ROOT / trace_path
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            trace_payload = {
                "schema_version": "1.0",
                "scenario": str(args.scenario),
                "seed": int(args.seed),
                "sample_hz": 60,
                "thresholds": {
                    "rapid_inside_toggles_per_1s": RANGER_REST_RAPID_INSIDE_TOGGLES_1S,
                    "rapid_state_toggles_per_1s": RANGER_REST_RAPID_STATE_TOGGLES_1S,
                    "rapid_position_snaps_per_1s": RANGER_REST_RAPID_POSITION_SNAPS_1S,
                    "max_total_state_toggles": RANGER_REST_MAX_TOTAL_STATE_TOGGLES,
                    "position_snap_tiles": 0.75,
                    "teleport_tiles_per_tick": 1.25,
                },
                "summary": dict(scenario_counters),
                "samples": ranger_rest_samples,
            }
            trace_path.write_text(json.dumps(trace_payload, indent=2), encoding="utf-8")
            print(f"[ranger-rest] trace={trace_path}")

    if args.qa:
        failed = False
        # If the run is configured with bounties, require existence + at least one responder.
        bounties_enabled = bool(args.bounty) or (str(args.scenario) == "intent_bounty")
        if bounties_enabled:
            if not qa_bounty_exists:
                print("[qa] FAIL: expected at least one bounty to exist (bounties enabled)")
                failed = True
            if not qa_bounty_has_responder:
                print("[qa] FAIL: expected at least one bounty responder after warmup")
                failed = True
            if qa_explicit_responder_seen and qa_seen_bounty_target and not qa_explicit_responder_positive:
                print("[qa] FAIL: expected explicit bounty responder count to become > 0 (bounty targeting observed)")
                failed = True

        # Only enforce 'intent' non-empty if intent field is present (future-proof integration).
        if qa_intent_attr_present and not qa_any_intent_seen:
            print("[qa] FAIL: hero.intent exists but no non-empty intent observed after warmup")
            failed = True

        # WK2 scenario assertions (contract-aware; avoid flakiness before contracts exist).
        if str(args.scenario) == "hero_stuck_repro" and _any_stuck_fields:
            if int(scenario_counters.get("stuck_events", 0)) <= 0:
                print("[qa] FAIL: hero_stuck_repro expected >=1 stuck detection event (stuck_active)")
                failed = True
            if int(scenario_counters.get("unstuck_attempts", 0)) <= 0:
                print("[qa] FAIL: hero_stuck_repro expected >=1 recovery attempt (unstuck_attempts delta)")
                failed = True

        if str(args.scenario) == "inside_combat_repro" and _any_can_attack_field:
            if int(scenario_counters.get("inside_attack_blocks", 0)) <= 0:
                print("[qa] FAIL: inside_combat_repro expected >=1 inside_attack_blocks when can_attack field exists")
                failed = True

        if str(args.scenario) == "ranger_guild_rest_stability":
            if int(scenario_counters.get("rest_rapid_oscillation_events", 0)) > 0:
                print(
                    "[qa] FAIL: ranger_guild_rest_stability observed rapid rest oscillation"
                    f" (max_inside_toggles_1s={int(scenario_counters.get('max_inside_toggles_1s', 0))},"
                    f" max_state_toggles_1s={int(scenario_counters.get('max_state_toggles_1s', 0))},"
                    f" max_position_snaps_1s={int(scenario_counters.get('max_position_snaps_1s', 0))})"
                )
                failed = True
            if int(scenario_counters.get("rest_state_toggles", 0)) > RANGER_REST_MAX_TOTAL_STATE_TOGGLES:
                # WK167: whole-run churn bound (catches the pre-fix ambient
                # arrive->re-issue flicker totals of 227-235 vs <=53 post-fix).
                print(
                    "[qa] FAIL: ranger_guild_rest_stability total state toggles exceeded bound"
                    f" (rest_state_toggles={int(scenario_counters.get('rest_state_toggles', 0))}"
                    f" > {RANGER_REST_MAX_TOTAL_STATE_TOGGLES})"
                )
                failed = True
            if int(scenario_counters.get("rest_teleport_violations", 0)) > 0:
                print("[qa] FAIL: ranger_guild_rest_stability observed >1.25-tile single-tick teleport")
                failed = True
            if int(scenario_counters.get("rest_entries", 0)) < 1:
                print("[qa] FAIL: ranger_guild_rest_stability expected the ranger to enter the guild")
                failed = True
            if int(scenario_counters.get("rest_exits", 0)) < 1:
                print("[qa] FAIL: ranger_guild_rest_stability expected the healed ranger to exit the guild")
                failed = True
            if int(scenario_counters.get("rest_heal_delta", 0)) < 10:
                print("[qa] FAIL: ranger_guild_rest_stability expected at least 10 HP healed")
                failed = True
            if bool(getattr(ranger_rest_hero, "is_inside_building", False)):
                print("[qa] FAIL: ranger_guild_rest_stability ranger remained inside after the lifecycle window")
                failed = True

        # wk12 Chronos: occupancy assertions (Inn or base Building occupants).
        for msg in qa_occupancy_violations:
            print(f"[qa] FAIL: {msg}")
            failed = True

        # wk13 Living Interiors: MicroViewManager enter/exit must not crash in headless.
        if str(args.scenario) == "interior_view" and not qa_interior_view_ok:
            print("[qa] FAIL: interior_view scenario — MicroViewManager enter_interior/exit_interior raised an exception")
            failed = True

        # wk14 Persona and Presence: quest panel enter/exit must not crash in headless.
        if str(args.scenario) == "quest_panel" and not qa_quest_panel_ok:
            print("[qa] FAIL: quest_panel scenario — MicroViewManager enter_quest/exit_quest raised an exception")
            failed = True

        # wk14 Persona and Presence: conversation request/response cycle must not crash (mock provider).
        if str(args.scenario) == "conversation" and not qa_conversation_ok:
            print("[qa] FAIL: conversation scenario — request_conversation/get_conversation_response raised an exception")
            failed = True

        if not failed:
            # Print a small summary so CI logs show what was checked vs skipped.
            print(
                "[qa] PASS:"
                f" bounty_exists={qa_bounty_exists if bounties_enabled else 'n/a'}"
                f" bounty_has_responder={qa_bounty_has_responder if bounties_enabled else 'n/a'}"
                f" bounty_responder_attr_present={qa_bounty_responder_attr_present if bounties_enabled else 'n/a'}"
                f" bounty_responder_explicit={qa_explicit_responder_positive if qa_explicit_responder_seen else 'n/a'}"
                f" intent_attr_present={qa_intent_attr_present}"
            )

        # Always print scenario counters for CI triage.
        try:
            print(
                "[scenario] counters:"
                f" scenario={args.scenario}"
                f" stuck_events={int(scenario_counters.get('stuck_events', 0))}"
                f" unstuck_attempts={int(scenario_counters.get('unstuck_attempts', 0))}"
                f" inside_attack_blocks={int(scenario_counters.get('inside_attack_blocks', 0))}"
                f" max_stuck_ms={int(scenario_counters.get('max_stuck_ms', 0))}"
                f" rest_entries={int(scenario_counters.get('rest_entries', 0))}"
                f" rest_exits={int(scenario_counters.get('rest_exits', 0))}"
                f" rest_inside_toggles={int(scenario_counters.get('rest_inside_toggles', 0))}"
                f" rest_state_toggles={int(scenario_counters.get('rest_state_toggles', 0))}"
                f" rest_position_snaps={int(scenario_counters.get('rest_position_snaps', 0))}"
                f" rest_teleport_violations={int(scenario_counters.get('rest_teleport_violations', 0))}"
                f" max_inside_toggles_1s={int(scenario_counters.get('max_inside_toggles_1s', 0))}"
                f" max_state_toggles_1s={int(scenario_counters.get('max_state_toggles_1s', 0))}"
                f" max_position_snaps_1s={int(scenario_counters.get('max_position_snaps_1s', 0))}"
                f" rest_heal_delta={int(scenario_counters.get('rest_heal_delta', 0))}"
                f" rest_rapid_oscillation_events={int(scenario_counters.get('rest_rapid_oscillation_events', 0))}"
            )
        except Exception:
            pass
        return 1 if failed else 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())


