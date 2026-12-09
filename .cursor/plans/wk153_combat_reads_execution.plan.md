# WK153 / W1 — Combat Reads execution

Status: **accepted**. Final quick gate:2,470 passed,5 historical skips,1 existing H6 xfail;all15 stages including13observation profiles. Assets:0errors/46existing warnings.681 acceptance hashes unchanged;899-file accepted source archive saved before W2 writes. Final native17shots and matched rawp10 57.8 FPS on /59.0 off accepted within the documented fixture limits. See `evidence/wk153_qa/final_acceptance.md`. No version or git actions authorized.

Source: `entertainment_overhaul_roadmap.plan.md` W1. Exact architecture/payload/units specification: `evidence/wk153_contracts.md` (Agent03). This contract is accepted with the implementation limits below. Do not silently add W2/W3/W6 changes.

## Outcome and scope

At gameplay zoom the player can read attacks, hits, deaths, healing, rewards and boss tells. Effects remain presentation-only and bounded; enemies commit to cancellable windups before actual damage. Current W0 correctness, opening ramp, UI/audio, labels and performance safeguards remain intact.

## Order and ownership

1. **03 (high) +05 (high): producer/bridge foundation.** 03 owns events, engine/frame timing, immutable presentation ring, actual-death signals, DTO projection and minimal audio update hook. 05 owns enemy windups/landed events, hero variance/crits, actual damage/heal metadata, compatible projectile identity and additive boss geometry. W1 combat.py belongs exclusively to05. Coordinate representative event/DTO fixtures before consumers.
2. **09 (high) +14 (medium): consumers.** 09 owns graphics/VFX/instancing/projectiles/decals/building FX;14 owns audio/stingers/assets. Preparation may overlap foundation work; source writes require explicit PM release after W0 gate.
3. **08 (medium): damage-number setting.** A narrow player-facing toggle uses the existing settings flow, with a QA environment override if useful. Coordinate engine preference access with03/09; no new generic settings framework.
4. **11 (medium) +12 (medium): independent integration, capture scenario and performance.** Native advancing `vfx_swarm` scenario, on/off comparison at protected-castle FAST/out/24heroes/80enemies workload, actual-death/visibility and bounds checks. Serialize GPU and full gates through PM.

No owner edits another owner's log. Cross-domain source changes must be minimal, explicitly coordinated, and reviewed by that owner. Use local Codex fallback; no Cursor SDK completion receipt exists. Preserve all original and W0 uncommitted changes.

## Accepted contracts and constraints

- Keep the authoritative EventBus unchanged. Use a filtered512-entry presentation ring with stable sequence watermark and immutable primitive payloads; repeated frame construction must not consume/drop/replay events. Cache the tuple between changes. Record overflow diagnostics; death/boss events must remain reliable at the supported stress population.
- Event positions are simulation pixels; time fields are session simulation milliseconds. Render FX time is monotonic within session and freezes on engine pause or speed0. Audio cooldown/duck release is presentation wall time and continues through defeat pause.
- Add universal actual `enemy_died` evidence independent of rewards; no ghosts from fog, culling, layer changes, reset, capture/revival or simple DTO removal. Hero death events carry sprite identity. Do not delay sim removal.
- Enemy windups replace W0's initial400ms arm. Durations and cancellation/cooldown rules follow the contract; no double animation or double damage. Include both SkeletonArcher update branches. Do not implement W8 rally re-arm here.
- Hero damage hook retains its integer return contract. Independent stable attack sequence and seed-aware BLAKE2s lanes give±15% variance,8% crit (ranger12%),1.75 multiplier with expectation normalization. The W1-SAMPLER decision below supersedes the original CRC detail. Define deterministic rounding, measure integer/defense effects, and preserve global RNG. Optional class-cadence changes are excluded from this first W1 round.
- Preserve attempted damage fields for old consumers; add actual applied damage/heal metadata. Numbers must not double-count both events and DTO deltas.
- Initial visual caps:2048 particles,96 particle births/frame,24 ghosts,40 numbers,16 boss decals; kill-puff coalescing within1 tile and0.6 particle intensity at far LOD. Pool/bound all resources, filter event-time and current visibility/layer, discard expired births after hitches. Never use reserved `p3d_*` names for custom samplers.
- Enemy ghosts0.45sim-sec, heroes2.5sim-sec; flash120ms; numeric aggregation250sim-ms. Use the shipped dead clips. Current W0 compact-bar/label policies remain.
- Preserve cosmetic projectile behavior and sim damage timing; interpolate display age, arrow-only arc, create impact only on genuine lifetime expiry/arrival, never at launch/reset/cull. Ursina's invisible pygame particles stay disabled.
- Existing boss cone direction/deadline is authoritative; additive rally circle metadata describes summon warning, not damage radius. Building smoke/fire reads HP ratios, never sticky `is_damaged`.
- Audio stingers duck ambient−6dB without compounding or breaking user mute/interior behavior; actual enemy landed events drive hero-hit cues. Preserve W0 UI/quest mappings and reserved ambient channels.

## Acceptance and evidence

- Quick QA and assets gate pass; pinned WK67 digest unchanged. Never loosen the digest or existing balance bands to conceal a regression.
- Focused tests cover windup cancellation/death/inside/layer/retarget, no first-delay stacking, archer branches, stable replay, actual vs attempted deltas, repeated frame builds/multiple ticks, overflow/bounds, no false ghosts, boss geometry/expiry, number dedupe, projectile expiry and duck restore through pause.
- Run existing WK137/148/149 balance suites and paired full-system seeds against accepted W0; any change to intended balance bands needs an explicit evidence-backed PM decision. No arbitrary HP/damage retune.
- Native gameplay-zoom and stress captures visibly show flashes, dead clips/puffs, numbers, projectiles and telegraphs. Inspect and iterate; headless rendering assertions are not visual acceptance.
- VFX on/off comparison uses the same seeded advancing protected-castle scenario. Report raw-frame window p10 separately from EMA; actual p10≥40 at stress, resource budgets bounded. Screenshot write hitches and short-soak limits remain explicit.
- W0's accepted stress reference: raw frame-window p10=56.6,mean74.5 (before final two tiny QA fixes); EMA p10=68.3. This is not a controlled speedup baseline against original dead-castle stress.

## Standard owner handoff

Task: Implement your assigned W1 owner scope so combat is readable in the actual Ursina game.

Scope:
- In scope: your owner scope and accepted contracts above, focused regressions and necessary integration hooks.
- Out of scope: other waves, optional cadence retune, unrelated refactors, release metadata/git operations.

Files you MAY edit:
- Assigned ownership paths, focused WK153 tests, your own log, scoped evidence; during preparation only `evidence/wk153_<role>/` patch copies/notes.

Files you MUST NOT edit:
- Other owner sources without explicit coordination, other logs, PM hub, release/version metadata.

Acceptance:
- Meet the observable contract and relevant tests/captures/performance evidence above; preserve previous work.
- Never claim implemented or measured behavior from preparation artifacts alone.
- Own log uses sprint `wk153_combat_reads`, assigned round; validate JSON. Full integrated quick gate may be explicitly delegated to11/root to avoid shared-output collisions.

Commands (from repo root, PowerShell):
`.\.venv\Scripts\python.exe tools/qa_smoke.py --quick`
`.\.venv\Scripts\python.exe tools/validate_assets.py --report` (assets/manifests changed)
`.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q`

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks

- W1 coordination:03 may make a minimal payload-only building_destroyed metadata addition in `game/cleanup_manager.py` for on-demand demolition;05 owns equivalent castle_destroyed additions in combat.py. No demolition behavior change.

- W1-Q-CHARACTERIZATION: PM authorizes a narrow WK148 fixed real-hero delivery expectation update for the explicitly approved variance/crits. Pin stable ID/sequence and independently calculated literal damage; preserve HERO_BASE_ATTACK10 and unchanged guard/enemy/tower expectations. Dedicated W1 variance/crit/mean tests and QA11 diff review required. This is not permission to relax balance bands or the WK67 digest.

- W1-HERO-DEATH-ART: native review proved hero death frames are not exported, despite bundled licensed Tiny RPG DEATH sheets.09 may run the existing exporter without modifying its code, generating only missing hero dead action frames (stage separately if exporter cannot limit actions). Existing non-death files must hash unchanged; action/atlas support belongs09. Minimal needed manifest/attribution delta is reviewed12; asset gate and actual native dead-clip proof required.

- Settings coordination:08 may add the minimal GameEngine presentation bool/set_combat_numbers_enabled callback seam, coordinated with09 renderer creation/reset and reviewed by03. Session-only persistence follows existing settings; no sim/state-digest change or generic preference framework.

- W1-SAMPLER decision: QA11 proved canonical fixed-ID attack prefixes repeat across world seeds (first5crit22.5%), despite broad real fallback IDs being near nominal and correct long-run arithmetic. PM explicitly replaces the CRC implementation detail with fixed domain-separated seed-aware BLAKE2s8 independent lanes, preserving intended rates/variance/crit multiplier/normalization/rounding.05 owns correction;11 reviews broad prefix distributions, actual session seed semantics and literal tests. No cherry-picked salt, global RNG, stat/timing changes or balance-band relaxation. Windup cancellations remain an independent intended balance effect to assess afterward.

- Sampler seed coordination:05 may add only `get_sim_seed() -> int` returning the existing authoritative `_BASE_SEED` in03-owned `game/sim/determinism.py`, then read it at committed attack time. No mutation, RNG draw, cached config/construction seed or broader refactor.03 reviews exact diff; replay/reseed behavior is tested.

- W1-WINDUP-NUDGE correction approved after sampler-only balance evidence:05 retains immediate invalid-identity/death/capture/inside/layer cancellation but defers exact range validation until the resolve deadline. No reach tolerance, timing/stat change or separation edit. Test temporary out-and-back versus still-out-at-resolution and preserve before/after canonical seed evidence. This repairs the stated W1 contract; W2/W3 crowd behavior remains separate.

- W1-STRESS-CADENCE:12 independent review found frame-count-based replenishment makes on/off workloads diverge with FPS; nominal24/80 counts were additions/overshoots and raw-framep10 was not exit-gated. PM authorizes minimal tools-only per-sim-step/time cadence, explicit live targets, documented active-vs-total buildings, raw-framep10>=40 verdict and bounded sampled effect diagnostics. Preserve castle protection/pause checks. Frame-schedule equivalence and fail-loud tests precede root matched pair. Older W0 numbers remain references, not a controlled speedup comparison against the corrected fixture.

- W1-PAUSE: real advancing native captures exposed paused no-op scheduler ticks advancing deterministic base animation.03 owns a minimal lifecycle pause gate that preserves tick/time/blend/accumulator, keeps presentation work active and avoids a resume backlog.81 focused tests pass; exact native pause-pair equality remains required. No tick pinning in the capture fixture.

- W1-SPRITE-ALPHA: actual dragon death art showed a filled red square.09 preserves original alpha during procedural hurt/dead RGB tints;12 applies the same narrow correction to the two placeholder generator branches.09 verified all five old spider PNGs match that generator, then may replace only those five frames with corrected exports. Preserve1201 other sprite PNG hashes, intentional dead-line drawing and existing opaque colors; alpha tests, asset gate and inspected native proof are required. No batch regeneration.

- W1-Q-QUEST-SOAK: the integrated seed3 raid never attacked its driven 2HP lair because hunger replaced the live-object target with `buy_meal` before combat. Passive tracing found 46,893 such combat-state rejections, an alive/full-HP/outside/in-range hero and zero eligible lair attacks.06 may extend the existing dict-target hunger protection to equivalent valid current live enemy/lair objects, preserving dict behavior, idle food seeking and release for dead/removed/cross-layer/captured/interior targets. No damage, timing, hunger priority or broad W9 changes. Focused tests, exact seed3 replay, WK67 and final integration required.

- WK126 QA isolation: module collection currently supplies effective seed3 to both main and decline child processes, overwriting the fixture's nominal20260610/20260611 seeds during engine initialization. After06 fixes the failing seed3 behavior,11 may make the observed canonical seed3 explicit before child imports, remove misleading discarded seed metadata and verify parent-environment isolation. Completion, payout, cooldown and15-minute assertions remain unchanged. An attempted actual20260610 world construction exited3221225477; native noise is only a suspected cause, separately ticketed, with no worldgen change authorized here. Final source changes require a fresh matched performance pair and full quick gate.
