"""Scripted commanders for battle mode: free, deterministic, and each with a way
of its own (docs/battle-contracts.md section 8).

- ``hunter``: fast tanks with long guns. Comes round one side of the hill and
  goes for whatever is seen, several on one.
- ``ambusher``: hidden guns that cover the hill, and a few tanks behind them
  that strike once the enemy has shown himself.
- ``steady``: heavy and medium tanks that keep together, take the hill and hold
  it against all comers.
- ``raider``: cars that look for the enemy and go round him, while the tanks wait
  under cover for what they find.
- ``combined``: rifle squads that go through cover for the enemy's guns and rocket squads
  in ambush on both sides of the hill, while the tanks wait out of sight behind it until
  the guns are busy or the enemy is on the hill.

A commander remembers nothing: its orders follow from the ``View`` alone, so a
battle taken up from any round goes on the same.
"""

from __future__ import annotations

from .damage import can_move, can_shoot
from .maths import length2
from .model import FIGHTING, Arena, Machine, Squad, View, World
from .sight import clear_line

STYLES = ("hunter", "ambusher", "steady", "raider", "combined")
FRESH_S = 75.0              # an enemy seen this lately is worth going after
ROCKETS = "Rockets"         # the squads of ``combined`` that get orders for rockets, by the name of their design


def _plates(hull: tuple, turret: tuple) -> dict:
    faces = ("front", "side", "rear")
    return {"hull": dict(zip(faces, hull)), "turret": dict(zip(faces, turret))}


def _tank(name: str, hull: str, engine: str, tracks: str, turret: str, gun: str, armour: dict) -> dict:
    return {"name": name, "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
            "armour": armour}


DESIGNS = {
    "hunter": [
        _tank("Hunter", "medium", "e300", "standard", "medium", "75l", _plates((95, 30, 15), (105, 30, 20))),
        _tank("Hound", "light", "e200", "standard", "small", "50", _plates((35, 15, 10), (35, 15, 10))),
    ],
    "ambusher": [
        {"name": "Hedge gun", "hull": "mount", "turret": "shield", "gun": "75l",
         "armour": {"turret": {"front": 20}}},
        _tank("Striker", "medium", "e300", "standard", "medium", "75l", _plates((80, 35, 25), (90, 40, 30))),
    ],
    "steady": [
        _tank("Bulwark", "heavy", "e500", "wide", "large", "88", _plates((110, 60, 40), (120, 60, 45))),
        _tank("Trooper", "medium", "e300", "standard", "medium", "75l", _plates((80, 35, 25), (90, 40, 30))),
        _tank("Runner", "light", "e100", "standard", "small", "37", _plates((25, 10, 10), (25, 10, 10))),
    ],
    "raider": [
        _tank("Hunter", "medium", "e300", "standard", "medium", "75l", _plates((95, 30, 15), (105, 30, 20))),
        _tank("Raider", "armoured_car", "e200", "tyres", "small", "50", _plates((30, 10, 10), (30, 15, 10))),
        _tank("Scout", "scout_car", "e200", "tyres", "open", "20", _plates((15, 10, 10), (15, 10, 10))),
    ],
    "combined": [
        _tank("Hunter", "medium", "e300", "standard", "medium", "75l", _plates((95, 30, 15), (105, 30, 20))),
        {"name": "Rifles", "hull": "squad", "weapon": "rifles"},
        {"name": ROCKETS, "hull": "squad", "weapon": "rockets"},
    ],
}


RIFLES, AT_RIFLES = "Rifles", "AT rifles"
_MEN = {RIFLES: "rifles", ROCKETS: "rockets", AT_RIFLES: "at_rifles"}      # design -> weapon
SQUADS = {                  # what the four older ones bring since they have infantry, in this order
    "hunter": (RIFLES, RIFLES),
    "ambusher": (RIFLES, RIFLES, ROCKETS),
    "steady": (AT_RIFLES, ROCKETS),
    "raider": (ROCKETS, ROCKETS),
}
MACHINES = {                # and the machines that leaves points for
    "hunter": [_tank("Hunter", "medium", "e300", "standard", "medium", "75l", _plates((110, 30, 15), (125, 30, 20))),
               DESIGNS["hunter"][1]],
    "ambusher": [DESIGNS["ambusher"][0],
                 _tank("Striker", "medium", "e300", "standard", "medium", "75l", _plates((85, 30, 20), (90, 35, 25)))],
    "steady": [
        _tank("Bulwark", "heavy", "e500", "wide", "large", "88", _plates((120, 40, 25), (155, 40, 30))),
        _tank("Trooper", "medium", "e300", "standard", "medium", "75l", _plates((80, 30, 20), (90, 35, 20)))],
    "raider": DESIGNS["raider"][:2],
}


class ScriptedCommander:
    """``infantry`` off gives the four older commanders the forces they had before infantry,
    and those play as they did: how a battle is led follows from what is on the field,
    so an old battle goes on as it was begun."""

    def __init__(self, name: str, infantry: bool = True):
        if name not in STYLES:
            raise ValueError(f"unknown scripted commander {name!r}; choose one of {', '.join(STYLES)}")
        self.name = name
        self.infantry = infantry
        self.waits = True       # whether the tanks of ``combined`` give the squads their time
        self.ambush = False     # whether they keep to the plan with rockets when there are none

    def build(self, catalog: dict, arena: Arena, side: str) -> dict:
        ahead = 1 if side == "a" else -1
        x = arena.zones[side][1] - 100 if side == "a" else arena.zones[side][0] + 100
        y = arena.hill["y"]
        if self.infantry and self.name in SQUADS and "squads" in catalog:
            return _with_squads(self.name, catalog, arena, side, x, y)
        if self.name == "hunter":
            flank = _low_side(arena)
            force = [(name, [x, y + flank * (60 + 40 * i)])
                     for i, name in enumerate(("Hunter", "Hunter", "Hunter", "Hound", "Hound"))]
            plan = "Come round the low side of the hill together and hunt them down one by one."
        elif self.name == "steady":
            force = [("Bulwark", [x, y]), ("Trooper", [x, y + 40]), ("Trooper", [x, y - 40]),
                     ("Runner", [x - 40 * ahead, y])]
            plan = "Keep together, take the hill, and let them come."
        elif self.name == "raider":
            force = [("Hunter", [x, y]), ("Hunter", [x, y + 40]), ("Hunter", [x, y - 40]),
                     ("Raider", [x, y + 110 * _low_side(arena)]),
                     ("Scout", [x + 60 * ahead, y + 80]), ("Scout", [x + 60 * ahead, y - 80])]
            plan = "The cars find them and go round; the tanks wait for what they find."
        elif self.name == "combined":
            force = [("Hunter", [x + 40 * ahead, y + dy]) for dy in (0, 40, -40)]
            squads = [("Rifles", spot) for spot in _start_spots(catalog, arena, side, 4)]
            front = x + ahead * (90 + catalog["squads"]["ahead"])
            for left in (1, -1):                            # of the two on each side of the hill, the one nearest to it
                half = [i for i, (_, spot) in enumerate(squads) if (spot[1] - y) * left > 0]
                if half:
                    squads[min(half, key=lambda i: abs(squads[i][1][1] - y))] = (ROCKETS, [front, y + 60 * left])
            force += squads
            plan = "The rifles look for guns, the rockets lie in wait beside the hill, and the tanks wait behind it."
        else:
            force = [("Hedge gun", spot) for spot in _gun_spots(catalog, arena, side, 4)]
            force += [(name, [x - 80 * ahead, y + dy])
                      for name, dy in (("Striker", 60), ("Striker", -60))]
            plan = "Hidden guns watch the hill; the tanks strike when the enemy shows himself."
        return _build(DESIGNS[self.name], force, plan)

    def command(self, view: View) -> dict:
        staff = _Staff(view)
        if self.name == "combined":
            orders = _combined(staff, self.waits, self.ambush)
        elif view.squads:                                   # it brought some, whatever is left of them
            alone, staff.crest = _last_men(staff), True
            _share_out(staff)
            orders = alone or {"hunter": _hunter_and_men, "ambusher": _ambusher_and_men,
                               "steady": _steady_and_men, "raider": _raider_and_men}[self.name](staff)
        else:
            orders = {"hunter": _hunter, "ambusher": _ambusher, "steady": _steady, "raider": _raider}[self.name](staff)
        return {"orders": orders + staff.sweep, "plan": staff.plan}


def _build(designs: list[dict], force: list[tuple], plan: str) -> dict:
    return {"designs": designs, "plan": plan,
            "force": [{"design": name, "at": [round(at[0], 1), round(at[1], 1)]} for name, at in force]}


def _with_squads(name: str, catalog: dict, arena: Arena, side: str, x: float, y: float) -> dict:
    """The forces of the four older commanders with infantry; (x, y) is the middle of their line."""
    ahead, low, men = 1 if side == "a" else -1, _low_side(arena), SQUADS[name]
    front = x + ahead * (90 + catalog["squads"]["ahead"])
    if name == "hunter":
        force = [("Hunter", [x, y + low * (60 + 40 * i)]) for i in range(3)] + [("Hound", [x, y + low * 180])]
        plan = "Rifles beat the ground beside the hill; then round its low side together, and hunt them down."
    elif name == "steady":
        force = [(design, [x + 40 * ahead, y + dy]) for design, dy in (("Bulwark", 0), ("Trooper", 40), ("Trooper", -40))]
        plan = "Take the hill together and stay behind its crest; the men beside it stop who comes round."
    elif name == "raider":
        force = [("Hunter", [x, y + dy]) for dy in (0, 40, -40)] + [("Raider", [x, y + 110 * low])]
        plan = "Rockets lie in wait by the hill, the car goes round them, and the tanks strike at what it finds."
    else:
        guns = _gun_spots(catalog, arena, side, 3)
        force = [("Hedge gun", spot) for spot in guns] + [("Striker", [x - 80 * ahead, y + dy]) for dy in (60, -60)]
        plan = "Hidden guns watch the hill, men guard the guns, and rockets and tanks strike at who comes."
    others = [design for design in men if design != ROCKETS]
    spots = _guard_spots(catalog, arena, side, guns, len(others)) if name == "ambusher" else \
        _start_spots(catalog, arena, side, max(2, len(others)))
    if name != "ambusher":                                  # the low side is where most of them come round
        spots.sort(key=lambda p: -low * (p[1] - y))
    sides = [low, -low]
    for design in men:
        force.append((design, spots.pop(0) if design != ROCKETS else [front, y + 60 * sides.pop(0)]))
    return _build(MACHINES[name] + [{"name": design, "hull": "squad", "weapon": _MEN[design]}
                                    for design in sorted(set(men))], force, plan)


def _guard_spots(catalog: dict, arena: Arena, side: str, guns: list, count: int) -> list[list[float]]:
    """Where squads lie to keep others from the guns: a little ahead of them and to their sides, in a
    wood or where the hill does not look."""
    field, hill, ahead = World(0, catalog, arena, {}, {}), arena.hill, 1 if side == "a" else -1
    top = [hill["x"], hill["y"], arena.height(hill["x"], hill["y"]) + 2.5]
    found = []
    for gx, gy in guns:
        for u in range(-1, 6):
            for v in range(-5, 6):
                x, y = gx + 14.0 * u * ahead, gy + 14.0 * v
                near = min(length2(x - a, y - b) for a, b in guns)
                if not 30 < y < arena.size - 30 or near < 25 or arena.normal(x, y)[2] < 0.95:
                    continue
                hidden = not clear_line(field, top, [x, y, arena.height(x, y) + 0.7])
                found.append((0.5 * abs(near - 45) - 60 * arena.in_wood(x, y) - 40 * hidden - 0.2 * (x - gx) * ahead, x, y))
    found.sort()
    spots: list[list[float]] = []
    for apart in (70, 40, 20, 0):
        for _, x, y in found:
            if len(spots) < count and all(length2(x - a, y - b) >= apart for a, b in spots) and [x, y] not in spots:
                spots.append([x, y])
    while len(spots) < count:
        spots.append([guns[0][0] + 30 * ahead, guns[0][1] + 20 * len(spots)])
    return spots


def _low_side(arena: Arena) -> int:
    """The side of the hill where the ground lies lower: 1 for north, -1 for south."""
    x, y = arena.hill["x"], arena.hill["y"]
    high = [0.0, 0.0]
    for dx in range(-300, 301, 50):
        for dy in range(80, 261, 45):
            high[0] += arena.height(x + dx, y - dy)
            high[1] += arena.height(x + dx, y + dy)
    return 1 if high[1] <= high[0] else -1


def _gun_spots(catalog: dict, arena: Arena, side: str, count: int) -> list[list[float]]:
    """Places in the side's zone from where a gun sees the hill and is hard to see:
    at the edge of a wood if there is one, 40 m or more apart."""
    field = World(0, catalog, arena, {}, {})
    low, high = arena.zones[side]
    hill = arena.hill
    found = []
    for i in range(1, 64):
        for j in range(4, 61):
            x, y = i * 16.0, j * 16.0
            if not low + 10 <= x <= high - 10:
                continue
            far = length2(x - hill["x"], y - hill["y"])
            if far > 430 or arena.normal(x, y)[2] < 0.98:
                continue
            eye = [x, y, arena.height(x, y) + 1.2]
            views = 0
            for dx, dy in ((0, 0), (30, 0), (-30, 0), (0, 30), (0, -30)):
                a, b = hill["x"] + dx, hill["y"] + dy
                views += clear_line(field, eye, [a, b, arena.height(a, b) + 1.5])
            if views >= 3:
                found.append((far - 25 * views - (180 if arena.in_wood(x, y) else 0), x, y))
    found.sort()
    spots: list[list[float]] = []
    for _, x, y in found:
        if len(spots) < count and all(length2(x - a, y - b) >= 40 for a, b in spots):
            spots.append([x, y])
    x = high - 30 if side == "a" else low + 30
    while len(spots) < count:                       # nowhere to see it from: a line in front
        spots.append([x, hill["y"] + (len(spots) - 1.5) * 50])
    return spots


def _start_spots(catalog: dict, arena: Arena, side: str, count: int) -> list[list[float]]:
    """Where squads wait for the battle to begin: well ahead of the zone, two on each side
    of the hill, in a wood or in a hollow that the hill does not look into."""
    field, hill, ahead = World(0, catalog, arena, {}, {}), arena.hill, 1 if side == "a" else -1
    edge, reach = arena.zones[side][1 if side == "a" else 0], catalog["squads"]["ahead"]
    top = [hill["x"], hill["y"], arena.height(hill["x"], hill["y"]) + 2.5]
    found = []
    for i in range(6):
        for j in range(26):
            x, y = edge + ahead * (reach - 10 - 16 * i), hill["y"] + 24 * (j - 12.5)
            if not 30 < y < arena.size - 30:
                continue
            hidden = not clear_line(field, top, [x, y, arena.height(x, y) + 0.7])
            found.append((16 * i + 0.4 * abs(abs(y - hill["y"]) - 270) - 60 * arena.in_wood(x, y) - 50 * hidden, x, y))
    found.sort()
    spots: list[list[float]] = []
    for most, apart in ((count // 2, 50), (count, 30), (count, 0)):
        for _, x, y in found:
            if len(spots) < count and all(length2(x - a, y - b) >= apart for a, b in spots) \
                    and len([b for _, b in spots if (b > hill["y"]) == (y > hill["y"])]) < most:
                spots.append([x, y])
    return spots


# -- orders ----------------------------------------------------------------------------

def _beat(view: View) -> int:
    """Half minutes played. The plans go by this and not by the round, so they
    are the same battle plans whatever the length of a round."""
    return int(view.t) // 30


class _Staff:
    """What a commander works out from a view before giving orders."""

    def __init__(self, view: View):
        self.view = view
        self.plan = ""
        self.crest = False      # whether tanks on the hill stay behind its crest, as those with infantry do
        fit = [m for m in view.machines if m.status == FIGHTING and can_move(m)]
        self.tanks = [m for m in fit if can_shoot(m)]
        self.toothless = [m for m in fit if not can_shoot(m)]
        self.foes = {uid: e for uid, e in view.known.items()
                     if e["status"] == FIGHTING and (e["seen"] or view.t - e["t"] < FRESH_S)}
        self.ahead = 1 if view.side == "a" else -1
        self.hill = view.arena.hill
        men = {uid: e for uid, e in self.foes.items() if e["hull"] == "squad"}
        self.foes = {uid: e for uid, e in self.foes.items() if uid not in men}
        self.men, self.armour = men, list(self.tanks)       # all that drive and shoot, those sent at men too
        self.sweep = self.against(men) if men or "stopped" in view.hill else []

    def against(self, men: dict) -> list[dict]:
        """Orders for the tanks that deal with infantry. Machines come first: while some
        are known at most half of the tanks do, and only for squads on the hill or near
        one of the guns; the others are not worth the way. If somebody unseen stops the
        clock, one tank looks for him. These tanks are then no longer in ``tanks``."""
        guns = [m.pos for m in self.view.machines if m.status == FIGHTING and self.view.specs[m.spec[2:]].fixed]
        orders, most = [], len(self.tanks) // 2 if self.foes else len(self.tanks)

        def far(uid: str, at) -> float:
            return length2(men[uid]["pos"][0] - at[0], men[uid]["pos"][1] - at[1])
        urgent = sorted((far(uid, (self.hill["x"], self.hill["y"])) > self.hill["r"] + 10, uid) for uid in men)
        for away, uid in urgent:
            free = [m for m in self.tanks if not self.foes and far(uid, m.pos) < 250] if away and not any(
                far(uid, at) < 220 for at in guns) else self.tanks
            if free and len(orders) < most:
                m = min(free, key=lambda m: (far(uid, m.pos) - (100 if m.order.get("target") == uid else 0), m.id))
                self.tanks = [other for other in self.tanks if other is not m]
                orders.append({"units": [m.id], "action": "attack", "target": uid})
        if "stopped" in self.view.hill and self.view.hill["side"] == self.view.side and self.tanks \
                and (not urgent or urgent[0][0]):           # nobody known is on the hill
            m = min(self.tanks, key=lambda m: (not self.near_hill(m, self.hill["r"]), m.id))
            self.tanks = [other for other in self.tanks if other is not m]
            around = ((40, 0), (0, 40), (-40, 0), (0, -40))[_beat(self.view) % 4]
            orders.append({"units": [m.id], "action": "attack", "to": self.at_hill(*around)})
        return orders

    def at_hill(self, forward: float = 0.0, left: float = 0.0) -> list[float]:
        """A point by the hill: metres towards the enemy, and to the left of that."""
        return [round(self.hill["x"] + forward * self.ahead, 1), round(self.hill["y"] + left * self.ahead, 1)]

    def near_hill(self, m: Machine, r: float) -> bool:
        return length2(m.pos[0] - self.hill["x"], m.pos[1] - self.hill["y"]) < r

    def hunt(self, tanks: list[Machine], foes: dict) -> list[dict]:
        """Everyone after the enemy nearest to it, but two or three to each."""
        orders, on = [], {uid: 0 for uid in foes}
        for m in tanks:
            uid = min(foes, key=lambda u: (length2(foes[u]["pos"][0] - m.pos[0], foes[u]["pos"][1] - m.pos[1])
                                           + (0 if on[u] < 3 else 400) - (60 if 0 < on[u] < 3 else 0), u))
            on[uid] += 1
            orders.append({"units": [m.id], "action": "attack", "target": uid})
        return orders

    def sit(self, tanks: list[Machine]) -> list[dict]:
        """On to the hill, and hold it once there. While it is not ours alone somebody
        is behind the crest or a wreck: go round it and look."""
        if self.crest and _beat(self.view) < PATIENCE:
            return _behind_the_crest(self, _guns(self), tanks)
        orders = []
        for i, m in enumerate(tanks):
            there, order = self.near_hill(m, self.hill["r"] - 10), {"units": [m.id], "action": "attack"}
            if there and self.view.hill["side"] == self.view.side:
                order = {"units": [m.id], "action": "hold", "face": self.at_hill(300)}
            elif there:
                order["to"] = self.at_hill(*((35, 0), (0, 35), (-35, 0), (0, -35))[(_beat(self.view) + i) % 4])
            else:
                order["to"] = self.at_hill(-10, 28 * (i - 1.5))
            orders.append(order)
        return orders

    def withdraw(self) -> list[dict]:
        """What cannot shoot goes home; when nothing else is left that drives, it can
        still stand on the hill."""
        if _beat(self.view) > 4 and not self.tanks:
            return self.sit(self.toothless)
        return [{"units": [m.id], "action": "retreat"} for m in self.toothless]

    def search(self, tanks: list[Machine]) -> list[dict]:
        """Nobody in sight: pairs go through the enemy's half, place by place."""
        low, high = self.view.arena.zones["b" if self.view.side == "a" else "a"]
        spots = [[self.hill["x"], self.hill["y"]]]
        spots += [[p["x"], p["y"]] for p in self.view.arena.places if low - 60 <= p["x"] <= high + 60]
        spots += [[(low + high) / 2, y] for y in (300.0, 512.0, 724.0)]
        orders = []
        for i, m in enumerate(tanks):
            spot = spots[(_beat(self.view) // 2 + i // 2 * 3) % len(spots)]
            orders.append({"units": [m.id], "action": "attack", "to": [round(v, 1) for v in spot]})
        return orders


def _hunter(staff: _Staff) -> list[dict]:
    view = staff.view
    if _beat(view) == 0:
        staff.plan = "Round the hill, together."
        flank = _low_side(view.arena) * staff.ahead
        return [{"units": [m.id], "action": "attack", "to": staff.at_hill(-20, (60 + 30 * i) * flank)}
                for i, m in enumerate(staff.tanks)]
    foes = staff.foes
    if view.hill["side"] not in (None, view.side):      # the clock is running: those first
        foes = {uid: e for uid, e in foes.items()
                if length2(e["pos"][0] - staff.hill["x"], e["pos"][1] - staff.hill["y"]) < 150}
        if not foes:
            staff.plan = "Throw them off the hill."
            return staff.sit(staff.tanks) + staff.withdraw()
    if foes:
        staff.plan = f"After {', '.join(foes)}."
        return staff.hunt(staff.tanks, foes) + staff.withdraw()
    if _beat(view) < 3 or _beat(view) > 5:                # it is there that they will be, or win without them
        staff.plan = "Onto the hill from the side."
        return staff.sit(staff.tanks) + staff.withdraw()
    staff.plan = "Find them."
    return staff.search(staff.tanks) + staff.withdraw()


def _ambusher(staff: _Staff) -> list[dict]:
    view = staff.view
    lost = len([m for m in view.machines if m.status != FIGHTING])
    beaten = len([e for e in view.known.values() if e["status"] != FIGHTING])
    held = view.hill["side"] not in (None, view.side)
    if _beat(view) < 2 and not held:
        staff.plan = "Wait for them under cover." if _beat(view) == 0 else "Closer, but out of sight."
        return [{"units": [m.id], "action": "cover", "face": "hill"} if _beat(view) == 0 else
                {"units": [m.id], "action": "cover", "to": staff.at_hill(-150, 60 * (i - 1)), "face": "hill"}
                for i, m in enumerate(staff.tanks)]
    close = {uid: e for uid, e in staff.foes.items()
             if length2(e["pos"][0] - staff.hill["x"], e["pos"][1] - staff.hill["y"]) < 300
             or (e["pos"][0] - staff.hill["x"]) * staff.ahead < 0}
    if close and not held and (beaten >= lost or _beat(view) > 5):
        staff.plan = f"Strike at {', '.join(close)}."
        return staff.hunt(staff.tanks, close) + staff.withdraw()
    if held or (_beat(view) > 4 and not close):
        staff.plan = "Take the hill, with the guns behind us."
        return staff.sit(staff.tanks) + staff.withdraw()
    staff.plan = "Let them come."
    return [{"units": [m.id], "action": "cover", "face": "hill"} for m in staff.tanks] + staff.withdraw()


def _steady(staff: _Staff) -> list[dict]:
    view = staff.view
    near = {uid: e for uid, e in staff.foes.items()
            if length2(e["pos"][0] - staff.hill["x"], e["pos"][1] - staff.hill["y"]) < 330}
    if view.hill["side"] == view.side:
        staff.plan = "Hold the hill."
        there = [m for m in staff.tanks if staff.near_hill(m, staff.hill["r"])]
        rest = [m for m in staff.tanks if m not in there]
        face = [round(v, 1) for v in min(near.values(), key=lambda e: (-e["t"], e["pos"]))["pos"][:2]] \
            if near else staff.at_hill(300)
        orders = [{"units": [m.id for m in there], "action": "hold", "face": face}] if there else []
        return orders + [{"units": [m.id], "action": "attack", "to": staff.at_hill(-10, 0)} for m in rest] \
            + staff.withdraw()
    if near and _beat(view) > 1:
        staff.plan = f"Clear the hill of {', '.join(near)}."
        return staff.hunt(staff.tanks, near) + staff.withdraw()
    staff.plan = "On to the hill, together."
    if _beat(view) > 1:
        return staff.sit(staff.tanks) + staff.withdraw()
    return [{"units": [m.id], "action": "attack", "to": staff.at_hill(-15, 28 * (i - 1.5)), "speed":
             "careful" if _beat(view) == 0 and view.specs[m.spec[2:]].hull_id != "heavy" else "full"}
            for i, m in enumerate(staff.tanks)] + staff.withdraw()


def _raider(staff: _Staff) -> list[dict]:
    """The scouts watch from both sides, the armoured cars and the tanks strike at
    what is found: the cars from behind, the tanks from cover near the hill."""
    view, beat, hill = staff.view, _beat(staff.view), staff.hill
    cars = [m for m in staff.tanks if "axles" in view.specs[m.spec[2:]].hull]
    tanks = [m for m in staff.tanks if m not in cars]
    raiders = [m for m in cars if view.specs[m.spec[2:]].gun["calibre"] >= 50]
    scouts = [m for m in cars if m not in raiders]
    flank = _low_side(view.arena) * staff.ahead
    held = view.hill["side"] not in (None, view.side)
    if not tanks:                                       # nobody to scout for any more
        if staff.foes and not held:
            staff.plan = f"Round the flanks of {', '.join(staff.foes)}."
            return staff.hunt(cars, staff.foes) + staff.withdraw()
        staff.plan = "To the hill with what is left."
        return staff.sit(cars) + staff.withdraw()
    watch = [{"units": [m.id], "action": "scout", "to": staff.at_hill(60, 170 * (1 if int(m.id[1:]) % 2 else -1))}
             for m in scouts]
    # Only what is at the hill or past it: further off the tanks would drive into hidden guns.
    close = {uid: e for uid, e in staff.foes.items()
             if length2(e["pos"][0] - hill["x"], e["pos"][1] - hill["y"]) < 150
             or (e["pos"][0] - hill["x"]) * staff.ahead < 0}
    if held and not close:
        staff.plan = "Throw them off the hill."
        return staff.sit(tanks) + staff.sit(raiders) + watch + staff.withdraw()
    if close and beat > 0:
        prey = _loneliest(tanks, close)
        staff.plan = f"All on {prey}, from two sides."
        return [{"units": [m.id for m in tanks + raiders], "action": "attack", "target": prey}] + watch \
            + staff.withdraw()
    if beat > 2:
        staff.plan = "Onto the hill, with the cars on watch."
        return staff.sit(tanks) + watch + staff.withdraw() + [
            {"units": [m.id], "action": "scout", "to": staff.at_hill(200, 200 * flank)} for m in raiders]
    staff.plan = "Find them."
    return [{"units": [m.id], "action": "cover", "to": staff.at_hill(-150, 45 * (i - 1)), "face": "hill"}
            for i, m in enumerate(tanks)] + watch + [
        {"units": [m.id], "action": "scout", "to": staff.at_hill(0, 230 * flank)} for m in raiders] + staff.withdraw()


def _loneliest(tanks: list[Machine], foes: dict) -> str:
    """The enemy to fall on together: near these tanks and with few of its own round it."""
    x = y = 0.0
    for m in tanks:
        x, y = x + m.pos[0] / len(tanks), y + m.pos[1] / len(tanks)

    def worth(uid: str) -> tuple[float, str]:
        at = foes[uid]["pos"]
        friends = [u for u in foes if u != uid and length2(foes[u]["pos"][0] - at[0], foes[u]["pos"][1] - at[1]) < 120]
        return length2(at[0] - x, at[1] - y) + 60 * len(friends), uid
    return min(foes, key=worth)


# -- tanks and squads together ----------------------------------------------------------

LATEST = 3                  # half minutes after which the tanks come, whatever the squads have done
PATIENCE = 9                # and after which they no longer wait behind the crest
ASTRAY = 220.0              # metres from the hill at which an enemy behind it is no business of the tanks
STALK = 170.0               # and from a rocket squad at which it goes for a machine that stands


def _combined(staff: _Staff, waits: bool, ambush: bool = False) -> list[dict]:
    """The squads go for the guns that are known, or to where some may stand. The tanks
    wait near the hill and deal with whoever comes over it. When the known guns have their
    hands full, or it is time, they take the side of the hill that the guns do not see, and
    the squads attack at the same time, whoever is about. Squads with rockets have a plan of
    their own, and the tanks then stay closer to the hill, where those are."""
    view, beat, hill = staff.view, _beat(staff.view), staff.hill
    squads = [s for s in view.squads if s.status == FIGHTING and s.spec[2:] != ROCKETS]
    hunters = [s for s in view.squads if s.status == FIGHTING and s.spec[2:] == ROCKETS]
    ambush = ambush or any(s.spec[2:] == ROCKETS for s in view.squads)  # even when they are lost: one plan for a battle
    guns = {uid: e for uid, e in view.known.items() if e["hull"] == "mount" and e["status"] == FIGHTING}
    others = {uid: e for uid, e in staff.foes.items() if uid not in guns}
    held = view.hill["side"] not in (None, view.side)
    # On the hill they let the enemy's tanks come over the crest: beyond it are the guns.
    there = guns and beat < PATIENCE and any(staff.near_hill(m, hill["r"]) for m in staff.tanks)
    close = {uid: e for uid, e in others.items() if (e["pos"][0] - hill["x"]) * staff.ahead < (0 if there else 40)
             or not there and length2(e["pos"][0] - hill["x"], e["pos"][1] - hill["y"]) < hill["r"] + 10}
    if ambush:                                              # not after a car that goes round far away
        close = {uid: e for uid, e in close.items()
                 if length2(e["pos"][0] - hill["x"], e["pos"][1] - hill["y"]) < ASTRAY}
    # Three tanks and no gun seen: no ambush. Rifles cannot hurt those, but stop their clock.
    army = not guns and len([e for e in view.known.values() if e["hull"] not in ("mount", "squad")]) > 2
    orders = _rifles(staff, squads, guns, others, len(squads) if army else 1 if held else 0) + staff.withdraw()
    if hunters:
        orders += _rockets(staff, hunters, guns)
    busy = [uid for uid in guns if any(
        s.mind.get("aim", {}).get("at") == uid and view.t - s.fired_at < 5 for s in squads)]
    if ambush and not staff.tanks and not guns and all(s.rockets == 0 and "flash" in s.mind for s in hunters):
        staff.plan = "Nothing is left that could stop a tank: they give up the hill."
        return staff.withdraw() + [{"units": [s.id], "action": "retreat"} for s in squads + hunters]
    if not staff.tanks:
        staff.plan = "The rifles go on alone."
        return orders
    if close:
        staff.plan = f"The tanks strike at {', '.join(close)}."
        return staff.hunt(staff.tanks, close) + orders
    if held or not waits or beat >= LATEST or (guns and len(busy) == len(guns)):
        staff.plan = "The tanks take the hill, on the side away from the guns."
        return _behind_the_crest(staff, guns) + orders
    staff.plan = f"The rifles go for {', '.join(guns)}; the tanks wait." if guns else \
        "The rifles look for guns; the tanks wait."
    back, apart = (90, 30) if ambush else (150, 45)         # near enough to finish what the rockets begin
    return [{"units": [m.id], "action": "cover", "to": staff.at_hill(-back, apart * (i - 1)), "face": "hill"}
            for i, m in enumerate(staff.tanks)] + orders


def _behind_the_crest(staff: _Staff, guns: dict, tanks: list[Machine] | None = None) -> list[dict]:
    """The tanks on the hill where the fewest guns look: those that are known count for
    more than places where one may stand."""
    view, arena, hill = staff.view, staff.view.arena, staff.hill
    tanks = staff.tanks if tanks is None else tanks
    field = World(0, view.catalog, arena, {}, {})
    eyes = [(1.0, [e["pos"][0], e["pos"][1], e["pos"][2] + 1.0]) for e in guns.values()]
    eyes += [(0.3 / (1 + len(guns)), [x, y, arena.height(x, y) + 1.2]) for x, y in _likely(view)]
    found = []
    for i in range(-3, 3):
        for j in range(-3, 4):
            if length2(16 * i, 16 * j) > hill["r"] - 10:
                continue
            x, y = staff.at_hill(16 * i, 16 * j)
            cost, z = 0.002 * length2(16 * i + 25, 16 * j), arena.height(x, y)
            for much, eye in eyes:                          # its turret shows, or its hull too
                cost += much * (0.6 * clear_line(field, eye, [x, y, z + 2.3]) + 0.4 * clear_line(field, eye, [x, y, z + 1.0]))
            found.append((cost, x, y))
    found.sort()
    spots: list[list[float]] = []
    for _, x, y in found:
        if len(spots) < len(tanks) and all(length2(x - a, y - b) > 20 for a, b in spots):
            spots.append([x, y])
    orders, action = [], "move" if view.hill["side"] in (None, view.side) else "attack"
    for m, spot in zip(tanks, _nearest([m.pos for m in tanks], spots)):
        orders.append({"units": [m.id], "action": action, "to": spot, "face": staff.at_hill(300)})
    return orders


def _nearest(places: list, spots: list) -> list:
    """For each place the nearest of the spots that are left."""
    left, out = list(spots), []
    for at in places:
        out.append(min(left or spots, key=lambda p: length2(p[0] - at[0], p[1] - at[1])))
        left = [p for p in left if p != out[-1]]
    return out


def _rifles(staff: _Staff, squads: list[Squad], guns: dict, tanks: dict, sit: int) -> list[dict]:
    """``sit`` of the squads lie down on the hill and stop the enemy's clock, all of them
    when it is late and no gun is left. The others go for the nearest gun, two to each, or
    look for one. Until the tanks come they only watch a gun that has tanks about it: those
    would shoot them down in the open."""
    orders, view, beat, hill = [], staff.view, _beat(staff.view), staff.hill
    if not guns and beat > 4:
        sit = len(squads)
    squads = sorted(squads, key=lambda s: (length2(s.at()[0] - hill["x"], s.at()[1] - hill["y"]), s.id))
    spots = [staff.at_hill(-20, left) for left in (0, 30, -30, 60, -60, 90, -90, 120)]
    lying, spots = sorted(squads[:sit], key=lambda s: s.id), spots[:sit]
    kept = [s.order.get("to") for s in lying]               # nobody changes places who has one
    free = [p for p in spots if p not in kept]
    for i, s in enumerate(lying):
        to = kept[i] if kept[i] in spots and kept[i] not in kept[:i] else _nearest([s.at()], free or spots)[0]
        free = [p for p in free if p != to]
        orders.append({"units": [s.id], "action": "cover", "to": to})
    places, on = _likely(view), {uid: 0 for uid in guns}
    for s in squads[sit:]:
        x, y = s.at()
        if guns:
            uid = min(guns, key=lambda u: (length2(guns[u]["pos"][0] - x, guns[u]["pos"][1] - y) + 150 * (on[u] > 1)
                                           - (100 if s.order.get("target") == u else 0), u))
            on[uid] += 1
            gx, gy = guns[uid]["pos"][:2]
            if beat <= LATEST and any((e["seen"] or view.t - e["t"] < 40) and (
                    length2(e["pos"][0] - x, e["pos"][1] - y) < 270 or length2(e["pos"][0] - gx, e["pos"][1] - gy) < 200)
                    for e in tanks.values()):
                orders.append({"units": [s.id], "action": "scout", "to": [round(gx, 1), round(gy, 1)]})
            else:
                orders.append({"units": [s.id], "action": "attack", "target": uid})
            continue
        to = s.order.get("to")
        if to not in places or "done" in s.mind:            # the nearest place first, then the next along the line
            k = places.index(to) + 1 if to in places else min(range(len(places)), key=lambda k: (length2(
                places[k][0] - x, places[k][1] - y), k))
            to = places[k % len(places)]
        orders.append({"units": [s.id], "action": "attack", "to": to})
    return orders


def _likely(view: View) -> list[list[float]]:
    """Where an enemy would put guns against the hill, from south to north: the edges of
    woods in his zone that look at it, and else ground at the front of the zone that does."""
    arena, hill = view.arena, view.arena.hill
    field, (low, high) = World(0, view.catalog, arena, {}, {}), arena.zones["b" if view.side == "a" else "a"]
    top, spots = [hill["x"], hill["y"], arena.height(hill["x"], hill["y"]) + 1.5], []
    front = low + 25 if view.side == "a" else high - 25
    found = []
    for w in arena.woods:
        dx, dy = hill["x"] - w["x"], hill["y"] - w["y"]
        edge = (w["r"] - 6) / max(length2(dx, dy), 1.0)
        found.append((w["x"] + dx * edge, w["y"] + dy * edge))
    for x, y in found + [(front, hill["y"] + dy) for dy in (-60, 60, -180, 180, -300, 300)]:
        if low <= x <= high and length2(x - hill["x"], y - hill["y"]) < 450 \
                and all(length2(x - a, y - b) > 60 for a, b in spots) \
                and clear_line(field, [x, y, arena.height(x, y) + 1.2], top):
            spots.append([round(x, 1), round(y, 1)])
    spots.sort(key=lambda p: (p[1], p[0]))
    return spots or [[front, hill["y"]]]


def _rockets(staff: _Staff, squads: list[Squad], guns: dict) -> list[dict]:
    """They lie in ambush, one on each side of the hill, and go only for a machine that
    stands near by: whoever runs after one that drives is shot down in the open. When the
    tanks are lost, or it is late, they go for any that is known, and for another one after
    a while if they have not got at it. Those without rockets still stop the enemy's clock."""
    view, orders, left = staff.view, [], _ambushes(staff.view)
    late = not staff.tanks or _beat(view) > 5
    for s in sorted(squads, key=lambda s: s.id):
        x, y = s.at()
        spot = min(left, key=lambda p: length2(p[0] - x, p[1] - y) - (60 if s.order.get("to") == p else 0))
        left = [p for p in left if p != spot] or left
        side = 1 if (spot[1] - staff.hill["y"]) * staff.ahead > 0 else -1
        order = {"units": [s.id], "action": "move", "to": spot, "face": staff.at_hill(20)}
        prey = []
        for uid, e in view.known.items():
            far = length2(e["pos"][0] - x, e["pos"][1] - y)
            if e["status"] == FIGHTING and e["hull"] not in ("squad", "mount") and (late or (
                    view.t - e["t"] < 20 and far < STALK and length2(e["vel"][0], e["vel"][1]) < 1.5)):
                car = "axles" in view.catalog["hulls"][e["hull"]]       # gone before they are there
                prey.append((far + 200 * car - 60 * (s.order.get("target") == uid), uid))
        if s.rockets == 0 and "flash" in s.mind:            # it has fired them; one that never had any goes on
            order = {"units": [s.id], "action": "cover", "to": staff.at_hill(-20, 30 * side)}
        elif prey:
            turn = _beat(view) // 3 % min(3, len(prey)) if late else 0
            order = {"units": [s.id], "action": "attack", "target": sorted(prey)[turn][1]}
        elif late and not guns:
            order = {"units": [s.id], "action": "attack", "to": staff.at_hill(40, 40 * side)}
        orders.append(order)
    return orders


def _ambushes(view: View, side: str | None = None) -> list[list[float]]:
    """The best place on each side of the hill to wait with rockets for tanks that come on to
    it: from where many spots that tanks drive over are in reach, best from the side, and that
    few places further off look into. ``side``: where another side would have them."""
    arena, hill, ahead = view.arena, view.arena.hill, 1 if (side or view.side) == "a" else -1
    field, best = World(0, view.catalog, arena, {}, {}), {}
    good = view.catalog["small_arms"]["rocket"]["far"] + 10

    def at(forward: float, left: float, up: float) -> list[float]:
        x, y = hill["x"] + forward * ahead, hill["y"] + left * ahead
        return [x, y, arena.height(x, y) + up]
    marks = [at(u, v, 1.5) for u, v in (
        (10, 0), (10, 28), (10, -28), (20, 60), (20, -60), (-20, 0), (-20, 40), (-20, -40), (-60, 0))]
    eyes = [at(u, v, 2.3) for u, v in ((200, 0), (150, 100), (150, -100), (90, 60), (90, -60), (60, 0))]
    for i in range(-4, 5):
        for j in (*range(-8, -1), *range(2, 9)):
            if not 40 < length2(16 * i, 16 * j) < 140:
                continue
            x, y, z = at(16 * i, 16 * j, 1.0)
            worth = 1.5 * arena.in_wood(x, y)
            for mark in marks:
                far = length2(mark[0] - x, mark[1] - y)
                if far < good and clear_line(field, [x, y, z], mark):
                    ahead_of_it = (mark[0] - x) * ahead / far > 0.6     # it looks this way with its thick front
                    worth += (0.3 if ahead_of_it else 1.0) * (1.0 if far > 45 else 0.6)
            for eye in eyes:
                worth -= clear_line(field, eye, [x, y, z - 0.4])
            if (j > 0) not in best or worth > best[j > 0][0]:
                best[j > 0] = (worth, x, y)
    return [[round(x, 1), round(y, 1)] for _, x, y in (best[side] for side in sorted(best))]


# -- the four older commanders with infantry ---------------------------------------------

BEATERS = 3                 # half minutes that tanks wait for the men ahead of them


def _with(staff: _Staff, design: str) -> list[Squad]:
    """The squads of this kind that still fight."""
    return [s for s in staff.view.squads if s.status == FIGHTING and s.spec[2:] == design]


def _guns(staff: _Staff) -> dict:
    return {uid: e for uid, e in staff.view.known.items() if e["hull"] == "mount" and e["status"] == FIGHTING}


def _nearest_foe(s: Squad, foes: dict) -> str:
    """The one nearest to the squad, but it does not change for a few metres."""
    x, y = s.at()
    return min(foes, key=lambda u: (length2(foes[u]["pos"][0] - x, foes[u]["pos"][1] - y)
                                    - 60 * (s.order.get("target") == u), u))


def _stopper(staff: _Staff, squads: list[Squad]) -> tuple[list[Squad], list[dict]]:
    """When the enemy's clock runs, the nearest of the squads lies down on the hill and stops it.
    Returns the others, and its order."""
    hill = staff.hill
    if staff.view.hill["side"] in (None, staff.view.side) or not squads:
        return squads, []
    one = min(squads, key=lambda s: (length2(s.at()[0] - hill["x"], s.at()[1] - hill["y"]), s.id))
    return [s for s in squads if s is not one], [{"units": [one.id], "action": "cover", "to": staff.at_hill(-20, 0)}]


def _last_men(staff: _Staff) -> list[dict] | None:
    """With no tank left that drives and shoots the men decide it. While the enemy has tanks, those with a weapon
    against them go for them and the others help by stopping the clock; when nobody has one, all give
    up the hill, but for those who guard guns. Against men and guns alone everybody goes for them, and
    late, when his tanks have not come for the hill, for the men who are with those."""
    view = staff.view
    squads = [s for s in view.squads if s.status == FIGHTING]
    if staff.armour or not squads:
        return None
    foes = {uid: e for uid, e in view.known.items() if e["status"] == FIGHTING}
    tanks = {uid: e for uid, e in foes.items() if e["hull"] not in ("mount", "squad")}
    armed = [s for s in squads if s.rockets]
    others = [s for s in squads if not s.rockets]
    staff.plan, orders = "The men go on alone.", []
    if not tanks:
        armed, others = [], squads
    elif armed:
        others, orders = _stopper(staff, others)
    elif any(m.status == FIGHTING and view.specs[m.spec[2:]].fixed for m in view.machines):
        staff.plan = "Back to the guns."
        return staff.withdraw() + _guards(staff, squads)
    elif view.hill["side"] not in (None, view.side) or _beat(view) < PATIENCE:
        staff.plan = "Nothing is left that could stop a tank: they give up the hill."
        return staff.withdraw() + [{"units": [s.id], "action": "retreat"} for s in squads]
    rest = {uid: e for uid, e in foes.items() if uid not in tanks}
    places = _likely(view)
    for i, s in enumerate(armed + others):
        prey = tanks if s in armed else rest
        if prey:
            uid = _nearest_foe(s, prey)
            order = {"target": uid}
            if uid in rest and foes[uid]["hull"] == "squad" and _beat(view) >= PATIENCE:       # close in, or it never ends
                order = {"to": [round(v, 1) for v in foes[uid]["pos"][:2]]}
            orders.append({"units": [s.id], "action": "attack", **order})
        else:                                               # nobody is known: the hill, then where he may have guns
            to = places[(_beat(view) // 2 + i) % len(places)] if _beat(view) % 6 > 1 else staff.at_hill(20, 40 * (i - 1))
            orders.append({"units": [s.id], "action": "attack", "to": to})
    return orders + staff.withdraw()


def _share_out(staff: _Staff) -> None:
    """Corrects who goes for men. While the enemy's clock runs, tanks go only for those on the hill, and leave the
    others to the squads. When a squad they know of stops their own clock and nobody was told off for it, the
    nearest tank goes, even if it is the only one."""
    view, hill = staff.view, staff.hill

    def off_the_hill(order: dict) -> bool:
        at = staff.men[order["target"]]["pos"] if "target" in order else (hill["x"], hill["y"])
        return length2(at[0] - hill["x"], at[1] - hill["y"]) > hill["r"] + 10
    if view.hill["side"] not in (None, view.side):
        back = [uid for order in staff.sweep if off_the_hill(order) for uid in order["units"]]
        staff.sweep = [order for order in staff.sweep if not off_the_hill(order)]
        staff.tanks = [m for m in staff.armour if m in staff.tanks or m.id in back]
    uid = view.hill.get("stopped")
    if uid in staff.men and view.hill["side"] == view.side and staff.tanks \
            and all(order.get("target") != uid for order in staff.sweep):
        at = staff.men[uid]["pos"]
        m = min(staff.tanks, key=lambda m: (length2(m.pos[0] - at[0], m.pos[1] - at[1]), m.id))
        staff.tanks = [other for other in staff.tanks if other is not m]
        staff.sweep.append({"units": [m.id], "action": "attack", "target": uid})


def _beaters(staff: _Staff, squads: list[Squad]) -> list[dict]:
    """Rifles ahead of the tanks: at the men they know of near the hill, at known guns, and else through
    the places beside the hill where the enemy would lie with rockets."""
    view, hill = staff.view, staff.hill
    squads, orders = _stopper(staff, squads)
    prey = {uid: e for uid, e in staff.men.items() if length2(e["pos"][0] - hill["x"], e["pos"][1] - hill["y"]) < 260}
    guns = _guns(staff)
    places = _ambushes(view, "b" if view.side == "a" else "a")
    for s in squads:
        x, y = s.at()
        close = {uid: e for uid, e in prey.items() if length2(e["pos"][0] - x, e["pos"][1] - y) < 250}
        if close:
            orders.append({"units": [s.id], "action": "attack", "target": _nearest_foe(s, close)})
        elif guns and _beat(view) > 1:
            orders += _rifles(staff, [s], guns, staff.foes, 0)
        else:
            to = s.order.get("to")
            if to not in places or "done" in s.mind:
                left = [p for p in places if p != to]
                to = min(left, key=lambda p: (length2(p[0] - x, p[1] - y), p))
            orders.append({"units": [s.id], "action": "attack", "to": to})
    return orders


def _near(staff: _Staff, reach: float) -> dict:
    """The machines at the hill or on this side of it, but for guns: beyond it are those he has hidden."""
    hill, found = staff.hill, {}
    for uid, e in staff.foes.items():
        far = length2(e["pos"][0] - hill["x"], e["pos"][1] - hill["y"])
        if e["hull"] != "mount" and (far < hill["r"] + 10 or far < reach and (e["pos"][0] - hill["x"]) * staff.ahead < 40):
            found[uid] = e
    return found


def _form_up(staff: _Staff, spots: list, until: int = BEATERS) -> list[dict] | None:
    """The tanks wait under cover until the men have gone ahead, or somebody comes."""
    if _beat(staff.view) >= until or staff.view.hill["side"] not in (None, staff.view.side) or _near(staff, 250):
        return None
    return staff.withdraw() + [{"units": [m.id], "action": "cover", "to": staff.at_hill(*spot), "face": "hill"}
                               for m, spot in zip(staff.tanks, spots)]


def _hunter_and_men(staff: _Staff) -> list[dict]:
    """The rifles beat the ground beside the hill while the tanks form up on its low side. Then they go
    for one enemy together."""
    men, flank = _beaters(staff, _with(staff, RIFLES)), _low_side(staff.view.arena) * staff.ahead
    waiting = _form_up(staff, [(-110, (30 + 35 * i) * flank) for i in range(4)])
    if waiting is not None:
        staff.plan = "The rifles beat the ground; the tanks form up."
        return men + waiting
    prey = _near(staff, 300)
    if prey and staff.tanks:
        one = _loneliest(staff.tanks, prey)
        staff.plan = f"All after {one}."
        return [{"units": [m.id for m in staff.tanks], "action": "attack", "target": one}] + staff.withdraw() + men
    staff.plan = "Onto the hill from the side."
    return staff.sit(staff.tanks) + staff.withdraw() + men


def _steady_and_men(staff: _Staff) -> list[dict]:
    """The tanks take the hill, stay behind its crest and let them come. Rockets lie beside it, and AT
    rifles look after the side where cars come round."""
    men = _beaters(staff, _with(staff, RIFLES)) + _rockets(staff, _with(staff, ROCKETS), _guns(staff)) \
        + _at_rifles(staff, _with(staff, AT_RIFLES))
    waiting = _form_up(staff, [(-90, 30 * (i - 1)) for i in range(3)])
    if waiting is not None:
        staff.plan = "The men go ahead; the tanks close up behind the hill."
        return men + waiting
    close = _near(staff, 250)
    if close:
        staff.plan = f"Clear the hill of {', '.join(close)}."
        return staff.hunt(staff.tanks, close) + staff.withdraw() + men
    staff.plan = "Hold the hill from behind its crest." if staff.view.hill["side"] == staff.view.side else \
        "On to the hill, together."
    return staff.sit(staff.tanks) + staff.withdraw() + men


def _at_rifles(staff: _Staff, squads: list[Squad]) -> list[dict]:
    """They lie beside the hill on the low side, whence they see who comes round, and go for cars near by."""
    orders, low = [], _low_side(staff.view.arena) * staff.ahead
    for i, s in enumerate(squads):
        x, y = s.at()
        cars = {uid: e for uid, e in staff.foes.items() if "axles" in staff.view.catalog["hulls"][e["hull"]]
                and length2(e["pos"][0] - x, e["pos"][1] - y) < staff.view.catalog["small_arms"]["at_rifle"]["reach"]}
        orders.append({"units": [s.id], "action": "attack", "target": _nearest_foe(s, cars)} if cars else
                      {"units": [s.id], "action": "move", "to": staff.at_hill(-50, 100 * low * (1 - 2 * (i % 2))),
                       "face": staff.at_hill(150, 200 * low * (1 - 2 * (i % 2)))})
    return orders


def _raider_and_men(staff: _Staff) -> list[dict]:
    return _raider(staff) + _rockets(staff, _with(staff, ROCKETS), _guns(staff)) + _at_rifles(staff, _with(staff, AT_RIFLES))


def _guards(staff: _Staff, squads: list[Squad]) -> list[dict]:
    """They lie by the guns and go for the men who come near those."""
    guns = [m.pos for m in staff.view.machines if m.status == FIGHTING and staff.view.specs[m.spec[2:]].fixed]
    late = _beat(staff.view) >= PATIENCE                    # then they come out: nobody is coming any more
    prey = {uid: e for uid, e in staff.men.items()
            if late or any(length2(e["pos"][0] - at[0], e["pos"][1] - at[1]) < 220 for at in guns)}
    orders = []
    for s in squads:
        x, y = s.at()
        if prey:
            order = {"action": "attack", "target": _nearest_foe(s, prey)}
        elif guns and all(length2(x - at[0], y - at[1]) > 120 for at in guns):      # it has been elsewhere
            at = min(guns, key=lambda at: (length2(x - at[0], y - at[1]), at[1]))
            order = {"action": "move", "to": [round(at[0] + 40 * staff.ahead, 1), round(at[1] + 20, 1)], "face": "hill"}
        else:
            order = {"action": "hold", "face": "hill"}
        orders.append({"units": [s.id], **order})
    return orders


def _ambusher_and_men(staff: _Staff) -> list[dict]:
    """Rockets lie beside the hill, the others about the guns. The tanks wait close behind the hill for whoever
    comes over it, and go up themselves when the enemy stays there or nobody comes."""
    guards, men = _stopper(staff, _with(staff, RIFLES) + _with(staff, AT_RIFLES))
    men += _guards(staff, guards) + _rockets(staff, _with(staff, ROCKETS), _guns(staff))
    waiting = _form_up(staff, [(-90, 35), (-90, -35)], BEATERS + 1)
    if waiting is not None:
        staff.plan = "Wait for them under cover, all of us."
        return waiting + men
    close = _near(staff, 300)
    if close:
        staff.plan = f"Strike at {', '.join(close)}."
        return staff.hunt(staff.tanks, close) + staff.withdraw() + men
    staff.plan = "Take the hill, with the guns behind us."
    return staff.sit(staff.tanks) + staff.withdraw() + men
