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
from frontlines.fog import recon_coverage, update_beliefs

A, B = "ardenia", "valmark"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"
ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
ZERO_ROW = {"cost_usd": 0.0, **ZERO_USAGE}        # one nation's entry in manifest totals


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def new_run(root: Path, name: str = "game", seed: int = 5, regions: int = 8, turns: int = 6,
            deadline: float = 120.0, a: str = "turtle", b: str = "turtle",
            fog: bool = False) -> RunDir:
    game_map = generate_map(seed, regions)
    assert [nation.id for nation in game_map.nations] == [A, B]
    settings = Settings(seed=seed, max_turns=turns, deadline_s=deadline, fog=fog)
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
        "abort_reason": None, "max_cost_usd": None,
        "totals": {"cost_usd": 0.0, "by_nation": {A: ZERO_ROW, B: ZERO_ROW}},
    }
    assert read_json(run_dir.map_path) == game_map.to_dict()
    assert read_json(run_dir.catalog_path) == catalog.for_settings(settings).to_dict()
    assert [path.name for path in turn_files(run_dir)] == ["turn_0000.json"]
    assert run_dir.read_turn(0) == make_turn_file(
        initial_state(game_map, catalog, settings), None)
    assert Settings.from_dict(run_dir.read_manifest()["settings"]) == settings


def test_manifest_and_turn_file_have_the_fixtures_shape(tmp_path):
    """The viewer was built against tests/fixtures/sample_run."""
    run_dir = new_run(tmp_path, turns=3)
    manifest = run_game(run_dir, scripted_leaders(run_dir))
    wanted = read_json(FIXTURE / "run.json")
    # Everything the fixture has, plus the fields added since it was made.
    assert set(manifest) == set(wanted) | {"abort_reason", "max_cost_usd"}
    assert set(manifest["settings"]) == set(wanted["settings"])
    assert set(manifest["totals"]) == set(wanted["totals"])
    assert set(manifest["totals"]["by_nation"][A]) == set(wanted["totals"]["by_nation"][A]) | {
        "cache_read_input_tokens", "cache_creation_input_tokens"}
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
    before = {path: path.read_bytes() for path in
              (run_dir.manifest_path, run_dir.map_path, run_dir.turn_path(0))}
    with pytest.raises(FileExistsError):
        new_run(tmp_path, "twice", seed=6)            # another map, another turn 0
    assert before == {path: path.read_bytes() for path in before}


def test_turn_zero_is_on_disk_before_the_manifest(tmp_path, monkeypatch):
    """The viewer finds runs by their manifest: it must never find one whose
    first turn file is not there yet."""
    seen = []
    real = RunDir.write_manifest

    def checked(self, manifest):
        seen.append(self.turn_path(0).is_file() and self.read_turn(0)["turn"] == 0)
        real(self, manifest)

    monkeypatch.setattr(RunDir, "write_manifest", checked)
    new_run(tmp_path)
    assert seen == [True]


@pytest.mark.parametrize("bad", ["", ".", "..", "a/b", "a\\b", "c:x", None, 7])
def test_create_run_refuses_unusable_ids_and_writes_nothing(tmp_path, bad):
    with pytest.raises(ValueError, match="not a usable run id"):
        new_run(tmp_path, bad)
    assert list(tmp_path.iterdir()) == []
    assert not list(tmp_path.parent.glob("turns"))     # nothing strayed outside either


def test_create_run_cleans_up_when_the_run_cannot_be_written(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(RunDir, "create", classmethod(fail))
    with pytest.raises(OSError, match="disk full"):
        new_run(tmp_path / "runs", "half")
    assert not (tmp_path / "runs" / "half").exists()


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
    assert manifest["totals"] == {"cost_usd": 0.0, "by_nation": {A: ZERO_ROW, B: ZERO_ROW}}
    assert manifest["abort_reason"] is None and manifest["max_cost_usd"] is None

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
    assert all(item["nation"] != A for turn in all_turns(run_dir)
               for item in turn["state"]["build_queue"])
    # Its orders were thrown away, but what it cost was really spent: the 5.00
    # shows up once, on a later record (which one depends on timing).
    late = [(turn["turn"], turn["record"]["leaders"][A]) for turn in all_turns(run_dir)[1:]
            if "late_cost_usd" in turn["record"]["leaders"][A]]
    assert len(late) == 1
    late_turn, entry = late[0]
    assert late_turn >= 2 and entry["late_cost_usd"] == 5.0 and entry["cost_usd"] == 5.0
    assert manifest["totals"]["cost_usd"] == 5.0
    assert manifest["totals"]["by_nation"][A]["cost_usd"] == 5.0
    assert all("late_cost_usd" not in turn["record"]["leaders"][B]
               for turn in all_turns(run_dir)[1:])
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
        "cost_usd": 0.5, "input_tokens": 1800, "output_tokens": 6,
        "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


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
    assert totals["by_nation"][A] == {
        "cost_usd": pytest.approx(0.0625), "input_tokens": 500, "output_tokens": 50,
        "cache_read_input_tokens": 250, "cache_creation_input_tokens": 25}
    assert totals["by_nation"][B] == {
        "cost_usd": pytest.approx(0.1), "input_tokens": 1000, "output_tokens": 100,
        "cache_read_input_tokens": 250, "cache_creation_input_tokens": 25}
    assert totals["cost_usd"] == pytest.approx(0.1625)
    assert after_each == [(n, pytest.approx(0.0325 * n)) for n in range(1, 6)]

    # The totals are the sums of what the turn files hold.
    records = [turn["record"]["leaders"] for turn in all_turns(run_dir)[1:]]
    for nation_id in (A, B):
        row = totals["by_nation"][nation_id]
        assert row["cost_usd"] == pytest.approx(sum(r[nation_id]["cost_usd"] for r in records))
        for key in ZERO_USAGE:
            assert row[key] == sum(r[nation_id]["usage"][key] for r in records)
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


# ---------------------------------------------------------------------------
# What a timed-out call cost is still counted
# ---------------------------------------------------------------------------

LATE_USAGE = {"input_tokens": 4000, "output_tokens": 300,
              "cache_read_input_tokens": 9000, "cache_creation_input_tokens": 70}


class Stalled(FakeLeader):
    """Stalls on the turns in ``stall_on`` until ``release`` is set, then
    returns a result that cost 5.00; ``returned`` is set as it comes back.
    On other turns it answers at once for 0.01."""

    def __init__(self, stall_on=(1,)):
        self.release = threading.Event()
        self.returned = threading.Event()
        self.stall_on = set(stall_on)
        super().__init__(self.answer)

    def answer(self, briefing, deadline_s):
        if briefing.turn in self.stall_on:
            self.release.wait(30)
            self.returned.set()
            return hold("LATE-MARKER", cost_usd=5.0, usage=dict(LATE_USAGE), latency_s=9.0)
        return hold("in time", cost_usd=0.01,
                    usage={"input_tokens": 10, "output_tokens": 1,
                           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0})

    def come_back(self) -> None:
        """Let the stalled call return, and give the runner a moment to take it."""
        self.release.set()
        assert self.returned.wait(10)
        time.sleep(0.15)


def test_late_spend_lands_on_the_next_record_and_in_the_totals(tmp_path):
    run_dir = new_run(tmp_path, turns=4, deadline=0.3)
    stalled = Stalled()
    try:
        def on_turn(turn):
            if turn["turn"] == 2:
                stalled.come_back()          # the call returns while turn 3 is still ahead

        manifest = run_game(run_dir, {A: stalled, B: FakeLeader()}, on_turn=on_turn)
    finally:
        stalled.release.set()
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 4

    records = {turn["turn"]: turn["record"]["leaders"][A] for turn in all_turns(run_dir)[1:]}
    # Turns 1 and 2: timed out (the stalled call was still running), nothing known yet.
    for turn in (1, 2):
        assert records[turn]["miss_reason"] == "timeout"
        assert records[turn]["cost_usd"] == 0.0 and "late_cost_usd" not in records[turn]
        assert records[turn]["usage"] == ZERO_USAGE
    # Turn 3: its own call (0.01, 10 in, 1 out) plus what the late one cost.
    assert records[3]["missed_deadline"] is False and records[3]["commentary"] == "in time"
    assert records[3]["late_cost_usd"] == 5.0
    assert records[3]["cost_usd"] == pytest.approx(5.01)
    assert records[3]["usage"] == {"input_tokens": 4010, "output_tokens": 301,
                                   "cache_read_input_tokens": 9000,
                                   "cache_creation_input_tokens": 70}
    assert "late_cost_usd" not in records[4] and records[4]["cost_usd"] == 0.01
    assert set(records[3]) - set(records[4]) == {"late_cost_usd"}

    # Counted once, and the manifest is the sum of the turn files.
    row = manifest["totals"]["by_nation"][A]
    assert row["cost_usd"] == pytest.approx(5.02)
    assert row == {"cost_usd": row["cost_usd"], "input_tokens": 4020, "output_tokens": 302,
                   "cache_read_input_tokens": 9000, "cache_creation_input_tokens": 70}
    assert manifest["totals"]["cost_usd"] == pytest.approx(5.02)
    # The late orders themselves never surfaced.
    for path in turn_files(run_dir):
        assert "LATE-MARKER" not in path.read_text(encoding="utf-8")
    assert stalled.most_active == 1


def test_late_spend_counts_against_the_cost_limit(tmp_path):
    run_dir = new_run(tmp_path, turns=8, deadline=0.3)
    stalled = Stalled()
    try:
        def on_turn(turn):
            if turn["turn"] == 1:
                stalled.come_back()

        manifest = run_game(run_dir, {A: stalled, B: FakeLeader()}, on_turn=on_turn,
                            max_cost_usd=1.0)
    finally:
        stalled.release.set()
    # The 5.00 arrived after turn 1 and was recorded with turn 2; that put the
    # run over its 1.00 limit, so turn 3 was never played.
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 2
    assert manifest["totals"]["cost_usd"] == pytest.approx(5.01)
    assert manifest["abort_reason"] == "total cost $5.0100 is over the limit of $1.0000"
    assert leader_record(run_dir, 2, A)["late_cost_usd"] == 5.0


def test_late_spend_with_no_turn_left_goes_into_the_manifest_totals(tmp_path, monkeypatch):
    """The last turn times out and the call returns before the manifest is
    written: no turn file will hold it, the totals do."""
    run_dir = new_run(tmp_path, turns=1, deadline=0.3)
    stalled = Stalled()
    real = RunDir.write_turn

    def write_turn(self, state, record):
        real(self, state, record)
        stalled.come_back()          # after the record is fixed, before the manifest

    monkeypatch.setattr(RunDir, "write_turn", write_turn)
    try:
        manifest = run_game(run_dir, {A: stalled, B: FakeLeader()})
    finally:
        stalled.release.set()
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 1
    entry = leader_record(run_dir, 1, A)
    assert entry["miss_reason"] == "timeout" and entry["cost_usd"] == 0.0
    assert "late_cost_usd" not in entry
    assert manifest["totals"]["by_nation"][A] == {"cost_usd": 5.0, **LATE_USAGE}
    assert manifest["totals"]["cost_usd"] == 5.0
    assert manifest == run_dir.read_manifest()


def test_late_spend_is_kept_when_the_game_is_interrupted(tmp_path):
    run_dir = new_run(tmp_path, turns=5, deadline=0.3)
    stalled = Stalled()

    def on_turn(turn):
        stalled.come_back()
        raise KeyboardInterrupt

    try:
        with pytest.raises(KeyboardInterrupt):
            run_game(run_dir, {A: stalled, B: FakeLeader()}, on_turn=on_turn)
    finally:
        stalled.release.set()
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 1
    assert manifest["abort_reason"] == "interrupted after turn 1"
    assert manifest["totals"]["by_nation"][A]["cost_usd"] == 5.0
    assert manifest["totals"]["by_nation"][A]["cache_read_input_tokens"] == 9000

    # Resumed: the totals carry on from the manifest, the late 5.00 included.
    final = run_game(run_dir, {A: FakeLeader(), B: FakeLeader()})
    assert final["status"] == "finished" and final["abort_reason"] is None
    assert final["totals"]["cost_usd"] == 5.0


def test_an_answer_in_hand_when_the_wait_is_interrupted_is_still_paid_for(tmp_path,
                                                                           monkeypatch):
    """Ctrl+C while one leader is still thinking: the other leader's answer
    for that turn is never recorded, but its cost is kept."""
    import frontlines.runner as runner_module

    run_dir = new_run(tmp_path, turns=5, deadline=5.0)
    slow = Stalled()
    quick = paying(0.75, 100, 10)
    real_monotonic = time.monotonic
    state = {"polls": 0}

    def interrupting_monotonic():
        # The runner reads the clock each time it wakes; after the quick
        # leader has answered, the third wake-up is a Ctrl+C.
        if quick.turns and threading.current_thread() is threading.main_thread():
            state["polls"] += 1
            if state["polls"] == 3:
                raise KeyboardInterrupt
        return real_monotonic()

    monkeypatch.setattr(runner_module.time, "monotonic", interrupting_monotonic)
    try:
        with pytest.raises(KeyboardInterrupt):
            run_game(run_dir, {A: slow, B: quick})
    finally:
        slow.release.set()
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 0
    assert manifest["abort_reason"] == "interrupted after turn 0"
    assert len(turn_files(run_dir)) == 1
    assert manifest["totals"]["by_nation"][B]["cost_usd"] == 0.75
    assert manifest["totals"]["by_nation"][B]["input_tokens"] == 100
    assert manifest["totals"]["by_nation"][A] == ZERO_ROW


# ---------------------------------------------------------------------------
# A game that cannot work is stopped, and says why
# ---------------------------------------------------------------------------

def failing(turns_that_fail, reason=None):
    def take(briefing, deadline_s):
        if briefing.turn in turns_that_fail:
            if reason is None:
                raise ConnectionError("no route to the model")
            return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason)
        return hold()
    return FakeLeader(take)


def test_three_error_misses_in_a_row_stop_the_run(tmp_path):
    run_dir = new_run(tmp_path, turns=10)
    broken = failing(range(1, 100))
    seen = []
    manifest = run_game(run_dir, {A: FakeLeader(), B: broken},
                        on_turn=lambda turn: seen.append(run_dir.read_manifest()["status"]))
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 3
    assert manifest["outcome"] is None
    assert manifest["abort_reason"] == (
        "valmark's leader failed 3 turns in a row; the last reason was: "
        "error: ConnectionError: no route to the model")
    assert manifest == run_dir.read_manifest()
    assert len(turn_files(run_dir)) == 4 and broken.turns == [1, 2, 3]
    assert seen == ["running", "running", "aborted"]

    # Resuming clears the reason and gives the leader three fresh tries.
    reasons = []
    again = run_game(run_dir, {A: FakeLeader(), B: broken},
                     on_turn=lambda turn: reasons.append(
                         (run_dir.read_manifest()["status"],
                          run_dir.read_manifest()["abort_reason"])))
    assert reasons[:2] == [("running", None), ("running", None)]
    assert again["status"] == "aborted" and again["latest_turn"] == 6
    assert "valmark's leader failed 3 turns in a row" in again["abort_reason"]

    # Fixed, it plays to the end and the reason is gone.
    final = run_game(run_dir, {A: FakeLeader(), B: FakeLeader()})
    assert final["status"] == "finished" and final["latest_turn"] == 10
    assert final["abort_reason"] is None


def test_a_leaders_own_error_misses_count_too(tmp_path):
    run_dir = new_run(tmp_path, turns=10)
    manifest = run_game(run_dir, {
        A: failing(range(1, 100), "error: authentication failed (401); run `ant auth login`"),
        B: FakeLeader()})
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 3
    assert manifest["abort_reason"] == (
        "ardenia's leader failed 3 turns in a row; the last reason was: "
        "error: authentication failed (401); run `ant auth login`")


@pytest.mark.parametrize("leader", [
    failing({1, 2, 4, 5, 7, 8}),                        # never three in a row
    failing(range(1, 100), "refusal"),                  # misses, but not errors
    failing(range(1, 100), "timeout"),
    failing({1, 2}) ,
], ids=["two-at-a-time", "refusals", "timeouts", "recovers"])
def test_other_misses_do_not_stop_the_run(tmp_path, leader):
    run_dir = new_run(tmp_path, turns=9)
    manifest = run_game(run_dir, {A: leader, B: FakeLeader()})
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 9
    assert manifest["abort_reason"] is None


def test_a_game_that_ends_on_the_third_error_is_finished(tmp_path):
    run_dir = new_run(tmp_path, turns=3)
    manifest = run_game(run_dir, {A: failing(range(1, 100)), B: FakeLeader()})
    assert manifest["status"] == "finished" and manifest["abort_reason"] is None


def test_every_abort_says_why(tmp_path):
    cost = new_run(tmp_path, "cost", turns=10)
    manifest = run_game(cost, {A: paying(0.01, 1, 1), B: paying(0.01, 1, 1)},
                        max_cost_usd=0.05)
    assert manifest["abort_reason"] == "total cost $0.0600 is over the limit of $0.0500"

    def stop_at_two(error):
        def on_turn(turn):
            if turn["turn"] == 2:
                raise error
        return on_turn

    interrupted = new_run(tmp_path, "interrupted", turns=10)
    with pytest.raises(KeyboardInterrupt):
        run_game(interrupted, {A: FakeLeader(), B: FakeLeader()},
                 on_turn=stop_at_two(KeyboardInterrupt()))
    assert interrupted.read_manifest()["abort_reason"] == "interrupted after turn 2"

    crashed = new_run(tmp_path, "crashed", turns=10)
    with pytest.raises(RuntimeError):
        run_game(crashed, {A: FakeLeader(), B: FakeLeader()},
                 on_turn=stop_at_two(RuntimeError("hook\nbroke")))
    assert crashed.read_manifest()["abort_reason"] == (
        "stopped by an error after turn 2: RuntimeError: hook broke")

    # A run that is running or finished has no reason.
    fine = new_run(tmp_path, "fine", turns=2)
    assert fine.read_manifest()["abort_reason"] is None
    assert run_game(fine, {A: FakeLeader(), B: FakeLeader()})["abort_reason"] is None


# ---------------------------------------------------------------------------
# The cost limit is remembered
# ---------------------------------------------------------------------------

def test_the_cost_limit_is_stored_in_the_manifest(tmp_path):
    run_dir = new_run(tmp_path, turns=6)
    assert run_dir.read_manifest()["max_cost_usd"] is None
    seen = []
    manifest = run_game(run_dir, {A: paying(0.01, 1, 1), B: paying(0.01, 1, 1)},
                        on_turn=lambda turn: seen.append(run_dir.read_manifest()["max_cost_usd"]),
                        max_cost_usd=0.03)
    assert seen == [0.03, 0.03] and manifest["max_cost_usd"] == 0.03
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 2
    assert run_dir.read_manifest()["max_cost_usd"] == 0.03

    # The limit in force is the one given to this call: a whole number is
    # stored as a float, and none means none.
    raised = run_game(run_dir, {A: paying(0.01, 1, 1), B: paying(0.01, 1, 1)}, max_cost_usd=1)
    assert raised["status"] == "finished" and raised["max_cost_usd"] == 1.0
    assert isinstance(raised["max_cost_usd"], float)

    other = new_run(tmp_path, "other", turns=3)

    def interrupt(turn):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(other, {A: FakeLeader(), B: FakeLeader()}, max_cost_usd=2.0,
                 on_turn=interrupt)
    assert other.read_manifest()["max_cost_usd"] == 2.0
    lifted = run_game(other, {A: FakeLeader(), B: FakeLeader()})
    assert lifted["status"] == "finished" and lifted["max_cost_usd"] is None


@pytest.mark.parametrize("bad", [-0.01, float("nan"), float("inf"), "1.00", True])
def test_a_cost_limit_must_be_a_real_amount(tmp_path, bad):
    run_dir = new_run(tmp_path)
    before = run_dir.manifest_path.read_bytes()
    with pytest.raises(ValueError, match="max_cost_usd"):
        run_game(run_dir, {A: FakeLeader(), B: FakeLeader()}, max_cost_usd=bad)
    assert run_dir.manifest_path.read_bytes() == before


def test_a_manifest_from_before_these_fields_still_resumes(tmp_path):
    run_dir = new_run(tmp_path, turns=6)

    def stop(turn):
        if turn["turn"] == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {A: paying(0.01, 100, 10), B: paying(0.01, 100, 10)}, on_turn=stop)
    old = run_dir.read_manifest()
    for key in ("abort_reason", "max_cost_usd"):
        del old[key]
    for row in old["totals"]["by_nation"].values():
        del row["cache_read_input_tokens"], row["cache_creation_input_tokens"]
    run_dir.write_manifest(old)

    manifest = run_game(run_dir, {A: paying(0.01, 100, 10), B: paying(0.01, 100, 10)})
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 6
    assert manifest["abort_reason"] is None and manifest["max_cost_usd"] is None
    assert manifest["totals"]["by_nation"][A] == {
        "cost_usd": pytest.approx(0.06), "input_tokens": 600, "output_tokens": 60,
        # the cache counts of the turns played before the fields existed are not known
        "cache_read_input_tokens": 200, "cache_creation_input_tokens": 20}


# ---------------------------------------------------------------------------
# Phase 2: beliefs and messages (contracts 7.8)
# ---------------------------------------------------------------------------

def scout(briefing, deadline_s):
    """Flies recon over the enemy capital and says which turn it is."""
    return LeaderResult(orders={
        "unit_orders": [], "builds": [], "commentary": "looking",
        "recon": [{"region": briefing.static["enemy"]["capital"]}],
        "message": f"  turn {briefing.turn}  ",
    })


def test_create_run_with_fog_writes_turn_zero_beliefs(tmp_path):
    run_dir = new_run(tmp_path, fog=True)
    turn = run_dir.read_turn(0)
    state = GameState.from_dict(turn["state"])
    expected = update_beliefs(None, state, run_dir.load_map(), run_dir.load_catalog(),
                              Settings.from_dict(run_dir.read_manifest()["settings"]), [])
    assert turn["beliefs"] == expected
    assert sorted(turn["beliefs"]) == [A, B]
    for nation_id in (A, B):
        beliefs = turn["beliefs"][nation_id]
        assert beliefs["recon"] == []
        assert all(entry["seen_turn"] == 0 for entry in beliefs["enemy_units"])
        assert all(state.units[entry["id"]].nation != nation_id
                   for entry in beliefs["enemy_units"])
    assert run_dir.read_manifest()["settings"]["fog"] is True
    assert "messages" not in turn["record"]          # turn 0's record is the empty one


def test_fog_on_pays_recon_records_messages_and_writes_beliefs(tmp_path):
    run_dir = new_run(tmp_path, turns=4, fog=True)
    game_map, catalog = run_dir.load_map(), run_dir.load_catalog()

    def quiet_then_broken(briefing, deadline_s):
        if briefing.turn == 2:
            raise RuntimeError("down")
        return LeaderResult(orders={"unit_orders": [], "builds": [], "commentary": "",
                                    "message": "   "})

    manifest = run_game(run_dir, {A: FakeLeader(scout), B: FakeLeader(quiet_then_broken)})
    assert manifest["status"] == "finished"
    capital_b = game_map.nation(B).capital
    for number in range(1, 5):
        turn = run_dir.read_turn(number)
        record = turn["record"]
        assert record["messages"] == {A: f"turn {number}", B: None}
        recon = [e for e in record["events"] if e["type"] == "recon"]
        assert recon == [{"type": "recon", "nation": A, "region": capital_b, "cost": 8}]
        assert record["rejections"][A] == []
        beliefs = turn["beliefs"]
        expected_recon = sorted(recon_coverage(game_map, catalog, [capital_b]))
        assert beliefs[A]["recon"] == expected_recon
        assert set(expected_recon) <= set(beliefs[A]["visible"])
        assert beliefs[B]["recon"] == []
        state = GameState.from_dict(turn["state"])
        previous = GameState.from_dict(run_dir.read_turn(number - 1)["state"])
        income = {e["nation"]: e["amount"] for e in record["events"] if e["type"] == "income"}
        if state.status == "running":
            assert state.nations[A].production_points == \
                previous.nations[A].production_points - 8 + income[A]
    assert leader_record(run_dir, 2, B)["miss_reason"].startswith("error: RuntimeError")


def test_the_briefing_gets_the_latest_turn_files_beliefs(tmp_path, monkeypatch):
    import frontlines.runner as runner_module
    real = runner_module.build_briefing
    seen = []

    def spy(state, game_map, catalog, settings, nation_id, last_record, beliefs=None):
        seen.append((state.turn, nation_id, beliefs))
        return real(state, game_map, catalog, settings, nation_id, last_record,
                    beliefs=beliefs)

    monkeypatch.setattr(runner_module, "build_briefing", spy)
    run_dir = new_run(tmp_path, turns=3, fog=True)
    run_game(run_dir, {A: FakeLeader(scout), B: FakeLeader()})
    assert [(turn, nation_id) for turn, nation_id, _ in seen] == [
        (0, A), (0, B), (1, A), (1, B), (2, A), (2, B)]
    for turn, _, beliefs in seen:
        assert beliefs == run_dir.read_turn(turn)["beliefs"] and beliefs


def test_fog_off_has_no_messages_and_no_beliefs(tmp_path, monkeypatch):
    import frontlines.runner as runner_module
    real = runner_module.build_briefing
    seen = []

    def spy(*args, **kwargs):
        seen.append(kwargs.get("beliefs"))
        return real(*args, **kwargs)

    monkeypatch.setattr(runner_module, "build_briefing", spy)
    run_dir = new_run(tmp_path, turns=2)
    run_game(run_dir, {A: FakeLeader(scout), B: FakeLeader()})
    assert seen == [{}, {}, {}, {}]
    for number in range(3):
        turn = run_dir.read_turn(number)
        assert turn["beliefs"] == {}
        assert "messages" not in turn["record"]
    record = run_dir.read_turn(1)["record"]
    assert not [e for e in record["events"] if e["type"] == "recon"]
    assert [r["reason"] for r in record["rejections"][A]] == [
        "there is no fog of war in this game", "there are no messages in this game"]
    assert "fog" not in run_dir.read_manifest()["settings"]


def test_a_fogged_run_resumed_mid_game_writes_the_same_files(tmp_path):
    game = dict(seed=3, regions=10, turns=8, a="balanced", b="aggressor", fog=True)

    def leaders():
        return {A: FakeLeader(scout), B: FakeLeader()}

    whole = new_run(tmp_path / "one", **game)
    run_game(whole, leaders())
    broken = new_run(tmp_path / "two", **game)

    def interrupt(turn):
        if turn["turn"] == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(broken, leaders(), on_turn=interrupt)
    assert broken.read_manifest()["latest_turn"] == 3
    run_game(broken, leaders())
    names = [path.name for path in turn_files(whole)]
    assert len(names) == 9
    assert [path.name for path in turn_files(broken)] == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() == (whole.turns_path / name).read_bytes()


# ---------------------------------------------------------------------------
# Phase 3: memory (contracts 8.2, 8.4, 8.7)
# ---------------------------------------------------------------------------

from frontlines.briefing import past_turn_text  # noqa: E402


def memory_run(root: Path, name: str = "game", fog: bool = True, **game) -> RunDir:
    game_map = generate_map(game.pop("seed", 5), game.pop("regions", 8))
    seed = game_map.seed if game_map.seed is not None else 5
    settings = Settings(seed=seed, max_turns=game.pop("turns", 6),
                        deadline_s=game.pop("deadline", 120.0), fog=fog, memory=True)
    specs = {A: {"kind": "scripted", "strategy": game.pop("a", "turtle")},
             B: {"kind": "scripted", "strategy": game.pop("b", "turtle")}}
    assert not game
    return create_run(root, name, game_map, load_default_catalog(), settings, specs)


def diarist(briefing, deadline_s):
    """Keeps a diary: appends a line each turn, rewrites its plan on even
    turns only, deletes a scratch note on turn 3. Deterministic, so a resumed
    run must match one played straight through."""
    docs = {name: entry["text"] for name, entry in briefing.documents.items()}
    turn = briefing.turn
    docs["diary"] = (docs.get("diary", "") + f"\nT{turn}").strip("\n")
    if turn % 2 == 0:
        docs["plan"] = f"plan written on turn {turn}"
    if turn == 1:
        docs["scratch"] = "temporary"
    if turn == 3:
        docs.pop("scratch", None)
    log = [{"tool": "read_document", "name": "diary"}, {"tool": "write_document",
                                                         "name": "diary"},
           {"tool": "submit_orders"}]
    return hold(f"turn {turn}", documents=docs, tool_log=log, steps=3)


def test_create_run_with_memory_writes_empty_workspaces(tmp_path):
    run_dir = memory_run(tmp_path)
    assert run_dir.read_manifest()["settings"]["memory"] is True
    assert run_dir.read_turn(0)["workspaces"] == {A: {}, B: {}}


def test_memory_off_writes_no_memory_keys(tmp_path):
    run_dir = new_run(tmp_path, turns=3, fog=True)
    run_game(run_dir, {A: FakeLeader(diarist), B: FakeLeader()})
    assert "memory" not in run_dir.read_manifest()["settings"]
    for turn in all_turns(run_dir):
        assert "workspaces" not in turn
        for entry in turn["record"]["leaders"].values():
            assert "steps" not in entry and "tool_calls" not in entry
        assert all(r["order"] != {"documents": "..."}
                   for rows in turn["record"]["rejections"].values() for r in rows)


def test_documents_are_checked_stamped_and_carried(tmp_path):
    run_dir = memory_run(tmp_path, turns=4)
    a, b = FakeLeader(diarist), FakeLeader()
    run_game(run_dir, {A: a, B: b})
    workspaces = [turn["workspaces"] for turn in all_turns(run_dir)]
    assert workspaces[1] == {A: {"diary": {"text": "T1", "written_turn": 1},
                                 "scratch": {"text": "temporary", "written_turn": 1}},
                             B: {}}
    assert workspaces[2][A] == {"diary": {"text": "T1\nT2", "written_turn": 2},
                                "plan": {"text": "plan written on turn 2", "written_turn": 2},
                                "scratch": {"text": "temporary", "written_turn": 1}}
    assert workspaces[3][A] == {"diary": {"text": "T1\nT2\nT3", "written_turn": 3},
                                "plan": {"text": "plan written on turn 2", "written_turn": 2}}
    assert workspaces[4][A]["plan"] == {"text": "plan written on turn 4", "written_turn": 4}
    # Each briefing shows the workspace of the turn file before it.
    for turn in range(1, 5):
        assert a.briefings[turn].documents == workspaces[turn - 1][A]
        assert b.briefings[turn].documents == {}
        assert [d["name"] for d in a.briefings[turn].situation["documents"]] == \
            sorted(workspaces[turn - 1][A])
    entry = leader_record(run_dir, 2, A)
    assert entry["steps"] == 3
    assert entry["tool_calls"] == [{"tool": "read_document", "name": "diary"},
                                   {"tool": "write_document", "name": "diary"},
                                   {"tool": "submit_orders"}]
    assert leader_record(run_dir, 2, B)["steps"] == 0
    assert leader_record(run_dir, 2, B)["tool_calls"] == []


def test_none_keeps_the_workspace_and_an_empty_dict_clears_it(tmp_path):
    run_dir = memory_run(tmp_path, turns=3)

    def leader(briefing, deadline_s):
        if briefing.turn == 1:
            return hold(documents={"keep": "me"})
        if briefing.turn == 2:
            return hold()                                   # documents None: unchanged
        return hold(documents={})

    run_game(run_dir, {A: FakeLeader(leader), B: FakeLeader()})
    assert run_dir.read_turn(2)["workspaces"][A] == {"keep": {"text": "me", "written_turn": 1}}
    assert run_dir.read_turn(3)["workspaces"][A] == {}


@pytest.mark.parametrize("documents, words", [
    ({"a/b": "x"}, "not allowed"),
    ({"a": "x" * 2001}, "at most 2,000"),
    ({f"d{i}": "" for i in range(9)}, "more than the 8"),
    ("not a dict", "object"),
    ({"a": 5}, "string"),
])
def test_bad_documents_are_rejected_and_change_nothing(tmp_path, documents, words):
    run_dir = memory_run(tmp_path, turns=2)

    def leader(briefing, deadline_s):
        if briefing.turn == 1:
            return hold(documents={"keep": "me"})
        return hold(documents=documents)

    run_game(run_dir, {A: FakeLeader(leader), B: FakeLeader()})
    turn = run_dir.read_turn(2)
    assert turn["workspaces"][A] == {"keep": {"text": "me", "written_turn": 1}}
    rejection = turn["record"]["rejections"][A][-1]
    assert rejection["order"] == {"documents": "..."}
    assert words in rejection["reason"]
    assert turn["record"]["orders"][A] is not None       # the orders still count


def test_documents_from_a_miss_in_time_count_but_not_from_a_timeout_or_error(tmp_path):
    run_dir = memory_run(tmp_path, turns=5, deadline=0.6)
    release = threading.Event()

    def leader(briefing, deadline_s):
        if briefing.turn == 1:
            return LeaderResult(orders=None, missed_deadline=True, miss_reason="no_orders",
                                documents={"plan": "from a miss"}, steps=5,
                                tool_log=[{"tool": "write_document", "name": "plan"}])
        if briefing.turn == 2:
            release.wait(5)                                   # past the deadline
            return hold(documents={"plan": "late"}, steps=2)
        if briefing.turn == 3:
            raise RuntimeError("down")
        if briefing.turn == 4:                                # the leader's own timeout
            return LeaderResult(orders=None, missed_deadline=True, miss_reason="timeout",
                                documents={"plan": "own timeout"}, steps=2,
                                tool_log=[{"tool": "write_document", "name": "plan"}])
        return hold()

    def stop_waiting(turn_file):
        if turn_file["turn"] == 2:
            release.set()

    run_game(run_dir, {A: FakeLeader(leader), B: FakeLeader()}, on_turn=stop_waiting)
    turns = all_turns(run_dir)
    assert turns[1]["workspaces"][A] == {"plan": {"text": "from a miss", "written_turn": 1}}
    first = turns[1]["record"]["leaders"][A]
    assert first["miss_reason"] == "no_orders" and first["steps"] == 5
    assert first["tool_calls"] == [{"tool": "write_document", "name": "plan"}]
    timed_out = turns[2]["record"]["leaders"][A]
    assert timed_out["miss_reason"] == "timeout"
    assert (timed_out["steps"], timed_out["tool_calls"]) == (0, [])
    raised = turns[3]["record"]["leaders"][A]
    assert raised["miss_reason"].startswith("error: RuntimeError")
    assert (raised["steps"], raised["tool_calls"]) == (0, [])
    own = turns[4]["record"]["leaders"][A]
    assert own["miss_reason"] == "timeout" and own["steps"] == 2
    assert own["tool_calls"] == [{"tool": "write_document", "name": "plan"}]
    for turn in turns[2:]:
        assert turn["workspaces"][A] == {"plan": {"text": "from a miss", "written_turn": 1}}


def test_junk_steps_and_tool_logs_are_stored_safely(tmp_path):
    run_dir = memory_run(tmp_path, turns=3)
    junk = {1: (True, "not a list"), 2: (-4, [{"tool": "x", "n": float("nan")}, ("a", 1)]),
            3: (2.5, None)}

    def leader(briefing, deadline_s):
        steps, log = junk[briefing.turn]
        return hold(steps=steps, tool_log=log)

    run_game(run_dir, {A: FakeLeader(leader), B: FakeLeader()})
    for path in turn_files(run_dir):
        strict_loads(path.read_text(encoding="utf-8"))
    records = [leader_record(run_dir, n, A) for n in (1, 2, 3)]
    assert [r["steps"] for r in records] == [0, 0, 0]
    assert records[0]["tool_calls"] == [] and records[2]["tool_calls"] == []
    assert records[1]["tool_calls"] == [{"tool": "x", "n": "nan"}, ["a", 1]]


def test_history_gives_each_nation_its_own_past_turns(tmp_path):
    run_dir = memory_run(tmp_path, turns=5, a="aggressor", b="balanced", seed=3, regions=10)
    seen = {}

    def leader(briefing, deadline_s):
        seen[briefing.turn] = {k: briefing.history(k) for k in range(-1, briefing.turn + 2)}
        return hold()

    scripted = scripted_leaders(run_dir)
    run_game(run_dir, {A: FakeLeader(leader), B: scripted[B]})
    game_map, catalog = run_dir.load_map(), run_dir.load_catalog()
    settings = Settings.from_dict(run_dir.read_manifest()["settings"])
    for turn, answers in seen.items():
        for k, text in answers.items():
            if 1 <= k < turn:
                data = run_dir.read_turn(k)
                assert text == past_turn_text(
                    GameState.from_dict(data["state"]), game_map, catalog, settings, A,
                    data["record"], beliefs=data["beliefs"])
                assert text.startswith(f"RECORD OF TURN {k} (")
            else:
                assert text is None, (turn, k)
    assert seen[1] == {k: None for k in range(-1, 3)}


def test_a_history_never_reaches_past_the_turn_it_was_made_for(tmp_path):
    run_dir = memory_run(tmp_path, turns=4)
    a = FakeLeader()
    run_game(run_dir, {A: a, B: FakeLeader()})
    history = a.briefings[2].history          # made while turn 2 was played
    assert history(1) is not None
    assert history(2) is None and history(3) is None    # those files exist now
    assert history(True) is None and history("1") is None


def test_a_history_with_an_unreadable_file_gives_none(tmp_path):
    run_dir = memory_run(tmp_path, turns=3)
    a = FakeLeader()
    run_game(run_dir, {A: a, B: FakeLeader()})
    run_dir.turn_path(1).write_text("{not json", encoding="utf-8")
    assert a.briefings[3].history(1) is None
    assert a.briefings[3].history(2) is not None


def test_the_briefing_gets_the_workspaces_of_the_latest_turn_file(tmp_path, monkeypatch):
    import frontlines.runner as runner_module
    real = runner_module.build_briefing
    seen = []

    def spy(*args, **kwargs):
        seen.append((args[0].turn, args[4], kwargs.get("workspaces"), kwargs.get("history")))
        return real(*args, **kwargs)

    monkeypatch.setattr(runner_module, "build_briefing", spy)
    run_dir = memory_run(tmp_path, turns=3)
    run_game(run_dir, {A: FakeLeader(diarist), B: FakeLeader()})
    assert [(turn, nation) for turn, nation, _, _ in seen] == [
        (0, A), (0, B), (1, A), (1, B), (2, A), (2, B)]
    for turn, _, workspaces, history in seen:
        assert workspaces == run_dir.read_turn(turn)["workspaces"]
        assert callable(history)


@pytest.mark.parametrize("fog", [True, False])
def test_a_memory_run_resumed_mid_game_writes_the_same_files(tmp_path, fog):
    game = dict(seed=3, regions=10, turns=8, a="balanced", b="turtle", fog=fog)

    def leaders(run_dir):
        return {A: FakeLeader(diarist), B: scripted_leaders(run_dir)[B]}

    whole = memory_run(tmp_path / "one", **game)
    run_game(whole, leaders(whole))
    broken = memory_run(tmp_path / "two", **game)

    def interrupt(turn):
        if turn["turn"] == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(broken, leaders(broken), on_turn=interrupt)
    assert broken.read_manifest()["latest_turn"] == 3
    run_game(broken, leaders(broken))
    names = [path.name for path in turn_files(whole)]
    assert len(names) == 9
    assert [path.name for path in turn_files(broken)] == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() == (whole.turns_path / name).read_bytes()
    assert whole.read_turn(len(names) - 1)["workspaces"][A]["diary"]["text"].startswith("T1\nT2")


def test_a_scripted_memory_game_resumed_mid_game_writes_the_same_files(tmp_path):
    game = dict(seed=3, regions=10, turns=10, a="balanced", b="aggressor")
    whole = memory_run(tmp_path / "one", **game)
    run_game(whole, scripted_leaders(whole))
    broken = memory_run(tmp_path / "two", **game)

    def interrupt(turn):
        if turn["turn"] == 4:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(broken, scripted_leaders(broken), on_turn=interrupt)
    stopped = broken.read_manifest()
    assert stopped["status"] == "aborted" and stopped["latest_turn"] == 4
    run_game(broken, scripted_leaders(broken))
    names = [path.name for path in turn_files(whole)]
    assert len(names) > 5                          # the resume really played on
    assert [path.name for path in turn_files(broken)] == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() == (whole.turns_path / name).read_bytes()
    for turn in all_turns(whole):
        assert set(turn["workspaces"]) == {A, B}
        for entry in turn["record"]["leaders"].values():
            assert entry["steps"] == 0 and entry["tool_calls"] == []


def test_a_memory_run_reads_a_turn_file_without_workspaces_as_empty(tmp_path):
    run_dir = memory_run(tmp_path, turns=2)
    turn0 = run_dir.read_turn(0)
    del turn0["workspaces"]
    from frontlines.storage import atomic_write_json
    atomic_write_json(run_dir.turn_path(0), turn0)
    a = FakeLeader()
    run_game(run_dir, {A: a, B: FakeLeader()})
    assert a.briefings[1].documents == {}
    assert run_dir.read_turn(1)["workspaces"] == {A: {}, B: {}}


@pytest.mark.parametrize("kind, module, cls", [("claude", "frontlines.leaders.claude",
                                                "ClaudeLeader"),
                                               ("ollama", "frontlines.leaders.local",
                                                "OllamaLeader")])
def test_make_leader_passes_max_steps_through(monkeypatch, kind, module, cls):
    import importlib
    made = {}

    class Recorder:
        def __init__(self, model, nation_id, **options):
            made.update(model=model, nation_id=nation_id, **options)

    monkeypatch.setattr(importlib.import_module(module), cls, Recorder)
    make_leader({"kind": kind, "model": "m", "max_steps": 4}, A, 1)
    assert made == {"model": "m", "nation_id": A, "max_steps": 4}
    made.clear()
    make_leader({"kind": kind, "model": "m"}, A, 1)
    assert made == {"model": "m", "nation_id": A}
