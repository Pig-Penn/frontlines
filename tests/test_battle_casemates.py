"""Guns without a turret (battle contracts 3.2, 5, 6.2 and 7.4): what fits, how driver and
gunner aim together, and what a casemate does not do that a turret does."""

import copy
import json
import math
import random
import re
from pathlib import Path

import pytest

from frontlines.battle import briefing, crew, damage, parts, physics, runner, sim
from frontlines.battle.arena import generate_arena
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
    assert set(destroyer.seats) == set(assault.seats) == {"driver", "gunner", "commander", "loader"}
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
                                     ("turrets", "open", "guns", [["20"]]), ("turrets", "open", "mg", 0),
                                     ("turrets", "open_casemate", "guns", ["88"]), ("guns", "105s", "ap_share", 1.5),
                                     ("guns", "105s", "ap_share", "x")):
        data = copy.deepcopy(raw)
        data[section][pid][key] = value
        with pytest.raises(ValueError, match=f"{section}.{pid}.{key}"):
            parts.ready(data)
    for key in ("arc_from", "arc_to", "arc_keep"):
        data = copy.deepcopy(raw)
        del data["crew"][key]
        with pytest.raises(ValueError, match=f"crew.{key}"):
            parts.ready(data)
        for hid in ("tank_destroyer", "assault_gun"):       # a catalog without them needs none of it
            del data["hulls"][hid]
        parts.ready(data)


def test_a_model_is_told_what_they_cannot_do():
    text = briefing.build_rules(CATALOG, generate_arena(3))
    line = next(line for line in text.splitlines() if line.startswith("- assault_gun"))
    assert "- open_casemate (cost 6, 3 men): guns" in text
    assert "at most 10 degrees" in line and "no machine gun" in line and "closed_casemate" in line
    assert "fixed guns, tank destroyers and assault guns have none" in text
    assert "Only for the tank_destroyer. No roof" in text and "Only for the mount\n" in text


def test_the_build_text_shows_the_two_that_were_measured_and_how_they_did(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools" / "battle"))
    from casemates import ASSAULT as THICK, LURKER
    shown = {row[1]: row for row in briefing.EXAMPLES}
    for design, cost in ((LURKER, 136), (THICK, 245)):
        _, *others, body, top = shown[design["hull"]]
        assert others == [design[key] for key in ("hull", "engine", "tracks", "turret", "gun")]
        assert [body, top] == [tuple(design["armour"][box][face] for face in ("front", "side", "rear")) for box in ("hull", "turret")]
        assert make_spec(CATALOG, design)[0].cost == cost
        (line,) = [line for line in briefing._examples(CATALOG) if f": {design['hull']} + " in line]
        assert f"costs {cost}," in line
    destroyer, assault = briefing._mixing_casemates(CATALOG)
    assert destroyer == (                   # word for word: the numbers are those of docs/battle-spg-plan.md, sections 6 and 8
        "In test battles 2 tank destroyers like the one above, beside 2 medium tanks and infantry, lay in wait and moved to another place "
        "after firing. They put out at least as much of the enemy for their points as 3 fixed guns in their place, and that side won 4 in 10 "
        "with either. They are thin and open: more than half of them were lost, against 1 in 5 of the guns.")
    assert assault == (
        "In test battles 3 assault guns like the one above with 4 rifle squads won 8 in 10 against a smaller force of fixed guns and squads "
        "that stayed where it was and had no tanks. 3 medium tanks in their place won 7 in 10, and assault guns with thinner plates "
        "(80/30/20) no more than those. Against forces with tanks even the thick ones are weak: without squads on either side, 2 of them and "
        "2 medium tanks won 1 in 3; 4 medium tanks and no assault gun won 7 in 10.")
    rules = briefing.build_rules(CATALOG, generate_arena(3)).splitlines()
    assert destroyer in rules and assault in rules


def test_the_build_text_says_nothing_of_what_is_not_on_offer():
    bare = parts.without_squads(CATALOG)
    (line,) = briefing._mixing_casemates(bare)                 # the only battles without infantry
    assert line.startswith("Against forces with tanks assault guns like the one above are weak: in test battles 2 of them and 2 medium") and "squad" not in line and "infantry" not in line
    for hid, word in (("tank_destroyer", "tank destroyer"), ("assault_gun", "assault gun")):
        less = copy.deepcopy(CATALOG)
        del less["hulls"][hid]
        rules = briefing.build_rules(less, generate_arena(3))
        assert word not in rules and hid not in rules and len(briefing._mixing_casemates(less)) == 1


def told(world, side="a"):
    world.arena.places = [{"id": "hill", "kind": "hill", **world.arena.hill}]
    return briefing.orders_text(sim.view_of(world, side))


def test_a_model_is_told_in_every_round_how_they_aim():
    world = make_world([(design, 300, 420 + 40 * i, 0) for i, design in enumerate((DESTROYER, DESTROYER, TANK, ASSAULT))], [(TANK, 700, 500, math.pi)])
    text = told(world)
    line = next(line for line in text.splitlines() if line.startswith("No turret: "))
    assert "a1, a2 (gun points at most 12 degrees to each side, no machine gun), a4 (gun points at most 10 degrees" in line
    assert "a3" not in line and "by itself where it holds, and on its way only with \"attack\"" in line and "Cannot turn" not in line
    assert "it faces where \"face\" says" in line and "On its way a1 or a2 hardly ever stops for a squad" in line
    world.machines["a2"].parts["track_l"] = world.machines["a3"].parts["track_l"] = "out"
    assert "Cannot turn any more: a2." in told(world)
    for uid in ("a1", "a2"):
        world.machines[uid].status = DESTROYED
    assert "No turret: a4 (gun" in told(world) and "Cannot turn" not in told(world)


def test_a_side_without_them_is_told_nothing_of_it(monkeypatch):
    """Not a word differs from what it was told before there was such a line: not when the enemy has them, nor when its own are gone."""
    def field_of(ours, theirs):
        world = make_mixed(*([(d, x, 420 + 40 * i, way) for i, d in enumerate((*group, MEN))] for group, x, way in ((ours, 400, 0), (theirs, 600, math.pi))))
        run(world, 1)
        return world
    world, lost = field_of([TANK, GUN], [DESTROYER, ASSAULT, TANK]), field_of([TANK, DESTROYER], [ASSAULT])
    lost.machines["a2"].status = DESTROYED
    assert "tank destroyer, in sight" in told(world) and "assault gun, in sight" in told(lost)
    theirs, texts = told(world, "b"), [told(world), told(lost)]
    monkeypatch.setattr(briefing, "_turretless", lambda view, machines: [])
    assert [told(world), told(lost)] == texts and not any("No turret" in text for text in texts)
    assert told(world, "b") != theirs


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


def around(degrees, far, design=LIGHT):
    """An enemy so many degrees to the left of (500, 500)."""
    way = math.radians(degrees)
    return (design, 500 + far * math.cos(way), 500 + far * math.sin(way), 0.0)


@pytest.mark.parametrize("design", BOTH, ids=lambda d: d["name"])
@pytest.mark.parametrize("degrees", [30, 60, 90])
def test_between_two_enemies_it_keeps_to_one(design, degrees):
    """Its side is thin: whoever it turns away from looks more dangerous than the one it faces."""
    world, targets = make_world([(design, 500, 500, 0.0)], [around(degrees, 250), around(-degrees, 250)]), []
    order(world, "a1", "hold")
    events = run(world, 40, watch=lambda w: targets.append(w.machines["a1"].mind.get("aim", {}).get("at")))
    assert len(said(events, "shot", unit="a1")) >= 3
    assert len([1 for a, b in zip(targets, targets[1:]) if a != b]) <= 2


@pytest.mark.parametrize("harm", ["track", "driver"])
def test_one_that_cannot_turn_takes_who_is_within_its_arc(harm):
    """Of two enemies it lays on the one ahead, though the other is nearer."""
    world = make_world([(DESTROYER, 500, 500, 0.0)], [around(8, 300), around(40, 150)])
    m = world.machines["a1"]
    if harm == "track":
        m.parts["track_l"] = "out"
    else:
        m.crew["driver"] = "lost"
        m.swap = {}
    aims = set()
    order(world, "a1", "hold")
    events = run(world, 7, watch=lambda w: aims.add(m.mind.get("aim", {}).get("at")))
    assert "b2" not in aims and said(events, "shot", unit="a1") and abs(heading(m)) < 0.05
    alone = make_world([(DESTROYER, 500, 500, 0.0)], [around(40, 150)])
    alone.machines["a1"].parts["track_l"] = "out"
    order(alone, "a1", "hold")
    assert not said(run(alone, 15), "shot", unit="a1")


def test_on_a_move_it_passes_who_is_beside_its_way_but_an_attacker_stops_for_him():
    for action, stops in (("move", False), ("attack", True)):
        world, aims = make_world([(DESTROYER, 300, 500, 0.0)], [(LIGHT, 420, 750, 0.0)]), []
        order(world, "a1", action, to=[800.0, 500.0])
        events = run(world, 15, watch=lambda w: aims.append(w.machines["a1"].mind.get("aim", {}).get("clear")))
        assert bool(said(events, "shot", unit="a1")) == stops and bool(aims[40]) == stops
        assert (world.machines["a1"].pos[0] > 420) == (not stops)


def test_the_hull_rests_between_the_two_shares_of_the_arc():
    """Once it has turned, a target that drifts a little is followed by the gunner alone."""
    world = make_world([(ASSAULT, 500, 500, 0.0)], [around(60, 250, TANK)])
    order(world, "a1", "hold")
    run(world, 10)
    m, rule = world.machines["a1"], CATALOG["crew"]
    assert abs(m.want_turret) <= rule["arc_to"] * math.radians(10) + 0.02
    way, foe = heading(m), world.machines["b1"]
    turned = way + m.want_turret + math.radians(4)          # still less than arc_from of its 10 degrees
    foe.pos[0], foe.pos[1] = 500 + 250 * math.cos(turned), 500 + 250 * math.sin(turned)
    run(world, 5)
    assert abs(heading(m) - way) < 0.01 and abs(m.turret) > math.radians(2)


def test_it_does_not_show_its_side_to_a_danger_for_men_it_cannot_hit():
    small = {**DESTROYER, "gun": "37"}                      # its shells are too small against men
    world = make_mixed([(small, 300, 500, 0.0)], [(MEN, 300, 620, -math.pi / 2)])
    m = world.machines["a1"]
    m.hit_at, m.hit_from = 0.0, [1.0, 0.0, 0.0]             # somebody ahead has struck it
    order(world, "a1", "hold")
    world.squads["b1"].order = {"action": "hold", "fire": "hold", "speed": "full"}
    events = run(world, 10)
    assert "men" in m.mind and not m.mind["men"]["clear"]
    assert abs(heading(m)) < 0.1 and not [e for e in events if e["type"] == "shot" and e["unit"] == "a1"]


def test_it_does_not_stop_on_its_way_to_load_for_men():
    """The pause is too short for a destroyer to load HE and fire it; the assault gun has it in the gun."""
    for design, stops in ((DESTROYER, False), (ASSAULT, True)):
        world = make_mixed([(design, 300, 500, 0.0)], [(MEN, 420, 600, math.pi)])
        order(world, "a1", "attack", to=[800.0, 500.0])
        world.squads["b1"].order = {"action": "hold", "fire": "hold", "speed": "full"}
        m = world.machines["a1"]
        assert m.loaded == ("he" if stops else "ap")        # what a battle starts with
        sim.play_round(world, {})
        assert ("paused" in m.mind) == stops
        assert stops or (m.loaded == "ap" and m.pos[0] > 400)


def test_an_assault_gun_stops_before_it_fires_at_men():
    world = make_mixed([(ASSAULT, 250, 500, 0.0)], [(MEN, 600, 500, math.pi)])
    speeds, m = [], world.machines["a1"]
    order(world, "a1", "attack", to=[600.0, 500.0])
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


def test_an_assault_gun_uses_nearly_all_its_he_on_men_and_keeps_it_loaded():
    world = make_mixed([(ASSAULT, 300, 500, 0.0)], [(MEN, 400, 500, math.pi)])
    order(world, "a1", "hold")
    m = world.machines["a1"]
    m.ammo["he"] = 6                                        # of 28: a tank would keep these for guns
    events = run(world, 12)
    assert {e["ammo"] for e in said(events, "shot", unit="a1")} == {"he"} and m.ammo["he"] < 6
    world.squads["b1"].status = "abandoned"
    run(world, CATALOG["small_arms"]["he"]["swap_s"] + 12)
    assert m.loaded == "he"


def test_the_hull_brings_it_round_but_not_up_or_down():
    """14 degrees up and 6 down, whichever way the target lies."""
    world = make_world([(DESTROYER, 500, 500, 0.0)])
    m = world.machines["a1"]
    for order_, aside in (("hold", True), ("move", False)):
        order(world, "a1", order_, **({"to": [800.0, 500.0]} if order_ == "move" else {}))
        m.drive = float(order_ == "move")
        hand = crew._Crew(world, m, [], random.Random(1), [])
        for degrees in (5, 90):
            for up, there in ((0.0, True), (10.0, True), (30.0, False), (-30.0, False)):
                way = math.radians(degrees)
                spot = [500 + 100 * math.cos(way), 500 + 100 * math.sin(way), m.pos[2] + 100 * math.tan(math.radians(up))]
                assert hand.reaches(spot, [0.0, 0.0, 0.0], "ap") == (there and (aside or degrees == 5)), (order_, degrees, up)


@pytest.mark.parametrize("design, least", [(DESTROYER, 6), (ASSAULT, 8)], ids=lambda v: v["name"] if isinstance(v, dict) else "")
def test_the_loader_gives_it_the_full_rate_of_fire(design, least):
    world = make_world([(design, 500, 500, 0.0)], [(TANK, 700, 500, 0.0)])
    order(world, "a1", "hold")
    shots = [e["t"] for e in said(run(world, 40), "shot", unit="a1")]
    assert least - 0.1 < shots[1] - shots[0] < least + 1    # without a loader it would be twice as long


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


# -- the drawings ---------------------------------------------------------------------

def drawn(kind):
    """What SIZES in the viewer says of a vehicle that has a gun: x forward, y left, z from the ground."""
    text = (Path(__file__).parents[1] / "viewer" / "battle" / "vehicles.js").read_text(encoding="utf-8")
    text = text[text.index(f"\n  {kind}: {{"):]
    text = text[:text.index("\n  },")]

    def numbers(pattern, part=text):
        return [float(n) for n in re.search(pattern, part).group(1).split(",")]
    gun = text[text.index(" gun: {"):]
    return {**{key: numbers(rf"\b{key}: ([\d.]+)")[0] for key in ("length", "width", "height", "up")},
            "tracks": numbers(r"tracks: \{ length: ([\d.]+)")[0], "gauge": numbers(r"gauge: ([\d.]+)")[0],
            "at": numbers(r"at: \[([^\]]+)\]", gun), "gun": numbers(r"length: ([\d.]+)", gun)[0],
            "traverse": numbers(r"traverse: ([\d.]+)", gun)[0], "elevation": numbers(r"elevation: \[([^\]]+)\]", gun),
            "seats": {who: (float(x), float(y), float(z)) for who, x, y, z in
                      re.findall(r"who: '(\w+)', x: ([-\d.]+), y: ([-\d.]+), z: ([-\d.]+)", text)}}


@pytest.mark.parametrize("kind, design, over", [("light_destroyer", DESTROYER, 0), ("assault_gun", ASSAULT, 0.19)],
                         ids=("destroyer", "assault"))
def test_the_parts_lie_where_they_are_drawn(kind, design, over):
    """``over``: how far the drawing stands above its roof. A gun is on the middle line of its casemate, drawn
    or not: so its muzzle may be 0.1 m too high or low, and the assault gun's 0.16 m to the side."""
    spec, size = make_spec(CATALOG, design)[0], drawn(kind)
    hull, turret, (x, _, z) = spec.hull, spec.turret, spec.turret_at
    up = hull["clearance"] + hull["height"] / 2 - hull["hull_up"]          # the origin above the ground
    assert up == pytest.approx(size["up"]) and hull["width"] == size["gauge"]
    assert size["tracks"] <= hull["length"] <= size["length"]
    assert up + z + turret["height"] / 2 == pytest.approx(size["height"] - over, abs=0.01)
    assert hull["width"] < turret["width"] < size["width"]
    assert spec.gun["length"] == size["gun"]
    assert x + turret["length"] / 2 == pytest.approx(size["at"][0], abs=0.01)
    assert abs(size["at"][1]) <= 0.16 and up + z == pytest.approx(size["at"][2], abs=0.1)
    limits = [math.degrees(a) for a in (turret["arc"], *turret["elevation"])]
    assert limits == pytest.approx([size["traverse"], *size["elevation"]])
    assert set(size["seats"]) == set(spec.seats)
    for seat, (sx, sy, foot) in size["seats"].items():
        box, half, middle = (turret["inside"][seat], spec.turret_half, (x, 0, up + z)) if seat in turret["inside"] else \
            (hull["inside"][seat], spec.half, (0, 0, up + hull["hull_up"]))
        at = [middle[i] + box[i] * half[i] for i in range(3)]
        assert at[:2] == pytest.approx([sx, sy], abs=0.02), seat
        assert at[2] - box[5] * half[2] == pytest.approx(foot, abs=0.03), seat
