"""Parts, designs and forces (battle contracts sections 3 and 8).

``load_catalog`` reads ``data/battle.json`` and turns its degrees into radians
once. ``make_spec`` builds one design into a ``Spec``. ``check_force`` takes
whatever a commander sent and always returns a ``Force``, with a rejection for
every rule that was broken; it never raises and never changes its input.
"""

from __future__ import annotations

import json
from math import ceil, floor
from pathlib import Path

from . import works
from .maths import PI, TAU, cos, length2, sin_cos
from .model import Arena, Force, PlaneSpec, Spec, SquadSpec

DATA = Path(__file__).resolve().parent.parent / "data" / "battle.json"
FACES = ("front", "side", "rear", "top", "bottom")
CHOSEN = ("front", "side", "rear")
STAND = 0.35            # the steepest ground (rise over run) a machine is put down on
APART = 30.0            # metres between machines asked for with one "count"
GAP = 0.5               # clear metres kept between a machine and what it is put beside
PLAN_MAX = 300
REJECTIONS_MAX = 40

_NUMBERS = {
    "hulls": ("mass", "max_mass", "cost", "length", "width", "height", "clearance", "hull_up",
              "top_speed", "max_ring", "max_engine", "ammo"),
    "engines": ("power", "mass", "size", "cost", "fire"),
    "tracks": ("width", "mass", "grip", "rolling", "break", "cost"),
    "turrets": ("ring", "max_calibre", "mass", "cost", "length", "width", "height", "x",
                "traverse", "elevate", "arc", "eye"),
    "guns": ("calibre", "mass", "cost", "length", "velocity", "shell", "pen", "drag", "reload",
             "aim_s", "spread"),
}
_TOP = ("budget", "max_machines", "max_designs", "armour", "ammo_share", "suspension", "physics",
        "ram", "track", "ricochet", "pen_spread", "spall", "hits", "fire", "crew", "sight",
        "gunnery", "end", "default_force")


_WORKS = {      # what the rules of field works need of each kind (contracts section 13)
    "wall": ("count", "strength", "cover", "calm", "near", "men", "blast"),
    "trench": ("count", "bend", "cover", "along", "along_from", "above", "steep", "calm", "close", "drag", "pace", "splinters",
               "lip", "within", "crush"),
    "bunker": ("count", "strength", "safe", "ap", "calibre", "charge", "slit_odds", "arc", "door", "cover", "cracked", "back",
               "calm", "splinters", "within", "falls", "shock"),
    "wire": ("count", "men"),
    "hedgehogs": ("count", "apart", "cover", "safe", "reach", "odds"),
    "teeth": ("count", "apart", "cover"),
    "use": ("near", "beside", "gun", "shows"),
}


def _radians(degrees: float) -> float:
    return degrees * PI / 180.0


def _bad(path: str, why: str) -> ValueError:
    return ValueError(f"battle.json: {path} {why}")


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def load_catalog(planes: bool = False, sea: bool = False, companies: int = 1, teams: bool = False) -> dict:
    """The parts catalog, ready to use. A fresh copy every call."""
    return ready(battle_json(planes, sea, companies, teams))


AIR_PARTS = ("hulls", "turrets", "guns")            # what the table ``air`` adds to the parts


def battle_json(planes: bool = False, sea: bool = False, companies: int = 1, teams: bool = False) -> dict:
    """``battle.json`` as a battle takes it, not yet ``ready``: without planes it has no table ``air``, with
    them the anti-aircraft guns of that table are among the parts (contracts 14.1). With the ``sea`` boats are
    among the hulls, and their anti-aircraft mount among the turrets (15.1). With more than one of the ``companies``
    a side has as many times the points, units and designs, and the battle more time (16.1). With ``teams`` mortar and machine
    gun teams are among the squads, their weapons among the small arms and what they share in ``squads.crewed`` (17.1)."""
    with open(DATA, encoding="utf-8") as handle:
        cat = json.load(handle)
    air, water, large = cat.pop("air", None), cat.pop("sea", None), cat.pop("large", None)
    crews = cat.pop("teams", None)
    if teams and crews is not None:
        cat["squads"]["weapons"].update(crews["weapons"])
        cat["squads"]["crewed"] = crews["crewed"]
        cat["small_arms"].update(crews["small_arms"])
    if sea and water is not None:
        cat["hulls"].update(water.pop("hulls"))
        cat["sight"]["size"].update(water.pop("sizes"))
        cat["max_designs"] = water.pop("max_designs")
        for key in ("turrets", "guns") if air is not None else ():
            cat[key].update(air[key])
        cat["sea"] = water
    if planes and air is not None:
        for key in AIR_PARTS:
            cat[key].update(air.pop(key))
        cat["sight"]["size"].update(air.pop("sizes"))
        cat["air"] = air
    if companies != 1:
        most = large["most"] if large is not None else 1
        if isinstance(companies, bool) or not isinstance(companies, int) or not 1 < companies <= most:
            raise ValueError(f"a side has 1 to {most} companies, not {companies}")
        for key in ("budget", "max_machines", "max_designs"):
            cat[key] *= companies
        cat["companies"], cat["end"]["rounds"] = companies, large["rounds"]
    return cat


def without_sea(catalog: dict) -> dict:
    """The catalog without boats, as for a commander who is not offered any."""
    if "sea" not in catalog:
        return catalog
    out = {**catalog, "hulls": {hid: hull for hid, hull in catalog["hulls"].items() if "boat" not in hull}}
    if "air" not in catalog:                            # the anti-aircraft mount is there for boats alone
        out["turrets"] = {tid: turret for tid, turret in catalog["turrets"].items() if not turret.get("sky")}
        out["guns"] = {gid: gun for gid, gun in catalog["guns"].items() if "in" not in gun}
    return out


def without_landings(catalog: dict) -> dict:
    """The catalog without landing craft, as an AI commander is offered it (contracts 11.2)."""
    if "sea" not in catalog:
        return catalog
    return {**catalog, "hulls": {hid: hull for hid, hull in catalog["hulls"].items() if "hold" not in hull.get("boat", {})}}


def ready(cat: dict) -> dict:
    """Check a catalog as written in ``battle.json`` (or a battle's own
    ``parts.json``) and turn its slopes, turret elevation and arc, and ricochet
    angles into radians, in place."""
    if not isinstance(cat, dict):
        raise _bad("", "is not an object")
    for key in _TOP + tuple(_NUMBERS):
        if key not in cat:
            raise _bad(key, "is missing")
    for section, keys in _NUMBERS.items():
        if not isinstance(cat[section], dict) or not cat[section]:
            raise _bad(section, "must be a table of parts")
        for pid, part in cat[section].items():
            if not isinstance(part, dict):
                raise _bad(f"{section}.{pid}", "must be an object")
            for key in keys:
                if not _is_number(part.get(key)):
                    raise _bad(f"{section}.{pid}.{key}", "must be a number")
    for pid, hull in cat["hulls"].items():
        if not isinstance(hull.get("fixed"), bool):
            raise _bad(f"hulls.{pid}.fixed", "must be true or false")
        for key in CHOSEN:
            if not _is_number(hull.get("slope", {}).get(key)):
                raise _bad(f"hulls.{pid}.slope.{key}", "must be a number")
            hull["slope"][key] = _radians(hull["slope"][key])
        if on_wheels(hull):
            axles = hull["axles"]
            if not (isinstance(axles, list) and len(axles) >= 2 and all(map(_is_number, axles))
                    and axles == sorted(axles, reverse=True)):
                raise _bad(f"hulls.{pid}.axles", "must be a list of two or more numbers, from front to rear")
            for key in ("wheel", "circle", "max_plate"):
                if not _is_number(hull.get(key)):
                    raise _bad(f"hulls.{pid}.{key}", "must be a number")
            for key in ("wheels", "scout"):             # a catalog from before there were cars has neither
                if not isinstance(cat.get(key), dict):
                    raise _bad(key, "is missing")
        _known(hull, "turrets", cat["turrets"], f"hulls.{pid}")
        if any(cat["turrets"][tid]["ring"] == 0 for tid in hull.get("turrets", ())) and not hull["fixed"]:
            for key in ("arc_from", "arc_to", "arc_keep"):  # a catalog from before there were casemates has none
                if not _is_number(cat["crew"].get(key)):
                    raise _bad(f"crew.{key}", "must be a number")
        if not isinstance(hull.get("inside"), dict):
            raise _bad(f"hulls.{pid}.inside", "must be a table of boxes")
    for pid, turret in cat["turrets"].items():
        if not isinstance(turret.get("open"), bool):
            raise _bad(f"turrets.{pid}.open", "must be true or false")
        for key in CHOSEN:
            if not _is_number(turret.get("slope", {}).get(key)):
                raise _bad(f"turrets.{pid}.slope.{key}", "must be a number")
            turret["slope"][key] = _radians(turret["slope"][key])
        low_high = turret.get("elevation")
        if not (isinstance(low_high, list) and len(low_high) == 2 and all(map(_is_number, low_high))):
            raise _bad(f"turrets.{pid}.elevation", "must be [low, high] in degrees")
        turret["elevation"] = [_radians(low_high[0]), _radians(low_high[1])]
        turret["arc"] = _radians(turret["arc"])
        if not isinstance(turret.get("inside"), dict):
            raise _bad(f"turrets.{pid}.inside", "must be a table of boxes")
        _known(turret, "guns", cat["guns"], f"turrets.{pid}")
        if any(cat["guns"][gid]["calibre"] > turret["max_calibre"] for gid in turret.get("guns", ())):
            raise _bad(f"turrets.{pid}.guns", "must be guns of its max_calibre or less")
        if not isinstance(turret.get("mg", True), bool):
            raise _bad(f"turrets.{pid}.mg", "must be true or false")
    for gid, gun in cat["guns"].items():
        if "ap_share" in gun and not (_is_number(gun["ap_share"]) and 0 <= gun["ap_share"] <= 1):
            raise _bad(f"guns.{gid}.ap_share", "must be a number from 0 to 1")
    ricochet = cat["ricochet"]
    for key in ("from", "to"):
        if not _is_number(ricochet.get(key)):
            raise _bad(f"ricochet.{key}", "must be a number")
        ricochet[key] = _radians(ricochet[key])
    for key in ("min", "max", "roof", "density", "cost_per_tonne"):
        if not _is_number(cat["armour"].get(key)):
            raise _bad(f"armour.{key}", "must be a number")
    if not isinstance(cat["default_force"], dict):
        raise _bad("default_force", "must be an object")
    _ready_infantry(cat)
    _ready_works(cat)
    _ready_air(cat)
    _ready_sea(cat)
    return cat


_AIR = {        # what the rules of planes need (contracts section 14)
    "flight": ("follow_s", "push_down", "lift_drag", "clear", "react_s", "wood", "house", "look_s"),
    "visits": ("first_s", "turns_s", "stays_s", "from", "gone"),
    "pilot": ("dive", "opens", "closes", "out", "release", "about", "guard", "lost_s", "chase", "fear"),
    "sight": ("seen", "forget_s"),
    "flak": ("reach", "react_s", "afresh_s", "lead_error", "lay_error", "off"),
    "small_arms": ("reach", "odds", "gunner", "behind"),
    "hits": ("calibre", "out", "damaged", "tank_fire", "puts_out", "burns_s", "size"),
}
_PLANE = ("cost", "length", "span", "nose", "top", "cruise", "stall", "g", "roll", "push", "height", "keen", "armour", "rounds")
_ARM = ("calibre", "shell", "velocity", "pen", "drag", "length", "spread")


def _ready_air(cat: dict) -> None:
    """Check the optional table of planes. As it stands in ``battle.json``, with parts of its own, it is no
    battle's table: that catalog has no planes."""
    for hull in cat["hulls"].values():
        if "blind" in hull:
            hull["blind"] = [_radians(v) for v in hull["blind"]]
    air = cat.get("air")
    if air is None:
        return
    if not isinstance(air, dict):
        raise _bad("air", "must be an object")
    if "hulls" in air:
        del cat["air"]
        return
    for table, keys in _AIR.items():
        for key in keys:
            if not _is_number((air.get(table) or {}).get(key)):
                raise _bad(f"air.{table}.{key}", "must be a number")
    for table, keys in (("planes", _PLANE), ("arms", _ARM)):
        if not isinstance(air.get(table), dict) or not air[table]:
            raise _bad(f"air.{table}", "is missing")
        for kid, entry in air[table].items():
            for key in keys:
                if not _is_number(entry.get(key)):
                    raise _bad(f"air.{table}.{kid}.{key}", "must be a number")
    for kid, kind in air["planes"].items():
        if kind["gun"] is not None and kind["gun"] not in air["arms"]:
            raise _bad(f"air.planes.{kid}.gun", "must be one of its arms or null")
        for name, load in kind["stores"].items():
            if not (isinstance(load, list) and len(load) == 3 and load[0] in air["arms"] and name in air["pilot"]["miss"]):
                raise _bad(f"air.planes.{kid}.stores.{name}", "must be [arm, how many, how many at once]")
        if not _is_number(air["pilot"]["circle"].get(kid)):
            raise _bad(f"air.pilot.circle.{kid}", "must be a number")
    air["pilot"]["dive"] = _radians(air["pilot"]["dive"])


_SEA = {        # what the rules of the sea need (contracts section 15)
    "float": ("side", "rudder_s", "deep", "rubs", "pushes", "heel", "dips", "slow", "sinks"),
    "hole": ("mm", "he", "ram", "near", "leak", "odds", "burns_s", "burnt", "blown"),
    "torpedo": ("speed", "range", "depth", "arms", "hole", "reload_s", "sees"),
    "helm": ("near", "far", "station", "hit_s", "beat", "fires", "hopes", "off", "wrong", "away", "again_s"),
}
_BOAT = ("draught", "accel", "astern", "circle", "twist", "floods", "pump", "plug_s", "steady", "torpedoes", "min_plate", "deck", "cost_per_tonne")


def _ready_sea(cat: dict) -> None:
    """Check the optional table of the sea. As it stands in ``battle.json``, with hulls of its own, it is no
    battle's table: that catalog has no boats."""
    sea = cat.get("sea")
    if sea is None:
        return
    if not isinstance(sea, dict):
        raise _bad("sea", "must be an object")
    if "hulls" in sea:
        del cat["sea"]
        return
    for key in ("wade", "men_wade", "wet", "drag", "men_pace"):
        if not _is_number(sea.get(key)):
            raise _bad(f"sea.{key}", "must be a number")
    for table, keys in _SEA.items():
        for key in keys:
            if not _is_number((sea.get(table) or {}).get(key)):
                raise _bad(f"sea.{table}.{key}", "must be a number")
    for pid, hull in cat["hulls"].items():
        if "boat" not in hull:
            continue
        for key in _BOAT:
            if not _is_number(hull["boat"].get(key)):
                raise _bad(f"hulls.{pid}.boat.{key}", "must be a number")
        for mount in hull["boat"]["mounts"]:
            mount["arc"] = _radians(mount["arc"])


def _ready_works(cat: dict) -> None:
    """Check the optional table of field works, and work out the cosines of its angles."""
    table = cat.get("works")
    if table is None:                                   # a catalog from before there were works
        return
    for kind, keys in _WORKS.items():
        entry = table.get(kind) if isinstance(table, dict) else None
        if not isinstance(entry, dict):
            raise _bad(f"works.{kind}", "is missing")
        for key in keys:
            if not _is_number(entry.get(key)):
                raise _bad(f"works.{kind}.{key}", "must be a number")
        for key in ("size", "slit"):
            if key == "size" and kind != "use" or key in entry:
                if not (isinstance(entry.get(key), list) and len(entry[key]) == 3 and all(map(_is_number, entry[key]))):
                    raise _bad(f"works.{kind}.{key}", "must be three numbers")
    table["trench"]["along_cos"] = sin_cos(_radians(table["trench"]["along_from"]))[1]
    for key in ("arc", "door"):
        table["bunker"][f"{key}_cos"] = sin_cos(_radians(table["bunker"][key]))[1]


def _known(part: dict, key: str, table: dict, path: str) -> None:
    """A part's optional list of what goes with it."""
    if key in part and not (isinstance(part[key], list) and part[key]
                            and all(isinstance(pid, str) and pid in table for pid in part[key])):
        raise _bad(f"{path}.{key}", f"must be a list of {key}")


_SQUAD_NUMBERS = {
    "": ("ahead", "room", "fewest"),
    "move": ("walk", "jog", "run", "crawl", "hurt", "apart"),
    "move.route": ("steep", "slope", "lean", "wood", "open"),
    "sight": ("size", "upright"),
    "nerves": ("pin", "free", "most", "calm_s", "crawl_s"),
    "attack": ("near", "far", "past", "side", "in_wood", "meet"),
    "post": ("reach", "turn"),
}
_ARMS_NUMBERS = {
    "rifle": ("good", "reach", "weight"), "mg": ("good", "reach", "weight"),
    "turret_mg": ("good", "reach", "weight", "react_s", "moving", "lines_up"),
    "harm": ("each", "down", "close", "hurt", "pinned", "crew", "walls", "fright", "least", "past", "loss"),
    "harm.pose": ("stand", "run", "kneel", "lie"),
    "worth": ("gun", "open", "squad", "front"),
    "": ("keep_s", "opens"),
    "duck": ("s", "pace", "sight", "odds"),
    "burst": ("reach", "lying", "odds", "down", "trees", "shakes", "fright"),
    "he": ("blast", "cover", "keep", "keep_fixed", "nearest", "off", "care", "swap_s"),
    "chase": ("stop", "near", "wood", "worth_shell", "pause_s", "again_s", "tires_s"),
}


HEAVY = ("rocket", "at_rifle")      # weapons of men with a munition table of their own in ``small_arms``
_HEAVY_NUMBERS = ("calibre", "shell", "velocity", "drag", "pen", "length", "spread", "aim_s", "reload", "reach", "near",
                  "far", "wait_s", "range_error", "lead_error", "carries", "good", "fair")
_HEAVY_MORE = {"rocket": ("flash", "flash_s"), "at_rifle": ("behind", "tracks")}
_TEAM_NUMBERS = {
    "team": ("apart", "near", "alone", "takes_s"),
    "stalk": ("watched", "passing", "sneak", "guess", "blind_s", "look_s", "through", "moved", "further", "out", "about",
              "most", "bad", "walk", "drives", "bare", "front", "close", "trees", "mates", "detour", "spare",
              "bolder", "stands", "dares"),
}
_CREWED_NUMBERS = ("pinned", "turn", "lays", "house", "first", "first_side", "keep_s", "call_s", "moved", "care", "shows", "spots", "slow",
                   "late", "old", "beside", "past", "share", "near", "stay", "line_s", "seen", "apart", "clear", "meets")
_CREW_NUMBERS = ("up_s", "down_s", "pace", "arc", "shift_s")        # of every weapon that is put up (17), and of a mortar:
_MORTAR_NUMBERS = ("calibre", "shell", "length", "velocity", "drag", "fuse_s", "reload", "carries", "spread", "side")
_ROCKET_CHASE = ("rockets", "sides", "fear", "dread", "search_s", "forget_s")      # what crews do about them


def _ready_infantry(cat: dict) -> None:
    """The tables ``squads`` and ``small_arms``, which an older catalog does not have:
    both or neither."""
    if "squads" not in cat and "small_arms" not in cat:
        return
    for key in ("squads", "small_arms"):
        if key not in cat:
            raise _bad(key, "is missing")
        if not isinstance(cat[key], dict):
            raise _bad(key, "must be an object")
    squads = cat["squads"]
    for section, numbers in (("squads", _SQUAD_NUMBERS), ("small_arms", _ARMS_NUMBERS)):
        for path, keys in numbers.items():
            table, name = cat[section], f"{section}.{path}" if path else section
            for step in path.split(".") if path else ():
                table = table.get(step) if isinstance(table, dict) else None
            if not isinstance(table, dict):
                raise _bad(name, "must be an object")
            for key in keys:
                if not _is_number(table.get(key)):
                    raise _bad(f"{name}.{key}", "must be a number")
    for path, key in (("attack", "past"), ("attack", "side"), ("post", "turn")):
        squads[path][key] = _radians(squads[path][key])
    weapons = squads.get("weapons")
    if not isinstance(weapons, dict) or not weapons:
        raise _bad("squads.weapons", "must be a table of weapons")
    for wid, weapon in weapons.items():
        if not isinstance(weapon, dict):
            raise _bad(f"squads.weapons.{wid}", "must be an object")
        if not isinstance(weapon.get("name"), str):
            raise _bad(f"squads.weapons.{wid}.name", "must be text")
        if not _is_number(weapon.get("cost")):
            raise _bad(f"squads.weapons.{wid}.cost", "must be a number")
        men = weapon.get("men")
        if "crewed" in weapon:
            if not (isinstance(men, list) and men == [weapon["crewed"], "rifle", "rifle"]):
                raise _bad(f"squads.weapons.{wid}.men", "must be the weapon it is crewed for and two rifles")
            continue
        if not (isinstance(men, list) and men and all(g in ("rifle", "mg") + HEAVY for g in men)):
            raise _bad(f"squads.weapons.{wid}.men", f"must be a list of rifle, mg and {_name_list(HEAVY)}")
        teams, taken = weapon.get("teams", []), []
        if not isinstance(teams, list):
            raise _bad(f"squads.weapons.{wid}.teams", "must be a list of pairs")
        for pair in teams:
            if not (isinstance(pair, list) and len(pair) == 2
                    and all(type(i) is int and 0 <= i < len(men) and i not in taken for i in pair)
                    and pair[0] != pair[1] and men[pair[0]] in HEAVY and men[pair[1]] == "rifle"):
                raise _bad(f"squads.weapons.{wid}.teams", "must be pairs of men, one with a heavy weapon and one with a "
                                                          "rifle, and nobody twice")
            taken += pair

    def numbers(table: object, name: str, keys: tuple) -> None:
        if not isinstance(table, dict):
            raise _bad(name, "must be an object")
        for key in keys:
            if not _is_number(table.get(key)):
                raise _bad(f"{name}.{key}", "must be a number")
    # what only heavy weapons need: a catalog from before there were any has none of it
    used = [kind for kind in HEAVY if any(kind in weapon["men"] for weapon in weapons.values())]
    for kind in used:
        table = cat["small_arms"].get(kind)
        numbers(table, f"small_arms.{kind}", _HEAVY_NUMBERS + _HEAVY_MORE.get(kind, ()))
        if kind == "rocket" or "he" in table:
            numbers(table.get("he"), f"small_arms.{kind}.he", ("pen", "blast", "velocity"))
    if "rocket" in used:
        numbers(cat["small_arms"]["chase"], "small_arms.chase", _ROCKET_CHASE)
    for path, keys in _TEAM_NUMBERS.items() if used else ():
        numbers(squads.get(path), f"squads.{path}", keys)
    if used:
        squads["stalk"]["guess"] = _radians(squads["stalk"]["guess"])
    crewed = [weapon["crewed"] for weapon in weapons.values() if "crewed" in weapon]
    if crewed:
        numbers(squads.get("crewed"), "squads.crewed", _CREWED_NUMBERS)
        numbers(squads["crewed"].get("worth"), "squads.crewed.worth", ("dug", "gun", "down", "other"))
        numbers(squads.get("team"), "squads.team", _TEAM_NUMBERS["team"])
    for kind in crewed:
        gun, name = cat["small_arms"].get(kind), f"small_arms.{kind}"
        numbers(gun, name, _CREW_NUMBERS)
        if "he" in gun:
            numbers(gun, name, _MORTAR_NUMBERS)
            numbers(gun["he"], f"{name}.he", ("pen", "blast", "velocity"))
            gun["elevation"] = [_radians(degrees) for degrees in gun["elevation"]]
        else:
            numbers(gun, name, ("good", "reach", "weight"))
        for places in ("march", "posts"):
            if not (isinstance(gun.get(places), list) and len(gun[places]) == 3
                    and all(isinstance(at, list) and len(at) == 2 and all(map(_is_number, at)) for at in gun[places])):
                raise _bad(f"{name}.{places}", "must be three places [ahead, left]")
        gun["arc"] = _radians(gun["arc"])


def without_squads(catalog: dict) -> dict:
    """The catalog without infantry, as before there was any (contracts 12.1). A new
    table of the same parts; ``small_arms`` stays."""
    return {key: value for key, value in catalog.items() if key != "squads"}


# -- what goes with what ------------------------------------------------------

def on_wheels(hull: dict) -> bool:
    return "axles" in hull


def fitting_tracks(catalog: dict, hull: dict) -> list[str]:
    """The tracks, or for a car the tyres, that go on a hull."""
    return [] if hull["fixed"] else [
        t for t, entry in catalog["tracks"].items() if entry.get("tyre", False) == on_wheels(hull)]


def fitting_turrets(catalog: dict, hull: dict) -> list[str]:
    """The turrets that go on a hull: those on its own list, if it has one, else those that its
    ring takes and that are on no other hull's list. A turret without a ring is a mount's shield."""
    if "turrets" in hull:
        return [t for t in catalog["turrets"] if t in hull["turrets"]]
    return [t for t, entry in catalog["turrets"].items() if not hulls_of(catalog, t)
            and (entry["ring"] == 0 if hull["fixed"] else 0 < entry["ring"] <= hull["max_ring"])
            and not (entry.get("sky") and "air" not in catalog)]


def hulls_of(catalog: dict, turret_id: str) -> list[str]:
    """The hulls that a turret belongs to; none if it goes wherever its ring fits."""
    return [h for h, entry in catalog["hulls"].items() if turret_id in entry.get("turrets", ())]


def fitting_engines(catalog: dict, hull: dict) -> list[str]:
    return [] if hull["fixed"] else [
        e for e, entry in catalog["engines"].items() if entry["size"] <= hull["max_engine"]]


def fitting_guns(catalog: dict, turret: dict) -> list[str]:
    return [g for g, entry in catalog["guns"].items()
            if entry["calibre"] <= turret["max_calibre"] and g in turret.get("guns", (g,))
            and ("in" not in entry or any(catalog["turrets"].get(t) is turret for t in entry["in"]))]


def thickest(catalog: dict, hull: dict | None) -> int:
    """The most mm any plate of a machine with this hull may have."""
    most = int(catalog["armour"]["max"])
    return most if hull is None else min(most, int(hull.get("max_plate", most)))


# -- one design --------------------------------------------------------------

def _name_list(ids: list) -> str:
    return ", ".join(ids)


def _lookup(table: dict, value: object) -> str | None:
    """The id in ``table`` that ``value`` names, ignoring case and outer spaces."""
    if not isinstance(value, str):
        return None
    wanted = value.strip().lower()
    for pid in table:
        if pid.lower() == wanted:
            return pid
    return None


def _plate(value: object, low: int, high: int) -> int | None:
    """A whole number of millimetres from ``low`` to ``high``, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not low <= value <= high or value != floor(value):
        return None
    return int(value)


def _box_mass(box: dict, slope: dict, plate: dict, density: float) -> float:
    """Armour on the six faces of a box; a sloped face is longer by 1/cos."""
    l, w, h = box["length"], box["width"], box["height"]
    area_mm = (plate["front"] * (w * h) / cos(slope["front"])
               + plate["rear"] * (w * h) / cos(slope["rear"])
               + 2 * plate["side"] * (l * h) / cos(slope["side"])
               + (plate["top"] + plate["bottom"]) * (l * w))
    return area_mm * 0.001 * density


def make_spec(catalog: dict, design: object) -> tuple[Spec | None, list[dict]]:
    """Build one design. Returns ``(spec, [])`` or ``(None, rejections)``; the
    rejection paths are relative to the design (``"gun"``, ``"armour.hull.front"``)."""
    rejs: list[dict] = []

    def reject(path: str, why: str) -> None:
        rejs.append({"path": path, "reason": why})

    if not isinstance(design, dict):
        return None, [{"path": "", "reason": "a design must be an object with name, hull, engine, "
                                              "tracks, turret, gun and armour"}]
    name = design.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
        reject("name", "must be text of 1 to 24 characters")
        name = ""
    name = name.strip()

    hulls, engines, tracks_t = catalog["hulls"], catalog["engines"], catalog["tracks"]
    turrets, guns, arm = catalog["turrets"], catalog["guns"], catalog["armour"]

    hull_id = _lookup(hulls, design.get("hull"))
    if hull_id is None:
        reject("hull", f"must be one of: {_name_list(list(hulls))}")
    hull = hulls[hull_id] if hull_id else None
    fixed = bool(hull and hull["fixed"])

    engine_id = tracks_id = None
    if hull is not None and not fixed:     # a mount's engine and tracks are ignored
        engine_id = _lookup(engines, design.get("engine"))
        if engine_id is None:
            reject("engine", f"must be one of: {_name_list(list(engines))}")
        elif engines[engine_id]["size"] > hull["max_engine"]:
            reject("engine", f"{engine_id} is too big for the {hull_id} hull; allowed: "
                             f"{_name_list(fitting_engines(catalog, hull))}")
            engine_id = None
        tracks_id = _lookup(tracks_t, design.get("tracks"))
        fits = fitting_tracks(catalog, hull)
        if tracks_id is None:
            reject("tracks", f"must be one of: {_name_list(fits)}")
        elif tracks_id not in fits:
            reject("tracks", f"{tracks_id} does not fit the {hull_id} hull, which runs on "
                             f"{'wheels' if on_wheels(hull) else 'tracks'}; allowed: {_name_list(fits)}")
            tracks_id = None

    turret_id = None
    wanted = design.get("turret")
    if fixed and wanted is None:
        turret_id = hull.get("turrets", ["shield"])[0]
    else:
        turret_id = _lookup(turrets, wanted)
        fits = [t for t in turrets if turrets[t]["ring"] > 0] if hull is None else fitting_turrets(catalog, hull)
        if turret_id is None:
            reject("turret", f"must be one of: {_name_list(fits)}")
        elif hull is None or turret_id in fits:
            pass
        elif fixed:
            reject("turret", f"a mount takes only: {_name_list(fits)}")
            turret_id = None
        elif "turrets" in hull:
            reject("turret", f"the {hull_id} hull takes only: {_name_list(fits)}")
            turret_id = None
        elif hulls_of(catalog, turret_id):
            reject("turret", f"{turret_id} is only for the {_name_list(hulls_of(catalog, turret_id))} hull; "
                             f"allowed: {_name_list(fits)}")
            turret_id = None
        elif turrets[turret_id]["ring"] == 0:
            reject("turret", f"{turret_id} is only for the mount; allowed: {_name_list(fits)}")
            turret_id = None
        else:
            reject("turret", f"{turret_id} is too big for the {hull_id} hull; allowed: {_name_list(fits)}")
            turret_id = None
    turret = turrets[turret_id] if turret_id else None

    gun_id = _lookup(guns, design.get("gun"))
    if gun_id is None:
        reject("gun", f"must be one of: {_name_list(list(guns))}")
    elif turret is not None and guns[gun_id]["calibre"] > turret["max_calibre"]:
        reject("gun", f"{gun_id} is too big for the {turret_id} turret (max {turret['max_calibre']} mm); "
                      f"allowed: {_name_list(fitting_guns(catalog, turret))}")
        gun_id = None
    elif turret is not None and gun_id not in fitting_guns(catalog, turret):
        reject("gun", f"{gun_id} does not go into the {turret_id}, which takes only: "
                      f"{_name_list(fitting_guns(catalog, turret))}")
        gun_id = None

    # armour: which faces the commander may set, and what the rest come to
    low, high, roof = int(arm["min"]), thickest(catalog, hull), int(arm["roof"])
    sent = design.get("armour")
    if sent is None:
        sent = {}
    if not isinstance(sent, dict):
        reject("armour", "must be {\"hull\": {...}, \"turret\": {...}} with front, side and rear in mm")
        sent = {}
    chosen: dict[str, dict] = {"hull": {}, "turret": {}}
    for part in sent:
        if part not in chosen:
            reject(f"armour.{part}" if isinstance(part, str) else "armour",
                   "only \"hull\" and \"turret\" take armour")
            continue
        faces = sent[part]
        if not isinstance(faces, dict):
            reject(f"armour.{part}", "must be {\"front\": mm, \"side\": mm, \"rear\": mm}")
            continue
        bare = fixed or bool(part == "turret" and turret and turret.get("shield"))
        allowed = ("front",) if bare and part == "turret" else () if fixed else CHOSEN
        for face in faces:
            if bare and face in FACES and face not in allowed:
                continue                   # a mount has no other plates: ignored
            path = f"armour.{part}.{face}" if isinstance(face, str) else f"armour.{part}"
            if face not in allowed:
                if face in FACES and not fixed:
                    reject(path, f"the {face} is fixed at {roof} mm; set only front, side and rear")
                elif fixed:
                    reject(path, "a mount takes armour only on armour.turret.front")
                else:
                    reject(path, "only front, side and rear can be set")
                continue
            mm = _plate(faces[face], low, high)
            if mm is None:
                reject(path, f"must be a whole number of mm from {low} to {high}"
                             + (f" on the {hull_id} hull" if high < arm["max"] else ""))
            else:
                chosen[part][face] = mm
    if rejs:
        return None, rejs

    plates = {"hull": {}, "turret": {}}
    for face in FACES:
        if fixed:
            plates["hull"][face] = low
        elif face in CHOSEN:
            plates["hull"][face] = chosen["hull"].get(face, low)
        else:
            plates["hull"][face] = roof
        if face in CHOSEN:
            thin = (fixed or turret.get("shield", False)) and face != "front"
            plates["turret"][face] = 0 if thin else chosen["turret"].get(face, low)
        else:
            plates["turret"][face] = 0 if fixed or turret.get("shield") or (turret["open"] and face == "top") else roof

    density = arm["density"]
    armour_kg = (_box_mass(hull, hull["slope"], plates["hull"], density)
                 + _box_mass(turret, turret["slope"], plates["turret"], density))
    gun = guns[gun_id]
    engine = engines[engine_id] if engine_id else None
    tracks = tracks_t[tracks_id] if tracks_id else None
    share = catalog["ammo_share"]
    rounds = int(hull["ammo"])
    ap = min(rounds, int(floor(rounds * gun.get("ap_share", share["ap"]) + 0.5)))
    ammo = {"ap": ap, "he": rounds - ap}

    mass = hull["mass"]
    cost = hull["cost"] + turret["cost"] + gun["cost"]
    for extra in (engine, tracks):
        if extra is not None:
            mass += extra["mass"]
            cost += extra["cost"]
    mass += turret["mass"] + gun["mass"] + armour_kg + rounds * gun["shell"] * 2
    cost = int(ceil(cost + armour_kg / 1000.0 * arm["cost_per_tonne"]))

    if mass > hull["max_mass"]:
        return None, [{"path": "armour", "reason": (
            f"the machine weighs {mass / 1000:.1f} t but the {hull_id} hull carries at most "
            f"{hull['max_mass'] / 1000:g} t; use thinner armour or lighter parts")}]

    l, w, h = hull["length"], hull["width"], hull["height"]
    k = mass / 12.0
    inertia = (k * (w * w + h * h), k * (l * l + h * h), k * (l * l + w * w))
    accepted = {
        "name": name, "hull": hull_id, "engine": engine_id, "tracks": tracks_id,
        "turret": turret_id, "gun": gun_id,
        "armour": {"hull": dict(plates["hull"]), "turret": dict(plates["turret"])},
    }
    spec = Spec(name=name, design=accepted, hull_id=hull_id, hull=hull, engine=engine,
                tracks=tracks, turret=turret, gun=gun,
                armour={"hull": dict(plates["hull"]), "turret": dict(plates["turret"])},
                mass=mass, inertia=inertia, cost=cost, ammo=ammo)
    return spec, []


def is_squad(catalog: dict, design: object) -> bool:
    """Whether a design asks for infantry, and the catalog has any: its hull is
    "squad", ignoring case and outer spaces."""
    if not (isinstance(catalog.get("squads"), dict) and isinstance(design, dict)):
        return False
    hull = design.get("hull")
    return isinstance(hull, str) and hull.strip().lower() == "squad"


def make_squad(catalog: dict, design: object) -> tuple[SquadSpec | None, list[dict]]:
    """Build one design of infantry, ``{"name", "hull": "squad", "weapon"}``;
    anything else sent is ignored. As ``make_spec``: ``(spec, [])`` or
    ``(None, rejections)``."""
    rejs: list[dict] = []
    if not isinstance(design, dict):
        return None, [{"path": "", "reason": "a design must be an object with name, hull and weapon"}]
    name = design.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
        rejs.append({"path": "name", "reason": "must be text of 1 to 24 characters"})
        name = ""
    hull = design.get("hull")
    if not (isinstance(hull, str) and hull.strip().lower() == "squad"):
        rejs.append({"path": "hull", "reason": "must be \"squad\" for infantry"})
    squads = catalog.get("squads")
    weapons = squads["weapons"] if isinstance(squads, dict) else {}
    weapon_id = _lookup(weapons, design.get("weapon"))
    if weapon_id is None:
        rejs.append({"path": "weapon", "reason": f"must be one of: {_name_list(list(weapons))}"})
    if rejs:
        return None, rejs
    name = name.strip()
    kind = weapons[weapon_id]
    accepted = {"name": name, "hull": "squad", "weapon": weapon_id}
    return SquadSpec(name=name, design=accepted, weapon=weapon_id, kind=kind,
                     cost=int(ceil(kind["cost"]))), []


def is_boat(catalog: dict, design: object) -> bool:
    """Whether a design asks for a boat, and the catalog has any."""
    hid = _lookup(catalog["hulls"], design.get("hull")) if isinstance(design, dict) else None
    return "sea" in catalog and hid is not None and "boat" in catalog["hulls"][hid]


def boat_turrets(catalog: dict, hull: dict, flak: bool = True) -> tuple[list[str], list[str]]:
    """The turrets a boat takes on its first place, and those for its second; without ``flak`` no anti-aircraft gun there.
    None of either on a boat that is as it is."""
    if len(hull["boat"]["mounts"]) <= 1:
        return [], []
    tanks = [tid for tid, turret in catalog["turrets"].items()
             if 0 < turret["ring"] <= hull["max_ring"] and not turret.get("sky") and not hulls_of(catalog, tid)]
    return tanks, tanks + [tid for tid, turret in catalog["turrets"].items() if flak and turret.get("sky")]


def make_boat(catalog: dict, design: dict) -> tuple[Spec | None, list[dict]]:
    """Build one boat (contracts 15.4). As ``make_spec``."""
    rejs: list[dict] = []
    name = design.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
        rejs.append({"path": "name", "reason": "must be text of 1 to 24 characters"})
        name = ""
    hull_id = _lookup(catalog["hulls"], design["hull"])
    hull = catalog["hulls"][hull_id]
    boat, density = hull["boat"], catalog["armour"]["density"]
    tanks, astern = boat_turrets(catalog, hull)
    sky = [tid for tid, turret in catalog["turrets"].items() if turret.get("sky")]

    def gun_on(sent: object, path: str, allowed: list[str]) -> tuple[str, str] | None:
        tid = _lookup(catalog["turrets"], sent.get("turret")) if isinstance(sent, dict) else None
        if tid not in allowed:
            rejs.append({"path": f"{path}turret", "reason": f"must be one of: {_name_list(allowed)}"})
            return None
        fits = fitting_guns(catalog, catalog["turrets"][tid])
        gid = _lookup(catalog["guns"], sent.get("gun"))
        if gid not in fits:
            rejs.append({"path": f"{path}gun", "reason": f"must be one of: {_name_list(fits)}"})
            return None
        return tid, gid
    armour = design.get("armour") if isinstance(design.get("armour"), dict) else {}
    plates: dict[str, dict] = {}
    if len(boat["mounts"]) <= 1:                        # a boat that is as it is
        main, aft = (sky[0], fitting_guns(catalog, catalog["turrets"][sky[0]])[0]), None
        armour = {}
    else:
        main, aft = gun_on(design, "", tanks), None
        if design.get("aft") is not None:
            aft = gun_on(design["aft"], "aft.", astern)
    for part, low, high in (("hull", int(boat["min_plate"]), int(hull["max_plate"])),
                            ("turret", int(catalog["armour"]["min"]), int(catalog["armour"]["max"]))):
        sent = armour.get(part) if isinstance(armour.get(part), dict) else {}
        plates[part] = {}
        for face in CHOSEN:
            mm = _plate(sent.get(face, low), low, high)
            if mm is None:
                rejs.append({"path": f"armour.{part}.{face}", "reason": f"must be a whole number of mm from {low} to {high} on the {hull_id}"})
                mm = low
            plates[part][face] = mm
    if rejs:
        return None, rejs
    plates["hull"].update(top=int(boat["deck"]), bottom=int(boat["deck"]))

    def built(pair: tuple[str, str], mount: dict) -> dict:
        """A turret as it stands on its place, its gun, plates and rounds."""
        turret, gun = catalog["turrets"][pair[0]], catalog["guns"][pair[1]]
        shield, roof = bool(turret.get("shield")), int(catalog["armour"]["roof"])
        own = {face: 0 if shield and face != "front" else plates["turret"][face] for face in CHOSEN}
        own.update(top=0 if shield or turret["open"] else roof, bottom=0 if shield else roof)
        rounds = int(hull["ammo"]) if turret.get("sky") else int(hull["ammo"]) // 2
        ap = min(rounds, int(floor(rounds * gun.get("ap_share", catalog["ammo_share"]["he"]) + 0.5)))     # mostly high explosive
        return {"turret": {**turret, "arc": min(turret["arc"], mount["arc"])}, "gun": gun, "armour": own, "ammo": {"ap": ap, "he": rounds - ap}}
    guns = [built(main, boat["mounts"][0])] + ([built(aft, boat["mounts"][1])] if aft else []) if boat["mounts"] else [_unarmed(catalog, main)]
    steel, cost = _box_mass(hull, hull["slope"], plates["hull"], density), hull["cost"]
    mass = hull["mass"]
    for entry in guns:
        steel += _box_mass(entry["turret"], entry["turret"]["slope"], entry["armour"], density)
        mass += entry["turret"]["mass"] + entry["gun"]["mass"]
        cost += entry["turret"]["cost"] + entry["gun"]["cost"]
    mass += steel
    cost = int(ceil(cost + steel / 1000.0 * boat["cost_per_tonne"]))
    if mass > hull["max_mass"]:
        return None, [{"path": "armour", "reason": f"the boat weighs {mass / 1000:.1f} t but carries at most {hull['max_mass'] / 1000:g} t"}]
    l, w, h, k = hull["length"], hull["width"], hull["height"], mass / 12.0
    accepted = {"name": name.strip(), "hull": hull_id, "turret": main[0], "gun": main[1]}
    if aft:
        accepted["aft"] = {"turret": aft[0], "gun": aft[1]}
    accepted["armour"] = {part: {face: plates[part][face] for face in CHOSEN} for part in ("hull", "turret")}
    first = guns[0]
    return Spec(name=name.strip(), design=accepted, hull_id=hull_id, hull=hull, engine={"power": 0.0, "fire": 0.6}, tracks=None,
                turret=first["turret"], gun=first["gun"],
                armour={"hull": dict(plates["hull"]), "turret": first["armour"],
                        "bridge": {**{face: plates["hull"]["side"] for face in CHOSEN}, "top": int(boat["deck"]), "bottom": int(boat["deck"])}},
                mass=mass, inertia=(k * (w * w + h * h), k * (l * l + h * h), k * (l * l + w * w)), cost=cost, ammo=first["ammo"],
                aft=guns[1] if aft else None), []


def _unarmed(catalog: dict, like: tuple[str, str]) -> dict:
    """What stands for the turret and the gun of a boat without any: the rest of the game asks every machine for them."""
    turret, gun = catalog["turrets"][like[0]], catalog["guns"][like[1]]
    turret = {**{key: value for key, value in turret.items() if key not in ("sky", "shield")}, "mass": 0, "cost": 0, "length": 0.4, "width": 0.4,
              "height": 0.2, "eye": 0.0, "open": False, "inside": {"breech": turret["inside"]["breech"]}}
    return {"turret": turret, "gun": {**gun, "mass": 0, "cost": 0, "length": 0.1, "pen": 0.1, "he": {**gun["he"], "pen": 0.1}},
            "armour": {**{face: 0 for face in CHOSEN}, "top": 0, "bottom": 0}, "ammo": {"ap": 0, "he": 0}}


def _carried(catalog: dict, spec: Spec | SquadSpec, boat: Spec) -> bool:
    """Whether a boat can take a unit aboard."""
    room, rule = boat.hull["boat"].get("hold"), catalog["sea"].get("landing")
    if room is None or rule is None or is_afloat(spec):
        return False
    if isinstance(spec, SquadSpec):
        return "crewed" not in spec.kind                    # no room for a weapon in pieces (17.1)
    return bool(spec.wheels) and spec.mass <= rule["carries"] and spec.hull["length"] <= room["to"] - room["from"] \
        and spec.hull["width"] + 2 * spec.tracks["width"] <= room["wide"]


def _aboard(catalog: dict, kept: list, rejs: list[dict]) -> dict[int, int]:
    """Who of the force starts aboard which boat, by their numbers in ``kept``; those who asked and cannot start on land."""
    taken: dict[int, int] = {}
    for k, (i, spec, at) in enumerate(kept):
        if not isinstance(at, str) or at.strip().lower() != "aboard":
            continue
        n = next((n for n, (_, boat, _) in enumerate(kept) if is_afloat(boat) and n not in taken.values() and _carried(catalog, spec, boat)), None)
        if n is None:
            rejs.append({"path": f"force[{i}].at", "reason": "no boat of yours has room for it; it starts on land"})
            kept[k] = (i, spec, None)
        else:
            taken[k] = n
    return taken


def is_plane(catalog: dict, design: object) -> bool:
    """Whether a design asks for a plane, and the catalog has any."""
    return "air" in catalog and isinstance(design, dict) and _lookup(catalog["air"]["planes"], design.get("hull")) is not None


def make_plane(catalog: dict, design: dict) -> tuple[PlaneSpec | None, list[dict]]:
    """Build one plane, ``{"name", "hull", "stores"}``. As ``make_spec``."""
    rejs: list[dict] = []
    name = design.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
        rejs.append({"path": "name", "reason": "must be text of 1 to 24 characters"})
        name = ""
    kind_id = _lookup(catalog["air"]["planes"], design["hull"])
    kind = catalog["air"]["planes"][kind_id]
    stores, sent = next(iter(kind["stores"]), None), design.get("stores")
    if kind["stores"] and sent is not None:
        stores = _lookup(kind["stores"], sent)
        if stores is None:
            rejs.append({"path": "stores", "reason": f"must be one of: {_name_list(list(kind['stores']))}"})
    if rejs:
        return None, rejs
    accepted = {"name": name.strip(), "hull": kind_id, **({"stores": stores} if stores else {})}
    return PlaneSpec(name=name.strip(), design=accepted, kind_id=kind_id, kind=kind, stores=stores, cost=int(ceil(kind["cost"]))), []


# -- placing machines --------------------------------------------------------

def footprint(spec: Spec) -> float:
    """The radius of the circle a machine is treated as when it is put down."""
    return length2(spec.hull["length"] / 2, spec.hull["width"] / 2)


def _zone(arena: Arena, side: str, ahead: float = 0.0) -> tuple[float, float]:
    """A side's zone, reaching ``ahead`` metres further to the front."""
    lo, hi = arena.zones[side]
    return (lo, hi + ahead) if side == "a" else (lo - ahead, hi)


def _house_clear(arena: Arena, x: float, y: float, r: float) -> bool:
    for house in arena.houses:
        s, c = sin_cos(house["heading"])
        dx, dy = x - house["x"], y - house["y"]
        lx, ly = dx * c + dy * s, -dx * s + dy * c
        hw, hd = house["w"] / 2, house["d"] / 2
        nx = max(-hw, min(hw, lx))
        ny = max(-hd, min(hd, ly))
        gx, gy = lx - nx, ly - ny
        reach = r + GAP
        if gx * gx + gy * gy < reach * reach:
            return False
    return True


def _works_clear(arena: Arena, x: float, y: float, r: float) -> bool:
    """Nobody starts on field works."""
    for work in arena.works:
        if length2(x - work["x"], y - work["y"]) > 40 + r:
            continue
        reach = length2(work["size"][0], work["size"][1]) / 2 + r
        if any(length2(x - px, y - py) < reach for px, py, _ in work["parts"]):
            return False
    return True


def _in_pit(catalog: dict, arena: Arena, side: str, r: float, want: tuple, taken: list) -> tuple | None:
    """The nearest free gun pit to where a gun was to stand, as (x, y, heading), if one is near."""
    found = []
    for work in works.pits(arena, side):
        far = length2(work["x"] - want[0], work["y"] - want[1])
        if far <= catalog["works"]["use"]["gun"] \
                and not any(length2(work["x"] - tx, work["y"] - ty) < r + tr + GAP for tx, ty, tr in taken):
            found.append((far, work["x"], work["y"], work["heading"]))
    return min(found)[1:] if found else None


def _spot_ok(arena: Arena, side: str, r: float, x: float, y: float, taken: list,
             ahead: float = 0.0, stand: float = STAND) -> bool:
    lo, hi = _zone(arena, side, ahead)
    lo, hi = max(lo, r + 4.0), min(hi, arena.size - r - 4.0)
    if not (lo <= x <= hi and r + 4.0 <= y <= arena.size - r - 4.0):
        return False
    n = arena.normal(x, y)
    if length2(n[0], n[1]) > stand * n[2]:
        return False
    if arena.sea is not None and arena.height(x, y) < arena.sea["level"] + 0.3:
        return False
    for ox, oy, orad in taken:
        reach = r + orad + GAP
        if (x - ox) * (x - ox) + (y - oy) * (y - oy) < reach * reach:
            return False
    return _house_clear(arena, x, y, r) and _works_clear(arena, x, y, r)


def free_spot(arena: Arena, side: str, r: float, x: float, y: float, taken: list,
              ahead: float = 0.0, stand: float = STAND) -> tuple[float, float] | None:
    """The nearest spot to (x, y) in the side's zone where a machine of radius
    ``r`` clears the others (``taken`` is ``[(x, y, radius)]``), the houses and
    ground steeper than ``stand``. The zone reaches ``ahead`` metres further to the
    front. Searches rings 2 m apart, in a fixed order."""
    if _spot_ok(arena, side, r, x, y, taken, ahead, stand):
        return x, y
    for k in range(1, 151):
        count = max(8, 6 * k)
        for i in range(count):
            s, c = sin_cos(TAU * i / count)
            px, py = x + 2.0 * k * c, y + 2.0 * k * s
            if _spot_ok(arena, side, r, px, py, taken, ahead, stand):
                return px, py
    return None


def water_spot(arena: Arena, side: str, spec: Spec, x: float, y: float, taken: list) -> tuple[float, float] | None:
    """The nearest spot to (x, y) in the side's zone where a boat floats clear of the others."""
    from .water import floats
    lo, hi = arena.zones[side]
    r, need, found = footprint(spec), spec.hull["boat"]["draught"] + 0.8, None
    for i in range(int((hi - lo) / 8) + 1):
        for j in range(int(arena.size / 8) + 1):
            px, py = lo + 8.0 * i, 8.0 * j
            far = length2(px - x, py - y)
            if (found is None or far < found[0]) and lo + r <= px <= hi - r and r + 8 <= py <= arena.size - r - 8 \
                    and floats(arena, px, py, r, need) and all(length2(px - a, py - b) > r + c + 3 for a, b, c in taken):
                found = (far, px, py)
    return None if found is None else found[1:]


def sea_line(arena: Arena, side: str, k: int) -> tuple[float, float]:
    """Where a side's boat number ``k`` lies when nobody says where: at the front of its zone, in the middle of the sea."""
    lo, hi = arena.zones[side]
    out = 60.0 + 45.0 * k
    return (hi - 40.0 if side == "a" else lo + 40.0), out if arena.sea["side"] == "south" else arena.size - out


def heading_for(side: str) -> float:
    """Machines face the enemy's side: a to the east, b to the west."""
    return 0.0 if side == "a" else PI


def start_spots(arena: Arena, side: str, count: int) -> list[tuple[float, float]]:
    """A line of ``count`` spots in the side's zone, spread north to south about
    the middle of the arena, a little staggered. Not yet checked for the ground."""
    lo, hi = arena.zones[side]
    return _line_spots(arena, side, count, hi - 60.0 if side == "a" else lo + 60.0)


def squad_spots(arena: Arena, side: str, count: int, ahead: float) -> list[tuple[float, float]]:
    """The same for infantry: near the front of the zone that reaches ``ahead``
    metres further, 15 m behind its edge."""
    lo, hi = _zone(arena, side, ahead)
    return _line_spots(arena, side, count, hi - 15.0 if side == "a" else lo + 15.0)


def _line_spots(arena: Arena, side: str, count: int, line: float) -> list[tuple[float, float]]:
    mid = arena.size / 2
    gap = min(70.0, 640.0 / max(count, 1))
    out = []
    for i in range(count):
        y = mid + (i - (count - 1) / 2) * gap
        stagger = 12.0 if i % 2 else -12.0
        out.append((line + (stagger if side == "b" else -stagger), y))
    return out


# -- a whole force -----------------------------------------------------------

def _default_force(catalog: dict, arena: Arena, side: str, why: str, raw: object,
                   rejections: list[dict]) -> Force:
    base = catalog["default_force"]
    force = _build(catalog, arena, side, base, raw, rejections, allow_default=False)
    names = []
    for m in force.machines:
        if m["design"] not in names:
            names.append(m["design"])
    force.rejections.append({"path": "force", "reason": f"{why} Your side plays the standard force: "
                                                       f"{len(force.machines)} x {', '.join(names)}."})
    return force


def _safe_raw(raw: object) -> object:
    """A JSON copy of what was sent, or None if it does not survive that."""
    try:
        return json.loads(json.dumps(raw))
    except Exception:
        return None


def few(rejections: list[dict]) -> list[dict]:
    """At most ``REJECTIONS_MAX``, each short enough to send back to a model. The
    last stays, because it says when the standard force plays."""
    out = [{"path": r["path"][:80], "reason": r["reason"][:400]} for r in rejections]
    if len(out) > REJECTIONS_MAX:
        cut = len(out) - REJECTIONS_MAX + 1
        out[REJECTIONS_MAX - 2:-1] = [{"path": "", "reason": f"and {cut} more like these"}]
    return out


def check_force(catalog: dict, arena: Arena, side: str, raw: object) -> Force:
    """Check what a commander sent. Never raises, never changes ``raw``."""
    try:
        force = _build(catalog, arena, side, raw, raw, [], allow_default=True)
        force.rejections = few(force.rejections)
        return force
    except Exception as exc:        # a bug here must not cost a side its battle
        try:
            return _default_force(catalog, arena, side, f"The build could not be read ({type(exc).__name__}).",
                                  raw, [])
        except Exception:
            return Force(side=side, specs={}, machines=[], rejections=[
                {"path": "", "reason": "The build could not be read."}], plan="", raw=None)


def _at_spot(arena: Arena, side: str, at: object, path: str, rejs: list[dict],
             ahead: float = 0.0) -> tuple[float, float] | None:
    """Where a machine asked to go, or None for the start line. A rejection is
    added when what was sent could not be used, or lies outside the zone (which
    reaches ``ahead`` metres further for infantry) and was moved to its edge."""
    zone = _zone(arena, side, ahead)
    where = f"x from {zone[0]:.0f} to {zone[1]:.0f}"
    if at is None or (isinstance(at, str) and at.strip().lower() == "start"):
        return None
    x = y = None
    if isinstance(at, str):
        place = arena.place(at)
        if place is None:
            names = ", ".join(p["name"] for p in arena.places[:6])
            rejs.append({"path": path, "reason": f"unknown place '{at[:30]}'; use \"start\", [x, y] or a place "
                                                  f"such as {names}; put at the start line instead"})
            return None
        x, y = place["x"], place["y"]
    elif isinstance(at, (list, tuple)) and len(at) == 2 and all(
            _is_number(v) and -1e9 < v < 1e9 for v in at):
        x, y = float(at[0]), float(at[1])
    else:
        rejs.append({"path": path, "reason": "must be \"start\", a place name or [x, y]; "
                                              "put at the start line instead"})
        return None
    if not (zone[0] <= x <= zone[1] and 0.0 <= y <= arena.size):
        rejs.append({"path": path, "reason": f"({x:.0f}, {y:.0f}) is outside your zone ({where}, y from 0 to "
                                              f"{arena.size:.0f}); put as near to it as your zone allows"})
        x, y = max(zone[0], min(zone[1], x)), max(0.0, min(arena.size, y))
    return x, y


def _build(catalog: dict, arena: Arena, side: str, data: object, raw: object,
           rejs: list[dict], allow_default: bool) -> Force:
    data_ok = isinstance(data, dict)
    designs_in = data.get("designs") if data_ok else None
    force_in = data.get("force") if data_ok else None
    plan = data.get("plan") if data_ok else ""
    plan = plan.strip()[:PLAN_MAX] if isinstance(plan, str) else ""
    if not data_ok:
        rejs.append({"path": "", "reason": "the build must be an object with designs, force and plan"})

    specs: dict[str, Spec | SquadSpec] = {}
    bad_designs: list[str] = []
    if isinstance(designs_in, list):
        limit = int(catalog["max_designs"])
        if len(designs_in) > limit:
            rejs.append({"path": "designs", "reason": f"at most {limit} designs; the rest are dropped"})
        for i, design in enumerate(designs_in[:limit]):
            make = make_squad if is_squad(catalog, design) else make_plane if is_plane(catalog, design) \
                else make_boat if is_boat(catalog, design) else make_spec
            spec, found = make(catalog, design)
            for rej in found:
                rejs.append({"path": f"designs[{i}]" + ("." + rej["path"] if rej["path"] else ""),
                             "reason": rej["reason"]})
            label = design.get("name") if isinstance(design, dict) else None
            label = label.strip().lower() if isinstance(label, str) else None
            if spec is None:
                if label:
                    bad_designs.append(label)
                continue
            if any(k.lower() == spec.name.lower() for k in specs):
                rejs.append({"path": f"designs[{i}].name", "reason": f"'{spec.name}' is already used; "
                                                                      "names must differ, ignoring case"})
                continue
            specs[spec.name] = spec
    elif data_ok:
        rejs.append({"path": "designs", "reason": "must be a list of 1 to "
                                                   f"{catalog['max_designs']} designs"})

    squadded = isinstance(designs_in, list) and any(is_squad(catalog, d) for d in designs_in)
    unit = "unit" if squadded or isinstance(designs_in, list) and any(is_plane(catalog, d) for d in designs_in) else "machine"                  # what a force is made of, in the words said
    homes: dict[int, dict] = {}                             # by entry, its company in a larger battle (16.2)
    entries: list[tuple[int, Spec | SquadSpec, object]] = []
    if isinstance(force_in, list):
        for i, entry in enumerate(force_in):
            if isinstance(entry, str):
                entry = {"design": entry}
            if not isinstance(entry, dict):
                rejs.append({"path": f"force[{i}]", "reason": "must be {\"design\": name, \"at\": place}"})
                continue
            wanted = entry.get("design")
            key = wanted.strip().lower() if isinstance(wanted, str) else None
            spec = next((s for s in specs.values() if s.name.lower() == key), None)
            if spec is None:
                if key in bad_designs:
                    why = f"design '{wanted.strip()[:24]}' was rejected, so this {unit} is dropped"
                else:
                    have = ", ".join(specs) or "none valid"
                    why = f"no design with that name; use one of: {have}"
                rejs.append({"path": f"force[{i}].design", "reason": why})
                continue
            if "companies" in catalog:
                number, most = entry.get("company", 1), int(catalog["companies"])
                if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= most:
                    rejs.append({"path": f"force[{i}].company", "reason": f"must be a whole number from 1 to {most}; put in company 1"})
                    number = 1
                homes[i] = {"company": number}
            count = entry.get("count", 1)
            if isinstance(count, bool) or not isinstance(count, (int, float)) or not count >= 1:
                rejs.append({"path": f"force[{i}].count", "reason": "must be a whole number, 1 or more; taken as 1"})
                count = 1
            count = int(min(count, catalog["max_machines"] + 1))      # one too many is enough to be told
            entries += [(i, spec, entry.get("at"))] * count
    elif data_ok:
        rejs.append({"path": "force", "reason": "must be a list of machines, each {\"design\": name, \"at\": place}"})

    kept: list[tuple[int, Spec | SquadSpec | PlaneSpec, object]] = []
    spent = 0
    cap, budget = int(catalog["max_machines"]), int(catalog["budget"])
    for i, spec, at in entries:
        if len(kept) >= cap:
            rejs.append({"path": f"force[{i}]", "reason": f"at most {cap} {unit}s; this and the rest are dropped"})
            break
        if spent + spec.cost > budget:
            rejs.append({"path": f"force[{i}]", "reason": f"over the budget of {budget} (this {unit} costs "
                                                          f"{spec.cost}, {budget - spent} left); this and the rest are dropped"})
            break
        spent += spec.cost
        kept.append((i, spec, at))

    if not any(not isinstance(spec, PlaneSpec) and not is_afloat(spec) for _, spec, _ in kept):       # planes and boats alone have lost before they start
        if allow_default:
            return _default_force(catalog, arena, side, "Boats and planes alone cannot win: nothing for the land was left."
                                  if kept else f"No valid {unit}s were left.", raw, rejs)
        raise ValueError("the default force has no machines")

    infantry = catalog["squads"] if squadded else {}
    ahead = float(infantry.get("ahead", 0.0))
    wants: list[tuple[float, float] | None] = []
    order, kept = kept, [entry for entry in kept if not isinstance(entry[1], PlaneSpec)]
    loads = _aboard(catalog, kept, rejs) if "sea" in catalog and arena.sea is not None else {}
    if loads:                                               # (some may have been told that they start on land)
        rest = iter(kept)
        order = [entry if isinstance(entry[1], PlaneSpec) else next(rest) for entry in order]
    for i in dict.fromkeys(i for i, _, _ in kept):          # each entry's machines in a row about its spot
        group = [at for n, _, at in kept if n == i]
        foot = isinstance(next(spec for n, spec, _ in kept if n == i), SquadSpec)
        spot = _at_spot(arena, side, group[0], f"force[{i}].at", rejs, ahead if foot else 0.0) if not any(kept[k][0] == i for k in loads) else None
        wants += [spot and (spot[0], spot[1] + (k - (len(group) - 1) / 2) * APART) for k in range(len(group))]
    boats = 0
    for k, want in enumerate(wants):
        if want is None and is_afloat(kept[k][1]):
            wants[k], boats = sea_line(arena, side, boats), boats + 1
    for foot in (False, True):                              # machines and squads each have a start line
        starts = [k for k, want in enumerate(wants)
                  if want is None and k not in loads and isinstance(kept[k][1], SquadSpec) == foot]
        lines = squad_spots(arena, side, len(starts), ahead) if foot else start_spots(arena, side, len(starts))
        for n, k in enumerate(starts):
            wants[k] = lines[n]
    taken: list[tuple[float, float, float]] = []
    machines, squads, planes = [], [], []
    placed: dict[int, dict] = {}                            # by number in ``kept``
    wants = iter(enumerate(wants))
    for i, spec, at in order:
        if isinstance(spec, PlaneSpec):
            planes.append({**_plane_entry(arena, side, spec, at, f"force[{i}].at", rejs, len(machines) + len(squads) + len(planes)),
                           **homes.get(i, {})})
            continue
        k, want = next(wants)
        foot = isinstance(spec, SquadSpec)
        if k in loads:                                      # where that is, is said below
            placed[k] = {"id": f"{side}{len(machines) + len(squads) + len(planes) + 1}", "design": spec.name}
            (squads if foot else machines).append(placed[k])
            continue
        r = float(infantry["room"]) if foot else footprint(spec)
        if is_afloat(spec):
            pit, spot = None, water_spot(arena, side, spec, want[0], want[1], taken) if arena.sea is not None else None
            if spot is None:
                rejs.append({"path": f"force[{i}]", "reason": "no free water in your zone for this boat; dropped"})
                continue
            taken.append((spot[0], spot[1], r))
            placed[k] = {"id": f"{side}{len(machines) + len(squads) + len(planes) + 1}", "design": spec.name,
                         "x": round(spot[0], 2), "y": round(spot[1], 2), "heading": heading_for(side)}
            machines.append(placed[k])
            continue
        pit = _in_pit(catalog, arena, side, r, want, taken) if arena.works and "works" in catalog and not foot and spec.fixed \
            else None
        spot = pit[:2] if pit is not None else free_spot(arena, side, r, want[0], want[1], taken, *((ahead, infantry["move"]["route"]["steep"])
                                                                   if foot else ()))
        if spot is None:
            rejs.append({"path": f"force[{i}]", "reason": f"no free ground in your zone for this {unit}; dropped"})
            continue
        taken.append((spot[0], spot[1], r))
        (squads if foot else machines).append({
            "id": f"{side}{len(machines) + len(squads) + len(planes) + 1}", "design": spec.name,
            "x": round(spot[0], 2), "y": round(spot[1], 2),
            "heading": heading_for(side) if pit is None else pit[2], **homes.get(i, {})})
    for k, n in loads.items():
        if n in placed:
            placed[k].update({key: placed[n][key] for key in ("x", "y", "heading")}, aboard=placed[n]["id"])
        else:                                               # its boat found no water
            rejs.append({"path": f"force[{kept[k][0]}]", "reason": "its boat found no free water, and it stays at home with it"})
            machines, squads = [m for m in machines if m is not placed[k]], [q for q in squads if q is not placed[k]]
    if not squads and all(is_afloat(specs[m["design"]]) for m in machines):
        if allow_default:
            return _default_force(catalog, arena, side, f"No {unit} could be placed.", raw, rejs)
        raise ValueError("the default force could not be placed")
    return Force(side=side, specs={n: s for n, s in specs.items() if isinstance(s, Spec)}, machines=machines,
                 rejections=rejs, plan=plan, raw=_safe_raw(raw),
                 squad_specs={n: s for n, s in specs.items() if isinstance(s, SquadSpec)}, squads=squads,
                 plane_specs={n: s for n, s in specs.items() if isinstance(s, PlaneSpec)}, planes=planes)


def is_afloat(spec: object) -> bool:
    """Whether a spec is a boat's."""
    return isinstance(spec, Spec) and "boat" in spec.hull


def _plane_entry(arena: Arena, side: str, spec: PlaneSpec, at: object, path: str, rejs: list[dict], before: int) -> dict:
    """Where a plane comes in: over its own edge, as far north as was asked for, else level with the hill."""
    y = None
    if isinstance(at, str) and at.strip().lower() != "start":
        place = arena.place(at)
        if place is None:
            rejs.append({"path": path, "reason": f"unknown place '{at[:30]}'; it comes in level with the hill"})
        else:
            y = place["y"]
    elif isinstance(at, (list, tuple)) and len(at) == 2 and all(_is_number(v) and -1e9 < v < 1e9 for v in at):
        y = float(at[1])
    y = arena.hill["y"] if y is None else max(60.0, min(arena.size - 60.0, y))
    return {"id": f"{side}{before + 1}", "design": spec.name, "x": 0.0 if side == "a" else arena.size, "y": round(y, 2),
            "heading": heading_for(side)}
