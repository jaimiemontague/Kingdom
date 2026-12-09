"""Original Kingdom Sim WK153 cues; no recordings or third-party samples.

CC0-1.0. Offline authoring recipe, not imported by the game. Requires an existing
ffmpeg CLI only to encode OGG; synthesis itself uses Python's standard library.
Run from the repository root: python assets/audio/third_party/kingdom_wk153/generate.py
"""
from array import array
import math
from pathlib import Path
import random
import subprocess
import tempfile
import wave

RATE = 44100
TAU = 2 * math.pi
ROOT = Path(__file__).resolve().parents[4]


def cue(duration, notes, peak=0.65):
    """Each note is (offset, duration, frequency, gain, instrument)."""
    samples = [0.0] * int(duration * RATE)
    rng = random.Random(153)  # Offline local noise; no runtime RNG dependency.
    for start, length, frequency, gain, instrument in notes:
        offset = int(start * RATE)
        for i in range(min(int(length * RATE), len(samples) - offset)):
            t = i / RATE
            tail = min(1.0, max(0.0, (length - t) / 0.08))
            if instrument == "horn":
                env = min(1.0, t / 0.045) * tail * (0.8 + 0.2 * math.exp(-3 * t))
                phase = TAU * frequency * t + 0.006 * math.sin(TAU * 5 * t)
                value = (math.sin(phase) + 0.45 * math.sin(2 * phase)
                         + 0.22 * math.sin(3 * phase) + 0.1 * math.sin(4 * phase)) / 1.77
            elif instrument == "bell":
                env = min(1.0, t / 0.008) * tail * math.exp(-5 * t / length)
                value = (math.sin(TAU * frequency * t)
                         + 0.3 * math.sin(TAU * frequency * 2.01 * t)) / 1.3
            else:  # Short damped body plus filtered-feeling decaying noise.
                env = min(1.0, t / 0.004) * tail * math.exp(-7 * t / length)
                value = (0.8 * math.sin(TAU * frequency * (t - 0.3 * t * t / length))
                         + 0.2 * rng.uniform(-1, 1))
            samples[offset + i] += gain * env * value
    scale = peak / max(abs(x) for x in samples)
    pcm = array("h")
    for value in samples:
        v = round(value * scale * 32767)
        pcm.extend((v, v))
    return pcm


# Original short motifs, intentionally distinct in rhythm, pitch and envelope.
CUES = {
    "wave_horn": (1.65, [(0, .42, 146.83, 1, "horn"), (.5, .85, 220, 1, "horn"),
                         (.5, .85, 146.83, .35, "horn")]),
    "wave_cleared": (1.85, [(0, .28, 293.66, 1, "horn"), (.3, .28, 369.99, 1, "horn"),
                            (.6, .3, 440, 1, "horn"), (.92, .8, 587.33, 1, "bell"),
                            (.92, .8, 293.66, .5, "horn")]),
    "boss_defeated": (2.4, [(0, .6, 73.42, .4, "hit"), (0, .35, 293.66, 1, "horn"),
                            (.4, .35, 440, 1, "horn"), (.8, 1.3, 587.33, 1, "horn"),
                            (.8, 1.3, 369.99, .6, "horn"), (1.1, 1.1, 880, .35, "bell")]),
    "castle_destroyed": (2.65, [(0, .9, 62, 1, "hit"), (.1, .6, 146.83, .65, "horn"),
                                (.75, .6, 138.59, .65, "horn"), (1.4, 1.15, 110, .65, "horn"),
                                (1.4, 1.15, 116.54, .25, "horn")]),
    "hero_heal": (.75, [(0, .65, 659.25, 1, "bell"), (.13, .6, 880, .7, "bell")]),
    "hero_hit": (.23, [(0, .21, 115, 1, "hit"), (.01, .12, 340, .2, "hit")]),
    "critical_hit": (.38, [(0, .3, 190, 1, "hit"), (.02, .34, 1174.66, .65, "bell")]),
    "boss_intro": (1.9, [(0, 1.45, 73.42, 1, "horn"), (.2, 1.4, 110, .55, "horn")]),
    "boss_phase": (1.5, [(0, .4, 110, 1, "horn"), (.45, .4, 155.56, 1, "horn"),
                          (.9, .5, 220, 1, "horn")]),
    "boss_telegraph": (1.1, [(0, .3, 233.08, 1, "horn"), (0, .3, 329.63, .55, "horn"),
                              (.5, .5, 233.08, 1, "horn"), (.5, .5, 329.63, .55, "horn")]),
    "boss_impact": (.65, [(0, .6, 84, 1, "hit"), (.01, .38, 178, .5, "hit")]),
}


def main():
    output = ROOT / "assets/audio/sfx"
    with tempfile.TemporaryDirectory(prefix="kingdom_wk153_audio_") as temporary:
        for name, (duration, notes) in CUES.items():
            source = Path(temporary) / f"{name}.wav"
            with wave.open(str(source), "wb") as wav:
                wav.setnchannels(2)
                wav.setsampwidth(2)
                wav.setframerate(RATE)
                wav.writeframes(cue(duration, notes).tobytes())
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                            "-i", str(source), "-c:a", "libvorbis", "-q:a", "4",
                            str(output / f"{name}.ogg")], check=True)
            print(f"Authored {name}: {duration}s, {RATE}Hz stereo")


if __name__ == "__main__":
    main()
