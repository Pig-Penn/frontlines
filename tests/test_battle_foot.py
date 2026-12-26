"""Infantry in battle mode (docs/battle-infantry-contracts.md section 12)."""

import copy
import hashlib
import importlib.util
import json
import math
import random
import shutil
from pathlib import Path

import pytest

from frontlines.battle import foot, route, runner, sight, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.model import ABANDONED, FIGHTING, SIDES, Arena, Force, World
from frontlines.battle.parts import load_catalog, make_spec, make_squad
from frontlines.model import rng_for
from frontlines.storage import read_json

ROOT = Path(__file__).resolve().parents[1]
CATALOG = load_catalog()
RULE = CATALOG["squads"]
TANK = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium", "gun": "50",
        "armour": {"hull": {"front": 50, "side": 25, "rear": 15}, "turret": {"front": 50, "side": 25, "rear": 15}}}
GUN = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l", "armour": {}}
MEN = {"name": "Men", "hull": "squad", "weapon": "rifles"}
QUIET = {"action": "hold", "fire": "hold", "speed": "full"}


def _fixed():
    spec = importlib.util.spec_from_file_location("battle_fixed", ROOT / "tools" / "battle" / "fixed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FIXED = _fixed()


@pytest.mark.parametrize("battle", FIXED.battles()[5::27], ids=lambda b: b["name"])
def test_battles_are_as_they_were(battle, tmp_path):
    """Five of the 124 recorded battles, three with squads, one without and one with field works; all of them:
    python tools/battle/fixed.py. A change that is meant to alter them records them anew."""
    assert FIXED.play(battle, tmp_path) == json.loads(FIXED.RECORD.read_text(encoding="utf-8"))[battle["name"]]


def test_the_report_of_fixed_battles_puts_what_only_the_changed_hold_first():
    tags = {"x": ["hull light", "field land"], "y": ["hull light", "field land"], "z": ["field land", "hull heavy"]}
    lines = FIXED.shared(["x", "y"], tags)
    assert lines[0].split() == ["hull", "light", "in", "2", "of", "2", "changed,", "0", "of", "1", "unchanged"]
    assert lines[1].split()[:2] == ["field", "land"] and len(lines) == 2


def test_the_grids_outlive_a_round_and_nothing_else_does():
    world = World(1, load_catalog(), generate_arena(1), {}, {})
    held = route.grid(world), route.grid(world, True)
    world.physics.update({"lines": {}, 12345: "a body"})
    world.forget()
    assert list(world.physics) == ["grid", "grid of wheels"]
    assert (route.grid(world), route.grid(world, True)) == held


def field(woods=(), houses=(), hill=(512.0, 900.0)):
    return Arena(1, "Flat", 1024.0, 8.0, 129, [[0.0] * 129 for _ in range(129)],
                 [{"id": f"w{i}", "name": f"Wood {i}", "x": x, "y": y, "r": r} for i, (x, y, r) in enumerate(woods)], [],
                 [{"id": "h", "name": "H", "x": x, "y": y, "w": 14.0, "d": 10.0, "h": 6.0, "heading": 0.3}
                  for x, y in houses], {"id": "hill", "name": "Hill", "x": hill[0], "y": hill[1], "r": 60.0},
                 {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [])


def make_world(a=(), b=(), arena=None, seed=1, catalog=CATALOG):
    """Units given as (design, x, y, heading). Machines hold their fire."""
    forces = {}
    for side, group in (("a", a), ("b", b)):
        force = forces[side] = Force(side, {}, [], [])
        for i, (design, x, y, heading) in enumerate(group):
            on_foot = design["hull"] == "squad"
            spec, bad = (make_squad if on_foot else make_spec)(catalog, design)
            assert spec, bad
            (force.squad_specs if on_foot else force.specs)[spec.name] = spec
            (force.squads if on_foot else force.machines).append(
                {"id": f"{side}{i + 1}", "design": spec.name, "x": float(x), "y": float(y), "heading": heading})
    world = sim.new_world(catalog, arena or field(), forces, seed)
    for m in world.machines.values():
        m.order = dict(QUIET)
    return world


def order(world, uid, action, **more):
    foot.new_order(world.squads[uid], {"action": action, "fire": "free", "speed": "full", **more})


def run(world, seconds, until=None, watch=None):
    """Only sight and men: the machines stand still."""
    rng, events = rng_for(world.seed, 1, "battle:foot"), []
    for _ in range(int(seconds * 10)):
        if world.tick % 12 == 0:
            events += sight.update(world)
        events += foot.think(world, rng)
        world.tick += 6
        if watch is not None:
            watch()
        if until is not None and until(events):
            break
    return events


def know(world, side, uid):
    """The side remembers where an enemy is."""
    m = world.unit(uid)
    pos = foot.middle(world, m) if uid in world.squads else list(m.pos)
    world.known[side][uid] = {"seen": False, "t": world.t, "pos": pos, "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}


def gaps(squad):
    men = squad.up()
    return [math.hypot(p.x - q.x, p.y - q.y) for i, p in enumerate(men) for q in men[:i]]


# -- moving ------------------------------------------------------------------------

def test_a_squad_arrives_and_lies_down_in_the_open():
    world = make_world([(MEN, 200, 500, 0.0)], [(TANK, 900, 100, 3.14)])
    squad = world.squads["a1"]
    assert len(squad.men) == 8 and min(gaps(squad)) > 2.5
    order(world, "a1", "move", to=[400.0, 500.0])
    events = run(world, 60, lambda events: any(e["type"] == "arrived" for e in events))
    assert events[-1]["type"] == "arrived" and 40 < world.t < 60   # about four metres a second
    run(world, 10)
    x, y = squad.at()
    assert math.hypot(x - 400, y - 500) < 20 and min(gaps(squad)) > 2.5
    assert all(man.pose == "lie" and foot.can_fire(man) for man in squad.men)
    ys = sorted(man.y for man in squad.men)
    assert ys[-1] - ys[0] > 6                                       # a group, not a file


def test_a_squad_near_a_wood_takes_cover_in_it_and_looks_out():
    world = make_world([(MEN, 200, 500, 0.0)], [(TANK, 900, 500, 3.14)], field(woods=[(250, 540, 40)]))
    know(world, "a", "b1")
    order(world, "a1", "move", to=[250.0, 480.0])
    run(world, 40)
    squad = world.squads["a1"]
    assert sum(world.arena.in_wood(man.x, man.y) for man in squad.men) >= 7
    assert sum(man.pose == "kneel" for man in squad.men) >= 6
    assert sum(sight.clear_line(world, [man.x, man.y, 1.0], [900.0, 500.0, 2.0]) for man in squad.men) >= 6
    assert min(gaps(squad)) > 2.5


def test_the_way_goes_through_woods_but_not_far_round():
    arena = field(woods=[(400, 560, 50), (520, 560, 50)])
    world = make_world([(MEN, 200, 500, 0.0)], arena=arena)
    way = route.find_on_foot(world, (260.0, 520.0), (660.0, 520.0), [])
    points, inside, length = [(260.0, 520.0), *way], 0, 0.0
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        length += math.hypot(bx - ax, by - ay)
        inside += sum(arena.in_wood(ax + (bx - ax) * k / 50, ay + (by - ay) * k / 50) for k in range(50)) \
            * math.hypot(bx - ax, by - ay) / 50
    assert inside > 150 and length < 1.2 * 400
    eye = (460.0, 300.0, 2.0, 350.0, 0.0, 0.0, -1.0)
    bare = route.find_on_foot(world, (260.0, 440.0), (660.0, 440.0), [eye])
    assert max(p[1] for p in bare) > 500                            # out of its sight if that is not far
    assert route.grid(world).open == 1.0 and route.find(world, (260.0, 440.0), (660.0, 440.0)) == [[660.0, 440.0]]


def busy_battle(seed, rounds=2):
    """Machines and squads of both sides under random orders; yields the world at every
    frame of men."""
    rng, arena = random.Random(seed), generate_arena(seed)
    spots = {"a": (60, 360), "b": (664, 964)}
    groups = {}
    for side in SIDES:
        low, high = spots[side]
        groups[side] = [(TANK, low + 60 * i, 512 + 50 * (i - 1), 0.0) for i in range(3)] \
            + [(MEN, rng.uniform(low, high), rng.uniform(200, 440) + 330 * i, 0.0) for i in range(2)]
    world = make_world(groups["a"], groups["b"], arena, seed)
    seen, real = [], foot.poses

    def poses(world):
        seen.append(world.t)
        look(world)
        return real(world)

    def look(world):
        for squad in world.squads.values():
            for man in squad.up():
                assert 5 < man.x < 1019 and 5 < man.y < 1019
                for box in foot._solid(world, man.x, man.y, 20.0) + [
                        foot._footprint(world, m) for m in world.machines.values()]:
                    assert not foot._inside(box, -0.05, man.x, man.y), (seed, world.t, squad.id)
            close.extend(gap for gap in gaps(squad) if gap < 1.0)
            total.extend(gaps(squad))

    close, total = [], []
    foot.poses = poses
    try:
        for _ in range(rounds):
            orders = {"a": {}, "b": {}}
            for unit in [*world.machines.values(), *world.squads.values()]:
                if unit.status == FIGHTING:
                    action = rng.choice(["move", "attack", "hold", "cover", "retreat", "scout"])
                    given = {"action": action, "fire": "free", "speed": rng.choice(["full", "careful"])}
                    if action in ("move", "attack", "scout"):
                        given["to"] = [rng.uniform(100, 924), rng.uniform(100, 924)]
                    orders[unit.side][unit.id] = given
            sim.play_round(world, orders)
            if world.outcome is not None:
                break
    finally:
        foot.poses = real
    assert len(seen) > 100 and len(close) < 0.002 * len(total)


@pytest.mark.parametrize("seed", range(11, 21))
def test_men_keep_apart_and_out_of_houses_and_machines(seed):
    busy_battle(seed)


# -- attacking -----------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(1, 9))
def test_a_gun_is_attacked_from_beside_its_arc_and_shield(seed):
    rng, arena = random.Random(seed), generate_arena(seed)
    world = make_world([(MEN, 420, rng.uniform(300, 720), 0.0)], [(GUN, rng.uniform(740, 800), rng.uniform(420, 600), 3.14159)],
                       arena, seed)
    know(world, "a", "b1")
    order(world, "a1", "attack", target="b1")
    run(world, 150)
    squad, gun = world.squads["a1"], world.machines["b1"]
    x, y = squad.at()
    far, off = math.hypot(x - gun.pos[0], y - gun.pos[1]), abs(math.atan2(y - gun.pos[1], gun.pos[0] - x))
    assert (25 if arena.in_wood(*gun.pos[:2]) else 45) < far < 165 and off > CATALOG["turrets"]["shield"]["arc"] + 0.3
    crew = foot._Leader(world, squad, None, []).aim_at("b1")
    free = [man for man in squad.up() if foot.can_fire(man) and sight.clear_line(
        world, [man.x, man.y, arena.height(man.x, man.y) + 0.8], crew, ("b1",))]
    assert len(free) >= 5


def test_part_of_an_attacking_squad_shoots_while_the_rest_runs():
    world = make_world([(MEN, 400, 500, 0.0)], [(GUN, 800, 500, 3.14159)])
    know(world, "a", "b1")
    order(world, "a1", "attack", target="b1")
    run(world, 5)
    squad, halted = world.squads["a1"], []
    squad.mind["aim"] = {"at": "b1"}
    start = foot.points(world, squad)
    run(world, 24, watch=lambda: halted.append([foot.can_fire(man) for man in squad.men]))
    late = halted[20:]
    assert sum(1 <= sum(row) <= 4 for row in late) > 0.9 * len(late)        # not while they change
    assert all(any(row[i] for row in late) and not all(row[i] for row in late) for i in range(8))
    assert foot.points(world, squad)[0][0] > start[0][0] + 40


# -- nerves --------------------------------------------------------------------------

@pytest.mark.parametrize("much", [1.0, 5.0])
def test_pinned_men_lie_and_recover(much):
    world, lying = make_world([(MEN, 200, 500, 0.0)], [(TANK, 900, 500, 3.14)]), []
    squad = world.squads["a1"]
    order(world, "a1", "move", to=[500.0, 500.0])
    run(world, 10)
    foot.strain(world, squad, much, (1.0, 0.0, 0.0), "b1")
    assert squad.stress <= RULE["nerves"]["most"] and squad.hit_by == "b1"
    x, start = squad.at()[0], world.t
    events = run(world, 30, lambda events: any(e["type"] == "pinned" and e["state"] == "off" for e in events),
                 watch=lambda: squad.pinned and world.t > start + 0.5 and lying.append(all(m.pose == "lie" for m in squad.men)))
    assert [e["state"] for e in events if e["type"] == "pinned"] == ["on", "off"]
    assert 10 <= world.t - start <= 20 and all(lying) and lying
    assert abs(squad.at()[0] - x) < 8
    run(world, 120)                                                 # it falls back first: it sees nobody
    assert math.hypot(squad.at()[0] - 500, squad.at()[1] - 500) < 25     # and on it goes


def test_pinned_men_crawl_to_cover_near_by():
    world = make_world([(MEN, 500, 500, 0.0)], [(TANK, 900, 500, 3.14)], field(houses=[(512, 500)]))
    squad = world.squads["a1"]
    for i, man in enumerate(squad.men):                             # beside the house, not behind it
        man.x, man.y = 498.0 + i % 2, 505.0 + 1.5 * i
    threat, before = [900.0, 500.0, 2.0], [(man.x, man.y) for man in squad.men]
    bare = [foot.cover(world, x, y, threat) for x, y in before]
    foot.strain(world, squad, 1.5, (1.0, 0.0, 0.0), "b1")
    run(world, 12)
    now = [foot.cover(world, man.x, man.y, threat) for man in squad.men]
    assert squad.pinned and sum(now) > sum(bare) and all(n >= b - 0.01 for n, b in zip(now, bare))
    assert all(math.hypot(man.x - x, man.y - y) < 8 for man, (x, y) in zip(squad.men, before))


def test_men_whom_the_fire_keeps_down_crawl_out_of_it():
    arena = field()
    for row in arena.heights[65:75]:                                # a bank 496 m from the edge, that begins 20 m beside them
        row[62] = 6.0
    world = make_world([(MEN, 508, 500, math.pi)], [(TANK, 200, 500, 0.0)], arena)
    squad, from_ = world.squads["a1"], [-1.0, 0.0, 0.0]
    leader = foot._Leader(world, squad, None, [])
    assert not leader.hidden(*squad.at(), [leader.towards(from_)])
    for _ in range(90):
        foot.strain(world, squad, 1.5, from_, "b1")
        run(world, 1)
        assert squad.pinned and all(man.pose == "lie" for man in squad.men)
    leader = foot._Leader(world, squad, None, [])
    assert leader.hidden(*squad.at(), [leader.towards(from_)])


def test_a_squad_that_is_hit_and_sees_nobody_falls_back_out_of_sight():
    world = make_world([(MEN, 300, 500, 0.0)], [(TANK, 900, 500, 3.14)], field(houses=[(240, 505)], woods=[(330, 420, 40)]))
    squad = world.squads["a1"]
    run(world, 12)
    foot.strain(world, squad, 0.5, (1.0, 0.0, 0.0), None)
    events = run(world, 30)
    assert [e["type"] for e in events if e.get("unit") == "a1"] == ["falls_back"]
    leader = foot._Leader(world, squad, None, [])
    assert leader.hidden(*squad.at(), [leader.towards([1.0, 0.0, 0.0])])
    assert squad.order["action"] == "hold"


def test_cover_is_out_of_the_enemys_sight():
    world = make_world([(MEN, 400, 500, 0.0)], [(TANK, 700, 500, 3.14)], field(woods=[(440, 600, 45)]))
    know(world, "a", "b1")
    order(world, "a1", "cover")
    run(world, 60)
    seen = foot.eye(world, world.squads["a1"])
    assert not sight.clear_line(world, [700.0, 500.0, 2.0], seen) or world.arena.in_wood(seen[0], seen[1])


def test_a_squad_gives_up():
    world = make_world([(MEN, 200, 500, 0.0)], [(TANK, 900, 500, 3.14)])
    squad = world.squads["a1"]
    for i in range(4):
        assert foot.wound(world, squad, i, True, "b1")[0] == {
            "type": "man", "t": 0.0, "unit": "a1", "man": i + 1, "state": "down", "by": "b1",
            "pos": [round(squad.men[i].x, 2), round(squad.men[i].y, 2), 0.0]}
        assert foot.settle(world, squad, "b1") == []
    foot.strain(world, squad, 2.0, None, "b1")                      # half of them down, and now pinned
    events = run(world, 1)
    assert [(e["type"], e.get("status"), e.get("by")) for e in events if e.get("unit") == "a1"] == [
        ("pinned", None, None), ("status", ABANDONED, "b1")]
    assert sim.strength(world, "a") == 0 and world.squads_of("a") == []

    world = make_world([(MEN, 200, 500, 0.0)])
    squad = world.squads["a1"]
    assert foot.wound(world, squad, 5, False, None)[0]["state"] == "hurt"
    assert foot.wound(world, squad, 5, False, None)[0]["state"] == "down"
    assert foot.wound(world, squad, 5, True, None) == []
    for i in (0, 1, 2, 3):
        foot.wound(world, squad, i, True, None)
    assert foot.settle(world, squad, None) == []
    foot.wound(world, squad, 4, True, None)
    assert foot.settle(world, squad, None)[0]["reason"] == "too many losses"


def test_men_get_out_of_the_way_of_a_machine_or_are_hurt():
    def drive(start, speed):
        world = make_world([(MEN, 300, 500, 0.0), (TANK, start, 500, 0.0)])
        tank, squad = world.machines["a2"], world.squads["a1"]
        run(world, 1)
        rng, events = rng_for(1, 1, "battle:foot"), []
        while tank.pos[0] < 340:
            tank.vel[0] = speed
            tank.pos[0] += speed / 10
            events += foot.think(world, rng)
            world.tick += 6
            for man in squad.up():
                assert not foot._inside(foot._footprint(world, tank), -0.05, man.x, man.y)
        return events
    assert not [e for e in drive(200, 8.0) if e["type"] == "man"]
    assert [e["by"] for e in drive(288, 20.0) if e["type"] == "man"][:1] == ["a2"]


# -- seeing ----------------------------------------------------------------------------

def settled(far, foe=MEN, watcher=TANK, woods=(), pose="lie"):
    world = make_world([(watcher, 200, 500, 0.0)], [(foe, 200 + far, 500, 3.14)], field(woods=woods))
    for squad in world.squads.values():
        for man in squad.men:
            man.pose = pose
    return world


def sees(world):
    world.known = {"a": {}, "b": {}}
    world.tick = 0
    return sight.update(world)


def test_how_far_a_squad_shows():
    keen = CATALOG["sight"]["buttoned"]
    entry = settled(120 * keen)
    events = sees(entry)
    assert [(e["type"], e["unit"]) for e in events if e["side"] == "a"] == [("spotted", "b1")]
    known = entry.known["a"]["b1"]
    assert known["men"] == 8 and known["by"] == ["a1"] and "squad" not in events[0]
    assert "b1" not in _known(settled(131 * keen))
    assert "b1" in _known(settled(170 * keen, pose="run")) and "b1" not in _known(settled(181 * keen, pose="run"))
    wood = [(300, 500, 60)]
    near, far = settled(48 * keen, woods=wood), settled(55 * keen, woods=wood)
    near.arena.woods[0]["x"] = far.arena.woods[0]["x"] = 200 + 48 * keen + 45
    assert "b1" in _known(near) and "b1" not in _known(far)
    shot = settled(190 * keen)
    shot.squads["b1"].fired_at = 0.0
    assert "b1" in _known(shot)


def _known(world):
    sees(world)
    return world.known["a"]


def test_a_squad_watches_a_gun_in_a_wood_that_does_not_see_it():
    woods = [(350, 500, 20), (200, 500, 20)]
    world = settled(145, foe=GUN, watcher=MEN, woods=woods)
    for man in world.squads["a1"].men:
        man.pose = "kneel"
    events = sees(world)
    assert [(e["unit"], e.get("squad")) for e in events] == [("b1", "a1")] and world.known["b"] == {}
    assert foot.sees(world, world.squads["a1"], "b1") and foot.soft(world, "b1")
    assert "b1" not in _known(settled(155, foe=GUN, watcher=MEN, woods=[(360, 500, 20)]))


def test_what_a_side_is_told_of_squads():
    world = settled(100)
    world.squads["b1"].hit_by = world.machines["a1"].hit_by = None
    sees(world)
    view = sim.view_of(world, "a")
    assert view.known["b1"]["hull"] == "squad" and view.squads == [] and view.squad_specs == {}
    world.known["a"], world.machines["a1"].hit_by = {}, "b1"
    assert sim.view_of(world, "a").machines[0].hit_by is None
    own = sim.view_of(world, "b")
    assert [s.id for s in own.squads] == ["b1"] and list(own.squad_specs) == ["Men"]
    events = [{"type": "man", "t": 1.0, "unit": "b1", "man": 1, "state": "down", "by": "a1", "pos": [0, 0, 0]},
              {"type": "pinned", "t": 1.0, "unit": "b1", "state": "on", "pos": [0, 0, 0]},
              {"type": "hill", "t": 1.0, "side": "a", "clock": 4.0, "stopped": "b1"}]
    assert [e["type"] for e in sim.known_events(events, "a", {})] == ["hill"]
    assert sim.known_events(events, "a", {})[0]["stopped"] is None
    assert [e.get("by") for e in sim.known_events(events, "b", {})] == [None, None, None]
    assert sim.known_events(events, "b", {"a1": {}})[0]["by"] == "a1"


# -- the hill, the end ------------------------------------------------------------------

def test_a_squad_on_the_hill_stops_the_clock_and_never_runs_one():
    world = make_world([(TANK, 512, 900, 0.0)], [(MEN, 530, 900, 3.14), (TANK, 900, 100, 3.14)])
    squad = world.squads["b1"]

    def second():
        world.tick += 60
        return sim._hill(world)
    squad.pinned = True
    assert second() == [{"type": "hill", "t": 1.0, "side": "a", "clock": 0.0}]
    for _ in range(5):
        assert second() == []
    assert world.hill == {"side": "a", "clock": 5.0}
    squad.pinned = False
    assert second() == [{"type": "hill", "t": 7.0, "side": "a", "clock": 6.0, "stopped": "b1"}]
    for _ in range(70):
        assert second() == [] and sim._outcome(world, 1) is None
    assert world.hill == {"side": "a", "clock": 6.0, "stopped": "b1"}
    other = copy.deepcopy(squad)                                    # another comes: the first keeps the name
    other.id = "b0"
    world.squads = {"b0": other, **world.squads}
    assert second() == [] and world.hill["stopped"] == "b1"
    del world.squads["b0"]
    squad.pinned = True
    assert second() == [{"type": "hill", "t": 79.0, "side": "a", "clock": 6.0}]
    second()
    assert world.hill == {"side": "a", "clock": 7.0}
    world.machines["a1"].pos[0] = 100.0
    squad.pinned = False
    assert second()[0]["side"] is None and second() == []


def test_a_battle_in_which_nothing_drives_any_more_ends_after_a_while():
    """12.7, ``stranded``: whatever men and standing tanks still do."""
    spell = CATALOG["end"]["stranded_s"]
    world = make_world([(TANK, 100, 200, 0.0), (MEN, 200, 500, 0.0)], [(TANK, 900, 800, 3.14), (MEN, 800, 500, 3.14)],
                       catalog=copy.deepcopy(CATALOG))
    a1, b1 = world.machines["a1"], world.machines["b1"]

    def seconds(n):
        for _ in range(n):
            world.tick += 60
            b1.fired_at = world.t                                   # a gun that fires does not hold it off
            sim._strand(world)
            if sim._outcome(world, 1):
                return sim._outcome(world, 1)
        return None
    a1.parts["track_l"] = "out"
    assert seconds(200) is None and "stranded" not in world.to_dict()       # the other one drives
    b1.parts["engine"] = "out"
    assert seconds(spell) is None and world.to_dict()["stranded"] == 201.0
    again = copy.deepcopy(world)
    again.load_state(json.loads(json.dumps(world.to_dict())))
    assert again.stranded == 201.0
    end = seconds(1)
    assert (end["type"], end["winner"], end["t"]) == ("stranded", None, 201.0 + spell)
    world.squads["b2"].status = ABANDONED                           # what still fights decides, as at the end of time
    assert sim._outcome(world, 1)["winner"] == "a"
    world.hill = {"side": "b", "clock": CATALOG["end"]["hill_s"]}
    assert (sim._outcome(world, 1)["type"], sim._outcome(world, 1)["winner"]) == ("hill", "b")
    world.hill = {"side": None, "clock": 0.0}
    del world.catalog["end"]["stranded_s"]                          # a battle begun before the rule
    assert sim._outcome(world, 1) is None


def test_a_new_driver_starts_the_wait_anew():
    world = make_world([(TANK, 100, 200, 0.0), (MEN, 200, 500, 0.0)], [(GUN, 900, 800, 3.14)])
    crew = world.machines["a1"].crew
    crew["driver"] = "lost"
    world.tick = 60 * 10
    sim._strand(world)
    assert world.stranded == 10.0
    crew["driver"] = "ok"
    sim._strand(world)
    assert world.stranded is None


def test_a_battle_without_squads_is_never_stranded():
    world = make_world([(TANK, 100, 200, 0.0)], [(GUN, 900, 800, 3.14)])
    world.machines["a1"].parts["engine"] = "out"
    sim.play_round(world, {})
    assert world.stranded is None and "stranded" not in world.to_dict()


def test_squads_count_in_the_end_and_keep_a_battle_going():
    world = make_world([(GUN, 100, 500, 0.0), (MEN, 200, 500, 0.0)], [(GUN, 900, 500, 3.14)])
    cost = RULE["weapons"]["rifles"]["cost"]
    assert sim.strength(world, "a") == sim.strength(world, "b") + cost
    world.tick = 60 * 200
    assert sim._outcome(world, 1) is None                           # no stand-off while a squad can walk
    world.squads["a2"].status = ABANDONED
    assert sim._outcome(world, 1)["type"] == "stalemate"
    world.squads["a2"].status = FIGHTING
    world.machines["a1"].status = ABANDONED
    assert sim._outcome(world, 1) is None                           # it fights on alone
    world.machines["b1"].status = ABANDONED
    assert sim._outcome(world, 1)["winner"] == "a"


# -- whole battles -----------------------------------------------------------------------

class Infantry:
    """Two tanks and three squads under orders that change."""

    def __init__(self, spec, side, *_):
        self.side = side

    def build(self, catalog, arena, side):
        x = 330 if side == "a" else 694
        return {"designs": [TANK, MEN, GUN], "plan": "Go.", "force": [
            {"design": "Tank", "count": 2}, {"design": "Men", "at": [x, 420]}, {"design": "Men", "at": [x, 600]},
            {"design": "Gun"}, {"design": "Men"}]}

    def command(self, view):
        squads = [s.id for s in view.squads]
        foes = sorted(uid for uid, e in view.known.items() if e["status"] == FIGHTING)
        given = [{"units": squads[:1], "action": "attack", **({"target": foes[-1]} if foes else {"to": "hill"})},
                 {"units": squads[1:2], "action": ("move", "scout", "cover")[view.round % 3], "to": "hill"},
                 {"units": squads[2:], "action": "attack", "to": "hill"},
                 {"units": [m.id for m in view.machines[:2]], "action": "attack", "to": "hill"}]
        return {"orders": given if view.round % 2 == 0 else given[:2], "plan": "Go on."}


def files(run_dir):
    out = {}
    for path in sorted(Path(run_dir).rglob("*.json")):
        data = read_json(path)
        data.pop("created", None), data.pop("run_id", None)
        out[path.name] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return out


def test_a_battle_with_squads_is_the_same_twice_and_from_every_round(tmp_path):
    seed, specs = 6, {side: {"kind": "scripted", "strategy": "hunter"} for side in SIDES}
    men = {side: Infantry(None, side) for side in SIDES}
    first = runner.create_battle(tmp_path, "one", seed, specs, men, 5, 20)
    runner.play_battle(first, men)
    again = runner.create_battle(tmp_path, "two", seed, specs, men, 5, 20)
    runner.play_battle(again, men)
    whole = files(first)
    assert files(again) == whole
    rounds = sorted((first / "rounds").glob("round_*.json"))
    assert len(rounds) >= 3
    fired = [e for path in rounds for e in read_json(path)["events"] if e["type"] == "burst"]
    assert {e["with"] for e in fired} == {"rifles", "mg"}
    assert any("men" in m["mind"] for path in rounds[:-1] for m in read_json(path)["state"]["machines"])
    data = read_json(rounds[0])
    assert data["men"]["ids"][:2] == ["a3.1", "a3.2"] and data["men"]["dt"] == 0.2 and data["men"]["t0"] == 0.0
    assert len(data["men"]["poses"]) == 101 and len(data["men"]["poses"][0]) == 3 * len(data["men"]["ids"])
    assert read_json(rounds[1])["men"]["t0"] == 20.2 and len(read_json(rounds[1])["men"]["poses"]) == 100
    for number in range(1, len(rounds)):                            # taken up after each round
        part = tmp_path / f"from{number}"
        shutil.copytree(first, part)
        for path in rounds[number:]:
            (part / "rounds" / path.name).unlink()
        manifest = read_json(part / "run.json")
        manifest.update(status="running", latest_turn=number, outcome=None)
        (part / "run.json").write_text(json.dumps(manifest), encoding="utf-8")
        runner.play_battle(part, men)
        assert files(part) == whole, number


def test_nothing_of_infantry_shows_without_a_squad():
    world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 900, 500, 3.14)])
    result = sim.play_round(world, {})
    assert result.men is None and "squads" not in world.to_dict() and "stopped" not in world.hill
    assert not [key for key in world.physics if key in ("around", "watched", "grid of men")]
