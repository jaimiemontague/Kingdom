# WK147 — Normal Difficulty Rebalance + Go-To Flag

Date: 2026-07-08
Owner: Agent 01 ExecutiveProducer_PM
Status: **Approved by Jaimie — ready to kick off**

---

## Goal

Two player-facing outcomes this sprint:

1. **Normal mode is no longer a cakewalk.** Enemies hit harder and have more HP via Normal difficulty multipliers (Option B), the initial goblin wave grows from 10 → 16, and the first few minutes of a Normal game feel genuinely threatening.
2. **A new "Go-To Flag"** (hotkey **G**, costs 10 gold) gives the player a cheap way to nudge nearby heroes toward a specific spot — filling the gap between doing nothing and spending 25 gold on a full bounty.

---

## Decisions (Confirmed by Jaimie)

| # | Question | Answer |
|---|----------|--------|
| 1 | Rebalance approach | **Option B** — raise Normal's difficulty multipliers above 1.0 (keep base stats untouched) |
| 2 | Which enemies | **All enemies** get the bump (via the multiplier system — automatic) |
| 3 | Initial wave size | **16 goblins** (up from 10) |
| 4 | Go-To Flag hotkey | **G** — currently free (WK114 cleared zombie building hotkeys; guardhouse is on U) |
| 5 | Attraction radius | **10 tiles strong** / **20 tiles max** |
| 6 | Flag expiry | **On arrival** — first hero to reach it claims it and it vanishes |
| 7 | Fog strictness | **`Visibility.VISIBLE` only** — explored-but-not-visible (SEEN) is blocked |
| 8 | Combat immunity | **Yes** — heroes in combat, retreating, or going to a shop/market ignore it. The existing idle-only decision loop already ensures this (`_idle_take_bounty` in `ai/behaviors/exploration.py` line 349 only fires when `HeroState.IDLE`), but Agent 06 should add an **explicit guard** for goto-flags in `score_bounty` as a safety net |

---

## Scope

### In Scope

- **Feature 1 — Normal Difficulty Rebalance:**
  - Add `normal_enemy_hp_mult` and `normal_enemy_damage_mult` fields to `DifficultyConfig` in `config.py`
  - Update `_MULTIPLIERS[DifficultyLevel.NORMAL]` in `game/systems/difficulty.py` to use these new multipliers (suggested: HP × 1.15, damage × 1.2)
  - Increase initial goblin wave count: `goblin_count` 10 → 16 in `config.py`
  - Re-run the QA seed matrix to verify the tuning is in the desired range

- **Feature 2 — Go-To Flag:**
  - New `bounty_type="goto"` on the existing `Bounty` class (reuse, don't reinvent)
  - Placement validation: `Visibility.VISIBLE` + within 10 tiles of a player building
  - **Large center-screen error overlay** on placement failure (auto-fades after 2.5s)
  - Distance-decaying attractiveness: heroes within 10 tiles strongly drawn; at 20 tiles negligible; beyond 20 tiles completely ignored
  - Costs 10 gold (deducted from treasury)
  - Hotkey **G** + command bar button
  - AI behavior: integrate into hero decision loop; heroes in combat/retreating/shopping ignore it
  - Claims on first hero arrival (proximity claim like explore bounties)
  - Visually distinct world marker (different color from bounties)

### Out of Scope

- New enemy types
- New quest content
- Version bump, changelog, git tag
- Difficulty menu UI redesign
- Changes to Hard/Easy multipliers (they keep their existing values)
- LLM/AI prompt changes beyond the Go-To Flag attraction logic
- Changing guardhouse hotkey (it's already on U, not G)

---

## Architecture

### Feature 1: Normal Difficulty Rebalance

#### Agent 05 (GameplaySystemsDesigner) — PRIMARY

**Context you need:**

The game uses a `DifficultySystem` (`game/systems/difficulty.py`) with three levels: Easy, Normal, Hard. Each level has multipliers for `spawn_interval`, `enemies_per_wave`, `enemy_hp`, `enemy_damage`, and `wave_event_count`. Currently Normal is hardcoded to 1.0 for all multipliers (lines 39-45). The multipliers are fed by a `DifficultyConfig` dataclass in `config.py` (lines 46-57), which currently only has `easy_*` and `hard_*` fields.

The initial goblin wave is controlled by `InitialWaveConfig` in `config.py` (lines 69-108). The `goblin_count` field (line 78, currently 10) has an env override `KINGDOM_INITIAL_WAVE_GOBLINS`.

**What to change:**

1. **`config.py`** — add Normal multiplier fields to `DifficultyConfig` (around line 46):
   ```python
   @dataclass(frozen=True)
   class DifficultyConfig:
       """WK60: Difficulty system tuning knobs (Feature 8 — Make It Fun)."""
       default_difficulty: str = "normal"
       # Easy multipliers (unchanged)
       easy_spawn_interval_mult: float = 1.5
       easy_enemy_count_mult: float = 0.6
       easy_enemy_hp_mult: float = 0.7
       easy_enemy_damage_mult: float = 0.7
       # WK147: Normal multipliers (was implicitly 1.0 for everything)
       normal_spawn_interval_mult: float = 0.9   # 10% faster spawns
       normal_enemy_count_mult: float = 1.0       # same count
       normal_enemy_hp_mult: float = 1.15          # 15% more HP
       normal_enemy_damage_mult: float = 1.2       # 20% more damage
       # Hard multipliers (unchanged)
       hard_spawn_interval_mult: float = 0.7
       hard_enemy_count_mult: float = 1.5
       hard_enemy_hp_mult: float = 1.3
       hard_enemy_damage_mult: float = 1.3
   ```

2. **`game/systems/difficulty.py`** — update `_MULTIPLIERS[DifficultyLevel.NORMAL]` (lines 39-45) to use the new config fields instead of hardcoded 1.0:
   ```python
   DifficultyLevel.NORMAL: {
       "spawn_interval": _cfg.normal_spawn_interval_mult,      # 0.9
       "enemies_per_wave": _cfg.normal_enemy_count_mult,        # 1.0
       "enemy_hp": _cfg.normal_enemy_hp_mult,                   # 1.15
       "enemy_damage": _cfg.normal_enemy_damage_mult,           # 1.2
       "wave_event_count": _cfg.normal_enemy_count_mult,        # 1.0
   },
   ```

3. **`config.py`** — increase initial goblin wave: change `goblin_count` default from `"10"` to `"16"` on line 78:
   ```python
   goblin_count: int = int(os.getenv("KINGDOM_INITIAL_WAVE_GOBLINS", "16"))
   ```

4. **`config.py`** — `spawn_dist_tiles` (line 108): the WK137 tuning notes (lines 86-108) explain why 29 was chosen. With 16 goblins (60% more), the wave is denser and engages harder. You may need to **increase** `spawn_dist_tiles` slightly (to ~31-32) so the larger wave doesn't one-shot the hero line before they can react, or **decrease** it to ~27 if you want the engagement faster. **Run the QA sweep to find the right value.** Start with 29 and adjust based on the death matrix.

**Files you MAY edit:**
- `config.py` (ONLY the `DifficultyConfig` fields + `InitialWaveConfig.goblin_count` + `spawn_dist_tiles` if needed)
- `game/systems/difficulty.py` (ONLY the `_MULTIPLIERS[DifficultyLevel.NORMAL]` dict)

**Files you MUST NOT edit:**
- `game/systems/combat.py`
- `game/entities/hero.py`
- `game/systems/wave_events.py` (wave table stays the same — the multipliers handle scaling)
- Any UI files
- Any AI files

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- The initial wave QA matrix still passes. Check `tests/test_wk137_initial_wave.py` for the test — run it:
  ```powershell
  python -m pytest tests/test_wk137_initial_wave.py -v
  ```
  If the test has hardcoded thresholds for hero deaths (e.g. mean ≤ 1.5), you may need to relax them to account for the new tougher Normal. The new target band is **1.5–3.5 mean hero deaths** for 10 heroes on Normal. If the test doesn't exist, create a quick verification script at `tests/test_wk147_balance_verify.py`.
- Easy mode (`DifficultyLevel.EASY`) still applies its 0.7× multipliers on top of the unchanged base stats — verify this feels manageable (enemies should be weaker than old Normal).

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` — must exit 0
2. Run the initial wave matrix (10 seeds, Normal difficulty):
   ```powershell
   python -m pytest tests/test_wk137_initial_wave.py -v
   ```
   Or create and run a quick 10-seed sweep if the existing test doesn't report mean deaths clearly.
3. Sanity-check Easy mode: confirm `DifficultySystem().get_multiplier("enemy_hp")` returns `0.7` when set to Easy.
4. Sanity-check Normal mode: confirm `DifficultySystem().get_multiplier("enemy_hp")` returns `1.15` when set to Normal (the new value, not 1.0).
5. Report: files changed, commands run + exit codes, mean hero deaths for Normal vs Easy, follow-ups.

---

### Feature 2: Go-To Flag

This feature touches **four agent domains**. I'm breaking it into waves to avoid file collisions.

#### Wave 1 (parallel): Agent 05 + Agent 08

##### Agent 05 — Go-To Flag Sim Logic

**What to build:**

1. **`config.py`** — add new constants (put them near `BOUNTY_REWARD_LOW` around line 370):
   ```python
   # WK147: Go-To Flag
   GOTO_FLAG_COST = 10                           # gold cost to place
   GOTO_FLAG_ATTRACT_RADIUS_TILES = 20           # max attraction radius (beyond = ignored)
   GOTO_FLAG_STRONG_RADIUS_TILES = 10            # full-strength attraction radius
   GOTO_FLAG_BUILDING_PROXIMITY_TILES = 10       # must be within this of a player building to place
   GOTO_FLAG_HOTKEY = "g"                         # build hotkey
   ```

2. **Reuse `Bounty` with `bounty_type="goto"`**. This automatically gets proximity claim, UI metrics, cleanup, and the existing bounty rendering pipeline. The Go-To Flag is basically a cheap explore bounty with different attraction math.

3. **Placement validation in `game/engine_facades/actions.py`** — create a new `place_goto_flag(engine)` function. Model it on the existing `place_bounty()` (lines 145-177), but add validation:

   ```python
   def place_goto_flag(engine: "GameEngine"):
       """Place a Go-To Flag at the current mouse position (WK147)."""
       from game.world import Visibility
       from config import (
           GOTO_FLAG_COST,
           GOTO_FLAG_BUILDING_PROXIMITY_TILES,
           TILE_SIZE,
       )
       import math

       mouse_pos = engine.input_manager.get_mouse_pos() if getattr(engine, "input_manager", None) else pygame.mouse.get_pos()
       world_x, world_y = engine.pointer_world_xy((mouse_pos[0], mouse_pos[1]))

       # Convert to grid coordinates
       gx = int(world_x // TILE_SIZE)
       gy = int(world_y // TILE_SIZE)
       world = engine.sim.world

       # --- Validation 1: Fog check ---
       # Must be Visibility.VISIBLE (value 2), NOT SEEN (1) or UNSEEN (0)
       tile_visible = False
       if 0 <= gx < world.width and 0 <= gy < world.height:
           tile_visible = (world.visibility[gy][gx] == Visibility.VISIBLE)

       if not tile_visible:
           _show_goto_error(engine, "Go-To Flag can only be placed in visible areas near your buildings!")
           return

       # --- Validation 2: Building proximity check ---
       near_building = False
       for b in engine.sim.buildings:
           if getattr(b, "is_lair", False):
               continue
           # Check distance in tiles
           bx = int(getattr(b, "center_x", b.x) // TILE_SIZE)
           by = int(getattr(b, "center_y", b.y) // TILE_SIZE)
           dist = math.sqrt((gx - bx) ** 2 + (gy - by) ** 2)
           if dist <= GOTO_FLAG_BUILDING_PROXIMITY_TILES:
               near_building = True
               break

       if not near_building:
           _show_goto_error(engine, "Go-To Flag can only be placed near your buildings!")
           return

       # --- Validation 3: Gold check ---
       if not engine.economy.add_bounty(GOTO_FLAG_COST):
           engine.hud.add_message("Not enough gold for Go-To Flag!", (255, 100, 100))
           if engine.audio_system is not None:
               engine.audio_system.play_sfx("ui_error")
           return

       # Success — place as a bounty with type "goto"
       engine.bounty_system.place_bounty(world_x, world_y, GOTO_FLAG_COST, "goto")
       engine.hud.add_message(f"Go-To Flag placed ($10). Nearby heroes will investigate.", (100, 255, 100))

       engine.event_bus.emit({
           "type": GameEventType.BOUNTY_PLACED.value,
           "x": float(world_x),
           "y": float(world_y),
       })


   def _show_goto_error(engine, message: str):
       """Show a large center-screen error for Go-To Flag placement failures."""
       if hasattr(engine.hud, "show_center_error"):
           engine.hud.show_center_error(message)
       else:
           # Fallback if Agent 08 hasn't finished yet
           engine.hud.add_message(message, (255, 80, 80))
       if engine.audio_system is not None:
           engine.audio_system.play_sfx("ui_error")
   ```

4. **Wire into `GameCommands` protocol and `EngineBackedGameCommands` (`game/game_commands.py`):**
   - Add `def place_goto_flag(self) -> None: ...` to the `GameCommands` protocol class (near line 143 where `place_bounty` is)
   - Add the implementation in `EngineBackedGameCommands` (near line 407):
     ```python
     def place_goto_flag(self) -> None:
         self._engine.place_goto_flag()
     ```

5. **Wire into `game/engine.py`** — add method near line 708 (where `place_bounty` is):
   ```python
   def place_goto_flag(self):
       """WK147: Place a Go-To Flag at mouse position."""
       from game.engine_facades import actions
       return actions.place_goto_flag(self)
   ```

6. **Update `BountySystem.check_claims()` in `game/systems/bounty.py`** — line 230 currently only proximity-claims `bounty_type == "explore"`. Change it to ALSO claim `"goto"`:
   ```python
   # Before (line 230):
   if getattr(bounty, "bounty_type", "explore") != "explore":
       continue
   # After:
   if getattr(bounty, "bounty_type", "explore") not in ("explore", "goto"):
       continue
   ```

**Files you MAY edit:**
- `config.py` (the new `GOTO_FLAG_*` constants + `DifficultyConfig` + `InitialWaveConfig` from Feature 1)
- `game/engine_facades/actions.py` (add `place_goto_flag` + `_show_goto_error` functions)
- `game/game_commands.py` (add protocol method + implementation)
- `game/engine.py` (add `place_goto_flag` method)
- `game/systems/bounty.py` (ONLY the `check_claims` type filter on line 230)
- `game/events.py` (add `GOTO_FLAG_PLACED` to `GameEventType` if you want a distinct event; or reuse `BOUNTY_PLACED`)
- `game/systems/difficulty.py` (ONLY the `_MULTIPLIERS[DifficultyLevel.NORMAL]` dict — Feature 1)

**Files you MUST NOT edit:**
- `game/ui/**` (Agent 08's domain)
- `ai/**` (Agent 06's domain)
- `game/input/**` (Agent 08 wires the hotkey)
- `game/graphics/**`

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- A new test `tests/test_wk147_goto_flag.py` that verifies:
  - Place goto flag in a `Visibility.VISIBLE` tile near a building → succeeds, bounty list has a `bounty_type="goto"` entry with `reward=10`
  - Place goto flag in a `Visibility.UNSEEN` tile → fails (no bounty created)
  - Place goto flag in a `Visibility.SEEN` tile → fails (no bounty created — SEEN is NOT enough)
  - Place goto flag far from any building (> 10 tiles) → fails
  - Place goto flag with 0 gold → fails
  - A hero within claim radius claims it (via `check_claims`) and it vanishes
- Feature 1 balance tests also pass (see Feature 1 section above)

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` — must exit 0
2. `python -m pytest tests/test_wk147_goto_flag.py -v` — all tests pass
3. Confirm placement validation: read `game/world.py` lines 32-35 (`Visibility.UNSEEN=0, SEEN=1, VISIBLE=2`). Your fog check must reject 0 and 1, accept only 2.
4. Report: files changed, commands run + exit codes, evidence, follow-ups.

---

##### Agent 08 (UX_UI_Director) — Go-To Flag UI

**Context you need:**

The command bar (`game/ui/command_bar.py`) currently has 3 buttons: Build, Hire, Bounty (see `specs` list starting at line 56). Keyboard input lives in `game/input/keyboard.py` — the `G` key is free (line 168 explicitly says the old zombie hotkeys including G are free). Mouse actions are in `game/input/mouse.py` — see line 185 for how `"place_bounty"` is handled.

Bounties are drawn as world markers in `game/graphics/pygame_renderer.py` and possibly `game/graphics/ursina_renderer.py`. Check how `bounty.bounty_type` is used in the renderer to decide color/shape.

Agent 05 is building a `show_center_error(message)` method call on the HUD. **You** need to implement the rendering side.

**What to build:**

1. **Center-screen error overlay** — add to `game/ui/hud.py`:
   ```python
   def show_center_error(self, message: str, duration_ms: int = 2500) -> None:
       """WK147: Show a large, impossible-to-miss error message centered on screen."""
       import time
       self._center_error_text = message
       self._center_error_expire = time.time() + (duration_ms / 1000.0)
   ```
   Then in the HUD's `render()` method (or `draw()` — find where the HUD draws its final pass), add a block at the **very end** (drawn last = on top of everything):
   ```python
   # WK147: center-screen error overlay
   if getattr(self, "_center_error_text", None):
       import time
       if time.time() < getattr(self, "_center_error_expire", 0):
           # Draw a large dark semi-transparent box with the error text
           # Use 36-48pt bold font, bright red/orange text
           # 60-80% of screen width, vertically centered
           # Dark backing (0, 0, 0, 180) for readability
           ...
       else:
           self._center_error_text = None
   ```
   Requirements:
   - **Must be impossible to miss** — think 36-48pt font, 60-80% screen width, vertically centered
   - Dark semi-transparent background panel (RGBA ~(20, 0, 0, 200))
   - Text in bright red or orange-red (e.g. `(255, 80, 60)`)
   - Auto-disappears after `duration_ms` (wall clock is fine for UI overlays)
   - **No per-frame allocation** when not active — just check the flag and skip

2. **Command bar button** — add a 4th button to `game/ui/command_bar.py` in the `specs` list (line 56):
   ```python
   {
       "title": "Go-To",
       "hotkey_chip": "G",
       "tooltip": "Go-To Flag\nHotkey: G\nCost: $10\nPlace near buildings in visible areas\nNearby heroes will investigate",
       "action": "place_goto_flag",
       "icon": self._icon_goto,  # create a simple icon or reuse bounty with a green tint
   },
   ```
   Note: the command bar auto-layouts buttons, so adding a 4th should just work if the button widths adjust. Check that `button_w` calculation on line 51 handles 4 buttons properly (it does `cmd_rect.width / 3` — change to `/ 4` or `/ len(specs)`).

3. **Keyboard hotkey** — add to `game/input/keyboard.py` (after the `'b'` bounty handler at line 212):
   ```python
   elif event.key == 'g':
       # WK147: Place a Go-To Flag
       c.place_goto_flag()
   ```
   **Important:** `G` is listed as free (line 168), but verify it's not in `BUILD_HOTKEY_TO_TYPE` by checking `game/input_handler.py`. If for some reason it IS in there, remove it from the build hotkey map (it was a zombie building hotkey from WK114).

4. **Mouse action** — add to `game/input/mouse.py` (near line 185):
   ```python
   if action == "place_goto_flag":
       c.place_goto_flag()
   ```

5. **World marker visual differentiation** — Go-To Flags should look distinct from gold bounty markers:
   - Check `game/graphics/pygame_renderer.py` for how bounties are drawn. Add a branch: if `bounty.bounty_type == "goto"`, use **bright green** (e.g. `(50, 220, 80)`) or **cyan** `(0, 200, 200)` instead of the default gold color.
   - Do the same in `game/graphics/ursina_renderer.py` if bounty markers exist there.
   - Keep the marker shape similar (flag/circle) but the color change makes it instantly distinguishable.

**Files you MAY edit:**
- `game/ui/hud.py` (add `show_center_error` method + render hook)
- `game/ui/command_bar.py` (add Go-To button + fix button width for 4 buttons)
- `game/input/keyboard.py` (add `'g'` hotkey)
- `game/input/mouse.py` (add `"place_goto_flag"` action handler)
- `game/graphics/pygame_renderer.py` (bounty marker color branch for `"goto"`)
- `game/graphics/ursina_renderer.py` (same — only if bounty markers exist there)

**Files you MUST NOT edit:**
- `config.py` (Agent 05 owns)
- `game/systems/**` (Agent 05's domain)
- `game/engine.py`, `game/game_commands.py` (Agent 05 wires these)
- `ai/**` (Agent 06's domain)

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- Screenshot evidence of the command bar with 4 buttons:
  ```powershell
  python tools/capture_screenshots.py --scenario base_overview --seed 3 --out docs/screenshots/wk147_agent08_verify --size 1920x1080 --ticks 60
  ```
- Screenshot evidence of the center error overlay (if you can trigger it via a scenario — create a `wk147_goto_error` scenario in `tools/screenshot_scenarios.py` if needed that attempts placement in fog)
- The Go-To Flag renders in a distinct color (green/cyan) from bounties (gold) in the game world

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` — must exit 0
2. Capture and inspect screenshots:
   ```powershell
   python tools/capture_screenshots.py --scenario base_overview --seed 3 --out docs/screenshots/wk147_agent08_verify --size 1920x1080 --ticks 60
   ```
3. Inspect the output PNGs — confirm the "Go-To" button is visible alongside Build/Hire/Bounty in the command bar
4. If you created a scenario for the error overlay, capture and inspect that too
5. Record evidence in your agent log: commands run, output PNG paths, visual confirmation details

---

#### Wave 2 (after Wave 1): Agent 06 + Agent 11

##### Agent 06 (AIBehaviorDirector_LLM) — Go-To Flag Attraction AI

**Context you need:**

Hero AI bounty pursuit lives in `ai/behaviors/bounty_pursuit.py`. The `score_bounty()` function (line 170) computes a heuristic score for each bounty. Heroes evaluate bounties ONLY when IDLE (called from `_idle_take_bounty` in `ai/behaviors/exploration.py` line 349). The minimum score threshold to pursue is `0.15` (line 161).

The Go-To Flag uses `bounty_type="goto"` on the existing `Bounty` class. It costs 10 gold (reward=10). The key design constraint from Jaimie:
- Within **10 tiles**: strongly attracted (easy gold, heroes nearby should definitely go)
- Between **10–20 tiles**: linearly decaying attraction
- Beyond **20 tiles**: completely ignored
- Heroes in **combat, retreating, or shopping** must NOT be pulled (the IDLE-only call path already handles this — heroes in `FIGHTING`, `RETREATING`, `SHOPPING` states never reach `_idle_take_bounty`)

Config constants (defined by Agent 05 in `config.py`):
- `GOTO_FLAG_ATTRACT_RADIUS_TILES = 20`
- `GOTO_FLAG_STRONG_RADIUS_TILES = 10`

**What to build:**

1. **Modify `score_bounty()` in `ai/behaviors/bounty_pursuit.py`** (starts at line 170). Add a special branch early in the function, after `dist_tiles` is computed (around line 185) but before the class bias section:

   ```python
   # WK147: Go-To Flag — distance-decaying attraction
   from config import GOTO_FLAG_ATTRACT_RADIUS_TILES, GOTO_FLAG_STRONG_RADIUS_TILES

   btype = getattr(bounty, "bounty_type", "explore")
   if btype == "goto":
       # Beyond max radius: completely ignore
       if dist_tiles > GOTO_FLAG_ATTRACT_RADIUS_TILES:
           return -1.0
       # Within strong radius: very attractive (treat like a 60-gold bounty nearby)
       if dist_tiles <= GOTO_FLAG_STRONG_RADIUS_TILES:
           proximity_mult = 3.0
       else:
           # Linear decay from 3.0 at strong_radius to 0.1 at attract_radius
           t = (dist_tiles - GOTO_FLAG_STRONG_RADIUS_TILES) / (
               GOTO_FLAG_ATTRACT_RADIUS_TILES - GOTO_FLAG_STRONG_RADIUS_TILES
           )
           proximity_mult = 3.0 - (2.9 * t)
       # Base score using the goto flag's reward (10 gold)
       reward = float(getattr(bounty, "reward", 10))
       risk = float(bounty.estimate_risk(enemies)) if hasattr(bounty, "estimate_risk") else 0.0
       base = (math.sqrt(max(0.0, reward))) / (1.0 + dist_tiles ** 1.1)
       base -= 0.35 * risk
       base *= proximity_mult
       base += ai._ai_rng.uniform(-0.15, 0.15)
       return base
   ```

2. **Do NOT change how heroes respond to regular bounties.** This is an early-return branch that only activates for `bounty_type == "goto"`. Regular explore/attack_lair/defend_building/hunt bounties fall through to the existing scoring code unchanged.

3. **Verify the IDLE-only gating:** The call chain is `_idle_take_bounty` (exploration.py:349) → `maybe_take_bounty` (bounty_pursuit.py:119) → `score_bounty`. Heroes in `HeroState.FIGHTING`, `RETREATING`, `SHOPPING`, or `RESTING` never reach `_idle_take_bounty`. Add a comment in your code noting this design property for future maintainers:
   ```python
   # WK147: Go-To Flags are only evaluated when hero is IDLE (via _idle_take_bounty).
   # Heroes in FIGHTING, RETREATING, SHOPPING, or RESTING never reach this code.
   ```

**Files you MAY edit:**
- `ai/behaviors/bounty_pursuit.py` (add goto-flag branch in `score_bounty`)

**Files you MUST NOT edit:**
- `config.py` (Agent 05 owns)
- `game/systems/**` (Agent 05's domain)
- `game/ui/**` (Agent 08's domain)
- `game/engine.py`, `game/game_commands.py`
- `ai/behaviors/exploration.py` (don't change the IDLE decision loop)

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- A new test `tests/test_wk147_goto_ai.py` that verifies:
  - `score_bounty` for a goto-flag bounty 5 tiles away → returns a high score (> 2.0)
  - `score_bounty` for a goto-flag bounty 15 tiles away → returns a moderate score (0.3–2.0)
  - `score_bounty` for a goto-flag bounty 25 tiles away → returns a negative score (< 0, meaning completely ignored — below the 0.15 threshold at line 161)
  - `score_bounty` for a regular explore bounty 25 tiles away → returns a positive score (proves regular bounties aren't broken by this change)
  - The test should mock a minimal hero, bounty, and AI context — see existing tests for patterns.

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` — must exit 0
2. `python -m pytest tests/test_wk147_goto_ai.py -v` — all tests pass
3. Optionally: `python main.py --no-llm` → place a goto flag near heroes → watch them walk to it. Place one 25+ tiles away → confirm they ignore it.
4. Report: files changed, score values for near/mid/far, commands run + exit codes, evidence.

---

##### Agent 11 (QA_TestEngineering_Lead) — Verification Pass

**What to do:**

1. Run the full QA suite:
   ```powershell
   python tools/qa_smoke.py --quick
   ```

2. Run the balance matrix:
   ```powershell
   python -m pytest tests/test_wk137_initial_wave.py -v
   ```

3. Run the new goto flag tests:
   ```powershell
   python -m pytest tests/test_wk147_goto_flag.py tests/test_wk147_goto_ai.py -v
   ```

4. Screenshot the game to confirm visual changes:
   ```powershell
   python tools/capture_screenshots.py --scenario base_overview --seed 3 --out docs/screenshots/wk147_qa_verify --size 1920x1080 --ticks 480
   ```
   Inspect the output PNGs for:
   - Command bar has 4 buttons (Build, Hire, Bounty, Go-To)
   - No visual regressions in the HUD
   - If a goto flag was placed in the scenario, it should appear in a distinct color

5. If any gate fails, file a bug in your agent log: which gate, error output, which agent's code likely caused it.

**Files you MAY edit:**
- `tests/test_wk147_*.py` (add more tests if gaps found)
- Your agent log

**Files you MUST NOT edit:**
- Any game code, config, or UI files

---

## Integration Order

```
Wave 1 (parallel):
  ├── Agent 05: DifficultyConfig normal mults + goblin_count=16 + goto flag sim logic + engine wiring
  └── Agent 08: center error overlay + command bar Go-To button + G hotkey + green/cyan flag marker

Wave 2 (after Wave 1, parallel):
  ├── Agent 06: AI distance-decay attraction for goto flags in score_bounty
  └── Agent 11: QA verification pass (all gates + screenshots)

Human gate: Jaimie playtests
  python main.py --no-llm
  - Play Normal difficulty for 5 minutes
  - Confirm initial wave with 16 goblins is harder (1.5–3.5 hero deaths)
  - Place Go-To flags near buildings in visible areas → heroes walk to them
  - Place Go-To flags in fog / far from buildings → big center-screen error
  - Place regular bounties → still work exactly as before
```

## Send List

- **Agent 05** — GameplaySystemsDesigner **(HIGH intelligence)** — novel balance tuning via multiplier system + new flag mechanic sim logic + test authorship
- **Agent 08** — UX_UI_Director **(MEDIUM intelligence)** — UI additions following existing command bar + HUD patterns
- **Agent 06** — AIBehaviorDirector_LLM **(MEDIUM intelligence)** — extending existing `score_bounty` with a distance-decay branch
- **Agent 11** — QA_TestEngineering_Lead **(LOW intelligence)** — running known gates + reporting results

Do NOT send to: 02, 03, 04, 07, 09, 10, 12, 13, 14, 15.

## Risks

1. **Balance overshoot:** Normal 1.15× HP / 1.2× damage + 16 goblins might make Normal feel like Hard. Mitigation: the QA seed matrix gives quantitative feedback; we can always tweak the multipliers.
2. **Go-To Flag + Bounty interaction:** Heroes might prefer goto flags over bounties because they're closer and cheaper. Mitigation: goto flags only matter within 20 tiles and their base reward (10 gold) scores low at range — they can't compete with a 60-gold bounty across town.
3. **Center error overlay performance:** A large overlay drawn every frame could cost FPS. Mitigation: only draw when active (flag-gated), simple rect+text, no per-frame allocation.
4. **Wave 1 file collision risk:** Agent 05 and Agent 08 edit disjoint file sets. Agent 05 owns `config.py`, `engine.py`, `game_commands.py`, `actions.py`, `bounty.py`, `difficulty.py`. Agent 08 owns `hud.py`, `command_bar.py`, `keyboard.py`, `mouse.py`, `pygame_renderer.py`. No overlap.

## Definition of Done

- [ ] All QA gates pass (`python tools/qa_smoke.py --quick`)
- [ ] Normal difficulty multipliers are 1.15× HP / 1.2× damage (not 1.0 anymore)
- [ ] Initial wave is 16 goblins; mean hero deaths on Normal are 1.5–3.5 across 10 seeds
- [ ] Go-To Flag placement works with fog (VISIBLE only) + building proximity (10 tiles) validation
- [ ] Go-To Flag placement failure shows big center-screen error (impossible to miss)
- [ ] Go-To Flag renders in distinct color (green/cyan) from bounties (gold)
- [ ] Heroes within ~10 tiles strongly pursue goto flags; beyond 20 tiles they completely ignore them
- [ ] Heroes in combat, retreating, or shopping never pursue goto flags
- [ ] Regular bounty behavior is completely unchanged
- [ ] Jaimie has playtested and approved
