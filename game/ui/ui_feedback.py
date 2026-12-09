"""Small, optional sound hook for UI actions; never called while drawing."""

from __future__ import annotations


def play_ui_sound(audio_system, name: str = "ui_click") -> None:
    play = getattr(audio_system, "play_sfx", None)
    if callable(play):
        play(name)


def state_audio(game_state: dict):
    return getattr(game_state.get("engine"), "audio_system", None)
