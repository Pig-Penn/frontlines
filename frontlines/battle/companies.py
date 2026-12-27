"""Larger battles: a side of two to four companies (docs/battle-large-contracts.md, section 16).

A company is what a whole side is otherwise: a force of one of the five scripted commanders, who also
leads it. ``Battalion`` gives each an objective, and shows its commander the battlefield with that in
the place of the hill:

- the first goes for the hill;
- the second and the third for the best ground beside it, the second on the side where the ground lies lower;
- the fourth stands behind the first and follows it after a while, or when somebody comes.

A company beside the hill turns in on it when nobody is left there to fight, when the enemy's clock on the
hill has run for a while, or when it is late, and then stays with the hill. Like the commanders it holds nothing: its orders follow from the
``View`` alone.
"""

from __future__ import annotations

from dataclasses import replace

from .commanders import FRESH_S, STYLES, ScriptedCommander, _beat, _low_side
from .maths import length2
from .model import FIGHTING, Arena, Machine, Squad, View
from .parts import PLAN_MAX

BESIDE = 260.0              # metres from the hill to the ground beside it that a company goes for
SEARCH = 60                 # and how far around that place the best ground is looked for
EDGE = 130.0                # it lies at least this far from the edge of the field
BACK = 75.0                 # metres that the reserve starts behind the others
WAITS = 4                   # half minutes that the reserve waits
CLOSE = 250.0               # or until an enemy is this near to one of its own
LOOKS = 4                   # half minutes after which a company with nobody to fight turns in on the hill
TURNS = 10                  # and after which all do
URGENT = 20.0               # seconds on the enemy's clock at which both come at once, whoever they fight
SECTOR = 330.0              # metres around its objective in which the enemy is a company's business


class Battalion:
    """The scripted commander of a side in a larger battle: ``names`` is a style for each company, ``hunter+steady``;
    with fewer names than ``companies`` they begin again from the first."""

    def __init__(self, names: str, companies: int):
        styles = [name.strip() for name in names.split("+")] if isinstance(names, str) else []
        for name in styles or [names]:
            if name not in STYLES:
                raise ValueError(f"unknown scripted commander {name!r}; choose one of {', '.join(STYLES)}, or one for "
                                 "each company, joined by +")
        if len(styles) > companies:
            raise ValueError(f"{len(styles)} commanders for {companies} companies")
        self.leaders = [ScriptedCommander(styles[i % len(styles)]) for i in range(companies)]

    def build(self, catalog: dict, arena: Arena, side: str) -> dict:
        designs: list[dict] = []
        force, plans = [], []
        for i, (leader, (name, goal)) in enumerate(zip(self.leaders, objectives(arena))):
            built = leader.build(catalog, replace(arena, hill=goal), side)
            called = {design["name"]: _add(designs, design) for design in built["designs"]}
            back = BACK * (1 if side == "a" else -1) if i == 3 else 0.0
            stay = {design["name"] for design in built["designs"] if design["hull"] == "tank_destroyer"}    # placed to see the hill
            force += [{"design": called[entry["design"]],
                       "at": _inside(arena, [entry["at"][0] - (0.0 if entry["design"] in stay else back), entry["at"][1]]),
                       "company": i + 1} for entry in built["force"]]
            plans.append(f"{name}: {leader.name}.")
        return {"designs": designs, "force": force, "plan": " ".join(plans)[:PLAN_MAX]}

    def command(self, view: View) -> dict:
        orders: list[dict] = []
        plans, given = [], set()            # ``given``: works to which an earlier company sends somebody
        goals = objectives(view.arena)
        for i, leader in enumerate(self.leaders):
            own = _company(view, i + 1)
            if not any(u.status == FIGHTING for u in (*own.machines, *own.squads, *own.planes)):
                continue
            name, goal = goals[i]
            if i == 3 and _beat(view) < WAITS and not _near(own, _fresh(own), CLOSE):
                plans.append(f"{name}: wait.")
                continue
            if i in (1, 2) and _turns_in(own, goal):
                name, goal = goals[0]
            others = [u for u in (*view.machines, *view.squads) if u.status == FIGHTING and view.companies.get(u.id, 1) != i + 1]
            held = {s.mind.get("post", {}).get("work") for s in others if isinstance(s, Squad)}
            works = [work for work in view.arena.works if work["id"] not in given and work["id"] not in held]
            own = replace(own, arena=replace(view.arena, hill=goal, works=works))
            if _beat(view) < TURNS:
                own = replace(own, known={uid: e for uid, e in own.known.items() if length2(
                    e["pos"][0] - goal["x"], e["pos"][1] - goal["y"]) < SECTOR or _near(own, [e], CLOSE)})
            if goal is not view.arena.hill:
                own = replace(own, hill=_held(own, goal))
            said = leader.command(own, [_at(u) for u in others])
            for order in said["orders"]:
                for key in ("to", "face"):
                    if order.get(key) == "hill":            # the engine would take the real one
                        order[key] = [goal["x"], goal["y"]]
                    elif isinstance(order.get(key), list):  # beside the ground beside the hill the field ends
                        order[key] = _inside(view.arena, order[key])
                given.update(work["id"] for work in works if order.get("to") == [work["x"], work["y"]])
            orders += said["orders"]
            plans.append(f"{name}: {said['plan']}")
        return {"orders": orders, "plan": " ".join(plans)[:PLAN_MAX]}


def objectives(arena: Arena) -> list[tuple[str, dict]]:
    """What the companies go for, in their order: a name, and a place as ``Arena.hill`` has it. The same for both
    sides, so that they meet."""
    hill, low = arena.hill, _low_side(arena)
    beside = [("North" if way > 0 else "South", {**hill, **_ground(arena, way)}) for way in (low, -low)]
    return [("Hill", hill), *beside, ("Reserve", hill)]


def _ground(arena: Arena, way: int) -> dict:
    """The highest open and level ground near the place ``BESIDE`` the hill to the north (1) or south (-1)."""
    x0, y0 = arena.hill["x"], min(max(arena.hill["y"] + way * BESIDE, EDGE), arena.size - EDGE)
    best = None
    for dx in range(-SEARCH, SEARCH + 1, 20):
        for dy in range(-SEARCH, SEARCH + 1, 20):
            x, y = round(x0 + dx, 1), round(min(max(y0 + dy, EDGE), arena.size - EDGE), 1)
            if arena.in_wood(x, y) or arena.normal(x, y)[2] < 0.95:
                continue
            high = arena.height(x, y)
            if best is None or high > best[0]:
                best = (high, x, y)
    return {"x": round(x0, 1), "y": round(y0, 1)} if best is None else {"x": best[1], "y": best[2]}


def _inside(arena: Arena, at: list) -> list:
    """The point as it is, or the nearest one that is 20 m inside the field."""
    return [v if 20.0 <= v <= arena.size - 20.0 else min(max(v, 20.0), arena.size - 20.0) for v in at]


def _add(designs: list[dict], design: dict) -> str:
    """Add a design unless it is there, and return its name: another one of the same name gets a number."""
    name, number = design["name"], 2
    while True:
        same = next((d for d in designs if d["name"].lower() == name.lower()), None)
        if same is None:
            designs.append({**design, "name": name})
            return name
        if {**same, "name": ""} == {**design, "name": ""}:
            return same["name"]
        name, number = f"{design['name']} {number}", number + 1


def _company(view: View, number: int) -> View:
    """The view with the units of one company alone."""
    def of(units: list) -> list:
        return [u for u in units if view.companies.get(u.id, 1) == number]
    return replace(view, machines=of(view.machines), squads=of(view.squads), planes=of(view.planes))


def _fresh(view: View) -> list[dict]:
    """The enemies on the ground that still fight and were lately seen."""
    return [e for e in view.known.values() if e["status"] == FIGHTING and (e["seen"] or view.t - e["t"] < FRESH_S)]


def _at(unit: Machine | Squad) -> list | tuple:
    return unit.at() if isinstance(unit, Squad) else unit.pos


def _near(view: View, foes: list[dict], reach: float) -> bool:
    """Whether one of these is within ``reach`` of a unit that fights."""
    own = [_at(u) for u in (*view.machines, *view.squads) if u.status == FIGHTING]
    return any(length2(e["pos"][0] - at[0], e["pos"][1] - at[1]) < reach for e in foes for at in own)


def _turns_in(view: View, goal: dict) -> bool:
    """Whether a company beside the hill has nothing more to do there, or has already gone from there to the hill."""
    hill = view.arena.hill
    if _beat(view) >= TURNS or view.hill["side"] not in (None, view.side) and view.hill["clock"] >= URGENT:
        return True
    if _beat(view) < LOOKS:
        return False
    own = [_at(u) for u in (*view.machines, *view.squads) if u.status == FIGHTING]
    gone = [at for at in own if length2(at[0] - hill["x"], at[1] - hill["y"]) < length2(at[0] - goal["x"], at[1] - goal["y"])]
    if 2 * len(gone) > len(own):                            # it met somebody on the way: that is no reason to go back
        return True
    foes = _fresh(view)
    return not _near(view, foes, CLOSE) and all(length2(e["pos"][0] - goal["x"], e["pos"][1] - goal["y"]) >= CLOSE for e in foes)


def _held(view: View, goal: dict) -> dict:
    """Who has the ground beside the hill, as far as the company knows, in the form of ``View.hill``. No clock runs there."""
    def on(at) -> bool:
        return length2(at[0] - goal["x"], at[1] - goal["y"]) <= goal["r"]
    ours = any(on(m.pos) for m in view.machines if m.status == FIGHTING)
    theirs = any(on(e["pos"]) for e in _fresh(view))
    return {"side": None if ours == theirs else view.side if ours else "b" if view.side == "a" else "a", "clock": 0.0}
