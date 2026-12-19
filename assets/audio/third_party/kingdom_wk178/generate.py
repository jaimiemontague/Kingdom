"""Original Kingdom Sim WK178 cue: the hero death knell. No recordings or samples.

CC0-1.0. Offline authoring recipe, not imported by the game. Requires an existing
ffmpeg CLI only to encode OGG; synthesis itself uses Python's standard library.
Run from the repository root: python assets/audio/third_party/kingdom_wk178/generate.py

Design (Jaimie, 2026-12-19: "a unique sound that only means the hero died"):
a large church bell struck twice ("dong ... dong"). A real bell's partials are
NOT harmonic: hum (0.5), prime (1.0), minor-third tierce (1.2), quint (1.5),
nominal (2.0), superquint (3.0), octave nominal (4.0). Higher partials die
faster, the hum rings longest, and a few partials are split by a fraction of a
hertz so the ring beats slowly. Nothing else in the game uses this timbre: the
other cues are horns, short harmonic bells and noise hits.
"""
from array import array
import math
from pathlib import Path
import subprocess
import tempfile
import wave

RATE = 44100
TAU = 2 * math.pi
ROOT = Path(__file__).resolve().parents[4]

PRIME_HZ = 174.61  # F3: deep enough to read as a big bell, clear on small speakers
# (ratio to prime, gain, decay time constant in seconds, beat split in Hz)
PARTIALS = (
    (0.5, 0.55, 3.2, 0.0),   # hum
    (1.0, 1.00, 2.2, 0.35),  # prime (slow beat)
    (1.2, 0.70, 1.6, 0.0),   # tierce: the minor third that makes a bell sound sad
    (1.5, 0.35, 1.2, 0.0),   # quint
    (2.0, 0.60, 1.0, 0.55),  # nominal (strike note, beating)
    (2.5, 0.20, 0.6, 0.0),
    (3.0, 0.25, 0.45, 0.0),  # superquint
    (4.0, 0.15, 0.3, 0.0),   # octave nominal
)
STRIKES = ((0.0, 1.0), (1.45, 0.8))  # (start seconds, loudness)
DURATION = 4.6
PEAK = 0.8


def knell() -> array:
    samples = [0.0] * int(DURATION * RATE)
    for start, loud in STRIKES:
        offset = int(start * RATE)
        for i in range(len(samples) - offset):
            t = i / RATE
            attack = min(1.0, t / 0.004)
            # The clapper's "clang": a very short burst of the upper partials.
            clang = 1.0 + 1.5 * math.exp(-t / 0.03)
            value = 0.0
            for ratio, gain, tau, split in PARTIALS:
                f = PRIME_HZ * ratio
                env = math.exp(-t / tau)
                if ratio >= 2.0:
                    env *= clang
                tone = math.sin(TAU * f * t)
                if split:
                    tone = 0.5 * (tone + math.sin(TAU * (f + split) * t))
                value += gain * env * tone
            samples[offset + i] += loud * attack * value
    # Gentle fade on the last 0.4 s so the file never ends on a click.
    fade = int(0.4 * RATE)
    for i in range(fade):
        samples[-1 - i] *= i / fade
    scale = PEAK / max(abs(x) for x in samples)
    pcm = array("h")
    for value in samples:
        v = round(value * scale * 32767)
        pcm.extend((v, v))
    return pcm


def main():
    output = ROOT / "assets/audio/sfx" / "hero_death.ogg"
    with tempfile.TemporaryDirectory(prefix="kingdom_wk178_audio_") as temporary:
        source = Path(temporary) / "hero_death.wav"
        with wave.open(str(source), "wb") as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            wav.writeframes(knell().tobytes())
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(source), "-c:a", "libvorbis", "-q:a", "4",
                        str(output)], check=True)
    print(f"Authored hero_death: {DURATION}s, {RATE}Hz stereo -> {output}")


if __name__ == "__main__":
    main()
