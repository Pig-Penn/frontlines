"""frontlines/battle/runner.py: a battle played and saved (battle contracts 8 to 10).

Most tests use a small stand-in for the simulation, so they say what the runner
does and nothing about how machines fight. The last one plays the real thing.
"""

import copy
import hashlib
import sys
import types
from dataclasses import asdict

import pytest

from battle_machines import Machines
from frontlines.battle import ai, companies, parts, runner      # noqa: F401  ai, companies: loaded before the stand-ins take the place of what they need
from frontlines.battle.admirals import CoastCommander
from frontlines.battle.arena import generate_arena
from frontlines.battle.digging import dig
from frontlines.battle.commanders import ScriptedCommander
from frontlines.battle.model import (FIGHTING, SIDES, TICKS_PER_S, Machine, RoundResult, View,
                                     World)
from frontlines.model import rng_for
from frontlines.storage import read_json

SPECS = {"a": {"kind": "scripted", "strategy": "hunter"},
         "b": {"kind": "scripted", "strategy": "steady"}}
BUILD = {
    "designs": [
        {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard",
         "turret": "medium", "gun": "50"},
        {"name": "Hedge gun", "hull": "mount", "turret": "shield", "gun": "75l",
         "armour": {"turret": {"front": 15}}},
        {"name": "Odd", "hull": "medium", "gun": float("nan")}],
    "force": [{"design": "Tank"}, {"design": "Hedge gun"}, {"design": "Tank"}],
    "plan": "Wait."}


def fake_new_world(catalog, arena, forces, seed):
    world = World(seed, catalog, arena, {}, {})
    for side in SIDES:
        for name, spec in forces[side].specs.items():
            world.specs[f"{side}:{name}"] = spec
        for m in forces[side].machines:
            world.machines[m["id"]] = Machine(m["id"], side, f"{side}:{m['design']}",
                                              [m["x"], m["y"], 0.0], [1.0, 0.0, 0.0, 0.0])
    return world


def fake_play_round(world, orders):
    """Changes the world in ways that show the order of its dicts and any state
    that did not come back whole. Machine b1 is lost in round 2."""
    world.round += 1
    rng = rng_for(world.seed, world.round, "battle:fake")
    events = []
    for m in world.machines.values():
        for i in range(3):
            m.pos[i] += rng.uniform(-1, 1) / 3
        m.order = orders[m.side].get(m.id, m.order)
        m.mind.setdefault("log", []).append(
            [list(world.catalog["guns"]), list(world.spec(m).hull["inside"]), list(world.specs)])
        world.known["a"].setdefault(m.id, {"seen": True, "pos": m.pos})
    if world.round == 2:
        world.machines["b1"].status = "destroyed"
        events.append({"type": "status", "t": 31.0, "unit": "b1", "status": "destroyed",
                       "reason": "ammo", "by": "a1"})
    world.tick += 30 * TICKS_PER_S
    world.hill = {"side": "a", "clock": 12.0}
    if world.round >= world.catalog["end"]["rounds"]:
        world.outcome = {"type": "time", "winner": "a", "turn": world.round, "t": world.t,
                         "left": {"a": 500, "b": 300}}
    return RoundResult(world.round, {"t0": 0.0, "dt": 0.1, "ids": list(world.machines),
                                     "poses": [[m.pos[0] for m in world.machines.values()]]}, events)


class FakeCommander:
    def __init__(self, name):
        self.name = name

    def build(self, catalog, arena, side):
        assert catalog["hulls"]["medium"]["slope"]["front"] < 1      # radians
        return copy.deepcopy(BUILD)

    def command(self, view):
        return {"orders": [{"units": [m.id for m in view.machines], "action": "hold"}],
                "plan": f"{self.name} {view.round}", "odd": float("inf")}


def fake_view_of(world, side, last=None):
    return View(side, world.round, world.t, world.arena, world.catalog, world.specs,
                [m for m in world.machines.values() if m.side == side], world.known[side], world.hill)


def fake_check_orders(world, side, raw):
    accepted = {uid: {"action": "hold"} for order in raw["orders"] for uid in order["units"]}
    return accepted, [{"path": "odd", "reason": "unknown"}]


def install_fakes(monkeypatch, **changes):
    made = {"sim": {"new_world": fake_new_world, "play_round": fake_play_round, "view_of": fake_view_of},
            "orders": {"check_orders": fake_check_orders, "build_schema": None, "orders_schema": None},
            "commanders": {"ScriptedCommander": FakeCommander}}
    for name, contents in made.items():
        module = types.ModuleType(f"frontlines.battle.{name}")
        module.__dict__.update({**contents, **{k: v for k, v in changes.items() if k in contents}})
        monkeypatch.setitem(sys.modules, module.__name__, module)


@pytest.fixture()
def fakes(monkeypatch):
    install_fakes(monkeypatch)


def files(run_dir):
    """Every file of a run but the manifest, which holds the time it was made."""
    return {p.relative_to(run_dir).as_posix(): p.read_bytes()
            for p in sorted(run_dir.rglob("*")) if p.is_file() and p.name != "run.json"}


def test_the_files_of_a_battle(tmp_path, fakes):
    seen = []

    def on_round(data):
        now = read_json(tmp_path / "x" / "run.json")
        assert now["latest_turn"] == data["round"]       # the manifest already names it
        seen.append((data, now["status"]))

    manifest = runner.run_battle(tmp_path, "x", 42, SPECS, on_round, rounds=3)
    run = tmp_path / "x"
    assert manifest == read_json(run / "run.json")
    assert set(files(run)) == {"arena.json", "parts.json", "forces.json", "rounds/round_0001.json",
                               "rounds/round_0002.json", "rounds/round_0003.json"}
    assert [status for _, status in seen] == ["running", "running", "finished"]

    assert manifest["format"] == "frontlines-battle-run" and manifest["version"] == 1
    assert (manifest["mode"], manifest["run_id"], manifest["seed"]) == ("battle", "x", 42)
    assert (manifest["status"], manifest["latest_turn"]) == ("finished", 3)
    assert manifest["settings"] == {"max_turns": 3, "round_s": 30, "budget": 1000, "works": True}
    assert [(n["id"], n["leader"]) for n in manifest["nations"]] == list(SPECS.items())
    assert all(n["name"] and n["color"].startswith("#") for n in manifest["nations"])
    assert manifest["outcome"]["winner"] == "a"

    assert read_json(run / "arena.json") == dig(generate_arena(42), parts.load_catalog()).to_dict()
    raw = parts.battle_json()                           # without the table for planes
    raw["end"]["rounds"] = 3                             # the only change a short battle makes
    assert read_json(run / "parts.json") == raw          # degrees, as people wrote them

    force = read_json(run / "forces.json")["a"]
    assert set(force) == {"raw", "designs", "specs", "machines", "rejections", "plan"}
    assert [m["id"] for m in force["machines"]] == ["a1", "a2", "a3"]
    assert force["plan"] == "Wait." and force["rejections"]
    assert set(force["designs"]) == set(force["specs"]) == {"Tank", "Hedge gun"}

    for number, (data, _) in enumerate(seen, 1):
        path = runner.round_path(run, number)
        assert read_json(path) == data
        assert b": " not in path.read_bytes().split(b'"plan"')[0] and path.read_bytes().count(b"\n") == 1
        assert set(data) == {"format", "version", "round", "orders", "frames", "events", "state"}
        assert data["format"] == "frontlines-battle-round" and data["round"] == number
        assert data["state"]["round"] == number
        for side in SIDES:
            assert set(data["orders"][side]) == {"raw", "accepted", "rejections", "plan"}
        assert data["orders"]["a"]["plan"] == f"hunter {number - 1}"
        assert data["orders"]["a"]["raw"]["odd"] == "inf"        # never a bare Infinity in a file


def test_the_same_battle_gives_the_same_bytes(tmp_path, fakes):
    for name in ("one", "two"):
        runner.run_battle(tmp_path, name, 5, SPECS, rounds=3)
    assert files(tmp_path / "one") == files(tmp_path / "two")


def test_a_battle_lasts_as_long_as_the_catalog_says(tmp_path, fakes):
    manifest = runner.run_battle(tmp_path, "x", 1, SPECS)
    assert manifest["latest_turn"] == manifest["settings"]["max_turns"] == 16


@pytest.mark.parametrize("error, reason", [
    (KeyboardInterrupt(), "interrupted after round 2"),
    (ZeroDivisionError("oh\nno"), "stopped by an error after round 2: ZeroDivisionError: oh no")])
def test_an_interrupted_battle_says_so_and_goes_on_the_same(tmp_path, fakes, error, reason):
    def stop(data):
        if data["round"] == 2:
            raise error

    runner.run_battle(tmp_path, "whole", 5, SPECS, rounds=4)
    with pytest.raises(type(error)):
        runner.run_battle(tmp_path, "cut", 5, SPECS, stop, rounds=4)
    manifest = read_json(tmp_path / "cut" / "run.json")
    assert (manifest["status"], manifest["latest_turn"]) == ("aborted", 2)
    assert manifest["abort_reason"] == reason

    manifest = runner.play_battle(tmp_path / "cut", runner.make_commanders(SPECS))
    assert (manifest["status"], manifest["abort_reason"]) == ("finished", None)
    assert files(tmp_path / "cut") == files(tmp_path / "whole")
    # A finished battle is left alone.
    before = (tmp_path / "cut" / "run.json").read_bytes()
    assert runner.play_battle(tmp_path / "cut", {}) == manifest
    assert (tmp_path / "cut" / "run.json").read_bytes() == before


def test_a_round_that_fails_leaves_no_file(tmp_path, monkeypatch):
    def broken(world, orders):
        world.machines["a1"].pos[0] = float("nan")
        return fake_play_round(world, orders)

    install_fakes(monkeypatch, play_round=broken)
    with pytest.raises(ValueError):
        runner.run_battle(tmp_path, "x", 1, SPECS)
    manifest = read_json(tmp_path / "x" / "run.json")
    assert (manifest["status"], manifest["latest_turn"]) == ("aborted", 0)
    assert list((tmp_path / "x" / "rounds").iterdir()) == []


def test_a_frame_that_is_no_number_leaves_no_file(tmp_path, monkeypatch):
    def broken(world, orders):
        result = fake_play_round(world, orders)
        result.frames["poses"][0][0] = float("nan")         # and the state is sound
        return result

    install_fakes(monkeypatch, play_round=broken)
    with pytest.raises(ValueError, match="not finite"):
        runner.run_battle(tmp_path, "x", 1, SPECS)
    assert read_json(tmp_path / "x" / "run.json")["status"] == "aborted"
    assert list((tmp_path / "x" / "rounds").iterdir()) == []


def test_load_world_gives_back_any_round(tmp_path, fakes):
    states = []
    runner.run_battle(tmp_path, "x", 42, SPECS, lambda data: states.append(data["state"]), rounds=3)
    for number, state in enumerate(states, 1):
        assert runner.load_world(tmp_path / "x", number).to_dict() == state
    start = runner.load_world(tmp_path / "x", 0)
    assert (start.round, start.tick, start.seed) == (0, 0, 42)

    catalog = parts.load_catalog()
    catalog["end"]["rounds"] = 3
    assert start.catalog == catalog
    force = parts.check_force(catalog, start.arena, "a", BUILD)
    assert start.arena == dig(generate_arena(42), catalog)
    for name, spec in force.specs.items():
        assert start.specs[f"a:{name}"] == spec          # tuples and numbers whole
        assert asdict(start.specs[f"a:{name}"]) == asdict(spec)
    with pytest.raises(FileNotFoundError):
        runner.load_world(tmp_path / "x", 4)


def test_mistakes_are_refused_before_anything_is_written(tmp_path, fakes):
    for bad in ({"kind": "claude", "model": "m"}, {"kind": "ollama"},
                {"kind": "scripted", "strategy": "aggressor"}, {}, None):
        with pytest.raises(ValueError):
            runner.run_battle(tmp_path, "x", 1, {**SPECS, "b": bad})
    for rounds in (0, 17, True, 2.0):
        with pytest.raises(ValueError, match="1 to 16"):
            runner.run_battle(tmp_path, "x", 1, SPECS, rounds=rounds)
    for run_id in ("", "..", "a/b", "c:d"):
        with pytest.raises(ValueError, match="run id"):
            runner.run_battle(tmp_path, run_id, 1, SPECS)
    assert list(tmp_path.iterdir()) == []

    runner.run_battle(tmp_path, "x", 1, SPECS, rounds=1)
    before = files(tmp_path / "x")
    with pytest.raises(FileExistsError):
        runner.run_battle(tmp_path, "x", 2, SPECS, rounds=1)
    assert files(tmp_path / "x") == before


def test_a_real_battle(tmp_path):
    """The real simulation: the same bytes twice, and the same again when taken
    up after the first round."""
    class Stop(Exception):
        pass

    def stop(data):
        raise Stop

    manifest = runner.run_battle(tmp_path, "whole", 42, SPECS, rounds=2)
    assert manifest["status"] == "finished" and manifest["latest_turn"] in (1, 2)
    with pytest.raises(Stop):
        runner.run_battle(tmp_path, "cut", 42, SPECS, stop, rounds=2)
    runner.play_battle(tmp_path / "cut", runner.make_commanders(SPECS))
    assert files(tmp_path / "cut") == files(tmp_path / "whole")

    first = read_json(runner.round_path(tmp_path / "whole", 1))
    frames = first["frames"]
    assert set(frames) == {"t0", "dt", "ids", "poses"} and frames["t0"] == 0
    assert all(len(pose) == 9 * len(frames["ids"]) for pose in frames["poses"])
    assert all("type" in event and "t" in event for event in first["events"])
    assert {m["status"] for m in first["state"]["machines"]} <= {FIGHTING, "abandoned", "destroyed"}


@pytest.mark.parametrize("commander, styles, works, planes, field, fingerprint", [
    (Machines, ("hunter", "steady"), False, False, "land", "cdf20160ab5ed2dff52bd74b992d2e7845a240a2362b93b682b36eaff000a671"),
    (ScriptedCommander, ("combined", "steady"), False, False, "land", "8bde61b76f5c4d40bf72eafd1fb7479dfc565bd80d35a76d1ee9333a20228436"),    # squads of all kinds
    (ScriptedCommander, ("steady", "combined"), True, False, "land", "5cc42745820f6b37bdebed1e0741db3010715a6db3ef7818c9cd1aff96a66ccd"),      # with field works
    (ScriptedCommander, ("hunter", "ambusher"), True, True, "land", "4ecbde12491818bc37afecb93c87a7a6fa24630bce1b73b7f14f872dad85e928"),     # with planes and a gun against them
    (CoastCommander, ("raider", "ambusher"), True, False, "coast", "a49ca2833392cd370ff2828825d9ee7a7a32a296a8ab7f870c5033db265c1109"),     # by the sea, with a torpedo boat and a gunboat
])
def test_the_same_on_every_machine(tmp_path, commander, styles, works, planes, field, fingerprint):
    """The fingerprint of a whole battle. CI plays it on Windows and Linux and on
    two versions of Python. A change to the rules or to battle.json changes it:
    then put the new one here. If only one platform disagrees, that is a bug."""
    specs = {side: {"kind": "scripted", "strategy": style} for side, style in zip("ab", styles)}
    commanders = {side: commander(style) for side, style in zip("ab", styles)}
    manifest = runner.play_battle(runner.create_battle(tmp_path, "x", 42, specs, commanders, works=works, planes=planes, field=field), commanders)
    run, digest = tmp_path / "x", hashlib.sha256()
    for path in ["arena.json", "forces.json"] + [f"rounds/round_{n + 1:04d}.json"
                                                 for n in range(manifest["latest_turn"])]:
        digest.update((run / path).read_bytes())
    assert digest.hexdigest() == fingerprint


def test_a_build_no_file_can_hold(tmp_path, monkeypatch):
    """Half a surrogate pair is legal in JSON and cannot be written as UTF-8."""
    class Odd:
        def build(self, catalog, arena, side):
            return {"designs": [{**BUILD["designs"][0], "name": "Tank \ud83d"}],
                    "force": ["Tank \ud83d", {"design": "Tank \ud83d", "at": "\ud83d"}], "plan": "\ud83d"}
    run = runner.create_battle(tmp_path, "x", 1, SPECS, {"a": Odd(), "b": Odd()})
    assert len(read_json(run / "forces.json")["a"]["machines"]) == 2


def test_the_length_of_a_round(tmp_path):
    commanders = runner.make_commanders(SPECS)
    for round_s, rounds in ((15, 32), (5, 96), (60, 8), (7, 69), (30, 16)):
        run = runner.create_battle(tmp_path, f"r{round_s}", 1, SPECS, commanders, round_s=round_s)
        settings = read_json(run / "run.json")["settings"]
        assert (settings["round_s"], settings["max_turns"]) == (round_s, rounds)
    for bad in (4, 61, True, 15.0):
        with pytest.raises(ValueError, match="5 to 60"):
            runner.create_battle(tmp_path, "bad", 1, SPECS, commanders, round_s=bad)
    runner.create_battle(tmp_path, "most", 1, SPECS, commanders, rounds=32, round_s=15)
    with pytest.raises(ValueError, match="1 to 32"):
        runner.create_battle(tmp_path, "bad", 1, SPECS, commanders, rounds=33, round_s=15)

    manifest = runner.run_battle(tmp_path, "short", 42, SPECS, rounds=3, round_s=15)
    assert manifest["latest_turn"] == 3
    ends = [read_json(runner.round_path(tmp_path / "short", n))["state"]["tick"] for n in (1, 2, 3)]
    assert ends == [15 * TICKS_PER_S * n for n in (1, 2, 3)]
