"""Who sees whom (docs/battle-contracts.md sections 7.3 and 12.4).

A machine sees an enemy when it is near enough for how much it shows, and a
line from the commander's eye to its hull or turret is clear. What one machine
sees its whole side knows: ``World.known`` is all a side may act on. A squad sees
from its leader's eyes and is seen when one of its men is.
"""

from __future__ import annotations

from math import sqrt

from .maths import add, axes, scale, sub, to_world
from .model import FIGHTING, SIDES, Arena, Machine, World
from .physics import boxes, ray_box, ray_houses
from . import sea, works

STEP = 8.0                  # metres between looks at the ground along a line: one grid cell
SQUAD_LOOKS = 3             # squads look, and are looked for, only every third time, one after the other


def update(world: World) -> list[dict]:
    """Look around, on both sides. Fills ``world.known`` and tells what was spotted
    and lost. Between two looks at or by a squad those who saw go on seeing."""
    events: list[dict] = []
    t, forget = world.t, world.catalog["sight"]["forget_s"]
    shows = {m.id: shown(world, m) for m in world.machines.values()}
    lines = world.physics.setdefault("lines", {})
    due: dict[str, bool] = {}               # by squad: whether it is its turn
    if world.squads:
        from . import foot                  # which itself asks for clear lines
        for k, s in enumerate(world.squads.values()):
            due[s.id] = world.tick == 0 or (world.tick // 12 + k) % SQUAD_LOOKS == 0
            shows[s.id] = foot.shown(world, s)
    for side in SIDES:
        watchers = [(m.id, m.pos, eye(world, m), _keen(world, m)) for m in world.fighting(side)]
        watchers += [(s.id, foot.middle(world, s), foot.eye(world, s) if due[s.id] else None, 1.0)
                     for s in world.squads_of(side)]
        if world.planes:
            from . import air               # which itself asks for clear lines
            watchers += air.eyes(world, side)
        known = world.known[side]
        for foe in [*world.machines.values(), *world.squads.values()]:
            if foe.side == side:
                continue
            entry, squad = known.get(foe.id), foe.id in due
            alive = foe.status == FIGHTING
            pos, vel = (foot.middle(world, foe), foot.pace(foe)) if squad else (foe.pos, foe.vel)
            if entry is not None and not alive and entry["status"] == foe.status and vel == [0.0, 0.0, 0.0]:
                continue                                    # a wreck is noted once
            before = entry["by"] if entry is not None else ()
            points = foot.points(world, foe) if squad else _points(world, foe)
            by = [uid for uid, own, at, keen in watchers    # between two squads the watcher's turn counts
                  if (_sees(world, lines, (uid, foe.id), own, at, keen * shows[foe.id], pos, points)
                      if due.get(uid, due.get(foe.id, True)) else uid in before)]
            if by:
                if alive and (entry is None or not entry["seen"]):
                    events.append({"type": "spotted", "t": round(t, 3), "side": side, "unit": foe.id,
                                   "pos": _rounded(pos), **({"squad": by[0]} if by[0] in due else {})})
                known[foe.id] = {"seen": alive, "t": t, "pos": list(pos), "vel": list(vel),
                                 "status": foe.status, "by": by if alive else [],
                                 **({"men": len(foe.up()), "weapon": world.unit_spec(foe.id).weapon} if squad else {})}
            elif entry is not None and entry["seen"]:
                entry["by"] = []
                if t - entry["t"] >= forget - 1e-9:
                    entry["seen"] = False
                    entry["vel"] = [0.0, 0.0, 0.0]
                    events.append({"type": "lost_sight", "t": round(t, 3), "side": side,
                                   "unit": foe.id, "pos": _rounded(entry["pos"])})
        world.known[side] = {uid: known[uid] for uid in sorted(known)}      # as a saved state has it
    return events


def shown(world: World, m: Machine) -> float:
    """From how many metres a sharp eye makes this machine out."""
    rule, spec = world.catalog["sight"], world.spec(m)
    far = rule["base"] * rule["size"][spec.hull_id]
    vx, vy, _ = m.vel
    if vx * vx + vy * vy > 0.25:
        far *= rule["moving"]
    if world.t - m.fired_at < rule["fired_s"]:
        far *= rule["fired"]
    if world.arena.in_wood(m.pos[0], m.pos[1]):
        far *= rule["in_wood"]
    return far


def _keen(world: World, m: Machine) -> float:
    rule = world.catalog["sight"]
    keen = 1.0 if world.spec(m).turret["open"] else rule["buttoned"]
    if world.squads and m.mind.get("duck", 0.0) > world.t:  # as smallarms.ducks
        keen *= world.catalog["small_arms"]["duck"]["sight"]
    state = m.crew.get("commander", "ok")
    if state == "lost" or "commander" in (m.swap.get("seat"), m.swap.get("from")):
        return keen * rule["no_commander"]
    return keen * rule["hurt"] if state == "hurt" else keen


def eye(world: World, m: Machine) -> list[float]:
    """Where the commander looks from: ``eye`` metres above the turret's floor."""
    if m.id in world.boats:
        return sea.eye(world, m)
    turret = world.spec(m).turret
    x, y, z = world.spec(m).turret_at
    return add(m.pos, to_world(axes(m.rot), (x, y, z - turret["height"] / 2 + turret["eye"])))


def _points(world: World, m: Machine) -> list[list[float]]:
    """What there is to see of a machine: the middle of its hull and of its turret."""
    spec, frame = world.spec(m), axes(m.rot)
    points = [add(m.pos, scale(frame[2], spec.hull["hull_up"]))]
    if not m.turret_off:
        points.append(add(m.pos, to_world(frame, spec.turret_at)))
    return points


def _sees(world: World, lines: dict, key: tuple, own, at: list, far: float, pos, points: list) -> bool:
    """Whether the first of two units (their ids are ``key``), which is at ``own`` with its
    eye at ``at``, sees the second one at ``pos``, which shows ``far`` metres."""
    x, y, z = pos[0] - own[0], pos[1] - own[1], pos[2] - own[2]
    if x * x + y * y + z * z > far * far:
        return False
    held = lines.get(key)                   # nothing that stands still moves the ground between
    if held is None or held[0] != at or held[1] != points:
        held = lines[key] = (at, points, [None] * len(points))
    found = held[2]                         # by point: whether the line is open, None as long as nobody asked
    for i, p in enumerate(points):
        if found[i] is None:
            found[i] = _open(world, at, p)
        if found[i] and not _wreck_between(world, at, p, key):
            return True
    return False


def clear_line(world: World, a: list, b: list, ignore: tuple = ()) -> bool:
    """Whether one can see from ``a`` to ``b``: past the ground, houses, more than
    ``wood_depth`` metres of wood, and wrecks (but not those in ``ignore``)."""
    return _open(world, a, b) and not _wreck_between(world, a, b, ignore)


def _open(world: World, a, b) -> bool:
    low = (a, b)
    if world.planes:                        # one flies over woods, and looks over them
        from .air import low_end
        low = low_end(world, a, b)
    return (over_ground(world.arena, a, b) and wood_between(world.arena, *low) <= world.catalog["sight"]["wood_depth"]
            and ray_houses(world, a, b) is None and (not world.works or works.open_line(world, a, b)))


def over_ground(arena: Arena, a, b, sag: float = 0.0) -> bool:
    """Whether the line clears the ground, looked at once every grid cell. With
    ``sag`` it is an arc that rises this far above the straight line's middle. Every
    fourth place first, then those between: what is in the way is mostly wider than that. The ground
    itself is worked out only where the line is not above the whole cell (``Arena.tops``)."""
    x, y, z = a
    dx, dy, dz = b[0] - x, b[1] - y, b[2] - z
    count = int(sqrt(dx * dx + dy * dy) / STEP) + 1
    heights, tops, cell, top = arena.heights, arena.tops, arena.cell, arena.n - 1
    for first in (2, 4, 1, 3):
        for k in range(first, count, 4):
            t = k / count
            u, v = (x + dx * t) / cell, (y + dy * t) / cell
            if u < 0 or v < 0 or u >= top or v >= top:
                continue
            i, j = int(u), int(v)
            line = z + dz * t
            if sag:
                line += 4 * sag * t * (1 - t)
            if line > tops[j][i]:
                continue
            u -= i
            v -= j
            low, high = heights[j], heights[j + 1]
            if (low[i] * (1 - u) + low[i + 1] * u) * (1 - v) + (high[i] * (1 - u) + high[i + 1] * u) * v > line:
                return False
    return True


def wood_between(arena: Arena, a, b) -> float:
    """Metres of the line that lie inside woods."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = dx * dx + dy * dy
    total = 0.0
    if square == 0:
        return total
    for wood in arena.woods:
        x, y, r = wood["x"] - a[0], wood["y"] - a[1], wood["r"]
        t = (x * dx + y * dy) / square
        gx, gy = x - dx * t, y - dy * t
        gap = r * r - gx * gx - gy * gy
        if gap > 0:
            half = sqrt(gap / square)
            total += max(0.0, min(1.0, t + half) - max(0.0, t - half))
    return total * sqrt(square)


def _wreck_between(world: World, a, b, ignore: tuple) -> bool:
    d = sub(b, a)
    square = d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
    for m in world.machines.values():
        if m.status == FIGHTING or m.id in ignore:
            continue
        x, y, z = sub(m.pos, a)
        t = (x * d[0] + y * d[1] + z * d[2]) / square if square > 0 else 0.0
        t = 0.0 if t < 0 else (1.0 if t > 1 else t)
        x, y, z = x - d[0] * t, y - d[1] * t, z - d[2] * t
        if x * x + y * y + z * z > 25:
            continue
        for name, centre, frame, half in boxes(world, m):
            if name != "barrel" and ray_box(a, d, centre, frame, half) is not None:
                return True
    return False


def _rounded(pos) -> list[float]:
    return [round(v, 2) for v in pos]


def works_seen(world: World, side: str) -> dict[str, list[float | None]]:
    """What a side sees now of field works that are damaged (contracts 11.2): what is left of each part, or None
    where it is whole or nobody looks. Works that show no damage are not in it."""
    out: dict[str, list[float | None]] = {}
    if not world.works:
        return out
    from . import foot
    rules, reach = world.catalog["works"], world.catalog["sight"]["base"]
    eyes = [eye(world, m) for m in world.fighting(side)] + [foot.eye(world, s) for s in world.squads_of(side)]
    for wid, parts in works.lie(world).works.items():
        whole = float(rules[parts[0].kind].get("strength", 1.0))
        told = [held if held < whole and any(_looks_at(world, at, part, reach) for at in eyes) else None
                for part, held in zip(parts, world.works[wid])]
        if any(held is not None for held in told):
            out[wid] = told
    return out


def _looks_at(world: World, at: list, part: "works.Part", reach: float) -> bool:
    """Whether an eye sees a part of a work: the line ends just before it, or it would block that itself."""
    dx, dy = at[0] - part.x, at[1] - part.y
    far = sqrt(dx * dx + dy * dy)
    if far > reach:
        return False
    near = part.r + 0.5
    return far <= near or clear_line(world, at, [part.x + dx / far * near, part.y + dy / far * near, part.ground + 1.0])
