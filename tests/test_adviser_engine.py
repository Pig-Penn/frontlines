"""Turn resolution with the standing adviser (docs/contracts.md 17.23)."""

from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest

from frontlines.engine.resolve import resolve_turn
from frontlines.model import Adviser, GameState, Settings
from frontlines.orders import (
    CommandItem,
    ValidOrders,
    validate_general_orders,
    validate_orders,
)

from command_world import A, B, CALM, G, MAP, PAID, U, calm_catalog, kinds, world

ADVISER_TYPES = ("adviser_upkeep", "adviser_unpaid", "adviser_appointed", "question_set",
                 "adviser_dismissed")
COMMAND_TYPES = ("command_upkeep", "general_unpaid", "overruled", "general_appointed",
                 "general_assigned", "directive_set", "general_dismissed",
                 "general_retired") + ADVISER_TYPES

BOTH_PAY = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B),
                    adviser_nations=(A, B), adviser_paid=(A, B))
ALL_FREE = replace(BOTH_PAY, command_paid=(), adviser_paid=())
ADVISER_PAYS = replace(BOTH_PAY, command_paid=())            # free generals
GENERALS_PAY = replace(BOTH_PAY, adviser_paid=())            # free adviser
QUESTION = "Where is the enemy weakest?"


def staffed(points=(20, 20), settings=BOTH_PAY, turn=0, adviser: str | None = QUESTION):
    """Ardenia's Voss (g1) has u1 and u2, Kern (g2) has u5; u3 and u4 are the
    leader's own; Ardenia has an adviser unless ``adviser`` is None. Valmark
    has a staff and no general and no adviser."""
    units = [U("u1", A, "r02", "g1"), U("u2", A, "r03", "g1"), U("u3", A, "r03"),
             U("u4", A, "r01"), U("u5", A, "r02", "g2"), U("u9", B, "r05")]
    state = world(units, points=points, settings=settings, turn=turn,
                  generals={A: {"g1": G("Voss", "Hold r03."), "g2": G("Kern")}})
    if adviser is not None:
        state.nations[A].adviser = Adviser(adviser, 1, 1)
    return state


def play(state, leaders=None, generals=None, settings=BOTH_PAY, catalog=CALM):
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


def item(general=None, action="advise", unit_ids=(), directive=None):
    return {"general": general, "action": action, "unit_ids": list(unit_ids),
            "directive": directive}


def points(result, nation=A) -> int:
    return result.state.nations[nation].production_points


# ---------------------------------------------------------------------------
# Upkeep (17.23 step 2)
# ---------------------------------------------------------------------------

def test_a_paid_adviser_follows_the_generals_upkeep():
    result = play(staffed())
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1", "g2"], "cost": 8},
        {"type": "adviser_upkeep", "nation": A, "cost": 4}]
    assert [event["type"] for event in result.events[:2]] == ["command_upkeep",
                                                              "adviser_upkeep"]
    free = play(staffed(settings=ALL_FREE), settings=ALL_FREE)
    assert kinds(free.events, *COMMAND_TYPES) == []
    assert points(free) - points(result) == 12


def test_an_unpaid_adviser_comes_after_the_unpaid_generals():
    # 7 points: Voss is paid (4), Kern is not, 3 do not pay the adviser.
    result = play(staffed(points=(7, 20)))
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1"], "cost": 4},
        {"type": "general_unpaid", "nation": A, "general": "g2"},
        {"type": "adviser_unpaid", "nation": A}]
    assert points(result) == points(play(staffed(points=(7, 20), adviser=None)))
    # Short by one: both generals paid, the adviser not.
    short = play(staffed(points=(11, 20)))
    assert kinds(short.events, *ADVISER_TYPES) == [{"type": "adviser_unpaid", "nation": A}]
    assert kinds(short.events, "command_upkeep")[0]["cost"] == 8


def test_a_paying_adviser_of_free_generals():
    result = play(staffed(settings=ADVISER_PAYS), settings=ADVISER_PAYS)
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "adviser_upkeep", "nation": A, "cost": 4}]
    assert result.events[0] == {"type": "adviser_upkeep", "nation": A, "cost": 4}
    free = play(staffed(settings=ALL_FREE), settings=ALL_FREE)
    assert points(free) - points(result) == 4
    short = play(staffed(points=(3, 20), settings=ADVISER_PAYS), settings=ADVISER_PAYS)
    assert kinds(short.events, *COMMAND_TYPES) == [{"type": "adviser_unpaid", "nation": A}]
    assert points(short) == points(play(staffed(points=(3, 20), settings=ALL_FREE),
                                        settings=ALL_FREE))


def test_paying_generals_and_a_free_adviser():
    result = play(staffed(settings=GENERALS_PAY), settings=GENERALS_PAY)
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1", "g2"], "cost": 8}]
    assert points(play(staffed(settings=ALL_FREE), settings=ALL_FREE)) - points(result) == 8


def test_a_rule_of_zero_writes_nothing():
    zero = calm_catalog(adviser_upkeep=0)
    result = play(staffed(points=(0, 20), settings=ADVISER_PAYS), settings=ADVISER_PAYS,
                  catalog=zero)
    assert kinds(result.events, *COMMAND_TYPES) == []


def test_no_adviser_at_the_start_writes_no_upkeep():
    result = play(staffed(settings=ADVISER_PAYS, adviser=None), settings=ADVISER_PAYS)
    assert kinds(result.events, *COMMAND_TYPES) == []
    # Appointed this turn: first charged next turn.
    result = play(staffed(settings=ADVISER_PAYS, adviser=None), settings=ADVISER_PAYS,
                  leaders={A: {"command": [item(directive=QUESTION)]}})
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "adviser_appointed", "nation": A, "question": QUESTION}]
    assert points(result) == points(play(staffed(settings=ALL_FREE, adviser=None),
                                         settings=ALL_FREE))


def test_upkeep_is_paid_when_the_leader_misses():
    result = resolve_turn(staffed(), MAP, CALM, BOTH_PAY, {A: None, B: None})
    assert kinds(result.events, *COMMAND_TYPES) == [
        {"type": "command_upkeep", "nation": A, "generals": ["g1", "g2"], "cost": 8},
        {"type": "adviser_upkeep", "nation": A, "cost": 4}]
    assert result.state.nations[A].adviser == Adviser(QUESTION, 1, 1)


def test_upkeep_counts_what_validation_counted():
    # 22 points, upkeep 12: one infantry (10) and nothing else.
    result = play(staffed(points=(22, 20)), {A: {"builds": [
        {"unit_type": "infantry", "region": "r01", "count": 1}]}})
    assert len(kinds(result.events, "build_started")) == 1
    types = [event["type"] for event in result.events]
    assert types.index("adviser_upkeep") < types.index("build_started")
    # Nothing was left before income.
    income = [event["amount"] for event in kinds(result.events, "income")
              if event["nation"] == A]
    assert points(result) == sum(income)


# ---------------------------------------------------------------------------
# Command items (17.23 step 3)
# ---------------------------------------------------------------------------

def test_advise_appoints_an_adviser_on_the_turn():
    result = play(staffed(adviser=None, turn=4),
                  leaders={A: {"command": [item(directive=QUESTION)]}})
    assert result.state.nations[A].adviser == Adviser(QUESTION, 5, 5)
    assert kinds(result.events, *ADVISER_TYPES) == [
        {"type": "adviser_appointed", "nation": A, "question": QUESTION}]
    data = result.state.to_dict()["nations"][A]["adviser"]
    assert data == {"question": QUESTION, "appointed_turn": 5, "question_turn": 5}


def test_a_new_question_replaces_the_old_and_an_equal_one_changes_nothing():
    result = play(staffed(turn=6), leaders={A: {"command": [
        item(directive="Can we take r04?"), item(directive=None),
        item(directive="Can we take r04?")]}})
    assert result.state.nations[A].adviser == Adviser("Can we take r04?", 1, 7)
    assert kinds(result.events, *ADVISER_TYPES[2:]) == [
        {"type": "question_set", "nation": A, "question": "Can we take r04?"}]
    same = play(staffed(turn=6), leaders={A: {"command": [item(directive=QUESTION)]}})
    assert same.state.nations[A].adviser == Adviser(QUESTION, 1, 1)
    assert kinds(same.events, *ADVISER_TYPES[2:]) == []


def test_dismiss_and_dismiss_then_advise():
    result = play(staffed(), leaders={A: {"command": [item(action="dismiss")]}})
    assert result.state.nations[A].adviser is None
    assert kinds(result.events, *ADVISER_TYPES[2:]) == [
        {"type": "adviser_dismissed", "nation": A}]
    assert "adviser" not in result.state.to_dict()["nations"][A]
    # This turn's upkeep was still paid: he had been called.
    assert kinds(result.events, "adviser_upkeep") == [
        {"type": "adviser_upkeep", "nation": A, "cost": 4}]
    again = play(staffed(turn=2), leaders={A: {"command": [
        item(action="dismiss"), item(directive="Is r05 held?")]}})
    assert again.state.nations[A].adviser == Adviser("Is r05 held?", 3, 3)
    assert kinds(again.events, *ADVISER_TYPES[2:]) == [
        {"type": "adviser_dismissed", "nation": A},
        {"type": "adviser_appointed", "nation": A, "question": "Is r05 held?"}]


def test_adviser_events_stand_among_the_command_events_in_item_order():
    result = play(staffed(points=(30, 20)), leaders={A: {
        "unit_orders": [{"unit_ids": ["u4"], "action": "hold", "target": None}],
        "command": [item("Haig", action="assign", unit_ids=["u3"], directive="Take r04."),
                    item(directive="Can we take r04?"),
                    item("Kern", action="dismiss"),
                    item(action="dismiss")],
        "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}]}})
    types = [event["type"] for event in result.events]
    assert types[:8] == ["command_upkeep", "adviser_upkeep", "order_set",
                         "general_appointed", "question_set", "general_dismissed",
                         "adviser_dismissed", "build_started"]


def test_an_adviser_is_never_retired():
    # Every general of Ardenia loses his units; the adviser stays.
    state = staffed(settings=ALL_FREE)
    result = play(state, settings=ALL_FREE, leaders={A: {"command": [
        item(None, action="assign", unit_ids=["u1", "u2", "u5"])]}})
    assert result.state.nations[A].generals == {}
    assert kinds(result.events, "general_retired") != []
    assert result.state.nations[A].adviser == Adviser(QUESTION, 1, 1)
    assert kinds(result.events, *ADVISER_TYPES) == []


def test_a_leader_that_misses_changes_nothing_of_the_adviser():
    result = resolve_turn(staffed(settings=ALL_FREE), MAP, CALM, ALL_FREE, {})
    assert result.state.nations[A].adviser == Adviser(QUESTION, 1, 1)
    assert kinds(result.events, *COMMAND_TYPES) == []


# ---------------------------------------------------------------------------
# What the engine refuses (17.23 step 5, 17.18)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("items, adviser, words", [
    ([CommandItem("dismiss_adviser")], None, "no adviser to dismiss"),
    ([CommandItem("dismiss_adviser"), CommandItem("dismiss_adviser")], QUESTION,
     "no adviser to dismiss"),
    ([CommandItem("advise")], None, "no question"),
    ([CommandItem("advise", directive="")], None, "no question"),
    ([CommandItem("dismiss_adviser"), CommandItem("advise")], QUESTION, "no question"),
    ([CommandItem("advise", directive="")], QUESTION, "empty question"),
])
def test_items_validation_would_refuse_raise(items, adviser, words):
    with pytest.raises(ValueError, match=words):
        resolve_turn(staffed(adviser=adviser), MAP, CALM, BOTH_PAY,
                     {A: ValidOrders(command=items)})


@pytest.mark.parametrize("item_", [CommandItem("advise", directive=QUESTION),
                                   CommandItem("dismiss_adviser")])
def test_adviser_items_need_the_seat(item_):
    state = staffed(settings=PAID, adviser=None)
    with pytest.raises(ValueError, match="no adviser seat"):
        resolve_turn(state, MAP, CALM, PAID, {A: ValidOrders(command=[item_])})
    one = replace(BOTH_PAY, adviser_nations=(B,), adviser_paid=(B,))
    with pytest.raises(ValueError, match="no adviser seat"):
        resolve_turn(staffed(settings=one, adviser=None), MAP, CALM, one,
                     {A: ValidOrders(command=[item_])})


def test_an_adviser_without_a_seat_in_the_settings_raises():
    state = staffed(settings=PAID)
    with pytest.raises(ValueError, match="adviser"):
        resolve_turn(state, MAP, CALM, PAID, {})
    one = replace(BOTH_PAY, adviser_nations=(B,), adviser_paid=(B,))
    with pytest.raises(ValueError, match="adviser"):
        resolve_turn(staffed(settings=one), MAP, CALM, one, {})


# ---------------------------------------------------------------------------
# The outcome does not depend on the adviser
# ---------------------------------------------------------------------------

def without_adviser(result) -> tuple[dict, list[dict]]:
    data = result.state.to_dict()
    for record in data["nations"].values():
        record.pop("adviser", None)
    return data, [event for event in result.events if event["type"] not in ADVISER_TYPES]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_turns_outcome_is_the_same_with_and_without_an_adviser(seed):
    settings = replace(ALL_FREE, seed=seed)
    leaders = {A: {"unit_orders": [{"unit_ids": ["u3", "u4"], "action": "move",
                                    "target": "r04"}],
                   "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}]},
               B: {"unit_orders": [{"unit_ids": ["u9"], "action": "move",
                                    "target": "r04"}]}}
    generals = {A: {"g1": {"unit_orders": [{"unit_ids": ["u2"], "action": "move",
                                            "target": "r04"}], "report": ""}}}
    calm = calm_catalog(random_spread=0.15)
    with_ = play(staffed(settings=settings), leaders, generals, settings=settings,
                 catalog=calm)
    without = play(staffed(settings=settings, adviser=None), leaders, generals,
                   settings=settings, catalog=calm)
    assert without_adviser(with_) == without_adviser(without)
    assert kinds(with_.events, "battle") != []
    # And with the question changed this turn.
    asked = copy.deepcopy(leaders)
    asked[A]["command"] = [item(directive="Other?")]
    changed = play(staffed(settings=settings), asked, generals, settings=settings,
                   catalog=calm)
    assert without_adviser(changed) == without_adviser(without)


def test_the_input_is_unchanged_and_the_turn_repeats_exactly():
    state = staffed(points=(30, 20))

    def once():
        return play(state, leaders={A: {"command": [item(action="dismiss"),
                                                    item(directive="Is r05 held?")]}})

    before = copy.deepcopy(state)
    first, second = once(), once()
    assert state == before
    assert first.events == second.events
    assert first.state.to_dict() == second.state.to_dict()
    data = json.loads(json.dumps(first.state.to_dict()))
    assert GameState.from_dict(data).to_dict() == data
    assert data["nations"][A]["adviser"]["question"] == "Is r05 held?"
