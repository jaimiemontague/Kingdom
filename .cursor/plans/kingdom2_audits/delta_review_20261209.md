# Uncommitted-Delta Review (wk152–wk155 tree) — 2026-12-09 (Kingdom II campaign scout)

Read-only pre-commit review of HEAD=wk151 → working tree (+33,075/−8,802 across 199 modified, ~192 added committed files). Verdict: **GO** — coherent, scoped to accepted W0–W3-R2, determinism-clean, no unauthorized version bump, zero half-finished R3 work. Committed as the campaign P0 save state with the exclusions below.

## What changed (per subsystem, mapped to roadmap items)
- **sim core**: POI-combat spawn registry (clone_rng preview + legal placement + 500 ms retry queue); new `game/sim/placement.py`, `relocation.py` (+relocation_seq for interp reset), `motion_presentation.py` (W3-R2 additive presentation history), `combat_feedback.py` (one-shot death events); `separation.py` rewritten (layer-aware, legality-veto, crc32 coincidence split, bounded trapped-unit recovery); render_dto +16 additive fields.
- **systems**: spawner B5 (floor 15000→8000, legality-repaired births); lairs W0-B opening envelope (75 s dormancy → ramp to 360 s; 3 new config constants — the ONLY config.py change); pathfinding B6 (topology+revision cache key, invalidation wired); bounty B4 (`building_threat.building_threatened`); combat layer-legality + rich hit metadata; quest_chain offered-chain tick-fail fix; navigation +309 (spawn repair, legal segments, relocation invalidation).
- **entities**: hero BLAKE2s damage variance/crit (no RNG stream draw), pending-exit retry; enemy windup/telegraph + drain_combat_events + detour commitment; worker/guard/TC motion fixes.
- **ai/**: new `targeting.py` (cross-layer release), movement ambient self-defense reflex (W9 item pulled into wk154 r26) + resumable exterior routes; task_router wiring.
- **graphics**: W1 combat feedback stack (flash/ghosts/damage numbers/instanced VFX/projectile presentation), W2 anchors/depth/health-bar policy/silhouette/interior presentation, B7/B8/B9/B12/B13/B18 fixes.
- **ui**: B14/B15/B16 + hud_notifications (hero/quest lifecycle) + ui_feedback + armed-click bounty flow.
- **engine/facades**: B2 (hire scans all guilds + pre-flights spawn), B3 (castle-destroyed latch+pause), combat_feedback presentation bridge.
- **audio**: B10 (OGG ambient, cached, pause/resume; WAV deleted — zero stale references), B11 + 13 new CC0 cues with synthesis provenance (`assets/audio/third_party/kingdom_wk153/`), stingers with ducking.
- **tools**: determinism_guard stricter (wider scan scope; choices/sample/gauss/Random/uuid4/np.random forbidden; 2 AST-allowlisted presentation exemptions); observe_sync/qa_smoke seed hardening (child env DETERMINISTIC_SIM+SIM_SEED — gate-level fix of the subprocess-seeding pitfall); mythos_fps_soak stress scenario/replenishment/--seed/--stress-smoke; W3-R1 motion measurement suite; bootstrap_windows.py.
- **tests**: 68 new files + 2 fixtures; conftest adds one additive unit_sim_frame fixture.

## Baselines
- WK67 digest re-baselined b73961… → **41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907** with authorization note (`tests/test_wk67_ai_boundary.py:181-185`; evidence `.cursor/plans/evidence/wk154_qa/canonical_r22_v2/review.md`, committed). Consistent pins in test_wk68 + test_wk126 soak guard. Scenario recipe unchanged.
- WK65 pin updated for the 75 s lair dormancy (3 enemy fields only; PM-authorized; causal probe cited).
- No new wall-clock/global-RNG in sim (scan of all added lines); new env knobs: `KINGDOM_COMBAT_NUMBERS=1`, `KINGDOM_COMBAT_VFX=1`, `KINGDOM_SHOW_FULL_HEALTH_BARS=0`, `KINGDOM_UNIT_FEET_ANCHOR=1` (feedback ON by default; off-by-default knobs gate legacy modes only).
- requirements.txt: +numpy>=1.26.0 (now load-bearing — top-level import in ursina_fog_overlay; frozen-exe spec must bundle it).

## Risk register (standing items for later waves)
1. ~~3 tests import 4 modules from `.cursor/plans/evidence/wk154_qa/`~~ — mitigated: those 4 .py files + canonical_r22_v2/review.md are carved INTO the commit. Consider relocating under tools/ in a cleanup round.
2. Old-digest trace evidence lives in the committed review.md; raw archives remain untracked on-disk.
3. Pacing/balance before/after boundary: this commit flips 75 s dormancy, 8 s trickle floor, any-guild hire, castle-loss pause — the bisect point for future difficulty questions.
4. Presentation defaults flipped ON (numbers/VFX/bar policy/anchor/facing) — W0–W2 had live captures; combined-defaults fresh playtest pending (campaign P1/P11).
5. numpy load-bearing (frozen build check at W5).
6. Host-suffixed PM logs (`*-WINDOWS-8CTPAU2*.json`) left untracked — merge decision ticketed.
7. Line-ending churn (no .gitattributes) — cosmetic; candidate cleanup ticket.
8. Machine debt (this box): App Control blocks the `noise` DLL (wk163 importorskip; WD-D3 parity port durable fix); M2 observer contract predates `_motion_presentation`/Guard strike fields → `test_wk155_motion_observer.py` M2CoverageFault (assigned to wk155 R3 observer adaptation, Agent 12 — GBT's mandatory post-R2 fullquick was still pending at the pause, so this was latent everywhere, not machine-specific).
9. OneDrive hazard (this box): cloud provider NOT running; ~3,061 dehydrated placeholders inside .git (old loose objects + cursor index caches). Mitigations applied locally: deleted 3 placeholder pack .rev files (derived data), `git config gc.auto 0`, `status.renames false`, `diff.renames false`. Do NOT run `git gc`/`git fsck`/repack on this machine until OneDrive hydrates .git (or the repo moves out of OneDrive — recommended). Push works (remote already has all old objects).
