"""battle/sim.py: rounds, frames, events, endings, and what a commander may know
(battle contracts sections 8 to 10)."""

import copy
import json
from pathlib import Path

import pytest

from battle_machines import Machines
from frontlines.battle import orders, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.model import ABANDONED, DESTROYED, FIGHTING, SIDES, Arena, Force
from frontlines.battle.parts import check_force, load_catalog, make_spec

CATALOG = load_catalog()
TANK = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium", "gun": "75l",
        "armour": {"hull": {"front": 80, "side": 30, "rear": 20}, "turret": {"front": 90, "side": 30, "rear": 20}}}
LIGHT = {"name": "Light", "hull": "light", "engine": "e200", "tracks": "standard", "turret": "small", "gun": "37",
         "armour": {}}
GUN = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l", "armour": {}}
FLAT = Arena(1, "Flat", 1024.0, 8.0, 129, [[0.0] * 129 for _ in range(129)], [
    {"x": 512.0, "y": 200.0, "r": 150.0}], [], [], {"id": "hill", "name": "Hill", "x": 512.0, "y": 700.0, "r": 60.0},
    {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [])
REASONS = {"destroyed", "hill", "time", "stalemate", "stranded"}
KEYS = {
    "shot": {"unit", "shell", "ammo", "pos", "vel"}, "impact": {"shell", "pos", "what"},
    "hit": {"shell", "unit", "by", "pos", "box", "face", "angle", "armour", "effective", "pen", "result"},
    "part": {"unit", "part", "state", "by"}, "fire": {"unit", "state"}, "explode": {"unit", "pos", "turret"},
    "status": {"unit", "status", "reason", "by"}, "ram": {"units", "speed", "pos"},
    "spotted": {"side", "unit", "pos"}, "lost_sight": {"side", "unit", "pos"}, "stuck": {"unit", "pos"},
    "arrived": {"unit", "pos"}, "falls_back": {"unit", "pos"}, "hill": {"side", "clock"}, "end": {"outcome"},
}


def make_world(a, b, catalog=CATALOG):
    """On a flat field with a wood between the starting places; everyone holds fire."""
    forces = {}
    for side, group in (("a", a), ("b", b)):
        specs, machines = {}, []
        for i, (design, x, y) in enumerate(group):
            spec, bad = make_spec(catalog, design)
            assert spec, bad
            specs[spec.name] = spec
            machines.append({"id": f"{side}{i + 1}", "design": spec.name, "x": float(x), "y": float(y),
                             "heading": 0.0})
        forces[side] = Force(side, specs, machines, [])
    world = sim.new_world(catalog, FLAT, forces, 1)
    for m in world.machines.values():
        m.order = {"action": "hold", "fire": "hold", "speed": "full"}
    return world


def rules(**end):
    catalog = copy.deepcopy(CATALOG)
    catalog["end"].update(end)
    return catalog


class Battle:
    """Two scripted commanders at it."""

    def __init__(self, seed, a, b):
        self.arena = generate_arena(seed)
        self.commanders = {"a": Machines(a), "b": Machines(b)}
        self.forces = {side: check_force(CATALOG, self.arena, side,
                                         self.commanders[side].build(CATALOG, self.arena, side)) for side in SIDES}
        self.seed = seed
        self.world = self.fresh()

    def fresh(self):
        return sim.new_world(CATALOG, self.arena, self.forces, self.seed)

    def round(self, world):
        given = {}
        for side in SIDES:
            raw = self.commanders[side].command(sim.view_of(world, side))
            given[side], bad = orders.check_orders(world, side, raw)
            assert not bad
        return sim.play_round(world, given)


def saved(world):
    """The state as it comes back from a file."""
    return json.loads(json.dumps(world.to_dict(), sort_keys=True, allow_nan=False))


@pytest.fixture(scope="module")
def played():
    """One whole battle: ``(battle, results, the state after each round)``."""
    battle = Battle(1, "ambusher", "steady")
    results, states = [], [saved(battle.world)]
    while battle.world.outcome is None:
        results.append(battle.round(battle.world))
        states.append(saved(battle.world))
    return battle, results, states


def test_the_same_battle_twice(played):
    battle, results, states = played
    again = Battle(1, "ambusher", "steady")
    for i, result in enumerate(results):
        assert again.round(again.world) == result
        assert saved(again.world) == states[i + 1]
    assert again.world.outcome == battle.world.outcome


def test_going_on_from_every_saved_round(played):
    """Each round starts from a file's state in a new world, with empty caches."""
    battle, results, states = played
    assert len(results) > 2
    for i, result in enumerate(results):
        world = battle.fresh()
        world.load_state(json.loads(json.dumps(states[i], sort_keys=True)))
        assert battle.round(world) == result
        assert saved(world) == states[i + 1]


def test_another_seed_is_another_battle(played):
    battle, results, _ = played
    world = battle.fresh()
    world.seed = 2
    for result in results:
        if world.outcome is not None or battle.round(world) != result:
            return
    pytest.fail("the same battle")


def test_frames(played):
    battle, results, _ = played
    ids, t = list(battle.world.machines), 0.0
    for i, result in enumerate(results):
        frames = result.frames
        assert result.round == i + 1
        assert frames["ids"] == ids and frames["dt"] == 0.1
        assert frames["t0"] == pytest.approx(t if i == 0 else t + 0.1, abs=1e-6)
        assert all(len(pose) == 9 * len(ids) for pose in frames["poses"])
        t = frames["t0"] + 0.1 * (len(frames["poses"]) - 1)
        assert t <= 30 * (i + 1) + 1e-6
    assert len(results[0].frames["poses"]) == 301 and len(results[1].frames["poses"]) == 300
    assert t == pytest.approx(battle.world.outcome["t"])
    first, m = results[0].frames["poses"][0], battle.forces["a"].machines[0]
    assert first[0] == pytest.approx(m["x"], abs=0.5) and first[1] == pytest.approx(m["y"], abs=0.5)


def test_events(played):
    battle, results, _ = played
    known = set(battle.world.machines)
    for i, result in enumerate(results):
        times = [e["t"] for e in result.events]
        assert times == sorted(times) and all(30 * i <= t <= 30 * (i + 1) for t in times)
        json.dumps(result.events, allow_nan=False)
        for e in result.events:
            assert KEYS[e["type"]] <= set(e) - {"type", "t"}
            assert e.get("unit", "a1") in known
    events = [e for r in results for e in r.events]
    assert events[-1]["type"] == "end" and events[-1]["outcome"] == battle.world.outcome
    shots = {e["shell"] for e in events if e["type"] == "shot"}
    assert shots and {e["shell"] for e in events if e["type"] in ("hit", "impact")} <= shots | {
        e["next"] for e in events if "next" in e}
    lost = {e["unit"] for e in events if e["type"] == "status"}
    assert lost == {m.id for m in battle.world.machines.values() if m.status != FIGHTING}


def test_outcome(played):
    battle, results, _ = played
    end = battle.world.outcome
    assert end["type"] in REASONS and end["turn"] == len(results) == battle.world.round
    assert set(end) == {"type", "winner", "turn", "t", "left"}
    assert end["left"] == {side: sim.strength(battle.world, side) for side in SIDES}
    with pytest.raises(ValueError):
        sim.play_round(battle.world, {})


# -- endings -------------------------------------------------------------------------

def test_destroyed():
    for gone, winner in ((("b1",), "a"), (("a1",), "b"), (("a1", "b1"), None)):
        world = make_world([(TANK, 100, 200)], [(TANK, 900, 200)])
        for uid in gone:
            world.machines[uid].status = DESTROYED
        sim.play_round(world, {})
        assert (world.outcome["type"], world.outcome["winner"], world.outcome["t"]) == ("destroyed", winner, 1.0)
        assert world.round == 1


def test_the_hill():
    world = make_world([(LIGHT, 512, 700)], [(TANK, 900, 200)])
    events = sim.play_round(world, {}).events
    assert [(e["side"], e["t"]) for e in events if e["type"] == "hill"] == [("a", 1.0)]
    assert world.hill == {"side": "a", "clock": 29.0}
    sim.play_round(world, {})
    sim.play_round(world, {})
    assert (world.outcome["type"], world.outcome["winner"], world.outcome["t"]) == ("hill", "a", 61.0)


def test_the_hill_clock_starts_again():
    world = make_world([(TANK, 512, 700)], [(TANK, 900, 200)])
    sim.play_round(world, {})
    foe = world.machines["b1"]
    foe.pos[0], foe.pos[1] = 530.0, 720.0               # an enemy comes on, and goes
    events = sim.play_round(world, {}).events
    assert world.hill == {"side": None, "clock": 0.0}
    assert [e["side"] for e in events if e["type"] == "hill"] == [None]
    foe.pos[0], foe.pos[1] = 900.0, 200.0
    sim.play_round(world, {})
    assert world.hill == {"side": "a", "clock": 29.0}


def test_a_gun_or_a_wreck_does_not_hold_the_hill():
    world = make_world([(GUN, 512, 700), (TANK, 520, 680), (TANK, 100, 200)], [(TANK, 900, 200)])
    world.machines["a2"].status = ABANDONED
    sim.play_round(world, {})
    assert world.hill["side"] is None


@pytest.mark.parametrize("how", sorted(REASONS - {"hill"}))
def test_every_end_has_words_on_the_command_line_and_in_the_viewer(how):
    from frontlines import cli
    for winner in ("a", None):
        said = cli._battle_outcome({"outcome": {"type": how, "winner": winner, "turn": 3, "t": 90.0}, "latest_turn": 3,
                                    "nations": [{"id": "a", "name": "Ardenia"}, {"id": "b", "name": "Valmark"}]})
        assert not said.endswith(f": {how}")
    panels = (Path(__file__).resolve().parents[1] / "viewer" / "battle" / "panels.js").read_text(encoding="utf-8")
    for table in ("ENDS", "DRAWS"):
        assert f"{how}: '" in panels.split(f"const {table} = {{")[1].split("};")[0]


def test_a_stand_off():
    """Two guns that cannot hurt each other are not watched until round 16."""
    world = make_world([(GUN, 100, 200), (LIGHT, 100, 300)], [(GUN, 900, 200)])
    sim.play_round(world, {})
    sim.play_round(world, {})
    assert world.outcome is None                        # a1's friend can still drive
    world.machines["a2"].parts["engine"] = "out"
    sim.play_round(world, {})
    assert (world.outcome["type"], world.outcome["winner"], world.outcome["t"]) == ("stalemate", "a", 61.0)


def test_time():
    for b, winner in (([(TANK, 900, 200)], "a"), ([(TANK, 900, 200), (LIGHT, 900, 300)], None)):
        world = make_world([(TANK, 100, 200), (LIGHT, 100, 300)], b, rules(rounds=2))
        sim.play_round(world, {})
        assert world.outcome is None
        sim.play_round(world, {})
        assert (world.outcome["type"], world.outcome["winner"], world.outcome["t"]) == ("time", winner, 60.0)


# -- orders and views ------------------------------------------------------------------

def test_orders_stand_until_replaced():
    world = make_world([(TANK, 100, 200), (TANK, 100, 400)], [(TANK, 900, 200)])
    go = {"action": "move", "to": [200.0, 400.0], "fire": "hold", "speed": "full"}
    sim.play_round(world, {"a": {"a2": go}, "b": {}})
    assert world.machines["a2"].order == go and world.machines["a1"].order["action"] == "hold"
    go["to"][0] = 0.0                                   # the world keeps its own copy
    sim.play_round(world, {})
    assert world.machines["a2"].order["to"] == [200.0, 400.0]
    assert abs(world.machines["a2"].pos[0] - 200) < 8


def test_a_view_does_not_leak():
    world = make_world([(TANK, 100, 200)], [(TANK, 900, 200), (LIGHT, 400, 420)])
    world.machines["a1"].pos[1] = 420.0
    sim.play_round(world, {})
    assert set(world.known["a"]) == {"b2"}              # b1 is behind the wood
    foe = world.machines["b2"]
    foe.parts["engine"], foe.crew["gunner"], foe.order["speed"] = "damaged", "hurt", "careful"
    mine = world.machines["a1"]
    mine.hit_by, mine.mind["errors"] = "b1", {"b2": {"wrong": [1, 2, 3, 4]}}
    before = saved(world)
    view = sim.view_of(world, "a")
    assert [m.id for m in view.machines] == ["a1"] and list(view.specs) == ["Tank"]
    assert set(view.known) == {"b2"}
    assert set(view.known["b2"]) == {"seen", "t", "pos", "vel", "status", "by", "hull"}
    assert "errors" not in view.machines[0].mind and view.machines[0].hit_by is None
    shown = repr((view.machines, view.known, view.specs, view.hill))
    assert "b1" not in shown and "Light" not in shown

    view.machines[0].order["action"] = "x"              # it is a copy, all the way down
    view.machines[0].pos[0] = 0.0
    view.known["b2"]["pos"][0] = 0.0
    view.known.clear()
    view.hill["side"] = "b"
    view.arena.heights[0][0] = 99.0
    view.catalog["end"]["rounds"] = 1
    view.specs["Tank"].hull["mass"] = 0
    assert saved(world) == before and world.arena.heights[0][0] == 0.0
    assert world.catalog["end"]["rounds"] == CATALOG["end"]["rounds"]
    assert sim.view_of(world, "a").specs["Tank"].hull["mass"] != 0


def test_a_view_is_the_same_whatever_the_unseen_do():
    views = []
    for x in (900, 940):
        world = make_world([(TANK, 100, 200)], [(TANK, x, 200)])
        sim.play_round(world, {})
        views.append(repr(sim.view_of(world, "a")))
    assert views[0] == views[1]


def test_a_new_world():
    world = make_world([(TANK, 100, 200)], [(GUN, 900, 200)])
    for m in world.machines.values():
        spec = world.spec(m)
        assert set(m.parts) == set(spec.parts) and set(m.crew) == set(spec.seats)
        assert m.loaded == "ap" and m.ammo["ap"] == spec.ammo["ap"] - 1 and m.ammo["he"] == spec.ammo["he"]
        for table in (m.parts, m.crew, m.ammo):
            assert list(table) == sorted(table)
