"""Phase 4 stage A, model layer (contracts section 10): settings, catalog,
state, map and setup with the economy on, and unchanged with it off."""

import copy
import json

import pytest

from frontlines.mapgen import generate_map
from frontlines.model import (
    Catalog,
    ConstructionItem,
    GameMap,
    GameState,
    NationState,
    Settings,
    factory_production,
    fort_multiplier,
    load_default_catalog,
    region_manpower,
)
from frontlines.setup import initial_state

CATALOG = load_default_catalog().for_settings(Settings(seed=0))   # phase 4 content


def dumps(data) -> str:
    return json.dumps(data, sort_keys=True)


# --- settings ---------------------------------------------------------------

def test_settings_off_dict_unchanged():
    data = Settings(seed=1).to_dict()
    assert "economy" not in data and "starting_manpower" not in data


def test_settings_economy_round_trip():
    settings = Settings(seed=1, economy=True, starting_manpower=75)
    data = settings.to_dict()
    assert data["economy"] is True and data["starting_manpower"] == 75
    again = Settings.from_dict(data)
    assert again.economy and again.starting_manpower == 75


def test_settings_old_manifest_reads_economy_off():
    settings = Settings.from_dict({"seed": 3})
    assert settings.economy is False and settings.starting_manpower == 60


def test_settings_bad_values():
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, "economy": "yes"})
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, "starting_manpower": -1})


# --- catalog ----------------------------------------------------------------

def test_default_catalog_values_and_round_trip():
    assert {u: CATALOG.units[u].manpower for u in CATALOG.units} == {
        "infantry": 10, "cavalry": 8, "artillery": 6, "tank": 6}
    assert set(CATALOG.buildings) == {"factory", "fort", "rail"}
    assert CATALOG.buildings["factory"].production_per_level == 2
    assert CATALOG.buildings["fort"].defense_mult_per_level == 1.2
    assert CATALOG.buildings["rail"].on_capture == "keep"
    assert CATALOG.rule("rail_moves_per_turn") == 4
    again = Catalog.from_dict(CATALOG.to_dict())
    assert again.to_dict() == CATALOG.to_dict()


def test_catalog_without_economy_sections():
    data = CATALOG.to_dict()
    del data["buildings"]
    for unit in data["units"].values():
        del unit["manpower"]
    for key in ("recovery_manpower_per_strength", "rail_moves_per_turn",
                "manpower_default_capital", "manpower_default_city",
                "manpower_default"):
        del data["rules"][key]
    catalog = Catalog.from_dict(data)
    assert catalog.buildings == {}
    assert catalog.units["infantry"].manpower == 0
    assert "buildings" not in catalog.to_dict()
    assert "manpower" not in catalog.to_dict()["units"]["infantry"]
    assert catalog.rule("manpower_default_capital") == 3
    assert catalog.rule("manpower_default_city") == 2
    assert catalog.rule("manpower_default") == 1
    assert catalog.rule("recovery_manpower_per_strength") == 1
    assert catalog.rule("rail_moves_per_turn") == 4


def with_building(**changes):
    data = CATALOG.to_dict()
    record = dict(data["buildings"]["fort"])
    record.update(changes)
    data["buildings"]["fort"] = record
    return data


@pytest.mark.parametrize("changes, message", [
    ({"surprise": 1}, "unknown field 'surprise'"),
    ({"on_capture": "burn"}, "on_capture"),
    ({"cost": -1}, "cost"),
    ({"build_turns": 0}, "build_turns"),
    ({"max_level": 0}, "max_level"),
    ({"defense_mult_per_level": 0}, "defense_mult_per_level"),
    ({"production_per_level": 1.5}, "production_per_level"),
])
def test_building_validation_errors(changes, message):
    with pytest.raises(ValueError, match=message):
        Catalog.from_dict(with_building(**changes))


@pytest.mark.parametrize("key", ["name", "cost", "build_turns", "max_level", "on_capture"])
def test_building_missing_required_key(key):
    data = CATALOG.to_dict()
    del data["buildings"]["fort"][key]
    with pytest.raises(ValueError, match=key):
        Catalog.from_dict(data)


def test_unit_manpower_and_economy_rule_validation():
    data = CATALOG.to_dict()
    data["units"]["infantry"]["manpower"] = -1
    with pytest.raises(ValueError, match="manpower"):
        Catalog.from_dict(data)
    data = CATALOG.to_dict()
    data["rules"]["rail_moves_per_turn"] = 1.5
    with pytest.raises(ValueError, match="rail_moves_per_turn"):
        Catalog.from_dict(data)
    data["rules"]["rail_moves_per_turn"] = -1
    with pytest.raises(ValueError, match="rail_moves_per_turn"):
        Catalog.from_dict(data)


# --- helpers ----------------------------------------------------------------

def test_fort_multiplier_and_factory_production():
    assert fort_multiplier(CATALOG, {}) == 1.0
    assert fort_multiplier(CATALOG, {"fort": 2}) == pytest.approx(1.44)
    assert fort_multiplier(CATALOG, {"fort": 1, "factory": 2, "rail": 1}) == pytest.approx(1.2)
    assert factory_production(CATALOG, {}) == 0
    assert factory_production(CATALOG, {"factory": 2, "fort": 1, "rail": 1}) == 4


def test_region_manpower_uses_resource_then_defaults():
    plain = generate_map(5, 12)
    capital = plain.nations[0].capital
    city = next(r for r in plain.regions.values()
                if r.city and r.id != capital and r.id not in
                {n.capital for n in plain.nations})
    other = next(r for r in plain.regions.values() if not r.city)
    assert region_manpower(plain, CATALOG, capital) == 3
    assert region_manpower(plain, CATALOG, city.id) == 2
    assert region_manpower(plain, CATALOG, other.id) == 1
    other.resources["manpower"] = 7
    assert region_manpower(plain, CATALOG, other.id) == 7


# --- state ------------------------------------------------------------------

def test_nation_state_dict():
    assert NationState(5, 2).to_dict() == {"production_points": 5, "income": 2}
    data = NationState(5, 2, manpower=40, manpower_income=3).to_dict()
    assert data["manpower"] == 40 and data["manpower_income"] == 3
    again = NationState.from_dict(data)
    assert (again.manpower, again.manpower_income) == (40, 3)
    assert NationState.from_dict({"production_points": 1}).manpower is None


def economy_state() -> GameState:
    state = GameState(
        turn=2, date="1918-03", status="running", outcome=None,
        nations={"a": NationState(10, 1, 50, 4)}, owners={"r10": "a", "r2": "a"},
        units={}, build_queue=[], next_unit_seq=1, economy=True,
        buildings={"r10": {"rail": 1, "fort": 2}, "r02": {"factory": 1}},
        construction_queue=[ConstructionItem("a", "factory", "r02", 3)],
    )
    return state


def test_game_state_off_dict_unchanged():
    state = GameState(turn=0, date="1918-01", status="running", outcome=None,
                      nations={"a": NationState(10)}, owners={"r01": "a"},
                      units={}, build_queue=[], next_unit_seq=1)
    data = state.to_dict()
    assert "buildings" not in data and "construction_queue" not in data
    assert set(data) == {"turn", "date", "status", "outcome", "nations",
                         "regions", "units", "build_queue", "next_unit_seq"}
    assert GameState.from_dict(data).economy is False


def test_game_state_economy_round_trip_and_order():
    state = economy_state()
    data = state.to_dict()
    assert list(data["buildings"]) == ["r02", "r10"]
    assert list(data["buildings"]["r10"]) == ["fort", "rail"]
    assert data["construction_queue"] == [
        {"nation": "a", "building": "factory", "region": "r02", "turns_left": 3}]
    again = GameState.from_dict(json.loads(json.dumps(data)))
    assert again.economy is True
    assert again.to_dict() == data
    assert again.buildings == {"r02": {"factory": 1}, "r10": {"fort": 2, "rail": 1}}


def test_game_state_empty_economy_round_trip():
    state = economy_state()
    state.buildings, state.construction_queue = {}, []
    data = state.to_dict()
    assert data["buildings"] == {} and data["construction_queue"] == []
    assert GameState.from_dict(data).economy is True


def test_game_state_rejects_bad_level():
    data = economy_state().to_dict()
    data["buildings"]["r02"]["factory"] = 0
    with pytest.raises(ValueError, match="factory"):
        GameState.from_dict(data)
    data["buildings"]["r02"]["factory"] = 1.5
    with pytest.raises(ValueError):
        GameState.from_dict(data)


def test_game_state_copy_is_deep():
    state = economy_state()
    twin = state.copy()
    assert twin.to_dict() == state.to_dict() and twin.economy
    twin.buildings["r10"]["fort"] = 1
    twin.buildings["r99"] = {"rail": 1}
    twin.construction_queue[0].turns_left = 0
    twin.nations["a"].manpower = 0
    assert state.buildings["r10"]["fort"] == 2 and "r99" not in state.buildings
    assert state.construction_queue[0].turns_left == 3
    assert state.nations["a"].manpower == 50


# --- map --------------------------------------------------------------------

@pytest.mark.parametrize("geography", [False, True])
@pytest.mark.parametrize("seed", [1, 7, 42, 99])
def test_generate_map_economy_off_is_identical(seed, geography):
    default = generate_map(seed, 30, geography=geography)
    explicit = generate_map(seed, 30, geography=geography, economy=False)
    assert dumps(default.to_dict()) == dumps(explicit.to_dict())
    assert all("manpower" not in r.resources for r in default.regions.values())


@pytest.mark.parametrize("geography", [False, True])
@pytest.mark.parametrize("seed", [1, 7, 42])
def test_generate_map_economy_only_adds_manpower_and_deposits(seed, geography):
    base = generate_map(seed, 30, geography=geography).to_dict()
    eco = generate_map(seed, 30, geography=geography, economy=True)
    capitals = {n.capital for n in eco.nations}
    for region in eco.regions.values():
        want = 3 if region.id in capitals else 2 if region.city else 1
        assert region.resources["manpower"] == want
    data = eco.to_dict()
    for record in data["regions"]:
        del record["resources"]["manpower"]
        record["resources"].pop("oil", None)
        record["resources"].pop("steel", None)
    assert dumps(data) == dumps(base)
    GameMap.from_dict(eco.to_dict()).validate()


# --- setup ------------------------------------------------------------------

def test_initial_state_economy():
    game_map = generate_map(3, 30)
    off = initial_state(game_map, CATALOG, Settings(seed=3))
    on = initial_state(game_map, CATALOG,
                       Settings(seed=3, economy=True, starting_manpower=44))
    assert off.economy is False
    assert all(n.manpower is None and n.manpower_income is None
               for n in off.nations.values())
    assert on.economy is True
    assert all(n.manpower == 44 and n.manpower_income == 0 for n in on.nations.values())
    assert on.buildings == {} and on.construction_queue == []
    assert sorted(u.id for u in on.units.values()) == sorted(u.id for u in off.units.values())
    assert [u.to_dict() for u in on.units.values()] == [u.to_dict() for u in off.units.values()]
    assert "buildings" in on.to_dict() and "buildings" not in off.to_dict()
