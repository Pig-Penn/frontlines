"""The command line: ``python -m frontlines <command>`` (docs/contracts.md 6.9, 17.1).

    run     play a new game
    resume  continue a part-played or aborted game
    mapgen  write a generated map to a file
    view    serve the browser viewer
    battle  play a battle of a few built machines (docs/battle-contracts.md)

Leader specs are ``scripted:<strategy>``, ``claude:<model id>``,
``claude:<model id>@<effort>``, ``ollama:<model>`` or ``ollama:<model>@<think>``
(``<think>`` is off, on, low, medium, high or max). ``claude-code:<model>[@<effort>]``
plays Claude through the installed Claude Code program, on its user's plan and without
an API key; in ``run`` it needs ``--no-memory``. When ``--deadline`` is not
given, a game with an ``ollama`` leader gets 300 seconds a turn instead of 120:
local models are slower, and two of them may queue behind each other.

Everything printed is plain ASCII, so a console that cannot encode a
character never stops a game. Mistakes in the arguments (an unknown strategy,
a missing or invalid map, a run id already in use) give a one-line error on
stderr and exit code 1; argparse's own usage errors exit with 2; Ctrl+C
during a game marks the run aborted and exits with 130. A game stopped by its
cost limit exits with 0; one stopped because a leader kept failing exits
with 1. Either way the reason is printed.

The cost limit of a run is kept in its manifest: ``resume`` uses it unless
``--max-cost`` gives another.

``run`` plays with fog of war (phase 2) unless ``--no-fog`` is given, and
with memory (phase 3: documents kept across turns, AI leaders play a short
tool loop) unless ``--no-memory`` is given. ``resume`` keeps the fog and
memory settings stored in the run's manifest. The first line printed names
"no memory" only when memory is off.

``run`` and ``mapgen`` generate maps with geography (coasts, rivers, peaks
and lakes; contracts 9.8) unless ``--flat`` is given, which gives the plain
land maps of the earlier phases. ``run --map FILE`` plays the file as it is
and ignores ``--flat``; ``resume`` uses the map stored in the run.

``run`` plays with the economy (phase 4: men, buildings and rail; contracts
10.9) unless ``--no-economy`` is given, and ``run`` and ``mapgen`` generate
maps with each region's men unless it is given; with it, the game and the map
are exactly as before phase 4. ``run --map FILE`` keeps the file as it is
either way (regions without men get the catalog's defaults). ``resume`` keeps
the run's setting. The first line printed names "no economy" only when the
economy is off.

An economy game also has supply lines and encirclement (phase 4 stage C;
contracts 12.1) unless ``run --no-supply`` is given; ``--no-economy`` turns
supply off too, and ``resume`` keeps the run's setting. The first line
printed names "no supply" only for an economy game with supply off.

An economy game also has research (phase 5; contracts 13.1) unless
``run --no-tech`` is given; ``--no-economy`` turns tech off too, and
``resume`` keeps the run's setting. The first line printed names "no tech"
only for an economy game with tech off. ``run --start-date YYYY-MM`` (default
1918-01) and ``--months-per-turn N`` (default 1) set the era calendar.

Navy (the naval step; contracts 15.2) needs the economy, supply and a map with
sea zones. A ``run`` that has them plays with it unless ``--no-navy`` is given
(``NAVY_DEFAULT``; were it false, the hidden flag ``run --navy`` would turn navy
on). A generated map has zones only when the
run plays with navy, so a run without it is phase 5's, map included. The first
line printed names "no navy" only when the flag was given and navy could have
been in play. ``resume`` keeps the run's setting.

Command (phase 6: generals; contracts 17.1) is on unless ``run --no-command``
is given. Each side's generals are played by ``--a-generals`` /
``--b-generals`` (a leader spec, or ``none`` for no staff); the default is the
side's own leader spec. When both are ``none`` the game is played with command
off, as with ``--no-command``; either flag together with ``--no-command`` is
an error. ``--command-cost claude|all|none`` (default ``claude``) says whose
generals cost upkeep: the sides whose generals are Claude models, every side
with a staff, or nobody. When ``--deadline`` is not given and some side's
generals are ``ollama``, the deadline is 420 seconds (a turn asks up to four
local models at once). Every general's leader object is built before the game
starts, so a model with no price, missing credentials or an Ollama server
that is not running stops it before turn 1. The first line printed names "no
command" when the flag was given, and otherwise each side's generals after
its leader. ``resume`` keeps the run's command settings and generals specs.

The standing adviser (phase 6 stage B; contracts 17.17): each side with a
staff has an adviser seat played by ``--a-adviser`` / ``--b-adviser`` (a
leader spec, or ``none``); the default is the side's own leader spec. A side
without a staff has no seat, and a spec other than ``none`` for it is an
error, as is either flag with ``--no-command``. ``--a-adviser none
--b-adviser none`` is the stage A game. ``--command-cost`` also says whose
adviser pays upkeep, by the adviser's own spec. When ``--deadline`` is not
given and some side's adviser is ``ollama``, the default is 60 seconds more.
Every adviser's leader object is built before the game starts. The first line
printed names each side's adviser after its generals; ``resume`` keeps the
run's adviser settings and specs.

Collapse and peace (phase 7 stage A; contracts 18.1, 18.9): both are on
unless ``--no-collapse`` / ``--no-peace``, and combine with every other flag.
The turn line adds the standing offers and the running collapse clocks, and
the end of a game prints how it ended: a collapse, both nations collapsing,
a peace (whose offer, or "agreed by both") or a surrender. ``resume`` keeps
the run's settings.

Designs (phase 7 stage B; contracts 19.1, 19.9): leader-designed units are on
exactly when the economy and tech are, unless ``--no-designs`` is given (so
``--no-economy`` or ``--no-tech`` turn them off without a word). The first
line printed names "no designs" directly after "no peace" when the flag was
given. ``resume`` reads the setting from the manifest: a stage A run resumes
with designs off.

``battle`` is the other mode: ``--a`` and ``--b`` take leader specs as ``run`` does
(the scripted ones are hunter, ambusher, steady, raider and combined), ``--rounds`` shortens the
battle, ``--round-seconds`` sets how long passes between orders, ``--deadline``
limits each call to a model, ``--max-cost`` stops asking Claude past that sum,
and a line is printed per round, with missed answers and refused orders.
``resume`` continues wars and refuses a battle.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import time
from pathlib import Path

from .leaders.base import Leader, make_leader
from .model import GameMap, GameState, Settings, add_months, load_default_catalog
from .runner import create_run, run_game
from .storage import RunDir, atomic_write_json, read_json

# The viewer's server lists only run directories named like this.
_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_PROG = "python -m frontlines"

DEFAULT_DEADLINE_S = 120.0
LOCAL_DEADLINE_S = 300.0         # the default when a leader runs on a local model
COMMAND_LOCAL_DEADLINE_S = 420.0  # the default when generals run on a local model (17.1)
ADVISER_LOCAL_EXTRA_S = 60.0     # added to the default when an adviser runs on one (17.17)
# --command-cost: whose generals pay upkeep (contracts 17.1).
COMMAND_COSTS = ("claude", "all", "none")
# Whether ``run`` plays with navy when it can (contracts 15.2).
NAVY_DEFAULT = True
# The <think> part of an ollama spec, as the manifest's "think" value.
THINK_SETTINGS = {"off": False, "on": True, "low": "low", "medium": "medium",
                  "high": "high", "max": "max"}


class CliError(Exception):
    """A mistake the user can fix; shown as one line, without a traceback."""


def _ascii(text: object) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


def _say(text: object = "") -> None:
    print(_ascii(text), file=sys.stdout, flush=True)


def _complain(text: object) -> None:
    print(_ascii(text), file=sys.stderr, flush=True)


def _money(amount: object) -> str:
    return f"${float(amount or 0):.4f}"


def _quote(text: object) -> str:
    text = str(text)
    return f'"{text}"' if re.search(r"\s", text) else text


def _count(number: object, word: str) -> str:
    """"1 region", "2 regions"."""
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


# ---------------------------------------------------------------------------
# Leaders, maps and run ids
# ---------------------------------------------------------------------------

def parse_leader_spec(text: str) -> dict:
    """``scripted:<strategy>``, ``claude:<model id>``,
    ``claude:<model id>@<effort>``, the same with ``claude-code``,
    ``ollama:<model>`` or ``ollama:<model>@<think>`` as the manifest's ``leader`` object. Only the
    first colon and the last ``@`` separate, so model names may hold colons
    (``ollama:qwen3.5:9b``). ``effort`` and ``think`` are left out of the
    object when the spec gives none (the leader's default then applies)."""
    kind, colon, rest = text.partition(":")
    kind, rest = kind.strip(), rest.strip()
    if colon and rest:
        if kind == "scripted":
            return {"kind": "scripted", "strategy": rest}
        if kind in ("claude", "claude-code", "ollama"):
            model, at, option = rest.rpartition("@")
            if not at:
                return {"kind": kind, "model": rest}
            model, option = model.strip(), option.strip()
            if model and option:
                if kind != "ollama":
                    return {"kind": kind, "model": model, "effort": option}
                if option not in THINK_SETTINGS:
                    raise CliError(f"unknown think setting {option!r} in {text!r}; choose one "
                                   f"of {', '.join(THINK_SETTINGS)}")
                return {"kind": "ollama", "model": model, "think": THINK_SETTINGS[option]}
    raise CliError(f"not a leader spec: {text!r} (use scripted:<strategy>, "
                   f"claude:<model id>[@<effort>], claude-code:<model>[@<effort>] or "
                   f"ollama:<model>[@<think>])")


def _effort(spec: object) -> str | None:
    effort = spec.get("effort") if isinstance(spec, dict) else None
    return effort if isinstance(effort, str) and effort else None


def _think(spec: object) -> str | None:
    """The ``<think>`` word of an ollama spec that sets one (off, on, low...)."""
    if not isinstance(spec, dict) or spec.get("kind") != "ollama" or "think" not in spec:
        return None
    think = spec.get("think")
    if think is True:
        return "on"
    if think is False:
        return "off"
    return think if isinstance(think, str) and think else None


def _variant(spec: object) -> str | None:
    """What follows the ``@`` in a spec: a Claude effort or an ollama think setting."""
    return _think(spec) if isinstance(spec, dict) and spec.get("kind") == "ollama" \
        else _effort(spec)


def _spec_text(spec: object) -> str:
    if isinstance(spec, dict):
        if spec.get("kind") == "scripted":
            return f"scripted:{spec.get('strategy')}"
        if spec.get("kind") in ("claude", "claude-code", "ollama"):
            variant = _variant(spec)
            return f"{spec.get('kind')}:{spec.get('model')}" + (f"@{variant}" if variant else "")
    return "unknown"


def _is_local(spec: object) -> bool:
    return isinstance(spec, dict) and spec.get("kind") == "ollama"


def _make_leaders(specs: dict[str, dict], seed: int) -> dict[str, Leader]:
    leaders = {}
    for nation_id in sorted(specs):
        try:
            leaders[nation_id] = make_leader(specs[nation_id], nation_id, seed)
        except ImportError as exc:
            raise CliError(f"cannot load the leader {_spec_text(specs[nation_id])} "
                           f"for {nation_id}: {exc}") from None
        except Exception as exc:
            raise CliError(f"cannot make the leader {_spec_text(specs[nation_id])} "
                           f"for {nation_id}: {exc}") from None
    return leaders


def parse_generals_spec(text: str | None, leader_spec: dict) -> dict | None:
    """``--a-generals`` / ``--b-generals``: a leader spec, or ``none`` (None:
    the side has no staff). Not given, the side's own leader spec."""
    if text is None:
        return dict(leader_spec)
    if text.strip().lower() == "none":
        return None
    return parse_leader_spec(text)


def parse_adviser_spec(text: str | None, leader_spec: dict, generals_spec: dict | None,
                       flag: str = "--a-adviser") -> dict | None:
    """``--a-adviser`` / ``--b-adviser`` (contracts 17.17): a leader spec, or
    ``none`` (None: no adviser seat). Not given, the side's own leader spec
    when it has a staff; a side without a staff has no seat, and any spec
    but ``none`` for it is an error."""
    if text is not None and text.strip().lower() == "none":
        return None
    if generals_spec is None:
        if text is not None:
            raise CliError(f"{flag} {text} needs generals: that side's generals are none "
                           f"(an adviser sits on a staff), so give {flag} none or leave "
                           f"it out")
        return None
    if text is None:
        return dict(leader_spec)
    return parse_leader_spec(text)


def _make_advisers(specs: dict[str, dict], seed: int) -> dict[str, Leader]:
    """One leader object per nation with an adviser seat, built from its
    ``adviser`` spec (contracts 17.26)."""
    advisers: dict[str, Leader] = {}
    for nation_id in sorted(specs):
        try:
            advisers[nation_id] = make_leader(specs[nation_id], nation_id, seed)
        except ImportError as exc:
            raise CliError(f"cannot load the adviser {_spec_text(specs[nation_id])} "
                           f"for {nation_id}: {exc}") from None
        except Exception as exc:
            raise CliError(f"cannot make the adviser {_spec_text(specs[nation_id])} "
                           f"for {nation_id}: {exc}") from None
    return advisers


def _general_count(catalog) -> int:
    """How many leader objects to build for a nation's generals: one per
    general it may have at a time, and never none, so the spec is always
    tried before the game starts."""
    return max(1, int(catalog.rule("command_max_generals")))


def _make_generals(specs: dict[str, dict], seed: int, count: int) -> dict[str, list[Leader]]:
    """``count`` interchangeable leader objects per nation with a staff, each
    built from its ``generals`` spec (contracts 17.10)."""
    generals: dict[str, list[Leader]] = {}
    for nation_id in sorted(specs):
        objects = []
        for _ in range(count):
            try:
                objects.append(make_leader(specs[nation_id], nation_id, seed))
            except ImportError as exc:
                raise CliError(f"cannot load the generals {_spec_text(specs[nation_id])} "
                               f"for {nation_id}: {exc}") from None
            except Exception as exc:
                raise CliError(f"cannot make the generals {_spec_text(specs[nation_id])} "
                               f"for {nation_id}: {exc}") from None
        generals[nation_id] = objects
    return generals


def _load_map(path: Path) -> GameMap:
    try:
        data = read_json(path)
    except FileNotFoundError:
        raise CliError(f"map file not found: {path}") from None
    except OSError as exc:
        raise CliError(f"cannot read map file {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise CliError(f"map file {path} is not valid JSON: {exc}") from None
    try:
        game_map = GameMap.from_dict(data)
        game_map.validate()
    except (ValueError, KeyError, TypeError) as exc:
        raise CliError(f"invalid map {path}: {exc}") from None
    return game_map


def _label(spec: dict) -> str:
    """A spec as part of a run id: ``qwen3.5:9b`` becomes ``qwen3.5-9b``."""
    raw = spec.get("strategy") if spec.get("kind") == "scripted" else spec.get("model")
    if _think(spec):
        raw = f"{raw}-think-{_think(spec)}"
    elif _effort(spec):
        raw = f"{raw}-{_effort(spec)}"
    label = re.sub(r"[^A-Za-z0-9._-]+", "-", str(raw)).strip("-.")
    return label or re.sub(r"[^A-Za-z0-9._-]+", "-", str(spec.get("kind"))).strip("-.") or "leader"


def _default_run_ids(seed: int, spec_a: dict, spec_b: dict, prefix: str = ""):
    base = f"{prefix}seed{seed}-{_label(spec_a)}-vs-{_label(spec_b)}"
    yield base
    number = 2
    while True:
        yield f"{base}-{number}"
        number += 1


def _check_max_cost(max_cost: float | None) -> None:
    if max_cost is not None and not (math.isfinite(max_cost) and max_cost >= 0):
        raise CliError("--max-cost must be an amount in dollars, 0 or more")


def _check_run_id(run_id: str) -> None:
    if not _RUN_ID.fullmatch(run_id):
        raise CliError(f"not a usable run id: {run_id!r} (letters, digits, '.', '_' and "
                       f"'-' only, starting with a letter or digit)")


# ---------------------------------------------------------------------------
# Playing and reporting
# ---------------------------------------------------------------------------

def _turn_line(turn_file: dict, nation_ids: list[str], cost_so_far: float,
               efforts: dict[str, str] | None = None,
               timed: list[str] | None = None) -> str:
    """One compact line for a turn. A nation whose leader runs at a set
    effort (or think setting) is shown as ``<nation id>@<effort>``. For the
    nations in ``timed`` (local models, which cost nothing but time) the
    leader's latency this turn is added."""
    efforts = efforts or {}
    state = turn_file.get("state", {})
    record = turn_file.get("record", {})
    regions = {nation_id: 0 for nation_id in nation_ids}
    for region in state.get("regions", {}).values():
        owner = region.get("owner")
        regions[owner] = regions.get(owner, 0) + 1
    units = {nation_id: 0 for nation_id in nation_ids}
    for unit in state.get("units", []):
        units[unit.get("nation")] = units.get(unit.get("nation"), 0) + 1
    events = record.get("events", [])
    battles = sum(1 for event in events if event.get("type") == "battle")
    captures = sum(1 for event in events if event.get("type") == "capture")
    parts = [f"turn {turn_file.get('turn'):>3}  {turn_file.get('date')}"]
    for nation_id in nation_ids:
        name = f"{nation_id}@{efforts[nation_id]}" if efforts.get(nation_id) else nation_id
        parts.append(f"{name} {_count(regions[nation_id], 'region'):>10} "
                     f"{_count(units[nation_id], 'unit'):>8}")
    parts.append(f"battles {battles:>2} captures {captures:>2}")
    parts.append(f"cost {_money(cost_so_far)}")
    leaders = record.get("leaders", {})
    times = [f"{nation_id} {float(leaders[nation_id].get('latency_s') or 0):.1f}s"
             for nation_id in (timed or []) if isinstance(leaders.get(nation_id), dict)]
    if times:
        parts.append("time " + " ".join(times))
    missed = [
        f"{nation_id} ({record['leaders'][nation_id].get('miss_reason')})"
        for nation_id in nation_ids
        if record.get("leaders", {}).get(nation_id, {}).get("missed_deadline")
    ]
    # Command on: a general who missed, and apart, one not paid (contracts 17.10).
    unpaid = []
    for nation_id in nation_ids:
        staff = (record.get("generals") or {}).get(nation_id) or {}
        for general_id, entry in staff.items():
            if not (isinstance(entry, dict) and entry.get("missed_deadline")):
                continue
            if entry.get("miss_reason") == "unpaid":
                unpaid.append(f"{nation_id}/{general_id}")
            else:
                missed.append(f"{nation_id}/{general_id} ({entry.get('miss_reason')})")
    # An adviser who missed, or was not paid (contracts 17.26).
    for nation_id in nation_ids:
        entry = (record.get("advisers") or {}).get(nation_id)
        if not (isinstance(entry, dict) and entry.get("missed_deadline")):
            continue
        if entry.get("miss_reason") == "unpaid":
            unpaid.append(f"{nation_id} adviser")
        else:
            missed.append(f"{nation_id} adviser ({entry.get('miss_reason')})")
    if missed:
        parts.append("missed: " + ", ".join(missed))
    if unpaid:
        parts.append("unpaid: " + ", ".join(unpaid))
    # Phase 7 (contracts 18.9): offers made this turn, and collapse clocks running.
    offers = [f"{event.get('nation')} {event.get('kind')}" for event in events
              if event.get("type") == "peace_offered"]
    if offers:
        parts.append("offers: " + ", ".join(offers))
    clocks = [f"{event.get('nation')} {event.get('turns')}" for event in events
              if event.get("type") == "collapse_clock" and (event.get("turns") or 0) > 0]
    if clocks:
        parts.append("collapse: " + ", ".join(clocks))
    return " | ".join(parts)


def _outcome_text(manifest: dict, names: dict[str, str], date: str) -> str:
    turn = manifest.get("latest_turn")
    outcome = manifest.get("outcome")
    status = manifest.get("status")
    if isinstance(outcome, dict):
        kind = outcome.get("type")
        if kind == "capital_capture":
            winner = outcome.get("winner")
            return (f"{names.get(winner, winner)} ({winner}) won by capturing the enemy "
                    f"capital on turn {turn} ({date})")
        if kind == "mutual_capture":
            return f"draw: both capitals fell on turn {turn} ({date})"
        if kind == "era_end":
            return f"draw: the era ended on turn {turn} ({date}) with both capitals standing"
        by = outcome.get("by")
        winner = outcome.get("winner")
        if kind == "collapse":
            return (f"{names.get(winner, winner)} ({winner}) won: {names.get(by, by)} ({by}) "
                    f"collapsed on turn {turn} ({date})")
        if kind == "mutual_collapse":
            return f"draw: both nations collapsed on turn {turn} ({date})"
        if kind == "peace":
            if by:
                return (f"draw: peace on turn {turn} ({date}), offered by "
                        f"{names.get(by, by)} ({by})")
            return f"draw: peace on turn {turn} ({date}), agreed by both"
        if kind == "surrender":
            return (f"{names.get(winner, winner)} ({winner}) won: {names.get(by, by)} ({by}) "
                    f"surrendered on turn {turn} ({date})")
        return f"{kind} on turn {turn} ({date})"
    if status == "aborted":
        return f"aborted after turn {turn} ({date}), no result"
    return f"{status} after turn {turn} ({date}), no result"


def _over_limit(manifest: dict) -> bool:
    """True when the run's total cost is past its stored cost limit."""
    cap = manifest.get("max_cost_usd")
    total = (manifest.get("totals") or {}).get("cost_usd") or 0
    return (isinstance(cap, (int, float)) and not isinstance(cap, bool)
            and isinstance(total, (int, float)) and total > cap)


def _summary(run_dir: RunDir, runs_dir: Path, manifest: dict, elapsed_s: float | None) -> None:
    nations = [n for n in manifest.get("nations", []) if isinstance(n, dict)]
    names = {n.get("id"): n.get("name") for n in nations}
    try:
        date = run_dir.read_turn(manifest.get("latest_turn")).get("date")
    except (OSError, ValueError):
        date = "?"
    totals = manifest.get("totals") or {}
    by_nation = totals.get("by_nation") or {}
    outcome = manifest.get("outcome") if isinstance(manifest.get("outcome"), dict) else {}
    strength = outcome.get("strength") or {}

    cap = manifest.get("max_cost_usd")
    cap = cap if isinstance(cap, (int, float)) and not isinstance(cap, bool) else None
    aborted = manifest.get("status") == "aborted"

    _say("")
    _say(f"Outcome: {_outcome_text(manifest, names, date)}")
    if aborted and manifest.get("abort_reason"):
        _say(f"Reason: {manifest.get('abort_reason')}")
    played = f"Turns played: {manifest.get('latest_turn')}"
    if elapsed_s is not None:
        played += f" (this session: {elapsed_s:.1f}s)"
    _say(played)
    width = max([len(str(n.get("id"))) for n in nations] or [0])
    for nation in nations:
        nation_id = nation.get("id")
        row = by_nation.get(nation_id) or {}
        line = f"  {str(nation_id):<{width}}  {_spec_text(nation.get('leader'))}"
        if "generals" in nation:
            line += f"  generals {_spec_text(nation.get('generals'))}"
        if "adviser" in nation:
            line += f"  adviser {_spec_text(nation.get('adviser'))}"
        line += (f"  cost {_money(row.get('cost_usd'))}"
                f"  tokens in {row.get('input_tokens', 0)} out {row.get('output_tokens', 0)}")
        # "in" is uncached input; cache reads and writes are counted apart.
        if row.get("cache_read_input_tokens"):
            line += f" cache-read {row.get('cache_read_input_tokens')}"
        if row.get("cache_creation_input_tokens"):
            line += f" cache-write {row.get('cache_creation_input_tokens')}"
        held = strength.get(nation_id)
        if isinstance(held, dict):
            line += (f"  final: {_count(held.get('regions'), 'region')}, "
                     f"{_count(held.get('units'), 'unit')}, "
                     f"strength {held.get('total_strength')}")
        _say(line)
    total = totals.get("cost_usd") or 0
    _say(f"Total cost: {_money(total)}" + (f" (limit {_money(cap)})" if cap is not None else ""))
    _say(f"Run: {run_dir.path}")
    _say(f"View: {_PROG} view --runs-dir {_quote(runs_dir)}")
    if aborted:
        resume = f"{_PROG} resume {manifest.get('run_id')} --runs-dir {_quote(runs_dir)}"
        if _over_limit(manifest):
            # The stored limit is already passed: resuming needs a higher one.
            # The example allows as much again as the old limit did.
            example = math.ceil((total + max(cap, 0.01)) * 100) / 100
            _say(f"Resume with a higher cost limit, for example: "
                 f"{resume} --max-cost {example:.2f}")
        elif cap is not None:
            _say(f"Resume (keeps the cost limit of {_money(cap)}): {resume}")
        else:
            _say(f"Resume: {resume}")


def _play(run_dir: RunDir, runs_dir: Path, leaders: dict[str, Leader],
          max_cost: float | None, quiet: bool,
          generals: dict[str, list[Leader]] | None = None,
          advisers: dict[str, Leader] | None = None) -> int:
    manifest = run_dir.read_manifest()
    nations = [n for n in manifest.get("nations", []) if isinstance(n, dict)]
    nation_ids = [n.get("id") for n in nations]
    efforts = {n.get("id"): _variant(n.get("leader")) for n in nations
               if _variant(n.get("leader"))}
    timed = [n.get("id") for n in nations if _is_local(n.get("leader"))]
    spent = {"usd": float((manifest.get("totals") or {}).get("cost_usd") or 0.0)}

    def on_turn(turn_file: dict) -> None:
        record = turn_file.get("record", {})
        for entry in record.get("leaders", {}).values():
            spent["usd"] += float(entry.get("cost_usd") or 0.0)
        for staff in (record.get("generals") or {}).values():
            for entry in staff.values():
                spent["usd"] += float(entry.get("cost_usd") or 0.0)
        for entry in (record.get("advisers") or {}).values():
            if isinstance(entry, dict):
                spent["usd"] += float(entry.get("cost_usd") or 0.0)
        if not quiet:
            _say(_turn_line(turn_file, nation_ids, spent["usd"], efforts, timed))

    started = time.monotonic()
    try:
        # With command off run_game is called exactly as before (17.10), and
        # with no adviser seat as in stage A (17.26).
        extra = {"generals": generals} if generals else {}
        if advisers:
            extra["advisers"] = advisers
        manifest = run_game(run_dir, leaders, on_turn=on_turn, max_cost_usd=max_cost, **extra)
    except KeyboardInterrupt:
        _complain("")
        _complain("Interrupted: the run is marked aborted.")
        _summary(run_dir, runs_dir, run_dir.read_manifest(), time.monotonic() - started)
        return 130
    _summary(run_dir, runs_dir, manifest, time.monotonic() - started)
    # Stopped by the cost limit: the run did what it was told. Stopped
    # because a leader kept failing: the game could not work.
    if manifest.get("status") == "aborted" and not _over_limit(manifest):
        return 1
    return 0


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _cmd_run(args: argparse.Namespace) -> int:
    if args.turns < 1:
        raise CliError("--turns must be at least 1")
    if args.deadline is not None and not args.deadline > 0:
        raise CliError("--deadline must be above 0 seconds")
    if args.unit_cap < 0:
        raise CliError("--unit-cap must not be negative")
    if args.months_per_turn < 1:
        raise CliError("--months-per-turn must be at least 1")
    try:
        add_months(args.start_date, 0)
    except ValueError:
        raise CliError(f"--start-date must be YYYY-MM, got {args.start_date!r}") from None
    _check_max_cost(args.max_cost)
    spec_a = parse_leader_spec(args.a)
    spec_b = parse_leader_spec(args.b)
    if args.no_command and (args.a_generals is not None or args.b_generals is not None):
        raise CliError("--a-generals and --b-generals cannot be given with --no-command")
    if args.no_command and (args.a_adviser is not None or args.b_adviser is not None):
        raise CliError("--a-adviser and --b-adviser cannot be given with --no-command")
    if args.no_command:
        generals_a = generals_b = None
    else:
        generals_a = parse_generals_spec(args.a_generals, spec_a)
        generals_b = parse_generals_spec(args.b_generals, spec_b)
    # Contracts 17.17: an adviser seat for a side with a staff whose adviser is not none.
    adviser_a = parse_adviser_spec(args.a_adviser, spec_a, generals_a, "--a-adviser")
    adviser_b = parse_adviser_spec(args.b_adviser, spec_b, generals_b, "--b-adviser")
    command = generals_a is not None or generals_b is not None
    local = _is_local(spec_a) or _is_local(spec_b)
    local_generals = command and (_is_local(generals_a) or _is_local(generals_b))
    local_adviser = _is_local(adviser_a) or _is_local(adviser_b)
    deadline = args.deadline
    if deadline is None:
        deadline = (COMMAND_LOCAL_DEADLINE_S if local_generals
                    else LOCAL_DEADLINE_S if local else DEFAULT_DEADLINE_S)
        if local_adviser:
            deadline += ADVISER_LOCAL_EXTRA_S
    if args.run_id is not None:
        _check_run_id(args.run_id)

    catalog = load_default_catalog()
    # Navy can be in play with the economy, supply and a map that has (or, for
    # a generated one, can be given) sea zones; it is when it is also wanted.
    can_navy = not args.no_economy and not args.no_supply
    wants_navy = (NAVY_DEFAULT or args.navy) and not args.no_navy
    if args.map is not None:
        game_map = _load_map(Path(args.map))
        can_navy = can_navy and bool(game_map.sea_zones)
    else:
        can_navy = can_navy and not args.flat
        from .mapgen import generate_map
        try:
            game_map = generate_map(args.seed, args.regions, geography=not args.flat,
                                    economy=not args.no_economy,
                                    navy=can_navy and wants_navy)
        except ValueError as exc:
            raise CliError(f"cannot generate a map: {exc}") from None
    first, second = game_map.nations[0], game_map.nations[1]
    specs = {first.id: spec_a, second.id: spec_b}
    general_specs = {nation_id: spec for nation_id, spec in
                     ((first.id, generals_a), (second.id, generals_b)) if spec is not None}
    if args.command_cost == "all":
        paid = sorted(general_specs)
    elif args.command_cost == "claude":
        paid = sorted(nation_id for nation_id, spec in general_specs.items()
                      if spec.get("kind") == "claude")
    else:
        paid = []
    adviser_specs = {nation_id: spec for nation_id, spec in
                     ((first.id, adviser_a), (second.id, adviser_b)) if spec is not None}
    # --command-cost sets who pays for an adviser by the adviser's own spec (17.17).
    if args.command_cost == "all":
        adviser_paid = sorted(adviser_specs)
    elif args.command_cost == "claude":
        adviser_paid = sorted(nation_id for nation_id, spec in adviser_specs.items()
                              if spec.get("kind") == "claude")
    else:
        adviser_paid = []
    settings = Settings(seed=args.seed, max_turns=args.turns, unit_cap=args.unit_cap,
                        deadline_s=float(deadline), fog=not args.no_fog,
                        memory=not args.no_memory, economy=not args.no_economy,
                        supply=not args.no_economy and not args.no_supply,
                        tech=not args.no_economy and not args.no_tech,
                        navy=can_navy and wants_navy,
                        start_date=args.start_date,
                        months_per_turn=args.months_per_turn,
                        command=command,
                        command_nations=tuple(sorted(general_specs)),
                        command_paid=tuple(paid),
                        adviser_nations=tuple(sorted(adviser_specs)),
                        adviser_paid=tuple(adviser_paid),
                        collapse=not args.no_collapse,
                        peace=not args.no_peace,
                        designs=(not args.no_economy and not args.no_tech
                                 and not args.no_designs))
    if settings.memory and any(spec.get("kind") == "claude-code" for spec in specs.values()):
        raise CliError("a claude-code leader gives one answer a turn and has no memory tools: add --no-memory")
    leaders = _make_leaders(specs, args.seed)
    generals = _make_generals(general_specs, args.seed,
                              _general_count(catalog.for_settings(settings)))
    advisers = _make_advisers(adviser_specs, args.seed)

    runs_dir = Path(args.runs_dir)
    candidates = [args.run_id] if args.run_id is not None \
        else _default_run_ids(args.seed, spec_a, spec_b)
    run_dir = None
    for run_id in candidates:
        if args.run_id is None and (runs_dir / run_id).exists():
            continue
        try:
            # With no adviser seat create_run is called exactly as in stage A.
            extra = {"adviser_specs": adviser_specs} if adviser_specs else {}
            run_dir = create_run(runs_dir, run_id, game_map, catalog, settings, specs,
                                 general_specs, **extra)
            break
        except FileExistsError:
            if args.run_id is not None:
                raise CliError(f"run '{run_id}' already exists in {runs_dir}; "
                               f"choose another --run-id") from None
        except ValueError as exc:
            raise CliError(f"cannot start the game: {exc}") from None
        except OSError as exc:
            raise CliError(f"cannot create the run in {runs_dir}: "
                           f"{exc.strerror or exc}") from None

    if not args.quiet:
        def side(spec: dict, generals_spec: dict | None, adviser_spec: dict | None) -> str:
            if args.no_command:
                return _spec_text(spec)
            return (f"{_spec_text(spec)}, generals "
                    + (_spec_text(generals_spec) if generals_spec is not None else "none")
                    + ", adviser "
                    + (_spec_text(adviser_spec) if adviser_spec is not None else "none"))

        if local_generals:
            default_note = "local generals"
        elif local:
            default_note = "a local model"
        else:
            default_note = ""
        if local_adviser:
            default_note = (f"{default_note} and a local adviser" if default_note
                            else "a local adviser")
        default_note = f" (the default with {default_note})"
        _say(f"Run {run_dir.path.name}: {first.name} ({side(spec_a, generals_a, adviser_a)}) vs "
             f"{second.name} ({side(spec_b, generals_b, adviser_b)}), map {game_map.name!r} with "
             f"{len(game_map.regions)} regions, up to {args.turns} turns, "
             + ("fog of war" if settings.fog else "no fog")
             + ("" if settings.memory else ", no memory")
             + ("" if settings.economy else ", no economy")
             + (", no supply" if settings.economy and not settings.supply else "")
             + (", no tech" if settings.economy and not settings.tech else "")
             + (", no navy" if args.no_navy and can_navy else "")
             + (", no command" if args.no_command else "")
             + (", no collapse" if args.no_collapse else "")
             + (", no peace" if args.no_peace else "")
             + (", no designs" if args.no_designs else "")
             + (f", cost limit {_money(args.max_cost)}" if args.max_cost is not None else "")
             + (f", deadline {deadline:g}s a turn{default_note}"
                if (local or local_generals or local_adviser) and args.deadline is None
                else ""))
    return _play(run_dir, runs_dir, leaders, args.max_cost, args.quiet, generals, advisers)


def _cmd_resume(args: argparse.Namespace) -> int:
    _check_run_id(args.run_id)
    _check_max_cost(args.max_cost)
    runs_dir = Path(args.runs_dir)
    run_dir = RunDir(runs_dir / args.run_id)
    if not run_dir.manifest_path.is_file():
        raise CliError(f"no run '{args.run_id}' in {runs_dir}")
    if _is_battle(run_dir.manifest_path):
        raise CliError(f"run '{args.run_id}' is a battle; resume continues only war games")
    try:
        manifest = run_dir.read_manifest()
        settings = Settings.from_dict(manifest.get("settings"))
        run_dir.load_map().validate()
        latest = manifest.get("latest_turn")
        GameState.from_dict(run_dir.read_turn(latest).get("state"))
        catalog = run_dir.load_catalog()
        specs = {n["id"]: n["leader"] for n in manifest["nations"]}
        general_specs = {n["id"]: n["generals"] for n in manifest["nations"]
                         if "generals" in n}
        adviser_specs = {n["id"]: n["adviser"] for n in manifest["nations"]
                         if "adviser" in n}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CliError(f"run '{args.run_id}' cannot be read: {exc}") from None
    # Contracts 17.1: each nation with a staff needs its generals spec.
    staffed = settings.command_nations if settings.command else ()
    for nation_id in staffed:
        if nation_id not in general_specs:
            raise CliError(f"run '{args.run_id}' cannot be resumed: its settings give "
                           f"{nation_id} a staff, but its manifest has no generals spec "
                           f"for it")
    general_specs = {nation_id: general_specs[nation_id] for nation_id in staffed}
    # Contracts 17.17: each nation with an adviser seat needs its adviser spec.
    seated = settings.adviser_nations if settings.command else ()
    for nation_id in seated:
        if nation_id not in adviser_specs:
            raise CliError(f"run '{args.run_id}' cannot be resumed: its settings give "
                           f"{nation_id} an adviser seat, but its manifest has no adviser "
                           f"spec for it")
    adviser_specs = {nation_id: adviser_specs[nation_id] for nation_id in seated}

    if manifest.get("status") == "finished":
        _say(f"Run {args.run_id} is already finished.")
        _summary(run_dir, runs_dir, manifest, None)
        return 0
    # The run's own cost limit stays in force unless another is given.
    max_cost = args.max_cost
    kept = False
    if max_cost is None:
        stored = manifest.get("max_cost_usd")
        if (isinstance(stored, (int, float)) and not isinstance(stored, bool)
                and math.isfinite(stored) and stored >= 0):
            max_cost, kept = float(stored), True
    leaders = _make_leaders(specs, settings.seed)
    generals = _make_generals(general_specs, settings.seed, _general_count(catalog))
    advisers = _make_advisers(adviser_specs, settings.seed)
    if not args.quiet:
        limit = ""
        if max_cost is not None:
            limit = f", cost limit {_money(max_cost)}" + (" kept from before" if kept else "")
        fog = ", fog of war" if settings.fog else ", no fog"
        memory = "" if settings.memory else ", no memory"
        economy = "" if settings.economy else ", no economy"
        supply = ", no supply" if settings.economy and not settings.supply else ""
        _say(f"Resuming run {args.run_id} after turn {latest} "
             f"(up to {settings.max_turns} turns{fog}{memory}{economy}{supply}{limit})")
    return _play(run_dir, runs_dir, leaders, max_cost, args.quiet, generals, advisers)


def _is_battle(manifest_path: Path) -> bool:
    try:
        manifest = read_json(manifest_path)
    except (OSError, ValueError):
        return False        # read_manifest says what is wrong with it
    return isinstance(manifest, dict) and manifest.get("mode") == "battle"


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _round_line(data: dict, lost: set[str]) -> str:
    """One line for a battle's round: who can still fight, what was lost in it,
    who holds the hill. ``lost`` holds the machines already reported and is
    added to, so a wreck that burns out later is not lost twice."""
    from .battle.model import FIGHTING, SIDES, TICKS_PER_S
    state = data["state"]
    left = {side: sum(1 for m in state["machines"] + state.get("squads", []) + state.get("planes", [])
                      if m["side"] == side and m["status"] == FIGHTING) for side in SIDES}
    news: dict[str, str] = {}
    for event in data["events"]:
        if event["type"] == "status" and event["status"] != FIGHTING and event["unit"] not in lost:
            by = f" by {event['by']}" if event.get("by") else ""
            news[event["unit"]] = f"{event['unit']} {event['status']}{by}"
    lost.update(news)
    hill = state["hill"]
    answers = _answers(data["orders"])
    return " | ".join([
        f"round {data['round']:>2}  {_clock(state['tick'] / TICKS_PER_S):>4}",
        "fighting " + " ".join(f"{side} {left[side]}" for side in SIDES),
        "lost: " + (", ".join(news.values()) or "none"),
        "hill: " + (f"{hill['side']} for {hill['clock']:.0f}s" if hill["side"] else "nobody")]
        + ([answers] if answers else []))


def _built(force: dict) -> str:
    """"3 Hunter, 1 Hedge gun", or why the side plays the default force."""
    if force.get("tasks"):                          # a larger battle: it chose who leads its companies
        text, missed = " + ".join(task["commander"] for task in force["tasks"]), force["model"]["missed"]
        return f"{text} (no usable answer: {missed})" if missed else text
    names: dict[str, int] = {}
    for machine in sorted(force["machines"] + force.get("squads", []) + force.get("planes", []), key=lambda m: int(m["id"][1:])):
        name = "".join(char if char.isprintable() else "?" for char in machine["design"])
        names[name] = names.get(name, 0) + 1
    text = ", ".join(f"{count} {name}" for name, count in names.items())
    missed = force["model"]["missed"]
    return f"{text} (no usable answer: {missed})" if missed else text


def _answers(orders: dict) -> str:
    """What to say of the AI commanders' answers in a round's line."""
    parts, seconds = [], 0.0
    for side in sorted(orders):
        given = orders[side]
        if "model" not in given:
            continue
        seconds += given["model"]["latency_s"]
        if given["model"]["missed"]:
            parts.append(f"{side} gave no answer ({given['model']['missed']})")
        refused = {r["path"].split(".")[0] for r in given["rejections"] if not r["path"].endswith(".face")}
        if refused:
            parts.append(f"{side} {_count(len(refused), 'order')} refused in whole or part")
    return ", ".join([f"answers {seconds:.0f}s"] + parts) if any("model" in g for g in orders.values()) else ""


def _battle_outcome(manifest: dict) -> str:
    outcome, played = manifest["outcome"], manifest["latest_turn"]
    if outcome is None:
        return f"{manifest['status']} after round {played}, no result"
    names = {n["id"]: f"{n['name']} ({n['id']})" for n in manifest["nations"]}
    when = f"in round {outcome['turn']} ({_clock(outcome['t'])})"
    winner, kind = outcome["winner"], outcome["type"]
    if winner is None:
        why = {"destroyed": "neither side has a machine left that can fight",
               "stalemate": "nothing left could move or hit, and the sides were about even",
               "stranded": "no machine on either side could drive any more, and the sides were about even",
               "time": "time ran out with the sides about even"}.get(kind, kind)
        return f"draw {when}: {why}"
    why = {"destroyed": "the enemy has no machine left that can fight",
           "hill": "it held the hill alone",
           "stalemate": "nothing left could move or hit, and it had more left",
           "stranded": "no machine on either side could drive any more, and it had more left",
           "time": "time ran out and it had more left"}.get(kind, kind)
    return f"{names[winner]} won {when}: {why}"


def _cmd_battle(args: argparse.Namespace) -> int:
    from .battle import runner as battles
    specs = {"a": parse_leader_spec(args.a), "b": parse_leader_spec(args.b)}
    if args.run_id is not None:
        _check_run_id(args.run_id)
    if args.deadline is not None and not 0 < args.deadline < math.inf:
        raise CliError("--deadline must be above 0 seconds")
    _check_max_cost(args.max_cost)
    runs_dir = Path(args.runs_dir)
    if args.run_id is not None:
        run_id = args.run_id
    else:
        run_id = next(name for name in _default_run_ids(args.seed, specs["a"], specs["b"], "battle-")
                      if not (runs_dir / name).exists())
    try:
        commanders = battles.make_commanders(specs, args.deadline, args.field, args.companies)
        run_dir = battles.create_battle(runs_dir, run_id, args.seed, specs, commanders, args.rounds,
                                        args.round_seconds, args.deadline, args.max_cost, not args.no_works, args.planes, args.field,
                                        args.companies, args.teams)
    except FileExistsError:
        raise CliError(f"run '{run_id}' already exists in {runs_dir}; "
                       f"choose another --run-id") from None
    except ImportError as exc:
        raise CliError(f"cannot load a commander: {exc}") from None
    except ValueError as exc:
        raise CliError(f"cannot start the battle: {exc}") from None
    except OSError as exc:
        raise CliError(f"cannot create the run in {runs_dir}: {exc.strerror or exc}") from None

    manifest = read_json(run_dir / "run.json")
    forces = read_json(run_dir / "forces.json")
    sides = []
    for nation in manifest["nations"]:
        built = forces[nation["id"]]
        units = _count(len(built["machines"]), "machine")
        if built.get("squads"):
            units += f", {_count(len(built['squads']), 'squad')}"
        if built.get("planes"):
            units += f", {_count(len(built['planes']), 'plane')}"
        sides.append(f"{nation['name']} ({_spec_text(nation['leader'])}, {units})")
    _say(f"Battle {run_id}: {' vs '.join(sides)} at {read_json(run_dir / 'arena.json')['name']}, "
         f"up to {_count(manifest['settings']['max_turns'], 'round')} "
         f"of {manifest['settings']['round_s']} s")
    for nation in manifest["nations"]:
        built = forces[nation["id"]].get("model")
        if built is not None:
            _say(f"{nation['name']} {'chose' if forces[nation['id']].get('tasks') else 'built'} {_built(forces[nation['id']])} "
                 f"({_count(built['calls'], 'call')}, {built['latency_s']:.0f}s)")

    lost: set[str] = set()
    started = time.monotonic()
    interrupted = False
    try:
        manifest = battles.play_battle(run_dir, commanders,
                                       on_round=lambda data: _say(_round_line(data, lost)))
    except KeyboardInterrupt:
        interrupted = True
        _complain("")
        _complain("Interrupted: the run is marked aborted.")
        manifest = read_json(run_dir / "run.json")
    _say("")
    _say(f"Outcome: {_battle_outcome(manifest)}")
    left = (manifest["outcome"] or {}).get("left")
    if left:
        _say("Left fighting, by cost: " + ", ".join(f"{side} {left[side]}" for side in sorted(left)))
    _say(f"Rounds played: {manifest['latest_turn']} ({time.monotonic() - started:.1f}s)")
    if manifest.get("cost_usd"):
        _say(f"Cost: {_money(manifest['cost_usd'])}")
    _say(f"Run: {run_dir}")
    return 130 if interrupted else 0


def _cmd_mapgen(args: argparse.Namespace) -> int:
    from .mapgen import generate_map
    try:
        game_map = generate_map(args.seed, args.regions, geography=not args.flat,
                                economy=not args.no_economy, navy=not args.flat)
    except ValueError as exc:
        raise CliError(f"cannot generate a map: {exc}") from None
    out = Path(args.out)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(out, game_map.to_dict())
    except OSError as exc:
        raise CliError(f"cannot write {out}: {exc.strerror or exc}") from None
    _say(f"Wrote map {game_map.name!r} ({len(game_map.regions)} regions) to {out}")
    return 0


def _cmd_view(args: argparse.Namespace) -> int:
    from .server import serve
    try:
        serve(Path(args.runs_dir), args.port)
    except OSError as exc:
        raise CliError(f"cannot serve on port {args.port}: {exc.strerror or exc}") from None
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=_PROG, description="Frontlines: a turn-based war run by AI leaders.")
    commands = parser.add_subparsers(dest="command", metavar="<command>", required=True)

    run = commands.add_parser(
        "run", help="play a new game",
        description="Play a new game. Fog of war, memory (documents each nation keeps "
                    "across turns, used by AI leaders through tools), the economy "
                    "(men, buildings, rail, oil and steel) and supply lines (regions cut "
                    "off from their capital) are on unless --no-fog, --no-memory, "
                    "--no-economy or --no-supply is given; --no-economy turns supply off "
                    "too. Generals (command) and each side's standing adviser are on "
                    "unless --no-command is given. A "
                    "generated map has coasts, rivers, peaks and lakes unless "
                    "--flat is given.")
    run.add_argument("--seed", type=int, required=True, help="seed for the map and the battles")
    run.add_argument("--a", required=True, metavar="SPEC",
                     help="leader of the map's first nation: scripted:<strategy> "
                          "(aggressor, balanced, turtle), claude:<model id>, "
                          "claude:<model id>@<effort> (low, medium, high, xhigh, max), "
                          "claude-code:<model>[@<effort>] (your Claude plan, no API key; "
                          "needs --no-memory), "
                          "ollama:<model> or ollama:<model>@<think> (off, on, low, medium, "
                          "high, max), e.g. ollama:qwen3.5:9b")
    run.add_argument("--b", required=True, metavar="SPEC",
                     help="leader of the map's second nation")
    run.add_argument("--turns", type=int, default=60, help="last turn of the game (default 60)")
    run.add_argument("--regions", type=int, default=30,
                     help="regions on a generated map (default 30)")
    run.add_argument("--map", metavar="FILE",
                     help="play on this map file instead (--regions and --flat are not used)")
    run.add_argument("--flat", action="store_true",
                     help="generate a plain land map with no coasts, rivers, peaks or lakes "
                          "(the maps of phases 1 to 3)")
    run.add_argument("--run-id", metavar="NAME", help="name of the run directory")
    run.add_argument("--runs-dir", default="runs", metavar="DIR",
                     help="where runs are kept (default runs)")
    run.add_argument("--deadline", type=float, default=None, metavar="SECONDS",
                     help="time each leader, general and adviser has per turn (default "
                          "120, 300 when a leader is an ollama model, or 420 when some "
                          "side's generals are; 60 more when some side's adviser is)")
    run.add_argument("--unit-cap", type=int, default=40, help="most units per nation (default 40)")
    run.add_argument("--max-cost", type=float, metavar="USD",
                     help="stop the run once its total cost is above this "
                          "(kept with the run and used again by resume)")
    run.add_argument("--no-fog", action="store_true",
                     help="play without fog of war: both sides see everything (phase 1 rules)")
    run.add_argument("--no-memory", action="store_true",
                     help="play without memory: no documents kept across turns, and AI "
                          "leaders make one call a turn (phase 2 rules)")
    run.add_argument("--no-economy", action="store_true",
                     help="play without the economy: no men, buildings or rail, and the "
                          "unit cap applies (phase 3 rules)")
    run.add_argument("--no-supply", action="store_true",
                     help="play the economy without supply lines and encirclement "
                          "(stage B rules)")
    run.add_argument("--no-tech", action="store_true",
                     help="play the economy without research and the new unit types "
                          "(phase 4 rules)")
    run.add_argument("--no-navy", action="store_true",
                     help="play without the navy: no ports, ships, landings or supply by "
                          "sea (phase 5 rules)")
    run.add_argument("--navy", action="store_true", help=argparse.SUPPRESS)
    run.add_argument("--no-command", action="store_true",
                     help="play without generals: the leader orders every unit itself "
                          "(the naval step's rules)")
    run.add_argument("--no-collapse", action="store_true",
                     help="play without collapse: a nation held to few regions for "
                          "several turns does not lose (phase 6 rules)")
    run.add_argument("--no-peace", action="store_true",
                     help="play without offers of peace and surrender (phase 6 rules)")
    run.add_argument("--no-designs", action="store_true",
                     help="play without leader-designed unit types (phase 7 stage A "
                          "rules); designs need the economy and tech")
    run.add_argument("--a-generals", default=None, metavar="SPEC",
                     help="who plays the first nation's generals: a leader spec as for "
                          "--a, or none for no staff (default: the same spec as --a)")
    run.add_argument("--b-generals", default=None, metavar="SPEC",
                     help="who plays the second nation's generals (default: the same spec "
                          "as --b)")
    run.add_argument("--a-adviser", default=None, metavar="SPEC",
                     help="who plays the first nation's standing adviser: a leader spec as "
                          "for --a, or none for no adviser (default: the same spec as --a "
                          "when that side has generals)")
    run.add_argument("--b-adviser", default=None, metavar="SPEC",
                     help="who plays the second nation's adviser (default: the same spec "
                          "as --b when that side has generals)")
    run.add_argument("--command-cost", choices=COMMAND_COSTS, default="claude",
                     help="whose generals and advisers cost upkeep each turn: those played "
                          "by Claude models (default), all, or none")
    run.add_argument("--start-date", default="1918-01", metavar="YYYY-MM",
                     help="the game's first month (default 1918-01); research prices "
                          "depend on the year")
    run.add_argument("--months-per-turn", type=int, default=1, metavar="N",
                     help="months one turn lasts (default 1)")
    run.add_argument("--quiet", action="store_true", help="do not print a line per turn")
    run.set_defaults(handler=_cmd_run)

    resume = commands.add_parser(
        "resume", help="continue a part-played or aborted game",
        description="Continue a part-played or aborted game with the settings it was "
                    "started with (fog, memory, economy, supply, command, leaders, "
                    "generals and advisers).")
    resume.add_argument("run_id", metavar="RUN_ID")
    resume.add_argument("--runs-dir", default="runs", metavar="DIR")
    resume.add_argument("--max-cost", type=float, metavar="USD",
                        help="a new cost limit (default: the one the run already has)")
    resume.add_argument("--quiet", action="store_true")
    resume.set_defaults(handler=_cmd_resume)

    mapgen = commands.add_parser(
        "mapgen", help="write a generated map to a file",
        description="Write a generated map to a file. The map has coasts, rivers, peaks "
                    "and lakes unless --flat is given, and each region's men unless "
                    "--no-economy is given.")
    mapgen.add_argument("--seed", type=int, required=True)
    mapgen.add_argument("--regions", type=int, default=30)
    mapgen.add_argument("--out", required=True, metavar="FILE")
    mapgen.add_argument("--flat", action="store_true",
                        help="a plain land map with no coasts, rivers, peaks or lakes")
    mapgen.add_argument("--no-economy", action="store_true",
                        help="a map without each region's men (the maps of phases 1 to 3)")
    mapgen.set_defaults(handler=_cmd_mapgen)

    view = commands.add_parser("view", help="serve the browser viewer on 127.0.0.1")
    view.add_argument("--port", type=int, default=8765)
    view.add_argument("--runs-dir", default="runs", metavar="DIR")
    view.set_defaults(handler=_cmd_view)

    battle = commands.add_parser(
        "battle", help="play a battle of a few built machines",
        description="Play a battle: each commander builds a few machines from parts, then "
                    "gives orders every 30 seconds (see --round-seconds) while the physics plays out.")
    battle.add_argument("--seed", type=int, required=True,
                        help="seed for the battlefield and the shooting")
    battle.add_argument("--a", required=True, metavar="SPEC",
                        help="commander of the west side: scripted:hunter, scripted:ambusher, "
                             "scripted:steady, scripted:raider, scripted:combined, "
                             "ollama:<model>[@<think>], claude:<model id>[@<effort>] or "
                             "claude-code:<model>[@<effort>] (your Claude plan, no API key), as for run")
    battle.add_argument("--b", required=True, metavar="SPEC", help="commander of the east side")
    battle.add_argument("--rounds", type=int, default=None,
                        help="end the battle after this many rounds (default: 8 minutes' worth, "
                             "16 rounds of 30 seconds)")
    battle.add_argument("--round-seconds", type=int, default=None, metavar="N",
                        help="seconds between orders, 5 to 60 (default 30); shorter rounds mean "
                             "more orders in the same 8 minutes")
    battle.add_argument("--deadline", type=float, default=None, metavar="SECONDS",
                        help="time for one call to a model (default 120, or 300 with an ollama model); "
                             "a commander that is late keeps its old orders")
    battle.add_argument("--max-cost", type=float, metavar="USD",
                        help="ask Claude no more once the battle has cost this much; its machines keep "
                             "their last orders")
    battle.add_argument("--no-works", action="store_true",
                        help="a battlefield without trenches, bunkers, sandbags, wire and tank obstacles")
    battle.add_argument("--field", choices=["land", "coast"], default="land",
                        help="coast: a battlefield by the sea, with gunboats and torpedo boats; each scripted commander "
                             "brings one, and scripted:marine lands men from boats beside the hill; models can "
                             "buy a gunboat or a torpedo boat (default: land)")
    battle.add_argument("--planes", action="store_true",
                        help="offer planes and anti-aircraft guns; hunter brings two planes, raider one, "
                             "ambusher and combined a gun; AI commanders choose for themselves")
    battle.add_argument("--teams", action="store_true",
                        help="mortar and machine gun teams; of the scripted commanders hunter, ambusher, steady and combined bring some, with --planes or on a coast only ambusher")
    battle.add_argument("--companies", type=int, default=1, metavar="N",
                        help="a larger battle: 2 to 4 companies a side, each with the points and units of a whole side "
                             "otherwise; scripted commanders lead one each, as in "
                             "scripted:hunter+steady+raider, a model leads them all (default 1)")
    battle.add_argument("--run-id", metavar="NAME", help="name of the run directory")
    battle.add_argument("--runs-dir", default="runs", metavar="DIR",
                        help="where runs are kept (default runs)")
    battle.set_defaults(handler=_cmd_battle)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:      # argparse has already printed its message
        if exc.code is None:
            return 0
        return exc.code if isinstance(exc.code, int) else 2
    try:
        return args.handler(args)
    except CliError as exc:
        _complain(f"error: {exc}")
        return 1
    except KeyboardInterrupt:
        _complain("Interrupted.")
        return 130
