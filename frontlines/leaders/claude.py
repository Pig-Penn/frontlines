"""A leader backed by one Claude API call per turn (docs/contracts.md section 6.8).

Each turn sends exactly one ``messages.create`` request:

- ``system``: ``briefing.static_text()`` as one text block marked for prompt
  caching. The text is byte-identical every turn of a run, so from the second
  turn on it is read from the cache (5-minute TTL, refreshed by every read).
- ``messages``: one user turn holding ``briefing.situation_text()``.
- ``output_config``: the effort level from the constructor (always sent: the
  default differs between models) and a JSON-schema output format built from
  ``orders.orders_schema(fog)`` (phase 1's schema with fog off, the one
  with ``recon`` and ``message`` with fog on), so the reply is one JSON object.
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
from ..orders import orders_schema
from .base import LeaderResult, _zero_usage

log = logging.getLogger(__name__)

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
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


def _fog(briefing: Briefing) -> bool:
    """Whether the game has fog of war (the briefing's static ``fog``)."""
    static = getattr(briefing, "static", None)
    return isinstance(static, dict) and bool(static.get("fog"))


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
                 max_tokens: int = 16000, client=None):
        if not isinstance(model, str) or not model:
            raise ValueError("a claude leader needs a model id")
        if effort not in EFFORT_LEVELS:
            raise ValueError(f"unknown effort {effort!r}; choose one of {', '.join(EFFORT_LEVELS)}")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")
        self.model = model
        self.nation_id = nation_id
        self.effort = effort
        self.max_tokens = max_tokens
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
        """The keyword arguments of this turn's ``messages.create`` call."""
        return {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": [{"type": "text", "text": briefing.static_text(),
                        "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": briefing.situation_text()}],
            "thinking": {"type": "adaptive"},
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema",
                           "schema": orders_schema(_fog(briefing))},
            },
            "timeout": timeout,
        }

    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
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
        except ValueError:
            return missed("invalid_output")
        if not isinstance(orders, dict):
            return missed("invalid_output")
        return LeaderResult(orders=orders, latency_s=latency, usage=usage, cost_usd=cost)

    def _missed(self, reason: str, latency: float) -> LeaderResult:
        return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason,
                            latency_s=latency, usage=_zero_usage(), cost_usd=0.0)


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
