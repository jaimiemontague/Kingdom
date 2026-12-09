"""
Ambient playback (WK79 extraction from audio_system.py).

Functions take the owning AudioSystem as `audio`. Outdoor and interior loops
use separate reserved channels, and decoded tracks live for the audio session.
"""
from __future__ import annotations

from typing import List, TYPE_CHECKING

import pygame

from game.audio import sfx_cache, mixer_volume, stingers

if TYPE_CHECKING:
    from game.audio.audio_system import AudioSystem


# wk14: Interior ambient (per-building-type loops when player is in interior view)
_INTERIOR_AMBIENT_MAP = {
    "inn": "ambient_inn",
    "marketplace": "ambient_marketplace",
    "warrior_guild": "ambient_warrior_guild",
    "ranger_guild": "ambient_interior_default",
    "rogue_guild": "ambient_interior_default",
    "wizard_guild": "ambient_interior_default",
    "blacksmith": "ambient_blacksmith",
    "temple_agrela": "ambient_temple",
    "temple_dauros": "ambient_temple",
    "temple_fervus": "ambient_temple",
    "temple_krypta": "ambient_temple",
    "temple_krolm": "ambient_temple",
    "temple_helia": "ambient_temple",
    "temple_lunord": "ambient_temple",
}


def _load_track(audio: "AudioSystem", track_name: str):
    """Decode once per audio session, including remembering absent optional tracks."""
    if track_name not in audio._ambient_cache:
        ambient_dir = sfx_cache._assets_dir() / "ambient"
        track_file = ambient_dir / f"{track_name}.ogg"
        if not track_file.is_file():
            track_file = ambient_dir / f"{track_name}.wav"
        sound = None
        if track_file.is_file():
            try:
                sound = pygame.mixer.Sound(str(track_file))
            except Exception:
                pass
        audio._ambient_cache[track_name] = sound
    return audio._ambient_cache[track_name]


def _channel_action(channel, action: str) -> bool:
    if channel is None:
        return False
    try:
        getattr(channel, action)()
        return True
    except Exception:
        return False


def _channel_busy(channel) -> bool:
    try:
        return channel is not None and channel.get_busy()
    except Exception:
        return False


def _start_track(audio: "AudioSystem", track_name: str, volume: float, channel_id: int):
    sound = _load_track(audio, track_name)
    if sound is None:
        return
    try:
        channel = pygame.mixer.Channel(channel_id)
        audio._ambient_sound = sound
        audio._ambient_channel = channel
        audio._ambient_track = track_name
        audio._ambient_base_volume = float(volume)
        mixer_volume._apply_ambient_volume(audio)
        channel.play(sound, loops=-1)
        # SDL may reset a channel's gain when playback starts.
        mixer_volume._apply_ambient_volume(audio)
    except Exception:
        audio._ambient_sound = None
        audio._ambient_channel = None
        audio._ambient_track = None


def set_ambient(audio: "AudioSystem", track_name: str = "ambient_loop", volume: float = 0.4):
    """Start an outdoor loop, reusing its decoded Sound on subsequent requests."""
    if not audio.enabled:
        return
    if audio._ambient_track == track_name and not audio._in_interior:
        channel = audio._ambient_channel
        if _channel_busy(channel):
            audio._ambient_base_volume = float(volume)
            mixer_volume._apply_ambient_volume(audio)
            return
    stop_ambient(audio)
    _start_track(audio, track_name, volume, 0)


def stop_ambient(audio: "AudioSystem"):
    """Stop active and suspended loops while retaining the decoded track cache."""
    if not audio.enabled:
        return
    stingers.stop_all(audio)
    channels = [audio._ambient_channel]
    if audio._outdoor_ambient_state is not None:
        channels.append(audio._outdoor_ambient_state[2])
    for channel in channels:
        _channel_action(channel, "stop")
    audio._ambient_channel = None
    audio._ambient_sound = None
    audio._ambient_track = None
    audio._outdoor_ambient_state = None
    audio._in_interior = False


def start_interior_ambient(audio: "AudioSystem", building_type: str) -> None:
    """Suspend the outdoor loop at its current position; interiors use channel 1."""
    if not audio.enabled:
        return
    stingers.stop_all(audio)
    if not audio._in_interior:
        audio._outdoor_ambient_state = (
            audio._ambient_track, audio._ambient_sound, audio._ambient_channel,
            audio._ambient_base_volume,
        )
        _channel_action(audio._ambient_channel, "pause")
        audio._in_interior = True
    elif audio._ambient_channel is not None:
        _channel_action(audio._ambient_channel, "stop")
    audio._ambient_sound = None
    audio._ambient_channel = None
    audio._ambient_track = None
    bt = (building_type or "").lower().strip()
    _start_track(audio, _INTERIOR_AMBIENT_MAP.get(bt, "ambient_interior_default"), 0.35, 1)


def stop_interior_ambient(audio: "AudioSystem") -> None:
    """Resume the same outdoor channel without a disk read, decode, or loop restart."""
    if not audio.enabled:
        return
    stingers.stop_all(audio)
    if not audio._in_interior:
        if audio._ambient_channel is None:
            set_ambient(audio)
        return
    if audio._ambient_channel is not None:
        _channel_action(audio._ambient_channel, "stop")
    saved = audio._outdoor_ambient_state
    audio._outdoor_ambient_state = None
    audio._in_interior = False
    if saved is not None and saved[2] is not None:
        (audio._ambient_track, audio._ambient_sound, audio._ambient_channel,
         audio._ambient_base_volume) = saved
        mixer_volume._apply_ambient_volume(audio)
        _channel_action(audio._ambient_channel, "unpause")
    else:
        audio._ambient_channel = None
        audio._ambient_sound = None
        audio._ambient_track = None
        set_ambient(audio)


def update_enemy_ambient(audio: "AudioSystem", enemies: List) -> None:
    """
    Tick ambient sounds for living enemies. Called once per frame.

    Each enemy type plays a distinct ambient sound on a random cooldown
    (5-15s per enemy) to avoid cacophony. Distance-based volume
    attenuation and a simultaneous sound cap (4) are applied.

    Non-authoritative: safe to skip or call with an empty list.

    Args:
        enemies: list of enemy objects (with .x, .y, .enemy_type, .is_alive attrs)
    """
    if not audio.enabled or audio._enemy_sounds is None:
        return
    if not enemies:
        return

    try:
        # WK129 audio-regression fix: enemy-ambient scheduling runs on the REAL
        # wall clock — the clock it shipped on pre-WK125 (see
        # AudioSystem.on_event). A frozen/slow sim clock must not mute the
        # growl/hiss ambience (audio is non-authoritative presentation).
        now = float(pygame.time.get_ticks())
        audio._enemy_sounds.update_ambient(
            enemies, now,
            audio._camera_x, audio._camera_y,
        )
        # Periodically clean up cooldowns for dead/despawned enemies
        alive_ids = {id(e) for e in enemies if getattr(e, "is_alive", True)}
        audio._enemy_sounds.cleanup_dead_cooldowns(alive_ids)
    except Exception:
        pass  # Non-authoritative: never crash sim
