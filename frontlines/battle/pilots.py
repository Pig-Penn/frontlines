"""What a pilot does (docs/battle-air-contracts.md sections 14.4 to 14.6).

``think`` runs ten times a second for every plane over the field: it chooses what to go for, sets
``Plane.aim``, and fires and drops. A pilot acts on what his side knows, and attacks only what somebody
of it sees at that moment. His notes are in ``Plane.mind``, all plain JSON:

- ``since``: when he came in; ``home``: why he leaves (``empty``, ``time``, ``damaged``, ``order``);
- ``at``: the enemy, or ``spot``, the place, that he makes his passes at; ``pass``: how far that is:
  ``in`` (on his way to it), ``dive``, ``out`` (away from it, to turn round);
- in a dive ``arm`` (``gun``, ``bombs``, ``rockets``), ``wrong`` (how far off he aims, x and y) and ``left``, how
  many he drops in this pass;
- ``turn``: which way he circles.
"""

from __future__ import annotations

from math import sqrt

from . import works
from .damage import chance_from
from .flight import frame, ground_below, must_pull_out
from .maths import add, cross, dot, length2, norm, scale, sin_cos, sub, unit
from .model import FIGHTING, Plane, Shell, World
from .water import surface

SEEN_S = 1.5                # only what was in sight this lately is chosen as a target


def think(world: World, plane: Plane, rng) -> list[dict]:
    pilot = _Pilot(world, plane, rng)
    pilot.work()
    return pilot.events


def new_order(plane: Plane, order: dict) -> None:
    if plane.order != order:
        plane.order = order
        for note in ("at", "spot", "pass", "arm", "wrong", "left"):
            plane.mind.pop(note, None)
        if plane.mind.get("home") == "order" and order["action"] != "hold":
            plane.mind.pop("home")


def flat(x: float, y: float) -> list[float]:
    far = length2(x, y)
    return [x / far, y / far, 0.0] if far > 1e-6 else [1.0, 0.0, 0.0]


class _Pilot:
    def __init__(self, world: World, plane: Plane, rng):
        self.world, self.p, self.rng, self.events = world, plane, rng, []
        self.spec = world.plane_specs[plane.spec]
        self.kind = self.spec.kind
        self.rule, self.arms = world.catalog["air"]["pilot"], world.catalog["air"]["arms"]
        self.known, self.t = world.known[plane.side], world.t
        self.g = world.catalog["physics"]["gravity"]
        self.speed = max(norm(plane.vel), 1.0)
        self.ahead = scale(plane.vel, 1 / self.speed)

    def tell(self, what: str, **more) -> None:
        self.events.append({"type": "air", "t": round(self.t, 3), "unit": self.p.id, "what": what, **more})

    # -- what to do

    def work(self) -> None:
        p, mind = self.p, self.p.mind
        p.push = 1.0 if self.speed < self.kind["cruise"] else 0.35
        if "home" not in mind:
            why = self.leaves()
            if why is not None:
                mind["home"] = why
                self.tell("goes", why=why)
        if "home" in mind:
            self.fly_level([-1.0 if p.side == "a" else 1.0, 0.0, 0.0])
            p.push = 1.0
        else:
            foe = self.prey()
            if foe is not None:
                self.chase(foe)
            else:
                self.attack()
        if must_pull_out(self.world, p):
            if mind.get("pass") == "dive":
                mind["pass"] = "out"
            way = flat(self.ahead[0], self.ahead[1])
            p.aim, p.push = unit([way[0], way[1], 0.45]), 1.0

    def leaves(self) -> str | None:
        p = self.p
        if any(state != "ok" for state in p.parts.values()) or p.fire > 0:
            return "damaged"
        if p.order["action"] == "hold":
            return "order"
        if self.t - p.mind["since"] > self.world.catalog["air"]["visits"]["stays_s"]:
            return "time"
        if self.kind["gun"] is not None and p.rounds <= 0 and p.stores <= 0:
            return "empty"
        return None

    def centre(self) -> list[float]:
        order = self.p.order
        if "target" in order:
            entry = self.known.get(order["target"])
            if entry is not None:
                return entry["pos"][:2]
        if "to" in order:
            return order["to"]
        return [self.world.arena.hill["x"], self.world.arena.hill["y"]]

    # -- flying

    def fly_level(self, way: list[float], over: float | None = None) -> None:
        """Along a flat direction at his height above the ground, or at a height of its own."""
        p = self.p
        high = (ground_below(self.world, p.pos[0], p.pos[1]) if over is None else over) + self.kind["height"]
        p.aim = unit([way[0], way[1], max(-0.35, min(0.3, (high - p.pos[2]) / 150))])

    def circle(self) -> None:
        p, r = self.p, self.rule["circle"][self.spec.kind_id]
        x, y = self.centre()
        dx, dy = p.pos[0] - x, p.pos[1] - y
        far = length2(dx, dy)
        if far > 1.6 * r:
            self.fly_level(flat(-dx, -dy))
            p.mind.pop("turn", None)
            return
        out = flat(dx, dy)
        turn = p.mind.setdefault("turn", 1 if out[0] * self.ahead[1] - out[1] * self.ahead[0] > 0 else -1)
        lean = max(-0.8, min(0.8, 2 * (far - r) / r))
        self.fly_level(unit([-out[1] * turn - out[0] * lean, out[0] * turn - out[1] * lean, 0.0]))

    def onto(self, to: list[float]) -> list[float]:
        """Steer onto a line of sight that turns as he flies along it; that line, as a unit vector."""
        way, far = unit(to), max(norm(to), 50.0)
        off = dot(self.ahead, way)
        ahead = self.speed * self.world.catalog["air"]["flight"]["follow_s"] / far
        self.p.aim = unit([w - ahead * (a - off * w) for w, a in zip(way, self.ahead)])
        return way

    # -- planes

    def prey(self) -> str | None:
        """The enemy plane a fighter goes for: near the place he guards, the one he is on first."""
        if self.spec.kind_id != "fighter" or self.p.order["action"] != "patrol" or self.p.rounds <= 0:
            return None
        x, y = self.centre()
        best = None
        for uid, entry in self.world.sky[self.p.side].items():
            if entry["status"] != FIGHTING or not entry["seen"] \
                    or length2(entry["pos"][0] - x, entry["pos"][1] - y) > self.rule["guard"]:
                continue
            far = norm(sub(entry["pos"], self.p.pos)) * (0.5 if self.p.mind.get("chase") == uid else 1.0)
            if best is None or far < best[0]:
                best = (far, uid)
        if best is None:
            self.p.mind.pop("chase", None)
            return None
        self.p.mind["chase"] = best[1]
        return best[1]

    def chase(self, uid: str) -> None:
        p, foe, arm = self.p, self.world.sky[self.p.side][uid], self.arms[self.kind["gun"]]
        seen, gone = bool(foe["by"]), self.t - foe["t"]     # what nobody sees he follows to where it should be by now
        there, vel = (self.world.planes[uid].pos, self.world.planes[uid].vel) if seen else (add(foe["pos"], scale(foe["vel"], gone)), foe["vel"])
        p.mind.pop("pass", None)
        to = sub(there, p.pos)
        far = norm(to)
        time = far / (arm["velocity"] + self.speed)
        lead = add(to, scale(vel, time))
        lead[2] += self.g * time * time / 2
        p.push = 1.0 if far > 180 or self.speed < norm(vel) else 0.2
        if far < 70 and dot(self.ahead, to) > 0:            # too close: over him
            p.aim = unit(add(self.ahead, scale(frame(p)[2], 0.6)))
            return
        way = self.onto(lead)
        if seen and far < self.rule["chase"] and dot(self.ahead, way) > 0.9992:
            self.fire("he")

    # -- the ground

    def attack(self) -> None:
        """Passes at the target; without one, round the place."""
        p, mind = self.p, self.p.mind
        if self.kind["gun"] is None:
            self.circle()
            return
        spot = self.target()
        if spot is None:
            mind.pop("pass", None)
            self.circle()
            return
        x, y, vel = spot
        z = surface(self.world.arena, x, y) + 1.0
        dx, dy, high = x - p.pos[0], y - p.pos[1], p.pos[2] - z
        far, way = length2(dx, dy), flat(dx, dy)
        heads = flat(self.ahead[0], self.ahead[1])
        lined = dot(way, heads)
        s, c = sin_cos(self.rule["dive"])
        begins = max(high, 60.0) * c / s + self.speed * 1.7
        step = mind.setdefault("pass", "in")
        if step == "out" and far > self.rule["out"]:
            step = mind["pass"] = "in"
        if step == "in" and far < begins:
            if lined > 0.985 and far > 0.6 * begins:
                step = mind["pass"] = "dive"
                self.take_aim()
            elif far < 0.8 * begins or lined < 0.9:
                step = mind["pass"] = "out"
        if step == "in":
            self.fly_level(way, z)
        elif step == "out":
            away = scale(way, -1) if dot(way, heads) < 0.2 else heads
            self.fly_level(away, z)
            p.push = 1.0
        else:
            self.dive(x, y, z, vel)

    def take_aim(self) -> None:
        """What he uses in this dive, and how wrong he is."""
        p, mind = self.p, self.p.mind
        mind["arm"] = arm = self.spec.stores if p.stores > 0 and (p.rounds <= 0 or self.worth_a_bomb()) else "gun"
        wide = self.rule["miss"][arm] * (1.6 if p.parts["pilot"] != "ok" else 1.0)
        mind["wrong"] = [wide * _draw(self.rng), wide * _draw(self.rng)]
        mind["left"] = 0 if arm == "gun" else min(p.stores, max(1, self.kind["stores"][arm][1] // 2))

    def worth_a_bomb(self) -> bool:
        uid = self.p.mind.get("at")
        return uid is None or uid in self.world.squads or p_soft(self.world, uid) < 2

    def dive(self, x: float, y: float, z: float, vel) -> None:
        p, mind = self.p, self.p.mind
        arm = mind["arm"]
        x, y = x + mind["wrong"][0], y + mind["wrong"][1]
        high = p.pos[2] - z
        p.push = 0.3
        if arm == "bombs":
            release = self.rule["release"]
            time = _falls(-p.vel[2], release, self.g)
            now = _falls(-p.vel[2], max(high, 1.0), self.g)
            at = [x + vel[0] * now, y + vel[1] * now, z + self.g * time * time / 2]
            p.aim = unit(sub(at, p.pos))
            way = flat(p.vel[0], p.vel[1])
            short = (at[0] - p.pos[0] - p.vel[0] * now) * way[0] + (at[1] - p.pos[1] - p.vel[1] * now) * way[1]
            if short < 5.0 and self.ahead[2] < -0.3:        # (before, he is not in his dive yet)
                if short < -30 and mind["left"] * 2 >= self.kind["stores"][arm][1]:
                    mind["pass"] = "out"                    # he came in too steep: once more
                else:
                    self.drop(arm, x, y)
            return
        gun = self.arms[self.kind["gun"] if arm == "gun" else self.kind["stores"][arm][0]]
        to = sub([x, y, z], p.pos)
        far = norm(to)
        time = far / (gun["velocity"] + self.speed)
        to = [to[0] + vel[0] * time, to[1] + vel[1] * time, to[2] + self.g * time * time / 2]
        way = self.onto(to)
        if far < self.rule["closes"]:
            mind["pass"] = "out"
        elif far < self.rule["opens"] * (0.85 if arm != "gun" else 1.0) and dot(self.ahead, way) > 0.9994:
            if arm == "gun" and (not self.in_sight() or self.own_near(x, y, self.rule["mercy"]["gun"])):
                mind["pass"] = "out"
            elif arm == "gun":
                self.fire(self.round_for(mind.get("at")))
                if p.rounds <= 0:
                    mind["pass"] = "out"
            else:
                self.drop(arm, x, y)

    def round_for(self, uid: str | None) -> str:
        return "ap" if uid in self.world.machines and p_soft(self.world, uid) == 0 else "he"

    # -- firing

    def drop(self, arm: str, x: float, y: float) -> None:
        """Bombs or rockets of one pass, a tenth of a second apart."""
        p, mind = self.p, self.p.mind
        name, many, once = self.kind["stores"][arm]
        if self.own_near(x, y, self.rule["mercy"][arm]) or not self.in_sight():
            mind["pass"] = "out"
            return
        for k in range(min(once, mind["left"])):
            entry, side = self.arms[name], (1 if (p.stores - k) % 2 else -1)
            out = 1.4 + 0.5 * ((p.stores - 1) // 2 % 4)
            f, left, up = frame(p)
            at = add(p.pos, add(scale(left, side * out), scale(up, -0.9)))
            way = self.scattered(self.ahead, entry["spread"])
            shell = self.launch(name, "he", at, add(p.vel, scale(way, entry["velocity"])))
            p.stores -= 1
            mind["left"] -= 1
            self.tell("drop", shell=shell.id, arm=name, pos=_rounded(shell.pos), vel=_rounded(shell.vel), left=p.stores)
        p.fired_at = self.t
        if mind["left"] <= 0:
            mind["pass"] = "out"

    def fire(self, ammo: str) -> None:
        p, name = self.p, self.kind["gun"]
        if p.rounds <= 0:
            return
        entry = self.arms[name]
        f, left, up = frame(p)
        side = 0.8 if p.rounds % 2 else -0.8
        at = add(p.pos, add(scale(f, self.kind["nose"]), scale(left, side)))
        way = self.scattered(f, entry["spread"])
        shell = self.launch(name, ammo, at, add(p.vel, scale(way, entry["velocity"])))
        p.rounds -= 1
        p.fired_at = self.t
        self.events.append({"type": "shot", "t": round(self.t, 3), "unit": p.id, "shell": shell.id, "ammo": ammo, "arm": name,
                            "pos": _rounded(shell.pos), "vel": _rounded(shell.vel)})

    def launch(self, name: str, ammo: str, at: list, vel: list) -> Shell:
        world = self.world
        shell = Shell(id=world.next_shell, by=self.p.id, ammo=ammo, gun=name, pos=at, vel=vel, muzzle=float(max(self.arms[name]["velocity"], 1.0)))
        world.next_shell += 1
        world.shells.append(shell)
        return shell

    def scattered(self, way: list, spread: float) -> list:
        if not spread:
            return way
        side = unit(cross([0.0, 0.0, 1.0], way))
        return unit(add(way, add(scale(side, spread * _draw(self.rng)), scale(cross(way, side), spread * _draw(self.rng)))))

    # -- what to go for

    def in_sight(self) -> bool:
        """Whether somebody on his side sees what he goes for: those on the ground show him the place."""
        uid = self.p.mind.get("at")
        return uid is None or self.fresh(uid)

    def own_near(self, x: float, y: float, reach: float) -> bool:
        world, side = self.world, self.p.side
        return any(length2(m.pos[0] - x, m.pos[1] - y) < reach for m in world.fighting(side)) \
            or any(length2(man.x - x, man.y - y) < reach for squad in world.squads_of(side) for man in squad.up())

    def target(self) -> tuple[float, float, list] | None:
        """Where he makes his passes at, and how that moves: ``mind["at"]`` or ``mind["spot"]``."""
        mind, order = self.p.mind, self.p.order
        wanted = order.get("target") if order["action"] == "strike" else None
        if wanted is not None:
            entry = self.known.get(wanted)
            if entry is not None and entry["status"] == FIGHTING and self.t - entry["t"] < self.rule["lost_s"]:
                mind["at"] = wanted
                return self.of(wanted)
        old = mind.get("at")
        if old is not None and "pass" in mind and self.fresh(old, self.rule["lost_s"]):
            return self.of(old)                             # he remembers where it was while he turns
        uid = self.best()
        if uid is None and old is None and order["action"] == "strike" and "to" in order and self.p.stores > 0 and self.a_work(*order["to"]):
            return order["to"][0], order["to"][1], [0.0, 0.0, 0.0]
        if mind.get("pass") == "dive":                      # what he dived at went out of sight, or he sees better
            mind["pass"] = "out"
        mind.pop("at", None)
        if uid is None:
            return None
        mind["at"] = uid
        return self.of(uid)

    def fresh(self, uid: str, within: float = SEEN_S) -> bool:
        entry = self.known.get(uid)
        return entry is not None and entry["status"] == FIGHTING and self.t - entry["t"] < within

    def of(self, uid: str) -> tuple[float, float, list]:
        entry = self.known[uid]
        return entry["pos"][0], entry["pos"][1], entry["vel"]

    def a_work(self, x: float, y: float) -> bool:
        return bool(self.world.works) and any(works.left(self.world, part) > 0 for part in works.beside(self.world, x, y) if part.away(x, y) < 8)

    def best(self) -> str | None:
        """The most rewarding enemy near the place that somebody of his side sees."""
        world, p = self.world, self.p
        x, y = self.centre()
        reach = self.rule["about"]
        guns = [(uid, e["pos"]) for uid, e in self.known.items() if uid in world.machines and e["status"] == FIGHTING
                and world.spec(world.machines[uid]).turret.get("sky")]
        found = None
        for uid, entry in self.known.items():
            if not self.fresh(uid) or length2(entry["pos"][0] - x, entry["pos"][1] - y) > reach:
                continue
            worth = float(world.unit_spec(uid).cost) * self.harms(uid)
            if any(gid != uid and length2(pos[0] - entry["pos"][0], pos[1] - entry["pos"][1]) < self.rule["fear"] for gid, pos in guns):
                worth *= 0.5
            if self.own_near(entry["pos"][0], entry["pos"][1], self.rule["mercy"][self.spec.stores if p.stores > 0 else "gun"]):
                worth *= 0.05
            if uid == p.mind.get("at"):
                worth *= 1.5
            if worth > 0 and (found is None or worth > found[0]):
                found = (worth, uid)
        return None if found is None else found[1]

    def harms(self, uid: str) -> float:
        """How much good a pass at it does, by what he has left."""
        world = self.world
        if self.p.stores > 0:
            return 0.8 if uid in world.squads else 1.0
        soft = p_soft(world, uid)
        if soft:
            return 0.4 * soft
        m = world.machines[uid]
        return 0.1 + chance_from(world, self.p.pos, self.arms[self.kind["gun"]], m, "ap")


def p_soft(world: World, uid: str) -> int:
    """2 for a crew that stands in the open, 1 for men, 0 for a machine with armour all round."""
    if uid in world.squads:
        return 1
    return 2 if world.unit_spec(uid).shielded else 1 if world.unit_spec(uid).turret["open"] else 0


def _falls(down: float, high: float, g: float) -> float:
    """Seconds until something that sinks at ``down`` m/s has fallen ``high`` metres."""
    return (sqrt(max(0.0, down * down + 2 * g * high)) - down) / g


def _draw(rng) -> float:
    """As in ``crew``: bell-shaped, with a standard deviation of 1."""
    return rng.uniform(-1, 1) + rng.uniform(-1, 1) + rng.uniform(-1, 1)


def _rounded(pos) -> list[float]:
    return [round(v, 2) for v in pos]
