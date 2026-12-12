"""Scripted leaders with collapse and peace (docs/contracts.md 18.10, 18.12):
each rule of the ``peace`` value on a hand-built situation, their order of
priority, each strategy, collapse off, peace off, the key's place in the
orders, and on real games: resume with an offer standing and a clock running
(fixed point 4), 0 rejected orders (5) and the plan's set (7).
"""

from __future__ import annotations

import itertools
import json
from collections import Counter

import pytest

from frontlines import cli
from frontlines.cli import main
from frontlines.leaders.scripted import (
    SCRIPTED_PEACE_QUIET, SCRIPTED_PEACE_REGIONS, ScriptedLeader, _Planner)
from frontlines.storage import RunDir

ME, EN = "ardenia", "valmark"
STRATEGIES = ("aggressor", "balanced", "turtle")


class Brief:
    def __init__(self, static, situation, turn):
        self.static, self.situation, self.turn = static, situation, turn


def peace_for(strategy, *, quiet=0, mine=12, theirs=12, clock=0, offers=None,
              turn=12, earliest=10, collapse=True, peace=True):
    """``_Planner._peace`` on a hand-built briefing."""
    static = {"nation": {"id": ME}, "enemy": {"id": EN}}
    if collapse:
        static["collapse"] = {"limit": 3, "turns": 3}
    if peace:
        static["peace"] = {"earliest_turn": earliest}
    endings = {"clocks": {ME: clock, EN: 0}, "quiet_turns": quiet, "offers": offers or {}}
    sit = {"nations": {ME: {"regions": mine}, EN: {"regions": theirs}}, "endings": endings}
    planner = object.__new__(_Planner)
    planner.b = Brief(static, sit, turn)
    planner.strategy, planner.me, planner.enemy = strategy, ME, EN
    return planner._peace()


def test_the_constants():
    assert SCRIPTED_PEACE_QUIET == 10 and SCRIPTED_PEACE_REGIONS == 10


# -- the five rules ---------------------------------------------------------

@pytest.mark.parametrize("strategy", STRATEGIES)
def test_rule_1_an_enemy_surrender_is_always_accepted(strategy):
    # even with nothing quiet, small nations and the enemy not yet allowed to offer
    assert peace_for(strategy, offers={EN: "surrender"}, mine=3, theirs=3, turn=2) == "accept"


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_rule_2_an_enemy_peace_is_accepted_only_when_the_condition_holds(strategy):
    assert peace_for(strategy, quiet=10, offers={EN: "peace"}) == "accept"
    assert peace_for(strategy, quiet=9, offers={EN: "peace"}) != "accept"
    assert peace_for(strategy, quiet=10, mine=9, offers={EN: "peace"}) != "accept"
    assert peace_for(strategy, quiet=10, theirs=9, offers={EN: "peace"}) != "accept"
    # the condition, not the earliest turn, is what accepting asks
    assert peace_for(strategy, quiet=10, offers={EN: "peace"}, turn=3) == "accept"


def test_rule_3_balanced_surrenders_with_its_clock_running_and_collapse_in_play():
    assert peace_for("balanced", clock=1) == "offer_surrender"
    assert peace_for("balanced", clock=2, mine=2, theirs=20) == "offer_surrender"
    assert peace_for("balanced", clock=0) == "none"
    assert peace_for("balanced", clock=1, collapse=False) == "none"
    assert peace_for("turtle", clock=1) == "none"
    assert peace_for("aggressor", clock=1) == "none"


def test_the_enemys_clock_is_not_its_own():
    static = {"nation": {"id": ME}, "enemy": {"id": EN}, "collapse": {}, "peace": {"earliest_turn": 10}}
    sit = {"nations": {ME: {"regions": 5}, EN: {"regions": 2}},
           "endings": {"clocks": {ME: 0, EN: 2}, "quiet_turns": 0, "offers": {}}}
    planner = object.__new__(_Planner)
    planner.b, planner.strategy, planner.me, planner.enemy = Brief(static, sit, 12), "balanced", ME, EN
    assert planner._peace() == "none"


@pytest.mark.parametrize("strategy, expected", [("aggressor", "none"), ("balanced", "offer_peace"),
                                                 ("turtle", "offer_peace")])
def test_rule_4_balanced_and_turtle_offer_peace_when_the_condition_holds(strategy, expected):
    assert peace_for(strategy, quiet=10) == expected
    assert peace_for(strategy, quiet=40, mine=10, theirs=20) == expected


@pytest.mark.parametrize("strategy", ("balanced", "turtle"))
def test_rule_4_needs_the_condition_and_the_earliest_turn(strategy):
    assert peace_for(strategy, quiet=9) == "none"
    assert peace_for(strategy, quiet=10, mine=9) == "none"
    assert peace_for(strategy, quiet=10, theirs=9) == "none"
    assert peace_for(strategy, quiet=10, turn=9, earliest=10) == "none"
    assert peace_for(strategy, quiet=10, turn=10, earliest=10) == "offer_peace"
    assert peace_for(strategy, quiet=10, turn=7, earliest=7) == "offer_peace"


def test_rule_5_otherwise_none():
    for strategy in STRATEGIES:
        assert peace_for(strategy) == "none"


def test_the_aggressor_never_offers():
    for kwargs in ({"quiet": 50}, {"clock": 2}, {"quiet": 50, "clock": 2, "mine": 2}):
        assert peace_for("aggressor", **kwargs) == "none"


# -- the order of priority --------------------------------------------------

def test_rule_1_comes_before_rule_2_and_before_a_surrender():
    both = {EN: "surrender"}
    assert peace_for("balanced", clock=1, quiet=20, offers=both) == "accept"
    # an enemy peace and a surrender cannot stand together (one offer a nation), but the
    # surrender is looked for first in any case
    assert peace_for("turtle", quiet=20, offers={EN: "surrender"}) == "accept"


def test_rule_2_comes_before_rule_3_and_rule_4():
    assert peace_for("balanced", clock=1, quiet=10, offers={EN: "peace"}) == "accept"
    assert peace_for("balanced", quiet=10, offers={EN: "peace"}) == "accept"


def test_rule_3_comes_before_rule_4():
    assert peace_for("balanced", clock=1, quiet=30) == "offer_surrender"


def test_an_enemy_peace_that_is_not_taken_falls_through_to_the_later_rules():
    # the condition fails, so rule 2 is out; balanced with a running clock surrenders
    assert peace_for("balanced", clock=1, quiet=3, offers={EN: "peace"}) == "offer_surrender"
    assert peace_for("turtle", quiet=3, offers={EN: "peace"}) == "none"


def test_an_own_standing_offer_changes_nothing():
    assert peace_for("turtle", quiet=12, offers={ME: "peace"}) == "offer_peace"


# -- features off -----------------------------------------------------------

def test_collapse_off_balanced_never_surrenders_but_still_offers_peace():
    assert peace_for("balanced", collapse=False, clock=2) == "none"
    assert peace_for("balanced", collapse=False, quiet=12) == "offer_peace"
    assert peace_for("balanced", collapse=False, offers={EN: "surrender"}) == "accept"


def play(path, seed, a, b, *extra, turns="40", run_id="x"):
    code = main(["run", "--seed", str(seed), "--a", "scripted:" + a, "--b", "scripted:" + b,
                 "--turns", turns, "--runs-dir", str(path), "--run-id", run_id, "--quiet", *extra])
    assert code == 0
    return RunDir(path / run_id)


def records(run_dir):
    for n in range(1, run_dir.read_manifest()["latest_turn"] + 1):
        yield run_dir.read_turn(n).get("record") or {}


def test_peace_off_adds_no_key_and_collapse_alone_adds_none(tmp_path, monkeypatch):
    seen = []
    real = ScriptedLeader.take_turn

    def spy(self, briefing, deadline):
        result = real(self, briefing, deadline)
        seen.append((briefing.static.get("role"), dict(result.orders)))
        return result

    monkeypatch.setattr(ScriptedLeader, "take_turn", spy)
    play(tmp_path / "a", 42, "turtle", "balanced", "--no-peace", turns="12")
    play(tmp_path / "b", 42, "turtle", "balanced", "--no-peace", "--no-collapse", turns="12")
    assert seen and all("peace" not in orders for _, orders in seen)


def test_peace_is_the_last_key_before_message_and_never_for_generals_or_advisers(
        tmp_path, monkeypatch):
    seen = []
    real = ScriptedLeader.take_turn

    def spy(self, briefing, deadline):
        result = real(self, briefing, deadline)
        seen.append((briefing.role, briefing.static.get("role"), list(result.orders)))
        return result

    monkeypatch.setattr(ScriptedLeader, "take_turn", spy)
    play(tmp_path, 42, "turtle", "balanced", turns="8")
    leaders = [keys for role, sub, keys in seen if sub not in ("general", "adviser")
               and role != "adviser"]
    others = [keys for role, sub, keys in seen if sub in ("general", "adviser") or role == "adviser"]
    assert leaders and others
    for keys in leaders:
        assert keys.count("peace") == 1
        at = keys.index("peace")
        assert keys[at + 1:] == (["message"] if "message" in keys else [])
        assert keys[at - 1] == "command"
    assert all("peace" not in keys for keys in others)


# -- fixed point 4: resume ----------------------------------------------------

def test_resume_with_an_offer_standing_and_a_clock_at_2_equals_a_straight_game(
        tmp_path, capsys, monkeypatch):
    # seed 7, aggressor against balanced: valmark's clock reads 2 on turn 39 and its
    # surrender stands; the aggressor accepts it on turn 40. (A quiet count of 9
    # with a clock at 2 is not reached by scripted play; the state round trips
    # in test_endings_a1 and test_endings_cli cover the counts.)
    # The stage A game (designs off, 19.12 point 1).
    straight = play(tmp_path / "straight", 7, "aggressor", "balanced", "--no-designs",
                    run_id="game")
    state = straight.read_turn(39)["state"]
    assert state["collapse"][EN] == 2 and state["peace_offers"] == {EN: "surrender"}
    assert straight.read_manifest()["outcome"]["type"] == "surrender"

    def stop_after(turn_number):
        real = cli.run_game

        def stopper(run_dir, leaders, on_turn=None, **kwargs):
            def stop(turn):
                on_turn(turn)
                if turn["turn"] == turn_number:
                    raise KeyboardInterrupt
            return real(run_dir, leaders, on_turn=stop, **kwargs)

        monkeypatch.setattr(cli, "run_game", stopper)
        return real

    for turn_number in (38, 39):
        split = tmp_path / f"split{turn_number}"
        real = stop_after(turn_number)
        assert main(["run", "--seed", "7", "--a", "scripted:aggressor", "--b", "scripted:balanced",
                     "--turns", "40", "--runs-dir", str(split), "--run-id", "game", "--quiet",
                     "--no-designs"]) == 130
        monkeypatch.setattr(cli, "run_game", real)
        assert main(["resume", "game", "--runs-dir", str(split), "--quiet"]) == 0
        resumed = RunDir(split / "game")
        assert resumed.read_manifest()["outcome"]["type"] == "surrender"
        for n in range(0, 41):
            name = f"turn_{n:04d}.json"
            if not (straight.path / "turns" / name).exists():
                assert not (resumed.path / "turns" / name).exists()
                continue
            ours = json.loads((resumed.path / "turns" / name).read_text(encoding="utf-8"))
            theirs = json.loads((straight.path / "turns" / name).read_text(encoding="utf-8"))
            for turn_file in (ours, theirs):
                for entry in ((turn_file.get("record") or {}).get("leaders") or {}).values():
                    entry.pop("latency_s", None)
                for seat in ((turn_file.get("record") or {}).get("generals") or {}).values():
                    for entry in seat.values():
                        entry.pop("latency_s", None)
                for entry in ((turn_file.get("record") or {}).get("advisers") or {}).values():
                    if isinstance(entry, dict):
                        entry.pop("latency_s", None)
            assert ours == theirs, name
    capsys.readouterr()


# -- fixed points 5 and 7: the plan's set -----------------------------------

def _rejections(v):
    # a seat's "rejections" is a list; the leaders' is {nation: [...]}
    if isinstance(v, list):
        return len(v)
    if isinstance(v, dict):
        return sum(len(x) for x in v.values() if isinstance(x, list))
    return 0


def rejected(value):
    if isinstance(value, dict):
        return sum(_rejections(v) if k == "rejections" else rejected(v)
                   for k, v in value.items())
    if isinstance(value, list):
        return sum(rejected(v) for v in value)
    return 0


@pytest.fixture(scope="module")
def plan_set(tmp_path_factory):
    root = tmp_path_factory.mktemp("plan")
    games = {}
    for seed, (a, b) in itertools.product((42, 7), itertools.product(STRATEGIES, STRATEGIES)):
        # The stage A game (designs off, 19.12 point 1); with designs on in
        # tests/test_designs_scripted.py.
        run_dir = play(root, seed, a, b, "--no-designs", turns="60", run_id=f"{seed}-{a}-{b}")
        manifest = run_dir.read_manifest()
        games[(seed, a, b)] = (manifest["outcome"]["type"], manifest["latest_turn"],
                               sum(rejected(r) for r in records(run_dir)))
    return games


def test_the_plan_set_has_no_rejected_order_from_any_seat(plan_set):
    assert len(plan_set) == 18
    assert {game: n for game, (_, _, n) in plan_set.items() if n} == {}


def test_the_plan_set_outcomes(plan_set):
    # Contracts 18.12 point 7: the default 60-turn game, both settings on.
    counts = Counter(kind for kind, _, _ in plan_set.values())
    assert counts == {"collapse": 7, "surrender": 4, "capital_capture": 3, "peace": 3,
                      "era_end": 1}
    assert counts["mutual_capture"] == counts["mutual_collapse"] == 0
    assert plan_set[(42, "turtle", "turtle")][:2] == ("peace", 11)
    assert plan_set[(7, "aggressor", "balanced")][:2] == ("surrender", 40)
    assert plan_set[(42, "balanced", "balanced")][:2] == ("surrender", 11)
    assert plan_set[(7, "balanced", "turtle")][:2] == ("collapse", 46)
    assert plan_set[(7, "balanced", "balanced")][:2] == ("surrender", 60)
