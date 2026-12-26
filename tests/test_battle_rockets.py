"""Rocket squads: the weapon, its teams, and where they go (docs/battle-infantry-contracts.md 12.11)."""

import copy
import json
import math
import random

import pytest

from frontlines.battle import damage, foot, parts, physics, rockets, sight, sim, smallarms, stalk
from frontlines.battle.commanders import DESIGNS
from frontlines.battle.maths import add, axes, norm, scale, sub, to_body, to_world, unit
from frontlines.battle.model import FIGHTING, Impact, Shell, World, munition
from frontlines.model import rng_for
from frontlines.storage import read_json
from test_battle_foot import CATALOG, GUN, MEN, TANK, field, know, make_world, order, run
from test_battle_smallarms import CAR, catalog, of, tell

ARMS, SQUADS = CATALOG["small_arms"], CATALOG["squads"]
ROCKET, TEAM = ARMS["rocket"], SQUADS["team"]
ROCKETS = {"name": "Rockets", "hull": "squad", "weapon": "rockets"}
HUNTER = DESIGNS["hunter"][0]
LIGHT = {**TANK, "name": "Light", "hull": "light", "engine": "e100", "turret": "small", "gun": "37",
         "armour": {"hull": {"front": 25}, "turret": {"front": 25}}}
SIDE, FRONT = math.pi / 2, math.pi              # how the target is turned to a squad west of it


def scene(far=60.0, turned=SIDE, design=TANK, seconds=1, arena=None, more=(), own=(), seed=1):
    """A rocket squad at (400, 500) that holds and looks east, and a machine ``far`` metres that way."""
    world = make_world([(ROCKETS, 400, 500, 0.0), *own], [(design, 400 + far, 500, turned), *more],
                       arena, seed, catalog(seconds))
    order(world, "a1", "hold", face=[900.0, 500.0])
    return world


def play(world, seconds, watch=lambda: None):
    events = []
    for _ in range(seconds):
        events += sim.play_round(world, {}).events
        watch()
    return events


def again(world):
    """The same battle, taken up from its file."""
    fresh = World(world.seed, world.catalog, world.arena, world.specs, {}, squad_specs=world.squad_specs)
    fresh.load_state(json.loads(json.dumps(world.to_dict(), sort_keys=True)))
    return fresh


def gunners(world, squad):
    return [man for man in squad.men if rockets.works(world, man)]


def settle_men(world, seconds=6):
    """Everybody in his place, nobody has fired: rounds of men only."""
    run(world, seconds)
    return world.squads["a1"]


def launch(world, seconds, rng=None, watch=lambda: None):
    """Sight, men and rockets; what is fired hangs in the air."""
    walks, rng, events = rng_for(1, 1, "battle:foot"), rng or random.Random(3), []
    for _ in range(int(seconds * 10)):
        if world.tick % 12 == 0:
            sight.update(world)
        events += foot.think(world, walks)
        events += rockets.think(world, rng)
        world.tick += 6
        watch()
    return events


# -- the catalog ----------------------------------------------------------------------

def test_the_tables_are_checked_only_with_a_heavy_weapon():
    raw = read_json(parts.DATA)

    def load(change):
        data = copy.deepcopy(raw)
        change(data)
        return parts.ready(data)

    for change in (
            lambda d: d["small_arms"].pop("rocket"), lambda d: d["small_arms"]["rocket"].update(pen="much"),
            lambda d: d["small_arms"]["rocket"].pop("flash"), lambda d: d["small_arms"]["rocket"]["he"].pop("blast"),
            lambda d: d["squads"].pop("team"), lambda d: d["squads"]["team"].pop("takes_s"),
            lambda d: d["squads"].pop("stalk"),
            *(lambda d, teams=teams: d["squads"]["weapons"]["rockets"].update(teams=teams)
              for teams in (3, [[1]], [[1, 9]], [[1, 1]], [[2, 1]], [[1, 3]], [[1, 2], [3, 2]], [[True, 2]]))):
        with pytest.raises(ValueError, match="battle.json"):
            load(change)

    def stage_1(d):
        del d["squads"]["weapons"]["rockets"], d["squads"]["weapons"]["at_rifles"], d["small_arms"]["rocket"], \
            d["squads"]["team"], d["squads"]["stalk"]
    old = load(stage_1)
    world = make_world([(MEN, 300, 500, 0.0)], [(GUN, 380, 500, math.pi / 2)], catalog=old)
    order(world, "a1", "attack", target="b1")
    old["end"]["round_s"] = 6
    state = world.to_dict()
    for squad in state["squads"]:                                   # and so does a battle saved then
        del squad["rockets"]
        for man in squad["men"]:
            del man["team"]
    world.load_state(json.loads(json.dumps(state)))
    assert of(sim.play_round(world, {}).events, "burst") and world.squads["a1"].rockets == 0


def test_a_new_squad_has_its_rockets_and_teams():
    world = scene()
    squad = world.squads["a1"]
    assert squad.rockets == ROCKET["carries"] == 8 and [man.gun for man in squad.men].count("rocket") == 2
    assert len(squad.men) == 6 and sorted(man.team for man in squad.men) == [0, 0, 1, 1, 2, 2]
    for man in gunners(world, squad):
        other = rockets.mate(squad, man)
        assert other.gun == "rifle" and rockets.mate(squad, other) is man
        assert math.dist((man.x, man.y), (other.x, other.y)) == pytest.approx(TEAM["apart"], abs=0.2)
    assert make_world([(MEN, 300, 500, 0.0)]).squads["a1"].rockets == 0


# -- the rocket --------------------------------------------------------------------------

def shot(pen=None, **more):
    return Shell(1, "a1", "rocket", "rocket", [0.0] * 3, [100.0, 0.0, 0.0], 100.0, **more)


@pytest.mark.parametrize("far,up,vel", [(15, 0, 0), (60, 0, 0), (100, 0, 0), (80, 12, 0), (80, -12, 0), (100, 25, 0),
                                        (70, 0, 9), (90, -8, -6)])
def test_a_rocket_laid_without_mistakes_lands_where_it_should(far, up, vel):
    world = make_world([(ROCKETS, 100, 100, 0.0)])
    world.arena.heights = [[-200.0] * 129 for _ in range(129)]
    start, mark, moves = [500.0, 500.0, 1.0], [500.0 + far, 500.0, 1.0 + up], [0.0, float(vel), 0.0]
    mouth, way, time, _ = rockets.solve(world, "rocket", start, mark, moves)
    assert norm(sub(mouth, start)) == pytest.approx(ROCKET["length"])
    shell = physics.launch(world, "a1", "rocket", mouth, way)
    assert (shell.ammo, shell.gun, shell.by) == ("rocket", "rocket", "a1") and munition(world.catalog, shell) is ROCKET
    before, fresh = list(shell.pos), 0
    while shell.pos[0] < mark[0]:
        before = list(shell.pos)
        assert physics.step(world, 1 / 60) == []
        fresh += 1
    share = (mark[0] - before[0]) / (shell.pos[0] - before[0])
    there = add(before, scale(sub(shell.pos, before), share))
    assert norm(sub(there, add(mark, scale(moves, time)))) < 0.1 and fresh / 60 == pytest.approx(time, abs=0.03)


def strike(world, face="left", box="hull", at=None, way=None, seed=1):
    m = world.machines["b1"]
    frame, centre, half = damage._box(world.spec(m), m, box)
    out = {"front": (1, 0, 0), "rear": (-1, 0, 0), "left": (0, 1, 0), "right": (0, -1, 0)}[face]
    at = at or add(centre, to_world(frame, [out[i] * half[i] for i in range(3)]))
    way = way or scale(to_world(frame, out), -1)
    shell = shot()
    shell.vel = scale(way, 80.0)                                    # slower than it began
    return damage.hit(world, Impact(shell, list(at), shell.vel, "machine", "b1", box, face), random.Random(seed))


def test_a_rocket_gets_through_the_same_at_any_speed_and_never_glances_off():
    results = {}
    for design, face in ((HUNTER, "left"), (HUNTER, "rear"), (HUNTER, "front"), (LIGHT, "front")):
        for seed in range(20):
            told = of(strike(scene(design=design), face, seed=seed), "hit")[0]
            assert 0.92 * ROCKET["pen"] - 0.1 <= told["pen"] <= 1.08 * ROCKET["pen"] + 0.1 and told["by"] == "a1"
            results.setdefault((design["name"], face), set()).add(told["result"])
    assert results == {("Hunter", "left"): {"through"}, ("Hunter", "rear"): {"through"},
                       ("Hunter", "front"): {"stopped"}, ("Light", "front"): {"through"}}
    world = scene(design=HUNTER)
    frame = axes(world.machines["b1"].rot)
    flat = unit(to_world(frame, (-0.24, 0.97, 0.0)))                # 76 degrees off: any shell would glance off
    for seed in range(20):
        fresh = copy.deepcopy(world)
        assert of(strike(fresh, "front", "turret", way=flat, seed=seed), "hit")[0]["result"] == "stopped"
        assert fresh.shells == []
    assert damage.plate_odds(CATALOG, ROCKET, "rocket", 500.0, 30, 0.2)[0] == ROCKET["pen"]


def test_a_rocket_breaks_a_track_and_goes_on_behind_it():
    broken = inside = 0
    for seed in range(60):
        world = scene(design=HUNTER)
        m = world.machines["b1"]
        name, centre, frame, half = next(b for b in physics.boxes(world, m) if b[0] == "track_l")
        at = add(add(centre, scale(frame[1], half[1])), scale(frame[2], 0.3))       # above the hull's floor
        shell = shot()
        shell.vel = scale(frame[1], -90.0)
        events = damage.hit(world, Impact(shell, at, shell.vel, "machine", "b1", name, "left"), random.Random(seed))
        broken += m.parts["track_l"] == "out"
        inside += any(e["part"] != "track_l" for e in of(events, "part"))
        assert [e["result"] for e in of(events, "hit")][0] == "track"
    want = min(1.0, world.spec(m).tracks["break"] * CATALOG["hits"]["track_he"])
    assert abs(broken / 60 - want) < 0.2 and inside > 20


def crew_hurt(design, spots, turret=0.0, pose=None):
    """How often each burst hits a crew: the burst is given in the turret's frame."""
    hurt = []
    for i, spot in enumerate(spots):
        world = scene(design=design)
        m = world.machines["b1"]
        m.turret = turret
        frame, centre, half = damage._box(world.spec(m), m, "turret")
        at = add(centre, to_world(frame, spot))
        count = 0
        for seed in range(12):
            for seat in m.crew:
                m.crew[seat] = "ok"
            m.status = FIGHTING
            blow = damage._Blow(world, random.Random(1000 * i + seed), "a1")
            shell = shot()
            damage._burst(blow, Impact(shell, at, [90.0, 0.0, 0.0], "ground"))
            count += bool(of(blow.events, "part"))
        hurt.append(count)
    return hurt


@pytest.mark.parametrize("turret", [0.0, 0.5, -0.37])
def test_a_shield_stops_every_burst_on_its_outer_side(turret):
    rng, half = random.Random(7), (0.9, 0.9, 0.45)
    on = [[half[0], rng.uniform(-0.88, 0.88), rng.uniform(-0.44, 0.44)] for _ in range(25)]
    assert sum(crew_hurt(GUN, on, turret)) == 0                     # right on the plate
    before = [[half[0] + rng.uniform(0.0, 1.5), rng.uniform(-0.3, 0.3), rng.uniform(-0.2, 0.1)] for _ in range(25)]
    assert sum(crew_hurt(GUN, before, turret)) == 0
    for side in (([-1.2, 0.0, 0.0], [-0.9, 0.5, 0.0]), ([0.0, 1.0, 0.0], [-0.4, -0.95, 0.0])):   # behind it, beside it
        assert min(crew_hurt(GUN, side, turret)) >= 6
    assert min(crew_hurt(GUN, [[half[0] + 0.1, 0.5, 1.6]], turret)) > 0        # and over its top


def test_the_walls_of_an_open_turret_stop_a_burst_as_far_as_they_are_thicker():
    walled = {**CAR, "armour": {"turret": {"front": 20, "side": 10, "rear": 10}, "hull": {}}}
    world = scene(design=walled)
    half = world.specs["b:Car"].turret_half
    around = [[half[0], 0.1, 0.0], [-half[0], 0.0, 0.1], [0.1, half[1], 0.0], [0.0, -half[1], -0.1],
              [half[0] + 0.5, 0.0, 0.0]]
    assert sum(crew_hurt(walled, around)) == 0
    assert crew_hurt(walled, [[0.0, 0.0, half[2] + 0.3]])[0] > 6                # it has no roof
    thin = copy.deepcopy(world)
    spec = thin.spec(thin.machines["b1"])
    spec.armour["turret"]["side"] = 3
    assert not damage._behind(spec, half, [0.1, half[1], 0.0], [0.04, 0.3, 0.0], 5.0)
    assert damage._behind(spec, half, [0.1, half[1], 0.0], [0.04, 0.3, 0.0], 2.9)


def test_only_the_upper_bodies_are_in_the_open_in_a_turret_without_a_roof():
    hurt = 0
    for seed in range(40):
        world = scene(design=CAR)
        world.catalog["small_arms"]["rocket"]["he"]["blast"] = 0.7
        m = world.machines["b1"]
        spec = world.spec(m)
        frame, centre, half = damage._box(spec, m, "turret")
        b = spec.turret["inside"]["gunner"]
        assert b[2] * half[2] < -0.25                               # the middle of the man is lower than the turret's
        at = add(centre, to_world(frame, [b[0] * half[0], b[1] * half[1], 0.5]))
        blow = damage._Blow(world, random.Random(seed), "a1")
        damage._burst(blow, Impact(shot(), at, [90.0, 0.0, 0.0], "ground"))
        hurt += bool(of(blow.events, "part"))
    assert 3 < hurt < 25                                            # 0.5 m off, not 0.8


def test_a_rocket_breaks_a_barrel_as_he_does():
    for odds, broken in (({"ap": 0.0, "he": 1.0}, True), ({"ap": 1.0, "he": 0.0}, False)):
        world = scene(design=HUNTER)
        world.catalog["hits"]["barrel"] = odds
        m = world.machines["b1"]
        events = strike(world, "left", "barrel", at=list(m.pos))
        assert of(events, "hit")[0]["result"] == "barrel" and (m.parts["barrel"] != "ok") == broken


def test_a_rocket_through_the_shield_hits_the_men_behind_it():
    hurt = 0
    for seed in range(20):
        world = scene(design=GUN, turned=FRONT)
        events = strike(world, "front", "turret", seed=seed)
        assert of(events, "hit")[0]["result"] == "through"
        hurt += any(e["part"] in ("gunner", "commander", "loader") for e in of(events, "part"))
    assert hurt > 10


def test_a_rocket_bursts_among_men():
    count, stress = 0, 0.0
    for seed in range(40):
        world = make_world([(ROCKETS, 300, 500, 0.0)], [(MEN, 500, 500, math.pi)], seed=seed)
        squad = world.squads["b1"]
        x, y = squad.at()
        shell = shot()
        count += len(of(smallarms.blast(world, Impact(shell, [x, y, 0.0], [90.0, 0.0, -9.0], "ground"),
                                        random.Random(seed)), "man", by="a1"))
        stress += squad.stress
        assert squad.hit_by == "a1"
        assert smallarms.blast(world, Impact(shell, [x, y, 0.0], [90.0, 0.0, -9.0], "gone"), random.Random(seed)) == []
    assert count > 10 and stress / 40 > 0.2


# -- when they fire -------------------------------------------------------------------------

def test_a_shot_is_a_kneeling_mans_and_told_in_full():
    world, seen = scene(seconds=1), []
    squad = world.squads["a1"]
    for _ in range(12):
        poses = [man.pose for man in squad.men]
        events = play(world, 1)
        for e in of(events, "shot", unit="a1"):
            seen.append(e)
            man = squad.men[e["man"] - 1]
            assert man.gun == "rocket" and man.pose == "kneel" and "kneel" in poses
            assert math.dist(e["pos"][:2], (man.x, man.y)) == pytest.approx(ROCKET["length"], abs=0.1)
    assert len(seen) >= 2 and squad.rockets == 8 - len(seen)
    assert set(seen[0]) == {"type", "t", "unit", "shell", "man", "ammo", "pos", "vel"} and seen[0]["ammo"] == "rocket"
    assert norm(seen[0]["vel"]) == pytest.approx(ROCKET["velocity"], abs=0.1)
    told = sim.known_events(seen, "a", {})
    assert len(told) == len(seen) and all("vel" not in e and "shell" not in e for e in told)
    assert sim.known_events(seen, "b", {"a1": {}}) == []


def test_aiming_and_loading_take_their_time():
    world = scene()
    squad = settle_men(world)
    times = {}
    start = world.t
    for e in of(launch(world, 24), "shot"):
        times.setdefault(e["man"], []).append(e["t"])
    assert len(times) == 2
    for man, shots in times.items():
        assert shots[0] >= start + ROCKET["aim_s"] - 0.11
        for one, two in zip(shots, shots[1:]):
            assert two - one == pytest.approx(ROCKET["reload"], abs=0.15)
    assert squad.rockets == 8 - sum(map(len, times.values()))


def test_they_fire_until_nothing_is_left_and_are_riflemen_then():
    world = scene()
    squad = settle_men(world)
    squad.rockets = 3
    assert len(of(launch(world, 40), "shot")) == 3 and squad.rockets == 0
    assert "tank" not in squad.mind and not rockets.carries(world, squad)
    assert not any("reload" in man.mind for man in squad.men)
    assert not foot.harms(world, squad, "b1") and foot.harms(scene(), scene().squads["a1"], "b1")


@pytest.mark.parametrize("why", ["pinned", "hold", "return", "far", "front", "runs", "blind", "house", "own tank",
                                 "own tank beside", "own men", "own men between"])
def test_when_no_rocket_flies(why):
    arena = field(houses=[(430, 500)]) if why == "house" else None
    world = scene({"far": 125.0, "front": 80.0}.get(why, 60.0), FRONT if why == "front" else SIDE, HUNTER, arena=arena,
                  own={"own tank": [(TANK, 430, 500, SIDE)], "own tank beside": [(TANK, 430, 503.4, 0.0)],
                       "own men": [(MEN, 458, 500, 0.0)], "own men between": [(MEN, 430, 500, 0.0)]}.get(why, ()))
    squad = settle_men(world)
    if why in ("house", "own tank", "own tank beside", "own men between"):
        for man in squad.men:                                       # straight behind it, all of them
            man.y, man.mind["to"] = 500.0 + 0.1 * man.team, [man.x, 500.0 + 0.1 * man.team]
    if why in ("hold", "return"):
        order(world, "a1", "hold", fire=why)
    if why == "blind":
        world.catalog["sight"]["base"] = 1

    def still():
        if why == "pinned":
            foot.strain(world, squad, 1.5, None, None)
            squad.men[0].state = "ok"
        if why == "runs":
            for man in squad.men:
                man.pose, man.vx = "run", 2.0
        if why in ("house", "own tank", "own tank beside", "own men between"):
            for man in squad.men:
                man.mind["looks"] = 1e9                             # nobody goes round the corner
        if why == "own men":
            for man in world.squads["a2"].men:
                man.pose = "lie"
        if why == "own men between":
            for man in world.squads["a2"].men:
                man.pose, man.x, man.y = "stand", 430.0, 500.0
    watch = still
    still()
    if why == "blind":
        world.known["a"] = {}
    events = launch(world, 1 if why == "runs" else 12, watch=watch)
    assert of(events, "shot") == [] and squad.rockets == 8
    if why == "return":
        squad.hit_at = world.t
        assert of(launch(world, 6), "shot")


def test_nobody_aims_lying_or_on_his_way():
    world = scene()
    squad = settle_men(world)
    launch(world, 1)
    man = gunners(world, squad)[0]
    note, i = {**squad.mind["tank"], "on": True}, squad.men.index(man)

    def aims(**how):
        for key, value in how.items():
            setattr(man, key, value)
        rockets._Gunners(world, squad, "rocket", random.Random(1), []).lay(i, man, note)
        return "lays" in man.mind
    man.mind["line"] = True
    assert aims(pose="kneel", vx=0.0, vy=0.0) and not aims(pose="lie") and not aims(pose="stand")
    assert aims(pose="kneel") and not aims(vx=2.0)


def test_mistakes_about_range_and_motion_move_the_aim():
    world = make_world([(ROCKETS, 100, 100, 0.0)])

    def way(wrong, vel=(0.0, 6.0, 0.0)):
        return rockets.solve(world, "rocket", [500.0, 500.0, 1.0], [580.0, 500.0, 1.0], list(vel), wrong)[1]
    right = way((0.0, 0.0))
    assert way((0.2, 0.0))[2] > right[2] > way((-0.2, 0.0))[2]
    assert way((0.0, 0.5))[1] > 1.3 * right[1] and way((0.0, -0.5))[1] < 0.7 * right[1]
    assert way((0.0, 0.5), (0.0, 0.0, 0.0))[1] == 0.0


def test_nobody_fires_into_a_fold_of_the_ground():
    fired = short = 0
    for seed, high in ((0, 1.2), (1, 1.2), (2, 1.3), (3, 1.3), (4, 1.3)):
        arena = field()
        for row in arena.heights:
            row[53] = high                                          # 24 m before them; they see over it
        world, rng = scene(40.0, arena=arena, seed=seed), random.Random(seed)
        settle_men(world)
        for _ in range(130):
            fired += len(of(launch(world, 0.1, rng), "shot"))
            for _ in range(6):
                short += len([hit for hit in physics.step(world, 1 / 60) if hit.what == "ground" and hit.pos[0] < 432])
    assert fired >= 10 and short <= 1


def test_they_wait_for_a_good_shot():
    def first(far, turned=SIDE, hit=False, vel=0.0, **rule):
        world = scene(far, turned, HUNTER)
        world.catalog["small_arms"]["rocket"].update(rule)
        world.catalog["squads"]["sight"]["size"] = 0.01             # nobody would find them
        squad = settle_men(world)
        world.machines["b1"].vel[0] = vel
        if hit:
            squad.hit_at = world.t
        start = world.t
        events = of(launch(world, 14), "shot")
        return round(events[0]["t"] - start, 1) if events else None
    worth = scene(100.0, SIDE, HUNTER)
    settle_men(worth)
    launch(worth, 1)
    much = worth.squads["a1"].mind["tank"]["odds"]
    assert ROCKET["fair"] < much
    good = {"good": much + 0.1, "wait_s": 1000.0}
    assert first(60) < 4 and first(100, **good) is None             # good, and not good enough
    assert first(100, hit=True, **good) < 4                         # they are found
    assert first(100, vel=3.0, **good) < 4 and first(100, vel=-3.0, **good) is None        # it leaves, or comes
    assert 8 < first(100, **{**good, "wait_s": 8.0}) < 13           # it just stands there
    assert first(100, hit=True, **{**good, "fair": much + 0.05}) is None


def test_whom_they_choose():
    def target(more, wanted=None, **kind):
        world = scene(70.0, more=more, **kind)
        if wanted:
            order(world, "a1", "hold", target=wanted)
        settle_men(world)
        launch(world, 1)
        return world.squads["a1"].mind["tank"]["at"]
    other = [(TANK, 440, 540, SIDE)]
    assert target(other) == "b2" and target(other, "b1") == "b1"    # nearer; the one it was told
    assert target([(GUN, 420, 515, SIDE)]) == "b1"                  # a tank before a gun, though that is nearer
    assert target([(GUN, 420, 530, SIDE)], turned=FRONT, design=HUNTER) == "b2"      # but not one that shows its front


def test_a_miss_that_they_see_makes_them_better():
    world = scene()
    squad = settle_men(world)
    shots = of(launch(world, 4), "shot")
    man = squad.men[shots[0]["man"] - 1]
    wrong = list(man.mind["errors"]["b1"]["wrong"])
    assert len(wrong) == 2 and all(wrong) and squad.mind["shots"][str(shots[0]["shell"])] == "b1"
    shell = next(s for s in world.shells if s.id == shots[0]["shell"])
    ground = Impact(shell, [500.0, 500.0, 0.0], [90.0, 0.0, -9.0], "ground")
    from frontlines.battle import crew
    away, struck = copy.deepcopy(world), copy.deepcopy(world)
    crew.splash(struck, Impact(shell, [460.0, 500.0, 1.0], [90.0, 0.0, -9.0], "machine", "b1", "hull", "left"))
    assert struck.squads["a1"].men[shots[0]["man"] - 1].mind["errors"]["b1"]["wrong"] == wrong      # that was no miss
    crew.splash(world, ground)
    assert man.mind["errors"]["b1"]["wrong"] == [w / 2 for w in wrong] and man.mind["errors"]["b1"]["misses"] == 1
    assert str(shell.id) not in squad.mind["shots"]
    away.known["a"]["b1"]["by"] = []                                # they do not see where it went
    crew.splash(away, ground)
    assert away.squads["a1"].men[shots[0]["man"] - 1].mind["errors"]["b1"]["misses"] == 0
    assert "under" not in world.machines["b1"].mind
    crew.splash(world, Impact(shot(), [455.0, 500.0, 0.0], [90.0, 0.0, -9.0], "ground"))
    assert world.machines["b1"].mind["under"] == world.t
    view = sim.view_of(world, "a")
    assert not any("errors" in m.mind for m in view.squads[0].men) and "errors" in man.mind


def test_a_side_is_not_told_which_unseen_squad_beat_it():
    kinds = {}
    for seed in range(8):
        world = scene(design=HUNTER, seed=seed)
        world.catalog["squads"]["sight"]["size"] = 0.01
        while world.outcome is None and world.t < 25:
            for e in play(world, 1):
                if e.get("by") == "a1":
                    kinds.setdefault(e["type"], []).append(e)
        assert "a1" not in world.known["b"] and "a1" not in json.dumps(sim.view_of(world, "b").machines[0].hit_by)
    assert set(kinds) >= {"hit", "part", "status"}
    for events in kinds.values():
        told = sim.known_events(events, "b", {})
        assert told and all(e["by"] is None for e in told)


def test_a_launch_is_seen_from_afar():
    world = scene()
    squad = settle_men(world)
    quiet = foot.shown(world, squad)
    squad.fired_at = world.t
    rifles = foot.shown(world, squad)
    assert rifles == pytest.approx(quiet * CATALOG["sight"]["fired"])
    squad.fired_at = -1000.0
    launch(world, 3)
    assert squad.mind["flash"] > 0 and foot.shown(world, squad) == pytest.approx(rifles * ROCKET["flash"])
    squad.fired_at = world.t
    world.tick += int(60 * ROCKET["flash_s"])
    squad.fired_at = world.t
    assert foot.shown(world, squad) == pytest.approx(rifles)


# -- the teams --------------------------------------------------------------------------------

def beside(squad, far=None):
    """The widest gap in a team of which both are up."""
    return max((math.dist((man.x, man.y), (rockets.mate(squad, man).x, rockets.mate(squad, man).y))
                for man in squad.up() if man.team and rockets.mate(squad, man).state != "down"), default=0.0)


def test_an_assistant_stays_beside_his_gunner():
    arena = field(woods=[(600, 540, 45)], houses=[(480, 505)])
    world = make_world([(ROCKETS, 400, 500, 0.0)], [(TANK, 900, 500, FRONT)], arena)
    squad, gaps = world.squads["a1"], []
    know(world, "a", "b1")
    order(world, "a1", "move", to=[600.0, 540.0], place="w0")
    run(world, 70, watch=lambda: gaps.append(beside(squad)))
    assert sorted(gaps)[int(0.95 * len(gaps))] < TEAM["near"] and max(gaps) < 8
    assert "go" not in squad.mind and beside(squad) < TEAM["apart"] + 0.3       # and in their places
    others = [man for man in squad.men if not man.team]
    for man in gunners(world, squad):
        assert all(math.dist((man.x, man.y), (o.x, o.y)) > 2.5 for o in others)
    for _ in range(40):                                             # pinned, and crawling out of it
        foot.strain(world, squad, 1.5, [1.0, 0.0, 0.0], "b1")
        run(world, 1)
        assert squad.pinned and beside(squad) < TEAM["near"]


def loaded_after(world, squad, change=lambda man, other: None, seconds=30):
    """Seconds from his first shot until a gunner has the next round in."""
    settle_men(world)
    shots = []
    while not shots:
        shots = of(launch(world, 0.1), "shot")
    man = squad.men[shots[0]["man"] - 1]
    squad.order["fire"] = "hold"
    change(man, rockets.mate(squad, man))
    start = world.t
    while "reload" in man.mind and world.t < start + seconds:
        launch(world, 0.1)
    return world.t - start


def test_a_man_alone_takes_longer_to_load():
    def alone(what):
        world = scene()

        def change(man, other):
            if what == "down":
                other.state = other.pose = "down"
            if what == "away":
                other.x -= 20.0
                other.mind["to"] = [other.x, other.y]
            if what == "hurt":
                man.state = "hurt"
        return loaded_after(world, world.squads["a1"], change)
    assert alone("") == pytest.approx(ROCKET["reload"], abs=0.2)
    for what in ("down", "away"):
        assert alone(what) == pytest.approx(TEAM["alone"] * ROCKET["reload"], abs=0.3), what
    assert alone("hurt") == pytest.approx(ROCKET["reload"] / ARMS["harm"]["hurt"], abs=0.3)
    world = scene()
    squad = world.squads["a1"]
    settle_men(world)
    man = gunners(world, squad)[0]
    man.mind["reload"], squad.pinned = 5.0, True                    # pinned men are no help to each other
    rockets.think(world, random.Random(1))
    assert man.mind["reload"] == pytest.approx(5.0 - 0.1 / TEAM["alone"])


def test_who_loads_does_not_fire_his_rifle():
    world = make_world([(ROCKETS, 400, 500, 0.0)], [(MEN, 480, 500, math.pi)], catalog=catalog(1))
    squad = settle_men(world)
    assert all(foot.can_fire(man) for man in squad.men)

    def firing():
        return len(smallarms._squad_fires(world, squad).guns)
    assert firing() == 4                                            # not the two with launchers
    man = gunners(world, squad)[0]
    man.mind["reload"] = 4.0
    assert firing() == 3 and [m for m in squad.men if rockets.loads(world, squad, m)] == [rockets.mate(squad, man)]
    man.state = man.pose = "down"
    assert firing() == 4
    squad.men = [m for m in squad.men if m.gun == "rocket"]
    assert smallarms._squad_fires(world, squad) is None


def test_an_assistant_takes_the_weapon_over():
    world = scene()
    squad = settle_men(world)
    order(world, "a1", "hold", fire="hold")
    man = gunners(world, squad)[0]
    other, i = rockets.mate(squad, man), squad.men.index(man)
    man.mind["reload"] = 7.0
    man.state = man.pose = "down"
    assert rockets.carries(world, squad)
    start = world.t
    events = launch(world, TEAM["takes_s"] - 0.2)
    assert not of(events, "takes") and other.gun == "rifle"
    foot.strain(world, squad, 1.5, None, None)                      # not while pinned
    assert not of(launch(world, 3), "takes") and squad.pinned
    squad.stress = 0.0
    squad.pinned = False
    squad.mind.pop("pinned", None)
    events = of(launch(world, 0.3), "takes")
    t, pos = events[0]["t"], events[0]["pos"]
    assert events == [{"type": "takes", "t": t, "unit": "a1", "man": squad.men.index(other) + 1, "from": i + 1,
                       "gun": "rocket", "pos": pos}] and t > start + TEAM["takes_s"]
    assert (other.gun, man.gun) == ("rocket", "rifle") and 6.0 < other.mind["reload"] <= 7.0 and "reload" not in man.mind
    assert sim.known_events(events, "a", {}) == events and sim.known_events(events, "b", {}) == []
    order(world, "a1", "hold", fire="free")
    assert squad.men.index(other) + 1 in {e["man"] for e in of(launch(world, 25), "shot")}


def test_an_assistant_goes_to_where_his_gunner_fell():
    world = scene()
    squad = settle_men(world)
    order(world, "a1", "hold", fire="hold")
    man = gunners(world, squad)[0]
    other = rockets.mate(squad, man)
    other.y += 20.0
    other.mind["to"] = [other.x, other.y]
    man.state = man.pose = "down"
    assert not of(launch(world, TEAM["takes_s"] + 1), "takes") and of(launch(world, 12), "takes")


def test_a_weapon_that_falls_on_the_way_is_taken_along():
    world = make_world([(ROCKETS, 300, 500, 0.0)], [(TANK, 900, 100, FRONT)])
    order(world, "a1", "move", to=[600.0, 500.0])
    launch(world, 8)
    squad = world.squads["a1"]
    man = gunners(world, squad)[0]
    other = rockets.mate(squad, man)
    man.state = man.pose = "down"
    assert "go" in squad.mind and of(launch(world, 8), "takes") and other.gun == "rocket"
    launch(world, 25)
    assert math.dist((other.x, other.y), squad.at()) < 25           # and he catches up


def test_a_pinned_assistant_crawls_to_a_fallen_gunner():
    world = scene()
    squad = settle_men(world)
    man = gunners(world, squad)[0]
    other = rockets.mate(squad, man)
    other.y += 7.0
    other.mind["to"] = [other.x, other.y]
    man.state = man.pose = "down"
    for _ in range(15):
        foot.strain(world, squad, 1.5, None, None)
        run(world, 1)
        assert squad.pinned
    assert math.dist((man.x, man.y), (other.x, other.y)) < TEAM["near"]


def test_a_weapon_is_lost_with_both_men():
    world = scene()
    squad = settle_men(world)
    order(world, "a1", "hold", fire="hold")
    one, two = gunners(world, squad)
    other = rockets.mate(squad, one)
    other.state = other.pose = "down"
    launch(world, 5)
    assert rockets.carries(world, squad) and one.gun == "rocket"
    one.state = one.pose = "down"
    assert not of(launch(world, 8), "takes") and gunners(world, squad) == [two]
    two.state = two.pose = "down"
    last = rockets.mate(squad, two)
    assert rockets.carries(world, squad)
    last.state = last.pose = "down"
    assert not rockets.carries(world, squad) and squad.rockets == 8


@pytest.mark.parametrize("when", ["loading", "taking over", "shots in the air"])
def test_a_fight_with_rockets_goes_on_the_same_from_any_state(when):
    def begin():
        world = scene(70.0, seconds=1, design=HUNTER, seed=4)
        tell(world, "b1", "hold")
        return world

    whole, saved, seen = begin(), begin(), False
    for number in range(24):
        if when == "taking over" and number == 6:
            for world in (whole, saved):
                man = gunners(world, world.squads["a1"])[0]
                man.state = man.pose = "down"
                world.squads["a1"].order["fire"] = "hold"
        one, two = sim.play_round(whole, {}), sim.play_round(saved, {})
        assert (one.events, one.frames, one.men) == (two.events, two.frames, two.men), number
        assert json.dumps(whole.to_dict(), sort_keys=True) == json.dumps(saved.to_dict(), sort_keys=True), number
        squad = saved.squads["a1"]
        seen |= {"loading": any(0 < man.mind.get("reload", 0) < 9 for man in squad.men),
                 "taking over": any(man.mind.get("takes", 0) > 0 for man in squad.men),
                 "shots in the air": any(shell.ammo == "rocket" for shell in saved.shells)}[when]
        saved = again(saved)
        if whole.outcome is not None:
            break
    assert seen


# -- where they go ------------------------------------------------------------------------------

def test_a_wood_is_held_from_its_edge():
    world = make_world([(ROCKETS, 300, 500, 0.0)], arena=field(woods=[(420, 500, 60)], hill=(560.0, 500.0)))
    order(world, "a1", "move", to=[420.0, 500.0], place="w0")
    run(world, 60)
    squad = world.squads["a1"]
    assert all(world.arena.in_wood(man.x, man.y) for man in squad.men)
    for man in gunners(world, squad):
        eye = [man.x, man.y, 1.0]
        assert sight.clear_line(world, eye, [man.x + 70, man.y + (500 - man.y) / 2, 1.2]), (man.x, man.y)


def test_gunners_get_the_places_with_a_view():
    """A ridge hides the enemy, so only the ground before the wood tells where to lie; and behind
    a house there are few places with a view."""
    arena = field(woods=[(420, 500, 60)])
    for row in arena.heights:
        row[80] = row[81] = 30.0
    seen = []
    for seed in range(4):
        world = make_world([(ROCKETS, 430, 500, 0.0)], [(TANK, 900, 500, FRONT)], arena, seed)
        boss = leader(world, False)
        x, y = boss.overlook(430.0, 500.0, 40.0)
        boss.post(x, y)
        marks = boss.ground(x, y, boss.threat())
        assert len(marks) >= 3
        seen += [boss.overlooks(*man.mind["to"], marks) / len(marks) for man in gunners(world, world.squads["a1"])]
    assert min(seen) > 0.4 and sum(seen) / len(seen) > 0.7

    views = {True: 0, False: 0}
    for seed in range(8):
        world = make_world([(ROCKETS, 440, 500, 0.0)], [(TANK, 520, 500, SIDE)], field(houses=[(455, 500)]), seed)
        boss = leader(world)
        boss.post(440.0, 500.0)
        for man in world.squads["a1"].men:
            if man.gun == "rocket" or not man.team:
                views[man.gun == "rocket"] += boss.overlooks(*man.mind["to"], boss.ground(440.0, 500.0, boss.threat()))
    assert views[True] > views[False] + 3


def test_riflemen_lie_while_a_gunner_kneels_to_shoot():
    world = make_world([(ROCKETS, 380, 500, 0.0)], [(TANK, 470, 500, SIDE)], field(woods=[(380, 500, 40)]))
    order(world, "a1", "hold")
    squad = settle_men(world, 12)
    assert any(man.pose == "kneel" for man in squad.men if not rockets.works(world, man))      # in cover, nothing to do
    while not rockets.shoots(world, squad):
        launch(world, 0.1)
        assert world.t < 40
    launch(world, 1)
    assert {man.pose for man in squad.men if not rockets.works(world, man)} == {"lie"}


def leader(world, seen=True):
    squad = world.squads["a1"]
    know(world, "a", "b1")
    m = world.machines["b1"]
    world.known["a"]["b1"].update(seen=seen, vel=list(m.vel))
    boss = foot._Leader(world, squad, random.Random(1), [])
    boss.solid, boss.moving, boss.others = boss.look_round()
    return boss


def lair(world, bad=()):
    """Where a squad would fire at b1 from, whether it could from there, and how many metres of the
    way there b1 would see it."""
    boss = leader(world)
    to = boss.aim_at("b1")
    watch = stalk.eyes(boss, "b1", to)
    x, y, fires = stalk.lair(boss, "b1", list(bad), to, watch)
    points = stalk.way(boss, (x, y), watch, world.catalog["squads"]["stalk"]["watched"])
    return x, y, fires, stalk.shown(world, points, watch)[0]


def test_the_way_to_a_tank_leads_through_cover_to_its_side():
    woods = [(620, 560, 45), (540, 640, 45), (440, 640, 50), (380, 560, 40)]
    world = make_world([(ROCKETS, 380, 560, 0.0)], [(HUNTER, 650, 480, FRONT)], field(woods=woods), catalog=catalog(1))
    order(world, "a1", "attack", target="b1")
    x, y, fires, metres = lair(world)
    m = world.machines["b1"]
    assert world.arena.in_wood(x, y) and 40 < math.dist((x, y), m.pos[:2]) < ROCKET["reach"]
    assert rockets.odds(world, [x, y, 1.0], m) > 0.4                # not before its front
    assert fires and metres < 40
    events = run(world, 150, lambda events: rockets.shoots(world, world.squads["a1"]))
    assert not of(events, "stuck") and math.dist(world.squads["a1"].at(), m.pos[:2]) < ROCKET["reach"] + 10


def test_a_side_is_better_than_a_front_and_a_line_is_needed():
    def goal(turned, woods, **more):
        world = make_world([(ROCKETS, 400, 500, 0.0)], [(HUNTER, 640, 500, turned)], field(woods=woods, **more))
        return lair(world)[:2], world, leader(world)
    ahead, aside = (575, 500, 30), (640, 575, 30)
    way = [(400, 500, 40), (470, 520, 45), (540, 550, 45), (590, 590, 45)]
    (x, y), world, boss = goal(FRONT, [ahead, aside, *way])
    assert rockets.odds(world, [x, y, 1.0], world.machines["b1"]) > 0.4 and y > 530
    (x, y), world, boss = goal(SIDE, [ahead, aside, *way])
    at = [x, y, 1.0]
    assert math.dist((x, y), (640, 500)) < ROCKET["reach"] and sight.clear_line(world, at, boss.aim_at("b1"), ("b1",))


def test_a_place_with_a_hidden_way_is_worth_a_walk():
    woods, found = [(560, 550, 25), (440, 640, 60), (530, 680, 50), (620, 660, 60), (690, 600, 40)], []
    for times in (SQUADS["stalk"]["watched"], 1.0):
        world = make_world([(ROCKETS, 430, 500, 0.0)], [(HUNTER, 640, 500, SIDE)], field(woods=woods), catalog=catalog(30))
        world.catalog["squads"]["stalk"]["watched"] = times
        found.append(lair(world))
    assert found[0][2] and found[0][3] < 16 and found[1][3] > 40
    assert math.dist(found[0][:2], found[1][:2]) > 20


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def test_a_place_with_a_very_long_way_round_is_not_to_be_had():
    found = []
    for spare in (SQUADS["stalk"]["spare"], 0.0):
        world = make_world([(ROCKETS, 530, 500, 0.0)], [(HUNTER, 640, 500, FRONT)],
                           field(woods=[(530, 500, 25), (640, 600, 35)]), catalog=catalog(1))
        world.catalog["squads"]["stalk"]["spare"] = spare
        x, y, *_ = lair(world)
        boss = leader(world)
        way = length(stalk.way(boss, (x, y), stalk.eyes(boss), 20.0))
        found.append((x, y))
        assert way <= stalk.farthest(boss, math.dist((x, y), boss.mid))
    assert math.dist(found[0], (530, 500)) > 100 and way < 60       # 364 m for 120 is just allowed, but not without


@pytest.mark.parametrize("action", ["move", "cover", "retreat"])
def test_no_march_is_a_very_long_way_round(action):
    world = make_world([(ROCKETS, 480, 540, 0.0)], [(HUNTER, 640, 540, SIDE)], catalog=catalog(1))
    world.catalog["squads"]["stalk"].update(passing=60.0, detour=1.2, spare=20.0)
    order(world, "a1", action, to=[800.0, 540.0])
    boss = leader(world)
    boss.march((800.0, 540.0), action)
    assert length(stalk.way(boss, (800.0, 540.0), stalk.eyes(boss), 60.0)) > 450
    assert length(world.squads["a1"].mind["go"]["route"]) < 1.2 * 320 + 20


@pytest.mark.parametrize("again", [False, True])
def test_a_place_whose_way_has_become_very_long_is_given_up(again):
    world = make_world([(ROCKETS, 480, 540, 0.0)], [(HUNTER, 640, 540, SIDE)], catalog=catalog(1))
    world.catalog["squads"]["stalk"].update(watched=60.0, detour=1.2, spare=20.0)
    boss = leader(world)
    far, note = [800.0, 540.0], {"at": "b1", "x": 640.0, "y": 540.0, "bad": [], "t": 0.0, "line": 0.0, "lost": 0,
                                 "way": [0.0, 0.0]}
    boss.mind["hunt"] = note
    if again:
        boss.march_on({"goal": far, "why": "hunt"})
    else:
        world.catalog["squads"]["stalk"]["sneak"] = 1000.0          # a moment to run
        boss.mind.pop("go", None)
        boss.mind["post"] = {"t": 0.0, "x": 480.0, "y": 540.0, "hide": False}
        note["dash"] = {"to": far, "m": 1.0, "since": 0.0}
        stalk.hunt(boss, "b1")
    go = boss.mind.get("go")
    assert "dash" not in note or note["dash"]["to"] != far
    assert go is None or (go["goal"] != far and not stalk.too_long(boss, go["route"]))


def test_a_way_is_hidden_from_where_the_target_is_thought_to_be():
    world = make_world([(ROCKETS, 400, 500, 0.0)], [(HUNTER, 640, 500, SIDE)], catalog=catalog(1))
    boss = leader(world)
    (x, y, *_), (tx, ty, *_) = stalk.eyes(boss)[0], stalk.eyes(boss, "b1", (720.0, 580.0))[0]
    assert (x, y, tx, ty) == (640, 500, 720, 580)
    boss.mind["hunt"] = {"at": "b1", "x": 640.0, "y": 500.0, "bad": [], "t": 0.0, "line": 0.0, "lost": 4,
                         "way": [0.0, 1.0]}
    goal = (640.0, 460.0)                                           # in sight from the old place, not from 140 m on
    routes = [boss.way(goal, "hunt")]
    boss.mind["hunt"]["lost"] = 0
    routes.append(boss.way(goal, "hunt"))
    assert length(routes[0]) < 0.9 * length(routes[1])


def test_two_squads_do_not_pick_the_same_place():
    woods = [(560, 550, 25), (440, 640, 60), (530, 680, 50), (620, 660, 60), (690, 600, 40)]
    world = make_world([(ROCKETS, 430, 500, 0.0), (ROCKETS, 300, 300, 0.0)], [(HUNTER, 640, 500, SIDE)],
                       field(woods=woods), catalog=catalog(1))
    alone = lair(world)[:2]
    world.squads["a2"].mind["go"] = {"goal": list(alone)}
    assert math.dist(lair(world)[:2], alone) >= 24
    world.catalog["squads"]["stalk"]["mates"] = 0.0
    assert lair(world)[:2] == alone


def test_a_near_place_before_the_front_is_worth_less_than_one_at_the_side():
    woods = [(400, 500, 40), (470, 500, 40), (540, 500, 40), (590, 590, 40), (530, 570, 40)]
    for turned, aside in ((FRONT, True), (SIDE, False)):
        world = make_world([(ROCKETS, 540, 500, 0.0)], [(HUNTER, 640, 500, turned)], field(woods=woods))
        x, y, fires, _ = lair(world)
        assert fires and (y > 540) == aside and rockets.odds(world, [x, y, 1.0], world.machines["b1"]) > 0.4


def test_a_lair_has_a_line_and_is_not_deep_in_a_wood():
    for woods, houses in (([(400, 560, 60), (500, 590, 60), (600, 610, 80)], ()),
                          ([(400, 560, 60), (500, 590, 60), (590, 600, 40)], [(600, 560), (610, 565), (590, 555)])):
        world = make_world([(ROCKETS, 400, 540, 0.0)], [(HUNTER, 640, 500, FRONT)], field(woods=woods, houses=houses))
        boss = leader(world)
        x, y, *_ = lair(world)
        at, target = [x, y, 1.0], boss.aim_at("b1")
        assert math.dist((x, y), target[:2]) < ROCKET["reach"] and sight.clear_line(world, at, target, ("b1",))
        assert sight.wood_between(world.arena, at, target) < 30


def test_a_line_to_nothing_but_the_front_is_no_line():
    world = scene(70.0, FRONT, HUNTER)
    squad = settle_men(world)
    launch(world, 1)
    boss = leader(world)
    assert squad.mind["tank"]["odds"] < ROCKET["fair"] and not boss.has_line("b1")
    world = scene(70.0, SIDE, HUNTER)
    settle_men(world)
    launch(world, 1)
    assert leader(world).has_line("b1")


def test_a_place_before_the_front_of_a_tank_is_left_again():
    woods = [(500, 500, 60), (560, 590, 50), (640, 600, 50)]
    world = make_world([(ROCKETS, 545, 500, 0.0)], [(HUNTER, 640, 500, FRONT)], field(woods=woods), catalog=catalog(1))
    world.catalog["squads"]["sight"]["size"] = 0.01                 # nobody finds them
    order(world, "a1", "attack", target="b1")
    squad = world.squads["a1"]
    settle_men(world, 1)
    events = launch(world, 90)
    m = world.machines["b1"]
    assert of(events, "shot") and rockets.odds(world, [*squad.at(), 1.0], m) > 0.4


def hunts(turned=SIDE, arena=None, at=(400, 500), seconds=0, **more):
    """A squad sent at a tank that stands 240 m off on open ground, and what it noted."""
    world = make_world([(ROCKETS, *at, 0.0)], [(HUNTER, 640, 500, turned)], arena, catalog=catalog(1), **more)
    know(world, "a", "b1")
    order(world, "a1", "attack", target="b1")
    return world, world.squads["a1"], run(world, seconds)


@pytest.mark.parametrize("pose", ["run", "lie"])
@pytest.mark.parametrize("ground", ["open", "wood", "deep wood", "house", "crest"])
def test_a_way_is_in_sight_where_sight_makes_men_out(ground, pose):
    woods = {"wood": [(480, 500, 30)], "deep wood": [(600, 500, 70)]}.get(ground, [])
    arena, seen = field(woods=woods, houses=[(560, 500)] if ground == "house" else []), {}
    if ground == "crest":                                                   # at x = 576, 4 m high
        for row in arena.heights:
            row[71] = row[72] = row[73] = 4.0
    for x in range(460, 625, 8):
        world = make_world([(ROCKETS, x, 500, 0.0)], [(HUNTER, 640, 500, SIDE)], arena)
        for man in world.squads["a1"].men:
            man.x, man.y, man.pose = float(x), 500.0, pose
        watch = stalk.eyes(leader(world))
        world.known["b"].clear()
        sight.update(world)
        seen[x] = ("a1" in world.known["b"], stalk.looks(world, watch[0], x, 500.0, pose == "lie"))
    truth, thought = [x for x in seen if seen[x][0]], [x for x in seen if seen[x][1]]
    assert truth and set(truth) <= set(thought) and len(thought) <= len(truth) + 2        # a little careful, no more


@pytest.mark.parametrize("sneak", [16.0, 60.0])     # nobody could ever cross that, and they might if it looked away
def test_who_cannot_cross_waits_in_the_last_cover(sneak):
    world, squad, _ = hunts(FRONT)
    world.catalog["squads"]["stalk"].update(sneak=sneak, dares=0.0)
    events = run(world, 60)
    far = math.dist(squad.at(), (640, 500))
    assert 150 < far < 205 and ("dash" in squad.mind["hunt"]) == (sneak == 60)      # as near as they are not seen
    assert "go" not in squad.mind and not of(events, "spotted", unit="a1") and not of(events, "stuck")
    places = [man.mind["to"] for man in squad.men]
    assert squad.mind["post"]["hide"] == (sneak == 60) and "done" not in squad.mind and "told" in squad.mind
    run(world, 60)                                                          # it looks again and stays where it is
    assert [man.mind["to"] for man in squad.men] == places and squad.mind["hunt"]["t"] > 60


def test_who_has_waited_for_long_goes_all_the_same():
    began = {}
    for stands in (1.0, 2.0):
        world, squad, _ = hunts(FRONT)
        world.catalog["squads"]["stalk"].update(stands=stands, dares=500.0)
        run(world, 1)
        assert "still" in squad.mind
        while "still" in squad.mind and world.t < 300:
            run(world, 1)
        began[stands] = world.t
        assert squad.mind["go"]["why"] == "hunt" and math.dist(squad.mind["go"]["goal"], (640, 500)) < ROCKET["far"]
    assert SQUADS["stalk"]["look_s"] < began[2.0] < began[1.0] - 10


def test_men_dare_more_the_longer_they_wait():
    world = scene(120.0, FRONT, HUNTER)
    world.tick = 12000                                              # 200 seconds
    boss, rule = leader(world), SQUADS["stalk"]
    first = stalk.longest(boss, "b1", 0.0)
    boss.mind["still"] = 200.0 - rule["look_s"]
    assert stalk.longest(boss, "b1", 0.0) == first
    boss.mind["still"] -= 5.0
    assert abs(stalk.longest(boss, "b1", 0.0) - first - 5 * rule["bolder"] * rule["stands"]) < 1e-9
    boss.mind["still"] = 0.0
    assert stalk.longest(boss, "b1", 0.0) == first + rule["dares"]
    boss.mind["still"] = 195.0 - rule["look_s"]
    boss.known["b1"]["vel"] = [6.0, 0.0, 0.0]                       # sooner if it stands
    assert abs(stalk.longest(boss, "b1", 0.0) - first - 5 * rule["bolder"]) < 1e-9


@pytest.mark.parametrize("hits", [False, True])
def test_patience_begins_anew_with_a_dash_or_a_target_before_them(hits):
    world = make_world([(ROCKETS, 480, 540, 0.0)], [(HUNTER, 640, 540, SIDE)], catalog=catalog(1))
    boss = leader(world)
    boss.mind.update(still=0.0, post={"t": 0.0, "x": 480.0, "y": 540.0, "hide": False},
                     hunt={"at": "b1", "x": 640.0, "y": 540.0, "bad": [], "t": 0.0, "line": 0.0, "lost": 0,
                           "way": [0.0, 0.0]})
    boss.mind.pop("go", None)
    if hits:
        boss.mind["tank"] = {"at": "b1", "odds": 0.9}
        world.squads["a1"].men[0].mind["line"] = True
    else:
        boss.mind["hunt"]["dash"] = {"to": [560.0, 540.0], "m": 1.0, "since": 0.0}
    stalk.hunt(boss, "b1")
    assert "still" not in boss.mind and ("go" in boss.mind) != hits


def test_the_same_order_again_does_not_begin_the_hunt_anew():
    world, squad, _ = hunts(FRONT)
    run(world, 40)
    assert "go" not in squad.mind and "still" in squad.mind         # it waits
    note, still = copy.deepcopy(squad.mind["hunt"]), squad.mind["still"]
    foot.new_order(squad, copy.deepcopy(squad.order))
    assert squad.mind["hunt"] == note and squad.mind["still"] == still
    foot.new_order(squad, {**squad.order, "target": "b9"})
    assert "hunt" not in squad.mind and squad.mind["still"] == still       # another target, the same patience
    foot.new_order(squad, {"action": "move", "to": [400.0, 500.0]})
    assert "still" not in squad.mind


def test_who_cannot_cross_and_lies_in_the_open_goes_to_cover():
    arena = field(woods=[(480, 500, 30), (540, 560, 20)])
    world, squad, _ = hunts(FRONT, arena, (540, 500))
    world.catalog["squads"]["stalk"].update(sneak=0.0, guess=0.0)
    world.catalog["small_arms"]["turret_mg"]["react_s"] = 0.0
    boss = leader(world)
    boss.hunt("b1")
    go, watch = squad.mind["go"], stalk.eyes(boss)
    assert go["why"] == "wait" and not any(stalk.looks(world, eye, *go["goal"], True) for eye in watch)


def test_nobody_runs_after_a_tank_that_drives():
    world = make_world([(ROCKETS, 400, 500, 0.0)], [(HUNTER, 640, 500, SIDE)], field(woods=[(500, 540, 30)]))
    world.machines["b1"].vel[1] = 6.0
    x, y, *_ = lair(world)
    assert math.dist((x, y), (400, 500)) <= SQUADS["stalk"]["walk"] + 5


@pytest.mark.parametrize("turret,metres,seen,waited,runs", [
    (0.0, 12, True, 0, True), (0.0, 30, True, 99, False), (2.4, 30, True, 0, True), (-2.4, 30, True, 0, True),
    (2.4, 90, True, 99, False), (0.0, 30, False, 1, False), (0.0, 30, False, 99, True), (0.0, 90, False, 99, False)])
def test_a_squad_runs_when_the_turret_points_elsewhere(turret, metres, seen, waited, runs):
    world = scene(120.0, FRONT, HUNTER)
    world.tick, world.machines["b1"].turret = 12000, turret                 # 200 seconds
    boss = leader(world, seen)
    dash = {"to": [440.0, 500.0], "m": metres, "since": 200.0 - waited}
    assert stalk.may_run(boss, "b1", dash) == runs
    world.squads["a1"].stress = 0.6
    assert not stalk.may_run(boss, "b1", dash)


def test_a_squad_in_its_last_cover_runs_when_the_turret_turns_away():
    world, squad, _ = hunts(FRONT, field(woods=[(540, 600, 30), (640, 590, 30)]), (540, 600))
    order(world, "a1", "hold")
    settle_men(world)
    order(world, "a1", "attack", target="b1")
    squad.mind["hunt"] = {"at": "b1", "x": 640.0, "y": 500.0, "bad": [], "t": world.t, "line": world.t, "lost": 0,
                          "way": [0.0, 0.0], "dash": {"to": [620.0, 590.0], "m": 40.0, "since": world.t}}
    leader(world).hunt("b1")
    assert "dash" in squad.mind["hunt"] and "go" not in squad.mind
    world.machines["b1"].turret = -2.8
    leader(world).hunt("b1")
    assert "dash" not in squad.mind["hunt"] and squad.mind["go"]["why"] == "hunt"
    assert math.dist(squad.mind["go"]["goal"], (620, 590)) < 5


def shot_at(squad, world):
    squad.stress, squad.hit_at, squad.hit_from = 0.5, world.t, [1.0, 0.0, 0.0]


@pytest.mark.parametrize("left,back", [(16, False), (60, True)])
def test_who_is_nearly_across_runs_on(left, back):
    world, squad, _ = hunts(arena=field(woods=[(640, 610, 35)]), at=(605 - left, 610))
    boss = leader(world)
    boss.march((640.0, 615.0), "hunt")
    squad.mind["go"]["s"] = 0.0
    shot_at(squad, world)
    assert boss.falls_back() == back


def test_who_fell_back_goes_on_another_way(monkeypatch):
    monkeypatch.setattr(stalk, "goes_on", lambda boss: False)
    woods = [(575, 560, 30), (575, 440, 30), (500, 580, 40), (500, 420, 40), (430, 500, 40)]
    world, squad, _ = hunts(FRONT, field(woods=woods), (430, 500), seconds=2)
    boss = leader(world)
    goal = squad.mind["go"]["goal"]
    shot_at(squad, world)
    assert boss.falls_back() and squad.mind["hunt"]["bad"] == [goal]
    squad.hit_at = -1000.0
    run(world, 60)
    other = lair(world, squad.mind["hunt"]["bad"])[:2]
    assert "away" not in squad.mind and math.dist(other, goal) > 25
    assert math.dist(squad.at(), (430, 500)) > 40 and math.dist(squad.at(), goal) > 25


def test_nobody_waits_for_a_tank_that_has_left():
    woods = [(500, 500, 40), (560, 540, 40), (590, 590, 40), (660, 600, 30), (740, 590, 40)]
    world, squad, _ = hunts(SIDE, field(woods=woods), (500, 500))
    world.machines["b1"].pos[:2] = 1000.0, 40.0                             # they remember it at (640, 500)
    run(world, 90)
    note = squad.mind["hunt"]
    boss = leader(world)
    world.known["a"]["b1"]["pos"][:2] = 640.0, 500.0
    assert note["lost"] > 0 and math.dist(note["way"], (0, 0)) == pytest.approx(1)
    assert stalk.target(boss, "b1", note)[0] > 660                          # it looks for it further on


@pytest.mark.parametrize("turned", [FRONT, SIDE])
def test_an_attack_goes_on_the_same_from_any_state(turned):
    def begin():
        world, _, _ = hunts(turned, field(woods=[(520, 500, 25), (585, 540, 25)]), (470, 500))
        tell(world, "b1", "hold")
        return world

    whole, saved, dashes = begin(), begin(), 0
    for number in range(45):
        one, two = sim.play_round(whole, {}), sim.play_round(saved, {})
        assert (one.events, one.frames, one.men) == (two.events, two.frames, two.men), number
        assert json.dumps(whole.to_dict(), sort_keys=True) == json.dumps(saved.to_dict(), sort_keys=True), number
        dashes += "dash" in saved.squads["a1"].mind.get("hunt", {})
        saved = again(saved)
        if whole.outcome is not None:
            break
    assert "hunt" in saved.squads["a1"].mind


def test_rockets_go_for_a_tank_that_they_meet_and_rifles_do_not():
    for design, want in ((ROCKETS, "b1"), (MEN, None)):
        world = make_world([(design, 400, 500, 0.0)], [(TANK, 480, 500, SIDE)])
        order(world, "a1", "attack", to=[800.0, 500.0])
        sight.update(world)
        assert foot._Leader(world, world.squads["a1"], random.Random(1), []).quarry() == want


def test_a_squad_on_the_way_stops_for_a_shot_and_goes_on():
    world = make_world([(ROCKETS, 400, 500, 0.0)], [(TANK, 520, 540, SIDE)], catalog=catalog(1))
    order(world, "a1", "move", to=[700.0, 500.0])
    squad, stood = world.squads["a1"], []
    launch(world, 1)
    go = squad.mind["go"]
    events = launch(world, 24, watch=lambda: stood.append((rockets.shoots(world, squad), [m.pose for m in squad.men])))
    assert of(events, "shot") and squad.mind["go"] is go and go["tries"] == 0       # not stuck: it shoots
    late = [poses for one, (on, poses) in zip([False] * 4 + [on for on, _ in stood], stood) if on and one]
    assert late and all(poses.count("kneel") >= 1 and "run" not in poses for poses in late[4:])
    world.machines["b1"].status = "abandoned"
    x = squad.at()[0]
    launch(world, 12)
    assert squad.at()[0] > x + 15


@pytest.mark.parametrize("action,stops", [("move", True), ("retreat", False), ("cover", False)])
def test_who_goes_back_or_to_cover_does_not_stop_for_a_shot(action, stops):
    world = make_world([(ROCKETS, 400, 500, 0.0)], [(TANK, 460, 500, SIDE)], catalog=catalog(1))
    settle_men(world)
    launch(world, 1)
    squad = world.squads["a1"]
    assert rockets.shoots(world, squad)                             # it could
    order(world, "a1", action, to=[300.0, 500.0])
    events = launch(world, 8)
    assert (squad.at()[0] > 390) == stops and bool(of(events, "shot")) == stops


def test_a_shot_that_is_ready_comes_before_falling_back():
    world = scene()
    squad = settle_men(world)
    launch(world, 1)
    foot.strain(world, squad, 0.5, (1.0, 0.0, 0.0), None)

    def back():
        boss = foot._Leader(world, squad, random.Random(1), [])
        boss.shoots = rockets.shoots(world, squad)
        return boss.falls_back()
    assert rockets.shoots(world, squad) and rockets.ready(squad) and not copy.deepcopy(back)()
    for man in gunners(world, squad):                               # both are gone: now they are only found
        man.mind["reload"] = 9.0
    assert back() and squad.mind["go"]["why"] == "away"


def test_a_gunner_without_a_line_goes_to_where_he_has_one():
    world = scene(60.0, arena=field(houses=[(408, 500)]))
    squad = settle_men(world)
    for man in squad.men:                                           # all in the shadow of the house
        man.x, man.y = 397.0 - 0.8 * squad.men.index(man), 500.0
        man.mind["to"] = [man.x, man.y]
    man = gunners(world, squad)[0]
    squad.men[0].y = squad.men[0].mind["to"][1] = 512.0             # but for the leader
    assert not sight.clear_line(world, [man.x, man.y, 1.0], [460.0, 500.0, 1.5], ("b1",))
    assert of(launch(world, 15), "shot") and beside(squad) < TEAM["near"]


# -- what a side knows of them ---------------------------------------------------------------------

def test_a_squads_kind_is_known_and_feared():
    world = make_world([(TANK, 400, 500, 0.0)], [(ROCKETS, 450, 500, FRONT), (MEN, 450, 540, FRONT)])
    assert rockets.spots(world, "a") == []
    sight.update(world)
    assert [world.known["a"][uid]["weapon"] for uid in ("b1", "b2")] == ["rockets", "rifles"]
    x, y = world.squads["b1"].at()
    assert rockets.spots(world, "a") == [("b1", x, y)] and rockets.spots(world, "b") == []
    world.tick += 60 * int(ARMS["chase"]["forget_s"] + 1)
    assert rockets.spots(world, "a") == []
    world.known["a"]["b1"]["t"] = world.t
    del world.known["a"]["b1"]["weapon"]                            # as in a battle saved in stage 1
    assert rockets.spots(world, "a") == []


# -- a hole in the tests of stage 1 -------------------------------------------------------------------

def test_a_squad_that_was_pinned_is_not_taken_for_stuck():
    world = make_world([(MEN, 200, 500, 0.0)], [(TANK, 900, 500, 3.14)])
    squad = world.squads["a1"]
    order(world, "a1", "move", to=[600.0, 500.0])
    run(world, 10)
    go = squad.mind["go"]
    run(world, 5, lambda events: go["mark"][1] > world.t - 0.15)    # it has got nowhere since it last counted
    begun = world.t
    foot.strain(world, squad, 1.5, None, None)
    events = run(world, 40, lambda events: any(e["type"] == "pinned" and e["state"] == "off" for e in events))
    assert events[-1]["state"] == "off" and world.t - begun > SQUADS["move"]["stuck_s"]
    run(world, 1)
    assert squad.mind["go"] is go and go["tries"] == 0              # not planned anew, let alone given up


def test_a_gunner_goes_where_he_has_a_line_however_long_he_has_been_in_his_place(monkeypatch):
    """The note of when he last got on, left from the way to his place, made him give up at the first step."""
    sent = got = 0
    for seed in range(5):
        world = make_world([(ROCKETS, 500, 500, 0.0)], [(TANK, 560, 500, 3.14)], field(houses=[(520, 500)]), seed)
        order(world, "a1", "hold", face=[900.0, 500.0])
        run(world, 40)
        know(world, "a", "b1")
        squad = world.squads["a1"]
        squad.mind["tank"] = {"at": "b1", "since": 0.0, "odds": 1.0, "on": False}
        leader = foot._Leader(world, squad, random.Random(1), [])
        leader.solid, leader.moving, leader.others = leader.look_round()
        for man in squad.men:
            man.mind.pop("line", None)
        before = [(man, list(man.mind["to"])) for man in gunners(world, squad)]
        leader.line_up()
        there = [(man, list(man.mind["to"])) for man, to in before if man.mind["to"] != to]
        with monkeypatch.context() as patch:
            patch.setattr(foot._Leader, "line_up", lambda self: None)
            run(world, 8)
        sent += len(there)
        got += sum(math.hypot(man.x - x, man.y - y) < 0.3 for man, (x, y) in there)
    assert sent >= 5 and got == sent
