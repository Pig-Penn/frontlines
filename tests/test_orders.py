import json
import random
from pathlib import Path

import pytest

from frontlines.model import (
    BuildItem,
    GameState,
    Settings,
    UnitOrder,
)
from frontlines.orders import ORDERS_JSON_SCHEMA, ValidOrders, validate_orders
from frontlines.storage import RunDir

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"


@pytest.fixture(scope="module")
def run():
    run_dir = RunDir(FIXTURE)
    game_map = run_dir.load_map()
    catalog = run_dir.load_catalog()
    settings = Settings.from_dict(run_dir.read_manifest()["settings"])
    turns = [run_dir.read_turn(n) for n in range(6)]
    states = [GameState.from_dict(t["state"]) for t in turns]
    return game_map, catalog, settings, turns, states


def check(run, raw, nation="ardenia", state_index=0, state=None, settings=None):
    game_map, catalog, default_settings, _, states = run
    state = state if state is not None else states[state_index]
    return validate_orders(state, game_map, catalog, settings or default_settings,
                           nation, raw)


def unit_order(ids, action, target=None):
    return {"unit_ids": ids, "action": action, "target": target}


def build(unit_type, region, count=1):
    return {"unit_type": unit_type, "region": region, "count": count}


# ---------------------------------------------------------------------------
# Basics
# ---------------------------------------------------------------------------

def test_none_gives_empty_orders(run):
    valid, rejections = check(run, None)
    assert valid == ValidOrders({}, [], "")
    assert rejections == []


def test_good_orders_are_accepted(run):
    raw = {
        "unit_orders": [unit_order(["u3", "u4"], "move", "r07"),
                        unit_order(["u1"], "hold", None)],
        "builds": [build("infantry", "r05", 2)],
        "commentary": "  Forward.  ",
    }
    valid, rejections = check(run, raw)
    assert rejections == []
    assert valid.unit_orders == {"u1": UnitOrder("hold"),
                                 "u3": UnitOrder("move", "r07"),
                                 "u4": UnitOrder("move", "r07")}
    assert list(valid.unit_orders) == ["u1", "u3", "u4"]
    assert valid.builds == [("infantry", "r05"), ("infantry", "r05")]
    assert valid.commentary == "Forward."


def test_unit_orders_sorted_numerically(run):
    raw = {"unit_orders": [unit_order(["u16"], "hold"), unit_order(["u9", "u10"], "hold")]}
    valid, _ = check(run, raw, nation="valmark")
    assert list(valid.unit_orders) == ["u9", "u10", "u16"]


def test_missing_and_null_sections_are_empty(run):
    assert check(run, {}) == (ValidOrders({}, [], ""), [])
    raw = {"unit_orders": None, "builds": None, "commentary": None}
    assert check(run, raw) == (ValidOrders({}, [], ""), [])


def test_commentary_is_cut(run):
    valid, rejections = check(run, {"commentary": "x" * 2000})
    assert rejections == []
    assert valid.commentary == "x" * 500


def test_last_order_for_a_unit_wins(run):
    raw = {"unit_orders": [unit_order(["u3", "u4"], "move", "r07"),
                           unit_order(["u4"], "hold"),
                           unit_order(["u3", "u3"], "move", "r02")]}
    valid, rejections = check(run, raw)
    assert rejections == []
    assert valid.unit_orders == {"u3": UnitOrder("move", "r02"), "u4": UnitOrder("hold")}


def test_move_to_own_region_becomes_hold(run):
    valid, rejections = check(run, {"unit_orders": [unit_order(["u1", "u3"], "move", "r05")]})
    assert rejections == []
    assert valid.unit_orders == {"u1": UnitOrder("hold"), "u3": UnitOrder("move", "r05")}


def test_hold_ignores_target(run):
    valid, rejections = check(run, {"unit_orders": [unit_order(["u1"], "hold", "r99")]})
    assert rejections == []
    assert valid.unit_orders == {"u1": UnitOrder("hold")}


# ---------------------------------------------------------------------------
# Every rejection rule in section 4
# ---------------------------------------------------------------------------

def test_unknown_unit_id_is_narrowed(run):
    raw = {"unit_orders": [unit_order(["u3", "u99", "u4"], "move", "r07")]}
    valid, rejections = check(run, raw)
    assert valid.unit_orders == {"u3": UnitOrder("move", "r07"), "u4": UnitOrder("move", "r07")}
    assert rejections == [{"order": unit_order(["u99"], "move", "r07"),
                           "reason": "u99 is not one of your units"}]


def test_enemy_unit_is_rejected(run):
    raw = {"unit_orders": [unit_order(["u9", "u1"], "hold")]}
    valid, rejections = check(run, raw)
    assert valid.unit_orders == {"u1": UnitOrder("hold")}
    assert rejections[0]["order"] == unit_order(["u9"], "hold")
    assert "not one of yours" in rejections[0]["reason"]


def test_malformed_and_non_string_ids(run):
    raw = {"unit_orders": [unit_order(["U1", "u01x", 7, None, ["u1"], "u1"], "hold")]}
    valid, rejections = check(run, raw)
    assert valid.unit_orders == {"u1": UnitOrder("hold")}
    assert len(rejections) == 5
    assert [r["order"]["unit_ids"] for r in rejections] == [["U1"], ["u01x"], [7], [None], [["u1"]]]
    assert rejections[2]["reason"] == 'unit ids must be strings such as "u12", got a number'


def test_bad_action_rejects_item(run):
    raw = {"unit_orders": [unit_order(["u1", "u3"], "attack", "r07")]}
    valid, rejections = check(run, raw)
    assert valid.unit_orders == {}
    assert len(rejections) == 1
    assert rejections[0]["order"] == unit_order(["u1", "u3"], "attack", "r07")
    assert rejections[0]["reason"] == 'action must be "move" or "hold", got attack'


def test_move_without_target(run):
    for target in (None,):
        valid, rejections = check(run, {"unit_orders": [unit_order(["u1"], "move", target)]})
        assert valid.unit_orders == {}
        assert rejections[0]["reason"] == "a move order needs a target region id"


def test_move_to_unknown_target(run):
    for target in ("r99", 7, ["r07"], {"id": "r07"}):
        valid, rejections = check(run, {"unit_orders": [unit_order(["u1"], "move", target)]})
        assert valid.unit_orders == {}
        assert len(rejections) == 1
        assert rejections[0]["reason"].endswith("is not a region on the map")


def test_unit_ids_not_a_list(run):
    valid, rejections = check(run, {"unit_orders": [unit_order("u1", "hold")]})
    assert valid.unit_orders == {}
    assert rejections[0]["order"] == unit_order("u1", "hold")


def test_item_not_an_object(run):
    valid, rejections = check(run, {"unit_orders": ["u1 hold", None],
                                    "builds": [["infantry", "r05", 1]]})
    assert valid == ValidOrders({}, [], "")
    assert [r["order"] for r in rejections] == [
        {"unit_orders": ["u1 hold"]}, {"unit_orders": [None]},
        {"builds": [["infantry", "r05", 1]]}]


def test_unknown_unit_type(run):
    valid, rejections = check(run, {"builds": [build("bomber", "r05"), build(None, "r05")]})
    assert valid.builds == []
    assert rejections[0] == {
        "order": build("bomber", "r05"),
        "reason": "bomber is not a unit type; the types are artillery, cavalry, infantry, tank"}
    assert len(rejections) == 2


def test_build_region_must_be_an_owned_city(run):
    raw = {"builds": [build("infantry", "r06"),      # own, not a city
                      build("infantry", "r08"),      # enemy capital
                      build("infantry", "r99"),      # no such region
                      build("infantry", 5)]}
    valid, rejections = check(run, raw)
    assert valid.builds == []
    reasons = [r["reason"] for r in rejections]
    assert reasons[0] == "r06 is not a city; units can only be built in cities you own"
    assert reasons[1] == "r08 is not a city you own"
    assert reasons[2] == "r99 is not a region on the map"
    assert reasons[3] == "5 is not a region on the map"


def test_owned_city_follows_current_ownership(run):
    # Brackford (r10) started Ardenian but Valmark holds it in state 3.
    valid, rejections = check(run, {"builds": [build("infantry", "r10")]}, state_index=3)
    assert valid.builds == []
    assert rejections[0]["reason"] == "r10 is not a city you own"
    valid, rejections = check(run, {"builds": [build("infantry", "r10")]},
                              nation="valmark", state_index=3)
    assert rejections == []
    assert valid.builds == [("infantry", "r10")]


def test_count_rules(run):
    raw = {"builds": [build("infantry", "r05", 0), build("infantry", "r05", -3),
                      build("infantry", "r05", "2"), build("infantry", "r05", True),
                      build("infantry", "r05", 1.5), build("infantry", "r05", float("nan"))]}
    valid, rejections = check(run, raw)
    assert valid.builds == []
    reasons = [r["reason"] for r in rejections]
    assert reasons[0] == "count must be at least 1, got 0"
    assert reasons[1] == "count must be at least 1, got -3"
    assert reasons[2] == "count must be a whole number, got 2"
    assert all(reason.startswith("count must be a whole number") for reason in reasons[3:])
    json.dumps(rejections, allow_nan=False)


def test_count_defaults_and_whole_floats(run):
    raw = {"builds": [{"unit_type": "infantry", "region": "r05"},
                      {"unit_type": "infantry", "region": "r05", "count": 1.0}]}
    valid, rejections = check(run, raw)
    assert rejections == []
    assert valid.builds == [("infantry", "r05")] * 2


def test_points_are_spent_in_order(run):
    # Ardenia starts with 20 points.
    raw = {"builds": [build("tank", "r05"), build("infantry", "r05"),
                      build("cavalry", "r10"), build("infantry", "r10")]}
    valid, rejections = check(run, raw)
    assert valid.builds == [("infantry", "r05"), ("infantry", "r10")]
    assert rejections == [
        {"order": build("tank", "r05", 1),
         "reason": "not enough production points: tank costs 30, you have 20 left"},
        {"order": build("cavalry", "r10", 1),
         "reason": "not enough production points: cavalry costs 12, you have 10 left"},
    ]


def test_partial_count(run):
    valid, rejections = check(run, {"builds": [build("infantry", "r05", 3)]})
    assert valid.builds == [("infantry", "r05")] * 2
    assert rejections == [{"order": build("infantry", "r05", 1),
                           "reason": "not enough production points: infantry costs 10, "
                                     "you have 0 left"}]


def test_huge_count(run):
    valid, rejections = check(run, {"builds": [build("infantry", "r05", 10 ** 30)]})
    assert len(valid.builds) == 2
    assert len(rejections) == 1
    json.dumps(rejections, allow_nan=False)


def test_a_count_too_long_to_print_is_described_not_printed(run):
    """str() of an int raises past 4300 digits; validation must not."""
    for count in (10 ** 5000, 2 ** 20000):
        valid, rejections = check(run, {"builds": [build("infantry", "r05", count)]})
        assert len(valid.builds) == 2                     # what the points allow
        assert rejections[0]["order"] == build("infantry", "r05", "a huge number")
        assert "not enough production points" in rejections[0]["reason"]
        json.dumps(rejections, allow_nan=False)
    # Wherever a leader can put a number, a giant one is survivable.
    giant = -(10 ** 5000)
    valid, rejections = check(run, {
        "unit_orders": [{"unit_ids": [giant], "action": giant, "target": giant}, giant],
        "builds": [build("infantry", "r05", giant), build(giant, giant, 1), giant],
        "commentary": giant, giant: giant})
    assert valid.builds == [] and valid.unit_orders == {}
    assert len(rejections) == 6
    assert len(json.dumps(rejections, allow_nan=False)) < 2000
    # Long but printable ints are still echoed as text.
    _, rejections = check(run, {"builds": [build("infantry", "r05", 10 ** 100)]})
    assert rejections[0]["order"]["count"] == str(10 ** 100 - 2)


def test_unit_cap(run):
    game_map, catalog, settings, _, states = run
    state = states[0].copy()
    state.nations["ardenia"].production_points = 1000
    tight = Settings(seed=42, unit_cap=10)
    # 8 units alive and one queued: room for one more.
    state.build_queue.append(BuildItem("ardenia", "infantry", "r05", 1))
    valid, rejections = check(run, {"builds": [build("infantry", "r05", 3)]},
                              state=state, settings=tight)
    assert valid.builds == [("infantry", "r05")]
    assert rejections == [{"order": build("infantry", "r05", 2),
                           "reason": "unit cap reached: you have 10 units alive or "
                                     "queued and the cap is 10"}]
    # The other nation's queue does not count against this one.
    state.build_queue.append(BuildItem("valmark", "infantry", "r08", 1))
    valid, _ = check(run, {"builds": [build("infantry", "r05", 1)]},
                     state=state, settings=tight)
    assert valid.builds == [("infantry", "r05")]


def test_free_unit_type_bounded_by_cap(run):
    game_map, catalog, settings, _, states = run
    from dataclasses import replace
    cheap = replace(catalog, units=dict(catalog.units))
    cheap.units["infantry"] = replace(catalog.units["infantry"], cost=0)
    valid, rejections = validate_orders(states[0], game_map, cheap, Settings(seed=1, unit_cap=12),
                                        "ardenia", {"builds": [build("infantry", "r05", 10 ** 9)]})
    assert len(valid.builds) == 4
    assert rejections[0]["reason"].startswith("unit cap reached")


def test_whole_object_wrong_type(run):
    for raw in ([], "orders", 3, True, 2.5):
        valid, rejections = check(run, raw)
        assert valid == ValidOrders({}, [], "")
        assert len(rejections) == 1
        assert rejections[0]["reason"].startswith("orders must be a JSON object")
        assert list(rejections[0]["order"]) == ["orders"]


def test_section_wrong_type_drops_only_that_section(run):
    raw = {"unit_orders": {"u1": "hold"}, "builds": [build("infantry", "r05")],
           "commentary": 12}
    valid, rejections = check(run, raw)
    assert valid.unit_orders == {}
    assert valid.builds == [("infantry", "r05")]
    assert valid.commentary == ""
    assert [list(r["order"]) for r in rejections] == [["unit_orders"], ["commentary"]]
    raw = {"unit_orders": [unit_order(["u1"], "hold")], "builds": "infantry"}
    valid, rejections = check(run, raw)
    assert valid.unit_orders == {"u1": UnitOrder("hold")}
    assert rejections[0]["order"] == {"builds": "infantry"}


# ---------------------------------------------------------------------------
# Agreement with the hand-made fixture run
# ---------------------------------------------------------------------------

def test_fixture_orders_agree_with_records(run):
    game_map, catalog, settings, turns, states = run
    for n in range(1, 6):
        record = turns[n]["record"]
        events = record["events"]
        for nation in ("ardenia", "valmark"):
            valid, rejections = validate_orders(states[n - 1], game_map, catalog, settings,
                                                nation, record["orders"][nation])
            assert [r["order"] for r in rejections] == \
                [r["order"] for r in record["rejections"][nation]], (n, nation)
            expected_orders = {}
            for event in events:
                if event["type"] == "order_set" and event["nation"] == nation:
                    for uid in event["units"]:
                        expected_orders[uid] = UnitOrder.from_dict(event["order"])
            assert valid.unit_orders == expected_orders, (n, nation)
            expected_builds = [(e["unit_type"], e["region"]) for e in events
                               if e["type"] == "build_started" and e["nation"] == nation]
            assert valid.builds == expected_builds, (n, nation)


# ---------------------------------------------------------------------------
# Never raises
# ---------------------------------------------------------------------------

# Ints too long for str(): more than 4300 digits. Built once; they are slow to make.
GIANT, MINUS_GIANT = 10 ** 5000, -(10 ** 6000)


def _junk(rng, depth=0):
    choices = [None, True, False, 0, -1, 10 ** 40, GIANT, MINUS_GIANT, 2.5,
               float("nan"), float("inf"),
               "", "u1", "u3", "u9", "u99", "r05", "r07", "r99", "move", "hold",
               "infantry", "tank", "x" * 1000, "\x00\n\"", 3, 1]
    if depth < 4 and rng.random() < 0.5:
        if rng.random() < 0.5:
            return [_junk(rng, depth + 1) for _ in range(rng.randint(0, 5))]
        keys = ["unit_orders", "builds", "commentary", "unit_ids", "action", "target",
                "unit_type", "region", "count", "zzz", 7]
        return {rng.choice(keys) if not isinstance(rng.choice(keys), int) else "k":
                _junk(rng, depth + 1) for _ in range(rng.randint(0, 6))}
    return rng.choice(choices)


def _shaped_junk(rng):
    def pick():
        return _junk(rng, 2)
    unit_orders = [
        {"unit_ids": rng.choice([[rng.choice(["u1", "u3", "u9", "u99", pick()])
                                  for _ in range(rng.randint(0, 4))], pick()]),
         "action": rng.choice(["move", "hold", pick()]),
         "target": rng.choice(["r05", "r07", "r99", None, pick()])}
        for _ in range(rng.randint(0, 4))
    ]
    builds = [
        {"unit_type": rng.choice(["infantry", "tank", "cavalry", pick()]),
         "region": rng.choice(["r05", "r10", "r08", "r06", pick()]),
         "count": rng.choice([1, 2, 0, -1, 10 ** 12, GIANT, 1.0, pick()])}
        for _ in range(rng.randint(0, 4))
    ]
    raw = {"unit_orders": unit_orders, "builds": builds, "commentary": pick()}
    for key in list(raw):
        if rng.random() < 0.15:
            raw[key] = pick()
    return raw


def test_fuzz_never_raises(run):
    game_map, catalog, settings, _, states = run
    rng = random.Random(1234)
    for i in range(3000):
        raw = _junk(rng) if i % 2 else _shaped_junk(rng)
        state = states[i % 5]
        nation = ("ardenia", "valmark")[i % 2]
        valid, rejections = validate_orders(state, game_map, catalog, settings, nation, raw)
        assert isinstance(valid, ValidOrders)
        json.dumps(rejections, allow_nan=False)
        for rejection in rejections:
            assert set(rejection) == {"order", "reason"}
            assert isinstance(rejection["order"], dict)
            assert isinstance(rejection["reason"], str) and rejection["reason"]
            assert len(rejection["reason"]) < 300
        for uid, order in valid.unit_orders.items():
            assert state.units[uid].nation == nation
            assert order.type in ("hold", "move")
            if order.type == "move":
                assert order.target in game_map.regions
        spent = sum(catalog.units[t].cost for t, _ in valid.builds)
        assert spent <= state.nations[nation].production_points
        for _, region in valid.builds:
            assert game_map.regions[region].city and state.owners[region] == nation
        assert isinstance(valid.commentary, str) and len(valid.commentary) <= 500


def test_self_referencing_input_does_not_raise(run):
    loop = []
    loop.append(loop)
    raw = {"unit_orders": [{"unit_ids": loop, "action": loop, "target": loop}], "builds": loop}
    valid, rejections = check(run, raw)
    json.dumps(rejections, allow_nan=False)


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

def test_schema_is_plain():
    banned = {"minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum",
              "exclusiveMinimum", "exclusiveMaximum", "pattern", "multipleOf"}

    def walk(node):
        if isinstance(node, dict):
            assert not banned & set(node), node
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert sorted(node["required"]) == sorted(node["properties"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(ORDERS_JSON_SCHEMA)
    json.dumps(ORDERS_JSON_SCHEMA)
    item = ORDERS_JSON_SCHEMA["properties"]["unit_orders"]["items"]
    assert item["properties"]["target"]["type"] == ["string", "null"]
