"""The battlefield (battle contracts section 4): rolling farmland with a hill in
the middle, ridges and hollows to fight from, woods and a few houses.

``generate_arena(seed)`` draws from one ``rng_for(seed, 0, "battle:arena")``
generator and starts again with the next draw until the checks pass: no slope
over 0.45, a hill at least 6 m above the mean, a route to it for each side, and
the two routes within 15% of each other in cost.
"""

from __future__ import annotations

import heapq
from math import sqrt

from ..model import rng_for
from .maths import length2, sin_cos
from .model import Arena

SIZE = 1024.0
CELL = 8.0
N = 129
ZONE = 240.0
MAX_SLOPE = 0.45
HILL_RISE = 6.0
ROUTE_GAP = 0.15
MAX_TRIES = 300
ROUTE_STEP = 16.0

ARENA_FIRST = ["Orn", "Ashby", "Kell", "Marl", "Thorne", "Wick", "Harrow", "Sedge", "Brae", "Fenn",
               "Dunmore", "Corbel", "Aldin", "Stowe", "Yarrow", "Penhallow", "Garth", "Holm"]
ARENA_LAST = ["Heath", "Down", "Common", "Vale", "Fields", "Moor", "Meadows", "Wold"]
TREES = ["Ash", "Oak", "Elm", "Birch", "Hazel", "Holly", "Thorn", "Alder", "Rowan", "Yew", "Beech",
         "Larch", "Bramble", "Hawthorn", "Sallow", "Linden", "Maple", "Aspen", "Gorse", "Juniper"]
WOODS = ["Wood", "Copse", "Holt", "Grove", "Shaw", "Spinney", "Hurst"]
FAMILIES = ["Hale", "Fenn", "Bracken", "Tolley", "Marsh", "Penny", "Cobb", "Harker", "Lovell", "Spence",
            "Pryor", "Dacre", "Quill", "Aske", "Merrow", "Tansy", "Wetherby", "Orchard", "Elder", "Stile"]
BUILDINGS = ["Mill", "Farm", "Barn", "Cottage", "Smithy", "Chapel", "Manor", "Dairy", "Lodge",
             "Granary", "Forge", "Inn", "Dovecote", "School"]
RIDGES = ["Ridge", "Rise", "Bank", "Edge", "Scarp", "Brow", "Backbone"]
RIDGE_ADJ = ["Gorse", "Kestrel", "Long", "Windy", "Saddle", "Plough", "Crow", "Stony", "Beacon",
             "Lark", "Chalk", "Heron"]
HOLLOWS = ["Dell", "Hollow", "Pit", "Bottom", "Sink", "Combe"]
HOLLOW_ADJ = ["Cold", "Marl", "Dry", "Fox", "Blind", "Sheep", "Mud", "Quarry", "Gravel", "Hob"]
DIRECTIONS = ["North", "South", "East", "West"]


def _pick(rng, seq):
    return seq[rng.randrange(len(seq))]


def _smooth(u: float) -> float:
    """1 at u = 0, 0 at u >= 1, smooth in between (no steeper than 1.54 per unit)."""
    if u >= 1.0:
        return 0.0
    q = 1.0 - u * u
    return q * q


def _dist_segment(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    span = dx * dx + dy * dy
    t = 0.0 if span == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / span))
    return length2(px - (ax + t * dx), py - (ay + t * dy))


# -- terrain -----------------------------------------------------------------

def _terrain(rng):
    """Draw the ground. Returns the grid, the hill, and the ridges and hollows."""
    field = [[0.0] * N for _ in range(N)]

    def bump(cx, cy, radius, amount, stretch=None):
        """Raise the ground by ``amount`` within ``radius`` of a point, or of a
        segment ``stretch = (x2, y2)`` from it."""
        lo_i, hi_i = max(0, int((cx - radius) / CELL)), min(N - 1, int((cx + radius) / CELL) + 1)
        ys = [cy] if stretch is None else [cy, stretch[1]]
        xs = [cx] if stretch is None else [cx, stretch[0]]
        if stretch is not None:
            lo_i, hi_i = max(0, int((min(xs) - radius) / CELL)), min(N - 1, int((max(xs) + radius) / CELL) + 1)
        lo_j, hi_j = max(0, int((min(ys) - radius) / CELL)), min(N - 1, int((max(ys) + radius) / CELL) + 1)
        for j in range(lo_j, hi_j + 1):
            row, py = field[j], j * CELL
            for i in range(lo_i, hi_i + 1):
                px = i * CELL
                d = (length2(px - cx, py - cy) if stretch is None
                     else _dist_segment(px, py, cx, cy, stretch[0], stretch[1]))
                if d < radius:
                    row[i] += amount * _smooth(d / radius)

    # broad swells, so the farmland rolls
    for _ in range(9):
        bump(rng.uniform(0, SIZE), rng.uniform(0, SIZE), rng.uniform(110, 220), rng.uniform(-6.0, 7.0))
    # the hill
    hill = {"id": "hill", "x": round(SIZE / 2 + rng.uniform(-30, 30), 1),
            "y": round(SIZE / 2 + rng.uniform(-40, 40), 1), "r": round(rng.uniform(50, 66), 1)}
    bump(hill["x"], hill["y"], rng.uniform(105, 140), rng.uniform(13, 19))
    # ridges: long and low, across the line of advance more often than not
    ridges = []
    for _ in range(rng.randrange(2, 4)):
        for _try in range(30):
            cx, cy = rng.uniform(190, 834), rng.uniform(110, 914)
            if length2(cx - hill["x"], cy - hill["y"]) < 190:
                continue
            if any(length2(cx - r["x"], cy - r["y"]) < 200 for r in ridges):
                continue
            half = rng.uniform(40, 100)
            tilt = rng.uniform(-0.9, 0.9)          # radians off north-south
            s, c = sin_cos(tilt)
            ridges.append({"x": cx, "y": cy, "half": half, "ax": cx - s * half, "ay": cy - c * half,
                           "bx": cx + s * half, "by": cy + c * half, "w": rng.uniform(34, 46),
                           "h": rng.uniform(4.0, 7.5)})
            break
    for r in ridges:
        bump(r["ax"], r["ay"], r["w"], r["h"], stretch=(r["bx"], r["by"]))
    hollows = []
    for _ in range(rng.randrange(1, 3)):
        for _try in range(30):
            cx, cy = rng.uniform(180, 844), rng.uniform(100, 924)
            if length2(cx - hill["x"], cy - hill["y"]) < 170:
                continue
            if any(length2(cx - o["x"], cy - o["y"]) < 160 for o in ridges + hollows):
                continue
            hollows.append({"x": cx, "y": cy, "r": rng.uniform(36, 55), "d": rng.uniform(3.0, 5.5)})
            break
    for h in hollows:
        bump(h["x"], h["y"], h["r"], -h["d"])
    # fine texture: a value-noise lattice every 32 m
    lattice = [[rng.uniform(-0.35, 0.35) for _ in range(N // 4 + 2)] for _ in range(N // 4 + 2)]
    for j in range(N):
        v, jj = (j / 4) % 1.0, j // 4
        v = v * v * (3 - 2 * v)
        for i in range(N):
            u, ii = (i / 4) % 1.0, i // 4
            u = u * u * (3 - 2 * u)
            low = lattice[jj][ii] * (1 - u) + lattice[jj][ii + 1] * u
            high = lattice[jj + 1][ii] * (1 - u) + lattice[jj + 1][ii + 1] * u
            field[j][i] += low * (1 - v) + high * v
    floor_ = min(min(row) for row in field)
    heights = [[round(value - floor_, 2) for value in row] for row in field]
    return heights, hill, ridges, hollows


def steepest(heights: list[list[float]]) -> float:
    """The steepest slope (rise over run) anywhere on the bilinear surface.
    Its gradient is largest at a cell's corners, so those are enough."""
    worst = 0.0
    for j in range(N - 1):
        low, high = heights[j], heights[j + 1]
        for i in range(N - 1):
            a, b, c, d = low[i], low[i + 1], high[i], high[i + 1]
            bottom, top, left, right = b - a, d - c, c - a, d - b
            for gx, gy in ((bottom, left), (bottom, right), (top, left), (top, right)):
                g = gx * gx + gy * gy
                if g > worst:
                    worst = g
    return sqrt(worst) / CELL


def _mean(heights) -> float:
    total = 0.0
    for row in heights:
        for value in row:
            total += value
    return total / (N * N)


# -- things standing on it ---------------------------------------------------

def _slope_at(arena: Arena, x: float, y: float) -> float:
    n = arena.normal(x, y)
    return length2(n[0], n[1]) / n[2]


def _in_house(houses: list, x: float, y: float, pad: float) -> bool:
    for h in houses:
        dx, dy = x - h["x"], y - h["y"]
        far = h["w"] + h["d"] + 2 * pad                     # farther out than any corner
        if abs(dx) > far or abs(dy) > far:
            continue
        s, c = sin_cos(h["heading"])
        lx, ly = dx * c + dy * s, -dx * s + dy * c
        if abs(lx) <= h["w"] / 2 + pad and abs(ly) <= h["d"] / 2 + pad:
            return True
    return False


def _wet(arena: Arena, x: float, y: float, r: float) -> bool:
    """Whether the ground within ``r`` of a point is less than a metre above the sea, on a coast."""
    if arena.sea is None:
        return False
    level = arena.sea["level"] + 1.0
    return any(arena.height(x + r * a, y + r * b) < level for a, b in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))


def _place_woods(rng, arena: Arena, hill: dict, count: int) -> list[dict]:
    woods: list[dict] = []
    for _ in range(count):
        for _try in range(60):
            r = rng.uniform(32, 66)
            x, y = rng.uniform(100, SIZE - 100), rng.uniform(90, SIZE - 90)
            if length2(x - hill["x"], y - hill["y"]) < hill["r"] + r + 25:
                continue
            if any(length2(x - w["x"], y - w["y"]) < w["r"] + r + 14 for w in woods):
                continue
            if _slope_at(arena, x, y) > 0.3 or _wet(arena, x, y, r):
                continue
            woods.append({"x": round(x, 1), "y": round(y, 1), "r": round(r, 1)})
            break
    return woods


def _place_houses(rng, arena: Arena, hill: dict, woods: list, count: int) -> list[dict]:
    houses: list[dict] = []
    for _ in range(count):
        for _try in range(80):
            x, y = rng.uniform(130, SIZE - 130), rng.uniform(80, SIZE - 80)
            w, d, h = rng.uniform(9, 16), rng.uniform(7, 12), rng.uniform(5, 8)
            heading = rng.uniform(-1.57, 1.57)
            reach = length2(w, d) / 2 + 6
            if length2(x - hill["x"], y - hill["y"]) < hill["r"] + reach + 12:
                continue
            if any(length2(x - o["x"], y - o["y"]) < 45 for o in houses):
                continue
            if any(length2(x - o["x"], y - o["y"]) < o["r"] + reach for o in woods):
                continue
            if _slope_at(arena, x, y) > 0.14 or _wet(arena, x, y, reach + 5):
                continue
            houses.append({"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "d": round(d, 1),
                           "h": round(h, 1), "heading": round(heading, 3)})
            break
    return houses


def _trees(rng, arena: Arena, hill: dict) -> list[list[float]]:
    trees = []
    for wood in arena.woods:
        want = int(3.14159 * wood["r"] * wood["r"] / 42)
        got = tries = 0
        while got < want and tries < want * 6:
            tries += 1
            dx, dy = rng.uniform(-1, 1) * wood["r"], rng.uniform(-1, 1) * wood["r"]
            if dx * dx + dy * dy > wood["r"] * wood["r"]:
                continue
            x, y = wood["x"] + dx, wood["y"] + dy
            if _in_house(arena.houses, x, y, 3.0):
                continue
            trees.append([round(x, 1), round(y, 1), round(rng.uniform(6.0, 12.0), 1)])
            got += 1
    for _ in range(rng.randrange(20, 41)):
        for _try in range(20):
            x, y = rng.uniform(10, SIZE - 10), rng.uniform(10, SIZE - 10)
            if arena.in_wood(x, y) or _in_house(arena.houses, x, y, 5.0) or _wet(arena, x, y, 2.0):
                continue
            if length2(x - hill["x"], y - hill["y"]) < hill["r"] + 8:
                continue
            trees.append([round(x, 1), round(y, 1), round(rng.uniform(5.0, 10.0), 1)])
            break
    return trees


# -- fairness ----------------------------------------------------------------

def _route_costs(arena: Arena) -> tuple[float, float] | None:
    """Mean cost of driving from three spots on each side's start line to the
    hill, on a 16 m grid (one Dijkstra from the hill). None if a side is cut off."""
    n = int(SIZE / ROUTE_STEP) + 1
    heights = [[arena.height(i * ROUTE_STEP, j * ROUTE_STEP) for i in range(n)] for j in range(n)]
    cost_at = [[0.0] * n for _ in range(n)]
    blocked = [[False] * n for _ in range(n)]
    for j in range(n):
        for i in range(n):
            x, y = i * ROUTE_STEP, j * ROUTE_STEP
            blocked[j][i] = _in_house(arena.houses, x, y, 5.0)
            cost_at[j][i] = 1.0 + (1.2 if arena.in_wood(x, y) else 0.0)
    start = (int(round(arena.hill["x"] / ROUTE_STEP)), int(round(arena.hill["y"] / ROUTE_STEP)))
    lines = [[(int(round(x / ROUTE_STEP)), int(round(y / ROUTE_STEP))) for y in (312.0, 512.0, 712.0)]
             for x in (ZONE - 60.0, SIZE - ZONE + 60.0)]
    waiting = {spot for line in lines for spot in line}
    best = {start: 0.0}
    queue = [(0.0, start[0], start[1])]
    while queue and waiting:
        dist, i, j = heapq.heappop(queue)
        if dist > best.get((i, j), 1e18):
            continue
        waiting.discard((i, j))                             # nothing cheaper will be found for this one
        here = heights[j][i]
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            a, b = i + di, j + dj
            if not (0 <= a < n and 0 <= b < n) or blocked[b][a]:
                continue
            step = ROUTE_STEP * (1.41421356 if di and dj else 1.0)
            slope = abs(heights[b][a] - here) / step
            if slope > 0.4:
                continue
            nd = dist + step * (cost_at[j][i] + cost_at[b][a]) / 2 * (1.0 + 5.0 * slope)
            if nd < best.get((a, b), 1e18):
                best[(a, b)] = nd
                heapq.heappush(queue, (nd, a, b))
    means = []
    for line in lines:
        total = 0.0
        for spot in line:
            cost = best.get(spot)
            if cost is None:
                return None
            total += cost
        means.append(total / 3)
    return means[0], means[1]


# -- names -------------------------------------------------------------------

class _Namer:
    """Hands out names, none twice (ignoring case)."""

    def __init__(self, rng):
        self.rng, self.used = rng, []

    def take(self, make) -> str:
        for _ in range(60):
            name = make()
            if name.lower() not in self.used:
                self.used.append(name.lower())
                return name
        name = make() + " II"
        self.used.append(name.lower())
        return name


def _wood_name(namer: _Namer, wood: dict, directions: list) -> str:
    rng = namer.rng
    side = None
    if wood["y"] > 680:
        side = "North"
    elif wood["y"] < 344:
        side = "South"
    if side and side not in directions and rng.random() < 0.5:
        directions.append(side)
        return namer.take(lambda: f"{side} {_pick(rng, WOODS)}")
    return namer.take(lambda: f"{_pick(rng, TREES)} {_pick(rng, WOODS)}")


# -- the whole arena ---------------------------------------------------------

def _attempt(seed: int, rng, shore=None) -> Arena | None:
    """``shore`` turns the ground into a coast: it returns the heights and ``Arena.sea``."""
    heights, hill, ridges, hollows = _terrain(rng)
    heights, sea = shore(heights, hill) if shore is not None else (heights, None)
    if steepest(heights) > MAX_SLOPE:
        return None
    arena = Arena(seed=seed, name="", size=SIZE, cell=CELL, n=N, heights=heights, woods=[], trees=[],
                  houses=[], hill=dict(hill), zones={"a": [0.0, ZONE], "b": [SIZE - ZONE, SIZE]}, places=[], sea=sea)
    top = arena.height(hill["x"], hill["y"])
    if top - _mean(heights) < HILL_RISE:
        return None
    # the hill is the high ground around it, not the shoulder of something taller
    for k in range(16):
        s, c = sin_cos(k * 0.39269908169872414)
        if arena.height(hill["x"] + 2 * hill["r"] * c, hill["y"] + 2 * hill["r"] * s) > top + 1.5:
            return None

    wood_count = rng.randrange(4, 8)
    house_count = rng.randrange(3, 8)
    if wood_count + house_count > 11:
        house_count = 11 - wood_count
    woods = _place_woods(rng, arena, hill, wood_count)
    arena.woods = woods
    houses = _place_houses(rng, arena, hill, woods, house_count)
    if len(woods) < 4 or len(houses) < 3:
        return None
    arena.houses = houses
    arena.trees = _trees(rng, arena, hill)

    costs = _route_costs(arena)
    if costs is None or abs(costs[0] - costs[1]) > ROUTE_GAP * min(costs):
        return None

    namer = _Namer(rng)
    first = _pick(rng, ARENA_FIRST)
    arena.name = f"{first} {_pick(rng, ARENA_LAST)}"
    namer.used.append(arena.name.lower())
    arena.hill["name"] = namer.take(lambda: f"{first} Hill")
    places = [{"id": "hill", "name": arena.hill["name"], "x": hill["x"], "y": hill["y"], "kind": "hill"}]
    directions: list = []
    for n, wood in enumerate(woods, 1):
        wood["id"], wood["name"] = f"w{n}", _wood_name(namer, wood, directions)
        places.append({"id": wood["id"], "name": wood["name"], "x": wood["x"], "y": wood["y"], "kind": "wood"})
    for n, house in enumerate(houses, 1):
        house["id"] = f"h{n}"
        house["name"] = namer.take(lambda: f"{_pick(rng, FAMILIES)} {_pick(rng, BUILDINGS)}")
        places.append({"id": house["id"], "name": house["name"], "x": house["x"], "y": house["y"],
                       "kind": "house"})
    room = 14 - len(places)
    for n, ridge in enumerate(ridges[:max(0, room)], 1):
        name = namer.take(lambda: f"{_pick(rng, RIDGE_ADJ)} {_pick(rng, RIDGES)}")
        places.append({"id": f"r{n}", "name": name, "x": round(ridge["x"], 1), "y": round(ridge["y"], 1),
                       "kind": "ridge"})
    room = 14 - len(places)
    for n, hollow in enumerate(hollows[:max(0, room)], 1):
        name = namer.take(lambda: f"{_pick(rng, HOLLOW_ADJ)} {_pick(rng, HOLLOWS)}")
        places.append({"id": f"d{n}", "name": name, "x": round(hollow["x"], 1), "y": round(hollow["y"], 1),
                       "kind": "hollow"})
    if len(places) < 8:
        return None
    arena.places = places
    arena.woods = [{"id": w["id"], "name": w["name"], "x": w["x"], "y": w["y"], "r": w["r"]} for w in woods]
    arena.houses = [{"id": h["id"], "name": h["name"], "x": h["x"], "y": h["y"], "w": h["w"], "d": h["d"],
                     "h": h["h"], "heading": h["heading"]} for h in houses]
    arena.hill = {"id": "hill", "name": arena.hill["name"], "x": hill["x"], "y": hill["y"], "r": hill["r"]}
    return arena


def generate_with_tries(seed: int) -> tuple[Arena, int]:
    """The arena for ``seed`` and how many draws it took."""
    rng = rng_for(seed, 0, "battle:arena")
    for tries in range(1, MAX_TRIES + 1):
        arena = _attempt(seed, rng)
        if arena is not None:
            return arena, tries
    raise RuntimeError(f"no arena passed the checks for seed {seed} in {MAX_TRIES} draws")


def generate_arena(seed: int) -> Arena:
    return generate_with_tries(seed)[0]
