"""
LLM Brain - coordinates LLM decision making for heroes.
Uses async calls to prevent blocking the game loop.

WK174: real (network) providers are served by a small bounded worker pool
(default 6 concurrent requests, env LLM_MAX_CONCURRENCY, clamped 1-16) so a
15-19 hero roster at ~1.5 s per call is not throttled by one serial worker.
The mock provider (requested OR substituted by the provider fallback) keeps
exactly ONE worker and strict FIFO ordering, as before.
Decision requests are latest-wins per hero: a hero's newer request replaces
its still-queued one in place, and a reply to a superseded in-flight request
is discarded instead of answering the newer one. Conversation requests are
never superseded or dropped, and with the pool they are taken ahead of queued
decision traffic.
"""
import json
import os
import threading
from collections import deque
from concurrent.futures import Future
from typing import Optional

import config
from ai.decision_moments import decision_moment_from_prompt_dict
from ai.decision_output_validator import validate_autonomous_decision
from ai.direct_prompt_validator import validate_direct_prompt_output
from ai.prompt_packs import (
    AUTONOMOUS_SYSTEM_PROMPT,
    build_autonomous_user_prompt,
    build_direct_prompt_messages,
)
from ai.prompt_templates import (
    VALID_ACTIONS,
    TOOL_ACTIONS,
    OBEY_DEFY_VALUES,
    AUTONOMOUS_ONLY_ACTIONS,
    get_fallback_decision,
)
from config import LLM_PROVIDER, LLM_TIMEOUT, CONVERSATION_TIMEOUT

# WK18: Optional event bus for dev tools — capture LLM prompts/responses (game.events is safe to import here).
try:
    from game.events import GameEventType
except ImportError:
    GameEventType = None

# WK174: worker-pool size for real providers (mock always uses ONE worker).
DEFAULT_LLM_MAX_CONCURRENCY = 6
LLM_MAX_CONCURRENCY_MIN = 1
LLM_MAX_CONCURRENCY_MAX = 16
# Total wall-time budget stop() spends joining workers (same as the old single join).
_STOP_JOIN_BUDGET_S = 2.0


def _fallback(context: dict) -> dict:
    # The fallback table shares dictionaries. Never annotate them in place.
    return {**get_fallback_decision(context), "decision_source": "fallback"}


def resolve_llm_max_concurrency() -> int:
    """Pool size for real providers: env LLM_MAX_CONCURRENCY (default 6), clamped 1-16."""
    raw = str(os.getenv("LLM_MAX_CONCURRENCY", "") or "").strip()
    try:
        value = int(raw) if raw else DEFAULT_LLM_MAX_CONCURRENCY
    except ValueError:
        value = DEFAULT_LLM_MAX_CONCURRENCY
    return max(LLM_MAX_CONCURRENCY_MIN, min(LLM_MAX_CONCURRENCY_MAX, value))


class LLMBrain:
    """
    Manages LLM decision requests and responses.
    Uses background worker thread(s) for API calls to avoid blocking.
    """

    def __init__(self, provider_name: str = None):
        self.provider_name = provider_name or LLM_PROVIDER
        # WK134: loud provider-fallback signal. True when the REQUESTED provider
        # could not be used and MockProvider was substituted; readable by UI
        # (e.g. debug overlay) without importing provider modules.
        self.provider_fallback = False
        self.provider_fallback_reason = ""
        self._fallback_notice_sent = False
        self.provider = self._create_provider()
        self.enemy_commander_enabled = False

        # Response storage: hero_key -> decision
        self.responses = {}
        # Conversation responses: hero_key -> raw text (wk14)
        self.conversation_responses = {}
        # WK174: ONE lock guards the responses, the pending-work queue and the
        # supersession bookkeeping, so "is this reply still current?" and
        # "store it" are a single atomic step.
        self.response_lock = threading.Lock()
        self._work_available = threading.Condition(self.response_lock)
        # Pending work in FIFO order: ("conversation", hero_key, payload) or
        # ("decision", hero_key) — a decision's context lives in
        # _queued_decisions so a newer request can replace it in place.
        self._queue = deque()
        self._queued_decisions = {}  # hero_key -> (seq, context), queued, not started
        self._decision_seq = {}  # hero_key -> seq of the hero's newest decision request
        self._in_flight = 0
        # Story replies are owned by one simulation. Bound both queued and in-flight
        # calls so a slow director cannot displace the player or flood the pool.
        self._stories: dict[Future, bool] = {}
        self._story_failures = {True: 0, False: 0}
        self._director_provider = self.provider
        director_model = config.KINGDOM_DIRECTOR_MODEL
        if (
            config.KINGDOM_STORIES and director_model and not self._uses_serial_worker()
            and self.provider_name == "openai" and hasattr(self.provider, "for_model")
            and director_model != self.provider.model
        ):
            self._director_provider = self.provider.for_model(director_model)
        self._stats = {
            "decision_requests": 0,
            "conversation_requests": 0,
            "story_requests": 0,
            "story_failures": 0,
            "story_skipped": 0,
            "superseded_queued": 0,
            "superseded_in_flight": 0,
            "decisions_delivered": 0,
            "conversations_delivered": 0,
            "max_queue_depth": 0,
        }

        # WK174: worker pool. Mock (requested or fallback) = ONE worker, strict
        # FIFO (today's ordering); real providers = bounded pool, conversation
        # requests taken ahead of queued decisions.
        serial = self._uses_serial_worker()
        self.max_workers = 1 if serial else resolve_llm_max_concurrency()
        self._conversation_priority = not serial
        self.worker_threads = []
        self.worker_thread = None  # first worker (backward compatible attribute)
        self.running = False
        self._generation = 0

        # WK18: Optional event bus for AI monitoring dev tools (set by engine/main).
        self._event_bus = None

        # Start the worker(s)
        self.start()

    def _uses_serial_worker(self) -> bool:
        """WK174: mock providers (requested or fallback) keep one FIFO worker."""
        if self.provider_fallback or self.provider_name == "mock":
            return True
        try:
            return str(getattr(self.provider, "name", "") or "") == "mock"
        except Exception:
            return True
    
    def set_event_bus(self, event_bus) -> None:
        """Set EventBus for emitting LLM prompt/response events (called by engine/main)."""
        self._event_bus = event_bus
        # WK134: one-shot HUD/system message when the requested provider fell
        # back to mock — surfaced via the existing HUD_MESSAGE toast bridge.
        if (
            self.provider_fallback
            and not self._fallback_notice_sent
            and event_bus is not None
            and GameEventType is not None
        ):
            self._fallback_notice_sent = True
            try:
                event_bus.emit(
                    {
                        "type": GameEventType.HUD_MESSAGE.value,
                        "text": (
                            f"LLM provider '{self.provider_name}' unavailable — "
                            "using mock AI (check API key / .env)"
                        ),
                        "color": (255, 165, 0),
                    }
                )
            except Exception:
                pass
    
    def _mock_fallback(self, reason: str):
        """WK134: substitute MockProvider LOUDLY — one warning line + flags the UI can read."""
        from ai.providers.mock_provider import MockProvider

        self.provider_fallback = True
        self.provider_fallback_reason = str(reason)
        print(
            f"WARNING: LLM provider '{self.provider_name}' unavailable "
            f"({reason}); falling back to MOCK provider — heroes will use "
            "canned decisions. Check your API key / .env."
        )
        return MockProvider()

    def _create_provider(self):
        """Create the appropriate LLM provider (WK134: loud mock fallback)."""
        try:
            if self.provider_name == "openai":
                from ai.providers.openai_provider import OpenAIProvider
                provider = OpenAIProvider()
            elif self.provider_name == "claude":
                from ai.providers.claude_provider import ClaudeProvider
                provider = ClaudeProvider()
            elif self.provider_name == "gemini":
                from ai.providers.gemini_provider import GeminiProvider
                provider = GeminiProvider()
            elif self.provider_name == "grok":
                from ai.providers.grok_provider import GrokProvider
                provider = GrokProvider()
            elif self.provider_name == "mock":
                from ai.providers.mock_provider import MockProvider
                return MockProvider()
            else:
                return self._mock_fallback(f"unknown provider name {self.provider_name!r}")
        except Exception as e:
            return self._mock_fallback(f"init failed: {e}")
        # WK134: a provider that constructed but reports unavailable (missing
        # API key / missing package) would raise on EVERY request and silently
        # degrade to static fallback decisions — substitute mock loudly instead.
        try:
            available = bool(provider.is_available())
        except Exception:
            available = False
        if not available:
            return self._mock_fallback("provider not available (missing API key or package)")
        return provider
    
    def start(self):
        """Start the background worker thread(s)."""
        if self.running:
            return

        with self._work_available:
            self._generation += 1
            generation = self._generation
        self.running = True
        self.worker_threads = [
            threading.Thread(
                target=self._worker_loop,
                args=(generation,),
                name=f"LLMBrainWorker-{i}",
                daemon=True,
            )
            for i in range(self.max_workers)
        ]
        self.worker_thread = self.worker_threads[0]
        for worker in self.worker_threads:
            worker.start()

    def stop(self):
        """Stop the background worker(s); joins all of them within one bounded budget.

        A worker blocked inside a provider call that ignores its timeout is a
        daemon thread and is left behind after the budget (as before) — it
        exits on its own once the call returns (its generation is retired).
        """
        self.running = False
        with self._work_available:
            self._generation += 1
            stories = tuple(self._stories)
            self._stories.clear()
            self._queue = deque(item for item in self._queue if item[0] != "story")
            self._work_available.notify_all()
        # Completing or cancelling futures may call user callbacks synchronously.
        for reply in stories:
            reply.cancel()
        workers = [w for w in self.worker_threads if w is not threading.current_thread()]
        # Idle workers exit at once (notify_all); the budget is split per worker
        # so the total stays bounded without reading a clock (determinism guard).
        per_worker = _STOP_JOIN_BUDGET_S / max(1, len(workers))
        for worker in workers:
            worker.join(timeout=per_worker)

    def queue_depth(self) -> int:
        """Requests waiting for a worker (not yet started)."""
        with self.response_lock:
            return len(self._queue)

    def stats(self) -> dict:
        """Snapshot of queue/pool counters (diagnostics, dev tools, harnesses)."""
        with self.response_lock:
            out = dict(self._stats)
            out["queue_depth"] = len(self._queue)
            out["in_flight"] = self._in_flight
        out["workers"] = self.max_workers
        return out

    def set_enemy_commander(self, enabled: bool) -> None:
        self.enemy_commander_enabled = bool(enabled and self.running and not self._uses_serial_worker())
        if enabled and not self.enemy_commander_enabled:
            print("[Commander] No live provider. Using normal monster AI.")

    def request_enemy_orders(self, system_prompt: str, briefing: str) -> Future:
        """Use the bounded worker pool. A reply belongs only to the requesting session."""
        reply = Future()
        with self._work_available:
            self._queue.append(("commander", reply, (system_prompt, briefing)))
            self._work_available.notify()
        return reply

    def request_story(self, system_prompt: str, briefing: str, *, director: bool = False) -> Future:
        """Return raw text for simulation-side validation, or "" to use local choices.

        Never have two game masters outstanding. Leave room for ordinary hero
        decisions and chats even if a kingdom submits many plans in one tick.
        """
        reply = Future()
        with self._work_available:
            if (
                not config.KINGDOM_STORIES or not self.running or self._uses_serial_worker()
                or self._story_failures[director] >= 2
                or len(self._stories) >= max(1, self.max_workers // 2)
                or (director and any(self._stories.values()))
            ):
                self._stats["story_skipped"] += 1
                reply.set_result("")
                return reply
            self._stories[reply] = director
            self._stats["story_requests"] += 1
            self._queue.append(("story", reply, (system_prompt, briefing, director)))
            self._stats["max_queue_depth"] = max(self._stats["max_queue_depth"], len(self._queue))
            self._work_available.notify()
        return reply

    def _process_story(self, reply: Future, system_prompt: str, briefing: str, director: bool):
        with self.response_lock:
            if reply.cancelled() or reply not in self._stories:
                self._stories.pop(reply, None)
                return
            provider = self._director_provider if director else self.provider
        try:
            result = provider.complete(system_prompt=system_prompt, user_prompt=briefing, timeout=LLM_TIMEOUT)
            text = result if isinstance(result, str) and result.strip() else ""
        except Exception:
            text = ""

        with self.response_lock:
            if reply not in self._stories:
                return  # stop() already retired this request
            del self._stories[reply]
            if text:
                self._story_failures[director] = 0
            else:
                self._stats["story_failures"] += 1
                if director and provider is not self.provider:
                    self._director_provider = self.provider
                    print("[Kingdom] Director model unavailable. Future stories will use the hero model.")
                else:
                    self._story_failures[director] += 1
                    if self._story_failures[director] == 2:
                        mode = "director" if director else "hero planning"
                        print(f"[Kingdom] Using local {mode} choices after repeated model failures.")
        # The caller can abandon an expired plan even after the network request
        # started. Claim the delivery here so cancellation cannot race set_result.
        if reply.set_running_or_notify_cancel():
            reply.set_result(text)

    def _next_request(self, generation: int):
        """Take the next request for a worker, or None (timeout / shutdown)."""
        with self._work_available:
            if not self._queue and self.running and generation == self._generation:
                self._work_available.wait(timeout=0.5)
            if not self.running or generation != self._generation or not self._queue:
                return None
            index = 0
            if self._conversation_priority:
                # Player chat never waits behind queued autonomous decisions.
                for i, entry in enumerate(self._queue):
                    if entry[0] == "conversation":
                        index = i
                        break
            entry = self._queue[index]
            del self._queue[index]
            if entry[0] in ("conversation", "commander", "story"):
                self._in_flight += 1
                return entry[0], entry[1], entry[2], 0
            hero_key = entry[1]
            queued = self._queued_decisions.pop(hero_key, None)
            if queued is None:  # defensive: bookkeeping out of sync — skip the token
                return None
            self._in_flight += 1
            seq, context = queued
            return "decision", hero_key, context, seq

    def _deliver_decision(self, hero_key, seq: int, decision) -> None:
        """Store a decision unless a newer request from this hero superseded it."""
        with self.response_lock:
            if self._decision_seq.get(hero_key) != seq:
                self._stats["superseded_in_flight"] += 1
                return
            self.responses[hero_key] = decision
            self._stats["decisions_delivered"] += 1

    def _worker_loop(self, generation: int = 0):
        """Background worker that processes LLM requests (decision or conversation)."""
        while self.running and generation == self._generation:
            item = self._next_request(generation)
            if item is None:
                continue
            mode, hero_key, context, seq = item
            try:
                if mode == "story":
                    self._process_story(hero_key, *context)
                elif mode == "commander":
                    reply = hero_key
                    if self.enemy_commander_enabled and reply.set_running_or_notify_cancel():
                        try:
                            reply.set_result(self.provider.complete(
                                system_prompt=context[0], user_prompt=context[1], timeout=LLM_TIMEOUT))
                        except Exception:
                            reply.set_result(None)
                elif mode == "conversation":
                    text = self._process_conversation(hero_key, context)
                    with self.response_lock:
                        self.conversation_responses[hero_key] = text
                        self._stats["conversations_delivered"] += 1
                else:
                    decision = self._process_request(hero_key, context)
                    self._deliver_decision(hero_key, seq, decision)
            except Exception as e:
                print(f"LLM worker error: {e}")
                if hero_key and mode == "conversation":
                    hc = {}
                    pm = ""
                    if isinstance(context, dict):
                        hc = context.get("hero_context") or {}
                        pm = str(context.get("player_message") or "")
                    with self.response_lock:
                        self.conversation_responses[hero_key] = validate_direct_prompt_output(
                            {
                                "spoken_response": "I'm at a loss for words right now.",
                                "interpreted_intent": "no_action_chat_only",
                                "tool_action": None,
                            },
                            hc,
                            pm,
                        )
            finally:
                with self.response_lock:
                    self._in_flight -= 1
    
    def _process_request(self, hero_key, context: dict) -> dict:
        """Process a single LLM request. WK65: legacy non-autonomous decision-prompt
        path removed (llm_bridge always sets wk50_autonomous); fall back safely if absent."""
        aut = context.get("wk50_autonomous")
        if isinstance(aut, dict):
            return self._process_autonomous_decision_request(hero_key, context, aut)
        return _fallback(context)

    def _process_autonomous_decision_request(
        self, hero_key: str, context: dict, aut: dict
    ) -> dict:
        """WK50 Phase 2A: autonomous moment prompt + per-moment action validation."""
        moment = decision_moment_from_prompt_dict(aut.get("moment") or {})
        if moment is None:
            return _fallback(context)
        try:
            user_prompt = build_autonomous_user_prompt(aut)
            if self._event_bus and GameEventType is not None:
                self._event_bus.emit(
                    {
                        "type": GameEventType.LLM_PROMPT_SENT.value,
                        "hero_key": hero_key,
                        "system_prompt": AUTONOMOUS_SYSTEM_PROMPT,
                        "user_prompt": user_prompt,
                        "mode": "decision",
                    }
                )
            response_text = self.provider.complete(
                system_prompt=AUTONOMOUS_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                timeout=LLM_TIMEOUT,
            )
            if self._event_bus and GameEventType is not None:
                self._event_bus.emit(
                    {
                        "type": GameEventType.LLM_RESPONSE_RECEIVED.value,
                        "hero_key": hero_key,
                        "response_text": response_text or "",
                        "mode": "decision",
                    }
                )
            parsed = self._parse_response(response_text or "")
            if parsed:
                validated = validate_autonomous_decision(parsed, moment)
                if validated:
                    if self.provider_fallback:
                        validated["decision_source"] = "fallback"
                    return validated
            return _fallback(context)
        except Exception as e:
            print(f"LLM autonomous request failed for {hero_key}: {e}")
            return _fallback(context)

    def _parse_response(self, response_text: str) -> Optional[dict]:
        """Parse the LLM response into a decision dict (WK18: includes obey_defy and tool_action)."""
        try:
            text = response_text.strip()
            start = text.find('{')
            end = text.rfind('}') + 1

            if start >= 0 and end > start:
                json_str = text[start:end]
                decision = json.loads(json_str)

                action = decision.get("action", None)
                if isinstance(action, str):
                    action = action.strip()
                # Accept tool_action as action fallback when valid
                tool_action = decision.get("tool_action", "")
                if isinstance(tool_action, str):
                    tool_action = tool_action.strip()
                if not action and tool_action and tool_action in TOOL_ACTIONS:
                    action = tool_action
                if not action:
                    return None
                if (
                    action not in VALID_ACTIONS
                    and action not in TOOL_ACTIONS
                    and action not in AUTONOMOUS_ONLY_ACTIONS
                ):
                    # WK134: autonomous-only verbs (accept_bounty) must survive
                    # parsing; the per-moment allowlist in
                    # decision_output_validator remains the real gate.
                    return None

                target = decision.get("target", "")
                reasoning = decision.get("reasoning", "")
                obey_defy = decision.get("obey_defy", "")
                if isinstance(obey_defy, str):
                    obey_defy = obey_defy.strip()
                if obey_defy not in OBEY_DEFY_VALUES:
                    obey_defy = "Obey"

                out = {
                    "action": action,
                    "target": target if isinstance(target, str) else "",
                    "reasoning": reasoning if isinstance(reasoning, str) else "",
                    "obey_defy": obey_defy,
                    "tool_action": tool_action if tool_action in TOOL_ACTIONS else action,
                    "memory_used": decision.get("memory_used"),
                    "personality_influence": decision.get("personality_influence"),
                    "confidence": decision.get("confidence"),
                }
                return out
            return None
        except json.JSONDecodeError:
            return None
    
    def _process_conversation(self, hero_key, payload: dict) -> dict:
        """Process a conversation request; returns validated direct-prompt dict (WK50 Phase 2B)."""
        try:
            hero_context = payload.get("hero_context", {})
            conversation_history = payload.get("conversation_history", [])
            player_message = payload.get("player_message", "")
            system_prompt, user_prompt = build_direct_prompt_messages(
                hero_context, conversation_history, player_message
            )
            if self._event_bus and GameEventType is not None:
                self._event_bus.emit({
                    "type": GameEventType.LLM_PROMPT_SENT.value,
                    "hero_key": hero_key,
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "mode": "conversation",
                })
            response_text = self.provider.complete(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                timeout=CONVERSATION_TIMEOUT,
            )
            if self._event_bus and GameEventType is not None:
                self._event_bus.emit({
                    "type": GameEventType.LLM_RESPONSE_RECEIVED.value,
                    "hero_key": hero_key,
                    "response_text": (response_text or "").strip(),
                    "mode": "conversation",
                })
            text = (response_text or "").strip()
            if not text:
                return validate_direct_prompt_output(
                    {
                        "spoken_response": "I am thinking, Sovereign... ask me again in a moment.",
                        "interpreted_intent": "no_action_chat_only",
                        "tool_action": None,
                    },
                    hero_context,
                    str(player_message or ""),
                )

            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                json_str = text[start:end]
                decision = json.loads(json_str)
                return validate_direct_prompt_output(
                    decision, hero_context, str(player_message or "")
                )

            return validate_direct_prompt_output(
                {
                    "spoken_response": text,
                    "interpreted_intent": "no_action_chat_only",
                    "tool_action": None,
                },
                hero_context,
                str(player_message or ""),
            )
        except Exception as e:
            print(f"Conversation request failed for {hero_key}: {e}")
            hc = payload.get("hero_context", {}) or {}
            pm = str(payload.get("player_message") or "")
            return validate_direct_prompt_output(
                {
                    "spoken_response": "I'm at a loss for words right now.",
                    "interpreted_intent": "no_action_chat_only",
                    "tool_action": None,
                },
                hc,
                pm,
            )

    def request_decision(self, hero_key, context: dict):
        """Queue a decision request for a hero (WK174: latest request wins).

        A still-queued request from the same hero is replaced in place (it keeps
        its place in line, with the new context); an in-flight one is left to
        finish but its reply is discarded. Any undelivered older reply is
        dropped so it can never answer this request.
        """
        with self._work_available:
            self.responses.pop(hero_key, None)
            seq = self._decision_seq.get(hero_key, 0) + 1
            self._decision_seq[hero_key] = seq
            self._stats["decision_requests"] += 1
            if hero_key in self._queued_decisions:
                self._queued_decisions[hero_key] = (seq, context)
                self._stats["superseded_queued"] += 1
                return
            self._queued_decisions[hero_key] = (seq, context)
            self._queue.append(("decision", hero_key))
            if len(self._queue) > self._stats["max_queue_depth"]:
                self._stats["max_queue_depth"] = len(self._queue)
            self._work_available.notify()

    def request_conversation(
        self,
        hero_key,
        hero_context: dict,
        conversation_history: list,
        player_message: str,
    ):
        """Queue a conversation request (wk14 Persona and Presence)."""
        payload = {
            "hero_context": hero_context,
            "conversation_history": conversation_history,
            "player_message": player_message,
        }
        # Never superseded or dropped (WK174); FIFO with the mock's single worker.
        with self._work_available:
            self._stats["conversation_requests"] += 1
            self._queue.append(("conversation", hero_key, payload))
            if len(self._queue) > self._stats["max_queue_depth"]:
                self._stats["max_queue_depth"] = len(self._queue)
            self._work_available.notify()

    def get_conversation_response(self, hero_key) -> Optional[dict]:
        """Get and consume a conversation response for the hero, if ready."""
        with self.response_lock:
            return self.conversation_responses.pop(hero_key, None)
    
    def get_decision(self, hero_key) -> Optional[dict]:
        """Get a decision for a hero if one is ready."""
        with self.response_lock:
            return self.responses.pop(hero_key, None)
    
    def has_pending_decision(self, hero_key) -> bool:
        """Check if a decision is pending for a hero."""
        with self.response_lock:
            return hero_key in self.responses

