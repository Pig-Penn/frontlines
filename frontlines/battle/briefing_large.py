"""What an AI commander of a larger battle is told (docs/battle-large-contracts.md, section 16.5).

It leads companies, not units: who commands each, and what that one is to do. As in ``briefing`` two rules texts
never change during a battle and are the same for both sides, and two texts say how things stand; ``orders_text``
is made from a ``View`` alone. It has no list of units: a side has up to 32, and their commanders lead them.
"""

from __future__ import annotations

from .briefing import (_clock, _compass, _ends, _far, _field, _foe_word, _infantry, _machine_word, _many, _places,
                       _plane_word, _planes, _squad_word, _where, bites, flies_on)
from .commanders import FRESH_S, STYLES, ScriptedCommander
from .companies import REACH, TASKS, _at, _company, _hill_name, fit, grounds, objectives
from .damage import can_move, can_shoot
from .model import FIGHTING, Arena, Machine, Squad, View
from .parts import PLAN_MAX

AT_M = 200.0                # who is this near to the hill or the ground beside it is counted there, others at the nearest place
HILL_MOST = 6               # the last changes on the hill that are told
CONTACT_M = 300.0           # an enemy this near to a unit of a company is one that it is near
WAYS = {
    "hunter": "goes round one side of its ground with all tanks together and falls on one enemy after the other. For open attack.",
    "ambusher": "hides tank destroyers that cover its ground from far off, with men to guard them, and tanks that strike late. The "
                "destroyers stay on your own half as long as the company has a tank. For the hill or a ground on your side of it that the enemy must come to; slow to attack.",
    "steady": "takes its ground with a heavy tank in front and stays there behind the crest. For the hill, and to hold what was taken.",
    "raider": "lays rocket squads in ambush, sends its car, if it has one, round the enemy, and strikes with its tanks at whoever comes or is found.",
    "combined": "sends rifles at the enemy's guns and rockets into ambush, while its tanks wait close behind until that has worked.",
}


# -- what does not change ----------------------------------------------------------------

def _brings(catalog: dict, arena: Arena, style: str) -> str:
    """``3 medium tanks, 1 light tank, 2 rifle squads``."""
    built = ScriptedCommander(style).build(catalog, arena, "a")
    words, count = {}, {}
    for design in built["designs"]:
        hull = design["hull"]
        words[design["name"]] = _squad_word(catalog, design["weapon"]) if hull == "squad" else \
            _plane_word(hull) if hull in _planes(catalog) else _machine_word(hull)
    for entry in built["force"]:
        word = words[entry["design"]]
        count[word] = count.get(word, 0) + 1
    return ", ".join(_many(number, word) for word, number in count.items())


def _commanders(catalog: dict, arena: Arena) -> list[str]:
    return [f"- {style} ({_brings(catalog, arena, style)}): {WAYS[style]}" for style in STYLES]


def _tasks(catalog: dict) -> list[str]:
    far, near = REACH["attack"]
    return [
        f"- attack with \"at\": take that ground and fight whoever is within about {far:.0f} m of it, or comes within {near:.0f} m of the company.",
        f"- hold with \"at\": go there if need be, stay, and go after nobody who is more than about {REACH['hold'][0]:.0f} m from it.",
        "- wait: stop where they are, and fire only at whom they see from there. For a reserve." + (" Its planes fly on." if _planes(catalog) else ""),
        "In the first minute and a half of the battle the men go ahead and the tanks form up behind their ground; then these go on to it (ambusher's up to a minute later). "
        "That is no reason for another task. A machine that cannot shoot any more goes home.",
        "A company does its task until you give it another one. It never leaves its ground by itself, not even when nobody is left there to "
        "fight, or when the enemy is winning on the hill: that is for you to see."]


def _ground(arena: Arena) -> list[str]:
    beside = [f"- {name} ground: the best ground beside the hill, at ({goal['x']:.0f}, {goal['y']:.0f})" for name, goal in objectives(arena)[1:3]]
    return ["THE BATTLEFIELD", *_field(arena), "Grounds a company can be sent to:", *beside, *_places(arena)]


def _start(catalog: dict, arena: Arena) -> str:
    """Where each company starts, whatever its task."""
    low, high = (f"{name} ground" for name, _ in objectives(arena)[1:3])
    lines = [f"company 1 opposite {_hill_name(arena)}", f"company 2 opposite {low}", f"company 3 opposite {high}", "company 4 behind company 1"]
    return f"They start in your zone: {', '.join(lines[:catalog['companies']])}."


def build_rules(catalog: dict, arena: Arena) -> str:
    count = catalog["companies"]
    return "\n".join([
        f"You command one side in a battle with the technology of the 1940s. Each side has {count} companies of fighting machines"
        f"{' and infantry' if _infantry(catalog) else ''}, each worth {catalog['budget'] // count} points. You choose a commander for each company. "
        "He picks its machines and gives the orders to its units; you tell him what his company is to do, "
        f"now for the start and then every {catalog['end']['round_s']} seconds.",
        "", *_ends(catalog, arena),
        "", "COMMANDERS to choose from. One alone against one, each wins about as often as the others. The same one may lead several companies.",
        *_commanders(catalog, arena),
        "", "TASKS", *_tasks(catalog),
        "", *_ground(arena), _start(catalog, arena),
        "", "YOUR ANSWER",
        "- plan: one or two short sentences, 30 words at most: how your side will win.",
        f"- companies: for each company from 1 to {count} its number (\"company\"), its \"commander\", its first \"task\" and, but for wait, where (\"at\", the "
        "name of a ground)."])


def orders_rules(catalog: dict, arena: Arena) -> str:
    return "\n".join([
        f"You command one side in a battle of tanks{' and infantry' if _infantry(catalog) else ''} with the technology of the 1940s, "
        f"{catalog['companies']} companies on each side. Each company has a commander who gives the orders to its units. Every {catalog['end']['round_s']} seconds "
        "you may give companies another task.",
        "", *_ends(catalog, arena),
        "", "TASKS", *_tasks(catalog),
        "", "THE COMMANDERS, and how each goes about it", *(f"- {style}: {WAYS[style]}" for style in STYLES),
        "", "WHAT TO KNOW",
        "- Only the hill wins the battle by itself. The ground beside it is worth having because from there a company comes at the enemy on the hill from the side.",
        "- Companies that fight one by one lose one by one. Send two at the same ground at the same time to break the enemy there.",
        "- In a minute tanks come about 400 m far and squads about 200 m, less under fire. One that is called off in the middle of a fight turns its back to the enemy, "
        "so change a task when there is a reason, not every round.",
        "- When a company has nobody left to fight at its ground, send it to the hill or to where another one is in trouble.",
        "- When the enemy's clock on the hill runs, send every company that can be there in time to attack the hill.",
        "- You see only what your units see. No enemy known at a place does not mean that nobody is there.",
        "", *_ground(arena),
        "", "YOUR ANSWER",
        "- plan: one or two short sentences, 30 words at most: what you want now and why.",
        "- orders: only the companies that get another task, each with its number (\"company\"), the \"task\" and, but for wait, where (\"at\", the name of a "
        "ground). An empty list leaves all as they are."])


def _total(values) -> float:
    """``sum`` rounds in another way in other versions of Python (contracts section 1)."""
    total = 0
    for value in values:
        total += value
    return total


# -- how things stand --------------------------------------------------------------------

def build_text(catalog: dict, arena: Arena, side: str, said: str = "", rejections: list | None = None, missed: str | None = None) -> str:
    """The side's own part. ``said`` and ``rejections`` are of the last attempt, ``missed`` why there was none."""
    ahead = "east" if side == "a" else "west"
    lines = [f"You are side {side}. You start in the {'west' if side == 'a' else 'east'}; the hill and the enemy are to the {ahead}.",
             _start(catalog, arena), f"Name a commander and a task for each of your {catalog['companies']} companies."]
    if missed is not None:
        lines += ["", f"Your last answer could not be used ({missed}). Answer again, shorter."]
    if rejections:
        lines += ["", "You have already sent this:", said, "", "What was wrong with it:",
                  *(f"- {r['path'] or 'answer'}: {r['reason']}" for r in rejections[:12]), "Send the whole answer again, corrected."]
    return "\n".join(lines)


def _doing(task: dict) -> str:
    return task["task"] + (f" {task['place']}" if "place" in task else "")


def _units(view: View, own: View) -> str:
    """``2 medium tanks (1 cannot drive), 1 rifle squad (6 of 8 men)``."""
    kinds: dict[str, list] = {}
    for unit in (*own.machines, *own.squads):
        if unit.status == FIGHTING:
            word = _squad_word(view.catalog, view.squad_specs[unit.spec[2:]].weapon) if isinstance(unit, Squad) else _machine_word(view.specs[unit.spec[2:]].hull_id)
            kinds.setdefault(word, []).append(unit)
    parts = []
    for word, units in kinds.items():
        notes = []
        if isinstance(units[0], Machine):
            stuck = len([m for m in units if not can_move(m) and not view.specs[m.spec[2:]].fixed])
            mute = len([m for m in units if not can_shoot(m)])
            notes = [f"{stuck} cannot drive"] * bool(stuck) + [f"{mute} cannot shoot"] * bool(mute)
        else:
            men, pinned = _total(len(s.up()) for s in units), len([s for s in units if s.pinned])
            notes = [f"{men} of {_total(len(s.men) for s in units)} men"] + [f"{pinned} pinned down"] * bool(pinned)
            dry = len([s for s in units if view.squad_specs[s.spec[2:]].weapon != "rifles" and not bites(view.catalog, s, view.squad_specs[s.spec[2:]])])
            notes += [f"{dry} with nothing left against tanks"] * bool(dry)
        parts.append(_many(len(units), word) + (f" ({', '.join(notes)})" if notes else ""))
    planes = [p for p in own.planes if flies_on(p)]
    parts += [_plane_word(view.plane_specs[p.spec[2:]].kind_id) + ("" if p.on else " (away)") for p in planes]
    return ", ".join(parts)


def _middle(own: View) -> tuple[float, float] | None:
    """Where the unit stands that is nearest to all others: a company's middle, but no place where nobody is."""
    at = [tuple(_at(u))[:2] for u in (*own.machines, *own.squads) if u.status == FIGHTING]
    return min(at, key=lambda p: (_total(_far(p, q) for q in at), p)) if at else None


def _near(view: View, own: View, foes: dict) -> str:
    """Whom a company is near."""
    at = [_at(u) for u in (*own.machines, *own.squads) if u.status == FIGHTING]
    close = [e for e in foes.values() if any(_far(e["pos"], p) < CONTACT_M for p in at)]
    return f"near {_listed(view, close)}" if close else "nobody known near it"


def _listed(view: View, foes: list[dict]) -> str:
    """``2 medium tanks, 1 rifle squad``."""
    count: dict[str, int] = {}
    for entry in foes:
        word = _foe_word(view, entry)
        count[word] = count.get(word, 0) + 1
    return ", ".join(_many(number, word) for word, number in count.items())


def _lines_of(view: View, number: int, task: dict, foes: dict) -> list[str]:
    own = _company(view, number)
    units = [*own.machines, *own.squads, *own.planes]
    left = fit(view, number)
    lost = task["left"] - len(left)                         # since the last round began: a wreck that burns out later is not lost twice
    head = f"COMPANY {number} ({task['commander']})"
    if not left:
        return [f"{head}: nobody left who fights."]
    lines = [f"{head}: task {_doing(task)}, since {_clock(task['since'])}.",
             f"- {len(left)} of {len(units)} units fight: {_units(view, own)}." + (f" Lost in the last round: {_many(lost, 'unit')}." if lost > 0 else "")]
    middle = _middle(own)
    if middle is not None:
        way = ""
        if "place" in task:
            goal = grounds(view.arena)[task["place"]]
            ground = [u for u in (*own.machines, *own.squads) if u.status == FIGHTING]
            there = len([u for u in ground if _far(_at(u), (goal["x"], goal["y"])) <= goal["r"]])
            way = f"; {there} of {len(ground)} on {task['place']}" if there else \
                f"; {_far(middle, (goal['x'], goal['y'])):.0f} m from {task['place']}"
        lines.append(f"- Around {_where(view.arena, *middle)}{way}; {_near(view, own, foes)}.")
    return lines


def _who_is_where(view: View, foes: dict) -> list[str]:
    """By grounds, the hill first: which companies are there, and which enemies as far as is known."""
    all_of = grounds(view.arena)
    main = list(all_of)[:3]

    def at(pos) -> str:
        best = min(main, key=lambda name: _far(pos, (all_of[name]["x"], all_of[name]["y"])))
        if _far(pos, (all_of[best]["x"], all_of[best]["y"])) <= AT_M:
            return best
        return min(all_of, key=lambda name: _far(pos, (all_of[name]["x"], all_of[name]["y"])))
    ours: dict[str, dict[int, int]] = {}
    theirs: dict[str, list] = {}
    for unit in (*view.machines, *view.squads):
        if unit.status == FIGHTING:
            there = ours.setdefault(at(_at(unit)), {})
            number = view.companies[unit.id]
            there[number] = there.get(number, 0) + 1
    for entry in foes.values():
        theirs.setdefault(at(entry["pos"]), []).append(entry)
    lines = []
    for name in all_of:
        if name in main or name in theirs:
            own = ", ".join(f"{_many(n, 'unit')} of company {number}" for number, n in sorted(ours.get(name, {}).items()))
            seen = theirs.get(name, [])
            hidden = len([e for e in seen if not e["seen"]])
            enemy = _listed(view, seen) + (f" ({hidden} out of sight now)" if hidden else "") if seen else "none known"
            lines.append(f"- {name}: yours {own or 'none'}; enemy {enemy}.")
    return lines


def _news(view: View, last: dict) -> list[str]:
    """What the last round brought, but for the losses that stand beside each company."""
    hill = []
    for e in last["events"]:
        if e["type"] == "hill":
            who = "nobody" if e["side"] is None else "you" if e["side"] == view.side else "THE ENEMY"
            hill.append(f"- {_clock(e['t'])} {who} alone on the hill{', but a squad there stopped the clock' if 'stopped' in e else ''}")
    before = _total(task["left"] for task in view.tasks)
    lost = before - _total(len(fit(view, number)) for number in range(1, len(view.tasks) + 1))
    return [f"- You lost {_many(max(0, lost), 'unit')} of the {before} that could still fight."] + hill[-HILL_MOST:]


def orders_text(view: View) -> str:
    end, hill, side = view.catalog["end"], view.hill, view.side
    whole = end["rounds"] * end["round_s"]
    foes = {uid: e for uid, e in view.known.items() if e["status"] == FIGHTING and (e["seen"] or view.t - e["t"] < FRESH_S)}
    older = [e for uid, e in view.known.items() if e["status"] == FIGHTING and uid not in foes]
    beaten = [uid for uid, e in view.known.items() if e["status"] != FIGHTING]
    lines = [
        f"You are side {side}. Your side of the field is the {'west' if side == 'a' else 'east'}, the enemy's is the {'east' if side == 'a' else 'west'}.",
        f"Round {view.round + 1} of {end['rounds']}: {_clock(view.t)} played, {_clock(max(0.0, whole - view.t))} left."]
    if hill["side"] is None:
        lines.append("The hill is held by nobody alone.")
    else:
        left = max(0.0, end["hill_s"] - hill["clock"])
        lines.append(f"YOU hold the hill alone, for {hill['clock']:.0f} s; {left:.0f} s more win the battle. Keep a company on it." if hill["side"] == side else
                     f"THE ENEMY holds the hill alone, for {hill['clock']:.0f} s. In {left:.0f} s you lose, unless a company of yours gets on to it.")
        if "stopped" in hill:
            lines.append("But the clock STANDS STILL while an enemy squad there is not pinned down. Have a company attack the hill." if hill["side"] == side else
                         "Your squad on the hill makes that clock STAND STILL while it is not pinned down.")
    if view.last is not None:
        lines += ["", "LAST ROUND", *_news(view, view.last)]
        if view.last["missed"]:
            lines.append(f"- You gave no usable answer ({view.last['missed']}), so all tasks stayed.")
        elif view.last["plan"]:
            lines.append(f"- Your plan was: {view.last['plan']}")
        lines += [f"- NOT DONE, {r['path'] or 'answer'}: {r['reason']}" for r in view.last["rejections"][:8]]
    lines += ["", "YOUR COMPANIES"]
    for number, task in enumerate(view.tasks, 1):
        lines += _lines_of(view, number, task, foes)
    lines += ["", f"WHO IS WHERE: who is within {AT_M:.0f} m of the hill or of the ground beside it, and the others by the place nearest to them; enemies "
              f"seen in the last {FRESH_S:.0f} seconds", *_who_is_where(view, foes)]
    if older:
        lines.append(f"Seen earlier, and perhaps elsewhere by now: {_listed(view, older)}.")
    lines.append(f"Enemy units known to be out of the fight: {len(beaten)}.")
    planes = [f"{_plane_word(e['kind'])}{'' if e['seen'] else ' (out of sight)'}" for e in view.sky.values() if e["status"] == FIGHTING]
    if planes:
        lines.append(f"Enemy planes: {', '.join(planes)}.")
    alive = alive_companies(view)
    lines += ["", f"Which of the companies {', '.join(map(str, alive))} get another task?"]
    return "\n".join(lines)


def alive_companies(view: View) -> list[int]:
    return [number for number in range(1, len(view.tasks) + 1) if fit(view, number)]


# -- schemas -----------------------------------------------------------------------------

def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _forms(arena: Arena, numbers: list[int], more: dict) -> dict:
    """An entry for one of the companies: with a ground, or to wait."""
    first = {"company": {"type": "integer", "enum": numbers}, **more}
    at = {"type": "string", "enum": list(grounds(arena))}
    return {"anyOf": [_object({**first, "task": {"type": "string", "enum": [task for task in TASKS if task != "wait"]}, "at": at}),
                      _object({**first, "task": {"type": "string", "enum": ["wait"]}})]}


def build_schema(catalog: dict, arena: Arena) -> dict:
    count = catalog["companies"]
    return _object({"plan": {"type": "string", "maxLength": PLAN_MAX},
                    "companies": {"type": "array", "minItems": count, "maxItems": count,
                                  "items": _forms(arena, list(range(1, count + 1)), {"commander": {"type": "string", "enum": list(STYLES)}})}})


def orders_schema(arena: Arena, numbers: list[int]) -> dict:
    return _object({"plan": {"type": "string", "maxLength": PLAN_MAX},
                    "orders": {"type": "array", "maxItems": len(numbers), "items": _forms(arena, numbers, {})}})
