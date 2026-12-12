"""Phase 7 stage A's playtest tooling (contracts 18.13, A7): the projection of
collapse and peace onto a trajectory (``tools/endings/ends.py``), the
trajectory writer (``tools/endings/traj.py``), the ``end`` metrics and the
outcome tables (``tools/command/metrics.py``, ``tools/command/table.py``,
``tools/naval/table.py``) and the ENDINGS measures of ``play.py --tokens``
(``tools/command/common.py``). The tools are loaded by path: nothing in the
game imports them."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from frontlines.briefing import build_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.local import CHARS_PER_TOKEN
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.setup import initial_state

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ends = load("endings_ends", TOOLS / "endings" / "ends.py")
traj = load("endings_traj", TOOLS / "endings" / "traj.py")
# The command tools import ``common`` by name, as they do in a scratch folder.
sys.path.insert(0, str(TOOLS / "command"))
common = load("common", TOOLS / "command" / "common.py")
metrics = load("command_metrics", TOOLS / "command" / "metrics.py")
table = load("command_table", TOOLS / "command" / "table.py")
naval_table = common.naval("table")


# -- ends.project on hand-built trajectories ------------------------------------------------------

def game(strats, regions, captures=None, outcome=None, total=30):
    """A normalized game: ``regions`` one [A, B] a played turn; ``captures``
    default to one a turn (never quiet); ``outcome`` defaults to the era's end
    on the last turn."""
    t = len(regions)
    return {"key": (1, *strats), "sides": ["ardenia", "valmark"], "strats": list(strats),
            "regions": [list(r) for r in regions],
            "captures": list(captures) if captures is not None else [1] * t, "total": total,
            "outcome": outcome or {"type": "era_end", "winner": None, "by": None, "turn": t}}


def test_collapse_limit_rounds_as_18_14_10():
    assert ends.collapse_limit(30, 0.1) == 3
    assert ends.collapse_limit(10, 0.3) == 3           # not 2 (float error)
    assert ends.collapse_limit(7, 0.1) == 1 and ends.collapse_limit(1, 0.1) == 1


def test_collapse_after_three_turns_at_the_limit():
    g = game(("aggressor", "aggressor"), [[15, 15], [3, 27], [2, 28], [3, 27], [2, 28], [2, 28]])
    assert ends.project(g, peace=False) == {"type": "collapse", "winner": "valmark", "by": "ardenia", "turn": 4}


def test_a_clock_resets_above_the_limit():
    g = game(("aggressor", "aggressor"), [[3, 27], [3, 27], [4, 26], [3, 27], [3, 27], [3, 27], [9, 21]])
    assert ends.project(g, peace=False)["turn"] == 6
    g = game(("aggressor", "aggressor"), [[3, 27], [3, 27], [4, 26], [3, 27], [3, 27], [9, 21]])
    assert ends.project(g, peace=False)["type"] == "era_end"


def test_a_capital_falling_beats_a_collapse_the_same_turn():
    cap = {"type": "capital_capture", "winner": "valmark", "by": None, "turn": 3}
    g = game(("aggressor", "aggressor"), [[3, 27], [2, 28], [1, 29]], outcome=cap)
    assert ends.project(g) == cap


def test_without_collapse_or_peace_the_game_is_as_played():
    g = game(("balanced", "aggressor"), [[3, 27]] * 60)
    assert ends.project(g, collapse=False, peace=False)["type"] == "era_end"


def test_balanced_surrenders_the_turn_after_its_clock_starts():
    # Clock 1 after turn 2: balanced offers in turn 3, the enemy accepts in turn 4.
    g = game(("balanced", "aggressor"), [[5, 25], [3, 27], [3, 27], [3, 27], [3, 27]])
    assert ends.project(g) == {"type": "surrender", "winner": "valmark", "by": "ardenia", "turn": 4}
    # Without collapse in play, balanced never surrenders.
    assert ends.project(g, collapse=False)["type"] == "era_end"
    # Turtle and aggressor never surrender: the clock runs out.
    g["strats"] = ["turtle", "aggressor"]
    assert ends.project(g)["type"] == "collapse"


def test_two_turtles_make_peace_after_ten_quiet_turns():
    # No capture from turn 1: the quiet count is 10 after turn 10, so both offer in turn 11.
    g = game(("turtle", "turtle"), [[15, 15]] * 30, captures=[0] * 30)
    assert ends.project(g) == {"type": "peace", "winner": None, "by": None, "turn": 11}
    assert ends.project(g, peace=False)["type"] == "era_end"


def test_not_before_the_earliest_turn():
    g = game(("turtle", "balanced"), [[15, 15]] * 30, captures=[0] * 30)
    assert ends.project(g, rules={"earliest": 20})["turn"] == 20


def test_the_aggressor_accepts_a_standing_peace_while_it_still_holds():
    g = game(("aggressor", "turtle"), [[15, 15]] * 30, captures=[0] * 30)
    assert ends.project(g) == {"type": "peace", "winner": None, "by": "valmark", "turn": 12}
    # A capture in turn 11 resets the count: the offer lapses, and peace comes later.
    caps = [0] * 30
    caps[10] = 1
    g = game(("aggressor", "turtle"), [[15, 15]] * 30, captures=caps)
    assert ends.project(g)["turn"] == 23


def test_two_aggressors_never_make_peace():
    g = game(("aggressor", "aggressor"), [[15, 15]] * 60, captures=[0] * 60)
    assert ends.project(g)["type"] == "era_end"


def test_peace_needs_ten_regions_each():
    g = game(("turtle", "turtle"), [[9, 21]] * 40, captures=[0] * 40)
    assert ends.project(g)["type"] == "era_end"


def test_a_game_ended_by_a_rule_not_in_play_is_marked():
    g = game(("balanced", "aggressor"), [[3, 27]] * 4,
             outcome={"type": "surrender", "winner": "valmark", "by": "ardenia", "turn": 4})
    assert ends.project(g, collapse=False, peace=False)["type"] == "unreached surrender"


def test_normalize_reads_both_kinds_of_line():
    t = {"seed": 7, "a": "turtle", "b": "balanced", "n": ["x", "y"], "total_regions": 30,
         "outcome": {"type": "era_end", "winner": None, "turn": 2},
         "rows": [{"x": {"reg": 15, "took": 0}, "y": {"reg": 15, "took": 1}},
                  {"x": {"reg": 14, "took": 0}, "y": {"reg": 16, "took": 0}, "quiet": 1}]}
    g = ends.normalize(t)
    assert g["regions"] == [[15, 15], [14, 16]] and g["captures"] == [1, 0]
    assert g["outcome"] == {"type": "era_end", "winner": None, "by": None, "turn": 2}
    p = {"seed": 7, "a": "turtle", "b": "balanced", "sides": ["x", "y"], "regions": 30, "type": "peace",
         "winner": None, "by": "x", "turns": 2, "end": {"regions": [[15, 15], [14, 16]], "captures": [1, 0]}}
    assert ends.normalize(p)["outcome"] == {"type": "peace", "winner": None, "by": "x", "turn": 2}
    assert ends.normalize({"error": "x"}) is None
    assert ends.normalize({"seed": 1, "a": "a", "b": "b", "type": "era_end"}) is None   # before phase 7


def test_table_and_differences():
    outs = [{"type": "collapse", "winner": "a", "by": "b", "turn": 9},
            {"type": "peace", "winner": None, "by": None, "turn": 11},
            {"type": "era_end", "winner": None, "by": None, "turn": 60}]
    r = ends.table(outs)
    assert (r["collapse"], r["peace"], r["era_end"], r["decided"]) == (1, 1, 1, 1)
    assert r["turns played"] == 80 and r["median end, all games"] == 11 and r["median end, decided"] == 9
    played = [{"key": (1, "a", "b"), "outcome": dict(outs[0])}, {"key": (2, "a", "b"), "outcome": dict(outs[1])}]
    diff, missing = ends.differences([((1, "a", "b"), outs[0]), ((2, "a", "b"), {**outs[1], "turn": 12}),
                                      ((3, "a", "b"), outs[2])], played)
    assert [d[0] for d in diff] == [(2, "a", "b")] and missing == [(3, "a", "b")]


# -- the trajectory writer and the projection against the engine ---------------------------------

PAIRS = (("balanced", "aggressor"), ("turtle", "turtle"), ("aggressor", "balanced"))


@pytest.fixture(scope="module")
def played():
    """Seed 42's games of PAIRS, as phase 6 plays them and with both endings on."""
    root = str(TOOLS.parent)
    return {on: [traj.play((42, a, b, 60, on, on, root)) for a, b in PAIRS] for on in (False, True)}


def test_the_projection_matches_the_engine(played):
    """Fixed point 7 in small: phase 6's trajectories worked out under both
    rules give the games the engine plays with both on (a surrender, a peace
    and a collapse on seed 42)."""
    off = [ends.normalize(x) for x in played[False]]
    on = [ends.normalize(x) for x in played[True]]
    assert all(g["outcome"]["type"] in ("era_end", "capital_capture") for g in off)
    projected = [ends.project(g) for g in off]
    assert [p["type"] for p in projected] == ["surrender", "peace", "collapse"]
    assert projected == [g["outcome"] for g in on]
    diff, missing = ends.differences([(g["key"], p) for g, p in zip(off, projected)], on)
    assert diff == [] and missing == []


def test_traj_rows(played):
    """A row a played turn; an ending changes nothing before its turn; the
    clocks, offers and quiet count appear only with the features on."""
    for off, on in zip(played[False], played[True]):
        rows_on = [{n: {k: v for k, v in r[n].items() if k not in ("clock", "offer")} for n in off["n"]}
                   for r in on["rows"]]
        assert len(on["rows"]) == on["outcome"]["turn"] and len(off["rows"]) == off["outcome"]["turn"]
        assert rows_on[:-1] == off["rows"][:len(rows_on) - 1]
        assert all("clock" not in r[n] for r in off["rows"] for n in off["n"])
        assert all("quiet" in r and all("clock" in r[n] for n in on["n"]) for r in on["rows"])
    surrender = played[True][0]
    offers = [r[n].get("offer") for r in surrender["rows"] for n in surrender["n"]]
    assert "surrender" in offers


# -- the metrics and the tables -------------------------------------------------------------------

def turn_file(turn, owners, events=(), collapse=None, quiet=None):
    state = {"regions": {f"r{i}": {"owner": o} for i, o in enumerate(owners)}}
    if collapse is not None:
        state["collapse"] = collapse
    if quiet is not None:
        state["quiet_turns"] = quiet
    return {"turn": turn, "state": state, "record": {"events": list(events)}}


def test_end_metrics():
    gm = SimpleNamespace(nations=[SimpleNamespace(id="a"), SimpleNamespace(id="b")])
    specs = {"a": "balanced", "b": "aggressor"}
    turns = [turn_file(0, "aabb", collapse={"a": 0, "b": 0}, quiet=0),
             turn_file(1, "abbb", [{"type": "capture", "region": "r1", "to_owner": "b"},
                                   {"type": "collapse_clock", "nation": "a", "regions": 1, "turns": 1}],
                       collapse={"a": 1, "b": 0}, quiet=0),
             turn_file(2, "abbb", [{"type": "peace_offered", "nation": "a", "kind": "surrender"},
                                   {"type": "collapse_clock", "nation": "a", "regions": 1, "turns": 2}],
                       collapse={"a": 2, "b": 0}, quiet=1),
             turn_file(3, "abbb", [{"type": "peace_agreed", "kind": "surrender", "by": "a"}],
                       collapse={"a": 2, "b": 0}, quiet=1)]
    e = metrics.endings(gm, turns, specs)
    assert e["collapse"] and e["peace"]
    assert e["offered"]["surrender"] == {"aggressor": 0, "balanced": 1, "turtle": 0}
    assert e["first_offer"] == {"peace": None, "surrender": 2} and e["agreed"] == "surrender"
    assert e["clock_turns"]["balanced"] == 2 and e["clock_first"] == 1 and e["clock_max"] == 2
    assert e["clocks_at_end"] == {"a": 2, "b": 0} and e["quiet_max"] == 1
    assert e["regions"] == [[1, 3], [1, 3], [1, 3]] and e["captures"] == [1, 0, 0]
    off = metrics.endings(gm, [turn_file(0, "aabb"), turn_file(1, "aabb")], specs)
    assert not off["collapse"] and not off["peace"] and off["clocks_at_end"] == {} and off["quiet_at_end"] == 0


def line(type_, turns, a="balanced", b="aggressor", winner=None, by=None, end=True):
    m = {"type": type_, "turns": turns, "a": a, "b": b, "winner": winner, "by": by,
         "win_strat": {"x": a, "y": b}.get(winner), "by_strat": {"x": a, "y": b}.get(by)}
    if end:
        m["end"] = {"collapse": True, "peace": True, "offered": {k: {s: 0 for s in table.STR} for k in ("peace", "surrender")},
                    "first_offer": {"peace": None, "surrender": None}, "lapsed": {"peace": 0, "surrender": 0},
                    "agreed": None, "clock_turns": {s: 0 for s in table.STR}, "clock_first": None, "clock_max": 0,
                    "clock_resets": 0, "clocks_at_end": {}, "quiet_max": 0, "quiet_at_end": 0}
    return m


def test_outcome_rows_count_every_type():
    G = [line("collapse", 9, winner="y", by="x"), line("surrender", 12, winner="y", by="x"),
         line("peace", 11), line("capital_capture", 20, winner="y"), line("era_end", 60),
         line("mutual_collapse", 30)]
    assert naval_table.outcomes(G) == {"capital_capture": 1, "collapse": 1, "surrender": 1, "peace": 1,
                                       "mutual_capture": 0, "mutual_collapse": 1, "era_end": 1}
    assert naval_table.outcome_line(G) == "1/1/1/1/0/1/1"
    r = table.ending_rows(G)
    assert r["END collapse: games, first / median turn"] == "1, 9 / 9"
    assert r["  surrender: by aggr/bal/turtle"] == "0/1/0"
    assert r["  peace taken from aggr/bal/turtle / both"] == "0/0/0 / 1"
    # An arm without either feature (or a line from before phase 7) has no END rows.
    assert table.ending_rows([line("era_end", 60, end=False)]) == {}
    old = [line("capital_capture", 20, winner="y", end=False), line("era_end", 60, end=False)]
    for m in old:
        del m["by"], m["by_strat"]
    assert naval_table.outcome_line(old) == "1/0/0/0/0/0/1"


# -- play.py --tokens' ENDINGS measures -----------------------------------------------------------

def test_endings_measures_on_a_briefing():
    seed = 42
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    catalog = load_default_catalog()
    st = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True, navy=True,
                  collapse=True, peace=True)
    a, b = sorted(n.id for n in gm.nations)
    state = initial_state(gm, catalog, st)
    state.turn = 12
    state.quiet_turns = 11
    state.peace_offers = {b: "peace"}
    record = {"events": [{"type": "peace_lapsed", "nation": a, "kind": "surrender"}]}
    beliefs = update_beliefs(None, state, gm, catalog.for_settings(st), st, [])
    text = build_briefing(state, gm, catalog, st, a, record, beliefs=beliefs).situation_text()
    lines = text.split("\n")
    start = lines.index("ENDINGS")
    block = "\n".join(lines[start:lines.index("", start) + 1]) + "\n"
    assert common.endings_chars(text) == len(block) and block.count("\n- ") == 2
    assert math.ceil(common.endings_chars(text) / CHARS_PER_TOKEN) < 100
    assert common.lapse_lines(text) == 1
    state.peace_offers, state.quiet_turns = {}, 0
    quiet = build_briefing(state, gm, catalog, st, a, None, beliefs=beliefs).situation_text()
    assert common.endings_chars(quiet) == 0 and common.lapse_lines(quiet) == 0
