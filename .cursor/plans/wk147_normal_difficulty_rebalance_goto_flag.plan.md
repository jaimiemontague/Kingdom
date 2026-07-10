# WK147 â€” Normal Difficulty Rebalance + Go-To Flag

Date: 2026-07-08
Owner: Agent 01 ExecutiveProducer_PM
Status: **In Progress - approved by Jaimie in chat on 2026-07-08**

---

## Goal

Two player-facing outcomes this sprint:

1. **Normal mode is no longer a cakewalk.** The initial goblin raiding party is bigger, monsters hit harder across the board, and the first few minutes of a Normal game feel genuinely threatening.
2. **A new "Go-To Flag"** gives the player a cheap (10 gold) way to nudge nearby heroes toward a specific spot â€” filling the gap between doing nothing and spending 25 gold on a full bounty.

## Approved Sprint Decisions

Jaimie approved proceeding on 2026-07-08. Use these defaults unless a gate proves they need adjustment:

- Normal rebalance: use Option A, raising base stats directly while leaving difficulty multipliers untouched.
- Enemy bump: apply the proposed attack/HP bumps to goblins, wolves, skeletons, and skeleton archers.
- Initial goblin wave: start at 14 goblins, then tune only if the 10-seed matrix falls outside the 1.5-3.0 mean hero-death target.
- Go-To hotkey: use `N`.
- Building proximity: require placement within 5 tiles of a player-owned non-lair building.
- Fog rule: require `Visibility.VISIBLE`; previously seen grey-fog tiles are not valid.
- Expiration: first hero to arrive claims the flag and removes it.
- Combat rule: heroes already in combat should not be pulled away by Go-To Flags.

---

---

## Clarifications & Open Questions for Jaimie

> **IMPORTANT â€” These questions may change the plan. Please answer before approval.**

### Balance Questions

1. **How much harder do you want Normal?** The current Normal multipliers are all `1.0` (no scaling). I have two options:
   - **Option A (Tuning only â€” RECOMMENDED):** Raise base enemy stats in `config.py` (e.g. `GOBLIN_ATTACK 5 â†’ 7`, `GOBLIN_HP 30 â†’ 40`, initial wave `goblin_count 10 â†’ 14`). This makes Normal harder without touching the difficulty multiplier system. Easy/Hard scale from the new baseline.
   - **Option B (Multiplier shift):** Keep base stats the same but change Normal's multipliers to > 1.0 (e.g. `enemy_damage: 1.2`, `enemy_hp: 1.15`). This is cleaner architecturally but means "Normal" is no longer the 1.0 baseline, which could confuse future tuning.
   - I recommend Option A â€” raise the base stats directly. It's simpler, keeps the difficulty system clean, and Easy/Hard automatically inherit the tougher baseline.

2. **Which enemies should hit harder?** Currently:
   - Goblin: 5 ATK, 30 HP
   - Wolf: 4 ATK, 22 HP
   - Skeleton: 7 ATK, 55 HP
   - Skeleton Archer: 4 ATK, 40 HP
   - Should ALL enemies get a bump, or just goblins and wolves (the early-game ones)?

3. **Initial goblin wave size:** Currently 10 goblins at 30s. Want 14? 16? The WK137 tuning notes say 10 was carefully balanced so that with 10 heroes the player wins with ~1 hero death on average. Making the wave bigger will push that toward 2-3 deaths on Normal. Is that the feel you want?

### Go-To Flag Questions

4. **Hotkey:** `B` is taken (Bounty). I propose **`N`** for "Nearby" or **`G`** (currently used for Guardhouse build) for "Go-To". Which do you prefer? Or another key?

5. **"Within a few buildings' distance"** â€” I'm interpreting this as **5 tiles** (~160px) from the nearest player building. Heroes farther than ~15 tiles should have near-zero attraction. Does that feel right?

6. **Should the Go-To Flag expire?** Options:
   - **On arrival (RECOMMENDED):** first hero to reach it claims it and it vanishes (like explore bounties).
   - **Time-based:** disappears after 30 seconds regardless.
   - **Manual cancel:** stays until player right-clicks it.
   - I recommend on arrival (first hero claims it) â€” it's the simplest and matches the "I just want someone to go look at this" use case.

7. **Fog check â€” "no fog of war at all":** I'm reading this as `Visibility.VISIBLE` (tile is currently in a unit/building's line of sight, NOT just previously explored). Previously-explored-but-not-currently-visible tiles (SEEN, the grey fog) would be blocked too. Is that correct, or should SEEN tiles also be allowed?

8. **Should heroes currently in combat ignore the Go-To Flag?** (Bounties don't pull heroes out of active combat â€” same behavior recommended here.)

---

## Scope

### In Scope

- **Feature 1 â€” Normal Difficulty Rebalance:**
  - Raise base enemy stats (ATK, HP) in `config.py`
  - Increase initial goblin wave count in `config.py` (`InitialWaveConfig.goblin_count`)
  - Adjust `spawn_dist_tiles` if needed to keep the wave engagement timing right
  - Consider increasing early-game wave event sizes in the wave table
  - Run the QA 10-seed matrix to confirm the new tuning still passes (win rate > 80%, hero deaths in a reasonable band)

- **Feature 2 â€” Go-To Flag:**
  - New `bounty_type="goto"` on the existing `Bounty` class (reuse, don't reinvent)
  - Placement validation: must be `Visibility.VISIBLE` + within N tiles of a player building
  - **Big, obvious center-screen error message** when placement fails (not just a HUD log line â€” a modal-style overlay that auto-dismisses after 2-3 seconds)
  - Distance-decaying attractiveness: heroes within ~5 tiles are strongly drawn; at ~15 tiles attraction is negligible; across town they ignore it
  - Costs 10 gold (deducted from treasury)
  - Hotkey + command bar button
  - AI behavior: integrate into the hero decision loop as a high-priority-when-nearby option
  - Claims on first hero arrival (proximity claim like explore bounties)
  - World marker/visual for the flag on the map

### Out of Scope

- New enemy types
- New quest content
- Version bump, changelog, git tag
- Difficulty menu UI redesign
- Changes to Hard/Easy multipliers (they inherit the new baseline automatically)
- LLM/AI prompt changes beyond the Go-To Flag attraction logic

---

## Architecture

### Feature 1: Normal Difficulty Rebalance

#### Agent 05 (GameplaySystemsDesigner) â€” PRIMARY

**What to change:**

1. **`config.py`** â€” raise base enemy stats:
   - `GOBLIN_ATTACK`: 5 â†’ **(Jaimie to confirm, suggested 7)**
   - `GOBLIN_HP`: 30 â†’ **(suggested 40)**
   - `WOLF_ATTACK`: 4 â†’ **(suggested 6)**
   - `WOLF_HP`: 22 â†’ **(suggested 30)**
   - `SKELETON_ATTACK`: 7 â†’ **(suggested 9)**
   - `SKELETON_ARCHER_ATTACK`: 4 â†’ **(suggested 6)**
   - `InitialWaveConfig.goblin_count`: 10 â†’ **(suggested 14)**

2. **`game/systems/wave_events.py`** â€” consider bumping early wave compositions:
   - "Goblin Raid" (3.0 min): 8 goblins â†’ **(suggested 12)**
   - "Wolf Pack" (5.5 min): 6 wolves + 4 goblins â†’ **(suggested 8 wolves + 6 goblins)**

3. **`config.py`** â€” `InitialWaveConfig.spawn_dist_tiles`: may need adjustment downward (from 29) if the bigger wave needs to engage sooner. Run the QA sweep to find the sweet spot.

**Files you MAY edit:**
- `config.py` (ONLY the enemy/wave tuning constants listed above â€” do NOT touch version, gold costs, hero stats, or building costs)
- `game/systems/wave_events.py` (ONLY the `_WAVE_TABLE` composition values)

**Files you MUST NOT edit:**
- `game/systems/difficulty.py` (multiplier system stays untouched)
- `game/systems/combat.py`
- `game/entities/hero.py`
- Any UI files
- Any AI files

**Acceptance criteria:**
- QA smoke passes: `python tools/qa_smoke.py --quick` exits 0
- The initial wave QA matrix (if it exists in tests/) still passes with adjusted thresholds
- Hero deaths on Normal with 10 heroes should average **1.5â€“3.0 deaths** per initial wave (up from ~1.0), verified by running:
  ```powershell
  python -c "from tests.test_wk137_initial_wave import run_matrix; run_matrix(hero_count=10, seeds=range(1,11))"
  ```
  (If this test entry point doesn't exist, create a small script in `tests/` that runs 10 seeds headless and reports mean hero deaths. See the WK137 plan for the existing QA probe shape.)

**How to verify your own work:**
1. Run `python tools/qa_smoke.py --quick` â€” must exit 0.
2. Run the initial wave QA matrix across 10 seeds and confirm mean hero deaths are in the [1.5, 3.0] band for `hero_count=10` on Normal difficulty.
3. Sanity-check: run `python main.py --no-llm` for 5 minutes on Normal and confirm the first wave feels threatening â€” at least 1-2 heroes should die.
4. Confirm Easy mode still feels manageable (the 0.7 HP/damage multipliers apply to the new higher base stats).

---

### Feature 2: Go-To Flag

This feature touches **four agent domains**. I'm breaking it into waves to avoid file collisions.

#### Wave 1 (parallel): Agent 05 + Agent 08

##### Agent 05 â€” Go-To Flag Sim Logic

**What to build:**

1. **`config.py`** â€” add new constants:
   ```python
   # WK147: Go-To Flag
   GOTO_FLAG_COST = 10                          # gold cost to place
   GOTO_FLAG_ATTRACT_RADIUS_TILES = 15          # max attraction radius
   GOTO_FLAG_STRONG_RADIUS_TILES = 5            # full-strength attraction radius
   GOTO_FLAG_BUILDING_PROXIMITY_TILES = 5       # must be within this of a player building
   GOTO_FLAG_HOTKEY = "n"                        # or "g" â€” Jaimie to confirm
   ```

2. **Reuse `Bounty` with `bounty_type="goto"`**. This automatically gets proximity claim, UI metrics, cleanup, and the existing bounty rendering pipeline. The Go-To Flag is basically a cheap explore bounty with different attraction math.
   - Add a `reward=10` bounty with `bounty_type="goto"` via `BountySystem.place_bounty()`.

3. **Placement validation in `game/engine_facades/actions.py`** â€” create a new `place_goto_flag(engine)` function (modeled on the existing `place_bounty()` at line 145):
   - Convert mouse position to world coordinates.
   - Convert to grid tile `(gx, gy)`.
   - **Fog check:** Read `engine.sim.world.visibility[gy][gx]`. If it's NOT `Visibility.VISIBLE` (value `2` â€” see `game/world.py` line 32-35), reject with a big error.
   - **Building proximity check:** Iterate `engine.sim.buildings` and check if any player-owned building (not lairs, not neutral â€” check for `building_type` not in lair types and `getattr(b, 'is_lair', False)` is False) is within `GOTO_FLAG_BUILDING_PROXIMITY_TILES` tiles of `(gx, gy)`. Use `int(b.center_x // TILE_SIZE)` and `int(b.center_y // TILE_SIZE)` for building grid positions. If none found, reject with a big error.
   - **Gold check:** `engine.economy.add_bounty(GOTO_FLAG_COST)` â€” if false, show "Not enough gold!" error.
   - On success: `engine.bounty_system.place_bounty(world_x, world_y, GOTO_FLAG_COST, "goto")`.
   - Emit a `GOTO_FLAG_PLACED` event (or reuse `BOUNTY_PLACED`).

4. **The big error message:** When placement fails, instead of (or in addition to) the normal HUD message log, call a new method on the HUD (Agent 08 will build this):
   ```python
   engine.hud.show_center_error("Go-To Flag can only be placed near buildings in visible areas!")
   ```
   This must be a **large, centered, impossible-to-miss** overlay. Agent 08 builds the rendering; Agent 05 just calls the method. If the method doesn't exist yet (Agent 08 hasn't finished), use a fallback:
   ```python
   if hasattr(engine.hud, "show_center_error"):
       engine.hud.show_center_error("Go-To Flag can only be placed near buildings!")
   else:
       engine.hud.add_message("Go-To Flag can only be placed near buildings!", (255, 80, 80))
   ```

5. **Wire into `GameCommands` protocol and `EngineBackedGameCommands`:**
   - Add `place_goto_flag(self) -> None` to the `GameCommands` protocol class (around line 143 where `place_bounty` is defined)
   - Add the implementation in `EngineBackedGameCommands` (around line 407 where `place_bounty` is implemented)

6. **Wire into `game/engine.py`:**
   - Add `place_goto_flag(self)` method (near the existing `place_bounty` method at line 708)

7. **Ensure `BountySystem.check_claims()` handles `bounty_type="goto"`:**
   - Look at `bounty.py` line 228-231. Currently `check_claims` only proximity-claims `bounty_type == "explore"`. You need to **also** allow `bounty_type == "goto"` to be proximity-claimed. Change the check to:
     ```python
     if getattr(bounty, "bounty_type", "explore") not in ("explore", "goto"):
         continue
     ```

**Files you MAY edit:**
- `config.py` (ONLY the new `GOTO_FLAG_*` constants + enemy stat changes from Feature 1)
- `game/engine_facades/actions.py` (add `place_goto_flag` function)
- `game/game_commands.py` (add protocol method + implementation)
- `game/engine.py` (add `place_goto_flag` method)
- `game/systems/bounty.py` (ONLY the `check_claims` type filter to include "goto")
- `game/events.py` (add `GOTO_FLAG_PLACED` to `GameEventType` if needed)

**Files you MUST NOT edit:**
- `game/ui/**` (Agent 08's domain)
- `ai/**` (Agent 06's domain)
- `game/input/**` (Agent 08 wires the hotkey)
- `game/graphics/**`

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- A new test in `tests/test_wk147_goto_flag.py` that:
  - Places a goto flag in a visible tile near a building â†’ succeeds, bounty list has a `bounty_type="goto"` entry with reward=10
  - Places a goto flag in an UNSEEN tile â†’ fails (no bounty created)
  - Places a goto flag far from any building â†’ fails (no bounty created)
  - Places a goto flag with 0 gold â†’ fails
  - A hero within claim radius claims it (reuse existing bounty claim logic)

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` â€” must exit 0
2. `python -m pytest tests/test_wk147_goto_flag.py -v` â€” all tests pass
3. Confirm the placement validation logic is correct by reading `game/world.py` line 32-35 for `Visibility` values and `game/sim/fog.py` for how visibility is set

---

##### Agent 08 (UX_UI_Director) â€” Go-To Flag UI

**What to build:**

1. **Center-screen error overlay** â€” a new method on the HUD (`game/ui/hud.py`):
   ```python
   def show_center_error(self, message: str, duration_ms: int = 2500) -> None:
   ```
   - Renders a **large, bold, semi-transparent dark box** centered on screen with the error text in bright red/orange
   - **This must be impossible to miss** â€” think 36-48pt font, 60-80% screen width, vertically centered
   - Auto-fades after `duration_ms` milliseconds (wall time is acceptable for UI-only overlays)
   - Renders on top of everything else (drawn last in the HUD render pass)
   - The overlay should have a subtle drop shadow or dark backing so it's readable over any background

2. **Command bar button** â€” add a 4th button to `game/ui/command_bar.py` (around line 56 in the `specs` list):
   ```python
   {
       "title": "Go-To",
       "hotkey_chip": "N",  # or "G" â€” match config.GOTO_FLAG_HOTKEY
       "tooltip": "Go-To Flag\nHotkey: N\nCost: $10\nPlace near buildings in visible areas\nNearby heroes will investigate",
       "action": "place_goto_flag",
       "icon": self._icon_goto,  # create a new icon or reuse bounty icon with different tint
   }
   ```

3. **Keyboard hotkey** in `game/input/keyboard.py` (near line 214 where `'b'` is handled):
   ```python
   elif event.key == 'n':  # or 'g' â€” match config
       c.place_goto_flag()
   ```

4. **Mouse action** in `game/input/mouse.py` (near line 185 where `"place_bounty"` is handled):
   ```python
   if action == "place_goto_flag":
       c.place_goto_flag()
   ```

5. **World marker** for the Go-To Flag: The flag should look **visually distinct from bounties**. Since bounties render as gold markers, the Go-To Flag should use a different color â€” suggest **bright green** or **cyan**. Check `game/graphics/pygame_renderer.py` for how bounties are drawn and add a `bounty.bounty_type == "goto"` color branch. Do the same in `game/graphics/ursina_renderer.py` if bounties are rendered there.

**Files you MAY edit:**
- `game/ui/hud.py` (add `show_center_error` method + render integration)
- `game/ui/command_bar.py` (add Go-To button)
- `game/input/keyboard.py` (add hotkey)
- `game/input/mouse.py` (add mouse action handler)
- `game/graphics/pygame_renderer.py` (Go-To Flag visual differentiation â€” ONLY the bounty marker color/shape branch)
- `game/graphics/ursina_renderer.py` (same â€” ONLY the bounty marker visual branch, if bounty markers exist there)

**Files you MUST NOT edit:**
- `config.py` (Agent 05 owns this sprint)
- `game/systems/**` (Agent 05's domain)
- `game/engine.py`, `game/game_commands.py` (Agent 05 wires these)
- `ai/**` (Agent 06's domain)

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- The center-screen error overlay is visually verified via screenshot:
  ```powershell
  python tools/capture_screenshots.py --scenario base_overview --seed 3 --out docs/screenshots/wk147_goto_flag_error --size 1920x1080 --ticks 120
  ```
  (You may need to create or extend a scenario that triggers the error. If the existing scenarios don't cover it, create a minimal `wk147_goto_flag` scenario in `tools/screenshot_scenarios.py` that attempts a goto-flag placement in fog/far from buildings.)
- The Go-To button appears in the command bar alongside Build/Hire/Bounty
- The hotkey works (keyboard.py wiring)
- The Go-To Flag renders in a distinct color from bounties in the game world

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` â€” must exit 0
2. Screenshot the command bar to confirm the 4th button is present:
   ```powershell
   python tools/capture_screenshots.py --scenario base_overview --seed 3 --out docs/screenshots/wk147_agent08_verify --size 1920x1080 --ticks 60
   ```
3. Inspect the output PNG â€” confirm the "Go-To" button is visible in the command bar
4. If you created or modified a scenario to trigger the error overlay, screenshot that too and confirm the error message is large, centered, and readable
5. Record evidence in your agent log: commands run, output paths, what the PNGs show

---

#### Wave 2 (after Wave 1): Agent 06 + Agent 11

##### Agent 06 (AIBehaviorDirector_LLM) â€” Go-To Flag Attraction AI

**What to build:**

The Go-To Flag must integrate into the hero AI decision loop with **distance-decaying attractiveness**. The key design constraint: a hero within ~5 tiles of a Go-To Flag should treat it like easy money and be very likely to walk over. A hero 15+ tiles away should barely notice it. A hero across town should completely ignore it.

1. **Modify `ai/behaviors/bounty_pursuit.py`** â€” in the `score_bounty()` function (starts at line 170):
   - When `bounty.bounty_type == "goto"`:
     - Import the Go-To config constants from `config.py` (`GOTO_FLAG_ATTRACT_RADIUS_TILES`, `GOTO_FLAG_STRONG_RADIUS_TILES`)
     - If `dist_tiles > GOTO_FLAG_ATTRACT_RADIUS_TILES` (15): return a **very low or negative score** (hero ignores it)
     - If `dist_tiles <= GOTO_FLAG_STRONG_RADIUS_TILES` (5): apply a strong multiplier (~3x) to make the flag highly attractive
     - Between 5 and 15 tiles: **linear decay** from strong to negligible
   - Suggested implementation shape (adapt to the existing scoring flow):
     ```python
     if bounty.bounty_type == "goto":
         if dist_tiles > GOTO_FLAG_ATTRACT_RADIUS_TILES:
             return -1.0  # completely ignore
         if dist_tiles <= GOTO_FLAG_STRONG_RADIUS_TILES:
             proximity_mult = 3.0  # strongly attracted
         else:
             # Linear decay from 3.0 at STRONG_RADIUS to 0.1 at ATTRACT_RADIUS
             t = (dist_tiles - GOTO_FLAG_STRONG_RADIUS_TILES) / (GOTO_FLAG_ATTRACT_RADIUS_TILES - GOTO_FLAG_STRONG_RADIUS_TILES)
             proximity_mult = 3.0 - (2.9 * t)
         base = base * proximity_mult
     ```
   - This is pseudocode â€” adapt it to the existing `score_bounty()` flow at line 170-249. The point is: distance matters MUCH more for goto flags than for regular bounties.

2. **Do NOT change how heroes respond to regular bounties.** The Go-To Flag is an additional option, not a replacement.

3. **Heroes in combat should NOT be pulled by Go-To Flags.** This is already handled by the existing bounty pursuit gating (heroes in FIGHTING state don't evaluate bounties â€” see the `_hero_in_combat_state` check in `combat.py`), but verify it.

**Files you MAY edit:**
- `ai/behaviors/bounty_pursuit.py` (modify `score_bounty` to add a goto-flag branch)

**Files you MUST NOT edit:**
- `config.py` (Agent 05 owns)
- `game/systems/**` (Agent 05's domain)
- `game/ui/**` (Agent 08's domain)
- `game/engine.py`, `game/game_commands.py`

**Acceptance criteria:**
- `python tools/qa_smoke.py --quick` exits 0
- A new test or extended test in `tests/` (e.g. `tests/test_wk147_goto_ai.py`) that:
  - Creates a goto-flag bounty 3 tiles from a hero â†’ hero's `score_bounty` returns a high score (> 2.0)
  - Creates a goto-flag bounty 10 tiles from a hero â†’ hero's `score_bounty` returns a moderate score (0.5â€“2.0)
  - Creates a goto-flag bounty 20 tiles from a hero â†’ hero's `score_bounty` returns a very low or negative score (< 0.15, below the pursuit threshold at line 161)
  - Creates a regular explore bounty 20 tiles from a hero â†’ score is positive (proves regular bounties aren't affected by this change)

**How to verify your own work:**
1. `python tools/qa_smoke.py --quick` â€” must exit 0
2. `python -m pytest tests/test_wk147_goto_ai.py -v` â€” all tests pass
3. Manually verify: launch `python main.py --no-llm`, place a goto flag near heroes, watch them walk to it. Place one far away, confirm they ignore it.

---

##### Agent 11 (QA_TestEngineering_Lead) â€” Verification Pass

**What to do:**

1. Run the full QA suite after Agents 05, 06, and 08 have completed:
   ```powershell
   python tools/qa_smoke.py --quick
   ```

2. Run the initial wave QA matrix with the new balance (check `tests/test_wk137_initial_wave.py` for the actual function/test names):
   ```powershell
   python -m pytest tests/test_wk137_initial_wave.py -v
   ```

3. Verify that the goto flag placement validation works:
   ```powershell
   python -m pytest tests/test_wk147_goto_flag.py -v
   python -m pytest tests/test_wk147_goto_ai.py -v
   ```

4. Screenshot the game to confirm visual changes:
   ```powershell
   python tools/capture_screenshots.py --scenario base_overview --seed 3 --out docs/screenshots/wk147_qa_verify --size 1920x1080 --ticks 480
   ```
   Inspect the output PNGs for:
   - Command bar has 4 buttons (Build, Hire, Bounty, Go-To)
   - No visual regressions in the HUD

5. If any gate fails, file a bug in your agent log with: which gate, the error output, and which agent's code likely caused it.

**Files you MAY edit:**
- `tests/test_wk147_*.py` (QA test files only â€” add more tests if needed)
- Your agent log

**Files you MUST NOT edit:**
- Any game code, config, or UI files

---

## Integration Order

```
Wave 1 (parallel):
  â”œâ”€â”€ Agent 05: config tuning + goto flag sim logic + engine wiring + tests
  â””â”€â”€ Agent 08: center error overlay + command bar button + hotkey + visual marker

Wave 2 (after Wave 1, parallel):
  â”œâ”€â”€ Agent 06: AI attraction logic for goto flags + tests
  â””â”€â”€ Agent 11: QA verification pass

Human gate: Jaimie playtests
  - python main.py --no-llm
  - Play Normal difficulty for 5 minutes
  - Confirm initial wave is harder
  - Place Go-To flags near buildings, confirm heroes walk to them
  - Place Go-To flags in fog / far from buildings, confirm big error message
```

## Send List

- **Agent 05** â€” GameplaySystemsDesigner **(HIGH intelligence)** â€” novel balance tuning + new flag mechanic sim logic + test authorship
- **Agent 08** â€” UX_UI_Director **(MEDIUM intelligence)** â€” UI additions following existing command bar + HUD patterns
- **Agent 06** â€” AIBehaviorDirector_LLM **(MEDIUM intelligence)** â€” extending existing `score_bounty` with a new branch
- **Agent 11** â€” QA_TestEngineering_Lead **(LOW intelligence)** â€” running known gates + reporting results

Do NOT send to: 02, 03, 04, 07, 09, 10, 12, 13, 14, 15.

## Risks

1. **Balance overshoot:** If we raise enemy stats too aggressively, Normal may feel like Hard. Mitigation: the QA seed matrix gives us quantitative feedback. We can always pull numbers back.
2. **Go-To Flag + Bounty interaction:** Heroes might prefer goto flags over bounties because they're closer. Mitigation: the distance-decay curve ensures goto flags only matter locally â€” they don't compete with bounties across town.
3. **Center error overlay performance:** A large overlay drawn every frame could cost FPS. Mitigation: only draw when active (flag-gated), use a simple rect+text, no per-frame allocation.
4. **Wave 1 file collision:** Agent 05 and Agent 08 could collide on `config.py`. Mitigation: only Agent 05 edits `config.py` this sprint; Agent 08 reads the constants.

## Definition of Done

- [ ] All QA gates pass (`python tools/qa_smoke.py --quick`)
- [ ] Initial wave hero deaths on Normal average 1.5â€“3.0 across 10 seeds
- [ ] Go-To Flag placement works with validation (fog + building proximity)
- [ ] Go-To Flag placement failure shows big center-screen error
- [ ] Heroes within ~5 tiles strongly pursue goto flags
- [ ] Heroes across town ignore goto flags
- [ ] Regular bounty behavior unchanged
- [ ] Jaimie has playtested and approved
