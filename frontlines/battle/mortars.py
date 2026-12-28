"""Mortars of three men (docs/battle-teams-contracts.md, 17.3): bombs that go up steeply and come down behind a crest.

``think`` runs ten times a second, after ``rockets.think``. A team whose tube is up (``crewed``) looks twice a second for the
best target its side sees, by whoever's eyes, lays the tube and drops a bomb: a real ``Shell`` with ``ammo`` "he" and the
weapon's key as ``gun``, so that everything about bursts holds for it. Notes in ``Squad.mind``:

- ``lay``: whom it fires at (``at``), since when (``t``), where he was as the range was found (``x``, ``y``), by what share of the
  distance the next bomb goes ``wrong``, in range and to the left, its number ``n``, and since when there is nothing to fire
  at (``idle``): it is kept for ``keep_s`` in case he comes to rest; ``lays``: how many there were;
- ``reload``: seconds until the next bomb can go;
- ``bombs``: with which lay each bomb in the air was fired;
- ``near``: an enemy is closer than the steepest shot, and there is nothing else to fire at.
"""

from __future__ import annotations

from math import sqrt

from . import crewed, foot, physics, sight, works
from .foot import THINK_S
from .maths import add, atan2, length2, scale, sin_cos, sub
from .model import FIGHTING, Impact, Squad, World
from .rockets import _draw


def lay(world: World, gun: dict, start, to) -> tuple[float, float] | None:
    """The elevation, in radians, and the seconds of flight of a bomb from ``start`` to ``to`` on the high arc.
    None if that is out of reach, or nearer than the steepest shot. The bombs have no drag, so this is exact."""
    g, v = world.catalog["physics"]["gravity"], gun["velocity"]
    far, up, square = length2(to[0] - start[0], to[1] - start[1]), to[2] - start[2], v * v
    root = square * square - g * (g * far * far + 2 * up * square)
    if far < 1 or root < 0:
        return None
    angle = atan2(square + sqrt(root), g * far)
    low, high = gun["elevation"]
    if not low <= angle <= high:
        return None
    return angle, far / (v * sin_cos(angle)[1])


def corrects(world: World, impact: Impact) -> None:
    """A bomb has come down: if somebody of its side sees where, the next ones go half as wrong."""
    squad = world.squads[impact.shell.by]
    meant = squad.mind.get("bombs", {}).pop(str(impact.shell.id), None)
    note = squad.mind.get("lay")
    if note is None or meant != note["n"] or squad.status != FIGHTING:
        return
    at, far = [impact.pos[0], impact.pos[1], impact.pos[2] + 1.5], world.catalog["squads"]["crewed"]["spots"]
    eyes = [foot.eye(world, own) for own in world.squads_of(squad.side)]
    eyes += [sight.eye(world, m) for m in world.fighting(squad.side)]
    if any(length2(e[0] - at[0], e[1] - at[1]) < far and sight.clear_line(world, e, at) for e in eyes):
        note["wrong"] = [share / 2 for share in note["wrong"]]


def safe(world: World, gun: dict, uid: str, entry: dict) -> bool:
    """Whether the bombs of ``gun`` do nothing to an enemy where he is: under more concrete than they go through."""
    if uid not in world.squads or gun["he"]["pen"] > world.catalog["works"]["bunker"]["safe"]:
        return False
    work = _work_at(world, entry)
    return work is not None and work["kind"] == "bunker"


def _work_at(world: World, entry: dict) -> dict | None:
    """The work an enemy was seen in, if it still stands."""
    work = works.holding(world.arena, entry["pos"][0], entry["pos"][1]) if world.works else None
    return work if work is not None and any(left > 0 for left in world.works[work["id"]]) else None


def think(world: World, rng) -> list[dict]:
    events: list[dict] = []
    beat = world.tick // 6
    for k, squad in enumerate(world.squads.values()):
        if squad.status == FIGHTING and crewed.is_mortar(world, squad):
            _Tube(world, squad, rng, events).work((beat + k) % 5 == 0)
    return events


class _Tube:
    """One mortar for one tenth of a second."""

    def __init__(self, world: World, squad: Squad, rng, events: list):
        self.world, self.squad, self.rng, self.events = world, squad, rng, events
        self.kind, self.gun, self.rule = crewed.kind_of(world, squad), crewed.table(world, squad), world.catalog["squads"]["crewed"]
        self.mind, self.team, self.t, self.known = squad.mind, squad.team, world.t, world.known[squad.side]
        x, y = self.team["x"], self.team["y"]
        self.start = [x, y, world.arena.height(x, y) + self.gun["length"] + 0.1]        # the muzzle, whatever its elevation

    def work(self, fresh: bool) -> None:
        mind, team, manned = self.mind, self.team, crewed.gunner(self.world, self.squad) is not None
        if "reload" in mind and manned and team["up"] >= 1 and not self.squad.pinned:
            mind["reload"] -= THINK_S / (1.0 if len(self.squad.up()) > 1 else self.world.catalog["squads"]["team"]["alone"])
            if mind["reload"] <= 1e-9:
                mind.pop("reload")
        if team["up"] < 1 or not manned:
            mind.pop("lay", None)
            return
        if fresh:
            self.choose()
        note = mind.get("lay")
        if note is None or "idle" in note or "reload" in mind or self.squad.pinned or not crewed.ready(self.world, self.squad):
            return
        if not foot.sees(self.world, self.squad, note["at"]) and self.t - note["t"] < self.rule["call_s"]:
            return                                          # somebody has to come and tell them
        self.fire(note)

    # -- whom

    def choose(self) -> None:
        """What its order names, else what is worth most among all that its side sees, or saw just now."""
        world, squad, mind, t = self.world, self.squad, self.mind, self.t
        order, old, best, near = squad.order.get("fire", "free"), mind.get("lay"), None, False
        may = self.team["rounds"] > 0 and not (order == "hold" or (
            order == "return" and t - squad.hit_at >= world.catalog["crew"]["return_s"]))
        for uid, entry in self.known.items():
            if entry["status"] != FIGHTING or t - entry["t"] > self.rule["keep_s"]:
                continue
            named = uid == squad.order.get("target")
            worth = self.worth(uid, entry, named)
            if worth <= 0:
                continue
            at = self.point(uid, entry)
            found = lay(world, self.gun, self.start, at)
            if found is None:
                near = near or (foot.sees(world, squad, uid) and self.short(at))
                continue
            if not may or not self.clear(at, found[1]) or not self.rises(at, found[0]):
                continue
            ranked = worth * (self.rule["old"] if old is not None and old["at"] == uid else 1.0) + (100 if named else 0)
            if best is None or ranked > best[0]:
                best = (ranked, uid, entry["pos"], at)
        mind.pop("near", None)
        if best is None:
            if old is not None and t - old.setdefault("idle", t) >= self.rule["keep_s"]:
                mind.pop("lay")
            if near:
                mind["near"] = True
            return
        _, uid, (x, y, _), at = best
        if old is not None:
            old.pop("idle", None)
        if old is None or old["at"] != uid:
            mind["lays"] = mind.get("lays", 0) + 1
            mind["lay"] = {"at": uid, "n": mind["lays"], "t": t, "x": x, "y": y, "wrong": self.guess(uid)}
        elif length2(x - old["x"], y - old["y"]) > self.rule["moved"]:
            mind["lays"] += 1
            old.update(n=mind["lays"], x=x, y=y, wrong=[share / 2 for share in self.guess(uid)])
        bearing = atan2(at[1] - self.team["y"], at[0] - self.team["x"])
        if abs(crewed.off(self.team, bearing)) > self.gun["arc"]:
            crewed.turn_to(world, squad, bearing)
        else:
            mind["laid"] = crewed.off(self.team, bearing)

    def guess(self, uid: str) -> list[float]:
        """How wrong they judge the range and the side at first, as shares of the distance; half if they see him themselves."""
        share = 0.5 if foot.sees(self.world, self.squad, uid) else 1.0
        return [share * self.rule["first"] * _draw(self.rng), share * self.rule["first_side"] * _draw(self.rng)]

    def worth(self, uid: str, entry: dict, named: bool) -> float:
        """What a bomb at him is worth. Closed machines only if the order names them, and while they stand."""
        world, table = self.world, self.rule["worth"]
        moves = length2(entry["vel"][0], entry["vel"][1]) > self.rule["slow"]
        if uid in world.machines:
            spec = world.unit_spec(uid)
            if not spec.turret["open"] or uid in world.boats:
                return 1.0 if named and not moves else 0.0
            much = table["gun" if spec.fixed else "other"]
        else:
            if safe(world, self.gun, uid, entry):
                return 0.0
            much, squad, work = table["other"], world.squads[uid], _work_at(world, entry)
            men = squad.up()
            if work is not None:
                much = table["dug"]
            elif squad.pinned or 2 * len([man for man in men if man.pose == "lie"]) > len(men):
                much = table["down"]
        return much * (self.rule["late"] if moves else 1.0)

    def point(self, uid: str, entry: dict) -> list[float]:
        """Where to drop the bombs: into a trench part by part, on the middle of a bunker, else among the men."""
        x, y = entry["pos"][0], entry["pos"][1]
        work = _work_at(self.world, entry) if uid in self.world.squads else None
        if work is not None and work["kind"] != "wall":
            parts, held = works.lie(self.world).works[work["id"]], []
            if entry["seen"]:
                held = [part for part in parts if any(part.holds(man.x, man.y, 0.5) for man in self.world.squads[uid].up())]
            held = held or parts
            part = held[self.team["rounds"] % len(held)]
            x, y = part.x, part.y
        return [x, y, self.world.arena.height(x, y)]

    def short(self, at: list) -> bool:
        """Whether a place is too near, and not too far."""
        far, v = length2(at[0] - self.start[0], at[1] - self.start[1]), self.gun["velocity"]
        return far < v * v / self.world.catalog["physics"]["gravity"] / 2

    def clear(self, at: list, time: float) -> bool:
        """Whether the own side is far enough from there, now and until the bomb comes down."""
        world, side = self.world, self.squad.side
        reach = self.rule["care"] * self.gun["he"]["blast"] * world.catalog["small_arms"]["burst"]["reach"]
        own = [(man.x, man.y, man.vx, man.vy) for squad in world.squads_of(side) for man in squad.up()]
        own += [(m.pos[0], m.pos[1], m.vel[0], m.vel[1]) for m in world.fighting(side) if world.spec(m).turret["open"]]
        return not any(length2(x + vx * later - at[0], y + vy * later - at[1]) < reach
                       for x, y, vx, vy in own for later in (0.0, time / 2, time))

    def rises(self, at: list, angle: float) -> bool:
        """Whether nothing stands so close before the tube that the bomb would strike it on its way up."""
        s, c = sin_cos(angle)
        dx, dy = at[0] - self.start[0], at[1] - self.start[1]
        far = max(length2(dx, dy), 0.1)
        way = [dx / far * c, dy / far * c, s]
        return physics.ray_houses(self.world, self.start, add(self.start, scale(way, 30.0))) is None

    # -- the bomb

    def fire(self, note: dict) -> None:
        world, squad, gun, rng = self.world, self.squad, self.gun, self.rng
        at = self.point(note["at"], self.known[note["at"]])
        dx, dy, _ = sub(at, self.start)
        far = max(length2(dx, dy), 1.0)
        ux, uy = dx / far, dy / far
        if abs(crewed.off(self.team, atan2(uy, ux))) > gun["arc"] + 0.03:
            return                                          # he has gone out of it since they chose
        out = far * (1 + note["wrong"][0] + gun["spread"] * _draw(rng))
        left = far * (note["wrong"][1] + gun["side"] * _draw(rng))
        for _ in range(12):                                 # no further and no nearer than it can throw
            ex, ey = ux * out - uy * left, uy * out + ux * left
            end = [self.start[0] + ex, self.start[1] + ey]
            found = lay(world, gun, self.start, [*end, world.arena.height(*end)])
            if found is not None:
                break
            out += (far - out) / 3
        else:
            return
        (s, c), size = sin_cos(found[0]), length2(ex, ey)
        shell = physics.launch(world, squad.id, self.kind, self.start, [ex / size * c, ey / size * c, s], "he")
        self.team["rounds"] -= 1
        squad.fired_at = self.t
        self.mind["reload"] = float(gun["reload"])
        self.mind.setdefault("bombs", {})[str(shell.id)] = note["n"]
        self.events.append({"type": "shot", "t": round(self.t, 3), "unit": squad.id, "shell": shell.id,
                            "man": squad.men.index(crewed.gunner(world, squad)) + 1, "ammo": self.kind,
                            "pos": [round(v, 2) for v in shell.pos], "vel": [round(v, 2) for v in shell.vel],
                            "flight": round(found[1], 2)})
