import copy
import json
import random
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines.model import (
    BuildItem,
    GameState,
    Settings,
    UnitOrder,
)
from frontlines.orders import (
    MESSAGE_LIMIT,
    ORDERS_JSON_SCHEMA,
    ORDERS_JSON_SCHEMA_FOG,
    ValidOrders,
    orders_schema,
    validate_orders,
)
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


# ---------------------------------------------------------------------------
# Phase 2: recon and message (contracts 7.3, 7.4, 7.6)
# ---------------------------------------------------------------------------

def fogged(run) -> Settings:
    return replace(run[2], fog=True)


def recon(*regions):
    return [{"region": region} for region in regions]


def test_new_fields_default_to_empty():
    assert ValidOrders().recon == [] and ValidOrders().message is None
    assert ValidOrders({}, [], "") == ValidOrders()


def test_recon_accepted_with_fog(run):
    valid, rejections = check(run, {"recon": recon("r08")}, settings=fogged(run))
    assert rejections == []
    assert valid.recon == ["r08"]


def test_recon_rejected_with_fog_off(run):
    valid, rejections = check(run, {"recon": recon("r08") + ["junk"]})
    assert valid.recon == []
    assert rejections == [
        {"order": {"region": "r08"}, "reason": "there is no fog of war in this game"},
        {"order": {"recon": ["junk"]}, "reason": "there is no fog of war in this game"},
    ]


def test_empty_or_missing_recon_is_fine_with_fog_off(run):
    for raw in ({}, {"recon": None}, {"recon": []}, {"message": None}, {"message": "  "}):
        assert check(run, raw) == (ValidOrders(), []), raw


def test_missing_sections_are_fine_with_fog(run):
    for raw in ({}, {"recon": None, "message": None}, {"recon": []}):
        assert check(run, raw, settings=fogged(run)) == (ValidOrders(), []), raw


def test_too_many_recon_missions(run):
    valid, rejections = check(run, {"recon": recon("r08", "r09", "r10")},
                              settings=fogged(run))
    assert valid.recon == ["r08"]
    assert [r["order"] for r in rejections] == [{"region": "r09"}, {"region": "r10"}]
    assert all("at most 1 recon mission a turn" in r["reason"] for r in rejections)


def test_recon_per_turn_comes_from_the_catalog(run):
    game_map, catalog, settings, _, states = run
    catalog = copy.deepcopy(catalog)
    catalog.rules["recon_per_turn"] = 2
    valid, rejections = validate_orders(states[0], game_map, catalog, replace(settings, fog=True),
                                        "ardenia", {"recon": recon("r08", "r08", "r09")})
    assert valid.recon == ["r08", "r08"]     # two missions over one region: both flown, both paid
    assert len(rejections) == 1 and "at most 2 recon missions a turn" in rejections[0]["reason"]


def test_recon_unknown_region_and_malformed_items(run):
    raw = {"recon": [{"region": "r99"}, "r08", {"region": 8}, {}, None, {"region": "r08"}]}
    valid, rejections = check(run, raw, settings=fogged(run))
    assert valid.recon == ["r08"]
    assert [r["order"] for r in rejections] == [
        {"region": "r99"}, {"recon": ["r08"]}, {"region": 8}, {"region": None},
        {"recon": [None]}]
    assert rejections[0]["reason"] == "r99 is not a region on the map"
    assert "must be an object with a region id" in rejections[1]["reason"]
    assert "needs a region id string" in rejections[2]["reason"]


def test_recon_section_of_the_wrong_type_is_dropped(run):
    for settings in (run[2], fogged(run)):
        valid, rejections = check(run, {"recon": {"region": "r08"}}, settings=settings)
        assert valid.recon == []
        assert rejections == [{"order": {"recon": {"region": "r08"}},
                               "reason": "recon must be a list, got an object; "
                                         "the whole section was ignored"}]


def test_recon_is_paid_from_the_points_builds_leave(run):
    # Ardenia has 20 points in state 0. Infantry costs 10, recon 8.
    assert run[4][0].nations["ardenia"].production_points == 20
    raw = {"builds": [build("infantry", "r05")], "recon": recon("r08")}
    valid, rejections = check(run, raw, settings=fogged(run))
    assert rejections == [] and valid.recon == ["r08"]
    assert valid.builds == [("infantry", "r05")]

    raw = {"recon": recon("r08"), "builds": [build("infantry", "r05", 2)]}
    valid, rejections = check(run, raw, settings=fogged(run))
    assert valid.builds == [("infantry", "r05"), ("infantry", "r05")]
    assert valid.recon == []
    assert rejections == [{"order": {"region": "r08"},
                           "reason": "not enough production points: a recon mission "
                                     "costs 8, you have 0 left after builds"}]


def test_second_recon_is_paid_after_the_first(run):
    game_map, catalog, settings, _, states = run
    catalog = copy.deepcopy(catalog)
    catalog.rules["recon_per_turn"] = 3
    valid, rejections = validate_orders(states[0], game_map, catalog, replace(settings, fog=True),
                                        "ardenia", {"recon": recon("r08", "r09", "r10")})
    assert valid.recon == ["r08", "r09"]     # 20 points: 8 + 8, then 4 left
    assert rejections[0]["reason"].endswith("costs 8, you have 4 left after builds")


def test_recon_cost_defaults_when_the_catalog_lacks_it(run):
    game_map, catalog, settings, _, states = run
    catalog = copy.deepcopy(catalog)
    for key in ("recon_cost", "recon_per_turn", "recon_radius", "memory_turns"):
        del catalog.rules[key]
    raw = {"builds": [build("infantry", "r05")], "recon": recon("r08", "r09")}
    valid, rejections = validate_orders(states[0], game_map, catalog, replace(settings, fog=True),
                                        "ardenia", raw)
    assert valid.recon == ["r08"] and len(rejections) == 1


def test_message_with_fog(run):
    valid, rejections = check(run, {"message": "  We come in peace.  "}, settings=fogged(run))
    assert rejections == [] and valid.message == "We come in peace."
    # "None" and "null" are the word for the value (contracts 20.2).
    for blank in ("", "   ", "\n\t", None, "None", " null ", "None.", '"none"'):
        valid, rejections = check(run, {"message": blank}, settings=fogged(run))
        assert rejections == [] and valid.message is None


def test_message_is_cut(run):
    valid, rejections = check(run, {"message": "y" * 5000}, settings=fogged(run))
    assert rejections == [] and valid.message == "y" * MESSAGE_LIMIT
    assert MESSAGE_LIMIT == 1000


def test_message_must_be_a_string(run):
    for settings in (run[2], fogged(run)):
        for bad in (5, ["hi"], {"text": "hi"}, True):
            valid, rejections = check(run, {"message": bad}, settings=settings)
            assert valid.message is None
            assert len(rejections) == 1
            assert rejections[0]["order"] == {"message": bad}
            assert rejections[0]["reason"].startswith("message must be a string or null")


def test_message_rejected_with_fog_off(run):
    valid, rejections = check(run, {"message": "  Surrender.  "})
    assert valid.message is None
    assert rejections == [{"order": {"message": "Surrender."},
                           "reason": "there are no messages in this game"}]


def test_a_rejected_message_leaves_the_rest(run):
    raw = {"builds": [build("infantry", "r05")], "message": 7, "commentary": "ok",
           "recon": recon("r08")}
    valid, rejections = check(run, raw, settings=fogged(run))
    assert valid.builds == [("infantry", "r05")] and valid.recon == ["r08"]
    assert valid.commentary == "ok" and valid.message is None
    assert len(rejections) == 1


def test_fog_fuzz_never_raises(run):
    game_map, catalog, settings, _, states = run
    rng = random.Random(4321)
    for i in range(2000):
        raw = _shaped_junk(rng)
        if isinstance(raw, dict):
            raw["recon"] = rng.choice([
                [{"region": rng.choice(["r05", "r08", "r99", _junk(rng, 2)])}
                 for _ in range(rng.randint(0, 3))],
                _junk(rng, 1), None])
            raw["message"] = rng.choice(["hello", " ", "z" * 3000, _junk(rng, 2), None])
        state = states[i % 5]
        nation = ("ardenia", "valmark")[i % 2]
        fog = bool(i % 3)
        valid, rejections = validate_orders(state, game_map, catalog,
                                            replace(settings, fog=fog), nation, raw)
        json.dumps(rejections, allow_nan=False)
        for rejection in rejections:
            assert isinstance(rejection["order"], dict) and rejection["reason"]
        spent = (sum(catalog.units[t].cost for t, _ in valid.builds)
                 + catalog.rule("recon_cost") * len(valid.recon))
        assert spent <= state.nations[nation].production_points
        assert len(valid.recon) <= catalog.rule("recon_per_turn")
        assert all(region in game_map.regions for region in valid.recon)
        assert valid.message is None or (isinstance(valid.message, str)
                                         and 0 < len(valid.message) <= MESSAGE_LIMIT)
        if not fog:
            assert valid.recon == [] and valid.message is None


def test_phase_1_schema_is_unchanged():
    assert list(ORDERS_JSON_SCHEMA["properties"]) == ["unit_orders", "builds", "commentary"]
    assert ORDERS_JSON_SCHEMA["required"] == ["unit_orders", "builds", "commentary"]
    assert orders_schema(False) is ORDERS_JSON_SCHEMA
    assert orders_schema(True) is ORDERS_JSON_SCHEMA_FOG


def test_fog_schema_adds_recon_and_message():
    schema = ORDERS_JSON_SCHEMA_FOG
    assert list(schema["properties"]) == ["unit_orders", "builds", "recon", "message",
                                          "commentary"]
    assert schema["required"] == list(schema["properties"])
    for key in ("unit_orders", "builds", "commentary"):
        assert schema["properties"][key] == ORDERS_JSON_SCHEMA["properties"][key]
    item = schema["properties"]["recon"]["items"]
    assert schema["properties"]["recon"]["type"] == "array"
    assert item["properties"]["region"]["type"] == "string"
    assert item["required"] == ["region"] and item["additionalProperties"] is False
    assert schema["properties"]["message"]["type"] == ["string", "null"]
    # Building it left phase 1's schema alone.
    assert schema["properties"]["unit_orders"] is not ORDERS_JSON_SCHEMA["properties"]["unit_orders"]


def test_fog_schema_is_plain():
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

    walk(ORDERS_JSON_SCHEMA_FOG)
    json.dumps(ORDERS_JSON_SCHEMA_FOG)


def test_under_fog_an_enemy_unit_is_rejected_like_an_unknown_one(run):
    """Review finding: the rejection reason must not tell a hidden enemy unit
    from an id that does not exist."""
    states = run[4]
    enemy = next(u.id for u in states[0].units.values() if u.nation == "valmark")
    raw = {"unit_orders": [unit_order([enemy, "u999"], "hold")]}
    _, fogged_rejections = check(run, raw, settings=fogged(run))
    assert sorted(r["reason"] for r in fogged_rejections) == sorted([
        f"{enemy} is not one of your units", "u999 is not one of your units"])
    _, plain = check(run, {"unit_orders": [unit_order([enemy], "hold")]})
    assert plain[0]["reason"] == f"{enemy} is an enemy unit, not one of yours"


# ---------------------------------------------------------------------------
# Phase 4 stage A: men and constructions (contracts 10.5)
# ---------------------------------------------------------------------------

from frontlines.model import ConstructionItem  # noqa: E402
from frontlines.orders import (  # noqa: E402
    NO_ECONOMY_REASON,
    ORDERS_JSON_SCHEMA_ECONOMY,
    ORDERS_JSON_SCHEMA_FOG_ECONOMY,
)


def economic(run, fog=False) -> Settings:
    return replace(run[2], economy=True, fog=fog)


def eco_state(run, points=200, men=100, buildings=None, queue=()):
    """Turn 0 of the fixture with the economy on. Ardenia holds r01, r02, r05
    (its capital, a city), r06, r09 and r10 (a city)."""
    state = run[4][0].copy()
    state.economy = True
    for nation in state.nations.values():
        nation.production_points, nation.manpower, nation.manpower_income = points, men, 0
    state.buildings = copy.deepcopy(buildings or {})
    state.construction_queue = [ConstructionItem(*item) for item in queue]
    return state


def site(building, region):
    return {"building": building, "region": region}


def test_construct_defaults_to_empty():
    assert ValidOrders().construct == []


def test_constructions_are_accepted_in_order(run):
    raw = {"construct": [site("fort", "r06"), site("factory", "r05"), site("rail", "r02")]}
    valid, rejections = check(run, raw, state=eco_state(run), settings=economic(run))
    assert rejections == []
    assert valid.construct == [("fort", "r06"), ("factory", "r05"), ("rail", "r02")]


def test_missing_null_or_empty_construct_is_none(run):
    for raw in ({}, {"construct": None}, {"construct": []}):
        for settings in (economic(run), run[2]):
            valid, rejections = check(run, raw, state=eco_state(run), settings=settings)
            assert valid.construct == [] and rejections == []


@pytest.mark.parametrize("item, reason", [
    ("fort", "each construction must be an object with a building and a region, such as "
             '{"building": "fort", "region": "r05"}, got a string'),
    ({"building": "fort"}, "a construction needs a building kind and a region id, both "
                           'strings, such as {"building": "fort", "region": "r05"}'),
    ({"building": 3, "region": "r06"}, "a construction needs a building kind and a region "
                                       'id, both strings, such as {"building": "fort", '
                                       '"region": "r05"}'),
    (site("castle", "r06"), "castle is not a building; the buildings are factory, fort, rail"),
    (site("fort", "r99"), "r99 is not a region on the map"),
    (site("fort", "r03"), "r03 is not a region you own"),
])
def test_bad_construct_items(run, item, reason):
    valid, rejections = check(run, {"construct": [item, site("rail", "r02")]},
                              state=eco_state(run), settings=economic(run))
    expected_order = {"construct": [item]} if not isinstance(item, dict) else item
    assert rejections == [{"order": expected_order, "reason": reason}]
    assert valid.construct == [("rail", "r02")]


def test_one_construction_per_region_at_a_time(run):
    state = eco_state(run, queue=[("ardenia", "factory", "r05", 2)])
    raw = {"construct": [site("fort", "r05"), site("fort", "r06"), site("rail", "r06")]}
    valid, rejections = check(run, raw, state=state, settings=economic(run))
    assert valid.construct == [("fort", "r06")]
    assert rejections == [
        {"order": site("fort", "r05"),
         "reason": "r05 already has a construction under way; one construction per region "
                   "at a time"},
        {"order": site("rail", "r06"),
         "reason": "r06 already has a construction in these orders; one construction per "
                   "region at a time"}]


def test_a_building_at_its_highest_level_cannot_grow(run):
    state = eco_state(run, buildings={"r06": {"fort": 2, "rail": 1}, "r05": {"fort": 1}})
    raw = {"construct": [site("fort", "r06"), site("rail", "r06"), site("fort", "r05")]}
    valid, rejections = check(run, raw, state=state, settings=economic(run))
    assert valid.construct == [("fort", "r05")]
    assert [r["reason"] for r in rejections] == [
        "the fort in r06 is already at level 2, the highest",
        "the rail in r06 is already at level 1, the highest"]


def test_constructions_are_paid_after_builds_and_recon(run):
    # 50 points: an infantry (10), a recon mission (8), then a fort (20); the
    # factory (40) no longer fits, the rail (10) does.
    state = eco_state(run, points=50)
    raw = {"builds": [build("infantry", "r05", 1)], "recon": recon("r08"),
           "construct": [site("fort", "r06"), site("factory", "r05"), site("rail", "r02")]}
    valid, rejections = check(run, raw, state=state, settings=economic(run, fog=True))
    assert valid.builds == [("infantry", "r05")] and valid.recon == ["r08"]
    assert valid.construct == [("fort", "r06"), ("rail", "r02")]
    assert rejections == [{"order": site("factory", "r05"),
                           "reason": "not enough production points: a factory costs 40, "
                                     "you have 12 left after builds and recon"}]


def test_construct_with_the_economy_off_is_rejected_whole(run):
    raw = {"construct": [site("fort", "r06"), site("rail", "r02")],
           "builds": [build("infantry", "r05", 1)]}
    valid, rejections = check(run, raw)
    assert valid.construct == [] and valid.builds == [("infantry", "r05")]
    assert rejections == [{"order": {"construct": [site("fort", "r06"), site("rail", "r02")]},
                           "reason": f"{NO_ECONOMY_REASON}; the whole construct section "
                                     "was ignored"}]


@pytest.mark.parametrize("economy", [True, False])
def test_construct_section_of_the_wrong_type_is_dropped(run, economy):
    settings = economic(run) if economy else run[2]
    valid, rejections = check(run, {"construct": "fort r06"}, state=eco_state(run),
                              settings=settings)
    assert valid.construct == []
    assert rejections == [{"order": {"construct": "fort r06"},
                           "reason": "construct must be a list, got a string; the whole "
                                     "section was ignored"}]


def test_builds_cost_men_with_the_economy_on(run):
    # Infantry needs 10 men: 25 men pay for 2 of 3; the points would pay for all.
    state = eco_state(run, men=25)
    valid, rejections = check(run, {"builds": [build("infantry", "r05", 3),
                                               build("cavalry", "r10", 1)]},
                              state=state, settings=economic(run))
    assert valid.builds == [("infantry", "r05"), ("infantry", "r05")]
    assert rejections == [
        {"order": build("infantry", "r05", 1),
         "reason": "not enough men: infantry needs 10, you have 5 left"},
        {"order": build("cavalry", "r10", 1),
         "reason": "not enough men: cavalry needs 8, you have 5 left"}]


def test_builds_name_the_points_when_points_run_short_first(run):
    state = eco_state(run, points=25, men=100)
    valid, rejections = check(run, {"builds": [build("infantry", "r05", 3)]},
                              state=state, settings=economic(run))
    assert valid.builds == [("infantry", "r05")] * 2
    assert rejections == [{"order": build("infantry", "r05", 1),
                           "reason": "not enough production points: infantry costs 10, "
                                     "you have 5 left"}]


def test_no_unit_cap_with_the_economy_on(run):
    state = eco_state(run, points=1000, men=1000)
    tight = replace(economic(run), unit_cap=10)
    valid, rejections = check(run, {"builds": [build("infantry", "r05", 6)]},
                              state=state, settings=tight)
    assert rejections == [] and len(valid.builds) == 6
    # The cap still applies with the economy off.
    _, rejections = check(run, {"builds": [build("infantry", "r05", 6)]},
                          state=state, settings=replace(tight, economy=False))
    assert rejections and rejections[0]["reason"].startswith("unit cap reached")


def test_economy_fuzz_never_raises(run):
    rng = random.Random(7)
    state = eco_state(run, buildings={"r06": {"fort": 1}}, queue=[("ardenia", "rail", "r02", 1)])
    for settings in (economic(run), economic(run, fog=True), run[2]):
        for _ in range(300):
            raw = {"construct": [_shaped_junk(rng) if rng.random() < 0.5 else _junk(rng)
                                 for _ in range(rng.randrange(4))],
                   "builds": [_shaped_junk(rng)]}
            valid, rejections = validate_orders(state, run[0], run[1], settings, "ardenia", raw)
            json.dumps(rejections)
            assert all(b in run[1].buildings for b, _ in valid.construct)


def test_economy_schemas():
    assert orders_schema(False, economy=False) is ORDERS_JSON_SCHEMA
    assert orders_schema(True, economy=False) is ORDERS_JSON_SCHEMA_FOG
    assert orders_schema(False, economy=True) is ORDERS_JSON_SCHEMA_ECONOMY
    assert orders_schema(True, economy=True) is ORDERS_JSON_SCHEMA_FOG_ECONOMY
    assert list(ORDERS_JSON_SCHEMA_ECONOMY["properties"]) == [
        "unit_orders", "builds", "construct", "commentary"]
    assert list(ORDERS_JSON_SCHEMA_FOG_ECONOMY["properties"]) == [
        "unit_orders", "builds", "recon", "construct", "message", "commentary"]
    for schema, base in ((ORDERS_JSON_SCHEMA_ECONOMY, ORDERS_JSON_SCHEMA),
                         (ORDERS_JSON_SCHEMA_FOG_ECONOMY, ORDERS_JSON_SCHEMA_FOG)):
        assert schema["required"] == list(schema["properties"])
        for key in base["properties"]:
            assert schema["properties"][key] == base["properties"][key]
        construct = schema["properties"]["construct"]
        assert construct["type"] == "array"
        assert construct["items"]["required"] == ["building", "region"]
        assert construct["items"]["additionalProperties"] is False
        assert {p["type"] for p in construct["items"]["properties"].values()} == {"string"}
    # Building them left the earlier schemas alone.
    assert "construct" not in ORDERS_JSON_SCHEMA["properties"]
    assert "construct" not in ORDERS_JSON_SCHEMA_FOG["properties"]


def test_economy_schemas_are_plain():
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

    for schema in (ORDERS_JSON_SCHEMA_ECONOMY, ORDERS_JSON_SCHEMA_FOG_ECONOMY):
        walk(schema)
        json.dumps(schema)


# ---------------------------------------------------------------------------
# Phase 4 stage B: oil and steel (contracts 11.4)
# ---------------------------------------------------------------------------

def deposit_map(run):
    """The fixture map with two deposits, so oil and steel are in play."""
    game_map = copy.deepcopy(run[0])
    game_map.regions["r06"].resources["oil"] = 1
    game_map.regions["r03"].resources["steel"] = 1
    return game_map


def res_state(run, oil=20, steel=20, points=500, men=500, **kw):
    state = eco_state(run, points=points, men=men, **kw)
    for nation in state.nations.values():
        nation.oil, nation.steel, nation.oil_income, nation.steel_income = oil, steel, 0, 0
    return state


def res_check(run, raw, state, fog=False):
    return validate_orders(state, deposit_map(run), run[1], economic(run, fog=fog),
                           "ardenia", raw)


def test_resource_costs_are_ignored_without_deposits(run):
    # A stage A game: the tank's oil and steel cost nothing, the reasons are stage A's.
    state = eco_state(run, points=60, men=100)
    valid, rejections = check(run, {"builds": [build("tank", "r05", 3)]},
                              state=state, settings=economic(run))
    assert valid.builds == [("tank", "r05")] * 2
    assert rejections == [{"order": build("tank", "r05", 1),
                           "reason": "not enough production points: tank costs 30, "
                                     "you have 0 left"}]


def test_builds_accepted_while_oil_and_steel_last(run):
    valid, rejections = res_check(run, {"builds": [build("tank", "r05", 2),
                                                   build("artillery", "r10", 2)]},
                                  res_state(run, oil=4, steel=6))
    assert rejections == []
    assert valid.builds == [("tank", "r05")] * 2 + [("artillery", "r10")] * 2


def test_a_build_count_is_cut_to_the_oil(run):
    # Tanks need 2 oil each: 5 oil pays for 2 of 3; points, men and steel would pay for 3.
    valid, rejections = res_check(run, {"builds": [build("tank", "r05", 3)]},
                                  res_state(run, oil=5))
    assert valid.builds == [("tank", "r05")] * 2
    assert rejections == [{"order": build("tank", "r05", 1),
                           "reason": "not enough oil (needs 2, has 1)"}]


def test_a_build_count_is_cut_to_the_steel(run):
    valid, rejections = res_check(run, {"builds": [build("tank", "r05", 2)]},
                                  res_state(run, steel=3))
    assert valid.builds == [("tank", "r05")]
    assert rejections == [{"order": build("tank", "r05", 1),
                           "reason": "not enough steel (needs 2, has 1)"}]


def test_artillery_then_a_tank_share_the_steel(run):
    valid, rejections = res_check(run, {"builds": [build("artillery", "r05", 1),
                                                   build("tank", "r05", 1),
                                                   build("infantry", "r05", 1)]},
                                  res_state(run, steel=2))
    assert valid.builds == [("artillery", "r05"), ("infantry", "r05")]
    assert rejections == [{"order": build("tank", "r05", 1),
                           "reason": "not enough steel (needs 2, has 1)"}]


@pytest.mark.parametrize("stock, named", [
    # Everything short for the second tank: points are named first.
    (dict(points=50, men=10, oil=3, steel=3), "not enough production points: tank costs 30, "
                                              "you have 20 left"),
    (dict(men=10, oil=3, steel=3), "not enough men: tank needs 6, you have 4 left"),
    (dict(oil=3, steel=3), "not enough oil (needs 2, has 1)"),
    (dict(steel=3), "not enough steel (needs 2, has 1)"),
    # Points could pay for one more tank, oil for none: oil ran out first.
    (dict(points=70, oil=2), "not enough oil (needs 2, has 0)"),
])
def test_the_first_of_points_men_oil_steel_that_runs_short_is_named(run, stock, named):
    valid, rejections = res_check(run, {"builds": [build("tank", "r05", 3)]},
                                  res_state(run, **stock))
    assert len(valid.builds) == 1
    assert rejections == [{"order": build("tank", "r05", 2), "reason": named}]


def test_constructions_are_limited_by_steel(run):
    # Factories need 2 steel each; forts and rail none.
    raw = {"construct": [site("factory", "r05"), site("factory", "r10"), site("fort", "r06")]}
    valid, rejections = res_check(run, raw, res_state(run, steel=3))
    assert valid.construct == [("factory", "r05"), ("fort", "r06")]
    assert rejections == [{"order": site("factory", "r10"),
                           "reason": "not enough steel (needs 2, has 1)"}]


def test_constructions_pay_steel_after_the_builds(run):
    raw = {"builds": [build("tank", "r05", 1)], "construct": [site("factory", "r05")]}
    valid, rejections = res_check(run, raw, res_state(run, steel=3))
    assert valid.builds == [("tank", "r05")] and valid.construct == []
    assert rejections == [{"order": site("factory", "r05"),
                           "reason": "not enough steel (needs 2, has 1)"}]


def test_a_construction_short_of_points_and_steel_names_the_points(run):
    raw = {"construct": [site("factory", "r05")]}
    valid, rejections = res_check(run, raw, res_state(run, points=30, steel=0))
    assert valid.construct == []
    assert rejections[0]["reason"].startswith("not enough production points")


def test_a_missing_stockpile_counts_as_empty(run):
    # Only a state that disagrees with its map; validation rejects, never raises.
    state = res_state(run)
    state.nations["ardenia"].oil = None
    valid, rejections = res_check(run, {"builds": [build("tank", "r05", 1)]}, state)
    assert valid.builds == [] and rejections[0]["reason"] == "not enough oil (needs 2, has 0)"


def test_resources_fuzz_validated_orders_always_resolve():
    """Random orders on a generated map with deposits and small stockpiles,
    validated for both nations and resolved, turn after turn: the engine
    never raises on what validation accepted (it raises on an unpayable
    order), and the oil and steel limits are actually exercised."""
    from frontlines.engine.resolve import resolve_turn
    from frontlines.mapgen import generate_map
    from frontlines.model import load_default_catalog, uses_resources
    from frontlines.setup import initial_state

    catalog = load_default_catalog()
    rng = random.Random(11)
    seen = {"tank": 0, "artillery": 0, "factory": 0, "oil": 0, "steel": 0}
    for seed in range(4):
        game_map = generate_map(seed, 16, economy=True)
        settings = Settings(seed=seed, economy=True, fog=bool(seed % 2), max_turns=30,
                            starting_oil=rng.randrange(5), starting_steel=rng.randrange(5))
        assert uses_resources(game_map, settings)
        state = initial_state(game_map, catalog, settings)
        regions = sorted(game_map.regions)
        for _ in range(8):
            orders = {}
            for nation in sorted(state.nations):
                state.nations[nation].production_points += rng.randrange(200)
                kinds = sorted(catalog.for_settings(settings).units) + ["tank", "tank"]       # tanks more often
                raw = {
                    "builds": [build(rng.choice(kinds), rng.choice(regions),
                                     rng.randrange(1, 4))
                               for _ in range(rng.randrange(5))],
                    "construct": [site(rng.choice(
                                           sorted(catalog.for_settings(settings).buildings)),
                                       rng.choice(regions))
                                  for _ in range(rng.randrange(5))],
                }
                valid, rejections = validate_orders(state, game_map, catalog, settings,
                                                    nation, raw)
                for unit_type, _ in valid.builds:
                    seen[unit_type] = seen.get(unit_type, 0) + 1
                seen["factory"] += sum(1 for kind, _ in valid.construct if kind == "factory")
                for rejection in rejections:
                    for kind in ("oil", "steel"):
                        seen[kind] += rejection["reason"].startswith(f"not enough {kind}")
                orders[nation] = valid
            state = resolve_turn(state, game_map, catalog, settings, orders).state
            for nation in state.nations.values():
                assert nation.oil >= 0 and nation.steel >= 0
            if state.status != "running":
                break
    assert all(seen[key] > 0 for key in ("tank", "artillery", "factory", "oil", "steel")), seen


def test_a_construction_names_oil_before_steel(run):
    # No building in the catalog costs oil, so give the fort both.
    from frontlines.model import Catalog

    catalog = Catalog.from_dict(run[1].to_dict())
    catalog.buildings["fort"].oil = catalog.buildings["fort"].steel = 1
    state = res_state(run, oil=0, steel=0)
    valid, rejections = validate_orders(state, deposit_map(run), catalog, economic(run),
                                        "ardenia", {"construct": [site("fort", "r06")]})
    assert valid.construct == []
    assert rejections == [{"order": site("fort", "r06"),
                           "reason": "not enough oil (needs 1, has 0)"}]
    state = res_state(run, oil=1, steel=0)
    valid, rejections = validate_orders(state, deposit_map(run), catalog, economic(run),
                                        "ardenia", {"construct": [site("fort", "r06"),
                                                                  site("fort", "r05")]})
    assert valid.construct == [] and [r["reason"] for r in rejections] == [
        "not enough steel (needs 1, has 0)"] * 2
