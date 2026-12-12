"""The runner with advisers (docs/contracts.md 17.26), through ``run_game``.

Stub leaders and stub advisers stand in for models: Ardenia's leader appoints
an adviser on turn 1 (asked from turn 2) and may change its question or
dismiss him by a fixed plan; the adviser answers with a paper. The map is the
small generated one of ``test_command_runner`` (``generate_map(5, 8)``).
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from frontlines import runner
from frontlines.leaders.base import LeaderResult
from frontlines.mapgen import generate_map
from frontlines.model import Catalog, Settings, load_default_catalog
from frontlines.runner import ADVISER_SEAT, create_run, run_game
from frontlines.storage import RunDir

from test_command_runner import (STUB_SPEC, TURTLE, ZERO_USAGE, StubLeader, calm_catalog,
                                 events, item, leader_orders, staff, turn_bytes, turns)

A, B = "ardenia", "valmark"
QUESTION = "Where is the enemy weakest?"
ADVISER_SPEC = {"kind": "scripted", "strategy": "turtle"}    # only stored; stubs play


# ---------------------------------------------------------------------------
# Stand-ins
# ---------------------------------------------------------------------------

def advise(question=QUESTION) -> dict:
    return item(None, (), question, action="advise")


def dismiss_adviser() -> dict:
    return item(None, (), None, action="dismiss")


def appoint_on_one(turn: int) -> dict:
    """Turn 1: appoint the adviser. Then nothing."""
    return leader_orders(command=[advise()]) if turn == 1 else leader_orders()


class StubAdviser:
    """An adviser seat. By default writes a paper naming the turn;
    ``behave(briefing, deadline_s)`` may return anything instead (or raise)."""

    kind = "stub"
    model = "stub-adviser"

    def __init__(self, behave=None):
        self.behave = behave
        self.calls: list[int] = []
        self.briefings: dict[int, object] = {}
        self.threads: list[str] = []
        self.deadlines: list[float] = []
        self._lock = threading.Lock()

    def take_turn(self, briefing, deadline_s):
        with self._lock:
            self.calls.append(briefing.turn)
            self.briefings[briefing.turn] = briefing
            self.threads.append(threading.current_thread().name)
            self.deadlines.append(deadline_s)
        if self.behave is not None:
            return self.behave(briefing, deadline_s)
        return LeaderResult(orders={"paper": f"Paper of turn {briefing.turn}."})


def settings(turns: int = 4, deadline: float = 2.0, seats=(A, B), paid=(),
             general_paid=(), **more) -> Settings:
    return Settings(seed=5, max_turns=turns, deadline_s=deadline, command=True,
                    command_nations=(A, B), command_paid=tuple(general_paid),
                    adviser_nations=tuple(seats), adviser_paid=tuple(paid), **more)


def new_run(root: Path, name: str = "game", catalog: Catalog | None = None,
            **kwargs) -> RunDir:
    chosen = settings(**kwargs)
    game_map = generate_map(5, 8)
    return create_run(root, name, game_map, catalog or load_default_catalog(), chosen,
                      {A: TURTLE, B: TURTLE}, {A: STUB_SPEC, B: STUB_SPEC},
                      {nation_id: ADVISER_SPEC for nation_id in chosen.adviser_nations})


def play(run_dir: RunDir, plan=appoint_on_one, adviser: StubAdviser | None = None,
         other: StubAdviser | None = None, **kwargs) -> tuple[dict, StubAdviser]:
    adviser = adviser or StubAdviser()
    manifest = run_game(run_dir, {A: StubLeader(plan), B: StubLeader()},
                        generals={A: staff(), B: staff()},
                        advisers={A: adviser, B: other or StubAdviser()}, **kwargs)
    return manifest, adviser


def entry_of(run_dir: RunDir, turn: int, nation_id: str = A):
    return run_dir.read_turn(turn)["record"]["advisers"][nation_id]


# ---------------------------------------------------------------------------
# create_run
# ---------------------------------------------------------------------------

def test_create_run_writes_the_adviser_spec_of_each_nation_with_a_seat(tmp_path):
    run_dir = new_run(tmp_path, seats=(A,), paid=(A,))
    manifest = run_dir.read_manifest()
    assert manifest["settings"]["adviser_nations"] == [A]
    assert manifest["settings"]["adviser_paid"] == [A]
    first, second = manifest["nations"]
    assert first["adviser"] == ADVISER_SPEC
    assert "adviser" not in second and second["generals"] == STUB_SPEC
    assert "adviser" not in run_dir.read_turn(0)["state"]["nations"][A]


@pytest.mark.parametrize("given", [
    None, {}, {A: ADVISER_SPEC}, {A: ADVISER_SPEC, B: ADVISER_SPEC, "nobody": ADVISER_SPEC},
    {A: ADVISER_SPEC, B: "scripted:turtle"}, [ADVISER_SPEC]])
def test_create_run_refuses_adviser_specs_that_do_not_fit_the_seats(tmp_path, given):
    with pytest.raises(ValueError):
        create_run(tmp_path, "game", generate_map(5, 8), load_default_catalog(), settings(),
                   {A: TURTLE, B: TURTLE}, {A: STUB_SPEC, B: STUB_SPEC}, given)
    assert not (tmp_path / "game").exists()


def test_create_run_without_a_seat_takes_no_adviser_specs(tmp_path):
    game_map = generate_map(5, 8)
    chosen = settings(seats=())
    with pytest.raises(ValueError, match="adviser specs"):
        create_run(tmp_path, "game", game_map, load_default_catalog(), chosen,
                   {A: TURTLE, B: TURTLE}, {A: STUB_SPEC, B: STUB_SPEC}, {A: ADVISER_SPEC})
    assert not (tmp_path / "game").exists()
    run_dir = create_run(tmp_path, "stagea", game_map, load_default_catalog(), chosen,
                         {A: TURTLE, B: TURTLE}, {A: STUB_SPEC, B: STUB_SPEC})
    manifest = run_dir.read_manifest()
    assert "adviser_nations" not in manifest["settings"]
    assert all("adviser" not in nation for nation in manifest["nations"])


def test_create_run_refuses_an_adviser_seat_without_a_staff(tmp_path):
    chosen = Settings(seed=5, command=True, command_nations=(B,), adviser_nations=(A,))
    with pytest.raises(ValueError, match="no staff"):
        create_run(tmp_path, "game", generate_map(5, 8), load_default_catalog(), chosen,
                   {A: TURTLE, B: TURTLE}, {B: STUB_SPEC}, {A: ADVISER_SPEC})
    assert not (tmp_path / "game").exists()


# ---------------------------------------------------------------------------
# run_game's advisers argument
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("advisers", [
    None, {}, {A: StubAdviser()}, {A: StubAdviser(), B: "x"}, {A: StubAdviser(), B: None},
    [StubAdviser(), StubAdviser()]])
def test_run_game_needs_an_adviser_object_for_each_seat(tmp_path, advisers):
    run_dir = new_run(tmp_path)
    with pytest.raises(ValueError, match="adviser seat"):
        run_game(run_dir, {A: StubLeader(), B: StubLeader()},
                 generals={A: staff(), B: staff()}, advisers=advisers)
    assert run_dir.read_manifest()["latest_turn"] == 0


def test_entries_for_nations_without_a_seat_are_ignored(tmp_path):
    run_dir = new_run(tmp_path, turns=2, seats=(A,))
    manifest = run_game(run_dir, {A: StubLeader(appoint_on_one), B: StubLeader()},
                        generals={A: staff(), B: staff()},
                        advisers={A: StubAdviser(), B: "not read"})
    assert manifest["status"] == "finished"
    assert entry_of(run_dir, 2, B) is None and entry_of(run_dir, 2, A) is not None


def test_with_no_adviser_seat_the_argument_is_not_read_and_there_is_no_key(tmp_path):
    run_dir = new_run(tmp_path, turns=2, seats=())
    manifest = run_game(run_dir, {A: StubLeader(), B: StubLeader()},
                        generals={A: staff(), B: staff()}, advisers="not read")
    assert manifest["status"] == "finished"
    for turn_file in turns(run_dir):
        assert "advisers" not in turn_file["record"]


# ---------------------------------------------------------------------------
# A game with an adviser
# ---------------------------------------------------------------------------

def test_the_adviser_is_appointed_asked_and_recorded(tmp_path):
    run_dir = new_run(tmp_path)
    manifest, adviser = play(run_dir)
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 4
    files = turns(run_dir)
    assert "advisers" not in (files[0]["record"] or {})

    # Turn 1: nobody had an adviser when it began; the leader appoints one.
    one = files[1]
    assert one["record"]["advisers"] == {A: None, B: None}
    assert events(one, "adviser_appointed") == [
        {"type": "adviser_appointed", "nation": A, "question": QUESTION}]

    # Turn 2: he is asked with the other seats and recorded in the pinned shape.
    two = files[2]
    assert two["record"]["advisers"][B] is None
    entry = two["record"]["advisers"][A]
    assert entry == {
        "kind": "stub", "model": "stub-adviser", "question": QUESTION,
        "reply": {"paper": "Paper of turn 2."}, "paper": "Paper of turn 2.",
        "rejections": [], "missed_deadline": False, "miss_reason": None,
        "latency_s": 0.0, "usage": ZERO_USAGE, "cost_usd": 0.0}
    # Nothing of his reaches the engine: no event names a paper.
    assert all("paper" not in event for event in two["record"]["events"])

    # From turn 2 on, every turn, an adviser's briefing on his own thread.
    assert adviser.calls == [2, 3, 4]
    briefing = adviser.briefings[2]
    assert briefing.role == "adviser" and briefing.static["role"] == "adviser"
    assert briefing.situation["adviser"]["question"] == QUESTION
    assert set(adviser.threads) == {"frontlines-adviser-ardenia"}
    assert set(adviser.deadlines) == {2.0}
    # His paper is in his own and his leader's next briefing.
    assert adviser.briefings[3].situation["adviser"]["last"]["paper"] == "Paper of turn 2."


def test_the_adviser_is_asked_at_the_same_time_as_the_leader_and_generals(tmp_path):
    # Turn 2: the leader, Voss and the adviser each wait for the other two;
    # asked one after another, the barrier would break.
    barrier = threading.Barrier(3, timeout=5)

    def plan(turn):
        if turn == 2:
            barrier.wait()
        return plan_with_general(turn)

    def general(briefing, deadline_s):
        barrier.wait()
        return LeaderResult(orders={"unit_orders": [], "report": "Here."})

    def adviser(briefing, deadline_s):
        barrier.wait()
        return LeaderResult(orders={"paper": "Here."})

    run_dir = new_run(tmp_path, turns=2, deadline=8.0)
    run_game(run_dir, {A: StubLeader(plan), B: StubLeader()},
             generals={A: staff(behave=general), B: staff()},
             advisers={A: StubAdviser(adviser), B: StubAdviser()})
    two = run_dir.read_turn(2)["record"]
    assert two["leaders"][A]["missed_deadline"] is False
    assert two["generals"][A]["g1"]["missed_deadline"] is False
    assert two["advisers"][A]["paper"] == "Here."


def test_the_leader_reads_the_paper_next_turn(tmp_path):
    run_dir = new_run(tmp_path, turns=3)
    leader = StubLeader(appoint_on_one)
    run_game(run_dir, {A: leader, B: StubLeader()}, generals={A: staff(), B: staff()},
             advisers={A: StubAdviser(), B: StubAdviser()})
    assert leader.briefings[2].situation["adviser"]["last"] is None
    last = leader.briefings[3].situation["adviser"]["last"]
    assert last["paper"] == "Paper of turn 2." and last["question"] == QUESTION
    assert 'paper: "Paper of turn 2."' in leader.briefings[3].situation_text()


def test_the_entry_holds_the_question_asked_at_the_start_of_the_turn(tmp_path):
    def plan(turn):
        if turn == 1:
            return leader_orders(command=[advise()])
        if turn == 2:
            return leader_orders(command=[advise("Can r05 be taken?")])
        return leader_orders()

    run_dir = new_run(tmp_path)
    _, adviser = play(run_dir, plan)
    assert entry_of(run_dir, 2)["question"] == QUESTION
    assert entry_of(run_dir, 3)["question"] == "Can r05 be taken?"
    assert adviser.briefings[3].situation["adviser"]["question"] == "Can r05 be taken?"


def test_a_dismissed_adviser_is_not_asked_and_his_entry_is_null(tmp_path):
    def plan(turn):
        if turn == 1:
            return leader_orders(command=[advise()])
        if turn == 2:
            return leader_orders(command=[dismiss_adviser()])
        return leader_orders()

    run_dir = new_run(tmp_path)
    _, adviser = play(run_dir, plan)
    assert entry_of(run_dir, 2) is not None              # he held the seat when 2 began
    assert entry_of(run_dir, 3) is None and entry_of(run_dir, 4) is None
    assert adviser.calls == [2]


def test_an_unpaid_adviser_is_not_asked_and_has_an_unpaid_entry(tmp_path):
    run_dir = new_run(tmp_path, turns=3, paid=(A,), catalog=calm_catalog(adviser_upkeep=1000))
    _, adviser = play(run_dir)
    for turn in (2, 3):
        assert entry_of(run_dir, turn) == {
            "kind": "stub", "model": "stub-adviser", "question": QUESTION, "reply": None,
            "paper": "", "rejections": [], "missed_deadline": True, "miss_reason": "unpaid",
            "latency_s": 0.0, "usage": ZERO_USAGE, "cost_usd": 0.0}
        assert events(run_dir.read_turn(turn), "adviser_unpaid") == [
            {"type": "adviser_unpaid", "nation": A}]
    assert adviser.calls == []


def test_a_paid_adviser_is_asked_and_charged(tmp_path):
    run_dir = new_run(tmp_path, turns=2, paid=(A,))
    _, adviser = play(run_dir)
    assert adviser.calls == [2]
    assert entry_of(run_dir, 2)["missed_deadline"] is False
    assert events(run_dir.read_turn(2), "adviser_upkeep") == [
        {"type": "adviser_upkeep", "nation": A, "cost": 4}]


def test_a_free_adviser_is_asked_whatever_the_points(tmp_path):
    run_dir = new_run(tmp_path, turns=2, catalog=calm_catalog(adviser_upkeep=1000))
    _, adviser = play(run_dir)
    assert adviser.calls == [2]
    assert events(run_dir.read_turn(2), "adviser_upkeep", "adviser_unpaid") == []


def test_a_rejected_reply_is_kept_on_the_entry(tmp_path):
    def stray(briefing, deadline_s):
        return LeaderResult(orders={"paper": 7, "unit_orders": [{"unit_ids": ["u1"]}]})

    run_dir = new_run(tmp_path, turns=2)
    play(run_dir, adviser=StubAdviser(stray))
    entry = entry_of(run_dir, 2)
    assert entry["missed_deadline"] is False
    assert entry["reply"] == {"paper": 7, "unit_orders": [{"unit_ids": ["u1"]}]}
    assert entry["paper"] == ""
    assert [rejection["reason"] for rejection in entry["rejections"]] == [
        "paper must be a string, got a number; it was ignored",
        'an adviser sends only a paper; "unit_orders" was ignored']
    assert run_dir.read_turn(2)["record"]["rejections"][A] == []   # the leader's stay apart


def test_a_long_paper_is_cut(tmp_path):
    def long(briefing, deadline_s):
        return LeaderResult(orders={"paper": "x" * 900})

    run_dir = new_run(tmp_path, turns=2)
    play(run_dir, adviser=StubAdviser(long))
    entry = entry_of(run_dir, 2)
    assert entry["paper"] == "x" * 800 and entry["reply"]["paper"] == "x" * 900
    assert entry["rejections"] == []


def test_an_adviser_whose_check_raises_gets_the_one_rejection(tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("checker broke")

    monkeypatch.setattr(runner, "validate_adviser_paper", broken)
    run_dir = new_run(tmp_path, turns=2)
    manifest, _ = play(run_dir)
    assert manifest["status"] == "finished"
    entry = entry_of(run_dir, 2)
    assert entry["missed_deadline"] is False and entry["paper"] == ""
    assert entry["reply"] == {"paper": "Paper of turn 2."}
    assert entry["rejections"] == [{
        "order": {"orders": "..."},
        "reason": "your orders could not be checked and nothing was applied "
                  "(RuntimeError: checker broke)"}]


@pytest.mark.parametrize("behave, reason", [
    (lambda briefing, deadline_s: "a paper", "error: TypeError: take_turn returned str, "
                                             "not a LeaderResult"),
    (lambda briefing, deadline_s: 1 / 0, "error: ZeroDivisionError: division by zero"),
])
def test_an_adviser_that_raises_or_returns_junk_misses_with_an_error(tmp_path, behave, reason):
    run_dir = new_run(tmp_path, turns=2)
    manifest, _ = play(run_dir, adviser=StubAdviser(behave))
    assert manifest["status"] == "finished"
    entry = entry_of(run_dir, 2)
    assert (entry["missed_deadline"], entry["miss_reason"], entry["reply"], entry["paper"],
            entry["rejections"]) == (True, reason, None, "", [])


def test_an_adviser_who_misses_keeps_what_his_call_cost(tmp_path):
    def refuse(briefing, deadline_s):
        return LeaderResult(orders={"paper": "kept?"}, missed_deadline=True,
                            miss_reason="refusal", latency_s=0.4, cost_usd=0.002)

    run_dir = new_run(tmp_path, turns=2)
    play(run_dir, adviser=StubAdviser(refuse))
    entry = entry_of(run_dir, 2)
    assert (entry["missed_deadline"], entry["miss_reason"], entry["reply"], entry["paper"],
            entry["latency_s"], entry["cost_usd"]) == (True, "refusal", None, "", 0.4, 0.002)


def test_a_reply_that_strict_json_cannot_hold_is_made_safe(tmp_path):
    def odd(briefing, deadline_s):
        return LeaderResult(orders={"paper": "ok", "score": float("nan"), 3: (1, 2)})

    run_dir = new_run(tmp_path, turns=2)
    play(run_dir, adviser=StubAdviser(odd))
    entry = entry_of(run_dir, 2)
    assert entry["reply"] == {"paper": "ok", "score": "nan", "3": [1, 2]}
    assert entry["paper"] == "ok"


# ---------------------------------------------------------------------------
# Money
# ---------------------------------------------------------------------------

def spending(cost: float, tokens: int):
    def behave(briefing, deadline_s):
        return LeaderResult(orders={"paper": "Spent."}, cost_usd=cost, latency_s=0.5,
                            usage=dict(ZERO_USAGE, input_tokens=tokens, output_tokens=1))
    return behave


def test_an_advisers_spend_counts_in_his_nations_totals(tmp_path):
    run_dir = new_run(tmp_path, turns=3)
    manifest, _ = play(run_dir, adviser=StubAdviser(spending(0.01, 100)))
    row = manifest["totals"]["by_nation"][A]
    assert row["cost_usd"] == pytest.approx(0.02)           # turns 2 and 3
    assert (row["input_tokens"], row["output_tokens"]) == (200, 2)
    assert manifest["totals"]["by_nation"][B]["cost_usd"] == 0.0
    assert manifest["totals"]["cost_usd"] == pytest.approx(0.02)
    entry = entry_of(run_dir, 2)
    assert entry["cost_usd"] == 0.01 and entry["latency_s"] == 0.5
    assert entry["usage"]["input_tokens"] == 100


def test_the_cost_limit_counts_the_adviser(tmp_path):
    run_dir = new_run(tmp_path, turns=6)
    manifest, _ = play(run_dir, adviser=StubAdviser(spending(0.01, 1)), max_cost_usd=0.015)
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 3
    assert "over the limit" in manifest["abort_reason"]


def test_an_advisers_late_spend_goes_to_his_leaders_next_record(tmp_path):
    def slow_on_two(briefing, deadline_s):
        if briefing.turn == 2:
            time.sleep(1.3)
            return LeaderResult(orders={"paper": "Too late."}, cost_usd=0.05, latency_s=1.3,
                                usage=dict(ZERO_USAGE, input_tokens=500))
        return LeaderResult(orders={"paper": "On time."})

    # Turn 3's call waits for the late one (at most 0.3 s of its 1 s).
    run_dir = new_run(tmp_path, turns=3, deadline=1.0)
    manifest, _ = play(run_dir, adviser=StubAdviser(slow_on_two))
    two = run_dir.read_turn(2)["record"]
    entry = two["advisers"][A]
    assert (entry["missed_deadline"], entry["miss_reason"], entry["latency_s"],
            entry["cost_usd"], entry["reply"], entry["paper"]) == (
        True, "timeout", 1.0, 0.0, None, "")
    assert "late_cost_usd" not in two["leaders"][A]
    three = run_dir.read_turn(3)["record"]
    assert three["leaders"][A]["late_cost_usd"] == 0.05
    assert three["leaders"][A]["cost_usd"] == 0.05
    assert three["leaders"][A]["usage"]["input_tokens"] == 500
    assert three["advisers"][A]["paper"] == "On time."
    assert "late_cost_usd" not in three["leaders"][B]
    assert manifest["totals"]["by_nation"][A]["cost_usd"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# Three errors in a row
# ---------------------------------------------------------------------------

def failing(briefing, deadline_s):
    raise RuntimeError(f"boom on {briefing.turn}")


def test_an_adviser_who_keeps_failing_stops_the_run(tmp_path):
    run_dir = new_run(tmp_path, turns=8)
    manifest, _ = play(run_dir, adviser=StubAdviser(failing))
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 4
    assert manifest["abort_reason"] == (
        "ardenia's adviser failed 3 turns in a row; the last reason was: "
        "error: RuntimeError: boom on 4")


def test_a_turn_the_adviser_is_not_called_neither_adds_to_his_streak_nor_clears_it(
        tmp_path, monkeypatch):
    real = runner.adviser_called

    def called(state, catalog, settings, nation_id):
        return False if state.turn == 2 else real(state, catalog, settings, nation_id)

    monkeypatch.setattr(runner, "adviser_called", called)
    run_dir = new_run(tmp_path, turns=8)
    manifest, adviser = play(run_dir, adviser=StubAdviser(failing))
    reasons = [entry_of(run_dir, turn)["miss_reason"]
               for turn in range(2, manifest["latest_turn"] + 1)]
    assert reasons == ["error: RuntimeError: boom on 2", "unpaid",
                       "error: RuntimeError: boom on 4", "error: RuntimeError: boom on 5"]
    assert adviser.calls == [2, 4, 5]
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 5
    assert manifest["abort_reason"].startswith("ardenia's adviser failed 3 turns")


def test_an_adviser_who_recovers_clears_his_streak(tmp_path):
    def now_and_then(briefing, deadline_s):
        if briefing.turn in (2, 3, 5, 6):
            raise RuntimeError("boom")
        return LeaderResult(orders={"paper": "Fine."})

    run_dir = new_run(tmp_path, turns=7)
    manifest, _ = play(run_dir, adviser=StubAdviser(now_and_then))
    assert manifest["status"] == "finished"


def test_advisers_are_checked_after_leaders_and_generals(tmp_path):
    def plan(turn):
        if turn == 1:
            return leader_orders(command=[advise(), item("Voss", ["u1"], "Hold.")])
        raise RuntimeError(f"leader boom on {turn}")

    class Failing(StubLeader):
        def take_turn(self, briefing, deadline_s):
            return LeaderResult(orders=plan(briefing.turn))

    run_dir = new_run(tmp_path, turns=8)
    manifest = run_game(run_dir, {A: Failing(), B: StubLeader()},
                        generals={A: staff(behave=failing), B: staff()},
                        advisers={A: StubAdviser(failing), B: StubAdviser()})
    assert manifest["latest_turn"] == 4
    assert manifest["abort_reason"].startswith("ardenia's leader failed 3 turns")

    # Generals before advisers.
    run_dir = new_run(tmp_path, "second", turns=8)
    manifest = run_game(run_dir, {A: StubLeader(plan_with_general), B: StubLeader()},
                        generals={A: staff(behave=failing), B: staff()},
                        advisers={A: StubAdviser(failing), B: StubAdviser()})
    assert manifest["latest_turn"] == 4
    assert manifest["abort_reason"].startswith("ardenia's general Voss (g1) failed 3 turns")


def plan_with_general(turn):
    return leader_orders(command=[advise(), item("Voss", ["u1"], "Hold.")]) if turn == 1 \
        else leader_orders()


# ---------------------------------------------------------------------------
# Determinism and resume
# ---------------------------------------------------------------------------

def changing_plan(turn):
    """Appoint, change the question, dismiss and appoint again."""
    if turn == 1:
        return leader_orders(command=[advise(), item("Voss", ["u1"], "Hold.")])
    if turn == 3:
        return leader_orders(command=[advise("Can r05 be taken?")])
    if turn == 4:
        return leader_orders(command=[dismiss_adviser(), advise("Who holds r04?")])
    return leader_orders()


def test_the_same_game_twice_writes_the_same_bytes(tmp_path):
    one = new_run(tmp_path, "one", turns=6)
    play(one, changing_plan)
    two = new_run(tmp_path, "two", turns=6)
    play(two, changing_plan)
    assert len(turn_bytes(one)) == 7
    assert turn_bytes(one) == turn_bytes(two)


def test_a_resumed_game_with_an_adviser_equals_one_played_straight_through(tmp_path):
    straight = new_run(tmp_path, "straight", turns=6)
    play(straight, changing_plan)

    run_dir = new_run(tmp_path, "paused", turns=6)

    def stop_after_three(turn_file):
        if turn_file["turn"] == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        play(run_dir, changing_plan, on_turn=stop_after_three)
    assert run_dir.read_manifest()["status"] == "aborted"
    # A fresh adviser object: the state holds the adviser, the last record his paper.
    manifest, adviser = play(run_dir, changing_plan)
    assert manifest["status"] == "finished"
    assert adviser.calls == [4, 5, 6]
    assert adviser.briefings[4].situation["adviser"]["last"]["paper"] == "Paper of turn 3."
    assert turn_bytes(run_dir) == turn_bytes(straight)


def test_a_stage_a_run_resumes_and_finishes_with_no_adviser(tmp_path):
    run_dir = new_run(tmp_path, "stagea", turns=4, seats=())

    def stop_after_two(turn_file):
        if turn_file["turn"] == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {A: StubLeader(), B: StubLeader()},
                 generals={A: staff(), B: staff()}, on_turn=stop_after_two)
    manifest = run_game(run_dir, {A: StubLeader(), B: StubLeader()},
                        generals={A: staff(), B: staff()})
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 4
    for turn_file in turns(run_dir)[1:]:
        assert "advisers" not in turn_file["record"]
        assert all("adviser" not in nation for nation in turn_file["state"]["nations"].values())


def test_the_seat_key_is_the_word_adviser():
    assert ADVISER_SEAT == "adviser"
