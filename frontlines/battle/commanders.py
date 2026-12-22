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

A commander remembers nothing: its orders follow from the ``View`` alone, so a
battle taken up from any round goes on the same.
"""

from __future__ import annotations

from .damage import can_move, can_shoot
from .maths import length2
from .model import FIGHTING, Arena, Machine, View, World
from .sight import clear_line

STYLES = ("hunter", "ambusher", "steady", "raider")
FRESH_S = 75.0              # an enemy seen this lately is worth going after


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
}


class ScriptedCommander:
    def __init__(self, name: str):
        if name not in STYLES:
            raise ValueError(f"unknown scripted commander {name!r}; choose one of {', '.join(STYLES)}")
        self.name = name

    def build(self, catalog: dict, arena: Arena, side: str) -> dict:
        ahead = 1 if side == "a" else -1
        x = arena.zones[side][1] - 100 if side == "a" else arena.zones[side][0] + 100
        y = arena.hill["y"]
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
        else:
            force = [("Hedge gun", spot) for spot in _gun_spots(catalog, arena, side, 4)]
            force += [(name, [x - 80 * ahead, y + dy])
                      for name, dy in (("Striker", 60), ("Striker", -60))]
            plan = "Hidden guns watch the hill; the tanks strike when the enemy shows himself."
        return {"designs": DESIGNS[self.name], "plan": plan,
                "force": [{"design": name, "at": [round(at[0], 1), round(at[1], 1)]} for name, at in force]}

    def command(self, view: View) -> dict:
        staff = _Staff(view)
        orders = {"hunter": _hunter, "ambusher": _ambusher, "steady": _steady, "raider": _raider}[self.name](staff)
        return {"orders": orders, "plan": staff.plan}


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
        fit = [m for m in view.machines if m.status == FIGHTING and can_move(m)]
        self.tanks = [m for m in fit if can_shoot(m)]
        self.toothless = [m for m in fit if not can_shoot(m)]
        self.foes = {uid: e for uid, e in view.known.items()
                     if e["status"] == FIGHTING and (e["seen"] or view.t - e["t"] < FRESH_S)}
        self.ahead = 1 if view.side == "a" else -1
        self.hill = view.arena.hill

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
