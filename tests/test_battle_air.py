"""Planes and anti-aircraft guns (docs/battle-air-contracts.md, section 14 of the battle contracts)."""

import copy
import json
import math
import random
from pathlib import Path

import pytest

from frontlines.battle import air, briefing, crew, flak, orders, parts, pilots, runner, sight, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import AIR, STYLES, ScriptedCommander
from frontlines.battle.model import DESTROYED, FIGHTING, Force, Impact, Shell, munition
from frontlines.cli import build_parser
from frontlines.storage import read_json
from test_battle_foot import MEN, TANK, field

ROOT = Path(__file__).resolve().parents[1]
CATALOG = parts.load_catalog(planes=True)
RULE = CATALOG["air"]
BOMBER = {"name": "Hammer", "hull": "attack_plane", "stores": "bombs"}
ROCKETER = {"name": "Lance", "hull": "attack_plane", "stores": "rockets"}
FIGHTER = {"name": "Falcon", "hull": "fighter"}
SCOUT = {"name": "Eye", "hull": "scout_plane"}
FLAK = {"name": "Flak", "hull": "flak_gun", "turret": "flak_mount", "gun": "37aa", "armour": {"turret": {"front": 10}}}
TRUCK = {**FLAK, "name": "Flak truck", "hull": "flak_truck", "engine": "e100", "tracks": "tyres"}


def world_of(a=(), b=(), arena=None, seed=1, first=1.0, **air_rule):
    """Units as (design, x, y); planes come in at their own edge. The battle does not end by itself."""
    catalog = copy.deepcopy(CATALOG)
    catalog["end"].update(quiet_s=1e9, stranded_s=1e9, hill_s=1e9, rounds=1000, round_s=10)
    catalog["air"]["visits"]["first_s"] = first
    for key, change in air_rule.items():
        catalog["air"][key].update(change)
    forces = {}
    for side, group in (("a", a), ("b", b)):
        force = forces[side] = Force(side, {}, [], [])
        for i, (design, x, y) in enumerate(group):
            uid, at = f"{side}{i + 1}", {"x": float(x), "y": float(y), "heading": 0.0 if side == "a" else math.pi}
            if parts.is_plane(catalog, design):
                spec, bad = parts.make_plane(catalog, design)
                force.plane_specs[design["name"]] = spec
                force.planes.append({"id": uid, "design": design["name"], **at})
            else:
                men = design["hull"] == "squad"
                spec, bad = (parts.make_squad if men else parts.make_spec)(catalog, design)
                (force.squad_specs if men else force.specs)[design["name"]] = spec
                (force.squads if men else force.machines).append({"id": uid, "design": design["name"], **at})
            assert spec, bad
    return sim.new_world(catalog, arena or field(), forces, seed)


def play(world, seconds, **given):
    """Events of so many seconds; ``a1={...}`` is an order, which stands."""
    told = []
    for k in range(round(seconds / 10)):
        first = {side: {uid: {"fire": "free", "speed": "full", **o} for uid, o in given.items() if uid[0] == side} for side in "ab"}
        told += sim.play_round(world, first if k == 0 else {"a": {}, "b": {}}).events
    return told


def of(events, kind, what=None):
    return [e for e in events if e["type"] == kind and (what is None or e.get("what") == what)]


def in_the_air(design=FIGHTER, others=(), pos=(500.0, 500.0, 200.0), vel=(90.0, 0.0, 0.0), **more):
    """A world with one plane up there."""
    world = world_of([(design, 0, 500), (MEN, 60, 960)], [(TANK, 980, 100), *others], **more)
    plane = world.planes["a1"]
    air._comes(world, plane)
    plane.pos, plane.vel = list(pos), list(vel)
    return world, plane


def shell(world, plane, by="b1", gun="37aa", ammo="he"):
    return Shell(id=900, by=by, ammo=ammo, gun=gun, pos=list(plane.pos), vel=[0.0, 0.0, 500.0], muzzle=800.0)


class Sure:
    """Rolls that are given."""
    def __init__(self, *rolls):
        self.rolls = list(rolls)

    def random(self):
        return self.rolls.pop(0)


# -- buying ------------------------------------------------------------------------------

def test_without_the_switch_there_is_nothing_of_it():
    plain, told = parts.load_catalog(), parts.battle_json()
    assert "air" not in plain and "air" not in told
    assert not {"flak_gun", "flak_truck"} & set(plain["hulls"]) and "flak_mount" not in plain["turrets"] and "37aa" not in plain["guns"]
    assert {"flak_gun", "flak_truck"} <= set(CATALOG["hulls"])


def test_a_plane_has_a_fixed_price_and_takes_a_place():
    arena = generate_arena(3)
    force = parts.check_force(CATALOG, arena, "a", {"designs": [BOMBER, SCOUT, TANK], "plan": "",
                                                    "force": [{"design": TANK["name"]}, {"design": "Hammer"}, {"design": "Eye"}]})
    assert not force.rejections
    assert [p["id"] for p in force.planes] == ["a2", "a3"] and [p["design"] for p in force.planes] == ["Hammer", "Eye"]
    assert force.plane_specs["Hammer"].cost == RULE["planes"]["attack_plane"]["cost"] and all(p["x"] == 0 for p in force.planes)
    full = parts.check_force(CATALOG, arena, "a", {"designs": [SCOUT, TANK], "plan": "", "force": [{"design": TANK["name"]}] + [{"design": "Eye"}] * 9})
    assert len(full.planes) + len(full.machines) == CATALOG["max_machines"] and full.rejections


@pytest.mark.parametrize("design, word", [
    ({"name": "X", "hull": "attack_plane", "stores": "torpedo"}, "stores"),
    ({"name": "", "hull": "fighter"}, "name")])
def test_a_wrong_plane_is_refused_with_a_reason(design, word):
    spec, bad = parts.make_plane(CATALOG, design)
    assert spec is None and any(word in r["path"] for r in bad)


def test_a_force_of_planes_alone_is_none():
    force = parts.check_force(CATALOG, generate_arena(3), "a", {"designs": [FIGHTER], "force": [{"design": "Falcon"}], "plan": ""})
    assert not force.planes and force.machines and force.rejections


# -- visits ------------------------------------------------------------------------------

@pytest.mark.parametrize("side", ["a", "b"])
def test_it_comes_from_its_own_edge_leaves_and_comes_again_rearmed(side):
    far = [(TANK, 100, 60), (TANK, 900, 60)]
    crew = ([far[0], (BOMBER, 0, 500)], [far[1]]) if side == "a" else ([far[0]], [far[1], (BOMBER, 0, 500)])
    world = world_of(*crew, visits={"stays_s": 20, "turns_s": 15}, first=3.0)
    plane, edge = world.planes[f"{side}2"], 0 if side == "a" else 1024
    assert not plane.on
    events = play(world, 10)
    assert of(events, "air", "comes")[0]["t"] == pytest.approx(3.0, abs=0.2) and plane.on
    assert abs(plane.pos[0] - edge) < 500
    plane.stores = 1
    events = play(world, 60)
    assert of(events, "air", "goes")[0]["why"] == "time" and of(events, "air", "comes") and plane.stores == 4


def test_a_damaged_plane_goes_home_for_good_and_lives():
    world, plane = in_the_air()
    plane.parts["wing_l"] = "damaged"
    events = play(world, 120)
    assert of(events, "air", "goes")[0]["why"] == "damaged" and not of(events, "air", "comes")
    assert not plane.on and plane.back is None and plane.status == FIGHTING


def test_hold_keeps_it_away():
    world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60)])
    assert not of(play(world, 30, a2={"action": "hold"}), "air", "comes")
    assert of(play(world, 10, a2={"action": "patrol", "to": [500.0, 500.0]}), "air", "comes")


# -- flight ------------------------------------------------------------------------------

@pytest.mark.parametrize("design", [BOMBER, FIGHTER, SCOUT])
def test_it_flies_within_what_it_can_do_and_circles_its_place(design):
    world = world_of([(TANK, 100, 60), (design, 0, 500)], [(TANK, 900, 60)], visits={"stays_s": 1000})
    plane = world.planes["a2"]
    kind = world.plane_specs[plane.spec].kind
    play(world, 20, a2={"action": "patrol", "to": [500.0, 500.0]})
    for _ in range(12):
        poses = sim.play_round(world, {"a": {}, "b": {}}).planes["poses"]
        for p, q in zip(poses, poses[1:]):
            speed = math.dist(p[:3], q[:3]) * 10
            assert kind["stall"] * 0.9 < speed < kind["top"] * 1.35 and q[2] > 15 and q[7] == 1
            assert math.dist(q[:2], (500, 500)) < 700
            up = 1 - 2 * (q[4] ** 2 + q[5] ** 2)
            assert up > -0.1                                # never on its back
    assert plane.status == FIGHTING


def test_he_pulls_out_of_any_dive_that_leaves_room():
    for seed, down in enumerate((0.3, 0.5, 0.8)):
        world, plane = in_the_air(BOMBER, pos=(500.0, 500.0, 230.0), vel=(95 * math.sqrt(1 - down * down), 0.0, -95 * down), seed=seed + 1)
        low = min(p[2] for _ in range(2) for p in sim.play_round(world, {"a": {}, "b": {}}).planes["poses"])
        assert plane.status == FIGHTING and low > 5, down


def test_too_low_it_meets_the_ground_and_bursts_there():
    world, plane = in_the_air(BOMBER, [(MEN, 548, 500)], pos=(500.0, 500.0, 25.0), vel=(60.0, 0.0, -50.0))
    events = play(world, 10)
    crash = of(events, "air", "crash")[0]
    assert plane.status == DESTROYED and of(events, "status")[0]["reason"] == "crashed" and plane.on
    assert math.dist(crash["pos"][:2], plane.pos[:2]) < 0.1 and plane.pos[2] < 2
    assert any(e["unit"] == "b2" for e in of(events, "man"))
    where = list(plane.pos)
    play(world, 10)
    assert plane.pos == where                               # the wreck lies still


def test_a_plane_without_its_engine_glides_down():
    world, plane = in_the_air()
    plane.parts["engine"] = "out"
    for _ in range(12):
        sim.play_round(world, {"a": {}, "b": {}})
    assert plane.status == DESTROYED or not plane.on


# -- strikes -----------------------------------------------------------------------------

def struck(design, foe, seconds=60, seed=1, **more):
    world = world_of([(MEN, 100, 60), (design, 0, 500)], [(foe, 800, 500), (MEN, 1000, 1000)], seed=seed, **more)
    events = play(world, seconds, a2={"action": "strike", "to": [800.0, 500.0]}, a1={"action": "hold", "fire": "hold"})
    return world, events


@pytest.mark.parametrize("design, arm, many", [(BOMBER, "bomb", 2), (ROCKETER, "rocket", 4)])
def test_a_pass_drops_half_of_what_it_has_and_comes_down_near(design, arm, many):
    near = []
    for seed in range(1, 7):
        world, events = struck(design, TANK, seed=seed)
        drops = of(events, "air", "drop")
        assert drops and all(d["arm"] == arm for d in drops)
        assert len([d for d in drops if d["t"] < drops[0]["t"] + 2]) == many
        assert [d["left"] for d in drops] == list(range(world.plane_specs["a:" + design["name"]].kind["stores"][design["stores"]][1] - 1, -1, -1))[:len(drops)]
        ends = {e["shell"]: e["pos"] for e in events if e["type"] in ("hit", "impact")}
        near += [math.dist(ends[d["shell"]][:2], (800, 500)) for d in drops if d["shell"] in ends]
    assert sorted(near)[len(near) // 2] < 15 and max(near) < 60


def test_a_tank_is_knocked_out_by_strikes_now_and_then():
    out = 0
    for seed in range(1, 9):
        world, events = struck(BOMBER, TANK, seconds=90, seed=seed)
        out += world.machines["b1"].status != FIGHTING
        assert all(e["by"] == "a2" for e in of(events, "hit"))
        assert world.machines["b1"].hit_from is None         # no crew turns its front to the sky
    assert out >= 3


def test_cannon_fire_real_shells_and_run_out():
    world, events = struck(FIGHTER, TANK)
    shots = of(events, "shot")
    assert shots and all(s["arm"] == "cannon20" for s in shots) and world.planes["a2"].rounds == RULE["planes"]["fighter"]["rounds"] - len(shots)


def test_nothing_is_dropped_on_what_nobody_sees_or_beside_his_own():
    world = world_of([(MEN, 100, 60), (BOMBER, 0, 500)], [(MEN, 800, 500), (TANK, 980, 60)], arena=field(woods=[(800.0, 500.0, 60.0)]))
    assert not of(play(world, 60, a2={"action": "strike", "to": [800.0, 500.0]}, b1={"action": "hold", "fire": "hold"}), "air", "drop")
    world = world_of([(MEN, 785, 500), (BOMBER, 0, 500)], [(TANK, 800, 500)])
    quiet = {"action": "hold", "fire": "hold"}
    assert not of(play(world, 30, a2={"action": "strike", "to": [800.0, 500.0]}, a1=quiet, b1=quiet), "air", "drop")


def test_a_strike_at_a_place_breaks_the_work_there():
    arena = field()
    size = CATALOG["works"]["sandbags" if "sandbags" in CATALOG["works"] else "wall"]["size"]
    kind = "sandbags" if "sandbags" in CATALOG["works"] else "wall"
    arena.works = [{"id": "w1", "kind": kind, "name": "Old wall", "x": 800.0, "y": 500.0, "heading": 0.0, "size": size,
                    "parts": [[800.0, 500.0 + k * size[1], 0.0] for k in (-1, 0, 1)]}]
    broke = 0
    for seed in range(1, 6):
        world = world_of([(TANK, 100, 60), (BOMBER, 0, 500)], [(TANK, 900, 60)], arena=copy.deepcopy(arena), seed=seed)
        events = play(world, 60, a2={"action": "strike", "to": [800.0, 500.0]})
        assert of(events, "air", "drop")
        broke += bool(of(events, "work"))
    assert broke


def test_what_he_fires_and_drops_from_beyond_the_edge_comes_down_too():
    world, events = struck(ROCKETER, TANK)
    outside = [d["shell"] for d in of(events, "air", "drop") if d["pos"][0] > 1024]
    assert outside and all(math.dist(e["pos"][:2], (800, 500)) < 40 for e in events if e.get("shell") in outside and e["type"] in ("hit", "impact"))


# -- orders ------------------------------------------------------------------------------

def test_planes_take_their_own_orders_and_nobody_else_does():
    world = world_of([(TANK, 100, 60), (BOMBER, 0, 500), (SCOUT, 0, 500)], [(TANK, 900, 60)])

    def ask(*rows):
        return orders.check_orders(world, "a", {"orders": list(rows), "plan": ""})

    good, bad = ask({"units": ["a2"], "action": "strike", "to": [500, 500]}, {"units": ["a3"], "action": "patrol", "to": [500, 500]})[:2]
    assert not bad and good["a2"]["action"] == "strike" and good["a3"]["action"] == "patrol"
    for row, word in (({"units": ["a2"], "action": "move", "to": [500, 500]}, "plane"), ({"units": ["a1"], "action": "patrol", "to": [500, 500]}, "no plane"),
                      ({"units": ["a3"], "action": "strike", "to": [500, 500]}, "nothing to strike with"), ({"units": ["a2"], "action": "strike"}, "strike needs")):
        good, bad = ask(row)[:2]
        assert not good and any(word in r["reason"] for r in bad), row
    good, bad = ask({"units": ["all"], "action": "hold"})[:2]
    assert set(good) == {"a1"} and not bad


# -- sight -------------------------------------------------------------------------------

def test_a_plane_sees_over_a_wood_but_not_into_it():
    arena = field(woods=[(500.0, 500.0, 70.0)])
    behind = world_of([(TANK, 300, 500), (SCOUT, 0, 500)], [(TANK, 700, 500)], arena=arena)
    sight.update(behind)
    assert not behind.known["a"]
    plane = behind.planes["a2"]
    air._comes(behind, plane)
    plane.pos = [450.0, 500.0, 160.0]
    for _ in range(10):
        sight.update(behind)
    assert "b1" in behind.known["a"]
    inside = world_of([(TANK, 100, 60), (SCOUT, 0, 500)], [(MEN, 500, 500)], arena=arena)
    plane = inside.planes["a2"]
    air._comes(inside, plane)
    plane.pos = [350.0, 500.0, 160.0]
    for _ in range(10):
        sight.update(inside)
    assert not inside.known["a"]


def test_planes_are_known_in_the_sky_and_never_among_the_others():
    world, plane = in_the_air(others=[(MEN, 600, 500)])
    air.look(world)
    entry = world.sky["b"]["a1"]
    assert entry["seen"] and entry["by"] == ["b1", "b2"][-len(entry["by"]):] and entry["kind"] == "fighter" and "a1" not in world.known["b"]
    plane.on = False
    world.tick += int(RULE["sight"]["forget_s"] * 60) + 60
    air.look(world)
    assert not entry["seen"] and not entry["by"]


# -- fire at planes ----------------------------------------------------------------------

@pytest.mark.parametrize("gun", [FLAK, TRUCK])
def test_a_lone_gun_shoots_a_plane_down_or_sends_it_home(gun):
    lost = hurt = 0
    for seed in range(1, 9):
        world, events = struck(BOMBER, gun, seconds=90, seed=seed)
        plane = world.planes["a2"]
        lost += plane.status != FIGHTING
        hurt += plane.status == FIGHTING and "damaged" in plane.parts.values()
        assert any(s["unit"] == "b1" and s["ammo"] == "he" for s in of(events, "shot"))
    assert lost + hurt >= 5 and lost >= 1


def test_the_gun_leads_a_plane_that_crosses():
    world, plane = in_the_air(others=[(FLAK, 500, 300)], vel=(100.0, 0.0, 0.0), flak={"lead_error": 0.0, "lay_error": 0.0})
    exact = len(of(play(world, 10), "air", "hit"))
    world, plane = in_the_air(others=[(FLAK, 500, 300)], vel=(100.0, 0.0, 0.0), flak={"lead_error": 0.6, "lay_error": 0.06})
    assert exact > len(of(play(world, 10), "air", "hit"))


def test_a_shell_that_misses_bursts_in_the_air():
    world, plane = in_the_air(others=[(FLAK, 500, 300)], flak={"lead_error": 1.5, "lay_error": 0.2})
    gone = [e for e in of(play(world, 20), "impact") if e["what"] == "gone"]
    assert gone and any(e["pos"][2] > 100 for e in gone)


def test_the_gun_fights_on_the_ground_when_no_plane_comes():
    world = world_of([({**TANK, "armour": {"hull": {"front": 25, "side": 15, "rear": 10}, "turret": {"front": 25, "side": 15, "rear": 10}}}, 400, 500)], [(FLAK, 700, 500)])
    events = play(world, 10, a1={"action": "hold", "fire": "hold"})
    assert any(s["unit"] == "b1" for s in of(events, "shot")) and any(e["by"] == "b1" and e["result"] == "through" for e in of(events, "hit"))


def test_a_shot_at_the_ground_counts_though_the_machine_gun_fires_at_a_plane():
    """The quiet clock: small arms fire at planes on whole seconds, and the main gun may go off at the same moment."""
    world = world_of([(TANK, 400, 500)], [(TANK, 700, 500)])
    m = world.machines["a1"]
    world.tick, m.fired_at = 600, 2.0
    air.fired_up(m, world.t)
    assert air.fired_down(m) == 2.0
    crew._Crew(world, m, [], random.Random(1), []).fire("ap", [1.0, 0.0, 0.0], 0.0, "b1")
    assert air.fired_down(m) == world.t == 10.0


def test_the_truck_does_not_fire_through_its_cab():
    spec, bad = parts.make_spec(CATALOG, TRUCK)
    assert not bad and flak.blind(spec, 0.0, 0.0) and not flak.blind(spec, 0.0, 0.3) and not flak.blind(spec, 1.0, 0.0)
    assert not flak.blind(parts.make_spec(CATALOG, FLAK)[0], 0.0, 0.0)


def test_rifles_fire_at_low_planes_only_and_seldom_hit():
    low, plane = in_the_air(others=[(MEN, 560, 540)], pos=(500.0, 500.0, 120.0))
    assert of(play(low, 10), "air", "tracer")
    assert plane.parts["engine"] == "ok" or plane.status == FIGHTING
    high, plane = in_the_air(others=[(MEN, 560, 540)], pos=(500.0, 500.0, 320.0), small_arms={"reach": 200})
    events = [e for _ in range(4) for e in air.second(high, random.Random(1))]
    air.look(high)
    assert high.sky["b"]["a1"]["by"] and not of(events + air.second(high, random.Random(1)), "air", "tracer")


def test_a_fighter_goes_for_a_bomber():
    downed = 0
    for seed in range(1, 6):
        world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60), (BOMBER, 0, 500)], seed=seed, visits={"stays_s": 200})
        patrol = {"action": "patrol", "to": [512.0, 512.0]}
        events = play(world, 120, a2=patrol, b2=patrol)
        downed += any(e["unit"] == "b2" for e in of(events, "air", "hit"))
    assert downed >= 2


# -- damage ------------------------------------------------------------------------------

@pytest.mark.parametrize("box, where, part", [("body", 0.0, "engine"), ("body", 0.4, "pilot"), ("body", 0.6, "tank"), ("body", 0.75, "control"),
                                              ("wing_l", 0.1, "wing_l"), ("wing_r", 0.1, "wing_r"), ("tail", 0.1, "control")])
def test_what_a_shell_harms(box, where, part):
    world, plane = in_the_air()
    events = air.harm(world, plane, box, 37, True, "b1", Sure(0.0, where, 1.0))
    assert plane.parts[part] == "out" and of(events, "air", "part")[0]["part"] == part
    falls = part in ("pilot", "wing_l", "wing_r", "control")
    assert (plane.status == DESTROYED) == falls and bool(of(events, "air", "down")) == falls and len(of(events, "status")) == falls
    assert (plane.fire > 0) == (part == "tank")


def test_armour_keeps_small_things_out():
    world, plane = in_the_air(BOMBER)
    assert not air.harm(world, plane, "body", 37, False, "b1", Sure(0.0, 0.0, 1.0)) and plane.parts["engine"] == "ok"
    assert air.harm(world, plane, "wing_l", 37, False, "b1", Sure(0.0, 0.0, 1.0))


def test_a_shell_meets_the_plane_where_it_is_at_that_moment():
    world, plane = in_the_air(vel=(100.0, 0.0, 0.0))
    dt = 1 / 60
    round_ = shell(world, plane)
    x, y, z = plane.pos
    assert air.met(world, round_, [x, y, z - 5], [x, y, z + 5], dt)[1:] == ("a1", "body")
    assert air.met(world, round_, [x, y + 60, z - 5], [x, y + 60, z + 5], dt) is None
    assert air.met(world, round_, [x, y + 3, z - 5], [x, y + 3, z + 5], dt)[2] == "wing_l"
    round_.by = "a1"
    assert air.met(world, round_, [x, y, z - 5], [x, y, z + 5], dt) is None
    events = air.hit(world, Impact(shell(world, plane), [x, y, z], [0, 0, 1], "plane", "a1", "wing_l", None), random.Random(3))
    assert events[0]["what"] == "hit" and events[0]["by"] == "b1"


def test_a_fire_goes_out_or_brings_it_down():
    ends = set()
    for seed in range(12):
        world, plane = in_the_air()
        plane.fire, rng = 0.001, random.Random(seed)
        for _ in range(12):
            air.second(world, rng)
        assert plane.fire == 0 or plane.status == DESTROYED
        ends.add(plane.status)
    assert ends == {FIGHTING, DESTROYED}


# -- the end -----------------------------------------------------------------------------

def test_a_side_with_only_planes_left_has_lost():
    world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60)])
    play(world, 10)
    world.machines["a1"].status = DESTROYED
    play(world, 10)
    assert world.outcome["winner"] == "b" and world.outcome["type"] == "destroyed" and world.planes["a2"].status == FIGHTING


def test_planes_count_when_time_runs_out_and_hold_no_hill():
    world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60)])
    world.catalog["end"]["rounds"] = 2
    play(world, 20)
    assert world.outcome["type"] == "time" and world.outcome["winner"] == "a"
    assert world.outcome["left"]["a"] - world.outcome["left"]["b"] == RULE["planes"]["fighter"]["cost"]
    held = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60)])        # one that is kept at home is worth nothing
    held.catalog["end"]["rounds"] = 2
    play(held, 20, a2={"action": "hold"})
    assert held.outcome["type"] == "time" and held.outcome["winner"] is None


def test_planes_do_not_keep_a_battle_going():
    """Two fixed guns out of each other's sight, one of them firing at a scout that circles."""
    world = world_of([({"name": "Gun", "hull": "mount", "turret": "shield", "gun": "50", "armour": {}}, 100, 60), (SCOUT, 0, 500)], [(FLAK, 700, 960)],
                     arena=field(woods=[(400.0, 500.0, 120.0)]), visits={"stays_s": 1000}, flak={"lead_error": 3.0})
    world.catalog["end"]["quiet_s"] = 60
    shots = of(play(world, 60, a2={"action": "patrol", "to": [700.0, 700.0]}), "shot")
    assert any(s["unit"] == "b1" for s in shots) and world.outcome["type"] == "stalemate" and world.outcome["t"] <= 61


# -- found by the review -----------------------------------------------------------------

def test_a_squads_rocket_is_the_same_with_planes_about():
    """Men and planes both have something called ``rocket``."""
    plain, launched = parts.load_catalog(), Shell(id=1, by="a1", ammo="rocket", gun="rocket", pos=[0, 0, 0], vel=[1, 0, 0], muzzle=1.0)
    assert munition(CATALOG, launched) == munition(plain, launched) == plain["small_arms"]["rocket"]
    launched.ammo = "he"
    assert munition(CATALOG, launched) is RULE["arms"]["rocket"]
    at_rifle = Shell(id=1, by="a1", ammo="at_rifle", gun="at_rifle", pos=[0, 0, 0], vel=[1, 0, 0], muzzle=1.0)
    assert munition(CATALOG, at_rifle) == plain["small_arms"]["at_rifle"]


def test_he_uses_his_bombs_when_the_cannon_is_empty_and_then_goes_home():
    world = world_of([(MEN, 100, 60), (BOMBER, 0, 500)], [(FLAK, 800, 500), (TANK, 980, 60)], visits={"stays_s": 300}, flak={"reach": 1})
    plane = world.planes["a2"]
    quiet = {"action": "hold", "fire": "hold"}
    play(world, 10, a2={"action": "strike", "to": [800.0, 500.0]}, a1=quiet, b1=quiet, b2=quiet)
    plane.rounds, events = 0, []
    for _ in range(12):
        events += play(world, 10)
        assert plane.rounds >= 0
        if of(events, "air", "goes"):
            break
    assert of(events, "air", "drop") and of(events, "air", "goes")[0]["why"] == "empty"


def test_a_fighter_does_not_fire_at_what_nobody_sees():
    world, plane = in_the_air(others=[(BOMBER, 0, 0)])
    foe = world.planes["b2"]
    world.sky["a"]["b2"] = {"seen": True, "t": world.t, "pos": [600.0, 500.0, 200.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "kind": "attack_plane", "by": []}
    foe.pos, plane.order = [500.0, 900.0, 200.0], {"action": "patrol", "to": [600.0, 500.0]}
    pilot, before = pilots._Pilot(world, plane, random.Random(1)), plane.rounds
    pilot.chase("b2")
    assert plane.rounds == before and plane.aim[0] > 0.9          # on to where it was
    world.sky["a"]["b2"]["by"], foe.pos = ["a1"], [600.0, 500.0, 200.2]
    pilot.chase("b2")
    assert plane.rounds == before - 1


def test_a_commander_is_not_told_who_hit_his_plane():
    world, plane = in_the_air(others=[(FLAK, 700, 960)])
    plane.hit_by, plane.mind["wrong"], world.known["a"] = "b2", [3.0, 4.0], {}
    view = sim.view_of(world, "a")
    assert view.planes[0].hit_by is None and "wrong" not in view.planes[0].mind and plane.hit_by == "b2"


def test_a_side_without_planes_does_not_hear_of_them():
    world = world_of([(TANK, 100, 60)], [(TANK, 900, 60), (SCOUT, 0, 500)])
    good, bad = orders.check_orders(world, "a", {"orders": [{"units": ["a1"], "action": "fly"}], "plan": ""})[:2]
    assert not good and all("patrol" not in r["reason"] for r in bad)


def test_the_rear_gunner_fires_back():
    world, plane = in_the_air(BOMBER, [(FIGHTER, 0, 0)])
    foe = world.planes["b2"]
    foe.on, foe.pos, foe.vel, foe.back = True, [400.0, 500.0, 200.0], [90.0, 0.0, 0.0], None
    air.look(world)
    assert any(e["unit"] == "a1" and e["at"] == "b2" for e in of(air.second(world, random.Random(1)), "air", "tracer"))
    foe.pos = [600.0, 500.0, 200.0]                               # ahead of him there is nobody to fire
    assert not any(e["unit"] == "a1" for e in of(air.second(world, random.Random(1)), "air", "tracer"))


def test_a_plane_that_falls_on_a_machine_hurts_it():
    world, plane = in_the_air(others=[({**TANK, "hull": "light", "engine": "e100", "turret": "open", "gun": "37", "armour": {}}, 560, 500)])
    plane.pos, plane.vel = [536.0, 500.0, 18.0], [55.0, 0.0, -48.0]
    events = play(world, 10)
    assert of(events, "air", "crash") and any(e["unit"] == "b2" and e["by"] == "a1" for e in of(events, "hit"))


# -- whole battles -----------------------------------------------------------------------

@pytest.fixture(scope="module")
def battle(tmp_path_factory):
    """Hunter with its bomber and its scout against ambusher with its gun, two rounds."""
    root, specs = tmp_path_factory.mktemp("air"), {"a": {"kind": "scripted", "strategy": "hunter"}, "b": {"kind": "scripted", "strategy": "ambusher"}}
    commanders = runner.make_commanders(specs)
    run = runner.create_battle(root, "w1", 5, specs, commanders, rounds=3, planes=True)
    runner.play_battle(run, commanders)
    return run


def test_a_state_that_was_written_and_read_goes_on_the_same(battle):
    world = runner.load_world(battle, 1)
    again = runner.load_world(battle, 1)
    again.load_state(json.loads(json.dumps(again.to_dict(), sort_keys=True)))
    one, two = (sim.play_round(w, {"a": {}, "b": {}}) for w in (world, again))
    assert one.events == two.events and one.planes == two.planes and world.to_dict() == again.to_dict()


def test_the_files_have_planes_only_where_there_are_any(battle, tmp_path):
    forces, first = read_json(battle / "forces.json"), read_json(runner.round_path(battle, 1))
    assert len(forces["a"]["planes"]) == 2 and "planes" not in forces["b"] and read_json(battle / "run.json")["settings"]["planes"] is True
    uids = [p["id"] for p in forces["a"]["planes"]]
    uid = uids[0]
    assert first["planes"]["ids"] == uids and len(first["planes"]["poses"]) == len(first["frames"]["poses"]) and all(len(p) == 16 for p in first["planes"]["poses"])
    assert uid in {p["id"] for p in first["state"]["planes"]} and uid not in first["state"]["known"]["b"]


def test_an_old_battle_without_the_table_opens_and_goes_on(tmp_path):
    specs = {side: {"kind": "scripted", "strategy": "steady"} for side in "ab"}
    commanders = runner.make_commanders(specs)
    run = runner.create_battle(tmp_path, "old", 4, specs, commanders, rounds=2)
    assert "air" not in read_json(run / "parts.json") and "planes" not in read_json(run / "run.json")["settings"]
    runner.play_battle(run, commanders)
    data = read_json(runner.round_path(run, 1))
    assert "planes" not in data and "planes" not in data["state"] and "sky" not in data["state"]


@pytest.mark.parametrize("style", sorted(STYLES))
def test_commanders_build_and_order_without_refusals(style):
    for seed in (2, 11, 23):
        arena = generate_arena(seed)
        for side in "ab":
            commander, plain = ScriptedCommander(style), ScriptedCommander(style)
            built = parts.check_force(CATALOG, arena, side, commander.build(CATALOG, arena, side))
            assert not built.rejections and [p["design"] for p in built.planes] == {"hunter": ["Hammer", "Eye"], "raider": ["Falcon"]}.get(style, [])
            guns = [s for s in built.specs.values() if s.turret.get("sky")]
            assert bool(guns) == (style in ("ambusher", "combined"))
            plain.air = False
            usual = parts.load_catalog()
            assert plain.build(CATALOG, arena, side) == commander.build(usual, arena, side)          # without planes all is as it was
    assert set(AIR) < set(STYLES)


def test_what_a_model_is_told_in_a_whole_battle(battle):
    for n in (1, 2):
        world, last = runner.load_world(battle, n), read_json(runner.round_path(battle, n))
        view = sim.view_of(world, "b", last)
        assert all(e["what"] == "hit" for e in view.last["events"] if e["type"] == "air") and "a6" not in view.known and "a6" in view.sky
        text, mine = briefing.orders_text(view), briefing.orders_text(sim.view_of(world, "a", last))
        assert "\nENEMY PLANES\n" in text and "YOUR PLANES" not in text and "bombs and" not in text
        assert "\nYOUR PLANES\n" in mine and "ENEMY PLANES" not in mine


def test_the_switch():
    parser = build_parser()
    given = ["battle", "--seed", "1", "--a", "scripted:hunter", "--b", "scripted:steady"]
    assert parser.parse_args([*given, "--planes"]).planes and not parser.parse_args(given).planes
