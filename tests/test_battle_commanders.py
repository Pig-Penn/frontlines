"""battle/commanders.py: five ways to fight, from a view alone."""

import copy
import json

import pytest

from frontlines.battle import orders, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import DESIGNS, STYLES, ScriptedCommander
from frontlines.battle.maths import length2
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
    assert [ScriptedCommander(style).name for style in STYLES] == ["hunter", "ambusher", "steady", "raider", "combined"]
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
            assert not force.rejections and len(force.machines) + len(force.squads) == len(build["force"])
            cost = [force.specs[m["design"]].cost for m in force.machines]
            cost += [force.squad_specs[s["design"]].cost for s in force.squads]
            assert 0.85 * CATALOG["budget"] <= sum(cost) <= CATALOG["budget"]
            low, high = arena.zones[side]
            assert all(low <= m["x"] <= high for m in force.machines)


def test_the_styles_differ():
    assert len({json.dumps(DESIGNS[style]) for style in STYLES}) == 5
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


# -- tanks and rifle squads ------------------------------------------------------------

def test_combined_brings_three_tanks_and_four_squads_well_ahead():
    for seed in range(1, 25):
        arena = generate_arena(seed)
        for side in SIDES:
            force = check_force(CATALOG, arena, side, ScriptedCommander("combined").build(CATALOG, arena, side))
            assert not force.rejections and len(force.machines) == 3 and len(force.squads) == 4
            assert 3 * force.specs["Hunter"].cost + 4 * force.squad_specs["Rifles"].cost == 946
            low, high = arena.zones[side]
            ahead = [s["x"] - high if side == "a" else low - s["x"] for s in force.squads]
            assert all(0 < far <= CATALOG["squads"]["ahead"] for far in ahead)
            assert all(length2(s["x"] - o["x"], s["y"] - o["y"]) > 25 for s in force.squads for o in force.squads if s is not o)
            north = [s for s in force.squads if s["y"] > arena.hill["y"]]
            assert len(north) == 2                          # half of them on either side of the hill


def know(world, side, uid, at, seen=True, status="fighting"):
    world.known[side][uid] = {"seen": seen, "t": world.t, "pos": [*at, world.arena.height(*at)], "vel": [0.0, 0.0, 0.0],
                              "status": status, "by": [], **({"men": 8} if uid in world.squads else {})}


def test_the_rifles_go_for_guns_and_watch_them_while_tanks_are_about():
    world = start(2, "combined", "ambusher")
    first = command(world, "a", "combined")
    assert {first[u]["action"] for u in ("a1", "a2", "a3")} == {"cover"}
    low, high = world.arena.zones["b"]
    for uid in ("a4", "a5", "a6", "a7"):                    # nothing is known: to where guns may stand
        assert first[uid]["action"] == "attack" and low <= first[uid]["to"][0] <= high
    world.round, world.tick = 2, 2 * 1800
    gun, tank = world.machines["b1"].pos[:2], [world.arena.hill["x"] + 150, world.arena.hill["y"]]
    know(world, "a", "b1", gun, seen=False)
    said = command(world, "a", "combined")
    assert [said[u].get("target") for u in ("a4", "a5", "a6", "a7")] == ["b1"] * 4
    know(world, "a", "b5", [gun[0] - 60, gun[1]])
    said = command(world, "a", "combined")
    assert {said[u]["action"] for u in ("a4", "a5", "a6", "a7")} == {"scout"}
    assert {said[u]["action"] for u in ("a1", "a2", "a3")} == {"cover"}       # beyond the hill are the guns
    know(world, "a", "b5", tank)
    world.round, world.tick = 3, 3 * 1800 + 1800            # time: everybody at once
    said = command(world, "a", "combined")
    assert {said[u]["action"] for u in ("a4", "a5", "a6", "a7")} == {"attack"}
    hill = world.arena.hill
    assert all(said[u]["action"] == "move" and length2(said[u]["to"][0] - hill["x"], said[u]["to"][1] - hill["y"]) < hill["r"]
               for u in ("a1", "a2", "a3"))


def test_the_tanks_come_at_once_when_every_known_gun_is_under_fire_or_they_are_told_not_to_wait():
    world = start(2, "combined", "ambusher")
    world.round, world.tick = 2, 2 * 1800
    know(world, "a", "b1", world.machines["b1"].pos[:2])
    assert command(world, "a", "combined")["a1"]["action"] == "cover"
    squad = world.squads["a4"]
    squad.mind["aim"], squad.fired_at = {"at": "b1", "seen": world.t}, world.t - 1
    assert command(world, "a", "combined")["a1"]["action"] == "move"
    squad.mind.pop("aim")
    eager = ScriptedCommander("combined")
    eager.waits = False
    orders_ = {u: o for o in eager.command(sim.view_of(world, "a"))["orders"] for u in o["units"]}
    assert orders_["a1"]["action"] == "move" and orders_["a4"]["target"] == "b1"


def test_the_rifles_lie_on_the_hill_against_a_force_of_tanks():
    world = start(2, "combined", "steady")
    world.round, world.tick, hill = 1, 1800, world.arena.hill
    for uid in ("b1", "b2", "b3"):
        know(world, "a", uid, [hill["x"] + 200, hill["y"] + 20 * int(uid[1])])
    said = command(world, "a", "combined")
    spots = [tuple(said[u]["to"]) for u in ("a4", "a5", "a6", "a7")]
    assert len(set(spots)) == 4 and {said[u]["action"] for u in ("a4", "a5", "a6", "a7")} == {"cover"}
    for uid in ("a4", "a5", "a6", "a7"):
        world.squads[uid].order = said[uid]
    world.squads["a4"].men, world.squads["a7"].men = world.squads["a7"].men, world.squads["a4"].men
    assert command(world, "a", "combined") == said          # nobody changes places


@pytest.mark.parametrize("foe, seed", [("ambusher", 3), ("steady", 4), ("combined", 5)])
def test_combined_plays_whole_battles_from_the_view_alone(foe, seed):
    """No order is refused, a commander that is made anew each round gives the same
    ones, and what the side does not know changes nothing."""
    world, names, one = start(seed, "combined", foe), {"a": "combined", "b": foe}, ScriptedCommander("combined")
    while world.outcome is None:
        view = sim.view_of(world, "a")
        before = copy.deepcopy(view)
        said = one.command(view)
        assert view == before and said == ScriptedCommander("combined").command(before)
        blind = copy.deepcopy(world)
        for unit in blind.machines.values():
            if unit.side == "b" and unit.id not in blind.known["a"]:
                unit.pos[0] -= 50.0
        assert ScriptedCommander("combined").command(sim.view_of(blind, "a")) == said
        sim.play_round(world, {side: command(world, side, names[side]) for side in SIDES})
    assert world.round > 2


def test_the_others_know_what_to_do_about_squads():
    """Machines first; one tank for a squad on the hill or near the guns, none for one
    far away."""
    world = start(2, "hunter", "combined")
    world.round, world.tick, hill = 3, 3 * 1800, world.arena.hill
    know(world, "a", "b1", [hill["x"] + 100, hill["y"]])
    for style in ("hunter", "steady", "raider"):
        plain = command(world, "a", style)
        know(world, "a", "b4", [hill["x"] + 250, hill["y"] + 200])
        assert command(world, "a", style) == plain
        know(world, "a", "b4", [hill["x"] + 20, hill["y"]])
        world.hill = {"side": "a", "clock": 9.0, "stopped": "b4"}
        said = [o.get("target") for o in command(world, "a", style).values()]
        assert said.count("b4") == 1, style
        world.known["a"].pop("b4")                          # somebody they do not see
        said = command(world, "a", style)
        looks = [u for u, o in said.items() if o["action"] == "attack" and "to" in o
                 and length2(o["to"][0] - hill["x"], o["to"][1] - hill["y"]) > 39.8]
        assert len(looks) == 1, style
        world.hill = {"side": None, "clock": 0.0}
    world = start(2, "ambusher", "combined")
    world.round, world.tick = 3, 3 * 1800
    gun = world.machines["a1"].pos
    know(world, "a", "b4", [gun[0] + 60, gun[1] + 60])
    assert "b4" in [o.get("target") for o in command(world, "a", "ambusher").values()]
    know(world, "a", "b4", [gun[0] - 60, 40.0])
    assert "b4" not in [o.get("target") for o in command(world, "a", "ambusher").values()]
