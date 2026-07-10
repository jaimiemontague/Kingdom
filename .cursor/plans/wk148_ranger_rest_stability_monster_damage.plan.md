# WK148 — Ranger Rest Stability + Monster Damage

Date: 2026-07-10
Owner: Agent 01 ExecutiveProducer_PM
Status: Ready for Jaimie playtest — automated QA complete on 2026-07-10

## Goal

Deliver two player-facing outcomes:

1. Rangers resting at the Rangers Guild no longer flicker between the guild interior and a nearby exterior tile several times per second.
2. Every monster family deals approximately 20% more damage from the current WK147 workspace baseline.

## Scope

### In scope

- A deterministic, headless ranger-rest repro that records per-tick position, state, inside-building status, transition frequency, and displacement.
- Before-fix evidence that objectively demonstrates the reported rapid inside/outside oscillation or equivalent teleport-like motion.
- A minimal fix in the owning AI/hero gameplay layer.
- Regression coverage proving normal guild entry, resting/healing, and exit still work.
- A multi-seed verification loop that reports zero rapid oscillation events after the fix.
- Deterministic screenshot evidence for the resting ranger scenario, inspected after capture; the temporal trace remains the primary flicker proof.
- Approximately +20% effective monster damage for every attack-capable monster, boss, and special variant, applied once and verified without changing hero damage.

### Out of scope

- Ranger Guild art, collision geometry, or animation redesign.
- Changes to ranger combat/exploration unrelated to rest-state stability.
- Monster HP, spawn counts, movement speed, attack cadence, or hero balance.
- Difficulty multiplier redesign.
- Version bump, changelog, commit, tag, or push.

## Acceptance

### Ranger rest defect

- The repro emits a copy-paste-ready trace/artifact with tick/sim-time, ranger position, state, rest target, `is_inside_building`, HP, and displacement since the previous sample.
- Pre-fix evidence demonstrates the bug using a stable metric such as repeated inside/outside toggles, state toggles, or over-threshold displacement within a one-second window.
- Post-fix, the same scenario passes across at least seeds 1, 3, and 7 with:
  - zero rapid inside/outside oscillation events while resting;
  - zero implausible ranger displacement events attributable to rest handling;
  - exactly one logical enter-rest phase and one exit after healing/completion, allowing ordinary path movement before entry and after exit;
  - HP increases while resting and the ranger resumes valid behavior afterward.
- `python tools/qa_smoke.py --quick` exits 0.
- A deterministic screenshot capture for the scenario is produced and the latest PNGs are opened/inspected.

### Monster damage

- A focused test enumerates every attack-capable monster/boss/special archetype reachable from the canonical enemy registry/factories and proves its effective outgoing damage is approximately 1.20x the current pre-WK148 value.
- Integer rounding is deterministic and documented; values within practical integer rounding of 20% are acceptable.
- The bonus is applied exactly once and difficulty scaling still composes normally.
- Hero, guard, peasant, building, trap, and environmental damage are unchanged unless they are explicitly monster-owned attacks.
- Existing focused enemy/combat/boss tests and `python tools/qa_smoke.py --quick` pass after expected assertions are updated.

## Execution order

1. **Agent 12 — deterministic repro and visible evidence (high intelligence).** Add the smallest tooling/scenario support needed to reproduce and quantify the flicker. Run it before any fix and preserve the failing trace/counters. Add or extend deterministic screenshot capture for the resting-ranger state and inspect the PNGs. Do not edit gameplay or AI code.
2. **Agent 06 — AI behavior diagnosis/fix (high intelligence).** Use Agent 12's failing scenario to trace rest-state transitions in `ai/**`. Fix only behavior-policy/state-machine causes in Agent 06's lane. If the root cause is entirely in `game/entities/hero.py`, record the exact contract failure and hand it to Agent 05 without editing Agent 05-owned combat/stat logic.
3. **Agent 05 — hero integration and monster damage (high intelligence).** Complete any owner-side hero/rest fix required by the trace, then implement the approximately +20% monster-damage change from the current baseline. Add focused gameplay tests as needed. Do not weaken the ranger regression to make it pass.
4. **Agent 11 — independent regression/QA loop (high intelligence).** Review the repro thresholds, run the same multi-seed scenario, add durable smoke coverage where appropriate, run focused monster coverage and the mandatory smoke gate, capture/inspect the latest ranger-rest screenshots, and route any failure back to the owner rather than closing.

## Ownership

- Agent 12 may edit: `tools/**` and its own agent log. It must not edit `game/**`, `ai/**`, `config.py`, or other agents' logs.
- Agent 06 may edit: `ai/**`, narrowly contribute rest-contract fields in `game/entities/hero.py` only if unavoidable, shared AI tunables in `config.py`, and its own log. It must not alter combat damage math.
- Agent 05 may edit: `game/entities/**`, `game/systems/**`, gameplay tuning in `config.py`, focused tests for its changes, and its own log. It must not edit `ai/**` unless Agent 06 explicitly hands off a minimal overlap and documents it.
- Agent 11 may edit: `tools/qa_smoke.py`, `tools/observe_sync.py`, `QA_TEST_PLAN.md`, focused regression tests, and its own log. It must not implement the gameplay fix.
- Any cross-domain edit must be minimal and flagged for the primary owner.

## Required commands

Every code-changing agent:

```powershell
python tools/qa_smoke.py --quick
```

Visual loop (scenario name may be finalized by Agent 12, but the command recorded in evidence must be exact):

```powershell
python tools/capture_screenshots.py --scenario ranger_guild_rest_stability --seed 3 --out docs/screenshots/wk148_ranger_rest_stability --size 1920x1080 --ticks 480
```

No asset validation is required unless assets/manifests are unexpectedly changed; such changes are out of scope and should be escalated first.

## Definition of done

- A failing pre-fix ranger trace exists and is referenced in agent evidence.
- The post-fix multi-seed trace has zero flicker/teleport violations and preserves the full rest lifecycle.
- Latest deterministic PNGs are captured and inspected.
- Every monster attack path is covered by the +20% effective-damage test.
- Focused tests and `python tools/qa_smoke.py --quick` pass.
- Agents 12, 06, 05, and 11 have valid sprint/round log entries. Orchestrator receipts were replaced by the documented manual studio-agent fallback because both cloud and local SDK launch paths were unavailable on this account.
- No version/changelog action or WK148 gameplay-code commit/push occurs. A PM-only orchestrator pre-flight commit/push happened unexpectedly before workers launched; it is disclosed in the PM closeout and was not rewritten.

## Automated closeout

- Pre-fix seed 3: 60 rest entries, 60 exits, 120 inside toggles/snaps, peak 40 toggles per second, zero healing, one rapid-oscillation failure.
- Post-fix seeds 1, 3, and 7: one entry/exit each, two normal toggles/snaps, peak one per second, +12 HP healed, zero rapid oscillation or teleport violations, then normal patrol movement.
- After-fix screenshot frames 03–09 are byte-identical while the ranger remains inside; preserved pre-fix frames repeat outside → moving → inside.
- Monster damage has one deterministic round-half-up 6/5 scale at hostile outgoing boundaries, covering all ten canonical attackers and Ashwing fire breath without changing friendly damage.
- Focused closeout: 36 passed; broader QA: 122 passed; determinism guard passed.
- Authoritative `python tools/qa_smoke.py --quick`: exit 0, 2068 passed, 5 skipped, 1 expected xfail, every profile passed, `DONE: PASS`.
- Remaining gate: Jaimie manual playtest/feel approval. No WK148 code commit or push has been requested.
