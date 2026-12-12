"""Turn resolution with command in play (docs/contracts.md 17.7)."""

from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest

from frontlines.engine import resolve as resolve_module
from frontlines.engine.resolve import resolve_turn
from frontlines.model import BuildItem, GameState, UnitOrder
from frontlines.orders import (
    CommandItem,
    GeneralOrders,
    ValidOrders,
    validate_general_orders,
    validate_orders,
)

from command_world import A, B, CALM, FREE, G, MAP, OFF, ONLY_A, PAID, U, calm_catalog, kinds, world

COMMAND_TYPES = ("command_upkeep", "general_unpaid", "overruled", "general_appointed",
                 "general_assigned", "directive_set", "general_dismissed", "general_retired")


def staffed(points=(20, 20), settings=PAID, turn=0):
    """Ardenia's Voss (g1) has u1 and u2, Kern (g2) has u5; u3 and u4 are the
    leader's own. Valmark has a staff but no general."""
    units = [U("u1", A, "r02", "g1"), U("u2", A, "r03", "g1"), U("u3", A, "r03"),
             U("u4", A, "r01"), U("u5", A, "r02", "g2"), U("u9", B, "r05")]
    return world(units, points=points, settings=settings, turn=turn,
                 generals={A: {"g1": G("Voss", "Hold r03."), "g2": G("Kern")}})


def play(state, leaders=None, generals=None, settings=PAID, catalog=CALM):
    """Validate every seat's orders on ``state`` (no rejections allowed) and
    resolve the turn."""
    orders = {}
    for nation_id, raw in (leaders or {}).items():
        valid, rejected = validate_orders(state, MAP, catalog, settings, nation_id, raw)
        assert rejected == []
        orders[nation_id] = valid
    general_orders = {}
    for nation_id, by_general in (generals or {}).items():
        for general_id, raw in by_general.items():
            valid, rejected = validate_general_orders(state, MAP, catalog, settings,
                                                      nation_id, general_id, raw)
            assert rejected == []
            general_orders.setdefault(nation_id, {})[general_id] = valid
    return resolve_turn(state, MAP, catalog, settings, orders, general_orders)


def move(unit_ids, target=None):
    if target is None:
        return {"unit_ids": list(unit_ids), "action": "hold", "target": None}
    return {"unit_ids": list(unit_ids), "action": "move", "target": target}


def item(general, action="assign", unit_ids=(), directive=None):
    return {"general": general, "action": action, "unit_ids": list(unit_ids),
            "directive": directive}


# ---------------------------------------------------------------------------
# Upkeep
# ---------------------------------------------------------------------------

def test_upkeep_is_taken_first_with_an_event():
    paid = play(staffed())
    free = play(staffed(settings=FREE), settings=FREE)
    assert kinds(paid.events, *COMMAND_TYPES) == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1", "g2"], "cost": 8}]
    assert paid.events[0]["type"] == "command_upkeep"
    assert kinds(free.events, *COMMAND_TYPES) == []
    assert (free.state.nations[A].production_points
            - paid.state.nations[A].production_points) == 8
    assert paid.state.nations[B].production_points == free.state.nations[B].production_points


def test_the_newest_generals_go_unpaid():
    result = play(staffed(points=(7, 20)))
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1"], "cost": 4},
        {"type": "general_unpaid", "nation": A, "general": "g2"}]


def test_nothing_paid_writes_only_the_unpaid():
    result = play(staffed(points=(3, 20)))
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "general_unpaid", "nation": A, "general": "g1"},
        {"type": "general_unpaid", "nation": A, "general": "g2"}]


def test_upkeep_is_paid_when_the_leader_misses():
    result = resolve_turn(staffed(), MAP, CALM, PAID, {A: None, B: None})
    assert kinds(result.events, "command_upkeep") == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1", "g2"], "cost": 8}]


def test_a_nation_without_a_staff_writes_nothing():
    state = world([U("u1", A, "r02"), U("u9", B, "r05")], settings=ONLY_A)
    result = play(state, settings=ONLY_A)
    assert kinds(result.events, *COMMAND_TYPES) == []
    assert result.state.nations[B].generals is None


def test_upkeep_counts_what_validation_counted():
    # 18 points, upkeep 8: one infantry (10) and nothing else.
    state = staffed(points=(18, 20))
    result = play(state, {A: {"builds": [{"unit_type": "infantry", "region": "r01",
                                          "count": 1}]}})
    started = kinds(result.events, "build_started")
    assert len(started) == 1
    types = [event["type"] for event in result.events]
    assert types.index("command_upkeep") < types.index("build_started")


# ---------------------------------------------------------------------------
# The generals' orders
# ---------------------------------------------------------------------------

def test_a_generals_orders_become_standing_orders():
    result = play(staffed(), generals={A: {
        "g1": {"unit_orders": [move(["u2", "u1"], "r03")], "report": "Holding r03."},
        "g2": {"unit_orders": [move(["u5"], "r01")], "report": ""}}})
    sets = kinds(result.events, "order_set")
    assert sets == [
        {"type": "order_set", "nation": A, "units": ["u1"],
         "order": {"type": "move", "target": "r03"}, "general": "g1"},
        {"type": "order_set", "nation": A, "units": ["u2"],
         "order": {"type": "hold"}, "general": "g1"},
        {"type": "order_set", "nation": A, "units": ["u5"],
         "order": {"type": "move", "target": "r01"}, "general": "g2"}]
    assert result.state.units["u5"].region == "r01"


def test_a_generals_orders_count_when_his_leader_misses():
    state = staffed()
    valid, _ = validate_general_orders(state, MAP, CALM, PAID, A, "g2",
                                       {"unit_orders": [move(["u5"], "r01")]})
    result = resolve_turn(state, MAP, CALM, PAID, {A: None}, {A: {"g2": valid}})
    assert kinds(result.events, "order_set")[0]["general"] == "g2"
    assert result.state.units["u5"].region == "r01"


def test_the_leader_overrules_a_general():
    result = play(staffed(), leaders={A: {"unit_orders": [move(["u1"], "r01"),
                                                          move(["u2"]), move(["u3"])]}},
                  generals={A: {"g1": {"unit_orders": [move(["u1", "u2"])]}}})
    step1 = [event for event in result.events
             if event["type"] in ("order_set", "overruled")]
    assert step1 == [
        {"type": "overruled", "nation": A, "general": "g1", "units": ["u1", "u2"]},
        {"type": "order_set", "nation": A, "units": ["u1"],
         "order": {"type": "move", "target": "r01"}},
        {"type": "order_set", "nation": A, "units": ["u2", "u3"], "order": {"type": "hold"}}]
    assert result.state.units["u1"].region == "r01"


def test_events_of_step_one_come_in_the_pinned_order():
    result = play(staffed(points=(7, 20)),
                  leaders={A: {"unit_orders": [move(["u1"], "r01"), move(["u4"])],
                               "command": [item("Haig", unit_ids=["u3"],
                                                directive="Hold.")]}},
                  generals={A: {"g1": {"unit_orders": [move(["u1", "u2"], "r01")]}}})
    types = [event["type"] for event in result.events][:7]
    assert types == ["command_upkeep", "general_unpaid", "order_set", "overruled",
                     "order_set", "order_set", "general_appointed"]
    assert result.events[2] == {"type": "order_set", "nation": A, "units": ["u2"],
                                "order": {"type": "move", "target": "r01"},
                                "general": "g1"}
    assert "general" not in result.events[4] and "general" not in result.events[5]


def test_a_general_who_is_not_called_cannot_give_orders():
    state = staffed(points=(7, 20))
    with pytest.raises(ValueError, match="not called"):
        resolve_turn(state, MAP, CALM, PAID, {},
                     {A: {"g2": GeneralOrders({"u5": UnitOrder("hold")})}})


def test_a_general_may_order_only_his_own_units():
    for unit_id in ("u3", "u5", "u9", "u77"):
        with pytest.raises(ValueError, match="not his"):
            resolve_turn(staffed(), MAP, CALM, PAID, {},
                         {A: {"g1": GeneralOrders({unit_id: UnitOrder("hold")})}})


def test_general_orders_need_command():
    state = world([U("u1", A, "r02")], settings=OFF)
    with pytest.raises(ValueError, match="without command"):
        resolve_turn(state, MAP, CALM, OFF, {}, {A: {"g1": GeneralOrders()}})
    # None or empty is fine.
    resolve_turn(state, MAP, CALM, OFF, {}, {})
    resolve_turn(state, MAP, CALM, OFF, {}, None)


# ---------------------------------------------------------------------------
# Command items
# ---------------------------------------------------------------------------

def test_an_appointment_takes_the_next_id_and_the_turn():
    state = staffed(turn=4)
    state.next_general_seq = 7
    result = play(state, leaders={A: {"command": [
        item("Haig", unit_ids=["u3", "u5"], directive="Take r04.")]}})
    assert kinds(result.events, "general_appointed") == [
        {"type": "general_appointed", "nation": A, "general": "g7", "name": "Haig",
         "units": ["u3", "u5"], "directive": "Take r04."}]
    new = result.state
    assert new.next_general_seq == 8
    assert new.nations[A].generals["g7"] == G("Haig", "Take r04.", 5, 5)
    assert new.units["u3"].general == "g7" and new.units["u5"].general == "g7"
    # Kern lost his only unit and retires at the end of the turn.
    assert kinds(result.events, "general_retired") == [
        {"type": "general_retired", "nation": A, "general": "g2", "name": "Kern"}]
    assert "g2" not in new.nations[A].generals


def test_on_the_turn_of_his_appointment_his_units_take_the_leaders_orders():
    result = play(staffed(), leaders={A: {"unit_orders": [move(["u3"], "r04")],
                                          "command": [item("Haig", unit_ids=["u3"],
                                                           directive="Hold.")]}})
    assert kinds(result.events, "order_set") == [
        {"type": "order_set", "nation": A, "units": ["u3"],
         "order": {"type": "move", "target": "r04"}}]
    assert result.state.units["u3"].region == "r04"
    assert result.state.units["u3"].general == "g3"


def test_assign_moves_units_and_sets_the_directive():
    state = staffed(turn=2)
    result = play(state, leaders={A: {"command": [
        item("Voss", unit_ids=["u1", "u3", "u5"], directive="Attack r04.")]}})
    assert kinds(result.events, "general_assigned", "directive_set") == [
        {"type": "general_assigned", "nation": A, "general": "g1", "units": ["u3", "u5"]},
        {"type": "directive_set", "nation": A, "general": "g1", "directive": "Attack r04."}]
    voss = result.state.nations[A].generals["g1"]
    assert voss.directive == "Attack r04." and voss.directive_turn == 3
    assert voss.appointed_turn == 1


def test_an_assign_that_changes_nothing_writes_nothing():
    result = play(staffed(), leaders={A: {"command": [
        item("voss", unit_ids=["u1", "u2"], directive="Hold r03."),
        item("g1", unit_ids=[], directive=None)]}})
    assert kinds(result.events, "general_assigned", "directive_set") == []
    assert result.state.nations[A].generals["g1"].directive_turn == 1


def test_release_takes_units_back_under_the_leader():
    result = play(staffed(), leaders={A: {"command": [
        item(None, unit_ids=["u1", "u3", "u5"])]}})
    assert kinds(result.events, "general_assigned") == [
        {"type": "general_assigned", "nation": A, "general": None, "units": ["u1", "u5"]}]
    assert result.state.units["u1"].general is None
    assert [event["general"] for event in kinds(result.events, "general_retired")] == ["g2"]


def test_dismiss():
    result = play(staffed(), leaders={A: {"command": [item("Voss", action="dismiss")]}})
    assert kinds(result.events, "general_dismissed") == [
        {"type": "general_dismissed", "nation": A, "general": "g1", "name": "Voss",
         "units": ["u1", "u2"]}]
    assert "g1" not in result.state.nations[A].generals
    assert result.state.units["u1"].general is None
    assert kinds(result.events, "general_retired") == []


def test_items_apply_in_order_and_a_freed_slot_is_used():
    catalog = calm_catalog(command_max_generals=2)
    result = play(staffed(), leaders={A: {"command": [
        item("Kern", action="dismiss"),
        item("Haig", unit_ids=["u3"], directive="Hold."),
        item("Haig", unit_ids=["u4"]),
        item("Voss", unit_ids=["u4"]),
    ]}}, catalog=catalog)
    assert [event["type"] for event in kinds(result.events, *COMMAND_TYPES)] == [
        "command_upkeep", "general_dismissed", "general_appointed", "general_assigned",
        "general_assigned"]
    assert result.state.units["u4"].general == "g1"
    assert result.state.units["u3"].general == "g3"


def test_command_events_come_after_the_leaders_orders_and_before_builds():
    result = play(staffed(), leaders={A: {
        "unit_orders": [move(["u4"])],
        "command": [item(None, unit_ids=["u1"])],
        "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}]}})
    types = [event["type"] for event in result.events]
    assert types[:4] == ["command_upkeep", "order_set", "general_assigned", "build_started"]


@pytest.mark.parametrize("items, words", [
    ([CommandItem("assign", "Haig", ["u3"])], "no general"),
    ([CommandItem("dismiss", "Haig")], "no general"),
    ([CommandItem("assign", "Voss", ["u9"])], "not one of its units"),
    ([CommandItem("release", None, ["u77"])], "not one of its units"),
    ([CommandItem("appoint", "Voss", ["u3"], "x")], "already has"),
    ([CommandItem("appoint", "Haig", ["u3"], "x"), CommandItem("appoint", "Mott", ["u4"], "x")],
     "limit"),
    ([CommandItem("appoint", "Haig", ["u3"], None)], "directive"),
    ([CommandItem("rename", "Voss")], "unknown"),
])
def test_items_validation_would_refuse_raise(items, words):
    with pytest.raises(ValueError, match=words):
        resolve_turn(staffed(), MAP, CALM, PAID, {A: ValidOrders(command=items)})


def test_command_items_need_a_staff():
    state = world([U("u1", A, "r02"), U("u9", B, "r05")], settings=ONLY_A)
    with pytest.raises(ValueError, match="no staff"):
        resolve_turn(state, MAP, CALM, ONLY_A,
                     {B: ValidOrders(command=[CommandItem("release", None, ["u9"])])})


def test_an_appointment_whose_units_were_all_bombed_is_not_made():
    state = staffed()
    events: list[dict] = []
    del state.units["u3"]
    resolve_module._apply_command(state, CALM, A, [
        CommandItem("appoint", "Haig", ["u3"], "Hold."),
        CommandItem("assign", "haig", ["u4"], "Attack."),
        CommandItem("dismiss", "Haig"),
        CommandItem("appoint", "Haig", ["u4"], "Again."),
    ], {"u3"}, events, 1)
    assert events == [{"type": "general_appointed", "nation": A, "general": "g3",
                       "name": "Haig", "units": ["u4"], "directive": "Again."}]
    # A bombed unit is skipped in an item that still has others.
    events = []
    resolve_module._apply_command(state, CALM, A, [
        CommandItem("assign", "Voss", ["u3", "u4"])], {"u3"}, events, 1)
    assert events == [{"type": "general_assigned", "nation": A, "general": "g1",
                       "units": ["u4"]}]


# ---------------------------------------------------------------------------
# Retirement, new units and the whole turn
# ---------------------------------------------------------------------------

def test_a_general_whose_last_unit_dies_retires_before_game_over():
    state = world([U("u1", A, "r03", "g1", strength=0.3), U("u4", A, "r01"),
                   U("u6", B, "r04", move="r03"), U("u7", B, "r04", move="r03"),
                   U("u8", B, "r04", move="r03")],
                  generals={A: {"g1": G("Voss")}})
    result = play(state, settings=replace(PAID, max_turns=1))
    types = [event["type"] for event in result.events]
    assert "unit_destroyed" in types
    assert types[-2:] == ["general_retired", "game_over"]
    assert result.state.nations[A].generals == {}


def test_retirement_in_id_order_across_nations():
    state = world([U("u1", A, "r02"), U("u9", B, "r05")],
                  generals={A: {"g10": G("Ten"), "g9": G("Nine")}, B: {"g2": G("Mott")}})
    result = play(state)
    assert [(event["nation"], event["general"])
            for event in kinds(result.events, "general_retired")] == [
        (A, "g9"), (A, "g10"), (B, "g2")]


def test_a_unit_that_is_built_has_no_general():
    state = staffed()
    state.build_queue.append(BuildItem(A, "infantry", "r01", 1))
    result = play(state)
    built = [unit for unit in result.state.units.values() if unit.id == "u10"]
    assert built and built[0].general is None


def test_settings_and_state_must_agree_on_the_staff():
    with pytest.raises(ValueError, match="staff"):
        resolve_turn(world(settings=OFF), MAP, CALM, PAID, {})
    with pytest.raises(ValueError, match="staff"):
        resolve_turn(world(settings=PAID), MAP, CALM, OFF, {})
    with pytest.raises(ValueError, match="staff"):
        resolve_turn(world(settings=PAID), MAP, CALM, ONLY_A, {})


def test_the_input_is_unchanged_and_the_turn_repeats_exactly():
    state = staffed(points=(7, 20))

    def once():
        return play(state, leaders={A: {"unit_orders": [move(["u1"], "r01")],
                                        "command": [item("Haig", unit_ids=["u3"],
                                                         directive="Hold.")]}},
                    generals={A: {"g1": {"unit_orders": [move(["u1", "u2"], "r01")]}}})

    before = copy.deepcopy(state)
    first, second = once(), once()
    assert state == before
    assert first.events == second.events
    assert first.state.to_dict() == second.state.to_dict()
    data = json.loads(json.dumps(first.state.to_dict()))
    assert GameState.from_dict(data).to_dict() == data
    assert data["next_general_seq"] == 4
    assert data["nations"][A]["generals"]["g3"]["name"] == "Haig"


def test_a_landing_the_leader_orders_overrules_the_general():
    import naval_world as nw

    settings = replace(nw.NAVY, command=True, command_nations=(nw.A,))
    state = nw.world(units=[nw.U("u3", nw.A, "infantry", "r02")],
                     ships=[nw.S("n1", nw.A, "transport", "s02")])
    state.units["u3"].general = "g1"
    state.nations[nw.A].generals = {"g1": G("Voss")}
    valid, rejected = validate_orders(state, nw.MAP, nw.CALM, settings, nw.A, {
        "unit_orders": [{"unit_ids": ["u3"], "action": "land", "target": "r04"}]})
    assert rejected == [] and "u3" in valid.landings
    mine, rejected = validate_general_orders(state, nw.MAP, nw.CALM, settings, nw.A, "g1", {
        "unit_orders": [{"unit_ids": ["u3"], "action": "move", "target": "r03"}]})
    assert rejected == []
    result = resolve_turn(state, nw.MAP, nw.CALM, settings, {nw.A: valid},
                          {nw.A: {"g1": mine}})
    assert kinds(result.events, "overruled") == [
        {"type": "overruled", "nation": nw.A, "general": "g1", "units": ["u3"]}]
    assert [event for event in kinds(result.events, "order_set")
            if event.get("general")] == []
