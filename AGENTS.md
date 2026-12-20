# Kingdom Sim — working agreement

Majesty-inspired Python game: Ursina 3D world + pygame HUD, heroes run by
`ai/basic_ai.py` with an optional LLM brain. Jaimie owns the game and makes the
design and feel calls.

The 2025 "AI studio" process (agent roles, ownership lanes, agent logs,
receipts, PM hub rounds, orchestrator) was retired on 2026-12-19. Don't bring
it back: no agent logs, no receipts, no lanes, no onboarding reading lists.
It is preserved in git history if anything ever needs to be looked up.

## How we work

- Whoever is doing the work edits the code directly. Use helper agents only for
  genuinely parallel, independent work. Give them Jaimie's words verbatim, and
  tell them not to commit.
- Jaimie's feel verdicts are the acceptance criterion. Don't wrap them in
  "keep the old curve / old bands" constraints unless Jaimie asked for that.
  Measure what the player actually sees, e.g. monsters near the town, not
  monsters alive anywhere on the map.
- Balance lives in `config.py` knobs and measurement harnesses, not in unit
  tests that pin tuning numbers. A test should check that a knob is wired, not
  freeze the balance.
- Keep changes small and revertible. Name commits `wkNNN: <title>`.
- Jaimie authorizes automatic commits and pushes to `origin/main` for your own
  completed Kingdom work once the required checks pass. Include only your
  changes unless Jaimie explicitly requests others. Verify the push on GitHub.

## Run the game (PowerShell, repo root)

```powershell
.venv\Scripts\python.exe main.py             # 3D, LLM provider from env
.venv\Scripts\python.exe main.py --no-llm    # basic AI only
```

Always use the repo's `.venv` python; the system Python has no game deps.

## Gates

| When | Command | Budget |
|---|---|---|
| After each change | focused tests for what you touched, then `.venv\Scripts\python.exe tools\qa_smoke.py --quick` | ~2 min |
| Before a commit | `.venv\Scripts\python.exe tools\qa_smoke.py --full` | ~5 min |
| Assets or manifests changed | `.venv\Scripts\python.exe tools\validate_assets.py --report` | |

- Tests run in parallel (pytest-xdist). Tests marked `slow` run only in `--full`.
  Mark a new test `@pytest.mark.slow` if it takes more than ~5 s.
- Anything the player can see needs screenshots, inspected and iterated until
  they look right: `tools/capture_screenshots.py` (pygame HUD) or
  `tools/run_ursina_capture_once.py` (3D, needs this machine's GPU).
- Per-frame or render code: read `.cursor/rules/11-fps-performance-guardrails.mdc`
  first.

## Hard rules

- **Determinism:** no wall-clock time and no global RNG in sim code. Use
  `game.sim.timebase.now_ms()` and `game.sim.determinism.get_rng(...)`. The
  WK67 300-tick digest test must stay green; re-baseline it only with Jaimie's
  OK.
- **Commands for Jaimie** are PowerShell, copy-paste ready, from the repo root.
- **Version bumps** (`config.py` version stamps, README version text,
  `CHANGELOG.md` release headers, tags, `Prototype vX.Y.Z` names) need Jaimie's
  explicit approval of that exact version.
- **Tree density / grass stride** are never cut for performance; find render
  optimizations instead.

## Where things are

- Layout and key files: `.cursor/rules/02-project-layout.mdc`
- Coding and determinism rules: `.cursor/rules/03-coding-standards.mdc`
- Asset conventions: `.cursor/rules/07-asset-conventions.mdc`
- Roadmaps and history: `.cursor/plans/` (e.g. `pilot_cockpit_roadmap.plan.md`)
