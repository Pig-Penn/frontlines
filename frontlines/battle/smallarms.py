"""Rifles, machine guns, and what a shell does to men (docs/battle-infantry-contracts.md 12.5).

``volley`` runs once a second and works out by dice what all the small arms fire of
that second does: first everybody chooses and aims, then everything strikes, so that
neither side shoots first. A squad notes in ``mind["aim"]`` whom it shoots at (``at``) and
when it last saw him (``seen``); a turret machine gun fires where its crew has laid it
(``mind["men"]``, see ``crew``). ``blast`` is a high explosive shell that bursts among men.

Every number is in the catalog's ``small_arms``. Fire has two strengths: what it can hit,
which falls off fast beyond a weapon's good range, and how much it frightens, which
falls off more slowly.
"""

from __future__ import annotations

from . import foot, rockets, works
from .damage import _Blow, _box, _face, _span, charged
from .maths import add, atan2, axes, length2, norm, scale, sub, to_body, to_world, unit
from .model import FIGHTING, Impact, Machine, Man, Squad, World, munition
from .sight import clear_line

NEVER = -1000.0


def ducks(world: World, machine: Machine) -> bool:
    """Whether this crew keeps its heads down under small arms fire."""
    return machine.mind.get("duck", NEVER) > world.t


def volley(world: World, rng) -> list[dict]:
    """One second of small arms fire."""
    events: list[dict] = []
    fires = [_squad_fires(world, squad) for squad in world.squads.values() if squad.status == FIGHTING]
    fires += [_turret_fires(world, m) for m in world.machines.values() if m.status == FIGHTING and "men" in m.mind]
    fires += [_turret_fires(world, b.aft) for b in world.boats.values()
              if b.aft is not None and b.aft.status == FIGHTING and "men" in b.aft.mind]
    for fire in fires:
        if fire is not None:
            fire.strike(rng, events)
    for m in world.machines.values():
        if "duck" in m.mind and (m.status != FIGHTING or m.mind["duck"] <= world.t):
            m.mind.pop("duck")
            if m.status == FIGHTING:
                events.append(_duck(world, m, "off", None))
    return events


def _duck(world: World, m: Machine, state: str, by: str | None) -> dict:
    return {"type": "duck", "t": round(world.t, 3), "unit": m.id, "state": state, "by": by, "pos": _rounded(m.pos)}


def _rounded(pos) -> list[float]:
    return [round(v, 2) for v in pos]


def strength(world: World, kind: str, far: float) -> tuple[float, float]:
    """What one weapon can hit and how much it frightens at this range, its weight
    included: full at its good range, a little more nearer by, nothing beyond its reach."""
    rule = world.catalog["small_arms"]
    gun = rule[kind]
    if far <= gun["good"]:
        much = gun["weight"] * (1 + rule["harm"]["close"] * (1 - far / gun["good"]))
        return much, much
    share = max(0.0, (gun["reach"] - far) / (gun["reach"] - gun["good"]))
    return gun["weight"] * share * share, gun["weight"] * share


# -- who fires at whom ---------------------------------------------------------------

def _squad_fires(world: World, squad: Squad) -> "_Fire | None":
    """Choose a target for the squad, and gather the men who can fire at it now."""
    if squad.team is not None:
        from . import crewed                                # which builds on ``foot``
        if not crewed.rifles_fire(world, squad):
            return _gun_fires(world, squad)
        _cools(world, squad)
    mind, order, t = squad.mind, squad.order.get("fire", "free"), world.t
    if order == "hold" or (order == "return" and t - squad.hit_at >= world.catalog["crew"]["return_s"]):
        mind.pop("aim", None)
        return None
    for _, uid, seen in _targets(world, squad):
        fire = _Fire(world, squad.id, "rifles", uid)
        line = fire.load(squad)
        if line:
            mind["aim"] = {"at": uid, "seen": seen}
            if not fire.guns:
                return None                                 # all on the move
            squad.fired_at = t
            return fire
    mind.pop("aim", None)
    return None


def _cools(world: World, squad: Squad) -> None:
    """A second without fire for a team's machine gun, up or carried."""
    from . import crewed
    gun, team = crewed.table(world, squad), squad.team
    team["hot"] = max(0.0, team["hot"] - gun["hot_s"] / gun["cool_s"]) if "hot_s" in gun else 0.0
    if team["hot"] < 1e-9 and squad.mind.pop("hot", False):
        team["hot"] = 0.0
        crewed.tell(world, squad, "cool")


def _gun_fires(world: World, squad: Squad) -> "_Fire | None":
    """A team's machine gun (17.4), if it is up: its fire of this second, and its heat."""
    from . import crewed
    gun, team, mind = crewed.table(world, squad), squad.team, squad.mind
    if "he" in gun:                                         # a mortar: see ``mortars``
        mind.pop("aim", None)                               # which their rifles left
        return None
    fire = _gun_aims(world, squad, gun) if crewed.ready(world, squad) and "hot" not in mind else None
    if fire is not None and len(squad.up()) == 1 and int(world.t + 0.5) % 2:
        fire = None                                         # he sees to the belt
    if fire is None:
        _cools(world, squad)
        return None
    squad.fired_at = world.t
    team["rounds"] += 1
    if "hot_s" in gun:
        team["hot"] += 1.0
        if team["hot"] >= gun["hot_s"]:
            mind["hot"] = True
            crewed.tell(world, squad, "hot")
    return fire


def _gun_aims(world: World, squad: Squad, gun: dict) -> "_Fire | None":
    """Choose for a team's machine gun, among all that its side sees and it has a clear line to: what its order names, what lies within its arc, men on their feet in the open,
    and then what it can hurt most. For what lies outside its arc the team brings it round first."""
    from . import crewed
    rule, mind, team, t = world.catalog["small_arms"], squad.mind, squad.team, world.t
    old, fire_rule = mind.get("aim"), squad.order.get("fire", "free")
    if fire_rule == "hold" or (fire_rule == "return" and t - squad.hit_at >= world.catalog["crew"]["return_s"]):
        mind.pop("aim", None)
        return None
    gunner = crewed.gunner(world, squad)
    at, kind, found = foot.eyes_of(world, gunner), crewed.kind_of(world, squad), []
    for uid, entry in world.known[squad.side].items():
        if world.unit(uid).status != FIGHTING or not foot.soft(world, uid):
            continue
        seen = t if entry["seen"] else old["seen"] if old is not None and old["at"] == uid else NEVER       # whoever sees him
        dx, dy = entry["pos"][0] - at[0], entry["pos"][1] - at[1]
        far, bearing = length2(dx, dy), atan2(dy, dx)
        if t - seen > rule["keep_s"] or far >= gun["reach"] or not still_there(world, uid, entry) \
                or not crewed.may_point(world, squad, bearing):
            continue
        worth = strength(world, kind, min(far, 0.95 * gun["reach"]))[0] * rule["worth"][_sort(world, uid, -dx, -dy, far)] \
            * (1.5 if old is not None and old["at"] == uid else 1.0)
        found.append((uid != squad.order.get("target"), abs(crewed.off(team, bearing)) > gun["arc"], not _upright(world, uid),
                      -worth, uid, seen, bearing))
    found.sort()
    for _, outside, _, _, uid, seen, bearing in found[:5]:
        fire = _Fire(world, squad.id, "mg", uid)
        marks = foot.points(world, fire.foe) if uid in world.squads \
            else [add(fire.foe.pos, to_world(axes(fire.foe.rot), world.spec(fire.foe).turret_at))]
        mark = next((mark for mark in marks if clear_line(world, at, mark, (uid,))), None)
        if mark is None or own_men_between(world, squad.side, squad.id, at, mark):
            continue
        mind["aim"] = {"at": uid, "seen": seen}
        if outside:
            crewed.turn_to(world, squad, bearing)
            return None
        mind["laid"] = crewed.off(team, atan2(mark[1] - team["y"], mark[0] - team["x"]))
        hits, scares = strength(world, kind, length2(mark[0] - at[0], mark[1] - at[1]))
        share = (rule["harm"]["hurt"] if gunner.state == "hurt" else 1.0) * (rule["harm"]["pinned"] if squad.pinned else 1.0)
        fire.guns.append((at, hits * share, scares * share, mark))
        fire.beats = True
        return fire if scares > 0 else None
    mind.pop("aim", None)
    return None


def _upright(world: World, uid: str) -> bool:
    """Whether a third of a squad's men are on their feet in the open."""
    squad = world.squads.get(uid)
    if squad is None:
        return False
    men, bare = squad.up(), 0
    for man in men:
        bare += man.pose in ("stand", "run") and not world.arena.in_wood(man.x, man.y) and not (world.works and works.hidden(world, man))
    return 3 * bare >= max(1, len(men))


def _targets(world: World, squad: Squad) -> list[tuple[float, str, float]]:
    """The enemies rifles can do something about, the best first, at most three."""
    rule, known, t = world.catalog["small_arms"], world.known[squad.side], world.t
    old, wanted, found = squad.mind.get("aim"), squad.order.get("target"), []
    x, y = squad.at()
    reach = rule["mg"]["reach"]
    if "go" in squad.mind and squad.order["action"] == "attack" \
            and t - squad.hit_at >= world.catalog["crew"]["return_s"]:
        reach = rule["opens"]                               # nobody on his way to a target gives himself away from afar
    for uid, entry in known.items():
        foe = world.unit(uid)
        if foe.status != FIGHTING or not foot.soft(world, uid):
            continue
        seen = t if foot.sees(world, squad, uid) else old["seen"] if old is not None and old["at"] == uid else NEVER
        if t - seen > rule["keep_s"] or not still_there(world, uid, entry):
            continue                                        # it fires on for a while where they went down
        dx, dy = x - entry["pos"][0], y - entry["pos"][1]
        far = length2(dx, dy)
        worth, _ = strength(world, "rifle", min(far, 0.95 * rule["rifle"]["reach"]))
        if far >= reach:
            continue
        worth *= rule["worth"][_sort(world, uid, dx, dy, far)] * (1.5 if old is not None and old["at"] == uid else 1.0)
        found.append((-worth - (100 if uid == wanted else 0), uid, seen))
    found.sort()
    return found[:3]


def _sort(world: World, uid: str, dx: float, dy: float, far: float) -> str:
    """What kind of a target this is from (dx, dy) off it."""
    if uid in world.squads:
        return "squad"
    m = world.machines[uid]
    if not world.spec(m).shielded:
        return "open"
    f = _box(world.spec(m), m, "turret")[0][0]
    return "front" if dx * f[0] + dy * f[1] > 0.77 * far else "gun"


def still_there(world: World, uid: str, entry: dict) -> bool:
    """Whether a unit is about where it was last seen."""
    x, y = world.squads[uid].at() if uid in world.squads else world.machines[uid].pos[:2]
    return length2(x - entry["pos"][0], y - entry["pos"][1]) < 15


def own_men_between(world: World, side: str, skip: str, a, b, wide: float = 2.0) -> bool:
    """Whether men of this side who are on their feet are in the line of fire."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = max(dx * dx + dy * dy, 1.0)
    for squad in world.squads_of(side):
        if squad.id == skip:
            continue
        for man in squad.up():
            ex, ey = man.x - a[0], man.y - a[1]
            t = (ex * dx + ey * dy) / square
            if man.pose in ("stand", "run") and 0 < t < 1 and length2(ex - dx * t, ey - dy * t) < wide:
                return True
    return False


def _turret_fires(world: World, m: Machine) -> "_Fire | None":
    men = m.mind["men"]
    if not men.get("on") or world.squads[men["at"]].status != FIGHTING:
        return None
    fire = _Fire(world, m.id, "mg", men["at"])
    at = add(m.pos, to_world(axes(m.rot), world.spec(m).turret_at))
    x, y = fire.foe.at()
    hits, scares = strength(world, "turret_mg", length2(x - at[0], y - at[1]))
    if scares <= 0:
        return None
    fire.guns.append((at, hits * men["on"], scares * men["on"], men["spot"]))
    m.fired_at = world.t
    return fire


class _Fire:
    """What one unit fires at another in one second."""

    def __init__(self, world: World, by: str, what: str, at: str):
        self.world, self.by, self.what, self.at = world, by, what, at
        self.rule = world.catalog["small_arms"]
        self.foe = world.unit(at)
        self.beats = False                      # whether it beats the ground about its target too (17.4)
        self.guns: list[tuple] = []             # who fires: (place, what it hits, how it frightens, what he sees)

    def load(self, squad: Squad) -> bool:
        """Fill ``guns`` with the men who can fire. False if nobody has a free line."""
        world, foe = self.world, self.foe
        if isinstance(foe, Squad):
            marks = foot.points(world, foe)
        else:
            marks = [add(foe.pos, to_world(axes(foe.rot), world.spec(foe).turret_at))]
        if own_men_between(world, squad.side, squad.id, squad.at(), marks[len(marks) // 2]):
            return False
        men = [man for man in squad.up() if man.gun in ("rifle", "mg") and not rockets.loads(world, squad, man)]
        line = False
        if not men:
            return False
        steady = [man for man in men if foot.can_fire(man) and (not world.works or works.at_slit(world, man))]
        for i, man in enumerate(steady or [men[0], men[len(men) // 2], men[-1]]):
            at = foot.eyes_of(world, man)
            mark = next((mark for mark in marks[i % len(marks):] + marks[:i % len(marks)]
                         if clear_line(world, at, mark, (self.at,))), None)
            if mark is None:
                continue
            line = True
            hits, scares = strength(world, man.gun, length2(mark[0] - at[0], mark[1] - at[1]))
            if steady and scares > 0:
                share = (self.rule["harm"]["hurt"] if man.state == "hurt" else 1.0) \
                    * (self.rule["harm"]["pinned"] if squad.pinned else 1.0)
                self.guns.append((at, hits * share, scares * share, mark))
        return line

    def total(self) -> tuple[float, float]:
        hits = scares = 0.0
        for _, hit, scare, _ in self.guns:
            hits, scares = hits + hit, scares + scare
        return hits, scares

    def strike(self, rng, events: list) -> None:
        if self.foe.status != FIGHTING:                     # somebody else's fire was enough
            return
        second = int(self.world.t + 0.5)
        at, _, _, to = self.guns[second % len(self.guns)]
        if isinstance(self.foe, Squad):                     # among them, not always at the same man
            to = [to[0] + rng.uniform(-2, 2), to[1] + rng.uniform(-2, 2), to[2]]
        events.append({"type": "burst", "t": round(self.world.t, 3), "unit": self.by, "with": self.what,
                       "at": self.at, "pos": _rounded(at), "to": _rounded(to)})
        (self.on_squad if isinstance(self.foe, Squad) else self.on_crew)(rng, events)
        if self.beats:
            self.beside()

    def middle(self) -> list[float]:
        x = y = z = 0.0
        for at, _, _, _ in self.guns:
            x, y, z = x + at[0], y + at[1], z + at[2]
        n = len(self.guns)
        return [x / n, y / n, z / n]

    def on_squad(self, rng, events: list) -> None:
        """Every man is hit by chance: by how he stands and what he has before him."""
        world, squad, rule = self.world, self.foe, self.rule["harm"]
        at, (hits, scares) = self.middle(), self.total()
        up, bare, near, struck = squad.up(), 0.0, 0.0, []
        for i, man in enumerate(squad.men):
            if man.state == "down":
                continue
            open_ = _open(world, at, man) * rule["pose"][man.pose]
            bare += open_ / len(up)
            near += (1.0 if open_ > 0 else rule["past"]) / len(up)      # or it only passes over him
            roll, bad = rng.random(), rng.random()
            if roll < rule["each"] * hits * open_:
                struck.append((i, bad < rule["down"]))
        fright = scares * rule["fright"] * (rule["least"] * near + (1 - rule["least"]) * bare) + rule["loss"] * len(struck)
        if world.works:
            fright *= works.steady(world, squad)
        x, y, z = foot.middle(world, squad)
        foot.strain(world, squad, fright, unit([at[0] - x, at[1] - y, at[2] - z]), self.by)
        for i, down in struck:
            events += foot.wound(world, squad, i, down, self.by)
        events += foot.settle(world, squad, self.by)

    def beside(self) -> None:
        """Men of other enemy squads close to the line of fire near its target are frightened too, and not harmed."""
        world, rule, crews = self.world, self.rule["harm"], self.world.catalog["squads"]["crewed"]
        at, _, scares, to = self.guns[0]
        dx, dy = to[0] - at[0], to[1] - at[1]
        far = max(length2(dx, dy), 0.1)
        dx, dy = dx / far, dy / far
        for squad in world.squads.values():
            if squad.status != FIGHTING or squad.id == self.at or squad.side == world.squads[self.by].side:
                continue
            men, felt = squad.up(), 0.0
            for man in men:
                along, out = (man.x - at[0]) * dx + (man.y - at[1]) * dy, (man.y - at[1]) * dx - (man.x - at[0]) * dy
                if abs(along - far) < crews["past"] and abs(out) < crews["beside"]:
                    open_ = _open(world, at, man) * rule["pose"][man.pose]
                    felt += (rule["least"] * (1.0 if open_ > 0 else rule["past"]) + (1 - rule["least"]) * open_) / len(men)
            if felt > 0:
                calm = works.steady(world, squad) if world.works else 1.0
                x, y, z = foot.middle(world, squad)
                foot.strain(world, squad, scares * rule["fright"] * felt * crews["share"] * calm,
                            unit([at[0] - x, at[1] - y, at[2] - z]), self.by)

    def on_crew(self, rng, events: list) -> None:
        """The crew of a gun or an open turret ducks, and whoever is not behind the shield
        or below the walls may be hit."""
        world, m, rule = self.world, self.foe, self.rule
        spec, t = world.spec(m), world.t
        frame, centre, half = _box(spec, m, "turret")
        seats = [seat for seat in spec.seats if seat in spec.turret["inside"]]
        bare = {seat: 0.0 for seat in seats}
        for at, hits, _, _ in self.guns:
            p = to_body(frame, sub(at, centre))
            if world.works:                                 # sandbags beside the shield
                hits *= 1 - works.crews_shelter(world, m, at)
            for seat in seats:
                b = spec.turret["inside"][seat]
                to = sub([b[i] * half[i] for i in range(3)], p)
                span = _span(p, to, (0.0, 0.0, 0.0), half) if spec.shielded else None
                if span is None or _face(span[2], to) != "front":
                    bare[seat] += hits * rule["harm"]["crew" if spec.shielded else "walls"]
        if rng.random() < rule["duck"]["odds"] * self.total()[0]:
            if not ducks(world, m) and "duck" not in m.mind:
                events.append(_duck(world, m, "on", self.by))
            m.mind["duck"] = t + rule["duck"]["s"]
            m.hit_at, m.hit_from = t, unit(sub(self.middle(), m.pos))
            if m.fire == 0:                                 # else the fire is still another's work
                m.hit_by = self.by
        m.mind["under"] = t
        blow = _Blow(world, rng, self.by)
        for seat in seats:
            roll, bad = rng.random(), rng.random()
            if roll < rule["harm"]["each"] * bare[seat] and m.crew[seat] != "lost":
                blow.harm(m, seat, bad < rule["harm"]["down"])
        blow.settle(m)
        events += blow.events


def _open(world: World, at, man: Man) -> float:
    """What share of the fire from ``at`` can reach a man."""
    if not clear_line(world, at, foot.body_of(world, man)):
        return 0.0
    return 1 - foot.cover(world, man.x, man.y, at)


# -- shells ----------------------------------------------------------------------------

def blast(world: World, impact: Impact, rng) -> list[dict]:
    """A high explosive shell or a rocket bursts: men near it are hit, the squad is shaken.
    The men of the side that fired it are no better off."""
    shell, events = impact.shell, []
    kind = munition(world.catalog, shell)
    if impact.what in ("gone", "water") or not (shell.ammo == "he" or charged(kind, shell.ammo)):
        return events
    rule, size = world.catalog["small_arms"]["burst"], kind["he"]["blast"]
    reach, noise = size * rule["reach"], size * rule["shakes"]
    at = [impact.pos[0], impact.pos[1], impact.pos[2] + 0.5]
    way = scale(unit(impact.vel), -1)
    for squad in world.squads.values():
        if squad.status != FIGHTING:
            continue
        near, struck = noise, []
        for i, man in enumerate(squad.men):
            if man.state == "down":
                continue
            far = length2(man.x - at[0], man.y - at[1])
            near = min(near, far)
            if far >= reach:
                continue
            roll, bad, share = rng.random(), rng.random(), 1 - far / reach
            z = world.arena.height(man.x, man.y)
            if world.works:
                share *= works.splinters(world, impact, man)
            if roll < share * rule["odds"] * (rule["lying"] if man.pose == "lie" else 1.0) \
                    * (rule["trees"] if world.arena.in_wood(man.x, man.y) else 1.0) \
                    and norm([man.x - at[0], man.y - at[1], z - impact.pos[2]]) < reach \
                    and (works.among(world, impact, man) or clear_line(world, at, foot.body_of(world, man), (impact.unit,))):
                struck.append((i, bad < share + rule["down"]))
        if near < noise:
            calm = works.steady(world, squad) if world.works and not works.with_them(world, impact, squad) else 1.0
            foot.strain(world, squad, rule["fright"] * (1 - near / noise) * calm
                        + world.catalog["small_arms"]["harm"]["loss"] * len(struck), way, shell.by)
            for i, down in struck:
                events += foot.wound(world, squad, i, down, shell.by)
            events += foot.settle(world, squad, shell.by)
    return events
