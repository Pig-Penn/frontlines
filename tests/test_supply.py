"""Phase 4 stage C foundations (docs/contracts.md 12.1 to 12.3): the supply
graph in ``supply.py``, the ``supply`` setting and rules, the state's
``cut_off`` key and ``initial_state``."""

from __future__ import annotations

import json

import pytest

from frontlines import model
from frontlines.mapgen import generate_map
from frontlines.model import (
    Catalog, GameMap, GameState, NationDef, NationState, Region, River, Settings,
    Unit, UnitOrder, load_default_catalog,
)
from frontlines.setup import initial_state
from frontlines.supply import (
    connected, cut_off, cut_off_all, out_of_supply_units, uses_supply,
)

A, B = "ardenia", "valmark"
CATALOG = load_default_catalog()


def grid_map(rivers=()) -> GameMap:
    """A 3 x 3 grid, four-way neighbours::

        r01 r02 r03
        r04 r05 r06
        r07 r08 r09

    Ardenia starts with r01 (capital), r02, r03 and r04; Valmark with the
    rest, r09 its capital."""
    ids = [f"r{n:02d}" for n in range(1, 10)]
    start = {rid: (A if rid in ("r01", "r02", "r03", "r04") else B) for rid in ids}
    neighbors = {rid: [] for rid in ids}
    for index, rid in enumerate(ids):
        row, col = divmod(index, 3)
        if col < 2:
            neighbors[rid].append(ids[index + 1])
            neighbors[ids[index + 1]].append(rid)
        if row < 2:
            neighbors[rid].append(ids[index + 3])
            neighbors[ids[index + 3]].append(rid)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain="plains",
                    neighbors=sorted(neighbors[rid]), resources={"production": 2},
                    capacity=3, owner=start[rid], city=rid in ("r01", "r09"))
        for rid in ids
    }
    game_map = GameMap(name="grid", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                                NationDef(B, "Valmark", "#3a6ea5", "r09")],
                       regions=regions, rivers=list(rivers))
    game_map.validate()
    return game_map


def make_state(game_map: GameMap, owners: dict | None = None, units=()) -> GameState:
    all_owners = {rid: game_map.regions[rid].owner for rid in sorted(game_map.regions)}
    all_owners.update(owners or {})
    return GameState(
        turn=0, date="1918-01", status="running", outcome=None,
        nations={A: NationState(20, manpower=60, manpower_income=0),
                 B: NationState(20, manpower=60, manpower_income=0)},
        owners=all_owners,
        units={unit.id: unit for unit in units}, build_queue=[],
        next_unit_seq=len(units) + 1, economy=True,
    )


def unit(uid: str, nation: str, region: str) -> Unit:
    return Unit(uid, nation, "infantry", region, 10.0, UnitOrder("hold"))


# A pocket each: Ardenia's r06 is ringed by Valmark (r03, r05, r09), and
# Valmark's r03 by Ardenia (r02, r06).
POCKETS = {"r03": B, "r05": B, "r06": A}


# --- the graph ---------------------------------------------------------------

def test_a_whole_nation_is_connected_at_the_start():
    game_map = grid_map()
    state = make_state(game_map)
    assert connected(state, game_map, A) == {"r01", "r02", "r03", "r04"}
    assert connected(state, game_map, B) == {"r05", "r06", "r07", "r08", "r09"}
    assert cut_off_all(state, game_map) == {A: [], B: []}


def test_pockets_are_cut_off_for_their_owner():
    game_map = grid_map()
    state = make_state(game_map, POCKETS)
    assert connected(state, game_map, A) == {"r01", "r02", "r04"}
    assert connected(state, game_map, B) == {"r05", "r07", "r08", "r09"}
    assert cut_off(state, game_map, A) == ["r06"]
    assert cut_off(state, game_map, B) == ["r03"]
    assert cut_off_all(state, game_map) == {A: ["r06"], B: ["r03"]}


def test_losing_the_capital_cuts_off_everything():
    game_map = grid_map()
    state = make_state(game_map, {"r01": B})
    assert connected(state, game_map, A) == set()
    assert cut_off(state, game_map, A) == ["r02", "r03", "r04"]
    # Valmark's r01 is joined to nothing of Valmark's, so it is cut off too.
    assert cut_off(state, game_map, B) == ["r01"]
    assert list(cut_off_all(state, game_map)) == [A, B]


def test_a_nation_with_only_its_capital_is_connected():
    game_map = grid_map()
    state = make_state(game_map, {"r02": B, "r04": B})
    assert connected(state, game_map, A) == {"r01"}
    assert cut_off(state, game_map, A) == ["r03"]


def test_rivers_do_not_block_supply():
    plain = grid_map()
    river = grid_map(rivers=[River("Ord", [("r01", "r02"), ("r01", "r04")])])
    for owners in ({}, POCKETS, {"r01": B}):
        assert (cut_off_all(make_state(river, owners), river)
                == cut_off_all(make_state(plain, owners), plain))
    assert connected(make_state(river), river, A) == {"r01", "r02", "r03", "r04"}


def test_cut_off_lists_are_sorted_in_plain_string_order():
    game_map = grid_map()
    # Both capitals have changed hands, so every region is cut off.
    state = make_state(game_map, {"r01": B, "r09": A, "r07": A})
    assert cut_off(state, game_map, A) == ["r02", "r03", "r04", "r07", "r09"]
    assert cut_off(state, game_map, B) == ["r01", "r05", "r06", "r08"]


def test_out_of_supply_units():
    game_map = grid_map()
    units = [
        unit("u1", A, "r01"),      # capital: supplied
        unit("u2", A, "r06"),      # in Ardenia's pocket
        unit("u3", A, "r05"),      # standing in a region Ardenia does not own
        unit("u4", B, "r03"),      # in Valmark's pocket
        unit("u5", B, "r08"),      # supplied
        unit("u10", B, "r02"),     # in an Ardenian region
    ]
    state = make_state(game_map, POCKETS, units)
    out = out_of_supply_units(state, game_map)
    assert isinstance(out, frozenset)
    assert out == {"u2", "u3", "u4", "u10"}
    assert out_of_supply_units(make_state(game_map), game_map) == frozenset()


def test_every_unit_is_out_of_supply_without_the_capital():
    game_map = grid_map()
    state = make_state(game_map, {"r01": B},
                       [unit("u1", A, "r02"), unit("u2", A, "r04"), unit("u3", B, "r09")])
    assert out_of_supply_units(state, game_map) == {"u1", "u2"}


def test_the_graph_functions_do_not_change_the_state():
    game_map = grid_map()
    state = make_state(game_map, POCKETS, [unit("u1", A, "r06")])
    before = json.dumps(state.to_dict(), sort_keys=True)
    connected(state, game_map, A)
    cut_off_all(state, game_map)
    out_of_supply_units(state, game_map)
    assert json.dumps(state.to_dict(), sort_keys=True) == before


@pytest.mark.parametrize("geography", [False, True])
@pytest.mark.parametrize("seed", [1, 2, 3, 42])
def test_generated_maps_start_with_nothing_cut_off(seed, geography):
    game_map = generate_map(seed, 30, geography=geography, economy=True)
    state = initial_state(game_map, CATALOG, Settings(seed=seed, economy=True, supply=True))
    assert state.cut_off == {A: [], B: []}
    assert out_of_supply_units(state, game_map) == frozenset()


# --- settings ----------------------------------------------------------------

def test_uses_supply_needs_both_settings():
    assert uses_supply(Settings(seed=1, economy=True, supply=True))
    assert not uses_supply(Settings(seed=1, economy=True))
    assert not uses_supply(Settings(seed=1))
    assert not uses_supply(Settings(seed=1, supply=True))


def test_settings_write_supply_only_when_on():
    off = Settings(seed=1, economy=True)
    assert "supply" not in off.to_dict()
    assert "supply" not in Settings(seed=1).to_dict()
    on = Settings(seed=1, economy=True, supply=True)
    data = on.to_dict()
    assert data["supply"] is True
    keys = list(data)
    assert keys.index("supply") == len(keys) - 1          # after the economy keys
    assert keys.index("supply") > keys.index("starting_steel")
    assert Settings.from_dict(data) == on
    assert Settings.from_dict(off.to_dict()) == off
    assert Settings.from_dict(off.to_dict()).supply is False


def test_supply_without_the_economy_is_refused():
    with pytest.raises(ValueError, match="supply"):
        Settings.from_dict({"seed": 1, "supply": True})
    with pytest.raises(ValueError, match="supply"):
        Settings.from_dict({"seed": 1, "economy": False, "supply": True})
    with pytest.raises(ValueError, match="supply"):
        Settings.from_dict({"seed": 1, "economy": True, "supply": "yes"})
    assert Settings.from_dict({"seed": 1, "supply": False}).supply is False


# --- catalog rules -----------------------------------------------------------

def test_supply_rules_have_defaults_and_the_shipped_values():
    assert model.SUPPLY_RULE_DEFAULTS == {"supply_combat_mult": 0.7, "supply_attrition": 1.0}
    assert not set(model.SUPPLY_RULE_DEFAULTS) & set(model.ECONOMY_RULE_DEFAULTS)
    assert CATALOG.rules["supply_combat_mult"] == 0.7
    assert CATALOG.rules["supply_attrition"] == 1.0
    data = CATALOG.to_dict()
    for key in model.SUPPLY_RULE_DEFAULTS:
        del data["rules"][key]
    bare = Catalog.from_dict(data)
    assert "supply_combat_mult" not in bare.rules            # defaults are not injected
    assert bare.rule("supply_combat_mult") == 0.7
    assert bare.rule("supply_attrition") == 1.0


@pytest.mark.parametrize("key", sorted(model.SUPPLY_RULE_DEFAULTS))
def test_supply_rules_are_numbers_of_zero_or_more(key):
    data = CATALOG.to_dict()
    data["rules"][key] = 0
    assert Catalog.from_dict(data).rule(key) == 0
    data["rules"][key] = 0.25
    assert Catalog.from_dict(data).rule(key) == 0.25
    for bad in (-0.1, "1", True, None):
        data["rules"][key] = bad
        with pytest.raises(ValueError, match=key):
            Catalog.from_dict(data)


# --- state -------------------------------------------------------------------

def test_state_writes_cut_off_only_with_supply_on():
    game_map = grid_map()
    state = make_state(game_map, POCKETS)
    off = state.to_dict()
    assert "cut_off" not in off
    assert GameState.from_dict(off).supply is False
    assert GameState.from_dict(off).cut_off == {}

    state.supply = True
    state.cut_off = {B: ["r21", "r03"], A: []}                # unsorted on purpose
    data = state.to_dict()
    keys = list(data)
    assert keys[-1] == "cut_off" and keys[-2] == "construction_queue"
    assert data["cut_off"] == {A: [], B: ["r03", "r21"]}
    assert list(data["cut_off"]) == [A, B]
    back = GameState.from_dict(json.loads(json.dumps(data)))
    assert back.supply is True
    assert back.cut_off == {A: [], B: ["r03", "r21"]}
    assert back.to_dict() == data


def test_an_empty_cut_off_key_still_means_supply_on():
    data = make_state(grid_map()).to_dict()
    data["cut_off"] = {}
    back = GameState.from_dict(data)
    assert back.supply is True and back.to_dict()["cut_off"] == {}


@pytest.mark.parametrize("bad", [[], {"ardenia": "r01"}, {"ardenia": [3]}])
def test_a_malformed_cut_off_key_is_refused(bad):
    data = make_state(grid_map()).to_dict()
    data["cut_off"] = bad
    with pytest.raises(ValueError):
        GameState.from_dict(data)


def test_copy_keeps_supply_and_shares_nothing():
    state = make_state(grid_map(), POCKETS)
    state.supply = True
    state.cut_off = {A: ["r06"], B: ["r03"]}
    twin = state.copy()
    assert twin.supply is True and twin.cut_off == state.cut_off
    twin.cut_off[A].append("r99")
    twin.cut_off[B] = []
    assert state.cut_off == {A: ["r06"], B: ["r03"]}
    plain = make_state(grid_map()).copy()
    assert plain.supply is False and plain.cut_off == {}


# --- initial_state -----------------------------------------------------------

def test_initial_state_with_supply_in_play():
    game_map = generate_map(3, 16, economy=True)
    state = initial_state(game_map, CATALOG, Settings(seed=3, economy=True, supply=True))
    assert state.supply is True
    assert state.cut_off == {A: [], B: []}
    assert state.to_dict()["cut_off"] == {A: [], B: []}


@pytest.mark.parametrize("settings", [
    Settings(seed=3, economy=True), Settings(seed=3), Settings(seed=3, supply=True)])
def test_initial_state_without_supply_writes_no_cut_off(settings):
    game_map = generate_map(3, 16, economy=settings.economy)
    state = initial_state(game_map, CATALOG, settings)
    assert state.supply is False and state.cut_off == {}
    assert "cut_off" not in state.to_dict()
    with_supply = Settings(seed=3, economy=True, supply=True)
    if settings.economy:
        # Supply adds the one key and changes nothing else.
        on = initial_state(game_map, CATALOG, with_supply).to_dict()
        del on["cut_off"]
        assert on == state.to_dict()


def test_initial_state_records_a_pocket_on_a_hand_built_map():
    game_map = grid_map()
    # A map can start with a pocket: Ardenia's r03 has no Ardenian neighbour.
    for rid, owner in (("r02", B), ("r05", B), ("r06", B)):
        game_map.regions[rid].owner = owner
    game_map.validate()
    state = initial_state(game_map, CATALOG, Settings(seed=1, economy=True, supply=True))
    assert state.cut_off == {A: ["r03"], B: []}
