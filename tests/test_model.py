import copy
import json
from pathlib import Path

import pytest

from frontlines import model
from frontlines.model import (
    BuildItem,
    Catalog,
    Feature,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    River,
    Settings,
    Unit,
    UnitOrder,
    add_months,
    load_default_catalog,
    rng_for,
    unit_sort_key,
)

CATALOG_PATH = Path(model.__file__).resolve().parent / "data" / "catalog.json"


def canonical(data) -> str:
    """The text storage.atomic_write_json writes (contracts section 1)."""
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def map_dict() -> dict:
    """A small hand-written map: four regions in a row, no shapes."""
    def region(rid, neighbors, owner, city=False, terrain="plains"):
        return {"id": rid, "name": rid.upper(), "terrain": terrain,
                "neighbors": neighbors, "resources": {"production": 2},
                "capacity": 3, "owner": owner, "city": city}
    return {
        "format": "frontlines.map",
        "version": 1,
        "name": "Line",
        "seed": None,
        "width": 400,
        "height": 100,
        "nations": [
            {"id": "ardenia", "name": "Ardenia", "color": "#b5483a", "capital": "r01"},
            {"id": "valmark", "name": "Valmark", "color": "#3a6ea5", "capital": "r04"},
        ],
        "regions": [
            region("r01", ["r02"], "ardenia", city=True, terrain="urban"),
            region("r02", ["r01", "r03"], "ardenia"),
            region("r03", ["r02", "r04"], "valmark", terrain="hills"),
            region("r04", ["r03"], "valmark", city=True, terrain="urban"),
        ],
    }


def state() -> GameState:
    return GameState(
        turn=7,
        date="1918-08",
        status="running",
        outcome=None,
        nations={"ardenia": NationState(23, 31), "valmark": NationState(5, 12)},
        owners={"r01": "ardenia", "r02": "ardenia", "r03": "valmark", "r04": "valmark"},
        units={
            "u10": Unit("u10", "valmark", "tank", "r04", 12.0, UnitOrder("hold")),
            "u2": Unit("u2", "ardenia", "infantry", "r02", 8.0, UnitOrder("move", "r04")),
            "u9": Unit("u9", "ardenia", "cavalry", "r02", 6.5, UnitOrder("hold")),
        },
        build_queue=[BuildItem("ardenia", "tank", "r01", 2)],
        next_unit_seq=11,
    )


# --- map -------------------------------------------------------------------

def test_map_round_trip_from_a_file_shape():
    data = map_dict()
    game_map = GameMap.from_dict(data)
    assert game_map.to_dict() == data
    assert GameMap.from_dict(game_map.to_dict()) == game_map


def test_map_round_trip_built_in_code_with_shapes():
    game_map = GameMap(
        name="Two",
        seed=42,
        width=200.0,
        height=100.0,
        nations=[NationDef("a", "A", "#111111", "r01"),
                 NationDef("b", "B", "#222222", "r02")],
        regions={
            "r01": Region("r01", "West", "urban", ["r02"], {"production": 6}, 4, "a",
                          True, center=(50.0, 50.5),
                          polygon=[(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]),
            "r02": Region("r02", "East", "urban", ["r01"], {"production": 6}, 4, "b",
                          True, center=(150.0, 50.5),
                          polygon=[(100.0, 0.0), (200.0, 0.0), (200.0, 100.0), (100.0, 100.0)]),
        },
        starting_units=[{"nation": "a", "type": "infantry", "region": "r01"}],
    )
    game_map.validate()
    data = json.loads(json.dumps(game_map.to_dict()))   # what a file would hold
    assert data["regions"][0]["center"] == [50.0, 50.5]
    loaded = GameMap.from_dict(data)
    assert loaded == game_map
    assert isinstance(loaded.regions["r01"].center, tuple)
    assert all(isinstance(point, tuple) for point in loaded.regions["r01"].polygon)


def test_map_file_shape():
    data = GameMap.from_dict(map_dict()).to_dict()
    assert data["format"] == "frontlines.map" and data["version"] == 1
    assert isinstance(data["regions"], list)
    # Optional parts are left out, not written as null.
    assert "center" not in data["regions"][0]
    assert "polygon" not in data["regions"][0]
    assert "starting_units" not in data
    assert data["seed"] is None


def test_map_accepts_null_for_optional_parts():
    data = map_dict()
    data["regions"][0]["center"] = None
    data["regions"][0]["polygon"] = None
    data["starting_units"] = None
    del data["seed"]
    game_map = GameMap.from_dict(data)
    assert game_map.regions["r01"].center is None
    assert game_map.starting_units is None
    assert game_map.seed is None


def test_map_keeps_numbers_as_written():
    data = map_dict()
    game_map = GameMap.from_dict(data)
    assert isinstance(game_map.width, int)
    assert canonical(game_map.to_dict()) == canonical(data)


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(format="frontlines.catalog"), "frontlines.map"),
    (lambda d: d.pop("format"), "frontlines.map"),
    (lambda d: d.update(version=2), "version"),
    (lambda d: d.pop("version"), "version"),
    (lambda d: d.pop("nations"), "nations"),
    (lambda d: d.pop("regions"), "regions"),
    (lambda d: d.pop("name"), "name"),
    (lambda d: d["regions"][1].pop("terrain"), "region 'r02' is missing required field 'terrain'"),
    (lambda d: d["regions"][1].pop("neighbors"), "neighbors"),
    (lambda d: d["regions"][1].pop("owner"), "owner"),
    (lambda d: d["regions"][1].pop("capacity"), "capacity"),
    (lambda d: d["regions"][1].pop("city"), "city"),
    (lambda d: d["regions"][1].update(resources={}), "production"),
    (lambda d: d["regions"][1].update(capacity="3"), "capacity"),
    (lambda d: d["regions"][1].update(capacity=True), "capacity"),
    (lambda d: d["regions"][1].update(center=[1.0]), "center"),
    (lambda d: d["regions"][1].update(polygon=[[0, 0], [1, 1]]), "polygon"),
    (lambda d: d["regions"].append(copy.deepcopy(d["regions"][0])), "two regions"),
    (lambda d: d["nations"][0].pop("capital"), "capital"),
    (lambda d: d.update(starting_units=[{"nation": "ardenia", "region": "r01"}]), "type"),
])
def test_map_from_dict_rejects_bad_input(change, message):
    data = map_dict()
    change(data)
    with pytest.raises(ValueError, match=message):
        GameMap.from_dict(data)


def test_map_from_dict_rejects_non_objects():
    with pytest.raises(ValueError):
        GameMap.from_dict([])
    with pytest.raises(ValueError):
        GameMap.from_dict(None)


def test_validate_accepts_a_good_map():
    GameMap.from_dict(map_dict()).validate()


def test_validate_rejects_asymmetric_neighbors():
    data = map_dict()
    data["regions"][1]["neighbors"] = ["r03"]        # r01 lists r02, r02 does not list r01
    with pytest.raises(ValueError, match="not symmetric"):
        GameMap.from_dict(data).validate()


def test_validate_rejects_a_disconnected_map():
    data = map_dict()
    data["regions"][1]["neighbors"] = ["r01"]
    data["regions"][2]["neighbors"] = ["r04"]        # r01-r02 and r03-r04, apart
    with pytest.raises(ValueError, match="not connected"):
        GameMap.from_dict(data).validate()


def test_validate_rejects_a_capital_not_owned_by_its_nation():
    data = map_dict()
    data["nations"][0]["capital"] = "r04"
    with pytest.raises(ValueError, match="capital 'r04' of nation 'ardenia'"):
        GameMap.from_dict(data).validate()


@pytest.mark.parametrize("change, message", [
    (lambda d: d["nations"].pop(), "exactly two nations"),
    (lambda d: d["nations"].append(
        {"id": "c", "name": "C", "color": "#000000", "capital": "r02"}), "exactly two nations"),
    (lambda d: d["nations"][1].update(id="ardenia"), "both nations"),
    (lambda d: d["nations"][0].update(capital="r99"), "not a region"),
    (lambda d: d["regions"][0].update(city=False), "must be a city"),
    (lambda d: d["regions"][1].update(owner="nobody"), "not one of the map's nations"),
    (lambda d: d["regions"][1].update(neighbors=["r01", "r03", "r77"]), "unknown neighbor"),
    (lambda d: d["regions"][1].update(neighbors=["r01", "r02", "r03"]), "itself"),
    (lambda d: d["regions"][1].update(neighbors=["r01", "r03", "r03"]), "twice"),
    (lambda d: d["regions"][1].update(capacity=0), "capacity"),
    (lambda d: d.update(starting_units=[
        {"nation": "ardenia", "type": "infantry", "region": "r04"}]), "owns"),
    (lambda d: d.update(starting_units=[
        {"nation": "nobody", "type": "infantry", "region": "r01"}]), "unknown nation"),
    (lambda d: d.update(starting_units=[
        {"nation": "ardenia", "type": "infantry", "region": "r55"}]), "unknown region"),
    (lambda d: d.update(starting_units=[
        {"nation": "ardenia", "type": "infantry", "region": "r01"}] * 4), "capacity"),
])
def test_validate_rejects_other_broken_maps(change, message):
    data = map_dict()
    change(data)
    with pytest.raises(ValueError, match=message):
        GameMap.from_dict(data).validate()


def test_nation_and_enemy_of():
    game_map = GameMap.from_dict(map_dict())
    assert game_map.nation("valmark").capital == "r04"
    assert game_map.enemy_of("ardenia") == "valmark"
    assert game_map.enemy_of("valmark") == "ardenia"
    with pytest.raises(KeyError):
        game_map.nation("nobody")
    with pytest.raises(KeyError):
        game_map.enemy_of("nobody")


# --- catalog ---------------------------------------------------------------

def test_default_catalog_has_the_contract_values():
    # The phase 4 catalog: what a game with tech off plays by (contracts 13.2).
    catalog = load_default_catalog().for_settings(Settings(seed=0))
    stats = {
        uid: (u.cost, u.build_turns, u.attack, u.defense, u.speed, u.max_strength,
              u.terrain_attack)
        for uid, u in catalog.units.items()
    }
    assert stats == {
        "infantry": (10, 1, 3, 5, 1, 10, {}),
        "cavalry": (12, 1, 4, 2, 2, 8, {"forest": 0.8, "urban": 0.7, "mountains": 0.6}),
        "artillery": (18, 2, 7, 1, 1, 6, {}),
        "tank": (30, 3, 8, 5, 2, 12,
                 {"forest": 0.7, "hills": 0.7, "urban": 0.6, "mountains": 0.4}),
    }
    assert all(unit.id == uid and unit.name for uid, unit in catalog.units.items())
    assert {tid: (t.defense_mult, t.rough) for tid, t in catalog.terrain.items()} == {
        "plains": (1.0, False),
        "forest": (1.25, True),
        "hills": (1.4, True),
        "urban": (1.5, False),
        "mountains": (1.75, True),
    }
    assert catalog.rules == {
        "battle_rounds": 4,
        "break_threshold": 0.5,
        "damage_scale": 0.35,
        "random_spread": 0.15,
        "flank_bonus": 0.15,
        "recovery_per_turn": 1.0,
        "own_region_path_cost": 1,
        "enemy_region_path_cost": 3,
        "recon_cost": 8,
        "recon_per_turn": 1,
        "recon_radius": 1,
        "memory_turns": 6,
        "doc_max_count": 8,
        "doc_max_chars": 2000,
        "river_attack_mult": 0.7,
        "river_path_cost": 1,
        "recovery_manpower_per_strength": 1,
        "rail_moves_per_turn": 4,
        "manpower_default_capital": 3,
        "manpower_default_city": 2,
        "manpower_default": 1,
        "supply_combat_mult": 0.7,
        "supply_attrition": 1.0,
    }
    assert {uid: u.sight for uid, u in catalog.units.items()} == {
        "infantry": 1, "cavalry": 2, "artillery": 1, "tank": 1}


def test_catalog_round_trip():
    catalog = load_default_catalog()
    assert Catalog.from_dict(catalog.to_dict()) == catalog
    assert Catalog.from_dict(json.loads(json.dumps(catalog.to_dict()))) == catalog


def test_catalog_file_is_what_a_round_trip_writes():
    # Byte for byte: so the copy in a run directory equals the shipped file,
    # and numbers come back exactly as written (4 stays 4, 1.0 stays 1.0).
    raw = CATALOG_PATH.read_bytes()
    assert b"\r" not in raw
    assert canonical(load_default_catalog().to_dict()).encode("utf-8") == raw


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(format="frontlines.map"), "frontlines.catalog"),
    (lambda d: d.update(version=3), "version"),
    (lambda d: d.pop("units"), "units"),
    (lambda d: d.pop("terrain"), "terrain"),
    (lambda d: d.pop("rules"), "rules"),
    (lambda d: d["rules"].pop("damage_scale"), "damage_scale"),
    (lambda d: d["units"]["tank"].pop("attack"), "unit type 'tank' is missing required field 'attack'"),
    (lambda d: d["units"]["tank"].update(cost="30"), "cost"),
    (lambda d: d["units"]["tank"].update(speed=0), "speed"),
    (lambda d: d["units"]["tank"]["terrain_attack"].update(swamp=0.5), "unknown terrain 'swamp'"),
    (lambda d: d["terrain"]["plains"].pop("rough"), "rough"),
    (lambda d: d["terrain"]["plains"].update(rough=0), "rough"),
])
def test_catalog_from_dict_rejects_bad_input(change, message):
    data = load_default_catalog().to_dict()
    change(data)
    with pytest.raises(ValueError, match=message):
        Catalog.from_dict(data)


# --- settings --------------------------------------------------------------

def test_settings_defaults_and_round_trip():
    settings = Settings(seed=42)
    assert settings.to_dict() == {
        "seed": 42, "max_turns": 60, "start_date": "1918-01", "months_per_turn": 1,
        "unit_cap": 40, "starting_points": 20, "deadline_s": 120.0,
    }
    assert Settings.from_dict(settings.to_dict()) == settings
    custom = Settings(seed=7, max_turns=12, start_date="1925-11", months_per_turn=3,
                      unit_cap=8, starting_points=55, deadline_s=30.5)
    assert Settings.from_dict(custom.to_dict()) == custom


def test_settings_from_dict_fills_defaults_and_ignores_unknown_keys():
    assert Settings.from_dict({"seed": 3, "max_cost": 1.0}) == Settings(seed=3)


@pytest.mark.parametrize("data", [
    {},
    {"seed": "42"},
    {"seed": 1, "start_date": "1918-13"},
    {"seed": 1, "start_date": "March 1918"},
    {"seed": 1, "max_turns": 0},
    {"seed": 1, "unit_cap": 2.5},
])
def test_settings_from_dict_rejects_bad_input(data):
    with pytest.raises(ValueError):
        Settings.from_dict(data)


# --- state -----------------------------------------------------------------

def test_state_round_trip():
    original = state()
    assert GameState.from_dict(original.to_dict()) == original
    through_json = json.loads(json.dumps(original.to_dict()))
    assert GameState.from_dict(through_json) == original


def test_state_round_trip_with_an_outcome():
    original = state()
    original.status = "finished"
    original.outcome = {"type": "era_end", "winner": None, "turn": 7,
                        "strength": {"ardenia": {"units": 2, "total_strength": 14.5,
                                                 "regions": 2, "production_points": 23}}}
    loaded = GameState.from_dict(json.loads(json.dumps(original.to_dict())))
    assert loaded == original
    assert loaded.outcome is not original.outcome


def test_state_file_shape():
    data = state().to_dict()
    assert set(data) == {"turn", "date", "status", "outcome", "nations", "regions",
                         "units", "build_queue", "next_unit_seq"}
    assert data["regions"]["r03"] == {"owner": "valmark"}
    assert data["nations"]["ardenia"] == {"production_points": 23, "income": 31}
    # A list, sorted by the number in the id: u2, u9, u10.
    assert [unit["id"] for unit in data["units"]] == ["u2", "u9", "u10"]
    assert data["units"][0] == {
        "id": "u2", "nation": "ardenia", "type": "infantry", "region": "r02",
        "strength": 8.0, "order": {"type": "move", "target": "r04"}}
    assert data["units"][1]["order"] == {"type": "hold"}
    assert data["build_queue"] == [
        {"nation": "ardenia", "unit_type": "tank", "region": "r01", "turns_left": 2}]


def test_state_strength_is_always_written_as_a_float():
    game_state = state()
    game_state.units["u2"].strength = 8          # an int slipped in
    assert '"strength": 8.0' in json.dumps(game_state.to_dict())
    data = game_state.to_dict()
    data["units"][0]["strength"] = 8             # a hand-edited file
    loaded = GameState.from_dict(data)
    assert isinstance(loaded.units["u2"].strength, float)


@pytest.mark.parametrize("change, message", [
    (lambda d: d.pop("units"), "units"),
    (lambda d: d.pop("regions"), "regions"),
    (lambda d: d.pop("next_unit_seq"), "next_unit_seq"),
    (lambda d: d.pop("outcome"), "outcome"),
    (lambda d: d.update(date="1918"), "date"),
    (lambda d: d["units"].append(dict(d["units"][0])), "two units"),
    (lambda d: d["units"][0].update(id="x7"), "unit id"),
    (lambda d: d["units"][0].pop("strength"), "strength"),
    (lambda d: d["units"][0].update(order={"type": "attack"}), "order type"),
    (lambda d: d["units"][0].update(order={"type": "move"}), "target"),
    (lambda d: d["regions"].update(r01={}), "owner"),
    (lambda d: d["nations"]["ardenia"].pop("production_points"), "production_points"),
    (lambda d: d["build_queue"][0].pop("turns_left"), "turns_left"),
])
def test_state_from_dict_rejects_bad_input(change, message):
    data = state().to_dict()
    change(data)
    with pytest.raises(ValueError, match=message):
        GameState.from_dict(data)


def test_state_copy_is_deep():
    original = state()
    original.outcome = {"type": "era_end", "winner": None, "turn": 7,
                        "strength": {"ardenia": {"units": 2}}}
    snapshot = copy.deepcopy(original)
    clone = original.copy()
    assert clone == original

    clone.turn = 8
    clone.units["u2"].strength = 1.0
    clone.units["u2"].region = "r03"
    clone.units["u2"].order.target = "r01"
    clone.units["u9"].order = UnitOrder("move", "r03")
    del clone.units["u10"]
    clone.nations["ardenia"].production_points = 0
    clone.nations["nobody"] = NationState(1)
    clone.owners["r01"] = "valmark"
    clone.build_queue[0].turns_left = 0
    clone.build_queue.append(BuildItem("valmark", "infantry", "r04", 1))
    clone.outcome["strength"]["ardenia"]["units"] = 99
    clone.outcome["winner"] = "valmark"

    assert original == snapshot
    assert clone.units["u2"] is not original.units["u2"]
    assert clone.units["u2"].order is not original.units["u2"].order


def test_units_in_and_units_of_are_sorted_by_number():
    game_state = state()
    assert [u.id for u in game_state.units_in("r02")] == ["u2", "u9"]
    assert [u.id for u in game_state.units_in("r02", "ardenia")] == ["u2", "u9"]
    assert game_state.units_in("r02", "valmark") == []
    assert [u.id for u in game_state.units_in("r04")] == ["u10"]
    assert game_state.units_in("r03") == []
    assert [u.id for u in game_state.units_of("ardenia")] == ["u2", "u9"]
    assert [u.id for u in game_state.units_of("valmark")] == ["u10"]
    game_state.units["u100"] = Unit("u100", "ardenia", "infantry", "r02", 10.0,
                                    UnitOrder("hold"))
    game_state.units["u30"] = Unit("u30", "ardenia", "infantry", "r02", 10.0,
                                   UnitOrder("hold"))
    assert [u.id for u in game_state.units_of("ardenia")] == ["u2", "u9", "u30", "u100"]


def test_new_unit():
    catalog = load_default_catalog()
    game_state = state()
    unit = game_state.new_unit("valmark", "tank", "r04", catalog)
    assert unit == Unit("u11", "valmark", "tank", "r04", 12.0, UnitOrder("hold"))
    assert isinstance(unit.strength, float)        # max_strength is the int 12
    assert game_state.units["u11"] is unit
    assert game_state.next_unit_seq == 12
    second = game_state.new_unit("ardenia", "cavalry", "r01", catalog)
    assert (second.id, second.strength) == ("u12", 8.0)
    assert second.order is not unit.order
    assert game_state.next_unit_seq == 13
    with pytest.raises(ValueError, match="unknown unit type"):
        game_state.new_unit("ardenia", "zeppelin", "r01", catalog)
    assert game_state.next_unit_seq == 13


# --- helpers ---------------------------------------------------------------

def test_unit_sort_key():
    assert unit_sort_key("u43") == 43
    assert unit_sort_key("u9") < unit_sort_key("u10")
    assert sorted(["u10", "u9", "u100", "u1"], key=unit_sort_key) == [
        "u1", "u9", "u10", "u100"]
    for bad in ("43", "u", "x43", "u4a", "", "U43", None):
        with pytest.raises(ValueError):
            unit_sort_key(bad)


def test_rng_for_is_reproducible_and_differs_by_stream():
    def draws(*args):
        rng = rng_for(*args)
        return [rng.random() for _ in range(5)]

    assert draws(42, 3, "movement") == draws(42, 3, "movement")
    assert draws(42, 3, "movement") != draws(42, 3, "mapgen")
    assert draws(42, 3, "movement") != draws(42, 4, "movement")
    assert draws(42, 3, "movement") != draws(43, 3, "movement")
    # Seeded with the string "seed:turn:stream", as the contract pins.
    import random
    expected = random.Random("42:3:movement")
    assert draws(42, 3, "movement") == [expected.random() for _ in range(5)]
    # Does not touch or depend on the global generator.
    random.seed(1)
    first = draws(1, 1, "x")
    random.seed(2)
    assert draws(1, 1, "x") == first


def test_add_months():
    assert add_months("1918-03", 1) == "1918-04"
    assert add_months("1918-01", 0) == "1918-01"
    assert add_months("1918-12", 1) == "1919-01"
    assert add_months("1918-11", 3) == "1919-02"
    assert add_months("1918-01", 60) == "1923-01"
    assert add_months("1918-01", 599) == "1967-12"
    assert add_months("1919-01", -1) == "1918-12"
    for bad in ("1918", "1918-00", "1918-13", "18-03", "1918-3", "1918/03"):
        with pytest.raises(ValueError):
            add_months(bad, 1)


@pytest.mark.parametrize("color", ["#b5483a", "#B5483A", "#abc", "#000", "#FfF"])
def test_validate_accepts_hex_nation_colors(color):
    data = map_dict()
    data["nations"][1]["color"] = color
    GameMap.from_dict(data).validate()


@pytest.mark.parametrize("color", [
    "red", "b5483a", "#b5483", "#b5483a80", "#ab", "#abcd", "#ggg", "#b5483g", " #b5483a",
    "#b5483a ", "rgb(1, 2, 3)", "#",
])
def test_validate_rejects_nation_colors_the_viewer_cannot_draw(color):
    data = map_dict()
    data["nations"][1]["color"] = color
    game_map = GameMap.from_dict(data)
    with pytest.raises(ValueError) as info:
        game_map.validate()
    text = str(info.value)
    assert "nation 'valmark'" in text and repr(color) in text
    assert "#rgb or #rrggbb" in text


def test_shipped_maps_have_valid_nation_colors():
    import json as _json
    from pathlib import Path as _Path

    from frontlines.mapgen import DEFAULT_NATIONS, generate_map
    fixture = _Path(__file__).resolve().parent / "fixtures" / "sample_run" / "map.json"
    GameMap.from_dict(_json.loads(fixture.read_text(encoding="utf-8"))).validate()
    generate_map(42, 30).validate()
    assert all(len(nation["color"]) == 7 for nation in DEFAULT_NATIONS)


# --- phase 2: sight, recon rules, fog setting --------------------------------

def phase1_catalog_dict() -> dict:
    """The shipped catalog as phase 1 wrote it: no sight, no recon rules."""
    data = load_default_catalog().for_settings(Settings(seed=0)).to_dict()
    del data["buildings"]
    for record in data["units"].values():
        del record["sight"]
        del record["manpower"]
    for key in (*model.PHASE2_RULE_DEFAULTS, *model.PHASE3_RULE_DEFAULTS,
                *model.GEOGRAPHY_RULE_DEFAULTS, *model.ECONOMY_RULE_DEFAULTS,
                *model.SUPPLY_RULE_DEFAULTS):
        del data["rules"][key]
    return data


def test_a_phase_1_catalog_reads_with_the_phase_2_defaults():
    catalog = Catalog.from_dict(phase1_catalog_dict())
    assert all(unit.sight == 1 for unit in catalog.units.values())
    assert set(catalog.rules) == set(model.RULE_KEYS)      # defaults are not injected
    assert {key: catalog.rule(key) for key in model.PHASE2_RULE_DEFAULTS} == {
        "recon_cost": 8, "recon_per_turn": 1, "recon_radius": 1, "memory_turns": 6}
    assert catalog.rule("battle_rounds") == 4
    with pytest.raises(KeyError):
        catalog.rule("no_such_rule")


def test_a_phase_1_catalog_keeps_its_rules_on_a_round_trip():
    data = phase1_catalog_dict()
    written = Catalog.from_dict(data).to_dict()
    assert written["rules"] == data["rules"]
    # sight is always written, so the only change is sight 1 on every unit.
    for uid, record in written["units"].items():
        assert record.pop("sight") == 1
        assert record == data["units"][uid]


def test_catalog_rules_override_the_defaults():
    data = load_default_catalog().to_dict()
    data["rules"]["recon_cost"] = 5
    data["units"]["tank"]["sight"] = 3
    catalog = Catalog.from_dict(data)
    assert catalog.rule("recon_cost") == 5
    assert catalog.units["tank"].sight == 3
    assert catalog.to_dict() == data


@pytest.mark.parametrize("change, message", [
    (lambda d: d["units"]["tank"].update(sight=-1), "sight"),
    (lambda d: d["units"]["tank"].update(sight=1.5), "sight"),
    (lambda d: d["units"]["tank"].update(sight="2"), "sight"),
    (lambda d: d["rules"].update(recon_cost=8.5), "recon_cost"),
    (lambda d: d["rules"].update(recon_per_turn=-1), "recon_per_turn"),
    (lambda d: d["rules"].update(memory_turns=True), "memory_turns"),
])
def test_phase_2_catalog_fields_are_checked(change, message):
    data = load_default_catalog().to_dict()
    change(data)
    with pytest.raises(ValueError, match=message):
        Catalog.from_dict(data)


def test_settings_fog():
    assert Settings(seed=1).fog is False
    assert "fog" not in Settings(seed=1).to_dict()            # phase 1's manifest exactly
    assert Settings(seed=1, fog=True).to_dict()["fog"] is True
    assert Settings.from_dict(Settings(seed=1, fog=True).to_dict()) == Settings(seed=1, fog=True)
    assert Settings.from_dict({"seed": 1}).fog is False
    assert Settings.from_dict({"seed": 1, "fog": False}).fog is False
    with pytest.raises(ValueError, match="fog"):
        Settings.from_dict({"seed": 1, "fog": "yes"})
    with pytest.raises(ValueError, match="fog"):
        Settings.from_dict({"seed": 1, "fog": 1})


# ---------------------------------------------------------------------------
# Phase 3: memory setting and document limits (contracts 8.3)
# ---------------------------------------------------------------------------

def test_settings_memory():
    assert Settings(seed=1).memory is False
    assert "memory" not in Settings(seed=1).to_dict()         # phase 2's manifest exactly
    assert Settings(seed=1, memory=True).to_dict()["memory"] is True
    on = Settings(seed=1, fog=True, memory=True)
    assert Settings.from_dict(on.to_dict()) == on
    assert Settings.from_dict({"seed": 1}).memory is False
    assert Settings.from_dict({"seed": 1, "memory": False}).memory is False
    with pytest.raises(ValueError, match="memory"):
        Settings.from_dict({"seed": 1, "memory": 1})


def test_document_limits_are_catalog_rules_with_defaults():
    catalog = load_default_catalog()
    assert (catalog.rule("doc_max_count"), catalog.rule("doc_max_chars")) == (8, 2000)
    older = Catalog.from_dict(phase1_catalog_dict())
    assert "doc_max_count" not in older.rules                 # defaults are not injected
    assert {key: older.rule(key) for key in model.PHASE3_RULE_DEFAULTS} == {
        "doc_max_count": 8, "doc_max_chars": 2000}
    assert Catalog.from_dict(older.to_dict()) == older       # round-trips unchanged


@pytest.mark.parametrize("key", ["doc_max_count", "doc_max_chars"])
@pytest.mark.parametrize("value", [0, -1, 2.5, True, "8"])
def test_document_limits_must_be_whole_numbers_of_one_or_more(key, value):
    data = load_default_catalog().to_dict()
    data["rules"][key] = value
    with pytest.raises(ValueError, match=key):
        Catalog.from_dict(data)


# --- geography (contracts 9.1, 9.2) -----------------------------------------

TRI = [[0.0, 0.0], [10.0, 0.0], [5.0, 8.0]]


def geo_dict() -> dict:
    data = map_dict()
    data["sea"] = True
    data["rivers"] = [
        {"name": "Vessa", "borders": [["r02", "r03"], ["r01", "r02"]]},
    ]
    data["features"] = [
        {"kind": "peaks", "name": "Grey Teeth", "polygon": TRI},
        {"kind": "lake", "name": "Lake Orn", "polygon": TRI},
    ]
    return data


def test_geography_round_trip():
    data = geo_dict()
    game_map = GameMap.from_dict(data)
    game_map.validate()
    assert game_map.sea is True
    assert game_map.rivers == [River("Vessa", [("r02", "r03"), ("r01", "r02")])]
    assert game_map.features[0] == Feature("peaks", "Grey Teeth",
                                           [(0.0, 0.0), (10.0, 0.0), (5.0, 8.0)])
    out = game_map.to_dict()
    assert out == data
    assert list(out)[-3:] == ["sea", "rivers", "features"]
    assert out["rivers"][0]["borders"][0] == ["r02", "r03"]
    assert GameMap.from_dict(json.loads(json.dumps(out))) == game_map


def test_a_flat_map_writes_none_of_the_geography_keys():
    data = map_dict()
    game_map = GameMap.from_dict(data)
    out = game_map.to_dict()
    for key in ("sea", "rivers", "features"):
        assert key not in out
    assert canonical(out) == canonical(data)
    assert game_map.sea is False and game_map.rivers == [] and game_map.features == []


def test_each_geography_field_is_written_alone():
    for key in ("sea", "rivers", "features"):
        full = geo_dict()
        data = map_dict()
        data[key] = full[key]
        assert set(GameMap.from_dict(data).to_dict()) - set(map_dict()) == {key}


def test_river_between():
    game_map = GameMap.from_dict(geo_dict())
    assert game_map.river_between("r01", "r02") == "Vessa"
    assert game_map.river_between("r02", "r01") == "Vessa"
    assert game_map.river_between("r03", "r02") == "Vessa"
    assert game_map.river_between("r03", "r04") is None
    assert game_map.river_between("r01", "r04") is None
    assert GameMap.from_dict(map_dict()).river_between("r01", "r02") is None


def test_the_river_lookup_cache_is_not_part_of_equality_or_output():
    one = GameMap.from_dict(geo_dict())
    two = GameMap.from_dict(geo_dict())
    one.river_between("r01", "r02")
    assert one == two
    assert "_river_index" not in repr(one)
    assert one.to_dict() == two.to_dict()


@pytest.mark.parametrize("rivers,message", [
    ([River("R", [("r01", "r03")])], "not neighbours"),
    ([River("R", [("r01", "r09")])], "unknown region 'r09'"),
    ([River("R", [("r01", "r01")])], "same region twice"),
    ([River("R", [("r02", "r01")])], "id order"),
    ([River("R", [("r01", "r02"), ("r01", "r02")])], "more than once"),
    ([River("R", [("r01", "r02")]), River("S", [("r01", "r02")])], "more than once"),
    ([River("", [("r01", "r02")])], "non-empty name"),
])
def test_validate_rejects_bad_rivers(rivers, message):
    game_map = GameMap.from_dict(map_dict())
    game_map.rivers = rivers
    with pytest.raises(ValueError, match=message):
        game_map.validate()


@pytest.mark.parametrize("features,message", [
    ([Feature("swamp", "X", [(0, 0), (1, 0), (0, 1)])], "unknown kind 'swamp'"),
    ([Feature("lake", "X", [(0, 0), (1, 0)])], "at least 3 points"),
])
def test_validate_rejects_bad_features(features, message):
    game_map = GameMap.from_dict(map_dict())
    game_map.features = features
    with pytest.raises(ValueError, match=message):
        game_map.validate()


@pytest.mark.parametrize("key,value,message", [
    ("sea", "yes", "map sea must be true or false"),
    ("rivers", {}, "map rivers must be a list"),
    ("rivers", [3], "river must be an object"),
    ("rivers", [{"borders": []}], "missing required field 'name'"),
    ("rivers", [{"name": "R"}], "missing required field 'borders'"),
    ("rivers", [{"name": "", "borders": []}], "must not be empty"),
    ("rivers", [{"name": "R", "borders": "r01"}], "borders must be a list"),
    ("rivers", [{"name": "R", "borders": [["r01"]]}], "two region ids"),
    ("rivers", [{"name": "R", "borders": [["r01", 2]]}], "must be a string"),
    ("features", "x", "map features must be a list"),
    ("features", [{"name": "F", "polygon": TRI}], "missing required field 'kind'"),
    ("features", [{"kind": "lake", "polygon": TRI}], "missing required field 'name'"),
    ("features", [{"kind": "lake", "name": "F"}], "missing required field 'polygon'"),
    ("features", [{"kind": "lake", "name": "F", "polygon": [[0, 0], [1]]}], r"must be \[x, y\]"),
    ("features", [{"kind": "lake", "name": "F", "polygon": [[0, 0], ["a", 1]]}], "must be a number"),
])
def test_geography_from_dict_rejects_malformed_input(key, value, message):
    data = map_dict()
    data[key] = value
    with pytest.raises(ValueError, match=message):
        GameMap.from_dict(data)
