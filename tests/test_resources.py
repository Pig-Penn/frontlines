"""Phase 4 stage B (docs/contracts.md section 11.1 to 11.3 and 11.5): the
deposit generator, settings, catalog and state keys, and the engine's oil and
steel accounting."""

from __future__ import annotations

import json

import pytest

from frontlines.engine.resolve import resolve_turn
from frontlines.mapgen import generate_map
from frontlines.model import (
    BuildingType, Catalog, ConstructionItem, GameMap, GameState, NationState,
    Settings, UnitType, load_default_catalog, uses_resources,
)
from frontlines.orders import ValidOrders
from frontlines.setup import initial_state

from test_economy_engine import (
    A, B, ECO, OFF, CALM, front_map, line_map, make_state, of_type, U,
)

CATALOG = load_default_catalog()


def dumps(data) -> str:
    return json.dumps(data, sort_keys=True)


def deposits(game_map: GameMap):
    found = {}
    for region in game_map.regions.values():
        kinds = [k for k in ("oil", "steel") if k in region.resources]
        if kinds:
            found[region.id] = kinds
    return found


# --- generator --------------------------------------------------------------

@pytest.mark.parametrize("regions", [16, 30])
@pytest.mark.parametrize("seed", [1, 2, 3, 7, 42])
@pytest.mark.parametrize("geography", [False, True])
def test_deposit_counts_and_rules(seed, regions, geography):
    game_map = generate_map(seed, regions, geography=geography, economy=True)
    want = max(1, (regions + 6) // 12)
    capitals = {n.capital for n in game_map.nations}
    for nation in game_map.nations:
        for kind in ("oil", "steel"):
            owned = [r for r in game_map.regions.values()
                     if r.owner == nation.id and kind in r.resources]
            assert len(owned) == want
            assert all(r.resources[kind] == 1 for r in owned)
            def border(r):
                return any(game_map.regions[n].owner != nation.id for n in r.neighbors)
            free_border = [r for r in game_map.regions.values()
                           if r.owner == nation.id and border(r)
                           and r.id not in capitals
                           and not (set(r.resources) - {"production", "manpower"}) - {kind}]
            # a border deposit, unless the other kind took every border region
            assert any(border(r) for r in owned) or not [
                r for r in free_border if kind not in r.resources]
    for region_id, kinds in deposits(game_map).items():
        assert region_id not in capitals
        assert len(kinds) == 1
    assert want == (3 if regions == 30 else 1)
    game_map.validate()
    assert GameMap.from_dict(game_map.to_dict()).to_dict() == game_map.to_dict()
    assert uses_resources(game_map, Settings(seed=1, economy=True))
    assert not uses_resources(game_map, Settings(seed=1))


def test_deposits_deterministic_and_economy_off_unchanged():
    a = generate_map(5, 30, economy=True)
    b = generate_map(5, 30, economy=True)
    assert dumps(a.to_dict()) == dumps(b.to_dict())
    off = generate_map(5, 30)
    assert deposits(off) == {}
    assert all("manpower" not in r.resources for r in off.regions.values())
    assert not uses_resources(off, Settings(seed=1, economy=True))


def test_many_seeds_generate():
    for seed in range(60):
        for regions in (8, 12, 16, 30, 60):
            game_map = generate_map(seed, regions, economy=True)
            capitals = {n.capital for n in game_map.nations}
            for nation in game_map.nations:
                for kind in ("oil", "steel"):
                    assert sum(1 for r in game_map.regions.values()
                               if r.owner == nation.id and kind in r.resources) >= 1
            assert not capitals & set(deposits(game_map))


# --- settings, catalog, state -----------------------------------------------

def test_settings_round_trip():
    off = Settings(seed=1).to_dict()
    assert "starting_oil" not in off and "starting_steel" not in off
    on = Settings(seed=1, economy=True, starting_oil=7, starting_steel=9)
    data = on.to_dict()
    assert data["starting_oil"] == 7 and data["starting_steel"] == 9
    back = Settings.from_dict(data)
    assert (back.starting_oil, back.starting_steel) == (7, 9)
    assert Settings.from_dict({"seed": 1, "economy": True}).starting_oil == 4
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, "starting_oil": -1})


def test_catalog_values_and_round_trip():
    assert (CATALOG.units["tank"].oil, CATALOG.units["tank"].steel) == (2, 2)
    assert (CATALOG.units["artillery"].oil, CATALOG.units["artillery"].steel) == (0, 1)
    assert CATALOG.units["infantry"].to_dict().keys().isdisjoint({"oil", "steel"})
    assert CATALOG.buildings["factory"].steel == 2
    assert "oil" not in CATALOG.buildings["fort"].to_dict()
    assert Catalog.from_dict(CATALOG.to_dict()).to_dict() == CATALOG.to_dict()
    with pytest.raises(ValueError):
        UnitType.from_dict("x", {**CATALOG.units["tank"].to_dict(), "oil": -1})
    with pytest.raises(ValueError):
        BuildingType.from_dict("x", {**CATALOG.buildings["fort"].to_dict(), "steel": 1.5})


def test_nation_state_round_trip():
    assert NationState(5).to_dict() == {"production_points": 5, "income": 0}
    nation = NationState(5, oil=3, steel=0, oil_income=1, steel_income=0)
    data = nation.to_dict()
    assert data["oil"] == 3 and data["steel"] == 0
    assert NationState.from_dict(data) == nation


def test_initial_state_resources():
    game_map = generate_map(3, 30, economy=True)
    state = initial_state(game_map, CATALOG,
                          Settings(seed=3, economy=True, starting_oil=5, starting_steel=6))
    assert all((n.oil, n.steel, n.oil_income, n.steel_income) == (5, 6, 0, 0)
               for n in state.nations.values())
    plain = initial_state(generate_map(3, 30), CATALOG, Settings(seed=3, economy=True))
    assert all(n.oil is None for n in plain.nations.values())
    off = initial_state(game_map, CATALOG, Settings(seed=3))
    assert all(n.oil is None for n in off.nations.values())


# --- engine -----------------------------------------------------------------

DEPOSITS = {"r02": {"oil": 2}, "r03": {"steel": 1}, "r05": {"oil": 1}}


def res_state(game_map, units=(), oil=(10, 10), steel=(10, 10), **kw):
    state = make_state(game_map, list(units), **kw)
    for nation, o, s in zip((A, B), oil, steel):
        state.nations[nation].oil, state.nations[nation].steel = o, s
        state.nations[nation].oil_income = state.nations[nation].steel_income = 0
    return state


def run(state, game_map, a=None, b=None, settings=ECO):
    return resolve_turn(state, game_map, CALM, settings, {A: a, B: b})


def test_uses_resources_follows_map_and_economy():
    assert uses_resources(line_map(extra=DEPOSITS), ECO)
    assert not uses_resources(line_map(extra=DEPOSITS), OFF)
    assert not uses_resources(line_map(), ECO)


def test_build_pays_oil_and_steel():
    game_map = line_map(extra=DEPOSITS)
    state = res_state(game_map)
    result = run(state, game_map, ValidOrders(builds=[("tank", "r01"), ("artillery", "r01")]))
    nation = result.state.nations[A]
    started = of_type(result.events, "build_started")
    assert [(e["oil"], e["steel"]) for e in started] == [(2, 2), (0, 1)]
    # stock 10/10 less spent, plus income (r02 oil 2, r03 steel 1)
    assert (nation.oil, nation.steel) == (10 - 2 + 2, 10 - 3 + 1)
    assert (nation.oil_income, nation.steel_income) == (2, 1)
    income = [e for e in of_type(result.events, "income") if e["nation"] == A][0]
    assert (income["oil"], income["steel"]) == (2, 1)
    assert result.state.nations[B].oil_income == 1
    assert result.state.nations[B].steel_income == 0


def test_construction_pays_steel():
    game_map = line_map(extra=DEPOSITS)
    state = res_state(game_map)
    result = run(state, game_map, ValidOrders(construct=[("factory", "r02")]))
    event = of_type(result.events, "construction_started")[0]
    assert (event["oil"], event["steel"]) == (0, 2)
    assert result.state.nations[A].steel == 10 - 2 + 1
    fort = run(state, game_map, ValidOrders(construct=[("fort", "r02")]))
    event = of_type(fort.events, "construction_started")[0]
    assert (event["oil"], event["steel"]) == (0, 0)


def test_unpayable_raises():
    game_map = line_map(extra=DEPOSITS)
    with pytest.raises(ValueError, match="oil"):
        run(res_state(game_map, oil=(1, 1)), game_map, ValidOrders(builds=[("tank", "r01")]))
    with pytest.raises(ValueError, match="steel"):
        run(res_state(game_map, steel=(1, 1)), game_map,
            ValidOrders(construct=[("factory", "r02")]))
    with pytest.raises(ValueError, match="steel"):
        run(res_state(game_map, steel=(0, 0)), game_map,
            ValidOrders(builds=[("artillery", "r01")]))


def test_second_item_sees_stock_left_by_first():
    game_map = line_map(extra=DEPOSITS)
    state = res_state(game_map, steel=(3, 3))
    with pytest.raises(ValueError, match="steel"):
        run(state, game_map, ValidOrders(builds=[("tank", "r01")],
                                         construct=[("factory", "r02")]))


def test_state_must_agree_with_map_and_settings():
    with_dep = line_map(extra=DEPOSITS)
    with pytest.raises(ValueError, match="stockpiles"):
        run(make_state(with_dep, []), with_dep)           # deposits, no stockpiles
    plain = line_map()
    with pytest.raises(ValueError, match="stockpiles"):
        run(res_state(plain), plain)                       # stockpiles, no deposits
    with pytest.raises(ValueError):                        # economy off in settings
        resolve_turn(res_state(with_dep), with_dep, CALM, OFF, {})


def test_stage_a_state_unchanged_without_deposits():
    game_map = line_map()
    units = [U("u1", A, "tank", "r01"), U("u2", B, "artillery", "r06")]
    orders = ValidOrders(builds=[("tank", "r01")], construct=[("factory", "r02")])
    first = run(make_state(game_map, units), game_map, orders)
    again = run(make_state(game_map, units), game_map, orders)
    assert dumps(first.events) == dumps(again.events)
    for event in first.events:
        if event["type"] in ("build_started", "construction_started", "income"):
            assert "oil" not in event and "steel" not in event
    for nation in first.state.nations.values():
        assert nation.oil is None and "oil" not in nation.to_dict()
    # The tank and factory cost no oil or steel without deposits.
    assert first.state.nations[A].manpower is not None


def test_stage_a_game_matches_pre_stage_b_bytes():
    """A stage A economy game from a map without deposits: build and
    construction events and the state carry only the stage A keys."""
    game_map = line_map()
    state = make_state(game_map, [])
    result = run(state, game_map, ValidOrders(builds=[("tank", "r01")],
                                              construct=[("rail", "r02")]))
    started = of_type(result.events, "build_started")[0]
    assert set(started) == {"type", "nation", "unit_type", "region", "cost", "manpower"}
    cs = of_type(result.events, "construction_started")[0]
    assert set(cs) == {"type", "nation", "building", "region", "cost"}
    income = of_type(result.events, "income")[0]
    assert set(income) == {"type", "nation", "amount", "manpower"}
    assert set(result.state.to_dict()["nations"][A]) == {
        "production_points", "income", "manpower", "manpower_income"}
