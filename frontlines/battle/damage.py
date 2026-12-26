"""Armour and damage (docs/battle-contracts.md section 6).

There are no health bars. A shell meets a plate at an angle; if it gets
through, it flies on inside with a cloud of fragments, and whatever they cross
is hit. A machine is out of the fight when its crew is gone or leaves it, or
when its ammunition goes up.

``hit`` and ``ram`` settle at once what the blow itself decides, so the machine
that struck gets the credit (``by``). ``burn`` settles what takes time: fire,
seat swaps, lying on its side.
"""

from __future__ import annotations

from dataclasses import replace
from math import floor, sqrt

from .maths import (PI, acos, add, axes, cos, cross, dot, norm, scale, sin_cos, sub, to_body,
                    to_world, unit)
from .model import (ABANDONED, CREW, DESTROYED, DT, FIGHTING, Bump, Impact, Machine, Shell, Spec,
                    World, munition)
from . import sea, works
from .physics import boxes

DEGREES = 180 / PI
MACHINE_STATES = ("ok", "damaged", "out")
CREW_STATES = ("ok", "hurt", "lost")
TIPPED_UP = cos(70 / DEGREES)       # the hull's up axis at 70 degrees (contracts 6.2)
TIPPED_S = 10.0
FLAT = {"front": 0.0, "side": 0.0, "rear": 0.0}
FLATTEST = 0.05                     # cosine of the flattest angle a plate is worked out for


# -- where things are -----------------------------------------------------------

def _box(spec: Spec, m: Machine, name: str) -> tuple[tuple, list, tuple]:
    """The hull or the turret as (axes, centre, half sizes) in the world."""
    frame = axes(m.rot)
    if name == "turret":
        s, c = sin_cos(m.turret)
        f, l, u = frame
        centre = add(m.pos, to_world(frame, spec.turret_at))
        return (add(scale(f, c), scale(l, s)), sub(scale(l, c), scale(f, s)), u), centre, \
            spec.turret_half
    if name == "bridge":
        bridge = spec.hull["boat"]["bridge"]
        return frame, add(m.pos, to_world(frame, bridge["at"])), tuple(v / 2 for v in bridge["size"])
    return frame, add(m.pos, to_world(frame, (0.0, 0.0, spec.hull["hull_up"]))), spec.half


def _span(p, d, centre, half) -> tuple[float, float, int] | None:
    """Where the line p + s x d is inside a box: (enter, leave, axis entered by)."""
    enter, leave, axis = -1e9, 1e9, 0
    for i in range(3):
        gap = centre[i] - p[i]
        if abs(d[i]) < 1e-9:
            if abs(gap) > half[i]:
                return None
            continue
        a, b = (gap - half[i]) / d[i], (gap + half[i]) / d[i]
        if a > b:
            a, b = b, a
        if a > enter:
            enter, axis = a, i
        if b < leave:
            leave = b
    return (enter, leave, axis) if enter <= leave else None


def _face(axis: int, d) -> str:
    """The face a path along ``d`` enters a box by."""
    return (("rear", "front"), ("right", "left"), ("bottom", "top"))[axis][d[axis] < 0]


def _normal(slopes: dict, face: str) -> list[float]:
    """A plate's outward normal in its box's frame, leaning back by its slope."""
    if face == "top":
        return [0.0, 0.0, 1.0]
    if face == "bottom":
        return [0.0, 0.0, -1.0]
    s, c = sin_cos(slopes["side" if face in ("left", "right") else face])
    return {"front": [c, 0.0, s], "rear": [-c, 0.0, s],
            "left": [0.0, c, s], "right": [0.0, -c, s]}[face]


# -- armour ---------------------------------------------------------------------

def _decay(x: float) -> float:
    """e to the power -x for x >= 0, from exact arithmetic only."""
    x = x / 64
    y = 1 - x * (1 - x / 2 * (1 - x / 3 * (1 - x / 4 * (1 - x / 5))))
    for _ in range(6):
        y *= y
    return y


def charged(gun: dict, ammo: str) -> bool:
    """Whether a round of a man's weapon gets through by its charge, as a rocket does, and not
    by its speed: at any range alike, without glancing off, and bursting where it strikes."""
    return ammo not in ("ap", "he") and "he" in gun


def penetration(gun: dict, ammo: str, distance: float) -> float:
    """The mm a shell is expected to get through after flying ``distance`` metres.
    HE bursts, so distance does not weaken it."""
    if ammo == "he":
        return float(gun["he"]["pen"])
    if charged(gun, ammo):
        return float(gun["pen"])
    left = _decay(gun["drag"] * max(0.0, distance))
    return gun["pen"] * left * sqrt(left)


def effective(mm: float, cosine: float) -> float:
    """What ``mm`` of plate is worth when met at an angle with this cosine."""
    c = max(FLATTEST, cosine)
    return mm / (c * sqrt(sqrt(c)))


def ricochet_odds(catalog: dict, calibre: float, mm: float, cosine: float) -> float:
    rule = catalog["ricochet"]          # angles in radians, like the slopes
    if calibre > rule["overmatch"] * mm:
        return 0.0
    angle = acos(max(0.0, cosine))
    return max(0.0, min(1.0, (angle - rule["from"]) / (rule["to"] - rule["from"])))


def plate_odds(catalog: dict, gun: dict, ammo: str, distance: float, mm: float,
               cosine: float) -> tuple[float, float, float]:
    """Expected penetration, effective armour, and the odds (0 to 1) of getting
    through, for one plate met at the angle with this cosine."""
    pen, thick = penetration(gun, ammo, distance), effective(mm, cosine)
    if ammo == "he":
        return pen, thick, 1.0 if pen > thick else 0.0
    low, high = catalog["pen_spread"]
    odds = max(0.0, min(1.0, (high - thick / pen) / (high - low)))
    if charged(gun, ammo):
        return pen, thick, odds
    return pen, thick, odds * (1 - ricochet_odds(catalog, gun["calibre"], mm, cosine))


def chance(world: World, shooter: Machine, target: Machine, ammo: str) -> float:
    """Rough odds that a shell that hits ``target`` as it stands gets through."""
    return chance_from(world, shooter.pos, world.spec(shooter).gun, target, ammo)


def chance_from(world: World, at, gun: dict, target: Machine, ammo: str, only: tuple = ("hull", "turret")) -> float:
    """The same for a shell of ``gun`` that comes from ``at``: the upright plates shown to
    whoever is there, each by the area it shows, of the hull and the turret or ``only`` one of them."""
    spec = world.spec(target)
    path = sub(target.pos, at)
    distance = norm(path)
    path = unit(path)
    total = seen = 0.0
    for box in only:
        if (box == "turret" and target.turret_off) or (box == "hull" and spec.fixed):
            continue        # of a gun behind a shield, the shield is what counts
        frame, _, half = _box(spec, target, box)
        d = to_body(frame, path)
        slopes = (spec.hull if box == "hull" else spec.turret)["slope"]
        for axis, wide in ((0, half[1]), (1, half[0])):
            area = abs(d[axis]) * wide * half[2]
            if area > 0:
                face = _face(axis, d)
                mm = _thickness(spec, box, face)
                seen += area
                total += area * plate_odds(world.catalog, gun, ammo, distance, mm,
                                           -dot(d, _normal(slopes, face)))[2]
    return total / seen if seen > 0 else 0.0


def _thickness(spec: Spec, box: str, face: str) -> float:
    return spec.armour[box]["side" if face in ("left", "right") else face]


# -- condition --------------------------------------------------------------------

def _rounds(m: Machine) -> bool:
    return m.loaded is not None or any(n > 0 for n in m.ammo.values())


def can_move(m: Machine) -> bool:
    """Whether the machine could still drive, whoever is left to do it."""
    if "rudder" in m.parts:                                 # a boat steers with its screws too
        return m.parts["engine"] != "out"
    if "track_l" in m.parts:
        return all(m.parts[part] != "out" for part in ("engine", "track_l", "track_r"))
    if "wheel_l1" not in m.parts or m.parts["engine"] == "out":
        return False
    out = wheels_out(m)
    left = len([part for part in out if part.startswith("wheel_l")])
    return left < 2 and len(out) - left < 2 and not ("wheel_l1" in out and "wheel_r1" in out)


def wheels_out(m: Machine) -> list[str]:
    return [part for part in m.parts if part.startswith("wheel_") and m.parts[part] == "out"]


def _runs(part: str) -> bool:
    """Whether this is a track or a wheel."""
    return part.startswith(("track_", "wheel_"))


def can_shoot(m: Machine) -> bool:
    """A car cannot turn its hull to lay a gun whose turret is jammed."""
    if "wheel_l1" in m.parts and m.parts.get("ring") == "out":
        return False
    return m.parts["breech"] != "out" and m.parts["barrel"] != "out" and _rounds(m)


class _Blow:
    """One hit, ram or second of burning: who did it, the dice, and the events."""

    def __init__(self, world: World, rng, by: str | None):
        self.world, self.catalog, self.rng, self.by = world, world.catalog, rng, by
        self.events: list[dict] = []
        self.on = ""                # "aft_" while it is about the second gun of a boat

    def tell(self, type_: str, **keys) -> None:
        if self.on:
            if "part" in keys:
                keys["part"] = self.on + keys["part"]
            if "box" in keys:
                keys["box"] = {"turret": "aft", "barrel": "aft_barrel"}[keys["box"]]
        self.events.append({"type": type_, "t": round(self.world.t, 3), **keys})

    # -- parts and crew

    def harm(self, m: Machine, part: str, hard: bool, first: bool = True) -> None:
        """The shell (hard) or a fragment (light) crosses a part or a crew member.
        Fire and explosion are drawn once a shell, for the ``first`` thing that
        crosses the part, so the catalog's odds are those of the whole shot."""
        crew = part in CREW
        if crew and m.status != FIGHTING:
            return                                   # they have left it, or died in it
        odds = self.catalog["hits"]["crew" if crew else "machine"]
        states = m.crew if crew else m.parts
        ladder = CREW_STATES if crew else MACHINE_STATES
        step = ladder.index(states[part])
        if step < 2:
            roll = self.rng.random()
            if hard:
                self.set(m, part, 2 if roll < odds["hard"] else step + 1)
            elif roll < odds["light"]:
                self.set(m, part, step + 1)
        if not first:
            return
        weight = 1.0 if hard else odds["light"]
        fire = self.catalog["fire"]
        if part in ("engine", "fuel"):
            engine = self.world.spec(m).engine
            if m.fire == 0 and self.rng.random() < fire[part] * weight * engine["fire"]:
                self.ignite(m)
        elif part == "ammo" and _rounds(m):
            if self.rng.random() < fire["ammo_explode"] * weight:
                self.explode(m)
            elif m.fire == 0 and self.rng.random() < fire["ammo_burn"] * weight:
                self.ignite(m)

    def set(self, m: Machine, part: str, step: int) -> None:
        crew = part in CREW
        state = (CREW_STATES if crew else MACHINE_STATES)[step]
        (m.crew if crew else m.parts)[part] = state
        self.tell("part", unit=m.id, part=part, state=state, by=self.by)

    def ignite(self, m: Machine) -> None:
        if m.fire == 0:
            m.fire = DT
            self.tell("fire", unit=m.id, state="started")

    def explode(self, m: Machine) -> None:
        """The ammunition goes up. The one event stands for everything inside. A turret is
        thrown off; a casemate is part of the hull and stays."""
        rng = self.rng
        launch = [rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(7, 12)]
        launch = [round(v, 2) for v in add(launch, m.vel)]
        for seat in m.crew:
            m.crew[seat] = "lost"
        for part in m.parts:
            if not _runs(part):
                m.parts[part] = "out"
        m.ammo = {kind: 0 for kind in m.ammo}
        m.loaded = None
        m.turret_off = not self.world.spec(m).casemate
        self.tell("explode", unit=m.id, pos=_rounded(m.pos), turret=launch if m.turret_off else None)
        if m.id in self.world.boats:
            aft = self.world.boats[m.id].aft
            if aft is not None:
                aft.crew, aft.loaded = {seat: "lost" for seat in aft.crew}, None
                aft.parts = {part: "out" for part in aft.parts}
            self.events += sea.hole(self.world, m, [m.pos[0], m.pos[1], m.pos[2] - 1], self.world.catalog["sea"]["hole"]["blown"], self.by)
        self.ignite(m)
        self.leave(m, DESTROYED, "ammunition exploded")

    # -- status

    def leave(self, m: Machine, status: str, reason: str) -> None:
        m.status = status
        if m.id in self.world.boats and self.world.boats[m.id].aft is not None:
            self.world.boats[m.id].aft.status = status
        m.swap = {}
        m.drive = m.steer = 0.0
        m.brake = 1.0
        by = self.by or (m.hit_by if m.fire > 0 else None)   # a fire is its starter's work
        self.tell("status", unit=m.id, status=status, reason=reason, by=by)

    def settle(self, m: Machine) -> None:
        """The crew bails out if it has a reason to."""
        if m.status != FIGHTING:
            return
        if m.id in self.world.boats:
            m = self.world.machines[m.id]
            why = sea.why_leave(self.world, m) if m.status == FIGHTING else None
            if why is not None:
                self.leave(m, ABANDONED, why)
            return
        left = len([seat for seat in m.crew if m.crew[seat] != "lost"])
        if left == 0:
            self.leave(m, ABANDONED, "crew lost")
        elif left == 1 and len(m.crew) >= 3:
            self.leave(m, ABANDONED, "one crew member left")
        elif not can_move(m) and not can_shoot(m):
            self.leave(m, ABANDONED, "cannot fire" if self.world.spec(m).fixed
                       else "cannot move or fire")
        elif m.fire >= self.catalog["fire"]["bail_s"]:
            self.leave(m, ABANDONED, "fire")
        elif m.tipped >= TIPPED_S:
            self.leave(m, ABANDONED, "turned over")


def _rounded(pos) -> list[float]:
    return [round(v, 2) for v in pos]


# -- shells -----------------------------------------------------------------------

def hit(world: World, impact: Impact, rng) -> list[dict]:
    """What a shell does to whatever it met. The state is changed in place."""
    shell = impact.shell
    blow = _Blow(world, rng, shell.by)
    if impact.what == "machine":
        m = world.machines[impact.unit]
        if not (m.turret_off and impact.box in ("turret", "barrel")):
            if shell.by not in world.planes:            # from up there it comes from nowhere a crew could turn to
                m.hit_at = world.t
                m.hit_from = scale(unit(impact.vel), -1)
            m.hit_by = shell.by
            if impact.box.startswith("aft"):
                blow.on = "aft_"
                _strike(blow, world.boats[m.id].aft, replace(impact, box="barrel" if impact.box == "aft_barrel" else "turret"))
                blow.on = ""
            else:
                _strike(blow, m, impact)
            blow.settle(m)
        else:           # the turret flew off a moment ago: nothing there, but the shell has its end
            blow.tell("impact", shell=shell.id, pos=_rounded(impact.pos), what="gone")
    if impact.what == "water":
        blow.events += sea.burst(world, impact, rng) if world.boats else []
    elif impact.what != "gone":
        if shell.ammo == "he":
            _blast(blow, impact)
        elif charged(munition(world.catalog, shell), shell.ammo):
            _burst(blow, impact)
    return blow.events


def _strike(blow: _Blow, m: Machine, impact: Impact) -> None:
    world, catalog, rng, shell = blow.world, blow.catalog, blow.rng, impact.shell
    spec, gun, he = world.spec(m), munition(catalog, shell), shell.ammo == "he"
    charge = charged(gun, shell.ammo)
    path, box, face, at = unit(impact.vel), impact.box, impact.face, impact.pos
    if he:
        pen = float(gun["he"]["pen"])
    elif charge:
        pen = gun["pen"] * rng.uniform(*catalog["pen_spread"])
    else:
        r = norm(impact.vel) / shell.muzzle
        pen = gun["pen"] * r * sqrt(r) * rng.uniform(*catalog["pen_spread"])

    def report(result: str, c: float = 1.0, mm: float = 0.0, thick: float = 0.0,
               **more) -> None:
        blow.tell("hit", shell=shell.id, unit=m.id, by=shell.by, pos=_rounded(at), box=box,
                  face=face, angle=round(acos(max(0.0, c)) * DEGREES, 1), armour=round(mm, 1),
                  effective=round(thick, 1), pen=round(pen, 1), result=result, **more)

    if box == "barrel":
        report("barrel")
        if rng.random() < catalog["hits"]["barrel"]["he" if he or charge else "ap"]:
            blow.harm(m, "barrel", True)
        return
    if _runs(box):
        side = "left" if box.startswith(("track_l", "wheel_l")) else "right"
        report("wheel" if spec.wheels else "track", c=-dot(path, to_world(axes(m.rot), _normal(FLAT, face))))
        odds = break_odds(catalog, spec, gun, he or charge)
        if m.parts[box] != "out" and rng.random() < odds:
            blow.set(m, box, 2)
        if he or face != side:
            return
        met = _behind_track(spec, m, side, at, path)
        pen -= catalog["wheels" if spec.wheels else "track"]["absorb"]
        if met is None or pen <= 0:
            return
        box, (at, face) = "hull", met

    frame = _box(spec, m, box)[0]
    slopes = (spec.turret if box == "turret" else spec.hull)["slope"]
    normal = to_world(frame, _normal(slopes, face))
    c = -dot(path, normal)
    mm = _thickness(spec, box, face)
    thick = effective(mm, c)
    if not he and not charge and not shell.bounced:
        if rng.random() < ricochet_odds(catalog, gun["calibre"], mm, c):
            on = _bounce(world, m, impact, frame, face, normal)
            report("ricochet", c, mm, thick, next=on.id, vel=_rounded(on.vel))
            return
    if pen <= thick:
        report("blast" if he else "stopped", c, mm, thick)
        return
    report("through", c, mm, thick)
    if box == "hull" and m.id in world.boats:
        blow.events += sea.shot_through(world, m, at, gun, he or charge, shell.by)
        sea.into_hold(blow, m, at, he or charge, rng)
    spall, count = catalog["spall"], 0
    if mm > 0:              # no plate, no fragments of it
        spare = 1.0 if he else min(1.0, pen / thick - 1)
        count = spall["count"] + (spall["most"] - spall["count"]) * spare
        count = int(count * gun["calibre"] / spall["calibre"] + 0.5)
    _inside(blow, m, box, at, path, count, he, gun.get("behind"))


def break_odds(catalog: dict, spec: Spec, gun: dict, bursts: bool) -> float:
    """How likely a hit is to break a track or a wheel. A bullet goes through a tyre like a
    shell, but it seldom breaks a track (``tracks``)."""
    if bursts:
        return spec.tracks["break"] * catalog["hits"]["track_he"]
    return spec.tracks["break"] * (1.0 if spec.wheels else gun.get("tracks", 1.0))


def _behind_track(spec: Spec, m: Machine, side: str, at, path) -> tuple[list, str] | None:
    """Where a shell that came through a track from the side meets the hull, if
    it does not pass underneath."""
    frame, centre, half = _box(spec, m, "hull")
    p, d = to_body(frame, sub(at, centre)), to_body(frame, path)
    span = _span(p, d, (0.0, 0.0, 0.0), half)
    if span is None or span[1] < 0:
        return None
    if span[0] <= 0:
        return at, side
    return add(at, scale(path, span[0])), _face(span[2], d)


def _bounce(world: World, m: Machine, impact: Impact, frame, face: str, normal) -> Shell:
    """The shell flies on as a new one, started clear of this machine's boxes so
    that it cannot meet them again."""
    old, path = impact.shell, unit(impact.vel)
    path = add(path, scale(normal, -2 * dot(path, normal)))
    outward = to_world(frame, _normal(FLAT, face))
    away = dot(path, outward)
    if away < 0.1:          # the slope sent it over the edge of a box that has no slope
        path = add(path, scale(outward, 0.1 - away))
    path = unit(path)
    clear = 0.0
    for _, centre, box, half in boxes(world, world.machines[m.id]):         # of all of a boat, if it was her second gun
        span = _span(to_body(box, sub(impact.pos, centre)), to_body(box, path), (0.0, 0.0, 0.0), half)
        if span:
            clear = max(clear, span[1])
    speed = norm(impact.vel) * world.catalog["ricochet"]["keeps"]
    shell = Shell(
        id=world.next_shell, by=old.by, ammo=old.ammo, gun=old.gun,
        pos=add(impact.pos, scale(path, clear + 0.02)), vel=scale(path, speed),
        muzzle=old.muzzle, age=old.age, bounced=True)
    world.shells.append(shell)
    world.next_shell += 1
    return shell


def _inside(blow: _Blow, m: Machine, box: str, at, path, count: int, he: bool, behind: float | None = None) -> None:
    """The shell and its fragments fly on inside. Each crosses the box it came
    in by, and the other one if it leaves through the turret ring. A bullet of an AT rifle
    is spent: it harms what it meets only ``behind`` times as often as a gun's shell."""
    spec, rng = blow.world.spec(m), blow.rng
    side = unit(cross(path, [0.0, 0.0, 1.0] if abs(path[2]) < 0.9 else [1.0, 0.0, 0.0]))
    over = cross(side, path)
    rays = [path]
    for _ in range(count):
        s, c = sin_cos(rng.uniform(0, 2 * PI))
        wide = blow.catalog["spall"]["cone"] * sqrt(rng.random())
        rays.append(unit(add(path, add(scale(side, c * wide), scale(over, s * wide)))))
    spaces = []
    bridge = spec.hull["boat"]["bridge"]["inside"] if "boat" in spec.hull else {}
    for name, parts in (("hull", spec.hull["inside"]), ("turret", spec.turret["inside"]), ("bridge", bridge)):
        if name == "bridge" and not parts:
            continue
        if name == "turret" and m.turret_off:
            continue
        frame, centre, half = _box(spec, m, name)
        placed = [(part, [b[i] * half[i] for i in range(3)], [b[i + 3] * half[i] for i in range(3)])
                  for part, b in parts.items()]
        spaces.append((name, frame, to_body(frame, sub(at, centre)), half, placed))
    spaces.sort(key=lambda entry: entry[0] != box)       # the box it entered first
    crossed = []
    for i, ray in enumerate(rays):
        end, met = 0.0, []
        local = [to_body(entry[1], ray) for entry in spaces]
        for d, (_, _, p, half, _) in zip(local, spaces):
            span = _span(p, d, (0.0, 0.0, 0.0), half)
            if span and span[0] <= end + 0.05:
                end = max(end, span[1])
        for d, (_, _, p, _, placed) in zip(local, spaces):
            for part, middle, size in placed:
                span = _span(p, d, middle, size)
                if span and span[1] >= 0 and span[0] <= end:
                    met.append((max(0.0, span[0]), part))
        met.sort()
        if he and i == 0:
            met = met[:1]                               # HE bursts at the first thing it meets
        for _, part in met:
            if i == 0 and behind is not None and rng.random() >= behind:
                continue
            blow.harm(m, part, i == 0, part not in crossed)
            crossed.append(part)
            if m.status == DESTROYED:
                return


def _blast(blow: _Blow, impact: Impact) -> None:
    """An HE shell bursts: tracks and wheels near it may break, and crews in the open are hit."""
    world, catalog, rng = blow.world, blow.catalog, blow.rng
    he = munition(catalog, impact.shell)["he"]
    reach, at = he["blast"], impact.pos
    for m, blow.on in _guns(world):
        spec = world.spec(m)
        if norm(sub(m.pos, at)) > reach + spec.hull["length"]:
            continue
        if spec.tracks is not None:
            for name, centre, frame, half in boxes(world, m):
                if not _runs(name) or m.parts[name] == "out" \
                        or (m.id == impact.unit and name == impact.box):
                    continue
                near = 1 - _distance(to_body(frame, sub(at, centre)), half) / reach
                odds = spec.tracks["break"] * catalog["hits"]["track_he"] \
                    * catalog["hits"]["machine"]["light"] * near * near
                if near > 0 and rng.random() < odds:
                    blow.set(m, name, 2)
        if spec.turret["open"] and m.status == FIGHTING:
            frame, centre, half = _box(spec, m, "turret")
            p = to_body(frame, sub(at, centre))
            for seat in spec.seats:                     # those who stand in it, not the driver
                b = spec.turret["inside"].get(seat)
                if b is None:
                    continue
                to = sub([b[i] * half[i] for i in range(3)], p)
                if not spec.shielded:                   # they stand down in the hull: only the upper body is
                    to[2] = -p[2]                       # in the open, behind the turret's walls
                near = 1 - norm(to) / reach
                if near > 0 and world.works:                # sandbags before them
                    near *= 1 - works.behind(world, at, m.pos[0], m.pos[1])
                if near <= 0:
                    continue
                span = _span(p, to, (0.0, 0.0, 0.0), half)
                if span and span[0] > (0 if spec.shielded else -1e-6) and he["pen"] * near <= _thickness(
                        spec, "turret", _face(span[2], to)):
                    continue                            # behind the shield
                if rng.random() < near:
                    blow.harm(m, seat, rng.random() < near)
        blow.settle(m)
    blow.on = ""


def _guns(world: World) -> list[tuple[Machine, str]]:
    """Every machine, and the second gun of every boat."""
    return [(m, "") for m in world.machines.values()] + [(boat.aft, "aft_") for boat in world.boats.values() if boat.aft is not None]


def _burst(blow: _Blow, impact: Impact) -> None:
    """A rocket bursts where it strikes: crews in the open near it are hit, but for those
    behind a plate that stops it."""
    world, rng, he = blow.world, blow.rng, munition(blow.catalog, impact.shell)["he"]
    for m, blow.on in _guns(world):
        spec = world.spec(m)
        if not spec.turret["open"] or m.status != FIGHTING or m.turret_off \
                or norm(sub(m.pos, impact.pos)) > he["blast"] + spec.hull["length"]:
            continue
        frame, centre, half = _box(spec, m, "turret")
        p = to_body(frame, sub(impact.pos, centre))
        for seat in spec.seats:
            b = spec.turret["inside"].get(seat)
            if b is None:                                   # the driver sits below
                continue
            at = [b[i] * half[i] for i in range(3)]
            if not spec.shielded:                           # only their upper bodies are in the open, as in _blast
                at[2] = 0.0
            near = 1 - norm(sub(at, p)) / he["blast"]
            if world.works:
                near *= 1 - works.behind(world, impact.pos, m.pos[0], m.pos[1])
            if near > 0 and not _behind(spec, half, p, at, he["pen"] * near) and rng.random() < near:
                blow.harm(m, seat, rng.random() < near)
        blow.settle(m)
    blow.on = ""


def _behind(spec: Spec, half, burst, at, pen: float) -> bool:
    """Whether one of the turret's plates is between a burst and a man, both in the turret's
    frame, and stops it. A burst is outside a plate if it is on it, to a centimetre."""
    for axis in range(3):
        for way in (1, -1):
            out, own = burst[axis] * way - half[axis], half[axis] - at[axis] * way
            if out < -0.01 or own <= 0:                     # not outside this plate, or the man is not inside
                continue
            face = (("front", "rear"), ("left", "right"), ("top", "bottom"))[axis][way < 0]
            if _thickness(spec, "turret", face) <= pen:
                continue
            share = max(0.0, out) / (max(0.0, out) + own)       # where the straight way goes through the plate
            if all(abs(burst[i] + (at[i] - burst[i]) * share) <= half[i] + 0.01 for i in range(3) if i != axis):
                return True
    return False


def _distance(p, half) -> float:
    """From a point to the nearest point of a box about the origin; 0 inside it."""
    return norm([max(0.0, abs(p[i]) - half[i]) for i in range(3)])


# -- collisions --------------------------------------------------------------------

def ram(world: World, bump: Bump, rng) -> list[dict]:
    """A collision fast enough to hurt: worse with speed, and for the lighter."""
    rule = world.catalog["ram"]
    if bump.speed <= rule["speed"]:
        return []
    pair = [world.machines[uid] for uid in (bump.a, bump.b) if uid is not None]
    blow = _Blow(world, rng, None)
    blow.tell("ram", units=[m.id for m in pair], speed=round(bump.speed, 2),
              pos=_rounded(bump.pos))
    for m, foe in zip(pair, (pair[1:] + pair[:1]) if len(pair) == 2 else [None]):
        spec = world.spec(m)
        force = bump.speed / rule["speed"] - 1
        blow.by = None
        if foe is not None:
            blow.by, mass = foe.id, world.spec(foe).mass
            force *= 2 * mass / (mass + spec.mass)
        if spec.tracks is not None:
            at = to_body(axes(m.rot), sub(bump.pos, m.pos))
            track = "track_l" if at[1] > 0 else "track_r"
            if spec.wheels:
                track = min(spec.wheels, key=lambda name: norm(sub(at[:2] + [0.0], [*spec.wheels[name], 0.0])))
            if m.parts[track] != "out" and rng.random() < rule["track"] * force:
                blow.set(m, track, 2)
        if m.id in world.boats:
            blow.events += sea.rammed(world, m, bump.pos, force, blow.by)
        if m.status == FIGHTING:
            for seat in m.crew:
                if m.crew[seat] != "lost" and rng.random() < rule["crew"] * force:
                    blow.set(m, seat, CREW_STATES.index(m.crew[seat]) + 1)
        blow.settle(m)
    return blow.events


# -- once a second ------------------------------------------------------------------

def burn(world: World, rng) -> list[dict]:
    """A second passes: fires burn, men change seats, crews bail out."""
    blow = _Blow(world, rng, None)
    fire = world.catalog["fire"]
    for m in world.machines.values():
        fire = world.catalog["sea" if m.id in world.boats else "fire"]
        fire = fire.get("fire", fire)                       # there is more room on a boat, and more hands
        if m.fire > 0:
            m.fire += 1.0
            if m.status == FIGHTING:
                for seat in m.crew:
                    if m.crew[seat] != "lost" and rng.random() < fire["hurt"]:
                        blow.set(m, seat, CREW_STATES.index(m.crew[seat]) + 1)
                if any(state != "lost" for state in m.crew.values()) \
                        and rng.random() < fire["put_out"]:
                    m.fire = 0.0
                    blow.tell("fire", unit=m.id, state="out")
            if m.fire > 0 and _rounds(m) and rng.random() < fire["reach_ammo"]:
                blow.explode(m)
        if m.status == FIGHTING:
            m.tipped = m.tipped + 1.0 if axes(m.rot)[2][2] < TIPPED_UP else 0.0
            blow.settle(m)
        if m.status == FIGHTING:
            _seats(blow, m)
            if m.id in world.boats and world.boats[m.id].aft is not None:
                aft, blow.on = world.boats[m.id].aft, "aft_"
                for seat in aft.crew if m.fire > 0 else ():
                    if aft.crew[seat] != "lost" and rng.random() < fire["hurt"]:
                        blow.set(aft, seat, CREW_STATES.index(aft.crew[seat]) + 1)
                _seats(blow, aft)
                blow.on = ""
    return blow.events


def _seats(blow: _Blow, m: Machine) -> None:
    """One man at a time moves to an empty seat that matters more than his own.
    ``swap["at"]`` is when he will be in it; until then he does neither job."""
    crew, t = m.crew, blow.world.t
    if m.swap:
        seat, old = m.swap["seat"], m.swap["from"]
        if crew[old] == "lost" or crew[seat] != "lost":
            m.swap = {}
        elif t >= m.swap["at"]:
            step = CREW_STATES.index(crew[old])
            m.swap = {}
            blow.set(m, old, 2)
            blow.set(m, seat, step)
        else:
            return
    # Without a gunner's seat the commander works the gun. A lone survivor stays at a gun
    # that works rather than drive, and nobody counts for much where nothing works.
    order = ["driver", "gunner", "commander", "loader"] if "gunner" in crew \
        else ["commander", "driver"]
    useless = []
    if not can_move(m):
        useless.append("driver")
    if not can_shoot(m):
        useless.append("gunner" if "gunner" in crew else "commander")
    order = [s for s in order if s in crew and s not in useless] + [s for s in useless if s in crew]
    for i, seat in enumerate(order):
        if crew[seat] == "lost":
            free = [s for s in order[i + 1:] if crew[s] != "lost"]
            if free:
                m.swap = {"seat": seat, "from": free[-1], "at": t + blow.catalog["crew"]["swap_s"]}
            return
