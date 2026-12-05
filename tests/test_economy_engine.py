"""Tests for the engine with the economy on (docs/contracts.md section 10.6):
builds paying men, constructions, rail moves, forts, capture effects,
recovery with men, the construction countdown and income.

Every scenario is a small hand-built map. Orders are built as ``ValidOrders``
directly (validation is tested in test_orders.py), so each one must fit the
state as validation would leave it.
"""

from __future__ import annotations

import json

import pytest

from frontlines.engine.combat import resolve_battle
from frontlines.engine.movement import run_movement_phase
from frontlines.engine.resolve import resolve_turn
from frontlines.model import (
    Catalog,
    ConstructionItem,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    Unit,
    UnitOrder,
    fort_multiplier,
    load_default_catalog,
    rng_for,
    unit_sort_key,
)
from frontlines.orders import ValidOrders

A, B = "ardenia", "valmark"


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


CALM = catalog_with(random_spread=0.0)
ECO = Settings(seed=7, economy=True)
OFF = Settings(seed=7)


# ---------------------------------------------------------------------------
# Hand-built maps and states
# ---------------------------------------------------------------------------

def make_map(rows: dict, edges, capitals, extra=None) -> GameMap:
    """``rows`` maps region id -> (owner, terrain, capacity, production, city);
    ``extra`` maps region id -> resources added to its production."""
    extra = extra or {}
    neighbors = {rid: [] for rid in rows}
    for x, y in edges:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain=terrain,
                    neighbors=sorted(neighbors[rid]),
                    resources={"production": production, **extra.get(rid, {})},
                    capacity=capacity, owner=owner, city=city)
        for rid, (owner, terrain, capacity, production, city) in rows.items()
    }
    game_map = GameMap(name="test", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", capitals[0]),
                                NationDef(B, "Valmark", "#3a6ea5", capitals[1])],
                       regions=regions)
    game_map.validate()
    return game_map


def line_map(r04_capacity: int = 3, extra=None) -> GameMap:
    """r01 - r02 - r03 - r04 - r05 - r06. Ardenia holds r01 (capital) to r04,
    Valmark r05 and r06 (capital). Production 11 against 8; men with the
    default rules 6 against 4."""
    return make_map({
        "r01": (A, "urban", 4, 6, True),
        "r02": (A, "plains", 3, 2, False),
        "r03": (A, "plains", 3, 2, False),
        "r04": (A, "plains", r04_capacity, 1, False),
        "r05": (B, "plains", 3, 3, False),
        "r06": (B, "urban", 4, 5, True),
    }, [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r04", "r05"), ("r05", "r06")],
        ("r01", "r06"), extra)


def front_map() -> GameMap:
    """r01 - r02 | r03 - r04: Ardenia holds r01 (capital) and r02, Valmark r03
    and r04 (capital)."""
    return make_map({
        "r01": (A, "urban", 4, 6, True),
        "r02": (A, "plains", 3, 2, False),
        "r03": (B, "plains", 3, 3, False),
        "r04": (B, "urban", 4, 5, True),
    }, [("r01", "r02"), ("r02", "r03"), ("r03", "r04")], ("r01", "r04"))


def U(uid, nation, unit_type, region, move=None, strength=None) -> Unit:
    if strength is None:
        strength = CALM.units[unit_type].max_strength
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)


def make_state(game_map: GameMap, units, points=(100, 100), manpower=(60, 60),
               buildings=None, construction=(), owners=None, economy=True) -> GameState:
    units = {unit.id: unit for unit in sorted(units, key=lambda u: unit_sort_key(u.id))}
    seq = max((unit_sort_key(uid) for uid in units), default=0) + 1
    if economy:
        nations = {A: NationState(points[0], manpower=manpower[0], manpower_income=0),
                   B: NationState(points[1], manpower=manpower[1], manpower_income=0)}
    else:
        nations = {A: NationState(points[0]), B: NationState(points[1])}
    return GameState(
        turn=0, date="1918-01", status="running", outcome=None, nations=nations,
        owners=dict(owners) if owners else {rid: game_map.regions[rid].owner
                                            for rid in sorted(game_map.regions)},
        units=units, build_queue=[], next_unit_seq=seq, economy=economy,
        buildings={rid: dict(kinds) for rid, kinds in (buildings or {}).items()},
        construction_queue=list(construction),
    )


def of_type(events, *types) -> list[dict]:
    return [event for event in events if event["type"] in types]


def types(events) -> list[str]:
    return [event["type"] for event in events]


def snapshot(state: GameState) -> str:
    return json.dumps(state.to_dict(), sort_keys=True)


def move_orders(target, *unit_ids) -> ValidOrders:
    return ValidOrders(unit_orders={uid: UnitOrder("move", target) for uid in unit_ids})


RAILS = {rid: {"rail": 1} for rid in ("r01", "r02", "r03", "r04")}


# ---------------------------------------------------------------------------
# Step 1: builds pay men, constructions are paid and queued
# ---------------------------------------------------------------------------

def test_a_build_pays_its_men_with_its_points():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r02")], points=(30, 30),
                       manpower=(25, 60))
    orders = {A: ValidOrders(builds=[("infantry", "r01"), ("infantry", "r01")]), B: None}
    result = resolve_turn(state, game_map, CALM, ECO, orders)

    started = of_type(result.events, "build_started")
    assert started == [
        {"type": "build_started", "nation": A, "unit_type": "infantry", "region": "r01",
         "cost": 10, "manpower": 10},
    ] * 2
    assert list(started[0]) == ["type", "nation", "unit_type", "region", "cost", "manpower"]
    nation = result.state.nations[A]
    assert nation.manpower == 25 - 20 + 6
    assert nation.manpower_income == 6
    assert nation.production_points == 30 - 20 + 11
    assert state.nations[A].manpower == 25                 # the input is untouched


def test_a_build_the_nation_cannot_man_raises():
    game_map = line_map()
    state = make_state(game_map, [], points=(100, 100), manpower=(15, 60))
    before = snapshot(state)
    with pytest.raises(ValueError, match="men"):
        resolve_turn(state, game_map, CALM, ECO,
                     {A: ValidOrders(builds=[("infantry", "r01"), ("infantry", "r01")])})
    assert snapshot(state) == before


def test_no_unit_cap_applies_with_the_economy_on():
    game_map = line_map()
    settings = Settings(seed=7, economy=True, unit_cap=1)
    state = make_state(game_map, [U("u1", A, "infantry", "r02"), U("u2", A, "infantry", "r03")])
    result = resolve_turn(state, game_map, CALM, settings,
                          {A: ValidOrders(builds=[("infantry", "r01")])})
    assert len(of_type(result.events, "unit_built")) == 1
    assert len(result.state.units_of(A)) == 3


def test_constructions_are_paid_after_recon_and_queued_in_order():
    game_map = line_map()
    settings = Settings(seed=7, economy=True, fog=True)
    state = make_state(game_map, [U("u1", A, "infantry", "r02"), U("u2", B, "infantry", "r05")])
    orders = {
        A: ValidOrders(unit_orders={"u1": UnitOrder("hold")}, builds=[("infantry", "r01")],
                       recon=["r05"], construct=[("fort", "r02"), ("rail", "r03")]),
        B: ValidOrders(construct=[("factory", "r06")]),
    }
    result = resolve_turn(state, game_map, CALM, settings, orders)

    recon_cost = int(CALM.rule("recon_cost"))
    assert result.events[:6] == [
        {"type": "order_set", "nation": A, "units": ["u1"], "order": {"type": "hold"}},
        {"type": "build_started", "nation": A, "unit_type": "infantry", "region": "r01",
         "cost": 10, "manpower": 10},
        {"type": "recon", "nation": A, "region": "r05", "cost": recon_cost},
        {"type": "construction_started", "nation": A, "building": "fort", "region": "r02",
         "cost": 20},
        {"type": "construction_started", "nation": A, "building": "rail", "region": "r03",
         "cost": 10},
        {"type": "construction_started", "nation": B, "building": "factory", "region": "r06",
         "cost": 40},
    ]
    assert "construction_started" not in types(result.events[6:])
    # Points: paid in step 1, then this turn's income.
    assert result.state.nations[A].production_points == 100 - 10 - recon_cost - 30 + 11
    assert result.state.nations[B].production_points == 100 - 40 + 8
    # The rail (1 turn) is done this turn; the others counted down once.
    assert result.state.construction_queue == [
        ConstructionItem(A, "fort", "r02", 1), ConstructionItem(B, "factory", "r06", 3)]
    assert result.state.buildings == {"r03": {"rail": 1}}


@pytest.mark.parametrize("construct, setup, match", [
    ([("castle", "r02")], {}, "unknown building"),
    ([("fort", "r05")], {}, "does not hold"),
    ([("fort", "r02")], {"queue": [ConstructionItem(A, "rail", "r02", 1)]}, "already has"),
    ([("fort", "r02"), ("rail", "r02")], {}, "already has"),
    ([("rail", "r02")], {"buildings": {"r02": {"rail": 1}}}, "highest level"),
    ([("factory", "r01")], {"points": 30}, "cannot pay"),
    ([("fort", "r02")], {"economy": False}, "without the economy"),
])
def test_constructions_that_do_not_fit_the_state_raise(construct, setup, match):
    game_map = line_map()
    economy = setup.get("economy", True)
    state = make_state(game_map, [], points=(setup.get("points", 100), 100),
                       buildings=setup.get("buildings"),
                       construction=setup.get("queue", ()), economy=economy)
    before = snapshot(state)
    with pytest.raises(ValueError, match=match):
        resolve_turn(state, game_map, CALM, ECO if economy else OFF,
                     {A: ValidOrders(construct=construct)})
    assert snapshot(state) == before


def test_settings_and_state_must_agree_on_the_economy():
    game_map = line_map()
    with pytest.raises(ValueError, match="economy"):
        resolve_turn(make_state(game_map, []), game_map, CALM, OFF, {})
    with pytest.raises(ValueError, match="economy"):
        resolve_turn(make_state(game_map, [], economy=False), game_map, CALM, ECO, {})


# ---------------------------------------------------------------------------
# Step 6: the construction countdown
# ---------------------------------------------------------------------------

def test_rail_is_done_the_turn_it_is_ordered_and_a_factory_after_four():
    game_map = line_map()
    state = make_state(game_map, [])
    orders = {A: ValidOrders(builds=[("infantry", "r01")],
                             construct=[("rail", "r02"), ("factory", "r01")])}
    result = resolve_turn(state, game_map, CALM, ECO, orders)

    done = {"type": "construction_done", "nation": A, "building": "rail", "region": "r02",
            "level": 1}
    assert of_type(result.events, "construction_done") == [done]
    order = types(result.events)
    # After the units are produced, before income.
    assert order.index("unit_built") < order.index("construction_done") < order.index("income")
    assert result.state.buildings == {"r02": {"rail": 1}}
    assert result.state.construction_queue == [ConstructionItem(A, "factory", "r01", 3)]

    current = result.state
    for turns_left in (2, 1):
        current = resolve_turn(current, game_map, CALM, ECO, {}).state
        assert current.construction_queue == [ConstructionItem(A, "factory", "r01", turns_left)]
    fourth = resolve_turn(current, game_map, CALM, ECO, {})
    assert of_type(fourth.events, "construction_done") == [
        {"type": "construction_done", "nation": A, "building": "factory", "region": "r01",
         "level": 1}]
    assert fourth.state.buildings == {"r01": {"factory": 1}, "r02": {"rail": 1}}
    assert fourth.state.construction_queue == []
    # Done before income, so the new factory already yields this turn.
    assert of_type(fourth.events, "income")[0]["amount"] == 11 + 2


def test_a_second_level_is_built_on_the_first():
    game_map = line_map()
    state = make_state(game_map, [], buildings={"r02": {"fort": 1}},
                       construction=[ConstructionItem(A, "fort", "r02", 1)])
    result = resolve_turn(state, game_map, CALM, ECO, {})
    assert of_type(result.events, "construction_done") == [
        {"type": "construction_done", "nation": A, "building": "fort", "region": "r02",
         "level": 2}]
    assert result.state.buildings == {"r02": {"fort": 2}}


# ---------------------------------------------------------------------------
# Step 7: income
# ---------------------------------------------------------------------------

def test_income_counts_factory_levels_and_men():
    game_map = line_map(extra={"r02": {"manpower": 5}, "r05": {"manpower": 0}})
    state = make_state(game_map, [], points=(10, 20), manpower=(1, 2), buildings={
        "r01": {"factory": 2}, "r02": {"factory": 1, "rail": 1}, "r03": {"fort": 2},
        "r05": {"factory": 1}})
    result = resolve_turn(state, game_map, CALM, ECO, {})

    assert of_type(result.events, "income") == [
        {"type": "income", "nation": A, "amount": 11 + 4 + 2, "manpower": 3 + 5 + 1 + 1},
        {"type": "income", "nation": B, "amount": 8 + 2, "manpower": 0 + 3},
    ]
    a, b = result.state.nations[A], result.state.nations[B]
    assert (a.production_points, a.income, a.manpower, a.manpower_income) == (27, 17, 11, 10)
    assert (b.production_points, b.income, b.manpower, b.manpower_income) == (30, 10, 5, 3)


# ---------------------------------------------------------------------------
# Step 3: recovery with men
# ---------------------------------------------------------------------------

def test_recovery_pays_men_per_strength_regained():
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r01", strength=6.5),
        U("u2", A, "infantry", "r02", strength=9.5),
        U("u3", A, "infantry", "r03"),
        U("u4", B, "infantry", "r06", strength=7.0),
    ], manpower=(5, 0))
    result = resolve_turn(state, game_map, CALM, ECO, {})

    units = result.state.units
    assert (units["u1"].strength, units["u2"].strength, units["u3"].strength) == (7.5, 10.0, 10.0)
    assert units["u4"].strength == 7.0                     # an empty pool pays for nothing
    # One event, for the nation that paid; after movement, before income.
    assert result.events[0] == {"type": "recovery", "nation": A, "strength": 1.5, "manpower": 2}
    assert types(result.events) == ["recovery", "income", "income"]
    assert result.state.nations[A].manpower == 5 - 2 + 6
    assert result.state.nations[B].manpower == 0 + 4


@pytest.mark.parametrize("pool, strengths, paid, regained", [
    # r = 3: a full 1.0 costs 3 men. With 2 the first unit regains 0.6 for 2.
    (2, (5.6, 5.0), 2, 0.6),
    # With 4 the first pays 3; the second regains 0.3 for the last man.
    (4, (6.0, 5.3), 4, 1.3),
])
def test_recovery_is_partial_when_the_pool_runs_dry(pool, strengths, paid, regained):
    game_map = line_map()
    catalog = catalog_with(random_spread=0.0, recovery_manpower_per_strength=3)
    state = make_state(game_map, [U("u1", A, "infantry", "r01", strength=5.0),
                                  U("u2", A, "infantry", "r02", strength=5.0)],
                       manpower=(pool, 0))
    result = resolve_turn(state, game_map, catalog, ECO, {})

    assert (result.state.units["u1"].strength, result.state.units["u2"].strength) == strengths
    assert of_type(result.events, "recovery") == [
        {"type": "recovery", "nation": A, "strength": regained, "manpower": paid}]
    # The pool went to exactly 0 before income refilled it.
    nation = result.state.nations[A]
    assert nation.manpower == nation.manpower_income == 6


def test_recovery_is_free_with_a_rate_of_zero():
    game_map = line_map()
    catalog = catalog_with(random_spread=0.0, recovery_manpower_per_strength=0)
    state = make_state(game_map, [U("u1", A, "infantry", "r01", strength=6.5),
                                  U("u2", A, "infantry", "r02", strength=9.5)],
                       manpower=(0, 0))
    result = resolve_turn(state, game_map, catalog, ECO, {})
    assert (result.state.units["u1"].strength, result.state.units["u2"].strength) == (7.5, 10.0)
    assert of_type(result.events, "recovery") == []        # nobody paid any men
    assert result.state.nations[A].manpower == 6


def test_recovery_pools_are_per_nation_in_unit_id_order():
    game_map = line_map()
    state = make_state(game_map, [U("u1", B, "infantry", "r06", strength=5.0),
                                  U("u2", A, "infantry", "r01", strength=5.0),
                                  U("u3", A, "infantry", "r02", strength=5.0)],
                       manpower=(1, 1))
    result = resolve_turn(state, game_map, CALM, ECO, {})
    units = result.state.units
    assert (units["u1"].strength, units["u2"].strength, units["u3"].strength) == (6.0, 6.0, 5.0)
    assert of_type(result.events, "recovery") == [
        {"type": "recovery", "nation": A, "strength": 1.0, "manpower": 1},
        {"type": "recovery", "nation": B, "strength": 1.0, "manpower": 1},
    ]


def test_recovery_event_follows_the_movement_events():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01", strength=5.0),
                                  U("u2", A, "infantry", "r02", move="r03")])
    result = resolve_turn(state, game_map, CALM, ECO, {})
    assert types(result.events) == ["move", "recovery", "income", "income"]


# ---------------------------------------------------------------------------
# Rail moves
# ---------------------------------------------------------------------------

def test_rail_moves_go_straight_to_the_target_and_become_hold():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01"), U("u2", A, "infantry", "r02"),
                                  U("u3", A, "infantry", "r01"), U("u4", B, "infantry", "r06")],
                       buildings=RAILS)
    result = resolve_turn(state, game_map, CALM, ECO,
                          {A: move_orders("r04", "u1", "u2", "u3")})

    assert result.events[:3] == [
        {"type": "order_set", "nation": A, "units": ["u1", "u2", "u3"],
         "order": {"type": "move", "target": "r04"}},
        {"type": "rail_move", "nation": A, "units": ["u1", "u3"], "from": "r01", "to": "r04"},
        {"type": "rail_move", "nation": A, "units": ["u2"], "from": "r02", "to": "r04"},
    ]
    assert of_type(result.events, "move", "move_blocked") == []
    for uid in ("u1", "u2", "u3"):
        unit = result.state.units[uid]
        assert unit.region == "r04" and unit.order == UnitOrder("hold")


def test_rail_moves_follow_standing_orders_after_a_missed_deadline():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r03")], buildings=RAILS)
    result = resolve_turn(state, game_map, CALM, ECO, {A: None, B: None})
    assert result.events[0] == {"type": "rail_move", "nation": A, "units": ["u1"],
                                "from": "r01", "to": "r03"}
    assert result.state.units["u1"].region == "r03"


def test_rail_move_blocked_by_capacity_moves_in_the_ticks():
    game_map = line_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r04"),
                                  U("u7", A, "infantry", "r04"), U("u8", A, "infantry", "r04"),
                                  U("u9", A, "infantry", "r04")], buildings=RAILS)
    result = resolve_turn(state, game_map, CALM, ECO, {})
    assert of_type(result.events, "rail_move") == []
    assert of_type(result.events, "move") == [
        {"type": "move", "unit": "u1", "nation": A, "from": "r01", "to": "r02", "tick": 1}]
    unit = result.state.units["u1"]
    assert unit.region == "r02" and unit.order == UnitOrder("move", "r04")


def test_rail_capacity_is_counted_at_that_moment():
    game_map = line_map()
    # r04 is full, but u1 leaves it by rail before u4 is considered.
    state = make_state(game_map, [U("u1", A, "infantry", "r04", move="r01"),
                                  U("u2", A, "infantry", "r04"), U("u3", A, "infantry", "r04"),
                                  U("u4", A, "infantry", "r01", move="r04")], buildings=RAILS)
    result = resolve_turn(state, game_map, CALM, ECO, {})
    assert of_type(result.events, "rail_move") == [
        {"type": "rail_move", "nation": A, "units": ["u1"], "from": "r04", "to": "r01"},
        {"type": "rail_move", "nation": A, "units": ["u4"], "from": "r01", "to": "r04"},
    ]


def test_rail_moves_per_turn_limits_each_nation():
    game_map = line_map()
    catalog = catalog_with(random_spread=0.0, rail_moves_per_turn=2)
    buildings = dict(RAILS, r05={"rail": 1}, r06={"rail": 1})
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move="r04"),
                                  U("u2", A, "infantry", "r01", move="r04"),
                                  U("u3", A, "infantry", "r01", move="r04"),
                                  U("u4", B, "infantry", "r06", move="r05")],
                       buildings=buildings)
    result = resolve_turn(state, game_map, catalog, ECO, {})
    assert of_type(result.events, "rail_move") == [
        {"type": "rail_move", "nation": A, "units": ["u1", "u2"], "from": "r01", "to": "r04"},
        {"type": "rail_move", "nation": B, "units": ["u4"], "from": "r06", "to": "r05"},
    ]
    # The third unit keeps its order and walks.
    unit = result.state.units["u3"]
    assert unit.region == "r02" and unit.order == UnitOrder("move", "r04")


@pytest.mark.parametrize("rails, owners, target", [
    (("r01", "r02", "r04"), {}, "r04"),               # a gap in the line
    (("r01", "r02", "r03"), {}, "r04"),               # the target has no rail
    (("r02", "r03", "r04"), {}, "r04"),               # the start has no rail
    (("r01", "r02", "r03", "r04"), {"r03": B}, "r04"),  # the route crosses enemy land
    (("r01", "r02", "r03", "r04", "r05"), {}, "r05"),   # the target is the enemy's
])
def test_rail_needs_railed_own_regions_all_the_way(rails, owners, target):
    game_map = line_map()
    all_owners = {rid: game_map.regions[rid].owner for rid in sorted(game_map.regions)}
    all_owners.update(owners)
    state = make_state(game_map, [U("u1", A, "infantry", "r01", move=target)],
                       buildings={rid: {"rail": 1} for rid in rails}, owners=all_owners)
    result = resolve_turn(state, game_map, CALM, ECO, {})
    assert of_type(result.events, "rail_move") == []
    unit = result.state.units["u1"]
    assert unit.region == "r02" and unit.order == UnitOrder("move", target)


# ---------------------------------------------------------------------------
# Forts in assaults
# ---------------------------------------------------------------------------

def _assault_state(buildings):
    game_map = front_map()
    state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03"),
                                  U("u2", A, "infantry", "r02", move="r03"),
                                  U("u3", B, "infantry", "r03")], buildings=buildings)
    return game_map, state


def test_an_assault_on_a_fort_multiplies_the_defence():
    game_map, state = _assault_state({"r03": {"fort": 2}})
    result = resolve_turn(state, game_map, CALM, ECO, {})
    battle = of_type(result.events, "battle")[0]

    # The same battle fought directly with the fort multiplier.
    fort = fort_multiplier(CALM, {"fort": 2})
    assert fort == pytest.approx(1.44)
    attackers = [U("u1", A, "infantry", "r02"), U("u2", A, "infantry", "r02")]
    defenders = [U("u3", B, "infantry", "r03")]
    expected = resolve_battle(attackers, defenders, game_map.regions["r03"], CALM,
                              rng_for(ECO.seed, 1, "movement"), "assault", 1,
                              fort_mult=fort)
    assert battle["losses"][A]["strength_lost"] == expected.strength_lost[A]
    assert battle["losses"][B]["strength_lost"] == expected.strength_lost[B]
    assert battle["rounds"] == expected.rounds

    # Without the fort the attackers lose less.
    game_map, bare = _assault_state({})
    bare_battle = of_type(resolve_turn(bare, game_map, CALM, ECO, {}).events, "battle")[0]
    assert battle["losses"][A]["strength_lost"] > bare_battle["losses"][A]["strength_lost"]


def test_a_clash_ignores_forts():
    game_map = front_map()

    def clash(buildings):
        state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03"),
                                      U("u2", B, "infantry", "r03", move="r02")],
                           buildings=buildings)
        events = resolve_turn(state, game_map, CALM, ECO, {}).events
        return [event for event in of_type(events, "battle") if event["kind"] == "clash"]

    forted = clash({"r02": {"fort": 2}, "r03": {"fort": 2}})
    assert len(forted) == 1
    assert forted == clash({})


# ---------------------------------------------------------------------------
# Capture effects
# ---------------------------------------------------------------------------

def _capture(buildings, construction=()):
    """A tank walks into empty r03 and captures it in tick 1."""
    game_map = front_map()
    state = make_state(game_map, [U("u1", A, "tank", "r02", move="r03"),
                                  U("u2", B, "infantry", "r04")],
                       buildings=buildings, construction=construction)
    return resolve_turn(state, game_map, CALM, ECO, {})


def test_a_capture_removes_the_construction_and_damages_buildings():
    result = _capture({"r03": {"factory": 2, "fort": 1, "rail": 1}},
                      [ConstructionItem(B, "fort", "r03", 2),
                       ConstructionItem(B, "factory", "r04", 3)])
    events = result.events
    index = types(events).index("capture")
    assert events[index] == {"type": "capture", "region": "r03", "from_owner": B,
                             "to_owner": A, "tick": 1,
                             "buildings_lost": {"factory": 1, "fort": 1}}
    assert events[index + 1] == {"type": "construction_lost", "nation": B,
                                 "building": "fort", "region": "r03"}
    assert result.state.buildings == {"r03": {"factory": 1, "rail": 1}}
    # The lost item never counts down; the other one does.
    assert result.state.construction_queue == [ConstructionItem(B, "factory", "r04", 2)]
    assert of_type(events, "construction_done") == []


@pytest.mark.parametrize("before, after, lost", [
    ({"fort": 2}, None, {"fort": 2}),                      # destroy
    ({"factory": 2}, {"factory": 1}, {"factory": 1}),      # lose_level
    ({"factory": 1}, None, {"factory": 1}),                # lose_level to 0
    ({"rail": 1}, {"rail": 1}, None),                      # keep
    (None, None, None),                                    # nothing there
])
def test_each_on_capture_behaviour(before, after, lost):
    result = _capture({"r03": before} if before else {})
    capture = of_type(result.events, "capture")[0]
    if lost is None:
        assert "buildings_lost" not in capture
    else:
        assert capture["buildings_lost"] == lost
    assert result.state.buildings.get("r03") == after
    assert "r03" in result.state.buildings or after is None
    assert of_type(result.events, "construction_lost") == []


def test_capture_effects_need_the_economy_on_in_the_state():
    game_map = front_map()
    units = [U("u1", A, "tank", "r02", move="r03"), U("u2", B, "infantry", "r04")]

    def phase(buildings, construction):
        state = make_state(game_map, [Unit(u.id, u.nation, u.type, u.region, u.strength,
                                           UnitOrder(u.order.type, u.order.target))
                                      for u in units],
                           buildings=buildings, construction=construction, economy=False)
        events, _ = run_movement_phase(state, game_map, CALM, rng_for(7, 1, "movement"))
        return events, state

    events, state = phase({"r03": {"fort": 2}}, [ConstructionItem(B, "fort", "r03", 1)])
    plain_events, _ = phase({}, [])
    assert events == plain_events
    assert "buildings_lost" not in of_type(events, "capture")[0]
    assert state.buildings == {"r03": {"fort": 2}}
    assert len(state.construction_queue) == 1


# ---------------------------------------------------------------------------
# Economy off and determinism
# ---------------------------------------------------------------------------

def test_economy_off_adds_no_keys_and_ignores_buildings():
    game_map = front_map()

    def play(buildings):
        state = make_state(game_map, [U("u1", A, "infantry", "r02", move="r03"),
                                      U("u2", A, "infantry", "r02", move="r03"),
                                      U("u3", B, "infantry", "r03", strength=6.0)],
                           buildings=buildings, economy=False)
        return resolve_turn(state, game_map, CALM, OFF,
                            {A: ValidOrders(builds=[("infantry", "r01")])})

    plain = play({})
    stray = play({"r03": {"fort": 2}})
    assert json.dumps(plain.events) == json.dumps(stray.events)
    assert snapshot(plain.state) == snapshot(stray.state)
    started = of_type(plain.events, "build_started")[0]
    assert "manpower" not in started
    assert all("manpower" not in event for event in of_type(plain.events, "income"))
    data = plain.state.to_dict()
    assert "buildings" not in data and "construction_queue" not in data
    assert all("manpower" not in nation for nation in data["nations"].values())
    assert not of_type(plain.events, "recovery", "rail_move", "construction_done")


def _economy_game(catalog):
    game_map = line_map()
    state = make_state(game_map, [
        U("u1", A, "infantry", "r01"), U("u2", A, "infantry", "r02", strength=6.0),
        U("u3", A, "tank", "r03"), U("u4", A, "cavalry", "r04"),
        U("u5", B, "infantry", "r05"), U("u6", B, "artillery", "r06"),
        U("u7", B, "infantry", "r06", strength=7.5),
    ], buildings={"r01": {"rail": 1}, "r02": {"rail": 1}, "r05": {"fort": 1}})
    turns = [
        {A: ValidOrders(unit_orders={"u1": UnitOrder("move", "r03"),
                                     "u2": UnitOrder("move", "r01"),     # by rail
                                     "u3": UnitOrder("move", "r05"),
                                     "u4": UnitOrder("move", "r05")},
                        builds=[("infantry", "r01")],
                        construct=[("rail", "r03"), ("factory", "r01")]),
         B: ValidOrders(builds=[("infantry", "r06")], construct=[("fort", "r06")])},
        {A: move_orders("r05", "u1", "u2"), B: None},
        {}, {}, {},
    ]
    history = []
    for orders in turns:
        result = resolve_turn(state, game_map, catalog, ECO, orders)
        history.append((json.dumps(result.events), snapshot(result.state)))
        state = result.state
        if state.status != "running":
            break
    return history


def test_economy_turns_are_deterministic():
    catalog = catalog_with()                              # random spread on
    first = _economy_game(catalog)
    second = _economy_game(catalog)
    assert first == second
    events = " ".join(item[0] for item in first)
    for kind in ("construction_started", "construction_done", "battle", "recovery", "rail_move",
                 "income"):
        assert f'"{kind}"' in events
    assert '"buildings"' in first[-1][1] and '"construction_queue"' in first[-1][1]
