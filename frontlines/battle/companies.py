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

An AI commander says itself what each company is to do (16.5): ``staffed`` makes the force of its build, ``told`` its tasks of its orders.
With these in ``View.tasks`` ``Battalion`` gives each commander what his task says instead.
"""

from __future__ import annotations

from dataclasses import replace

from .briefing import flies_on, is_flak
from .commanders import FRESH_S, STYLES, ScriptedCommander, _beat, _low_side
from .maths import length2
from .model import FIGHTING, Arena, Force, Machine, Squad, View
from .parts import PLAN_MAX, check_force, few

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

TASKS = ("attack", "hold", "wait")
REACH = {"attack": (SECTOR, CLOSE), "hold": (150.0, 100.0)}     # how near to its ground, or to one of its own on the way there, an enemy is
#                             its business; and how far from the ground its commander may send somebody
SPOTS = ((-20, 0), (-20, 30), (-20, -30), (10, 15), (10, -15), (-45, 15), (-45, -15), (35, 0))      # where on it those go whom he would send off
DEFAULTS = ("steady", "combined", "raider", "hunter")           # who leads the companies of which a build says nothing usable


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
        for i, leader in enumerate(self.leaders):
            own = _company(view, i + 1)
            if not any(u.status == FIGHTING for u in (*own.machines, *own.squads, *own.planes)):
                continue
            name, goal, reach = _told(own, view.tasks[i]) if view.tasks else _own_way(own, i)
            if goal is None:
                plans.append(f"{name}: wait.")
                stay = [u.id for u in (*own.machines, *own.squads) if u.status == FIGHTING]
                if view.tasks and stay:                 # it may have been on its way; the reserve has not moved yet
                    orders.append({"units": stay, "action": "hold"})
                continue
            others = [u for u in (*view.machines, *view.squads) if u.status == FIGHTING and view.companies.get(u.id, 1) != i + 1]
            held = {s.mind.get("post", {}).get("work") for s in others if isinstance(s, Squad)}
            works = [work for work in view.arena.works if work["id"] not in given and work["id"] not in held]
            own = replace(own, arena=replace(view.arena, hill=goal, works=works))
            if reach is not None:
                far, near = reach
                on_way = _on_the_way if view.tasks else _near
                own = replace(own, known={uid: e for uid, e in own.known.items() if length2(
                    e["pos"][0] - goal["x"], e["pos"][1] - goal["y"]) < far or on_way(own, [e], near)})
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
            orders += _kept(own, goal, reach[0], leader.name, said["orders"]) if view.tasks else said["orders"]
            plans.append(f"{name}: {said['plan']}")
        return {"orders": orders, "plan": " ".join(plans)[:PLAN_MAX]}


def _own_way(own: View, i: int) -> tuple[str, dict | None, tuple | None]:
    """What a company does with nobody above it: the name of its objective, the objective, None while it waits, and within
    how many metres of that, or of one of its own, an enemy is its business, None if all are."""
    goals = objectives(own.arena)
    name, goal = goals[i]
    if i == 3 and _beat(own) < WAITS and not _near(own, _fresh(own), CLOSE):
        return name, None, None
    if i in (1, 2) and _turns_in(own, goal):
        name, goal = goals[0]
    return name, goal, (SECTOR, CLOSE) if _beat(own) < TURNS else None


def _told(own: View, task: dict) -> tuple[str, dict | None, tuple | None]:
    """The same of a company with a task."""
    if task["task"] == "wait":
        return "Wait", None, None
    return task["place"], grounds(own.arena)[task["place"]], REACH[task["task"]]


def _on_the_way(own: View, foes: list[dict], reach: float) -> bool:
    """As ``_near``, but only for a unit to which the enemy is not further from the company's ground than it is itself: a
    company fights its way there, and does not run after somebody who leaves."""
    hill = own.arena.hill
    def far(at) -> float:
        return length2(at[0] - hill["x"], at[1] - hill["y"])
    units = [_at(u) for u in (*own.machines, *own.squads) if u.status == FIGHTING]
    return any(length2(e["pos"][0] - at[0], e["pos"][1] - at[1]) < reach and far(e["pos"]) <= far(at) for e in foes for at in units)


def _kept(own: View, goal: dict, reach: float, style: str, orders: list[dict]) -> list[dict]:
    """The orders of a company's commander, but whoever he would send home though he can fight, or further than ``reach`` from
    the ground, goes under cover on it: the task was given by somebody above him. Left alone are machines that cannot shoot,
    planes, anti-aircraft guns, mortar and machine gun teams, and the destroyers of ``ambusher`` with their guards, who do their work from far off."""
    ahead, squads = 1 if own.side == "a" else -1, [s.id for s in own.squads]
    teams = {s.id for s in own.squads if s.team is not None}        # they stand where their weapon reaches from
    ids, out = [m.id for m in own.machines] + squads, []
    far_off = {m.id for m in own.machines if is_flak(own.catalog, own.specs[m.spec[2:]].hull_id)
               or own.specs[m.spec[2:]].hull_id == "tank_destroyer"} | (set(squads) if style == "ambusher" else teams)
    for order in orders:
        to, stay = order.get("to"), []
        away = isinstance(to, list) and length2(to[0] - goal["x"], to[1] - goal["y"]) > reach
        for uid in order["units"]:
            if order["action"] == "retreat" and uid in teams:
                out.append({"units": [uid], "action": "hold"})
            elif order["action"] == "retreat" and uid in squads or away and uid in ids and uid not in far_off and order["action"] != "retreat":
                dx, dy = SPOTS[ids.index(uid) % len(SPOTS)]
                out.append({"units": [uid], "action": "cover", "to": _inside(own.arena, [round(goal["x"] + dx * ahead, 1), round(goal["y"] + dy * ahead, 1)])})
            else:
                stay.append(uid)
        if stay:
            out.append({**order, "units": stay})
    return out


# -- the tasks of an AI commander (16.5) -------------------------------------------------

def fit(view: View, number: int) -> list:
    """The units of a company that can still do something: a damaged plane that is home for good cannot."""
    own = _company(view, number)
    return [u for u in (*own.machines, *own.squads) if u.status == FIGHTING] + [p for p in own.planes if flies_on(p)]



def grounds(arena: Arena) -> dict[str, dict]:
    """By name the places a company can be sent to, as ``Arena.hill`` has it: the hill, the ground beside it, and the others."""
    out = {_hill_name(arena): arena.hill, **{f"{name} ground": goal for name, goal in objectives(arena)[1:3]}}
    for place in arena.places:
        out.setdefault(place["name"], {**arena.hill, "x": place["x"], "y": place["y"]})
    return out


def _task(arena: Arena, entry: dict, path: str, reject) -> dict | None:
    """``{"task", "place"}`` as an answer has it, or None if that is no use."""
    task, at = entry.get("task"), entry.get("at")
    task = task.strip().lower() if isinstance(task, str) else None
    if task not in TASKS:
        reject(f"{path}.task", f"must be one of: {', '.join(TASKS)}")
        return None
    if task == "wait":
        return {"task": task}
    names = {name.lower(): name for name in grounds(arena)}
    wanted = at.strip().lower() if isinstance(at, str) else None
    place = _hill_name(arena) if wanted in ("hill", "the hill") else names.get(wanted)
    if place is None:
        reject(f"{path}.at", f"{task} needs \"at\", one of: {', '.join(names.values())}")
        return None
    return {"task": task, "place": place}


def _each(raw: object, key: str, companies: int, reject) -> dict[int, tuple[str, dict]]:
    """The entries of an answer by the company they name, the last one of each, with where they stand."""
    entries = raw.get(key) if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        reject(key, f"must be a list with an entry for each company{'' if key == 'companies' else ' that gets another task'}")
        return {}
    out = {}
    if len(entries) > 2 * companies:
        reject(key, f"only the first {2 * companies} entries were read")
    for n, entry in enumerate(entries[:2 * companies]):
        path = f"{key}[{n}]"
        number = entry.get("company") if isinstance(entry, dict) else None
        if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= companies:
            reject(path, f"needs \"company\", a number from 1 to {companies}")
            continue
        out[number] = path, entry
    return out


def staffed(catalog: dict, arena: Arena, side: str, raw: object) -> Force:
    """The force of an AI commander's build: who leads each company, what he brings, and his first task. Never raises for
    anything in ``raw``: a company of which it says nothing usable gets what ``DEFAULTS`` and ``objectives`` say."""
    rejections: list[dict] = []

    def reject(path: str, why: str) -> None:
        rejections.append({"path": path, "reason": why})
    count, tasks = catalog["companies"], []
    entries = _each(raw, "companies", count, reject)
    places = [_hill_name(arena), *(f"{name} ground" for name, _ in objectives(arena)[1:3])]
    for i in range(count):
        path, entry = entries.get(i + 1, (None, {}))
        style, task = entry.get("commander"), {"task": "attack", "place": places[i]} if i < 3 else {"task": "wait"}
        style = style.strip().lower() if isinstance(style, str) else None
        if path is None:
            if isinstance(raw, dict) and isinstance(raw.get("companies"), list):       # else that has been said
                reject("companies", f"company {i + 1} is missing")
        else:
            task = _task(arena, entry, path, reject) or task
            if style not in STYLES:
                reject(f"{path}.commander", f"must be one of: {', '.join(STYLES)}")
        tasks.append({"commander": style if style in STYLES else DEFAULTS[i], **task, "since": 0.0})
    force = check_force(catalog, arena, side, Battalion("+".join(task["commander"] for task in tasks), count).build(catalog, arena, side))
    plan = raw.get("plan") if isinstance(raw, dict) else None
    units = [unit["company"] for unit in (*force.machines, *force.squads, *force.planes)]
    force.raw, force.tasks = raw, [{**task, "left": units.count(i)} for i, task in enumerate(tasks, 1)]
    force.plan = plan.strip()[:PLAN_MAX] if isinstance(plan, str) else ""
    force.rejections = few(rejections + force.rejections)
    return force


def told(view: View, raw: object) -> tuple[list[dict], list[dict]]:
    """The tasks of a side after its AI commander's orders, and what was refused of them. No answer, None, changes nothing."""
    left = [len(fit(view, number)) for number in range(1, len(view.tasks) + 1)]
    tasks, rejections = [{**task, "left": count} for task, count in zip(view.tasks, left)], []

    def reject(path: str, why: str) -> None:
        rejections.append({"path": path, "reason": why})
    if raw is None:
        return tasks, rejections
    for number, (path, entry) in _each(raw, "orders", len(tasks), reject).items():
        if not left[number - 1]:
            reject(path, f"company {number} has nobody left who fights")
            continue
        task, old = _task(view.arena, entry, path, reject), tasks[number - 1]
        if task is not None and (task["task"], task.get("place")) != (old["task"], old.get("place")):
            tasks[number - 1] = {"commander": old["commander"], **task, "since": view.t, "left": old["left"]}
    return tasks, few(rejections)


def carried_out(view: View, tasks: list[dict]) -> dict:
    """The orders for the units with which their commanders carry out these tasks."""
    return Battalion("+".join(task["commander"] for task in tasks), len(tasks)).command(replace(view, tasks=tasks))


def objectives(arena: Arena) -> list[tuple[str, dict]]:
    """What the companies go for, in their order: a name, and a place as ``Arena.hill`` has it. The same for both
    sides, so that they meet."""
    hill, low = arena.hill, _low_side(arena)
    beside = [("North" if way > 0 else "South", {**hill, **_ground(arena, way)}) for way in (low, -low)]
    return [("Hill", hill), *beside, ("Reserve", hill)]


def _hill_name(arena: Arena) -> str:
    return next(place["name"] for place in arena.places if place["kind"] == "hill")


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
