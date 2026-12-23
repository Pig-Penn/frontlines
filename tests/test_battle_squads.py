"""Infantry, the parts of it that are about builds, orders, files and words (battle
contracts 12.1, 12.2, 12.6, 12.8, 12.9): the catalog's tables, squad designs and
forces, orders to squads, the forces file and what a model is told. Nothing here
plays a battle."""

import copy
import json

import pytest

from frontlines.battle import ai, briefing, orders, parts, runner
from frontlines.battle.arena import generate_arena
from frontlines.battle.commanders import ScriptedCommander
from frontlines.battle.model import SIDES, Man, Squad, View, World
from frontlines.battle.parts import check_force, load_catalog, make_squad, without_squads
from frontlines.leaders.base import LeaderResult
from frontlines.storage import read_json

CATALOG = load_catalog()
ARENA = generate_arena(3)
TANK = {"name": "Tank", "hull": "medium", "engine": "e200", "tracks": "standard", "turret": "medium", "gun": "50",
        "armour": {"hull": {"front": 50, "side": 25, "rear": 15}, "turret": {"front": 50, "side": 25, "rear": 15}}}
SQUAD = {"name": "Riflemen", "hull": "squad", "weapon": "rifles"}
AHEAD, ROOM = CATALOG["squads"]["ahead"], CATALOG["squads"]["room"]


def build(*entries, designs=(TANK, SQUAD)):
    return {"plan": "Go.", "designs": list(designs), "force": list(entries)}


def mix(side="a", *entries, **more):
    return check_force(CATALOG, ARENA, side, build(*entries, **more))


def edge(side):
    """The front edge of the zone of machines, and of the zone of squads."""
    lo, hi = ARENA.zones[side]
    return (hi, hi + AHEAD) if side == "a" else (lo, lo - AHEAD)


def ids(force):
    return [e["id"] for e in sorted(force.machines + force.squads, key=lambda e: int(e["id"][1:]))]


# -- the catalog -------------------------------------------------------------------

def test_the_catalog_has_the_tables_and_checks_them():
    assert CATALOG["squads"]["weapons"]["rifles"]["men"][1] == "mg"
    raw = read_json(parts.DATA)

    def broken(change):
        data = copy.deepcopy(raw)
        change(data)
        with pytest.raises(ValueError, match="battle.json"):
            parts.ready(data)
    broken(lambda d: d.pop("small_arms"))                       # both or neither
    broken(lambda d: d.pop("squads"))
    broken(lambda d: d["squads"].update(ahead="far"))
    broken(lambda d: d["squads"].update(room=True))
    broken(lambda d: d["squads"]["move"]["route"].pop("steep"))
    broken(lambda d: d["squads"].pop("sight"))
    broken(lambda d: d["squads"]["weapons"].clear())
    broken(lambda d: d["squads"]["weapons"]["rifles"].update(men=["rifle", "bazooka"]))
    broken(lambda d: d["squads"]["weapons"]["rifles"].update(men=[]))
    broken(lambda d: d["squads"]["weapons"]["rifles"].update(cost="cheap"))
    broken(lambda d: d["small_arms"]["rifle"].pop("reach"))
    broken(lambda d: d["small_arms"].update(duck=3))
    for neither in ("squads", "small_arms"):
        old = copy.deepcopy(raw)
        del old["squads"], old["small_arms"]
        assert parts.ready(old)                                 # an older catalog still loads


def test_without_squads_keeps_everything_else():
    kept = without_squads(CATALOG)
    assert "squads" not in kept and kept["small_arms"] == CATALOG["small_arms"]
    assert "squads" in CATALOG and kept["hulls"] is CATALOG["hulls"]
    assert without_squads(kept) == kept


# -- one design --------------------------------------------------------------------

def test_a_squad_design():
    spec, rejs = make_squad(CATALOG, {**SQUAD, "name": "  Grenadiers ", "weapon": " RIFLES", "gun": "88",
                                      "armour": 5})
    assert rejs == [] and spec.name == "Grenadiers" and spec.weapon == "rifles"
    assert spec.design == {"name": "Grenadiers", "hull": "squad", "weapon": "rifles"}
    assert spec.cost == CATALOG["squads"]["weapons"]["rifles"]["cost"] and spec.kind["men"][1] == "mg"
    assert spec.hull_id == "squad" and not spec.fixed


def test_a_bad_squad_design_is_said_so():
    spec, rejs = make_squad(CATALOG, {"name": "", "hull": "squad", "weapon": "bazooka"})
    assert spec is None
    assert {r["path"] for r in rejs} == {"name", "weapon"}
    assert "must be one of: rifles" in next(r["reason"] for r in rejs if r["path"] == "weapon")


@pytest.mark.parametrize("junk", [None, 5, "squad", [], [1], {}, {"hull": "squad"}, {"hull": 1, "weapon": []},
                                  {"name": 3, "hull": "squad", "weapon": {}}, {"name": "x" * 99, "hull": "squad",
                                                                                "weapon": None}])
def test_make_squad_survives_junk(junk):
    before = copy.deepcopy(junk)
    spec, rejs = make_squad(CATALOG, junk)
    assert junk == before and spec is None and rejs and all(set(r) == {"path", "reason"} for r in rejs)


def test_junk_in_a_force_never_raises():
    junk = [None, 3, "squad", [], {}, {"designs": [SQUAD], "force": None},
            {"designs": [{"hull": "squad"}, {"hull": {"a": 1}}, {"hull": "SQUAD ", "name": "n", "weapon": 1}],
             "force": [{"design": "n", "count": 1e9, "at": [1, 2, 3]}, {"design": [], "count": "x"}]},
            build({"design": "Riflemen", "count": float("nan"), "at": float("inf")}),
            build({"design": "Riflemen", "count": -3, "at": {"x": 1}}),
            build({"design": "Riflemen", "at": [float("nan"), 5]}),
            build({"design": "Riflemen", "at": [10 ** 12, -10 ** 12]}),
            build({"design": "Riflemen", "at": "Nowhere"}, {"design": "Tank", "at": 7})]
    for raw in junk:
        before = copy.deepcopy(raw)
        force = check_force(CATALOG, ARENA, "a", raw)
        assert raw == before or raw != raw or "nan" in repr(raw)
        assert force.machines or force.squads
        for catalog in (CATALOG, without_squads(CATALOG)):
            assert check_force(catalog, ARENA, "b", raw).machines or check_force(catalog, ARENA, "b", raw).squads


# -- forces ------------------------------------------------------------------------

def test_a_squad_alone_is_a_legal_force():
    force = mix("a", {"design": "Riflemen", "count": 2, "at": "start"})
    assert force.machines == [] and set(force.specs) == {"Tank"}      # an unused machine design stays, as ever
    assert [s["id"] for s in force.squads] == ["a1", "a2"] and set(force.squad_specs) == {"Riflemen"}
    assert not [r for r in force.rejections if "standard force" in r["reason"]]
    assert force.squads[0]["design"] == "Riflemen" and force.squads[0]["heading"] == 0.0
    assert mix("b", {"design": "Riflemen"}).squads[0]["heading"] == pytest.approx(3.14159, abs=1e-3)


def test_ids_run_through_machines_and_squads_in_the_force_order():
    force = mix("a", {"design": "Tank"}, {"design": "Riflemen", "count": 2}, {"design": "Tank"},
                {"design": "Riflemen"})
    assert [m["id"] for m in force.machines] == ["a1", "a4"]
    assert [s["id"] for s in force.squads] == ["a2", "a3", "a5"]
    assert ids(force) == ["a1", "a2", "a3", "a4", "a5"]
    assert set(force.specs) == {"Tank"} and set(force.squad_specs) == {"Riflemen"}


def test_a_design_used_only_by_squads_is_not_among_the_specs():
    force = mix("a", {"design": "Riflemen"}, designs=(TANK, SQUAD, {**SQUAD, "name": "Spare"}))
    assert set(force.specs) == {"Tank"} and set(force.squad_specs) == {"Riflemen", "Spare"}
    assert not any(spec.hull_id == "squad" for spec in force.specs.values())


def test_squads_share_the_limits():
    cost = {"Tank": check_force(CATALOG, ARENA, "a", build({"design": "Tank"})).specs["Tank"].cost,
            "Riflemen": CATALOG["squads"]["weapons"]["rifles"]["cost"]}
    # eight at most, tanks and squads together
    force = mix("a", {"design": "Riflemen", "count": 5}, {"design": "Tank", "count": 5})
    assert len(force.machines) + len(force.squads) <= CATALOG["max_machines"]
    assert any("at most 8 units" in r["reason"] for r in force.rejections) or len(force.machines + force.squads) < 8
    # the budget, in the order of the force
    n = CATALOG["max_machines"]
    force = mix("a", {"design": "Riflemen", "count": n}, designs=(SQUAD,))
    assert len(force.squads) == min(n, CATALOG["budget"] // cost["Riflemen"])
    pricey = {"design": "Tank", "count": 8}
    force = mix("a", {"design": "Riflemen", "count": 2}, pricey)
    spent = sum(s.cost for s in force.squad_specs.values()) * len(force.squads) \
        + sum(force.specs[m["design"]].cost for m in force.machines)
    assert spent <= CATALOG["budget"]
    # names differ, ignoring case, across both kinds
    force = mix("a", {"design": "tank"}, designs=(TANK, {**SQUAD, "name": "TANK"}))
    assert any("already used" in r["reason"] for r in force.rejections) and not force.squads
    # four designs
    five = [{**SQUAD, "name": f"S{i}"} for i in range(3)] + [TANK, {**TANK, "name": "T2"}]
    force = mix("a", {"design": "S0"}, designs=five)
    assert any("at most 4 designs" in r["reason"] for r in force.rejections) and "T2" not in force.specs
    # a rejected squad design drops its machines, with the words for units
    force = mix("a", {"design": "Bad"}, {"design": "Tank"}, designs=(TANK, {**SQUAD, "name": "Bad", "weapon": "x"}))
    assert any("was rejected, so this unit is dropped" in r["reason"] for r in force.rejections)
    assert any(r["path"] == "designs[1].weapon" for r in force.rejections)


def test_count_puts_squads_30_m_apart_and_nobody_overlaps():
    force = mix("a", {"design": "Riflemen", "count": 3, "at": [edge("a")[0] - 20, 200]})
    ys = [s["y"] for s in force.squads]
    assert ys == sorted(ys) and all(abs((b - a) - parts.APART) < 8 for a, b in zip(ys, ys[1:]))
    force = mix("a", {"design": "Tank", "count": 2, "at": [150, 400]}, {"design": "Riflemen", "count": 2,
                                                                       "at": [150, 400]})
    pieces = [(m["x"], m["y"], parts.footprint(force.specs[m["design"]])) for m in force.machines] \
        + [(s["x"], s["y"], ROOM) for s in force.squads]
    for i, (x, y, r) in enumerate(pieces):
        for ox, oy, orad in pieces[i + 1:]:
            assert (x - ox) ** 2 + (y - oy) ** 2 >= (r + orad) ** 2
    assert len({e["id"] for e in force.machines + force.squads}) == 4


@pytest.mark.parametrize("side", SIDES)
def test_a_squad_may_start_ahead_of_the_zone_and_no_further(side):
    machine_edge, squad_edge = edge(side)
    sign = 1 if side == "a" else -1
    near = machine_edge + sign * AHEAD * 0.8
    force = mix(side, {"design": "Riflemen", "at": [near, 400]})
    assert abs(force.squads[0]["x"] - near) < 30 and not force.rejections
    for design, target in (("Riflemen", squad_edge + sign * 60), ("Tank", machine_edge + sign * 60)):
        force = mix(side, {"design": design, "at": [target, 400]})
        placed = (force.squads or force.machines)[0]
        limit = squad_edge if design == "Riflemen" else machine_edge
        assert sign * (placed["x"] - limit) <= 1e-6
        assert any("outside your zone" in r["reason"] for r in force.rejections)
    # and the words name the zone that applies
    force = mix(side, {"design": "Riflemen", "at": [squad_edge + sign * 60, 400]})
    lo, hi = (ARENA.zones["a"][0], ARENA.zones["a"][1] + AHEAD) if side == "a" \
        else (ARENA.zones["b"][0] - AHEAD, ARENA.zones["b"][1])
    assert f"x from {lo:.0f} to {hi:.0f}" in force.rejections[0]["reason"]
    # the machines do not get to start there with "start"
    both = mix(side, {"design": "Tank"}, {"design": "Riflemen"})
    assert sign * (both.machines[0]["x"] - machine_edge) <= 0 < sign * (both.squads[0]["x"] - machine_edge)


@pytest.mark.parametrize("side", SIDES)
def test_start_puts_squads_in_a_line_near_the_front_of_their_zone(side):
    _, squad_edge = edge(side)
    sign = 1 if side == "a" else -1
    force = mix(side, {"design": "Riflemen", "count": 4, "at": "start"})
    assert len(force.squads) == 4
    for s in force.squads:
        assert 0 < sign * (squad_edge - s["x"]) < 45
    ys = sorted(s["y"] for s in force.squads)
    assert ys[-1] - ys[0] > 100 and abs((ys[0] + ys[-1]) / 2 - ARENA.size / 2) < 40


def test_squads_keep_clear_of_houses_and_steep_ground():
    steep = CATALOG["squads"]["move"]["route"]["steep"]
    arena = ARENA
    for seed in range(1, 7):
        arena = generate_arena(seed)
        force = check_force(CATALOG, arena, "a", build({"design": "Riflemen", "count": 4, "at": "start"},
                                                       designs=(SQUAD,)))
        for s in force.squads:
            n = arena.normal(s["x"], s["y"])
            assert (n[0] ** 2 + n[1] ** 2) ** 0.5 <= steep * n[2] + 1e-9
            assert parts._house_clear(arena, s["x"], s["y"], ROOM)


def test_an_old_catalog_refuses_a_squad_in_the_usual_words():
    old = without_squads(CATALOG)
    old.pop("small_arms")
    with_it = check_force(old, ARENA, "a", build({"design": "Riflemen"}, {"design": "Tank"}))
    plain = check_force(old, ARENA, "a", build({"design": "Riflemen"}, {"design": "Tank"}, designs=(TANK, {
        **SQUAD, "hull": "nothing"})))
    hulls = ", ".join(old["hulls"])
    assert {"path": "designs[1].hull", "reason": f"must be one of: {hulls}"} in with_it.rejections
    assert with_it.rejections == plain.rejections
    assert with_it.squads == [] and with_it.squad_specs == {} and [m["design"] for m in with_it.machines] == ["Tank"]
    # a catalog with the tables but a model's: no squad either, in the same words
    asked = check_force(without_squads(CATALOG), ARENA, "a", build({"design": "Tank"}))
    assert asked.squads == []


def test_a_force_without_squads_is_what_it_was():
    force = mix("a", {"design": "Tank", "count": 3}, designs=(TANK,))
    old = check_force(without_squads(CATALOG), ARENA, "a", build({"design": "Tank", "count": 3}, designs=(TANK,)))
    assert force.machines == old.machines and force.specs == old.specs and force.rejections == old.rejections
    assert force.squads == [] and force.squad_specs == {}
    over = mix("a", {"design": "Tank", "count": 12}, designs=(TANK,))
    assert any("at most 8 machines;" in r["reason"] or "over the budget" in r["reason"] for r in over.rejections)
    assert not any("unit" in r["reason"] for r in over.rejections)


# -- orders ------------------------------------------------------------------------

def a_world():
    """A real world of machines, with squads put in by hand: a1 and a3 are tanks, a2 a squad, b1 a tank and
    b2 a squad."""
    from frontlines.battle import sim
    forces = {}
    for side in SIDES:
        forces[side] = check_force(CATALOG, ARENA, side, build({"design": "Tank"}, designs=(TANK,)))
    world = sim.new_world(CATALOG, ARENA, forces, 3)
    squad_spec, _ = make_squad(CATALOG, SQUAD)
    for side in SIDES:
        world.squad_specs[f"{side}:Riflemen"] = squad_spec
    for sid, side, x in (("a2", "a", 100.0), ("b2", "b", 900.0)):
        men = [Man(x + i, 300.0, "mg" if i == 1 else "rifle") for i in range(8)]
        world.squads[sid] = Squad(sid, side, f"{side}:Riflemen", men)
    twin = copy.deepcopy(world.machines["a1"])
    twin.id = "a3"
    world.machines["a3"] = twin
    return world


def test_orders_may_name_squads_and_all_includes_them():
    world = a_world()
    given, rejs = orders.check_orders(world, "a", {"orders": [
        {"units": ["a2"], "action": "move", "to": [300, 300], "speed": "careful"}]})
    assert rejs == [] and given["a2"] == {"action": "move", "fire": "free", "speed": "careful", "to": [300.0, 300.0]}
    given, rejs = orders.check_orders(world, "a", {"orders": [{"units": "all", "action": "hold"}]})
    assert list(given) == ["a1", "a2", "a3"] and rejs == []
    given, _ = orders.check_orders(world, "a", {"orders": [{"units": ["A2 ", "a1", "a2"], "action": "hold"}]})
    assert sorted(given) == ["a1", "a2"]


@pytest.mark.parametrize("action,extra", [("move", {"to": [200, 200]}), ("attack", {"to": [200, 200]}),
                                          ("attack", {"target": "b1"}), ("attack", {"target": "b2"}),
                                          ("hold", {"face": [5, 5]}), ("cover", {}), ("cover", {"to": [1, 1]}),
                                          ("retreat", {}), ("retreat", {"to": [50, 50]}),
                                          ("scout", {"to": [500, 500]})])
def test_a_squad_takes_all_six_actions(action, extra):
    world = a_world()
    for side, uid in (("a", "b1"), ("a", "b2")):
        world.known[side][uid] = {"seen": True, "t": 0.0, "pos": [800.0, 300.0, 0.0], "vel": [0.0, 0.0, 0.0],
                                  "status": "fighting", "by": ["a1"]}
    world.known["a"]["b2"]["men"] = 7
    given, rejs = orders.check_orders(world, "a", {"orders": [{"units": ["a2"], "action": action, **extra}]})
    assert rejs == [] and given["a2"]["action"] == action
    assert {k for k in given["a2"]} >= {"action", "fire", "speed"}


def test_a_target_squad_that_is_beaten_or_unknown_is_refused_as_ever():
    world = a_world()
    world.known["a"]["b2"] = {"seen": False, "t": 0.0, "pos": [0, 0, 0], "vel": [0, 0, 0], "status": "abandoned",
                              "by": [], "men": 2}
    for target, words in (("b2", "already out of the fight"), ("b9", "is not an enemy you know of")):
        _, rejs = orders.check_orders(world, "a", {"orders": [{"units": ["a2"], "action": "attack", "target": target}]})
        assert words in rejs[0]["reason"]


def test_not_your_own_or_gone_squads_are_refused_with_units_in_the_words():
    world = a_world()
    _, rejs = orders.check_orders(world, "a", {"orders": [{"units": ["b2"], "action": "hold"}]})
    assert rejs[0]["reason"] == "'b2' is not one of your units: a1, a2, a3"
    _, rejs = orders.check_orders(world, "a", {"orders": [{"units": [], "action": "hold"}]})
    assert rejs[0]["reason"] == "must be a list of your units: a1, a2, a3"
    world.squads["a2"].status = "abandoned"
    _, rejs = orders.check_orders(world, "a", {"orders": [{"units": ["a2", "a1"], "action": "hold"}]})
    assert rejs[0]["reason"] == "a2 is abandoned and takes no more orders"
    given, _ = orders.check_orders(world, "a", {"orders": [{"units": "all", "action": "hold"}]})
    assert list(given) == ["a1", "a3"]


def test_the_words_for_a_battle_without_squads_do_not_change():
    world = a_world()
    world.squads.clear()
    _, rejs = orders.check_orders(world, "a", {"orders": [{"units": ["b1"], "action": "hold"}, {"units": 7},
                                                          {"units": ["a2"], "action": "hold"}]})
    assert [r["reason"] for r in rejs] == ["'b1' is not one of your machines: a1, a3",
                                           "must be a list of your machines: a1, a3",
                                           "'a2' is not one of your machines: a1, a3"]


def test_a_fixed_gun_rule_still_holds_beside_squads():
    world = a_world()
    mount = {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "75l"}
    force = check_force(CATALOG, ARENA, "a", build({"design": "Gun"}, designs=(mount,)))
    world.specs["a:Gun"] = force.specs["Gun"]
    world.machines["a1"].spec = "a:Gun"
    given, rejs = orders.check_orders(world, "a", {"orders": [{"units": ["a1", "a2"], "action": "move",
                                                               "to": [300, 300]}]})
    assert list(given) == ["a2"] and "a1 is a fixed gun" in rejs[0]["reason"]


def test_orders_survive_junk_with_squads_about():
    world = a_world()
    for raw in (None, [], {"orders": [None, 3, {"units": [None, ["a2"], {}], "action": []}, {"units": ["a2"]},
                                      {"units": "a2", "action": "attack", "target": {"b2": 1}},
                                      {"unit": "a2", "action": "scout", "to": [float("nan"), 1]}]},
                {"orders": [{"units": ["a2"] * 40, "action": "hold"}] * 30}):
        given, rejs = orders.check_orders(world, "a", raw)
        assert isinstance(given, dict) and isinstance(rejs, list)


def test_the_schemas_offer_squads_only_with_infantry_in_the_catalog():
    assert "squad" not in json.dumps(orders.ORDERS_SCHEMA)
    for fitted in (False, True):
        assert '"squad"' in json.dumps(orders.build_schema(CATALOG, ARENA, fitted))
        assert "squad" not in json.dumps(orders.build_schema(without_squads(CATALOG), ARENA, fitted))


# -- what a model is told ----------------------------------------------------------

def test_an_enemy_squad_is_called_an_infantry_squad():
    assert briefing._machine_word("squad") == "infantry squad"
    assert briefing._machine_word("medium") == "medium tank" and briefing._machine_word("mount") == "fixed gun"


def a_view():
    world = a_world()
    world.known["a"]["b2"] = {"seen": True, "t": 0.0, "pos": [600.0, 300.0, 0.0], "vel": [1.0, 0.5, 0.0],
                              "status": "fighting", "by": ["a2", "a1"], "men": 7}
    world.known["a"]["b3"] = {"seen": False, "t": 0.0, "pos": [650.0, 320.0, 0.0], "vel": [0.0, 0.0, 0.0],
                              "status": "fighting", "by": [], "men": 5}
    known = copy.deepcopy(world.known["a"])
    for uid in known:
        known[uid]["hull"] = "squad"
    last = {"round": 1, "orders": {}, "rejections": [], "plan": "x", "missed": None, "events": [
        {"type": "burst", "t": 1.0, "unit": "a2", "with": "rifles", "at": "b2", "pos": [1, 2, 3], "to": [2, 3, 4]},
        {"type": "man", "t": 2.0, "unit": "a2", "man": 3, "state": "down", "by": "b2", "pos": [1, 2, 3]},
        {"type": "pinned", "t": 3.0, "unit": "a2", "state": "on", "pos": [1, 2, 3]},
        {"type": "spotted", "t": 3.0, "side": "b", "unit": "b2", "squad": "a2", "pos": [1, 2, 3]},
        {"type": "status", "t": 4.0, "unit": "b2", "status": "abandoned", "by": "a2", "pos": [1, 2, 3]},
        {"type": "hill", "t": 5.0, "side": "a", "clock": 0.0, "stopped": "a2"}]}
    return View(side="a", round=1, t=30.0, arena=ARENA, catalog=without_squads(CATALOG),
                specs={s.name: s for k, s in world.specs.items() if k.startswith("a:")},
                machines=[m for m in world.machines.values() if m.side == "a"], known=known,
                hill=dict(world.hill), last=last)


def test_orders_text_copes_with_enemy_squads_among_the_known():
    text = briefing.orders_text(a_view())
    assert "- b2, infantry squad, in sight at" in text and "seen by a2, a1" in text
    assert "- b3, infantry squad, out of sight" in text
    briefing.orders_rules(without_squads(CATALOG), ARENA)
    assert "squad" not in briefing.orders_rules(without_squads(CATALOG), ARENA).lower().replace("infantry squad", "")
    assert "squad" not in briefing.build_rules(without_squads(CATALOG), ARENA).lower()


def test_a_model_without_infantry_on_offer_is_told_the_hulls_and_gets_the_standard_force(tmp_path, monkeypatch):
    raw = read_json(parts.DATA)
    (tmp_path / "parts.json").write_text(json.dumps({k: v for k, v in raw.items() if k not in ("squads", "small_arms")}))
    monkeypatch.setattr(parts, "DATA", tmp_path / "parts.json")
    leader = FakeLeader(build(*[{"design": "Riflemen", "count": 2}], designs=(SQUAD,)))
    model = ai.ModelCommander({"kind": "ollama", "model": "fake"}, "a", 50, leader)
    commanders = {"a": model, "b": ScriptedCommander("steady")}
    specs = {"a": {"kind": "ollama", "model": "fake"}, "b": {"kind": "scripted", "strategy": "steady"}}
    run = runner.create_battle(tmp_path, "r", 3, specs, commanders)
    saved = read_json(run / "forces.json")
    assert "squads" not in saved["a"] and "squad_specs" not in saved["a"] and saved["a"]["machines"]
    reasons = [r["reason"] for r in saved["a"]["rejections"]]
    assert any(reason.startswith("must be one of: ") and "squad" not in reason for reason in reasons)
    assert any("plays the standard force" in reason for reason in reasons)
    for prompt in leader.asked:
        assert "squad" not in json.dumps(prompt.schema).lower() and "squad" not in prompt.rules.lower()
    assert saved["b"]["machines"]


class FakeLeader:
    kind, model = "ollama", "fake"

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def take_turn(self, prompt, deadline_s):
        self.asked.append(prompt)
        return LeaderResult(copy.deepcopy(self.answer), latency_s=1.0, usage={}, cost_usd=0.0)


# -- the forces file ---------------------------------------------------------------

class Squadded:
    """A scripted side that builds infantry, to see them written and read back."""
    kind = None
    log = None

    def __init__(self, entries, designs=(TANK, SQUAD)):
        self.entries, self.designs = entries, designs

    def build(self, catalog, arena, side):
        return build(*self.entries, designs=self.designs)

    def command(self, view):
        return None


def test_forces_json_round_trips_with_squads_and_without(tmp_path):
    specs = {side: {"kind": "scripted", "strategy": "steady"} for side in SIDES}
    entries = {"a": [{"design": "Tank"}, {"design": "Riflemen", "count": 2}, {"design": "Tank"}],
               "b": [{"design": "Tank", "count": 2}]}
    designs = {"a": (TANK, SQUAD), "b": (TANK,)}
    commanders = {side: Squadded(entries[side], designs[side]) for side in SIDES}
    run = runner.create_battle(tmp_path, "r", 3, specs, commanders)
    saved = read_json(run / "forces.json")
    assert {"squad_specs", "squads"} <= set(saved["a"]) and not {"squad_specs", "squads"} & set(saved["b"])
    assert set(saved["a"]["designs"]) == {"Tank"} and set(saved["a"]["specs"]) == {"Tank"}
    assert [m["id"] for m in saved["a"]["machines"]] == ["a1", "a4"]
    assert [m["id"] for m in saved["a"]["squads"]] == ["a2", "a3"]
    assert saved["a"]["squad_specs"]["Riflemen"]["design"] == {"name": "Riflemen", "hull": "squad", "weapon": "rifles"}
    assert saved["a"]["squad_specs"]["Riflemen"]["kind"]["men"][1] == "mg"
    for side in SIDES:
        made = check_force(CATALOG, ARENA, side, build(*entries[side], designs=designs[side]))
        again = runner._force_in(side, saved[side])
        assert again == made and again.squad_specs == made.squad_specs and again.squads == made.squads
        assert runner._as_read(runner._force_out(again)) == {k: saved[side][k] for k in runner._force_out(again)}
    # a battle without squads writes the keys it always had
    plain = runner.create_battle(tmp_path, "p", 3, specs, {side: Squadded([{"design": "Tank"}], (TANK,)) for side in SIDES})
    assert set(read_json(plain / "forces.json")["a"]) == {"raw", "designs", "specs", "machines", "rejections",
                                                          "plan"}


def test_load_world_takes_a_battle_with_and_without_squads(tmp_path, monkeypatch):
    seen = {}

    def new_world(catalog, arena, forces, seed):
        seen.update(forces)
        return World(seed, catalog, arena, {}, {})
    monkeypatch.setattr("frontlines.battle.sim.new_world", new_world)
    specs = {side: {"kind": "scripted", "strategy": "steady"} for side in SIDES}
    run = runner.create_battle(tmp_path, "r", 3, specs, {"a": Squadded([{"design": "Riflemen"}]),
                                                          "b": Squadded([{"design": "Tank"}])})
    runner.load_world(run, 0)
    assert seen["a"].squads[0]["id"] == "a1" and "Riflemen" in seen["a"].squad_specs and seen["b"].squads == []
    # an old battle: parts.json without the tables, forces.json without the keys
    parts_file = read_json(run / "parts.json")
    del parts_file["squads"], parts_file["small_arms"]
    old = tmp_path / "r" / "parts.json"
    from frontlines.storage import atomic_write_json
    atomic_write_json(old, parts_file)
    saved = read_json(run / "forces.json")
    del saved["a"]["squads"], saved["a"]["squad_specs"]
    saved["a"]["machines"] = []
    atomic_write_json(run / "forces.json", saved)
    world = runner.load_world(run, 0)
    assert "squads" not in world.catalog and seen["a"].squads == [] and seen["a"].squad_specs == {}


# -- the command line --------------------------------------------------------------

def test_the_battle_lines_count_and_name_squads():
    from frontlines import cli
    state = {"tick": 600, "hill": {"side": None, "clock": 0.0}, "machines": [
        {"side": "a", "status": "fighting"}, {"side": "b", "status": "destroyed"}],
        "squads": [{"side": "a", "status": "fighting"}, {"side": "b", "status": "fighting"},
                   {"side": "b", "status": "abandoned"}]}
    data = {"round": 3, "state": state, "orders": {}, "events": [
        {"type": "status", "unit": "b3", "status": "abandoned", "by": "a2"},
        {"type": "status", "unit": "b1", "status": "destroyed", "by": None}]}
    lost: set = set()
    line = cli._round_line(data, lost)
    assert "fighting a 2 b 1" in line and "b3 abandoned by a2" in line and lost == {"b1", "b3"}
    del state["squads"]
    assert "fighting a 1 b 0" in cli._round_line({**data, "events": []}, set())
    force = {"machines": [{"id": "a1", "design": "Tank"}, {"id": "a4", "design": "Tank"}],
             "squads": [{"id": "a2", "design": "Riflemen"}, {"id": "a3", "design": "Riflemen"}],
             "model": {"missed": None}}
    assert cli._built(force) == "2 Tank, 2 Riflemen"
    del force["squads"]
    assert cli._built(force) == "2 Tank"
