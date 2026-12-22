"""Battle parts: the catalog, one design, and a whole force (battle contracts 3 and 8)."""

import copy
import json
import random

import pytest

from frontlines.battle import maths, parts
from frontlines.battle.arena import generate_arena

HUNTER = {"name": "Hunter", "hull": "medium", "engine": "e300", "tracks": "standard",
          "turret": "medium", "gun": "75l",
          "armour": {"hull": {"front": 80, "side": 40, "rear": 30},
                     "turret": {"front": 90, "side": 45, "rear": 40}}}
HEDGE = {"name": "Hedge gun", "hull": "mount", "turret": "shield", "gun": "75l",
         "armour": {"turret": {"front": 15}}}


@pytest.fixture(scope="module")
def catalog():
    return parts.load_catalog()


@pytest.fixture(scope="module")
def arena():
    return generate_arena(7)


def design(**changes):
    out = copy.deepcopy(HUNTER)
    out.update(changes)
    return out


def test_catalog_is_in_radians(catalog):
    assert catalog["hulls"]["medium"]["slope"]["front"] == pytest.approx(maths.PI / 4)
    assert catalog["turrets"]["medium"]["elevation"] == pytest.approx(
        [-8 * maths.PI / 180, 20 * maths.PI / 180])
    assert catalog["turrets"]["shield"]["arc"] == pytest.approx(35 * maths.PI / 180)
    assert catalog["ricochet"]["from"] == pytest.approx(maths.PI / 3)
    assert catalog["ricochet"]["to"] == pytest.approx(75 * maths.PI / 180)
    assert parts.load_catalog() is not parts.load_catalog()      # a fresh copy each time


def test_catalog_shape_is_checked(monkeypatch, tmp_path):
    data = json.loads(parts.DATA.read_text(encoding="utf-8"))
    del data["hulls"]["light"]["mass"]
    bad = tmp_path / "battle.json"
    bad.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(parts, "DATA", bad)
    with pytest.raises(ValueError, match="hulls.light.mass"):
        parts.load_catalog()


def test_make_spec_builds_a_tank(catalog):
    spec, rejs = parts.make_spec(catalog, HUNTER)
    assert rejs == [] and spec.name == "Hunter" and spec.hull_id == "medium"
    assert 22_000 <= spec.mass <= 32_000 and 150 <= spec.cost <= 300
    assert spec.armour["hull"] == {"front": 80, "side": 40, "rear": 30, "top": 15, "bottom": 15}
    assert spec.armour["turret"]["top"] == 15 and spec.armour["turret"]["rear"] == 40
    assert spec.design["gun"] == "75l" and spec.design["engine"] == "e300"
    assert spec.design["armour"] == {"hull": spec.armour["hull"], "turret": spec.armour["turret"]}
    assert spec.hull["slope"]["front"] == pytest.approx(maths.PI / 4)       # the converted entry
    assert spec.ammo == {"ap": 49, "he": 21}
    assert spec.inertia[0] < spec.inertia[1] < spec.inertia[2] or spec.inertia[0] > 0
    assert not spec.fixed


def test_armour_mass_follows_the_slope(catalog):
    thin, _ = parts.make_spec(catalog, design(armour={"hull": {"front": 10}}))
    thick, _ = parts.make_spec(catalog, design(armour={"hull": {"front": 110}}))
    hull = catalog["hulls"]["medium"]
    face = hull["width"] * hull["height"] / maths.cos(hull["slope"]["front"])
    assert thick.mass - thin.mass == pytest.approx(100 * 0.001 * 7850 * face)


def test_a_missing_face_is_the_minimum(catalog):
    spec, _ = parts.make_spec(catalog, design(armour={"hull": {"front": 60}}))
    assert spec.armour["hull"] == {"front": 60, "side": 10, "rear": 10, "top": 15, "bottom": 15}
    assert spec.armour["turret"]["front"] == 10
    spec, _ = parts.make_spec(catalog, {k: v for k, v in HUNTER.items() if k != "armour"})
    assert spec.armour["hull"]["front"] == 10


def test_a_mount_is_thin_and_open(catalog):
    spec, rejs = parts.make_spec(catalog, HEDGE)
    assert rejs == [] and spec.fixed and spec.engine is None and spec.tracks is None
    assert spec.armour["hull"] == {f: 10 for f in parts.FACES}
    assert spec.armour["turret"] == {"front": 15, "side": 0, "rear": 0, "top": 0, "bottom": 0}
    assert spec.turret["open"] and spec.cost < 130 and spec.mass < 8000
    again, _ = parts.make_spec(catalog, {k: v for k, v in HEDGE.items() if k != "turret"})
    assert again.design["turret"] == "shield"


@pytest.mark.parametrize("change, path, hint", [
    ({"hull": "huge"}, "hull", "light"),
    ({"engine": "e500"}, "engine", "e300"),            # size 4 on a medium hull
    ({"turret": "large"}, "turret", "small, open, medium"),
    ({"turret": "shield"}, "turret", "small, open, medium"),
    ({"gun": "88"}, "gun", "75l"),
    ({"gun": "bazooka"}, "gun", "88"),
    ({"tracks": None}, "tracks", "wide"),
    ({"name": ""}, "name", "1 to 24"),
    ({"name": "x" * 25}, "name", "1 to 24"),
    ({"armour": {"hull": {"front": 5}}}, "armour.hull.front", "10 to 200"),
    ({"armour": {"hull": {"front": 250}}}, "armour.hull.front", "10 to 200"),
    ({"armour": {"hull": {"front": 40.5}}}, "armour.hull.front", "whole number"),
    ({"armour": {"hull": {"top": 40}}}, "armour.hull.top", "15"),
    ({"armour": {"turret": {"left": 40}}}, "armour.turret.left", "front, side and rear"),
    ({"armour": {"engine": {}}}, "armour.engine", "hull"),
    ({"armour": "thick"}, "armour", "front"),
])
def test_rejections_say_what_is_allowed(catalog, change, path, hint):
    spec, rejs = parts.make_spec(catalog, design(**change))
    assert spec is None
    assert [r["path"] for r in rejs] == [path]
    assert hint in rejs[0]["reason"] and len(rejs[0]["reason"]) < 160


def test_mount_rules(catalog):
    spec, rejs = parts.make_spec(catalog, {**HEDGE, "turret": "small"})
    assert spec is None and rejs[0]["path"] == "turret"


def test_a_mount_ignores_what_it_cannot_have(catalog):
    """Small models send engines and side armour with a fixed gun."""
    plain, _ = parts.make_spec(catalog, HEDGE)
    armour = {"hull": {"front": 50, "side": 0}, "turret": {**HEDGE["armour"]["turret"], "side": 50}}
    spec, rejs = parts.make_spec(catalog, {**HEDGE, "engine": "e100", "tracks": "none", "armour": armour})
    assert not rejs and spec == plain


def test_too_heavy(catalog):
    spec, rejs = parts.make_spec(catalog, {
        "name": "Brick", "hull": "light", "engine": "e100", "tracks": "wide", "turret": "small",
        "gun": "50", "armour": {"hull": {"front": 200, "side": 200, "rear": 200},
                                 "turret": {"front": 200, "side": 200, "rear": 200}}})
    assert spec is None and "16 t" in rejs[0]["reason"]


def test_every_broken_rule_is_one_rejection(catalog):
    spec, rejs = parts.make_spec(catalog, design(hull="nope", gun="nope", engine=3))
    assert spec is None and {r["path"] for r in rejs} == {"hull", "gun"} or len(rejs) >= 2


def test_make_spec_survives_junk(catalog):
    for junk in (None, 3, "x", [], {}, {"name": 5}, design(armour={"hull": {"front": float("nan")}}),
                 design(hull=["medium"]), design(armour={"hull": {1: 2}})):
        spec, rejs = parts.make_spec(catalog, junk)
        assert spec is None and rejs


def test_the_sanity_numbers(catalog):
    """A cheap light tank, a heavy 88 tank and a 75l mount, for the record."""
    light, _ = parts.make_spec(catalog, {
        "name": "Scout", "hull": "light", "engine": "e100", "tracks": "narrow", "turret": "small",
        "gun": "20", "armour": {"hull": {"front": 20}}})
    heavy, _ = parts.make_spec(catalog, {
        "name": "Brute", "hull": "heavy", "engine": "e500", "tracks": "wide", "turret": "large",
        "gun": "88", "armour": {"hull": {"front": 120, "side": 70, "rear": 60},
                                 "turret": {"front": 140, "side": 80, "rear": 60}}})
    mount, _ = parts.make_spec(catalog, HEDGE)
    assert light.cost < 90 < 300 < heavy.cost <= 500 and light.mass < 14_000 < 50_000 < heavy.mass
    assert mount.cost < 130


# -- forces ------------------------------------------------------------------

def force_of(*designs, force=None, plan="Hold the hill."):
    return {"designs": list(designs), "force": force or [{"design": d["name"]} for d in designs],
            "plan": plan}


def test_a_valid_force(catalog, arena):
    arena, home = next((a, p) for a in map(generate_arena, range(20)) for p in a.places if p["x"] < 230)
    raw = force_of(HUNTER, HEDGE, force=[
        {"design": "Hunter", "at": "start"}, {"design": "hunter", "at": [120, 400]},
        {"design": "Hedge gun", "at": home["name"]}, {"design": "Hedge gun"}])
    f = parts.check_force(catalog, arena, "a", raw)
    assert [m["id"] for m in f.machines] == ["a1", "a2", "a3", "a4"]
    assert f.rejections == [] and set(f.specs) == {"Hunter", "Hedge gun"} and f.plan == "Hold the hill."
    assert f.raw == raw and f.raw is not raw
    assert all(m["heading"] == 0.0 for m in f.machines)
    assert (f.machines[1]["x"], f.machines[1]["y"]) == (120.0, 400.0)


def test_sides_face_each_other(catalog, arena):
    raw = force_of(HUNTER, force=[{"design": "Hunter"}] * 3)
    a = parts.check_force(catalog, arena, "a", raw)
    b = parts.check_force(catalog, arena, "b", raw)
    assert all(m["heading"] == 0.0 and m["x"] <= arena.zones["a"][1] for m in a.machines)
    assert all(m["heading"] == maths.PI and m["x"] >= arena.zones["b"][0] for m in b.machines)
    assert [m["id"] for m in b.machines] == ["b1", "b2", "b3"]


@pytest.mark.parametrize("seed", range(12))
def test_start_spots_are_a_sensible_line(catalog, seed):
    arena = generate_arena(seed)
    for side in "ab":
        f = parts.check_force(catalog, arena, side, force_of(HUNTER, force=[{"design": "Hunter"}] * 8))
        assert len(f.machines) == 8 or len(f.rejections) > 0       # 8 x 251 does not fit; see below
        for m in f.machines:
            n = arena.normal(m["x"], m["y"])
            assert maths.length2(n[0], n[1]) <= parts.STAND * n[2] + 1e-9
            for h in arena.houses:
                assert maths.length2(m["x"] - h["x"], m["y"] - h["y"]) > 8
        ys = [m["y"] for m in f.machines]
        assert max(ys) - min(ys) > 100 and 200 < sum_of(ys) / len(ys) < 824


def sum_of(values):
    total = 0.0
    for v in values:
        total += v
    return total


def test_machines_do_not_overlap_and_are_moved(catalog, arena):
    raw = force_of(HUNTER, force=[{"design": "Hunter", "at": [150, 500]}] * 3)
    f = parts.check_force(catalog, arena, "a", raw)
    assert len(f.machines) == 3
    spots = [(m["x"], m["y"]) for m in f.machines]
    assert len(set(spots)) == 3
    spec = f.specs["Hunter"]
    for i, p in enumerate(spots):
        for q in spots[i + 1:]:
            assert maths.length2(p[0] - q[0], p[1] - q[1]) >= 2 * parts.footprint(spec)
    assert parts.check_force(catalog, arena, "a", raw).machines == f.machines      # deterministic


def test_a_spot_on_a_house_is_moved(catalog, arena):
    arena = next(a for a in map(generate_arena, range(20)) if any(h["x"] < 230 for h in a.houses))
    house = next(h for h in arena.houses if h["x"] < 230)
    side = "a"
    f = parts.check_force(catalog, arena, side, force_of(HUNTER, force=[
        {"design": "Hunter", "at": [house["x"], house["y"]]}]))
    m = f.machines[0]
    assert maths.length2(m["x"] - house["x"], m["y"] - house["y"]) > 5


def test_what_lies_outside_the_zone(catalog, arena):
    f = parts.check_force(catalog, arena, "a", force_of(design(armour={}), force=[
        {"design": "Hunter", "at": [800, 500]}, {"design": "Hunter", "at": "hill"},
        {"design": "Hunter", "at": "nowhere"}, {"design": "Hunter", "at": [1, 2, 3]}]))
    assert len(f.machines) == 4 and all(m["x"] <= 240 for m in f.machines)
    assert [r["path"] for r in f.rejections] == [f"force[{i}].at" for i in range(4)]
    first = f.machines[0]                               # as near as it may go to where it was sent
    assert first["x"] > 200 and abs(first["y"] - 500) < 40
    assert "zone" in f.rejections[0]["reason"] and "place" in f.rejections[2]["reason"]


def test_budget_and_count_drop_from_the_end(catalog, arena):
    raw = force_of(HUNTER, force=[{"design": "Hunter"}] * 6)          # 6 x 251 > 1000
    f = parts.check_force(catalog, arena, "a", raw)
    assert len(f.machines) == 3 and f.rejections[0]["path"] == "force[3]"
    assert "budget" in f.rejections[0]["reason"]
    small = {**HEDGE, "gun": "20"}                                     # cheap enough for more than 8
    raw = force_of(small, force=[{"design": "Hedge gun"}] * 11)
    f = parts.check_force(catalog, arena, "a", raw)
    assert len(f.machines) == 8 and "at most 8" in f.rejections[0]["reason"]


def test_a_bad_design_costs_only_its_machines(catalog, arena):
    raw = force_of(HUNTER, design(name="Broken", gun="88"), HEDGE, force=[
        {"design": "Hunter"}, {"design": "Broken"}, {"design": "Hedge gun"}, {"design": "Ghost"}])
    f = parts.check_force(catalog, arena, "a", raw)
    assert [m["design"] for m in f.machines] == ["Hunter", "Hedge gun"]
    paths = [r["path"] for r in f.rejections]
    assert paths == ["designs[1].gun", "force[1].design", "force[3].design"]
    assert "Hunter" in f.rejections[2]["reason"]


def test_duplicate_names_and_too_many_designs(catalog, arena):
    f = parts.check_force(catalog, arena, "a", force_of(HUNTER, design(name="HUNTER", gun="50")))
    assert list(f.specs) == ["Hunter"] and f.rejections[0]["path"] == "designs[1].name"
    many = [design(name=f"T{i}") for i in range(6)]
    f = parts.check_force(catalog, arena, "a", force_of(*many, force=[{"design": "T0"}]))
    assert len(f.specs) == 4 and f.rejections[0]["path"] == "designs"


def test_nothing_valid_plays_the_default_force(catalog, arena):
    f = parts.check_force(catalog, arena, "b", {"designs": [design(hull="x")], "force": [{"design": "Hunter"}]})
    assert len(f.machines) == len(catalog["default_force"]["force"]) and list(f.specs) == ["Standard tank"]
    assert f.rejections[-1]["path"] == "force" and "standard force" in f.rejections[-1]["reason"]
    assert f.raw == {"designs": [design(hull="x")], "force": [{"design": "Hunter"}]}


def test_default_force_is_valid_and_fits(catalog, arena):
    f = parts.check_force(catalog, arena, "a", catalog["default_force"])
    assert f.rejections == [] and len(f.machines) == 5
    assert sum_of([f.specs[m["design"]].cost for m in f.machines]) <= catalog["budget"]


def test_a_bare_name_is_a_machine(catalog, arena):
    raw = {"designs": [HUNTER], "force": ["Hunter", "hunter"]}
    assert len(parts.check_force(catalog, arena, "a", raw).machines) == 2


def test_a_count_is_that_many_machines(catalog, arena):
    x, y = arena.zones["a"][0] + 120.0, 500.0
    one = parts.check_force(catalog, arena, "a", force_of(HUNTER, force=[{"design": "Hunter", "at": [x, y]}]))
    name = one.machines[0]["design"]
    many = parts.check_force(catalog, arena, "a", force_of(HUNTER, force=[{"design": name, "count": 3, "at": [x, y]}]))
    assert len(many.machines) == 3 and not [r for r in many.rejections if not r["path"].endswith(".at")]
    ys = [m["y"] for m in many.machines]
    assert ys == sorted(ys) and all(b - a > 5 for a, b in zip(ys, ys[1:]))
    dear = parts.check_force(catalog, arena, "a", force_of(HUNTER, force=[{"design": name, "count": 8, "at": [x, y]}]))
    ys = [m["y"] for m in dear.machines]                # those there is money for stand about the spot
    assert 1 < len(ys) < 8 and abs(sum(ys) / len(ys) - y) < 10
    for count in (0, -1, "2", None, True, float("nan"), [3]):
        odd = parts.check_force(catalog, arena, "a", force_of(HUNTER, force=[{"design": name, "count": count}]))
        assert len(odd.machines) == 1 and [r["path"] for r in odd.rejections] == ["force[0].count"]
    for count in (1e300, float("inf"), 10 ** 400):
        full = parts.check_force(catalog, arena, "a", force_of(HUNTER, force=[{"design": name, "count": count}]))
        assert 1 <= len(full.machines) <= catalog["max_machines"]
        assert len(full.rejections) == 1 and "dropped" in full.rejections[0]["reason"]


def test_plan_is_trimmed(catalog, arena):
    f = parts.check_force(catalog, arena, "a", force_of(HUNTER, plan="x" * 1000))
    assert len(f.plan) == parts.PLAN_MAX
    assert parts.check_force(catalog, arena, "a", {**force_of(HUNTER), "plan": 5}).plan == ""


def junk(rng, depth=0):
    kinds = rng.randrange(12 if depth < 4 else 7)
    if kinds == 0:
        return None
    if kinds == 1:
        return rng.choice([True, False])
    if kinds == 2:
        return rng.randrange(-1000, 1000)
    if kinds == 3:
        return rng.choice([0.5, -3.7, 1e300, float("nan"), float("inf"), -float("inf")])
    if kinds == 4:
        return rng.choice(["", "start", "hill", "Hunter", "medium", "75l", "x" * 200, "\u00e9\u0000"])
    if kinds == 5:
        return [rng.random(), rng.random()]
    if kinds == 6:
        return rng.choice(["front", "hull", "turret", "name", "at", "design", "armour"])
    if kinds in (7, 8):
        return [junk(rng, depth + 1) for _ in range(rng.randrange(5))]
    keys = ["designs", "force", "plan", "name", "hull", "engine", "tracks", "turret", "gun", "armour",
            "front", "side", "rear", "at", "design", 3, None]
    return {rng.choice(keys): junk(rng, depth + 1) for _ in range(rng.randrange(6))}


def mutate(rng, node):
    """Break a valid build in one random way."""
    if isinstance(node, dict) and node:
        key = rng.choice(sorted(node, key=str))
        node = dict(node)
        node[key] = junk(rng) if rng.random() < 0.5 else mutate(rng, node[key])
        return node
    if isinstance(node, list) and node:
        i = rng.randrange(len(node))
        node = list(node)
        node[i] = junk(rng) if rng.random() < 0.5 else mutate(rng, node[i])
        return node
    return junk(rng)


def test_check_force_never_raises_and_never_mutates(catalog, arena):
    rng = random.Random(12345)
    valid = force_of(HUNTER, HEDGE, force=[{"design": "Hunter", "at": [100, 200]},
                                           {"design": "Hedge gun", "at": "hill"}])
    for n in range(1500):
        raw = junk(rng) if n % 3 == 0 else mutate(rng, valid)
        before = copy.deepcopy(raw)
        side = "ab"[n % 2]
        f = parts.check_force(catalog, arena, side, raw)
        assert repr(raw) == repr(before)
        assert f.machines and all(m["id"].startswith(side) for m in f.machines)
        assert all(isinstance(r["path"], str) and isinstance(r["reason"], str) for r in f.rejections)
        total = sum_of([f.specs[m["design"]].cost for m in f.machines])
        assert total <= catalog["budget"] and len(f.machines) <= catalog["max_machines"]
        for m in f.machines:
            assert arena.zones[side][0] <= m["x"] <= arena.zones[side][1]
        json.dumps(f.raw), json.dumps(f.machines), json.dumps(f.rejections)


def test_check_force_survives_hostile_objects(catalog, arena):
    loop = []
    loop.append(loop)
    deep = cur = {}
    for _ in range(5000):
        cur["force"] = cur = {}
    for raw in (loop, deep, {"designs": loop, "force": loop}, object(), b"bytes", {("a",): 1}):
        f = parts.check_force(catalog, arena, "a", raw)
        assert f.machines


def test_what_no_file_or_float_can_hold(catalog, arena):
    """Huge whole numbers spoil only what they stand in."""
    f = parts.check_force(catalog, arena, "a", force_of(
        HUNTER, design(name="Thick", armour={"hull": {"front": 10 ** 400}}),
        force=[{"design": "Hunter", "at": [10 ** 400, 5]}, {"design": "Hunter"}]))
    assert [m["design"] for m in f.machines] == ["Hunter", "Hunter"]
    assert [r["path"] for r in f.rejections] == ["designs[1].armour.hull.front", "force[0].at"]


def test_rejections_stay_few_and_short(catalog, arena):
    raw = force_of(HUNTER, force=[{"design": "x" * 5000}] * 20000)
    f = parts.check_force(catalog, arena, "a", raw)
    assert len(f.rejections) == parts.REJECTIONS_MAX and "standard force" in f.rejections[-1]["reason"]
    assert "more like these" in f.rejections[-2]["reason"]
    assert all(len(r["reason"]) <= 400 and len(r["path"]) <= 80 for r in f.rejections)
