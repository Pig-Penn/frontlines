"""A coast, boats and torpedoes (docs/battle-sea-contracts.md, section 15 of the battle contracts)."""

import copy
import json
import math
from pathlib import Path

import pytest

from frontlines.battle import briefing, damage, helm, parts, physics, runner, sea, sim, water
from frontlines.battle.admirals import BOATS, CoastCommander
from frontlines.battle.arena import steepest
from frontlines.battle.coast import generate_coast
from frontlines.battle.commanders import STYLES
from frontlines.battle.digging import dig
from frontlines.battle.maths import axes, length2, to_body, sub
from frontlines.battle.model import DESTROYED, FIGHTING, Force, Impact, Shell
from frontlines.battle.sight import clear_line
from frontlines.model import rng_for
from frontlines.cli import build_parser
from frontlines.storage import read_json
from test_battle_ai import FULL, SPEC, FakeLeader, install
from test_battle_foot import MEN, TANK, field

CATALOG = parts.load_catalog(sea=True)
SEA = CATALOG["sea"]
PLATE = {"hull": {"front": 20, "side": 20, "rear": 10}, "turret": {"front": 30, "side": 20, "rear": 20}}
GUNBOAT = {"name": "Gunboat", "hull": "armoured_gunboat", "turret": "medium", "gun": "75s", "aft": {"turret": "medium", "gun": "75s"}, "armour": PLATE}
FLAKBOAT = {**GUNBOAT, "name": "Flak boat", "aft": {"turret": "flak_mount", "gun": "37aa"}}
MONITOR = {**GUNBOAT, "name": "Monitor", "aft": None}
RAIDER = {"name": "Raider", "hull": "torpedo_boat"}
LEVEL = 10.0
QUIET = {"action": "hold", "fire": "hold"}


def coast():
    """Flat ground, and the sea south of y = 200: five metres deep to y = 150."""
    arena = field()
    arena.heights = [[5.0 if y <= 150 else min(12.0, 5.0 + (y - 150) * 0.1)] * 129 for y in range(0, 1025, 8)]
    arena.sea = {"level": LEVEL, "side": "south"}
    arena.places = [{"id": "sea", "name": "The Bay", "x": 512.0, "y": 100.0, "kind": "sea"}]
    return arena


def world_of(a=(), b=(), arena=None, seed=1):
    """Units as (design, x, y) or with a heading. The battle does not end by itself."""
    catalog = copy.deepcopy(CATALOG)
    catalog["end"].update(quiet_s=1e9, stranded_s=1e9, hill_s=1e9, rounds=1000, round_s=10)
    forces = {}
    for side, group in (("a", [*a, (MEN, 60, 960)]), ("b", [*b, (MEN, 960, 960)])):
        force = forces[side] = Force(side, {}, [], [])
        for i, (design, x, y, *heading) in enumerate(group):
            at = {"id": f"{side}{i + 1}", "design": design["name"], "x": float(x), "y": float(y), "heading": float(heading[0]) if heading else 0.0 if side == "a" else math.pi}
            men = design["hull"] == "squad"
            make = parts.make_squad if men else parts.make_boat if parts.is_boat(catalog, design) else parts.make_spec
            spec, bad = make(catalog, design)
            assert spec, bad
            (force.squad_specs if men else force.specs)[design["name"]] = spec
            (force.squads if men else force.machines).append(at)
    return sim.new_world(catalog, arena or coast(), forces, seed)


def play(world, seconds, **given):
    """Events of so many seconds; ``a1={...}`` is an order, which stands."""
    told = []
    for k in range(round(seconds / 10)):
        first = {side: {uid: {"fire": "free", "speed": "full", **o} for uid, o in given.items() if uid[0] == side} for side in "ab"}
        told += sim.play_round(world, first if k == 0 else {"a": {}, "b": {}}).events
    return told


def of(events, kind, what=None):
    return [e for e in events if e["type"] == kind and (what is None or e.get("what") == what)]


# -- the battlefield ----------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(1, 9))
def test_a_coast_is_as_the_contract_says(seed):
    arena = dig(generate_coast(seed), CATALOG)
    south, level = arena.sea["side"] == "south", arena.sea["level"]

    def y(far):
        return far if south else arena.size - far
    for x in range(30, 1000, 30):
        off_islet = abs(x - 512) > 50
        assert not off_islet or water.depth(arena, x, y(90)) > 4
        assert water.depth(arena, x, y(140)) > 2                        # the channel past the islet
        assert all(arena.height(x, y(far)) > level for far in range(270, 1000, 30))
    assert arena.height(512, y(45)) > level + 4 and steepest(arena.heights) <= 0.45
    kinds = [p["kind"] for p in arena.places]
    assert kinds.count("beach") == 2 and kinds.count("sea") == kinds.count("islet") == 1
    dry = [(w["x"], w["y"]) for w in arena.woods] + [(h["x"], h["y"]) for h in arena.houses] + [(t[0], t[1]) for t in arena.trees] \
        + [(p[0], p[1]) for w in arena.works for p in w["parts"]]
    assert all(arena.height(px, py) > level for px, py in dry)
    assert generate_coast(seed).to_dict() == generate_coast(seed).to_dict()


def test_machines_and_men_keep_out_of_deep_water():
    world = world_of([(TANK, 100, 400), (MEN, 150, 400)])
    play(world, 80, a1={"action": "move", "to": [100, 60]}, a2={"action": "move", "to": [150, 60]})
    tank, men = world.machines["a1"], world.squads["a2"]
    assert 180 < tank.pos[1] < 215 and water.depth(world.arena, *tank.pos[:2]) <= SEA["wade"] + 0.3
    assert all(water.depth(world.arena, man.x, man.y) <= SEA["men_wade"] + 0.05 for man in men.men)


def test_deep_water_holds_a_machine_that_slides_in_and_the_shallows_are_slow():
    world = world_of([(TANK, 100, 400)])
    m = world.machines["a1"]
    m.pos[1], m.pos[2] = 160.0, world.arena.height(100, 160) + m.pos[2] - world.arena.height(100, 400)
    play(world, 60, a1={"action": "move", "to": [100, 400]})
    assert m.pos[1] > 185
    assert water.holds(world, 100, 195, 0, -5)[1] > 0 and water.holds(world, 100, 300, 5, 5) == (0.0, 0.0)


def test_a_shell_ends_at_the_water_and_does_little_there():
    world = world_of([(TANK, 100, 400)])
    t, what, *_ = physics.first_hit(world, [100, 100, 20], [100, 100, 0])
    assert what == "water" and t == pytest.approx(0.5)
    assert physics.first_hit(world, [100, 300, 20], [100, 300, 0])[1] == "ground"


# -- buying --------------------------------------------------------------------------------

def test_on_land_there_is_nothing_of_it():
    land = parts.load_catalog()
    assert "sea" not in land and not any("boat" in hull for hull in land["hulls"].values()) and "flak_mount" not in land["turrets"]
    assert parts.without_sea(CATALOG)["hulls"].keys() == land["hulls"].keys()


@pytest.mark.parametrize("design, word", [
    ({**GUNBOAT, "turret": "flak_mount"}, "turret"), ({**GUNBOAT, "aft": {"turret": "medium", "gun": "88"}}, "aft.gun"),
    ({**GUNBOAT, "armour": {"hull": {"front": 100}}}, "armour.hull.front"), ({"hull": "torpedo_boat"}, "name")])
def test_a_wrong_boat_is_refused_with_a_reason(design, word):
    spec, bad = parts.make_boat(CATALOG, design)
    assert spec is None and [b["path"] for b in bad] == [word]


def test_prices_follow_what_is_on_it():
    cost = {d["name"]: parts.make_boat(CATALOG, d)[0].cost for d in (GUNBOAT, FLAKBOAT, MONITOR, RAIDER)}
    assert cost["Monitor"] < cost["Flak boat"] < cost["Gunboat"] and 130 < cost["Raider"] < 145 and 150 < cost["Gunboat"] < 260


def test_a_force_of_boats_alone_is_none_and_boats_start_afloat():
    arena = generate_coast(3)
    only = parts.check_force(CATALOG, arena, "a", {"designs": [RAIDER], "force": [{"design": "Raider"}], "plan": ""})
    assert only.rejections and list(only.specs) == ["Standard tank"]
    both = parts.check_force(CATALOG, arena, "b", {"designs": [RAIDER, GUNBOAT, TANK], "plan": "", "force": [
        {"design": "Raider"}, {"design": "Tank"}, {"design": "Gunboat", "at": [900, 500]}]})
    assert not both.rejections and len(both.machines) == 3
    for entry in both.machines:
        wet = water.depth(arena, entry["x"], entry["y"])
        assert wet < 0 if entry["design"] == "Tank" else wet > 1.5
        assert arena.zones["b"][0] <= entry["x"] <= arena.zones["b"][1]


# -- floating and going ----------------------------------------------------------------------

@pytest.mark.parametrize("design, fast", [(GUNBOAT, 8.5), (RAIDER, 17.0)])
def test_a_boat_goes_as_fast_as_it_may_and_stops_where_it_should(design, fast):
    world = world_of([(design, 100, 80)])
    m, most = world.machines["a1"], 0.0
    told = []
    for _ in range(14):
        told += play(world, 10, a1={"action": "move", "to": [700, 80]}) if not told else play(world, 10)
        most = max(most, length2(*m.vel[:2]))
    assert 0.85 * fast < most <= fast + 0.1 and m.pos[2] == LEVEL
    assert length2(m.pos[0] - 700, m.pos[1] - 80) < 30 and of(told, "arrived") and length2(*m.vel[:2]) < 0.3


def test_it_goes_round_the_islet():
    arena = generate_coast(1)
    out = (lambda far: far) if arena.sea["side"] == "south" else (lambda far: arena.size - far)
    world = world_of([(GUNBOAT, 200, out(50))], arena=arena)
    seen = []
    play(world, 10, a1={"action": "move", "to": [800, out(50)]})
    for _ in range(12):
        play(world, 10)
        seen.append(world.boats["a1"].aground)
    assert world.machines["a1"].pos[0] > 760 and not any(seen)


@pytest.mark.parametrize("design", (GUNBOAT, RAIDER))
def test_two_boats_sent_to_one_place_do_not_ram_each_other(design):
    world = world_of([(design, 200, 80), (design, 150, 120)])
    order = {"action": "move", "to": [500.0, 80.0]}
    told = play(world, 80, a1=order, a2=dict(order))
    assert not of(told, "ram") and len(of(told, "arrived")) == 2
    assert all(length2(m.pos[0] - 500, m.pos[1] - 80) < 45 for m in world.machines.values())


def test_two_gunboats_that_attack_one_place_both_see_it():
    world, to = world_of([(GUNBOAT, 200, 60), (GUNBOAT, 150, 110)], arena=generate_coast(5)), [700.0, 350.0]
    order = {"action": "attack", "to": to}
    play(world, 80, a1=order, a2=dict(order))
    berths = [world.machines[uid].mind["berth"]["at"] for uid in ("a1", "a2")]
    assert length2(berths[0][0] - berths[1][0], berths[0][1] - berths[1][1]) > 30
    for uid in ("a1", "a2"):
        x, y = world.machines[uid].pos[:2]
        assert clear_line(world, [x, y, world.arena.sea["level"] + 2.0], [*to, water.surface(world.arena, *to) + 1.5])


def test_two_boats_that_go_home_do_not_ram_each_other_there():
    world = world_of([(RAIDER, 700, 145), (RAIDER, 700, 125)])
    told = play(world, 90, a1={"action": "retreat"}, a2={"action": "retreat"})
    assert not [e for e in of(told, "ram") if e["t"] > 30] and len(of(told, "arrived")) == 2      # (they turn side by side)


def test_a_boat_stops_beside_a_wreck_that_lies_where_it_should_go():
    world = world_of([(GUNBOAT, 200, 80), (GUNBOAT, 500, 80, math.pi / 2)])
    for gun in (world.machines["a2"], world.boats["a2"].aft):
        gun.crew = {seat: "lost" for seat in gun.crew}
    told = play(world, 80, a1={"action": "move", "to": [500, 80]})
    assert not of(told, "ram") and len(of(told, "arrived")) == 1


def test_it_stops_at_the_beach_and_gets_off_again():
    world = world_of([(GUNBOAT, 300, 145, math.pi / 2)])
    m, boat = world.machines["a1"], world.boats["a1"]
    m.vel = [0.0, 8.0, 0.0]
    told = play(world, 10, a1=QUIET)
    assert of(told, "sea", "aground") and 140 < m.pos[1] < 190
    play(world, 60, a1={"action": "move", "to": [300, 70]})
    assert m.pos[1] < 90 and not boat.aground


def test_an_order_to_a_place_on_land_means_the_water_before_it_but_an_attack_the_place():
    world = world_of([(GUNBOAT, 300, 100)])
    play(world, 10, a1={"action": "move", "to": [400, 600]})
    x, y = world.machines["a1"].order["to"]
    assert x == 400 and water.depth(world.arena, x, y) > 1.5 and y > 100
    play(world, 10, a1={"action": "attack", "to": [400, 600]})
    assert world.machines["a1"].order["to"] == [400, 600]


def test_the_second_gun_goes_with_the_boat_and_looks_astern():
    world = world_of([(GUNBOAT, 300, 100)], [(TANK, 300, 300)])
    play(world, 20, a1={"action": "attack", "target": "b1"}, b1=QUIET)
    m, aft = world.machines["a1"], world.boats["a1"].aft
    assert aft.pos == m.pos and axes(aft.rot)[0] == pytest.approx([-v for v in axes(m.rot)[0]], abs=1e-6)
    boxes = {name: centre for name, centre, *_ in physics.boxes(world, m)}
    assert {"hull", "bridge", "turret", "barrel", "aft", "aft_barrel"} <= set(boxes)
    frame = axes(m.rot)
    assert to_body(frame, sub(boxes["turret"], m.pos))[0] > 3 and to_body(frame, sub(boxes["aft"], m.pos))[0] < -4


def test_both_guns_fire_and_the_shots_say_which():
    world = world_of([(GUNBOAT, 300, 100)], [(TANK, 300, 300)])
    told = play(world, 60, a1={"action": "attack", "target": "b1"}, b1=QUIET)
    shots = [e for e in of(told, "shot") if e["unit"] == "a1"]
    assert {e.get("aft", False) for e in shots} == {True, False}
    assert world.machines["b1"].status != FIGHTING or any(e["type"] == "hit" and e["unit"] == "b1" for e in told)


# -- holes, water and the end --------------------------------------------------------------------

def test_a_hole_lets_water_in_it_leans_there_and_is_closed():
    world = world_of([(GUNBOAT, 300, 80)])
    m, boat = world.machines["a1"], world.boats["a1"]
    told = sea.hole(world, m, [303.0, 82.1, LEVEL - 0.5], 0.8, "b1")
    assert told[0]["what"] == "hole" and told[0]["at"][1] > 1.5
    play(world, 10, a1=QUIET)
    assert boat.water > 1 and boat.side > 0 and boat.trim > 0 and m.pos[2] < LEVEL
    assert axes(m.rot)[1][2] < 0 and axes(m.rot)[0][2] < 0                 # port side and bow are down
    told = play(world, 60)
    assert of(told, "sea", "closed") and not boat.holes and boat.water == 0 and m.status == FIGHTING


def test_a_big_hole_sinks_it_to_the_bottom():
    world = world_of([(GUNBOAT, 300, 80)])
    m = world.machines["a1"]
    sea.hole(world, m, [300.0, 82.1, LEVEL - 0.5], 5.0, "b1")
    told = play(world, 60, a1=QUIET)
    assert of(told, "sea", "sinks") and [e["reason"] for e in of(told, "status")] == ["sunk"] and m.status == DESTROYED
    draught = m.pos[2] - world.arena.height(*m.pos[:2])
    assert draught == pytest.approx(world.spec(m).hull["boat"]["draught"], abs=0.1)
    assert not of(play(world, 20), "status")                             # once only


def test_shells_through_the_hull_leave_holes_and_the_bridge_has_the_helmsman():
    world = world_of([(GUNBOAT, 300, 80)])
    m = world.machines["a1"]
    rng = rng_for(1, 1, "test")
    for box, z in (("hull", LEVEL + 0.3), ("bridge", LEVEL + 1.9)):
        shell = Shell(id=9, by="b1", ammo="ap", gun="75l", pos=[302.3, 82.0, z], vel=[0.0, -740.0, 0.0], muzzle=740.0)
        told = damage.hit(world, Impact(shell, [302.3, 82.0 if box == "hull" else 81.1, z], [0.0, -740.0, 0.0], "machine", "a1", box, "left"), rng)
        assert [e["result"] for e in told if e["type"] == "hit"] == ["through"] and bool(of(told, "sea", "hole")) == (box == "hull")
    assert m.crew["driver"] != "ok" or m.parts["engine"] in ("ok", "damaged", "out")


def test_a_shell_bounces_off_the_second_gun_and_does_not_meet_the_boat_again():
    told = []
    for seed in range(12):
        world = world_of([(GUNBOAT, 300, 80)])
        shell = Shell(id=9, by="b1", ammo="ap", gun="37", pos=[295.0, 80.9, LEVEL + 1.8], vel=[-700.0, -90.0, 0.0], muzzle=740.0)
        events = damage.hit(world, Impact(shell, shell.pos, shell.vel, "machine", "a1", "aft", "left"), rng_for(seed, 1, "test"))
        if world.shells:
            here = world.shells[-1]
            told.append(here)
            for _, centre, frame, half in physics.boxes(world, world.machines["a1"]):
                at = to_body(frame, sub(here.pos, centre))
                assert any(abs(v) > h for v, h in zip(at, half))
        assert events
    assert told


@pytest.mark.parametrize("planes", (False, True))
def test_every_commander_can_pay_for_what_it_brings_to_a_coast(planes):
    catalog = parts.load_catalog(planes=planes, sea=True)
    for name in ("hunter", "ambusher", "steady", "raider", "combined"):
        for side in "ab":
            arena = generate_coast(5)
            force = parts.check_force(catalog, arena, side, CoastCommander(name).build(catalog, arena, side))
            assert not force.rejections
            assert planes and name in ("hunter", "raider") or any(parts.is_afloat(force.specs[m["design"]]) for m in force.machines)


@pytest.mark.parametrize("seed", (1, 2, 3, 5))
def test_a_boat_sent_to_the_islet_or_behind_it_lies_in_water(seed):
    arena = generate_coast(seed)
    islet = next(p for p in arena.places if p["kind"] == "islet")
    for dy in (-40, -20, 0, 20, 40):
        for dx in (-30, 0, 30):
            x, y = water.afloat(arena, islet["x"] + dx, islet["y"] + dy, 11.5, 1.7)
            assert water.floats(arena, x, y, 11.5, 1.7) and length2(x - islet["x"], y - islet["y"]) < 160


@pytest.mark.parametrize("seed", (1, 3))
def test_the_islet_means_the_water_on_the_side_a_boat_comes_from(seed):
    arena = generate_coast(seed)
    islet = next(p for p in arena.places if p["kind"] == "islet")
    y = 60 if arena.sea["side"] == "south" else arena.size - 60
    order = {"action": "move", "to": [islet["x"], islet["y"]], "fire": "hold"}
    world = world_of([(GUNBOAT, 200, y)], [(GUNBOAT, 824, y)], arena=arena)
    play(world, 10, a1=order, b1=order)
    (ax, ay), (bx, by) = (world.machines[uid].order["to"] for uid in ("a1", "b1"))
    assert 30 < islet["x"] - ax < 60 and 30 < bx - islet["x"] < 60 and abs(ay - by) < 25


def test_both_guns_return_fire_and_neither_begins():
    for shot_at in (False, True):
        world = world_of([(GUNBOAT, 400, 80)], [(MONITOR, 520, 80)])
        a = world.machines["a1"]
        if shot_at:
            a.hit_at = 0.0
        told = play(world, 20, a1={"action": "hold", "fire": "return"}, b1={"action": "hold", "fire": "hold"})
        shots = [e for e in of(told, "shot") if e["unit"] == "a1"]
        assert shot_at == bool([e for e in shots if e.get("aft")]) == bool([e for e in shots if not e.get("aft")])


def test_a_torpedo_boat_stays_when_it_is_told_to():
    for order in ({"action": "hold"}, {"action": "move", "to": [400.0, 80.0]}, {"action": "attack", "target": "b1", "fire": "return"}):
        world = world_of([(RAIDER, 400, 80)], [(MONITOR, 620, 80)])
        assert not of(play(world, 20, a1=order, b1={"action": "hold", "fire": "hold"}), "sea", "torpedo")


def test_a_boat_turns_for_a_jammed_turret():
    world = world_of([(MONITOR, 400, 80)], [(MONITOR, 560, 110)])
    world.machines["a1"].parts["ring"] = "out"
    told = play(world, 30, a1={"action": "hold"}, b1={"action": "hold", "fire": "hold"})
    assert [e for e in of(told, "shot") if e["unit"] == "a1"]


def test_a_boat_far_down_goes_home_and_a_burning_wreck_sinks():
    world = world_of([(GUNBOAT, 500, 80)])
    m, boat = world.machines["a1"], world.boats["a1"]
    boat.water = 18.0
    told = play(world, 10, a1={"action": "move", "to": [800, 80]})
    assert of(told, "falls_back") and m.mind["floods"][0] < 240
    world = world_of([(GUNBOAT, 500, 80)])
    m = world.machines["a1"]
    m.crew = {seat: "lost" for seat in m.crew}
    world.boats["a1"].aft.crew = {seat: "lost" for seat in world.boats["a1"].aft.crew}
    m.fire = 1.0
    told = play(world, 90, a1=QUIET)
    assert of(told, "status")[0]["reason"] in ("crew lost", "ammunition exploded") and world.boats["a1"].sunk is not None


# -- torpedoes ------------------------------------------------------------------------------------

def torpedo(world, x, y, way=(1.0, 0.0), by="b1", run=50.0):
    world.torpedoes.append({"id": 99, "by": by, "pos": [float(x), float(y)], "way": list(way), "run": run})


def test_a_torpedo_strikes_a_boat_and_opens_it():
    world = world_of([(GUNBOAT, 300, 80, math.pi / 2)], [(RAIDER, 800, 80)])
    world.machines["a1"].crew = {seat: "lost" for seat in world.machines["a1"].crew}      # nobody to turn it away
    torpedo(world, 200, 80)
    told = play(world, 20, b1=QUIET)
    struck = of(told, "sea", "struck")
    assert len(struck) == 1 and struck[0]["unit"] == "a1" and struck[0]["by"] == "b1" and not world.torpedoes
    assert max(e["size"] for e in of(told, "sea", "hole")) == SEA["torpedo"]["hole"]


def test_it_ends_in_the_shallows_and_after_its_run_and_leaves_others_alone():
    world = world_of([(TANK, 300, 205)], [(RAIDER, 800, 60)])
    torpedo(world, 300, 100, (0.0, 1.0))
    torpedo(world, 100, 40, run=SEA["torpedo"]["range"] - 60)
    told = play(world, 20, b1=QUIET, a1=QUIET)
    ends = of(told, "sea", "spent")
    assert len(ends) == 2 and all(world.machines["a1"].parts[p] == "ok" for p in world.machines["a1"].parts)
    assert min(e["pos"][0] for e in ends) == pytest.approx(160, abs=3) and max(e["pos"][1] for e in ends) < 187


def test_a_torpedo_boat_attacks_fires_and_makes_off():
    hits, fired = 0, 0
    for seed in range(1, 7):
        world = world_of([(RAIDER, 150, 80)], [({**GUNBOAT, "armour": PLATE}, 480, 90, math.pi / 2)], seed=seed)
        world.boats["b1"].aft.crew = {seat: "lost" for seat in world.boats["b1"].aft.crew}
        for seat in ("gunner", "loader", "commander", "driver"):
            world.machines["b1"].crew[seat] = "lost"
        world.machines["b1"].crew["loader"] = "hurt"
        told = play(world, 60, a1={"action": "attack", "target": "b1"}, b1=QUIET)
        fired += len(of(told, "sea", "torpedo"))
        hits += len(of(told, "sea", "struck"))
    assert fired >= 6 and hits >= 3


def test_a_skipper_turns_away_from_a_torpedo():
    world = world_of([(RAIDER, 400, 80, math.pi / 2)], [(RAIDER, 900, 40)])
    torpedo(world, 250, 82)
    told = play(world, 20, a1=QUIET, b1=QUIET)
    assert not of(told, "sea", "struck")


def test_he_goes_back_to_his_place_afterwards():
    world, order = world_of([(RAIDER, 330, 80)]), {"action": "move", "to": [400.0, 80.0]}
    play(world, 20, a1=order)
    m, away = world.machines["a1"], []
    torpedo(world, m.pos[0] - 100, 90, run=SEA["torpedo"]["range"] - 200)
    for _ in range(4):
        play(world, 10, a1=dict(order))                     # the same order again changes nothing
        away.append(length2(m.pos[0] - 400, m.pos[1] - 80))
    assert max(away) > 30 and away[-1] < 25


def test_he_does_not_fire_through_a_friend():
    world = world_of([(RAIDER, 200, 80), (GUNBOAT, 280, 80)], [(GUNBOAT, 360, 80)])
    skipper = helm.Skipper(world, world.machines["a1"], [("a2", 280.0, 80.0, 0.0, 0.0, 12.0)], None, [])
    assert not skipper.runs([360.0, 80.0], 160.0) and skipper.runs([200.0 + 1, 40.0], 40.0)


# -- the end of a battle, and files ---------------------------------------------------------------

def test_a_side_with_only_boats_left_has_lost():
    world = world_of([(GUNBOAT, 200, 80)], [(TANK, 900, 700)])
    world.squads["a2"].status = DESTROYED
    sim.play_round(world, {"a": {}, "b": {}})
    assert world.outcome["winner"] == "b" and world.machines["a1"].status == FIGHTING


@pytest.fixture(scope="module")
def battle(tmp_path_factory):
    root, specs = tmp_path_factory.mktemp("sea"), {"a": {"kind": "scripted", "strategy": "hunter"}, "b": {"kind": "scripted", "strategy": "ambusher"}}
    runner.run_battle(root, "w1", 5, specs, rounds=3, field="coast")
    return root / "w1"


def test_a_state_that_was_written_and_read_goes_on_the_same(battle):
    world, again = runner.load_world(battle, 1), runner.load_world(battle, 1)
    again.load_state(json.loads(json.dumps(again.to_dict(), sort_keys=True)))
    one, two = (sim.play_round(w, {"a": {}, "b": {}}) for w in (world, again))
    assert one.events == two.events and one.boats == two.boats and world.to_dict() == again.to_dict()


def test_the_files_say_what_the_viewer_needs(battle):
    forces, first = read_json(battle / "forces.json"), read_json(runner.round_path(battle, 1))
    assert read_json(battle / "run.json")["settings"]["field"] == "coast" and read_json(battle / "arena.json")["sea"]["side"] in ("north", "south")
    ids = first["boats"]["ids"]
    assert len(ids) == 2 and all(uid in first["frames"]["ids"] for uid in ids)
    assert len(first["boats"]["poses"]) == len(first["frames"]["poses"]) and all(len(p) == 10 for p in first["boats"]["poses"])
    assert "aft" in forces["b"]["specs"]["Gunboat"] and "aft" not in forces["b"]["specs"]["Striker"]


def test_a_battle_on_land_has_nothing_of_it(tmp_path):
    specs = {side: {"kind": "scripted", "strategy": "steady"} for side in "ab"}
    runner.run_battle(tmp_path, "old", 4, specs, rounds=1)
    data = read_json(runner.round_path(tmp_path / "old", 1))
    assert "boats" not in data and "boats" not in data["state"] and "torpedoes" not in data["state"]
    assert "sea" not in read_json(tmp_path / "old" / "arena.json") and "sea" not in read_json(tmp_path / "old" / "parts.json")
    assert "field" not in read_json(tmp_path / "old" / "run.json")["settings"]
    with pytest.raises(ValueError):
        runner.run_battle(tmp_path, "new", 4, specs, rounds=1, field="moon")


@pytest.mark.parametrize("style", sorted(STYLES))
def test_commanders_build_and_order_without_refusals(style):
    for seed in (2, 11, 23):
        arena = generate_coast(seed)
        for side in "ab":
            built = parts.check_force(CATALOG, arena, side, CoastCommander(style).build(CATALOG, arena, side))
            assert not built.rejections and [m["design"] for m in built.machines].count(BOATS[style][1]["name"]) == 1
    assert set(BOATS) == set(STYLES)


def test_their_orders_are_taken(battle):
    for n in (1, 2):
        data = read_json(runner.round_path(battle, n))
        assert not data["orders"]["a"]["rejections"] and not data["orders"]["b"]["rejections"]


def test_without_boats_a_model_is_told_nothing_false_of_the_sea(battle):
    offered = parts.without_sea(parts.load_catalog(False, True))
    arena = generate_coast(5)
    rules = briefing.build_rules(offered, arena)
    assert "sea lies" in rules and "need not be out" in rules and "boat" not in briefing.build_text(offered, arena, "a") + briefing.orders_rules(offered, arena)
    world, last = runner.load_world(battle, 2), read_json(runner.round_path(battle, 2))
    for side in "ab":
        view = sim.view_of(world, side, last)
        assert "errors" not in json.dumps([b.aft.mind for b in view.boats if b.aft])
        assert briefing.orders_text(view) and {b.id[0] for b in view.boats} <= {side}


def test_a_model_plays_on_a_coast(tmp_path, monkeypatch):
    middle = {side: {"plan": "On.", "orders": [{"units": [f"{side}1"], "action": "attack", "to": [512, 512]}]} for side in "ab"}
    install(monkeypatch, a=FakeLeader(FULL, middle["a"]), b=FakeLeader(FULL, middle["b"]))
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=2, field="coast")
    data = read_json(runner.round_path(tmp_path / "x", 2))
    assert "boats" not in data and all(data["orders"][side]["accepted"] and not data["orders"][side]["rejections"] for side in "ab")


def test_the_switch():
    parser = build_parser()
    given = ["battle", "--seed", "1", "--a", "scripted:hunter", "--b", "scripted:steady"]
    assert parser.parse_args([*given, "--field", "coast"]).field == "coast" and parser.parse_args(given).field == "land"
