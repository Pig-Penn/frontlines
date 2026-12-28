"""Landing craft and landings (docs/battle-sea-contracts.md, 15.11)."""

import json
from dataclasses import replace

import pytest

from frontlines.battle import admirals, crew, foot, parts, runner, sea, sim, water
from frontlines.battle.admirals import BOATS, commander
from frontlines.battle.coast import generate_coast
from frontlines.battle.commanders import DESIGNS, STYLES
from frontlines.battle.maths import length2
from frontlines.battle.model import FIGHTING, Squad
from frontlines.battle.orders import check_orders
from frontlines.storage import read_json

CATALOG = parts.load_catalog(sea=True)
TANK = next(d for d in DESIGNS["hunter"] if d["name"] == "Hunter")
RIFLES = next(d for d in DESIGNS["hunter"] if d.get("weapon") == "rifles")
CAR = {"name": "Car", "hull": "scout_car", "engine": "e100", "tracks": "tyres", "turret": "small", "gun": "20",
       "armour": {part: {"front": 10, "side": 10, "rear": 10} for part in ("hull", "turret")}}
CRAFT = {"name": "Craft", "hull": "landing_craft"}
USUAL = {"fire": "free", "speed": "full"}


def forces(arena, *aboard, craft=1):
    at = {"plan": ""}
    a = {**at, "designs": [TANK, CRAFT, *aboard], "force": [{"design": "Hunter", "at": "start"}, *[{"design": "Craft", "at": "start"}] * craft,
                                                           *({"design": d["name"], "at": "aboard"} for d in aboard)]}
    b = {**at, "designs": [TANK], "force": [{"design": "Hunter", "at": "start"}]}
    made = {"a": parts.check_force(CATALOG, arena, "a", a), "b": parts.check_force(CATALOG, arena, "b", b)}
    far = arena.size - 60.0 if arena.sea["side"] == "south" else 60.0
    made["a"].machines[0].update(x=60.0, y=far)
    made["b"].machines[0].update(x=arena.size - 60.0, y=far)
    return made


def world_with(*aboard, seed=3, craft=1):
    arena = generate_coast(seed)
    made = forces(arena, *aboard, craft=craft)
    return sim.new_world(CATALOG, arena, made, seed), made


def run(world, rounds, orders):
    told = []
    for k in range(rounds):
        told += sim.play_round(world, orders if k == 0 else {"a": {}, "b": {}}).events
    return told


@pytest.mark.parametrize("cargo", (RIFLES, CAR))
@pytest.mark.parametrize("seed", (3, 5))
def test_it_puts_them_on_the_beach_and_goes_home(cargo, seed):
    world, made = world_with(cargo, seed=seed)
    assert not made["a"].rejections
    boat, who = next(iter(world.boats)), world.boats["a2"].cargo.id
    assert who == "a3" and who not in world.machines and who not in world.squads and world.unit(who) is world.boats[boat].cargo
    to = [world.arena.hill["x"], world.arena.hill["y"]]
    told = run(world, 5, {"a": {boat: {"action": "land", "to": to, **USUAL}, who: {"action": "attack", "to": to, **USUAL}}, "b": {}})
    ashore = [e for e in told if e["type"] == "sea" and e["what"] == "ashore"]
    assert [e["cargo"] for e in ashore] == [who] and world.boats[boat].cargo is None and world.unit(who).status == FIGHTING
    unit = world.unit(who)
    x, y = unit.at() if isinstance(unit, Squad) else unit.pos[:2]
    assert water.depth(world.arena, *ashore[0]["pos"][:2]) < 0.9 and water.depth(world.arena, x, y) < 0         # and on its way inland
    assert world.boats[boat].ramp == 0 and world.machines[boat].order["action"] == "retreat" and not world.boats[boat].aground
    assert unit.order["action"] == "attack"


def test_who_does_not_fit_starts_on_land():
    arena = generate_coast(3)
    made = forces(arena, TANK | {"name": "Second"}, RIFLES, craft=1)["a"]
    assert len(made.rejections) == 1 and "room" in made.rejections[0]["reason"]
    assert [m.get("aboard") for m in made.machines] == [None, None, None] and made.squads[0]["aboard"] == "a2"
    made = forces(arena, RIFLES, craft=0)["a"]
    assert "room" in made.rejections[0]["reason"] and "aboard" not in made.squads[0]


def test_those_aboard_are_known_to_their_own_side_alone():
    world, _ = world_with(RIFLES)
    mine, theirs = sim.view_of(world, "a"), sim.view_of(world, "b")
    assert [q.id for q in mine.squads] == ["a3"] and mine.boats[0].cargo is mine.squads[0]
    assert not theirs.squads and not theirs.boats and "a3" not in theirs.known
    assert sim.strength(world, "a") == sum(world.unit_spec(uid).cost for uid in ("a1", "a3"))
    taken, bad = check_orders(world, "a", {"plan": "", "orders": [{"units": ["a2"], "action": "land", "to": [500, 300]}, {"units": ["a3"], "action": "attack", "to": [500, 500]}]})
    assert set(taken) == {"a2", "a3"} and not bad
    taken, bad = check_orders(world, "a", {"plan": "", "orders": [{"units": ["a1"], "action": "land", "to": [500, 300]}]})
    assert not taken and "nobody aboard" in bad[0]["reason"]
    taken, bad = check_orders(world, "b", {"plan": "", "orders": [{"units": ["b1"], "action": "land", "to": [500, 300]}]})
    assert not taken and "land" not in bad[0]["reason"]


def test_men_swim_ashore_from_a_lost_boat_or_drown():
    left = {}
    for near in (True, False):
        world, _ = world_with(RIFLES)
        m, boat, squad = world.machines["a2"], world.boats["a2"], world.boats["a2"].cargo
        out = -1.0 if world.arena.sea["side"] == "south" else 1.0
        x, y = 500.0, world.arena.hill["y"]
        while water.depth(world.arena, x, y) < (1.2 if near else 4.5):
            y += out
        m.pos[:2] = [x, y]
        sea.stow(world)
        m.status = "abandoned"
        told = run(world, 1, {"a": {}, "b": {}})
        assert boat.cargo is None and world.squads["a3"] is squad and [e for e in told if e.get("what") == "ashore"]
        assert all(water.depth(world.arena, man.x, man.y) < 1.4 for man in squad.up())
        left[near] = len(squad.up())
    assert left[True] >= 5 and left[False] <= 1


def test_a_landing_goes_on_byte_for_byte_from_any_round(tmp_path):
    specs = {"a": {"kind": "scripted", "strategy": "marine"}, "b": {"kind": "scripted", "strategy": "steady"}}
    made = runner.make_commanders(specs, field="coast")
    run_dir = runner.create_battle(tmp_path, "x", 2, specs, made, field="coast", rounds=7)
    last = runner.play_battle(run_dir, made)["latest_turn"]
    seen = 0
    for n in range(last):
        world, data = runner.load_world(run_dir, n), read_json(runner.round_path(run_dir, n + 1))
        seen += len(world.aboard) > 0
        again = sim.play_round(world, {side: data["orders"][side]["accepted"] for side in "ab"})
        assert json.loads(json.dumps(again.events)) == data["events"] and json.loads(json.dumps(world.to_dict())) == data["state"]
        assert json.loads(json.dumps(again.men)) == data["men"]
    assert seen >= 2 and not data["orders"]["a"]["rejections"]


def test_marine_belongs_to_a_coast():
    specs = {side: {"kind": "scripted", "strategy": "marine"} for side in "ab"}
    with pytest.raises(ValueError, match="coast"):
        runner.make_commanders(specs)
    assert runner.make_commanders(specs, field="coast")["a"].name == "marine" and set(BOATS) == set(STYLES)
    for side in "ab":
        arena = generate_coast(4)
        force = parts.check_force(CATALOG, arena, side, commander("marine").build(CATALOG, arena, side))
        assert not force.rejections and sum("aboard" in q for q in force.squads) == 2


@pytest.mark.parametrize("cargo", (RIFLES, CAR))
def test_a_torpedo_strikes_a_landing_craft(cargo):
    for seed in range(1, 6):
        world, _ = world_with(cargo, seed=seed)
        m = world.machines["a2"]
        world.torpedoes.append({"id": 99, "side": "b", "by": "b1", "pos": m.pos[:2], "way": [0.0, 1.0], "run": 100.0})
        told = run(world, 1, {"a": {}, "b": {}})
        assert [e for e in told if e.get("what") == "struck" and e["unit"] == "a2"]
        assert json.loads(json.dumps(world.to_dict())) and world.unit("a3")


def step(world):
    """A tenth of a second of a battle: a very short round."""
    end = world.catalog["end"]
    kept = dict(end)
    end.update(round_s=0.1, rounds=99999)
    try:
        return sim.play_round(world, {"a": {}, "b": {}}).events
    finally:
        end.update(kept)


def landing(cargo, seed=3, out=4.0):
    """A craft on the beach, those aboard on their way off."""
    world, _ = world_with(cargo, seed=seed)
    crew.new_order(world.machines["a2"], {"action": "land", "to": [400.0, world.arena.hill["y"]], **USUAL}, world)
    for _ in range(1500):
        if world.boats["a2"].out >= out and world.boats["a2"].ramp > 0.3:
            return world
        step(world)
    raise AssertionError("it never got there")


def ends(world, seconds):
    told = []
    for _ in range(int(seconds * 10)):
        told += step(world)
    return told


def test_they_get_off_a_boat_that_fills_and_a_new_order_holds_afterwards():
    world = landing(RIFLES)
    world.boats["a2"].water = 4.7
    crew.new_order(world.machines["a2"], {"action": "hold", **USUAL}, world)
    assert [e for e in ends(world, 6) if e.get("what") == "ashore"]
    ends(world, 6)
    assert world.boats["a2"].ramp == 0 and world.machines["a2"].order["action"] == "hold"


@pytest.mark.parametrize("out", (0.0, 4.0, 10.0))
@pytest.mark.parametrize("seed", (3, 5, 8))
def test_a_car_gets_out_of_a_craft_that_is_lost_on_the_beach(seed, out):
    world = landing(CAR, seed, out)
    m = world.machines["a2"]
    m.status = "abandoned"
    ends(world, 2)
    car = world.machines["a3"]
    crew.new_order(car, {"action": "move", "to": [400.0, world.arena.hill["y"]], **USUAL}, world)
    there = list(car.pos)
    told = ends(world, 15)
    assert car.status == FIGHTING and not [e for e in told if e["type"] == "stuck" and e["unit"] == "a3"]
    assert length2(car.pos[0] - there[0], car.pos[1] - there[1]) > 30 and car.pos[2] - world.arena.height(*car.pos[:2]) < 1.8


def test_nobody_is_left_in_a_boat_that_goes_down():
    world, _ = world_with(RIFLES)
    world.boats["a2"].water = 9.5
    told = ends(world, 1.1)
    assert world.boats["a2"].sunk is not None and world.boats["a2"].cargo is None and [e for e in told if e.get("what") == "ashore"]


@pytest.mark.parametrize("seed", (3, 5))
def test_two_craft_sent_to_one_beach_land_beside_each_other(seed):
    world, _ = world_with(RIFLES, {**RIFLES, "name": "Second"}, seed=seed, craft=2)
    order = {"action": "land", "to": [300.0, world.arena.hill["y"]], **USUAL}
    told = run(world, 3, {"a": {"a2": order, "a3": dict(order)}, "b": {}})
    ashore = [e for e in told if e.get("what") == "ashore"]
    assert not [e for e in told if e["type"] == "ram"] and len(ashore) == 2 and abs(ashore[0]["t"] - ashore[1]["t"]) < 15
    assert 10 < abs(ashore[0]["pos"][0] - ashore[1]["pos"][0]) < 40


def test_a_craft_does_not_turn_back_for_an_order_to_the_beach_it_is_going_to():
    world, _ = world_with(RIFLES, {**RIFLES, "name": "Second"}, craft=2)
    order = {"action": "land", "to": [300.0, world.arena.hill["y"]], **USUAL}
    for uid in ("a2", "a3"):
        crew.new_order(world.machines[uid], dict(order), world)
    m = world.machines["a3"]
    while not m.mind.get("landing", {}).get("in"):
        ends(world, 0.1)
    ends(world, 4)
    assert abs(m.mind["landing"]["at"][0] - 300.0) > 10                    # the other one lands there
    crew.new_order(m, {**order, "to": [m.mind["landing"]["at"][0], order["to"][1]]}, world)
    ends(world, 0.2)
    assert m.mind["landing"]["in"]


def test_marine_flees_to_a_beach_ahead_of_a_craft_that_goes():
    """One beside or behind it would make it turn about, towards the craft beside it."""
    world, _ = world_with(RIFLES)
    crew.new_order(world.machines["a2"], {"action": "land", "to": [700.0, world.arena.hill["y"]], **USUAL}, world)
    ends(world, 20)
    m, view = world.machines["a2"], replace(sim.view_of(world, "a"), t=40.0)
    view.known["b9"] = {"hull": "torpedo_boat", "pos": [m.pos[0] + 200.0, m.pos[1], 0.0], "status": FIGHTING, "t": 40.0, "seen": True}
    order = next(o for o in commander("marine").command(view)["orders"] if o["units"] == ["a2"])
    assert m.vel[0] > 6 and order["action"] == "land" and 30 < order["to"][0] - m.pos[0] < 60


def test_marine_sails_at_once_and_its_tanks_wait_for_the_men():
    arena = generate_coast(4)
    made = {side: parts.check_force(CATALOG, arena, side, commander(name).build(CATALOG, arena, side)) for side, name in (("a", "marine"), ("b", "raider"))}
    view = sim.view_of(sim.new_world(CATALOG, arena, made, 4), "a")
    orders = {uid: o for o in commander("marine").command(view)["orders"] for uid in o["units"]}
    lands = [o for o in orders.values() if o["action"] == "land"]
    assert len(lands) == 2 and all(abs(o["to"][0] - arena.hill["x"]) < 100 for o in lands)
    assert [orders[m.id]["action"] for m in view.machines if view.specs[m.spec[2:]].hull_id == "medium"] == ["cover", "cover"]
    assert not {q.id for q in view.squads} & set(orders)                    # who is aboard has nothing to do yet


def meeting(name, known, t=60.0, seed=4, side="b"):
    """What each squad of ``name`` is told when it knows of these, and its view."""
    arena, foe = generate_coast(seed), "a" if side == "b" else "b"
    made = {side: parts.check_force(CATALOG, arena, side, commander(name).build(CATALOG, arena, side)),
            foe: parts.check_force(CATALOG, arena, foe, commander("marine").build(CATALOG, arena, foe))}
    view = replace(sim.view_of(sim.new_world(CATALOG, arena, made, seed), side), t=t)
    out = -1.0 if arena.sea["side"] == "south" else 1.0
    shore = next(y for k in range(100) if water.depth(arena, arena.hill["x"], y := arena.hill["y"] + 5.0 * k * out) > 0)
    for uid, (hull, off, speed) in known.items():                           # ``off``: metres inland from the water's edge at the hill
        view.known[uid] = {"hull": hull, "pos": [arena.hill["x"], shore - off * out, 6.0], "vel": [speed, 0.0, 0.0], "status": FIGHTING, "t": t, "seen": True}
    orders = {uid: o for o in commander(name).command(view)["orders"] for uid in o["units"]}
    return view, orders, shore, out


@pytest.mark.parametrize("name", STYLES)
@pytest.mark.parametrize("seed", (4, 5))
def test_one_squad_meets_those_who_come_by_sea(name, seed):
    def to_the_beach(view, orders, shore):
        return [s.id for s in view.squads if s.id in orders and orders[s.id]["action"] == "cover" and "to" in orders[s.id]
                and 60 < abs(orders[s.id]["to"][1] - shore) < 130]
    view, orders, shore, _ = meeting(name, {}, seed=seed)
    assert not to_the_beach(view, orders, shore)
    view, orders, shore, _ = meeting(name, {"a4": ("landing_craft", -40, 5.0)}, seed=seed)
    sent = to_the_beach(view, orders, shore)
    armed = {s.id for s in view.squads if view.squad_specs[s.spec[2:]].weapon != "rockets"}
    assert len(sent) == (name != "raider") and set(sent) <= armed
    view, orders, _, _ = meeting(name, {"a4": ("landing_craft", -40, 0.0), "a6": ("squad", 60, 0.0)}, seed=seed)
    assert [s for s in armed if orders.get(s, {}).get("target") == "a6"] or name == "raider"
    view, orders, shore, _ = meeting(name, {"a4": ("landing_craft", -40, -8.0)}, t=200.0, seed=seed)       # nobody comes so late
    assert not to_the_beach(view, orders, shore)


def test_who_must_stop_the_clock_does_not_go_to_the_beach():
    view, _, _, _ = meeting("steady", {"a4": ("landing_craft", -40, 5.0)})
    assert admirals._meets(view)[0] is not None
    view.hill["side"] = "a"
    assert admirals._meets(view) == (None, [])                              # its only squad without rockets
    view, _, _, _ = meeting("hunter", {"a4": ("landing_craft", -40, 5.0)})
    view.hill["side"], hill = "a", view.arena.hill
    nearest = min(view.squads, key=lambda s: (length2(s.at()[0] - hill["x"], s.at()[1] - hill["y"]), s.id))
    assert admirals._meets(view)[0] not in (None, nearest)


def test_a_craft_just_off_the_beach_does_not_turn_back_for_a_few_metres():
    world, _ = world_with(RIFLES)
    m, order = world.machines["a2"], {"action": "land", "to": [300.0, world.arena.hill["y"]], **USUAL}
    crew.new_order(m, dict(order), world)
    while not m.mind.get("landing", {}).get("in"):
        ends(world, 0.1)
    ends(world, 2)
    for x, goes_on in ((330.0, True), (450.0, False)):
        crew.new_order(m, {**order, "to": [x, order["to"][1]]}, world)
        ends(world, 0.2)
        assert m.mind["landing"]["in"] == goes_on


def test_a_landing_broken_off_begins_anew():
    world, _ = world_with(RIFLES)
    m, order = world.machines["a2"], {"action": "land", "to": [300.0, world.arena.hill["y"]], **USUAL}
    crew.new_order(m, dict(order), world)
    while not m.mind.get("landing", {}).get("in"):
        ends(world, 0.1)
    crew.new_order(m, {"action": "retreat", **USUAL}, world)
    ends(world, 35)
    crew.new_order(m, dict(order), world)
    ends(world, 0.5)
    assert not m.mind["landing"]["in"] and "astern" not in m.mind and m.drive > 0


def test_men_on_the_islet_stay_there():
    for seed in (3, 5):
        world, _ = world_with(RIFLES, seed=seed)
        islet = next(p for p in world.arena.places if p["kind"] == "islet")
        m, squad = world.machines["a2"], world.boats["a2"].cargo
        m.pos[:2] = [islet["x"], islet["y"]]
        sea.stow(world)
        m.pos[1], m.status = 40.0 if world.arena.sea["side"] == "south" else world.arena.size - 40.0, "abandoned"
        ends(world, 1.1)
        foot.new_order(squad, {"action": "attack", "to": [world.arena.hill["x"], world.arena.hill["y"]], **USUAL}, world)
        for _ in range(60):
            ends(world, 0.5)
            assert all(water.depth(world.arena, man.x, man.y) < 1.4 for man in squad.up())
            assert all(length2(man.x - islet["x"], man.y - islet["y"]) < 70 for man in squad.up())


def test_the_islet_means_the_beach_before_it():
    for seed in (3, 5, 8, 9):
        world, _ = world_with(RIFLES, seed=seed)
        islet = next(p for p in world.arena.places if p["kind"] == "islet")
        told = run(world, 5, {"a": {"a2": {"action": "land", "to": [islet["x"], islet["y"]], **USUAL}}, "b": {}})
        assert [e for e in told if e.get("what") == "ashore"]


def test_a_second_try_begins_with_backing_off():
    world, _ = world_with(RIFLES)
    m = world.machines["a2"]
    m.order = {"action": "land", "to": [400.0, world.arena.hill["y"]], **USUAL}
    m.mind["astern"] = world.t + 3.0
    ends(world, 1.0)
    assert m.drive < 0
