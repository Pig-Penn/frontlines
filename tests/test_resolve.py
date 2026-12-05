"""Tests for frontlines/engine/resolve.py (docs/contracts.md section 5, steps 1
to 7, section 3.5 and 6.6).

Each step is tested on a small hand-built map. Battles use a catalog with no
random spread, and where a battle's numbers matter the expectation comes from
running the movement phase on its own with the same generator.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from frontlines.engine.movement import run_movement_phase
from frontlines.engine.resolve import TurnResult, resolve_turn
from frontlines.model import (
    BuildItem,
    Catalog,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    Unit,
    UnitOrder,
    load_default_catalog,
    rng_for,
    unit_sort_key,
)
from frontlines.orders import ValidOrders, validate_orders

A, B = "ardenia", "valmark"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


CALM = catalog_with(random_spread=0.0)
SETTINGS = Settings(seed=7)


# ---------------------------------------------------------------------------
# Hand-built maps and states
# ---------------------------------------------------------------------------

def make_map(rows: dict, edges, capitals) -> GameMap:
    """``rows`` maps region id -> (owner, terrain, capacity, production, city)."""
    neighbors = {rid: [] for rid in rows}
    for x, y in edges:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain=terrain, neighbors=sorted(neighbors[rid]),
                    resources={"production": production}, capacity=capacity, owner=owner,
                    city=city)
        for rid, (owner, terrain, capacity, production, city) in rows.items()
    }
    game_map = GameMap(name="test", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", capitals[0]),
                                NationDef(B, "Valmark", "#3a6ea5", capitals[1])],
                       regions=regions)
    game_map.validate()
    return game_map


def line_map(r01_capacity: int = 4, r02_city: bool = False) -> GameMap:
    """r01 - r02 - r03 - r04 - r05. Ardenia holds r01 (capital) and r02;
    Valmark holds r03, r04 (capital) and r05. Income 8 against 9."""
    return make_map({
        "r01": (A, "urban", r01_capacity, 6, True),
        "r02": (A, "plains", 3, 2, r02_city),
        "r03": (B, "plains", 3, 3, False),
        "r04": (B, "urban", 4, 5, True),
        "r05": (B, "plains", 3, 1, False),
    }, [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r04", "r05")], ("r01", "r04"))


def ring_map() -> GameMap:
    """Each nation has a region next to the other's capital, across separate
    borders: r02 (Ardenia) touches r04 (Valmark's capital), r03 (Valmark)
    touches r01 (Ardenia's capital)."""
    return make_map({
        "r01": (A, "urban", 4, 6, True),
        "r02": (A, "plains", 3, 2, False),
        "r03": (B, "plains", 3, 2, False),
        "r04": (B, "urban", 4, 6, True),
    }, [("r01", "r02"), ("r01", "r03"), ("r02", "r04"), ("r03", "r04")], ("r01", "r04"))


def U(uid, nation, unit_type, region, move=None, strength=None) -> Unit:
    if strength is None:
        strength = CALM.units[unit_type].max_strength
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)


def make_state(game_map: GameMap, units, points=(20, 20), queue=(), turn=0,
               date="1918-01", owners=None) -> GameState:
    units = {unit.id: unit for unit in sorted(units, key=lambda u: unit_sort_key(u.id))}
    seq = max((unit_sort_key(uid) for uid in units), default=0) + 1
    return GameState(
        turn=turn, date=date, status="running", outcome=None,
        nations={A: NationState(points[0]), B: NationState(points[1])},
        owners=dict(owners) if owners else {rid: game_map.regions[rid].owner
                                            for rid in sorted(game_map.regions)},
        units=units, build_queue=list(queue), next_unit_seq=seq,
    )


def orders_for(state, game_map, nation_id, raw, catalog=CALM, settings=SETTINGS) -> ValidOrders:
    valid, rejections = validate_orders(state, game_map, catalog, settings, nation_id, raw)
    assert rejections == []
    return valid


def moves(*pairs) -> dict:
    """Raw orders moving units: moves((["u1", "u2"], "r03"), ...)."""
    return {"unit_orders": [{"unit_ids": list(ids), "action": "move", "target": target}
                            for ids, target in pairs],
            "builds": [], "commentary": ""}


def builds(*items) -> dict:
    return {"unit_orders": [],
            "builds": [{"unit_type": t, "region": r, "count": n} for t, r, n in items],
            "commentary": ""}


def of_type(events, *types) -> list[dict]:
    return [event for event in events if event["type"] in types]


def types(events) -> list[str]:
    return [event["type"] for event in events]


def snapshot(state: GameState) -> str:
    return json.dumps(state.to_dict(), sort_keys=True)


def movement_only(state, game_map, catalog=CALM, settings=SETTINGS):
    """The movement phase on a copy, with the generator resolve_turn must use."""
    clone = state.copy()
    events, fought = run_movement_phase(
        clone, game_map, catalog, rng_for(settings.seed, state.turn + 1, "movement"))
    return clone, events, fought


# ---------------------------------------------------------------------------
# The call itself
# ---------------------------------------------------------------------------

def test_returns_a_turn_result_and_leaves_the_input_alone():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02"), U("u2", A, "tank", "r02"),
        U("u3", A, "infantry", "r01", strength=6),
        U("u4", B, "infantry", "r03"), U("u5", B, "cavalry", "r04", strength=5),
    ], points=(60, 40), queue=[BuildItem(B, "tank", "r04", 2)], turn=4, date="1918-05")
    orders = {
        A: orders_for(state, game_map, A, {
            "unit_orders": [{"unit_ids": ["u1", "u2"], "action": "move", "target": "r03"}],
            "builds": [{"unit_type": "infantry", "region": "r01", "count": 2}],
            "commentary": "attack"}),
        B: orders_for(state, game_map, B, moves((["u5"], "r05"))),
    }
    before = snapshot(state)
    orders_before = copy.deepcopy(orders)

    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)

    assert isinstance(result, TurnResult)
    assert snapshot(state) == before
    assert orders == orders_before
    assert result.state is not state
    assert result.state.turn == 5 and state.turn == 4
    assert "battle" in types(result.events)          # the scenario really did something
    assert "unit_built" in types(result.events)
    # Nothing in the new state is shared with the input or with the orders.
    for uid, unit in result.state.units.items():
        if uid in state.units:
            assert unit is not state.units[uid]
            assert unit.order is not state.units[uid].order
        for valid in orders.values():
            assert all(unit.order is not order for order in valid.unit_orders.values())
    assert all(item is not old for item in result.state.build_queue
               for old in state.build_queue)


def test_a_finished_game_cannot_be_resolved():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01")])
    state.status = "finished"
    with pytest.raises(ValueError, match="finished"):
        resolve_turn(state, game_map, CALM, SETTINGS, {A: None, B: None})


def test_orders_that_do_not_fit_the_state_raise():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")],
                       points=(5, 5))
    with pytest.raises(ValueError, match="unknown nation"):
        resolve_turn(state, game_map, CALM, SETTINGS, {"nowhere": ValidOrders()})
    with pytest.raises(ValueError, match="u9"):
        resolve_turn(state, game_map, CALM, SETTINGS,
                     {A: ValidOrders(unit_orders={"u9": UnitOrder("hold")})})
    with pytest.raises(ValueError, match="u2"):       # the enemy's unit
        resolve_turn(state, game_map, CALM, SETTINGS,
                     {A: ValidOrders(unit_orders={"u2": UnitOrder("hold")})})
    with pytest.raises(ValueError, match="cannot pay"):
        resolve_turn(state, game_map, CALM, SETTINGS,
                     {A: ValidOrders(builds=[("infantry", "r01")])})
    assert state.nations[A].production_points == 5


# ---------------------------------------------------------------------------
# Step 1: orders
# ---------------------------------------------------------------------------

def test_orders_are_applied_and_reported_per_nation_and_distinct_order():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r01"), U("u2", A, "infantry", "r01"),
        U("u3", A, "artillery", "r02"),
        U("u4", B, "infantry", "r05"), U("u5", B, "cavalry", "r03"),
    ])
    orders = {
        A: orders_for(state, game_map, A, {
            "unit_orders": [
                {"unit_ids": ["u3"], "action": "move", "target": "r01"},
                {"unit_ids": ["u2", "u1"], "action": "hold", "target": None},
            ],
            "builds": [{"unit_type": "infantry", "region": "r01", "count": 2}],
            "commentary": ""}),
        B: orders_for(state, game_map, B, {
            "unit_orders": [
                {"unit_ids": ["u5"], "action": "move", "target": "r05"},
                {"unit_ids": ["u4"], "action": "move", "target": "r03"},
            ],
            "builds": [{"unit_type": "cavalry", "region": "r04", "count": 1}],
            "commentary": ""}),
    }
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)

    assert result.events[:7] == [
        {"type": "order_set", "nation": A, "units": ["u1", "u2"], "order": {"type": "hold"}},
        {"type": "order_set", "nation": A, "units": ["u3"],
         "order": {"type": "move", "target": "r01"}},
        {"type": "build_started", "nation": A, "unit_type": "infantry", "region": "r01",
         "cost": 10},
        {"type": "build_started", "nation": A, "unit_type": "infantry", "region": "r01",
         "cost": 10},
        {"type": "order_set", "nation": B, "units": ["u4"],
         "order": {"type": "move", "target": "r03"}},
        {"type": "order_set", "nation": B, "units": ["u5"],
         "order": {"type": "move", "target": "r05"}},
        {"type": "build_started", "nation": B, "unit_type": "cavalry", "region": "r04",
         "cost": 12},
    ]
    assert "order_set" not in types(result.events[7:])
    assert "build_started" not in types(result.events[7:])

    after = result.state
    # u4 is two regions from its target: it moved one and keeps marching.
    assert after.units["u4"].region == "r04"
    assert after.units["u4"].order == UnitOrder("move", "r03")
    # The others arrived, so their orders completed.
    assert after.units["u3"].region == "r01" and after.units["u3"].order == UnitOrder("hold")
    assert after.units["u5"].region == "r05" and after.units["u5"].order == UnitOrder("hold")


def test_order_set_units_are_in_numeric_id_order():
    game_map = line_map()
    state = make_state(game_map, [U("u10", A, "infantry", "r01"), U("u2", A, "infantry", "r02"),
                                  U("u11", B, "infantry", "r04")])
    orders = {A: orders_for(state, game_map, A, moves((["u10"], "r02"), (["u2"], "r01")))}
    # Give both the same order to put them in one event.
    orders[A].unit_orders = {"u10": UnitOrder("hold"), "u2": UnitOrder("hold")}
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    assert of_type(result.events, "order_set") == [
        {"type": "order_set", "nation": A, "units": ["u2", "u10"], "order": {"type": "hold"}}]


def test_an_order_that_restates_the_standing_order_is_still_reported():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")])
    orders = {A: ValidOrders(unit_orders={"u1": UnitOrder("hold")})}
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    assert of_type(result.events, "order_set") == [
        {"type": "order_set", "nation": A, "units": ["u1"], "order": {"type": "hold"}}]


def test_builds_are_paid_in_full_one_queue_item_and_event_per_unit():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r02"), U("u2", B, "infantry", "r04")],
                       points=(70, 20))
    orders = {A: orders_for(state, game_map, A,
                            builds(("artillery", "r01", 2), ("tank", "r01", 1)))}
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)

    assert of_type(result.events, "build_started") == [
        {"type": "build_started", "nation": A, "unit_type": "artillery", "region": "r01",
         "cost": 18},
        {"type": "build_started", "nation": A, "unit_type": "artillery", "region": "r01",
         "cost": 18},
        {"type": "build_started", "nation": A, "unit_type": "tank", "region": "r01", "cost": 30},
    ]
    # Paid 66 of 70, then earned 8. Each item has counted down once already.
    assert result.state.nations[A].production_points == 70 - 66 + 8
    assert result.state.build_queue == [
        BuildItem(A, "artillery", "r01", 1), BuildItem(A, "artillery", "r01", 1),
        BuildItem(A, "tank", "r01", 2)]
    assert result.state.nations[B].production_points == 20 + 9


def test_missed_deadline_leaves_standing_orders_marching_and_builds_nothing():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r03"),
                                  U("u2", B, "infantry", "r05")])
    first = resolve_turn(state, game_map, CALM, SETTINGS, {A: None, B: None})
    assert types(first.events) == ["move", "income", "income"]
    assert first.state.units["u1"].region == "r02"
    assert first.state.units["u1"].order == UnitOrder("move", "r03")
    assert first.state.build_queue == []
    assert first.state.nations[A].production_points == 20 + 8

    # A nation left out of the dict is the same as None.
    second = resolve_turn(first.state, game_map, CALM, SETTINGS, {})
    assert types(second.events) == ["move", "capture", "income", "income"]
    assert second.state.units["u1"].region == "r03"
    assert second.state.units["u1"].order == UnitOrder("hold")
    assert second.state.owners["r03"] == A


# ---------------------------------------------------------------------------
# Step 2: movement
# ---------------------------------------------------------------------------

def test_movement_uses_the_generator_for_the_new_turn():
    game_map = line_map()
    catalog = load_default_catalog()                  # with its random spread
    settings = Settings(seed=1234)
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"), U("u2", A, "artillery", "r02", move="r03"),
        U("u3", B, "infantry", "r03"), U("u4", B, "infantry", "r04"),
    ], turn=8, date="1918-09")
    expected_state, expected_events, _ = movement_only(state, game_map, catalog, settings)

    result = resolve_turn(state, game_map, catalog, settings, {})
    movement = [e for e in result.events if e["type"] != "income"]
    assert movement == expected_events
    assert of_type(movement, "battle")
    # Battle losses depend on the generator: another seed or turn gives others.
    other = movement_only(state, game_map, catalog, Settings(seed=1235))[1]
    assert of_type(other, "battle")[0]["losses"] != of_type(movement, "battle")[0]["losses"]
    for uid, unit in expected_state.units.items():
        assert result.state.units[uid].region == unit.region


def test_events_come_in_step_order():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "tank", "r02"), U("u2", A, "tank", "r02"), U("u3", A, "tank", "r02"),
        U("u4", B, "infantry", "r03", strength=4),
    ], points=(30, 30))
    orders = {
        A: orders_for(state, game_map, A, {
            "unit_orders": [{"unit_ids": ["u1", "u2", "u3"], "action": "move", "target": "r03"}],
            "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}],
            "commentary": ""}),
        B: orders_for(state, game_map, B, builds(("infantry", "r04", 1))),
    }
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    assert types(result.events) == [
        "order_set", "build_started",            # step 1, Ardenia
        "build_started",                         # step 1, Valmark
        "battle", "unit_destroyed",              # step 2
        "move", "move", "move", "capture",
        "unit_built", "unit_built",              # step 4
        "income", "income",                      # step 5
    ]
    assert all("type" in event for event in result.events)


# ---------------------------------------------------------------------------
# Step 3: recovery
# ---------------------------------------------------------------------------

def test_units_at_rest_on_their_own_land_recover_up_to_their_maximum():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r01", strength=6.0),
        U("u2", A, "infantry", "r01", strength=9.5),
        U("u3", A, "tank", "r02"),
        U("u4", B, "cavalry", "r05", strength=3.3),
        U("u5", B, "artillery", "r04", strength=0.1),
    ])
    after = resolve_turn(state, game_map, CALM, SETTINGS, {}).state
    assert after.units["u1"].strength == 7.0
    assert after.units["u2"].strength == 10.0
    assert after.units["u3"].strength == 12.0
    assert after.units["u4"].strength == 4.3
    assert after.units["u5"].strength == 1.1
    assert all(isinstance(unit.strength, float) for unit in after.units.values())


def test_recovery_amount_comes_from_the_catalog():
    game_map = line_map()
    catalog = catalog_with(random_spread=0.0, recovery_per_turn=2.5)
    state = make_state(game_map, [U("u1", A, "infantry", "r01", strength=6.0),
                                  U("u2", A, "infantry", "r01", strength=9.0),
                                  U("u3", B, "infantry", "r04", strength=1.2)])
    after = resolve_turn(state, game_map, catalog, SETTINGS, {}).state
    assert [after.units[uid].strength for uid in ("u1", "u2", "u3")] == [8.5, 10.0, 3.7]

    none = catalog_with(random_spread=0.0, recovery_per_turn=0)
    after = resolve_turn(state, game_map, none, SETTINGS, {}).state
    assert [after.units[uid].strength for uid in ("u1", "u2", "u3")] == [6.0, 9.0, 1.2]


def test_units_that_fought_do_not_recover():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r02", move="r03"),     # attacks and is held
        U("u2", A, "infantry", "r02", strength=5.0),   # watches
        U("u3", B, "infantry", "r03"),                 # defends
        U("u4", B, "infantry", "r04", strength=5.0),   # watches
    ])
    fought_state, events, fought = movement_only(state, game_map)
    assert fought == {"u1", "u3"}
    assert of_type(events, "battle")[0]["result"] == "defender_held"

    after = resolve_turn(state, game_map, CALM, SETTINGS, {}).state
    for uid in ("u1", "u3"):
        assert after.units[uid].strength == fought_state.units[uid].strength < 10.0
    assert after.units["u2"].strength == 6.0
    assert after.units["u4"].strength == 6.0


def test_a_beaten_defender_that_retreats_does_not_recover():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r03"), U("u2", A, "tank", "r02", move="r03"),
        U("u3", A, "tank", "r02", move="r03"),
        U("u4", B, "infantry", "r03"),
    ])
    fought_state, events, fought = movement_only(state, game_map)
    assert types(events) == ["battle", "move", "move", "move", "capture", "retreat"]
    assert "u4" in fought

    after = resolve_turn(state, game_map, CALM, SETTINGS, {}).state
    assert after.units["u4"].region == "r04"
    assert after.units["u4"].strength == fought_state.units["u4"].strength < 10.0


def test_a_unit_that_moved_without_fighting_recovers_on_land_it_just_took():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "cavalry", "r02", move="r03", strength=5.0),
                                  U("u2", B, "infantry", "r05")])
    result = resolve_turn(state, game_map, CALM, SETTINGS, {})
    assert of_type(result.events, "capture")
    assert result.state.owners["r03"] == A
    assert result.state.units["u1"].strength == 6.0


def test_a_unit_not_on_its_own_land_does_not_recover():
    # A state the movement rules never leave behind, built by hand to pin the
    # rule down: u1 stands in a region the enemy owns.
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r03", strength=5.0),
                                  U("u2", A, "infantry", "r02", strength=5.0),
                                  U("u3", B, "infantry", "r05")])
    assert state.owners["r03"] == B
    after = resolve_turn(state, game_map, CALM, SETTINGS, {}).state
    assert after.units["u1"].strength == 5.0
    assert after.units["u2"].strength == 6.0


# ---------------------------------------------------------------------------
# Step 4: production
# ---------------------------------------------------------------------------

def test_build_timing_worked_example():
    """Section 5 step 4: infantry ordered for turn 3 is on the map in state 3
    and can be given orders for turn 4; a tank ordered for turn 3 is on the
    map in state 5."""
    game_map = line_map()
    state2 = make_state(game_map, [U("u1", A, "infantry", "r02"), U("u2", B, "infantry", "r04")],
                        points=(100, 20), turn=2, date="1918-03")
    orders = {A: orders_for(state2, game_map, A,
                            builds(("infantry", "r01", 1), ("tank", "r01", 1)))}

    turn3 = resolve_turn(state2, game_map, CALM, SETTINGS, orders)
    state3 = turn3.state
    assert state3.turn == 3
    assert of_type(turn3.events, "unit_built") == [
        {"type": "unit_built", "unit": "u3", "nation": A, "unit_type": "infantry",
         "region": "r01"}]
    assert state3.units["u3"] == Unit("u3", A, "infantry", "r01", 10.0, UnitOrder("hold"))
    assert state3.build_queue == [BuildItem(A, "tank", "r01", 2)]
    assert state3.next_unit_seq == 4
    assert state3.nations[A].production_points == 100 - 40 + 8

    # The new infantry takes orders for turn 4.
    valid, rejections = validate_orders(state3, game_map, CALM, SETTINGS, A,
                                        moves((["u3"], "r02")))
    assert rejections == [] and valid.unit_orders == {"u3": UnitOrder("move", "r02")}

    turn4 = resolve_turn(state3, game_map, CALM, SETTINGS, {A: valid})
    state4 = turn4.state
    assert state4.turn == 4
    assert state4.units["u3"].region == "r02"
    assert state4.build_queue == [BuildItem(A, "tank", "r01", 1)]
    assert of_type(turn4.events, "unit_built") == []
    assert all(unit.type != "tank" for unit in state4.units.values())

    turn5 = resolve_turn(state4, game_map, CALM, SETTINGS, {})
    state5 = turn5.state
    assert state5.turn == 5
    assert of_type(turn5.events, "unit_built") == [
        {"type": "unit_built", "unit": "u4", "nation": A, "unit_type": "tank", "region": "r01"}]
    assert state5.units["u4"] == Unit("u4", A, "tank", "r01", 12.0, UnitOrder("hold"))
    assert state5.build_queue == []
    assert state5.next_unit_seq == 5


def test_a_build_waits_while_its_city_is_at_capacity():
    game_map = line_map(r01_capacity=2)
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", A, "infantry", "r01"),
                                  U("u3", B, "infantry", "r04")], points=(50, 20))
    delayed = {"type": "build_delayed", "nation": A, "unit_type": "infantry", "region": "r01",
               "reason": "capacity"}

    first = resolve_turn(state, game_map, CALM, SETTINGS,
                         {A: orders_for(state, game_map, A, builds(("infantry", "r01", 1)))})
    assert of_type(first.events, "unit_built", "build_delayed") == [delayed]
    assert first.state.build_queue == [BuildItem(A, "infantry", "r01", 0)]
    assert len(first.state.units) == 3
    assert first.state.nations[A].production_points == 50 - 10 + 8   # paid once, no refund

    second = resolve_turn(first.state, game_map, CALM, SETTINGS, {})
    assert of_type(second.events, "unit_built", "build_delayed") == [delayed]
    assert second.state.build_queue == [BuildItem(A, "infantry", "r01", 0)]
    assert second.state.nations[A].production_points == 48 + 8

    # A unit marches out during movement, so the city has room at production.
    leave = orders_for(second.state, game_map, A, moves((["u1"], "r02")))
    third = resolve_turn(second.state, game_map, CALM, SETTINGS, {A: leave})
    assert of_type(third.events, "unit_built", "build_delayed") == [
        {"type": "unit_built", "unit": "u4", "nation": A, "unit_type": "infantry",
         "region": "r01"}]
    assert third.state.build_queue == []
    assert sorted(u.id for u in third.state.units_in("r01")) == ["u2", "u4"]


def test_a_full_city_fills_to_capacity_and_does_not_hold_up_other_cities():
    game_map = line_map(r01_capacity=2, r02_city=True)
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")],
                       points=(50, 20))
    orders = {A: orders_for(state, game_map, A,
                            builds(("infantry", "r01", 2), ("cavalry", "r02", 1)))}
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    assert of_type(result.events, "unit_built", "build_delayed") == [
        {"type": "unit_built", "unit": "u3", "nation": A, "unit_type": "infantry",
         "region": "r01"},
        {"type": "build_delayed", "nation": A, "unit_type": "infantry", "region": "r01",
         "reason": "capacity"},
        {"type": "unit_built", "unit": "u4", "nation": A, "unit_type": "cavalry",
         "region": "r02"},
    ]
    assert result.state.build_queue == [BuildItem(A, "infantry", "r01", 0)]
    assert len(result.state.units_in("r01", A)) == game_map.regions["r01"].capacity


def test_builds_are_lost_when_the_city_is_lost_whatever_their_countdown():
    game_map = line_map(r02_city=True)
    state = make_state(
        game_map,
        [U("u1", B, "cavalry", "r03")],
        points=(30, 20),
        queue=[BuildItem(A, "tank", "r02", 3), BuildItem(A, "infantry", "r02", 0)])
    orders = {
        A: orders_for(state, game_map, A, builds(("infantry", "r02", 1), ("infantry", "r01", 1))),
        B: orders_for(state, game_map, B, moves((["u1"], "r02"))),
    }
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)

    assert result.state.owners["r02"] == B
    assert of_type(result.events, "build_lost", "unit_built", "build_delayed") == [
        {"type": "build_lost", "nation": A, "unit_type": "tank", "region": "r02"},
        {"type": "build_lost", "nation": A, "unit_type": "infantry", "region": "r02"},
        {"type": "build_lost", "nation": A, "unit_type": "infantry", "region": "r02"},
        {"type": "unit_built", "unit": "u2", "nation": A, "unit_type": "infantry",
         "region": "r01"},
    ]
    assert result.state.build_queue == []
    # 20 paid this turn, nothing refunded; income is now r01 alone.
    assert result.state.nations[A].production_points == 30 - 20 + 6
    assert result.state.nations[A].income == 6


def test_new_units_get_fresh_ids_even_after_losses():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "tank", "r02", move="r03"), U("u2", A, "tank", "r02", move="r03"),
        U("u3", A, "tank", "r02", move="r03"),
        U("u4", B, "infantry", "r03", strength=1.0),      # will be destroyed
    ], points=(20, 20))
    orders = {B: orders_for(state, game_map, B, builds(("infantry", "r04", 1)))}
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    assert "u4" not in result.state.units
    assert of_type(result.events, "unit_destroyed")[0]["unit"] == "u4"
    assert of_type(result.events, "unit_built")[0]["unit"] == "u5"
    assert result.state.next_unit_seq == 6


# ---------------------------------------------------------------------------
# Step 5: income
# ---------------------------------------------------------------------------

def test_income_is_the_production_of_the_regions_held():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")],
                       points=(3, 40))
    result = resolve_turn(state, game_map, CALM, SETTINGS, {})
    assert result.events == [{"type": "income", "nation": A, "amount": 8},
                             {"type": "income", "nation": B, "amount": 9}]
    assert result.state.nations[A] == NationState(production_points=11, income=8)
    assert result.state.nations[B] == NationState(production_points=49, income=9)


def test_income_follows_this_turns_captures():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "cavalry", "r02", move="r03"),
                                  U("u2", B, "infantry", "r05")])
    result = resolve_turn(state, game_map, CALM, SETTINGS, {})
    assert of_type(result.events, "income") == [{"type": "income", "nation": A, "amount": 11},
                                                {"type": "income", "nation": B, "amount": 6}]
    assert result.state.nations[A].production_points == 31
    assert result.state.nations[B].production_points == 26


# ---------------------------------------------------------------------------
# Steps 6 and 7: victory and the advance
# ---------------------------------------------------------------------------

def test_an_ordinary_turn_advances_turn_and_date_and_stays_running():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")],
                       turn=11, date="1918-12")
    result = resolve_turn(state, game_map, CALM, SETTINGS, {})
    assert (result.state.turn, result.state.date) == (12, "1919-01")
    assert result.state.status == "running" and result.state.outcome is None
    assert "game_over" not in types(result.events)

    quarterly = Settings(seed=7, months_per_turn=3)
    result = resolve_turn(state, game_map, CALM, quarterly, {})
    assert (result.state.turn, result.state.date) == (12, "1919-03")


def test_capital_capture_wins_and_the_final_turn_still_advances():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "tank", "r02"), U("u2", B, "infantry", "r05")],
                       turn=6, date="1918-07")
    orders = {A: orders_for(state, game_map, A, moves((["u1"], "r04")))}
    result = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    after = result.state

    outcome = {
        "type": "capital_capture", "winner": A, "turn": 7,
        "strength": {
            A: {"units": 1, "total_strength": 12.0, "regions": 4, "production_points": 36},
            B: {"units": 1, "total_strength": 10.0, "regions": 1, "production_points": 21},
        },
    }
    assert types(result.events) == ["order_set", "move", "capture", "move", "capture",
                                    "income", "income", "game_over"]
    assert result.events[-1] == {"type": "game_over", "outcome": outcome}
    assert after.outcome == outcome
    assert after.outcome is not result.events[-1]["outcome"]
    assert after.status == "finished"
    assert (after.turn, after.date) == (7, "1918-08")
    assert after.owners["r04"] == A
    # Every step ran on the final turn: income was paid before the game ended.
    assert after.nations[A].production_points == 36
    assert json.loads(json.dumps(after.to_dict()))["outcome"] == outcome

    with pytest.raises(ValueError):
        resolve_turn(after, game_map, CALM, SETTINGS, {})


def test_the_other_side_can_win_too():
    game_map = line_map()
    # Three tanks next to a nearly dead garrison, on land already taken.
    state = make_state(
        game_map,
        [U("u1", A, "infantry", "r01", strength=0.2), U("u2", B, "cavalry", "r03"),
         U("u3", B, "tank", "r02", move="r01"), U("u4", B, "tank", "r02", move="r01"),
         U("u5", B, "tank", "r02", move="r01")],
        owners={"r01": A, "r02": B, "r03": B, "r04": B, "r05": B})
    result = resolve_turn(state, game_map, CALM, SETTINGS, {})
    assert result.state.outcome["type"] == "capital_capture"
    assert result.state.outcome["winner"] == B
    assert result.state.outcome["strength"][A] == {
        "units": 0, "total_strength": 0.0, "regions": 0, "production_points": 20}
    assert isinstance(result.state.outcome["strength"][A]["total_strength"], float)


def test_both_capitals_falling_in_one_turn_is_a_draw():
    game_map = ring_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r04"),
                                  U("u2", B, "infantry", "r03", move="r01")])
    result = resolve_turn(state, game_map, CALM, SETTINGS, {})
    after = result.state
    assert after.owners == {"r01": B, "r02": A, "r03": B, "r04": A}
    assert after.status == "finished"
    assert after.outcome["type"] == "mutual_capture"
    assert after.outcome["winner"] is None
    assert after.outcome["turn"] == 1
    assert set(after.outcome["strength"]) == {A, B}
    assert result.events[-1] == {"type": "game_over", "outcome": after.outcome}
    assert (after.turn, after.date) == (1, "1918-02")


def test_the_era_ends_in_a_draw_at_max_turns():
    game_map = line_map()
    settings = Settings(seed=7, max_turns=3)
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")],
                       points=(0, 5), turn=1, date="1918-02")

    second = resolve_turn(state, game_map, CALM, settings, {})
    assert second.state.turn == 2 and second.state.status == "running"
    assert second.state.outcome is None

    third = resolve_turn(second.state, game_map, CALM, settings, {})
    after = third.state
    assert after.status == "finished"
    assert after.outcome == {
        "type": "era_end", "winner": None, "turn": 3,
        "strength": {
            A: {"units": 1, "total_strength": 10.0, "regions": 2, "production_points": 16},
            B: {"units": 1, "total_strength": 10.0, "regions": 3, "production_points": 23},
        },
    }
    assert third.events[-1] == {"type": "game_over", "outcome": after.outcome}
    assert (after.turn, after.date) == (3, "1918-04")


def test_a_capital_taken_on_the_last_turn_is_a_win_not_an_era_end():
    game_map = line_map()
    settings = Settings(seed=7, max_turns=5)
    state = make_state(game_map, [U("u1", A, "tank", "r02", move="r04"),
                                  U("u2", B, "infantry", "r05")], turn=4, date="1918-05")
    after = resolve_turn(state, game_map, CALM, settings, {}).state
    assert after.outcome["type"] == "capital_capture"
    assert after.outcome["winner"] == A
    assert after.outcome["turn"] == 5


# ---------------------------------------------------------------------------
# Event shapes against the hand-made fixture the viewer was built on
# ---------------------------------------------------------------------------

def fixture_event_keys() -> dict[str, set[str]]:
    keys: dict[str, set[str]] = {}
    for path in sorted((FIXTURE / "turns").glob("turn_*.json")):
        for event in json.loads(path.read_text(encoding="utf-8"))["record"]["events"]:
            keys.setdefault(event["type"], set(event))
    return keys


def test_events_written_by_resolve_have_the_fixtures_fields():
    wanted = fixture_event_keys()
    game_map = line_map(r01_capacity=1, r02_city=True)
    state = make_state(
        game_map,
        [U("u1", A, "infantry", "r01"), U("u2", B, "cavalry", "r03"),
         U("u3", B, "tank", "r04")],
        points=(60, 60), queue=[BuildItem(A, "tank", "r02", 3)], turn=58, date="1922-11")
    settings = Settings(seed=7, max_turns=59)
    orders = {
        A: orders_for(state, game_map, A, builds(("infantry", "r01", 1)), settings=settings),
        B: orders_for(state, game_map, B, {
            "unit_orders": [{"unit_ids": ["u2"], "action": "move", "target": "r02"}],
            "builds": [{"unit_type": "infantry", "region": "r04", "count": 1}],
            "commentary": ""}, settings=settings),
    }
    result = resolve_turn(state, game_map, CALM, settings, orders)
    seen = {}
    for event in result.events:
        seen.setdefault(event["type"], set(event))
    for event_type in ("order_set", "build_started", "unit_built", "build_delayed",
                       "build_lost", "income", "game_over"):
        assert seen[event_type] == wanted[event_type], event_type
    assert set(result.state.outcome) == set(wanted_outcome_keys())
    for nation in (A, B):
        assert set(result.state.outcome["strength"][nation]) == {
            "units", "total_strength", "regions", "production_points"}


def wanted_outcome_keys() -> set[str]:
    final = json.loads((FIXTURE / "turns" / "turn_0005.json").read_text(encoding="utf-8"))
    return set(final["state"]["outcome"])


# ---------------------------------------------------------------------------
# Phase 2: recon is paid in step 1 (contracts 5 step 1, 7.3)
# ---------------------------------------------------------------------------

FOG_SETTINGS = Settings(seed=7, fog=True)


def test_recon_is_paid_after_builds_and_reported_in_order():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", B, "infantry", "r04")],
                       points=(30, 30))
    raw_a = {"unit_orders": [{"unit_ids": ["u1"], "action": "move", "target": "r02"}],
             "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}],
             "recon": [{"region": "r05"}]}
    raw_b = {"builds": [{"unit_type": "infantry", "region": "r04", "count": 1}],
             "recon": [{"region": "r02"}]}
    orders = {A: orders_for(state, game_map, A, raw_a, settings=FOG_SETTINGS),
              B: orders_for(state, game_map, B, raw_b, settings=FOG_SETTINGS)}
    result = resolve_turn(state, game_map, CALM, FOG_SETTINGS, orders)
    step1 = [event for event in result.events
             if event["type"] in ("order_set", "build_started", "recon")]
    assert step1 == [
        {"type": "order_set", "nation": A, "units": ["u1"],
         "order": {"type": "move", "target": "r02"}},
        {"type": "build_started", "nation": A, "unit_type": "infantry", "region": "r01",
         "cost": 10},
        {"type": "recon", "nation": A, "region": "r05", "cost": 8},
        {"type": "build_started", "nation": B, "unit_type": "infantry", "region": "r04",
         "cost": 10},
        {"type": "recon", "nation": B, "region": "r02", "cost": 8},
    ]
    assert result.events[:len(step1)] == step1        # all of step 1 comes first
    income = {e["nation"]: e["amount"] for e in of_type(result.events, "income")}
    assert result.state.nations[A].production_points == 30 - 10 - 8 + income[A]
    assert result.state.nations[B].production_points == 30 - 10 - 8 + income[B]
    assert state.nations[A].production_points == 30   # the input state is untouched


def test_recon_cost_comes_from_the_catalog_or_its_default():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01")], points=(20, 20))
    cheap = catalog_with(random_spread=0.0, recon_cost=3)
    valid = orders_for(state, game_map, A, {"recon": [{"region": "r04"}]}, catalog=cheap,
                       settings=FOG_SETTINGS)
    result = resolve_turn(state, game_map, cheap, FOG_SETTINGS, {A: valid})
    assert of_type(result.events, "recon") == [
        {"type": "recon", "nation": A, "region": "r04", "cost": 3}]

    bare = catalog_with(random_spread=0.0)
    del bare.rules["recon_cost"]
    result = resolve_turn(state, game_map, bare, FOG_SETTINGS,
                          {A: ValidOrders(recon=["r04"])})
    assert of_type(result.events, "recon")[0]["cost"] == 8


def test_a_missed_turn_flies_no_recon():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01")], points=(20, 20))
    result = resolve_turn(state, game_map, CALM, FOG_SETTINGS, {A: None, B: None})
    assert of_type(result.events, "recon") == []


def test_recon_that_does_not_fit_raises():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01")], points=(5, 20))
    with pytest.raises(ValueError, match="without fog"):
        resolve_turn(state, game_map, CALM, SETTINGS, {B: ValidOrders(recon=["r01"])})
    with pytest.raises(ValueError, match="cannot pay"):
        resolve_turn(state, game_map, CALM, FOG_SETTINGS, {A: ValidOrders(recon=["r04"])})
    with pytest.raises(ValueError, match="unknown region"):
        resolve_turn(state, game_map, CALM, FOG_SETTINGS, {B: ValidOrders(recon=["r99"])})
    with pytest.raises(ValueError, match="limit"):
        resolve_turn(state, game_map, CALM, FOG_SETTINGS,
                     {B: ValidOrders(recon=["r01", "r02"])})
    assert state.nations[A].production_points == 5


def test_fog_alone_changes_nothing_in_resolution():
    """The engine plays a fogged turn exactly like a fog-off one when no recon is flown."""
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03"),
                                  U("u2", B, "infantry", "r03")], points=(20, 20))
    orders = {A: ValidOrders(builds=[("infantry", "r01")]), B: None}
    plain = resolve_turn(state, game_map, CALM, SETTINGS, orders)
    fogged = resolve_turn(state, game_map, CALM, FOG_SETTINGS, orders)
    assert plain.events == fogged.events
    assert plain.state.to_dict() == fogged.state.to_dict()
