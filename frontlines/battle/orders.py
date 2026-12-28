"""Orders to machines, checked (docs/battle-contracts.md section 7.1), and the
JSON schemas a model's builds and orders are held to.

``check_orders`` never raises. An accepted order is
``{"action", "fire", "speed"}`` with ``"to"`` and ``"face"`` as ``[x, y]``,
``"place"`` (the name ``to`` was given by) and ``"target"`` where they apply.
"""

from __future__ import annotations

from math import isfinite

from . import works
from .model import FIGHTING, Arena, World
from .parts import (boat_turrets, few, fitting_engines, fitting_guns, fitting_tracks, fitting_turrets, load_catalog,
                    thickest, without_sea)

ACTIONS = ("move", "attack", "hold", "cover", "retreat", "scout")
FIRE = ("free", "return", "hold")
SPEED = ("full", "careful")
AIR_ACTIONS = ("strike", "patrol")      # of planes (section 14.5), which do nothing else but ``hold``
SEA_ACTIONS = ("land",)                 # of boats that have somebody aboard (section 15.11)
MAX_ORDERS = 16             # and as many again for each company more (16.2)
PLAN_MAX = 300              # characters; longer plans are cut when read


def check_orders(world: World, side: str, raw: object) -> tuple[dict, list[dict]]:
    """``(unit id -> order, rejections)``. A unit named twice follows the last."""
    accepted: dict[str, dict] = {}
    rejections: list[dict] = []

    def reject(path: str, why: str) -> None:
        rejections.append({"path": path, "reason": why})

    if not isinstance(raw, dict):
        reject("", "must be an object with \"orders\" and \"plan\"")
        return accepted, few(rejections)
    orders = raw.get("orders")
    if not isinstance(orders, list):
        reject("orders", "must be a list of orders")
        return accepted, few(rejections)
    most = MAX_ORDERS * world.catalog.get("companies", 1)
    if len(orders) > most:
        reject("orders", f"at most {most} orders; the rest are dropped")
    for i, entry in enumerate(orders[:most]):
        path = f"orders[{i}]"
        if not isinstance(entry, dict):
            reject(path, "must be an object with \"units\" and \"action\"")
            continue
        units = _units(world, side, entry.get("units", entry.get("unit")), path, reject)
        if not units:
            continue
        order = _order(world, side, entry, path, reject)
        if order is None:
            continue
        for uid in units:
            if uid in world.machines and world.spec(world.machines[uid]).fixed and (
                    order["action"] not in ("hold", "attack") or "to" in order):
                reject(f"{path}.units", f"{uid} is a fixed gun: it can only hold, or attack a target")
                continue
            if order["action"] == "scout" and uid in world.squads and world.squads[uid].team is not None:
                reject(f"{path}.units", f"{uid} is a team with a heavy weapon: it cannot scout")
                continue
            flies = uid in world.planes
            if flies != (order["action"] in AIR_ACTIONS) and order["action"] != "hold":
                reject(f"{path}.units", f"{uid} is a plane: it can only strike, patrol or hold (stay away)" if flies
                       else f"{uid} is no plane: only planes strike and patrol")
                continue
            if flies and order["action"] == "strike" and world.unit_spec(uid).kind["gun"] is None:
                reject(f"{path}.units", f"{uid} has nothing to strike with: it can only patrol or hold")
                continue
            if order["action"] == "land" and (uid not in world.boats or world.boats[uid].cargo is None or world.boats[uid].cargo.status != FIGHTING):
                reject(f"{path}.units", f"{uid} has nobody aboard to land")
                continue
            accepted[uid] = {k: list(v) if isinstance(v, list) else v for k, v in order.items()}
    return accepted, few(rejections)


def _word(value: object) -> str | None:
    return value.strip().lower() if isinstance(value, str) else None


def _number(uid: str) -> int:
    return int(uid[1:]) if uid[1:].isdigit() else 0


def _units(world: World, side: str, named: object, path: str, reject) -> list[str]:
    own = [m.id for m in world.fighting(side)]
    mine = [s.id for s in world.squads_of(side)]
    aboard = {uid: u for uid, u in world.aboard.items() if u.side == side} if world.boats else {}
    if aboard:
        mine += [uid for uid, u in aboard.items() if u.status == FIGHTING]
    squads = any(u.side == side for u in (*world.squads.values(), *world.planes.values()))
    if world.planes:
        mine += [p.id for p in world.planes.values() if p.side == side and p.status == FIGHTING]
    if mine:
        own = sorted(own + mine, key=_number)          # the ids are one series
    word = "units" if squads else "machines"
    if _word(named) == "all" or named == ["all"]:
        return [uid for uid in own if uid not in world.planes]         # planes have orders of their own
    if isinstance(named, str):
        named = [named]
    if not isinstance(named, list) or not named:
        reject(f"{path}.units", f"must be a list of your {word}: {', '.join(own)}")
        return []
    units = []
    for name in named[:32]:
        uid = _word(name)
        machine = (world.machines.get(uid) or world.squads.get(uid) or world.planes.get(uid) or aboard.get(uid)) if uid else None
        if machine is None or machine.side != side:
            shown = f"'{uid[:20]}'" if uid else "that"
            reject(f"{path}.units", f"{shown} is not one of your {word}: {', '.join(own)}")
        elif machine.status != FIGHTING:
            reject(f"{path}.units", f"{uid} is {machine.status} and takes no more orders")
        elif uid not in units:
            units.append(uid)
    return units


def _order(world: World, side: str, entry: dict, path: str, reject) -> dict | None:
    action = _word(entry.get("action"))
    actions = ACTIONS + AIR_ACTIONS if any(p.side == side for p in world.planes.values()) else ACTIONS
    if any(boat.cargo is not None and boat.cargo.side == side for boat in world.boats.values()):
        actions += SEA_ACTIONS
    if action not in actions or action == "scout" and "scout" not in world.catalog:     # (an older battle)
        reject(f"{path}.action", f"must be one of: {', '.join(actions)}")
        return None
    order: dict = {"action": action}
    for key, allowed in (("fire", FIRE), ("speed", SPEED)):
        value = entry.get(key)
        usual = "return" if key == "fire" and action == "scout" else allowed[0]     # it is there to look
        order[key] = usual if value is None else _word(value)
        if key == "fire" and order[key] == "never":
            order[key] = "hold"
        if order[key] not in allowed:
            reject(f"{path}.{key}", f"must be one of: {', '.join(allowed)}")
            return None
    target = entry.get("target")
    if action in ("attack", "strike") and target is not None and target != "":
        uid = _word(target)
        known = world.known[side]
        alive = [e for e in known if known[e]["status"] == FIGHTING]
        if uid not in alive:
            if uid in world.sky[side]:
                why = f"{uid} is a plane, and only a fighter on patrol goes for planes"
            elif uid in known:
                why = f"{uid} is already out of the fight"
            else:
                why = "is not an enemy you know of"
            have = ", ".join(alive) or 'none yet, so attack with "to"'
            reject(f"{path}.target", f"{why}; known: {have}")
            return None
        order["target"] = uid
    to = entry.get("to")
    if to is not None and to != "" and action != "hold" and "target" not in order:
        spot = _spot(world.arena, to, f"{path}.to", reject)
        if spot is None:
            return None
        order["to"] = spot
        if isinstance(to, str):
            order["place"] = world.arena.place(to)["name"]
    if action in ("move", "scout", "patrol", "land") and "to" not in order:
        reject(f"{path}.to", f"a {action} needs \"to\": a place or [x, y]")
        return None
    if action in ("attack", "strike") and "to" not in order and "target" not in order:
        reject(f"{path}.target", f"{'an' if action == 'attack' else 'a'} {action} needs a \"target\" you know of, or a \"to\"")
        return None
    face = entry.get("face")
    if face is not None and face != "":
        spot = _spot(world.arena, face, f"{path}.face", reject)     # not worth losing the order for
        if spot is not None:
            order["face"] = spot
    return order


def _spot(arena: Arena, where: object, path: str, reject) -> list[float] | None:
    if isinstance(where, str):
        place = arena.place(where)
        if place is None:
            names = ", ".join(p["name"] for p in arena.places)
            reject(path, f"unknown place '{where[:30]}'; use [x, y] or one of: {names}")
            return None
        return [float(place["x"]), float(place["y"])]
    if isinstance(where, (list, tuple)) and len(where) == 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and -1e9 < v < 1e9 and isfinite(v)
            for v in where):
        x, y = float(where[0]), float(where[1])
        if 0 <= x <= arena.size and 0 <= y <= arena.size:
            return [x, y]
        reject(path, f"({x:.0f}, {y:.0f}) is off the field; x and y run from 0 to {arena.size:.0f}")
        return None
    reject(path, "must be a place name or [x, y]")
    return None


# -- schemas -------------------------------------------------------------------------

def _object(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


def _place_or_point(places: list[str] | None) -> dict:
    name = {"type": "string", "maxLength": 40} if places is None else {"type": "string", "enum": places}
    return {"anyOf": [name, {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}]}


def _fitted(catalog: dict, faces: dict) -> dict:
    """A design as one form for each hull and turret that go together, with only
    the engines and guns that fit."""
    forms, land = [], without_sea(catalog)
    for hid, hull in land["hulls"].items():
        most = {face: {**rule, "maximum": thickest(catalog, hull)} for face, rule in faces.items()}
        plates = _object(most, list(most))
        for tid in fitting_turrets(land, hull):
            form: dict = {"name": {"type": "string", "minLength": 1, "maxLength": 24},
                          "hull": {"type": "string", "enum": [hid]}, "turret": {"type": "string", "enum": [tid]},
                          "gun": {"type": "string", "enum": fitting_guns(catalog, catalog["turrets"][tid])}}
            if hull["fixed"]:
                shield = _object({"front": faces["front"]}, ["front"])
                form["armour"] = _object({"turret": shield}, ["turret"])
            else:
                form["engine"] = {"type": "string", "enum": fitting_engines(catalog, hull)}
                form["tracks"] = {"type": "string", "enum": fitting_tracks(catalog, hull)}
                form["armour"] = _object({"hull": plates, "turret": plates}, ["hull", "turret"])
            forms.append(_object(form, list(form)))
    return {"anyOf": forms + _squad_forms(catalog) + _plane_forms(catalog) + _boat_forms(catalog, faces, True)}


def _boat_forms(catalog: dict, faces: dict, fitted: bool) -> list[dict]:
    """The forms of boats: one with nothing to choose, or one with two guns and armour, for a gunboat with one is not
    worth its price (the engine takes it all the same); with ``fitted`` one for each first turret, with the guns that
    fit it. None without boats."""
    forms, name = [], {"type": "string", "minLength": 1, "maxLength": 24}

    def choice(ids: list[str]) -> dict:
        return {"type": "string", "enum": ids}

    def pairs(turrets: list[str]) -> list[tuple[list[str], list[str]]]:
        """Turrets with the guns for them."""
        guns = {tid: fitting_guns(catalog, catalog["turrets"][tid]) for tid in turrets}
        return [([tid], guns[tid]) for tid in turrets] if fitted else [(turrets, [g for g in catalog["guns"] if any(g in fits for fits in guns.values())])]
    for hid, hull in catalog["hulls"].items():
        if "boat" not in hull:
            continue
        first, second = boat_turrets(catalog, hull, "air" in catalog)       # nothing to shoot down without planes
        if not first:
            forms.append(_object({"name": name, "hull": choice([hid])}, ["name", "hull"]))
            continue
        plates = _object({face: {**rule, "maximum": thickest(catalog, hull)} for face, rule in faces.items()}, list(faces))
        armour = _object({"hull": plates, "turret": _object(faces, list(faces))}, ["hull", "turret"])
        astern = [_object({"turret": choice(tids), "gun": choice(guns)}, ["turret", "gun"]) for tids, guns in pairs(second)]
        for tids, guns in pairs(first):
            forms.append(_object({"name": name, "hull": choice([hid]), "turret": choice(tids), "gun": choice(guns),
                                  "aft": {"anyOf": astern} if len(astern) > 1 else astern[0], "armour": armour},
                                 ["name", "hull", "turret", "gun", "aft", "armour"]))
    return forms


def _plane_forms(catalog: dict) -> list[dict]:
    """A form for each kind of plane, with what it can carry if there is a choice. None without planes."""
    forms = []
    for hid, kind in catalog["air"]["planes"].items() if "air" in catalog else ():
        form = {"name": {"type": "string", "minLength": 1, "maxLength": 24}, "hull": {"type": "string", "enum": [hid]}}
        if kind["stores"]:
            form["stores"] = {"type": "string", "enum": list(kind["stores"])}
        forms.append(_object(form, list(form)))
    return forms


def _squad_forms(catalog: dict) -> list[dict]:
    """The one form of a squad's design: a name and a weapon. None without infantry."""
    if "squads" not in catalog:
        return []
    form = {"name": {"type": "string", "minLength": 1, "maxLength": 24}, "hull": {"type": "string", "enum": ["squad"]},
            "weapon": {"type": "string", "enum": list(catalog["squads"]["weapons"])}}
    return [_object(form, list(form))]


def build_schema(catalog: dict, arena: Arena | None = None, fitted: bool = False, side: str | None = None) -> dict:
    """What a build must look like. Engine, tracks and hull armour are asked of
    every design, also of a fixed gun, for which they are ignored: a model
    leaves them out of its tanks otherwise. ``fitted`` allows only parts that go
    together, a form for each hull and turret; what is too heavy is still possible.
    A squad has a form of its own in both, and so has each kind of plane and of boat. With ``side`` its own gun pits are among the places."""
    low, high = int(catalog["armour"]["min"]), int(catalog["armour"]["max"])
    faces = {face: {"type": "integer", "minimum": low, "maximum": high} for face in ("front", "side", "rear")}
    plates = _object(faces, list(faces))
    design: dict = {"name": {"type": "string", "minLength": 1, "maxLength": 24}}
    land = without_sea(catalog)
    for key in ("hull", "engine", "tracks", "turret", "gun"):
        table = land[key if key == "tracks" else f"{key}s"]
        design[key] = {"type": "string", "enum": list(table)}
    design["armour"] = _object({"hull": plates, "turret": plates}, ["hull", "turret"])
    others = _squad_forms(catalog) + _plane_forms(catalog) + _boat_forms(catalog, faces, False)
    general = {"anyOf": [_object(design, list(design)), *others]} if others else _object(design, list(design))
    own = [w["name"] for w in works.pits(arena, side)] if arena and side is not None else []
    machine = {"design": {"type": "string", "maxLength": 24},
               "count": {"type": "integer", "minimum": 1, "maximum": int(catalog["max_machines"])},
               "at": _place_or_point(["start"] + [p["name"] for p in arena.places] + own if arena else None)}
    return _object({
        "plan": {"type": "string", "maxLength": PLAN_MAX},      # first, so that a model plans, then builds
        "designs": {"type": "array", "minItems": 1, "maxItems": int(catalog["max_designs"]),
                    "items": _fitted(catalog, faces) if fitted else general},
        "force": {"type": "array", "minItems": 1, "maxItems": int(catalog["max_machines"]),
                  "items": _object(machine, ["design", "count", "at"])},
    }, ["plan", "designs", "force"])


def orders_schema(units: list[str] | None = None, targets: list[str] | None = None,
                  arena: Arena | None = None, fitted: bool = False, fixed: list[str] | None = None,
                  light: list[str] | None = None, soft: list[str] | None = None, squads: list[str] | None = None,
                  planes: list[str] | None = None, strikers: list[str] | None = None) -> dict:
    """What orders must look like; with lists, only these names are allowed.
    ``fitted`` has a form for each kind of order, with what it needs and nothing it
    cannot use: a move or a scout always says where to, and names no target.
    ``fixed`` are the units that are fixed guns, which only hold or attack a target.
    ``light`` are the squads with nothing but rifles, which are only offered the targets
    in ``soft``: men, and the crews of fixed guns. ``squads`` are the units that may be sent into
    field works by name; without ``fitted`` everybody may. ``planes`` are the side's planes that take orders, which are
    not among ``units``, and ``strikers`` those of them that have something to strike with: ``fitted`` has forms of
    their own for them, else their actions are among the others."""
    unit = {"type": "string", "maxLength": 4} if units is None else {"type": "string", "enum": units}
    names = [p["name"] for p in arena.places] if arena else None
    shelters = [work["name"] for work in works.shelters(arena)] if arena else []
    dug = shelters if squads != [] else []
    where = _place_or_point(names if fitted or names is None else names + dug)
    order = {"units": {"type": "array", "items": unit, "minItems": 1, "maxItems": 8},
             "action": {"type": "string", "enum": list(ACTIONS + AIR_ACTIONS if planes else ACTIONS)}, "to": where}
    if targets != []:                       # with no enemy known there is nothing to name
        order["target"] = {"type": "string", "maxLength": 4} if targets is None \
            else {"type": "string", "enum": targets}
    order["face"] = where
    order["fire"] = {"type": "string", "enum": ["free", "return", "never"]}
    order["speed"] = {"type": "string", "enum": list(SPEED)}
    if fitted:
        drives = None if units is None else [uid for uid in units if uid not in (fixed or [])]

        def form(actions: list[str], needs: list[str], may: list[str], moving: bool = True, **other) -> dict:
            fields = {**order, "action": {"type": "string", "enum": actions}, **other}
            if moving and drives is not None and "units" not in other:
                fields["units"] = {**order["units"], "items": {"type": "string", "enum": drives}}
            keys = ["units", "action", *needs]
            return _object({key: fields[key] for key in keys + may}, keys)
        extra = ["face", "fire", "speed"]
        inside = {"units": {**order["units"], "items": {"type": "string", "enum": squads}}, "to": {"type": "string", "enum": dug}}
        at = [form(["attack"], ["target"], extra, False)] if "target" in order else []
        if at and light and units is not None:
            strong = [uid for uid in units if uid not in light]

            def aimed(who: list[str], at_whom: dict) -> dict:
                return form(["attack"], ["target"], extra, False, target=at_whom,
                            units={**order["units"], "items": {"type": "string", "enum": who}})
            at = ([aimed(strong, order["target"])] if strong else []) \
                + ([aimed(units, {"type": "string", "enum": soft})] if soft else [])
        item: dict = {"anyOf": [
            *at,
            *([] if drives == [] else [form(["attack", "move", "scout"], ["to"], extra),
                                       form(["cover", "retreat"], [], ["to", *extra])]),
            *([form(["move", "attack", "cover"], ["to"], extra, **inside)] if squads and dug else []),
            form(["hold"], [], extra, False),
            *(_flying(form, order, planes, strikers or [], names, shelters) if planes else [])]}
    else:
        item = _object(order, ["units", "action"])
    return _object({
        "plan": {"type": "string", "maxLength": PLAN_MAX},
        "orders": {"type": "array", "maxItems": MAX_ORDERS, "items": item},
    }, ["plan", "orders"])


def _flying(form, order: dict, planes: list[str], strikers: list[str], names: list[str] | None, dug: list[str]) -> list[dict]:
    """The forms of the orders that planes take (section 14.5). They may strike at field works by name."""
    def who(ids: list[str]) -> dict:
        return {**order["units"], "items": {"type": "string", "enum": ids}}
    out = []
    if strikers and "target" in order:
        out.append(form(["strike"], ["target"], [], units=who(strikers)))
    if strikers:
        out.append(form(["strike"], ["to"], [], units=who(strikers), to=_place_or_point(names and names + dug)))
    return out + [form(["patrol"], ["to"], [], units=who(planes)), form(["hold"], [], [], units=who(planes))]


BUILD_SCHEMA: dict = build_schema(load_catalog())
ORDERS_SCHEMA: dict = orders_schema()
