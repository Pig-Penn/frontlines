"""Part B5 of phase 6 stage B: the scripted leader with an adviser seat and the
scripted adviser (docs/contracts.md 17.27), and fixed points 3, 6 and 7 of
17.29 on whole scripted games.

The leader's tests use the small hand-built world of ``command_world``; the
paper's form is tested on hand-built situations, then on real adviser
briefings."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines.briefing import Briefing, build_adviser_briefing, build_briefing
from frontlines.leaders import scripted
from frontlines.leaders.scripted import SCRIPTED_QUESTION, ScriptedLeader, adviser_paper
from frontlines.model import Adviser, Settings
from frontlines.orders import validate_adviser_paper, validate_orders

from command_world import A, B, CALM, MAP, U, world

ROOT = Path(__file__).resolve().parent.parent

STAGE_A = Settings(seed=7, command=True, command_nations=(A, B))
FREE = replace(STAGE_A, adviser_nations=(A, B))
PAID = replace(FREE, adviser_paid=(A, B))
ADVISE = {"general": None, "action": "advise", "unit_ids": [], "directive": SCRIPTED_QUESTION}
ADVISER_EVENTS = {"adviser_upkeep", "adviser_unpaid", "adviser_appointed", "question_set",
                  "adviser_dismissed"}


def board(settings=FREE, points=(20, 20), adviser=None, turn=0):
    """Both sides on the r03 | r04 border; Ardenia's adviser is ``adviser``
    (question, appointed turn, question turn) or none."""
    state = world([U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r03"), U("u4", A, "r03"),
                   U("u5", A, "r08"),
                   U("u20", B, "r04"), U("u21", B, "r05"), U("u22", B, "r06")],
                  points=points, settings=settings, turn=turn)
    if adviser is not None:
        state.nations[A].adviser = Adviser(*adviser)
    return state


def leader_orders(state, settings, strategy="aggressor", last=None):
    """The scripted leader's raw orders, checked: they must give no rejection."""
    briefing = build_briefing(state, MAP, CALM, settings, A, last)
    orders = ScriptedLeader(strategy, A, 42).take_turn(briefing, 30.0).orders
    _, rejections = validate_orders(state, MAP, CALM, settings, A, orders)
    assert rejections == []
    return orders


def without_advise(orders):
    orders = json.loads(json.dumps(orders))
    orders["command"] = [item for item in orders["command"] if item.get("action") != "advise"]
    return orders


def last_record(paper="Weakest at r04.", question=SCRIPTED_QUESTION):
    """A last record with Ardenia's adviser entry (17.26)."""
    entry = {"kind": "scripted", "model": None, "question": question,
             "reply": {"paper": paper}, "paper": paper, "rejections": [],
             "missed_deadline": False, "miss_reason": None, "latency_s": 0.0,
             "usage": {}, "cost_usd": 0.0}
    return {"events": [], "rejections": {A: [], B: []},
            "leaders": {A: {"commentary": None, "missed_deadline": False, "miss_reason": None},
                        B: {"commentary": None, "missed_deadline": False, "miss_reason": None}},
            "generals": {A: {}, B: {}}, "advisers": {A: entry, B: None}}


# ---------------------------------------------------------------------------
# The leader: one advise item while it has no adviser, never again
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", ["aggressor", "balanced", "turtle"])
@pytest.mark.parametrize("settings", [FREE, PAID], ids=["free", "paid"])
def test_with_no_adviser_the_last_command_item_appoints_one(strategy, settings):
    orders = leader_orders(board(settings), settings, strategy)
    assert orders["command"][-1] == ADVISE
    assert sum(item["action"] == "advise" for item in orders["command"]) == 1


@pytest.mark.parametrize("settings", [FREE, PAID], ids=["free", "paid"])
def test_with_an_adviser_it_sends_no_advise_item(settings):
    # Not even when his question is another one: it never changes it.
    for question in (SCRIPTED_QUESTION, "Is r05 held?"):
        state = board(settings, adviser=(question, 1, 1), turn=3)
        orders = leader_orders(state, settings, last=last_record(question=question))
        assert all(item["action"] not in ("advise", "dismiss") for item in orders["command"])


def test_a_nation_without_the_seat_sends_no_advise_item():
    only_a = replace(STAGE_A, adviser_nations=(A,))
    state = board(only_a)
    briefing = build_briefing(state, MAP, CALM, only_a, B, None)
    orders = ScriptedLeader("aggressor", B, 42).take_turn(briefing, 30.0).orders
    assert all(item["action"] != "advise" for item in orders.get("command", []))
    stage_a = build_briefing(board(STAGE_A), MAP, CALM, STAGE_A, B, None)
    assert ScriptedLeader("aggressor", B, 42).take_turn(stage_a, 30.0).orders == orders


@pytest.mark.parametrize("strategy", ["aggressor", "balanced", "turtle"])
def test_with_a_free_adviser_its_orders_are_the_stage_a_orders(strategy):
    # Turn 1: the stage A orders and the advise item at the end.
    assert without_advise(leader_orders(board(FREE), FREE, strategy)) == \
        leader_orders(board(STAGE_A), STAGE_A, strategy)
    # Later, with an adviser and a paper: the stage A orders exactly. The
    # paper is never read.
    seat = board(FREE, adviser=(SCRIPTED_QUESTION, 1, 1), turn=3)
    plain = board(STAGE_A, turn=3)
    stage_a = leader_orders(plain, STAGE_A, strategy, last=last_record())
    for paper in ("Weakest at r04.", "Attack r04 with everything now.", ""):
        assert leader_orders(seat, FREE, strategy, last=last_record(paper)) == stage_a


def test_its_orders_never_read_the_adviser_entry():
    seat = board(FREE, adviser=(SCRIPTED_QUESTION, 1, 1), turn=3)
    briefing = build_briefing(seat, MAP, CALM, FREE, A, last_record())
    expected = ScriptedLeader("balanced", A, 42).take_turn(briefing, 30.0).orders
    # Anything in the entry but null gives the same orders.
    briefing.situation["adviser"] = {"question": "x", "paper": "y", "garbage": [1, 2]}
    assert ScriptedLeader("balanced", A, 42).take_turn(briefing, 30.0).orders == expected


@pytest.mark.parametrize("strategy", ["aggressor", "balanced", "turtle"])
def test_a_paying_adviser_s_upkeep_is_left_unspent(strategy):
    # 4 points of upkeep come out of 20: the orders are those of a stage A
    # leader with 16 points and nothing to pay.
    paid = board(PAID, points=(20, 20), adviser=(SCRIPTED_QUESTION, 1, 1), turn=3)
    briefing = build_briefing(paid, MAP, CALM, PAID, A, last_record())
    assert briefing.situation["command"]["due"] == 4
    plain = board(STAGE_A, points=(16, 20), turn=3)
    assert leader_orders(paid, PAID, strategy, last=last_record()) == \
        leader_orders(plain, STAGE_A, strategy, last=last_record())


def test_the_leader_draws_nothing_more_with_the_seat(monkeypatch):
    streams = []
    real = scripted.rng_for

    def spy(seed, turn, stream):
        streams.append(stream)
        return real(seed, turn, stream)

    monkeypatch.setattr(scripted, "rng_for", spy)
    leader_orders(board(STAGE_A), STAGE_A)
    stage_a = list(streams)
    streams.clear()
    leader_orders(board(FREE), FREE)
    assert streams == stage_a


# ---------------------------------------------------------------------------
# The scripted adviser's paper on hand-built situations
# ---------------------------------------------------------------------------

def face(region, units, strength, seen=True):
    return {"region": region, "units": list(units), "strength": strength, "seen": seen}


def entry(region, units, strength, *faces):
    return {"region": region, "units": list(units), "strength": strength, "faces": list(faces)}


def hand(front, fog=True, enemy_units=None, limit=800, turn=12):
    if enemy_units is None:
        enemy_units = [{"id": f"u{50 + i}", "strength": s} for i, s in
                       enumerate([10.0, 10.0, 8.5, 9.0, 7.0, 6.0, 10.0, 10.0, 10.0])]
    situation = {"turn": turn, "fog": fog, "front": front, "enemy_units": enemy_units,
                 "nations": {A: {"units": 23, "strength": 212.0, "regions": 14},
                             B: {"units": None, "strength": None, "regions": 16}}}
    static = {"role": "adviser", "rules": {"paper_max_chars": limit}}
    return Briefing(nation_id=A, turn=turn, static=static, situation=situation, role="adviser")


FRONT = [
    entry("r10", ["u1", "u2", "u3"], 28.0,
          face("r20", ["u50", "u51"], 20.0), face("r21", ["u52", "u53", "u54"], 24.0)),
    entry("r11", ["u4", "u5"], 17.5, face("r22", [], 0.0, seen=False)),
    entry("r12", ["u6"], 3.0, face("r21", ["u52", "u53", "u54"], 24.0)),
    entry("r13", [], 0.0, face("r23", ["u55"], 6.0)),
]
HEAD = ("Strength count, turn 12. Ours: 23 units [212.0], 14 regions. "
        "Enemy: 16 regions, 9 units seen [80.5].")
ALL = (HEAD + " Fronts: r10 3 [28.0] against 5 [44.0]; r11 2 [17.5] against 0? [0.0]; "
       "r12 1 [3.0] against 3 [24.0]; r13 0 [0.0] against 1 [6.0]. Weakest: r12.")


def test_the_paper_in_full():
    assert adviser_paper(hand(FRONT)) == ALL


def test_fog_off_drops_the_word_seen():
    paper = adviser_paper(hand(FRONT[:1], fog=False))
    assert paper == ("Strength count, turn 12. Ours: 23 units [212.0], 14 regions. "
                     "Enemy: 16 regions, 9 units [80.5]. "
                     "Fronts: r10 3 [28.0] against 5 [44.0]. Weakest: r10.")


def test_no_front():
    assert adviser_paper(hand([])) == HEAD + " Fronts: none."
    assert adviser_paper(hand([], enemy_units=[])) == (
        "Strength count, turn 12. Ours: 23 units [212.0], 14 regions. "
        "Enemy: 16 regions, 0 units seen [0.0]. Fronts: none.")


def test_an_unseen_face_marks_the_count():
    mixed = entry("r10", ["u1"], 10.0, face("r20", ["u50"], 10.0),
                  face("r21", [], 0.0, seen=False))
    assert "r10 1 [10.0] against 1? [10.0]" in adviser_paper(hand([mixed]))


def test_enemy_units_are_counted_once_per_entry():
    twice = entry("r10", ["u1"], 10.0, face("r20", ["u50", "u51"], 20.0),
                  face("r21", ["u51"], 10.0))
    assert "against 2 [30.0]" in adviser_paper(hand([twice]))


def test_a_tie_for_weakest_goes_to_the_lowest_region_id():
    # Both differences are -5.0 (10.3 - 15.3 and 8.1 - 13.1 differ in floats);
    # r9 comes before r10.
    front = [entry("r10", ["u1"], 10.3, face("r20", ["u50"], 15.3)),
             entry("r9", ["u2"], 8.1, face("r21", ["u51"], 13.1))]
    assert adviser_paper(hand(front)).endswith(" Weakest: r9.")


def test_more_fronts_than_fit_are_counted():
    two = (HEAD + " Fronts: r10 3 [28.0] against 5 [44.0]; r11 2 [17.5] against 0? [0.0]; "
           "+2 more. Weakest: r12.")
    three = (HEAD + " Fronts: r10 3 [28.0] against 5 [44.0]; r11 2 [17.5] against 0? [0.0]; "
             "r12 1 [3.0] against 3 [24.0]; +1 more. Weakest: r12.")
    # Weakest is over every entry, the ones left out too.
    assert adviser_paper(hand(FRONT, limit=len(three) - 1)) == two
    assert adviser_paper(hand(FRONT, limit=len(three))) == three
    assert adviser_paper(hand(FRONT, limit=len(ALL) - 1)) == three
    assert adviser_paper(hand(FRONT, limit=len(ALL))) == ALL
    one = HEAD + " Fronts: r10 3 [28.0] against 5 [44.0]; +3 more. Weakest: r12."
    assert adviser_paper(hand(FRONT, limit=len(two) - 1)) == one
    none_fit = HEAD + " Fronts: +4 more. Weakest: r12."
    assert adviser_paper(hand(FRONT, limit=len(one) - 1)) == none_fit
    for limit in (len(one) - 1, len(one), len(two), len(three), len(ALL)):
        paper = adviser_paper(hand(FRONT, limit=limit))
        assert len(paper) <= limit
        kept, rejections = validate_adviser_paper(CALM, {"paper": paper})
        assert rejections == [] and kept == paper


def test_the_strengths_have_one_decimal():
    front = [entry("r10", ["u1"], 7.26, face("r20", ["u50"], 1 / 3))]
    paper = adviser_paper(hand(front, enemy_units=[{"id": "u50", "strength": 1 / 3}]))
    assert "Enemy: 16 regions, 1 units seen [0.3]." in paper
    assert "r10 1 [7.3] against 1 [0.3]" in paper


# ---------------------------------------------------------------------------
# The scripted adviser on real briefings
# ---------------------------------------------------------------------------

def real_adviser(settings=FREE, question=SCRIPTED_QUESTION, last=None):
    state = board(settings, adviser=(question, 1, 1), turn=3)
    return build_adviser_briefing(state, MAP, CALM, settings, A, last)


@pytest.mark.parametrize("settings", [FREE, PAID], ids=["free", "paid"])
def test_a_scripted_adviser_answers_with_a_clean_paper(settings):
    briefing = real_adviser(settings, last=last_record())
    result = ScriptedLeader("balanced", A, 42).take_turn(briefing, 30.0)
    assert set(result.orders) == {"paper"}
    assert result.documents is None and not result.missed_deadline
    paper, rejections = validate_adviser_paper(CALM, result.orders)
    assert rejections == [] and paper == result.orders["paper"]
    assert paper == ("Strength count, turn 4. Ours: 5 units [50.0], 4 regions. "
                     "Enemy: 4 regions, 3 units [30.0]. "
                     "Fronts: r03 2 [20.0] against 1 [10.0]. Weakest: r03.")


def test_the_same_paper_for_every_strategy_and_question():
    papers = {ScriptedLeader(strategy, A, seed).take_turn(real_adviser(question=q), 1.0)
              .orders["paper"]
              for strategy in ("aggressor", "balanced", "turtle") for seed in (1, 42)
              for q in (SCRIPTED_QUESTION, "Where is the enemy weakest?")}
    assert len(papers) == 1


def test_the_adviser_draws_nothing(monkeypatch):
    def no_draw(*args):
        raise AssertionError("the scripted adviser drew a random number")

    monkeypatch.setattr(scripted, "rng_for", no_draw)
    ScriptedLeader("aggressor", A, 42).take_turn(real_adviser(), 1.0)


# ---------------------------------------------------------------------------
# Whole scripted games (fixed points 3, 6 and 7 of 17.29)
# ---------------------------------------------------------------------------

def play(tmp_path, run_id, seed, a, b, turns, *flags):
    from frontlines.cli import main

    assert main(["run", "--seed", str(seed), "--a", f"scripted:{a}", "--b", f"scripted:{b}",
                 "--turns", str(turns), "--runs-dir", str(tmp_path), "--run-id", run_id,
                 "--quiet", *flags]) == 0
    return turn_files(tmp_path / run_id)


def turn_files(run: Path) -> dict[str, dict]:
    files = {}
    for path in sorted((run / "turns").glob("turn_*.json")):
        turn = json.loads(path.read_text(encoding="utf-8"))
        record = turn.get("record") or {}
        for key in ("leaders", "advisers"):
            for item in (record.get(key) or {}).values():
                if isinstance(item, dict):
                    item.pop("latency_s", None)
        for staff in (record.get("generals") or {}).values():
            for item in staff.values():
                item.pop("latency_s", None)
        files[path.name] = turn
    return files


def strip_advisers(turn: dict) -> dict:
    """Fixed point 3's removals: each nation's adviser key, the five events,
    record.advisers and the advise items of record.orders."""
    turn = json.loads(json.dumps(turn))
    for nation in turn["state"]["nations"].values():
        nation.pop("adviser", None)
    record = turn.get("record") or {}
    record.pop("advisers", None)
    record["events"] = [e for e in record.get("events", []) if e["type"] not in ADVISER_EVENTS]
    for orders in (record.get("orders") or {}).values():
        if isinstance(orders, dict) and isinstance(orders.get("command"), list):
            orders["command"] = [i for i in orders["command"] if i.get("action") != "advise"]
    return turn


@pytest.mark.parametrize("seed,a,b", [(42, "aggressor", "balanced"), (7, "balanced", "turtle"),
                                      (3, "balanced", "balanced")])
def test_fixed_point_3_free_advisers_beside_the_stage_a_game(tmp_path, seed, a, b):
    seat = play(tmp_path, "seat", seed, a, b, 30)
    stage_a = play(tmp_path, "none", seed, a, b, 30, "--a-adviser", "none", "--b-adviser", "none")
    assert list(seat) == list(stage_a)
    papers = 0
    for name, turn in seat.items():
        if name != "turn_0000.json":
            assert "advisers" in turn["record"] and "advisers" not in stage_a[name]["record"]
            papers += sum(bool(e and e["paper"]) for e in turn["record"]["advisers"].values())
        assert strip_advisers(turn) == stage_a[name], name
    assert papers == 2 * (len(seat) - 2)     # every turn from turn 2, both sides


@pytest.mark.parametrize("cost", ["default", "all"])
def test_fixed_point_7_nine_pairs_without_a_rejection(tmp_path, cost):
    flags = ["--command-cost", "all"] if cost == "all" else []
    strategies = ("aggressor", "balanced", "turtle")
    unpaid = 0
    for a in strategies:
        for b in strategies:
            files = play(tmp_path, f"{a}-{b}", 42, a, b, 15, *flags)
            for name, turn in list(files.items())[1:]:
                record, number = turn["record"], turn["state"]["turn"]
                assert record["rejections"] == {n: [] for n in record["rejections"]}
                for staff in record["generals"].values():
                    assert all(e["rejections"] == [] for e in staff.values())
                advise = {n: [i for i in (o or {}).get("command") or () if i["action"] == "advise"]
                          for n, o in record["orders"].items()}
                appointed = [e for e in record["events"] if e["type"] == "adviser_appointed"]
                assert not any(e["type"] in ("question_set", "adviser_dismissed")
                               for e in record["events"])
                for nation, entry in record["advisers"].items():
                    if number == 1:
                        # The item on turn 1, never again; asked from turn 2.
                        assert advise[nation] == [ADVISE] and entry is None
                        continue
                    assert advise[nation] == []
                    assert entry["question"] == SCRIPTED_QUESTION
                    assert entry["rejections"] == []
                    if entry["missed_deadline"]:
                        assert cost == "all" and entry["miss_reason"] == "unpaid"
                        unpaid += 1
                    else:
                        assert entry["paper"].startswith(f"Strength count, turn {number}. ")
                assert len(appointed) == (2 if number == 1 else 0)
    if cost == "default":
        assert unpaid == 0
    else:
        assert unpaid > 0     # a paying adviser the nation could not pay


def test_fixed_point_6_the_same_turn_files_under_another_hash_seed(tmp_path):
    here = play(tmp_path, "here", 42, "aggressor", "balanced", 25, "--command-cost", "all")
    argv = ["run", "--seed", "42", "--a", "scripted:aggressor", "--b", "scripted:balanced",
            "--turns", "25", "--runs-dir", str(tmp_path), "--run-id", "there", "--quiet",
            "--command-cost", "all"]
    code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); from frontlines import cli; "
            f"sys.exit(cli.main({argv!r}))")
    env = dict(os.environ, PYTHONHASHSEED="2")
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    there = turn_files(tmp_path / "there")
    assert here == there
    assert any(e and e["paper"] for e in here["turn_0005.json"]["record"]["advisers"].values())
