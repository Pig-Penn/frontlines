"""Rifles, machine guns and shells among men (docs/battle-infantry-contracts.md 12.5)."""

import copy
import json
import math
import random

import pytest

from frontlines.battle import crew, foot, parts, sight, sim, smallarms
from frontlines.battle.maths import axes, to_world
from frontlines.battle.model import ABANDONED, FIGHTING, Impact, Shell, World
from frontlines.model import rng_for
from test_battle_foot import CATALOG, GUN, MEN, TANK, field, know, make_world, order, run

ARMS = CATALOG["small_arms"]
CAR = {"name": "Car", "hull": "scout_car", "turret": "open", "gun": "20", "armour": {},
       "engine": parts.fitting_engines(CATALOG, CATALOG["hulls"]["scout_car"])[0],
       "tracks": parts.fitting_tracks(CATALOG, CATALOG["hulls"]["scout_car"])[0]}
FACES = {"front": 0.0, "side": math.pi / 2, "rear": math.pi}


def catalog(seconds=60, far=False):
    """Rounds of any length, and if ``far`` squads that are seen from a long way off."""
    cat = copy.deepcopy(CATALOG)
    cat["end"].update(round_s=seconds, quiet_s=1e9, rounds=1000)
    if far:
        cat["squads"]["sight"]["size"] = 2.0
    return cat


def tell(world, uid, action, **more):
    new = {"action": action, "fire": "free", "speed": "full", **more}
    (foot if uid in world.squads else crew).new_order(world.unit(uid), new)


def of(events, kind, **want):
    return [e for e in events if e["type"] == kind and all(e.get(k) == v for k, v in want.items())]


def beside(design, far, angle, seed=1, seconds=60, **more):
    """A squad that lies ``far`` metres from a machine, ``angle`` from its front."""
    way = math.pi + angle
    world = make_world([(MEN, 700 + far * math.cos(way), 500 + far * math.sin(way), angle)],
                       [(design, 700, 500, math.pi)], seed=seed, catalog=catalog(seconds), **more)
    order(world, "a1", "hold", face=[700.0, 500.0])
    return world


def shoot(world, seconds, rng=None):
    """Only the small arms, with everybody where he is."""
    rng, events = rng or random.Random(5), []
    for _ in range(seconds):
        sight.update(world)
        events += smallarms.volley(world, rng)
        world.tick += 60
    return events


# -- against machines --------------------------------------------------------------------

@pytest.mark.parametrize("face", FACES)
def test_a_shield_stops_what_comes_from_the_front(face):
    hurt = ducked = out = 0
    for seed in range(8):
        world = beside(GUN, 100, FACES[face], seed)
        events = sim.play_round(world, {}).events
        gun = world.machines["b1"]
        assert of(events, "burst", unit="a1", at="b1")
        ducked += bool(of(events, "duck", unit="b1", state="on", by="a1"))
        hurt += any(state != "ok" for state in gun.crew.values())
        out += gun.status == ABANDONED
        parts_ = of(events, "part", unit="b1")                       # those by nobody are men changing seats
        assert all(e["part"] in gun.crew for e in parts_)
        assert all(e["by"] == "a1" for e in of(events, "status", unit="b1") + parts_[:1])
    assert ducked == 8
    assert (hurt, out) == (0, 0) if face == "front" else out >= 6


def test_a_crew_ducks_less_from_afar():
    share = {}
    for far in (100, 250):
        world, count, rng = beside(GUN, far, 0.0), 0, random.Random(1)
        know(world, "a", "b1")
        world.squads["a1"].mind["aim"] = {"at": "b1", "seen": 1000.0}
        for _ in range(60):
            shoot(world, 1, rng)
            count += smallarms.ducks(world, world.machines["b1"])
        share[far] = count / 60
    assert share[100] > 0.9 and 0.2 < share[250] < 0.8


def test_the_walls_of_an_open_turret_hide_most_of_a_man():
    lost = {}
    for design in (GUN, CAR):
        hits = 0
        for seed in range(40):
            world = beside(design, 80, math.pi / 2, seed)
            hits += len(of(shoot(world, 10, random.Random(seed)), "part"))
        lost[design["name"]] = hits
    assert 0 < lost["Car"] < lost["Gun"]


def test_rifles_do_nothing_to_a_closed_tank():
    world = beside(TANK, 40, math.pi / 2)
    events = sim.play_round(world, {}).events
    assert world.known["a"]["b1"]["seen"] and not of(events, "burst") and not of(events, "duck") and not of(events, "part")
    assert "duck" not in world.machines["b1"].mind and "aim" not in world.squads["a1"].mind


def test_ducking_halves_the_work_of_all_but_the_driver_and_dims_the_eyes():
    world = beside(TANK, 200, 0.0)
    m = world.machines["b1"]
    one = crew._Crew(world, m, [], random.Random(1), [])
    before, eyes = {seat: one.pace(seat) for seat in m.crew}, sight._keen(world, m)
    m.mind["duck"] = world.t + 1
    assert smallarms.ducks(world, m)
    for seat in m.crew:
        assert one.pace(seat) == before[seat] * (1 if seat == "driver" else ARMS["duck"]["pace"])
    assert sight._keen(world, m) == pytest.approx(eyes * ARMS["duck"]["sight"])
    world.tick += 60
    assert not smallarms.ducks(world, m) and one.pace("gunner") == before["gunner"]


def test_a_crew_looks_up_again_when_nobody_shoots():
    world = beside(GUN, 100, 0.0)
    events = shoot(world, 5)
    order(world, "a1", "hold", fire="hold")
    more = shoot(world, 6)
    on, off = of(events + more, "duck", state="on"), of(more, "duck", state="off")
    assert len(on) == len(off) == 1 and set(on[0]) == {"type", "t", "unit", "state", "by", "pos"}
    assert off[0]["by"] is None and not of(more, "burst") and "duck" not in world.machines["b1"].mind


# -- against men ---------------------------------------------------------------------------

def losses(far=150.0, pose="run", woods=(), houses=(), weapon="rifles", tries=60):
    """Men hit in ten seconds of fire by one squad, on average."""
    count = 0
    for seed in range(tries):
        world = make_world([(MEN, 500 - far, 500, 0.0)], [(MEN, 500, 500, math.pi)], field(woods, houses), seed)
        squad, foe = world.squads["a1"], world.squads["b1"]
        for man in squad.men:
            man.pose = "lie"
        for man in foe.men:
            man.pose = pose
        order(world, "b1", "hold", fire="hold")
        know(world, "a", "b1")
        squad.mind["aim"] = {"at": "b1", "seen": 1000.0}
        rng = random.Random(seed)
        for _ in range(10):
            count += len(of(smallarms.volley(world, rng), "man", unit="b1"))
            world.tick += 60
    return count / tries


def test_range_pose_and_cover_make_fire_weaker():
    near, plain, afar = losses(80), losses(150), losses(260)
    assert near > plain > 3 * afar
    kneeling, lying = losses(150, "kneel"), losses(150, "lie")
    assert plain > 1.4 * kneeling > 1.4 * lying > 0
    assert losses(150, woods=[(500, 500, 40)]) < 0.7 * plain


def test_strength_falls_off_with_the_range():
    world = make_world([(MEN, 200, 500, 0.0)], [(TANK, 900, 100, 3.14)])
    for kind in ("rifle", "mg", "turret_mg"):
        gun = ARMS[kind]
        steps = [smallarms.strength(world, kind, far) for far in range(0, gun["reach"] + 20, 10)]
        assert steps == sorted(steps, reverse=True) and steps[-1] == (0.0, 0.0)
        assert smallarms.strength(world, kind, gun["good"]) == (gun["weight"], gun["weight"])
        hits, scares = smallarms.strength(world, kind, (gun["good"] + gun["reach"]) / 2)
        assert 0 < hits < scares < gun["weight"]


def test_pinned_and_hurt_men_shoot_less_and_running_men_not_at_all():
    world = beside(GUN, 100, 0.0)
    squad = world.squads["a1"]
    sight.update(world)

    def hits():
        fire = smallarms._squad_fires(world, squad)
        return 0.0 if fire is None else fire.total()[0]

    full = hits()
    squad.pinned = True
    assert hits() == pytest.approx(ARMS["harm"]["pinned"] * full)
    squad.pinned = False
    squad.men[1].state = "hurt"
    assert 0.8 * full < hits() < full
    for man in squad.men:
        man.pose = "run"
    assert hits() == 0.0 and squad.mind["aim"]["at"] == "b1"        # but they know at whom


def test_the_rules_of_fire():
    world = beside(GUN, 100, math.pi / 2)
    squad = world.squads["a1"]
    order(world, "a1", "hold", fire="hold")
    foot.strain(world, squad, 0.1, None, "b1")
    assert not shoot(world, 2)
    squad.hit_at = -1000.0
    order(world, "a1", "hold", fire="return")
    assert not shoot(world, 2) and "aim" not in squad.mind
    foot.strain(world, squad, 0.1, None, "b1")
    assert of(shoot(world, 2), "burst", unit="a1", at="b1")
    world.tick += 60 * int(CATALOG["crew"]["return_s"] + 1)
    assert not of(shoot(world, 2), "burst")


def test_nobody_shoots_through_a_hill_or_his_own_men():
    world = beside(GUN, 100, 0.0)
    assert of(shoot(world, 1), "burst")
    for row in world.arena.heights:
        row[80] = row[81] = 9.0                                     # a ridge between them, 640 m from the edge
    del world.arena.tops                                            # (worked out once, for no battle changes its ground)
    world.squads["a1"].mind["aim"]["seen"] = world.t
    assert not of(shoot(world, 1), "burst")
    world = make_world([(MEN, 600, 500, 0.0), (MEN, 650, 500, 0.0)], [(GUN, 700, 500, math.pi)])
    for man in world.squads["a2"].men:
        man.pose = "stand"
    assert not of(shoot(world, 1), "burst", unit="a1")
    for man in world.squads["a2"].men:
        man.pose = "lie"
    assert of(shoot(world, 1), "burst", unit="a1")


def test_neither_side_shoots_first():
    """Two squads that beat each other in the same second both strike."""
    cat = catalog(far=True)
    cat["small_arms"]["harm"].update(each=1000.0, down=1.0)
    world = make_world([(MEN, 450, 500, 0.0)], [(MEN, 550, 500, math.pi)], catalog=cat)
    order(world, "a1", "hold")
    order(world, "b1", "hold")
    events = shoot(world, 2)
    assert {e["unit"] for e in of(events, "burst")} == {"a1", "b1"}
    assert [world.squads[uid].status for uid in ("a1", "b1")] == [ABANDONED, ABANDONED]


def test_fire_that_passes_over_men_does_not_keep_them_down():
    fright = {}
    for ridge in (False, True):
        world = tank_and_men(200, he=False)
        squad = world.squads["b1"]
        for man in squad.men:
            man.pose = "lie"
        fire = smallarms._Fire(world, "a1", "mg", "b1")
        fire.guns.append(([500.0, 500.0, 2.0], 10.0, 10.0, [700.0, 500.0, 0.5]))
        if ridge:
            for row in world.arena.heights:
                row[82] = row[83] = 9.0                             # 660 m from the edge
        fire.on_squad(random.Random(1), [])
        fright[ridge] = squad.stress
    settles = CATALOG["squads"]["nerves"]["calm_s"] * fright[True]
    assert 0 < settles < CATALOG["squads"]["nerves"]["free"] and fright[False] > 3 * fright[True]


def test_a_squad_on_its_way_to_a_target_does_not_begin_from_afar():
    world = beside(GUN, 230, 0.0)
    squad = world.squads["a1"]
    know(world, "a", "b1")
    order(world, "a1", "attack", target="b1")
    squad.mind.update(go={}, aim={"at": "b1", "seen": 1000.0})
    assert smallarms._targets(world, squad) == []
    foot.strain(world, squad, 0.1, None, "b1")                      # they know of it now
    assert [uid for _, uid, _ in smallarms._targets(world, squad)] == ["b1"]


def test_who_is_in_cover_beats_who_is_not():
    won = {"a": 0, "b": 0, None: 0}
    for seed in range(10):
        world = make_world([(MEN, 437, 500, 0.0)], [(MEN, 587, 500, math.pi)], field(woods=[(437, 500, 30)]), seed,
                           catalog(300, True))
        order(world, "a1", "hold", face=[587.0, 500.0])
        order(world, "b1", "hold", face=[437.0, 500.0])
        run(world, 6)
        events = sim.play_round(world, {}).events
        won[(world.outcome or {}).get("winner")] += 1
        down = of(events, "man")
        assert down and all(e["by"] == ("b1" if e["unit"] == "a1" else "a1") for e in down)
        assert all(e["with"] == "rifles" for e in of(events, "burst"))
    assert won["a"] >= 7


def test_two_squads_see_each_other_whatever_their_turns():
    """Squads look by turns; the squad that looks decides, not the one looked at."""
    for other in range(3):
        world = make_world([(MEN, 460, 500, 0.0)], [(MEN, 560 if i == other else 900, 300 if i != other else 500, math.pi)
                                                    for i in range(3)])
        world.tick = 12
        for _ in range(4):
            sight.update(world)
            world.tick += 12
        assert "a1" in world.known["b"] and f"b{other + 1}" in world.known["a"]


# -- shells ------------------------------------------------------------------------------------

def burst(world, x, y, rng, gun="75l", ammo="he"):
    z = world.arena.height(x, y)
    shell = Shell(1, "b1", ammo, gun, [x, y, z], [400.0, 0.0, -20.0], 400.0)
    return smallarms.blast(world, Impact(shell, [x, y, z], [400.0, 0.0, -20.0], "ground"), rng)


def shelled(pose="stand", off=0.0, tries=80, houses=(), ammo="he", woods=()):
    """Men hit by a shell that bursts ``off`` metres to the side of a squad, and the stress."""
    count = stress = 0.0
    for seed in range(tries):
        world = make_world([(MEN, 500, 500, 0.0)], [(GUN, 900, 500, math.pi)], field(woods, houses), seed)
        squad = world.squads["a1"]
        for man in squad.men:
            man.pose = pose
        x, y = squad.at()
        count += len(of(burst(world, x, y + off, random.Random(seed), ammo=ammo), "man", unit="a1", by="b1"))
        stress += squad.stress
    return count / tries, stress / tries


def test_a_shell_bursts_among_men():
    (standing, fright), (lying, _) = shelled(), shelled("lie")
    assert 0.3 < standing < 4 and 0 < lying < 0.6 * standing and fright > 0.3
    assert shelled(woods=[(500, 500, 40)])[0] < standing
    aside, less = shelled(off=12.0)
    assert aside < 0.5 * standing and 0 < less < fright
    assert shelled(off=60.0) == (0.0, 0.0) and shelled(ammo="ap") == (0.0, 0.0)


def test_a_house_keeps_a_shell_off():
    world = make_world([(MEN, 500, 500, 0.0)], [(GUN, 900, 500, math.pi)], field(houses=[(511, 500)]))
    for man in world.squads["a1"].men:
        man.pose = "stand"
    free = make_world([(MEN, 500, 500, 0.0)], [(GUN, 900, 500, math.pi)])
    behind = [len(of([e for seed in range(80) for e in burst(copy.deepcopy(w), 520.0, 500.0, random.Random(seed), "88")], "man"))
              for w in (world, free)]
    assert behind[0] == 0 < behind[1]


# -- machines against men ----------------------------------------------------------------------

def tank_and_men(far, seed=1, seconds=60, b=(), he=True, **more):
    world = make_world([(TANK, 700 - far, 500, 0.0)], [(MEN, 700, 500, math.pi), *b], seed=seed,
                       catalog=catalog(seconds, True), **more)
    if not he:
        world.machines["a1"].ammo["he"] = 0
    order(world, "b1", "hold", fire="hold")
    tell(world, "a1", "hold")
    return world


def test_a_turret_machine_gun_pins_and_beats_men_in_the_open():
    beaten = 0
    for seed in range(6):
        world = tank_and_men(200, seed, he=False)
        events = sim.play_round(world, {}).events
        bursts, pinned = of(events, "burst", unit="a1", at="b1"), of(events, "pinned", unit="b1", state="on")
        assert bursts and all(e["with"] == "mg" for e in bursts) and not of(events, "shot")
        assert 0 < pinned[0]["t"] - bursts[0]["t"] < 8
        assert set(bursts[0]) == {"type", "t", "unit", "with", "at", "pos", "to"}
        assert all(e["by"] == "a1" for e in of(events, "man") + of(events, "status"))
        assert len({e["t"] for e in bursts}) == len(bursts)
        beaten += world.squads["b1"].status == ABANDONED
    assert beaten >= 4


def test_a_machine_gun_has_a_reach():
    world = tank_and_men(ARMS["turret_mg"]["reach"] + 40, he=False)
    assert not of(sim.play_round(world, {}).events, "burst")


def test_a_gunner_takes_a_machine_before_a_squad():
    world = tank_and_men(150, b=[(TANK, 700, 600, 0.0)], seconds=20)
    tell(world, "b2", "hold", fire="hold")
    events, m = sim.play_round(world, {}).events, world.machines["a1"]
    shots = of(events, "shot", unit="a1")
    assert shots and shots[0]["ammo"] == "ap"
    down = of(events, "status", unit="b2")
    first = of(events, "burst", unit="a1")
    assert not first or (down and first[0]["t"] >= down[0]["t"])
    assert not ("aim" in m.mind and "men" in m.mind)


def test_a_gun_has_only_shells_for_men():
    world = make_world([(GUN, 500, 500, 0.0)], [(MEN, 700, 500, math.pi)], catalog=catalog(40, True))
    order(world, "b1", "hold", fire="hold")
    tell(world, "a1", "hold")
    events = sim.play_round(world, {}).events
    shots = of(events, "shot", unit="a1")
    assert shots and all(e["ammo"] == "he" for e in shots) and not of(events, "burst")
    assert of(events, "pinned", unit="b1", state="on")


def test_no_fire_at_men_past_or_near_the_own_ones():
    def used(*mine, men=700, **more):
        world = make_world([(TANK, 500, 500, 0.0), *mine], [(MEN, men, 500, math.pi)], catalog=catalog(20, True), **more)
        for uid in list(world.squads):
            order(world, uid, "hold", fire="hold")
            for man in world.squads[uid].men:
                man.pose = "stand"
        tell(world, "a1", "hold")
        sight.update(world)
        m = world.machines["a1"]
        m.ammo["he"] = 30 if men > 700 else 0
        mind = crew._Crew(world, m, [], random.Random(1), [])
        return mind.means("b1", [500.0, 500.0, 2.0], [[float(men), 500.0, 0.5]], float(men - 500))[0]
    assert used() == "mg" and used((MEN, 600, 500, 0.0)) is None            # they stand between
    assert used(men=760) == "he" and used((MEN, 768, 500, 0.0), men=760) == "mg"


def test_no_shell_bursts_at_a_gun_that_the_own_men_have_reached():
    for near in (False, True):
        world = make_world([(TANK, 450, 500, 0.0), (MEN, 710 if near else 300, 500, 0.0)], [(GUN, 700, 500, math.pi)],
                           catalog=catalog(30, True))
        tell(world, "a1", "hold")
        tell(world, "b1", "hold", fire="hold")
        order(world, "a2", "hold", fire="hold")
        m = world.machines["a1"]
        m.loaded, m.ammo["ap"] = "he", 0
        events = sim.play_round(world, {}).events
        assert bool(of(events, "shot", unit="a1", ammo="he")) != near


def test_some_rounds_are_kept_for_guns():
    world = tank_and_men(300, seconds=30, arena=field(woods=[(700, 500, 40)]))
    m = world.machines["a1"]
    m.loaded = None
    m.ammo["he"] = int(ARMS["he"]["keep"] * world.spec(m).ammo["he"])
    assert not of(sim.play_round(world, {}).events, "shot")


@pytest.mark.parametrize("woods", [(), [(700, 500, 30)]])
def test_an_attacking_tank_stops_at_machine_gun_range(woods):
    world = tank_and_men(330, seconds=60, arena=field(woods=woods), he=False)
    tell(world, "a1", "attack", target="b1")
    nearest = 1000.0
    for _ in range(2):
        sim.play_round(world, {})
        nearest = min(nearest, math.dist(world.machines["a1"].pos[:2], world.squads["b1"].at()))
        assert "nearer" in world.machines["a1"].mind or not world.arena.in_wood(*world.machines["a1"].pos[:2])
        if world.outcome is not None:                       # it went closer, and that was the end of them
            break
    assert world.machines["a1"].fired_at > 0 and nearest < ARMS["chase"]["stop"] + 5
    assert nearest > 20                                     # into the wood only to look for them, and not up to them


def test_an_attacking_tank_opens_fire_before_it_goes_closer():
    world = tank_and_men(330, seconds=1, he=False)
    world.catalog["small_arms"]["harm"]["each"] = 0.0                       # nobody is hit, so it can take its time
    tell(world, "a1", "attack", target="b1")
    far = []
    for _ in range(40):
        sim.play_round(world, {})
        m = world.machines["a1"]
        if "nearer" not in m.mind:
            far.append(math.dist(m.pos[:2], world.squads["b1"].at()))
    assert min(far) > 0.75 * ARMS["chase"]["stop"] and far[-1] < ARMS["chase"]["stop"]


def test_a_tank_goes_to_look_for_men_who_lie_still_in_a_wood():
    world = make_world([(TANK, 300, 500, 0.0)], [(MEN, 600, 500, math.pi), (GUN, 1000, 20, math.pi)],
                       field(woods=[(600, 500, 45)]), catalog=catalog(30))
    order(world, "b1", "hold")
    tell(world, "b2", "hold", fire="hold")
    know(world, "a", "b1")
    tell(world, "a1", "attack", target="b1")
    for _ in range(8):
        sim.play_round(world, {})
    assert world.squads["b1"].status == ABANDONED


def test_a_tank_on_its_way_stops_for_men_only_for_a_while():
    world = tank_and_men(200, seconds=1, b=[(GUN, 1000, 20, 0.0)], he=False)     # the gun keeps the battle going
    tell(world, "a1", "attack", to=[500.0, 800.0])
    events, stood = [], 0
    for _ in range(120):
        events += sim.play_round(world, {}).events
        m = world.machines["a1"]
        stood += "paused" in m.mind and not of(events, "arrived") and math.hypot(*m.vel[:2]) < 0.5
    assert 0.5 * ARMS["chase"]["pause_s"] <= stood < 3 * ARMS["chase"]["pause_s"]
    assert of(events, "burst", unit="a1") and of(events, "arrived", unit="a1")


def test_a_tank_keeps_its_front_to_a_tank_and_an_open_car_leaves():
    world = tank_and_men(100, b=[(TANK, 500, 700, 0.0)], seconds=10)
    know(world, "a", "b2")
    m = world.machines["a1"]
    sight.update(world)
    bearing = crew._Crew(world, m, [], random.Random(1), []).threat()
    assert abs(bearing - math.atan2(700 - m.pos[1], 500 - m.pos[0])) < 0.1
    world = beside(CAR, 100, 0.0, seconds=60)
    tell(world, "b1", "hold")
    x, y = world.machines["b1"].pos[:2]
    events = sim.play_round(world, {}).events
    assert of(events, "falls_back", unit="b1") and math.dist(world.machines["b1"].pos[:2], world.squads["a1"].at()) > 150


# -- the same from every file -----------------------------------------------------------------------

def test_a_fight_goes_on_the_same_from_any_state():
    """Rifles at a gun from the side, a tank's machine gun at another squad."""
    def begin():
        world = make_world([(MEN, 700, 400, math.pi / 2), (TANK, 400, 800, 0.0)],
                           [(GUN, 700, 500, math.pi), (MEN, 560, 800, math.pi)], seed=3, catalog=catalog(5, True))
        order(world, "a1", "hold", face=[700.0, 500.0])
        order(world, "b2", "hold")
        tell(world, "a2", "hold")
        tell(world, "b1", "hold")
        return world

    whole, parts_, seen = begin(), begin(), set()
    for _ in range(6):
        one, two = sim.play_round(whole, {}), sim.play_round(parts_, {})
        assert (one.events, one.frames, one.men) == (two.events, two.frames, two.men)
        state = json.loads(json.dumps(parts_.to_dict()))
        assert state == json.loads(json.dumps(whole.to_dict()))
        fresh = World(3, parts_.catalog, parts_.arena, parts_.specs, {}, squad_specs=parts_.squad_specs)
        fresh.load_state(state)
        parts_ = fresh
        seen |= {note for m in state["machines"] for note in ("duck", "men") if note in m["mind"]}
        seen |= {"aim" for squad in state["squads"] if "aim" in squad["mind"]}
    assert seen == {"duck", "men", "aim"}
