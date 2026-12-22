"""battle/damage.py: armour, what a shell hits inside, fires, seats and bailing
out (battle contracts section 6). Rates are checked in wide bands, so that tuning
battle.json does not break them; the rules are checked exactly."""

import json
import math
import random

import pytest

from frontlines.battle import damage, maths, physics
from frontlines.battle.model import (ABANDONED, CREW, DESTROYED, FIGHTING, Arena, Bump, Impact,
                                     Machine, Shell, World)
from frontlines.battle.parts import load_catalog, make_spec


def armour(front, side, rear):
    return {part: {"front": front, "side": side, "rear": rear} for part in ("hull", "turret")}


DESIGNS = {
    "light": {"hull": "light", "engine": "e200", "tracks": "standard", "turret": "small",
              "gun": "37", "armour": armour(30, 15, 15)},
    "medium": {"hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium",
               "gun": "75l", "armour": armour(50, 30, 20)},
    "heavy": {"hull": "heavy", "engine": "e500", "tracks": "wide", "turret": "large",
              "gun": "88", "armour": armour(80, 50, 40)},
    "mount": {"hull": "mount", "turret": "shield", "gun": "75l",
              "armour": {"turret": {"front": 15}}},
}
ARENA = Arena(1, "Flat", 1024.0, 8.0, 129, [[0.0] * 129 for _ in range(129)],
              [], [], [], {}, {}, [])
CATALOG = load_catalog()
FACES = ("front", "rear", "left", "right", "top", "bottom")


def make_world(*names, catalog=CATALOG):
    """a1, then b2, b3 ..., 100 m apart along x, all facing east."""
    world = World(1, catalog, ARENA, {}, {})
    for i, name in enumerate(names):
        side = "a" if i == 0 else "b"
        spec, bad = make_spec(catalog, {"name": name, **DESIGNS[name]})
        assert spec, bad
        world.specs[f"{side}:{name}"] = spec
        uid = f"{side}{i + 1}"
        world.machines[uid] = Machine(
            uid, side, f"{side}:{name}", [100.0 * i + 100, 500.0, 1.0], [1.0, 0.0, 0.0, 0.0],
            parts={p: "ok" for p in spec.parts}, crew={s: "ok" for s in spec.seats},
            ammo=dict(spec.ammo))
    return world


def strike(world, m, box, face, at=(0.0, 0.0), gun="75l", ammo="ap", path=None, speed=1.0):
    """An Impact on a face of a box; ``at`` is where on it, as shares of its two
    half sizes in x, y, z order; ``path`` is in the box's frame, straight on by default."""
    axis, sign = {"front": (0, 1), "rear": (0, -1), "left": (1, 1), "right": (1, -1),
                  "top": (2, 1), "bottom": (2, -1)}[face]
    _, centre, frame, half = next(b for b in physics.boxes(world, m) if b[0] == box)
    share = list(at)
    share.insert(axis, sign)
    if path is None:
        path = [0.0, 0.0, 0.0]
        path[axis] = -sign
    entry = world.catalog["guns"][gun]
    muzzle = float(entry["velocity"] if ammo == "ap" else entry["he"]["velocity"])
    way = maths.unit(maths.to_world(frame, path))
    pos = maths.add(centre, maths.to_world(frame, [share[i] * half[i] for i in range(3)]))
    vel = maths.scale(way, muzzle * speed)
    shell = Shell(world.next_shell, "a1", ammo, gun, list(pos), list(vel), muzzle, age=0.5)
    world.next_shell += 1
    return Impact(shell, pos, vel, "machine", m.id, box, face)


def results(events):
    return [e["result"] for e in events if e["type"] == "hit"]


# -- armour ------------------------------------------------------------------------

def odds(gun, mm, degrees, distance, ammo="ap"):
    return damage.plate_odds(CATALOG, CATALOG["guns"][gun], ammo, distance, mm,
                             math.cos(math.radians(degrees)))[2]


def test_decay_is_the_exponential():
    for i in range(300):
        assert damage._decay(i / 100) == pytest.approx(math.exp(-i / 100), rel=1e-9)


@pytest.mark.parametrize("gun", list(CATALOG["guns"]))
@pytest.mark.parametrize("ammo", ["ap", "he"])
def test_more_angle_thickness_or_distance_never_helps(gun, ammo):
    thick, angles, far = range(5, 201, 15), range(0, 90, 5), range(0, 1500, 150)
    grid = {(mm, a, d): odds(gun, mm, a, d, ammo) for mm in thick for a in angles for d in far}
    for (mm, a, d), here in grid.items():
        assert 0 <= here <= 1
        for more in ((mm + 15, a, d), (mm, a + 5, d), (mm, a, d + 150)):
            assert grid.get(more, 0) <= here + 1e-12


def test_guns_against_plates():
    assert odds("75l", 80, 45, 500) < 0.5
    assert odds("75l", 40, 0, 500) > 0.99
    for distance in (0, 100, 500):
        assert odds("37", 80, 40, distance) == 0
    assert odds("20", 15, 0, 300) == 1 and odds("20", 50, 0, 100) == 0
    assert odds("88", 80, 45, 500) > odds("75l", 80, 45, 500) > odds("50", 80, 45, 500) - 1e-9


def through_rate(world, uid, n=400, **shot):
    rng, passed = random.Random(5), 0
    for _ in range(n):
        world = make_world(*[m.spec.split(":")[1] for m in world.machines.values()])
        m = world.machines[uid]
        world.specs[m.spec].armour["hull"].update(front=80, side=40)
        passed += "through" in results(damage.hit(world, strike(world, m, **shot), rng))
    return passed / n


def test_hits_agree_with_the_odds():
    left = damage._decay(CATALOG["guns"]["75l"]["drag"] * 500)
    world = make_world("medium", "medium")
    front = through_rate(world, "b2", box="hull", face="front", speed=left)
    side = through_rate(world, "b2", box="hull", face="left", speed=left)
    assert front == pytest.approx(odds("75l", 80, 45, 500), abs=0.08) and front < 0.5
    assert side > 0.97
    assert through_rate(world, "b2", box="hull", face="front", gun="37") == 0


def test_chance():
    world = make_world("medium", "medium")
    a, b = world.machines["a1"], world.machines["b2"]
    b.rot = maths.quat_axis([0.0, 0.0, 1.0], math.pi)           # facing a1
    last = 1.0
    for distance in range(50, 1500, 50):
        b.pos[0] = a.pos[0] + distance
        now = damage.chance(world, a, b, "ap")
        assert 0 <= now <= last
        last = now
    b.pos[0] = a.pos[0] + 700
    front = damage.chance(world, a, b, "ap")
    world.specs[b.spec].armour["hull"]["front"] = world.specs[b.spec].armour["turret"]["front"] = 200
    assert damage.chance(world, a, b, "ap") == 0 < front
    b.rot = maths.quat_axis([0.0, 0.0, 1.0], math.pi / 2)       # its flank to a1
    assert damage.chance(world, a, b, "ap") > 0.9
    assert damage.chance(world, a, b, "he") == 0


def test_ricochet_flies_on_and_misses_the_same_machine():
    rng, bounced, mirrored = random.Random(2), 0, 0
    for i in range(600):
        world = make_world("medium", ("light", "medium", "heavy")[i % 3])
        m = world.machines["b2"]
        m.turret = rng.uniform(-3, 3)
        box, face = ("hull", "turret")[i % 2], ("front", "left", "rear", "top")[i % 4]
        axis = {"front": 0, "rear": 0, "left": 1, "top": 2}[face]
        path = [rng.uniform(-1, 1) for _ in range(3)]
        path[axis] = 0.2 if face == "rear" else -0.2
        impact = strike(world, m, box, face, [rng.uniform(-1, 1), rng.uniform(-1, 1)],
                        gun="20", path=path)
        got = results(damage.hit(world, impact, rng))
        assert len(world.shells) == got.count("ricochet")
        if not world.shells:
            continue
        bounced += 1
        shell = world.shells[0]
        assert shell.bounced and shell.by == "a1" and shell.id == impact.shell.id + 1
        assert maths.norm(shell.vel) == pytest.approx(0.4 * maths.norm(impact.vel))
        frame = next(b for b in physics.boxes(world, m) if b[0] == box)[2]
        sign = -1 if face == "rear" else 1
        assert sign * maths.dot(shell.vel, frame[axis]) > 0     # away from the plate it struck
        came = -maths.dot(maths.unit(impact.vel), frame[axis])
        if face == "top" and came > 0.12:                       # no slope there: out as it came in
            assert maths.dot(maths.unit(shell.vel), frame[axis]) == pytest.approx(came, abs=1e-6)
            mirrored += 1
        end = maths.add(shell.pos, maths.scale(maths.unit(shell.vel), 30))
        found = physics.ray_boxes(world, shell.pos, end)
        assert found is None or found[1] != m.id
        world.shells.clear()                                    # nor does it bounce twice
        again = strike(world, m, box, face, gun="20", path=path)
        again.shell.bounced = True
        assert "ricochet" not in results(damage.hit(world, again, rng)) and not world.shells
    assert bounced > 200 and mirrored > 20


def test_overmatch_never_bounces():
    assert damage.ricochet_odds(CATALOG, 75, 24, 0.05) == 0
    assert damage.ricochet_odds(CATALOG, 75, 26, 0.05) == 1
    assert damage.ricochet_odds(CATALOG, 75, 80, math.cos(math.radians(59))) == 0
    assert damage.ricochet_odds(CATALOG, 75, 80, math.cos(math.radians(67.5))) \
        == pytest.approx(0.5)


# -- where it enters decides what breaks ---------------------------------------------

FITTING = {"light": "37", "medium": "75l", "heavy": "88"}


def broken_by(name, n=300, turn=0.0, **shot):
    """How often each part changes when this shot gets through, and explosions."""
    count, passed, rng = {}, 0, random.Random(9)
    for _ in range(n):
        world = make_world("medium", name)
        m = world.machines["b2"]
        m.turret = turn
        events = damage.hit(world, strike(world, m, gun=FITTING[name], **shot), rng)
        if "through" in results(events):
            passed += 1
            for what in {e.get("part", e["type"]) for e in events}:
                count[what] = count.get(what, 0) + 1
    assert passed > n / 2
    return {what: times / passed for what, times in count.items()}


@pytest.mark.parametrize("name", ["light", "medium", "heavy"])
def test_the_entry_point_decides(name):
    driver = CATALOG["hulls"][name]["inside"]["driver"]
    front = broken_by(name, box="hull", face="front", at=(driver[1], 0.0))
    other = broken_by(name, box="hull", face="front", at=(-driver[1], 0.0))
    assert front["driver"] > 0.9 and other.get("driver", 0) < front["driver"] - 0.1
    rear = broken_by(name, box="hull", face="rear")
    assert rear["engine"] > 0.9 and rear.get("driver", 0) < 0.6
    ammo = CATALOG["hulls"][name]["inside"]["ammo"]
    side = broken_by(name, box="hull", face="right", at=(ammo[0], ammo[2]))
    assert side["ammo"] > 0.5 or side["explode"] > 0.5
    assert 0.1 < side["explode"] < 0.95


def test_the_turret_turns_with_its_crew():
    """The gunner sits on the turret's left wherever the turret points."""
    for turn in (0.0, 1.5, -2.5):
        gunner = broken_by("medium", turn=turn, box="turret", face="left", at=(0.2, 0.0))
        assert gunner["gunner"] > 0.9


def test_an_open_mount():
    world = make_world("medium", "mount")
    m = world.machines["b2"]
    impact = strike(world, m, "turret", "left", at=(0.1, 0.0), gun="20")
    events = damage.hit(world, impact, random.Random(1))
    assert events[0]["armour"] == 0 and events[0]["result"] == "through"
    assert {e["part"] for e in events if e["type"] == "part"} <= {"gunner", "breech", "loader"}


# -- the outside --------------------------------------------------------------------

def test_track_hits_immobilise_without_killing():
    rng, broken, n = random.Random(4), 0, 400
    for _ in range(n):
        world = make_world("medium", "heavy")
        m = world.machines["b2"]
        events = damage.hit(world, strike(world, m, "track_l", "front"), rng)
        assert results(events) == ["track"] and m.status == FIGHTING
        broken += m.parts["track_l"] == "out"
        assert damage.can_move(m) == (m.parts["track_l"] != "out") and damage.can_shoot(m)
        assert set(m.crew.values()) == {"ok"}
    assert broken / n == pytest.approx(CATALOG["tracks"]["wide"]["break"], abs=0.08)


def test_through_a_track_into_the_side():
    world = make_world("medium", "medium")
    m = world.machines["b2"]
    events = damage.hit(world, strike(world, m, "track_r", "right", at=(0.0, 0.8)), random.Random(1))
    assert results(events) == ["track", "through"]
    first, second = [e for e in events if e["type"] == "hit"]
    assert second["box"] == "hull" and second["face"] == "right" and second["armour"] == 30
    assert first["pen"] - second["pen"] == pytest.approx(CATALOG["track"]["absorb"], abs=0.11)
    low = damage.hit(world, strike(world, m, "track_r", "right", at=(0.0, -0.8)), random.Random(1))
    assert results(low) == ["track"]                            # under the hull's floor


def test_barrel_and_ring_disarm():
    rng, out, n = random.Random(4), 0, 300
    for _ in range(n):
        world = make_world("medium", "medium")
        m = world.machines["b2"]
        events = damage.hit(world, strike(world, m, "barrel", "left"), rng)
        assert results(events) == ["barrel"] and m.status == FIGHTING and damage.can_move(m)
        out += m.parts["barrel"] == "out"
        assert damage.can_shoot(m) == (m.parts["barrel"] != "out")
    assert 0.25 < out / n < 0.7
    ring = broken_by("medium", box="turret", face="left", at=(0.0, -0.95))
    assert ring["ring"] > 0.8


def test_he_bursts_near_a_mount_and_a_tank():
    def burst(name, x, y=0.0, gun="75l", what="ground", n=300):
        rng, lost, tracks = random.Random(8), 0, 0
        for _ in range(n):
            world = make_world("medium", name)
            m = world.machines["b2"]
            pos = [m.pos[0] + x, m.pos[1] + y, m.pos[2]]
            shell = Shell(1, "a1", "he", gun, pos, [500.0, 0.0, 0.0], 560.0)
            events = damage.hit(world, Impact(shell, pos, shell.vel, what), rng)
            assert all(e["by"] == "a1" for e in events if e["type"] == "part")
            lost += any(state != "ok" for state in m.crew.values())
            tracks += not damage.can_move(m)
        return lost / n, tracks / n

    near, mid, far = (burst("mount", -d)[0] for d in (2, 5, 9))
    assert near > mid > far == 0 and near > 0.6
    assert burst("mount", 5)[0] < mid / 2                       # behind the shield
    assert burst("mount", -2, what="gone")[0] == 0
    assert burst("mount", -2, what="house")[0] == near
    crew, tracks = burst("medium", 0, 2.5)
    assert crew == 0 and 0 < tracks < 0.6
    assert burst("medium", 0, 12)[1] == 0


# -- time -----------------------------------------------------------------------------

def seconds(world, n, rng=None):
    events = []
    for _ in range(n):
        world.tick += 60
        events += damage.burn(world, rng or random.Random(1))
    return events


def test_seats_are_filled_after_a_while():
    world = make_world("medium", "medium", "light", "mount")
    m = world.machines["b2"]
    m.crew["driver"] = m.crew["gunner"] = "lost"
    seconds(world, 1)
    assert m.swap == {"seat": "driver", "from": "loader", "at": 9.0}
    seconds(world, 7)
    assert m.crew["driver"] == "lost"
    events = seconds(world, 1)
    assert [(e["part"], e["state"]) for e in events] == [("loader", "lost"), ("driver", "ok")]
    assert m.swap["seat"] == "gunner" and m.swap["from"] == "commander"
    seconds(world, 8)
    assert m.crew == {"driver": "ok", "commander": "lost", "gunner": "ok", "loader": "lost"}
    assert not m.swap and m.status == FIGHTING

    light = world.machines["b3"]                                # two men: the gun comes first
    light.crew["driver"] = "lost"
    seconds(world, 1)
    assert not light.swap
    light.parts["breech"] = "out"                               # unless it is of no use
    seconds(world, 1)
    assert light.swap["seat"] == "driver" and light.swap["from"] == "commander"

    m.crew["gunner"], m.parts["track_l"] = "lost", "out"        # nothing left to drive
    seconds(world, 1)
    assert m.swap == {} or m.swap["seat"] == "gunner"


def test_bailing_out():
    def left(change, name="medium", wait=1):
        world = make_world("medium", name)
        m = world.machines["b2"]
        change(m)
        events = [e for e in seconds(world, wait) if e["type"] == "status"]
        assert (m.status == FIGHTING) == (not events)
        return events[0]["reason"] if events else None

    def parts(*names):
        return lambda m: m.parts.update({name: "out" for name in names})

    def dry(m):
        m.ammo, m.loaded = {"ap": 0, "he": 0}, None

    def lying(m):
        m.rot = maths.quat_axis([1.0, 0.0, 0.0], math.radians(80))

    assert left(parts("engine")) is None and left(parts("breech")) is None
    assert left(parts("engine", "breech")) == "cannot move or fire"
    assert left(parts("track_l", "barrel")) == "cannot move or fire"
    assert left(parts("barrel"), "mount") == "cannot fire"
    assert left(dry) is None and left(dry, "mount") == "cannot fire"
    assert left(lambda m: m.crew.update(driver="lost", gunner="lost")) is None
    assert left(lambda m: m.crew.update(driver="lost", gunner="lost", loader="lost")) \
        == "one crew member left"
    assert left(lambda m: m.crew.update(driver="lost"), "light") is None
    assert left(lambda m: m.crew.update(driver="lost", commander="lost"), "light") == "crew lost"
    assert left(lying, wait=9) is None and left(lying, wait=10) == "turned over"
    assert left(lambda m: setattr(m, "rot", maths.quat_axis([1.0, 0.0, 0.0], 1.2)), wait=20) is None


def test_fire():
    rng, ends = random.Random(6), {"out": 0, ABANDONED: 0, DESTROYED: 0}
    for _ in range(300):
        world = make_world("medium", "medium")
        m = world.machines["b2"]
        m.fire = 1 / 60
        for _ in range(60):
            world.tick += 60
            events = damage.burn(world, rng)
            if m.fire == 0:
                assert {"type": "fire", "t": world.t, "unit": "b2", "state": "out"} in events
                ends["out"] += 1
                break
            if m.status != FIGHTING:
                ends[m.status] += 1
                break
    assert all(times > 5 for times in ends.values()), ends


def test_who_hit_it_and_from_where():
    world = make_world("medium", "medium")
    m = world.machines["b2"]                                    # it faces east, away from a1
    damage.hit(world, strike(world, m, "hull", "rear"), random.Random(1))
    assert m.hit_by == "a1" and m.hit_from == pytest.approx([-1.0, 0.0, 0.0]) and m.hit_at == world.t


def test_each_plate_has_its_own_slope():
    for face, angle in (("front", 45), ("left", 10), ("right", 10), ("rear", 20), ("top", 0)):
        world = make_world("medium", "medium")
        shot = strike(world, world.machines["b2"], "hull", face, gun="20")
        told = next(e for e in damage.hit(world, shot, random.Random(1)) if e["type"] == "hit")
        assert told["angle"] == pytest.approx(angle, abs=0.2), face


def test_a_fire_is_credited_to_who_hit_it():
    world = make_world("medium", "medium")
    m = world.machines["b2"]
    m.hit_by, m.fire = "a1", 60.0
    ends = [e for e in damage.burn(world, random.Random(1)) if e["type"] == "status"]
    assert len(ends) == 1 and ends[0]["by"] == "a1"


def test_an_explosion_takes_everything():
    world = make_world("medium", "medium")
    m = world.machines["b2"]
    m.drive = 1.0
    blow = damage._Blow(world, random.Random(1), "a1")
    blow.explode(m)
    assert m.status == DESTROYED and m.turret_off and m.drive == 0 and m.fire > 0
    assert set(m.crew.values()) == {"lost"}
    assert [e["type"] for e in blow.events] == ["explode", "fire", "status"]
    assert blow.events[0]["turret"][2] > 0
    rng = random.Random(2)
    for _ in range(200):                                        # only once
        events = damage.hit(world, strike(world, m, "hull", "right", at=(0.1, -0.4)), rng)
        events += seconds(world, 1, rng)
        assert not {"explode", "status"} & {e["type"] for e in events}


# -- ramming ----------------------------------------------------------------------------

def test_ram():
    def rate(a, b, speed, n=500):
        rng, hurt = random.Random(3), [0, 0]
        for _ in range(n):
            world = make_world(a, b)
            pos = [150.0, 501.0, 1.0]
            events = damage.ram(world, Bump("a1", "b2", pos, speed), rng)
            if speed > 3:
                assert events[0] == {"type": "ram", "t": 0.0, "units": ["a1", "b2"],
                                     "speed": speed, "pos": pos}
            for i, m in enumerate(world.machines.values()):
                hurt[i] += m.parts["track_l"] == "out"
                assert m.parts["track_r"] == "ok"
        return [h / n for h in hurt]

    assert rate("light", "heavy", 2.9) == [0, 0]
    slow, fast = rate("light", "heavy", 5.0), rate("light", "heavy", 9.0)
    assert slow[0] < fast[0] and fast[1] < fast[0]              # the lighter comes off worse
    world = make_world("medium")
    events = damage.ram(world, Bump("a1", None, [103.0, 500.0, 1.0], 12.0), random.Random(3))
    assert events[0]["units"] == ["a1"] and all(e.get("by") is None for e in events)


# -- all of it together ---------------------------------------------------------------

def random_impact(world, rng, catalog):
    m = world.machines[rng.choice(list(world.machines))]
    if rng.random() < 0.15:
        gun = rng.choice(list(catalog["guns"]))
        pos = maths.add(m.pos, [rng.uniform(-6, 6), rng.uniform(-6, 6), 0.0])
        shell = Shell(world.next_shell, "a1", rng.choice(["ap", "he"]), gun, pos,
                      [300.0, 0.0, -20.0], 700.0)
        world.next_shell += 1
        return Impact(shell, pos, shell.vel, rng.choice(["ground", "house", "gone"]))
    box = rng.choice([b[0] for b in physics.boxes(world, m)])
    path = [rng.uniform(-1, 1) for _ in range(3)]
    if rng.random() < 0.1:
        path = [0.0, 0.0, 0.0]
        path[rng.randrange(3)] = rng.choice([-1.0, 1.0])
    axis = max(range(3), key=lambda i: abs(path[i]) * rng.random() + (path[i] != 0))
    face = damage._face(axis, path)
    impact = strike(world, m, box, face, [rng.uniform(-1, 1), rng.uniform(-1, 1)],
                    rng.choice(list(catalog["guns"])), rng.choice(["ap", "ap", "he"]), path,
                    rng.uniform(0.05, 1.05))
    impact.shell.bounced = rng.random() < 0.1
    return impact


def snapshot(world):
    return {m.id: (m.status, dict(m.parts), dict(m.crew)) for m in world.machines.values()}


def play(seed, steps=60):
    rng = random.Random(seed)
    world = make_world("medium", "light", "medium", "heavy", "mount")
    for m in world.machines.values():
        m.rot = maths.quat_unit([rng.uniform(-1, 1) for _ in range(4)] if rng.random() < 0.3
                                else maths.quat_axis([0.0, 0.0, 1.0], rng.uniform(-3, 3)))
        m.turret = rng.uniform(-3.1, 3.1)
        m.gun = rng.uniform(-0.1, 0.3)
    log, ladder = [], {"ok": 0, "damaged": 1, "hurt": 1, "out": 2, "lost": 2}
    for _ in range(steps):
        world.tick += 20
        before, kind = snapshot(world), rng.random()
        if kind < 0.6:
            events = damage.hit(world, random_impact(world, rng, CATALOG), rng)
        elif kind < 0.7:
            a, b = rng.sample(list(world.machines), 2)
            events = damage.ram(world, Bump(a, rng.choice([b, None]), list(world.machines[a].pos),
                                            rng.uniform(0, 25)), rng)
        else:
            events = damage.burn(world, rng)
        filled = {(e["unit"], e["part"]) for e in events if e["type"] == "part"
                  and kind >= 0.7 and e["part"] in CREW and e["state"] != "lost"
                  and before[e["unit"]][2][e["part"]] == "lost"}
        for uid, (status, parts, crew) in snapshot(world).items():
            order = (FIGHTING, ABANDONED, DESTROYED)
            assert order.index(status) >= order.index(before[uid][0])
            for part in parts:
                assert ladder[parts[part]] >= ladder[before[uid][1][part]]
            for seat in crew:
                assert ladder[crew[seat]] >= ladder[before[uid][2][seat]] or (uid, seat) in filled
            if before[uid][0] == DESTROYED or (before[uid][0] == status == ABANDONED):
                assert crew == before[uid][2]
        log += events
    return log, world


def test_fuzz():
    kinds = set()
    for seed in range(150):
        log, world = play(seed)
        json.dumps(world.to_dict(), allow_nan=False)
        json.dumps(log, allow_nan=False)
        kinds |= {e["type"] for e in log} | set(results(log))
    assert kinds == {"hit", "part", "fire", "explode", "status", "ram", "through", "stopped",
                     "ricochet", "track", "barrel", "blast"}


def test_the_same_dice_give_the_same_events():
    for seed in range(10):
        (log, world), (again, twin) = play(seed), play(seed)
        assert json.dumps(log) == json.dumps(again) and world.to_dict() == twin.to_dict()


KEYS = {
    "hit": {"shell", "unit", "by", "pos", "box", "face", "angle", "armour", "effective", "pen",
            "result"},
    "part": {"unit", "part", "state", "by"}, "fire": {"unit", "state"},
    "explode": {"unit", "pos", "turret"}, "status": {"unit", "status", "reason", "by"},
    "ram": {"units", "speed", "pos"},
}


def test_events_have_the_keys_of_the_contract():
    for seed in range(20):
        for event in play(seed)[0]:
            more = {"next", "vel"} if event.get("result") == "ricochet" else set()
            assert set(event) == KEYS[event["type"]] | {"type", "t"} | more


# -- rates ------------------------------------------------------------------------------

def knock_outs(name, gun, n):
    """Penetrating hits from all round on fresh machines, each followed by half a
    minute: the share knocked out, exploded, burning and immobile after the first."""
    rng, tally = random.Random(11), {"out": 0, "explode": 0, "fire": 0, "stuck": 0}
    done = 0
    while done < n:
        world = make_world("medium", name)
        m = world.machines["b2"]
        box = "hull" if rng.random() < 0.6 else "turret"
        face = rng.choice(["front", "left", "right", "rear"])
        axis = 0 if face in ("front", "rear") else 1
        path = [rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), -0.02]
        path[axis] = 1.0 if face in ("rear", "right") else -1.0
        events = damage.hit(world, strike(world, m, box, face, [rng.uniform(-1, 1),
                            rng.uniform(-1, 1)], gun, path=path), rng)
        if "through" not in results(events):
            continue
        done += 1
        events += seconds(world, 30, rng)
        kinds = {e["type"] for e in events}
        tally["out"] += m.status != FIGHTING
        tally["explode"] += "explode" in kinds
        tally["fire"] += "fire" in kinds
        tally["stuck"] += m.status == FIGHTING and not damage.can_move(m)
    return {key: times / n for key, times in tally.items()}


def test_rates_are_believable():
    medium = knock_outs("medium", "75l", 800)
    assert 0.08 < medium["out"] < 0.75, medium
    assert 0.04 < medium["explode"] < 0.35, medium
    assert 0.10 < medium["fire"] < 0.65, medium
    assert 0.03 < medium["stuck"] < 0.4, medium
    assert knock_outs("medium", "20", 800)["out"] < medium["out"]


def test_a_shell_that_meets_a_turret_just_blown_off_has_its_end():
    world = make_world("medium", "medium")
    m = world.machines["b2"]
    shot = strike(world, m, "turret", "front")
    m.turret_off = True
    events = damage.hit(world, shot, random.Random(1))
    assert [(e["type"], e["what"], e["shell"]) for e in events] == [("impact", "gone", shot.shell.id)]
    assert m.hit_by is None
