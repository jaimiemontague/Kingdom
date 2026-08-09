# WK150 — Unit/Building Clipping Findings

## Result

The full audit reviewed **400/400 screenshots** and confirmed clipping in **13 screenshots**.

- **12/13 confirmed screenshots** show the same persistent failure family at `temple_fervus`: Warrior Theron or Cleric Theron is physically inside the occupied footprint and appears through, under, or on top of the temple roof/billboard.
- **1/13 confirmed screenshots** shows Ranger Theron intersecting a farm's opaque crop cluster.
- All confirmed findings are class **P — physical footprint penetration**. No D, V, or persistent R finding was promoted without sufficient visual evidence.
- Confirmed copies are under `screenshots/clipping/`, numbered chronologically with 3–8 word descriptions. All 13 copies are byte-identical to their raw sources by SHA-256.

The dominant Fervus pattern is an evidence-backed symptom family, not a production-code diagnosis. The screenshots and ground-anchor telemetry strongly suggest that exterior movement allows these heroes deep inside the temple's occupied tiles, while its billboard-style presentation makes the penetration look like a unit standing on or emerging through a roof. The owning gameplay/graphics agents should diagnose the exact pathing-versus-compositing split in the next sprint.

## Audit contract and evidence

- Scenario seed: requested `3`, applied config seed `3`.
- Runtime: 24,000 fixed updates at 0.05 seconds = 1,200 simulated seconds.
- Fixture: 60 constructed buildings and 30 heroes; initial and final counts match.
- Required guild cohorts: 6 warriors, 6 rangers, 6 rogues, and 6 wizards; supplemental full-class coverage: 6 clerics.
- Capture: 400 native 1536×864 PNGs, 20 poses in each of 20 simulated minutes.
- Poses per minute: 8 normal compass views, 8 low district-sector views, 1 top overview, and 3 dynamic candidate views.
- Evidence integrity: all 400 raw hashes verified; manifest and CSV contain 19,467 matching candidate records.
- Review: every contact-sheet cell was inspected; 108 suspicious raw PNGs were opened at native resolution across the three reviewer ranges.

Primary artifacts:

- Raw screenshots: `docs/screenshots/wk150_unit_building_clipping_audit/raw/`
- Manifest: `docs/screenshots/wk150_unit_building_clipping_audit/manifest.json`
- Candidate table: `docs/screenshots/wk150_unit_building_clipping_audit/candidates.csv`
- Per-minute contact sheets: `docs/screenshots/wk150_unit_building_clipping_audit/contact_sheet_minute_01.png` through `contact_sheet_minute_20.png`
- Curated confirmed copies: `screenshots/clipping/`
- Research, camera design, clipping definitions, and ownership plan: `.cursor/plans/wk150_unit_building_clipping_audit.plan.md`

### Presentation limitation

This audit retained heightmapped/colored ground, every building, and every hero billboard. It suppressed nature scatter plus decorative tree/rock/grass and per-tile path/water meshes to avoid missing-model startup churn and remove non-building visual noise. The results cover **hero/building** interaction, not hero/nature-prop interaction. Hostile lairs, POIs, enemies, workers, and guards were also outside this stable fixture and need separate follow-up coverage.

### Candidate-metric limitation

`ground_anchor_signed_clearance_tiles` measures the hero's ground-contact point against a building's occupied tile rectangle. It is not a full unit-radius, mesh-volume, or silhouette-intersection test. Telemetry was used to prioritize review and corroborate visible failures, never as sufficient proof by itself.

## Clipping definitions used

- **P — physical penetration:** a non-inside-presentation unit ground anchor is inside occupied building tiles and the screenshot visibly shows body/feet entering solid building presentation.
- **D — depth/order failure:** camera-space depth says the unit should be in front/behind, but the renderer draws the opposite order.
- **V — visual-envelope intersection:** navigation is legal and depth order is correct, yet the core body visibly intersects a solid front-facing surface.
- **R — readability occlusion:** more than half the core body stays hidden for at least 0.5 simulated seconds without an approved visibility treatment.

The rubric was informed by authored RTS footprints, scalable crowd-routing/local-steering separation, foot-anchor sprite sorting, and gameplay-clarity practice documented in the [StarCraft II footprint guide](https://s2editor-guides.readthedocs.io/New_Tutorials/04_Data_Editor/073_Footprints/), [Age of Empires IV pathing talk](https://www.gdcvault.com/play/1028036/), [Riot's Swarm engineering write-up](https://www.riotgames.com/en/news/the-tech-behind-swarm), [Unity 2D sorting documentation](https://docs.unity3d.com/2018.3/Documentation/Manual/2DSorting.html), and [Riot's clarity principles](https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/).

## Confirmed screenshot catalog

### 1. Ranger clipping through farm crops

- Curated: `screenshots/clipping/1. Ranger clipping through farm crops.png`
- Raw: `shot_0260_m13_s00_priority_candidate.png`
- Time/camera: sim 13:00, tick 15,600, `priority_candidate`
- Unit/building: Ranger Theron (`wk150-ranger-04`) vs farm at grid (128,121), prefab render mode
- Screen location: just left of center
- Classification: **P / S2 / medium-high confidence**
- Evidence: the lower body and feet visibly enter the opaque crop cluster. The ground anchor is 0.20852 tile inside the farm footprint and is not an intentional inside-building presentation.

### 2. Cleric clips through Fervus temple

- Curated: `screenshots/clipping/2. Cleric clips through Fervus temple.png`
- Raw: `shot_0299_m15_s57_smallest_clearance.png`
- Time/camera: sim 14:57, tick 17,940, `smallest_clearance`
- Unit/building: Cleric Theron (`wk150-cleric-04`) vs `temple_fervus` at grid (130,117), billboard render mode
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: the core body emerges through/over the opaque temple roof while the ground anchor is 1.5 tiles inside the occupied rectangle.

### 3. Warrior buried in Fervus temple

- Curated: `screenshots/clipping/3. Warrior buried in Fervus temple.png`
- Raw: `shot_0300_m15_s00_priority_candidate.png`
- Time/camera: sim 15:00, tick 18,000, `priority_candidate`
- Unit/building: Warrior Theron (`wk150-warrior-03`) vs `temple_fervus` at grid (130,117), billboard render mode
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: the warrior core is swallowed by the roof/bar surface. The ground anchor is 1.08322 tiles inside; the adjacent angle separates this from ordinary behind-building occlusion.

### 4. Cleric stands through Fervus roof

- Curated: `screenshots/clipping/4. Cleric stands through Fervus roof.png`
- Raw: `shot_0319_m16_s57_smallest_clearance.png`
- Time/camera: sim 15:57, tick 19,140, `smallest_clearance`
- Unit/building: Cleric Theron (`wk150-cleric-04`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: the cleric visibly sits on/intersects the roof crest with a ground anchor 1.5 tiles inside.

### 5. Warrior clips under Fervus roof

- Curated: `screenshots/clipping/5. Warrior clips under Fervus roof.png`
- Raw: `shot_0320_m16_s00_priority_candidate.png`
- Time/camera: sim 16:00, tick 19,200, `priority_candidate`
- Unit/building: Warrior Theron (`wk150-warrior-03`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / medium-high confidence**
- Evidence: most of the warrior is hidden inside the temple surface; paired angle evidence shows penetration. Anchor depth is 1.08322 tiles inside.

### 6. Warrior appears atop Fervus temple

- Curated: `screenshots/clipping/6. Warrior appears atop Fervus temple.png`
- Raw: `shot_0338_m17_s54_dense_heroes.png`
- Time/camera: sim 16:54, tick 20,280, `dense_heroes`
- Unit/building: Warrior Theron (`wk150-warrior-03`) vs `temple_fervus` (130,117), billboard
- Screen location: upper-left of center
- Classification: **P / S1 / medium-high confidence**
- Evidence: the warrior is visibly planted on the opaque roof while its ground anchor remains 1.08322 tiles inside.

### 7. Cleric planted on Fervus roof

- Curated: `screenshots/clipping/7. Cleric planted on Fervus roof.png`
- Raw: `shot_0339_m17_s57_smallest_clearance.png`
- Time/camera: sim 16:57, tick 20,340, `smallest_clearance`
- Unit/building: Cleric Theron (`wk150-cleric-04`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: feet/lower body visibly intersect the roof crest; the ground anchor is 1.5 tiles inside and the unit is not in intended inside presentation.

### 8. Warrior swallowed by Fervus temple

- Curated: `screenshots/clipping/8. Warrior swallowed by Fervus temple.png`
- Raw: `shot_0340_m17_s00_priority_candidate.png`
- Time/camera: sim 17:00, tick 20,400, `priority_candidate`
- Unit/building: Warrior Theron (`wk150-warrior-03`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / medium-high confidence**
- Evidence: opaque temple presentation hides most of the core at a ground anchor 1.08322 tiles inside.

### 9. Cleric clips atop Fervus temple

- Curated: `screenshots/clipping/9. Cleric clips atop Fervus temple.png`
- Raw: `shot_0359_m18_s57_smallest_clearance.png`
- Time/camera: sim 17:57, tick 21,540, `smallest_clearance`
- Unit/building: Cleric Theron (`wk150-cleric-04`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: the cleric emerges from the temple roof/bar instead of remaining outside its occupied space; anchor is 1.5 tiles inside.

### 10. Cleric intersects Fervus temple roof

- Curated: `screenshots/clipping/10. Cleric intersects Fervus temple roof.png`
- Raw: `shot_0379_m19_s57_smallest_clearance.png`
- Time/camera: sim 18:57, tick 22,740, `smallest_clearance`
- Unit/building: Cleric Theron (`wk150-cleric-04`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: the core body crosses the opaque roof boundary with the ground anchor 1.5 tiles inside.

### 11. Warrior standing on Fervus roof

- Curated: `screenshots/clipping/11. Warrior standing on Fervus roof.png`
- Raw: `shot_0398_m20_s54_dense_heroes.png`
- Time/camera: sim 19:54, tick 23,880, `dense_heroes`
- Unit/building: Warrior Theron (`wk150-warrior-03`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / medium-high confidence**
- Evidence: the warrior sprite is visibly positioned on the roof crest; the corroborating ground anchor remains 1.08322 tiles inside.

### 12. Cleric buried through Fervus facade

- Curated: `screenshots/clipping/12. Cleric buried through Fervus facade.png`
- Raw: `shot_0399_m20_s57_smallest_clearance.png`
- Time/camera: sim 19:57, tick 23,940, `smallest_clearance`
- Unit/building: Cleric Theron (`wk150-cleric-04`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: the temple surface hides the lower core while the upper body emerges through the roofline; anchor is 1.5 tiles inside.

### 13. Warrior clips through Fervus roof

- Curated: `screenshots/clipping/13. Warrior clips through Fervus roof.png`
- Raw: `shot_0400_m20_s00_priority_candidate.png`
- Time/camera: sim 20:00, tick 24,000, `priority_candidate`
- Unit/building: Warrior Theron (`wk150-warrior-03`) vs `temple_fervus` (130,117), billboard
- Screen location: center
- Classification: **P / S1 / high confidence**
- Evidence: warrior torso/feet intersect the opaque temple roof at the final tick; anchor is 1.08322 tiles inside and the paired alternate view confirms the placement.

## Ambiguous and readability candidates not curated as clipping

Telemetry reported a ground-anchor overlap in 393 screenshots, but most candidate units were fully hidden or too entangled with transparent/billboard presentation to make a screenshot-only claim. Conservative review therefore left these unconfirmed.

Recurring groups:

- `temple_fervus`: shots 19, 39, 59, 79, 99, 119, 139, 159, 179, 199, 219, 239, 259, 279, 280, 291, 313, 350, 393 and related alternate views. Before minute 15, the target core is usually completely masked; later images listed in the confirmed catalog provide visible proof.
- `wizard_guild`: shots 38, 60, 118, 120, 160, 331, 391 and related views. Nearby units or prefab geometry prevent exact identity/depth adjudication.
- Houses: shots 40, 98, 153, 194–195, 214, 216, 240, 252, 254, 311, 316, 330–331, 333, 360, 369, 394. The target sprite generally cannot be separated from legitimate occlusion or surrounding structures.
- Farms: shots 78, 138, 169, 180, 200, 229, 369, 374, 380. These are shallow, too small, foliage-ambiguous, or fully hidden. Shot 260 is the single visually confirmed farm penetration.
- Other late candidates: shots 310, 350, 391, 393, 394. They remain ambiguous because core identity or camera-space ordering is unresolved.

No ambiguous item receives S1–S3 severity. A single still also cannot promote an R candidate without proving at least 0.5 seconds of persistent unreadability.

## Checksum map for curated copies

| # | SHA-256 |
|---:|---|
| 1 | `d5c8c5069d00c188c9fe28dcb1af927075b865164feaf4502379b5f94b3cbaa1` |
| 2 | `ec007f0ff1dbe0a5fee18c7169c070b03366208fafcab311284fc9b776a70b8c` |
| 3 | `157369cc914273b89df3564e6c50fffa043871ff31720d1ec6f092dfb71ea0e9` |
| 4 | `bc910185bff083a056a896d787332e2f9ddd207d4464989967027eed297f849f` |
| 5 | `f99fc3c1053ed9019a5fe6d401ee11b88a730539454d856f915cd80b32b98988` |
| 6 | `4c424e9edd7dc05f3e93e2145061de5b5d37311cc8fd969442f69041ad5ca802` |
| 7 | `f2c0fe09a51aa9589f4fdc7d54ec6a3b0dd2f5269ac67910e30e5b392545e4dc` |
| 8 | `4164a7228850b19996bb4547ab9b19c9cb1066145a25a52259820a6f247c6eee` |
| 9 | `32b634abb466e67d9e5261f6cf038f7b9649b53c0bd41f095ea39ef606398ec0` |
| 10 | `1eee516ed529dd8bdcb52b9702d413799f28ebf6bdecb862901fcfca277df554` |
| 11 | `0b8900c4d6eeebbc76376b623b84a69b024c6586ce0e2c999a6b5e0357ba4eda` |
| 12 | `b0e92d9dae33761a7b3c2c511ad0eacbd88325b26793917ac6d0298a82e82bf0` |
| 13 | `a8d81e0d2089c494d67ad556564cee0709f280ba23559985e42877e5f23145c3` |

## Verification status

- `python -m pytest tests/test_wk150_clipping_audit.py -q` → **10 passed**.
- `python tools/capture_clipping_audit.py --dry-run` → **PASS**, seed 3/3, B60/H30, 20 poses.
- Full capture finalizer → **PASS**, 24,000 ticks, 400 shots, stable fixture, valid hashes/candidate counts.
- `python tools/determinism_guard.py` → **PASS** inside the shared smoke run.
- `python tools/qa_smoke.py --quick` → **two frozen-tree runs exited 1**, each with 2,077 passed, 5 skipped, 1 xpassed and the same sole unrelated WK131 item-selling soak failure. Its immediate isolated rerun passed. No clean full-smoke PASS is claimed; a separate QA ticket is required for the repeatable suite-order failure.

No production clipping, pathfinding, depth-order, or occlusion code was changed in WK150. This report is the requested human review gate before any fix sprint begins.
