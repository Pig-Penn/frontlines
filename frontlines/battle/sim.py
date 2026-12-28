"""A battle from start to end (docs/battle-contracts.md sections 8.1, 9, 10 and 12):
putting the forces on the field, playing a round tick by tick, and what a
commander may know.
"""

from __future__ import annotations

import copy
import pickle

from ..model import rng_for
from . import air, crew, crewed, damage, foot, mortars, physics, pilots, rockets, sea, sight, smallarms, works
from .maths import length2
from .model import DT, FIGHTING, SIDES, TICKS_PER_S, Bump, Force, Machine, RoundResult, Squad, View, World

FRAME_TICKS = 6
MEN_TICKS = 12


def copied(thing):
    """A deep copy of plain data or of the classes of ``model``. ``copy.deepcopy`` takes many
    times as long for the arena and the catalog, which every view has whole."""
    return pickle.loads(pickle.dumps(thing, pickle.HIGHEST_PROTOCOL))


def new_world(catalog: dict, arena, forces: dict[str, Force], seed: int) -> World:
    specs = {f"{side}:{name}": spec for side in SIDES for name, spec in sorted(forces[side].specs.items())}
    world = World(seed, catalog, arena, specs, {})
    works.start(world)
    for side in SIDES:
        for entry in forces[side].machines:
            key = f"{side}:{entry['design']}"
            spec = specs[key]
            pos, rot = physics.rest_pose(world, spec, entry["x"], entry["y"], entry["heading"]) if not sea.afloat(spec) else ([], [])
            # names in sorted order, as they come back from a saved state
            ammo = {kind: spec.ammo[kind] for kind in sorted(spec.ammo)}
            loaded = next((kind for kind in (spec.usual, *ammo) if ammo[kind] > 0), None)
            if loaded is not None:
                ammo[loaded] -= 1
            world.machines[entry["id"]] = Machine(
                entry["id"], side, key, pos, rot, parts={part: "ok" for part in spec.parts},
                crew={seat: "ok" for seat in sorted(spec.seats)}, ammo=ammo, loaded=loaded)
    if any(sea.afloat(spec) for spec in specs.values()):
        sea.start(world, forces)
    for side in SIDES:
        for name, spec in sorted(forces[side].squad_specs.items()):
            world.squad_specs[f"{side}:{name}"] = spec
        for entry in forces[side].squads:
            world.squads[entry["id"]] = foot.place(world, entry["id"], side, f"{side}:{entry['design']}",
                                                   entry["x"], entry["y"], entry["heading"])
    if world.boats:
        sea.embark(world, forces)
    air.start(world, forces)
    world.companies = {entry["id"]: entry["company"] for side in SIDES
                       for entry in (*forces[side].machines, *forces[side].squads, *forces[side].planes) if "company" in entry}
    world.tasks = {side: [dict(task) for task in forces[side].tasks] for side in SIDES if forces[side].tasks}
    return world


def play_round(world: World, orders: dict[str, dict]) -> RoundResult:
    """Play 30 seconds, or less if the battle ends. ``orders`` is, by side, what
    ``check_orders`` accepted; a machine without a new order keeps its old one."""
    if world.outcome is not None:
        raise ValueError("this battle is over")
    number = world.round + 1
    for side in SIDES:
        for uid, order in orders.get(side, {}).items():
            if uid in world.planes:
                pilots.new_order(world.planes[uid], copy.deepcopy(order))
            elif isinstance(world.unit(uid), Squad):
                foot.new_order(world.unit(uid), copy.deepcopy(order), world)
            else:
                crew.new_order(world.unit(uid), copy.deepcopy(order), world)
    think, harm, fires = (rng_for(world.seed, number, f"battle:{stream}")
                          for stream in ("crew", "damage", "burn"))
    events: list[dict] = []
    men = launchers = tubes = None
    # those aboard have their places in the files from the start of the round, also if they come ashore in it
    squads = [*world.squads.values(), *(u for u in world.aboard.values() if isinstance(u, Squad))]
    machines = [*world.machines.values(), *(u for u in world.aboard.values() if not isinstance(u, Squad))]
    crowd = (squads,) if world.boats else ()
    if any(rockets.heavy(world, squad) for squad in squads):
        launchers = rng_for(world.seed, number, "battle:rockets")
    teams = [squad for squad in squads if squad.team is not None]
    if any(crewed.is_mortar(world, squad) for squad in teams):
        tubes = rng_for(world.seed, number, "battle:mortars")
    flies = rng_for(world.seed, number, "battle:air") if world.planes else None
    floods = rng_for(world.seed, number, "battle:sea") if world.boats else None
    digs = rng_for(world.seed, number, "battle:works") if world.works else None
    if squads:
        walks, fight = (rng_for(world.seed, number, f"battle:{stream}") for stream in ("foot", "fire"))
        men = {"t0": round(world.t if world.tick == 0 else (world.tick + MEN_TICKS) / TICKS_PER_S, 3),
               "dt": MEN_TICKS / TICKS_PER_S,
               "ids": [f"{s.id}.{i + 1}" for s in squads for i in range(len(s.men))],
               "poses": [foot.poses(world, *crowd)] if world.tick == 0 else []}
        if teams:
            men["teams"] = {"ids": [s.id for s in teams], "poses": [crewed.poses(teams)] if world.tick == 0 else []}
    first = world.tick == 0                     # the battle's first frame shows it at rest
    poses = [_pose(machines)] if first else []
    start = world.tick + (0 if first else FRAME_TICKS)
    aloft = [air.pose(world)] if world.planes and first else []
    afloat = [sea.pose(world)] if world.boats and first else []
    for _ in range(int(world.catalog["end"]["round_s"] * TICKS_PER_S)):
        if world.tick % 12 == 0:
            events += sight.update(world)
            if world.planes:
                air.look(world)
        if world.tick % 6 == 0:
            if world.planes:
                events += air.think(world, flies)
            events += crew.think(world, think)
            if world.squads:
                events += foot.think(world, walks)
                if teams:
                    events += crewed.think(world)
            if launchers is not None:
                events += rockets.think(world, launchers)
            if tubes is not None:
                events += mortars.think(world, tubes)
            if world.works:
                events += works.crush(world)
        crashes: list = []
        if world.planes:
            crashes, told = air.step(world, DT)
            events += told
        found = physics.step(world, DT) + crashes
        world.tick += 1
        if world.torpedoes:
            events += sea.run(world, DT, floods)
        for thing in found:
            if isinstance(thing, Bump):
                events += damage.ram(world, thing, harm)
                continue
            if thing.what == "plane":
                events += air.hit(world, thing, flies)
                continue
            if thing.what != "machine":
                events.append({"type": "impact", "t": round(world.t, 3), "shell": thing.shell.id,
                               "pos": [round(v, 2) for v in thing.pos], "what": thing.what,
                               **({"work": thing.unit, "part": int(thing.box)} if thing.what == "work" else {})})
            if world.works:
                works.enters(world, thing, digs)
            crew.splash(world, thing)
            events += damage.hit(world, thing, harm)
            if world.squads:
                events += smallarms.blast(world, thing, fight)
            if world.works:                                 # last: what breaks now still kept this burst off
                events += works.struck(world, thing, digs)
        if world.tick % TICKS_PER_S == 0:
            if world.squads:
                events += smallarms.volley(world, fight)
            events += damage.burn(world, fires)
            if world.boats:
                events += sea.second(world, floods)
            if world.planes:
                events += air.second(world, flies)
            events += _hill(world)
            if world.squads:
                _strand(world)
            world.outcome = _outcome(world, number)
        if world.boats and world.tick % min(FRAME_TICKS, MEN_TICKS) == 0:
            sea.stow(world)
        if world.tick % FRAME_TICKS == 0:
            poses.append(_pose(machines))
            if world.planes:
                aloft.append(air.pose(world))
            if world.boats:
                afloat.append(sea.pose(world))
        if men is not None and world.tick % MEN_TICKS == 0:
            men["poses"].append(foot.poses(world, *crowd))
            if teams:
                men["teams"]["poses"].append(crewed.poses(teams))
        if world.outcome is not None:
            events.append({"type": "end", "t": round(world.t, 3), "outcome": copy.deepcopy(world.outcome)})
            break
    world.round = number
    frames = {"t0": round(start / TICKS_PER_S, 3), "dt": FRAME_TICKS / TICKS_PER_S,
              "ids": [m.id for m in machines], "poses": poses}
    planes = {**frames, "ids": list(world.planes), "poses": aloft} if world.planes else None
    boats = {**frames, "ids": list(world.boats), "poses": afloat} if world.boats else None
    return RoundResult(number, frames, events, men, planes, boats)


def _pose(machines: list[Machine]) -> list[float]:
    out: list[float] = []
    for m in machines:
        (x, y, z), (a, b, c, d) = m.pos, m.rot
        out += (round(x, 2), round(y, 2), round(z, 2), round(a, 4), round(b, 4), round(c, 4), round(d, 4),
                round(m.turret, 3), round(m.gun, 3))
    return out


# -- how it ends ---------------------------------------------------------------------

def _hill(world: World) -> list[dict]:
    """Once a second: who stands on the hill alone, and for how long. An enemy squad there
    stops the clock where it is (12.7)."""
    hill, on = world.arena.hill, []
    for side in SIDES:
        if any(not world.spec(m).fixed and m.id not in world.boats
               and length2(m.pos[0] - hill["x"], m.pos[1] - hill["y"]) <= hill["r"]
               for m in world.fighting(side)):
            on.append(side)
    holder, before = on[0] if len(on) == 1 else None, world.hill["side"]
    stopped, clock = world.hill.get("stopped"), 0.0
    if holder is not None and holder == before:             # a second counts if the clock ran as it began
        clock = world.hill["clock"] + (1.0 if stopped is None else 0.0)
    world.hill = {"side": holder, "clock": clock}
    now = _stopper(world, holder, stopped) if world.squads and holder is not None else None
    if now is not None:
        world.hill["stopped"] = now
    if holder == before and now == stopped:
        return []
    return [{"type": "hill", "t": round(world.t, 3), "side": holder, "clock": clock,
             **({"stopped": now} if now is not None else {})}]


def _stopper(world: World, holder: str, before: str | None) -> str | None:
    """The enemy squad that stops the holder's clock: with its middle on the hill and
    not pinned. The one that did goes on doing so as long as it can."""
    hill, found = world.arena.hill, []
    for squad in world.squads.values():
        if squad.side != holder and squad.status == FIGHTING and not squad.pinned and (squad.team is None or squad.team["up"] >= 1):
            x, y = squad.at()
            if length2(x - hill["x"], y - hill["y"]) <= hill["r"]:
                found.append(squad.id)
    return before if before in found else (found[0] if found else None)


def strength(world: World, side: str) -> int:
    """What a side's machines and squads that still fight cost, without its boats."""
    total = 0
    for m in world.fighting(side):
        total += world.spec(m).cost if m.id not in world.boats else 0
    for squad in world.squads_of(side):
        total += world.unit_spec(squad.id).cost
    for uid, unit in world.aboard.items():
        total += world.unit_spec(uid).cost if unit.side == side and unit.status == FIGHTING else 0
    return total


def _stronger(world: World, left: dict) -> str | None:
    if abs(left["a"] - left["b"]) <= world.catalog["end"]["draw_share"] * world.catalog["budget"]:
        return None
    return "a" if left["a"] > left["b"] else "b"


def _drives(world: World) -> bool:
    """Whether any machine on land, of either side, can still drive and has somebody in the driver's seat, or a boat brings somebody there."""
    if any(boat.cargo is not None and boat.cargo.status == FIGHTING and world.machines[uid].status == FIGHTING and damage.can_move(world.machines[uid])
           for uid, boat in world.boats.items()):
        return True
    return any(m.status == FIGHTING and m.id not in world.boats and damage.can_move(m) and m.crew["driver"] != "lost"
               for m in world.machines.values())


def _strand(world: World) -> None:
    """Notes since when nothing drives any more; a man who takes the driver's seat ends it."""
    if _drives(world):
        world.stranded = None
    elif world.stranded is None:
        world.stranded = world.t


def _stand_off(world: World, quiet: float) -> bool:
    """Nothing left that can drive or walk, and nobody has fired for a while."""
    if any(unit.status == FIGHTING for unit in (*world.squads.values(), *world.aboard.values())):
        return False
    return not _drives(world) and world.t - max(0.0, *(air.fired_down(m) for m in world.machines.values() if m.id not in world.boats)) >= quiet


def _with_planes(world: World, left: dict) -> dict:
    """Living planes and boats count too, but only for a side that still has something on the ground."""
    for side in SIDES:
        left[side] += air.cost(world, side) + sea.cost(world, side) if left[side] else 0
    return left


def _outcome(world: World, number: int) -> dict | None:
    rule = world.catalog["end"]
    left = {side: strength(world, side) for side in SIDES}
    winner = None
    if not (left["a"] and left["b"]):
        how = "destroyed"
        winner = next((side for side in SIDES if left[side]), None)
        _with_planes(world, left)
    elif world.hill["side"] is not None and world.hill["clock"] >= rule["hill_s"]:
        how, winner = "hill", world.hill["side"]
        _with_planes(world, left)
    elif world.tick >= rule["rounds"] * rule["round_s"] * TICKS_PER_S:
        how, winner = "time", _stronger(world, _with_planes(world, left))
    elif world.stranded is not None and world.t - world.stranded >= rule.get("stranded_s", float("inf")):
        how, winner = "stranded", _stronger(world, _with_planes(world, left))    # a battle begun before the rule has no such number
    elif _stand_off(world, rule["quiet_s"]):
        how, winner = "stalemate", _stronger(world, _with_planes(world, left))
    else:
        return None
    return {"type": how, "winner": winner, "turn": number, "t": round(world.t, 3), "left": left}


# -- what a commander may know ---------------------------------------------------------

OWN = ("shot", "part", "fire", "status", "explode", "stuck", "arrived", "falls_back", "backs_off",
       "burst", "man", "pinned", "duck", "takes", "team")
OWN_AIR = ("goes", "part", "fire", "drop")         # of the events of planes, ``what`` their own side is told
OWN_SEA = ("torpedo", "struck")    # and of those of boats; holes and the like it sees on the boat
SECRET = ("shell", "next", "vel", "turret")
THEIRS = SECRET + ("armour", "effective", "angle", "reason")


def known_events(events: list[dict], side: str, known: dict, seen: dict | None = None, sky: dict | None = None) -> list[dict]:
    """The events of a round a side may be told of (contracts section 8). ``known``
    is ``world.known[side]`` after the round, ``seen`` what it sees then of damaged field works, ``sky`` what it
    knows then of the enemy's planes."""
    out, sky = [], sky or {}
    for event in events:
        kind, uid = event["type"], event.get("unit")
        own = isinstance(uid, str) and uid.startswith(side)
        if kind in ("spotted", "lost_sight"):
            keep = event["side"] == side
        elif kind in ("hill", "end"):
            keep = True
        elif kind == "ram":
            keep = any(u is not None and u.startswith(side) for u in event["units"])
        elif kind == "hit":
            keep = own or (event["by"].startswith(side) and uid in known)
        elif kind == "status":
            keep = own or any(uid in table and table[uid]["status"] != FIGHTING for table in (known, sky))
        elif kind == "air":                                 # of enemy planes only that one of its own hit them
            keep = event["what"] in OWN_AIR if own else event["what"] == "hit" and (event["by"] or "").startswith(side) and uid in sky
        elif kind == "sea":                                 # of enemy boats only that a torpedo of its own struck one
            keep = event["what"] in OWN_SEA if own else event["what"] == "struck" and (event["by"] or "").startswith(side) and uid in known
        elif kind == "work":
            parts = (seen or {}).get(event["work"], [])
            keep = (event["by"] or "").startswith(side) or (event["part"] < len(parts) and parts[event["part"]] is not None)
        else:
            keep = own and kind in OWN
        if not keep:
            continue
        hidden = SECRET if own or kind not in ("hit", "status", "air") else THEIRS
        told = {key: copy.deepcopy(value) for key, value in event.items() if key not in hidden}

        def name(u):
            return u if u is None or u.startswith(side) or u in known or u in sky else None

        if "by" in told:                                    # who broke a work is not to be seen on it afterwards
            told["by"] = name(told["by"]) if kind != "work" or (told["by"] or "").startswith(side) else None
        if "stopped" in told:                               # the squad on the hill
            told["stopped"] = name(told["stopped"])
        if "units" in told:
            told["units"] = [name(u) for u in told["units"]]
        out.append(told)
    return out


def view_of(world: World, side: str, last: dict | None = None) -> View:
    """A copy of what a side knows. Its own machines are whole, but for what their
    crews cannot know: how wrong they judge a range, and who fired the shell that
    came from somebody the side has never seen. ``last`` is the file of the round
    just played, for what happened in it."""
    known = copied(world.known[side])
    named = {**known, **world.sky[side]}                  # its planes too
    for uid, entry in known.items():
        entry["hull"] = world.unit_spec(uid).hull_id
    machines = [copied(m) for m in (*world.machines.values(), *world.aboard.values()) if m.side == side and isinstance(m, Machine)]
    for m in machines:
        m.mind.pop("errors", None)
        m.mind.pop("sky", None)
        if "torpedo" in m.mind:
            m.mind["torpedo"].pop("wrong", None)
        if m.hit_by is not None and m.hit_by not in named and world.unit(m.hit_by).side != side:
            m.hit_by = None
    squads = [copied(s) for s in (*world.squads.values(), *world.aboard.values()) if s.side == side and isinstance(s, Squad)]
    for squad in squads:
        for man in squad.men:
            man.mind.pop("errors", None)
        squad.mind.get("lay", {}).pop("wrong", None)
        if squad.hit_by is not None and squad.hit_by not in named and world.unit(squad.hit_by).side != side:
            squad.hit_by = None
    planes = [copied(p) for p in world.planes.values() if p.side == side]
    for plane in planes:
        plane.mind.pop("wrong", None)
        if plane.hit_by is not None and plane.hit_by not in named and world.unit(plane.hit_by).side != side:
            plane.hit_by = None
    boats = [copied(b) for b in world.boats.values() if world.machines[b.id].side == side]
    for boat in boats:
        boat.cargo = boat.cargo and next(u for u in (*machines, *squads) if u.id == boat.cargo.id)
        if boat.aft is not None:
            boat.aft.mind.pop("errors", None)
            boat.aft.mind.pop("sky", None)
    hill = dict(world.hill)
    if hill.get("stopped") is not None and hill["stopped"] not in known and world.unit(hill["stopped"]).side != side:
        hill["stopped"] = None
    seen = sight.works_seen(world, side)
    return View(side=side, round=world.round, t=world.t, arena=copied(world.arena), catalog=copied(world.catalog),
                specs={spec.name: copied(spec) for key, spec in world.specs.items()
                       if key.startswith(f"{side}:")},
                machines=machines, known=known, hill=hill, last=_last(last, side, world.known[side], seen, world.sky[side]),
                squad_specs={key[2:]: copied(spec) for key, spec in world.squad_specs.items()
                             if key.startswith(f"{side}:")}, squads=squads,
                plane_specs={key[2:]: copied(spec) for key, spec in world.plane_specs.items() if key.startswith(f"{side}:")},
                planes=planes, boats=boats, sky=copied(world.sky[side]), works=seen,
                companies={uid: number for uid, number in world.companies.items() if uid.startswith(side)},
                tasks=[dict(task) for task in world.tasks.get(side, [])])


def _last(data: dict | None, side: str, known: dict, seen: dict, sky: dict) -> dict | None:
    if data is None:
        return None
    given = data["orders"][side]
    return {"round": data["round"], "orders": copy.deepcopy(given["accepted"]),
            "rejections": copy.deepcopy(given["rejections"]), "plan": given["plan"],
            "missed": given.get("model", {}).get("missed"),
            "events": known_events(data["events"], side, known, seen, sky)}
