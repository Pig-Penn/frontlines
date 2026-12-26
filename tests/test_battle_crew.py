"""battle/crew.py and battle/route.py: crews drive where they are sent, and lay,
load and fire (battle contracts section 7). Rules exactly, rates in wide bands."""

import json
import math

import pytest

from frontlines.battle import crew, physics, route, sight, sim
from frontlines.battle.maths import axes
from frontlines.battle.model import FIGHTING, Arena, Bump, Force, Impact
from frontlines.battle.parts import load_catalog, make_spec
from frontlines.model import rng_for

CATALOG = load_catalog()
TANK = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium", "gun": "75l",
        "armour": {"hull": {"front": 80, "side": 30, "rear": 20}, "turret": {"front": 90, "side": 30, "rear": 20}}}
LIGHT = {"name": "Light", "hull": "light", "engine": "e200", "tracks": "standard", "turret": "small", "gun": "37",
         "armour": {}}
HEAVY = {"name": "Heavy", "hull": "heavy", "engine": "e500", "tracks": "wide", "turret": "large", "gun": "88",
         "armour": {"hull": {"front": 200, "side": 80, "rear": 60}, "turret": {"front": 200, "side": 80, "rear": 60}}}
GUN = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l", "armour": {}}
HOLD_FIRE = {"action": "hold", "fire": "hold", "speed": "full"}


def field(houses=(), woods=()):
    houses = [{"x": x, "y": y, "w": 14.0, "d": 10.0, "h": 6.0, "heading": 0.0} for x, y in houses]
    return Arena(1, "Flat", 1024.0, 8.0, 129, [[0.0] * 129 for _ in range(129)], list(woods), [], houses,
                 {"id": "hill", "name": "Hill", "x": 512.0, "y": 512.0, "r": 60.0},
                 {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [])


def make_world(a=(), b=(), arena=None, seed=1):
    """Machines given as ``(design, x, y, heading)``; they hold and do not fire."""
    forces = {}
    for side, group in (("a", a), ("b", b)):
        specs, machines = {}, []
        for i, (design, x, y, heading) in enumerate(group):
            spec, bad = make_spec(CATALOG, design)
            assert spec, bad
            specs[spec.name] = spec
            machines.append({"id": f"{side}{i + 1}", "design": spec.name, "x": x, "y": y, "heading": heading})
        forces[side] = Force(side, specs, machines, [])
    world = sim.new_world(CATALOG, arena or field(), forces, seed)
    for m in world.machines.values():
        m.order = dict(HOLD_FIRE)
    return world


def order(world, uid, action, **more):
    crew.new_order(world.machines[uid], {"action": action, "fire": "free", "speed": "full", **more})


def run(world, seconds, until=None, watch=None):
    """Play without damage: what the crews do, not what becomes of them."""
    rng, events = rng_for(world.seed, 1, "battle:crew"), []
    for _ in range(int(seconds * 60)):
        if world.tick % 12 == 0:
            events += sight.update(world)
        if world.tick % 6 == 0:
            events += crew.think(world, rng)
            if watch:
                watch(world)
        for thing in physics.step(world):
            if isinstance(thing, Impact):
                crew.splash(world, thing)
                events.append({"type": "struck" if thing.what == "machine" else "missed", "shell": thing.shell.id,
                               "unit": thing.unit, "by": thing.shell.by})
            elif isinstance(thing, Bump):
                events.append({"type": "bump", "a": thing.a, "b": thing.b, "speed": thing.speed})
        world.tick += 1
        if until and until(world, events):
            break
    return events


def said(events, type_, **more):
    return [e for e in events if e["type"] == type_ and all(e.get(k) == v for k, v in more.items())]


def gap(m, x, y):
    return math.hypot(m.pos[0] - x, m.pos[1] - y)


# -- driving -------------------------------------------------------------------------

@pytest.mark.parametrize("heading, to", [(0.0, (500, 500)), (math.pi, (450, 700)), (1.5, (300, 250))])
def test_drives_where_it_is_sent_and_stops(heading, to):
    world = make_world([(TANK, 200, 500, heading)])
    m, way = world.machines["a1"], [0.0, [200.0, 500.0]]
    order(world, "a1", "move", to=[float(v) for v in to])

    def measure(world):
        way[0] += gap(m, *way[1])
        way[1] = m.pos[:2]
    events = run(world, 90, lambda w, e: said(e, "arrived"), measure)
    assert said(events, "arrived", unit="a1")
    assert way[0] < 1.25 * math.hypot(to[0] - 200, to[1] - 500) + 10        # no circles
    run(world, 3)
    assert gap(m, *to) < 8 and math.hypot(*m.vel[:2]) < 0.2
    assert not said(run(world, 2), "arrived")                                 # said once


def test_goes_round_houses_and_standing_machines():
    houses = [(400, y) for y in range(440, 580, 16)]
    world = make_world([(TANK, 300, 510, 0.0), (TANK, 330, 505, 1.0)], arena=field(houses))
    order(world, "a1", "move", to=[520.0, 510.0])
    events = run(world, 90, lambda w, e: said(e, "arrived"))
    assert said(events, "arrived", unit="a1") and not said(events, "bump") and not said(events, "stuck")


def test_careful_is_slower():
    top = []
    for speed in ("full", "careful"):
        world = make_world([(TANK, 100, 500, 0.0)])
        order(world, "a1", "move", to=[900.0, 500.0], speed=speed)
        run(world, 25)
        top.append(math.hypot(*world.machines["a1"].vel[:2]))
    assert top[1] < 0.7 * top[0]


def test_two_sent_to_one_spot_do_not_pile_up():
    world = make_world([(TANK, 200, 480, 0.0), (TANK, 200, 520, 0.0), (TANK, 160, 500, 0.0)])
    for uid in world.machines:
        order(world, uid, "move", to=[420.0, 500.0])
    events = run(world, 80, lambda w, e: len(said(e, "arrived")) == 3)
    assert len(said(events, "arrived")) == 3 and not said(events, "bump")
    spots = [m.pos for m in world.machines.values()]
    assert all(math.dist(p, q) > 8 for i, p in enumerate(spots) for q in spots[:i])


def test_gives_up_when_it_cannot_move():
    world = make_world([(TANK, 200, 500, 0.0)])
    order(world, "a1", "move", to=[500.0, 500.0])
    m, at = world.machines["a1"], None
    rng, events = rng_for(1, 1, "battle:crew"), []
    for i in range(600):                                # the tracks turn, the tank does not
        world.tick = 6 * i
        events += crew.think(world, rng)
        at = at or list(m.pos)
        assert m.pos == at
    assert [e["type"] for e in events] == ["stuck"]
    assert m.drive == 0 and m.mind["nav"]["stuck"]
    crew.new_order(m, dict(m.order))                    # told again, it tries again
    assert "nav" not in m.mind


def test_the_same_order_again_changes_nothing():
    world = make_world([(TANK, 200, 500, 0.0)])
    order(world, "a1", "move", to=[600.0, 500.0])
    run(world, 5)
    nav = json.dumps(world.machines["a1"].mind["nav"])
    order(world, "a1", "move", to=[600.0, 500.0])
    assert json.dumps(world.machines["a1"].mind["nav"]) == nav
    world.machines["a1"].mind["still"] = "the physics' own note"
    order(world, "a1", "move", to=[600.0, 600.0])
    assert "nav" not in world.machines["a1"].mind and world.machines["a1"].mind["still"]


def test_a_lost_driver_or_track_stops_it():
    for what in ("driver", "track_l"):
        world = make_world([(TANK, 200, 500, 0.0)])
        m = world.machines["a1"]
        (m.crew if what == "driver" else m.parts)[what] = "lost" if what == "driver" else "out"
        order(world, "a1", "move", to=[500.0, 500.0])
        run(world, 6)
        assert gap(m, 200, 500) < 1


def test_retreat_keeps_the_front_to_a_near_enemy():
    world = make_world([(TANK, 400, 500, 0.0)], [(TANK, 600, 500, math.pi)])
    order(world, "a1", "retreat", fire="hold")
    m = world.machines["a1"]
    run(world, 12)
    assert m.pos[0] < 370 and axes(m.rot)[0][0] > 0.8


def test_cover_is_out_of_the_enemys_sight():
    houses = [(300, y) for y in range(440, 580, 14)]
    world = make_world([(TANK, 330, 500, 0.0)], [(TANK, 700, 500, math.pi)], field(houses))
    order(world, "a1", "cover", fire="hold")
    m = world.machines["a1"]
    run(world, 60, lambda w, e: said(e, "arrived"))
    foe = world.machines["b1"]
    hull = [m.pos[0], m.pos[1], m.pos[2] + 1.0]
    assert not sight.clear_line(world, sight.eye(world, foe), hull)


def test_routes():
    world = make_world(arena=field([(400, y) for y in range(440, 580, 16)]))
    points = route.find(world, [300.0, 510.0, 0.0], [500.0, 510.0])
    assert points[-1] == [500.0, 510.0] and len(points) > 1
    line, ground = [[300.0, 510.0], *points], route.grid(world)
    assert not any(ground.house_on(*p, *q, 1.5) for p, q in zip(line, line[1:]))
    assert route.find(world, [300.0, 300.0, 0.0], [500.0, 300.0]) == [[500.0, 300.0]]


# -- the gun -------------------------------------------------------------------------

def test_flight_matches_the_physics():
    """The gunner's tables agree with a shell that really flies."""
    world = make_world([(TANK, 100, 500, 0.0)])
    m, gun = world.machines["a1"], CATALOG["guns"]["75l"]
    for kind in ("ap", "he"):
        shell = physics.fire(world, m, kind, [1.0, 0.0, 0.0])
        shell.pos[2], start, ticks = 60.0, shell.pos[0], 0      # high enough to fall freely
        while shell.pos[0] - start < 700:
            physics.step(world)
            ticks += 1
        time, drop = crew.flight(gun, kind, shell.pos[0] - start, CATALOG["physics"]["gravity"])
        assert time == pytest.approx(ticks / 60, abs=0.01) and 60 - shell.pos[2] == pytest.approx(drop, abs=0.15)
        world.shells.clear()


def first_shots(far, seeds, move=False, count=3):
    """The share of first, second ... shots that hit."""
    hits, fired = [0] * count, [0] * count
    for seed in range(seeds):
        world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 100 + far, 440 if move else 500, math.pi / 2)], seed=seed)
        if move:
            order(world, "b1", "move", to=[100.0 + far, 950.0], fire="hold")
            run(world, 6)
        order(world, "a1", "hold")
        events = run(world, 30, lambda w, e: len(said(e, "shot")) >= count and not w.shells)
        good = {e["shell"] for e in said(events, "struck")}
        for i, shot in enumerate(said(events, "shot")[:count]):
            fired[i] += 1
            hits[i] += shot["shell"] in good
    assert fired[0] == seeds
    return [h / f for h, f in zip(hits, fired)]


def test_hit_rates():
    near, far = first_shots(200, 12, count=1), first_shots(430, 25)
    assert near[0] >= 0.75
    assert 0.3 <= far[0] <= near[0]
    assert far[2] > far[0] - 0.05                       # it ranges in
    moving = first_shots(430, 20, move=True, count=1)
    assert moving[0] < near[0]


def test_loading():
    world = make_world([(TANK, 100, 500, 0.0)], [(HEAVY, 400, 500, math.pi)])
    order(world, "a1", "hold")
    m, gun = world.machines["a1"], CATALOG["guns"]["75l"]
    start = dict(m.ammo)
    times = [e["t"] for e in said(run(world, 30), "shot")]
    assert min(b - a for a, b in zip(times, times[1:])) >= gun["reload"] - 0.11
    spent = start["ap"] + start["he"] - m.ammo["ap"] - m.ammo["he"]
    assert spent == len(times) - (m.loaded is None)
    slow = make_world([(TANK, 100, 500, 0.0)], [(HEAVY, 400, 500, math.pi)])
    slow.machines["a1"].crew["loader"] = "lost"
    order(slow, "a1", "hold")
    fewer = [e["t"] for e in said(run(slow, 30), "shot")]
    assert min(b - a for a, b in zip(fewer, fewer[1:])) >= 2 * gun["reload"] - 0.11


def test_no_rounds_no_shots():
    world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 300, 500, math.pi)])
    m = world.machines["a1"]
    m.ammo, m.loaded = {"ap": 0, "he": 0}, None
    order(world, "a1", "hold")
    assert not said(run(world, 12), "shot")


def test_fire_rules():
    for rule, fires in (("free", True), ("hold", False), ("return", False)):
        world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 400, 500, math.pi)])
        order(world, "a1", "hold", fire=rule)
        assert bool(said(run(world, 12), "shot")) is fires
    world.machines["a1"].hit_at = world.t               # the last one was told to return fire
    assert said(run(world, 10), "shot")


def test_a_target_nobody_in_the_crew_sees_is_not_shot_at():
    wood = {"x": 250.0, "y": 500.0, "r": 40.0}
    world = make_world([(TANK, 100, 500, 0.0), (TANK, 380, 300, 1.5)], [(TANK, 400, 500, math.pi)],
                       field(woods=[wood]))
    order(world, "a1", "hold")
    events = run(world, 12)
    assert world.known["a"]["b1"]["by"] == ["a2"] and not said(events, "shot")
    assert "aim" not in world.machines["a1"].mind


def test_an_enemy_behind_a_wreck_is_not_seen():
    for status, seen in ((FIGHTING, True), ("destroyed", False)):
        world = make_world([(TANK, 100, 500, 0.0), (HEAVY, 112, 500, math.pi / 2)], [(LIGHT, 300, 500, math.pi)])
        world.machines["a2"].status = status
        world.machines["a2"].crew = {seat: "lost" for seat in world.machines["a2"].crew}
        sight.update(world)
        assert ("b1" in world.known["a"]) is seen


def test_no_shot_through_a_friend_or_a_house():
    for world in (make_world([(TANK, 100, 500, 0.0), (HEAVY, 200, 500, 0.0)], [(TANK, 400, 500, math.pi)]),
                  make_world([(TANK, 100, 500, 0.0)], [(TANK, 400, 500, math.pi)], field([(250, 500)]))):
        order(world, "a1", "hold")
        assert not said(run(world, 10), "shot", unit="a1")


def test_chooses_a_round_and_a_target():
    world = make_world([(TANK, 100, 500, 0.0)], [(GUN, 350, 500, math.pi)])
    order(world, "a1", "hold")
    run(world, 12)
    assert world.machines["a1"].mind["aim"]["kind"] == "he"     # for a gun behind a shield
    world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 350, 460, 1.5), (TANK, 350, 540, 1.5)])
    for uid in ("b1", "b2"):
        order(world, "a1", "attack", target=uid)
        run(world, 1)
        assert world.machines["a1"].mind["aim"]["at"] == uid


def test_attack_stops_to_shoot():
    world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 500, 500, 1.5)])
    order(world, "a1", "attack", target="b1")
    speeds = []
    run(world, 60, lambda w, e: len(speeds) >= 3,
        lambda w: speeds.append(math.hypot(*w.machines["a1"].vel[:2])) if w.machines["a1"].fired_at == w.t else None)
    assert len(speeds) >= 3 and max(speeds) < 1.5


def test_turns_its_front_to_the_enemy():
    world = make_world([(TANK, 200, 500, 2.0)], [(TANK, 500, 500, math.pi)])
    run(world, 10)
    assert axes(world.machines["a1"].rot)[0][0] > 0.9


def test_a_jammed_turret_is_aimed_with_the_hull():
    world = make_world([(TANK, 200, 500, 0.6)], [(TANK, 400, 500, math.pi)])
    world.machines["a1"].parts["ring"] = "out"
    order(world, "a1", "hold")
    events = run(world, 25)
    assert said(events, "shot", unit="a1") and world.machines["a1"].turret == 0.0


def test_a_gun_that_cannot_be_turned_has_no_target():
    world = make_world([(TANK, 200, 500, 0.6)], [(TANK, 400, 500, math.pi)])
    m = world.machines["a1"]
    m.parts["ring"], m.crew["driver"] = "out", "lost"
    order(world, "a1", "hold")
    assert not said(run(world, 8), "shot", unit="a1") and not m.mind["aim"]["clear"]


def test_an_unseen_enemy_changes_nothing():
    """A crew that knows of nobody does the same with and without an enemy there."""
    states = []
    for x in (900.0, 960.0):
        world = make_world([(TANK, 100, 500, 0.0)], [(TANK, x, 500, math.pi)], field(woods=[
            {"x": 700.0, "y": 500.0, "r": 60.0}]))
        order(world, "a1", "attack", to=[300.0, 520.0])
        run(world, 15)
        assert not world.known["a"]
        states.append(repr(world.machines["a1"]))
    assert states[0] == states[1]


def test_minds_are_plain_json():
    world = make_world([(TANK, 100, 500, 0.0), (LIGHT, 100, 540, 0.0)], [(TANK, 500, 500, math.pi)])
    for uid in ("a1", "a2"):
        order(world, uid, "attack", target="b1")
    order(world, "b1", "hold")
    run(world, 15)
    for m in world.machines.values():
        assert m.status == FIGHTING and json.loads(json.dumps(m.mind, allow_nan=False)) == m.mind


def test_an_attacker_that_is_stuck_gives_up_for_good():
    world = make_world([(TANK, 200, 500, 0.0)], [(HEAVY, 600, 500, math.pi)])
    order(world, "a1", "attack", target="b1", fire="hold")
    rng, events = rng_for(1, 1, "battle:crew"), []
    world.machines["b1"].fired_at = 1000.0              # in plain sight all the while
    for i in range(900):
        world.tick = 6 * i
        if i % 2 == 0:
            sight.update(world)
        events += crew.think(world, rng)
    assert world.known["a"]["b1"]["seen"]
    assert [e["type"] for e in events] == ["stuck"]


def test_the_gun_leads_a_moving_target():
    world = make_world([(TANK, 100, 500, 0.0)], [(TANK, 500, 500, 1.5)])
    m = world.machines["a1"]
    man = crew._Crew(world, m, [], rng_for(1, 1, "battle:crew"), [])
    at = world.machines["b1"].pos
    time, _ = crew.flight(CATALOG["guns"]["75l"], "ap", 400, 9.81)
    for across in (10.0, -10.0):                        # north is to its left
        turret, _, _, _ = man.solve(at, [0.0, across, 0.0], "ap", crew.EXACT)
        assert turret == pytest.approx(across * time / 400, rel=0.05)


@pytest.mark.parametrize("y", [470, 530])
def test_goes_for_the_flank_of_a_thick_front(y):
    world = make_world([(LIGHT, 300, y, 0.0)], [(HEAVY, 500, 500, math.pi)])
    order(world, "a1", "attack", target="b1", fire="hold")
    sight.update(world)
    crew.think(world, rng_for(1, 1, "battle:crew"))
    goal = world.machines["a1"].mind["nav"]["goal"]
    assert abs(goal[1] - 500) > 100 and (goal[1] > 500) == (y > 500)     # round the nearer side


def test_steers_away_from_what_is_in_the_way():
    world = make_world([(TANK, 200, 500, 0.0)])
    m = world.machines["a1"]
    m.vel[0] = 8.0
    for side in (2.0, -2.0):                            # something ahead, a little to the left, then right
        around = [("a2", 215.0, 500 + side, 0.0, 0.0, 2.5)]
        turn, slow = crew._Crew(world, m, around, None, []).avoid(0.0)
        assert turn * side < 0 and slow < 8
    edge = m.pos[1] + world.spec(m).half[1] + 1.5 + 2.5 + 0.45
    turn, _ = crew._Crew(world, m, [("a2", 215.0, edge, 0.0, 0.0, 2.5)], None, []).avoid(0.0)
    assert -0.1 < turn < 0                              # hardly at all for what is nearly clear


def struck(world, uid, times, gap=5.0):
    """Hits from the east by someone nobody sees, and what the crew does then."""
    m, events = world.machines[uid], []
    for _ in range(times):
        m.hit_at, m.hit_from = world.t, [1.0, 0.0, 0.0]
        events += run(world, gap)
    return events


def test_falls_back_from_fire_it_cannot_answer():
    house = (300, 500)
    world = make_world([(TANK, 330, 500, 0.0)], arena=field([house]))
    m = world.machines["a1"]
    order(world, "a1", "hold")
    assert not said(struck(world, "a1", 1), "falls_back") and gap(m, 330, 500) < 1    # once is borne
    run(world, 25)
    events = struck(world, "a1", 2) + run(world, 40)
    assert len(said(events, "falls_back", unit="a1")) == 1 and not said(events, "arrived")
    assert m.pos[0] < 300 and gap(m, 330, 500) < 130            # behind the house, or well away
    assert m.order["action"] == "hold" and "away" not in m.mind
    assert axes(m.rot)[0][0] > 0.5                              # it backed off, front to the danger
    json.dumps(m.mind, allow_nan=False)
    there = m.pos[:2]
    run(world, 10)
    assert gap(m, *there) < 1                                   # and there it stays


def test_both_sides_fall_back_alike():
    """Turned by half a circle a battlefield is the other side's: from the same fire both go to the same ground."""
    world = make_world([(TANK, 330, 500, 0.0)], [(TANK, 694, 524, math.pi)], arena=field([(300, 500), (724, 524)]))
    ways = []
    for uid, home in (("a1", -1), ("b1", 1)):
        m = world.machines[uid]
        m.hit_from = [-float(home), 0.0, 0.0]
        chosen = crew._Crew(world, m, [], None, [])
        ways.append([[home * (x - m.pos[0]), home * (y - m.pos[1])] for x, y in (
            chosen.shelter(), chosen.hideaway(), *chosen.spots(m.pos[0], m.pos[1], 3))])
    assert len(ways[0]) == len(ways[1])
    for one, other in zip(*ways):
        assert one == pytest.approx(other, abs=1e-6)
    assert ways[0][3][0] > 15                                   # beside itself, the first is towards its own edge


def test_stands_and_fights_who_it_can_see():
    world = make_world([(TANK, 200, 500, 0.0)], [(TANK, 450, 500, math.pi)])
    order(world, "a1", "hold")
    run(world, 3)
    assert not said(struck(world, "a1", 4), "falls_back")
    fixed = make_world([(GUN, 200, 500, 0.0)])
    assert not said(struck(fixed, "a1", 4), "falls_back")


def test_two_that_meet_head_on_pass_each_other():
    world = make_world([(TANK, 200, 500, 0.0), (TANK, 500, 501, math.pi)])
    order(world, "a1", "move", to=[500.0, 500.0])
    order(world, "a2", "move", to=[200.0, 500.0])
    events = run(world, 80, lambda w, e: len(said(e, "arrived")) == 2)
    assert len(said(events, "arrived")) == 2 and not said(events, "bump")


def test_gives_way_to_a_friend_that_crosses():
    world = make_world([(TANK, 200, 470, math.pi / 2), (TANK, 170, 500, 0.0)])
    m = world.machines["a2"]
    m.vel[0] = 8.0
    around = [("a1", 200.0, 470.0, 0.0, 8.0, 2.5)]
    assert crew._Crew(world, m, around, None, []).avoid(0.0)[1] < 8
    around = [("a3", 200.0, 470.0, 0.0, 8.0, 2.5)]      # the one with the lower number goes first
    assert crew._Crew(world, m, around, None, []).avoid(0.0)[1] > 8


def test_turns_round_in_a_wood():
    world = make_world([(TANK, 500, 500, 0.0)], arena=field(woods=[{"x": 500.0, "y": 500.0, "r": 200.0}]))
    order(world, "a1", "move", to=[350.0, 500.0])
    run(world, 6)
    assert axes(world.machines["a1"].rot)[0][0] < 0     # facing back by now
    assert said(run(world, 60, lambda w, e: said(e, "arrived")), "arrived")
