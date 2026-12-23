"""What crews do about infantry with rockets (docs/battle-infantry-contracts.md 12.11, "What machines do about
them"). The squads here hold their fire: these are the crews' decisions, not the rockets."""

import json
import math
import random

import pytest

from frontlines.battle import crew, foot, rockets, route, sight, sim
from frontlines.battle.model import FIGHTING, Shell
from test_battle_foot import CATALOG, GUN, MEN, TANK, field, make_world
from test_battle_foot import know as remember
from test_battle_smallarms import CAR, of, order, tell
from test_battle_smallarms import catalog as quick

# The scenes are laid out for these distances. battle.json has others: those are for tuning, these are for the rules.
CHASE = {**CATALOG["small_arms"]["chase"], "rockets": 135.0, "fear": 120.0, "dread": 5.0, "forget_s": 120.0}
FEAR = CHASE["fear"]
ROCKETS = {"name": "Rockets", "hull": "squad", "weapon": "rockets"}
AFAR = (GUN, 1000, 20, math.pi)                 # an enemy that keeps the battle going


def catalog(*args):
    cat = quick(*args)
    cat["small_arms"]["chase"] = dict(CHASE)
    return cat


def know(world, side, uid):
    remember(world, side, uid)
    if uid in world.squads:
        world.known[side][uid]["weapon"] = world.unit_spec(uid).weapon


def quiet(world):
    """Side b holds its fire."""
    for unit in [*world.machines.values(), *world.squads.values()]:
        if unit.side == "b":
            tell(world, unit.id, "hold", fire="hold")
    return world


def scene(*b, tank=(200, 500, 0.0), arena=None, seconds=1, far=False, design=TANK):
    return quiet(make_world([(design, *tank)], [*b, AFAR], arena, catalog=catalog(seconds, far)))


def think(world, uid="a1"):
    """The crew of one machine, as it is about to work."""
    m = world.machines[uid]
    return crew._Crew(world, m, crew._standing(world, m.side), random.Random(1), [], rockets.spots(world, m.side))


def gap(world, uid, m="a1"):
    x, y = world.unit(uid).at() if uid in world.squads else world.machines[uid].pos[:2]
    return math.hypot(world.machines[m].pos[0] - x, world.machines[m].pos[1] - y)


def play(world, seconds, watch=lambda: None):
    events = []
    for _ in range(seconds):
        events += sim.play_round(world, {}).events
        watch()
    return events


# -- gunners -----------------------------------------------------------------------------

@pytest.mark.parametrize("squad, far, first", [
    (ROCKETS, 100, "men"), (ROCKETS, FEAR + 25, "aim"), (MEN, 100, "aim")], ids=["near", "far", "rifles"])
def test_rockets_near_by_come_before_a_machine(squad, far, first):
    world = scene((squad, 500 + far, 500, math.pi), (TANK, 700, 600, math.pi), tank=(500, 500, 0.0), far=True)
    sight.update(world)
    one = think(world)
    one.look(True, 1.0)
    assert first in world.machines["a1"].mind and not {"men", "aim"} <= set(world.machines["a1"].mind)
    if first == "men":
        assert world.machines["a1"].mind["men"]["at"] == "b1"
        tell(world, "a1", "attack", target="b2")                # not even the tank it was sent for
        think(world).look(True, 1.0)
        assert world.machines["a1"].mind["men"]["at"] == "b1"


def test_only_rockets_within_reach_are_worth_it():
    """Riflemen beside them, or the squad it was sent for, are not."""
    world = scene((MEN, 600, 500, math.pi), (TANK, 700, 600, math.pi), (ROCKETS, 590, 440, math.pi),
                  tank=(500, 500, 0.0), far=True)
    sight.update(world)
    tell(world, "a1", "attack", target="b1")
    m = world.machines["a1"]
    think(world).look(True, 1.0)
    assert m.mind["men"]["at"] == "b3"
    world.known["a"]["b3"]["by"] = []                           # they are gone from sight, and were never fired at
    m.mind.pop("men")
    think(world).look(True, 1.0)
    assert m.mind["aim"]["at"] == "b2"


def test_a_machine_comes_before_a_place_where_rockets_were():
    world = scene((ROCKETS, 600, 500, math.pi), (TANK, 700, 600, math.pi), tank=(500, 500, 0.0), far=True)
    sight.update(world)
    mind, known = world.machines["a1"].mind, world.known["a"]

    def after(seconds):
        world.tick += int(60 * seconds)
        think(world).look(True, 1.0)
        return mind["men"]["at"] if "men" in mind else mind["aim"]["at"]

    assert after(0) == "b1"
    known["b1"]["by"] = []
    assert after(CATALOG["small_arms"]["keep_s"] - 1) == "b1"   # they may be about to fire
    assert after(2) == "b2" and "men" not in mind
    fly_by(world, "a1", "b1", -1.0, 0.0)
    assert after(1) == "b1"                                     # and here they do
    assert after(CATALOG["small_arms"]["keep_s"]) == "b2"
    known["b2"]["by"] = []                                      # no machine any more: their place again
    mind.pop("rocket")
    assert after(1) == "b1" and mind["men"]["clear"] and "later" not in mind
    assert after(1) == "b1"
    world.tick += 60 * int(CHASE["search_s"])                   # for as long as without the machine
    think(world).look(True, 1.0)
    assert "men" not in mind and "later" not in mind


@pytest.mark.parametrize("squad", [ROCKETS, MEN], ids=["rockets", "rifles"])
def test_nobody_knows_that_a_squad_out_of_sight_has_given_up(squad):
    world = scene((squad, 600, 500, math.pi), tank=(380, 500, 0.0), arena=field(woods=[(640, 500, 35)]))
    know(world, "a", "b1")
    m, foe = world.machines["a1"], world.squads["b1"]
    m.loaded = "he"                                             # at that distance it is for shells
    tell(world, "a1", "hold")
    world.known["a"]["b1"]["by"] = ["a1"]
    think(world).look(True, 1.0)
    world.known["a"]["b1"]["by"] = []
    foe.status = "abandoned"
    men, events = [(man.x, man.y, man.state) for man in foe.men], []
    for _ in range(int(CATALOG["small_arms"]["keep_s"]) - 2):
        events += play(world, 1)
        assert m.mind["men"]["at"] == "b1"
    assert of(events, "shot", unit="a1") and not of(events, "burst", unit="a1") and not of(events, "man")
    assert [(man.x, man.y, man.state) for man in foe.men] == men and foe.status == "abandoned"
    world.known["a"]["b1"]["status"] = "abandoned"              # somebody has a look
    think(world).look(False, 1.0)
    assert "men" not in m.mind and think(world).choose_men(None) is None


def test_beaten_squads_are_not_feared():
    world = scene((ROCKETS, 580, 500, math.pi), tank=(500, 500, 0.0))
    know(world, "a", "b1")
    world.squads["b1"].status = "abandoned"
    assert [spot[0] for spot in rockets.spots(world, "a")] == ["b1"] and think(world).feared(500, 500)     # who knows?
    for status in ("abandoned", "destroyed"):
        world.known["a"]["b1"]["status"] = status
        assert rockets.spots(world, "a") == [] and think(world).feared(500, 500) is None
    tell(world, "a1", "hold")
    assert not of(play(world, 5), "falls_back")


def test_a_crew_fires_at_where_others_saw_the_rocket_come_from():
    world = scene((ROCKETS, 600, 500, math.pi), tank=(500, 500, 0.0), far=True)
    sight.update(world)
    world.known["a"]["b1"]["by"] = ["a2"]
    assert think(world).choose_men(None) is None
    fly_by(world, "a1", "b1", -1.0, 0.0)
    assert think(world).choose_men(None)["clear"]


def test_fire_at_where_they_were_does_less_to_those_who_are_gone():
    for squad in (ROCKETS, MEN):
        world = scene((squad, 600, 500, math.pi), tank=(450, 500, 0.0), far=True)
        sight.update(world)
        one = think(world)
        assert one.about("b1") == 1.0
        for man in world.squads["b1"].men:
            man.y += 45
        assert one.about("b1") == (pytest.approx(1 / 9) if squad is ROCKETS else 1.0)


def test_fire_goes_on_at_where_they_were_when_they_have_moved_and_until_they_are_forgotten():
    world = scene((ROCKETS, 600, 500, math.pi), tank=(450, 500, 0.0), far=True)
    sight.update(world)
    m, men = world.machines["a1"], think(world).choose_men(None)
    world.known["a"]["b1"]["by"] = []
    for man in world.squads["b1"].men:
        man.y += 45
    assert think(world).choose_men(men)["clear"]                # nobody has told the crew
    tell(world, "a1", "attack", target="b1")
    m.mind["hunt"] = {"x": 600.0, "y": 500.0, "tried": [math.pi, 0.0], "goal": [450.0, 500.0]}
    world.tick += int(60 * (CHASE["forget_s"] - 1))
    assert think(world).choose_men(men)["clear"]                # sent for them, and on its way round them
    world.tick += 120
    assert think(world).choose_men(men) is None
    m.mind["hunt"]["t"] = world.t                               # but a while from every place it gets to
    assert think(world).choose_men(men)["clear"]


def test_the_front_goes_to_whoever_struck_before_rockets():
    world = scene((ROCKETS, 500, 580, 0.0), tank=(500, 500, 0.0))
    know(world, "a", "b1")
    m = world.machines["a1"]
    m.hit_at, m.hit_from = world.t, [-1.0, 0.0, 0.0]
    assert abs(think(world).threat()) == pytest.approx(math.pi, abs=0.1)


def test_the_front_goes_to_rockets_before_an_enemy_remembered():
    for squad in (ROCKETS, MEN):
        world = scene((squad, 500, 580, 0.0), (TANK, 900, 500, 0.0), tank=(500, 500, 0.0))
        know(world, "a", "b1")
        know(world, "a", "b2")
        assert think(world).threat() == pytest.approx(math.pi / 2 if squad is ROCKETS else 0.0, abs=0.1)


def test_a_round_is_not_changed_for_rockets_that_the_machine_gun_reaches():
    arena = field(woods=[(600, 500, 20)])
    for far, loaded, want in ((100, "ap", "mg"), (100, "he", "he"), (150, "ap", "he")):
        world = scene((ROCKETS, 600, 500, math.pi), tank=(600 - far, 500, 0.0), arena=arena, far=True)
        world.machines["a1"].loaded = loaded
        sight.update(world)
        assert think(world).choose_men(None)["with"] == want


def test_fire_goes_on_longer_at_where_rockets_were():
    for squad, seconds in ((ROCKETS, CHASE["search_s"]), (MEN, CATALOG["small_arms"]["keep_s"])):
        world = scene((squad, 600, 500, math.pi), tank=(450, 500, 0.0), far=True)
        sight.update(world)
        men = think(world).choose_men(None)
        world.known["a"]["b1"]["by"] = []
        world.tick += int(60 * (seconds - 1))
        assert think(world).choose_men(men)["clear"]
        world.tick += 120
        assert think(world).choose_men(men) is None


# -- going after them ----------------------------------------------------------------------

def test_a_tank_sent_at_rockets_stays_out_of_their_reach_and_tries_their_other_sides():
    """In the wood nobody sees them from there: it fires at where they were."""
    world = scene((ROCKETS, 600, 500, math.pi), tank=(400, 500, 0.0), arena=field(woods=[(600, 500, 30)]))
    world.catalog["small_arms"]["harm"]["each"] = 0.0           # and nobody is hit
    world.catalog["small_arms"]["burst"]["odds"] = 0.0
    know(world, "a", "b1")
    tell(world, "a1", "attack", target="b1")
    m, gaps, bearings, under_way = world.machines["a1"], [], {}, []

    def watch():
        gaps.append(gap(world, "b1"))
        if "hunt" in m.mind and len(m.mind["hunt"]["tried"]) == 2 and not m.mind.get("nav", {}).get("done"):
            under_way.append(round(world.t))
        if m.mind.get("nav", {}).get("done"):
            hunt = m.mind["hunt"]
            bearings[len(hunt["tried"])] = math.atan2(m.pos[1] - 500, m.pos[0] - 600)
            stood[len(hunt["tried"])] = stood.get(len(hunt["tried"]), 0) + 1

    stood = {}
    events = play(world, 175, watch)
    assert min(gaps) > 112 and of(events, "burst", unit="a1", at="b1")
    assert len([e for e in of(events, "burst", unit="a1") if round(e["t"]) in under_way[3:]]) > 5      # on the way too
    assert sorted(bearings) == [1, 2, 3, 4]                     # the first side and three more
    assert all(abs(math.remainder(bearings[i] - bearings[j], 2 * math.pi)) > 0.6 for i in bearings for j in range(1, i))
    assert all(stood[i] >= CHASE["search_s"] - 1 for i in (1, 2, 3))
    here = list(m.pos[:2])
    play(world, 25)
    assert math.dist(here, m.pos[:2]) < 1 and world.squads["b1"].status == FIGHTING     # there it stays


def test_a_tank_that_sees_the_rockets_stands_and_fires_at_them():
    world = scene((ROCKETS, 700, 500, math.pi), tank=(400, 500, 0.0), far=True)
    world.catalog["small_arms"]["harm"]["each"] = world.catalog["small_arms"]["burst"]["odds"] = 0.0
    tell(world, "a1", "attack", target="b1")
    gaps = []
    events = play(world, 60, lambda: gaps.append(gap(world, "b1")))
    assert FEAR < min(gaps) and gaps[-1] == pytest.approx(gaps[-30], abs=2) and gaps[-1] < 1.1 * CHASE["rockets"] + 1
    assert len(of(events, "burst", unit="a1", at="b1")) > 30 and len(world.machines["a1"].mind["hunt"]["tried"]) == 1


def test_it_does_not_change_its_side_while_it_sees_them():
    world = scene((ROCKETS, 600, 500, math.pi), tank=(450, 500, 0.0), far=True)
    know(world, "a", "b1")
    tell(world, "a1", "attack", target="b1")
    m = world.machines["a1"]
    think(world).quarry()
    m.mind["nav"] = {"goal": m.mind["hunt"]["goal"], "route": [], "t": 0.0, "tries": 0, "bad": [], "done": True}
    m.mind["men"] = {"at": "b1", "clear": True}
    for by, stays in ((["a1"], True), ([], False)):
        world.known["a"]["b1"]["by"] = by
        assert think(world).quarry() is None
        world.tick += int(60 * CHASE["search_s"] + 30)
        assert (think(world).quarry() is None) == stays
    m.mind["nav"]["done"] = True                                # and does not stay long where it can do nothing
    m.mind.pop("men")
    assert think(world).quarry() is None
    world.tick += int(60 * CATALOG["crew"]["patience"] + 30)
    assert think(world).quarry() == "b1"


def test_the_places_to_fire_from():
    """Not in a wood, not where other rockets reach, and with a free line to them."""
    def goal(arena=None, *others):
        world = scene((ROCKETS, 600, 500, math.pi), *others, tank=(350, 500, 0.0), arena=arena)
        for uid in world.squads:
            know(world, "a", uid)
        tell(world, "a1", "attack", target="b1")
        think(world).quarry()
        hunt = world.machines["a1"].mind["hunt"]
        walled = len(world.arena.houses) > 1
        assert think(world).other_side("b1", dict(hunt, tried=list(hunt["tried"]))) != walled
        return hunt["goal"]

    x, y = 600 - CHASE["rockets"], 500
    assert goal() == pytest.approx([x, y], abs=1.0)
    assert math.dist(goal(field(woods=[(x, y, 25)])), (x, y)) >= 25 + CHASE["wood"]
    assert math.dist(goal(None, (ROCKETS, x - 60, y, 0.0)), (x - 60, y)) >= FEAR - 1
    assert math.dist(goal(field(houses=[(570, 500)])), (x, y)) > 40
    assert math.dist(goal(field(houses=[(570, 500), (570, 480), (570, 520), (600, 530), (600, 470), (630, 500), (630, 480),
                                        (630, 520), (585, 530), (585, 470), (615, 530), (615, 470)])), (x, y)) < 1


def test_where_an_attacker_stops_for_them():
    world = scene((ROCKETS, 600, 500, math.pi), tank=(455, 500, 0.0), far=True)
    sight.update(world)
    tell(world, "a1", "attack", target="b1")
    think(world).quarry()
    m = world.machines["a1"]

    def stops(x):
        m.pos[0] = float(x)
        return think(world).halt_for_men({"at": "b1", "clear": True, "far": 600.0 - x})
    assert stops(600 - CHASE["rockets"]) and not stops(600 - 1.2 * CHASE["rockets"])
    assert not stops(600 - FEAR + 10)                           # too near: back
    world.known["a"]["b1"]["by"] = []
    assert not stops(600 - CHASE["rockets"])                    # on the way to where it may see them


def test_an_open_car_keeps_further_off_and_rifles_are_hunted_as_before():
    world = scene((ROCKETS, 700, 500, math.pi), (MEN, 700, 200, math.pi), design=CAR)
    know(world, "a", "b1")
    know(world, "a", "b2")
    tell(world, "a1", "attack", target="b1")
    assert think(world).quarry() == "b1"
    goal = think(world).close_in("b1")
    assert math.dist(goal, world.squads["b1"].at()) >= CHASE["stop"] - 0.1
    tell(world, "a1", "attack", target="b2")
    assert "hunt" not in world.machines["a1"].mind
    think(world).quarry()
    assert "hunt" not in world.machines["a1"].mind


def test_riflemen_are_not_followed_to_where_rockets_reach():
    for squad in (ROCKETS, MEN):
        world = scene((MEN, 600, 500, math.pi), (squad, 640, 540, math.pi))
        for uid in ("b1", "b2"):
            know(world, "a", uid)
        tell(world, "a1", "attack", target="b1")
        m = world.machines["a1"]
        m.mind["nearer"] = 3
        goal = think(world).stand_off("b1")
        assert (math.dist(goal, world.squads["b2"].at()) >= FEAR) == (squad is ROCKETS)
        m.pos[0] = 540.0                                        # and does not stop for them there
        men = {"at": "b1", "clear": True, "far": 60.0}
        m.mind.pop("nearer")
        assert think(world).halt_for_men(men) == (squad is MEN)


# -- routes ----------------------------------------------------------------------------------

def inside(points, spot, reach=FEAR):
    return sum(math.dist(a, b) * route.within([spot], reach, *a, *b) for a, b in zip(points, points[1:]))


def test_the_share_of_a_line_that_is_feared():
    assert route.within([(50.0, 0.0)], 10.0, 0, 0, 100, 0) == pytest.approx(0.2)
    assert route.within([(50.0, 0.0), (55.0, 0.0)], 10.0, 0, 0, 100, 0) == pytest.approx(0.25)     # once, not twice
    assert route.within([(50.0, 0.0), (0.0, 0.0)], 10.0, 0, 0, 100, 0) == pytest.approx(0.3)
    assert route.within([(50.0, 11.0), (-11.0, 0.0)], 10.0, 0, 0, 100, 0) == 0.0
    assert route.within([(3.0, 0.0)], 10.0, 0, 0, 0, 0) == 1.0


@pytest.mark.parametrize("wheels", [False, True])
def test_a_way_goes_round_rockets_if_that_is_not_much_longer(wheels):
    world = scene()
    start, goal, spot = (200.0, 500.0), (800.0, 500.0), (500.0, 480.0)
    way = [start, *route.find(world, start, goal, (), wheels, [spot])]
    assert way[-1] == [800.0, 500.0] and inside(way, spot) < 10
    assert 600 < sum(math.dist(a, b) for a, b in zip(way, way[1:])) < 720
    assert route.find(world, start, goal, (), wheels) == [[800.0, 500.0]]       # and the grid is as it was
    # nor through the edge of it, where a straight drive looks nearly as short
    edge = [start, *route.find(world, start, goal, (), wheels, [(500.0, 605.0)])]
    assert inside(edge, (500.0, 605.0)) < 10
    # a place among them is still reached, by the way that is shortest there
    way = [start, *route.find(world, start, spot, (), wheels, [spot])]
    assert way[-1] == list(spot) and inside(way, spot) < 1.1 * FEAR
    wall = [(500.0, 60.0 + 180 * i) for i in range(6)]          # no way round: through
    assert route.find(world, start, goal, (), wheels, wall)[-1] == [800.0, 500.0]


def test_a_route_is_planned_again_once_when_rockets_become_known_beside_it(monkeypatch):
    world = scene((ROCKETS, 500, 510, math.pi), (ROCKETS, 500, 900, math.pi))
    tell(world, "a1", "move", to=[800.0, 500.0])
    real, plans, gaps = route.find, [], []
    monkeypatch.setattr(route, "find", lambda *a: plans.append(a[-1]) or real(*a))
    play(world, 3)
    assert len(plans) == 1
    know(world, "a", "b2")                                      # far from the way
    play(world, 3)
    assert len(plans) == 1
    know(world, "a", "b1")
    events = play(world, 60, lambda: gaps.append(gap(world, "b1")))
    assert len(plans) == 2 and min(gaps) > FEAR - 8 and of(events, "arrived", unit="a1")


def test_a_tank_drives_past_riflemen_as_before():
    world = scene((MEN, 500, 510, math.pi))
    know(world, "a", "b1")
    tell(world, "a1", "move", to=[800.0, 500.0])
    play(world, 1)
    nav = world.machines["a1"].mind["nav"]
    assert nav["route"] == [[800.0, 500.0]] and "feared" not in nav


# -- places a crew chooses itself -----------------------------------------------------------------

def test_no_place_near_rockets_is_chosen_when_there_is_another():
    woods = [(500, 500, 30), (475, 716, 30)]
    chosen = {}
    for spot in (None, (500, 500)):
        world = scene((ROCKETS, *(spot or (900, 900)), 0.0), (TANK, 900, 500, math.pi), tank=(420, 560, 0.0),
                      arena=field(woods=woods))
        if spot:                                                # seen too long ago to look out for, but feared
            know(world, "a", "b1")
        world.tick += 60 * int(CHASE["forget_s"] - 5)
        know(world, "a", "b2")
        one = think(world)
        tell(world, "a1", "attack", target="b2")
        chosen[spot] = {"cover": one.cover([470.0, 500.0]), "hideaway": one.hideaway()}
        world.machines["a1"].hit_from = [1.0, 0.0, 0.0]
        chosen[spot]["shelter"] = one.shelter()
    near = {name for name, at in chosen[None].items() if math.dist(at, (500, 500)) < FEAR}
    assert {"cover", "shelter"} <= near                         # so there is something to change
    assert all(math.dist(at, (500, 500)) >= FEAR for at in chosen[(500, 500)].values())
    for spot in ((900, 900), (475, 716)):                       # the best wood to watch from
        world = scene((ROCKETS, *spot, 0.0), (TANK, 900, 500, math.pi), tank=(420, 560, 0.0), arena=field(woods=woods))
        know(world, "a", "b1")
        world.tick += 60 * int(CHASE["forget_s"] - 5)
        know(world, "a", "b2")
        assert (math.dist(think(world).vantage([600.0, 500.0]), (475, 716)) < 30) == (spot == (900, 900))


def test_the_other_flank_is_taken_when_rockets_lie_at_this_one():
    thick = {**TANK, "name": "Thick", "armour": {"hull": {"front": 90, "side": 25, "rear": 15},
                                                 "turret": {"front": 90, "side": 25, "rear": 15}}}
    sides = {}
    for squad in (MEN, ROCKETS):
        world = scene((thick, 700, 500, math.pi), (squad, 700, 380, math.pi), tank=(400, 460, 0.0))
        know(world, "a", "b1")
        world.known["a"]["b1"]["by"] = ["a1"]
        know(world, "a", "b2")
        tell(world, "a1", "attack", target="b1")
        sides[squad["name"]] = think(world).close_in("b1")[1]
    assert sides["Men"] < 500 < sides["Rockets"]


def test_a_spot_the_crew_had_chosen_is_given_up_when_rockets_turn_up_at_it():
    world = scene((ROCKETS, 500, 500, 0.0), (TANK, 900, 500, math.pi), tank=(300, 500, 0.0),
                  arena=field(woods=[(500, 500, 30)]))
    know(world, "a", "b2")
    tell(world, "a1", "cover", to=[470.0, 500.0])
    play(world, 2)
    nav = world.machines["a1"].mind["nav"]
    assert math.dist(nav["goal"], (500, 500)) < FEAR
    know(world, "a", "b1")
    play(world, 1)
    assert math.dist(world.machines["a1"].mind["nav"]["goal"], (500, 500)) >= FEAR
    tell(world, "a1", "move", to=[470.0, 500.0])                # but an order is an order
    play(world, 1)
    assert world.machines["a1"].mind["nav"]["goal"] == [470.0, 500.0]


# -- standing near them ----------------------------------------------------------------------------

def fly_by(world, uid, by, dx, dy):
    """A rocket that passes this machine on its way."""
    m = world.machines[uid]
    world.shells.append(Shell(99, by, "rocket", "rocket", [m.pos[0] - 5 * dx, m.pos[1] - 5 * dy, m.pos[2] + 1],
                              [100.0 * dx, 100.0 * dy, 0.0], 100.0))
    crew._passing(world)
    world.shells.clear()


def test_a_tank_does_not_stand_about_within_reach_of_rockets():
    for squad in (ROCKETS, MEN):
        world = scene((squad, 580, 500, math.pi), tank=(500, 500, 0.0), arena=field(woods=[(610, 500, 40)]))
        know(world, "a", "b1")
        tell(world, "a1", "hold")
        gears = []
        events = play(world, 25, lambda: gears.append(world.machines["a1"].drive))
        if squad is MEN:
            assert not of(events, "falls_back") and gap(world, "b1") < 90
            continue
        assert len(of(events, "falls_back", unit="a1")) == 1 and gap(world, "b1") > FEAR and min(gears) < 0
        assert abs(math.remainder(crew.atan2(*crew.axes(world.machines["a1"].rot)[0][1::-1]), 2 * math.pi)) < 0.6


def test_the_edge_of_their_reach_is_far_enough():
    """Who came to a stop a little short of the ground it chose does not set out again."""
    for inside, leaves in ((0.5, False), (1.5, True)):
        far = FEAR - inside * CATALOG["crew"]["arrive"]
        world = scene((ROCKETS, 500 + far, 500, math.pi), tank=(500, 500, 0.0))
        know(world, "a", "b1")
        tell(world, "a1", "hold", fire="hold")
        assert think(world).exposed() is leaves


def test_a_scout_leaves_its_post_when_rockets_turn_up_beside_it():
    for squad in (ROCKETS, MEN):
        world = scene((squad, 580, 500, math.pi), tank=(500, 500, 0.0), arena=field(woods=[(610, 500, 40)]))
        tell(world, "a1", "scout", to=[500.0, 700.0])
        m = world.machines["a1"]
        m.mind["nav"] = {"goal": [500.0, 500.0], "route": [], "t": 0.0, "tries": 0, "bad": [], "done": True}
        assert not of(play(world, 2), "backs_off")
        know(world, "a", "b1")
        assert bool(of(play(world, 1), "backs_off", unit="a1")) == (squad is ROCKETS)


def test_a_tank_that_can_fire_at_them_holds_its_place():
    world = scene((ROCKETS, 600, 500, math.pi), tank=(500, 500, 0.0), far=True)
    world.catalog["small_arms"]["harm"]["each"] = 0.0
    tell(world, "a1", "hold")
    events = play(world, 25)
    assert not of(events, "falls_back", unit="a1") and len(of(events, "burst", unit="a1", at="b1")) > 20
    tell(world, "a1", "hold", fire="hold")                      # or may not
    assert of(play(world, 5), "falls_back", unit="a1")


def test_a_tank_with_a_machine_to_fire_at_stays():
    for foe in (True, False):
        world = scene((ROCKETS, 500, 590, 0.0), tank=(500, 500, 0.0), arena=field(woods=[(500, 610, 40)]))
        know(world, "a", "b1")
        tell(world, "a1", "hold")
        m = world.machines["a1"]
        if foe:
            m.mind["aim"] = {"at": "b2", "part": "hull", "odds": 0.5, "clear": True, "kind": "ap", "since": 0.0}
        assert think(world).exposed() != foe
        aim = {"at": "b2", "part": "hull", "odds": 0.0, "clear": foe, "kind": "ap", "since": 0.0}
        m.mind.update(away=[500.0, 380.0], aim=aim)
        think(world).move()                                     # nor does it turn round for one it cannot hit
        assert (m.mind.get("away") == [500.0, 380.0]) != foe


def test_an_attacker_who_left_does_not_go_back_for_an_enemy_he_does_not_see():
    world = scene((ROCKETS, 500, 590, 0.0), (TANK, 500, 900, 0.0), tank=(500, 500, 0.0),
                  arena=field(woods=[(500, 610, 40), (500, 760, 60)]))
    know(world, "a", "b1")
    know(world, "a", "b2")
    world.known["a"]["b2"]["pos"][1] = 510.0
    tell(world, "a1", "attack", target="b2")
    events = play(world, 60)
    assert len(of(events, "falls_back", unit="a1")) == 1 and gap(world, "b1") > FEAR


def test_an_attacker_falls_back_before_he_goes_on_at_rockets_that_others_see():
    world = quiet(make_world([(TANK, 200, 500, 0.0), (GUN, 415, 500, math.pi)],
                             [(ROCKETS, 335, 500, math.pi), (ROCKETS, 200, 800, -1.5), AFAR], catalog=catalog(1, False)))
    tell(world, "a1", "attack", target="b1", fire="hold")
    tell(world, "a2", "hold", fire="hold")
    play(world, 8)
    assert world.known["a"]["b1"]["by"] and world.machines["a1"].mind["nav"]["done"]
    know(world, "a", "b2")
    world.known["a"]["b2"]["pos"][1] = 585.0
    events = play(world, 25)
    x, y = world.machines["a1"].pos[:2]
    assert len(of(events, "falls_back", unit="a1")) == 1 and not of(events, "arrived", unit="a1")
    assert math.dist((x, y), (200, 585)) > FEAR
    play(world, 35)                                             # then it is after them again
    assert "away" not in world.machines["a1"].mind and len(world.machines["a1"].mind["hunt"]["tried"]) > 1


@pytest.mark.parametrize("target", [ROCKETS, MEN, TANK], ids=["rockets", "rifles", "tank"])
def test_no_target_calls_it_back_while_rockets_reach_it(target):
    for y in (580, 500 + FEAR + 5):
        world = scene((ROCKETS, 500, y, 0.0), (target, 640, 500, math.pi), tank=(500, 500, 0.0))
        know(world, "a", "b1")
        know(world, "a", "b2")
        world.known["a"]["b2"].update(by=["a2"], seen=True)
        tell(world, "a1", "attack", target="b2")
        m = world.machines["a1"]
        m.mind.update(away=[500.0, 440.0], hunt={"x": 640.0, "y": 500.0, "tried": [math.pi], "goal": [500.0, 500.0]},
                      nav={"goal": [500.0, 440.0], "route": [[500.0, 440.0]], "t": 0.0, "tries": 0, "bad": [],
                           "feared": {"b1": [500.0, y]}})
        think(world).move()
        assert ("away" in m.mind) == (y == 580 or target is ROCKETS)


@pytest.mark.parametrize("action", ["hold", "attack"])
def test_a_spot_to_fall_back_to_is_changed_when_rockets_turn_up_there(action):
    world = scene((ROCKETS, 500, 290, 0.0), (TANK, 700, 500, math.pi), tank=(500, 500, 0.0))
    know(world, "a", "b1")
    know(world, "a", "b2")
    world.known["a"]["b2"].update(by=["a2"], seen=True)
    tell(world, "a1", action, **({"target": "b2"} if action == "attack" else {}))
    mind = world.machines["a1"].mind
    mind.update(away=[500.0, 380.0], nav={"goal": [500.0, 380.0], "route": [[500.0, 380.0]], "t": 0.0,
                                          "tries": 0, "bad": []})
    one = think(world)
    one.warned()
    assert "nav" in mind and math.dist(mind["away"], (500, 290)) > FEAR
    one.move()                                                  # it stays out of reach, or goes after the tank
    assert mind["nav"]["goal"] == ([500.0, 500.0] if action == "hold" else [700.0, 500.0])


def test_small_arms_do_not_send_it_to_and_fro():
    world = scene((MEN, 300, 500, 0.0), (ROCKETS, 300, 300, 0.0), tank=(500, 500, 0.0))
    know(world, "a", "b2")
    tell(world, "a1", "hold")
    m, falls = world.machines["a1"], []
    for _ in range(int(CATALOG["crew"]["bear_s"])):
        m.hit_at, m.hit_from = world.t, [-1.0, 0.0, 0.0]
        falls += of(play(world, 1), "falls_back", unit="a1")
    assert len(falls) == 1


def test_it_looks_for_a_better_place_only_now_and_then(monkeypatch):
    world = scene((ROCKETS, 500, 590, 0.0), tank=(500, 500, 0.0), arena=field(woods=[(500, 610, 40)]))
    know(world, "a", "b1")
    tell(world, "a1", "hold")
    asked = []
    monkeypatch.setattr(crew._Crew, "clear_out", lambda self: asked.append(self.t))
    play(world, int(CHASE["search_s"]) + 5)
    assert len(asked) == 2 and asked[1] - asked[0] >= CHASE["search_s"] - 0.01
    fly_by(world, "a1", "b1", 0.0, -1.0)
    play(world, 1)
    assert len(asked) == 3


def test_one_rocket_from_nobody_knows_where_is_enough_to_leave():
    world = scene((ROCKETS, 500, 590, 0.0), tank=(500, 500, 0.0), arena=field(woods=[(500, 610, 40)]))
    tell(world, "a1", "hold")
    assert not of(play(world, 3), "falls_back")
    fly_by(world, "a1", "b1", 0.0, -1.0)
    assert "b1" not in world.known["a"]
    fly_by(world, "a1", "a1", 0.0, 1.0)                         # one of its own side's is nothing to it
    events = play(world, 20)
    assert of(events, "falls_back", unit="a1") and world.machines["a1"].pos[1] < 460 and gap(world, "b1") > FEAR
    assert "rocket" not in world.machines["b2"].mind
    play(world, int(CHASE["search_s"]) - 15)
    assert "rocket" not in world.machines["a1"].mind                        # forgotten again


def test_a_tank_on_its_way_takes_another_one_after_a_rocket():
    world = scene((ROCKETS, 420, 460, 0.0))
    tell(world, "a1", "attack", to=[800.0, 500.0])
    play(world, 15)
    x = world.machines["a1"].pos[0]
    assert 260 < x < 400 and world.machines["a1"].mind["nav"]["route"] == [[800.0, 500.0]]
    fly_by(world, "a1", "b1", -1.0, 0.0)
    events = play(world, 1)
    nav = world.machines["a1"].mind["nav"]
    assert nav["goal"] == [800.0, 500.0] and len(nav["route"]) > 1 and not of(events, "falls_back")


def test_who_holds_the_hill_stays_on_it():
    hill = (500.0, 500.0)
    for y in (550, 590, 620):
        world = scene((ROCKETS, 500, y, 0.0), tank=(500, 520, 0.0), arena=field(hill=hill))
        know(world, "a", "b1")
        tell(world, "a1", "move", to=[500.0, 520.0], fire="hold")
        away = []
        play(world, 40, lambda: away.append(math.dist(world.machines["a1"].pos[:2], hill)))
        assert max(away) < 60 and gap(world, "b1") > y - 520 + 15               # further from them, but on the hill
    # a house hides it there
    world = scene((ROCKETS, 500, 610, 0.0), tank=(500, 520, 0.0), arena=field(hill=hill, houses=[(500, 560)]))
    know(world, "a", "b1")
    tell(world, "a1", "hold")
    play(world, int(CHASE["search_s"]) - 15)
    assert math.dist(world.machines["a1"].pos[:2], (500, 520)) < 1


# -- the whole ----------------------------------------------------------------------------------------

def test_the_notes_are_plain_and_there_only_with_rockets():
    new = {"rocket", "fled", "hunt", "later"}
    for squad in (ROCKETS, MEN):
        def begin():
            world = scene((squad, 600, 500, math.pi), tank=(400, 520, 0.0), arena=field(woods=[(600, 500, 30)]), seconds=8)
            know(world, "a", "b1")
            tell(world, "a1", "attack", target="b1")
            return world

        whole, broken, seen = begin(), begin(), set()
        for i in range(5):
            if i == 3:
                for world in (whole, broken):
                    fly_by(world, "a1", "b1", -1.0, 0.0) if squad is ROCKETS else None
            one, two = sim.play_round(whole, {}), sim.play_round(broken, {})
            assert (one.events, one.frames) == (two.events, two.frames)
            state = json.loads(json.dumps(broken.to_dict()))
            assert state == json.loads(json.dumps(whole.to_dict()))
            broken.load_state(state)
            broken.physics = {}
            seen |= {note for m in state["machines"] for note in m["mind"]}
            seen |= {"feared" for m in state["machines"] if "feared" in m["mind"].get("nav", {})}
        assert seen & {*new, "feared"} == ({"hunt", "rocket", "feared"} if squad is ROCKETS else set())
    m = whole.machines["a1"]
    m.mind.update(hunt={}, fled=1.0)
    crew.new_order(m, {"action": "hold", "fire": "free", "speed": "full"})
    assert not new & set(m.mind)
