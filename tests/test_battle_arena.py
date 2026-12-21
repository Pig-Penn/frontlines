"""The generated battlefield (battle contracts section 4)."""

import json
import time

import pytest

from frontlines.battle import maths
from frontlines.battle.arena import generate_arena, generate_with_tries, steepest
from frontlines.battle.model import Arena

SEEDS = range(30)      # all of 0..199 passed when this was written


@pytest.fixture(scope="module")
def arenas():
    return {seed: generate_with_tries(seed) for seed in SEEDS}


def test_every_seed_succeeds_and_quickly(arenas):
    started = time.perf_counter()
    for seed in (0, 1, 2, 3, 4):
        generate_arena(seed)
    assert (time.perf_counter() - started) / 5 < 1.0
    assert max(tries for _, tries in arenas.values()) < 40


def test_same_seed_same_arena():
    a, b = generate_arena(11), generate_arena(11)
    assert json.dumps(a.to_dict()) == json.dumps(b.to_dict())
    assert json.dumps(a.to_dict()) != json.dumps(generate_arena(12).to_dict())


def test_arena_round_trips():
    a = generate_arena(5)
    assert Arena.from_dict(json.loads(json.dumps(a.to_dict()))) == a


def test_shape(arenas):
    for seed, (a, _) in arenas.items():
        assert (a.size, a.cell, a.n) == (1024.0, 8.0, 129) and a.seed == seed
        assert len(a.heights) == 129 and all(len(row) == 129 for row in a.heights)
        assert all(v == round(v, 2) and v >= 0 for row in a.heights for v in row)
        assert a.zones == {"a": [0.0, 340.0], "b": [684.0, 1024.0]}
        assert 4 <= len(a.woods) <= 7 and 3 <= len(a.houses) <= 7
        assert 8 <= len(a.places) <= 14 and a.name


def test_ground_and_hill(arenas):
    for seed, (a, _) in arenas.items():
        assert steepest(a.heights) <= 0.45
        for x in range(0, 1025, 37):
            for y in range(0, 1025, 41):
                n = a.normal(x, y)
                assert maths.length2(n[0], n[1]) / n[2] <= 0.45
        mean = 0.0
        for row in a.heights:
            for v in row:
                mean += v
        mean /= 129 * 129
        assert a.height(a.hill["x"], a.hill["y"]) - mean >= 6.0


def test_hill_has_ground_to_fight_from(arenas):
    """Some ridges and hollows, and the hill is a clear rise, not a mountain."""
    for seed, (a, _) in arenas.items():
        kinds = [p["kind"] for p in a.places]
        assert kinds.count("ridge") >= 1 and kinds.count("hill") == 1
        top = max(max(row) for row in a.heights)
        assert top < 45


def test_places_are_named_and_unique(arenas):
    for seed, (a, _) in arenas.items():
        ids = [p["id"].lower() for p in a.places]
        names = [p["name"].lower() for p in a.places]
        assert len(set(ids)) == len(ids) and len(set(names)) == len(names)
        assert a.place("hill")["name"] == a.hill["name"]
        for wood in a.woods:
            assert a.place(wood["id"])["name"] == wood["name"] and a.place(wood["name"].upper())
        for house in a.houses:
            assert a.place(house["name"])["x"] == house["x"]
        for p in a.places:
            assert 0 < p["x"] < 1024 and 0 < p["y"] < 1024


def test_things_do_not_collide(arenas):
    for seed, (a, _) in arenas.items():
        hill = a.hill
        for wood in a.woods:
            assert maths.length2(wood["x"] - hill["x"], wood["y"] - hill["y"]) > wood["r"] + hill["r"]
        for house in a.houses:
            assert maths.length2(house["x"] - hill["x"], house["y"] - hill["y"]) > hill["r"]
            assert not a.in_wood(house["x"], house["y"])
        for i, w in enumerate(a.woods):
            for o in a.woods[i + 1:]:
                assert maths.length2(w["x"] - o["x"], w["y"] - o["y"]) > w["r"] + o["r"]


def test_trees(arenas):
    for seed in (0, 1, 2, 3):
        a = arenas[seed][0]
        assert len(a.trees) > 300
        inside = 0
        for x, y, h in a.trees:
            assert 0 <= x <= 1024 and 0 <= y <= 1024 and 4 < h < 14
            inside += a.in_wood(x, y)
        assert inside > len(a.trees) * 0.8


def test_the_routes_are_fair(arenas):
    from frontlines.battle.arena import _route_costs
    for seed in SEEDS:
        a = arenas[seed][0]
        left, right = _route_costs(a)
        assert abs(left - right) <= 0.15 * min(left, right)
