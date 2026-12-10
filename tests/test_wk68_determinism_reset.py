"""WK68 Round R0 — per-build determinism-reset pin (Agent 04 NetworkingDeterminism).

This pin proves the WK68 R0 production change: the sim-owned per-build reset
``SimEngine._reset_global_sim_state()`` (game/sim_engine.py) makes two same-seed
``GameEngine`` builds **inside one process** produce byte-identical AI behavior,
WITHOUT moving the WK67 keystone AI-decision digest
``41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907``.

WHY THIS MATTERS (the leak it closes)
-------------------------------------
Several sim subsystems keep module/class-global mutable state that survives across
``GameEngine`` constructions in one process:

* ``ai.basic_ai._AI_RNG`` — the shared AI patrol/wander RNG, created once at import
  and aliased by every ``BasicAI``; never re-seeded per build, so its stream keeps
  advancing from where the previous build's tick loop left off.
* ``game.entities.buildings.base.RESEARCH_UNLOCKS`` — module-global dict mutated in
  place by ``unlock_research()``; never reset.
* the monotonic ``_next_*_id`` entity-ID counters + ``Peasant._spawn_counter``.

Before R0 those carry-overs made two same-seed in-process builds DIVERGE (the WK67
PM NOTE documents three distinct digests over three back-to-back builds). The WK67
keystone worked around this by computing the digest in a FRESH SUBPROCESS (clean
globals). R0 moves the reset into production so in-process builds are deterministic
too — which is what de-risks WK68's byte-reproducible render/screenshot captures.

WHY A SUBPROCESS HERE TOO
-------------------------
Like the WK67 keystone, this pin is computed in a fresh interpreter with the env
pinned to the digest seed. ``config.SIM_SEED`` is read from the env at import and
``SimEngine`` re-applies it during construction, so any suite module that mutates
the shared process env (historically ``tests/perf_*stress*.py`` set
``SIM_SEED=42`` at import — fixed in R0) could otherwise shift the digest by
collection order. Pinning the env in a subprocess makes this pin order-independent.
The two builds happen IN THAT ONE SUBPROCESS, so it is a genuine in-process test of
the production reset (the subprocess is just the controlled, clean process).

Crucially, the two builds rely ONLY on the production ``_reset_global_sim_state``
(no test-side ``_AI_RNG.seed`` / ``RESEARCH_UNLOCKS`` reset) — unlike the WK67
``_build_digest_engine`` helper, which does those resets in the test. That is the
whole point: this pin fails if production does not self-reset.
"""

from __future__ import annotations

import os
import subprocess
import sys

# The golden WK67 AI-decision digest. MUST stay byte-identical (the WK68 R0
# per-build reset is a no-op on the first build in a fresh process, and the
# `_AI_RNG` reseed mirrors the WK67 reference recipe `.seed(SIM_SEED)`).
# WK154: use the user-authorized geometry baseline, independently validated by
# canonical replay/task traces. Both production-reset builds must still match.
_AI_DECISION_DIGEST = "41502108308bff1fb5b32c16738f9e6e8b688f9c6e31cb503502718d87374907"
_AI_DIGEST_SEED = 3
_D1_MARKER = "WK68_RESET_D1="
_D2_MARKER = "WK68_RESET_D2="
# WK160: digest of a session created through GameEngine.restart_session()
# (defeat -> outcome latch -> Restart), inside the same process as a prior
# played-out session. Must equal the keystone digest: Restart == fresh process.
_D3_MARKER = "WK160_RESTART_D3="

# Inline driver run in the fresh subprocess: builds two GameEngines back-to-back
# in ONE process and prints both 300-tick AI digests. It reuses the WK67 scenario
# helpers (`_seed_digest_heroes`, `_ai_digest`) but does NOT reuse the test-side
# resets in `_build_digest_engine` — determinism must come from production alone.
_SUBPROCESS_DRIVER = f"""
import tests.test_wk67_ai_boundary as t
from game.engine import GameEngine
from ai.basic_ai import BasicAI


def _build_and_digest():
    # GameEngine.__init__ -> SimEngine.__init__ -> _reset_global_sim_state():
    # this is the production per-build reset under test (reseeds _AI_RNG,
    # clears RESEARCH_UNLOCKS, zeroes the entity counters). No test-side reset.
    engine = GameEngine(headless=True)
    engine.ai_controller = BasicAI(llm_brain=None)  # aliases the reseeded _AI_RNG
    t._seed_digest_heroes(engine)
    try:
        return t._ai_digest(engine, t._AI_DIGEST_TICKS)
    finally:
        import pygame
        pygame.quit()


def _restart_and_digest():
    # WK160: a played session is defeated (castle destroyed -> GameOutcome
    # latch), then restarted through the production GameEngine.restart_session
    # path. The restarted session must reproduce the keystone digest — i.e. a
    # Restart is byte-equal to a fresh process with the same SIM_SEED.
    engine = GameEngine(headless=True)
    engine.ai_controller = BasicAI(llm_brain=None)
    t._seed_digest_heroes(engine)
    try:
        t._ai_digest(engine, t._AI_DIGEST_TICKS)  # play the session out
        castle = next(
            (b for b in engine.buildings if getattr(b, "building_type", None) == "castle"),
            None,
        )
        if castle is not None:
            castle.hp = 0
        engine.event_bus.emit({{"type": "castle_destroyed", "building_type": "castle"}})
        engine._flush_event_bus()
        assert engine.outcome is not None, "WK160 outcome latch missing before restart"
        assert engine.paused, "defeat must pause before restart"
        engine.restart_session()
        assert engine.outcome is None and not engine.paused, "restart must clear the latch"
        engine.ai_controller = BasicAI(llm_brain=None)
        t._seed_digest_heroes(engine)
        return t._ai_digest(engine, t._AI_DIGEST_TICKS)
    finally:
        import pygame
        pygame.quit()


d1 = _build_and_digest()
d2 = _build_and_digest()
d3 = _restart_and_digest()
print("{_D1_MARKER}" + d1)
print("{_D2_MARKER}" + d2)
print("{_D3_MARKER}" + d3)
"""


_DIGEST_MEMO: list[tuple[str, str, str]] = []


def _two_build_digests_in_subprocess() -> tuple[str, str, str]:
    """Run the reset digests in ONE fresh, env-pinned interpreter (memoized).

    Returns ``(digest_build_1, digest_build_2, digest_after_restart)``.
    Mirrors the WK67 keystone's subprocess pattern (pinned ``SIM_SEED`` +
    ``DETERMINISTIC_SIM=1``) so the pin is independent of suite/collection
    order. Memoized: the subprocess now computes four 300-tick digests, so all
    tests in this module share one run.
    """
    if _DIGEST_MEMO:
        return _DIGEST_MEMO[0]
    env = dict(os.environ)
    env["DETERMINISTIC_SIM"] = "1"
    env["SIM_SEED"] = str(_AI_DIGEST_SEED)
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("SDL_AUDIODRIVER", "dummy")
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.run(
        [sys.executable, "-c", _SUBPROCESS_DRIVER],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
        cwd=repo_root,
    )
    d1 = d2 = d3 = None
    for line in proc.stdout.splitlines():
        if line.startswith(_D1_MARKER):
            d1 = line[len(_D1_MARKER):].strip()
        elif line.startswith(_D2_MARKER):
            d2 = line[len(_D2_MARKER):].strip()
        elif line.startswith(_D3_MARKER):
            d3 = line[len(_D3_MARKER):].strip()
    if d1 is None or d2 is None or d3 is None:
        raise AssertionError(
            "subprocess did not print all WK68/WK160 reset digests.\n"
            f"returncode={proc.returncode}\nstdout(tail)={proc.stdout[-2000:]}\n"
            f"stderr(tail)={proc.stderr[-2000:]}"
        )
    _DIGEST_MEMO.append((d1, d2, d3))
    return d1, d2, d3


def test_per_build_reset_makes_in_process_builds_deterministic():
    """Two same-seed GameEngine builds in ONE process produce equal AI digests.

    Relies ONLY on the production ``SimEngine._reset_global_sim_state``. If the
    per-build reset regresses (e.g. ``_AI_RNG`` stops being reseeded), the second
    build's AI stream drifts and the two digests diverge — failing this test.
    """
    d1, d2, _d3 = _two_build_digests_in_subprocess()
    assert d1 == d2, (
        "Two in-process same-seed GameEngine builds produced DIFFERENT AI digests "
        "— the per-build determinism reset (SimEngine._reset_global_sim_state) "
        f"regressed. build1={d1} build2={d2}"
    )


def test_per_build_reset_preserves_wk67_digest():
    """The in-process build digest equals the WK67 keystone golden (digest unchanged).

    Tier-2 guardrail: the per-build reset (incl. the ``_AI_RNG`` reseed) is
    digest-preserving. The production reset mirrors the WK67 reference recipe
    ``_AI_RNG.seed(SIM_SEED)``, so the accepted keystone value is byte-identical.
    """
    d1, d2, _d3 = _two_build_digests_in_subprocess()
    assert d1 == _AI_DECISION_DIGEST, (
        "In-process build digest diverged from the WK67 keystone golden — the "
        "per-build reset moved AI behavior. "
        f"got={d1} golden={_AI_DECISION_DIGEST}"
    )
    assert d2 == _AI_DECISION_DIGEST, (
        "Second in-process build digest diverged from the WK67 keystone golden. "
        f"got={d2} golden={_AI_DECISION_DIGEST}"
    )


def test_restart_session_matches_fresh_process_digest():
    """WK160: defeat -> Restart reproduces the keystone digest exactly.

    The restarted session runs in a process that already played a full
    session to defeat (castle destroyed, GameOutcome latched). If Restart
    leaked ANY old-session state the sim reads (entity/quest/bounty ID
    counters, research unlocks, ambient AI memory, path caches, RNG streams,
    event bus, sim clock), the 300-tick AI digest would drift from the WK67
    keystone — a fresh process with the same SIM_SEED.
    """
    _d1, _d2, d3 = _two_build_digests_in_subprocess()
    assert d3 == _AI_DECISION_DIGEST, (
        "Post-Restart session digest diverged from the WK67 keystone golden — "
        "GameEngine.restart_session leaked old-session state into the new "
        f"seeded session. got={d3} golden={_AI_DECISION_DIGEST}"
    )
