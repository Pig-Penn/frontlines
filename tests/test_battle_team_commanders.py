"""The scripted commanders with mortar and machine gun teams (docs/battle-teams-contracts.md 17.5, docs/battle-teams-plan.md section 5)."""

from __future__ import annotations

import math

import pytest

from frontlines.battle import parts, runner, sim
from frontlines.battle.admirals import commander
from frontlines.battle.arena import generate_arena
from frontlines.battle.coast import generate_coast
from frontlines.battle.commanders import CREWS, STYLES, TEAMS, ScriptedCommander
from frontlines.battle.companies import Battalion
from frontlines.battle.crewed import throws
from frontlines.battle.digging import dig
from frontlines.battle.model import ABANDONED, FIGHTING
from frontlines.battle.orders import check_orders

CATALOG = parts.load_catalog(teams=True)
WITH = [style for style in STYLES if TEAMS.get(style)]


def field(seed: int, catalog: dict = CATALOG):
    arena = generate_arena(seed)
    dig(arena, catalog)
    return arena


def beach(seed: int, catalog: dict):
    arena = generate_coast(seed)
    dig(arena, catalog)
    return arena


def start(seed: int, a: str, b: str):
    arena = field(seed)
    forces = {s: parts.check_force(CATALOG, arena, s, ScriptedCommander(n).build(CATALOG, arena, s)) for s, n in (("a", a), ("b", b))}
    return sim.new_world(CATALOG, arena, forces, seed)


def orders(world, side: str, style: str) -> dict:
    said = ScriptedCommander(style).command(sim.view_of(world, side))
    accepted, refused = check_orders(world, side, said)
    assert refused == []
    return accepted


def team_of(world, side: str):
    return next(s for s in world.squads.values() if s.side == side and s.team is not None)


@pytest.mark.parametrize("planes", (False, True))
@pytest.mark.parametrize("style", STYLES)
def test_a_force_with_a_team_is_one_that_may_be_had(style, planes):
    catalog, plain = parts.load_catalog(teams=True, planes=planes), parts.load_catalog(planes=planes)
    coast = parts.load_catalog(teams=True, planes=planes, sea=True)
    for seed in range(1, 4):
        arena, shore = field(seed, catalog), beach(seed, coast)
        for side in "ab":
            commander_ = ScriptedCommander(style)
            force = parts.check_force(catalog, arena, side, commander_.build(catalog, arena, side))
            assert force.rejections == []
            weapons = [spec.weapon for spec in force.squad_specs.values() if spec.weapon in CREWS.values()]
            if not planes:
                assert weapons == ([CREWS[TEAMS[style]["team"]]] if TEAMS.get(style) else [])
            assert not any(d.get("weapon") in CREWS.values() for d in commander_.build(plain, arena, side)["designs"])
            assert parts.check_force(coast, shore, side, commander(style).build(coast, shore, side)).rejections == []
            commander_.brings = None
            assert commander_.build(catalog, arena, side) == commander_.build(plain, arena, side)


@pytest.mark.parametrize("style", WITH)
def test_a_commander_orders_its_team_and_remembers_nothing(style):
    world = start(3, style, "combined")
    for _ in range(5):
        given = {side: orders(world, side, name) for side, name in (("a", style), ("b", "combined"))}
        team = team_of(world, "a")
        assert given["a"] == orders(world, "a", style)
        assert team.status != FIGHTING or given["a"][team.id]["action"] in ("move", "attack", "retreat")
        places = [tuple(o["to"]) for uid, o in given["a"].items() if uid in world.squads and "to" in o]
        works = [p for p in places if any((w["x"], w["y"]) == p for w in world.arena.works)]
        assert len(works) == len(set(works)), "two squads are sent into one work"
        sim.play_round(world, given)


@pytest.mark.parametrize("style", WITH)
def test_a_team_goes_home_when_nobody_is_left_who_could_stop_a_tank(style):
    world = start(3, style, "hunter")
    team = team_of(world, "a")
    for unit in (*world.machines.values(), *world.squads.values()):
        if unit.side == "a" and unit is not team:
            unit.status = ABANDONED
    if style != "combined":                     # who gives up as soon as his last rocket is gone
        assert orders(world, "a", style)[team.id]["action"] != "retreat"
    tank = world.machines["b1"]
    world.known["a"]["b1"] = {"seen": True, "t": world.t, "pos": list(tank.pos), "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": [team.id]}
    assert orders(world, "a", style)[team.id]["action"] == "retreat"


def known(world, side: str, uid: str, x: float, y: float) -> None:
    world.known[side][uid] = {"seen": True, "t": world.t, "pos": [x, y, world.arena.height(x, y)], "vel": [0.0, 0.0, 0.0], "status": FIGHTING,
                              "by": [], "men": 8, "weapon": "rifles"}


def test_a_mortar_moves_only_for_enemies_out_of_its_reach():
    style = next(style for style in WITH if "ortar" in TEAMS[style]["team"])
    world = start(3, style, "hunter")
    team, foe = team_of(world, "a"), next(s for s in world.squads.values() if s.side == "b")
    first = orders(world, "a", style)
    sim.play_round(world, {"a": first, "b": {}})
    world.tick *= 4
    near_far = throws(CATALOG, CATALOG["small_arms"][CREWS[TEAMS[style]["team"]]])
    x, y = team.at()
    world.known["a"] = {}
    known(world, "a", foe.id, x + sum(near_far) / 2, y)
    stays = orders(world, "a", style)[team.id]
    assert {key: stays[key] for key in ("action", "to", "face")} == {key: first[team.id][key] for key in ("action", "to", "face")}
    known(world, "a", foe.id, x + near_far[1] + 60, y)
    assert orders(world, "a", style)[team.id]["action"] == "attack"


def test_a_mortar_that_went_home_comes_back():
    style = next(style for style in WITH if "ortar" in TEAMS[style]["team"])
    world = start(3, style, "hunter")
    team = team_of(world, "a")
    post = orders(world, "a", style)[team.id]["to"]
    team.order, team.mind = {"action": "retreat", "fire": "free", "speed": "full"}, {"done": True}
    again = orders(world, "a", style)[team.id]
    assert again["action"] == "move" and again["to"] == post


@pytest.mark.parametrize("a, b", (("hunter", "ambusher"), ("steady", "combined"), ("combined", "ambusher")))
def test_teams_do_not_pack_to_stay_where_they_are(a, b):
    """A team that packed and did not fall back is up again somewhere else."""
    world, at, back = start(1, a, b), {}, set()
    while world.outcome is None and world.round < 9:
        events = sim.play_round(world, {side: orders(world, side, style) for side, style in (("a", a), ("b", b))}).events
        for e in events:
            uid = e.get("unit")
            if e["type"] == "falls_back":
                back.add(uid)
            elif e["type"] == "team" and e["state"] == "packed":
                at[uid] = e["pos"]
            elif e["type"] == "team" and e["state"] == "up" and uid in at:
                assert uid in back or math.dist(e["pos"], at[uid]) > 9, uid
                back.discard(uid)


def test_every_company_has_its_mortar_in_the_start_zone():
    leaders = {side: Battalion("combined", 3) for side in "ab"}
    catalog = parts.load_catalog(teams=True, companies=3)
    for seed in range(82001, 82013):
        arena = field(seed, catalog)
        for side, leader in leaders.items():
            assert parts.check_force(catalog, arena, side, leader.build(catalog, arena, side)).rejections == []


def test_larger_battles_and_a_coast_have_teams_too(tmp_path):
    for name, more, made in (("large", {"companies": 2}, lambda s: Battalion("ambusher+combined", 2)), ("coast", {"field": "coast"}, lambda s: commander(s))):
        styles = {"a": "ambusher", "b": "combined"}
        leaders = {side: made(style) for side, style in styles.items()}
        run = runner.create_battle(tmp_path, name, 7, {s: {"kind": "scripted", "strategy": n} for s, n in styles.items()}, leaders, 3, teams=True, **more)
        forces = runner.read_json(run / "forces.json")
        assert all(forces[side]["rejections"] == [] for side in "ab")
        assert any("crewed" in spec["kind"] for side in "ab" for spec in forces[side]["squad_specs"].values())
        assert runner.play_battle(run, leaders)["latest_turn"] == 3
        for n in range(1, 4):
            assert not any(said["rejections"] for said in runner.read_json(runner.round_path(run, n))["orders"].values())


def test_a_team_under_a_task_stays_where_its_weapon_reaches_from():
    from frontlines.battle.companies import _kept
    world = start(3, "combined", "hunter")
    view, team = sim.view_of(world, "a"), team_of(world, "a")
    away = {"units": [team.id], "action": "move", "to": [view.arena.hill["x"] - 200.0, view.arena.hill["y"]]}
    assert _kept(view, view.arena.hill, 150.0, "combined", [away]) == [away]
    assert _kept(view, view.arena.hill, 150.0, "combined", [{"units": [team.id], "action": "retreat"}]) == [{"units": [team.id], "action": "hold"}]
