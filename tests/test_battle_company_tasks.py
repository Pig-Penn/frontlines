"""AI commanders of larger battles (docs/battle-large-contracts.md, 16.5): the tasks of companies, what the model is told and
asked, and that nothing it answers stops a battle. No model is called."""

import copy
import shutil
import subprocess
from dataclasses import replace

import pytest

from frontlines.battle import ai, briefing_large, orders, parts, runner, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.companies import DEFAULTS, Battalion, carried_out, grounds, objectives, staffed, told
from frontlines.battle.maths import length2
from frontlines.battle.model import FIGHTING, SIDES
from frontlines.storage import read_json
from test_battle_ai import FakeLeader
from test_battle_companies import Recorder, at, put, see
from test_battle_viewer import NODE, ROOT, VIEWER

CATALOG, ARENA = parts.load_catalog(companies=3), generate_arena(3)
HILL = next(p["name"] for p in ARENA.places if p["kind"] == "hill")
BUILD = {"plan": "Take the hill.", "companies": [
    {"company": 1, "commander": "steady", "task": "attack", "at": HILL},
    {"company": 2, "commander": "hunter", "task": "hold", "at": "South ground"},
    {"company": 3, "commander": "raider", "task": "wait"}]}


def world_of(raw=BUILD):
    return sim.new_world(CATALOG, ARENA, {side: staffed(CATALOG, ARENA, side, raw) for side in SIDES}, 3)


def an(*given, plan="Go."):
    return {"plan": plan, "orders": [dict(zip(("company", "task", "at"), order)) for order in given]}


def test_a_build_names_who_leads_and_what_he_does_first():
    force = staffed(CATALOG, ARENA, "a", BUILD)
    assert not force.rejections and force.plan == "Take the hill." and force.raw is BUILD
    assert force.tasks == [{"commander": "steady", "task": "attack", "place": HILL, "since": 0.0, "left": 5},
                           {"commander": "hunter", "task": "hold", "place": "South ground", "since": 0.0, "left": 6},
                           {"commander": "raider", "task": "wait", "since": 0.0, "left": 6}]
    alone = Battalion("steady+hunter+raider", 3).build(CATALOG, ARENA, "a")
    assert force.machines == parts.check_force(CATALOG, ARENA, "a", alone).machines          # where they start does not hang on the tasks


@pytest.mark.parametrize("raw", [None, "x", [], {}, {"companies": 5}, {"companies": [None, 7, {"company": True}, {"company": 4}]}])
def test_a_build_of_no_use_still_gives_a_force(raw):
    force = staffed(CATALOG, ARENA, "b", raw)
    assert [task["commander"] for task in force.tasks] == list(DEFAULTS[:3])
    assert [task["place"] for task in force.tasks] == [HILL, *(f"{name} ground" for name, _ in objectives(ARENA)[1:3])]
    assert force.rejections and {m["company"] for m in force.machines} == {1, 2, 3}


def test_what_is_wrong_for_one_company_costs_the_others_nothing():
    bad = copy.deepcopy(BUILD)
    bad["companies"][0]["commander"] = "napoleon"
    bad["companies"][1]["at"] = "Atlantis"
    del bad["companies"][2]
    force = staffed(CATALOG, ARENA, "a", bad)
    assert [r["path"] for r in force.rejections] == ["companies[0].commander", "companies[1].at", "companies"]
    assert [task["commander"] for task in force.tasks] == ["steady", "hunter", "raider"]
    fourth = staffed(parts.load_catalog(companies=4), ARENA, "a", None).tasks[3]
    assert fourth["task"] == "wait" and "place" not in fourth


def test_grounds_are_the_hill_the_ground_beside_it_and_the_places():
    for seed in range(1, 9):
        arena = generate_arena(seed)
        all_of = grounds(arena)
        assert next(iter(all_of.values())) is arena.hill
        assert set(all_of) == {p["name"] for p in arena.places} | {"North ground", "South ground"}
        assert all(all_of[f"{name} ground"] == goal for name, goal in objectives(arena)[1:3])
        assert all(goal["r"] == arena.hill["r"] for goal in all_of.values())


def test_a_task_stands_until_there_is_another():
    world = world_of()
    world.tick = 90 * 60
    view = sim.view_of(world, "a")
    before = copy.deepcopy(view.tasks)
    assert told(view, None) == (before, []) and told(view, an()) == (before, [])
    tasks, refused = told(view, an((1, "ATTACK", " the hill "), (3, "attack", "north GROUND")))
    assert not refused and tasks[0] == before[0]                    # the same task again is no new one
    assert tasks[2] == {"commander": "raider", "task": "attack", "place": "North ground", "since": 90.0, "left": 6}
    assert told(view, an((2, "wait", "South ground")))[0][1] == {"commander": "hunter", "task": "wait", "since": 90.0, "left": 6}
    assert told(view, an((3, "attack", "hill"), (3, "hold", "hill")))[0][2]["task"] == "hold"
    assert view.tasks == before


@pytest.mark.parametrize("raw, path", [
    ("x", "orders"), ({"orders": "all"}, "orders"), (an((4, "wait")), "orders[0]"), (an((True, "wait")), "orders[0]"),
    (an((1, "fly", "hill")), "orders[0].task"), (an((1, "hold")), "orders[0].at"), (an((1, "hold", ["hill"])), "orders[0].at"),
    ({"orders": [None]}, "orders[0]")])
def test_an_order_that_is_refused_leaves_the_old_task(raw, path):
    view = sim.view_of(world_of(), "a")
    tasks, refused = told(view, raw)
    assert tasks == view.tasks and [r["path"] for r in refused] == [path]


def test_a_company_that_is_gone_gets_no_task():
    world = world_of()
    for uid, company in world.companies.items():
        if uid.startswith("a") and company == 2:
            world.unit(uid).status = "destroyed" if uid in world.machines else "gave_up"
    view = sim.view_of(world, "a")
    assert [r["path"] for r in told(view, an((2, "attack", "hill")))[1]] == ["orders[0]"]
    assert briefing_large.alive_companies(view) == [1, 3] and "COMPANY 2 (hunter): nobody left" in briefing_large.orders_text(view)


def shown(world, *tasks):
    """What each company's commander is shown with these tasks, and the orders that come of it."""
    leader = Battalion("hunter", 3)
    leader.leaders = [Recorder() for _ in range(3)]
    view = replace(sim.view_of(world, "a"), tasks=[{"commander": "hunter", "since": 0.0, **dict(zip(("task", "place"), task))} for task in tasks])
    return [recorder.view for recorder in leader.leaders], leader.command(view)["orders"], leader.leaders


def test_a_company_stays_at_its_task_whatever_the_time_and_the_enemy():
    world = world_of()
    south = grounds(ARENA)["South ground"]
    for seconds, clock in ((0, 0.0), (150, 0.0), (310, 40.0)):
        world.tick, world.hill = seconds * 60, {"side": "b", "clock": clock}
        _, said, leaders = shown(world, ("attack", "South ground"), ("attack", HILL), ("wait",))
        assert at(leaders[0].view.arena.hill) == at(south) and leaders[0].view.hill == {"side": None, "clock": 0.0}
        assert leaders[1].view.hill == world.hill and leaders[2].view is None
        assert [order["action"] for order in said] == ["hold"]
        assert set(said[0]["units"]) == {uid for uid, n in world.companies.items() if uid.startswith("a") and n == 3}


def test_who_holds_leaves_those_further_off_alone():
    world = world_of()
    south = grounds(ARENA)["South ground"]
    put(world, 1, *at(south))
    foe = see(world, south["x"] + 200, south["y"])
    for task, known in (("attack", {foe}), ("hold", set())):
        assert set(shown(world, (task, "South ground"), ("wait",), ("wait",))[2][0].view.known) == known
    see(world, south["x"] + 90, south["y"], foe)
    assert set(shown(world, ("hold", "South ground"), ("wait",), ("wait",))[2][0].view.known) == {foe}


def test_a_company_fights_its_way_to_its_ground_but_runs_after_nobody():
    world = world_of()
    south = grounds(ARENA)["South ground"]
    put(world, 1, south["x"] - 400, south["y"])
    for x, known in ((-200, True), (-380, True), (-520, False)):       # on the way, beside it, and behind it
        foe = see(world, south["x"] + x, south["y"])
        assert (foe in shown(world, ("attack", "South ground"), ("wait",), ("wait",))[2][0].view.known) == known
    alone = Battalion("hunter", 3)                          # without a task from above it is as it was
    alone.leaders = [Recorder() for _ in range(3)]
    put(world, 1, ARENA.hill["x"] - 340, ARENA.hill["y"])
    foe = see(world, ARENA.hill["x"] - 500, ARENA.hill["y"])
    alone.command(replace(sim.view_of(world, "a"), tasks=[]))
    assert foe in alone.leaders[0].view.known


@pytest.mark.parametrize("task, most", [("attack", 330), ("hold", 150)])
def test_nobody_is_sent_home_or_far_from_the_ground(task, most):
    """The commanders have reasons of their own to do so (``_last_men``, ``_likely``), but the task comes from above."""
    for style in ("hunter", "steady", "raider", "combined", "ambusher"):
        for seconds in (0, 60, 150, 300):
            for only_men in (False, True):
                world = sim.new_world(CATALOG, ARENA, {side: staffed(CATALOG, ARENA, side, {"companies": [
                    {"company": i, "commander": style, "task": task, "at": HILL} for i in (1, 2, 3)]}) for side in SIDES}, 3)
                world.tick, world.hill = seconds * 60, {"side": "b", "clock": 5.0}
                see(world, *at(ARENA.hill))
                for m in world.machines.values():
                    m.status = "destroyed" if only_men and m.side == "a" else m.status
                view = sim.view_of(world, "a")
                said = carried_out(view, view.tasks)["orders"]
                assert not orders.check_orders(world, "a", {"orders": said})[1]
                for order in said:
                    for uid in order["units"]:
                        far_off = uid in world.squads and style == "ambusher" or uid in world.machines and "destroyer" in world.unit_spec(uid).hull_id
                        assert order["action"] != "retreat"
                        if "to" in order and not far_off:
                            assert length2(order["to"][0] - ARENA.hill["x"], order["to"][1] - ARENA.hill["y"]) <= most
                if only_men:                                # somebody of each company with squads goes to stop the clock
                    near = [o for o in said if "target" in o or "to" in o and length2(o["to"][0] - ARENA.hill["x"], o["to"][1] - ARENA.hill["y"]) < 64]
                    assert {view.companies[uid] for o in near for uid in o["units"]} == {1, 2, 3}


def test_companies_go_where_they_are_told_and_those_that_wait_stop():
    world = world_of()
    place = ARENA.places[3]["name"]
    goal = grounds(ARENA)[place]
    def far(number):
        return [length2(m.pos[0] - goal["x"], m.pos[1] - goal["y"]) for m in world.fighting("a") if world.companies[m.id] == number]
    def play(tasks):
        world.tasks["a"] = told(sim.view_of(world, "a"), an(*tasks))[0]
        got, bad = orders.check_orders(world, "a", carried_out(sim.view_of(world, "a"), world.tasks["a"]))
        assert not bad
        sim.play_round(world, {"a": got, "b": {}})
    before = far(1), far(3)
    play([(1, "attack", place), (3, "attack", place)])
    assert max(far(1)) < max(before[0]) and max(far(3)) < max(before[1]) - 30
    play([(3, "wait")])
    stopped = far(3)
    play([])
    assert far(3) == pytest.approx(stopped, abs=6) and max(far(1)) < max(before[0]) - 60


# -- what the model is told and asked -----------------------------------------------------

def test_the_rules_never_change_and_name_all_there_is_to_choose():
    world = world_of()
    rules = briefing_large.orders_rules(CATALOG, ARENA)
    sim.play_round(world, {})
    view = sim.view_of(world, "b")
    assert briefing_large.orders_rules(view.catalog, view.arena) == rules
    build = briefing_large.build_rules(CATALOG, ARENA)
    for text in (rules, build):
        assert all(f"- {word}" in text for word in ("steady", "ambusher", "attack", "hold", "wait")) and all(name in text for name in grounds(ARENA))
    assert "steady (1 heavy tank, 2 medium tanks, 1 AT rifle squad, 1 rocket squad)" in build
    assert "plane" not in build and "1 attack plane" in briefing_large.build_rules(parts.load_catalog(True, companies=3), ARENA)


def test_nothing_hidden_is_told():
    """The briefing is the same whatever becomes of an enemy that nobody sees."""
    world = world_of()
    foe = see(world, *at(ARENA.hill))
    text = briefing_large.orders_text(sim.view_of(world, "a"))
    assert f"- {HILL}: yours" in text and "enemy 1 heavy tank" in text
    for uid, unit in {**world.machines, **world.squads}.items():
        if uid.startswith("b") and uid != foe:
            unit.status = "destroyed"
    world.tasks["b"][0]["task"] = "wait"
    world.machines[foe].pos[:2] = [10.0, 10.0]
    assert briefing_large.orders_text(sim.view_of(world, "a")) == text


def test_the_situation_of_a_company():
    world = world_of()
    world.tick = 60 * 60
    put(world, 2, *at(grounds(ARENA)["South ground"]))
    mine = [m for m in world.machines.values() if m.side == "a" and world.companies[m.id] == 2]
    mine[0].status = "destroyed"
    mine[1].parts["track_l"] = "out"
    see(world, *at(grounds(ARENA)["North ground"]))
    last = {"round": 2, "events": [{"type": "hill", "t": 50.0, "side": "b", "clock": 0.0}],
            "orders": {"a": {"accepted": {}, "rejections": [{"path": "orders[0].at", "reason": "no such place"}], "plan": "Hold on."}}}
    world.hill = {"side": "b", "clock": 10.0}
    text = briefing_large.orders_text(sim.view_of(world, "a", last))
    for words in ("Your side of the field is the west, the enemy's is the east", "COMPANY 2 (hunter): task hold South ground, since 0:00.", "- 5 of 6 units fight: 2 medium tanks (1 cannot drive), 1 light tank, 2 rifle squads (16 of 16 men). "
                  "Lost in the last round: 1 unit.", "5 of 5 on South ground; nobody known near it", "You lost 1 unit of the 17 that could still fight", "0:50 THE ENEMY alone on the hill", "In 50 s you lose",
                  "Your plan was: Hold on.", "NOT DONE, orders[0].at: no such place", "5 units of company 2; enemy none known.",
                  "Which of the companies 1, 2, 3 get another task?"):
        assert words in text
    world.tasks["a"] = told(sim.view_of(world, "a"), None)[0]          # a round later the wreck is no news, also if it burns out
    assert "You lost 0 units of the 16" in briefing_large.orders_text(sim.view_of(world, "a", last))
    put(world, 2, ARENA.hill["x"], ARENA.hill["y"] - 280)
    see(world, ARENA.hill["x"], ARENA.hill["y"])
    assert "near 1 heavy tank" in briefing_large.orders_text(sim.view_of(world, "a"))          # 280 m away


def test_each_side_is_told_where_it_stands():
    for side, own, other in (("a", "west", "east"), ("b", "east", "west")):
        text = briefing_large.build_text(CATALOG, ARENA, side)
        assert f"You start in the {own}; the hill and the enemy are to the {other}" in text
        force = staffed(CATALOG, ARENA, side, BUILD)
        for number, name in enumerate([HILL, *(f"{name} ground" for name, _ in objectives(ARENA)[1:3])], 1):
            assert f"company {number} opposite {name}" in text
            ys = [m["y"] for m in force.machines if m["company"] == number]
            assert min(grounds(ARENA), key=lambda n: abs(grounds(ARENA)[n]["y"] - sum(ys) / len(ys)) if n in (HILL, "North ground", "South ground") else 1e9) == name


def test_a_plane_that_is_home_for_good_counts_no_more():
    catalog = parts.load_catalog(True, companies=3)
    world = sim.new_world(catalog, ARENA, {side: staffed(catalog, ARENA, side, BUILD) for side in SIDES}, 3)
    for uid, number in world.companies.items():
        if uid.startswith("a") and number == 2 and uid not in world.planes:
            world.unit(uid).status = "destroyed" if uid in world.machines else "gave_up"
    planes = [p for p in world.planes.values() if p.side == "a" and world.companies[p.id] == 2]
    assert len(planes) == 2                                 # a bomber and a scout
    view = sim.view_of(world, "a")
    assert briefing_large.alive_companies(view) == [1, 2, 3] and "2 of 6 units fight: attack plane (away), scout plane (away)" in briefing_large.orders_text(view)
    for plane in planes:
        plane.back, plane.on = None, False
    view = sim.view_of(world, "a")
    assert briefing_large.alive_companies(view) == [1, 3] and told(view, an((2, "wait")))[1]


def battalion(*answers, kind="ollama"):
    fake = FakeLeader(*answers)
    return ai.ModelBattalion({"kind": kind, "model": "fake"}, "a", 50, fake), fake


def test_a_build_is_asked_again_only_when_something_was_wrong():
    leader, fake = battalion(BUILD)
    assert leader.build(CATALOG, ARENA, "a") == BUILD and leader.log["calls"] == 1 and leader.log["missed"] is None
    bad, worse = copy.deepcopy(BUILD), {"plan": "", "companies": []}
    bad["companies"][1]["at"] = "Atlantis"
    leader, fake = battalion(worse, "timeout", bad)
    assert leader.build(CATALOG, ARENA, "a") == bad and leader.log["calls"] == 3
    assert [attempt["missed"] for attempt in leader.log["attempts"]] == [None, "timeout", None]
    assert "What was wrong" in fake.asked[1].situation and "timeout" in fake.asked[2].situation
    other = copy.deepcopy(BUILD)
    other["companies"][0]["at"] = "Eldorado"
    leader, _ = battalion(bad, other)
    assert leader.build(CATALOG, ARENA, "a") == other               # as good as the first, and later
    leader, _ = battalion(bad, worse)
    assert leader.build(CATALOG, ARENA, "a") == bad                 # the best try, not the last
    leader, _ = battalion("timeout")
    assert leader.build(CATALOG, ARENA, "a") is None and leader.log["missed"] == "timeout"


def test_the_schemas_offer_what_there_is():
    world = world_of()
    leader, fake = battalion(an())
    leader.command(sim.view_of(world, "a"))
    go, wait = fake.asked[0].schema["properties"]["orders"]["items"]["anyOf"]
    assert go["properties"]["company"]["enum"] == [1, 2, 3] and go["properties"]["at"]["enum"] == list(grounds(ARENA)) and "at" not in wait["properties"]
    build = briefing_large.build_schema(CATALOG, ARENA)["properties"]["companies"]
    assert build["minItems"] == build["maxItems"] == 3 and all("commander" in form["required"] for form in build["items"]["anyOf"])


def test_an_error_in_asking_is_a_missed_answer():
    leader, _ = battalion(RuntimeError("no"))
    assert leader.command(sim.view_of(world_of(), "a")) is None and leader.log["missed"] == "error: RuntimeError"
    assert leader.build(CATALOG, ARENA, "a") is None


# -- a battle -----------------------------------------------------------------------------

def test_a_battle_is_saved_taken_up_again_and_seen(tmp_path):
    """The tasks are in the files, so a battle that is taken up again goes on the same."""
    specs = {"a": {"kind": "ollama", "model": "fake"}, "b": {"kind": "scripted", "strategy": "combined"}}
    answers = [an(), an((3, "attack", "North ground"), (7, "wait")), "timeout", an((1, "hold", "hill"))]
    def commanders(*said):
        return {"a": ai.ModelBattalion(specs["a"], "a", 50, FakeLeader(*said)), "b": Battalion("combined", 3)}
    made = commanders(BUILD, *answers)
    run = runner.create_battle(tmp_path / "runs", "whole", 3, specs, made, companies=3, rounds=4)
    whole = runner.play_battle(run, made)
    assert whole["latest_turn"] == 4
    forces, rounds = read_json(run / "forces.json"), [read_json(runner.round_path(run, n)) for n in range(1, 5)]
    assert forces["a"]["raw"] == BUILD and [t["commander"] for t in forces["a"]["tasks"]] == ["steady", "hunter", "raider"] and "tasks" not in forces["b"]
    assert all(list(data["state"]["tasks"]) == ["a"] for data in rounds)
    third = [data["state"]["tasks"]["a"][2] for data in rounds]
    assert [task["task"] for task in third] == ["wait", "attack", "attack", "attack"] and third[3]["since"] == 30.0
    given = [data["orders"]["a"] for data in rounds]
    assert given[1]["raw"] == answers[1] and [r["path"] for r in given[1]["rejections"]] == ["orders[1]"]
    assert given[2]["raw"] is None and given[2]["model"]["missed"] == "timeout" and given[2]["accepted"]
    assert not any(data["orders"]["b"]["rejections"] for data in rounds)

    shutil.copytree(run, tmp_path / "runs" / "again")
    again = tmp_path / "runs" / "again"
    for n in (3, 4):
        runner.round_path(again, n).unlink()
    runner.atomic_write_json(again / "run.json", {**whole, "status": "aborted", "outcome": None, "latest_turn": 2})
    runner.play_battle(again, commanders(*answers[2:]))
    assert [read_json(runner.round_path(again, n)) for n in range(1, 5)] == rounds

    if NODE is None:
        pytest.skip("needs Node")
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_company_check.mjs"), str(tmp_path / "viewer"), str(run)],
                          capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert done.returncode == 0, done.stderr[-3000:]


def test_a_scripted_side_knows_of_no_tasks():
    world = world_of()
    del world.tasks["b"]
    assert sim.view_of(world, "a").tasks and sim.view_of(world, "b").tasks == []


def test_two_scripted_sides_have_no_tasks():
    forces = {side: parts.check_force(CATALOG, ARENA, side, Battalion("hunter", 3).build(CATALOG, ARENA, side)) for side in SIDES}
    world = sim.new_world(CATALOG, ARENA, forces, 3)
    assert "tasks" not in world.to_dict() and not sim.view_of(world, "a").tasks and not world.tasks
