"""Tests for frontlines/runner.py (docs/contracts.md sections 3.3, 3.4, 6.9).

Fake leaders stand in for a model: they sleep, raise, return junk or report
made-up usage. Deadlines in these tests are short but never below 0.3s, so a
scripted opponent on a busy machine does not time out by accident.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import pytest

from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.mapgen import generate_map
from frontlines.model import GameState, Settings, load_default_catalog
from frontlines.runner import create_run, json_safe, run_game
from frontlines.setup import initial_state
from frontlines.storage import RunDir, make_turn_file, read_json

A, B = "ardenia", "valmark"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"
ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def new_run(root: Path, name: str = "game", seed: int = 5, regions: int = 8, turns: int = 6,
            deadline: float = 120.0, a: str = "turtle", b: str = "turtle") -> RunDir:
    game_map = generate_map(seed, regions)
    assert [nation.id for nation in game_map.nations] == [A, B]
    settings = Settings(seed=seed, max_turns=turns, deadline_s=deadline)
    specs = {A: {"kind": "scripted", "strategy": a}, B: {"kind": "scripted", "strategy": b}}
    return create_run(root, name, game_map, load_default_catalog(), settings, specs)


def scripted_leaders(run_dir: RunDir) -> dict:
    manifest = run_dir.read_manifest()
    seed = manifest["settings"]["seed"]
    return {nation["id"]: make_leader(nation["leader"], nation["id"], seed)
            for nation in manifest["nations"]}


def hold(commentary: str = "holding", **fields) -> LeaderResult:
    return LeaderResult(orders={"unit_orders": [], "builds": [], "commentary": commentary},
                        **fields)


class FakeLeader:
    """Calls ``fn(briefing, deadline_s)`` each turn and keeps notes."""

    kind = "fake"
    model = "fake-1"

    def __init__(self, fn=None):
        self.fn = fn or (lambda briefing, deadline_s: hold())
        self.turns: list[int] = []
        self.deadlines: list[float] = []
        self.briefings: dict[int, object] = {}
        self.active = 0
        self.most_active = 0
        self._lock = threading.Lock()

    def take_turn(self, briefing, deadline_s):
        with self._lock:
            self.turns.append(briefing.turn)
            self.deadlines.append(deadline_s)
            self.briefings[briefing.turn] = briefing
            self.active += 1
            self.most_active = max(self.most_active, self.active)
        try:
            return self.fn(briefing, deadline_s)
        finally:
            with self._lock:
                self.active -= 1


def turn_files(run_dir: RunDir) -> list[Path]:
    return sorted(run_dir.turns_path.glob("turn_*.json"))


def all_turns(run_dir: RunDir) -> list[dict]:
    return [read_json(path) for path in turn_files(run_dir)]


def strict_loads(text: str):
    def refuse(name):
        raise AssertionError(f"not strict JSON: {name}")
    return json.loads(text, parse_constant=refuse)


def leader_record(run_dir: RunDir, turn: int, nation_id: str) -> dict:
    return run_dir.read_turn(turn)["record"]["leaders"][nation_id]


# ---------------------------------------------------------------------------
# create_run
# ---------------------------------------------------------------------------

def test_create_run_writes_manifest_map_catalog_and_turn_zero(tmp_path):
    game_map = generate_map(5, 8)
    catalog = load_default_catalog()
    settings = Settings(seed=5, max_turns=9, unit_cap=30, deadline_s=45.0)
    specs = {A: {"kind": "scripted", "strategy": "aggressor"},
             B: {"kind": "claude", "model": "claude-haiku-5-5"}}
    run_dir = create_run(tmp_path / "runs", "first", game_map, catalog, settings, specs)

    assert run_dir.path == tmp_path / "runs" / "first"
    manifest = run_dir.read_manifest()
    created = manifest.pop("created")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", created)
    assert manifest == {
        "format": "frontlines.run", "version": 1, "run_id": "first",
        "settings": settings.to_dict(),
        "nations": [
            {"id": A, "name": "Ardenia", "color": game_map.nation(A).color, "leader": specs[A]},
            {"id": B, "name": "Valmark", "color": game_map.nation(B).color, "leader": specs[B]},
        ],
        "status": "running", "latest_turn": 0, "outcome": None,
        "totals": {"cost_usd": 0.0, "by_nation": {
            A: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0},
            B: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0}}},
    }
    assert read_json(run_dir.map_path) == game_map.to_dict()
    assert read_json(run_dir.catalog_path) == catalog.to_dict()
    assert [path.name for path in turn_files(run_dir)] == ["turn_0000.json"]
    assert run_dir.read_turn(0) == make_turn_file(
        initial_state(game_map, catalog, settings), None)
    assert Settings.from_dict(run_dir.read_manifest()["settings"]) == settings


def test_manifest_and_turn_file_have_the_fixtures_shape(tmp_path):
    """The viewer was built against tests/fixtures/sample_run."""
    run_dir = new_run(tmp_path, turns=3)
    manifest = run_game(run_dir, scripted_leaders(run_dir))
    wanted = read_json(FIXTURE / "run.json")
    assert set(manifest) == set(wanted)
    assert set(manifest["settings"]) == set(wanted["settings"])
    assert set(manifest["totals"]) == set(wanted["totals"])
    assert set(manifest["totals"]["by_nation"][A]) == set(wanted["totals"]["by_nation"][A])
    assert set(manifest["nations"][0]) == set(wanted["nations"][0])
    assert set(manifest["outcome"]) == set(wanted["outcome"])

    wanted_turn = read_json(FIXTURE / "turns" / "turn_0001.json")
    turn = run_dir.read_turn(1)
    assert set(turn) == set(wanted_turn)
    assert set(turn["state"]) == set(wanted_turn["state"])
    assert set(turn["record"]) == set(wanted_turn["record"])
    assert set(turn["record"]["leaders"][A]) == set(wanted_turn["record"]["leaders"][A])
    assert set(turn["record"]["leaders"][A]["usage"]) == set(
        wanted_turn["record"]["leaders"][A]["usage"])
    assert turn["beliefs"] == {}


def test_create_run_refuses_an_existing_run(tmp_path):
    run_dir = new_run(tmp_path, "twice")
    before = run_dir.manifest_path.read_bytes()
    with pytest.raises(FileExistsError):
        new_run(tmp_path, "twice", seed=6)
    assert run_dir.manifest_path.read_bytes() == before


def test_create_run_leaves_nothing_behind_when_the_game_cannot_start(tmp_path):
    game_map = generate_map(5, 8)
    catalog = load_default_catalog()
    specs = {A: {"kind": "scripted", "strategy": "turtle"},
             B: {"kind": "scripted", "strategy": "turtle"}}
    with pytest.raises(ValueError):
        create_run(tmp_path, "bad-date", game_map, catalog,
                   Settings(seed=1, start_date="spring"), specs)
    with pytest.raises(ValueError, match="valmark"):
        create_run(tmp_path, "no-leader", game_map, catalog, Settings(seed=1), {A: specs[A]})
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------
# A plain game
# ---------------------------------------------------------------------------

def test_a_scripted_game_runs_to_the_end(tmp_path):
    run_dir = new_run(tmp_path, seed=3, regions=10, turns=8, a="aggressor", b="balanced")
    seen: list[dict] = []
    manifest = run_game(run_dir, scripted_leaders(run_dir), on_turn=seen.append)

    files = turn_files(run_dir)
    last = len(files) - 1
    assert manifest == run_dir.read_manifest()
    assert manifest["status"] == "finished"
    assert manifest["latest_turn"] == last >= 1
    final = run_dir.read_turn(last)
    assert final["state"]["status"] == "finished"
    assert manifest["outcome"] == final["state"]["outcome"]
    assert manifest["outcome"]["turn"] == last
    assert manifest["totals"] == {"cost_usd": 0.0, "by_nation": {
        A: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0},
        B: {"cost_usd": 0.0, "input_tokens": 0, "output_tokens": 0}}}

    # on_turn got every new turn file, in order, exactly as it is on disk.
    assert [turn["turn"] for turn in seen] == list(range(1, last + 1))
    assert seen == [read_json(path) for path in files[1:]]

    for turn in seen:
        record = turn["record"]
        assert set(record) == {"events", "orders", "rejections", "leaders"}
        assert turn["state"]["turn"] == turn["turn"]
        for nation_id in (A, B):
            entry = record["leaders"][nation_id]
            assert entry["kind"] == "scripted" and entry["model"] is None
            assert entry["missed_deadline"] is False and entry["miss_reason"] is None
            assert entry["latency_s"] == 0.0 and entry["cost_usd"] == 0.0
            assert entry["usage"] == ZERO_USAGE
            assert entry["commentary"] == record["orders"][nation_id]["commentary"] != ""
            assert set(record["orders"][nation_id]) == {"unit_orders", "builds", "commentary"}
            assert record["rejections"][nation_id] == []
    assert any(e["type"] == "battle" for turn in seen for e in turn["record"]["events"])


def test_the_turn_file_is_written_before_the_manifest_names_it(tmp_path, monkeypatch):
    run_dir = new_run(tmp_path, turns=4)
    written = []
    real = RunDir.write_manifest

    def checked(self, manifest):
        assert self.turn_path(manifest["latest_turn"]).is_file()
        written.append((manifest["latest_turn"], manifest["status"]))
        real(self, manifest)

    monkeypatch.setattr(RunDir, "write_manifest", checked)
    run_game(run_dir, scripted_leaders(run_dir))
    assert written == [(1, "running"), (2, "running"), (3, "running"), (4, "finished")]


def test_leaders_see_the_briefing_for_their_turn_and_the_deadline(tmp_path):
    run_dir = new_run(tmp_path, turns=3, deadline=77.0)
    fake = FakeLeader()
    run_game(run_dir, {A: fake, B: scripted_leaders(run_dir)[B]})
    assert fake.turns == [1, 2, 3]
    assert fake.deadlines == [77.0, 77.0, 77.0]
    assert all(briefing.nation_id == A for briefing in fake.briefings.values())
    assert fake.briefings[1].situation["last_turn"] is None
    assert fake.briefings[2].situation["last_turn"]["turn"] == 1
    assert fake.briefings[2].situation["last_turn"]["commentary"] == "holding"
    entry = leader_record(run_dir, 1, A)
    assert (entry["kind"], entry["model"], entry["commentary"]) == ("fake", "fake-1", "holding")


def test_both_leaders_are_asked_at_the_same_time(tmp_path):
    run_dir = new_run(tmp_path, turns=3)
    together = threading.Barrier(2, timeout=5)

    def meet(briefing, deadline_s):
        together.wait()          # raises unless the other leader is in its call too
        return hold()

    run_game(run_dir, {A: FakeLeader(meet), B: FakeLeader(meet)})
    for turn in all_turns(run_dir)[1:]:
        for nation_id in (A, B):
            assert turn["record"]["leaders"][nation_id]["missed_deadline"] is False


def test_a_leader_without_kind_or_model_is_recorded_as_unknown(tmp_path):
    class Bare:
        def take_turn(self, briefing, deadline_s):
            return hold("bare")

    run_dir = new_run(tmp_path, turns=1)
    run_game(run_dir, {A: Bare(), B: FakeLeader()})
    entry = leader_record(run_dir, 1, A)
    assert (entry["kind"], entry["model"], entry["commentary"]) == ("unknown", None, "bare")


def test_commentary_comes_from_the_validated_orders(tmp_path):
    run_dir = new_run(tmp_path, turns=1)
    long = "word " * 200
    run_game(run_dir, {A: FakeLeader(lambda b, d: hold(long)), B: FakeLeader()})
    turn = run_dir.read_turn(1)
    assert turn["record"]["orders"][A]["commentary"] == long       # raw, as sent
    assert turn["record"]["leaders"][A]["commentary"] == long.strip()[:500]


def test_run_game_needs_a_leader_for_every_nation(tmp_path):
    run_dir = new_run(tmp_path)
    with pytest.raises(ValueError, match="valmark"):
        run_game(run_dir, {A: FakeLeader()})
    assert run_dir.read_manifest()["latest_turn"] == 0


# ---------------------------------------------------------------------------
# Deadlines and failures
# ---------------------------------------------------------------------------

def test_a_leader_past_the_deadline_times_out_and_its_late_result_is_ignored(tmp_path):
    run_dir = new_run(tmp_path, turns=6, deadline=0.3)
    capital = run_dir.load_map().nation(A).capital

    def slow_once(briefing, deadline_s):
        if briefing.turn == 1:
            time.sleep(0.8)
            return LeaderResult(
                orders={"unit_orders": [],
                        "builds": [{"unit_type": "infantry", "region": capital, "count": 2}],
                        "commentary": "LATE-MARKER"},
                cost_usd=5.0, latency_s=0.8)
        return hold("on time")

    slow = FakeLeader(slow_once)
    started = time.monotonic()
    manifest = run_game(run_dir, {A: slow, B: scripted_leaders(run_dir)[B]})
    elapsed = time.monotonic() - started

    first = run_dir.read_turn(1)
    assert first["record"]["leaders"][A] == {
        "kind": "fake", "model": "fake-1", "commentary": "",
        "missed_deadline": True, "miss_reason": "timeout", "latency_s": 0.3,
        "usage": ZERO_USAGE, "cost_usd": 0.0}
    assert first["record"]["orders"][A] is None
    assert first["record"]["rejections"][A] == []
    assert not [e for e in first["record"]["events"]
                if e["type"] in ("order_set", "build_started") and e["nation"] == A]
    # The other leader was not held up or penalised.
    assert first["record"]["leaders"][B]["missed_deadline"] is False

    # The game went on to the end, and the late answer never surfaced anywhere.
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 6
    for path in turn_files(run_dir):
        assert "LATE-MARKER" not in path.read_text(encoding="utf-8")
    assert manifest["totals"]["cost_usd"] == 0.0
    assert all(item["nation"] != A for turn in all_turns(run_dir)
               for item in turn["state"]["build_queue"])
    # Once the slow call was over the leader was heard again.
    assert leader_record(run_dir, 6, A)["missed_deadline"] is False
    assert leader_record(run_dir, 6, A)["commentary"] == "on time"
    assert slow.most_active == 1            # never two calls to one leader at once
    assert elapsed < 5


def test_a_leader_that_never_returns_cannot_hang_the_game(tmp_path):
    run_dir = new_run(tmp_path, turns=3, deadline=0.3)
    release = threading.Event()
    stuck = FakeLeader(lambda briefing, deadline_s: release.wait(30) and None)
    try:
        started = time.monotonic()
        manifest = run_game(run_dir, {A: stuck, B: FakeLeader()})
        elapsed = time.monotonic() - started
        assert manifest["status"] == "finished" and manifest["latest_turn"] == 3
        for turn in (1, 2, 3):
            entry = leader_record(run_dir, turn, A)
            assert (entry["missed_deadline"], entry["miss_reason"]) == (True, "timeout")
            assert leader_record(run_dir, turn, B)["missed_deadline"] is False
        assert stuck.turns == [1]           # the stuck call is never doubled up
        assert elapsed < 4
        workers = [t for t in threading.enumerate() if t.name.startswith("frontlines-leader")]
        assert workers and all(t.daemon for t in workers)   # cannot block program exit
    finally:
        release.set()


def test_a_leader_that_raises_misses_the_turn_and_the_game_continues(tmp_path):
    run_dir = new_run(tmp_path, turns=3)

    def explode_on_two(briefing, deadline_s):
        if briefing.turn == 2:
            raise RuntimeError("boom\n  second line")
        return hold()

    manifest = run_game(run_dir, {A: FakeLeader(explode_on_two), B: FakeLeader()})
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 3
    second = run_dir.read_turn(2)
    assert second["record"]["leaders"][A] == {
        "kind": "fake", "model": "fake-1", "commentary": "",
        "missed_deadline": True, "miss_reason": "error: RuntimeError: boom second line",
        "latency_s": 0.0, "usage": ZERO_USAGE, "cost_usd": 0.0}
    assert second["record"]["orders"][A] is None
    assert leader_record(run_dir, 1, A)["missed_deadline"] is False
    assert leader_record(run_dir, 3, A)["missed_deadline"] is False


def test_a_leaders_own_miss_keeps_its_reason_and_its_cost(tmp_path):
    run_dir = new_run(tmp_path, turns=2)
    capital = run_dir.load_map().nation(A).capital

    def refuse(briefing, deadline_s):
        return LeaderResult(
            orders={"unit_orders": [], "commentary": "should not count",
                    "builds": [{"unit_type": "infantry", "region": capital, "count": 1}]},
            missed_deadline=True, miss_reason="refusal", latency_s=2.5, cost_usd=0.25,
            usage={"input_tokens": 900, "output_tokens": 3,
                   "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0})

    manifest = run_game(run_dir, {A: FakeLeader(refuse), B: FakeLeader()})
    first = run_dir.read_turn(1)
    entry = first["record"]["leaders"][A]
    assert (entry["missed_deadline"], entry["miss_reason"]) == (True, "refusal")
    assert (entry["latency_s"], entry["cost_usd"], entry["commentary"]) == (2.5, 0.25, "")
    assert entry["usage"]["input_tokens"] == 900
    assert first["record"]["orders"][A] is None
    assert not [e for e in first["record"]["events"] if e["type"] == "build_started"]
    assert manifest["totals"]["by_nation"][A] == {
        "cost_usd": 0.5, "input_tokens": 1800, "output_tokens": 6}


def test_junk_from_a_leader_is_recorded_and_never_crashes_the_game(tmp_path):
    run_dir = new_run(tmp_path, turns=6)
    state0 = GameState.from_dict(run_dir.read_turn(0)["state"])
    enemy_unit = state0.units_of(B)[0].id
    replies = {
        1: LeaderResult(orders="garbage"),
        2: LeaderResult(orders={"unit_orders": "nope",
                                "builds": [{"unit_type": "dragon", "region": "r01", "count": 1},
                                           7],
                                "commentary": 5}),
        3: {"unit_orders": []},                       # not a LeaderResult at all
        4: LeaderResult(orders=None),                  # nothing submitted, not a miss
        5: LeaderResult(orders=[1, 2, 3]),
        6: LeaderResult(orders={
            "unit_orders": [{"unit_ids": ["u999", enemy_unit, "soldier"], "action": "move",
                             "target": "r01"}],
            "builds": [], "commentary": "trying"}),
    }
    junk = FakeLeader(lambda briefing, deadline_s: replies[briefing.turn])
    manifest = run_game(run_dir, {A: junk, B: scripted_leaders(run_dir)[B]})
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 6

    turns = all_turns(run_dir)
    rejections = {turn["turn"]: turn["record"]["rejections"][A] for turn in turns}
    missed = {turn["turn"]: turn["record"]["leaders"][A]["missed_deadline"] for turn in turns[1:]}
    assert missed == {1: False, 2: False, 3: True, 4: False, 5: False, 6: False}
    assert [len(rejections[n]) for n in range(1, 7)] == [1, 4, 0, 0, 1, 3]
    for found in rejections.values():
        for rejection in found:
            assert set(rejection) == {"order", "reason"}
            assert isinstance(rejection["order"], dict) and rejection["reason"]

    assert turns[1]["record"]["orders"][A] == "garbage"
    assert turns[2]["record"]["orders"][A]["unit_orders"] == "nope"
    assert turns[3]["record"]["orders"][A] is None
    assert turns[3]["record"]["leaders"][A]["miss_reason"] == (
        "error: TypeError: take_turn returned dict, not a LeaderResult")
    assert turns[4]["record"]["orders"][A] is None
    assert turns[4]["record"]["leaders"][A]["miss_reason"] is None
    assert turns[5]["record"]["orders"][A] == [1, 2, 3]
    assert turns[6]["record"]["leaders"][A]["commentary"] == "trying"

    # Nothing junk said was carried out.
    for turn in turns[1:]:
        assert not [e for e in turn["record"]["events"]
                    if e["type"] in ("order_set", "build_started") and e["nation"] == A]
    # The reasons were fed back in the next briefing.
    assert junk.briefings[2].situation["last_turn"]["rejections"] == rejections[1]
    assert junk.briefings[3].situation["last_turn"]["rejections"] == rejections[2]
    assert junk.briefings[4].situation["last_turn"]["missed_deadline"] is True


def test_nan_and_other_unjsonable_orders_still_give_strict_json(tmp_path):
    run_dir = new_run(tmp_path, turns=3)
    capital = run_dir.load_map().nation(A).capital
    nan, inf = float("nan"), float("inf")

    def poison(briefing, deadline_s):
        loop: list = []
        loop.append(loop)
        return LeaderResult(
            orders={
                "unit_orders": [{"unit_ids": ["u1"], "action": "move", "target": nan}],
                "builds": [{"unit_type": "infantry", "region": capital, "count": nan},
                           {"unit_type": "infantry", "region": capital, "count": 1}],
                "commentary": "broken \ud83d text",
                "extra": {1: inf, (1, 2): -inf, None: (1, 2), "set": {3}, "deep": loop,
                          "big": 10 ** 400, "object": object, "nan": nan},
            },
            latency_s=nan, cost_usd=inf,
            usage={"input_tokens": nan, "output_tokens": -5, "cache_read_input_tokens": "many",
                   "cache_creation_input_tokens": 7.9})

    manifest = run_game(run_dir, {A: FakeLeader(poison), B: FakeLeader()})
    assert manifest["status"] == "finished"

    for path in turn_files(run_dir) + [run_dir.manifest_path]:
        text = path.read_bytes().decode("utf-8")       # valid UTF-8
        strict_loads(text)                               # no NaN, Infinity or -Infinity
        assert "NaN" not in text and "Infinity" not in text

    turn = run_dir.read_turn(1)
    raw = turn["record"]["orders"][A]
    assert raw["unit_orders"][0]["target"] == "nan"
    assert raw["builds"][0]["count"] == "nan"
    assert raw["commentary"] == "broken ? text"
    assert raw["extra"]["1"] == "inf" and raw["extra"]["(1, 2)"] == "-inf"
    assert raw["extra"]["null"] == [1, 2] and raw["extra"]["set"] == [3]
    assert raw["extra"]["deep"] == ["..."]
    assert isinstance(raw["extra"]["big"], str) and isinstance(raw["extra"]["object"], str)
    entry = turn["record"]["leaders"][A]
    assert entry["latency_s"] == 0.0 and entry["cost_usd"] == 0.0
    assert entry["usage"] == {"input_tokens": 0, "output_tokens": 0,
                              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 7}
    assert entry["commentary"] == "broken ? text"
    # The good build was still carried out, the bad items were rejected.
    assert [e for e in turn["record"]["events"] if e["type"] == "build_started"] == [
        {"type": "build_started", "nation": A, "unit_type": "infantry", "region": capital,
         "cost": 10}]
    assert len(turn["record"]["rejections"][A]) == 2
    assert manifest["totals"]["cost_usd"] == 0.0


def test_json_safe():
    assert json_safe({"a": [1, 2.5, True, None, "x"]}) == {"a": [1, 2.5, True, None, "x"]}
    assert json_safe((1, float("nan"), float("-inf"))) == [1, "nan", "-inf"]
    assert json_safe({True: 1, 2: 2, 2.5: 3, None: 4}) == {"true": 1, "2": 2, "2.5": 3,
                                                           "null": 4}
    assert json_safe("ok \udc00") == "ok ?"
    assert json_safe({"\ud800": 1}) == {"?": 1}
    deep = current = []
    for _ in range(100):
        current.append([])
        current = current[0]
    text = json.dumps(json_safe(deep), allow_nan=False)
    assert "..." in text and len(text) < 500


# ---------------------------------------------------------------------------
# Totals and the cost limit
# ---------------------------------------------------------------------------

def paying(cost: float, tokens_in: int, tokens_out: int, latency: float = 1.5):
    def take(briefing, deadline_s):
        return hold(cost_usd=cost, latency_s=latency,
                    usage={"input_tokens": tokens_in, "output_tokens": tokens_out,
                           "cache_read_input_tokens": 50, "cache_creation_input_tokens": 5})
    return FakeLeader(take)


def test_manifest_totals_add_up(tmp_path):
    run_dir = new_run(tmp_path, turns=5)
    after_each = []

    def note(turn):
        after_each.append((turn["turn"], run_dir.read_manifest()["totals"]["cost_usd"]))

    manifest = run_game(run_dir, {A: paying(0.0125, 100, 10), B: paying(0.02, 200, 20)},
                        on_turn=note)
    assert manifest["latest_turn"] == 5
    totals = manifest["totals"]
    assert totals["by_nation"][A] == {"cost_usd": pytest.approx(0.0625),
                                      "input_tokens": 500, "output_tokens": 50}
    assert totals["by_nation"][B] == {"cost_usd": pytest.approx(0.1),
                                      "input_tokens": 1000, "output_tokens": 100}
    assert totals["cost_usd"] == pytest.approx(0.1625)
    assert after_each == [(n, pytest.approx(0.0325 * n)) for n in range(1, 6)]

    # The totals are the sums of what the turn files hold.
    records = [turn["record"]["leaders"] for turn in all_turns(run_dir)[1:]]
    for nation_id in (A, B):
        row = totals["by_nation"][nation_id]
        assert row["cost_usd"] == pytest.approx(sum(r[nation_id]["cost_usd"] for r in records))
        assert row["input_tokens"] == sum(r[nation_id]["usage"]["input_tokens"] for r in records)
        assert row["output_tokens"] == sum(r[nation_id]["usage"]["output_tokens"]
                                           for r in records)
    assert records[0][A] == {
        "kind": "fake", "model": "fake-1", "commentary": "holding",
        "missed_deadline": False, "miss_reason": None, "latency_s": 1.5,
        "usage": {"input_tokens": 100, "output_tokens": 10,
                  "cache_read_input_tokens": 50, "cache_creation_input_tokens": 5},
        "cost_usd": 0.0125}


def test_max_cost_aborts_and_the_run_can_be_resumed(tmp_path):
    run_dir = new_run(tmp_path, turns=10)
    a, b = paying(0.01, 10, 1), paying(0.01, 10, 1)
    manifest = run_game(run_dir, {A: a, B: b}, max_cost_usd=0.05)
    # 0.02 a turn: over 0.05 after turn 3.
    assert manifest["status"] == "aborted"
    assert manifest["latest_turn"] == 3 and manifest["outcome"] is None
    assert manifest["totals"]["cost_usd"] == pytest.approx(0.06)
    assert manifest == run_dir.read_manifest()
    assert len(turn_files(run_dir)) == 4
    assert a.turns == [1, 2, 3]

    # Still over the limit: nothing more is played.
    again = run_game(run_dir, {A: a, B: b}, max_cost_usd=0.05)
    assert again["status"] == "aborted" and again["latest_turn"] == 3
    assert a.turns == [1, 2, 3]

    # "Exceeds" is strict: a limit equal to the total lets one more turn run.
    exact = run_game(run_dir, {A: a, B: b}, max_cost_usd=0.08)
    assert exact["status"] == "aborted" and exact["latest_turn"] == 5
    assert exact["totals"]["cost_usd"] == pytest.approx(0.10)

    statuses = []
    final = run_game(run_dir, {A: a, B: b},
                     on_turn=lambda turn: statuses.append(run_dir.read_manifest()["status"]))
    assert final["status"] == "finished" and final["latest_turn"] == 10
    assert final["outcome"]["type"] == "era_end"
    assert statuses == ["running"] * 4 + ["finished"]
    assert final["totals"]["cost_usd"] == pytest.approx(0.20)
    assert final["totals"]["by_nation"][A]["input_tokens"] == 100
    assert a.turns == list(range(1, 11))


def test_a_game_that_ends_on_the_turn_it_goes_over_the_limit_is_finished(tmp_path):
    run_dir = new_run(tmp_path, turns=2)
    manifest = run_game(run_dir, {A: paying(0.01, 1, 1), B: paying(0.01, 1, 1)},
                        max_cost_usd=0.03)
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 2
    assert manifest["totals"]["cost_usd"] == pytest.approx(0.04)


# ---------------------------------------------------------------------------
# Stopping and resuming
# ---------------------------------------------------------------------------

def test_resume_reaches_the_same_final_state_as_an_uninterrupted_run(tmp_path):
    game = dict(seed=3, regions=10, turns=12, a="balanced", b="aggressor")
    whole = new_run(tmp_path / "one", **game)
    whole_manifest = run_game(whole, scripted_leaders(whole))
    assert whole_manifest["latest_turn"] > 4          # a real game with fighting after turn 3
    assert whole_manifest["outcome"]["type"] == "capital_capture"

    broken = new_run(tmp_path / "two", **game)

    def interrupt(turn):
        if turn["turn"] == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(broken, scripted_leaders(broken), on_turn=interrupt)
    stopped = broken.read_manifest()
    assert stopped["status"] == "aborted" and stopped["latest_turn"] == 3
    assert len(turn_files(broken)) == 4

    resumed_manifest = run_game(broken, scripted_leaders(broken))    # fresh leader objects
    assert resumed_manifest["status"] == "finished"

    names = [path.name for path in turn_files(whole)]
    assert [path.name for path in turn_files(broken)] == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() == (whole.turns_path / name).read_bytes()
    for manifest in (whole_manifest, resumed_manifest):
        manifest.pop("created")
    assert resumed_manifest == whole_manifest


def test_any_failure_marks_the_run_aborted_and_is_raised(tmp_path):
    run_dir = new_run(tmp_path, turns=5)

    def fail(turn):
        if turn["turn"] == 2:
            raise RuntimeError("viewer hook broke")

    with pytest.raises(RuntimeError, match="viewer hook broke"):
        run_game(run_dir, {A: FakeLeader(), B: FakeLeader()}, on_turn=fail)
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 2


def test_a_failure_after_the_last_turn_leaves_the_run_finished(tmp_path):
    run_dir = new_run(tmp_path, turns=2)

    def fail_at_end(turn):
        if turn["state"]["status"] == "finished":
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {A: FakeLeader(), B: FakeLeader()}, on_turn=fail_at_end)
    assert run_dir.read_manifest()["status"] == "finished"


def test_a_finished_run_is_left_alone(tmp_path):
    run_dir = new_run(tmp_path, turns=2)
    first = run_game(run_dir, {A: FakeLeader(), B: FakeLeader()})
    assert first["status"] == "finished"
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns)
              for path in turn_files(run_dir) + [run_dir.manifest_path]}

    untouched = FakeLeader()
    again = run_game(run_dir, {A: untouched, B: untouched},
                     on_turn=lambda turn: pytest.fail("no turn should be played"),
                     max_cost_usd=0.0)
    assert again == first
    assert untouched.turns == []
    assert run_game(run_dir, {}) == first              # leaders are not even needed
    assert before == {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in before}


def test_a_manifest_that_missed_the_last_turn_is_put_right(tmp_path):
    run_dir = new_run(tmp_path, turns=2)
    finished = run_game(run_dir, {A: FakeLeader(), B: FakeLeader()})
    stale = dict(finished, status="running", outcome=None)
    run_dir.write_manifest(stale)
    repaired = run_game(run_dir, {})
    assert repaired == finished == run_dir.read_manifest()
