"""Two advisory voices. Replies can select only from a detached, public menu."""
from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass
import json

import config

DIRECTOR = """You are the game master of a living kingdom. Give attention to small
personal consequences, changing relationships and unfinished business. Vary the
pace. Respect losses, recent successes, and danger at home. Choose a founding
tradition on the opening turn. Choose who deserves an opportunity and a theme.
Never write map facts, destinations or dialogue. Return just a JSON object
{"tradition":"one supplied key","hero":"one supplied id","theme":"survey|trail|watch|quiet"}.
A quiet beat leaves ordinary routines in charge. You cannot command a hero."""

HERO = """You are this individual hero. Choose what matters to you for the next
few minutes. This is your decision. Weigh your history, ambitions, ties, fears,
health, supplies, rewards and the needs of the kingdom. You can decline. Each
choice includes a real destination, an observation and a return to report.
You can provision yourself first, invite one available ally, seek the sovereign's
blessing, or go alone. Respect another hero's refusal. Return only a JSON object
{"choice":"one offered id or pass","ally":"one offered hero id or empty string",
"supplies":true,"petition":false,"reason":"duty|curiosity|friendship|fortune|resolve"}.
Do not write locations, quests or any prose."""

ALLY = """You are the invited hero. Decide personally whether to undertake this
trip with the requester. Consider your own obligations, goals, what you know of
them, and any risk. You may refuse. Return only a JSON object
{"answer":"join|decline","reason":"duty|curiosity|friendship|fortune|resolve"}."""


@dataclass
class Turn:
    future: Future | None
    deadline: int
    payload: tuple

    def read(self, now):
        if self.future is None:
            return {}
        if not self.future.done():
            if now < self.deadline:
                return None
            self.future.cancel()
            return {}
        if self.future.cancelled() or self.future.exception() is not None:
            return {}
        try:
            raw = self.future.result()
            if not isinstance(raw, str) or len(raw) > 1024:
                return {}
            result = json.loads(raw)
        except (ValueError, RuntimeError, RecursionError):
            return {}
        # Reject unstructured prose, invented objects, floats, etc. Consumers
        # compare every token to the options that are still legal at delivery.
        if not isinstance(result, dict) or not all(type(v) in (str, bool) for v in result.values()):
            return {}
        return result


def ask(brain, prompt, briefing, now, *payload):
    request = getattr(brain, "request_story", None)
    if request is None or getattr(brain, "provider_name", None) == "mock" or getattr(brain, "provider_fallback", False):
        future = None
    else:
        future = request(prompt, json.dumps(briefing, separators=(",", ":")), director=prompt == DIRECTOR)
    return Turn(future, now + config.STORY_REPLY_WINDOW_MS, payload)
