"""A leader backed by a local model served by Ollama (docs/contracts.md 6.9.2, 8.9).

With memory off, each turn sends exactly one non-streaming
``POST /api/chat`` request:

- ``messages``: a ``system`` message holding ``briefing.static_text()``
  (byte-identical every turn, so Ollama can reuse its prompt cache) and a
  ``user`` message holding ``briefing.situation_text()``.
- ``format``: ``orders.schema_for(briefing.static)`` (contracts 17.6:
  phase 1's schema with fog off, the one with ``recon`` and ``message`` with
  fog on; ``construct`` is added with the economy on, and the nullable
  ``research`` object and the ``bomb`` array with tech in play: the
  briefing's ``static["tech"]`` field ids, sorted), so the reply is one JSON
  object. A ``construct``, ``research`` or ``bomb`` in the reply is passed on
  raw, like the other sections. With navy in play (``static["navy"]``) the
  schema also has ``fleet`` and the action ``land``, and for a nation with a
  staff (``static["command"]``) the ``command`` array.
- ``think``: from the constructor (default ``False``: these models otherwise
  think at length). If the server refuses the field for a model that cannot
  think, the turn is retried once without it and it is never sent again.
- ``options``: ``num_ctx``, ``num_predict`` (from ``max_output_tokens``) and
  ``temperature``; ``keep_alive`` keeps the model loaded between turns.

Context size. A prompt that does not fit ``num_ctx`` is refused by current
Ollama versions (HTTP 400) and silently cut by older ones, which would drop
part of the rules or the map without any error. Unless ``num_ctx`` is given,
it is chosen per call: the prompt's tokens are estimated conservatively from
its length (``CHARS_PER_TOKEN``), the output allowance is added, and the
smallest of ``CONTEXT_SIZES`` that fits is used. The size only ever goes up,
and it is shared by every leader using the same model on the same server:
changing ``num_ctx`` makes Ollama reload the model. A reply showing that the
prompt did not fit (an HTTP 400 saying so, or a ``prompt_eval_count`` at the
limit) is a miss with reason ``error: prompt did not fit the model's
context`` and moves later calls to the next size. A reply cut off because
prompt and output filled the context is ``truncated`` and does the same. A
``num_ctx`` given to the constructor is used as it is and never changed.

Deadline. The call runs on its own connection with a socket timeout that
leaves a small margin before ``deadline_s``, and a watchdog closes the socket
when that time is up, which also makes Ollama stop generating. Ollama may
serve one request at a time, so time spent queued behind another leader's
call counts against the deadline too.

Memory on (``briefing.static["memory"]``, contracts 8.6 and 8.9): the turn is
a tool loop of up to ``max_steps`` ``/api/chat`` calls. Every request holds the
system and situation messages, the conversation so far and ``tools`` (the
``tools.specs_for(briefing.static)`` definitions as Ollama functions), and **no
``format``**: Ollama ignores the tools when both are sent. The tool calls of a
reply run in order through one ``tools.ToolSession``; the assistant message
goes back as it came (only string or malformed ``arguments`` are replaced by
an object in the echoed copy, because Ollama refuses anything else with HTTP
400), then one ``{"role": "tool", "tool_name", "content"}`` message per call.
A successful ``submit_orders`` ends the turn. A reply without a tool call gets
a reminder as the next user message. A reply cut off by ``num_predict``
(``done_reason`` ``length``) with no tool call is not a miss while steps
remain: its text is not sent back (it would only grow the prompt); an
assistant placeholder ``CUT_OFF_PLACEHOLDER`` and the user message
``CUT_OFF_NOTE`` follow instead, and on the last step it is ``truncated``. A
cut reply that holds tool calls runs them as usual. A reply cut off because
prompt and reply filled the context is ``truncated`` at once and grows the
context for later turns. Before the last step the closing note is appended to
the last tool result (or to the reminder or the cut-off note). The reply
allowance of a step (``num_predict``, and the allowance in the context
estimate) is ``max_output_tokens`` when the constructor got one; otherwise
``DEFAULT_LOOP_OUTPUT_TOKENS`` (1024) with thinking off, and the thinking
default (4096) with thinking on; the single call above keeps its own default.
The context size is chosen once, before step 1, from the system prompt, the
situation and the JSON of the tool definitions, plus the reply allowance and
``LOOP_HEADROOM_TOKENS``; it never changes within a turn. Each step gets the
time left before the deadline. Usage is summed over every step, latency is the
whole loop, and every outcome carries the session's documents and tool log.

A general (``briefing.static["role"] == "general"``, contracts 17.6) always
gets the single call, also in a game with memory: ``format`` is the general's
schema (``unit_orders`` and ``report``), the reply allowance (``num_predict``
and the allowance in the context estimate) is the leader's own or
``GENERAL_MAX_TOKENS``, whichever is lower, and there are no tools, no
documents and no loop (``max_steps`` is not read). The context size is chosen
as for any single call and shared per server and model, so a general on his
leader's model runs at the leader's size.

An adviser (``briefing.static["role"] == "adviser"``, contracts 17.22) gets
exactly what a general gets: the single call, also in a game with memory,
with ``format`` the adviser's schema (``paper``), the constructor's ``think``
setting, and a reply allowance (``num_predict`` and the allowance in the
context estimate) of the leader's own or ``ADVISER_MAX_TOKENS``, whichever is
lower.

A briefing with a ``schema`` of its own (battle mode's ``Prompt``) gets the
single call with that schema.

Every model-side problem becomes ``LeaderResult(missed_deadline=True,
miss_reason=...)``; nothing here raises once the leader is built. Usage
(``input_tokens`` = ``prompt_eval_count``, ``output_tokens`` =
``eval_count``) and latency are reported on every call that got a reply.
Cost is always 0.0. Building the leader checks, with one quick
``GET /api/tags``, that Ollama is running and the model is installed.

Standard library only.
"""

from __future__ import annotations

import http.client
import json
import logging
import math
import socket
import threading
import time
from urllib.parse import urlsplit

from ..briefing import Briefing
from ..orders import schema_for
from .base import LeaderResult, _zero_usage
from .tools import ToolSession, specs_for, tool_specs

log = logging.getLogger(__name__)

DEFAULT_HOST = "http://127.0.0.1:11434"
THINK_LEVELS = ("low", "medium", "high", "max")
CONTEXT_SIZES = (8192, 16384, 32768)
# Measured on whole prompts: about 2.9 characters per token on qwen3.5:9b
# (2.81 to 2.97 over a fogged 15-turn game in phase 2). 2.75 keeps the
# estimate a little high. A prompt that still does not fit is refused by
# Ollama and moves the leader to the next context size.
CHARS_PER_TOKEN = 2.75
# Reply allowance when the caller gives none. Replies without thinking have
# been 100 to 450 tokens (orders, commentary and a message); 1536 leaves room
# and lets a fogged 30-region briefing fit an 8192-token context, which runs
# fully on an 8 GB GPU (16384 spills part of qwen3.5:9b to the CPU).
DEFAULT_OUTPUT_TOKENS = 1536
DEFAULT_OUTPUT_TOKENS_THINKING = 4096
# Reply allowance of each step of the memory tool loop (thinking off) when the
# caller gives none: tool-calling replies are 100 to 450 tokens, and a step cut
# off while writing prose at 1536 took about 150 s of a 300 s deadline.
DEFAULT_LOOP_OUTPUT_TOKENS = 1024
GENERAL_MAX_TOKENS = 4000     # the reply cap of a general's call (contracts 17.6)
ADVISER_MAX_TOKENS = 4000     # the reply cap of an adviser's call (contracts 17.22)
TEMPLATE_TOKENS = 64          # chat template and role markers, roughly
PROMPT_FIT_SLACK = 16         # a prompt_eval_count this close to num_ctx was cut
TAGS_TIMEOUT_S = 3.0          # the check made when the leader is built

REASON_TIMEOUT = "timeout"
REASON_TRUNCATED = "truncated"
REASON_INVALID = "invalid_output"
REASON_NO_FIT = "error: prompt did not fit the model's context"
REASON_NO_ORDERS = "no_orders"

# Phase 3 tool loop (contracts 8.6, 8.9).
DEFAULT_MAX_STEPS = 5
MAX_STEPS_LIMIT = 20
LOOP_HEADROOM_TOKENS = 2048   # room for the conversation growing within a turn
REMINDER = "Call submit_orders to end your turn; orders written as text are not read."
LAST_STEP_NOTE = "This is your last step: call submit_orders now."
# A step cut off by num_predict before any tool call (playtests of 2026-12-05:
# 3 of 12 turns spent the whole allowance on a prose analysis).
CUT_OFF_PLACEHOLDER = "(reply cut off)"
CUT_OFF_NOTE = ("Your reply was cut off because it was too long. Do not write your reasoning "
                "as text: call the tools. Call submit_orders to end your turn.")

START_HINT = "start it with `ollama serve` (or open the Ollama app)"


def _memory(briefing: Briefing) -> bool:
    """Whether the game has memory (the briefing's static ``memory``)."""
    static = getattr(briefing, "static", None)
    return isinstance(static, dict) and bool(static.get("memory"))


def _general(briefing: Briefing) -> bool:
    """Whether the briefing is a general's (its static ``role``, contracts 17.6)."""
    static = getattr(briefing, "static", None)
    return isinstance(static, dict) and static.get("role") == "general"


def _adviser(briefing: Briefing) -> bool:
    """Whether the briefing is an adviser's (its static ``role``, contracts 17.22)."""
    static = getattr(briefing, "static", None)
    return isinstance(static, dict) and static.get("role") == "adviser"


def ollama_tools(fog: bool, economy: bool = False,
                 tech_fields: tuple[str, ...] | list[str] = (),
                 navy: bool = False) -> list[dict]:
    """``tools.tool_specs(fog, economy, tech_fields, navy)`` as Ollama
    function definitions, in order."""
    return _functions(tool_specs(fog, economy, tech_fields, navy))


def _functions(specs: list[dict]) -> list[dict]:
    """Tool specs (``tools.tool_specs``, ``tools.specs_for``) as Ollama
    function definitions, in order."""
    return [{"type": "function",
             "function": {"name": spec["name"], "description": spec["description"],
                          "parameters": spec["input_schema"]}}
            for spec in specs]


def request_budget(deadline_s: float) -> float | None:
    """Seconds the HTTP call may take: the deadline minus a small margin, or
    None if no call fits."""
    margin = min(3.0, max(0.5, deadline_s * 0.05))
    budget = deadline_s - margin
    return budget if budget >= 1.0 else None


def estimate_prompt_tokens(*texts: str) -> int:
    """A deliberately high estimate of the prompt's tokens."""
    return math.ceil(sum(len(text) for text in texts) / CHARS_PER_TOKEN) + TEMPLATE_TOKENS


def pick_context(needed_tokens: int, floor: int = 0) -> int | None:
    """The smallest of ``CONTEXT_SIZES`` that holds ``needed_tokens`` and is
    at least ``floor``, or None if even the largest is too small."""
    for size in CONTEXT_SIZES:
        if size >= needed_tokens and size >= floor:
            return size
    return None


def _next_size(size: int) -> int | None:
    for candidate in CONTEXT_SIZES:
        if candidate > size:
            return candidate
    return None


class _Aborted(Exception):
    """The watchdog closed the connection at the deadline."""


class OllamaLeader:
    kind = "ollama"

    # Context size in use per (server, model), shared by every leader of the
    # game so two nations on one model never make Ollama reload it.
    _contexts: dict[tuple[str, str], int] = {}
    _contexts_lock = threading.Lock()

    def __init__(self, model: str, nation_id: str, *, host: str = DEFAULT_HOST,
                 think: bool | str = False, num_ctx: int | None = None,
                 temperature: float = 0.7, max_output_tokens: int | None = None,
                 keep_alive: str = "10m", max_steps: int = DEFAULT_MAX_STEPS):
        if not isinstance(model, str) or not model.strip():
            raise ValueError("an ollama leader needs a model name")
        if not (isinstance(think, bool) or think in THINK_LEVELS):
            raise ValueError(f"unknown think setting {think!r}; use true, false or one of "
                             f"{', '.join(THINK_LEVELS)}")
        if num_ctx is not None and (isinstance(num_ctx, bool) or not isinstance(num_ctx, int)
                                    or num_ctx < 256):
            raise ValueError("num_ctx must be a whole number of tokens, 256 or more")
        if (isinstance(temperature, bool) or not isinstance(temperature, (int, float))
                or not math.isfinite(temperature) or temperature < 0):
            raise ValueError("temperature must be a number, 0 or more")
        self._default_output = max_output_tokens is None
        if max_output_tokens is None:
            max_output_tokens = (DEFAULT_OUTPUT_TOKENS if think is False
                                 else DEFAULT_OUTPUT_TOKENS_THINKING)
        if (isinstance(max_output_tokens, bool) or not isinstance(max_output_tokens, int)
                or max_output_tokens < 1):
            raise ValueError("max_output_tokens must be a positive integer")
        if not isinstance(keep_alive, str) or not keep_alive:
            raise ValueError("keep_alive must be a duration such as \"10m\"")
        if (isinstance(max_steps, bool) or not isinstance(max_steps, int)
                or not 1 <= max_steps <= MAX_STEPS_LIMIT):
            raise ValueError(f"max_steps must be a whole number from 1 to {MAX_STEPS_LIMIT}")
        self.max_steps = max_steps
        self.model = model
        self.nation_id = nation_id
        self.think = think
        self.num_ctx = num_ctx
        self.temperature = float(temperature)
        self.max_output_tokens = max_output_tokens
        self.keep_alive = keep_alive
        self.host = host.rstrip("/") if isinstance(host, str) else host
        self._scheme, self._netloc, self._base_path = _split_host(self.host)
        self._send_think = True
        self._check_server()

    # -- setup --------------------------------------------------------------

    def _check_server(self) -> None:
        try:
            status, body = self._http("GET", "/api/tags", None, TAGS_TIMEOUT_S)
        except (OSError, http.client.HTTPException, _Aborted):
            raise ValueError(f"Ollama is not running at {self.host}: {START_HINT}, "
                             f"then start the game again") from None
        if status != 200:
            raise ValueError(f"Ollama at {self.host} answered GET /api/tags with HTTP "
                             f"{status}; check that the server is healthy") from None
        try:
            models = json.loads(body).get("models") or []
            installed = sorted({m.get("name") or m.get("model") for m in models
                                if isinstance(m, dict) and (m.get("name") or m.get("model"))})
        except (ValueError, AttributeError, TypeError):
            raise ValueError(f"the server at {self.host} did not answer like Ollama "
                             f"(GET /api/tags)") from None
        wanted = {self.model} if ":" in self.model else {self.model, f"{self.model}:latest"}
        if not wanted & set(installed):
            raise ValueError(
                f"model {self.model!r} is not installed in Ollama at {self.host}: run "
                f"`ollama pull {self.model}` (installed: {', '.join(installed) or 'none'})")

    # -- one turn -----------------------------------------------------------

    def output_allowance(self) -> int:
        """Tokens of the context kept for the reply (thinking included)."""
        return self.max_output_tokens

    def single_output_tokens(self, briefing: Briefing) -> int:
        """The reply allowance of the single call for this briefing: the
        leader's own, for a general no more than ``GENERAL_MAX_TOKENS`` and
        for an adviser no more than ``ADVISER_MAX_TOKENS``."""
        allowance = self.output_allowance()
        if _general(briefing):
            return min(allowance, GENERAL_MAX_TOKENS)
        if _adviser(briefing):
            return min(allowance, ADVISER_MAX_TOKENS)
        return allowance

    def loop_output_tokens(self) -> int:
        """The reply allowance of one step of the tool loop: the constructor's
        ``max_output_tokens``, or ``DEFAULT_LOOP_OUTPUT_TOKENS`` when none was
        given and thinking is off (thinking on keeps its larger default)."""
        if self._default_output and self.think is False:
            return DEFAULT_LOOP_OUTPUT_TOKENS
        return self.max_output_tokens

    def context_for(self, *texts: str, headroom: int = 0,
                    output: int | None = None) -> int | None:
        """The ``num_ctx`` for a prompt made of these texts (the system prompt
        and the situation; in the tool loop also the tool definitions' JSON)
        plus the reply allowance and ``headroom``, or None if none fits.
        Records the choice for later calls."""
        if self.num_ctx is not None:
            return self.num_ctx
        needed = estimate_prompt_tokens(*texts) + (self.output_allowance() if output is None
                                                  else output) + headroom
        key = self._context_key()
        with self._contexts_lock:
            size = pick_context(needed, self._contexts.get(key, 0))
            if size is not None:
                self._contexts[key] = size
        return size

    def _grow_context(self, past: int) -> None:
        """Make later calls use a context larger than ``past`` (auto mode only)."""
        if self.num_ctx is not None:
            return
        bigger = _next_size(past)
        if bigger is None:
            return
        key = self._context_key()
        with self._contexts_lock:
            if self._contexts.get(key, 0) < bigger:
                self._contexts[key] = bigger
                log.info("ollama %s: context grows to %d tokens", self.model, bigger)

    def _context_key(self) -> tuple[str, str]:
        return (self.host, self.model)

    def request(self, briefing: Briefing, num_ctx: int) -> dict:
        """The JSON body of this turn's ``/api/chat`` request. ``format`` is
        the schema the briefing's reader must send."""
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": briefing.static_text()},
                {"role": "user", "content": briefing.situation_text()},
            ],
            "format": getattr(briefing, "schema", None) or schema_for(getattr(briefing, "static", None)),
            "stream": False,
            "options": {
                "num_ctx": num_ctx,
                "num_predict": self.single_output_tokens(briefing),
                "temperature": self.temperature,
            },
            "keep_alive": self.keep_alive,
        }
        if self._send_think:
            body["think"] = self.think
        return body

    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
        # A general or an adviser makes the single call whatever ``memory``
        # says (17.6, 17.22).
        if _memory(briefing) and not _general(briefing) and not _adviser(briefing):
            return self._loop_turn(briefing, deadline_s)
        return self._single_turn(briefing, deadline_s)

    # -- memory off, a general or an adviser: one call ------------------------

    def _single_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
        started = time.perf_counter()
        budget = request_budget(deadline_s)
        if budget is None:
            return LeaderResult(orders=None, missed_deadline=True, miss_reason=REASON_TIMEOUT)
        ends_at = started + budget
        try:
            system, user = briefing.static_text(), briefing.situation_text()
        except Exception as err:   # a broken briefing is not the model's fault, but never raise
            log.warning("ollama %s: briefing could not be rendered: %r", self.model, err)
            return LeaderResult(orders=None, missed_deadline=True,
                                miss_reason=f"error: {type(err).__name__}")
        allowance = self.single_output_tokens(briefing)
        num_ctx = self.context_for(system, user, output=allowance)
        if num_ctx is None:
            log.warning("ollama %s: prompt of about %d tokens plus %d for the reply fits "
                        "none of %s", self.model, estimate_prompt_tokens(system, user),
                        allowance, CONTEXT_SIZES)
            return LeaderResult(orders=None, missed_deadline=True, miss_reason=REASON_NO_FIT)

        retried = False
        while True:
            body = self.request(briefing, num_ctx)
            remaining = ends_at - time.perf_counter()
            if remaining <= 0:
                return self._missed(REASON_TIMEOUT, started)
            try:
                status, raw = self._http("POST", "/api/chat",
                                         json.dumps(body).encode("utf-8"), remaining)
            except (_Aborted, TimeoutError, socket.timeout):
                log.warning("ollama %s: no reply within %.1fs", self.model, remaining)
                return self._missed(REASON_TIMEOUT, started)
            except (OSError, http.client.HTTPException) as err:
                log.warning("ollama %s: request to %s failed: %r", self.model, self.host, err)
                return self._missed(f"error: cannot reach Ollama at {self.host}", started)
            if status == 200:
                break
            message = _error_message(raw)
            if (status == 400 and self._send_think and not retried
                    and "think" in message.lower()):
                log.warning("ollama %s refused the think field (%s); retrying without it",
                            self.model, message)
                self._send_think = False
                retried = True
                continue
            return self._http_error(status, message, num_ctx, started)

        latency = time.perf_counter() - started
        try:
            reply = json.loads(raw)
            if not isinstance(reply, dict):
                raise ValueError("not an object")
        except (ValueError, RecursionError):      # the second: nested too deep
            log.warning("ollama %s: reply is not JSON: %r", self.model, raw[:200])
            return self._missed("error: Ollama sent an unreadable reply", started)
        usage = _usage_of(reply)

        def missed(reason: str) -> LeaderResult:
            return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason,
                                latency_s=latency, usage=usage, cost_usd=0.0)

        prompt_tokens = usage["input_tokens"]
        output_tokens = usage["output_tokens"]
        done_reason = reply.get("done_reason")
        message = reply.get("message") if isinstance(reply.get("message"), dict) else {}
        thinking = message.get("thinking")
        log.info("ollama %s for %s: num_ctx %d, prompt %d (cached %s), output %d%s, "
                 "done_reason %s, load %.1fs, latency %.1fs",
                 self.model, self.nation_id, num_ctx, prompt_tokens,
                 reply.get("prompt_eval_cached_count", "?"), output_tokens,
                 f" (thinking {len(thinking)} chars)" if isinstance(thinking, str) and thinking
                 else "", done_reason, _seconds(reply.get("load_duration")), latency)

        if prompt_tokens and prompt_tokens >= num_ctx - PROMPT_FIT_SLACK:
            # An older server cut the prompt to fit: part of the briefing is gone.
            log.warning("ollama %s: prompt_eval_count %d is at the context limit %d; the "
                        "prompt was cut", self.model, prompt_tokens, num_ctx)
            self._grow_context(num_ctx)
            return missed(REASON_NO_FIT)
        if prompt_tokens and prompt_tokens + allowance > num_ctx:
            # The estimate was low: give the next call room for a full reply.
            self._grow_context(num_ctx)
        if done_reason == "length":
            if prompt_tokens + output_tokens >= num_ctx - PROMPT_FIT_SLACK:
                self._grow_context(num_ctx)     # the context filled up, not num_predict
            return missed(REASON_TRUNCATED)
        content = message.get("content")
        try:
            orders = json.loads(content) if isinstance(content, str) else None
        except (ValueError, RecursionError):      # the second: nested too deep
            orders = None
        if not isinstance(orders, dict):
            log.warning("ollama %s: content is not a JSON object: %r", self.model,
                        (content or "")[:200] if isinstance(content, str) else content)
            return missed(REASON_INVALID)
        return LeaderResult(orders=orders, latency_s=latency, usage=usage, cost_usd=0.0)

    # -- memory on: the tool loop (contracts 8.6, 8.9) -----------------------

    def loop_request(self, messages: list[dict], tools: list[dict], num_ctx: int) -> dict:
        """The JSON body of one step of the tool loop: no ``format``."""
        body = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": False,
            "options": {
                "num_ctx": num_ctx,
                "num_predict": self.loop_output_tokens(),
                "temperature": self.temperature,
            },
            "keep_alive": self.keep_alive,
        }
        if self._send_think:
            body["think"] = self.think
        return body

    def _loop_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
        started = time.perf_counter()
        try:
            session = ToolSession(briefing)
        except Exception as err:   # a broken briefing; never raise
            log.warning("ollama %s: tool session could not start: %r", self.model, err)
            return LeaderResult(orders=None, missed_deadline=True,
                                miss_reason=f"error: {type(err).__name__}", tool_log=[])
        usage = _zero_usage()
        steps = 0

        def finish(orders: dict | None = None, reason: str | None = None) -> LeaderResult:
            return LeaderResult(orders=orders, missed_deadline=orders is None,
                                miss_reason=None if orders is not None else reason,
                                latency_s=time.perf_counter() - started, usage=dict(usage),
                                cost_usd=0.0, documents=session.documents(),
                                tool_log=session.log(), steps=steps)

        try:
            budget = request_budget(deadline_s)
            if budget is None:
                return finish(reason=REASON_TIMEOUT)
            ends_at = started + budget
            try:
                system, user = briefing.static_text(), briefing.situation_text()
            except Exception as err:
                log.warning("ollama %s: briefing could not be rendered: %r", self.model, err)
                return finish(reason=f"error: {type(err).__name__}")
            tools = _functions(specs_for(getattr(briefing, "static", None)))
            tools_json = json.dumps(tools)
            # Chosen once for the whole turn: changing num_ctx mid-turn reloads the model.
            allowance = self.loop_output_tokens()
            num_ctx = self.context_for(system, user, tools_json, headroom=LOOP_HEADROOM_TOKENS,
                                       output=allowance)
            if num_ctx is None:
                log.warning("ollama %s: prompt of about %d tokens plus %d for the reply and %d of "
                            "loop headroom fits none of %s", self.model,
                            estimate_prompt_tokens(system, user, tools_json),
                            allowance, LOOP_HEADROOM_TOKENS, CONTEXT_SIZES)
                return finish(reason=REASON_NO_FIT)

            if self.max_steps == 1:      # no tool result or reminder will carry the note
                user = user + "\n\n" + LAST_STEP_NOTE
            messages: list[dict] = [{"role": "system", "content": system},
                                    {"role": "user", "content": user}]
            retried = False
            while steps < self.max_steps:
                remaining = ends_at - time.perf_counter()
                if remaining <= 0:
                    return finish(reason=REASON_TIMEOUT)
                body = self.loop_request(messages, tools, num_ctx)
                step_started = time.perf_counter()
                try:
                    status, raw = self._http("POST", "/api/chat",
                                             json.dumps(body).encode("utf-8"), remaining)
                except (_Aborted, TimeoutError, socket.timeout):
                    steps += 1
                    log.warning("ollama %s: no reply within %.1fs (step %d)", self.model,
                                remaining, steps)
                    return finish(reason=REASON_TIMEOUT)
                except (OSError, http.client.HTTPException) as err:
                    steps += 1
                    log.warning("ollama %s: request to %s failed: %r", self.model, self.host, err)
                    return finish(reason=f"error: cannot reach Ollama at {self.host}")
                if status != 200:
                    message = _error_message(raw)
                    if (status == 400 and self._send_think and not retried
                            and "think" in message.lower()):
                        # Not a step: the request never reached the model.
                        log.warning("ollama %s refused the think field (%s); retrying without it",
                                    self.model, message)
                        self._send_think = False
                        retried = True
                        continue
                    steps += 1
                    return finish(reason=self._http_error_reason(status, message, num_ctx))
                steps += 1
                try:
                    reply = json.loads(raw)
                    if not isinstance(reply, dict):
                        raise ValueError("not an object")
                except (ValueError, RecursionError):
                    log.warning("ollama %s: reply is not JSON: %r", self.model, raw[:200])
                    return finish(reason="error: Ollama sent an unreadable reply")
                step_usage = _usage_of(reply)
                usage["input_tokens"] += step_usage["input_tokens"]
                usage["output_tokens"] += step_usage["output_tokens"]
                prompt_tokens = step_usage["input_tokens"]
                output_tokens = step_usage["output_tokens"]
                done_reason = reply.get("done_reason")
                message = reply.get("message") if isinstance(reply.get("message"), dict) else None
                calls = _tool_calls(message)
                thinking = message.get("thinking") if message else None
                log.info("ollama %s for %s: step %d/%d, num_ctx %d, prompt %d (cached %s), "
                         "output %d%s, done_reason %s, %.1fs, tools [%s]",
                         self.model, self.nation_id, steps, self.max_steps, num_ctx, prompt_tokens,
                         reply.get("prompt_eval_cached_count", "?"), output_tokens,
                         f" (thinking {len(thinking)} chars)" if isinstance(thinking, str) and thinking
                         else "", done_reason, time.perf_counter() - step_started,
                         ", ".join(str(name)[:40] for name, _ in calls))

                if prompt_tokens and prompt_tokens >= num_ctx - PROMPT_FIT_SLACK:
                    log.warning("ollama %s: prompt_eval_count %d is at the context limit %d; the "
                                "prompt was cut", self.model, prompt_tokens, num_ctx)
                    self._grow_context(num_ctx)
                    return finish(reason=REASON_NO_FIT)
                if (steps == 1 and prompt_tokens and prompt_tokens + allowance
                        + LOOP_HEADROOM_TOKENS > num_ctx):
                    # The estimate was low: give later turns their full room.
                    self._grow_context(num_ctx)
                last_is_next = steps == self.max_steps - 1
                if done_reason == "length":
                    if prompt_tokens + output_tokens >= num_ctx - PROMPT_FIT_SLACK:
                        self._grow_context(num_ctx)     # the context filled up, not num_predict
                        return finish(reason=REASON_TRUNCATED)
                    if not calls:
                        # The reply allowance ran out on prose. The cut text is not
                        # sent back (it would only grow the prompt); a placeholder
                        # keeps the roles alternating.
                        if steps >= self.max_steps:
                            return finish(reason=REASON_TRUNCATED)
                        log.info("ollama %s for %s: step %d was cut off without a tool call; "
                                 "asking again", self.model, self.nation_id, steps)
                        text = CUT_OFF_NOTE + (" " + LAST_STEP_NOTE if last_is_next else "")
                        messages.append({"role": "assistant", "content": CUT_OFF_PLACEHOLDER})
                        messages.append({"role": "user", "content": text})
                        continue
                    # A cut reply that holds tool calls: they are complete, so run them.

                messages.append(_echoed(message))
                if not calls:
                    if steps < self.max_steps:
                        text = REMINDER + (" " + LAST_STEP_NOTE if last_is_next else "")
                        messages.append({"role": "user", "content": text})
                    continue
                results: list[dict] = []
                for name, args in calls:
                    outcome = session.call(name, args)
                    if outcome.orders is not None:
                        return finish(orders=outcome.orders)   # later calls are skipped
                    results.append({"role": "tool",
                                    "tool_name": name if isinstance(name, str) else "",
                                    "content": outcome.text})
                if last_is_next:
                    results[-1]["content"] += "\n\n" + LAST_STEP_NOTE
                messages.extend(results)
            return finish(reason=REASON_NO_ORDERS)
        except Exception as exc:     # a bug here must not lose the turn's documents
            log.exception("ollama %s: tool loop failed for %s", self.model, self.nation_id)
            return finish(reason=f"error: {type(exc).__name__}")

    # -- misses ---------------------------------------------------------------

    def _http_error_reason(self, status: int, message: str, num_ctx: int) -> str:
        log.warning("ollama %s: HTTP %d from %s: %s", self.model, status, self.host, message)
        lowered = message.lower()
        if status == 400 and "context" in lowered and ("longer" in lowered or "exceed" in lowered):
            self._grow_context(num_ctx)
            return REASON_NO_FIT
        if status == 404:
            return f"error: model {self.model} not found in Ollama (404)"
        return f"error: Ollama HTTP error ({status})"

    def _http_error(self, status: int, message: str, num_ctx: int,
                    started: float) -> LeaderResult:
        return self._missed(self._http_error_reason(status, message, num_ctx), started)

    def _missed(self, reason: str, started: float) -> LeaderResult:
        return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason,
                            latency_s=time.perf_counter() - started, usage=_zero_usage(),
                            cost_usd=0.0)

    # -- HTTP ---------------------------------------------------------------

    def _http(self, method: str, path: str, body: bytes | None,
              timeout: float) -> tuple[int, bytes]:
        """One request on a fresh connection, never longer than ``timeout``.

        The socket timeout bounds each wait; the watchdog bounds the whole
        call and closes the socket, so Ollama sees the client go away and
        stops generating. Proxies are never used."""
        cls = http.client.HTTPSConnection if self._scheme == "https" else http.client.HTTPConnection
        conn = cls(self._netloc, timeout=timeout)
        fired = threading.Event()

        def abort() -> None:
            fired.set()
            sock = conn.sock
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    sock.close()
                except OSError:
                    pass

        watchdog = threading.Timer(timeout, abort)
        watchdog.daemon = True
        watchdog.start()
        try:
            headers = {"Accept": "application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            conn.request(method, self._base_path + path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            if fired.is_set():
                raise _Aborted()
            return response.status, data
        except (OSError, http.client.HTTPException):
            if fired.is_set():
                raise _Aborted() from None
            raise
        finally:
            watchdog.cancel()
            conn.close()


def _split_host(host: object) -> tuple[str, str, str]:
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a URL such as http://127.0.0.1:11434")
    text = host.strip()
    if "://" not in text:
        text = "http://" + text
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not a usable Ollama address: {host!r} "
                         f"(use one like http://127.0.0.1:11434)")
    try:
        parts.port
    except ValueError:
        raise ValueError(f"not a usable Ollama address: {host!r} (bad port)") from None
    return parts.scheme, parts.netloc, parts.path.rstrip("/")


def _error_message(raw: bytes) -> str:
    """Ollama's ``{"error": "..."}`` text, or the start of the body."""
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("error"), str):
            return data["error"][:500]
    except ValueError:
        pass
    return raw[:200].decode("utf-8", "replace")


def _parse_arguments(arguments: object) -> object:
    """A tool call's arguments: an object as sent, or parsed from a JSON
    string; a string that does not parse is passed through, so the tool
    session reports it to the model."""
    if isinstance(arguments, str):
        try:
            return json.loads(arguments)
        except (ValueError, RecursionError):
            return arguments
    return arguments


def _tool_calls(message: dict | None) -> list[tuple[object, object]]:
    """``(name, arguments)`` of every usable tool call in a reply message, in
    order. Entries that are not ``{"function": {...}}`` are skipped; a name
    that is not a string still goes to the tool session, which reports it."""
    if not isinstance(message, dict):
        return []
    raw = message.get("tool_calls")
    if not isinstance(raw, list):
        return []
    calls = []
    for entry in raw:
        function = entry.get("function") if isinstance(entry, dict) else None
        if isinstance(function, dict):
            calls.append((function.get("name"), _parse_arguments(function.get("arguments"))))
    return calls


def _echoed(message: dict | None) -> dict:
    """The assistant message to send back: as it came, except that tool calls
    Ollama would refuse (HTTP 400 for ``arguments`` that are not an object,
    checked on 2026-12-05) are repaired in this copy. A missing message
    becomes an empty assistant turn, so two user messages never follow each
    other."""
    if not isinstance(message, dict):
        return {"role": "assistant", "content": ""}
    raw = message.get("tool_calls")
    if raw is None:
        return message
    if not isinstance(raw, list):
        return {key: value for key, value in message.items() if key != "tool_calls"}
    fixed, changed = [], False
    for entry in raw:
        function = entry.get("function") if isinstance(entry, dict) else None
        if not isinstance(function, dict):
            changed = True
            continue
        name, arguments = function.get("name"), function.get("arguments")
        if not isinstance(name, str) or not isinstance(arguments, dict):
            parsed = _parse_arguments(arguments)
            function = {**function, "name": name if isinstance(name, str) else "",
                        "arguments": parsed if isinstance(parsed, dict) else {}}
            entry = {**entry, "function": function}
            changed = True
        fixed.append(entry)
    if not changed:
        return message
    echoed = {key: value for key, value in message.items() if key != "tool_calls"}
    if fixed:
        echoed["tool_calls"] = fixed
    return echoed


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _usage_of(reply: dict) -> dict:
    usage = _zero_usage()
    usage["input_tokens"] = _count(reply.get("prompt_eval_count"))
    usage["output_tokens"] = _count(reply.get("eval_count"))
    return usage


def _seconds(nanoseconds: object) -> float:
    return _count(nanoseconds) / 1e9
