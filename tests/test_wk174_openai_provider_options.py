"""WK174: OpenAIProvider honours OPENAI_REASONING_EFFORT / OPENAI_SERVICE_TIER.

Owner directive (2026-12-16): play-test LLM heroes on gpt-6-luna, fast tier,
medium reasoning effort. All tests use a fake chat.completions client — NO
network, no credentials read, no SDK client constructed.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from ai.providers import openai_provider

_MESSAGES_KEY = "messages"


class _FakeCompletions:
    """Records every create(**kwargs); optional rejection rules per call."""

    def __init__(self, reject=None, content="ok"):
        # reject: callable(kwargs) -> Exception | None
        self.reject = reject
        self.content = content
        self.calls: list[dict] = []
        self._lock = threading.Lock()

    def create(self, **kwargs):
        with self._lock:
            self.calls.append(dict(kwargs))
        if self.reject is not None:
            err = self.reject(kwargs)
            if err is not None:
                raise err
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))],
            service_tier=kwargs.get("service_tier"),
        )


def _provider(monkeypatch, model, fake, *, effort=None, tier=None):
    if effort is None:
        monkeypatch.delenv("OPENAI_REASONING_EFFORT", raising=False)
    else:
        monkeypatch.setenv("OPENAI_REASONING_EFFORT", effort)
    if tier is None:
        monkeypatch.delenv("OPENAI_SERVICE_TIER", raising=False)
    else:
        monkeypatch.setenv("OPENAI_SERVICE_TIER", tier)
    client = SimpleNamespace(chat=SimpleNamespace(completions=fake))
    monkeypatch.setattr(openai_provider, "OPENAI_API_KEY", "offline-test-key")
    monkeypatch.setattr(
        openai_provider.OpenAIProvider,
        "_init_client",
        lambda provider: setattr(provider, "client", client),
    )
    return openai_provider.OpenAIProvider(model=model)


def _shape(call: dict) -> dict:
    """Request kwargs minus the (large, unchanging) messages list."""
    return {k: v for k, v in call.items() if k != _MESSAGES_KEY}


def _reject_all(kwargs):
    return RuntimeError("Error code: 400 - unsupported_parameter")


# ---------------------------------------------------------------------------
# 1. The configured request: gpt-6-luna + medium + fast
# ---------------------------------------------------------------------------


def test_gpt6_luna_sends_configured_effort_and_service_tier(monkeypatch):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    assert p.complete("SYS", "USER", timeout=5.0) == "ok"
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call == {
        "model": "gpt-6-luna",
        "messages": [
            {"role": "system", "content": "SYS"},
            {"role": "user", "content": "USER"},
        ],
        "timeout": 5.0,
        "max_completion_tokens": 4000,
        "reasoning_effort": "medium",
        "service_tier": "fast",
    }
    assert "temperature" not in call and "max_tokens" not in call


def test_env_values_are_normalized_and_blank_means_unset(monkeypatch):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="  Medium ", tier=" FAST")
    assert p.reasoning_effort == "medium"
    assert p.service_tier == "fast"
    p2 = _provider(monkeypatch, "gpt-6-luna", fake, effort="   ", tier="")
    assert p2.reasoning_effort is None
    assert p2.service_tier is None


def test_settings_read_at_construction_time(monkeypatch):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    # Changing the env after construction does not affect this instance.
    monkeypatch.setenv("OPENAI_REASONING_EFFORT", "high")
    monkeypatch.delenv("OPENAI_SERVICE_TIER", raising=False)
    p.complete("s", "u")
    assert fake.calls[-1]["reasoning_effort"] == "medium"
    assert fake.calls[-1]["service_tier"] == "fast"


# ---------------------------------------------------------------------------
# 2. Unset settings: gpt-5 byte-for-byte as before, no new kwargs elsewhere
# ---------------------------------------------------------------------------


def test_unset_gpt5_full_ladder_byte_for_byte_unchanged(monkeypatch):
    fake = _FakeCompletions(reject=_reject_all)
    p = _provider(monkeypatch, "gpt-5-nano", fake)
    with pytest.raises(RuntimeError):
        p.complete("sys", "user", timeout=30.0)
    # Exactly the pre-WK174 ladder (minimal -> low -> none -> legacy max_tokens).
    assert [_shape(c) for c in fake.calls] == [
        {"model": "gpt-5-nano", "timeout": 30.0, "max_completion_tokens": 2000, "reasoning_effort": "minimal"},
        {"model": "gpt-5-nano", "timeout": 30.0, "max_completion_tokens": 2000, "reasoning_effort": "low"},
        {"model": "gpt-5-nano", "timeout": 30.0, "max_completion_tokens": 2000},
        {"model": "gpt-5-nano", "timeout": 30.0, "max_tokens": 200},
    ]
    assert all(list(c.keys())[:3] == ["model", "messages", "timeout"] for c in fake.calls)


def test_unset_other_models_get_no_new_kwargs(monkeypatch):
    fake = _FakeCompletions(reject=_reject_all)
    p = _provider(monkeypatch, "gpt-4o-mini", fake)
    with pytest.raises(RuntimeError):
        p.complete("sys", "user")
    assert [_shape(c) for c in fake.calls] == [
        {"model": "gpt-4o-mini", "timeout": 5.0, "max_completion_tokens": 600},
        {"model": "gpt-4o-mini", "timeout": 5.0, "max_tokens": 200},
    ]


def test_unset_gpt6_is_reasoning_family_without_effort_or_tier(monkeypatch):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-6-luna", fake)
    assert p.complete("sys", "user") == "ok"
    assert _shape(fake.calls[0]) == {
        "model": "gpt-6-luna",
        "timeout": 5.0,
        "max_completion_tokens": 4000,
    }


def test_effort_not_sent_to_non_reasoning_models_but_tier_is(monkeypatch):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-4o-mini", fake, effort="medium", tier="fast")
    p.complete("sys", "user")
    call = fake.calls[0]
    assert "reasoning_effort" not in call
    assert call["service_tier"] == "fast"
    assert call["max_completion_tokens"] == 600


def test_gpt5_with_env_effort_tries_it_first_then_default_ladder(monkeypatch):
    fake = _FakeCompletions(reject=_reject_all)
    p = _provider(monkeypatch, "gpt-5-mini", fake, effort="medium")
    with pytest.raises(RuntimeError):
        p.complete("sys", "user")
    efforts = [c.get("reasoning_effort") for c in fake.calls]
    assert efforts == ["medium", "minimal", "low", None, None]
    assert fake.calls[0]["max_completion_tokens"] >= 2000
    assert all("service_tier" not in c for c in fake.calls)


# ---------------------------------------------------------------------------
# 3. Rejection fallbacks
# ---------------------------------------------------------------------------


def test_effort_value_rejected_falls_back_to_api_default(monkeypatch):
    def reject(kwargs):
        if kwargs.get("reasoning_effort") == "medium":
            return RuntimeError(
                "Error code: 400 - {'error': {'message': \"Unsupported value: 'reasoning_effort' "
                "does not support 'medium' with this model.\", 'param': 'reasoning_effort', "
                "'code': 'unsupported_value'}}"
            )
        return None

    fake = _FakeCompletions(reject=reject, content="default-effort")
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    assert p.complete("sys", "user") == "default-effort"
    assert len(fake.calls) == 2
    assert "reasoning_effort" not in fake.calls[1]
    assert fake.calls[1]["max_completion_tokens"] >= 2000
    # service_tier was not the problem — it is still sent.
    assert fake.calls[1]["service_tier"] == "fast"


def test_effort_parameter_unknown_to_old_sdk_falls_back(monkeypatch):
    def reject(kwargs):
        if "reasoning_effort" in kwargs:
            return TypeError("create() got an unexpected keyword argument 'reasoning_effort'")
        return None

    fake = _FakeCompletions(reject=reject)
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium")
    assert p.complete("sys", "user") == "ok"
    assert "reasoning_effort" not in fake.calls[-1]


def test_service_tier_rejected_retries_without_it_and_remembers(monkeypatch, capsys):
    def reject(kwargs):
        if "service_tier" in kwargs:
            return RuntimeError(
                "Error code: 400 - {'error': {'message': \"Invalid value for 'service_tier'\", "
                "'param': 'service_tier', 'code': 'invalid_value'}}"
            )
        return None

    fake = _FakeCompletions(reject=reject, content="no-tier")
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    assert p.complete("sys", "user") == "no-tier"
    # Same attempt retried without the tier: effort + budget unchanged.
    assert len(fake.calls) == 2
    assert fake.calls[0]["service_tier"] == "fast"
    assert _shape(fake.calls[1]) == {
        "model": "gpt-6-luna",
        "timeout": 5.0,
        "max_completion_tokens": 4000,
        "reasoning_effort": "medium",
    }
    # Remembered per instance: the next request never sends it.
    assert p.complete("sys", "user") == "no-tier"
    assert len(fake.calls) == 3
    assert "service_tier" not in fake.calls[2]
    out = capsys.readouterr().out
    warnings = [line for line in out.splitlines() if "service_tier" in line and "WARNING" in line]
    assert len(warnings) == 1, out


def test_service_tier_unknown_to_old_sdk_typeerror(monkeypatch, capsys):
    def reject(kwargs):
        if "service_tier" in kwargs:
            return TypeError("create() got an unexpected keyword argument 'service_tier'")
        return None

    fake = _FakeCompletions(reject=reject)
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    assert p.complete("sys", "user") == "ok"
    assert "service_tier" not in fake.calls[-1]
    assert fake.calls[-1]["reasoning_effort"] == "medium"
    assert capsys.readouterr().out.count("WARNING") == 1


def test_both_parameters_rejected_still_answers(monkeypatch):
    def reject(kwargs):
        if "service_tier" in kwargs:
            return RuntimeError("unsupported_value: 'service_tier' 'fast' is not supported")
        if "reasoning_effort" in kwargs:
            return RuntimeError("unsupported_parameter: 'reasoning_effort' is not supported")
        return None

    fake = _FakeCompletions(reject=reject, content="plain")
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    assert p.complete("sys", "user") == "plain"
    last = fake.calls[-1]
    assert "service_tier" not in last and "reasoning_effort" not in last
    assert last["max_completion_tokens"] >= 2000


def test_service_tier_warning_printed_once_across_worker_threads(monkeypatch, capsys):
    """The brain's pool calls complete() concurrently: still ONE warning line."""
    barrier = threading.Barrier(6)

    def reject(kwargs):
        if "service_tier" in kwargs:
            return RuntimeError("'param': 'service_tier', 'code': 'unsupported_value'")
        return None

    fake = _FakeCompletions(reject=reject)
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    results: list[str] = []

    def call():
        barrier.wait(timeout=5.0)
        results.append(p.complete("sys", "user"))

    threads = [threading.Thread(target=call) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)
    assert results == ["ok"] * 6
    out = capsys.readouterr().out
    assert sum(1 for line in out.splitlines() if "WARNING" in line) == 1, out
    assert p._send_service_tier is False


def test_unrelated_errors_still_raise_without_walking_the_ladder(monkeypatch):
    fake = _FakeCompletions(reject=lambda kw: RuntimeError("Error code: 401 - invalid api key"))
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    with pytest.raises(RuntimeError, match="OpenAI API error"):
        p.complete("sys", "user")
    assert len(fake.calls) == 1
    assert p._send_service_tier is True  # a 401 is not a service_tier rejection


# ---------------------------------------------------------------------------
# 4. Empty-content protection (WK136) for the new family
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("effort", [None, "medium", "high"])
def test_reasoning_family_budget_never_starves_visible_answer(monkeypatch, effort):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort=effort)
    p.complete("sys", "user")
    assert fake.calls[0]["max_completion_tokens"] >= 2000
    assert "temperature" not in fake.calls[0]


def test_empty_or_none_content_returns_empty_string(monkeypatch):
    for content in (None, "", "   "):
        fake = _FakeCompletions(content=content)
        p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
        assert p.complete("sys", "user") == ""


def test_timeout_is_forwarded(monkeypatch):
    fake = _FakeCompletions()
    p = _provider(monkeypatch, "gpt-6-luna", fake, effort="medium", tier="fast")
    p.complete("sys", "user", timeout=30.0)
    assert fake.calls[0]["timeout"] == 30.0
