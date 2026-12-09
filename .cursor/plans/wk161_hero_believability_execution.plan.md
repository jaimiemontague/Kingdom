# WK161 / W9 — Hero believability execution preparation

Status: preparation for remaining W9 work. The narrow default-AI self-defense reflex is explicitly brought forward into WK154 r26 because fixed H8seed97 exposed rangers continuing exploration under landed attacks. Its own controls, source freeze and final behavior validation remain required. Do not reimplement it in this wave. Other W9 source remains unreleased.

## Remaining work and ownership

- Agent08 maps actual ambient task/motive/goal to readable hero-panel text, preserving real intent instead of overwriting all movement with Idle. Agent06 supplies only necessary read-only semantics; no invented destination or motive. Agent09/06 emit/display real motive-switch barks through a bounded event/label pool, selected/nearby only, four-second lifetime and zoom LOD. Holds do not emit repeated switches.
- Agent06 implements actual-target dwell/payoffs and commit expiry, deterministic6–12second durations, social/Inn clustering and bounded legacy drink/POI cooldowns. Apply the roadmap's post-six-second gates where specified, not seed or actor exceptions. The accepted canonical sample lasts5.1seconds and first contains an enemy at its last update, so each change still requires the exact replay check. Preserve r22 food-service transaction behavior and all new reflex-protected commitments.
- Ambient alternatives evaluate around once per simulation second; trace actual switches rather than flooding holds. This is an AI timing change outside the short replay and requires fixed before/after behavior evidence. Preserve urgent threat/retreat and actual transaction processing; do not throttle these accidentally with ambient choice.
- Agent05 offers the matching story chain organically after discovering fortress/cave/ruins with a built Herald Post, once per type. Agent06 supplies deterministic assigned-hero phase continuation with default AI; remove mock decline randomness only for chain heroes. Neither feature may require an API key. Agent08/09 surface offer/phase/failure/title; Agent05 applies actual declared rewards/buffs and reason-specific reoffer after hero loss. Preserve50% no-fault escrow refund and death forfeiture, with exactly-once completion/refund semantics.

## Deferred provider scope

Jaimie is using default AI and will select one provider later. Live API integration, SDK migration and provider-specific stale-reply hygiene are deferred to that setup. Existing code must still import/run without keys. No four-provider live tests or SDK-removal savings are claimed. The requested default-AI chain pursuit and player-visible story work still ship.

## Validation

Agent11 declares fixed35-simulation-minute default-AI/enemies/gold workloads and behavior metrics before after-runs. Preserve per-minute movement, illegal placement/terrain, idle share, task/state switches, actual combat, deaths, gold, exploration and chain outcomes with source/seed/time provenance. Distinguish reinforced pressure from organic survival and living original actors from replacement identities. No sampled-missing call-stack inference or post-hoc threshold relaxation.

Use real producer-to-renderer captures for barks, motives, arrival dwell, organic offers and completed/failed history. Include pause, FAST, zoom, selection, layer/interior and restart cleanup. Source-only tests cannot prove labels are legible or capped. Preserve accepted W1 VFX and W2 collision/interior/height contracts, plus W3 motion and W5 per-frame budgets. Relevant WK140/144/145 and exact canonical regressions, full quickQA and applicable assets/performance gates are required. Final dispatches use the AGENTS.md standard owner prompt and own log receipts.

```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # assets/manifests only
.\.venv\Scripts\python.exe -m pytest tests/test_wk67_ai_boundary.py -q
```
