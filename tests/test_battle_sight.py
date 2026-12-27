"""battle/sight.py: what can be seen from where, and what a side comes to know
(battle contracts section 7.3)."""

import copy
from dataclasses import replace

import pytest

from frontlines.battle import sight, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.model import ABANDONED, Arena, Force
from frontlines.battle.parts import load_catalog, make_spec
from frontlines.model import rng_for

CATALOG = load_catalog()
SIGHT = CATALOG["sight"]


def field(woods=(), houses=(), ridge=None):
    heights = [[0.0] * 129 for _ in range(129)]
    if ridge is not None:
        for row in heights:
            row[ridge // 8] = 8.0
    return Arena(1, "Flat", 1024.0, 8.0, 129, heights, list(woods), [], list(houses),
                 {"id": "hill", "name": "Hill", "x": 512.0, "y": 900.0, "r": 60.0},
                 {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [])


def make_world(far, arena=None, foe="medium"):
    """a1 at x = 200, looking at b1 this many metres away."""
    tank = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium",
            "gun": "75l", "armour": {}}
    gun = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l", "armour": {}}
    forces = {}
    for side, x, design in (("a", 200.0, tank), ("b", 200.0 + far, gun if foe == "mount" else tank)):
        spec, bad = make_spec(CATALOG, design)
        assert spec, bad
        forces[side] = Force(side, {spec.name: spec}, [
            {"id": f"{side}1", "design": spec.name, "x": x, "y": 500.0, "heading": 0.0}], [])
    return sim.new_world(CATALOG, arena or field(), forces, 1)


def sees(world):
    sight.update(world)
    return "b1" in world.known["a"]


def test_range_depends_on_what_the_enemy_shows():
    reach = SIGHT["base"] * SIGHT["buttoned"]
    assert sees(make_world(reach - 5)) and not sees(make_world(reach + 5))
    small = reach * SIGHT["size"]["mount"]
    assert sees(make_world(small - 5, foe="mount")) and not sees(make_world(small + 5, foe="mount"))

    moving = make_world(reach + 50)
    moving.machines["b1"].vel = [5.0, 0.0, 0.0]
    assert sees(moving)
    firing = make_world(small + 50, foe="mount")
    firing.machines["b1"].fired_at = 0.0
    assert sees(firing)
    hidden = make_world(400, field(woods=[{"x": 600.0, "y": 500.0, "r": 30.0}]))
    assert not sees(hidden)
    assert sees(make_world(170, field(woods=[{"x": 370.0, "y": 500.0, "r": 30.0}])))


@pytest.mark.parametrize("state", ["hurt", "lost"])
def test_a_commander_out_of_action_sees_less(state):
    share = SIGHT["hurt"] if state == "hurt" else SIGHT["no_commander"]
    reach = SIGHT["base"] * SIGHT["buttoned"] * share
    for far, seen in ((reach - 5, True), (reach + 5, False)):
        world = make_world(far)
        world.machines["a1"].crew["commander"] = state
        assert sees(world) is seen


def test_lines_of_sight():
    a, b = [200.0, 500.0, 2.0], [500.0, 500.0, 2.0]
    house = {"x": 350.0, "y": 500.0, "w": 12.0, "d": 10.0, "h": 6.0, "heading": 0.3}
    assert sight.clear_line(make_world(300), a, b)
    assert not sight.clear_line(make_world(300, field(ridge=352)), a, b)
    assert sight.clear_line(make_world(300, field(ridge=352)), [200.0, 500.0, 10.0], [500.0, 500.0, 10.0])
    assert not sight.clear_line(make_world(300, field(houses=[house])), a, b)
    deep = SIGHT["wood_depth"] / 2
    assert sight.clear_line(make_world(300, field(woods=[{"x": 350.0, "y": 500.0, "r": deep - 1}])), a, b)
    assert not sight.clear_line(make_world(300, field(woods=[{"x": 350.0, "y": 500.0, "r": deep + 1}])), a, b)


def test_a_wreck_hides_what_is_behind_it_but_not_itself():
    world = make_world(300)
    wreck = world.machines["b1"]
    wreck.pos[0] = 350.0
    wreck.status = ABANDONED
    a, b = [200.0, 500.0, 1.5], [500.0, 500.0, 1.5]
    assert not sight.clear_line(world, a, b)
    assert sight.clear_line(world, a, b, ("b1",))
    assert sight.clear_line(world, [200.0, 500.0, 9.0], [500.0, 500.0, 9.0])


def test_the_short_cut_over_the_ground_stays_out_of_files_and_copies():
    """``Arena.tops`` only saves work: every line is judged as by the ground itself, and it is part of nothing."""
    arena, rng = generate_arena(7), rng_for(7, 1, "test")
    fresh = generate_arena(7)

    def by_the_ground(a, b):
        count = int(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 / sight.STEP) + 1
        return all(arena.height(*(a[i] + (b[i] - a[i]) * (k / count) for i in (0, 1))) <= a[2] + (b[2] - a[2]) * (k / count)
                   for k in range(1, count))
    seen = []
    for _ in range(400):
        ends = [(rng.uniform(1, 1023), rng.uniform(1, 1023)) for _ in range(2)]
        a, b = ([x, y, arena.height(x, y) + rng.uniform(1, 12)] for x, y in ends)
        seen.append(sight.over_ground(arena, a, b))
        assert seen[-1] == by_the_ground(a, b)
    assert 40 < sum(seen) < 360 and "tops" in vars(arena)

    assert arena == fresh and arena.to_dict() == fresh.to_dict() and "tops" not in arena.to_dict()
    for other in (sim.copied(arena), copy.deepcopy(arena), copy.copy(arena), replace(arena, works=[])):
        assert other == arena and "tops" not in vars(other)


def test_known_keeps_the_last_sighting():
    world = make_world(300)
    events = sight.update(world)
    assert sorted((e["type"], e["side"], e["unit"]) for e in events) == [
        ("spotted", "a", "b1"), ("spotted", "b", "a1")]
    entry = world.known["a"]["b1"]
    assert entry["seen"] and entry["by"] == ["a1"] and entry["status"] == "fighting"
    seen_at = list(entry["pos"])

    world.machines["b1"].pos[0] = 1000.0            # out of sight, and it goes on moving
    world.tick = 60
    assert sight.update(world) == []                # not lost at once
    assert world.known["a"]["b1"]["by"] == []
    world.tick = int(60 * SIGHT["forget_s"])
    assert {e["type"] for e in sight.update(world)} == {"lost_sight"}
    entry = world.known["a"]["b1"]
    assert not entry["seen"] and entry["pos"] == seen_at and entry["t"] == 0.0
    world.machines["b1"].status = ABANDONED         # nobody sees that happen
    world.tick += 60
    assert sight.update(world) == []
    assert world.known["a"]["b1"]["status"] == "fighting"
    world.machines["b1"].pos[0] = 500.0
    world.tick += 60
    assert sight.update(world) == []                # a wreck is noted, not spotted
    assert world.known["a"]["b1"]["status"] == ABANDONED and not world.known["a"]["b1"]["seen"]
