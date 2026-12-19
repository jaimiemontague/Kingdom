# Audio Event Contract (WK6)

**Canonical event name → sound key mapping (flat contract)**

This document defines the contract between simulation events and audio file naming.
Uses flat contract keys for simplicity.

World SFX retain the explored-ground audibility policy: `UNSEEN` is muted,
`SEEN` and `VISIBLE` are audible. See the visibility section below.

## Event Types → Sound Keys

### Building Events

| Event Type | Sound Key | File Path | Position Field | Notes |
|------------|-----------|-----------|----------------|-------|
| `building_placed` | `building_place` | `assets/audio/sfx/building_place.wav` or `.ogg` | `x`, `y` | Building placement sound |
| `building_destroyed` | `building_destroy` | `assets/audio/sfx/building_destroy.wav` or `.ogg` | `x`, `y` | Building destruction/demolish sound |

### Combat Events

| Event Type | Sound Key | File Path | Position Field | Notes |
|------------|-----------|-----------|----------------|-------|
| `hero_attack` | `melee_hit` or `critical_hit` | `assets/audio/sfx/{key}.ogg` | `x`, `y` | Crit replaces the ordinary hit; zero actual HP loss is silent |
| `ranged_projectile` | `bow_release` | `assets/audio/sfx/bow_release.wav` or `.ogg` | `from_x`, `from_y` (or `to_x`, `to_y`) | Bow/arrow release sound (all ranged projectiles) |
| `enemy_died` | typed death vocal, else `enemy_death` | `assets/audio/sfx/{key}.ogg` | `x`, `y` | Universal actual death; `enemy_killed` reward events are silent |
| `enemy_attack_landed` | `hero_hit` | `assets/audio/sfx/hero_hit.ogg` | `x`, `y` | Only positive `applied_damage` on `target_kind=hero`; actual enemy attacks also own the typed attack vocal |
| `hero_heal` | `hero_heal` | `assets/audio/sfx/hero_heal.ogg` | `x`, `y` | Positive `applied_heal` only; nominal amount is legacy fallback |
| `lair_cleared` | `lair_cleared` | `assets/audio/sfx/lair_cleared.wav` or `.ogg` | (from lair_obj) | Lair cleared sound |

### Boss Encounter Events

Ashwing uses the existing boss lifecycle events with dragon-specific cue files.
These cues play only when `boss_type == "dragon"`; other boss types use dedicated
`boss_intro`, `boss_phase`, `boss_telegraph` and `boss_impact` cues respectively.
Boss events may provide a `position` tuple, which the audio gate treats as the world coordinate for visibility checks.

| Event Type | Sound Key | File Path | Notes |
|------------|-----------|-----------|-------|
| `boss_encounter_started` | `dragon_roar` | `assets/audio/sfx/dragon_roar.ogg` | Dragon reveal / roar cue |
| `boss_phase_changed` | `dragon_phase` | `assets/audio/sfx/dragon_phase.ogg` | Phase transition cue |
| `boss_ability_telegraphed` | `dragon_fire_telegraph` | `assets/audio/sfx/dragon_fire_telegraph.ogg` | Fire warning before damage |
| `boss_ability_resolved` | `dragon_fire_impact` | `assets/audio/sfx/dragon_fire_impact.ogg` | Fire impact / damage cue |

### Economy/Shop Events

| Event Type | Sound Key | File Path | Position Field | Notes |
|------------|-----------|-----------|----------------|-------|
| `hero_hired` | `hero_hired` | `assets/audio/sfx/hero_hired.wav` or `.ogg` | (from guild) | Hero hired sound |
| `purchase_made` | `purchase` | `assets/audio/sfx/purchase.wav` or `.ogg` | (optional) | Purchase/transaction sound |

### Bounty Events

| Event Type | Sound Key | File Path | Position Field | Notes |
|------------|-----------|-----------|----------------|-------|
| `bounty_placed` | `bounty_place` | `assets/audio/sfx/bounty_place.wav` or `.ogg` | `x`, `y` | Bounty placement sound |
| `bounty_claimed` | `bounty_claimed` | `assets/audio/sfx/bounty_claimed.wav` or `.ogg` | (from bounty) | Bounty claimed sound |

### UI Events (Not Visibility-Gated)

| Event Type | Sound Key | File Path | Position Field | Notes |
|------------|-----------|-----------|----------------|-------|
| `ui_click` | `ui_click` | `assets/audio/sfx/ui_click.wav` or `.ogg` | N/A | UI click sound (always audible) |
| `ui_confirm` | `ui_confirm` | `assets/audio/sfx/ui_confirm.wav` or `.ogg` | N/A | UI confirm sound (always audible) |
| `ui_error` | `ui_error` | `assets/audio/sfx/ui_error.wav` or `.ogg` | N/A | UI error sound (always audible) |

## Ambient Tracks

- **Build A**: Single neutral loop (cozy/peaceful tone)
- **Sound Key**: `ambient_loop`
- **File**: `assets/audio/ambient/ambient_loop.ogg` or `.wav`
- **Volume**: 0.4 (background only, never masks critical cues)

### wk14: Interior ambient (optional)

When the player enters interior view, `AudioSystem.start_interior_ambient(building_type)` is called. When they exit, `AudioSystem.stop_interior_ambient()` restores outdoor ambient. Track names are chosen by building type. The outdoor loop is paused on its reserved channel (0); an optional interior loop uses reserved channel 1. Missing optional tracks are remembered as absent for the audio session. Exiting resumes the same outdoor channel without restarting or decoding; no replacement interior loop is invented.

| Building type(s) | Track name | File (optional) |
|------------------|------------|-----------------|
| inn | ambient_inn | `assets/audio/ambient/ambient_inn.ogg` or `.wav` |
| marketplace | ambient_marketplace | `assets/audio/ambient/ambient_marketplace.ogg` or `.wav` |
| warrior_guild | ambient_warrior_guild | `assets/audio/ambient/ambient_warrior_guild.ogg` or `.wav` |
| blacksmith | ambient_blacksmith | `assets/audio/ambient/ambient_blacksmith.ogg` or `.wav` |
| temple_* | ambient_temple | `assets/audio/ambient/ambient_temple.ogg` or `.wav` |
| default (other) | ambient_interior_default | `assets/audio/ambient/ambient_interior_default.ogg` or `.wav` |

Volume for interior ambients: 0.35 (slightly below outdoor 0.4). All must be CC0 when added.

### wk14: Interior building-under-attack

| Event Type | Sound Key | File Path | Notes |
|------------|-----------|-----------|-------|
| `interior_building_under_attack` | `building_under_attack_rumble` | `assets/audio/sfx/building_under_attack_rumble.ogg` or `.wav` | Emitted when player is in interior view and the viewed building is under attack. Producer throttled to once per 3s (sim time), with a separate 3s presentation cooldown. CC0 rumble supplied in WK152. |

## WK61: Enemy-Type-Specific Sounds

Each enemy type has distinct attack, death, and ambient sounds, managed by
`EnemySoundManager` in `game/audio/enemy_sounds.py`. WK153 routes typed vocals
from `enemy_type` on `enemy_attack_landed` and universal `enemy_died`. Hero
attacks never trigger enemy attack vocals. Death vocals replace the generic
death sound when available; reward events never replay them.

### Enemy Attack Sounds (triggered on actual `enemy_attack_landed` events)

| Enemy Type | Sound Key | File Path | Volume | Notes |
|------------|-----------|-----------|--------|-------|
| Goblin | `goblin_attack` | `assets/audio/sfx/goblin_attack.ogg` | 0.80 | Battle cry / grunt |
| Wolf | `wolf_attack` | `assets/audio/sfx/wolf_attack.ogg` | 0.80 | Bark / snarl |
| Skeleton | `skeleton_attack` | `assets/audio/sfx/skeleton_attack.ogg` | 0.80 | Bone clash / rattle |
| SkeletonArcher | `skeleton_attack` | (shares skeleton) | 0.80 | Bow twang + bone rattle |
| Spider | `spider_attack` | `assets/audio/sfx/spider_attack.ogg` | 0.80 | Loud hiss / screech |
| Bandit | `bandit_attack` | `assets/audio/sfx/bandit_attack.ogg` | 0.80 | Shout / war cry |

### Enemy Death Sounds (triggered on universal `enemy_died` events)

| Enemy Type | Sound Key | File Path | Volume | Notes |
|------------|-----------|-----------|--------|-------|
| Goblin | `goblin_death` | `assets/audio/sfx/goblin_death.ogg` | 0.75 | Screech |
| Wolf | `wolf_death` | `assets/audio/sfx/wolf_death.ogg` | 0.75 | Whimper / yelp |
| Skeleton | `skeleton_death` | `assets/audio/sfx/skeleton_death.ogg` | 0.75 | Bone collapse |
| SkeletonArcher | `skeleton_death` | (shares skeleton) | 0.75 | Bone collapse |
| Spider | `spider_death` | `assets/audio/sfx/spider_death.ogg` | 0.75 | Squish |
| Bandit | `bandit_death` | `assets/audio/sfx/bandit_death.ogg` | 0.75 | Groan |

### Enemy Ambient Sounds (per-enemy random cooldown: 5-15 seconds)

| Enemy Type | Sound Key | File Path | Volume | Cooldown | Notes |
|------------|-----------|-----------|--------|----------|-------|
| Goblin | `goblin_ambient` | `assets/audio/sfx/goblin_ambient.ogg` | 0.35 | 5-15s random | Mumbling |
| Wolf | `wolf_ambient` | `assets/audio/sfx/wolf_ambient.ogg` | 0.35 | 5-15s random | Low growl |
| Skeleton | `skeleton_ambient` | `assets/audio/sfx/skeleton_ambient.ogg` | 0.35 | 5-15s random | Quiet clatter |
| SkeletonArcher | `skeleton_ambient` | (shares skeleton) | 0.35 | 5-15s random | Quiet clatter |
| Spider | `spider_ambient` | `assets/audio/sfx/spider_ambient.ogg` | 0.35 | 5-15s random | Soft chittering |
| Bandit | `bandit_ambient` | `assets/audio/sfx/bandit_ambient.ogg` | 0.35 | 5-15s random | Grumble |

### Enemy Sound Design Notes

- **Distance attenuation**: Volume scales linearly from 1.0 (at camera center) to 0.0 (at 1200px / ~37 tiles away).
- **Simultaneous cap**: Max 4 enemy sounds playing at once to prevent wall-of-noise.
- **SkeletonArcher** and **BanditLord** share sounds with their base types (Skeleton and Bandit respectively).
- **Ambient cooldowns** are per-enemy-instance with random jitter (5-15s) so enemies don't all vocalize at once.
- **All files are CC0** (OpenGameArt CC0 Collections, same pack as existing combat SFX).
- **Non-authoritative**: missing files cause silent no-op; never affects simulation.

---

## Cooldowns (milliseconds)

Default cooldowns (Build A):

- `building_place`: 200ms
- `building_destroy`: 500ms
- `bounty_place`: 200ms
- `bounty_claimed`: 300ms
- `bow_release`: 150ms
- `melee_hit`: 100ms
- `enemy_death`: 200ms
- `lair_cleared`: 500ms
- `hero_hired`: 300ms
- `purchase`: 150ms
- `ui_click`: 100ms
- `ui_confirm`: 150ms
- `ui_error`: 200ms
- `building_under_attack_rumble`: 3000ms (wk14)

## Visibility Gating (WK6 Mid-Sprint)

**Current audibility rule**: World events on `Visibility.UNSEEN` tiles are muted. Explored (`SEEN`) and visible tiles play. The old 2D viewport check was removed because it incorrectly rejected sounds under the Ursina camera; WK152 preserves that policy. Enemy vocalizations also retain their distance falloff.

**UI Events**: Always audible (not gated by visibility)

**Position Extraction**: AudioSystem extracts position from events in this order:
1. `x`, `y` (for point events)
2. `from_x`, `from_y` (for projectiles, use source)
3. `to_x`, `to_y` (for projectiles, use target if source not available)

If no position is found, event defaults to audible (better to play than miss).

## Implementation Notes

- AudioSystem maps event types to sound keys via `AUDIO_EVENT_MAP`
- Sound files are loaded from flat paths: `assets/audio/sfx/{sound_key}.wav` or `.ogg`
- Supports both .wav and .ogg formats (tries .wav first, then .ogg)
- Missing files are handled gracefully (no-op, no crashes)
- Cooldowns prevent audio spam
- All audio is non-authoritative (never affects simulation)
- Ambient starts automatically on game start (Build A)
- Viewport context updated each frame via `AudioSystem.set_listener_view()`

## For Agent 14 (SoundDirector)

Use flat filenames matching the sound keys:
- `assets/audio/sfx/building_place.wav` or `.ogg`
- `assets/audio/sfx/building_destroy.wav` or `.ogg`
- `assets/audio/sfx/bounty_place.wav` or `.ogg`
- `assets/audio/sfx/bounty_claimed.wav` or `.ogg`
- `assets/audio/sfx/bow_release.wav` or `.ogg`
- `assets/audio/sfx/melee_hit.wav` or `.ogg`
- `assets/audio/sfx/enemy_death.wav` or `.ogg`
- `assets/audio/sfx/lair_cleared.wav` or `.ogg`
- `assets/audio/sfx/hero_hired.wav` or `.ogg`
- `assets/audio/sfx/purchase.wav` or `.ogg`
- `assets/audio/sfx/ui_click.wav` or `.ogg` (optional)
- `assets/audio/sfx/ui_confirm.wav` or `.ogg` (optional)
- `assets/audio/sfx/ui_error.wav` or `.ogg` (optional)
- `assets/audio/ambient/ambient_loop.ogg` or `.wav`

## For Agent 12 (ToolsDevEx)

Validate that audio files match this flat structure in `tools/validate_assets.py`.

## Audio Settings (WK7/V1.3 Extension)

**Volume Controls (3 sliders)**:
- **Master** (default 0.8): scales **everything**
- **Music** (default 1.0): scales **ambient only**
- **SFX** (default 1.0): scales **SFX only**

**API**:
- `AudioSystem.set_master_volume(volume_0_to_1: float)` / `get_master_volume() -> float`
- `AudioSystem.set_music_volume(volume_0_to_1: float)` / `get_music_volume() -> float`
- `AudioSystem.set_sfx_volume(volume_0_to_1: float)` / `get_sfx_volume() -> float`

**Ranges**:
- 0.0 to 1.0 (0.0 = mute, 1.0 = full volume)
- **UI display**: 0–100% slider (UI converts to 0.0–1.0 for API)

**Effective volume formulas**:
- **SFX**: `final = master * sfx * per_sound_volume`
- **Music/Ambient**: `final = master * music * ambient_base_volume * duck_gain`

**Behavior**:
- Volume changes are immediate (no restart required)
- Volume is post-processing (applied at playback time, not during event emission)
- Volume does not bypass the existing fog gate described above
- UI sounds are exempt from fog gating but still respect master and SFX volumes
- **Persistence**: In-memory for Build A (per PM decision); file persistence may be Build B
- **Non-authoritative**: Volume settings are UI-only state; never affect simulation state or determinism

## For Agent 03 (Architecture)

Ensure all sound-worthy events include position fields:
- Point events: `x`, `y`
- Projectile events: `from_x`, `from_y` (and optionally `to_x`, `to_y`)
- Building events: `x`, `y` (world position, not grid)
- UI events: no position required (always audible)

## For Agent 08 (UX/UI)

**Audio Settings UI Contract**:
- Call `audio_system.set_master_volume(volume_0_to_1)` when slider changes
- Call `audio_system.get_master_volume()` to read current value
- Display 0-100% in UI (convert: `ui_value = api_value * 100`, `api_value = ui_value / 100`)
- Default slider position: 80% (0.8 in API)
- Volume changes are immediate (no apply button needed)


## WK152: cached ambience and event feedback

- Runtime ambient is `assets/audio/ambient/ambient_loop.ogg`: stereo 44.1kHz Vorbis, decoded once per AudioSystem session to the mixer PCM format. The 40 MB packaged WAV is replaced; the CC0 source recording is retained in the source pack.
- Mixer initialization requests 44.1kHz, signed 16-bit stereo, at least 24 channels. Channels 0 and 1 are reserved for outdoor/interior loops; WK153 reserves 2 and 3 for stingers, leaving at least 20 ordinary one-shot channels. Existing initialized mixers are preserved.
- Defaults are master 0.8, music 1.0, SFX 1.0. Outdoor effective gain is **0.8 × 1.0 × 0.4 = 0.32**. Master/music mute changes are applied before a paused outdoor channel resumes.
- Per-key SFX gains live in `SOUND_VOLUMES`; caller gain multiplies them, then master/SFX and presentation-only ±8% gain jitter. Channel-local gain avoids changing an overlapping copy of the same Sound.
- Enemy attack grunts have a separate 400ms wall-clock cooldown; hit effects retain their own 100ms cooldown. Audio uses a private presentation RNG and never draws from simulation/global RNG state.
- UI call sites use `play_sfx("ui_click")`, `play_sfx("ui_confirm")` and `play_sfx("ui_error")`; no rendering-time sounds.

| Event | Current sound key | Purpose |
|---|---|---|
| `hero_died` | `hero_death` | wk178 death knell (two-strike bell); always audible, stinger channel |
| `hero_level_up` | `ui_confirm` | Level feedback |
| `quest_completed` | `bounty_claimed` | Quest reward |
| `quest_chain_completed` | `lair_cleared` | Chain celebration |
| `quest_failed`, `quest_chain_failed` | `ui_error` | Failure feedback |
| `wave_incoming` | `wave_horn` | Incoming warning |
| `wave_cleared` | `wave_cleared` | Short fanfare |
| `boss_defeated` | `boss_defeated` | Longer victory resolution |
| `castle_destroyed` | `castle_destroyed` | Descending loss motif |
| Non-dragon `boss_ability_telegraphed` | `boss_telegraph` | Generic boss warning |
| `poi_discovered` | `poi_discovered` | Short discovery bell |

Dragon roar/phase/fire cues stay distinct. Event-bus cooldowns are wall-clock
based, allow the first event at time zero, and continue working while simulation
is paused.

## WK153: stingers, actual combat events and duck release

Audio remains a direct EventBus subscriber. Cosmetic ring overflow, projectile
expiry, repeated rendering, culling and fog/layer transitions never manufacture
audio events. The engine calls `update_presentation()` once per outer tick,
including pause and speed zero. Sound cooldowns and duck release use pygame wall
ticks, never the simulation clock.

Wave, outcome and boss lifecycle cues use two reserved channels (2/3), bounded
by priority. A higher priority cue replaces the lowest occupied priority; equal
or lower priority cues are dropped when both slots are occupied. Castle loss
has highest priority, then boss defeat, boss tells, phase/intro and waves. No
unbounded queue is created and ordinary combat/UI voices cannot steal stingers.

While at least one audible stinger actually plays, ambient gain is multiplied
by `10**(-6/20)` (about 0.5012), exactly once. The default outdoor gain changes
from 0.32 to about 0.1604, not repeatedly by 0.5 per overlapping cue. Completion,
playback failure or device loss restores the live master/music mix; a real-time
duration+100ms safety bound also releases stalled channels. Master/SFX mute
immediately mutes active stingers and removes their duck, while music mute stays
zero throughout. Interior entry/exit cancels active stingers and clears ducking
before the cached ambient channel is paused/resumed. No ambient re-decode occurs.

Short hero-hit, heal and crit cues use ordinary channels and never duck. Attack
grunts keep their separate 400ms cap. A crit replaces the ordinary hero hit cue;
an enemy attack grunt may intentionally accompany its hero-impact transient.
Typed death audio replaces the generic cue, under the existing 200ms death-cue
cooldown, so dense swarms remain bounded rather than playing every death at once.

New cues are original procedural CC0 audio, with the complete retained recipe
and provenance under `assets/audio/third_party/kingdom_wk153/`. Their mix levels
and cooldowns are canonical in `contract.py`. Device playback/gain/cache checks
verify mechanics; they are not a subjective listening approval.

## WK166: Quest saga cues (Agent 14)

Quest lifecycle events become audible payoffs. **No new assets** — every cue
reuses an existing validated file; the manifest and ATTRIBUTION.md are
unchanged. Canonical tables: `EVENT_COOLDOWNS_MS`, `EVENT_GAINS`,
`EVENT_STINGER_LAYERS`, `EVENT_REASON_STINGERS`, `ALWAYS_AUDIBLE_EVENTS`
in `game/audio/contract.py`.

| Event | Cue (file) | Channel | Cooldown (bucket) | Gain |
|---|---|---|---|---|
| `quest_completed` | `bounty_claimed.ogg` | ordinary one-shot | 500 ms (`quest_completed`) | 1.0 |
| `quest_chain_completed` | `lair_cleared.ogg` | ordinary one-shot | 1500 ms (`quest_chain_completed`) | 1.0 |
| `quest_chain_completed` + `chain_id` | **victory layer** `boss_defeated.ogg` | stinger (2/3), ducks ambient | 2000 ms (`boss_defeated` sound key, shared) | 0.85 |
| `quest_failed` | `ui_error.ogg` | ordinary one-shot | 700 ms (`quest_failed`) | 1.0 |
| `quest_chain_failed` | `ui_error.ogg` | ordinary one-shot | 1300 ms (`quest_chain_failed`, distinct from `quest_failed`) | 1.0 |
| `quest_chain_failed` with `reason="hero_captured"` | **dark sting** `boss_intro.ogg` (replaces the beep) | stinger (2/3), ducks ambient | 2000 ms (`boss_intro` sound key, shared) | 10^(−6/20) ≈ 0.501 (−6 dB) |
| `quest_chain_phase_completed` | `ui_confirm.ogg` | ordinary one-shot | 700 ms (`quest_chain_phase_completed`) | 1.0 |
| `quest_chain_offered` | `ui_confirm.ogg` (soft) | ordinary one-shot | 6000 ms (`quest_chain_offered`) | 0.55 |
| `quest_chain_stalled` | `ui_error.ogg` | ordinary one-shot | 8000 ms (`quest_chain_stalled`) | 1.0 |

Mixer discipline:

- **Per-event cooldown buckets.** Quest events share generic cue files, so the
  cooldown bucket is the *event name*, not the sound key. A real UI error beep
  never swallows a quest failure; `quest_failed` and `quest_chain_failed`
  landing in the same beat both play; repeats of the same quest event stay
  rate-limited. Non-quest events keep sound-key buckets (unchanged).
- **Quest cues never touch the grunt path.** They play on ordinary one-shot
  channels or the reserved stinger channels (2/3); `EnemySoundManager` is
  never invoked for quest events.
- **Ambient duck.** Victory layer and dark sting route through
  `stingers.play`, so the WK153 −6 dB ambient duck applies exactly once while
  a sting is audible and releases on completion/pause/mute — no new per-frame
  work (the existing `update_presentation()` poll covers them).
- **Same-beat dedup.** The victory layer shares the `boss_defeated` sound-key
  bucket: Ashwing's `boss_defeated` event plus `quest_chain_completed` in one
  beat yields one sting (plus `lair_cleared`). Likewise the dark sting shares
  `boss_intro`'s bucket and does **not** consume the `quest_chain_failed`
  bucket, so an unrelated chain failure shortly after a capture still beeps.
- **Victory layer requires a real chain payload** (`chain_id` present, as
  `QuestChainSystem._emit` always provides). Bare synthetic
  `{"type": "quest_chain_completed"}` events keep single-cue semantics
  (WK152 regression contract).
- **Never fog-gated.** Quest feedback is kingdom-level UI-tier; events listed
  in `ALWAYS_AUDIBLE_EVENTS` bypass the explored-ground gate even if payloads
  later gain world coordinates.
- Wall-clock cooldowns (WK129 rule); audio stays non-authoritative and reads
  nothing from the sim clock or sim RNG.

Asset choices (documented per handoff):

- Victory layer = `boss_defeated.ogg` (kingdom_wk153 CC0 procedural pack):
  the existing long victory resolution; layering it over `lair_cleared` makes
  chain completion read bigger than a single lair clear.
- Dark capture sting = `boss_intro.ogg` at −6 dB (same pack): the darkest
  existing cue; reduced gain reads as ominous rather than "boss incoming". A
  bespoke capture cue may later be synthesized following the
  `assets/audio/third_party/kingdom_wk153/` provenance pattern (ATTRIBUTION +
  manifest + validate_assets mandatory if so).

**Pending upstream (wk165, Agent 05):** `QUEST_CHAIN_STALLED` is being
introduced in parallel. The `"quest_chain_stalled"` mapping is keyed by
event-name string and is inert until that event lands; if Agent 05 ships a
different event-name string, update `AUDIO_EVENT_MAP`, `EVENT_COOLDOWNS_MS`
and `ALWAYS_AUDIBLE_EVENTS` to match.

Unmapped on purpose (silent): `quest_started`, `quest_offered`,
`quest_declined`, `quest_chain_accepted`, `quest_chain_phase_started`,
`quest_hero_returned` — acceptance/phase-start beats are covered visually by
the wk166 Journal/notification lane; adding cues there risks chime fatigue.
