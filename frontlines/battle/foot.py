"""Men on foot (docs/battle-infantry-contracts.md section 12): where a squad goes, how its men
get there, and what they hide behind.

``think`` runs ten times a second. A squad's leader decides twice a second; each man
looks where he puts his feet three times a second and otherwise keeps running. What
they remember is plain JSON. In ``Squad.mind``:

- ``aim``: ``at`` is the unit the squad wants to shoot at. ``smallarms`` sets it, here
  it is only read;
- ``go``: the way it is on: ``goal``, ``why`` (an order's action, ``hunt``, ``away``,
  ``wait`` or ``hide``), the ``route`` and how far ``along`` it each point is, ``s``: how far the
  squad has got, ``v``: its speed, ``bounds``: whether part of the men stay and shoot;
- ``post``: where it has taken up its places, looking ``to`` where, ``hide`` if it does
  not want to be seen there;
- ``done``: it has carried out its order; ``stuck``: it could not; ``told``: it has said so;
- ``hunt``: whom it goes after (``at``), where that one stood, spots that were ``bad``,
  and when it last had a ``line`` to it; ``stalk`` says what else there is with rockets;
- ``away``: when it began to lie low after it fell back; ``fled``: when it last did;
- ``scout``: as a machine's: ``mode`` (``go`` or ``hide``) and since when (``t``).

A mortar or machine gun team (section 17) is led by a ``_Leader`` of its own, in ``crewed``.
``tank``, ``shots``, ``flash`` and some notes of single men belong to ``rockets``.

In ``Man.mind``: ``slot``, his place in the moving group (metres back, metres left);
``pace``, how fast he is for a man; ``s``, how far along the route he is; ``to``, his
place when the squad stops, ``snug`` if it protects him; ``mark``, where and when he
last got on; ``looks``, when he with a rocket launcher last looked for a place to fire it from.
"""

from __future__ import annotations

from math import sqrt

from ..model import rng_for
from . import physics, rockets, route, stalk, water, works
from .maths import PI, TAU, atan2, axes, cos, length2, sin, sin_cos, wrap
from .model import ABANDONED, FIGHTING, POSES, Machine, Man, Squad, World
from .sight import clear_line, wood_between

THINK_S = 0.1
STEP_S = 0.3                # between two looks of a man where he puts his feet
NEVER = -1000.0
EDGE = 8.0                  # metres from the arena's edge that men keep
SLOTS = ((1.0, -1.5), (0.0, 3.0), (2.5, -6.0), (3.0, 7.0), (6.0, 1.0), (5.5, -4.5), (7.5, 5.0), (9.0, -1.5))
#                             a loose group on the move: metres behind the first man, metres to the left


# -- what others ask ---------------------------------------------------------------

def place(world: World, sid: str, side: str, key: str, x: float, y: float, heading: float) -> Squad:
    """A squad in two loose rows about (x, y), every man on free ground."""
    rng = rng_for(world.seed, 0, f"battle:foot:{sid}")
    s, c = sin_cos(heading)
    solid = _solid(world, x, y)
    men, kinds = [], world.squad_specs[key].kind["men"]
    for i, gun in enumerate(kinds):
        row, count = i % 2, (len(kinds) + 1) // 2
        back = 2.0 - 4.0 * row + rng.uniform(-0.7, 0.7)
        left = (i // 2 - (count - 1) / 2) * 4.0 + 2.0 * row - 1.0 + rng.uniform(-0.7, 0.7)
        at = _free(world, solid, x - c * back - s * left, y - s * back + c * left)
        slot = SLOTS[i % len(SLOTS)]
        men.append(Man(at[0], at[1], gun, mind={
            "slot": [slot[0] + 11.0 * (i // len(SLOTS)) + rng.uniform(-0.8, 0.8), slot[1] + rng.uniform(-0.8, 0.8)],
            "pace": rng.uniform(0.95, 1.05)}))
    squad = Squad(sid, side, key, men)
    rockets.fill(world, squad)
    for man in men:
        gunner = rockets.mate(squad, man)
        if gunner is not None and rockets.works(world, gunner):
            far = world.catalog["squads"]["team"]["apart"]
            man.x, man.y = _free(world, solid, gunner.x - far * c, gunner.y - far * s)
    if "crewed" in world.squad_specs[key].kind:
        from . import crewed                                # which builds on this module
        crewed.form(world, squad, x, y, heading)
    return squad


def new_order(squad: Squad, order: dict, world: World | None = None) -> None:
    """The squad takes a new order. The same one again leaves it at what it is doing,
    unless it had given up. It stays where it is until it knows where to go."""
    stalks = "lost" in squad.mind.get("hunt", {})           # with rockets, and so far it waits
    if world is not None and world.arena.sea is not None and "to" in order:
        order["to"] = [*water.ashore(world.arena, *order["to"], world.catalog["sea"]["men_wade"])]
    if squad.order == order and ("go" in squad.mind or "done" in squad.mind or "meets" in squad.mind or stalks) and "stuck" not in squad.mind:
        return
    squad.order = order
    for note in ("go", "done", "stuck", "told", "hunt", "away", "scout", "begun", "meets"):
        squad.mind.pop(note, None)
    if order["action"] != "attack":
        squad.mind.pop("still", None)


def think(world: World, rng) -> list[dict]:
    """Every squad looks at its orders and its surroundings, and its men move."""
    events: list[dict] = []
    beat, turn = world.tick // 6, {"a": 0, "b": 0}
    for squad in world.squads.values():
        if squad.status == FIGHTING:                        # the first of both sides at the same time
            leader = _Leader
            if squad.team is not None:
                from .crewed import TeamLeader as leader
            leader(world, squad, rng, events).work(beat, turn[squad.side])
        turn[squad.side] += 1
    return events


def can_fire(man: Man) -> bool:
    """Whether he is in a position to shoot: on his feet or down on the ground, but not
    on the move."""
    return man.state != "down" and man.pose in ("stand", "kneel", "lie") and man.vx == 0 and man.vy == 0


def soft(world: World, uid: str) -> bool:
    """Whether rifles can do this unit any harm: a squad, a gun behind a shield, a crew
    in an open turret."""
    return uid in world.squads or bool(world.unit_spec(uid).turret["open"])


def harms(world: World, squad: Squad, uid: str) -> bool:
    """Whether this squad can do the unit any harm: with rockets or AT rifles, machines of every kind."""
    return soft(world, uid) or rockets.carries(world, squad)


def sees(world: World, squad: Squad, uid: str) -> bool:
    """Whether this squad itself sees an enemy now."""
    entry = world.known[squad.side].get(uid)
    return entry is not None and squad.id in entry["by"]


def middle(world: World, squad: Squad) -> list[float]:
    x, y = squad.at()
    return [x, y, world.arena.height(x, y)]


def pace(squad: Squad) -> list[float]:
    """How the squad moves as a whole."""
    x = y = 0.0
    men = squad.up()
    for man in men:
        x, y = x + man.vx, y + man.vy
    return [x / len(men), y / len(men), 0.0] if men else [0.0, 0.0, 0.0]


def eye(world: World, squad: Squad) -> list[float]:
    """Where the squad looks from: its leader's eyes."""
    return eyes_of(world, squad.up()[0])


def eyes_of(world: World, man: Man, pose: str | None = None) -> list[float]:
    """Where a man has his eyes, or would have them in another pose."""
    pose = pose or man.pose
    up = works.height(world, man.x, man.y, pose, works.EYES) if world.works else None
    return [man.x, man.y, world.arena.height(man.x, man.y)
            + (world.catalog["squads"]["sight"]["eyes"][pose] if up is None else up)]


def body_of(world: World, man: Man) -> list[float]:
    """The middle of what there is to see and to hit of a man."""
    up = works.height(world, man.x, man.y, man.pose, works.BODY) if world.works else None
    body = world.catalog["squads"]["sight"]["body"]
    return [man.x, man.y, world.arena.height(man.x, man.y) + (body.get(man.pose, body["lie"]) if up is None else up)]


def firing(world: World, man: Man) -> str:
    """The pose in which a man fires a heavy weapon where he is."""
    return "stand" if world.works and works.hidden(world, man) else "kneel"


def points(world: World, squad: Squad) -> list[list[float]]:
    """What there is to see of it: up to three of its men, the first, the last and one
    between them; of one with nobody up, where they lie."""
    men = squad.up() or squad.men
    if len(men) > 3:
        men = [men[0], men[len(men) // 2], men[-1]]
    return [body_of(world, man) for man in men]


def shown(world: World, squad: Squad) -> float:
    """From how many metres a sharp eye makes this squad out. It counts as on its feet
    when a third of its men are, and as in a wood when half of them are."""
    rule, own = world.catalog["sight"], world.catalog["squads"]["sight"]
    men, upright, hidden, dug = squad.up(), 0, 0, 0
    for man in men:
        if world.works and works.hidden(world, man):
            dug += 1
            continue
        upright += man.pose in ("stand", "run")
        hidden += world.arena.in_wood(man.x, man.y)
    far = rule["base"] * own["size"]
    if 2 * dug >= max(1, len(men)):
        far *= world.catalog["works"]["use"]["shows"]
    if 3 * upright >= max(1, len(men)):
        far *= own["upright"]
    if world.t - squad.fired_at < rule["fired_s"]:
        far *= rule["fired"]
        if squad.team is not None and "bombs" in squad.mind and squad.team["up"] >= 1 and "near" not in squad.mind:     # its bombs, not rifles
            far *= (1 + (rule["fired"] - 1) * world.catalog["squads"]["crewed"]["shows"]) / rule["fired"]
        if "flash" in squad.mind:
            gun = rockets.table(world, squad)
            if world.t - squad.mind["flash"] < gun["flash_s"]:
                far *= gun["flash"]
    return far * rule["in_wood"] if 2 * hidden >= max(1, len(men)) else far


def poses(world: World, squads: list[Squad] | None = None) -> list[float]:
    """One frame of all men, or of those of ``squads``: x, y and what each is doing."""
    out: list[float] = []
    for squad in world.squads.values() if squads is None else squads:
        for man in squad.men:
            out += [round(man.x, 1), round(man.y, 1), POSES.index(man.pose)]
    return out


def strain(world: World, squad: Squad, much: float, way, by: str | None) -> None:
    """Fire struck at or beside the squad. ``way`` points to where it came from."""
    squad.stress = min(world.catalog["squads"]["nerves"]["most"], squad.stress + much)
    squad.hit_at, squad.hit_by = world.t, by
    if way is not None:
        squad.hit_from = [float(v) for v in way]


def wound(world: World, squad: Squad, i: int, down: bool, by: str | None) -> list[dict]:
    """Man ``i`` (from 0) is hit: hurt, or down if it was bad or he was hurt before."""
    man = squad.men[i]
    if man.state == "down":
        return []
    man.state = "down" if down or man.state == "hurt" else "hurt"
    if man.state == "down":
        man.pose, man.vx, man.vy = "down", 0.0, 0.0
    return [{"type": "man", "t": round(world.t, 3), "unit": squad.id, "man": i + 1, "state": man.state, "by": by,
             "pos": _rounded(world, man.x, man.y)}]


def settle(world: World, squad: Squad, by: str | None) -> list[dict]:
    """After losses: whether the squad gives up the fight."""
    up = len(squad.up())
    if squad.team is not None and up:                       # one man still works the weapon (17.1)
        return []
    if squad.status != FIGHTING or not (up < world.catalog["squads"]["fewest"]
                                        or (squad.pinned and 2 * up <= len(squad.men))):
        return []
    squad.status = ABANDONED
    for man in squad.up():
        man.pose, man.vx, man.vy = "kneel", 0.0, 0.0
    told = [{"type": "status", "t": round(world.t, 3), "unit": squad.id, "status": ABANDONED,
             "reason": "too many losses", "by": by}]
    if squad.team is not None:
        told.append({"type": "team", "t": round(world.t, 3), "unit": squad.id, "state": "abandoned",
                     "pos": _rounded(world, squad.team["x"], squad.team["y"])})
    return told


def cover(world: World, x: float, y: float, threat) -> float:
    """What share of the fire from ``threat`` (x, y, z) is stopped close before a man
    who lies at (x, y): by trees, a wall or a wreck, the corner of one, or a crest."""
    rule, arena = world.catalog["squads"]["cover"], world.arena
    dx, dy = threat[0] - x, threat[1] - y
    far = max(length2(dx, dy), 0.1)
    dx, dy = dx / far, dy / far
    z = arena.height(x, y) + 0.3
    rise, deep = (threat[2] - z) / far, min(far, rule["deep"])
    best = rule["trees"] * wood_between(arena, (x, y), (x + dx * deep, y + dy * deep)) / rule["deep"]
    if world.works:
        best = max(best, works.cover(world, x, y, threat))
        if works.inside(world, x, y) is not None:           # nothing nearer than what he is in
            return best
    for out in (4.0, 8.0, 14.0, 22.0, 32.0):
        if out < far and arena.height(x + dx * out, y + dy * out) > z + rise * out:
            best = max(best, rule["ground"])
            break
    reach = min(far, 6.0)
    for box in _solid(world, x, y, 12.0):
        if _crosses(box, 0.0, x, y, x + dx * reach, y + dy * reach):
            return max(best, rule["wall"])
        if _crosses(box, 1.0, x, y, x + dx * reach, y + dy * reach):
            best = max(best, rule["corner"])
    return best


# -- solid things: (x, y, cos, sin, half length, half width) ---------------------------

def _footprint(world: World, m: Machine) -> tuple:
    spec, f = world.spec(m), axes(m.rot)[0]
    size = max(length2(f[0], f[1]), 1e-6)
    wide = spec.half[1] + (spec.tracks["width"] if spec.tracks is not None else 0.0)
    return m.pos[0], m.pos[1], f[0] / size, f[1] / size, spec.half[0], wide


def _solid(world: World, x: float, y: float, reach: float = 60.0) -> list[tuple]:
    """The houses and the machines that stand still near a point."""
    out = []
    for centre, frame, half, _ in physics._field(world).houses:
        if abs(centre[0] - x) < reach + 12 and abs(centre[1] - y) < reach + 12:
            out.append((centre[0], centre[1], frame[0][0], frame[0][1], half[0], half[1]))
    if world.works:
        out += works.walls(world, x, y, reach)
    for m in world.machines.values():
        if abs(m.pos[0] - x) < reach and abs(m.pos[1] - y) < reach and not _moves(m) and not (m.id in world.boats and world.boats[m.id].ramp > 0 and m.status == FIGHTING):
            out.append(_footprint(world, m))
    return out


def _moves(m: Machine) -> bool:
    return m.vel[0] * m.vel[0] + m.vel[1] * m.vel[1] > 0.25


def _inside(box: tuple, pad: float, x: float, y: float) -> bool:
    dx, dy = x - box[0], y - box[1]
    return abs(dx * box[2] + dy * box[3]) < box[4] + pad and abs(dy * box[2] - dx * box[3]) < box[5] + pad


def _out(box: tuple, pad: float, x: float, y: float) -> tuple[float, float]:
    """The nearest point outside a box from one inside it."""
    cx, cy, c, s, length, width = box
    u, v = (x - cx) * c + (y - cy) * s, (y - cy) * c - (x - cx) * s
    if length + pad - abs(u) < width + pad - abs(v):
        u = length + pad if u >= 0 else -length - pad
    else:
        v = width + pad if v >= 0 else -width - pad
    return cx + u * c - v * s, cy + u * s + v * c


def _crosses(box: tuple, pad: float, ax: float, ay: float, bx: float, by: float) -> bool:
    """Whether the straight way from a to b goes through a box."""
    cx, cy, c, s, length, width = box
    px, py = (ax - cx) * c + (ay - cy) * s, (ay - cy) * c - (ax - cx) * s
    qx, qy = (bx - ax) * c + (by - ay) * s, (by - ay) * c - (bx - ax) * s
    enter, leave = 0.0, 1.0
    for p, q, half in ((px, qx, length + pad), (py, qy, width + pad)):
        if -1e-9 < q < 1e-9:
            if not -half < p < half:
                return False
            continue
        a, b = (-half - p) / q, (half - p) / q
        if a > b:
            a, b = b, a
        enter, leave = max(enter, a), min(leave, b)
    return enter < leave


def _round(box: tuple, solid: list, x: float, y: float, ax: float, ay: float) -> tuple[float, float]:
    """Where to make for, to get from (x, y) round a box to (ax, ay): the next corner of
    the shortest way."""
    cx, cy, c, s, length, width = box
    length, width = length + 1.1, width + 1.1
    corners = [(cx + u * length * c - v * width * s, cy + u * length * s + v * width * c)
               for u, v in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    last = [None if _crosses(box, 0.75, *p, ax, ay) else length2(ax - p[0], ay - p[1]) for p in corners]
    best = None
    for k, (px, py) in enumerate(corners):
        if _crosses(box, 0.75, x, y, px, py):
            continue
        way, then = last[k], (ax, ay)
        for j in ((k + 1) % 4, (k + 3) % 4) if way is None else ():
            if last[j] is not None:
                more = last[j] + length2(corners[j][0] - px, corners[j][1] - py)
                if way is None or more < way:
                    way, then = more, corners[j]
        if way is None:
            continue
        far = length2(px - x, py - y)
        way += far + (50 if any(_inside(other, 0.5, px, py) for other in solid if other is not box) else 0)
        if best is None or way < best[0]:
            best = (way, *((px, py) if far > 0.3 else then))
    return (ax, ay) if best is None else best[1:]


def _free(world: World, solid: list, x: float, y: float, pad: float = 1.0) -> tuple[float, float]:
    """The point itself, or close by if something stands on it."""
    for box in solid:
        if _inside(box, pad, x, y):
            x, y = _out(box, pad + 0.1, x, y)
    size = world.arena.size
    x, y = min(max(x, EDGE), size - EDGE), min(max(y, EDGE), size - EDGE)
    return (x, y) if world.arena.sea is None else water.near(world.arena, x, y, world.catalog["sea"]["men_wade"])


def _rounded(world: World, x: float, y: float) -> list[float]:
    return [round(x, 2), round(y, 2), round(world.arena.height(x, y), 2)]


class _Leader:
    """One squad for one tenth of a second."""

    works = works.SHELTERS                                  # what it takes up

    def __init__(self, world: World, squad: Squad, rng, events: list):
        self.world, self.squad, self.rng, self.events = world, squad, rng, events
        self.rule, self.mind, self.arena = world.catalog["squads"], squad.mind, world.arena
        self.known, self.t = world.known[squad.side], world.t
        self.mid = squad.at()
        self.arm = rockets.heavy(world, squad) if rockets.carries(world, squad) else None
        self.gun = rockets.table(world, squad) if self.arm is not None else None
        self.shoots = False                                 # whether there is a shot worth stopping for

    def tell(self, type_: str, **keys) -> None:
        self.events.append({"type": type_, "t": round(self.t, 3), "unit": self.squad.id, **keys,
                            "pos": _rounded(self.world, *self.mid)})

    def work(self, beat: int, k: int) -> None:
        squad, around = self.squad, self.world.physics.setdefault("around", {})
        if beat % 5 == 0 or squad.id not in around:         # so always at the start of a round
            around[squad.id] = self.look_round()
        self.solid, self.moving, self.others = around[squad.id]
        self.calm()
        if squad.status != FIGHTING:
            return
        go = self.mind.get("go")
        self.shoots = self.gun is not None and rockets.shoots(self.world, squad) \
            and squad.order["action"] not in ("retreat", "cover") and (go is None or go["why"] not in ("away", "hide"))
        if not squad.pinned:
            if (beat + k) % 5 == 0:
                self.decide()
            if "go" in self.mind and not self.shoots:
                self.advance(self.mind["go"])
        for i, man in enumerate(squad.men):
            if man.state == "down":
                continue
            if (beat + k + i) % 3 == 0:
                self.step(i, man)
            if man.vx != 0 or man.vy != 0:
                man.x += man.vx * THINK_S
                man.y += man.vy * THINK_S
        if self.moving:
            self.run_over()

    def look_round(self) -> tuple[list, list, list]:
        """What stands near, what drives near, and where the men of other squads are or
        are going."""
        x, y = self.mid
        moving = [m for m in self.world.machines.values()
                  if abs(m.pos[0] - x) < 60 and abs(m.pos[1] - y) < 60 and _moves(m)]
        others = []
        for squad in self.world.squads.values():
            if squad is not self.squad and length2(squad.at()[0] - x, squad.at()[1] - y) < 60:
                for man in squad.up():
                    others.append((man.x, man.y))
                    if "to" in man.mind:
                        others.append((man.mind["to"][0], man.mind["to"][1]))
        return _solid(self.world, x, y), moving, others

    # -- nerves

    def calm(self) -> None:
        squad, rule = self.squad, self.rule["nerves"]
        if squad.stress == 0:
            return
        if not squad.pinned and squad.stress >= rule["pin"]:
            squad.pinned = True
            self.mind["pinned"] = self.t
            self.tell("pinned", state="on")
            self.events += settle(self.world, squad, squad.hit_by)
            if squad.status == FIGHTING:
                self.duck()
        squad.stress -= squad.stress * THINK_S / rule["calm_s"]
        if squad.pinned and squad.stress < rule["free"]:
            squad.pinned = False
            self.mind.pop("pinned", None)
            self.tell("pinned", state="off")
            if "go" in self.mind:                           # it was not stuck, only lying low
                self.mind["go"]["mark"] = [NEVER, self.t]
        elif squad.pinned and self.t - self.mind.get("pinned", self.t) > rule["crawl_s"]:
            self.mind["pinned"] = self.t
            self.crawl_off()
        if squad.stress < 0.01:
            squad.stress = 0.0

    def crawl_off(self) -> None:
        """The fire does not stop: all of them crawl to where it does not reach, if there is
        such a place near enough and most have no good cover where they are."""
        squad, men = self.squad, self.squad.up()
        if squad.hit_from is None or 2 * len([man for man in men if man.mind.get("snug")]) > len(men) or self.dug_in():
            return
        threat = self.towards(squad.hit_from)
        x, y = self.hideaway(*self.mid, [threat])
        dx, dy = x - self.mid[0], y - self.mid[1]
        if length2(dx, dy) < 3 or not self.hidden(x, y, [threat]):
            return
        for man in men:
            to = _free(self.world, self.solid, man.x + dx, man.y + dy)
            man.mind.update(to=list(to), snug=cover(self.world, *to, threat) >= self.rule["cover"]["snug"])
        self.pair_up(threat)

    def duck(self) -> None:
        """Pinned: every man stays where he is, or crawls to better cover a few metres
        away, and keeps to that place."""
        if self.dug_in():
            return
        threat, taken = self.threat(), []
        for man in self.squad.up():
            now = cover(self.world, man.x, man.y, threat)
            best = (now + 0.25, man.x, man.y, now)
            for k in range(8 if now < 0.5 else 0):
                s, c = sin_cos(k * PI / 4)
                for far in (3.0, 6.0):
                    x, y = man.x + far * c, man.y + far * s
                    if self.blocked(x, y, 1.0) or any(length2(x - a, y - b) < 2.5 for a, b in taken):
                        continue
                    found = cover(self.world, x, y, threat)
                    if found - 0.01 * far > best[0]:
                        best = (found - 0.01 * far, x, y, found)
            taken.append((best[1], best[2]))
            man.mind.update(to=[best[1], best[2]], snug=best[3] >= self.rule["cover"]["snug"])
        self.pair_up(threat)

    # -- the two at a heavy weapon

    def gunner(self, man: Man) -> Man | None:
        """The one whose assistant this man is, up or down. None for everybody else."""
        other = rockets.mate(self.squad, man)
        return other if other is not None and "pen" in self.world.catalog["small_arms"][other.gun] else None

    def pair_up(self, threat) -> None:
        """Every assistant's place is beside that of his gunner, or beside where he fell."""
        for man in self.squad.up():
            gunner = self.gunner(man)
            if gunner is not None:
                x, y = gunner.mind["to"] if gunner.state != "down" and "to" in gunner.mind else (gunner.x, gunner.y)
                to, snug = self.beside(man, x, y, threat)
                man.mind.update(to=to, snug=snug)
                man.mind.pop("mark", None)

    def beside(self, man: Man, x: float, y: float, threat) -> tuple[list[float], bool]:
        """The best covered place next to (x, y), the nearest for this man if several are."""
        best, apart = None, self.rule["team"]["apart"]
        solid = _solid(self.world, x, y, 12.0)
        for k in range(8):
            s, c = sin_cos(k * PI / 4)
            px, py = x + apart * c, y + apart * s
            if not self.inside(px, py, EDGE) or any(_inside(box, 0.6, px, py) for box in solid):
                continue
            safe = cover(self.world, px, py, threat)
            worth = safe - 0.02 * length2(px - man.x, py - man.y)
            if best is None or worth > best[0]:
                best = (worth, px, py, safe)
        if best is None:
            return [x, y], False
        return [best[1], best[2]], best[3] >= self.rule["cover"]["snug"]

    def line_up(self) -> None:
        """Gunners who have no line to a target within reach go a few metres to where they have."""
        note = self.mind.get("tank")
        if note is None or "go" in self.mind or note["odds"] < self.gun["fair"] or self.dug_in():
            return
        threat = self.aim_at(note["at"])
        for man in self.squad.up():
            if not rockets.works(self.world, man) or man.mind.get("line") \
                    or man.vx != 0 or man.vy != 0 or self.t - man.mind.get("looks", NEVER) < 2:
                continue
            man.mind["looks"], best = self.t, None
            for far in (3.0, 6.0, 9.0):
                for k in range(8):
                    s, c = sin_cos(k * PI / 4)
                    x, y = man.x + far * c, man.y + far * s
                    if self.blocked(x, y, 0.9) or any(length2(o.x - x, o.y - y) < 2
                                                      for o in self.squad.up() if o is not man):
                        continue
                    if clear_line(self.world, [x, y, self.arena.height(x, y) + 1.0], threat, (note["at"],)):
                        safe = cover(self.world, x, y, threat)
                        if best is None or 4 * safe - far > best[0]:
                            best = (4 * safe - far, x, y, safe)
            if best is not None:
                man.mind.update(to=[best[1], best[2]], snug=best[3] >= self.rule["cover"]["snug"])
                self.pair_up(threat)

    # -- what to do

    def decide(self) -> None:
        mind, order = self.mind, self.squad.order
        if "go" in mind:
            self.keep_going(mind["go"])
        if self.falls_back():
            return
        if self.shoots:                                     # everything else can wait
            return
        if self.gun is not None:
            self.line_up()
        if "away" in mind:
            if "go" in mind or (order["action"] != "hold" and self.t - mind["away"] < self.rule["away"]["hide_s"]):
                return
            mind.pop("away")
            if order["action"] != "hold" and not mind.pop("rest", False):
                mind.pop("done", None)                      # it was on its way: on it goes
        if order["action"] == "scout":
            self.scout()
            return
        uid = self.quarry()
        if uid is not None:
            if self.dug_in() and self.shaken(0.5):          # it would be back at once
                self.keep_watch()
            else:
                self.hunt(uid)
            return
        if mind.pop("hunt", None) is not None:              # that one is dealt with
            if "go" in mind and mind.pop("go") and "to" not in order:
                self.post(*self.haven(*self.mid))
            if "to" not in order:
                mind["done"] = True
        if "go" in mind:
            return
        if "done" in mind and not self.may_go_in():
            self.keep_watch()
            return
        goal = self.goal()
        if goal is None:
            mind["done"] = True
            self.post(*self.haven(*self.mid))
        else:
            self.march(goal, order["action"])

    def may_go_in(self) -> bool:
        """Whether a squad that stands outside the work it was sent to can take it up by now: whoever had it is
        gone, or it is of use against where the enemy is. It looks again as seldom as it turns to a threat."""
        wid, note = works.wanted(self.world, self.squad) if self.world.works else None, self.mind.get("post")
        if wid is None or note is None or "stuck" in self.mind or note.get("work") == wid \
                or self.t - note["t"] < self.rule["post"]["every_s"] or works.held_by(self.world, wid, self.squad):
            return False
        work = next(work for work in self.arena.works if work["id"] == wid)
        return works.serves(self.world, work, self.threat(), True)

    def goal(self) -> tuple[float, float] | None:
        """Where the order sends the squad; None to stay."""
        order = self.squad.order
        action = order["action"]
        wid = works.wanted(self.world, self.squad) if self.world.works else None
        if wid is not None:                                 # it goes there, whoever of its side is near, if nobody has it
            spot = works.way_in(self.world, wid, *order["to"])
            return self.apart(*spot) if works.held_by(self.world, wid, self.squad) else spot
        if action == "cover":
            spot, note = self.hideaway(*order.get("to", self.mid), self.eyes()[:3]), self.mind.get("post")
            here = self.dug_in() and spot == works.way_in(self.world, note["work"], note["x"], note["y"])
            return None if here else spot
        if "to" in order and action != "hold":
            x, y = order["to"]
            wood = self.wood_at(x, y)
            if "place" in order and wood is not None:       # the wood's edge, not the middle of it
                x, y = self.haven(x, y, 2 * wood["r"])
            return self.apart(x, y)
        if action != "retreat":
            return None
        low, high = self.arena.zones[self.squad.side]
        return self.apart(min(max(self.mid[0], low + 60), high - 60), self.mid[1])

    def apart(self, x: float, y: float) -> tuple[float, float]:
        """The place, or one beside it if another squad of this side is there or on its
        way there."""
        taken = []
        for squad in self.world.squads_of(self.squad.side):
            if squad is not self.squad:
                note = squad.mind.get("go")
                taken.append(note["goal"] if note is not None else squad.at())
        ground = route.grid(self.world, men=True)
        first = atan2(self.mid[1] - y, self.mid[0] - x)
        for ring in range(3):
            for k in range(6 * ring or 1):
                s, c = sin_cos(first + k * PI / 3 / max(ring, 1))
                px, py = x + 27.0 * ring * c, y + 27.0 * ring * s
                if (ring == 0 or self.inside(px, py, 12.0)) and not any(
                        length2(px - a[0], py - a[1]) < 25 for a in taken):
                    if ring == 0 or not ground.house_on(px, py, px + 0.1, py, 2.0):
                        return self.free(px, py)
        return self.free(x, y)

    def free(self, x: float, y: float) -> tuple[float, float]:
        return _free(self.world, _solid(self.world, x, y, 12.0), x, y, 2.0)

    def inside(self, x: float, y: float, edge: float) -> bool:
        return edge < x < self.arena.size - edge and edge < y < self.arena.size - edge and (
            self.arena.sea is None or water.depth(self.arena, x, y) <= self.world.catalog["sea"]["men_wade"])

    def wood_at(self, x: float, y: float) -> dict | None:
        return next((w for w in self.arena.woods if length2(x - w["x"], y - w["y"]) < w["r"]), None)

    def haven(self, x: float, y: float, far: float | None = None) -> tuple[float, float]:
        """The best middle for a squad that wants cover near (x, y), at most ``far``
        metres away: the edge of a wood towards the threat, or a house; with rockets, one
        from where they reach the ground on which tanks come."""
        own = self.shelter(x, y, self.threat())
        if own is not None:
            return own
        far = self.rule["post"]["near"] if far is None else far
        return self.covered(x, y, far) if self.gun is None else self.overlook(x, y, far)

    def shelter(self, x: float, y: float, threat) -> tuple[float, float] | None:
        """The middle of a free field work near (x, y). Men with rockets choose their ground by what they
        reach from it, so they only take one that is there anyway, and so does who is to stay where he is."""
        if not self.world.works:
            return None
        use, stays = self.world.catalog["works"]["use"], self.squad.order["action"] == "hold"
        own = works.shelter(self.world, self.squad, x, y,
                            use["beside" if stays or (self.gun is not None and "he" in self.gun) else "near"], threat, self.works)
        return None if own is None else works.way_in(self.world, own["id"], own["x"], own["y"])

    def covered(self, x: float, y: float, far: float) -> tuple[float, float]:
        threat, wood = self.threat(), self.wood_at(x, y)
        if wood is not None:                                # go on through it to its edge
            dx, dy = threat[0] - x, threat[1] - y
            size, r = max(length2(dx, dy), 0.1), max(wood["r"] - 6, 1.0)
            dx, dy, gx, gy = dx / size, dy / size, x - wood["x"], y - wood["y"]
            half = gx * dx + gy * dy
            out = sqrt(max(0.0, half * half + r * r - gx * gx - gy * gy)) - half
            return self.free(x + dx * out, y + dy * out) if 0 < out < min(far, size) else (x, y)
        best = (far, x, y)
        for w in self.arena.woods:
            dx, dy = x - w["x"], y - w["y"]
            size = max(length2(dx, dy), 0.1)
            if size - w["r"] < best[0]:
                r = max(w["r"] - 6, 1.0) / size
                best = (size - w["r"], w["x"] + dx * r, w["y"] + dy * r)
        for house in self.arena.houses:
            dx, dy = house["x"] - threat[0], house["y"] - threat[1]
            size, half = max(length2(dx, dy), 0.1), length2(house["w"], house["d"]) / 2
            if length2(x - house["x"], y - house["y"]) - half < best[0]:
                best = (length2(x - house["x"], y - house["y"]) - half,
                        house["x"] + dx / size * (half + 3), house["y"] + dy / size * (half + 3))
        return self.free(best[1], best[2])

    def ground(self, x: float, y: float, threat) -> list[list[float]]:
        """Where a tank may come within reach of a squad at (x, y): the threat itself if it is so
        near, else open ground towards it, and the hill."""
        reach, bearing = self.gun["reach"], atan2(threat[1] - y, threat[0] - x)
        if length2(threat[0] - x, threat[1] - y) < reach:
            return [[*threat[:2], self.arena.height(threat[0], threat[1]) + 1.5]]
        spots = []
        for turn in (0.0, -PI / 4, PI / 4):
            s, c = sin_cos(bearing + turn)
            spots += [(x + reach * share * c, y + reach * share * s) for share in (0.4, 0.7)]
        hill = self.arena.hill
        dx, dy = hill["x"] - x, hill["y"] - y
        size = length2(dx, dy)
        if 0.7 * reach < size < 0.7 * reach + hill["r"]:    # its near side
            spots.append((x + dx / size * 0.7 * reach, y + dy / size * 0.7 * reach))
        return [[a, b, self.arena.height(a, b) + 1.2] for a, b in spots
                if self.inside(a, b, EDGE) and not self.arena.in_wood(a, b)]

    def overlooks(self, x: float, y: float, marks: list) -> int:
        """How many of these places a man who kneels at (x, y) sees."""
        at = [x, y, self.arena.height(x, y) + 1.0]
        return len([mark for mark in marks if clear_line(self.world, at, mark)])

    def overlook(self, x: float, y: float, far: float) -> tuple[float, float]:
        """The covered place near (x, y) that has most of the ground where tanks drive within
        reach of its rockets."""
        threat, found = self.threat(), [self.covered(x, y, far), (x, y)]
        bearing = atan2(threat[1] - y, threat[0] - x)
        for w in self.arena.woods:                          # the rim of a wood, all round but its back
            if length2(x - w["x"], y - w["y"]) - w["r"] < far:
                for k in range(-3, 4):
                    s, c = sin_cos(bearing + k * PI / 6)
                    r = max(w["r"] - 6, 1.0)
                    found.append((w["x"] + r * c, w["y"] + r * s))
        for house in self.arena.houses:                     # past either corner of a house
            half = length2(house["w"], house["d"]) / 2 + 2
            if length2(x - house["x"], y - house["y"]) - half < far:
                found += self.corners(house, threat[0], threat[1])
        best = None
        for i, (px, py) in enumerate(found):
            away = length2(px - x, py - y)
            if (i > 1 and away > far) or not self.inside(px, py, 14.0):
                continue
            px, py = self.free(px, py)
            worth = self.overlooks(px, py, self.ground(px, py, threat)) / 6 + cover(self.world, px, py, threat) \
                - 0.3 * away / max(far, 1.0)
            if best is None or worth > best[0] + 1e-9:
                best = (worth, px, py)
        return (x, y) if best is None else best[1:]

    def corners(self, house: dict, x: float, y: float) -> list[tuple[float, float]]:
        """Beside a house, seen from (x, y): one place on either side."""
        half = length2(house["w"], house["d"]) / 2 + 2
        s, c = sin_cos(atan2(y - house["y"], x - house["x"]))
        return [(house["x"] - side * half * s, house["y"] + side * half * c) for side in (1, -1)]

    # -- who is out there

    def aim_at(self, uid: str) -> list[float]:
        """What to hit of an enemy: his crew or his men, where he was last seen."""
        x, y, z = self.known[uid]["pos"]
        if uid in self.world.squads:
            return [x, y, z + 0.5]
        return [x, y, z + self.world.unit_spec(uid).turret_at[2]]

    def foes(self) -> list[tuple[bool, float, str]]:
        """The enemies thought to be fighting: those in sight first, then the nearest."""
        out = []
        for uid, entry in self.known.items():
            if entry["status"] == FIGHTING and self.t - entry["t"] < 90:
                out.append((not entry["seen"], length2(entry["pos"][0] - self.mid[0], entry["pos"][1] - self.mid[1]), uid))
        out.sort()
        return out

    def eyes(self) -> list[list[float]]:
        """Where enemies look from, the nearest first; from the hill if none is known."""
        found = [self.aim_at(uid) for _, _, uid in sorted(self.foes(), key=lambda foe: foe[1:])]
        hill = self.arena.hill
        return found or [[hill["x"], hill["y"], self.arena.height(hill["x"], hill["y"]) + 2.5]]

    def threat(self) -> list[float]:
        """What the squad looks out for: whom it goes for, the nearest enemy in sight,
        whoever struck it, where its order says to look, an enemy remembered, or else
        the hill, and from there the enemy's side."""
        squad, foes = self.squad, self.foes()
        note = self.mind.get("hunt") or self.mind.get("tank") or self.mind.get("aim")
        if note is not None and self.known.get(note["at"], {}).get("status") == FIGHTING:
            return self.aim_at(note["at"])
        if foes and not foes[0][0]:
            return self.aim_at(foes[0][2])
        if squad.hit_from is not None and self.t - squad.hit_at < 20:
            return self.towards(squad.hit_from)
        if "face" in squad.order:
            x, y = squad.order["face"]
        elif foes:
            return self.aim_at(foes[0][2])
        else:
            x, y = self.arena.hill["x"], self.arena.hill["y"]
            if length2(x - self.mid[0], y - self.mid[1]) < 1.5 * self.arena.hill["r"]:
                x, y = self.mid[0] + (300 if squad.side == "a" else -300), self.mid[1]
        return [x, y, self.arena.height(x, y) + 1.5]

    def towards(self, way: list[float]) -> list[float]:
        """A point 300 m that way, where a shot may have come from."""
        size, edge = max(length2(way[0], way[1]), 0.1), self.arena.size - 1
        x = min(max(self.mid[0] + 300 * way[0] / size, 1.0), edge)
        y = min(max(self.mid[1] + 300 * way[1] / size, 1.0), edge)
        return [x, y, self.arena.height(x, y) + 2.0]

    def watchers(self) -> list[tuple]:
        """The enemies whose looks make a way dearer, as ``route.Watched`` wants them, on
        a grid of 8 m so that what one of them sees is not found out anew at every step."""
        rule, out = self.rule["fear"], []
        for _, _, uid in self.foes()[:int(rule["most"])]:
            x, y, z = (8.0 * int(v / 8 + 0.5) for v in self.known[uid]["pos"])
            foe, way = self.world.machines.get(uid), (0.0, 0.0, -1.0)
            if foe is not None and self.world.spec(foe).fixed:
                front = _footprint(self.world, foe)
                way = (front[2], front[3], cos(self.world.spec(foe).turret["arc"] + 0.1))
            out.append((x, y, self.arena.height(x, y) + 1.8, rule["machine" if foe is not None else "squad"], *way))
        return out

    # -- marching

    def march(self, goal, why: str) -> None:
        """Set out for ``goal`` by the most covered way that is not much longer."""
        squad, mind = self.squad, self.mind
        for note in ("post", "done"):
            mind.pop(note, None)
        men = squad.up()
        points = self.way(goal, why)
        along = [0.0]
        for a, b in zip(points, points[1:]):
            along.append(along[-1] + length2(b[0] - a[0], b[1] - a[1]))
        old = mind.get("go", {})
        go = mind["go"] = {"goal": points[-1][:], "why": why, "route": points, "along": along, "s": 0.0, "v": 0.0,
                           "bounds": False, "t": self.t, "tries": old.get("tries", 0), "mark": [0.0, self.t],
                           "foes": sorted(uid for _, _, uid in self.foes())}
        # whoever is on the left takes a place on the left
        px, py, tx, ty = _along(go, 0.0)
        slots = sorted((man.mind["slot"] for man in men), key=lambda slot: slot[1])
        for slot, (_, i) in zip(slots, sorted(((man.y - py) * tx - (man.x - px) * ty, i) for i, man in enumerate(men))):
            men[i].mind["slot"] = slot
        for man in men:                                     # and an assistant one beside his gunner
            gunner = self.gunner(man)
            if gunner is not None and gunner.state != "down":
                back, side = gunner.mind["slot"]
                man.mind["slot"] = [back + 0.5, side + self.rule["team"]["apart"]]
        lead = 0.0
        for man in men:
            man.mind["s"] = (man.x - px) * tx + (man.y - py) * ty
            lead += man.mind["s"] + man.mind["slot"][0]
        go["s"] = lead / len(men)
        self.keep_going(go)

    def way(self, goal, why: str) -> list[list[float]]:
        """The route from the middle of the squad to a place, itself included. Men with rockets
        go round where they would be seen, and much further when they go for a machine."""
        if self.gun is not None:
            note, rule = self.mind.get("hunt"), self.rule["stalk"]
            if why not in ("hunt", "wait"):
                return stalk.short_way(self, goal, stalk.eyes(self), rule["passing"])
            if note is None or not self.stalks(note["at"]):
                return stalk.short_way(self, goal, stalk.eyes(self), rule["watched"])
            to = stalk.target(self, note["at"], note)       # that place was chosen for its way
            return stalk.way(self, goal, stalk.eyes(self, note["at"], to), rule["watched"])
        x, y = min(((man.x, man.y) for man in self.squad.up()),
                   key=lambda p: length2(p[0] - self.mid[0], p[1] - self.mid[1]))
        return [[x, y]] + [[float(p[0]), float(p[1])]
                           for p in route.find_on_foot(self.world, (x, y), goal, self.watchers())]

    def keep_going(self, go: dict) -> None:
        """Twice a second on the way: how fast, whether by bounds, and whether the way is
        still a good one."""
        rule, squad = self.rule["move"], self.squad
        if self.shoots:                                     # not stuck: it has stopped to shoot
            go["mark"][1] = self.t
            return
        men, done = squad.up(), 0.0
        behind = sorted(go["s"] - man.mind["slot"][0] - man.mind["s"] for man in men)[len(men) // 2]
        for man in men:
            done += man.mind["s"] / len(men)
        fight = self.rule["attack"]
        go["bounds"] = squad.order["action"] == "attack" and go["why"] not in ("away", "hide") and "aim" in self.mind
        speed = self.speed(*self.mid)
        if go["bounds"]:
            speed *= (fight["groups"] - 1) / fight["groups"]
        go["v"] = 0.95 * speed * max(0.1, min(1.0, 1.6 - behind / 10))      # wait if half of them fall behind
        if done > go["mark"][0] + 2:
            go["mark"] = [done, self.t]
        elif self.t - go["mark"][1] > rule["stuck_s"]:
            go["tries"] += 1
            if go["tries"] > rule["tries"]:
                self.tell("stuck")
                self.mind.pop("go")
                self.mind.update(done=True, stuck=True)
                self.post(*self.mid)
                return
            self.march_on(go)
            return
        if self.t - go["t"] > rule["again_s"] and go["along"][-1] - go["s"] > 60:
            foes = sorted(uid for _, _, uid in self.foes())
            if any(uid not in go["foes"] for uid in foes):  # somebody new looks at it
                self.march_on(go)

    def march_on(self, go: dict) -> None:
        """Look for another way to where the squad is going."""
        note = self.mind.get("hunt")
        if go["why"] == "hunt" and self.gun is not None and note is not None and self.stalks(note["at"]):
            stalk.set_out(self, note["at"], note, go["goal"])
        else:
            self.march(go["goal"], go["why"])

    def speed(self, x: float, y: float) -> float:
        rule = self.rule["move"]
        if self.squad.order.get("speed") == "careful":
            return rule["walk"]
        return rule["jog" if self.arena.in_wood(x, y) else "run"]

    def advance(self, go: dict) -> None:
        """The squad's place on its route moves on; near the end the men spread out."""
        go["s"] += go["v"] * THINK_S
        if go["along"][-1] - go["s"] <= 20:
            self.arrive(go)

    def arrive(self, go: dict) -> None:
        """Take up places where the way ends."""
        self.mind.pop("go")
        why = go["why"]
        if why == "away":
            self.mind.update(away=self.t, done=True)
        elif why not in ("hunt", "wait"):
            self.mind["done"] = True
        if why not in ("away", "hide") and "told" not in self.mind:
            self.mind["told"] = True
            self.tell("arrived")
        hide = why in ("away", "hide", "cover") or stalk.hides(self, why, go["goal"])
        self.post(*(go["goal"] if hide or why in ("hunt", "wait", "scout") else self.haven(*go["goal"])), hide)

    # -- places

    def blocked(self, x: float, y: float, pad: float) -> bool:
        if not self.inside(x, y, EDGE):
            return True
        for box in self.solid:
            if _inside(box, pad, x, y):
                return True
        return False

    def post(self, x: float, y: float, hide: bool = False) -> None:
        """Take up places around (x, y): each man where he is best covered from the threat
        and sees it, or, to ``hide``, where it cannot see him."""
        rule, world, men, threat = self.rule["post"], self.world, self.squad.up(), self.threat()
        if world.works and self.dig_in(x, y, threat):
            return
        solid = _solid(world, x, y, 40.0)
        found, turn = [], self.rng.uniform(0, TAU)
        marks = None if self.gun is None or hide else self.ground(x, y, threat)
        look = 1.5 if "hunt" in self.mind else 0.6          # who came to shoot has to see
        spots = [(man.mind["to"][0], man.mind["to"][1], 0.25) for man in men if "to" in man.mind and "post" in self.mind]
        for k in range(int(rule["spots"])):                 # like the seeds of a sunflower, a little off
            far = rule["reach"] * sqrt((k + 0.5) / rule["spots"])
            s, c = sin_cos(turn + k * 2.39996)
            spots.append((x + far * c + self.rng.uniform(-1, 1), y + far * s + self.rng.uniform(-1, 1), 0.0))
        for px, py, bonus in spots:
            if not self.inside(px, py, EDGE) or any(_inside(box, 0.9, px, py) for box in solid) \
                    or any(length2(px - a, py - b) < 3.5 for a, b in self.others):
                continue
            if world.works and works.slows(world, px, py) < 1:
                continue
            safe = cover(world, px, py, threat)
            if marks is None:
                view = 1.0 if clear_line(world, [px, py, self.arena.height(px, py) + 0.8], threat) else 0.0
            else:
                view = self.overlooks(px, py, marks) / max(1, len(marks))
            worth = safe + look * (1 - view if hide else view) + bonus - 0.012 * length2(px - x, py - y) \
                + self.rng.uniform(0, 0.15)
            found.append((worth, px, py, safe, view))
        found.sort(reverse=True)
        chosen: list[tuple] = []
        men = [man for man in men if self.gunner(man) is None]          # assistants go where their gunners go
        for room in (0.95 * self.rule["move"]["apart"], 2.8):   # closer together only where there is no room
            for spot in found:
                if len(chosen) < len(men) and all(length2(spot[1] - a[1], spot[2] - a[2]) >= room for a in chosen):
                    chosen.append(spot)
        first = [self.gun is not None and rockets.works(world, man) for man in men]     # they need the view
        pairs = sorted((length2(spot[1] - man.x, spot[2] - man.y) - (1000 + 60 * spot[4] if first[i] else 0), i, j)
                       for i, man in enumerate(men) for j, spot in enumerate(chosen))
        placed: dict[int, int] = {}
        for _, i, j in pairs:
            if i not in placed and j not in placed.values():
                placed[i] = j
        for i, man in enumerate(men):
            spot = chosen[placed[i]] if i in placed else (0.0, man.x, man.y, 0.0)
            man.mind.update(to=[spot[1], spot[2]], snug=spot[3] >= self.rule["cover"]["snug"])
            man.mind.pop("mark", None)
        self.pair_up(threat)
        self.mind["post"] = {"x": x, "y": y, "to": threat, "hide": hide, "t": self.t}

    def dug_in(self) -> bool:
        """Whether the squad has taken up a field work."""
        return "work" in self.mind.get("post", {})

    def dig_in(self, x: float, y: float, threat) -> bool:
        """Take up the field work at (x, y), if there is a free one that is of use there: who is
        hunting has to see from it whom he hunts."""
        world, men = self.world, self.squad.up()
        work = works.shelter(world, self.squad, x, y, world.catalog["works"]["use"]["beside"], threat)
        if work is None:
            return False
        spots = works.places(world, work, len(men), threat)
        if "hunt" in self.mind and not clear_line(world, eyes_of(world, Man(*spots[0], "rifle"), "stand"), threat):
            return False
        # whoever has the better weapon goes where one fires from, his mate beside him
        order = sorted(range(len(men)), key=lambda i: (men[i].team or (0 if men[i].gun != "rifle" else 100), i))
        if work["kind"] != "bunker":                        # nobody crosses the others: each to the nearest end
            head = [spots[0][0] - spots[-1][0], spots[0][1] - spots[-1][1]]
            order = sorted(range(len(men)), key=lambda i: (-self.along(men, men[i], head), men[i].team or 0, i))
        for i, spot in zip(order, spots):
            men[i].mind.update(to=list(spot), snug=True)
            men[i].mind.pop("mark", None)
        self.mind["post"] = {"x": work["x"], "y": work["y"], "to": threat, "hide": False, "t": self.t, "work": work["id"],
                             "men": len(men)}
        return True

    def along(self, men: list[Man], man: Man, way: list) -> float:
        """How far a man is this way; the two of a team are taken as one."""
        pair = [other for other in men if other is man or (man.team and other.team == man.team)]
        far = 0.0
        for other in pair:
            far += (other.x * way[0] + other.y * way[1]) / len(pair)
        return far

    def keep_watch(self) -> None:
        """Stay, and turn to a threat that has gone somewhere else, but not at every hop."""
        note, rule = self.mind.get("post"), self.rule["post"]
        if note is None:
            self.post(*self.mid)
            return
        if "work" in note and note["men"] != len(self.squad.up()):      # close up
            self.post(note["x"], note["y"])
            return
        if self.t - note["t"] < rule["every_s"]:
            return
        x, y, _ = self.threat()
        if abs(wrap(atan2(y - note["y"], x - note["x"])
                    - atan2(note["to"][1] - note["y"], note["to"][0] - note["x"]))) > rule["turn"]:
            self.post(note["x"], note["y"], note["hide"])

    # -- going after somebody

    def quarry(self) -> str | None:
        """The enemy an attacker goes for: the one it was sent for, or, on its way to a
        place, the one it shoots at or meets."""
        order = self.squad.order
        if order["action"] != "attack":
            return None
        if "target" in order:
            uid = order["target"]
            return uid if self.known.get(uid, {}).get("status") == FIGHTING and "stuck" not in self.mind else None
        old = self.mind.get("hunt")
        if old is not None:
            entry = self.known.get(old["at"], {})
            if entry.get("status") == FIGHTING and self.t - entry["t"] < 15:
                return old["at"]
        if order.get("fire") == "hold":
            return None
        for _, far, uid in self.foes():
            if far < self.rule["attack"]["meet"] and uid not in self.world.boats and harms(self.world, self.squad, uid) and sees(self.world, self.squad, uid):
                return uid
        return None

    def hunt(self, uid: str) -> None:
        if self.stalks(uid):
            stalk.hunt(self, uid)
            return
        mind, rule, entry = self.mind, self.rule["attack"], self.known[uid]
        x, y = entry["pos"][0], entry["pos"][1]
        note = mind.get("hunt")
        if note is None or note["at"] != uid:
            note = mind["hunt"] = {"at": uid, "x": x, "y": y, "bad": [], "t": self.t, "line": self.t}
            self.close_in(uid, note)
        elif length2(x - note["x"], y - note["y"]) > 40 and self.t - note["t"] > 5:     # it has moved
            note.update(x=x, y=y, bad=[], t=self.t, line=self.t)
            self.close_in(uid, note)
        elif "go" not in mind:
            if self.has_line(uid):
                note["line"] = self.t
            elif "post" not in mind:
                self.post(*self.mid)
            elif self.t - max(note["line"], mind["post"]["t"] + 3) > rule["line_s"] and len(note["bad"]) < rule["tries"]:
                note.update(bad=note["bad"] + [[mind["post"]["x"], mind["post"]["y"]]], t=self.t, line=self.t)
                self.close_in(uid, note)
            else:
                self.keep_watch()

    def close_in(self, uid: str, note: dict) -> None:
        x, y = self.firing_spot(uid, note["bad"])
        if length2(x - self.mid[0], y - self.mid[1]) < 12:
            self.mind.pop("go", None)
            self.post(x, y)
        else:
            self.march((x, y), "hunt")

    def has_line(self, uid: str) -> bool:
        """Whether two of three men could hit an enemy from where they are, or one a machine
        with his rocket."""
        target, free = self.aim_at(uid), 0
        if self.gun is not None and uid in self.world.machines:
            note = self.mind.get("tank")
            if note is not None and note["at"] == uid and note["odds"] < self.gun["fair"]:
                return False                                # it shows nothing but its front
            return any(clear_line(self.world, [man.x, man.y, self.arena.height(man.x, man.y) + 1.0], target, (uid,))
                       and length2(target[0] - man.x, target[1] - man.y) < self.gun["reach"]
                       for man in self.squad.up() if rockets.works(self.world, man))
        men = self.squad.up()
        for man in (men[0], men[len(men) // 2], men[-1]):
            at = eyes_of(self.world, man, "stand") if self.world.works and works.hidden(self.world, man) \
                else [man.x, man.y, self.arena.height(man.x, man.y) + 0.8]
            free += clear_line(self.world, at, target, (uid,))
        return free >= 2

    def stalks(self, uid: str) -> bool:
        """Whether this is a machine that can drive, and the squad goes for it with rockets."""
        foe = self.world.machines.get(uid)
        return self.gun is not None and foe is not None and not self.world.spec(foe).fixed and uid not in self.world.boats

    def stands_off(self, rule: dict) -> dict:
        """The rule for how far from a target to shoot."""
        return rule

    def firing_spot(self, uid: str, bad: list) -> tuple[float, float]:
        """Where to shoot at an enemy from: within good range and with a free line, for a
        fixed gun beside its arc and its shield, in cover, seen by few others, and not too
        far to walk. Everything counts in metres of the way there."""
        world, arena, rule = self.world, self.arena, self.rule["attack"]
        target, foe = self.aim_at(uid), world.machines.get(uid)
        fixed = foe is not None and world.spec(foe).fixed
        others = [self.aim_at(o) for _, far, o in self.foes() if o != uid and far < 600][:3]
        mates = [s.mind["go"]["goal"] if "go" in s.mind else s.at()
                 for s in world.squads_of(self.squad.side) if s is not self.squad]
        ground, found = route.grid(world, men=True), []
        front, arc = 0.0, 0.0
        if fixed:
            way = _footprint(world, foe)
            front, arc = atan2(way[3], way[2]), world.spec(foe).turret["arc"]
        if self.gun is not None and foe is not None:        # a gun, with rockets: nearer
            rule = {**rule, "near": self.gun["near"] - 10, "far": self.gun["far"] + 10}
        rule = self.stands_off(rule)
        rings = [rule["near"] + 10 + ring * (rule["far"] - rule["near"] - 20) / 3 for ring in range(4)]
        for far in [rule["in_wood"]] + rings:               # the nearest only for one deep in a wood
            for k in range(20):
                angle = front + k * TAU / 20
                off = abs(wrap(angle - front))
                if fixed and off < arc + rule["past"]:
                    continue
                s, c = sin_cos(angle)
                x, y = target[0] + far * c, target[1] + far * s
                if not self.inside(x, y, 20.0) or ground.house_on(x, y, x + 0.1, y, 2.0):
                    continue
                dx, dy = x - self.mid[0], y - self.mid[1]
                cost = length2(dx, dy) + 0.3 * max(0.0, far - 100)
                if far == rule["in_wood"]:
                    cost += 100
                if fixed:
                    cost += 100 * max(0.0, rule["side"] - off)
                    for share in (0.25, 0.5, 0.75):         # not across its front
                        gx, gy = self.mid[0] + dx * share - target[0], self.mid[1] + dy * share - target[1]
                        if length2(gx, gy) < 300 and abs(wrap(atan2(gy, gx) - front)) < arc:
                            cost += 40
                for spot in bad:
                    cost += 250 if length2(x - spot[0], y - spot[1]) < 30 else 0
                for spot in mates:
                    cost += 80 if length2(x - spot[0], y - spot[1]) < 25 else 0
                found.append((cost, x, y))
        found.sort()
        best = None
        for cost, x, y in found:
            if best is not None and cost >= best[0]:
                break
            at = [x, y, arena.height(x, y) + 0.8]
            if world.works:                                 # round to where they have no cover
                cost += 150 * works.cover(world, target[0], target[1], at)
            cost += 40 * max(0.0, 1 - 2 * cover(world, x, y, target))
            if not clear_line(world, at, target, (uid,)):
                cost += 400
            for other in others:
                cost += 40 if clear_line(world, at, other) else 0
            if best is None or cost < best[0]:
                best = (cost, x, y)
        return self.mid if best is None else best[1:]

    # -- out of sight

    def hidden(self, x: float, y: float, eyes: list) -> bool:
        """Whether none of these eyes sees men who lie here."""
        at = [x, y, self.arena.height(x, y) + 0.7]
        rule = self.world.catalog["sight"]
        near = 1.4 * rule["base"] * self.rule["sight"]["size"] * rule["in_wood"]
        deep = self.arena.in_wood(x, y)
        return not any(clear_line(self.world, e, at) and not (deep and length2(e[0] - x, e[1] - y) > near) for e in eyes)

    def hideaway(self, x: float, y: float, eyes: list) -> tuple[float, float]:
        """The nearest spot to (x, y) that none of these eyes sees and that is no nearer to
        the first of them, else straight away from that one. A field work is as good."""
        own = self.shelter(x, y, eyes[0])
        if own is not None:
            return own
        rule, ground = self.rule["away"], route.grid(self.world, men=True)
        dx, dy = x - eyes[0][0], y - eyes[0][1]
        far = max(length2(dx, dy), 0.1)
        first = atan2(dy, dx)
        for ring in range(int(rule["reach"] / 12) + 1):
            count = 6 * ring or 1
            for k in range(count):
                s, c = sin_cos(first + (k + 1) // 2 * (1 if k % 2 else -1) * TAU / count)
                px, py = x + 12 * ring * c, y + 12 * ring * s
                if self.inside(px, py, 14.0) and length2(px - eyes[0][0], py - eyes[0][1]) > far - 15 \
                        and not ground.house_on(px, py, px + 0.1, py, 2.0) and self.hidden(px, py, eyes):
                    return px, py
        back, most = rule["back"], self.arena.size - 14
        return self.free(min(max(x + dx / far * back, 14.0), most), min(max(y + dy / far * back, 14.0), most))

    def falls_back(self) -> bool:
        """A squad under fire with nobody to shoot at does not lie there and take it. One with a
        rocket ready for a target sends that off first."""
        squad, mind = self.squad, self.mind
        if self.shoots and rockets.ready(squad) or not self.shaken(1.5 if self.dug_in() else 0.5):
            return False
        if self.gun is not None and stalk.goes_on(self):
            return False
        if self.dug_in():                                   # nowhere better than here, as long as it helps
            own = works.shelter(self.world, squad, mind["post"]["x"], mind["post"]["y"], 1.0, self.towards(squad.hit_from))
            if own is not None and own["id"] == mind["post"]["work"]:
                return False
        rest, note = "done" in mind, mind.get("hunt")
        if note is not None and self.gun is not None and self.stalks(note["at"]):       # not that way again
            spot = mind["go"]["goal"] if "go" in mind else self.mid
            note.update(fled=True, bad=note["bad"][-3:] + [[spot[0], spot[1]]])
            note.pop("dash", None)
        else:
            mind.pop("hunt", None)
        self.tell("falls_back")
        self.march(self.hideaway(*self.mid, [self.towards(squad.hit_from)]), "away")
        mind.update(away=self.t, fled=self.t, rest=rest)
        return True

    def shaken(self, much: float) -> bool:
        """Whether it is under fire that it can do nothing about, by ``much`` of what keeps men down, and has not
        fallen back from it already."""
        squad, mind, rule = self.squad, self.mind, self.rule["away"]
        if squad.hit_from is None or self.t - squad.hit_at > rule["hit_s"] or "aim" in mind or "away" in mind \
                or squad.order["action"] in ("retreat", "cover", "scout") or squad.hit_at <= mind.get("fled", NEVER) \
                or self.t - mind.get("fled", NEVER) < rule["again_s"] or squad.stress < self.rule["nerves"]["free"] * much:
            return False
        return not any(far < 300 and soft(self.world, uid) and sees(self.world, squad, uid) for _, far, uid in self.foes())

    # -- scouting

    def scout(self) -> None:
        """Watch the place it was sent to from where it is hard to see (contracts 7.1)."""
        mind, squad, t = self.mind, self.squad, self.t
        rule, note = self.world.catalog["scout"], mind.setdefault("scout", {"mode": "go", "t": t})
        near = min((far for _, far, uid in self.foes() if sees(self.world, squad, uid)), default=1e9)
        fled = note.get("fled", NEVER)
        noticed = t - squad.hit_at < rule["alarm_s"] or near < shown(self.world, squad)
        if noticed and t - fled > rule["alarm_s"] and (note["mode"] == "go" or "go" not in mind):
            if note["mode"] == "go" or t - fled > rule["hide_s"]:
                self.tell("backs_off")
            note.update(mode="hide", t=t, fled=t)
            eyes = [self.towards(squad.hit_from)] if t - squad.hit_at < rule["alarm_s"] and squad.hit_from else []
            self.march(self.hideaway(*self.mid, eyes + self.eyes()[:3]), "hide")
            return
        if "go" in mind:
            return
        if note["mode"] == "hide" and t - max(note["t"], mind["post"]["t"] if "post" in mind else NEVER) < rule["hide_s"]:
            return
        if note["mode"] == "go" and "done" in mind:
            self.keep_watch()
            return
        spot = self.vantage(*squad.order["to"])
        if spot is None:                                    # they are everywhere there: look again later
            note.update(mode="hide", t=t)
            if "post" not in mind:
                self.post(*self.mid, True)
            return
        note.update(mode="go", t=t)
        self.march(spot, "scout")

    def vantage(self, tx: float, ty: float) -> tuple[float, float] | None:
        """The best spot to watch a place from: it sees the place and much round it, from
        cover, and is far enough from every enemy known. None if there is none."""
        world, arena, rule = self.world, self.arena, self.world.catalog["scout"]
        ground, foes = route.grid(world, men=True), self.eyes() if self.foes() else []
        sight = world.catalog["sight"]
        open_ = sight["base"] * self.rule["sight"]["size"]
        marks = [[tx, ty, arena.height(tx, ty) + 1.5]]
        for k in range(6):
            s, c = sin_cos(k * PI / 3)
            x, y = min(max(tx + 130 * c, 0.0), arena.size), min(max(ty + 130 * s, 0.0), arena.size)
            marks.append([x, y, arena.height(x, y) + 1.5])
        best = None
        for ring in range(1, int(rule["reach"] / 50) + 1):
            for k in range(12):
                s, c = sin_cos(k * PI / 6)
                x, y = tx + 50 * ring * c, ty + 50 * ring * s
                if not self.inside(x, y, 20.0) or ground.house_on(x, y, x + 0.1, y, 2.0):
                    continue
                wood = arena.in_wood(x, y)
                shows = open_ * (sight["in_wood"] if wood else 1.0)
                if any(length2(x - e[0], y - e[1]) < shows * rule["margin"] for e in foes):
                    continue
                worth = (40 if wood else 0) - 6 * ring - 0.2 * length2(x - self.mid[0], y - self.mid[1]) \
                    - (40 if 50 * ring < shows else 0)
                if best is not None and worth + 8 * 18 <= best[0]:
                    continue
                at = [x, y, arena.height(x, y) + 0.8]
                for i, mark in enumerate(marks):
                    worth += (8 if i else 96) if clear_line(world, at, mark) else 0
                if best is None or worth > best[0]:
                    best = (worth, x, y)
        return None if best is None else best[1:]

    # -- each man

    def step(self, i: int, man: Man) -> None:
        """Three times a second a man looks where to go next, and how."""
        squad, go, rule = self.squad, self.mind.get("go"), self.rule["move"]
        flee = self.dodge(man.x, man.y) if self.moving and not (self.world.works and works.hidden(self.world, man)) else None
        if flee is not None:
            self.run(man, *flee, rule["run"] * (rule["hurt"] if man.state == "hurt" else 1.0), flees=True)
            return
        if go is None or squad.pinned:
            self.to_place(man)
            return
        if self.shoots:
            self.rest(man, firing(self.world, man) if rockets.works(self.world, man) else "lie")
            return
        gunner = self.gunner(man)
        if gunner is not None:
            man.mind["s"] = max(man.mind["s"], _project(go, man.x, man.y, man.mind["s"]))
            self.stay_with(man, gunner)
            return
        if go["bounds"] and int(self.t / self.rule["attack"]["bound_s"]) % self.rule["attack"]["groups"] \
                == i % self.rule["attack"]["groups"]:       # his turn to stay and shoot
            self.rest(man, "kneel" if self.arena.in_wood(man.x, man.y) else "lie")
            return
        s = man.mind["s"] = max(man.mind["s"], _project(go, man.x, man.y, man.mind["s"]))
        back, side = man.mind["slot"]
        side += 1.5 * sin(s / 12 + 2.1 * i)                 # nobody runs as straight as a rail
        for ahead, share in ((6, 1.0), (9, 0.5), (13, 0.0), (20, 0.0)):     # not at a point in a house
            px, py, tx, ty = _along(go, s + ahead)
            px, py = px - ty * side * share, py + tx * side * share
            if not self.solid or not self.blocked(px, py, 1.0):
                break
        most = self.speed(man.x, man.y) * man.mind["pace"] * (rule["hurt"] if man.state == "hurt" else 1.0)
        want = go["v"] + 0.5 * (go["s"] - back - s)
        if want < (0.8 if man.vx == 0 and man.vy == 0 else 0.35) * most:
            self.rest(man, "kneel")                         # he is ahead of the others
            return
        if length2(px - man.x, py - man.y) < 3:             # inside of a bend: look further along
            man.mind["s"] += most * STEP_S
        self.run(man, px, py, min(most, want))

    def stay_with(self, man: Man, gunner: Man) -> None:
        """On the way an assistant keeps beside his gunner, or goes to him where he fell."""
        rule, apart = self.rule["move"], self.rule["team"]["apart"]
        speed = length2(gunner.vx, gunner.vy)
        x, y = gunner.x + gunner.vx * STEP_S, gunner.y + gunner.vy * STEP_S
        if speed > 0:                                       # to his left, half a step behind
            x, y = x - (gunner.vy * apart + 0.5 * gunner.vx) / speed, y + (gunner.vx * apart - 0.5 * gunner.vy) / speed
        far = length2(x - man.x, y - man.y)
        if speed == 0 and far < apart + 0.5:
            self.rest(man, gunner.pose if gunner.state != "down" else "lie")
            return
        most = 1.25 * self.speed(man.x, man.y) * (rule["hurt"] if man.state == "hurt" else 1.0)
        if self.blocked(x, y, 0.75) or speed == 0:
            x, y = gunner.x, gunner.y                       # up to him, but not onto him
            far = max(0.0, length2(x - man.x, y - man.y) - apart)
        self.run(man, x, y, min(most, max(0.5, far / STEP_S)))

    def to_place(self, man: Man) -> None:
        """To his own place, and down there. Pinned men crawl."""
        rule, pinned = self.rule["move"], self.squad.pinned
        armed = self.gun is not None and rockets.works(self.world, man)
        if self.shoots and armed and man.mind.get("line"):  # he can do it from here
            self.rest(man, firing(self.world, man))
            return
        fallen, near = self.gunner(man) if man.team else None, self.rule["team"]["near"] - 1 if man.team else 0.0
        if fallen is not None and fallen.state == "down" and not self.dug_in() and (
                "to" not in man.mind or length2(man.mind["to"][0] - fallen.x, man.mind["to"][1] - fallen.y) > near):
            to, snug = self.beside(man, fallen.x, fallen.y, self.threat())
            man.mind.update(to=to, snug=snug)
        spot = man.mind.get("to")
        if spot is None:
            self.rest(man, "lie" if pinned else man.pose if man.pose != "run" else "kneel")
            return
        far = length2(spot[0] - man.x, spot[1] - man.y)
        if far > 0.05:
            mark = man.mind.get("mark")
            if mark is None or length2(man.x - mark[0], man.y - mark[1]) > (0.5 if pinned else 1.5):
                man.mind["mark"] = [man.x, man.y, self.t]
            elif self.world.works and works.on_his_way(self.world, man, spot):      # through wire, or in at a door
                man.mind["mark"] = [man.x, man.y, self.t]
            elif self.t - mark[2] > 3:                      # he does not get there: here, then
                man.mind["to"] = [man.x, man.y]
                man.mind.pop("mark")
                far = 0.0
        if far > 0.05:
            speed = rule["crawl"] if pinned else self.speed(man.x, man.y) * man.mind["pace"]
            self.run(man, spot[0], spot[1], speed * (rule["hurt"] if man.state == "hurt" else 1.0), pinned)
            return
        man.mind.pop("mark", None)                          # he is there: where he goes next he sets out anew
        if self.world.works and works.hidden(self.world, man):
            self.rest(man, "kneel" if pinned else "stand")
            return
        for box in self.solid:                              # something has come to stand on him
            if _inside(box, 0.3, man.x, man.y):
                man.mind["to"] = list(_out(box, 1.0, man.x, man.y))
        calm = man.mind.get("snug") and self.squad.stress < self.rule["nerves"]["free"] / 2
        self.rest(man, "kneel" if calm and not (self.shoots and not armed) else "lie")

    def rest(self, man: Man, pose: str) -> None:
        man.vx = man.vy = 0.0
        man.pose = pose

    def run(self, man: Man, ax: float, ay: float, speed: float, crawls: bool = False,
            flees: bool = False) -> None:
        """Set his course to a point, round what is in the way and not into his mates."""
        x, y = man.x, man.y
        ax, ay = min(max(ax, EDGE), self.arena.size - EDGE), min(max(ay, EDGE), self.arena.size - EDGE)
        if self.arena.sea is not None:
            ax, ay = water.ashore(self.arena, ax, ay, self.world.catalog["sea"]["men_wade"])
            speed *= water.shallow(self.world, x, y)
        solid, through = self.solid, False
        if self.world.works:
            end = ax, ay
            speed *= works.slows(self.world, x, y)
            ax, ay, own = works.through_door(self.world, x, y, ax, ay)
            if own is not None:                             # through its door, or about inside
                solid = [box for box in solid if box != own.box()]
            through = own is not None or ((ax, ay) != end and length2(ax - x, ay - y) < 6)
        if solid:
            ax, ay = self.way_round(x, y, ax, ay, solid)
        dx, dy = ax - x, ay - y
        far = length2(dx, dy)
        if far < 0.02:
            self.rest(man, "lie" if crawls else "kneel")
            return
        if self.arena.sea is not None:                      # the way there may lead through the sea, from the islet to the land
            step = min(1.0, 1.5 / far)
            deep = water.depth(self.arena, x + dx * step, y + dy * step)
            if deep > self.world.catalog["sea"]["men_wade"] + 0.05 and deep > water.depth(self.arena, x, y):
                self.rest(man, "kneel")
                return
        man.pose = "lie" if crawls else "run"
        if far <= speed * STEP_S:                           # there with the next steps
            man.vx, man.vy = dx / STEP_S, dy / STEP_S
            return
        ux, uy = dx / far, dy / far
        near, push = 0.75 * self.rule["move"]["apart"], 0.0
        if through:                                         # one after the other, close up
            near = 0.0
        for a, b in [(o.x, o.y) for o in self.squad.men if o is not man and o.state != "down"
                     and (not man.team or o.team != man.team)] + self.others:
            ex, ey = x - a, y - b
            if -near < ex < near and -near < ey < near and ex * ux + ey * uy < 1 and not crawls:
                gap = length2(ex, ey)                       # aside for whoever is ahead or beside him
                if gap < near:
                    push += (near - gap) / near * (1 if ey * ux - ex * uy >= 0 else -1)
        if push != 0:
            push = max(-1.2, min(1.2, 2 * push))
            wx, wy = ux - uy * push, uy + ux * push
            size = length2(wx, wy)
            if not self.blocked(x + wx / size * speed * STEP_S, y + wy / size * speed * STEP_S, 0.7):
                ux, uy = wx / size, wy / size
        if self.moving and not flees and self.dodge(x + 2 * ux, y + 2 * uy) is not None:
            self.rest(man, "kneel")                         # he lets it pass
            return
        man.vx, man.vy = ux * speed, uy * speed

    def way_round(self, x: float, y: float, ax: float, ay: float, solid: list) -> tuple[float, float]:
        """Where to go first from (x, y) to get to (ax, ay) without going through a wall."""
        for box in solid:
            if _inside(box, 0.75, x, y):
                return _out(box, 1.1, x, y)
            if _inside(box, 0.75, ax, ay):
                ax, ay = _out(box, 1.0, ax, ay)
        for _ in range(2):
            on = [box for box in solid if _crosses(box, 0.75, x, y, ax, ay)]
            if not on:
                break
            ax, ay = _round(min(on, key=lambda box: length2(box[0] - x, box[1] - y)), solid, x, y, ax, ay)
        return ax, ay

    # -- machines

    def dodge(self, x: float, y: float) -> tuple[float, float] | None:
        """Where to go from a point that a machine is about to drive over; None if it is
        out of the way."""
        for m in self.moving:
            vx, vy = m.vel[0], m.vel[1]
            v = length2(vx, vy)
            if v < 0.5:
                continue
            ux, uy, dx, dy = vx / v, vy / v, x - m.pos[0], y - m.pos[1]
            _, _, _, _, length, width = _footprint(self.world, m)
            side = dy * ux - dx * uy
            if -length - 1 < dx * ux + dy * uy < length + 2 + v * self.rule["run_over"]["look_s"] \
                    and abs(side) < width + 1.8:
                out = 6.0 if side >= 0 else -6.0
                return x - uy * out, y + ux * out
        return None

    def run_over(self) -> None:
        """Whoever did not get away is hurt and thrown aside."""
        rule, squad = self.rule["run_over"], self.squad
        for m in self.moving:
            box = None
            for i, man in enumerate(squad.men):
                if man.state == "down" or abs(man.x - m.pos[0]) > 6 or abs(man.y - m.pos[1]) > 6:
                    continue
                box = box or _footprint(self.world, m)
                if not _inside(box, 0.0, man.x, man.y):
                    continue
                if self.world.works and works.hidden(self.world, man):          # over his head
                    if self.rng.random() < self.world.catalog["works"]["trench"]["crush"]:
                        self.events += wound(self.world, squad, i, self.rng.random() < rule["down"], m.id)
                        strain(self.world, squad, rule["stress"], (m.pos[0] - man.x, m.pos[1] - man.y, 0.0), m.id)
                        self.events += settle(self.world, squad, m.id)
                        if squad.status != FIGHTING:
                            return
                    continue
                if length2(m.vel[0], m.vel[1]) > rule["speed"]:
                    self.events += wound(self.world, squad, i, self.rng.random() < rule["down"], m.id)
                    strain(self.world, squad, rule["stress"], (m.pos[0] - man.x, m.pos[1] - man.y, 0.0), m.id)
                if man.state != "down":
                    man.x, man.y = _free(self.world, [box], man.x, man.y, 0.4)
                    man.vx = man.vy = 0.0
                    if "to" in man.mind:
                        man.mind["to"] = [man.x, man.y]
                self.events += settle(self.world, squad, m.id)
                if squad.status != FIGHTING:
                    return


# -- along a route -------------------------------------------------------------------

def _along(go: dict, s: float) -> tuple[float, float, float, float]:
    """The point ``s`` metres along a route, and the way it runs there, bends rounded off."""
    x, y = _at(go, s)
    (ax, ay), (bx, by) = _at(go, s - 4), _at(go, s + 4)
    far = max(length2(bx - ax, by - ay), 1e-6)
    return x, y, (bx - ax) / far, (by - ay) / far


def _at(go: dict, s: float) -> tuple[float, float]:
    points, along = go["route"], go["along"]
    j = 1
    while j < len(points) - 1 and along[j] < s:
        j += 1
    a, b, size = points[j - 1], points[j], max(along[j] - along[j - 1], 1e-6)
    share = (s - along[j - 1]) / size
    return a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share


def _project(go: dict, x: float, y: float, s: float) -> float:
    """How far along the route a man at (x, y) is who was at ``s`` just now."""
    points, along = go["route"], go["along"]
    best = None
    for j in range(1, len(points)):
        size = along[j] - along[j - 1]
        if size < 1e-6 or along[j] < s - 3 and j < len(points) - 1 or along[j - 1] > s + 12:
            continue
        a, b = points[j - 1], points[j]
        ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
        t = (x - a[0]) * ux + (y - a[1]) * uy
        if j > 1:
            t = max(t, 0.0)
        if j < len(points) - 1:
            t = min(t, size)
        gap = length2(a[0] + ux * t - x, a[1] + uy * t - y)
        if best is None or gap < best[0] - 0.01:
            best = (gap, along[j - 1] + t)
    return s if best is None else best[1]
