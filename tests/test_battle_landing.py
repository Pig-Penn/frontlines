"""Landing craft and landings (docs/battle-sea-contracts.md, 15.11)."""

import json

import pytest

from frontlines.battle import parts, runner, sea, sim, water
from frontlines.battle.admirals import BOATS, commander
from frontlines.battle.coast import generate_coast
from frontlines.battle.commanders import DESIGNS, STYLES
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
