"""What an AI commander is told (docs/battle-contracts.md section 11.2).

Two rules texts that never change during a battle and are the same for both
sides, so that a model server can reuse what it has read, and two texts that say
how things stand. ``orders_text`` is made from a ``View`` alone, and the build's
from what both sides may know: the parts, the battlefield and the side's own
attempt. Every number comes from the catalog, but for how forces and scouts did in
test battles, which docs/battle-cars-plan.md section 6 and docs/battle-infantry-plan.md
sections 10, 11 and 13 record, and planes and boats docs/battle-fields-plan.md sections 7 and 8. Without cars among the
parts, cars are not mentioned, without squads infantry is not, without planes neither they nor the guns against them, and
without boats only that the sea is there.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import works
from .damage import can_move, can_shoot, effective
from .maths import PI, atan2, cos, length2, sin_cos
from .model import CREW, FIGHTING, Arena, Boat, Force, Machine, Plane, PlaneSpec, Spec, Squad, SquadSpec, View
from .parts import (HEAVY, boat_turrets, fitting_engines, fitting_guns, fitting_tracks, fitting_turrets, hulls_of, make_boat,
                    make_spec, make_squad, on_wheels, thickest, without_sea)
from .water import lee

NEWS_MAX = 24               # lines about the last round
UNSPENT = 150               # points left over that are worth asking again for
IDLE_M = 150.0         # a squad that holds farther than this from the hill's edge is told that it does nothing there
COVER_M = 80.0              # cover this near a standing tank decides whether rockets get a shot at it, as measured
WORKS_M, WORKS_HILL_M, WORKS_MOST = 200.0, 400.0, 4       # free field works this near a squad are named, those on the hill from further, so many at most
WORKS_APART_M = 30.0        # of two that are nearer to each other only one is named: squads keep apart, and one of the two would not get in
CLOSE_M = 5.0               # so much more than its pilot asks for an enemy has to be from one's own units to be named as one that a plane can strike
CLOSE_BOAT_M = 330.0                # an enemy boat this near is one for the torpedoes
SHORE_M, SHORE_S = 410.0, 30.0      # an enemy this near to the field's edge at sea, and seen so lately, is named as one that boats can fire at
COMPASS = ("east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east")
KINDS = {"hill": "the hill", "wood": "a wood", "house": "a house", "ridge": "high ground",
         "hollow": "low ground"}
PARTS = {"track_l": "left track", "track_r": "right track", "ring": "turret ring", "fuel": "fuel tank",
         "ammo": "ammunition", "barrel": "gun barrel", "breech": "gun breech",
         "tank": "fuel tank", "wing_l": "left wing", "wing_r": "right wing", "control": "controls"}      # these four of planes
LEAVES = {"empty": "went home for more ammunition", "time": "went home to refuel", "order": "went home on your order",
          "damaged": "is damaged and goes home for good"}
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
    if "_" in hull_id:                                  # an armoured car, a tank destroyer
        return hull_id.replace("_", " ")
    return "fixed gun" if hull_id == "mount" else f"{hull_id} tank"


def _part(name: str) -> str:
    if name.startswith("wheel_"):                       # wheel_l2: the second on the left, from the front
        return f"{'left' if name[6] == 'l' else 'right'} wheel {name[7:]}"
    if name.startswith("aft_"):                         # of a boat's second gun
        return f"{PARTS.get(name[4:], name[4:])} astern"
    return PARTS.get(name, name)


def _cars(catalog: dict) -> bool:
    return any(on_wheels(hull) for hull in catalog["hulls"].values())


def _infantry(catalog: dict) -> dict:
    """The kinds of squad on offer, by weapon; none in a catalog without infantry."""
    return catalog["squads"]["weapons"] if "squads" in catalog else {}


def _heavy(catalog: dict, kind: dict) -> dict | None:
    """The table of what a kind of squad carries against machines, None for rifles alone."""
    return next((catalog["small_arms"][gun] for gun in kind["men"] if gun in HEAVY), None)


def _squad_word(catalog: dict, weapon: str | None) -> str:
    """``rocket squad``: the catalog's name for it, without what is in brackets."""
    kind = _infantry(catalog).get(weapon)
    if kind is None:
        return _machine_word("squad")
    name = kind["name"].partition(" (")[0]
    return name if name[1:2].isupper() else name[:1].lower() + name[1:]


def bites(catalog: dict, squad: Squad, spec: SquadSpec) -> bool:
    """Whether a squad can still hurt a closed machine: a man who is up has a heavy weapon, or his
    assistant could take it, and there is something to fire."""
    return squad.rockets > 0 and _heavy(catalog, spec.kind) is not None \
        and any(man.gun in HEAVY and (man.state != "down" or any(
            mate is not man and mate.team == man.team and mate.team and mate.state != "down" for mate in squad.men))
            for man in squad.men)


def is_soft(hull: str) -> bool:
    """Whether rifles hurt an enemy of this hull: men, and the crews of fixed guns."""
    return hull in ("squad", "mount", "flak_gun", "flak_truck")


def _planes(catalog: dict) -> dict:
    """The kinds of plane on offer, by hull; none in a battle without them."""
    return catalog["air"]["planes"] if "air" in catalog else {}


def _boats(catalog: dict) -> dict:
    """The kinds of boat on offer, by hull; none on land."""
    return {hid: hull for hid, hull in catalog["hulls"].items() if "boat" in hull}


def is_afloat(catalog: dict, hull: str) -> bool:
    return "boat" in catalog["hulls"].get(hull, {})


def _together(foot: bool, sea: bool, air: bool) -> str:
    """What a force is made of besides machines: ``, squads and planes together``."""
    names = [name for name, there in (("squads", foot), ("boats", sea), ("planes", air)) if there]
    return f"{', ' if len(names) > 1 else ''}{', '.join(names[:-1])} and {names[-1]} together" if names else ""


def is_flak(catalog: dict, hull: str) -> bool:
    """Whether a machine of this hull is an anti-aircraft gun."""
    own = catalog["hulls"].get(hull, {}).get("turrets", [])
    return bool(own) and all(catalog["turrets"][tid].get("sky") for tid in own)


def flies_on(plane: Plane) -> bool:
    """Whether a plane may still do something: a damaged one goes home for good."""
    return plane.status == FIGHTING and (plane.on or plane.back is not None) and all(state == "ok" for state in plane.parts.values())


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
    end, foot, air = catalog["end"], bool(_infantry(catalog)), bool(_planes(catalog))
    stranded = f", or no machine of either side has been able to drive for {end['stranded_s']} seconds in a battle with squads," \
        if foot and "stranded_s" in end else ","
    return [
        "You win when one of these happens:",
        f"- every enemy machine{' and squad' if foot else ''} is out of the fight (destroyed, or its crew has given it up)"
        f"{'; planes do not count' if air else ''};",
        f"- your {_movers(catalog)} have been on {arena.hill['name']}, the hill in the middle, for {end['hill_s']} seconds "
        "without a break and without an enemy one on it. Fixed guns do not count"
        + (", nor do squads, but a squad on the hill stops the enemy's clock while it is not pinned down;" if foot else ";"),
        f"- time runs out ({_clock(end['rounds'] * end['round_s'])}), or nothing on the field can {'drive or walk' if foot else 'drive'} any more "
        f"and nobody has fired for {end['quiet_s']} seconds{stranded} and your machines{(', squads and planes' if air else ' and squads') if foot else ' and planes' if air else ''} still fighting cost over "
        f"{end['draw_share'] * catalog['budget']:.0f} points more than the enemy's. Less is a draw."]


def _field(arena: Arena) -> list[str]:
    a, b = arena.zones["a"], arena.zones["b"]
    sea = [f"The sea lies along the whole {arena.sea['side']} side, about 200 m wide; your machines and men cannot cross it. "
           "Boats on it, if there are any, hold no hill, and need not be out of the fight for you to win; but an enemy may land men from the sea, "
           "and those count from the start."] if arena.sea else []
    return [
        f"The battlefield is {arena.name}, {arena.size:.0f} m by {arena.size:.0f} m. x runs from west (0) to east, "
        "y from south (0) to north.",
        f"Side a starts in the west (x {a[0]:.0f} to {a[1]:.0f}), side b in the east (x {b[0]:.0f} to {b[1]:.0f}).",
        f"{arena.hill['name']} is a circle of {arena.hill['r']:.0f} m around "
        f"({arena.hill['x']:.0f}, {arena.hill['y']:.0f}).", *sea]


def _work(work: dict) -> str:
    """``Orn Hill bunker 2 at (578, 541), faces east``."""
    s, c = sin_cos(work["heading"])
    return f"{work['name']} at ({work['x']:.0f}, {work['y']:.0f}), faces {_compass(c, s)}"


def _on_hill(arena: Arena, work: dict) -> bool:
    return length2(work["x"] - arena.hill["x"], work["y"] - arena.hill["y"]) <= arena.hill["r"]


def _field_works(catalog: dict, arena: Arena, ordering: bool) -> list[str]:
    """What the works on the field are for, and those on the hill. Nothing on a field without any."""
    if not arena.works:
        return []
    kinds, hill, foot = {work["kind"] for work in arena.works}, [w for w in works.shelters(arena) if _on_hill(arena, w)], bool(_infantry(catalog))
    lines = ["", "FIELD WORKS lie there from the start, for either side to use."]
    if foot and "trench" in kinds:
        lines.append("- trench: the best cover for a squad, from every side but along its length. Rifles hardly get men out of it, a tank's "
                     "high explosive does.")
    if foot and "bunker" in kinds:
        lines.append(f"- bunker: as safe, but a squad in it sees and fires only {catalog['works']['bunker']['arc']:g} degrees to each side of the way it "
                     "faces, and the door behind is its weak side. Big high-explosive shells break it.")
    if "wall" in kinds:
        lines.append(f"- sandbags: {'less cover' if foot else 'cover for the crew of a fixed gun'}, from the front or from behind. Tracks and high explosive flatten them.")
    if kinds & {"wire", "hedgehogs", "teeth"}:
        lines.append("- wire slows men down, and tracks flatten it; hedgehogs and teeth stop vehicles, not men. Your crews find their way round.")
    if foot and ordering:
        such = f", such as {hill[0]['name']}" if hill else ""
        lines.append(f"One squad fits in each, a second one stays outside. To take one up, move a squad \"to\" its name{such}: it goes in, fires from there "
                     "and stays while it has cover there. On foot that can take several rounds: order it once, then leave that squad out of your orders until it is in. It stays out of one that gives no cover from the nearest enemy, so choose from those called free that round. To get an enemy squad out, name it as the \"target\" of a tank; "
                     "several squads can do it too if it is in a bunker or behind sandbags, for they go round to the weak side.")
    if foot and hill:
        lines.append(f"On the hill: {'; '.join(_work(w) for w in hill)}. A squad in there is pinned down less easily, so it can go on stopping the enemy's clock.")
    return lines


# -- the build -------------------------------------------------------------------------

EXAMPLES = (
    ("a fast light tank", "light", "e200", "standard", "small", "50", (40, 15, 10), (40, 15, 10)),
    ("a medium tank", "medium", "e300", "standard", "medium", "75l", (80, 35, 25), (90, 40, 30)),
    ("a cheaper medium tank", "medium", "e200", "standard", "medium", "50", (50, 25, 15), (50, 25, 15)),
    ("a heavy tank", "heavy", "e500", "wide", "large", "88", (110, 60, 40), (120, 60, 45)),
    ("an armoured car", "armoured_car", "e200", "tyres", "small", "50", (30, 10, 10), (30, 15, 10)),
    ("a scout car", "scout_car", "e200", "tyres", "open", "20", (15, 10, 10), (15, 10, 10)),
    ("a tank destroyer", "tank_destroyer", "e200", "standard", "open_casemate", "75l", (25, 12, 10), (25, 12, 10)),
    ("an assault gun", "assault_gun", "e300", "standard", "closed_casemate", "105s", (120, 50, 30), (120, 50, 30)),
    ("a fixed gun", "mount", None, None, "shield", "75l", None, (20, 10, 10)),
    ("an anti-aircraft gun", "flak_gun", None, None, "flak_mount", "37aa", None, (10, 10, 10)),
    ("the same on a truck", "flak_truck", "e100", "tyres", "flak_mount", "37aa", (10, 10, 10), (10, 10, 10)),
)


def _cruise(catalog: dict, spec: Spec) -> float:
    """About how fast it goes on level ground, m/s: what the hull allows, or
    where the engine's power is used up by rolling."""
    if spec.tracks is None:                                 # a boat
        return spec.hull["top_speed"]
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
    whole, catalog = catalog, without_sea(catalog)          # boats have sections of their own
    boats = bool(_boats(whole))
    hulls, engines, turrets = catalog["hulls"], catalog["engines"], catalog["turrets"]
    guns, armour, end = catalog["guns"], catalog["armour"], catalog["end"]
    foot, air = bool(_infantry(catalog)), bool(_planes(catalog))
    lines = [
        f"You command one side in a battle between two small forces of fighting machines{' and infantry' if foot else ''}, "
        "with the technology of the 1940s. First each side secretly designs its machines and chooses where they start. Then the battle "
        f"runs, and every {end['round_s']} seconds you give orders. Now you design.",
        "", *_ends(catalog, arena), "",
        "BUDGET",
        f"You have {catalog['budget']} points for the whole force: 1 to {catalog['max_machines']} machines{_together(foot, boats, air)} "
        f"of at most {catalog['max_designs']} designs. Points not spent are lost. Machines past the budget are dropped from the "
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
                        "nearly every gun goes through." if on_wheels(hull) else "")
                     + (_no_turret(turrets[fits_t[0]]) if turrets[fits_t[0]]["ring"] == 0 else ""))
    lines += ["", "TURRETS (a gun that is not in the list does not fit)"]
    for tid, turret in turrets.items():
        men = len([seat for seat in CREW if seat in turret["inside"]])
        crew = "1 man who does everything, so it reloads half as fast" if men == 1 else \
            f"{men} men" + ("" if "loader" in turret["inside"] else " and no loader, so it reloads half as fast")
        lines.append(f"- {tid} (cost {turret['cost']}, {crew}): guns {', '.join(fitting_guns(catalog, turret))}"
                     + (f". Only for the {', '.join(hulls_of(catalog, tid) or ['mount'])}" if turret["ring"] == 0 or hulls_of(catalog, tid) else "")
                     + (". No roof: its crew sees further, but shells that burst beside it hurt them"
                        if turret["open"] and (turret["ring"] > 0 or hulls_of(catalog, tid)) else ""))
    lines += ["", "GUNS (penetration in mm of steel, close by and hitting straight on)"]
    for gid, gun in guns.items():
        lines.append(f"- {gid} (cost {gun['cost']}): goes through {gun['pen']} mm, a shot every {gun['reload']:g} s, "
                     f"{'strong' if gun['he']['blast'] >= 7 else 'weak'} against fixed guns" + ("; the one gun that fires at planes" if "in" in gun else ""))
    lines += ["", "ENGINES", "- " + "; ".join(f"{eid} (cost {e['cost']}): {e['power'] // 1000} kW"
                                              for eid, e in engines.items()),
              *_running(catalog),
              *_squads_offered(catalog), *_planes_offered(catalog), *_boats_offered(whole),
              "", "ARMOUR",
              f"Whole mm from {armour['min']} to {armour['max']} for the front, side and rear of the hull and of the "
              f"turret. Every tonne costs {armour['cost_per_tonne']:g} points and slows the machine. A shell that gets "
              "through usually wrecks something inside; about two such hits put a tank out. Most shots hit the front.",
              "", "EXAMPLES of what things come to", *_examples(catalog), *_example_boat(whole), *_with_squads(catalog), *_with_boats(whole), *_mixing(catalog),
              *_mixing_squads(catalog), *_mixing_casemates(catalog), *_mixing_planes(catalog), *_mixing_boats(whole),
              "", "THE BATTLEFIELD", *_field(arena), "Places:", *_places(arena), *_field_works(catalog, arena, False),
              "", "YOUR ANSWER",
              "- plan: one or two short sentences, 30 words at most: what force you want and how it will win.",
              "- designs: each different design once, with a short name of its own.",
              "- force: which design, how many of it (\"count\"), and where they start. "
              "\"at\" is \"start\" (a line at the front of your zone), a place in your zone, or [x, y] "
              "in your zone. A machine may stand in a wood, where it is hard to see."
              + (f" A squad may start up to {catalog['squads']['ahead']:g} m in front of your zone, best in a wood; \"start\" "
                 "puts it that far forward. Write the squads FIRST in the list: what is over the budget is dropped from the end."
                 if foot else "") + (" Write a plane or an anti-aircraft gun first too; a plane's \"at\" is \"start\"." if air else "")
              + (" Write a boat first too; its \"at\" is \"start\", in the water off your zone." if boats else "")]
    return "\n".join(lines)


def _without_mg(catalog: dict) -> str:
    """The machines that have no machine gun, as people call them."""
    hulls = [hid for hid, hull in catalog["hulls"].items()
             if hull["fixed"] or not any(catalog["turrets"][tid].get("mg", True) for tid in fitting_turrets(catalog, hull))]
    names = ["fixed guns"] + [f"{_machine_word(hid)}s" for hid in hulls if not catalog["hulls"][hid]["fixed"]]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _no_turret(walls: dict) -> str:
    return f" Its gun has no turret: it points at most {_degrees(walls['arc'])} degrees to each side, and for the rest the whole " \
        "machine has to stand and turn." + ("" if walls.get("mg", True) else " It has no machine gun.")


def _squads_offered(catalog: dict) -> list[str]:
    """The kinds of squad and what each is for, all from the catalog."""
    kinds, arms = _infantry(catalog), catalog.get("small_arms")
    if not kinds:
        return []
    lines = ["", "INFANTRY (a design with \"hull\": \"squad\" and a \"weapon\", and no other parts)"]
    for wid, kind in kinds.items():
        heavy = _heavy(catalog, kind)
        if heavy is None:
            use = f"against the crews of fixed guns and against squads, best within {arms['rifle']['good']:g} m. It does nothing " \
                  "to a tank with a closed turret"
        else:
            what = "the side or rear of any tank, not a good front" if heavy["pen"] >= 80 else \
                f"{'cars, and ' if _cars(catalog) else ''}thin sides and rears of tanks"
            through = f"each goes through {heavy['pen']:g} mm" if "flash" in heavy else \
                f"each goes through up to {heavy['pen']:g} mm close by and less from far away"
            use = f"against machines within {heavy['reach']:g} m. {heavy['carries']:g} shots, {through}: {what}"
        lines.append(f"- {wid} (cost {kind['cost']}): {kind['name']}, {use}.")
    lines.append(f"A squad counts as one of your {catalog['max_machines']}. It walks at about "
                 f"{_kmh(catalog['squads']['move']['jog'])} km/h and is hard to see, above all in a wood. In the open the machine gun "
                 f"that every tank{' and car' if _cars(catalog) else ''} has kills it fast; {_without_mg(catalog)} have none.")
    return lines


def _planes_offered(catalog: dict) -> list[str]:
    """The kinds of plane and the guns against them, all from the catalog."""
    kinds = _planes(catalog)
    if not kinds:
        return []
    air, flak = catalog["air"], [hid for hid in catalog["hulls"] if is_flak(catalog, hid)]
    lines = ["", "PLANES (a design with only a \"name\" and a plane's \"hull\", and for one that has a choice \"stores\")"]
    for hid, kind in kinds.items():
        if kind["gun"] is None:
            use = ("no weapon. It sees far, and shows your side what is there, but puts nobody out of the fight: take one only for points that buy "
                   "nothing else, never in the place of a squad or a tank")
        else:
            use = f"{air['arms'][kind['gun']]['name']} against fixed guns and thin sides"
            if kind["stores"]:
                loads = " or ".join(f"\"{name}\" ({load[1]} x {air['arms'][load[0]]['name']})" for name, load in kind["stores"].items())
                use = f"{loads}, half of them in one dive, against tanks; and {use}"
            else:
                use += "; the one plane that goes for enemy planes"
        lines.append(f"- {hid} (cost {kind['cost']}): {use}.")
    visits = air["visits"]
    lines.append(f"A plane counts as one of your {catalog['max_machines']}. It comes in over your own edge, stays {visits['stays_s']:g} seconds at most, "
                 f"goes home to load and is back some {visits['turns_s']:g} seconds later. A damaged one goes home for good. No plane does much to squads. "
                 "Planes hold no hill, and a side that has only planes left has lost.")
    if flak:
        lines.append(f"{' and '.join(flak)} are ANTI-AIRCRAFT GUNS: they fire by themselves at planes within {air['flak']['reach']:g} m, and are "
                     "weak against anything else.")
    return lines


def _mixing_planes(catalog: dict) -> list[str]:
    """What planes and anti-aircraft guns are good for, as measured (docs/battle-fields-plan.md, section 7)."""
    if not _planes(catalog):
        return []
    return ["In test battles a side that brought 1 attack plane with bombs in the place of a light tank won 2 battles in 10 more than without it when the "
            "enemy had no anti-aircraft gun: a plane put out about its own cost in enemies. When he had one, a plane did next to nothing, for of ten that met such a gun "
            "eight were lost or went home for good. An anti-aircraft gun in the place of a squad with rockets made a force hardly weaker when no plane came."]


GUNBOAT = {"name": "x", "hull": "armoured_gunboat", "turret": "medium", "gun": "75s", "aft": {"turret": "medium", "gun": "75s"},
           "armour": {"hull": {"front": 30, "side": 30, "rear": 15}, "turret": {"front": 50, "side": 35, "rear": 20}}}       # that of ``admirals``, as measured
TORPEDO = {"name": "x", "hull": "torpedo_boat"}


def _boats_offered(catalog: dict) -> list[str]:
    """The kinds of boat and what each is for, all from the catalog."""
    kinds = _boats(catalog)
    if not kinds:
        return []
    lines, rule = ["", "BOATS (a design with a \"name\" and the \"hull\", and for a gunboat its guns and armour; no engine and no tracks)"], catalog["sea"]["helm"]
    for hid, hull in kinds.items():
        first, second = boat_turrets(catalog, hull, bool(_planes(catalog)))
        if first:
            lines.append(f"- {hid} (cost {hull['cost']}, with the turrets, guns and armour on top): \"turret\" is {', '.join(first)}, with a \"gun\" that fits it. Give it a second gun "
                         f"astern too, \"aft\": {{\"turret\", \"gun\"}}, the turret one of {', '.join(second)}: with one gun it is worth much less than it costs. No hull plate over "
                         f"{thickest(catalog, hull)} mm: most guns go through. Its armour costs {hull['boat']['cost_per_tonne']:g} points a tonne and does not slow it. At most {hull['max_mass'] / 1000:g} t in all. {_kmh(hull['top_speed'])} km/h. It fires from the water at the hill, the shore and other "
                         f"boats, from {rule['near']:g} to {rule['far']:g} m.")
        else:
            boat, _ = make_boat(catalog, {"name": "x", "hull": hid})
            lines.append(f"- {hid} (cost {boat.cost} as it is, nothing to choose): {hull['boat']['torpedoes']} torpedoes, which hit nothing but boats, and a light "
                         f"anti-aircraft gun. {_kmh(hull['top_speed'])} km/h, and hardly any armour.")
    lines.append(f"A boat counts as one of your {catalog['max_machines']}. It stays on the water. Boats hold no hill, and a side that has only boats left has lost. "
                 "When time runs out, a boat that still fights counts with its cost, as a machine does.")
    return lines


def _example_boat(catalog: dict) -> list[str]:
    boat = make_boat(catalog, GUNBOAT)[0] if GUNBOAT["hull"] in _boats(catalog) else None
    if boat is None:
        return []
    body, top = ("/".join(str(GUNBOAT["armour"][box][face]) for face in ("front", "side", "rear")) for box in ("hull", "turret"))
    return [f"- a gunboat: {GUNBOAT['hull']} + {GUNBOAT['turret']} + {GUNBOAT['gun']}, aft {GUNBOAT['aft']['turret']} + {GUNBOAT['aft']['gun']}, "
            f"armour hull {body}, turret {top}: {_worth(catalog, boat)}"]


def _with_boats(catalog: dict) -> list[str]:
    """Example forces with a boat, like those of the scripted commanders of a coast."""
    kinds, lines = _boats(catalog), []
    tank, foot = _example_tank(catalog), {"rifles", "rockets"} <= set(_infantry(catalog))
    if tank is None or not foot:
        return []
    rifles, rockets = (make_squad(catalog, {"name": "x", "hull": "squad", "weapon": wid})[0].cost for wid in ("rifles", "rockets"))
    for design, tanks, others, cost in ((GUNBOAT, 2, "2 squads with rifles, 2 with rockets and 1 gunboat like the one above", 2 * rifles + 2 * rockets),
                                        (TORPEDO, 3, "2 squads with rifles and 1 torpedo_boat", 2 * rifles)):
        boat = make_boat(catalog, design)[0] if design["hull"] in kinds else None
        if boat is not None and tanks * tank.cost + cost + boat.cost <= catalog["budget"]:
            lines.append(f"- a force with a {'gunboat' if design is GUNBOAT else 'torpedo boat'}: {tanks} of the{EXAMPLES[1][0][1:]} above, {others}: "
                         f"{tanks * tank.cost + cost + boat.cost} points in all")
    return lines


def _mixing_boats(catalog: dict) -> list[str]:
    """What each boat is worth, as measured (docs/battle-fields-plan.md, section 12.2)."""
    if not {"armoured_gunboat", "torpedo_boat"} <= set(_boats(catalog)):
        return []
    return ["In test battles by the sea a gunboat with two guns, like the one above, and a torpedo_boat each put out enemies worth three quarters of their own cost, a gunboat with "
            "one gun only half of it. A side with a gunboat with two guns did as well as one without a boat, a side with a one-gun gunboat worse. Of ten boats of any kind 7 to 9 were lost, "
            "most of them soon after the first shell went through, and those that were called back in time fared no better: a boat is there to fire, not to be saved."]


def _example_tank(catalog: dict) -> Spec | None:
    """The medium tank of the examples."""
    _, hull, engine, tracks, turret, gun, body, top = EXAMPLES[1]
    faces = ("front", "side", "rear")
    return make_spec(catalog, {"name": "x", "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
                               "armour": {"hull": dict(zip(faces, body)), "turret": dict(zip(faces, top))}})[0]


def _with_squads(catalog: dict) -> list[str]:
    """Example forces with infantry, in the numbers of the scripted ``combined``, and where there are planes one like that of
    ``hunter`` with its plane, and one with an anti-aircraft gun."""
    if not {"rifles", "rockets"} <= set(_infantry(catalog)):
        return []
    tank, what = _example_tank(catalog), EXAMPLES[1][0]
    if tank is None:
        return []
    rifles, rockets = (make_squad(catalog, {"name": "x", "hull": "squad", "weapon": wid})[0].cost for wid in ("rifles", "rockets"))
    three, lines = f"3 of the{what[1:]} above", []
    forces = [("infantry", "2 squads with rifles and 2 with rockets", 2 * rifles + 2 * rockets)]
    if "attack_plane" in _planes(catalog):
        forces.append(("a plane", "2 squads with rifles and 1 attack_plane", 2 * rifles + _planes(catalog)["attack_plane"]["cost"]))
    flak, _ = make_spec(catalog, {"name": "x", "hull": "flak_gun", "turret": "flak_mount", "gun": "37aa", "armour": {"turret": {"front": 10}}})
    if _planes(catalog) and flak is not None:
        forces.append(("an anti-aircraft gun", "2 squads with rifles, 1 with rockets and 1 flak_gun", 2 * rifles + rockets + flak.cost))
    for name, others, cost in forces:
        if 3 * tank.cost + cost <= catalog["budget"]:
            lines.append(f"- a force with {name}: {three}, {others}: {3 * tank.cost + cost} points in all")
    return lines


def _mixing_squads(catalog: dict) -> list[str]:
    """What squads are good for, as measured (docs/battle-infantry-plan.md, sections 10 and 13)."""
    if not {"rifles", "rockets"} <= set(_infantry(catalog)):
        return []
    lines = ["In test battles 3 medium tanks with 2 rifle and 2 rocket squads won 5 in 6 against "
            f"{'tanks and cars' if _cars(catalog) else 'tanks'}, and 4 such tanks "
            "without squads 7 in 10. Against fixed guns 4 rifle squads cut the tanks lost to guns to a third. Squads without tanks "
             "won 1 in 10: bring at least 2 tanks, better 3."]
    if "at_rifles" in _infantry(catalog):
        lines.append("With squads with AT rifles in the place of the two with rockets the same force won only half of its battles against tanks"
                     + (", and 6 in 10 against a side with cars, where rockets won 8" if _cars(catalog) else "")
                     + ". So take rifles and rockets first: rifles are what stops fixed guns, rockets what stops tanks.")
    return lines


def _mixing(catalog: dict) -> list[str]:
    """What cars are good for, as measured (docs/battle-cars-plan.md, section 6)."""
    if not _cars(catalog):
        return []
    return ["In test battles 3 medium tanks with 2 cars did as well as 4 medium tanks against light and heavy tanks, but "
            "won only 3 in 8 against those 4. Cars alone won a third. A car is there to find the enemy and to come at his "
            "side; it loses a duel with a tank."]


def _mixing_casemates(catalog: dict) -> list[str]:
    """What guns without a turret are good for, as measured (docs/battle-spg-plan.md, sections 6 and 8). Only the
    assault gun's battles against forces with tanks were without infantry."""
    lines, foot = [], "rifles" in _infantry(catalog)
    if foot and "tank_destroyer" in catalog["hulls"]:
        lines.append("In test battles 2 tank destroyers like the one above, beside 2 medium tanks and infantry, lay in wait and moved to "
                     "another place after firing. They put out at least as much of the enemy for their points as 3 fixed guns in their "
                     "place, and that side won 4 in 10 with either. They are thin and open: more than half of them were lost, against 1 in "
                     "5 of the guns.")
    if "assault_gun" in catalog["hulls"]:
        duel = "2 of them and 2 medium tanks won 1 in 3; 4 medium tanks and no assault gun won 7 in 10."
        lines.append("In test battles 3 assault guns like the one above with 4 rifle squads won 8 in 10 against a smaller force of fixed guns "
                     "and squads that stayed where it was and had no tanks. 3 medium tanks in their place won 7 in 10, and assault guns with "
                     "thinner plates (80/30/20) no more than those. Against forces with tanks even the thick ones are weak: without squads on "
                     f"either side, {duel}" if foot else
                     f"Against forces with tanks assault guns like the one above are weak: in test battles {duel}")
    return lines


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
    """What the machines, squads and planes of a force cost."""
    total = 0
    for m in force.machines:
        total += force.specs[m["design"]].cost
    for squad in force.squads:
        total += force.squad_specs[squad["design"]].cost
    for plane in force.planes:
        total += force.plane_specs[plane["design"]].cost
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
        *_forward(catalog, arena, side), *_own_works(catalog, arena, side),
        *_about_planes(catalog), *_about_boats(catalog), f"Budget: {catalog['budget']} points."]
    if missed is not None:
        lines += ["", f"Your last answer could not be used ({missed}). Answer again, shorter."]
    if tried is not None:
        lines += ["", "You have already sent this:", said, "", *_verdict(catalog, tried)]
    return "\n".join(lines)


def _about_planes(catalog: dict) -> list[str]:
    """Said again beside the question, for models were seen to pass over what is new to them among the parts."""
    if not _planes(catalog):
        return []
    guns = [hid for hid in catalog["hulls"] if is_flak(catalog, hid)]
    armed = [hid for hid, kind in _planes(catalog).items() if kind["gun"] is not None]
    return [f"There can be planes in this battle, the enemy's too. Think about a plane with weapons ({', '.join(armed)}) or an anti-aircraft gun "
            f"({', '.join(guns)}); one is enough. Spend all the other points on tanks and squads as you would without it: they win the battle."]


def _fighters(catalog: dict) -> str:
    return "tanks and squads" if _infantry(catalog) else "tanks"


def _about_boats(catalog: dict) -> list[str]:
    kinds = _boats(catalog)
    if not kinds:
        return []
    names = [f"{hid} with two guns" if boat_turrets(catalog, hull, bool(_planes(catalog)))[1] else hid for hid, hull in kinds.items()]
    return [f"There can be boats in this battle, the enemy's too. Think about a boat ({' or '.join(names)}); one is enough. Spend all the other points on "
            f"{_fighters(catalog)} as you would without it: they win the battle."]


def _forward(catalog: dict, arena: Arena, side: str) -> list[str]:
    """Where squads may start, beyond the side's zone."""
    if not _infantry(catalog):
        return []
    (low, high), ahead = arena.zones[side], catalog["squads"]["ahead"]
    low, high = (high, high + ahead) if side == "a" else (low - ahead, low)
    there = [f"{p['name']} ({KINDS.get(p['kind'], p['kind'])})" for p in arena.places if low < p["x"] < high]
    return [f"Squads may also start further forward, x from {low:.0f} to {high:.0f}. Places there: {', '.join(there) or 'none'}."]


def _own_works(catalog: dict, arena: Arena, side: str) -> list[str]:
    """The field works in a side's half that squads can take up, and the pits for its guns."""
    half, lines = arena.size / 2, []
    own = [w for w in works.shelters(arena) if (w["x"] < half) == (side == "a") and not _on_hill(arena, w)]
    if own and _infantry(catalog):
        lines.append(f"Field works in your half: {'; '.join(_work(w) for w in own)}. Nobody starts in one: start a squad near it and send it there "
                     "with your first orders.")
    pits = [w["name"] for w in works.pits(arena, side)]
    if pits:
        lines.append(f"Sandbags for a fixed gun: {', '.join(pits)}. Put a gun \"at\" one and it starts behind them.")
    return lines


def _verdict(catalog: dict, tried: Force) -> list[str]:
    """What is wrong with an attempt, and what there still is to spend."""
    wrong = [r for r in tried.rejections if not _says_standard(r)]
    if any(_says_standard(r) and r["reason"].startswith("Boats and planes alone") for r in tried.rejections):      # the one reason that stands in the notice of the standard force
        alone = " and ".join(word for word, there in (("boats", _boats(catalog)), ("planes", _planes(catalog))) if there)
        wrong.append({"path": "force", "reason": f"{alone or 'planes'} alone cannot win: bring {'tanks' if _boats(catalog) else 'machines'} or squads too"})
    lines = ["What is wrong with it:" if wrong else "It is legal."]
    lines += [f"- {r['path'] or 'build'}: {r['reason']}" for r in wrong[:12]]
    if is_standard(tried):
        return lines + ["Nothing of it could take the field. Send the whole build again, corrected."]
    lines += [f"- design {name} is good: {_worth(catalog, spec)}" for name, spec in tried.specs.items()]
    lines += [f"- design {name} is good: costs {spec.cost}" for name, spec in {**tried.squad_specs, **tried.plane_specs}.items()]
    units = len(tried.machines) + len(tried.squads) + len(tried.planes)
    left, room = catalog["budget"] - spent(tried), catalog["max_machines"] - units
    designs = {**tried.specs, **tried.squad_specs, **tried.plane_specs}
    flown = {plane["design"] for plane in tried.planes} | {m["design"] for m in tried.machines if _floats(tried.specs[m["design"]])}      # one plane is enough, and one boat
    fits = [(min(room, left // spec.cost), name) for name, spec in designs.items() if spec.cost <= left and name not in flown]
    lines.append(f"As it is, {_many(units, 'unit' if tried.squads or tried.planes else 'machine')} would take the field, for {spent(tried)} of "
                 f"{catalog['budget']} points. The other {left} would be lost.")
    cut = force_cut(catalog, tried)
    if cut is not None:
        return lines + cut[1]
    if fits and room > 0:
        lines.append("They would still buy " + ", or ".join(f"{count} more {name}" for count, name in fits) + ".")
    lines.append(("Correct what is wrong and send" if wrong else "Send") + " the whole build again. Keep the designs "
                 "that are good exactly as they are, and raise the counts to use the points.")
    return lines


def _best_fit(specs: dict, wanted: dict[str, int], budget: int, most: int) -> tuple[int, dict[str, int]] | None:
    """The dearest force with no more of any design than was wanted, and at least one of each: its
    cost and its counts. Of two that cost the same, the one with more of the designs named first."""
    keys, best = list(wanted), None

    def rest(i: int) -> int:
        cost = 0
        for key in keys[i:]:
            cost += specs[key].cost
        return cost

    def pick(i: int, cost: int, units: int, counts: dict[str, int]) -> None:
        nonlocal best
        if i == len(keys):
            if best is None or cost > best[0]:
                best = (cost, counts)
            return
        for count in range(min(wanted[keys[i]], most), 0, -1):
            more = cost + count * specs[keys[i]].cost
            if more + rest(i + 1) <= budget and units + count + len(keys) - i - 1 <= most:
                pick(i + 1, more, units + count, {**counts, keys[i]: count})
    pick(0, 0, 0, {})
    return best


def force_cut(catalog: dict, tried: Force) -> tuple[int, list[str]] | None:
    """When a whole design a side asked for is not on the field, because the list was too dear or too
    long: the cost of a force that would fit, 0 if there is none, and what to tell the side. None
    otherwise: a side that got some of a design has it, and its points are spent. Squads that were
    dropped are not enough while others came: a side with rifles and no rockets has infantry."""
    specs = {name.lower(): spec for name, spec in {**tried.specs, **tried.squad_specs, **tried.plane_specs}.items()}
    raw = tried.raw.get("force") if isinstance(tried.raw, dict) else None
    wanted: dict[str, int] = {}
    for entry in raw if isinstance(raw, list) else []:
        name, count = (entry.get("design"), entry.get("count", 1)) if isinstance(entry, dict) else (entry, 1)
        key = name.strip().lower() if isinstance(name, str) else None
        if key in specs:
            good = isinstance(count, (int, float)) and not isinstance(count, bool) and count >= 1
            wanted[key] = wanted.get(key, 0) + (int(min(count, 99)) if good else 1)
    budget, most, whole, number = int(catalog["budget"]), int(catalog["max_machines"]), 0, 0
    for key, count in wanted.items():
        whole, number = whole + count * specs[key].cost, number + count
    if is_standard(tried) or (whole <= budget and number <= most):
        return None
    came = {unit["design"].lower() for unit in [*tried.machines, *tried.squads, *tried.planes]}
    dropped = [key for key in wanted if key not in came]
    foot = [key for key in dropped if isinstance(specs[key], SquadSpec)]
    if not dropped or (tried.squads and len(foot) == len(dropped)):
        return None

    def told(counts: dict[str, int]) -> str:
        return ", ".join(f"{count} x {specs[key].name}" for key, count in counts.items())
    fit = _best_fit(specs, wanted, budget, most)
    if fit is None:                                         # not even one of each: without one that did come
        for out in wanted:
            less = {key: count for key, count in wanted.items() if key != out}
            alone = out in dropped or all(isinstance(specs[key], (SquadSpec, PlaneSpec)) or _floats(specs[key]) for key in less)
            other = None if alone else _best_fit(specs, less, budget, most)
            if other is not None and (fit is None or other[0] > fit[0]):
                fit = other
    if len(foot) == len(dropped):
        lost, first = "So the squads you asked for were dropped.", "the squads"
    else:
        names = [specs[key].name for key in dropped]
        lost, first = f"So none of these would take the field: {', '.join(names)}.", " and ".join(names)
    lines = [f"You asked for {told(wanted)}: {whole} points and {number} {'units' if tried.squad_specs or tried.plane_specs else 'machines'}, but you "
             f"have {budget} points and may bring {most}. {lost}"]
    if fit is not None:
        lines.append(f"This would fit, for {fit[0]} points: {told(fit[1])}.")
    lines.append(f"Send the whole build again with counts that fit, and {first} first in the list.")
    return (fit[0] if fit is not None else 0), lines


def _floats(spec: object) -> bool:
    return isinstance(spec, Spec) and "boat" in spec.hull


def is_standard(force: Force) -> bool:
    """Whether ``check_force`` had to put in the default force."""
    return any(_says_standard(r) for r in force.rejections)


def _says_standard(rejection: dict) -> bool:
    return rejection["path"] == "force" and "plays the standard force" in rejection["reason"]


# -- the orders ------------------------------------------------------------------------

def orders_rules(catalog: dict, arena: Arena) -> str:
    end, sight, crew, cars = catalog["end"], catalog["sight"], catalog["crew"], _cars(catalog)
    foot, air = bool(_infantry(catalog)), bool(_planes(catalog))
    kinds = ("tanks", *(["cars"] if cars else []), *(["infantry squads"] if foot else []))
    lines = [
        "You command one side in a battle between two small forces of "
        f"{', '.join(kinds)} and fixed guns,{' perhaps with planes,' if air else ''} with the technology of the 1940s. Every {end['round_s']} "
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
        *_leading_squads(catalog), *_leading_planes(catalog), *_leading_boats(catalog),
        "",
        "WHAT TO KNOW",
        f"- A tank is seen from about {sight['base']:.0f} m, from further when it moves or fires, and from only "
        f"{sight['in_wood'] * 100:.0f}% of that in a wood."
        + (" A car is seen from less far." if cars else "")
        + (" Hills, woods, houses, bunkers and sandbags block sight, but who stands right behind sandbags looks over them."
           if arena.works else " Hills, woods and houses block sight.") + " You see only what your machines see.",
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
        "", "THE BATTLEFIELD", *_field(arena), "Places:", *_places(arena), *_field_works(catalog, arena, True),
        "", "YOUR ANSWER",
        "- plan: one or two short sentences, 30 words at most: what you want to do this round and why.",
        "- orders: the orders that carry it out. Name machines, enemies and places exactly as they are given to you."]
    return "\n".join(lines)


def _leading_squads(catalog: dict) -> list[str]:
    """How squads take the orders, and what pays, as measured (docs/battle-infantry-plan.md, 10, 11 and 13)."""
    kinds = _infantry(catalog)
    if not kinds:
        return []
    arms, heavy = catalog["small_arms"], {w: t for w, k in kinds.items() if (t := _heavy(catalog, k)) is not None}
    light = [w for w in kinds if w not in heavy]
    lines = ["", f"INFANTRY SQUADS take the same orders, on foot at about {_kmh(catalog['squads']['move']['jog'])} km/h. They find "
             "cover and a place to fire from by themselves."]
    if light:
        lines.append(f"- Squads with {' or '.join(light)}: send them forward from the first round, with the tanks or ahead of them. Attack fixed "
                     "guns and enemy squads, by name and several squads at the same one. A gun's crew under their fire works at half "
                     "speed, so send the tanks at that gun then. They cannot hurt a tank with a closed turret.")
    if "rockets" in heavy:
        lines.append(f"- Squads with rockets: move to a wood or house beside the hill or on the enemy's way, and wait there. They fire by "
                     f"themselves at tanks that come within {heavy['rockets']['reach']:g} m. Attack a standing tank only if it has cover within "
                     f"{COVER_M:.0f} m of it, best while a tank of yours keeps it busy: without cover that cost 14 squads for 1 tank in tests.")
    if "at_rifles" in heavy:
        lines.append(f"- Squads with AT rifles: move to a wood or house with a wide view of the enemy's way, and wait there. They fire by themselves, from "
                     f"up to {heavy['at_rifles']['reach']:g} m, at {'cars, ' if _cars(catalog) else ''}thin sides and rears. They do "
                     "nothing to a thick front.")
    lines.append(f"- A squad in the open within {arms['turret_mg']['good']:g} m of an enemy tank is lost in half a minute. Pinned down it "
                 "cannot move. Keep squads in woods, and send them ahead of the tanks, not alone against tanks.")
    if "rockets" in heavy:
        lines.append("- Enemy squads with rockets sit in woods: go round, or attack them, and your crew fires from out of their reach.")
    return lines


def _leading_planes(catalog: dict) -> list[str]:
    """What planes do with their orders, and how to use and meet them (contracts 14.4 to 14.8)."""
    if not _planes(catalog):
        return []
    air = catalog["air"]
    pilot, visits = air["pilot"], air["visits"]
    return ["", "PLANES, if a side has any, take orders of their own, and no others:",
            "- strike with \"target\": dive at that enemy again and again. Best at one in sight that stands still or is worth much.",
            f"- strike with \"to\": the same at whatever enemy your side sees within {pilot['about']:g} m of the place. If nobody is there it bombs a field "
            "work at that very place.",
            f"- patrol with \"to\": circle there. A fighter goes for enemy planes within {pilot['guard']:g} m first; then it and the attack plane "
            "strike at enemies close to the place. A scout plane can only patrol: it looks, best beyond the hill.",
            "- hold: go home and stay there, where a plane is of no use and does not count at the end. Only to save it from an anti-aircraft gun.",
            f"They come in some {visits['first_s']:g} seconds after the start, go home to load and come back by themselves, and take orders while they are "
            "away. They attack only what your side sees at that moment, but look for themselves too, and nothing close to your own units (bombs: "
            f"{pilot['mercy']['bombs']:g} m).",
            f"An ANTI-AIRCRAFT GUN fires by itself at planes within {air['flak']['reach']:g} m, and of ten planes that met one in test battles eight "
            "were lost or went home for good. Keep yours behind the tanks and out of the enemy tanks' sight, a truck on \"cover\", a fixed one on \"hold\". If the enemy has one, send tanks or rifle squads at it first and "
            "planes elsewhere."]


def _leading_boats(catalog: dict) -> list[str]:
    """What boats do with their orders, and how to use and meet them (contracts 15.7 and 15.8)."""
    if not _boats(catalog):
        return []
    rule = catalog["sea"]["helm"]
    return ["", "BOATS, if a side has any, take the same orders as machines, but stay on the water; a place on land means the water nearest to it:",
            f"- A gunboat: attack with \"to\" the hill, or with \"target\" an enemy boat or an enemy near the shore. It looks for water {rule['near']:g} to {rule['far']:g} m "
            "away with a free line of fire, and fires from there. Leave it on \"attack\" when it is there: on \"hold\" it does not look for a better place. Enemy boats first, then what comes near the hill or the shore.",
            f"- A torpedo boat: move it behind the islet, to the place that is named under YOUR BOATS, and let it wait there. When an enemy boat is near, attack with that boat as \"target\": it runs in to {rule['fires']:g} m, "
            "fires a torpedo, makes off and comes again with the other. It fires torpedoes with no other order than \"attack\", and they hit nothing but boats. After that it can fire its light gun at what is near the shore.",
            "- hold: lie there and fire at what comes in sight. Where a boat starts it is too far from the hill for that, so send it out in round 1. retreat: home, where the crew has time to close holes and pump the water out. A boat does not hide by itself: \"scout\" is a move on which it fires only when shot at, \"cover\" with no \"to\" is a retreat, with \"to\" a move.",
            "- Tanks near the shore and other boats sink most boats. Crews on land fire at an enemy boat only when nothing near them matters more, so name one that does you harm "
            "as the \"target\" of a tank or a fixed gun near the shore.",
            f"- Boats take no hill: lead your {_fighters(catalog)} as you would without them."]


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


def _gun_word(gun: dict, turret: dict) -> str:
    return "a light anti-aircraft gun" if turret.get("sky") else f"a gun that goes through {gun['pen']} mm"


def _own_boat(view: View, m: Machine, boat: Boat, foes: dict) -> str:
    """One of the side's boats that still fights."""
    spec, aft = view.specs[m.spec[2:]], boat.aft
    guns = [_gun_word(spec.gun, spec.turret), *([f"astern {_gun_word(spec.aft['gun'], spec.aft['turret'])}"] if spec.aft else [])]
    speed = length2(m.vel[0], m.vel[1])
    parts = [f"{m.id} \"{spec.name}\", {_machine_word(spec.hull_id)}, {', '.join(guns)}", f"at {_where(view.arena, m.pos[0], m.pos[1])}",
             "AGROUND" if boat.aground else f"under way {_compass(m.vel[0], m.vel[1])} at {_kmh(speed)} km/h" if speed > 0.5 else "lying still"]
    if spec.hull["boat"]["torpedoes"]:
        parts.append(f"{boat.torpedoes or 'no'} torpedo{'' if boat.torpedoes == 1 else 'es'} left")
    fires = [can_shoot(m), *([can_shoot(aft)] if aft is not None else [])]
    words = (["ON FIRE"] if m.fire > 0 else []) + ([] if can_move(m) else ["CANNOT MOVE"])
    if not all(fires):
        words.append(("its gun cannot fire" if boat.torpedoes else "CANNOT SHOOT") if not any(fires) else "its first gun cannot fire" if not fires[0] else "its gun astern cannot fire")
    states = {**m.parts, **m.crew}
    if aft is not None:
        states.update({f"aft_{name}": state for name, state in {**aft.parts, **aft.crew}.items()})
    for state, what in (("out", "broken"), ("damaged", "damaged"), ("lost", "lost"), ("hurt", "wounded")):
        names = [_part(name) for name in sorted(states) if states[name] == state]
        if names:
            words.append(f"{', '.join(names)} {what}")
    if boat.holes:
        words.append(f"{_many(len(boat.holes), 'open hole')}")
    full = boat.water / spec.hull["boat"]["floods"]
    if full >= 0.01:
        words.append(f"water in it, {full * 100:.0f}% of what sinks it")
    parts.append("; ".join(words) or "in good order")
    if view.t - m.hit_at < 60 and m.hit_from is not None:
        parts.append(f"last hit {view.t - m.hit_at:.0f} s ago from the {_compass(m.hit_from[0], m.hit_from[1])}")
    rounds = 0
    for gun in (m, *([aft] if aft is not None else [])):
        rounds += int(gun.loaded is not None)
        for count in gun.ammo.values():
            rounds += count
    if rounds < 15:
        parts.append(f"{_many(rounds, 'round')} left")
    for what, among in (("nearest known enemy boat", [uid for uid in foes if is_afloat(view.catalog, foes[uid]["hull"])]),
                        ("nearest known enemy on land", [uid for uid in foes if not is_afloat(view.catalog, foes[uid]["hull"])])):
        if among:
            near = min(among, key=lambda u: (_far(m.pos, foes[u]["pos"]), u))
            dx, dy = foes[near]["pos"][0] - m.pos[0], foes[near]["pos"][1] - m.pos[1]
            parts.append(f"{what} {near}, {length2(dx, dy):.0f} m {_compass(dx, dy)}")
    order = _order(m.order, view.arena)
    stuck = m.mind.get("nav", {}).get("stuck")
    if "floods" in m.mind and can_move(m):
        order += " (full of water, STUCK on its way home)" if stuck else " (full of water: goes home to pump it out, then goes on by itself)"
    elif stuck:
        order += " (STUCK, needs another)"
    elif boat.torpedoes < spec.hull["boat"]["torpedoes"] and view.t < m.mind.get("torpedo", {}).get("off", 0.0):
        order += " (making off after a torpedo, goes on by itself)"
    return f"- {'; '.join(parts)}. Order: {order}."


def _boats_to_send(view: View, able: list[Machine], by: dict, afloat: list[str], shore: list[str]) -> list[str]:
    """What the boats that have another order could do now. Nothing for one that cannot, or goes home full of water."""
    tips, lie = [], lee(view.arena, view.side)
    for m in able:
        boat = by[m.id]
        guns = can_shoot(m) or boat.aft is not None and can_shoot(boat.aft)
        if not can_move(m) or "floods" in m.mind or boat.aground:
            continue
        near = sorted((length2(view.known[uid]["pos"][0] - m.pos[0], view.known[uid]["pos"][1] - m.pos[1]), uid) for uid in afloat)
        if boat.torpedoes and not (near and near[0][0] < CLOSE_BOAT_M):
            if length2(m.pos[0] - lie[0], m.pos[1] - lie[1]) > 60 and m.order["action"] in ("hold", "scout", "cover"):
                tips.append(f"{m.id} \"move\" to [{lie[0]:.0f}, {lie[1]:.0f}], and wait there behind the islet")
        elif m.order["action"] != "attack" and (guns or boat.torpedoes):
            tips.append(f"{m.id} \"attack\" with " + (f"\"target\" {near[0][1]}, the boat" if near else f"\"target\" {shore[0]}, near the shore" if shore else
                                                    f"\"to\" {view.arena.hill['name']}, from the water"))
    return [f"They could do more than now: {'; '.join(tips)}."] if tips else []


def _own_boats(view: View, foes: dict) -> list[str]:
    """The boats of a side, and whom they could fire at. Nothing for a side that has none."""
    if not view.boats:
        return []
    by = {boat.id: boat for boat in view.boats}
    boats = [m for m in view.machines if m.id in by]
    able, gone = [m for m in boats if m.status == FIGHTING], [m.id for m in boats if m.status != FIGHTING]
    lines = ["", "YOUR BOATS", *([_own_boat(view, m, by[m.id], foes) for m in able] or ["- None left."])]
    if gone:
        lines.append(f"Out of the fight: {', '.join(gone)}.")
    if not able:
        return lines
    size, south = view.arena.size, view.arena.sea["side"] == "south"
    afloat = [uid for uid, e in foes.items() if is_afloat(view.catalog, e["hull"])]
    shore = [uid for uid, e in foes.items() if uid not in afloat and (e["pos"][1] if south else size - e["pos"][1]) < SHORE_M and view.t - e["t"] < SHORE_S]
    if any(by[m.id].torpedoes for m in able):
        x, y = lee(view.arena, view.side)
        lines.append(f"The place for a torpedo boat behind the islet: [{x:.0f}, {y:.0f}], hard to see from the enemy's side.")
    if afloat:
        lines.append(f"Enemy boats known: {', '.join(f'{uid} ({_foe_word(view, foes[uid])})' for uid in afloat)}.")
    if shore:
        lines.append(f"Near enough to the shore for a boat to fire at: {', '.join(f'{uid} ({_foe_word(view, foes[uid])})' for uid in shore)}.")
    return lines + _boats_to_send(view, able, by, afloat, shore)


def _turretless(view: View, machines: list[Machine]) -> list[str]:
    """What orders do with guns that only point ahead (contracts 7.4): nothing for a side that has none."""
    kinds: dict[str, list[str]] = {}
    for m in machines:
        spec = view.specs[m.spec[2:]]
        if spec.casemate:
            what = f"gun points at most {_degrees(spec.turret['arc'])} degrees to each side{'' if spec.mg else ', no machine gun'}"
            kinds.setdefault(what, []).append(m.id)
    if not kinds:
        return []
    low = [m for m in machines if view.specs[m.spec[2:]].casemate]
    stuck = [m.id for m in low if not can_move(m)]
    passing = [m.id for m in low if not view.specs[m.spec[2:]].mg and view.specs[m.spec[2:]].usual == "ap"] if _infantry(view.catalog) else []
    named = ", ".join(f"{', '.join(ids)} ({what})" for what, ids in kinds.items())
    return [f"No turret: {named}. "
            "To aim further the whole machine has to stand and turn. It does that by itself where it holds, and on its way only with "
            "\"attack\"; on its way with any other order it fires only at what lies ahead. With no enemy in sight it faces where \"face\" says."
            + (f" On its way {' or '.join(passing)} hardly ever stops for a squad that is not its \"target\"." if passing else "")
            + (f" Cannot turn any more: {', '.join(stuck)}." if stuck else "")]


def _own_squad(view: View, squad: Squad, foes: dict) -> str:
    spec, up = view.squad_specs[squad.spec[2:]], squad.up()
    x, y = squad.at()
    hurt = 0
    for man in up:
        hurt += man.state == "hurt"
    armed = bites(view.catalog, squad, spec)
    men = f"{len(up)} of {len(squad.men)} men left" + (f", {hurt} of them wounded" if hurt else "")
    parts = [f"{squad.id} \"{spec.name}\", {_squad_word(view.catalog, spec.weapon)}", men]
    if _heavy(view.catalog, spec.kind) is not None:
        parts.append(f"{_many(squad.rockets, 'shot')} left against machines" if armed else
                     "nothing left against machines, only rifles")
    taken = _taken_by(view, squad)
    parts += [f"at {_where(view.arena, x, y)}" + (" (in a wood)" if view.arena.in_wood(x, y) else "")
              + (f", {'HAS TAKEN UP' if _is_in(view, squad, taken) else 'is going into'} {taken['name']}" if taken is not None else ""),
              "PINNED DOWN by fire, cannot move now" if squad.pinned else
              "on the move" if "go" in squad.mind or (taken is not None and not _is_in(view, squad, taken)) else "in place"]
    if view.t - squad.hit_at < 60 and squad.hit_from is not None:
        parts.append(f"last fired on {view.t - squad.hit_at:.0f} s ago from the {_compass(squad.hit_from[0], squad.hit_from[1])}")

    def nearest(among: list[str], what: str) -> str | None:
        if not among:
            return None
        uid = min(among, key=lambda u: (_far([x, y], foes[u]["pos"]), u))
        pos = foes[uid]["pos"]
        parts.append(f"{what} {uid} ({_foe_word(view, foes[uid])}), {_far([x, y], pos):.0f} m {_compass(pos[0] - x, pos[1] - y)}")
        return uid
    near = nearest(list(foes), "nearest known enemy")
    if near is not None and not armed and not is_soft(foes[near]["hull"]):
        nearest([u for u in foes if is_soft(foes[u]["hull"])], "nearest it can hurt")
    order, mind = _order(squad.order, view.arena), squad.mind
    if "stuck" in mind:
        order += " (STUCK, needs another)"
    elif squad.order["action"] == "scout" and mind.get("scout", {}).get("mode") == "hide":
        order += " (hiding, looks again by itself)"
    elif view.t - mind.get("away", -1000.0) < view.catalog["squads"]["away"]["hide_s"]:
        order += " (fell back out of fire)" if squad.order["action"] == "hold" or mind.get("rest") else \
            " (fell back out of fire, goes on by itself)"
    return f"- {'; '.join(parts)}. Order: {order}."


def _squads_to_move(view: View, squads: list[Squad], foes: dict) -> list[str]:
    """The two things that squads of AI commanders were seen to miss: a gun that is known, and that they hold far from the fight."""
    guns = [uid for uid in foes if foes[uid]["hull"] in ("mount", "flak_gun")]
    rifles = [s.id for s in squads if view.squad_specs[s.spec[2:]].weapon == "rifles" and not s.pinned]
    hill, idle, lines = view.arena.hill, [], []
    for squad in squads:
        x, y = squad.at()
        if squad.order["action"] == "hold" and length2(x - hill["x"], y - hill["y"]) - hill["r"] > IDLE_M \
                and not any(_far([x, y], foes[uid]["pos"]) < IDLE_M for uid in foes):
            idle.append(squad.id)
    if guns and rifles:
        lines.append(f"Fixed gun{'s' if len(guns) > 1 else ''} known: {', '.join(guns)}. Attack one by name with {', '.join(rifles)}"
                     f"{' together' if len(rifles) > 1 else ''}, and with a tank while its crew ducks.")
    if idle:
        lines.append(f"Doing nothing: {', '.join(idle)}, on hold far from the hill and from any enemy you know of. Send them to a wood"
                     f"{', house or field work' if works.shelters(view.arena) else ' or house'} near the hill.")
    return lines


def _taken_by(view: View, squad: Squad) -> dict | None:
    """The field work a squad of one's own has taken up or is about to, if it is not known to be broken."""
    wid = squad.mind.get("post", {}).get("work")
    return next((w for w in view.arena.works if w["id"] == wid and _worn(view, w) != "broken"), None)


def _is_in(view: View, squad: Squad, work: dict) -> bool:
    """Whether the middle of a squad is in a work or hard by it."""
    return works.holding(view.arena, *squad.at(), pad=4.0) is work


def _in_work(view: View, entry: dict) -> dict | None:
    """The field work an enemy is in, or was in when he was last seen: a gun in its pit, a squad that does not run while
    it is in sight. One that is broken is none."""
    if not view.arena.works or entry["hull"] not in ("squad", "mount", "flak_gun") or length2(entry["vel"][0], entry["vel"][1]) > 0.5:
        return None
    work = works.holding(view.arena, entry["pos"][0], entry["pos"][1], entry["hull"] != "squad")
    return None if work is None or _worn(view, work) == "broken" else work


def _broken(view: View) -> dict[str, set]:
    """By field work, the parts that the side knows to be broken: it sees that, or was told of it last round."""
    out: dict[str, set] = {}
    for wid, held in view.works.items():
        out[wid] = {n for n, left in enumerate(held) if left == 0}
    for event in (view.last or {"events": []})["events"]:
        if event["type"] == "work" and event["state"] == "broken":
            out.setdefault(event["work"], set()).add(event["part"])
    return out


def _worn(view: View, work: dict) -> str:
    """``broken`` or ``cracked`` if the side knows that a shelter is, else nothing."""
    if len(_broken(view).get(work["id"], ())) == len(work["parts"]):
        return "broken"
    if work["kind"] != "bunker":
        return ""
    held = view.works.get(work["id"], [None])[0]
    cracked = held is not None and held < view.catalog["works"]["bunker"]["strength"] / 2 \
        or any(e["type"] == "work" and e["work"] == work["id"] for e in (view.last or {"events": []})["events"])
    return "cracked" if cracked else ""


def _goal(squad: Squad) -> tuple[float, float]:
    """Where a squad is going, or is."""
    return tuple(squad.mind["go"]["goal"]) if "go" in squad.mind else tuple(squad.at())


def _foe_works(view: View, foes: dict) -> list[str]:
    """The shelters that enemy squads are in, or were less than a minute ago, as far as the side knows."""
    return [w["id"] for w in (works.holding(view.arena, e["pos"][0], e["pos"][1]) for e in foes.values()
                              if e["hull"] == "squad" and (view.t - e["t"] < 60 or _in_work(view, e) is not None)) if w is not None]


def _sent_to(squad: Squad) -> list | None:
    """Where its order takes a squad that is not there yet. None if it stays, has given up, or does something else first:
    goes after an enemy, falls back, scouts."""
    order, mind = squad.order, squad.mind
    if "stuck" in mind or order["action"] == "scout":
        return None
    if "go" in mind:
        return mind["go"]["goal"] if mind["go"]["why"] == order["action"] else None
    waits = order["action"] != "hold" and not any(note in mind for note in ("done", "hunt", "away"))
    return order.get("to") if waits else None               # pinned down since it was given the order


def _on_the_way(view: View, squads: list[Squad], foes: dict) -> dict[str, tuple[dict, float]]:
    """By squad, the shelter its order takes it to and how far that still is: the nearest squad for each, if nobody is known
    to have it and it is not known to be broken."""
    if not works.shelters(view.arena):
        return {}
    held, going = {w["id"] for w in (_taken_by(view, s) for s in squads) if w is not None} | set(_foe_works(view, foes)), {}
    ways = sorted((_far(s.at(), to), s.id, s, to) for s in squads for to in [_sent_to(s)] if to is not None)
    for far, sid, squad, to in ways:
        work = works.holding(view.arena, *to, pad=6.0)
        if _taken_by(view, squad) is None and work is not None and work["id"] not in held and _worn(view, work) != "broken":
            going[sid] = (work, far)
            held.add(work["id"])
    return going


def _been_there(view: View, squad: Squad, work: dict) -> bool:
    """Whether a squad has done with an order to go to this very work, and did not take it up. The same order again changes nothing."""
    to = squad.order.get("to")
    return "done" in squad.mind and to is not None and squad.order["action"] != "hold" \
        and (_far(to, [work["x"], work["y"]]) < 3 or works.holding(view.arena, *to, pad=0.5) is work)


def _free_works(view: View, squads: list[Squad], foes: dict) -> list[tuple[bool, float, dict, list]]:
    """The shelters that are of use and free, as far as the side knows, by whether they are off the hill and by how far
    they are from the nearest squad that has none and is not on its way to one: with those squads, the nearest first. The engine's own
    rules for what a squad takes up (works.py), asked of what the side knows."""
    if not works.shelters(view.arena):
        return []
    by = {s.id: s for s in squads}
    arena, dug = view.arena, works.as_known(view.catalog, view.arena, _broken(view))
    going = _on_the_way(view, squads, foes)
    looking = [s for s in squads if _taken_by(view, s) is None and s.id not in going]
    held = [w["id"] for w in (_taken_by(view, s) for s in squads) if w is not None]
    held += [w["id"] for w in (works.holding(arena, *_goal(s), pad=6.0) for s in squads if "go" in s.mind) if w is not None]
    held += _foe_works(view, foes) + [w["id"] for w, _ in going.values()]
    found, mid = [], [arena.hill["x"], arena.hill["y"]]
    for work in works.shelters(arena):
        x, y, top = work["x"], work["y"], _on_hill(arena, work)
        if work["id"] in held:
            continue
        near = min(foes, key=lambda u: (_far([x, y], foes[u]["pos"]), u), default=None)
        if near is not None and _far([x, y], foes[near]["pos"]) < WORKS_HILL_M:
            tx, ty = foes[near]["pos"][0], foes[near]["pos"][1]
        elif _far([x, y], mid) >= 1.5 * arena.hill["r"]:
            tx, ty = mid
        else:
            tx, ty = x + (300 if view.side == "a" else -300), y
        if not works.serves(dug, work, [tx, ty, arena.height(tx, ty) + 1.5]):
            continue
        ways = sorted((_far(list(s.at()), [x, y]), s.id) for s in looking if (top or _far(s.at(), mid) >= _far([x, y], mid))
                      and (view.squad_specs[s.spec[2:]].weapon == "rifles"          # the others keep apart, and look no further than that
                           or not any(o is not s and _far(_goal(o), [x, y]) < 25 for o in squads)))
        ways = [way for way in ways if way[0] <= (WORKS_HILL_M if top else WORKS_M) and not _been_there(view, by[way[1]], work)]
        if ways:
            found.append((not top, ways[0][0], work, ways))
    return sorted(found, key=lambda f: (f[0], f[1], f[2]["id"]))


def _works_now(view: View, squads: list[Squad], foes: dict) -> list[str]:
    """The free shelters near the squads, and what the side knows of damage to any."""
    if not view.arena.works:
        return []
    lines, going = [], _on_the_way(view, squads, foes)
    told, by = [], {s.id: s for s in squads}
    for _, _, work, ways in _free_works(view, squads, foes):
        if len(told) == WORKS_MOST or any(_far([work["x"], work["y"]], [w["x"], w["y"]]) < WORKS_APART_M for w in told):
            continue                                        # squads keep apart: of two so near only one would be taken
        told.append(work)
        lines.append(f"- {_work(work)}: " + ", ".join(f"{far:.0f} m from {uid}" for far, uid in ways[:3]))
    if lines:
        lines.insert(0, "Field works free, as far as you know (move one squad \"to\" each, by name):")
    if going:
        move, words = view.catalog["squads"]["move"], []
        for sid, (work, far) in sorted(going.items()):
            pace = move["walk" if by[sid].order.get("speed") == "careful" else "jog"]
            words.append(f"{sid} to {work['name']}, {far:.0f} m to go, " + ("pinned down now" if by[sid].pinned else f"about {far / pace:.0f} s"))
        lines.insert(0, f"On the way to a field work: {'; '.join(words)}. They go on without a new order; another order calls them off.")
    worn = {what: [w["name"] for w in works.shelters(view.arena) if _worn(view, w) == what] for what in ("broken", "cracked")}
    lines += [f"{what.capitalize()}: {', '.join(names)}." for what, names in worn.items() if names]
    return lines


def _nearest_to_hill(view: View, squads: list[Squad], left: float) -> tuple[str, str] | None:
    """The squad that is soonest on the hill, and the words for when. None if none can be there in ``left`` seconds: they need about
    0.7 of the time told, because they run where it is open."""
    free = [s for s in squads if not s.pinned]
    if not free:
        return None
    hill, jog = view.arena.hill, view.catalog["squads"]["move"]["jog"]

    def way(squad: Squad) -> float:
        x, y = squad.at()
        return max(0.0, length2(x - hill["x"], y - hill["y"]) - hill["r"])
    squad = min(free, key=lambda s: (way(s), s.id))
    if 0.7 * way(squad) / jog > left:
        return None
    return squad.id, f"{squad.id} is nearest, {way(squad):.0f} m from its edge, about {way(squad) / jog:.0f} s on foot"


def _foe_word(view: View, entry: dict) -> str:
    return _squad_word(view.catalog, entry.get("weapon")) if entry["hull"] == "squad" else _machine_word(entry["hull"])


def _stalkers(view: View) -> bool:
    """Whether the side has a squad with rockets left, for which the cover near a tank matters."""
    for squad in view.squads:
        spec = view.squad_specs[squad.spec[2:]]
        if squad.status == FIGHTING and spec.weapon == "rockets" and bites(view.catalog, squad, spec):
            return True
    return False


def _cover(arena: Arena, x: float, y: float) -> float:
    """How far it is to the nearest wood or house, 0 within a wood."""
    far = [length2(x - w["x"], y - w["y"]) - w["r"] for w in arena.woods]
    far += [length2(x - h["x"], y - h["y"]) - min(h["w"], h["d"]) / 2 for h in arena.houses]
    return max(0.0, min(far, default=1e9))


def _short(view: View, m: Machine) -> bool:
    """Whether a machine that has done with driving is far from where it was sent."""
    if m.order["action"] not in ("attack", "move") or "to" not in m.order or not m.mind.get("nav", {}).get("done"):
        return False
    hill = view.arena.hill
    return _far(m.pos, m.order["to"]) > (hill["r"] if m.order.get("place") == hill["name"] else 60)


def _far(a: list, b: list) -> float:
    return length2(a[0] - b[0], a[1] - b[1])


def _enemy(view: View, uid: str, entry: dict) -> str:
    where, work = _where(view.arena, entry["pos"][0], entry["pos"][1]), _in_work(view, entry)
    if work is not None:
        within = "behind" if work["kind"] == "wall" else "IN" if entry["seen"] or entry["hull"] != "squad" else "in"
        where += f", {within} {work['name']}"
    text = f"- {uid}, {_foe_word(view, entry)}, "
    if entry["hull"] == "squad" and _infantry(view.catalog):
        text += f"{entry['men']} {'man' if entry['men'] == 1 else 'men'} when last seen, "
    if not entry["seen"]:
        return f"{text}out of sight, last seen {view.t - entry['t']:.0f} s ago at {where}."
    text += f"in sight at {where}"
    speed = length2(entry["vel"][0], entry["vel"][1])
    going, afloat = "moving" if entry["hull"] == "squad" and _infantry(view.catalog) else "driving", is_afloat(view.catalog, entry["hull"])
    if afloat:
        going = "under way"
    text += f", {going} {_compass(entry['vel'][0], entry['vel'][1])} at {_kmh(speed)} km/h" if speed > 0.5 \
        else ", lying still" if afloat else ", standing"
    if speed <= 0.5 and not is_soft(entry["hull"]) and not afloat and _stalkers(view):
        far = _cover(view.arena, *entry["pos"][:2])
        text += "; it is in a wood" if view.arena.in_wood(*entry["pos"][:2]) else \
            f"; a wood or house {far:.0f} m from it" if far <= COVER_M else f"; NO wood or house within {COVER_M:.0f} m of it"
    return f"{text}; seen by {', '.join(entry['by'])}." if entry["by"] else f"{text}."


def _plane_word(kind_id: str) -> str:
    return kind_id.replace("_", " ")


def _above(arena: Arena, pos: list) -> str:
    """Where a plane is, in words."""
    inside = 0 <= pos[0] <= arena.size and 0 <= pos[1] <= arena.size
    return f"over {_where(arena, pos[0], pos[1])}" if inside else "beyond the edge of the field"


def _own_plane(view: View, plane: Plane) -> str:
    """One of the side's planes that may still do something."""
    spec, visits = view.plane_specs[plane.spec[2:]], view.catalog["air"]["visits"]
    armed = spec.kind["gun"] is not None
    parts = [f"{plane.id} \"{spec.name}\", {_plane_word(spec.kind_id)}{f' with {spec.stores}' if spec.stores else ''}"]
    if plane.on:
        parts.append(f"in the air {_above(view.arena, plane.pos)}")
        if armed:
            parts.append(f"{f'{plane.stores} {spec.stores} and ' if spec.stores else ''}{plane.rounds} rounds left")
        parts.append("on its way home, and stays there until it gets another order" if plane.order["action"] == "hold" else
                     f"on its way home, back some {visits['turns_s']:g} s after it has left the field" if "home" in plane.mind else
                     f"stays up to {max(0.0, visits['stays_s'] - (view.t - plane.mind['since'])):.0f} s more")
    elif plane.order["action"] == "hold":
        parts.append("at home, and stays there until it gets another order")
    else:
        parts.append(f"away, comes in {max(0.0, plane.back - view.t):.0f} s from now{', fully loaded' if armed else ''}")
    return f"- {'; '.join(parts)}. Order: {_order(plane.order, view.arena)}."


def _own_planes(view: View, foes: dict) -> list[str]:
    """The planes of a side, and whom they could strike at. Nothing for a side that has none."""
    if not view.planes:
        return []
    able = [p for p in view.planes if flies_on(p)]
    lines = ["", "YOUR PLANES", *([_own_plane(view, p) for p in able] or ["- None that can still do anything."])]
    home = [p.id for p in view.planes if p.status == FIGHTING and not flies_on(p)]
    down = [p.id for p in view.planes if p.status != FIGHTING]
    if home:
        lines.append(f"Damaged, home for good: {', '.join(home)}.")
    if down:
        lines.append(f"Out of the fight: {', '.join(down)}.")
    arms = [view.plane_specs[p.spec[2:]].stores or "gun" for p in able if view.plane_specs[p.spec[2:]].kind["gun"] is not None]
    if arms:
        mercy = view.catalog["air"]["pilot"]["mercy"]
        arm = max(arms, key=lambda name: mercy[name])
        own = [m.pos for m in view.machines if m.status == FIGHTING] + [list(s.at()) for s in view.squads if s.status == FIGHTING]
        seen = [uid for uid, e in foes.items() if e["seen"]]
        near = [uid for uid in seen if any(_far(foes[uid]["pos"], at) < mercy[arm] + CLOSE_M for at in own)]
        free = [f"{uid} ({_foe_word(view, foes[uid])})" for uid in seen if uid not in near]
        lost = sorted((view.t - e["t"], uid) for uid, e in foes.items() if not e["seen"])[:3]
        if free:
            lines.append(f"In sight, so planes can strike: {', '.join(free)}.")
        elif lost:
            lines.append("None to strike in sight, but a plane looks for itself where an enemy was last seen: "
                         f"{', '.join(f'{uid} ({ago:.0f} s ago)' for ago, uid in lost)}.")
        if near:
            lines.append(f"Too close to your own units for {'bombs' if arm == 'bombs' else 'rockets' if arm == 'rockets' else 'cannon'}: {', '.join(near)}.")
    single = [hid for hid, hull in _boats(view.catalog).items() if len(hull["boat"]["mounts"]) == 1]      # with an anti-aircraft gun and no other
    guns = [uid for uid, e in foes.items() if is_flak(view.catalog, e["hull"]) or e["hull"] in single]
    if guns and able:
        lines.append(f"DANGER for planes within {view.catalog['air']['flak']['reach']:g} m of {' and '.join(guns)}, "
                     f"{'an anti-aircraft gun' if len(guns) == 1 else 'anti-aircraft guns'}.")
    return lines


def _enemy_planes(view: View) -> list[str]:
    """What the side knows of the enemy's planes. Nothing if it has seen none."""
    if not view.sky:
        return []
    lines, down = ["", "ENEMY PLANES"], [uid for uid, e in view.sky.items() if e["status"] != FIGHTING]
    for uid, entry in view.sky.items():
        if uid not in down:
            where = _above(view.arena, entry["pos"])
            lines.append(f"- {uid}, {_plane_word(entry['kind'])}, " + (f"in sight {where}." if entry["seen"] else
                         f"out of sight, last seen {view.t - entry['t']:.0f} s ago {where}; it may come back."))
    if down:
        lines.append(f"Out of the fight: {', '.join(down)}.")
    return lines


def _tally(results: list[str]) -> str:
    counts: dict[str, int] = {}
    for result in results:
        counts[result] = counts.get(result, 0) + 1
    return ", ".join(f"{n} {RESULTS.get(r, r)}" for r, n in counts.items())


def _news(events: list[dict], side: str, men: bool = False, shelters: dict | None = None, boats: tuple | set = ()) -> list[str]:
    """What happened, most important first. With ``men`` there are enemy squads about, on
    whom a shell can do harm that nobody reports. ``shelters`` are the names of field works by id, ``boats`` the ids of its own boats."""
    shots: dict[str, int] = {}
    given: dict[tuple, list] = {}
    taken: dict[str, list] = {}
    broken: dict[str, dict] = {}
    often: dict[tuple, list] = {}
    fallen: dict[str, dict] = {}
    bursts: dict[tuple, int] = {}
    dropped: dict[str, int] = {}
    struck_down: dict[tuple, int] = {}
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
            often.setdefault((uid, "was full of water and went home by itself to pump it out" if uid in boats else
                              "was under fire it could not answer and fell back by itself"), []).append(at)
        elif kind == "backs_off":
            often.setdefault((uid, "was noticed while scouting and backed out of sight"), []).append(at)
        elif kind == "stuck":
            often.setdefault((uid, "got stuck and waits for another order"), []).append(at)
        elif kind == "ram":
            often.setdefault((" and ".join(u or "an unseen enemy" for u in e["units"]), "collided"), []).append(at)
        elif kind == "hill":
            who = "nobody was" if e["side"] is None else "you were" if e["side"] == side else "THE ENEMY was"
            stopped = "" if "stopped" not in e else f", but {e['stopped'] or 'an unseen squad'} there stopped the clock"
            ends.append(f"{at} {who} alone on the hill{stopped}")
        elif kind == "man":
            losses = fallen.setdefault(uid, {"down": set(), "hurt": set(), "by": set()})
            losses[e["state"]].add(e["man"])
            losses["by"].add(e.get("by") or "an unseen enemy")
        elif kind == "burst":
            what = (uid, e["at"], "its machine gun" if e["with"] == "mg" else "rifles")
            bursts[what] = bursts.get(what, 0) + 1
        elif kind == "pinned" and e["state"] == "on":
            often.setdefault((uid, "was pinned down by fire"), []).append(at)
        elif kind == "duck" and e["state"] == "on":
            often.setdefault((uid, f"was under rifle fire from {e.get('by') or 'an unseen squad'}, which slows its crew"), []).append(at)
        elif kind == "work" and e["work"] in (shelters or {}):
            what = "was cracked" if e["state"] == "cracked" else "was broken" if e["how"] == "shell" else "was flattened in part"
            often.setdefault((shelters[e["work"]], what + (f" by {e['by']}" if e.get("by") else "")), []).append(at)
        elif kind == "air" and own:
            what = e["what"]
            if what == "goes":
                often.setdefault((uid, LEAVES[e["why"]]), []).append(at)
            elif what == "drop":
                dropped[uid] = dropped.get(uid, 0) + 1
            elif what == "fire":
                moves.append(f"{at} {uid} caught fire" if e["state"] == "started" else f"{at} {uid} put its fire out")
            elif what == "part":
                hurt = e["state"] == "damaged"
                word = ("wounded" if hurt else "lost") if e["part"] in ("pilot", "gunner") else "damaged" if hurt else "broken"
                broken.setdefault(uid, {})[e["part"]] = f"{_part(e['part'])} {word}{' by ' + e['by'] if e.get('by') else ''}"
        elif kind == "air":                                     # one of its own hit an enemy plane
            struck_down[(e["by"], uid)] = struck_down.get((e["by"], uid), 0) + 1
        elif kind == "sea" and e["what"] == "struck":
            ends.append(f"{at} a torpedo of {e.get('by') or 'an unseen boat'} struck {uid}")
        elif kind == "sea" and e["what"] == "torpedo":
            often.setdefault((uid, "fired a torpedo"), []).append(at)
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
    for uid, losses in fallen.items():
        down, hurt = len(losses["down"]), len(losses["hurt"] - losses["down"])
        lost = ([f"lost {down} {'man' if down == 1 else 'men'}"] if down else []) + ([f"had {hurt} wounded"] if hurt else [])
        hits.append(f"{uid} {' and '.join(lost)} by {', '.join(sorted(losses['by']))}")
    good = []
    for (by, uid), struck in given.items():
        good.append(f"{by} hit {uid} {_times(len(struck))}: {_tally([e['result'] for e in struck])}")
    good += [f"{by} hit the plane {uid} {_times(n)}" for (by, uid), n in struck_down.items()]
    good += [f"{uid} let go {_many(n, 'bomb or rocket') if n == 1 else f'{n} bombs or rockets'}" for uid, n in dropped.items()]
    hitters = {by for by, _ in [*given, *struck_down]} | {e["by"] for struck in taken.values() for e in struck}
    moves += [f"{times[0]} {who} {what}{f', {len(times)} times in all' if len(times) > 1 else ''}"
              for (who, what), times in often.items()]
    good += [f"{uid} fired at {at} with {what} for {n} s" for (uid, at, what), n in bursts.items()]
    good += [f"{uid} fired {_many(n, 'shot')} and hit {'no machine' if men else 'nothing'}" for uid, n in shots.items()
             if uid not in hitters]
    done = [f"{', '.join(dict.fromkeys(arrivals))} got where it {'was going' if set(arrivals) <= set(boats) else 'was sent'}"] if arrivals else []
    seen = [f"in sight for some of the time: {', '.join(sorted(set(sights)))}"] if sights else []
    lines = ends + hits + good + moves + done + seen
    if len(lines) > NEWS_MAX:
        lines = lines[:NEWS_MAX - 1] + [f"and {len(lines) - NEWS_MAX + 1} smaller things"]
    return [f"- {line}" for line in lines]


def orders_text(view: View) -> str:
    end, hill, side = view.catalog["end"], view.hill, view.side
    whole = end["rounds"] * end["round_s"]
    fit = [m for m in view.machines if m.status == FIGHTING]
    boats = {boat.id for boat in view.boats}                # they have a section of their own
    land = [m for m in fit if m.id not in boats]
    gone = [m for m in view.machines if m.status != FIGHTING and m.id not in boats]
    squads = [s for s in view.squads if s.status == FIGHTING]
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
        first, near = _nearest_to_hill(view, squads, left) or (None, None)
        if hill["side"] != side and "stopped" not in hill and near is not None:
            best = next((work["name"] for off, _, work, ways in _free_works(view, squads, foes)
                         if not off and first in [uid for _, uid in ways]), None)
            walker = next(s for s in squads if s.id == first)
            there = _on_the_way(view, squads, foes).get(first, (None,))[0] or _taken_by(view, walker)
            lines.append(f"A squad on the hill STOPS that clock: {near}. "
                         + (f"It is on its way there, to {there['name']}." if there is not None and _on_hill(view.arena, there) and not _is_in(view, walker, there) else
                            f"Move it there{f', best to {best}' if best else ''}."))
        if "stopped" in hill:
            lines.append(f"Your squad {hill['stopped']} on the hill stops that clock while it is not pinned down." if hill["side"] != side
                         else f"But the clock STANDS STILL: {'enemy squad ' + hill['stopped'] if hill['stopped'] else 'an enemy squad you have not seen'}"
                              " is on the hill. Attack it.")
    last = view.last
    if last is not None:
        news = _news(last["events"], side, any(e["hull"] == "squad" for e in view.known.values()),
                     {w["id"]: w["name"] for w in works.shelters(view.arena)}, boats)
        lines += ["", "LAST ROUND", *(news or ["- Nothing to report."])]
        if last["missed"]:
            lines.append(f"- You gave no usable answer ({last['missed']}), so the old orders stood.")
        elif last["plan"]:
            lines.append(f"- Your plan was: {last['plan']}")
        lines += [f"- {'IGNORED, the order itself stands' if r['path'].endswith('.face') else 'NOT DONE'}, "
                  f"{r['path'] or 'answer'}: {r['reason']}" for r in last["rejections"][:8]]
    lines += ["", "YOUR MACHINES", *([_own(view, m, foes) for m in land] or (["- None left."] if squads else []))]
    lines += _turretless(view, land)
    if gone:
        lines.append(f"Out of the fight: {', '.join(m.id for m in gone)}.")
    if view.squads:
        lines += ["", "YOUR SQUADS", *([_own_squad(view, s, foes) for s in squads] or ["- None left."])]
        lines += _squads_to_move(view, squads, foes) + _works_now(view, squads, foes)
        beaten_squads = [s.id for s in view.squads if s.status != FIGHTING]
        if beaten_squads:
            lines.append(f"Out of the fight: {', '.join(beaten_squads)}.")
    lines += _own_boats(view, foes) + _own_planes(view, foes)
    lines += ["", "ENEMIES YOU KNOW OF", *([_enemy(view, uid, e) for uid, e in foes.items()]
                                           or ["- None yet. There are some."] if not beaten or foes else
                                           ["- None that still fights, but there may be others."])]
    if beaten:
        lines.append(f"Out of the fight: {', '.join(beaten)}.")
    lines += _enemy_planes(view)
    lines += ["", f"Give your orders for: {', '.join(u.id for u in [*fit, *squads, *(p for p in view.planes if flies_on(p))])}."]
    return "\n".join(lines)
