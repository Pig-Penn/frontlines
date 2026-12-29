"""Whether the mortar and machine gun teams do their job, and a battle with them to watch (docs/battle-teams-plan.md, section 3).

    python tools/battle/teams.py bench [--seeds 40] [--only trench,cross]
    python tools/battle/teams.py show [--seed 2] [--rounds 10] [--runs-dir runs]

``bench``: small scenes without commanders on ground as the generator makes it, orders given once, and forty battles
in which one unit more fights beside ``combined`` against ``steady``. What "a friend sees" is seen throughout: the friend is a
closed tank that holds its fire, and its side is shown the target wherever the men would lie too low for its eyes.

``show``: a battle of infantry, red with the two heavy teams and blue with the light ones. Tanks and riflemen are led by the scripted commanders
``combined`` and ``steady``; the teams by ``Teams`` here.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from math import atan2, cos, hypot, pi, sin
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import crewed, foot, parts, runner, sight, sim, works  # noqa: E402
from frontlines.battle.arena import generate_arena  # noqa: E402
from frontlines.battle.commanders import ScriptedCommander  # noqa: E402
from frontlines.battle.digging import dig  # noqa: E402
from frontlines.battle.model import FIGHTING, Force  # noqa: E402
from frontlines.battle.orders import check_orders  # noqa: E402

TEAMS = ("mortar", "heavy_mortar", "light_mg", "heavy_mg")
MG = ("light_mg", "heavy_mg")
TANK = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium", "gun": "75l",
        "armour": {"hull": {"front": 80, "side": 30, "rear": 20}, "turret": {"front": 90, "side": 35, "rear": 20}}}
STAY = {"action": "hold", "fire": "free", "speed": "full"}
QUIET = {**STAY, "fire": "hold"}


NAMES = {"rifles": "Rifles", "mortar": "Light mortar", "heavy_mortar": "Heavy mortar", "light_mg": "Light MG", "heavy_mg": "Heavy MG"}


def men(weapon: str) -> dict:
    return {"name": NAMES[weapon], "hull": "squad", "weapon": weapon}


def add(catalog: dict, force: Force, uid: str, design: dict, x: float, y: float, heading: float) -> None:
    squad = design["hull"] == "squad"
    spec, bad = (parts.make_squad if squad else parts.make_spec)(catalog, design)
    assert spec, bad
    (force.squad_specs if squad else force.specs)[spec.name] = spec
    (force.squads if squad else force.machines).append({"id": uid, "design": spec.name, "x": x, "y": y, "heading": heading})


# -- set scenes ----------------------------------------------------------------------------

class Ground:
    """One battlefield, and random places on it that are good for something."""

    def __init__(self, seed: int):
        self.catalog = parts.load_catalog(teams=True)
        self.catalog["end"].update(round_s=20, quiet_s=1e9, hill_s=1e9, stranded_s=1e9, rounds=1000)
        self.arena, self.rng, self.seed = generate_arena(seed), random.Random(f"teams:{seed}"), seed
        dig(self.arena, self.catalog)
        self.empty = sim.new_world(self.catalog, self.arena, {s: Force(s, {}, [], []) for s in "ab"}, seed)

    def open(self, x: float, y: float) -> bool:
        a = self.arena
        return 40 < x < a.size - 40 and 40 < y < a.size - 40 and not a.in_wood(x, y) and not any(
            hypot(h["x"] - x, h["y"] - y) < 18 for h in a.houses) and not any(hypot(w["x"] - x, w["y"] - y) < 20 for w in a.works)

    def line(self, x, y, up, tx, ty, over) -> bool:
        return sight.clear_line(self.empty, [x, y, self.arena.height(x, y) + up], [tx, ty, self.arena.height(tx, ty) + over])

    def about(self, x: float, y: float, near: float, far: float, good=lambda px, py: True):
        """A random open place between so near and so far, or None."""
        for _ in range(400):
            way, out = self.rng.uniform(-pi, pi), self.rng.uniform(near, far)
            px, py = x + out * cos(way), y + out * sin(way)
            if self.open(px, py) and good(px, py):
                return px, py
        return None

    def somewhere(self):
        return next(p for p in iter(lambda: (self.rng.uniform(200, 824), self.rng.uniform(200, 824)), None) if self.open(*p))

    def world(self, a: list, b: list):
        forces = {}
        for side, group in (("a", a), ("b", b)):
            force = forces[side] = Force(side, {}, [], [])
            for i, (design, (x, y), to) in enumerate(group):
                add(self.catalog, force, f"{side}{i + 1}", design, x, y, atan2(to[1] - y, to[0] - x))
        return sim.new_world(self.catalog, self.arena, forces, self.seed)


def play(world, seconds: float, orders: dict | None = None, shown: tuple = (), until=None) -> list[dict]:
    """Play on; the other side of ``shown`` units sees them all the time."""
    events, look, end = [], sight.update, world.t + seconds
    sides = {}
    for uid, order in (orders or {}).items():
        sides.setdefault(uid[0], {})[uid] = order

    def seen(w):
        told = look(w)
        for uid in shown:
            unit, side = w.squads[uid], "b" if uid[0] == "a" else "a"
            if unit.status == FIGHTING and not w.known[side].get(uid, {}).get("seen"):
                w.known[side][uid] = {"seen": True, "t": w.t, "pos": foot.middle(w, unit), "vel": foot.pace(unit), "status": FIGHTING,
                                      "by": [m.id for m in w.fighting(side)][:1], "men": len(unit.up()), "weapon": w.unit_spec(uid).weapon}
                w.known[side] = {k: w.known[side][k] for k in sorted(w.known[side])}
        return told

    sim.sight.update = seen
    try:
        while world.t < end - 0.01 and world.outcome is None:
            for uid, order in sides.get("a", {}).items():
                assert check_orders(world, "a", {"orders": [{"units": [uid], **order}]})[1] == []
            events += sim.play_round(world, {"a": sides.get("a", {}), "b": sides.get("b", {})}).events
            sides = {}
            if until is not None and until(events):
                break
    finally:
        sim.sight.update = look
    return events


def first(events: list, **what) -> float | None:
    return next((e["t"] for e in events if all(e.get(k) == v for k, v in what.items())), None)




def in_work(seed: int, weapon: str, kind: str, seconds: int) -> dict | None:
    """A mortar 400 m, the light one 250 m, from a rifle squad in a trench or a bunker."""
    g, far = Ground(seed), 250 if weapon == "mortar" else 400
    spots = [w for w in g.arena.works if w["kind"] == kind]
    g.rng.shuffle(spots)
    for work in spots:
        at = (work["x"], work["y"])
        friend = g.about(*at, 130, 250, lambda x, y: g.line(x, y, 2.3, *at, 1.5) and abs(
            foot.wrap(atan2(y - at[1], x - at[0]) - work["heading"])) < 0.8)
        tube = friend and g.about(*at, far - 10, far + 10, lambda x, y: hypot(x - friend[0], y - friend[1]) > 60)
        if tube:
            break
    else:
        return None
    way = work["heading"]
    begin = (at[0] - 12 * cos(way), at[1] - 12 * sin(way))
    world = g.world([(men(weapon), tube, at), (TANK, friend, at)], [(men("rifles"), begin, friend)])
    play(world, 40, {"a1": QUIET, "a2": QUIET, "b1": {"action": "move", "to": [*at], "fire": "hold", "speed": "full"}}, ("b1",))
    squad, began = world.squads["b1"], None
    if squad.mind.get("post", {}).get("work") != work["id"]:
        return None
    play(world, 40, {"a1": {**STAY, "fire": "return"}}, ("b1",))
    began, left0 = world.t, len(squad.up())
    holds = lambda: sum(works.inside(world, m.x, m.y) is not None for m in squad.up()) > len(squad.up()) / 2  # noqa: E731
    events, out = [], None
    for k in range(seconds // 20):
        events += play(world, 20, {"a1": STAY} if k == 0 else None, ("b1",))
        if out is None and (squad.status != FIGHTING or not holds()):
            out = world.t - began
        if world.squads["a1"].team["rounds"] == 0:
            break
    whole = g.catalog["works"][kind].get("strength")
    return {"out": out, "lost": left0 - len(squad.up()), "bombs": g.catalog["small_arms"][weapon]["carries"] - world.squads["a1"].team["rounds"],
            "pinned": first(events, type="pinned", unit="b1") is not None,
            "work": min(world.works[work["id"]]) / whole if whole else None}


def crest(seed: int, weapon: str, far: float = 250) -> dict | None:
    """A mortar and a squad that it cannot see."""
    g = Ground(seed)
    for _ in range(60):
        at = g.somewhere()
        tube = g.about(*at, far - 10, far + 10, lambda x, y: not g.line(x, y, 1.6, *at, 1.0))
        friend = tube and g.about(*at, 120, 250, lambda x, y: g.line(x, y, 2.3, *at, 0.8) and hypot(x - tube[0], y - tube[1]) > 50)
        if friend:
            break
    else:
        return None
    world = g.world([(men(weapon), tube, at), (TANK, friend, at)], [(men("rifles"), at, friend)])
    play(world, 40, {"a1": {**STAY, "fire": "return"}, "a2": QUIET, "b1": QUIET}, ("b1",))
    began, events = world.t, play(world, 60, {"a1": STAY}, ("b1",))
    on = first(events, type="pinned", unit="b1")
    return {"pinned": on is not None or world.squads["b1"].status != FIGHTING, "after": on and on - began, "lost": 8 - len(world.squads["b1"].up())}


def past(seed: int, weapon: str) -> dict | None:
    """A squad walks past a mortar for a minute."""
    g, far = Ground(seed), 400 if weapon == "heavy_mortar" else 250
    for _ in range(60):
        at = g.somewhere()
        tube = g.about(*at, far - 10, far + 10)
        if not tube:
            continue
        way = atan2(at[1] - tube[1], at[0] - tube[0]) + pi / 2
        ends = [(at[0] + s * 75 * cos(way), at[1] + s * 75 * sin(way)) for s in (-1, 1)]
        friend = g.about(*at, 150, 250, lambda x, y: hypot(x - tube[0], y - tube[1]) > 60 and g.line(x, y, 2.3, *at, 0.8))
        if friend and all(g.open(*e) for e in ends):
            break
    else:
        return None
    world = g.world([(men(weapon), tube, at), (TANK, friend, at)], [(men("rifles"), ends[0], ends[1])])
    play(world, 40, {"a1": {**STAY, "fire": "return"}, "a2": QUIET, "b1": QUIET}, ("b1",))
    play(world, 80, {"a1": STAY, "b1": {"action": "move", "to": [*ends[1]], "fire": "hold", "speed": "careful"}}, ("b1",),
         lambda events: first(events, type="arrived", unit="b1") is not None)
    return {"lost": 8 - len(world.squads["b1"].up())}


def cross(seed: int, weapon: str, far: float = 200, shown: tuple = ()) -> dict | None:
    """A rifle squad goes ``far`` metres over open ground at a team, or at another rifle squad."""
    g = Ground(seed)
    for _ in range(200):
        at = g.somewhere()
        start = g.about(*at, far - 5, far + 5, lambda x, y: all(
            not g.arena.in_wood(at[0] + k * (x - at[0]), at[1] + k * (y - at[1])) and
            g.line(*at, 0.9, at[0] + k * (x - at[0]), at[1] + k * (y - at[1]), 1.0) for k in (0.2, 0.4, 0.6, 0.8, 1.0)))
        if start:
            break
    else:
        return None
    world = g.world([(men(weapon), at, start)], [(men("rifles"), start, at)])
    play(world, 40, {"a1": {**STAY, "fire": "return"}, "b1": QUIET})
    squad, began = world.squads["b1"], world.t
    me, near, hit = world.squads["a1"], [far], None
    events = []
    for k in range(6 if far < 300 else 9):
        events += play(world, 20, {"a1": STAY, "b1": {"action": "move", "to": [*at], "fire": "free", "speed": "full"}} if k == 0 else None, shown)
        x, y = squad.at() if squad.up() else start
        near.append(hypot(x - at[0], y - at[1]))
        if squad.status != FIGHTING or me.status != FIGHTING:
            break
    pins = first(events, type="pinned", unit="b1", state="on")
    return {"stopped": squad.status != FIGHTING or pins is not None, "after": pins and pins - began, "beaten": squad.status != FIGHTING,
            "lost": 8 - len(squad.up()), "near": min(near), "held": me.status == FIGHTING}


def tank(seed: int, weapon: str) -> dict | None:
    """A tank that is sent against a team 300 m off."""
    g = Ground(seed)
    for _ in range(100):
        at = g.somewhere()
        start = g.about(*at, 280, 320, lambda x, y: g.line(x, y, 2.3, *at, 0.8))
        if start:
            break
    else:
        return None
    world = g.world([(men(weapon), at, start)], [(TANK, start, at)])
    play(world, 200, {"a1": STAY, "b1": {"action": "attack", "target": "a1", "fire": "free", "speed": "full"}}, ("a1",),
         lambda events: world.squads["a1"].status != FIGHTING)
    return {"beaten": world.squads["a1"].status != FIGHTING, "lost": 3 - len(world.squads["a1"].up()),
            "tank": world.machines["b1"].status == FIGHTING, "t": world.t}


# -- in a battle ------------------------------------------------------------------------------

def _weapon(view, squad) -> str:
    return view.squad_specs[squad.spec.split(":", 1)[1]].weapon


class Teams:
    """Leads a side as a scripted commander does, and its teams by a rule of thumb: machine guns up on the hill,
    from where they see what is behind it, mortars to where they reach the hill, and on to the enemy when he is elsewhere."""

    kind = "scripted"

    def __init__(self, style: str, build: dict | None = None, also: tuple = ()):
        """``also``: ids of other squads that it leads as it does machine guns, unknown to the scripted commander."""
        self.style, self.leader, self.made, self.also = style, ScriptedCommander(style), build, also
        self.leader.brings = None               # it brings and leads none itself

    def build(self, catalog, arena, side) -> dict:
        return self.leader.build(catalog, arena, side) if self.made is None else self.made[side](arena)

    @staticmethod
    def arm(view, squad) -> dict:
        """The weapon of a team; of other men the one that reaches furthest."""
        arms = view.catalog["small_arms"]
        return arms[_weapon(view, squad)] if squad.team is not None else max((arms[man.gun] for man in squad.men), key=lambda gun: gun["reach"])

    def command(self, view) -> dict:
        mine = [s for s in view.squads if s.team is not None or s.id in self.also]
        view.squads = [s for s in view.squads if s not in mine]
        said = self.leader.command(view)
        hill, sign = view.arena.hill, 1 if view.side == "a" else -1
        soft = [e for uid, e in view.known.items() if e["status"] == FIGHTING and "men" in e]
        guns = [s for s in mine if "he" not in self.arm(view, s)]
        for squad in mine:
            if squad.status != FIGHTING:
                continue
            gun, (x, y) = self.arm(view, squad), squad.at()
            foes = sorted((hypot(e["pos"][0] - x, e["pos"][1] - y), e["pos"][0], e["pos"][1]) for e in soft)
            order = None
            if "he" in gun:
                near, far = crewed.throws(view.catalog, gun)
                if view.round == 0 or view.round % 3 == 0 and not any(near < d < far for d, _, _ in foes):
                    to = foes[0][1:] if foes and view.round else (hill["x"], hill["y"])
                    order = {"action": "attack", "to": [*to]}
            elif view.round == 0:
                k = guns.index(squad)
                order = {"action": "move", "to": [hill["x"] - sign * 12, hill["y"] + (k - (len(guns) - 1) / 2) * 60]}
            elif view.round % 4 == 0 and not any(d < gun["reach"] for d, _, _ in foes) and foes:
                order = {"action": "attack", "to": [*foes[0][1:]]}
            if order:
                said["orders"].append({"units": [squad.id], **order, "fire": "free", "speed": "full"})
        return said


POINTS = ("rifles", *TEAMS)


def beside(seed: int, weapon: str) -> dict:
    """A battle of ``combined``, with one unit more, against ``steady``: points it put out, by whom they were lost."""
    catalog = parts.load_catalog(teams=True)
    arena = generate_arena(seed)
    dig(arena, catalog)
    own = "b" if seed % 2 else "a"
    leaders = {side: Teams("combined", also=("x1",)) if side == own else Teams("steady") for side in "ab"}
    forces = {s: parts.check_force(catalog, arena, s, leaders[s].build(catalog, arena, s)) for s in "ab"}
    x = 366.0 if own == "a" else arena.size - 366.0         # where infantry may start
    add(catalog, forces[own], "x1", men(weapon), x, arena.hill["y"] + 70, 0.0 if own == "a" else pi)
    world, last = sim.new_world(catalog, arena, forces, seed), None
    cost = {uid: world.unit_spec(uid).cost for uid in (*world.machines, *world.squads)}
    done, broken, fielded = {"x1": 0.0, "rest": 0.0}, set(), sum(v for k, v in cost.items() if world.unit(k).side == own) - cost["x1"]
    while world.outcome is None:
        accepted = {}
        for side in "ab":
            view = sim.view_of(world, side, last)
            accepted[side] = check_orders(world, side, leaders[side].command(view))[0]
        for e in sim.play_round(world, accepted).events:
            uid = e.get("unit")
            if uid in cost and world.unit(uid).side != own and e.get("by") in cost and world.unit(e["by"]).side == own:
                who = "x1" if e["by"] == "x1" else "rest"
                if e["type"] == "man" and e["state"] == "down" and uid not in broken:
                    done[who] += cost[uid] / len(world.squads[uid].men)
                elif e["type"] == "status" and uid not in broken:
                    broken.add(uid)
                    squad = world.squads.get(uid)
                    done[who] += cost[uid] if squad is None else cost[uid] * len(squad.up()) / len(squad.men)
    me = world.squads["x1"]
    return {"done": done["x1"], "cost": cost["x1"], "back": done["x1"] / cost["x1"], "rest": done["rest"] / fielded, "lost": me.status != FIGHTING, "rounds": (me.team or {}).get("rounds"),
            "won": world.outcome["winner"] == own}


def share(rows: list, test) -> str:
    good = sum(bool(test(r)) for r in rows)
    return f"{good} of {len(rows)}"


def mean(rows: list, key: str) -> float:
    values = [r[key] for r in rows if r[key] is not None]
    return sum(values) / max(1, len(values))


def margin(rows: list, key: str) -> float:
    """Two standard errors of the mean."""
    values, middle = [r[key] for r in rows], mean(rows, key)
    return 2 * (sum((v - middle) ** 2 for v in values) / max(1, len(values) - 1) / max(1, len(values))) ** 0.5


SCENES = {
    "trench": (("heavy_mortar", "mortar"), lambda s, w: in_work(s, w, "trench", 120),
               lambda r: f"beaten or out within 120 s: {share(r, lambda x: x['out'] is not None)}; pinned {share(r, lambda x: x['pinned'])}; "
                         f"men lost {mean(r, 'lost'):.1f}, bombs {mean(r, 'bombs'):.0f}"),
    "bunker": (("heavy_mortar",), lambda s, w: in_work(s, w, "bunker", 240),
               lambda r: f"cracked or broken: {share(r, lambda x: x['work'] <= 0.5)}; what is left of it {mean(r, 'work'):.2f}; "
                         f"men lost {mean(r, 'lost'):.1f}, bombs {mean(r, 'bombs'):.0f}"),
    "crest": (("mortar", "heavy_mortar"), lambda s, w: crest(s, w, 250 if w == "mortar" else 400),
              lambda r: f"pinned within 60 s: {share(r, lambda x: x['pinned'])}, after {mean(r, 'after'):.0f} s; men lost {mean(r, 'lost'):.1f}"),
    "past": (("mortar", "heavy_mortar"), past, lambda r: f"men lost of eight: {mean(r, 'lost'):.2f}"),
    "cross": (("heavy_mg", "light_mg", "rifles"), cross,
              lambda r: f"pinned or beaten: {share(r, lambda x: x['stopped'])}, pinned after {mean(r, 'after'):.0f} s; beaten {share(r, lambda x: x['beaten'])}, "
                        f"men lost {mean(r, 'lost'):.1f}, came to {mean(r, 'near'):.0f} m; it held {share(r, lambda x: x['held'])}"),
    "far": (("heavy_mg", "light_mg", "rifles"), lambda s, w: cross(s, w, 350, ("b1",)),
            lambda r: f"from 350 m, seen by a friend: pinned after {mean(r, 'after'):.0f} s in {share(r, lambda x: x['stopped'])}; beaten {share(r, lambda x: x['beaten'])}, "
                      f"men lost {mean(r, 'lost'):.1f}, came to {mean(r, 'near'):.0f} m; it held {share(r, lambda x: x['held'])}"),
    "tank": (TEAMS, tank, lambda r: f"beaten by the tank: {share(r, lambda x: x['beaten'])}, men lost {mean(r, 'lost'):.1f}, at {mean(r, 't'):.0f} s"),
    "beside": (POINTS, beside, lambda r: f"points put out for a point spent: {mean(r, 'back'):.2f} +- {margin(r, 'back'):.2f} ({mean(r, 'done'):.0f} a battle), the force about it {mean(r, 'rest'):.2f}; "
                                         f"lost in {share(r, lambda x: x['lost'])}, side won {share(r, lambda x: x['won'])}, fired {mean(r, 'rounds'):.0f}"),
}


def one(job: tuple) -> dict | None:
    scene, seed, weapon = job
    return SCENES[scene][1](seed, weapon)


def bench(seeds: int, only: list[str]) -> None:
    jobs = [(scene, seed, weapon) for scene in only for weapon in SCENES[scene][0] for seed in range(26001, 26001 + seeds)]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 4) - 4)) as pool:
        rows = dict(zip(jobs, pool.map(one, jobs)))
    for scene in only:
        for weapon in SCENES[scene][0]:
            got = [r for job, r in rows.items() if job[0] == scene and job[2] == weapon]
            fit = [r for r in got if r is not None]
            print(f"{scene:8}{weapon:14}{SCENES[scene][2](fit)}" + (f"   ({len(got) - len(fit)} seeds without a place for it)" if len(fit) < len(got) else ""),
                  flush=True)


# -- to watch -----------------------------------------------------------------------------------

def _force(side: str):
    """Four designs and eight units is all a force may have: red gets the heavy teams, blue the light ones, and both riflemen and a tank."""
    gun, tube = ("heavy_mg", "heavy_mortar") if side == "a" else ("light_mg", "mortar")

    def build(arena) -> dict:
        sign, hill = 1 if side == "a" else -1, arena.hill
        front, rear = (366.0, 200.0) if side == "a" else (arena.size - 366.0, arena.size - 200.0)
        row = [("Tank", rear, 0), ("rifles", front, -90), ("rifles", front, 0), ("rifles", front, 90), (gun, front - 25 * sign, -50),
               (gun, front - 25 * sign, 50), (tube, front - 90 * sign, -40), (tube, front - 90 * sign, 40)]
        return {"designs": [TANK, men("rifles"), men(gun), men(tube)], "plan": "Machine guns on the hill, mortars behind it.",
                "force": [{"design": NAMES.get(name, name), "at": [x, min(arena.size - 30, max(30.0, hill["y"] + out))]} for name, x, out in row]}
    return build


def show(seed: int, rounds: int, runs_dir: str) -> None:
    made = {s: _force(s) for s in "ab"}
    leaders = {"a": Teams("combined", made), "b": Teams("steady", made)}
    specs = {s: {"kind": "scripted", "strategy": leaders[s].style} for s in "ab"}
    root, name, n = Path(runs_dir), f"teams-{seed}", 2
    while (root / name).exists():
        name, n = f"teams-{seed}-{n}", n + 1
    run = runner.create_battle(root, name, seed, specs, leaders, rounds, teams=True)
    for side, saved in runner.read_json(run / "forces.json").items():
        for refused in saved["rejections"] if side in ("a", "b") else ():
            print(side, refused)
    out = runner.play_battle(run, leaders, lambda data: print(f"round {data['round']}", flush=True))["outcome"]
    print(f"{run}: {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_subparsers(dest="what", required=True)
    b = what.add_parser("bench")
    b.add_argument("--seeds", type=int, default=40)
    b.add_argument("--only", default=",".join(SCENES))
    s = what.add_parser("show")
    s.add_argument("--seed", type=int, default=2)
    s.add_argument("--rounds", type=int, default=10)
    s.add_argument("--runs-dir", default="runs")
    args = parser.parse_args()
    if args.what == "bench":
        bench(args.seeds, args.only.split(","))
    else:
        show(args.seed, args.rounds, args.runs_dir)


if __name__ == "__main__":
    main()
