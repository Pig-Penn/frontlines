"""The runner with generals (docs/contracts.md 17.10), through ``run_game``.

Stub leaders and stub generals stand in for models: the leaders appoint,
overrule and release by a fixed plan, and the generals hold their own units
and report. The map is a small generated one (``generate_map(5, 8)``):
Ardenia has u1 to u4, Valmark u5 to u8, and nobody moves, so no unit dies.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from frontlines import runner
from frontlines.leaders.base import LeaderResult
from frontlines.mapgen import generate_map
from frontlines.model import Catalog, Settings, load_default_catalog
from frontlines.runner import create_run, run_game
from frontlines.storage import RunDir

A, B = "ardenia", "valmark"
ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
TURTLE = {"kind": "scripted", "strategy": "turtle"}
STUB_SPEC = {"kind": "scripted", "strategy": "balanced"}   # only stored; stubs play


# ---------------------------------------------------------------------------
# Stand-ins
# ---------------------------------------------------------------------------

def item(general, unit_ids=(), directive=None, action="assign") -> dict:
    return {"general": general, "action": action, "unit_ids": list(unit_ids),
            "directive": directive}


def leader_orders(unit_orders=(), command=(), commentary="") -> dict:
    return {"unit_orders": list(unit_orders), "builds": [], "command": list(command),
            "commentary": commentary}


class StubLeader:
    """A leader seat: ``plan(turn)`` gives its raw orders (or a LeaderResult)."""

    kind = "stub"
    model = "stub-leader"

    def __init__(self, plan=None):
        self.plan = plan or (lambda turn: leader_orders())
        self.briefings: dict[int, object] = {}

    def take_turn(self, briefing, deadline_s):
        self.briefings[briefing.turn] = briefing
        out = self.plan(briefing.turn)
        return out if isinstance(out, LeaderResult) else LeaderResult(orders=out)


class StubGeneral:
    """A general seat. By default holds every unit of his and reports it;
    ``behave(briefing, deadline_s)`` may return anything instead (or raise)."""

    kind = "stub"
    model = "stub-1"

    def __init__(self, behave=None):
        self.behave = behave
        self.calls: list[tuple[int, str]] = []          # (turn, general id)
        self.threads: list[str] = []
        self.deadlines: list[float] = []
        self._lock = threading.Lock()

    def take_turn(self, briefing, deadline_s):
        with self._lock:
            self.calls.append((briefing.turn, briefing.general_id))
            self.threads.append(threading.current_thread().name)
            self.deadlines.append(deadline_s)
        if self.behave is not None:
            return self.behave(briefing, deadline_s)
        return LeaderResult(orders=hold_all(briefing))


def hold_all(briefing) -> dict:
    mine = [unit["id"] for unit in briefing.situation["my_units"]]
    name = briefing.situation["general"]["name"]
    return {"unit_orders": [{"unit_ids": mine, "action": "hold", "target": None}],
            "report": f"{name} holds {len(mine)}."}


def staff(count: int = 3, behave=None) -> list[StubGeneral]:
    return [StubGeneral(behave) for _ in range(count)]


def ardenia_plan(turn: int) -> dict:
    """Turn 1: appoint Voss (u1, u2) and Kern (u3). Turn 2: overrule Voss on
    u1. Turn 3: take u3 back from Kern, who retires. Turn 4: appoint Brand
    (u3), who takes Kern's free slot."""
    if turn == 1:
        return leader_orders(command=[item("Voss", ["u1", "u2"], "Hold r02."),
                                      item("Kern", ["u3"], "Hold.")])
    if turn == 2:
        return leader_orders(unit_orders=[{"unit_ids": ["u1"], "action": "hold",
                                           "target": None}])
    if turn == 3:
        return leader_orders(command=[item(None, ["u3"])])
    if turn == 4:
        return leader_orders(command=[item("Brand", ["u3"], "Hold.")])
    return leader_orders()


def calm_catalog(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


def settings(turns: int = 5, deadline: float = 2.0, paid=(), nations=(A, B), **more) -> Settings:
    return Settings(seed=5, max_turns=turns, deadline_s=deadline, command=True,
                    command_nations=tuple(nations), command_paid=tuple(paid), **more)


def new_run(root: Path, name: str = "game", catalog: Catalog | None = None,
            **kwargs) -> RunDir:
    chosen = settings(**kwargs)
    game_map = generate_map(5, 8)
    assert [nation.id for nation in game_map.nations] == [A, B]
    return create_run(root, name, game_map, catalog or load_default_catalog(), chosen,
                      {A: TURTLE, B: TURTLE},
                      {nation_id: STUB_SPEC for nation_id in chosen.command_nations})


def turns(run_dir: RunDir) -> list[dict]:
    latest = run_dir.read_manifest()["latest_turn"]
    return [run_dir.read_turn(turn) for turn in range(latest + 1)]


def events(turn_file: dict, *types: str) -> list[dict]:
    return [event for event in turn_file["record"]["events"] if event["type"] in types]


# ---------------------------------------------------------------------------
# create_run
# ---------------------------------------------------------------------------

def test_create_run_writes_the_generals_spec_of_each_nation_with_a_staff(tmp_path):
    run_dir = new_run(tmp_path, nations=(A,), paid=(A,))
    manifest = run_dir.read_manifest()
    assert manifest["settings"]["command"] is True
    assert manifest["settings"]["command_nations"] == [A]
    assert manifest["settings"]["command_paid"] == [A]
    first, second = manifest["nations"]
    assert first["generals"] == STUB_SPEC
    assert "generals" not in second
    turn0 = run_dir.read_turn(0)
    assert turn0["state"]["nations"][A]["generals"] == {}
    assert "generals" not in turn0["state"]["nations"][B]


@pytest.mark.parametrize("given", [
    {}, None, {A: STUB_SPEC}, {A: STUB_SPEC, B: STUB_SPEC, "nobody": STUB_SPEC},
    {A: STUB_SPEC, B: "scripted:turtle"}, [STUB_SPEC]])
def test_create_run_refuses_general_specs_that_do_not_fit_the_staff(tmp_path, given):
    game_map = generate_map(5, 8)
    with pytest.raises(ValueError):
        create_run(tmp_path, "game", game_map, load_default_catalog(), settings(),
                   {A: TURTLE, B: TURTLE}, given)
    assert not (tmp_path / "game").exists()


def test_create_run_with_command_off_takes_no_general_specs(tmp_path):
    game_map = generate_map(5, 8)
    with pytest.raises(ValueError):
        create_run(tmp_path, "game", game_map, load_default_catalog(), Settings(seed=5),
                   {A: TURTLE, B: TURTLE}, {A: STUB_SPEC})
    run_dir = create_run(tmp_path, "off", game_map, load_default_catalog(), Settings(seed=5),
                         {A: TURTLE, B: TURTLE}, {})
    assert all("generals" not in nation for nation in run_dir.read_manifest()["nations"])


# ---------------------------------------------------------------------------
# run_game's generals argument
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("generals", [
    None, {A: staff()}, {A: staff(), B: staff(2)}, {A: staff(), B: "x"}])
def test_run_game_needs_enough_general_objects_for_each_staff(tmp_path, generals):
    run_dir = new_run(tmp_path)
    with pytest.raises(ValueError, match="leader objects"):
        run_game(run_dir, {A: StubLeader(), B: StubLeader()}, generals=generals)
    assert run_dir.read_manifest()["latest_turn"] == 0


def test_a_nation_without_a_staff_needs_no_general_objects(tmp_path):
    run_dir = new_run(tmp_path, turns=2, nations=(A,))
    manifest = run_game(run_dir, {A: StubLeader(), B: StubLeader()}, generals={A: staff()})
    assert manifest["status"] == "finished"
    assert run_dir.read_turn(2)["record"]["generals"] == {A: {}, B: {}}


def test_more_objects_than_the_limit_are_fine(tmp_path):
    run_dir = new_run(tmp_path, turns=1)
    manifest = run_game(run_dir, {A: StubLeader(), B: StubLeader()},
                        generals={A: staff(5), B: staff(4)})
    assert manifest["status"] == "finished"


def test_with_command_off_the_generals_argument_is_not_read(tmp_path):
    game_map = generate_map(5, 8)
    run_dir = create_run(tmp_path, "off", game_map, load_default_catalog(),
                         Settings(seed=5, max_turns=2), {A: TURTLE, B: TURTLE})
    manifest = run_game(run_dir, {A: StubLeader(), B: StubLeader()}, generals="not read")
    assert manifest["status"] == "finished"
    for turn_file in turns(run_dir)[1:]:
        assert "generals" not in turn_file["record"]


# ---------------------------------------------------------------------------
# A whole game with stub generals
# ---------------------------------------------------------------------------

def play_staff_game(tmp_path, name="game", **kwargs):
    run_dir = new_run(tmp_path, name, **kwargs)
    leaders = {A: StubLeader(ardenia_plan), B: StubLeader()}
    generals = {A: staff(), B: staff()}
    manifest = run_game(run_dir, leaders, generals=generals)
    return run_dir, manifest, leaders, generals


def test_generals_are_appointed_called_overruled_and_retired(tmp_path):
    run_dir, manifest, leaders, generals = play_staff_game(tmp_path)
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 5
    files = turns(run_dir)

    # Turn 1: nobody had a general when it began; the leader appoints two.
    one = files[1]
    assert one["record"]["generals"] == {A: {}, B: {}}
    appointed = events(one, "general_appointed")
    assert [(e["general"], e["name"], e["units"]) for e in appointed] == [
        ("g1", "Voss", ["u1", "u2"]), ("g2", "Kern", ["u3"])]
    assert one["record"]["orders"][A]["command"][0]["general"] == "Voss"

    # Turn 2: both are asked, answer and are recorded in the pinned shape.
    two = files[2]
    staff_two = two["record"]["generals"]
    assert staff_two[B] == {}
    assert list(staff_two[A]) == ["g1", "g2"]
    assert staff_two[A]["g1"] == {
        "name": "Voss", "kind": "stub", "model": "stub-1", "units": ["u1", "u2"],
        "orders": {"unit_orders": [{"unit_ids": ["u1", "u2"], "action": "hold",
                                    "target": None}],
                   "report": "Voss holds 2."},
        "report": "Voss holds 2.", "rejections": [],
        "missed_deadline": False, "miss_reason": None, "latency_s": 0.0,
        "usage": ZERO_USAGE, "cost_usd": 0.0}
    assert staff_two[A]["g2"]["units"] == ["u3"]
    # His orders were applied, except where the leader overruled him.
    by_general = [e for e in events(two, "order_set") if e.get("general")]
    assert {e["general"] for e in by_general} == {"g1", "g2"}
    assert events(two, "overruled") == [
        {"type": "overruled", "nation": A, "general": "g1", "units": ["u1"]}]

    # Turn 3: Kern began it with u3 and is recorded; he loses it and retires.
    three = files[3]
    assert three["record"]["generals"][A]["g2"]["units"] == ["u3"]
    assert [e["general"] for e in events(three, "general_retired")] == ["g2"]
    assert "g2" not in three["state"]["nations"][A]["generals"]

    # Turn 4: only Voss is left; Brand is appointed.
    four = files[4]
    assert list(four["record"]["generals"][A]) == ["g1"]
    assert [e["general"] for e in events(four, "general_appointed")] == ["g3"]

    # Turn 5: Brand is asked too.
    assert list(files[5]["record"]["generals"][A]) == ["g1", "g3"]

    # The leaders saw the leader's briefing, the generals a general's.
    assert leaders[A].briefings[2].role == "leader"
    assert [g["id"] for g in leaders[A].briefings[2].situation["generals"]] == ["g1", "g2"]

    # Slots: Voss on the first object for good; Kern on the second; Brand
    # takes the lowest index free once Kern is gone, the second again.
    first, second, third = generals[A]
    assert first.calls == [(2, "g1"), (3, "g1"), (4, "g1"), (5, "g1")]
    assert second.calls == [(2, "g2"), (3, "g2"), (5, "g3")]
    assert third.calls == []
    assert all(not general.calls for general in generals[B])
    # One thread per seat, named after it, and the turn's deadline.
    assert set(first.threads) == {"frontlines-general-ardenia-g1"}
    assert second.threads[-1] == "frontlines-general-ardenia-g3"
    assert set(first.deadlines) == {2.0}


def test_generals_briefings_are_a_generals(tmp_path):
    run_dir = new_run(tmp_path, turns=2)
    seen = []

    def look(briefing, deadline_s):
        seen.append((briefing.role, briefing.general_id, briefing.static.get("role"),
                     briefing.situation["general"]["id"],
                     sorted(u["id"] for u in briefing.situation["my_units"])))
        return LeaderResult(orders=hold_all(briefing))

    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
             generals={A: staff(behave=look), B: staff()})
    assert sorted(seen) == [("general", "g1", "general", "g1", ["u1", "u2"]),
                            ("general", "g2", "general", "g2", ["u3"])]


def test_a_leaders_miss_does_not_stop_its_generals_orders(tmp_path):
    def plan(turn):
        if turn == 1:
            return ardenia_plan(1)
        return LeaderResult(orders=None, missed_deadline=True, miss_reason="refusal")

    run_dir = new_run(tmp_path, turns=2)
    run_game(run_dir, {A: StubLeader(plan), B: StubLeader()},
             generals={A: staff(), B: staff()})
    two = run_dir.read_turn(2)
    assert two["record"]["leaders"][A]["missed_deadline"] is True
    assert {e["general"] for e in events(two, "order_set") if e.get("nation") == A} == {
        "g1", "g2"}


def test_a_general_who_misses_leaves_his_units_their_orders(tmp_path):
    def refuse(briefing, deadline_s):
        return LeaderResult(orders=hold_all(briefing), missed_deadline=True,
                            miss_reason="invalid_output", latency_s=0.4, cost_usd=0.002)

    run_dir = new_run(tmp_path, turns=2)
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
             generals={A: staff(behave=refuse), B: staff()})
    two = run_dir.read_turn(2)
    entry = two["record"]["generals"][A]["g1"]
    assert (entry["missed_deadline"], entry["miss_reason"], entry["orders"],
            entry["report"], entry["latency_s"], entry["cost_usd"]) == (
        True, "invalid_output", None, "", 0.4, 0.002)
    assert not [e for e in events(two, "order_set") if e.get("general")]


def test_a_generals_rejected_orders_are_kept_on_his_entry(tmp_path):
    def stray(briefing, deadline_s):
        return LeaderResult(orders={"unit_orders": [{"unit_ids": ["u4", "u5"],
                                                     "action": "hold", "target": None}],
                                    "report": 7, "builds": [{"unit_type": "infantry"}]})

    run_dir = new_run(tmp_path, turns=2)
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
             generals={A: staff(behave=stray), B: staff()})
    two = run_dir.read_turn(2)
    entry = two["record"]["generals"][A]["g1"]
    assert entry["missed_deadline"] is False
    assert entry["orders"]["report"] == 7 and entry["report"] == ""
    reasons = [rejection["reason"] for rejection in entry["rejections"]]
    assert "u4 is not under your command" in reasons
    assert "u5 is not one of your units" in reasons
    assert any(reason.startswith("report must be a string") for reason in reasons)
    assert any('"builds" was ignored' in reason for reason in reasons)
    assert two["record"]["rejections"][A] == []          # the leader's own stay apart


def test_a_general_whose_check_raises_gets_the_one_rejection(tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("checker broke")

    monkeypatch.setattr(runner, "validate_general_orders", broken)
    run_dir = new_run(tmp_path, turns=2)
    manifest = run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                        generals={A: staff(), B: staff()})
    assert manifest["status"] == "finished"
    entry = run_dir.read_turn(2)["record"]["generals"][A]["g1"]
    assert entry["missed_deadline"] is False and entry["report"] == ""
    assert entry["orders"] is not None
    assert entry["rejections"] == [{
        "order": {"orders": "..."},
        "reason": "your orders could not be checked and nothing was applied "
                  "(RuntimeError: checker broke)"}]


@pytest.mark.parametrize("behave, reason", [
    (lambda briefing, deadline_s: "orders", "error: TypeError: take_turn returned str, "
                                            "not a LeaderResult"),
    (lambda briefing, deadline_s: 1 / 0, "error: ZeroDivisionError: division by zero"),
])
def test_a_general_that_raises_or_returns_junk_misses_with_an_error(tmp_path, behave, reason):
    run_dir = new_run(tmp_path, turns=2)
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
             generals={A: staff(behave=behave), B: staff()})
    entry = run_dir.read_turn(2)["record"]["generals"][A]["g1"]
    assert (entry["missed_deadline"], entry["miss_reason"], entry["orders"]) == (
        True, reason, None)


# ---------------------------------------------------------------------------
# Upkeep and unpaid generals
# ---------------------------------------------------------------------------

def test_an_unpaid_general_is_not_called_and_has_an_unpaid_entry(tmp_path):
    run_dir = new_run(tmp_path, turns=3, paid=(A,),
                      catalog=calm_catalog(general_upkeep=1000))
    generals = {A: staff(), B: staff()}
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()}, generals=generals)
    two = run_dir.read_turn(2)
    for general_id, name, units in (("g1", "Voss", ["u1", "u2"]), ("g2", "Kern", ["u3"])):
        assert two["record"]["generals"][A][general_id] == {
            "name": name, "kind": "stub", "model": "stub-1", "units": units,
            "orders": None, "report": "", "rejections": [],
            "missed_deadline": True, "miss_reason": "unpaid", "latency_s": 0.0,
            "usage": ZERO_USAGE, "cost_usd": 0.0}
    assert [e["general"] for e in events(two, "general_unpaid")] == ["g1", "g2"]
    assert events(two, "command_upkeep") == []
    assert all(not general.calls for general in generals[A])


def test_the_oldest_generals_are_paid_first(tmp_path):
    run_dir = new_run(tmp_path, turns=2, paid=(A,), catalog=calm_catalog(general_upkeep=20))
    generals = {A: staff(), B: staff()}
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()}, generals=generals)
    points = run_dir.read_turn(1)["state"]["nations"][A]["production_points"]
    assert points // 20 == 1          # the world this test needs: one general paid
    two = run_dir.read_turn(2)
    assert events(two, "command_upkeep") == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1"], "cost": 20}]
    assert [e["general"] for e in events(two, "general_unpaid")] == ["g2"]
    staff_two = two["record"]["generals"][A]
    assert staff_two["g1"]["missed_deadline"] is False
    assert staff_two["g2"]["miss_reason"] == "unpaid"
    assert generals[A][0].calls == [(2, "g1")] and generals[A][1].calls == []


def test_free_generals_are_all_called(tmp_path):
    run_dir = new_run(tmp_path, turns=2, catalog=calm_catalog(general_upkeep=1000))
    generals = {A: staff(), B: staff()}
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()}, generals=generals)
    two = run_dir.read_turn(2)
    assert events(two, "command_upkeep", "general_unpaid") == []
    assert [general.calls for general in generals[A]] == [[(2, "g1")], [(2, "g2")], []]


# ---------------------------------------------------------------------------
# Money
# ---------------------------------------------------------------------------

def spending(cost: float, tokens: int):
    def behave(briefing, deadline_s):
        return LeaderResult(orders=hold_all(briefing), cost_usd=cost, latency_s=0.5,
                            usage=dict(ZERO_USAGE, input_tokens=tokens, output_tokens=1))
    return behave


def test_a_generals_spend_counts_in_his_nations_totals(tmp_path):
    run_dir = new_run(tmp_path, turns=3)
    manifest = run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                        generals={A: staff(behave=spending(0.01, 100)), B: staff()})
    # Two generals on turns 2 and 3, Kern on both (he retires at the end of 3).
    row = manifest["totals"]["by_nation"][A]
    assert row["cost_usd"] == pytest.approx(0.04)
    assert (row["input_tokens"], row["output_tokens"]) == (400, 4)
    assert manifest["totals"]["by_nation"][B]["cost_usd"] == 0.0
    assert manifest["totals"]["cost_usd"] == pytest.approx(0.04)
    entry = run_dir.read_turn(2)["record"]["generals"][A]["g1"]
    assert entry["cost_usd"] == 0.01 and entry["usage"]["input_tokens"] == 100
    assert "late_cost_usd" not in run_dir.read_turn(2)["record"]["leaders"][A]


def test_the_cost_limit_counts_the_generals(tmp_path):
    run_dir = new_run(tmp_path, turns=5)
    manifest = run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                        generals={A: staff(behave=spending(0.01, 1)), B: staff()},
                        max_cost_usd=0.015)
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 2
    assert "over the limit" in manifest["abort_reason"]


def test_a_generals_late_spend_goes_to_his_leaders_next_record(tmp_path):
    def slow_on_two(briefing, deadline_s):
        if briefing.turn == 2 and briefing.general_id == "g1":
            time.sleep(1.3)
            return LeaderResult(orders=hold_all(briefing), cost_usd=0.05, latency_s=1.3,
                                usage=dict(ZERO_USAGE, input_tokens=500))
        return LeaderResult(orders=hold_all(briefing))

    # Turn 3's call waits for the late one (at most 0.3 s of its 1 s), which
    # leaves room for a loaded machine.
    run_dir = new_run(tmp_path, turns=3, deadline=1.0)
    manifest = run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                        generals={A: staff(behave=slow_on_two), B: staff()})
    two = run_dir.read_turn(2)["record"]
    entry = two["generals"][A]["g1"]
    assert (entry["missed_deadline"], entry["miss_reason"], entry["latency_s"],
            entry["cost_usd"], entry["orders"]) == (True, "timeout", 1.0, 0.0, None)
    assert "late_cost_usd" not in two["leaders"][A]
    # Turn 3 asks the same object again: its call waits for the late one, so
    # the spend is in hand when turn 3 is recorded.
    three = run_dir.read_turn(3)["record"]
    assert three["leaders"][A]["late_cost_usd"] == 0.05
    assert three["leaders"][A]["cost_usd"] == 0.05
    assert three["leaders"][A]["usage"]["input_tokens"] == 500
    assert three["generals"][A]["g1"]["missed_deadline"] is False
    assert "late_cost_usd" not in three["leaders"][B]
    assert manifest["totals"]["by_nation"][A]["cost_usd"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# Three errors in a row
# ---------------------------------------------------------------------------

def failing(briefing, deadline_s):
    raise RuntimeError(f"boom on {briefing.turn}")


def test_a_general_who_keeps_failing_stops_the_run(tmp_path):
    run_dir = new_run(tmp_path, turns=8)
    manifest = run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                        generals={A: staff(behave=failing), B: staff()})
    # Voss and Kern both fail on turns 2 to 4; the seats are checked in id order.
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 4
    assert manifest["abort_reason"] == (
        "ardenia's general Voss (g1) failed 3 turns in a row; the last reason was: "
        "error: RuntimeError: boom on 4")


def test_a_turn_a_general_is_not_called_neither_adds_to_his_streak_nor_clears_it(
        tmp_path, monkeypatch):
    real = runner.payable

    def payable(state, catalog, settings, nation_id):
        called = real(state, catalog, settings, nation_id)
        return [] if state.turn == 2 else called        # nobody is paid on turn 3

    monkeypatch.setattr(runner, "payable", payable)

    def plan(turn):
        return leader_orders(command=[item("Voss", ["u1"], "Hold.")]) if turn == 1 \
            else leader_orders()

    run_dir = new_run(tmp_path, turns=8)
    manifest = run_game(run_dir, {A: StubLeader(plan), B: StubLeader()},
                        generals={A: staff(behave=failing), B: staff()})
    reasons = [run_dir.read_turn(turn)["record"]["generals"][A]["g1"]["miss_reason"]
               for turn in range(2, manifest["latest_turn"] + 1)]
    assert reasons == ["error: RuntimeError: boom on 2", "unpaid",
                       "error: RuntimeError: boom on 4", "error: RuntimeError: boom on 5"]
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 5
    assert manifest["abort_reason"].startswith("ardenia's general Voss (g1) failed 3 turns")


def test_a_general_who_recovers_clears_his_streak(tmp_path):
    def now_and_then(briefing, deadline_s):
        if briefing.turn in (2, 3, 5, 6):
            raise RuntimeError("boom")
        return LeaderResult(orders=hold_all(briefing))

    def plan(turn):
        return leader_orders(command=[item("Voss", ["u1"], "Hold.")]) if turn == 1 \
            else leader_orders()

    run_dir = new_run(tmp_path, turns=7)
    manifest = run_game(run_dir, {A: StubLeader(plan), B: StubLeader()},
                        generals={A: staff(behave=now_and_then), B: staff()})
    assert manifest["status"] == "finished"


# ---------------------------------------------------------------------------
# Determinism and resume
# ---------------------------------------------------------------------------

def turn_bytes(run_dir: RunDir) -> list[bytes]:
    return [path.read_bytes() for path in sorted(run_dir.turns_path.iterdir())]


def test_the_same_game_twice_writes_the_same_bytes(tmp_path):
    one, *_ = play_staff_game(tmp_path, "one")
    two, *_ = play_staff_game(tmp_path, "two")
    assert len(turn_bytes(one)) == 6
    assert turn_bytes(one) == turn_bytes(two)


def test_a_resumed_game_equals_one_played_straight_through(tmp_path):
    straight, *_ = play_staff_game(tmp_path, "straight")

    run_dir = new_run(tmp_path, "paused")

    def stop_after_three(turn_file):
        if turn_file["turn"] == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                 on_turn=stop_after_three, generals={A: staff(), B: staff()})
    assert run_dir.read_manifest()["status"] == "aborted"
    # Fresh objects, in another order of use: the generals in the state take
    # the indexes in id order (Voss, the only one left, the first).
    generals = {A: staff(), B: staff()}
    manifest = run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                        generals=generals)
    assert manifest["status"] == "finished"
    assert generals[A][0].calls == [(4, "g1"), (5, "g1")]
    assert generals[A][1].calls == [(5, "g3")]
    assert turn_bytes(run_dir) == turn_bytes(straight)


def test_resume_seats_the_generals_of_the_state_in_id_order(tmp_path):
    run_dir = new_run(tmp_path, "paused", turns=3)

    def stop_after_one(turn_file):
        if turn_file["turn"] == 1:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()},
                 on_turn=stop_after_one, generals={A: staff(), B: staff()})
    generals = {A: staff(), B: staff()}
    run_game(run_dir, {A: StubLeader(ardenia_plan), B: StubLeader()}, generals=generals)
    assert [general.calls for general in generals[A]] == [
        [(2, "g1"), (3, "g1")], [(2, "g2"), (3, "g2")], []]


def test_turn_files_with_generals_round_trip(tmp_path):
    run_dir, manifest, *_ = play_staff_game(tmp_path)
    for path in sorted(run_dir.turns_path.iterdir()):
        text = path.read_text(encoding="utf-8")
        assert json.loads(text) == json.loads(json.dumps(json.loads(text)))
    units = run_dir.read_turn(5)["state"]["units"]
    assert {u["id"]: u.get("general") for u in units if u["nation"] == A} == {
        "u1": "g1", "u2": "g1", "u3": "g3", "u4": None}
