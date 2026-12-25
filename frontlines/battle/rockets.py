"""Heavy weapons of men: rocket launchers and AT rifles (docs/battle-infantry-contracts.md sections 12.11 and 12.12).

``think`` runs ten times a second, after the men have moved. Twice a second a squad picks
the one machine its launchers are for; each gunner then kneels, aims, and fires a real shell
into the physics. Which weapon a squad has follows from its men, and what the weapon does
from its table in the catalog's ``small_arms``: a rocket gets through by its charge, an AT
rifle by its speed (``damage.charged``). Only ``spots`` is about rockets alone, and only
``aims`` about AT rifles, whose gunners choose what part of a machine to hit.

A weapon belongs to a team of two men with the same ``Man.team``: the gunner is the one who
has it in ``Man.gun``. ``foot`` keeps the other beside him. Notes, all plain JSON:

- ``Squad.mind["tank"]``: the target: ``at``, ``since`` when it has been within reach, ``odds``
  that a round fired now hits it and gets through, ``on`` whether that is worth a shot from
  where a gunner is now (``foot`` then has the squad stop and lie down); of AT rifles also ``part``,
  the box to hit;
- ``Squad.mind["shots"]``: whom each round in the air is meant for;
- ``Squad.mind["flash"]``: when it last fired one;
- ``Man.mind["reload"]``: seconds of work left until his weapon is loaded, gone when it is;
- ``Man.mind["lays"]``: ``at`` whom he aims and for how many seconds (``s``) he has;
- ``Man.mind["line"]``: whether he could hit the squad's target from where he is;
- ``Man.mind["shut"]``: until when he knows that a round would strike something else first;
- ``Man.mind["errors"]``: by enemy, how ``wrong`` he judges its range and its motion, the
  ``misses`` seen, and where it was then;
- ``Man.mind["takes"]``: for how many seconds he has been beside his gunner who is down.
"""

from __future__ import annotations

from math import sqrt

from . import damage, foot, physics, sight, smallarms
from .maths import add, axes, cross, length2, scale, sub, to_world, unit
from .model import FIGHTING, Impact, Machine, Man, Squad, World

THINK_S = 0.1
NEVER = -1000.0


# -- what others ask ---------------------------------------------------------------

def heavy(world: World, squad: Squad) -> str | None:
    """The heavy weapon squads of this kind have: its key in ``small_arms``."""
    arms = world.catalog["small_arms"]
    return next((gun for gun in world.squad_specs[squad.spec].kind["men"] if "pen" in arms[gun]), None)


def table(world: World, squad: Squad) -> dict:
    """What that weapon can do."""
    return world.catalog["small_arms"][heavy(world, squad)]


def fill(world: World, squad: Squad) -> None:
    """A new squad has all its rounds, and its men know their teams."""
    if heavy(world, squad) is None:
        return
    squad.rockets = int(table(world, squad)["carries"])
    for number, pair in enumerate(world.squad_specs[squad.spec].kind.get("teams", ())):
        for i in pair:
            squad.men[i].team = number + 1


def mate(squad: Squad, man: Man) -> Man | None:
    """The other man of his team."""
    return next((other for other in squad.men if other is not man and other.team == man.team), None) if man.team else None


def works(world: World, man: Man) -> bool:
    """Whether he is on his feet with a heavy weapon."""
    return man.state != "down" and "pen" in world.catalog["small_arms"][man.gun]


def carries(world: World, squad: Squad) -> bool:
    """Whether the squad has a heavy weapon in use, or one that a man is about to take over, and
    a round for it."""
    if squad.rockets <= 0:
        return False
    arms = world.catalog["small_arms"]
    for man in squad.men:
        if "pen" in arms[man.gun]:
            other = mate(squad, man)
            if man.state != "down" or (other is not None and other.state != "down"):
                return True
    return False


def helps(world: World, squad: Squad, man: Man) -> Man | None:
    """Who loads for a gunner now: the other man of his team, if he is beside him and can."""
    other = mate(squad, man)
    if other is None or other.state == "down" or squad.pinned \
            or length2(other.x - man.x, other.y - man.y) > world.catalog["squads"]["team"]["near"]:
        return None
    return other


def loads(world: World, squad: Squad, man: Man) -> bool:
    """Whether this man is busy loading another's weapon."""
    if not man.team:
        return False
    other = mate(squad, man)
    return other is not None and "reload" in other.mind and works(world, other) and helps(world, squad, other) is man


def odds(world: World, at, target: Machine, kind: str = "rocket") -> float:
    """Rough odds that a round from ``at`` that hits a machine gets through; of an AT rifle, that
    one does harm to the part it is best aimed at."""
    gun = world.catalog["small_arms"][kind]
    if damage.charged(gun, kind):
        return damage.chance_from(world, at, gun, target, kind)
    return max((much for _, _, much in aims(world, at, target, kind)), default=0.0)


def aims(world: World, at, target: Machine, kind: str) -> list[tuple[str, bool, float]]:
    """What a bullet from ``at`` may be aimed at: the box, whether it is a track or wheel, and
    the odds that a hit there gets through or breaks it. Of the running gear only what is
    nearest, and only while the machine can drive."""
    gun, spec = world.catalog["small_arms"][kind], world.spec(target)
    out = [(box, False, damage.chance_from(world, at, gun, target, kind, (box,))) for box in ("hull", "turret")
           if not (box == "hull" and spec.fixed or box == "turret" and target.turret_off)]
    if damage.can_move(target):
        gear = [(length2(centre[0] - at[0], centre[1] - at[1]), name) for name, centre, _, _
                in physics.boxes(world, target) if target.parts.get(name) != "out" and name.startswith(("track_", "wheel_"))]
        if gear:                                            # a boat has none
            out.append((min(gear)[1], True, damage.break_odds(world.catalog, spec, gun, False)))
    return out


def shoots(world: World, squad: Squad) -> bool:
    """Whether the squad has a shot worth taking."""
    return not squad.pinned and squad.mind.get("tank", {}).get("on", False)


def ready(squad: Squad) -> bool:
    """Whether somebody who has a line to the target has a round in his weapon."""
    return any(man.mind.get("line") and "reload" not in man.mind for man in squad.up())


def spots(world: World, side: str) -> list[tuple[str, float, float]]:
    """The enemy rocket squads a side has to fear: those it saw not too long ago and
    thinks are fighting, as ``(id, x, y)`` where they were last seen."""
    out = []
    if world.squads:
        kinds, forget = world.catalog["squads"]["weapons"], world.catalog["small_arms"]["chase"].get("forget_s", 90)
        for uid, entry in world.known[side].items():
            weapon = entry.get("weapon")                    # a battle saved before there were rockets has none
            if weapon is not None and entry["status"] == FIGHTING and world.t - entry["t"] < forget \
                    and "rocket" in kinds[weapon]["men"]:
                out.append((uid, entry["pos"][0], entry["pos"][1]))
    return out


def corrects(world: World, impact: Impact) -> None:
    """A round has struck: if the squad sees that it missed whom it was meant for, its gunners
    judge that one half as wrong from now on."""
    squad = world.squads[impact.shell.by]
    meant = squad.mind.get("shots", {}).pop(str(impact.shell.id), None)
    if meant is None or meant == impact.unit or squad.status != FIGHTING or not foot.sees(world, squad, meant):
        return
    for man in squad.men:
        note = man.mind.get("errors", {}).get(meant)
        if note is not None:
            note["wrong"] = [share / 2 for share in note["wrong"]]
            note["misses"] += 1


def think(world: World, rng) -> list[dict]:
    """Every squad with a heavy weapon looks for a target, and its gunners aim and fire."""
    events: list[dict] = []
    beat = world.tick // 6
    for k, squad in enumerate(world.squads.values()):
        if squad.status == FIGHTING:
            kind = heavy(world, squad)
            if kind is not None:
                _Gunners(world, squad, kind, rng, events).work((beat + k) % 5 == 0)
    return events


# -- laying ------------------------------------------------------------------------

def solve(world: World, kind: str, start: list, at: list, vel, wrong=(0.0, 0.0)) -> tuple[list, list, float, float]:
    """How to hold a weapon that rests at ``start`` to hit a point that moves with ``vel``, as one
    judges it who is ``wrong`` about its range and its motion: the muzzle, the direction, the
    seconds of flight and the metres fallen on the way."""
    from .crew import flight                                # crew asks for ``spots``
    gun, gravity = world.catalog["small_arms"][kind], world.catalog["physics"]["gravity"]
    way, time, drop = unit(sub(at, start)), 0.0, 0.0
    for _ in range(5):                                      # it is slow enough for the angle to count
        mouth = add(start, scale(way, gun["length"]))
        d = sub(add(at, scale(vel, (1 + wrong[1]) * time)), mouth)
        flat = max(0.2, length2(way[0], way[1]))
        time, drop = flight({"velocity": gun["velocity"] * flat, "drag": gun["drag"] / flat}, "",
                            length2(d[0], d[1]) * (1 + wrong[0]), gravity)
        way = unit([d[0], d[1], d[2] + drop])
    return add(start, scale(way, gun["length"])), way, time, drop


def _draw(rng) -> float:
    """A bell-shaped draw with a standard deviation of 1 and no far outliers."""
    return rng.uniform(-1, 1) + rng.uniform(-1, 1) + rng.uniform(-1, 1)


class _Gunners:
    """The heavy weapons of one squad for one tenth of a second."""

    def __init__(self, world: World, squad: Squad, kind: str, rng, events: list):
        self.world, self.squad, self.kind, self.rng, self.events = world, squad, kind, rng, events
        self.gun, self.mind, self.t = world.catalog["small_arms"][kind], squad.mind, world.t

    def work(self, fresh: bool) -> None:
        team = self.world.catalog["squads"]["team"]
        self.take_over(team)
        gunners = [(i, man) for i, man in enumerate(self.squad.men) if works(self.world, man)]
        for _, man in gunners:
            self.load(man, team)
        if not gunners or self.squad.rockets <= 0:
            self.leave_it()
            return
        note = self.mind.get("tank")
        if fresh or (note is not None and self.world.machines[note["at"]].status != FIGHTING):
            self.choose([man for _, man in gunners])
        note = self.mind.get("tank")
        for i, man in gunners:
            self.lay(i, man, note)

    def leave_it(self) -> None:
        self.mind.pop("tank", None)
        for man in self.squad.men:
            for note in ("lays", "line"):
                man.mind.pop(note, None)

    def pace(self, man: Man) -> float:
        """Hurt men take longer, as they shoot less with rifles."""
        return self.world.catalog["small_arms"]["harm"]["hurt"] if man.state == "hurt" else 1.0

    # -- the team

    def take_over(self, team: dict) -> None:
        """Who is beside his gunner when that one is down takes the weapon."""
        for i, man in enumerate(self.squad.men):
            if man.state != "down" or not man.team or "pen" not in self.world.catalog["small_arms"][man.gun]:
                continue
            other = mate(self.squad, man)
            if other is None or other.state == "down":
                continue
            if length2(other.x - man.x, other.y - man.y) > team["near"]:
                other.mind.pop("takes", None)
                continue
            waited = other.mind["takes"] = other.mind.get("takes", 0.0) + THINK_S
            if waited < team["takes_s"] - 1e-9 or self.squad.pinned:
                continue
            other.mind.pop("takes")
            man.gun, other.gun = other.gun, man.gun
            if "reload" in man.mind:                        # it is as far loaded as he left it
                other.mind["reload"] = man.mind.pop("reload")
            for note in ("lays", "line", "shut"):
                man.mind.pop(note, None)
            self.events.append({"type": "takes", "t": round(self.t, 3), "unit": self.squad.id,
                                "man": self.squad.men.index(other) + 1, "from": i + 1, "gun": other.gun,
                                "pos": foot._rounded(self.world, other.x, other.y)})

    def load(self, man: Man, team: dict) -> None:
        if "reload" not in man.mind:
            return
        other = helps(self.world, self.squad, man)
        pace = self.pace(man) / team["alone"] if other is None else min(self.pace(man), self.pace(other))
        man.mind["reload"] -= THINK_S * pace
        if man.mind["reload"] <= 1e-9:
            man.mind.pop("reload")

    # -- the target

    def choose(self, gunners: list[Man]) -> None:
        """The machine its order names, else the one a round is likeliest to stop, closed ones
        before guns; and whether to shoot now or to wait for something better."""
        world, squad, gun, t = self.world, self.squad, self.gun, self.t
        fire = squad.order.get("fire", "free")
        if fire == "hold" or (fire == "return" and t - squad.hit_at >= world.catalog["crew"]["return_s"]):
            self.leave_it()
            return
        old, wanted, found = self.mind.get("tank"), squad.order.get("target"), []
        x, y = squad.at()
        for uid, entry in world.known[squad.side].items():
            if uid not in world.machines or squad.id not in entry["by"]:
                continue
            m = world.machines[uid]
            far = length2(m.pos[0] - x, m.pos[1] - y)
            if m.status != FIGHTING or min(length2(m.pos[0] - man.x, m.pos[1] - man.y) for man in gunners) > gun["reach"]:
                continue
            at = [x, y, world.arena.height(x, y) + 1.0]
            for worth, last, share, part in self.ways(gunners[0], m, at, far):
                ranked = worth * share * (1.5 if old is not None and old["at"] == uid else 1.0)
                found.append((worth < gun["fair"], uid != wanted, last, -ranked, uid, worth, far, part))
        found.sort()
        best = None
        for bare, _, _, _, uid, worth, far, part in found[:3 if damage.charged(gun, self.kind) else 9]:
            m = world.machines[uid]
            lines = [t >= man.mind.get("shut", NEVER) and self.sees(man, m, part) for man in gunners]
            since = old["since"] if old is not None and old["at"] == uid else t
            if best is None or any(lines):
                best = {"at": uid, "since": since, "odds": worth, "on": False}, lines
                if part is not None:
                    best[0]["part"] = part
            if any(lines):
                best[0]["on"] = not bare and not squad.pinned and worth >= self.enough(m, far, since)
                break
        if best is None:
            self.leave_it()
            return
        self.mind["tank"] = best[0]
        for man, line in zip(gunners, best[1]):
            man.mind["line"] = line

    def ways(self, man: Man, m: Machine, at: list, far: float) -> list[tuple[float, int, float, str | None]]:
        """How a machine may be fired at: the odds that a round does harm, how late this comes in the
        order of targets, what the harm is worth, and for an AT rifle the box to aim at. Those put
        cars first, then plates that they get through, guns, and the tracks of other tanks."""
        spec = self.world.spec(m)
        if damage.charged(self.gun, self.kind):
            return [(odds(self.world, at, m, self.kind) * self.hits(man, m, far), int(spec.fixed), 1.0, None)]
        return [(much * self.hits(man, m, far, part), 0 if spec.wheels else 2 if spec.fixed else 3 if gear else 1,
                 0.5 if gear else 1.0, part) for part, gear, much in aims(self.world, at, m, self.kind)]

    def enough(self, m: Machine, far: float, since: float) -> float:
        """The odds for which a shot is worth being seen: good ones, or fair ones when it gets no
        better: the target drives away, just stands there, or has found them."""
        squad, x, y = self.squad, *self.squad.at()
        away = (m.vel[0] * (m.pos[0] - x) + m.vel[1] * (m.pos[1] - y)) / max(far, 1.0)
        found = self.t - squad.hit_at < self.world.catalog["crew"]["return_s"] or far < foot.shown(self.world, squad)
        return self.gun["fair" if found or away > 0.5 or self.t - since > self.gun["wait_s"] else "good"]

    def hits(self, man: Man, m: Machine, far: float, part: str | None = None) -> float:
        """Roughly how likely a round is to hit, as the gunner knows it: the machine, or one box of it."""
        gun, spec = self.gun, self.world.spec(m)
        dx, dy = (m.pos[0] - man.x) / max(far, 0.1), (m.pos[1] - man.y) / max(far, 0.1)
        f = axes(m.rot)[0]
        along = min(1.0, abs(f[0] * dx + f[1] * dy))
        length, width, height = spec.half
        wide, tall = width * along + length * sqrt(1 - along * along), height + spec.turret_half[2]
        if spec.fixed:
            wide, tall = spec.turret_half[1], spec.turret_half[2]
        if part is not None:
            _, _, frame, half = next(box for box in physics.boxes(self.world, m) if box[0] == part)
            wide, tall = abs(frame[0][0] * dy - frame[0][1] * dx) * half[0] + abs(frame[1][0] * dy - frame[1][1] * dx) * half[1], \
                half[2]
        time = far / gun["velocity"]
        sure = 1.0
        for _ in range(min(6, man.mind.get("errors", {}).get(m.id, {}).get("misses", 0))):
            sure /= 2
        up = self.world.catalog["physics"]["gravity"] * time * time * gun["range_error"] * sure
        side = abs(m.vel[1] * dx - m.vel[0] * dy) * time * gun["lead_error"] * sure
        own = gun["spread"] * far
        own = own * own + 1e-9
        return min(1.0, 0.8 * tall / sqrt(up * up + own)) * min(1.0, 0.8 * wide / sqrt(side * side + own))

    def eye(self, man: Man) -> list[float]:
        """Where a man who kneels has the sights of his weapon."""
        return foot.eyes_of(self.world, man, foot.firing(self.world, man))

    def marks(self, m: Machine, part: str | None = None) -> list[list[float]]:
        """What to aim at: the middle of what shows, or its turret when only that does. An AT
        rifle has its point of aim."""
        if part is not None:
            return [centre for name, centre, _, _ in physics.boxes(self.world, m) if name == part]
        spec, frame = self.world.spec(m), axes(m.rot)
        top = add(m.pos, to_world(frame, spec.turret_at))
        if spec.fixed:
            return [top]
        hull = add(m.pos, scale(frame[2], spec.hull["hull_up"]))
        return [hull] if m.turret_off else [scale(add(hull, top), 0.5), top]

    def sees(self, man: Man, m: Machine, part: str | None = None) -> bool:
        """Whether he has a free line to it from here, if he kneels, and it is within reach."""
        eye = self.eye(man)
        return length2(m.pos[0] - man.x, m.pos[1] - man.y) <= self.gun["reach"] \
            and any(sight.clear_line(self.world, eye, mark, (m.id,)) for mark in self.marks(m, part))

    # -- aiming and firing

    def lay(self, i: int, man: Man, note: dict | None) -> None:
        """Aim, for as long as he is still and the shot is worth it, and fire. He can aim while
        his mate is still loading."""
        if note is None or not note["on"] or self.squad.pinned or not man.mind.get("line") or man.pose != foot.firing(self.world, man) \
                or not foot.can_fire(man):
            man.mind.pop("lays", None)
            return
        lays = man.mind.get("lays")
        if lays is None or lays["at"] != note["at"]:
            lays = man.mind["lays"] = {"at": note["at"], "s": 0.0}
        lays["s"] += THINK_S * self.pace(man)
        if lays["s"] < self.gun["aim_s"] - 1e-9 or "reload" in man.mind or self.squad.rockets <= 0:
            return
        m = self.world.machines[note["at"]]
        shot = self.free(man, m, note.get("part"))
        if shot is None:
            man.mind.update(line=False, shut=self.t + self.world.catalog["crew"]["blocked_s"])
            man.mind.pop("lays")
            return
        self.fire(i, man, m, shot)

    def free(self, man: Man, m: Machine, part: str | None = None) -> list | None:
        """The part of a target that a round reaches which flies as it should, a little low even:
        past the ground, houses, wrecks and the own side. None if there is none. Another enemy in
        the way of a rocket will do as well, but not of a bullet with its own point of aim."""
        world, gun, start = self.world, self.gun, self.eye(man)
        reach = gun["he"]["blast"] * world.catalog["small_arms"]["burst"]["reach"] if "he" in gun else 0.0
        if not self.sees(man, m, part) or any(length2(own.x - m.pos[0], own.y - m.pos[1]) < reach
                                              for squad in world.squads_of(self.squad.side) for own in squad.up()):
            return None
        for mark in self.marks(m, part):
            if not sight.clear_line(world, start, mark, (m.id,)):
                continue
            mouth, _, time, _ = solve(world, self.kind, start, mark, m.vel)
            end = add(mark, scale(m.vel, time))
            if smallarms.own_men_between(world, self.squad.side, "", start, end) or self.friend_near(mouth, end):
                continue
            d, before, met = sub(end, mouth), start, None
            fall = world.catalog["physics"]["gravity"] * time * time / 2
            low = 2 * gun["spread"] * length2(d[0], d[1])
            pieces = 2 + int(length2(d[0], d[1]) / 15)
            for k in range(pieces):
                share = k / (pieces - 1)
                here = add(mouth, scale(d, share))
                here[2] += (fall - low) * share * (1 - share)
                met = physics.first_hit(world, before, here, (m.id,), "he" not in gun, k == 0)     # it may itself be on the move
                if met is not None:
                    break
                before = here
            foe = world.machines.get(met[2]) if met is not None and met[1] == "machine" else None
            if met is not None and part is not None:        # not the plate he has chosen
                continue
            if met is None or (foe is not None and foe.side != self.squad.side and foe.status == FIGHTING):
                return mark
        return None

    def friend_near(self, start, end) -> bool:
        """Whether a machine of the own side is close to the way there, or beside its end."""
        d = sub(end, start)
        square = max(d[0] * d[0] + d[1] * d[1], 1.0)
        for m in self.world.fighting(self.squad.side):
            x, y = m.pos[0] - start[0], m.pos[1] - start[1]
            t = (x * d[0] + y * d[1]) / square
            if 0 < t < 1.05 and length2(x - d[0] * t, y - d[1] * t) < 4:
                return True
        return False

    def judged(self, man: Man, m: Machine) -> list[float]:
        """His mistakes about a target: drawn when he first fires at it, and again when it has
        gone somewhere else."""
        errors = man.mind.setdefault("errors", {})
        note = errors.get(m.id)
        if note is None or length2(note["x"] - m.pos[0], note["y"] - m.pos[1]) > self.world.catalog["gunnery"]["afresh"]:
            wrong = [self.gun["range_error"] * _draw(self.rng), self.gun["lead_error"] * _draw(self.rng)]
            note = errors[m.id] = {"wrong": wrong, "misses": 0, "x": m.pos[0], "y": m.pos[1]}
        return note["wrong"]

    def fire(self, i: int, man: Man, m: Machine, mark: list) -> None:
        squad, gun, rng = self.squad, self.gun, self.rng
        mouth, way, _, _ = solve(self.world, self.kind, self.eye(man), mark, m.vel, self.judged(man, m))
        side = unit(cross([0.0, 0.0, 1.0], way))
        up = cross(way, side)
        way = unit(add(way, add(scale(side, gun["spread"] * _draw(rng)), scale(up, gun["spread"] * _draw(rng)))))
        shell = physics.launch(self.world, squad.id, self.kind, mouth, way)
        squad.rockets -= 1
        squad.fired_at = self.t
        if "flash" in gun:
            self.mind["flash"] = self.t
        man.mind["lays"]["s"] = 0.0
        if squad.rockets > 0:
            man.mind["reload"] = float(gun["reload"])
        self.mind.setdefault("shots", {})[str(shell.id)] = m.id
        self.events.append({"type": "shot", "t": round(self.t, 3), "unit": squad.id, "shell": shell.id, "man": i + 1,
                            "ammo": self.kind, "pos": [round(v, 2) for v in shell.pos],
                            "vel": [round(v, 2) for v in shell.vel]})
