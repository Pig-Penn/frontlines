"""Scripted leaders with the economy on (phase 4 stage A, contracts 10.10).

Most tests here build an economy-off ``Briefing`` with ``build_briefing`` and
add the economy keys pinned in contracts 10.8 by hand (``eco_briefing``), so
they test the leader against the contract alone. The game at the end plays
through the runner and is skipped until the briefing, orders and engine
support the economy (parts 3 and 4 of stage A).
"""

import inspect
import json

import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders.base import make_leader
from frontlines.leaders.scripted import STRATEGIES, STYLES, ScriptedLeader, _Planner
from frontlines.mapgen import generate_map
from frontlines.model import (
    ECONOMY_RULE_DEFAULTS,
    Settings,
    load_default_catalog,
    region_manpower,
    rng_for,
)
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from frontlines.storage import RunDir

from test_scripted import FIXTURE, hand_state, targets_of


@pytest.fixture(scope="module")
def fixture_map():
    return RunDir(FIXTURE).load_map()


def eco_briefing(state, game_map, nation, men=60, men_income=10, buildings=None,
                 queue=(), seed=1):
    """An economy-off briefing with the 10.8 economy keys added by hand.
    ``buildings`` is ``{region: {kind: level}}`` (what the nation knows);
    ``queue`` is ``[(building, region, turns_left)]`` of this nation's."""
    catalog = load_default_catalog()
    settings = Settings(seed=seed)
    briefing = build_briefing(state, game_map, catalog, settings, nation, None)
    static, sit = briefing.static, briefing.situation
    static["economy"] = True
    static["settings"]["unit_cap"] = None
    for key in ECONOMY_RULE_DEFAULTS:
        static["rules"][key] = catalog.rule(key)
    for type_id, info in static["unit_types"].items():
        info["manpower"] = catalog.units[type_id].manpower
    static["buildings"] = {
        b.id: {"name": b.name, "cost": b.cost, "build_turns": b.build_turns,
               "max_level": b.max_level, "on_capture": b.on_capture,
               "production_per_level": b.production_per_level,
               "defense_mult_per_level": b.defense_mult_per_level}
        for b in sorted(catalog.buildings.values(), key=lambda b: (b.cost, b.id))}
    for region_id, info in static["regions"].items():
        info["manpower"] = region_manpower(game_map, catalog, region_id)
    sit["economy"] = True
    sit["unit_cap"] = None
    for nation_id, info in sit["nations"].items():
        info["manpower"] = men if nation_id == nation else 60
        info["manpower_income"] = men_income if nation_id == nation else 10
    sit["buildings"] = {r: dict(sorted(k.items())) for r, k in sorted((buildings or {}).items())}
    sit["buildings_seen"] = {}
    sit["construction_queue"] = [
        {"building": b, "region": r, "turns_left": t, "ready_turn": briefing.turn + t - 1,
         "level": (buildings or {}).get(r, {}).get(b, 0) + 1}
        for b, r, t in queue]
    return briefing


def planner(briefing, strategy, seed=1):
    return _Planner(briefing, STYLES[strategy], strategy,
                    rng_for(seed, briefing.turn, f"leader:{briefing.nation_id}"))


def check_valid(briefing, orders):
    """The 10.5 rules for builds and constructions, checked against the
    briefing: points and men paid in order (builds, then recon, then
    constructions), city room, and each construct item's own conditions."""
    static, sit = briefing.static, briefing.situation
    me = briefing.nation_id
    points = sit["nations"][me]["production_points"]
    men = sit["nations"][me]["manpower"]
    occupancy = {}
    for u in sit["my_units"]:
        occupancy[u["region"]] = occupancy.get(u["region"], 0) + 1
    for item in sit["build_queue"]:
        occupancy[item["region"]] = occupancy.get(item["region"], 0) + 1
    for item in orders["builds"]:
        region = item["region"]
        assert sit["owners"][region] == me and static["regions"][region]["city"]
        unit = static["unit_types"][item["unit_type"]]
        points -= unit["cost"] * item["count"]
        men -= unit["manpower"] * item["count"]
        occupancy[region] = occupancy.get(region, 0) + item["count"]
        assert occupancy[region] <= static["regions"][region]["capacity"], item
    assert points >= 0 and men >= 0, (points, men)
    points -= static["rules"].get("recon_cost", 8) * len(orders.get("recon") or ())
    assert points >= 0
    busy = {item["region"] for item in sit["construction_queue"]}
    assert isinstance(orders["construct"], list)
    for item in orders["construct"]:
        assert set(item) == {"building", "region"}
        kind, region = item["building"], item["region"]
        assert kind in static["buildings"], item
        assert sit["owners"][region] == me, item
        assert region not in busy, item
        busy.add(region)
        level = sit["buildings"].get(region, {}).get(kind, 0)
        assert level < static["buildings"][kind]["max_level"], item
        points -= static["buildings"][kind]["cost"]
        assert points >= 0, item
    commentary = orders["commentary"]
    assert 0 < len(commentary) <= 500 and commentary.count(".") == 1
    json.dumps(orders, allow_nan=False)


def constructs(orders):
    return [(item["building"], item["region"]) for item in orders["construct"]]


# Fixture map:
#
#     r01 r02 | r03 r04        Ardenia: r01 r02 r05 r06 r09 r10, capital r05
#     r05 r06 | r07 r08        Valmark: r03 r04 r07 r08 r11 r12, capital r08
#     r09 r10 | r11 r12        Cities: r05, r10 (Ardenia), r08, r11 (Valmark)

def front_state(game_map, points=100):
    return hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "infantry", "r02", None),
        ("ardenia", "infantry", "r10", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "tank", "r07", None),
        ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r03", None),
    ], points=points)


# ---------------------------------------------------------------------------
# No unit cap; men limit the builds
# ---------------------------------------------------------------------------

def test_no_unit_cap_does_not_crash(fixture_map):
    state = front_state(fixture_map, points=500)
    for nation in ("ardenia", "valmark"):
        briefing = eco_briefing(state, fixture_map, nation, men=500)
        assert briefing.situation["unit_cap"] is None
        for strategy in STRATEGIES:
            orders = ScriptedLeader(strategy, nation, 1).take_turn(briefing, 30.0).orders
            check_valid(briefing, orders)
            assert set(orders) == {"unit_orders", "builds", "construct", "commentary"}
            # 500 points and 500 men: only city room stops the builds, and the
            # cities hold more than an old cap of 40 would ever matter here.
            assert orders["builds"], strategy
            again = ScriptedLeader(strategy, nation, 1).take_turn(briefing, 30.0).orders
            assert again == orders


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_men_limit_the_builds(fixture_map, strategy):
    state = front_state(fixture_map, points=500)
    for men in (0, 5, 12, 25, 40):
        for seed in range(4):
            briefing = eco_briefing(state, fixture_map, "ardenia", men=men, seed=seed)
            orders = ScriptedLeader(strategy, "ardenia", seed).take_turn(briefing, 30.0).orders
            check_valid(briefing, orders)     # men never go below 0
            static = briefing.static
            paid = sum(static["unit_types"][b["unit_type"]]["manpower"] * b["count"]
                       for b in orders["builds"])
            assert paid <= men
            if men < min(t["manpower"] for t in static["unit_types"].values()):
                assert orders["builds"] == []


def test_short_of_men_frees_points_for_buildings(fixture_map):
    state = front_state(fixture_map, points=100)
    for strategy in STRATEGIES:
        poor = eco_briefing(state, fixture_map, "ardenia", men=0, men_income=0)
        orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(poor, 30.0).orders
        check_valid(poor, orders)
        assert orders["builds"] == [] and orders["construct"], strategy
        # Plenty of men: the points go to units, not buildings.
        rich = eco_briefing(state, fixture_map, "ardenia", men=500, men_income=50)
        orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(rich, 30.0).orders
        check_valid(rich, orders)
        assert orders["builds"]


def test_reserve_kept_for_returning_men(fixture_map):
    # No men now, but men coming next turn: points are held back for units.
    state = front_state(fixture_map, points=100)
    for strategy in STRATEGIES:
        none_coming = planner(eco_briefing(state, fixture_map, "ardenia", men=0,
                                           men_income=0), strategy)
        none_coming.plan()
        coming = planner(eco_briefing(state, fixture_map, "ardenia", men=0, men_income=40),
                         strategy)
        coming.plan()
        assert none_coming._unit_reserve() == 0
        assert coming._unit_reserve() > 0
        spend = lambda p: sum(p.building_types[k]["cost"] for k, _ in p.constructions)
        assert spend(coming) <= 100 - coming._unit_reserve()
        assert spend(coming) <= spend(none_coming)


def test_no_constructions_when_saving_for_units(fixture_map):
    # Points short of the unit wanted: nothing goes to buildings.
    state = front_state(fixture_map, points=5)
    for strategy in STRATEGIES:
        briefing = eco_briefing(state, fixture_map, "ardenia", men=500)
        orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(briefing, 30.0).orders
        check_valid(briefing, orders)
        assert orders["construct"] == []


# ---------------------------------------------------------------------------
# What each strategy constructs
# ---------------------------------------------------------------------------

def poor_orders(state, game_map, strategy, **kwargs):
    briefing = eco_briefing(state, game_map, "ardenia", men=0, men_income=0, **kwargs)
    orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(briefing, 30.0).orders
    check_valid(briefing, orders)
    return orders


def test_turtle_builds_forts_on_the_front_and_around_the_capital(fixture_map):
    state = front_state(fixture_map, points=100)
    orders = poor_orders(state, fixture_map, "turtle")
    # Border r02, r06, r10; r06 faces the most (r07). Then the capital r05,
    # then its own neighbours r01 (r06 is already chosen). 100 points: 5 forts.
    assert constructs(orders) == [("fort", "r06"), ("fort", "r02"), ("fort", "r10"),
                                  ("fort", "r05"), ("fort", "r01")]
    assert "constructing 5 fort" in orders["commentary"]


def test_turtle_skips_full_and_busy_regions(fixture_map):
    state = front_state(fixture_map, points=100)
    orders = poor_orders(state, fixture_map, "turtle",
                         buildings={"r06": {"fort": 2}, "r02": {"fort": 1}},
                         queue=[("fort", "r10", 1)])
    # r06 is at the top level, r10 has a construction queued; r02 can go to 2.
    assert constructs(orders) == [("fort", "r02"), ("fort", "r05"), ("fort", "r01"),
                                  ("fort", "r09")]


def test_aggressor_builds_only_rail_toward_the_front(fixture_map):
    state = front_state(fixture_map, points=100)
    orders = poor_orders(state, fixture_map, "aggressor")
    # Main front: r06 (nearest Valgrad). The chain runs from the capital r05.
    assert constructs(orders) == [("rail", "r05"), ("rail", "r06")]
    orders = poor_orders(state, fixture_map, "aggressor", buildings={"r05": {"rail": 1}})
    assert constructs(orders) == [("rail", "r06")]
    orders = poor_orders(state, fixture_map, "aggressor",
                         buildings={"r05": {"rail": 1}}, queue=[("rail", "r06", 1)])
    assert constructs(orders) == []


def test_balanced_builds_rail_then_inland_factories(fixture_map):
    state = front_state(fixture_map, points=100)
    orders = poor_orders(state, fixture_map, "balanced")
    built = constructs(orders)
    rail = [r for kind, r in built if kind == "rail"]
    factories = [r for kind, r in built if kind == "factory"]
    assert rail[:2] == ["r05", "r06"]
    # Factories only off the border and off the unfinished rail chain.
    assert factories and not set(factories) & {"r02", "r06", "r10", "r05"}
    assert set(kind for kind, _ in built) <= {"rail", "factory"}
    # Once the capital has rail, a factory may go there.
    railed = {r: {"rail": 1} for r in ("r05", "r06", "r02", "r01", "r10", "r09")}
    orders = poor_orders(state, fixture_map, "balanced", buildings=railed)
    assert all(kind == "factory" for kind, _ in constructs(orders))
    assert set(r for _, r in constructs(orders)) <= {"r01", "r05", "r09"}
    assert len(constructs(orders)) == 2       # 100 points, 40 each


def test_constructions_follow_points_left_after_recon(fixture_map):
    # Fog on: a recon mission is paid before the constructions.
    catalog = load_default_catalog()
    state = front_state(fixture_map, points=28)
    settings = Settings(seed=1, fog=True)
    visible = ["r01", "r02", "r05", "r06", "r09", "r10"]
    beliefs = {"ardenia": {"visible": visible, "recon": [], "enemy_units": []}}
    briefing = build_briefing(state, fixture_map, catalog, settings, "ardenia", None,
                              beliefs=beliefs)
    eco = eco_briefing(state, fixture_map, "ardenia", men=0, men_income=0)
    for key in ("economy", "buildings", "regions", "unit_types", "settings"):
        briefing.static[key] = eco.static[key]
    briefing.static["rules"].update(eco.static["rules"])
    for key in ("economy", "unit_cap", "nations", "buildings", "buildings_seen",
                "construction_queue"):
        briefing.situation[key] = eco.situation[key]
    for strategy in ("aggressor", "balanced"):
        orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(briefing, 30.0).orders
        check_valid(briefing, orders)
        assert len(orders["recon"]) == 1
        assert constructs(orders) == [("rail", "r05"), ("rail", "r06")]   # 28 - 8 = 20


# ---------------------------------------------------------------------------
# Rail
#
# A U-shaped Ardenia on the fixture map:
#
#     r01 r02 r03 | r04        Ardenia: r01 r02 r03 r05 r09 r10 r11
#     r05 | r06 r07 r08        Valmark: r04 r06 r07 r08 r12
#     r09 r10 r11 | r12
#
# Walking from r03 to r11 through Ardenia takes six steps, so the engine's
# route would cut through r07; without rail the leader sends the unit one own
# step (r02) at a time. With rail on the whole U it goes straight to r11.
# ---------------------------------------------------------------------------

U_OWNERS = {"r01": "ardenia", "r02": "ardenia", "r03": "ardenia", "r05": "ardenia",
            "r09": "ardenia", "r10": "ardenia", "r11": "ardenia",
            "r04": "valmark", "r06": "valmark", "r07": "valmark", "r08": "valmark",
            "r12": "valmark"}
U_RAIL = {r: {"rail": 1} for r, owner in U_OWNERS.items() if owner == "ardenia"}


def u_state(game_map, units):
    return hand_state(game_map, units, points=0, owners=U_OWNERS)


def test_rail_carries_a_unit_the_long_way_round(fixture_map):
    state = u_state(fixture_map, [("ardenia", "infantry", "r03", None),
                                  ("valmark", "infantry", "r08", None)])
    for buildings, target in ((None, "r02"), (U_RAIL, "r11")):
        p = planner(eco_briefing(state, fixture_map, "ardenia", buildings=buildings),
                    "balanced")
        assert p._move_toward("u1", "r11")
        p._settle_rail()
        assert p.desired["u1"] == {"type": "move", "target": target}
        assert p.rail_moved == (["u1"] if buildings else [])
    # Rail broken at r10: r11 is not joined to r03, so the unit walks; its
    # first step, r02, is joined, so the engine takes that step by rail.
    broken = {r: v for r, v in U_RAIL.items() if r != "r10"}
    p = planner(eco_briefing(state, fixture_map, "ardenia", buildings=broken), "balanced")
    p._move_toward("u1", "r11")
    p._settle_rail()
    assert p.desired["u1"]["target"] == "r02" and p.rail_moved == ["u1"]
    # No rail at r02 either: nothing qualifies.
    cut = {r: v for r, v in broken.items() if r != "r02"}
    p = planner(eco_briefing(state, fixture_map, "ardenia", buildings=cut), "balanced")
    p._move_toward("u1", "r11")
    p._settle_rail()
    assert p.desired["u1"]["target"] == "r02" and p.rail_moved == []


@pytest.mark.parametrize("already", [0, 1, 3])
def test_rail_slots_and_room_follow_the_engine(fixture_map, already):
    # Six units in r03 sent to r11 (capacity 4), with ``already`` units of
    # Ardenia's in r11: rail takes them in unit-id order while a slot is left
    # (4 a turn) and r11 has room.
    capacity = fixture_map.regions["r11"].capacity
    count = 6
    state = u_state(fixture_map, [("ardenia", "infantry", "r03", None)] * count
                    + [("ardenia", "infantry", "r11", None)] * already
                    + [("valmark", "infantry", "r08", None)])
    p = planner(eco_briefing(state, fixture_map, "ardenia", buildings=U_RAIL), "balanced")
    limit = p.rules["rail_moves_per_turn"]
    assert limit == 4 and capacity == 4
    for i in range(1, count + 1):
        p._move_toward(f"u{i}", "r11")
    for uid in p.units:
        p.desired.setdefault(uid, {"type": "hold"})
    p._settle_rail()
    expected = min(limit, capacity - already)
    targets = [p.desired[f"u{i}"]["target"] for i in range(1, count + 1)]
    assert targets == ["r11"] * expected + ["r02"] * (count - expected)
    # The others keep their walking step. That step (r02, capacity 3) is
    # railed too, so the engine carries them there with the slots left: four
    # rail moves in all, to the first four units.
    assert p.rail_moved == ["u1", "u2", "u3", "u4"]


def test_reserves_go_to_a_threatened_front_by_rail(fixture_map):
    # Valmark masses on r12, next to r11. The balanced leader keeps one of
    # its two units in r03 and sends the other to r11: a step at a time
    # without rail, straight there with it.
    units = [("ardenia", "infantry", "r03", None), ("ardenia", "infantry", "r03", None),
             ("ardenia", "infantry", "r05", None), ("ardenia", "infantry", "r05", None),
             ("ardenia", "infantry", "r05", None), ("ardenia", "infantry", "r10", None),
             ("valmark", "tank", "r12", None), ("valmark", "tank", "r12", None),
             ("valmark", "artillery", "r12", None),
             ("valmark", "infantry", "r04", None), ("valmark", "infantry", "r06", None),
             ("valmark", "infantry", "r07", None), ("valmark", "infantry", "r08", None)]
    state = u_state(fixture_map, units)
    walk_briefing = eco_briefing(state, fixture_map, "ardenia")
    walk_orders = ScriptedLeader("balanced", "ardenia", 1).take_turn(walk_briefing, 30).orders
    rail_briefing = eco_briefing(state, fixture_map, "ardenia", buildings=U_RAIL)
    rail_orders = ScriptedLeader("balanced", "ardenia", 1).take_turn(rail_briefing, 30).orders
    check_valid(walk_briefing, walk_orders)
    check_valid(rail_briefing, rail_orders)
    assert targets_of(walk_orders) == {"u2": "r02"}
    assert targets_of(rail_orders) == {"u2": "r11"}
    assert "sending 1 unit by rail" in rail_orders["commentary"]


# ---------------------------------------------------------------------------
# Forts in the attack odds
# ---------------------------------------------------------------------------

def test_odds_include_a_known_fort(fixture_map):
    state = front_state(fixture_map)
    plain = planner(eco_briefing(state, fixture_map, "ardenia"), "aggressor")
    attackers = [plain.units[uid] for uid in plain.mine_in["r06"]]
    base = plain._odds(attackers, "r07")
    for buildings, mult in (({"r07": {"fort": 1}}, 1.2), ({"r07": {"fort": 2}}, 1.44),
                            ({"r07": {"fort": 1, "rail": 1, "factory": 2}}, 1.2),
                            ({"r03": {"fort": 2}}, 1.0)):
        p = planner(eco_briefing(state, fixture_map, "ardenia", buildings=buildings),
                    "aggressor")
        assert p._fort_mult("r07") == pytest.approx(mult)
        odds = p._odds(attackers, "r07")
        if mult == 1.0:
            assert odds == base
        else:
            assert odds < base
    # Economy off: buildings are never read.
    catalog = load_default_catalog()
    off = build_briefing(state, fixture_map, catalog, Settings(seed=1), "ardenia", None)
    off.situation["buildings"] = {"r07": {"fort": 2}}
    assert planner(off, "aggressor")._odds(attackers, "r07") == base


def test_economy_off_orders_have_no_construct(fixture_map):
    state = front_state(fixture_map, points=100)
    catalog = load_default_catalog()
    briefing = build_briefing(state, fixture_map, catalog, Settings(seed=1), "ardenia", None)
    for strategy in STRATEGIES:
        orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(briefing, 30.0).orders
        assert set(orders) == {"unit_orders", "builds", "commentary"}


# ---------------------------------------------------------------------------
# A whole economy game through the runner.
#
# GATED ON STAGE A PARTS 3 AND 4: it is skipped until the briefing writes the
# economy keys (part 4) and the orders and engine take the economy (part 3:
# ``orders_schema(..., economy)`` and ``resolve_battle(..., fort_mult)``). It
# turns itself on when they land.
# ---------------------------------------------------------------------------

def _economy_supported() -> bool:
    try:
        from frontlines.engine.combat import resolve_battle
        from frontlines.orders import orders_schema
        if "economy" not in inspect.signature(orders_schema).parameters:
            return False
        if "fort_mult" not in inspect.signature(resolve_battle).parameters:
            return False
        game_map = generate_map(4, 12, economy=True)
        catalog = load_default_catalog()
        settings = Settings(seed=4, economy=True)
        state = initial_state(game_map, catalog, settings)
        briefing = build_briefing(state, game_map, catalog, settings,
                                  game_map.nations[0].id, None)
        return "economy" in briefing.static and briefing.situation.get("unit_cap") is None
    except Exception:
        return False


@pytest.mark.skipif(not _economy_supported(),
                    reason="the briefing, orders or engine do not support the economy yet "
                           "(phase 4 stage A parts 3 and 4)")
@pytest.mark.parametrize("pair", [("balanced", "turtle"), ("aggressor", "balanced"),
                                  ("turtle", "aggressor")])
def test_an_economy_game_has_no_rejections(tmp_path, pair):
    game_map = generate_map(5, 16, economy=True)
    settings = Settings(seed=5, max_turns=10, economy=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": pair[0]},
             second: {"kind": "scripted", "strategy": pair[1]}}
    run_dir = create_run(tmp_path, "g", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, 5) for nid, spec in specs.items()})
    for n in range(1, manifest["latest_turn"] + 1):
        record = run_dir.read_turn(n)["record"]
        assert record["rejections"] == {first: [], second: []}, (n, record["rejections"])
        assert not any(leader["missed_deadline"] for leader in record["leaders"].values())
        for orders in record["orders"].values():
            assert "construct" in orders


@pytest.mark.skipif(not _economy_supported(),
                    reason="the briefing, orders or engine do not support the economy yet "
                           "(phase 4 stage A parts 3 and 4)")
def test_balanced_leaders_build_and_use_rail(tmp_path):
    """A longer game between balanced leaders: their constructions pass
    validation, get built, and the engine carries units by rail."""
    game_map = generate_map(42, 30, economy=True)
    settings = Settings(seed=42, max_turns=20, economy=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {nid: {"kind": "scripted", "strategy": "balanced"} for nid in (first, second)}
    run_dir = create_run(tmp_path, "g", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, 42)
                                  for nid, spec in specs.items()})
    counts = {"construction_started": 0, "construction_done": 0, "rail_move": 0}
    for n in range(1, manifest["latest_turn"] + 1):
        record = run_dir.read_turn(n)["record"]
        assert record["rejections"] == {first: [], second: []}, (n, record["rejections"])
        for event in record["events"]:
            if event["type"] in counts:
                counts[event["type"]] += 1
    assert all(count > 0 for count in counts.values()), counts
