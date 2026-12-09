"""Tests for phase 5 stage B1 (docs/contracts.md section 14): the aviation
catalog data, the tech.py functions, the ``bomb`` orders and bombing in
step 1 of the engine."""

from __future__ import annotations

import copy
import json
import random

import pytest

from frontlines import tech
from frontlines.engine.resolve import resolve_turn
from frontlines.model import (
    TECH_RULE_DEFAULTS,
    Catalog,
    ConstructionItem,
    Settings,
    TechLevel,
    TechState,
    UnitOrder,
    load_default_catalog,
)
from frontlines.orders import ValidOrders, orders_schema, validate_orders

from test_tech_engine import (
    A, B, CALM, FIELDS, FOGTECH, FULL, MAP, NOTECH, TECH,
    U, make_state, of_type, quiet_units, snapshot,
)

AV = ("aviation",)


def levelled(a=0, b=0, **kwargs):
    levels = {}
    if a:
        levels[A] = {"aviation": (a, 0)}
    if b:
        levels[B] = {"aviation": (b, 0)}
    return make_state(levels=levels, **kwargs)


def check(raw, state=None, settings=TECH, catalog=FULL, nation=A):
    return validate_orders(state or levelled(2), MAP, catalog, settings, nation, raw)


def bomb(*regions):
    return {"bomb": [{"region": region} for region in regions]}


def play(state, orders, catalog=CALM, settings=TECH):
    return resolve_turn(state, MAP, catalog, settings, orders)


def stage_a_catalog() -> Catalog:
    data = load_default_catalog().to_dict()
    del data["tech"]["fields"]["aviation"]
    catalog = Catalog.from_dict(data)
    catalog.rules["random_spread"] = 0.0
    return catalog


# ---------------------------------------------------------------------------
# Catalog and tech.py
# ---------------------------------------------------------------------------

def test_the_catalog_has_the_aviation_field():
    field = FULL.tech["aviation"]
    assert field.name == "Aviation"
    assert [(level.year, level.cost) for level in field.levels] == [
        (1925, 300), (1933, 600), (1940, 1000)]
    assert [level.recon_radius_bonus for level in field.levels] == [1, 0, 0]
    assert [level.bomb_missions for level in field.levels] == [0, 1, 1]
    assert [level.bomb_unit_damage for level in field.levels] == [0.0, 0.0, 1.0]
    assert FULL.rule("bomb_cost") == 15 and FULL.rule("bomb_range") == 3


def test_the_new_level_keys_are_written_only_when_not_zero_and_round_trip():
    assert TechLevel(1925, 300).to_dict() == {"year": 1925, "cost": 300}
    level = TechLevel(1940, 1000, recon_radius_bonus=1, bomb_missions=2,
                      bomb_unit_damage=1.5)
    assert level.to_dict() == {"year": 1940, "cost": 1000, "recon_radius_bonus": 1,
                               "bomb_missions": 2, "bomb_unit_damage": 1.5}
    assert Catalog.from_dict(FULL.to_dict()).to_dict() == FULL.to_dict()


@pytest.mark.parametrize("key,value", [
    ("recon_radius_bonus", 1.5), ("bomb_missions", -1), ("bomb_unit_damage", -0.5),
    ("bomb_missions", "1")])
def test_bad_level_values_are_refused(key, value):
    data = load_default_catalog().to_dict()
    data["tech"]["fields"]["aviation"]["levels"][0][key] = value
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


def test_the_bomb_rules_are_tech_rules_and_leave_with_tech():
    assert TECH_RULE_DEFAULTS["bomb_cost"] == 15 and TECH_RULE_DEFAULTS["bomb_range"] == 3
    stripped = FULL.for_settings(Settings(seed=1, economy=True))
    assert "bomb_cost" not in stripped.rules and "bomb_range" not in stripped.rules
    assert "aviation" not in stripped.tech
    # Only the navy leaves (15.2), and with it the naval field (16.3).
    assert FULL.for_settings(TECH).tech == {
        fid: record for fid, record in FULL.tech.items() if fid != "naval"}
    data = load_default_catalog().to_dict()
    data["rules"]["bomb_range"] = -1
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


def test_the_tech_functions_sum_the_levels_reached():
    def levels(n):
        return {"aviation": TechState(n, 0)}
    assert tech.recon_radius(FULL, None) == 1
    assert tech.recon_radius(FULL, levels(0)) == 1
    assert tech.recon_radius(FULL, levels(1)) == 2
    assert tech.recon_radius(FULL, levels(3)) == 2
    assert [tech.bomb_missions(FULL, levels(n)) for n in range(4)] == [0, 0, 1, 2]
    assert tech.bomb_missions(FULL, None) == 0
    assert [tech.bomb_unit_damage(FULL, levels(n)) for n in range(4)] == [0, 0, 0, 1.0]
    other = {"armor": TechState(3, 0), "aviation": TechState(1, 0)}
    assert tech.recon_radius(FULL, other) == 2 and tech.bomb_missions(FULL, other) == 0


def test_a_catalog_without_aviation_has_the_old_numbers():
    catalog = stage_a_catalog()
    levels = {fid: TechState(3, 0) for fid in catalog.tech}
    assert tech.recon_radius(catalog, levels) == 1
    assert tech.bomb_missions(catalog, levels) == 0
    assert tech.bomb_unit_damage(catalog, levels) == 0


def test_region_distance():
    assert tech.region_distance(MAP, {"r01"}, "r01") == 0
    assert tech.region_distance(MAP, {"r01"}, "r06") == 4
    assert tech.region_distance(MAP, {"r01", "r03"}, "r06") == 2
    assert tech.region_distance(MAP, {"r01", "r06"}, "r04") == 2
    assert tech.region_distance(MAP, {"r02"}, "r05") == 2
    assert tech.region_distance(MAP, set(), "r05") is None
    assert tech.region_distance(MAP, {"r01"}, "r99") is None


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def test_a_valid_mission_is_accepted_and_costs_nothing_until_flown():
    valid, rejections = check(bomb("r05"))
    assert valid.bomb == ["r05"] and rejections == []


def test_the_default_for_bomb_is_empty():
    assert ValidOrders().bomb == []
    assert check({})[0].bomb == []
    assert check({"bomb": None})[0].bomb == []


@pytest.mark.parametrize("settings", [NOTECH, Settings(seed=7)])
@pytest.mark.parametrize("section", [[{"region": "r05"}], []])
def test_without_tech_the_whole_section_is_rejected(settings, section):
    state = make_state(tech=False)
    valid, rejections = check({"bomb": section}, state=state, settings=settings)
    assert valid.bomb == []
    assert len(rejections) == 1
    assert rejections[0]["order"] == {"bomb": section}
    assert rejections[0]["reason"] == (
        "there is no bombing in this game; the whole bomb section was ignored")
    # null is the same as leaving it out
    assert check({"bomb": None}, state=state, settings=settings)[1] == []


@pytest.mark.parametrize("section", ["r05", {"region": "r05"}, 5, True])
def test_a_section_that_is_not_a_list_is_rejected_whole(section):
    valid, rejections = check({"bomb": section})
    assert valid.bomb == []
    assert rejections[0]["reason"].startswith("bomb must be a list, got ")
    assert rejections[0]["reason"].endswith("the whole section was ignored")


@pytest.mark.parametrize("item,reason", [
    ("r05", 'each bombing mission must be an object with a region id, such as '
            '{"region": "r17"}, got a string'),
    ({}, 'a bombing mission needs a region id string, such as "r17", got null'),
    ({"region": 5}, 'a bombing mission needs a region id string, such as "r17", '
                    'got a number'),
    ({"region": "r99"}, "r99 is not a region on the map"),
    ({"region": "r01"}, "r01 is not an enemy region"),
    ({"region": "r02"}, "r02 is not an enemy region"),
])
def test_item_shape_and_ownership_reasons(item, reason):
    valid, rejections = check({"bomb": [item]})
    assert valid.bomb == []
    assert rejections[0]["reason"] == reason


def test_the_order_of_the_checks():
    # shape before aviation
    _, rejections = check({"bomb": [{"region": "r99"}]}, state=levelled(0))
    assert rejections[0]["reason"] == "r99 is not a region on the map"
    # aviation before ownership
    _, rejections = check({"bomb": [{"region": "r01"}]}, state=levelled(1))
    assert rejections[0]["reason"] == "bombing needs aviation 2 (you have aviation 1)"
    # the per-turn limit before ownership
    _, rejections = check({"bomb": [{"region": "r05"}, {"region": "r01"}]})
    assert [r["reason"] for r in rejections] == [
        "at most 1 bombing mission a turn; this one was not flown"]
    # ownership before range, range before repeat, repeat before points
    small = copy.deepcopy(CALM)
    small.rules["bomb_range"] = 1
    state = levelled(3, points=(20, 100))
    valid, rejections = check(bomb("r06", "r05", "r05", "r04"), state=state, catalog=small)
    assert valid.bomb == ["r05"]
    assert [r["reason"] for r in rejections] == [
        "r06 is out of range: bombers reach 1 region from your territory",
        "r05 is already being bombed in these orders",
        "not enough production points: a bombing mission costs 15, you have 5 left "
        "after builds and recon"]


@pytest.mark.parametrize("have", [0, 1])
def test_bombing_needs_aviation_two(have):
    valid, rejections = check(bomb("r05"), state=levelled(have))
    assert valid.bomb == []
    assert rejections[0]["reason"] == (
        f"bombing needs aviation 2 (you have aviation {have})")
    assert rejections[0]["order"] == {"region": "r05"}


def test_a_stage_a_catalog_has_no_bombing():
    catalog = stage_a_catalog()
    state = make_state(levels={A: {fid: (3, 0) for fid in catalog.tech}})
    valid, rejections = check(bomb("r05"), state=state, catalog=catalog)
    assert valid.bomb == []
    assert rejections[0]["reason"] == "there is no bombing in this game"


def test_missions_a_turn_follow_the_level():
    valid, rejections = check(bomb("r04", "r05"), state=levelled(2))
    assert valid.bomb == ["r04"]
    assert rejections[0]["reason"] == "at most 1 bombing mission a turn; this one was not flown"
    valid, rejections = check(bomb("r04", "r05", "r06"), state=levelled(3))
    assert valid.bomb == ["r04", "r05"]
    assert rejections[0]["reason"] == "at most 2 bombing missions a turn; this one was not flown"


def test_range_counts_steps_from_any_owned_region():
    small = copy.deepcopy(CALM)
    small.rules["bomb_range"] = 1
    state = levelled(3)
    valid, rejections = check(bomb("r04", "r05", "r06"), state=state, catalog=small)
    assert valid.bomb == ["r04", "r05"]
    assert rejections[0]["reason"] == (
        "at most 2 bombing missions a turn; this one was not flown")
    valid, rejections = check(bomb("r06"), state=state, catalog=small)
    assert valid.bomb == []
    assert rejections[0]["reason"] == (
        "r06 is out of range: bombers reach 1 region from your territory")
    small.rules["bomb_range"] = 2
    assert check(bomb("r06"), state=state, catalog=small)[0].bomb == ["r06"]


def test_a_repeat_is_rejected():
    valid, rejections = check(bomb("r05", "r05"), state=levelled(3))
    assert valid.bomb == ["r05"]
    assert rejections[0]["reason"] == "r05 is already being bombed in these orders"


def test_points_come_after_builds_and_recon():
    # 15 per mission, 12 for infantry? price comes from the catalog.
    cost = FULL.units["infantry"].cost
    recon = int(FULL.rule("recon_cost"))
    state = levelled(3, points=(2 * 15 + cost + recon - 1, 100))
    raw = {"builds": [{"unit_type": "infantry", "region": "r01", "count": 1}],
           "recon": [{"region": "r05"}], **bomb("r04", "r05")}
    valid, rejections = check(raw, state=state, settings=FOGTECH)
    assert valid.bomb == ["r04"]
    assert rejections[0]["reason"] == (
        "not enough production points: a bombing mission costs 15, you have 14 left "
        "after builds and recon")
    assert rejections[0]["order"] == {"region": "r05"}
    # Rejected items cost nothing: a later cheaper thing still fits.
    state = levelled(3, points=(14, 100))
    valid, rejections = check(bomb("r04"), state=state)
    assert valid.bomb == [] and "14 left" in rejections[0]["reason"]


def test_constructions_are_checked_against_the_points_bombing_left():
    fort = FULL.buildings["fort"].cost
    state = levelled(2, points=(15 + fort - 1, 100))
    raw = {**bomb("r05"), "construct": [{"building": "fort", "region": "r02"}]}
    valid, rejections = check(raw, state=state)
    assert valid.bomb == ["r05"] and valid.construct == []
    assert "not enough production points" in rejections[0]["reason"]
    state = levelled(2, points=(15 + fort, 100))
    valid, rejections = check(raw, state=state)
    assert valid.bomb == ["r05"] and valid.construct == [("fort", "r02")]
    assert rejections == []


def test_the_target_needs_no_building():
    state = levelled(2)
    assert state.buildings == {}
    assert check(bomb("r05"), state=state)[0].bomb == ["r05"]


@pytest.mark.parametrize("fog", [False, True])
def test_the_schema_places_bomb_after_recon_or_builds(fog):
    base = orders_schema(fog, True)
    schema = orders_schema(fog, True, FIELDS)
    keys = list(schema["properties"])
    anchor = "recon" if fog else "builds"
    assert keys.index("bomb") == keys.index(anchor) + 1
    assert keys.index("research") == keys.index("construct") + 1
    assert schema["required"] == keys
    prop = schema["properties"]["bomb"]
    assert prop["type"] == "array"
    assert prop["items"]["properties"] == {
        "region": {"type": "string", "description": prop["items"]["properties"]["region"]["description"]}}
    assert prop["items"]["required"] == ["region"]
    assert prop["items"]["additionalProperties"] is False
    assert "bomb" not in base["properties"]
    assert list(orders_schema(fog, True, ())["properties"]) == list(base["properties"])


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

def mission(*regions, **kwargs):
    return ValidOrders(bomb=list(regions), **kwargs)


def with_buildings(state, buildings):
    state.buildings = copy.deepcopy(buildings)
    return state


def test_a_mission_pays_and_hits_the_first_building_in_the_pinned_order():
    state = with_buildings(levelled(2, points=(50, 50)),
                           {"r05": {"fort": 2, "rail": 1, "factory": 3}})
    result = play(state, {A: mission("r05")})
    [event] = of_type(result.events, "bombing")
    assert event == {"type": "bombing", "nation": A, "target": B, "region": "r05",
                     "building": "factory", "level": 2, "units": [], "strength": 0.0}
    assert result.state.buildings["r05"] == {"fort": 2, "rail": 1, "factory": 2}
    # the input is untouched
    assert state.buildings["r05"]["factory"] == 3


def test_points_are_paid():
    state = levelled(2, points=(50, 50))
    result = play(state, {A: mission("r05")})
    with_none = play(levelled(2, points=(50, 50)), {A: ValidOrders()})
    paid = (with_none.state.nations[A].production_points
            - result.state.nations[A].production_points)
    assert paid == 15


def test_levels_run_out_in_order_and_empty_regions_are_removed():
    state = with_buildings(levelled(3, points=(100, 100)),
                           {"r05": {"fort": 1, "rail": 1}, "r06": {"fort": 1}})
    steps = []
    for _ in range(3):
        result = play(state, {A: mission("r05")})
        [event] = of_type(result.events, "bombing")
        steps.append((event["building"], event["level"]))
        state = result.state
    assert steps == [("rail", 0), ("fort", 0), (None, None)]
    assert "r05" not in state.buildings
    assert state.buildings == {"r06": {"fort": 1}}


def test_a_region_with_no_building_is_hit_for_nothing():
    result = play(levelled(2), {A: mission("r05")})
    [event] = of_type(result.events, "bombing")
    assert event["building"] is None and event["level"] is None
    assert event["units"] == [] and event["strength"] == 0.0


def test_a_construction_under_way_is_not_touched():
    state = with_buildings(levelled(2), {"r05": {"fort": 1}})
    state.construction_queue.append(
        ConstructionItem(nation=B, building="factory", region="r05", turns_left=3))
    result = play(state, {A: mission("r05")})
    assert [(c.building, c.region, c.turns_left) for c in result.state.construction_queue] \
        == [("factory", "r05", 2)]


def test_units_lose_strength_only_at_aviation_three_and_only_the_owners():
    units = quiet_units() + [
        U("u3", B, "infantry", "r05", strength=5), U("u4", B, "infantry", "r05", strength=0.5),
        U("u5", A, "infantry", "r05", strength=4)]
    # aviation 2: no unit damage
    result = play(levelled(2, units=units), {A: mission("r05")})
    [event] = of_type(result.events, "bombing")
    assert event["units"] == [] and event["strength"] == 0.0
    # aviation 3
    result = play(levelled(3, units=units), {A: mission("r05")})
    [event] = of_type(result.events, "bombing")
    assert event["units"] == ["u3", "u4"] and event["strength"] == 1.5
    [destroyed] = of_type(result.events, "unit_destroyed")
    assert destroyed == {"type": "unit_destroyed", "unit": "u4", "nation": B,
                         "unit_type": "infantry", "region": "r05", "cause": "bombing"}
    types = [e["type"] for e in result.events]
    assert types.index("unit_destroyed") == types.index("bombing") + 1


def test_units_lose_exactly_one_strength_and_the_event_counts_it():
    units = quiet_units() + [
        U("u3", B, "infantry", "r05", strength=5), U("u4", B, "infantry", "r05", strength=0.4),
        U("u5", A, "infantry", "r05", strength=4)]
    state = levelled(3, units=units)
    result = play(state, {A: mission("r05")})
    [event] = of_type(result.events, "bombing")
    assert event["units"] == ["u3", "u4"]
    assert event["strength"] == 1.4
    # u3 is 4.0 after bombing; combat or recovery may then change it
    assert "u4" not in result.state.units


def test_a_destroyed_unit_does_not_break_the_other_nations_orders():
    units = quiet_units() + [U("u3", B, "infantry", "r05", strength=0.5)]
    state = levelled(3, units=units)
    orders = {A: mission("r05"),
              B: ValidOrders(unit_orders={"u3": UnitOrder("move", "r04"),
                                          "u2": UnitOrder("hold")})}
    result = play(state, orders)
    [order_set] = of_type(result.events, "order_set")
    assert order_set["nation"] == B and order_set["units"] == ["u2"]
    assert "u3" not in result.state.units


def test_event_order_in_step_one():
    state = levelled(3, points=(200, 200), units=quiet_units() + [
        U("u3", B, "infantry", "r05", strength=0.5)])
    orders = {A: ValidOrders(
        unit_orders={"u1": UnitOrder("hold")}, builds=[("infantry", "r01")],
        recon=["r05"], bomb=["r05"], construct=[("fort", "r02")], research={"armor": 5})}
    result = play(state, orders, settings=FOGTECH)
    kinds = [e["type"] for e in result.events]
    first = kinds[:kinds.index("income")]
    assert first[:8] == ["order_set", "research_set", "build_started", "recon", "bombing",
                         "unit_destroyed", "construction_started", "research"]


def test_the_recon_event_carries_the_radius_only_with_aviation_in_the_catalog():
    orders = {A: ValidOrders(recon=["r05"])}
    [event] = of_type(play(levelled(0), orders, settings=FOGTECH).events, "recon")
    assert event["radius"] == 1
    [event] = of_type(play(levelled(1), orders, settings=FOGTECH).events, "recon")
    assert event["radius"] == 2
    [event] = of_type(play(levelled(3), orders, settings=FOGTECH).events, "recon")
    assert event == {"type": "recon", "nation": A, "region": "r05", "cost": 8, "radius": 2}
    # a stage A run (catalog without aviation) and a tech-off run have no radius
    old = stage_a_catalog()
    [event] = of_type(play(make_state(), orders, catalog=old, settings=FOGTECH).events, "recon")
    assert "radius" not in event
    off = Settings(seed=7, economy=True, fog=True)
    [event] = of_type(play(make_state(tech=False), orders, settings=off).events, "recon")
    assert "radius" not in event


def test_the_radius_comes_from_the_input_levels():
    # A level won this turn does not widen this turn's recon.
    state = levelled(0, points=(100, 100))
    state.nations[A].tech["aviation"] = TechState(0, 2000)
    state.nations[A].research = {}
    [event] = of_type(play(state, {A: ValidOrders(recon=["r05"])},
                           settings=FOGTECH).events, "recon")
    assert event["radius"] == 1


def test_a_missed_deadline_flies_nothing():
    result = play(levelled(3), {A: None})
    assert of_type(result.events, "bombing") == []


def test_both_nations_may_bomb_in_one_turn():
    state = with_buildings(levelled(2, 2), {"r05": {"fort": 1}, "r02": {"rail": 2}})
    result = play(state, {A: mission("r05"), B: mission("r02")})
    events = of_type(result.events, "bombing")
    assert [(e["nation"], e["region"], e["building"]) for e in events] == [
        (A, "r05", "fort"), (B, "r02", "rail")]
    assert result.state.buildings == {"r02": {"rail": 1}}


def test_the_engine_refuses_what_validation_would_refuse():
    cases = [
        (levelled(2), {A: mission("r01")}),                   # own region
        (levelled(2), {A: mission("r99")}),                   # unknown region
        (levelled(1), {A: mission("r05")}),                   # no aviation 2
        (levelled(2), {A: mission("r04", "r05")}),            # too many
        (levelled(3), {A: mission("r05", "r05")}),            # repeat
        (levelled(2, points=(14, 14)), {A: mission("r05")}),  # unpaid
    ]
    for state, orders in cases:
        with pytest.raises(ValueError):
            play(state, orders)
    small = copy.deepcopy(CALM)
    small.rules["bomb_range"] = 1
    with pytest.raises(ValueError):
        play(levelled(2), {A: mission("r06")}, catalog=small)
    with pytest.raises(ValueError):                           # tech off
        play(make_state(tech=False), {A: mission("r05")}, settings=NOTECH)


def test_bombing_is_deterministic():
    def run():
        state = with_buildings(levelled(3, 3, units=quiet_units() + [
            U("u3", B, "infantry", "r05"), U("u4", A, "infantry", "r02")]),
            {"r05": {"factory": 2}, "r02": {"fort": 1}})
        return play(state, {A: mission("r05", "r04"), B: mission("r02")})
    first, second = run(), run()
    assert first.events == second.events
    assert snapshot(first.state) == snapshot(second.state)


def test_the_turn_file_state_reads_back():
    from frontlines.model import GameState
    state = with_buildings(levelled(2), {"r05": {"factory": 2}})
    result = play(state, {A: mission("r05")})
    again = GameState.from_dict(json.loads(json.dumps(result.state.to_dict())))
    assert again.buildings == {"r05": {"factory": 1}}


# ---------------------------------------------------------------------------
# Validation and the engine agree
# ---------------------------------------------------------------------------

def test_fuzz_what_validation_accepts_the_engine_resolves():
    rng = random.Random(1234)
    regions = sorted(MAP.regions) + ["r99", None, 5]
    units = quiet_units() + [
        U("u3", B, "infantry", "r05", strength=0.5), U("u4", B, "tank", "r05"),
        U("u5", A, "infantry", "r02", strength=0.3), U("u6", A, "infantry", "r04")]
    small = copy.deepcopy(CALM)
    for _ in range(300):
        small.rules["bomb_range"] = rng.choice([0, 1, 2, 3])
        state = levelled(rng.randint(0, 3), rng.randint(0, 3),
                         points=(rng.choice([0, 14, 15, 30, 45, 80]),
                                 rng.choice([0, 15, 40, 100])),
                         units=units)
        state.buildings = {rid: {kind: rng.randint(1, 2)
                                 for kind in rng.sample(["factory", "rail", "fort"],
                                                        rng.randint(0, 3))}
                           for rid in rng.sample(sorted(MAP.regions), 3)}
        state.buildings = {rid: b for rid, b in state.buildings.items() if b}
        orders = {}
        for nation in (A, B):
            raw = {"bomb": [{"region": rng.choice(regions)}
                            for _ in range(rng.randint(0, 4))],
                   "builds": [{"unit_type": "infantry", "region": "r01" if nation == A else "r06",
                               "count": rng.randint(0, 2)}],
                   "recon": [{"region": "r05"}] if rng.random() < 0.5 else [],
                   "construct": [{"building": "fort",
                                  "region": "r02" if nation == A else "r05"}]
                   if rng.random() < 0.5 else [],
                   "unit_orders": [{"unit_ids": ["u1", "u2", "u3", "u5", "u6"],
                                    "action": "hold", "target": None}]}
            valid, _ = validate_orders(state, MAP, small, FOGTECH, nation, raw)
            orders[nation] = valid
        result = resolve_turn(state, MAP, small, FOGTECH, orders)
        for nation in (A, B):
            assert len(of_type([e for e in result.events if e.get("nation") == nation],
                               "bombing")) == len(orders[nation].bomb)
