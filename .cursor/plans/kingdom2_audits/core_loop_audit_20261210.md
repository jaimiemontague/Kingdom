# Core-Loop Audit — what is missing or reverted vs. the Majesty vision (wk170f) — 2026-12-10

Read-only audit of committed HEAD `62a1b0f8`.

- **Runtime state:** all probes started before 03:41 local ran on a runtime tree (`game/ ai/ config.py main.py`) identical to HEAD, confirmed by `git status` and file mtimes.
- **Parallel edits:** other lanes began editing `config.py`, `lair.py`, `ai/` and other files after that point.
- **Later probes:** the underground probes therefore ran from a read-only `git archive 62a1b0f8` export, `PROBE_REPO`. That export reproduces the earlier clean run byte-for-byte at minute 1. Method per item: (a) what SHOULD happen (git history, plans, Majesty genre default), (b) what DOES happen (code read + headless subprocess probes driving the REAL player facades — `try_hire_hero`, `place_building` → peasant construction, Blacksmith research, Playtest Lab sovereign scripts), (c) classification with evidence. Probe artefacts: `tmp/wk170f/` (probe script `tmp/wk170f/probe_core.py`, per-minute JSON rows; Lab timelines + `report.md`). Probes are SIM_SEED-pinned subprocesses, `LLM_PROVIDER=mock`, no API keys, BasicAI without LLM — i.e. the deterministic fallback brain, which is also what a key-less live build runs.

Excluded by brief (parallel lanes, not re-audited): lair streaming/raids, hero lair-hunting/banding, ranger POI oscillation, villager/tax-collector walk-in-place, guard patrols, coastline, fire VFX, black-square damage VFX, Warriors Guild prefab.

## Executive summary

1. **The Majesty "build-up" phase no longer exists.** At default NORMAL the kingdom is razed in minutes: 4/4 probe seeds lost the castle (0:58, 1:24, 6:46, 12:25) despite 8 front-loaded hires. The starting Ranger Guild fell in minute 1, and every guild, the market and the guardhouse were gone by min 6–7. Even on EASY with the 0:30 warband disabled, one of two seeds lost every guild, the marketplace and the guardhouse by min 20 (34 buildings destroyed). This is a pacing reversion from v1.6.0 (first threat at 2:00, 3–8-enemy trickles) driven by wk137→wk160 escalation, and it masks almost every other system.
2. **The build roster shrank by 8 Majesty staples** (Library, Wizard Tower, Ballista Tower, Fairgrounds, Royal Gardens, Gnome Hovel, Elven Bungalow, Dwarven Settlement). They were placeable and functional for ~4 months, pulled from the menu in WK34 "to return in a future sprint", then deleted in wk114 on the incorrect premise that they were "never placeable".
3. **Temples are cleric-guild shells.** No healing service, no resurrection, no blessings; 6 of the 7 deity temples were never placeable. In practice the probe temples were razed within 1–2 min of completion anyway.
4. **Heroes vanish into caves and mines for good.** Underground rendering and enemy spawning were switched off in WK57, but heroes still descend. Measured on clean HEAD: 3 descents and 0 returns across 25-min runs. On one seed that removed 2 of 11 heroes from play, alive and invisible.
5. **What does work:** tax collection to the castle, peasant-crewed construction, hero shopping (potions, blacksmith gear, loot selling), food stands, bounties, quests and chains (once the opening is survived), castle tiers, and the Call to Arms decree. Gold, however, piles up (6.8k by min 20 on EASY) because the economy has too few sinks.
6. **The Sovereign verb set is thin.** There is one decree, no spells, and no attack bounty on monsters, bosses or POIs. The Inn's revenue never reaches the treasury, and a single tax collector is hard-wired (the tier caps for more are dormant).

## Ranked register (by player-facing impact on the Majesty fantasy)

Fix size: S ≤ 1 focused round · M = one sprint lane · L = multi-lane or Sovereign decision. Lanes follow the AGENTS.md ownership map.

### 1. Opening lethality / town-razing — the build-up phase is gone
- **Classification:** REVERTED (pacing; tuned up stepwise since v1.6.0)
- **Player impact:** A Majesty session should open with a quiet build-up window. Here the 0:30 Goblin Warband plus the 2:00 table waves kill most of the starting roster. Peripheral buildings are razed within minutes and the castle often falls before the player has made a single economy decision. Every other system (shopping, research, inn, temples, quests) becomes unobservable in practice.
- **Evidence:**
  - **NORMAL, live defaults** (`tmp/wk170f/live_default_s{3,23,41}*.json`, `lab_qf_s11/timeline.jsonl`):
    - Castle lost at 12.42 / 6.76 / 1.40 min, and at 0.98 min in the Lab `quest_focused` script on seed 11 (8 hero deaths).
    - Seed 41: all 8 heroes dead before 1:00.
    - Seeds 3 and 23: the starting Ranger Guild was destroyed inside the first minute.
    - Seed 3: the Warrior Guild was gone by min 4, and by min 7 only the castle, one house and one food stand remained. Hires at min 6, 8, 10 and 12 failed with 777–1,166 g in the bank because no guild was left.
    - Seed 23: by min 6 only the castle, a farm and a house remained.
  - **EASY, warband deferred** (`KINGDOM_INITIAL_WAVE_SEC=100000`; `calm_easy_s23_20m.json`): 34 `building_destroyed` events. At min 20 only the castle, 3 houses and 3 farms remain.
  - **Blacksmith survival:** the Blacksmith placed at minute 1 was destroyed before 7:00 in all 4 runs where research was attempted (`research … why: no_blacksmith`).
  - **History:**
    - v1.6.0: first wave at 2:00 (`6ea09b02` wk61; `config.py:63`; `CHANGELOG.md:51`).
    - wk137 design, committed in `23b4b8bd` (the wk138 save state): 0:30 warband, 11 goblins plus Warchief (`config.py:70-108`).
    - wk149 `05218fef`: monster damage ×1.4 (`config.py:284-285`).
    - wk160 `12079814`: elites, clustered columns and HP ramp.
  - **Prior evidence:**
    - The wk169 46-seed sweep finds ~48% of seeds lost before minute 2, and the passive baseline loses 10/10 seeds in under 3 min (`3b1acdb9`).
    - The wk159 probe finds peripheral posts and markets "razed within ~1-5 min of construction" (`.cursor/plans/evidence/wk159_economy_probe/probe_findings.md`).
- **Fix size / lane:** L — this is the open Sovereign decision (findings ledger #7). It **overlaps the in-flight lair-raid lane**, but the warband, wave table and trickle are separate levers that lane may not own. Agent 05, with a Sovereign sign-off. Suggested direction: restore a ≥2-min grace window at NORMAL, or make building HP/repair keep pace with the threat.

  **Caution:** the uncommitted wk170a "Lair War Parties" work now in the tree (`config.py` `LAIR_RAID_*`, a stream starting at 900 s) adds pressure on top of this. Re-measure town survival after it lands.

### 2. Eight Majesty buildings removed (Library, Wizard Tower, Ballista Tower, Fairgrounds, Royal Gardens, Gnome Hovel, Elven Bungalow, Dwarven Settlement)
- **Classification:** REMOVED
- **Player impact:** The build menu dropped from roughly 18 placeable types to 11. The lost buildings covered the genre's defensive towers (Ballista, Wizard Tower), research (Library), the hero XP and income hub (Fairgrounds), the attack/defense aura (Royal Gardens), faster building (Gnome Hovel) and racial dwellings. Mid- and late-game has almost nothing left to build or research.
- **Evidence:**
  - Added in `7c707988` (2025-12-15) with hotkeys. They were placeable at `43c3926c~1:game/input_handler.py:241-259`.
  - Pulled from the menu in `43c3926c` (WK34, 2026-04-26): costs zeroed and marked "WK34 REMOVED — will return in future sprint".
  - Deleted in `2c3091a9` (wk114). Its rationale says they were "never placeable", which the history above contradicts.
  - What each did before WK34:
    - Ballista: 15 dmg / 2 s.
    - Wizard Tower: AoE 25 dmg / 5 s.
    - Fairgrounds: +50 g / 60 s and +10 XP aura.
    - Library: Advanced Healing / Fire Magic / Defensive Spells research.
    - Royal Gardens: +5 attack / +3 defense aura.
    - Gnome Hovel: 1.5× building speed.
  - Orphaned research keys remain at `game/entities/buildings/base.py:37-40`.
  - `CHANGELOG.md:471,490` still advertise Library research.
- **Fix size / lane:** L overall (M per building: sim function from Agent 05, prefab from Agent 15, UI catalog from Agent 08, renderer from Agent 09). Re-adding them reverses a Sovereign-authorized purge, so it needs Jaimie's go-ahead. The case: the purge premise was inaccurate.

### 3. Heroes vanish into caves and mines (underground half-disabled)
- **Classification:** NEUTERED — confirmed by probe (WK57 disabled rendering and enemies; wk65 and WK80 deleted the remains; descent still live)
- **Player impact:** A hero who walks into a cave or mine POI moves to layer −1. That layer is not rendered and has no enemies. The retreat condition is HP < 30% or every chamber cleared, and `is_cleared` is never set, so the hero stays underground indefinitely. The player sees a roster member disappear while the hero still holds a guild slot, and the `U` key (see #11) shows an empty layer.
- **Evidence:**
  - Code path:
    - `game/systems/poi_interaction.py:488-555` handles the descent and emits `hero_entered_underground` at `:551`.
    - `game/entities/hero.py:284-296` is `begin_descent`.
    - `game/underground.py:149-182` holds the retreat rule; `is_cleared` defaults to False at `:28` and nothing ever sets it.
    - The sim calls the retreat check at `game/sim_engine.py:2017-2022`.
  - History: `235c4ff8` (WK57), then `a469841f` (wk65), then `348a6e64` (WK80).
  - **Probe — CONFIRMED** (clean HEAD export, EASY, warband deferred, 25 sim-min; `tmp/wk170f/head_calm_easy_s{11,23,37}_underground.json`, `layer_log`): 3 descents, **0 ascents**.
    - Seed 23: Freya went underground at 11:20 at full HP and was still on layer −1 at 25:00.
    - Seed 37: Freya went down at 8:50 and Theron at 13:38. Both were still underground at 25:00, at full HP, alive and IDLE/MOVING.
    - That is 2 of 11 living heroes on seed 37 permanently out of play and invisible.
- **Fix size / lane:** S to stop the bleed: gate descent off, or force an ascent after a timeout. M to restore dungeons properly. Agent 05 (poi_interaction / underground), with Agent 09 for the camera.

### 4. Temples are cleric-guild shells — no healing service, resurrection, or deity temples
- **Classification:** PARTIAL (Temple) / STUB (6 deity temples never placeable)
- **Player impact:** In Majesty the temple is the heart of hero survival: healing, resurrection and a deity identity. Here the Temple only hires Clerics, and resting there heals at the plain guild rate. Wounded heroes retreat to the castle or marketplace, never the temple. Dead heroes are simply gone.
- **Evidence:**
  - `game/entities/buildings/temples.py:10-71`: every temple is `HiringBuilding`. The deity classes carry docstrings promising Healers, Monks, Cultists, Priestesses, Barbarians, Solarii and Adepts.
  - `game/content/buildings.py:155-162`: deity temples have no hotkey and are not placeable. Per history, only Temple of Agrela was ever placeable, until WK34 replaced it with the generic Temple.
  - `game/ui/building_renderers/temple_panel.py`: "reuses guild presentation".
  - Retreat targets only `castle`/`marketplace` (`ai/behaviors/defense.py:451-465`, `ai/behaviors/recovery.py:36-41`). The temple is in the daily-life safe-rest candidate list (`ai/behaviors/daily_life.py:2044-2056`), but nothing makes it preferred.
  - No resurrect/revive code anywhere (`git grep -i resurrect` returns nothing).
  - Probe: there were **0** temple entries across six runs (`enters_by_type`). That number is weak evidence, though: every probe temple was razed within 1–2 min of completion (it was present only in the min 3–4 samples), which is itself #1. The finding rests on the code read above.
- **Fix size / lane:** M (Agent 05): a temple heal-in-place service, temple as a retreat/rest target with a faster rate, and a paid resurrection. L if the deity temples come back.

### 5. Economy sinks are thin — gold piles up with nothing to buy
- **Classification:** PARTIAL (faucets work; sinks were lost with #2 and never added for #6)
- **Player impact:** Once a kingdom survives, the treasury balloons and the player runs out of meaningful decisions, the opposite of Majesty's constant spend pressure on buildings, upgrades, spells and bounties.
- **Evidence:**
  - `calm_easy_s3_20m.json` / `calm_easy_s23_20m.json`: treasury 6,756 / 6,884 g at min 20, still climbing about 550 g/min. Tax delivered 5,858 / 6,456 g. Late-game sinks are limited to hires (capped at 8 per guild), the one decree, castle tiers (two upgrades, then done) and bounties.
  - Lab `report.md` (`lab_qf_s3_nowarband`): the "affordable but unused" verb column fills from min 10 onward.
  - wk159 measured faucets: about 227 g/min (`probe_findings.md`).
- **Fix size / lane:** M. Agent 05 for content: towers, research, temple services, more decrees. Agent 08 for the panels.

### 6. Sovereign verbs: one decree, no spells, no attack bounty on monsters/bosses/POIs
- **Classification:** MISSING (spells were never built; the attack-monster bounty is missing; `hunt_enemy_type` is a STUB)
- **Player impact:** Majesty's indirect control rests on flags placed on any monster or structure plus castle and temple spells. Here a bounty can only target unexplored ground, a discovered lair, or your own threatened building. A roaming boss, dragon or elite cannot be flagged.
- **Evidence:**
  - Bounty targeting: `game/engine_facades/actions.py:310-330` lists the three kinds.
  - `hunt_enemy_type` exists only as an enum (`game/types.py:28`), with bounty logic (`game/systems/bounty.py:208`) and an icon. No player action creates one (history: `106223fb`).
  - `game/content/decrees.py`: `DECREES` holds only `call_to_arms`.
  - No spell system in any commit (`git log -S'cast_spell'` returns nothing).
  - `decree_slots` (2 at tier 3) has no consumer (`base.py:87-107`).
- **Fix size / lane:** M per verb. Agent 05/03 for sim commands, Agent 08 for UI.

### 7. Hero identity thinned — 5 classes, lost class mechanics, duplicate names
- **Classification:** REMOVED (10 temple and dwelling classes; rogue backstab and wizard mana) / PARTIAL (names)
- **Player impact:** The roster reads samey. There are 5 classes, and `H` with no guild selected always hires from the first guild with capacity, i.e. warriors (`game/engine_facades/actions.py:142-156`). Names repeat constantly: among 15 hires in one 18-min Lab run there were three "Elara" (all alive together), three "Nova", two "Aldric" and two "Theron". That undermines the story beats, quest journal and chat that Kingdom II invested in.
- **Evidence:**
  - Extra classes added in `7c707988` and silently dropped in `e8e6d389` (v1.1).
  - Rogue backstab and wizard mana/"spellburst" added in `11be0db2`, removed in `e8e6d389`. The watch card keeps a "placeholder mana row".
  - `ROGUE_LAIR_GOLD_THRESHOLD` (`config.py:345`) has been defined since v1.1 with zero consumers.
  - Names: a 16-name pool drawn with replacement (`game/entities/hero.py:38-40,83`); seen in `tmp/wk170f/lab_qf_s3_nowarband/report.md` "Heroes" table.
- **Fix size / lane:**
  - Names: S, but the draw happens at hire, so check the WK67 digest; Agent 05.
  - Class mechanics: M; Agent 05/06.

### 8. Inn — rest and drinks work, but its revenue never reaches the kingdom; no recruiting
- **Classification:** PARTIAL
- **Player impact:** Hero gold spent at the inn (entry fee, loiter fee, drinks) disappears instead of being taxed like every other hero purchase. The inn is a pure hero gold sink with no kingdom upside, and in practice it is razed early (#1).
- **Evidence:**
  - `game/entities/buildings/economic.py:221-257`: the Inn is not a `TaxStashMixin`.
  - `config.py:487-493`: `inn` is listed in `NON_TAX_STASH_BUILDING_TYPES`.
  - `drink_income_gold` is read only by UI/DTO (`git grep drink_income_gold`).
  - Probe (`calm_easy_s3_20m.json`): 14 inn entries, `inn_drink_income` 51 g at min 5, then the inn was destroyed.
- **Fix size / lane:** S (Agent 05). Route the 25% stance tax on inn spend into a stash the collector visits.

### 9. Single, invulnerable tax collector; tier caps for more are dormant
- **Classification:** STUB (dormant cap)
- **Player impact:** Castle tiers advertise 2 and 3 collectors, but there is always exactly one. In a wide kingdom the stashes back up: 394–751 g carried in a single trip in the calm runs. The collector also cannot be attacked, which removes the genre's "protect the tax man" tension.
- **Evidence:**
  - `game/sim_engine.py:569` creates one `TaxCollector`.
  - `max_tax_collectors` is set at `game/sim_engine.py:1446`, but `base.py:83` marks it "dormant". No `tax_collectors` list exists in the sim.
  - `enemy.update(...)` is never passed the collector (`game/sim_engine.py:2069`).
  - Probe: collector `carried` values in the `calm_easy_*` rows.
- **Fix size / lane:** M (Agent 05; Agent 03 for the multi-collector sim list).

### 10. Repairs are too slow to matter; both peasants work the same site
- **Classification:** PARTIAL
- **Player impact:** Damaged buildings stay damaged for 10–15 min (Ranger Guild at 186/200 from min 10 to 20; a house at 152/180 from min 5 to 20). Destruction outpaces recovery and feeds #1. Peasants build fast but repair at a tenth of build speed, and the two regular peasants always pick the same lowest-%HP target.
- **Evidence:**
  - Rates: build 0.10 × max_hp/s, repair 0.01 × max_hp/s (`game/entities/peasant.py:318-324`).
  - Target choice: deterministic lowest-%HP pick per peasant (`peasant.py:203-213`).
  - Regular peasant cap: 2 at tier 1 (`base.py:82`).
  - Probe `calm_easy_s23_repair.json`: 988 repair HP in 12 min, about 1.4 HP/s kingdom-wide. Both peasants share a target in every sample.
- **Fix size / lane:** S (Agent 05): split targets and raise the repair rate or peasant cap.

### 11. `U` (Guardhouse hotkey) is hijacked in the default 3D view
- **Classification:** NEUTERED (`235c4ff8`, WK57)
- **Player impact:** In the default Ursina renderer, pressing `U` to build a Guardhouse instead flips the camera to the empty, unrendered underground layer.
- **Evidence:**
  - `game/graphics/ursina_app_input.py:283-285` intercepts the key before the engine sees it.
  - The help text concedes "U Guardhouse (2D view only)" (`game/ui/hud.py:786`, `game/ui/pause_menu.py:148`).
  - The Guardhouse hotkey is defined at `game/content/buildings.py:166`.
- **Fix size / lane:** S (Agent 09/03). Move the underground camera to another key, or drop it while underground is disabled.

### 12. No day/night (nor weather/seasons) — D12 "off by default" refers to code that does not exist
- **Classification:** MISSING (never implemented in any commit)
- **Player impact:** The world has no time-of-day rhythm, which is ambient life Majesty players expect. Anyone reading D12 ("time-of-day off by default") would reasonably assume the feature is built and merely switched off. It is not built.
- **Evidence:**
  - `git grep -i 'time_of_day|day_night|night_cycle'` returns nothing at HEAD and in history (archaeology pass).
  - D12 is recorded in `.cursor/plans/kingdom2_expansion.plan.md:24`.
- **Fix size / lane:** M–L (Agent 09 render; Agent 05 only if it should affect gameplay).

### 13. Potion research neutered
- **Classification:** NEUTERED (by design)
- **Player impact:** Minor. The Marketplace "research potions" path is unreachable because potions start researched, so one Majesty-style research beat is gone.
- **Evidence:** `game/entities/buildings/economic.py:37` sets `potions_researched = True`, changed in wk61 `6ea09b02`; `start_research_potions` at `:56` is now dead.
- **Fix size / lane:** S (Agent 05). Either delete the path or restore it as a cheap first research.

### 14. Dead stubs advertising features: Palace and palace guards, `decree_slots`, "Upgrades Sold", rogue lair-greed
- **Classification:** STUB
- **Player impact:** Low. These are confusing UI and config for a reader or playtester, e.g. the Blacksmith panel always shows "Upgrades Sold: 0".
- **Evidence:**
  - `Palace`, never placeable in any commit: `game/entities/buildings/special.py:24-71`; the palace branch at `game/sim_engine.py:2501`.
  - `upgrades_sold` is never incremented (`economic.py:109`, shown at `economic_panel.py:146`).
  - `decree_slots` has no consumer.
  - `ROGUE_LAIR_GOLD_THRESHOLD` is unused.
- **Fix size / lane:** S cleanup (Agent 05/08).

### 15. Starter lair bounty expires unclaimed (note for the excluded lair-hunting lane)
- **Classification:** PARTIAL (excluded lane — recorded, not investigated)
- **Player impact:** The 1:30 auto "Clear the lair (+$90)" nudge teaches the player that bounties don't work.
- **Evidence:** In both 20-min calm runs, `bounty_placed: 1 → bounty_expired: 1` (`calm_easy_s{3,23}_20m.json` `tx_types`/`events`). The nudge is in `game/sim/early_pacing.py:39-60`.
- **Fix size / lane:** Hand to the lair-hunting lane.

### 16. Heroes die carrying potions (low confidence)
- **Classification:** PARTIAL (needs investigation)
- **Player impact:** Some deaths look avoidable. It weakens "spending matters".
- **Evidence:**
  - `calm_easy_s23_repair.json` `deaths`: 2 of 4 heroes died holding 2 potions each, at level 3.
  - Probe-wide, 20–24 potions were bought per 20-min calm run but only 2 consumed.
  - Combat potion use requires the `FIGHTING` state below 60% HP (`ai/behaviors/combat.py:30-32`). Deaths while MOVING or in the self-defense reflex may bypass it. **Not confirmed — needs a per-tick trace.**
- **Fix size / lane:** S investigation (Agent 06).

## Flags table — every default-OFF gate (or hard-disabled path) hiding a feature

| Gate | Default | What it hides | Where | Note |
|---|---|---|---|---|
| Underground render + underground enemies | hard-disabled (no flag) | dungeon layer visuals and combat | `235c4ff8`, `a469841f`, `348a6e64` | descent still live → #3 |
| Potion research | hard-coded `potions_researched=True` | Marketplace research beat | `economic.py:37` | #13 |
| Extra tax collectors | dormant cap (`max_tax_collectors` unused) | 2nd/3rd collector at tier 2/3 | `base.py:83`, `sim_engine.py:569` | #9 |
| Deity temples ×6 | `placeable=False`, no hotkey | Agrela…Lunord temples + their classes | `game/content/buildings.py:156-162` | never placeable |
| Palace | never in catalog | palace upgrade + palace guards | `special.py:24`, `sim_engine.py:2501` | superseded by castle tiers |
| `hunt_enemy_type` bounty | no creation path | hunt-a-monster-type bounty | `game/types.py:28`, `bounty.py:208` | #6 |
| Interior ambient audio | caller removed (`da6ca3ef`, WK52 R13) | per-building interior loops | `game/audio/ambient.py:13-29,108-129` | tracks never shipped either |
| `KINGDOM_UNIT_SHADOWS` | `0` | instanced unit blob shadows | `instanced_unit_renderer.py:169-176` | off since mythos R4 `41651abe` |
| `KINGDOM_URSINA_DIRECTIONAL_SHADOWS` | off (`URSINA_DIRECTIONAL_SHADOWS=False`) | directional sun shadows | `config.py:350-355` | perf (WK31) |
| `KINGDOM_SHOW_FULL_HEALTH_BARS` | `0` | HP bars on full-HP units | D1 decision | intended |
| `KINGDOM_VSYNC` | unset (= off) | vsync | `ursina_app.py:75` | D11 |
| `KINGDOM_FAST_DT_SCALING` | `0` | Mythos S5 fast-dt experiment | `engine_facades/lifecycle.py:40` | perf experiment, not a feature |
| `KINGDOM_SHOW_PERF` | `0` | perf panel (F2 toggles) | `94154c20` | dev |
| `KINGDOM_DEV_MODE` | `0` | free heroes / infinite gold | `config.py:577` | dev |
| `KINGDOM_URSINA_GEOMIPTERRAIN` | off | GeoMip LOD | memory: rejected | never re-enable |
| `KINGDOM_DEBUG_TAX_OVERLAY`, `KINGDOM_DEBUG_SHOW_ALL_POIS`, `KINGDOM_URSINA_REVEAL_ON_START`, `KINGDOM_URSINA_GRID_DEBUG` | off | debug views | various | dev |
| `LLM_PROVIDER` | `openai` | live LLM heroes require `OPENAI_API_KEY`; without it heroes run the mock/fallback brain | `config.py:498`, `main.py:64-74` | verify Jaimie's `.env` |
| Time-of-day (D12), contact shadows (D5), chimney smoke/window glow (W6 deferral) | "off" by decision | — | — | **no code exists** for any of these; they are not hidden, they are unbuilt |

Default-ON gates the owner may assume are off (verified ON): `KINGDOM_ROYAL_DECREES=1`, `KINGDOM_COMBAT_NUMBERS=1`, `KINGDOM_COMBAT_VFX=1`, all `KINGDOM_ENV_*` (lighting/sky/fog/splat/roads/water/zone scatter/prefab variants) `=1`, `KINGDOM_URSINA_INSTANCING=1`, `KINGDOM_URSINA_INSTANCED_TREES=1`, `KINGDOM_SPAWN_STAGGER=1`, `KINGDOM_AI_THREAT_MEMO=1`, `KINGDOM_LAZY_HERO_PROFILES=1`, `KINGDOM_ASTAR_TILE_GOALS=1`; the Call to Arms decree is default-on since wk159.

## Music (side note — Jaimie's cut-off "I don't know if the music is supposed to be…")

There is no music system. The "Music" slider in the pause menu (`game/ui/pause_menu.py:87,233-250`) controls `_music_volume`, which only scales the one outdoor ambient bed. That bed is `assets/audio/ambient/ambient_loop.ogg`, a 69.8-second CC0 Freesound recording ("Blinking Forest Acoustic", `assets/ATTRIBUTION.md:276-285`). It starts on game start and new session at base gain 0.4 (`game/engine.py:373,686`) and loops forever (`channel.play(sound, loops=-1)`, `game/audio/ambient.py`).

The effective default level is quiet: 0.4 × master 0.8 × music 1.0 = 0.32. Stingers duck it further. The same 70-second clip repeats about 50 times an hour.

Per-building interior loops are mapped (`ambient.py:13-29`), but the only caller (`start_interior_ambient`) was removed in WK52 R13 (`da6ca3ef`), and none of those track files exist. No music track has ever been in the repo (no `*music*`/`*.mp3` in any commit). So if it sounded like a short ambient clip on repeat rather than a score, that is the expected current state. No fix proposed (Agent 14 lane).

## Verified working (probe or code + history)

- **Tax loop end-to-end:**
  - Hero 25% tax and shop sales tax go into building stashes; the collector collects them and deposits at the castle (`tax_delivered` 40–52 per 20 min; 5.9–6.5k g collected on calm runs).
  - Neutral house/farm/food-stand passive tax feeds the same loop.
  - Marketplace passive stash and Trading Post direct income work, with the wk159 diminishing ladder.
- **Construction:**
  - Crewed by peasants, not instant: placed → construction started in about 1–7 s → built in about 8–14 s (`placed[]` records).
  - Builder peasants auto-place and build houses, farms and food stands scaled to hero count.
- **Hero spending:**
  - Potions bought at the marketplace (20–24 per 20 min).
  - Blacksmith gear bought (Iron Sword, Leather and Plate Armor, staffs, bows).
  - Backpack loot sold at shops (`hero_sold_items`).
  - Food-stand meals (`hero_ate` 92–170 per 20 min).
  - Inn rest and drinks.
  - Blacksmith weapon/armor research wired to the panel.
- **Hero earnings:**
  - Kill gold split among participants and XP (`combat.py:255-286`).
  - Level-ups grant +20 max HP, a full heal, and +2 attack / +1 defense per level.
  - Bounty claims and quest payouts (Lab: 2 quests and 3 chains completed in `lab_qf_s3_nowarband`).
  - Lair stash payout.
- **Guild hiring** (warrior/ranger/rogue/wizard/temple→cleric), 8-per-guild cap with slot freed on death, leveling toasts and audio, memorial card.
- **Guardhouse** guards and two-arrow volleys; castle-tier honor guards at tier 2/3; castle upgrade; tax stance; Call to Arms decree.
- **Herald's Post** quest giver, the four simple quest types and story chains (once the opening is survived), quest journal.
- **Retreat logic** is present: the fallback `low_health_in_combat` → `retreat`, potion use in retreat and in combat (`ai/prompt_templates.py:100-118`, `ai/behaviors/recovery.py`). It was not directly observed in per-minute samples.
- **Music/ambient bed** plays and loops by default (see above).

## Could not determine with confidence (explicitly NOT asserted)

- **Retreat-and-return-healed in live play.** The code path exists, but per-minute samples never caught a `RETREATING` hero. A per-tick trace is needed before claiming either way.
- **Why heroes die holding potions (#16).** Only 2 such deaths were observed. The bypass-via-non-FIGHTING-state theory is unverified.
- **Temple and inn usage under survivable conditions.** Every probe temple was razed within 1–2 min and inns within 2–7 min, so visit frequency could not be measured.
- **Which spawn source does the town-razing in #1** (warband vs. table waves vs. trickle vs. lairs). The probes did not tag enemy origin. wk169 attributes the first two minutes to the warband; later attribution is unmeasured here.
- **Jaimie's live session.** These probes use the deterministic fallback brain. If his `.env` supplies a real LLM key, hero decision-making differs, though building functions and economy plumbing do not.
- **How the rejected `hero_class` variants played** (#7) is only reconstructable from code read in `7c707988`. They lived about 3 days (2025-12-15 → 18) and were stat-only.
