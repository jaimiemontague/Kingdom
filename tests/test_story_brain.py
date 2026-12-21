"""Network-free coverage of optional storytelling on the existing worker pool."""
from types import SimpleNamespace
import threading

import pytest

import config
from ai.llm_brain import LLMBrain
from ai.providers import openai_provider
from ai.prompt_templates import FALLBACK_DECISIONS


@pytest.fixture
def make_brain(monkeypatch):
    created = []

    def make(complete, *, director_model="test-director", workers=4):
        # Exercise the real model selection and provider, with no SDK or network.
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)))
        monkeypatch.setattr(config, "KINGDOM_DIRECTOR_MODEL", director_model)
        monkeypatch.setattr(config, "KINGDOM_STORIES", True)
        monkeypatch.setenv("LLM_MAX_CONCURRENCY", str(workers))
        monkeypatch.setattr(openai_provider, "OPENAI_API_KEY", "offline")
        monkeypatch.setattr(openai_provider, "OPENAI_MODEL", "test-hero")
        monkeypatch.setattr(openai_provider.OpenAIProvider, "_init_client",
                            lambda owner: setattr(owner, "client", client))
        created.append(LLMBrain("openai"))
        return created[-1]

    yield make
    for brain in created:
        brain.stop()


def _reply(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.mark.parametrize("director_model", ["test-director", "", "test-hero"])
def test_story_routes_without_mutating_hero_model(make_brain, director_model):
    calls = []

    def complete(**params):
        calls.append(params)
        return _reply('{"choice":"one"}')

    brain = make_brain(complete, director_model=director_model)
    for director in (True, False):
        result = brain.request_story("pick", "facts", director=director).result(2)
        assert result == '{"choice":"one"}'
    assert [row["model"] for row in calls] == [director_model or "test-hero", "test-hero"]
    assert all(row["timeout"] and row["messages"][1]["content"] == "facts" for row in calls)
    assert brain.provider.model == "test-hero"


@pytest.mark.parametrize("name", ["mock", "missing"])
def test_offline_story_falls_back_immediately(monkeypatch, name):
    brain = LLMBrain(name)
    try:
        monkeypatch.setattr(brain.provider, "complete", lambda **kwargs: pytest.fail("offline"))
        for mode in (True, False):
            assert brain.request_story("choose", "[]", director=mode).result(0) == ""
        assert brain.stats()["story_requests"] == 0
    finally:
        brain.stop()


def test_failed_director_switches_model_and_repeated_outage_is_bounded(make_brain):
    calls = []

    def complete(**params):
        calls.append(params["model"])
        if params["messages"][1]["content"] == "hero":
            return _reply("still works")
        raise TimeoutError

    brain = make_brain(complete)
    for _ in range(10):
        assert brain.request_story("pick", "director", director=True).result(2) == ""
    assert calls[0] == "test-director"
    assert calls.count("test-director") == 1 and "test-hero" in calls
    assert brain.stats()["story_skipped"] > 0
    assert brain.request_story("pick", "hero").result(2) == "still works"


def test_story_switch_blocks_requests_on_live_brain(make_brain, monkeypatch):
    brain = make_brain(lambda **kwargs: pytest.fail("disabled"))
    monkeypatch.setattr(config, "KINGDOM_STORIES", False)
    assert brain.request_story("pick", "facts", director=True).result(0) == ""
    assert brain.stats()["story_requests"] == 0


def test_story_backlog_is_bounded_and_does_not_overtake_chat(make_brain, monkeypatch):
    started = threading.Event()
    release = threading.Event()
    order = []

    def complete(**params):
        message = params["messages"][1]["content"]
        order.append(message)
        if message == "first":
            started.set()
            release.wait(2)
        return _reply("chosen")

    brain = make_brain(complete, workers=1)
    monkeypatch.setattr(brain, "_process_conversation", lambda *args: order.append("chat"))
    first = brain.request_story("pick", "first")
    try:
        assert started.wait(2)
        assert brain.request_story("pick", "too many").result(0) == ""
        assert first.cancel()
    finally:
        release.set()
    # Block a normal decision so a plan and a player message are both pending.
    entered = threading.Event()
    gate = threading.Event()

    def busy(*args):
        entered.set()
        gate.wait(2)
        return {}

    monkeypatch.setattr(brain, "_process_request", busy)
    brain.request_decision("warrior", {})
    try:
        assert entered.wait(2)
        later = brain.request_story("pick", "second")
        brain.request_conversation("ranger", {}, [], "Hello")
    finally:
        gate.set()
    assert later.result(2) == "chosen"
    assert order == ["first", "chat", "second"]
    assert first.cancelled()


def test_shutdown_cancels_unclaimed_story_work(make_brain, monkeypatch):
    entered = threading.Event()
    gate = threading.Event()

    def busy(*args):
        entered.set()
        gate.wait(2)
        return {}

    brain = make_brain(lambda **kwargs: pytest.fail("cancelled request"), workers=1)
    monkeypatch.setattr(brain, "_process_request", busy)
    monkeypatch.setattr("ai.llm_brain._STOP_JOIN_BUDGET_S", 0.01)
    brain.request_decision("busy", {})
    try:
        assert entered.wait(2)
        story = brain.request_story("pick", "retired")
        brain.stop()
        assert story.cancelled() and brain.queue_depth() == 0
        assert brain.request_story("pick", "stopped").result(0) == ""
    finally:
        gate.set()


def test_hero_model_remembers_why_and_fallback_source_is_local(make_brain):
    answer = (
        '{"action":"explore","memory_used":[42],"personality_influence":"curiosity",'
        '"confidence":0.8,"decision_source":"fallback"}'
    )
    brain = make_brain(lambda **kwargs: _reply(answer))
    moment = {"type": "idle_seeking_activity", "allowed_actions": ["explore"]}
    context = {
        "wk50_autonomous": {"moment": moment},
        "situation": {"critical_health": False, "low_health": False, "in_combat": False,
                      "enemies_nearby": False, "can_shop": False},
        "inventory": {"potions": 0},
        "hero": {"gold": 0},
    }
    decision = brain._process_request("Freya", context)
    assert decision["memory_used"] == ["42"]
    assert decision["personality_influence"] == "curiosity"
    assert decision["confidence"] == 0.8
    assert "decision_source" not in decision
    moment["allowed_actions"] = ["fight"]
    fallback = brain._process_request("Freya", context)
    assert fallback["decision_source"] == "fallback"
    assert "decision_source" not in FALLBACK_DECISIONS["idle_default"]
