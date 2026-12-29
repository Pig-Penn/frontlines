"""Mortar and machine gun teams in battle mode (docs/battle-teams-contracts.md, section 17)."""

import hashlib
import json
import math
from types import SimpleNamespace

import pytest

from frontlines.battle import briefing, crewed, foot, mortars, parts, physics, runner, sight, sim, smallarms, works
from frontlines.battle.model import ABANDONED, FIGHTING, Impact, Shell, munition
from frontlines.battle.orders import check_orders
from frontlines.model import rng_for
from frontlines.storage import read_json
from tests.test_battle_foot import MEN, QUIET, TANK, field, make_world
from tests.test_battle_works import work
from tools.battle import teams as tool

CATALOG = parts.load_catalog(teams=True)
KINDS = ("mortar", "heavy_mortar", "light_mg", "heavy_mg")
STAY = {"action": "hold", "fire": "free", "speed": "full"}


def team(kind):
    return {"name": kind, "hull": "squad", "weapon": kind}


def world_of(a, b=((MEN, 1000, 1000, 3.14),), made=(), catalog=CATALOG, **more):
    arena = field(**more)
    arena.works = list(made)
    return make_world(a, b, arena, catalog=catalog)


def play(world, rounds=1, until=None, **orders):
    """Rounds of 30 s; orders by unit for the first. No battle ends for want of fighting."""
    events, world.catalog = [], {**world.catalog, "end": {**world.catalog["end"], "quiet_s": 1e9, "stranded_s": 1e9}}
    for _ in range(rounds):
        given = {side: {uid: {**STAY, **order} for uid, order in orders.items() if uid[0] == side} for side in "ab"}
        events += sim.play_round(world, given).events
        orders = {}
        if until is not None and until(events):
            break
    return events


def of(events, kind, **what):
    return [e for e in events if e["type"] == kind and all(e.get(k) == v for k, v in what.items())]


def put_up(world, uid="a1"):
    """The weapon up where the team stands, without the wait."""
    squad = world.squads[uid]
    leader = crewed.TeamLeader(world, squad, None, [])
    leader.mid = squad.at()
    leader.post(squad.team["x"], squad.team["y"])
    squad.mind["done"] = True
    post = squad.mind["post"]
    squad.team.update(up=1.0, to=1, x=post["x"], y=post["y"], heading=post["heading"])
    for man, at in zip(squad.men, crewed.places(world, squad)):
        man.x, man.y = at
    return squad


# -- the switch --------------------------------------------------------------------

def test_without_the_switch_there_are_no_teams(tmp_path):
    plain = parts.battle_json(False, False, 1)
    assert "teams" not in plain and not set(KINDS) & set(plain["squads"]["weapons"]) and not set(KINDS) & set(plain["small_arms"])
    spec, bad = parts.make_squad(parts.load_catalog(), team("mortar"))
    assert spec is None and bad
    specs = {s: {"kind": "scripted", "strategy": "combined"} for s in "ab"}
    leaders = runner.make_commanders(specs)
    run = runner.create_battle(tmp_path, "x", 1, specs, leaders, 1)
    assert "teams" not in read_json(run / "run.json")["settings"]
    runner.play_battle(run, leaders)
    saved = read_json(run / "rounds" / "round_0001.json")
    assert saved["state"]["squads"] and all("team" not in s for s in saved["state"]["squads"]) and "teams" not in saved["men"]


def test_the_four_are_on_offer_with_the_switch():
    for kind in KINDS:
        spec, bad = parts.make_squad(CATALOG, team(kind))
        assert not bad and len(spec.kind["men"]) == 3 and spec.kind["crewed"] == kind
    assert not {"pen"} & set(CATALOG["small_arms"]["mortar"])       # or it would count as a rocket launcher


def test_places_are_those_that_are_drawn():
    """Where the men walk in the files is where viewer/battle/teams.js has them; at the weapon, see battle_crews_check.mjs."""
    text = (tool.ROOT / "viewer" / "battle" / "teams.js").read_text(encoding="utf-8")
    drawn = [json.loads(part.split("]")[0] + "]") for part in text.split("march: ")[1:7]]
    raw = parts.battle_json(False, False, 1, True)["small_arms"]
    for i, kinds in ((0, ("mortar", "heavy_mortar")), (3, ("light_mg", "heavy_mg"))):
        for kind in kinds:
            for a, b in zip(raw[kind]["march"], drawn[i:i + 3]):
                assert math.dist(a, b) < 0.3


# -- moving and putting up --------------------------------------------------------------

def test_a_team_walks_as_one_and_puts_up_where_it_was_sent():
    world = world_of([(team("heavy_mg"), 200, 500, 0.0)])
    squad = world.squads["a1"]
    gaps = []
    events = play(world, 3, a1={"action": "move", "to": [300.0, 500.0]}, until=lambda e: gaps.append(
        max(math.dist((p.x, p.y), (squad.team["x"], squad.team["y"])) for p in squad.men)))
    arrived, up = of(events, "arrived", unit="a1")[0], of(events, "team", unit="a1", state="up")[0]
    assert math.dist((squad.team["x"], squad.team["y"]), (300, 500)) < 45 and max(gaps) < 3.5
    assert up["t"] - arrived["t"] > CATALOG["small_arms"]["heavy_mg"]["up_s"]
    assert 25 < arrived["t"] < 80                                   # they do not run with it


@pytest.mark.parametrize("left, times", [(3, 1.0), (2, 1.5), (1, 2.5)])
def test_fewer_men_take_longer(left, times):
    world = world_of([(team("light_mg"), 200, 500, 0.0)])
    squad = world.squads["a1"]
    for man in squad.men[left:]:
        man.state = man.pose = "down"
    events = play(world, 1, a1={"action": "move", "to": [201.0, 500.0]})
    start = of(events, "arrived", unit="a1")[0]["t"]
    took = of(events, "team", unit="a1", state="up")[0]["t"] - start
    assert took == pytest.approx(5 * times, abs=1.6) and squad.status == FIGHTING


def test_it_packs_before_it_moves():
    world = world_of([(team("heavy_mortar"), 200, 500, 0.0)])
    squad = put_up(world)
    events = play(world, 2, a1={"action": "move", "to": [260.0, 500.0], "fire": "free"})
    packed = of(events, "team", unit="a1", state="packed")[0]
    assert packed["t"] == pytest.approx(CATALOG["small_arms"]["heavy_mortar"]["down_s"], abs=0.7)
    assert math.dist(packed["pos"][:2], (200, 500)) < 4 and squad.team["x"] > 230


def test_the_next_man_takes_the_weapon_and_the_last_loses_it():
    world = world_of([(team("mortar"), 200, 500, 0.0)])
    squad = put_up(world)
    foot.wound(world, squad, 0, True, "b1")
    assert foot.settle(world, squad, "b1") == [] and crewed.gunner(world, squad) is None
    events = play(world, 1, a1={})
    assert of(events, "takes", unit="a1")[0]["man"] == 2 and crewed.gunner(world, squad) is squad.men[1]
    foot.wound(world, squad, 1, True, "b1")
    assert foot.settle(world, squad, "b1") == []
    foot.wound(world, squad, 2, True, "b1")
    told = foot.settle(world, squad, "b1")
    assert squad.status == ABANDONED and [e["type"] for e in told] == ["status", "team"] and told[1]["state"] == "abandoned"


def test_two_mortars_do_not_stand_on_one_spot():
    world = world_of([(team("mortar"), 200, 500, 0.0), (team("mortar"), 200, 520, 0.0)])
    play(world, 4, a1={"action": "attack", "to": [600.0, 500.0]}, a2={"action": "attack", "to": [600.0, 500.0]})
    a, b = world.squads["a1"].team, world.squads["a2"].team
    assert a["up"] == b["up"] == 1 and math.dist((a["x"], a["y"]), (b["x"], b["y"])) > 11


def test_a_team_cannot_scout_and_stops_no_clock_while_packed():
    world = world_of([(team("mortar"), 500, 890, 0.0), (MEN, 200, 200, 0.0)])
    accepted, refused = check_orders(world, "a", {"orders": [{"units": ["a1", "a2"], "action": "scout", "to": [300, 300]}]})
    assert "a2" in accepted and "a1" not in accepted and "cannot scout" in refused[0]["reason"]
    assert sim._stopper(world, "b", None) is None
    put_up(world)
    assert sim._stopper(world, "b", None) == "a1"


# -- mortars ------------------------------------------------------------------------------

@pytest.mark.parametrize("kind, fars", [("mortar", (150, 250, 380)), ("heavy_mortar", (270, 400, 700))])
def test_a_bomb_comes_down_where_it_was_laid(kind, fars):
    world = world_of([(team(kind), 100, 500, 0.0)])
    gun = CATALOG["small_arms"][kind]
    for far in fars:
        start = [100.0, 500.0, gun["length"] + 0.1]
        angle, time = mortars.lay(world, gun, start, [100.0 + far, 500.0, 0.0])
        assert angle > math.pi / 4
        physics.launch(world, "a1", kind, start, [math.cos(angle), 0.0, math.sin(angle)], "he")
        found, ticks = [], 0
        while not found:
            found, ticks = physics.step(world, 1 / 60), ticks + 1
        hit = next(i for i in found if isinstance(i, Impact))
        assert hit.what == "ground" and abs(hit.pos[0] - 100 - far) < 0.5 and ticks / 60 == pytest.approx(time, abs=0.05)
    assert mortars.lay(world, gun, [0, 0, 0], [fars[0] * 0.5, 0, 0]) is None and mortars.lay(world, gun, [0, 0, 0], [900, 0, 0]) is None


def test_a_mortar_fires_at_what_a_friend_sees_and_corrects():
    world = world_of([(team("mortar"), 200, 500, 0.0), (TANK, 370, 500, 0.0)], [(MEN, 450, 500, 3.14)])
    squad = put_up(world)
    events, wrong = [], []
    for _ in range(3):
        events += play(world, 1, a1={}, b1=dict(QUIET), a2=dict(QUIET))
        wrong.append(squad.mind["lay"]["wrong"][0] if "lay" in squad.mind else None)
    shots = of(events, "shot", unit="a1")
    assert len(shots) == 30 - squad.team["rounds"] > 5 and all(s["ammo"] == "mortar" and s["man"] == 1 and s["flight"] > 8 for s in shots)
    seen = of(events, "spotted", unit="b1")[0]["t"]
    assert shots[0]["t"] >= seen + CATALOG["squads"]["crewed"]["call_s"] - 0.6       # somebody has to tell them
    assert wrong[2] is None or abs(wrong[2]) < abs(wrong[0]) or wrong[0] == 0
    assert world.squads["b1"].pinned or len(world.squads["b1"].up()) < 8


def test_it_leaves_alone_who_moves_and_whoever_is_close_to_its_own_men():
    world = world_of([(team("mortar"), 200, 500, 0.0), (MEN, 435, 500, 0.0)], [(MEN, 450, 500, 3.14)])
    squad = put_up(world)
    entry = {"seen": True, "t": 0.0, "pos": [450.0, 500.0, 0.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": ["a2"]}
    world.known["a"]["b1"] = entry
    tube = mortars._Tube(world, squad, rng_for(1, 1, "x"), [])
    tube.choose()
    assert "lay" not in squad.mind                                  # its own squad stands beside them
    for man in world.squads["a2"].men:
        man.x -= 150
    tube.choose()
    assert squad.mind["lay"]["at"] == "b1"
    entry["vel"] = [1.5, 0.0, 0.0]
    tube.choose()
    assert squad.mind["lay"]["idle"] == 0.0                         # not at who walks, but the range is kept a while


def test_too_near_for_the_tube_they_take_their_rifles():
    world = world_of([(team("mortar"), 500, 500, 0.0)], [(MEN, 560, 500, 3.14)])
    put_up(world)
    events = play(world, 1, a1={}, b1=dict(QUIET))
    assert not of(events, "shot", unit="a1") and of(events, "burst", unit="a1", **{"with": "rifles"})


def test_a_bomb_strikes_a_bunkers_roof_and_a_wall_does_not_save_who_is_behind_it():
    world = world_of([(team("heavy_mortar"), 100, 500, 0.0)], made=[work("bunker")])
    gun = CATALOG["small_arms"]["heavy_mortar"]
    for ahead in (-2.0, 0.0, 2.0):
        start = [100.0, 500.0, gun["length"] + 0.1]
        angle, _ = mortars.lay(world, gun, start, [500.0 + ahead, 500.0, 0.0])
        physics.launch(world, "a1", "heavy_mortar", start, [math.cos(angle), 0.0, math.sin(angle)], "he")
        found = []
        while not found:
            found = physics.step(world, 1 / 60)
        assert found[0].what == "work" and found[0].unit == "bunker1"
    assert works.struck(world, found[0], rng_for(1, 1, "x")) == [] and world.works["bunker1"] == [120 - gun["he"]["pen"] + 12]


def test_what_a_shell_of_a_mortar_is():
    shell = Shell(1, "a1", "he", "heavy_mortar", [0, 0, 0], [0, 0, -80], 0, 85)
    assert munition(CATALOG, shell) is CATALOG["small_arms"]["heavy_mortar"]


# -- machine guns ---------------------------------------------------------------------------

def test_a_machine_gun_fires_as_far_as_a_friend_sees():
    world = world_of([(team("heavy_mg"), 200, 500, 0.0), (TANK, 480, 540, 0.0)], [(MEN, 600, 500, 3.14)])
    squad = put_up(world)
    events = play(world, 1, a1={}, a2=dict(QUIET), b1=dict(QUIET))
    fire = of(events, "burst", unit="a1")
    assert fire and all(e["with"] == "mg" for e in fire) and not foot.sees(world, squad, "b1")
    assert of(events, "pinned", unit="b1") and squad.team["rounds"] > 5


def test_the_light_one_gets_hot():
    world = world_of([(team("light_mg"), 400, 500, 0.0)], [(MEN, 500, 500, 3.14)])
    put_up(world)
    world.squads["b1"].order, events = dict(QUIET), []
    for _ in range(25):                                             # at a target that lasts
        world.squads["b1"].stress = 0.0
        for man in world.squads["b1"].men:
            man.state, man.pose = "ok", "lie"
        events += smallarms.volley(world, rng_for(1, 1, "x"))
        for _ in range(10):
            events += crewed.think(world)
        world.tick += 60
        sight.update(world)
    hot, cool = of(events, "team", state="hot"), of(events, "team", state="cool")
    assert hot and cool and cool[0]["t"] - hot[0]["t"] == pytest.approx(8, abs=1.2)
    assert not [e for e in of(events, "burst", unit="a1") if hot[0]["t"] + 0.2 < e["t"] < cool[0]["t"] - 0.2]


def test_it_is_brought_round_before_it_fires_to_the_side():
    world = world_of([(team("heavy_mg"), 400, 500, 0.0)], [(MEN, 400, 600, -1.57)])
    squad = put_up(world)
    squad.team["heading"] = squad.mind["post"]["heading"] = 0.0
    events = play(world, 1, a1={}, b1=dict(QUIET))
    first = of(events, "burst", unit="a1")[0]["t"]
    assert first > CATALOG["small_arms"]["heavy_mg"]["shift_s"] and abs(squad.team["heading"] - math.pi / 2) < 0.4


def test_who_lies_beside_its_target_is_frightened_too():
    stress = {}
    for beside in (4, 60):
        world = world_of([(team("heavy_mg"), 400, 500, 0.0), (TANK, 380, 400, 0.0)], [(MEN, 520, 500, 3.14), (MEN, 530, 500 + beside, 3.14)])
        put_up(world)
        world.squads["a1"].order = {**STAY, "target": "b1"}
        play(world, 1, a1={"action": "attack", "target": "b1"}, b1=dict(QUIET), b2=dict(QUIET))
        stress[beside] = world.squads["b2"].stress
        assert len(world.squads["b2"].up()) >= 6
    assert stress[4] > stress[60]


# -- in works ----------------------------------------------------------------------------------

@pytest.mark.parametrize("kind, place", [("heavy_mg", "trench"), ("heavy_mg", "bunker"), ("light_mg", "trench"), ("mortar", "trench")])
def test_a_team_takes_up_a_work(kind, place):
    world = world_of([(team(kind), 470, 500, 0.0)], made=[work(place, count=1)])
    squad = world.squads["a1"]
    play(world, 3, a1={"action": "move", "to": [500.0, 500.0], "face": [800.0, 500.0]})
    assert squad.team["up"] == 1 and squad.mind["seat"]["work"] == f"{place}1"
    assert all(works.inside(world, man.x, man.y) is not None for man in squad.men)


def test_a_machine_gun_does_not_stand_behind_sandbags():
    world = world_of([(team("heavy_mg"), 470, 500, 0.0)], made=[work("wall", count=1)])
    squad = world.squads["a1"]
    events = play(world, 5, a1={"action": "move", "to": [498.0, 500.0], "face": [800.0, 500.0]})
    assert len(of(events, "team")) == 1                             # nor does it pack and try again
    wall = works.lie(world).works["wall1"][0]
    assert squad.team["up"] == 1 and wall.away(squad.team["x"], squad.team["y"]) >= 5


def test_a_mortar_does_not_go_into_a_bunker():
    world = world_of([(team("mortar"), 470, 500, 0.0)], made=[work("bunker", count=1)])
    squad = world.squads["a1"]
    play(world, 3, a1={"action": "move", "to": [500.0, 500.0], "face": [800.0, 500.0]})
    assert squad.team["up"] == 1 and all(works.inside(world, man.x, man.y) is None for man in squad.men)


def at_the_weapon(squad):
    return max(math.dist((man.x, man.y), (squad.team["x"], squad.team["y"])) for man in squad.up()) < 3


@pytest.mark.parametrize("kind", KINDS)
def test_the_men_stay_with_the_weapon_when_the_order_changes(kind):
    """On the way to a trench they are sent elsewhere; or they are up near it and then told to hold."""
    trench = [work("trench", count=1)]
    world = world_of([(team(kind), 400, 500, 0.0)], made=trench)
    play(world, 1, a1={"action": "move", "to": [500.0, 500.0]})
    play(world, 5, a1={"action": "move", "to": [380.0, 420.0]})
    assert world.squads["a1"].team["up"] == 1 and at_the_weapon(world.squads["a1"])
    world = world_of([(team(kind), 480, 500, 0.0)], made=[])
    put_up(world)
    world.arena.works = trench
    world.works = world_of([(team(kind), 480, 500, 0.0)], made=trench).works
    play(world, 4, a1={"action": "hold"})
    assert world.squads["a1"].team["up"] == 1 and at_the_weapon(world.squads["a1"])


@pytest.mark.parametrize("kind", KINDS)
def test_the_same_order_again_does_not_make_it_pack(kind):
    world = world_of([(team(kind), 200, 500, 0.0)])
    put_up(world)
    events = []
    for k in range(4):
        events += play(world, 1, a1={"action": "hold", "face": [900.0, 500.0 + k]})
    assert not of(events, "team")


@pytest.mark.parametrize("kind", KINDS)
def test_sent_to_where_it_stands_it_does_not_pack(kind):
    """Nor when its place was chosen some way from where it had been sent, and there are better ones near."""
    world = world_of([(team(kind), 200, 500, 0.0)], made=[work("trench", 512.0, 500.0, count=1)])
    squad, events = put_up(world), []
    for k in range(4):
        events += play(world, 1, a1={"action": "move", "to": [round(squad.team["x"] + k, 1), round(squad.team["y"], 1)], "face": [900.0, 500.0 + k]})
    assert not of(events, "team") and squad.team["up"] == 1


def test_the_same_order_again_leaves_a_gun_at_whom_it_met():
    world = world_of([(team("light_mg"), 200, 500, 0.0)])
    squad = put_up(world)
    squad.order = {**STAY, "action": "move", "to": [600.0, 500.0]}
    squad.mind.pop("done")
    squad.mind["meets"] = world.t
    foot.new_order(squad, dict(squad.order), world)
    assert "meets" in squad.mind and "post" in squad.mind


# -- what is not allowed --------------------------------------------------------------------------

def fires(world, uid="a1", rounds=1, **order):
    """Whether its weapon fires at who lies still, with the weapon up from the start."""
    put_up(world, uid)
    world.squads[uid].team["heading"] = 0.0
    quiet = {u: dict(QUIET) for u in world.squads if u != uid}
    events = play(world, rounds, **{uid: order}, **quiet)
    return [e for e in events if e.get("unit") == uid and (e["type"] == "shot" or e["type"] == "burst" and e["with"] == "mg")]


@pytest.mark.parametrize("kind, far", [("mortar", 250), ("light_mg", 120)])
def test_it_holds_its_fire_when_told(kind, far):
    foe = [(MEN, 200 + far, 500, 3.14)]
    friend = (TANK, 100 + far, 520, 0.0)
    assert fires(world_of([(team(kind), 200, 500, 0.0), friend], foe))
    assert not fires(world_of([(team(kind), 200, 500, 0.0), friend], foe), fire="hold")


def test_a_house_or_a_friend_in_the_line_stops_a_machine_gun():
    here, foe = (team("light_mg"), 400, 500, 0.0), [(MEN, 540, 500, 3.14)]
    friend = (TANK, 540, 400, 1.57)                                 # who sees them for it
    assert fires(world_of([here, friend], foe))
    assert not fires(world_of([here, friend], foe, houses=[(470, 500)]))
    shots, squad = [], (MEN, 430, 500, 0.0)
    world = world_of([here, friend, squad], foe)
    for man in world.squads["a3"].men:
        man.y = 500 + (man.y - 500) / 10                            # all of them in the line
    put_up(world)
    sight.update(world)
    world.squads["a1"].order = dict(STAY)
    shots += smallarms.volley(world, rng_for(1, 1, "x"))
    assert not of(shots, "burst", unit="a1")


def test_a_house_close_before_the_tube_stops_a_mortar():
    world = world_of([(team("heavy_mortar"), 200, 500, 0.0)], [(MEN, 500, 500, 3.14)], houses=[(212, 500)])
    squad = put_up(world)
    squad.team.update(x=200.0, y=500.0)
    tube = mortars._Tube(world, squad, rng_for(1, 1, "x"), [])
    tube.start = [200.0, 500.0, 1.0]
    assert not tube.rises([500.0, 500.0, 0.0], math.radians(46))
    assert tube.rises([200.0, 800.0, 0.0], math.radians(46))


@pytest.mark.parametrize("radius", [30, 70])
def test_a_mortar_goes_out_of_a_wood_however_large(radius):
    world = world_of([(team("mortar"), 200, 500, 0.0)], woods=[(260, 500, radius)])
    squad = world.squads["a1"]
    play(world, 5, a1={"action": "move", "to": [260.0, 500.0]})
    assert squad.team["up"] == 1 and not world.arena.in_wood(squad.team["x"], squad.team["y"])


@pytest.mark.parametrize("kind, near, far", [("mortar", 200, 260), ("light_mg", 60, 90)])
def test_the_one_named_comes_first(kind, near, far):
    for name, x in (("b1", near), ("b2", far)):
        world = world_of([(team(kind), 200, 500, 0.0), (TANK, 180 + near, 570, 0.0)], [(MEN, 200 + near, 500, 3.14), (MEN, 200 + far, 510, 3.14)])
        put_up(world)
        events = play(world, 1, a1={"action": "attack", "target": name}, a2=dict(QUIET), b1=dict(QUIET), b2=dict(QUIET))
        bursts = of(events, "burst", unit="a1", **{"with": "mg"})
        assert (bursts[0] if bursts else world.squads["a1"].mind["lay"])["at"] == name


def test_a_light_mortar_does_not_wait_for_men_in_a_bunker():
    """Its bombs do nothing to them, so it fires at others, even when ordered."""
    world = world_of([(team("mortar"), 250, 500, 0.0), (TANK, 440, 580, 0.0)], [(MEN, 500, 500, 3.14), (MEN, 500, 580, 3.14)], made=[work("bunker", heading=3.14)])
    put_up(world)
    for man in world.squads["b1"].men:
        man.x, man.y = 500.0, 500.0
    events = play(world, 2, a1={"action": "attack", "target": "b1"}, a2=dict(QUIET), b1=dict(QUIET), b2=dict(QUIET))
    assert of(events, "shot", unit="a1") and world.squads["a1"].mind["lay"]["at"] == "b2"


def came_down(number):
    shell = Shell(id=number, by="a1", ammo="he", pos=[460.0, 500.0, 0.0], vel=[10.0, 0.0, -50.0], gun="mortar", muzzle=62.0)
    return Impact(shell, shell.pos, shell.vel, "ground")


def test_a_few_steps_do_not_cost_the_range():
    world = world_of([(team("mortar"), 200, 500, 0.0)], [(MEN, 450, 500, 3.14)])
    squad = put_up(world)
    entry = {"seen": True, "t": 0.0, "pos": [450.0, 500.0, 0.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": ["a1"]}
    world.known["a"]["b1"] = entry
    tube = mortars._Tube(world, squad, rng_for(1, 1, "x"), [])
    tube.choose()
    first = dict(squad.mind["lay"])
    entry["vel"] = [3.0, 0.0, 0.0]
    tube.choose()
    entry.update(vel=[0.0, 0.0, 0.0], pos=[460.0, 500.0, 0.0])
    tube.choose()
    assert squad.mind["lay"] == first                               # ten metres
    squad.mind["bombs"] = {"7": first["n"], "8": first["n"]}
    mortars.corrects(world, came_down(7))
    assert squad.mind["lay"]["wrong"] == [share / 2 for share in first["wrong"]] and first["wrong"][0]
    entry["pos"] = [480.0, 500.0, 0.0]
    tube.choose()
    again = dict(squad.mind["lay"])
    assert again["n"] != first["n"]                                 # thirty: a new range
    mortars.corrects(world, came_down(8))
    assert squad.mind["lay"]["wrong"] == again["wrong"]             # that one was laid before


def test_it_cools_while_it_is_carried():
    world = world_of([(team("light_mg"), 400, 500, 0.0)])
    squad = world.squads["a1"]
    squad.team["hot"] = 9.0
    play(world, 1, a1={"action": "move", "to": [600.0, 500.0]})
    assert squad.team["up"] == 0 and squad.team["hot"] == 0


def test_a_machine_gun_that_meets_the_enemy_puts_up_there():
    world = world_of([(team("light_mg"), 400, 500, 0.0)], [(MEN, 560, 500, 3.14)])
    events = play(world, 2, a1={"action": "move", "to": [900.0, 500.0]}, b1=dict(QUIET))
    assert of(events, "team", state="up") and of(events, "burst", unit="a1", **{"with": "mg"})
    assert 440 < world.squads["a1"].team["x"] < 520


def test_it_stops_for_who_it_can_hit_and_not_twice_in_a_few_steps():
    def met(turned=False, **mind):
        world = world_of([(team("light_mg"), 400, 500, 0.0)], [(MEN, 480, 500, 3.14)])
        squad, entry = world.squads["a1"], {"seen": True, "t": 0.0, "pos": [480.0, 500.0, 0.0], "vel": [0.0, 0.0, 0.0], "status": FIGHTING, "by": ["a1"]}
        world.known["a"]["b1"], squad.order = entry, {**STAY, "action": "move", "to": [900.0, 500.0]}
        leader = crewed.TeamLeader(world, squad, None, [])
        leader.mid = squad.at()
        leader.march((900.0, 500.0), "move")
        squad.mind.update(mind)
        if turned:
            leader.serves = lambda uid: False                       # seen, but nothing to be done from here
        return leader.meets()
    assert met() and not met(turned=True) and not met(met=-5.0) and met(met=-20.0)


def test_a_team_does_not_go_by_boat():
    catalog = parts.load_catalog(sea=True, teams=True)
    boat = SimpleNamespace(hull=catalog["hulls"]["landing_craft"])
    assert parts._carried(catalog, parts.make_squad(catalog, MEN)[0], boat)
    assert not any(parts._carried(catalog, parts.make_squad(catalog, team(kind))[0], boat) for kind in KINDS)


# -- files ---------------------------------------------------------------------------------------

def files(run):
    return {str(p.relative_to(run)): p.read_bytes() for p in sorted(run.rglob("*.json")) if p.name != "run.json"}


def test_the_same_again_when_taken_up_and_on_every_machine(tmp_path):
    """The battle of tools/battle/teams.py, whole and cut after every second round, with bombs in the air. The fingerprint is as
    in test_battle_runner.py: put the new one here after a change that is meant."""
    class Stop(Exception):
        pass

    made = {s: tool._force(s) for s in "ab"}

    def leaders():
        return {"a": tool.Teams("combined", made), "b": tool.Teams("steady", made)}

    specs = {s: {"kind": "scripted", "strategy": leaders()[s].style} for s in "ab"}
    for name in ("whole", "cut"):
        runner.create_battle(tmp_path, name, 42, specs, leaders(), 6, teams=True)
    runner.play_battle(tmp_path / "whole", leaders())

    def stop(data):
        if data["round"] % 2 == 0 and data["round"] < 6:
            raise Stop

    commanders = leaders()
    for _ in range(3):
        try:
            runner.play_battle(tmp_path / "cut", commanders, stop)
        except Stop:
            pass
    whole = files(tmp_path / "whole")
    assert files(tmp_path / "cut") == whole
    told = [json.loads(data) for name, data in whole.items() if "round_" in name]
    assert any(shell["gun"] in ("mortar", "heavy_mortar") for data in told for shell in data["state"]["shells"])
    teams = told[0]["men"]["teams"]
    assert len(teams["poses"]) == len(told[0]["men"]["poses"]) and all(len(p) == 5 * len(teams["ids"]) for p in teams["poses"])
    digest = hashlib.sha256()
    for name in sorted(whole):
        if "parts" not in name:
            digest.update(whole[name])
    assert digest.hexdigest() == "ac830875029a5cee812c5a0b2bca6e100cc2411127cd9581682c4dff88033678"


def test_a_model_commander_would_be_told_something(tmp_path):
    """What AI commanders are told about teams comes later; until then their briefing must at least be written."""
    world = world_of([(team("mortar"), 200, 500, 0.0), (TANK, 200, 600, 0.0)], [(team("light_mg"), 400, 500, 3.14)])
    world.arena.places.append({"name": "Mill", "x": 300.0, "y": 300.0})
    play(world, 1)
    view = sim.view_of(world, "a", None)
    assert "wrong" not in view.squads[0].mind.get("lay", {})
    assert isinstance(briefing.orders_text(view), str)

