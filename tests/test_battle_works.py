"""Field works (docs/battle-works-contracts.md, section 13 of the battle contracts)."""

import copy
import json
import math
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from frontlines.battle import crew, digging, foot, parts, physics, route, runner, sight, sim, smallarms, works
from frontlines.battle.arena import _in_house, generate_arena
from frontlines.battle.model import FIGHTING, Arena, Impact, Shell, World
from frontlines.cli import build_parser
from frontlines.storage import read_json
from test_battle_foot import CATALOG, GUN, MEN, TANK, field, know, make_world, order, run

ROOT = Path(__file__).resolve().parents[1]
RULE = CATALOG["works"]
CAR = {"name": "Car", "hull": "scout_car", "turret": "open", "gun": "20", "armour": {},
       "engine": parts.fitting_engines(CATALOG, CATALOG["hulls"]["scout_car"])[0],
       "tracks": parts.fitting_tracks(CATALOG, CATALOG["hulls"]["scout_car"])[0]}
FAR_TANK = (TANK, 900, 100, 3.14)


def work(kind, x=500.0, y=500.0, heading=0.0, count=1, **more):
    """A straight work whose parts lie side by side about (x, y)."""
    size, s, c = [float(v) for v in RULE[kind]["size"]], math.sin(heading), math.cos(heading)
    apart = RULE[kind].get("apart", size[1])
    rows = [[x - (k - (count - 1) / 2) * apart * s, y + (k - (count - 1) / 2) * apart * c, heading] for k in range(count)]
    return {"id": f"{kind}1", "kind": kind, "name": f"Old {kind}", "x": x, "y": y, "heading": heading, "size": size, "parts": rows, **more}


def ground(*made, **more):
    arena = field(**more)
    arena.works = list(made)
    return arena


def world_of(made, a=(), b=(FAR_TANK,), **more):
    return make_world(a, b, arena=ground(*made), **more)


def settled(kind, count=1, threat=(700.0, 500.0), **more):
    """A squad that has taken up a work, with the enemy to its front."""
    world = world_of([work(kind, count=count)], [(MEN, 485, 500, 0.0)], **more)
    order(world, "a1", "move", to=[500.0, 500.0], face=list(threat))
    run(world, 25)
    assert world.squads["a1"].mind["post"]["work"] == f"{kind}1"
    return world


def shell(ammo="he", calibre="75l", pos=(0.0, 0.0, 0.0), vel=(-400.0, 0.0, 0.0)):
    gun = CATALOG["guns"][calibre]
    return Shell(1, "b1", ammo, calibre, list(pos), list(vel), 0, gun["velocity"]) if "muzzle" not in Shell.__dataclass_fields__ \
        else Shell(**{f: v for f, v in {"id": 1, "by": "b1", "gun": calibre, "ammo": ammo, "pos": list(pos), "vel": list(vel),
                                        "muzzle": float(gun["velocity"]), "age": 0}.items() if f in Shell.__dataclass_fields__})


def strike(world, wid, part=0, ammo="he", calibre="75l", pos=None, face="front", rng=None):
    """A shell meets a work, as in a round."""
    made = works.lie(world).works[wid][part]
    at = pos or [made.x + made.deep, made.y, made.ground + 0.4]
    impact = Impact(shell(ammo, calibre, at), at, [-600.0, 0.0, 0.0], "work", wid, str(part), face)
    rng = rng or random.Random(1)
    works.enters(world, impact, rng)
    return impact, smallarms.blast(world, impact, rng) + works.struck(world, impact, rng)


# -- where they lie ---------------------------------------------------------------------

@pytest.fixture(scope="module")
def dug():
    return [digging.dig(generate_arena(seed), CATALOG) for seed in range(301, 313)]


def test_the_ground_stays_and_the_same_seed_gives_the_same_works(dug):
    plain = generate_arena(301)
    assert "works" not in plain.to_dict()
    with_works = dug[0].to_dict()
    again = digging.dig(generate_arena(301), CATALOG).to_dict()
    assert with_works == again and Arena.from_dict(json.loads(json.dumps(with_works))) == dug[0]
    with_works.pop("works")
    assert with_works == plain.to_dict()


def test_both_sides_get_the_same_and_nothing_overlaps(dug):
    for arena in dug:
        hill, own = arena.hill, {"a": [], "b": []}
        rows = ("hedgehogs", "teeth")
        for made in arena.works[6 if arena.works[4]["kind"] in rows else 4:]:            # the hill's come first
            own["a" if made["x"] < 512 else "b"].append(("row" if made["kind"] in rows else made["kind"]) + str(made.get("pit", "")))
        assert sorted(own["a"]) == sorted(own["b"]) and "bunker" in own["a"] and "trench" in own["a"]
        assert {"trench", "wall", "bunker"} <= {made["kind"] for made in arena.works if math.hypot(
            made["x"] - hill["x"], made["y"] - hill["y"]) < hill["r"]}
        names = [p["name"].lower() for p in arena.places + arena.works]
        assert len(set(names)) == len(names) and arena.place(arena.works[0]["name"]) == arena.works[0]
        for i, made in enumerate(arena.works):
            for x, y, heading in made["parts"]:
                s, c, (deep, long, _) = math.sin(heading), math.cos(heading), made["size"]
                assert not arena.in_wood(x, y) and not _in_house(arena.houses, x, y, deep / 2)
                for tx, ty, _ in arena.trees:
                    u, v = (tx - x) * c + (ty - y) * s, (ty - y) * c - (tx - x) * s
                    assert abs(u) > deep / 2 or abs(v) > long / 2
                for other in arena.works[:i]:
                    room = (math.hypot(deep, long) + math.hypot(*other["size"][:2])) / 2
                    assert all(math.hypot(x - p[0], y - p[1]) > room for p in other["parts"])


def test_every_start_line_has_its_way_to_the_hill(dug):
    for arena in dug[:4]:
        world = World(1, CATALOG, arena, {}, {})
        for wheels in (False, True):
            for x in (180.0, 844.0):
                way = route.find(world, (x, 512.0), (arena.hill["x"], arena.hill["y"]), wheels=wheels)
                assert way and math.hypot(way[-1][0] - arena.hill["x"], way[-1][1] - arena.hill["y"]) < 30


def test_a_catalog_from_before_knows_no_works():
    old = json.loads(parts.DATA.read_text(encoding="utf-8"))
    del old["works"]
    old = parts.ready(old)
    assert digging.dig(generate_arena(3), old).works == []
    bad = json.loads(parts.DATA.read_text(encoding="utf-8"))
    bad["works"]["trench"]["cover"] = "good"
    with pytest.raises(ValueError, match="works.trench.cover"):
        parts.ready(bad)


def test_the_switch(tmp_path):
    specs = {side: {"kind": "scripted", "strategy": "hunter"} for side in "ab"}
    for on in (True, False):
        run_dir = runner.create_battle(tmp_path, f"w{on}", 5, specs, runner.make_commanders(specs), works=on)
        assert ("works" in read_json(run_dir / "arena.json")) is on
        assert read_json(run_dir / "run.json")["settings"].get("works", False) is on
        assert bool(runner.load_world(run_dir, 0).works) is on
    assert build_parser().parse_args(["battle", "--seed", "1", "--a", "x", "--b", "y", "--no-works"]).no_works


def test_nobody_starts_on_works_and_a_gun_near_a_pit_starts_in_it(dug):
    for arena in dug[:6]:
        pit = works.pits(arena, "a")[0]
        raw = {"designs": [GUN, TANK, MEN], "plan": "", "force": [
            {"design": "Gun", "at": [pit["x"] - 25, pit["y"]]}, {"design": "Tank", "at": [pit["x"], pit["y"]]},
            {"design": "Men", "at": [pit["x"], pit["y"] + 4]}]}
        force = parts.check_force(CATALOG, arena, "a", raw)
        gun, tank = force.machines
        assert (gun["x"], gun["y"], gun["heading"]) == (pit["x"], pit["y"], pit["heading"])
        for unit in (tank, *force.squads):
            for made in arena.works:
                assert all(math.hypot(unit["x"] - x, unit["y"] - y) > made["size"][1] / 2 for x, y, _ in made["parts"])


# -- sight and bullets --------------------------------------------------------------------

def test_what_stops_a_line():
    world = world_of([work("wall")])
    low, high = [450.0, 500.0, 0.8], [450.0, 500.0, 2.5]
    assert not sight.clear_line(world, low, [550.0, 500.0, 0.8])
    assert sight.clear_line(world, high, [550.0, 500.0, 2.5])
    assert sight.clear_line(world, [498.5, 500.0, 0.8], [550.0, 500.0, 0.8])        # over it from close behind
    world.works["wall1"][0] = 0.0
    world.physics.pop("lines", None)
    assert sight.clear_line(world, low, [550.0, 500.0, 0.8])

    world = world_of([work("bunker")])
    inside, slit = [501.0, 500.0, 1.3], [600.0, 500.0, 1.5]
    assert not sight.clear_line(world, [400.0, 500.0, 1.5], slit)
    assert sight.clear_line(world, inside, slit) and sight.clear_line(world, slit, inside)
    assert not sight.clear_line(world, inside, [500.0, 600.0, 1.5])                  # neither slit nor door
    assert sight.clear_line(world, inside, [400.0, 500.0, 1.5])                     # the door
    assert not sight.clear_line(world, [501.0, 500.0, 0.7], slit)                   # below the slit
    assert sight.clear_line(world_of([work("wire"), work("hedgehogs", y=520.0)]), [450.0, 500.0, 0.5], [550.0, 510.0, 0.5])


def test_who_is_down_in_a_trench_is_seen_only_from_close_by():
    world = world_of([work("trench", count=3)])
    up, down = [500.0, 500.0, 0.3], [500.0, 500.0, -0.7]
    assert sight.clear_line(world, [600.0, 500.0, 1.5], up) and not sight.clear_line(world, [600.0, 500.0, 1.5], down)
    assert sight.clear_line(world, [505.0, 500.0, 1.5], down)
    assert not sight.clear_line(world, [500.0, 512.0, 0.5], down)                   # nor along it: a trench has bends


def test_cover():
    def kept(kind, x, y, threat, up=1.5):
        return works.cover(world_of([work(kind, count=1 if kind == "bunker" else 3)]), x, y, (*threat, up))
    trench, bunker = RULE["trench"], RULE["bunker"]
    assert kept("trench", 500, 500, (700, 500)) == kept("trench", 500, 500, (300, 480)) == trench["cover"]
    assert kept("trench", 500, 500, (505, 700)) == trench["along"]
    assert kept("trench", 500, 500, (506, 500), 2.5) == trench["above"]
    assert kept("bunker", 501, 500, (700, 520)) == bunker["cover"]
    assert kept("bunker", 501, 500, (300, 510)) == bunker["back"]
    assert kept("bunker", 501, 500, (500, 700)) == 1.0
    assert kept("wall", 499, 500, (700, 500)) == RULE["wall"]["cover"] and kept("wall", 501, 500, (700, 500)) == 0.0
    assert kept("wire", 499, 500, (700, 500)) == 0.0


def test_a_squad_in_a_work_outlasts_one_in_the_open():
    left = {}
    for kind in ("open", "trench", "bunker"):
        left[kind] = 0
        for seed in range(4):
            made = [] if kind == "open" else [work(kind, count=1 if kind == "bunker" else 3)]
            cat = copy.deepcopy(CATALOG)
            cat["end"].update(round_s=60, quiet_s=1e9, rounds=1000)
            world = world_of(made, [(MEN, 498, 500, 0.0)], [(MEN, 600, 500, 3.14), (MEN, 600, 530, 3.14), (MEN, 600, 470, 3.14)],
                             seed=seed, catalog=cat)
            order(world, "a1", "move" if made else "hold", face=[700.0, 500.0], **({"to": [500.0, 500.0]} if made else {}))
            run(world, 20)
            for uid in ("b1", "b2", "b3"):
                order(world, uid, "hold", face=[500.0, 500.0])
                know(world, "a", uid)
            know(world, "b", "a1")
            for _ in range(2):
                if world.outcome is None:
                    sim.play_round(world, {})
            left[kind] += len(world.squads["a1"].up()) if world.squads["a1"].status == FIGHTING else 0
    assert left["trench"] >= 20 and left["bunker"] >= 20 and left["open"] <= 12


# -- men -------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind, count", [("trench", 3), ("bunker", 1), ("wall", 3)])
def test_a_squad_sent_to_a_work_takes_it_up(kind, count):
    world = settled(kind, count)
    squad = world.squads["a1"]
    if kind == "wall":
        assert all(-2 < man.x - 500 < -0.4 and abs(man.y - 500) < 9.5 for man in squad.men)
        return
    assert all(works.inside(world, man.x, man.y).id == f"{kind}1" and man.pose == "stand" for man in squad.men)
    squad.pinned, squad.stress = True, 1.5
    run(world, 1)
    assert all(man.pose == "kneel" for man in squad.men)
    if kind == "bunker":                                            # the machine gun looks out of the slit
        assert 0 < sum(works.at_slit(world, man) for man in squad.men) < 8
        assert all(works.at_slit(world, man) for man in squad.men if man.gun != "rifle")


def test_a_bunker_is_entered_by_its_door():
    world = world_of([work("bunker")], [(MEN, 525, 500, 3.14)])
    order(world, "a1", "move", to=[500.0, 500.0], face=[700.0, 500.0])
    bunker, before, through = works.lie(world).works["bunker1"][0], {}, []

    def watch():
        for i, man in enumerate(world.squads["a1"].men):
            now = bunker.holds(man.x, man.y)
            if now and not before.get(i, False):
                through.append(bunker.local(man.x, man.y))
            before[i] = now
    run(world, 40, watch=watch)
    assert len(through) >= 8 and all(u < -1.5 and abs(v) < 1.3 for u, v in through)
    order(world, "a1", "move", to=[560.0, 500.0])                   # and left by it
    run(world, 30)
    assert not any(bunker.holds(man.x, man.y) for man in world.squads["a1"].men)


@pytest.mark.parametrize("weapon", ["rifles", "rockets"])
def test_everybody_gets_into_a_bunker_from_wherever_he_comes(weapon):
    for k in range(12):
        s, c = math.sin(k * math.pi / 6), math.cos(k * math.pi / 6)
        world = world_of([work("bunker")], [({**MEN, "weapon": weapon}, 500 + 45 * c, 500 + 45 * s, 0.0)])
        order(world, "a1", "move", to=[500.0, 500.0], face=[700.0, 500.0])
        run(world, 50)
        assert all(works.inside(world, man.x, man.y) for man in world.squads["a1"].men), k


def test_a_garrison_stays_when_an_enemy_comes_close():
    world = settled("bunker", b=[(MEN, 509, 500, 3.14)])
    know(world, "a", "b1")
    world.squads["b1"].order["fire"] = "hold"
    foot.wound(world, world.squads["a1"], 7, True, "b1")
    run(world, 8)
    assert world.squads["a1"].mind["post"]["work"] == "bunker1"
    assert all(works.inside(world, man.x, man.y) for man in world.squads["a1"].up())


def test_a_squad_on_hold_does_not_go_far_for_a_work():
    for far, taken in ((15, True), (50, False)):
        world = world_of([work("trench", count=3)], [(MEN, 500 - far, 500, 0.0)])
        order(world, "a1", "hold", face=[700.0, 500.0])
        run(world, 30)
        assert ("work" in world.squads["a1"].mind["post"]) is taken


def test_a_tank_fires_at_a_bunker_from_its_blind_side():
    world = settled("bunker", b=[({**TANK, "gun": "75s"}, 900, 100, 3.14)])
    know(world, "b", "a1")
    tank = world.machines["b1"]
    tank.pos[0], tank.pos[1] = 500.0, 600.0
    crew.new_order(tank, {"action": "attack", "target": "a1", "fire": "free", "speed": "full"})
    man = crew._Crew(world, tank, [], random.Random(1), [])
    world.tick += 60 * 20                                           # nobody has seen them for a while
    man.t = world.t
    aim = man.choose_men(None)
    assert aim is not None and aim["at"] == "a1" and aim["with"] == "he"


def test_one_squad_to_a_work():
    world = world_of([work("trench", count=3)], [(MEN, 485, 480, 0.0), (MEN, 485, 520, 0.0)])
    know(world, "a", "b1")
    for uid in ("a1", "a2"):
        order(world, uid, "cover", to=[495.0, 500.0], face=[700.0, 500.0])
    run(world, 40)
    assert [bool(world.squads[uid].mind.get("post", {}).get("work")) for uid in ("a1", "a2")].count(True) == 1


def test_a_squad_does_not_walk_into_a_work_it_knows_to_be_held():
    world = world_of([work("trench", count=3)], [(MEN, 470, 500, 0.0)], [(MEN, 500, 500, 3.14)])
    assert works.shelter(world, world.squads["a1"], 495.0, 500.0, 45.0, (700.0, 500.0, 1.5))["id"] == "trench1"
    know(world, "a", "b1")
    assert works.shelter(world, world.squads["a1"], 495.0, 500.0, 45.0, (700.0, 500.0, 1.5)) is None


def test_a_bunker_that_looks_the_other_way_is_of_no_use():
    world = world_of([work("bunker", heading=math.pi)], [(MEN, 470, 500, 0.0)])
    assert works.shelter(world, world.squads["a1"], 495.0, 500.0, 45.0, (700.0, 500.0, 1.5)) is None
    assert works.shelter(world, world.squads["a1"], 495.0, 500.0, 45.0, (300.0, 500.0, 1.5)) is not None


def test_an_attack_goes_round_to_the_open_side():
    """Where to shoot from at men in a bunker: not from where its slit looks."""
    world = world_of([work("bunker")], [(MEN, 640, 500, 3.14)], [(MEN, 501, 500, 0.0)])
    for man in world.squads["b1"].men:
        man.x, man.y = 501.0, 500.0
    know(world, "a", "b1")
    order(world, "a1", "attack", target="b1")
    leader = foot._Leader(world, world.squads["a1"], random.Random(1), [])
    x, y = leader.firing_spot("b1", [])
    assert works._faces(RULE["bunker"], x - 500, y - 500) != "slit"


def test_wire_slows_men_down():
    took = {}
    for made in ((), (work("wire", x=530.0, count=9),)):
        world = world_of(made, [(MEN, 500, 500, 0.0)])
        man = world.squads["a1"].men[0]
        man.mind["to"], world.squads["a1"].mind["post"] = [560.0, man.y], {"x": 560.0, "y": 500.0, "to": [900.0, 500.0, 1.0], "hide": False, "t": 1e9}
        leader = foot._Leader(world, world.squads["a1"], random.Random(1), [])
        leader.solid, leader.moving, leader.others = leader.look_round()
        man.x = 530.0
        leader.run(man, 560.0, man.y, 4.0)
        took[bool(made)] = math.hypot(man.vx, man.vy)
    assert took[True] == pytest.approx(took[False] * RULE["wire"]["men"])


# -- shells -------------------------------------------------------------------------------------

def test_a_wall_stops_what_bursts_and_no_solid_shot():
    world = world_of([work("wall")])
    start, end = [550.0, 500.0, 0.6], [450.0, 500.0, 0.6]
    assert physics.first_hit(world, start, end)[1:4] == ("work", "wall1", "0")
    assert physics.first_hit(world, start, end, solid=True) is None
    assert physics.first_hit(world, [501.5, 500.0, 0.6], end, leaves=True) is None       # a gun behind it fires over it
    for kind, met in (("bunker", True), ("teeth", True), ("hedgehogs", False), ("wire", False)):
        world = world_of([work(kind)])
        assert (physics.first_hit(world, start, end, solid=True) is not None) is met


def test_a_bunker_cracks_and_falls_in():
    world = settled("bunker")
    whole = world.works["bunker1"][0]
    assert strike(world, "bunker1", calibre="37")[1] == [] and world.works["bunker1"][0] == whole        # safe from small ones
    states, shots = [], 0
    while not world.works["bunker1"][0] == 0:
        _, events = strike(world, "bunker1")
        shots += 1
        states += [(e["state"], e["how"]) for e in events if e["type"] == "work"]
        last = events
    assert states == [("cracked", "shell"), ("broken", "shell")] and 4 <= shots <= 15
    squad = world.squads["a1"]
    assert any(e["type"] == "man" for e in last) and works.inside(world, 500, 500) is None
    assert not any(works.lie(world).works["bunker1"][0].holds(man.x, man.y) for man in squad.up())
    assert works.shelter(world, squad, 500.0, 500.0, 45.0, (700.0, 500.0, 1.5)) is None


def test_big_solid_shot_wears_a_bunker_down_and_small_does_not():
    world = world_of([work("bunker")])
    whole = world.works["bunker1"][0]
    strike(world, "bunker1", ammo="ap", calibre="37")
    assert world.works["bunker1"][0] == whole
    strike(world, "bunker1", ammo="ap", calibre="88")
    assert whole - 15 < world.works["bunker1"][0] < whole


def test_a_shell_through_the_slit_bursts_among_them():
    class Always(random.Random):
        def random(self):
            return 0.0
    world = settled("bunker")
    wall, _ = strike(settled("bunker"), "bunker1", pos=[502.5, 502.0, 0.4], rng=Always())
    slit, events = strike(world, "bunker1", pos=[502.5, 500.2, 1.3], rng=Always())
    assert wall.into is None and slit.into == ["bunker1", 0]
    assert [e for e in events if e["type"] == "man"]


def test_a_burst_inside_does_not_reach_through_concrete():
    class Always(random.Random):
        def random(self):
            return 0.0
    world = world_of([work("bunker")], [(MEN, 494, 500, 0.0)])
    impact, events = strike(world, "bunker1", pos=[502.5, 500.2, 1.3], rng=Always())
    assert impact.into is not None and not any(e["type"] == "man" for e in events)


def test_only_what_lands_in_a_trench_hurts_much():
    down = {}
    for x in (500.0, 502.0):
        down[x] = 0
        for seed in range(20):
            world = settled("trench", 3)
            impact = Impact(shell(), [x, 500.0, 0.0], [-400.0, 0.0, -20.0], "ground")
            rng = random.Random(seed)
            works.enters(world, impact, rng)
            assert (impact.into is not None) is (x == 500.0)
            down[x] += sum(e["type"] == "man" for e in smallarms.blast(world, impact, rng))
    assert down[500.0] >= 6 and down[500.0] > 3 * down[502.0]


def test_high_explosive_breaks_sandbags_and_blows_hedgehogs_aside():
    world = world_of([work("wall", count=3), work("hedgehogs", y=560.0), work("teeth", y=600.0)])
    events = []
    for _ in range(3):
        events += strike(world, "wall1", 1)[1]
    assert world.works["wall1"][1] == 0 and [e["part"] for e in events if e["type"] == "work"][0] == 1
    for _ in range(12):
        impact = Impact(shell(), [501.0, 560.0, 0.0], [-400.0, 0.0, -20.0], "ground")
        works.struck(world, impact, random.Random(3))
        works.struck(world, Impact(shell(), [501.0, 600.0, 0.0], [-400.0, 0.0, -20.0], "ground"), random.Random(3))
    assert world.works["hedgehogs1"] == [0.0] and world.works["teeth1"] == [1.0]


def test_a_gunner_aims_at_the_slit():
    world = world_of([work("bunker")])
    at = works.mark(world, [499.0, 501.0, 0.0], [700.0, 500.0, 1.5])
    assert at[0] == pytest.approx(502.5) and at[2] == pytest.approx(1.3)
    assert works.mark(world, [499.0, 501.0, 0.0], [500.0, 700.0, 1.5])[:2] == [500.0, 500.0]
    assert works.mark(world, [470.0, 501.0, 0.0], [700.0, 500.0, 1.5]) == [470.0, 501.0, 0.0]


# -- machines --------------------------------------------------------------------------------------

def drive(design, made, seconds=14):
    """A machine drives from the west straight over a place; where it gets to, and what it breaks."""
    cat = copy.deepcopy(CATALOG)
    cat["end"].update(round_s=seconds, quiet_s=1e9, rounds=1000)
    world = world_of([made], [(design, 480, 500, 0.0)], [FAR_TANK], catalog=cat)
    m, events = world.machines["a1"], []
    for _ in range(seconds * 60):
        m.drive, m.steer, m.brake = 0.5, 0.0, 0.0
        physics.step(world)
        if world.tick % 6 == 0:
            events += works.crush(world)
        world.tick += 1
    return m.pos[0], events, world


def test_tracks_flatten_sandbags_and_wire_and_wheels_do_not():
    for kind in ("wall", "wire"):
        x, events, world = drive(TANK, work(kind))
        assert x > 510 and [(e["state"], e["how"], e["by"]) for e in events] == [("broken", "tracks", "a1")]
        assert world.works[f"{kind}1"] == [0.0]
    x, events, _ = drive(CAR, work("wall"))
    assert x < 500 and events == []


@pytest.mark.parametrize("kind", ["bunker", "teeth", "hedgehogs"])
def test_what_stops_every_machine(kind):
    for design in (TANK, CAR):
        x, _, world = drive(design, work(kind))
        assert x < 500, (kind, design["name"])
    world.works[f"{kind}1"] = [0.0]
    assert bool(works.solids(world, 498.0, 500.0, False)) is (kind != "hedgehogs")


def test_tracks_get_across_a_trench():
    over, _, _ = drive(TANK, work("trench"))
    assert over > 505
    world = world_of([work("trench")])
    assert works.trench_ahead(world, 492.0, 500.0, 0.0) and not works.trench_ahead(world, 492.0, 500.0, math.pi)


def test_routes_go_round_what_stops_them():
    row = work("teeth", count=20)
    world = world_of([row, work("bunker", y=560.0)])
    for wheels in (False, True):
        points = [(420.0, 500.0)] + [tuple(p[:2]) for p in route.find(world, (420.0, 500.0), (580.0, 500.0), wheels=wheels)]
        made = [p for parts_ in works.lie(world).works.values() for p in parts_]
        assert not any(p.crossed(*a, *b) for a, b in zip(points, points[1:]) for p in made)


# -- whole battles ------------------------------------------------------------------------------------

def test_a_battle_with_works_taken_up_again_goes_on_the_same(tmp_path):
    class Stop(Exception):
        pass

    def stop(data):
        if data["round"] == 3:
            raise Stop
    specs = {"a": {"kind": "scripted", "strategy": "combined"}, "b": {"kind": "scripted", "strategy": "steady"}}
    runner.run_battle(tmp_path, "whole", 2, specs, rounds=5)
    with pytest.raises(Stop):
        runner.run_battle(tmp_path, "cut", 2, specs, stop, rounds=5)
    runner.play_battle(tmp_path / "cut", runner.make_commanders(specs))
    for path in sorted((tmp_path / "whole" / "rounds").iterdir()):
        assert path.read_bytes() == (tmp_path / "cut" / "rounds" / path.name).read_bytes()
    state = read_json(runner.round_path(tmp_path / "whole", 5))["state"]
    assert set(state["works"]) == {made["id"] for made in read_json(tmp_path / "whole" / "arena.json")["works"]}


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_the_viewer_knows_what_has_become_of_works(tmp_path):
    shutil.copytree(ROOT / "viewer", tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    arena = digging.dig(generate_arena(2), CATALOG).to_dict()
    (tmp_path / "arena.json").write_text(json.dumps(arena), encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_works_check.mjs"), str(tmp_path / "viewer"), str(tmp_path / "arena.json")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


# -- a squad sent to a work by name --------------------------------------------------------------

@pytest.mark.parametrize("weapon", ["rifles", "rockets"])
@pytest.mark.parametrize("kind, count", [("trench", 3), ("bunker", 1), ("wall", 3)])
def test_a_squad_goes_into_the_work_it_is_sent_to_with_another_close_by(weapon, kind, count):
    """It used to go 27 m aside if one of its side was within 25 m, and one with rockets then stood in the open."""
    men = {**MEN, "name": "Sent", "weapon": weapon}
    world = world_of([work(kind, count=count)], [(men, 470, 500, 0.0), (MEN, 494, 517, 0.0)])
    order(world, "a1", "move", to=[500.0, 500.0], face=[700.0, 500.0])
    order(world, "a2", "hold", fire="hold", face=[700.0, 500.0])
    world.squads["a2"].mind.update(done=True, post={"x": 494.0, "y": 517.0, "to": [700.0, 500.0, 1.5], "hide": False, "t": 1e9})
    run(world, 40)
    assert world.squads["a1"].mind["post"].get("work") == f"{kind}1"


@pytest.mark.parametrize("kind, count, threat, stays", [
    ("trench", 3, (520.0, 700.0), True), ("bunker", 1, (500.0, 700.0), True), ("bunker", 1, (300.0, 500.0), False),
    ("wall", 3, (500.0, 700.0), False)])
def test_a_squad_on_hold_stays_in_a_work_that_protects_it_by_half(kind, count, threat, stays):
    """An enemy off the end of the trench made it climb out and lie down in the open beside it."""
    world = settled(kind, count, b=[(MEN, *threat, 0.0)])
    know(world, "a", "b1")
    order(world, "b1", "hold", fire="hold")
    order(world, "a1", "hold")
    run(world, 30)
    assert (world.squads["a1"].mind["post"].get("work") == f"{kind}1") is stays


@pytest.mark.parametrize("kind, count, threat", [("trench", 3, (520.0, 700.0)), ("bunker", 1, (500.0, 700.0))])
def test_a_squad_goes_into_the_work_it_is_sent_to_with_the_enemy_off_its_end(kind, count, threat):
    """It lay down in the open beside it."""
    world = world_of([work(kind, count=count)], [(MEN, 470, 500, 0.0)], [(MEN, *threat, 0.0)])
    know(world, "a", "b1")
    order(world, "b1", "hold", fire="hold")
    order(world, "a1", "move", to=[500.0, 500.0])
    run(world, 40)
    assert world.squads["a1"].mind["post"].get("work") == f"{kind}1"


@pytest.mark.parametrize("kind, count", [("trench", 3), ("bunker", 1)])
def test_a_squad_takes_up_the_work_it_was_sent_to_once_it_can(kind, count):
    """Whoever found it taken, or the enemy where it was no use, stood beside it for good, the same order given again or not."""
    world = world_of([work(kind, count=count)], [(MEN, 485, 500, 0.0), (MEN, 440, 500, 0.0)])
    for uid in ("a1", "a2"):
        order(world, uid, "move", to=[500.0, 500.0], face=[700.0, 500.0])
    run(world, 50)
    first, second = world.squads["a1"], world.squads["a2"]
    assert first.mind["post"].get("work") == f"{kind}1" and "work" not in second.mind["post"]
    order(world, "a1", "move", to=[500.0, 300.0])
    run(world, 40)
    assert second.mind["post"].get("work") == f"{kind}1"
    if kind == "bunker":
        assert all(works.inside(world, man.x, man.y) for man in second.men)


def test_a_squad_under_fire_does_not_leave_its_bunker_for_the_hunt_only_to_run_back():
    """It walked out of the door, fell back at the next shot and went in again."""
    left = {}
    for stress in (0.0, 0.4):
        world = settled("bunker", b=[(MEN, 800, 640, 3.14)])
        squad = world.squads["a1"]
        know(world, "a", "b1")
        order(world, "b1", "hold", fire="hold")
        order(world, "a1", "attack", target="b1")
        out = []

        def fire():
            squad.stress, squad.hit_at, squad.hit_from = max(squad.stress, stress), world.t if stress else squad.hit_at, [1.0, 0.0, 0.0]
            out.append("work" not in squad.mind.get("post", {}))
        fire()
        run(world, 15, watch=fire)
        left[stress] = any(out)
    assert left == {0.0: True, 0.4: False}


@pytest.mark.parametrize("kind, count, threat", [("trench", 3, (520.0, 700.0)), ("bunker", 1, (500.0, 700.0))])
def test_a_squad_told_to_take_cover_stays_in_its_work(kind, count, threat):
    """It set out for the very work it was in, and by the time it was there lay down beside it."""
    world = settled(kind, count, b=[(MEN, *threat, 0.0)])
    know(world, "a", "b1")
    order(world, "b1", "hold", fire="hold")
    order(world, "a1", "cover")
    run(world, 20)
    assert world.squads["a1"].mind["post"].get("work") == f"{kind}1"


def test_a_burst_on_a_bunker_does_not_reach_whoever_is_behind_it():
    """Where a shell met the wall was as often as not taken for inside, and from there its splinters flew out of the door."""
    hurt = 0
    for k in range(40):
        heading = random.Random(k).uniform(-3, 3)
        world = world_of([work("bunker", heading=heading)], [(MEN, 300, 300, 0.0)])
        made, squad = works.lie(world).works["bunker1"][0], world.squads["a1"]
        for i, man in enumerate(squad.men):
            man.x, man.y = made.at(-made.deep - 1.5, 0.4 * i - 1.4)
        start, end = [*made.at(40, 1.9), 0.9], [*made.at(-40, 1.9), 0.9]
        t, what, wid, box, face = physics.first_hit(world, start, end)
        at = [start[i] + (end[i] - start[i]) * t for i in range(3)]
        assert (what, wid, face) == ("work", "bunker1", "front")
        hurt += sum(e["type"] == "man" for e in strike(world, wid, pos=at, rng=random.Random(k))[1])
    assert hurt == 0


@pytest.mark.parametrize("gone", [1, 3])
def test_men_do_not_go_on_kneeling_behind_sandbags_that_are_gone(gone):
    """They stayed where the wall had been, as if it were still there."""
    world = settled("wall", 3)
    squad, made = world.squads["a1"], works.lie(world).works["wall1"]
    for part in (made[1:2] if gone == 1 else made):
        works._harm(world, part, 99.0, "b1", "tracks")
    run(world, 15)
    if gone == 3:
        assert "work" not in squad.mind["post"]
    else:
        assert squad.mind["post"]["work"] == "wall1"
        assert all(works.cover(world, man.x, man.y, (700.0, 500.0, 1.5)) > 0 for man in squad.men)


def test_a_burst_in_another_trench_frightens_men_in_theirs_no_more_than_one_beside_it():
    felt = {}
    for where in ("ground", "other", "theirs"):
        world = world_of([work("trench", count=3), {**work("trench", x=514.0), "id": "trench2"}], [(MEN, 485, 500, 0.0)])
        order(world, "a1", "move", to=[500.0, 500.0], face=[700.0, 500.0])
        run(world, 25)
        squad = world.squads["a1"]
        assert squad.mind["post"]["work"] == "trench1"
        impact = Impact(shell(), [500.0 if where == "theirs" else 514.0, 500.0, 0.0], [-400.0, 0.0, -20.0], "ground")
        impact.into = {"ground": None, "other": ["trench2", 0], "theirs": ["trench1", 1]}[where]

        class Never(random.Random):
            def random(self):
                return 1.0
        smallarms.blast(world, impact, Never())
        felt[where] = squad.stress
    assert felt["other"] == felt["ground"] < 0.5 * felt["theirs"]
