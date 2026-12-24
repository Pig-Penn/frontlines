"""Guns without a turret (battle contracts 3.2, 5, 6.2 and 7.4): what fits, how driver and
gunner aim together, and what a casemate does not do that a turret does."""

import copy
import json
import math
import random

import pytest

from frontlines.battle import briefing, damage, parts, physics, runner, sim
from frontlines.battle.maths import atan2, axes, wrap
from frontlines.battle.model import DESTROYED, FIGHTING
from frontlines.battle.parts import fitting_guns, fitting_turrets, load_catalog, make_spec
from frontlines.storage import read_json
from test_battle_crew import GUN, LIGHT, TANK, make_world, order, run, said
from test_battle_foot import MEN
from test_battle_foot import make_world as make_mixed

CATALOG = load_catalog()
THIN = {"front": 25, "side": 12, "rear": 10}
THICK = {"front": 80, "side": 30, "rear": 20}
DESTROYER = {"name": "Destroyer", "hull": "tank_destroyer", "engine": "e200", "tracks": "standard", "turret": "open_casemate",
             "gun": "75l", "armour": {"hull": THIN, "turret": THIN}}
ASSAULT = {"name": "Assault", "hull": "assault_gun", "engine": "e300", "tracks": "standard", "turret": "closed_casemate",
           "gun": "105s", "armour": {"hull": THICK, "turret": THICK}}
BOTH = (DESTROYER, ASSAULT)


def heading(m):
    f = axes(m.rot)[0]
    return atan2(f[1], f[0])


# -- parts ---------------------------------------------------------------------------

def test_a_hull_and_its_casemate_belong_together():
    hulls, turrets = CATALOG["hulls"], CATALOG["turrets"]
    assert fitting_turrets(CATALOG, hulls["tank_destroyer"]) == ["open_casemate"]
    assert fitting_turrets(CATALOG, hulls["assault_gun"]) == ["closed_casemate"]
    for hid, hull in hulls.items():
        if "turrets" not in hull:
            assert not {"open_casemate", "closed_casemate"} & set(fitting_turrets(CATALOG, hull)), hid
    assert fitting_turrets(CATALOG, hulls["mount"]) == ["shield"]
    assert fitting_guns(CATALOG, turrets["open_casemate"]) == ["20", "37", "50", "75s", "75l"]
    assert [t for t in turrets if "105s" in fitting_guns(CATALOG, turrets[t])] == ["closed_casemate"]
    assert fitting_guns(CATALOG, turrets["closed_casemate"]) == ["105s"]


def test_both_can_be_built():
    for design in BOTH:
        spec, bad = make_spec(CATALOG, design)
        assert not bad and spec.casemate and not spec.mg and not spec.fixed
        assert "ring" not in spec.parts and spec.hull_id in CATALOG["sight"]["size"]
    destroyer, assault = (make_spec(CATALOG, design)[0] for design in BOTH)
    assert "loader" not in destroyer.seats and "loader" in assault.seats
    assert destroyer.usual == "ap" and assault.usual == "he" and assault.ammo["he"] > assault.ammo["ap"]
    tank, gun = make_spec(CATALOG, TANK)[0], make_spec(CATALOG, GUN)[0]
    assert (tank.casemate, tank.mg, tank.usual) == (False, True, "ap") and (gun.casemate, gun.mg) == (False, False)


@pytest.mark.parametrize("base, change, path, hint", [
    (DESTROYER, {"turret": "medium"}, "turret", "takes only: open_casemate"),
    (DESTROYER, {"turret": "closed_casemate"}, "turret", "takes only: open_casemate"),
    (DESTROYER, {"turret": None}, "turret", "must be one of: open_casemate"),
    (DESTROYER, {"gun": "88"}, "gun", "too big"),
    (DESTROYER, {"gun": "105s"}, "gun", "allowed: 20, 37, 50, 75s, 75l"),
    (ASSAULT, {"gun": "75l"}, "gun", "takes only: 105s"),
    (TANK, {"turret": "open_casemate"}, "turret", "only for the tank_destroyer hull; allowed: small, open, medium"),
    (TANK, {"gun": "105s"}, "gun", "too big"),
    (GUN, {"turret": "closed_casemate"}, "turret", "takes only: shield"),
])
def test_rejections_name_what_fits(base, change, path, hint):
    spec, bad = make_spec(CATALOG, {**base, **change})
    assert spec is None and [r["path"] for r in bad] == [path] and hint in bad[0]["reason"]


def test_the_lists_of_the_catalog_are_checked():
    raw = json.loads(parts.DATA.read_text(encoding="utf-8"))
    for section, pid, key, value in (("hulls", "assault_gun", "turrets", ["none"]), ("hulls", "assault_gun", "turrets", []),
                                     ("hulls", "light", "turrets", "small"), ("turrets", "closed_casemate", "guns", ["106"]),
                                     ("turrets", "open", "guns", [["20"]]), ("turrets", "open", "mg", 0)):
        data = copy.deepcopy(raw)
        data[section][pid][key] = value
        with pytest.raises(ValueError, match=f"{section}.{pid}.{key}"):
            parts.ready(data)


def test_a_model_is_told_what_they_cannot_do():
    from frontlines.battle.arena import generate_arena
    text = briefing.build_rules(CATALOG, generate_arena(3))
    line = next(line for line in text.splitlines() if line.startswith("- assault_gun"))
    assert "at most 10 degrees" in line and "no machine gun" in line and "closed_casemate" in line
    assert "Only for the tank_destroyer. No roof" in text and "Only for the mount\n" in text


# -- aiming --------------------------------------------------------------------------

@pytest.mark.parametrize("design", BOTH, ids=lambda d: d["name"])
@pytest.mark.parametrize("degrees", [5, 60, -170])
def test_the_driver_brings_the_gun_round_and_the_gunner_does_the_rest(design, degrees):
    way = math.radians(degrees)
    world = make_world([(design, 500, 500, 0.0)], [(TANK, 500 + 250 * math.cos(way), 500 + 250 * math.sin(way), 0.0)])
    m, arc, seen = world.machines["a1"], math.radians(12 if design is DESTROYER else 10), []
    order(world, "a1", "hold")
    events = run(world, 25, watch=lambda w: seen.append(abs(m.turret)))
    assert said(events, "shot", unit="a1") and said(events, "struck", by="a1", unit="b1")
    assert max(seen) <= arc + 1e-9
    assert abs(wrap(heading(m) - way)) < arc
    assert math.hypot(m.pos[0] - 500, m.pos[1] - 500) < 5
    if degrees == 5:
        assert abs(heading(m)) < 0.02                       # in reach from the start: the hull rests


def test_the_hull_turns_towards_men_too():
    world = make_mixed([(ASSAULT, 300, 500, 0.0)], [(MEN, 300, 650, -math.pi / 2)])
    order(world, "a1", "hold")
    events = sim.play_round(world, {}).events
    assert abs(wrap(heading(world.machines["a1"]) - math.pi / 2)) < math.radians(12)
    assert [e for e in events if e["type"] == "shot" and e["ammo"] == "he"]
    assert not [e for e in events if e["type"] == "burst" and e["unit"] == "a1"]            # it has no machine gun


def test_one_that_cannot_turn_fires_only_within_its_arc():
    for degrees, fires in ((8, True), (40, False)):
        way = math.radians(degrees)
        world = make_world([(DESTROYER, 500, 500, 0.0)], [(LIGHT, 500 + 200 * math.cos(way), 500 + 200 * math.sin(way), 0.0)])
        world.machines["a1"].parts["track_l"] = "out"
        order(world, "a1", "hold")
        events = run(world, 15)
        assert bool(said(events, "shot", unit="a1")) == fires
        assert abs(heading(world.machines["a1"])) < 0.05


def test_it_does_not_aim_aside_on_the_way_but_an_attacker_stops_for_it():
    for action, fires in (("move", False), ("attack", True)):
        world = make_world([(DESTROYER, 300, 500, 0.0)], [(LIGHT, 420, 750, 0.0)])
        order(world, "a1", action, to=[800.0, 500.0])
        events = run(world, 15)
        assert bool(said(events, "shot", unit="a1")) == fires


def test_an_assault_gun_stops_before_it_fires_at_men():
    world = make_mixed([(ASSAULT, 250, 500, 0.0)], [(MEN, 600, 500, math.pi)])
    speeds, m = [], world.machines["a1"]
    order(world, "a1", "attack", to=[600.0, 500.0])
    from frontlines.battle import crew
    fire = crew._Crew.fire

    def watched(self, *args):
        speeds.append(self.speed)
        return fire(self, *args)
    crew._Crew.fire = watched
    try:
        for _ in range(2):
            sim.play_round(world, {})
    finally:
        crew._Crew.fire = fire
    assert speeds and max(speeds) < 2 and m.status == FIGHTING


def test_it_reloads_half_as_fast_without_a_loader():
    times = {}
    for design in BOTH:
        world = make_world([(design, 500, 500, 0.0)], [(TANK, 700, 500, 0.0)])
        order(world, "a1", "hold")
        shots = [e["t"] for e in said(run(world, 40), "shot", unit="a1")]
        times[design["name"]] = shots[1] - shots[0]
    assert 11.9 < times["Destroyer"] < 13 and 7.9 < times["Assault"] < 9


# -- damage --------------------------------------------------------------------------

@pytest.mark.parametrize("design, stays", [(DESTROYER, True), (ASSAULT, True), (TANK, False), (GUN, False)])
def test_a_casemate_does_not_fly_off(design, stays):
    world = make_world([(design, 500, 500, 0.0)])
    m, blow = world.machines["a1"], damage._Blow(world, random.Random(1), None)
    blow.explode(m)
    assert m.status == DESTROYED and m.turret_off == (not stays)
    event = blow.events[0]
    assert event["type"] == "explode" and (event["turret"] is None) == stays
    assert ("turret" in [name for name, *_ in physics.boxes(world, m)]) == stays       # it still stops shells
    json.dumps(blow.events)


# -- a whole battle -------------------------------------------------------------------

class Both:
    def build(self, catalog, arena, side):
        return {"plan": "", "designs": [DESTROYER, ASSAULT, {"name": "Men", "hull": "squad", "weapon": "rockets"}],
                "force": [{"design": "Destroyer", "count": 3}, {"design": "Assault", "count": 2}, {"design": "Men"}]}

    def command(self, view):
        return {"plan": "", "orders": [{"units": "all", "action": "attack", "to": "hill"}]}


def test_a_battle_goes_on_from_its_files(tmp_path):
    specs = {side: {"kind": "scripted", "strategy": "hunter"} for side in "ab"}
    both = {side: Both() for side in "ab"}
    run_dir = runner.create_battle(tmp_path, "x", 5, specs, both)
    forces = read_json(run_dir / "forces.json")
    assert not forces["a"]["rejections"] and not forces["b"]["rejections"]
    last = runner.play_battle(run_dir, both)["latest_turn"]
    rounds = {n: read_json(runner.round_path(run_dir, n)) for n in range(1, last + 1)}
    n = max(n for n in rounds if any(e["type"] == "shot" for e in rounds[n]["events"]))
    world, data = runner.load_world(run_dir, n - 1), rounds[n]
    again = sim.play_round(world, {side: data["orders"][side]["accepted"] for side in "ab"})
    assert json.loads(json.dumps(again.events)) == data["events"]
    assert json.loads(json.dumps(world.to_dict())) == data["state"]
