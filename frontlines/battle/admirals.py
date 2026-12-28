"""Scripted commanders on a coast (docs/battle-sea-contracts.md, section 15): the five of ``commanders``, each with a
boat for one of its machines.

- ``ambusher``, ``steady`` and ``combined`` leave a medium tank at home for a gunboat, that takes the enemy's boats first and then
  fires at whoever comes near the hill or the shore; that of ``combined`` has an anti-aircraft gun astern.
- ``hunter`` leaves its light tank and ``raider`` its car for a torpedo boat, that waits behind the islet
  for the enemy's boats, falls on them, and then helps with its gun.
- ``marine`` is only here: two medium tanks and a gunboat, and two landing craft that bring rockets and rifles ashore beside
  the hill, while the tanks wait.

What is on land does as on any other field: those commanders are not told of boats, and their gunners fire at them all the same.
But when a landing craft is seen, one squad goes to meet the men it brings (``_meets``).
"""

from __future__ import annotations

from dataclasses import replace

from . import water
from .commanders import DESIGNS, FRESH_S, ScriptedCommander, _plates
from .maths import length2
from .model import FIGHTING, Arena, Machine, View

_ARMOUR = _plates((30, 30, 15), (50, 35, 20))
_GUNBOAT = {"name": "Gunboat", "hull": "armoured_gunboat", "turret": "medium", "gun": "75s", "aft": {"turret": "medium", "gun": "75s"}, "armour": _ARMOUR}
_FLAKBOAT = {**_GUNBOAT, "gun": "75l", "aft": {"turret": "flak_mount", "gun": "37aa"}}
_TORPEDO = {"name": "Torpedo boat", "hull": "torpedo_boat"}
_CRAFT = {"name": "Landing craft", "hull": "landing_craft"}
LANDS_S, ASHORE_S = 150.0, 120.0    # until when those who guard the beach expect a craft, and how long they look for men seen there
LEAD_S = 13.0               # how far ahead of a craft under way they wait
INLAND, MEETS = 90.0, 260.0     # metres from the water at which they wait, and how far around it those who land are their business
LIES_S, NEAR = 150.0, 330.0       # until when a torpedo boat waits, and for a boat how near
BOATS = {                   # the design of which one stays at home, and the boat that comes for it
    "hunter": ("Hound", _TORPEDO), "raider": ("Raider", _TORPEDO), "ambusher": ("Striker", _GUNBOAT),
    "steady": ("Trooper", _GUNBOAT), "combined": ("Hunter", _FLAKBOAT),
}


def floats(view: View, hull: str) -> bool:
    return "boat" in view.catalog["hulls"].get(hull, {})


class CoastCommander(ScriptedCommander):
    def __init__(self, name: str):
        super().__init__(name)
        self.sea = True         # whether it brings a boat where there are any

    def build(self, catalog: dict, arena: Arena, side: str) -> dict:
        build = super().build(catalog, arena, side)
        gone, boat = BOATS[self.name]
        if boat is _FLAKBOAT and "air" in catalog:          # it has an anti-aircraft gun on land, and no points for another
            boat = _GUNBOAT
        last = max((i for i, entry in enumerate(build["force"]) if entry["design"] == gone), default=None)
        if not self.sea or "sea" not in catalog or last is None:
            return build
        del build["force"][last]
        build["force"].append({"design": boat["name"], "at": "start"})
        left = [entry["design"] for entry in build["force"]]
        build["designs"] = [d for d in build["designs"] if d["name"] in left] + [boat]
        return build

    def command(self, view: View) -> dict:
        boats = [m for m in view.machines if floats(view, view.specs[m.spec[2:]].hull_id)]
        guard, meets = _meets(view)
        ashore = replace(view, machines=[m for m in view.machines if m not in boats], squads=[s for s in view.squads if s is not guard],
                         known={uid: e for uid, e in view.known.items() if not floats(view, e["hull"])})
        out = super().command(ashore, [] if guard is None else [guard.at()])
        out["orders"] = out["orders"] + meets + [_boat(view, m) for m in boats if m.status == FIGHTING] + _bombers(view)
        return out


def _meets(view: View) -> tuple:
    """The squad that goes to meet those who come by sea, and its order; or (None, []). It goes when a landing craft was seen, and stays
    until none is likely to come any more and no enemy squad was lately seen between hill and sea: a craft does not show whether it is empty.
    Squads with rockets have better things to do, mortar and machine gun teams are too slow, and so has the one that is to stop the enemy's clock."""
    arena, hill = view.arena, view.arena.hill
    craft = [e for e in view.known.values() if e["hull"] == "landing_craft"]
    squads = [s for s in view.squads if s.status == FIGHTING and s.team is None and view.squad_specs[s.spec[2:]].weapon != "rockets"]
    if view.hill["side"] not in (None, view.side) and squads:
        stops = min(squads, key=lambda s: (length2(s.at()[0] - hill["x"], s.at()[1] - hill["y"]), s.id))
        squads = [s for s in squads if s is not stops]
    if not craft or not squads:
        return None, []
    out = -1.0 if arena.sea["side"] == "south" else 1.0
    ends = [e["pos"][0] + LEAD_S * e["vel"][0] for e in craft if e["status"] == FIGHTING]      # where they will be ashore, if near the hill
    x, y = min((x for x in ends if abs(x - hill["x"]) < 200), key=lambda x: (abs(x - hill["x"]), x), default=hill["x"]), hill["y"]
    while water.depth(arena, x, y) < 0:
        y += 8.0 * out
    spot = [round(x, 1), round(y - INLAND * out, 1)]
    men = {uid: e["pos"] for uid, e in view.known.items() if e["hull"] == "squad" and e["status"] == FIGHTING and view.t - e["t"] < ASHORE_S
           and (e["pos"][1] - hill["y"]) * out > hill["r"] and length2(e["pos"][0] - spot[0], e["pos"][1] - spot[1]) < MEETS}
    if view.t >= LANDS_S and not men:
        return None, []
    one = min(squads, key=lambda s: (length2(s.at()[0] - spot[0], s.at()[1] - spot[1]), s.id))
    if men:
        prey = min(men, key=lambda uid: (length2(men[uid][0] - one.at()[0], men[uid][1] - one.at()[1]), uid))
        return one, [{"units": [one.id], "action": "attack", "target": prey}]
    return one, [{"units": [one.id], "action": "cover", "to": spot, "face": [spot[0], round(spot[1] + 100 * out, 1)]}]


class Marine(ScriptedCommander):
    """Its tanks do as those of ``hunter``, who wait a while for the men; those come by sea, and go for the hill from the beach."""

    def __init__(self):
        super().__init__("hunter")
        self.name, self.air = "marine", False

    def build(self, catalog: dict, arena: Arena, side: str) -> dict:
        self.name = "hunter"
        build = super().build(catalog, arena, side)
        self.name = "marine"
        rockets = next(d for d in DESIGNS["raider"] if d.get("weapon") == "rockets")
        rifles = next(d for d in DESIGNS["hunter"] if d.get("weapon") == "rifles")
        force = [entry for entry in build["force"] if entry["design"] == "Hunter"][:2] + [{"design": "Gunboat", "at": "start"}]
        men = [rockets, rifles] if "squads" in catalog else []
        return {"designs": [d for d in build["designs"] if d["name"] == "Hunter"] + men + [_GUNBOAT, _CRAFT],
                "force": force + [{"design": "Landing craft", "at": "start"} for _ in men] + [{"design": d["name"], "at": "aboard"} for d in men],
                "plan": "The men land beside the hill at once, the gunboat covers them, and the tanks come when they are ashore."}

    def command(self, view: View) -> dict:
        craft = [m for m in view.machines if floats(view, view.specs[m.spec[2:]].hull_id)]
        aboard = {boat.cargo.id for boat in view.boats if boat.cargo is not None}
        landed = [q for q in view.squads if q.id not in aboard and q.status == FIGHTING]
        self.name = "hunter"
        out = super().command(replace(view, machines=[m for m in view.machines if m not in craft],
                                      known={uid: e for uid, e in view.known.items() if not floats(view, e["hull"])}))
        self.name = "marine"
        men = {q.id for q in view.squads}                       # they are only shown to it so that its tanks wait
        out["orders"] = [order for order in out["orders"] if not men & set(order["units"])]
        if all(m.status != FIGHTING or m in craft for m in view.machines):
            out["plan"] = "The men go on alone."
        elif out["plan"].startswith("The rifles"):
            out["plan"] = "The men land; the tanks wait for them."
        hill, orders = [view.arena.hill["x"], view.arena.hill["y"]], []
        foes = [e["pos"] for e in view.known.values() if floats(view, e["hull"]) and e["status"] == FIGHTING and view.t - e["t"] < 40]
        carries = {boat.id for boat in view.boats if boat.cargo is not None and boat.cargo.status == FIGHTING}
        for m in craft:
            if m.status != FIGHTING:
                continue
            if m.id not in carries:
                if view.specs[m.spec[2:]].hull_id != "landing_craft":
                    orders.append(_boat(view, m))
                continue
            near = min((length2(at[0] - m.pos[0], at[1] - m.pos[1]) for at in foes), default=9999.0)
            if near < 300 and view.t > 0:                   # ashore, before that one comes, and without turning about
                ahead = min(max(m.pos[0] + 5.0 * m.vel[0], 0.0), view.arena.size)
                orders.append({"units": [m.id], "action": "land", "to": [ahead, hill[1]]})
            else:
                orders.append({"units": [m.id], "action": "land", "to": _landing(view, sorted(carries).index(m.id))})
        for squad in landed:
            orders.append(_from_behind(view, squad, hill))
        return {**out, "orders": out["orders"] + orders}


def _landing(view: View, k: int) -> list[float]:
    """Level with the hill, or a little before it if somebody is known of who could be waiting; boat ``k`` beside the others."""
    hill, ahead = view.arena.hill, 1 if view.side == "a" else -1
    size, sea = view.arena.size, view.arena.sea["side"]
    foes = [e["pos"] for e in view.known.values() if e["status"] == FIGHTING and view.t - e["t"] < 60 and not floats(view, e["hull"])]
    for far in (20, -60):
        x = hill["x"] + ahead * far
        y = 180.0 if sea == "south" else size - 180.0
        if all(length2(x - at[0], y - at[1]) > 200 for at in foes):
            break
    return [x - 30.0 * k * ahead, hill["y"]]


def _from_behind(view: View, squad, hill: list) -> dict:
    x, y = squad.at()
    near = [(length2(e["pos"][0] - x, e["pos"][1] - y), uid) for uid, e in view.known.items()
            if e["status"] == FIGHTING and e["hull"] != "squad" and not floats(view, e["hull"]) and view.t - e["t"] < 30]
    if view.squad_specs[squad.spec[2:]].weapon == "rockets" and near and min(near)[0] < 220:
        return {"units": [squad.id], "action": "attack", "target": min(near)[1]}
    return {"units": [squad.id], "action": "attack", "to": hill}


def commander(name: str) -> ScriptedCommander:
    return Marine() if name == "marine" else CoastCommander(name)


def _bombers(view: View) -> list[dict]:
    """Planes that still have bombs or rockets go for a boat while one is in sight: nothing on land costs as much and lies as open."""
    seen = [(e["seen"], e["t"], uid) for uid, e in view.known.items()
            if floats(view, e["hull"]) and e["status"] == FIGHTING and view.t - e["t"] < FRESH_S]
    armed = [p.id for p in view.planes if p.status == FIGHTING and p.stores > 0 and (p.on or p.back is not None)]
    if not seen or not armed:
        return []
    return [{"units": armed, "action": "strike", "target": max(seen)[2]}]


def _boat(view: View, m: Machine) -> dict:
    """The enemy's boats first; then what is nearest to the shore, or the hill. A torpedo boat waits behind the islet at
    first, until one of them is near."""
    order, sea, arena = {"units": [m.id], "action": "attack"}, view.arena.sea, view.arena
    fresh = {uid: e for uid, e in view.known.items() if e["status"] == FIGHTING and (e["seen"] or view.t - e["t"] < FRESH_S)}

    def far(uid: str) -> float:
        return length2(fresh[uid]["pos"][0] - m.pos[0], fresh[uid]["pos"][1] - m.pos[1])

    def inland(uid: str) -> float:
        y = fresh[uid]["pos"][1]
        return y if sea["side"] == "south" else arena.size - y
    boats = sorted((uid for uid in fresh if floats(view, fresh[uid]["hull"])), key=lambda uid: (far(uid), uid))
    torpedoes = next(b.torpedoes for b in view.boats if b.id == m.id)
    if torpedoes and view.t < LIES_S and not (boats and far(boats[0]) < NEAR):
        return {**order, "action": "move", "to": water.lee(arena, view.side)}
    if boats:
        return {**order, "target": boats[0]}
    near = [uid for uid, e in fresh.items() if inland(uid) < 410 and view.t - e["t"] < 30]
    if near:
        return {**order, "target": min(near, key=lambda uid: (inland(uid) + 0.5 * far(uid) - (60 if m.order.get("target") == uid else 0), uid))}
    return {**order, "to": [arena.hill["x"], arena.hill["y"]]}
