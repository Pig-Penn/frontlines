"""Cars (battle contracts 3.2, 5, 6 and 7): wheels that behave like wheels, that can
be shot off, drivers who cannot turn on the spot, and scouts."""

import json
import math

import pytest

from frontlines.battle import crew, damage, maths, orders, parts, physics, route, sight, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import ScriptedCommander
from frontlines.battle.model import DT, SIDES, Arena, Impact, Machine, Shell, World
from frontlines.model import rng_for

CATALOG = parts.load_catalog()
CARS = ("scout", "raider")


def design(name, hull, tracks, turret, gun, front=15, side=10, engine="e200"):
    plates = {"front": front, "side": side, "rear": side}
    return {"name": name, "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
            "armour": {"hull": plates, "turret": plates}}


DESIGNS = {
    "scout": design("scout", "scout_car", "tyres", "open", "20"),
    "raider": design("raider", "armoured_car", "runflat", "small", "50"),
    "tank": design("tank", "medium", "standard", "medium", "75l", 60, 30),
}
SPECS = {}
for _name, _design in DESIGNS.items():
    SPECS[_name], _bad = parts.make_spec(CATALOG, _design)
    assert not _bad


def make_arena(ground=lambda x, y: 0.0, woods=(), houses=()):
    heights = [[float(ground(i * 8.0, j * 8.0)) for i in range(129)] for j in range(129)]
    hill = {"id": "hill", "name": "Hill", "x": 512.0, "y": 512.0, "r": 60.0}
    return Arena(0, "test", 1024.0, 8.0, 129, heights, list(woods), [], list(houses), hill,
                 {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [{**hill, "kind": "hill"}])


FLAT = make_arena()


def field(arena=FLAT, a=(), b=()):
    world = World(1, CATALOG, arena, {f"{s}:{n}": spec for s in SIDES for n, spec in SPECS.items()}, {})
    for side, entries in (("a", a), ("b", b)):
        for i, (kind, x, y, heading) in enumerate(entries):
            spec = SPECS[kind]
            pos, rot = physics.rest_pose(world, spec, x, y, heading)
            uid = f"{side}{i + 1}"
            ammo = dict(spec.ammo)
            world.machines[uid] = Machine(uid, side, f"{side}:{kind}", pos, rot, parts={p: "ok" for p in spec.parts},
                                          crew={s: "ok" for s in spec.seats}, ammo=ammo, loaded="ap")
    return world


def one(kind, arena=FLAT, heading=0.0, x=500.0, y=500.0):
    world = field(arena, [(kind, x, y, heading)])
    return world, world.machines["a1"]


def run(world, seconds):
    for _ in range(round(seconds * 60)):
        physics.step(world, DT)
        world.tick += 1


def play(world, seconds, each=None):
    """Crews and physics without damage."""
    rng, events = rng_for(1, world.tick, "battle:test"), []
    for _ in range(round(seconds * 60)):
        if world.tick % 12 == 0:
            events += sight.update(world)
        if world.tick % 6 == 0:
            events += crew.think(world, rng)
            if each is not None:
                each(world)
        physics.step(world, DT)
        world.tick += 1
    return events


def controls(m, drive, steer=0.0, brake=0.0):
    m.drive, m.steer, m.brake = drive, steer, brake


def speed(m):
    return maths.norm(m.vel)


def yaw(m):
    f = maths.axes(m.rot)[0]
    return maths.atan2(f[1], f[0])


def slip(m):
    """The angle between where a car points and where it goes, in degrees."""
    f, left, _ = maths.axes(m.rot)
    return math.degrees(math.atan2(maths.dot(m.vel, left), maths.dot(m.vel, f)))


# -- building --------------------------------------------------------------------------

def test_what_a_car_is_made_of():
    scout, raider = SPECS["scout"], SPECS["raider"]
    assert set(scout.wheels) == {"wheel_l1", "wheel_l2", "wheel_r1", "wheel_r2"} and len(raider.wheels) == 6
    assert "track_l" not in scout.parts and set(scout.wheels) < set(scout.parts)
    assert scout.wheels["wheel_l1"][0] > 0 > scout.wheels["wheel_l2"][0] and scout.wheels["wheel_l1"][1] > 0
    assert SPECS["tank"].wheels == {} and "track_l" in SPECS["tank"].parts
    assert scout.armour["turret"]["top"] == 0 and scout.armour["turret"]["bottom"] > 0     # no roof, but a floor
    assert 4500 < scout.mass < 7000 and 9000 < raider.mass < 13000
    light, _ = parts.make_spec(CATALOG, design("x", "light", "narrow", "small", "20", 10, 10, "e100"))
    assert scout.cost < light.cost


@pytest.mark.parametrize("change, path, hint", [
    ({"tracks": "standard"}, "tracks", "tyres, runflat"),
    ({"hull": "light"}, "tracks", "narrow, standard, wide"),
    ({"turret": "medium", "gun": "20"}, "turret", "small, open"),
    ({"turret": "shield"}, "turret", "small, open"),
    ({"armour": {"hull": {"front": 25}}}, "armour.hull.front", "10 to 20 on the scout_car"),
    ({"armour": {"turret": {"front": 60}}}, "armour.turret.front", "10 to 20 on the scout_car"),
    ({"engine": "e300"}, "engine", "e100, e200"),
])
def test_rejections_name_what_fits(change, path, hint):
    spec, bad = parts.make_spec(CATALOG, {**DESIGNS["scout"], **change})
    assert spec is None and [r["path"] for r in bad] == [path] and hint in bad[0]["reason"]


def test_an_old_catalog_still_loads():
    old = json.loads(parts.DATA.read_text(encoding="utf-8"))
    for key in ("wheels", "scout"):
        del old[key]
    with pytest.raises(ValueError, match="wheels"):
        parts.ready(json.loads(json.dumps(old)))
    for section, names in (("hulls", CARS_HULLS), ("tracks", ("tyres", "runflat")), ("turrets", ("open",))):
        for name in names:
            del old[section][name]
    spec, bad = parts.make_spec(parts.ready(old), DESIGNS["tank"])
    assert spec is not None and not bad


CARS_HULLS = ("scout_car", "armoured_car")


# -- physics ---------------------------------------------------------------------------

@pytest.mark.parametrize("kind", CARS)
def test_a_parked_car_stays_where_it_is(kind):
    for arena in (FLAT, make_arena(lambda x, y: 0.3 * x), make_arena(lambda x, y: 0.3 * y)):
        world, m = one(kind, arena)
        at = list(m.pos)
        run(world, 20)
        assert math.dist(at, m.pos) < 0.01 and speed(m) == 0


@pytest.mark.parametrize("kind", CARS)
def test_a_car_never_turns_on_the_spot(kind):
    world, m = one(kind)
    controls(m, 0.0, 1.0)
    run(world, 5)
    assert abs(yaw(m)) < 0.001 and math.dist(m.pos[:2], (500, 500)) < 0.03


@pytest.mark.parametrize("kind", CARS)
@pytest.mark.parametrize("gear", (1, -1))
def test_the_turning_circle(kind, gear):
    """At a walking pace the outer front wheel draws the circle in the catalog; the way
    it goes round is the wheels' lock, whichever way it drives."""
    world, m = one(kind)
    controls(m, 0.08 * gear, 1.0)
    run(world, 5)
    outer, track, turned, before = SPECS[kind].wheels["wheel_r1"], [], 0.0, yaw(m)
    for _ in range(80):
        run(world, 0.5)
        track.append(maths.add(m.pos, maths.to_world(maths.axes(m.rot), (*outer, 0.0))))
        turned, before = turned + maths.wrap(yaw(m) - before), yaw(m)
    wide = max(p[0] for p in track) - min(p[0] for p in track)
    assert abs(wide - SPECS[kind].hull["circle"]) < 1.7       # (six wheels scrub a little wide)
    assert turned * gear > 6


@pytest.mark.parametrize("kind", CARS)
def test_speeds(kind):
    world, m = one(kind, x=100.0)
    controls(m, 1.0)
    run(world, 30)
    top = SPECS[kind].hull["top_speed"]
    assert 0.8 * top < speed(m) < 1.02 * top
    world, m = one(kind, x=900.0)
    controls(m, -1.0)
    run(world, 30)
    assert 0.6 * top < speed(m) < 0.72 * top and m.vel[0] < 0


def test_it_slides_when_it_turns_too_fast():
    grip = SPECS["scout"].tracks["grip"] * 9.81
    for pace, slides in ((0.15, False), (0.7, True)):
        world, m = one("scout", x=200.0)
        controls(m, pace)
        run(world, 12)
        controls(m, pace, 1.0)
        worst = 0.0
        for _ in range(120):
            before = list(m.vel)
            run(world, DT)
            worst = max(worst, abs(slip(m)))
            assert math.dist(before[:2], m.vel[:2]) / DT < 1.25 * grip      # never more than the tyres hold
        assert (worst > 25) == slides
        assert maths.axes(m.rot)[2][2] > 0.9


def test_a_lost_wheel_pulls_to_its_side():
    for lost, side in (("wheel_l1", 1), ("wheel_r1", -1), ("wheel_l2", 1), ("wheel_r2", -1)):
        world, m = one("scout", x=200.0)
        controls(m, 0.4)
        run(world, 8)
        before = speed(m)
        m.parts[lost] = "out"
        run(world, 2)
        assert yaw(m) * side > 0.05 and speed(m) < before


def test_woods_slow_a_car_more_than_a_tank():
    wood = make_arena(woods=[{"id": "w", "name": "W", "x": 500.0, "y": 500.0, "r": 400.0}])
    kept = {}
    for kind in ("scout", "tank"):
        pace = []
        for arena in (FLAT, wood):
            world, m = one(kind, arena, x=200.0)
            controls(m, 1.0)
            run(world, 25)
            pace.append(speed(m))
        kept[kind] = pace[1] / pace[0]
    assert kept["scout"] < kept["tank"]


def test_a_shell_meets_each_wheel():
    world, m = one("scout")
    frame, wheels = maths.axes(m.rot), {name: (centre, half) for name, centre, _, half in physics.boxes(world, m)}
    for name, (x, y) in SPECS["scout"].wheels.items():
        centre, half = wheels[name]
        assert abs(centre[2] - half[2]) < 0.05                              # it stands on the ground
        far = maths.add(centre, maths.scale(frame[1], 5 if y > 0 else -5))
        assert physics.first_hit(world, far, centre)[1:4] == ("machine", "a1", name)


# -- damage ----------------------------------------------------------------------------

def test_what_still_drives():
    _, m = one("raider")
    for out, drives in ((["wheel_l1"], True), (["wheel_l1", "wheel_r2"], True), (["wheel_l1", "wheel_l3"], False),
                        (["wheel_l1", "wheel_r1"], False), (["wheel_r2", "wheel_r3"], False), (["engine"], False)):
        m.parts = {p: "out" if p in out else "ok" for p in SPECS["raider"].parts}
        assert damage.can_move(m) == drives, out


def strike(world, m, pos, vel, box, face, ammo="ap", gun="50", seed=1):
    shell = Shell(99, "b1", ammo, gun, list(pos), list(vel), muzzle=830.0)
    return damage.hit(world, Impact(shell, list(pos), list(vel), "machine", m.id, box, face), rng_for(seed, 1, "battle:t"))


def test_a_wheel_is_shot_off_and_the_shell_goes_on():
    off = through = 0
    for seed in range(60):
        world = field(a=[("raider", 500, 500, 0.0)], b=[("tank", 500, 700, 0.0)])
        m = world.machines["a1"]
        centre = next(c for name, c, _, _ in physics.boxes(world, m) if name == "wheel_l2")
        events = strike(world, m, maths.add(centre, [0.0, 0.14, 0.35]), [0.0, -800.0, 0.0], "wheel_l2", "left", seed=seed)
        hits = [e for e in events if e["type"] == "hit"]
        assert hits[0]["result"] == "wheel" and all(m.parts[w] == "ok" for w in ("wheel_l1", "wheel_l3", "wheel_r2"))
        off += m.parts["wheel_l2"] == "out"
        assert len(hits) < 2 or hits[1]["pen"] <= hits[0]["pen"] - CATALOG["wheels"]["absorb"] + 0.2
        gone = [name for name, *_ in physics.boxes(world, m) if name == "wheel_l2"]
        assert len(gone) == (m.parts["wheel_l2"] != "out")
        through += len(hits) == 2 and hits[1]["box"] == "hull" and hits[1]["result"] == "through"
    assert 10 < off < 35 and through > 50


def burst(world, at, seed, gun="75s"):
    shell = Shell(99, "b1", "he", gun, list(at), [0.0, 0.0, -100.0], muzzle=420.0)
    return damage.hit(world, Impact(shell, list(at), list(shell.vel), "ground"), rng_for(seed, 1, "battle:t"))


def test_a_burst_beside_takes_a_wheel_and_hurts_who_stands_open():
    harm = {"scout": 0, "raider": 0}
    wheels = 0
    for kind in harm:
        for seed in range(80):
            world = field(a=[(kind, 500, 500, 0.0)], b=[("tank", 500, 700, 0.0)])
            m = world.machines["a1"]
            burst(world, [501.0, 502.0, 0.0], seed)
            harm[kind] += sum(state != "ok" for state in m.crew.values())
            wheels += any(m.parts[w] == "out" for w in SPECS[kind].wheels if w.startswith("wheel_l"))
            assert m.crew["driver"] == "ok"
    assert harm["raider"] == 0 < 10 < harm["scout"] and wheels > 30


def test_an_open_turret_does_not_make_it_a_mount():
    world = field(a=[("tank", 500, 500, 0.0)], b=[("scout", 700, 500, math.pi)])
    tank, scout = world.machines["a1"], world.machines["b1"]
    assert damage.chance(world, tank, scout, "ap") > 0.9
    sight.update(world)
    mind = crew._Crew(world, tank, [], None, [])
    assert mind.best_round(scout)[0] == "ap"


def test_a_ram_takes_the_wheel_that_was_struck():
    from frontlines.battle.model import Bump
    gone = set()
    for seed in range(40):
        world, m = one("scout")
        damage.ram(world, Bump("a1", None, [498.6, 501.1, 0.5], 12.0), rng_for(seed, 1, "battle:t"))
        gone |= {w for w in SPECS["scout"].wheels if m.parts[w] == "out"}
    assert gone == {"wheel_l2"}


# -- drivers ---------------------------------------------------------------------------

def order(m, **keys):
    crew.new_order(m, {"action": "move", "fire": "free", "speed": "full", **keys})


@pytest.mark.parametrize("kind", CARS)
def test_it_gets_everywhere_round_it(kind):
    """To points on every side of it, near and far, without ever turning on the spot."""
    for k in range(12):
        for far in (15, 45, 200):
            world, m = one(kind)
            to = [500 + far * math.cos(k * math.pi / 6), 500 + far * math.sin(k * math.pi / 6)]
            order(m, to=to)
            before = [yaw(m), 0.0]

            def no_pivot(world):
                turned, most = abs(maths.wrap(yaw(m) - before[0])), max(before[1], speed(m))
                before[:] = yaw(m), speed(m)
                assert turned < 0.04 + 0.1 * most * 0.45

            events = play(world, 45, no_pivot)
            assert [e["type"] for e in events] == ["arrived"], (k, far)
            assert math.dist(m.pos[:2], to) < 15


def test_a_wall_on_both_sides():
    """Started in a lane between two houses, facing away from where it is to go."""
    houses = [{"id": f"h{i}", "name": f"H{i}", "x": 500.0, "y": y, "w": 40.0, "d": 8.0, "h": 6.0, "heading": 0.0}
              for i, y in enumerate((486.0, 514.0))]
    for kind in CARS:
        world, m = one(kind, make_arena(houses=houses))
        order(m, to=[300.0, 500.0])
        events = play(world, 80)
        assert [e["type"] for e in events] == ["arrived"]


def test_it_turns_to_its_way_and_then_keeps_to_it():
    """The route is planned in straight lines: a long arc would leave them."""
    for kind in CARS:
        world, m = one(kind, x=300.0, y=300.0)
        order(m, to=[700.0, 700.0])
        off = [0.0]
        assert [e["type"] for e in play(world, 80, lambda world: off.append(abs(m.pos[0] - m.pos[1])))] == ["arrived"]
        assert max(off) < 20 and max(off[150:]) < 12


def test_it_does_not_drive_at_a_house_beside_it():
    """Its way is to the left, past the corner of a house that a turn at once would hit."""
    house = {"id": "h1", "name": "H", "x": 500.0, "y": 511.0, "w": 12.0, "d": 12.0, "h": 6.0, "heading": 0.0}
    for kind in CARS:
        for heading in (0.6, 1.2, 1.57, 1.9):
            world, m = one(kind, make_arena(houses=[house]), heading=heading)
            order(m, to=[480.0, 640.0])
            still = [0]

            def count(world):
                still[0] += speed(m) < 0.2 and "done" not in m.mind.get("nav", {})
            assert [e["type"] for e in play(world, 60, count)] == ["arrived"], (kind, heading)
            assert still[0] < 60, (kind, heading)


def test_standing_it_leaves_its_front_where_it_is():
    world = field(a=[("raider", 500, 500, 0.0)], b=[("tank", 500, 700, 0.0)])
    m = world.machines["a1"]
    m.order = {"action": "hold", "fire": "hold", "speed": "full"}
    play(world, 6)
    assert abs(yaw(m)) < 0.01 and abs(m.turret - math.pi / 2) < 0.1


def test_it_does_not_turn_round_in_front_of_an_enemy():
    """Backing away from one in sight, it keeps its front to it until it is far off."""
    for start in (300.0, 335.0):
        world = field(a=[("scout", start, 512, 0.0)], b=[("tank", 640, 512, math.pi)])
        m = world.machines["a1"]
        order(m, action="retreat", to=[60.0, 512.0])
        world.machines["b1"].order["fire"] = "hold"

        def facing(world):
            if m.pos[0] > 130:
                assert abs(yaw(m)) < 0.3 and "turn" not in m.mind.get("nav", {})
        play(world, 25, facing)
        assert m.pos[0] < 130


def test_with_a_jammed_turret_it_does_not_go_looking_for_a_fight():
    world = field(a=[("raider", 300, 500, 0.0), ("tank", 300, 600, 0.0)])
    car, tank = world.machines["a1"], world.machines["a2"]
    assert damage.can_shoot(car)
    car.parts["ring"] = tank.parts["ring"] = "out"
    assert not damage.can_shoot(car) and damage.can_shoot(tank)


def test_its_way_goes_round_a_wood_a_tank_would_take():
    wood = {"x": 500.0, "y": 500.0, "r": 60.0}
    world = field(make_arena(woods=[wood]))
    a, b = (420.0, 500.0), (580.0, 500.0)
    assert route.grid(world, True).cost(*a, *b) > 1.5 * route.grid(world, False).cost(*a, *b)


def test_with_a_wheel_gone_it_limps_there():
    world, m = one("raider", x=300.0)
    m.parts["wheel_l3"] = "out"
    order(m, to=[640.0, 560.0])
    fastest = [0.0]
    events = play(world, 80, lambda world: fastest.append(speed(m)))
    assert [e["type"] for e in events] == ["arrived"]
    assert max(fastest) < CATALOG["wheels"]["limp"] * SPECS["raider"].hull["top_speed"] + 0.5


# -- scouting --------------------------------------------------------------------------

def test_the_order_to_scout():
    world = field(a=[("scout", 200, 500, 0.0), ("tank", 200, 600, 0.0)])

    def check(**entry):
        return orders.check_orders(world, "a", {"orders": [{"units": ["a1"], "action": "scout", **entry}], "plan": ""})
    got, bad = check(to="hill")
    assert not bad and got["a1"] == {"action": "scout", "fire": "return", "speed": "full", "to": [512.0, 512.0], "place": "Hill"}
    assert check(to=[300, 300], fire="free")[0]["a1"]["fire"] == "free"
    got, bad = check()
    assert not got and "scout needs" in bad[0]["reason"]


def test_an_older_battle_knows_no_scouts():
    world = field(a=[("tank", 200, 500, 0.0)])
    world.catalog = {k: v for k, v in CATALOG.items() if k != "scout"}
    got, bad = orders.check_orders(world, "a", {"orders": [{"units": ["a1"], "action": "scout", "to": "hill"}], "plan": ""})
    assert not got and bad[0]["path"].endswith("action")


def test_a_scout_knows_nothing_of_an_enemy_it_does_not_see():
    """One stands behind a house, near enough to notice it: that must not show."""
    house = {"id": "h1", "name": "H", "x": 470.0, "y": 512.0, "w": 30.0, "d": 60.0, "h": 9.0, "heading": 0.0}
    ways = []
    for foe in (("tank", 495, 512, math.pi), ("tank", 980, 40, math.pi)):
        world = field(make_arena(houses=[house]), a=[("scout", 150, 512, 0.0)], b=[foe])
        m = world.machines["a1"]
        crew.new_order(m, {"action": "scout", "fire": "return", "speed": "full", "to": [360.0, 512.0]})
        world.machines["b1"].order["fire"] = "hold"
        way, seen = [], []

        def look(world):
            seen.extend(world.known["a"])
            if not seen:
                way.append([round(v, 6) for v in m.pos])
        play(world, 12, look)
        ways.append(way)
    n = min(map(len, ways))
    assert n > 60 and ways[0][:n] == ways[1][:n]


def test_a_scout_looks_again_and_forgets_with_its_order():
    ridge = make_arena(lambda x, y: 9 * math.exp(-((x - 330) / 40) ** 2))
    world, _, _ = scout_run(ridge, ("tank", 700, 512, math.pi), 40)
    m = world.machines["a1"]
    m.hit_at, m.hit_from = world.t, [1.0, 0.0, 0.0]
    modes = []
    play(world, 45, lambda world: modes.append(m.mind["scout"]["mode"]))
    assert "hide" in modes and "go" in modes[modes.index("hide"):]
    order(m, to=[200.0, 500.0])
    assert "scout" not in m.mind
    assert "backs_off" in sim.OWN


def scout_run(arena, foe, seconds, to=(512.0, 512.0), start=(150.0, 512.0)):
    world = field(arena, a=[("scout", *start, 0.0)], b=[foe])
    crew.new_order(world.machines["a1"], {"action": "scout", "fire": "return", "speed": "full", "to": list(to)})
    world.machines["b1"].order["fire"] = "hold"
    spotted = []

    def look(world):
        if "a1" in world.known["b"] and world.known["b"]["a1"]["seen"]:
            spotted.append(world.t)
    return world, play(world, seconds, look), spotted


def test_a_scout_watches_from_where_it_is_not_seen():
    """On open ground a tank shows from further than a small car does."""
    world, events, spotted = scout_run(FLAT, ("tank", 700, 512, math.pi), 70)
    assert world.known["a"]["b1"]["seen"] and not spotted
    assert not any(e["type"] == "stuck" for e in events)
    far = math.dist(world.machines["a1"].pos[:2], (700, 512))
    assert 300 < far < 520


def test_a_scout_that_is_shot_at_backs_out_of_sight():
    ridge = make_arena(lambda x, y: 9 * math.exp(-((x - 330) / 40) ** 2))
    world, _, _ = scout_run(ridge, ("tank", 700, 512, math.pi), 40)
    m = world.machines["a1"]
    m.hit_at, m.hit_from = world.t, [1.0, 0.0, 0.0]
    before = list(m.pos)
    events = play(world, 14)
    assert [e["type"] for e in events if e.get("unit") == "a1"][0] == "backs_off"
    assert math.dist(before, m.pos) > 10
    foe = world.machines["b1"]
    assert not sight.clear_line(world, sight.eye(world, foe), maths.add(m.pos, [0.0, 0.0, 0.5]))


# -- whole battles ---------------------------------------------------------------------

def test_a_battle_with_cars_goes_on_from_its_state():
    """Played straight through or taken back from JSON every round: the same bits."""
    arena, results = generate_arena(9), []
    commander = {"a": ScriptedCommander("raider", infantry=False), "b": ScriptedCommander("raider", infantry=False)}
    for again in (False, True):
        forces = {s: parts.check_force(CATALOG, arena, s, commander[s].build(CATALOG, arena, s)) for s in SIDES}
        world, out = sim.new_world(CATALOG, arena, forces, 9), []
        while world.outcome is None and world.round < 4:
            given = {s: orders.check_orders(world, s, commander[s].command(sim.view_of(world, s))) for s in SIDES}
            assert not given["a"][1] and not given["b"][1]
            result = sim.play_round(world, {s: given[s][0] for s in SIDES})
            out.append(json.dumps([result.frames, result.events, world.to_dict()]))
            if again:
                world.load_state(json.loads(json.dumps(world.to_dict())))
                world.physics.clear()
        results.append(out)
    assert results[0] == results[1]


def test_the_walls_of_an_open_turret_stop_a_weak_burst():
    """A shell bursts exactly on the wall it hits, whichever way that rounds."""
    hurt = 0
    for seed in range(60):
        world = field(a=[("scout", 500, 500, 0.0)], b=[("tank", 500, 700, 0.0)])
        m = world.machines["a1"]
        centre = next(c for name, c, _, _ in physics.boxes(world, m) if name == "turret")
        strike(world, m, maths.add(centre, [0.1 + seed / 300, 0.75, 0.05]), [0.0, -500.0, 0.0], "turret", "left", ammo="he",
               gun="37", seed=seed)
        hurt += any(state != "ok" for state in m.crew.values())
    assert hurt == 0
