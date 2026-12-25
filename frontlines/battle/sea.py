"""Boats (docs/battle-sea-contracts.md, sections 15.4 to 15.7): how they float, go, take in water and sink, and
torpedoes.

A boat is a ``Machine`` like any other; what it has besides is its ``model.Boat`` in ``World.boats``. It moves in the
plane of the water alone: ``Boat.yaw`` and what lies in it say how it lies, and ``Machine.pos`` and ``rot`` follow from
that (``_lies``). Its second gun is a ``Machine`` too, ``Boat.aft``, that is carried along turned to astern, so that a
gunner works it like the gun of any tank; its spec is in ``World.specs`` under ``aft:<side>:<design>``.

Nothing here runs in a battle without boats.
"""

from __future__ import annotations

from dataclasses import replace

from . import water
from .maths import add, axes, length2, quat_axis, quat_mul, quat_unit, sin_cos, sub, to_body, to_world, wrap
from .model import DESTROYED, FIGHTING, Boat, Force, Machine, Spec, Squad, World, munition

HALF_TURN = [0.0, 0.0, 0.0, 1.0]        # about the mast
ALOFT = 0.012                           # how far it leans out of a turn: by speed and rate of turn


def afloat(spec: object) -> bool:
    return isinstance(spec, Spec) and "boat" in spec.hull


def aft_spec(spec: Spec) -> Spec:
    """The second gun of a boat as a machine of its own: a hull with nothing in it."""
    own = spec.aft
    hull = {**spec.hull, "inside": {}, "turret_x": -spec.hull["boat"]["mounts"][1]["x"]}
    del hull["boat"]
    return replace(spec, hull=hull, turret=own["turret"], gun=own["gun"], ammo=own["ammo"], aft=None,
                   armour={"hull": spec.armour["hull"], "turret": own["armour"]})


def _loaded(spec: Spec) -> tuple[dict, str | None]:
    ammo = {kind: spec.ammo[kind] for kind in sorted(spec.ammo)}
    kind = next((kind for kind in (spec.usual, *ammo) if ammo[kind] > 0), None)
    if kind is not None:
        ammo[kind] -= 1
    return ammo, kind


def start(world: World, forces: dict[str, Force]) -> None:
    """The boats of both sides, after ``sim.new_world`` has made their machines."""
    for force in forces.values():
        for entry in force.machines:
            m = world.machines[entry["id"]]
            spec = world.spec(m)
            if not afloat(spec):
                continue
            boat = world.boats[m.id] = Boat(m.id, float(entry["heading"]), torpedoes=int(spec.hull["boat"]["torpedoes"]))
            if spec.aft is not None:
                key = f"aft:{m.spec}"
                if key not in world.specs:
                    world.specs[key] = aft_spec(spec)
                own = world.specs[key]
                ammo, loaded = _loaded(own)
                boat.aft = Machine(m.id, m.side, key, [0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0], parts={part: "ok" for part in own.parts},
                                   crew={seat: "ok" for seat in sorted(own.seats)}, ammo=ammo, loaded=loaded)
            m.pos = [float(entry["x"]), float(entry["y"]), 0.0]
            _lies(world, m, boat, spec)


def _lies(world: World, m: Machine, boat: Boat, spec: Spec) -> None:
    """Height, attitude and the second gun follow from what is in the boat."""
    rule, hull = world.catalog["sea"]["float"], spec.hull["boat"]
    low = rule["deep"] * min(1.5, boat.water / hull["floods"])
    level = world.arena.sea["level"]
    if boat.sunk is not None:
        low += rule["sinks"] * boat.sunk
        ground = world.arena.height(m.pos[0], m.pos[1]) + hull["draught"]
        low = max(0.0, min(low, level - ground))
    m.pos[2] = level - low
    lean = max(-0.5, min(0.5, rule["heel"] * boat.side)) - ALOFT * m.spin[2] * length2(m.vel[0], m.vel[1])
    dips = max(-0.25, min(0.25, rule["dips"] * boat.trim))
    turned = quat_mul(quat_axis([0.0, 0.0, 1.0], boat.yaw), quat_axis([0.0, 1.0, 0.0], dips))
    m.rot = quat_unit(quat_mul(turned, quat_axis([1.0, 0.0, 0.0], -lean)))
    aft = boat.aft
    if aft is not None:
        aft.pos, aft.vel, aft.spin, aft.rot = list(m.pos), list(m.vel), list(m.spin), quat_unit(quat_mul(m.rot, HALF_TURN))
        aft.status, aft.order, aft.hit_at = m.status, m.order, m.hit_at         # (its gunner returns fire too)
        if "under" in m.mind:
            aft.mind["under"] = m.mind["under"]


def share(world: World, uid: str) -> float:
    """How full of water a boat is, 1 when it sinks."""
    boat = world.boats[uid]
    return min(1.0, boat.water / world.spec(world.machines[uid]).hull["boat"]["floods"])


# -- going ---------------------------------------------------------------------------------

def speeds(world: World, m: Machine, dt: float) -> bool:
    """New velocity and spin. False if it lies still."""
    boat, spec, rule = world.boats[m.id], world.spec(m), world.catalog["sea"]["float"]
    hull, arena = spec.hull["boat"], world.arena
    if boat.ramp > 0 and m.status == FIGHTING:              # it lies on the beach until the ramp is up again
        m.vel, m.spin, boat.aground = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], True
        return False
    if boat.aft is not None and (boat.aft.turret != boat.aft.want_turret or boat.aft.gun != boat.aft.want_gun):
        from .physics import _aim
        _aim(world, boat.aft, world.specs[boat.aft.spec], dt)
    s, c = sin_cos(boat.yaw)
    ahead, aside, spin = m.vel[0] * c + m.vel[1] * s, m.vel[1] * c - m.vel[0] * s, m.spin[2]
    driver = m.crew.get("driver", "lost") if m.status == FIGHTING else "lost"
    engine, rudder = m.parts["engine"], m.parts["rudder"]
    works = 0.0 if driver == "lost" or engine == "out" else (0.5 if engine == "damaged" else 1.0) \
        * (world.catalog["crew"]["hurt"] if driver == "hurt" else 1.0) * (1 - rule["slow"] * share(world, m.id))
    top, most = spec.hull["top_speed"], hull["accel"]
    push = most * works * m.drive * (hull["astern"] if m.drive < 0 else 1.0)
    if works and m.brake > 0 and m.drive == 0:              # the screws stop it
        push -= max(-1.0, min(1.0, ahead)) * most * hull["astern"] * m.brake
    push -= most * (0.05 * ahead / top + 0.95 * ahead * abs(ahead) / (top * top))
    ahead += push * dt
    aside -= aside * min(1.0, rule["side"] * dt)
    helm = m.steer if driver != "lost" else 0.0
    want = helm * 2 * ahead / hull["circle"] * {"ok": 1.0, "damaged": 0.5, "out": 0.0}[rudder] + helm * hull["twist"] * works
    spin += (want - spin) * min(1.0, dt / rule["rudder_s"])
    vx, vy = ahead * c - aside * s, ahead * s + aside * c
    size, edge = arena.size, world.catalog["physics"]
    from .physics import _wall
    vx += _wall(m.pos[0], vx, size, edge) * dt
    vy += _wall(m.pos[1], vy, size, edge) * dt
    if boat.sunk is not None:
        vx, vy, spin = vx * (1 - dt), vy * (1 - dt), spin * (1 - dt)
    boat.aground = _touches(world, m, boat, spec)
    if boat.aground:
        n = arena.normal(m.pos[0], m.pos[1])
        flat = length2(n[0], n[1])
        out = (n[0] / flat, n[1] / flat) if flat > 1e-6 else (0.0, 0.0)
        hold = 1 - rule["rubs"] * dt
        vx, vy, spin = vx * hold + out[0] * rule["pushes"] * dt, vy * hold + out[1] * rule["pushes"] * dt, spin * hold
    m.vel, m.spin = [vx, vy, 0.0], [0.0, 0.0, spin]
    return vx * vx + vy * vy > 1e-4 or abs(spin) > 1e-3 or m.drive != 0


def _touches(world: World, m: Machine, boat: Boat, spec: Spec) -> bool:
    """Whether its keel is on the ground."""
    if boat.sunk is not None:
        return False
    s, c = sin_cos(boat.yaw)
    deep = spec.hull["boat"]["draught"]
    return any(world.arena.height(m.pos[0] + x * c, m.pos[1] + x * s) > m.pos[2] - keel
               for x, keel in ((0.0, deep), (0.42 * spec.hull["length"], spec.hull["boat"].get("bow", deep)), (-0.42 * spec.hull["length"], deep)))


def advance(world: World, m: Machine, dt: float) -> None:
    boat = world.boats[m.id]
    m.vel[2] = m.spin[0] = m.spin[1] = 0.0                  # what met it cannot tip it
    m.pos[0] += m.vel[0] * dt
    m.pos[1] += m.vel[1] * dt
    boat.yaw = wrap(boat.yaw + m.spin[2] * dt)
    if boat.sunk is not None:
        boat.sunk += dt
    _lies(world, m, boat, world.spec(m))


# -- holes and water ----------------------------------------------------------------------------

def _tell(world: World, m: Machine, what: str, **more) -> dict:
    return {"type": "sea", "t": round(world.t, 3), "unit": m.id, "what": what, **more}


def _rounded(pos) -> list[float]:
    return [round(v, 2) for v in pos]


def hole(world: World, m: Machine, at: list, size: float, by: str | None) -> list[dict]:
    """A hole at a place in the world, or the nearest place of the hull to it."""
    boat, spec = world.boats[m.id], world.spec(m)
    if boat.sunk is not None or size <= 0:
        return []
    half, up = spec.half, spec.hull["hull_up"]
    x, y, z = to_body(axes(m.rot), sub(at, m.pos))
    spot = [max(-half[0], min(half[0], x)), max(-half[1], min(half[1], y)), max(up - half[2], min(up + half[2], z))]
    boat.holes.append([round(v, 3) for v in (*spot, size)])
    return [_tell(world, m, "hole", pos=_rounded(add(m.pos, to_world(axes(m.rot), spot))), at=_rounded(spot), size=round(size, 3), by=by)]


def shot_through(world: World, m: Machine, at: list, gun: dict, bursts: bool, by: str | None) -> list[dict]:
    """What a shell leaves behind that went through the hull."""
    rule = world.catalog["sea"]["hole"]
    return hole(world, m, at, rule["mm"] * gun["calibre"] * (rule["he"] if bursts else 1.0), by)


def burst(world: World, impact, rng) -> list[dict]:
    """High explosive bursts in the water beside a boat: a seam may open."""
    shell, rule = impact.shell, world.catalog["sea"]["hole"]
    kind = munition(world.catalog, shell)
    if impact.what != "water" or "he" not in kind or shell.ammo == "ap":
        return []
    out, blast = [], kind["he"]["blast"]
    reach = rule["near"] * blast
    for uid in world.boats:
        m = world.machines[uid]
        if length2(m.pos[0] - impact.pos[0], m.pos[1] - impact.pos[1]) > 20 + reach:
            continue
        half, p = world.spec(m).half, to_body(axes(m.rot), sub(impact.pos, m.pos))
        far = length2(max(0.0, abs(p[0]) - half[0]), max(0.0, abs(p[1]) - half[1]))
        if far < reach and rng.random() < rule["odds"] * (1 - far / reach):
            under = [impact.pos[0], impact.pos[1], m.pos[2] - 0.4]
            out += hole(world, m, under, rule["leak"] * blast / 8, shell.by)
    return out


def rammed(world: World, m: Machine, at: list, force: float, by: str | None) -> list[dict]:
    return hole(world, m, [at[0], at[1], m.pos[2]], world.catalog["sea"]["hole"]["ram"] * force, by)


def crew_left(world: World, m: Machine) -> int:
    aft = world.boats[m.id].aft
    return len([1 for crew in (m.crew, aft.crew if aft is not None else {}) for seat in crew if crew[seat] != "lost"])


def why_leave(world: World, m: Machine) -> str | None:
    """The reason its crew has to give it up, if there is one."""
    from .damage import can_move, can_shoot
    aft = world.boats[m.id].aft
    if crew_left(world, m) == 0:
        return "crew lost"
    if not can_move(m) and not can_shoot(m) and (aft is None or not can_shoot(aft)):
        return "cannot move or fire"
    return "fire" if m.fire >= world.catalog["sea"]["fire"]["bail_s"] else None


def second(world: World, rng) -> list[dict]:
    """Once a second: water comes in, pumps throw it out, holes are closed, boats go down."""
    from .damage import _Blow
    events, rule = [], world.catalog["sea"]["hole"]
    for boat in world.boats.values():
        m = world.machines[boat.id]
        hull, boards = world.spec(m).hull["boat"], m.status == FIGHTING
        if boat.cargo is not None and m.status != FIGHTING:
            events += overboard(world, m, boat, rng)
        if boat.aground and "aground" not in m.mind and not hold(world, m.id):       # (a landing craft is made for it)
            m.mind["aground"] = world.t
            events.append(_tell(world, m, "aground", pos=_rounded(m.pos)))
        elif not boat.aground and world.t - m.mind.get("aground", world.t) > 10:
            m.mind.pop("aground")
        if boat.sunk is not None:
            continue
        frame, comes = axes(m.rot), 0.0
        for x, y, z, size in boat.holes:
            deep = world.arena.sea["level"] - m.pos[2] - to_world(frame, (x, y, z))[2]
            much = size * (0.6 + 0.5 * min(deep, 1.5) if deep > 0 else max(0.1, 0.6 + 0.7 * deep))
            comes += much
            boat.side += much * y
            boat.trim += much * x
        if m.fire > rule["burns_s"]:
            comes += rule["burnt"]
        boat.water += comes
        if boards and boat.water > 0:
            pump = hull["pump"] * {"ok": 1.0, "damaged": 0.5, "out": 0.15}[m.parts["pump"]]
            left = max(0.0, boat.water - pump)
            boat.side, boat.trim, boat.water = boat.side * left / boat.water, boat.trim * left / boat.water, left
        if boat.water >= hull["floods"]:
            boat.sunk = 0.0
            events.append(_tell(world, m, "sinks", pos=_rounded(m.pos)))
            m.fire = 0.0
            if m.status != DESTROYED:
                blow = _Blow(world, rng, m.hit_by)
                blow.leave(m, DESTROYED, "sunk")
                events += blow.events
            if boat.cargo is not None:
                events += overboard(world, m, boat, rng)
            continue
        if boards and boat.holes and boat.holes[0][3] < 3:
            whole = len(m.crew) + (len(boat.aft.crew) if boat.aft is not None else 0)
            boat.closing += crew_left(world, m) / whole
            if boat.closing >= hull["plug_s"]:
                boat.closing = 0.0
                events.append(_tell(world, m, "closed", at=boat.holes.pop(0)[:3]))
        elif not boat.holes:
            boat.closing = 0.0
    return events


# -- torpedoes ----------------------------------------------------------------------------------

def launch(world: World, m: Machine, way: float) -> dict:
    """One torpedo leaves the boat towards the bearing ``way``."""
    boat, rule = world.boats[m.id], world.catalog["sea"]["torpedo"]
    s, c = sin_cos(way)
    bow = world.spec(m).half[0] + 1.0
    boat.torpedoes -= 1
    torpedo = {"id": world.next_shell, "by": m.id, "pos": [m.pos[0] + bow * c, m.pos[1] + bow * s], "way": [c, s], "run": 0.0}
    world.next_shell += 1
    world.torpedoes.append(torpedo)
    m.fired_at = world.t
    return _tell(world, m, "torpedo", shell=torpedo["id"], pos=[*_rounded(torpedo["pos"]), round(m.pos[2] - 0.6, 2)],
                 vel=[round(rule["speed"] * c, 2), round(rule["speed"] * s, 2), 0.0], left=boat.torpedoes)


def run(world: World, dt: float, rng) -> list[dict]:
    """One tick of all torpedoes."""
    rule, events, kept, size = world.catalog["sea"]["torpedo"], [], [], world.arena.size
    for torpedo in world.torpedoes:
        x, y = (torpedo["pos"][i] + torpedo["way"][i] * rule["speed"] * dt for i in (0, 1))
        torpedo["pos"], torpedo["run"] = [x, y], torpedo["run"] + rule["speed"] * dt
        met = _met(world, torpedo) if torpedo["run"] > rule["arms"] else None
        if met is not None:
            events += _struck(world, torpedo, met, rule, rng)
        elif torpedo["run"] > rule["range"] or not (0 < x < size and 0 < y < size) or water.depth(world.arena, x, y) < rule["depth"]:
            events.append({"type": "sea", "t": round(world.t, 3), "unit": torpedo["by"], "what": "spent", "shell": torpedo["id"],
                           "pos": [round(x, 2), round(y, 2), round(world.arena.sea["level"], 2)]})
        else:
            kept.append(torpedo)
    world.torpedoes = kept
    return events


def _met(world: World, torpedo: dict) -> Machine | None:
    for uid, boat in world.boats.items():
        if uid == torpedo["by"] or boat.sunk is not None:
            continue
        m, half = world.machines[uid], world.spec(world.machines[uid]).half
        s, c = sin_cos(boat.yaw)
        dx, dy = torpedo["pos"][0] - m.pos[0], torpedo["pos"][1] - m.pos[1]
        if abs(dx * c + dy * s) < half[0] and abs(dy * c - dx * s) < half[1]:
            return m
    return None


def _struck(world: World, torpedo: dict, m: Machine, rule: dict, rng) -> list[dict]:
    from .damage import _Blow
    at = [*torpedo["pos"], m.pos[2] - 0.6]
    m.hit_at, m.hit_from, m.hit_by = world.t, [-torpedo["way"][0], -torpedo["way"][1], 0.0], torpedo["by"]
    m.mind["under"] = world.t
    blow = _Blow(world, rng, torpedo["by"])
    blow.events.append({"type": "sea", "t": round(world.t, 3), "unit": m.id, "what": "struck", "shell": torpedo["id"], "by": torpedo["by"],
                        "pos": _rounded(at)})
    blow.events += hole(world, m, at, rule["hole"], torpedo["by"])
    if m.status == DESTROYED:
        return blow.events
    for part in ("engine", "rudder", "pump", "ammo"):
        if rng.random() < rule["harms"][part] and part in m.parts:          # (a landing craft has no ammunition)
            blow.harm(m, part, True)
    if world.boats[m.id].cargo is not None:
        into_hold(blow, m, at, True, rng)
    aft = world.boats[m.id].aft
    for gun, name in ((m, ""), (aft, "aft_")):
        for seat in gun.crew if gun is not None else ():
            if gun.crew[seat] != "lost" and rng.random() < rule["harms"]["crew"]:
                blow.on = name
                blow.harm(gun, seat, True)
    blow.on = ""
    blow.settle(m)
    return blow.events


# -- those aboard (15.11) -------------------------------------------------------------------------

def hold(world: World, uid: str) -> dict | None:
    """What a boat has room for others in, if it is one that carries."""
    return world.spec(world.machines[uid]).hull["boat"].get("hold")


def embark(world: World, forces: dict[str, Force]) -> None:
    """Those who start aboard go there, after ``sim.new_world`` has made them."""
    for force in forces.values():
        for entry in (*force.machines, *force.squads):
            if "aboard" in entry:
                units = world.machines if entry["id"] in world.machines else world.squads
                world.boats[entry["aboard"]].cargo = units.pop(entry["id"])
    stow(world)


def stow(world: World) -> None:
    """Those aboard are where the boat is, as far on their way out as they have come."""
    for boat in world.boats.values():
        cargo = boat.cargo
        if cargo is None:
            continue
        m = world.machines[boat.id]
        s, c = sin_cos(boat.yaw)
        room = hold(world, boat.id)
        if isinstance(cargo, Squad):
            for i, man in enumerate(cargo.men):             # two by two, the first at the ramp
                x, y = room["to"] - 1.0 - 1.35 * (i // 2) + boat.out, 0.62 if i % 2 == 0 else -0.62
                man.x, man.y = m.pos[0] + x * c - y * s, m.pos[1] + x * s + y * c
                if man.state != "down":
                    man.pose = "run" if 0 < boat.out else "kneel"
            continue
        spec = world.spec(cargo)
        x = (room["from"] + room["to"]) / 2 + boat.out
        cargo.pos = [m.pos[0] + x * c, m.pos[1] + x * s, m.pos[2] + room["floor"] + _stands(world, spec)]
        cargo.rot = quat_unit(quat_axis([0.0, 0.0, 1.0], boat.yaw))
        if x > room["to"]:                                  # down the ramp
            share = min(1.0, (x - room["to"]) / 4)
            ground = world.arena.height(cargo.pos[0], cargo.pos[1]) + _stands(world, spec)
            cargo.pos[2] += (ground - cargo.pos[2]) * share


def _stands(world: World, spec: Spec) -> float:
    """How high above the ground the origin of a machine is."""
    return spec.half[2] + spec.hull["clearance"] - spec.hull["hull_up"]


def release(world: World, m: Machine, boat: Boat) -> dict:
    """Those aboard are ashore, and units like all others from now on."""
    from .physics import rest_pose
    cargo = boat.cargo
    if isinstance(cargo, Squad):
        world.squads[cargo.id] = cargo
    else:
        cargo.pos, cargo.rot = rest_pose(world, world.spec(cargo), cargo.pos[0], cargo.pos[1], boat.yaw)
        world.machines[cargo.id] = cargo
    boat.cargo = None
    return _tell(world, m, "ashore", cargo=cargo.id, pos=_rounded([*(cargo.at() if isinstance(cargo, Squad) else cargo.pos[:2]), m.pos[2]]))


def overboard(world: World, m: Machine, boat: Boat, rng) -> list[dict]:
    """The boat is lost: men swim to where they can stand, if that is not too far; a car goes down with it."""
    from . import foot
    from .damage import _Blow
    rule, cargo, events = world.catalog["sea"], boat.cargo, []
    if isinstance(cargo, Squad):
        for i, man in enumerate(cargo.men):
            x, y = water.near(world.arena, man.x, man.y, rule["men_wade"])
            far = length2(x - man.x, y - man.y)
            if man.state != "down" and rng.random() < far / rule["landing"]["swims"]:
                events += foot.wound(world, cargo, i, True, m.hit_by)
            elif man.state != "down":
                man.x, man.y, man.pose = x, y, "lie"
        events.append(release(world, m, boat))
        return events + foot.settle(world, cargo, m.hit_by)
    # If it lies on the beach the car gets out by the bow, or else it goes down where it stands.
    s, c = sin_cos(boat.yaw)
    out = max(0.5 * (world.spec(m).hull["length"] + world.spec(cargo).hull["length"]) + 0.8, (hold(world, m.id)["from"] + hold(world, m.id)["to"]) / 2 + boat.out)
    x, y = m.pos[0] + out * c, m.pos[1] + out * s
    dry = 5 < x < world.arena.size - 5 and 5 < y < world.arena.size - 5 and water.depth(world.arena, x, y) <= rule["wade"]
    if dry:
        cargo.pos = [x, y, cargo.pos[2]]
    events.append(release(world, m, boat))
    if not dry:
        blow = _Blow(world, rng, m.hit_by)
        blow.leave(cargo, DESTROYED, "sunk")
        events += blow.events
    return events


def into_hold(blow, m: Machine, at: list, bursts: bool, rng) -> None:
    """A shell went through the hull of a boat with others aboard."""
    from . import foot
    world, boat = blow.world, blow.world.boats[m.id]
    cargo, room, rule = boat.cargo, hold(blow.world, m.id), blow.catalog["sea"]["landing"]
    if cargo is None or not room["from"] - 1 < to_body(axes(m.rot), sub(at, m.pos))[0]:
        return
    if isinstance(cargo, Squad):
        for i in range(len(cargo.men)):
            if rng.random() < rule["he" if bursts else "ap"]:
                blow.events += foot.wound(world, cargo, i, rng.random() < 0.6, blow.by)
        blow.events += foot.settle(world, cargo, blow.by)
    elif rng.random() < rule["car"]:
        blow.harm(cargo, "engine", True)


# -- for the files, and the end of a battle --------------------------------------------------------

def pose(world: World) -> list[float]:
    """What the frames do not say of boats (15.10)."""
    out: list[float] = []
    for boat in world.boats.values():
        m, aft = world.machines[boat.id], boat.aft
        out += (round(aft.turret, 3) if aft is not None else round(boat.ramp, 2), round(aft.gun, 3) if aft is not None else 0.0,
                round(m.steer, 2), round(m.drive if m.status == FIGHTING else 0.0, 2), round(share(world, boat.id), 3))
    return out


def cost(world: World, side: str) -> int:
    """What the boats of a side cost that still fight."""
    total = 0
    for uid in world.boats:
        m = world.machines[uid]
        if m.side == side and m.status == FIGHTING:
            total += world.spec(m).cost
    return total


def eye(world: World, m: Machine) -> list[float]:
    """Where its commander looks from."""
    return add(m.pos, to_world(axes(m.rot), world.spec(m).hull["boat"]["eye"]))


def extra_boxes(world: World, m: Machine) -> list[tuple]:
    """The boxes a boat has besides those of every machine: its bridge, and its second gun."""
    from .physics import boxes
    frame, bridge = axes(m.rot), world.spec(m).hull["boat"]["bridge"]
    out = [("bridge", add(m.pos, to_world(frame, bridge["at"])), frame, tuple(v / 2 for v in bridge["size"]))]
    aft = world.boats[m.id].aft
    if aft is not None and not aft.turret_off:
        names = {"turret": "aft", "barrel": "aft_barrel"}
        out += [(names[name], centre, own, half) for name, centre, own, half in boxes(world, aft, False) if name in names]
    return out


