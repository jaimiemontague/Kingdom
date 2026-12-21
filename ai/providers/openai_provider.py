"""
OpenAI GPT provider implementation.
"""
from copy import copy
import os
import threading

from .base import BaseLLMProvider
from config import OPENAI_API_KEY, OPENAI_MODEL

# WK174: reasoning-model families. Reasoning tokens count against
# max_completion_tokens, so these get a generous completion budget (see the
# WK136 note in complete()) and never a temperature.
_REASONING_FAMILY_PREFIXES = ("gpt-5", "gpt-6")
# gpt-5 default ladder budget (WK136, unchanged).
_GPT5_COMPLETION_BUDGET = 2000
# Budget for gpt-6 attempts and for any attempt carrying an explicit
# OPENAI_REASONING_EFFORT: medium+ effort must never starve the visible answer.
# A cap, not a cost — only generated tokens are billed.
_REASONING_COMPLETION_BUDGET = 4000


def _env_setting(name: str) -> str | None:
    """Optional OpenAI request setting from the environment (None when unset/blank).

    ``config`` is imported above, so the repo's .env is already loaded into
    os.environ (real process env vars win). Read per provider construction so
    tests can monkeypatch the environment.
    """
    # TODO(config): OPENAI_REASONING_EFFORT / OPENAI_SERVICE_TIER belong next to OPENAI_MODEL in config.py.
    value = str(os.getenv(name, "") or "").strip().lower()
    return value or None


class OpenAIProvider(BaseLLMProvider):
    """OpenAI GPT provider."""

    def __init__(self, model: str | None = None):
        self.model = model or OPENAI_MODEL
        # WK174: optional request settings (e.g. "medium" / "fast"); None = not sent.
        self.reasoning_effort = _env_setting("OPENAI_REASONING_EFFORT")
        self.service_tier = _env_setting("OPENAI_SERVICE_TIER")
        # Flipped off (once, loudly) if the API rejects service_tier; the brain
        # calls complete() from several worker threads, hence the lock.
        self._send_service_tier = self.service_tier is not None
        self._service_tier_lock = threading.Lock()
        self.client = None
        self._init_client()

    def _init_client(self):
        """Initialize the OpenAI client."""
        if not OPENAI_API_KEY:
            print("Warning: OPENAI_API_KEY not set")
            return

        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=OPENAI_API_KEY)
        except ImportError:
            print("Warning: openai package not installed")
        except Exception as e:
            print(f"Warning: Failed to initialize OpenAI client: {e}")

    @property
    def name(self) -> str:
        return "openai"

    def is_available(self) -> bool:
        return self.client is not None and bool(OPENAI_API_KEY)

    def for_model(self, model: str):
        """Share the existing transport without changing any in-flight hero request."""
        other = copy(self)
        other.model = model
        other._service_tier_lock = threading.Lock()
        return other

    def _token_attempts(self) -> tuple:
        """Ordered request-parameter attempts (token budget + reasoning effort)."""
        model = self.model.lower()
        # WK136: gpt-5 family is a reasoning model line. Two consequences:
        # 1. Reasoning tokens count against max_completion_tokens — a small
        #    budget (600) gets entirely eaten by reasoning and the content
        #    comes back EMPTY (finish_reason=length), which the brain maps
        #    to the canned "I am thinking, Sovereign..." fallback. Give a
        #    generous budget so real text survives.
        # 2. reasoning_effort="minimal" (gpt-5+; SDK >= ~1.58 passes it
        #    through) cuts reasoning latency dramatically — right for short
        #    in-character chat. Ladder: minimal -> low -> none, in case the
        #    deployed SDK/model rejects a value or the parameter itself.
        # WK174: gpt-6 is a reasoning family too: same budget logic (bigger
        # cap), but no reasoning_effort unless configured (API default).
        # Note: temperature is deliberately never passed — gpt-5 models
        # reject non-default values.
        if model.startswith("gpt-5"):
            default = (
                {"max_completion_tokens": _GPT5_COMPLETION_BUDGET, "reasoning_effort": "minimal"},
                {"max_completion_tokens": _GPT5_COMPLETION_BUDGET, "reasoning_effort": "low"},
                {"max_completion_tokens": _GPT5_COMPLETION_BUDGET},
                {"max_tokens": 200},
            )
        elif model.startswith(_REASONING_FAMILY_PREFIXES):
            default = (
                {"max_completion_tokens": _REASONING_COMPLETION_BUDGET},
                {"max_tokens": _REASONING_COMPLETION_BUDGET},
            )
        else:
            # Older models: max_completion_tokens first, legacy max_tokens fallback.
            return (
                {"max_completion_tokens": 600},
                {"max_tokens": 200},
            )
        effort = self.reasoning_effort
        if not effort:
            return default
        # WK174: configured effort goes FIRST; the family's default ladder
        # stays behind it so a model/SDK rejecting the value or the parameter
        # still gets an answer.
        attempts = [{"max_completion_tokens": _REASONING_COMPLETION_BUDGET, "reasoning_effort": effort}]
        attempts.extend(a for a in default if a.get("reasoning_effort") != effort)
        return tuple(attempts)

    def _service_tier_for_request(self) -> str | None:
        return self.service_tier if self._send_service_tier else None

    def _drop_service_tier(self, error: Exception) -> None:
        """Stop sending service_tier for this provider instance (ONE warning line)."""
        with self._service_tier_lock:
            if not self._send_service_tier:
                return
            self._send_service_tier = False
        detail = " ".join(str(error).split())[:200]
        print(
            f"WARNING: OpenAI rejected service_tier={self.service_tier!r} for model "
            f"{self.model!r}; continuing without it ({detail})"
        )

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        timeout: float = 5.0
    ) -> str:
        """Send completion request to OpenAI."""
        if not self.is_available():
            raise RuntimeError("OpenAI client not available")

        try:
            base_kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "timeout": timeout,
            }
            last_error = None
            for token_kwargs in self._token_attempts():
                # Inner loop runs at most twice per attempt: once with
                # service_tier, once more without it if the API rejected it.
                while True:
                    service_tier = self._service_tier_for_request()
                    request = {**base_kwargs, **token_kwargs}
                    if service_tier:
                        request["service_tier"] = service_tier
                    try:
                        response = self.client.chat.completions.create(**request)
                        return (response.choices[0].message.content or "").strip()
                    except TypeError as e:
                        if service_tier and "service_tier" in str(e):
                            # Old SDK without the service_tier named param.
                            self._drop_service_tier(e)
                            continue
                        # Very old SDK without the reasoning_effort named param.
                        if "reasoning_effort" in str(e) and "reasoning_effort" in token_kwargs:
                            last_error = e
                            break
                        raise
                    except Exception as e:
                        msg = str(e)
                        if service_tier and "service_tier" in msg:
                            # WK174: tier/value not accepted — retry this same
                            # attempt without it and never send it again.
                            self._drop_service_tier(e)
                            continue
                        if (
                            "max_tokens" in msg
                            or "max_completion_tokens" in msg
                            or "reasoning_effort" in msg
                            or "unsupported_parameter" in msg
                            or "unsupported_value" in msg
                        ):
                            last_error = e
                            break
                        raise
            raise RuntimeError(last_error or "Unknown OpenAI token parameter error")

        except Exception as e:
            raise RuntimeError(f"OpenAI API error: {e}")

