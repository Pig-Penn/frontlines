"""Larger battles (battle contracts section 16): the switch, companies in the files, and who leads them."""

import copy
import shutil
import subprocess
from dataclasses import replace

import pytest

from frontlines import cli
from frontlines.battle import orders, parts, runner, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import STYLES, _likely
from frontlines.battle.companies import Battalion, objectives
from frontlines.battle.digging import dig
from frontlines.battle.model import SIDES
from frontlines.storage import read_json
from test_battle_viewer import NODE, ROOT, VIEWER


def scripted(a, b):
    return {"a": {"kind": "scripted", "strategy": a}, "b": {"kind": "scripted", "strategy": b}}


def world_of(names, companies, seed=3, planes=False):
    catalog, arena = parts.load_catalog(planes, companies=companies), generate_arena(seed)
    forces = {side: parts.check_force(catalog, arena, side, Battalion(names, companies).build(catalog, arena, side)) for side in SIDES}
    assert not any(force.rejections for force in forces.values())
    return sim.new_world(catalog, arena, forces, seed)


def test_the_catalog_grows_only_when_asked():
    plain, large = parts.battle_json(), parts.battle_json(companies=3)
    assert "large" not in plain and "companies" not in plain and "large" not in large
    assert [large[key] for key in ("budget", "max_machines", "max_designs")] == [3 * plain[key] for key in ("budget", "max_machines", "max_designs")]
    assert large["companies"] == 3 and large["end"]["rounds"] > plain["end"]["rounds"]
    for wrong in (0, 5, -1, 2.0, "2"):
        with pytest.raises(ValueError, match="1 to 4 companies"):
            parts.battle_json(companies=wrong)


def test_the_names_of_commanders():
    assert [leader.name for leader in Battalion("hunter+steady", 3).leaders] == ["hunter", "steady", "hunter"]
    for wrong in ("napoleon", "hunter+", "", None):
        with pytest.raises(ValueError, match="unknown"):
            Battalion(wrong, 2)
    with pytest.raises(ValueError, match="3 commanders for 2"):
        Battalion("hunter+steady+raider", 2)


@pytest.mark.parametrize("planes", [False, True])
def test_every_company_is_a_whole_force(planes):
    for seed in range(1, 5):
        names = "+".join(STYLES[(seed + i) % 5] for i in range(4))
        world = world_of(names, 4, seed, planes)
        for side in SIDES:
            view = sim.view_of(world, side)
            assert set(view.companies) == {u.id for u in (*view.machines, *view.squads, *view.planes)}
            for number in range(1, 5):
                cost = sum(world.unit_spec(uid).cost for uid, company in view.companies.items() if company == number)
                assert 0.85 * 1000 <= cost <= 1000


def test_both_sides_go_for_the_same_places_inside_the_field():
    for seed in range(1, 9):
        arena = generate_arena(seed)
        goals = objectives(arena)
        assert goals[0][1] is arena.hill and goals[3][1] is arena.hill
        assert {goals[1][0], goals[2][0]} == {"North", "South"}
        for name, goal in goals[1:3]:
            assert 100 <= goal["y"] <= arena.size - 100 and abs(goal["y"] - arena.hill["y"]) > 150
            assert (goal["y"] > arena.hill["y"]) == (name == "North")


def test_a_company_in_a_build_is_checked():
    arena, build = generate_arena(1), parts.load_catalog()["default_force"]
    entry = {**build["force"][0], "count": 1}
    def companies(catalog, *given):
        force = parts.check_force(catalog, arena, "a", {**build, "force": [{**entry, **more} for more in given]})
        return [m.get("company") for m in force.machines], [r["path"] for r in force.rejections]
    large = parts.load_catalog(companies=2)
    assert companies(large, {}, {"company": 2}, {"company": 3}, {"company": True}, {"company": "x"}) == (
        [1, 2, 1, 1, 1], [f"force[{i}].company" for i in (2, 3, 4)])
    assert companies(parts.load_catalog(), {}, {"company": 2}) == ([None, None], [])


def test_more_orders_for_more_companies():
    world = world_of("hunter", 3)
    uid = next(iter(world.machines))
    said = {"orders": [{"units": [uid], "action": "hold"}] * (3 * orders.MAX_ORDERS + 1), "plan": ""}
    assert [r["path"] for r in orders.check_orders(world, "a", said)[1]] == ["orders"]
    assert not orders.check_orders(world, "a", {**said, "orders": said["orders"][1:]})[1]


def test_the_reserve_waits_and_wakes():
    world = world_of("steady", 4)
    def ordered():
        view = sim.view_of(world, "a")
        said = Battalion("steady", 4).command(view)
        got, bad = orders.check_orders(world, "a", said)
        assert not bad
        return {view.companies[uid] for uid in got}
    assert ordered() == {1, 2, 3}
    mine = next(m for m in world.machines.values() if world.companies[m.id] == 4)
    foe = next(uid for uid in world.machines if uid.startswith("b"))
    world.known["a"][foe] = {"seen": True, "t": 0.0, "pos": [mine.pos[0] + 200, mine.pos[1], 0.0], "vel": [0.0, 0.0, 0.0], "status": "fighting", "by": [mine.id]}
    assert ordered() == {1, 2, 3, 4}


class Recorder:
    """Leads a company by giving the orders it was made with, and keeps what it was shown."""

    def __init__(self, *said):
        self.said, self.view, self.friends = said, None, None

    def command(self, view, friends=()):
        self.view, self.friends = view, friends
        return {"orders": copy.deepcopy(list(self.said)), "plan": "As told."}


def shown(world, side="a", *said):
    """What each company's commander is shown now, and the orders that come of it. ``said`` is what each of them orders."""
    leader = Battalion("hunter", world.catalog["companies"])
    leader.leaders = [Recorder(*said) for _ in leader.leaders]
    return leader.leaders, leader.command(sim.view_of(world, side))["orders"]


def see(world, x, y, uid=None):
    uid = uid or next(uid for uid in world.machines if uid.startswith("b"))
    world.known["a"][uid] = {"seen": True, "t": world.t, "pos": [x, y, 0.0], "vel": [0.0, 0.0, 0.0], "status": "fighting", "by": []}
    return uid


def put(world, company, x, y):
    """The company's machines and squads of side a stand about a place."""
    for uid, number in world.companies.items():
        if uid.startswith("a") and number == company:
            if uid in world.machines:
                world.machines[uid].pos[:2] = [x, y]
            else:
                for man in world.squads[uid].men:
                    man.x, man.y = x, y


def at(goal):
    return goal["x"], goal["y"]


def goals_of(world):
    return [recorder.view and at(recorder.view.arena.hill) for recorder in shown(world)[0]]


def test_when_a_company_beside_the_hill_turns_in():
    world = world_of("hunter", 2)
    (_, hill), (_, beside) = objectives(world.arena)[:2]
    world.tick = 100 * 60
    assert goals_of(world) == [at(hill), at(beside)]
    world.tick = 130 * 60                                   # nobody is there
    assert goals_of(world) == [at(hill), at(hill)]
    see(world, *at(beside))
    assert goals_of(world) == [at(hill), at(beside)]
    world.tick = 301 * 60                                   # it is late
    see(world, *at(beside))
    assert goals_of(world) == [at(hill), at(hill)]


def test_a_company_that_has_turned_in_stays_when_it_meets_an_enemy_at_the_hill():
    world = world_of("hunter", 2)
    hill = world.arena.hill
    world.tick = 150 * 60
    put(world, 2, hill["x"] - 40, hill["y"])
    see(world, hill["x"] + 60, hill["y"])
    assert goals_of(world) == [at(hill), at(hill)]


def test_both_turn_in_when_the_clock_of_the_enemy_runs():
    world = world_of("hunter", 3)
    goals = [goal for _, goal in objectives(world.arena)[:3]]
    world.tick = 60 * 60
    see(world, *at(goals[1]))
    world.hill = {"side": "b", "clock": 19.0}
    assert goals_of(world) == [at(goal) for goal in goals]
    world.hill = {"side": "b", "clock": 20.0}
    assert goals_of(world) == [at(goals[0])] * 3
    world.hill = {"side": "a", "clock": 30.0}
    assert goals_of(world) == [at(goal) for goal in goals]


def test_a_company_is_told_of_its_own_part_of_the_field():
    world = world_of("hunter", 3)
    goals = [goal for _, goal in objectives(world.arena)[:3]]
    foes = [uid for uid in world.machines if uid.startswith("b")][:2]
    for number, goal in enumerate(goals, 1):
        put(world, number, *at(goal))
    see(world, *at(goals[1]), foes[0])
    see(world, *at(goals[2]), foes[1])
    known = [set(recorder.view.known) for recorder in shown(world)[0]]
    assert known[1] == {foes[0]} and known[2] == {foes[1]}
    put(world, 3, *at(goals[1]))                            # who is near one of its own is its business too
    assert set(shown(world)[0][2].view.known) == set(foes)
    world.tick = 301 * 60
    for uid, goal in zip(foes, goals[1:]):
        see(world, *at(goal), uid)
    assert all(set(recorder.view.known) == set(foes) for recorder in shown(world)[0])


def test_who_has_the_ground_beside_the_hill():
    world = world_of("hunter", 2)
    beside, uid = objectives(world.arena)[1][1], None
    world.hill = {"side": "b", "clock": 5.0}
    def held():
        first, second = shown(world)[0]
        assert first.view.hill == world.hill and second.view.hill["clock"] == 0.0
        return second.view.hill["side"]
    assert held() is None
    uid = see(world, *at(beside))
    assert held() == "b"
    put(world, 2, *at(beside))
    assert held() is None
    del world.known["a"][uid]
    assert held() == "a"


def test_the_word_hill_means_the_objective_of_the_company():
    world = world_of("hunter", 2)
    said = shown(world, "a", {"units": ["a1"], "action": "move", "to": [500.0, -40.0], "face": "hill"})[1]
    assert [order["face"] for order in said] == [list(at(goal)) for _, goal in objectives(world.arena)[:2]]
    assert all(order["to"] == [500.0, 20.0] for order in said)


def test_a_field_work_is_for_one_company():
    catalog = parts.load_catalog(companies=2)
    arena = dig(generate_arena(3), catalog)
    world = sim.new_world(catalog, arena, {side: parts.check_force(catalog, arena, side, Battalion("steady", 2).build(catalog, arena, side))
                                           for side in SIDES}, 3)
    work, other = [w for w in arena.works if w["kind"] == "trench"][:2]
    first, second = shown(world, "a", {"units": ["a1"], "action": "cover", "to": [work["x"], work["y"]]})[0]
    assert work in first.view.arena.works and work not in second.view.arena.works and other in second.view.arena.works
    squad = next(s for s in world.squads.values() if s.side == "a" and world.companies[s.id] == 2)
    squad.mind["post"] = {"work": other["id"]}
    first, second = shown(world)[0]
    assert other not in first.view.arena.works and other in second.view.arena.works


def test_planes_keep_away_from_other_companies_too():
    world = world_of("hunter", 2, planes=True)
    plane = next(p for p in world.planes.values() if p.side == "a" and world.companies[p.id] == 1)
    plane.on = True
    foe = see(world, world.arena.hill["x"], world.arena.hill["y"])
    def strikes():
        said = Battalion("hunter", 2).command(sim.view_of(world, "a"))["orders"]
        return [order["target"] for order in said if plane.id in order["units"] and order["action"] == "strike"]
    assert strikes() == [foe]
    friend = next(m for m in world.machines.values() if m.side == "a" and world.companies[m.id] == 2)
    friend.pos[:2] = [world.arena.hill["x"] + 10, world.arena.hill["y"]]
    assert strikes() == []


def test_the_reserve_starts_behind_but_its_destroyers_see_the_hill():
    catalog, arena = parts.load_catalog(companies=4), generate_arena(3)
    for side, back in (("a", -1), ("b", 1)):
        built = Battalion("ambusher", 4).build(catalog, arena, side)["force"]
        first, last = ([entry for entry in built if entry["company"] == number] for number in (1, 4))
        moved = {entry["design"]: (other["at"][0] - entry["at"][0]) * back for entry, other in zip(first, last)}
        assert moved["Lurker"] == 0 and moved["Striker"] > 30


def test_rifles_beside_the_hill_look_for_guns_inside_the_field():
    for seed in range(1, 9):
        arena = generate_arena(seed)
        world = world_of("combined", 2, seed)
        view = sim.view_of(world, "a")
        for _, goal in objectives(arena)[1:3]:
            assert all(20 <= y <= arena.size - 20 for _, y in _likely(replace(view, arena=replace(arena, hill=goal))))


def test_orders_follow_from_the_view_alone_and_leave_it_as_it_is():
    world = world_of("ambusher+raider+combined", 3)
    view = sim.view_of(world, "b")
    before = copy.deepcopy(view)
    leader = Battalion("ambusher+raider+combined", 3)
    first = leader.command(view)
    assert view == before and first == leader.command(view) == Battalion("ambusher+raider+combined", 3).command(view)
    assert len(first["plan"]) <= parts.PLAN_MAX


def test_what_is_refused_leaves_no_run(tmp_path):
    model = {"a": {"kind": "ollama", "model": "x"}, "b": {"kind": "scripted", "strategy": "hunter"}}
    for specs, more, why in ((model, {}, "only scripted"), (scripted("hunter", "hunter"), {"field": "coast"}, "coast"),
                             (scripted("hunter", "marine"), {}, "unknown")):
        with pytest.raises(ValueError, match=why):
            runner.run_battle(tmp_path, "no", 1, specs, companies=2, **more)
    with pytest.raises(ValueError, match="1 to 4 companies"):
        runner.create_battle(tmp_path, "no", 1, scripted("hunter", "hunter"), runner.make_commanders(scripted("hunter", "hunter")), companies=5)
    fake = Recorder()
    fake.kind = "ollama"
    with pytest.raises(ValueError, match="only scripted"):
        runner.create_battle(tmp_path, "no", 1, model, {"a": fake, "b": Battalion("hunter", 2)}, companies=2)
    assert not list(tmp_path.iterdir())
    assert cli.main(["battle", "--seed", "1", "--a", "scripted:hunter+steady", "--b", "scripted:hunter", "--runs-dir", str(tmp_path)]) == 1


def test_a_larger_battle_from_the_command_line_to_the_viewer(tmp_path):
    """Played, taken up again from its files with the same result, and read by the viewer."""
    runs = tmp_path / "runs"
    assert cli.main(["battle", "--seed", "10", "--companies", "3", "--planes", "--rounds", "5", "--run-id", "whole", "--runs-dir", str(runs),
                     "--a", "scripted:hunter+raider+steady", "--b", "scripted:combined+ambusher"]) == 0
    whole = read_json(runs / "whole" / "run.json")
    assert whole["settings"]["companies"] == 3 and whole["status"] == "finished"
    rounds = [read_json(runner.round_path(runs / "whole", n + 1)) for n in range(whole["latest_turn"])]
    assert not any(data["orders"][side]["rejections"] for data in rounds for side in SIDES)

    shutil.copytree(runs / "whole", runs / "again")
    for n in range(3, whole["latest_turn"] + 1):
        runner.round_path(runs / "again", n).unlink()
    runner.atomic_write_json(runs / "again" / "run.json", {**whole, "status": "aborted", "outcome": None, "latest_turn": 2})
    specs = {nation["id"]: nation["leader"] for nation in whole["nations"]}
    runner.play_battle(runs / "again", runner.make_commanders(specs, companies=3))
    assert [read_json(runner.round_path(runs / "again", n + 1)) for n in range(len(rounds))] == rounds

    if NODE is None:
        pytest.skip("needs Node")
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_company_check.mjs"), str(tmp_path / "viewer"), str(runs / "whole")],
                          capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")
