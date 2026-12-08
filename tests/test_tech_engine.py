"""Tests for phase 5 stage A in play (docs/contracts.md 13.4 to 13.6):
research orders and their validation, spending, breakthroughs, the combat
multiplier, the income bonus, factory levels, gated builds, the schema, and
the guarantee that a game with tech off is phase 4's, byte for byte.

Scenarios are small hand-built maps; engine orders are ``ValidOrders``
built directly, validation is exercised through ``validate_orders``.
"""

from __future__ import annotations

import copy
import json

import pytest

from frontlines.cli import main
from frontlines.engine.combat import _power, resolve_battle
from frontlines.engine.resolve import resolve_turn
from frontlines.mapgen import generate_map
from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    TechState,
    Unit,
    UnitOrder,
    load_default_catalog,
    rng_for,
    unit_sort_key,
)
from frontlines.orders import (
    ORDERS_JSON_SCHEMA_ECONOMY,
    ORDERS_JSON_SCHEMA_FOG_ECONOMY,
    NO_TECH_REASON,
    ValidOrders,
    orders_schema,
    validate_orders,
)
from frontlines.runner import create_run
from frontlines.setup import initial_state
from frontlines.storage import RunDir, read_json

A, B = "ardenia", "valmark"


def calm_catalog() -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules["random_spread"] = 0.0
    return catalog


FULL = load_default_catalog()
CALM = calm_catalog()
CALM.rules["research_grant"] = 0      # the grant has its own tests, at the end
GRANT = calm_catalog()               # with the default grant of 20
TECH = Settings(seed=7, economy=True, tech=True)
FOGTECH = Settings(seed=7, economy=True, tech=True, fog=True)
NOTECH = Settings(seed=7, economy=True)
FIELDS = ("armor", "artillery", "aviation", "industry", "infantry")

# r01 (A capital) - r02 - r03 (A city); r02 - r04 - r05 - r06 (B capital); r03 - r05.
ROWS = {
    "r01": (A, "urban", 4, 6, True),
    "r02": (A, "plains", 3, 2, False),
    "r03": (A, "plains", 3, 3, True),
    "r04": (B, "plains", 3, 1, False),
    "r05": (B, "plains", 3, 2, False),
    "r06": (B, "urban", 4, 5, True),
}
EDGES = [("r01", "r02"), ("r02", "r03"), ("r02", "r04"), ("r03", "r05"),
         ("r04", "r05"), ("r05", "r06")]


def build_map() -> GameMap:
    neighbors = {rid: [] for rid in ROWS}
    for x, y in EDGES:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain=terrain,
                    neighbors=sorted(neighbors[rid]),
                    resources={"production": production, "manpower": 1},
                    capacity=capacity, owner=owner, city=city)
        for rid, (owner, terrain, capacity, production, city) in ROWS.items()
    }
    game_map = GameMap(name="tiny", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                                NationDef(B, "Valmark", "#3a6ea5", "r06")],
                       regions=regions)
    game_map.validate()
    return game_map


MAP = build_map()


def U(uid, nation, unit_type, region, move=None, strength=None) -> Unit:
    if strength is None:
        strength = CALM.units[unit_type].max_strength
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)


# Two infantry in each capital keep both sides alive and the game running.
def quiet_units() -> list[Unit]:
    return [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r06")]


def make_state(units=None, points=(100, 100), levels=None, research=None,
               date="1918-01", turn=0, tech=True, manpower=(100, 100)) -> GameState:
    units = quiet_units() if units is None else units
    units = {unit.id: unit for unit in sorted(units, key=lambda u: unit_sort_key(u.id))}
    seq = max((unit_sort_key(uid) for uid in units), default=0) + 1
    nations = {}
    for index, nation_id in enumerate((A, B)):
        nation = NationState(points[index], manpower=manpower[index], manpower_income=0)
        if tech:
            nation.tech = {fid: TechState() for fid in FIELDS}
            for fid, (level, progress) in (levels or {}).get(nation_id, {}).items():
                nation.tech[fid] = TechState(level, progress)
            nation.research = dict((research or {}).get(nation_id, {}))
        nations[nation_id] = nation
    return GameState(
        turn=turn, date=date, status="running", outcome=None, nations=nations,
        owners={rid: MAP.regions[rid].owner for rid in sorted(MAP.regions)},
        units=units, build_queue=[], next_unit_seq=seq, economy=True)


def play(state, orders=None, catalog=CALM, settings=TECH):
    return resolve_turn(state, MAP, catalog, settings, orders or {})


def of_type(events, *types) -> list[dict]:
    return [event for event in events if event["type"] in types]


def types(events) -> list[str]:
    return [event["type"] for event in events]


def snapshot(state: GameState) -> str:
    return json.dumps(state.to_dict(), sort_keys=True)


def valid(**kwargs) -> ValidOrders:
    return ValidOrders(**kwargs)


def check(raw, state=None, settings=TECH, catalog=FULL, nation=A):
    return validate_orders(state or make_state(), MAP, catalog, settings, nation, raw)


# ---------------------------------------------------------------------------
# Settings, setup and the state's agreement with them
# ---------------------------------------------------------------------------

def test_the_state_and_the_settings_must_agree_on_tech():
    with pytest.raises(ValueError, match="tech on but the state"):
        play(make_state(tech=False))
    with pytest.raises(ValueError, match="tech off but the state"):
        play(make_state(tech=True), settings=NOTECH)
    state = make_state(tech=True)
    state.nations[B].tech = None            # one nation only
    with pytest.raises(ValueError, match="tech on but the state"):
        play(state)


def test_tech_without_the_economy_is_refused_by_the_engine():
    state = make_state(tech=False)
    state.economy = False
    for nation in state.nations.values():
        nation.manpower = nation.manpower_income = None
    with pytest.raises(ValueError, match="tech on without the economy"):
        play(state, settings=Settings(seed=7, tech=True))


def test_initial_state_with_tech_has_level_zero_everywhere():
    game_map = generate_map(3, 12, economy=True)
    settings = Settings(seed=3, economy=True, tech=True)
    state = initial_state(game_map, FULL, settings)
    for nation in state.nations.values():
        assert nation.tech == {fid: TechState() for fid in FIELDS}
        assert nation.research == {}
    data = state.to_dict()["nations"]
    for nation_id in data:
        assert data[nation_id]["tech"]["armor"] == {"level": 0, "progress": 0}
        assert data[nation_id]["research"] == {}
    # The starting units only use phase 4 types.
    assert {unit.type for unit in state.units.values()} <= {
        "infantry", "artillery", "cavalry", "tank"}


def test_initial_state_with_tech_off_has_no_tech_keys_even_with_the_full_catalog():
    game_map = generate_map(3, 12, economy=True)
    state = initial_state(game_map, FULL, Settings(seed=3, economy=True))
    for nation in state.to_dict()["nations"].values():
        assert "tech" not in nation and "research" not in nation


# ---------------------------------------------------------------------------
# Orders: the research section
# ---------------------------------------------------------------------------

def research_of(raw_research, **kwargs):
    orders, rejections = check({"research": raw_research}, **kwargs)
    return orders.research, rejections


def test_research_null_or_missing_keeps_the_allocation():
    assert check({})[0].research is None
    assert research_of(None) == (None, [])
    assert check(None)[0].research is None


def test_an_object_replaces_the_allocation_and_empty_clears_it():
    assert research_of({"armor": 10, "industry": 5}) == ({"armor": 10, "industry": 5}, [])
    assert research_of({}) == ({}, [])


def test_zero_entries_are_dropped_and_the_result_is_sorted():
    result, rejections = research_of({"industry": 5, "armor": 10, "artillery": 0,
                                      "infantry": 0})
    assert rejections == []
    assert result == {"armor": 10, "industry": 5}
    assert list(result) == ["armor", "industry"]


def test_a_float_with_no_fraction_counts_and_a_total_over_the_points_is_allowed():
    result, rejections = research_of({"armor": 10.0, "industry": 5000})
    assert rejections == [] and result == {"armor": 10, "industry": 5000}
    assert type(result["armor"]) is int


@pytest.mark.parametrize("entry, reason", [
    ({"naval": 5}, "not a research field"),
    ({"armor": -1}, "0 or more"),
    ({"armor": 2.5}, "whole number"),
    ({"armor": "10"}, "whole number"),
    ({"armor": True}, "whole number"),
    ({"armor": None}, "whole number"),
    ({"armor": [3]}, "whole number"),
])
def test_a_bad_entry_is_rejected_and_the_rest_still_count(entry, reason):
    result, rejections = research_of({**entry, "industry": 7})
    assert result == {"industry": 7}
    assert len(rejections) == 1
    assert reason in rejections[0]["reason"]
    assert set(rejections[0]["order"]) == {"research"}
    assert list(rejections[0]["order"]["research"]) == list(entry)


def test_the_fields_are_named_in_an_unknown_field_reason():
    _, rejections = research_of({"naval": 5})
    assert rejections[0]["reason"] == (
        "naval is not a research field; the fields are armor, artillery, aviation, industry, infantry")


def test_entries_are_checked_in_sorted_key_order():
    _, rejections = research_of({"zeta": 1, "alpha": 1, "armor": -3})
    assert [list(r["order"]["research"])[0] for r in rejections] == ["alpha", "armor", "zeta"]


def test_a_field_at_its_top_level_takes_no_points():
    state = make_state(levels={A: {"armor": (3, 0)}})
    result, rejections = research_of({"armor": 5, "industry": 5}, state=state)
    assert result == {"industry": 5}
    assert rejections[0]["reason"] == "armor is already at its top level"
    assert research_of({"armor": 0}, state=state) == ({}, [])


@pytest.mark.parametrize("section", [5, "armor", [1], True, 1.5])
def test_a_research_section_that_is_not_an_object_is_rejected_whole(section):
    result, rejections = research_of(section)
    assert result is None
    assert len(rejections) == 1
    assert "research must be an object or null" in rejections[0]["reason"]
    assert "allocation is kept" in rejections[0]["reason"]


def test_a_bad_research_section_does_not_stop_the_other_sections():
    orders, rejections = check({"research": 5,
                                "builds": [{"unit_type": "infantry", "region": "r01",
                                            "count": 1}]})
    assert orders.builds == [("infantry", "r01")] and len(rejections) == 1


@pytest.mark.parametrize("settings", [NOTECH, Settings(seed=7)])
def test_research_without_tech_is_rejected_whole(settings):
    state = make_state(tech=False)
    orders, rejections = validate_orders(state, MAP, FULL, settings, A,
                                         {"research": {"armor": 5}})
    assert orders.research is None
    assert rejections == [{"order": {"research": {"armor": 5}},
                           "reason": f"{NO_TECH_REASON}; the whole research section was ignored"}]
    # null is the same as leaving it out.
    assert validate_orders(state, MAP, FULL, settings, A, {"research": None})[1] == []


# ---------------------------------------------------------------------------
# Orders: gated builds and the factory level
# ---------------------------------------------------------------------------

def test_a_gated_build_is_rejected_with_the_contract_reason_then_accepted_after_the_level():
    raw = {"builds": [{"unit_type": "medium_tank", "region": "r01", "count": 2}]}
    orders, rejections = check(raw)
    assert orders.builds == []
    assert rejections == [{
        "order": {"unit_type": "medium_tank", "region": "r01", "count": 2},
        "reason": "medium_tank needs armor 1 (you have armor 0)"}]

    state = make_state(levels={A: {"armor": (1, 0)}})
    orders, rejections = check(raw, state=state)
    assert orders.builds == [("medium_tank", "r01")] * 2 and rejections == []

    state = make_state(levels={A: {"armor": (1, 0)}})
    heavy = {"builds": [{"unit_type": "heavy_tank", "region": "r01", "count": 1}]}
    assert check(heavy, state=state)[1][0]["reason"] == (
        "heavy_tank needs armor 3 (you have armor 1)")


def test_the_requirement_is_checked_right_after_the_unit_type_is_known():
    raw = {"builds": [{"unit_type": "medium_tank", "region": "nowhere", "count": 1}]}
    assert check(raw)[1][0]["reason"] == "medium_tank needs armor 1 (you have armor 0)"
    raw = {"builds": [{"unit_type": "nonsense", "region": "r01", "count": 1}]}
    assert "not a unit type" in check(raw)[1][0]["reason"]


def test_a_rejected_gated_build_spends_nothing():
    raw = {"builds": [{"unit_type": "medium_tank", "region": "r01", "count": 1},
                      {"unit_type": "infantry", "region": "r01", "count": 3}]}
    orders, rejections = check(raw, state=make_state(points=(30, 30)))
    assert orders.builds == [("infantry", "r01")] * 3 and len(rejections) == 1


def test_the_other_nation_has_its_own_levels():
    state = make_state(levels={A: {"armor": (1, 0)}})
    raw = {"builds": [{"unit_type": "medium_tank", "region": "r06", "count": 1}]}
    assert check(raw, state=state, nation=B)[1][0]["reason"].startswith("medium_tank needs")
    assert check(raw, state=state, nation=B)[0].builds == []


def test_the_factory_goes_to_level_three_at_industry_two():
    construct = {"construct": [{"building": "factory", "region": "r01"}]}
    for level, accepted in ((0, False), (1, False), (2, True), (3, True)):
        state = make_state(levels={A: {"industry": (level, 0)}})
        state.buildings = {"r01": {"factory": 2}}
        orders, rejections = check(construct, state=state)
        assert (orders.construct == [("factory", "r01")]) is accepted, level
        if not accepted:
            assert "already at level 2, the highest" in rejections[0]["reason"]
    state = make_state(levels={A: {"industry": (2, 0)}})
    state.buildings = {"r01": {"factory": 3}}
    assert check(construct, state=state)[0].construct == []


def test_the_engine_enforces_the_factory_level_and_the_requirements():
    state = make_state()
    state.buildings = {"r01": {"factory": 2}}
    with pytest.raises(ValueError, match="highest level"):
        play(state, {A: valid(construct=[("factory", "r01")])})
    state = make_state(levels={A: {"industry": (2, 0)}})
    state.buildings = {"r01": {"factory": 2}}
    result = play(state, {A: valid(construct=[("factory", "r01")])})
    assert of_type(result.events, "construction_started")[0]["building"] == "factory"
    with pytest.raises(ValueError, match="needs armor 1"):
        play(make_state(), {A: valid(builds=[("medium_tank", "r01")])})
    result = play(make_state(levels={A: {"armor": (1, 0)}}),
                  {A: valid(builds=[("medium_tank", "r01")])})
    assert of_type(result.events, "build_started")[0]["unit_type"] == "medium_tank"


def test_the_engine_refuses_research_the_validator_would_never_accept():
    with pytest.raises(ValueError, match="without tech"):
        play(make_state(tech=False), {A: valid(research={"armor": 5})}, settings=NOTECH)
    with pytest.raises(ValueError, match="unknown field"):
        play(make_state(), {A: valid(research={"naval": 5})})
    with pytest.raises(ValueError):
        play(make_state(), {A: valid(research={"armor": -5})})
    with pytest.raises(ValueError, match="finished"):
        play(make_state(levels={A: {"armor": (3, 0)}}), {A: valid(research={"armor": 5})})


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

def test_the_schema_is_unchanged_without_tech_fields():
    assert orders_schema(False, True) is ORDERS_JSON_SCHEMA_ECONOMY
    assert orders_schema(True, True, ()) is ORDERS_JSON_SCHEMA_FOG_ECONOMY
    assert orders_schema(True, True, []) is ORDERS_JSON_SCHEMA_FOG_ECONOMY
    assert "research" not in orders_schema(True, True)["properties"]
    assert "research" not in orders_schema(True, False, FIELDS)["properties"]


@pytest.mark.parametrize("fog", [False, True])
def test_the_schema_with_tech_fields_adds_a_nullable_research_after_construct(fog):
    base = orders_schema(fog, True)
    schema = orders_schema(fog, True, ["infantry", "armor", "industry", "artillery", "aviation"])
    keys = list(schema["properties"])
    assert keys.index("research") == keys.index("construct") + 1
    assert [key for key in keys if key not in ("research", "bomb")] == list(base["properties"])
    assert schema["required"] == keys
    research = schema["properties"]["research"]
    assert research["type"] == ["object", "null"]
    assert list(research["properties"]) == list(FIELDS)
    assert all(prop == {"type": "integer"} for prop in research["properties"].values())
    assert research["required"] == list(FIELDS)
    assert research["additionalProperties"] is False
    # The base schema was not touched.
    assert "research" not in base["properties"]
    assert "research" not in ORDERS_JSON_SCHEMA_ECONOMY["properties"]


# ---------------------------------------------------------------------------
# Step 1: standing allocation and spending
# ---------------------------------------------------------------------------

def test_research_is_paid_after_builds_constructions_and_recon_in_event_order():
    state = make_state(points=(100, 100))
    orders = {A: valid(
        unit_orders={"u1": UnitOrder("hold")},
        builds=[("infantry", "r01")],
        recon=["r04"],
        construct=[("fort", "r01")],
        research={"armor": 50, "artillery": 50})}
    result = play(state, orders, settings=FOGTECH)
    # 100 - 10 (infantry) - 8 (recon) - 20 (fort) = 62 left: armor 50, artillery 12.
    assert types(result.events)[:6] == [
        "order_set", "research_set", "build_started", "recon", "construction_started",
        "research"]
    research = of_type(result.events, "research")
    assert research == [{"type": "research", "nation": A,
                         "spent": {"armor": 50, "artillery": 12}}]
    assert of_type(result.events, "research_set") == [
        {"type": "research_set", "nation": A, "research": {"armor": 50, "artillery": 50}}]
    nation = result.state.nations[A]
    assert nation.tech["armor"] == TechState(0, 50)
    assert nation.tech["artillery"] == TechState(0, 12)
    assert nation.research == {"armor": 50, "artillery": 50}
    # 100 - 10 - 8 - 20 - 62 = 0, then the income of 11.
    assert nation.production_points == 11


def test_research_takes_min_of_the_allocation_and_the_points_left():
    state = make_state(points=(5, 100))
    result = play(state, {A: valid(research={"armor": 30, "industry": 30})})
    assert of_type(result.events, "research")[0]["spent"] == {"armor": 5}
    assert result.state.nations[A].tech["armor"].progress == 5
    assert result.state.nations[A].tech["industry"].progress == 0
    assert result.state.nations[A].production_points == 11
    # Standing, so it goes on: next turn 11 points go the same way.
    again = play(result.state)
    assert of_type(again.events, "research")[0]["spent"] == {"armor": 11}


def test_fields_are_paid_in_sorted_order():
    state = make_state(points=(20, 100))
    result = play(state, {A: valid(research={"infantry": 15, "armor": 15})})
    assert of_type(result.events, "research")[0]["spent"] == {"armor": 15, "infantry": 5}
    assert list(of_type(result.events, "research")[0]["spent"]) == ["armor", "infantry"]


def test_no_research_event_when_nothing_was_spent():
    result = play(make_state(), {A: valid(unit_orders={"u1": UnitOrder("hold")})})
    assert not of_type(result.events, "research", "research_set")
    result = play(make_state(points=(0, 0)), {A: valid(research={"armor": 5})})
    assert not of_type(result.events, "research")
    assert of_type(result.events, "research_set")


def test_research_set_is_written_even_when_unchanged():
    state = make_state(research={A: {"armor": 10}})
    result = play(state, {A: valid(research={"armor": 10})})
    assert of_type(result.events, "research_set") == [
        {"type": "research_set", "nation": A, "research": {"armor": 10}}]


def test_the_allocation_is_kept_across_a_missed_turn_and_replaced_or_cleared():
    state = make_state()
    state = play(state, {A: valid(research={"armor": 10, "industry": 4})}).state
    assert state.nations[A].research == {"armor": 10, "industry": 4}

    # A misses its deadline (no orders at all): the allocation stands and is paid.
    for orders in ({}, {A: None}, {B: valid()}):
        result = play(state, orders)
        assert result.state.nations[A].research == {"armor": 10, "industry": 4}
        assert of_type(result.events, "research")[0]["spent"] == {"armor": 10, "industry": 4}
        assert not of_type(result.events, "research_set")
    # Orders with research left null keep it too.
    result = play(state, {A: valid()})
    assert result.state.nations[A].research == {"armor": 10, "industry": 4}

    replaced = play(state, {A: valid(research={"industry": 6})})
    assert replaced.state.nations[A].research == {"industry": 6}
    assert of_type(replaced.events, "research")[0]["spent"] == {"industry": 6}

    cleared = play(state, {A: valid(research={})})
    assert cleared.state.nations[A].research == {}
    assert of_type(cleared.events, "research_set")[0]["research"] == {}
    assert not of_type(cleared.events, "research")
    assert cleared.state.nations[A].production_points == state.nations[A].production_points + 11


def test_each_nation_spends_its_own_points_on_its_own_progress():
    state = make_state()
    result = play(state, {A: valid(research={"armor": 10}), B: valid(research={"industry": 20})})
    assert result.state.nations[A].tech["armor"].progress == 10
    assert result.state.nations[B].tech["industry"].progress == 20
    assert result.state.nations[B].tech["armor"].progress == 0
    assert [e["nation"] for e in of_type(result.events, "research")] == [A, B]


def test_the_turn_file_carries_tech_and_research_and_reads_back():
    result = play(make_state(), {A: valid(research={"industry": 6, "armor": 1})})
    data = result.state.to_dict()
    assert data["nations"][A]["tech"]["industry"] == {"level": 0, "progress": 6}
    assert data["nations"][A]["research"] == {"armor": 1, "industry": 6}
    assert data["nations"][B]["research"] == {}
    assert GameState.from_dict(json.loads(json.dumps(data))) == result.state


def test_the_input_state_is_not_modified():
    state = make_state()
    before = snapshot(state)
    play(state, {A: valid(research={"armor": 10})})
    assert snapshot(state) == before


# ---------------------------------------------------------------------------
# Step 5: breakthroughs
# ---------------------------------------------------------------------------

# rng_for(seed, 1, "research") draws, first and second:
#   seed 1: 0.050 0.346     seed 2: 0.933 0.334     seed 3: 0.030 0.566
PRICE_ARMOR_1 = 930          # 300 * 310 / 100, in 1918


def at_progress(progress, seed, field="armor", level=0, date="1918-01", **kwargs):
    state = make_state(levels={A: {field: (level, progress)}}, date=date, **kwargs)
    settings = Settings(seed=seed, economy=True, tech=True)
    return play(state, settings=settings)


def test_the_pinned_seeds_draw_what_these_tests_assume():
    draws = {seed: [rng_for(seed, 1, "research").random()] for seed in (1, 2, 3)}
    assert draws[1][0] < 0.5 and draws[3][0] < 0.5 and draws[2][0] >= 0.5
    rng = rng_for(2, 1, "research")
    rng.random()
    assert rng.random() < 0.5
    rng = rng_for(3, 1, "research")
    rng.random()
    assert rng.random() >= 0.5


def test_no_breakthrough_below_the_price():
    result = at_progress(PRICE_ARMOR_1 - 1, seed=1)
    assert not of_type(result.events, "tech_breakthrough")
    assert result.state.nations[A].tech["armor"] == TechState(0, PRICE_ARMOR_1 - 1)


def test_a_breakthrough_by_chance_when_the_draw_is_low():
    result = at_progress(PRICE_ARMOR_1 + 10, seed=1)
    assert of_type(result.events, "tech_breakthrough") == [
        {"type": "tech_breakthrough", "nation": A, "field": "armor", "level": 1}]
    assert result.state.nations[A].tech["armor"] == TechState(1, 10)      # carry-over


def test_no_breakthrough_when_the_draw_is_high_and_progress_is_not_certain():
    result = at_progress(PRICE_ARMOR_1, seed=2)
    assert not of_type(result.events, "tech_breakthrough")
    assert result.state.nations[A].tech["armor"] == TechState(0, PRICE_ARMOR_1)


def test_a_breakthrough_is_certain_at_one_and_a_half_times_the_price():
    certain = PRICE_ARMOR_1 * 3 // 2                       # 1395, exact
    assert certain * 100 >= PRICE_ARMOR_1 * 150 > (certain - 1) * 100
    result = at_progress(certain, seed=2)                  # a high draw
    assert [e["field"] for e in of_type(result.events, "tech_breakthrough")] == ["armor"]
    assert result.state.nations[A].tech["armor"] == TechState(1, certain - PRICE_ARMOR_1)
    result = at_progress(certain - 1, seed=2)
    assert not of_type(result.events, "tech_breakthrough")


def test_at_most_one_level_a_turn_and_the_rest_carries_over():
    result = at_progress(6000, seed=1)
    assert [e["level"] for e in of_type(result.events, "tech_breakthrough")] == [1]
    armor = result.state.nations[A].tech["armor"]
    assert armor == TechState(1, 6000 - PRICE_ARMOR_1)
    # Level 2 costs 600 * 550 / 100 = 3300 in 1918; 5070 is past 1.5 x 3300.
    again = play(result.state, settings=Settings(seed=1, economy=True, tech=True))
    assert of_type(again.events, "tech_breakthrough")[0]["level"] == 2
    assert again.state.nations[A].tech["armor"] == TechState(2, 5070 - 3300)


def test_the_top_level_clears_progress_and_leaves_the_allocation():
    state = make_state(levels={A: {"industry": (2, 12000)}},
                       research={A: {"industry": 5, "armor": 5}})
    result = play(state, settings=Settings(seed=1, economy=True, tech=True))
    # Level 3 of industry: 1000 * 760 / 100 = 7600; 12000 is past 1.5 x 7600 (11400).
    # (The 5 points of industry research were spent first: progress 12005.)
    assert of_type(result.events, "tech_breakthrough") == [
        {"type": "tech_breakthrough", "nation": A, "field": "industry", "level": 3}]
    nation = result.state.nations[A]
    assert nation.tech["industry"] == TechState(3, 0)
    assert nation.research == {"armor": 5}
    assert result.state.to_dict()["nations"][A]["research"] == {"armor": 5}
    # And nothing more is spent on it.
    again = play(result.state)
    assert of_type(again.events, "research")[0]["spent"] == {"armor": 5}
    assert "industry" not in again.state.nations[A].research


def test_spending_this_turn_counts_towards_the_breakthrough():
    state = make_state(levels={A: {"armor": (0, PRICE_ARMOR_1 - 20)}},
                       research={A: {"armor": 20}})
    result = play(state, settings=Settings(seed=1, economy=True, tech=True))
    assert of_type(result.events, "tech_breakthrough")
    assert result.state.nations[A].tech["armor"] == TechState(1, 0)


def test_the_price_is_taken_at_the_input_states_date():
    # Level 1 is 390 points in 1924 (one year early: 300 * 130 / 100) and 300 in 1925.
    # 1924-12 plus a turn is 1925-01, but the price is the one the leaders saw.
    settings = Settings(seed=1, economy=True, tech=True)
    state = make_state(levels={A: {"armor": (0, 300)}}, date="1924-12")
    result = play(state, settings=settings)
    assert result.state.date == "1925-01"
    assert not of_type(result.events, "tech_breakthrough")
    state = make_state(levels={A: {"armor": (0, 300)}}, date="1925-01")
    assert of_type(play(state, settings=settings).events, "tech_breakthrough")


def test_draws_follow_nation_then_field_order_and_only_qualifying_fields_draw():
    for seed in (2, 3):
        rng = rng_for(seed, 1, "research")
        first, second = rng.random(), rng.random()
        state = make_state(levels={A: {"armor": (0, PRICE_ARMOR_1), "infantry": (0, 5)},
                                   B: {"artillery": (0, PRICE_ARMOR_1)}})
        result = play(state, settings=Settings(seed=seed, economy=True, tech=True))
        got = [(e["nation"], e["field"]) for e in of_type(result.events, "tech_breakthrough")]
        expected = ([(A, "armor")] if first < 0.5 else []) + (
            [(B, "artillery")] if second < 0.5 else [])
        assert got == expected, seed
    # Seed 2 draws 0.933 then 0.334: only B's field breaks through; seed 3 the reverse.
    assert rng_for(2, 1, "research").random() >= 0.5
    assert rng_for(3, 1, "research").random() < 0.5


def test_the_breakthrough_events_come_after_income_and_before_game_over():
    state = make_state(levels={B: {"armor": (0, 5000)}, A: {"industry": (0, 5000)}})
    result = play(state)
    kinds = types(result.events)
    assert kinds[-4:] == ["income", "income", "tech_breakthrough", "tech_breakthrough"]
    assert [e["nation"] for e in of_type(result.events, "tech_breakthrough")] == [A, B]
    # With the last turn reached, game_over comes after them.
    last = play(make_state(levels={A: {"industry": (0, 5000)}}),
                settings=Settings(seed=7, economy=True, tech=True, max_turns=1))
    assert types(last.events)[-2:] == ["tech_breakthrough", "game_over"]


def test_a_level_won_this_turn_does_not_raise_this_turns_income():
    state = make_state(levels={A: {"industry": (0, 5000)}})
    result = play(state)
    assert of_type(result.events, "tech_breakthrough")[0]["field"] == "industry"
    assert of_type(result.events, "income")[0]["amount"] == 11
    assert play(result.state).state.nations[A].income == 11 * 110 // 100


def test_research_is_deterministic():
    def run():
        state = make_state(levels={A: {"armor": (0, 900)}, B: {"industry": (0, 900)}},
                           research={A: {"armor": 40}, B: {"industry": 40}})
        out = []
        for _ in range(6):
            result = play(state, settings=Settings(seed=5, economy=True, tech=True))
            out.append((snapshot(result.state), json.dumps(result.events)))
            state = result.state
        return out
    assert run() == run()


# ---------------------------------------------------------------------------
# Income
# ---------------------------------------------------------------------------

def test_the_industry_bonus_raises_income_and_the_event_shows_it():
    # A holds r01 + r02 + r03: 6 + 2 + 3 = 11. Level 1: 110%, level 2: 120%.
    for level, expected in ((0, 11), (1, 12), (2, 13), (3, 14)):
        state = make_state(levels={A: {"industry": (level, 0)}})
        result = play(state)
        event = [e for e in of_type(result.events, "income") if e["nation"] == A][0]
        assert event["amount"] == expected, level
        assert result.state.nations[A].income == expected
        assert result.state.nations[A].production_points == 100 + expected
        assert event["manpower"] == 3                       # men are not boosted
        b_event = [e for e in of_type(result.events, "income") if e["nation"] == B][0]
        assert b_event["amount"] == 8


def test_factories_count_before_the_percentage():
    state = make_state(levels={A: {"industry": (1, 0)}})
    state.buildings = {"r01": {"factory": 2}}              # +4 points: 15 * 110 // 100 = 16
    result = play(state)
    assert result.state.nations[A].income == 16


def test_income_is_unboosted_with_tech_off():
    state = make_state(tech=False)
    result = play(state, settings=NOTECH)
    assert result.state.nations[A].income == 11


# ---------------------------------------------------------------------------
# Combat
# ---------------------------------------------------------------------------

def tank(uid="u1", nation=A, strength=12.0):
    return U(uid, nation, "tank", "r04", strength=strength)


def test_power_multiplies_the_listed_units_only_and_after_the_river():
    region = MAP.regions["r04"]
    units = [tank("u1"), U("u2", A, "infantry", "r04")]
    plain = _power(units, CALM, region, "assault", True, 1)
    assert plain == 8 + 3
    boosted = _power(units, CALM, region, "assault", True, 1, tech_mult={"u1": 1.1})
    assert boosted == 8 * 1.1 + 3
    defending = _power(units, CALM, region, "assault", False, 1, tech_mult={"u1": 1.1})
    assert defending == (5 * 1.1 + 5) * CALM.terrain["plains"].defense_mult
    clash = _power(units, CALM, region, "clash", True, 1, tech_mult={"u2": 2.0})
    assert clash == 8 + 3 * 2.0
    # River factor, then tech, then supply.
    crossing = _power([tank("u1")], CALM, region, "assault", True, 1,
                      river_crossers=frozenset({"u1"}), tech_mult={"u1": 1.1},
                      out_of_supply=frozenset({"u1"}))
    expected = 8.0
    expected *= CALM.rule("river_attack_mult")
    expected *= 1.1
    expected *= CALM.rule("supply_combat_mult")
    assert crossing == expected


def test_an_empty_or_missing_map_leaves_every_number_unchanged():
    region = MAP.regions["r04"]
    units = [tank("u1", strength=7.3), U("u2", A, "cavalry", "r04", strength=5.5)]
    for attacking in (True, False):
        for kind in ("assault", "clash"):
            base = _power(units, CALM, region, kind, attacking, 2)
            assert _power(units, CALM, region, kind, attacking, 2, tech_mult={}) == base
            assert _power(units, CALM, region, kind, attacking, 2, tech_mult=None) == base
            assert _power(units, CALM, region, kind, attacking, 2,
                          tech_mult={"u99": 3.0}) == base


def test_a_battle_with_an_empty_map_is_the_same_battle():
    import random
    for kind in ("assault", "clash"):
        results = []
        for mult in (None, {}, {"u50": 1.5}):
            attackers = [tank("u1"), U("u3", A, "infantry", "r04")]
            defenders = [U("u2", B, "tank", "r04"), U("u4", B, "artillery", "r04")]
            outcome = resolve_battle(attackers, defenders, MAP.regions["r04"], FULL,
                                     random.Random(3), kind, 1, tech_mult=mult)
            results.append((outcome, [u.strength for u in attackers + defenders]))
        assert results[0] == results[1] == results[2]


def battle_state(levels):
    units = [U("u1", A, "tank", "r02", move="r04"), U("u2", B, "tank", "r04"),
             U("u3", A, "infantry", "r01"), U("u4", B, "infantry", "r06")]
    return make_state(units=units, levels=levels)


def test_armor_level_two_makes_an_old_tank_stronger_in_a_real_battle():
    plain = play(battle_state(None))
    boosted = play(battle_state({A: {"armor": (2, 0)}}))
    assert plain.state.units["u2"].strength > boosted.state.units["u2"].strength
    # The defender at level 2 is hurt less than at level 0 in the same fight.
    defended = play(battle_state({B: {"armor": (2, 0)}}))
    assert defended.state.units["u2"].strength > plain.state.units["u2"].strength
    # The bonus is the owner's own: A's level does not help B's tank.
    assert boosted.state.units["u1"].strength >= plain.state.units["u1"].strength


def test_the_multiplier_comes_from_the_input_states_levels():
    # Armor 2 is won this very turn: the battle is fought at the old level.
    state = battle_state({A: {"armor": (1, 5000)}})
    result = play(state, settings=Settings(seed=1, economy=True, tech=True))
    assert of_type(result.events, "tech_breakthrough")[0]["level"] == 2
    plain = play(battle_state({A: {"armor": (1, 0)}}),
                 settings=Settings(seed=1, economy=True, tech=True))
    assert result.state.units["u2"].strength == plain.state.units["u2"].strength


def test_tech_off_the_combat_is_unchanged_by_the_catalogs_bonus():
    units = [U("u1", A, "tank", "r02", move="r04"), U("u2", B, "tank", "r04"),
             U("u3", A, "infantry", "r01"), U("u4", B, "infantry", "r06")]
    result = play(make_state(units=units, tech=False), settings=NOTECH)
    again = play(make_state(units=copy.deepcopy(units), tech=False), settings=NOTECH,
                 catalog=CALM.for_settings(NOTECH))
    assert snapshot(result.state) == snapshot(again.state)


# ---------------------------------------------------------------------------
# Tech off is phase 4, byte for byte
# ---------------------------------------------------------------------------

def scripted_orders(turn):
    """Fixed orders that make fights, builds and constructions happen."""
    return {
        A: valid(unit_orders={"u1": UnitOrder("move", "r02" if turn % 2 else "r04")},
                 builds=[("infantry", "r01"), ("tank", "r03")] if turn < 5 else [],
                 construct=[("fort", "r03")] if turn == 2 else []),
        B: valid(unit_orders={"u2": UnitOrder("move", "r05" if turn % 2 else "r02")},
                 builds=[("cavalry", "r06")] if turn < 4 else []),
    }


def play_game(catalog, settings, turns=8):
    state = make_state(tech=False, points=(1000, 1000),
                       units=[U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r06"),
                              U("u3", A, "tank", "r02"), U("u4", B, "artillery", "r05")])
    log = []
    for turn in range(turns):
        result = resolve_turn(state, MAP, catalog, settings, scripted_orders(turn))
        log.append(json.dumps({"state": result.state.to_dict(), "events": result.events},
                              sort_keys=True))
        state = result.state
        if state.status != "running":
            break
    return log


@pytest.mark.parametrize("settings", [NOTECH, Settings(seed=9, economy=True, fog=True)])
def test_a_tech_off_game_gives_the_same_turn_files_with_the_full_or_the_stripped_catalog(settings):
    full = play_game(CALM, settings)
    stripped = play_game(CALM.for_settings(settings), settings)
    assert full == stripped and len(full) >= 4
    assert '"tech"' not in "".join(full) and "research" not in "".join(full)


def test_a_tech_off_game_never_sees_the_new_unit_types():
    with pytest.raises(ValueError, match="unknown unit type"):
        play(make_state(tech=False), {A: valid(builds=[("medium_tank", "r01")])},
             settings=NOTECH)
    orders, rejections = validate_orders(make_state(tech=False), MAP, FULL, NOTECH, A,
                                         {"builds": [{"unit_type": "medium_tank",
                                                      "region": "r01", "count": 1}]})
    assert orders.builds == [] and "not a unit type" in rejections[0]["reason"]
    assert "medium_tank" not in rejections[0]["reason"].split("the types are")[1]


def test_validation_with_tech_off_ignores_the_catalogs_requirements():
    raw = {"builds": [{"unit_type": "tank", "region": "r01", "count": 1}],
           "construct": [{"building": "factory", "region": "r01"}]}
    state = make_state(tech=False)
    state.buildings = {"r01": {"factory": 1}}
    full = validate_orders(state, MAP, FULL, NOTECH, A, raw)
    stripped = validate_orders(state, MAP, FULL.for_settings(NOTECH), NOTECH, A, raw)
    assert full == stripped
    assert full[0].construct == [("factory", "r01")]


# ---------------------------------------------------------------------------
# create_run and the command line
# ---------------------------------------------------------------------------

SPECS = {A: {"kind": "scripted", "strategy": "balanced"},
         B: {"kind": "scripted", "strategy": "balanced"}}


def test_create_run_writes_the_catalog_the_game_plays_by(tmp_path):
    game_map = generate_map(3, 12, economy=True)
    on = create_run(tmp_path, "on", game_map, FULL, Settings(seed=3, economy=True, tech=True),
                    SPECS)
    off = create_run(tmp_path, "off", game_map, FULL, Settings(seed=3, economy=True), SPECS)
    assert read_json(on.catalog_path) == FULL.for_settings(TECH).to_dict()
    assert read_json(off.catalog_path) == FULL.for_settings(NOTECH).to_dict()
    assert "tech" not in read_json(off.catalog_path)
    assert sorted(read_json(off.catalog_path)["units"]) == [
        "artillery", "cavalry", "infantry", "tank"]
    assert read_json(on.manifest_path)["settings"]["tech"] is True
    assert "tech" not in read_json(off.manifest_path)["settings"]
    assert "tech" in read_json(on.turn_path(0))["state"]["nations"][A]
    assert "tech" not in read_json(off.turn_path(0))["state"]["nations"][A]


def cli_args(runs, *extra):
    return ["run", "--seed", "3", "--a", "scripted:aggressor", "--b", "scripted:balanced",
            "--regions", "10", "--turns", "3", "--runs-dir", str(runs), "--flat", *extra]


def test_the_cli_has_tech_on_by_default_and_names_no_tech_only_when_it_is_off(tmp_path, capsys):
    assert main(cli_args(tmp_path / "a")) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert "no tech" not in first and "no supply" not in first
    manifest = RunDir(tmp_path / "a" / "seed3-aggressor-vs-balanced").read_manifest()
    assert manifest["settings"]["tech"] is True

    assert main(cli_args(tmp_path / "b", "--no-tech")) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert first.endswith("no tech") or "no tech" in first
    assert "no supply" not in first
    manifest = RunDir(tmp_path / "b" / "seed3-aggressor-vs-balanced").read_manifest()
    assert "tech" not in manifest["settings"]

    assert main(cli_args(tmp_path / "c", "--no-economy")) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert "no economy" in first and "no tech" not in first
    manifest = RunDir(tmp_path / "c" / "seed3-aggressor-vs-balanced").read_manifest()
    assert "tech" not in manifest["settings"]


def test_the_cli_sets_the_calendar(tmp_path, capsys):
    assert main(cli_args(tmp_path / "d", "--start-date", "1925-06",
                         "--months-per-turn", "3", "--no-tech")) == 0
    capsys.readouterr()
    run_dir = RunDir(tmp_path / "d" / "seed3-aggressor-vs-balanced")
    settings = run_dir.read_manifest()["settings"]
    assert settings["start_date"] == "1925-06" and settings["months_per_turn"] == 3
    assert run_dir.read_turn(0)["state"]["date"] == "1925-06"
    assert run_dir.read_turn(1)["state"]["date"] == "1925-09"
    # The defaults are unchanged.
    assert main(cli_args(tmp_path / "e", "--no-tech")) == 0
    capsys.readouterr()
    settings = RunDir(tmp_path / "e" / "seed3-aggressor-vs-balanced").read_manifest()["settings"]
    assert settings["start_date"] == "1918-01" and settings["months_per_turn"] == 1


@pytest.mark.parametrize("extra", [("--months-per-turn", "0"), ("--start-date", "1918"),
                                   ("--start-date", "1918-13")])
def test_the_cli_refuses_a_bad_calendar(tmp_path, capsys, extra):
    assert main(cli_args(tmp_path, *extra)) != 0
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "Traceback" not in err


def test_a_game_with_tech_plays_to_the_end_with_scripted_leaders(tmp_path, capsys):
    assert main(cli_args(tmp_path, "--turns", "6")) == 0
    run_dir = RunDir(tmp_path / "seed3-aggressor-vs-balanced")
    assert run_dir.read_manifest()["status"] == "finished"
    last = run_dir.read_turn(6)["state"]["nations"]
    assert all(set(n["tech"]) == set(FIELDS) for n in last.values())


def test_a_research_object_of_only_bad_entries_keeps_the_allocation():
    """Contracts 13.11: when every entry is rejected the section is ignored."""
    for research in ({"Armour": 10}, {"field": "armor", "points": 10}, {"armor": -1}):
        orders, rejections = check({"research": research})
        assert orders.research is None, research
        assert rejections
    assert check({"research": {"Armour": 10, "armor": 5}})[0].research == {"armor": 5}
    assert check({"research": {"armor": 0}})[0].research == {}


# ---------------------------------------------------------------------------
# The research grant (13.12)
# ---------------------------------------------------------------------------

def test_the_grant_goes_to_the_field_with_the_largest_allocation():
    state = make_state(points=(12, 100), research={A: {"armor": 10, "industry": 15}})
    result = play(state, catalog=GRANT)
    assert of_type(result.events, "research")[0] == {
        "type": "research", "nation": A, "spent": {"armor": 10, "industry": 2},
        "grant": {"industry": 20}}
    nation = result.state.nations[A]
    assert (nation.tech["armor"].progress, nation.tech["industry"].progress) == (10, 22)
    assert nation.production_points == 11       # the grant costs nothing


def test_grant_ties_go_to_the_most_progress_before_spending_then_the_first_id():
    even = {fid: 10 for fid in FIELDS}
    state = make_state(points=(10, 100), research={A: even},
                       levels={A: {"infantry": (0, 5)}})
    event = of_type(play(state, catalog=GRANT).events, "research")[0]
    assert event["spent"] == {"armor": 10} and event["grant"] == {"infantry": 20}
    # No allocation and no progress: every field ties, so the first id takes it.
    events = of_type(play(make_state(), catalog=GRANT).events, "research")
    assert events == [{"type": "research", "nation": n, "spent": {}, "grant": {"armor": 20}}
                      for n in (A, B)]


def test_the_grant_skips_finished_fields_and_stops_when_all_are_finished():
    top = {fid: (3, 0) for fid in FIELDS}
    state = make_state(levels={A: {**top, "infantry": (2, 0)}, B: top})
    events = of_type(play(state, catalog=GRANT).events, "research")
    assert events == [{"type": "research", "nation": A, "spent": {}, "grant": {"infantry": 20}}]


def test_a_catalog_without_the_grant_rule_grants_nothing():
    data = GRANT.to_dict()
    del data["rules"]["research_grant"]
    old = Catalog.from_dict(data)
    assert old.rule("research_grant") == 0
    assert not of_type(play(make_state(), catalog=old).events, "research")
    assert "research_grant" not in GRANT.for_settings(NOTECH).rules
    for bad in (-1, 2.5, "20"):
        data["rules"]["research_grant"] = bad
        with pytest.raises(ValueError):
            Catalog.from_dict(data)
