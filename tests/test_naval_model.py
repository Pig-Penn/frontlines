"""Navy in the settings, the catalog, the state, the setup and the command
line (docs/contracts.md 15.2, 15.3), and the functions of ``naval.py`` that
only read a state (15.4)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines import cli, mapgen
from frontlines.cli import main
from frontlines.engine.resolve import resolve_turn
from frontlines.mapgen import generate_map
from frontlines.model import (
    NAVAL_RULE_DEFAULTS,
    Catalog,
    GameState,
    Settings,
    load_default_catalog,
    ship_sort_key,
)
from frontlines.naval import (
    has_port,
    is_transport,
    is_warship,
    port_zones,
    sea_control,
    uses_navy,
)
from frontlines.setup import initial_state, starting_port
from frontlines.storage import RunDir, read_json

from naval_world import (
    A, B, CALM, FULL, MAP, NAVY, NAVYTECH, ROWS, S, SUPPLY, U, coast_map, world,
)

PHASE5 = (Path(__file__).parent / "fixtures" / "catalog_phase5.json").read_bytes()
PHASE4 = (Path(__file__).parent / "fixtures" / "catalog_phase4.json").read_bytes()


def written(catalog: Catalog) -> bytes:
    """What storage.atomic_write_json writes."""
    return (json.dumps(catalog.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
            + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def test_navy_is_written_only_when_on():
    assert "navy" not in SUPPLY.to_dict()
    assert NAVY.to_dict()["navy"] is True
    assert Settings.from_dict(NAVY.to_dict()) == NAVY
    assert Settings.from_dict({"seed": 1}).navy is False


@pytest.mark.parametrize("data", [
    {"navy": True}, {"navy": True, "economy": True}, {"navy": "yes"}])
def test_navy_needs_the_economy_and_supply(data):
    with pytest.raises(ValueError, match="navy"):
        Settings.from_dict({"seed": 1, **data})


def test_uses_navy_needs_all_three():
    assert uses_navy(NAVY)
    for key in ("economy", "supply", "navy"):
        assert not uses_navy(replace(NAVY, **{key: False}))


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

def test_the_shipped_ships_port_and_rules():
    table = {sid: (s.cost, s.manpower, s.oil, s.steel, s.build_turns, s.attack,
                   s.max_strength, s.speed, s.carries, s.starting)
             for sid, s in FULL.ships.items()}
    assert table == {"destroyer": (20, 4, 1, 2, 2, 5, 10, 2, 0, 2),
                     "battleship": (60, 8, 3, 6, 5, 14, 25, 2, 0, 0),
                     "transport": (15, 2, 1, 1, 2, 0, 6, 2, 2, 1),
                     "cruiser": (35, 6, 2, 4, 3, 9, 16, 2, 0, 0)}         # stage B (16.3)
    port = FULL.buildings["port"]
    assert (port.cost, port.steel, port.build_turns, port.max_level, port.on_capture,
            port.coastal) == (30, 2, 3, 1, "keep", True)
    assert [b for b in FULL.buildings if FULL.buildings[b].coastal] == ["port"]
    assert FULL.rule("landing_attack_mult") == 0.5 and FULL.rule("ship_recovery") == 2.0
    assert Catalog.from_dict(json.loads(PHASE4)).rule("ship_recovery") == 2.0    # the default


def test_the_optional_keys_are_written_only_when_set():
    data = FULL.to_dict()
    assert "carries" not in data["ships"]["destroyer"]
    assert "starting" not in data["ships"]["battleship"]
    assert data["ships"]["transport"]["carries"] == 2
    assert "coastal" not in data["buildings"]["fort"]
    assert "ships" not in json.loads(PHASE5)
    assert Catalog.from_dict(data) == FULL


BAD = {
    "a unit's id": lambda d: d["ships"].update(tank=d["ships"]["destroyer"]),
    "unknown key": lambda d: d["ships"]["destroyer"].update(defense=3),
    "no cost": lambda d: d["ships"]["destroyer"].pop("cost"),
    "speed 0": lambda d: d["ships"]["destroyer"].update(speed=0),
    "strength 0": lambda d: d["ships"]["destroyer"].update(max_strength=0),
    "negative attack": lambda d: d["ships"]["destroyer"].update(attack=-1),
    "negative carries": lambda d: d["ships"]["transport"].update(carries=-1),
    "coastal not a boolean": lambda d: d["buildings"]["port"].update(coastal=1),
    "negative rule": lambda d: d["rules"].update(ship_recovery=-1),
    "rule not a number": lambda d: d["rules"].update(landing_attack_mult="half"),
    "ships not an object": lambda d: d.update(ships=[]),
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_a_bad_naval_catalog_is_refused(name):
    data = load_default_catalog().to_dict()
    BAD[name](data)
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


def test_for_settings_strips_tech_and_navy_independently():
    # Phase 6 (17.1): with command off the command rules go; with it on and
    # tech and navy in play there is nothing to strip.
    assert FULL.for_settings(replace(NAVYTECH, command=True, command_nations=(A,),
                                     adviser_nations=(A,), collapse=True,
                                     peace=True, designs=True)) is FULL
    tech_only = FULL.for_settings(replace(NAVYTECH, navy=False))
    assert written(tech_only) == PHASE5
    assert written(FULL.for_settings(replace(NAVYTECH, supply=False))) == PHASE5
    assert written(FULL.for_settings(SUPPLY)) == PHASE4
    navy_only = FULL.for_settings(NAVY)
    # Without tech the cruiser, which needs naval 1, goes too (16.3).
    assert navy_only.ships == {sid: ship for sid, ship in FULL.ships.items()
                               if sid != "cruiser"} and "port" in navy_only.buildings
    assert navy_only.tech == {} and sorted(navy_only.units) == [
        "artillery", "cavalry", "infantry", "tank"]
    assert all(key in navy_only.rules for key in NAVAL_RULE_DEFAULTS)
    for settings in (NAVYTECH, NAVY, SUPPLY, replace(NAVYTECH, navy=False)):
        once = FULL.for_settings(settings)
        assert once.for_settings(settings) is once
    assert FULL == load_default_catalog()                     # never changed


def test_any_naval_content_alone_counts_as_something_to_strip():
    for part in ("rule", "building", "ship"):
        catalog = Catalog.from_dict(json.loads(PHASE4))
        if part == "rule":
            catalog.rules["ship_recovery"] = 1.0
        elif part == "building":
            catalog.buildings["port"] = replace(FULL.buildings["port"])
        else:
            catalog.ships["destroyer"] = replace(FULL.ships["destroyer"])
        assert written(catalog.for_settings(SUPPLY)) == PHASE4


def test_buildable_finds_units_then_ships():
    assert FULL.buildable("tank") is FULL.units["tank"]
    assert FULL.buildable("destroyer") is FULL.ships["destroyer"]
    assert FULL.buildable("port") is None


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

def test_ship_ids_sort_by_number():
    assert sorted(["n10", "n9"], key=ship_sort_key) == ["n9", "n10"]
    for bad in ("u1", "n", "n1x", None, 3):
        with pytest.raises(ValueError):
            ship_sort_key(bad)


def test_the_state_round_trips_and_lists_ships_by_number():
    state = world(ships=[S("n10", B, "battleship", "s04", move="s02", strength=12.5),
                         S("n9", A, "transport", "s02")])
    state.sea_control = sea_control(state, FULL)
    data = state.to_dict()
    assert data["ships"] == [
        {"id": "n9", "nation": A, "type": "transport", "zone": "s02", "strength": 6.0,
         "order": {"type": "hold"}},
        {"id": "n10", "nation": B, "type": "battleship", "zone": "s04", "strength": 12.5,
         "order": {"type": "move", "target": "s02"}}]
    assert data["next_ship_seq"] == 11 and data["sea_control"] == {"s04": B}
    again = GameState.from_dict(json.loads(json.dumps(data)))
    assert again == state and again.to_dict() == data


def test_without_navy_the_state_has_no_naval_keys():
    state = world()
    state.ships = None
    data = state.to_dict()
    assert not {"ships", "next_ship_seq", "sea_control"} & set(data)
    again = GameState.from_dict(data)
    assert again.ships is None and again.next_ship_seq == 1
    state.ships = {}
    assert state.to_dict()["ships"] == [] and state.to_dict()["sea_control"] == {}
    assert GameState.from_dict(state.to_dict()).ships == {}


def test_a_bad_ship_is_refused():
    data = world(ships=[S("n1", A, "destroyer", "s01")]).to_dict()
    for change in (lambda d: d["ships"].append(d["ships"][0]),
                   lambda d: d["ships"][0].update(id="u1"),
                   lambda d: d["ships"][0].pop("zone"),
                   lambda d: d["ships"][0].update(strength=-1),
                   lambda d: d.pop("next_ship_seq")):
        broken = json.loads(json.dumps(data))
        change(broken)
        with pytest.raises(ValueError):
            GameState.from_dict(broken)


def test_a_copy_shares_no_ship():
    state = world(ships=[S("n1", A, "destroyer", "s01", move="s02")])
    other = state.copy()
    assert other == state
    other.ships["n1"].order.target = "s05"
    other.ships["n1"].strength = 1.0
    other.new_ship(A, "transport", "s01", FULL)
    assert state.ships["n1"].order.target == "s02" and state.ships["n1"].strength == 10.0
    assert list(state.ships) == ["n1"] and state.next_ship_seq == 2


def test_new_ship_and_the_lists():
    state = world(ships=[S("n2", A, "destroyer", "s01"), S("n10", A, "destroyer", "s01"),
                         S("n3", B, "destroyer", "s01")])
    ship = state.new_ship(B, "battleship", "s05", FULL)
    assert (ship.id, ship.strength, ship.order.type) == ("n11", 25.0, "hold")
    assert [s.id for s in state.ships_in("s01")] == ["n2", "n3", "n10"]
    assert [s.id for s in state.ships_in("s01", A)] == ["n2", "n10"]
    assert [s.id for s in state.ships_of(B)] == ["n3", "n11"]
    with pytest.raises(ValueError):
        state.new_ship(B, "tank", "s05", FULL)
    state.ships = None
    assert state.ships_in("s01") == state.ships_of(A) == []
    with pytest.raises(ValueError):
        state.new_ship(B, "destroyer", "s05", FULL)


# ---------------------------------------------------------------------------
# naval.py: what a state shows
# ---------------------------------------------------------------------------

def test_warships_and_transports():
    assert is_warship(FULL, "destroyer") and is_warship(FULL, "battleship")
    assert not is_warship(FULL, "transport") and not is_warship(FULL, "tank")
    assert is_transport(FULL, "transport") and not is_transport(FULL, "destroyer")


def test_sea_control_needs_a_warship_and_no_enemy_warship():
    state = world(ships=[
        S("n1", A, "destroyer", "s05"), S("n2", B, "transport", "s05"),    # A's, transports do not contest
        S("n3", A, "destroyer", "s03"), S("n4", B, "battleship", "s03"),   # contested
        S("n5", A, "transport", "s02"),                                    # no warship
        S("n6", B, "destroyer", "s04"), S("n7", B, "destroyer", "s04")])
    assert list(sea_control(state, FULL).items()) == [("s04", B), ("s05", A)]
    state.ships = None
    assert sea_control(state, FULL) == {}


def test_ports_and_their_zones():
    state = world(ports=("r02", "r05"), owners={"r05": A})
    assert has_port(state, "r02") and not has_port(state, "r01")
    assert port_zones(state, MAP, A) == {"s01", "s02", "s04"}    # a captured port counts
    assert port_zones(state, MAP, B) == set()


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

def test_the_start_of_a_navy_game():
    state = initial_state(MAP, FULL, NAVY)
    # Both capitals are the coastal city farthest from the enemy.
    assert state.buildings == {"r01": {"port": 1}, "r06": {"port": 1}}
    assert [(s.id, s.nation, s.type, s.zone) for s in state.ships.values()] == [
        ("n1", A, "destroyer", "s01"), ("n2", A, "destroyer", "s01"),
        ("n3", A, "transport", "s01"), ("n4", B, "destroyer", "s05"),
        ("n5", B, "destroyer", "s05"), ("n6", B, "transport", "s05")]
    assert state.next_ship_seq == 7
    assert state.sea_control == {"s01": A, "s05": B}
    assert state.cut_off == {A: [], B: []}
    assert GameState.from_dict(state.to_dict()) == state


def test_the_port_prefers_a_city_that_is_not_the_capital_on_a_tie():
    rows = dict(ROWS, r09=(A, "plains", 3, 1, True))
    edges = [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r04", "r05"), ("r05", "r06"),
             ("r05", "r07"), ("r06", "r08"), ("r07", "r08"), ("r02", "r09")]
    inland = coast_map(rows, edges)
    assert starting_port(inland, A) == "r01"                 # r09 is as far, but inland
    coasts = {"s01": ["r01", "r02", "r09"], "s02": ["r03", "r04"], "s03": ["r07"]}
    tied = coast_map(rows, edges, coasts)
    assert starting_port(tied, A) == "r09"
    assert starting_port(tied, B) == "r07"                   # no coastal city: any coast


def test_the_farthest_city_wins_over_the_first_id():
    rows = dict(ROWS, r07=(B, "plains", 3, 1, True), r08=(B, "plains", 3, 1, True))
    far = coast_map(rows, coasts={"s01": ["r01"], "s02": ["r05"], "s03": ["r07", "r08"]})
    assert starting_port(far, B) == "r08"                    # 4 steps from r03, r07 is 3
    assert initial_state(far, FULL, NAVY).ships["n4"].zone == "s03"


def test_fleets_start_apart_where_a_port_has_a_zone_of_its_own():
    # r01 and r06 are the ports; both touch s01.
    apart = coast_map(coasts={"s01": ["r01", "r06"], "s02": ["r06"], "s03": ["r01"]})
    zones = [ship.zone for ship in initial_state(apart, FULL, NAVY).ships.values()]
    assert zones == ["s03"] * 3 + ["s02"] * 3
    together = coast_map(coasts={"s01": ["r01", "r06"], "s02": ["r03"]})
    assert {ship.zone for ship in initial_state(together, FULL, NAVY).ships.values()} == {"s01"}


def test_setup_refuses_what_cannot_have_a_navy():
    bare = coast_map()
    bare.sea_zones = {}
    with pytest.raises(ValueError, match="no sea zones"):
        initial_state(bare, FULL, NAVY)
    assert initial_state(bare, FULL, SUPPLY).ships is None
    landlocked = coast_map(coasts={"s01": ["r01"], "s02": ["r02"]})
    with pytest.raises(ValueError, match=B):
        initial_state(landlocked, FULL, NAVY)
    with pytest.raises(ValueError, match="port"):
        initial_state(MAP, Catalog.from_dict(json.loads(PHASE5)), NAVY)
    with pytest.raises(ValueError, match="supply"):
        initial_state(MAP, FULL, replace(NAVY, supply=False))


def test_zones_without_navy_are_ignored():
    with_zones = initial_state(MAP, FULL, SUPPLY)
    bare = coast_map()
    bare.sea_zones = {}
    assert with_zones == initial_state(bare, FULL, SUPPLY)
    assert "ships" not in with_zones.to_dict() and with_zones.buildings == {}


@pytest.mark.parametrize("seed", [*range(1, 7), 8, 23])
def test_a_generated_map_starts_with_everything_in_supply(seed):
    """Everything starts in supply, except an island the enemy's starting fleet
    shuts off: one whose every way by sea from its owner's port passes a zone
    the enemy controls (16.2 allows it). Seeds 8 and 23 have one."""
    game_map = generate_map(seed, 30, geography=True, economy=True, navy=True)
    state = initial_state(game_map, FULL, replace(NAVYTECH, seed=seed))
    control = sea_control(state, FULL)
    shut_off = []
    for nation_id, regions in state.cut_off.items():
        open_sea = {zone_id for zone_id in game_map.sea_zones
                    if control.get(zone_id) in (None, nation_id)}
        reached = port_zones(state, game_map, nation_id) & open_sea
        frontier = sorted(reached)
        while frontier:
            for neighbor in game_map.sea_zones[frontier.pop()].neighbors:
                if neighbor in open_sea and neighbor not in reached:
                    reached.add(neighbor)
                    frontier.append(neighbor)
        for region_id in regions:
            assert game_map.is_island(region_id), region_id
            assert reached.isdisjoint(game_map.zones_of(region_id)), region_id
            shut_off.append(region_id)
    assert bool(shut_off) == (seed in (8, 23))
    assert len(state.ships) == 6
    ports = sorted(rid for rid in state.buildings if has_port(state, rid))
    assert len(ports) == 2 and all(game_map.regions[rid].city for rid in ports)


def test_resolve_refuses_a_state_that_disagrees_with_the_settings():
    with pytest.raises(ValueError, match="navy"):
        resolve_turn(world(), MAP, FULL, SUPPLY, {})
    state = world()
    state.ships = None
    with pytest.raises(ValueError, match="navy"):
        resolve_turn(state, MAP, FULL, NAVY, {})
    with pytest.raises(ValueError, match="navy"):
        resolve_turn(world(), MAP, FULL, replace(NAVY, supply=False), {})


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def play(tmp_path, run_id, *extra) -> RunDir:
    assert main(["run", "--seed", "3", "--a", "scripted:aggressor", "--b", "scripted:balanced",
                 "--regions", "12", "--turns", "4", "--runs-dir", str(tmp_path),
                 "--run-id", run_id, *extra]) == 0
    return RunDir(tmp_path / run_id)


def files(run: RunDir) -> list:
    out = [read_json(run.map_path), read_json(run.catalog_path)]
    for turn in range(run.read_manifest()["latest_turn"] + 1):
        data = run.read_turn(turn)
        for leader in (data["record"].get("leaders") or {}).values():
            leader.pop("latency_s", None)
        out.append(data)
    return out


@pytest.fixture
def navy_default(monkeypatch):
    monkeypatch.setattr(cli, "NAVY_DEFAULT", True)


def test_no_navy_gives_a_phase_5_run(tmp_path, capsys, navy_default):
    # Phase 5 had no generals: command is on by default since phase 6 (17.1).
    run = play(tmp_path, "off", "--no-navy", "--no-command", "--no-collapse", "--no-peace",
               "--no-designs")
    assert ", no navy" in capsys.readouterr().out
    assert run.catalog_path.read_bytes() == PHASE5
    assert "sea_zones" not in read_json(run.map_path)
    assert "navy" not in run.read_manifest()["settings"]
    assert "ships" not in run.read_turn(4)["state"]


def test_navy_by_default_when_the_constant_is_on(tmp_path, capsys, navy_default):
    run = play(tmp_path, "on")
    assert "no navy" not in capsys.readouterr().out
    assert run.read_manifest()["settings"]["navy"] is True
    # The catalog the settings play by (phase 6: without the command rules
    # when command is off, 17.1).
    settings = Settings.from_dict(run.read_manifest()["settings"])
    assert read_json(run.catalog_path) == FULL.for_settings(settings).to_dict()
    assert read_json(run.map_path)["sea_zones"]
    assert len(run.read_turn(0)["state"]["ships"]) == 6
    assert run.read_manifest()["latest_turn"] == 4


def test_the_hidden_flag_turns_navy_on(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "NAVY_DEFAULT", False)
    assert files(play(tmp_path, "plain")) == files(play(tmp_path, "off", "--no-navy"))
    run = play(tmp_path, "on", "--navy")
    assert run.read_manifest()["settings"]["navy"] is True
    capsys.readouterr()
    assert main(["run", "--help"]) == 0
    shown = capsys.readouterr().out
    assert "--no-navy" in shown and "--navy" not in shown.replace("--no-navy", "")


@pytest.mark.parametrize("flags", [("--no-economy",), ("--no-supply",), ("--flat",)])
def test_navy_stays_off_and_unnamed_where_it_cannot_be(tmp_path, capsys, navy_default, flags):
    run = play(tmp_path, "a", *flags)
    assert "navy" not in run.read_manifest()["settings"]
    assert "sea_zones" not in read_json(run.map_path)
    play(tmp_path, "b", "--no-navy", *flags)
    assert "no navy" not in capsys.readouterr().out


def test_a_map_file_with_zones(tmp_path, capsys, navy_default, monkeypatch):
    # A map with islands needs navy (16.1), so this one has zones and no islands.
    monkeypatch.setattr(mapgen, "island_count", lambda regions: 0)
    path = tmp_path / "m.json"
    path.write_text(json.dumps(generate_map(5, 12, geography=True, economy=True,
                                            navy=True).to_dict()), encoding="utf-8")
    on = play(tmp_path, "on", "--map", str(path))
    assert on.read_manifest()["settings"]["navy"] is True
    capsys.readouterr()
    off = play(tmp_path, "off", "--map", str(path), "--no-navy")
    assert ", no navy" in capsys.readouterr().out
    assert read_json(off.map_path)["sea_zones"]              # kept, and ignored
    assert "ships" not in off.read_turn(4)["state"]
    path.write_text(json.dumps(generate_map(5, 12, geography=True,
                                            economy=True).to_dict()), encoding="utf-8")
    bare = play(tmp_path, "bare", "--map", str(path), "--no-navy")
    assert "no navy" not in capsys.readouterr().out
    assert files(bare)[2:] == files(off)[2:]                 # zones change nothing


def test_resume_keeps_navy(tmp_path, capsys, navy_default):
    run = play(tmp_path, "r")
    manifest = run.read_manifest()
    manifest["settings"]["max_turns"] = 6
    whole = files(play(tmp_path, "six", "--turns", "6"))
    manifest["status"], manifest["outcome"] = "running", None
    # Replay the last turn under the higher limit.
    manifest["latest_turn"] = 3
    run.turn_path(4).unlink()
    run.write_manifest(manifest)
    assert main(["resume", "r", "--runs-dir", str(tmp_path)]) == 0
    assert len(files(run)) == len(whole)
    assert files(run)[-1]["state"] == whole[-1]["state"]
    capsys.readouterr()
