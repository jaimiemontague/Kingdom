Original procedural audio authored for Kingdom Sim by the Codex Agent14 session,
2026-10-31. No third-party recordings, melodies, soundfonts or samples were used.
These new recipes and generated cues are dedicated under CC0-1.0 (see LICENSE).
The folder uses the project's existing audio attribution layout; this is an
original project pack, not an external vendor or a recording from OpenGameArt.

`generate.py` is the retained complete source: standard-library additive harmonic
tones, bell envelopes and deterministic local-noise transients, 44.1 kHz signed
16-bit stereo intermediate PCM, peak target 0.65, encoded as Vorbis quality 4.
The runtime depends only on the resulting OGGs, not ffmpeg or this recipe.

Output files live in `assets/audio/sfx/`: wave_horn, wave_cleared, boss_defeated,
castle_destroyed, hero_heal, hero_hit, critical_hit, boss_intro, boss_phase,
boss_telegraph and boss_impact. All are distinct original short motifs/transients.
Existing W0 ambient, CC0 sample packs, UI and dragon assets retain their original
provenance and are unchanged by this pack.
