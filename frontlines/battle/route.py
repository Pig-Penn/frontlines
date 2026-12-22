"""Ways across the arena (docs/battle-contracts.md section 7.2): A* on a 16 m
grid that costs distance, slope and woods, keeps off houses, and goes round
what stands in the way. There is one grid for tracks and one for wheels, which
pay more for slopes and woods. Both follow from the arena and the catalog alone
and are kept in ``World.physics``.
"""

from __future__ import annotations

import heapq
from math import sqrt

from .maths import length2, sin_cos
from .model import World

STEP = 16.0
PAD = 4.5                   # from a house's wall to the middle of a machine passing it
TRACKS = {"steep": 0.4, "slope": 4, "lean": 3, "wood": 2.2}     # the steepest ground, what climbing and
#                             leaning cost, and how many metres outside a metre in a wood is worth
STANDING = 400.0            # what it costs to brush past something that stands there


class Grid:
    def __init__(self, arena, rule: dict = TRACKS):
        self.arena = arena
        self.steep, self.slope, self.lean, self.wood = (rule[key] for key in ("steep", "slope", "lean", "wood"))
        self.n = int(arena.size / STEP) + 1
        self.houses = []
        for house in arena.houses:
            s, c = sin_cos(house["heading"])
            self.houses.append((house["x"], house["y"], c, s, house["w"] / 2, house["d"] / 2,
                                length2(house["w"], house["d"]) / 2))
        n = self.n
        self.ways: list[list] = [[] for _ in range(n * n)]          # (node, cost) from each node
        for j in range(1, n - 1):
            for i in range(1, n - 1):
                for di, dj in ((1, 0), (0, 1), (1, 1), (-1, 1)):
                    if not (0 < i + di < n - 1 and 0 < j + dj < n - 1):
                        continue
                    cost = self.cost(i * STEP, j * STEP, (i + di) * STEP, (j + dj) * STEP)
                    if cost is not None:
                        here, there = j * n + i, (j + dj) * n + i + di
                        self.ways[here].append((there, cost))
                        self.ways[there].append((here, cost))

    def at(self, node: int) -> tuple[float, float]:
        return node % self.n * STEP, node // self.n * STEP

    def cost(self, ax, ay, bx, by) -> float | None:
        """What a straight drive costs, in metres of flat ground; None if it
        cannot be done."""
        if self.house_on(ax, ay, bx, by):
            return None
        arena, dx, dy = self.arena, bx - ax, by - ay
        far = length2(dx, dy)
        if far < 1e-6:
            return 0.0
        pieces = int(far / 8) + 1
        total, before = 0.0, arena.height(ax, ay)
        for k in range(1, pieces + 1):
            x, y = ax + dx * k / pieces, ay + dy * k / pieces
            here = arena.height(x, y)
            slope = abs(here - before) * pieces / far
            if slope > self.steep:
                return None
            lean = abs(arena.height(x - dy / far * 2, y + dx / far * 2) - here) / 2
            total += (1 + self.slope * slope + self.lean * lean) * (self.wood if arena.in_wood(x, y) else 1.0)
            before = here
        return total * far / pieces

    def house_on(self, ax, ay, bx, by, pad: float = PAD) -> bool:
        """Whether a house stands within ``pad`` of the straight line."""
        dx, dy = bx - ax, by - ay
        for x, y, c, s, w, d, r in self.houses:
            if _gap(x, y, ax, ay, bx, by) > r + pad * 1.5:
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
        free = [k for k in around if not self.house_on(x, y, *self.at(k), pad=3.0)]
        if free or around:
            return free or around
        return [min((k for k in range(n * n) if self.ways[k]),
                    key=lambda k: (length2(self.at(k)[0] - x, self.at(k)[1] - y), k))]


def grid(world: World, wheels: bool = False) -> Grid:
    name = "grid of wheels" if wheels else "grid"
    held = world.physics.get(name)
    if held is None or held.arena is not world.arena:
        held = world.physics[name] = Grid(world.arena, world.catalog["wheels"]["route"] if wheels else TRACKS)
    return held


def find(world: World, start, goal, standing=(), wheels: bool = False) -> list[list[float]]:
    """The points to drive through from ``start`` to ``goal``, the goal last.
    ``standing`` is what to go round: ``(x, y, radius)``."""
    ground = grid(world, wheels)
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
        heapq.heappush(queue, (cost + length2(gx - x, gy - y), k))
    brushes = _brushes(ground, standing)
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
        for to, cost in ground.ways[k]:
            total = best[k] + cost + brushes.get((k, to), 0.0)
            if total < best.get(to, 1e18):
                best[to], back[to] = total, k
                x, y = ground.at(to)
                heapq.heappush(queue, (total + length2(gx - x, gy - y), to))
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
    out, i = [], 0
    while i < len(points) - 1:
        along, keep = 0.0, i + 1
        for j in range(i + 1, min(i + 14, len(points))):
            step = _drive(ground, *points[j - 1], *points[j], standing)
            along += length2(points[j][0] - points[j - 1][0], points[j][1] - points[j - 1][1]) * 1.5 \
                if step is None else step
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
                for to, _ in ground.ways[k]:
                    if _gap(x, y, *ground.at(k), *ground.at(to)) < r:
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
