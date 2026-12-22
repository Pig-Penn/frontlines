"""battle/commanders.py: four ways to fight, from a view alone."""

import copy
import json

import pytest

from frontlines.battle import orders, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import DESIGNS, STYLES, ScriptedCommander
from frontlines.battle.model import ABANDONED, SIDES
from frontlines.battle.parts import check_force, load_catalog

CATALOG = load_catalog()


def start(seed, a, b):
    arena, names = generate_arena(seed), {"a": a, "b": b}
    return sim.new_world(CATALOG, arena, {
        side: check_force(CATALOG, arena, side, ScriptedCommander(names[side]).build(CATALOG, arena, side))
        for side in SIDES}, seed)


def command(world, side, style):
    said = ScriptedCommander(style).command(sim.view_of(world, side))
    assert said["plan"] and len(said["plan"]) <= orders.PLAN_MAX
    got, bad = orders.check_orders(world, side, said)
    assert not bad
    return got


def test_names():
    assert [ScriptedCommander(style).name for style in STYLES] == ["hunter", "ambusher", "steady", "raider"]
    with pytest.raises(ValueError, match="hunter"):
        ScriptedCommander("napoleon")


@pytest.mark.parametrize("style", STYLES)
def test_builds_are_accepted_whole(style):
    for seed in range(1, 9):
        arena = generate_arena(seed)
        for side in SIDES:
            build = ScriptedCommander(style).build(CATALOG, arena, side)
            assert build == ScriptedCommander(style).build(CATALOG, arena, side)
            json.dumps(build, allow_nan=False)
            force = check_force(CATALOG, arena, side, copy.deepcopy(build))
            assert not force.rejections and len(force.machines) == len(build["force"])
            cost = [force.specs[m["design"]].cost for m in force.machines]
            assert 0.85 * CATALOG["budget"] <= sum(cost) <= CATALOG["budget"]
            low, high = arena.zones[side]
            assert all(low <= m["x"] <= high for m in force.machines)


def test_the_styles_differ():
    assert len({json.dumps(DESIGNS[style]) for style in STYLES}) == 4
    world = start(2, "ambusher", "hunter")
    first = {style: command(world, "a", style) for style in STYLES}
    assert {o["action"] for o in first["ambusher"].values()} == {"cover"}
    assert {o["action"] for o in first["hunter"].values()} == {"attack"}
    assert first["hunter"] != first["steady"]


def test_nobody_orders_wrecks_or_unknown_enemies():
    world = start(2, "hunter", "steady")
    world.round, world.tick = 3, 3 * 1800
    world.machines["a1"].status = ABANDONED
    for style in STYLES:
        assert "a1" not in command(world, "a", style)
    world.known["a"]["b2"] = {"seen": True, "t": 0.0, "pos": list(world.machines["b2"].pos), "vel": [0.0, 0.0, 0.0],
                              "status": "fighting", "by": ["a2"]}
    assert {o.get("target") for o in command(world, "a", "hunter").values()} == {"b2"}


def test_the_hill_is_not_left_to_the_enemy():
    world = start(2, "hunter", "steady")
    world.round, world.tick, world.hill = 3, 3 * 1800, {"side": "b", "clock": 10.0}
    hill = world.arena.hill
    for style in STYLES:
        for order in command(world, "a", style).values():
            assert order["action"] == "attack"
            assert abs(order["to"][0] - hill["x"]) < 60 and abs(order["to"][1] - hill["y"]) < 100
    world.hill["side"] = "a"
    m = world.machines["a1"]
    m.pos[0], m.pos[1] = hill["x"], hill["y"]
    assert command(world, "a", "steady")["a1"]["action"] == "hold"


def test_the_raider_strikes_only_near_the_hill_or_past_it():
    world = start(2, "raider", "ambusher")
    world.round, world.tick = 1, 1800
    hill = world.arena.hill
    for off, struck in ((140, True), (160, False), (300, False), (-300, True)):     # side a comes from the west
        world.known["a"]["b1"] = {"seen": True, "t": 0.0, "pos": [hill["x"] + off, hill["y"], 0.0], "vel": [0.0, 0.0, 0.0],
                                  "status": "fighting", "by": ["a5"]}
        assert ("b1" in {o.get("target") for o in command(world, "a", "raider").values()}) == struck


def test_toothless_tanks_go_home():
    world = start(2, "hunter", "steady")
    world.round, world.tick = 2, 2 * 1800
    world.machines["a1"].parts["breech"] = "out"
    for style in STYLES:
        assert command(world, "a", style)["a1"]["action"] == "retreat"


def test_battles_get_somewhere():
    """Each side of a few whole battles shoots, and somebody is beaten."""
    for seed, a, b in ((5, "hunter", "steady"), (6, "steady", "ambusher"), (7, "ambusher", "hunter")):
        world, names, shots = start(seed, a, b), {"a": a, "b": b}, set()
        while world.outcome is None and world.round < 5:
            result = sim.play_round(world, {side: command(world, side, names[side]) for side in SIDES})
            shots |= {e["unit"][0] for e in result.events if e["type"] == "shot"}
        assert shots == {"a", "b"}
        assert any(m.status != "fighting" for m in world.machines.values())
