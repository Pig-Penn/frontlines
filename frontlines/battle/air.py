"""Planes in a battle (docs/battle-air-contracts.md): when they come and go, who sees them, what hits
them and what becomes of them. How they fly is in ``flight``, what their pilots do in ``pilots``, and
how anti-aircraft guns are laid on them in ``flak``.

Nothing here runs in a battle without planes.
"""

from __future__ import annotations

from . import foot, pilots
from .flight import fly, frame, ground_below, turned
from .maths import add, axes, dot, norm, scale, sub, to_world, unit
from .model import DESTROYED, FIGHTING, SIDES, Force, Impact, Plane, Shell, World, munition
from .water import depth, surface
from .physics import ray_box, ray_boxes, ray_houses

PARTS = ("engine", "tank", "pilot", "wing_l", "wing_r", "control")
STATES = ("ok", "damaged", "out")
WITHIN = {                      # what a shell harms, by where it strikes: its share of the hits there; skin does not matter
    "body": (("engine", 0.35), ("pilot", 0.15), ("tank", 0.2), ("control", 0.15), ("gunner", 0.15)),
    "wing_l": (("wing_l", 0.7), ("tank", 0.3)), "wing_r": (("wing_r", 0.7), ("tank", 0.3)),
    "tail": (("control", 0.6), ("skin", 0.4)),
}


def _event(world: World, uid: str, what: str, **more) -> dict:
    return {"type": "air", "t": round(world.t, 3), "unit": uid, "what": what, **more}


def _rounded(pos) -> list[float]:
    return [round(v, 2) for v in pos]


# -- coming and going --------------------------------------------------------------------

def start(world: World, forces: dict[str, Force]) -> None:
    """The planes of both sides, still away."""
    if not any(forces[side].planes for side in SIDES):
        return
    visits, hill = world.catalog["air"]["visits"], world.arena.hill
    for side in SIDES:
        for name, spec in sorted(forces[side].plane_specs.items()):
            world.plane_specs[f"{side}:{name}"] = spec
        for i, entry in enumerate(forces[side].planes):
            key = f"{side}:{entry['design']}"
            kind = world.plane_specs[key].kind
            names = PARTS + (("gunner",) if kind.get("gunner") else ())
            plane = Plane(entry["id"], side, key, [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], back=float(visits["first_s"] + 4 * i),
                          parts={part: "ok" for part in sorted(names)},
                          order={"action": "patrol", "to": [hill["x"], hill["y"]]}, mind={"y": entry["y"]})
            _at_the_edge(world, plane)
            world.planes[plane.id] = plane


def _at_the_edge(world: World, plane: Plane) -> None:
    """Put it where it comes in."""
    kind, way = world.plane_specs[plane.spec].kind, 1.0 if plane.side == "a" else -1.0
    edge, y = 0.0 if plane.side == "a" else world.arena.size, plane.mind["y"]
    plane.pos = [edge - way * world.catalog["air"]["visits"]["from"], y, ground_below(world, edge, y) + kind["height"]]
    plane.vel, plane.bank, plane.aim = [way * kind["cruise"], 0.0, 0.0], 0.0, [way, 0.0, 0.0]


def _comes(world: World, plane: Plane) -> dict:
    spec = world.plane_specs[plane.spec]
    _at_the_edge(world, plane)
    plane.on, plane.back = True, None
    plane.stores = spec.kind["stores"][spec.stores][1] if spec.stores else 0
    plane.rounds = int(spec.kind["rounds"])
    plane.mind = {"y": plane.mind["y"], "since": world.t}
    return _event(world, plane.id, "comes", stores=plane.stores)


def think(world: World, rng) -> list[dict]:
    """Ten times a second: arrivals, departures and what the pilots do."""
    events: list[dict] = []
    visits, size = world.catalog["air"]["visits"], world.arena.size
    low, high = -visits["gone"], size + visits["gone"]
    for plane in world.planes.values():
        if plane.status != FIGHTING:
            continue
        if not plane.on:
            if plane.back is not None and world.t >= plane.back and plane.order["action"] != "hold":
                events.append(_comes(world, plane))
            continue
        if "home" in plane.mind and not (low < plane.pos[0] < high and low < plane.pos[1] < high):
            plane.on, plane.fire = False, 0.0
            plane.back = None if any(state != "ok" for state in plane.parts.values()) else world.t + visits["turns_s"]
            continue
        events += pilots.think(world, plane, rng)
    return events


# -- one tick ----------------------------------------------------------------------------

def step(world: World, dt: float) -> tuple[list[Impact], list[dict]]:
    """Fly every plane for a tick. A crash comes back as the burst of a shell of that plane."""
    crashes, events = [], []
    for plane in world.planes.values():
        if not plane.on or "wreck" in plane.mind:
            continue
        before = list(plane.pos)
        fly(world, plane, dt)
        met = _meets(world, plane, before)
        if met is not None:
            crashes.append(met)
            events += _crash(world, plane, met.pos)
    return crashes, events


def _meets(world: World, plane: Plane, before: list) -> Impact | None:
    """What a low plane flies into."""
    arena, at = world.arena, plane.pos
    ground = surface(arena, at[0], at[1])
    if at[2] > ground + 25:
        return None
    what, unit_id, box, face, pos = None, None, None, None, None
    found = ray_boxes(world, before, at) if at[2] < ground + 6 else None
    if found is not None:
        what, (t, unit_id, box, face) = "machine", found
        pos = add(before, scale(sub(at, before), t))
    elif ray_houses(world, before, at) is not None:
        what, pos = "house", list(before)
    elif at[2] < ground + 0.6 or (at[2] < ground + 7 and 0 < at[0] < arena.size and 0 < at[1] < arena.size
                                  and arena.in_wood(at[0], at[1])):
        what, pos = "ground" if depth(arena, at[0], at[1]) <= 0 else "water", [at[0], at[1], ground]
    if what is None:
        return None
    shell = Shell(id=world.next_shell, by=plane.id, ammo="he", gun="crash", pos=pos, vel=list(plane.vel), muzzle=1.0)
    world.next_shell += 1
    return Impact(shell, list(pos), list(plane.vel), what, unit_id, box, face)


def _crash(world: World, plane: Plane, pos: list) -> list[dict]:
    """It stays where it fell, a wreck that is in nobody's way."""
    events = []
    if plane.status == FIGHTING:
        events += _doom(world, plane, plane.hit_by, "crashed")
    arena, (x, y, _) = world.arena, pos
    way, n = pilots.flat(plane.vel[0], plane.vel[1]), arena.normal(x, y)
    plane.pos = [x, y, arena.height(x, y) + 0.7]
    plane.vel = scale(unit([way[0], way[1], -(n[0] * way[0] + n[1] * way[1]) / n[2]]), 0.01)
    plane.bank = max(-0.35, min(0.35, plane.bank))
    plane.mind = {"wreck": world.t}
    plane.on = 0 < x < arena.size and 0 < y < arena.size
    return events + [_event(world, plane.id, "crash", pos=_rounded(plane.pos))]


def _doom(world: World, plane: Plane, by: str | None, reason: str) -> list[dict]:
    """Nobody can save it any more."""
    plane.status, plane.back = DESTROYED, None
    return [_event(world, plane.id, "down", by=by, pos=_rounded(plane.pos)),
            {"type": "status", "t": round(world.t, 3), "unit": plane.id, "status": DESTROYED, "reason": reason, "by": by}]


# -- shells at planes --------------------------------------------------------------------

def met(world: World, shell: Shell, start, end, dt: float) -> tuple[float, str, str] | None:
    """The first plane a shell meets this tick, in which the planes have flown already: ``(t, id, box)``."""
    best = None
    for plane in world.planes.values():
        if not plane.on or "wreck" in plane.mind or plane.id == shell.by:
            continue
        kind, at = world.plane_specs[plane.spec].kind, plane.pos
        reach = kind["span"] + kind["length"] + 25
        dx, dy, dz = end[0] - at[0], end[1] - at[1], end[2] - at[2]
        if dx * dx + dy * dy + dz * dz > reach * reach:
            continue
        # as the plane sees it, which stands still
        first = sub(start, sub(at, scale(plane.vel, dt)))
        way, axis = sub([dx, dy, dz], first), frame(plane)
        for name, centre, half in boxes(world, plane):
            found = ray_box(first, way, to_world(axis, centre), axis, half)
            if found is not None and (best is None or found[0] < best[0]):
                best = (found[0], plane.id, name)
    return best


def boxes(world: World, plane: Plane) -> list[tuple[str, tuple, tuple]]:
    """What there is to hit of it, in its own axes: ``(name, centre, half sizes)``. A little more
    than there is, for shells that burst close by."""
    kind, more = world.plane_specs[plane.spec].kind, world.catalog["air"]["hits"]["size"]
    long, span, nose = kind["length"], kind["span"], kind["nose"]
    return [("body", (nose - 0.4 * long, 0.0, 0.1), (0.4 * long, 0.55 * more, 0.7 * more)),
            ("wing_l", (0.0, 0.25 * span, 0.0), (1.0 * more, 0.25 * span, 0.3 * more)),
            ("wing_r", (0.0, -0.25 * span, 0.0), (1.0 * more, 0.25 * span, 0.3 * more)),
            ("tail", (nose - 0.9 * long, 0.0, 0.4), (0.1 * long, 0.18 * span, 0.7 * more))]


def hit(world: World, impact: Impact, rng) -> list[dict]:
    """A shell meets a plane."""
    plane, shell = world.planes[impact.unit], impact.shell
    entry = munition(world.catalog, shell)
    pen = entry["he"]["pen"] if shell.ammo == "he" else entry["pen"]
    through = pen > world.plane_specs[plane.spec].kind["armour"]
    return [_event(world, plane.id, "hit", by=shell.by, shell=shell.id, pos=_rounded(impact.pos), box=impact.box)] \
        + harm(world, plane, impact.box, entry["calibre"], through, shell.by, rng)


def harm(world: World, plane: Plane, box: str, calibre: float, through: bool, by: str | None, rng) -> list[dict]:
    """What strikes a box may put one part behind it out of order, the likelier the bigger it is."""
    rule, events = world.catalog["air"]["hits"], []
    share, roll, where, burns = calibre / rule["calibre"], rng.random(), rng.random(), rng.random()
    part = _pick(WITHIN[box], where)
    if plane.status != FIGHTING or part not in plane.parts or (not through and part in ("engine", "pilot", "tank")):
        return events
    step = STATES.index(plane.parts[part])
    if roll < rule["out"] * share:
        step = 2
    elif roll < (rule["out"] + rule["damaged"]) * share:
        step = 2 if part == "gunner" else min(2, step + 1)
    else:
        return events
    plane.hit_by = by
    if STATES[step] != plane.parts[part]:
        plane.parts[part] = STATES[step]
        events.append(_event(world, plane.id, "part", part=part, state=STATES[step], by=by))
    if part == "tank" and plane.fire == 0 and (step == 2 or burns < rule["tank_fire"]):
        plane.fire = 0.001
        events.append(_event(world, plane.id, "fire", state="started"))
    if step == 2 and part in ("pilot", "wing_l", "wing_r", "control"):
        events += _doom(world, plane, by, {"pilot": "pilot lost", "control": "out of control"}.get(part, "lost a wing"))
    return events


def _pick(shares: tuple, roll: float) -> str:
    for name, share in shares:
        roll -= share
        if roll < 0:
            return name
    return shares[-1][0]


# -- once a second -----------------------------------------------------------------------

def second(world: World, rng) -> list[dict]:
    """Fires, small arms at low planes, and the gunners at the back of planes."""
    rule, events = world.catalog["air"], []
    for plane in world.flying():
        if plane.fire > 0:
            plane.fire += 1.0
            if rng.random() < rule["hits"]["puts_out"]:
                plane.fire = 0.0
                events.append(_event(world, plane.id, "fire", state="out"))
            elif plane.fire >= rule["hits"]["burns_s"]:
                events += _doom(world, plane, plane.hit_by, "burned")
    arms, busy = rule["small_arms"], set()
    for plane in world.flying():
        entry = world.sky["b" if plane.side == "a" else "a"].get(plane.id)
        for uid in entry["by"] if entry is not None and entry["seen"] else ():
            at, weight = (None, 0.0) if uid in busy else _shooter(world, uid)
            if at is None:
                continue
            far = norm(sub(plane.pos, at))
            if far >= arms["reach"]:
                continue
            busy.add(uid)
            fired_up(world.unit(uid), world.t)
            events.append(_event(world, uid, "tracer", at=plane.id, pos=_rounded(at), to=_rounded(plane.pos)))
            events += _riddled(world, plane, arms["odds"] * weight * (1 - far / arms["reach"]), uid, rng)
    for plane in world.flying():
        if plane.parts.get("gunner") != "ok":
            continue
        behind = scale(frame(plane)[0], -1)
        for foe in world.flying("b" if plane.side == "a" else "a"):
            to = sub(foe.pos, plane.pos)
            far = norm(to)
            if far < arms["reach"] and dot(to, behind) > arms["behind"] * far:
                events.append(_event(world, plane.id, "tracer", at=foe.id, pos=_rounded(plane.pos), to=_rounded(foe.pos)))
                events += _riddled(world, foe, arms["gunner"] * (1 - far / arms["reach"]), plane.id, rng)
                break
    return events


def _riddled(world: World, plane: Plane, odds: float, by: str, rng) -> list[dict]:
    roll, where = rng.random(), rng.random()
    if roll >= odds:
        return []
    box = "body" if where < 0.4 else "wing_l" if where < 0.6 else "wing_r" if where < 0.8 else "tail"
    return harm(world, plane, box, 20, world.plane_specs[plane.spec].kind["armour"] <= 0, by, rng)


def _shooter(world: World, uid: str) -> tuple[list | None, float]:
    """Where a unit fires at a plane from and how much it fires; nothing if it has better to do."""
    if uid in world.squads:
        squad = world.squads[uid]
        if squad.status != FIGHTING or squad.pinned or (squad.team is not None and squad.team["up"] > 0) or "aim" in squad.mind or squad.order.get("fire", "free") != "free":
            return None, 0.0
        weight = 0.0
        for man in squad.up():
            if man.gun in ("rifle", "mg") and foot.can_fire(man):
                weight += world.catalog["small_arms"][man.gun]["weight"]
        return (foot.eye(world, squad), weight) if weight else (None, 0.0)
    m = world.machines.get(uid)
    if m is None or m.status != FIGHTING or "men" in m.mind or m.order.get("fire", "free") != "free":
        return None, 0.0
    spec = world.spec(m)
    if not (spec.mg and spec.turret["open"]) or m.crew.get("commander", "ok") == "lost":
        return None, 0.0
    return add(m.pos, to_world(axes(m.rot), spec.turret_at)), world.catalog["small_arms"]["turret_mg"]["weight"]


def fired_up(unit, t: float) -> None:
    """A unit fires at a plane. Everybody notices, but it does not keep a battle going: the shot before is noted."""
    unit.mind["up"] = [t, fired_down(unit)]
    unit.fired_at = t


def fired_down(unit) -> float:
    """When it last fired at something on the ground."""
    up = unit.mind.get("up")
    return up[1] if up is not None and up[0] == unit.fired_at else unit.fired_at


# -- who sees whom -----------------------------------------------------------------------

def eyes(world: World, side: str) -> list[tuple]:
    """The planes of a side as ``sight.update`` has those who look: id, place, eye, how keen."""
    return [(p.id, p.pos, list(p.pos), world.plane_specs[p.spec].kind["keen"] * (1.0 if p.parts["pilot"] == "ok" else 0.6))
            for p in world.flying(side)]


def low_end(world: World, a, b) -> tuple[list, list]:
    """The part of a line that is below the tops of trees: only there does a wood hide anything."""
    tall, arena = world.catalog["air"]["flight"]["wood"], world.arena
    top_a, top_b = arena.height(a[0], a[1]) + 2 * tall, arena.height(b[0], b[1]) + 2 * tall
    if a[2] > top_a and b[2] > top_b:
        return a, a
    if a[2] > top_a:
        return add(b, scale(sub(a, b), min(1.0, tall / (a[2] - b[2]))) if a[2] > b[2] else sub(a, b)), b
    if b[2] > top_b:
        return a, add(a, scale(sub(b, a), min(1.0, tall / (b[2] - a[2]))) if b[2] > a[2] else sub(b, a))
    return a, b


def look(world: World) -> None:
    """What each side knows of the enemy's planes. Anti-aircraft guns, open turrets, squads and planes look for
    themselves; of the other machines one is enough."""
    from .sight import _open, eye
    rule = world.catalog["air"]["sight"]
    for side in SIDES:
        sky, watchers = world.sky[side], None
        for foe in world.planes.values():
            entry = sky.get(foe.id)
            if foe.side == side or (entry is not None and entry["status"] != FIGHTING):
                continue
            by: list[str] = []
            if foe.on:
                if watchers is None:
                    watchers = sorted(((m.id, eye(world, m), bool(world.spec(m).turret["open"])) for m in world.fighting(side)),
                                      key=lambda w: not w[2])
                    watchers += [(s.id, foot.eye(world, s), True) for s in world.squads_of(side)]
                    watchers += [(p.id, list(p.pos), True) for p in world.flying(side)]
                for uid, at, needs in watchers:
                    if (needs or not by) and norm(sub(at, foe.pos)) < rule["seen"] and _open(world, at, foe.pos):
                        by.append(uid)
            if by:
                alive = foe.status == FIGHTING
                sky[foe.id] = {"seen": alive, "t": world.t, "pos": list(foe.pos), "vel": list(foe.vel), "status": foe.status,
                               "kind": world.plane_specs[foe.spec].kind_id, "by": by if alive else []}
            elif entry is not None and entry["seen"]:
                entry["by"] = []
                if world.t - entry["t"] >= rule["forget_s"] - 1e-9:
                    entry["seen"] = False
        world.sky[side] = {uid: sky[uid] for uid in sorted(sky)}


# -- what is written down ----------------------------------------------------------------

def pose(world: World) -> list[float]:
    out: list[float] = []
    for plane in world.planes.values():
        out += [*(round(v, 2) for v in plane.pos), *(round(v, 4) for v in turned(plane)), 1 if plane.on else 0]
    return out


def cost(world: World, side: str) -> int:
    """What the planes of a side cost that may still do something: over the field, or on their way back to it, and not held back."""
    total = 0
    for plane in world.planes.values():
        if plane.side == side and plane.status == FIGHTING and (plane.on or plane.back is not None) and plane.order["action"] != "hold":
            total += world.plane_specs[plane.spec].cost
    return total
