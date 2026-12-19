"""WK174: LLMBrain worker pool, latest-wins decision supersession, chat priority.

Real providers get a bounded pool (default 6, env LLM_MAX_CONCURRENCY clamped
1-16); mock (requested or fallback) keeps ONE worker with strict FIFO. No
network: providers here are local stubs.
"""

from __future__ import annotations

import json
import threading
import time

import pytest

from ai.context_builder import ContextBuilder
from ai.decision_moments import determine_decision_moment
from ai.llm_brain import DEFAULT_LLM_MAX_CONCURRENCY, LLMBrain
from ai.profile_context_adapter import build_llm_context_for_moment
from game.entities.hero import Hero, HeroState
from game.events import GameEventType


class _StubProvider:
    """Non-mock provider stub; optional gate blocks complete() until released."""

    def __init__(self, reply=None, *, gate: threading.Event | None = None, raise_exc=None):
        self.reply = reply or {"action": "retreat", "target": "", "reasoning": "stub"}
        self.gate = gate
        self.raise_exc = raise_exc
        self.calls = 0
        self.concurrent = 0
        self.max_concurrent = 0
        self._lock = threading.Lock()

    @property
    def name(self) -> str:
        return "stub"

    def is_available(self) -> bool:
        return True

    def complete(self, system_prompt: str, user_prompt: str, timeout: float = 5.0) -> str:
        with self._lock:
            self.calls += 1
            self.concurrent += 1
            self.max_concurrent = max(self.max_concurrent, self.concurrent)
        try:
            if self.gate is not None:
                self.gate.wait(timeout=10.0)
            if self.raise_exc is not None:
                raise self.raise_exc
            return json.dumps(self.reply)
        finally:
            with self._lock:
                self.concurrent -= 1


def _pool_brain(monkeypatch, provider, workers: int | None = None) -> LLMBrain:
    if workers is None:
        monkeypatch.delenv("LLM_MAX_CONCURRENCY", raising=False)
    else:
        monkeypatch.setenv("LLM_MAX_CONCURRENCY", str(workers))
    monkeypatch.setattr(LLMBrain, "_create_provider", lambda self: provider)
    return LLMBrain(provider_name="openai")


def _autonomous_context(name: str) -> dict:
    """A real LOW_HEALTH_COMBAT decision context (allowed: fight/retreat/use_potion)."""
    h = Hero(10.0, 10.0, name=name, hero_id=f"wk174_{name}")
    h.state = HeroState.FIGHTING
    h.hp = 20
    h.max_hp = 100
    h.potions = 2
    gs = {"buildings": [], "enemies": [], "heroes": [h], "bounties": []}
    moment = determine_decision_moment(h, gs, now_ms=50_000)
    assert moment is not None
    aut = build_llm_context_for_moment(h, gs, moment, now_ms=50_000)
    return {**ContextBuilder.build_hero_context(h, gs), "wk50_autonomous": aut}


def _wait_for(predicate, timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def _drain_decision(brain, key, timeout: float = 5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        d = brain.get_decision(key)
        if d is not None:
            return d
        time.sleep(0.005)
    return None


class _Recorder:
    """Replaces _process_request/_process_conversation to observe worker order."""

    def __init__(self, brain: LLMBrain, gate: threading.Event | None = None):
        self.brain = brain
        self.gate = gate
        self.order: list[tuple[str, str, object]] = []
        self.started = threading.Event()
        self._lock = threading.Lock()
        brain._process_request = self._decision
        brain._process_conversation = self._conversation

    def _decision(self, hero_key, context):
        with self._lock:
            self.order.append(("decision", hero_key, context.get("marker")))
        self.started.set()
        if self.gate is not None:
            self.gate.wait(timeout=10.0)
        return {"action": "explore", "target": "", "reasoning": str(context.get("marker"))}

    def _conversation(self, hero_key, payload):
        with self._lock:
            self.order.append(("conversation", hero_key, payload.get("player_message")))
        return {"spoken_response": f"re: {payload.get('player_message')}", "tool_action": None}


# ---------------------------------------------------------------------------
# Pool sizing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "env_value,expected",
    [(None, DEFAULT_LLM_MAX_CONCURRENCY), ("3", 3), ("0", 1), ("-4", 1), ("99", 16), ("abc", 6), ("", 6)],
)
def test_pool_size_from_env_clamped(monkeypatch, env_value, expected):
    if env_value is None:
        monkeypatch.delenv("LLM_MAX_CONCURRENCY", raising=False)
    else:
        monkeypatch.setenv("LLM_MAX_CONCURRENCY", env_value)
    monkeypatch.setattr(LLMBrain, "_create_provider", lambda self: _StubProvider())
    brain = LLMBrain(provider_name="openai")
    try:
        assert brain.max_workers == expected
        assert len(brain.worker_threads) == expected
        assert all(t.is_alive() for t in brain.worker_threads)
        assert brain.worker_thread is brain.worker_threads[0]
        assert brain._conversation_priority is True
    finally:
        brain.stop()


def test_default_pool_is_six():
    assert DEFAULT_LLM_MAX_CONCURRENCY == 6


def test_mock_provider_keeps_exactly_one_fifo_worker(monkeypatch):
    monkeypatch.setenv("LLM_MAX_CONCURRENCY", "8")
    brain = LLMBrain(provider_name="mock")
    try:
        assert brain.max_workers == 1
        assert len(brain.worker_threads) == 1
        assert brain._conversation_priority is False
    finally:
        brain.stop()


def test_provider_fallback_to_mock_keeps_exactly_one_worker(monkeypatch):
    monkeypatch.setenv("LLM_MAX_CONCURRENCY", "8")
    brain = LLMBrain(provider_name="not_a_real_provider")
    try:
        assert brain.provider_fallback is True
        assert brain.max_workers == 1
        assert len(brain.worker_threads) == 1
        assert brain._conversation_priority is False
    finally:
        brain.stop()


# ---------------------------------------------------------------------------
# Concurrency + real request path
# ---------------------------------------------------------------------------


def test_pool_serves_requests_concurrently(monkeypatch):
    gate = threading.Event()
    provider = _StubProvider(gate=gate)
    brain = _pool_brain(monkeypatch, provider)
    try:
        for i in range(8):
            brain.request_decision(f"H{i}", _autonomous_context(f"H{i}"))
        assert _wait_for(lambda: provider.concurrent == 6), provider.concurrent
        assert brain.queue_depth() == 2
        assert brain.stats()["in_flight"] == 6
        gate.set()
        got = {f"H{i}": _drain_decision(brain, f"H{i}") for i in range(8)}
        assert all(d is not None and d["action"] == "retreat" for d in got.values()), got
        assert provider.max_concurrent == 6
        assert _wait_for(lambda: brain.stats()["in_flight"] == 0)
        assert brain.queue_depth() == 0
    finally:
        gate.set()
        brain.stop()


def test_pool_real_path_emits_prompt_and_response_events(monkeypatch):
    emitted: list[dict] = []
    lock = threading.Lock()

    class _Bus:
        def emit(self, payload):
            with lock:
                emitted.append(payload)

    provider = _StubProvider()
    brain = _pool_brain(monkeypatch, provider)
    brain.set_event_bus(_Bus())
    try:
        for i in range(6):
            brain.request_decision(f"E{i}", _autonomous_context(f"E{i}"))
        for i in range(6):
            assert _drain_decision(brain, f"E{i}") is not None
    finally:
        brain.stop()
    sent = [e for e in emitted if e.get("type") == GameEventType.LLM_PROMPT_SENT.value]
    recv = [e for e in emitted if e.get("type") == GameEventType.LLM_RESPONSE_RECEIVED.value]
    assert len(sent) == 6 and len(recv) == 6
    assert {e["hero_key"] for e in sent} == {f"E{i}" for i in range(6)}
    assert all(e["mode"] == "decision" for e in sent + recv)


def test_pool_worker_exception_still_yields_fallback_and_print(monkeypatch, capsys):
    provider = _StubProvider(raise_exc=RuntimeError("boom 503"))
    brain = _pool_brain(monkeypatch, provider)
    try:
        brain.request_decision("Faily", _autonomous_context("Faily"))
        decision = _drain_decision(brain, "Faily")
    finally:
        brain.stop()
    assert decision is not None
    assert "Fallback" in decision.get("reasoning", "")
    assert "LLM autonomous request failed for Faily" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Latest-request-wins supersession
# ---------------------------------------------------------------------------


def test_queued_decision_is_replaced_in_place_by_newer_request(monkeypatch):
    gate = threading.Event()
    brain = _pool_brain(monkeypatch, _StubProvider(), workers=1)
    rec = _Recorder(brain, gate)
    try:
        brain.request_decision("A", {"marker": "a1"})
        assert rec.started.wait(5.0)  # worker busy with A
        brain.request_decision("B", {"marker": "b1"})
        brain.request_decision("C", {"marker": "c1"})
        brain.request_decision("B", {"marker": "b2"})  # supersedes queued b1, keeps B's slot
        assert brain.queue_depth() == 2
        assert brain.stats()["superseded_queued"] == 1
        gate.set()
        assert _drain_decision(brain, "B")["reasoning"] == "b2"
        assert _drain_decision(brain, "C")["reasoning"] == "c1"
    finally:
        gate.set()
        brain.stop()
    assert [o[2] for o in rec.order] == ["a1", "b2", "c1"]


def test_superseded_in_flight_reply_never_answers_newer_request(monkeypatch):
    gate = threading.Event()
    brain = _pool_brain(monkeypatch, _StubProvider(), workers=1)
    rec = _Recorder(brain, gate)
    seen: list[dict] = []
    try:
        brain.request_decision("A", {"marker": "old"})
        assert rec.started.wait(5.0)  # 'old' is in flight
        brain.request_decision("A", {"marker": "new"})
        gate.set()
        end = time.monotonic() + 5.0
        while time.monotonic() < end and not seen:
            d = brain.get_decision("A")
            if d is not None:
                seen.append(d)
            time.sleep(0.001)
        assert _wait_for(lambda: brain.stats()["in_flight"] == 0)
        late = brain.get_decision("A")
        if late is not None:
            seen.append(late)
    finally:
        gate.set()
        brain.stop()
    assert [d["reasoning"] for d in seen] == ["new"]
    assert brain.stats()["superseded_in_flight"] == 1
    assert [o[2] for o in rec.order] == ["old", "new"]


def test_new_request_drops_undelivered_older_reply(monkeypatch):
    brain = _pool_brain(monkeypatch, _StubProvider(), workers=1)
    gate = threading.Event()
    rec = _Recorder(brain, None)
    try:
        brain.request_decision("A", {"marker": "first"})
        assert _wait_for(lambda: brain.has_pending_decision("A"))
        rec.gate = gate  # block the next one
        brain.request_decision("A", {"marker": "second"})
        assert brain.has_pending_decision("A") is False  # 'first' can never answer 'second'
        gate.set()
        assert _drain_decision(brain, "A")["reasoning"] == "second"
    finally:
        gate.set()
        brain.stop()


# ---------------------------------------------------------------------------
# Conversations: priority with the pool, FIFO with the mock, never dropped
# ---------------------------------------------------------------------------


def test_pool_takes_conversation_ahead_of_queued_decisions(monkeypatch):
    gate = threading.Event()
    brain = _pool_brain(monkeypatch, _StubProvider(), workers=1)
    rec = _Recorder(brain, gate)
    try:
        brain.request_decision("A", {"marker": "a"})
        assert rec.started.wait(5.0)
        brain.request_decision("B", {"marker": "b"})
        brain.request_decision("C", {"marker": "c"})
        brain.request_conversation("D", {}, [], "hello")
        gate.set()
        assert _wait_for(lambda: len(rec.order) == 4)
        assert _wait_for(lambda: brain.stats()["in_flight"] == 0)
    finally:
        gate.set()
        brain.stop()
    assert [o[0] + ":" + o[1] for o in rec.order] == [
        "decision:A", "conversation:D", "decision:B", "decision:C",
    ]


def test_mock_brain_keeps_strict_fifo_across_kinds(monkeypatch):
    gate = threading.Event()
    brain = LLMBrain(provider_name="mock")
    rec = _Recorder(brain, gate)
    try:
        brain.request_decision("A", {"marker": "a"})
        assert rec.started.wait(5.0)
        brain.request_decision("B", {"marker": "b"})
        brain.request_conversation("D", {}, [], "hello")
        brain.request_decision("C", {"marker": "c"})
        gate.set()
        assert _wait_for(lambda: len(rec.order) == 4)
    finally:
        gate.set()
        brain.stop()
    assert [o[0] + ":" + o[1] for o in rec.order] == [
        "decision:A", "decision:B", "conversation:D", "decision:C",
    ]


def test_conversations_are_never_superseded_or_dropped(monkeypatch):
    gate = threading.Event()
    brain = _pool_brain(monkeypatch, _StubProvider(), workers=2)
    rec = _Recorder(brain, gate)
    try:
        for i in range(10):
            brain.request_decision(f"H{i}", {"marker": i})
        brain.request_conversation("Talker", {}, [], "one")
        brain.request_conversation("Talker", {}, [], "two")
        for i in range(10):
            brain.request_decision(f"H{i}", {"marker": i + 100})
        gate.set()
        assert _wait_for(lambda: brain.stats()["in_flight"] == 0 and brain.queue_depth() == 0)
    finally:
        gate.set()
        brain.stop()
    convs = [o[2] for o in rec.order if o[0] == "conversation"]
    assert convs == ["one", "two"]
    assert brain.stats()["conversations_delivered"] == 2


# ---------------------------------------------------------------------------
# Shutdown + stress
# ---------------------------------------------------------------------------


def test_stop_joins_all_idle_workers_promptly(monkeypatch):
    brain = _pool_brain(monkeypatch, _StubProvider())
    t0 = time.monotonic()
    brain.stop()
    assert time.monotonic() - t0 < 1.0
    assert not any(t.is_alive() for t in brain.worker_threads)


def test_stop_does_not_deadlock_with_a_hung_provider_call(monkeypatch):
    gate = threading.Event()  # never released before stop()
    provider = _StubProvider(gate=gate)
    brain = _pool_brain(monkeypatch, provider, workers=3)
    try:
        brain.request_decision("Hung", _autonomous_context("Hung"))
        assert _wait_for(lambda: provider.concurrent == 1)
        t0 = time.monotonic()
        brain.stop()
        elapsed = time.monotonic() - t0
        assert elapsed < 3.0, elapsed  # bounded join budget, no deadlock
        alive = [t for t in brain.worker_threads if t.is_alive()]
        assert len(alive) == 1  # only the hung one; it is a daemon
        assert all(t.daemon for t in brain.worker_threads)
    finally:
        gate.set()
    # Once the hung call returns, the retired worker exits on its own.
    assert _wait_for(lambda: not any(t.is_alive() for t in brain.worker_threads), timeout=5.0)


def test_concurrent_request_stress_latest_reply_per_hero(monkeypatch):
    brain = _pool_brain(monkeypatch, _StubProvider())
    rec = _Recorder(brain, None)
    errors: list[BaseException] = []

    def producer(hero_idx: int):
        try:
            for n in range(25):
                brain.request_decision(f"S{hero_idx}", {"marker": n})
                brain.get_decision(f"S{hero_idx}") if n % 7 == 0 else None
        except BaseException as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    try:
        threads = [threading.Thread(target=producer, args=(i,)) for i in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)
        assert not errors
        assert _wait_for(lambda: brain.stats()["in_flight"] == 0 and brain.queue_depth() == 0)
        for i in range(16):
            d = brain.get_decision(f"S{i}")
            assert d is not None and d["reasoning"] == "24", (i, d)
        stats = brain.stats()
        assert stats["decision_requests"] == 16 * 25
        # Every request was either processed or superseded while queued.
        assert len(rec.order) + stats["superseded_queued"] == 16 * 25
    finally:
        brain.stop()
