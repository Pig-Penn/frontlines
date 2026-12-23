"""Men with rockets or AT rifles go for a machine that can drive (docs/battle-infantry-contracts.md section 12.11).

``foot`` asks ``hunt`` twice a second for a squad that attacks one. The squad looks for the
best place to fire from and the way to it that the enemy sees least of. A way that shows it for
only a few steps it takes at once. Before a longer stretch in the open it stops in the last cover
and waits there for a moment to run: when the tank's turret points elsewhere, or after a while when
nobody sees where it points and the stretch is short. What counts as seen is what ``sight`` would make out: a
squad that runs, from how far off, and past which ground, houses and woods.

All it remembers is in ``Squad.mind["hunt"]``: ``at`` whom it goes for, ``x`` and ``y`` where
that one was when it last thought about it (``t``), ``line`` when it could last have hit it from
its place, ``bad`` places where it could not, ``lost`` how often it came to where the target was
no more, ``way`` where that one went when last seen, ``fled`` if it has fallen back since it last
thought; and ``dash`` while it waits in the last cover:
``to`` the place it wants to get to, ``m`` metres in sight before that, ``since`` when it chose that.
"""

from __future__ import annotations

import heapq

from . import foot, rockets, route
from .maths import PI, atan2, axes, cos, length2, sin_cos, wrap
from .physics import ray_houses
from .sight import clear_line, over_ground, wood_between


class _Looked(route.Watched):
    """The grid of men, with every metre on which an enemy would make out men who run charged
    ``watched`` times over."""

    def __init__(self, world, eyes: list[tuple], times: float):
        rule = world.catalog["squads"]["move"]["route"]
        super().__init__(route.grid(world, men=True), eyes, {**rule, "watched": times, "beside": times},
                         world.physics.setdefault("looked", {}))
        self.world = world

    def _look(self, eye: tuple, x: float, y: float) -> int:
        return 1 if looks(self.world, eye, x, y) else 0


def looks(world, eye: tuple, x: float, y: float, lies: bool = False) -> bool:
    """Whether he who looks from ``eye`` (as ``eyes`` has it) makes out men who run or lie there.
    Wrecks are not asked for: what is found out here is kept, and they come and go."""
    ex, ey, ez, reach, fx, fy, arc = eye
    dx, dy = x - ex, y - ey
    far, arena, rule = length2(dx, dy), world.arena, world.catalog["squads"]["sight"]
    if lies:
        reach /= rule["upright"]
    if far > reach or dx * fx + dy * fy < arc * far:
        return False
    if far > reach * world.catalog["sight"]["in_wood"] and arena.in_wood(x, y):
        return False
    a, b = [ex, ey, ez], [x, y, arena.height(x, y) + rule["body"]["lie" if lies else "run"]]
    return over_ground(arena, a, b) and wood_between(arena, a, b) <= world.catalog["sight"]["wood_depth"] \
        and ray_houses(world, a, b) is None


def eyes(boss, uid: str | None = None, at=None) -> list[tuple]:
    """The known enemies a way should keep out of the sight of: from where and how far they would
    see the squad run. ``at`` is where ``uid`` is thought to be."""
    world, sight, own, out = boss.world, boss.world.catalog["sight"], boss.rule["sight"], []
    shows = 1.05 * sight["base"] * own["size"] * own["upright"]      # a little more than that is
    near = [foe for _, _, foe in boss.foes()[:int(boss.rule["fear"]["most"])]]
    for foe in near + ([uid] if uid is not None and uid not in near else []):
        x, y, z = boss.known[foe]["pos"]
        up = z - world.arena.height(x, y)
        if foe == uid and at is not None:
            x, y = at[0], at[1]
        m, reach, way = world.machines.get(foe), shows, (0.0, 0.0, -1.0)
        up += own["eyes"]["kneel"] if m is None else 0.0
        if m is not None:
            spec = world.spec(m)
            up += spec.turret_at[2] - spec.turret["height"] / 2 + spec.turret["eye"]
            reach *= 1.0 if spec.turret["open"] else sight["buttoned"]
            if spec.fixed:
                front = foot._footprint(world, m)
                way = (front[2], front[3], cos(spec.turret["arc"] + 0.1))
        x, y = float(int(x + 0.5)), float(int(y + 0.5))
        out.append((x, y, round(world.arena.height(x, y) + up, 1), reach, *way))
    return out


def way(boss, goal, watch: list[tuple], times: float) -> list[list[float]]:
    """The route from the middle of the squad to a place, itself included, on which a metre in
    sight costs ``times`` as much as another."""
    x, y = min(((man.x, man.y) for man in boss.squad.up()),
               key=lambda p: length2(p[0] - boss.mid[0], p[1] - boss.mid[1]))
    ground = _Looked(boss.world, watch, times)
    return [[x, y]] + [[float(p[0]), float(p[1])] for p in route._search(ground, (x, y), goal, [])]


def short_way(boss, goal, watch: list[tuple], times: float) -> list[list[float]]:
    """The same, but the plain way of men on foot if that would be too long a way round."""
    points = way(boss, goal, watch, times)
    return way(boss, goal, [], 1.0) if too_long(boss, points) else points


def too_long(boss, points: list) -> bool:
    """Whether this is a very long way round to where it leads."""
    metres, (x, y), (gx, gy) = 0.0, points[0], points[-1]
    for a, b in zip(points, points[1:]):
        metres += length2(b[0] - a[0], b[1] - a[1])
    return metres > farthest(boss, length2(gx - x, gy - y))


def farthest(boss, straight: float) -> float:
    """How long a way to a place may be that is ``straight`` metres off."""
    return boss.rule["stalk"]["detour"] * straight + boss.rule["stalk"]["spare"]


def shown(world, points: list, watch: list[tuple]) -> tuple[float, list[float] | None]:
    """How many metres of a way are in sight of somebody, and the last point before the first of them."""
    total, last, first = 0.0, None, None
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        far = length2(bx - ax, by - ay)
        pieces = int(far / 4) + 1
        for k in range(pieces):
            share = (k + 0.5) / pieces
            x, y = ax + (bx - ax) * share, ay + (by - ay) * share
            if any(looks(world, eye, x, y) for eye in watch):
                total += far / pieces
                first = first or last or [points[0][0], points[0][1]]
            else:
                last = [x, y]
    return total, first


def _flood(ground: _Looked, start, wanted: set, most: float) -> dict[int, tuple[float, float]]:
    """What the way to each node costs and how many metres it has, for those ``wanted`` that can
    be had for ``most``."""
    best: dict[int, float] = {}
    long: dict[int, float] = {}
    queue, left = [], len(wanted)
    for k in ground.near(*start):
        cost = ground.cost(*start, *ground.at(k))
        long[k] = length2(ground.at(k)[0] - start[0], ground.at(k)[1] - start[1])
        best[k] = 1.5 * long[k] if cost is None else cost
        heapq.heappush(queue, (best[k], k))
    done: dict[int, tuple[float, float]] = {}
    while queue and left > 0:
        cost, k = heapq.heappop(queue)
        if k in done:
            continue
        if cost > most:
            break
        done[k] = (cost, long[k])
        left -= k in wanted
        x, y = ground.at(k)
        for to, more in ground.ways[k]:
            total = cost + more
            if total < best.get(to, 1e18):
                best[to] = total
                long[to] = long[k] + length2(ground.at(to)[0] - x, ground.at(to)[1] - y)
                heapq.heappush(queue, (total, to))
    return done


# -- the hunt -------------------------------------------------------------------------

def hunt(boss, uid: str) -> None:
    """One look at the target and at what to do about it."""
    mind, rule, wait, t = boss.mind, boss.rule["stalk"], boss.gun["wait_s"], boss.t
    entry, note = boss.known[uid], mind.get("hunt")
    x, y = entry["pos"][0], entry["pos"][1]
    if note is None or note["at"] != uid:
        note = mind["hunt"] = {"at": uid, "x": x, "y": y, "bad": [], "t": t, "line": t, "lost": 0, "way": [0.0, 0.0]}
        close_in(boss, uid, note)
        return
    if note.pop("fled", False):
        close_in(boss, uid, note)
        return
    vx, vy = entry["vel"][0], entry["vel"][1]
    speed = length2(vx, vy)
    if entry["seen"]:
        note["lost"] = 0
        if speed > 0.5:
            note["way"] = [vx / speed, vy / speed]
    if length2(x - note["x"], y - note["y"]) > rule["moved"] and t - note["t"] > 2 * wait:
        note.update(x=x, y=y, bad=[], line=t)
        close_in(boss, uid, note)
        return
    if "go" in mind:
        return
    if "post" not in mind:
        boss.post(*boss.mid)
        return
    dash = note.get("dash")
    if dash is not None:
        if may_run(boss, uid, dash):
            note.pop("dash")
            note["line"] = t
            set_out(boss, uid, note, dash["to"])
        elif t - note["t"] > rule["look_s"]:                # it may have turned, or gone
            close_in(boss, uid, note)
        else:
            boss.keep_watch()
        return
    if could_hit(boss, uid):
        note["line"] = t
        mind.pop("still", None)
        return
    waited = t - max(note["line"], mind["post"]["t"] + 3)
    there = length2(x - boss.mid[0], y - boss.mid[1]) < boss.gun["reach"]
    if there and waited > wait and len(note["bad"]) < boss.rule["attack"]["tries"]:
        if entry["seen"] or not empty(boss, uid, note):
            note["bad"].append([mind["post"]["x"], mind["post"]["y"]])
        elif note["lost"] < boss.rule["attack"]["tries"]:
            note["lost"] += 1
            if note["way"] == [0.0, 0.0]:                   # tanks go back from men with rockets
                far = max(length2(x - boss.mid[0], y - boss.mid[1]), 1.0)
                note["way"] = [(x - boss.mid[0]) / far, (y - boss.mid[1]) / far]
        note["line"] = t
        close_in(boss, uid, note)
    elif waited > rule["look_s"] and t - note["t"] > rule["look_s"]:
        note["bad"] = []
        close_in(boss, uid, note)
    else:
        boss.keep_watch()


def set_out(boss, uid: str, note: dict, goal) -> None:
    """Go to a place chosen a while ago, or if the way there is a very long one by now, to another."""
    if too_long(boss, boss.way(goal, "hunt")):
        close_in(boss, uid, note)
    else:
        boss.mind.pop("still", None)
        boss.march(goal, "hunt")


def could_hit(boss, uid: str) -> bool:
    """Whether somebody with a rocket has the target before him, and more of it than its front."""
    tank = boss.mind.get("tank")
    return tank is not None and tank["at"] == uid and tank["odds"] >= boss.gun["fair"] \
        and any(man.mind.get("line") for man in boss.squad.up())


def empty(boss, uid: str, note: dict) -> bool:
    """Whether the squad looks at the place where the target ought to be, and it is not there."""
    to = target(boss, uid, note)
    return any(clear_line(boss.world, [man.x, man.y, boss.arena.height(man.x, man.y) + 1.0], to, (uid,))
               for man in boss.squad.up() if rockets.works(boss.world, man))


def goes_on(boss) -> bool:
    """Whether a squad that is shot at runs on: in the open if it is nearly across, under cover
    if the way ahead is covered too."""
    go = boss.mind.get("go")
    if go is None or go["why"] != "hunt":
        return False
    left, watch, bare = 0.0, eyes(boss), None
    while left < boss.rule["stalk"]["through"]:
        if go["s"] + left >= go["along"][-1]:
            return True
        x, y = foot._at(go, go["s"] + left)
        seen = any(looks(boss.world, eye, x, y) for eye in watch)
        if bare is not None and seen != bare:
            return bare
        bare, left = seen, left + 4
    return not bare


def may_run(boss, uid: str, dash: dict) -> bool:
    """Whether this is a moment to cross the open: the squad can be across before the tank has
    its machine gun round. Where nobody sees which way its turret points, it takes a chance
    on that, ``blind_s`` seconds after it chose the place at the earliest."""
    rule, m = boss.rule["stalk"], boss.world.machines[uid]
    if boss.squad.stress > boss.rule["nerves"]["free"]:
        return False
    if boss.known[uid]["seen"]:
        front = axes(m.rot)[0]
        off = abs(wrap(atan2(boss.mid[1] - m.pos[1], boss.mid[0] - m.pos[0]) - atan2(front[1], front[0]) - m.turret))
    else:
        off = rule["guess"] if boss.t - dash["since"] > rule["blind_s"] else 0.0
    return dash["m"] < longest(boss, uid, off)


def longest(boss, uid: str, off: float) -> float:
    """How many metres in sight men dare to run: what they can while the turret comes round by
    ``off``, and up to ``dares`` more if they have waited for long, sooner so if the target stands."""
    turret, react = boss.world.unit_spec(uid).turret, boss.world.catalog["small_arms"]["turret_mg"]["react_s"]
    rule, vel = boss.rule["stalk"], boss.known[uid]["vel"]
    waited = max(0.0, boss.t - boss.mind.get("still", boss.t) - rule["look_s"])
    bolder = rule["bolder"] * (1.0 if length2(vel[0], vel[1]) > rule["drives"] else rule["stands"])
    return rule["sneak"] + (off / turret["traverse"] + react) * boss.rule["move"]["run"] \
        + min(bolder * waited, rule["dares"])


def close_in(boss, uid: str, note: dict) -> None:
    """Choose a place and set out, as far as the last cover if the rest is too dangerous now."""
    mind, rule, t = boss.mind, boss.rule["stalk"], boss.t
    note.pop("dash", None)
    note["t"] = t
    to = target(boss, uid, note)
    watch = eyes(boss, uid, to)
    x, y, fires = lair(boss, uid, note["bad"], to, watch)
    metres, last = shown(boss.world, way(boss, (x, y), watch, rule["watched"]), watch)
    if fires and metres > longest(boss, uid, PI):           # there will be no moment for that
        x, y, fires = lair(boss, uid, note["bad"], to, watch, last)
        metres, last = shown(boss.world, way(boss, (x, y), watch, rule["watched"]), watch)
    goal, why = (x, y), "hunt"
    if length2(x - boss.mid[0], y - boss.mid[1]) >= 12:
        if metres > rule["sneak"]:
            dash = {"to": [x, y], "m": metres, "since": t}
            at_once = length2(last[0] - boss.mid[0], last[1] - boss.mid[1]) < 12
            if not fires or not at_once or not may_run(boss, uid, dash):
                goal, why = last, "wait"
                if fires:
                    note["dash"] = dash
                if at_once:                                 # and if this is no cover, to some
                    if any(looks(boss.world, eye, *boss.mid, True) for eye in watch):
                        goal = boss.hideaway(*boss.mid, [list(eye[:3]) for eye in watch])
    away = length2(goal[0] - boss.mid[0], goal[1] - boss.mid[1]) >= 12
    if away and fires and why == "hunt":
        mind.pop("still", None)
    else:                                                   # since when it waits
        mind.setdefault("still", t)
    if away:
        boss.march(goal, why)
        return
    mind.pop("go", None)
    if "post" in mind and mind["post"]["hide"] == hides(boss, why, goal):
        boss.keep_watch()                                   # nobody runs about before a tank for nothing
    else:
        boss.post(goal[0], goal[1], hides(boss, why, goal))


def hides(boss, why: str, at) -> bool:
    """Whether men who wait there should lie where they do not see the enemy: not in a wood,
    from which they see more than is seen of them."""
    return why == "wait" and not boss.arena.in_wood(at[0], at[1])


def target(boss, uid: str, note: dict) -> list[float]:
    """Where to look for it: where it was last seen, or if it is there no more, the way it went."""
    x, y, z = boss.aim_at(uid)
    if note["lost"] == 0 or note["way"] == [0.0, 0.0]:
        return [x, y, z]
    up, far, most = z - boss.known[uid]["pos"][2], note["lost"] * boss.rule["stalk"]["further"], boss.arena.size - 20
    x, y = min(max(x + far * note["way"][0], 20.0), most), min(max(y + far * note["way"][1], 20.0), most)
    return [x, y, boss.arena.height(x, y) + up]


def lair(boss, uid: str, bad: list, to: list, watch: list[tuple], last=None) -> tuple[float, float, bool]:
    """Where to fire at a tank from: to the side or rear of one that stands, within reach, in
    cover and with a line to it, and by a way that shows the squad little and is not a very long
    one round. For one that drives, cover not far off that it may come by. Everything counts in
    metres of the way there. The third is whether one can fire from there; if there is no such
    place, or none that can be got to, but only to ``last`` before it, it is the best cover
    towards the tank or the hill, where tanks go, or that point."""
    world, arena, rule, gun = boss.world, boss.arena, boss.rule["stalk"], boss.gun
    entry, foe = boss.known[uid], world.machines[uid]
    vx, vy = entry["vel"][0], entry["vel"][1]
    drives = entry["seen"] and length2(vx, vy) > rule["drives"]
    tx, ty = to[0] + (4 * vx if drives else 0.0), to[1] + (4 * vy if drives else 0.0)
    ground = _Looked(world, watch, rule["watched"])
    found = [boss.mid, boss.overlook(*boss.mid, boss.rule["post"]["near"])]
    for w in arena.woods:                                   # the sides of woods that look at it
        bearing, r = atan2(ty - w["y"], tx - w["x"]), max(w["r"] - 6, 1.0)
        for turn in (-1.2, -0.8, -0.4, 0.0, 0.4, 0.8, 1.2):
            s, c = sin_cos(bearing + turn)
            found.append((w["x"] + r * c, w["y"] + r * s))
    for house in arena.houses:
        found += boss.corners(house, tx, ty)
    if last is not None:
        found.append((last[0], last[1]))
    elif not drives:
        i, j, wide = int(tx / route.STEP), int(ty / route.STEP), int(gun["reach"] / route.STEP) + 1
        for b in range(max(1, j - wide), min(ground.n - 1, j + wide + 2)):
            for a in range(max(1, i - wide), min(ground.n - 1, i + wide + 2)):
                if length2(a * route.STEP - tx, b * route.STEP - ty) < gun["far"]:
                    found.append((a * route.STEP, b * route.STEP))
    places, wanted = [], set()
    for k, (x, y) in enumerate(found):
        walk, far = length2(x - boss.mid[0], y - boss.mid[1]), length2(tx - x, ty - y)
        if k > 1 and (not boss.inside(x, y, 14.0) or ground.house_on(x, y, x + 0.1, y, 1.0)
                      or (drives and walk > rule["walk"]) or far > rule["about"]):
            continue
        node = int(y / route.STEP + 0.5) * ground.n + int(x / route.STEP + 0.5)
        places.append((x, y, far, walk, node))
        wanted.add(node)
    ways = _flood(ground, boss.mid, wanted, rule["most"])
    mates = [s.mind["go"]["goal"] if "go" in s.mind else s.at() for s in world.squads_of(boss.squad.side)
             if s is not boss.squad]
    hill, fires, waits = arena.hill, [], []
    sight = world.catalog["sight"]                          # in a wood nobody sees men who lie further off:
    deep = min(gun["near"], 1.1 * sight["base"] * boss.rule["sight"]["size"] * sight["in_wood"])
    for k, (x, y, far, walk, node) in enumerate(places):
        if walk >= 12 and (node not in ways or ways[node][1] > farthest(boss, walk)):
            continue
        cost = ways[node][0] if walk >= 12 else walk
        for spot in bad:
            cost += rule["bad"] if length2(x - spot[0], y - spot[1]) < 25 else 0
        for spot in mates:
            cost += rule["mates"] if length2(x - spot[0], y - spot[1]) < 25 else 0
        if far <= gun["far"] or (drives and far <= gun["reach"]):
            close = deep if arena.in_wood(x, y) else gun["near"]
            fires.append((cost + rule["close"] * max(0.0, close - far), k, x, y, far))
        off = route._gap(x, y, tx, ty, hill["x"], hill["y"])        # from where it may drive
        waits.append((cost + rule["out"] * max(0.0, off - gun["near"]), k, x, y, far))
    for ranked, shoots in ((fires if last is None else [], True), (waits, False)):
        ranked.sort()
        best = None
        for cost, k, x, y, far in ranked:
            if best is not None and cost >= best[0]:
                break
            at = [x, y, arena.height(x, y) + 1.0]
            if shoots and not drives:
                if not clear_line(world, at, to, (uid,)):
                    continue
                cost += 5 * max(0.0, wood_between(arena, at, to) - rule["trees"])  # all of them have to see it
                if entry["seen"]:                           # how it stands is there to see
                    cost += rule["front"] * (1 - min(1.0, rockets.odds(world, at, foe, boss.arm) / (2 * gun["fair"])))
            cost += rule["bare"] * max(0.0, 1 - 2 * foot.cover(world, x, y, to))
            if best is None or cost < best[0]:
                best = (cost, x, y)
        if best is not None:
            return (*boss.free(best[1], best[2]), shoots)
    return (*boss.mid, False)
