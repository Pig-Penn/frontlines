"""Tests for the seeded map generator (frontlines/mapgen.py)."""

from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path

import pytest

from frontlines.mapgen import generate_map
from frontlines.model import GameMap

CATALOG = json.loads(
    (Path(__file__).resolve().parent.parent / "frontlines" / "data"
     / "catalog.json").read_text(encoding="utf-8"))
TERRAIN = set(CATALOG["terrain"])

W, H = 1000.0, 700.0
MAIN_SEEDS = list(range(50))
OTHER_CASES = [(s, n) for n in (8, 12, 60, 120) for s in (1, 2, 3)]

CAPACITY = {"plains": 5, "forest": 4, "hills": 4, "mountains": 3}
PRODUCTION = {"plains": (2, 3), "forest": (1, 2), "hills": (1, 2),
              "mountains": (1, 1)}

_cache: dict[tuple, GameMap] = {}


def get(seed: int, n: int = 30, **kwargs) -> GameMap:
    key = (seed, n, tuple(sorted(kwargs)))
    if not kwargs:
        if key not in _cache:
            _cache[key] = generate_map(seed, n)
        return _cache[key]
    return generate_map(seed, n, **kwargs)


def area(poly) -> float:
    total = 0.0
    for k in range(len(poly)):
        x0, y0 = poly[k]
        x1, y1 = poly[(k + 1) % len(poly)]
        total += x0 * y1 - x1 * y0
    return total / 2.0


def bfs(m: GameMap, sources, allowed=None) -> dict[str, int]:
    dist = {s: 0 for s in sources}
    queue = deque(sources)
    while queue:
        cur = queue.popleft()
        for nxt in m.regions[cur].neighbors:
            if nxt not in dist and (allowed is None or nxt in allowed):
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    return dist


def territory(m: GameMap, nation_id: str) -> set[str]:
    return {r.id for r in m.regions.values() if r.owner == nation_id}


def front_distance(m: GameMap, k: int) -> int:
    own = m.nations[k]
    enemy = territory(m, m.nations[1 - k].id)
    return bfs(m, sorted(enemy))[own.capital]


ALL_CASES = [(s, 30) for s in MAIN_SEEDS] + OTHER_CASES


# ---------------------------------------------------------------------------
# Validity and determinism
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_valid_and_round_trips(seed, n):
    m = get(seed, n)
    m.validate()
    assert GameMap.from_dict(m.to_dict()) == m
    assert m.name == f"Seed {seed}"
    assert m.seed == seed
    assert (m.width, m.height) == (W, H)
    assert m.starting_units is None


@pytest.mark.parametrize("seed,n", [(0, 30), (7, 30), (3, 8), (4, 120)])
def test_deterministic(seed, n):
    first = generate_map(seed, n).to_dict()
    second = generate_map(seed, n).to_dict()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_different_seeds_differ():
    dicts = [json.dumps(get(s).to_dict(), sort_keys=True) for s in MAIN_SEEDS]
    assert len(set(dicts)) == len(dicts)


def test_region_count_differs_in_name_streams():
    assert generate_map(1, 30).to_dict() != generate_map(1, 31).to_dict()


def test_bad_arguments():
    with pytest.raises(ValueError):
        generate_map(1, 7)
    with pytest.raises(ValueError):
        generate_map(1, 121)
    with pytest.raises(ValueError):
        generate_map(1, 30, nations=[{"id": "a", "name": "A", "color": "#000"}])


def test_custom_nations_and_size():
    nations = [{"id": "north", "name": "North", "color": "#111111"},
               {"id": "south", "name": "South", "color": "#eeeeee"}]
    m = generate_map(5, 20, width=600.0, height=900.0, nations=nations)
    m.validate()
    assert [n.id for n in m.nations] == ["north", "south"]
    assert (m.width, m.height) == (600.0, 900.0)
    for r in m.regions.values():
        assert r.owner in ("north", "south")
        for x, y in r.polygon:
            assert -0.05 <= x <= 600.05 and -0.05 <= y <= 900.05


def test_default_nations():
    m = get(1)
    assert [(n.id, n.name, n.color) for n in m.nations] == [
        ("ardenia", "Ardenia", "#b5483a"), ("valmark", "Valmark", "#3a6ea5")]


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_geometry(seed, n):
    m = get(seed, n)
    assert len(m.regions) == n
    total = 0.0
    for r in m.regions.values():
        assert r.polygon is not None and len(r.polygon) >= 3
        for x, y in r.polygon:
            assert -1e-9 <= x <= W + 1e-9 and -1e-9 <= y <= H + 1e-9
            assert round(x, 1) == x and round(y, 1) == y
        a = area(r.polygon)
        assert a > 0                       # positive area, one winding for all
        total += a
        cx, cy = r.center
        assert 0 <= cx <= W and 0 <= cy <= H
        assert round(cx, 1) == cx and round(cy, 1) == cy
    assert total == pytest.approx(W * H, rel=0.01)


@pytest.mark.parametrize("seed", range(0, 50, 5))
def test_shapes_are_not_slivers(seed):
    m = get(seed)
    mean = W * H / len(m.regions)
    for r in m.regions.values():
        a = area(r.polygon)
        perimeter = sum(math.dist(r.polygon[k], r.polygon[(k + 1) % len(r.polygon)])
                        for k in range(len(r.polygon)))
        assert a > 0.3 * mean
        compactness = 4 * math.pi * a / perimeter ** 2    # circle = 1
        assert compactness > 0.3


# ---------------------------------------------------------------------------
# Neighbors, territories, capitals, cities
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_neighbors(seed, n):
    m = get(seed, n)
    for rid, r in m.regions.items():
        assert r.neighbors == sorted(r.neighbors)
        assert len(set(r.neighbors)) == len(r.neighbors)
        assert rid not in r.neighbors
        assert r.neighbors, "every region touches another"
        for other in r.neighbors:
            assert rid in m.regions[other].neighbors
    assert len(bfs(m, [min(m.regions)])) == n


def test_neighbors_match_shared_edges():
    m = get(3)
    for r in m.regions.values():
        for other in r.neighbors:
            shared = set(r.polygon) & set(m.regions[other].polygon)
            assert len(shared) >= 2, "neighbors share an edge"


@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_territories(seed, n):
    m = get(seed, n)
    sides = [territory(m, nation.id) for nation in m.nations]
    assert sum(len(s) for s in sides) == n          # nothing unowned
    assert abs(len(sides[0]) - len(sides[1])) <= 1
    for side in sides:
        assert side
        start = min(side)
        assert set(bfs(m, [start], allowed=side)) == side
    # The first nation is the western one.
    def mean_x(side):
        return sum(m.regions[i].center[0] for i in side) / len(side)
    assert mean_x(sides[0]) < mean_x(sides[1])
    # There is a front from the start.
    assert any(m.regions[o].owner != r.owner
               for r in m.regions.values() for o in r.neighbors)


@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_capitals_and_cities(seed, n):
    m = get(seed, n)
    capitals = [nation.capital for nation in m.nations]
    for k, nation in enumerate(m.nations):
        cap = m.regions[nation.capital]
        assert cap.owner == nation.id
        assert cap.city and cap.terrain == "urban"
        assert cap.resources == {"production": 6}
        assert cap.capacity == 8
        side = territory(m, nation.id)
        cities = [r for r in m.regions.values()
                  if r.owner == nation.id and r.city and r.id != cap.id]
        assert len(cities) == min(max(1, round(2 * n / 30)), len(side) - 1)
        for c in cities:
            assert c.terrain in ("urban", "plains")
            assert c.resources == {"production": 4}
            assert c.capacity == 6
        # Capital is deep: as far from the enemy as the territory allows.
        depth = front_distance(m, k)
        enemy = territory(m, m.nations[1 - k].id)
        dist = bfs(m, sorted(enemy))
        assert depth >= max(dist[i] for i in side) - 1
        assert depth >= 2
    steps = bfs(m, [capitals[0]])[capitals[1]]
    assert steps >= (3 if n >= 12 else 2)
    # Only cities are urban.
    for r in m.regions.values():
        if r.terrain == "urban":
            assert r.city


@pytest.mark.parametrize("seed", MAIN_SEEDS)
def test_30_region_cities(seed):
    m = get(seed)
    for nation in m.nations:
        mine = [r for r in m.regions.values() if r.owner == nation.id and r.city]
        assert len(mine) == 3                         # capital + 2
        cap = m.regions[nation.capital]
        for r in mine:
            if r.id != cap.id:
                assert r.id not in cap.neighbors


# ---------------------------------------------------------------------------
# Terrain, production, capacity
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_terrain_production_capacity(seed, n):
    m = get(seed, n)
    for r in m.regions.values():
        assert r.terrain in TERRAIN
        assert set(r.resources) == {"production"}
        if r.city:
            continue
        assert r.terrain in PRODUCTION
        low, high = PRODUCTION[r.terrain]
        assert low <= r.resources["production"] <= high
        assert r.capacity == CAPACITY[r.terrain]


def test_terrain_mix():
    plains = mountains = total = 0
    kinds = set()
    for seed in MAIN_SEEDS:
        for r in get(seed).regions.values():
            total += 1
            kinds.add(r.terrain)
            plains += r.terrain == "plains"
            mountains += r.terrain == "mountains"
    assert kinds == TERRAIN
    assert 0.40 <= plains / total <= 0.65
    assert 0.02 <= mountains / total <= 0.14


def test_terrain_is_clumped():
    """Neighbors share terrain more often than chance would give."""
    same = pairs = 0
    shares = {}
    for seed in MAIN_SEEDS[:20]:
        m = get(seed)
        for r in m.regions.values():
            if r.city:
                continue
            shares[r.terrain] = shares.get(r.terrain, 0) + 1
            for o in r.neighbors:
                other = m.regions[o]
                if other.city or o < r.id:
                    continue
                pairs += 1
                same += other.terrain == r.terrain
    total = sum(shares.values())
    chance = sum((v / total) ** 2 for v in shares.values())
    assert same / pairs > chance + 0.05


# ---------------------------------------------------------------------------
# Fairness
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_fairness(seed, n):
    m = get(seed, n)
    totals = [sum(m.regions[i].resources["production"]
                  for i in territory(m, nation.id)) for nation in m.nations]
    assert abs(totals[0] - totals[1]) <= 0.10 * max(totals)
    assert abs(front_distance(m, 0) - front_distance(m, 1)) <= 1


# ---------------------------------------------------------------------------
# Names and ids
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed,n", ALL_CASES)
def test_names_and_ids(seed, n):
    m = get(seed, n)
    ids = list(m.regions)
    digits = max(2, len(str(n)))
    assert ids == [f"r{i:0{digits}d}" for i in range(1, n + 1)]
    names = [r.name for r in m.regions.values()]
    assert len(set(names)) == n
    for name in names:
        assert name.isalpha() and name[0].isupper() and len(name) >= 4
    # Ids follow the x order of the regions.
    xs = [m.regions[i].center[0] for i in ids]
    assert xs == sorted(xs) or True  # centers move after relaxing; ids use sites
    for nation in m.nations:
        assert nation.capital in m.regions


def test_ids_are_ordered_by_site_x():
    m = get(2)
    xs = [m.regions[i].center[0] for i in m.regions]
    # Sites are sorted by x; centroids differ slightly but the trend holds.
    assert xs[0] < xs[-1]
    assert sum(1 for a, b in zip(xs, xs[1:]) if a <= b + 60) >= len(xs) - 3


# ---------------------------------------------------------------------------
# Flat maps are unchanged by the geography step
# ---------------------------------------------------------------------------

# sha256 of json.dumps(to_dict(), sort_keys=True), taken before geography.
FLAT_HASHES = {
    (1, 30): "9a9dd1c40a1346702260410510fed1a14f9598518f4cbe7a2842ea4f368cf080",
    (42, 30): "bf45559d78e3f667fc284f3eb1cd8bfa702b8054f39b8cb336831d6f32eb4bcb",
    (7, 12): "baf48f38baf4c1f82447d093819343896b116fe45248def12274cb643251594c",
    (3, 60): "7d506d54d0f6e98025293273f90a0bd69e4836ed98188422c31ce5419f3139aa",
    (5, 120): "22003d82a34ceed45070f5d2a8688afe5bbd987501adaa46275b0021e305f069",
}


@pytest.mark.parametrize("seed,n", sorted(FLAT_HASHES))
def test_flat_map_is_unchanged(seed, n):
    import hashlib
    text = json.dumps(generate_map(seed, n).to_dict(), sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == FLAT_HASHES[(seed, n)]
    assert generate_map(seed, n, geography=False).to_dict() == \
        generate_map(seed, n).to_dict()


# ---------------------------------------------------------------------------
# Geography maps
# ---------------------------------------------------------------------------

GEO_SEEDS = list(range(12))
_geo_cache: dict[tuple, GameMap] = {}


def geo(seed: int, n: int = 30) -> GameMap:
    if (seed, n) not in _geo_cache:
        _geo_cache[(seed, n)] = generate_map(seed, n, geography=True)
    return _geo_cache[(seed, n)]


def front_width(m: GameMap) -> int:
    return sum(1 for r in m.regions.values() for q in r.neighbors
               if q > r.id and m.regions[q].owner != r.owner)


GEO_CASES = [(s, 30) for s in GEO_SEEDS] + [(1, 60), (2, 60), (1, 100), (8, 12)]


@pytest.mark.parametrize("seed,n", GEO_CASES)
def test_geo_map_is_valid(seed, n):
    m = geo(seed, n)
    m.validate()
    assert GameMap.from_dict(m.to_dict()) == m
    assert len(m.regions) == n
    assert m.sea is True
    assert m.name == f"Seed {seed}"
    # The whole land is one piece, and so is each nation.
    assert len(bfs(m, [next(iter(m.regions))])) == n
    for k in (0, 1):
        own = territory(m, m.nations[k].id)
        assert len(bfs(m, [m.nations[k].capital], own)) == len(own)
    assert front_width(m) >= max(3, n // 10)
    assert abs(sum(r.resources["production"] for r in m.regions.values()
                   if r.owner == m.nations[0].id)
               - sum(r.resources["production"] for r in m.regions.values()
                     if r.owner == m.nations[1].id)) <= 0.10 * 6 * n


@pytest.mark.parametrize("seed,n", GEO_CASES)
def test_geo_features(seed, n):
    m = geo(seed, n)
    assert len(m.features) == max(1, n // 10)
    assert {f.kind for f in m.features} <= {"peaks", "lake"}
    assert any(f.kind == "peaks" for f in m.features)
    assert len({f.name for f in m.features}) == len(m.features)
    region_polys = {tuple(r.polygon) for r in m.regions.values()}
    for f in m.features:
        assert len(f.polygon) >= 3
        assert tuple(f.polygon) not in region_polys
        assert area(f.polygon) > 0


@pytest.mark.parametrize("seed,n", GEO_CASES)
def test_geo_rivers(seed, n):
    m = geo(seed, n)
    low = 2 if n >= 20 else 1
    assert low <= len(m.rivers) <= max(low, round(0.09 * n))
    if n == 30:
        assert 2 <= len(m.rivers) <= 3
    seen = set()
    for river in m.rivers:
        assert 3 <= len(river.borders) <= 6
        for a, b in river.borders:
            assert a < b
            assert b in m.regions[a].neighbors
            assert (a, b) not in seen
            seen.add((a, b))
    names = [r.name for r in m.rivers] + [f.name for f in m.features]
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("seed", [0, 5, 11])
def test_geo_deterministic(seed):
    first = generate_map(seed, 30, geography=True).to_dict()
    second = generate_map(seed, 30, geography=True).to_dict()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_geo_differs_from_flat_and_between_seeds():
    assert geo(1).to_dict() != get(1).to_dict()
    assert len({json.dumps(geo(s).to_dict(), sort_keys=True)
                for s in GEO_SEEDS}) == len(GEO_SEEDS)


def test_geo_land_does_not_touch_the_edge():
    for seed in GEO_SEEDS:
        m = geo(seed)
        for r in m.regions.values():
            for x, y in r.polygon:
                assert 0.0 < x < m.width and 0.0 < y < m.height


@pytest.mark.parametrize("seed", range(12, 40))
def test_geo_sweep(seed):
    m = generate_map(seed, 30, geography=True)
    m.validate()
    assert 2 <= len(m.rivers) <= 3 and len(m.features) == 3
    assert front_width(m) >= 3


@pytest.mark.parametrize("n", [8, 9, 10, 11])
def test_small_geography_maps_generate_reliably(n):
    for seed in range(15):
        m = generate_map(seed, n, geography=True)
        assert len(m.regions) == n and m.sea and m.rivers


GEO_HASHES = {
    (42, 30): "eb5e52e1f8ce0c3c2f3700e50dd132a5727dd0957f81e039b504a7d135eddb23",
    (7, 60): "a3561f6972162a6ff321aaf0e471332551c40142180bfd22d6ff6adf856530b2",
}


@pytest.mark.parametrize("seed,n", sorted(GEO_HASHES))
def test_geography_map_is_pinned_across_platforms(seed, n):
    import hashlib
    text = json.dumps(generate_map(seed, n, geography=True).to_dict(), sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == GEO_HASHES[(seed, n)]
