# Kingdom Pilot — Claude plays the game like a human (roadmap)

Owner: Jaimie (Sovereign). Orchestrator: Claude main session. Created 2026-12-10 (wk170+).

## Why
Sim-level tests cannot catch interface truth: the wk170 hero click-select regression (broken since the WK156 camera rework, root cause dating to WK61) shipped invisibly because nothing in the gate *clicks*. The fix was verified by launching the real game and injecting clicks (0/6 → 6/6). This roadmap generalizes that into a standing capability: Claude plays Kingdom the way a human does — reads rendered frames, points and clicks, uses hotkeys, no sim-state access while playing — and turns felt-play into prioritized fixes.

## Phases

| Phase | Deliverable | Acceptance | Status |
|---|---|---|---|
| **P0 Cockpit** | `tools/human_playtest/` bridge: real game boots with attach-from-outside input/capture bridge; `pilot.py` client (`frame`, `move/click/drag/wheel/key`, `step`, `status`, `quit`); step + realtime pacing; offscreen default, `--windowed` to watch; fixed resolution; no-cheat boundary (pixels/cursor/clocks only) with separate `referee.jsonl`; `PILOT.md` manual incl. full human control scheme; `--selftest` | Scripted smoke passes: boot → frame → click hero found in PNG → frame shows selection → hotkey → frame reflects it → clean quit. Zero edits to game/, ai/, config.py | **DONE 2026-12-10.** Built by Opus agent, verified by orchestrator: selftest 13/13 exit 0 (independent re-run, session `docs/screenshots/human_playtest/20261210_164620_step_selftest/`); orchestrator visually confirmed hero-panel-after-click (`20261210_163503_step_smoke2/frames/frame_0005.png`) and pause-widget flip (`frame_0006` zoom crop). Full play smoke incl. build guild, hire via H, double-click follow, bounty placement (`20261210_163921_step_newgame/`). Zero game-code edits confirmed via git status. |
| **P1 First contact** | Claude plays short step-mode sessions; First-Contact UX report (discoverability from screen+manual alone, click-target sizes, missing feedback); cockpit calibration fixes | Report in this file with frame evidence; top-3 UX tickets filed | **FIRST SESSION DONE 2026-12-10** — report below (two lives, 27 frames, session `20261210_171617_step_p1_first_contact`). Cockpit needed zero calibration fixes. Further P1 sessions (lair hunting, mid-game, build-out) pending. |
| **P2 Full sessions** | Complete session start→win/loss/25:00 in realtime; difficulty read per difficulty; "is it fun / where's friction" report | One report per difficulty with timestamped frames; verdicts Jaimie can act on | pending |
| **P3 Perceptual gate** | Selftest grows into a perceptual smoke: boot → build via UI → place bounty via UI → select hero → change speed, all through pixels; runs per-wave like qa_smoke | Gate wired into wave convergence checklist; catches click/HUD-class regressions automatically | pending |
| **P4 Difficulty probes** | Pilot plays N sessions across difficulties/seeds; referee log scores survival time, gold curve, APM; trend summary | Tuning verdicts shipped with felt-play evidence attached | pending |
| **P5 Hotseat (stretch)** | `--windowed` co-play: Jaimie watches live; optional human-replay capture to compare human vs pilot behavior | Jaimie has watched one live pilot session | pending |

## P0 build findings (2026-12-10) — first UX tickets, found by the pilot through play
1. **No placement preview in the 3D renderer** — building placement is blind (preview exists only in the 2D renderer). P1 ticket.
2. **Esc while placing opens the pause menu** despite the hint saying "ESC: cancel". P1 ticket.
3. **Hotkeys leak through the pause menu** — typing in it toggled Camera Lock (L/U/Home still fire). P1 ticket.
4. **Welcome card wording** — "press H ($100 at a guild)" reads as "build a guild first", but H works immediately; the pilot built an unneeded guild. P1 ticket (copy fix).

Cockpit quirks documented in PILOT.md: `step 2` at Normal gives 19 ticks (use `40t` for exact); bridge rests on private seams (`run_frame`, `tick_simulation`, `Ursina` name) — selftest is the guard; `text` assumes US layout; windowed mode may steal focus; every boot regenerates 4 untracked `.bam` caches under models_compressed/ (decide: gitignore vs commit — ticket).

## P1 session 1 — first-contact report (2026-12-10, orchestrator as pilot)

Session `docs/screenshots/human_playtest/20261210_171617_step_p1_first_contact/` (27 frames, step pace, Normal, default new game, eyes-only). Two lives.

**Life 1 — played by the game's own book.** Hired exactly 3 heroes (the Royal Objective's number), placed a Marketplace, let the 0:30 Goblin Warband come. **THE KINGDOM HAS FALLEN at 0:47** — all 3 warriors dead, castle destroyed (frame_0013). The defeat screen is excellent (named casualties, stats, "Restart founds a new kingdom").

**Life 2 — informed play.** 7 immediate hires + $60 rally bounty at the castle gate during the warning: all 7 dead by 1:05, Warchief at ~half (frame_0023). Saved only by a 10-warrior panic buy; banner down ~1:20, mop-up by 1:37 (frame_0026/0027). **Total: 17 hires, 9 dead, ~$1,760 of the opening $2,100 spent on bodies inside 90 seconds.**

**Felt-difficulty verdict (Normal, first minute):** the 0:30 warband is tuned for roughly the wk137 test's H=10 standing army, but the tutorial objective tells a new player to hire 3 — the opening teaches you to lose, and recovery is a wallet gate, not a skill gate. This is live ammunition for the open pacing decision (audit P0 #1); sacred tuning stays frozen — Jaimie rules.

**UX findings (frame-evidenced):**
1. **No bounty flag visible after placement** (frame_0019) — can't confirm the rally point exists or where it is. HIGH.
2. **Duplicate hero names** — three Novas in one batch (frame_0017), a second Cedric and two Brocks after the panic buy (frame_0026). Identity confusion for an indirect-control game. HIGH.
3. **Placement moment shows nothing** at the click point for the first seconds (frame_0007) — combined with the ticketed no-preview issue, the player doubts the purchase went through.
4. **Boss bar gives no location** — "The Goblin Warchief – War Banner" never says where the chief or banner is; found them by watching heroes cluster (frame_0021).
5. **"Post a bounty on a lair (B)" ticks for any bounty** — mine was on bare ground (frame_0027). Loose check or wrong copy.
6. **Hire flow is opaque** — no class choice, no spawn-point cue, castle-only warriors; welcome card implies a guild is required (already ticketed).
7. Minor: world behind the welcome card is pitch black (frame_0001); "N inside" dwelling labels read as clutter mid-fight.
8. **Positives:** INCOMING banner timing, bounty tier chips + "Visible ground — reduced payout" tooltip, objective/level-up toasts, fog reveal, defeat screen, hover ring, step-pace zoom feel.

## P2 progress — session 3 "doctrine ride" (2026-12-10 evening, FULLSCREEN, on wk172 hardened build)

Session `docs/screenshots/human_playtest/20261210_200520_step_p3_doctrine/` (33 frames; Jaimie watched live on the fullscreen mirror). Played his doctrine: hire relentlessly, rebuild, Herald's Post right after the warband.

**Difficulty verdict (the wk172a slope, felt):** warband still costs ~19 hires/$1,900 (constant across sessions — it's the entry fee). First war party hit AT 3:00 exactly as the Post's stakes went in; enemy count never dropped below ~18 again (18→31→42→45→54→55→51 across minutes 3–11, wave 6 by 9:00). A doctrine player (28 hires total) *thrives*: kingdom intact at 11:00, income peaked +$774/min, stash $1,776, auto-grown town (9 windmills, its own ranger guild). "Constant stream, wave-like" = delivered; recruiting+rebuilding = mandatory and sufficient. Normal now plays like a war economy.

**Quest flow (Jaimie's ask):** Herald's Post survived this time (built inside the patrol ring; chipped 200→84 because the war parties' objective picker CHOSE the Post — referee shows `objective_type: "herald_post"` on skeleton + wolf parties; the quest board itself becomes a siege target, great drama, worth a design look). Created **Raid Lair → Wolf Den, High $280**: `quest_offered` → `quest_started` hero Aldric within 8 sim-s. At session end Aldric was alive, Level 4, mid-march ~45 tiles from the den. Heroes autonomously seek Post work ("Any work at the Herald's Post?" bark).

**New bugs/findings (frame/referee-evidenced):**
1. **Create Quest target row displays the candidate but isn't selected** — Create fails with red "Pick a target." until the row is clicked (frame_0023). UI bug.
2. **Placement failure feedback is split**: no-funds toasts "Not enough gold!" (frame_0014), blocked-spot fails SILENTLY with mode still armed (frames 0011/0014 vs session-2). Needs a "blocked" toast/sound.
3. **"Survive the Goblin Warband" objective never ticks** — all three sessions, including after the banner died. Bug.
4. **Stash-vs-gold starvation moment**: $585 stash while $117 spendable nearly cost the Post placement window; the tax collector's delivery cadence is now a real pacing lever — consider HUD emphasis.
5. Hire pool diversifies via auto-grown guilds (late hires were L6–8 RANGERS — also explains Jaimie's session-2 "few rangers"); verify hire-level scaling is intended (L8 at minute 11 reads hot).
6. wk172b visually confirmed in play: goblins stand AT walls to swing; wolves/skeletons march in packs to named objectives.

## Sovereign rulings 2026-12-15 (Jaimie)
1. **Tutorial objective says 12** — "Hire 3 heroes" → "Hire 12 heroes". The 0:30 warband itself stays frozen.
2. **Music is OK for now** — no music work; closed until he reopens it.
3. **Enemy limit → 120** — `MAX_ALIVE_ENEMIES` 80 → 120 (global). Wave-overflow peak moves 120 → 180; perf-gated by the orchestrator at real conditions before it ships.
4. **Herald's Post is not an enemy objective** — war parties must not pick it.
5. **Older items parked, undecided** ("not sure"): warband toll band (ledger #7), H6 lever, camera feel-pass, audio audibility pass, LLM provider choice. Do not act on these; do not re-ask every session.
6. **Mandate:** work autonomously for hours; spare compute may be spent. Campaign below.

## The Pilot Campaign (2026-12-15 →) — play → fix → re-play until it converges

**Objective:** every difficulty is played start-to-finish by a pilot, every bug the pilots find is fixed and confirmed by re-play, and the perceptual smoke stands as a per-wave gate. Done = two consecutive pilot rounds across Easy/Normal/Hard that surface no new HIGH finding.

**Loop (one round ≈ 1–2 h, repeats without check-ins):**
1. *Fleet plays* — parallel pilot agents (one per difficulty; later × seeds × doctrines) on a clean checkout of the last pushed commit (`%LOCALAPPDATA%\Kingdom\play_checkout`, outside OneDrive), offscreen, step pace, eyes only. Each writes a report with frame paths.
2. *Orchestrator triages* — opens the cited frames, dedupes against the ticket list, ranks, splits into file-disjoint lanes.
3. *Fix lanes* — parallel Opus agents in the main tree, DO NOT COMMIT, focused tests + cockpit before/after frames.
4. *Gate* — orchestrator alone: diff review, `qa_smoke --quick`, digest exact, perceptual smoke, FPS stress when perf-relevant (GPU idle), own look at the screenshots.
5. *Commit WK-named, push, fast-forward the play checkout,* next round re-plays the fixed flows first.

**Order of work:** wk173 fix wave (in flight) → P3 perceptual smoke gate → fleet round 1 (Easy/Normal/Hard full sessions = P2) → fix wave → fleet round 2 … → P4 scored multi-seed probes once rounds go quiet.

**Runs without Jaimie:** anything inside the rulings above and the hard rules below. **Parks for Jaimie (work continues around it):** any change to frozen tuning, a digest re-baseline, the parked older items, new content/art direction. Parked questions accumulate in "Decisions waiting" at the bottom of this file, not in chat.

### wk173 fix wave (dispatched 2026-12-15)
| Lane | Tickets |
|---|---|
| Sim | Herald's Post not a raid objective; enemy cap 120; unique hero names (RNG stream unchanged); hire-level scaling investigation (report only) |
| Objectives & onboarding | Hire 12; "Survive the Warband" never ticks; bounty-on-a-lair ticks for any bounty; welcome card copy; boss bar locator |
| Input & modals | Create Quest target row not selected; blocked placement silent; Esc-while-placing opens pause menu; hotkeys leak through modals |
| 3D placement feedback | placement ghost in 3D; bounty flag visible; construction site visible at second 0 |

## Known gaps / tickets feeding this roadmap
- Hard difficulty raider pressure is capped by global `MAX_ALIVE_ENEMIES = 80`; raising it needs a per-difficulty ceiling in SimEngine (Agent 03 lane) + a perf pass (Agent 10 lane) before hard can exceed ~80 live enemies. (From wk170 lair crank report.)
- Pilot coverage gaps to audit in P1: edge scrolling, drag-select (if any), any input a human has that the bridge can't send.
- FPS watch: the crank concentrates 55–65 raiders in the town view; dense-melee-at-one-building is the stress case captures/soaks should frame.

## Goal prompt (copy-paste; set as the standing goal)

```text
GOAL: Kingdom Pilot — Claude plays the game like a human.

Mission: operate the human-parity playtest loop for Kingdom (repo:
C:\Users\Jaimie\OneDrive\Documents\Kingdom). Claude experiences the game
exactly as a player does — reading rendered frames, pointing and clicking,
using hotkeys, with no sim-state access while playing — then converts what
it feels into prioritized fixes, implemented by delegated agents and
shipped behind the standard gates.

Roadmap & live status: .cursor/plans/pilot_cockpit_roadmap.plan.md
(phases P0–P5 + "The Pilot Campaign" loop and the 2026-12-15 rulings).
Operating manual: tools/human_playtest/PILOT.md.
Run the campaign loop round after round without checking in: fleet plays
on the clean checkout -> triage -> parallel fix lanes -> gate -> commit,
push -> re-play. Stop only when two consecutive fleet rounds across
Easy/Normal/Hard surface no new HIGH finding, or a hard rule blocks every
remaining item. Park Sovereign-only questions in the roadmap's "Decisions
waiting" list and keep working around them. Keep the status table honest —
update it only with outcomes that have actually happened, with evidence
paths.

The loop (every session):
1. Launch the cockpit (step mode until competent, then realtime).
   SDL_AUDIODRIVER=dummy — all testing is silent; --audio only if Jaimie asks.
2. Play with eyes only: frames + PILOT.md + what's on screen. The referee
   log is post-game scoring material, never consulted mid-play.
3. Write the playtest report into the roadmap file: what was unclear, what
   was hard to click, what felt dead or overwhelming, difficulty verdict —
   each claim with a frame path.
4. Turn top findings into tickets; delegate implementation to subagents
   (Opus 5.5, xhigh; prompts say DO NOT COMMIT); the orchestrator reviews
   diffs, gates (qa_smoke --quick; validate_assets if assets changed; FPS
   stress if perf-relevant; personally reviews screenshots), commits with
   WK-named messages, pushes.
5. Re-play to confirm the fix changed the felt experience, not just the code.

Hard rules: determinism boundary is sacred (no wall-clock/global RNG in sim;
WK67 digest 41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907
stays byte-identical unless Jaimie authorizes re-baseline). Sacred tuning
(0:30 Goblin Warband, LAIR_OPENING_*, wk137 bands) stays frozen pending
Jaimie's verdicts. Venv python only (.venv\Scripts\python.exe). OneDrive git
care: stage by explicit pathspec, never gc/fsck/repack, push --no-thin.
Never report something as played, fixed, or green without the artifact that
proves it.

Success: the perceptual smoke (P3) runs as a standard per-wave gate; Claude
has produced a full-session felt-difficulty report for every difficulty
(P2/P4); Jaimie gets a trusted felt-play verdict alongside every tuning
change.
```

## Decisions waiting (Sovereign-only; work continues around these)
- Parked 2026-12-15, undecided: warband toll band (ledger #7), H6 lever, camera feel-pass, audio audibility pass, LLM provider choice.
