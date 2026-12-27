"""battle/commanders.py: five ways to fight, from a view alone."""

import copy
import functools
import json
import math

import pytest

from battle_machines import Guns, Machines
from frontlines.battle import digging, orders, sim, works
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import DESIGNS, STYLES, ScriptedCommander
from frontlines.battle.maths import length2
from frontlines.battle.model import ABANDONED, SIDES
from frontlines.battle.parts import check_force, load_catalog, without_squads
from frontlines.battle.sight import clear_line

CATALOG = load_catalog()


@functools.lru_cache(maxsize=None)
def _made(seed, dug):
    return digging.dig(field(seed), CATALOG) if dug else generate_arena(seed)    # dig writes into what it is given


def field(seed, dug=False):
    """The battlefield of this seed, ``dug``: with works. Made once, and each caller has a copy to spoil."""
    return copy.deepcopy(_made(seed, dug))


def start(seed, a, b, alone=""):
    """``alone``: the sides whose machines come without their squads. ``guns``: ``ambusher`` with fixed guns."""
    arena, names = field(seed), {"a": a, "b": b}
    return sim.new_world(CATALOG, arena, {
        side: check_force(CATALOG, arena, side, (
            Guns(side in alone) if names[side] == "guns" else (Machines if side in alone else ScriptedCommander)(names[side])).build(CATALOG, arena, side))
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
        arena = field(seed)
        for side in SIDES:
            build = ScriptedCommander(style).build(CATALOG, arena, side)
            assert build == ScriptedCommander(style).build(CATALOG, arena, side)
            json.dumps(build, allow_nan=False)
            force = check_force(CATALOG, arena, side, copy.deepcopy(build))
            assert not force.rejections and len(force.machines) + len(force.squads) == len(build["force"])
            cost = [force.specs[m["design"]].cost for m in force.machines]
            cost += [force.squad_specs[s["design"]].cost for s in force.squads]
            assert 0.95 * CATALOG["budget"] <= sum(cost) <= CATALOG["budget"]
            low, high = arena.zones[side]
            assert all(low <= m["x"] <= high for m in force.machines)
            assert sorted(force.squad_specs[s["design"]].weapon for s in force.squads) == BROUGHT[style]


BROUGHT = {"hunter": ["rifles", "rifles"], "ambusher": ["rifles", "rifles", "rifles", "rockets"], "steady": ["at_rifles", "rockets"],
           "raider": ["rockets", "rockets"], "combined": ["rifles", "rifles", "rockets", "rockets"]}


@pytest.mark.parametrize("style", STYLES)
def test_without_squads_on_offer_they_bring_their_machines_alone(style):
    arena, bare = field(4), without_squads(CATALOG)
    whole, alone = (ScriptedCommander(style).build(catalog, arena, "a") for catalog in (CATALOG, bare))
    force = check_force(bare, arena, "a", alone)
    assert not force.rejections and not force.squads
    assert alone["force"] == whole["force"][:len(alone["force"])] and len(whole["force"]) == len(alone["force"]) + len(BROUGHT[style])


@pytest.mark.parametrize("a, b, seed", [("hunter", "ambusher", 3), ("raider", "steady", 4)])
def test_the_four_play_whole_battles(a, b, seed):
    """No order is refused, nobody gets two, and a commander that is made anew each round gives the same ones."""
    world, names = start(seed, a, b), {"a": a, "b": b}
    kept = {side: ScriptedCommander(names[side]) for side in SIDES}
    while world.outcome is None:
        given = {}
        for side in SIDES:
            view = sim.view_of(world, side)
            before = copy.deepcopy(view)
            said = kept[side].command(view)
            assert view == before and said == ScriptedCommander(names[side]).command(before)
            units = [uid for order in said["orders"] for uid in order["units"]]
            assert len(units) == len(set(units))
            given[side], bad = orders.check_orders(world, side, said)
            assert not bad
        sim.play_round(world, given)
    assert world.round > 2


@pytest.mark.parametrize("style", STYLES[:4])
def test_tanks_that_chase_men_are_not_lost(style):
    """With no enemy machine about all of them may be sent at squads: the men keep to their plan."""
    world = start(2, style, "combined")
    world.round, world.tick, hill = 3, 3 * 1800, world.arena.hill
    for i, uid in enumerate(world.squads):
        if uid[0] == "b":
            know(world, "a", uid, [hill["x"] + 10 * i - 50, hill["y"]])
    said = ScriptedCommander(style).command(sim.view_of(world, "a"))
    chase = {u for o in said["orders"] if o.get("target") in world.squads for u in o["units"]} & set(world.machines)
    assert chase == {m.id for m in world.fighting("a") if not world.spec(m).casemate}
    assert "alone" not in said["plan"] and "guns." not in said["plan"]


def test_the_raider_sends_no_two_machines_to_one_place():
    world = start(2, "raider", "steady")
    world.round, world.tick, world.hill = 3, 3 * 1800, {"side": "b", "clock": 10.0}
    spots = [tuple(o["to"]) for u, o in command(world, "a", "raider").items() if u in world.machines]
    assert len(spots) == 4 == len(set(spots))


def test_the_styles_differ():
    assert len({json.dumps(DESIGNS[style]) for style in STYLES}) == 5
    world = start(2, "ambusher", "hunter", alone="ab")
    first = {style: command(world, "a", style) for style in STYLES}
    assert {o["action"] for o in first["ambusher"].values()} == {"hold", "cover"}
    assert {o["action"] for o in first["hunter"].values()} == {"move"}         # on to the hill, with no men to wait for
    plans = {style: ScriptedCommander(style).command(sim.view_of(start(2, style, "hunter"), "a"))["plan"] for style in STYLES}
    assert len(set(plans.values())) == 5


def test_nobody_orders_wrecks_or_unknown_enemies():
    world = start(2, "hunter", "steady", alone="ab")
    world.round, world.tick = 3, 3 * 1800
    world.machines["a1"].status = ABANDONED
    for style in STYLES:
        assert "a1" not in command(world, "a", style)
    world.known["a"]["b2"] = {"seen": True, "t": 0.0, "pos": [world.arena.hill["x"], world.arena.hill["y"], 0.0],
                              "vel": [0.0, 0.0, 0.0], "status": "fighting", "by": ["a2"]}
    assert {o.get("target") for o in command(world, "a", "hunter").values()} == {"b2"}


def test_the_hill_is_not_left_to_the_enemy():
    world = start(2, "hunter", "steady", alone="ab")
    world.round, world.tick, world.hill = 3, 3 * 1800, {"side": "b", "clock": 10.0}
    hill = world.arena.hill
    for style in STYLES:
        for order in command(world, "a", style).values():
            assert order["action"] == "attack"
            assert abs(order["to"][0] - hill["x"]) < 60 and abs(order["to"][1] - hill["y"]) < 100
    world.hill["side"] = "a"
    m = world.machines["a1"]
    m.pos[0], m.pos[1] = hill["x"], hill["y"]
    for style in ("hunter", "steady"):                      # and once it is theirs they stay on it, behind the crest
        said = command(world, "a", style)["a1"]
        assert said["action"] == "move" and length2(said["to"][0] - hill["x"], said["to"][1] - hill["y"]) < hill["r"]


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
        while world.outcome is None and world.round < 8:
            result = sim.play_round(world, {side: command(world, side, names[side]) for side in SIDES})
            shots |= {e["unit"][0] for e in result.events if e["type"] == "shot"}
        assert shots == {"a", "b"}
        assert any(m.status != "fighting" for m in world.machines.values())


# -- tanks and squads together ---------------------------------------------------------

def test_combined_brings_three_tanks_and_two_squads_of_each_kind_well_ahead():
    for seed in range(1, 25):
        arena = field(seed)
        for side in SIDES:
            force = check_force(CATALOG, arena, side, ScriptedCommander("combined").build(CATALOG, arena, side))
            assert not force.rejections and len(force.machines) == 3 and len(force.squads) == 4
            assert sorted(s["design"] for s in force.squads) == ["Rifles", "Rifles", "Rockets", "Rockets"]
            assert 3 * force.specs["Hunter"].cost + 2 * sum(k.cost for k in force.squad_specs.values()) == 966
            low, high = arena.zones[side]
            ahead = [s["x"] - high if side == "a" else low - s["x"] for s in force.squads]
            assert all(0 < far <= CATALOG["squads"]["ahead"] for far in ahead)
            assert all(length2(s["x"] - o["x"], s["y"] - o["y"]) > 20 for s in force.squads for o in force.squads if s is not o)
            north = [s for s in force.squads if s["y"] > arena.hill["y"]]
            assert sorted(s["design"] for s in north) == ["Rifles", "Rockets"]        # one of each on either side of the hill


def know(world, side, uid, at, seen=True, status="fighting"):
    world.known[side][uid] = {"seen": seen, "t": world.t, "pos": [*at, world.arena.height(*at)], "vel": [0.0, 0.0, 0.0],
                              "status": status, "by": [], **({"men": 8} if uid in world.squads else {})}


def kinds(world):
    """The squads of a with rifles, and those with rockets."""
    return [[u for u, s in world.squads.items() if s.spec == spec] for spec in ("a:Rifles", "a:Rockets")]


def test_the_rifles_go_for_guns_and_watch_them_while_tanks_are_about():
    world = start(2, "combined", "guns")
    first = command(world, "a", "combined")
    assert {first[u]["action"] for u in ("a1", "a2", "a3")} == {"cover"}
    low, high = world.arena.zones["b"]
    rifles, rockets = kinds(world)
    for uid in rifles:                                      # nothing is known: to where guns may stand
        assert first[uid]["action"] == "attack" and low <= first[uid]["to"][0] <= high
    world.round, world.tick = 2, 2 * 1800
    gun, tank = world.machines["b1"].pos[:2], [world.arena.hill["x"] + 150, world.arena.hill["y"]]
    know(world, "a", "b1", gun, seen=False)
    said = command(world, "a", "combined")
    assert [said[u].get("target") for u in rifles] == ["b1"] * 2
    know(world, "a", "b5", [gun[0] - 60, gun[1]])
    said = command(world, "a", "combined")
    assert {said[u]["action"] for u in rifles} == {"scout"}
    assert {said[u]["action"] for u in ("a1", "a2", "a3")} == {"cover"}       # beyond the hill are the guns
    know(world, "a", "b5", tank)
    world.round, world.tick = 3, 3 * 1800 + 1800            # time: everybody at once
    said = command(world, "a", "combined")
    assert {said[u]["action"] for u in rifles} == {"attack"}
    hill = world.arena.hill
    assert all(said[u]["action"] == "move" and length2(said[u]["to"][0] - hill["x"], said[u]["to"][1] - hill["y"]) < hill["r"]
               for u in ("a1", "a2", "a3"))


def test_a_gun_is_for_the_rifles_alone():
    world = start(2, "combined", "guns")
    world.round, world.tick, (rifles, rockets) = 3, 3 * 1800, kinds(world)
    x, y = world.squads[rockets[0]].at()
    know(world, "a", "b1", [x + 100, y])
    said = ScriptedCommander("combined").command(sim.view_of(world, "a"))["orders"]
    assert sorted(u for o in said for u in o["units"]) == sorted([*rifles, *rockets, "a1", "a2", "a3"])       # one order each
    assert {u for o in said if o.get("target") == "b1" for u in o["units"]} & {*rifles, *rockets} == set(rifles)


def test_the_tanks_come_at_once_when_every_known_gun_is_under_fire_or_they_are_told_not_to_wait():
    world = start(2, "combined", "guns")
    world.round, world.tick = 2, 2 * 1800
    know(world, "a", "b1", world.machines["b1"].pos[:2])
    assert command(world, "a", "combined")["a1"]["action"] == "cover"
    squad = world.squads[kinds(world)[0][0]]
    squad.mind["aim"], squad.fired_at = {"at": "b1", "seen": world.t}, world.t - 1
    assert command(world, "a", "combined")["a1"]["action"] == "move"
    squad.mind.pop("aim")
    eager = ScriptedCommander("combined")
    eager.waits = False
    orders_ = {u: o for o in eager.command(sim.view_of(world, "a"))["orders"] for u in o["units"]}
    assert orders_["a1"]["action"] == "move" and orders_[squad.id]["target"] == "b1"


def test_the_rifles_lie_on_the_hill_against_a_force_of_tanks():
    world = start(2, "combined", "steady")
    world.round, world.tick, hill = 1, 1800, world.arena.hill
    for uid in ("b1", "b2", "b3"):
        know(world, "a", uid, [hill["x"] + 200, hill["y"] + 20 * int(uid[1])])
    rifles, said = kinds(world)[0], command(world, "a", "combined")
    assert len({tuple(said[u]["to"]) for u in rifles}) == 2 and {said[u]["action"] for u in rifles} == {"cover"}
    for uid in rifles:
        world.squads[uid].order = said[uid]
    one, other = (world.squads[u] for u in rifles)
    one.men, other.men = other.men, one.men
    now = command(world, "a", "combined")
    assert [now[u] for u in rifles] == [said[u] for u in rifles]              # nobody changes places


def test_the_rockets_lie_in_ambush_on_both_sides_of_the_hill():
    for seed, side in ((1, "a"), (2, "b"), (3, "a")):
        world = start(seed, *(("combined", "steady") if side == "a" else ("steady", "combined")))
        hill, rockets = world.arena.hill, [u for u, s in world.squads.items() if s.spec == f"{side}:Rockets"]
        said = command(world, side, "combined")
        spots = [said[u]["to"] for u in rockets]
        assert {said[u]["action"] for u in rockets} == {"move"}
        assert sorted(y > hill["y"] for _, y in spots) == [False, True]
        assert all(40 < length2(x - hill["x"], y - hill["y"]) < 140 for x, y in spots)
        ahead = 1 if side == "a" else -1
        for x, y in spots:                                  # whoever comes does not see it from afar
            low = [x, y, world.arena.height(x, y) + 0.6]
            seen = [clear_line(world, low, [mx, my, world.arena.height(mx, my) + 2.0]) for mx, my in (
                (hill["x"] + ahead * u, hill["y"] + v) for u in (150, 200) for v in (-60, 0, 60))]
            assert sum(seen) <= 1


def test_the_rockets_go_only_for_what_stands_near_by_until_the_tanks_are_lost():
    world = start(2, "combined", "steady")
    world.round, world.tick = 2, 2 * 1800
    _, (one, other) = kinds(world)
    x, y = world.squads[one].at()
    know(world, "a", "b1", [x + 120, y])
    assert command(world, "a", "combined")[one] == {**command(world, "a", "combined")[one], "action": "attack", "target": "b1"}
    world.known["a"]["b1"]["vel"] = [6.0, 0.0, 0.0]         # it drives
    assert command(world, "a", "combined")[one]["action"] == "move"
    know(world, "a", "b1", [x + 220, y])                    # it stands far away
    assert command(world, "a", "combined")[one]["action"] == "move"
    for uid in ("a1", "a2", "a3"):
        world.machines[uid].status = ABANDONED
    assert command(world, "a", "combined")[one]["target"] == "b1"
    know(world, "a", "b2", [x + 260, y])
    after = set()
    for beat in (6, 9):                                     # another one after a while
        world.round, world.tick = beat, beat * 1800
        after.add(command(world, "a", "combined")[one]["target"])
    assert after == {"b1", "b2"}
    world.squads[one].rockets, world.squads[one].mind["flash"] = 0, 1.0
    said = command(world, "a", "combined")
    assert said[one]["action"] == "cover" and said[other]["action"] == "attack"       # it can still stop a clock
    world.squads[other].status = ABANDONED                  # and now nothing is left that could stop a tank
    assert {o["action"] for o in command(world, "a", "combined").values()} == {"retreat"}
    world.squads[one].mind.pop("flash")                     # men who never had a rocket get the orders of those who have
    assert command(world, "a", "combined")[one]["action"] == "attack"


def test_without_rockets_the_plan_is_the_one_for_rifles():
    """The tanks wait further back, chase whoever comes behind the hill, and the squads never give up."""
    world, hill = start(2, "combined", "steady"), field(2).hill
    world.round, world.tick = 1, 1800
    assert command(world, "a", "combined")["a2"]["to"] == [round(hill["x"] - 90, 1), hill["y"]]
    know(world, "a", "b1", [hill["x"] - 60, hill["y"] + 260])
    assert command(world, "a", "combined")["a2"]["action"] == "cover"         # a car that goes round far away
    know(world, "a", "b1", [hill["x"] - 60, hill["y"] + 100])
    assert command(world, "a", "combined")["a2"]["target"] == "b1"
    for uid in kinds(world)[1]:
        del world.squads[uid]
    know(world, "a", "b1", [hill["x"] - 60, hill["y"] + 260])
    assert command(world, "a", "combined")["a2"]["target"] == "b1"
    world.known["a"].clear()
    assert command(world, "a", "combined")["a2"]["to"] == [round(hill["x"] - 150, 1), hill["y"]]
    for uid in ("a1", "a2", "a3"):
        world.machines[uid].status = ABANDONED
    assert "retreat" not in {o["action"] for o in command(world, "a", "combined").values()}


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
        got, bad = orders.check_orders(world, "a", said)
        assert said["plan"] and len(said["plan"]) <= orders.PLAN_MAX and not bad
        sim.play_round(world, {"a": got, "b": command(world, "b", foe)})
    assert world.round > 2


def test_the_others_know_what_to_do_about_squads():
    """Machines first; one tank for a squad on the hill or near the guns, none for one
    far away."""
    world = start(2, "hunter", "combined", alone="a")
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


# -- the tank destroyers of ambusher ---------------------------------------------------

def lurking(world, beat=2):
    """The destroyers of a, in a battle that has gone on for a while."""
    world.round, world.tick = beat, beat * 1800
    low = [m for m in world.fighting("a") if world.spec(m).casemate]
    assert [m.id for m in low] == ["a1", "a2"]
    return low


def test_a_destroyer_that_has_fired_moves_to_another_place_that_looks_at_the_hill():
    for seed in range(1, 6):
        world = start(seed, "ambusher", "hunter")
        one, other = lurking(world)
        assert {command(world, "a", "ambusher")[m.id]["action"] for m in (one, other)} == {"hold"}         # it has not fired
        one.fired_at = world.t - 5
        said, hill = command(world, "a", "ambusher"), world.arena.hill
        to, (low, high) = said[one.id]["to"], world.arena.zones["a"]
        assert said[one.id]["action"] == "move" and said[other.id]["action"] == "hold"
        assert low <= to[0] <= high and all(length2(to[0] - m.pos[0], to[1] - m.pos[1]) > 30 for m in (one, other))
        views = [clear_line(world, [*to, world.arena.height(*to) + 1.2], [hill["x"] + dx, hill["y"] + dy, world.arena.height(
            hill["x"] + dx, hill["y"] + dy) + 1.5]) for dx, dy in ((0, 0), (30, 0), (-30, 0), (0, 30), (0, -30))]
        assert sum(views) >= 3
        other.fired_at = world.t - 5                        # both at once: not to one place
        said = command(world, "a", "ambusher")
        assert length2(said["a1"]["to"][0] - said["a2"]["to"][0], said["a1"]["to"][1] - said["a2"]["to"][1]) > 30
        one.fired_at = world.t - 40                         # that was long ago
        assert command(world, "a", "ambusher")[one.id]["action"] == "hold"


def test_a_destroyer_goes_to_no_place_where_somebody_is_or_will_be():
    world = start(1, "ambusher", "hunter")
    one, other = lurking(world)
    one.fired_at = world.t - 5
    first = command(world, "a", "ambusher")[one.id]["to"]
    tank = world.machines["a3"]
    was, tank.status = list(tank.pos), ABANDONED            # a wreck lies there
    tank.pos[0], tank.pos[1] = first
    second = command(world, "a", "ambusher")[one.id]["to"]
    assert length2(second[0] - first[0], second[1] - first[1]) > 30
    tank.pos[:], tank.status = was, "fighting"
    assert command(world, "a", "ambusher")[one.id]["to"] == first
    other.order, other.mind["nav"] = {"action": "move", "to": first}, {"done": False}      # the other one is on its way there
    assert command(world, "a", "ambusher")[one.id]["to"] == second


def test_in_long_rounds_a_destroyer_still_moves_for_a_shot_early_in_the_round():
    world = start(1, "ambusher", "hunter")
    one, _ = lurking(world)
    one.fired_at = world.t - 50
    assert command(world, "a", "ambusher")[one.id]["action"] == "hold"
    world.catalog = copy.deepcopy(world.catalog)
    world.catalog["end"]["round_s"] = 60
    assert command(world, "a", "ambusher")[one.id]["action"] == "move"


def test_the_men_also_guard_a_destroyer_that_cannot_drive():
    world = start(1, "ambusher", "combined")
    one, other = lurking(world)
    rifles = {u for u, q in world.squads.items() if q.spec == "a:Rifles"}
    uid = next(u for u, q in world.squads.items() if q.spec == "b:Rifles")
    know(world, "a", uid, [one.pos[0] + 60, one.pos[1] + 40])
    other.status, one.parts["track_l"] = ABANDONED, "out"
    said = command(world, "a", "ambusher")
    assert one.id not in said and rifles <= {u for u, o in said.items() if o.get("target") == uid}
    for m in ("a3", "a4"):                                  # and when no tank is left, with enemy tanks about
        world.machines[m].status = ABANDONED
    know(world, "a", "b1", [world.arena.hill["x"], world.arena.hill["y"]])
    for u, q in world.squads.items():
        if q.spec == "a:Rockets":
            q.status = ABANDONED
    assert {command(world, "a", "ambusher")[u]["action"] for u in rifles} == {"attack"}


@pytest.mark.parametrize("style", ["hunter", "steady", "raider", "combined"])
def test_the_others_lead_a_destroyer_like_a_tank(style):
    world = start(1, "ambusher", "hunter")
    assert {"a1", "a2"} <= set(command(world, "a", style))


def test_a_destroyer_stays_while_it_has_an_enemy_before_its_gun_and_is_let_drive_when_on_its_way():
    world = start(1, "ambusher", "hunter")
    one, _ = lurking(world)
    one.fired_at, one.mind["aim"] = world.t - 5, {"at": "b1", "clear": True}
    assert command(world, "a", "ambusher")[one.id]["action"] == "hold"
    one.mind["aim"]["clear"] = False
    assert command(world, "a", "ambusher")[one.id]["action"] == "move"
    one.mind["nav"] = {"done": False}
    assert one.id not in command(world, "a", "ambusher")


def test_without_a_tank_the_destroyers_do_what_tanks_would():
    world = start(1, "ambusher", "hunter")
    low = lurking(world)
    world.hill = {"side": "b", "clock": 10.0}
    assert {command(world, "a", "ambusher")[m.id]["action"] for m in low} == {"hold"}
    for uid in ("a3", "a4"):
        world.machines[uid].status = ABANDONED
    hill, said = world.arena.hill, command(world, "a", "ambusher")
    assert all(said[m.id]["action"] == "attack" and length2(said[m.id]["to"][0] - hill["x"], said[m.id]["to"][1] - hill["y"]) < 100
               for m in low)


def test_the_men_look_after_the_destroyers_and_the_tanks_after_the_hill():
    world = start(1, "ambusher", "combined")
    one, _ = lurking(world, 4)
    hill, rifles = world.arena.hill, [u for u, q in world.squads.items() if q.spec == "a:Rifles"]
    uid = next(u for u, q in world.squads.items() if q.spec == "b:Rifles")
    know(world, "a", uid, [one.pos[0] + 60, one.pos[1] + 40])
    for m in (world.machines["a3"], world.machines["a4"]):
        m.pos[0], m.pos[1] = one.pos[0] + 100, one.pos[1] + 100

    def after():
        return {u for u, o in command(world, "a", "ambusher").items() if o.get("target") == uid}
    assert after() >= {*rifles, "a3"}                       # it is near the tanks too, and no machine is about
    world.hill = {"side": "b", "clock": 10.0}
    assert after() and after() < set(rifles)                # one of them goes to stop the clock
    assert {command(world, "a", "ambusher")[u]["action"] for u in ("a3", "a4")} == {"attack"}
    know(world, "a", uid, [hill["x"], hill["y"]])
    assert after() & {"a3", "a4"}


# -- field works (section 13) ------------------------------------------------------------

def dug_start(seed, a, b, alone=""):
    """A battle on a field with works."""
    arena, names = field(seed, dug=True), {"a": a, "b": b}
    assert arena.works
    return sim.new_world(CATALOG, arena, {
        side: check_force(CATALOG, arena, side, ScriptedCommander(names[side]).build(CATALOG, arena, side)) for side in SIDES}, seed)


def spot(work):
    return [work["x"], work["y"]]


def on_the_hill(world):
    hill = world.arena.hill
    return [w for w in world.arena.works if w["kind"] in ("bunker", "trench", "wall")
            and length2(w["x"] - hill["x"], w["y"] - hill["y"]) < hill["r"]]


def stand_at(squad, x, y):
    for man in squad.men:
        man.x, man.y = x, y


@pytest.mark.parametrize("seed", range(1, 7))
@pytest.mark.parametrize("style", STYLES)
def test_builds_on_a_field_with_works_are_accepted_whole(style, seed):
    arena = field(seed, dug=True)
    for side in SIDES:
        build = ScriptedCommander(style).build(CATALOG, arena, side)
        assert not check_force(CATALOG, arena, side, copy.deepcopy(build)).rejections


@pytest.mark.parametrize("style", ["hunter", "combined"])
def test_two_of_them_fight_as_if_there_were_no_works(style):
    for seed in range(1, 6):
        world = dug_start(seed, style, "steady")
        for beat in (0, 4, 12):
            world.round, world.tick = beat, beat * 1800
            view = sim.view_of(world, "a")
            blind = sim.view_of(world, "a")
            blind.arena = field(seed)
            assert ScriptedCommander(style).command(view) == ScriptedCommander(style).command(blind)
            assert view.arena.works                             # what it was given stays as it was
        assert ScriptedCommander(style).build(CATALOG, world.arena, "a") == ScriptedCommander(style).build(CATALOG, field(seed), "a")


def test_a_squad_takes_no_bunker_that_looks_away_from_the_enemy():
    for seed in range(1, 9):
        for side in SIDES:
            world = dug_start(seed, "steady", "steady")
            at = {tuple(spot(w)): w for w in on_the_hill(world) if w["kind"] == "bunker"}
            for order in command(world, side, "steady").values():
                work = at.get(tuple(order.get("to") or ()) if isinstance(order.get("to"), list) else ())
                assert work is None or math.cos(work["heading"]) * (1 if side == "a" else -1) > 0


def test_no_two_squads_are_sent_into_one_work():
    met = 0
    for seed in range(1, 13):
        for style in STYLES[1:4]:
            world = dug_start(seed, style, style)
            spots = {tuple(spot(w)) for w in world.arena.works}
            for side in SIDES:                              # asking for orders leaves the battle as it was
                world.hill["side"] = "b" if side == "a" else "a"
                for beat in (0, 4, 12):
                    world.round, world.tick = beat, beat * 1800
                    to = [tuple(o["to"]) for u, o in command(world, side, style).items()
                          if u in world.squads and isinstance(o.get("to"), list) and tuple(o["to"]) in spots]
                    assert len(to) == len(set(to)), (seed, style, side, beat)
                    met += len(to) > 1
    assert met > 20


def held_work(kind, style="ambusher"):
    """A battle in which a squad of b is known to sit in a work of this kind near the hill, and nobody else is known."""
    for seed in range(1, 30):
        world = dug_start(seed, style, "steady")
        hill = world.arena.hill
        for work in world.arena.works:
            if work["kind"] == kind and not work.get("pit") and length2(work["x"] - hill["x"], work["y"] - hill["y"]) < 150:
                foe = next(iter(u for u, s in world.squads.items() if s.side == "b"))
                know(world, "a", foe, spot(work))
                return world, work, foe
    raise AssertionError(kind)


def test_men_in_a_trench_are_for_the_tanks():
    world, _, foe = held_work("trench")
    world.round, world.tick = 12, 12 * 1800                 # late: the guards go for all the men they know of
    said = command(world, "a", "ambusher")
    assert not [u for u, o in said.items() if u in world.squads and o.get("target") == foe]
    assert [u for u, o in said.items() if u in world.machines and o.get("target") == foe]


def test_rifles_go_round_to_the_door_of_a_bunker():
    world, work, foe = held_work("bunker")
    world.round, world.tick = 12, 12 * 1800
    c, s = math.cos(work["heading"]), math.sin(work["heading"])
    mine = [q for q in world.squads.values() if q.spec == "a:Rifles"]
    for q in mine:                                          # before the slit
        stand_at(q, work["x"] + 80 * c, work["y"] + 80 * s)
    said = command(world, "a", "ambusher")
    assert not [q for q in mine if said[q.id].get("target") == foe]
    round_it = [said[q.id] for q in mine if said[q.id]["action"] == "move"]
    assert round_it and all(abs((o["to"][0] - work["x"]) * -s + (o["to"][1] - work["y"]) * c) > 40 for o in round_it)
    for q in mine:                                          # behind it
        stand_at(q, work["x"] - 40 * c, work["y"] - 40 * s)
    said = command(world, "a", "ambusher")
    assert [q for q in mine if said[q.id].get("target") == foe]


def test_who_is_in_a_work_is_known_only_from_what_was_seen():
    world, _, foe = held_work("trench")
    world.round, world.tick = 4, 4 * 1800
    del world.known["a"][foe]
    before = command(world, "a", "ambusher")
    work = next(w for w in world.arena.works if w["kind"] == "trench")
    stand_at(world.squads[foe], *spot(work))                # it is there, but nobody has seen it
    assert command(world, "a", "ambusher") == before


def test_late_guards_of_the_ambusher_come_out_and_hold_the_hill():
    world = dug_start(3, "ambusher", "hunter")
    rifles = [u for u, s in world.squads.items() if s.spec == "a:Rifles"]
    hill = [spot(w) for w in on_the_hill(world)]
    assert rifles and not [u for u in rifles if command(world, "a", "ambusher")[u].get("to") in hill]
    world.round, world.tick = 20, 20 * 1800
    said = command(world, "a", "ambusher")
    assert [u for u in rifles if said[u].get("to") in hill]


def test_the_at_rifles_of_steady_hold_a_work_of_the_hill():
    world = dug_start(3, "steady", "hunter")
    men = [u for u, s in world.squads.items() if s.side == "a" and s.spec == "a:AT rifles"]
    hill = [spot(w) for w in on_the_hill(world)]
    said = command(world, "a", "steady")
    assert men and [u for u in men if said[u].get("to") in hill]


def to_works(world, side, style):
    """The squads that are sent to a work, and to which."""
    at = {tuple(spot(w)): w["id"] for w in world.arena.works}
    return {u: at[tuple(o["to"])] for u, o in command(world, side, style).items()
            if u in world.squads and isinstance(o.get("to"), list) and tuple(o["to"]) in at}


@pytest.mark.parametrize("style", ["ambusher", "steady", "raider"])
def test_nobody_is_sent_into_a_work_that_the_enemy_is_known_to_hold(style):
    for seed in range(1, 9):
        world = dug_start(seed, style, "steady")
        world.round, world.tick = 2, 2 * 1800
        foe = next(u for u, s in world.squads.items() if s.side == "b")
        for wid in set(to_works(world, "a", style).values()):
            work = next(w for w in world.arena.works if w["id"] == wid)
            know(world, "a", foe, spot(work))
            assert wid not in to_works(world, "a", style).values(), (seed, wid)
            del world.known["a"][foe]


def test_nobody_is_sent_into_a_work_that_a_squad_of_theirs_holds():
    for seed in range(1, 9):
        world = dug_start(seed, "steady", "hunter")
        rockets, men = (next(u for u, s in world.squads.items() if s.spec == f"a:{name}") for name in ("Rockets", "AT rifles"))
        for one, other in ((rockets, men), (men, rockets)):
            wid = to_works(world, "a", "steady").get(other)
            if wid is not None:
                world.squads[one].mind["post"] = {"work": wid}
                assert to_works(world, "a", "steady").get(other) != wid
                world.squads[one].mind.pop("post")


def test_the_rockets_of_the_raider_lie_in_wait_in_works():
    sent = [to_works(dug_start(seed, "raider", "hunter"), "a", "raider") for seed in range(1, 9)]
    assert sum(len(one) for one in sent) >= 6


def test_who_could_not_get_into_a_work_does_not_walk_to_and_fro():
    world = dug_start(3, "steady", "hunter")
    man = next(s for s in world.squads.values() if s.spec == "a:AT rifles")
    for work in on_the_hill(world):                         # all are taken but the one that it stands by and could not use
        foe = next(u for u, s in world.squads.items() if s.side == "b" and u not in world.known["a"]) if len(
            world.known["a"]) < sum(s.side == "b" for s in world.squads.values()) else None
        if spot(work) != command(world, "a", "steady")[man.id].get("to") and foe:
            know(world, "a", foe, spot(work))
    work = next(w for w in on_the_hill(world) if spot(w) == command(world, "a", "steady")[man.id]["to"])
    man.order = {"action": "cover", "to": spot(work)}
    man.mind["done"] = True
    stand_at(man, work["x"] - 12, work["y"])
    said = command(world, "a", "steady")[man.id]
    assert said["to"] != spot(work)
    if spot(work) != said["to"] and not any(said["to"] == spot(w) for w in world.arena.works):
        assert length2(said["to"][0] - man.at()[0], said["to"][1] - man.at()[1]) < 1


def test_guards_go_into_a_work_by_the_gun_that_is_nearest_to_them_and_stay():
    went = 0
    for seed in range(1, 13):
        world = dug_start(seed, "ambusher", "hunter")
        lairs = [m.pos for m in world.machines.values() if m.spec == "a:Lurker"]
        for uid, wid in to_works(world, "a", "ambusher").items():
            squad, work = world.squads[uid], next(w for w in world.arena.works if w["id"] == wid)
            if squad.spec != "a:Rifles":
                continue
            went += 1
            near = min(lairs, key=lambda at: length2(squad.at()[0] - at[0], squad.at()[1] - at[1]))
            assert length2(work["x"] - near[0], work["y"] - near[1]) <= 110
            squad.mind["post"] = {"work": wid}              # it is in: there it stays
            assert command(world, "a", "ambusher")[uid]["action"] == "hold"
    assert went >= 4


def test_some_guards_start_close_behind_a_work_and_some_destroyers_in_a_pit():
    by, pits = 0, 0
    for seed in range(1, 25):
        world = dug_start(seed, "ambusher", "ambusher")
        plain = start(seed, "ambusher", "ambusher")
        for u, s in world.squads.items():
            if s.spec[2:] == "Rifles" and s.at() != plain.squads[u].at():
                by += any(w["kind"] in ("bunker", "trench", "wall") and not w.get("pit")
                          and length2(w["x"] - s.at()[0], w["y"] - s.at()[1]) < 20 for w in world.arena.works)
        pits += sum(any(w.get("pit") and abs(length2(w["x"] - m.pos[0], w["y"] - m.pos[1]) - 8) < 1 for w in world.arena.works)
                    for m in world.machines.values() if m.spec[2:] == "Lurker")
    assert by >= 4 and pits >= 4


def test_the_nearest_squad_stops_the_enemys_clock_from_a_work_and_spent_rockets_hold_one():
    world = dug_start(3, "ambusher", "hunter")
    hill = {w["id"] for w in on_the_hill(world)}
    world.round, world.tick, world.hill["side"] = 2, 2 * 1800, "b"
    rifles = [u for u, s in world.squads.items() if s.spec == "a:Rifles"]
    assert [u for u in rifles if to_works(world, "a", "ambusher").get(u) in hill]
    world = dug_start(3, "raider", "hunter")
    for s in world.squads.values():
        if s.side == "a":
            s.rockets, s.mind["flash"] = 0, 1.0
    said = command(world, "a", "raider")
    assert all(said[u]["action"] == "cover" and to_works(world, "a", "raider")[u] in hill for u, s in world.squads.items() if s.side == "a")


def beside_the_hill(style, stopped):
    """An enemy squad known in a trench or bunker beside the hill, not on it, while the hill is a's."""
    for seed in range(1, 60):
        world = dug_start(seed, style, "steady")
        hill = world.arena.hill
        for work in world.arena.works:
            if work["kind"] in ("trench", "bunker") and hill["r"] + 12 < length2(work["x"] - hill["x"], work["y"] - hill["y"]) < 148:
                foe = next(u for u, s in world.squads.items() if s.side == "b")
                know(world, "a", foe, spot(work))
                world.round, world.tick, world.hill["side"] = 6, 6 * 1800, "a"
                if stopped:
                    world.hill["stopped"] = None
                return world, foe
    raise AssertionError("no such field")


def test_a_tank_goes_for_men_in_a_work_beside_the_hill_and_another_looks_for_whoever_stops_the_clock():
    world, foe = beside_the_hill("steady", False)
    know(world, "a", "b1", [world.arena.size - 60, 60])     # machines are about: men further off are not worth the way
    said = command(world, "a", "steady")
    assert [u for u in world.machines if said.get(u, {}).get("target") == foe]
    world, foe = beside_the_hill("steady", True)
    hill, said = world.arena.hill, command(world, "a", "steady")
    assert [u for u in world.machines if said.get(u, {}).get("action") == "attack" and isinstance(said[u].get("to"), list)
            and length2(said[u]["to"][0] - hill["x"], said[u]["to"][1] - hill["y"]) < 45]


def test_men_in_a_bunker_are_taken_from_behind_also_when_they_were_seen_long_ago():
    world, work, foe = held_work("bunker")
    for m in world.machines.values():
        if m.side == "a":
            m.status = ABANDONED
    for uid, m in world.machines.items():
        if m.side == "b":
            know(world, "a", uid, m.pos[:2], status="destroyed")
    c, s = math.cos(work["heading"]), math.sin(work["heading"])
    mine = [q for q in world.squads.values() if q.side == "a"]
    for q in mine:
        stand_at(q, work["x"] + 80 * c, work["y"] + 80 * s)
    for beat in (12, 20):                                   # the sighting is from the beginning
        world.round, world.tick = beat, beat * 1800
        world.known["a"][foe].update(seen=False, t=0.0)
        said = command(world, "a", "ambusher")
        assert not [q for q in mine if said[q.id].get("target") == foe]


def test_tanks_do_not_stand_on_a_trench_or_an_obstacle():
    for seed in range(1, 9):
        world = dug_start(seed, "steady", "hunter")
        world.round, world.tick = 6, 6 * 1800
        for u, order in command(world, "a", "steady").items():
            if u in world.machines and isinstance(order.get("to"), list):
                assert all(part.away(*order["to"]) >= 4.5 for parts in works.lie(world).works.values() for part in parts
                           if part.kind not in ("wall", "wire")), seed
