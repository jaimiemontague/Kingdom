# WK155 R3 — PM native still-series inspection (2026-12-09, DESKTOP-JS0N089 GPU)

Eight deterministic captures via `tools/run_ursina_capture_once.py` on the frozen combined R3 source (post 09/05/03 freeze, pre-commit), scenarios `ursina_melee_combat` (t=600/660/720), `ursina_cleric_heal` (t=400/460), `ursina_wizard_cast` (t=400/460), `ursina_guardhouse_arrows` (t=520). 3x nearest-neighbor crops (`crop_*.png`, `crop2_*.png`) used for unit-level review. Alignment/layering checked first per studio rule.

## Verdict: PASS (still-provable properties)

- **Committed-target facing**: Sir Aldric faces his goblin through the swing in all three melee frames; Magister Vael's hold pose faces his bolt's travel path. No away-facing fighters, no moonwalk stance.
- **Strike presentation**: warrior swing arc renders attached and directional; target goblin shows the W1 white hit-flash with impact spark at the landed moment; wizard "hold 5" casting pose held with staff tip glow while the projectile flies (explicit before-review item — confirmed); no merged-sheet spill or bow-wielding guards observed.
- **Heal beat** (cleric): Sister Mirelle → green bolt mid-flight → wounded ally with red HP bar; explicit before-review cleric item not fully provable from stills (her hold pose reads mostly frontal at this zoom) — noted as a WATCH item for any future sequence capture; headless strike-segment tests pin the suffix-then-idle behavior.
- **Projectiles**: guardhouse arrows directional with correct arrowheads, clear of geometry; wizard bolt directional.
- **Grounding/anchors**: all units foot-planted on terrain/tiles; no floating, no façade pinning, no building interpenetration in any frame.
- **Labels/bars**: names + HP bars above units, no overlap collisions in-frame; damage/heal numbers render near their sources (melee t600 wide frame).

## Not provable from stills (covered elsewhere)
Distance-driven gait / no-treadmill / shove-no-walk, facing dwell+deadband hysteresis, pause freeze, Collector phase continuity: pinned by Agent 09's 34 focused R3 render tests + Agent 11's locked-threshold after-measurements (M-arms). Quiet-stress raw p10 ≥ 40 runs separately in an idle GPU lane before W3 acceptance.
