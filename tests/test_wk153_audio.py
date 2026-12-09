"""W1 actual-event routing, bounded stingers and pause-safe duck release."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import random
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np
import pygame
import pytest

from game.audio.audio_system import AudioSystem
from game.audio.contract import GENERIC_BOSS_EVENT_MAP, STINGER_PRIORITIES
from game.audio.stingers import AMBIENT_DUCK_GAIN
from game.events import EventBus


class Channel:
    def __init__(self):
        self.busy = False
        self.volume = 1.0
        self.played = []
        self.stopped = 0

    def play(self, sound, loops=0):
        self.busy = True
        self.played.append((sound, loops))

    def get_busy(self):
        return self.busy

    def set_volume(self, volume):
        self.volume = volume

    def stop(self):
        self.busy = False
        self.stopped += 1

    def pause(self):
        pass

    def unpause(self):
        pass


@pytest.fixture
def mixer(monkeypatch):
    audio = AudioSystem(enabled=False)
    audio.enabled = True
    audio._variation_rng = SimpleNamespace(uniform=lambda *_: 1.0)
    channels = [Channel() for _ in range(4)]
    ticks = [0]
    sound = SimpleNamespace(get_length=lambda: 1.0)
    audio._ambient_channel = channels[0]
    audio._ambient_sound = sound
    audio._ambient_track = "ambient_loop"
    audio._ambient_cache["ambient_loop"] = sound
    audio._ambient_cache["ambient_inn"] = sound
    channels[0].play(sound, loops=-1)
    audio._apply_ambient_volume()
    audio._sfx_cache = {key: sound for key in STINGER_PRIORITIES}
    monkeypatch.setattr(pygame.mixer, "Channel", lambda index: channels[index])
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks[0])
    return audio, channels, ticks


def test_overlapping_stingers_duck_once_and_restore_after_last_completion(mixer):
    audio, channels, _ = mixer
    audio.play_sfx("wave_horn")
    assert channels[0].volume == pytest.approx(.32 * AMBIENT_DUCK_GAIN)
    audio.play_sfx("wave_cleared")
    assert channels[0].volume == pytest.approx(.32 * AMBIENT_DUCK_GAIN)
    channels[2].busy = False
    audio.update_presentation()
    assert channels[0].volume == pytest.approx(.32 * AMBIENT_DUCK_GAIN)
    channels[3].busy = False
    audio.update_presentation()
    assert channels[0].volume == pytest.approx(.32)
    assert not audio._stingers


def test_two_slots_prioritize_castle_loss_without_touching_ambient(mixer):
    audio, channels, _ = mixer
    audio.play_sfx("wave_horn")
    audio.play_sfx("wave_cleared")
    assert audio.play_sfx("wave_horn") is None  # Both occupied by equal/higher cues.
    audio.play_sfx("castle_destroyed")
    assert len(audio._stingers) == 2
    assert audio._stingers[2].priority == 100
    assert len(channels[2].played) == 2
    assert channels[0].busy and channels[0].stopped == 0
    assert not channels[1].played


@pytest.mark.parametrize("control", ["master", "sfx"])
def test_muted_stingers_do_not_duck_and_active_mute_restores_bed(mixer, control):
    audio, channels, _ = mixer
    setter = getattr(audio, f"set_{control}_volume")
    setter(0)
    assert audio.play_sfx("wave_horn") is None
    assert audio._ambient_duck_gain == 1
    setter(.8 if control == "master" else 1)
    audio.play_sfx("wave_horn")
    assert audio._ambient_duck_gain == AMBIENT_DUCK_GAIN
    setter(0)
    assert channels[2].volume == 0
    assert audio._ambient_duck_gain == 1


def test_music_mute_survives_duck_release_and_interior_resume_without_decode(mixer):
    audio, channels, _ = mixer
    original = audio._ambient_sound
    audio.play_sfx("wave_horn")
    audio.set_music_volume(0)
    audio.start_interior_ambient("inn")
    assert channels[2].stopped == 1
    assert not audio._stingers and audio._ambient_duck_gain == 1
    assert channels[1].volume == 0
    audio.play_sfx("boss_phase")
    assert audio._ambient_duck_gain == AMBIENT_DUCK_GAIN
    audio.stop_interior_ambient()
    assert audio._ambient_sound is original and audio._ambient_channel is channels[0]
    assert channels[0].volume == 0 and audio._ambient_duck_gain == 1
    audio.set_music_volume(.5)
    assert channels[0].volume == pytest.approx(.16)


def test_failed_missing_and_silent_play_never_latch_duck(mixer, monkeypatch):
    audio, channels, _ = mixer
    audio._sfx_cache.pop("wave_horn")
    audio.play_sfx("wave_horn")
    assert audio._ambient_duck_gain == 1

    def fail(*_args):
        raise pygame.error("device lost")

    monkeypatch.setattr(channels[2], "play", fail)
    audio.play_sfx("wave_cleared")
    assert not audio._stingers and channels[0].volume == pytest.approx(.32)
    monkeypatch.setattr(channels[2], "play", lambda *_: None)
    audio.play_sfx("wave_cleared")
    assert not audio._stingers and audio._ambient_duck_gain == 1


def test_device_failure_and_wall_deadline_release_duck(mixer, monkeypatch):
    audio, channels, ticks = mixer
    audio.play_sfx("wave_horn")
    ticks[0] = 1101  # Safety deadline; simulation clock need not advance.
    audio.update_presentation()
    assert channels[2].stopped == 1 and audio._ambient_duck_gain == 1
    audio.play_sfx("wave_cleared")

    def fail():
        raise pygame.error("device removed")

    monkeypatch.setattr(channels[2], "get_busy", fail)
    audio.update_presentation()
    assert not audio._stingers and channels[0].volume == pytest.approx(.32)


@pytest.mark.parametrize("paused,speed", [(True, 1), (False, 0), (True, 0)])
def test_engine_outer_tick_restores_after_defeat_pause_or_speed_zero(mixer, paused, speed):
    from game.engine import GameEngine
    from game.sim.timebase import get_time_multiplier, set_time_multiplier

    audio, channels, ticks = mixer
    engine = GameEngine(headless=True)
    engine.audio_system = audio
    engine.paused = paused
    previous = get_time_multiplier()
    set_time_multiplier(speed)
    try:
        before = engine.sim._sim_now_ms
        audio.on_event({"type": "castle_destroyed"})
        assert audio._ambient_duck_gain == AMBIENT_DUCK_GAIN
        ticks[0] = 1101
        engine.tick_simulation(.02)
        assert engine.sim._sim_now_ms == before
        assert channels[0].volume == pytest.approx(.32)
    finally:
        set_time_multiplier(previous)


def test_actual_hit_and_death_events_replace_wrong_side_and_reward_vocals(monkeypatch):
    audio = AudioSystem(enabled=False)
    played, attacks, deaths = [], [], []
    monkeypatch.setattr(audio, "play_sfx", lambda key, volume: played.append(key))
    audio._enemy_sounds = SimpleNamespace(
        on_enemy_attack=lambda *args: attacks.append(args),
        on_enemy_death=lambda *args: deaths.append(args) or True,
    )
    audio._emit_single_event({"type": "hero_attack", "target": "goblin", "applied_damage": 5}, 0)
    assert played == ["melee_hit"] and not attacks
    hit = {"type": "enemy_attack_landed", "enemy_type": "goblin", "target_kind": "hero",
           "damage": 12, "applied_damage": 4, "x": 64, "y": 64, "from_x": 32, "from_y": 32}
    audio._emit_single_event(hit, 10)
    assert played[-1] == "hero_hit" and attacks[-1][0] == "goblin"
    audio._emit_single_event(dict(hit, target_kind="building"), 1000)
    assert played == ["melee_hit", "hero_hit"] and len(attacks) == 2
    audio._emit_single_event(dict(hit, applied_damage=0), 2000)
    assert len(attacks) == 2
    audio._emit_single_event({"type": "enemy_killed", "enemy": "goblin"}, 3000)
    assert not deaths
    audio._emit_single_event({"type": "enemy_died", "enemy_type": "goblin"}, 3001)
    assert len(deaths) == 1 and played == ["melee_hit", "hero_hit"]
    audio._enemy_sounds = None
    audio._emit_single_event({"type": "enemy_died", "enemy_type": "unknown"}, 4000)
    assert played[-1] == "enemy_death"


def test_critical_hit_replaces_ordinary_hit_and_zero_heal_is_silent(monkeypatch):
    audio = AudioSystem(enabled=False)
    played = []
    monkeypatch.setattr(audio, "play_sfx", lambda key, volume: played.append(key))
    audio._emit_single_event({"type": "hero_attack", "crit": True, "applied_damage": 17}, 0)
    audio._emit_single_event({"type": "hero_heal", "amount": 12, "applied_heal": 0}, 1)
    audio._emit_single_event({"type": "hero_heal", "amount": 12, "applied_heal": 3}, 2)
    assert played == ["critical_hit", "hero_heal"]


def test_audio_direct_bus_survives_cosmetic_ring_eviction(monkeypatch):
    from game.engine_facades.combat_feedback import CombatPresentationBridge

    audio = AudioSystem(enabled=False)
    audio.enabled = True
    bridge, bus, played = CombatPresentationBridge(), EventBus(), []
    monkeypatch.setattr(audio, "play_sfx", lambda key, volume: played.append(key))
    bus.subscribe("*", lambda event: bridge.capture(event, None))
    bus.subscribe("*", audio.on_event)
    bus.emit({"type": "boss_defeated"})
    for _ in range(700):
        bus.emit({"type": "hero_attack", "applied_damage": 1})
    bus.flush()
    assert not any(event.type == "boss_defeated" for event in bridge.snapshot())
    assert played.count("boss_defeated") == 1


def test_stinger_selection_preserves_global_rng(mixer):
    audio, _, _ = mixer
    audio._variation_rng = random.Random(22)
    before = random.getstate()
    for key in STINGER_PRIORITIES:
        audio.play_sfx(key)
    assert random.getstate() == before


def test_authored_assets_decode_distinct_without_clipping_and_are_preloaded():
    pygame.mixer.init(frequency=44100, size=-16, channels=2)
    audio = AudioSystem(enabled=True)
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "tools/assets_manifest.json").read_text(encoding="utf-8"))
    keys = {"wave_horn", "wave_cleared", "boss_defeated", "castle_destroyed",
            "hero_heal", "hero_hit", "critical_hit", *GENERIC_BOSS_EVENT_MAP.values()}
    digests = set()
    for key in keys:
        assert key in manifest["audio"]["sfx"]
        sound = audio._sfx_cache[key]
        assert .15 < sound.get_length() < 3
        pcm = np.frombuffer(sound.get_raw(), dtype=np.int16).astype(np.int32)
        assert 1000 < np.abs(pcm).max() < 32767
        digests.add(hashlib.sha256((root / "assets/audio/sfx" / f"{key}.ogg").read_bytes()).hexdigest())
    assert len(digests) == len(keys)
