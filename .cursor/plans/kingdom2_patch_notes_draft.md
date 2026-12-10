# Kingdom — Expansion Update: Patch Notes (DRAFT, no version assigned)

Player-facing summary of the 2026-12-09 campaign (wk152–wk167 content, cumulative with the October entertainment waves). Written in Steam-notes style for Jaimie to use whenever a release is cut; per standing policy no version number is claimed here.

## The World
- The kingdom finally looks like a place: sunlit rolling terrain with real hills (a long-standing bug silently flattened the whole world on some Windows machines — fixed for good), distance haze, a sky and horizon instead of a void, and fog of war in a moody blue-slate.
- The forests are green. (The asset pack's pines were literally authored teal. We graded every tree — including the sneaky ones that hid their color in vertex data.)
- Dirt roads with scattered stones replace the floating stone hexes; worn ground rings the town; shorelines get sand; each biome has its own trees, rocks and doodads.
- Lakes are real water now — ripples, depth tint, shore foam — in a single draw call.
- Every monster lair has its own look: goblin camp, wolf den, skeleton crypt, spider nest, bandit camp. Guilds got identity props (battlements, banners, obelisks), houses come in variants, and the windmill ruin no longer floats into the ground.
- All of it is FASTER than before: the stress-case frame floor went UP with everything enabled.

## Quests, finally worth funding
- Quests and story chains can no longer die silently. Every lifecycle beat — offered, accepted, phase complete, stalled, completed, failed — has a banner, a sound, and a reason. Failures name the hero and the cause.
- A real Quest Journal (J): active quests with assigned hero, live objective, per-phase timers and stall reasons; offered quests; a Chronicle of recent deeds. Click a hero to jump to them. Abandon with a confirm click.
- Chains progress reliably with the built-in AI — no external service required. Assigned heroes pursue their own quest (and ONLY their own quest; the whole kingdom no longer dogpiles one bandit fortress).
- Discovering a bandit fortress, dragon cave or ancient ruins now offers the matching story chain at your Herald's Post — adventure emerges from exploration instead of a menu.
- Story chains cost an escrow to launch; no-fault failures refund half (a destroyed quest giver, a target someone else cleared, an expired offer). A dead hero still forfeits.
- Captured heroes can always be saved or mourned — rescues re-offer once if the rescuer falls, and captives walk home if all else fails. No more statues.
- Payoffs: titles ("Bane of Blackbanner"), a Relic blessing, a rescued hero's gratitude buff — worn visibly under hero nameplates.
- Heralds' quest-givers no longer poison themselves with phantom offers and bogus 15-minute cooldowns.

## You are the Sovereign
- Typed bounties: arm a bounty and click a discovered lair to order an ATTACK, or a threatened building to order a DEFENSE — with live cost preview and honest ineligibility reasons. Reward tiers ($25/$60/$150) are a visible picker now.
- Bounties expire after six minutes with a half refund; exploring already-seen ground pays half.
- Your first decree: CALL TO ARMS (C). When enemies threaten, raise the banners — defenders respond in under half a second instead of wandering over eventually.
- Upgrade your Castle ($500/$1000): more guilds, more temples, honor guards, a bigger workforce.
- Set your tax stance: Low, Normal, or High.
- Watch your money work: income per minute and pending-tax readouts in the top bar, and a +$N coin toast every time a collector delivers.

## A session has a shape
- The opening breathes: lairs wake in sequence (2:00–4:20) instead of all at once, and the first-wave warning gives you ~25 seconds instead of 10.
- Raids arrive as columns from a direction — and the HUD tells you which ("Wolf Pack attacks from the NORTH-EAST!") with a radar arrow.
- The Goblin Warchief's rally actually re-arms (three waves of reinforcements, not one). Bosses are distinct: generic Bandit Warlords roam; Rusk Blackbanner appears only in his own story. The Demon Overlord telegraphs his ground slam like everyone else.
- From minute 10 the horde toughens (HP ramp) and new lairs can grow back far from your walls — announced, and bounty-able.
- Defeat means something: a full defeat screen — time survived, heroes lost by name, bosses slain, taxes collected, your quest chronicle — and RESTART actually works (provably identical to a fresh launch).
- Castle alarms at 50% and 25% HP, click-to-center pings, and a proper boss health bar with phase pips.

## A fair first ten minutes
- New players start paused on a welcome card with a difficulty choice (Easy is recommended for a first game) and three lines of real advice.
- Royal Objectives: a five-step starter checklist that tracks what you actually do.
- A persistent "Hire heroes (H) — $100" nudge before the first wave, truthful building descriptions in the catalog, and under-strength warnings on story chains ("3 heroes recommended — you have 1").

## Feel & fixes
- RTS-grade camera: edge scrolling and WASD share one smoothed, yaw-aware pan; zoom eases toward your cursor with no dead wheel steps; Space glides to your castle; double-click follows a hero until you pan away.
- Clicking a moving hero works — picking uses exactly what's drawn on screen, prefers heroes in a pile, and can't select units hidden by fog or walls.
- Units plant their feet (no more moonwalking or treadmill strides), face what they fight, and swing readable, class-specific attacks. Crowds stopped vibrating.
- Heroes consume their errands instead of flickering between "moving" and "idle" sixty times a second at a doorstep.
- The debug frame-time panel no longer ships on-screen (F2 brings it back).
- Quest, combat, and UI sounds got a full pass: victory stingers, capture stings, per-event cooldowns so alarms never machine-gun.

## For the curious
Determinism-first engineering continues: every change above passed a byte-exact 300-tick replay digest, full-suite gates, and where it mattered, 35-sim-minute instrumented soak tests across seed matrices. The new in-house "Playtest Lab" runs entire unattended sessions and files timestamped reports on whether the game is actually fun — several of this update's fixes came straight from its findings.
