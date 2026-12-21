"""Machines and shells move believably, never blow up, and give the same bits
after a battle is saved and loaded (battle contracts section 5)."""

import json
import math
import random
import time

import pytest

from frontlines.battle import maths, physics
from frontlines.battle.arena import generate_arena
from frontlines.battle.model import DT, Arena, Bump, Machine, World
from frontlines.battle.parts import load_catalog, make_spec

CATALOG = load_catalog()
G = CATALOG["physics"]["gravity"]


def _design(hull, engine, tracks, turret, gun, front, side):
    plates = {"front": front, "side": side, "rear": side}
    return {"name": hull, "hull": hull, "engine": engine, "tracks": tracks, "turret": turret,
            "gun": gun, "armour": {"hull": plates, "turret": plates}}


def _specs():
    designs = {
        "medium": _design("medium", "e300", "standard", "medium", "75l", 50, 25),      # about 25 t
        "light": _design("light", "e200", "narrow", "small", "37", 20, 10),
        "heavy": _design("heavy", "e500", "wide", "large", "88", 100, 60),
        "mount": {"name": "mount", "hull": "mount", "turret": "shield", "gun": "75l",
                  "armour": {"turret": {"front": 15}}},
    }
    out = {}
    for name, design in designs.items():
        spec, rejections = make_spec(CATALOG, design)
        assert spec is not None, rejections
        out[name] = spec
    return out


SPECS = _specs()
TANKS = ("light", "medium", "heavy")


def make_arena(ground=lambda x, y: 0.0, houses=()):
    heights = [[float(ground(i * 8.0, j * 8.0)) for i in range(129)] for j in range(129)]
    return Arena(0, "test", 1024.0, 8.0, 129, heights, [], [], list(houses), {},
                 {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [])


FLAT = make_arena()


def make_world(arena=FLAT, *machines):
    """A world with machines given as (spec, x, y, heading), all on side a."""
    world = World(1, CATALOG, arena, SPECS, {})
    for entry in machines:
        put(world, *entry)
    return world


def put(world, kind, x, y, heading=0.0):
    spec = SPECS[kind]
    pos, rot = physics.rest_pose(world, spec, x, y, heading)
    uid = f"a{len(world.machines) + 1}"
    machine = Machine(uid, "a", kind, pos, rot, parts={p: "ok" for p in spec.parts},
                      crew={s: "ok" for s in spec.seats})
    world.machines[uid] = machine
    return machine


def one(kind, arena=FLAT, heading=0.0, x=500.0, y=500.0):
    world = make_world(arena, (kind, x, y, heading))
    return world, world.machines["a1"]


def run(world, seconds):
    out = []
    for _ in range(round(seconds * 60)):
        out += physics.step(world, DT)
        world.tick += 1
    return out


def drive(machine, ahead=1.0, steer=0.0):
    machine.drive, machine.steer, machine.brake = ahead, steer, 0.0


def speed(machine):
    return maths.norm(machine.vel)


def forward(machine):
    return maths.axes(machine.rot)[0]


def upright(machine):
    return maths.axes(machine.rot)[2][2]


def yaw(machine):
    f = forward(machine)
    return maths.atan2(f[1], f[0])


def energy(world, machine):
    """Metres of height the machine's energy is worth, springs included."""
    spec, body, frame = world.spec(machine), physics._body(world, world.spec(machine)), maths.axes(machine.rot)
    total = spec.mass * (maths.dot(machine.vel, machine.vel) / 2 + G * machine.pos[2])
    for i in range(3):
        total += spec.inertia[i] * machine.spin[i] * machine.spin[i] / 2
    for x, y in body.contacts:
        p = maths.add(machine.pos, maths.to_world(frame, (x, y, body.low)))
        n = world.arena.normal(p[0], p[1])
        depth = (world.arena.height(p[0], p[1]) - p[2]) * n[2]
        if depth > 0:
            fade = max(0.0, min(1.0, (maths.dot(n, frame[2]) - 0.3) / 0.4))
            past = max(0.0, min(depth, 2 * body.travel) - body.travel)
            total += fade * (body.k * depth * depth + body.stop * past * past) / 2
    return total / (spec.mass * G)


def lowest(world, machine):
    """How far the lowest corner of the hull is above the ground."""
    body, frame = physics._body(world, world.spec(machine)), maths.axes(machine.rot)
    out = 99.0
    for corner in body.points:
        p = maths.add(machine.pos, maths.to_world(frame, corner))
        out = min(out, p[2] - world.arena.height(p[0], p[1]))
    return out


# -- standing still ------------------------------------------------------------------

@pytest.mark.parametrize("slope", [0.0, 0.3])
@pytest.mark.parametrize("kind", TANKS)
def test_a_parked_machine_stays_put(kind, slope):
    arena = make_arena(lambda x, y: slope * x)
    for heading in (0.0, 0.8, math.pi / 2):
        world, m = one(kind, arena, heading)
        start, fastest = list(m.pos), 0.0
        for _ in range(3600):
            physics.step(world, DT)
            fastest = max(fastest, speed(m))
        assert maths.norm(maths.sub(m.pos, start)) < 0.03
        assert fastest < 0.03
        assert speed(m) == 0.0


def test_a_wreck_holds_on_a_slope_and_a_free_machine_rolls_down():
    arena = make_arena(lambda x, y: 0.3 * x)
    world, wreck = one("medium", arena)
    wreck.status = "abandoned"
    start = list(wreck.pos)
    run(world, 20)
    assert maths.norm(maths.sub(wreck.pos, start)) < 0.1
    world, m = one("medium", arena)
    m.brake = 0.0
    run(world, 5)
    assert m.vel[0] < -5


def test_past_its_grip_a_braked_machine_slides():
    steep = make_arena(lambda x, y: 0.85 * x)
    world, m = one("medium", steep)             # grip 0.75
    run(world, 5)
    assert m.pos[0] < 497 and speed(m) > 1
    world, m = one("heavy", steep)              # grip 0.88
    run(world, 5)
    assert m.pos[0] > 499.7 and speed(m) == 0.0


def test_rest_pose_is_already_settled():
    arena = generate_arena(5)
    world = make_world(arena)
    rng = random.Random(1)
    for _ in range(12):
        x, y = rng.uniform(50, 970), rng.uniform(50, 970)
        if maths.length2(*arena.normal(x, y)[:2]) > 0.3:
            continue
        heading = rng.uniform(-3, 3)
        m = put(world, rng.choice(TANKS + ("mount",)), x, y, heading)
        assert maths.length2(m.pos[0] - x, m.pos[1] - y) < 0.05
        assert abs(maths.wrap(yaw(m) - heading)) < 0.1
        assert lowest(world, m) > (0.2 if m.spec != "mount" else -0.15)
        before = list(m.pos)
        fresh = World(1, CATALOG, arena, SPECS, {m.id: m})
        run(fresh, 2)
        assert maths.norm(maths.sub(m.pos, before)) < 0.01


# -- falling and rolling ---------------------------------------------------------------

def test_a_drop_bounces_and_settles():
    world, m = one("medium")
    rest = m.pos[2]
    m.pos[2] += 2.0
    heights = []
    for _ in range(600):
        physics.step(world, DT)
        heights.append(m.pos[2])
    bottom = heights.index(min(heights))
    assert max(heights[bottom:]) > rest + 0.05                  # it bounced
    assert abs(m.pos[2] - rest) < 0.01 and speed(m) == 0.0      # and settled


def test_energy_never_rises_without_drive():
    rng, landed = random.Random(5), {"up": 0, "over": 0}
    for n in range(45):
        world, m = one(TANKS[n % 3], heading=rng.uniform(-3, 3))
        m.pos[2] += rng.uniform(1, 5)
        if n % 5:
            axis = maths.unit([rng.uniform(-1, 1) for _ in range(3)])
            m.rot = maths.quat_mul(maths.quat_axis(axis, rng.uniform(0, 3.1)), m.rot)
            m.pos[2] += 2
            m.spin = [rng.uniform(-4, 4) for _ in range(3)]
            m.vel = [rng.uniform(-8, 8) for _ in range(3)]
        least = energy(world, m)
        for _ in range(900):
            physics.step(world, DT)
            now = energy(world, m)
            assert now < least + 0.12, "metres of height, after a fall of several"
            least = min(least, now)
            if speed(m) == 0.0 and m.mind.get("still", [0])[0] >= 20:
                break
        assert speed(m) == 0.0, "it comes to rest"
        assert lowest(world, m) > -0.03
        landed["up" if upright(m) > 0.9 else "over"] += 1
    assert landed["up"] and landed["over"]


def test_a_steep_side_slope_rolls_a_machine_over():
    arena = make_arena(lambda x, y: 2.0 * max(0.0, x - 500))
    world, m = one("medium", arena, math.pi / 2, x=540.0)
    drive(m)
    least = 1.0
    for _ in range(900):
        physics.step(world, DT)
        least = min(least, upright(m))
    assert least < -0.4
    m.status = "abandoned"
    run(world, 10)
    assert speed(m) == 0.0 and lowest(world, m) > -0.03


def test_a_gentle_side_slope_does_not():
    arena = make_arena(lambda x, y: 0.45 * x)
    for kind in TANKS:
        world, m = one(kind, arena, math.pi / 2)
        drive(m)
        run(world, 10)
        assert upright(m) > 0.88 and m.pos[1] > 520


# -- driving ----------------------------------------------------------------------------

def test_speed_and_acceleration():
    assert 23000 < SPECS["medium"].mass < 27500
    world, m = one("medium", x=100.0)
    drive(m)
    run(world, 2)
    assert 3 < speed(m) < 7
    run(world, 28)
    assert 8 < speed(m) < 13
    top = speed(m)
    world, m = one("medium", make_arena(lambda x, y: 0.3 * x), x=100.0)
    drive(m)
    run(world, 15)
    assert 1.5 < speed(m) < top / 2


def test_half_throttle_reverse_and_a_hurt_driver():
    world, m = one("medium")
    drive(m, 0.5)
    run(world, 15)
    assert speed(m) == pytest.approx(SPECS["medium"].hull["top_speed"] / 2, rel=0.05)
    m.crew["driver"] = "hurt"
    run(world, 15)
    assert speed(m) == pytest.approx(SPECS["medium"].hull["top_speed"] / 4, rel=0.05)
    m.crew["driver"] = "ok"
    drive(m, -1.0)
    run(world, 15)
    ahead = maths.dot(m.vel, forward(m))
    assert -8 < ahead < -4


def test_braking():
    world, m = one("medium", x=100.0)
    drive(m)
    run(world, 25)
    start, fast, dip = m.pos[0], speed(m), 0.0
    m.drive, m.brake = 0.0, 1.0
    for _ in range(300):
        physics.step(world, DT)
        dip = min(dip, forward(m)[2])
    assert speed(m) == 0.0
    assert 6 < m.pos[0] - start < 16 and fast > 9
    assert dip < -0.03                                          # the nose goes down


def test_cresting_pitches():
    world, m = one("medium", make_arena(lambda x, y: 6.0 - 0.3 * abs(x - 512)), x=470.0)
    drive(m)
    pitch = []
    for _ in range(1500):
        physics.step(world, DT)
        pitch.append(forward(m)[2])
    assert max(pitch) > 0.25 and min(pitch) < -0.25


@pytest.mark.parametrize("kind", TANKS)
def test_turning(kind):
    world, m = one(kind)
    drive(m, 0.0, 1.0)
    run(world, 4)
    assert 0.3 < m.spin[2] < 1.0                                # steer 1 turns left
    assert maths.length2(m.pos[0] - 500, m.pos[1] - 500) < 0.5  # on the spot
    world, m = one(kind)
    drive(m, 0.7)
    run(world, 10)
    m.steer = -0.4
    run(world, 4)
    assert -0.6 < m.spin[2] < -0.1 and speed(m) > 3
    assert upright(m) > 0.98


def test_a_broken_track_slews():
    world, m = one("light")
    m.parts["track_r"] = "out"
    drive(m)
    run(world, 1)
    first = yaw(m)
    run(world, 1)
    assert first < -0.1 and yaw(m) < first                      # towards the broken side
    world, m = one("light")
    drive(m)
    run(world, 8)
    m.parts["track_l"] = "out"
    before = yaw(m)
    run(world, 1.5)
    assert yaw(m) > before + 0.2


def test_no_drive_without_engine_driver_or_crew():
    for change in (lambda m: m.parts.update(engine="out"), lambda m: m.crew.update(driver="lost"),
                   lambda m: setattr(m, "status", "destroyed")):
        world, m = one("medium")
        change(m)
        drive(m)
        run(world, 3)
        assert abs(m.pos[0] - 500) < 0.05
    world, m = one("medium")
    m.parts["engine"] = "damaged"
    drive(m)
    run(world, 10)
    assert 2 < speed(m) < 7


def test_woods_slow_a_machine():
    arena = make_arena()
    arena.woods.append({"id": "w1", "name": "W", "x": 512.0, "y": 500.0, "r": 200.0})
    world, m = one("medium", arena, x=400.0)
    drive(m)
    run(world, 15)
    assert speed(m) < 7


# -- collisions ---------------------------------------------------------------------------

def _ram(kind_a, kind_b, closing, gap=7.0, heading=math.pi / 2):
    """A rams B in the side. Returns both, B's least upright, and momentum about the blow."""
    world = make_world(FLAT, (kind_a, 500.0, 500.0, 0.0), (kind_b, 500.0 + gap, 500.0, heading))
    a, b = world.machines.values()
    a.vel, a.brake = [closing, 0.0, 0.0], 0.0
    masses, least, blow = (SPECS[kind_a].mass, SPECS[kind_b].mass), 1.0, None
    for _ in range(480):
        before = masses[0] * a.vel[0] + masses[1] * b.vel[0]
        bumps = physics.step(world, DT)
        if bumps and blow is None:
            blow = (before, masses[0] * a.vel[0] + masses[1] * b.vel[0], bumps[0], a.vel[0], b.vel[0])
        least = min(least, upright(b))
    return a, b, least, blow


def test_ramming_keeps_momentum():
    for pair in (("heavy", "light"), ("light", "heavy"), ("medium", "medium")):
        _, _, _, (before, after, bump, _, _) = _ram(*pair, 10.0)
        assert isinstance(bump, Bump) and (bump.a, bump.b) == ("a1", "a2")
        assert 8.5 < bump.speed < 10
        assert after == pytest.approx(before, rel=0.015)        # the ground takes a little in a tick


def test_the_lighter_one_comes_off_worse():
    _, _, _, (_, _, _, light, heavy) = _ram("light", "heavy", 10.0)
    assert light < 4 and heavy < 3
    _, _, _, (_, _, _, heavy, light) = _ram("heavy", "light", 10.0)
    assert heavy > 7 and light > 5


def test_a_hard_ram_turns_a_light_machine_over():
    a, b, least, _ = _ram("heavy", "light", 10.4)
    assert least < 0 and upright(a) > 0.95
    _, _, least, _ = _ram("heavy", "light", 5.0)
    assert least > 0.9


HOUSE = {"id": "h1", "name": "Mill", "x": 530.0, "y": 500.0, "w": 12.0, "d": 9.0, "h": 7.0, "heading": 0.0}


def test_a_house_stops_a_tank():
    world, m = one("heavy", make_arena(houses=[HOUSE]))
    drive(m)
    bumps = [b for b in run(world, 15) if isinstance(b, Bump)]
    assert len(bumps) == 1 and bumps[0].b is None and bumps[0].speed > 4
    assert m.pos[0] + SPECS["heavy"].half[0] < 524.2 and upright(m) > 0.95
    assert HOUSE["x"] == 530.0


def test_a_mount_does_not_move():
    world = make_world(FLAT, ("mount", 510.0, 500.0, math.pi), ("medium", 498.0, 500.0, 0.0))
    gun, tank = world.machines.values()
    before = (list(gun.pos), list(gun.rot))
    drive(tank)
    tank.vel[0] = 8.0
    physics.fire(world, gun, "ap", physics.muzzle(world, gun)[1])
    assert any(isinstance(b, Bump) for b in run(world, 3))
    assert (gun.pos, gun.rot) == before and gun.vel == [0.0, 0.0, 0.0]
    assert tank.pos[0] < 507


def test_a_push_wakes_a_parked_machine():
    world = make_world(FLAT, ("heavy", 500.0, 500.0, 0.0), ("light", 507.0, 500.0, 0.0))
    pusher, parked = world.machines.values()
    parked.brake = 0.0
    run(world, 2)
    assert speed(parked) == 0.0
    drive(pusher)
    run(world, 6)
    assert parked.pos[0] > 511


# -- turret, gun, recoil --------------------------------------------------------------------

def test_turret_and_gun_turn_at_their_rates():
    world, m = one("medium")
    turret = SPECS["medium"].turret
    m.want_turret, m.want_gun = 3.0, 0.2
    run(world, 0.5)
    assert m.turret == pytest.approx(turret["traverse"] / 2) and m.gun == pytest.approx(turret["elevate"] / 2)
    m.want_gun = 2.0
    run(world, 10)
    assert m.turret == 3.0 and m.gun == turret["elevation"][1]
    m.want_turret = -3.0                                        # the short way, through the rear
    run(world, 0.2)
    assert m.turret > 3.0
    run(world, 2)
    assert m.turret == pytest.approx(-3.0)
    m.want_turret = 0.0
    m.parts["ring"] = "damaged"
    run(world, 1)
    assert m.turret == pytest.approx(-3.0 + turret["traverse"] / 3)
    m.parts["ring"] = "out"
    held = m.turret
    run(world, 1)
    assert m.turret == held
    m.parts["ring"], m.crew["gunner"] = "ok", "hurt"
    run(world, 1)
    assert m.turret == pytest.approx(held + turret["traverse"] / 2)
    m.crew["gunner"], held = "lost", m.turret
    run(world, 1)
    assert m.turret == held


def test_a_mount_keeps_to_its_arc():
    world, m = one("mount")
    m.want_turret = 3.0
    run(world, 10)
    assert m.turret == pytest.approx(SPECS["mount"].turret["arc"])


def test_muzzle():
    world, m = one("medium", heading=math.pi / 2)
    m.turret, m.gun = math.pi / 2, 0.1                          # facing north, gun to the west
    at, way = physics.muzzle(world, m)
    assert way == pytest.approx([-math.cos(0.1), 0.0, math.sin(0.1)], abs=1e-6)
    spec = SPECS["medium"]
    out = spec.turret["length"] / 2 + spec.gun["length"] * math.cos(0.1)
    assert at[0] == pytest.approx(500 - out, abs=1e-4)
    assert at[1] == pytest.approx(500 + spec.turret["x"], abs=1e-4)


def test_recoil_rocks_a_light_hull_more():
    def rock(kind, gun):
        spec, _ = make_spec(CATALOG, {**SPECS[kind].design, "name": "x", "gun": gun,
                                      "turret": "medium", "armour": {}} if kind == "medium" else
                            {**SPECS[kind].design, "name": "x", "gun": gun, "armour": {}})
        world = World(1, CATALOG, FLAT, {"x": spec}, {})
        pos, rot = physics.rest_pose(world, spec, 500.0, 500.0, 0.0)
        m = world.machines["a1"] = Machine("a1", "a", "x", pos, rot)
        m.turret = m.want_turret = math.pi / 2
        run(world, 1)
        shell = physics.fire(world, m, "ap", physics.muzzle(world, m)[1])
        push = spec.gun["shell"] * spec.gun["velocity"] * 1.5 / spec.mass
        assert speed(m) == pytest.approx(push, rel=1e-6)
        assert shell.id == 1 and world.next_shell == 2 and world.shells == [shell]
        least = 1.0
        for _ in range(240):
            physics.step(world, DT)
            least = min(least, upright(m))
        assert speed(m) == 0.0
        return maths.acos(least)

    assert rock("medium", "75l") > 0.015                        # about a degree
    assert rock("medium", "75l") > 1.4 * rock("medium", "50")
    assert rock("light", "50") > 1.5 * rock("medium", "50")


# -- shells ------------------------------------------------------------------------------------

def _shoot(world, start, velocity, gun="75l", ammo="ap"):
    from frontlines.battle.model import Shell
    shell = Shell(world.next_shell, "nobody", ammo, gun, list(start), list(velocity), maths.norm(velocity), age=0.5)
    world.next_shell += 1
    world.shells.append(shell)
    return shell


def test_flight_matches_a_fine_calculation():
    for gun, entry in CATALOG["guns"].items():
        world = make_world()
        shell = _shoot(world, (100.0, 500.0, 60.0), (entry["velocity"], 0.0, 4.0), gun)
        x, z, vx, vz, t, n = 100.0, 60.0, float(entry["velocity"]), 4.0, 0.0, 200
        while x < 900:
            physics.step(world, DT)
            for _ in range(n):              # the same law, 200 times finer
                h, k = DT / n, entry["drag"] * math.sqrt(vx * vx + vz * vz)
                mx, mz = vx - k * vx * h / 2, vz - (k * vz + G) * h / 2
                k = entry["drag"] * math.sqrt(mx * mx + mz * mz)
                x, z = x + mx * h, z + mz * h
                vx, vz = vx - k * mx * h, vz - (k * mz + G) * h
        assert shell.pos[2] == pytest.approx(z, abs=0.01)
        assert shell.pos[0] == pytest.approx(x, abs=0.1)        # along its path: 0.1 ms


def test_without_drag_it_lands_on_the_parabola():
    catalog = json.loads(json.dumps(CATALOG))
    catalog["guns"]["75l"]["drag"] = 0.0
    world = World(1, catalog, FLAT, SPECS, {})
    _shoot(world, (100.0, 500.0, 2.0), (200.0, 30.0, 5.0))
    impact = run(world, 3)[0]
    t = (5 + math.sqrt(25 + 2 * G * 2)) / G
    assert impact.what == "ground" and world.shells == []
    assert impact.pos == pytest.approx([100 + 200 * t, 500 + 30 * t, 0.0], abs=0.01)


def test_nothing_is_too_thin_to_hit():
    """Shells at 13 m a tick against a sharp ridge, a barrel and a turret."""
    ridge = make_arena(lambda x, y: 10.0 if x == 512 else 0.0)
    for i in range(40):
        world = make_world(ridge)
        _shoot(world, (400.0 + i * 0.37, 500.0, 9.7), (800.0, 0.0, 2.0))
        impact = run(world, 1)[0]
        assert impact.what == "ground" and 511 < impact.pos[0] < 512.1
        world = make_world(FLAT, ("medium", 500.0, 500.0, 0.0))
        muzzle, way = physics.muzzle(world, world.machines["a1"])
        _shoot(world, (muzzle[0] - 1.0, 440.0 + i * 0.37, muzzle[2]), (0.0, 800.0, 0.0))
        impact = run(world, 1)[0]
        assert (impact.what, impact.unit, impact.box) == ("machine", "a1", "barrel")
        assert impact.pos[1] == pytest.approx(500 - 0.075, abs=0.01)


def test_boxes_and_faces():
    world, m = one("medium", heading=0.0)
    m.turret = m.want_turret = math.pi / 2                      # the gun points north
    cases = {
        ((-1, 0, 0), (0.0, 0.0, 0.2)): ("hull", "front"),
        ((1, 0, 0), (0.0, 0.0, 0.2)): ("hull", "rear"),
        ((0, 1, 0), (0.0, 0.0, -0.5)): ("track_r", "right"),
        ((0, -1, 0), (0.0, 0.0, -0.5)): ("track_l", "left"),
        ((0, 1, 0), (0.0, 0.0, 0.4)): ("hull", "right"),
        ((0, 0, -1), (-2.0, 0.0, 0.0)): ("hull", "top"),
        ((0, 0, -1), (0.2, 0.0, 0.0)): ("turret", "top"),
        ((1, 0, 0), (0.0, 0.0, 1.3)): ("turret", "left"),       # its left faces west now
    }
    for (way, through), expected in cases.items():
        aim = maths.add(m.pos, through)
        start = maths.sub(aim, maths.scale(way, 40.0))
        found = physics.ray_boxes(world, start, maths.add(aim, maths.scale(way, 40.0)))
        assert found[1:] == ("a1", *expected), (way, through)
    assert physics.ray_boxes(world, [400, 500, 1], [600, 500, 1], ("a1",)) is None
    m.turret_off = True
    assert physics.ray_boxes(world, [400.0, 500.0, m.pos[2] + 1.3], [600.0, 500.0, m.pos[2] + 1.3]) is None


def test_houses_stop_shells_and_shells_leave():
    world = make_world(make_arena(houses=[HOUSE]))
    _shoot(world, (400.0, 500.0, 3.0), (800.0, 0.0, 0.0))
    impact = run(world, 1)[0]
    assert impact.what == "house" and impact.pos[0] == pytest.approx(524.0)
    assert physics.ray_houses(world, [400.0, 500.0, 3.0], [500.0, 500.0, 3.0]) is None
    _shoot(world, (1000.0, 500.0, 3.0), (800.0, 0.0, 0.0))
    assert run(world, 1)[0].what == "gone"
    _shoot(world, (100.0, 500.0, 3.0), (30.0, 0.0, 60.0))
    assert run(world, 6)[0].what == "gone" and world.shells == []


def test_a_shell_spares_its_own_machine_at_first():
    world, m = one("medium")
    m.gun = m.want_gun = 0.0
    physics.fire(world, m, "he", physics.muzzle(world, m)[1])
    assert [i.what for i in run(world, 2)] == ["ground"]
    # an enemy so close that the muzzle is beyond it is still hit
    world = make_world(FLAT, ("medium", 500.0, 500.0, 0.0), ("light", 505.0, 500.0, math.pi / 2))
    m = world.machines["a1"]
    m.gun = m.want_gun = -0.13
    physics.fire(world, m, "ap", physics.muzzle(world, m)[1])
    hits = [i for i in run(world, 0.1) if not isinstance(i, Bump)]
    assert hits and hits[0].unit == "a2"


def test_ray_ground_agrees_with_small_steps():
    arena, rng = generate_arena(3), random.Random(2)
    hits = 0
    for _ in range(150):
        a = [rng.uniform(10, 1014), rng.uniform(10, 1014), 0.0]
        b = [rng.uniform(10, 1014), rng.uniform(10, 1014), 0.0]
        for p in (a, b):
            p[2] = arena.height(p[0], p[1]) + rng.uniform(0.5, 6)
        d, steps = maths.sub(b, a), 4000
        slow = next((i / steps for i in range(steps + 1)
                     if a[2] + d[2] * i / steps < arena.height(a[0] + d[0] * i / steps, a[1] + d[1] * i / steps)), None)
        fast = physics.ray_ground(arena, a, b)
        if slow is None:
            assert fast is None or arena.height(*maths.add(a, maths.scale(d, fast))[:2]) > a[2] + d[2] * fast - 0.01
        else:
            hits += 1
            assert fast is not None and fast <= slow + 1e-9 and (fast > slow - 2 / steps or steps == 0 or fast < slow)
    assert 20 < hits < 140


# -- the whole thing -----------------------------------------------------------------------------

def _crowd(seed, count=12):
    """Machines thrown together round a house, some in the air and spinning."""
    rng, arena = random.Random(seed), generate_arena(seed % 4)
    world = make_world(arena)
    house = arena.houses[seed % len(arena.houses)]
    tries = 0
    while len(world.machines) < count:
        x, y = house["x"] + rng.uniform(-28, 28), house["y"] + rng.uniform(-28, 28)
        tries += 1
        if tries < 400 and (maths.length2(x - house["x"], y - house["y"]) < 11 or any(
                maths.length2(x - m.pos[0], y - m.pos[1]) < 7 for m in world.machines.values())):
            continue
        m = put(world, rng.choice(TANKS + TANKS + ("mount",)), x, y, rng.uniform(-3, 3))
        if m.spec != "mount" and rng.random() < 0.5:
            m.pos[2] += rng.uniform(1, 6)
            m.vel = [rng.uniform(-15, 15) for _ in range(3)]
            m.spin = [rng.uniform(-5, 5) for _ in range(3)]
            if rng.random() < 0.5:
                m.rot = maths.quat_unit([rng.uniform(-1, 1) for _ in range(4)])
                m.pos[2] += 2
    return world, rng


def _meddle(world, rng):
    """Random controls, shots and damage, once every half second."""
    machines = list(world.machines.values())
    for m in machines:
        if rng.random() < 0.4:
            m.drive, m.steer = rng.choice((-1.0, 0.0, 1.0, 1.0)), rng.choice((0.0, 0.0, -1.0, 1.0, 0.3))
            m.brake = rng.choice((0.0, 0.0, 0.0, 0.5, 1.0))
            m.want_turret, m.want_gun = rng.uniform(-3, 3), rng.uniform(-0.3, 0.5)
    shooter = rng.choice(machines)
    physics.fire(world, shooter, rng.choice(("ap", "he")), physics.muzzle(world, shooter)[1])
    if rng.random() < 0.05:
        victim = rng.choice(machines)
        if victim.spec != "mount":
            victim.parts[rng.choice(("track_l", "track_r", "engine"))] = "out"
        rng.choice(machines).turret_off = True
        rng.choice(machines).status = "destroyed"


@pytest.mark.parametrize("seed", range(5))
def test_fuzz(seed):
    world, rng = _crowd(seed)
    size = world.arena.size
    for tick in range(60 * 45):
        if tick % 30 == 0:
            _meddle(world, rng)
        physics.step(world, DT)
        world.tick += 1
        if tick % 5:
            continue
        for m in world.machines.values():
            assert all(math.isfinite(v) for v in (*m.pos, *m.rot, *m.vel, *m.spin, m.turret, m.gun))
            assert speed(m) < 35 and maths.norm(m.spin) < 14
            assert -1 < m.pos[0] < size + 1 and -1 < m.pos[1] < size + 1
            if m.spec != "mount":
                assert lowest(world, m) > -0.35
                hull = maths.add(m.pos, maths.scale(maths.axes(m.rot)[2], SPECS[m.spec].hull["hull_up"]))
                assert hull[2] - world.arena.height(hull[0], hull[1]) > 0.3


def test_the_edge_of_the_arena_is_soft():
    world, m = one("light", heading=math.pi, x=60.0)
    drive(m)
    run(world, 25)
    assert 0 < m.pos[0] < 6 and upright(m) > 0.99


def _key(world):
    return json.dumps(world.to_dict(), sort_keys=True)


def test_a_loaded_battle_goes_on_identically():
    def play(world, rng, ticks):
        for tick in range(ticks):
            if tick % 30 == 0:
                _meddle(world, rng)
            physics.step(world, DT)
            world.tick += 1

    world, rng = _crowd(9)
    play(world, rng, 400)
    saved, state = json.loads(json.dumps(world.to_dict())), rng.getstate()
    play(world, rng, 600)
    other = World(1, load_catalog(), Arena.from_dict(json.loads(json.dumps(world.arena.to_dict()))),
                  _specs(), {})
    other.load_state(saved)
    rng.setstate(state)
    play(other, rng, 600)
    assert _key(other) == _key(world)


def test_fast_enough():
    """16 machines driving all the time; a real battle has many of them parked.
    The bound is loose because CI machines are slow and busy."""
    rng, world = random.Random(3), make_world(generate_arena(42))
    for i in range(16):
        drive(put(world, TANKS[i % 3], rng.uniform(100, 900), rng.uniform(100, 900), rng.uniform(-3, 3)))
    begun = time.perf_counter()
    for tick in range(900):
        if tick % 60 == 0:
            for m in list(world.machines.values())[:4]:
                physics.fire(world, m, "ap", physics.muzzle(world, m)[1])
        physics.step(world, DT)
    assert (time.perf_counter() - begun) * 4 < 15
