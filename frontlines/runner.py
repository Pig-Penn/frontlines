"""Creating a run and playing it (docs/contracts.md sections 3.3, 3.4, 6.9).

``create_run`` writes a new run directory. ``run_game`` plays it from its
latest turn to the end, one turn at a time: brief both leaders, ask them for
orders at the same time under the deadline, validate, resolve, write the turn
file, then the manifest.

How leaders are asked:

- Each leader is called in its own daemon thread, so a leader that never
  returns cannot hang the game or the program's exit.
- The deadline is enforced from outside. A leader that has not answered when
  it passes has missed the turn (reason ``timeout``); whatever it returns
  later goes to a mailbox nobody reads again, so it cannot touch a later turn.
- Calls to one leader never overlap. If a leader's earlier call is still
  running when the next turn asks it, the new call waits for the old one
  (inside the new turn's deadline) and is skipped if the deadline passes
  first. So a leader that is stuck for good misses every turn and is never
  called twice at once.

Choices made where the contract is silent:

- The state and record carried into the next turn are the ones a reader of
  the turn file would get (a JSON round trip), so a resumed run and an
  uninterrupted run are the same by construction.
- ``record.orders`` is the leader's raw object made JSON-safe: non-finite
  numbers become the strings "nan", "inf", "-inf", keys become strings,
  tuples become lists, and unpaired surrogates in text become "?".
- The record of a leader that timed out or raised has zero usage and cost
  (what the lost call cost is unknown) and ``latency_s`` of ``deadline_s`` for
  a timeout, 0.0 for an error.
- Manifest ``input_tokens`` sums ``usage.input_tokens`` only; cache reads and
  writes stay in the per-turn records.
- Any exception that stops a running game (Ctrl+C included) marks the run
  ``aborted`` and is re-raised. ``run_game`` on that run later continues it.
"""

from __future__ import annotations

import json
import math
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .briefing import build_briefing
from .engine.resolve import resolve_turn
from .leaders.base import Leader, LeaderResult
from .model import FORMAT_VERSION, RUN_FORMAT, Catalog, GameMap, GameState, Settings
from .orders import ValidOrders, validate_orders
from .setup import initial_state
from .storage import RunDir, make_turn_file

USAGE_KEYS = ("input_tokens", "output_tokens",
              "cache_read_input_tokens", "cache_creation_input_tokens")

_POLL_S = 0.2            # how often the wait for leaders wakes (keeps Ctrl+C responsive)
_REASON_LIMIT = 300      # longest miss_reason kept
_SAFE_DEPTH = 32         # deepest nesting kept in a leader's raw orders
_COST_PLACES = 6


# ---------------------------------------------------------------------------
# Creating a run
# ---------------------------------------------------------------------------

def _empty_totals(nation_ids: list[str]) -> dict:
    return {
        "cost_usd": 0.0,
        "by_nation": {
            nation_id: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0}
            for nation_id in nation_ids
        },
    }


def create_run(runs_root: Path, run_id: str, game_map: GameMap, catalog: Catalog,
               settings: Settings, leader_specs: dict[str, dict]) -> RunDir:
    """Make ``runs_root/run_id`` with the manifest (status ``running``,
    ``latest_turn`` 0), the map, the catalog and ``turns/turn_0000.json``.
    ``leader_specs`` maps each nation id to its manifest ``leader`` object.
    Raises ValueError for a map, catalog or settings that do not fit together
    (before anything is written) and FileExistsError if the run exists."""
    state = initial_state(game_map, catalog, settings)
    nation_ids = [nation.id for nation in game_map.nations]
    for nation_id in nation_ids:
        if not isinstance(leader_specs.get(nation_id), dict):
            raise ValueError(f"no leader spec given for nation '{nation_id}'")
    manifest = {
        "format": RUN_FORMAT,
        "version": FORMAT_VERSION,
        "run_id": run_id,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "settings": settings.to_dict(),
        "nations": [
            {"id": nation.id, "name": nation.name, "color": nation.color,
             "leader": json_safe(leader_specs[nation.id])}
            for nation in game_map.nations
        ],
        "status": "running",
        "latest_turn": 0,
        "outcome": None,
        "totals": _empty_totals(nation_ids),
    }
    run_dir = RunDir.create(Path(runs_root), run_id, game_map, catalog, manifest)
    run_dir.write_turn(state, None)
    return run_dir


# ---------------------------------------------------------------------------
# Making leader output safe to store
# ---------------------------------------------------------------------------

def _safe_text(text: str) -> str:
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "replace").decode("utf-8")


def _safe_key(key: object) -> str:
    if isinstance(key, str):
        return _safe_text(key)
    if key is None:
        return "null"
    if isinstance(key, bool):
        return "true" if key else "false"
    if isinstance(key, (int, float)):
        return str(json_safe(key))
    return _safe_text(repr(key))[:_REASON_LIMIT]


def json_safe(value: object, _depth: int = 0, _path: frozenset = frozenset()) -> object:
    """A copy of ``value`` that strict JSON can hold and any JSON reader can
    parse. A leader's raw orders can hold NaN, infinities, non-string keys,
    tuples or objects; none of those may reach a turn file as they are."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if value.bit_length() <= 256 else f"<integer of {value.bit_length()} bits>"
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if isinstance(value, str):
        return _safe_text(value)
    if isinstance(value, (dict, list, tuple, set, frozenset)):
        if _depth >= _SAFE_DEPTH or id(value) in _path:
            return "..."
        path = _path | {id(value)}
        if isinstance(value, dict):
            return {_safe_key(key): json_safe(item, _depth + 1, path)
                    for key, item in value.items()}
        items = [json_safe(item, _depth + 1, path) for item in value]
        if isinstance(value, (set, frozenset)):
            items.sort(key=lambda item: json.dumps(item, sort_keys=True))
        return items
    try:
        return _safe_text(repr(value))[:_REASON_LIMIT]
    except Exception:
        return f"<{type(value).__name__}>"


def _number(value: object) -> float:
    """A finite, non-negative float from whatever a leader reported, else 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    try:
        number = float(value)
    except OverflowError:
        return 0.0
    return number if math.isfinite(number) and number > 0 else 0.0


def _usage(raw: object) -> dict:
    source = raw if isinstance(raw, dict) else {}
    return {key: int(_number(source.get(key))) for key in USAGE_KEYS}


def _one_line(text: object) -> str:
    return " ".join(_safe_text(str(text)).split())[:_REASON_LIMIT]


# ---------------------------------------------------------------------------
# Asking leaders, under a deadline
# ---------------------------------------------------------------------------

class _LeaderCalls:
    """Runs ``take_turn`` calls in daemon threads. One instance per game."""

    def __init__(self, leaders: dict[str, Leader]):
        self._leaders = leaders
        self._busy = {nation_id: threading.Lock() for nation_id in leaders}

    def ask(self, briefings: dict, deadline_s: float) -> dict[str, tuple[str, object]]:
        """Ask every leader at once. Returns ``{nation id: ("ok", result)}``
        or ``("error", exception)`` for each leader that answered before the
        deadline; a nation missing from the result timed out."""
        mailbox: queue.SimpleQueue = queue.SimpleQueue()   # this turn's only
        closed = threading.Event()
        ends_at = time.monotonic() + deadline_s
        for nation_id in sorted(briefings):
            threading.Thread(
                target=self._work, name=f"frontlines-leader-{nation_id}", daemon=True,
                args=(nation_id, briefings[nation_id], deadline_s, ends_at, closed, mailbox),
            ).start()

        answers: dict[str, tuple[str, object]] = {}
        try:
            while len(answers) < len(briefings):
                remaining = ends_at - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    nation_id, kind, payload = mailbox.get(timeout=min(remaining, _POLL_S))
                except queue.Empty:
                    continue
                answers[nation_id] = (kind, payload)
        finally:
            closed.set()
        return answers

    def _work(self, nation_id: str, briefing, deadline_s: float, ends_at: float,
              closed: threading.Event, mailbox: queue.SimpleQueue) -> None:
        busy = self._busy[nation_id]
        budget = deadline_s
        if not busy.acquire(blocking=False):
            # This leader's call from an earlier turn is still running: wait
            # for it, but only as long as this turn's deadline allows.
            wait = ends_at - time.monotonic()
            if wait <= 0 or not busy.acquire(timeout=wait):
                return
            budget = ends_at - time.monotonic()
        try:
            if closed.is_set() or budget <= 0:
                return
            try:
                result = self._leaders[nation_id].take_turn(briefing, budget)
            except BaseException as exc:   # a leader must never take the game down
                mailbox.put((nation_id, "error", exc))
            else:
                mailbox.put((nation_id, "ok", result))
        finally:
            busy.release()


def _leader_turn(leader: Leader, answer: tuple[str, object] | None,
                 deadline_s: float) -> tuple[object, dict]:
    """Turn what came back from a leader into (raw orders or None, the
    ``record.leaders`` entry without its commentary)."""
    kind = getattr(leader, "kind", None)
    model = getattr(leader, "model", None)
    entry = {
        "kind": kind if isinstance(kind, str) and kind else "unknown",
        "model": model if isinstance(model, str) and model else None,
        "commentary": "",
        "missed_deadline": True,
        "miss_reason": None,
        "latency_s": 0.0,
        "usage": _usage(None),
        "cost_usd": 0.0,
    }
    if answer is None:
        entry["miss_reason"] = "timeout"
        entry["latency_s"] = float(deadline_s)
        return None, entry
    how, payload = answer
    if how == "error":
        entry["miss_reason"] = _one_line(f"error: {type(payload).__name__}: {payload}")
        return None, entry
    if not isinstance(payload, LeaderResult):
        entry["miss_reason"] = _one_line(
            f"error: TypeError: take_turn returned {type(payload).__name__}, "
            f"not a LeaderResult")
        return None, entry

    entry["latency_s"] = _number(payload.latency_s)
    entry["usage"] = _usage(payload.usage)
    entry["cost_usd"] = _number(payload.cost_usd)
    if payload.missed_deadline:
        reason = payload.miss_reason
        entry["miss_reason"] = _one_line(reason) if isinstance(reason, str) and reason.strip() \
            else "unspecified"
        return None, entry
    entry["missed_deadline"] = False
    return payload.orders, entry


# ---------------------------------------------------------------------------
# Totals
# ---------------------------------------------------------------------------

def _read_totals(manifest: dict, nation_ids: list[str]) -> dict:
    """The manifest's totals in the pinned shape, tolerating a damaged one."""
    totals = _empty_totals(nation_ids)
    stored = manifest.get("totals")
    by_nation = stored.get("by_nation") if isinstance(stored, dict) else None
    for nation_id in nation_ids:
        row = by_nation.get(nation_id) if isinstance(by_nation, dict) else None
        if isinstance(row, dict):
            totals["by_nation"][nation_id] = {
                "cost_usd": round(_number(row.get("cost_usd")), _COST_PLACES),
                "input_tokens": int(_number(row.get("input_tokens"))),
                "output_tokens": int(_number(row.get("output_tokens"))),
            }
    totals["cost_usd"] = round(
        sum(row["cost_usd"] for row in totals["by_nation"].values()), _COST_PLACES)
    return totals


def _add_to_totals(totals: dict, leader_records: dict) -> None:
    for nation_id, entry in leader_records.items():
        row = totals["by_nation"][nation_id]
        row["cost_usd"] = round(row["cost_usd"] + entry["cost_usd"], _COST_PLACES)
        row["input_tokens"] += entry["usage"]["input_tokens"]
        row["output_tokens"] += entry["usage"]["output_tokens"]
    totals["cost_usd"] = round(
        sum(row["cost_usd"] for row in totals["by_nation"].values()), _COST_PLACES)


# ---------------------------------------------------------------------------
# Playing
# ---------------------------------------------------------------------------

def _play_turn(state: GameState, last_record: dict | None, game_map: GameMap,
               catalog: Catalog, settings: Settings, nation_ids: list[str],
               leaders: dict[str, Leader], calls: _LeaderCalls) -> tuple[GameState, dict]:
    """Play one turn. Returns the new state and the turn's record."""
    briefings = {
        nation_id: build_briefing(state, game_map, catalog, settings, nation_id, last_record)
        for nation_id in nation_ids
    }
    answers = calls.ask(briefings, settings.deadline_s)

    orders: dict[str, ValidOrders | None] = {}
    raw_orders: dict[str, object] = {}
    rejections: dict[str, list[dict]] = {}
    leader_records: dict[str, dict] = {}
    for nation_id in nation_ids:
        raw, entry = _leader_turn(leaders[nation_id], answers.get(nation_id),
                                  settings.deadline_s)
        raw_orders[nation_id] = raw
        rejections[nation_id] = []
        if entry["missed_deadline"]:
            orders[nation_id] = None
        else:
            try:
                valid, rejected = validate_orders(
                    state, game_map, catalog, settings, nation_id, raw)
            except Exception as exc:   # validate_orders should never raise; if it does, play on
                valid = ValidOrders()
                rejected = [{
                    "order": {"orders": "..."},
                    "reason": _one_line("your orders could not be checked and nothing was "
                                        f"applied ({type(exc).__name__}: {exc})"),
                }]
            orders[nation_id] = valid
            rejections[nation_id] = rejected
            entry["commentary"] = valid.commentary
        leader_records[nation_id] = entry

    result = resolve_turn(state, game_map, catalog, settings, orders)
    record = json_safe({
        "events": result.events,
        "orders": raw_orders,
        "rejections": rejections,
        "leaders": leader_records,
    })
    return result.state, record


def run_game(run_dir: RunDir, leaders: dict[str, Leader],
             on_turn: Callable[[dict], None] | None = None,
             max_cost_usd: float | None = None) -> dict:
    """Play the run in ``run_dir`` from its latest turn to the end and return
    the final manifest. ``on_turn`` is called with each new turn file's
    contents after the manifest has been updated. With ``max_cost_usd``, the
    run stops with status ``aborted`` once its total cost exceeds that. A
    part-played or aborted run is continued; a finished one is left alone."""
    manifest = run_dir.read_manifest()
    game_map = run_dir.load_map()
    catalog = run_dir.load_catalog()
    settings = Settings.from_dict(manifest.get("settings"))
    nation_ids = sorted(nation.id for nation in game_map.nations)

    latest = manifest.get("latest_turn")
    if isinstance(latest, bool) or not isinstance(latest, int) or latest < 0:
        raise ValueError(f"run manifest {run_dir.manifest_path}: "
                         f"\"latest_turn\" must be a turn number, got {latest!r}")
    turn_file = run_dir.read_turn(latest)
    state = GameState.from_dict(turn_file.get("state"))
    if state.turn != latest:
        raise ValueError(f"turn file {run_dir.turn_path(latest)} holds turn {state.turn}")
    last_record = turn_file.get("record")

    if state.status != "running":
        # Nothing left to play. Only repair a manifest that missed the news.
        if manifest.get("status") != "finished":
            manifest["status"] = "finished"
            manifest["outcome"] = state.outcome
            run_dir.write_manifest(manifest)
        return manifest

    for nation_id in nation_ids:
        if nation_id not in leaders:
            raise ValueError(f"no leader given for nation '{nation_id}'")

    totals = _read_totals(manifest, nation_ids)
    manifest["totals"] = totals
    calls = _LeaderCalls(leaders)
    try:
        if manifest.get("status") != "running" or manifest.get("outcome") is not None:
            manifest["status"] = "running"
            manifest["outcome"] = None
            run_dir.write_manifest(manifest)
        while state.status == "running":
            if max_cost_usd is not None and totals["cost_usd"] > max_cost_usd:
                manifest["status"] = "aborted"
                run_dir.write_manifest(manifest)
                break

            new_state, record = _play_turn(state, last_record, game_map, catalog,
                                           settings, nation_ids, leaders, calls)
            # What a reader of the file will see; strict, so NaN can never slip in.
            turn_file = json.loads(json.dumps(
                make_turn_file(new_state, record),
                sort_keys=True, ensure_ascii=False, allow_nan=False))

            # The turn file first: the viewer learns of it from the manifest.
            run_dir.write_turn(new_state, record)
            _add_to_totals(totals, turn_file["record"]["leaders"])
            state = GameState.from_dict(turn_file["state"])
            last_record = turn_file["record"]
            manifest["latest_turn"] = state.turn
            manifest["status"] = "finished" if state.status != "running" else "running"
            manifest["outcome"] = turn_file["state"]["outcome"]
            run_dir.write_manifest(manifest)

            if on_turn is not None:
                on_turn(turn_file)
    except BaseException:
        if manifest.get("status") == "running":
            manifest["status"] = "aborted"
            try:
                run_dir.write_manifest(manifest)
            except Exception:
                pass
        raise
    return manifest
