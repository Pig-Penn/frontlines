"""What the crews of boats do (docs/battle-sea-contracts.md, section 15.8). Their gunners are those of every
machine (``crew._Crew``); the ``Skipper`` steers, and sends torpedoes off.

Notes in ``Machine.mind`` besides those of gunners:

- ``nav``: the way it goes: ``goal``, ``route``, ``t`` when it was planned, ``done`` once it is there, ``stuck`` if it
  has given up, ``tries``;
- ``mark``: where and when it last made headway;
- ``berth``: where it lies to fire at a place: ``of`` (that place), ``at``, ``t``; ``beat``: to which end it steams there;
- ``torpedo``: ``next``: from when it may fire the next one; ``off``: until when it makes off after one;
- ``floods``: it is on its way home because it is half full of water.
"""

from __future__ import annotations

from math import sqrt

from . import water
from .crew import NEVER, _Crew, _draw
from .damage import can_move
from .maths import HALF_PI, PI, atan2, dot, length2, sin_cos, wrap
from .model import FIGHTING, Machine, World
from .sea import launch, release
from .sight import clear_line

ROOM = 0.4                  # metres of water it wants under its keel on its way,
MORE = 0.9                  # and where it lies


def berth(world: World, m: Machine, to: list) -> list[float]:
    """The water nearest to a place in which this boat can lie; of the islet that on the side it comes from."""
    spec = world.spec(m)
    return [*water.afloat(world.arena, to[0], to[1], 0.5 * spec.hull["length"], spec.hull["boat"]["draught"] + MORE, m.pos)]


def m_even(m: Machine) -> bool:
    return m.id[-1] in "02468"


class _Gunners(_Crew):
    """Gunners on a boat. They need not wait until it lies still, but shoot worse while it goes."""

    def __init__(self, world, m, around, rng, events, spots=()):
        super().__init__(world, m, around, rng, events, spots)
        self.going = self.speed
        self.easy = world.spec(world.machines[m.id]).hull["boat"]["steady"]
        if self.speed < self.easy:
            self.speed = 0.0

    def steady(self) -> bool:
        return self.speed == 0 and dot(self.m.spin, self.m.spin) < 0.02

    def spread(self) -> float:
        return super().spread() * (1 + 0.6 * min(1.0, self.going / self.easy))


class _Aft(_Gunners):
    """The gunners of the second gun."""

    def move(self) -> None:
        return


class Skipper(_Gunners):

    def __init__(self, world, m, around, rng, events, spots=()):
        super().__init__(world, m, around, rng, events, spots)
        self.boat = world.boats[m.id]
        self.hull = self.spec.hull["boat"]
        self.helm = world.catalog["sea"]["helm"]
        self.top = self.spec.hull["top_speed"]
        self.yaw = self.boat.yaw
        self.near = [entry for entry in around if entry[0] in world.boats and entry[0] != m.id]

    def work(self, fresh: bool) -> None:
        super().work(fresh)
        aft = self.boat.aft
        if aft is not None:
            told = len(self.events)
            _Aft(self.world, aft, self.around, self.rng, self.events, self.rockets).work(fresh)
            for event in self.events[told:]:
                event["aft"] = True
            if aft.fired_at > self.m.fired_at:              # a boat that fires shows, whichever gun it is
                self.m.fired_at = aft.fired_at

    # -- where to

    def move(self) -> None:
        m = self.m
        if self.boat.ramp > 0:                              # first those aboard get off, whatever else there is
            self.land()
            return
        if m.order["action"] != "land":                     # a landing broken off begins anew, from off the beach
            m.mind.pop("landing", None)
        if self.pace("driver") == 0 or not can_move(m):
            m.drive = m.steer = 0.0
            m.brake = 1.0
            return
        way = self.dodge()
        if way is not None:
            if m.mind.get("nav", {}).get("done"):           # back to its place afterwards
                m.mind.pop("nav")
            self.head(way, 1.0)
            return
        if self.boat.water > 0.5 * self.hull["floods"] and "floods" not in m.mind:
            m.mind["floods"] = self.home()
            m.mind.pop("nav", None)
            self.tell("falls_back")
        if "floods" in m.mind:
            if self.boat.water < 0.1 * self.hull["floods"]:
                m.mind.pop("floods")
                m.mind.pop("nav", None)
            else:
                self.follow(m.mind["floods"], 1.0)
                return
        if self.boat.torpedoes > 0 or "torpedo" in m.mind:
            if self.torpedoes():
                return
        if self.t < m.mind.get("astern", NEVER):            # off the beach again
            m.drive, m.brake, m.steer = -1.0, 0.0, 0.0
            return
        if m.order["action"] == "land":
            if self.boat.cargo is not None and self.boat.cargo.status == FIGHTING:
                self.land()
            else:
                self.follow(self.home(), 1.0)
            return
        order = m.order
        most = 0.3 if order.get("speed") == "careful" else 1.0
        if order["action"] == "attack":
            self.engage(most)
        elif order["action"] == "hold":
            self.rest()
        else:
            self.follow(order["to"] if "to" in order else self.home(), most)

    # -- landing (15.11)

    def beach(self, to: list) -> dict:
        """Where it puts its bow for a place on land: straight out from there, clear of the boats that lie there and of
        where others of its side are about to land."""
        arena, rule = self.world.arena, self.world.catalog["sea"]["landing"]
        out = -1.0 if arena.sea["side"] == "south" else 1.0
        x, half = min(max(to[0], 40.0), arena.size - 40.0), 0.5 * self.spec.hull["length"]
        taken = [bx for _, bx, _, vx, vy, _ in self.near if vx * vx + vy * vy < 9]
        taken += [o.mind["landing"]["at"][0] for o in self.friends() if "landing" in o.mind]
        way = 16.0 if m_even(self.m) else -16.0
        x = next((x + k * way for k in (0, 1, -1, 2, -2, 3, -3) if 24 <= x + k * way <= arena.size - 24
                  and all(abs(x + k * way - bx) >= 14 for bx in taken)), x)
        y = 0.5 * arena.size                                # from inland, so that it is the beach and not the islet
        while water.depth(arena, x, y) < self.hull["bow"] and 30 < y < arena.size - 30:
            y += out
        return {"at": [x, y + out * half], "off": [x, y + out * (half + rule["off"])], "way": -out * HALF_PI, "t": self.t}

    def land(self) -> None:
        """Along the shore to off the beach, straight onto it, the ramp down, those aboard out, the ramp up, and away."""
        m, boat, rule = self.m, self.boat, self.world.catalog["sea"]["landing"]
        if boat.ramp > 0:
            m.drive = m.steer = 0.0
            m.brake, step = 1.0, 0.1 / rule["ramp_s"]
            if boat.cargo is None:                          # up again
                boat.ramp = max(0.0, boat.ramp - step)
                if boat.ramp == 0:
                    m.mind["astern"] = self.t + rule["astern_s"]
                    if m.order["action"] == "land":         # (it may have a new order already)
                        m.order = {"action": "retreat", "fire": "free", "speed": "full"}
                    for note in ("landing", "nav", "mark"):
                        m.mind.pop(note, None)
            elif boat.ramp < 1:
                boat.ramp = min(1.0, boat.ramp + step)
            else:
                boat.out += 0.1 * rule["walks"]
                if boat.out >= rule["ashore"]:
                    self.events.append(release(self.world, m, boat))
            return
        note = m.mind.get("landing")
        moved = 0.0 if note is None else length2(note["of"][0] - m.order["to"][0], note["of"][1] - m.order["to"][1])
        if note is None or moved > (40 if note["in"] else 5):   # on the last stretch it does not turn back for a few metres
            spot = {**self.beach(m.order["to"]), "of": list(m.order["to"]), "in": False}
            if note is not None and length2(spot["at"][0] - note["at"][0], spot["at"][1] - note["at"][1]) < 5:
                note["of"] = spot["of"]                     # the same beach in other words: it goes on
            else:
                note = m.mind["landing"] = spot
                m.mind.pop("nav", None)
        if not note["in"]:
            if length2(note["off"][0] - m.pos[0], note["off"][1] - m.pos[1]) < 14:
                note.update({"in": True, "t": self.t})
            else:
                self.follow(note["off"], 1.0, True)
                return
        s, c = sin_cos(self.yaw)
        reach = 0.42 * self.spec.hull["length"]
        if boat.aground and self.going < 1.5 and water.depth(self.world.arena, m.pos[0] + reach * c, m.pos[1] + reach * s) < rule["beach"]:
            boat.ramp, boat.out = 0.01, 0.0
            return
        if self.t - note["t"] > rule["again_s"]:            # that was nothing: once more
            m.mind.pop("landing")
            m.mind["astern"] = self.t + rule["astern_s"]
            return
        at = [note["at"][0], note["at"][1]]
        self.head(atan2(at[1] - m.pos[1], at[0] - m.pos[0]) if length2(at[0] - m.pos[0], at[1] - m.pos[1]) > 12 else note["way"], 0.5)

    def home(self) -> list[float]:
        """The water of its own zone, straight back."""
        low, high = self.world.arena.zones[self.m.side]
        sea = self.world.arena.sea["side"]
        return berth(self.world, self.m, [min(max(self.m.pos[0], low + 60), high - 60), min(self.m.pos[1], 110.0) if sea == "south"
                                          else max(self.m.pos[1], self.world.arena.size - 110.0)])

    def engage(self, most: float) -> None:
        """To where it can fire at whom or what it was sent against, and there up and down while it is under fire."""
        m, order, rule = self.m, self.m.order, self.helm
        entry = self.known.get(order.get("target"))
        if entry is not None and entry["status"] == FIGHTING:
            spot = [entry["pos"][0], entry["pos"][1]]
        else:
            spot = order.get("to") or [entry["pos"][0], entry["pos"][1]]
        note = m.mind.get("berth")
        if note is None or length2(spot[0] - note["of"][0], spot[1] - note["of"][1]) > rule["station"]:
            if note is None or self.t - note["t"] > 4:
                old, note = note, {"of": spot, "at": self.station(spot), "t": self.t}
                m.mind["berth"] = note
                if old is None or length2(old["at"][0] - note["at"][0], old["at"][1] - note["at"][1]) > rule["station"]:
                    m.mind.pop("nav", None)
                    m.mind.pop("beat", None)
        at = note["at"]
        if "beat" not in m.mind and not m.mind.get("nav", {}).get("done"):
            self.follow(at, most)
            return
        if self.t - max(m.hit_at, m.mind.get("under", NEVER)) > rule["hit_s"]:
            if "beat" in m.mind:
                m.mind.pop("beat")
                m.mind.pop("nav", None)
                self.follow(at, most)
            else:
                self.rest(note["of"])
            return
        end = m.mind.setdefault("beat", 1 if m.id[-1] in "13579" else -1)
        goal = berth(self.world, m, [at[0] + end * rule["beat"], at[1]])
        if length2(goal[0] - m.pos[0], goal[1] - m.pos[1]) < rule["station"]:
            m.mind["beat"] = -end
            goal = berth(self.world, m, [at[0] - end * rule["beat"], at[1]])
        pace = 0.9 * self.easy / self.top
        self.follow(goal, pace * pace, True)

    def station(self, spot: list) -> list[float]:
        """The water nearest to this boat from which there is a free line to a place at a good range, else
        the water nearest to that place."""
        world, m, rule = self.world, self.m, self.helm
        arena, need = world.arena, self.hull["draught"] + MORE
        target = [spot[0], spot[1], water.surface(arena, *spot) + 1.5]
        ground, found = water.lane(world, need), []
        others = [(x, y) for _, x, y, *_ in self.near]
        others += [o.mind["berth"]["at"] for o in self.friends() if o.order["action"] == "attack" and "berth" in o.mind]
        for j in range(2, ground.n - 2, 2):
            for i in range(2, ground.n - 2, 2):
                x, y = ground.at(j * ground.n + i)
                far = length2(x - spot[0], y - spot[1])
                if rule["near"] <= far <= rule["far"] and arena.height(x, y) <= ground.most \
                        and all(length2(x - b[0], y - b[1]) > 30 for b in others) and water.floats(arena, x, y, 12.0, need):
                    found.append((length2(x - m.pos[0], y - m.pos[1]) + 0.3 * far, x, y))
        found.sort()
        for _, x, y in found[:60]:
            if clear_line(world, [x, y, arena.sea["level"] + 2.0], target):
                return [x, y]
        return berth(world, m, spot)

    def middle(self) -> list[float]:
        """The middle of the sea, for want of anybody known."""
        size = self.world.arena.size
        return [size / 2, 130.0 if self.world.arena.sea["side"] == "south" else size - 130.0]

    # -- steering

    def head(self, way: float, drive: float) -> None:
        """Towards a bearing."""
        m, off = self.m, wrap(way - self.yaw)
        m.steer = max(-1.0, min(1.0, 2.0 * off - 1.5 * m.spin[2]))
        m.drive = drive if abs(off) < 1.0 else 0.4 * drive
        m.brake = 0.0

    def rest(self, spot: list | None = None) -> None:
        """Lie still, with the side to a place so that every gun bears, or ready to go for a boat. If the turret is
        jammed the boat turns for it."""
        m = self.m
        m.drive, m.brake, m.steer = 0.0, 1.0, 0.0
        bearing = self.threat() if spot is None else atan2(spot[1] - m.pos[1], spot[0] - m.pos[0])
        if self.boat.torpedoes > 0:                         # the bow to where a boat would come from
            foes = [e["pos"] for uid, e in self.known.items() if uid in self.world.boats and e["status"] == FIGHTING and self.t - e["t"] < 40]
            at = min(foes, key=lambda p: length2(p[0] - m.pos[0], p[1] - m.pos[1])) if foes else self.middle()
            turns, bearing = (0.0,), atan2(at[1] - m.pos[1], at[0] - m.pos[0])
        elif m.parts.get("ring") == "out" and m.mind.get("aim") is not None:
            off = wrap(m.want_turret - m.turret)
            if self.going < 2 and abs(off) > 0.001:
                m.steer = max(-1.0, min(1.0, 4.0 * off - 3.0 * m.spin[2]))
            return
        else:
            turns = (HALF_PI, -HALF_PI)
            if self.boat.aft is None:
                return
        if bearing is None or self.going > 2:
            return
        off = min((wrap(bearing + turn - self.yaw) for turn in turns), key=abs)
        if abs(off) > (0.15 if abs(m.spin[2]) > 0.02 else 0.5):
            m.steer = max(-1.0, min(1.0, 2.0 * off - 3.0 * m.spin[2]))

    def follow(self, goal: list, most: float, through: bool = False) -> None:
        """Along the way to a place, and stop there, unless it goes ``through``. ``most`` is how far to open up."""
        m, nav = self.m, self.m.mind.get("nav")
        if nav is not None and nav.get("done") and length2(goal[0] - nav["goal"][0], goal[1] - nav["goal"][1]) < 20:
            self.rest()
            return
        if nav is None or nav.get("done"):
            nav = m.mind["nav"] = {"goal": list(goal), "from": [m.pos[0], m.pos[1]], "route": [], "t": NEVER, "tries": 0}
            m.mind.pop("mark", None)
        if not nav["route"] or length2(goal[0] - nav["goal"][0], goal[1] - nav["goal"][1]) > 20 or self.t - nav["t"] > 8:
            standing = [(x, y, 14.0) for _, x, y, vx, vy, _ in self.near if vx * vx + vy * vy < 4]
            nav.update(goal=list(goal), t=self.t, route=water.find(self.world, m.pos, goal, self.hull["draught"] + ROOM, standing))
        points = nav["route"]
        while len(points) > 1 and length2(points[0][0] - m.pos[0], points[0][1] - m.pos[1]) < 16:
            points.pop(0)
        left = length2(points[-1][0] - m.pos[0], points[-1][1] - m.pos[1])
        if not through and self.taken(points[-1]):          # beside it is near enough
            left = max(0.0, left - 30.0)
        if left < 10 and not through:
            nav["done"], nav["route"] = True, []
            if length2(nav["from"][0] - m.pos[0], nav["from"][1] - m.pos[1]) > self.helm["station"]:
                self.tell("arrived")
            self.rest()
            return
        if self.stuck(nav):
            return
        if nav.get("back", NEVER) > self.t:
            self.head(atan2(points[0][1] - m.pos[1], points[0][0] - m.pos[0]) + PI, -0.7)
            m.steer = -m.steer
            return
        want = self.top * sqrt(most) if through else min(self.top * sqrt(most), 1.0 + sqrt(0.7 * self.hull["accel"] * left))
        self.head(atan2(points[0][1] - m.pos[1], points[0][0] - m.pos[0]) + self.keep_clear(), (want / self.top) * (want / self.top))
        if self.going > want + 1:
            m.drive, m.brake = 0.0, 1.0

    def friends(self) -> list[Machine]:
        """The other boats of its side that somebody still steers."""
        return [o for o in (self.world.machines[uid] for uid in self.world.boats)
                if o.side == self.m.side and o.id != self.m.id and o.status == FIGHTING]

    def taken(self, spot: list) -> bool:
        """Whether a boat or a floating wreck lies at a place, or another boat of its side is on its way there and nearer."""
        if any(vx * vx + vy * vy < 1 and length2(x - spot[0], y - spot[1]) < 20 and self.world.boats[uid].sunk is None
               for uid, x, y, vx, vy, _ in self.near):
            return True

        def far(o: Machine) -> tuple[float, str]:
            return length2(o.pos[0] - spot[0], o.pos[1] - spot[1]), o.id
        return any("nav" in o.mind and length2(o.mind["nav"]["goal"][0] - spot[0], o.mind["nav"]["goal"][1] - spot[1]) < 20
                   and far(o) < far(self.m) for o in self.friends())

    def keep_clear(self) -> float:
        """How far to turn aside for a boat ahead."""
        s, c = sin_cos(self.yaw)
        for _, x, y, _, _, _ in self.near:
            dx, dy = x - self.m.pos[0], y - self.m.pos[1]
            ahead, aside = dx * c + dy * s, dy * c - dx * s
            if 0 < ahead < 60 and abs(aside) < 14:
                return -0.6 if aside >= 0 else 0.6
        return 0.0

    def stuck(self, nav: dict) -> bool:
        m, mark = self.m, self.m.mind.get("mark")
        if mark is None or length2(m.pos[0] - mark[0], m.pos[1] - mark[1]) > 5 or abs(wrap(self.yaw - mark[2])) > 0.4:
            m.mind["mark"] = [m.pos[0], m.pos[1], self.yaw, self.t]
            return False
        if self.t - mark[3] < 12:
            return False
        m.mind.pop("mark")
        nav["tries"] += 1
        if nav["tries"] > 3:
            nav.update(done=True, stuck=True, route=[])
            self.tell("stuck")
            self.rest()
            return True
        nav["back"], nav["t"] = self.t + 5, NEVER
        return False

    def dodge(self) -> float | None:
        """The way to turn to from a torpedo that comes at it: along its course, so that it passes."""
        x, y, reach = self.m.pos[0], self.m.pos[1], self.world.catalog["sea"]["torpedo"]["sees"]
        for torpedo in self.world.torpedoes:
            dx, dy, (c, s) = x - torpedo["pos"][0], y - torpedo["pos"][1], torpedo["way"]
            ahead, aside = dx * c + dy * s, dy * c - dx * s
            if torpedo["by"] != self.m.id and 0 < ahead < reach and abs(aside) < 22:
                way = atan2(s, c)
                return way if abs(wrap(way - self.yaw)) < HALF_PI else wrap(way + PI)
        return None

    # -- torpedoes

    def prey(self) -> str | None:
        """The boat to go for: the one it was sent at, else the nearest known, unless it was sent somewhere else."""
        order, best = self.m.order, None
        if order["action"] != "attack" or not self.may_fire():
            return None
        for uid, entry in self.known.items():
            if uid not in self.world.boats or entry["status"] != FIGHTING or self.t - entry["t"] > 20:
                continue
            far = length2(entry["pos"][0] - self.m.pos[0], entry["pos"][1] - self.m.pos[1])
            if order.get("target") == uid:
                return uid
            if (order["action"] == "attack" and "target" not in order or far < self.helm["hopes"]) and (best is None or far < best[0]):
                best = far, uid
        return None if best is None else best[1]

    def torpedoes(self) -> bool:
        """Goes for a boat, fires, makes off, and comes again. False if there is nothing of this to do."""
        m, rule, arm = self.m, self.helm, self.world.catalog["sea"]["torpedo"]
        note, uid = m.mind.get("torpedo"), self.prey()
        if note is not None and self.t < note["off"] and (
                uid is None or length2(self.known[uid]["pos"][0] - m.pos[0], self.known[uid]["pos"][1] - m.pos[1]) < rule["away"]):
            self.follow(self.home(), 1.0, True)
            return True
        if uid is None or self.boat.torpedoes <= 0:
            return False
        entry = self.known[uid]
        note = m.mind.setdefault("torpedo", {"next": self.t, "off": self.t, "wrong": rule["wrong"] * _draw(self.rng)})
        x, y, (vx, vy, _) = entry["pos"][0], entry["pos"][1], entry["vel"]
        time = 0.0
        for _ in range(3):
            time = length2(x + vx * time - m.pos[0], y + vy * time - m.pos[1]) / arm["speed"]
        lead = time * (1 + note["wrong"])
        at = [x + vx * lead, y + vy * lead]
        far, way = length2(at[0] - m.pos[0], at[1] - m.pos[1]), atan2(at[1] - m.pos[1], at[0] - m.pos[0])
        if not self.runs(at, far):
            self.follow(berth(self.world, m, [x, y]), 1.0, True)
            return True
        self.head(way, 1.0)
        if far < rule["fires"] and far > arm["arms"] + 12 and abs(wrap(way - self.yaw)) < rule["off"] and self.t >= note["next"] and entry["seen"]:
            self.events.append(launch(self.world, m, self.yaw))
            note.update(next=self.t + arm["reload_s"], off=self.t + rule["again_s"] + 9, wrong=rule["wrong"] * _draw(self.rng))
            m.mind.pop("nav", None)
        return True

    def runs(self, at: list, far: float) -> bool:
        """Whether a torpedo would get there: deep water, and no boat of its own side."""
        m, need = self.m, self.world.catalog["sea"]["torpedo"]["depth"]
        for k in range(1, int(far / 10) + 1):
            t = 10 * k / far
            if water.depth(self.world.arena, m.pos[0] + (at[0] - m.pos[0]) * t, m.pos[1] + (at[1] - m.pos[1]) * t) < need:
                return False
        for uid, x, y, _, _, _ in self.near:
            if uid[0] == m.side:
                dx, dy = at[0] - m.pos[0], at[1] - m.pos[1]
                t = ((x - m.pos[0]) * dx + (y - m.pos[1]) * dy) / max(far * far, 1.0)
                if 0 < t < 1.2 and length2(x - m.pos[0] - dx * t, y - m.pos[1] - dy * t) < 20:
                    return False
        return True
