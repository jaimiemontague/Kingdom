# WK154 R28 — Full-suite integration repairs

The complete r26 quick gate failed 37 tests, passed 2,971, and retained five historical skips and one H6 xfail. Asset validation passed. The output wrapper then failed decoding a Windows byte. QA11 verified all 683 manifest pins and all 722 source/asset snapshot pins unchanged after the run. Preserve the raw failed attempt and derive its report without rerunning it.

## Tickets and order

| Ticket | Owner | Actual / expected | Acceptance |
|---|---|---|---|
| R28-RECEIPT | 11 | UTF-8 reader rejects Windows byte after completed commands / complete honest failed receipt | Preserve raw bytes and command exits; report encoding and source fence; future wrapper must decode deliberately and set output encoding. No green claim or observation profiles after pytest stopped. |
| R28-REPLAY | 11 | Two duplicate WK126/WK68 constants retain old replay / scoped approved baseline propagated | Confirm observed `41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907`, preserve all other assertions, helpers and same-process reset checks. Historical old evidence remains. |
| R28-LEAK | 11, 06 consult | WK144 helper assigns shared defense/stuck module functions without restoring them / test isolation | Reproduce representative victim alone versus after producer, scope patches and restore them, test both orders. Preserve behavior and assertions. |
| R28-DOUBLES | 09 | Four graphics tests fail before assertions because doubles omit newly used valid APIs / real API contract represented | Only three named test files: label depth setter, instance-node show/hide, explicit optional projector anchor keywords. Preserve assertions; affected tests pass. No production changes or new screenshots for test-only repair. |
| R28-ARCH | 03, 11 | HeroRest method-set test and engine disabled-spawn signature reject W2 additions / valid architecture and call contract | Confirm ownership of each new method and caller; minimal explicit expected ownership/signature updates, all other architectural assertions retained. |
| R28-FOG | 03, 11 | Old fog scenario counts differ / proven intended behavior or repaired regression | Trace cause against accepted source; no blind count rebaseline, threshold relaxation or fog rewrite. |
| R28-AI | 06, 11 | Seven world-API double failures plus rescue-motive behavior assertion / authentic contracts and preserved intended policy | Cause-specific reproduction and review before edits; production defects go to owner, stale doubles preserve assertions. |
| R28-ARCHER | 05, 11 | Archer test target absent from required live roster / valid lifetime contract | Confirm actual fixture intent; explicit live roster if appropriate, preserve motion assertion and real removed-target controls. |

Send order: 11 (high: forensic triage/isolation), 03 (high: causal architecture/fog review), 09 (medium: four explicit test double corrections) in parallel; then 06 (high: AI integration) and 05 (medium: archer fixture review) as slots free. No simultaneous edits to the same file or agent log. Root owns only plans and PM log.

## Standard handoff

Task: Repair the assigned integration failure while preserving the behavior guarantees it tests.

Scope:
- In scope: the assigned ticket, minimal owner-coordinated corrections, focused regressions, immutable failed evidence and actual result reporting.
- Out of scope: later-wave production, new baseline waivers, balance retuning, provider work, commits, version changes and broad refactors.

Files you MAY edit:
- Only the exact files released in the assignment; scoped evidence and your own agent log.

Files you MUST NOT edit:
- Other owners' source or logs, historical evidence, PM hub, release metadata.

Acceptance:
- Cause is demonstrated; changes preserve existing meaningful assertions and genuine production contracts.
- Focused tests pass. Full quick QA remains centrally serialized after repairs. A failed attempt remains visible.
- Production-visible changes require inspected native evidence; fixture-only changes do not invent a screenshot requirement.

Commands (from repo root, PowerShell):
```powershell
.\.venv\Scripts\python.exe tools/qa_smoke.py --quick
.\.venv\Scripts\python.exe tools/validate_assets.py --report # if assets/manifests changed
```

Report back with:
- Files touched
- Commands run + exit codes
- Agent log path + sprint/round entry written
- Any follow-ups / risks

Local Codex fallback remains active; no SDK receipt is applicable. Full QA and source freeze are required before expensive final W2 measurements. The current user request continues through W3–W10 and the safe dependency subset afterward.
