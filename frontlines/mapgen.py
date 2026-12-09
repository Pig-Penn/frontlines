"""Seeded map generator: Voronoi regions, two nations, fair start.

The result is a ``model.GameMap`` that passes ``GameMap.validate()``.
Standard library only. All randomness comes from one ``random.Random``
seeded from ``"mapgen:{seed}:{regions}"``; when a draw fails a fairness or
validity check the generator is re-seeded with an attempt counter appended
(``"mapgen:{seed}:{regions}:{attempt}"``) and tried again, up to a limit.
"""

from __future__ import annotations

import heapq
import json
import math
import random
from collections import deque
from pathlib import Path

from .model import Feature, GameMap, NationDef, Region, River, SeaZone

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
    built = _populate(rng, n, width, height, nations, cells, adj, centers)
    return None if built is None else built[0]


def _populate(rng: random.Random, n: int, width: float, height: float,
              nations: list[dict], cells: list[list[Point]],
              adj: list[list[int]], centers: list[Point],
              elevation=None, moisture=None, side=None):
    """Everything after the cells and their neighbours are known: the split,
    capitals, terrain, cities, production and names. Returns
    ``(map, ids, used_names)`` or None when a check fails. The geography
    generator passes its own elevation and moisture fields and its own
    split (``side``, 0 or 1 for each region)."""
    if side is None:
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
    else:
        side = list(side)
        groups = [{i for i in range(n) if side[i] == k} for k in (0, 1)]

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
    if elevation is None:
        elevation = _make_field(rng, width, height)
    if moisture is None:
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
    game_map = GameMap(
        name="", seed=None, width=width, height=height,
        nations=[NationDef(id=nations[k]["id"], name=nations[k]["name"],
                           color=nations[k]["color"], capital=ids[capitals[k]])
                 for k in (0, 1)],
        regions=regions,
    )
    return game_map, ids, used


# ---------------------------------------------------------------------------
# Geography: coasts, impassable features, rivers (contracts section 9.7)
# ---------------------------------------------------------------------------

GEO_LAND_SHARE = 0.40       # share of all cells that are land or features
GEO_FALLOFF = 1.2           # how hard the land score drops towards the edges
SNAP = 0.05                 # vertices closer than this are the same vertex
RIVER_MIN, RIVER_MAX = 3, 6


def _noise_field(rng: random.Random, width: float, height: float, count: int,
                 low: float, high: float):
    """A sum of ``count`` sine waves with wavelengths low..high of the larger
    side; rougher than ``_make_field`` so coasts get bays and peninsulas."""
    waves = []
    for _ in range(count):
        wavelength = rng.uniform(low, high) * max(width, height)
        angle = rng.uniform(0, math.pi)
        waves.append((math.cos(angle) * 2 * math.pi / wavelength,
                      math.sin(angle) * 2 * math.pi / wavelength,
                      rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 1.0)))

    def field(x: float, y: float) -> float:
        return sum(a * math.sin(kx * x + ky * y + ph) for kx, ky, ph, a in waves)

    return field


def _on_border(cell: list[Point], width: float, height: float) -> bool:
    return any(x <= 1e-6 or y <= 1e-6 or x >= width - 1e-6 or y >= height - 1e-6
               for x, y in cell)


def _rounded(cell: list[Point]) -> list[Point]:
    polygon: list[Point] = []
    for x, y in cell:
        point = (round(x, 1) + 0.0, round(y, 1) + 0.0)
        if not polygon or point != polygon[-1]:
            polygon.append(point)
    if len(polygon) > 1 and polygon[0] == polygon[-1]:
        polygon.pop()
    return polygon


def _pick_features(land: set[int], adj_all: list[list[int]], count: int,
                   elev: list[float], wet: list[float]):
    """Choose ``count`` land cells as features: (peaks, lakes) index lists.
    Peaks cluster into ranges on high ground; lakes sit on wet low ground
    away from the coast. Removing them never disconnects the land."""
    lake_count = count // 3
    peak_count = count - lake_count
    removed: list[int] = []
    peaks: list[int] = []
    lakes: list[int] = []

    def take(order: list[int], into: list[int]) -> bool:
        for cand in order:
            if cand in removed:
                continue
            if _connected(adj_all, land - set(removed) - {cand}):
                removed.append(cand)
                into.append(cand)
                return True
        return False

    for _ in range(peak_count):
        def peak_rank(i):
            near = any(j in peaks for j in adj_all[i])
            return (-(elev[i] + (0.6 if near else 0.0)), i)
        if not take(sorted(land, key=peak_rank), peaks):
            return None
    for _ in range(lake_count):
        def lake_rank(i):
            inland = all(j in land for j in adj_all[i])
            return (-(wet[i] - elev[i] + (1.0 if inland else 0.0)), i)
        if not take(sorted(land, key=lake_rank), lakes):
            return None
    return peaks, lakes


def _land_split(rng: random.Random, n: int, adj: list[list[int]],
                centers: list[Point]) -> list[int] | None:
    """Two connected halves of an irregular landmass. The two ends of the
    land (its farthest-apart pair of regions) anchor the nations; regions are
    ranked by how much nearer they are to one end than the other, plus noise
    so the front wanders. Nation 0 anchors on the western end. A few noise
    draws are tried until both halves are connected."""
    first = rng.randrange(n)
    from_first = _bfs(adj, [first])
    end_a = max(range(n), key=lambda i: (from_first[i], -i))
    dist_a = _bfs(adj, [end_a])
    end_b = max(range(n), key=lambda i: (dist_a[i], -i))
    if centers[end_b][0] < centers[end_a][0]:
        end_a, end_b = end_b, end_a
        dist_a = _bfs(adj, [end_a])
    dist_b = _bfs(adj, [end_b])
    west = n // 2 if n % 2 == 0 else n // 2 + rng.randint(0, 1)
    for jitter in (0.6, 1.0, 0.3, 0.0):
        rank = sorted(range(n), key=lambda i: (
            dist_a[i] - dist_b[i] + rng.uniform(-jitter, jitter), i))
        side = [1] * n
        for i in rank[:west]:
            side[i] = 0
        if all(_connected(adj, {i for i in range(n) if side[i] == k})
               for k in (0, 1)):
            return side
    return None


def _build_rivers(rng: random.Random, n: int, cells: list[list[Point]],
                  land: set[int], region_cells: list[int],
                  lake_cells: list[int], peak_cells: list[int],
                  radj: list[list[int]], terrain: list[str], elevation):
    """Rivers along region borders, downhill to the coast or a lake.
    ``region_cells[k]`` is the cell index of region k. Returns a list of
    border lists, each border a pair of region indices (low, high), or None."""
    verts: list[Point] = []
    grid: dict[tuple[int, int], list[int]] = {}

    def snap(p: Point) -> int:
        kx, ky = int(math.floor(p[0] / SNAP)), int(math.floor(p[1] / SNAP))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for v in grid.get((kx + dx, ky + dy), ()):
                    if math.hypot(verts[v][0] - p[0], verts[v][1] - p[1]) < SNAP:
                        return v
        verts.append(p)
        grid.setdefault((kx, ky), []).append(len(verts) - 1)
        return len(verts) - 1

    cell_verts: list[list[int]] = []
    for cell in cells:
        ring: list[int] = []
        for p in cell:
            v = snap(p)
            if not ring or ring[-1] != v:
                ring.append(v)
        if len(ring) > 1 and ring[0] == ring[-1]:
            ring.pop()
        cell_verts.append(ring)

    terminal: set[int] = set()
    lake_set = set(lake_cells)
    for i in range(len(cells)):
        if i not in land or i in lake_set:
            terminal.update(cell_verts[i])

    owners: dict[tuple[int, int], list[int]] = {}
    for k, ci in enumerate(region_cells):
        ring = cell_verts[ci]
        for t in range(len(ring)):
            a, b = ring[t], ring[(t + 1) % len(ring)]
            if a != b:
                owners.setdefault((min(a, b), max(a, b)), []).append(k)
    graph: dict[int, list[tuple[int, tuple[int, int]]]] = {}
    for (a, b) in sorted(owners):
        pair = owners[(a, b)]
        if len(pair) == 2:
            lo, hi = min(pair), max(pair)
            if hi in radj[lo]:
                graph.setdefault(a, []).append((b, (lo, hi)))
                graph.setdefault(b, []).append((a, (lo, hi)))
    elev = {v: elevation(*verts[v]) for v in graph}

    starts: set[int] = set()
    for ci in peak_cells:
        starts.update(cell_verts[ci])
    for k, ci in enumerate(region_cells):
        if terrain[k] in ("mountains", "hills"):
            starts.update(cell_verts[ci])
    starts = {v for v in starts if v in graph and v not in terminal}
    ordered = sorted(starts, key=lambda v: (-elev[v], v))
    ordered = ordered[:max(12, len(ordered) * 2 // 3)]
    rng.shuffle(ordered)
    # Last resort: any inland vertex, highest first.
    anywhere = sorted((v for v in graph if v not in terminal),
                      key=lambda v: (-elev[v], v))

    required = 2 if n >= 20 else 1
    target = max(required, round(0.09 * n))
    used_edges: set[tuple[int, int]] = set()
    used_verts: set[int] = set()
    rivers: list[list[tuple[int, int]]] = []

    def trace(start: int):
        path: list[tuple[int, int]] = []
        seen = [start]
        cur = start
        while len(path) < RIVER_MAX:
            options = [(nxt, pair) for nxt, pair in graph.get(cur, [])
                       if pair not in used_edges and pair not in path
                       and nxt not in seen and elev[nxt] < elev[cur]]
            if not options:
                break
            options.sort(key=lambda o: (elev[o[0]], o[0]))
            pick = options[0] if rng.random() < 0.7 else rng.choice(options)
            path.append(pick[1])
            seen.append(pick[0])
            cur = pick[0]
            if cur in terminal:
                return path, seen, True
        return path, seen, False

    for strict, pool in ((True, ordered), (False, ordered), (False, anywhere)):
        for start in pool:
            if len(rivers) >= target:
                break
            if start in used_verts:
                continue
            path, seen, reached = trace(start)
            if len(path) < RIVER_MIN or (strict and not reached):
                continue
            rivers.append(path)
            used_edges.update(path)
            used_verts.update(seen)
    if len(rivers) < required:
        return None
    return rivers


def _grid_interior(m: int, width: float, height: float) -> int:
    """Cells of a jittered grid of m sites that do not touch the border."""
    cols = max(1, round(math.sqrt(m * width / height)))
    rows = max(1, math.ceil(m / cols))
    return max(0, cols - 2) * max(0, rows - 2)


def _attempt_geo(rng: random.Random, n: int, width: float, height: float,
                 nations: list[dict], geometry: dict | None = None) -> GameMap | None:
    feature_total = max(1, n // 10)
    land_total = n + feature_total
    m = math.ceil(land_total / GEO_LAND_SHARE)
    # Land may not touch the map edge, so the jittered grid must have enough
    # interior cells; small maps get more sites (larger maps are unchanged).
    while _grid_interior(m, width, height) < land_total:
        m += 1

    sites = _scatter(rng, m, width, height)
    for _ in range(LLOYD_ROUNDS):
        cells = _voronoi(sites, width, height)
        sites = [_area_centroid(cell)[1] for cell in cells]
    sites.sort()
    cells = _voronoi(sites, width, height)
    threshold = 0.06 * math.sqrt(width * height / m)
    adj_all: list[list[int]] = [[] for _ in range(m)]
    for i in range(m):
        for j in range(i + 1, m):
            if _shared_edge(sites, cells, i, j) > threshold:
                adj_all[i].append(j)
                adj_all[j].append(i)
    centers = [_area_centroid(cell)[1] for cell in cells]
    border = [_on_border(cell, width, height) for cell in cells]

    # Land: grow one continent from the best cell, always taking the
    # best-scoring neighbour, so the coast follows the noise.
    noise = _noise_field(rng, width, height, 5, 0.15, 0.45)

    def land_score(i: int) -> float:
        x, y = centers[i]
        dx, dy = (x / width - 0.5) / 0.5, (y / height - 0.5) / 0.5
        return 1.3 * noise(x, y) - GEO_FALLOFF * (dx * dx + dy * dy)

    scores = [land_score(i) for i in range(m)]
    inner = [i for i in range(m) if not border[i]]
    if not inner:
        return None
    heap = [(-scores[max(inner, key=lambda i: (scores[i], -i))],
             max(inner, key=lambda i: (scores[i], -i)))]
    land: set[int] = set()
    queued = {heap[0][1]}
    while heap and len(land) < land_total:
        _, i = heapq.heappop(heap)
        land.add(i)
        for j in adj_all[i]:
            if j not in queued and not border[j]:
                queued.add(j)
                heapq.heappush(heap, (-scores[j], j))
    if len(land) < land_total:
        return None

    elevation = _make_field(rng, width, height)
    moisture = _make_field(rng, width, height)
    elev = [elevation(*c) for c in centers]
    wet = [moisture(*c) for c in centers]
    picked = _pick_features(land, adj_all, feature_total, elev, wet)
    if picked is None:
        return None
    peak_cells, lake_cells = picked

    region_cells = sorted(land - set(peak_cells) - set(lake_cells))
    index = {ci: k for k, ci in enumerate(region_cells)}
    radj = [[index[j] for j in adj_all[ci] if j in index] for ci in region_cells]
    if min(_bfs(radj, [0])) < 0:
        return None
    side = _land_split(rng, n, radj, [centers[ci] for ci in region_cells])
    if side is None:
        return None
    built = _populate(rng, n, width, height, nations,
                      [cells[ci] for ci in region_cells], radj,
                      [centers[ci] for ci in region_cells],
                      elevation=elevation, moisture=moisture, side=side)
    if built is None:
        return None
    game_map, ids, used = built

    # The front must be wide enough to fight over.
    front = sum(1 for k in range(n) for j in radj[k] if j > k
                and game_map.regions[ids[k]].owner != game_map.regions[ids[j]].owner)
    if front < max(3, n // 10):
        return None

    terrain = [game_map.regions[i].terrain for i in ids]
    paths = _build_rivers(rng, n, cells, land, region_cells, lake_cells,
                          peak_cells, radj, terrain, elevation)
    if paths is None:
        return None
    rivers = [River(name=_place_name(rng, used),
                    borders=[(ids[lo], ids[hi]) for lo, hi in path])
              for path in paths]
    features = []
    for ci in peak_cells:
        features.append(Feature("peaks", _place_name(rng, used) + " Peaks",
                                _rounded(cells[ci])))
    for ci in lake_cells:
        features.append(Feature("lake", "Lake " + _place_name(rng, used),
                                _rounded(cells[ci])))
    if any(len(f.polygon) < 3 for f in features):
        return None
    game_map.sea = True
    game_map.rivers = rivers
    game_map.features = features
    if geometry is not None:
        # What the sea zones need (contracts 15.1): every cell, which are
        # land, and which region sits on which land cell.
        geometry.update(cells=cells, adj=adj_all, centers=centers, border=border,
                        land=land, region_cells=region_cells, ids=ids,
                        elevation=elevation, moisture=moisture, used=used)
    return game_map


def _place_deposits(game_map: GameMap, seed: int, regions: int) -> None:
    """Oil and steel deposits (contracts 11.1), drawn from their own
    generator after the map is final. Per nation and resource,
    ``max(1, (regions + 6) // 12)`` deposits of 1 on its starting regions:
    never a capital, at most one kind per region, and the first on a border
    region when it has one free. Oil before steel, nations in id order,
    candidates sorted by region id before each draw."""
    rng = random.Random(f"mapgen-eco:{seed}:{regions}")
    count = max(1, (regions + 6) // 12)
    capitals = {nation.capital for nation in game_map.nations}
    for resource in ("oil", "steel"):
        for nation in sorted(game_map.nations, key=lambda n: n.id):
            def free(border_only: bool) -> list[str]:
                found = []
                for rid in sorted(game_map.regions):
                    region = game_map.regions[rid]
                    if (region.owner != nation.id or rid in capitals
                            or "oil" in region.resources
                            or "steel" in region.resources):
                        continue
                    if border_only and not any(
                            game_map.regions[n].owner != nation.id
                            for n in region.neighbors):
                        continue
                    found.append(rid)
                return found
            for index in range(count):
                candidates = free(border_only=(index == 0)) or free(False)
                if not candidates:
                    break
                game_map.regions[rng.choice(candidates)].resources[resource] = 1


# ---------------------------------------------------------------------------
# Sea zones (contracts 15.1)
# ---------------------------------------------------------------------------

SEA_FORMS = ["Gulf of {}", "{} Sound", "Sea of {}", "{} Bay", "{} Sea",
             "Gulf of {}", "{} Strait", "{} Deep"]
SEA_RELAX_ROUNDS = 6
SEA_SHORE_WEIGHT = 1.0


def _zone_count(regions: int) -> int:
    return max(3, min(12, round(regions * 7 / 30)))


def _grow_zones(seeds: list[int], sea: list[int], adj: list[list[int]],
                centers: list[Point], areas: list[float],
                shores: list[float]) -> dict[int, int]:
    """Grow one zone from each seed over the cells ``sea``. The zone with the
    least weight so far (its sea area plus its shore, each as a share of the
    whole) takes its unclaimed neighbouring cell nearest its seed, so the
    zones come out contiguous and of similar area and shore length."""
    inside = set(sea)
    owner = {c: k for k, c in enumerate(seeds)}
    weights = [areas[c] / (sum(areas[i] for i in sea) or 1.0)
               + SEA_SHORE_WEIGHT * shores[c] / (sum(shores[i] for i in sea) or 1.0)
               for c in range(len(areas))]
    area = [weights[c] for c in seeds]
    heaps: list[list[tuple[float, int]]] = [[] for _ in seeds]

    def push(k: int, cell: int) -> None:
        for nxt in adj[cell]:
            if nxt in inside and nxt not in owner:
                sx, sy = centers[seeds[k]]
                x, y = centers[nxt]
                heapq.heappush(heaps[k], (math.hypot(x - sx, y - sy), nxt))

    for k, cell in enumerate(seeds):
        push(k, cell)
    live = [k for k in range(len(seeds))]
    while live:
        k = min(live, key=lambda q: (area[q], q))
        heap = heaps[k]
        while heap and heap[0][1] in owner:
            heapq.heappop(heap)
        if not heap:
            live.remove(k)
            continue
        _, cell = heapq.heappop(heap)
        owner[cell] = k
        area[k] += weights[cell]
        push(k, cell)
    return owner


def _edge_sea(geometry: dict) -> list[int]:
    """The sea joined to the map's edge, sorted (the largest piece, should it
    ever be split); [] when there is none."""
    cells, adj = geometry["cells"], geometry["adj"]
    border, land = geometry["border"], geometry["land"]
    edge = [i for i in range(len(cells)) if border[i] and i not in land]
    seen = set(edge)
    stack = list(edge)
    while stack:
        cur = stack.pop()
        for nxt in adj[cur]:
            if nxt not in land and nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    pieces = []
    left = set(seen)
    while left:
        start = min(left)
        piece = {start}
        stack = [start]
        while stack:
            cur = stack.pop()
            for nxt in adj[cur]:
                if nxt in left and nxt not in piece:
                    piece.add(nxt)
                    stack.append(nxt)
        left -= piece
        pieces.append(piece)
    if not pieces:
        return []
    return sorted(max(pieces, key=lambda p: (len(p), -min(p))))


def _make_sea_zones(game_map: GameMap, geometry: dict, seed: int,
                    regions: int) -> None:
    """Partition the sea joined to the map's edge into zones, from their own
    generator, and write ``game_map.sea_zones``."""
    cells, adj = geometry["cells"], geometry["adj"]
    centers, border = geometry["centers"], geometry["border"]
    land = geometry["land"]
    region_of = {ci: geometry["ids"][k]
                 for k, ci in enumerate(geometry["region_cells"])}
    region_of.update(geometry.get("island_cells", {}))   # contracts 16.1
    rng = random.Random(f"mapgen-sea:{seed}:{regions}")
    areas = [abs(_area_centroid(cell)[0]) for cell in cells]

    sea = _edge_sea(geometry)
    if not sea:
        return
    sea_set = set(sea)

    def shore(i: int) -> list[str]:
        return sorted({region_of[j] for j in adj[i] + [i] if j in region_of})

    shores = [0.0] * len(cells)
    for i in sea:
        shores[i] = float(len(shore(i)))
    coastal = [i for i in sea if shores[i]]
    count = min(_zone_count(regions), len(coastal))
    if count < 1:
        return

    # Seeds spaced around the coast: the first at random, each next the
    # coastal cell farthest from those chosen.
    def dist(a: int, b: int) -> float:
        return math.hypot(centers[a][0] - centers[b][0],
                          centers[a][1] - centers[b][1])
    seeds = [rng.choice(coastal)]
    while len(seeds) < count:
        seeds.append(max((c for c in coastal if c not in seeds),
                         key=lambda c: (min(dist(c, s) for s in seeds), -c)))

    owner = _grow_zones(seeds, sea, adj, centers, areas, shores)
    for _ in range(SEA_RELAX_ROUNDS):
        moved = []
        for k in range(count):
            members = [c for c, q in owner.items() if q == k]
            total = sum(areas[c] for c in members) or 1.0
            mx = sum(centers[c][0] * areas[c] for c in members) / total
            my = sum(centers[c][1] * areas[c] for c in members) / total
            options = [c for c in members if shore(c)]
            moved.append(min(options, key=lambda c: (
                math.hypot(centers[c][0] - mx, centers[c][1] - my), c)))
        if moved == seeds or len(set(moved)) < count:
            break
        seeds = moved
        owner = _grow_zones(seeds, sea, adj, centers, areas, shores)

    members: list[list[int]] = [[] for _ in range(count)]
    for cell in sorted(owner):
        members[owner[cell]].append(cell)
    # Number the zones by their angle round the land, west first.
    land_x = sum(centers[c][0] for c in land) / len(land)
    land_y = sum(centers[c][1] for c in land) / len(land)

    def middle(cs: list[int]) -> Point:
        total = sum(areas[c] for c in cs) or 1.0
        return (sum(centers[c][0] * areas[c] for c in cs) / total,
                sum(centers[c][1] * areas[c] for c in cs) / total)
    order = sorted(range(count), key=lambda k: (
        math.atan2(middle(members[k])[1] - land_y,
                   middle(members[k])[0] - land_x), k))
    zone_of_cell = {}
    for number, k in enumerate(order, 1):
        for cell in members[k]:
            zone_of_cell[cell] = f"s{number:02d}"

    used = {r.name for r in game_map.regions.values()}
    used |= {r.name for r in game_map.rivers}
    used |= {f.name.replace("Lake ", "").replace(" Peaks", "")
             for f in game_map.features}
    zones: dict[str, SeaZone] = {}
    for number, k in enumerate(order, 1):
        zid = f"s{number:02d}"
        cs = members[k]
        coast = sorted({r for c in cs for r in shore(c)})
        near = sorted({zone_of_cell[j] for c in cs for j in adj[c]
                       if j in zone_of_cell} - {zid})
        mx, my = middle(cs)
        centre = min(cs, key=lambda c: (math.hypot(centers[c][0] - mx,
                                                   centers[c][1] - my), c))
        form = rng.choice(SEA_FORMS)
        name = form.format(_place_name(rng, used))
        zones[zid] = SeaZone(
            id=zid, name=name, neighbors=near, coast=coast,
            center=(round(centers[centre][0], 1) + 0.0,
                    round(centers[centre][1], 1) + 0.0),
            polygons=[_rounded(cells[c]) for c in cs])
    game_map.sea_zones = zones


# ---------------------------------------------------------------------------
# Islands (contracts 16.1)
# ---------------------------------------------------------------------------

ISLAND_SCALE = 0.6          # an island's polygon: its cell scaled about its centroid
ISLAND_NEAR_RING = 2        # "near" land: within this many cells of the land


def island_count(regions: int) -> int:
    """How many islands a navy geography map of this size has, half for each
    nation (contracts 16.1). A module function so a playtest can replace it."""
    return 0 if regions < 12 else 2 if regions < 24 else 4


def _add_islands(game_map: GameMap, geometry: dict, seed: int, regions: int,
                 count: int, economy: bool) -> bool:
    """Put ``count`` islands, half for each nation, on cells of the sea joined
    to the edge. False when they cannot be placed."""
    cells, adj, centers = geometry["cells"], geometry["adj"], geometry["centers"]
    land, border = geometry["land"], geometry["border"]
    sea = _edge_sea(geometry)
    rng = random.Random(f"mapgen-isle:{seed}:{regions}")

    # How far each sea cell is from the land, in cells.
    reach = {c: 0 for c in land}
    queue = sorted(land)
    for cur in queue:
        for nxt in adj[cur]:
            if nxt not in reach:
                reach[nxt] = reach[cur] + 1
                queue.append(nxt)

    def tier(c: int) -> int:
        # 0: off the coast, near land, not on the map's edge; 1: any other
        # cell off the coast; 2: a cell touching land.
        if reach.get(c, 99) <= 1:
            return 2
        return 0 if reach.get(c, 99) <= ISLAND_NEAR_RING and not border[c] else 1

    def from_regions(c: int, owner: str) -> float:
        return min(math.hypot(centers[c][0] - r.center[0], centers[c][1] - r.center[1])
                   for r in game_map.regions.values() if r.owner == owner)

    nations = [nation.id for nation in game_map.nations]
    near = {c: [from_regions(c, nid) for nid in nations] for c in sea}
    per_nation = count // 2
    chosen: list[int] = []
    owner_of: dict[int, int] = {}
    for round_ in range(per_nation):
        for k in (0, 1):
            pool = [c for c in sea if c not in chosen
                    and near[c][k] < near[c][1 - k]
                    and not any(c in adj[o] for o in chosen)]
            if not pool:
                return False
            best = min(tier(c) for c in pool)
            pool = [c for c in pool if tier(c) == best]
            if not chosen:
                pick = rng.choice(pool)
            else:
                pick = max(pool, key=lambda c: (min(math.hypot(
                    centers[c][0] - centers[o][0], centers[c][1] - centers[o][1])
                    for o in chosen), -c))
            chosen.append(pick)
            owner_of[pick] = k

    # Terrain from the mainland's own fields, cut where the mainland's cuts
    # fall (by rank, as for its regions); never mountains.
    elevation, moisture = geometry["elevation"], geometry["moisture"]
    main = [r for r in game_map.regions.values()]
    m = len(main)
    elevs = sorted((elevation(*r.center) for r in main), reverse=True)
    wets = sorted((moisture(*r.center) for r in main), reverse=True)
    cut = max(1, round(0.08 * m)) + round(0.22 * m)
    hill_at = elevs[min(cut, m) - 1]
    forest_at = wets[max(0, min(m - 1, round(0.28 * m) - 1))]

    used = set(geometry["used"])
    width_digits = max(2, len(str(len(main))))
    isle_cells: dict[int, str] = {}
    made = {0: 0, 1: 0}
    for c in sorted(chosen):
        k = owner_of[c]
        cx, cy = centers[c]
        x, y = round(cx, 1) + 0.0, round(cy, 1) + 0.0
        polygon = _rounded([(cx + ISLAND_SCALE * (px - cx), cy + ISLAND_SCALE * (py - cy))
                            for px, py in cells[c]])
        if len(polygon) < 3:
            return False
        if elevation(x, y) >= hill_at:
            terrain = "hills"
        elif moisture(x, y) >= forest_at:
            terrain = "forest"
        else:
            terrain = "plains"
        low, high = PRODUCTION_RANGE[terrain]
        rid = f"r{len(game_map.regions) + 1:0{width_digits}d}"
        resources = {"production": rng.randint(low, high)}
        if economy:
            resources["manpower"] = 1
            resources["oil" if made[k] == 0 else "steel"] = 1
        made[k] += 1
        game_map.regions[rid] = Region(
            id=rid, name=_place_name(rng, used), terrain=terrain, neighbors=[],
            resources=resources, capacity=CAPACITY[terrain],
            owner=nations[k], city=False, center=(x, y), polygon=polygon)
        isle_cells[c] = rid
    geometry["island_cells"] = isle_cells
    return True


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate_map(seed: int, regions: int = 30, width: float = 1000.0,
                 height: float = 700.0,
                 nations: list[dict] | None = None,
                 geography: bool = False,
                 economy: bool = False,
                 navy: bool = False) -> GameMap:
    """Generate a fair two-nation map. Same arguments, same map.

    With ``geography`` the map is one continent in a sea, with impassable
    peaks and lakes and a few rivers (contracts section 9.7). With ``economy``
    every region also gets ``resources.manpower`` (contracts 10.3): 3 for a
    capital, 2 for another city, 1 otherwise, and oil and steel deposits are
    placed (contracts 11.1) from a separate generator, so nothing else on the
    map changes. With ``navy`` (and ``geography``) the sea around the continent
    is split into sea zones (contracts 15.1), again from a separate generator."""
    if nations is None:
        nations = DEFAULT_NATIONS
    if len(nations) != 2:
        raise ValueError("a map needs exactly two nations")
    if not 8 <= regions <= 120:
        raise ValueError(f"regions must be from 8 to 120, got {regions}")
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    terrain_names = _catalog_terrain()

    # The mainland of a navy map is the map of that many fewer regions (16.1).
    isles = island_count(regions) if navy and geography else 0
    land_regions = regions - isles
    base = (f"mapgen-geo:{seed}:{land_regions}" if geography
            else f"mapgen:{seed}:{regions}")
    make = _attempt_geo if geography else _attempt
    for attempt in range(MAX_ATTEMPTS):
        rng = random.Random(base if attempt == 0 else f"{base}:{attempt}")
        geometry: dict = {}
        result = (make(rng, land_regions, width, height, nations, geometry)
                  if geography else make(rng, regions, width, height, nations))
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
        if economy:
            capitals = {nation.capital for nation in result.nations}
            for region_id, region in result.regions.items():
                region.resources["manpower"] = (
                    3 if region_id in capitals else 2 if region.city else 1)
            _place_deposits(result, seed, land_regions)
        if navy and geography:
            if isles and not _add_islands(result, geometry, seed, regions,
                                          isles, economy):
                continue
            _make_sea_zones(result, geometry, seed, regions)
            try:
                result.validate()
            except ValueError:
                if isles:
                    continue
                raise
        return result
    raise ValueError(
        f"could not generate a fair map for seed {seed} with {regions} regions "
        f"after {MAX_ATTEMPTS} attempts")
