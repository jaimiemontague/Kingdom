"""
Audio event → sound-key contract (single source of truth).

WK79: Lifted out of audio_system.py so any reader (audio_system, tools,
future contract unification) imports the canonical mapping from one place.
WK153 adds actual-hit/death routing and dedicated outcome/boss cues.
"""
from __future__ import annotations

# WK6: Canonical event name → sound key mapping (flat contract)
# WK6 Mid-Sprint: Expanded to cover more real-world actions
# This is the contract that Agent 14 and Agent 12 must align with.
# Uses flat keys: building_place, building_destroy, bounty_place, bow_release, ui_click, etc.
# Files are located at: assets/audio/sfx/{sound_key}.wav or .ogg
AUDIO_EVENT_MAP = {
    # Building events
    "building_placed": "building_place",
    "building_destroyed": "building_destroy",

    # Combat events
    "hero_attack": "melee_hit",
    "ranged_projectile": "bow_release",
    "enemy_died": "enemy_death",  # Universal actual death; reward events stay silent.
    "enemy_attack_landed": "hero_hit",  # Dispatcher restricts to damaged heroes.
    "hero_heal": "hero_heal",
    "lair_cleared": "lair_cleared",
    # wk178 (Jaimie: "a unique sound that only means the hero died"): a deep
    # two-strike church-bell knell (kingdom_wk178 original CC0), used for
    # nothing else. Was the generic ui_error beep.
    "hero_died": "hero_death",
    "hero_level_up": "ui_confirm",

    "wave_incoming": "wave_horn",
    "wave_cleared": "wave_cleared",
    "boss_defeated": "boss_defeated",
    "castle_destroyed": "castle_destroyed",
    "quest_completed": "bounty_claimed",
    "quest_chain_completed": "lair_cleared",
    "quest_failed": "ui_error",
    "quest_chain_failed": "ui_error",
    # WK166: quest-saga coverage. All cues reuse existing validated files.
    "quest_chain_phase_completed": "ui_confirm",
    "quest_chain_offered": "ui_confirm",  # soft gain + long cooldown (EVENT_* tables)
    # Pending upstream: Agent 05 (wk165) introduces QUEST_CHAIN_STALLED. Keyed
    # by event-name string so the mapping activates the moment the event lands;
    # until then it is inert (no producer emits this name).
    "quest_chain_stalled": "ui_error",

# Dragon-specific cues; the dispatcher selects generic boss keys separately.
    "boss_encounter_started": "dragon_roar",
    "boss_phase_changed": "dragon_phase",
    "boss_ability_telegraphed": "dragon_fire_telegraph",
    "boss_ability_resolved": "dragon_fire_impact",

    # Bounty events
    "bounty_placed": "bounty_place",
    "bounty_claimed": "bounty_claimed",

    # Economy/Shop events
    "hero_hired": "hero_hired",
    "purchase_made": "purchase",

    # POI discovery event (WK55)
    "poi_discovered": "poi_discovered",

    # UI events (optional, not visibility-gated)
    "ui_click": "ui_click",
    "ui_confirm": "ui_confirm",
    "ui_error": "ui_error",
    # wk14: interior building under attack (while player is in interior view)
    "interior_building_under_attack": "building_under_attack_rumble",
}

# Dragon event keys stay compatible; generic bosses have their own timbre.
GENERIC_BOSS_EVENT_MAP = {
    "boss_encounter_started": "boss_intro",
    "boss_phase_changed": "boss_phase",
    "boss_ability_telegraphed": "boss_telegraph",
    "boss_ability_resolved": "boss_impact",
}

# Two reserved channels bound overlapping stingers. A more important cue may
# replace the lowest-priority active cue; equal/lower priority waits for no one.
STINGER_PRIORITIES = {
    "wave_horn": 40, "wave_cleared": 50, "boss_intro": 60,
    "boss_phase": 65, "boss_telegraph": 70, "boss_impact": 60,
    "dragon_roar": 60, "dragon_phase": 65,
    "dragon_fire_telegraph": 70, "dragon_fire_impact": 60,
    "boss_defeated": 80, "castle_destroyed": 100,
    "hero_death": 75,  # wk178: rides a stinger channel (ducks ambient, never drowned)
}

# Applied by play_sfx as well as EventBus playback, so UI call sites share the mix.
SOUND_VOLUMES = {
    "ui_click": 0.6, "ui_confirm": 0.65, "ui_error": 0.7,
    "building_place": 0.8, "building_destroy": 0.9,
    "bounty_place": 0.75, "bounty_claimed": 0.8,
    "bow_release": 0.8, "melee_hit": 0.85, "enemy_death": 0.8,
    "lair_cleared": 0.9, "hero_hired": 0.75, "purchase": 0.7,
    "poi_discovered": 0.7, "building_under_attack_rumble": 0.65,
    "wave_horn": 0.8, "wave_cleared": 0.75, "boss_defeated": 0.8,
    "castle_destroyed": 0.8, "hero_heal": 0.55, "hero_hit": 0.75,
    "critical_hit": 0.8, "boss_intro": 0.7, "boss_phase": 0.75,
    "boss_telegraph": 0.7, "boss_impact": 0.7,
    "hero_death": 0.95,
}

# Sound cooldowns (milliseconds) to prevent spam
# Agent 14 will provide final values; these are Build A defaults
SOUND_COOLDOWNS_MS = {
    "building_place": 200,
    "building_destroy": 500,
    "bounty_place": 200,
    "bounty_claimed": 300,
    "bow_release": 150,
    "melee_hit": 100,
    "enemy_death": 200,
    "lair_cleared": 500,
    "dragon_roar": 2000,
    "dragon_phase": 1200,
    "dragon_fire_telegraph": 300,
    "dragon_fire_impact": 500,
    "hero_hired": 300,
    "purchase": 150,
    "ui_click": 100,
    "ui_confirm": 150,
    "ui_error": 200,
    "building_under_attack_rumble": 3000,  # wk14: throttle so not every frame
    "poi_discovered": 1000,  # WK55: brief cooldown for discovery chime
    "wave_horn": 2000, "wave_cleared": 2000, "boss_defeated": 2000,
    "castle_destroyed": 2000, "hero_heal": 350, "hero_hit": 150,
    "critical_hit": 150, "boss_intro": 2000, "boss_phase": 1200,
    "boss_telegraph": 500, "boss_impact": 500,
    "hero_death": 1500,  # several deaths in one beat toll once, not a jangle
}

# WK166 (Agent 14): Quest-saga routing. Quest events reuse generic UI/outcome
# cues, so each quest event owns a PER-EVENT cooldown bucket (keyed by event
# name, not sound key): a quest failure is never suppressed by a recent UI
# error beep, and quest_failed / quest_chain_failed resolving in the same beat
# both stay audible while repeats of the SAME event remain rate-limited.
# Values are wall-clock milliseconds (audio is presentation-only; see the
# WK129 note in audio_system.on_event).
EVENT_COOLDOWNS_MS = {
    "quest_completed": 500,
    "quest_chain_completed": 1500,
    "quest_failed": 700,
    "quest_chain_failed": 1300,   # distinct from quest_failed by design
    "quest_chain_phase_completed": 700,
    "quest_chain_offered": 6000,  # soft chime; combat-spawned offers cluster
    "quest_chain_stalled": 8000,  # watchdogs may re-emit; pending upstream wk165
}

# WK166: Per-event gain applied before SOUND_VOLUMES (offer chime stays soft).
EVENT_GAINS = {
    "quest_chain_offered": 0.55,
}

# WK166: Victory sting layered over the primary cue on REAL chain completions
# (payload carries chain_id; bare synthetic events keep single-cue semantics).
# The sting rides the reserved stinger channels (game/audio/stingers.py), so
# ambient ducks -6 dB while it plays and releases on completion. It shares the
# boss_defeated sound-key cooldown on purpose: an Ashwing kill plus its chain
# completion in the same beat resolve to ONE victory sting.
# Asset choice: boss_defeated.ogg (kingdom_wk153 CC0 pack) — no new assets.
EVENT_STINGER_LAYERS = {
    "quest_chain_completed": ("boss_defeated", 0.85),
}

# WK166: Reason-keyed replacement stings. A hero capture is a dramatic beat,
# not an error beep: the generic failure cue is REPLACED by a dark sting.
# Asset choice: boss_intro.ogg at -6 dB gain (kingdom_wk153 CC0 pack) — the
# darkest existing cue; a bespoke capture cue may later follow the
# assets/audio/third_party/kingdom_wk153/ provenance pattern. The sting uses
# the stinger channels (ambient duck) and the boss_intro sound-key cooldown
# bucket, so it never consumes the quest_chain_failed bucket above.
EVENT_REASON_STINGERS = {
    ("quest_chain_failed", "hero_captured"): ("boss_intro", 10 ** (-6 / 20)),
}

# WK166: Kingdom-level quest feedback is UI-tier — never fog-gated, even if a
# producer later attaches world coordinates to quest payloads.
ALWAYS_AUDIBLE_EVENTS = frozenset({
    "hero_died",  # wk178: a hero dying anywhere is always heard
    "quest_completed",
    "quest_chain_completed",
    "quest_failed",
    "quest_chain_failed",
    "quest_chain_phase_completed",
    "quest_chain_offered",
    "quest_chain_stalled",
})
