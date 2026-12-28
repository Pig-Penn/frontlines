"""The men inside (docs/battle-contracts.md section 7): they drive where they are
sent, choose what to shoot at, lay the gun, load and fire.

``think`` runs ten times a second and only sets a machine's controls, fires its
gun and counts its rounds. A crew acts on what its side knows and on what it
can see itself. Its notes are in ``Machine.mind``, all plain JSON:

- ``nav``: the way it is driving: ``goal``, ``route``, when it was planned
  (``t``), how often it got stuck (``tries``) and where (``bad``), until when it
  backs off (``back``), and ``done`` once it is there or has given up; a car's
  turn in legs is in ``turn``;
- ``scout``: what a scout is at: ``mode`` (``go`` or ``hide``), since when (``t``);
- ``mark``: where and when it last made headway;
- ``aim``: what the gun is on: ``at`` (the enemy), ``part`` of it to aim at,
  ``odds`` that a shot now does harm, ``clear`` when nothing is in the way;
- ``errors``: by enemy, ``wrong``: how far off its range, its motion and the lay
  to the left and upwards are judged, ``misses`` seen, and where it was then;
- ``shots``: whom each shell in the air is meant for;
- ``blocked``: an enemy that something hidden stands before, and until when;
- ``struck``: when it was hit lately; ``away``: where it falls back to from fire it
  cannot answer;
- ``next`` round to load, ``under`` fire since, ``halt`` since, ``go`` on until
  then before the next halt, ``turning``.

And only in battles with infantry:

- ``men``: the squad the gunner is on, when no machine is worth a shell: ``at``, ``with``
  (``mg`` or ``he``), ``clear``, ``spot`` where to aim, ``far``, when it was last ``seen`` and
  ``since`` when he is on it, ``on``: how well the machine gun is firing at it, 0 if not;
- ``swapped``: when it last wanted HE for men; ``paused``: for which squad it stopped on
  its way somewhere, and when; ``nearer``: how often it went closer to a squad it was sent
  at because it did not see them, the ground was in the way or its fire did too little,
  ``stood``: since when it stands and fires at that one; ``duck``: until when
  small arms fire keeps heads down.

And only once there are rockets (contracts 12.11):

- ``rocket``: the last one that flew at it or close by: ``t``, and ``x``, ``y`` where it may have
  come from; ``fled``: when it last looked for ground out of reach of rockets or of
  other fire; ``nav["feared"]``:
  the rocket squads its way was planned round, by id, and where they were;
- ``later``: a ``men`` that waits until there is no machine to shoot at: rockets it has not seen for a while;
- ``hunt``: the rocket squad it was sent at: where that is (``x``, ``y``), the ``goal`` to fire at it
  from, on which sides of it that was so far (``tried``, bearings from the squad), and ``t``: since when it
  stands there without seeing it.

``mind["still"]`` belongs to the physics.
"""

from __future__ import annotations

from math import sqrt

from . import flak, foot, physics, rockets, route, water, works
from .damage import can_move, can_shoot, chance, plate_odds, wheels_out
from .maths import (HALF_PI, PI, add, atan2, axes, cos, cross, dot, length2, norm, scale, sin_cos, sub,
                    to_body, to_world, unit, wrap)
from .model import FIGHTING, SIDES, Impact, Machine, World
from .sight import clear_line, over_ground, shown
from .smallarms import ducks, own_men_between, still_there

THINK_S = 0.1
NEVER = -1000.0
EXACT = (0.0, 0.0, 0.0, 0.0)


def think(world: World, rng) -> list[dict]:
    """Every crew looks at its orders, its surroundings and its gun."""
    from . import helm                                      # which builds on _Crew
    events: list[dict] = []
    around = {"a": _standing(world, "a"), "b": _standing(world, "b")}
    fear: dict[str, list] = {side: rockets.spots(world, side) if world.squads else [] for side in SIDES}
    if world.squads:
        _passing(world)
    beat = world.tick // 6
    for i, m in enumerate(list(world.machines.values())):   # (a boat may put a car ashore)
        if m.status == FIGHTING:
            kind = helm.Skipper if m.id in world.boats else _Crew
            kind(world, m, around[m.side], rng, events, fear[m.side]).work((beat + i) % 5 == 0)
    return events


def new_order(m: Machine, order: dict, world: World | None = None) -> None:
    """The crew takes a new order. The same one again leaves it at what it is
    doing, unless it had given up. On a coast ``world`` says where the water is."""
    if world is not None and world.arena.sea is not None and "to" in order:
        from . import helm
        if m.id not in world.boats:
            order["to"] = [*water.ashore(world.arena, *order["to"], world.catalog["sea"]["wade"])]
        elif order["action"] not in ("attack", "land"):     # these two are about places on land
            order["to"] = helm.berth(world, m, order["to"])
    nav = m.mind.get("nav")
    if m.order == order and nav is not None and not nav.get("stuck"):
        return
    m.order = order
    for note in ("nav", "mark", "halt", "go", "turning", "away", "scout", "nearer", "stood", "hunt", "fled"):
        m.mind.pop(note, None)


def splash(world: World, impact: Impact) -> None:
    """What crews make of a shell's end: whoever it was meant for or landed
    beside is under fire, and the gunner corrects a miss that he saw."""
    shell = impact.shell
    shooter = world.unit(shell.by)
    near = world.catalog["crew"]["near_miss"]
    for m in world.machines.values():
        if m.status == FIGHTING and m.side != shooter.side and (
                m.id == impact.unit or norm(sub(m.pos, impact.pos)) < near):
            m.mind["under"] = world.t
    if shell.by in world.squads:
        if world.squads[shell.by].team is not None:
            from . import mortars                           # which builds on those who come after this
            mortars.corrects(world, impact)
            return
        rockets.corrects(world, impact)
        return
    meant = shooter.mind.get("shots", {}).pop(str(shell.id), None)
    if meant is None and shell.by in world.boats and world.boats[shell.by].aft is not None:
        shooter = world.boats[shell.by].aft                 # its second gun has a gunner of its own
        meant = shooter.mind.get("shots", {}).pop(str(shell.id), None)
    if meant is None or meant == impact.unit:
        return
    note = shooter.mind.get("errors", {}).get(meant)
    entry = world.known[shooter.side].get(meant)
    if note is not None and entry is not None and entry["seen"]:
        note["wrong"] = [share / 2 for share in note["wrong"]]
        note["misses"] += 1


def _passing(world: World) -> None:
    """Crews note a rocket that flies at them or close by. It leaves a trail: they know the
    way it came, not how far."""
    near = world.catalog["crew"]["near_miss"]
    for shell in world.shells:
        if shell.ammo != "rocket":
            continue
        side, back = world.unit(shell.by).side, world.catalog["small_arms"]["chase"]["fear"] / 2
        for m in world.machines.values():
            if m.status == FIGHTING and m.side != side and norm(sub(m.pos, shell.pos)) < near:
                way = unit(shell.vel)
                m.mind["rocket"] = {"t": world.t, "x": m.pos[0] - back * way[0], "y": m.pos[1] - back * way[1]}


def _standing(world: World, side: str) -> list[tuple]:
    """Every machine this side has to drive round, as far as it knows:
    ``(id, x, y, vx, vy, reach)``."""
    out = []
    for m in world.machines.values():
        if m.side == side:
            pos, vel = m.pos, m.vel
        else:
            entry = world.known[side].get(m.id)
            if entry is None or (entry["status"] == FIGHTING and not entry["seen"]):
                continue
            pos, vel = entry["pos"], entry["vel"]
        out.append((m.id, pos[0], pos[1], vel[0], vel[1], world.spec(m).half[1] + 1.0))
    return out


# -- a shell's way ------------------------------------------------------------------

def flight(gun: dict, ammo: str, far: float, gravity: float) -> tuple[float, float]:
    """Seconds to ``far`` metres and metres fallen by then, drag included: the
    exact flat-fire solution, as series good to a millimetre at any range here."""
    speed = gun["he"]["velocity"] if ammo == "he" else gun["velocity"]
    y = gun["drag"] * far
    z = 2 * y
    time = far / speed * (1 + y / 2 * (1 + y / 3 * (1 + y / 4 * (1 + y / 5 * (1 + y / 6)))))
    bend = 1 + z / 3 * (1 + z / 4 * (1 + z / 5 * (1 + z / 6 * (1 + z / 7 * (1 + z / 8)))))
    return time, gravity * far * far / (2 * speed * speed) * bend


class _Crew:
    """One machine's crew for one tenth of a second."""

    def __init__(self, world: World, m: Machine, around: list, rng, events: list, spots=()):
        self.world, self.m, self.around, self.rng, self.events = world, m, around, rng, events
        self.spec = world.spec(m)
        self.car = "axles" in self.spec.hull
        self.rule, self.gunnery = world.catalog["crew"], world.catalog["gunnery"]
        self.gravity = world.catalog["physics"]["gravity"]
        self.known = world.known[m.side]
        self.frame = axes(m.rot)
        self.yaw = atan2(self.frame[0][1], self.frame[0][0])
        self.speed = length2(m.vel[0], m.vel[1])
        self.t = world.t
        self.rockets = list(spots)          # (id, x, y) of the enemies with rockets it has to fear
        note = m.mind.get("rocket")
        if note is not None:
            if self.t - note["t"] > world.catalog["small_arms"]["chase"]["search_s"]:
                m.mind.pop("rocket")
            elif self.feared(note["x"], note["y"]) is None:     # nobody knows who fired it
                self.rockets.append(("", note["x"], note["y"]))

    def feared(self, x: float, y: float, skip: str | None = None, more: float = 0.0) \
            -> tuple[float, str, float, float] | None:
        """The nearest known enemy with rockets that reach to a place, or to within ``more``
        metres of it, but for ``skip``: ``(metres, id, x, y)``."""
        if not self.rockets:
            return None
        near = [(length2(sx - x, sy - y), uid, sx, sy) for uid, sx, sy in self.rockets if uid != skip]
        found = min(near, default=None)
        return found if found is not None \
            and found[0] < self.world.catalog["small_arms"]["chase"]["fear"] + more else None

    def at_hand(self, uid: str) -> bool:
        """Whether this is a squad with rockets that reach to here."""
        fear = self.world.catalog["small_arms"]["chase"]["fear"] if self.rockets else 0.0
        return any(spot[0] == uid and length2(spot[1] - self.m.pos[0], spot[2] - self.m.pos[1]) < fear
                   for spot in self.rockets)

    def has_rockets(self, uid: str) -> bool:
        kind = self.known.get(uid, {}).get("weapon")
        return kind is not None and "rocket" in self.world.catalog["squads"]["weapons"][kind]["men"]

    def tell(self, type_: str) -> None:
        self.events.append({"type": type_, "t": round(self.t, 3), "unit": self.m.id,
                            "pos": [round(v, 2) for v in self.m.pos]})

    def pace(self, seat: str) -> float:
        """How fast this seat's job gets done: 1, less when hurt, 0 when nobody does it."""
        m = self.m
        if m.crew.get(seat, "lost") == "lost" or (m.swap and seat in (m.swap["seat"], m.swap["from"])):
            return 0.0
        own = 1.0 if m.crew[seat] == "ok" else self.rule["hurt"]
        if self.world.squads and seat != "driver" and ducks(self.world, m):
            own *= self.world.catalog["small_arms"]["duck"]["pace"]
        return own

    def work(self, fresh: bool) -> None:
        """``fresh`` is when the gunner takes another look at all there is to shoot at."""
        gunner = self.pace("gunner" if "gunner" in self.m.crew else "commander")
        self.load(gunner)
        if self.world.planes and self.spec.turret.get("sky") and flak.engage(self, gunner):
            self.move()
            return
        self.look(fresh, gunner)
        self.move()
        self.lay(gunner)

    # -- loading

    def load(self, gunner: float) -> None:
        m = self.m
        if m.loaded is not None:
            return
        loader = self.pace("loader")
        m.reload = max(0.0, m.reload - THINK_S * (loader if loader > 0 else gunner / 2))
        if m.reload > 1e-9:
            return
        kind = m.mind.pop("next", self.spec.usual)
        if m.ammo[kind] <= 0:
            kind = "he" if kind == "ap" else "ap"
        if m.ammo[kind] > 0:
            m.ammo[kind] -= 1
            m.loaded = kind

    def best_round(self, foe: Machine) -> tuple[str, float]:
        """The round to use on an enemy and its odds of doing harm. HE for a gun
        behind a shield, and for the tracks when nothing gets through."""
        m = self.m
        if self.world.spec(foe).fixed:
            kind, odds = "he", 0.9
        else:
            ap, he = chance(self.world, m, foe, "ap"), chance(self.world, m, foe, "he")
            kind, odds = ("he", he) if he > ap or ap < 0.03 or (he > 0.5 and foe.id in self.world.boats) else ("ap", ap)
        if m.ammo[kind] <= 0 and m.loaded != kind:
            kind = "he" if kind == "ap" else "ap"
            odds = chance(self.world, m, foe, kind)
        return kind, odds

    # -- whom to shoot at

    def look(self, fresh: bool, gunner: float) -> None:
        aim = self.m.mind.get("aim")
        if aim is not None:
            foe = self.world.machines[aim["at"]]
            if foe.status != FIGHTING or not self.sees(foe):
                self.m.mind.pop("aim")
        if gunner == 0 or not can_shoot(self.m):
            self.m.mind.pop("aim", None)
        elif fresh:
            self.choose()
        if self.world.squads:
            self.look_for_men(fresh, gunner)

    def sees(self, foe: Machine) -> bool:
        entry = self.known.get(foe.id)
        return entry is not None and self.m.id in entry["by"]

    def choose(self) -> None:
        """The ordered target if it can be hit and hurt, else the most dangerous one."""
        m, world = self.m, self.world
        old, wanted = m.mind.get("aim"), m.order.get("target")
        found = []
        blocked, until = m.mind.get("blocked", ("", NEVER))
        for foe in world.machines.values():
            if foe.side == m.side or foe.status != FIGHTING or not self.sees(foe):
                continue
            far = norm(sub(foe.pos, m.pos))
            kind, through = self.best_round(foe)
            threat = chance(world, foe, m, "ap")
            worth = (0.05 + through) * (0.3 + threat) / (1 + far / self.gunnery["far"])
            turn = atan2(foe.pos[1] - m.pos[1], foe.pos[0] - m.pos[0]) - self.yaw - m.turret
            worth /= 1 + abs(wrap(turn)) / self.comes_round() / 5               # seconds to come round
            if old is not None and old["at"] == foe.id and old["clear"]:
                worth *= self.rule["arc_keep"] if self.spec.casemate else 2     # its own turning changes who is a threat
            if foe.id in world.boats and m.id not in world.boats and "hold" not in world.spec(foe).hull["boat"]:       # on land they have nearer cares
                worth *= world.catalog["sea"]["helm"]["ashore"]
            if wanted == foe.id and through > 0.1:
                worth += 10
            found.append((worth, foe.id, kind, through, far))
        found.sort(key=lambda entry: (-entry[0], entry[1]))
        best = None
        for _, uid, kind, through, far in found:
            if uid == blocked and self.t < until:
                continue
            foe = world.machines[uid]
            for part in (("turret", "hull") if world.spec(foe).fixed else ("hull", "turret")):
                if part == "turret" and foe.turret_off:
                    continue
                if self.can_reach(foe, part, m.loaded or kind):
                    odds = through * self.hit_odds(foe, part, far, m.loaded or kind)
                    best = {"at": uid, "part": part, "odds": odds, "clear": True, "kind": kind}
                    break
            if best is not None:
                break
        if best is None and found:                      # nothing to be done from here: watch it
            best = {"at": found[0][1], "part": "turret", "odds": 0.0, "clear": False, "kind": found[0][2]}
        if best is None:
            m.mind.pop("aim", None)
            return
        best["since"] = old["since"] if old is not None and old["at"] == best["at"] else self.t
        m.mind["aim"] = best
        if m.loaded is None and m.reload > 0.7 * self.spec.gun["reload"]:
            m.mind["next"] = best["kind"]

    # -- infantry

    def look_for_men(self, fresh: bool, gunner: float) -> None:
        """With no machine worth a shell the gunner takes a squad that he sees; one with rockets that
        reach to here before any machine, while it is a threat and not only a place to fire at."""
        m, mind, rule = self.m, self.m.mind, self.world.catalog["small_arms"]
        men, aim = mind.get("men"), mind.get("aim")
        if men is not None and (gunner == 0 or self.known[men["at"]]["status"] != FIGHTING):
            mind.pop("men")
            men = None
        if gunner == 0 or not fresh:
            return
        best, men = None, men or mind.pop("later", None)
        if aim is None or not (m.order.get("target") == aim["at"]
                               or (aim["clear"] and aim["odds"] >= rule["chase"]["worth_shell"])):
            best = self.choose_men(men)
        elif self.feared(m.pos[0], m.pos[1]) is not None:
            best = self.choose_men(men)
            if best is not None and not (self.at_hand(best["at"]) and self.pressing(best["at"])):
                if self.at_hand(best["at"]):
                    mind["later"] = best                    # the machine first, then their place again
                best = None
        if best is not None and (aim is None or best["clear"]):
            mind.pop("aim", None)
            mind["men"] = best
            if best["with"] == "he":
                mind["swapped"] = self.t
                if m.loaded is None:
                    mind["next"] = "he"
                elif m.loaded == "ap":
                    self.unload("he")
            return
        mind.pop("men", None)
        if m.loaded == "he" and self.spec.usual == "ap" and aim is None and self.t - mind.get("swapped", self.t) > rule["he"]["swap_s"]:
            mind.pop("swapped")                             # they are gone: ready for tanks again
            if m.ammo["ap"] > 0:
                self.unload("ap")

    def pressing(self, uid: str) -> bool:
        """Whether a rocket squad was seen just now, or a rocket came just now."""
        last = max(self.known[uid]["t"], self.m.mind.get("rocket", {}).get("t", NEVER))
        return self.t - last <= self.world.catalog["small_arms"]["keep_s"]

    def choose_men(self, old: dict | None) -> dict | None:
        """The squad to fire at: the one it was sent for, else one that is near and can be
        hit. Fire goes on for a while at where one went out of sight."""
        world, m, rule = self.world, self.m, self.world.catalog["small_arms"]
        root, best = add(m.pos, to_world(self.frame, self.spec.turret_at)), None
        for squad in world.squads.values():
            entry = self.known.get(squad.id)
            if squad.side == m.side or entry is None or entry["status"] != FIGHTING:    # as far as they know
                continue
            same = old is not None and old["at"] == squad.id
            sees = m.id in entry["by"]
            seen, keep, near = self.t if sees else old["seen"] if same else NEVER, rule["keep_s"], False
            rocketeers = self.has_rockets(squad.id)
            if rocketeers:
                keep, near = rule["chase"]["search_s"], self.at_hand(squad.id)
                hunt = m.mind.get("hunt")
                if hunt is not None and m.order.get("target") == squad.id:
                    # sent for them: so long from every side, and all the time until they are forgotten
                    seen = max(seen, hunt.get("t", NEVER))
                    if ("t" in hunt or len(hunt["tried"]) > 1) and self.t - entry["t"] < rule["chase"]["forget_s"]:
                        seen = self.t
                if near and "rocket" in m.mind:             # others saw where it came from
                    seen = max(seen, entry["t"])
            if world.works and m.order.get("target") == squad.id and self.t - entry["t"] < 60:
                part = works.inside(world, entry["pos"][0], entry["pos"][1])
                if part is not None and part.kind == "bunker":      # it shows nobody, and is where they are
                    seen = self.t
            if self.t - seen > keep or not (rocketeers or still_there(world, squad.id, entry)):
                continue
            x, y = entry["pos"][0], entry["pos"][1]
            far = length2(x - m.pos[0], y - m.pos[1])
            worth = 1 / (1 + far / rule["turret_mg"]["good"])
            worth /= 1 + abs(wrap(atan2(y - m.pos[1], x - m.pos[0]) - self.yaw - m.turret)) \
                / self.comes_round() / 5
            worth *= 2 if same and old["clear"] else 1
            marks = [[x, y, entry["pos"][2] + 0.5], *(foot.points(world, squad) if sees else ())]
            with_, spot = self.means(squad.id, root, marks, far)
            worth += (10 if m.order.get("target") == squad.id else 0) - (20 if with_ is None else 0) + (15 if near else 0)
            if best is None or worth > best[0]:
                best = (worth, {"at": squad.id, "with": with_ or "mg", "clear": with_ is not None, "spot": spot,
                                "far": far, "seen": seen, "since": old["since"] if same else self.t, "on": 0.0})
        return None if best is None else best[1]

    def means(self, uid: str, root: list, marks: list, far: float) -> tuple[str | None, list]:
        """What to fire at men with, None if nothing gets there, and at which of ``marks``."""
        world, m, rule = self.world, self.m, self.world.catalog["small_arms"]
        he, own = rule["he"], self.spec.gun["he"]["blast"]
        mg = shell = None
        if self.spec.mg and far < rule["turret_mg"]["reach"]:
            mg = next((p for p in marks if clear_line(world, root, p) and self.turns_to(p)), None)
            if mg is not None and own_men_between(world, m.side, "", root, mg):
                mg = None
        full = self.spec.ammo["he"]
        blocked, until = m.mind.get("blocked", ("", NEVER))
        if own >= he["blast"] and far > he["nearest"] and can_shoot(m) and not (uid == blocked and self.t < until) \
                and m.ammo["he"] + (m.loaded == "he") > he["keep" if self.spec.mg else "keep_fixed"] * full \
                and (self.spec.fixed or ((self.speed < 2 if self.spec.mg else self.stops_for(uid))
                                         and (m.loaded == "he" or not self.tanks_about()))):
            shell = next((p for p in marks if self.reaches(p, EXACT, "he")
                          and not self.own_men_near(p, own * rule["burst"]["reach"])), None)
        if mg is not None and m.loaded == "ap" and self.at_hand(uid):
            return "mg", mg                                 # no time to change the round
        if shell is not None and (mg is None or far > rule["turret_mg"]["good"]
                                  or foot.cover(world, shell[0], shell[1], root) >= he["cover"]):
            return "he", shell
        return ("mg", mg) if mg is not None else (None, marks[0])

    def turns_to(self, at) -> bool:
        """Whether the turret, or with a jammed or none the hull, can be turned to a place."""
        off = atan2(at[1] - self.m.pos[1], at[0] - self.m.pos[0]) - self.yaw - self.m.turret
        if self.spec.casemate:
            return abs(wrap(off + self.m.turret)) <= self.spec.turret["arc"] or self.swings()
        return self.m.parts.get("ring") != "out" or abs(wrap(off)) < 0.05 \
            or (not self.car and self.pace("driver") > 0 and can_move(self.m))

    def swings(self) -> bool:
        """Whether the driver can bring a gun without a turret round with the hull: not while he
        is on his way somewhere, unless he attacks and may stop for it."""
        return self.spec.casemate and not self.car and self.pace("driver") > 0 and can_move(self.m) \
            and (self.m.drive == 0 or self.m.order["action"] == "attack")

    def stops_for(self, uid: str) -> bool:
        """Whether a crew without a machine gun takes a squad: on its way somewhere else only with HE in
        the gun, because the pause there is too short to load it, lay and fire."""
        m = self.m
        return m.loaded == "he" or m.order["action"] == "hold" or m.order.get("target") == uid or m.mind.get("nav", {}).get("done", False)

    def comes_round(self) -> float:
        """How fast the gun is turned to a new target, in radians a second."""
        return self.world.catalog["physics"]["turn_rate"] if self.spec.casemate else self.spec.turret["traverse"]

    def tanks_about(self) -> bool:
        """Whether an enemy machine was in sight lately: then the shell for it stays loaded."""
        return any(uid in self.world.machines and entry["status"] == FIGHTING
                   and self.t - entry["t"] < self.rule["alarm_s"] for uid, entry in self.known.items())

    def own_men_near(self, spot, reach: float) -> bool:
        return any(length2(man.x - spot[0], man.y - spot[1]) < reach
                   for squad in self.world.squads_of(self.m.side) for man in squad.up())

    def unload(self, kind: str) -> None:
        """Take the round out and load another kind."""
        m = self.m
        m.ammo[m.loaded] += 1
        m.loaded, m.reload, m.mind["next"] = None, float(self.spec.gun["reload"]), kind

    def lay_on_men(self, gunner: float, men: dict) -> None:
        """Lay on a squad. While the gun is loaded with HE for it the machine gun is
        silent; while it is being loaded, the machine gun fires."""
        m, rule = self.m, self.world.catalog["small_arms"]
        gun, he = rule["turret_mg"], men["with"] == "he"
        spot = [men["spot"][0], men["spot"][1], self.world.arena.height(men["spot"][0], men["spot"][1])]
        if self.world.works:
            spot = works.mark(self.world, spot, m.pos)
        wrong = [rule["he"]["care"] * off for off in self.judged(men["at"], men["spot"])] if he else EXACT
        m.want_turret, m.want_gun, way, far = self.solve(spot, EXACT, "he", wrong)
        m.want_turret -= m.spin[2] * THINK_S
        at, barrel = physics.muzzle(self.world, m)
        off = norm(sub(barrel, way))
        m.aim = min(1.0, m.aim + THINK_S / self.spec.gun["aim_s"] * gunner) if off < 0.02 and self.steady() else 0.0
        men["on"], waited = 0.0, (self.t - men["since"]) * gunner
        if not men["clear"] or not self.may_fire():
            return
        if not he or m.loaded != "he":
            if self.spec.mg and waited >= gun["react_s"] and men["far"] < gun["reach"] \
                    and abs(wrap(m.want_turret - m.turret)) < gun["lines_up"]:
                men["on"] = gunner * (1 - (1 - gun["moving"]) * min(1.0, self.speed / 5)) * self.about(men["at"])
            return
        if self.speed >= 2 and not self.spec.mg:
            return                                          # it was chosen on the way: stop first
        spread = self.spread()
        if waited < self.gunnery["react_s"] or off * far > rule["he"]["off"] \
                or (m.aim < 1 and spread * far > rule["he"]["off"]):
            return
        if not self.lands(at, spot) or self.own_men_near(men["spot"], self.spec.gun["he"]["blast"]):
            m.mind["blocked"] = [men["at"], self.t + self.rule["blocked_s"]]
            men["clear"] = False
            return
        self.fire("he", barrel, spread, men["at"])

    def about(self, uid: str) -> float:
        """How much of the fire at where a squad was last seen goes to where it is now."""
        if not self.has_rockets(uid) or still_there(self.world, uid, self.known[uid]):
            return 1.0
        x, y = self.world.squads[uid].at()
        off = 15 / max(15.0, length2(x - self.known[uid]["pos"][0], y - self.known[uid]["pos"][1]))
        return off * off

    def lands(self, at, spot) -> bool:
        """Whether a shell that flies as it should gets to a place on the ground."""
        end = [spot[0], spot[1], spot[2] + 0.5]
        met, where = self.meets(at, end, "he")
        return (met is None or met[1] != "machine" and norm(sub(where, spot)) < self.spec.gun["he"]["blast"]) \
            and not self.friend_near(at, end)

    def spot(self, foe: Machine, part: str) -> list[float]:
        spec = self.world.spec(foe)
        frame = axes(foe.rot)
        if part == "turret":
            return add(foe.pos, to_world(frame, spec.turret_at))
        if foe.id in self.world.boats:                      # what there is of it above the water
            return add(foe.pos, scale(frame[2], (spec.hull["hull_up"] + spec.half[2]) / 2))
        return add(foe.pos, scale(frame[2], spec.hull["hull_up"]))

    def can_reach(self, foe: Machine, part: str, kind: str) -> bool:
        """Whether the gun can be laid on a part of an enemy with nothing in the way."""
        return self.reaches(self.spot(foe, part), foe.vel, kind)

    def reaches(self, at: list, vel, kind: str) -> bool:
        turret = self.spec.turret
        side, gun, _, far = self.solve(at, vel, kind, EXACT)
        low, high = turret["elevation"]
        if not low <= gun <= high or (turret["arc"] < 3.14 and abs(side) > turret["arc"] and not self.swings()):
            return False
        if flak.blind(self.spec, side, gun):            # its own cab is in the way
            return False
        if self.m.parts.get("ring") == "out" and abs(wrap(side - self.m.turret)) > 0.002 \
                and (self.pace("driver") == 0 or not can_move(self.m)):
            return False                                # neither turret nor hull can turn to it
        root = add(self.m.pos, to_world(self.frame, self.spec.turret_at))
        time, _ = flight(self.spec.gun, kind, far, self.gravity)
        return (over_ground(self.world.arena, root, at, self.gravity * time * time / 8)
                and (not self.world.works or works.reaches(self.world, root, at, kind == "ap", self.room(kind)))
                and physics.ray_houses(self.world, root, at) is None and not self.friend_near(root, at))

    def room(self, kind: str) -> float:
        """How near to its target a shell may strike sandbags or concrete and still do something."""
        return 0.75 * self.spec.gun["he"]["blast"] if kind == "he" else 0.0

    def friend_near(self, start, end) -> bool:
        d = sub(end, start)
        square = dot(d, d)
        for m in self.world.machines.values():
            if m.id == self.m.id or m.side != self.m.side or m.status != FIGHTING:
                continue
            to = sub(m.pos, start)
            t = dot(to, d) / square if square > 0 else 0.0
            if 0 < t < 1.05:
                gap = (to[0] - d[0] * t, to[1] - d[1] * t, to[2] - d[2] * t)
                if dot(gap, gap) < 16:
                    return True
        return False

    def spread(self) -> float:
        """The standard deviation of a shot fired now, in radians."""
        m, rule = self.m, self.gunnery
        wide = self.spec.gun["spread"] * (1 + (rule["start_spread"] - 1) * (1 - m.aim))
        if "damaged" in (m.parts["breech"], m.parts["barrel"]):
            wide *= 2
        return wide * (1 + (rule["moving_spread"] - 1) * min(1.0, self.speed / 10))

    def size(self, foe: Machine, part: str) -> tuple[float, float]:
        """Half the width and half the height an enemy shows."""
        spec = self.world.spec(foe)
        f = axes(foe.rot)[0]
        d = unit([foe.pos[0] - self.m.pos[0], foe.pos[1] - self.m.pos[1], 0.0])
        along = min(1.0, abs(f[0] * d[0] + f[1] * d[1]))
        if part == "turret":
            return spec.turret_half[1], spec.turret_half[2]
        length, width, height = spec.half
        return width * along + length * sqrt(1 - along * along), height + spec.turret_half[2]

    def hit_odds(self, foe: Machine, part: str, far: float, kind: str) -> float:
        """Roughly how likely a settled shot is to hit, as the gunner knows it."""
        rule = self.gunnery
        wide, tall = self.size(foe, part)
        time, drop = flight(self.spec.gun, kind, far, self.gravity)
        note = self.m.mind.get("errors", {}).get(foe.id)
        sure = 1.0
        for _ in range(0 if note is None else min(note["misses"], 6)):
            sure /= 2
        up = 2 * drop * rule["range_error"] * sure
        side = norm(foe.vel) * time * rule["lead_error"] * sure
        own, lay = self.spec.gun["spread"] * far, rule["lay_error"] * sure * far
        own = own * own + lay * lay + 1e-9
        return (min(1.0, 0.8 * tall / sqrt(up * up + own)) * min(1.0, 0.8 * wide / sqrt(side * side + own)))

    # -- laying and firing

    def solve(self, at, vel, kind: str, wrong) -> tuple[float, float, list, float]:
        """The turret and gun angles that send a shell to ``at``, moving with ``vel``,
        as a gunner lays them who is ``wrong`` about it; also that direction in the
        world and the true range."""
        m, spec = self.m, self.spec
        off, lead, left, high = wrong
        root = add(m.pos, to_world(self.frame, spec.turret_at))
        d = sub(at, root)
        far = length2(d[0], d[1])
        time, drop = flight(spec.gun, kind, far * (1 + off), self.gravity)
        d = [d[i] + (vel[i] * (1 + lead) - m.vel[i]) * time for i in range(3)]
        d = [d[0] - d[1] * left, d[1] + d[0] * left, d[2] + drop + far * high]
        x, y, z = to_body(self.frame, d)
        turret, gun = atan2(y, x), atan2(z, max(0.1, length2(x, y) - spec.turret.get("out", spec.turret["length"] / 2)))
        (s, c), (up, flat) = sin_cos(turret), sin_cos(gun)
        return turret, gun, to_world(self.frame, (c * flat, s * flat, up)), far

    def lay(self, gunner: float) -> None:
        """Turn the gun to the target, or to where one may appear, and fire when it
        is worth it."""
        m = self.m
        if gunner == 0:
            m.want_turret, m.want_gun, m.aim = m.turret, m.gun, 0.0
            return
        aim = m.mind.get("aim")
        if aim is None and "men" in m.mind:
            self.lay_on_men(gunner, m.mind["men"])
            return
        settle = THINK_S / self.spec.gun["aim_s"] * gunner
        if aim is None:
            m.want_turret, m.want_gun = self.watch()
            m.aim = min(1.0, m.aim + settle) if self.steady() else 0.0
            return
        foe = self.world.machines[aim["at"]]
        kind = m.loaded or m.mind.get("next", self.spec.usual)
        wrong, spot = self.judged(foe.id, foe.pos), self.spot(foe, aim["part"])
        m.want_turret, m.want_gun, way, far = self.solve(spot, foe.vel, kind, wrong)
        if abs(foe.vel[0]) + abs(foe.vel[1]) > 0.5:         # follow it: be there when it is
            m.want_turret, m.want_gun, _, _ = self.solve(
                add(spot, scale(foe.vel, THINK_S)), foe.vel, kind, wrong)
        m.want_turret -= m.spin[2] * THINK_S
        at, barrel = physics.muzzle(self.world, m)
        off = norm(sub(barrel, way))
        m.aim = min(1.0, m.aim + settle) if off < 0.02 and self.steady() else 0.0
        if m.loaded is None or not aim["clear"] or not self.may_fire() \
                or (self.t - aim["since"]) * gunner < self.gunnery["react_s"]:
            return
        least = min(self.size(foe, aim["part"]))
        spread = self.spread()
        if off * far > 0.3 * least:
            return
        if m.aim < 1 and spread * far > least * self.gunnery["sure" if self.speed < 0.5 else "wild"]:
            return                                      # worth waiting for a steadier gun
        if not self.free(at, foe, aim["part"], kind) or (kind == "he" and self.world.squads and self.own_men_near(
                spot, self.spec.gun["he"]["blast"] * self.world.catalog["small_arms"]["burst"]["reach"])):
            aim["clear"] = False
            m.mind["blocked"] = [foe.id, self.t + self.rule["blocked_s"]]
            return
        self.fire(kind, barrel, spread, foe.id)

    def steady(self) -> bool:
        return self.speed < 0.5 and dot(self.m.spin, self.m.spin) < 0.01

    def judged(self, uid: str, pos) -> list:
        """This gunner's mistakes about a target: drawn when he first lays on it, and
        again when it has gone somewhere else."""
        errors, rule = self.m.mind.setdefault("errors", {}), self.gunnery
        note = errors.get(uid)
        if note is None or length2(note["x"] - pos[0], note["y"] - pos[1]) > rule["afresh"]:
            note = errors[uid] = {
                "wrong": [rule[kind] * _draw(self.rng)
                          for kind in ("range_error", "lead_error", "lay_error", "lay_error")],
                "misses": 0, "x": pos[0], "y": pos[1]}
        return note["wrong"]

    def may_fire(self) -> bool:
        rule = self.m.order.get("fire", "free")
        if rule == "return":
            return self.t - max(self.m.hit_at, self.m.mind.get("under", NEVER)) < self.rule["return_s"]
        return rule == "free"

    def free(self, at, foe: Machine, part: str, kind: str) -> bool:
        """Whether a shell that flies as it should meets the target first."""
        end = self.spot(foe, part)
        met, where = self.meets(at, end, kind)
        if met is not None and met[1] == "work" and norm(sub(where, end)) < self.room(kind):
            met = None
        if met is not None:
            struck = self.world.machines.get(met[2]) if met[1] == "machine" else None
            return struck is not None and struck.side != self.m.side and struck.status == FIGHTING
        return not self.friend_near(at, end)

    def meets(self, at, end, kind: str) -> tuple:
        """The first thing on a shell's way to ``end``, as ``physics.first_hit`` has it, and where."""
        d, before = sub(end, at), at
        time, _ = flight(self.spec.gun, kind, norm(d), self.gravity)
        pieces = 1 + int(norm(d) / 150)
        for k in range(1, pieces + 1):
            t = k / pieces
            here = add(at, scale(d, t))
            here[2] += self.gravity * time * time / 2 * t * (1 - t)
            met = physics.first_hit(self.world, before, here, (self.m.id,), kind == "ap", k == 1)
            if met is not None:
                return met, add(before, scale(sub(here, before), met[0]))
            before = here
        return None, end

    def fire(self, kind: str, barrel: list, spread: float, foe: str) -> None:
        m, rng = self.m, self.rng
        side = unit(cross([0.0, 0.0, 1.0], barrel))
        up = cross(barrel, side)
        way = unit(add(barrel, add(scale(side, spread * _draw(rng)), scale(up, spread * _draw(rng)))))
        shell = physics.fire(self.world, m, kind, way)
        if m.mind.get("up", [NEVER])[0] == self.t:          # its machine gun fired at a plane this very moment
            m.mind.pop("up")                                # (air.fired_up); this shot counts on the ground
        m.fired_at, m.loaded, m.reload = self.t, None, float(self.spec.gun["reload"])
        m.aim *= self.gunnery["after_shot"]
        m.mind["next"] = m.mind["aim"]["kind"] if "aim" in m.mind else kind
        m.mind.setdefault("shots", {})[str(shell.id)] = foe
        self.events.append({"type": "shot", "t": round(self.t, 3), "unit": m.id, "shell": shell.id,
                            "ammo": kind, "pos": [round(v, 2) for v in shell.pos],
                            "vel": [round(v, 2) for v in shell.vel]})

    def watch(self) -> tuple[float, float]:
        """Where the gun points with nothing to shoot at: level, towards the threat."""
        if self.m.parts.get("ring") == "out":
            return self.m.turret, 0.0
        bearing = self.threat()
        if bearing is None:
            return 0.0, 0.0
        s, c = sin_cos(bearing)
        x, y, z = to_body(self.frame, (c, s, 0.0))
        return atan2(y, x), atan2(z, length2(x, y))

    # -- where the danger is

    def threat(self) -> float | None:
        """The bearing of what the front should be turned to: the target, the nearest
        enemy in sight, whoever struck last, rockets near by, where the order says to
        look, or the nearest enemy remembered. Other infantry only when there is nothing else."""
        m = self.m
        aim = m.mind.get("aim")
        if aim is not None:
            d = sub(self.world.machines[aim["at"]].pos, m.pos)
            return atan2(d[1], d[0])
        near = self.nearest()
        if near is not None and self.known[near[1]]["seen"]:
            return near[2]
        if m.hit_from is not None and self.t - m.hit_at < self.rule["alarm_s"]:
            return atan2(m.hit_from[1], m.hit_from[0])
        rocket = self.feared(m.pos[0], m.pos[1])
        if rocket is not None:
            return atan2(rocket[3] - m.pos[1], rocket[2] - m.pos[0])
        if "face" in m.order:
            return atan2(m.order["face"][1] - m.pos[1], m.order["face"][0] - m.pos[0])
        if near is None and self.world.squads:
            near = self.nearest(True)
        return near[2] if near is not None else None

    def nearest(self, men: bool = False) -> tuple[float, str, float] | None:
        """The nearest enemy thought to be fighting: (metres, id, bearing). One
        seen now goes before one that is remembered. Squads only if ``men``."""
        best = None
        for uid, entry in self.known.items():
            if uid in self.world.squads and not men:
                continue
            if entry["status"] != FIGHTING or self.t - entry["t"] > self.rule["forget_s"]:
                continue
            x, y = entry["pos"][0] - self.m.pos[0], entry["pos"][1] - self.m.pos[1]
            far = length2(x, y)
            key = (not entry["seen"], far)
            if best is None or key < best[0]:
                best = (key, far, uid, atan2(y, x))
        return None if best is None else best[1:]

    # -- driving

    def move(self) -> None:
        m = self.m
        if self.spec.fixed or self.pace("driver") == 0 or not can_move(m):
            m.drive = m.steer = 0.0
            m.brake = 1.0
            m.mind.pop("mark", None)
            return
        if self.rockets:
            self.warned()
        nav, uid, aim = m.mind.get("nav", {}), self.quarry(), m.mind.get("aim")
        if "away" in m.mind and (uid is not None or (aim is not None and (
                aim["clear"] or self.feared(m.pos[0], m.pos[1]) is None))):
            m.mind.pop("away")                              # someone to fight after all
            nav["done"], nav["route"] = True, []
        battered = self.battered() and m.order["action"] != "scout"
        if m.order["action"] == "scout":
            goal = self.scouting()
        elif uid is not None:
            if nav.get("done"):
                m.mind.pop("nav", None)
            goal = self.close_in(uid)
        elif "away" in m.mind:
            goal = None if nav.get("done") else m.mind["away"]
        else:
            goal = None if nav.get("done") else self.goal()
        if goal is None and self.rockets and m.order["action"] != "scout" and not nav.get("stuck") and self.exposed():
            m.mind["fled"], goal = self.t, self.clear_out()
            if goal is not None:
                m.mind["away"] = goal
                m.mind.pop("nav", None)
                if not self.on_hill(*goal):
                    self.tell("falls_back")
        elif goal is None and battered and not nav.get("stuck") \
                and not (self.rockets and self.t - m.mind.get("fled", NEVER) < self.rule["bear_s"]):
            goal = m.mind["away"] = self.shelter()
            if self.rockets:
                m.mind["fled"] = self.t
            for note in ("nav", "struck"):
                m.mind.pop(note, None)
            self.tell("falls_back")
        if goal is None or self.halt():
            m.mind.pop("mark", None)
            self.stay()
            return
        m.mind.pop("turning", None)
        if self.world.arena.sea is not None:
            goal = [*water.ashore(self.world.arena, goal[0], goal[1], self.world.catalog["sea"]["wade"])]
        self.drive(goal)

    def battered(self) -> bool:
        """Whether it has been hit again and again lately and has nobody to shoot at. A closed tank
        does not count what AT rifles do to it."""
        m, rule = self.m, self.rule
        if self.t - m.hit_at > rule["bear_s"]:
            m.mind.pop("struck", None)
            return False
        struck = m.mind.setdefault("struck", [])
        if (not struck or struck[-1] != m.hit_at) and not self.only_bullets():
            struck.append(m.hit_at)
        while struck and self.t - struck[0] > rule["bear_s"]:
            struck.pop(0)
        return len(struck) >= rule["bear"] and m.mind.get("aim") is None and m.hit_from is not None

    def only_bullets(self) -> bool:
        """Whether it is a tank with a roof, and an AT rifle squad hit it last."""
        by = self.world.squads.get(self.m.hit_by)
        return by is not None and not self.car and not self.spec.turret["open"] \
            and "at_rifle" in self.world.squad_specs[by.spec].kind["men"]

    def shelter(self) -> list[float]:
        """The nearest spot out of sight from where the last shell came, else straight
        away from there."""
        m, arena, far = self.m, self.world.arena, self.rule["bear_far"]
        size = length2(m.hit_from[0], m.hit_from[1])
        dx, dy = (m.hit_from[0] / size, m.hit_from[1] / size) if size > 0.1 else (self.frame[0][0], self.frame[0][1])
        low, high = 1.0, arena.size - 1
        x, y = min(max(m.pos[0] + far * dx, low), high), min(max(m.pos[1] + far * dy, low), high)
        eye = [x, y, arena.height(x, y) + 2.5]
        roof = self.spec.hull["clearance"] + self.spec.hull["height"] + self.spec.turret["height"]
        for spot in self.spots(m.pos[0], m.pos[1], 7):
            if self.feared(*spot) is None \
                    and not clear_line(self.world, eye, [*spot, arena.height(*spot) + roof]):
                return spot
        return self.free_spot(min(max(m.pos[0] - 90 * dx, 30.0), high - 30), min(max(m.pos[1] - 90 * dy, 30.0), high - 30))

    # -- rockets (contracts 12.11)

    def warned(self) -> None:
        """When rockets have become known beside the way it is driving, plan again, once; and
        if they reach to a spot this crew had chosen itself, choose again."""
        m, nav = self.m, self.m.mind.get("nav")
        if nav is None or nav.get("done") or not nav["route"]:
            return
        held, fear = nav.setdefault("feared", {}), self.world.catalog["small_arms"]["chase"]["fear"]
        news = [(uid, x, y) for uid, x, y in self.rockets
                if uid not in held or length2(held[uid][0] - x, held[uid][1] - y) > fear / 3]
        if not news:
            return
        held.update({uid: [x, y] for uid, x, y in news})
        spots, before = [(x, y) for _, x, y in news], m.pos
        for point in nav["route"]:
            if route.within(spots, fear, before[0], before[1], point[0], point[1]) > 0:
                break
            before = point
        else:
            return
        nav["route"] = []
        if self.feared(*nav["goal"]) is None:
            return
        if "away" in m.mind:                                # it keeps its nav: drive() plans to the new goal
            m.mind["away"] = self.clear_out() or m.mind["away"]
            return
        if m.order["action"] == "scout":
            m.mind["scout"]["spot"] = self.hideaway()
        elif m.order["action"] != "cover":
            return                                          # it was told to go there
        m.mind.pop("nav")

    def exposed(self) -> bool:
        """Whether it stands within reach of rockets for nothing: whoever has them is not under
        its fire, and no machine is either. One look is enough for a while, unless another rocket comes."""
        m = self.m
        if self.feared(m.pos[0], m.pos[1], more=-self.rule["arrive"]) is None:
            return False
        fled = m.mind.get("fled", NEVER)
        if self.t - fled < self.world.catalog["small_arms"]["chase"]["search_s"] \
                and m.mind.get("rocket", {}).get("t", NEVER) <= fled:
            return False
        if self.pace("gunner" if "gunner" in m.crew else "commander") == 0 or not self.may_fire():
            return True
        aim = m.mind.get("aim")
        if aim is not None and aim["clear"]:
            return False
        men = self.choose_men(m.mind.get("men"))
        return men is None or not men["clear"] or not self.at_hand(men["at"])

    def on_hill(self, x: float, y: float) -> bool:
        hill = self.world.arena.hill
        return length2(x - hill["x"], y - hill["y"]) <= hill["r"]

    def clear_out(self) -> list[float] | None:
        """The nearest ground out of reach of rockets. Whoever is on the hill stays on it: there a
        spot out of their sight will do, or one a good deal further from them; None to stay."""
        m, arena, room = self.m, self.world.arena, self.rule["room"]
        x, y = m.pos[0], m.pos[1]
        here = self.feared(x, y)
        holds, best = self.on_hill(x, y), (here[0] + room if here is not None else 0.0, None)
        roof = self.spec.hull["clearance"] + self.spec.hull["height"] + self.spec.turret["height"]
        for spot in self.spots(x, y, int(1.5 * self.world.catalog["small_arms"]["chase"]["fear"] / room)):
            near = self.feared(*spot, more=room)
            if not holds:
                if near is None:
                    return spot
                continue
            if not self.on_hill(*spot):
                continue
            if near is None or not clear_line(self.world, [near[2], near[3], arena.height(near[2], near[3]) + 1.5],
                                              [*spot, arena.height(*spot) + roof]):
                if length2(spot[0] - x, spot[1] - y) >= 1:
                    return spot
                if "rocket" not in m.mind:
                    return None                             # nobody can see it here
            elif near[0] > best[0]:
                best = near[0], spot
        return best[1]

    def hunting(self, uid: str) -> bool:
        """Sent at a squad with rockets: whether there is somewhere to drive to now. It stands
        out of their reach, fires at them or at where they were, and when that has done nothing
        for a while tries another side."""
        m, chase = self.m, self.world.catalog["small_arms"]["chase"]
        x, y, _ = self.known[uid]["pos"]
        nav, hunt, aim, men = (m.mind.get(note) for note in ("nav", "hunt", "aim", "men"))
        if "away" in m.mind or (nav is not None and nav.get("stuck")):      # it falls back first: that is not its nav
            return False
        if hunt is None or length2(x - hunt["x"], y - hunt["y"]) > 25:      # they are somewhere else
            m.mind["hunt"] = hunt = {"x": x, "y": y, "tried": []}
            return self.other_side(uid, hunt)
        if nav is None or not nav.get("done"):
            return True
        since = hunt.setdefault("t", self.t)
        fires = men is not None and men["at"] == uid and men["clear"]
        if (aim is not None and aim["clear"]) or (fires and m.id in self.known[uid]["by"]):
            hunt["t"] = self.t
            return False
        if self.t - since < (chase["search_s"] if fires else self.rule["patience"]) \
                or len(hunt["tried"]) > chase["sides"]:
            return False
        return self.other_side(uid, hunt)

    def other_side(self, uid: str, hunt: dict) -> bool:
        """Choose where to fire at a rocket squad from: from the nearest side not tried yet with a
        free line to where they are, the first time from any if there is none. False if there is no other."""
        world, arena, rule = self.world, self.world.arena, self.world.catalog["small_arms"]
        x, y, z = self.known[uid]["pos"]
        first = atan2(self.m.pos[1] - y, self.m.pos[0] - x)
        found = None
        for k in range(12):
            way = first + (k + 1) // 2 * (1 if k % 2 else -1) * PI / 6
            if any(abs(wrap(way - old)) < PI / 4 for old in hunt["tried"]):
                continue
            spot = self.firing_spot(uid, x, y, way)
            if spot is None:
                continue
            if clear_line(world, [*spot, arena.height(*spot) + self.spec.turret_at[2]], [x, y, z + 0.5]):
                found = way, spot
                break
            if not hunt["tried"]:
                found = found or (way, spot)
        if found is None and hunt["tried"]:
            return False
        if found is None:
            far = max(length2(self.m.pos[0] - x, self.m.pos[1] - y), rule["chase"]["rockets"])
            (s, c), most = sin_cos(first), arena.size - 30
            found = first, [min(max(x + far * c, 30.0), most), min(max(y + far * s, 30.0), most)]
        hunt["tried"].append(found[0])
        hunt["goal"] = found[1]
        hunt.pop("t", None)
        return True

    def firing_spot(self, uid: str, x: float, y: float, way: float) -> list[float] | None:
        """Ground to stand on, this way from a rocket squad, that its rockets do not reach and the
        machine gun does: not in a wood, nor within reach of others."""
        arena, rule = self.world.arena, self.world.catalog["small_arms"]
        (s, c), chase = sin_cos(way), rule["chase"]
        out = max(chase["rockets"], chase["stop"] if self.spec.turret["open"] else 0.0)
        while out <= rule["turret_mg"]["good"]:
            px, py = x + c * out, y + s * out
            if 30 < px < arena.size - 30 and 30 < py < arena.size - 30 and arena.normal(px, py)[2] >= 0.94 \
                    and not any(length2(px - w["x"], py - w["y"]) < w["r"] + chase["wood"] for w in arena.woods) \
                    and not route.grid(self.world).house_on(px, py, px + 0.1, py) and self.feared(px, py, uid) is None:
                return [px, py]
            out += 8.0
        return None

    # -- where to drive

    def quarry(self) -> str | None:
        """The enemy an attacker goes after: the one it was sent for, or, once that one
        is dealt with or it is where it was sent, one in sight that it cannot hit from
        where it stands."""
        m, aim = self.m, self.m.mind.get("aim")
        if m.order["action"] != "attack":
            return None
        uid, done = m.order.get("target"), m.mind.get("nav", {}).get("done")
        if "away" in m.mind and self.rockets and (
                not self.known.get(uid or (aim or {}).get("at"), {}).get("by")
                or self.feared(m.pos[0], m.pos[1]) is not None):
            return None                                     # first out of their reach; not back for one out of sight
        if uid in self.world.squads and self.known.get(uid, {}).get("status") == FIGHTING:
            if self.has_rockets(uid):
                return uid if self.hunting(uid) else None
            nav = m.mind.get("nav", {})                     # where it may drive to: not up to them
            men, closer = m.mind.get("men"), m.mind.get("nearer", 0)
            if nav.get("stuck"):
                return None
            if done and not self.known[uid]["seen"]:        # they lie still in there: go and look
                if closer >= 3 or self.spec.turret["open"]:
                    return None
                m.mind["nearer"] = closer + 1
                return uid
            if men is not None and closer < 3 and not self.spec.turret["open"]:
                # there, and a crest is in the way (even if another squad can be shot at), or it
                # has stood and fired at them for long and they still lie there
                chase, tired = self.world.catalog["small_arms"]["chase"], done
                if men["at"] == uid and men["clear"]:
                    stands = done or closer == 0 and men["far"] < chase["stop"]
                    tired = stands and self.t - m.mind.setdefault("stood", self.t) > chase["tires_s"]
                if tired:
                    m.mind.pop("stood", None)
                    m.mind["nearer"] = closer + 1
                    return uid
            x, y = self.stand_off(uid)
            return None if done and length2(x - nav["goal"][0], y - nav["goal"][1]) < 25 else uid
        if uid is None or self.known.get(uid, {}).get("status") != FIGHTING:
            if not (uid is not None or done) or aim is None or aim["clear"] or not self.may_fire():
                return None
            uid = aim["at"]
        if m.mind.get("nav", {}).get("stuck"):
            return None
        entry = self.known[uid]
        near = length2(entry["pos"][0] - m.pos[0], entry["pos"][1] - m.pos[1]) < 3 * self.rule["arrive"]
        return None if done and (near or not entry["seen"]) else uid

    def goal(self) -> list[float] | None:
        """Where the order sends this machine now; None to stay."""
        m, order = self.m, self.m.order
        action, nav = order["action"], m.mind.get("nav")
        if action == "hold" or (action == "attack" and "target" in order):
            return None
        if nav is not None:
            return nav["goal"]
        if action == "cover":
            return self.cover(order.get("to", m.pos))
        if "to" in order:
            return self.free_spot(*order["to"])
        low, high = self.world.arena.zones[m.side]
        return self.free_spot(min(max(m.pos[0], low + 60), high - 60), m.pos[1])

    def close_in(self, uid: str) -> list[float]:
        """Towards an enemy, or to its flank while its front is too thick."""
        if uid in self.world.squads:
            return self.m.mind["hunt"]["goal"] if self.has_rockets(uid) else self.stand_off(uid)
        m, entry = self.m, self.known[uid]
        x, y = entry["pos"][0], entry["pos"][1]
        foe = self.world.machines[uid]
        spec = self.world.spec(foe)
        nav = m.mind.get("nav")
        if not entry["by"] and nav is not None and length2(
                nav["goal"][0] - m.pos[0], nav["goal"][1] - m.pos[1]) > 3 * self.rule["arrive"]:
            return nav["goal"]                              # out of sight: carry on, then look there
        if not entry["by"] or spec.fixed:
            return [x, y]
        f = axes(foe.rot)[0]
        dx, dy = m.pos[0] - x, m.pos[1] - y
        ahead = (dx * f[0] + dy * f[1]) / max(length2(dx, dy), 1.0)
        front = plate_odds(self.world.catalog, self.spec.gun, "ap", 100.0, spec.armour["hull"]["front"],
                           cos(spec.hull["slope"]["front"]))[2]
        if front > 0.3 or ahead < (0.4 if nav is None or "left" not in nav else 0.2):
            return [x, y]
        out, across = self.rule["flank"], dy * f[0] - dx * f[1]
        left = across > 0
        if nav is not None:
            if abs(across) < 60:
                left = nav.get("left", left)                # no dithering in front of it
            nav["left"] = left
        if not left:
            out = -out
        most = self.world.arena.size - 30
        spots = [[min(max(x - f[1] * o, 30.0), most), min(max(y + f[0] * o, 30.0), most)] for o in (out, -out)]
        return spots[1] if self.feared(*spots[0]) is not None and self.feared(*spots[1]) is None else spots[0]

    def stand_off(self, uid: str) -> list[float]:
        """How near a machine goes to a squad, coming from where it is: not into the wood
        they are in, and not into rifle range of them without a roof."""
        rule, (x, y, _) = self.world.catalog["small_arms"]["chase"], self.known[uid]["pos"]
        dx, dy = self.m.pos[0] - x, self.m.pos[1] - y
        far = max(length2(dx, dy), 1.0)
        dx, dy = dx / far, dy / far
        out, wide = rule["stop" if self.spec.turret["open"] else "near"], rule["wood"]
        while out < far and any(length2(x + dx * out - w["x"], y + dy * out - w["y"]) < w["r"] + wide
                                for w in self.world.arena.woods):
            out += 8.0
        out = max(25.0, min(out, far) - 15 * self.m.mind.get("nearer", 0))
        while out < far and self.feared(x + dx * out, y + dy * out) is not None:
            out += 8.0                                      # others there have rockets
        return [x + dx * out, y + dy * out]

    def halt_for_men(self, men: dict) -> bool:
        """Sent at a squad, a machine stops at machine gun range with a free line. On its
        way to a place it stops for one only for a moment."""
        m, rule = self.m, self.world.catalog["small_arms"]["chase"]
        if not men["clear"] or not self.may_fire() or "away" in m.mind \
                or m.mind.get("nav", {}).get("back", NEVER) > self.t:
            return False
        near = self.feared(m.pos[0], m.pos[1])
        if "target" in m.order and self.has_rockets(m.order["target"]):
            return m.order["target"] == men["at"] and m.id in self.known[men["at"]]["by"] and near is None \
                and men["far"] < max(1.1 * rule["rockets"], rule["stop"] if self.spec.turret["open"] else 0.0)
        if near is not None and not self.at_hand(men["at"]):
            return False                                    # not here, for riflemen
        if "target" in m.order:
            return m.order["target"] == men["at"] and men["far"] < rule["stop"] and "nearer" not in m.mind
        held = m.mind.get("paused")
        if held is None or self.t - held[1] > rule["again_s"]:
            held = m.mind["paused"] = [men["at"], self.t]
        return self.t - held[1] < rule["pause_s"]

    def halt(self) -> bool:
        """An attacker stops when it has a shot that is worth it: for good if the shot
        is likely to do harm, else just to fire it."""
        m, aim = self.m, self.m.mind.get("aim")
        if aim is None and "men" in m.mind and m.order["action"] == "attack":
            m.mind.pop("halt", None)
            return self.halt_for_men(m.mind["men"])
        if m.order["action"] != "attack" or aim is None or not aim["clear"] or not self.may_fire() \
                or m.mind.get("nav", {}).get("back", NEVER) > self.t or m.mind.get("go", NEVER) > self.t:
            if m.mind.pop("halt", NEVER) > m.fired_at:      # stopped for nothing: get well clear
                m.mind["go"] = self.t + self.rule["go_s"]
            return False
        good, fair = self.rule["good_shot"], self.rule["fair_shot"]
        if "halt" in m.mind:                                # not back and forth on the threshold
            good, fair = 0.7 * good, 0.7 * fair
        if not (aim["odds"] >= good or (aim["odds"] >= fair and (m.loaded is not None or m.reload < 1.0))):
            m.mind.pop("halt", None)
            return False
        since = m.mind.setdefault("halt", self.t)
        patience = self.rule["patience"]
        waited = self.t - max(since, m.fired_at) - 2 * self.spec.gun["reload"]
        if waited > 2 * patience:                           # it moved on for a while: try again
            m.mind["halt"] = self.t
        return not patience < waited <= 2 * patience

    def stay(self) -> None:
        """Stand, with the front to the danger, unless it is a car: that cannot turn
        where it stands."""
        m = self.m
        m.drive = 0.0
        m.brake = 1.0
        if self.car:
            m.mind.get("nav", {}).pop("turn", None)
            return
        m.steer = 0.0
        if self.spec.casemate and ("aim" in m.mind or m.mind.get("men", {}).get("clear")) and self.speed <= 1.5:
            self.swing()
            return
        men, bearing = m.mind.get("men"), self.threat()
        if men is not None and men["clear"] and m.parts.get("ring") != "out":
            near = self.nearest()                           # let the turret come round, unless a machine is in sight
            if near is None or not self.known[near[1]]["seen"]:
                bearing = None
        if bearing is None or self.speed > 1.5:
            m.mind.pop("turning", None)
            return
        off = wrap(bearing - self.yaw)
        aim = m.mind.get("aim")
        if m.parts.get("ring") == "out" and (aim is not None or "men" in m.mind):    # the hull has to point the gun
            off = wrap(m.want_turret - m.turret)
            if abs(off) > 0.001:                            # less than 0.12 does not move it on a slope
                turn = min(0.5, max(0.12, 3 * abs(off)))
                m.brake, m.steer = 0.0, turn if off > 0 else -turn
            return
        busy = aim is not None and aim["clear"] and m.loaded is not None and self.may_fire() \
            and abs(off) < 1.2 and abs(wrap(m.want_turret - m.turret)) < 0.2    # fire first, turn while loading
        if not busy and abs(off) > self.rule["face_to" if "turning" in m.mind else "face_from"]:
            m.mind["turning"] = True
            m.brake, m.steer = 0.0, max(-1.0, min(1.0, 2.5 * off))
        else:
            m.mind.pop("turning", None)

    def swing(self) -> None:
        """Turn the hull until a gun without a turret can reach where the gunner wants it. Well
        inside its arc the hull rests: he does the rest, and the gun settles only then."""
        m, off = self.m, wrap(self.m.want_turret)
        if abs(off) <= self.rule["arc_to" if "turning" in m.mind else "arc_from"] * self.spec.turret["arc"]:
            m.mind.pop("turning", None)
            return
        m.mind["turning"] = True
        turn = min(1.0, max(0.15, 2.5 * abs(off)))          # less does not move it on a slope
        m.brake, m.steer = 0.0, turn if off > 0 else -turn

    def drive(self, goal: list[float]) -> None:
        m = self.m
        m.brake = 0.0                                       # which gear it is in still matters below
        nav = m.mind.get("nav")
        if nav is None:
            nav = m.mind["nav"] = {"goal": goal, "route": [], "t": NEVER, "tries": 0, "bad": []}
        if nav.get("back", NEVER) > self.t:
            m.drive, m.steer = nav["gear"], nav["lock"]
            return
        moved = length2(goal[0] - nav["goal"][0], goal[1] - nav["goal"][1])
        if not nav["route"] or (moved > 20 and self.t - nav["t"] > 2):
            nav["goal"] = goal
            self.plan(nav)
        left = length2(nav["goal"][0] - m.pos[0], nav["goal"][1] - m.pos[1])
        if left < self.rule["arrive"] * (1.5 if self.car else 1) or (left < 3 * self.rule["arrive"] and self.taken(nav["goal"])):
            self.finish(nav, "arrived")
            return
        if self.stuck(nav):
            return
        points = nav["route"]
        while len(points) > 1 and self.passed(points[0], points[1]):
            points.pop(0)
        if self.car:
            self.steer_car(nav, points, left)
        else:
            self.steer(points, left)

    def finish(self, nav: dict, what: str) -> None:
        nav["done"] = True
        nav["route"] = []
        if what == "stuck":
            nav["stuck"] = True
        self.m.mind.pop("mark", None)
        if what == "stuck" or "away" not in self.m.mind:
            self.tell(what)
        self.m.mind.pop("away", None)
        self.stay()

    def plan(self, nav: dict) -> None:
        m = self.m
        nav["t"] = self.t
        own = self.spec.half[1] + 2.0
        standing = [(x, y, reach + own) for uid, x, y, vx, vy, reach in self.around
                    if uid != m.id and vx * vx + vy * vy < 1]
        standing += [(x, y, 6.0) for x, y in nav["bad"]]
        feared = [(x, y) for _, x, y in self.rockets]
        nav["route"] = route.find(self.world, m.pos, nav["goal"], standing, self.car, feared)
        if self.rockets:
            nav["feared"] = {uid: [x, y] for uid, x, y in self.rockets}
        end = nav["route"][-1]
        if length2(end[0] - nav["goal"][0], end[1] - nav["goal"][1]) > 1:
            nav["goal"] = list(end)                         # as near as one can get

    def passed(self, point, after) -> bool:
        dx, dy = point[0] - self.m.pos[0], point[1] - self.m.pos[1]
        square = dx * dx + dy * dy
        if square > 400 or (square > 36 and dx * (after[0] - point[0]) + dy * (after[1] - point[1]) > 0):
            return False
        return square < 9 or not route.grid(self.world).house_on(
            self.m.pos[0], self.m.pos[1], after[0], after[1], 3.5)

    def taken(self, spot) -> bool:
        """Whether something stands where this machine is going."""
        return any(uid != self.m.id and vx * vx + vy * vy < 0.25 and length2(x - spot[0], y - spot[1]) < 7
                   for uid, x, y, vx, vy, _ in self.around)

    def stuck(self, nav: dict) -> bool:
        """Wanting to move and not moving: back off, plan again, and in the end give up."""
        m, mark = self.m, self.m.mind.get("mark")
        x, y = m.pos[0], m.pos[1]
        if mark is None or length2(x - mark[0], y - mark[1]) > 2 or abs(wrap(self.yaw - mark[2])) > 0.25:
            m.mind["mark"] = [x, y, self.yaw, self.t]
            if nav["bad"] and length2(x - nav["bad"][-1][0], y - nav["bad"][-1][1]) > 40:
                nav["tries"], nav["bad"] = 0, []
            return False
        if self.t - mark[3] < self.rule["stuck_s"]:
            return False
        self.retry(nav)
        return True

    def retry(self, nav: dict) -> None:
        """Back off and plan again, or give up after too many tries."""
        m, x, y = self.m, self.m.pos[0], self.m.pos[1]
        nav["tries"] += 1
        if nav["tries"] > self.rule["tries"]:
            self.finish(nav, "stuck")
            return
        gear = 1.0 if self.backwards(nav["goal"]) else -1.0
        s, c = sin_cos(self.yaw)
        nav["bad"].append([x - c * gear * 7, y - s * gear * 7])
        nav["back"] = self.t + self.rule["back_s"]
        nav["gear"], nav["lock"] = gear, 0.4 if nav["tries"] % 2 else -0.4
        nav["route"] = []
        nav.pop("turn", None)
        m.mind.pop("mark", None)
        m.drive, m.steer = nav["gear"], nav["lock"]

    def backwards(self, point) -> bool:
        """Falling back in sight of the enemy is done in reverse, and so is a short way
        to a spot behind."""
        dx, dy = point[0] - self.m.pos[0], point[1] - self.m.pos[1]
        way = atan2(dy, dx)
        if length2(dx, dy) < 40 and abs(wrap(way - self.yaw)) > (HALF_PI if self.m.drive < 0 else 2.2):
            return True
        most = HALF_PI
        if self.car:                                        # it cannot change its mind on the spot
            most += -0.5 if self.m.drive < 0 else 0.3
        if "away" in self.m.mind or "hunt" in self.m.mind:  # out of reach of rockets, front to them
            rocket = self.feared(self.m.pos[0], self.m.pos[1])
            if rocket is not None:
                return abs(wrap(way - atan2(rocket[3] - self.m.pos[1], rocket[2] - self.m.pos[0]))) > most
        if "away" in self.m.mind and self.m.hit_from is not None:
            return abs(wrap(way - atan2(self.m.hit_from[1], self.m.hit_from[0]))) > most
        if self.m.order["action"] not in ("retreat", "cover") and self.m.mind.get("scout", {}).get("mode") != "hide":
            return False
        near, note, most_far = self.nearest(self.spec.turret["open"]), self.m.mind.get("scout", {}), self.rule["near"]
        if note.get("mode") == "hide":                      # from whoever made it go, however far off
            most_far = 2000.0
            if self.m.hit_from is not None and self.m.hit_at >= note.get("fled", NEVER) - self.rule["alarm_s"]:
                return abs(wrap(way - atan2(self.m.hit_from[1], self.m.hit_from[0]))) > most
        elif self.car and self.m.drive < 0:                 # nor does it turn round before their eyes
            most_far *= 1.5
        if near is None or near[0] > most_far or self.t - self.known[near[1]]["t"] > 15:
            return False
        return abs(wrap(way - near[2])) > most

    def steer(self, points: list, left: float) -> None:
        """Set the controls to follow the route: towards a point ahead on it, slower
        for bends, bumps, whatever is in the way and the end."""
        m, top = self.m, self.spec.hull["top_speed"]
        x, y = m.pos[0], m.pos[1]
        point, bend = self.ahead(points, 7 + 0.6 * self.speed)
        back = self.backwards(points[0])
        way = atan2(point[1] - y, point[0] - x)
        heading = wrap(self.yaw + PI) if back else self.yaw
        most = top * (self.world.catalog["physics"]["reverse"] if back else 1.0)
        want = most * (0.5 if m.order.get("speed") == "careful" else 1.0)
        if m.order["action"] == "attack":               # feeling its way, ready to stop
            want = min(want, most * self.rule["attack_pace"])
        turn, slow = self.avoid(heading)
        want = min(want, slow, bend, sqrt(4 * max(0.0, left - 3)) + 1.0, self.rough(way, want))
        off = wrap(way + turn - heading)
        if self.speed > 2:                              # hold the course, not the nose, against a slope
            drift = wrap(atan2(m.vel[1], m.vel[0]) - heading)
            if abs(drift) < 0.6:
                off = wrap(off - max(-0.3, min(0.3, drift)))
        if abs(off) > 0.9:
            want = 0.0 if abs(off) > 1.3 or left < 25 else min(want, 2.5)
        else:
            want *= 1 - 0.75 * abs(off)
        m.steer = max(-1.0, min(1.0, 2.2 * off))
        m.drive = min(1.0, want / most) * (-1 if back else 1)
        if self.speed > want + 1.5:
            m.brake = min(0.6, 0.15 * (self.speed - want))

    def steer_car(self, nav: dict, points: list, left: float) -> None:
        """``steer`` for wheels: round towards the point ahead and then straight to it,
        no faster than the tyres hold, or, where no arc leads there, in legs."""
        m, own, x, y = self.m, self.world.catalog["wheels"], self.m.pos[0], self.m.pos[1]
        reach = 7 + 0.6 * self.speed
        point, bend = self.ahead(points, reach)
        legs = nav.get("turn")
        back = legs["back"] if legs is not None else self.backwards(points[0])
        gear = -1 if back else 1
        heading = wrap(self.yaw + PI) if back else self.yaw
        way, far = atan2(point[1] - y, point[0] - x), length2(point[0] - x, point[1] - y)
        off, lock = wrap(way - heading), physics.turning(self.spec)[2]
        s, c = sin_cos(off)
        # the arc through a point has the curvature 2 sin(off) / far
        reached = c > 0 and 2 * abs(s) / max(far, 0.1) <= lock
        # a far point is turned to within ``reach`` metres: the route is straight lines
        near = max(min(far, reach), 4.0)
        wall = self.wall_on(heading, max(-lock, min(lock, 2 * (s if c > 0 else (1 if s > 0 else -1)) / near)), 3.0)
        if wall and self.speed < 4:
            reached = False
        if legs is None and not (reached or (abs(off) < 2 and far > 3 / lock and not wall)):
            nav["turn"] = legs = {"back": back, "gear": gear if abs(off) > 2 and not wall else -gear,
                                  "hand": 1 if off > 0 else -1,
                                  "x": x, "y": y, "t": self.t, "n": 1}
        elif legs is not None and reached and abs(off) < 1:
            nav.pop("turn")
            legs = None
        if legs is not None:
            self.leg(nav, legs, own)
            return
        top = self.spec.hull["top_speed"]
        most = top * (own["reverse"] if back else 1.0)
        want = most * (0.5 if m.order.get("speed") == "careful" else 1.0)
        if m.order["action"] == "attack":
            want = min(want, most * self.rule["attack_pace"])
        if wheels_out(m):
            want = min(want, top * own["limp"])
        turn, slow = self.avoid(heading)
        s, c = sin_cos(wrap(off + turn))
        signed = curve = 2 * (s if c > 0 else (1 if s > 0 else -1)) / near
        self.lock(curve / lock * gear)
        curve = max(abs(curve), abs(m.steer) * lock, 1e-3)
        hold = own["bend"] * self.spec.tracks["grip"] * self.gravity
        want = min(want, slow, bend, sqrt(4 * max(0.0, left - 5)) + 1.0, self.rough(way, want), sqrt(hold / curve))
        if self.speed > 3 and self.wall_on(heading, max(-lock, min(lock, signed)), 0.12 * self.speed * self.speed + 3):
            want = min(want, 3.0)
        self.pedals(gear, want, most)

    def wall_on(self, heading: float, curve: float, reach: float) -> bool:
        """Whether a house stands in the way of this machine within ``reach`` metres
        of its nose, on an arc of this curvature."""
        m, hull = self.m, self.spec.hull
        ground, far = route.grid(self.world, self.car), hull["length"] / 2 + reach
        x, y, steps = m.pos[0], m.pos[1], int(far / 4) + 1
        step = far / steps
        for k in range(steps):
            s, c = sin_cos(heading + curve * step * (k + 0.5))
            nx, ny = x + c * step, y + s * step
            if ground.house_on(x, y, nx, ny, pad=hull["width"] / 2 + 0.3):
                return True
            x, y = nx, ny
        return False

    def leg(self, nav: dict, legs: dict, own: dict) -> None:
        """One leg of a turn: forward on one lock, then back on the other."""
        m, x, y = self.m, self.m.pos[0], self.m.pos[1]
        gone = length2(x - legs["x"], y - legs["y"])
        if gone > own["leg"] or (self.t - legs["t"] > 2 and self.speed < 0.3):
            if legs["n"] >= own["legs"]:
                self.retry(nav)
                return
            legs.update(gear=-legs["gear"], x=x, y=y, t=self.t, n=legs["n"] + 1)
            gone = 0.0
        lock = legs["gear"] * legs["hand"]
        self.lock(lock)
        _, slow = self.avoid(self.yaw if legs["gear"] > 0 else wrap(self.yaw + PI))
        want = min(4.0, slow, sqrt(5 * max(0.0, own["leg"] - gone)) + 0.7)
        if abs(m.steer - lock) > 0.6:                       # turn the wheels first
            want = 0.0
        top = self.spec.hull["top_speed"]
        self.pedals(legs["gear"], want, top if legs["gear"] > 0 else top * own["reverse"])

    def lock(self, want: float) -> None:
        """Turn the front wheels towards this share of their lock, as fast as they go."""
        m, most = self.m, 2 * THINK_S / self.world.catalog["wheels"]["lock_s"]
        want = max(-1.0, min(1.0, want))
        m.steer += max(-most, min(most, want - m.steer))

    def pedals(self, gear: int, want: float, most: float) -> None:
        """Drive a car at ``want`` metres a second in this gear, or brake down to it."""
        m = self.m
        going = dot(m.vel, self.frame[0]) * gear
        m.drive = min(1.0, want / most) * gear
        if want < 0.1 or going < -0.7:                      # stop before changing gear
            m.drive, m.brake = 0.0, 0.8
        elif self.speed > want + 1.0:
            m.brake = min(0.8, 0.2 * (self.speed - want))

    def ahead(self, points: list, reach: float) -> tuple[list[float], float]:
        """The point ``reach`` metres along the route, and how fast its next bend may
        be approached."""
        x, y = self.m.pos[0], self.m.pos[1]
        gap = length2(points[0][0] - x, points[0][1] - y)
        if len(points) == 1:
            return points[0], 99.0
        dx, dy = points[1][0] - points[0][0], points[1][1] - points[0][1]
        turn = abs(wrap(atan2(dy, dx) - atan2(points[0][1] - y, points[0][0] - x)))
        pace = 3.0 if turn > 1.2 else (6.0 if turn > 0.5 else 99.0)
        bend = sqrt(pace * pace + 4 * gap)
        if gap >= reach:
            return points[0], bend
        share = min(1.0, (reach - gap) / max(length2(dx, dy), 0.1))
        return [points[0][0] + dx * share, points[0][1] + dy * share], bend

    def rough(self, way: float, want: float) -> float:
        """Slower where the ground ahead changes its slope sharply."""
        if self.speed < 4:
            return want
        s, c = sin_cos(way)
        x, y, high = self.m.pos[0], self.m.pos[1], self.world.arena.height
        if self.world.works and works.trench_ahead(self.world, x, y, way):
            want = min(want, self.world.catalog["works"]["trench"]["pace"])
        a, b, d = high(x + 4 * c, y + 4 * s), high(x + 12 * c, y + 12 * s), high(x + 20 * c, y + 20 * s)
        jolt = abs((d - b) - (b - a)) / 8
        return want if jolt < 0.12 else max(4.0, want * (1 - 2.5 * (jolt - 0.12)))

    def avoid(self, heading: float) -> tuple[float, float]:
        """Round what stands or drives in the way: how far to turn off the course,
        and the most speed."""
        s, c = sin_cos(heading)
        look, own = 10 + 1.5 * self.speed, self.spec.half[1] + 1.5
        turn, slow = 0.0, 99.0
        for uid, x, y, vx, vy, reach in self.around:
            if uid == self.m.id:
                continue
            dx, dy = x - self.m.pos[0], y - self.m.pos[1]
            ahead, side = dx * c + dy * s, dy * c - dx * s
            if uid[0] == self.m.side and uid < self.m.id and ahead > 0:     # crossing ways: give way
                rx, ry = vx - self.m.vel[0], vy - self.m.vel[1]
                square = rx * rx + ry * ry
                soon = -(dx * rx + dy * ry) / square if square > 1 else 0.0
                if 0 < soon < 4 and length2(dx + rx * soon, dy + ry * soon) < 7:
                    slow = min(slow, 1.5 * soon)
            if not 0 < ahead < look or abs(side) > own + reach + 0.5:
                continue
            going = vx * c + vy * s
            if going > self.speed + 0.5:
                continue
            push = ((1 - ahead / look) * 0.8 + 0.1) * min(1.0, own + reach + 0.5 - abs(side))
            if push > abs(turn):
                turn = -push if side >= 0 else push
            if abs(side) < own + reach - 1:
                slow = min(slow, max(0.0, going) + max(1.5, (ahead - 7) * 0.7))
        return turn, slow

    # -- scouting

    def scouting(self) -> list[float] | None:
        """Where a scout drives now, or None to stand and watch (contracts 7.1)."""
        m, rule, t = self.m, self.world.catalog["scout"], self.t
        note, nav = m.mind.setdefault("scout", {"mode": "go", "t": t}), m.mind.get("nav", {})
        if nav.get("stuck"):
            return None
        near = None
        for foe in self.world.machines.values():
            if foe.side != m.side and foe.status == FIGHTING and self.sees(foe):
                far = length2(foe.pos[0] - m.pos[0], foe.pos[1] - m.pos[1])
                near = far if near is None or far < near else near
        for uid, entry in self.known.items():               # riflemen notice it too
            if uid in self.world.squads and entry["status"] == FIGHTING and m.id in entry["by"]:
                far = length2(entry["pos"][0] - m.pos[0], entry["pos"][1] - m.pos[1])
                near = far if near is None or far < near else near
        noticed = t - max(m.hit_at, m.mind.get("under", NEVER)) < rule["alarm_s"] \
            or (near is not None and near < shown(self.world, m)) \
            or (nav.get("done", False) and self.feared(m.pos[0], m.pos[1], more=-self.rule["arrive"]) is not None)
        if noticed and (note["mode"] == "go" or nav.get("done")) and t - note.get("fled", NEVER) > rule["alarm_s"]:
            if note["mode"] == "go" or t - note.get("fled", NEVER) > rule["hide_s"]:     # not at every hop
                self.tell("backs_off")
            note.update(mode="hide", t=t, fled=t, spot=self.hideaway())
            for old in ("nav", "mark"):
                m.mind.pop(old, None)
            nav = {}
        if note["mode"] == "hide":
            if not nav.get("done"):
                note["t"] = t
                return nav.get("goal", note["spot"])
            if t - note["t"] < rule["hide_s"]:
                return None
            note.update(mode="go", t=t)
            m.mind.pop("nav")
            nav = {}
        if nav.get("done"):
            return None
        if near is not None and near < self.outline(m.pos) * rule["margin"]:
            note["watch"] = t
        if t - note.get("watch", NEVER) < rule["alarm_s"]:
            return None
        if nav:
            return nav["goal"]
        goal = self.vantage(m.order["to"])
        if goal is None:                                    # they are everywhere there: look again later
            m.mind["nav"] = {"goal": m.pos[:2], "route": [], "t": t, "tries": 0, "bad": [], "done": True}
            note.update(mode="hide", t=t)
        return goal

    def outline(self, at) -> float:
        """From how far this machine is seen when it stands somewhere, quiet."""
        rule = self.world.catalog["sight"]
        return rule["base"] * rule["size"][self.spec.hull_id] \
            * (rule["in_wood"] if self.world.arena.in_wood(at[0], at[1]) else 1.0)

    def threats(self) -> list[tuple[float, list]]:
        """The eyes of the enemies this side remembers, the nearest first."""
        m = self.m
        out = [(length2(e["pos"][0] - m.pos[0], e["pos"][1] - m.pos[1]), [e["pos"][0], e["pos"][1], e["pos"][2] + 1.2])
               for e in self.known.values()
               if e["status"] == FIGHTING and self.t - e["t"] < self.rule["forget_s"]]
        out.sort()
        return out

    def hideaway(self) -> list[float]:
        """The nearest spot out of sight of those who may have noticed this scout and
        no nearer to them, else straight away from the nearest."""
        m, arena = self.m, self.world.arena
        eyes = [eye for _, eye in self.threats()[:3]]
        if m.hit_from is not None and self.t - m.hit_at < self.rule["alarm_s"]:
            x, y = m.pos[0] + 300 * m.hit_from[0], m.pos[1] + 300 * m.hit_from[1]
            eyes.insert(0, [x, y, arena.height(x, y) + 2.5])
        if not eyes:                                        # a shell from nobody knows where
            eyes = [[m.pos[0] + 300 * self.frame[0][0], m.pos[1] + 300 * self.frame[0][1], m.pos[2] + 5]]
        roof = self.spec.hull["clearance"] + self.spec.hull["height"] + self.spec.turret["height"]
        dx, dy = m.pos[0] - eyes[0][0], m.pos[1] - eyes[0][1]
        far = max(length2(dx, dy), 1.0)
        for spot in self.spots(m.pos[0], m.pos[1], 8):
            if length2(spot[0] - eyes[0][0], spot[1] - eyes[0][1]) > far - 15 and self.feared(*spot) is None and not any(
                    clear_line(self.world, eye, [*spot, arena.height(*spot) + roof]) for eye in eyes):
                return spot
        back, most = self.world.catalog["scout"]["back"], arena.size - 30
        return self.free_spot(min(max(m.pos[0] + dx / far * back, 30.0), most),
                              min(max(m.pos[1] + dy / far * back, 30.0), most))

    def vantage(self, to) -> list[float] | None:
        """The best spot to watch a place from: it sees the place and much round it,
        better in a wood, and is far enough from every enemy known. None if there is
        none."""
        world, m, rule = self.world, self.m, self.world.catalog["scout"]
        arena, spec, size = world.arena, self.spec, world.arena.size
        ground, foes = route.grid(world, self.car), [eye for _, eye in self.threats()]
        others = [o.mind["nav"]["goal"] for o in world.machines.values()
                  if o.side == m.side and o.id != m.id and o.status == FIGHTING and "nav" in o.mind]
        marks = [[to[0], to[1], arena.height(*to) + 1.5]]
        for k in range(8):
            s, c = sin_cos(k * PI / 4)
            x, y = min(max(to[0] + 150 * c, 0.0), size), min(max(to[1] + 150 * s, 0.0), size)
            marks.append([x, y, arena.height(x, y) + 1.5])
        tall = spec.hull["clearance"] + spec.hull["height"] + spec.turret["eye"]
        best = None
        for ring in range(int(rule["reach"] / 50) + 1):
            for k in range(12 if ring else 1):
                s, c = sin_cos(k * PI / 6)
                x, y = to[0] + 50 * ring * c, to[1] + 50 * ring * s
                if not (30 < x < size - 30 and 30 < y < size - 30) or arena.normal(x, y)[2] < 0.96 \
                        or ground.house_on(x, y, x + 0.1, y) \
                        or any(length2(x - o[0], y - o[1]) < 60 for o in others):
                    continue
                shows = self.outline((x, y))
                if any(length2(x - eye[0], y - eye[1]) < shows * rule["margin"] for eye in foes):
                    continue
                at, views = [x, y, arena.height(x, y) + tall], 0
                for i, mark in enumerate(marks):
                    if clear_line(world, at, mark):
                        views += 1 if i else 12
                worth = 8 * views + (30 if arena.in_wood(x, y) else 0) - 5 * ring \
                    - 0.1 * length2(x - m.pos[0], y - m.pos[1])
                if 50 * ring < shows:                       # whoever comes to the place would see it
                    worth -= 60
                if self.feared(x, y) is not None:           # only if there is no other
                    worth -= 1000
                if best is None or worth > best[0]:
                    best = (worth, [x, y])
        return None if best is None else best[1]

    # -- choosing ground

    def free_spot(self, x: float, y: float) -> list[float]:
        """The nearest ground to a place where nobody stands or is going to stand."""
        return next(self.spots(x, y, 5), [x, y])

    def spots(self, x: float, y: float, rings: int):
        """Ground to stand on around a place, the nearest first: rings a machine's room
        apart, beginning on this machine's own side."""
        world, m = self.world, self.m
        size, room = world.arena.size, self.rule["room"]
        ground = route.grid(world)
        others = [o.mind["nav"]["goal"] for o in world.machines.values()
                  if o.side == m.side and o.id != m.id and o.status == FIGHTING and "nav" in o.mind]
        others += [[o[1], o[2]] for o in self.around
                   if o[0] != m.id and o[3] * o[3] + o[4] * o[4] < 0.25]
        # round itself it begins on the side of its own edge: with one bearing for both, one side fell back forwards
        first = atan2(m.pos[1] - y, m.pos[0] - x) if x != m.pos[0] or y != m.pos[1] else PI if m.side == "a" else 0.0
        for ring in range(rings + 1):
            count = max(1, 6 * ring)
            for k in range(count):
                s, c = sin_cos(first + (k + 1) // 2 * (1 if k % 2 else -1) * 2 * PI / count)
                px, py = x + ring * room * c, y + ring * room * s
                if not (20 < px < size - 20 and 20 < py < size - 20) or ground.house_on(px, py, px + 0.1, py):
                    continue
                if world.arena.normal(px, py)[2] < 0.94 \
                        or any(length2(px - o[0], py - o[1]) < room - 2 for o in others):
                    continue
                yield [px, py]

    def cover(self, at) -> list[float]:
        """The nearest spot where the enemies known of see nothing of this machine, or
        nothing but its turret."""
        world, spec = self.world, self.spec
        threats = []
        for uid, entry in self.known.items():
            if uid in world.squads and not spec.turret["open"]:
                continue                                    # what rifles see does it no harm
            if entry["status"] == FIGHTING and self.t - entry["t"] < self.rule["forget_s"]:
                x, y, z = entry["pos"]
                threats.append((length2(x - at[0], y - at[1]), [x, y, z + 1.2]))
        threats.sort()
        if not threats:
            x, y = world.arena.hill["x"], world.arena.hill["y"]
            threats = [(0.0, [x, y, world.arena.height(x, y) + 2.5])]
        roof = spec.hull["clearance"] + spec.hull["height"]
        best = None
        for spot in self.spots(at[0], at[1], 7):
            far = length2(spot[0] - self.m.pos[0], spot[1] - self.m.pos[1]) \
                + length2(spot[0] - at[0], spot[1] - at[1])
            if self.feared(*spot) is not None:              # only if there is no other
                far += 10000
            if best is not None and far >= best[0]:
                continue
            ground = world.arena.height(*spot)
            low, high = [*spot, ground + 0.7 * roof], [*spot, ground + roof + spec.turret["height"]]
            if any(clear_line(world, eye, low) for _, eye in threats[:3]):
                continue
            shot = any(clear_line(world, eye, high) for _, eye in threats[:3])
            cost = far + (0 if shot else self.rule["blind_cover"])
            if best is None or cost < best[0]:
                best = (cost, spot)
        return best[1] if best is not None else self.free_spot(at[0], at[1])


def _draw(rng) -> float:
    """A bell-shaped draw with a standard deviation of 1 and no far outliers."""
    return rng.uniform(-1, 1) + rng.uniform(-1, 1) + rng.uniform(-1, 1)
