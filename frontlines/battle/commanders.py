"""Scripted commanders for battle mode: free, deterministic, and each with a way
of its own (docs/battle-contracts.md section 8).

- ``hunter``: fast tanks with long guns and two rifle squads. The men beat the ground beside the
  hill; then the tanks come round one side of it and fall on one enemy after the other.
- ``ambusher``: tank destroyers that cover the hill from hiding and move on once they have fired, with
  rifle squads that keep others from them, rockets beside the hill, and tanks that strike once the
  enemy has shown himself.
- ``steady``: a heavy and two medium tanks that take the hill together and hold it from behind
  its crest, with AT rifles and rockets beside it, where the ground is low.
- ``raider``: a car that goes round the enemy, rocket squads in ambush by the hill, and tanks
  that wait under cover for what those find.
- ``combined``: rifle squads that go through cover for the enemy's guns and rocket squads
  in ambush on both sides of the hill, while the tanks wait out of sight behind it until
  the guns are busy or the enemy is on the hill.

In a battle with planes (section 14.1) ``hunter`` brings a ground attack plane for its light tank and a scout plane for one
rifle squad, ``raider`` a fighter for its car; ``ambusher`` and ``combined`` bring an anti-aircraft gun for one squad with rockets; ``steady`` stays
as it is, and has none.
With mortar and machine gun teams on offer (section 17) ``hunter`` and ``raider`` bring a light machine gun, ``combined`` a light
mortar, ``steady`` a heavy one and ``ambusher`` two (``TEAMS``; docs/battle-teams-plan.md, section 5).
None brings an assault gun: three trials found it worth a third to a half of a tank (docs/battle-commanders-plan.md, sections 7 and 9).

``ambusher``, ``steady`` and ``raider`` know where the field works lie (section 13), as the map shows them, and who holds one only
from what their side has seen: they put squads into works; rifles leave a trench with the enemy in it to the tanks while there are any, and
come to a bunker from behind. ``hunter`` and ``combined`` fight as if there were none: knowing of them made the first weaker and the second,
already the strongest, stronger still (docs/battle-commanders-plan.md, section 8).

Where no squads are on offer they bring their machines alone, and the points for the men are not spent.
A commander remembers nothing: its orders follow from the ``View`` alone, so a
battle taken up from any round goes on the same.
"""

from __future__ import annotations

from dataclasses import replace

from .crewed import throws
from .damage import can_move, can_shoot
from .maths import length2, sin_cos
from .model import FIGHTING, Arena, Machine, Squad, View, World
from .sight import clear_line
from .works import SHELTERS, beside, lie, places as stands, start

STYLES = ("hunter", "ambusher", "steady", "raider", "combined")
FRESH_S = 75.0              # an enemy seen this lately is worth going after
RIFLES, ROCKETS, AT_RIFLES = "Rifles", "Rockets", "AT rifles"       # squads get their orders by the name of their design


def _plates(hull: tuple, turret: tuple) -> dict:
    faces = ("front", "side", "rear")
    return {"hull": dict(zip(faces, hull)), "turret": dict(zip(faces, turret))}


def _tank(name: str, hull: str, engine: str, tracks: str, turret: str, gun: str, armour: dict) -> dict:
    return {"name": name, "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
            "armour": armour}


def _men(*names: str) -> list[dict]:
    return [{"name": name, "hull": "squad", "weapon": name.lower().replace(" ", "_")} for name in names]


_HUNTER = _tank("Hunter", "medium", "e300", "standard", "medium", "75l", _plates((95, 30, 15), (105, 30, 20)))
DESIGNS = {
    "hunter": [
        {**_HUNTER, "armour": _plates((102, 30, 15), (115, 30, 20))},
        _tank("Hound", "light", "e200", "standard", "small", "50", _plates((35, 15, 10), (35, 15, 10))),
        *_men(RIFLES),
    ],
    "ambusher": [
        _tank("Lurker", "tank_destroyer", "e200", "standard", "open_casemate", "75l", _plates((25, 12, 10), (25, 12, 10))),
        _tank("Striker", "medium", "e300", "standard", "medium", "75l", _plates((102, 30, 20), (115, 35, 25))),
        *_men(RIFLES, ROCKETS),
    ],
    "steady": [
        _tank("Bulwark", "heavy", "e500", "wide", "large", "88", _plates((120, 40, 25), (155, 40, 30))),
        _tank("Trooper", "medium", "e300", "standard", "medium", "75l", _plates((80, 30, 20), (90, 35, 20))),
        *_men(AT_RIFLES, ROCKETS),
    ],
    "raider": [
        _HUNTER,
        _tank("Raider", "armoured_car", "e200", "tyres", "small", "50", _plates((30, 10, 10), (30, 15, 10))),
        *_men(ROCKETS),
    ],
    "combined": [_HUNTER, *_men(RIFLES, ROCKETS)],
}
SQUADS = {                  # what each brings, in this order; ``combined`` places its own
    "hunter": (RIFLES, RIFLES),
    "ambusher": (RIFLES, RIFLES, RIFLES, ROCKETS),
    "steady": (AT_RIFLES, ROCKETS),
    "raider": (ROCKETS, ROCKETS),
}


_FLAK = {"turret": "flak_mount", "gun": "37aa", "armour": {"turret": {"front": 10}}}
AIR = {                     # with planes: each design that is left out, and what comes for one of it
    "hunter": (("Hound", {"name": "Hammer", "hull": "attack_plane", "stores": "bombs"}), (RIFLES, {"name": "Eye", "hull": "scout_plane"})),
    "raider": (("Raider", {"name": "Falcon", "hull": "fighter"}),),
    "ambusher": ((ROCKETS, {"name": "Flak", "hull": "flak_gun", **_FLAK}),),
    "combined": ((ROCKETS, {"name": "Flak truck", "hull": "flak_truck", "engine": "e100", "tracks": "tyres", **_FLAK}),),
}

# Mortar and machine gun teams (section 17), by the name of their design, which is also how they get their orders.
CREWS = {"Mortar": "mortar", "Heavy mortar": "heavy_mortar", "Light MG": "light_mg", "Heavy MG": "heavy_mg"}
TEAMS = {                   # where there are any: the team each brings, how many, who stays at home for it, and other plates for one design
    "hunter": {"team": "Light MG"},
    "ambusher": {"team": "Heavy mortar", "for": (RIFLES, RIFLES, RIFLES), "count": 2,
                 "plan": "Tank destroyers lie in wait and move on once they have fired, heavy mortars stand behind them, rockets and tanks strike at who comes."},
    "steady": {"team": "Heavy mortar", "for": (AT_RIFLES,), "plates": ("Trooper", _plates((75, 30, 20), (85, 35, 20)))},
    "raider": {"team": "Light MG", "for": (ROCKETS,)},
    "combined": {"team": "Mortar", "plates": ("Hunter", _plates((88, 30, 15), (95, 30, 20)))},
}

DIGGERS = ("ambusher", "steady", "raider")     # those that know of field works
FIXED = ("mount", "flak_gun")       # hulls that never move and have their men in the open


def _field(catalog: dict, arena: Arena) -> World:
    """The battlefield as the map shows it: nobody on it, and its works whole."""
    world = World(0, catalog, arena, {}, {})
    start(world)
    return world


class ScriptedCommander:
    def __init__(self, name: str):
        if name not in STYLES:
            raise ValueError(f"unknown scripted commander {name!r}; choose one of {', '.join(STYLES)}")
        self.name = name
        self.waits = True       # whether the tanks of ``combined`` give the squads their time
        self.ambush = False     # whether they keep to the plan with rockets when there are none
        self.brings = TEAMS.get(name)       # the team it brings where there are any; None for none
        self.air = True         # whether it brings planes or an anti-aircraft gun where there are any

    def build(self, catalog: dict, arena: Arena, side: str) -> dict:
        arena = self._map(arena)
        ahead, low = 1 if side == "a" else -1, _low_side(arena)
        x = arena.zones[side][1] - 100 if side == "a" else arena.zones[side][0] + 100
        y, guns = arena.hill["y"], []
        if self.name == "hunter":
            force = [("Hunter", [x, y + low * (60 + 40 * i)]) for i in range(3)] + [("Hound", [x, y + low * 180])]
            plan = "Rifles beat the ground beside the hill; then round its low side together, and hunt them down."
        elif self.name == "steady":
            force = [(name, [x + 40 * ahead, y + dy]) for name, dy in (("Bulwark", 0), ("Trooper", 40), ("Trooper", -40))]
            plan = "Take the hill together and stay behind its crest; the men beside it stop who comes round."
        elif self.name == "raider":
            force = [("Hunter", [x, y + dy]) for dy in (0, 40, -40)] + [("Raider", [x, y + 110 * low])]
            plan = "Rockets lie in wait by the hill, the car goes round them, and the tanks strike at what it finds."
        elif self.name == "combined":
            force = [("Hunter", [x + 40 * ahead, y + dy]) for dy in (0, 40, -40)]
            plan = "The rifles look for guns, the rockets lie in wait beside the hill, and the tanks wait behind it."
        else:
            guns = _gun_spots(catalog, arena, side, 2)
            force = [("Lurker", spot) for spot in guns] + [("Striker", [x - 80 * ahead, y + dy]) for dy in (60, -60)]
            plan = "Tank destroyers lie in wait and move on once they have fired, men guard them, rockets and tanks strike at who comes."
        designs = DESIGNS[self.name]
        if "squads" in catalog:
            force += _men_of_combined(catalog, arena, side, x, y) if self.name == "combined" else \
                _men_of(self.name, catalog, arena, side, x, y, guns)
        else:
            designs = [d for d in designs if d["hull"] != "squad"]
        if self.air and "air" in catalog and self.name in AIR:
            designs, force = _with_air(self.name, designs, force, [x - 30 * ahead, y])
        if self.brings and "crewed" in catalog.get("squads", {}):
            alone = force
            designs, force = _with_team(self.brings, catalog, arena, side, designs, force)
            plan = plan if force is alone else self.brings.get("plan", plan)
        return {"designs": designs, "plan": plan,
                "force": [{"design": name, "at": [round(at[0], 1), round(at[1], 1)]} for name, at in force]}

    def _map(self, arena: Arena) -> Arena:
        """The battlefield as this commander reads it: with its works only if it knows what to do with them."""
        return arena if self.name in DIGGERS or not arena.works else replace(arena, works=[])

    def command(self, view: View, friends: list | tuple = ()) -> dict:
        """``friends``: where others of its side are who are not in the view, as in a larger battle (section 16)."""
        view = replace(view, arena=self._map(view.arena))
        teams = [s for s in view.squads if s.team is not None]
        if teams:                                           # they have orders of their own
            view = replace(view, squads=[s for s in view.squads if s.team is None])
        staff = _Staff(view, lurks=self.name == "ambusher", teams=teams)
        if self.name == "combined":
            orders = _combined(staff, self.waits, self.ambush)
        else:
            alone, staff.crest = _last_men(staff), True
            _clear_the_hill(staff)
            orders = alone or {"hunter": _hunter, "ambusher": _ambusher, "steady": _steady, "raider": _raider}[self.name](staff)
        return {"orders": orders + staff.sweep + _flak(staff) + _planes(staff, friends) + _teams(staff), "plan": staff.plan}


def _with_air(name: str, designs: list[dict], force: list[tuple], at: list[float]) -> tuple[list, list]:
    """The force with its planes, or with its anti-aircraft gun, behind the middle, instead of what those cost."""
    for gone, new in AIR[name]:
        last = max((i for i, entry in enumerate(force) if entry[0] == gone), default=None)
        force = [entry for i, entry in enumerate(force) if i != last] + [(new["name"], at)]
        designs = [d for d in designs if any(entry[0] == d["name"] for entry in force)] + [new]
    return designs, force


def _with_team(brings: dict, catalog: dict, arena: Arena, side: str, designs: list[dict], force: list[tuple]) -> tuple[list, list]:
    """The force with a mortar or machine gun team. It stays as it is where that would be one design too many, where what should
    stay at home for the team is not there, and where planes or boats need the points that who stays at home does not pay."""
    team, gone, kept = brings["team"], brings.get("for", ()), list(force)
    for name in gone:
        last = max((i for i, entry in enumerate(kept) if entry[0] == name), default=None)
        if last is None:
            return designs, force
        del kept[last]
    left = [d for d in designs if any(entry[0] == d["name"] for entry in kept)]
    if (not gone or "plates" in brings) and ("air" in catalog or "sea" in catalog) or len(left) >= catalog["max_designs"] // catalog.get("companies", 1):
        return designs, force
    if "plates" in brings:
        left = [{**d, "armour": brings["plates"][1]} if d["name"] == brings["plates"][0] else d for d in left]
    hill, ahead, low = arena.hill, 1 if side == "a" else -1, _low_side(arena)
    at = [arena.zones[side][1 if side == "a" else 0] + ahead * (catalog["squads"]["ahead"] - 10), hill["y"]]
    if team in BACK:                                        # a mortar starts where it is to stand, or as near to it as it may
        at[0] = ahead * min(ahead * at[0], ahead * hill["x"] - BACK[team])
    return left + [{"name": team, "hull": "squad", "weapon": CREWS[team]}], kept + [
        (team, [at[0], at[1] + (30 - 60 * i) * low]) for i in range(brings.get("count", 1))]


def _men_of_combined(catalog: dict, arena: Arena, side: str, x: float, y: float) -> list[tuple]:
    """Its squads and where they start; (x, y) is the middle of its line."""
    ahead = 1 if side == "a" else -1
    squads = [(RIFLES, spot) for spot in _start_spots(catalog, arena, side, 4)]
    front = x + ahead * (90 + catalog["squads"]["ahead"])
    for left in (1, -1):                            # of the two on each side of the hill, the one nearest to it
        half = [i for i, (_, spot) in enumerate(squads) if (spot[1] - y) * left > 0]
        if half:
            squads[min(half, key=lambda i: abs(squads[i][1][1] - y))] = (ROCKETS, [front, y + 60 * left])
    return squads


def _men_of(name: str, catalog: dict, arena: Arena, side: str, x: float, y: float, guns: list) -> list[tuple]:
    """The same for the other four; ``guns`` is where the destroyers of ``ambusher`` stand."""
    front, low = x + (1 if side == "a" else -1) * (90 + catalog["squads"]["ahead"]), _low_side(arena)
    others = [design for design in SQUADS[name] if design != ROCKETS]
    spots = _guard_spots(catalog, arena, side, guns, len(others)) if guns else \
        _start_spots(catalog, arena, side, max(2, len(others)))
    if not guns:                                    # the low side is where most of them come round
        spots.sort(key=lambda p: -low * (p[1] - y))
    sides = [low, -low]
    return [(design, spots.pop(0) if design != ROCKETS else [front, y + 60 * sides.pop(0)]) for design in SQUADS[name]]


def _guard_spots(catalog: dict, arena: Arena, side: str, guns: list, count: int) -> list[list[float]]:
    """Where squads lie to keep others from the guns: a little ahead of them and to their sides, in a
    wood or where the hill does not look."""
    field, hill, ahead = _field(catalog, arena), arena.hill, 1 if side == "a" else -1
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
    for work, x, y in _beside_works(field, side, [hill["x"], hill["y"]]):
        near = min(length2(work["x"] - a, work["y"] - b) for a, b in guns)
        if near < GUARDED:                                  # better than a wood that the hill does not look into
            found.append((0.2 * near - 130, x, y))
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
    field = _field(catalog, arena)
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
    for work in arena.works if field.works else ():         # behind the sandbags of a gun pit
        x, y = work["x"] - BEHIND * (1 if side == "a" else -1), work["y"]
        far = length2(x - hill["x"], y - hill["y"])
        if work.get("pit") and low <= x <= high and far < 430 and clear_line(
                field, [x, y, arena.height(x, y) + 1.6], [hill["x"], hill["y"], arena.height(hill["x"], hill["y"]) + 1.5]):
            found.append((far - 125 - 80, x, y))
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
    field, hill, ahead = _field(catalog, arena), arena.hill, 1 if side == "a" else -1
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


# -- field works (section 13) -----------------------------------------------------------

GUARDED = 110.0             # metres from a gun or destroyer at which a squad in a work still guards it
BEHIND = 8.0                # and behind the place for the gun in a pit at which a destroyer stands
TAKES = {"bunker": 0.0, "trench": 10.0, "wall": 25.0}       # metres that a squad rather walks than take the worse one


def _looks(work: dict, face: list) -> bool:
    """Whether a work is of use against somebody at ``face``: the slit of a bunker looks one way (60 degrees to either
    side), the others serve on both."""
    if work["kind"] != "bunker":
        return True
    s, c = sin_cos(work["heading"])
    dx, dy = face[0] - work["x"], face[1] - work["y"]
    return dx * c + dy * s > 0.5 * length2(dx, dy)


def _beside_works(field: World, side: str, face: list) -> list[tuple]:
    """The works in reach of the start line that look to ``face``, each with a place close behind it: squads start there and
    go in as the battle begins."""
    out, arena = [], field.arena
    ahead, reach = 1 if side == "a" else -1, field.catalog["squads"]["ahead"] if "squads" in field.catalog else 0.0
    for work in arena.works if field.works else ():
        x = work["x"] - (work["size"][0] / 2 + 5.0) * ahead
        deep = x if side == "a" else arena.size - x
        if work["kind"] in SHELTERS and not work.get("pit") and deep < arena.zones["a"][1] + reach - 5 and _looks(work, face):
            out.append((work, x, work["y"]))
    return out


def _dig_in(staff: _Staff, s: Squad, around: list, reach: float, face: list, kinds: tuple = SHELTERS) -> dict | None:
    """The order that sends a squad into the best free work within ``reach`` of a place that is of use against somebody at
    ``face``; None if there is none. Nobody goes where an enemy is known to be, nor at once back to one that he found
    to be no use: it is broken, or the enemy has come from elsewhere."""
    best = None
    if not staff.field.works:
        return None
    for work in staff.view.arena.works:
        spot, wid = [work["x"], work["y"]], work["id"]
        if work["kind"] not in kinds or work.get("pit") or wid in staff.given \
                or length2(spot[0] - around[0], spot[1] - around[1]) > reach \
                or not _looks(work, _nearest_to(staff, spot) or face):
            continue
        there, sent = s.mind.get("post", {}).get("work") == wid, s.order.get("to") == spot
        if wid in staff.taken or any(o is not s and o.status == FIGHTING and o.mind.get("post", {}).get("work") == wid for o in (*staff.view.squads, *staff.teams)) \
                or sent and "done" in s.mind and not there:
            continue
        cost = length2(s.at()[0] - spot[0], s.at()[1] - spot[1]) + TAKES[work["kind"]] - 40 * (there or sent)
        if best is None or cost < best[0]:
            best = (cost, wid, spot)
    if best is None:
        return None
    staff.given.add(best[1])
    return {"units": [s.id], "action": "cover", "to": best[2], "face": face}


def _nearest_to(staff: _Staff, spot: list) -> list | None:
    """Where the nearest enemy lately seen near a place is: whoever goes there has him to deal with."""
    close = sorted((length2(e["pos"][0] - spot[0], e["pos"][1] - spot[1]), uid, e["pos"]) for uid, e in (*staff.foes.items(), *staff.men.items()))
    return close[0][2] if close and close[0][0] < 200 else None


def _garrison(staff: _Staff, s: Squad) -> dict | None:
    """Into a bunker, a trench or behind sandbags on the hill, looking at the enemy."""
    return _dig_in(staff, s, [staff.hill["x"], staff.hill["y"]], staff.hill["r"] - 5, staff.at_hill(300))


def _go_for(staff: _Staff, s: Squad, uid: str) -> dict:
    """A squad attacks: those in a bunker from behind, where its door is: from before it first to its side."""
    work = staff.work_of(staff.view.known[uid])             # however long ago that was: he sits there until seen elsewhere
    if work is not None and work["kind"] == "bunker":
        part = lie(staff.field).works[work["id"]][0]
        ahead, left = part.local(*s.at())
        if -ahead < staff.view.catalog["works"]["bunker"]["door_cos"] * length2(ahead, left):
            x, y = part.at(0.0, 60.0 if left > 0 else -60.0) if ahead > 0.3 * abs(left) else part.at(-45.0, 0.0)
            most = staff.view.arena.size - 20
            return {"units": [s.id], "action": "move", "to": [round(min(max(v, 20.0), most), 1) for v in (x, y)],
                    "face": [work["x"], work["y"]]}
    return {"units": [s.id], "action": "attack", "target": uid}


# -- orders ----------------------------------------------------------------------------

def _beat(view: View) -> int:
    """Half minutes played. The plans go by this and not by the round, so they
    are the same battle plans whatever the length of a round."""
    return int(view.t) // 30


class _Staff:
    """What a commander works out from a view before giving orders."""

    def __init__(self, view: View, lurks: bool = False, teams: list | tuple = ()):
        """``teams``: its mortar and machine gun teams, which are not in the view's squads. ``lurks``: its destroyers lie in wait and are not among ``tanks``, and those leave men away from the hill
        to others while the enemy's clock runs."""
        self.view, self.lurks, self.teams = view, lurks, teams
        self.gives_up = False   # whether the men are sent home, as nobody is left who could stop a tank
        self.plan = ""
        self.crest = False      # whether ``sit`` puts tanks behind the crest of the hill; all but ``combined`` do
        fit = [m for m in view.machines if m.status == FIGHTING and can_move(m)]
        self.flak = [m for m in fit if view.specs[m.spec[2:]].turret.get("sky")]    # they stay behind and look up
        fit = [m for m in fit if m not in self.flak]
        self.tanks = [m for m in fit if can_shoot(m)]
        low = [m for m in self.tanks if lurks and view.specs[m.spec[2:]].hull_id == "tank_destroyer"]
        self.lurkers = low if len(low) < len(self.tanks) else []    # when no tank drives and shoots they do what those would
        self.tanks = [m for m in self.tanks if m not in self.lurkers]
        self.toothless = [m for m in fit if not can_shoot(m)]
        self.foes = {uid: e for uid, e in view.known.items()
                     if e["status"] == FIGHTING and (e["seen"] or view.t - e["t"] < FRESH_S)}
        self.ahead = 1 if view.side == "a" else -1
        self.hill = view.arena.hill
        self.field = _field(view.catalog, view.arena)
        self.given: set[str] = set()        # works that somebody has been sent to
        self.dug = self._dug()
        self.taken = self._taken()
        men = {uid: e for uid, e in self.foes.items() if e["hull"] == "squad"}
        self.foes = {uid: e for uid, e in self.foes.items() if uid not in men}
        self.men = men
        self.armour = list(self.tanks)      # those that ``against`` sends at squads too: they are not lost
        self.sweep = self.against(men) if men or "stopped" in view.hill else []

    def _dug(self) -> dict[str, dict]:
        """The enemy squads that were lately seen in a trench or bunker, and in which."""
        out = {}
        for uid, e in self.foes.items() if self.field.works else ():
            work = self.work_of(e) if e["hull"] == "squad" else None
            if work is not None:
                out[uid] = work
        return out

    def work_of(self, e: dict) -> dict | None:
        """The trench or bunker in which somebody known was seen."""
        for work in self.view.arena.works if self.field.works else ():
            if work["kind"] in ("trench", "bunker") and any(
                    part.holds(e["pos"][0], e["pos"][1], 1.0) for part in lie(self.field).works[work["id"]]):
                return work
        return None

    def _taken(self) -> set[str]:
        """The works, sandbags too, at which an enemy squad was lately seen, but for those that a squad of theirs is in."""
        own = {s.mind.get("post", {}).get("work") for s in (*self.view.squads, *self.teams) if s.status == FIGHTING}
        at = [e["pos"] for e in self.foes.values() if e["hull"] == "squad"]
        return {work["id"] for work in self.view.arena.works if self.field.works and work["kind"] in SHELTERS and work["id"] not in own
                and any(part.away(x, y) < 4.0 for part in lie(self.field).works[work["id"]] for x, y, *_ in at)}

    def in_reach(self, men: dict) -> dict:
        """Those that rifles can do something about: not men in a trench."""
        return {uid: e for uid, e in men.items() if uid not in self.dug or self.dug[uid]["kind"] != "trench"}

    def against(self, men: dict) -> list[dict]:
        """Orders for the tanks that deal with infantry. Machines come first: while some
        are known at most half of the tanks do, and only for squads on the hill, in a work beside it or near
        one of the guns; the others are not worth the way. If somebody unseen stops the
        clock, one tank looks for him. These tanks are then no longer in ``tanks``."""
        guns = [m.pos for m in self.view.machines if m.status == FIGHTING and self.view.specs[m.spec[2:]].fixed]
        if self.lurks and self.view.hill["side"] not in (None, self.view.side):
            men = {uid: e for uid, e in men.items()
                   if length2(e["pos"][0] - self.hill["x"], e["pos"][1] - self.hill["y"]) <= self.hill["r"] + 10}
        orders, most = [], len(self.tanks) // 2 if self.foes else len(self.tanks)

        def far(uid: str, at) -> float:
            return length2(men[uid]["pos"][0] - at[0], men[uid]["pos"][1] - at[1])
        urgent = sorted((far(uid, (self.hill["x"], self.hill["y"])) > (BESIDE if uid in self.dug else self.hill["r"] + 10), uid)
                        for uid in men)
        for away, uid in urgent:
            free = [m for m in self.tanks if not self.foes and far(uid, m.pos) < 250] if away and not any(
                far(uid, at) < 220 for at in guns) else self.tanks
            if free and len(orders) < most:
                m = min(free, key=lambda m: (far(uid, m.pos) - (100 if m.order.get("target") == uid else 0), m.id))
                self.tanks = [other for other in self.tanks if other is not m]
                orders.append({"units": [m.id], "action": "attack", "target": uid})
        if "stopped" in self.view.hill and self.view.hill["side"] == self.view.side and self.tanks \
                and all(far(uid, (self.hill["x"], self.hill["y"])) > self.hill["r"] + 10 for uid in men):    # nobody known is on the hill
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


def _strikers(staff: _Staff) -> list[dict]:
    """The tanks of ``ambusher``: under cover until the enemy has come, or holds the hill."""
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
        staff.plan = "Take the hill, with the destroyers behind us."
        return staff.sit(staff.tanks) + staff.withdraw()
    staff.plan = "Let them come."
    return [{"units": [m.id], "action": "cover", "face": "hill"} for m in staff.tanks] + staff.withdraw()


def _strike_from_two_sides(staff: _Staff) -> list[dict]:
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
        return staff.sit(tanks + raiders) + watch + staff.withdraw()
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
BESIDE = 150.0              # and up to which men in a trench or bunker are their business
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
    guns = {uid: e for uid, e in view.known.items() if e["hull"] in FIXED and e["status"] == FIGHTING}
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
    army = not guns and len([e for e in view.known.values() if e["hull"] not in ("squad", *FIXED)]) > 2
    orders = _rifles(staff, squads, guns, others, len(squads) if army else 1 if held else 0) + staff.withdraw()
    if hunters:
        orders += _rockets(staff, hunters, guns, not staff.tanks)
    busy = [uid for uid in guns if any(
        s.mind.get("aim", {}).get("at") == uid and view.t - s.fired_at < 5 for s in squads)]
    if ambush and not staff.tanks and not guns and all(s.rockets == 0 and "flash" in s.mind for s in hunters):
        staff.plan, staff.gives_up = "Nothing is left that could stop a tank: they give up the hill.", True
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
    field = _field(view.catalog, arena)
    eyes = [(1.0, [e["pos"][0], e["pos"][1], e["pos"][2] + 1.0]) for e in guns.values()]
    eyes += [(0.3 / (1 + len(guns)), [x, y, arena.height(x, y) + 1.2]) for x, y in _likely(view)]
    found = []
    for i in range(-3, 3):
        for j in range(-3, 4):
            if length2(16 * i, 16 * j) > hill["r"] - 10:
                continue
            x, y = staff.at_hill(16 * i, 16 * j)
            if field.works and any(part.kind not in ("wall", "wire") and part.away(x, y) < 4.5 for part in beside(field, x, y)):
                continue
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
    field, (low, high) = _field(view.catalog, arena), arena.zones["b" if view.side == "a" else "a"]
    top, spots = [hill["x"], hill["y"], arena.height(hill["x"], hill["y"]) + 1.5], []
    front = low + 25 if view.side == "a" else high - 25
    found = []
    for w in arena.woods:
        dx, dy = hill["x"] - w["x"], hill["y"] - w["y"]
        edge = (w["r"] - 6) / max(length2(dx, dy), 1.0)
        found.append((w["x"] + dx * edge, w["y"] + dy * edge))
    found += [(work["x"], work["y"]) for work in arena.works if work.get("pit")]
    for x, y in found + [(front, hill["y"] + dy) for dy in (-60, 60, -180, 180, -300, 300)]:
        if low <= x <= high and 20 <= y <= arena.size - 20 and length2(x - hill["x"], y - hill["y"]) < 450 \
                and all(length2(x - a, y - b) > 60 for a, b in spots) \
                and clear_line(field, [x, y, arena.height(x, y) + 1.2], top):
            spots.append([round(x, 1), round(y, 1)])
    spots.sort(key=lambda p: (p[1], p[0]))
    return spots or [[front, hill["y"]]]


def _rockets(staff: _Staff, squads: list[Squad], guns: dict, alone: bool) -> list[dict]:
    """They lie in ambush, one on each side of the hill, and go only for a machine that
    stands near by: whoever runs after one that drives is shot down in the open. When the
    tanks are lost (``alone``), or it is late, they go for any that is known, and for another one after
    a while if they have not got at it. Those without rockets still stop the enemy's clock."""
    if not squads:
        return []
    view, orders = staff.view, []
    shut = staff.taken | staff.given | {o.mind.get("post", {}).get("work") for o in (*view.squads, *staff.teams) if o.status == FIGHTING and all(o is not s for s in squads)}
    left = _ambushes(view, shut=shut)
    late = alone or _beat(view) > 5
    for s in sorted(squads, key=lambda s: s.id):
        x, y = s.at()
        spot = min(left, key=lambda p: length2(p[0] - x, p[1] - y) - (60 if s.order.get("to") == p else 0))
        left = [p for p in left if p != spot] or left
        side = 1 if (spot[1] - staff.hill["y"]) * staff.ahead > 0 else -1
        order = {"units": [s.id], "action": "move", "to": spot, "face": staff.at_hill(20)}
        prey = []
        for uid, e in view.known.items():
            far = length2(e["pos"][0] - x, e["pos"][1] - y)
            if e["status"] == FIGHTING and e["hull"] not in ("squad", *FIXED) and (late or (
                    view.t - e["t"] < 20 and far < STALK and length2(e["vel"][0], e["vel"][1]) < 1.5)):
                car = "axles" in view.catalog["hulls"][e["hull"]]       # gone before they are there
                prey.append((far + 200 * car - 60 * (s.order.get("target") == uid), uid))
        if s.rockets == 0 and "flash" in s.mind:            # it has fired them; one that never had any goes on
            order = _garrison(staff, s) or {"units": [s.id], "action": "cover", "to": staff.at_hill(-20, 30 * side)}
        elif prey:
            turn = _beat(view) // 3 % min(3, len(prey)) if late else 0
            order = {"units": [s.id], "action": "attack", "target": sorted(prey)[turn][1]}
        elif late and not guns:
            order = {"units": [s.id], "action": "attack", "to": staff.at_hill(40, 40 * side)}
        staff.given.update(work["id"] for work in view.arena.works if order.get("to") == [work["x"], work["y"]])
        orders.append(order)
    return orders


SNUG = {"bunker": 0.5, "trench": 1.0, "wall": 0.0}         # what a work is worth to them, as a wood is 1.5


def _ambushes(view: View, side: str | None = None, shut: set | None = None) -> list[list[float]]:
    """The best place on each side of the hill to wait with rockets for tanks that come on to
    it: from where many spots that tanks drive over are in reach, best from the side, and that
    few places further off look into. ``side``: where another side would have them;
    ``shut``: works that somebody else has."""
    arena, hill, ahead = view.arena, view.arena.hill, 1 if (side or view.side) == "a" else -1
    field, best = _field(view.catalog, arena), {}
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
    beyond = [hill["x"] + 300 * ahead, hill["y"]]
    for work in arena.works if field.works else ():
        x, y = work["x"], work["y"]
        if work["kind"] not in SHELTERS or work.get("pit") or not 20 < length2(x - hill["x"], y - hill["y"]) < 140 \
                or not _looks(work, beyond) or work["id"] in (shut or ()):
            continue
        worth, left = SNUG[work["kind"]], (y - hill["y"]) * ahead > 0
        men = stands(field, work, 3, beyond)
        for mark in marks:
            far = length2(mark[0] - x, mark[1] - y)
            if far < good:
                seen = len([1 for a, b in men if clear_line(field, [a, b, arena.height(a, b) + 1.0], mark)]) / 3
                ahead_of_it = (mark[0] - x) * ahead / max(far, 1.0) > 0.6
                worth += seen * (0.3 if ahead_of_it else 1.0) * (1.0 if far > 45 else 0.6)
        if left not in best or worth > best[left][0]:
            best[left] = (worth, x, y)
    fine = 2 if field.works else 1                          # a work is named by its very middle
    return [[round(x, fine), round(y, fine)] for _, x, y in (best[side] for side in sorted(best))]


# -- the four older commanders ----------------------------------------------------------

BEATERS = 3                 # half minutes that tanks wait for the men ahead of them


def _with(staff: _Staff, design: str) -> list[Squad]:
    """The squads of this kind that still fight."""
    return [s for s in staff.view.squads if s.status == FIGHTING and s.spec[2:] == design]


def _guns(staff: _Staff) -> dict:
    return {uid: e for uid, e in staff.view.known.items() if e["hull"] in FIXED and e["status"] == FIGHTING}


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
    return [s for s in squads if s is not one], [
        _garrison(staff, one) or {"units": [one.id], "action": "cover", "to": staff.at_hill(-20, 0)}]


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
    tanks = {uid: e for uid, e in foes.items() if e["hull"] not in ("squad", *FIXED)}
    armed = [s for s in squads if s.rockets]
    others = [s for s in squads if not s.rockets]
    staff.plan, orders = "The men go on alone.", []
    if not tanks:
        armed, others = [], squads
    elif armed:
        others, orders = _stopper(staff, others)
    elif _posts(view):
        staff.plan = "Back to the guns."
        return staff.withdraw() + _guards(staff, squads)
    elif view.hill["side"] not in (None, view.side) or _beat(view) < PATIENCE:
        staff.plan, staff.gives_up = "Nothing is left that could stop a tank: they give up the hill.", True
        return staff.withdraw() + [{"units": [s.id], "action": "retreat"} for s in squads]
    rest = {uid: e for uid, e in foes.items() if uid not in tanks}
    places = _likely(view)
    for i, s in enumerate(armed + others):
        prey = tanks if s in armed else rest
        if prey:
            orders.append(_go_for(staff, s, _nearest_foe(s, prey)))
        else:                                               # nobody is known: the hill, then where he may have guns
            to = places[(_beat(view) // 2 + i) % len(places)] if _beat(view) % 6 > 1 else staff.at_hill(20, 40 * (i - 1))
            orders.append({"units": [s.id], "action": "attack", "to": to})
    return orders + staff.withdraw()


def _clear_the_hill(staff: _Staff) -> None:
    """When a squad they know of stops their clock and nobody was told off for it, the nearest tank goes for it,
    even if it is the only one."""
    uid = staff.view.hill.get("stopped")
    if uid in staff.men and staff.view.hill["side"] == staff.view.side and staff.tanks \
            and all(order.get("target") != uid for order in staff.sweep):
        at = staff.men[uid]["pos"]
        m = min(staff.tanks, key=lambda m: (length2(m.pos[0] - at[0], m.pos[1] - at[1]), m.id))
        staff.tanks = [other for other in staff.tanks if other is not m]
        staff.sweep.append({"units": [m.id], "action": "attack", "target": uid})


def _beaters(staff: _Staff, squads: list[Squad]) -> list[dict]:
    """Rifles ahead of the tanks: at the men they know of near the hill, at known guns, and else through
    the places beside the hill where the enemy would lie with rockets."""
    if not squads:
        return []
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
        if e["hull"] not in FIXED and (far < hill["r"] + 10 or far < reach and (e["pos"][0] - hill["x"]) * staff.ahead < 40):
            found[uid] = e
    return found


def _form_up(staff: _Staff, spots: list) -> list[dict] | None:
    """The tanks wait under cover until the men, if they brought any, have gone ahead, or somebody comes."""
    if not staff.view.squads or _beat(staff.view) >= BEATERS or staff.view.hill["side"] not in (None, staff.view.side) \
            or _near(staff, 250):
        return None
    return staff.withdraw() + [{"units": [m.id], "action": "cover", "to": staff.at_hill(*spot), "face": "hill"}
                               for m, spot in zip(staff.tanks, spots)]


def _hunter(staff: _Staff) -> list[dict]:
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


def _steady(staff: _Staff) -> list[dict]:
    """The tanks take the hill, stay behind its crest and let them come. Rockets lie beside it, and AT
    rifles hold a work on it or look after the side where cars come round."""
    men = _rockets(staff, _with(staff, ROCKETS), _guns(staff), not staff.armour) + _at_rifles(staff, _with(staff, AT_RIFLES))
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
    """They hold a work of the hill, or lie beside it on the low side, whence they see who comes round, and go for cars near by.
    Who could not get into a work that he came to stays there: he does not walk to and fro."""
    orders, low = [], _low_side(staff.view.arena) * staff.ahead
    for i, s in enumerate(squads):
        x, y = s.at()
        cars = {uid: e for uid, e in staff.foes.items() if "axles" in staff.view.catalog["hulls"][e["hull"]]
                and length2(e["pos"][0] - x, e["pos"][1] - y) < staff.view.catalog["small_arms"]["at_rifle"]["reach"]}
        stays = None
        if s.order.get("action") == "cover" and "done" in s.mind and staff.field.works:       # only sent to works, or told to stay
            stays = {"units": [s.id], "action": "cover", "to": [round(x, 1), round(y, 1)], "face": staff.at_hill(300)}
        orders.append({"units": [s.id], "action": "attack", "target": _nearest_foe(s, cars)} if cars else _garrison(staff, s) or stays or
                      {"units": [s.id], "action": "move", "to": staff.at_hill(-50, 100 * low * (1 - 2 * (i % 2))),
                       "face": staff.at_hill(150, 200 * low * (1 - 2 * (i % 2)))})
    return orders


def _raider(staff: _Staff) -> list[dict]:
    return _strike_from_two_sides(staff) + _rockets(staff, _with(staff, ROCKETS), _guns(staff), not staff.armour)


def _posts(view: View) -> list[list[float]]:
    """Where fixed guns and destroyers stand, also one that can no longer drive or shoot."""
    kinds = {m.id: view.specs[m.spec[2:]] for m in view.machines}
    return [m.pos for m in view.machines if m.status == FIGHTING and (kinds[m.id].fixed or kinds[m.id].hull_id == "tank_destroyer")]


def _guards(staff: _Staff, squads: list[Squad]) -> list[dict]:
    """They lie by the guns or the destroyers and go for the men who come near those."""
    guns = _posts(staff.view)
    late = _beat(staff.view) >= PATIENCE                    # then they come out: nobody is coming any more
    prey = {uid: e for uid, e in staff.in_reach(staff.men).items()
            if late or any(length2(e["pos"][0] - at[0], e["pos"][1] - at[1]) < 220 for at in guns)}
    orders = []
    for s in squads:
        x, y = s.at()
        out = _garrison(staff, s) if late and not prey else None        # the hill decides it then
        if prey:
            order = _go_for(staff, s, _nearest_foe(s, prey))
        elif out is not None:
            order = out
        elif guns and all(length2(x - at[0], y - at[1]) > 120 for at in guns):      # it has been elsewhere
            at = min(guns, key=lambda at: (length2(x - at[0], y - at[1]), at[1]))
            order = {"action": "move", "to": [round(at[0] + 40 * staff.ahead, 1), round(at[1] + 20, 1)], "face": "hill"}
        else:
            order = _post(staff, s, guns) or {"action": "hold", "face": "hill"}
        orders.append({"units": [s.id], **order})
    return orders


def _post(staff: _Staff, s: Squad, guns: list) -> dict | None:
    """A guard who lies in no work goes into one from which he still guards the gun nearest to him."""
    if "work" in s.mind.get("post", {}) or not guns:
        return None
    at = min(guns, key=lambda at: (length2(s.at()[0] - at[0], s.at()[1] - at[1]), at[1]))
    return _dig_in(staff, s, at, GUARDED, [staff.hill["x"], staff.hill["y"]])


LAIRS = 8                   # places among which the destroyers move about


def _lurk(staff: _Staff) -> list[dict]:
    """The destroyers lie where a gun would. When one has fired and has no enemy machine before its gun any more, it
    moves to another such place, whoever else is about."""
    view, orders = staff.view, []
    lately = max(30.0, view.catalog["end"]["round_s"])      # in the round just played, or a little before
    if not staff.lurkers:
        return []
    spots = [[round(x, 1), round(y, 1)] for x, y in _gun_spots(view.catalog, view.arena, view.side, LAIRS)]
    ends = {m.id: m.order.get("to") or m.pos for m in staff.lurkers}
    for m in staff.lurkers:
        if not m.mind.get("nav", {}).get("done", True):
            continue                                        # on its way
        taken = [at for uid, at in ends.items() if uid != m.id] + [o.pos for o in view.machines if o not in staff.lurkers]
        free = [p for p in spots if all(length2(p[0] - at[0], p[1] - at[1]) > 30 for at in (*taken, m.pos))]
        order = {"units": [m.id], "action": "hold", "face": "hill"}
        if view.t - m.fired_at < lately and free and not m.mind.get("aim", {}).get("clear"):
            ends[m.id] = min(free, key=lambda p: (length2(p[0] - m.pos[0], p[1] - m.pos[1]), p))
            order = {"units": [m.id], "action": "move", "to": ends[m.id], "face": "hill"}
        orders.append(order)
    return orders


def _ambusher(staff: _Staff) -> list[dict]:
    """Rockets lie beside the hill, the others about the destroyers."""
    guards, orders = _stopper(staff, _with(staff, RIFLES))
    return _strikers(staff) + _lurk(staff) + orders + _guards(staff, guards) + _rockets(staff, _with(staff, ROCKETS), _guns(staff), not staff.armour)


# -- mortar and machine gun teams (section 17) --------------------------------------------

BACK = {"Mortar": 200.0, "Heavy mortar": 330.0}        # metres behind the hill at which a mortar stands
CHASE = 3                   # half minutes after which a team goes after the enemy when nobody is in its reach


def _teams(staff: _Staff) -> list[dict]:
    """Mortars stand behind the hill; machine guns hold a work of it, or its shoulder on the low side. When it is lost they go home."""
    view, teams = staff.view, [s for s in staff.teams if s.status == FIGHTING]
    if not teams:
        return []
    if not staff.armour and not _posts(view) and not any(s.status == FIGHTING for s in view.squads) and any(
            e["hull"] not in ("squad", *FIXED) for e in view.known.values() if e["status"] == FIGHTING):
        staff.gives_up = True
    if staff.gives_up:
        return [{"units": [s.id], "action": "retreat"} for s in teams]
    prey = {**staff.men, **{uid: e for uid, e in staff.foes.items() if e["hull"] in FIXED}}
    return [{"units": [s.id], **(_tube if s.spec[2:] in BACK else _gun)(staff, s, prey)} for s in teams]


def _far(s: Squad, e: dict) -> float:
    return length2(e["pos"][0] - s.at()[0], e["pos"][1] - s.at()[1])


def _stay(s: Squad, face: list) -> dict:
    """Where it is, or is sent: the same order once more, as a new one could make it pack. Else to stop here."""
    if s.order.get("action") == "move" and "stuck" not in s.mind:
        return {key: s.order[key] for key in ("action", "to", "face") if key in s.order}
    return {"action": "move", "to": [round(s.team["x"], 1), round(s.team["y"], 1)], "face": face}


def _tube(staff: _Staff, s: Squad, prey: dict) -> dict:
    """A mortar waits behind the hill for what the others find, and moves only when all that it could fire at is out of its reach."""
    side = 1 - 2 * [o.id for o in staff.teams].index(s.id)
    post, hill = staff.at_hill(-BACK[s.spec[2:]], 30 * side * _low_side(staff.view.arena) * staff.ahead), [staff.hill["x"], staff.hill["y"]]
    if s.order.get("action") not in ("move", "attack") or s.order.get("to") == post and "done" not in s.mind:
        return {"action": "move", "to": post, "face": hill}
    near, far = throws(staff.view.catalog, staff.view.catalog["small_arms"][CREWS[s.spec[2:]]])
    if prey and _beat(staff.view) >= CHASE and not any(near < _far(s, e) < far for e in prey.values()):
        at = prey[_nearest_foe(s, prey)]["pos"]
        return {"action": "attack", "to": [round(at[0], 1), round(at[1], 1)]}
    return _stay(s, hill)


def _gun(staff: _Staff, s: Squad, prey: dict) -> dict:
    """A machine gun holds the hill, and stays where it is while it is up and has men before it. A light one goes after men
    near the hill whom it cannot reach from there."""
    low, view, hill = _low_side(staff.view.arena) * staff.ahead, staff.view, [staff.hill["x"], staff.hill["y"]]
    ahead, good = staff.at_hill(200, 60 * low), view.catalog["small_arms"][CREWS[s.spec[2:]]]["good"]
    if (s.team["up"] > 0 or s.team["to"]) and (view.t - s.fired_at < 30 or any(
            _far(s, e) < good and view.t - e["t"] < 30 for e in prey.values())):
        return _stay(s, ahead)
    near = {uid: e for uid, e in prey.items() if length2(e["pos"][0] - hill[0], e["pos"][1] - hill[1]) < 260}
    if s.spec[2:] == "Light MG" and near and _beat(view) >= CHASE:
        return {"action": "attack", "target": _nearest_foe(s, near)}
    if s.order.get("action") == "move" and "done" in s.mind and length2(s.at()[0] - hill[0], s.at()[1] - hill[1]) < staff.hill["r"]:
        return _stay(s, ahead)
    to = s.order.get("to")
    if s.order.get("action") == "move" and "go" in s.mind and to is not None and length2(to[0] - hill[0], to[1] - hill[1]) < staff.hill["r"] \
            and not any(length2(e["pos"][0] - to[0], e["pos"][1] - to[1]) < 40 for e in (*staff.foes.values(), *staff.men.values())) \
            and not any([work["x"], work["y"]] == to and work["id"] in staff.given for work in view.arena.works):
        return _stay(s, ahead)                              # it goes where it was going, not to one place after another
    dug = _dig_in(staff, s, hill, staff.hill["r"] - 5, staff.at_hill(300), ("trench", "bunker"))
    if dug is not None:
        return {"action": "move", "to": dug["to"], "face": dug["face"]}
    return {"action": "move", "to": staff.at_hill(-5, 45 * low), "face": ahead}


# -- the air (section 14) ---------------------------------------------------------------

def _flak(staff: _Staff) -> list[dict]:
    """Guns on trucks keep behind the others, where the hill hides them."""
    return [{"units": [m.id], "action": "cover", "to": staff.at_hill(-190, 40 * i), "face": "hill"} for i, m in enumerate(staff.flak)]


def _planes(staff: _Staff, friends: list | tuple = ()) -> list[dict]:
    """A fighter goes for enemy planes while any are about. Else planes strike at the enemy that is worth most, but
    not at one close to their own side, and rather not near an anti-aircraft gun. Scouts circle beyond the hill."""
    view, orders = staff.view, []
    planes = [p for p in view.planes if p.status == FIGHTING and (p.on or p.back is not None)]
    if not planes:
        return orders
    own = [m.pos for m in view.machines if m.status == FIGHTING] + [s.at() for s in (*view.squads, *staff.teams) if s.status == FIGHTING] + list(friends)
    foes = {**staff.foes, **staff.men}
    guns = [e["pos"] for e in foes.values() if e["hull"] in ("flak_gun", "flak_truck")]

    def worth(uid: str) -> tuple[float, str]:
        x, y = foes[uid]["pos"][:2]
        value = 55.0 if foes[uid]["hull"] == "squad" else 200.0
        value *= 0.5 if any(length2(x - at[0], y - at[1]) < 400 for at in guns) else 1.0
        return value * (1.5 if foes[uid]["seen"] else 1.0), uid
    free = [uid for uid, e in foes.items() if all(length2(e["pos"][0] - at[0], e["pos"][1] - at[1]) > 45 for at in own)]
    sky = any(e["seen"] and e["status"] == FIGHTING for e in view.sky.values())
    for p in planes:
        kind = view.plane_specs[p.spec[2:]].kind_id
        if kind == "scout_plane":
            order = {"action": "patrol", "to": staff.at_hill(150)}
        elif free and not (kind == "fighter" and sky):
            order = {"action": "strike", "target": max(free, key=worth)}
        else:
            order = {"action": "patrol", "to": staff.at_hill(0 if kind == "fighter" else 100)}
        orders.append({"units": [p.id], **order})
    return orders
