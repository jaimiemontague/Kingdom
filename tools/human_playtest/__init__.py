"""Human-parity playtest cockpit (pilot bridge) for Kingdom Sim.

Lets a turn-based AI pilot play the REAL Ursina game the way a human does:
look at rendered frames, point and click, press hotkeys. See PILOT.md.

Modules:
    protocol    - shared session discovery + JSON-lines socket client helpers
                  (no game imports; safe to import from the pilot client).
    bridge      - in-game side: virtual pointer, input injection, frame pacing,
                  capture, command server. Imported only inside the game process.
    referee     - post-game scoring log (referee.jsonl). Never read by the pilot.
    pilot_game  - entry point that boots the real game with the bridge attached.
    pilot       - the pilot's client CLI (one command per invocation).
"""
