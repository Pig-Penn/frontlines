"""Islands in the map format, the generator and the setup (contracts 16.1)."""

from __future__ import annotations

import math
from dataclasses import replace
from functools import lru_cache

import pytest

from frontlines import mapgen
from frontlines.mapgen import generate_map, island_count
from frontlines.model import GameMap
from frontlines.setup import default_placements, initial_state, starting_port

from naval_world import FULL, NAVYTECH, SUPPLY

CASES = [(s, 30) for s in range(1, 9)] + [(3, 12), (4, 20), (1, 24), (2, 60), (1, 120)]


@lru_cache(maxsize=None)
def navy_map(seed: int, n: int, economy: bool = True) -> GameMap:
    return generate_map(seed, n, geography=True, economy=economy, navy=True)


def test_island_count():
    assert [island_count(n) for n in (8, 11, 12, 23, 24, 30, 120)] == [0, 0, 2, 2, 4, 4, 4]


@pytest.mark.parametrize("seed,n", CASES)
@pytest.mark.parametrize("economy", [True, False])
def test_the_mainland_is_the_map_of_fewer_regions(seed, n, economy):
    m = navy_map(seed, n, economy)
    k = island_count(n)
    plain = generate_map(seed, n - k, geography=True, economy=economy).to_dict()
    data = m.to_dict()
    isles = set(m.islands())
    assert len(isles) == k
    assert [r for r in data["regions"] if r["id"] not in isles] == plain["regions"]
    for key in ("nations", "rivers", "features", "width", "height", "name", "seed"):
        assert data[key] == plain[key]
    assert len(m.regions) == n


@pytest.mark.parametrize("seed,n", CASES)
def test_the_islands(seed, n):
    m = navy_map(seed, n)
    m.validate()
    k = island_count(n)
    isles = m.islands()
    assert isles == sorted(isles) and len(isles) == k
    mainland = [r for r in sorted(m.regions) if r not in isles]
    # ids follow the mainland's
    assert sorted(m.regions) == mainland + isles
    assert isles == sorted(m.regions)[n - k:]
    assert all(m.is_island(r) for r in isles) and not any(m.is_island(r) for r in mainland)
    names = [r.name for r in m.regions.values()]
    names += [r.name for r in m.rivers] + [z.name for z in m.sea_zones.values()]
    assert len(set(names)) == len(names)
    capitals = {nation.capital for nation in m.nations}
    for nation in m.nations:
        mine = [r for r in isles if m.regions[r].owner == nation.id]
        assert len(mine) == k // 2
        assert [m.regions[r].resources.get("oil", 0) for r in mine] == [1, 0][:len(mine)]
        assert [m.regions[r].resources.get("steel", 0) for r in mine] == [0, 1][:len(mine)]
        own = [m.regions[r].center for r in mainland if m.regions[r].owner == nation.id]
        foe = [m.regions[r].center for r in mainland if m.regions[r].owner != nation.id]

        def near(c, group):
            return min(math.dist(c, p) for p in group)
        for r in mine:
            assert near(m.regions[r].center, own) < near(m.regions[r].center, foe)
    for r in isles:
        region = m.regions[r]
        assert r not in capitals and not region.city
        assert region.terrain in ("plains", "forest", "hills")
        assert region.neighbors == []
        assert region.resources["manpower"] == 1
        assert region.resources["production"] >= 1
        assert region.capacity == mapgen.CAPACITY[region.terrain]
        assert m.zones_of(r)                       # a coast of its own
        cx, cy = region.center
        for x, y in region.polygon:                # inside its own cell, 0.6 scale
            assert math.dist((x, y), (cx, cy)) < 400
    # no region lists an island, and every island is a coast of a zone
    assert all(not set(m.regions[r].neighbors) & set(isles) for r in mainland)


def test_a_map_without_economy_has_no_deposits_on_islands():
    m = navy_map(2, 30, False)
    assert all(m.regions[r].resources.keys() == {"production"} for r in m.islands())


def test_island_polygon_is_the_cell_scaled_about_its_centre():
    m = navy_map(1, 30)
    for r in m.islands():
        region = m.regions[r]
        zone_polys = [p for z in m.sea_zones.values() for p in z.polygons]
        cx, cy = region.center
        # the scaled polygon sits inside some zone cell, and shares its centroid
        px = sum(x for x, _ in region.polygon) / len(region.polygon)
        py = sum(y for _, y in region.polygon) / len(region.polygon)
        assert math.dist((px, py), (cx, cy)) < 40
        cell = next(p for p in zone_polys if _inside(cx, cy, p))
        for x, y in region.polygon:
            assert _inside(x, y, cell)


def _inside(x, y, poly):
    hit = False
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % len(poly)]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def test_generation_is_deterministic_and_round_trips():
    m = navy_map(3, 30)
    again = generate_map(3, 30, geography=True, economy=True, navy=True)
    assert again.to_dict() == m.to_dict()
    back = GameMap.from_dict(m.to_dict())
    back.validate()
    assert back.to_dict() == m.to_dict()
    assert back.islands() == m.islands()


def test_island_count_can_be_replaced():
    original = mapgen.island_count
    try:
        mapgen.island_count = lambda n: 0
        none = generate_map(3, 30, geography=True, economy=True, navy=True)
        assert none.islands() == [] and none.sea_zones
        mapgen.island_count = lambda n: 2
        two = generate_map(3, 30, geography=True, economy=True, navy=True)
        assert len(two.islands()) == 2 and len(two.regions) == 30
    finally:
        mapgen.island_count = original


def test_failed_islands_use_the_next_attempt(monkeypatch):
    real = mapgen._add_islands
    calls = []

    def flaky(*args):
        calls.append(1)
        return False if len(calls) == 1 else real(*args)
    monkeypatch.setattr(mapgen, "_add_islands", flaky)
    m = generate_map(3, 30, geography=True, economy=True, navy=True)
    assert len(calls) == 2 and len(m.islands()) == 4
    m.validate()
    assert m.to_dict() != navy_map(3, 30).to_dict()


def test_without_navy_nothing_changes():
    m = generate_map(3, 30, geography=True, economy=True)
    assert m.islands() == [] and not m.sea_zones and len(m.regions) == 30


# -- validate --------------------------------------------------------------------

def test_validate_islands_need_zones():
    m = GameMap.from_dict(navy_map(1, 30).to_dict())
    m.sea_zones = {}
    with pytest.raises(ValueError, match="not connected"):
        m.validate()


def test_validate_refuses_an_island_capital():
    m = GameMap.from_dict(navy_map(1, 30).to_dict())
    island = m.islands()[0]
    owner = m.regions[island].owner
    m.regions[island].city = True
    m.nations[[n.id for n in m.nations].index(owner)].capital = island
    with pytest.raises(ValueError, match="island"):
        m.validate()


def test_validate_needs_the_whole_graph_joined():
    m = GameMap.from_dict(navy_map(1, 30).to_dict())
    island = m.islands()[0]
    for zone in m.sea_zones.values():
        if island in zone.coast:
            assert len(zone.coast) > 1
            zone.coast.remove(island)
    with pytest.raises(ValueError, match="not connected"):
        m.validate()


def test_validate_land_in_pieces_is_fine_with_zones():
    m = navy_map(2, 30)
    assert m.islands()
    m.validate()


# -- setup ---------------------------------------------------------------------

def test_a_map_with_islands_needs_navy():
    m = navy_map(1, 30)
    with pytest.raises(ValueError, match="this map has islands; it needs navy"):
        initial_state(m, FULL, replace(SUPPLY, seed=1))
    with pytest.raises(ValueError, match="needs navy"):
        initial_state(m, FULL, replace(NAVYTECH, navy=False))
    state = initial_state(m, FULL, replace(NAVYTECH, seed=1))
    assert state.ships


@pytest.mark.parametrize("seed", range(1, 9))
def test_nothing_starts_on_an_island(seed):
    m = navy_map(seed, 30)
    state = initial_state(m, FULL, replace(NAVYTECH, seed=seed))
    isles = set(m.islands())
    assert not any(u.region in isles for u in state.units.values())
    for nation in m.nations:
        assert not set(default_placements(m, nation.id, 14)) & isles
        assert starting_port(m, nation.id) not in isles
        assert m.regions[starting_port(m, nation.id)].owner == nation.id
