"""Ways across the arena (docs/battle-contracts.md section 7.2): A* on a 16 m
grid that costs distance, slope and woods, keeps off houses, and goes round
what stands in the way. There is one grid for tracks, one for wheels, which
pay more for slopes and woods and go round every field work, and one for men, who pay for open ground and more
where known enemies look (section 12.3). The grids follow from the arena and the
catalog alone and are kept in ``World.physics``; the ways from a node are worked out when a
search first gets there. What changes in a battle is laid over a
grid for one search: ground that is looked at (``Watched``) or feared (``Feared``).
"""

from __future__ import annotations

import heapq
from math import sqrt

from . import works
from .maths import length2, sin_cos
from .model import World

STEP = 16.0
PAD = 4.5                   # from a house's wall to the middle of a machine passing it
TRACKS = {"steep": 0.4, "slope": 4, "lean": 3, "wood": 2.2}     # the steepest ground, what climbing and
#                             leaning cost, and how many metres outside a metre in a wood is worth
STANDING = 400.0            # what it costs to brush past something that stands there
PLAIN = {"open": 1.0, "pad": PAD, "by": 3.0, "guess": 1.0}      # what only men have otherwise: a metre in the
#                             open, how far off a house's wall a way keeps and may begin, and how eagerly the
#                             search makes for the goal
SHORT = 40.0                # metres that men go without looking for cover on the way
AHEAD = ((1, 0), (0, 1), (1, 1), (-1, 1))       # the neighbours to which a node keeps the cost of the way


class _Ways(dict):
    """By node of a grid the ways from there, as ``(node, cost)``. Each is worked out once, from
    the node that comes first to the other."""

    def __init__(self, grid: "Grid"):
        super().__init__()
        self.grid, self.ahead = grid, {}

    def __missing__(self, node: int) -> list[tuple[int, float]]:
        n = self.grid.n
        i, j, ways = node % n, node // n, []
        if 0 < i < n - 1 and 0 < j < n - 1:
            for k in (2, 1, 3, 0):
                other = node - AHEAD[k][1] * n - AHEAD[k][0]
                ways.append((other, self.costs(other)[k]))
            for k, cost in enumerate(self.costs(node)):
                ways.append((node + AHEAD[k][1] * n + AHEAD[k][0], cost))
        ways = self[node] = [way for way in ways if way[1] is not None]
        return ways

    def costs(self, node: int) -> list[float | None]:
        """What the ways from a node to those ``AHEAD`` of it cost. None leads onto the rim."""
        held = self.ahead.get(node)
        if held is None:
            n, held = self.grid.n, []
            i, j = node % n, node // n
            for di, dj in AHEAD:
                held.append(self.grid.cost(i * STEP, j * STEP, (i + di) * STEP, (j + dj) * STEP)
                            if 0 < i < n - 1 and 0 < j and 0 < i + di < n - 1 and j + dj < n - 1 else None)
            self.ahead[node] = held
        return held


class Grid:
    def __init__(self, arena, rule: dict = TRACKS, wheels: bool = False, men: bool = False):
        self.arena = arena
        self.steep, self.slope, self.lean, self.wood = (rule[key] for key in ("steep", "slope", "lean", "wood"))
        self.open, self.pad, self.by, self.guess = (rule.get(key, PLAIN[key]) for key in PLAIN)
        self.n = int(arena.size / STEP) + 1
        self.houses = []
        for house in arena.houses:
            s, c = sin_cos(house["heading"])
            self.houses.append((house["x"], house["y"], c, s, house["w"] / 2, house["d"] / 2,
                                length2(house["w"], house["d"]) / 2))
        self.houses += works.blocks(arena, wheels, men)
        self.hinders = works.hinders(arena, wheels, men)    # trenches for tracks, wire for men
        self.woods = [(wood["x"], wood["y"], wood["r"]) for wood in arena.woods]
        self.deep = self.wet = None         # on a coast: how low the ground may lie, and what is under water
        self.wade = self.dear = 0.0
        self.ways = _Ways(self)

    def shore(self, wade: float, dear: float) -> "Grid":
        """The same with the sea (section 15.3): no way through water deeper than ``wade``, and what is
        shallower costs ``dear`` times as much."""
        self.wet = self.arena.sea["level"]
        self.deep, self.wade, self.dear = self.wet - wade, wade, dear
        return self

    def at(self, node: int) -> tuple[float, float]:
        return node % self.n * STEP, node // self.n * STEP

    def cost(self, ax, ay, bx, by) -> float | None:
        """What a straight drive costs, in metres of flat ground; None if it
        cannot be done."""
        if self.house_on(ax, ay, bx, by, self.pad):
            return None
        arena, dx, dy = self.arena, bx - ax, by - ay
        far = length2(dx, dy)
        if far < 1e-6:
            return 0.0
        pieces = int(far / 8) + 1
        steep, climbs, leans, height = self.steep, self.slope, self.lean, arena.height
        mx, my, wooded = ax + dx / 2, ay + dy / 2, False
        for x, y, r in self.woods:                          # most ways are far from every wood
            reach = r + far
            if -reach < x - mx < reach and -reach < y - my < reach:
                wooded = True
        aside_x, aside_y = dy / far * 2, dx / far * 2
        total, before = 0.0, height(ax, ay)
        for k in range(1, pieces + 1):
            x, y = ax + dx * k / pieces, ay + dy * k / pieces
            here = height(x, y)
            slope = abs(here - before) * pieces / far
            if slope > steep or (self.wet is not None and here < self.deep):
                return None
            lean = abs(height(x - aside_x, y + aside_y) - here) / 2
            total += (1 + climbs * slope + leans * lean) * (
                self.wood if wooded and arena.in_wood(x, y) else self.open) * (
                self.dear if self.wet is not None and here < self.wet else 1.0)
            before = here
        total = total * far / pieces
        for part, more in self.hinders:                     # most are far from it, as the woods
            reach = part.r + far
            if -reach < part.x - mx < reach and -reach < part.y - my < reach and part.crossed(ax, ay, bx, by):
                total += more
        return total

    def house_on(self, ax, ay, bx, by, pad: float = PAD) -> bool:
        """Whether a house stands within ``pad`` of the straight line, or either end lies in water that is too deep."""
        dx, dy = bx - ax, by - ay
        if self.wet is not None and (self.arena.height(ax, ay) < self.deep or self.arena.height(bx, by) < self.deep):
            return True
        left, right = (ax, bx) if ax < bx else (bx, ax)
        low, high = (ay, by) if ay < by else (by, ay)
        for x, y, c, s, w, d, r in self.houses:
            reach = r + pad * 1.5
            if x + reach < left or x - reach > right or y + reach < low or y - reach > high \
                    or _gap(x, y, ax, ay, bx, by) > reach:
                continue
            px, py = (ax - x) * c + (ay - y) * s, (ay - y) * c - (ax - x) * s
            qx, qy = dx * c + dy * s, dy * c - dx * s
            enter, leave = 0.0, 1.0
            for p, q, half in ((px, qx, w + pad), (py, qy, d + pad)):
                if -1e-9 < q < 1e-9:
                    if not -half < p < half:
                        leave = -1.0
                    continue
                a, b = (-half - p) / q, (half - p) / q
                if a > b:
                    a, b = b, a
                enter, leave = max(enter, a), min(leave, b)
            if enter < leave:
                return True
        return False

    def near(self, x, y) -> list[int]:
        """The nodes one can drive to straight from a point: those around it, else
        the nearest that lead anywhere."""
        i, j, n = int(x / STEP), int(y / STEP), self.n
        around = [b * n + a for b in range(j - 1, j + 3) for a in range(i - 1, i + 3)
                  if 0 < a < n - 1 and 0 < b < n - 1 and self.ways[b * n + a]]
        free = [k for k in around if not self.house_on(x, y, *self.at(k), pad=self.by)]
        if free or around:
            return free or around
        return [min((k for k in range(n * n) if self.ways[k]),
                    key=lambda k: (length2(self.at(k)[0] - x, self.at(k)[1] - y), k))]


class Watched(Grid):
    """The grid of men, with every metre that known enemies look at charged ``watched``
    times over, and ``beside`` times close to one of them. ``eyes`` are ``(x, y, z, reach,
    fx, fy, arc)``: whoever stands there looks ``reach`` metres far, to where the cosine of
    the angle from (fx, fy) is above ``arc``. ``seen`` keeps what was found out about a
    node, by eye."""

    def __init__(self, ground: Grid, eyes: list[tuple], rule: dict, seen: dict):
        self.__dict__.update(ground.__dict__)
        self.plain, self.close = ground.ways, rule["close"]
        self.charges = (1.0, rule["watched"], rule["beside"])
        self.eyes = [(eye, seen.setdefault(eye, {})) for eye in eyes]
        self.charged: dict[int, float] = {}                 # what ``charge`` has found, by node
        self.ways = self                    # ``ways[node]`` asks __getitem__

    def __getitem__(self, node: int) -> list[tuple[int, float]]:
        charged, out = self.charged, []
        for to, cost in self.plain[node]:
            times = charged.get(to)
            out.append((to, cost * (self.charge(to) if times is None else times)))
        return out

    def cost(self, ax, ay, bx, by) -> float | None:
        total = super().cost(ax, ay, bx, by)
        if total is None:
            return None
        pieces = int(length2(bx - ax, by - ay) / STEP) + 1
        charge = 0.0
        for k in range(1, pieces + 1):
            x, y = ax + (bx - ax) * k / pieces, ay + (by - ay) * k / pieces
            charge += self.charge(int(y / STEP + 0.5) * self.n + int(x / STEP + 0.5))
        return total * charge / pieces

    def charge(self, node: int) -> float:
        times = self.charged.get(node)
        if times is None:
            most = 0
            for eye, seen in self.eyes:
                held = seen.get(node)
                if held is None:
                    held = seen[node] = self._look(eye, *self.at(node))
                if held > most:
                    most = held
                    if self.charges[most] == self.charges[2]:       # no other eye makes it dearer
                        break
            times = self.charged[node] = self.charges[most]
        return times

    def _look(self, eye: tuple, x: float, y: float) -> int:
        """2 beside whoever looks, 1 where he sees a man who runs, else 0: roughly, by the
        ground every 16 m."""
        ex, ey, ez, reach, fx, fy, arc = eye
        dx, dy = x - ex, y - ey
        far = length2(dx, dy)
        if far < self.close:
            return 2
        if far > reach or dx * fx + dy * fy < arc * far or self.arena.in_wood(x, y):
            return 0
        heights, cell, top = self.arena.heights, self.arena.cell, self.arena.n - 1
        z = self.arena.height(x, y) + 1.2
        pieces = int(far / STEP) + 1
        for k in range(1, pieces):
            t = k / pieces
            i, j = int((ex + dx * t) / cell + 0.5), int((ey + dy * t) / cell + 0.5)
            if heights[min(j, top)][min(i, top)] > ez + (z - ez) * t:
                return 0
        return 1


class Feared(Grid):
    """A grid of machines on which every metre within ``reach`` of one of ``spots`` is
    charged ``times`` over: known enemies with rockets (section 12.11)."""

    def __init__(self, ground: Grid, spots: list[tuple[float, float]], reach: float, times: float):
        self.__dict__.update(ground.__dict__)
        self.plain, self.spots, self.reach, self.times = ground.ways, spots, reach, times
        self.ways = self                    # ``ways[node]`` asks __getitem__

    def __getitem__(self, node: int) -> list[tuple[int, float]]:
        x, y = self.at(node)
        far = self.reach + 2 * STEP         # no way of the grid is longer
        near = [spot for spot in self.spots if abs(spot[0] - x) < far and abs(spot[1] - y) < far]
        if not near:
            return self.plain[node]
        return [(to, cost * self.charge(x, y, *self.at(to), near)) for to, cost in self.plain[node]]

    def cost(self, ax, ay, bx, by) -> float | None:
        total = super().cost(ax, ay, bx, by)
        return None if total is None else total * self.charge(ax, ay, bx, by, self.spots)

    def charge(self, ax, ay, bx, by, spots) -> float:
        return 1 + (self.times - 1) * within(spots, self.reach, ax, ay, bx, by)


def within(spots, reach: float, ax, ay, bx, by) -> float:
    """What share of the straight line from a to b lies within ``reach`` of any of ``spots``."""
    dx, dy = bx - ax, by - ay
    square = dx * dx + dy * dy
    if square < 1e-12:
        return 1.0 if any(length2(x - ax, y - ay) < reach for x, y in spots) else 0.0
    pieces = []
    for x, y in spots:
        t = ((x - ax) * dx + (y - ay) * dy) / square
        gx, gy = ax + dx * t - x, ay + dy * t - y
        left = reach * reach - gx * gx - gy * gy
        if left > 0:
            half = sqrt(left / square)
            if t + half > 0 and t - half < 1:
                pieces.append((max(0.0, t - half), min(1.0, t + half)))
    pieces.sort()
    total = done = 0.0
    for start, end in pieces:
        if end > done:
            total += end - max(start, done)
            done = end
    return total


def grid(world: World, wheels: bool = False, men: bool = False) -> Grid:
    name = "grid of men" if men else ("grid of wheels" if wheels else "grid")
    held = world.physics.get(name)
    if held is None or held.arena is not world.arena:
        rule = world.catalog["squads"]["move"]["route"] if men else (
            world.catalog["wheels"]["route"] if wheels else TRACKS)
        held = world.physics[name] = Grid(world.arena, rule, wheels, men)
        if world.arena.sea is not None and "sea" in world.catalog:
            held.shore(world.catalog["sea"]["men_wade" if men else "wade"], world.catalog["sea"]["wet"])
    return held


def find_on_foot(world: World, start, goal, eyes: list[tuple]) -> list[list[float]]:
    """``find`` for men: through cover, and round ground that ``eyes`` look at (see
    ``Watched``). What one eye sees follows from the eye alone, so it may be forgotten
    between rounds and found out again."""
    ground = grid(world, men=True)
    if ground.wet is not None:
        from .water import ashore
        goal = ashore(world.arena, goal[0], goal[1], ground.wade)
    if length2(goal[0] - start[0], goal[1] - start[1]) < SHORT and not ground.house_on(*start, *goal, ground.by):
        return [[goal[0], goal[1]]]
    if eyes:
        ground = Watched(ground, eyes, world.catalog["squads"]["move"]["route"],
                         world.physics.setdefault("watched", {}))
    return _search(ground, start, goal, [])


def find(world: World, start, goal, standing=(), wheels: bool = False, feared=()) -> list[list[float]]:
    """The points to drive through from ``start`` to ``goal``, the goal last.
    ``standing`` is what to go round: ``(x, y, radius)``; ``feared`` are the places ``(x, y)``
    of enemies with rockets, which it goes round if that is not much longer."""
    ground = grid(world, wheels)
    if ground.wet is not None:
        from .water import ashore
        goal = ashore(world.arena, goal[0], goal[1], ground.wade)
    if feared:
        rule = world.catalog["small_arms"]["chase"]
        ground = Feared(ground, list(feared), rule["fear"], rule["dread"])
    return _search(ground, start, goal, standing)


def _search(ground: Grid, start, goal, standing) -> list[list[float]]:
    sx, sy, gx, gy = start[0], start[1], goal[0], goal[1]
    standing = [o for o in standing
                if length2(o[0] - sx, o[1] - sy) > 3 and length2(o[0] - gx, o[1] - gy) > 3]
    straight = _drive(ground, sx, sy, gx, gy, standing)
    if straight is not None and straight < 1.15 * length2(gx - sx, gy - sy):
        return [[gx, gy]]
    ends = {k: _drive(ground, *ground.at(k), gx, gy, standing) or 1.5 * length2(
        ground.at(k)[0] - gx, ground.at(k)[1] - gy) for k in ground.near(gx, gy)}
    best: dict[int, float] = {}
    back: dict[int, int] = {}
    queue = []
    for k in ground.near(sx, sy):
        x, y = ground.at(k)
        cost = _drive(ground, sx, sy, x, y, standing) or 1.5 * length2(x - sx, y - sy)
        best[k] = cost
        heapq.heappush(queue, (cost + ground.guess * length2(gx - x, gy - y), k))
    brushes, ways, guesses = _brushes(ground, standing), ground.ways, {}
    done: dict[int, bool] = {}
    last, least = None, 1e18
    while queue:
        guess, k = heapq.heappop(queue)
        if guess >= least:
            break
        if k in done:
            continue
        done[k] = True
        if k in ends and best[k] + ends[k] < least:
            last, least = k, best[k] + ends[k]
        reached = best[k]
        for to, cost in ways[k]:
            total = reached + cost
            if brushes:
                total += brushes.get((k, to), 0.0)
            if total < best.get(to, 1e18):
                best[to], back[to] = total, k
                left = guesses.get(to)
                if left is None:
                    x, y = ground.at(to)
                    left = guesses[to] = ground.guess * length2(gx - x, gy - y)
                heapq.heappush(queue, (total + left, to))
    if last is None:                                        # cut off: as near as one gets
        last = min(done, key=lambda k: (length2(ground.at(k)[0] - gx, ground.at(k)[1] - gy), k))
        gx, gy = ground.at(last)
    points = [[gx, gy]]
    while last is not None:
        points.append([*ground.at(last)])
        last = back.get(last)
    points.append([sx, sy])
    points.reverse()
    return _pull(ground, points, standing)


def _pull(ground: Grid, points: list, standing) -> list[list[float]]:
    """Leave out every point that a straight drive makes needless."""
    out, i, legs = [], 0, [0.0]                             # what each leg costs from the point before
    for a, b in zip(points, points[1:]):
        leg = _drive(ground, *a, *b, standing)
        legs.append(length2(b[0] - a[0], b[1] - a[1]) * 1.5 if leg is None else leg)
    while i < len(points) - 1:
        along, keep = 0.0, i + 1
        for j in range(i + 1, min(i + 14, len(points))):
            along += legs[j]
            cost = _drive(ground, *points[i], *points[j], standing)
            if cost is not None and cost <= along * 1.02:
                keep = j
        out.append(points[keep])
        i = keep
    return out


def _drive(ground: Grid, ax, ay, bx, by, standing) -> float | None:
    cost = ground.cost(ax, ay, bx, by)
    if cost is None:
        return None
    for x, y, r in standing:
        if _gap(x, y, ax, ay, bx, by) < r:
            cost += STANDING
    return cost


def _brushes(ground: Grid, standing) -> dict[tuple[int, int], float]:
    """What each way of the grid costs more for what stands near it."""
    out: dict[tuple[int, int], float] = {}
    n = ground.n
    for x, y, r in standing:
        i, j, wide = int(x / STEP), int(y / STEP), int(r / STEP) + 2
        for b in range(max(1, j - wide), min(n - 1, j + wide + 2)):
            for a in range(max(1, i - wide), min(n - 1, i + wide + 2)):
                k = b * n + a
                here = ground.at(k)
                if length2(here[0] - x, here[1] - y) > r + 1.5 * STEP:      # no way from here is as long
                    continue
                for to, _ in ground.ways[k]:
                    if _gap(x, y, *here, *ground.at(to)) < r:
                        out[(k, to)] = out.get((k, to), 0.0) + STANDING
    return out


def _gap(x, y, ax, ay, bx, by) -> float:
    """How near the line from a to b comes to (x, y)."""
    dx, dy = bx - ax, by - ay
    square = dx * dx + dy * dy
    t = ((x - ax) * dx + (y - ay) * dy) / square if square > 0 else 0.0
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    x, y = x - ax - dx * t, y - ay - dy * t
    return sqrt(x * x + y * y)
