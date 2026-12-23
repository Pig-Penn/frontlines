"""AT rifle squads: a bullet that gets through by its speed, and what it is aimed at
(docs/battle-infantry-contracts.md 12.12). Teams, lines and places are those of the rocket squads."""

import copy
import json
import math
import random

import pytest

from frontlines.battle import crew, damage, foot, parts, physics, rockets, sight, sim, smallarms, stalk
from frontlines.battle.maths import add, axes, norm, scale, to_world, unit
from frontlines.battle.model import Impact, munition
from frontlines.model import rng_for
from frontlines.storage import read_json
from test_battle_foot import CATALOG, GUN, MEN, TANK, know, make_world, order
from test_battle_rockets import FRONT, HUNTER, LIGHT, SIDE, again, gunners, launch, play, settle_men
from test_battle_rockets import ROCKETS as LAUNCHERS
from test_battle_smallarms import CAR, catalog, of

ARMS, KIND = CATALOG["small_arms"], CATALOG["squads"]["weapons"]["at_rifles"]
RIFLE = ARMS["at_rifle"]
SQUAD = {"name": "AT rifles", "hull": "squad", "weapon": "at_rifles"}


def scene(far=60.0, turned=SIDE, design=HUNTER, seconds=1, more=(), own=(), seed=1):
    """An AT rifle squad at (400, 500) that holds and looks east, and a machine ``far`` metres that way."""
    world = make_world([(SQUAD, 400, 500, 0.0), *own], [(design, 400 + far, 500, turned), *more],
                       seed=seed, catalog=catalog(seconds, far=True))
    order(world, "a1", "hold", face=[900.0, 500.0])
    return world


def strike(world, face, box="hull", speed=1000.0, seed=1, way=None, rng=None):
    """A bullet square on the middle of a plate, or along ``way``."""
    m = world.machines["b1"]
    _, centre, frame, half = next(b for b in physics.boxes(world, m) if b[0] == box)
    out = {"front": (1, 0, 0), "rear": (-1, 0, 0), "left": (0, 1, 0), "right": (0, -1, 0)}[face]
    at = add(centre, to_world(frame, [out[i] * half[i] for i in range(3)]))
    shell = physics.launch(world, "a1", "at_rifle", list(at), way or scale(to_world(frame, out), -1))
    world.shells.clear()
    shell.vel = scale(shell.vel, speed / 1000.0)
    return damage.hit(world, Impact(shell, list(at), list(shell.vel), "machine", "b1", box, face), rng or random.Random(seed))


# -- the catalog --------------------------------------------------------------------------

def test_the_squad():
    squad = scene().squads["a1"]
    assert sorted(KIND["men"]) == ["at_rifle"] * 2 + ["rifle"] * 6 and 57 <= KIND["cost"] <= 65
    assert squad.rockets == RIFLE["carries"] and sorted(man.team for man in squad.men) == [0, 0, 0, 0, 1, 1, 2, 2]
    assert all(rockets.mate(squad, man).gun == "rifle" for man in gunners(scene(), squad))


def test_the_table_is_checked_and_a_catalog_without_it_loads():
    def load(change):
        data = copy.deepcopy(read_json(parts.DATA))
        change(data)
        return parts.ready(data)
    for change in (lambda d: d["small_arms"].pop("at_rifle"), lambda d: d["small_arms"]["at_rifle"].pop("behind"),
                   lambda d: d["small_arms"]["at_rifle"].update(tracks="few")):
        with pytest.raises(ValueError, match="at_rifle"):
            load(change)

    def before(d):
        del d["small_arms"]["at_rifle"], d["squads"]["weapons"]["at_rifles"]
    old = load(before)
    old["end"]["round_s"] = 1
    world = make_world([(LAUNCHERS, 300, 500, 0.0)], [(TANK, 360, 500, SIDE)], catalog=old)
    sim.play_round(world, {})
    assert parts.make_squad(old, SQUAD)[0] is None and world.squads["a1"].rockets > 0


# -- the bullet ----------------------------------------------------------------------------

def test_a_bullet_gets_through_less_the_further_it_flew():
    at = {far: damage.penetration(RIFLE, "at_rifle", far) for far in (0, 100, 300)}
    assert 28 <= at[100] <= 32 and at[0] > at[100] > 1.2 * at[300] and 20 < at[300]
    told = {speed: [of(strike(scene(), "left", speed=speed, seed=seed), "hit")[0] for seed in range(12)]
            for speed in (1000.0, 700.0)}
    assert max(e["pen"] for e in told[700.0]) < 0.7 * min(e["pen"] for e in told[1000.0])
    assert {e["result"] for e in told[1000.0]} == {"through"} and {e["result"] for e in told[700.0]} == {"stopped"}
    assert {of(strike(scene(), "front", seed=seed), "hit")[0]["result"] for seed in range(12)} == {"stopped"}


def test_a_bullet_glances_off_and_flies_on():
    world = scene()
    flat = unit(to_world(axes(world.machines["b1"].rot), (0.98, -0.2, 0.0)))
    told = of(strike(world, "left", way=flat), "hit")[0]
    assert told["result"] == "ricochet"
    on = world.shells[0]
    assert (on.ammo, on.gun, on.by, on.id) == ("at_rifle", "at_rifle", "a1", told["next"]) and on.bounced
    assert munition(world.catalog, on) is world.catalog["small_arms"]["at_rifle"]


def test_a_bullet_does_not_burst():
    world = make_world([(SQUAD, 300, 500, 0.0)], [(MEN, 500, 500, math.pi), (GUN, 520, 500, math.pi)])
    shell = physics.launch(world, "a1", "at_rifle", [499.0, 500.0, 1.0], [1.0, 0.0, 0.0])
    for x in (500.0, 519.0):
        impact = Impact(shell, [x, 500.0, 0.0], [900.0, 0.0, -9.0], "ground")
        assert smallarms.blast(world, impact, random.Random(1)) == damage.hit(world, impact, random.Random(1)) == []
    assert world.squads["b1"].stress == 0


def harmed(behind, seeds=120):
    """How many parts a bullet through a car's side harms on average."""
    total = 0
    for seed in range(seeds):
        world = scene(design=CAR)
        world.catalog["small_arms"]["at_rifle"]["behind"] = behind
        total += len({e["part"] for e in of(strike(world, "left", seed=seed), "part")})
    return total / seeds


def test_behind_the_plate_it_does_little():
    fragments, some, all_ = harmed(0.0), harmed(RIFLE["behind"]), harmed(1.0)
    assert 0 < fragments < some < all_                              # what it meets itself, not the fragments
    most = CATALOG["spall"]["most"] * RIFLE["calibre"] / CATALOG["spall"]["calibre"] + 0.5
    assert int(most) <= 5


def test_the_round_itself_harms_what_it_meets_as_often_as_behind_says():
    class Dice(random.Random):
        """The first draws are the plate's; then 0.5 for everything."""
        def random(self):
            return 0.5
    for behind, hits in ((0.4, False), (0.6, True)):
        world = scene(design=CAR)
        world.catalog["small_arms"]["at_rifle"]["behind"] = behind
        world.catalog["spall"].update(count=0, most=0)
        assert bool(of(strike(world, "left", rng=Dice(1)), "part")) == hits


def test_it_seldom_breaks_a_track_and_a_tyre_like_a_shell():
    broken = {}
    for design, box in ((TANK, "track_l"), (CAR, "wheel_l1")):
        count = 0
        for seed in range(150):
            world = scene(design=design)
            strike(world, "left", box, seed=seed)
            count += world.machines["b1"].parts[box] == "out"
        broken[box] = count / 150 / world.spec(world.machines["b1"]).tracks["break"]
    assert broken["track_l"] == pytest.approx(RIFLE["tracks"], abs=0.2) and broken["wheel_l1"] > 0.85


# -- what they shoot at -----------------------------------------------------------------------

def target(far, turned, design=HUNTER, more=(), seconds=1, **orders):
    world = scene(far, turned, design, more=more)
    if orders:
        order(world, "a1", "hold", **orders)
    settle_men(world)
    launch(world, seconds)
    note = world.squads["a1"].mind.get("tank")
    return note and (note["at"], note["part"].split("_")[0], note["on"])


def test_cars_come_first_then_sides_guns_and_running_gear():
    car, side, gun = (CAR, 440, 580, SIDE), (LIGHT, 450, 530, SIDE), (GUN, 430, 470, SIDE)       # b1 is too far off for its side
    assert target(140, SIDE, more=(car, side, gun))[0] == "b2"
    assert target(140, SIDE, more=(gun, side))[0] == "b3"
    assert target(140, SIDE, more=(gun,))[0] == "b2"
    assert target(60, SIDE, more=(car, side, gun), target="b1")[:2] == ("b1", "hull")
    assert target(140, SIDE, more=(car, side, gun), target="b1")[0] == "b2"                      # too far to be worth a shot
    assert target(60, SIDE)[1] == "hull" and not target(60, FRONT)[2]      # no shot at a thick front, nor at the tracks beside it


def test_the_point_of_aim_is_the_box_itself():
    world = scene(60)
    squad = settle_men(world)
    works = rockets._Gunners(world, squad, "at_rifle", random.Random(1), [])
    m = world.machines["b1"]
    for name in ("hull", "turret", "track_l"):
        assert works.marks(m, name) == [next(b[1] for b in physics.boxes(world, m) if b[0] == name)]
    m.parts["track_l"] = "out"                                      # it stands: no more use in its tracks
    assert [part for part, _, _ in rockets.aims(world, [400, 500, 1], m, "at_rifle")] == ["hull", "turret"]


@pytest.mark.parametrize("far,turned,design,fires", [
    (180, FRONT, HUNTER, False), (250, SIDE, HUNTER, False), (60, SIDE, HUNTER, True), (60, 0.0, HUNTER, True),
    (150, FRONT, GUN, True), (200, FRONT, CAR, True), (330, SIDE, CAR, False)])
def test_no_shot_at_what_he_cannot_hurt(far, turned, design, fires):
    world = scene(far, turned, design)
    settle_men(world, 4)
    assert bool(of(launch(world, 9), "shot")) == fires


def test_nobody_shoots_at_another_machine_that_is_in_the_way():
    for design, clear in ((HUNTER, False), (None, True)):
        world = scene(120, SIDE, CAR, more=((design, 460, 500, FRONT),) if design else ())
        squad = settle_men(world)
        works, man = rockets._Gunners(world, squad, "at_rifle", random.Random(1), []), gunners(world, squad)[0]
        man.x, man.y = 400.0, 500.0
        world.catalog["small_arms"]["at_rifle"]["spread"] = 0.0
        assert (works.free(man, world.machines["b1"], "hull") is not None) == clear


def test_they_open_fire_from_afar_and_show_no_more_than_riflemen():
    world = scene(200, SIDE, CAR)
    squad = settle_men(world)
    start = world.t
    shots = of(launch(world, 4), "shot")
    assert shots and shots[0]["ammo"] == "at_rifle" and shots[0]["t"] - start < RIFLE["aim_s"] + 1.5
    assert norm(shots[0]["vel"]) == pytest.approx(RIFLE["velocity"], abs=0.1)
    assert "flash" not in squad.mind and "flash" not in RIFLE
    rifles = make_world([(MEN, 400, 500, 0.0)], catalog=world.catalog)
    settle_men(rifles)
    squad.fired_at, rifles.squads["a1"].fired_at = world.t, rifles.t
    assert foot.shown(world, squad) == foot.shown(rifles, rifles.squads["a1"])


def test_shots_come_every_few_seconds():
    world = scene(200, SIDE, CAR)
    settle_men(world)
    times = {}
    for e in of(launch(world, 16), "shot"):
        times.setdefault(e["man"], []).append(e["t"])
    assert len(times) == 2
    for shots in times.values():
        assert len(shots) > 2 and shots[1] - shots[0] == pytest.approx(RIFLE["reload"], abs=0.15)


def test_an_attack_leads_to_a_place_with_a_shot(monkeypatch):
    world = make_world([(SQUAD, 200, 500, 0.0)], [(LIGHT, 520, 500, SIDE)], catalog=catalog(1))
    know(world, "a", "b1")
    order(world, "a1", "attack", target="b1")
    boss = foot._Leader(world, world.squads["a1"], rng_for(1, 1, "battle:foot"), [])
    note = {"at": "b1", "x": 520.0, "y": 500.0, "bad": [], "t": 0.0, "line": 0.0, "lost": 0, "way": [0.0, 0.0]}
    world.known["a"]["b1"]["seen"] = True
    asked, real = set(), rockets.odds
    monkeypatch.setattr(rockets, "odds", lambda world, at, foe, kind="rocket": asked.add(kind) or real(world, at, foe, kind))
    x, y, fires = stalk.lair(boss, "b1", [], stalk.target(boss, "b1", note), [])
    far = math.dist((x, y), (520, 500))
    assert asked == {"at_rifle"} and fires and 60 < far <= RIFLE["far"] + 5
    assert real(world, [x, y, 1.0], world.machines["b1"], "at_rifle") >= RIFLE["fair"]


def test_a_tank_with_a_roof_stands_what_they_do_to_it_and_a_car_does_not():
    roofed = next({**CAR, "turret": name} for name, turret in CATALOG["turrets"].items() if not turret["open"])
    for squad, design, bears in ((SQUAD, HUNTER, True), (LAUNCHERS, HUNTER, False), (SQUAD, roofed, False)):
        world = make_world([(squad, 400, 500, 0.0)], [(design, 500, 500, SIDE)], catalog=catalog(1))
        assert not world.spec(world.machines["b1"]).turret["open"]
        m = world.machines["b1"]
        m.hit_by, m.hit_from = "a1", [-1.0, 0.0, 0.0]
        for second in (1, 2, 3):
            world.tick = 60 * second
            m.hit_at = world.t
            back = crew._Crew(world, m, [], random.Random(1), []).battered()
        assert back != bears


# -- teams and crews ---------------------------------------------------------------------------

def test_an_assistant_takes_the_rifle_over():
    world = scene(200, SIDE, CAR)
    squad = settle_men(world)
    man = gunners(world, squad)[0]
    other = rockets.mate(squad, man)
    foot.wound(world, squad, squad.men.index(man), True, "b1")
    told = of(launch(world, 6), "takes")
    assert [(e["gun"], e["man"]) for e in told] == [("at_rifle", squad.men.index(other) + 1)]
    assert other.gun == "at_rifle" and man.gun == "rifle"


@pytest.mark.parametrize("squad,feared", [(SQUAD, False), (MEN, False), (LAUNCHERS, True)])
def test_crews_do_not_fear_them_as_rockets(squad, feared):
    world = make_world([(squad, 400, 500, 0.0)], [(HUNTER, 460, 500, FRONT)], catalog=catalog(1))
    sight.update(world)
    assert world.known["b"]["a1"]["weapon"] == squad["weapon"]
    tank = crew._Crew(world, world.machines["b1"], [], random.Random(1), [], rockets.spots(world, "b"))
    assert (tank.feared(460, 500) is not None, tank.has_rockets("a1")) == (feared, feared)


# -- the same again ------------------------------------------------------------------------------

def test_a_fight_goes_on_the_same_from_its_file():
    world = scene(150, SIDE, LIGHT, more=((CAR, 600, 540, SIDE),))
    first = play(world, 9)
    note = world.squads["a1"].mind["tank"]
    assert of(first, "shot", ammo="at_rifle") and note["part"]
    fresh = again(world)
    assert play(world, 6) == play(fresh, 6) and world.to_dict() == fresh.to_dict()
