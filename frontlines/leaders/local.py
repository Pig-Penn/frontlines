"""A leader backed by a local model served by Ollama (docs/contracts.md 6.8).

Each turn sends exactly one non-streaming ``POST /api/chat`` request:

- ``messages``: a ``system`` message holding ``briefing.static_text()``
  (byte-identical every turn, so Ollama can reuse its prompt cache) and a
  ``user`` message holding ``briefing.situation_text()``.
- ``format``: ``orders.orders_schema(fog)`` (phase 1's schema with fog off,
  the one with ``recon`` and ``message`` with fog on), so the reply is one
  JSON object.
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
from ..orders import orders_schema
from .base import LeaderResult, _zero_usage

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
TEMPLATE_TOKENS = 64          # chat template and role markers, roughly
PROMPT_FIT_SLACK = 16         # a prompt_eval_count this close to num_ctx was cut
TAGS_TIMEOUT_S = 3.0          # the check made when the leader is built

REASON_TIMEOUT = "timeout"
REASON_TRUNCATED = "truncated"
REASON_INVALID = "invalid_output"
REASON_NO_FIT = "error: prompt did not fit the model's context"

START_HINT = "start it with `ollama serve` (or open the Ollama app)"


def _fog(briefing: Briefing) -> bool:
    """Whether the game has fog of war (the briefing's static ``fog``)."""
    static = getattr(briefing, "static", None)
    return isinstance(static, dict) and bool(static.get("fog"))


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
                 keep_alive: str = "10m"):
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
        if max_output_tokens is None:
            max_output_tokens = (DEFAULT_OUTPUT_TOKENS if think is False
                                 else DEFAULT_OUTPUT_TOKENS_THINKING)
        if (isinstance(max_output_tokens, bool) or not isinstance(max_output_tokens, int)
                or max_output_tokens < 1):
            raise ValueError("max_output_tokens must be a positive integer")
        if not isinstance(keep_alive, str) or not keep_alive:
            raise ValueError("keep_alive must be a duration such as \"10m\"")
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

    def context_for(self, system: str, user: str) -> int | None:
        """The ``num_ctx`` for a prompt made of these two texts, or None if
        none fits. Records the choice for later calls."""
        if self.num_ctx is not None:
            return self.num_ctx
        needed = estimate_prompt_tokens(system, user) + self.output_allowance()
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
        """The JSON body of this turn's ``/api/chat`` request."""
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": briefing.static_text()},
                {"role": "user", "content": briefing.situation_text()},
            ],
            "format": orders_schema(_fog(briefing)),
            "stream": False,
            "options": {
                "num_ctx": num_ctx,
                "num_predict": self.max_output_tokens,
                "temperature": self.temperature,
            },
            "keep_alive": self.keep_alive,
        }
        if self._send_think:
            body["think"] = self.think
        return body

    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult:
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
        num_ctx = self.context_for(system, user)
        if num_ctx is None:
            log.warning("ollama %s: prompt of about %d tokens plus %d for the reply fits "
                        "none of %s", self.model, estimate_prompt_tokens(system, user),
                        self.output_allowance(), CONTEXT_SIZES)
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
        except ValueError:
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
        if prompt_tokens and prompt_tokens + self.output_allowance() > num_ctx:
            # The estimate was low: give the next call room for a full reply.
            self._grow_context(num_ctx)
        if done_reason == "length":
            if prompt_tokens + output_tokens >= num_ctx - PROMPT_FIT_SLACK:
                self._grow_context(num_ctx)     # the context filled up, not num_predict
            return missed(REASON_TRUNCATED)
        content = message.get("content")
        try:
            orders = json.loads(content) if isinstance(content, str) else None
        except ValueError:
            orders = None
        if not isinstance(orders, dict):
            log.warning("ollama %s: content is not a JSON object: %r", self.model,
                        (content or "")[:200] if isinstance(content, str) else content)
            return missed(REASON_INVALID)
        return LeaderResult(orders=orders, latency_s=latency, usage=usage, cost_usd=0.0)

    def _http_error(self, status: int, message: str, num_ctx: int,
                    started: float) -> LeaderResult:
        log.warning("ollama %s: HTTP %d from %s: %s", self.model, status, self.host, message)
        lowered = message.lower()
        if status == 400 and "context" in lowered and ("longer" in lowered or "exceed" in lowered):
            self._grow_context(num_ctx)
            return self._missed(REASON_NO_FIT, started)
        if status == 404:
            return self._missed(f"error: model {self.model} not found in Ollama (404)", started)
        return self._missed(f"error: Ollama HTTP error ({status})", started)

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


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _usage_of(reply: dict) -> dict:
    usage = _zero_usage()
    usage["input_tokens"] = _count(reply.get("prompt_eval_count"))
    usage["output_tokens"] = _count(reply.get("eval_count"))
    return usage


def _seconds(nanoseconds: object) -> float:
    return _count(nanoseconds) / 1e9
