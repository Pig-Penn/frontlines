"""The leader interface (docs/contracts.md section 6.8).

A leader reads a ``Briefing`` and returns a ``LeaderResult`` holding a raw
orders object (section 4), exactly as a model would send it; the engine
validates it with ``orders.validate_orders``. A leader never raises for
model-side problems: it returns ``missed_deadline=True`` with a reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..briefing import Briefing


def _zero_usage() -> dict:
    return {"input_tokens": 0, "output_tokens": 0,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


@dataclass
class LeaderResult:
    orders: dict | None            # raw orders object (section 4), or None
    missed_deadline: bool = False
    miss_reason: str | None = None  # "timeout" | "refusal" | "truncated" | "invalid_output" | "error: ..."
    latency_s: float = 0.0
    usage: dict = field(default_factory=_zero_usage)
    cost_usd: float = 0.0


class Leader(Protocol):
    kind: str                      # "scripted" | "claude" | "ollama" | ...
    model: str | None

    def take_turn(self, briefing: Briefing, deadline_s: float) -> LeaderResult: ...


def make_leader(spec: dict, nation_id: str, seed: int) -> Leader:
    """Build a leader from the manifest's ``leader`` object, e.g.
    ``{"kind": "scripted", "strategy": "aggressor"}`` or
    ``{"kind": "claude", "model": "claude-haiku-5-5"}`` or
    ``{"kind": "ollama", "model": "qwen3.5:9b"}``. Raises ValueError for an
    unknown kind, strategy or a missing model, and (ollama) when the server
    is not running or the model is not installed."""
    if not isinstance(spec, dict):
        raise ValueError(f"a leader spec must be an object, got {type(spec).__name__}")
    kind = spec.get("kind")
    if kind == "scripted":
        from .scripted import STRATEGIES, ScriptedLeader
        strategy = spec.get("strategy")
        if strategy not in STRATEGIES:
            raise ValueError(f"unknown scripted strategy {strategy!r}; "
                             f"choose one of {', '.join(STRATEGIES)}")
        return ScriptedLeader(strategy, nation_id, seed)
    if kind == "claude":
        model = spec.get("model")
        if not isinstance(model, str) or not model:
            raise ValueError("a claude leader spec needs a \"model\" id")
        from .claude import ClaudeLeader   # imported here so scripted games never load anthropic
        # Optional spec keys: "effort" (low to max) and "max_tokens".
        options = {key: spec[key] for key in ("effort", "max_tokens") if key in spec}
        return ClaudeLeader(model, nation_id, **options)
    if kind == "ollama":
        model = spec.get("model")
        if not isinstance(model, str) or not model:
            raise ValueError("an ollama leader spec needs a \"model\" name")
        from .local import OllamaLeader    # imported here, like the claude branch
        # Optional spec keys: "think", "num_ctx", "temperature", "host" and
        # "max_output_tokens".
        options = {key: spec[key] for key in
                   ("think", "num_ctx", "temperature", "host", "max_output_tokens")
                   if key in spec}
        return OllamaLeader(model, nation_id, **options)
    raise ValueError(f"unknown leader kind {kind!r}; expected \"scripted\", \"claude\" "
                     f"or \"ollama\"")
