import importlib.util
import json
import os
from pathlib import Path

import pytest

from frontlines import storage
from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    Settings,
    add_months,
    load_default_catalog,
    unit_sort_key,
)
from frontlines.setup import initial_state
from frontlines.storage import (
    RunDir,
    atomic_write_json,
    empty_record,
    make_turn_file,
    read_json,
    turn_file_name,
)

TESTS_DIR = Path(__file__).resolve().parent
FIXTURE = TESTS_DIR / "fixtures" / "sample_run"


def _load_make_fixture():
    # Loaded by path so it works whether or not tests/ is a package.
    spec = importlib.util.spec_from_file_location(
        "make_fixture", TESTS_DIR / "make_fixture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


make_fixture = _load_make_fixture()


def canonical(data) -> str:
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sample_state() -> GameState:
    return initial_state(make_fixture.build_map(), load_default_catalog(), Settings(seed=42))


def manifest_for(run_id: str) -> dict:
    return {"format": "frontlines.run", "version": 1, "run_id": run_id,
            "created": "2026-12-04T18:30:00Z", "settings": Settings(seed=42).to_dict(),
            "nations": [], "status": "running", "latest_turn": 0, "outcome": None,
            "totals": {"cost_usd": 0.0, "by_nation": {}}}


# --- atomic_write_json -------------------------------------------------------

def test_atomic_write_json_exact_bytes(tmp_path):
    path = tmp_path / "out.json"
    atomic_write_json(path, {"b": [1, 2.5, None, True], "a": {"name": "Köln 名前", "x": 1}})
    expected = (
        '{\n'
        ' "a": {\n'
        '  "name": "Köln 名前",\n'
        '  "x": 1\n'
        ' },\n'
        ' "b": [\n'
        '  1,\n'
        '  2.5,\n'
        '  null,\n'
        '  true\n'
        ' ]\n'
        '}\n'
    )
    assert path.read_bytes() == expected.encode("utf-8")


def test_atomic_write_json_compact(tmp_path):
    path = tmp_path / "out.json"
    data = {"b": [1, 2.5, None], "a": {"name": "Köln, ok: yes", "x": []}}
    atomic_write_json(path, data, compact=True)
    assert path.read_bytes() == \
        '{"a":{"name":"Köln, ok: yes","x":[]},"b":[1,2.5,null]}\n'.encode("utf-8")
    assert read_json(path) == data


def test_atomic_write_json_is_lf_only_and_byte_stable(tmp_path):
    state = sample_state()
    data = make_turn_file(state, None)
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    atomic_write_json(first, data)
    # The same content built again, with keys in another order.
    again = make_turn_file(GameState.from_dict(state.to_dict()), None)
    atomic_write_json(second, dict(reversed(list(again.items()))))
    raw = first.read_bytes()
    assert raw == second.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"}\n") and not raw.endswith(b"\n\n")
    assert raw.decode("utf-8") == canonical(data)
    # Writing over an existing file gives the same bytes again.
    atomic_write_json(first, data)
    assert first.read_bytes() == raw
    assert read_json(first) == data


def test_atomic_write_json_replaces_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "out.json"
    atomic_write_json(path, {"n": 1})
    atomic_write_json(path, {"n": 2})
    assert read_json(path) == {"n": 2}
    assert [p.name for p in tmp_path.iterdir()] == ["out.json"]


def test_atomic_write_json_failure_keeps_the_old_file(tmp_path):
    path = tmp_path / "out.json"
    atomic_write_json(path, {"n": 1})
    with pytest.raises(TypeError):
        atomic_write_json(path, {"n": object()})
    assert read_json(path) == {"n": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["out.json"]


def test_atomic_write_json_uses_a_temp_file_in_the_same_directory(tmp_path, monkeypatch):
    calls = []
    real_replace = os.replace

    def spy(src, dst):
        calls.append((Path(src), Path(dst)))
        assert Path(src).exists()
        real_replace(src, dst)

    monkeypatch.setattr(storage.os, "replace", spy)
    path = tmp_path / "out.json"
    atomic_write_json(path, {"n": 1})
    (src, dst), = calls
    assert dst == path
    assert src.parent == path.parent and src != path
    assert src.name.endswith(".tmp")


def test_atomic_write_json_retries_when_the_target_is_busy(tmp_path, monkeypatch):
    attempts = []
    real_replace = os.replace

    def busy_twice(src, dst):
        attempts.append(1)
        if len(attempts) <= 2:
            raise PermissionError("in use")
        real_replace(src, dst)

    monkeypatch.setattr(storage.os, "replace", busy_twice)
    monkeypatch.setattr(storage.time, "sleep", lambda seconds: None)
    path = tmp_path / "out.json"
    atomic_write_json(path, {"n": 1})
    assert len(attempts) == 3
    assert read_json(path) == {"n": 1}


def test_atomic_write_json_gives_up_in_the_end(tmp_path, monkeypatch):
    def always_busy(src, dst):
        raise PermissionError("in use")

    monkeypatch.setattr(storage.os, "replace", always_busy)
    monkeypatch.setattr(storage.time, "sleep", lambda seconds: None)
    with pytest.raises(PermissionError):
        atomic_write_json(tmp_path / "out.json", {"n": 1})
    assert list(tmp_path.iterdir()) == []


# --- small helpers -----------------------------------------------------------

def test_turn_file_name():
    assert turn_file_name(0) == "turn_0000.json"
    assert turn_file_name(7) == "turn_0007.json"
    assert turn_file_name(600) == "turn_0600.json"
    assert turn_file_name(12345) == "turn_12345.json"
    for bad in (-1, "7", 1.0, None, True):
        with pytest.raises(ValueError):
            turn_file_name(bad)


def test_empty_record():
    record = empty_record(["ardenia", "valmark"])
    assert record == {
        "events": [],
        "orders": {"ardenia": None, "valmark": None},
        "rejections": {"ardenia": [], "valmark": []},
        "leaders": {},
    }
    assert record["rejections"]["ardenia"] is not record["rejections"]["valmark"]


def test_make_turn_file():
    state = sample_state()
    data = make_turn_file(state, None)
    assert set(data) == {"format", "version", "turn", "date", "state", "record", "beliefs"}
    assert data["format"] == "frontlines.turn" and data["version"] == 1
    assert (data["turn"], data["date"]) == (0, "1918-01")
    assert data["state"] == state.to_dict()
    assert data["record"] == empty_record(["ardenia", "valmark"])
    assert data["beliefs"] == {}
    record = {"events": [{"type": "income", "nation": "ardenia", "amount": 19}],
              "orders": {}, "rejections": {}, "leaders": {}}
    assert make_turn_file(state, record)["record"] == record


# --- RunDir --------------------------------------------------------------------

def test_run_dir_create_and_load(tmp_path):
    game_map, catalog = make_fixture.build_map(), load_default_catalog()
    run_dir = RunDir.create(tmp_path / "runs", "test-run", game_map, catalog,
                            manifest_for("test-run"))
    assert run_dir.path == tmp_path / "runs" / "test-run"
    assert sorted(p.name for p in run_dir.path.iterdir()) == [
        "catalog.json", "map.json", "run.json", "turns"]
    assert (run_dir.path / "turns").is_dir()
    assert run_dir.load_map() == game_map
    assert run_dir.load_catalog() == catalog
    assert run_dir.read_manifest() == manifest_for("test-run")
    # A second handle on the same directory sees the same run.
    assert RunDir(run_dir.path).load_map() == game_map

    changed = manifest_for("test-run") | {"latest_turn": 3}
    run_dir.write_manifest(changed)
    assert run_dir.read_manifest() == changed


def test_run_dir_create_refuses_an_existing_run_and_bad_ids(tmp_path):
    game_map, catalog = make_fixture.build_map(), load_default_catalog()
    RunDir.create(tmp_path, "one", game_map, catalog, manifest_for("one"))
    with pytest.raises(FileExistsError):
        RunDir.create(tmp_path, "one", game_map, catalog, manifest_for("one"))
    for bad in ("", ".", "..", "a/b", "a\\b", "c:x"):
        with pytest.raises(ValueError):
            RunDir.create(tmp_path, bad, game_map, catalog, manifest_for("x"))


def test_turn_file_round_trip_through_run_dir(tmp_path):
    game_map, catalog = make_fixture.build_map(), load_default_catalog()
    run_dir = RunDir.create(tmp_path, "rt", game_map, catalog, manifest_for("rt"))
    state = sample_state()
    run_dir.write_turn(state, None)

    later = state.copy()
    later.turn, later.date = 12, "1919-01"
    later.units["u3"].order.type, later.units["u3"].order.target = "move", "r07"
    later.units["u3"].strength = 4.5
    later.new_unit("valmark", "cavalry", "r08", catalog)
    record = {
        "events": [{"type": "move", "unit": "u3", "nation": "ardenia",
                    "from": "r06", "to": "r07", "tick": 1}],
        "orders": {"ardenia": {"unit_orders": [], "builds": [], "commentary": "é"},
                   "valmark": None},
        "rejections": {"ardenia": [], "valmark": []},
        "leaders": {},
    }
    run_dir.write_turn(later, record)

    assert sorted(p.name for p in (run_dir.path / "turns").iterdir()) == [
        "turn_0000.json", "turn_0012.json"]
    first = run_dir.read_turn(0)
    assert GameState.from_dict(first["state"]) == state
    assert first["record"] == empty_record(["ardenia", "valmark"])
    loaded = run_dir.read_turn(12)
    assert (loaded["turn"], loaded["date"]) == (12, "1919-01")
    assert GameState.from_dict(loaded["state"]) == later
    assert loaded["record"] == record
    assert loaded == make_turn_file(later, record)

    # Writing the loaded state again gives the same bytes.
    path = run_dir.path / "turns" / "turn_0012.json"
    before = path.read_bytes()
    run_dir.write_turn(GameState.from_dict(loaded["state"]), loaded["record"])
    assert path.read_bytes() == before
    assert b"\r" not in before


def test_run_dir_reads_check_the_format(tmp_path):
    game_map, catalog = make_fixture.build_map(), load_default_catalog()
    run_dir = RunDir.create(tmp_path, "bad", game_map, catalog, manifest_for("bad"))
    atomic_write_json(run_dir.path / "turns" / "turn_0000.json",
                      {"format": "frontlines.map", "version": 1})
    with pytest.raises(ValueError, match="frontlines.turn"):
        run_dir.read_turn(0)
    with pytest.raises(FileNotFoundError):
        run_dir.read_turn(1)
    run_dir.write_manifest({"format": "frontlines.run", "version": 2})
    with pytest.raises(ValueError, match="version"):
        run_dir.read_manifest()


# --- the sample run in tests/fixtures ----------------------------------------

# Contracts section 3.5: the fields of each event type, besides "type".
EVENT_FIELDS = {
    "order_set": {"nation", "units", "order"},
    "build_started": {"nation", "unit_type", "region", "cost"},
    "move": {"unit", "nation", "from", "to", "tick"},
    "move_blocked": {"unit", "nation", "from", "to", "tick", "reason"},
    "battle": {"tick", "kind", "region", "attacker", "defender", "attacker_units",
               "defender_units", "origins", "rounds", "result", "losses"},
    "retreat": {"unit", "nation", "from", "to", "tick"},
    "unit_destroyed": {"unit", "nation", "unit_type", "region", "cause"},
    "capture": {"region", "from_owner", "to_owner", "tick"},
    "unit_built": {"unit", "nation", "unit_type", "region"},
    "build_delayed": {"nation", "unit_type", "region", "reason"},
    "build_lost": {"nation", "unit_type", "region"},
    "income": {"nation", "amount"},
    "game_over": {"outcome"},
}
NATIONS = ["ardenia", "valmark"]


@pytest.fixture(scope="module")
def run():
    """The fixture run, loaded through the real loading code."""
    run_dir = RunDir(FIXTURE)
    manifest = run_dir.read_manifest()
    turns = [run_dir.read_turn(n) for n in range(manifest["latest_turn"] + 1)]
    return {
        "manifest": manifest,
        "settings": Settings.from_dict(manifest["settings"]),
        "map": run_dir.load_map(),
        "catalog": run_dir.load_catalog(),
        "turns": turns,
        "states": [GameState.from_dict(turn["state"]) for turn in turns],
    }


def all_events(run):
    return [event for turn in run["turns"] for event in turn["record"]["events"]]


def test_fixture_has_exactly_the_expected_files():
    files = sorted(p.relative_to(FIXTURE).as_posix() for p in FIXTURE.rglob("*") if p.is_file())
    assert files == ["catalog.json", "map.json", "run.json"] + [
        f"turns/turn_{n:04d}.json" for n in range(6)]


def test_fixture_files_are_canonical_json():
    for path in FIXTURE.rglob("*.json"):
        raw = path.read_bytes()
        assert b"\r" not in raw, path
        assert raw.decode("utf-8") == canonical(json.loads(raw)), path


def test_fixture_loads_through_from_dict(run):
    game_map, catalog = run["map"], run["catalog"]
    game_map.validate()
    assert GameMap.from_dict(game_map.to_dict()) == game_map
    assert game_map.to_dict() == read_json(FIXTURE / "map.json")
    assert 10 <= len(game_map.regions) <= 12
    assert len({region.terrain for region in game_map.regions.values()}) >= 4
    assert sum(region.city for region in game_map.regions.values()) >= 2
    assert all(region.terrain in catalog.terrain for region in game_map.regions.values())

    assert catalog == load_default_catalog().for_settings(Settings(seed=42))
    assert Catalog.from_dict(catalog.to_dict()) == catalog
    # The fixture game has tech off, so it plays by the phase 4 catalog (13.2).
    assert (FIXTURE / "catalog.json").read_bytes() == (
        FIXTURE.parent / "catalog_phase4.json").read_bytes()

    assert Settings.from_dict(run["settings"].to_dict()) == run["settings"]
    assert run["settings"].to_dict() == run["manifest"]["settings"]

    assert len(run["turns"]) >= 6
    for number, (turn, state) in enumerate(zip(run["turns"], run["states"])):
        assert set(turn) == {"format", "version", "turn", "date", "state", "record",
                             "beliefs"}
        assert turn["turn"] == state.turn == number
        assert turn["date"] == state.date == add_months("1918-01", number)
        assert turn["beliefs"] == {}
        assert state.to_dict() == turn["state"]
        assert set(turn["record"]) == {"events", "orders", "rejections", "leaders"}
        assert set(state.nations) == set(NATIONS)
        assert set(state.owners) == set(game_map.regions)
        ids = [unit["id"] for unit in turn["state"]["units"]]
        assert ids == sorted(ids, key=unit_sort_key)


def test_fixture_turn_0_is_the_initial_state(run):
    assert run["states"][0] == initial_state(run["map"], run["catalog"], run["settings"])
    assert run["turns"][0]["record"] == empty_record(NATIONS)


def test_fixture_manifest(run):
    manifest = run["manifest"]
    assert set(manifest) == {"format", "version", "run_id", "created", "settings",
                             "nations", "status", "latest_turn", "outcome", "totals"}
    assert manifest["run_id"] == FIXTURE.name
    assert manifest["status"] == "finished"
    assert manifest["latest_turn"] == len(run["turns"]) - 1 == 5
    assert [n["id"] for n in manifest["nations"]] == [n.id for n in run["map"].nations]
    for entry, nation in zip(manifest["nations"], run["map"].nations):
        assert set(entry) == {"id", "name", "color", "leader"}
        assert (entry["name"], entry["color"]) == (nation.name, nation.color)
    assert sorted(n["leader"]["kind"] for n in manifest["nations"]) == ["claude", "scripted"]

    final = run["states"][-1]
    assert final.status == "finished"
    assert manifest["outcome"] == final.outcome
    assert final.outcome["type"] == "capital_capture"
    winner = final.outcome["winner"]
    loser = run["map"].enemy_of(winner)
    assert final.owners[run["map"].nation(loser).capital] == winner
    assert final.outcome["turn"] == 5
    for nation_id in NATIONS:
        assert final.outcome["strength"][nation_id] == {
            "units": len(final.units_of(nation_id)),
            "total_strength": round(sum(u.strength for u in final.units_of(nation_id)), 1),
            "regions": sum(1 for owner in final.owners.values() if owner == nation_id),
            "production_points": final.nations[nation_id].production_points,
        }
    assert all(state.status == "running" and state.outcome is None
               for state in run["states"][:-1])

    # Totals are the sums of the per-turn leader records.
    for nation_id in NATIONS:
        records = [turn["record"]["leaders"][nation_id] for turn in run["turns"][1:]]
        assert manifest["totals"]["by_nation"][nation_id] == {
            "cost_usd": round(sum(r["cost_usd"] for r in records), 6),
            "input_tokens": sum(r["usage"]["input_tokens"] for r in records),
            "output_tokens": sum(r["usage"]["output_tokens"] for r in records),
        }
    assert manifest["totals"]["cost_usd"] == round(
        sum(t["cost_usd"] for t in manifest["totals"]["by_nation"].values()), 6)
    assert manifest["totals"]["cost_usd"] > 0


def test_fixture_has_every_event_type_with_the_exact_fields(run):
    events = all_events(run)
    assert {event["type"] for event in events} == set(EVENT_FIELDS)
    for event in events:
        expected = EVENT_FIELDS[event["type"]] | {"type"}
        if event["type"] == "battle" and event["kind"] == "clash":
            expected = expected | {"winner"}
        assert set(event) == expected, event

    battles = [event for event in events if event["type"] == "battle"]
    assert {battle["kind"] for battle in battles} == {"assault", "clash"}
    assert {battle["result"] for battle in battles} == {"attacker_won", "defender_held"}
    assert any(len(battle["origins"]) > 1 for battle in battles
               if battle["kind"] == "assault")
    for battle in battles:
        assert {battle["attacker"], battle["defender"]} == set(NATIONS)
        assert set(battle["losses"]) == set(NATIONS)
        for side in battle["losses"].values():
            assert set(side) == {"strength_lost", "destroyed"}
        if battle["kind"] == "clash":
            assert battle["attacker"] == min(NATIONS)
            assert battle["winner"] in NATIONS + [None]
            assert len(battle["origins"]) == 2 and battle["region"] in battle["origins"]

    assert {e["cause"] for e in events if e["type"] == "unit_destroyed"} == {
        "combat", "no_retreat"}
    assert {e["reason"] for e in events
            if e["type"] in ("move_blocked", "build_delayed")} == {"capacity"}
    assert {e["tick"] for e in events if e["type"] == "move"} == {1, 2}
    for event in events:
        if event["type"] == "order_set":
            assert event["order"] in (
                [{"type": "hold"}] + [{"type": "move", "target": rid}
                                      for rid in run["map"].regions])
    # The game ends once, with the last event of the last turn.
    assert [e["type"] for e in events].count("game_over") == 1
    assert run["turns"][-1]["record"]["events"][-1] == {
        "type": "game_over", "outcome": run["states"][-1].outcome}


def test_fixture_records_are_filled_in(run):
    kinds = {}
    rejections = []
    for turn in run["turns"][1:]:
        record = turn["record"]
        assert record["events"]
        assert set(record["orders"]) == set(record["rejections"]) == set(NATIONS)
        assert set(record["leaders"]) == set(NATIONS)
        for nation_id in NATIONS:
            orders = record["orders"][nation_id]
            assert set(orders) == {"unit_orders", "builds", "commentary"}
            for item in orders["unit_orders"]:
                assert set(item) == {"unit_ids", "action", "target"}
            for item in orders["builds"]:
                assert set(item) == {"unit_type", "region", "count"}
            for rejection in record["rejections"][nation_id]:
                assert set(rejection) == {"order", "reason"}
                assert rejection["reason"]
                rejections.append(rejection)
            leader = record["leaders"][nation_id]
            assert set(leader) == {"kind", "model", "commentary", "missed_deadline",
                                   "miss_reason", "latency_s", "usage", "cost_usd"}
            assert set(leader["usage"]) == {
                "input_tokens", "output_tokens", "cache_read_input_tokens",
                "cache_creation_input_tokens"}
            assert leader["commentary"] == orders["commentary"] != ""
            assert leader["missed_deadline"] is False and leader["miss_reason"] is None
            kinds.setdefault(nation_id, set()).add(leader["kind"])
            if leader["kind"] == "scripted":
                assert leader["model"] is None
                assert leader["latency_s"] == 0.0 and leader["cost_usd"] == 0.0
                assert set(leader["usage"].values()) == {0}
            else:
                assert leader["model"]
                assert leader["latency_s"] > 0 and leader["cost_usd"] > 0
                assert leader["usage"]["input_tokens"] > 0
                assert leader["usage"]["output_tokens"] > 0
    assert sorted(kinds.values(), key=sorted) == [{"claude"}, {"scripted"}]
    assert len(rejections) >= 1


def test_fixture_events_agree_with_the_states(run):
    game_map, catalog = run["map"], run["catalog"]
    for before, turn, after in zip(run["states"], run["turns"][1:], run["states"][1:]):
        where = {unit.id: unit.region for unit in before.units.values()}
        owners = dict(before.owners)
        fought, spent = set(), {nation_id: 0 for nation_id in NATIONS}
        income = {}
        for event in turn["record"]["events"]:
            kind = event["type"]
            if kind in ("move", "retreat", "move_blocked"):
                assert where[event["unit"]] == event["from"], event
                assert event["to"] in game_map.regions[event["from"]].neighbors, event
                assert before.units[event["unit"]].nation == event["nation"]
                if kind != "move_blocked":
                    where[event["unit"]] = event["to"]
                if kind == "retreat":
                    assert owners[event["to"]] == event["nation"], event
            elif kind == "capture":
                assert owners[event["region"]] == event["from_owner"], event
                owners[event["region"]] = event["to_owner"]
            elif kind == "battle":
                for unit_id in event["attacker_units"]:
                    assert before.units[unit_id].nation == event["attacker"]
                    assert where[unit_id] in event["origins"], event
                for unit_id in event["defender_units"]:
                    assert before.units[unit_id].nation == event["defender"]
                units = event["attacker_units"] + event["defender_units"]
                assert all(unit_id in where for unit_id in units), event
                fought.update(units)
                lost = [u for side in event["losses"].values() for u in side["destroyed"]]
                assert set(lost) <= set(units)
            elif kind == "unit_destroyed":
                unit = before.units[event["unit"]]
                assert (unit.nation, unit.type) == (event["nation"], event["unit_type"])
                assert where.pop(event["unit"]) == event["region"], event
            elif kind == "unit_built":
                assert event["unit"] not in before.units
                assert owners[event["region"]] == event["nation"]
                assert game_map.regions[event["region"]].city
                where[event["unit"]] = event["region"]
                built = after.units[event["unit"]]
                assert (built.nation, built.type) == (event["nation"], event["unit_type"])
                assert built.strength == catalog.units[built.type].max_strength
            elif kind == "build_started":
                assert event["cost"] == catalog.units[event["unit_type"]].cost
                spent[event["nation"]] += event["cost"]
            elif kind == "build_lost":
                assert owners[event["region"]] != event["nation"], event
            elif kind == "income":
                income[event["nation"]] = event["amount"]

        assert where == {unit.id: unit.region for unit in after.units.values()}
        assert owners == after.owners
        for nation_id in NATIONS:
            earned = sum(game_map.regions[rid].resources["production"]
                         for rid, owner in after.owners.items() if owner == nation_id)
            assert income[nation_id] == after.nations[nation_id].income == earned
            assert after.nations[nation_id].production_points == (
                before.nations[nation_id].production_points
                - spent[nation_id] + earned)
        for unit in after.units.values():
            most = catalog.units[unit.type].max_strength
            assert 0 < unit.strength <= most
            assert owners[unit.region] == unit.nation
            if unit.id in before.units:
                was = before.units[unit.id].strength
                if unit.id in fought:
                    assert unit.strength <= was
                else:
                    assert unit.strength == min(most, round(was + 1.0, 1))
        for region_id, region in game_map.regions.items():
            for nation_id in NATIONS:
                assert len(after.units_in(region_id, nation_id)) <= region.capacity


def test_fixture_polygons_tile_the_map(run):
    game_map = run["map"]
    regions = game_map.regions
    total = 0.0
    for region in regions.values():
        assert region.center is not None and len(region.polygon) >= 3
        xs = [x for x, _ in region.polygon]
        ys = [y for _, y in region.polygon]
        assert 0 <= min(xs) and max(xs) <= game_map.width
        assert 0 <= min(ys) and max(ys) <= game_map.height
        assert min(xs) < region.center[0] < max(xs)
        assert min(ys) < region.center[1] < max(ys)
        points = region.polygon
        total += abs(sum(
            x1 * y2 - x2 * y1
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
        )) / 2
    # Together the regions cover the whole map area exactly once.
    assert total == pytest.approx(game_map.width * game_map.height)
    # Two regions are neighbours exactly when they share an edge.
    for a in regions.values():
        for b in regions.values():
            if a.id < b.id:
                shared = len(set(a.polygon) & set(b.polygon))
                assert (shared >= 2) == (b.id in a.neighbors), (a.id, b.id)


def test_make_fixture_reproduces_the_committed_files(tmp_path):
    built = make_fixture.build(tmp_path)
    assert built == tmp_path / FIXTURE.name

    def snapshot(root):
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in sorted(root.rglob("*")) if p.is_file()}

    first = snapshot(built)
    assert first == snapshot(FIXTURE)
    # Running it again over the existing directory changes nothing, and a
    # stale turn file from an earlier, longer story is cleared away.
    (built / "turns" / "turn_0009.json").write_text("{}", encoding="utf-8")
    make_fixture.build(tmp_path)
    assert snapshot(built) == first


# --- phase 2: beliefs in the turn file ------------------------------------------

BELIEFS = {
    "ardenia": {"visible": ["r05", "r06"], "recon": [],
                "enemy_units": [{"id": "u9", "type": "tank", "region": "r06",
                                 "strength": 7.0, "seen_turn": 0}]},
    "valmark": {"visible": ["r08"], "recon": ["r07", "r08"], "enemy_units": []},
}


def test_make_turn_file_holds_the_beliefs_given():
    state = sample_state()
    assert make_turn_file(state, None, None)["beliefs"] == {}
    data = make_turn_file(state, None, BELIEFS)
    assert data["beliefs"] == BELIEFS
    # A copy: changing the turn file's dict leaves the caller's alone.
    data["beliefs"]["ardenia"]["visible"].append("r99")
    assert BELIEFS["ardenia"]["visible"] == ["r05", "r06"]


def test_write_turn_with_beliefs(tmp_path):
    game_map, catalog = make_fixture.build_map(), load_default_catalog()
    run_dir = RunDir.create(tmp_path, "fog", game_map, catalog, manifest_for("fog"))
    state = sample_state()
    run_dir.write_turn(state, None, BELIEFS)
    loaded = run_dir.read_turn(0)
    assert loaded["beliefs"] == BELIEFS
    assert loaded == make_turn_file(state, None, BELIEFS)
    path = run_dir.turn_path(0)
    before = path.read_bytes()
    run_dir.write_turn(GameState.from_dict(loaded["state"]), loaded["record"],
                       loaded["beliefs"])
    assert path.read_bytes() == before
    # No beliefs (fog off) writes {} and the same bytes as a phase 1 call.
    run_dir.write_turn(state, None, None)
    plain = path.read_bytes()
    run_dir.write_turn(state, None)
    assert path.read_bytes() == plain
    assert run_dir.read_turn(0)["beliefs"] == {}


# --- phase 3: workspaces (contracts 8.2) -------------------------------------

def test_make_turn_file_writes_workspaces_only_when_given():
    state = sample_state()
    assert "workspaces" not in make_turn_file(state, None)
    assert "workspaces" not in make_turn_file(state, None, {"x": {}})
    workspaces = {"ardenia": {"plan": {"text": "go", "written_turn": 1}}, "valmark": {}}
    made = make_turn_file(state, None, None, workspaces)
    assert made["workspaces"] == workspaces and made["beliefs"] == {}
    workspaces["ardenia"]["plan"]["text"] = "changed"
    assert made["workspaces"]["ardenia"]["plan"]["text"] == "go"      # a copy
    assert make_turn_file(state, None, workspaces={})["workspaces"] == {}


def test_write_turn_round_trips_workspaces(tmp_path):
    game_map, catalog = make_fixture.build_map(), load_default_catalog()
    run_dir = RunDir.create(tmp_path, "mem", game_map, catalog, manifest_for("mem"))
    state = sample_state()
    workspaces = {"ardenia": {"nötes": {"text": "line 1\nline 2 — \"q\"",
                                             "written_turn": 3}}, "valmark": {}}
    run_dir.write_turn(state, None, None, workspaces)
    assert run_dir.read_turn(0)["workspaces"] == workspaces
    run_dir.write_turn(state, None)
    assert "workspaces" not in run_dir.read_turn(0)
