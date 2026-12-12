"""Naval stage B in the catalog, the orders and the engine (docs/contracts.md
16.2 to 16.7): islands in supply and movement, port income and blockade,
shore bombardment, naval technology, and a stage A run playing as before.

The coast is ``naval_world.py``'s; ``ISLE_MAP`` adds the island r10
(Ardenia's) on s03, beside r04. With ``CALM`` there is no luck in battle.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines import mapgen
from frontlines.engine.combat import _power, resolve_battle
from frontlines.engine.movement import find_path
from frontlines.engine.resolve import resolve_turn
from frontlines.leaders.base import make_leader
from frontlines.model import (
    NAVAL_RULE_DEFAULTS,
    BuildItem,
    Catalog,
    ConstructionItem,
    Settings,
    TechState,
    load_default_catalog,
)
from frontlines.naval import blockaded, blockaded_ports, bombard_ready, plan_landing
from frontlines.orders import ValidOrders, orders_schema, validate_orders
from frontlines.runner import create_run, run_game
from frontlines.supply import cut_off
from frontlines.tech import landing_mult, region_distance, ship_requirement_unmet, ship_speed

from naval_world import (
    A, B, CALM, COASTS, FULL, MAP, NAVY, NAVYTECH, ROWS, S, U, calm_catalog, coast_map,
    kinds, world,
)

PHASE5 = (Path(__file__).resolve().parent / "fixtures" / "catalog_phase5.json").read_text(
    encoding="utf-8")

ISLE_MAP = coast_map(rows={**ROWS, "r10": (A, "plains", 3, 1, False)},
                     coasts={**COASTS, "s03": ["r04", "r10"]})


def stage_a_dict(catalog: Catalog | None = None) -> dict:
    """The catalog with everything stage B added taken out: what a run begun
    in stage A has in its catalog.json."""
    data = (catalog or load_default_catalog()).to_dict()
    for building in data.get("buildings", {}).values():
        building.pop("income", None)
    data["ships"] = {sid: ship for sid, ship in data.get("ships", {}).items()
                     if "requires" not in ship}
    for ship in data["ships"].values():
        ship.pop("bombard", None)
    fields = data.get("tech", {}).get("fields", {})
    fields.pop("naval", None)
    for record in fields.values():
        for level in record["levels"]:
            level.pop("ship_speed_bonus", None)
            level.pop("landing_attack_bonus", None)
    data["rules"].pop("bombard_max_ships", None)
    return data


STAGE_A = Catalog.from_dict(stage_a_dict())
CALM_A = Catalog.from_dict(stage_a_dict(CALM))


def levels(naval_a=0, naval_b=0, **more) -> dict:
    return {A: {"naval": naval_a, **more.get("a", {})}, B: {"naval": naval_b}}


def sail(ships, target) -> dict:
    return {"ship_ids": list(ships), "action": "move", "target": target}


def land(units, target) -> dict:
    return {"unit_ids": list(units), "action": "land", "target": target}


def play(state, a=None, b=None, catalog=CALM, settings=NAVY, game_map=MAP):
    """Validate both nations' raw orders with no rejection allowed (None: no
    orders), then resolve the turn."""
    orders = {}
    for nation_id, raw in ((A, a), (B, b)):
        if raw is None:
            orders[nation_id] = None
            continue
        orders[nation_id], rejected = validate_orders(
            state, game_map, catalog, settings, nation_id, raw)
        assert rejected == []
    before = state.to_dict()
    result = resolve_turn(state, game_map, catalog, settings, orders)
    assert state.to_dict() == before
    return result


def income_of(events, nation_id) -> dict:
    (event,) = [e for e in kinds(events, "income") if e["nation"] == nation_id]
    return event


# ---------------------------------------------------------------------------
# Catalog (16.3)
# ---------------------------------------------------------------------------

def test_the_shipped_stage_b_data():
    assert FULL.buildings["port"].income == 3
    assert all(FULL.buildings[b].income == 0 for b in FULL.buildings if b != "port")
    assert FULL.ships["battleship"].bombard == 6.0
    assert all(FULL.ships[s].bombard == 0 for s in FULL.ships if s != "battleship")
    cruiser = FULL.ships["cruiser"]
    assert (cruiser.name, cruiser.cost, cruiser.manpower, cruiser.oil, cruiser.steel,
            cruiser.build_turns, cruiser.attack, cruiser.max_strength, cruiser.speed,
            cruiser.carries, cruiser.starting, cruiser.requires, cruiser.bombard) == (
        "Cruiser", 35, 6, 2, 4, 3, 9, 16, 2, 0, 0, {"naval": 1}, 0.0)
    assert all(FULL.ships[s].requires is None for s in FULL.ships if s != "cruiser")
    naval = FULL.tech["naval"]
    assert naval.name == "Naval"
    assert [(lv.year, lv.cost, lv.ship_speed_bonus, lv.landing_attack_bonus)
            for lv in naval.levels] == [(1925, 300, 0, 0.0), (1933, 600, 1, 0.0),
                                        (1940, 1000, 0, 0.25)]
    assert NAVAL_RULE_DEFAULTS["bombard_max_ships"] == 2
    assert FULL.rule("bombard_max_ships") == 2
    assert STAGE_A.rule("bombard_max_ships") == 2               # the default


def test_the_new_keys_are_written_only_when_set():
    data = FULL.to_dict()
    assert data["buildings"]["port"]["income"] == 3
    assert "income" not in data["buildings"]["factory"]
    assert data["ships"]["battleship"]["bombard"] == 6.0
    assert data["ships"]["cruiser"]["requires"] == {"naval": 1}
    for sid in ("destroyer", "transport"):
        assert "bombard" not in data["ships"][sid] and "requires" not in data["ships"][sid]
    assert "ship_speed_bonus" not in data["tech"]["fields"]["naval"]["levels"][0]
    assert data["tech"]["fields"]["naval"]["levels"][1]["ship_speed_bonus"] == 1
    assert data["tech"]["fields"]["naval"]["levels"][2]["landing_attack_bonus"] == 0.25
    assert "landing_attack_bonus" not in data["tech"]["fields"]["armor"]["levels"][1]
    assert Catalog.from_dict(data) == FULL
    data["ships"]["destroyer"]["requires"] = {}                 # the same as none
    assert Catalog.from_dict(data).ships["destroyer"].requires is None


BAD = {
    "income negative": lambda d: d["buildings"]["port"].update(income=-1),
    "income fractional": lambda d: d["buildings"]["port"].update(income=1.5),
    "bombard negative": lambda d: d["ships"]["battleship"].update(bombard=-1),
    "bombard a string": lambda d: d["ships"]["battleship"].update(bombard="6"),
    "requires unknown field": lambda d: d["ships"]["cruiser"].update(requires={"rockets": 1}),
    "requires level 0": lambda d: d["ships"]["cruiser"].update(requires={"naval": 0}),
    "requires too high": lambda d: d["ships"]["cruiser"].update(requires={"naval": 4}),
    "requires not an object": lambda d: d["ships"]["cruiser"].update(requires=["naval"]),
    "bombard_max_ships fractional": lambda d: d["rules"].update(bombard_max_ships=1.5),
    "bombard_max_ships negative": lambda d: d["rules"].update(bombard_max_ships=-1),
    "ship_speed_bonus fractional": lambda d: d["tech"]["fields"]["naval"]["levels"][1].update(
        ship_speed_bonus=0.5),
    "landing_attack_bonus negative": lambda d: d["tech"]["fields"]["naval"]["levels"][2].update(
        landing_attack_bonus=-0.1),
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_a_bad_stage_b_catalog_is_refused(name):
    data = load_default_catalog().to_dict()
    BAD[name](data)
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


def test_for_settings_takes_the_naval_field_with_the_ships_and_the_cruiser_with_tech():
    tech_only = FULL.for_settings(replace(NAVYTECH, navy=False))
    assert json.dumps(tech_only.to_dict(), indent=1, sort_keys=True,
                      ensure_ascii=False) + "\n" == PHASE5
    assert "naval" not in tech_only.tech and "bombard_max_ships" not in tech_only.rules
    navy_only = FULL.for_settings(NAVY)
    assert sorted(navy_only.ships) == ["battleship", "destroyer", "transport"]
    assert navy_only.tech == {} and navy_only.rule("bombard_max_ships") == 2
    assert navy_only.buildings["port"].income == 3
    assert navy_only.ships["battleship"].bombard == 6.0
    assert "naval" not in json.dumps(navy_only.to_dict())
    # Phase 6 (17.1): the command rules go with command off, so nothing is
    # left to strip only with command on too.
    assert FULL.for_settings(replace(NAVYTECH, command=True, command_nations=(A,),
                                     adviser_nations=(A,), collapse=True,
                                     peace=True, designs=True)) is FULL
    for settings in (NAVY, replace(NAVYTECH, navy=False)):
        once = FULL.for_settings(settings)
        assert once.for_settings(settings) is once


@pytest.mark.parametrize("part", ["income", "field", "speed bonus"])
def test_any_stage_b_content_alone_counts_as_naval(part):
    data = json.loads(PHASE5)
    if part == "income":
        data["buildings"]["fort"]["income"] = 1
    elif part == "field":
        data["tech"]["fields"]["naval"] = {"name": "Naval", "levels": [{"year": 1925,
                                                                        "cost": 300}]}
    else:
        data["tech"]["fields"]["armor"]["levels"][0]["ship_speed_bonus"] = 1
    catalog = Catalog.from_dict(data)
    assert catalog.has_navy_content()
    stripped = catalog.for_settings(replace(NAVYTECH, navy=False))
    assert json.dumps(stripped.to_dict(), indent=1, sort_keys=True,
                      ensure_ascii=False) + "\n" == PHASE5


def test_a_stage_a_catalog_has_none_of_it():
    # Phase 6 (17.1): with command on, so its rules stay too.
    assert STAGE_A.for_settings(
        replace(NAVYTECH, command=True, command_nations=(A,),
                adviser_nations=(A,), collapse=True, peace=True,
                designs=True)) is STAGE_A
    assert "cruiser" not in STAGE_A.ships and "naval" not in STAGE_A.tech
    assert STAGE_A.buildings["port"].income == 0 and STAGE_A.ships["battleship"].bombard == 0


# ---------------------------------------------------------------------------
# tech.py (16.3)
# ---------------------------------------------------------------------------

def test_ship_speed_landing_mult_and_ship_requirements():
    def tech(level):
        return {"naval": TechState(level=level)}

    assert [ship_speed(FULL, tech(level), "destroyer") for level in range(4)] == [2, 2, 3, 3]
    assert ship_speed(FULL, None, "transport") == 2 and ship_speed(STAGE_A, tech(0), "destroyer") == 2
    assert [landing_mult(FULL, tech(level)) for level in range(4)] == [0.5, 0.5, 0.5, 0.75]
    assert landing_mult(FULL, None) == 0.5
    assert ship_requirement_unmet(FULL, tech(0), "cruiser") == ("naval", 1)
    assert ship_requirement_unmet(FULL, None, "cruiser") == ("naval", 1)
    assert ship_requirement_unmet(FULL, tech(1), "cruiser") is None
    assert ship_requirement_unmet(FULL, None, "destroyer") is None


# ---------------------------------------------------------------------------
# Orders (16.4)
# ---------------------------------------------------------------------------

def test_a_cruiser_needs_naval_1():
    raw = {"builds": [{"unit_type": "cruiser", "region": "r02", "count": 1}]}
    state = world(levels=levels())
    valid, rejected = validate_orders(state, MAP, FULL, NAVYTECH, A, raw)
    assert valid.builds == []
    assert [r["reason"] for r in rejected] == ["cruiser needs naval 1 (you have naval 0)"]
    with pytest.raises(ValueError, match="naval"):
        resolve_turn(state, MAP, FULL, NAVYTECH, {A: ValidOrders(builds=[("cruiser", "r02")])})
    able = world(levels=levels(naval_a=1))
    valid, rejected = validate_orders(able, MAP, FULL, NAVYTECH, A, raw)
    assert valid.builds == [("cruiser", "r02")] and rejected == []
    done = resolve_turn(able, MAP, FULL, NAVYTECH, {A: valid})
    assert kinds(done.events, "build_started")[0]["unit_type"] == "cruiser"
    # Without tech there is no cruiser at all.
    _, rejected = validate_orders(world(), MAP, FULL, NAVY, A, raw)
    assert rejected[0]["reason"].startswith("cruiser is not a unit type")


def test_naval_is_researched_like_any_field():
    fields = tuple(sorted(FULL.tech))
    schema = orders_schema(True, True, fields, True)
    assert "naval" in schema["properties"]["research"]["required"]
    state = world(levels=levels())
    valid, rejected = validate_orders(state, MAP, FULL, NAVYTECH, A, {"research": {"naval": 10}})
    assert valid.research == {"naval": 10} and rejected == []


# ---------------------------------------------------------------------------
# Islands (16.2)
# ---------------------------------------------------------------------------

def test_an_island_joins_supply_by_open_sea_without_port_or_transport():
    state = world(game_map=ISLE_MAP)
    assert cut_off(state, ISLE_MAP, A, FULL) == []
    # The same region, were it not an island, would need a port or a transport.
    assert ISLE_MAP.is_island("r10")


def test_an_island_is_cut_off_when_the_enemy_holds_its_way():
    beside = world(game_map=ISLE_MAP, ships=[S("n1", B, "destroyer", "s03")])
    assert cut_off(beside, ISLE_MAP, A, FULL) == ["r10"]
    between = world(game_map=ISLE_MAP, ships=[S("n1", B, "destroyer", "s02")])
    assert cut_off(between, ISLE_MAP, A, FULL) == ["r10"]
    # An Ardenian warship beside it contests the zone, which then is not closed.
    contested = world(game_map=ISLE_MAP, ships=[S("n1", B, "destroyer", "s03"),
                                               S("n2", A, "destroyer", "s03")])
    assert cut_off(contested, ISLE_MAP, A, FULL) == []


def test_a_blockaded_port_passes_no_supply():
    # Both of r02's zones held by Valmark: r02 is blockaded, so the open sea
    # starts nowhere and the island beyond (whose own zone is free) is cut off.
    state = world(game_map=ISLE_MAP, ports=("r02", "r05"),
                  ships=[S("n1", B, "destroyer", "s01"), S("n2", B, "destroyer", "s02")])
    assert blockaded(state, ISLE_MAP, FULL, "r02")
    assert cut_off(state, ISLE_MAP, A, FULL) == ["r10"]


def test_land_steps_never_reach_an_island():
    assert region_distance(ISLE_MAP, {"r01", "r02", "r03"}, "r10") is None
    assert region_distance(ISLE_MAP, {"r10"}, "r04") is None
    assert region_distance(ISLE_MAP, {"r10"}, "r10") == 0
    owners = {rid: region.owner for rid, region in ISLE_MAP.regions.items()}
    assert find_path(ISLE_MAP, owners, FULL, A, "r03", "r10") is None
    assert find_path(ISLE_MAP, owners, FULL, A, "r10", "r03") is None


def test_units_ordered_across_the_water_stay_put():
    state = world(game_map=ISLE_MAP, units=[U("u3", A, "infantry", "r03", move="r10"),
                                            U("u4", A, "infantry", "r10", move="r02")])
    done = resolve_turn(state, ISLE_MAP, CALM, NAVY, {})
    assert done.state.units["u3"].region == "r03" and done.state.units["u4"].region == "r10"


def test_a_beaten_island_garrison_has_nowhere_to_go():
    state = world(game_map=ISLE_MAP, ports=("r02", "r05"),
                  units=[U("u3", A, "infantry", "r10", strength=6),
                         U("u4", B, "tank", "r05"), U("u5", B, "tank", "r05")],
                  ships=[S("n1", B, "transport", "s04")])
    done = play(state, b={"unit_orders": [land(["u4", "u5"], "r10")]}, game_map=ISLE_MAP)
    (battle,) = kinds(done.events, "battle")
    assert battle["region"] == "r10" and battle["result"] == "attacker_won"
    assert "u3" not in battle["losses"][A]["destroyed"]           # it broke, alive
    assert {"type": "unit_destroyed", "unit": "u3", "nation": A, "unit_type": "infantry",
            "region": "r10", "cause": "no_retreat"} in done.events
    assert "u3" not in done.state.units and done.state.owners["r10"] == B
    # Valmark's new island is on s03, which nobody controls: in supply by sea.
    assert done.state.cut_off[B] == []


# ---------------------------------------------------------------------------
# Port income and blockade (16.5)
# ---------------------------------------------------------------------------

def test_blockaded_and_blockaded_ports():
    state = world(ships=[S("n1", A, "destroyer", "s04")])
    assert blockaded(state, MAP, FULL, "r05")
    assert not blockaded(state, MAP, FULL, "r02")
    assert not blockaded(state, MAP, FULL, "r07")                # no port
    assert blockaded_ports(state, MAP, FULL) == {A: [], B: ["r05"]}
    contested = world(ships=[S("n1", A, "destroyer", "s04"), S("n2", B, "destroyer", "s04")])
    assert blockaded_ports(contested, MAP, FULL) == {A: [], B: []}
    # A transport controls nothing.
    assert blockaded_ports(world(ships=[S("n1", A, "transport", "s04")]), MAP, FULL) == {
        A: [], B: []}
    # One of two zones held is not a blockade: r02 is on s01 and s02.
    assert not blockaded(world(ships=[S("n1", B, "destroyer", "s01")]), MAP, FULL, "r02")
    # The control given is the one judged.
    assert blockaded(world(), MAP, FULL, "r05", control={"s04": A})


def test_ports_pay_their_income_before_the_industry_bonus():
    plain = resolve_turn(world(), MAP, CALM_A, NAVY, {})
    paid = resolve_turn(world(), MAP, CALM, NAVY, {})
    for nation_id in (A, B):
        before, after = income_of(plain.events, nation_id), income_of(paid.events, nation_id)
        assert "ports" not in before and "blockaded" not in before
        assert after["ports"] == 3 and after["blockaded"] == []
        assert after["amount"] == before["amount"] + 3
    boosted = resolve_turn(world(levels={A: {"industry": 1}}), MAP, CALM, NAVYTECH, {})
    base = income_of(plain.events, A)["amount"]
    assert income_of(boosted.events, A)["amount"] == (base + 3) * 110 // 100


def test_a_blockaded_port_earns_nothing():
    done = resolve_turn(world(ships=[S("n1", A, "destroyer", "s04")]), MAP, CALM, NAVY, {})
    assert income_of(done.events, B)["ports"] == 0
    assert income_of(done.events, B)["blockaded"] == ["r05"]
    assert income_of(done.events, A)["ports"] == 3


def test_a_cut_off_port_earns_nothing():
    # Ardenia holds r07 with a port; Valmark's destroyer in s03 closes the way
    # there, so r07 is cut off, though s04 itself is free (no blockade).
    state = world(owners={"r07": A}, ports=("r02", "r05", "r07"),
                  ships=[S("n1", B, "destroyer", "s03")])
    done = resolve_turn(state, MAP, CALM, NAVY, {})
    assert "r07" in done.state.cut_off[A]
    assert income_of(done.events, A)["ports"] == 3 and income_of(done.events, A)["blockaded"] == []


def test_blockade_is_judged_on_the_sea_before_production():
    # A Valmark destroyer finished this turn breaks the blockade only from
    # next turn on; a port finished this turn already pays.
    state = world(ships=[S("n1", A, "destroyer", "s04")])
    state.build_queue = [BuildItem(B, "destroyer", "r05", 1)]
    state.construction_queue = [ConstructionItem(A, "port", "r03", 1)]
    done = resolve_turn(state, MAP, CALM, NAVY, {})
    assert kinds(done.events, "ship_built")[0]["zone"] == "s04"
    assert income_of(done.events, B)["blockaded"] == ["r05"]
    assert income_of(done.events, B)["ports"] == 0
    assert income_of(done.events, A)["ports"] == 6
    assert "s04" not in done.state.sea_control


# ---------------------------------------------------------------------------
# Shore bombardment (16.6)
# ---------------------------------------------------------------------------

def _infantry_pair():
    attackers = [U("u10", A, "infantry", "r03")]
    defenders = [U("u20", B, "infantry", "r04")]
    return attackers, defenders


def test_resolve_battle_without_bombard_is_unchanged():
    region = MAP.regions["r04"]
    results = []
    for extra in ({}, {"bombard": None}, {"bombard": {}}, {"landing_factor": None},
                  {"landing_factor": {}}):
        attackers, defenders = _infantry_pair()
        result = resolve_battle(attackers, defenders, region, FULL, random.Random(3),
                                "assault", 1, **extra)
        results.append((result, [u.strength for u in attackers + defenders]))
    assert all(item == results[0] for item in results)


def test_bombard_adds_to_a_sides_power_each_round_in_assaults_only():
    one_round = calm_catalog(battle_rounds=1)
    region = MAP.regions["r04"]
    attackers, defenders = _infantry_pair()
    power = _power(attackers, one_round, region, "assault", True, 1)
    resolve_battle(attackers, defenders, region, one_round, random.Random(1), "assault", 1,
                   bombard={A: 4.0})
    lost = round(10.0 - defenders[0].strength, 1)
    assert lost == round((power + 4.0) * 0.35, 1)
    # The defender's ships shell the attackers.
    attackers, defenders = _infantry_pair()
    defence = _power(defenders, one_round, region, "assault", False, 1)
    resolve_battle(attackers, defenders, region, one_round, random.Random(1), "assault", 1,
                   bombard={B: 4.0})
    assert round(10.0 - attackers[0].strength, 1) == round((defence + 4.0) * 0.35, 1)
    # Ignored in a clash.
    plain, shelled = _infantry_pair(), _infantry_pair()
    resolve_battle(*plain, region, one_round, random.Random(1), "clash", 1)
    resolve_battle(*shelled, region, one_round, random.Random(1), "clash", 1,
                   bombard={A: 4.0})
    assert [u.strength for u in plain[0] + plain[1]] == [u.strength for u in shelled[0] + shelled[1]]


def test_bombard_ready():
    state = world(ships=[S("n1", A, "battleship", "s03"), S("n2", A, "battleship", "s02"),
                         S("n3", B, "destroyer", "s02"), S("n4", A, "destroyer", "s03"),
                         S("n5", A, "battleship", "s01"), S("n6", B, "transport", "s01")])
    assert [s.id for s in bombard_ready(state, FULL)] == ["n1", "n5"]
    assert [s.id for s in bombard_ready(state, FULL, {"n1"})] == ["n5"]
    assert bombard_ready(state, STAGE_A) == []


def test_battleships_bombard_an_assault_beside_their_zone():
    state = world(units=[U("u3", A, "infantry", "r03", move="r04"),
                         U("u4", A, "infantry", "r03", move="r04"),
                         U("u5", B, "infantry", "r04")],
                  ships=[S("n1", A, "battleship", "s03")])
    shelled = resolve_turn(state, MAP, CALM, NAVY, {})
    plain = resolve_turn(state, MAP, CALM_A, NAVY, {})
    (battle,) = kinds(shelled.events, "battle")
    (unshelled,) = kinds(plain.events, "battle")
    assert battle["bombard"] == {A: ["n1"]} and "bombard" not in unshelled
    assert battle["losses"][B]["strength_lost"] > unshelled["losses"][B]["strength_lost"]
    assert shelled.state.ships["n1"].strength == 25.0                   # no damage


def test_at_most_bombard_max_ships_bombard_strongest_first():
    state = world(units=[U("u3", A, "infantry", "r03", move="r04"),
                         U("u5", B, "infantry", "r04")],
                  ships=[S("n1", A, "battleship", "s03", strength=20),
                         S("n2", A, "battleship", "s03", strength=20),
                         S("n3", A, "battleship", "s03", strength=25)])
    done = resolve_turn(state, MAP, CALM, NAVY, {})
    assert kinds(done.events, "battle")[0]["bombard"] == {A: ["n1", "n3"]}
    none = resolve_turn(state, MAP, calm_catalog(bombard_max_ships=0), NAVY, {})
    assert "bombard" not in kinds(none.events, "battle")[0]


def test_ships_that_sail_in_this_turn_bombard_and_blockade():
    # The battleship and the destroyer start in s02 and reach s03 and s04 in
    # the naval phase: the battleship shells r04, the destroyer blockades r05.
    state = world(units=[U("u3", A, "infantry", "r03", move="r04"),
                         U("u5", B, "infantry", "r04")],
                  ships=[S("n1", A, "battleship", "s02"), S("n2", A, "destroyer", "s02")])
    done = play(state, {"fleet": [sail(["n1"], "s03"), sail(["n2"], "s04")]})
    assert done.state.ships["n1"].zone == "s03" and done.state.ships["n2"].zone == "s04"
    assert kinds(done.events, "battle")[0]["bombard"] == {A: ["n1"]}
    assert income_of(done.events, B)["blockaded"] == ["r05"]
    # A ship that sails away leaves: Valmark's port is free again.
    away = play(world(ships=[S("n2", A, "destroyer", "s04")]),
                {"fleet": [sail(["n2"], "s02")]})
    assert income_of(away.events, B)["blockaded"] == [] and income_of(away.events, B)["ports"] == 3


def test_an_island_out_of_bombing_range_is_refused_not_an_error():
    state = world(game_map=ISLE_MAP, owners={"r10": B}, levels={A: {"aviation": 2}})
    valid, rejected = validate_orders(state, ISLE_MAP, FULL, NAVYTECH, A,
                                      {"bomb": [{"region": "r10"}]})
    assert valid.bomb == [] and "out of range" in rejected[0]["reason"]


def test_a_defender_is_bombarded_for_and_its_ship_still_recovers():
    # Valmark assaults r03; Ardenia's battleship in s02 (its port's zone)
    # shells the attackers, and as it did not fight it recovers.
    state = world(units=[U("u3", A, "infantry", "r03"),
                         U("u5", B, "infantry", "r04", move="r03")],
                  ships=[S("n1", A, "battleship", "s02", strength=20)])
    done = resolve_turn(state, MAP, CALM, NAVY, {})
    assert kinds(done.events, "battle")[0]["bombard"] == {A: ["n1"]}
    assert done.state.ships["n1"].strength == 22.0


def test_a_ship_bombards_once_a_turn():
    # Valmark assaults r02 (from r09) and r03 (from r04) in the same tick; the
    # battleship in s02 is beside both and shells only the first, r02.
    state = world(owners={"r09": B},
                  units=[U("u3", A, "infantry", "r02"), U("u4", A, "infantry", "r03"),
                         U("u5", B, "infantry", "r09", move="r02"),
                         U("u6", B, "infantry", "r04", move="r03")],
                  ships=[S("n1", A, "battleship", "s02")])
    done = resolve_turn(state, MAP, CALM, NAVY, {})
    battles = {b["region"]: b for b in kinds(done.events, "battle")}
    assert battles["r02"]["bombard"] == {A: ["n1"]} and "bombard" not in battles["r03"]


def test_a_ship_that_retreated_does_not_bombard():
    # The battleship loses in s01 and falls back to s02, beside r02, where
    # Valmark attacks: it does not bombard. Without the sea battle it does.
    units = [U("u3", A, "infantry", "r02"), U("u5", B, "infantry", "r03", move="r02")]
    beaten = world(owners={"r03": B}, units=units,
                   ships=[S("n1", A, "battleship", "s01", strength=8),
                          S("n2", B, "destroyer", "s01"), S("n3", B, "destroyer", "s01")])
    done = resolve_turn(beaten, MAP, CALM, NAVY, {})
    assert kinds(done.events, "ship_retreat")[0]["ships"] == ["n1"]
    assert done.state.ships["n1"].zone == "s02"
    assert "bombard" not in kinds(done.events, "battle")[0]
    calm = world(owners={"r03": B}, units=units, ships=[S("n1", A, "battleship", "s02")])
    assert kinds(resolve_turn(calm, MAP, CALM, NAVY, {}).events, "battle")[0]["bombard"] == {
        A: ["n1"]}


# ---------------------------------------------------------------------------
# Naval technology (16.7)
# ---------------------------------------------------------------------------

def test_naval_2_ships_sail_a_zone_further():
    for naval, zone in ((1, "s03"), (2, "s04")):
        state = world(ships=[S("n1", A, "destroyer", "s01")], levels=levels(naval_a=naval))
        done = play(state, {"fleet": [sail(["n1"], "s05")]}, settings=NAVYTECH)
        assert done.state.ships["n1"].zone == zone


def test_naval_2_transports_reach_further_in_validation_and_engine():
    wanted = {"u3": "r05"}
    for naval, ok in ((1, False), (2, True)):
        state = world(units=[U("u3", A, "infantry", "r02")],
                      ships=[S("n1", A, "transport", "s01")], levels=levels(naval_a=naval))
        planned, refused = plan_landing(state, MAP, FULL, A, wanted)
        assert bool(planned) == ok and bool(refused) == (not ok)
        valid, rejected = validate_orders(state, MAP, CALM, NAVYTECH, A,
                                          {"unit_orders": [land(["u3"], "r05")]})
        assert bool(valid.landings) == ok
        if ok:
            assert valid.landings == {"u3": ("r05", "n1", "s04")}
            done = resolve_turn(state, MAP, CALM, NAVYTECH, {A: valid})
            assert kinds(done.events, "landing")[0]["zone"] == "s04"


def test_naval_3_landings_attack_at_three_quarters():
    region = MAP.regions["r04"]
    lander = [U("u3", A, "infantry", "r02")]
    base = _power(lander, CALM, region, "assault", True, 1, landing=frozenset({"u3"}))
    better = _power(lander, CALM, region, "assault", True, 1, landing=frozenset({"u3"}),
                    landing_factor={A: 0.75})
    other = _power(lander, CALM, region, "assault", True, 1, landing=frozenset({"u3"}),
                   landing_factor={B: 0.75})
    assert better == pytest.approx(base * 1.5) and other == base
    losses = {}
    for naval in (0, 3):
        state = world(units=[U("u3", A, "infantry", "r02"), U("u4", A, "infantry", "r02"),
                             U("u5", B, "infantry", "r04")],
                      ships=[S("n1", A, "transport", "s02")], levels=levels(naval_a=naval))
        done = play(state, {"unit_orders": [land(["u3", "u4"], "r04")]}, settings=NAVYTECH)
        (battle,) = kinds(done.events, "battle")
        assert battle["landing_units"] == ["u3", "u4"]
        losses[naval] = battle["losses"][B]["strength_lost"]
    assert losses[3] > losses[0]


# ---------------------------------------------------------------------------
# A stage A run plays as before (16, introduction)
# ---------------------------------------------------------------------------

# Turn-file hashes (sha256 of the sorted JSON, latency left out, first 16
# hex digits) of two 25-turn games recorded with the stage A code (commit
# f34539b), on a stage A catalog and a map without islands.
STAGE_A_CATALOG_SHA = "e39a851efa891c57"
STAGE_A_TURNS = {
    (42, "aggressor", "balanced"): [
        "48d47deb58fa764f", "0ab2d748d99b85bb", "71fb9d5fd59fa5e7", "dfd50f0fd27d8f02",
        "49f611ea408be8e3", "90e72534317ccff7", "cebfc2336619fba4", "7d4d2c7210b83a4a",
        "4b744379f08dcf77", "b8cdbd1cf53497b7", "0db8860d040e2aee", "3c8fd8e2696bfc1b",
        "233661953958af3a", "12140f3665c39184", "c6ec4fdd177d39fb", "441c141ed18c3451",
        "c3ae11819b0ac1a6", "9c9dabb0a2b7e107", "38f461758fb2a64c", "fb0ffd10ff589246",
        "28db3233887df91f", "344e25100bf14697", "a04caf4c42e8dcc5", "f53824557a93da5e",
        "ea169e9267259420", "fe7126ef37385deb"],
    (7, "balanced", "aggressor"): [
        "b813663de2b1f660", "a7981f659b860221", "e96199babaa0bfda", "f978d8974770a2c5",
        "066b3e72a1f0021a", "7fb1183d2267bb58", "a34c5cc62e506efd", "78a445952f6e667c",
        "b3bf631b76bd38c9", "df9c8a6413796d02", "30cf36b0d006c85c", "72ea4f07fed9eaa0",
        "c119859cc860624b", "7a0e7a3bcfdf1435", "90bb158b0f79e7b6", "9cebf87809527d9d",
        "9c253ede9b28cd18", "8ebf2618e84be5c8", "ec2fc565fa68e48e", "a9aae8ec9b38af80",
        "fb9f2e317e4c5a3b", "ca24a31d87da2b9d", "2f8085bce7359e25", "efe5c19ee3914838",
        "31a8d0969d6a30af", "0662c15053f55a63"],
}


@pytest.mark.parametrize("game", sorted(STAGE_A_TURNS))
def test_a_stage_a_run_plays_exactly_as_before(game, tmp_path, monkeypatch):
    seed, a, b = game
    monkeypatch.setattr(mapgen, "island_count", lambda regions: 0)
    game_map = mapgen.generate_map(seed, 30, geography=True, economy=True, navy=True)
    assert game_map.islands() == []
    settings = Settings(seed=seed, max_turns=25, fog=True, economy=True, supply=True,
                        tech=True, navy=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": a},
             second: {"kind": "scripted", "strategy": b}}
    run_dir = create_run(tmp_path, "g", game_map, STAGE_A, settings, specs)
    assert hashlib.sha256(run_dir.catalog_path.read_bytes()).hexdigest()[:16] == \
        STAGE_A_CATALOG_SHA
    run_game(run_dir, {nation_id: make_leader(spec, nation_id, seed)
                       for nation_id, spec in specs.items()})
    hashes = []
    for turn in range(26):
        data = json.loads(run_dir.turn_path(turn).read_text(encoding="utf-8"))
        for leader in ((data.get("record") or {}).get("leaders") or {}).values():
            leader.pop("latency_s", None)
        hashes.append(hashlib.sha256(json.dumps(data, sort_keys=True).encode())
                      .hexdigest()[:16])
    assert hashes == STAGE_A_TURNS[game]
