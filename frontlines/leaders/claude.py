"""A leader backed by the Claude API (docs/contracts.md sections 6.9.1 and 8.8).

With memory off (``briefing.static["memory"]`` false) each turn sends exactly
one ``messages.create`` request:

- ``system``: ``briefing.static_text()`` as one text block marked for prompt
  caching. The text is byte-identical every turn of a run, so from the second
  turn on it is read from the cache (5-minute TTL, refreshed by every read).
- ``messages``: one user turn holding ``briefing.situation_text()``.
- ``output_config``: the effort level from the constructor (always sent: the
  default differs between models) and a JSON-schema output format,
  ``orders.schema_for(briefing.static)`` (contracts 17.6: phase 1's schema
  with fog off, the one with ``recon`` and ``message`` with fog on, plus
  ``construct`` with the economy on and, with tech in play, the nullable
  ``research`` object (from the field ids of ``static["tech"]``, sorted) and
  the ``bomb`` array (phase 5 stage B, after ``recon``, or ``builds`` without
  fog), with navy in play (``static["navy"]``) ``fleet`` and the action
  ``land``, and for a nation with a staff (``static["command"]``) the
  ``command`` array), so the reply is one JSON object.
- ``thinking``: ``{"type": "adaptive"}``, accepted by Claude Haiku 5.5,
  Sonnet 5.5, Opus 5.5 and Fable 5.2. No disabled thinking, thinking budget,
  sampling parameters, prefill, betas or server-side fallbacks: each of those
  is a 400 on at least one of these models, and a fallback would answer from
  a model the game owner did not choose.

The call is non-streaming, with SDK retries off and an HTTP timeout whose
phases add up to a little less than ``deadline_s``. Every model-side problem
becomes ``LeaderResult(missed_deadline=True, miss_reason=...)``; nothing here
raises once the leader is built. Usage, latency and cost are reported on every
call, including refused, truncated and unparseable ones. ``max_tokens``
defaults to 16000: thinking counts against it on a non-streaming call. A model
with no entry in the price table is refused when the leader is built.

With memory on the leader plays a turn as a tool loop of at most ``max_steps``
calls (contracts 8.6 and 8.8). Every call carries the same ``system``,
``thinking`` and effort as above, plus:

- ``tools``: ``tools.specs_for(briefing.static)`` in ``TOOL_NAMES`` order, each with
  ``"strict": true``, and ``tool_choice`` ``{"type": "auto"}`` (a forced
  choice is a 400 on several current models). No ``output_config.format``:
  orders arrive only as ``submit_orders`` arguments.
- top-level ``cache_control`` ``{"type": "ephemeral"}``: the API puts a
  breakpoint on the last block of the conversation, so each step reads the
  previous steps from the cache; the marker on the system block keeps tools
  and system cached on their own.
- ``messages``: the situation, then each reply's ``content`` unchanged
  (thinking blocks included) and, after it, one user message holding the
  ``tool_result`` of every call in that reply, in order, run through one
  ``tools.ToolSession``. A reply with no tool call gets a reminder instead.
  When one step is left, a closing note is added as a text block.

The turn ends at the first successful ``submit_orders`` (later calls in that
reply are not run), or as a miss: ``no_orders`` (steps used up),
``refusal``, ``truncated``, ``timeout`` (no step fits in the time left) or
``error: ...``. Every result carries the session's documents, tool log and
the number of calls made; usage and cost are summed over every call, each
call priced on its own.

A general (``briefing.static["role"] == "general"``, contracts 17.6) always
gets the single call above, also in a game with memory: the schema is the
general's (``unit_orders`` and ``report``), ``max_tokens`` is the leader's or
``GENERAL_MAX_TOKENS``, whichever is lower, and there are no tools, no
documents and no loop (``max_steps`` is not read). Misses, usage and cost are
the single call's.

An adviser (``briefing.static["role"] == "adviser"``, contracts 17.22) gets
exactly what a general gets: the single call, also in a game with memory,
with the adviser's schema (``paper``) and ``max_tokens`` the leader's or
``ADVISER_MAX_TOKENS``, whichever is lower. His system block differs from his
leader's from its first line, so it is a cache entry of its own, the same
bytes on every turn.

A briefing with a ``schema`` of its own (battle mode's ``Prompt``) gets the
single call with that schema.

This module is the only one in the project that imports ``anthropic``.
"""

from __future__ import annotations

import json
import logging
import re
import time
from functools import lru_cache
from pathlib import Path

import anthropic

from ..briefing import Briefing
from ..orders import schema_for
from .base import LeaderResult, _zero_usage
from .tools import ToolSession, specs_for

log = logging.getLogger(__name__)

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_MAX_STEPS = 6
MAX_STEPS_LIMIT = 20
GENERAL_MAX_TOKENS = 4000      # the reply cap of a general's call (contracts 17.6)
ADVISER_MAX_TOKENS = 4000      # the reply cap of an adviser's call (contracts 17.22)

# Contracts 8.6: what the model is told when it answers without a tool call,
# and when only one step is left.
REMINDER = "Call submit_orders to end your turn; orders written as text are not read."
LAST_STEP_NOTE = "This is your last step: call submit_orders now."

_clock = time.perf_counter     # the loop's clock (tests replace it)
PRICES_PATH = Path(__file__).resolve().parent.parent / "data" / "prices.json"
PRICES_FILE = "frontlines/data/prices.json"     # how messages name that file

SETUP_HINT = "run `ant auth login`, or set ANTHROPIC_API_KEY in your user environment"
NO_CREDENTIALS_MESSAGE = ("No Anthropic credentials found for the Claude leader: "
                          f"{SETUP_HINT}, then start the game again.")
BAD_CREDENTIALS_MESSAGE = ("No usable Anthropic credentials for the Claude leader (the "
                           f"configured login could not be loaded): {SETUP_HINT}, then start "
                           "the game again.")

USAGE_FIELDS = ("input_tokens", "output_tokens",
                "cache_read_input_tokens", "cache_creation_input_tokens")


def _is_general(static: object) -> bool:
    """Whether a briefing's ``static`` is a general's (contracts 17.6)."""
    return isinstance(static, dict) and static.get("role") == "general"


def _is_adviser(static: object) -> bool:
    """Whether a briefing's ``static`` is an adviser's (contracts 17.22)."""
    return isinstance(static, dict) and static.get("role") == "adviser"


def _reply_cap(static: object) -> int | None:
    """The most ``max_tokens`` a staff officer's single call may ask for:
    ``GENERAL_MAX_TOKENS`` for a general, ``ADVISER_MAX_TOKENS`` for an
    adviser, None for a leader, whose reply is not capped."""
    if _is_general(static):
        return GENERAL_MAX_TOKENS
    if _is_adviser(static):
        return ADVISER_MAX_TOKENS
    return None


class MissingCredentialsError(ValueError):
    """Raised by ``ClaudeLeader()`` when the SDK finds no credentials.

    A ``ValueError`` like the other leader-spec problems ``make_leader``
    raises, so a caller that reports those also reports this one."""


# ---------------------------------------------------------------------------
# Prices and cost
# ---------------------------------------------------------------------------

def load_prices(path: Path | str | None = None) -> dict:
    """The price table: ``{"as_of", "source", ..., "models": {model id: {...}}}``."""
    if path is None:
        return _default_prices()
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _default_prices() -> dict:
    with open(PRICES_PATH, encoding="utf-8") as f:
        return json.load(f)


def cost_usd(model: str, usage: dict, prices: dict | None = None) -> float:
    """Dollar cost of one call. ``input_tokens``, ``cache_read_input_tokens``
    and ``cache_creation_input_tokens`` are disjoint parts of the prompt, so
    each is charged at its own rate. An unknown model costs 0.0 (a
    ``ClaudeLeader`` cannot be built for one, so that never reaches a game)."""
    table = (prices if prices is not None else _default_prices()).get("models", {})
    rates = table.get(model)
    if not isinstance(rates, dict):
        return 0.0

    def tokens(name: str) -> int:
        value = usage.get(name, 0)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    inp = tokens("input_tokens")
    out = tokens("output_tokens")
    read = tokens("cache_read_input_tokens")
    write = tokens("cache_creation_input_tokens")
    long_rates = rates.get("long_context")
    if isinstance(long_rates, dict) and inp + read + write > long_rates.get(
            "above_prompt_tokens", float("inf")):
        rates = long_rates
    total = (inp * rates.get("input", 0.0) + out * rates.get("output", 0.0)
             + read * rates.get("cache_read", 0.0) + write * rates.get("cache_write", 0.0))
    return round(total / 1_000_000, 8)


# ---------------------------------------------------------------------------
# The leader
# ---------------------------------------------------------------------------

def request_timeout(deadline_s: float) -> anthropic.Timeout | None:
    """An HTTP timeout whose connect, write, pool and read phases add up to
    the deadline minus a small margin, or None if no call fits. httpx applies
    each phase separately; for a non-streaming request the read phase covers
    the whole wait for the reply, so the sum bounds the call."""
    margin = min(3.0, max(0.5, deadline_s * 0.05))
    budget = deadline_s - margin
    if budget < 1.0:
        return None
    phase = min(5.0, budget / 10)
    pool = min(1.0, phase)
    return anthropic.Timeout(connect=phase, write=phase, pool=pool,
                             read=budget - 2 * phase - pool)


class ClaudeLeader:
    kind = "claude"

    def __init__(self, model: str, nation_id: str, *, effort: str = "medium",
                 max_tokens: int = 16000, max_steps: int = DEFAULT_MAX_STEPS, client=None):
        if not isinstance(model, str) or not model:
            raise ValueError("a claude leader needs a model id")
        if effort not in EFFORT_LEVELS:
            raise ValueError(f"unknown effort {effort!r}; choose one of {', '.join(EFFORT_LEVELS)}")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")
        if (not isinstance(max_steps, int) or isinstance(max_steps, bool)
                or not 1 <= max_steps <= MAX_STEPS_LIMIT):
            raise ValueError(f"max_steps must be an integer from 1 to {MAX_STEPS_LIMIT}, "
                             f"got {max_steps!r}")
        self.model = model
        self.nation_id = nation_id
        self.effort = effort
        self.max_tokens = max_tokens
        self.max_steps = max_steps
        # A broken price file, or a model with no prices, fails at game start
        # and not after a paid call: an unpriced model would cost 0.0 on
        # paper, and the run's cost limit would never stop it.
        if not isinstance(_default_prices().get("models", {}).get(model), dict):
            raise ValueError(
                f"no prices for model {model!r}, so its cost could not be tracked or "
                f"capped: add it to {PRICES_FILE} and start the game again")
        if client is None:
            client = _default_client()
        # One call per turn: SDK retries would be extra calls and could run
        # past the deadline.
        if hasattr(client, "with_options"):
            client = client.with_options(max_retries=0)
        self._client = client

    def request(self, briefing: Briefing, timeout) -> dict:
        """The keyword arguments of this turn's ``messages.create`` call. The
        output schema is the one the briefing's reader must send; a general's
        reply is capped at ``GENERAL_MAX_TOKENS`` and an adviser's at
        ``ADVISER_MAX_TOKENS``."""
        static = getattr(briefing, "static", None)
        cap = _reply_cap(static)
        return {
            "model": self.model,
            "max_tokens": self.max_tokens if cap is None else min(self.max_tokens, cap),
            "system": [{"type": "text", "text": briefing.static_text(),
                        "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": briefing.situation_text()}],
            "thinking": {"type": "adaptive"},
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema",
                           "schema": getattr(briefing, "schema", None) or schema_for(static)},
            },
            "timeout": timeout,
        }

    def loop_request(self, briefing: Briefing, tools: list[dict], messages: list,
                     timeout) -> dict:
        """The keyword arguments of one step of the memory loop. ``tools`` is
        built once per turn; ``messages`` is copied so each step's request is
        a snapshot of the conversation at that step."""
        return {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": [{"type": "text", "text": briefing.static_text(),
                        "cache_control": {"type": "ephemeral"}}],
            "messages": list(messages),
            "tools": tools,
            "tool_choice": {"type": "auto"},
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": self.effort},
            "cache_control": {"type": "ephemeral"},
            "timeout": timeout,
        }

    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
        static = getattr(briefing, "static", None)
        # A general or an adviser makes the single call whatever ``memory``
        # says (17.6, 17.22).
        if (isinstance(static, dict) and static.get("memory")
                and not _is_general(static) and not _is_adviser(static)):
            return self._take_turn_with_tools(briefing, deadline_s)
        timeout = request_timeout(deadline_s)
        if timeout is None:
            return LeaderResult(orders=None, missed_deadline=True, miss_reason="timeout")
        kwargs = self.request(briefing, timeout)
        started = time.perf_counter()
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.AnthropicError as err:
            return self._missed(_error_reason(err, self.model), time.perf_counter() - started)
        latency = time.perf_counter() - started
        usage = _usage_of(response)
        cost = cost_usd(self.model, usage)

        def missed(reason: str) -> LeaderResult:
            return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason,
                                latency_s=latency, usage=usage, cost_usd=cost)

        stop = getattr(response, "stop_reason", None)
        if stop == "refusal":
            return missed("refusal")
        if stop in ("max_tokens", "model_context_window_exceeded"):
            return missed("truncated")
        text = "".join(getattr(block, "text", "") or "" for block in
                       getattr(response, "content", None) or []
                       if getattr(block, "type", None) == "text").strip()
        try:
            orders = json.loads(text)
        except (ValueError, RecursionError):      # the second: nested too deep
            return missed("invalid_output")
        if not isinstance(orders, dict):
            return missed("invalid_output")
        return LeaderResult(orders=orders, latency_s=latency, usage=usage, cost_usd=cost)

    def _missed(self, reason: str, latency: float) -> LeaderResult:
        return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason,
                            latency_s=latency, usage=_zero_usage(), cost_usd=0.0)

    def _take_turn_with_tools(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
        """The memory loop (contracts 8.6 and 8.8). Never raises."""
        started = _clock()
        session = ToolSession(briefing)
        usage = _zero_usage()
        totals = {"cost": 0.0, "steps": 0}

        def finish(orders: dict | None = None, reason: str | None = None) -> LeaderResult:
            return LeaderResult(orders=orders, missed_deadline=orders is None,
                                miss_reason=None if orders is not None else reason,
                                latency_s=_clock() - started, usage=dict(usage),
                                cost_usd=round(totals["cost"], 8),
                                documents=session.documents(), tool_log=session.log(),
                                steps=totals["steps"])

        try:
            # Built once: the tools render before the system prompt, so they
            # must be byte-identical on every step for the cache to hold.
            tools = [{**spec, "strict": True}
                     for spec in specs_for(getattr(briefing, "static", None))]
            first: str | list = briefing.situation_text()
            if self.max_steps == 1:      # no tool results will carry the note
                first = [{"type": "text", "text": first},
                         {"type": "text", "text": LAST_STEP_NOTE}]
            messages: list = [{"role": "user", "content": first}]
            while totals["steps"] < self.max_steps:
                timeout = request_timeout(deadline_s - (_clock() - started))
                if timeout is None:
                    return finish(reason="timeout")
                kwargs = self.loop_request(briefing, tools, messages, timeout)
                totals["steps"] += 1
                try:
                    response = self._client.messages.create(**kwargs)
                except anthropic.AnthropicError as err:
                    return finish(reason=_error_reason(err, self.model))
                step_usage = _usage_of(response)
                for name in USAGE_FIELDS:
                    usage[name] += step_usage[name]
                # Priced call by call: a rate tier depends on one call's prompt.
                totals["cost"] += cost_usd(self.model, step_usage)

                # Checked before any tool runs: a cut-off reply may hold a
                # partial tool call.
                stop = getattr(response, "stop_reason", None)
                if stop == "refusal":
                    return finish(reason="refusal")
                if stop in ("max_tokens", "model_context_window_exceeded"):
                    return finish(reason="truncated")

                content = getattr(response, "content", None) or []
                if content:              # an empty assistant message is not accepted
                    messages.append({"role": "assistant", "content": content})
                calls = [block for block in content
                         if getattr(block, "type", None) == "tool_use"]
                if not calls:
                    blocks: list[dict] = [{"type": "text", "text": REMINDER}]
                else:
                    blocks = []
                    for block in calls:
                        outcome = session.call(getattr(block, "name", None),
                                               getattr(block, "input", None))
                        if outcome.orders is not None and not outcome.is_error:
                            # Later calls in this reply are not run, and the
                            # turn ends without another call.
                            return finish(orders=outcome.orders)
                        entry = {"type": "tool_result", "tool_use_id": getattr(block, "id", ""),
                                 "content": outcome.text}
                        if outcome.is_error:
                            entry["is_error"] = True
                        blocks.append(entry)
                left = self.max_steps - totals["steps"]
                if left <= 0:
                    break
                if left == 1:
                    blocks.append({"type": "text", "text": LAST_STEP_NOTE})
                messages.append({"role": "user", "content": blocks})
            return finish(reason="no_orders")
        except Exception as exc:         # a bug here must not lose the turn's documents
            log.exception("Claude tool loop failed for %s", self.model)
            return finish(reason=f"error: {type(exc).__name__}")


def _default_client():
    """The SDK's zero-argument client, which finds credentials the standard
    way (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, an `ant auth login` profile,
    workload identity federation). The SDK only complains about missing
    credentials when a request is sent, so check here, without a network
    call, that it resolved something."""
    try:
        client = anthropic.Anthropic()
    except anthropic.CredentialsError:
        raise MissingCredentialsError(BAD_CREDENTIALS_MESSAGE) from None
    if (getattr(client, "api_key", None) is None and getattr(client, "auth_token", None) is None
            and getattr(client, "credentials", None) is None):
        raise MissingCredentialsError(NO_CREDENTIALS_MESSAGE)
    return client


def _usage_of(response) -> dict:
    usage = _zero_usage()
    reported = getattr(response, "usage", None)
    for name in USAGE_FIELDS:
        value = getattr(reported, name, None)
        if isinstance(value, int) and not isinstance(value, bool):
            usage[name] = value
    return usage


def _error_reason(err: anthropic.AnthropicError, model: str) -> str:
    """A short, fixed-form ``miss_reason``. It is stored in turn files and shown
    to the model in its next briefing, so it carries no response bodies; the
    API's own message goes to the log."""
    if isinstance(err, anthropic.APIStatusError):
        log.warning("Claude API error for %s: status %s, type %s, code %s, request %s: %s",
                    model, err.status_code, err.type, err.error_code, err.request_id,
                    err.api_message)
    if isinstance(err, anthropic.APITimeoutError):
        return "timeout"
    if isinstance(err, anthropic.AuthenticationError):
        return f"error: authentication failed (401); {SETUP_HINT}"
    if isinstance(err, anthropic.PermissionDeniedError):
        return "error: permission denied (403)" + _code(err)
    if isinstance(err, anthropic.NotFoundError):
        return f"error: model {model} not found or not available (404)"
    if isinstance(err, anthropic.RateLimitError):
        return "error: rate limited (429)" + _code(err)
    if isinstance(err, anthropic.BadRequestError):
        return "error: bad request (400)" + _code(err)
    if isinstance(err, anthropic.PaymentRequiredError):
        return "error: billing problem (402)" + _code(err)
    if isinstance(err, anthropic.OverloadedError):
        return "error: API overloaded (529)"
    if isinstance(err, anthropic.InternalServerError):
        return f"error: API server error ({err.status_code})"
    if isinstance(err, anthropic.APIStatusError):
        return f"error: API error ({err.status_code})" + _code(err)
    if isinstance(err, anthropic.APIConnectionError):
        return "error: connection to the API failed"
    if isinstance(err, anthropic.CredentialsError):
        return f"error: credentials could not be loaded; {SETUP_HINT}"
    log.warning("Claude API call failed for %s: %s", model, type(err).__name__)
    return f"error: {type(err).__name__}"


def _code(err: anthropic.APIStatusError) -> str:
    """The API's stable error code (or error type), if it looks like one."""
    code = err.error_code or err.type
    if isinstance(code, str) and _CODE.fullmatch(code):
        return f" [{code}]"
    return ""


_CODE = re.compile(r"[a-z0-9_]{1,64}")
