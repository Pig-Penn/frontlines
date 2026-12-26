"""What AI commanders are told of boats, and what they may answer (battle contracts 11.2, 11.3 and section 15).
No model is called."""

import json

import pytest

from frontlines.battle import ai, briefing, orders, parts, runner, sim, water
from frontlines.battle.coast import generate_coast
from frontlines.battle.model import DESTROYED, FIGHTING
from frontlines.storage import read_json
from test_battle_ai import SPEC, FakeLeader, advance, commander, install

FULL = parts.load_catalog(False, True)
CATALOG, LAND, ARENA = parts.without_landings(FULL), parts.without_sea(FULL), generate_coast(5)
GUNBOAT = {**briefing.GUNBOAT, "name": "Gunboat"}
TORPEDO = {"name": "Eel", "hull": "torpedo_boat"}
TANK = {"name": "Tank", "hull": "medium", "engine": "e200", "tracks": "standard", "turret": "medium", "gun": "50",
        "armour": {"hull": {"front": 50, "side": 25, "rear": 15}, "turret": {"front": 50, "side": 25, "rear": 15}}}
RIFLES = {"name": "Rifles", "hull": "squad", "weapon": "rifles"}


def asked(*force, designs=(TANK, GUNBOAT, TORPEDO, RIFLES)):
    return {"plan": "", "designs": list(designs), "force": [{"design": d["name"], "count": n, "at": "start"} for d, n in force]}


def checked(raw, catalog=CATALOG):
    return parts.check_force(catalog, ARENA, "a", raw)


def world_of(a, b, *known):
    """A battle by the sea; ``known`` are the enemies that side ``a`` sees."""
    world = sim.new_world(FULL, ARENA, {"a": checked(a), "b": parts.check_force(FULL, ARENA, "b", b)}, 5)
    for uid in known:
        world.known["a"][uid] = {"seen": True, "t": 0.0, "pos": list(world.machines[uid].pos), "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    return world


def told(world, side="a"):
    return briefing.orders_text(sim.view_of(world, side))


def line_of(text, uid):
    return next(line for line in text.split("\n") if line.startswith(f"- {uid}"))


# -- the build ---------------------------------------------------------------------------

def test_a_model_is_offered_boats_but_no_landing_craft():
    assert {hid for hid, hull in CATALOG["hulls"].items() if "boat" in hull} == {"armoured_gunboat", "torpedo_boat"}
    assert parts.without_landings(parts.load_catalog()).keys() == parts.load_catalog().keys()
    text = briefing.build_rules(CATALOG, ARENA) + briefing.build_text(CATALOG, ARENA, "a") + json.dumps(orders.build_schema(CATALOG, ARENA, fitted=True))
    assert "landing_craft" not in text and "aboard" not in text
    assert "- armoured_gunboat (cost 60" in text and f"- torpedo_boat (cost {parts.make_boat(CATALOG, TORPEDO)[0].cost} as it is" in text
    assert "Think about a boat (armoured_gunboat with two guns or torpedo_boat)" in text and "Give it a second gun astern too" in text


@pytest.mark.parametrize("planes", [False, True])
def test_what_is_said_of_the_land_does_not_change_with_boats(planes):
    whole = parts.without_landings(parts.load_catalog(planes, True))
    land = parts.without_sea(whole)
    for tell in (briefing.build_rules, briefing.orders_rules, lambda c, a: briefing.build_text(c, a, "a")):
        without, lines, lost, at = tell(land, ARENA).split("\n"), tell(whole, ARENA).split("\n"), [], 0
        for line in without:                                # each still there, in the same order; one or two go on with a word on boats
            found = next((n for n in range(at, len(lines)) if lines[n].startswith(line) and (line or not lines[n])), None)
            lost, at = (lost + [line[:16]], at) if found is None else (lost, found + 1)
        assert lost in ([], ["You have 1000 po"]) and "gunboat" not in "\n".join(without)              # (that line names boats in its middle)
        left, more, part = list(without), [], ""
        for line in lines:                                  # and what is new stands under a heading of boats, or speaks of them
            part = line if line and (line.isupper() or line.startswith("BOATS")) else part
            old = next((n for n, known in enumerate(left) if line == known), None)
            if old is not None:
                left.pop(old)
            elif line:
                more.append((part, line))
        assert more and all(part.startswith("BOATS") or "boat" in line for part, line in more)
        assert all("boat" in line.split(known)[1] for _, line in more for known in left if known and line.startswith(known))


@pytest.mark.parametrize("fitted", [True, False])
@pytest.mark.parametrize("planes", [True, False])
def test_every_form_of_a_boat_can_be_built(fitted, planes):
    catalog = parts.without_landings(parts.load_catalog(planes, True))
    found = orders.build_schema(catalog, ARENA, fitted=fitted)["properties"]["designs"]["items"]["anyOf"]
    boats = [f for f in found if any("boat" in catalog["hulls"].get(hid, {}) for hid in f["properties"]["hull"]["enum"])]
    assert {hid for f in boats for hid in f["properties"]["hull"]["enum"]} == {"armoured_gunboat", "torpedo_boat"}
    assert all("engine" not in f["properties"] for f in boats)              # and in no form of a machine
    for form in boats:
        fields = form["properties"]
        design = {"name": "x", "hull": fields["hull"]["enum"][0]}
        if "turret" not in fields:
            assert parts.make_boat(catalog, design)[0] is not None and set(form["required"]) == {"name", "hull"}
            continue
        most = {box: {face: rule["maximum"] for face, rule in fields["armour"]["properties"][box]["properties"].items()} for box in ("hull", "turret")}
        assert most["hull"]["front"] == catalog["hulls"]["armoured_gunboat"]["max_plate"] < most["turret"]["front"] and "aft" not in form["required"]
        assert list(fields).index("aft") == list(fields).index("gun") + 1       # asked for where the first gun is chosen: last of all, models left it out
        thin = {box: {face: 20 for face in most[box]} for box in most}
        astern = fields["aft"].get("anyOf", [fields["aft"]])
        good = {tid: parts.fitting_guns(catalog, catalog["turrets"][tid]) for tid in catalog["turrets"]}
        for place, pairs in (("", [fields]), ("aft", [pair["properties"] for pair in astern])):
            for pair in pairs:
                tids, guns = pair["turret"]["enum"], pair["gun"]["enum"]
                assert set(guns) == {gun for tid in tids for gun in good[tid]} and (len(tids) == 1 or not fitted)
                for tid, gun in ((tid, gun) for tid in tids for gun in good[tid]):
                    one = {"turret": tid, "gun": gun}
                    boat = {**design, "armour": thin, **(one if not place else {"turret": "medium", "gun": "75s", "aft": one})}
                    assert parts.make_boat(catalog, boat)[0] is not None
        assert ("flak_mount" in json.dumps(astern)) == planes and "flak_mount" not in fields["turret"]["enum"]


def test_the_examples_with_boats_cost_what_they_say():
    faces, (_, hull, engine, tracks, turret, gun, body, top) = ("front", "side", "rear"), briefing.EXAMPLES[1]
    tank = {"name": "Tank", "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
            "armour": {"hull": dict(zip(faces, body)), "turret": dict(zip(faces, top))}}
    rockets = {"name": "Rockets", "hull": "squad", "weapon": "rockets"}
    lines = briefing._with_boats(CATALOG)
    assert len(lines) == 2 and briefing._with_boats(LAND) == []
    for line, force in zip(lines, (((tank, 2), (RIFLES, 2), (rockets, 2), (GUNBOAT, 1)), ((tank, 3), (RIFLES, 2), (TORPEDO, 1)))):
        built = checked(asked(*force, designs=[d for d, _ in force]))
        assert not built.rejections and f": {briefing.spent(built)} points in all" in line


def test_what_is_told_of_an_attempt_with_boats():
    good = checked(asked((GUNBOAT, 1), (TANK, 3)))
    text = briefing.build_text(CATALOG, ARENA, "a", good, "x")
    assert "design Gunboat is good: costs 243, weighs 74.3 t, about 31 km/h" in text and "more Tank" in text and "more Gunboat" not in text
    alone = briefing.build_text(CATALOG, ARENA, "a", checked(asked((TORPEDO, 2))), "x")
    assert "boats alone cannot win: bring tanks or squads too" in alone and "It is legal" not in alone
    dear = checked(asked((TANK, 8), (GUNBOAT, 1)))
    assert ai.again(CATALOG, dear) and "none of these would take the field: Gunboat" in "\n".join(briefing.force_cut(CATALOG, dear)[1])


def test_the_force_that_is_named_is_not_left_with_boats_and_squads_alone():
    poor = {**CATALOG, "budget": 320}
    tried = parts.check_force(poor, ARENA, "a", asked((TANK, 1), (RIFLES, 1), (TORPEDO, 1)))
    assert not any("boat" in tried.specs[m["design"]].hull for m in tried.machines)
    assert briefing.force_cut(poor, tried)[0] == 0


# -- the orders ----------------------------------------------------------------------------

def test_boats_stand_in_a_section_of_their_own_and_take_the_orders_of_machines():
    world = world_of(asked((TANK, 1), (GUNBOAT, 1), (TORPEDO, 1)), asked((TANK, 1), (TORPEDO, 1)), "b1", "b2")
    text = told(world)
    machines, boats = text.split("YOUR MACHINES")[1].split("\n\n")[0], text.split("YOUR BOATS")[1].split("\n\n")[0]
    assert "a1" in machines and "a2" not in machines and "a2" in boats and "a3" in boats
    assert "armoured gunboat, a gun that goes through 56 mm, astern a gun that goes through 56 mm; at (" in boats and "2 torpedoes left; in good order; nearest known enemy boat b2" in boats
    assert "Enemy boats known: b2 (torpedo boat)." in boats and text.endswith("Give your orders for: a1, a2, a3.")
    assert "lying still" in line_of(text, "b2") and "standing" in line_of(text, "b1")
    who, leader = commander({"plan": "", "orders": []}, kind="ollama")
    who.command(sim.view_of(world, "a"))
    for form in leader.asked[0].schema["properties"]["orders"]["items"]["anyOf"]:
        for action in form["properties"]["action"]["enum"]:
            order = {"units": ["a2", "a3"], "action": action, **({"target": "b2"} if "target" in form["required"] else {}), **({"to": [500, 500]} if "to" in form["required"] else {})}
            assert {"a2", "a3"} <= set(form["properties"]["units"]["items"]["enum"]) and not orders.check_orders(world, "a", {"orders": [order], "plan": ""})[1]


def test_harm_to_a_boat_is_told():
    world = world_of(asked((TANK, 1), (GUNBOAT, 1), (TORPEDO, 1)), asked((TANK, 1)))
    m, boat = world.machines["a2"], world.boats["a2"]
    boat.aft.parts["breech"], m.parts["rudder"], boat.holes, boat.water = "out", "damaged", [[0, 0, 0, 0.1]] * 2, 13.0
    line = line_of(told(world), "a2")
    assert "its gun astern cannot fire; gun breech astern broken; rudder damaged; 2 open holes; water in it, 50% of what sinks it" in line
    m.parts["barrel"], m.parts["engine"], m.mind["floods"] = "out", "out", [100.0, 60.0]
    line = line_of(told(world), "a2")
    assert "CANNOT MOVE; CANNOT SHOOT" in line and "goes home" not in line
    m.parts["engine"] = "ok"
    assert "goes home to pump it out" in line_of(told(world), "a2")
    m.mind["nav"] = {"stuck": True}
    assert "STUCK on its way home" in line_of(told(world), "a2")
    world.boats["a3"].torpedoes, world.machines["a3"].parts["breech"] = 1, "out"
    line = line_of(told(world), "a3")
    assert "1 torpedo left" in line and "its gun cannot fire" in line and "CANNOT SHOOT" not in line
    m.status = DESTROYED
    text = told(world)
    assert "Out of the fight: a2." in text.split("YOUR BOATS")[1] and "a2" not in text.split("YOUR MACHINES")[1].split("YOUR BOATS")[0]


NORTH = next(arena for arena in map(generate_coast, range(1, 40)) if arena.sea["side"] == "north")


@pytest.mark.parametrize("arena", [ARENA, NORTH])
def test_enemies_near_the_shore_are_named(arena, monkeypatch):
    monkeypatch.setattr("test_battle_sea_ai.ARENA", arena)
    world = world_of(asked((TANK, 1), (GUNBOAT, 1)), asked((TANK, 2)), "b1", "b2")
    south = arena.sea["side"] == "south"
    assert south == (arena is not NORTH)
    for uid, far in (("b1", 300.0), ("b2", 500.0)):
        world.known["a"][uid]["pos"][1] = far if south else arena.size - far
    text = told(world)
    assert "Near enough to the shore for a boat to fire at: b1 (medium tank)." in text
    world.known["a"]["b1"].update(seen=False, t=-40.0)
    assert "Near enough to the shore" not in told(world)


def test_the_news_of_torpedoes():
    sea = {"type": "sea", "t": 31.0}
    events = [{**sea, "unit": "a3", "what": "torpedo", "shell": 1, "pos": [], "vel": [], "left": 1}, {**sea, "unit": "a3", "what": "hole", "by": "b2"},
              {**sea, "unit": "b2", "what": "struck", "shell": 1, "by": "a3", "pos": []}, {**sea, "unit": "a2", "what": "struck", "shell": 2, "by": "b9", "pos": []},
              {**sea, "unit": "b2", "what": "torpedo", "shell": 2, "pos": [], "vel": [], "left": 1}, {**sea, "unit": "b2", "what": "sinks", "pos": []}]
    kept = sim.known_events(events, "a", {"b2": {"status": FIGHTING}})
    assert [(e["unit"], e["what"]) for e in kept] == [("a3", "torpedo"), ("b2", "struck"), ("a2", "struck")]
    news = "\n".join(briefing._news(kept, "a"))
    assert "a torpedo of a3 struck b2" in news and "a torpedo of an unseen boat struck a2" in news and "a3 fired a torpedo" in news
    assert [e["unit"] for e in sim.known_events(events, "a", {})] == ["a3", "a2"]


def test_news_of_a_boat_full_of_water_speak_of_no_fire():
    events = [{"type": "falls_back", "t": 1.0, "unit": uid} for uid in ("a2", "a1")] + [{"type": "arrived", "t": 9.0, "unit": "a2"}]
    news = "\n".join(briefing._news(events, "a", boats={"a2"}))
    assert "a2 was full of water and went home" in news and "a1 was under fire" in news and "a2 got where it was going" in news
    world, last = world_of(asked((TANK, 1), (GUNBOAT, 1)), asked((TANK, 1))), None
    world.boats["a2"].water = 14.0
    result = sim.play_round(world, {"a": {}, "b": {}})
    last = {"round": 1, "events": result.events, "orders": {s: {"accepted": {}, "rejections": [], "plan": ""} for s in "ab"}}
    assert "a2 was full of water and went home by itself" in briefing.orders_text(sim.view_of(world, "a", last))


@pytest.mark.parametrize("side", ["a", "b"])
def test_a_torpedo_boat_is_told_its_place_behind_the_islet(side):
    world = world_of(asked((TANK, 1), (TORPEDO, 1)), asked((TANK, 1), (TORPEDO, 1)))
    text, islet = told(world, side), next(p for p in ARENA.places if p["kind"] == "islet")
    x = islet["x"] - (100 if side == "a" else -100)
    assert f"behind the islet: [{x:.0f}, {islet['y']:.0f}]" in text
    world.boats[f"{side}2"].torpedoes = 0
    assert "behind the islet" not in told(world, side)


def test_what_a_boat_could_do_now_is_named_as_an_order_it_can_get():
    world = world_of(asked((TANK, 1), (GUNBOAT, 1), (TORPEDO, 1)), asked((TANK, 1), (TORPEDO, 1)), "b1", "b2")
    known, hill = world.known["a"], ARENA.hill["name"]
    lie = water.lee(ARENA, "a")
    said = lambda: next((line for line in told(world).split("\n") if line.startswith("They could do more")), "")
    assert f'a2 "attack" with "target" b2, the boat; a3 "move" to [{lie[0]:.0f}, {lie[1]:.0f}]' in said()
    del known["b2"]
    known["b1"]["pos"][1] = 300.0 if ARENA.sea["side"] == "south" else ARENA.size - 300.0
    assert 'a2 "attack" with "target" b1, near the shore' in said()
    del known["b1"]
    assert f'a2 "attack" with "to" {hill}' in said()
    sent, wrong = orders.check_orders(world, "a", {"plan": "", "orders": [{"units": ["a2"], "action": "attack", "to": hill}, {"units": ["a3"], "action": "move", "to": lie}]})
    assert not wrong
    for uid, order in sent.items():
        world.machines[uid].order = order
    assert said() == ""
    world.machines["a2"].order, world.machines["a2"].mind["floods"] = {"action": "hold"}, [100.0, 60.0]
    assert said() == ""


def test_a_model_plays_a_battle_with_boats(tmp_path, monkeypatch):
    a = FakeLeader(asked((TANK, 3), (GUNBOAT, 1), designs=(TANK, GUNBOAT)), {"plan": "Sail.", "orders": [{"units": ["a4"], "action": "attack", "to": [512, 512]}]})
    b = FakeLeader(asked((TANK, 3), (TORPEDO, 1), designs=(TANK, TORPEDO)), advance("b"))
    monkeypatch.setattr(ai, "BUILD_CALLS", 1)
    install(monkeypatch, a=a, b=b)
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=3, field="coast")
    data = read_json(runner.round_path(tmp_path / "x", 3))
    assert data["boats"]["ids"] == ["a4", "b4"] and data["orders"]["a"]["accepted"]["a4"]["action"] == "attack" and not data["orders"]["a"]["rejections"]
    assert "YOUR BOATS" in a.asked[-1].situation_text() and len({p.static_text() for p in a.asked[1:] + b.asked[1:]}) == 1


def test_a_batch_by_the_sea(tmp_path, monkeypatch, capsys):
    from tools.battle import play, report
    monkeypatch.setattr(play.urllib.request, "urlopen", lambda *a, **k: open(parts.DATA, "rb"))
    real, hunter = runner.make_commanders, {"kind": "scripted", "strategy": "hunter"}

    def commanders(specs, **more):
        side = "a" if specs["a"]["kind"] == "ollama" else "b"
        return {**real({"a": hunter, "b": hunter}, **more), side: ai.ModelCommander(SPEC, side, 9, FakeLeader(asked((GUNBOAT, 1), (TANK, 4)), advance(side)))}
    monkeypatch.setattr(play.runner, "make_commanders", commanders)
    monkeypatch.setattr("sys.argv", ["play.py", str(tmp_path), "--models", "fake", "--foes", "hunter", "--seeds", "3", "--field", "coast"])
    play.main()
    run = tmp_path / "fake-cars-foot-sea-hunter-a-3"
    assert read_json(run / "run.json")["settings"]["field"] == "coast"
    assert "torpedo_boat" in {d["hull"] for d in read_json(run / "forces.json")["b"]["designs"].values()}       # the enemy is one of the coast
    report.table(tmp_path)
    assert "cars, infantry and boats on offer" in capsys.readouterr().out
    report.show(run, False)
    assert "1 x Gunboat: armoured_gunboat medium 75s, aft medium 75s, cost 243" in capsys.readouterr().out
