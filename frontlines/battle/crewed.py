"""Teams with a weapon that is put up before it fires (docs/battle-teams-contracts.md, section 17):
two mortars and two machine guns, three men each.

A team is a ``Squad`` with ``team``: where its weapon is (``x``, ``y``, ``heading``), how far it is put up (``up``, 0 is
packed, 1 ready) and whether it is to be (``to``), the ``rounds`` a mortar has left or the seconds a machine gun has
fired, and how ``hot`` that is, in seconds of fire. ``TeamLeader`` is ``foot``'s leader for it: the three
walk as one, and each has his place about the weapon. ``think`` runs right after ``foot.think``: put up, pack, bring
the weapon round, take over from who falls. Whom the weapon fires at is decided in ``mortars`` and ``smallarms``.

Notes in ``Squad.mind`` besides those in ``foot``:

- ``begun``: it is putting up or packing, and finishes that unless its order changes;
- ``seat``: the field work the weapon is up in: ``work``, its part ``n``, and the ``side`` of it that it looks to (1 its front); a
  ``post`` in a work has one too, for when they get there;
- ``meets``: when it last could fire at the enemies for whom it stopped on its way; ``met``: when it went on;
- ``turn``: the heading it wants; ``shift``: the men bring it round: ``from``, ``to``, for ``s`` seconds so far;
- ``laid``: where the weapon is to point, radians to the left of its heading; ``lies``: where it does by now;
- ``hot``: it is silent until it has cooled; ``said``: events for ``think`` to pass on;
- ``lay``, ``near``, ``bombs``, ``reload`` belong to ``mortars``.
"""

from __future__ import annotations

from . import foot, route, works
from .foot import NEVER, THINK_S, _along, _inside, _out, _project, _solid
from .maths import PI, TAU, atan2, length2, sin_cos, wrap
from .model import FIGHTING, Man, Squad, World
from .sight import clear_line

# In a field work: how far ahead of its part's middle the weapon stands, and the posts of the men in the part's own frame.
TRENCH = {False: (1.3, ((0.35, 0.0), (0.35, 0.85), (0.35, -1.0))),      # a machine gun on the edge, the men on the step;
          True: (0.0, ((-0.15, 0.75), (0.15, -0.65), (-0.1, -1.45)))}   # a mortar on the floor
NEAR = 10.0                     # a weapon that is up so near to where it should be stays there
OUT = 96.0                      # how far to look for a place that will do at all: out of the middle of any wood
BUNKER = (2.1, ((1.1, 0.0), (1.0, 0.95), (0.4, -0.95)))


# -- what others ask ---------------------------------------------------------------

def is_team(world: World, squad: Squad) -> bool:
    return squad.team is not None


def kind_of(world: World, squad: Squad) -> str:
    """Its weapon's key in ``small_arms``."""
    return world.squad_specs[squad.spec].kind["crewed"]


def table(world: World, squad: Squad) -> dict:
    return world.catalog["small_arms"][kind_of(world, squad)]


def is_mortar(world: World, squad: Squad) -> bool:
    return squad.team is not None and "he" in table(world, squad)


def gunner(world: World, squad: Squad) -> Man | None:
    """The man at the weapon."""
    kind = kind_of(world, squad)
    return next((man for man in squad.up() if man.gun == kind), None)


def ready(world: World, squad: Squad) -> bool:
    """Whether the weapon can fire: up, manned, and not being brought round."""
    return squad.team["up"] >= 1 and "shift" not in squad.mind and gunner(world, squad) is not None


def rifles_fire(world: World, squad: Squad) -> bool:
    """Whether the men use their rifles: the weapon is packed, or a mortar cannot reach what is so near."""
    return squad.team["up"] == 0 or (squad.team["up"] >= 1 and "near" in squad.mind)


def throws(catalog: dict, gun: dict) -> tuple[float, float]:
    """From how near to how far a mortar throws its bombs on the flat."""
    far, (low, high) = gun["velocity"] * gun["velocity"] / catalog["physics"]["gravity"], gun["elevation"]
    return far * sin_cos(2 * high)[0], far * sin_cos(2 * low)[0]


def off(team: dict, bearing: float) -> float:
    """How far to the left of the weapon's heading a bearing is."""
    return wrap(bearing - team["heading"])


def _seat(squad: Squad) -> dict | None:
    """The field work it stands in, or will put up in."""
    if squad.team["up"] > 0 or squad.team["to"]:
        return squad.mind.get("seat")
    return squad.mind.get("post", {}).get("seat")


def _limits(world: World, squad: Squad, seat: dict | None) -> tuple[float, float] | None:
    """In a work: the middle of what a machine gun can be made to point at, and how far to either side. None elsewhere."""
    gun = table(world, squad)
    if seat is None or "he" in gun:
        return None
    part = works.lie(world).works[seat["work"]][seat["n"]]
    wide = world.catalog["works"]["bunker"]["arc"] if part.kind == "bunker" else PI / 3 + gun["arc"]
    return part.heading + (0.0 if seat["side"] > 0 else PI), wide


def may_point(world: World, squad: Squad, bearing: float) -> bool:
    """Whether the weapon can be brought round that far where it stands."""
    limits = _limits(world, squad, _seat(squad))
    return limits is None or abs(wrap(bearing - limits[0])) <= limits[1]


def _bound(world: World, squad: Squad, seat: dict | None, bearing: float) -> float:
    """The heading nearest to a bearing that a weapon can have there."""
    limits = _limits(world, squad, seat)
    if limits is not None:
        most = max(0.0, limits[1] - table(world, squad)["arc"])
        bearing = limits[0] + min(most, max(-most, wrap(bearing - limits[0])))
    return wrap(bearing)


def turn_to(world: World, squad: Squad, bearing: float) -> None:
    """Have the men bring the weapon round, as far as its place lets them."""
    squad.mind["turn"] = _bound(world, squad, _seat(squad), bearing)


def tell(world: World, squad: Squad, state: str) -> None:
    """A ``team`` event, given out with the next ``think``."""
    squad.mind.setdefault("said", []).append(
        {"type": "team", "t": round(world.t, 3), "unit": squad.id, "state": state,
         "pos": foot._rounded(world, squad.team["x"], squad.team["y"])})


def poses(teams: list[Squad]) -> list[float]:
    """One frame of all teams: ``x, y, up, heading, laid`` of each."""
    out: list[float] = []
    for squad in teams:
        team = squad.team
        out += (round(team["x"], 2), round(team["y"], 2), round(team["up"], 3), round(team["heading"], 3),
                round(squad.mind.get("lies", 0.0), 3))
    return out


def form(world: World, squad: Squad, x: float, y: float, heading: float) -> None:
    """A new team: the men in the places they march in, the weapon on their shoulders."""
    gun = table(world, squad)
    squad.team = {"up": 0.0, "to": 0, "x": x, "y": y, "heading": heading, "rounds": int(gun.get("carries", 0)), "hot": 0.0}
    for man, place in zip(squad.men, gun["march"]):
        man.x, man.y = _placed(squad.team, place)


def _placed(team: dict, place) -> tuple[float, float]:
    s, c = sin_cos(team["heading"])
    return team["x"] + place[0] * c - place[1] * s, team["y"] + place[0] * s + place[1] * c


def places(world: World, squad: Squad) -> list[tuple[float, float]]:
    """Where the men belong, in the order of ``squad.men``. At the weapon the gunner's place is filled first,
    then the loader's; on the march everybody has his own."""
    gun, team, seat = table(world, squad), squad.team, squad.mind.get("seat")
    if team["up"] == 0 and team["to"] == 0:
        return [_placed(team, place) for place in gun["march"]]
    posts = [_placed(team, place) for place in gun["posts"]]
    if seat is not None:
        part = works.lie(world).works[seat["work"]][seat["n"]]
        if part.kind != "wall":
            own = BUNKER[1] if part.kind == "bunker" else TRENCH["he" in gun][1]
            posts = [part.at(seat["side"] * u, seat["side"] * v) for u, v in own]
    up, out = 0, []
    for man in squad.men:
        out.append(posts[min(up, 2)])
        up += man.state != "down"
    return out


# -- the weapon ---------------------------------------------------------------------

def think(world: World) -> list[dict]:
    """Every team at its weapon for a tenth of a second."""
    events: list[dict] = []
    for squad in world.squads.values():
        if squad.team is None:
            continue
        events += squad.mind.pop("said", ())
        if squad.status == FIGHTING:
            _take_over(world, squad, events)
            _change(world, squad, events)
            _bring_round(world, squad)
    return events


def _take_over(world: World, squad: Squad, events: list) -> None:
    """Who is next to the gunner's place takes the weapon when he is down."""
    rule, up = world.catalog["squads"]["team"], squad.up()
    if gunner(world, squad) is not None or not up:
        return
    man, kind = up[0], kind_of(world, squad)
    waited = man.mind["takes"] = man.mind.get("takes", 0.0) + THINK_S
    if waited < rule["takes_s"] - 1e-9 or squad.pinned:
        return
    man.mind.pop("takes")
    fallen = next(other for other in squad.men if other.gun == kind)
    fallen.gun, man.gun = man.gun, fallen.gun
    events.append({"type": "takes", "t": round(world.t, 3), "unit": squad.id, "man": squad.men.index(man) + 1,
                   "from": squad.men.index(fallen) + 1, "gun": kind, "pos": foot._rounded(world, man.x, man.y)})


def _standing(squad: Squad) -> bool:
    """Whether the team is where it means to put up, looking that way; one that is up can still be brought round."""
    team, post = squad.team, squad.mind["post"]
    return length2(post["x"] - team["x"], post["y"] - team["y"]) < 0.1 \
        and (team["up"] > 0 or abs(wrap(post["heading"] - team["heading"])) < 0.05)


def _wants_up(squad: Squad) -> bool:
    mind, order = squad.mind, squad.order
    if "go" in mind or "away" in mind or "post" not in mind or order.get("fire") == "hold" \
            or order["action"] in ("cover", "retreat") or not mind["post"].get("fits", True):
        return False
    return _standing(squad)


def _change(world: World, squad: Squad, events: list) -> None:
    """Put up or pack."""
    team, mind, gun, rule = squad.team, squad.mind, table(world, squad), world.catalog["squads"]["crewed"]
    if "begun" not in mind:
        to = int(_wants_up(squad))
        if to != team["to"]:
            team["to"] = to
            for note in ("shift", "turn", "lay", "laid", "near"):
                mind.pop(note, None)
            if to and team["up"] == 0:
                mind.pop("seat", None)
                if "seat" in mind["post"]:
                    mind["seat"] = dict(mind["post"]["seat"])
        if team["up"] != to:
            mind["begun"] = True
    if team["up"] == team["to"]:
        mind.pop("begun", None)
        return
    needs = gun["up_s" if team["to"] else "down_s"] * rule["slower"][len(squad.up()) - 1] * (rule["pinned"] if squad.pinned else 1.0)
    step = THINK_S / needs
    team["up"] = min(1.0, team["up"] + step) if team["to"] else max(0.0, team["up"] - step)
    if team["to"] and team["up"] > 1 - 1e-9:
        team["up"] = 1.0
    elif not team["to"] and team["up"] < 1e-9:
        team["up"] = 0.0
        mind.pop("seat", None)
    if team["up"] == team["to"]:
        mind.pop("begun")
        tell(world, squad, "up" if team["to"] else "packed")
        events += mind.pop("said")


def _bring_round(world: World, squad: Squad) -> None:
    """Shift a weapon that is up to a new heading, and lay it within its arc."""
    team, mind, gun, rule = squad.team, squad.mind, table(world, squad), world.catalog["squads"]["crewed"]
    lies, rate = mind.get("lies", 0.0), THINK_S * rule["lays"]
    mind["lies"] = lies + min(rate, max(-rate, mind.get("laid", 0.0) - lies))
    if team["up"] < 1 or squad.pinned:
        return
    turn = mind.get("turn") if "shift" not in mind else None
    if turn is not None:
        mind.pop("turn")
        if abs(wrap(turn - team["heading"])) > 0.02:
            mind["shift"] = {"from": team["heading"], "to": turn, "s": 0.0}
            mind["laid"] = 0.0
    shift = mind.get("shift")
    if shift is None:
        return
    shift["s"] += THINK_S / rule["slower"][len(squad.up()) - 1]
    share = min(1.0, shift["s"] / gun["shift_s"])
    team["heading"] = wrap(shift["from"] + wrap(shift["to"] - shift["from"]) * share)
    if share >= 1 - 1e-9:
        mind.pop("shift")
        if "post" in mind:
            mind["post"]["heading"] = team["heading"]


# -- its leader ----------------------------------------------------------------------

class TeamLeader(foot._Leader):
    """A team for one tenth of a second: three men who walk as one, and what its orders mean for it (17.5)."""

    def __init__(self, world: World, squad: Squad, rng, events: list):
        super().__init__(world, squad, rng, events)
        self.team, self.weapon, self.crews = squad.team, table(world, squad), self.rule["crewed"]
        self.tube = "he" in self.weapon
        self.works = ("trench", "wall") if self.tube else ("trench", "bunker")

    def work(self, beat: int, k: int) -> None:
        squad, around = self.squad, self.world.physics.setdefault("around", {})
        if beat % 5 == 0 or squad.id not in around:
            around[squad.id] = self.look_round()
        self.solid, self.moving, self.others = around[squad.id]
        self.calm()
        if not squad.pinned:
            if (beat + k) % 5 == 0:
                self.decide()
            if self.team["up"] == 0 and self.team["to"] == 0:
                self.carry()
        for man, spot in zip(squad.men, places(self.world, squad)):
            if man.state != "down":
                self.keep_place(man, spot)
                man.x += man.vx * THINK_S
                man.y += man.vy * THINK_S
        if self.moving:
            self.run_over()

    def duck(self) -> None:
        """Pinned, they stay with their weapon and lie down."""

    def crawl_off(self) -> None:
        """Nor do they leave it if the fire goes on."""

    def decide(self) -> None:
        if self.tube or not self.meets():
            super().decide()

    def meets(self) -> bool:
        """A machine gun that comes upon enemies on its way puts up there and then, and goes on when it has seen none for a while."""
        mind, go, note, far = self.mind, self.mind.get("go"), self.mind.get("meets"), self.crews["meets"]
        if note is None and (go is None or go["why"] in ("away", "hide") or self.team["up"] > 0 or self.team["to"]
                             or self.squad.order["action"] not in ("move", "attack") or self.squad.order.get("fire") == "hold"):
            return False
        if self.falls_back():
            mind.pop("meets", None)
            return True
        near = any(foot.sees(self.world, self.squad, uid) and foot.soft(self.world, uid) and away < far * (1.0 if note is None else 1.5)
                   and self.serves(uid) for _, away, uid in self.foes())
        if note is None:
            if not near or self.t - mind.get("met", NEVER) < self.crews["line_s"]:
                return False
            mind.pop("go")
            mind.pop("hunt", None)
            mind["meets"] = self.t
            self.post(self.team["x"], self.team["y"])
            return True
        if near or self.t - self.squad.fired_at < 2:
            mind["meets"] = self.t
        elif self.t - note > self.crews["line_s"]:
            mind.pop("meets")
            mind.pop("post", None)
            mind["met"] = self.t
            return False
        self.keep_watch()
        return True

    # -- walking

    def speed(self, x: float, y: float) -> float:
        rule = self.rule["move"]
        slow = self.arena.in_wood(x, y) or not self.weapon["runs"]
        much = rule["walk"] if self.squad.order.get("speed") == "careful" else rule["jog" if slow else "run"]
        return much * self.weapon["pace"] * (rule["hurt"] if any(man.state == "hurt" for man in self.squad.up()) else 1.0)

    def carry(self) -> None:
        """The team walks on, along its route or up to the place where it puts up."""
        go, post, team = self.mind.get("go"), self.mind.get("post"), self.team
        x, y = team["x"], team["y"]
        flee = self.dodge(x, y) if self.moving else None
        if flee is not None:
            self.walk(*flee, True)
        elif go is not None:
            go["s"] = max(go["s"], _project(go, x, y, go["s"]))
            last = go["route"][-1]
            if length2(last[0] - x, last[1] - y) < 2.0:
                self.arrive(go)
                return
            self.walk(*(last if go["along"][-1] - go["s"] < 5 else _along(go, go["s"] + 5)[:2]))
        elif post is not None:
            if length2(post["x"] - x, post["y"] - y) > 0.08:
                self.walk(post["x"], post["y"])
            else:
                team["x"], team["y"] = post["x"], post["y"]
                self.face(post["heading"])

    def walk(self, ax: float, ay: float, flees: bool = False) -> None:
        """One step of the whole team, round what is in its way: as a man crawls, who minds nobody beside him."""
        team = self.team
        one = Man(team["x"], team["y"], "rifle")
        self.run(one, ax, ay, self.speed(one.x, one.y), crawls=True, flees=flees)
        team["x"] += one.vx * THINK_S
        team["y"] += one.vy * THINK_S
        if length2(one.vx, one.vy) > 0.5:
            self.face(atan2(one.vy, one.vx))

    def face(self, heading: float) -> None:
        most, way = self.crews["turn"] * THINK_S, wrap(heading - self.team["heading"])
        self.team["heading"] = wrap(self.team["heading"] + min(most, max(-most, way)))

    def keep_place(self, man: Man, spot) -> None:
        """He keeps to his place in the team, or as near as he can."""
        rule, team, pinned = self.rule["move"], self.team, self.squad.pinned
        packed = team["up"] == 0 and team["to"] == 0
        part = works.inside(self.world, man.x, man.y) if self.world.works else None
        flee = self.dodge(man.x, man.y) if self.moving and part is None and not packed else None
        if flee is not None:
            self.run(man, *flee, rule["run"] * (rule["hurt"] if man.state == "hurt" else 1.0), flees=True)
            return
        x, y = spot
        for box in self.solid if "seat" not in self.mind else ():
            if _inside(box, 0.4, x, y):
                x, y = _out(box, 0.45, x, y)
        dx, dy = x - man.x, y - man.y
        far = length2(dx, dy)
        if far > 0.04:
            most = 1.4 * self.speed(man.x, man.y) + 0.8 if packed else rule["crawl"] if pinned else rule["walk"]
            v = min(most, far / THINK_S)
            man.vx, man.vy = dx / far * v, dy / far * v
            man.pose = "lie" if pinned else "run" if v > 0.4 else "kneel"
        elif part is not None and not packed:
            self.rest(man, "kneel" if pinned or (self.tube and part.kind == "trench") else "stand")
        elif pinned:
            self.rest(man, "lie")
        else:
            role = next(i for i, other in enumerate(self.squad.up()) if other is man)
            self.rest(man, "kneel" if packed else self.weapon["poses"][role])

    def keep_going(self, go: dict) -> None:
        """Twice a second on the way: whether it gets on, and whether the way is still a good one."""
        rule = self.rule["move"]
        if self.team["up"] > 0 or self.team["to"]:          # it is packing
            go["mark"] = [go["s"], self.t]
        elif go["s"] > go["mark"][0] + 2:
            go["mark"] = [go["s"], self.t]
        elif self.t - go["mark"][1] > rule["stuck_s"]:
            go["tries"] += 1
            if go["tries"] > rule["tries"]:
                self.tell("stuck")
                self.mind.pop("go")
                self.mind.update(done=True, stuck=True)
                self.post(self.team["x"], self.team["y"])
            else:
                self.march_on(go)
            return
        if self.t - go["t"] > rule["again_s"] and go["along"][-1] - go["s"] > 60 \
                and any(uid not in go["foes"] for _, _, uid in self.foes()):
            self.march_on(go)

    def march(self, goal, why: str) -> None:
        mind = self.mind
        for note in ("post", "done"):
            mind.pop(note, None)
        here = [self.team["x"], self.team["y"]]
        points = [here] + [[float(p[0]), float(p[1])]
                           for p in route.find_on_foot(self.world, tuple(here), goal, self.watchers())]
        along = [0.0]
        for a, b in zip(points, points[1:]):
            along.append(along[-1] + length2(b[0] - a[0], b[1] - a[1]))
        mind["go"] = {"goal": points[-1][:], "why": why, "route": points, "along": along, "s": 0.0, "v": 0.0, "bounds": False,
                      "t": self.t, "tries": mind.get("go", {}).get("tries", 0), "mark": [0.0, self.t],
                      "foes": sorted(uid for _, _, uid in self.foes())}

    # -- places

    def fits(self, x: float, y: float) -> bool:
        """Whether the weapon can stand and fire here, outside of any field work."""
        if not self.inside(x, y, foot.EDGE + 3) or (self.tube and self.arena.in_wood(x, y)):
            return False
        for part in works.beside(self.world, x, y) if self.world.works else ():
            stands = part.kind in ("trench", "wire") or works.left(self.world, part) > 0
            if stands and part.away(x, y) < (self.crews["clear"] if part.kind == "wall" and not self.tube else 1.2):
                return False                                # a machine gun does not see over sandbags
        pad = self.crews["house"] if self.tube else 1.2
        return not any(_inside(box, pad, x, y) for box in _solid(self.world, x, y, 20.0))

    def taken(self, x: float, y: float) -> bool:
        """Whether another team of its side stands there or is on its way there."""
        for squad in self.world.squads_of(self.squad.side):
            if squad.team is not None and squad is not self.squad:
                at = squad.mind.get("go") or {}
                px, py = at["goal"] if at else (squad.team["x"], squad.team["y"])
                if length2(px - x, py - y) < self.crews["apart"]:
                    return True
        return False

    def suits(self, x: float, y: float) -> bool:
        """Whether to go there to put the weapon up."""
        return self.fits(x, y) and not self.taken(x, y)

    def rings(self, x: float, y: float, reach: float, step: float):
        """Places about a point, the nearest first."""
        yield x, y
        for ring in range(1, int(reach / step) + 1):
            for k in range(6 * ring):
                s, c = sin_cos(k * TAU / (6 * ring))
                yield x + step * ring * c, y + step * ring * s

    def haven(self, x: float, y: float, far: float | None = None) -> tuple[float, float]:
        """Where to put up near a place: a mortar out of sight, a machine gun where it sees most of the ground."""
        own = self.shelter(x, y, self.threat())
        if own is not None:
            return own
        if self.stands_near(x, y):
            return self.team["x"], self.team["y"]
        return self.tucked(x, y) if self.tube else self.overlook(x, y, self.rule["post"]["near"])

    def stands_near(self, x: float, y: float) -> bool:
        """Whether the weapon is up so near to a place, and in no field work, that nobody would pack to get there."""
        team = self.team
        return team["up"] > 0 and "hunt" not in self.mind and length2(x - team["x"], y - team["y"]) < NEAR and self.fits(team["x"], team["y"])

    def tucked(self, x: float, y: float) -> tuple[float, float]:
        """The nearest place where a mortar can stand that no known enemy sees; else the nearest where it can stand."""
        eyes, first = self.eyes()[:3], None
        for px, py in self.rings(x, y, OUT, 12.0):
            if first is not None and length2(px - x, py - y) > self.crews["stay"]:
                break
            if self.suits(px, py):
                if self.hidden(px, py, eyes):
                    return px, py
                first = first or (px, py)
        return first or (x, y)

    def overlook(self, x: float, y: float, far: float) -> tuple[float, float]:
        """The place near (x, y) from which a gun sees most of the ground towards the threat, best with some cover."""
        threat, best = self.threat(), None
        bearing, marks = atan2(threat[1] - y, threat[0] - x), []
        for turn in (0.0, -0.3, 0.3):
            s, c = sin_cos(bearing + turn)
            for out in (70.0, 130.0, 200.0, 280.0):
                a, b = x + out * c, y + out * s
                if self.inside(a, b, foot.EDGE) and not self.arena.in_wood(a, b):
                    marks.append([a, b, self.arena.height(a, b) + 0.9])
        for px, py in self.rings(x, y, far, 10.0):
            if not self.suits(px, py):
                continue
            worth = self.overlooks(px, py, marks) / max(1, len(marks)) + 0.4 * foot.cover(self.world, px, py, threat) \
                - 0.3 * length2(px - x, py - y) / max(far, 1.0)
            if best is None or worth > best[0] + 1e-9:
                best = (worth, px, py)
        return (x, y) if best is None else best[1:]

    def post(self, x: float, y: float, hide: bool = False) -> None:
        """Put up at (x, y), or in the field work there, facing the threat."""
        threat = self.threat()
        if self.world.works and self.dig_in(x, y, threat):
            return
        team = self.team
        if self.stands_near(x, y):
            x, y = team["x"], team["y"]                     # a new order to the same place is no reason to pack
        spot = next(((px, py) for px, py in self.rings(x, y, OUT, 3.0) if self.suits(px, py)), None)
        x, y = spot or (x, y)
        self.mind["post"] = {"x": x, "y": y, "to": threat, "hide": hide, "t": self.t, "fits": spot is not None,
                             "heading": atan2(threat[1] - y, threat[0] - x)}
        self.face_post()

    def face_post(self) -> None:
        """A weapon that is up where it is to be needs only to be brought round."""
        post = self.mind["post"]
        if self.team["up"] > 0 and _standing(self.squad):
            turn_to(self.world, self.squad, post["heading"])

    def dig_in(self, x: float, y: float, threat) -> bool:
        world = self.world
        work = works.shelter(world, self.squad, x, y, world.catalog["works"]["use"]["beside"], threat, self.works)
        if work is None:
            return False
        parts = [part for part in works.lie(world).works[work["id"]] if part.kind == "trench" or works.left(world, part) > 0]
        part = min(parts, key=lambda p: (length2(p.x - work["x"], p.y - work["y"]), p.n))
        side = 1 if part.kind == "bunker" or part.local(threat[0], threat[1])[0] >= 0 else -1
        out = BUNKER[0] if part.kind == "bunker" else -(part.deep + 1.3) if part.kind == "wall" else TRENCH[self.tube][0]
        px, py = part.at(side * out, 0.0)
        if "hunt" in self.mind and not self.tube and not clear_line(
                world, [px, py, self.arena.height(px, py) + (1.3 if part.kind == "bunker" else 0.5)], threat):
            return False
        seat = {"work": work["id"], "n": part.n, "side": side}
        self.mind["post"] = {"x": px, "y": py, "to": threat, "hide": False, "t": self.t, "work": work["id"], "men": 0, "seat": seat,
                             "heading": _bound(world, self.squad, seat, atan2(threat[1] - py, threat[0] - px))}
        self.face_post()
        return True

    def keep_watch(self) -> None:
        """Stay, and turn to a threat that has gone somewhere else."""
        note, rule, up = self.mind.get("post"), self.rule["post"], self.team["up"]
        if note is None:
            self.post(self.team["x"], self.team["y"])
            return
        if self.t - note["t"] < rule["every_s"] or "aim" in self.mind or "lay" in self.mind or 0 < up < 1:
            return
        note["t"] = self.t
        x, y, _ = self.threat()
        bearing = atan2(y - note["y"], x - note["x"])
        if abs(wrap(bearing - self.team["heading"])) > rule["turn"] and may_point(self.world, self.squad, bearing):
            turn_to(self.world, self.squad, bearing)
            if up == 0:
                note["heading"] = self.mind.pop("turn")

    # -- what orders mean

    def misfit(self) -> bool:
        """Whether it was sent to a work that is of no use to it: a mortar into a bunker, a machine gun behind sandbags."""
        wid = works.wanted(self.world, self.squad) if self.world.works else None
        return wid is not None and works.lie(self.world).works[wid][0].kind not in self.works

    def may_go_in(self) -> bool:
        return not self.misfit() and super().may_go_in()

    def goal(self) -> tuple[float, float] | None:
        order = self.squad.order
        if self.tube and order["action"] == "attack" and "to" in order:
            return self.throwing_spot(*order["to"])
        if self.misfit():
            return self.haven(*order["to"])
        if order["action"] == "move" and (self.world.arena.works == [] or works.wanted(self.world, self.squad) is None) and self.stands_near(*order["to"]):
            return None                                     # it is there already
        return super().goal()

    def reach(self) -> tuple[float, float]:
        """From how near to how far a mortar throws its bombs on the flat."""
        return throws(self.world.catalog, self.weapon)

    def throwing_spot(self, tx: float, ty: float) -> tuple[float, float] | None:
        """Where a mortar goes to reach a place: near by, unseen, and not at the end of its reach. None if it is there."""
        from .mortars import lay                            # which builds on this module
        near, far = self.reach()
        target = [tx, ty, self.arena.height(tx, ty)]
        near, far, eyes, found = 1.15 * near, 0.9 * far, self.eyes()[:3], []
        x, y = self.team["x"], self.team["y"]
        for ring in range(5):
            out = near + ring * (far - near) / 4
            for k in range(24):
                s, c = sin_cos(k * TAU / 24)
                found.append((length2(tx + out * c - x, ty + out * s - y), tx + out * c, ty + out * s))
        if near <= length2(tx - x, ty - y) <= far:
            found.append((0.0, x, y))
        found.sort()
        best = None
        for cost, px, py in found:
            if best is not None and cost >= best[0]:
                break
            if self.fits(px, py) and (cost == 0 or not self.taken(px, py)) \
                    and lay(self.world, self.weapon, [px, py, self.arena.height(px, py) + 1.0], target) is not None:
                cost += 0.0 if self.hidden(px, py, eyes) else self.crews["seen"]
                if best is None or cost < best[0]:
                    best = (cost, px, py)
        return None if best is None or best[1:] == (x, y) else best[1:]

    def quarry(self) -> str | None:
        """Whom it goes after; a mortar only on an order, and nobody whom its bombs cannot hurt where he is."""
        if not self.tube:
            return super().quarry()
        from .mortars import safe
        uid = super().quarry() if "target" in self.squad.order else None
        return None if uid is None or safe(self.world, self.weapon, uid, self.known[uid]) else uid

    def stands_off(self, rule: dict) -> dict:
        return {**rule, "near": self.crews["near"], "far": 0.9 * self.weapon["good"]}

    def serves(self, uid: str) -> bool:
        """Whether it can fire at an enemy from where it stands."""
        x, y, target = self.team["x"], self.team["y"], self.aim_at(uid)
        far = length2(target[0] - x, target[1] - y)
        if self.tube:
            from .mortars import lay
            seat, (near, most) = _seat(self.squad), self.reach()
            return 1.05 * near <= far <= 0.97 * most and (seat is not None or self.fits(x, y)) \
                and lay(self.world, self.weapon, [x, y, self.arena.height(x, y) + 1.0], [target[0], target[1], self.arena.height(*target[:2])]) is not None
        if far > self.weapon["reach" if self.team["up"] > 0 else "good"] \
                or not may_point(self.world, self.squad, atan2(target[1] - y, target[0] - x)):
            return False
        man, marks = gunner(self.world, self.squad), [target]
        at = foot.eyes_of(self.world, man) if self.team["up"] >= 1 and man is not None else [x, y, self.arena.height(x, y) + 0.9]
        if self.known[uid]["seen"] and uid in self.world.squads:
            marks = foot.points(self.world, self.world.squads[uid])         # as smallarms aims
        return any(clear_line(self.world, at, mark, (uid,)) for mark in marks)

    def hunt(self, uid: str) -> None:
        """Go to where the weapon reaches the enemy it is after, and stay as long as it does."""
        mind, (x, y) = self.mind, self.known[uid]["pos"][:2]
        note = mind.get("hunt")
        if note is None or note["at"] != uid:
            note = mind["hunt"] = {"at": uid, "x": x, "y": y, "bad": [], "t": self.t, "line": self.t}
            self.close_in(uid, note)
        elif "go" in mind:
            if length2(x - note["x"], y - note["y"]) > 40 and self.t - note["t"] > 10:
                note.update(x=x, y=y, bad=[], t=self.t, line=self.t)
                self.close_in(uid, note)
        elif self.serves(uid) and (self.tube or self.team["up"] < 1 or self.squad.order.get("fire", "free") != "free"
                                   or self.t - note["line"] <= self.crews["line_s"]):
            if self.tube or self.team["up"] < 1 or self.t - self.squad.fired_at < 2:
                note["line"] = self.t                       # what counts is that it does fire
            if "post" not in mind:
                self.post(self.team["x"], self.team["y"])
        elif self.t - note["line"] > self.crews["line_s"] and len(note["bad"]) < self.rule["attack"]["tries"]:
            note.update(bad=note["bad"] + [[self.team["x"], self.team["y"]]], x=x, y=y, t=self.t, line=self.t)
            self.close_in(uid, note)
        else:
            self.keep_watch()

    def close_in(self, uid: str, note: dict) -> None:
        here = (self.team["x"], self.team["y"])
        if self.serves(uid) and not note["bad"]:
            spot = here
        elif self.tube:
            spot = self.throwing_spot(*self.known[uid]["pos"][:2]) or here
        else:
            spot = self.firing_spot(uid, note["bad"])
        if length2(spot[0] - here[0], spot[1] - here[1]) < 6:
            self.mind.pop("go", None)
            if "post" not in self.mind:
                self.post(*here)
        else:
            self.march(spot, "hunt")

    def falls_back(self) -> bool:
        """Besides what drives a squad back: a mortar goes off from enemies that are nearer than it can fire."""
        if super().falls_back():
            return True
        mind = self.mind
        if "near" not in mind or "away" in mind or self.squad.order["action"] == "hold" \
                or self.t - mind.get("fled", NEVER) < self.rule["away"]["again_s"]:
            return False
        x, y, eyes, rest = self.team["x"], self.team["y"], self.eyes(), "done" in mind
        dx, dy = x - eyes[0][0], y - eyes[0][1]
        far, most, out = max(length2(dx, dy), 0.1), self.arena.size - 20, self.reach()[0]
        mind.pop("hunt", None)
        self.tell("falls_back")
        self.march(self.tucked(min(max(x + dx / far * out, 20.0), most), min(max(y + dy / far * out, 20.0), most)), "away")
        mind.update(away=self.t, fled=self.t, rest=rest)
        return True
