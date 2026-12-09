"""Sea zones in the map format and the generator (contracts 15.1)."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from frontlines.mapgen import generate_map, island_count
from frontlines.model import GameMap, SeaZone

# sha256 of json.dumps(to_dict(), sort_keys=True) of geography maps, taken
# before sea zones existed (economy off / on).
GEO_HASHES = {
    (1, 30, False): "369b12dd2f58f8a9c4d874b6ffe12a6bbb231b4c58960a035c306aab0d6d579a",
    (1, 30, True): "75967ba0f1e42ef9ae595e95ea3f61b81d005fa94d0ee7940bca4a1f210bbaea",
    (5, 12, True): "0480088faf61d6444b3013634f9491192963b59f1490067fa65b31fdeb90965a",
    (9, 60, False): "62a3f35195cd569896b90fac96d01732ffed45794e8e81ddc94537e6097622ec",
}

_cache: dict = {}


def navy_map(seed: int, n: int = 30) -> GameMap:
    if (seed, n) not in _cache:
        _cache[(seed, n)] = generate_map(seed, n, geography=True, navy=True)
    return _cache[(seed, n)]


def land_of(m: GameMap) -> dict:
    """The map's mainland: no zones and, since stage B, no islands."""
    data = m.to_dict()
    data.pop("sea_zones", None)
    isles = set(m.islands())
    data["regions"] = [r for r in data["regions"] if r["id"] not in isles]
    return data


def small_map() -> GameMap:
    """A hand-made map of three zones in a row, s01 - s02 - s03."""
    m = generate_map(1, 12, geography=True)
    ids = sorted(m.regions)
    m.sea_zones = {
        "s01": SeaZone("s01", "Gulf of A", ["s02"], [ids[0]]),
        "s02": SeaZone("s02", "B Sound", ["s01", "s03"], [ids[1], ids[2]]),
        "s03": SeaZone("s03", "Sea of C", ["s02"], [ids[3]]),
    }
    return m


# -- byte identity ----------------------------------------------------------

@pytest.mark.parametrize("seed,n,economy", sorted(GEO_HASHES))
def test_geography_map_without_navy_is_unchanged(seed, n, economy):
    m = generate_map(seed, n, geography=True, economy=economy)
    text = json.dumps(m.to_dict(), sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == GEO_HASHES[(seed, n, economy)]
    assert "sea_zones" not in m.to_dict()


def test_navy_without_geography_gives_no_zones():
    assert generate_map(4, 12, navy=True).to_dict() == generate_map(4, 12).to_dict()


# -- generator invariants ----------------------------------------------------

CASES = [(s, 30) for s in range(1, 9)] + [
    (2, 8), (3, 12), (4, 20), (1, 60), (2, 120)]


@pytest.mark.parametrize("seed,n", CASES)
def test_generated_zones_are_sound(seed, n):
    m = navy_map(seed, n)
    m.validate()
    assert land_of(m) == generate_map(
        seed, n - island_count(n), geography=True).to_dict()
    assert m.sea_zones
    assert len(m.sea_zones) <= max(3, min(12, round(n * 7 / 30)))
    names = [z.name for z in m.sea_zones.values()]
    assert len(set(names)) == len(names)
    assert all(z.polygons and z.center for z in m.sea_zones.values())
    for nation in m.nations:
        assert any(m.zones_of(r.id) for r in m.regions.values()
                   if r.owner == nation.id)
    # every zone reaches every other
    first = min(m.sea_zones)
    assert all(m.zone_path(first, z) is not None for z in m.sea_zones)


def test_zone_count_at_30_regions():
    assert len(navy_map(3).sea_zones) == 7


def test_generation_is_deterministic():
    again = generate_map(3, 30, geography=True, navy=True)
    assert again.to_dict() == navy_map(3).to_dict()
    # with the economy too, zones are the same
    both = generate_map(3, 30, geography=True, economy=True, navy=True)
    assert both.to_dict()["sea_zones"] == navy_map(3).to_dict()["sea_zones"]


# -- round trip --------------------------------------------------------------

def test_round_trip():
    m = navy_map(5)
    data = json.loads(json.dumps(m.to_dict()))
    back = GameMap.from_dict(data)
    back.validate()
    assert back.to_dict() == m.to_dict()
    ids = [z["id"] for z in data["sea_zones"]]
    assert ids == sorted(ids)


def test_zones_without_center_or_polygons_round_trip():
    m = small_map()
    data = m.to_dict()
    assert "center" not in data["sea_zones"][0]
    assert "polygons" not in data["sea_zones"][0]
    assert GameMap.from_dict(data).to_dict() == data


def test_map_without_zones_has_no_key():
    assert "sea_zones" not in generate_map(1, 12, geography=True).to_dict()


# -- zones_of and zone_path ---------------------------------------------------

def test_zones_of():
    m = small_map()
    ids = sorted(m.regions)
    assert m.zones_of(ids[0]) == ["s01"]
    assert m.zones_of(ids[2]) == ["s02"]
    assert m.zones_of(ids[-1]) == []
    m.sea_zones["s03"].coast.append(ids[0])
    assert m.zones_of(ids[0]) == ["s01", "s03"]


def test_zone_path():
    m = small_map()
    assert m.zone_path("s01", "s01") == []
    assert m.zone_path("s01", "s03") == ["s02", "s03"]
    assert m.zone_path("s03", "s01") == ["s02", "s01"]
    assert m.zone_path("s01", "nope") is None
    assert m.zone_path("nope", "s01") is None


def test_zone_path_ties_go_to_the_smallest_ids():
    m = small_map()
    ids = sorted(m.regions)
    for zid, name in (("s04", "D"), ("s05", "E")):
        m.sea_zones[zid] = SeaZone(zid, name, [], [ids[4]])
    # a ring s01 - s02 - s03 and s01 - s05 - s04 - s03 is longer; add
    # s01 - s04 - s03 so s02 and s04 tie for the middle step.
    def link(a, b):
        m.sea_zones[a].neighbors = sorted(m.sea_zones[a].neighbors + [b])
        m.sea_zones[b].neighbors = sorted(m.sea_zones[b].neighbors + [a])
    link("s01", "s04"); link("s04", "s03"); link("s01", "s05")
    m.validate()
    assert m.zone_path("s01", "s03") == ["s02", "s03"]
    assert m.zone_path("s03", "s01") == ["s02", "s01"]
    assert m.zone_path("s05", "s03") == ["s01", "s02", "s03"]


def test_zone_path_unreachable():
    m = small_map()
    m.sea_zones["s03"].neighbors = []
    m.sea_zones["s02"].neighbors = ["s01"]
    assert m.zone_path("s01", "s03") is None


# -- validation ----------------------------------------------------------------

def broken(change) -> str:
    m = small_map()
    change(m)
    with pytest.raises(ValueError) as info:
        m.validate()
    return str(info.value)


def test_small_map_is_valid():
    small_map().validate()


def test_validation_errors():
    assert "bad id" in broken(lambda m: m.sea_zones.update(
        {"x1": SeaZone("x1", "X", ["s01"], ["r01"])}))
    assert "stored with the id" in broken(
        lambda m: setattr(m.sea_zones["s01"], "id", "s09"))
    assert "itself" in broken(
        lambda m: m.sea_zones["s01"].neighbors.append("s01"))
    assert "unknown neighbor" in broken(
        lambda m: m.sea_zones["s01"].neighbors.append("s09"))
    assert "not symmetric" in broken(
        lambda m: m.sea_zones["s03"].neighbors.clear())
    assert "no coast" in broken(lambda m: m.sea_zones["s01"].coast.clear())
    assert "unknown coast region" in broken(
        lambda m: m.sea_zones["s01"].coast.append("zzz"))
    assert "at least 3 points" in broken(
        lambda m: setattr(m.sea_zones["s01"], "polygons", [[(0.0, 0.0), (1.0, 1.0)]]))
    assert "not connected" in broken(self_split)
    assert "twice" in broken(
        lambda m: m.sea_zones["s02"].neighbors.append("s01"))


def self_split(m: GameMap) -> None:
    m.sea_zones["s03"].neighbors = []
    m.sea_zones["s02"].neighbors = ["s01"]


def test_from_dict_rejects_duplicate_ids():
    data = small_map().to_dict()
    data["sea_zones"].append(copy.deepcopy(data["sea_zones"][0]))
    with pytest.raises(ValueError, match="two sea zones"):
        GameMap.from_dict(data)
