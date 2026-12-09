# WK162 / W10 — First ten minutes preparation

Status: preparation only. Final player guidance follows the implemented W7 verbs, W8 outcomes and W9 default-AI/story behavior. No source or pacing retune released here.

Agent08 owns a concise paused welcome card with difficulty choice and Begin; use actual available controls and current costs. Fresh play sessions pause before danger advances, while explicit headless/QA bypass preserves simulation fixtures. Coordinate03 for session/pause/reset boundaries, not a parallel UI-only clock. Difficulty must reach the authoritative game state before play starts.

The read-only Royal Objectives chain tracks actual completion: hire3, survive the initial Warband, bounty a lair, build Inn/Temple, then Herald Post and first quest. Completed objectives cannot duplicate rewards/toasts; this is guidance, not a new economic reward system. Keep the next step visible without covering combat. At roughly8simulation seconds and zero heroes, show the actual H/$100 hire nudge before the wave; keep tip messages readable for6seconds. World pause and speed changes must preserve the intended simulation timing.

Agent08 adds concise role descriptions to the build catalog and story-chain subtitle/reward/recommended hero count with understrength warning. Text must reflect actual rules, including r22 food service, W7 typed bounties and real chain payoffs. Surface F3/help and a small question-mark entry; first-run help behavior must coexist with the welcome modal and pause controls.

Agent05/11 declare a fixed subprocess matrix for realistic novice rosters H0/2/4 by30seconds, using accepted predecessor sources and default AI. Record hires/costs, exposure, warning lead time, original-wave clear, castle survival and hero losses. Compare before choosing any opening trigger or warning-window change; prefer readable guidance and warning over silently weakening the wave. Any concrete retune requires a named evidence-backed PM decision, with failed old results retained.

Acceptance is an actual cold-start native sequence: welcome/difficulty/Begin, first hire, nudge at zero heroes, objective progress, first bounty, understrength chain warning, defeat and clean Restart. Inspect both world and panel screenshots; record exact resolution/camera/seed/time and verify keyboard/mouse access. Time to first meaningful choice is below30seconds with guidance visible. Include pause, FAST, resize, new-session and headless bypass controls. Run full quickQA, exact accepted replay, applicable assets and relevant per-frame budget checks. No provider calls, version/Git action or speculative difficulty defaults.

At release, write exact AGENTS.md prompts for08/03/05/11 and only necessary09 presentation support. Each owner records actual evidence and own log entry; this preparation claims no implementation or measurement.

```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # assets/manifests only
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```
