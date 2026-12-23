"""battle/orders.py: orders are checked, never trusted, and the JSON schemas say
the same (battle contracts section 7.1)."""

import json
import random

import pytest

from frontlines.battle import orders, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import STYLES, ScriptedCommander
from frontlines.battle.model import ABANDONED, SIDES
from frontlines.battle.parts import check_force, load_catalog

CATALOG = load_catalog()
ARENA = generate_arena(3)


@pytest.fixture
def world():
    """a: four guns and three tanks; b: tanks, of which a knows b1 and a wreck b2."""
    build = {"a": ScriptedCommander("ambusher", infantry=False), "b": ScriptedCommander("steady", infantry=False)}
    world = sim.new_world(CATALOG, ARENA, {
        side: check_force(CATALOG, ARENA, side, build[side].build(CATALOG, ARENA, side)) for side in SIDES}, 3)
    for uid, status in (("b1", "fighting"), ("b2", ABANDONED)):
        world.known["a"][uid] = {"seen": True, "t": 0.0, "pos": [800.0, 500.0, 5.0], "vel": [0.0, 0.0, 0.0],
                                 "status": status, "by": []}
    return world


def gun_and_tank(world):
    fixed = [m.id for m in world.fighting("a") if world.spec(m).fixed]
    return fixed[0], next(m.id for m in world.fighting("a") if m.id not in fixed)


def check(world, *entries):
    return orders.check_orders(world, "a", {"orders": list(entries), "plan": "x"})


def test_good_orders(world):
    _, tank = gun_and_tank(world)
    place = ARENA.places[0]
    got, bad = check(world, {"units": [tank], "action": "Move", "to": f" {place['name'].upper()} ",
                             "speed": "careful", "face": [10, 20]})
    assert not bad
    assert got == {tank: {"action": "move", "fire": "free", "speed": "careful", "place": place["name"],
                          "to": [float(place["x"]), float(place["y"])], "face": [10.0, 20.0]}}
    got, bad = check(world, {"units": [tank], "action": "attack", "target": "B1", "fire": "return"})
    assert not bad and got[tank] == {"action": "attack", "fire": "return", "speed": "full", "target": "b1"}
    for action in ("hold", "cover", "retreat"):
        got, bad = check(world, {"units": [tank], "action": action})
        assert not bad and got[tank]["action"] == action
    got, bad = check(world, {"units": "all", "action": "hold"})
    assert not bad and list(got) == [m.id for m in world.fighting("a")]
    assert json.loads(json.dumps(got)) == got


def test_never_is_another_word_for_holding_fire(world):
    """Models take "hold" for a steady aim, so they are offered "never"."""
    _, tank = gun_and_tank(world)
    for word in ("never", "Never", "hold"):
        got, bad = check(world, {"units": [tank], "action": "hold", "fire": word})
        assert not bad and got[tank]["fire"] == "hold"
    text = json.dumps(orders.orders_schema(["a1"], ["b1"], ARENA))
    assert '"never"' in text and '"free", "hold"' not in text and '"return", "hold"' not in text


def test_the_last_order_for_a_unit_counts(world):
    _, tank = gun_and_tank(world)
    got, _ = check(world, {"units": [tank], "action": "hold"}, {"units": [tank], "action": "retreat"})
    assert got[tank]["action"] == "retreat"


def test_fixed_guns_only_hold_or_attack_a_target(world):
    gun, tank = gun_and_tank(world)
    got, bad = check(world, {"units": [gun, tank], "action": "move", "to": [500, 500]})
    assert list(got) == [tank] and gun in bad[0]["reason"]
    assert not check(world, {"units": [gun], "action": "attack", "to": [500, 500]})[0]
    assert check(world, {"units": [gun], "action": "attack", "target": "b1"})[0]
    assert check(world, {"units": [gun], "action": "hold"})[0]


@pytest.mark.parametrize("entry, path", [
    ({"units": ["b1"], "action": "hold"}, "units"),
    ({"units": ["a99"], "action": "hold"}, "units"),
    ({"units": [], "action": "hold"}, "units"),
    ({"units": ["TANK"], "action": "dance"}, "action"),
    ({"units": ["TANK"], "action": "move"}, "to"),
    ({"units": ["TANK"], "action": "move", "to": "Atlantis"}, "to"),
    ({"units": ["TANK"], "action": "move", "to": [-5, 20]}, "to"),
    ({"units": ["TANK"], "action": "move", "to": [float("nan"), 20]}, "to"),
    ({"units": ["TANK"], "action": "move", "to": [True, 20]}, "to"),
    ({"units": ["TANK"], "action": "attack"}, "target"),
    ({"units": ["TANK"], "action": "attack", "target": "b2"}, "target"),
    ({"units": ["TANK"], "action": "attack", "target": "b3"}, "target"),
    ({"units": ["TANK"], "action": "hold", "fire": "maybe"}, "fire"),
    ({"units": ["TANK"], "action": "hold", "speed": 9}, "speed"),
])
def test_bad_orders_are_dropped_with_a_reason(world, entry, path):
    _, tank = gun_and_tank(world)
    entry = {**entry, "units": [tank if u == "TANK" else u for u in entry["units"]]}
    got, bad = check(world, entry, {"units": [tank], "action": "retreat"})
    assert [b["path"] for b in bad] == [f"orders[0].{path}"] and bad[0]["reason"]
    assert got[tank]["action"] == "retreat"                 # the good one beside it stands


def test_a_target_nobody_has_seen_is_not_given_away(world):
    """The answer is the same for an enemy that exists and one that does not."""
    _, tank = gun_and_tank(world)
    said = [check(world, {"units": [tank], "action": "attack", "target": uid})[1] for uid in ("b3", "b77")]
    assert said[0] == said[1] and "b3" not in said[0][0]["reason"]


def test_out_of_action_machines_and_too_many_orders(world):
    _, tank = gun_and_tank(world)
    many = [{"units": [tank], "action": "hold"}] * orders.MAX_ORDERS + [{"units": [tank], "action": "retreat"}]
    got, bad = check(world, *many)
    assert got[tank]["action"] == "hold" and bad[0]["path"] == "orders"
    world.machines[tank].status = ABANDONED
    got, bad = check(world, {"units": [tank], "action": "hold"})
    assert not got and ABANDONED in bad[0]["reason"]


JUNK = [None, True, 0, -1, 1e308, float("inf"), float("nan"), 10 ** 400, "", "a1", "all", "b1", "move", "attack",
        "hold", "x" * 5000, [], {}, [[]], [None], ["a1"], ["a1", None, 3], [1, 2], [1, 2, 3], ["1", "2"],
        {"a": 1}, [float("nan"), 1], {"units": ["a1"]}]


def test_junk_never_raises(world):
    for raw in JUNK:
        for side in SIDES:
            got, bad = orders.check_orders(world, side, raw)
            assert got == {} and bad
    rng = random.Random(1)
    keys = ("units", "unit", "action", "to", "target", "face", "fire", "speed", "other")
    for _ in range(3000):
        entry = {key: rng.choice(JUNK) for key in keys if rng.random() < 0.7}
        if rng.random() < 0.7:
            entry["units"], entry["action"] = ["a1", "a7"], rng.choice(orders.ACTIONS)
        raw = {"orders": [rng.choice(JUNK) if rng.random() < 0.1 else entry], "plan": rng.choice(JUNK)}
        got, bad = orders.check_orders(world, "a", raw)
        json.dumps(got, allow_nan=False)
        assert all(set(b) == {"path", "reason"} and len(b["reason"]) < 1000 for b in bad)
        for uid, order in got.items():
            assert world.machines[uid].side == "a" and order["action"] in orders.ACTIONS


def walk(schema):
    yield schema
    for value in schema.get("properties", {}).values():
        yield from walk(value)
    for value in schema.get("anyOf", []):
        yield from walk(value)
    if "items" in schema:
        yield from walk(schema["items"])


def test_schemas_are_plain():
    """Only what a local model's grammar can hold it to: no references, no
    patterns, every object closed, every list and text bounded."""
    allowed = {"type", "properties", "required", "additionalProperties", "items", "enum", "anyOf",
               "minItems", "maxItems", "minimum", "maximum", "minLength", "maxLength"}
    for schema in (orders.BUILD_SCHEMA, orders.ORDERS_SCHEMA, orders.build_schema(CATALOG, ARENA),
                   orders.build_schema(CATALOG, ARENA, fitted=True),
                   orders.orders_schema(["a1"], [], ARENA), orders.orders_schema(["a1"], ["b1"], ARENA),
                   orders.orders_schema(["a1"], [], ARENA, fitted=True),
                   orders.orders_schema(["a1"], ["b1"], ARENA, fitted=True)):
        json.dumps(schema)
        for part in walk(schema):
            assert set(part) <= allowed
            if part.get("type") == "object":
                assert part["additionalProperties"] is False and set(part["required"]) <= set(part["properties"])
            if part.get("type") == "array":
                assert "maxItems" in part
            if part.get("type") == "string":
                assert "enum" in part or "maxLength" in part
        assert schema["properties"]["plan"]["maxLength"] == orders.PLAN_MAX
    assert "target" not in orders.orders_schema(["a1"], [])["properties"]["orders"]["items"]["properties"]


def fits(schema, value):
    if "anyOf" in schema:
        return any(fits(s, value) for s in schema["anyOf"])
    kind = schema["type"]
    if kind == "object":
        return isinstance(value, dict) and set(schema["required"]) <= set(value) <= set(schema["properties"]) \
            and all(fits(schema["properties"][k], v) for k, v in value.items())
    if kind == "array":
        return isinstance(value, list) and schema.get("minItems", 0) <= len(value) <= schema["maxItems"] \
            and all(fits(schema["items"], v) for v in value)
    if kind == "string":
        return isinstance(value, str) and value in schema.get("enum", [value]) \
            and len(value) <= schema.get("maxLength", 99)
    return isinstance(value, (int, float)) and schema.get("minimum", value) <= value <= schema.get("maximum", value)


def test_a_fitted_schema_asks_for_what_an_order_needs(world):
    """An order it lets through is never refused for something missing."""
    world.known["a"]["b1"] = {"status": "fighting"}
    tank = next(m.id for m in world.machines.values() if m.side == "a" and not world.spec(m).fixed)
    schema = orders.orders_schema([tank], ["b1"], ARENA, fitted=True)
    for action in orders.ACTIONS:
        for more in ({}, {"target": "b1"}, {"to": ARENA.places[0]["name"]}, {"to": [300, 300]}):
            raw = {"plan": "", "orders": [{"units": [tank], "action": action, **more}]}
            good = action in ("hold", "cover", "retreat") if not more else action == "attack" if "target" in more \
                else action != "hold"
            assert fits(schema, raw) == good, (action, more)
            assert not good or orders.check_orders(world, "a", raw)[1] == []
    both = orders.orders_schema(["a1", tank], ["b1"], ARENA, fitted=True, fixed=["a1"])
    for uid in ("a1", tank):
        for more in ({"action": "scout", "to": [300, 300]}, {"action": "cover"}, {"action": "attack", "to": [300, 300]},
                     {"action": "attack", "target": "b1"}, {"action": "hold"}):
            raw = {"plan": "", "orders": [{"units": [uid], **more}]}
            assert fits(both, raw) == (orders.check_orders(world, "a", raw)[1] == []), (uid, more)
    only = orders.orders_schema(["a1"], [], ARENA, fitted=True, fixed=["a1"])
    assert [f["properties"]["action"]["enum"] for f in only["properties"]["orders"]["items"]["anyOf"]] == [["hold"]]
    nobody = orders.orders_schema(["a1"], [], ARENA, fitted=True)
    assert "target" not in json.dumps(nobody) and fits(nobody, {"plan": "", "orders": [
        {"units": ["a1"], "action": "attack", "to": [300, 300]}]})


@pytest.mark.parametrize("style", STYLES)
def test_scripted_orders_fit_the_schema(world, style):
    for side in SIDES:
        said = ScriptedCommander(style).command(sim.view_of(world, side))
        assert fits(orders.ORDERS_SCHEMA, said)
        assert orders.check_orders(world, side, said)[1] == []
