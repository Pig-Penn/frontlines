"""Field works: sandbag walls, trenches, bunkers, barbed wire and tank obstacles
(docs/battle-works-contracts.md, section 13 of the battle contracts).

What lies where is in ``Arena.works`` and never changes. What is left of each part
is in ``World.works``: ``{id: [strength left, ...]}``, 0 for a part that is gone. A battle
without works has neither, and every caller asks ``if world.works`` first, so it plays as
if this module were not there. ``digging`` puts the works on the field.

A part is a rectangle on the ground: ``heading`` is the way it faces, ``size`` is how deep it
is that way, how long across it, and how high (how deep down, for a trench).
"""

from __future__ import annotations

from math import floor, sqrt

from .maths import length2, sin_cos, sub
from .model import FIGHTING, Impact, Machine, Man, Squad, World, munition

SHELTERS = ("trench", "bunker", "wall")     # what a squad can take up
BELOW = 1.0                 # metres that solid works reach under the ground
TALL = 2.0                  # at least so high they are for what drives into them


class Part:
    """One part of a work, with what the hot loops need worked out."""

    __slots__ = ("id", "kind", "n", "x", "y", "c", "s", "deep", "long", "high", "ground", "r", "heading")

    def __init__(self, arena, work: dict, n: int):
        self.id, self.kind, self.n = work["id"], work["kind"], n
        self.x, self.y, self.heading = work["parts"][n]
        self.s, self.c = sin_cos(self.heading)
        deep, long, self.high = work["size"]
        self.deep, self.long = deep / 2, long / 2
        self.ground = arena.height(self.x, self.y)
        self.r = length2(self.deep, self.long)

    def local(self, x: float, y: float) -> tuple[float, float]:
        """How far a point lies ahead of the part's middle and to its left."""
        dx, dy = x - self.x, y - self.y
        return dx * self.c + dy * self.s, dy * self.c - dx * self.s

    def at(self, ahead: float, left: float) -> tuple[float, float]:
        return self.x + ahead * self.c - left * self.s, self.y + ahead * self.s + left * self.c

    def holds(self, x: float, y: float, pad: float = 0.0) -> bool:
        u, v = self.local(x, y)
        return -self.deep - pad < u < self.deep + pad and -self.long - pad < v < self.long + pad

    def away(self, x: float, y: float) -> float:
        """Metres from a point to the nearest edge; 0 inside."""
        u, v = self.local(x, y)
        return length2(max(0.0, abs(u) - self.deep), max(0.0, abs(v) - self.long))

    def box(self) -> tuple:
        """As ``foot`` has solid things: (x, y, cos, sin, half length, half width)."""
        return self.x, self.y, self.c, self.s, self.deep, self.long

    def solid(self, high: float) -> tuple:
        """As ``physics`` has a house: (centre, axes, half sizes, radius)."""
        half = (self.deep, self.long, (high + BELOW) / 2)
        return [self.x, self.y, self.ground + (high - BELOW) / 2], \
            ([self.c, self.s, 0.0], [-self.s, self.c, 0.0], [0.0, 0.0, 1.0]), half, \
            sqrt(self.r * self.r + half[2] * half[2])

    def crossed(self, ax: float, ay: float, bx: float, by: float) -> bool:
        """Whether the straight way from a to b goes over it."""
        (u, v), (p, q) = self.local(ax, ay), self.local(bx, by)
        enter, leave = 0.0, 1.0
        for a, d, half in ((u, p - u, self.deep), (v, q - v, self.long)):
            if -1e-9 < d < 1e-9:
                if not -half < a < half:
                    return False
                continue
            t, w = (-half - a) / d, (half - a) / d
            if t > w:
                t, w = w, t
            enter, leave = max(enter, t), min(leave, w)
        return enter < leave


class _Lie:
    """The works of an arena, ready to be asked. ``near`` maps 32 m squares to the parts that
    are in them or within 8 m."""

    def __init__(self, world: World):
        self.arena = world.arena
        self.rule = world.catalog["works"]
        self.works = {work["id"]: [Part(world.arena, work, n) for n in range(len(work["parts"]))]
                      for work in world.arena.works}
        self.near: dict[tuple[int, int], list[Part]] = {}
        parts = [part for own in self.works.values() for part in own]
        for part in parts:
            r = part.r + 8.0
            for i in range(floor((part.x - r) / 32), floor((part.x + r) / 32) + 1):
                for j in range(floor((part.y - r) / 32), floor((part.y + r) / 32) + 1):
                    self.near.setdefault((i, j), []).append(part)
        self.tall = [(part, part.solid(part.high), part.solid(1.0)) for part in parts
                     if part.kind in ("bunker", "wall", "teeth")]                   # what stops sight or shells


def lie(world: World) -> _Lie:
    held = world.physics.get("works")
    if held is None or held.arena is not world.arena:
        held = world.physics["works"] = _Lie(world)
    return held


def start(world: World) -> None:
    """All works whole, as a battle begins."""
    if "works" in world.catalog:
        rule = world.catalog["works"]
        world.works = {work["id"]: [float(rule[work["kind"]].get("strength", 1.0))] * len(work["parts"])
                       for work in world.arena.works}


def left(world: World, part: Part) -> float:
    return world.works[part.id][part.n]


def cracked(world: World, part: Part) -> bool:
    return left(world, part) < 0.5 * world.catalog["works"][part.kind].get("strength", 1.0)


def beside(world: World, x: float, y: float) -> list[Part]:
    """The parts near a point."""
    return lie(world).near.get((floor(x / 32), floor(y / 32)), [])


def inside(world: World, x: float, y: float) -> Part | None:
    """The part of a trench, or the bunker that still stands, that a man at a point is in."""
    for part in beside(world, x, y):
        if part.kind == "trench" and part.holds(x, y, 0.15) \
                or part.kind == "bunker" and part.holds(x, y) and left(world, part) > 0:
            return part
    return None


# -- men in them ---------------------------------------------------------------------

EYES = {"trench": (0.5, -0.4), "bunker": (1.3, 0.7)}        # above the ground: on his feet, and down
BODY = {"trench": (0.3, -0.7), "bunker": (1.25, 0.5)}


def height(world: World, x: float, y: float, pose: str, table: dict) -> float | None:
    """How high above the ground the eyes (``EYES``) or the body (``BODY``) of a man in a trench or
    bunker are; None if he is in neither. Down there he is below the ground."""
    part = inside(world, x, y)
    return None if part is None else table[part.kind][pose != "stand"]


def hidden(world: World, man: Man) -> bool:
    """Whether he is in a trench or a bunker."""
    return inside(world, man.x, man.y) is not None


def at_slit(world: World, man: Man) -> bool:
    """Whether there is room for him to fire: in a bunker only for those in front."""
    part = inside(world, man.x, man.y)
    return part is None or part.kind != "bunker" or part.local(man.x, man.y)[0] > 0.3


def steady(world: World, squad: Squad) -> float:
    """What share of the fright of fire the men of a squad feel where they are."""
    total, men = 0.0, squad.up()
    for man in men:
        part = inside(world, man.x, man.y)
        total += 1.0 if part is None else world.catalog["works"][part.kind]["calm"]
    return total / len(men) if men else 1.0


def slows(world: World, x: float, y: float) -> float:
    """What share of his speed a man keeps here."""
    keep = 1.0
    for part in beside(world, x, y):
        if part.kind in ("wire", "wall") and left(world, part) > 0 and part.holds(x, y):
            keep = min(keep, world.catalog["works"][part.kind]["men"])
    return keep


def door(part: Part, out: float = 1.6) -> tuple[float, float]:
    """A place before the door of a bunker, ``out`` metres behind its back wall."""
    return part.at(-part.deep - out, 0.0)


def through_door(world: World, x: float, y: float, ax: float, ay: float) -> tuple[float, float, Part | None]:
    """Where to make for on the way to (ax, ay) with a bunker at either end, and the bunker whose
    walls do not count for that."""
    here, there = inside(world, x, y), inside(world, ax, ay)
    here = here if here is not None and here.kind == "bunker" else None
    there = there if there is not None and there.kind == "bunker" else None
    if here is not None:
        return (ax, ay, here) if here is there else (*door(here), here)
    if there is not None:
        u, v = there.local(x, y)
        if u < 0 and abs(v) < 0.9 and u > -there.deep - 3:
            return ax, ay, there
        return (*door(there), None)
    for part in beside(world, x, y):                # just out of the door
        if part.kind == "bunker" and left(world, part) > 0:
            u, v = part.local(x, y)
            if -part.deep - 1.2 < u < -part.deep + 0.1 and abs(v) < 0.9 and part.local(ax, ay)[0] < u:
                return ax, ay, part
    return ax, ay, None


def way_in(world: World, wid: str, x: float, y: float) -> tuple[float, float]:
    """Where a squad goes that is to take up a work at (x, y): there, or to the door of a bunker."""
    part = lie(world).works[wid][0]
    return door(part) if part.kind == "bunker" and left(world, part) > 0 else (x, y)


def on_his_way(world: World, man: Man, spot) -> bool:
    """Whether a man who gets on slowly gets on all the same: he is in wire or on a wall, or has his
    place in a bunker and is not in it yet."""
    there = inside(world, spot[0], spot[1])
    return slows(world, man.x, man.y) < 1 or (
        there is not None and there.kind == "bunker" and not there.holds(man.x, man.y))


def walls(world: World, x: float, y: float, reach: float) -> list[tuple]:
    """The bunkers near a point, as ``foot`` has solid things."""
    return [parts[0].box() for parts in lie(world).works.values() if parts[0].kind == "bunker"
            and abs(parts[0].x - x) < reach and abs(parts[0].y - y) < reach]


# -- cover ---------------------------------------------------------------------------

def _faces(rule: dict, u: float, v: float) -> str:
    """Which way out of a bunker leads to (u, v) from the middle of it: slit, door or none."""
    far = max(length2(u, v), 1e-6)
    return "slit" if u >= rule["arc_cos"] * far else "door" if -u >= rule["door_cos"] * far else ""


def cover(world: World, x: float, y: float, threat) -> float:
    """What share of the fire from ``threat`` (x, y, z) works stop before a man at (x, y)."""
    rules, best = world.catalog["works"], 0.0
    parts = beside(world, x, y)
    if not parts:
        return best
    part = inside(world, x, y)
    if part is not None:
        rule, (u, v) = rules[part.kind], part.local(threat[0], threat[1])
        if part.kind == "bunker":
            way = _faces(rule, u, v)
            return 1.0 if not way else rule["back"] if way == "door" else rule["cracked" if cracked(world, part) else "cover"]
        u, v = u - part.local(x, y)[0], v - part.local(x, y)[1]
        far = max(length2(u, v), 0.1)
        if (threat[2] - world.arena.height(x, y)) > rule["steep"] * far:
            return rule["above"]                            # he looks down into it
        return rule["along"] if abs(v) > rule["along_cos"] * far else rule["cover"]
    dx, dy = threat[0] - x, threat[1] - y
    far = max(length2(dx, dy), 0.1)
    reach = min(far, 4.0) / far
    for part in parts:
        if part.kind == "wall" or part.kind == "bunker":
            share = rules["wall"]["cover"] if part.kind == "wall" or left(world, part) <= 0 else 1.0
            if part.kind == "wall" and left(world, part) <= 0:
                continue
        elif part.kind in ("teeth", "hedgehogs") and left(world, part) > 0:
            share = rules[part.kind]["cover"]
        else:
            continue
        if share > best and part.crossed(x, y, x + dx * reach, y + dy * reach):
            best = share
    return best


# -- lines of sight and shells ---------------------------------------------------------

def _gap(d, square: float, solid: tuple, start) -> bool:
    """Whether a line passes anywhere near a solid thing."""
    x, y = solid[0][0] - start[0], solid[0][1] - start[1]
    t = (x * d[0] + y * d[1]) / square if square > 0 else 0.0
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    x, y = x - d[0] * t, y - d[1] * t
    return x * x + y * y > solid[3] * solid[3]


def open_line(world: World, a, b) -> bool:
    """Whether works let one see, and fire bullets, from ``a`` to ``b``. Whoever is close
    behind a sandbag wall looks and is seen over it. Out of a bunker the way leads through its slit or
    its door. Whoever is down in a trench sees and is seen only from close by."""
    from .physics import ray_box
    held = lie(world)
    for own, other in ((a, b), (b, a)):
        for part in held.near.get((floor(own[0] / 32), floor(own[1] / 32)), ()):
            if part.kind == "trench" and own[2] < world.arena.height(own[0], own[1]) - 0.1 and part.holds(own[0], own[1], 0.15):
                close = held.rule["trench"]["close"]
                if length2(own[0] - other[0], own[1] - other[1]) > close:
                    return False
    d = sub(b, a)
    square, near = d[0] * d[0] + d[1] * d[1], held.rule["wall"]["near"]
    for part, whole, ruin in held.tall:
        if part.kind == "teeth" or _gap(d, square, whole, a):
            continue
        stands = left(world, part) > 0
        if part.kind == "bunker" and stands:
            ends = part.holds(a[0], a[1], -0.05), part.holds(b[0], b[1], -0.05)     # not what bursts on its wall
            if ends == (True, True):
                continue
            if True in ends:
                own, other = (a, b) if ends[0] else (b, a)
                way = _faces(held.rule["bunker"], *part.local(other[0], other[1]))
                if not way or (way == "slit" and own[2] < part.ground + 0.75):
                    return False
                continue
        elif part.kind == "wall" and (not stands or part.away(a[0], a[1]) < near or part.away(b[0], b[1]) < near):
            continue
        if ray_box(a, d, *(whole if stands else ruin)[:3]) is not None:
            return False
    return True


def ray(world: World, start, end, solid: bool = False, leaves: bool = False) -> tuple[float, Part, str] | None:
    """The first work that stops a shell on its way: how far along (0 to 1), which and by which face.
    ``solid`` shot goes through sandbags. A shell that ``leaves`` its gun flies over the wall the gun
    stands behind; one that begins in a bunker is on its way out of the slit."""
    from .physics import ray_box
    held, best = lie(world), None
    d = sub(end, start)
    square, near = d[0] * d[0] + d[1] * d[1], held.rule["wall"]["near"]
    for part, whole, ruin in held.tall:
        if _gap(d, square, whole, start):
            continue
        stands = left(world, part) > 0
        if part.kind == "wall" and (solid or not stands or (leaves and part.away(start[0], start[1]) < near)):
            continue
        if part.kind == "bunker" and stands and part.holds(start[0], start[1]) and start[2] < part.ground + part.high:
            continue                                        # not a bomb that comes down on the roof
        met = ray_box(start, d, *(whole if stands or part.kind == "teeth" else ruin)[:3])
        if met is not None and (best is None or met[0] < best[0]):
            best = (met[0], part, met[1])
    return best


def reaches(world: World, start, end, solid: bool, room: float) -> bool:
    """Whether a shell from a gun gets to within ``room`` metres of a place, past the works."""
    met = ray(world, start, end, solid, True)
    if met is None:
        return True
    rest = 1 - met[0]
    return rest * length2(end[0] - start[0], end[1] - start[1]) < room


def mark(world: World, spot: list, frm) -> list:
    """Where to lay a gun that fires at men at ``spot``: at the slit of a bunker, or at its middle."""
    part = inside(world, spot[0], spot[1])
    if part is None or part.kind != "bunker":
        return spot
    if _faces(world.catalog["works"]["bunker"], *part.local(frm[0], frm[1])) == "slit":
        return [*part.at(part.deep, 0.0), part.ground + world.catalog["works"]["bunker"]["slit"][2]]
    return [part.x, part.y, part.ground + 0.6 * part.high]


# -- driving ---------------------------------------------------------------------------

def solids(world: World, x: float, y: float, wheels: bool) -> list[tuple]:
    """What a machine at a point may drive into, as ``physics`` has houses. Tracks go over
    sandbags, wheels do not."""
    out = []
    for part in beside(world, x, y):
        if part.kind in ("bunker", "teeth") or (left(world, part) > 0 and (
                part.kind == "hedgehogs" or (wheels and part.kind == "wall"))):
            out.append(part.solid(max(TALL, part.high)))
    return out


def drags(world: World, x: float, y: float) -> bool:
    """Whether a machine at a point is held back: by a trench, or by wire that is still whole."""
    for part in beside(world, x, y):
        if part.kind == "trench" and part.holds(x, y, 2.0) \
                or part.kind == "wire" and part.holds(x, y, 1.0) and left(world, part) > 0:
            return True
    return False


def trench_ahead(world: World, x: float, y: float, way: float) -> bool:
    """Whether a driver has a trench before him that he must take slowly."""
    s, c = sin_cos(way)
    return any(part.kind == "trench" and part.holds(x + far * c, y + far * s, 2.0)
               for far in (0.0, 5.0, 10.0) for part in beside(world, x + far * c, y + far * s))


def blocks(arena, wheels: bool, men: bool) -> list[tuple]:
    """What the route finder goes round, as (x, y, cos, sin, half deep, half long, radius): a row of
    obstacles is one thing. It knows the works as they were at the beginning."""
    out = []
    for work in arena.works:
        kind = work["kind"]
        if kind == "bunker" or (not men and (kind in ("hedgehogs", "teeth") or wheels)):
            parts = work["parts"]
            if kind in ("hedgehogs", "teeth"):
                (ax, ay, _), (bx, by, _) = parts[0], parts[-1]
                s, c = sin_cos(work["heading"])
                long = length2(bx - ax, by - ay) / 2 + work["size"][1] / 2
                out.append(((ax + bx) / 2, (ay + by) / 2, c, s, work["size"][0] / 2, long))
            else:
                for x, y, heading in parts:
                    s, c = sin_cos(heading)
                    out.append((x, y, c, s, work["size"][0] / 2, work["size"][1] / 2))
    return [(*box, length2(box[4], box[5])) for box in out]


def hinders(arena, wheels: bool, men: bool) -> list[tuple[Part, float]]:
    """What a way across it costs more, in metres: wire for men, for tracks a trench, and sandbags
    that somebody may still want."""
    costs = {} if wheels else {"wire": 45.0} if men else {"trench": 25.0, "wall": 40.0}
    return [(Part(arena, work, n), costs[work["kind"]]) for work in arena.works if work["kind"] in costs
            for n in range(len(work["parts"]))]


# -- how they go to pieces ---------------------------------------------------------------

def _tell(world: World, part: Part, state: str, by: str | None, how: str) -> dict:
    return {"type": "work", "t": round(world.t, 3), "work": part.id, "part": part.n, "state": state, "by": by, "how": how,
            "pos": [round(part.x, 2), round(part.y, 2), round(part.ground, 2)]}


def _harm(world: World, part: Part, much: float, by: str | None, how: str = "shell") -> list[dict]:
    """Take ``much`` off the strength of a part, and say so if its state changes. ``how`` is what did it:
    a ``shell`` or ``tracks``."""
    held, whole = left(world, part), world.catalog["works"][part.kind].get("strength", 1.0)
    if held <= 0 or much <= 0:
        return []
    now = world.works[part.id][part.n] = max(0.0, held - much)
    if now <= 0:
        world.physics.pop("lines", None)                    # who sees whom is to be found out again
        for squad in world.squads.values() if part.kind == "wall" else ():
            if squad.mind.get("post", {}).get("work") == part.id:
                squad.mind["post"]["men"] = 0               # as after losses: they close up behind what is left
        return [_tell(world, part, "broken", by, how)]
    if part.kind == "bunker" and now < whole / 2 <= held:
        return [_tell(world, part, "cracked", by, how)]
    return []


def crush(world: World) -> list[dict]:
    """What the machines on tracks that are moving now flatten: sandbags and wire."""
    from .foot import _footprint, _inside
    events: list[dict] = []
    for m in world.machines.values():
        spec = world.spec(m)
        if spec.tracks is None or spec.wheels or m.vel[0] * m.vel[0] + m.vel[1] * m.vel[1] < 0.25:
            continue
        box = None
        for part in beside(world, m.pos[0], m.pos[1]):
            if part.kind not in ("wall", "wire") or left(world, part) <= 0 or part.away(m.pos[0], m.pos[1]) > spec.half[0]:
                continue
            box = box or _footprint(world, m)
            if any(_inside(box, 0.2, *part.at(0.0, share * part.long)) for share in (0.0, -0.45, 0.45, -0.9, 0.9)):
                events += _harm(world, part, left(world, part), m.id, "tracks")
    return events


def among(world: World, impact: Impact, man: Man) -> bool:
    """Whether a shell has burst in the very trench or bunker he is in."""
    part = inside(world, man.x, man.y) if impact.into is not None else None
    return part is not None and impact.into == [part.id, part.n]


def with_them(world: World, impact: Impact, squad: Squad) -> bool:
    """Whether a shell has burst in a trench or bunker where men of this squad are."""
    return impact.into is not None and any(
        part is not None and part.id == impact.into[0] for part in (inside(world, man.x, man.y) for man in squad.up()))


def enters(world: World, impact: Impact, rng) -> None:
    """Notes in ``impact.into`` the work that a shell bursts inside of: a trench it falls into, or a
    bunker whose slit it goes through."""
    rules = world.catalog["works"]
    if impact.what == "ground":
        for part in beside(world, impact.pos[0], impact.pos[1]):
            if part.kind == "trench" and part.holds(impact.pos[0], impact.pos[1], rules["trench"]["lip"]):
                impact.into = [part.id, part.n]
                return
    elif impact.what == "work" and impact.unit in world.works:
        part, rule = lie(world).works[impact.unit][int(impact.box)], rules["bunker"]
        if part.kind == "bunker" and impact.face == "front" and left(world, part) > 0:
            _, v = part.local(impact.pos[0], impact.pos[1])
            wide, tall, up = rule["slit"]
            if abs(v) < wide / 2 and abs(impact.pos[2] - part.ground - up) < tall / 2 and rng.random() < rule["slit_odds"]:
                impact.into = [part.id, part.n]


def splinters(world: World, impact: Impact, man: Man) -> float:
    """What share of the splinters of a burst get to a man, for the works about him."""
    rules, part = world.catalog["works"], inside(world, man.x, man.y)
    if part is not None:
        if impact.into == [part.id, part.n]:
            return rules[part.kind]["within"]
        if part.kind == "bunker":
            way = _faces(rules["bunker"], *part.local(impact.pos[0], impact.pos[1]))
            if way == "door":
                return 1 - rules["bunker"]["back"]
            return rules["bunker"]["splinters"] * (5 if cracked(world, part) else 1)
        return rules["trench"]["splinters"]
    if impact.into is not None and lie(world).works[impact.into[0]][0].kind == "bunker":
        return 0.0                                          # its walls hold them in
    return 1 - behind(world, impact.pos, man.x, man.y)


def behind(world: World, at, x: float, y: float) -> float:
    """What share of the splinters of a burst at ``at`` a wall keeps from a place."""
    best = 0.0
    for part in beside(world, x, y):
        if part.kind == "wall" and left(world, part) > 0 and part.crossed(x, y, at[0] + (at[0] - x) * 0.2, at[1] + (at[1] - y) * 0.2):
            best = world.catalog["works"]["wall"]["cover"]
    return best


def struck(world: World, impact: Impact, rng) -> list[dict]:
    """What a shell does to works: the one it met, and those beside it when it bursts."""
    shell, events, rules = impact.shell, [], world.catalog["works"]
    if impact.what == "gone":
        return events
    kind = munition(world.catalog, shell)
    bursts = shell.ammo == "he" or (shell.ammo != "ap" and "he" in kind)
    met = lie(world).works[impact.unit][int(impact.box)] if impact.what == "work" else None
    if met is not None and met.kind == "bunker" and left(world, met) > 0:
        rule = rules["bunker"]
        if shell.ammo == "he":
            much = max(0.0, kind["he"]["pen"] - rule["safe"])
        elif bursts:
            much = rule["charge"]
        else:
            speed = length2(length2(impact.vel[0], impact.vel[1]), impact.vel[2]) / shell.muzzle
            much = rule["ap"] * kind["pen"] * speed if kind["calibre"] >= rule["calibre"] else 0.0
        events += _harm(world, met, much, shell.by)
        if left(world, met) <= 0:
            events += _falls_in(world, met, shell.by, rng)
    if not bursts:
        return events
    size, force = kind["he"]["blast"], kind["he"]["pen"]
    for part in beside(world, impact.pos[0], impact.pos[1]):
        if part.kind == "wall" and left(world, part) > 0:
            far = 0.0 if part is met else part.away(impact.pos[0], impact.pos[1]) / (rules["wall"]["blast"] * size)
            events += _harm(world, part, force * (1 - far), shell.by)
        elif part.kind == "hedgehogs" and left(world, part) > 0 and force >= rules["hedgehogs"]["safe"] \
                and part.away(impact.pos[0], impact.pos[1]) < rules["hedgehogs"]["reach"] \
                and rng.random() < rules["hedgehogs"]["odds"]:
            events += _harm(world, part, left(world, part), shell.by)
    return events


def _falls_in(world: World, part: Part, by: str | None, rng) -> list[dict]:
    """A bunker comes down on whoever is in it; the rest have to get out."""
    from . import foot
    events, rule = [], world.catalog["works"]["bunker"]
    for squad in world.squads.values():
        within = [i for i, man in enumerate(squad.men) if man.state != "down" and part.holds(man.x, man.y)]
        if not within:
            continue
        for i in within:
            man, roll, bad = squad.men[i], rng.random(), rng.random()
            if squad.status == FIGHTING and roll < rule["falls"]:
                events += foot.wound(world, squad, i, bad < 0.6, by)
            if man.state != "down":
                man.x, man.y = foot._free(world, [part.box()], man.x, man.y, 0.6)
                man.vx = man.vy = 0.0
            man.mind.pop("to", None)
        if squad.status == FIGHTING:
            squad.mind.pop("post", None)
            foot.strain(world, squad, rule["shock"], None, by)
            events += foot.settle(world, squad, by)
    return events


# -- who takes one up ---------------------------------------------------------------------

def held_by(world: World, wid: str, squad: Squad) -> bool:
    """Whether a work is taken, as far as this squad knows: by another of its side that is there or on its
    way there, or by an enemy that was seen in it."""
    parts = lie(world).works[wid]
    if squad.mind.get("post", {}).get("work") == wid:
        return False                                        # by this one: it stays, whoever comes near
    for other in world.squads_of(squad.side):
        if other is not squad and (other.mind.get("post", {}).get("work") == wid or any(
                part.holds(*other.mind["go"]["goal"], 6.0) for part in parts if "go" in other.mind)):
            return True
    return any(entry["status"] == FIGHTING and uid in world.squads and world.t - entry["t"] < 60
               and any(part.holds(entry["pos"][0], entry["pos"][1], 2.0) for part in parts)
               for uid, entry in world.known[squad.side].items())


def named(world: World, x: float, y: float) -> str | None:
    """The work a squad is meant to take up that is sent to exactly this place."""
    for work in world.arena.works:
        if work["kind"] in SHELTERS and not work.get("pit") and (
                length2(work["x"] - x, work["y"] - y) < 3
                or any(p.holds(x, y, 0.5) for p in lie(world).works[work["id"]])):
            return work["id"]
    return None


def wanted(world: World, squad: Squad) -> str | None:
    """The work that its order names."""
    order = squad.order
    return named(world, *order["to"]) if "to" in order and order["action"] != "hold" else None


def shelter(world: World, squad: Squad, x: float, y: float, far: float, threat, kinds: tuple = SHELTERS) -> dict | None:
    """The best free work of these ``kinds`` within ``far`` metres that protects a squad against ``threat``. The one it is in or was
    sent to is good enough when it does so by half: a trench that is fired along, the blind side of a bunker."""
    best, own = None, (squad.mind.get("post", {}).get("work"), wanted(world, squad))
    for work in world.arena.works:
        if work["kind"] not in kinds or work.get("pit"):
            continue
        away = length2(work["x"] - x, work["y"] - y)
        if away > far or (best is not None and away >= best[0] + 12):
            continue
        if not serves(world, work, threat, work["id"] in own) or held_by(world, work["id"], squad):
            continue
        cost = away + {"bunker": 0.0, "trench": 4.0, "wall": 12.0}[work["kind"]]
        if best is None or cost < best[0]:
            best = (cost, work)
    return None if best is None else best[1]


def serves(world: World, work: dict, threat, half: bool = False) -> bool:
    """Whether a work, as it stands, protects men in it against ``threat`` and lets them fire that way; or only
    whether it protects them by ``half``."""
    found, safe = places(world, work, 3, threat), 0.0
    if work["kind"] == "bunker" and found and not half:
        part = lie(world).works[work["id"]][0]
        if _faces(world.catalog["works"]["bunker"], *part.local(threat[0], threat[1])) != "slit":
            return False                                    # safe there, and of no use
    for px, py in found:
        safe += cover(world, px, py, threat) / len(found)
    return safe >= (0.5 if half else 0.75)


def as_known(catalog: dict, arena, broken: dict[str, set]) -> World:
    """A world with nothing in it but works, whole but for the parts a side knows to be broken: to ask ``serves`` of it."""
    world = World(0, catalog, arena, {}, {})
    start(world)
    for wid, parts in broken.items():
        for n in parts:
            world.works[wid][n] = 0.0
    return world


def places(world: World, work: dict, count: int, threat) -> list[tuple[float, float]]:
    """Where ``count`` men stand in a work: along a trench, behind what stands of a wall, at the slit of a bunker and
    behind those."""
    parts = [part for part in lie(world).works[work["id"]] if part.kind == "trench" or left(world, part) > 0]
    if not parts or count < 1:
        return []
    if parts[0].kind == "bunker":
        rows = [(1.1, v) for v in (-0.5, 0.5, -1.5, 1.5)] + [(-0.9, v) for v in (-0.5, 0.5, -1.5, 1.5)]
        return [parts[0].at(u, v) for u, v in (rows + [(0.1, 0.4 * k - 1.6) for k in range(9)])[:count]]
    out, total = [], 2 * len(parts) * (parts[0].long - 0.4)
    for k in range(count):
        along = (k + 0.5) / count * total
        n = min(len(parts) - 1, int(along / (total / len(parts))))
        part = parts[n]
        v = along - n * total / len(parts) - part.long + 0.4
        u = 0.42                                            # on the step at its front
        if part.kind == "wall":
            u = (part.deep + 0.6) * (-1 if part.local(threat[0], threat[1])[0] > 0 else 1)
        out.append(part.at(u, v))
    return out


def shelters(arena) -> list[dict]:
    """The works that a squad can take up."""
    return [work for work in arena.works if work["kind"] in SHELTERS and not work.get("pit")]


def holding(arena, x: float, y: float, gun: bool = False, pad: float = 2.0) -> dict | None:
    """The shelter that a squad with its middle at (x, y) is in or behind, as whoever sees it there would say; for a
    fixed gun the pit it stands in. ``pad``: how far outside still counts"""
    for work in arena.works if gun else shelters(arena):
        if gun:
            if work.get("pit") and length2(work["x"] - x, work["y"] - y) < 3:
                return work
        elif length2(work["x"] - x, work["y"] - y) < 40 \
                and any(Part(arena, work, n).holds(x, y, pad) for n in range(len(work["parts"]))):
            return work
    return None


def pits(arena, side: str) -> list[dict]:
    """The gun pits of a side."""
    low, high = arena.zones[side]
    return [work for work in arena.works if work.get("pit") and low <= work["x"] <= high]


def crews_shelter(world: World, m: Machine, at) -> float:
    """What share of the fire from ``at`` a sandbag wall stops before the crew of an open machine."""
    return cover(world, m.pos[0], m.pos[1], at) if beside(world, m.pos[0], m.pos[1]) else 0.0

