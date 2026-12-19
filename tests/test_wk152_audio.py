"""W0 audio loading, interruption, mixing, and feedback regressions."""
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

from game.audio import ambient, sfx_cache
from game.audio.audio_system import AudioSystem
from game.audio.enemy_sounds import EnemySoundManager


class Channel:
    def __init__(self):
        self.played = []
        self.pauses = self.resumes = self.stops = 0
        self.volume = 1.0
        self.busy = False

    def play(self, sound, loops=0):
        self.played.append((sound, loops))
        self.busy = True

    def pause(self):
        self.pauses += 1

    def unpause(self):
        self.resumes += 1

    def stop(self):
        self.stops += 1
        self.busy = False

    def get_busy(self):
        return self.busy

    def set_volume(self, volume):
        self.volume = volume


@pytest.fixture
def audio_fixture(tmp_path, monkeypatch):
    audio = AudioSystem(enabled=False)
    audio.enabled = True
    root = tmp_path / "audio"
    (root / "ambient").mkdir(parents=True)
    (root / "ambient" / "ambient_loop.ogg").touch()
    sounds = []
    channels = [Channel(), Channel()]

    def decode(path):
        sound = SimpleNamespace(path=path)
        sounds.append(sound)
        return sound

    monkeypatch.setattr(sfx_cache, "_assets_dir", lambda: root)
    monkeypatch.setattr(pygame.mixer, "Sound", decode)
    monkeypatch.setattr(pygame.mixer, "Channel", lambda index: channels[index])
    return audio, root, sounds, channels


def test_outdoor_is_decoded_once_and_repeated_request_does_not_restart(audio_fixture):
    audio, _, sounds, channels = audio_fixture
    audio.set_ambient()
    audio.set_ambient()
    assert len(sounds) == len(channels[0].played) == 1
    assert channels[0].volume == pytest.approx(0.32)
    audio.stop_ambient()
    audio.set_ambient()
    assert len(sounds) == 1
    assert len(channels[0].played) == 2


def test_missing_interior_repeated_exits_resume_same_loop(audio_fixture):
    audio, _, sounds, channels = audio_fixture
    audio.set_ambient()
    outdoor = audio._ambient_sound
    for _ in range(10):
        audio.start_interior_ambient("inn")
        assert audio._ambient_channel is None
        audio.stop_interior_ambient()
        assert audio._ambient_sound is outdoor
    assert len(sounds) == 1
    assert channels[0].pauses == channels[0].resumes == 10
    assert len(channels[0].played) == 1
    assert audio._ambient_cache["ambient_inn"] is None


def test_interior_has_separate_channel_and_respects_mute_on_resume(audio_fixture):
    audio, root, sounds, channels = audio_fixture
    (root / "ambient" / "ambient_inn.ogg").touch()
    audio.set_ambient()
    outdoor = audio._ambient_sound
    audio.start_interior_ambient("inn")
    assert audio._ambient_channel is channels[1]
    assert channels[0].pauses == 1
    audio.set_master_volume(0)
    assert channels[1].volume == 0
    audio.stop_interior_ambient()
    assert audio._ambient_sound is outdoor
    assert channels[0].volume == 0
    assert channels[0].resumes == 1
    audio.set_master_volume(0.5)
    audio.set_music_volume(0.5)
    assert channels[0].volume == pytest.approx(0.1)
    assert len(sounds) == 2


def test_switching_interiors_retains_original_outdoor_and_stop_stops_both(audio_fixture):
    audio, root, _, channels = audio_fixture
    for name in ("ambient_inn", "ambient_marketplace"):
        (root / "ambient" / f"{name}.ogg").touch()
    audio.set_ambient()
    audio.start_interior_ambient("inn")
    audio.start_interior_ambient("marketplace")
    assert channels[0].pauses == 1
    assert channels[1].stops == 1
    audio.stop_ambient()
    assert channels[0].stops == 1
    assert channels[1].stops == 2
    assert audio._outdoor_ambient_state is None


def test_device_shutdown_during_interior_is_nonfatal(audio_fixture, monkeypatch):
    audio, _, _, channels = audio_fixture
    audio.set_ambient()

    def broken():
        raise pygame.error("device closed")

    for action in ("pause", "unpause", "stop"):
        monkeypatch.setattr(channels[0], action, broken)
    audio.start_interior_ambient("inn")
    audio.stop_interior_ambient()
    audio.stop_ambient()


@pytest.mark.parametrize("event,key", [
    ("hero_died", "hero_death"), ("hero_level_up", "ui_confirm"),
    ("wave_incoming", "wave_horn"), ("wave_cleared", "wave_cleared"),
    ("boss_defeated", "boss_defeated"), ("quest_completed", "bounty_claimed"),
    ("quest_chain_completed", "lair_cleared"), ("quest_failed", "ui_error"),
    ("quest_chain_failed", "ui_error"), ("poi_discovered", "poi_discovered"),
])
def test_lifecycle_cue_plays_at_startup_then_rate_limits(event, key, monkeypatch):
    audio = AudioSystem(enabled=False)
    played = []
    monkeypatch.setattr(audio, "play_sfx", lambda sound_key, volume: played.append(sound_key))
    audio._emit_single_event({"type": event}, 0)
    audio._emit_single_event({"type": event}, 1)
    assert played == [key]


def test_generic_boss_warns_without_using_dragon_roar(monkeypatch):
    audio = AudioSystem(enabled=False)
    played = []
    monkeypatch.setattr(audio, "play_sfx", lambda sound_key, volume: played.append(sound_key))
    audio._emit_single_event({"type": "boss_encounter_started", "boss_type": "goblin_warchief"}, 0)
    audio._emit_single_event({"type": "boss_ability_telegraphed", "boss_type": "goblin_warchief"}, 0)
    assert played == ["boss_intro", "boss_telegraph"]


def test_per_play_gain_jitter_does_not_change_overlapping_sound_gain():
    audio = AudioSystem(enabled=False)
    audio.enabled = True
    channels = [Channel(), Channel()]
    pending = iter(channels)
    jitter = iter((0.92, 1.08))
    audio._variation_rng = SimpleNamespace(uniform=lambda _a, _b: next(jitter))
    audio._sfx_cache["ui_click"] = SimpleNamespace(play=lambda: next(pending))
    audio.play_sfx("ui_click")
    first = channels[0].volume
    audio.play_sfx("ui_click")
    assert first == pytest.approx(0.8 * 0.6 * 0.92)
    assert channels[0].volume == first
    assert channels[1].volume == pytest.approx(0.8 * 0.6 * 1.08)


def test_audio_variation_does_not_consume_global_random_state():
    before = random.getstate()
    audio = AudioSystem(enabled=False)
    audio.enabled = True
    audio._sfx_cache["ui_click"] = SimpleNamespace(play=Channel)
    for _ in range(5):
        audio.play_sfx("ui_click")
    assert random.getstate() == before


def test_attack_grunts_have_independent_400ms_wall_cooldown(monkeypatch):
    audio = AudioSystem(enabled=False)
    manager = EnemySoundManager(audio)
    now = [0]
    played = []
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: now[0])
    monkeypatch.setattr(manager, "_play_enemy_sound", lambda *args: played.append(args))
    for tick in (0, 100, 399, 400):
        now[0] = tick
        manager.on_enemy_attack("goblin", 0, 0, 0, 0)
    assert len(played) == 2
    manager.on_enemy_death("goblin", 0, 0, 0, 0)
    assert len(played) == 3


def test_runtime_assets_decode_and_new_cues_are_distinct():
    pygame.mixer.init(frequency=44100, size=-16, channels=2)
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "tools/assets_manifest.json").read_text(encoding="utf-8"))
    for key in ("poi_discovered", "building_under_attack_rumble"):
        assert key in manifest["audio"]["sfx"]
    sounds = {}
    for name in ("purchase", "lair_cleared", "poi_discovered", "building_under_attack_rumble"):
        path = root / "assets/audio/sfx" / f"{name}.ogg"
        snd = pygame.mixer.Sound(str(path))
        assert snd.get_length() > 0.05
        data = np.frombuffer(snd.get_raw(), dtype=np.int16)
        assert np.max(np.abs(data.astype(np.int32))) > 0
        sounds[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert len(set(sounds.values())) == len(sounds)
    bed = pygame.mixer.Sound(str(root / "assets/audio/ambient/ambient_loop.ogg"))
    assert bed.get_length() == pytest.approx(69.818, abs=0.01)
    assert pygame.mixer.get_init() == (44100, -16, 2)


def test_mixer_reserves_two_ambient_channels_and_at_least_24_total():
    audio = AudioSystem(enabled=True)
    assert audio.enabled
    assert pygame.mixer.get_num_channels() >= 24
    assert audio.get_music_volume() == 1
    audio.set_ambient()
    assert audio._ambient_channel is not None
    audio.stop_ambient()
