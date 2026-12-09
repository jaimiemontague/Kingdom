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
    "hero_died": "ui_error",
    "hero_level_up": "ui_confirm",

    "wave_incoming": "wave_horn",
    "wave_cleared": "wave_cleared",
    "boss_defeated": "boss_defeated",
    "castle_destroyed": "castle_destroyed",
    "quest_completed": "bounty_claimed",
    "quest_chain_completed": "lair_cleared",
    "quest_failed": "ui_error",
    "quest_chain_failed": "ui_error",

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
}
