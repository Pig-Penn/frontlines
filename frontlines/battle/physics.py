"""Moving machines and shells (docs/battle-contracts.md section 5).

A machine is one rigid body: position, attitude quaternion, velocity, and spin
in the hull's own frame, so it can pitch, roll, slide and turn over. One tick is
one semi-implicit Euler step:

1. springs and gravity change the speeds;
2. the tracks, or the wheels of a car (``_roll``), then push, brake and grip
   against those new speeds, each contact within its own friction circle, so a
   braked machine is stopped dead instead of creeping;
3. corners of the hull or turret that would enter the ground are stopped at it;
4. machines and houses that touch trade impulses;
5. positions follow from the final speeds.

The springs are soft enough (about 1.3 bounces a second, 5 against the stops)
that one step a tick is stable, so bodies are not sub-stepped.

A machine that has been quiet for a third of a second is frozen until something
moves it. The note of that is ``mind["still"]``: ``[quiet ticks, brake]``.
What the numbers under "physics" in battle.json mean is in section 5 of the
contracts. Everything else kept between ticks (``World.physics``) is worked out from the
specs, the catalog and the arena, and can be thrown away at any time.
"""

from __future__ import annotations

from math import floor, sqrt

from . import sea, works
from .maths import (add, axes, cross, dot, norm, quat_unit, scale, sin_cos, sub, to_body,
                    to_world, unit, wrap)
from .water import holds
from .model import DT, FIGHTING, Bump, Impact, Machine, Shell, Spec, World, munition

OWN_S = 0.1                  # a shell cannot hit its own machine for this long
LIFE_S = 6.0
HOUSE_BELOW = 3.0            # houses reach this far under the ground at their middle
TILTED = 0.8                 # up axis: below this the hull's corners are checked
LYING = 0.3                  # up axis: below this the tracks do not drive
FACES = (("rear", "front"), ("right", "left"), ("bottom", "top"))


# -- what follows from the specs and the arena ------------------------------------

class _Body:
    """The numbers of one spec the hot loop needs."""

    def __init__(self, spec: Spec, catalog: dict):
        rule = catalog["physics"]
        hull, sus, g = spec.hull, catalog["suspension"], rule["gravity"]
        length, width, height = spec.half
        up = hull["hull_up"]
        belly, roof = up - height, up + height
        ix, iy, iz = spec.inertia
        self.spec, self.rule = spec, rule
        self.ram = catalog["ram"]["speed"]
        self.fixed = spec.fixed
        self.mass, self.inertia = spec.mass, spec.inertia
        # an immovable machine takes part in collisions with no give at all
        self.inv_mass = 0.0 if self.fixed else 1 / spec.mass
        self.inv = (0.0, 0.0, 0.0) if self.fixed else (0.0, 0.0, 1 / iz) if "boat" in hull else (1 / ix, 1 / iy, 1 / iz)
        self.travel = sus["travel"]
        self.ground = belly - hull["clearance"]              # z of the ground when parked
        self.low = self.ground - sus["sag"] * sus["travel"]  # z of an unloaded contact
        self.wheels = {at: name for name, at in spec.wheels.items()}        # by contact
        count = len(self.wheels) or 6
        self.k = spec.mass * g / (sus["sag"] * sus["travel"]) / count
        self.stop = self.k * (sus["stop"] - 1)
        self.c = 2 * sus["damping"] * sqrt(self.k * spec.mass / count)
        track = spec.tracks["width"] if spec.tracks else 0.0
        self.arm = width + track / 2
        reach = rule["track_arm"] * hull["length"]
        self.contacts = tuple((x, y) for y in (self.arm, -self.arm) for x in (reach, 0.0, -reach))
        if self.wheels:
            self.contacts = tuple(self.wheels)
            self.front, self.pivot, self.bend = turning(spec)
            self.on_wheels = catalog["wheels"]
        self.half = (length, width + track, height)          # what other machines bump into
        self.up = up
        if self.fixed:                                       # with its shield, or a tank would
            tall = spec.turret["height"] / 2                 # drive over the low mount
            self.half, self.up = (length, width, height + tall), up + tall
        self.radius = norm(self.half) + abs(self.up)
        tread = self.ground + (2 * hull["wheel"] if self.wheels else catalog["track"]["height"])   # their upper edge
        self.points = tuple((sx * length, sy * wide, z)
                            for z, wide in ((belly, width), (roof, width), (tread, width + track))
                            for sx in (1, -1) for sy in (1, -1))
        self.soles = tuple((sx * length, sy * (width + track), self.ground)
                           for sx in (1, -1) for sy in (1, -1))
        self.grip = spec.tracks["grip"] if spec.tracks else rule["hull_friction"]
        self.rolling = spec.tracks["rolling"] if spec.tracks else 0.0
        self.power = spec.engine["power"] * rule["efficiency"] if spec.engine else 0.0
        self.top = hull["top_speed"]
        # the mass that resists a push at the tracks, forward for each track and sideways in all
        self.m_long = 0.5 / (1 / spec.mass + self.low * self.low / iy)
        self.m_side = 1 / (1 / spec.mass + self.low * self.low / ix)


def turning(spec: Spec) -> tuple[float, float, float]:
    """How a car steers: where along the hull its front axle is and the point that
    goes round the middle of its circle (the other axles' middle), and one over that
    circle's radius on full lock. ``circle`` is what the outer front wheel draws."""
    front, *others = spec.hull["axles"]
    pivot = 0.0
    for x in others:
        pivot += x / len(others)
    base, outer = front - pivot, spec.hull["circle"] / 2
    return front, pivot, 1 / (sqrt(outer * outer - base * base) - (spec.hull["width"] + spec.tracks["width"]) / 2)


class _Field:
    """The arena as the hot loop reads it. ``near`` maps 32 m squares to the
    houses a machine there could touch and the woods it could be in."""

    def __init__(self, arena):
        self.arena = arena
        self.houses = []
        for house in arena.houses:
            s, c = sin_cos(house["heading"])
            low = arena.height(house["x"], house["y"]) - HOUSE_BELOW
            tall = house["h"] + HOUSE_BELOW
            half = (house["w"] / 2, house["d"] / 2, tall / 2)
            centre = [house["x"], house["y"], low + tall / 2]
            self.houses.append((centre, ([c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]), half, norm(half)))
        self.near: dict[tuple[int, int], tuple[list, list]] = {}
        for entry in self.houses:
            flat = sqrt(entry[2][0] * entry[2][0] + entry[2][1] * entry[2][1])
            for cell in self._cells(entry[0][0], entry[0][1], flat + 8.0):
                self.near.setdefault(cell, ([], []))[0].append(entry)
        for wood in arena.woods:
            for cell in self._cells(wood["x"], wood["y"], wood["r"]):
                self.near.setdefault(cell, ([], []))[1].append((wood["x"], wood["y"], wood["r"] * wood["r"]))

    @staticmethod
    def _cells(x: float, y: float, r: float) -> list[tuple[int, int]]:
        return [(i, j) for i in range(floor((x - r) / 32), floor((x + r) / 32) + 1)
                for j in range(floor((y - r) / 32), floor((y + r) / 32) + 1)]


NOTHING: tuple[list, list] = ([], [])


def _field(world: World) -> _Field:
    cache = world.physics
    field = cache.get("field")
    if field is None or field.arena is not world.arena:
        field = cache["field"] = _Field(world.arena)
    return field


def _body(world: World, spec: Spec) -> _Body:
    cache = world.physics
    body = cache.get(id(spec))
    if body is None or body.spec is not spec:       # the entry keeps the spec, so ids stay apart
        body = cache[id(spec)] = _Body(spec, world.catalog)
    return body


# -- one tick ----------------------------------------------------------------------

def step(world: World, dt: float = DT) -> list[Impact | Bump]:
    """Move everything by one tick. Bumps come first, in the order of the
    machines, then the impacts in the order of the shells; a shell that met
    something is no longer in ``world.shells``."""
    field = _field(world)
    machines = list(world.machines.values())
    bodies = [_body(world, world.specs[m.spec]) for m in machines]
    awake, boats = [], world.boats
    for m, body in zip(machines, bodies):
        if m.turret != m.want_turret or m.gun != m.want_gun:
            _aim(world, m, body.spec, dt)
        awake.append(sea.speeds(world, m, dt) if m.id in boats else not body.fixed and _speeds(world, field, m, body, dt))
    out = _bumps(world, field, machines, bodies, awake)
    for m, body, moves in zip(machines, bodies, awake):
        if m.id in boats:
            sea.advance(world, m, dt)
        elif moves:
            _advance(m, body.rule, dt)
    if world.shells:
        _shells(world, field, dt, out)
    return out


def _aim(world: World, m: Machine, spec: Spec, dt: float) -> None:
    """Turn the turret and the gun towards where the crew wants them."""
    if m.status != FIGHTING or m.turret_off:
        return
    man = m.crew.get("gunner") or m.crew.get("commander", "ok")     # a small turret has no gunner
    if man == "lost":
        return
    turret = spec.turret
    pace = dt * (world.catalog["crew"]["hurt"] if man == "hurt" else 1.0)
    low, high = turret["elevation"]
    want = m.want_gun
    want = low if want < low else (high if want > high else want)
    most = turret["elevate"] * pace
    gap = want - m.gun
    m.gun = want if -most <= gap <= most else m.gun + (most if gap > 0 else -most)
    ring = m.parts.get("ring", "ok")
    if ring == "out":
        return
    most = turret["traverse"] * (pace / 3 if ring == "damaged" else pace)
    arc = turret["arc"]
    if arc < 3.14:                                  # a mount's gun stays within its arc
        want = wrap(m.want_turret)
        want = -arc if want < -arc else (arc if want > arc else want)
        gap = want - m.turret
    else:
        want = m.want_turret
        gap = wrap(want - m.turret)
    m.turret = wrap(want if -most <= gap <= most else m.turret + (most if gap > 0 else -most))


def _speeds(world: World, field: _Field, m: Machine, body: _Body, dt: float) -> bool:
    """New velocity and spin from springs, gravity, tracks and ground. False
    when the machine is at rest and stays so."""
    vel, spin, rule = m.vel, m.spin, body.rule
    vx, vy, vz = vel
    wx, wy, wz = spin
    driver = m.crew.get("driver", "ok") if m.status == FIGHTING else "lost"
    if driver == "lost":
        brake, asked = max(m.brake, rule["dead_brake"]), False
    else:
        brake = m.brake
        asked = brake < 1 and (m.drive != 0 or m.steer != 0) and m.parts.get("engine", "ok") != "out"
    still = m.mind.get("still")
    if still is not None and (asked or brake < still[1]):
        still = None
    elif still is not None and still[0] >= rule["still_ticks"] and vx == vy == vz == wx == wy == wz == 0:
        return False        # (one that was only nudged takes one step and freezes again)

    # the hull's axes, as maths.axes gives them
    q0, q1, q2, q3 = m.rot
    fx, fy, fz = 1 - 2 * (q2 * q2 + q3 * q3), 2 * (q1 * q2 + q0 * q3), 2 * (q1 * q3 - q0 * q2)
    lx, ly, lz = 2 * (q1 * q2 - q0 * q3), 1 - 2 * (q1 * q1 + q3 * q3), 2 * (q2 * q3 + q0 * q1)
    ux, uy, uz = 2 * (q1 * q3 + q0 * q2), 2 * (q2 * q3 - q0 * q1), 1 - 2 * (q1 * q1 + q2 * q2)
    x0, y0, z0 = m.pos
    size, edge = field.arena.size, rule["wall_at"]
    if not (edge < x0 < size - edge and edge < y0 < size - edge):
        vx += _wall(x0, vx, size, rule) * dt
        vy += _wall(y0, vy, size, rule) * dt
    if field.arena.sea is not None and "sea" in world.catalog:
        ax, ay = holds(world, x0, y0, vx, vy)
        vx, vy = vx + ax * dt, vy + ay * dt
    # velocity in the hull frame; everything below is in that frame
    bx = vx * fx + vy * fy + vz * fz
    by = vx * lx + vy * ly + vz * lz
    bz = vx * ux + vy * uy + vz * uz

    # 1. springs
    arena = field.arena
    heights, cell, top = arena.heights, arena.cell, arena.n - 1
    low, travel, k, stop, c = body.low, body.travel, body.k, body.stop, body.c
    cx, cy, cz = x0 + ux * low, y0 + uy * low, z0 + uz * low
    px, py = bx + wy * low, by - wx * low
    force_x = force_y = force_z = turn_x = turn_y = turn_z = 0.0
    load_l = load_r = deepest = 0.0
    loads = []
    for x, y in body.contacts:
        u, v = (cx + fx * x + lx * y) / cell, (cy + fy * x + ly * y) / cell
        if u < 0 or v < 0 or u >= top or v >= top:
            u, v = min(max(u, 0.0), top - 1e-9), min(max(v, 0.0), top - 1e-9)
        i, j = int(u), int(v)
        u -= i
        v -= j
        row = heights[j]
        a, b = row[i], row[i + 1]
        row = heights[j + 1]
        d, e = row[i], row[i + 1]
        rise = b - a
        twist = e - d - rise
        depth = a + rise * u + (d - a + twist * u) * v - (cz + fz * x + lz * y)
        if depth <= 0:
            continue
        gx, gy = (rise + twist * v) / cell, (d - a + twist * u) / cell
        nz = 1 / sqrt(1 + gx * gx + gy * gy)
        depth *= nz
        n0 = (fz - gx * fx - gy * fy) * nz
        n1 = (lz - gx * lx - gy * ly) * nz
        n2 = (uz - gx * ux - gy * uy) * nz
        if depth > deepest:
            deepest = depth
        load = k * depth - c * ((px - wz * y) * n0 + (py + wz * x) * n1 + (bz + wx * y - wy * x) * n2)
        if depth > travel:
            load += stop * (min(depth, 2 * travel) - travel)
        if n2 < 0.7:                    # springs work along the hull's up axis only, so
            load *= (n2 - 0.3) / 0.4    # they fade out as the hull lies down
        if load <= 0:
            continue
        force_x += load * n0
        force_y += load * n1
        force_z += load * n2
        turn_x += load * (y * n2 - low * n1)
        turn_y += load * (low * n0 - x * n2)
        turn_z += load * (x * n1 - y * n0)
        loads.append((x, y, n0, n1, n2, load))
        if y > 0:
            load_l += load
        else:
            load_r += load
    if wx * wx + wy * wy + wz * wz > 0.25:
        wx, wy, wz = _tumble(body.inertia, wx, wy, wz, dt)
    fall = rule["gravity"] * dt
    push = body.inv_mass * dt
    ix, iy, iz = body.inv
    bx += force_x * push - fall * fz
    by += force_y * push - fall * lz
    bz += force_z * push - fall * uz
    wx += turn_x * ix * dt
    wy += turn_y * iy * dt
    wz += turn_z * iz * dt

    # 2. tracks, or wheels
    powered = False
    if loads and body.wheels:
        woods = field.near.get((int(x0) >> 5, int(y0) >> 5), NOTHING)[1]
        b, w = [bx, by, bz], [wx, wy, wz]
        powered = _roll(world, m, body, loads, b, w, asked, brake, driver, uz,
                        _wooded(woods, x0, y0) or (bool(world.works) and works.drags(world, x0, y0)), dt)
        bx, by, bz = b
        wx, wy, wz = w
    elif loads:
        px, py = bx + wy * low, by - wx * low
        arm, grip, rolling = body.arm, body.grip, body.rolling
        speed_l, speed_r = px - wz * arm, px + wz * arm
        drag_l = drag_r = 0.0
        if uz < LYING:
            asked, brake, grip = False, 1.0, rule["hull_friction"]
        else:
            woods = field.near.get((int(x0) >> 5, int(y0) >> 5), NOTHING)[1]
            for ox, oy, square in woods:
                if (x0 - ox) * (x0 - ox) + (y0 - oy) * (y0 - oy) < square:
                    # the wood holds back what drives through it, not what turns on the spot
                    rolling *= 1 + (rule["wood_drag"] - 1) * min(1.0, abs(px) / 2)
                    break
            if world.works and works.drags(world, x0, y0):
                rolling *= 1 + (world.catalog["works"]["trench"]["drag"] - 1) * min(1.0, abs(px) / 2)
            if m.parts.get("track_l", "ok") == "out":
                drag_l = rule["broken_drag"]
            if m.parts.get("track_r", "ok") == "out":
                drag_r = rule["broken_drag"]
        push_l = push_r = 0.0
        if asked:
            pace = (1 - brake) * (world.catalog["crew"]["hurt"] if driver == "hurt" else 1.0)
            power = body.power * (0.5 if m.parts.get("engine", "ok") == "damaged" else 1.0)
            push_l, push_r = _engine(m, body, pace, power, 0.0 if drag_l else load_l,
                                     0.0 if drag_r else load_r, px, wz)
            powered = push_l != 0 or push_r != 0
        # what the track must do to the ground this tick: the engine's push, then
        # rolling, braking and dragging, which can stop it but never turn it back
        hold = brake * grip + rolling
        sides = []
        for want, load, speed, drag in ((push_l, load_l, speed_l, drag_l), (push_r, load_r, speed_r, drag_r)):
            most = (hold + drag) * load * dt
            want *= dt
            rest = -speed * body.m_long - want
            sides.append((want + (most if rest > most else (-most if rest < -most else rest)))
                         / load if load > 0 else 0.0)
        share_l, share_r = sides
        side = -body.m_side / max(len(loads), 2)
        # rolling tracks give way sideways like a tyre: they hold fully only once
        # they slip at an angle; standing or braked ones hold at once
        slip = rule["side_slip"] * (1 - brake)
        slip_l, slip_r = slip * abs(speed_l), slip * abs(speed_r)
        reach = grip * dt
        force_x = force_y = force_z = turn_x = turn_y = turn_z = 0.0
        for x, y, n0, n1, n2, load in loads:
            s = sqrt(n0 * n0 + n2 * n2)             # along the ground: ahead (t0, 0, t2)
            if s < 1e-6:                            # and to the left (s0, s, s2)
                t0, t2, s = 1.0, 0.0, 0.0
            else:
                t0, t2 = n2 / s, -n0 / s
            s0, s2 = n1 * t2, -n1 * t0
            if y > 0:
                along, ahead, slip = speed_l, share_l * load, slip_l
            else:
                along, ahead, slip = speed_r, share_r * load, slip_r
            sideways = along * s0 + (py + wz * x) * s + (bz + wx * y - wy * x) * s2
            across = side * sideways
            most = reach * load
            if -slip < sideways < slip:
                left = most * abs(sideways) / slip
                across = left if across > left else (-left if across < -left else across)
            if ahead * ahead + across * across > most * most:
                if powered:                         # a driven belt slips along itself, and what
                    if ahead > most:                # it pushes with is not left to hold sideways
                        ahead = most
                    elif ahead < -most:
                        ahead = -most
                    left = sqrt(most * most - ahead * ahead)
                    across = left if across > left else (-left if across < -left else across)
                else:
                    cut = most / sqrt(ahead * ahead + across * across)
                    ahead *= cut
                    across *= cut
            f0 = ahead * t0 + across * s0
            f1 = across * s
            f2 = ahead * t2 + across * s2
            force_x += f0
            force_y += f1
            force_z += f2
            turn_x += y * f2 - low * f1
            turn_y += low * f0 - x * f2
            turn_z += x * f1 - y * f0
        push = body.inv_mass
        bx += force_x * push
        by += force_y * push
        bz += force_z * push
        wx += turn_x * ix
        wy += turn_y * iy
        wz += turn_z * iz

    # 3. the hull itself on the ground
    touching = bool(loads)
    if uz < TILTED or deepest > 0.75 * travel or vel[2] < -5:
        frame = ((fx, fy, fz), (lx, ly, lz), (ux, uy, uz))
        b, w = [bx, by, bz], [wx, wy, wz]
        touching = _corners(arena, m, body, frame, b, w, dt) or touching
        bx, by, bz = b
        wx, wy, wz = w

    vel[0] = vx = bx * fx + by * lx + bz * ux
    vel[1] = vy = bx * fy + by * ly + bz * uy
    vel[2] = vz = bx * fz + by * lz + bz * uz
    spin[0], spin[1], spin[2] = wx, wy, wz

    # 4. quiet for long enough: freeze
    quiet = rule["still_speed"]
    if touching and not powered and vx * vx + vy * vy + vz * vz < quiet * quiet \
            and wx * wx + wy * wy + wz * wz < quiet * quiet:
        count = min(still[0] + 1 if still is not None else 1, rule["still_ticks"])
        m.mind["still"] = [count, brake]
        if count == rule["still_ticks"]:
            vel[0] = vel[1] = vel[2] = spin[0] = spin[1] = spin[2] = 0.0
            return False
    else:
        m.mind.pop("still", None)
    return True


def _wall(at: float, speed: float, size: float, rule: dict) -> float:
    """The arena's soft edge: a push inwards, with something to stop the bounce."""
    edge = rule["wall_at"]
    if at < edge:
        return rule["wall"] * (edge - at) - (3 * speed if speed < 0 else 0.0)
    if at > size - edge:
        return rule["wall"] * (size - edge - at) - (3 * speed if speed > 0 else 0.0)
    return 0.0


def _tumble(inertia, wx: float, wy: float, wz: float, dt: float) -> tuple[float, float, float]:
    """The turning of a free body's spin (Euler's equations), without the energy
    a plain step would add."""
    ix, iy, iz = inertia
    before = ix * wx * wx + iy * wy * wy + iz * wz * wz
    a = wx + (iy - iz) / ix * wy * wz * dt
    b = wy + (iz - ix) / iy * wz * wx * dt
    c = wz + (ix - iy) / iz * wx * wy * dt
    keep = sqrt(before / (ix * a * a + iy * b * b + iz * c * c))
    return a * keep, b * keep, c * keep


def _engine(m: Machine, body: _Body, pace: float, power: float, load_l: float, load_r: float,
            speed: float, spin: float) -> tuple[float, float]:
    """The force the engine and the steering put on each track; ``speed`` is the
    hull's along itself and ``spin`` its rate of turn. The driver asks for a
    speed and a rate of turn. The steering gear takes from one track and gives
    to the other, and has first call on most of the grip and the power; what is left
    drives. A track with no load, or broken, gets nothing."""
    rule, arm = body.rule, body.arm
    ahead = m.drive * body.top * pace * (rule["reverse"] if m.drive < 0 else 1.0)
    turn = m.steer * rule["turn_rate"] * pace
    most = rule["turn_grip"] * body.grip * rule["gravity"]
    if turn * turn * speed * speed > most * most:           # not faster than the grip allows
        turn = most / abs(speed) * (1 if turn > 0 else -1)
    over = abs(ahead) + abs(turn) * arm - body.top
    if over > 0:                                            # the outer track cannot go faster
        ahead -= over if ahead > 0 else -over
    gain = body.mass / 2 / rule["governor_s"]
    both = load_l > 0 and load_r > 0
    grip = body.grip * (min(load_l, load_r) if both else max(load_l, load_r))

    twist = 0.0
    if both or m.steer != 0:            # on one track the driver cannot keep it straight
        twist = gain * (turn - spin) * arm
        most = rule["steer_share"] * grip
        if twist * spin >= 0:
            share = rule["steer_power"] if m.drive != 0 else 1.0
            most = min(most, power * share / 2 / max(abs(spin) * arm, 0.2))
        twist = most if twist > most else (-most if twist < -most else twist)
    push = gain * (ahead - speed)
    most = grip - abs(twist)
    if push * speed >= 0 or abs(speed) < 0.5:
        spare = max(0.0, power - 2 * max(0.0, twist * spin * arm))
        most = min(most, spare / 2 / max(abs(speed), 1.0))
    else:                               # slowing: the engine drags, or the driver brakes to turn back
        most = min(most, rule["engine_brake" if ahead * speed > 0 else "turn_brake"] * grip / body.grip)
    push = most if push > most else (-most if push < -most else push)
    return (push - twist if load_l > 0 else 0.0), (push + twist if load_r > 0 else 0.0)


def _wooded(woods: list, x: float, y: float) -> bool:
    for ox, oy, square in woods:
        if (x - ox) * (x - ox) + (y - oy) * (y - oy) < square:
            return True
    return False


def _roll(world: World, m: Machine, body: _Body, loads: list, b: list, w: list, asked: bool, brake: float,
          driver: str, uz: float, wooded: bool, dt: float) -> bool:
    """What a car's wheels do to it in a tick: ``b`` and ``w``, the velocity and spin
    in the hull frame, are changed in place. True when the engine drives it.

    Every wheel pushes, rolls and brakes along the way it points and holds across
    it, all within its own friction circle. Only the lock of the front wheels
    turns the car, so one that stands does not turn."""
    rule, own, low = body.rule, body.on_wheels, body.low
    grip, rolling = body.grip, body.rolling
    if uz < LYING:
        asked, brake, grip = False, 1.0, rule["hull_friction"]
    speed = b[0] + w[1] * low
    if wooded:
        rolling *= 1 + (own["wood_drag"] - 1) * min(1.0, abs(speed) / 2)
    good = 0.0                                              # the load on the wheels that are left
    for x, y, _, _, _, load in loads:
        if m.parts.get(body.wheels[(x, y)]) != "out":
            good += load
    push = 0.0
    if asked and m.drive != 0 and good > 0:
        pace = (1 - brake) * (world.catalog["crew"]["hurt"] if driver == "hurt" else 1.0)
        power = body.power * (0.5 if m.parts.get("engine", "ok") == "damaged" else 1.0)
        ahead = m.drive * body.top * pace * (own["reverse"] if m.drive < 0 else 1.0)
        push = body.mass / rule["governor_s"] * (ahead - speed)
        if push * speed >= 0 or abs(speed) < 0.5:
            most = min(own["push"] * grip * good, power / max(abs(speed), 1.0))
        else:                                               # slowing: the engine drags, or the driver brakes
            most = rule["engine_brake" if ahead * speed > 0 else "turn_brake"] * good
        push = most if push > most else (-most if push < -most else push)
    bend = m.steer * body.bend
    hold, count = brake * grip + rolling, len(loads)
    along_mass, side_mass = 2 * body.m_long / count, body.m_side / max(count, 2)
    force_x = force_y = force_z = turn_x = turn_y = turn_z = 0.0
    px, py, bz = b[0] + w[1] * low, b[1] - w[0] * low, b[2]
    wx, wy, wz = w
    for x, y, n0, n1, n2, load in loads:
        out = m.parts.get(body.wheels[(x, y)]) == "out"
        c0, c1 = 1.0, 0.0                                   # the way the wheel points, in the hull's plane
        if x == body.front and not out:
            c0, c1 = 1 - y * bend, (x - body.pivot) * bend
        off = c0 * n0 + c1 * n1
        t0, t1, t2 = c0 - n0 * off, c1 - n1 * off, -n2 * off        # and along the ground
        s = sqrt(t0 * t0 + t1 * t1 + t2 * t2)
        if s < 1e-6:
            continue
        t0, t1, t2 = t0 / s, t1 / s, t2 / s
        s0, s1, s2 = n1 * t2 - n2 * t1, n2 * t0 - n0 * t2, n0 * t1 - n1 * t0        # to its left
        vx, vy, vz = px - wz * y, py + wz * x, bz + wx * y - wy * x
        rolls = vx * t0 + vy * t1 + vz * t2
        slides = vx * s0 + vy * s1 + vz * s2
        want = 0.0 if out else push * load / good * dt
        most = (hold + (rule["broken_drag"] if out else 0.0)) * load * dt
        rest = -rolls * along_mass - want                   # it can be stopped, never turned back
        ahead = want + (most if rest > most else (-most if rest < -most else rest))
        most = grip * load * dt
        across = -slides * side_mass
        side = most * own["rim"] if out else most
        slip = own["side_slip"] * (1 - brake) * abs(rolls)  # a rolling tyre holds fully only at an angle
        left = side * abs(slides) / slip if abs(slides) < slip else side
        across = left if across > left else (-left if across < -left else across)
        square = ahead * ahead + across * across
        if square > most * most:
            cut = most / sqrt(square)
            ahead *= cut
            across *= cut
        f0 = ahead * t0 + across * s0
        f1 = ahead * t1 + across * s1
        f2 = ahead * t2 + across * s2
        force_x += f0
        force_y += f1
        force_z += f2
        turn_x += y * f2 - low * f1
        turn_y += low * f0 - x * f2
        turn_z += x * f1 - y * f0
    ix, iy, iz = body.inv
    b[0] += force_x * body.inv_mass
    b[1] += force_y * body.inv_mass
    b[2] += force_z * body.inv_mass
    w[0] += turn_x * ix
    w[1] += turn_y * iy
    w[2] += turn_z * iz
    return push != 0


def _corners(arena, m: Machine, body: _Body, frame, b: list, w: list, dt: float) -> bool:
    """Stop the hull's corners, the tracks' outer edges and the turret's roof at
    the ground, with friction. ``b`` and ``w`` are the velocity and spin in the
    hull frame, changed in place."""
    points = list(body.points)
    (fx, fy, fz), (lx, ly, lz), (ux, uy, uz) = frame
    if uz < 0.5 and not m.turret_off:
        hx, hy, hz = body.spec.turret_half
        tx, _, tz = body.spec.turret_at
        s, c = sin_cos(m.turret)
        points += [(tx + x * c - y * s, x * s + y * c, tz + hz)
                   for x in (hx, -hx) for y in (hy, -hy)]
    if uz < 0.5:                                # the springs have let go by now
        points += body.soles
    x0, y0, z0 = m.pos
    met, worst = [], 0.0
    for r in points:
        x, y, z = r
        gx, gy = x0 + fx * x + lx * y + ux * z, y0 + fy * x + ly * y + uy * z
        gap = z0 + fz * x + lz * y + uz * z - arena.height(gx, gy)
        if gap > 1.0:                           # farther than anything falls in a tick
            continue
        n = to_body(frame, arena.normal(gx, gy))
        gap *= n[0] * fz + n[1] * lz + n[2] * uz
        worst = min(worst, gap)
        arm = (y * n[2] - z * n[1], z * n[0] - x * n[2], x * n[1] - y * n[0])
        met.append((r, n, gap, arm, _give(body, arm)))
    if not met:
        return False
    rule, inv_mass, (ix, iy, iz) = body.rule, body.inv_mass, body.inv
    bounce, friction = rule["restitution"], rule["hull_friction"]
    # where each point's speed towards the ground must end: level with it, or a
    # small bounce off it after a real blow
    goals = []
    for (x, y, z), n, gap, arm, _ in met:
        near = dot(b, n) + dot(w, arm)
        goals.append(-bounce * near if near < -1.0 and gap + near * dt < 0 else -max(gap, 0.0) / dt)
    pushes = [0.0] * len(met)
    for _ in range(4):
        for i, ((x, y, z), n, gap, arm, give) in enumerate(met):
            total = pushes[i] + (goals[i] - dot(b, n) - dot(w, arm)) / give
            total = max(0.0, total)
            j = total - pushes[i]
            if j != 0:
                pushes[i] = total
                _kick(b, w, inv_mass, (ix, iy, iz), (n[0] * j, n[1] * j, n[2] * j), (x, y, z))
            if total > 0:
                _rub(b, w, body, (x, y, z), n, friction * total / 4)
    deep = -0.01 - worst
    if deep > 0:                # it is in the ground: ease it out, paid for with its motion
        (jx, jy, jz), g = body.inertia, rule["gravity"]
        motion = (dot(b, b) + (jx * w[0] * w[0] + jy * w[1] * w[1] + jz * w[2] * w[2]) * inv_mass) / 2
        lift = min(0.3 * deep, motion / g + 0.001 + 0.3 * max(0.0, deep - 0.1))
        m.pos[2] += lift
        if motion > 0:
            keep = sqrt(max(0.0, 1 - lift * g / motion))
            for i in range(3):
                b[i] *= keep
                w[i] *= keep
    for push in pushes:
        if push > 0:
            return True
    return False


def _give(body: _Body, arm) -> float:
    """How much speed an impulse of 1 gives the point it acts on, along itself;
    ``arm`` is the point crossed with the impulse's direction."""
    ix, iy, iz = body.inv
    return body.inv_mass + arm[0] * arm[0] * ix + arm[1] * arm[1] * iy + arm[2] * arm[2] * iz


def _kick(b, w, inv_mass: float, inv, p, r) -> None:
    """Apply the impulse ``p`` at ``r``, all in the hull frame."""
    b[0] += p[0] * inv_mass
    b[1] += p[1] * inv_mass
    b[2] += p[2] * inv_mass
    w[0] += (r[1] * p[2] - r[2] * p[1]) * inv[0]
    w[1] += (r[2] * p[0] - r[0] * p[2]) * inv[1]
    w[2] += (r[0] * p[1] - r[1] * p[0]) * inv[2]


def _rub(b, w, body: _Body, r, n, most: float) -> None:
    """Friction on a point: stop its slide along the ground, with at most ``most``."""
    at = add(b, cross(w, r))
    out = dot(at, n)
    slide = [at[0] - n[0] * out, at[1] - n[1] * out, at[2] - n[2] * out]
    speed = norm(slide)
    if speed < 1e-9:
        return
    way = [slide[0] / speed, slide[1] / speed, slide[2] / speed]
    j = -min(most, speed / _give(body, cross(r, way)))
    _kick(b, w, body.inv_mass, body.inv, (way[0] * j, way[1] * j, way[2] * j), r)


def _advance(m: Machine, rule: dict, dt: float) -> None:
    """Position and attitude follow from the final speeds."""
    vx, vy, vz = vel = m.vel
    wx, wy, wz = spin = m.spin
    fast, most = vx * vx + vy * vy + vz * vz, rule["max_speed"]
    if fast > most * most:
        cut = most / sqrt(fast)
        vx, vy, vz = vel[:] = vx * cut, vy * cut, vz * cut
    fast, most = wx * wx + wy * wy + wz * wz, rule["max_spin"]
    if fast > most * most:
        cut = most / sqrt(fast)
        wx, wy, wz = spin[:] = wx * cut, wy * cut, wz * cut
    pos = m.pos
    pos[0] += vx * dt
    pos[1] += vy * dt
    pos[2] += vz * dt
    a, b, c, d = m.rot
    h = dt / 2
    m.rot = quat_unit((a - (b * wx + c * wy + d * wz) * h, b + (a * wx + c * wz - d * wy) * h,
                       c + (a * wy + d * wx - b * wz) * h, d + (a * wz + b * wy - c * wx) * h))


# -- collisions --------------------------------------------------------------------

def _bumps(world: World, field: _Field, machines: list, bodies: list, awake: list) -> list[Bump]:
    """Machines against each other, houses and field works. ``awake`` gains the ones
    that were at rest and are struck, or have lost their peace to a neighbour."""
    out: list[Bump] = []
    if True not in awake:
        return out
    count = len(machines)
    spots = [(m.pos[0], m.pos[1], m.pos[2], body.radius) for m, body in zip(machines, bodies)]
    for i in range(count):
        a = machines[i]
        x, y, z, r = spots[i]
        for j in range(i + 1, count):
            x2, y2, z2, r2 = spots[j]
            dx, reach = x2 - x, r + r2
            if dx >= reach or -dx >= reach or not (awake[i] or awake[j]):       # most are far apart
                continue
            dy, dz = y2 - y, z2 - z
            if dx * dx + dy * dy + dz * dz >= reach * reach:
                continue
            for near, other in ((i, j), (j, i)):
                if not awake[near] and not bodies[near].fixed and norm(machines[other].vel) > 0.2:
                    machines[near].mind.pop("still", None)      # it may be leaning on the mover
                    awake[near] = True
            b = machines[j]
            speed = _meet(a, bodies[i], b, bodies[j], None)
            if speed is None:
                continue
            for near in (i, j):
                if norm(machines[near].vel) > 0 or norm(machines[near].spin) > 0:
                    awake[near] = True
            if speed[0] > bodies[i].ram:
                out.append(Bump(a.id, b.id, speed[1], speed[0]))
        if awake[i]:
            solid = field.near.get((int(x) >> 5, int(y) >> 5), NOTHING)[0]
            if world.works:
                solid = solid + works.solids(world, x, y, bool(bodies[i].wheels))
            for house in solid:
                dx, dy, reach = house[0][0] - x, house[0][1] - y, r + house[3]
                if dx * dx + dy * dy < reach * reach:
                    speed = _meet(a, bodies[i], None, None, house)
                    if speed is not None and speed[0] > bodies[i].ram:
                        out.append(Bump(a.id, None, speed[1], speed[0]))
    return out


def _meet(a: Machine, body_a: _Body, b: Machine | None, body_b: _Body | None, house):
    """Two boxes, if they overlap: an impulse that stops them closing, friction,
    and a push apart. Returns the closing speed and the place, or None.

    The way apart is the box face with the least overlap; edge against edge is
    left out, which only matters for machines that lie across each other."""
    fa = axes(a.rot)
    ca, ha = add(a.pos, scale(fa[2], body_a.up)), body_a.half
    if house is None:
        fb = axes(b.rot)
        cb, hb = add(b.pos, scale(fb[2], body_b.up)), body_b.half
    else:
        cb, fb, hb, _ = house
    d = sub(cb, ca)
    turn = [[dot(p, q) for q in fb] for p in fa]
    least, normal = 1e9, None
    for i in range(3):
        away = dot(d, fa[i])
        t = turn[i]
        over = ha[i] + abs(t[0]) * hb[0] + abs(t[1]) * hb[1] + abs(t[2]) * hb[2] - abs(away)
        if over <= 0:
            return None
        if over < least:
            least, normal = over, (fa[i] if away >= 0 else scale(fa[i], -1))
    for i in range(3):
        away = dot(d, fb[i])
        over = hb[i] + abs(turn[0][i]) * ha[0] + abs(turn[1][i]) * ha[1] + abs(turn[2][i]) * ha[2] - abs(away)
        if over <= 0:
            return None
        if over < least:
            least, normal = over, (fb[i] if away >= 0 else scale(fb[i], -1))
    n = normal                                              # from a to b
    if b is not None and not (body_a.fixed or body_b.fixed) and abs(n[2]) < 0.5:
        n = _wedge(n, fa, body_a, fb, body_b)
    at = _middle(fa, ca, ha, fb, cb, hb)

    # speeds and what an impulse does, each machine in its own frame
    ra, na = to_body(fa, sub(at, a.pos)), to_body(fa, n)
    va = add(a.vel, to_world(fa, cross(a.spin, ra)))
    give = _give(body_a, cross(ra, na))
    vb, weight_b = [0.0, 0.0, 0.0], 0.0
    if b is not None:
        rb = to_body(fb, sub(at, b.pos))
        vb = add(b.vel, to_world(fb, cross(b.spin, rb)))
        give += _give(body_b, cross(rb, to_body(fb, n)))
        weight_b = body_b.inv_mass
    weight = body_a.inv_mass + weight_b
    if weight == 0:
        return None
    rel = sub(vb, va)
    closing = -dot(rel, n)
    if closing > 0:
        bounce = body_a.rule["restitution"] if closing > 1.0 else 0.0
        j = (1 + bounce) * closing / give
        slide = add(rel, scale(n, closing))
        speed = norm(slide)
        p = scale(n, j)
        if speed > 1e-6:
            way = scale(slide, 1 / speed)
            give = _give(body_a, cross(ra, to_body(fa, way)))
            if b is not None:
                give += _give(body_b, cross(rb, to_body(fb, way)))
            p = sub(p, scale(way, min(body_a.rule["steel_friction"] * j, speed / give)))
        for m, body, frame, r, sign in ((a, body_a, fa, ra, -1), (b, body_b, fb, rb if b else None, 1)):
            if m is None or body.fixed:
                continue
            push = scale(p, sign)
            for i in range(3):
                m.vel[i] += push[i] * body.inv_mass
            _kick([0.0, 0.0, 0.0], m.spin, 0.0, body.inv, to_body(frame, push), r)
    if least > 0.02:                                        # part them, the lighter more
        shift = 0.3 * (least - 0.02) / weight
        for i in range(3):
            a.pos[i] -= n[i] * shift * body_a.inv_mass
            if b is not None:
                b.pos[i] += n[i] * shift * weight_b
    return max(closing, 0.0), at


def _wedge(n, fa, body_a: _Body, fb, body_b: _Body) -> list[float]:
    """The way two hulls push each other. A sloped plate gets under a steeper one
    and lifts it, which is how a ram turns a machine over."""
    slopes = []
    for frame, body, sign in ((fa, body_a, 1), (fb, body_b, -1)):
        x, y = dot(n, frame[0]) * sign, dot(n, frame[1])
        face = "side" if abs(y) > abs(x) else ("front" if x > 0 else "rear")
        slopes.append(body.spec.hull["slope"][face])
    lean = (slopes[0] - slopes[1]) * body_a.rule["wedge"]
    up = fa[2] if lean > 0 else fb[2]
    if up[2] < 0.5:
        return n
    s, c = sin_cos(lean)
    return unit(add(scale(n, c), scale(up, s)))


def _middle(fa, ca, ha, fb, cb, hb) -> list[float]:
    """Where two overlapping boxes touch: the mean of the ends of the pieces of
    each box's edges that lie inside the other."""
    ends = _edges_inside(fa, ca, ha, fb, cb, hb) + _edges_inside(fb, cb, hb, fa, ca, ha)
    if not ends:
        ends = [_nearest(fa, ca, ha, cb), _nearest(fb, cb, hb, ca)]
    x = y = z = 0.0
    for p in ends:
        x, y, z = x + p[0], y + p[1], z + p[2]
    return [x / len(ends), y / len(ends), z / len(ends)]


def _edges_inside(frame, centre, half, frame2, centre2, half2) -> list[list[float]]:
    """The ends, in the world, of what lies inside the second box of the first's edges."""
    ends = []
    middle = to_body(frame2, sub(centre, centre2))          # the first box as the second sees it
    along = [scale(to_body(frame2, frame[i]), half[i]) for i in range(3)]
    for axis in range(3):
        d, u, v = along[axis], along[(axis + 1) % 3], along[(axis + 2) % 3]
        for one, two in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            p = [middle[i] + u[i] * one + v[i] * two for i in range(3)]
            first, last = -1.0, 1.0
            for i in range(3):
                if -1e-12 < d[i] < 1e-12:
                    if not -half2[i] <= p[i] <= half2[i]:
                        last = -2.0
                    continue
                near, far = (-half2[i] - p[i]) / d[i], (half2[i] - p[i]) / d[i]
                if near > far:
                    near, far = far, near
                first, last = max(first, near), min(last, far)
            if first <= last:
                ends += [add(centre2, to_world(frame2, add(p, scale(d, t)))) for t in (first, last)]
    return ends


def _nearest(frame, centre, half, p) -> list[float]:
    """The point of a box nearest to ``p``."""
    q = to_body(frame, sub(p, centre))
    return add(centre, to_world(frame, [max(-h, min(h, v)) for v, h in zip(q, half)]))


# -- guns and shells ---------------------------------------------------------------

def _barrel(world: World, m: Machine) -> tuple[list[float], list[float]]:
    """Where the barrel leaves the turret, and its unit direction."""
    spec = world.spec(m)
    frame = axes(m.rot)
    s, c = sin_cos(m.turret)
    up, flat = sin_cos(m.gun)
    x, _, z = spec.turret_at
    front = spec.turret.get("out", spec.turret["length"] / 2)      # (a mount without walls: where the gun is hung up)
    root = add(m.pos, to_world(frame, (x + c * front, s * front, z)))
    return root, to_world(frame, (c * flat, s * flat, up))


def muzzle(world: World, machine: Machine) -> tuple[list[float], list[float]]:
    """World position of the muzzle and unit direction of the barrel."""
    root, way = _barrel(world, machine)
    return add(root, scale(way, world.spec(machine).gun["length"])), way


def fire(world: World, machine: Machine, ammo: str, direction: list) -> Shell:
    """Put a shell in flight along ``direction`` (a unit vector) and rock the
    machine. Loading, ``fired_at`` and the count of rounds are the crew's."""
    gun, body = world.spec(machine).gun, _body(world, world.spec(machine))
    speed = gun["he"]["velocity"] if ammo == "he" else gun["velocity"]
    at, _ = muzzle(world, machine)
    frame = axes(machine.rot)
    carried = add(machine.vel, to_world(frame, cross(machine.spin, to_body(frame, sub(at, machine.pos)))))
    shell = Shell(id=world.next_shell, by=machine.id, ammo=ammo, gun=_gun_id(world, gun), pos=at,
                  vel=add(scale(direction, speed), carried), muzzle=float(speed))
    world.next_shell += 1
    world.shells.append(shell)
    if not body.fixed:
        root, _ = _barrel(world, machine)
        back = scale(direction, -gun["shell"] * speed * body.rule["recoil"])
        for i in range(3):
            machine.vel[i] += back[i] * body.inv_mass
        _kick([0.0, 0.0, 0.0], machine.spin, 0.0, body.inv, to_body(frame, back),
              to_body(frame, sub(root, machine.pos)))
    return shell


def launch(world: World, by: str, kind: str, at: list, direction: list, ammo: str | None = None) -> Shell:
    """Put a round of a man's weapon (``kind`` in ``small_arms``) in flight from its muzzle
    ``at``. It kicks nobody. ``ammo`` is "he" for a mortar's bomb, which bursts like any HE shell."""
    speed = world.catalog["small_arms"][kind]["velocity"]
    shell = Shell(id=world.next_shell, by=by, ammo=ammo or kind, gun=kind, pos=list(at), vel=scale(direction, speed),
                  muzzle=float(speed))
    world.next_shell += 1
    world.shells.append(shell)
    return shell


def _gun_id(world: World, gun: dict) -> str:
    for name, entry in world.catalog["guns"].items():
        if entry is gun or entry == gun:
            return name
    raise KeyError(f"gun {gun.get('name')!r} is not in the catalog")


def _shells(world: World, field: _Field, dt: float, out: list) -> None:
    """Fly every shell for a tick and find the first thing in its way."""
    from . import air
    g, size, kept = world.catalog["physics"]["gravity"], world.arena.size, []
    past = world.catalog["air"]["visits"]["gone"] if world.planes else 0        # planes fire and are fired at beyond the edge
    for shell in sorted(world.shells, key=lambda s: s.id):
        drag = munition(world.catalog, shell)["drag"]
        start, (vx, vy, vz) = shell.pos, shell.vel
        # the speed halfway through the tick decides the drag (the midpoint rule)
        slow = drag * sqrt(vx * vx + vy * vy + vz * vz) * dt / 2
        mx, my, mz = vx - vx * slow, vy - vy * slow, vz - vz * slow - g * dt / 2
        slow = drag * sqrt(mx * mx + my * my + mz * mz) * dt
        end = [start[0] + mx * dt, start[1] + my * dt, start[2] + mz * dt]
        after = [vx - mx * slow, vy - my * slow, vz - mz * slow - g * dt]
        if shell.age == 0:          # nothing stands between the turret and the muzzle, either
            start = sub(start, scale(unit(shell.vel), munition(world.catalog, shell)["length"]))
        own = (shell.by,) if shell.age < OWN_S - 1e-9 else ()
        found = first_hit(world, start, end, own, _solid_shot(world, shell), shell.age == 0) if world.works \
            else first_hit(world, start, end, own)
        if world.planes:
            met = air.met(world, shell, start, end, dt)
            if met is not None and (found is None or met[0] < found[0]):
                found = (met[0], "plane", met[1], met[2], None)
        shell.age += dt
        if found is not None:
            t, what, unit_id, box, face = found
            shell.pos = add(start, scale(sub(end, start), t))
            shell.vel = [v + (w - v) * t for v, w in zip(shell.vel, after)]
            out.append(Impact(shell, list(shell.pos), list(shell.vel), what, unit_id, box, face))
            continue
        shell.pos, shell.vel = end, after
        if shell.age > munition(world.catalog, shell).get("fuse_s", LIFE_S) or not (-past <= end[0] <= size + past and -past <= end[1] <= size + past):
            out.append(Impact(shell, list(end), list(after), "gone"))
        else:
            kept.append(shell)
    world.shells = kept


# -- lines through the world ---------------------------------------------------------

def _solid_shot(world: World, shell: Shell) -> bool:
    """Whether it goes through sandbags: it does not burst."""
    return shell.ammo == "ap" or (shell.ammo != "he" and "he" not in munition(world.catalog, shell))


def first_hit(world: World, start, end, ignore: tuple = (), solid: bool = False, leaves: bool = False):
    """The first thing on the line from ``start`` to ``end``: ``(t, what, unit,
    box, face)`` with t from 0 to 1 and what "machine", "house", "work", "ground" or "water", or
    None. ``ignore`` holds machine ids. Of a work, unit is its id and box the number of its part;
    ``solid`` and ``leaves`` are as in ``works.ray``."""
    best = None
    t = ray_ground(world.arena, start, end)
    if t is not None:
        best = (t, "ground", None, None, None)
    level = None if world.arena.sea is None else world.arena.sea["level"]
    if level is not None and end[2] < level <= start[2]:
        t = (start[2] - level) / (start[2] - end[2])
        if (best is None or t <= best[0]) and world.arena.height(start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t) < level:
            best = (t, "water", None, None, None)
    t = ray_houses(world, start, end)
    if t is not None and (best is None or t < best[0]):
        best = (t, "house", None, None, None)
    if world.works:
        met = works.ray(world, start, end, solid, leaves)
        if met is not None and (best is None or met[0] < best[0]):
            best = (met[0], "work", met[1].id, str(met[1].n), met[2])
    found = ray_boxes(world, start, end, ignore)
    if found is not None and (best is None or found[0] <= best[0]):
        best = (found[0], "machine", *found[1:])
    return best


def ray_boxes(world: World, start, end, ignore: tuple = ()) -> tuple[float, str, str, str] | None:
    """The first machine box on the line: ``(t, unit, box, face)``, or None. Wrecks
    count; a turret that was thrown off does not."""
    best = None
    d = sub(end, start)
    square = dot(d, d)
    for m in world.machines.values():
        if m.id in ignore:
            continue
        spec = world.specs[m.spec]
        body = _body(world, spec)
        reach = body.radius + spec.turret["height"] + spec.turret["length"] + spec.gun["length"]
        to = sub(m.pos, start)
        t = dot(to, d) / square if square > 0 else 0.0
        t = 0.0 if t < 0 else (1.0 if t > 1 else t)
        gap = (to[0] - d[0] * t, to[1] - d[1] * t, to[2] - d[2] * t)
        if dot(gap, gap) > reach * reach:
            continue
        for name, centre, frame, half in boxes(world, m):
            found = ray_box(start, d, centre, frame, half)
            if found is not None and (best is None or found[0] < best[0]):
                best = (found[0], m.id, name, found[1])
    return best


def ray_houses(world: World, start, end) -> float | None:
    """How far along the line (0 to 1) it meets a house, or None."""
    best = None
    d = sub(end, start)
    square = d[0] * d[0] + d[1] * d[1]
    for centre, frame, half, radius in _field(world).houses:
        x, y = centre[0] - start[0], centre[1] - start[1]
        t = (x * d[0] + y * d[1]) / square if square > 0 else 0.0
        t = 0.0 if t < 0 else (1.0 if t > 1 else t)
        x, y = x - d[0] * t, y - d[1] * t
        if x * x + y * y <= radius * radius:
            found = ray_box(start, d, centre, frame, half)
            if found is not None and (best is None or found[0] < best):
                best = found[0]
    return best


def boxes(world: World, machine: Machine, whole: bool = True) -> list[tuple[str, list, tuple, tuple]]:
    """A machine's boxes in the world: ``(name, centre, axes, half sizes)`` for
    hull, turret, track_l, track_r (or each wheel) and barrel, as far as it has them; of a ``whole``
    boat also its bridge and its second gun."""
    spec, pos = world.spec(machine), machine.pos
    frame = axes(machine.rot)
    f, l, u = frame
    out = [("hull", add(pos, scale(u, spec.hull["hull_up"])), frame, spec.half)]
    if not machine.turret_off:
        s, c = sin_cos(machine.turret)
        around = (add(scale(f, c), scale(l, s)), sub(scale(l, c), scale(f, s)), u)
        out.append(("turret", add(pos, to_world(frame, spec.turret_at)), around, spec.turret_half))
    if spec.wheels:
        r = spec.hull["wheel"]
        half = (r, spec.tracks["width"] / 2, r)
        z = spec.hull["hull_up"] - spec.half[2] - spec.hull["clearance"] + r
        for name, (x, y) in spec.wheels.items():
            if machine.parts.get(name) != "out":            # it lies somewhere behind
                out.append((name, add(pos, to_world(frame, (x, y, z))), frame, half))
    elif spec.tracks is not None:
        length, width, height = spec.half
        half = (length, spec.tracks["width"] / 2, world.catalog["track"]["height"] / 2)
        z = spec.hull["hull_up"] - height - spec.hull["clearance"] + half[2]
        for name, side in (("track_l", 1), ("track_r", -1)):
            out.append((name, add(pos, to_world(frame, (0.0, side * (width + half[1]), z))), frame, half))
    if not machine.turret_off:
        root, way = _barrel(world, machine)
        thick, half = spec.gun["calibre"] / 1000, spec.gun["length"] / 2
        out.append(("barrel", add(root, scale(way, half)), (way, around[1], cross(way, around[1])),
                    (half, thick, thick)))
    return out + sea.extra_boxes(world, machine) if whole and machine.id in world.boats else out


def ray_box(start, d, centre, frame, half) -> tuple[float, str] | None:
    """Where the segment ``start`` + t ``d`` enters a box: (t, face), t from 0 to
    1. From inside it is 0 and the face behind; leaving a face does not count."""
    enter, leave, axis = -1e18, 1e18, 0
    x, y, z = centre[0] - start[0], centre[1] - start[1], centre[2] - start[2]
    for i in range(3):
        f, h = frame[i], half[i]
        gap = x * f[0] + y * f[1] + z * f[2]
        along = d[0] * f[0] + d[1] * f[1] + d[2] * f[2]
        if -1e-12 < along < 1e-12:
            if gap > h or gap < -h:
                return None
            continue
        a, b = (gap - h) / along, (gap + h) / along
        if a > b:
            a, b = b, a
        if a > enter:
            enter, axis = a, i
        if b < leave:
            leave = b
        if enter > leave or leave < 0 or enter > 1:
            return None
    if leave * leave * dot(d, d) < 1e-12:           # it starts on this face and flies away
        return None
    return max(enter, 0.0), FACES[axis][dot(d, frame[axis]) < 0]


def ray_ground(arena, start, end) -> float | None:
    """How far along the line (0 to 1) it meets the ground, or None. Exact: the
    ground under a straight line is a quadratic within each square of the grid,
    and the line is cut where it crosses into the next one."""
    x0, y0, z0 = start
    dx, dy, dz = end[0] - x0, end[1] - y0, end[2] - z0
    cell, height = arena.cell, arena.height
    cuts = [1.0]
    for a, d in ((x0, dx), (y0, dy)):
        if d != 0:
            first, last = (a, a + d) if d > 0 else (a + d, a)
            for i in range(floor(first / cell) + 1, floor(last / cell) + 1):
                t = (i * cell - a) / d
                if 0 < t < 1:
                    cuts.append(t)
    cuts.sort()
    t0, gap0 = 0.0, z0 - height(x0, y0)
    if gap0 <= 0:
        return 0.0
    for t1 in cuts:
        half = (t0 + t1) / 2
        gap1 = z0 + dz * t1 - height(x0 + dx * t1, y0 + dy * t1)
        mid = z0 + dz * half - height(x0 + dx * half, y0 + dy * half)
        # gap = gap0 + b s + a s2 for s from 0 to 1 across this piece
        a, b = 2 * (gap0 + gap1 - 2 * mid), 4 * mid - 3 * gap0 - gap1
        square = b * b - 4 * a * gap0
        if gap1 <= 0 or (a > 0 and b < 0 and square >= 0 and -b < 2 * a):
            below = sqrt(max(square, 0.0)) - b
            return t0 + (t1 - t0) * (min(2 * gap0 / below, 1.0) if below > 0 else 1.0)
        t0, gap0 = t1, gap1
    return None


# -- putting a machine down ----------------------------------------------------------

def rest_pose(world: World, spec: Spec, x: float, y: float, heading: float) -> tuple[list, list]:
    """Position and quaternion of a machine standing at (x, y) facing
    ``heading``, settled on its springs with the brakes on. Other machines are
    not looked at. A mount lies flat on the ground."""
    arena, body = world.arena, _body(world, spec)
    s, c = sin_cos(heading)
    reach, arm = body.contacts[0]                           # (a car's front axle; the springs do the rest)
    if body.fixed:
        reach, arm = spec.half[0], spec.half[1]
    level = [[arena.height(x + c * a - s * b, y + s * a + c * b) for a in (reach, -reach)]
             for b in (arm, -arm)]
    ahead = (level[0][0] - level[0][1] + level[1][0] - level[1][1]) / (4 * reach)
    left = (level[0][0] - level[1][0] + level[0][1] - level[1][1]) / (4 * arm)
    up = unit([-ahead * c + left * s, -ahead * s - left * c, 1.0])
    f = unit([c, s, ahead])
    rot = _quat(f, cross(up, f), up)
    middle = (level[0][0] + level[0][1] + level[1][0] + level[1][1]) / 4
    pos = [x, y, middle - body.ground / up[2]]
    if body.fixed:
        return pos, rot
    m, field = Machine("", "", "", pos, rot), _field(world)
    m.crew["driver"] = "ok"
    for _ in range(240):
        if not _speeds(world, field, m, body, DT):
            break
        _advance(m, body.rule, DT)
    return m.pos, m.rot


def _quat(f, l, u) -> list[float]:
    """The quaternion of the hull with these axes (what ``maths.axes`` undoes)."""
    trace = f[0] + l[1] + u[2]
    if trace > -0.5:
        w = sqrt(1 + trace) / 2
        return quat_unit([w, (l[2] - u[1]) / (4 * w), (u[0] - f[2]) / (4 * w), (f[1] - l[0]) / (4 * w)])
    z = sqrt(max(0.0, 1 - f[0] - l[1] + u[2])) / 2          # facing nearly backwards, upright
    return quat_unit([(f[1] - l[0]) / (4 * z), (u[0] + f[2]) / (4 * z), (l[2] + u[1]) / (4 * z), z])
