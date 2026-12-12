"""The leader's ``command`` section, a general's orders and the schemas
(docs/contracts.md 17.4 to 17.6)."""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

from frontlines.orders import (
    GENERAL_ORDERS_JSON_SCHEMA,
    NO_COMMAND_REASON,
    ORDERS_JSON_SCHEMA,
    CommandItem,
    GeneralOrders,
    orders_schema,
    schema_for,
    validate_general_orders,
    validate_orders,
)
from frontlines.model import UnitOrder

from command_world import A, B, CALM, FREE, G, MAP, OFF, ONLY_A, PAID, U, calm_catalog, world


def staffed(points=(20, 20), settings=PAID, generals=None):
    units = [U("u1", A, "r02", "g1"), U("u2", A, "r03", "g1"), U("u3", A, "r03"),
             U("u4", A, "r01"), U("u5", A, "r02", "g2"), U("u9", B, "r04")]
    if generals is None:
        generals = {A: {"g1": G("Voss", "Hold r03."), "g2": G("Kern")}}
    return world(units, points=points, settings=settings, generals=generals)


def check(raw, settings=PAID, state=None, catalog=CALM, nation=A):
    state = staffed(settings=settings) if state is None else state
    return validate_orders(state, MAP, catalog, settings, nation, raw)


def item(general, action="assign", unit_ids=(), directive=None):
    return {"general": general, "action": action, "unit_ids": list(unit_ids),
            "directive": directive}


def shown(general, action, unit_ids, directive):
    """A rejection's narrowed ``order``."""
    return {"command": [{"general": general, "action": action, "unit_ids": unit_ids,
                         "directive": directive}]}


# ---------------------------------------------------------------------------
# What an item means
# ---------------------------------------------------------------------------

def test_an_appointment():
    valid, rejected = check({"command": [item("Haig", unit_ids=["u4", "u3"],
                                              directive=" Take  r04,\nthen hold. ")]})
    assert rejected == []
    assert valid.command == [CommandItem("appoint", "Haig", ["u3", "u4"],
                                         "Take r04, then hold.")]


def test_assign_by_name_or_id_keeps_the_stored_name():
    valid, rejected = check({"command": [
        item("voss", unit_ids=["u3"]),
        item(" g2 ", unit_ids=[], directive="Attack r04."),
        item("KERN", unit_ids=["u1"], directive="   ")]})
    assert rejected == []
    assert valid.command == [
        CommandItem("assign", "Voss", ["u3"], None),
        CommandItem("assign", "Kern", [], "Attack r04."),
        CommandItem("assign", "Kern", ["u1"], None)]


def test_repeating_an_item_that_changes_nothing_is_accepted():
    valid, rejected = check({"command": [item("Voss", unit_ids=["u1", "u2"],
                                              directive="Hold r03.")] * 2})
    assert rejected == []
    assert valid.command == [CommandItem("assign", "Voss", ["u1", "u2"], "Hold r03.")] * 2


def test_release_and_dismiss():
    valid, rejected = check({"command": [
        item(None, unit_ids=["u1", "u3"], directive=12),
        item("Kern", action="dismiss", unit_ids=["junk", 3], directive=["junk"])]})
    assert rejected == []
    assert valid.command == [CommandItem("release", None, ["u1", "u3"], None),
                             CommandItem("dismiss", "Kern", [], None)]


def test_items_build_on_the_earlier_ones():
    catalog = calm_catalog(command_max_generals=2)
    valid, rejected = check({"command": [
        item("Kern", action="dismiss"),
        item("Haig", unit_ids=["u3"], directive="Hold."),
        item("haig", unit_ids=["u4"]),            # by name: he has no id yet
        item("Haig", action="dismiss"),
        item("Kern", unit_ids=["u5"], directive="Again."),   # a new Kern
    ]}, catalog=catalog)
    assert rejected == []
    assert [entry.action for entry in valid.command] == [
        "dismiss", "appoint", "assign", "dismiss", "appoint"]
    assert valid.command[2] == CommandItem("assign", "Haig", ["u4"], None)
    assert valid.command[4] == CommandItem("appoint", "Kern", ["u5"], "Again.")


def test_a_dismissed_general_cannot_be_named_after():
    valid, rejected = check({"command": [item("Kern", action="dismiss"),
                                         item("Kern", action="dismiss"),
                                         item("g2", unit_ids=["u3"], directive="x")]})
    assert [entry.action for entry in valid.command] == ["dismiss"]
    assert [entry["reason"] for entry in rejected] == [
        "you have no general Kern",
        'the name "g2" reads as a general\'s id; give a name such as Voss']


def test_a_duplicate_unit_id_is_read_once():
    valid, rejected = check({"command": [item(None, unit_ids=["u1", "u1", "u2", "u1"])]})
    assert rejected == [] and valid.command[0].unit_ids == ["u1", "u2"]


def test_a_long_directive_is_cut_not_rejected():
    valid, rejected = check({"command": [item("Haig", unit_ids=["u3"],
                                              directive="x" * 400)]},
                            catalog=calm_catalog(directive_max_chars=50))
    assert rejected == [] and valid.command[0].directive == "x" * 50


@pytest.mark.parametrize("section", [None, []])
def test_an_empty_section_changes_nothing(section):
    for settings, nation in ((PAID, A), (OFF, A), (ONLY_A, B)):
        state = staffed(settings=settings, generals={}) if settings is not PAID else None
        valid, rejected = check({"command": section}, settings=settings, state=state,
                                nation=nation)
        assert rejected == [] and valid.command == []


def test_a_leader_may_still_order_a_generals_unit():
    valid, rejected = check({"unit_orders": [{"unit_ids": ["u1"], "action": "move",
                                              "target": "r03"}]})
    assert rejected == [] and valid.unit_orders == {"u1": UnitOrder("move", "r03")}


# ---------------------------------------------------------------------------
# Rejections
# ---------------------------------------------------------------------------

def test_a_section_that_is_not_a_list():
    valid, rejected = check({"command": {"general": "Voss"}})
    assert valid.command == []
    assert rejected == [{"order": {"command": {"general": "Voss"}},
                         "reason": "command must be a list, got an object; "
                                   "the whole section was ignored"}]
    # Also with command off.
    _, rejected = check({"command": "x"}, settings=OFF,
                        state=staffed(settings=OFF, generals={}))
    assert rejected[0]["reason"].startswith("command must be a list, got a string")


@pytest.mark.parametrize("settings, nation", [(OFF, A), (ONLY_A, B)])
def test_a_section_from_a_nation_without_a_staff(settings, nation):
    raw = {"command": [item("Haig", unit_ids=["u9"], directive="Hold.")]}
    valid, rejected = check(raw, settings=settings,
                            state=staffed(settings=settings, generals={}), nation=nation)
    assert valid.command == []
    assert rejected == [{"order": {"command": raw["command"]},
                         "reason": f"{NO_COMMAND_REASON}; the whole command section was "
                                   "ignored"}]
    assert NO_COMMAND_REASON == "you have no generals in this game"


def test_an_item_that_is_not_an_object():
    valid, rejected = check({"command": ["Voss", item(None, unit_ids=["u1"])]})
    assert rejected == [{"order": {"command": ["Voss"]},
                         "reason": "each command item must be an object with general, "
                                   "action, unit_ids and directive, got a string"}]
    assert valid.command == [CommandItem("release", None, ["u1"], None)]


@pytest.mark.parametrize("action, ok", [
    ("assign", True), (" Assign ", True), ("DISMISS", True), ("rename", False),
    (None, False), (3, False), ("appoint", False), ("release", False)])
def test_the_action(action, ok):
    raw = item("Kern", action=action, unit_ids=["u3"])
    valid, rejected = check({"command": [raw]})
    if ok:
        assert rejected == [] and len(valid.command) == 1
        return
    action_shown = action.strip().lower() if isinstance(action, str) else action
    shown_text = {None: "null", 3: "3"}.get(action, action)
    assert valid.command == []
    assert rejected == [{"order": shown("Kern", action_shown, ["u3"], None),
                         "reason": f'action must be "assign" or "dismiss", got {shown_text}'}]


@pytest.mark.parametrize("general, text", [
    ("", '""'), (3, "3"), (["Voss"], "a list"), (True, "true")])
def test_the_general_must_be_a_name_or_null(general, text):
    valid, rejected = check({"command": [item(general, unit_ids=["u3"])]})
    assert valid.command == []
    assert rejected[0]["reason"] == f"general must be a general's name or null, got {text}"


def test_dismiss_needs_a_known_general():
    valid, rejected = check({"command": [item(None, action="dismiss"),
                                         item("Old Man", action="dismiss"),
                                         item("g7", action="dismiss")]})
    assert valid.command == []
    assert [entry["reason"] for entry in rejected] == [
        "dismiss needs a general's name", 'you have no general "Old Man"',
        "you have no general g7"]
    assert rejected[1]["order"] == shown("Old Man", "dismiss", [], None)


@pytest.mark.parametrize("unit_ids, kind", [("u1", "a string"), (None, "null"),
                                            ({"u1": 1}, "an object")])
def test_assign_needs_a_list_of_unit_ids(unit_ids, kind):
    raw = {"general": "Voss", "action": "assign", "unit_ids": unit_ids, "directive": None}
    valid, rejected = check({"command": [raw]})
    assert valid.command == []
    assert rejected[0]["reason"] == (
        f'unit_ids must be a list of unit ids such as ["u12"], got {kind}')


@pytest.mark.parametrize("general", ["Voss", "Haig"])
def test_assign_needs_a_string_or_null_directive(general):
    valid, rejected = check({"command": [item(general, unit_ids=["u3"], directive=5)]})
    assert valid.command == []
    assert rejected == [{"order": shown(general, "assign", ["u3"], 5),
                         "reason": "directive must be a string or null, got a number"}]


def test_a_bad_unit_id_drops_only_that_id():
    valid, rejected = check({"command": [item("Voss", unit_ids=[7, "u3", "u77", "x", "u9"])]})
    assert valid.command == [CommandItem("assign", "Voss", ["u3"], None)]
    assert rejected == [
        {"order": shown("Voss", "assign", [7], None),
         "reason": 'unit ids must be strings such as "u12", got a number'},
        {"order": shown("Voss", "assign", ["u77"], None),
         "reason": "u77 is not one of your units"},
        {"order": shown("Voss", "assign", ["x"], None),
         "reason": "x is not one of your units"},
        {"order": shown("Voss", "assign", ["u9"], None),
         "reason": "u9 is an enemy unit, not one of yours"},
    ]


def test_under_fog_an_enemy_unit_reads_as_not_yours():
    fog = replace(PAID, fog=True)
    _, rejected = check({"command": [item(None, unit_ids=["u9"])]}, settings=fog,
                        state=staffed(settings=fog))
    assert rejected[0]["reason"] == "u9 is not one of your units"


@pytest.mark.parametrize("name, reason", [
    ("2nd Army", 'the name "2nd Army" must start with a letter'),
    ("Voss!", 'the name "Voss!" has characters that are not allowed; use only letters, '
              "digits, spaces and - ' ."),
    ("g9", 'the name "g9" reads as a general\'s id; give a name such as Voss'),
    ("   ", "a general's name must not be empty"),
])
def test_a_new_name_check_general_name_refuses(name, reason):
    valid, rejected = check({"command": [item(name, unit_ids=["u3"], directive="Hold.")]})
    assert valid.command == [] and [entry["reason"] for entry in rejected] == [reason]


def test_no_more_than_command_max_generals_counting_earlier_items():
    valid, rejected = check({"command": [
        item("Haig", unit_ids=["u3"], directive="Hold."),
        item("Mott", unit_ids=["u4"], directive="Hold."),
        item("Haig", action="dismiss"),
        item("Plumer", unit_ids=["u4"], directive="Hold."),
    ]})
    assert [entry.action for entry in valid.command] == ["appoint", "dismiss", "appoint"]
    assert rejected == [{"order": shown("Mott", "assign", ["u4"], "Hold."),
                         "reason": "you already have 3 generals; dismiss one before you "
                                   "appoint another"}]
    _, rejected = check({"command": [item("Haig", unit_ids=["u3"], directive="x")]},
                        catalog=calm_catalog(command_max_generals=0),
                        state=staffed(generals={}))
    assert rejected[0]["reason"].startswith("you already have 0 generals")


def test_a_new_general_needs_a_unit():
    for unit_ids in ([], ["u77", "u9"]):
        valid, rejected = check({"command": [item("Haig", unit_ids=unit_ids,
                                                  directive="Hold.")]})
        assert valid.command == []
        assert rejected[-1] == {"order": shown("Haig", "assign", unit_ids, "Hold."),
                                "reason": "a new general needs at least one of your units"}


@pytest.mark.parametrize("directive", [None, "", " \n\t "])
def test_a_new_general_needs_a_directive(directive):
    valid, rejected = check({"command": [item("Haig", unit_ids=["u3"], directive=directive)]})
    assert valid.command == []
    assert rejected[0]["reason"] == "a new general needs a directive"


def test_rejections_come_after_unit_orders_and_before_builds():
    valid, rejected = check({
        "unit_orders": [{"unit_ids": ["u77"], "action": "hold", "target": None}],
        "command": [item(None, action="dismiss")],
        "builds": [{"unit_type": "infantry", "region": "r03", "count": 1}]})
    assert [entry["reason"] for entry in rejected] == [
        "u77 is not one of your units", "dismiss needs a general's name",
        "r03 is not a city; units can only be built in cities you own"]


# ---------------------------------------------------------------------------
# What the nation can afford
# ---------------------------------------------------------------------------

def test_builds_are_paid_from_the_points_less_upkeep():
    # 20 points, two paid generals: 8 upkeep, 12 left: one infantry (10).
    raw = {"builds": [{"unit_type": "infantry", "region": "r01", "count": 2}]}
    valid, rejected = check(raw)
    assert valid.builds == [("infantry", "r01")]
    assert rejected[0]["reason"] == ("not enough production points: infantry costs 10, "
                                     "you have 2 left")
    # Free generals cost nothing.
    valid, rejected = check(raw, settings=FREE, state=staffed(settings=FREE))
    assert rejected == [] and len(valid.builds) == 2
    # Without command the same state pays for both.
    off = staffed(settings=OFF, generals={})
    for unit in off.units.values():
        unit.general = None
    valid, rejected = check(raw, settings=OFF, state=off)
    assert rejected == [] and len(valid.builds) == 2


def test_recon_is_paid_from_the_points_less_upkeep():
    fog = replace(PAID, fog=True)
    state = staffed(points=(15, 20), settings=fog)   # upkeep 8, 7 left: no recon (8)
    valid, rejected = validate_orders(state, MAP, CALM, fog, A,
                                      {"recon": [{"region": "r05"}]})
    assert valid.recon == []
    assert rejected[0]["reason"].startswith("not enough production points: a recon")


def test_the_state_given_is_not_changed():
    state = staffed()
    before = copy.deepcopy(state)
    check({"command": [item("Haig", unit_ids=["u3"], directive="x")],
           "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}]}, state=state)
    assert state == before


# ---------------------------------------------------------------------------
# A general's orders (17.5)
# ---------------------------------------------------------------------------

def general(raw, settings=PAID, state=None, general_id="g1", catalog=CALM):
    state = staffed(settings=settings) if state is None else state
    return validate_general_orders(state, MAP, catalog, settings, A, general_id, raw)


def test_a_general_orders_his_units_and_reports():
    valid, rejected = general({
        "unit_orders": [{"unit_ids": ["u2", "u1"], "action": "Move", "target": "r04"},
                        {"unit_ids": ["u2"], "action": "move", "target": "r03"}],
        "report": "  Attacking r04.\nI need guns. "})
    assert rejected == []
    assert valid == GeneralOrders({"u1": UnitOrder("move", "r04"), "u2": UnitOrder("hold")},
                                  "Attacking r04. I need guns.")
    assert list(valid.unit_orders) == ["u1", "u2"]


def test_a_generals_empty_orders():
    assert general(None) == (GeneralOrders(), [])
    valid, rejected = general({"unit_orders": [], "report": "",
                               "builds": [], "message": None, "x": {}, "y": ""})
    assert rejected == [] and valid == GeneralOrders()


def test_an_unknown_general_is_a_bug_in_the_caller():
    with pytest.raises(ValueError):
        general({}, general_id="g9")
    with pytest.raises(ValueError):
        validate_general_orders(staffed(settings=OFF, generals={}), MAP, CALM, OFF, A,
                                "g1", {})


def test_orders_that_are_not_an_object():
    valid, rejected = general(["u1"])
    assert valid == GeneralOrders()
    assert rejected == [{"order": {"orders": ["u1"]},
                         "reason": "orders must be a JSON object with unit_orders and "
                                   "report, got a list; nothing was applied"}]


def test_unit_orders_that_are_not_a_list():
    valid, rejected = general({"unit_orders": "hold", "report": "x"})
    assert valid == GeneralOrders({}, "x")
    assert rejected == [{"order": {"unit_orders": "hold"},
                         "reason": "unit_orders must be a list, got a string; "
                                   "the whole section was ignored"}]


@pytest.mark.parametrize("order, reason", [
    ("hold", "each unit order must be an object with unit_ids, action and target, "
             "got a string"),
    ({"unit_ids": "u1", "action": "hold", "target": None},
     'unit_ids must be a list of unit ids such as ["u12"], got a string'),
    ({"unit_ids": ["u1"], "action": "move", "target": None},
     "a move order needs a target region id"),
    ({"unit_ids": ["u1"], "action": "move", "target": "r99"},
     "r99 is not a region on the map"),
    ({"unit_ids": [5], "action": "hold", "target": None},
     'unit ids must be strings such as "u12", got a number'),
    ({"unit_ids": ["u1"], "action": "land", "target": "r04"},
     'action must be "move" or "hold", got land'),
    ({"unit_ids": ["u1"], "action": "attack", "target": "r04"},
     'action must be "move" or "hold", got attack'),
    ({"unit_ids": ["u9"], "action": "hold", "target": None}, "u9 is not one of your units"),
    ({"unit_ids": ["u77"], "action": "hold", "target": None},
     "u77 is not one of your units"),
    ({"unit_ids": ["u3"], "action": "hold", "target": None},
     "u3 is not under your command"),
    ({"unit_ids": ["u5"], "action": "hold", "target": None},
     "u5 is not under your command"),
])
@pytest.mark.parametrize("fog", [False, True])
def test_a_generals_bad_unit_order(order, reason, fog):
    settings = replace(PAID, fog=fog)
    valid, rejected = general({"unit_orders": [order], "report": "x"}, settings=settings,
                              state=staffed(settings=settings))
    assert valid.unit_orders == {}
    assert [entry["reason"] for entry in rejected] == [reason]


def test_only_the_bad_unit_of_an_order_is_dropped():
    valid, rejected = general({"unit_orders": [
        {"unit_ids": ["u1", "u3", "u2"], "action": "hold", "target": None}], "report": ""})
    assert list(valid.unit_orders) == ["u1", "u2"]
    assert rejected == [{"order": {"unit_ids": ["u3"], "action": "hold", "target": None},
                         "reason": "u3 is not under your command"}]


def test_a_report_that_is_not_a_string():
    valid, rejected = general({"unit_orders": [], "report": ["x"]})
    assert valid.report == ""
    assert rejected == [{"order": {"report": ["x"]},
                         "reason": "report must be a string, got a list; it was ignored"}]


def test_a_long_report_is_cut():
    valid, rejected = general({"report": "y" * 500},
                              catalog=calm_catalog(report_max_chars=40))
    assert rejected == [] and valid.report == "y" * 40


def test_any_other_key_is_rejected_unless_empty():
    valid, rejected = general({"unit_orders": [], "report": "",
                               "builds": [{"unit_type": "infantry"}], "command": [],
                               "message": "Surrender!"})
    assert rejected == [
        {"order": {"builds": [{"unit_type": "infantry"}]},
         "reason": 'a general gives only unit_orders and a report; "builds" was ignored'},
        {"order": {"message": "Surrender!"},
         "reason": 'a general gives only unit_orders and a report; "message" was ignored'}]


# ---------------------------------------------------------------------------
# Schemas (17.4 to 17.6)
# ---------------------------------------------------------------------------

def test_the_general_schema():
    schema = GENERAL_ORDERS_JSON_SCHEMA
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    assert list(schema["properties"]) == ["unit_orders", "report"]
    assert schema["required"] == ["unit_orders", "report"]
    assert schema["properties"]["unit_orders"] == ORDERS_JSON_SCHEMA["properties"]["unit_orders"]
    assert schema["properties"]["unit_orders"]["items"]["properties"]["action"]["enum"] == [
        "move", "hold"]
    assert schema["properties"]["report"]["type"] == "string"


def test_schema_for_a_general_ignores_everything_else():
    assert schema_for({"role": "general"}) is GENERAL_ORDERS_JSON_SCHEMA
    assert schema_for({"role": "general", "fog": True, "economy": True, "navy": True,
                       "command": {"upkeep": 4}}) is GENERAL_ORDERS_JSON_SCHEMA


def test_schema_for_a_leader_without_command_is_orders_schema():
    assert schema_for(None) is orders_schema(False)
    assert schema_for("junk") is orders_schema(False)
    assert schema_for({}) is ORDERS_JSON_SCHEMA
    static = {"fog": True, "economy": True, "navy": True,
              "tech": {"fields": {"armor": {}, "aviation": {}, 3: {}}}}
    assert schema_for(static) == orders_schema(True, True, ("armor", "aviation"), True)
    assert schema_for({"fog": True}) is orders_schema(True)
    assert schema_for({"role": "leader", "fog": False}) is ORDERS_JSON_SCHEMA


COMMAND_PROPERTY = {
    "type": "array",
    "description": "Changes to your generals, applied in order after this turn's unit orders.",
    "items": {
        "type": "object",
        "properties": {
            "general": {"type": ["string", "null"]},
            "action": {"type": "string", "enum": ["assign", "dismiss"]},
            "unit_ids": {"type": "array", "items": {"type": "string"}},
            "directive": {"type": ["string", "null"]},
        },
        "required": ["general", "action", "unit_ids", "directive"],
        "additionalProperties": False,
    },
}


@pytest.mark.parametrize("static, keys", [
    ({}, ["unit_orders", "builds", "command", "commentary"]),
    ({"fog": True}, ["unit_orders", "builds", "recon", "command", "message", "commentary"]),
    ({"economy": True}, ["unit_orders", "builds", "construct", "command", "commentary"]),
    ({"fog": True, "economy": True, "navy": True,
      "tech": {"fields": {"armor": {}, "aviation": {}}}},
     ["unit_orders", "fleet", "builds", "recon", "bomb", "construct", "research",
      "command", "message", "commentary"]),
])
def test_schema_for_a_leader_with_a_staff(static, keys):
    schema = schema_for({**static, "command": {"upkeep": 4}})
    assert list(schema["properties"]) == keys
    assert schema["required"] == keys
    assert schema["properties"]["command"] == COMMAND_PROPERTY
    base = schema_for(static)
    assert {key: value for key, value in schema["properties"].items()
            if key != "command"} == base["properties"]
    assert schema["additionalProperties"] is False
    # The same on every call, and the base schema is untouched.
    assert schema_for({**static, "command": {"upkeep": 0}}) is schema
    assert "command" not in base["properties"]
    assert copy.deepcopy(schema) == schema_for(copy.deepcopy({**static, "command": {}}))


def test_a_generals_stray_keys_are_named_on_one_line_and_counted_past_five():
    # B7 review: the same guard as the adviser's paper (orders._stray_key).
    raw = {"unit_orders": [], "report": "r", "bad\nkey": 1, **{f"k{i}": 1 for i in range(6)}}
    _, rejected = general(raw)
    assert len(rejected) == 6
    assert all("\n" not in r["reason"] for r in rejected)
    assert '"bad key" was ignored' in rejected[0]["reason"]
    assert rejected[5]["reason"] == "2 more keys were ignored"
