"""Creating a run and playing it (docs/contracts.md sections 3.3, 3.4, 6.9, 17.10).

``create_run`` writes a new run directory. ``run_game`` plays it from its
latest turn to the end, one turn at a time: brief both leaders, ask them for
orders at the same time under the deadline, validate, resolve, write the turn
file, then the manifest.

How leaders are asked:

- Each leader is called in its own daemon thread, so a leader that never
  returns cannot hang the game or the program's exit.
- The deadline is enforced from outside. A leader that has not answered when
  it passes has missed the turn (reason ``timeout``). Whatever it returns
  later can never become orders: once a turn's mailbox is closed, a result is
  only looked at for what it cost.
- That cost was really spent, so it is counted. The late call's ``usage`` and
  ``cost_usd`` are added to that nation's record in the next turn file that
  is written, which also gets a ``late_cost_usd`` field holding the amount
  carried in (the field is absent on every other record). If the game ends or
  stops before another turn is written, what has arrived by then goes into
  the manifest totals only. One lock decides, for every result, whether it
  was in time or late, so nothing is counted twice or dropped.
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
- The record of a leader that timed out or raised has zero usage and cost of
  its own (see above for a timed-out call that returns later) and
  ``latency_s`` of ``deadline_s`` for a timeout, 0.0 for an error.
- Manifest totals keep the four token counts apart, per nation:
  ``input_tokens`` is uncached input only, next to ``output_tokens``,
  ``cache_read_input_tokens`` and ``cache_creation_input_tokens``.
- The cost limit in force is stored in the manifest as ``max_cost_usd``
  (``null`` for none). ``run_game`` takes the limit from its argument each
  time it is called; the command line's ``resume`` passes the stored one on.

Fog of war (phase 2, contracts 7.8):

- Turn 0's beliefs are ``fog.update_beliefs(None, state0, ..., [])``. Each
  turn the latest turn file's ``beliefs`` go to ``build_briefing``, and after
  resolution ``update_beliefs(those beliefs, new state, ..., the turn's
  events)`` is written with the new turn. The beliefs carried on are the ones
  read back from the turn file's JSON, like the state and the record, so a
  resumed run writes the same bytes as one played straight through.
- With fog on, the record gets ``messages``: each nation's validated message,
  or ``None`` for a miss or no message. With fog off the key is absent and
  beliefs are ``{}``.
- With fog off, ``RunDir.write_turn`` is called exactly as in phase 1
  (without ``beliefs``), so code that wraps it sees no change.

Memory (phase 3, contracts 8.4 and 8.7), only when ``settings.memory`` is on:

- Every turn file holds ``workspaces``, one entry per nation; turn 0 holds an
  empty workspace each. The workspaces carried into the next turn are the ones
  read back from the turn file, like the beliefs, so a resumed run writes the
  same bytes.
- Each briefing gets the latest turn file's ``workspaces`` and a ``history``
  function for its nation: ``history(k)`` reads turn file k and returns
  ``briefing.past_turn_text`` for it, or ``None`` unless 1 <= k <= the latest
  turn written before the turn being played. It reads only files that were
  complete when the turn began (writes are atomic), so a leader's thread may
  call it while the runner waits; it returns ``None`` if a file cannot be read.
- ``documents`` from a ``LeaderResult`` that came back in time, missed or not,
  are checked with ``workspace.check_documents`` and stored with
  ``workspace.stamp``. If the check fails the workspace stays as it was and
  the nation gets a rejection ``{"order": {"documents": "..."}, "reason"}``
  after any order rejections. A timeout, an exception or a late result never
  changes the workspace.
- Each leader record gains ``steps`` (``LeaderResult.steps``; 0 when the
  leader timed out, raised or returned something else) and ``tool_calls``
  (its ``tool_log`` made JSON-safe; ``[]`` when there is none).
- With memory off, ``build_briefing``, ``RunDir.write_turn`` and
  ``make_turn_file`` are called exactly as in phase 2.

The economy (phase 4, contracts 10.9) needs nothing of its own here: like
fog and memory, ``settings.economy`` is stored in the manifest and read back
from it on every call (so a resumed run keeps it); ``initial_state``, the
briefing, ``validate_orders``, ``resolve_turn`` and ``update_beliefs`` each
read it from the settings they are given.

Command (phase 6, contracts 17.10), only when ``settings.command`` is on:

- ``create_run`` writes each nation's ``generals`` spec into its manifest
  nation object; ``run_game`` is given, per nation with a staff, a list of at
  least ``command_max_generals`` interchangeable leader objects built from
  that spec. A general plays on one object (a **slot**) for as long as he
  exists; a new general takes the lowest free index, and on resume the
  generals in the state take the indexes in id order.
- Every **seat** (each leader, and each general in ``command.payable`` on the
  state the turn starts from) is briefed and asked at once, one thread each,
  under one mailbox and one deadline. Calls to one leader object never
  overlap, whichever seats it plays. A general's answer is read as a
  leader's is, then checked with ``validate_general_orders``; the accepted
  orders of every general who answered in time go to ``resolve_turn``. His
  ``documents``, ``tool_log`` and ``steps`` are not read.
- ``record.generals`` has a key for every nation, one entry per general the
  nation had when the turn began; a general who was not called (no units,
  or unpaid) has ``miss_reason`` ``unpaid``.
- A general's spend counts in his nation's totals; spend from any seat's
  timed-out call goes to the nation's leader record of the next turn
  (``late_cost_usd``), as a leader's own does.
- The error streak is kept per seat (a general's by his id); a turn a
  general is not called neither adds to it nor clears it.
- With command off nothing here is used, and ``build_briefing``,
  ``resolve_turn``, ``make_turn_file`` and ``RunDir.write_turn`` are called
  exactly as before.

The adviser (phase 6 stage B, contracts 17.26), only for a nation with an
adviser seat (``command.has_adviser_seat``):

- ``create_run`` writes each such nation's ``adviser`` spec into its manifest
  nation object; ``run_game`` is given one leader object per such nation.
- His seat is ``(nation id, ADVISER_SEAT)``, on its own thread, asked with the
  other seats under the same mailbox and deadline, but only on a turn
  ``command.adviser_called`` says he is called. His answer is read as a
  general's is, then checked with ``validate_adviser_paper``; nothing of his
  reaches ``resolve_turn``.
- ``record.advisers`` (a game with some adviser seat, played turns only) has
  a key for every nation: null when it had no adviser when the turn began,
  else his entry; one not called has ``miss_reason`` ``unpaid``. His spend
  counts in his nation's totals and late spend, as a general's does; his
  error streak is kept per nation, and a turn he is not called neither adds
  to it nor clears it. Advisers are checked for the streak after leaders and
  generals.
- In a game with no adviser seat (the stage A game) nothing here is used and
  the record has no ``advisers`` key.

Choices made where 17.10 is silent: a general whose ``validate_general_orders``
raises (it should never) still counts as having answered, with empty orders
and the leader's one "could not be checked" rejection; the abort reason for a
general reads "<nation>'s general <name> (<id>) failed ..."; leader seats are
checked for the streak before generals.

When a game stops early the manifest ``status`` is ``aborted`` and
``abort_reason`` says why in a sentence (it is ``null`` otherwise, and cleared
when the run is resumed). A game is stopped when:

- its total cost, counting late spend that has arrived, exceeds the limit;
- one leader misses ``ERROR_STREAK_LIMIT`` turns in a row with a
  ``miss_reason`` starting ``error:`` (a game that cannot work: bad
  credentials, an unknown model, a leader that always raises). The streak is
  counted within one ``run_game`` call, so a resumed run gets fresh tries;
- anything raises, Ctrl+C included. The exception is re-raised.

``run_game`` on an aborted run continues it.
"""

from __future__ import annotations

import copy
import json
import math
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .briefing import (build_adviser_briefing, build_briefing, build_general_briefing,
                       past_turn_text)
from .command import adviser_called, has_adviser_seat, has_staff, payable, units_of, uses_command
from .engine.resolve import resolve_turn
from .fog import update_beliefs
from .leaders.base import Leader, LeaderResult
from .model import (FORMAT_VERSION, RUN_FORMAT, Catalog, GameMap, GameState, Settings,
                    general_sort_key)
from .orders import (GeneralOrders, ValidOrders, validate_adviser_paper,
                     validate_general_orders, validate_orders)
from .setup import initial_state
from .storage import RunDir, make_turn_file
from .workspace import check_documents, doc_limits, stamp

USAGE_KEYS = ("input_tokens", "output_tokens",
              "cache_read_input_tokens", "cache_creation_input_tokens")

_POLL_S = 0.2            # how often the wait for leaders wakes (keeps Ctrl+C responsive)
_REASON_LIMIT = 300      # longest miss_reason kept
_SAFE_DEPTH = 32         # deepest nesting kept in a leader's raw orders
_COST_PLACES = 8         # the Claude leader reports costs to 8 places

ERROR_STREAK_LIMIT = 3   # turns in a row a leader may miss with an "error:" reason

# The adviser's seat key (contracts 17.26): ``(nation id, ADVISER_SEAT)``. A
# general's id is always "g" and digits, so the two never meet.
ADVISER_SEAT = "adviser"


# ---------------------------------------------------------------------------
# Creating a run
# ---------------------------------------------------------------------------

def _empty_totals(nation_ids: list[str]) -> dict:
    return {
        "cost_usd": 0.0,
        "by_nation": {
            nation_id: {"cost_usd": 0.0, **{key: 0 for key in USAGE_KEYS}}
            for nation_id in nation_ids
        },
    }


def create_run(runs_root: Path, run_id: str, game_map: GameMap, catalog: Catalog,
               settings: Settings, leader_specs: dict[str, dict],
               general_specs: dict[str, dict] | None = None,
               adviser_specs: dict[str, dict] | None = None) -> RunDir:
    """Make ``runs_root/run_id`` with the manifest (status ``running``,
    ``latest_turn`` 0), the map, the catalog and ``turns/turn_0000.json``.
    ``leader_specs`` maps each nation id to its manifest ``leader`` object;
    ``general_specs`` (command on, contracts 17.10) each nation with a staff
    to its manifest ``generals`` object, and must name exactly those nations
    (None and ``{}`` are the same); ``adviser_specs`` (17.26) likewise each
    nation in ``settings.adviser_nations`` to its manifest ``adviser`` object.
    Raises ValueError for a map, catalog or settings that do not fit together
    or an unusable run id (before anything is written) and FileExistsError if
    the run exists.

    Turn 0 is on disk before the manifest is: the viewer finds a run by its
    manifest, so it can never see one whose first turn file is missing."""
    catalog = catalog.for_settings(settings)       # contracts 13.2: written to catalog.json
    state = initial_state(game_map, catalog, settings)
    nation_ids = [nation.id for nation in game_map.nations]
    for nation_id in nation_ids:
        if not isinstance(leader_specs.get(nation_id), dict):
            raise ValueError(f"no leader spec given for nation '{nation_id}'")
    general_specs = {} if general_specs is None else general_specs
    if not isinstance(general_specs, dict):
        raise ValueError(f"general specs must be a dict of nation id to spec, got "
                         f"{type(general_specs).__name__}")
    staffed = sorted(settings.command_nations) if uses_command(settings) else []
    if sorted(general_specs, key=str) != staffed:
        raise ValueError(
            f"general specs must be given for exactly the nations with a staff "
            f"({', '.join(staffed) or 'none'}), got {', '.join(map(str, general_specs)) or 'none'}")
    for nation_id in staffed:
        if not isinstance(general_specs[nation_id], dict):
            raise ValueError(f"the generals spec of nation '{nation_id}' must be an object")
    # Contracts 17.26: one adviser spec for each nation with an adviser seat.
    adviser_specs = {} if adviser_specs is None else adviser_specs
    if not isinstance(adviser_specs, dict):
        raise ValueError(f"adviser specs must be a dict of nation id to spec, got "
                         f"{type(adviser_specs).__name__}")
    seated = sorted(settings.adviser_nations)
    for nation_id in seated:
        if not has_adviser_seat(settings, nation_id):
            raise ValueError(f"settings adviser_nations names '{nation_id}', which has no staff")
    if sorted(adviser_specs, key=str) != seated:
        raise ValueError(
            f"adviser specs must be given for exactly the nations with an adviser seat "
            f"({', '.join(seated) or 'none'}), got {', '.join(map(str, adviser_specs)) or 'none'}")
    for nation_id in seated:
        if not isinstance(adviser_specs[nation_id], dict):
            raise ValueError(f"the adviser spec of nation '{nation_id}' must be an object")
    # The same two refusals RunDir.create makes, made here first because turn
    # 0 is written before it is called.
    if (not isinstance(run_id, str) or not run_id or run_id in (".", "..")
            or any(char in run_id for char in '/\\:')):
        raise ValueError(f"not a usable run id: {run_id!r}")
    run_dir = RunDir(Path(runs_root) / run_id)
    if run_dir.manifest_path.exists():
        raise FileExistsError(f"a run already exists at {run_dir.path}")
    manifest = {
        "format": RUN_FORMAT,
        "version": FORMAT_VERSION,
        "run_id": run_id,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "settings": settings.to_dict(),
        "nations": [
            {"id": nation.id, "name": nation.name, "color": nation.color,
             "leader": json_safe(leader_specs[nation.id]),
             # Contracts 17.1: only a nation with a staff has the key.
             **({"generals": json_safe(general_specs[nation.id])}
                if nation.id in general_specs else {}),
             # Contracts 17.17: only a nation with an adviser seat has the key.
             **({"adviser": json_safe(adviser_specs[nation.id])}
                if nation.id in adviser_specs else {})}
            for nation in game_map.nations
        ],
        "status": "running",
        "latest_turn": 0,
        "outcome": None,
        "abort_reason": None,
        "max_cost_usd": None,
        "totals": _empty_totals(nation_ids),
    }
    beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    workspaces = {nation_id: {} for nation_id in nation_ids} if settings.memory else None
    existed = [path.exists() for path in (run_dir.path, run_dir.turns_path,
                                          run_dir.turn_path(0))]
    try:
        _write_turn(run_dir, state, None, beliefs, workspaces)
        return RunDir.create(Path(runs_root), run_id, game_map, catalog, manifest)
    except BaseException:
        # Leave nothing half-made behind (only what this call itself added).
        try:
            if not existed[2]:
                run_dir.turn_path(0).unlink(missing_ok=True)
            if not existed[1]:
                run_dir.turns_path.rmdir()
            if not existed[0]:
                run_dir.path.rmdir()
        except OSError:
            pass
        raise


def _write_turn(run_dir: RunDir, state: GameState, record: dict | None,
                beliefs: dict, workspaces: dict | None = None) -> None:
    """Write a turn file. Fog off (no beliefs) makes phase 1's exact call;
    memory off (no workspaces) phase 2's."""
    if workspaces is not None:
        run_dir.write_turn(state, record, beliefs, workspaces)
    elif beliefs:
        run_dir.write_turn(state, record, beliefs)
    else:
        run_dir.write_turn(state, record)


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
    """Runs ``take_turn`` calls in daemon threads. One instance per game.

    A **seat** is anyone asked for orders in a turn (contracts 17): a
    nation's leader, key ``(nation id, "")``, one of its generals, key
    ``(nation id, general id)``, or its adviser, key ``(nation id,
    ADVISER_SEAT)`` (17.26). Every seat of a turn is asked at once, each
    in its own thread, with one mailbox and one deadline. Calls to one leader
    object never overlap, whichever seats it plays. Late spend is kept per
    nation, whichever of its seats spent it."""

    def __init__(self, objects):
        # Every leader object of the game, so each has its own lock; keeping
        # the objects keeps their ids from being reused.
        self._objects = list(objects)
        self._busy = {id(leader): threading.Lock() for leader in self._objects}
        # Held whenever a result is handed over or a mailbox is closed, so
        # each result is either an answer for its turn or late, never both
        # and never neither. Also guards the late spend.
        self._handoff = threading.Lock()
        self._late: dict[str, dict] = {}    # nation id -> {"cost_usd", "usage"}

    def ask(self, seats: dict[tuple[str, str], tuple[Leader, object]],
            deadline_s: float) -> dict[tuple[str, str], tuple[str, object]]:
        """Ask every seat at once: ``seats`` maps a seat's key to (leader
        object, briefing). Returns ``{seat: ("ok", result)}`` or ``("error",
        exception)`` for each seat that answered before the deadline; a seat
        missing from the result timed out."""
        mailbox: queue.SimpleQueue = queue.SimpleQueue()   # this turn's only
        closed = threading.Event()
        ends_at = time.monotonic() + deadline_s
        for seat in sorted(seats):
            leader, briefing = seats[seat]
            nation_id, general_id = seat
            if general_id == ADVISER_SEAT:
                name = f"frontlines-adviser-{nation_id}"
            elif general_id:
                name = f"frontlines-general-{nation_id}-{general_id}"
            else:
                name = f"frontlines-leader-{nation_id}"
            threading.Thread(
                target=self._work, name=name, daemon=True,
                args=(seat, leader, briefing, deadline_s, ends_at, closed, mailbox),
            ).start()

        answers: dict[tuple[str, str], tuple[str, object]] = {}

        def close() -> None:
            # After this, a result can only be late. Whatever was handed over
            # before the close is still an answer.
            with self._handoff:
                closed.set()
                while True:
                    try:
                        seat, kind, payload = mailbox.get_nowait()
                    except queue.Empty:
                        break
                    answers.setdefault(seat, (kind, payload))

        try:
            while len(answers) < len(seats):
                remaining = ends_at - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    seat, kind, payload = mailbox.get(timeout=min(remaining, _POLL_S))
                except queue.Empty:
                    continue
                answers[seat] = (kind, payload)
        except BaseException:
            # The turn will never be recorded (Ctrl+C while waiting): keep
            # what the answers already in hand cost, for the manifest totals.
            close()
            with self._handoff:
                for seat, (kind, payload) in answers.items():
                    self._add_late(seat[0], kind, payload)
            raise
        close()
        return answers

    def take_late(self, nation_id: str) -> dict | None:
        """Spend by this nation's timed-out calls that has come in since it
        was last taken: ``{"cost_usd", "usage"}``, or None. Taking clears it."""
        with self._handoff:
            return self._late.pop(nation_id, None)

    def take_all_late(self) -> dict[str, dict]:
        with self._handoff:
            late, self._late = self._late, {}
            return late

    def late_cost(self) -> float:
        """Late spend that has arrived and is not in any record yet."""
        with self._handoff:
            return sum(entry["cost_usd"] for entry in self._late.values())

    def _add_late(self, nation_id: str, kind: str, payload: object) -> None:
        """Note what a result that will never be used cost. Caller holds the lock."""
        if kind != "ok" or not isinstance(payload, LeaderResult):
            return
        usage = _usage(payload.usage)
        cost = _number(payload.cost_usd)
        if cost <= 0 and not any(usage.values()):
            return
        entry = self._late.setdefault(nation_id, {"cost_usd": 0.0, "usage": _usage(None)})
        entry["cost_usd"] += cost
        for key in USAGE_KEYS:
            entry["usage"][key] += usage[key]

    def _deliver(self, seat: tuple[str, str], kind: str, payload: object,
                 closed: threading.Event, mailbox: queue.SimpleQueue) -> None:
        with self._handoff:
            if closed.is_set():
                self._add_late(seat[0], kind, payload)
            else:
                mailbox.put((seat, kind, payload))

    def _work(self, seat: tuple[str, str], leader: Leader, briefing, deadline_s: float,
              ends_at: float, closed: threading.Event, mailbox: queue.SimpleQueue) -> None:
        busy = self._busy[id(leader)]
        budget = deadline_s
        if not busy.acquire(blocking=False):
            # This object's call from an earlier turn (or for another seat)
            # is still running: wait for it, but only as long as this turn's
            # deadline allows.
            wait = ends_at - time.monotonic()
            if wait <= 0 or not busy.acquire(timeout=wait):
                return
            budget = ends_at - time.monotonic()
        try:
            if closed.is_set() or budget <= 0:
                return
            try:
                result = leader.take_turn(briefing, budget)
            except BaseException as exc:   # a leader must never take the game down
                self._deliver(seat, "error", exc, closed, mailbox)
            else:
                self._deliver(seat, "ok", result, closed, mailbox)
        finally:
            busy.release()


def _who(leader: Leader) -> tuple[str, str | None]:
    """A leader object's ``kind`` and ``model`` as a record holds them."""
    kind = getattr(leader, "kind", None)
    model = getattr(leader, "model", None)
    return (kind if isinstance(kind, str) and kind else "unknown",
            model if isinstance(model, str) and model else None)


def _leader_turn(leader: Leader, answer: tuple[str, object] | None,
                 deadline_s: float) -> tuple[object, dict]:
    """Turn what came back from a leader into (raw orders or None, the
    ``record.leaders`` entry without its commentary)."""
    kind, model = _who(leader)
    entry = {
        "kind": kind,
        "model": model,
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
            # A manifest written before the cache counts were kept has none: 0.
            totals["by_nation"][nation_id] = {
                "cost_usd": round(_number(row.get("cost_usd")), _COST_PLACES),
                **{key: int(_number(row.get(key))) for key in USAGE_KEYS},
            }
    totals["cost_usd"] = round(
        sum(row["cost_usd"] for row in totals["by_nation"].values()), _COST_PLACES)
    return totals


def _add_to_totals(totals: dict, spend: dict) -> None:
    """Add ``{nation id: {"cost_usd", "usage"}}`` (leader records, or late
    spend) to the totals."""
    for nation_id, entry in spend.items():
        row = totals["by_nation"][nation_id]
        row["cost_usd"] = round(row["cost_usd"] + entry["cost_usd"], _COST_PLACES)
        for key in USAGE_KEYS:
            row[key] += entry["usage"][key]
    totals["cost_usd"] = round(
        sum(row["cost_usd"] for row in totals["by_nation"].values()), _COST_PLACES)


# ---------------------------------------------------------------------------
# Playing
# ---------------------------------------------------------------------------

def _history(run_dir: RunDir, game_map: GameMap, catalog: Catalog, settings: Settings,
             nation_id: str, last_turn: int) -> Callable[[int], str | None]:
    """``history(k)`` for one nation's briefing: its own record of turn k, read
    from turn file k, or None unless 1 <= k <= ``last_turn``. Safe to call
    from a leader's thread: it reads only turn files that were complete when
    the turn began, changes nothing and never raises."""
    def history(turn: int) -> str | None:
        if isinstance(turn, bool) or not isinstance(turn, int) or not 1 <= turn <= last_turn:
            return None
        try:
            data = run_dir.read_turn(turn)
            state = GameState.from_dict(data.get("state"))
            if state.turn != turn:
                return None
            beliefs = data.get("beliefs")
            return past_turn_text(state, game_map, catalog, settings, nation_id,
                                  data.get("record"),
                                  beliefs=beliefs if isinstance(beliefs, dict) else {})
        except Exception:
            return None
    return history


def _workspace_of(workspaces: dict | None, nation_id: str) -> dict:
    own = workspaces.get(nation_id) if isinstance(workspaces, dict) else None
    return own if isinstance(own, dict) else {}


def _steps(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value


class _Staff:
    """Which leader object plays each general (contracts 17.10, slots).

    ``objects`` maps each nation with a staff to its list of interchangeable
    leader objects. A general keeps his index for as long as he exists; a new
    one takes the lowest index no general of the nation holds. ``seat``
    fits the slots to a state: on resume the generals in it take the indexes
    in id order. Which object plays a general never changes an outcome."""

    def __init__(self, objects: dict[str, list[Leader]]):
        self.objects = {nation_id: list(objects[nation_id]) for nation_id in sorted(objects)}
        self.slots: dict[str, dict[str, int]] = {nation_id: {} for nation_id in self.objects}

    def seat(self, state: GameState) -> None:
        for nation_id, slots in self.slots.items():
            nation = state.nations.get(nation_id)
            present = sorted((nation.generals or {}) if nation is not None else {},
                             key=general_sort_key)
            for general_id in [gid for gid in slots if gid not in present]:
                del slots[general_id]
            for general_id in present:
                if general_id in slots:
                    continue
                taken = set(slots.values())
                free = next((index for index in range(len(self.objects[nation_id]))
                             if index not in taken), None)
                if free is None:
                    raise ValueError(
                        f"'{nation_id}' has more generals than the "
                        f"{len(self.objects[nation_id])} leader objects given for them")
                slots[general_id] = free

    def object_for(self, nation_id: str, general_id: str) -> Leader:
        return self.objects[nation_id][self.slots[nation_id][general_id]]


def _general_entry(name: str, units: list[str], raw: object,
                   report: str, rejections: list[dict], entry: dict) -> dict:
    """One general's ``record.generals`` entry, keys in the pinned order;
    ``entry`` is what ``_leader_turn`` made of his answer."""
    return {
        "name": name,
        "kind": entry["kind"],
        "model": entry["model"],
        "units": units,
        "orders": None if entry["missed_deadline"] else raw,
        "report": report,
        "rejections": rejections,
        "missed_deadline": entry["missed_deadline"],
        "miss_reason": entry["miss_reason"],
        "latency_s": entry["latency_s"],
        "usage": entry["usage"],
        "cost_usd": entry["cost_usd"],
    }


def _unpaid_entry(name: str, leader: Leader, units: list[str]) -> dict:
    """The entry of a general who was not called this turn (17.10)."""
    kind, model = _who(leader)
    entry = {"kind": kind, "model": model, "missed_deadline": True, "miss_reason": "unpaid",
             "latency_s": 0.0, "usage": _usage(None), "cost_usd": 0.0}
    return _general_entry(name, units, None, "", [], entry)


def _adviser_entry(question: str, raw: object, paper: str, rejections: list[dict],
                   entry: dict) -> dict:
    """One nation's ``record.advisers`` entry, keys in the pinned order
    (contracts 17.26); ``entry`` is what ``_leader_turn`` made of his answer.
    ``question`` is the one he held when the turn began."""
    return {
        "kind": entry["kind"],
        "model": entry["model"],
        "question": question,
        "reply": None if entry["missed_deadline"] else raw,
        "paper": paper,
        "rejections": rejections,
        "missed_deadline": entry["missed_deadline"],
        "miss_reason": entry["miss_reason"],
        "latency_s": entry["latency_s"],
        "usage": entry["usage"],
        "cost_usd": entry["cost_usd"],
    }


def _adviser_unpaid_entry(question: str, leader: Leader) -> dict:
    """The entry of an adviser who was not called this turn (17.26)."""
    kind, model = _who(leader)
    entry = {"kind": kind, "model": model, "missed_deadline": True, "miss_reason": "unpaid",
             "latency_s": 0.0, "usage": _usage(None), "cost_usd": 0.0}
    return _adviser_entry(question, None, "", [], entry)


def _play_turn(state: GameState, last_record: dict | None, beliefs: dict,
               game_map: GameMap, catalog: Catalog, settings: Settings,
               nation_ids: list[str], leaders: dict[str, Leader],
               calls: _LeaderCalls, workspaces: dict | None = None,
               run_dir: RunDir | None = None,
               staff: _Staff | None = None,
               advisers: dict[str, Leader] | None = None
               ) -> tuple[GameState, dict, dict, dict | None]:
    """Play one turn. Returns the new state, the turn's record, the new
    state's beliefs and (memory on) the new workspaces, else None. With
    command in play ``staff`` holds the generals' leader objects, seated for
    ``state``; with an adviser seat in the game ``advisers`` holds each such
    nation's adviser object."""
    if settings.memory:
        briefings = {
            nation_id: build_briefing(
                state, game_map, catalog, settings, nation_id, last_record,
                beliefs=beliefs, workspaces=workspaces,
                history=None if run_dir is None else _history(
                    run_dir, game_map, catalog, settings, nation_id, state.turn))
            for nation_id in nation_ids
        }
    else:
        briefings = {
            nation_id: build_briefing(state, game_map, catalog, settings, nation_id,
                                      last_record, beliefs=beliefs)
            for nation_id in nation_ids
        }
    seats = {(nation_id, ""): (leaders[nation_id], briefings[nation_id])
             for nation_id in nation_ids}
    command_on = uses_command(settings)
    called: dict[str, list[str]] = {}
    if command_on:
        # Contracts 17.10: each general the nation can pay this turn, and no
        # one else, is briefed and asked, at the same time as the leaders.
        for nation_id in nation_ids:
            called[nation_id] = payable(state, catalog, settings, nation_id)
            for general_id in called[nation_id]:
                seats[(nation_id, general_id)] = (
                    staff.object_for(nation_id, general_id),
                    build_general_briefing(state, game_map, catalog, settings, nation_id,
                                           general_id, last_record, beliefs=beliefs))
    # Contracts 17.26: an adviser is briefed and asked only when he is called
    # this turn (he exists, and is free or can be paid).
    adviser_game = any(has_adviser_seat(settings, nation_id) for nation_id in nation_ids)
    advised: dict[str, bool] = {}
    if adviser_game:
        for nation_id in nation_ids:
            advised[nation_id] = adviser_called(state, catalog, settings, nation_id)
            if advised[nation_id]:
                seats[(nation_id, ADVISER_SEAT)] = (
                    advisers[nation_id],
                    build_adviser_briefing(state, game_map, catalog, settings, nation_id,
                                           last_record, beliefs=beliefs))
    answers = calls.ask(seats, settings.deadline_s)
    limits = doc_limits({key: catalog.rule(key) for key in ("doc_max_count", "doc_max_chars")})
    new_workspaces: dict | None = {} if settings.memory else None

    orders: dict[str, ValidOrders | None] = {}
    raw_orders: dict[str, object] = {}
    rejections: dict[str, list[dict]] = {}
    leader_records: dict[str, dict] = {}
    messages: dict[str, str | None] = {}
    for nation_id in nation_ids:
        raw, entry = _leader_turn(leaders[nation_id], answers.get((nation_id, "")),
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
                rejected = [_unchecked(exc)]
            orders[nation_id] = valid
            rejections[nation_id] = rejected
            entry["commentary"] = valid.commentary
        valid_now = orders[nation_id]
        messages[nation_id] = valid_now.message if valid_now is not None else None
        if new_workspaces is not None:
            # Only an answer in hand at the deadline counts; a late one never does,
            # nor one whose leader ran out of time itself (its HTTP timeout ends
            # just before the deadline): a leader cut off by time keeps nothing.
            answer = answers.get((nation_id, ""))
            result = answer[1] if answer is not None and answer[0] == "ok" \
                and isinstance(answer[1], LeaderResult) else None
            previous = _workspace_of(workspaces, nation_id)
            new_workspaces[nation_id] = copy.deepcopy(previous)
            docs = result.documents if result is not None \
                and result.miss_reason != "timeout" else None
            if docs is not None:
                try:
                    checked = check_documents(docs, limits)
                except Exception as exc:   # ValueError, or anything odd a leader sent
                    reason = str(exc) if isinstance(exc, ValueError) else \
                        f"your documents could not be checked ({type(exc).__name__})"
                    rejections[nation_id].append({
                        "order": {"documents": "..."},
                        "reason": _one_line(reason),
                    })
                else:
                    new_workspaces[nation_id] = stamp(previous, checked, state.turn + 1)
            entry["steps"] = _steps(result.steps) if result is not None else 0
            log = result.tool_log if result is not None else None
            entry["tool_calls"] = json_safe(log) if isinstance(log, list) else []
        # What this nation's timed-out calls of earlier turns turned out to
        # cost (its generals' too), now that they have returned.
        late = calls.take_late(nation_id)
        if late is not None:
            for key in USAGE_KEYS:
                entry["usage"][key] += late["usage"][key]
            entry["cost_usd"] += late["cost_usd"]
            entry["late_cost_usd"] = late["cost_usd"]
        leader_records[nation_id] = entry

    general_orders: dict[str, dict[str, GeneralOrders]] = {}
    general_records: dict[str, dict[str, dict]] = {}
    if command_on:
        for nation_id in nation_ids:
            general_orders[nation_id] = {}
            general_records[nation_id] = {}
            if not has_staff(settings, nation_id):
                continue
            generals = state.nations[nation_id].generals or {}
            for general_id in sorted(generals, key=general_sort_key):
                name = generals[general_id].name
                leader = staff.object_for(nation_id, general_id)
                units = [unit.id for unit in units_of(state, nation_id, general_id)]
                if general_id not in called[nation_id]:
                    general_records[nation_id][general_id] = _unpaid_entry(name, leader, units)
                    continue
                raw, entry = _leader_turn(leader, answers.get((nation_id, general_id)),
                                          settings.deadline_s)
                report, rejected = "", []
                if not entry["missed_deadline"]:
                    try:
                        valid, rejected = validate_general_orders(
                            state, game_map, catalog, settings, nation_id, general_id, raw)
                    except Exception as exc:   # should never raise; if it does, play on
                        valid, rejected = GeneralOrders(), [_unchecked(exc)]
                    general_orders[nation_id][general_id] = valid
                    report = valid.report
                general_records[nation_id][general_id] = _general_entry(
                    name, units, raw, report, rejected, entry)
        result = resolve_turn(state, game_map, catalog, settings, orders,
                              general_orders=general_orders)
    else:
        result = resolve_turn(state, game_map, catalog, settings, orders)
    # Contracts 17.26: nothing of the advisers reaches resolve_turn.
    adviser_records: dict[str, dict | None] = {}
    if adviser_game:
        for nation_id in nation_ids:
            nation = state.nations.get(nation_id)
            adviser = nation.adviser if nation is not None else None
            if adviser is None or not has_adviser_seat(settings, nation_id):
                adviser_records[nation_id] = None
                continue
            leader = advisers[nation_id]
            if not advised[nation_id]:
                adviser_records[nation_id] = _adviser_unpaid_entry(adviser.question, leader)
                continue
            raw, entry = _leader_turn(leader, answers.get((nation_id, ADVISER_SEAT)),
                                      settings.deadline_s)
            paper, rejected = "", []
            if not entry["missed_deadline"]:
                try:
                    paper, rejected = validate_adviser_paper(catalog, raw)
                except Exception as exc:   # should never raise; if it does, play on
                    paper, rejected = "", [_unchecked(exc)]
            adviser_records[nation_id] = _adviser_entry(adviser.question, raw, paper,
                                                        rejected, entry)
    record = {
        "events": result.events,
        "orders": raw_orders,
        "rejections": rejections,
        "leaders": leader_records,
    }
    if settings.fog:
        record["messages"] = messages
    if command_on:
        record["generals"] = general_records
    if adviser_game:
        record["advisers"] = adviser_records
    record = json_safe(record)
    new_beliefs = update_beliefs(beliefs, result.state, game_map, catalog, settings,
                                 result.events)
    if new_workspaces is not None:
        new_workspaces = json_safe(new_workspaces)
    return result.state, record, new_beliefs, new_workspaces


def _unchecked(exc: Exception) -> dict:
    """The one rejection of orders whose check raised (it should never)."""
    return {
        "order": {"orders": "..."},
        "reason": _one_line("your orders could not be checked and nothing was "
                            f"applied ({type(exc).__name__}: {exc})"),
    }


def _seat_spend(record: dict) -> dict[str, list[dict]]:
    """Every seat's record entry that holds spend, by nation: the leader's,
    then (command on) each general's, then (17.26) the adviser's."""
    spend: dict[str, list[dict]] = {}
    for nation_id, entry in record["leaders"].items():
        spend.setdefault(nation_id, []).append(entry)
    for nation_id, entries in (record.get("generals") or {}).items():
        for general_id in sorted(entries, key=general_sort_key):
            spend.setdefault(nation_id, []).append(entries[general_id])
    for nation_id, entry in (record.get("advisers") or {}).items():
        if entry is not None:
            spend.setdefault(nation_id, []).append(entry)
    return spend


def _money(amount: float) -> str:
    return f"${amount:.4f}"


def run_game(run_dir: RunDir, leaders: dict[str, Leader],
             on_turn: Callable[[dict], None] | None = None,
             max_cost_usd: float | None = None,
             generals: dict[str, list[Leader]] | None = None,
             advisers: dict[str, Leader] | None = None) -> dict:
    """Play the run in ``run_dir`` from its latest turn to the end and return
    the final manifest. ``on_turn`` is called with each new turn file's
    contents after the manifest has been updated.

    ``max_cost_usd`` is the cost limit for this call (``None``: no limit); it
    is stored in the manifest. The run stops with status ``aborted`` and an
    ``abort_reason`` once its total cost exceeds the limit, or when a leader
    keeps failing (see the module docstring). A part-played or aborted run is
    continued; a finished one is left alone.

    ``generals`` (command in play, contracts 17.10) maps each nation with a
    staff to a list of at least ``command_max_generals`` interchangeable
    leader objects built from its ``generals`` spec; with command off it is
    not read. ``advisers`` (contracts 17.26) maps each nation with an adviser
    seat to one leader object built from its ``adviser`` spec; entries for
    other nations are ignored, and with no adviser seat in the game it is not
    read."""
    if max_cost_usd is not None:
        if (isinstance(max_cost_usd, bool) or not isinstance(max_cost_usd, (int, float))
                or not math.isfinite(max_cost_usd) or max_cost_usd < 0):
            raise ValueError(
                f"max_cost_usd must be a number of dollars, 0 or more, got {max_cost_usd!r}")
        max_cost_usd = float(max_cost_usd)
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
    beliefs = turn_file.get("beliefs")
    beliefs = beliefs if isinstance(beliefs, dict) else {}
    workspaces = None
    if settings.memory:
        # A missing key (a run whose memory was switched on later) is empty.
        stored_workspaces = turn_file.get("workspaces")
        stored_workspaces = stored_workspaces if isinstance(stored_workspaces, dict) else {}
        workspaces = {nation_id: _workspace_of(stored_workspaces, nation_id)
                      for nation_id in nation_ids}

    if state.status != "running":
        # Nothing left to play. Only repair a manifest that missed the news.
        if manifest.get("status") != "finished":
            manifest["status"] = "finished"
            manifest["outcome"] = state.outcome
            manifest["abort_reason"] = None
            run_dir.write_manifest(manifest)
        return manifest

    for nation_id in nation_ids:
        if nation_id not in leaders:
            raise ValueError(f"no leader given for nation '{nation_id}'")
    staff = None
    if uses_command(settings):
        wanted = int(catalog.rule("command_max_generals"))
        given = generals if isinstance(generals, dict) else {}
        objects: dict[str, list[Leader]] = {}
        for nation_id in nation_ids:
            if not has_staff(settings, nation_id):
                continue
            own = given.get(nation_id)
            if not isinstance(own, (list, tuple)) or len(own) < wanted:
                raise ValueError(
                    f"nation '{nation_id}' has a staff: give at least {wanted} leader "
                    f"objects for its generals, got "
                    f"{len(own) if isinstance(own, (list, tuple)) else 'none'}")
            objects[nation_id] = list(own)
        staff = _Staff(objects)
        staff.seat(state)
    # Contracts 17.26: one adviser object for each nation with an adviser seat.
    adviser_objects: dict[str, Leader] = {}
    seated = [nation_id for nation_id in nation_ids if has_adviser_seat(settings, nation_id)]
    if seated:
        given_advisers = advisers if isinstance(advisers, dict) else {}
        for nation_id in seated:
            own = given_advisers.get(nation_id)
            if not callable(getattr(own, "take_turn", None)):
                raise ValueError(
                    f"nation '{nation_id}' has an adviser seat: give one leader object "
                    f"for its adviser, got {'none' if own is None else type(own).__name__}")
            adviser_objects[nation_id] = own

    # Continuing (or starting): the manifest says so, and holds this call's
    # cost limit. Written only if something in it changes.
    stored = json.dumps(manifest, sort_keys=True)
    totals = _read_totals(manifest, nation_ids)
    manifest["totals"] = totals
    manifest["status"] = "running"
    manifest["outcome"] = None
    manifest["abort_reason"] = None
    manifest["max_cost_usd"] = max_cost_usd
    everyone = [leaders[nation_id] for nation_id in nation_ids]
    if staff is not None:
        everyone += [leader for own in staff.objects.values() for leader in own]
    everyone += [adviser_objects[nation_id] for nation_id in sorted(adviser_objects)]
    calls = _LeaderCalls(everyone)
    # Kept per seat: (nation id, "") for a leader, (nation id, general id)
    # for a general (contracts 17.10), (nation id, ADVISER_SEAT) for an
    # adviser (17.26).
    error_streak: dict[tuple[str, str], int] = {(nation_id, ""): 0 for nation_id in nation_ids}
    last_error: dict[tuple[str, str], str] = {}
    general_names: dict[tuple[str, str], str] = {}

    def seat_order(seat: tuple[str, str]) -> tuple:
        """Leaders first, then generals by nation and id, then advisers by nation."""
        nation_id, who = seat
        if not who:
            return (0, nation_id, 0)
        if who == ADVISER_SEAT:
            return (2, nation_id, 0)
        return (1, nation_id, general_sort_key(who))

    def fold_late() -> None:
        """Late spend that no turn file will hold goes into the totals alone."""
        _add_to_totals(totals, calls.take_all_late())

    def why_stop() -> str | None:
        """Why the game must not go on, or None."""
        if max_cost_usd is not None:
            spent = totals["cost_usd"] + calls.late_cost()
            if spent > max_cost_usd:
                return (f"total cost {_money(spent)} is over the limit of "
                        f"{_money(max_cost_usd)}")
        for seat in sorted(error_streak, key=seat_order):
            if error_streak[seat] >= ERROR_STREAK_LIMIT:
                nation_id, general_id = seat
                if general_id == ADVISER_SEAT:
                    who = f"{nation_id}'s adviser"
                elif general_id:
                    who = f"{nation_id}'s general {general_names.get(seat, '')} ({general_id})"
                else:
                    who = f"{nation_id}'s leader"
                return _one_line(
                    f"{who} failed {error_streak[seat]} turns in a "
                    f"row; the last reason was: {last_error[seat]}")
        return None

    try:
        reason = why_stop()
        if reason is not None:
            fold_late()
            manifest["status"] = "aborted"
            manifest["abort_reason"] = reason
        if json.dumps(manifest, sort_keys=True) != stored:
            run_dir.write_manifest(manifest)

        while manifest["status"] == "running":
            new_state, record, new_beliefs, new_workspaces = _play_turn(
                state, last_record, beliefs, game_map, catalog, settings,
                nation_ids, leaders, calls, workspaces, run_dir, staff, adviser_objects)
            # What a reader of the file will see; strict, so NaN can never slip in.
            if new_workspaces is None:
                made = make_turn_file(new_state, record, new_beliefs)
            else:
                made = make_turn_file(new_state, record, new_beliefs, new_workspaces)
            turn_file = json.loads(json.dumps(
                made, sort_keys=True, ensure_ascii=False, allow_nan=False))

            # The turn file first: the viewer learns of it from the manifest.
            _write_turn(run_dir, new_state, record, new_beliefs, new_workspaces)
            state = GameState.from_dict(turn_file["state"])
            last_record = turn_file["record"]
            beliefs = turn_file["beliefs"]
            if new_workspaces is not None:
                workspaces = turn_file["workspaces"]
            for nation_id, entries in _seat_spend(last_record).items():
                for entry in entries:
                    _add_to_totals(totals, {nation_id: entry})
            seat_entries = [((nation_id, ""), last_record["leaders"][nation_id])
                            for nation_id in nation_ids]
            for nation_id, entries in (last_record.get("generals") or {}).items():
                for general_id in sorted(entries, key=general_sort_key):
                    entry = entries[general_id]
                    if entry["missed_deadline"] and entry["miss_reason"] == "unpaid":
                        continue    # not called: neither adds to his streak nor clears it
                    general_names[(nation_id, general_id)] = entry["name"]
                    seat_entries.append(((nation_id, general_id), entry))
            for nation_id, entry in sorted((last_record.get("advisers") or {}).items()):
                if entry is None or (entry["missed_deadline"]
                                     and entry["miss_reason"] == "unpaid"):
                    continue    # no adviser, or not called: his streak stands as it is
                seat_entries.append(((nation_id, ADVISER_SEAT), entry))
            for seat, entry in seat_entries:
                miss = entry["miss_reason"] if entry["missed_deadline"] else None
                if isinstance(miss, str) and miss.startswith("error:"):
                    error_streak[seat] = error_streak.get(seat, 0) + 1
                    last_error[seat] = miss
                else:
                    error_streak[seat] = 0
            if staff is not None:
                staff.seat(state)

            manifest["latest_turn"] = state.turn
            manifest["outcome"] = turn_file["state"]["outcome"]
            reason = None if state.status != "running" else why_stop()
            if state.status != "running":
                manifest["status"] = "finished"
            elif reason is not None:
                manifest["status"] = "aborted"
                manifest["abort_reason"] = reason
            if manifest["status"] != "running":
                fold_late()
            run_dir.write_manifest(manifest)

            if on_turn is not None:
                on_turn(turn_file)
    except BaseException as exc:
        if manifest.get("status") == "running":
            manifest["status"] = "aborted"
            after = f"after turn {manifest.get('latest_turn')}"
            if isinstance(exc, KeyboardInterrupt):
                manifest["abort_reason"] = f"interrupted {after}"
            else:
                manifest["abort_reason"] = _one_line(
                    f"stopped by an error {after}: {type(exc).__name__}: {exc}")
            try:
                fold_late()
                run_dir.write_manifest(manifest)
            except Exception:
                pass
        raise
    return manifest
