"""What an AI commander is told (docs/battle-contracts.md section 11.2).

Two rules texts that never change during a battle and are the same for both
sides, so that a model server can reuse what it has read, and two texts that say
how things stand. ``orders_text`` is made from a ``View`` alone, and the build's
from what both sides may know: the parts, the battlefield and the side's own
attempt. Every number comes from the catalog, but for how forces and scouts did in
test battles, which docs/battle-cars-plan.md section 6 records. Without cars among
the parts, cars are not mentioned.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .damage import can_move, can_shoot, effective
from .maths import PI, atan2, cos, length2
from .model import CREW, FIGHTING, Arena, Force, Machine, Spec, View
from .parts import fitting_engines, fitting_guns, fitting_tracks, fitting_turrets, make_spec, on_wheels, thickest

NEWS_MAX = 24               # lines about the last round
UNSPENT = 150               # points left over that are worth asking again for
COMPASS = ("east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east")
KINDS = {"hill": "the hill", "wood": "a wood", "house": "a house", "ridge": "high ground",
         "hollow": "low ground"}
PARTS = {"track_l": "left track", "track_r": "right track", "ring": "turret ring", "fuel": "fuel tank",
         "ammo": "ammunition", "barrel": "gun barrel", "breech": "gun breech"}
RESULTS = {"through": "went through", "stopped": "stopped by the armour", "ricochet": "bounced off",
           "track": "on a track", "wheel": "on a wheel", "barrel": "on the gun barrel", "blast": "burst beside it"}


@dataclass
class Prompt:
    """One question to a model, in the form a war leader's ``take_turn`` reads."""
    rules: str
    situation: str
    schema: dict
    static: dict = field(default_factory=dict)      # none of the war game's switches

    def static_text(self) -> str:
        return self.rules

    def situation_text(self) -> str:
        return self.situation


# -- words ---------------------------------------------------------------------------

def _clock(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def _compass(dx: float, dy: float) -> str:
    return COMPASS[int(atan2(dy, dx) / (PI / 4) + 8.5) % 8]


def _where(arena: Arena, x: float, y: float) -> str:
    """``(512, 380), 90 m south of Orn Hill``."""
    near = min(arena.places, key=lambda p: length2(x - p["x"], y - p["y"]))
    far = length2(x - near["x"], y - near["y"])
    spot = f"({x:.0f}, {y:.0f})"
    if far < 25:
        return f"{spot}, at {near['name']}"
    return f"{spot}, {int(far / 10 + 0.5) * 10} m {_compass(x - near['x'], y - near['y'])} of {near['name']}"


def _many(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def _times(number: int) -> str:
    return "once" if number == 1 else f"{number} times"


def _kmh(speed: float) -> int:
    return int(speed * 3.6 + 0.5)


def _machine_word(hull_id: str) -> str:
    if hull_id == "squad":
        return "infantry squad"
    if hull_id.endswith("_car"):
        return hull_id.replace("_", " ")
    return "fixed gun" if hull_id == "mount" else f"{hull_id} tank"


def _part(name: str) -> str:
    if name.startswith("wheel_"):                       # wheel_l2: the second on the left, from the front
        return f"{'left' if name[6] == 'l' else 'right'} wheel {name[7:]}"
    return PARTS.get(name, name)


def _cars(catalog: dict) -> bool:
    return any(on_wheels(hull) for hull in catalog["hulls"].values())


def _movers(catalog: dict) -> str:
    return "tanks or cars" if _cars(catalog) else "tanks"


def _places(arena: Arena) -> list[str]:
    lines = []
    for p in arena.places:
        far = "" if p["kind"] == "hill" else \
            f", {_way(arena, p['x'], p['y'])} of the hill"
        lines.append(f"- {p['name']}: {KINDS.get(p['kind'], p['kind'])} at ({p['x']:.0f}, {p['y']:.0f}){far}")
    return lines


def _way(arena: Arena, x: float, y: float) -> str:
    dx, dy = x - arena.hill["x"], y - arena.hill["y"]
    return f"{int(length2(dx, dy) / 10 + 0.5) * 10} m {_compass(dx, dy)}"


def _ends(catalog: dict, arena: Arena) -> list[str]:
    end = catalog["end"]
    return [
        "You win when one of these happens:",
        "- every enemy machine is out of the fight (destroyed, or its crew has given it up);",
        f"- your {_movers(catalog)} have been on {arena.hill['name']}, the hill in the middle, for {end['hill_s']} seconds "
        "without a break and without an enemy one on it. Fixed guns do not count;",
        f"- time runs out ({_clock(end['rounds'] * end['round_s'])}), or nothing on the field can drive any more and "
        f"nobody has fired for {end['quiet_s']} seconds, and your machines still fighting cost over "
        f"{end['draw_share'] * catalog['budget']:.0f} points more than the enemy's. Less is a draw."]


def _field(arena: Arena) -> list[str]:
    a, b = arena.zones["a"], arena.zones["b"]
    return [
        f"The battlefield is {arena.name}, {arena.size:.0f} m by {arena.size:.0f} m. x runs from west (0) to east, "
        "y from south (0) to north.",
        f"Side a starts in the west (x {a[0]:.0f} to {a[1]:.0f}), side b in the east (x {b[0]:.0f} to {b[1]:.0f}).",
        f"{arena.hill['name']} is a circle of {arena.hill['r']:.0f} m around "
        f"({arena.hill['x']:.0f}, {arena.hill['y']:.0f})."]


# -- the build -------------------------------------------------------------------------

EXAMPLES = (
    ("a fast light tank", "light", "e200", "standard", "small", "50", (40, 15, 10), (40, 15, 10)),
    ("a medium tank", "medium", "e300", "standard", "medium", "75l", (80, 35, 25), (90, 40, 30)),
    ("a cheaper medium tank", "medium", "e200", "standard", "medium", "50", (50, 25, 15), (50, 25, 15)),
    ("a heavy tank", "heavy", "e500", "wide", "large", "88", (110, 60, 40), (120, 60, 45)),
    ("an armoured car", "armoured_car", "e200", "tyres", "small", "50", (30, 10, 10), (30, 15, 10)),
    ("a scout car", "scout_car", "e200", "tyres", "open", "20", (15, 10, 10), (15, 10, 10)),
    ("a fixed gun", "mount", None, None, "shield", "75l", None, (20, 10, 10)),
)


def _cruise(catalog: dict, spec: Spec) -> float:
    """About how fast it goes on level ground, m/s: what the hull allows, or
    where the engine's power is used up by rolling."""
    rule = catalog["physics"]
    drag = spec.mass * rule["gravity"] * spec.tracks["rolling"]
    return min(spec.hull["top_speed"], spec.engine["power"] * rule["efficiency"] / drag)


def _worth(catalog: dict, spec: Spec) -> str:
    text = f"costs {spec.cost}, weighs {spec.mass / 1000:.1f} t"
    return text if spec.fixed else f"{text}, about {_kmh(_cruise(catalog, spec))} km/h"


def _examples(catalog: dict) -> list[str]:
    lines = []
    for what, hull, engine, tracks, turret, gun, body, top in EXAMPLES:
        faces = ("front", "side", "rear")
        design = {"name": "x", "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
                  "armour": {"turret": dict(zip(faces, top))}}
        if body is not None:
            design["armour"]["hull"] = dict(zip(faces, body))
        spec, _ = make_spec(catalog, design)
        if spec is None:                                # a catalog with other parts
            continue
        parts = [hull, engine, tracks, turret, gun] if body is not None else [hull, turret, gun]
        plates = f"hull {'/'.join(map(str, body))}, turret {'/'.join(map(str, top))}" if body is not None \
            else f"shield front {top[0]}"
        if body is not None:
            plates += f" (front/side/rear; the hull front counts as {effective(body[0], cos(spec.hull['slope']['front'])):.0f} mm)"
        lines.append(f"- {what}: {' + '.join(parts)}, armour {plates}: "
                     f"{_worth(catalog, spec)}")
    return lines


def build_rules(catalog: dict, arena: Arena) -> str:
    hulls, engines, turrets = catalog["hulls"], catalog["engines"], catalog["turrets"]
    guns, armour, end = catalog["guns"], catalog["armour"], catalog["end"]
    lines = [
        "You command one side in a battle between two small forces of fighting machines, with the technology of "
        "the 1940s. First each side secretly designs its machines and chooses where they start. Then the battle "
        f"runs, and every {end['round_s']} seconds you give orders. Now you design.",
        "", *_ends(catalog, arena), "",
        "BUDGET",
        f"You have {catalog['budget']} points for the whole force: 1 to {catalog['max_machines']} machines of at most "
        f"{catalog['max_designs']} designs. Points not spent are lost. Machines past the budget are dropped from the "
        "end of your list, so add up the costs.",
        "", "HULLS"]
    for hid, hull in hulls.items():
        fits_t = fitting_turrets(catalog, hull)
        if hull["fixed"]:
            lines.append(f"- {hid} (cost {hull['cost']}): a gun fixed to the ground. It never moves; it turns the gun "
                         f"{_degrees(turrets[fits_t[0]]['arc'])} degrees to each side. Turret: only "
                         f"{', '.join(fits_t)}. It has no engine, tracks or hull armour (what you write there is ignored), and "
                         "is small and hard to see, but its crew is open to shell bursts.")
            continue
        fits_e = fitting_engines(catalog, hull)
        slope = effective(1.0, cos(hull["slope"]["front"]))
        lines.append(f"- {hid} (cost {hull['cost']}): engines {', '.join(fits_e)}; turrets {', '.join(fits_t)}. At most "
                     f"{hull['max_mass'] / 1000:g} t in all, {_kmh(hull['top_speed'])} km/h. Its sloped front plate "
                     f"counts {slope:.1f} times its thickness."
                     + (f" A car on {2 * len(hull['axles'])} wheels, hard to see, fast forwards and backwards, slow in "
                        f"woods. It cannot turn on the spot, and no plate may be over {thickest(catalog, hull)} mm: "
                        "nearly every gun goes through." if on_wheels(hull) else ""))
    lines += ["", "TURRETS (a gun that is not in the list does not fit)"]
    for tid, turret in turrets.items():
        men = len([seat for seat in CREW if seat in turret["inside"]])
        crew = "1 man who does everything, so it reloads half as fast" if men == 1 else \
            f"{men} men" + ("" if "loader" in turret["inside"] else " and no loader, so it reloads half as fast")
        lines.append(f"- {tid} (cost {turret['cost']}, {crew}): guns {', '.join(fitting_guns(catalog, turret))}"
                     + (". Only for the mount" if turret["ring"] == 0 else
                        ". No roof: its crew sees further, but shells that burst beside it hurt them" if turret["open"]
                        else ""))
    lines += ["", "GUNS (penetration in mm of steel, close by and hitting straight on)"]
    for gid, gun in guns.items():
        lines.append(f"- {gid} (cost {gun['cost']}): goes through {gun['pen']} mm, a shot every {gun['reload']:g} s, "
                     f"{'strong' if gun['he']['blast'] >= 7 else 'weak'} against fixed guns")
    lines += ["", "ENGINES", "- " + "; ".join(f"{eid} (cost {e['cost']}): {e['power'] // 1000} kW"
                                              for eid, e in engines.items()),
              *_running(catalog),
              "", "ARMOUR",
              f"Whole mm from {armour['min']} to {armour['max']} for the front, side and rear of the hull and of the "
              f"turret. Every tonne costs {armour['cost_per_tonne']:g} points and slows the machine. A shell that gets "
              "through usually wrecks something inside; about two such hits put a tank out. Most shots hit the front.",
              "", "EXAMPLES of what things come to", *_examples(catalog), *_mixing(catalog),
              "", "THE BATTLEFIELD", *_field(arena), "Places:", *_places(arena),
              "", "YOUR ANSWER",
              "- plan: one or two short sentences, 30 words at most: what force you want and how it will win.",
              "- designs: each different design once, with a short name of its own.",
              "- force: which design, how many of it (\"count\"), and where they start. "
              "\"at\" is \"start\" (a line at the front of your zone), a place in your zone, or [x, y] "
              "in your zone. A machine may stand in a wood, where it is hard to see."]
    return "\n".join(lines)


def _mixing(catalog: dict) -> list[str]:
    """What cars are good for, as measured (docs/battle-cars-plan.md, section 6)."""
    if not _cars(catalog):
        return []
    return ["In test battles 3 medium tanks with 2 cars did as well as 4 medium tanks against light and heavy tanks, but "
            "won only 3 in 8 against those 4. Cars alone won a third. A car is there to find the enemy and to come at his "
            "side; it loses a duel with a tank."]


def _running(catalog: dict) -> list[str]:
    """What tanks and what cars run on: both go into a design's ``tracks``."""
    lines, tracks = [], catalog["tracks"]
    for title, tyre, tip in (("TRACKS", False, "Wider tracks grip better and break less often."),
                             ("TYRES (only for cars, which take no tracks; write them as \"tracks\")", True,
                              "runflat is shot to pieces less often.")):
        fits = [t for t in tracks if tracks[t].get("tyre", False) == tyre]
        if fits:
            lines += [title, "- " + "; ".join(f"{t} (cost {tracks[t]['cost']})" for t in fits) + f". {tip}"]
    return lines


def _degrees(radians: float) -> int:
    return int(radians * 180 / PI + 0.5)


def spent(force: Force) -> int:
    """What the machines of a force cost."""
    total = 0
    for m in force.machines:
        total += force.specs[m["design"]].cost
    return total


def build_text(catalog: dict, arena: Arena, side: str, tried: Force | None = None,
               said: str = "", missed: str | None = None) -> str:
    """The side's own part. ``tried`` is the last attempt as checked, ``said`` the
    answer as it came, ``missed`` why there was none."""
    low, high = arena.zones[side]
    x = high - 60 if side == "a" else low + 60
    inside = [f"{p['name']} ({KINDS.get(p['kind'], p['kind'])})" for p in arena.places if low <= p["x"] <= high]
    lines = [
        f"You are side {side}. Your zone is the {'west' if side == 'a' else 'east'}: x from {low:.0f} to {high:.0f}, "
        f"any y. The hill and the enemy are to the {'east' if side == 'a' else 'west'}.",
        f"\"start\" puts machines in a line near x {x:.0f}. Places in your zone: {', '.join(inside) or 'none'}.",
        f"Budget: {catalog['budget']} points."]
    if missed is not None:
        lines += ["", f"Your last answer could not be used ({missed}). Answer again, shorter."]
    if tried is not None:
        lines += ["", "You have already sent this:", said, "", *_verdict(catalog, tried)]
    return "\n".join(lines)


def _verdict(catalog: dict, tried: Force) -> list[str]:
    """What is wrong with an attempt, and what there still is to spend."""
    wrong = [r for r in tried.rejections if not _says_standard(r)]
    lines = ["What is wrong with it:" if wrong else "It is legal."]
    lines += [f"- {r['path'] or 'build'}: {r['reason']}" for r in wrong[:12]]
    if is_standard(tried):
        return lines + ["Nothing of it could take the field. Send the whole build again, corrected."]
    lines += [f"- design {name} is good: {_worth(catalog, spec)}" for name, spec in tried.specs.items()]
    left, room = catalog["budget"] - spent(tried), catalog["max_machines"] - len(tried.machines)
    fits = [(min(room, left // spec.cost), name) for name, spec in tried.specs.items() if spec.cost <= left]
    lines.append(f"As it is, {_many(len(tried.machines), 'machine')} would take the field, for {spent(tried)} of "
                 f"{catalog['budget']} points. The other {left} would be lost.")
    if fits and room > 0:
        lines.append("They would still buy " + ", or ".join(f"{count} more {name}" for count, name in fits) + ".")
    lines.append(("Correct what is wrong and send" if wrong else "Send") + " the whole build again. Keep the designs "
                 "that are good exactly as they are, and raise the counts to use the points.")
    return lines


def is_standard(force: Force) -> bool:
    """Whether ``check_force`` had to put in the default force."""
    return any(_says_standard(r) for r in force.rejections)


def _says_standard(rejection: dict) -> bool:
    return rejection["path"] == "force" and "plays the standard force" in rejection["reason"]


# -- the orders ------------------------------------------------------------------------

def orders_rules(catalog: dict, arena: Arena) -> str:
    end, sight, crew, cars = catalog["end"], catalog["sight"], catalog["crew"], _cars(catalog)
    lines = [
        "You command one side in a battle between two small forces of "
        f"{'tanks, cars' if cars else 'tanks'} and fixed guns, with the technology of the 1940s. Every {end['round_s']} "
        "seconds you give orders; your crews drive, aim and fire by themselves in "
        "between.",
        "", *_ends(catalog, arena), "",
        "ORDERS. One order is for one machine or several (\"units\") and has an \"action\":",
        "- attack with \"target\" (an enemy you know of): go after it, stop and fire when a shot has a good chance.",
        "- attack with \"to\" (a place or [x, y]): advance there and fight whatever is met on the way. The usual way "
        "to take the hill or to look for the enemy.",
        "- move with \"to\": drive there firing on the way but not stopping for it, then hold. Only for ground where you "
        "expect no enemy: a tank that drives on under fire hits little.",
        "- hold: stay, and fire at what comes in sight. \"face\" says which way to look.",
        "- cover, with or without \"to\": go to the nearest spot out of the enemy's sight, or behind a crest with only "
        "the turret showing.",
        "- retreat, with or without \"to\": back to your own zone, or there.",
        "- scout with \"to\": find a spot that sees the place and is hard to see, watch from there, and back out of "
        "sight when noticed. It fires only when shot at, and does not take the hill. Any machine that drives can do it"
        + ("; cars are best at it." if cars else "."),
        "A fixed gun can only hold, or attack a target from where it stands.",
        "Optional, and best left out: \"fire\" is free (default: the crew shoots when it can), return (only after it has "
        "been shot at) or never (it does not shoot at all); \"speed\" is full (default) "
        "or careful (slower, steadier gun).",
        "An order stands until you give that machine another one. A machine you leave out goes on with its order. "
        "The same order again changes nothing: a crew that stopped or fell back stays where it is until it gets a "
        "different one.",
        "",
        "WHAT TO KNOW",
        f"- A tank is seen from about {sight['base']:.0f} m, from further when it moves or fires, and from only "
        f"{sight['in_wood'] * 100:.0f}% of that in a wood."
        + (" A car is seen from less far." if cars else "")
        + " Hills, woods and houses block sight. You see only what your machines see.",
        "- Scouting helps most against an enemy who comes to you: one or two machines scout beside the hill while the "
        "others wait in cover for what they find, then all attack it. Against an enemy who sits still it gained nothing "
        "in test battles, so do not wait long.",
        "- Armour is thick in front and thin at the sides and the rear. Two or three tanks on one enemy, from "
        "different sides, beat one after the other. A tank alone usually loses, and so do tanks that arrive one by one: "
        "wait for the slow ones.",
        "- To come at an enemy's side, send one or two machines to attack \"to\" an [x, y] beside or behind him, not over "
        "the hill, while the others keep him busy from the front.",
        "- Shells that are stopped or bounce off say that the plate is too thick from there: get to its side or closer.",
        "- Nothing is repaired during a battle, though men change seats. A machine that cannot drive can only hold or "
        "attack a target it can see. One that cannot shoot can still stand on the hill, or leave.",
        f"- A crew that stands still and is hit {crew['bear']} times with nobody to shoot at falls back out of sight by "
        "itself. It is told to you, so send it somewhere better.",
        "- Waiting at the start wins nothing unless the enemy comes. If you see nobody, go for the hill.",
        "", "THE BATTLEFIELD", *_field(arena), "Places:", *_places(arena),
        "", "YOUR ANSWER",
        "- plan: one or two short sentences, 30 words at most: what you want to do this round and why.",
        "- orders: the orders that carry it out. Name machines, enemies and places exactly as they are given to you."]
    return "\n".join(lines)


def _order(order: dict, arena: Arena) -> str:
    text = order["action"]
    if "target" in order:
        text += f" {order['target']}"
    elif "to" in order:
        text += f" to {order['place']}" if "place" in order else f" to ({order['to'][0]:.0f}, {order['to'][1]:.0f})"
    if order.get("fire", "free") != "free":
        text += ", never firing" if order["fire"] == "hold" else ", firing only when shot at"
    if order.get("speed") == "careful":
        text += ", careful"
    return text


def _state(m: Machine, spec: Spec, t: float) -> str:
    """What is wrong with a machine, and what that means."""
    words = []
    if m.fire > 0:
        words.append("ON FIRE")
    if not spec.fixed and not can_move(m):
        words.append("CANNOT DRIVE")
    if not can_shoot(m):
        words.append("CANNOT SHOOT")
    out = [_part(part) for part in sorted(m.parts) if m.parts[part] == "out"]
    hurt = [_part(part) for part in sorted(m.parts) if m.parts[part] == "damaged"]
    lost = [seat for seat in CREW if m.crew.get(seat) == "lost"]
    wounded = [seat for seat in CREW if m.crew.get(seat) == "hurt"]
    for names, what in ((out, "broken"), (hurt, "damaged"), (lost, "lost"), (wounded, "wounded")):
        if names:
            words.append(f"{', '.join(names)} {what}")
    text = "; ".join(words) or "in good order"
    if t - m.hit_at < 60 and m.hit_from is not None:
        text += f"; last hit {t - m.hit_at:.0f} s ago from the {_compass(m.hit_from[0], m.hit_from[1])}"
    return text


def _own(view: View, m: Machine, foes: dict) -> str:
    spec = view.specs[m.spec[2:]]
    front = spec.armour["turret" if spec.fixed else "hull"]["front"]
    rounds = int(m.loaded is not None)
    for count in m.ammo.values():
        rounds += count
    speed = length2(m.vel[0], m.vel[1])
    parts = [
        f"{m.id} \"{spec.name}\", {_machine_word(spec.hull_id)}, gun goes through {spec.gun['pen']} mm, front "
        f"{front} mm",
        f"at {_where(view.arena, m.pos[0], m.pos[1])}" + (" (in a wood)" if view.arena.in_wood(*m.pos[:2]) else "")]
    if not spec.fixed:
        parts.append(f"driving {_compass(m.vel[0], m.vel[1])} at {_kmh(speed)} km/h" if speed > 0.5 else "standing")
    parts.append(_state(m, spec, view.t))
    if rounds < 15:
        parts.append(f"{_many(rounds, 'round')} left")
    if foes:
        near = min(foes, key=lambda u: (_far(m.pos, foes[u]["pos"]), u))
        dx, dy = foes[near]["pos"][0] - m.pos[0], foes[near]["pos"][1] - m.pos[1]
        parts.append(f"nearest known enemy {near}, {_far(m.pos, foes[near]['pos']):.0f} m {_compass(dx, dy)}")
    order = _order(m.order, view.arena)
    if m.mind.get("nav", {}).get("stuck"):
        order += " (STUCK, needs another)"
    elif m.order["action"] == "scout" and m.mind.get("scout", {}).get("mode") == "hide":
        order += " (hiding, looks again by itself)"
    elif "away" in m.mind:
        order += " (fell back out of fire)"
    elif _short(view, m):
        order += " (stopped before it got there; needs a different order to go on)"
    return f"- {'; '.join(parts)}. Order: {order}."


def _short(view: View, m: Machine) -> bool:
    """Whether a machine that has done with driving is far from where it was sent."""
    if m.order["action"] not in ("attack", "move") or "to" not in m.order or not m.mind.get("nav", {}).get("done"):
        return False
    hill = view.arena.hill
    return _far(m.pos, m.order["to"]) > (hill["r"] if m.order.get("place") == hill["name"] else 60)


def _far(a: list, b: list) -> float:
    return length2(a[0] - b[0], a[1] - b[1])


def _enemy(view: View, uid: str, entry: dict) -> str:
    where = _where(view.arena, entry["pos"][0], entry["pos"][1])
    text = f"- {uid}, {_machine_word(entry['hull'])}, "
    if not entry["seen"]:
        return f"{text}out of sight, last seen {view.t - entry['t']:.0f} s ago at {where}."
    text += f"in sight at {where}"
    speed = length2(entry["vel"][0], entry["vel"][1])
    text += f", driving {_compass(entry['vel'][0], entry['vel'][1])} at {_kmh(speed)} km/h" if speed > 0.5 \
        else ", standing"
    return f"{text}; seen by {', '.join(entry['by'])}." if entry["by"] else f"{text}."


def _tally(results: list[str]) -> str:
    counts: dict[str, int] = {}
    for result in results:
        counts[result] = counts.get(result, 0) + 1
    return ", ".join(f"{n} {RESULTS.get(r, r)}" for r, n in counts.items())


def _news(events: list[dict], side: str) -> list[str]:
    """What happened, most important first."""
    shots: dict[str, int] = {}
    given: dict[tuple, list] = {}
    taken: dict[str, list] = {}
    broken: dict[str, dict] = {}
    often: dict[tuple, list] = {}
    ends, moves, sights, arrivals = [], [], [], []
    for e in events:
        kind, uid, at = e["type"], e.get("unit"), _clock(e["t"])
        own = isinstance(uid, str) and uid.startswith(side)
        if kind == "status":
            by = f" by {e['by']}" if e.get("by") else ""
            whose = "your" if own else "enemy"
            if e["status"] == "destroyed":          # perhaps long out of the fight
                ends.append(f"{at} {whose} {uid} was destroyed{by}{': ' + e['reason'] if own else ''}")
            else:
                ends.append(f"{at} {whose} {uid} was put out of the fight{by}{': ' + e['reason'] if own else ''}")
        elif kind == "shot":
            shots[uid] = shots.get(uid, 0) + 1
        elif kind == "hit" and own:
            taken.setdefault(uid, []).append(e)
        elif kind == "hit":
            given.setdefault((e["by"], uid), []).append(e)
        elif kind == "part":
            word = {"damaged": "damaged", "hurt": "wounded", "out": "broken", "lost": "lost"}.get(e["state"])
            if word:
                broken.setdefault(uid, {})[e["part"]] = f"{_part(e['part'])} {word}"
        elif kind == "fire":
            moves.append(f"{at} {uid} caught fire" if e["state"] == "started" else f"{at} {uid} put its fire out")
        elif kind == "falls_back":
            often.setdefault((uid, "was under fire it could not answer and fell back by itself"), []).append(at)
        elif kind == "backs_off":
            often.setdefault((uid, "was noticed while scouting and backed out of sight"), []).append(at)
        elif kind == "stuck":
            often.setdefault((uid, "got stuck and waits for another order"), []).append(at)
        elif kind == "ram":
            often.setdefault((" and ".join(u or "an unseen enemy" for u in e["units"]), "collided"), []).append(at)
        elif kind == "hill":
            who = "nobody was" if e["side"] is None else "you were" if e["side"] == side else "THE ENEMY was"
            ends.append(f"{at} {who} alone on the hill")
        elif kind == "spotted":
            sights.append(uid)
        elif kind == "arrived":
            arrivals.append(uid)
    hits = []
    for uid, struck in taken.items():
        by = sorted({e["by"] + (" (your own)" if e["by"].startswith(side) else "") for e in struck if e["by"]})
        unseen = any(e["by"] is None for e in struck)
        who = ", ".join(by + (["an unseen enemy"] if unseen else []))
        harm = f"; {', '.join(broken[uid].values())}" if uid in broken else ""
        hits.append(f"{uid} was hit {_times(len(struck))}{' by ' + who if who else ''}: "
                    f"{_tally([e['result'] for e in struck])}{harm}")
    for uid, harm in broken.items():
        if uid not in taken:
            hits.append(f"{uid}: {', '.join(harm.values())}")
    good = []
    for (by, uid), struck in given.items():
        good.append(f"{by} hit {uid} {_times(len(struck))}: {_tally([e['result'] for e in struck])}")
    hitters = {by for by, _ in given} | {e["by"] for struck in taken.values() for e in struck}
    moves += [f"{times[0]} {who} {what}{f', {len(times)} times in all' if len(times) > 1 else ''}"
              for (who, what), times in often.items()]
    good += [f"{uid} fired {_many(n, 'shot')} and hit nothing" for uid, n in shots.items() if uid not in hitters]
    done = [f"{', '.join(dict.fromkeys(arrivals))} got where it was sent"] if arrivals else []
    seen = [f"in sight for some of the time: {', '.join(sorted(set(sights)))}"] if sights else []
    lines = ends + hits + good + moves + done + seen
    if len(lines) > NEWS_MAX:
        lines = lines[:NEWS_MAX - 1] + [f"and {len(lines) - NEWS_MAX + 1} smaller things"]
    return [f"- {line}" for line in lines]


def orders_text(view: View) -> str:
    end, hill, side = view.catalog["end"], view.hill, view.side
    whole = end["rounds"] * end["round_s"]
    fit = [m for m in view.machines if m.status == FIGHTING]
    gone = [m for m in view.machines if m.status != FIGHTING]
    foes = {uid: e for uid, e in view.known.items() if e["status"] == FIGHTING}
    beaten = [uid for uid, e in view.known.items() if e["status"] != FIGHTING]
    ahead = "east" if side == "a" else "west"
    lines = [
        f"You are side {side}. Your side of the field is the {'west' if side == 'a' else 'east'}, the enemy's is "
        f"the {ahead}.",
        f"Round {view.round + 1} of {end['rounds']}: {_clock(view.t)} played, {_clock(max(0.0, whole - view.t))} left. "
        f"Your orders are for the next {end['round_s']} seconds."]
    if hill["side"] is None:
        lines.append("The hill is held by nobody alone.")
    else:
        left = max(0.0, end["hill_s"] - hill["clock"])
        lines.append(f"YOU hold the hill alone, for {hill['clock']:.0f} s; {left:.0f} s more win the battle. Keep one of "
                     f"your {_movers(view.catalog)} on it."
                     if hill["side"] == side else
                     f"THE ENEMY holds the hill alone, for {hill['clock']:.0f} s. In {left:.0f} s you lose, unless one of "
                     f"your {_movers(view.catalog)} gets on to it or its machines there are put out.")
    last = view.last
    if last is not None:
        news = _news(last["events"], side)
        lines += ["", "LAST ROUND", *(news or ["- Nothing to report."])]
        if last["missed"]:
            lines.append(f"- You gave no usable answer ({last['missed']}), so the old orders stood.")
        elif last["plan"]:
            lines.append(f"- Your plan was: {last['plan']}")
        lines += [f"- {'IGNORED, the order itself stands' if r['path'].endswith('.face') else 'NOT DONE'}, "
                  f"{r['path'] or 'answer'}: {r['reason']}" for r in last["rejections"][:8]]
    lines += ["", "YOUR MACHINES", *[_own(view, m, foes) for m in fit]]
    if gone:
        lines.append(f"Out of the fight: {', '.join(m.id for m in gone)}.")
    lines += ["", "ENEMIES YOU KNOW OF", *([_enemy(view, uid, e) for uid, e in foes.items()]
                                           or ["- None yet. There are some."] if not beaten or foes else
                                           ["- None that still fights, but there may be others."])]
    if beaten:
        lines.append(f"Out of the fight: {', '.join(beaten)}.")
    lines += ["", f"Give your orders for: {', '.join(m.id for m in fit)}."]
    return "\n".join(lines)
