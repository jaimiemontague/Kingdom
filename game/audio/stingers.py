"""Bounded presentation-only stingers and pause-safe ambient ducking."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pygame

from game.audio.contract import STINGER_PRIORITIES

if TYPE_CHECKING:
    from game.audio.audio_system import AudioSystem

STINGER_CHANNEL_IDS = (2, 3)  # 0/1 remain exclusively outdoor/interior ambient.
AMBIENT_DUCK_GAIN = 10 ** (-6 / 20)


@dataclass
class _Playing:
    channel: object
    sound: object
    deadline_ms: float
    priority: int
    gain: float  # Per-play gain, before the current master/SFX controls.


def update(audio: "AudioSystem") -> None:
    """Poll real mixer completion even when simulation is paused or speed is zero."""
    now = float(pygame.time.get_ticks())
    audible = False
    for channel_id, playing in tuple(audio._stingers.items()):
        try:
            busy = playing.channel.get_busy()
            if not busy or now >= playing.deadline_ms:
                if busy:
                    playing.channel.stop()  # Bound a stalled/device-paused channel.
                del audio._stingers[channel_id]
                continue
            gain = max(0.0, min(1.0, playing.gain * audio._master_volume * audio._sfx_volume))
            playing.channel.set_volume(gain)
            audible = audible or gain > 0.0
        except Exception:
            audio._stingers.pop(channel_id, None)
    duck_gain = AMBIENT_DUCK_GAIN if audible else 1.0
    if audio._ambient_duck_gain != duck_gain:
        audio._ambient_duck_gain = duck_gain
        audio._apply_ambient_volume()


def play(audio: "AudioSystem", sound_key: str, sound, gain: float):
    """Play on a reserved slot; missing/muted/failed plays never acquire a duck."""
    update(audio)
    if gain * audio._master_volume * audio._sfx_volume <= 0:
        return None
    priority = STINGER_PRIORITIES[sound_key]
    channel_id = next((i for i in STINGER_CHANNEL_IDS if i not in audio._stingers), None)
    if channel_id is None:
        channel_id = min(audio._stingers, key=lambda i: audio._stingers[i].priority)
        if priority <= audio._stingers[channel_id].priority:
            return None
    try:
        channel = pygame.mixer.Channel(channel_id)
        channel.play(sound)
        # SDL may reset gain when playback starts; apply before exposing the duck.
        channel.set_volume(max(0.0, min(1.0, gain * audio._master_volume * audio._sfx_volume)))
        if not channel.get_busy():
            raise pygame.error("stinger did not start")
        audio._stingers[channel_id] = _Playing(
            channel, sound, float(pygame.time.get_ticks()) + sound.get_length() * 1000 + 100,
            priority, gain,
        )
    except Exception:
        old = audio._stingers.pop(channel_id, None)
        try:
            if old is not None:
                old.channel.stop()
            else:
                pygame.mixer.Channel(channel_id).stop()
        except Exception:
            pass
        update(audio)
        return None
    update(audio)
    return channel


def stop_all(audio: "AudioSystem") -> None:
    """Interior transitions cancel outdoor cues and restore the unscaled mix."""
    for playing in tuple(audio._stingers.values()):
        try:
            playing.channel.stop()
        except Exception:
            pass
    audio._stingers.clear()
    audio._ambient_duck_gain = 1.0
    audio._apply_ambient_volume()
