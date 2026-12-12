"""Leader-designed units, part B1: turn resolution and fog (docs/contracts.md
19.2, 19.3, 19.5, 19.6): the engine's checks, the two events, a design
unit's stats in every step that reads them, the T+1 rule, a retired design's
build, ``enemy_designs``, and whole games with designs on and off."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines.designs import with_designs
from frontlines.engine.combat import _power
from frontlines.engine.resolve import resolve_turn
from frontlines.fog import update_beliefs, visible_regions
from frontlines.model import BuildItem, GameState, Settings, load_default_catalog
from frontlines.orders import ValidOrders, validate_orders
from frontlines.tech import unit_bonus

from command_world import A, B, CALM, MAP
from designs_world import DESIGNS, FORTRESS, NO_DESIGNS, TANK12, U, design, dstate

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FOG = replace(DESIGNS, fog=True)


def play(state, raw_a=None, raw_b=None, settings=DESIGNS):
    """Validate each nation's orders on ``state`` and resolve the turn;
    validation must accept everything."""
    orders = {}
    for nation_id, raw in ((A, raw_a), (B, raw_b)):
        if raw is None:
            orders[nation_id] = None
            continue
        valid, rejected = validate_orders(state, MAP, CALM, settings, nation_id, raw)
        assert rejected == []
        orders[nation_id] = valid
    return resolve_turn(state, MAP, CALM, settings, orders)


def of_type(events, kind):
    return [event for event in events if event["type"] == kind]


# ---------------------------------------------------------------------------
# Settings against the state
# ---------------------------------------------------------------------------

def test_the_settings_and_the_state_must_agree():
    state = dstate()
    state.nations[B].designs = None
    with pytest.raises(ValueError, match="designs on"):
        resolve_turn(state, MAP, CALM, DESIGNS, {})
    state = dstate(NO_DESIGNS)
    state.nations[A].designs = {}
    with pytest.raises(ValueError, match="designs off"):
        resolve_turn(state, MAP, CALM, NO_DESIGNS, {})
    with pytest.raises(ValueError):
        resolve_turn(dstate(), MAP, CALM, replace(DESIGNS, tech=False), {})


# ---------------------------------------------------------------------------
# Step 1: retire, design, events
# ---------------------------------------------------------------------------

def test_a_design_is_made_the_fee_paid_and_the_event_written():
    state = dstate(points=(60, 100), turn=3)
    result = play(state, {"design": [TANK12]})
    new = result.state
    assert new.nations[A].designs == {"ardenia_d1": design(turn=4)}
    made = of_type(result.events, "design_made")
    assert made == [{"type": "design_made", "nation": A, "design": "ardenia_d1",
                     "name": "Assault tank", "base": "tank", "attack": 12, "defense": 1,
                     "speed": 2, "max_strength": 12, "cost": 30, "fee": 20}]
    assert list(made[0]) == ["type", "nation", "design", "name", "base", "attack",
                             "defense", "speed", "max_strength", "cost", "fee"]
    # The fee is all that is paid.
    plain = play(dstate(points=(60, 100), turn=3)).state
    assert new.nations[A].production_points == plain.nations[A].production_points - 20
    # The input state is untouched.
    assert state.nations[A].designs == {} and state.nations[A].production_points == 60


def test_the_fee_comes_off_before_the_builds():
    state = dstate(points=(50, 100))
    result = play(state, {"design": [FORTRESS],
                          "builds": [{"unit_type": "infantry", "region": "r01", "count": 3}]})
    starts = of_type(result.events, "build_started")
    assert len(starts) == 3
    kinds = [event["type"] for event in result.events]
    assert kinds.index("design_made") < kinds.index("build_started")


def test_retire_then_design_in_one_turn_at_three_in_use():
    three = {f"ardenia_d{n}": design(name=f"D{n}") for n in (1, 2, 3)}
    state = dstate(designs={A: three}, turn=5)
    result = play(state, {"retire_design": "D2", "design": [TANK12]})
    designs = result.state.nations[A].designs
    assert designs["ardenia_d2"].retired == 6
    assert designs["ardenia_d4"] == design(turn=6)
    assert sorted(k for k, d in designs.items() if d.retired is None) == [
        "ardenia_d1", "ardenia_d3", "ardenia_d4"]
    retired = of_type(result.events, "design_retired")
    assert retired == [{"type": "design_retired", "nation": A, "design": "ardenia_d2"}]
    assert list(retired[0]) == ["type", "nation", "design"]
    kinds = [event["type"] for event in result.events]
    assert kinds.index("design_retired") < kinds.index("design_made")


def test_ids_are_never_reused():
    state = dstate(designs={A: {"ardenia_d1": design(name="One", retired=1),
                                "ardenia_d2": design(name="Two", retired=1)}})
    result = play(state, {"design": [TANK12]})
    assert "ardenia_d3" in result.state.nations[A].designs


def test_design_and_research_order():
    state = dstate()
    result = play(state, {"research": {"armor": 5}, "design": [TANK12]})
    kinds = [event["type"] for event in result.events]
    assert kinds.index("research_set") < kinds.index("design_made")


def test_both_nations_design_in_nation_order():
    result = play(dstate(), {"design": [TANK12]}, {"design": [FORTRESS]})
    assert [e["nation"] for e in of_type(result.events, "design_made")] == [A, B]
    assert list(result.state.nations[B].designs) == ["valmark_d1"]


# ---------------------------------------------------------------------------
# The engine's checks (19.4)
# ---------------------------------------------------------------------------

def forged(**fields) -> ValidOrders:
    return ValidOrders(**fields)


@pytest.mark.parametrize("state_kw, orders, match", [
    ({"settings": NO_DESIGNS}, {"design": design()}, "without designs"),
    ({"settings": NO_DESIGNS}, {"retire_design": "ardenia_d1"}, "without designs"),
    ({}, {"design": design(attack=13)}, "validation refuses"),
    ({}, {"design": design(name="Tank")}, "validation refuses"),
    ({}, {"design": design(base="medium_tank", attack=10, defense=6, max_strength=14,
                           cost=38)}, "validation refuses"),
    ({}, {"design": design(cost=1)}, "prices"),
    ({}, {"design": design(turn=7)}, "prices"),
    ({"designs": {A: {f"ardenia_d{n}": design(name=f"D{n}") for n in (1, 2, 3)}}},
     {"design": design()}, "in use"),
    ({"points": (19, 100)}, {"design": design()}, "cannot pay 20"),
    ({}, {"retire_design": "ardenia_d1"}, "not one of its designs"),
    ({"designs": {B: {"valmark_d1": design()}}}, {"retire_design": "valmark_d1"},
     "not one of its designs"),
    ({"designs": {A: {"ardenia_d1": design(retired=0)}}}, {"retire_design": "ardenia_d1"},
     "already retired"),
    ({"designs": {A: {"ardenia_d1": design(retired=0)}}},
     {"builds": [("ardenia_d1", "r01")]}, "retired"),
    ({"designs": {A: {"ardenia_d1": design()}}},
     {"retire_design": "ardenia_d1", "builds": [("ardenia_d1", "r01")]}, "retired"),
    ({"designs": {B: {"valmark_d1": design()}}},
     {"builds": [("valmark_d1", "r01")]}, "not one of its designs"),
    ({}, {"design": design(), "builds": [("ardenia_d1", "r01")]}, "unknown unit type"),
])
def test_the_engine_raises_for_what_validation_refuses(state_kw, orders, match):
    state = dstate(**state_kw)
    settings = state_kw.get("settings", DESIGNS)
    with pytest.raises(ValueError, match=match):
        resolve_turn(state, MAP, CALM, settings, {A: forged(**orders), B: None})


def test_the_engine_takes_a_name_already_used_as_validation_does():
    state = dstate(designs={A: {"ardenia_d1": design(retired=0)}})
    with pytest.raises(ValueError, match="already have a design named"):
        resolve_turn(state, MAP, CALM, DESIGNS, {A: forged(design=design(turn=1)), B: None})


# ---------------------------------------------------------------------------
# The T+1 rule and builds
# ---------------------------------------------------------------------------

def test_a_design_is_built_from_the_turn_after_it_was_made():
    state = dstate(points=(200, 200))
    build = {"unit_type": "ardenia_d1", "region": "r01", "count": 1}
    valid, rejected = validate_orders(state, MAP, CALM, DESIGNS, A,
                                      {"design": [TANK12], "builds": [build]})
    assert [r["reason"] for r in rejected] == [
        "ardenia_d1 is the design you make this turn; build it from next turn"]
    first = resolve_turn(state, MAP, CALM, DESIGNS, {A: valid, B: None}).state
    second = play(first, {"builds": [build]})
    started = of_type(second.events, "build_started")
    assert started == [{"type": "build_started", "nation": A, "unit_type": "ardenia_d1",
                        "region": "r01", "cost": 30, "manpower": 6}]
    assert second.state.build_queue[-1] == BuildItem(A, "ardenia_d1", "r01", 2)
    state = second.state
    for _ in range(2):
        result = play(state)
        state = result.state
    built = [e for e in of_type(result.events, "unit_built") if e["unit_type"] == "ardenia_d1"]
    assert len(built) == 1
    unit = state.units[built[0]["unit"]]
    assert unit.type == "ardenia_d1" and unit.strength == 12.0
    data = state.to_dict()
    assert GameState.from_dict(json.loads(json.dumps(data))).to_dict() == data


def test_a_retired_designs_queued_build_appears_and_its_units_live_on():
    own = {"ardenia_d1": design(name="Fortress infantry", base="infantry", attack=1,
                                defense=7, speed=1, max_strength=15, cost=12, retired=1)}
    state = dstate(designs={A: own}, turn=2,
                   units=[U("u1", A, "r08", "ardenia_d1", strength=11.0),
                          U("u2", B, "r06")])
    state.build_queue = [BuildItem(A, "ardenia_d1", "r02", 1)]
    result = play(state)
    built = of_type(result.events, "unit_built")
    assert [(e["unit_type"], e["region"]) for e in built] == [("ardenia_d1", "r02")]
    new = result.state
    assert new.units[built[0]["unit"]].strength == 15.0       # the design's max
    assert new.units["u1"].strength == 12.0                   # recovers past infantry's 10
    assert new.nations[A].designs["ardenia_d1"].retired == 1


# ---------------------------------------------------------------------------
# A design unit's stats wherever they are read
# ---------------------------------------------------------------------------

def test_combat_power_reads_the_design():
    own = {"ardenia_d1": design()}                     # tank, attack 12, defense 1
    state = dstate(designs={A: own})
    merged = with_designs(CALM, state)
    unit = U("u1", A, "r03", "ardenia_d1", strength=6.0)
    region = MAP.regions["r04"]
    assert _power([unit], merged, region, "clash", True, 1) == pytest.approx(12 * 0.5)
    assert _power([unit], merged, region, "assault", False, 1) == pytest.approx(1 * 0.5)
    base = U("u2", A, "r03", "tank", strength=6.0)
    assert _power([base], merged, region, "clash", True, 1) == pytest.approx(8 * 0.5)


def test_speed_reads_the_design():
    own = {"ardenia_d1": design(name="Fast infantry", base="infantry", attack=1,
                                defense=3, speed=2, max_strength=10, cost=10)}
    units = [U("u1", A, "r08", "ardenia_d1", move="r02"),
             U("u2", A, "r08", "infantry", move="r02"),
             U("u3", B, "r06")]
    result = play(dstate(designs={A: own}, units=units))
    assert result.state.units["u1"].region == "r02"
    assert result.state.units["u2"].region == "r01"


def test_sight_reads_the_design():
    own = {"ardenia_d1": design(name="Scouts", base="cavalry", attack=4, defense=2,
                                speed=2, max_strength=8, cost=12)}
    state = dstate(FOG, designs={A: own}, units=[U("u1", A, "r03", "ardenia_d1"),
                                                 U("u2", B, "r06")])
    merged = with_designs(CALM, state)
    assert {"r04", "r05"} <= visible_regions(state, MAP, merged, A, [])
    beliefs = update_beliefs(None, state, MAP, CALM, FOG, [])
    assert "r05" in beliefs[A]["visible"] and "r07" not in beliefs[A]["visible"]


def test_the_tech_bonus_reads_the_bases_field():
    state = dstate(designs={A: {"ardenia_d1": design()}}, levels={A: {"armor": 2}})
    merged = with_designs(CALM, state)
    tech = state.nations[A].tech
    assert unit_bonus(merged, tech, "ardenia_d1") == unit_bonus(merged, tech, "tank") > 1.0


def test_recovery_is_capped_at_the_designs_max():
    own = {"ardenia_d1": design(name="Big", base="infantry", attack=3, defense=5, speed=1,
                                max_strength=15, cost=14),
           "ardenia_d2": design(name="Small", base="infantry", attack=4, defense=7,
                                speed=1, max_strength=5, cost=10)}
    units = [U("u1", A, "r08", "ardenia_d1", strength=14.5),
             U("u2", A, "r01", "ardenia_d2", strength=4.0),
             U("u3", A, "r02", "ardenia_d2", strength=5.0),
             U("u4", B, "r06")]
    new = play(dstate(designs={A: own}, units=units)).state
    assert new.units["u1"].strength == 15.0
    assert new.units["u2"].strength == 5.0
    assert new.units["u3"].strength == 5.0


def test_a_requirement_is_the_bases():
    own = {"ardenia_d1": design(name="Medium", base="medium_tank", attack=10, defense=6,
                                max_strength=14, cost=38)}
    state = dstate(designs={A: own}, levels={A: {"armor": 1}})
    result = play(state, {"builds": [{"unit_type": "ardenia_d1", "region": "r01"}]})
    assert of_type(result.events, "build_started")[0]["cost"] == 38


# ---------------------------------------------------------------------------
# Fog (19.6)
# ---------------------------------------------------------------------------

THEIRS = {"valmark_d1": design(name="Their tank"),
          "valmark_d2": design(name="Hidden", base="medium_tank", attack=10, defense=6,
                               max_strength=14, cost=38)}


def test_enemy_designs_are_added_on_first_sight_and_kept():
    units = [U("u1", A, "r03"), U("u2", B, "r04", "valmark_d1"), U("u3", B, "r07", "valmark_d2")]
    state = dstate(FOG, designs={B: THEIRS}, units=units, turn=3)
    beliefs = update_beliefs(None, state, MAP, CALM, FOG, [])
    entry = {"id": "valmark_d1", "name": "Their tank", "base": "tank", "attack": 12,
             "defense": 1, "speed": 2, "max_strength": 12, "seen_turn": 3}
    assert beliefs[A]["enemy_designs"] == [entry]
    assert list(beliefs[A]) [-1] == "enemy_designs"
    assert list(beliefs[A]["enemy_designs"][0]) == ["id", "name", "base", "attack",
                                                    "defense", "speed", "max_strength",
                                                    "seen_turn"]
    # Valmark sees nothing of Ardenia's (it has none) and never its own.
    assert beliefs[B]["enemy_designs"] == []
    # Out of sight, retired, many turns later: kept with its first sighting.
    state.units["u2"].region = "r06"
    state.turn = 40
    state.nations[B].designs["valmark_d1"].retired = 20
    later = update_beliefs(beliefs, state, MAP, CALM, FOG, [])
    assert later[A]["enemy_designs"] == [entry]
    assert later[A]["enemy_units"] == []
    # The second comes in when it is seen, after the first, by number.
    state.units["u3"].region = "r04"
    again = update_beliefs(later, state, MAP, CALM, FOG, [])
    assert [e["id"] for e in again[A]["enemy_designs"]] == ["valmark_d1", "valmark_d2"]
    assert again[A]["enemy_designs"][1]["seen_turn"] == 40
    assert again[A]["enemy_designs"][0]["seen_turn"] == 3


def test_a_unit_only_remembered_adds_nothing():
    units = [U("u1", A, "r03"), U("u2", B, "r07", "valmark_d1")]
    state = dstate(FOG, designs={B: THEIRS}, units=units, turn=2)
    prev = {A: {"enemy_units": [{"id": "u2", "type": "valmark_d1", "region": "r05",
                                 "strength": 12.0, "seen_turn": 1}]}}
    beliefs = update_beliefs(prev, state, MAP, CALM, FOG, [])
    assert [e["id"] for e in beliefs[A]["enemy_units"]] == ["u2"]
    assert beliefs[A]["enemy_designs"] == []


def test_unreadable_entries_are_dropped():
    state = dstate(FOG, designs={B: THEIRS}, units=[U("u1", A, "r01"), U("u2", B, "r06")])
    good = {"id": "valmark_d1", "name": "x", "seen_turn": 1}
    prev = {A: {"enemy_designs": [5, {"id": "tank", "seen_turn": 1},
                                  {"id": "valmark_d2", "seen_turn": "1"}, good]}}
    assert update_beliefs(prev, state, MAP, CALM, FOG, [])[A]["enemy_designs"] == [good]


def test_a_seen_designs_requirement_raises_enemy_tech_min():
    units = [U("u1", A, "r03"), U("u2", B, "r04", "valmark_d2")]
    state = dstate(FOG, designs={B: THEIRS}, units=units, turn=2)
    beliefs = update_beliefs(None, state, MAP, CALM, FOG, [])
    assert beliefs[A]["enemy_tech_min"]["armor"] == {"level": 1, "seen_turn": 2}


def test_without_fog_or_designs_there_is_no_key():
    units = [U("u1", A, "r03"), U("u2", B, "r04", "valmark_d1")]
    assert update_beliefs(None, dstate(designs={B: THEIRS}, units=units), MAP, CALM,
                          DESIGNS, []) == {}
    off = replace(FOG, designs=False)
    beliefs = update_beliefs(None, dstate(off), MAP, CALM, off, [])
    assert "enemy_designs" not in beliefs[A]


# ---------------------------------------------------------------------------
# Whole games
# ---------------------------------------------------------------------------

def _short_game(root, designs_on: bool, turns: int = 6):
    from frontlines.leaders.base import make_leader
    from frontlines.mapgen import generate_map
    from frontlines.runner import create_run, run_game
    seed = 42
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    ids = tuple(sorted(n.id for n in gm.nations))
    st = Settings(seed=seed, max_turns=turns, fog=True, memory=True, economy=True,
                  supply=True, tech=True, navy=True, command=True, command_nations=ids,
                  adviser_nations=ids, collapse=True, peace=True, designs=designs_on)
    first, second = (n.id for n in gm.nations)
    specs = {first: {"kind": "scripted", "strategy": "aggressor"},
             second: {"kind": "scripted", "strategy": "balanced"}}
    catalog = load_default_catalog()
    run_dir = create_run(root, "g", gm, catalog, st, specs, specs, specs)
    count = max(1, int(catalog.rule("command_max_generals")))
    run_game(run_dir, {nid: make_leader(spec, nid, seed) for nid, spec in specs.items()},
             generals={nid: [make_leader(spec, nid, seed) for _ in range(count)]
                       for nid, spec in specs.items()},
             advisers={nid: make_leader(spec, nid, seed) for nid, spec in specs.items()})
    return run_dir


def test_a_game_with_designs_off_writes_stage_as_files(tmp_path):
    run_dir = _short_game(tmp_path, False)
    assert run_dir.catalog_path.read_bytes() == (FIXTURES / "catalog_phase7a.json").read_bytes()
    manifest = json.loads((run_dir.path / "run.json").read_text(encoding="utf-8"))
    assert "designs" not in manifest["settings"]
    for path in sorted((run_dir.path / "turns").glob("turn_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert all("designs" not in nation for nation in data["state"]["nations"].values())
        assert all("enemy_designs" not in beliefs for beliefs in data["beliefs"].values())
        assert not [e for e in data.get("record", {}).get("events", [])
                    if e.get("type", "").startswith("design")]


def test_a_game_with_designs_on_plays(tmp_path):
    run_dir = _short_game(tmp_path, True)
    manifest = json.loads((run_dir.path / "run.json").read_text(encoding="utf-8"))
    assert manifest["settings"]["designs"] is True
    catalog = json.loads(run_dir.catalog_path.read_text(encoding="utf-8"))
    assert catalog["rules"]["design_cost"] == 20
    turns = sorted((run_dir.path / "turns").glob("turn_*.json"))
    assert len(turns) >= 2
    for path in turns:
        data = json.loads(path.read_text(encoding="utf-8"))
        # The scripted designers (19.10, B3) make one design each on turn 1.
        for nation_id, nation in data["state"]["nations"].items():
            if data["turn"] == 0:
                assert nation["designs"] == {}
            else:
                assert list(nation["designs"]) == [f"{nation_id}_d1"]
                assert nation["designs"][f"{nation_id}_d1"]["turn"] == 1
        for beliefs in data["beliefs"].values():
            assert isinstance(beliefs["enemy_designs"], list)


def test_designs_made_and_fought_over_several_turns_are_deterministic():
    def run() -> list[dict]:
        units = [U("u1", A, "r03"), U("u2", A, "r02"), U("u3", B, "r04"), U("u4", B, "r05")]
        state = dstate(FOG, points=(200, 200), designs={}, units=units)
        files = []
        orders_by_turn = [
            ({"design": [TANK12]}, {"design": [FORTRESS]}),
            ({"builds": [{"unit_type": "ardenia_d1", "region": "r01"}],
              "unit_orders": [{"unit_ids": ["u1"], "action": "move", "target": "r04"}]},
             {"builds": [{"unit_type": "valmark_d1", "region": "r06", "count": 2}]}),
            ({}, {"retire_design": "valmark_d1", "design": [dict(TANK12, name="Second")]}),
            ({}, {}), ({}, {}),
            ({"unit_orders": [{"unit_ids": ["u1", "u2"], "action": "move",
                               "target": "r04"}]}, {}),
            ({}, {}),
        ]
        beliefs = update_beliefs(None, state, MAP, CALM, FOG, [])
        for raw_a, raw_b in orders_by_turn:
            orders = {}
            for nation_id, raw in ((A, raw_a), (B, raw_b)):
                valid, _ = validate_orders(state, MAP, CALM, FOG, nation_id, raw)
                orders[nation_id] = valid
            result = resolve_turn(state, MAP, CALM, FOG, orders)
            state = result.state
            beliefs = update_beliefs(beliefs, state, MAP, CALM, FOG, result.events)
            files.append(json.loads(json.dumps({"state": state.to_dict(),
                                                "events": result.events,
                                                "beliefs": beliefs})))
        return files

    first = run()
    assert first == run()
    last = first[-1]
    assert set(last["state"]["nations"][B]["designs"]) == {"valmark_d1", "valmark_d2"}
    assert last["state"]["nations"][B]["designs"]["valmark_d1"]["retired"] == 3
    types = {u["type"] for u in last["state"]["units"]}
    assert "ardenia_d1" in types and "valmark_d1" in types
