"""What AI commanders are told of planes and anti-aircraft guns, and what they may answer
(battle contracts 11.2, 11.3 and section 14). No model is called."""

import json

import pytest

from frontlines.battle import ai, briefing, orders, parts, runner, sim, works
from frontlines.battle.arena import generate_arena
from frontlines.battle.digging import dig
from frontlines.battle.model import DESTROYED, FIGHTING
from frontlines.storage import read_json
from test_battle_ai import SPEC, FakeLeader, advance, commander, install
from test_battle_air import BOMBER, CATALOG, FIGHTER, FLAK, SCOUT, TRUCK, field, play
from test_battle_air import world_of as any_world

PLAIN, ARENA = parts.load_catalog(), generate_arena(3)
TANK = {"name": "Tank", "hull": "medium", "engine": "e200", "tracks": "standard", "turret": "medium", "gun": "50",
        "armour": {"hull": {"front": 50, "side": 25, "rear": 15}, "turret": {"front": 50, "side": 25, "rear": 15}}}
RIFLES = {"name": "Rifles", "hull": "squad", "weapon": "rifles"}


def world_of(a, b, **more):
    """As in ``test_battle_air``, on flat ground with a hill that has a name."""
    arena = field()
    arena.places = [{"name": "Flat Hill", "kind": "hill", "x": arena.hill["x"], "y": arena.hill["y"]}]
    return any_world(a, b, arena, **more)


def asked(*force, designs=(TANK, BOMBER, FIGHTER, RIFLES)):
    return {"plan": "", "designs": list(designs), "force": [{"design": d["name"], "count": n, "at": "start"} for d, n in force]}


def checked(raw):
    return parts.check_force(CATALOG, ARENA, "a", raw)


def forms(view, kind="ollama"):
    """The forms of orders a model is offered, by action, and the whole schema."""
    who, leader = commander({"plan": "", "orders": []}, kind=kind)
    who.command(view)
    items = leader.asked[0].schema["properties"]["orders"]["items"]
    return items.get("anyOf", [items]), leader.asked[0]


def named(form):
    return set(form["properties"]["units"]["items"]["enum"])


# -- the build ---------------------------------------------------------------------------

def test_planes_are_spoken_of_only_where_there_are_any():
    for text in (briefing.build_rules(PLAIN, ARENA), briefing.orders_rules(PLAIN, ARENA), json.dumps(orders.build_schema(PLAIN, ARENA, fitted=True)),
                 json.dumps(orders.orders_schema(None, None, ARENA))):
        assert "plane" not in text and "flak" not in text and "strike" not in text and "aircraft" not in text
    rules = briefing.build_rules(CATALOG, ARENA)
    for hid, kind in CATALOG["air"]["planes"].items():
        assert f"- {hid} (cost {kind['cost']})" in rules and all(f'"{load}"' in rules for load in kind["stores"])
    assert "flak_gun and flak_truck are ANTI-AIRCRAFT GUNS" in rules and "flak_truck + e100 + tyres" in rules
    assert "Think about a plane with weapons (fighter, attack_plane) or" in briefing.build_text(CATALOG, ARENA, "a") and "plane" not in briefing.build_text(PLAIN, ARENA, "a")
    told = briefing.orders_rules(CATALOG, ARENA)
    assert "- strike with" in told and "- patrol with" in told and "ANTI-AIRCRAFT GUN" in told


@pytest.mark.parametrize("fitted", [True, False])
def test_each_plane_has_a_form_that_can_be_built(fitted):
    found = orders.build_schema(CATALOG, ARENA, fitted=fitted)["properties"]["designs"]["items"]["anyOf"]
    planes = [f for f in found if f["properties"]["hull"]["enum"][0] in CATALOG["air"]["planes"]]
    assert len(planes) == len(CATALOG["air"]["planes"])
    for form in planes:
        design = {key: "x" if key == "name" else entry["enum"][-1] for key, entry in form["properties"].items()}
        assert parts.make_plane(CATALOG, design)[0] is not None and set(form["required"]) == set(design)
    assert not fitted or {"flak_gun", "flak_truck"} <= {f["properties"]["hull"]["enum"][0] for f in found}


def test_planes_count_in_what_is_spent_and_in_the_places():
    force = checked(asked((TANK, 4), (BOMBER, 1)))
    assert not force.rejections and len(force.planes) == 1
    cost = 4 * force.specs["Tank"].cost + CATALOG["air"]["planes"]["attack_plane"]["cost"]
    assert briefing.spent(force) == cost
    text = briefing.build_text(CATALOG, ARENA, "a", force, "x")
    assert "5 units would take the field" in text and "design Hammer is good: costs 150" in text
    full = checked(asked((RIFLES, 7), (FIGHTER, 1)))
    assert len(full.squads) == 7 and len(full.planes) == 1 and not ai.again(CATALOG, full)       # points are left, but no place


def test_a_plane_that_did_not_fit_is_asked_about_again():
    tried = checked(asked((TANK, 8), (BOMBER, 1)))
    assert not tried.planes and ai.again(CATALOG, tried)
    fit, lines = briefing.force_cut(CATALOG, tried)
    text = "\n".join(lines)
    assert "none of these would take the field: Hammer" in text and "1 x Hammer" in text and "Hammer first in the list" in text and fit <= CATALOG["budget"]
    who, leader = commander(asked((TANK, 8), (BOMBER, 1)), asked((BOMBER, 1), (TANK, 4)))
    kept = who.build(CATALOG, ARENA, "a")
    assert checked(kept).planes and len(leader.asked) >= 2


def test_the_force_that_is_named_is_not_left_with_planes_and_squads_alone():
    """Too dear to have one of each: the only design that takes the hill is not the one left out."""
    left_out = parts.check_force({**CATALOG, "budget": 330}, ARENA, "a", asked((TANK, 1), (RIFLES, 1), (BOMBER, 1)))
    assert left_out.machines and not left_out.planes
    assert briefing.force_cut({**CATALOG, "budget": 330}, left_out)[0] == 0          # rather no advice than squads with a plane
    dear = {**TANK, "name": "Dear", "hull": "heavy", "engine": "e500", "tracks": "wide", "turret": "large", "gun": "88",
            "armour": {"hull": {"front": 150, "side": 80, "rear": 50}, "turret": {"front": 150, "side": 80, "rear": 50}}}
    poor = {**CATALOG, "budget": parts.make_spec(CATALOG, dear)[0].cost + 200}
    tried = parts.check_force(poor, ARENA, "a", asked((RIFLES, 1), (BOMBER, 1), (FIGHTER, 1), (dear, 1), designs=(dear, BOMBER, FIGHTER, RIFLES)))
    assert not tried.machines and tried.planes and tried.squads
    fit = next(line for line in briefing.force_cut(poor, tried)[1] if line.startswith("This would fit"))
    assert "1 x Dear" in fit


def test_the_example_forces_cost_what_they_say():
    lines = [line for line in briefing._with_squads(CATALOG) if "a force with" in line]
    assert len(lines) == 3 and len(briefing._with_squads(PLAIN)) == 1 and lines[0] == briefing._with_squads(PLAIN)[0]
    faces, (_, hull, engine, tracks, turret, gun, body, top) = ("front", "side", "rear"), briefing.EXAMPLES[1]
    tank = {"name": "Tank", "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
            "armour": {"hull": dict(zip(faces, body)), "turret": dict(zip(faces, top))}}
    rockets = {"name": "Rockets", "hull": "squad", "weapon": "rockets"}
    for line, others in ((lines[1], ((RIFLES, 2), (BOMBER, 1))), (lines[2], ((RIFLES, 2), (rockets, 1), (FLAK, 1)))):
        force = checked(asked((tank, 3), *others, designs=(tank, *(d for d, _ in others))))
        assert not force.rejections and f": {briefing.spent(force)} points in all" in line


# -- the orders ----------------------------------------------------------------------------

def test_planes_have_forms_of_their_own_and_nobody_else_has_their_orders():
    world = world_of([(TANK, 100, 60), (RIFLES, 100, 100), (BOMBER, 0, 500), (SCOUT, 0, 600)], [(TANK, 900, 60)])
    world.known["a"]["b1"] = {"seen": True, "t": 0.0, "pos": [900.0, 60.0, 0.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    offered, prompt = forms(sim.view_of(world, "a"))
    for form in offered:
        for action in form["properties"]["action"]["enum"]:
            who = named(form)
            if action == "strike":
                assert who == {"a3"} and set(form["properties"]) in ({"units", "action", "target"}, {"units", "action", "to"})
            elif action == "patrol":
                assert who == {"a3", "a4"} and "to" in form["required"]
            elif action != "hold":
                assert not who & {"a3", "a4"}
    assert [named(f) for f in offered if f["properties"]["action"]["enum"] == ["hold"]] == [{"a1", "a2"}, {"a3", "a4"}]
    assert prompt.situation.endswith("Give your orders for: a1, a2, a3, a4.")
    theirs, _ = forms(sim.view_of(world, "b"))
    assert not any("strike" in f["properties"]["action"]["enum"] for f in theirs)
    plain, _ = forms(sim.view_of(world, "a"), "claude")
    other, _ = forms(sim.view_of(world, "b"), "claude")
    assert "strike" in plain[0]["properties"]["action"]["enum"] and "strike" not in other[0]["properties"]["action"]["enum"]


def test_what_is_offered_is_accepted():
    world = world_of([(TANK, 100, 60), (BOMBER, 0, 500), (SCOUT, 0, 600)], [(TANK, 900, 60)])
    world.known["a"]["b1"] = {"seen": True, "t": 0.0, "pos": [900.0, 60.0, 0.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    for form in forms(sim.view_of(world, "a"))[0]:
        for action in form["properties"]["action"]["enum"]:
            for uid in named(form):
                order = {"units": [uid], "action": action, **({"target": "b1"} if "target" in form["required"] else {}),
                         **({"to": [500, 500]} if "to" in form["required"] else {})}
                good, bad = orders.check_orders(world, "a", {"orders": [order], "plan": ""})
                assert uid in good and not bad, order


def test_a_plane_that_is_done_gets_no_more_orders():
    world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500), (BOMBER, 0, 600)], [(TANK, 900, 60)])
    world.planes["a2"].parts["engine"] = "damaged"
    world.planes["a3"].status = DESTROYED
    offered, prompt = forms(sim.view_of(world, "a"))
    assert not any({"strike", "patrol"} & set(f["properties"]["action"]["enum"]) for f in offered)
    text = prompt.situation
    assert "Damaged, home for good: a2." in text and "Out of the fight: a3." in text and "None that can still do anything" in text
    assert text.endswith("Give your orders for: a1.")


def test_what_a_side_is_told_of_its_planes():
    world = world_of([(TANK, 500, 300), (BOMBER, 0, 500)], [(TANK, 540, 300), (TANK, 700, 700), (FLAK, 760, 700)], first=12.0)
    for uid in ("b1", "b2", "b3"):
        world.known["a"][uid] = {"seen": True, "t": 0.0, "pos": list(world.machines[uid].pos), "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert 'a2 "Hammer", attack plane with bombs; away, comes in 12 s from now, fully loaded. Order: patrol to' in text
    assert "In sight, so planes can strike: b1 (medium tank), b2 (medium tank), b3 (flak gun)." in text             # 40 m away, and bombs ask for 32
    world.machines["a1"].pos[0] = 510.0
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert "In sight, so planes can strike: b2 (medium tank), b3 (flak gun).\nToo close to your own units for bombs: b1." in text
    assert "DANGER for planes within 850 m of b3, an anti-aircraft gun." in text
    world = world_of([(TANK, 100, 60), (BOMBER, 0, 500)], [(TANK, 900, 960)], first=12.0)
    play(world, 20, a2={"action": "patrol", "to": [300.0, 500.0]})
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert "in the air over" in text and "100 rounds left; stays up to 9" in text
    play(world, 10, a2={"action": "hold"})
    line = next(line for line in briefing.orders_text(sim.view_of(world, "a")).split("\n") if line.startswith('- a2'))
    assert "in the air" in line and "on its way home, and stays there until it gets another order" in line and "back some" not in line
    play(world, 20)
    assert "at home, and stays there until it gets another order" in briefing.orders_text(sim.view_of(world, "a"))


def test_a_plane_is_sent_to_where_the_enemy_was_when_none_is_in_sight():
    world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60), (TANK, 900, 200)])
    for uid, t in (("b1", -60.0), ("b2", -20.0)):
        world.known["a"][uid] = {"seen": False, "t": t, "pos": list(world.machines[uid].pos), "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    text = briefing.orders_text(sim.view_of(world, "a"))
    assert "last seen: b2 (20 s ago), b1 (60 s ago)." in text and "In sight, so planes" not in text
    world.planes["a2"].on, world.planes["a2"].mind = True, {"y": 500.0, "since": 0.0, "home": "time"}
    assert "back some 80 s after it has left the field" in briefing.orders_text(sim.view_of(world, "a"))


def test_an_anti_aircraft_gun_is_a_gun_that_rifles_go_for():
    """The crews of both stand in the open, and one that is fixed may stand in a pit."""
    world = world_of([(TANK, 100, 60), (RIFLES, 700, 500)], [(FLAK, 760, 500), (TRUCK, 760, 540)])
    for uid in ("b1", "b2"):
        world.known["a"][uid] = {"seen": True, "t": 0.0, "pos": list(world.machines[uid].pos), "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    offered, prompt = forms(sim.view_of(world, "a"))
    soft = next(f for f in offered if "target" in f["properties"] and "a2" in named(f))
    assert set(soft["properties"]["target"]["enum"]) == {"b1", "b2"} and "Fixed gun known: b1. Attack one by name with a2" in prompt.situation
    arena = generate_arena(3)
    dig(arena, CATALOG)
    pit = works.pits(arena, "b")[0]
    world = any_world([(TANK, 100, 60)], [(FLAK, pit["x"], pit["y"])], arena)
    world.known["a"]["b1"] = {"seen": True, "t": 0.0, "pos": [pit["x"], pit["y"], 0.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": []}
    assert f"behind {pit['name']}" in briefing.orders_text(sim.view_of(world, "a"))


def test_shelters_can_be_struck_by_name_when_no_squad_is_left():
    arena = generate_arena(3)
    dig(arena, CATALOG)
    world = any_world([(TANK, 100, 60), (BOMBER, 0, 500)], [(TANK, 900, 60)], arena)
    offered, _ = forms(sim.view_of(world, "a"))
    strike = next(f for f in offered if f["properties"]["action"]["enum"] == ["strike"] and "to" in f["properties"])
    names = {w["name"] for w in works.shelters(arena)}
    assert names and names <= set(strike["properties"]["to"]["anyOf"][0]["enum"])
    assert not any(names & set(f["properties"]["to"]["anyOf"][0]["enum"]) for f in offered if "to" in f["properties"] and "strike" not in f["properties"]["action"]["enum"])


def test_an_order_at_a_plane_is_refused_with_the_reason():
    world = world_of([(TANK, 100, 60), (FIGHTER, 0, 500)], [(TANK, 900, 60), (BOMBER, 0, 500)])
    world.sky["a"]["b2"] = {"status": FIGHTING}
    good, bad = orders.check_orders(world, "a", {"orders": [{"units": ["a2"], "action": "strike", "target": "b2"}], "plan": ""})
    assert not good and "only a fighter on patrol goes for planes" in bad[0]["reason"]


def test_a_build_of_planes_alone_is_told_why():
    tried = checked(asked((BOMBER, 2)))
    text = briefing.build_text(CATALOG, ARENA, "a", tried, "x")
    assert "planes alone cannot win: bring machines or squads too" in text and "It is legal" not in text


def test_what_a_side_is_told_of_enemy_planes():
    world = world_of([(TANK, 500, 300)], [(TANK, 900, 700), (BOMBER, 0, 400)], first=5.0)
    assert "ENEMY PLANES" not in briefing.orders_text(sim.view_of(world, "a"))      # nobody has seen it
    play(world, 20, b2={"action": "patrol", "to": [500.0, 400.0]})
    text = briefing.orders_text(sim.view_of(world, "a"))
    line = next(line for line in text.split("\n") if line.startswith("- b2, attack plane, in sight over ("))
    assert "bomb" not in line and "round" not in line and "YOUR PLANES" not in text                 # nor is its load told
    world.sky["a"]["b2"].update(seen=False, t=world.t - 40)
    assert "- b2, attack plane, out of sight, last seen 40 s ago over" in briefing.orders_text(sim.view_of(world, "a"))
    world.sky["a"]["b2"]["status"] = DESTROYED
    assert "ENEMY PLANES\nOut of the fight: b2." in briefing.orders_text(sim.view_of(world, "a"))


def test_the_news_of_planes():
    air = {"type": "air", "t": 31.0}
    events = [{**air, "unit": "a2", "what": "drop", "shell": 1, "arm": "bomb", "pos": [], "vel": [], "left": 3},
              {**air, "unit": "a2", "what": "part", "part": "wing_l", "state": "damaged", "by": "b3"},
              {**air, "unit": "a2", "what": "goes", "why": "damaged"},
              {**air, "unit": "a3", "what": "hit", "by": "b3", "shell": 4, "pos": [], "box": "body"},
              {"type": "shot", "t": 30.0, "unit": "a1", "shell": 5}, {"type": "shot", "t": 30.0, "unit": "a4", "shell": 6},
              {**air, "unit": "b2", "what": "hit", "by": "a1", "shell": 5, "pos": [], "box": "body"},
              {**air, "unit": "b2", "what": "part", "part": "engine", "state": "out", "by": "a1"},
              {**air, "unit": "b2", "what": "goes", "why": "damaged"},
              {"type": "status", "t": 32.0, "unit": "b2", "status": "destroyed", "reason": "lost a wing", "by": "a1"}]
    sky = {"b2": {"status": DESTROYED}}
    told = "\n".join(briefing._news(sim.known_events(events, "a", {"b3": {"status": FIGHTING}}, None, sky), "a"))
    assert "a2: left wing damaged by b3" in told and "0:31 a2 is damaged and goes home for good" in told and "a2 let go 1 bomb or rocket" in told
    assert "a1 hit the plane b2 once" in told and "a1 fired" not in told and "a4 fired 1 shot" in told and "enemy b2 was destroyed by a1" in told and "wing\n" not in told and "engine" not in told
    blind = sim.known_events(events, "a", {}, None, {})
    assert {e["unit"] for e in blind} == {"a1", "a2", "a4"} and all(e.get("by") is None for e in blind)


def test_a_known_plane_is_named_as_the_one_who_fired():
    world = world_of([(TANK, 100, 60)], [(TANK, 900, 60), (FIGHTER, 0, 500)])
    world.machines["a1"].hit_by = "b2"
    assert sim.view_of(world, "a").machines[0].hit_by is None
    world.sky["a"]["b2"] = {"status": FIGHTING}
    assert sim.view_of(world, "a").machines[0].hit_by == "b2"
    event = {"type": "hit", "t": 1.0, "unit": "a1", "by": "b2", "result": "through", "shell": 1}
    assert sim.known_events([event], "a", {}, None, {"b2": {"status": FIGHTING}})[0]["by"] == "b2"
    assert sim.known_events([event], "a", {}, None, {})[0]["by"] is None


def test_a_model_plays_a_battle_with_a_plane_and_a_gun(tmp_path, monkeypatch):
    a = FakeLeader(asked((TANK, 4), (BOMBER, 1), designs=(TANK, BOMBER)), {"plan": "Fly.", "orders": [{"units": ["a5"], "action": "strike", "to": [500, 500]}]})
    b = FakeLeader(asked((TANK, 4), (TRUCK, 1), designs=(TANK, TRUCK)), advance("b"))
    monkeypatch.setattr(briefing, "UNSPENT", 1000)
    monkeypatch.setattr(ai, "BUILD_CALLS", 1)
    install(monkeypatch, a=a, b=b)
    runner.run_battle(tmp_path, "x", 3, {"a": SPEC, "b": SPEC}, rounds=3, planes=True)
    forces, data = read_json(tmp_path / "x" / "forces.json"), read_json(runner.round_path(tmp_path / "x", 1))
    assert forces["a"]["planes"][0]["id"] == "a5" and forces["b"]["machines"][-1]["design"] == "Flak truck"
    assert data["orders"]["a"]["accepted"]["a5"]["action"] == "strike" and not data["orders"]["a"]["rejections"]
    assert "YOUR PLANES" in a.asked[-1].situation_text() and len({p.static_text() for p in a.asked[1:] + b.asked[1:]}) == 1


def test_a_batch_with_planes(tmp_path, monkeypatch, capsys):
    from tools.battle import play, report
    monkeypatch.setattr(play.urllib.request, "urlopen", lambda *a, **k: open(parts.DATA, "rb"))
    real, hunter = runner.make_commanders, {"kind": "scripted", "strategy": "hunter"}

    def commanders(specs, **more):
        side = "a" if specs["a"]["kind"] == "ollama" else "b"
        return {**real({"a": hunter, "b": hunter}), side: ai.ModelCommander(SPEC, side, 9, FakeLeader(asked((BOMBER, 1), (TANK, 5)), advance(side)))}
    monkeypatch.setattr(play.runner, "make_commanders", commanders)
    argv = ["play.py", str(tmp_path), "--models", "fake", "--foes", "hunter", "--seeds", "3", "--planes"]
    monkeypatch.setattr("sys.argv", argv)
    play.main()
    run = tmp_path / "fake-cars-foot-air-hunter-a-3"
    assert read_json(run / "run.json")["settings"]["planes"] is True and len(read_json(run / "forces.json")["a"]["planes"]) == 1
    report.table(tmp_path)
    assert "cars, infantry and planes on offer" in capsys.readouterr().out
    report.show(run, False)
    assert "1 x Hammer: attack_plane with bombs, cost 150" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", [*argv, "--no-cars"])
    with pytest.raises(SystemExit, match="on wheels"):
        play.main()
