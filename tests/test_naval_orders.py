"""Naval orders (docs/contracts.md 15.5): fleet orders, landings and the one
matching of units to transports, ships in ``builds``, the port in
``construct``, and the schema. The coast is in ``naval_world.py``."""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

from frontlines.model import BuildItem, UnitOrder
from frontlines.naval import CAPITAL_REASON, plan_landing
from frontlines.orders import NO_NAVY_REASON, orders_schema, validate_orders

from naval_world import (
    A, B, FOGNAVY, FULL, MAP, NAVY, NAVYTECH, S, SUPPLY, U, coast_map, world,
)

FIELDS = tuple(sorted(FULL.tech))


def check(raw, state, settings=NAVY, nation=A, game_map=MAP):
    before = state.to_dict()
    valid, rejections = validate_orders(state, game_map, FULL, settings, nation, raw)
    assert state.to_dict() == before
    return valid, rejections


def reasons(rejections) -> list[str]:
    return [rejection["reason"] for rejection in rejections]


def land(units, target) -> dict:
    return {"unit_ids": list(units), "action": "land", "target": target}


def sail(ships, target=None) -> dict:
    return {"ship_ids": list(ships), "action": "hold" if target is None else "move",
            "target": target}


# ---------------------------------------------------------------------------
# fleet
# ---------------------------------------------------------------------------

def fleet_state():
    return world(ships=[S("n1", A, "destroyer", "s01"), S("n2", A, "transport", "s02"),
                        S("n10", A, "destroyer", "s01"), S("n3", B, "destroyer", "s04")])


def test_fleet_orders_are_read_like_unit_orders():
    valid, rejected = check({"fleet": [
        sail(["n10", "n1", "n1"], "s05"), sail(["n2"]),
        {"ship_ids": ["n10"], "action": " Move ", "target": "s01"},      # already there
    ]}, fleet_state())
    assert rejected == []
    assert list(valid.fleet.items()) == [
        ("n1", UnitOrder("move", "s05")), ("n2", UnitOrder("hold")), ("n10", UnitOrder("hold"))]
    assert check({}, fleet_state())[0].fleet == {}
    assert check({"fleet": None}, fleet_state()) == check({}, fleet_state())


@pytest.mark.parametrize("item, reason", [
    ("n1", "each fleet order must be an object with ship_ids, action and target, got a string"),
    ({"ship_ids": "n1", "action": "hold"}, "ship_ids must be a list of ship ids"),
    ({"ship_ids": ["n1"], "action": "land", "target": "s02"},
     'a fleet action must be "move" or "hold", got land'),
    ({"ship_ids": ["n1"], "action": "move"}, "a fleet move needs a target sea zone id"),
    ({"ship_ids": ["n1"], "action": "move", "target": "r01"}, "r01 is not a sea zone on the map"),
    ({"ship_ids": [7], "action": "hold"}, 'ship ids must be strings such as "n3", got a number'),
    ({"ship_ids": ["n9"], "action": "hold"}, "n9 is not one of your ships"),
    ({"ship_ids": ["u1"], "action": "hold"}, "u1 is not one of your ships"),
    ({"ship_ids": ["n3"], "action": "hold"}, "n3 is an enemy ship, not one of yours"),
])
def test_a_bad_fleet_item_is_rejected_alone(item, reason):
    valid, rejected = check({"fleet": [item, sail(["n2"], "s03")]}, fleet_state())
    assert list(valid.fleet) == ["n2"]
    assert len(rejected) == 1 and rejected[0]["reason"].startswith(reason)


def test_under_fog_an_enemy_ship_reads_like_no_ship():
    _, rejected = check({"fleet": [sail(["n3", "n99"])]}, fleet_state(), FOGNAVY)
    assert reasons(rejected) == ["n3 is not one of your ships", "n99 is not one of your ships"]


def test_a_fleet_section_that_is_not_a_list_is_rejected_whole():
    _, rejected = check({"fleet": {"n1": "s02"}}, fleet_state())
    assert rejected == [{"order": {"fleet": {"n1": "s02"}}, "reason":
                         "fleet must be a list, got an object; the whole section was ignored"}]


def test_without_navy_fleet_is_rejected_whole_and_land_item_by_item():
    state = world(units=[U("u3", A, "infantry", "r02")])
    state.ships, state.buildings = None, {}
    valid, rejected = check({"fleet": [], "unit_orders": [
        land(["u3"], "r03"), {"unit_ids": ["u1"], "action": "move", "target": "r02"}]},
        state, SUPPLY)
    assert valid.fleet == valid.landings == {} and list(valid.unit_orders) == ["u1"]
    assert rejected == [
        {"order": {"fleet": []},
         "reason": f"{NO_NAVY_REASON}; the whole fleet section was ignored"},
        {"order": land(["u3"], "r03"), "reason": 'action must be "move" or "hold", got land'}]


# ---------------------------------------------------------------------------
# Landings: what is refused
# ---------------------------------------------------------------------------

def port_state(*ships, units=3, **kwargs):
    """Ardenian infantry u3, u4, ... in the port of r02 (zones s01 and s02)."""
    ships = ships or (S("n1", A, "transport", "s02"),)
    return world(units=[U(f"u{3 + i}", A, "infantry", "r02") for i in range(units)],
                 ships=ships, **kwargs)


def test_a_landing_is_matched_and_leaves_no_standing_order():
    valid, rejected = check({"unit_orders": [land(["u3"], "r07")]}, port_state())
    assert rejected == []
    assert valid.landings == {"u3": ("r07", "n1", "s04")} and valid.unit_orders == {}


@pytest.mark.parametrize("target, reason", [
    (None, "a land order needs a target region id"),
    ("s04", "s04 is not a region on the map"),
    (["r07"], "a list is not a region on the map"),
    ("r09", "r09 is not on the coast of a sea zone"),
    ("r06", CAPITAL_REASON),
])
def test_a_bad_target_rejects_the_item_once(target, reason):
    order = land(["u3", "u4"], target)
    valid, rejected = check({"unit_orders": [order]}, port_state())
    assert valid.landings == {}
    assert rejected == [{"order": order, "reason": reason}]


def test_the_capital_rule_is_about_owning_it():
    # An own capital may be ferried to; a lost one must be retaken by land.
    ship = S("n1", A, "transport", "s01")
    assert check({"unit_orders": [land(["u3"], "r01")]},
                 port_state(ship))[0].landings == {"u3": ("r01", "n1", "s01")}
    state = port_state(ship, owners={"r01": B})
    del state.units["u1"]
    assert reasons(check({"unit_orders": [land(["u3"], "r01")]}, state)[1]) == [CAPITAL_REASON]


def test_the_unit_must_stand_at_a_port_of_its_own():
    units = [U("u3", A, "infantry", "r02"), U("u4", A, "infantry", "r03")]
    state = world(units=units, ships=[S("n1", A, "transport", "s02")])
    valid, rejected = check({"unit_orders": [land(["u3"], "r02"), land(["u4"], "r04")]}, state)
    assert valid.landings == {}
    assert rejected == [
        {"order": land(["u3"], "r02"), "reason": "u3 is already in r02"},
        {"order": land(["u4"], "r04"), "reason": "u4 is in r03, where you have no port; "
                                                 "units embark only at a port of yours"}]


@pytest.mark.parametrize("ships, reason", [
    ([], "no transport of yours is beside the port in r02 (it must be in s01 or s02)"),
    ([S("n1", A, "transport", "s03")],
     "no transport of yours is beside the port in r02 (it must be in s01 or s02)"),
    ([S("n1", B, "transport", "s02"), S("n2", A, "destroyer", "s02")],
     "no transport of yours is beside the port in r02 (it must be in s01 or s02)"),
    ([S("n1", A, "transport", "s01")],
     "no transport with a free place beside r02 can reach the coast of r07 (s04) this turn"),
])
def test_no_transport_fits(ships, reason):
    state = world(units=[U("u3", A, "infantry", "r02")], ships=ships)
    valid, rejected = check({"unit_orders": [land(["u3"], "r07")]}, state)
    assert valid.landings == {}
    assert rejected == [{"order": land(["u3"], "r07"), "reason": reason}]


def test_a_full_transport_refuses_the_next_unit_by_id():
    valid, rejected = check({"unit_orders": [land(["u5", "u3", "u4"], "r04")]}, port_state())
    assert valid.landings == {"u3": ("r04", "n1", "s03"), "u4": ("r04", "n1", "s03")}
    assert rejected == [{"order": land(["u5"], "r04"),
                         "reason": "no place left on your transports beside r02"}]


def test_enemy_units_cannot_be_landed():
    state = port_state()
    _, rejected = check({"unit_orders": [land(["u2", "u99"], "r04")]}, state, FOGNAVY)
    assert reasons(rejected) == ["u2 is not one of your units", "u99 is not one of your units"]


# ---------------------------------------------------------------------------
# Landings and other orders for the same unit
# ---------------------------------------------------------------------------

def test_the_later_order_replaces_the_earlier_one():
    move = {"unit_ids": ["u3"], "action": "move", "target": "r03"}
    valid, rejected = check({"unit_orders": [move, land(["u3"], "r04")]}, port_state())
    assert (list(valid.landings), valid.unit_orders, rejected) == (["u3"], {}, [])
    valid, rejected = check({"unit_orders": [land(["u3"], "r04"), move]}, port_state())
    assert (valid.landings, rejected) == ({}, [])
    assert valid.unit_orders == {"u3": UnitOrder("move", "r03")}
    valid, _ = check({"unit_orders": [land(["u3"], "r04"), land(["u3"], "r07")]}, port_state())
    assert valid.landings == {"u3": ("r07", "n1", "s04")}


def test_a_replaced_landing_takes_no_place():
    hold = {"unit_ids": ["u3"], "action": "hold", "target": None}
    valid, rejected = check(
        {"unit_orders": [land(["u3", "u4", "u5"], "r04"), hold]}, port_state())
    assert sorted(valid.landings) == ["u4", "u5"] and rejected == []


def test_a_refused_landing_leaves_the_earlier_order():
    move = {"unit_ids": ["u3"], "action": "move", "target": "r03"}
    for target in ("r06", "r08"):               # refused as an item, and by the matching
        valid, rejected = check({"unit_orders": [move, land(["u3"], target)]}, port_state())
        assert valid.unit_orders == {"u3": UnitOrder("move", "r03")}
        assert valid.landings == {} and len(rejected) == 1


# ---------------------------------------------------------------------------
# The matching
# ---------------------------------------------------------------------------

def plan(state, wanted, game_map=MAP, nation=A):
    planned, refused = plan_landing(state, game_map, FULL, nation, wanted)
    assert not set(planned) & set(refused) and set(planned) | set(refused) == set(wanted)
    # The engine's check: the accepted units alone give the same plan.
    assert plan_landing(state, game_map, FULL, nation,
                        {uid: entry[0] for uid, entry in planned.items()}) == (planned, {})
    return planned, refused


def test_a_transport_with_passengers_is_filled_first():
    state = port_state(S("n1", A, "transport", "s02"), S("n2", A, "transport", "s02"), units=4)
    planned, _ = plan(state, {"u3": "r04", "u4": "r07", "u5": "r04", "u6": "r05"})
    # u4 cannot use n1 (it sails to s03), so it takes n2; u5 fills n1; u6 lands
    # on another coast of n2's zone.
    assert planned == {"u3": ("r04", "n1", "s03"), "u4": ("r07", "n2", "s04"),
                       "u5": ("r04", "n1", "s03"), "u6": ("r05", "n2", "s04")}


def test_passengers_come_before_the_ship_id():
    # u3 cannot use n1 (too far from s04), so n2 sails first; u4 could use
    # either, and n2 has a passenger.
    state = port_state(S("n1", A, "transport", "s01"), S("n2", A, "transport", "s02"))
    coasts = {"s01": ["r01", "r02"], "s02": ["r02", "r03"], "s03": ["r04", "r08"],
              "s04": ["r05", "r07", "r08"], "s05": ["r06"]}
    planned, _ = plan(state, {"u3": "r07", "u4": "r08"}, coast_map(coasts=coasts))
    assert planned == {"u3": ("r07", "n2", "s04"), "u4": ("r08", "n2", "s04")}


def test_units_go_by_number_and_ships_by_number():
    state = world(units=[U("u9", A, "infantry", "r02"), U("u10", A, "infantry", "r02"),
                         U("u11", A, "infantry", "r02")],
                  ships=[S("n9", A, "transport", "s02"), S("n10", A, "transport", "s02")])
    planned, _ = plan(state, {"u11": "r04", "u10": "r04", "u9": "r04"})
    assert list(planned.items()) == [("u9", ("r04", "n9", "s03")), ("u10", ("r04", "n9", "s03")),
                                     ("u11", ("r04", "n10", "s03"))]


def test_the_landing_zone_is_the_nearest_then_the_first():
    coasts = {"s01": ["r01", "r08"], "s02": ["r02"], "s03": ["r04", "r08"], "s04": ["r05"],
              "s05": ["r06", "r07", "r08"]}
    planned, _ = plan(port_state(), {"u3": "r08"}, coast_map(coasts=coasts))
    assert planned["u3"] == ("r08", "n1", "s01")                 # s01 and s03 are 1 step away
    planned, _ = plan(port_state(S("n1", A, "transport", "s02")), {"u3": "r03"})
    assert planned["u3"] == ("r03", "n1", "s02")                 # no step at all


def test_speed_is_the_reach():
    # s02 to s04 is two steps, and a transport's speed is 2.
    assert plan(port_state(), {"u3": "r05"})[0]["u3"] == ("r05", "n1", "s04")
    assert plan(port_state(), {"u3": "r08"})[1]["u3"].endswith("(s05) this turn")


# ---------------------------------------------------------------------------
# Builds and constructions
# ---------------------------------------------------------------------------

def build(unit_type, region, count=1) -> dict:
    return {"unit_type": unit_type, "region": region, "count": count}


def test_ships_are_built_at_an_own_port_which_need_not_be_a_city():
    state = world(ports=("r03", "r05"))
    valid, rejected = check({"builds": [
        build("destroyer", "r03", 2), build("transport", "r02"), build("destroyer", "r05"),
        build("destroyer", "r99"), build("infantry", "r03"), build("submarine", "r03")]}, state)
    assert valid.builds == [("destroyer", "r03")] * 2
    assert reasons(rejected) == [
        "r02 has no port; ships can only be built at a port you own",
        "r05 is not a region you own",                # nothing about its port
        "r99 is not a region on the map",
        "r03 is not a city; units can only be built in cities you own",
        "submarine is not a unit type; the types are artillery, cavalry, infantry, tank; "
        "the ships are battleship, destroyer, transport"]


def test_ships_and_units_share_the_points_and_the_men():
    state = world(points=(75, 0), men=(24, 0))
    valid, rejected = check({"builds": [build("battleship", "r02"), build("infantry", "r02"),
                                        build("transport", "r02")]}, state)
    # 75 points: battleship 60, infantry 10, then 5 are left of a transport's 15.
    assert valid.builds == [("battleship", "r02"), ("infantry", "r02")]
    assert reasons(rejected) == [
        "not enough production points: transport costs 15, you have 5 left"]
    state = world(points=(200, 0), men=(13, 0))
    valid, rejected = check({"builds": [build("destroyer", "r02", 4)]}, state)
    assert len(valid.builds) == 3
    assert reasons(rejected) == ["not enough men: destroyer needs 4, you have 1 left"]


def test_ships_cost_oil_and_steel_when_they_are_in_play():
    game_map = coast_map()
    game_map.regions["r01"].resources.update(oil=1, steel=1)
    state = world(points=(500, 500))
    for nation in state.nations.values():
        nation.oil, nation.steel = 2, 7
    valid, rejected = check({"builds": [build("destroyer", "r02", 3)],
                             "construct": [{"building": "port", "region": "r03"}] * 2},
                            state, game_map=game_map)
    assert len(valid.builds) == 2 and valid.construct == [("port", "r03")]
    assert reasons(rejected) == [
        "not enough oil (needs 1, has 0)",
        "r03 already has a construction in these orders; one construction per region at a time"]
    # 7 steel: 4 for the destroyers, 2 for the port, 1 left.
    _, rejected = check({"builds": [build("destroyer", "r02", 2)], "construct": [
        {"building": "port", "region": "r03"}, {"building": "factory", "region": "r09"}]},
        state, game_map=game_map)
    assert reasons(rejected) == ["not enough steel (needs 2, has 1)"]


@pytest.mark.parametrize("points, recon, bomb, construct", [
    (93, 1, 1, 1), (92, 1, 1, 0), (62, 1, 0, 0), (47, 0, 0, 0)])
def test_recon_bombing_and_constructions_are_paid_after_ships(points, recon, bomb, construct):
    # Two destroyers 40, recon 8, a bomb 15 and a port 30: 93 together.
    raw = {"builds": [build("destroyer", "r02", 2)], "recon": [{"region": "r05"}],
           "bomb": [{"region": "r05"}], "construct": [{"building": "port", "region": "r03"}]}
    valid, rejected = check(raw, world(points=(points, 0), levels={A: {"aviation": 2}}),
                            replace(NAVYTECH, fog=True))
    assert len(valid.builds) == 2
    assert (len(valid.recon), len(valid.bomb), len(valid.construct)) == (recon, bomb, construct)
    assert len(rejected) == 3 - recon - bomb - construct


def test_nothing_is_built_in_a_pocket_unless_the_sea_joins_it():
    # r05 is Ardenia's, with a port, far from home by land.
    state = world(owners={"r05": A}, ports=("r02", "r05"))
    raw = {"builds": [build("destroyer", "r05")],
           "construct": [{"building": "fort", "region": "r05"}]}
    assert len(check(raw, state)[0].builds) == 1 and check(raw, state)[1] == []
    state.new_ship(B, "destroyer", "s04", FULL)
    valid, rejected = check(raw, state)
    assert valid.builds == valid.construct == []
    assert reasons(rejected) == [
        "r05 is cut off from your capital; nothing can be built there"] * 2


def test_a_port_needs_a_coast():
    valid, rejected = check({"construct": [
        {"building": "port", "region": "r09"}, {"building": "port", "region": "r03"},
        {"building": "port", "region": "r02"}, {"building": "port", "region": "r04"},
        {"building": "fort", "region": "r09"}]}, world())
    assert valid.construct == [("port", "r03"), ("fort", "r09")]
    assert reasons(rejected) == [
        "r09 is not on the coast", "the port in r02 is already at level 1, the highest",
        "r04 is not a region you own"]


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("fields", [(), FIELDS])
def test_the_navy_schema(fog, fields):
    plain = orders_schema(fog, True, fields)
    before = copy.deepcopy(plain)
    schema = orders_schema(fog, True, fields, navy=True)
    assert orders_schema(fog, True, fields) == before          # nothing shared was changed
    assert orders_schema(fog, True, fields, navy=False) == before
    keys = list(schema["properties"])
    assert keys[:2] == ["unit_orders", "fleet"]
    assert [key for key in keys if key != "fleet"] == list(plain["properties"])
    assert schema["required"] == keys
    unit = schema["properties"]["unit_orders"]["items"]["properties"]
    assert unit["action"]["enum"] == ["move", "hold", "land"]
    fleet = schema["properties"]["fleet"]["items"]
    assert fleet["properties"]["action"]["enum"] == ["move", "hold"]
    assert fleet["required"] == ["ship_ids", "action", "target"]
    assert fleet["additionalProperties"] is False


def test_navy_without_the_economy_changes_no_schema():
    for fog in (False, True):
        assert orders_schema(fog, False, (), navy=True) is orders_schema(fog)


def test_a_blocked_city_still_builds_ships():
    """Contracts 21: r02 is full and an infantry waits there. Ships need no
    room in the region, and a ship that waits blocks nothing."""
    room = MAP.regions["r02"].capacity
    state = world(units=[U(f"u{n}", A, "infantry", "r02") for n in range(11, room + 11)],
                  points=(100, 0), men=(60, 0))
    state.build_queue = [BuildItem(A, "infantry", "r02", 0)]
    valid, rejected = check({"builds": [build("infantry", "r02"),
                                        build("destroyer", "r02")]}, state)
    assert valid.builds == [("destroyer", "r02")]
    assert reasons(rejected) == [f"r02 holds {room} units: {room} stay there and 1 finished "
                                 "unit already waits for room; move more units out first"]
    state.build_queue = [BuildItem(A, "destroyer", "r02", 0)]
    valid, rejected = check({"builds": [build("infantry", "r02")]}, state)
    assert rejected == [] and valid.builds == [("infantry", "r02")]
