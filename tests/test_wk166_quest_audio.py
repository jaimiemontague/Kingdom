"""WK166 quest-saga audio: per-event buckets, victory/dark stings, soft offers.

Focused presentation-only checks following tests/test_wk152_audio.py and
tests/test_wk153_audio.py patterns. No simulation state is touched; cooldown
timebases are the wall clock passed explicitly to ``_emit_single_event``.
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from game.audio.audio_system import AudioSystem
from game.audio.contract import (
    ALWAYS_AUDIBLE_EVENTS,
    AUDIO_EVENT_MAP,
    EVENT_COOLDOWNS_MS,
    EVENT_GAINS,
    EVENT_REASON_STINGERS,
    EVENT_STINGER_LAYERS,
    SOUND_VOLUMES,
    STINGER_PRIORITIES,
)
from game.audio.stingers import AMBIENT_DUCK_GAIN
from game.events import EventBus, GameEventType

ROOT = Path(__file__).resolve().parents[1]

QUEST_CUES = {
    "quest_completed": "bounty_claimed",
    "quest_chain_completed": "lair_cleared",
    "quest_failed": "ui_error",
    "quest_chain_failed": "ui_error",
    "quest_chain_phase_completed": "ui_confirm",
    "quest_chain_offered": "ui_confirm",
    "quest_chain_stalled": "ui_error",  # pending upstream wk165 watchdog event
}

VICTORY_KEY, VICTORY_GAIN = EVENT_STINGER_LAYERS["quest_chain_completed"]
DARK_KEY, DARK_GAIN = EVENT_REASON_STINGERS[("quest_chain_failed", "hero_captured")]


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


class FakeSound:
    def __init__(self):
        self.plays = 0

    def get_length(self):
        return 1.0

    def play(self, *args, **kwargs):
        self.plays += 1
        return None


@pytest.fixture
def recorder(monkeypatch):
    """Dispatcher-level harness: records (sound_key, volume) per play."""
    audio = AudioSystem(enabled=False)
    played: list[tuple[str, float]] = []
    monkeypatch.setattr(audio, "play_sfx", lambda key, volume: played.append((key, volume)))
    return audio, played


@pytest.fixture
def mixer(monkeypatch):
    """Real play_sfx path with fake channels (wk153 pattern) + per-key sounds."""
    audio = AudioSystem(enabled=False)
    audio.enabled = True
    audio._variation_rng = SimpleNamespace(uniform=lambda *_: 1.0)
    channels = [Channel() for _ in range(4)]
    ticks = [0]
    ambient = FakeSound()
    audio._ambient_channel = channels[0]
    audio._ambient_sound = ambient
    audio._ambient_track = "ambient_loop"
    audio._ambient_cache["ambient_loop"] = ambient
    channels[0].play(ambient, loops=-1)
    audio._apply_ambient_volume()
    sounds = {
        key: FakeSound()
        for key in ("lair_cleared", "boss_defeated", "boss_intro",
                    "ui_error", "ui_confirm", "bounty_claimed")
    }
    audio._sfx_cache = dict(sounds)
    monkeypatch.setattr(pygame.mixer, "Channel", lambda index: channels[index])
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: ticks[0])
    return audio, channels, ticks, sounds


def test_quest_contract_rows_buckets_and_files_exist():
    for event, key in QUEST_CUES.items():
        assert AUDIO_EVENT_MAP[event] == key
        assert EVENT_COOLDOWNS_MS[event] > 0
        assert event in ALWAYS_AUDIBLE_EVENTS
        assert (ROOT / "assets" / "audio" / "sfx" / f"{key}.ogg").exists()
    # Distinct failure buckets; long cooldowns where the handoff demands them.
    assert EVENT_COOLDOWNS_MS["quest_chain_failed"] != EVENT_COOLDOWNS_MS["quest_failed"]
    assert EVENT_COOLDOWNS_MS["quest_chain_offered"] >= 4000
    assert EVENT_COOLDOWNS_MS["quest_chain_stalled"] >= 4000
    # Soft offer chime.
    assert 0 < EVENT_GAINS["quest_chain_offered"] < 1
    # Stings ride the reserved stinger channels (duck comes from stingers.py)
    # and their files pre-exist: no manifest/attribution change this round.
    for sting_key, gain in (VICTORY_KEY, VICTORY_GAIN), (DARK_KEY, DARK_GAIN):
        assert sting_key in STINGER_PRIORITIES
        assert 0 < gain <= 1
        assert (ROOT / "assets" / "audio" / "sfx" / f"{sting_key}.ogg").exists()
    # Dark sting is -6 dB as documented.
    assert DARK_GAIN == pytest.approx(10 ** (-6 / 20))


def test_failure_buckets_do_not_cross_suppress(recorder):
    audio, played = recorder
    audio._emit_single_event({"type": "ui_error"}, 0)
    audio._emit_single_event({"type": "quest_failed"}, 0)
    audio._emit_single_event({"type": "quest_chain_failed", "chain_id": 3}, 0)
    assert [key for key, _ in played] == ["ui_error", "ui_error", "ui_error"]
    # Repeats of the same event stay rate-limited inside their own bucket.
    audio._emit_single_event({"type": "quest_failed"}, 300)
    audio._emit_single_event({"type": "quest_chain_failed", "chain_id": 4}, 300)
    assert len(played) == 3
    audio._emit_single_event({"type": "quest_failed"}, EVENT_COOLDOWNS_MS["quest_failed"])
    assert len(played) == 4


def test_phase_cue_and_soft_long_cooldown_offer(recorder):
    audio, played = recorder
    audio._emit_single_event({"type": "quest_chain_phase_completed", "chain_id": 1}, 0)
    audio._emit_single_event({"type": "quest_chain_offered", "chain_id": 2}, 0)
    assert played == [
        ("ui_confirm", 1.0),
        ("ui_confirm", EVENT_GAINS["quest_chain_offered"]),
    ]
    audio._emit_single_event({"type": "quest_chain_offered", "chain_id": 3}, 3000)
    assert len(played) == 2  # long offer cooldown holds
    audio._emit_single_event(
        {"type": "quest_chain_offered", "chain_id": 4},
        EVENT_COOLDOWNS_MS["quest_chain_offered"],
    )
    assert len(played) == 3


def test_stalled_mapping_activates_from_plain_event_name(recorder):
    audio, played = recorder
    audio._emit_single_event(
        {"type": "quest_chain_stalled", "chain_id": 1, "reason": "no_assigned_hero"}, 0
    )
    assert played == [("ui_error", 1.0)]
    audio._emit_single_event({"type": "quest_chain_stalled", "chain_id": 1}, 7999)
    assert len(played) == 1
    audio._emit_single_event(
        {"type": "quest_chain_stalled", "chain_id": 1},
        EVENT_COOLDOWNS_MS["quest_chain_stalled"],
    )
    assert len(played) == 2


def test_chain_completion_layers_victory_sting_and_ducks_ambient(mixer):
    audio, channels, _, sounds = mixer
    audio._emit_single_event({"type": "quest_chain_completed", "chain_id": 7}, 0)
    # Primary cue on an ordinary one-shot channel.
    assert sounds["lair_cleared"].plays == 1
    # Victory layer on reserved stinger channel 2 with ambient ducked -6 dB.
    assert channels[2].played[-1][0] is sounds[VICTORY_KEY]
    assert channels[2].volume == pytest.approx(
        VICTORY_GAIN * SOUND_VOLUMES[VICTORY_KEY] * 0.8
    )
    assert channels[0].volume == pytest.approx(0.32 * AMBIENT_DUCK_GAIN)
    # Grunt path untouched: no enemy manager exists and no vocal was requested.
    assert audio._enemy_sounds is None


def test_bare_synthetic_completion_keeps_single_cue(recorder):
    # WK152 regression contract: events without a real chain payload
    # (no chain_id) must not grow a second cue.
    audio, played = recorder
    audio._emit_single_event({"type": "quest_chain_completed"}, 0)
    assert played == [("lair_cleared", 1.0)]


def test_victory_layer_dedups_with_boss_defeated_same_beat(recorder):
    audio, played = recorder
    audio._emit_single_event({"type": "boss_defeated"}, 0)
    audio._emit_single_event({"type": "quest_chain_completed", "chain_id": 1}, 100)
    assert [key for key, _ in played] == ["boss_defeated", "lair_cleared"]
    # Reverse order dedups too: the layer stamps the shared sound-key bucket.
    audio._emit_single_event({"type": "quest_chain_completed", "chain_id": 2}, 5000)
    assert [key for key, _ in played][-2:] == ["lair_cleared", "boss_defeated"]
    audio._emit_single_event({"type": "boss_defeated"}, 5100)
    assert len(played) == 4


def test_hero_capture_replaces_beep_with_dark_sting(recorder):
    audio, played = recorder
    audio._emit_single_event(
        {"type": "quest_chain_failed", "chain_id": 2, "reason": "hero_captured"}, 0
    )
    assert played == [(DARK_KEY, pytest.approx(DARK_GAIN))]
    # The capture did NOT consume the quest_chain_failed bucket: an unrelated
    # chain failure right after still beeps.
    audio._emit_single_event(
        {"type": "quest_chain_failed", "chain_id": 3, "reason": "hero_lost"}, 50
    )
    assert played[-1] == ("ui_error", 1.0)
    # A second capture inside the sting's own bucket is deduped.
    audio._emit_single_event(
        {"type": "quest_chain_failed", "chain_id": 4, "reason": "hero_captured"}, 100
    )
    assert len(played) == 2


def test_dark_sting_ducks_ambient_at_reduced_gain(mixer):
    audio, channels, _, sounds = mixer
    audio._emit_single_event(
        {"type": "quest_chain_failed", "chain_id": 2, "reason": "hero_captured"}, 0
    )
    assert sounds["ui_error"].plays == 0  # replaced, not doubled
    assert channels[2].played[-1][0] is sounds[DARK_KEY]
    assert channels[2].volume == pytest.approx(
        DARK_GAIN * SOUND_VOLUMES[DARK_KEY] * 0.8
    )
    assert channels[0].volume == pytest.approx(0.32 * AMBIENT_DUCK_GAIN)


def test_quest_feedback_bypasses_fog_gate():
    from game.world import Visibility

    audio = AudioSystem(enabled=False)
    audio._world = SimpleNamespace(
        world_to_grid=lambda x, y: (0, 0),
        width=2,
        height=2,
        visibility=[[Visibility.UNSEEN] * 2 for _ in range(2)],
    )
    for event in QUEST_CUES:
        assert audio._is_audible_world_event({"type": event, "x": 5.0, "y": 5.0})
    # Gate sanity: ordinary world events on UNSEEN ground stay muted.
    assert not audio._is_audible_world_event({"type": "building_placed", "x": 5.0, "y": 5.0})


def test_event_bus_roundtrip_with_real_payload_shape(recorder, monkeypatch):
    """Payloads mirror QuestChainSystem._emit: enum type + chain fields."""
    audio, played = recorder
    audio.enabled = True
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: 0)
    bus = EventBus()
    bus.subscribe("*", audio.on_event)
    base = {"chain_id": 9, "chain_type": "blackbanners_toll", "name": "The Blackbanners' Toll",
            "status": "offered", "assigned_hero_id": None, "time_ms": 1000}
    bus.emit(dict(base, type=GameEventType.QUEST_CHAIN_OFFERED))
    bus.emit(dict(base, type=GameEventType.QUEST_CHAIN_PHASE_COMPLETED, status="active"))
    bus.emit(dict(base, type=GameEventType.QUEST_CHAIN_COMPLETED, status="completed",
                  reward_gold=250))
    bus.emit(dict(base, type=GameEventType.QUEST_CHAIN_FAILED, status="failed",
                  reason="hero_captured"))
    bus.flush()
    assert [key for key, _ in played] == [
        "ui_confirm", "ui_confirm", "lair_cleared", "boss_defeated", "boss_intro",
    ]
