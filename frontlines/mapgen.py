"""Seeded map generator: Voronoi regions, two nations, fair start.

The result is a ``model.GameMap`` that passes ``GameMap.validate()``.
Standard library only. All randomness comes from one ``random.Random``
seeded from ``"mapgen:{seed}:{regions}"``; when a draw fails a fairness or
validity check the generator is re-seeded with an attempt counter appended
(``"mapgen:{seed}:{regions}:{attempt}"``) and tried again, up to a limit.
"""

from __future__ import annotations

import json
import math
import random
from collections import deque
from pathlib import Path

from .model import GameMap, NationDef, Region

MAX_ATTEMPTS = 60
LLOYD_ROUNDS = 2

DEFAULT_NATIONS = [
    {"id": "ardenia", "name": "Ardenia", "color": "#b5483a"},
    {"id": "valmark", "name": "Valmark", "color": "#3a6ea5"},
]

CAPACITY = {"plains": 5, "forest": 4, "hills": 4, "mountains": 3}
CITY_CAPACITY = 6
CAPITAL_CAPACITY = 8
PRODUCTION_RANGE = {"plains": (2, 3), "forest": (1, 2), "hills": (1, 2),
                    "mountains": (1, 1)}
CAPITAL_PRODUCTION = 6
CITY_PRODUCTION = 4

MAX_PRODUCTION_GAP = 0.10   # of the larger total
MIN_CAPITAL_STEPS = 3       # hops between the two capitals (smaller maps: 2)

Point = tuple[float, float]


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def _clip(poly: list[Point], px: float, py: float, dx: float, dy: float,
          mx: float, my: float) -> list[Point]:
    """Keep the part of ``poly`` with (p - m) . d <= 0 (Sutherland-Hodgman)."""
    out: list[Point] = []
    count = len(poly)
    if count == 0:
        return out
    prev = poly[-1]
    prev_f = (prev[0] - mx) * dx + (prev[1] - my) * dy
    for cur in poly:
        cur_f = (cur[0] - mx) * dx + (cur[1] - my) * dy
        if (cur_f <= 0) != (prev_f <= 0):
            t = prev_f / (prev_f - cur_f)
            out.append((prev[0] + (cur[0] - prev[0]) * t,
                        prev[1] + (cur[1] - prev[1]) * t))
        if cur_f <= 0:
            out.append(cur)
        prev, prev_f = cur, cur_f
    # Drop repeated points the clipping can create.
    cleaned: list[Point] = []
    for point in out:
        if not cleaned or abs(point[0] - cleaned[-1][0]) > 1e-9 \
                or abs(point[1] - cleaned[-1][1]) > 1e-9:
            cleaned.append(point)
    if len(cleaned) > 1 and abs(cleaned[0][0] - cleaned[-1][0]) <= 1e-9 \
            and abs(cleaned[0][1] - cleaned[-1][1]) <= 1e-9:
        cleaned.pop()
    return cleaned


def _voronoi(sites: list[Point], width: float, height: float) -> list[list[Point]]:
    """Each site's cell: the bounding rectangle clipped by the perpendicular
    bisector with every other site (counter-clockwise)."""
    rect = [(0.0, 0.0), (width, 0.0), (width, height), (0.0, height)]
    cells = []
    for i, (sx, sy) in enumerate(sites):
        others = sorted(
            (j for j in range(len(sites)) if j != i),
            key=lambda j: ((sites[j][0] - sx) ** 2 + (sites[j][1] - sy) ** 2, j))
        poly = rect
        reach = max(math.hypot(x - sx, y - sy) for x, y in poly)
        for j in others:
            ox, oy = sites[j]
            dist = math.hypot(ox - sx, oy - sy)
            if dist / 2.0 > reach + 1e-9:
                break
            poly = _clip(poly, sx, sy, ox - sx, oy - sy,
                         (sx + ox) / 2.0, (sy + oy) / 2.0)
            reach = max(math.hypot(x - sx, y - sy) for x, y in poly)
        cells.append(poly)
    return cells


def _area_centroid(poly: list[Point]) -> tuple[float, Point]:
    """Signed area (positive for counter-clockwise) and centroid."""
    area2 = cx = cy = 0.0
    for k in range(len(poly)):
        x0, y0 = poly[k]
        x1, y1 = poly[(k + 1) % len(poly)]
        cross = x0 * y1 - x1 * y0
        area2 += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(area2) < 1e-12:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return 0.0, (sum(xs) / len(xs), sum(ys) / len(ys))
    return area2 / 2.0, (cx / (3.0 * area2), cy / (3.0 * area2))


def _shared_edge(sites: list[Point], cells: list[list[Point]],
                 i: int, j: int) -> float:
    """Length of the edge cell i shares with cell j (0 if none)."""
    (sx, sy), (ox, oy) = sites[i], sites[j]
    dx, dy = ox - sx, oy - sy
    norm = math.hypot(dx, dy)
    mx, my = (sx + ox) / 2.0, (sy + oy) / 2.0
    ux, uy = -dy / norm, dx / norm            # direction along the bisector
    along = [
        (p[0] - mx) * ux + (p[1] - my) * uy
        for p in cells[i]
        if abs(((p[0] - mx) * dx + (p[1] - my) * dy) / norm) < 1e-6
    ]
    if len(along) < 2:
        return 0.0
    return max(along) - min(along)


# ---------------------------------------------------------------------------
# Graph helpers
# ---------------------------------------------------------------------------

def _bfs(adj: list[list[int]], sources: list[int]) -> list[int]:
    """Hop distance from the nearest source (-1 when unreachable)."""
    dist = [-1] * len(adj)
    queue = deque()
    for s in sources:
        dist[s] = 0
        queue.append(s)
    while queue:
        cur = queue.popleft()
        for nxt in adj[cur]:
            if dist[nxt] < 0:
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    return dist


def _connected(adj: list[list[int]], members: set[int]) -> bool:
    if not members:
        return False
    start = min(members)
    seen = {start}
    stack = [start]
    while stack:
        cur = stack.pop()
        for nxt in adj[cur]:
            if nxt in members and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return len(seen) == len(members)


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------

_VOWELS = "aeiouy"
_STARTS = [
    "Al", "Ber", "Cor", "Dun", "El", "Fal", "Gar", "Hal", "Is", "Kel", "Lor",
    "Mar", "Nor", "Os", "Pel", "Quen", "Rav", "Sel", "Tor", "Ul", "Ver",
    "Wil", "Yar", "Zan", "Bran", "Cal", "Dra", "Eld", "Fen", "Gren", "Hav",
    "Jor", "Kar", "Lin", "Mor", "Nev", "Ost", "Pra", "Rin", "Sten", "Tarn",
    "Vel", "Wex", "Ash", "Bel", "Col", "Dar", "Ev", "Fro", "Gil", "Hest",
    "Ira", "Mira", "Tala", "Ora",
]
_MIDS = ["a", "e", "i", "o", "u", "an", "en", "in", "on", "ar", "er", "or",
         "al", "el", "ol", "ra", "la", "na", "ro", "li", "ve", "de"]
_ENDS = [
    "burg", "dale", "ford", "haven", "mark", "mont", "stead", "wick", "by",
    "ton", "vale", "wyn", "gard", "holm", "mere", "port", "shire", "fell",
    "moor", "wood", "ia", "ar", "ora", "en", "ia", "an", "ath", "esse",
    "ina", "or",
]


def _place_name(rng: random.Random, used: set[str]) -> str:
    while True:
        word = rng.choice(_STARTS)
        if rng.random() < 0.55:
            word += rng.choice(_MIDS)
        end = rng.choice(_ENDS)
        # Alternate consonant and vowel at the joint so it stays pronounceable.
        if (word[-1].lower() in _VOWELS) == (end[0] in _VOWELS):
            continue
        name = word + end
        if name not in used:
            used.add(name)
            return name


# ---------------------------------------------------------------------------
# Terrain fields
# ---------------------------------------------------------------------------

def _make_field(rng: random.Random, width: float, height: float):
    waves = []
    for _ in range(3):
        wavelength = rng.uniform(0.35, 0.8) * max(width, height)
        angle = rng.uniform(0, math.pi)
        waves.append((math.cos(angle) * 2 * math.pi / wavelength,
                      math.sin(angle) * 2 * math.pi / wavelength,
                      rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 1.0)))

    def field(x: float, y: float) -> float:
        return sum(a * math.sin(kx * x + ky * y + ph) for kx, ky, ph, a in waves)

    return field


def _catalog_terrain() -> set[str]:
    path = Path(__file__).resolve().parent / "data" / "catalog.json"
    try:
        with open(path, encoding="utf-8") as handle:
            return set(json.load(handle)["terrain"])
    except (OSError, KeyError, ValueError):
        return {"plains", "forest", "hills", "mountains", "urban"}


# ---------------------------------------------------------------------------
# One attempt
# ---------------------------------------------------------------------------

def _scatter(rng: random.Random, n: int, width: float, height: float) -> list[Point]:
    """Jittered grid with exactly n sites."""
    cols = max(1, round(math.sqrt(n * width / height)))
    rows = max(1, math.ceil(n / cols))
    while cols * rows < n:
        cols += 1
    slots = [(c, r) for r in range(rows) for c in range(cols)]
    drop = rng.sample(range(len(slots)), len(slots) - n)
    for index in sorted(drop, reverse=True):
        del slots[index]
    cw, ch = width / cols, height / rows
    sites = []
    for c, r in slots:
        x = (c + 0.5 + rng.uniform(-0.38, 0.38)) * cw
        y = (r + 0.5 + rng.uniform(-0.38, 0.38)) * ch
        sites.append((x, y))
    return sites


def _attempt(rng: random.Random, n: int, width: float, height: float,
             nations: list[dict]) -> GameMap | None:
    sites = _scatter(rng, n, width, height)
    for _ in range(LLOYD_ROUNDS):
        cells = _voronoi(sites, width, height)
        sites = [_area_centroid(cell)[1] for cell in cells]
    # Stable order: by x then y of the site. Ids follow this order.
    sites.sort()
    cells = _voronoi(sites, width, height)

    # Neighbors: shared edge longer than a small threshold.
    threshold = 0.06 * math.sqrt(width * height / n)
    adj: list[list[int]] = [[] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if _shared_edge(sites, cells, i, j) > threshold:
                adj[i].append(j)
                adj[j].append(i)
    for lst in adj:
        lst.sort()
    if min(_bfs(adj, [0])) < 0:
        return None

    centers = [_area_centroid(cell)[1] for cell in cells]

    # Split along a wandering north-south boundary.
    amp = rng.uniform(0.04, 0.10)
    phases = [rng.uniform(0, 2 * math.pi) for _ in range(2)]
    freqs = [rng.uniform(1.0, 1.6), rng.uniform(2.0, 3.0)]
    shifts = [rng.uniform(0.5, 1.0), rng.uniform(0.2, 0.5)]

    def score(index: int) -> float:
        x, y = centers[index]
        wander = sum(s * math.sin(2 * math.pi * f * y / height + p)
                     for s, f, p in zip(shifts, freqs, phases))
        return x / width + amp * wander

    order = sorted(range(n), key=lambda i: (score(i), i))
    west_count = n // 2 if n % 2 == 0 else n // 2 + rng.randint(0, 1)
    side = [0] * n                       # 0 = west nation, 1 = east nation
    for i in order[west_count:]:
        side[i] = 1
    groups = [{i for i in range(n) if side[i] == k} for k in (0, 1)]
    if not all(_connected(adj, g) for g in groups):
        return None

    # Capitals: deep inside own territory, equally far from the front.
    depth = [_bfs(adj, sorted(groups[1 - k])) for k in (0, 1)]
    best = [max(depth[k][i] for i in groups[k]) for k in (0, 1)]
    cap_limit = min(best) + 1
    capitals = []
    for k in (0, 1):
        def cap_score(i, k=k):
            edge = 1.0 - centers[i][0] / width if k == 0 else centers[i][0] / width
            return depth[k][i] * 10.0 + edge + rng.random() * 0.3
        candidates = [i for i in sorted(groups[k]) if depth[k][i] <= cap_limit]
        capitals.append(max(candidates, key=cap_score))
    if abs(depth[0][capitals[0]] - depth[1][capitals[1]]) > 1:
        return None
    cap_dist = _bfs(adj, [capitals[0]])[capitals[1]]
    if cap_dist < (MIN_CAPITAL_STEPS if n >= 12 else 2):
        return None

    # Terrain from two smooth noise fields, by rank so the mix is steady.
    elevation = _make_field(rng, width, height)
    moisture = _make_field(rng, width, height)
    by_elev = sorted(range(n), key=lambda i: (-elevation(*centers[i]), i))
    mountains = max(1, round(0.08 * n))
    hills = round(0.22 * n)
    terrain = ["plains"] * n
    for rank, i in enumerate(by_elev):
        if rank < mountains:
            terrain[i] = "mountains"
        elif rank < mountains + hills:
            terrain[i] = "hills"
    flat = [i for i in range(n) if terrain[i] == "plains"]
    flat.sort(key=lambda i: (-moisture(*centers[i]), i))
    for i in flat[:round(0.40 * len(flat))]:
        terrain[i] = "forest"

    # One smoothing pass: a region mostly surrounded by one other terrain
    # (hills, forest or plains) joins it, so patches hold together.
    for i in range(n):
        if terrain[i] == "mountains" or not adj[i]:
            continue
        counts: dict[str, int] = {}
        for j in adj[i]:
            if terrain[j] != "mountains":
                counts[terrain[j]] = counts.get(terrain[j], 0) + 1
        for name in sorted(counts):
            if counts[name] * 5 >= len(adj[i]) * 3 and name != terrain[i]:
                terrain[i] = name
                break

    # Cities.
    city_total = max(1, round(2 * n / 30))
    is_city = [False] * n
    for k in (0, 1):
        cap = capitals[k]
        is_city[cap] = True
        terrain[cap] = "urban"
        chosen = [cap]
        pool = [i for i in sorted(groups[k]) if i != cap]
        count = min(city_total, len(pool))
        for _ in range(count):
            candidates = [i for i in pool if i not in chosen
                          and i not in adj[cap]]
            if not candidates:
                candidates = [i for i in pool if i not in chosen]
            dist_maps = [_bfs(adj, [c]) for c in chosen]

            def spread(i):
                return min(d[i] for d in dist_maps) + rng.random() * 0.9
            pick = max(candidates, key=spread)
            chosen.append(pick)
            is_city[pick] = True
            terrain[pick] = "urban" if rng.random() < 0.5 else "plains"

    # Production and capacity.
    production = [0] * n
    capacity = [0] * n
    capital_set = set(capitals)
    for i in range(n):
        if i in capital_set:
            production[i], capacity[i] = CAPITAL_PRODUCTION, CAPITAL_CAPACITY
        elif is_city[i]:
            production[i], capacity[i] = CITY_PRODUCTION, CITY_CAPACITY
        else:
            low, high = PRODUCTION_RANGE[terrain[i]]
            production[i] = rng.randint(low, high)
            capacity[i] = CAPACITY[terrain[i]]

    # Even out the totals: nudge adjustable regions of the richer/poorer side.
    for _ in range(200):
        totals = [sum(production[i] for i in groups[k]) for k in (0, 1)]
        gap = abs(totals[0] - totals[1])
        if gap <= 1:
            break
        rich = 0 if totals[0] > totals[1] else 1
        moved = False
        for i in sorted(groups[rich], key=lambda i: (-production[i], i)):
            if is_city[i]:
                continue
            if production[i] > PRODUCTION_RANGE[terrain[i]][0]:
                production[i] -= 1
                moved = True
                break
        if not moved:
            poor = 1 - rich
            for i in sorted(groups[poor], key=lambda i: (production[i], i)):
                if is_city[i]:
                    continue
                if production[i] < PRODUCTION_RANGE[terrain[i]][1]:
                    production[i] += 1
                    moved = True
                    break
        if not moved:
            break
    totals = [sum(production[i] for i in groups[k]) for k in (0, 1)]
    if abs(totals[0] - totals[1]) > MAX_PRODUCTION_GAP * max(totals):
        return None

    # Assemble.
    used: set[str] = set()
    names = [_place_name(rng, used) for _ in range(n)]
    width_digits = max(2, len(str(n)))
    ids = [f"r{i + 1:0{width_digits}d}" for i in range(n)]
    regions: dict[str, Region] = {}
    for i in range(n):
        polygon: list[Point] = []
        for x, y in cells[i]:
            point = (round(x, 1) + 0.0, round(y, 1) + 0.0)
            if not polygon or point != polygon[-1]:
                polygon.append(point)
        if len(polygon) > 1 and polygon[0] == polygon[-1]:
            polygon.pop()
        if len(polygon) < 3:
            return None
        cx, cy = centers[i]
        regions[ids[i]] = Region(
            id=ids[i], name=names[i], terrain=terrain[i],
            neighbors=[ids[j] for j in adj[i]],
            resources={"production": production[i]},
            capacity=capacity[i],
            owner=nations[side[i]]["id"],
            city=is_city[i],
            center=(round(cx, 1) + 0.0, round(cy, 1) + 0.0),
            polygon=polygon,
        )
    return GameMap(
        name="", seed=None, width=width, height=height,
        nations=[NationDef(id=nations[k]["id"], name=nations[k]["name"],
                           color=nations[k]["color"], capital=ids[capitals[k]])
                 for k in (0, 1)],
        regions=regions,
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate_map(seed: int, regions: int = 30, width: float = 1000.0,
                 height: float = 700.0,
                 nations: list[dict] | None = None) -> GameMap:
    """Generate a fair two-nation map. Same arguments, same map."""
    if nations is None:
        nations = DEFAULT_NATIONS
    if len(nations) != 2:
        raise ValueError("a map needs exactly two nations")
    if not 8 <= regions <= 120:
        raise ValueError(f"regions must be from 8 to 120, got {regions}")
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    terrain_names = _catalog_terrain()

    base = f"mapgen:{seed}:{regions}"
    for attempt in range(MAX_ATTEMPTS):
        rng = random.Random(base if attempt == 0 else f"{base}:{attempt}")
        result = _attempt(rng, regions, width, height, nations)
        if result is None:
            continue
        if any(r.terrain not in terrain_names for r in result.regions.values()):
            continue
        result.name = f"Seed {seed}"
        result.seed = seed
        try:
            result.validate()
        except ValueError:
            continue
        return result
    raise ValueError(
        f"could not generate a fair map for seed {seed} with {regions} regions "
        f"after {MAX_ATTEMPTS} attempts")
