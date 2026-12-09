# Kingdom Quest Feature Audit — 2026-12-09 (Kingdom II campaign scout)

Produced by a read-only deep-audit agent (full read of quest.py, quest_chain.py, content defs, sim_engine wiring, AI decision stack, all five UI surfaces, adjacent systems, tests) against the working tree (wk151 + accepted W0–W2/W3-R2). Binding input for sprints wk165/wk166. Summary below; lifecycle walkthroughs retained in the session record.

## P0 — broken

1. **Ashwing chain stalls forever if the dragon dies out-of-phase.** Dragon spawns at scout completion and is a live enemy during PREPARE_HUNT; a kill before SLAY_ASHWING is current records nothing: no event hook (`quest_chain.py:1867` discards the bus), `_handle_blackbanner_defeat_event` filters to blackbanners_toll only (`1324-1326`), corpse culled (`sim_engine.py:1487`) so the liveness poll (`quest_chain.py:1931-1937`) returns False forever. Same pattern: guard/tower kills of Rusk/toll-taker (no ENEMY_KILLED hero-kill event, `combat.py:260-281`).
2. **Rescuer death permanently orphans a captured hero.** Rescue fails `hero_lost` (`quest_chain.py:911-914`); release happens only for completed/target_missing (`1644-1646`); re-offer requires the captive "killed" again (`336-355`) — impossible (captives damage-immune, `hero.py:581-582`). Captive becomes a permanent statue, no message, no timeout, no ransom.
3. **In-phase kill detection relies on an aliasing accident.** `system_ctx` is built before the dead-entity cull (`sim_engine.py:1276` vs `1487`) and the cull rebinds `self.enemies`, so `ctx.enemies` aliases the stale pre-cull list for the rest of the tick. Any refactor to in-place mutation or ctx rebuild silently breaks every SLAY/INTERCEPT completion. All chain tests mask it (corpses retained in hand-built ctx).

## P1 — janky / stally

4. **Zombie giver offers poison the post.** An offered chain lights `giver.is_open` (`sim_engine.py:1557-1559`); walk-up heroes stage a reward-0 simple-quest offer (`quest_offer.py:238-255`); mock declines (0 < 50) → **15-min decline cooldown** blocking later real quests + confusing "declined" banner; no-LLM mode accepts a no-op and heroes keep re-walking (~25s roll).
5. **One chain hijacks every hero.** `moment_quest_chain` fires for all non-fighting heroes while any chain is live (`decision_moments.py:250-311`), focus falls through to "any active chain" (`quest_chain_context.py:312-314`), fallback uses `quest_chains[0]` with no assignment check (`prompt_templates.py:124-177`), and it outranks post-combat-injured/shopping/idle (`decision_moments.py:449-461`). Non-assigned heroes orbit the fortress; the wounded get "continue".
6. **Two chains double-book one hero.** `_nearest_healthy_chain_hero` has no already-assigned exclusion (`sim_engine.py:959-973`).
7. **Stale phase target positions.** `_snapshot_target` reads spawn-time fact positions (`quest_chain.py:1220-1226`); `continue_phase` walks heroes there (`llm_bridge.py:153-180`) while targets roam; heroes arrive at empty ground and dither on the 8s moment cooldown. Tracker/ledger/radar show the same stale spot.
8. **Chain travel suppresses self-defense and survival reconsults.** Chain `visit_poi` legs are exempt from ambient self-defense (`movement.py:102-105`) and are committed destinations blocking consults mid-leg (`basic_ai.py:31-46`, `task_router.py:165-167`); `retreat_to_heal` only fires between legs.
9. **Accepted simple quests dangle forever.** Hunger can retarget a find_poi hero (`task_router.py:129-133`); re-pin exists only for raid_lair (`quest.py:332-369`); **no quest timeout exists** (`quest.py:218-264`); capture keeps `is_alive` True defeating the dead-hero check (`quest.py:239-241`). Escrow sits locked; tracker lies.
10. **Rescue/revenge offers wait forever, nearly invisible.** No offer timeout (`quest_chain.py:899-937`); '!' only lights for giver-launched chains (`sim_engine.py:939-944`); offered-banner copy claims "Herald's Post" for combat-spawned chains (`hud_notifications.py:105-106`).
11. **Ashwing without a dragon-cave POI spawns the dragon at the fallback target** (shrine/castle) (`quest_chain.py:239-244, 1716-1721, 1885-1908`); dragon cave is max-1 and placement-dependent (`poi_placement.py:30-32`).
12. **Ledger history vanishes at resolution.** Archive removes the chain from the only list the UI reads (`quest_chain.py:2026-2034`, `1016-1019`); the "Outcome:" rendering (`quest_view_panel.py:531-532,843-853`) is dead code; one 5.5s banner, silently dropped if queued >20s behind others (priority <3 age-out, `hud_notifications.py:144`; single shared slot, cap 4, wave toasts outrank, `hud_toasts.py:54-85`).

## P2 — polish / latent

13. Chains are free money — no escrow/launch cost (`sim_engine.py:975-1057`); D8 refund decision unimplemented for simple quests too.
14. `QUEST_HERO_RETURNED` consumed but never emitted (`events.py:35`, `hud_notifications.py:114-115`).
15. Stale-decision race at the giver: older in-flight decision consumed as the quest verdict, accept-biased (`llm_bridge.py:277-287`; partial mitigation `quest_offer.py:257-262`).
16. Revenge accept skips the boss-alive check when ctx is None (`quest_chain.py:627-635` vs `llm_bridge.py:358-363`) — dead-boss revenge pays 220g next tick (`935-936`).
17. BOSS_DEFEATED fact loses the killer — handler reads `hero_id`/`hero`; event carries `defeated_by_hero_id/_name` (`quest_chain.py:1320-1321` vs `boss_encounter.py:317-318`).
18. Unbounded growth: `chain.history` scanned per phase per snapshot (`quest_chain.py:1147-1203`); completed/failed lists grow forever (`2026-2034`).
19. Multiple open quests per giver possible; accept binds first, not the one shown (`quest.py:204-210`, `quest_offer.py:356-363`).
20. FAILURE_REASONS copy lacks hero_captured/target_missing/captured_target_missing (`hud_notifications.py:21-26`).
21. Event subscribers silently sandboxed (`events.py:121-125`) — a throwing chain hook silently disables defeat detection.

## UX gaps

1. No assignment visibility outside the modal (tracker shows no hero name; watch card/chat quest-blind; intent = `pursuing_quest_chain`).
2. No stall reason, ever — every stall reads as an eternal "Step 2/5".
3. No time/progress semantics — no ETA, per-phase elapsed, distance, "where is my hero", or click-to-center.
4. Chain management buried in the Create Quest modal; the Story Chains row is the debug-feeling launcher.
5. No player controls: no cancel/abandon UI (`abandon_chain` exists unused, `quest_chain.py:707-715`), no reassign, no ransom.
6. Reward clarity: chains don't show they cost nothing; Blackbanner/Relic have no special payoff (no reward_title/item facts in `_blackbanner_base_facts`, `quest_chain.py:1654-1702`).
7. Decline opacity: declined giver looks identical to open for 15 min.
8. One-at-a-time banner channel drops quest moments during combat noise.
9. Offered rescue/revenge chains nearly invisible (ledger-only).

## Test coverage

Strong unit coverage (wk126/138/141/142/143/146/147 suites; wk126 soak is the only realistic long-horizon test, simple quests only, with forced completion drives). ZERO coverage: chains via real `SimEngine.update` ticks (every chain test drives `QuestChainSystem.update` with a frozen hand ctx — masking P0#3); 30+ min multi-quest sessions; out-of-phase kills; guard/tower kills; rescuer-death orphan; zombie-giver interaction; accepted-quest distraction; no-LLM chain pursuit through the real task_router; banner-channel under load.

## Top 10 highest-leverage improvements (ranked, sized)

1. Event-driven defeat facts for every chain target + kill-time fact stamping (fixes P0 1/3 + P2 17) — S/M, 05/03.
2. Stall watchdog + phase/offer timeouts → `QUEST_CHAIN_STALLED{reason}` + auto-remediation (re-pin, refresh target, re-offer on hero_lost, release captive on rescue death) (fixes P0 2, P1 9/10) — M, 05/08.
3. Assignment discipline: one hero per chain; assigned-hero-only pursuit; assists opt-in low-priority; stop QUEST_CHAIN outranking post-combat-injured for non-assigned (fixes P1 5/6) — S, 06.
4. Live target positions refreshed per tick (fixes P1 7) — S, 05.
5. Kill the zombie giver-offer path (fixes P1 4) — S, 06.
6. Real quest journal panel (hotkey, outside the modal): active + resolved history, assigned hero, phase timeline, elapsed, stall reason, click-to-center, Abandon — M, 08.
7. Organic chain offers from POI discovery (W9 item; confirmed absent — `poi_interaction.py` has zero quest hooks) — M, 05.
8. Chain economics + payoffs: escrow/launch fee, D8 refunds, reward_title/item for Blackbanner + Relic, rescued-hero buff — S/M, 05.
9. Dedicated quest notification lane (never age out failures; reason-specific copy incl. hero_captured/target_missing) — S, 08.
10. Engine-level 35-sim-min chain soak through GameEngine with real combat/culls/captures + per-minute phase telemetry; assert no phase stuck > N min without a STALLED event — M, 11 (lands with the wk164 Playtest Lab).

## Verification of prior fixes

- W0 B1 (unassigned chain launch): **landed and works** (`sim_engine.py:959-973, 1007-1020` + ticking regression test).
- W0 Round D quest lifecycle toasts: **landed** (`hud_notifications.py`).
- W9 items: organic offers **absent**; deterministic pursuit **partial** (8s moment loop + fallback; misbehaves per P1 5); chain payoffs/titles **absent**; escrow/refund policy **absent**.
- Chains escrow nothing; simple-quest escrow always forfeits (D8 refund pending implementation).
