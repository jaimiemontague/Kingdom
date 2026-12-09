# Entertainment Overhaul Roadmap — Graphics, Smoothness, Clipping & Core Fun

- **Date:** 2026-10-31
- **Status:** IMPLEMENTATION AUTHORIZED — Jaimie requested implementation on 2026-10-31. W0 dispatch, decisions and measured acceptance are tracked in `wk152_entertainment_execution.plan.md`; later waves remain pending their dependency gates.
- **Produced by:** 28-agent read-only codebase audit (Sonnet 5.5 scouts across Graphics / Smoothness / Clipping / Gameplay / Context tracks), synthesized and prioritized by the main session.
- **Evidence base:** `.cursor/plans/entertainment_audit_20261031_scout_findings.md` (full per-area findings: 227 issues, 228 recommendations, every claim cited to file:line or screenshot path). Implementing agents MUST re-verify cited lines before editing — the scouts read code, they did not run it, and items marked "needs live confirmation" are hypotheses to A/B first.
- **Implementation steering (2026-10-31):** prioritize the game and default AI. Jaimie is not currently using an LLM; live provider integration and provider-specific SDK migration wait until one provider/model is chosen. Compare official OpenAI/Google pricing at that stage. This supersedes WD's four-live-provider requirement for the current execution; do not claim those tests or SDK removal completed. W8's lair opening dormancy/ramp was brought forward into W0 after paired survival evidence; see the execution plan.
- **Execution checkpoint:** W0 accepted (2,289 tests, all15 quick-gate stages, asset gate and scoped native/perf proof). W1 accepted (2,470 tests, all15 stages, asset gate, inspected native captures, unchanged WK67 and final matched rawp10 57.8 FPS on / 59.0 off in its declared short combat fixture). W2 accepted at finalR36 (3,122tests, all15quick stages/13profiles, assets0errors/46warnings; reviewed native400, two35-minute physical runs, fixed gameplay cohorts and bounded reuse of45.5rawp10 stress evidence). `wk154_clipping_execution.plan.md` and `evidence/wk154_qa/accepted_w2_validation.json` retain limits, intentional replay rebaseline and source provenance. W3 measurement tooling/accepted-source baseline is next; behavior waits threshold locking. Accepted W0/W1/W2 archives preserve causal baselines; later waves remain pending.
- **Sprint naming:** waves are labeled wk152…wk162 provisionally. Actual WK numbers are assigned at dispatch per the save-state convention.

---

## 1. Thesis — where the fun is leaking

The sim underneath this game is deep (motive-scored hero AI, quest chains, boss phases, typed bounties, economy with physical tax collection). The entertainment is leaking out through three translation gaps, all independently confirmed by multiple scouts:

1. **The renderer doesn't tell the player what the sim is doing.** In the shipped Ursina path: enemies vanish the tick they die (the exported `dead` clips are unreachable), there is no hit flash, no damage numbers, no kill puffs, no boss telegraph, no hero-death message, no quest lifecycle toasts, and the entire VFXSystem (hit sparks, telegraphs, debris) renders only in the dead pygame path — while still burning CPU simulating particles nobody draws. Combat at 80 monsters reads as "sprites sliding while bars shrink."
2. **The world reads as a debug scene.** Terrain computes normals and then ignores them (unlit), Panda fog is configured but no shader consumes it (hard charcoal cut against a flat void), the ground is one nearest-filtered 2-tile texture with no mips (zoom-out shimmer), trees render cyan instead of green, the map floats on a `#2f3036` background with no sky/horizon, and all five monster lairs share one 2-piece crypt prefab.
3. **Several of the player's few levers are literally broken.** The wk146 Story Chain launcher assigns `hero_id=None` and the chain silently fails on tick 1; Hire aborts with a false "Guild is full!"; typed Attack/Defend bounties are fully built in the sim but unplaceable; edge-scroll and Space-recenter don't move the 3D camera; `CASTLE_DESTROYED` is a toast that re-emits every tick; the ambient audio bed is muted by a 0.0 default and UI click sounds were never wired despite the files existing.

The highest entertainment-per-effort is therefore **not new content**: it is (a) fixing the broken levers, (b) piping the sim's existing drama into the 3D renderer, (c) making the world look lit and placed, and (d) ending clipping. New mechanics (decrees, arcs, pacing) come after, on a foundation the player can actually see.

---

## 2. Non-negotiables (every round inherits these)

- **Determinism boundary:** no wall-clock / global RNG in sim code. Render-side wall-clock is fine; sim-side time is `timebase` sim-ms only.
- **WK67 replay:** the historical expected hash is b73961… (300 ticks, Aldous/Brina/Cora; an enemy first appears on update300). **Jaimie explicitly authorized full building corner-cutting correction and a replay-baseline update after validation.** R20 proved the old trace crosses a warrior-guild corner at646ms. Preserve that old trace/hash, validate real route/task outcomes and repeatability in fresh processes, then let QA record the new expected value after final source freeze. This is a scoped intentional behavior change, not permission to conceal unrelated regressions or introduce wall-clock/global-RNG behavior. Do not add seed/ID/timer exceptions to preserve the known bad step.
- **Perf guardrails** (`.cursor/rules/11-fps-performance-guardrails.mdc`): accepted baseline 44–49 FPS, instancing ON, vsync off; the stress case is FAST (2x) + zoomed out + ~80-monster swarm. Perf claims use `tools/mythos_fps_soak.py` / `tools/mythos_tick_bench.py` + `KINGDOM_FPS_SLOWLOG`.
- **Never** cut tree density / grass stride. **Never** re-propose GeoMipTerrain. **Never** gate AI on `Building.is_damaged` (use `is_under_attack` / `building_threatened()`).
- **Ursina visuals cannot be verified headless.** Each visual round ships with headless gates (parity tests, digests, seams) + env-knob A/B capture presets; live captures run via `tools/run_ursina_capture_once.py` on the GPU box (main session / Jaimie), per the established deferred-screenshot exception. HUD/pygame-path UI still uses `tools/capture_screenshots.py` + inspect-and-iterate.
- **Multi-seed soaks are subprocess-only** with `SIM_SEED` set before config import.
- Standard gates before "done": `python tools/qa_smoke.py --quick` (+ `python tools/validate_assets.py --report` when assets/manifests change) + agent log entry + orchestrator receipt. **Sub-agents do not commit.**

---

## 3. Verified high-leverage bugs (fix regardless of any other decision)

These came back from multiple independent scouts with exact citations. They are the backbone of Wave 0.

| # | Bug | Evidence | Owner |
|---|-----|----------|-------|
| B1 | Story Chain launcher passes `hero_id=None` with `auto_accept=True` → `_find_hero` fails → chain silently dies on tick 1. The wk146 launcher is likely broken in live play. | `quest_create_panel.py:408`, `quest_chain.py:930-934, 2148-2151`; test never ticks the system | 03 |
| B2 | `try_hire_hero` picks the first constructed guild only → false "Guild is full!" while other guilds have slots; first 8 hires are always warriors. | `actions.py:140-162` | 03 |
| B3 | `CASTLE_DESTROYED` re-emits every tick; no latch, no pause, no defeat flow ("GAME OVER" stacks 5× in captures). | `combat.py:365-368`, `sim_engine.py:1545-1546` | 03 |
| B4 | `Bounty.is_valid` defend-branch gates on `is_damaged` — the exact WK127 sticky-flag pitfall, latent until defend bounties ship. | `bounty.py:144` | 05 |
| B5 | Trickle spawner "escalation" is inverted: `max(15000, interval-500)` *slows* spawning from 12s to 15s forever. | `spawner.py:217-222` | 05 |
| B6 | A* blocked-tile cache keyed on `(len, constructed_count)` — collides when one building dies as another is placed; `invalidate_blocked_cache()` has zero callers. Stale footprints. | `pathfinding.py:26-31,50` | 05 |
| B7 | 7 deity temples + palace have no prefab → flat billboard slab fallback. **12 of 13 confirmed WK150 clipping shots are this one fallback building.** Map them to `temple_v1.json` / `castle_v1.json`. | `ursina_prefabs.py:29-40`, `building_sprites.py:91-146` | 09 |
| B8 | Fog-of-war overlay rebuilds a 62,500-iteration Python loop on every fog revision (~every 75–150ms at FAST) — a measured 16–19ms rhythmic hitch. Mythos candidate #27, never built. Vectorize with numpy, byte-identical output. | `ursina_fog_overlay.py:108-116` | 09 |
| B9 | First `'cube'` model load triggers a recursive filesystem glob (~381ms measured) — the first bounty flag freezes the game. Prewarm primitives. | ursina `mesh_importer`, `ursina_prewarm.py:136` | 09 |
| B10 | Ambient loop is a 40MB 96kHz WAV fully re-decoded on the main thread **on every interior exit**; and `_music_volume` defaults 0.0 so the bed is silent anyway. | `ambient.py:55-111`, `audio_system.py:42` | 14 |
| B11 | `ui_click`/`ui_confirm` sounds exist but are wired to nothing; `poi_discovered.ogg` is mapped but missing; `lair_cleared.ogg` == `purchase.ogg` (identical bytes). | `contract.py`, assets listing | 14/08 |
| B12 | Workers/guards/tax collector never mirror their sprite (moonwalk left), and `_facing_for_dto` drops the populated `target_x` (fighters face away from targets). | `instanced_unit_renderer.py:464-483, 813-874` | 09 |
| B13 | Anim clock is wall-clock: units walk in place while paused; walk cadence ignores FAST (foot-skating). Minimal fix: freeze clock at multiplier 0 (full fix in W3). | `ursina_units_anim.py:20-36` | 09 |
| B14 | Wave-warning countdown runs on wall-clock while the spawn is sim-time → the "10s" warning lies at every non-1x speed and ticks during pause. | `hud_toasts.py:28-37` | 08 |
| B15 | Alert strings use glyphs the default pygame font lacks → tofu boxes on the most important red alerts and the Recall button. | `pin_alert_watcher.py:57-81` | 08 |
| B16 | Speed-bar pause shows no PAUSED overlay (sim frozen, camera still pans → reads as a hang). | `render_coordinator.py:169`, `speed_control.py:409-461` | 08 |
| B17 | Heightmap rows are mirrored between authoring and render — flattened pads/lake basins land at mirrored map positions; the castle works by coincidence. Verify first, then unify with a footprint-flatness test. | `ursina_terrain_ground_mesh.py:150-154`, `terrain_height.py:81-82`, `worldgen.py:199-203` | 09 |
| B18 | VFXSystem simulates hit/kill/heal particles every tick that no Ursina consumer ever draws — pure wasted CPU until W1 lands a 3D consumer. Short-circuit when Ursina is active. | `vfx.py:822-834`, `render_coordinator.py:58-81` | 09 |

---

## 4. Wave plan overview

Waves are sized to the studio's sprint cadence (1 sprint ≈ 1 wave, rounds per owning agent). Order is my recommendation; W0→W3 are the core "make it feel better now" arc and should run in order. W4/W5 can interleave; W6+ are content/depth and can follow Jaimie's first playtest of W0–W3.

| Wave | Sprint (proposed) | Theme | Primary owners |
|------|-------------------|-------|----------------|
| W0 | wk152: Broken Levers & Loud Moments | Bug fixes + feedback wiring + audio defaults. All S-effort, immediate felt impact. | 03, 05, 08, 09, 14 |
| W1 | wk153: Combat Reads | 3D combat feedback: VFX renderer, hit flash, death ghosts, damage numbers, windups, stingers. | 09, 05, 14, 11 |
| W2 | wk154: Clipping Zero | Exits/spawns, separation v2, A* endpoints, depth/bin order, foot anchor, ratchet test. | 03, 05, 09, 11 |
| W3 | wk155: Smooth Motion | Distance-driven walk, facing hysteresis, attack segmentation, separation smoothing, replan backtrack, interp probe. | 09, 03, 05, 11 |
| W4 | wk156: Camera & Control Feel | Edge scroll, recenter glide, zoom smoothing + cursor anchor, picking fix, hover, follow-cam, help refresh. | 09, 08, 11 |
| W5 | wk157: Hitch Hunt & Draw Calls | Telemetry first, prefab flatten (Mythos S7), stat-storm memoize, atlas mips, staged startup, frozen-exe gate. | 10, 09, 12 |
| WD | wk-flex: Dependency Diet | Replace the three LLM SDKs with a stdlib HTTP adapter (~−200 MB / −14k files), homegrown dotenv, optional noise port, runtime/dev requirements split, exe shrink. Independent — can run alongside any wave. | 06, 12, 03 |
| W6 | wk158: A Living Kingdom | Terrain splat (roads/wear/biome), water, zone scatter, ambient life, chimney smoke/banners, lair & guild identity. | 09, 15 |
| W7 | wk159: The Sovereign's Hand | Typed bounties, decree #1, castle tiers, tax stance, economy caps/expiry, income legibility. | 05, 08, 03, 06 |
| W8 | wk160: Threat & Consequence | Opening reshape, late ramp, clustered waves, Warchief rally (H6), boss identity, alert pack, defeat/victory + Chronicle. | 05, 03, 08 |
| W9 | wk161: Heroes You Believe | Self-defense reflex, visible motives, barks, arrival dwell, social linger, LLM hygiene, organic quest offers. | 06, 08, 05 |
| W10 | wk162: The First Ten Minutes | Welcome card, Royal Objectives chain, hire nudge, catalog descriptions, difficulty surface. | 08, 05 |
| QA | parallel track | Gate hardening: seed-reproducible qa_smoke, clipping ratchet, movement probe, fail-loud captures, perf budgets, Ursina batch capture + pixel diff. | 11, 12 |

**Look pass note:** W2's depth/bin experiment and W0's B7/B8 land *before* W6's beautification so the WK150 re-audit (QA track) measures clipping against the fixed renderer, not the old one.

---

## 5. Wave details

### W0 — wk152: Broken Levers & Loud Moments

Goal: every lever the player already has works; every important sim event makes a sound or a line of text. ~25 small items, grouped into rounds by owner. Every sim-touching item runs the WK67 digest; every visible item gets captures.

**Round A (Agent 03 — engine/events):**
- Fix B1: `create_quest_chain` with `hero_id=None` + `auto_accept` → pick nearest healthy living non-captured hero; else create as `offered` and keep the giver open. Add a test that **ticks** the chain system once and asserts it survives.
- Fix B2: hire falls through to the first guild with `can_hire()`; error only when all are full.
- Fix B3 (minimal): latch `CASTLE_DESTROYED` once; set paused; dedupe the toast. (Full defeat modal in W8.)
- New `HERO_DIED{hero_id,name,x,y,killer_type}` event at the existing one-shot guild-death block (`sim_engine.py:1316-1326`). Digest-inert (no deaths in scenario).
- Quick win: skip `is_inside_castle` peasants in separation (`separation.py:44`).

**Round B (Agent 05 — sim/balance):**
- Fix B4 (`is_valid` → `building_threatened()`), B5 (trickle floor 15000→8000 — include a short wave-pressure soak since it's balance-adjacent), B6 (blocked-cache keyed on a `buildings_revision` counter; wire invalidation on add/destroy/complete).
- Quick wins: `find_path` returns early when a goal's 4 neighbours are blocked; drop `path[0]` when already past it; seed enemy first-attack cooldown ~400ms (no same-frame hit on contact); clear `hero.target` in `start_retreat`; 3s sim-ms cooldown on `use_potion`.
- *Gate:* digest + `test_wk137`/`wk148`/`wk149` balance suites + one subprocess multi-seed soak.

**Round C (Agent 09 — renderer):**
- Fix B7 (temple/palace prefab mapping — expected to clear 12/13 WK150 shots), B8 (numpy fog overlay, byte-identical + regression test), B9 ('cube'+primitive prewarm), B12 (facing for workers/guards/TC + prefer `target_x` + raise flip threshold 0.01→0.5px), B13 (freeze anim clock on pause), B18 (skip dead pygame particle sim under Ursina).
- Quick wins: projectile scale 0.075→0.15 + horizontal flip by travel direction; HP bars only when `hp < max` for non-heroes (flag for parity sign-off); label ranking heroes above enemies; `Space` recenters the 3D rig (`center_on_castle` → `_ursina_recenter_fn`).
- *Gate:* qa_smoke + test_wk128 parity + capture presets for Jaimie's live loop (facing, projectiles, temple prefabs).

**Round D (Agent 08 — HUD):**
- Fix B14 (sim-time countdown carried in the event payload), B15 (ASCII/emoji-font alert glyphs + Recall label), B16 (PAUSED overlay when `get_time_multiplier()==0` + accent-framed active speed button).
- Death/level-up toasts consuming `HERO_DIED` + existing level-up events (global, not pin-only); kill-message coalescing ("Aldous slew 5 wolves, +40g") with priority tiers (crisis > loot > info) done HUD-side only.
- Quest lifecycle toasts: subscribe to existing `QUEST_*`/`QUEST_CHAIN_*`/`BOSS_DEFEATED` events → banner reuse of the wave-toast path.
- Quick wins: F3 help + tooltips refreshed (N flag, I inventory, 9 Herald, speed keys; remove dead hotkeys); quest-modal contrast (reward text, disabled button); fail-reason text naming quest + hero.
- *Gate:* `capture_screenshots.py` loop with before/after inspection (alignment & layering first).

**Round E (Agent 14 — audio):**
- Fix B10 (re-encode ambient to 44.1k/16-bit OGG ~1MB; cache the Sound; pause/resume for interiors; default `_music_volume` ≈ 0.5 — flag default change for Jaimie), B11 (wire `ui_click`/`ui_confirm` call sites with 08; author/replace `poi_discovered.ogg`, `building_under_attack_rumble.ogg`, un-dupe `purchase.ogg`).
- Mixer: 44100Hz init, `set_num_channels(16-24)`, ±8% per-play volume jitter, separate ~400ms grunt cooldown.
- Map existing oggs to silent events as placeholders: `quest_completed→bounty_claimed`, `quest_chain_completed→lair_cleared`, `quest_failed→ui_error`, `hero_level_up→ui_confirm`, generic boss telegraph.
- *Gate:* validate_assets + ATTRIBUTION.md updates; audibility live-verified by Jaimie.

**W0 acceptance:** chains launch and progress; hire works across guilds; game pauses once on castle loss with a single message; hero deaths/level-ups/quests/waves are audible+visible; no tofu; paused state obvious; fervus-class clipping shots gone in a WK150 spot re-run; fog-revision hitch gone in slowlog; digest b73961 intact.

---

### W1 — wk153: Combat Reads

Goal: a fight at gameplay zoom is legible and dramatic: swings telegraph, hits flash, deaths linger, numbers float, bosses announce.

- **Instanced VFX renderer foundation** (09, M) — `instanced_vfx_renderer.py` modeled on the unit renderer: one quad GeomNode + ring-buffer texture (≤2048 particles), vertex-shader motion from `(now − t0)`, write-on-spawn only, additive, depth-write off. Feeds from existing VFXSystem events via `sim_px_to_world_xz`. *Gate:* render-only; soak at stress condition; deterministic clock under capture.
- **Hit flash channel** (09, S) — spare `texel2.y`: white 120ms flash driven by the existing `hurt` trigger-seq; red rim option for heroes.
- **Death ghosts + kill puffs** (09, M) — render-side ghost list (≤24, VISIBLE tiles only): play the shipped `dead` clips ~0.45s (heroes ~2.5s) at last position; kill puff from the particle renderer. **Do not delay sim removal.**
- **Floating damage/heal/gold numbers** (09, M) — digit-atlas instanced quads; hp-delta diffing per entity_id render-side; policy: hero damage dealt/taken, heals, +$gold on kills, bosses; cap ~40 live, aggregate per 0.25s; settings toggle.
- **Projectile interpolation + arc + impact-on-arrival** (09, S) — display progress from `proj.age` + `sim_blend_fraction`; sin arc for arrows; spawn impact burst at expiry, not at fire.
- **Enemy attack wind-up + landed event** (05, M) — per-type `windup_ms` (goblin 350 / wolf 200 / skeleton+bandit 500 / boss 700); damage applies when it elapses; `ENEMY_ATTACK_LANDED{target,x,y,damage}` emitted; cooldown counts from windup start (DPS-neutral). Digest-inert (enemy-only path). Re-run wk137/148/149 balance tests.
- **3D boss telegraph decals + building damage FX** (09, M) — ground-projected cone/circle quads with pulse from the existing telegraph events; smoke <50% hp, fire <25% from DTO hp ratio (never `is_damaged`); collapse dust on destruction; type-aware rubble.
- **Hero damage variance + crits** (05, M) — implement the empty `compute_attack_damage` seam: ±15% + crit (8%, ranger 12%, 1.75×) from `crc32(hero_id, attack_seq)` — never the global RNG; mean-DPS-neutral; crit flag in the event for bigger spark/sound. Class cadence split (warrior 1200ms heavier / ranger 800ms) is optional scope, same seam.
- **Audio stingers** (14, M) — wave horn, wave_cleared fanfare, boss_defeated, castle_destroyed, hero_heal, generic non-dragon boss cues, enemy-hit-on-hero sounds consuming the new landed event; duck ambient −6dB on stingers.
- **VFX budget + QA scenario** (11, M) — central caps (spawns/frame, live particles, kill coalescing ≤1 tile, 0.6× when zoomed out, skip non-VISIBLE tiles); new `vfx_swarm` capture scenario; soak comparing VFX on/off at the stress condition.

**Acceptance:** swarm capture shows flashes/poofs/numbers/telegraphs; p10 FPS ≥ 40 at stress with VFX on; digest intact; balance bands re-baselined knowingly (wind-up cancels shave enemy DPS slightly).

---

### W2 — wk154: Clipping Zero

Goal: units never stand inside geometry, never get entombed, and draw in the right order. Sequencing within the wave: **depth/bin experiment and exit fixes first**, then the WK150 re-run tells us how much pathing work remains.

- **Depth/bin experiment** (09, S) — env-knobbed A/B: `depth_write(True)` on the outside unit geom (shader already hard-discards α<0.08) so unit↔unit and unit↔building occlusion resolve per-pixel; fallback = move units to `fixed,~50` after buildings with depth test. Plus **anchor-depth** in the shader (clip-space z from the feet anchor) so tilted billboards stop slicing façades. Bin-order regression test (11). *Live A/B capture before flipping default.*
- **Foot anchor fix** (09, S) — per-kind `FOOT_ROW_FRAC` (Tiny RPG art ends at row 31/48): feet sit on the ground anchor; shift bars/labels/pick radius accordingly. Likely shrinks "standing on the roof" reads measured by WK150.
- **Exits, spawns, parks** (05, M) — `pop_out_of_building` → `best_adjacent_tile` (hashed perimeter slot: `crc32(hero_id)` + per-building counter) — centre+1 tile is *inside* every 3-wide footprint today; same for guard/TC/quest-giver spawns and defend/retreat/peasant-work goals. *Gate:* apply the new path only where the legacy point falls inside a footprint (width ≥3) so 2×2 guild exits stay byte-identical; run the digest (Cora's temple is 3×4 — verify she doesn't pop out within 300 ticks; if she does, gate harder).
- **Separation v2 phase 1** (03, M) — walkability veto (drop/slide push components landing on blocked tiles — reuse the blocked cache), deterministic tie-break for exactly-coincident pairs (hashed angle), periodic eviction pass for entities stuck inside footprints (nearest free tile, row-major tie-break; skip `is_inside_building`), eviction also at `place_building` (command-time, digest-inert). Fixes the **permanent entombment soft-lock** (A* cannot start inside a 3-wide footprint).
- **A* endpoint handling** (05, M) — start-inside-blocked escape (BFS to nearest free perimeter tile, `(dist,x,y)` order); interior goals remapped to reachable perimeter; heroes fall back to a short direct-steer on `[]` instead of freezing 2s; diagonal moves must check building tiles (corner-cut fix). *Gate:* changes only currently-failing paths in theory — verify digest + multi-seed soak; hold the corner-cut change behind a flag if the digest moves.
- **Inside-hero rendering** (09, S) — stop drawing resting/shopping heroes pinned on the facade; fade out at the door, occupancy pip on the building. **Reverses WK129 — Sovereign sign-off required** (decision D2).
- **Occluded-hero ghost + depth-tested overlays** (09, M) — heroes-only second instanced pass (`M_greater`, ~0.35α silhouette) behind buildings; depth-test HP bars/labels with exceptions for selected hero and tax-gold $N.
- **Clipping ratchet test** (11, M) — headless pytest on the WK150 fixture: per-building-type counts of ground-anchor-inside-footprint for non-inside units, pinned as a ratchet (may only drop; 0 target for the temple class); extend fixture to enemies/workers/guards; unit-unit overlap metrics (coincident count, overlap fraction).

**Acceptance:** WK150 full re-run (QA track) shows 0 confirmed P-class on temples, residual frames classified render vs sim; ratchet green; no entombed units in a 35-sim-min enemies+gold soak; digest intact.

---

### W3 — wk155: Smooth Motion

Goal: units plant their feet, face what they fight, swing readable blows, and crowds stop vibrating.

- **Distance-driven walk phase** (09, M) — per-unit phase advanced by |blended position delta| / stride; idle below threshold; preserves phase across clip switches; works at every speed tier and pause for free. DETERMINISTIC_SIM path keeps tick-derived clock.
- **Facing hysteresis** (09, S) — target-first facing (W0 landed the basics) + smoothed 3-tick heading, ~0.5px threshold, ~150ms min dwell; shove-only displacement doesn't turn the unit.
- **Attack segmentation + impact alignment** (09 + 15 consult, M) — per-class segment tables `(start,len,impact_frame)` over the merged sheets; variant = `trigger_seq % n`; playback scaled to fit the wall cooldown; hold attack pose during FIGHTING; hurt no longer restarts mid-swing. (Render-side only; the sheets stay as-is until the W6/asset re-export.)
- **Separation v2 phase 2** (03, M) — smoothstep falloff, per-class radii from sprite half-widths (boss up to 24px — stops bosses swallowing heroes), cap per-application step ~0.3× own step, alternate halves each tick (20Hz effective), skip pairs mid-ATTACK. *Gate:* keep legacy path when `len(sim.enemies)==0` (digest scenario) + hero-hero radius unchanged unless FIGHTING; digest + SIM_SEED matrix + perf re-bench (10).
- **Replan backtrack trim** (05, S) — drop `path[0]` when already past it, for enemy chases and hero-vs-Enemy chases only (digest-inert by enemy gate).
- **Octile + string-pulling for enemies/guards/TC** (05, M) — deterministic tie-break; supercover LOS shortcut; guards get tile-keyed goals + replan throttle; kite goals tile-keyed. **Hero path smoothing stays behind a flag** (digest re-baseline risk — decision D3).
- **Jitter-gated render smoothing** (09, M, optional) — bounded 3-tick mean for units with reversing headings only; never exponential trailing (rejected prior art). Plus extrapolate the interp window when a frame drains k>1 ticks.
- **Movement-quality telemetry** (11/12, M) — headless probe: facing flips/sec, heading reversals, jerk, walk-phase-per-tile on a seeded swarm; thresholds pinned; `ranger_guild_rest_stability` added to `qa_smoke --quick`; interp unit test over scripted ticks-per-frame schedules (0,1,2,4).

**Acceptance:** probe metrics within thresholds; no foot-skate at FAST in live capture; melee scrums readable (phase-2 separation) at stress FPS; digest intact.

---

### W4 — wk156: Camera & Control Feel

Goal: the camera behaves like an RTS camera and clicking a moving hero works.

- **One rig-space pan** (09, M) — WASD + edge-scroll (currently dead in 3D) through a single `camera_pan(dx,dz)`: yaw-relative, FOV-scaled speed, ~0.12s velocity damping, map-bounds clamp, dt clamped ≤50ms, runs *before* `renderer.update` so culling/LOD see this frame's camera.
- **Recenter glide** (09, S) — Space/recall/pin focus ease ~0.25s instead of teleporting (Space wiring landed in W0).
- **Zoom rework** (09, M) — smoothed display-zoom (~120ms) toward `engine.zoom`; kill the 3 dead wheel notches (ZOOM_MIN vs FOV-95 clamp); zoom-toward-cursor by shifting the pivot so the floor point under the cursor stays put; evaluate dolly for the first 60% of range. Picking must consume the eased zoom.
- **Pick fix + priority** (08, S) — pass the true virtual mouse pos (not pseudo-pixel `event.pos`) into `try_ursina_select_unit_at_screen`; radius scaled by projected sprite size; hero-weighted tie-break.
- **Hover highlight** (09, M) — pointer-change-gated pick for a hover ring/tint; cursor feedback. Time-slice to heroes + nearest enemies; measure at stress.
- **Double-click follow-cam** (08, M) — soft follow on double-clicked hero (input-layer wall-clock only); any pan input cancels. Pairs with rescue/revenge/boss moments.
- **Docs & QA** (08/11, S) — Controls/F3 document Home/L/U/Q-E/RMB-orbit/MMB-pan/N; headless pick-hit-rate test with a stubbed lens; zoom/FOV clamp invariants.

**Acceptance:** Jaimie feel-test (this wave is taste-heavy); pick-hit-rate test green; no regression at stress FPS.

---

### W5 — wk157: Hitch Hunt & Draw Calls

Goal: kill the remaining frame spikes and the biggest draw-call pool. **Telemetry lands first; optimization claims must cite it.**

Execution evidence requirement: W1's final matched pair uses initial24activebuildings with normal destruction retained (4–5active,46–47total in its measurement window),24hero/80enemy replenishment targets and a protected castle. Its rawp10=57.8VFX-on/59.0off passes that declared short combat fixture only. W5 must add a separately labeled sustained24active-building workload before making general late-kingdom performance claims; keep actual active/POI/lair/total counts and damage/repair work visible. Do not relabel W1 as that sustained fixture or as a controlled W0 speedup.

- **Telemetry first** (12, S) — SceneGraphAnalyzer sampling (geoms/draws/verts @1Hz) into the soak CSV; stage `_rec()` timers on the instanced branch (buildings/units/labels); per-system tick profile in `mythos_tick_bench` (AI, heroes, enemies, guards, separation, combat, buildings); out/FAST/80-swarm soak preset.
- **Prefab flatten (Mythos S7)** (09, M) — build each prefab+stage once, apply tint/texture overrides *before* `flatten_strong`, `copy_to` per instance under one root; cache parsed JSON (currently `json.loads` per spawn/swap). Expected: ~10–26 draws/building → 1–3 and the 11–64ms construction-swap hitch gone. *Live screenshots of every building type + stage.*
  - W2 cache evidence: shared Ursina GLB geometry can already contain transforms baked by static batching; the synthetic rubble probe found local rock bounds hundreds of units from origin. W2 isolates rubble templates only. W5's general prefab/static template work must use pristine detached geometry and test that flattening one instance cannot mutate a cached source or another instance. See `evidence/wk154_render/implementation_result.md` and `docs/screenshots/wk154_render/rubble_cache_probe/capture.json`.
- **Stat-storm memoize** (09, S) — cache `_resolve_prefab_path` / staged-prefab selection (60–600 `is_file()` syscalls per frame today).
- **Atlas mips + gutters** (09, S) — 2–4px edge-extruded gutters + mipmapped min filter (nearest mag) → kills zoom-out sprite shimmer at the player's actual view; re-pin `test_wk128`.
- **Ground-texture mips** (09, S) — if not already landed with W6's shader work: `LINEAR_MIPMAP_LINEAR` + anisotropy 4 on the terrain texture.
- **Staged startup** (09, M) — loading overlay; prewarm in time-budgeted chunks (include prefab instantiation + override textures + shader compile via `prepare_scene`); first terrain build inside loading; `gc.collect()+freeze` at end of loading instead of frame 90.
- **Frozen-exe gate + spec hygiene** (12, M) — extend `test_frozen_exe.py` with an FPS probe assertion (answers whether the "hero skip in .exe" note is stale post-Mythos); exclude `Kenny raw downloads` (~6.4k files) from datas; `upx=False`; reassess `console`; delete-or-fix the unused bam prewarm tool.
- **Pacing experiments** (10, S each, opt-in) — `timeBeginPeriod(1)` A/B; `KINGDOM_PANDA_THREADING=1` Cull/Draw A/B (ship default-off unless it wins ≥5 FPS with zero artifacts).
- **Single FrameContext per frame** (03, S) — stop building the snapshot/DTO pass twice per frame (Mythos #11); `update_ui_metrics` once per tick. ~1.5–2.5ms/frame back.
- **Deferred unless telemetry demands:** numpy SoA unit store, shared sim spatial index, hardware-instanced buildings. The spatial index is the first to revive if the per-system profile shows AI/guard scans dominating p99 (it's exact-equivalence, digest-safe by construction, but it's an L).

**Acceptance:** soak p10 ≥ 40 and spike count down vs the W0 baseline CSV; draw-call counts measured before/after flatten; frozen exe probe recorded.

---

### WD — wk-flex: Dependency Diet (runs any time, pairs naturally with W5)

Execution override from Jaimie's later instruction: finish the game improvements using default AI, then configure **one** LLM provider when ready. Provider migration, live API tests and SDK uninstalls are deferred. The original four-provider items and SDK-driven size targets below are historical roadmap scope, not requirements to request credentials or make calls now. The safe environment-loader, dependency-grouping and byte-parity noise investigation may proceed; retain load-bearing libraries. Recheck official model pricing when choosing the single provider.

Goal: shrink the dependency tree from **538 MB / 22,405 files** (measured 2026-10-31) to roughly **~330 MB / ~8k files** by replacing libraries the game barely uses with small homegrown code — without touching anything load-bearing. Sovereign request 2026-10-31: "create your own alternative to the libraries where it makes sense and is fairly easy."

**Measured venv breakdown (top offenders):** googleapiclient 107.2 MB + google 20.7 MB + grpc 12.7 MB + cryptography 10.5 MB (the `google-generativeai` chain, ~4k files) · openai 15.1 MB / **4,010 files** · anthropic 12.8 MB / **5,012 files** · pydantic+core 9.3 MB · panda3d+tools+deploy_libs+direct+pandac ≈ 193 MB (the engine — untouchable) · numpy 51 MB · pygame 24 MB · PIL 15 MB · ursina+simplepbr 14 MB · dev tools (pip/setuptools/pyinstaller/pytest/pygments) ≈ 30 MB. The three LLM SDK chains alone are ≈ **205 MB and ~14,000 files — two-thirds of all files in the venv** — and each is used for exactly one chat-completion call shape.

- **D-1: Homegrown LLM HTTP adapter — the big one** (06, M) — new `ai/providers/llm_http.py` (~150 lines, stdlib `urllib.request` + `json` + `ssl` default context): POST with timeout, one retry, provider-agnostic error mapping. Port the four providers to direct REST: OpenAI `POST /v1/chat/completions`, Grok (already OpenAI-compatible base URL), Anthropic `POST /v1/messages` (`anthropic-version` header), Gemini `POST models/{model}:generateContent?key=`. Current imports: `ai/providers/openai_provider.py`, `grok_provider.py` (`from openai`), `claude_provider.py` (`import anthropic`), `gemini_provider.py:23` (`import google.generativeai`). Verify no streaming is used first (the 5s decision / 30s chat sync timeouts suggest plain completions); if any path streams, add a ~30-line SSE line reader. Keep the existing response validators and the loud mock fallback unchanged.
  - *Removes from requirements:* `openai`, `anthropic`, `google-generativeai`, `httpx` (pinned in requirements but imported nowhere in the repo). Transitively drops pydantic, pydantic_core, anyio, grpc, googleapiclient, google-auth, cryptography, pyasn1*, etc. **Est. −190–210 MB / −14k files**, with a matching frozen-exe and AV-scan-surface shrink.
  - *Risk:* none to sim/digest (LLM runs on the daemon worker, is absent from the digest scenario, and mock fallback already covers offline). Needs a live smoke per provider with Jaimie's keys (decisions + chat) before the old SDKs are uninstalled. Cursor cloud-agent env keys unaffected (same env var names).
- **D-2: dotenv → 15-line loader** (03, S) — `config.py:6-8` is the only usage. Inline a tiny `.env` parser (KEY=VALUE, quotes, comments, no override of existing env). Drop `python-dotenv`.
- **D-3: Pure-Python `pnoise2` port** (05/12, M, **bit-parity gated**) — `noise` is a C extension (compiler pain on fresh Windows installs; `tools/bootstrap_windows.py:49` exists partly because of it) used only via `pnoise2` in `game/worldgen.py:220-232` and `game/underground.py:111-120`, both already import-guarded. Port Ken Perlin improved noise (same permutation table, fade, gradients) and ship **only if** heightmap/world hashes are byte-identical to the C lib across a seed matrix (subprocess harness, `SIM_SEED` pre-import) — worldgen feeds the wk65 digest, so "close" is not acceptable. If parity fails, drop this item and keep `noise`. Update the bootstrap assert either way.
- **D-4: Requirements split + orphan purge** (12, S) — `requirements.txt` becomes runtime-only (ursina, panda3d, pygame, Pillow, numpy, + noise if D-3 fails); new `requirements-dev.txt` (pyinstaller, pytest). Document the exact `pip uninstall` list for the orphaned SDK chains; record venv MB/file-count before/after in the report-out.
- **D-5: Frozen-exe excludes** (12, S) — with D-1 landed, verify PyInstaller no longer pulls the SDK chains; exclude `panda3d_tools`/`deploy_libs` style extras where the spec allows; folds into W5's spec hygiene (Kenny raw downloads exclusion, `upx=False`, unused `models_compressed`).
- **D-6: Do-NOT-replace ledger** (documented in the round report) — `panda3d` (the engine), `pygame` (HUD compositing, fonts, and the audio mixer — a homegrown mixer is not "fairly easy"), `numpy` (perf-critical, W5/B8 depend on it), `Pillow` (hard ursina dependency + texture-override pipeline), `ursina` itself (a raw-Panda shim is a plausible L+ project someday — the perf-critical paths already bypass ursina — but it is out of this roadmap's scope and high visual-regression risk).

**Acceptance:** all four providers pass live smoke + offline mock tests on stdlib networking only; `qa_smoke --quick` + digest green after uninstalls; venv file count ≤ ~9k and size ≤ ~340 MB recorded; frozen exe rebuilt and boot-probed (W5 gate); no `import openai|anthropic|google|httpx|dotenv` remains outside `tools/archive/`.

---

### W6 — wk158: A Living Kingdom (look & environment)

Goal: the world looks lit, placed, and inhabited. Heavy Agent 09/15 wave; every item render-only; every item lands behind env knobs for Jaimie's capture loop. The quick shader wins (lambert, fog, sky) may be pulled forward into any earlier wave if Agent 09 has slack — they are S items with outsized payoff.

- **Terrain lambert + distance fog + horizon** (09, S+S) — use the already-computed normals (vertex-stage shade); exp fog to a `u_horizonColor`; drive the same color into the clear color; retint FoW from charcoal to blue-slate; gradient sky card; world-edge fade. Kills "floating void" — the single biggest first-impression fix.
- **Palette audit** (09, S-M) — root-cause the cyan conifers (baked vertex color vs sRGB vs tint path) via the existing env knobs (`KINGDOM_ENV_TREE_COLOR_MULT`, scatter brightness) and A/B captures; collapse the ad-hoc multipliers (0.65/0.75/1.2/0.5) into one documented grade; align the three lighting models on one sun direction (full shared uniform block as the M follow-up).
- **Tree variation + wind** (09, S) — yaw/scale/tint jitter hashed from instance ID in the vertex shader (no buffer change); height-weighted sway on a render-clock uniform. Density untouched.
- **Terrain splat layer** (09, M) — per-tile RGBA surface texture (same upload pattern as fog): dirt roads instead of floating stone hexes, worn ground near buildings, shoreline sand, biome tint, macro noise breakup. Uses the shipped-but-unreferenced dirt/sand/overlay PNGs.
- **Zone-aware scatter** (09, M) — wire the orphaned `world.rock_tiles` (WK132 work, currently invisible); zone-keyed tree/doodad/rock palettes (Darkwood pines+mushrooms, Mountains spires).
- **Water pass** (09, M) — merged per-lake mesh, scrolling ripple, depth tint, shore foam; extra lakes only via dedicated RNG stream + Sovereign review (worldgen change).
- **Ambient life layer** (09, M) — one instanced billboard draw (≤64): butterflies near flowers, birds, Darkwood fireflies; camera-radius spawned, hidden at max zoom-out (stress case unaffected); graphics-local RNG.
- **Buildings alive** (09, M) — chimney smoke (pooled, ~30 cap, culled at FAST+zoomed-out), dusk window glow, class-colored guild banners, construction progress-reveal (bottom-up piece reveal in ~8 buckets instead of 3 hard swaps — reuse the W5 flatten templates), graded damage states + HP bar at prefab top, `p3d_ColorScale` reach into override shaders (W0-sized quick win, land early).
- **Prefab authoring** (15, L across the wave) — 5 distinct lair prefabs by monster type (threat readability for warband/dragon drama); guild identity props (warrior battlements/banner, rogue den, ranger camp, wizard obelisk); missing stage ladders (herald_post + thin stages); deterministic house variants; building tint policy unification (replace the global 0.75 grey multiply — taste approval needed). Run `validate_assets --report`; add the prefab bounds-vs-footprint validator (QA track) first so new prefabs can't reintroduce WK150-class overhang.
- **Contact shadows** (09, M) — static baked decals under buildings; unit contact shading only as a subtle ≤0.25α variant behind `KINGDOM_UNIT_SHADOWS` for taste testing (owner rejected the old hard blobs — decision D5).
- **Optional, default OFF:** time-of-day cycle keyframed over `timebase.now_ms()` (render-only, `KINGDOM_TIME_OF_DAY=1`) + raid mood shift on wave warnings. No night gameplay effects without a separate decision.

**Acceptance:** per-biome capture presets (new tool, QA track) reviewed by Jaimie; stress soak unchanged; validate_assets green; digest untouched (all render-only except any worldgen water extension, which is opt-in).

---

### W7 — wk159: The Sovereign's Hand (agency & economy)

Goal: the player has real verbs at minute 5, 15, and 30, and can see their money work. **Run the economy probe before any retune.**

- **Economy telemetry probe** (12, S) — treasury delta per faucet/sink over 30 sim-min, subprocess per seed; converts the inflation claims from config-reading into numbers.
- **Typed bounties placeable** (05, M) — the genre's core verb, already built sim-side: click a discovered lair → `ATTACK_LAIR` (tier-scaled cost; claim hook already wired at `sim_engine.py:~1551`); click a threatened own building → `DEFEND_BUILDING` (gated on `building_threatened()` — B4 fixed in W0); reward-tier picker on the Bounty button (the $60/$150 tiers are currently hidden behind Shift/Ctrl). Marker rendering for 3D (09 consult; instanced marker pass can fold into W2/W5 work).
- **Bounty lifecycle** (05, M) — expiry after N sim-min with 50% refund; assigned-hero claim preference; explore pays full only on not-yet-VISIBLE tiles. Stops "drop gold, a loiterer eats it."
- **Economy caps** (05, S) — diminishing returns or hard caps on marketplace/trading-post spam (probe-informed); route or hide the Inn's phantom "gold from drinks."
- **Income legibility** (08, M) — `tax_delivered` event → "+N" toast at the castle + coin sfx; top-bar income/min and pending-stash readouts.
- **Decree #1** (05/06, M) — keep the WK151 architecture (flag default-off, frozen snapshot, score-modifier-never-orders, paired A/B) but recommend shipping **"Call to Arms"** (active only when enemies threaten; raises defend scoring; never retargets) before "Chart the Wilds" — a crisis verb the player can *see* work. **This reorders an approved plan → decision D6.**
- **Castle tiers** (05, M) — revive the fully-coded Palace upgrade as "Upgrade Castle" ($500/$1000): gates guild counts/temple variants/decree slots, raises peasants/collectors; visible prefab/banner change per tier (09/15). Mid-game gold sink + visible kingdom maturation.
- **Tax stance Low/Normal/High** (05, M) — default Normal == today's 0.25 (digest-identical); High: richer treasury, fewer hero shop trips; surfaced on the Castle panel.
- **Guild upgrades** (05, M, stretch) — per-guild tier as a hero-quality sink; effects gated to new hires only (digest heroes untouched).

**Acceptance:** verb inventory at minute 5/15/30 demonstrably grows (probe decision-cadence report); all new verbs inert in the digest scenario (player-command paths); WK151 Step-5 A/B discipline for the decree.

---

### W8 — wk160: Threat & Consequence (pacing & arc)

Goal: a session has a shape: a readable opening, rising stakes, dramatic bosses, and a real ending.

- **Opening reshape** (05, S) — lairs dormant until ~t=75s (spawn_timer −45s) then 0.5→1.0 rate ramp to 6:00, so the 30s Warband reads as a set piece instead of drowning in lair traffic. Digest-inert (no enemies in scenario).
- **Clustered table waves** (05, S) — route `random_edge`/`all_edges` through the clustered placement WK137 already built for the initial wave; raids arrive as a column, not a drizzle.
- **Warchief rally re-arm (the H6 lever)** (05, M) — honor the declared 6s cooldown (today it fires once because the telegraph timestamp never clears): max_uses 3, nearby_limit 6, spawn_cap 3 → fight length becomes convex in roster size. Re-run the 10-seed H=10/8/6 matrix; this is the recommended answer to the open wk137 Sovereign lever question (decision D7).
- **Late-game ramp** (05, M) — HP ramp from minute 10 (cap ×1.6, damage untouched — counts stay at the 80-unit readability/perf ceiling); lair regrowth (<3 live → new lair ≥40 tiles out every 240s, announced, bounty-hookable, cap 5).
- **Boss identity & fairness** (05, M) — stop every bandit_lord becoming "Rusk Blackbanner" (BOSS_DEFS keyed by enemy_type); generic "Bandit Warlord" def; Demon Overlord gets a telegraphed ground slam (reuses cone code) instead of untelegraphed 42-damage hits; elite raiders seeded into table waves (~every 3.5 min) to fill the 0:30→12:30 boss gap.
- **Soft cap + non-destructive overflow** (03, M) — spawn timers scale 0.5× from 60 alive → 0× at 80 (no freeze-then-burst); wave overflow never trims bosses/elites; wave schedule can't stall on one straggler.
- **Alert pack** (08, M) — wave direction ("from the NORTH" + minimap arrow), sim-time countdown (B14 fixed the clock), castle-HP alarm, under-attack minimap pings with click-to-center; dedicated boss HP bar top-center with phase pips and tell flash (replaces the 16px text panel).
- **Defeat, victory & Chronicle** (03/08, M) — `GameOutcome` latch; defeat modal (time survived, heroes lost, bosses slain, gold) with Restart (uses the WK151 reset contract) / Quit; optional scenario goals (survive N min / slay Ashwing); persistent quest Chronicle (completed/failed history surfaced — today finished chains vanish from the ledger); gravestone markers at hero death tiles (cap ~20); `docs/scenarios.md` corrected (it claims a pause-on-loss that doesn't exist).
- **Hero milestones** (05, M, stretch) — class perks at 3/5/8/10 with titles; **perk effects combat-gated** (Brina may level from explore XP inside the digest — verify before shipping).

**Acceptance:** threat-curve plot (minute 0–30) from the probe matches the designed spike-breath-climb; H=6 band reachable in the matrix; defeat flow live-tested; digest intact.

---

### W9 — wk161: Heroes You Believe (AI visibility & quests)

Goal: heroes read as people with intentions, and the story systems fire organically.

- **Self-defense reflex** (06, S) — MOVING heroes with interruptible ambient targets engage enemies ≤2.5 tiles / assist allies FIGHTING ≤6 tiles (skip bounty/quest/retreat states). Kills the "hero strolls past the goblin chewing on him" moment. Digest-inert (enemy-gated); realistic 35-sim-min soak per the WK127 lesson.
- **Visible motive** (08, S) — hero panel maps ambient motives/goals to phrases ("Scouting the Old Shrine", "Off to the Inn"); stop the intent overwrite that renders everything as "Moving / Intent: Idle".
- **Overhead barks** (09/06, M) — `motive_changed` event (real switches only) → pooled label barks for selected + nearby heroes, ~4s TTL, zoom-LOD. The single biggest believability win per effort.
- **Arrival dwell** (06, M) — linger targets get timed payoffs (6–12s via task_durations); rest at the actual target (temples finally get used, not resolved to home guild); honor `commit_until_ms` as expiry. Gated post-6s activation window; WK140/144/145 + digest tests.
- **Fold legacy dice into ambient** (06, S) — 60s cooldowns on drink/POI rolls (rich heroes stop inn-looping); only after the 6s gate so RNG draw order pre-gate is unchanged.
- **Social linger that's social** (06, S) — exempt social/inn clusters from the crowding penalty; small co-linger bonus; paired barks.
- **Ambient throttle + trace fix** (06, S) — evaluate alternatives ~1/s instead of every tick; trace only on switch (the 20-entry trace is currently flooded by holds). Perf-positive; soak-verified.
- **LLM hygiene** (06, M) — chat on its own lane; stale-reply drop (moment-type + sim-time stamps); LLM overrides clear ambient memory (ends tug-of-war walk-backs); deterministic fallback when FIGHTING at ≤25% hp with a pending reply >1s.
- **Organic chain offers** (05, M) — discovering `poi_bandit_fortress`/`poi_dragon_cave`/ruins auto-offers the matching chain at a built Herald Post ('!' marker, once per type). Rescue/revenge finally reachable without the debug-feeling button.
- **Deterministic chain pursuit** (06, M) — assigned chain heroes progress without LLM (timed `continue_phase` fallback; mock decline randomness removed for chain heroes). Playtests stop stalling on providers.
- **Chain payoffs** (05, S) — titles/items for Blackbanner + Relic; rescued-hero buff; `current_title` on nameplate/panel; reason-specific failure text + re-offer on hero_lost. (Escrow refund policy = decision D8.)

**Acceptance:** 35-sim-min enemies+gold soak with per-minute movement telemetry (idle-bug standard); behavior_delta_probe within bands; digest intact; barks visible in live capture.

---

### W10 — wk162: The First Ten Minutes

Goal: a brand-new player understands the game before the first wave hits, and the first loss is a hook instead of a dead end. (Light wave; most heavy lifting landed in W0/W8.)

- **Welcome card** (08, S) — fresh session starts paused on a 3-line modal (hire before the goblins; guide with B/N; Space recenters) + Easy/Normal/Hard pick + Begin. Headless/QA bypass flag.
- **Royal Objectives** (08, M) — read-only 5-step starter checklist (hire 3 → survive the Warband → bounty a lair → build Inn/Temple → Herald Post + first quest) with completion toasts.
- **Pre-wave nudge** (08, S) — persistent "Hire heroes (H) — $100" banner at ~8 sim-sec when heroes==0 (today the tip fires *after* the wave spawns); tip-class messages 6s.
- **Catalog & chain descriptions** (08, M) — one-line role text per building; story-chain pills get subtitle/reward/recommended-hero-count + under-strength warning (today the dragon chain is launchable blind with 3 heroes).
- **Opening-survival matrix** (05, M) — subprocess seeds at H=0/2/4-by-30s (the realistic new-player condition; wk137 tuned for H=6-10). Any trigger_sec/warning-window change → Sovereign (decision D9).
- **F3/help surfacing** (08, S) — auto-show help briefly on first run; '?' chip.

**Acceptance:** scripted cold-start capture sequence reviewed; time-to-first-meaningful-choice < 30s with guidance visible; survival matrix reported.

---

## 6. Parallel QA & Tooling track (Agents 11/12 — runs alongside W0–W3)

1. **Seed-reproducible `qa_smoke --quick`** (12, S) — set `DETERMINISTIC_SIM=1` + `SIM_SEED` in profile child envs; observe_sync fails on seed mismatch. A red gate must reproduce.
2. **Clipping ratchet** (11, M) — see W2; lands with it.
3. **Movement/teleport probe in --quick** (11, M) — see W3; generalize the ranger-only checks to all classes.
4. **Fail-loud captures** (12, S) — `capture_screenshots.py` collects exceptions and exits non-zero (today it swallows and prints confident PNGs of the wrong state); scenario registry + resolve test; SOP 4b updated: pygame captures are valid for HUD/panels only, world visuals need the Ursina path.
5. **Ursina batch capture + pixel diff** (12, L) — one command runs every capture scenario on the GPU box, PIL-diffs against the accepted baseline with masks; add missing scenarios (80-swarm zoom-out FAST, construction stages, boss/dragon, crowd-at-building, per-biome terrain). This becomes the before/after yardstick for every visual wave.
6. **Enforcing perf budgets** (10, M) — tick bench `--budget` (fail >1.25× same-session baseline); soak verdict sets exit code, gate raised from fps>30 to window p10>40; 3-min stress smoke preset.
7. **behavior_delta_probe** (11, M) — generalized from the planned wk151 probe: idle share, deaths, gold, explored tiles, state-toggle rates vs stored baselines. Required evidence for every gated-inert AI/gameplay change (the digests structurally cannot see them).
8. **Wider determinism_guard** (12, S) — scan `game/sim_engine.py`, `world*.py`, `worldgen.py`, `engine_facades/`; add choices/sample/gauss/Random/uuid4/np.random to forbidden sets.
9. **Prefab bounds-vs-footprint validator** (15/12, M) — glTF accessor min/max vs `footprint_tiles` (warn-first). Lands before W6 authoring.
10. **pytest `-rs` in qa_smoke** (12, S) — surface silently-skipped offscreen tests.

---

## 7. Sovereign decision queue

| # | Decision | My recommendation |
|---|----------|-------------------|
| D1 | Default HP-bar policy change (hide full-health bars for non-heroes) — a legacy-parity/taste change. | Yes — with "recently hit" grace window; capture A/B first. |
| D2 | Hide inside-building heroes (reverses WK129 pin decision). | Yes — door fade + occupancy pip; the pinned sprite on the facade is a top clipping complaint. |
| D3 | Hero path smoothing (octile/string-pulling for heroes) → WK67 digest re-baseline. | Defer. Ship for enemies/guards/TC first (digest-inert); revisit heroes only if W2/W3 leave hero paths visibly ugly. |
| D4 | Heightmap row-mirror fix (B17) — shifts terrain features world-wide visually. | Fix with the footprint-flatness test + before/after captures; confirm heightmap isn't digest-hashed first. |
| D5 | Unit contact shadows — you rejected the old 0.65α blobs. | Offer one subtle ≤0.25α soft variant behind `KINGDOM_UNIT_SHADOWS=1` in a capture set; your call on default. |
| D6 | WK151 reorder: ship "Call to Arms" decree before "Chart the Wilds". | Yes — crisis verb with visible effect beats an ambient nudge whose responder count can be 0. Architecture unchanged. |
| D7 | H6 band lever (open from wk137). | Warchief rally re-arm (W8) — convex difficulty without a leveling cap. |
| D8 | Quest escrow refund on no-fault failure (changes a PM decision of record). | 50% refund for giver-destroyed / target-cleared-by-others; full forfeit stays for hero death. |
| D9 | Opening tuning (wave trigger_sec / warning window) if the H=0–4 matrix shows a cliff. | Decide after the W10 matrix; prefer warning-window + guidance over nerfing the wave. |
| D10 | Global building tint policy (replace the 0.75 grey multiply) + palette grade defaults. | Approve via the env-knob A/B capture sets in W6; these change the whole look. |
| D11 | Ambient/music default volume on (B10) + vsync as a player setting. | Yes to both; defaults conservative (ambient ~0.3 effective; vsync stays off). |
| D12 | Time-of-day cycle: ship at all (default OFF)? | Ship gated OFF in W6; decide default after seeing captures. |

---

## 8. Explicitly deferred / not doing

- **GeoMipTerrain LOD** — tried, rejected (negative result on file). Not revisited.
- **Any tree-density / grass-stride reduction** — forbidden; all W6 work is additive.
- **Move 12 (`propose()` TaskRouter re-arch)** — still deferred; moves the WK67 digest; needs separate Sovereign go-ahead.
- **numpy SoA unit store + shared sim spatial index + hardware-instanced buildings** — parked until W5 telemetry shows the need (>200 enemies or pack/AI time dominating p99). Spatial index is the first revival candidate (exact-equivalence, digest-safe by construction).
- **Save/load (phase 2: seed + command-log replay)** — real project on top of determinism purity; Restart/New Game ships in W8, save/load is its own later plan.
- **Full nemesis system** — W8's boss-identity + W9's generalized revenge offer cover the fun; promote-any-killer naming is a later L.
- **LLM-authored quests** — out; LLM stays non-authoritative (pick-among-allowed).
- **New worldgen lakes/biome layout changes** — only behind dedicated RNG streams with explicit review; default untouched.
- **Multiplayer/networking** — untouched (Agent 04 dormant).
- **Homegrown replacements for panda3d / pygame / numpy / Pillow / ursina** — rejected: engine-load-bearing, not "fairly easy," and high regression risk for zero gameplay payoff. Wave D targets only the deps whose usage surface is a handful of lines (LLM SDKs, dotenv, noise).

---

## 9. Sequencing & parallelism notes

- W0 rounds are independent per owner → dispatch in one sprint, parallel rounds (03, 05, 08, 09, 14), PM verbatim-diff + digest after each.
- QA-track items 1, 4, 8, 10 can ship during W0; the ratchet (2) and probe (3) land with W2/W3 respectively; batch-capture (5) should exist before W6.
- W1 depends on W0's events (`HERO_DIED`, landed-hit) and B18; W2's depth experiment should land **before** W6 look work and before re-running WK150; W5's flatten templates feed W6's construction-reveal.
- W6 and W7 can run in parallel (09/15 vs 05/08/06 ownership barely overlaps); W8 after W7's probe gives the economy/threat retunes real numbers.
- Wave D is fully independent (ai/providers + config + build tooling) and can be dispatched alongside any wave; its D-5 exe work should land with or after W5's spec hygiene. D-1 must complete its live provider smoke before the SDK uninstall round.
- Perf discipline: any wave that adds render work (W1, W6) must show the stress-soak CSV in its report-out; any wave that touches sim behavior shows digest + behavior_delta_probe output.

## 10. Success metrics

- **Clipping:** WK150 full re-run = 0 confirmed P-class; ratchet pinned at 0 for temples; no entombed units in a 35-sim-min soak.
- **Smoothness:** soak p10 ≥ 40 at FAST+zoomed-out+80-swarm; fog-revision spikes absent from slowlog; movement-probe thresholds green; no foot-skate/moonwalk in live capture.
- **Combat legibility:** swarm capture shows flash/poof/numbers/telegraphs; a watcher can answer "who is winning" in a 24v80 fight screenshot.
- **Look:** before/after canonical capture suite (sky/fog/palette/roads/lairs) approved by Jaimie; trees are green.
- **Agency:** decision-cadence at minute 5/15/30 (from the probe) up vs baseline; typed bounties used in playtest; chains complete without touching a debug button.
- **Arc:** a session can be lost (defeat modal) and ended with a Chronicle; first-time player survives the Warband with the objectives chain ≥80% of seeds at Normal.
- **Process:** every wave's report-out carries digest hash, soak CSV, probe JSON, and capture paths — no "trust me" claims.

---

*Appendix: per-area deep detail, alternate options considered, and all open questions live in `.cursor/plans/entertainment_audit_20261031_scout_findings.md` (sections mirror the track:area ids referenced throughout, e.g. `[clip:depth]`, `[play:threat]`).*
