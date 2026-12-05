import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.leaders.scripted import MESSAGES, STRATEGIES, STYLES, ScriptedLeader, _Planner
from frontlines.mapgen import generate_map
from frontlines.model import (
    BuildItem,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    UnitOrder,
    load_default_catalog,
    rng_for,
)
from frontlines.orders import validate_orders
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from frontlines.storage import RunDir

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "sample_run"
NATIONS = ("ardenia", "valmark")


@pytest.fixture(scope="module")
def run():
    run_dir = RunDir(FIXTURE)
    game_map = run_dir.load_map()
    catalog = run_dir.load_catalog()
    settings = Settings.from_dict(run_dir.read_manifest()["settings"])
    turns = [run_dir.read_turn(n) for n in range(6)]
    states = [GameState.from_dict(t["state"]) for t in turns]
    return game_map, catalog, settings, turns, states


def play(strategy, state, game_map, catalog, settings, nation, record=None, seed=42):
    briefing = build_briefing(state, game_map, catalog, settings, nation, record)
    result = ScriptedLeader(strategy, nation, seed).take_turn(briefing, 30.0)
    valid, rejections = validate_orders(state, game_map, catalog, settings, nation,
                                        result.orders)
    return result, valid, rejections


def hand_state(game_map, units, points=20, owners=None, turn=5):
    """A state on ``game_map`` with the given (nation, type, region, strength) units."""
    catalog = load_default_catalog()
    state = GameState(
        turn=turn, date="1918-06", status="running", outcome=None,
        nations={n.id: NationState(points, 0) for n in game_map.nations},
        owners=dict(owners or {rid: r.owner for rid, r in game_map.regions.items()}),
        units={}, build_queue=[], next_unit_seq=1)
    for nation, unit_type, region, strength in units:
        unit = state.new_unit(nation, unit_type, region, catalog)
        if strength is not None:
            unit.strength = float(strength)
    return state


def grid_map(columns=6, rows=5) -> GameMap:
    terrains = ["plains", "forest", "plains", "hills", "urban", "plains", "mountains"]
    regions = {}
    for row in range(rows):
        for column in range(columns):
            index = row * columns + column
            rid = f"r{index + 1:02d}"
            neighbors = sorted(
                f"r{r * columns + c + 1:02d}"
                for r, c in ((row - 1, column), (row + 1, column),
                             (row, column - 1), (row, column + 1))
                if 0 <= r < rows and 0 <= c < columns)
            regions[rid] = Region(
                id=rid, name=f"Place{index + 1}", terrain=terrains[index % len(terrains)],
                neighbors=neighbors, resources={"production": 1 + index % 4},
                capacity=3 + index % 3,
                owner="ardenia" if column < columns // 2 else "valmark",
                city=index % 5 == 0)
    west = f"r{(rows // 2) * columns + 1:02d}"
    east = f"r{(rows // 2) * columns + columns:02d}"
    regions[west].city = regions[east].city = True
    game_map = GameMap(
        name="Grid", seed=None, width=1000, height=700,
        nations=[NationDef("ardenia", "Ardenia", "#b5483a", west),
                 NationDef("valmark", "Valmark", "#3a6ea5", east)],
        regions=regions, starting_units=None)
    game_map.validate()
    return game_map


def targets_of(orders):
    return {uid: item["target"] for item in orders["unit_orders"]
            for uid in item["unit_ids"] if item["action"] == "move"}


# ---------------------------------------------------------------------------
# Every strategy: legal, deterministic, well-formed
# ---------------------------------------------------------------------------

def test_fixture_states_give_valid_orders(run):
    game_map, catalog, settings, turns, states = run
    for n in range(5):
        for nation in NATIONS:
            for strategy in STRATEGIES:
                result, valid, rejections = play(strategy, states[n], game_map, catalog,
                                                 settings, nation, turns[n]["record"])
                assert rejections == [], (n, nation, strategy, rejections)
                again, _, _ = play(strategy, states[n], game_map, catalog, settings, nation,
                                   turns[n]["record"])
                assert again.orders == result.orders
                assert isinstance(result, LeaderResult)
                assert result.missed_deadline is False and result.miss_reason is None
                assert result.latency_s == 0.0 and result.cost_usd == 0.0
                assert set(result.usage.values()) == {0}
                commentary = result.orders["commentary"]
                assert 0 < len(commentary) <= 500 and commentary.count(".") == 1
                json.dumps(result.orders, allow_nan=False)


def test_grid_states_give_valid_orders():
    catalog = load_default_catalog()
    game_map = grid_map()
    for seed in (1, 2, 3):
        settings = Settings(seed=seed)
        state = initial_state(game_map, catalog, settings)
        for nation in NATIONS:
            for strategy in STRATEGIES:
                result, valid, rejections = play(strategy, state, game_map, catalog,
                                                 settings, nation, seed=seed)
                assert rejections == [], (seed, nation, strategy, rejections)
                if strategy != "turtle":
                    assert valid.unit_orders or valid.builds


def test_leader_attributes():
    leader = ScriptedLeader("balanced", "ardenia", 7)
    assert leader.kind == "scripted"
    assert leader.model is None
    with pytest.raises(ValueError):
        ScriptedLeader("reckless", "ardenia", 7)


def test_seed_changes_only_random_choices(run):
    game_map, catalog, settings, turns, states = run
    builds = set()
    for seed in range(12):
        result, _, rejections = play("aggressor", states[0], game_map, catalog, settings,
                                     "ardenia", seed=seed)
        assert rejections == []
        builds.add(json.dumps(result.orders["builds"]))
    assert len(builds) > 1


def test_units_with_failed_attack_orders_get_a_new_order(run):
    # In state 1 Ardenia's u3, u4, u5 and u7 still have move orders into enemy
    # regions after their attacks failed; they are too weak to attack again.
    game_map, catalog, settings, turns, states = run
    for strategy in STRATEGIES:
        result, valid, _ = play(strategy, states[1], game_map, catalog, settings, "ardenia",
                                turns[1]["record"])
        for uid in ("u3", "u4", "u7"):
            order = valid.unit_orders.get(uid, states[1].units[uid].order)
            assert order.type == "hold" or states[1].owners[order.target] == "ardenia", \
                (strategy, uid, order)


# ---------------------------------------------------------------------------
# Strategy behaviour on hand-built states (fixture map)
#
#     r01 r02 | r03 r04        Ardenia: r01 r02 r05 r06 r09 r10, capital r05
#     r05 r06 | r07 r08        Valmark: r03 r04 r07 r08 r11 r12, capital r08
#     r09 r10 | r11 r12
# ---------------------------------------------------------------------------

def test_aggressor_attacks_weak_defence_toward_capital(run):
    game_map, catalog, settings, _, _ = run
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "tank", "r06", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "artillery", "r06", None),
        ("ardenia", "infantry", "r10", None),
        ("valmark", "infantry", "r07", 3.0),
        ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r11", None),
        ("valmark", "infantry", "r11", None),
    ])
    result, valid, rejections = play("aggressor", state, game_map, catalog, settings, "ardenia")
    assert rejections == []
    moves = targets_of(result.orders)
    # Kessel (r07) is the weak region on the shortest way to Valgrad.
    attackers = [uid for uid, target in moves.items() if target == "r07"]
    assert attackers
    assert "r07" in result.orders["commentary"]
    # A garrison stays in Halden.
    staying = [u for u in state.units_in("r05", "ardenia")
               if valid.unit_orders.get(u.id, u.order).type == "hold"]
    assert len(staying) >= 1


def test_aggressor_takes_undefended_capital(run):
    game_map, catalog, settings, _, _ = run
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    owners["r07"] = "ardenia"
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "cavalry", "r07", None),
        ("ardenia", "infantry", "r07", None),
        ("valmark", "infantry", "r12", None),
    ], owners=owners)
    result, _, rejections = play("aggressor", state, game_map, catalog, settings, "ardenia")
    assert rejections == []
    assert "r08" in targets_of(result.orders).values()


def test_aggressor_masses_toward_enemy_capital(run):
    game_map, catalog, settings, _, _ = run
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r01", None),
        ("ardenia", "infantry", "r09", None),
        ("ardenia", "infantry", "r05", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "infantry", "r03", None),
        ("valmark", "infantry", "r03", None),
        ("valmark", "infantry", "r11", None),
        ("valmark", "infantry", "r11", None),
        ("valmark", "infantry", "r11", None),
    ])
    result, _, rejections = play("aggressor", state, game_map, catalog, settings, "ardenia")
    assert rejections == []
    moves = targets_of(result.orders)
    assert moves, "reserves should move up"
    for target in moves.values():
        assert state.owners[target] == "ardenia"   # no attack at these odds
    # Everything moves to regions nearer Valgrad than where it stood.
    hops = {"r01": 3, "r02": 2, "r05": 3, "r06": 2, "r09": 4, "r10": 3}
    for uid, target in moves.items():
        assert hops[target] < hops[state.units[uid].region]


def test_turtle_holds_and_only_retakes(run):
    game_map, catalog, settings, turns, states = run
    for n in range(5):
        for nation in NATIONS:
            result, valid, rejections = play("turtle", states[n], game_map, catalog,
                                             settings, nation, turns[n]["record"])
            lost = {rid for rid, r in game_map.regions.items()
                    if r.owner == nation and states[n].owners[rid] != nation}
            for target in targets_of(result.orders).values():
                assert states[n].owners[target] == nation or target in lost


def test_turtle_retakes_a_lost_region(run):
    game_map, catalog, settings, _, _ = run
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    owners["r10"] = "valmark"
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "tank", "r06", None),
        ("ardenia", "infantry", "r09", None),
        ("ardenia", "artillery", "r09", None),
        ("valmark", "infantry", "r10", 4.0),
        ("valmark", "infantry", "r07", None),
    ], owners=owners)
    result, valid, rejections = play("turtle", state, game_map, catalog, settings, "ardenia")
    assert rejections == []
    moves = targets_of(result.orders)
    assert "r10" in moves.values()
    assert "r07" not in moves.values()
    # Each region the counter-attack starts from keeps a unit.
    for region in ("r06", "r09"):
        assert any(valid.unit_orders.get(u.id, u.order).type == "hold"
                   for u in state.units_in(region, "ardenia"))


def test_turtle_builds_mostly_infantry():
    catalog = load_default_catalog()
    game_map = grid_map()
    counts = {}
    for seed in range(20):
        settings = Settings(seed=seed, starting_points=60)
        state = initial_state(game_map, catalog, settings)
        result, _, rejections = play("turtle", state, game_map, catalog, settings, "ardenia",
                                     seed=seed)
        assert rejections == []
        for item in result.orders["builds"]:
            counts[item["unit_type"]] = counts.get(item["unit_type"], 0) + item["count"]
    assert counts.get("infantry", 0) > sum(counts.values()) / 2
    assert "cavalry" not in counts


def test_aggressor_builds_attack_heavy():
    catalog = load_default_catalog()
    game_map = grid_map()
    counts = {}
    for seed in range(30):
        settings = Settings(seed=seed, starting_points=100)
        state = initial_state(game_map, catalog, settings)
        result, _, rejections = play("aggressor", state, game_map, catalog, settings,
                                     "ardenia", seed=seed)
        assert rejections == []
        for item in result.orders["builds"]:
            counts[item["unit_type"]] = counts.get(item["unit_type"], 0) + item["count"]
    attack_heavy = counts.get("tank", 0) + counts.get("artillery", 0) + counts.get("cavalry", 0)
    assert attack_heavy > counts.get("infantry", 0)


def test_balanced_flanks_a_weak_region(run):
    game_map, catalog, settings, _, _ = run
    # With Kessel (r07) in Ardenian hands, Dunmere (r11) borders both Kessel
    # and Brackford (r10), so it can be attacked from two regions at once.
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    owners["r07"] = "ardenia"
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r07", None),
        ("ardenia", "artillery", "r07", None),
        ("ardenia", "infantry", "r10", None),
        ("ardenia", "artillery", "r10", None),
        ("valmark", "infantry", "r11", None),
        ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r03", None),
        ("valmark", "infantry", "r12", None),
    ], owners=owners)
    result, valid, rejections = play("balanced", state, game_map, catalog, settings, "ardenia")
    assert rejections == []
    attackers = [uid for uid, t in targets_of(result.orders).items() if t == "r11"]
    origins = {state.units[uid].region for uid in attackers}
    assert origins == {"r07", "r10"}
    # Threatened border regions keep a unit.
    for region in ("r07", "r10"):
        assert any(valid.unit_orders.get(u.id, u.order).type == "hold"
                   for u in state.units_in(region, "ardenia")), region


def test_balanced_defends_when_even(run):
    game_map, catalog, settings, _, _ = run
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r01", None),
        ("ardenia", "infantry", "r06", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "tank", "r07", None),
        ("valmark", "infantry", "r08", None),
    ])
    result, _, rejections = play("balanced", state, game_map, catalog, settings, "ardenia")
    assert rejections == []
    moves = targets_of(result.orders)
    assert all(state.owners[t] == "ardenia" for t in moves.values())
    assert "r06" in moves.values()   # reinforces the region facing the tank


def test_jammed_front_still_sees_fighting(run):
    game_map, catalog, settings, _, _ = run
    units = [("ardenia", "infantry", "r05", None)]
    units += [("ardenia", "infantry", "r06", None)] * 4
    units += [("ardenia", "infantry", "r02", None)] * 3
    units += [("ardenia", "infantry", "r10", None)] * 4
    units += [("valmark", "infantry", "r07", None)] * 3
    units += [("valmark", "infantry", "r03", None)] * 2
    units += [("valmark", "infantry", "r11", None)] * 3
    units += [("valmark", "infantry", "r08", None)]
    state = hand_state(game_map, units)
    attacked = 0
    for turn in range(1, 21):
        state.turn = turn - 1
        result, _, rejections = play("aggressor", state, game_map, catalog, settings,
                                     "ardenia")
        assert rejections == []
        if any(state.owners[t] == "valmark" for t in targets_of(result.orders).values()):
            attacked += 1
    assert 0 < attacked < 20


def test_hand_states_both_sides_all_strategies(run):
    # The same hand-built states seen from Valmark's side.
    game_map, catalog, settings, _, _ = run
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r06", 2.0),
        ("ardenia", "infantry", "r05", None),
        ("valmark", "tank", "r07", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "infantry", "r11", None),
        ("valmark", "infantry", "r08", None),
        ("valmark", "cavalry", "r04", None),
    ], points=75)
    for strategy in STRATEGIES:
        result, valid, rejections = play(strategy, state, game_map, catalog, settings,
                                         "valmark")
        assert rejections == []
        if strategy != "turtle":
            assert "r06" in targets_of(result.orders).values(), strategy
        assert valid.builds


def test_unit_cap_respected(run):
    game_map, catalog, _, _, _ = run
    settings = Settings(seed=1, unit_cap=3)
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r06", None),
        ("valmark", "infantry", "r08", None),
    ], points=500)
    for strategy in STRATEGIES:
        result, valid, rejections = play(strategy, state, game_map, catalog, settings,
                                         "ardenia")
        assert rejections == []
        assert len(valid.builds) <= 1


# ---------------------------------------------------------------------------
# Fog of war (contracts 7.9)
# ---------------------------------------------------------------------------

ARDENIA_REGIONS = ("r01", "r02", "r05", "r06", "r09", "r10")


def fog_briefing(state, game_map, nation, visible, enemy_units=(), unit_cap=40, seed=1):
    """A fogged briefing whose beliefs are given by hand: ``visible`` and
    ``enemy_units`` entries (``seen_turn`` below ``state.turn`` = last seen)."""
    catalog = load_default_catalog()
    settings = Settings(seed=seed, fog=True, unit_cap=unit_cap)
    beliefs = {nation: {"visible": sorted(visible), "recon": [],
                        "enemy_units": [dict(u) for u in enemy_units]}}
    return settings, build_briefing(state, game_map, catalog, settings, nation, None,
                                    beliefs=beliefs)


def planner(briefing, strategy):
    return _Planner(briefing, STYLES[strategy], strategy, rng_for(1, briefing.turn, "test"))


def fog_play(strategy, state, game_map, nation, visible, enemy_units=(), unit_cap=40, seed=1):
    settings, briefing = fog_briefing(state, game_map, nation, visible, enemy_units,
                                      unit_cap, seed)
    result = ScriptedLeader(strategy, nation, seed).take_turn(briefing, 30.0)
    valid, rejections = validate_orders(state, game_map, load_default_catalog(), settings,
                                        nation, result.orders)
    return result, valid, rejections


# Orders the scripted leaders gave before phase 2 part 5, with fog off.
PINNED_FOG_OFF = {
    (1, "ardenia", "aggressor"): {
        "unit_orders": [{"unit_ids": ["u2"], "action": "move", "target": "r06"},
                        {"unit_ids": ["u3", "u4", "u5", "u7"], "action": "hold",
                         "target": None}],
        "builds": [],
        "commentary": "Ardenia is pressing toward the enemy capital: moving 1 unit toward "
                      "the front."},
    (3, "valmark", "balanced"): {
        "unit_orders": [{"unit_ids": ["u10", "u19"], "action": "move", "target": "r07"},
                        {"unit_ids": ["u18"], "action": "move", "target": "r09"},
                        {"unit_ids": ["u20"], "action": "move", "target": "r10"}],
        "builds": [{"unit_type": "infantry", "region": "r08", "count": 2}],
        "commentary": "Valmark is holding the line and striking weak points: attacking r09; "
                      "moving 3 units to the front line; building 2 infantry."},
    (2, "ardenia", "turtle"): {
        "unit_orders": [{"unit_ids": ["u2", "u5"], "action": "move", "target": "r10"},
                        {"unit_ids": ["u17"], "action": "hold", "target": None}],
        "builds": [{"unit_type": "infantry", "region": "r05", "count": 3}],
        "commentary": "Ardenia is holding the border: moving 2 units to threatened regions; "
                      "building 3 infantry."},
}


@pytest.mark.parametrize("key", list(PINNED_FOG_OFF), ids=lambda k: f"t{k[0]}-{k[1]}-{k[2]}")
def test_fog_off_orders_are_phase_1s(run, key):
    game_map, catalog, settings, turns, states = run
    assert settings.fog is False
    n, nation, strategy = key
    result, _, rejections = play(strategy, states[n], game_map, catalog, settings, nation,
                                 turns[n]["record"])
    assert rejections == []
    assert result.orders == PINNED_FOG_OFF[key]


def test_fog_off_game_orders_are_pinned(tmp_path):
    """Every order of a whole fog-off game, as phase 1 gave them (sha256 of the
    records' raw orders). A deliberate change to the rules, the catalog, the
    map generator or the fog-off planner changes it: then print the new digest
    and pin it, after checking the change was meant."""
    game_map = generate_map(3, 10)
    settings = Settings(seed=3, max_turns=12)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": "balanced"},
             second: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(tmp_path, "g", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, 3) for nid, spec in specs.items()})
    orders = [run_dir.read_turn(n)["record"]["orders"]
              for n in range(1, manifest["latest_turn"] + 1)]
    assert len(orders) == 8
    digest = hashlib.sha256(json.dumps(orders, sort_keys=True).encode()).hexdigest()
    assert digest == "f6edfcdd1ed6ccfff8b442f6b7903a5a65b8ff6af46eb11c6050be7602252e00"


def test_no_recon_or_message_keys_with_fog_off(run):
    game_map, catalog, settings, turns, states = run
    for n in range(5):
        for nation in NATIONS:
            for strategy in STRATEGIES:
                result, _, _ = play(strategy, states[n], game_map, catalog, settings, nation,
                                    turns[n]["record"])
                assert set(result.orders) == {"unit_orders", "builds", "commentary"}


def test_fogged_orders_always_have_recon_and_message(run):
    game_map, _, _, _, states = run
    state = states[2]
    for nation in NATIONS:
        mine = {u.region for u in state.units_of(nation)}
        visible = {r for r, o in state.owners.items() if o == nation} | mine
        for strategy in STRATEGIES:
            result, _, rejections = fog_play(strategy, state, game_map, nation, visible)
            assert rejections == []
            assert isinstance(result.orders["recon"], list)
            assert result.orders["message"] is None or isinstance(result.orders["message"], str)


def test_unknown_region_assumes_full_infantry(run):
    game_map, _, _, _, _ = run
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "tank", "r06", None),
        ("ardenia", "infantry", "r06", None),
        ("valmark", "infantry", "r08", None),
    ])
    hidden = set(ARDENIA_REGIONS) | {"r03", "r08", "r11"}    # r07, r04, r12 out of sight
    seen = hidden | {"r07"}                                 # r07 seen, and empty
    _, blind = fog_briefing(state, game_map, "ardenia", hidden)
    _, clear = fog_briefing(state, game_map, "ardenia", seen)
    for strategy, count in (("aggressor", 1), ("balanced", 1), ("turtle", 2)):
        p = planner(blind, strategy)
        assumed = p.enemy_in["r07"]
        assert [(u["type"], u["strength"]) for u in assumed] == [("infantry", 10.0)] * count
        assert {"r04", "r12"} <= set(p.enemy_in) and "r03" not in p.enemy_in
        attackers = [p.units[uid] for uid in p.mine_in["r06"]]
        assert p._odds(attackers, "r07") < float("inf")
        assert p._enemy_threat("r06") > 0
        q = planner(clear, strategy)
        assert "r07" not in q.enemy_in
        assert q._odds(attackers, "r07") == float("inf")
        assert q._enemy_threat("r06") == 0
    # The aggressor walks one unit into an empty region it sees, but sends a
    # real force (or nothing) at a region it cannot see.
    walk, _, rejections = fog_play("aggressor", state, game_map, "ardenia", seen)
    assert rejections == []
    assert list(targets_of(walk.orders).values()).count("r07") == 1
    blind_attack, _, rejections = fog_play("aggressor", state, game_map, "ardenia", hidden)
    assert rejections == []
    assert list(targets_of(blind_attack.orders).values()).count("r07") != 1


def test_last_seen_units_are_used_at_face_value(run):
    game_map, _, _, _, _ = run
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "infantry", "r10", None),
    ], turn=5)
    visible = set(ARDENIA_REGIONS) | {"r03", "r11"}
    remembered = [
        {"id": "u90", "type": "tank", "region": "r07", "strength": 7.0, "seen_turn": 3},
        {"id": "u91", "type": "infantry", "region": "r07", "strength": 10.0, "seen_turn": 2},
        {"id": "u92", "type": "infantry", "region": "r08", "strength": 4.0, "seen_turn": 4},
    ]
    _, briefing = fog_briefing(state, game_map, "ardenia", visible, remembered)
    assert [u["id"] for u in briefing.situation["last_seen"]] == ["u90", "u91", "u92"]
    p = planner(briefing, "balanced")
    assert sorted((u["id"], u["strength"]) for u in p.enemy_in["r07"]) == \
        [("u90", 7.0), ("u91", 10.0)]
    assert [u["id"] for u in p.enemy_in["r08"]] == ["u92"]           # no assumed garrison
    assert [u["id"] for u in p.enemy_in["r04"]] == ["assumed:r04:1"]  # nothing known there
    assert p._enemy_threat("r06") > 0
    # "Clearly stronger" counts seen plus last seen, never the assumed units:
    # 40 against 21 is, 40 against nothing known is too, 40 against 31 is not.
    assert p._advantage()
    _, briefing = fog_briefing(state, game_map, "ardenia", visible, remembered[:1])
    assert planner(briefing, "balanced")._advantage()
    more = remembered + [{"id": "u93", "type": "infantry", "region": "r12", "strength": 10.0,
                          "seen_turn": 4}]
    _, briefing = fog_briefing(state, game_map, "ardenia", visible, more)
    assert not planner(briefing, "balanced")._advantage()


def capped_state(game_map, points):
    units = [("ardenia", "infantry", "r05", None), ("ardenia", "infantry", "r06", None),
             ("ardenia", "infantry", "r02", None), ("ardenia", "infantry", "r10", None),
             ("valmark", "infantry", "r07", None), ("valmark", "infantry", "r08", None)]
    return hand_state(game_map, units, points=points)


@pytest.mark.parametrize("strategy", ["aggressor", "balanced"])
def test_recon_targets_the_first_unseen_region_on_the_route(run, strategy):
    # The engine's route from Halden (r05) to Valgrad (r08) is r06, r07, r08.
    game_map, _, _, _, _ = run
    state = capped_state(game_map, 20)
    for visible, target in ((set(ARDENIA_REGIONS), "r07"),
                            (set(ARDENIA_REGIONS) | {"r07"}, "r08"),
                            (set(ARDENIA_REGIONS) | {"r07", "r08"}, None),
                            (set(game_map.regions), None)):
        result, valid, rejections = fog_play(strategy, state, game_map, "ardenia", visible,
                                             unit_cap=4)
        assert rejections == []
        assert result.orders["recon"] == ([{"region": target}] if target else [])
        assert valid.recon == ([target] if target else [])
        if target:
            assert game_map.regions[target].name in result.orders["commentary"]


def test_turtle_recon_targets_the_unseen_region_nearest_its_border(run):
    # Turtle border regions: r02, r06, r10 (facing r03, r07, r11).
    game_map, _, _, _, _ = run
    state = capped_state(game_map, 20)
    for visible, target in ((set(ARDENIA_REGIONS) | {"r07"}, "r03"),       # r03, r11 tie
                            (set(ARDENIA_REGIONS) | {"r03", "r07"}, "r11"),
                            (set(ARDENIA_REGIONS) | {"r03", "r07", "r11"}, "r04"),
                            (set(game_map.regions), None)):
        result, _, rejections = fog_play("turtle", state, game_map, "ardenia", visible,
                                         unit_cap=4)
        assert rejections == []
        assert result.orders["recon"] == ([{"region": target}] if target else [])


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_recon_only_with_points_the_builds_cannot_use(run, strategy):
    game_map, _, _, _, _ = run
    visible = set(ARDENIA_REGIONS)
    # At the unit cap with points to spare: one mission, paid without rejection.
    result, valid, rejections = fog_play(strategy, capped_state(game_map, 20), game_map,
                                         "ardenia", visible, unit_cap=4)
    assert rejections == [] and result.orders["builds"] == [] and len(valid.recon) == 1
    # At the cap but too poor.
    result, _, rejections = fog_play(strategy, capped_state(game_map, 7), game_map,
                                     "ardenia", visible, unit_cap=4)
    assert rejections == [] and result.orders["recon"] == []
    # Below the cap, the points go to units (bought now or saved up for), even
    # when some are left over after this turn's builds.
    for points in (20, 25, 39, 47):
        for seed in range(4):
            result, _, rejections = fog_play(strategy, capped_state(game_map, points),
                                             game_map, "ardenia", visible, seed=seed)
            assert rejections == [] and result.orders["recon"] == [], (points, seed)
    # Below the cap with both cities (r05, r10) taken up by queued builds: the
    # points cannot buy units.
    state = capped_state(game_map, 60)
    state.build_queue = [BuildItem("ardenia", "infantry", city, 1)
                         for city, capacity in (("r05", 6), ("r10", 4)) for _ in range(capacity)]
    result, valid, rejections = fog_play(strategy, state, game_map, "ardenia", visible)
    assert rejections == [] and result.orders["builds"] == [] and len(valid.recon) == 1


def test_messages_are_deterministic_canned_and_sometimes_null(run):
    game_map, _, _, _, _ = run
    state = capped_state(game_map, 20)
    visible = set(ARDENIA_REGIONS)
    names = {r.name for r in game_map.regions.values()}
    for strategy in STRATEGIES:
        sent = []
        for turn in range(30):
            state.turn = turn
            one, _, _ = fog_play(strategy, state, game_map, "ardenia", visible, seed=5)
            two, _, _ = fog_play(strategy, state, game_map, "ardenia", visible, seed=5)
            assert one.orders == two.orders
            sent.append(one.orders["message"])
        texts = [m for m in sent if m is not None]
        assert 0 < len(texts) < len(sent), strategy
        assert len(set(texts)) > 2
        templates = MESSAGES[strategy]
        for text in texts:
            assert len(text) <= 80 and "{" not in text
            assert any(_matches(template, text, names) for template in templates), text
        other = [fog_play(strategy, state, game_map, "ardenia", visible, seed=s)[0]
                 .orders["message"] for s in range(6, 16)]
        assert other != [sent[-1]] * 10


def _matches(template: str, text: str, names: set) -> bool:
    if "{" not in template:
        return template == text
    head, _, rest = template.partition("{")
    tail = rest.partition("}")[2]
    middle = text[len(head):len(text) - len(tail)] if tail else text[len(head):]
    return text.startswith(head) and text.endswith(tail) and middle in names


def test_messages_leave_the_plan_alone(run):
    """The message has its own random stream: the rest of the orders are what
    the planner gives with no message at all."""
    game_map, _, _, _, states = run
    state = states[2]
    for nation in NATIONS:
        visible = {r for r, o in state.owners.items() if o == nation}
        visible |= {n for r in visible for n in game_map.regions[r].neighbors}
        _, briefing = fog_briefing(state, game_map, nation, visible, seed=42)
        for strategy in STRATEGIES:
            orders = ScriptedLeader(strategy, nation, 42).take_turn(briefing, 30.0).orders
            quiet = _Planner(briefing, STYLES[strategy], strategy,
                             rng_for(42, briefing.turn, f"leader:{nation}")).plan()
            assert quiet["message"] is None
            assert {k: v for k, v in orders.items() if k != "message"} == \
                {k: v for k, v in quiet.items() if k != "message"}


def test_a_fogged_scripted_game_has_no_rejections(tmp_path):
    game_map = generate_map(2, 12)
    settings = Settings(seed=2, max_turns=12, unit_cap=12, fog=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": "balanced"},
             second: {"kind": "scripted", "strategy": "turtle"}}
    run_dir = create_run(tmp_path, "g", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, 2) for nid, spec in specs.items()})
    assert manifest["latest_turn"] == 12
    recon = messages = 0
    for n in range(1, 13):
        record = run_dir.read_turn(n)["record"]
        assert record["rejections"] == {first: [], second: []}, n
        assert not any(leader["missed_deadline"] for leader in record["leaders"].values())
        for nation_id, orders in record["orders"].items():
            assert set(orders) == {"unit_orders", "builds", "commentary", "recon", "message"}
        recon += sum(1 for e in record["events"] if e["type"] == "recon")
        messages += sum(1 for m in record["messages"].values() if m is not None)
    assert recon > 0 and messages > 0


# ---------------------------------------------------------------------------
# make_leader
# ---------------------------------------------------------------------------

def test_make_leader_scripted():
    for strategy in STRATEGIES:
        leader = make_leader({"kind": "scripted", "strategy": strategy}, "valmark", 9)
        assert isinstance(leader, ScriptedLeader)
        assert leader.strategy == strategy and leader.nation_id == "valmark"
        assert leader.seed == 9 and leader.kind == "scripted" and leader.model is None


@pytest.mark.parametrize("spec", [
    {"kind": "scripted", "strategy": "reckless"},
    {"kind": "scripted"},
    {"kind": "robot"},
    {},
    {"kind": "claude"},
    {"kind": "claude", "model": ""},
    {"kind": "ollama"},
    {"kind": "ollama", "model": ""},
    "scripted:aggressor",
    None,
])
def test_make_leader_rejects_bad_specs(spec):
    with pytest.raises(ValueError):
        make_leader(spec, "ardenia", 1)


def test_scripted_leader_does_not_import_anthropic():
    code = (
        "import sys\n"
        "from frontlines.leaders.base import make_leader\n"
        "leader = make_leader({'kind': 'scripted', 'strategy': 'aggressor'}, 'ardenia', 1)\n"
        "assert 'anthropic' not in sys.modules, 'anthropic was imported'\n"
        "assert 'frontlines.leaders.claude' not in sys.modules\n"
        "print('ok')\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "ok"


# ---------------------------------------------------------------------------
# Supply lines (phase 4 stage C, contracts 12.8)
#
# The unit tests build a stage A economy briefing (``eco_briefing`` from
# ``test_scripted_economy``) and add the keys pinned in contracts 12.7 by hand
# (``add_supply_keys``), filled from ``frontlines.supply``, so they test the
# leader against the contract alone. The game through the runner at the end is
# skipped unless ``build_briefing`` writes ``static["supply"]``.
# ---------------------------------------------------------------------------

def add_supply_keys(briefing, state, game_map):
    """Add the 12.7 keys to a briefing in place, from ``frontlines.supply``."""
    from frontlines.model import SUPPLY_RULE_DEFAULTS
    from frontlines.supply import cut_off_all, out_of_supply_units
    catalog = load_default_catalog()
    static, sit = briefing.static, briefing.situation
    static["supply"] = True
    for key in SUPPLY_RULE_DEFAULTS:
        static["rules"][key] = catalog.rule(key)
    sit["cut_off"] = cut_off_all(state, game_map)
    out = out_of_supply_units(state, game_map)
    for unit in sit["my_units"] + sit["enemy_units"]:
        if unit["id"] in out:
            unit["out_of_supply"] = True
    return briefing


def eco(state, game_map, nation, **kwargs):
    from test_scripted_economy import eco_briefing    # it imports this module
    return eco_briefing(state, game_map, nation, **kwargs)


def supply_briefing(state, game_map, nation, **kwargs):
    return add_supply_keys(eco(state, game_map, nation, **kwargs), state, game_map)


def supply_orders(briefing, strategy, seed=1):
    from test_scripted_economy import check_valid
    orders = ScriptedLeader(strategy, briefing.nation_id, seed).take_turn(briefing, 30.0).orders
    check_valid(briefing, orders)
    commentary = orders["commentary"]
    assert 0 < len(commentary) <= 500 and commentary.count(".") == 1
    return orders


# Fixture map with Ardenia's r10 cut off (Valmark holds r06 and r09; its r09,
# between r05 and r10, is cut off too):
#
#     r01 r02 | r03 r04
#     r05 |r06| r07 r08
#    |r09|r10 | r11 r12
POCKET_OWNERS = {"r01": "ardenia", "r02": "ardenia", "r05": "ardenia", "r10": "ardenia",
                 "r03": "valmark", "r04": "valmark", "r06": "valmark", "r07": "valmark",
                 "r08": "valmark", "r09": "valmark", "r11": "valmark", "r12": "valmark"}


def pocket_state(game_map, pocket_units, defenders=None, owners=None, points=500):
    units = [("ardenia", "infantry", "r05", None), ("ardenia", "infantry", "r02", None)]
    units += [("ardenia", t, "r10", s) for t, s in pocket_units]
    units += defenders if defenders is not None else [
        ("valmark", "infantry", "r06", None), ("valmark", "infantry", "r09", None),
        ("valmark", "infantry", "r07", None), ("valmark", "infantry", "r08", None)]
    return hand_state(game_map, units, points=points, owners=owners or POCKET_OWNERS)


def test_supply_briefing_marks_the_pocket(run):
    game_map = run[0]
    state = pocket_state(game_map, [("infantry", None)])
    briefing = supply_briefing(state, game_map, "ardenia")
    assert briefing.situation["cut_off"] == {"ardenia": ["r10"], "valmark": ["r09"]}
    marked = [u["id"] for u in briefing.situation["my_units"] if u.get("out_of_supply")]
    assert marked == [u.id for u in state.units_in("r10", "ardenia")]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_no_builds_or_constructions_in_an_own_pocket(run, strategy):
    game_map = run[0]
    state = pocket_state(game_map, [("infantry", None)])
    # Rich: the builds fill the cities, the pocket city r10 too without supply.
    plain = supply_orders(eco(state, game_map, "ardenia", men=500), strategy)
    assert "r10" in {b["region"] for b in plain["builds"]}
    keyed = supply_orders(supply_briefing(state, game_map, "ardenia", men=500), strategy)
    assert keyed["builds"] and "r10" not in {b["region"] for b in keyed["builds"]}
    # No men: the points go to buildings, never in the pocket.
    poor = supply_orders(supply_briefing(state, game_map, "ardenia", men=0, men_income=0),
                         strategy)
    assert poor["construct"], strategy
    assert "r10" not in {c["region"] for c in poor["construct"]}
    if strategy == "turtle":
        # Without supply the turtle forts its border, r10 among it.
        before = supply_orders(eco(state, game_map, "ardenia", men=0, men_income=0), strategy)
        assert "r10" in {c["region"] for c in before["construct"]}


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_a_cut_off_unit_moves_toward_supply(run, strategy):
    # Ardenia also holds r11: the pocket is r10 and r11. The unit in r11 steps
    # to r10, the pocket region nearest Ardenia's supplied land.
    game_map = run[0]
    owners = dict(POCKET_OWNERS, r11="ardenia")
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None), ("ardenia", "infantry", "r02", None),
        ("ardenia", "infantry", "r11", None),
        ("valmark", "infantry", "r06", None), ("valmark", "infantry", "r09", None),
        ("valmark", "infantry", "r07", None), ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r12", None)], points=0, owners=owners)
    briefing = supply_briefing(state, game_map, "ardenia")
    assert briefing.situation["cut_off"]["ardenia"] == ["r10", "r11"]
    orders = supply_orders(briefing, strategy)
    assert targets_of(orders)["u3"] == "r10"
    assert "breaking out of r11" in orders["commentary"]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_a_pocket_attacks_its_way_out_when_the_odds_allow(run, strategy):
    game_map = run[0]
    pocket = [("infantry", None), ("infantry", None), ("artillery", None)]
    # r09 is weakly held, r06 well: the pocket attacks r09, every unit going.
    weak = [("valmark", "infantry", "r09", 3.0), ("valmark", "infantry", "r06", None),
            ("valmark", "infantry", "r06", None), ("valmark", "infantry", "r08", None)]
    state = pocket_state(game_map, pocket, weak)
    orders = supply_orders(supply_briefing(state, game_map, "ardenia"), strategy)
    ids = [u.id for u in state.units_in("r10", "ardenia")]
    assert {targets_of(orders).get(uid) for uid in ids} == {"r09"}
    assert "attacking r09" in orders["commentary"]
    # Both ways out are strongly held: the pocket holds.
    strong = [("valmark", t, r, None) for r in ("r06", "r09")
              for t in ("infantry", "infantry", "tank")] + [("valmark", "infantry", "r08", None)]
    state = pocket_state(game_map, pocket, strong)
    orders = supply_orders(supply_briefing(state, game_map, "ardenia"), strategy)
    assert not set(targets_of(orders)) & {u.id for u in state.units_in("r10", "ardenia")}


@pytest.mark.parametrize("strategy", ["aggressor", "balanced"])
def test_a_breakout_and_a_relief_attack_are_one_attack(run, strategy):
    # The pocket in r10 breaks out into weak r09 (capacity 3), which Ardenia
    # can also reach from r05: units from r05 join the same attack, never
    # past r09's capacity, and r09 is named once.
    game_map = run[0]
    state = pocket_state(game_map, [("infantry", None)], [
        ("valmark", "infantry", "r09", 2.0), ("valmark", "infantry", "r06", None),
        ("valmark", "infantry", "r06", None), ("valmark", "infantry", "r08", None)])
    for _ in range(4):
        state.new_unit("ardenia", "infantry", "r05", load_default_catalog())
    briefing = supply_briefing(state, game_map, "ardenia")
    p = planner(briefing, strategy)
    orders = p.plan()
    targets = [t for t, _ in p.attacks]
    assert len(targets) == len(set(targets)) and "r09" in targets
    into = [uid for uid, t in targets_of(orders).items() if t == "r09"]
    assert "u3" in into and any(state.units[uid].region == "r05" for uid in into)
    assert len(into) <= game_map.regions["r09"].capacity
    assert orders["commentary"].count("r09") == 1


def test_out_of_supply_units_count_for_less_in_the_odds(run):
    game_map = run[0]
    state = pocket_state(game_map, [("infantry", None), ("artillery", None)])
    plain = planner(eco(state, game_map, "ardenia"), "aggressor")
    keyed = planner(supply_briefing(state, game_map, "ardenia"), "aggressor")
    mult = keyed.rules["supply_combat_mult"]
    pocket = [keyed.units[uid] for uid in keyed.mine_in["r10"]]
    for unit in pocket:
        assert keyed._attack_value(unit, "r09") == pytest.approx(
            plain._attack_value(unit, "r09") * mult)
    assert keyed._odds(pocket, "r09") < plain._odds(pocket, "r09")
    # A unit in supply is valued as before.
    home = keyed.units[keyed.mine_in["r05"][0]]
    assert keyed._attack_value(home, "r06") == plain._attack_value(home, "r06")


# Fixture map with Valmark's r03 cut off (Ardenia holds r04 and r07):
#
#     r01 r02 |r03| r04
#     r05 r06  r07 | r08
#     r09 r10 | r11 r12
ENEMY_POCKET_OWNERS = dict(POCKET_OWNERS, r06="ardenia", r09="ardenia", r04="ardenia",
                           r07="ardenia")


def test_an_enemy_pocket_is_preferred_as_a_target(run):
    game_map = run[0]
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r05", None), ("ardenia", "infantry", "r06", None),
        ("ardenia", "infantry", "r07", None), ("ardenia", "infantry", "r07", None),
        ("ardenia", "infantry", "r10", None),
        ("valmark", "infantry", "r03", None), ("valmark", "infantry", "r03", None),
        ("valmark", "infantry", "r11", None), ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r12", None)], owners=ENEMY_POCKET_OWNERS)
    briefing = supply_briefing(state, game_map, "ardenia")
    assert briefing.situation["cut_off"]["valmark"] == ["r03"]
    # Balanced, weakest first: r03 (two infantry on mountains) came last.
    assert planner(eco(state, game_map, "ardenia"), "balanced")._attack_targets()[-1] == "r03"
    assert planner(briefing, "balanced")._attack_targets()[0] == "r03"
    # The aggressor still goes for the capital first, then the pocket.
    assert planner(eco(state, game_map, "ardenia"), "aggressor")._attack_targets()[:2] != \
        ["r08", "r03"]
    assert planner(briefing, "aggressor")._attack_targets()[:2] == ["r08", "r03"]
    # The turtle only retakes; nothing changes for it.
    assert planner(briefing, "turtle")._attack_targets() == \
        planner(eco(state, game_map, "ardenia"), "turtle")._attack_targets()
    # The pocket's defenders count for less in the odds.
    p, q = planner(eco(state, game_map, "ardenia"), "balanced"), planner(briefing, "balanced")
    attackers = [p.units[uid] for uid in p.mine_in["r07"]]
    assert q._odds(attackers, "r03") > p._odds(attackers, "r03")
    assert q._odds(attackers, "r11") == p._odds(attackers, "r11")


def test_an_attack_that_would_cut_enemy_regions_off_is_preferred():
    # Grid map, Ardenia columns 1-3, Valmark 4-6 (capital r18). Valmark holds
    # r03 (row 1, column 3) and Ardenia r10 (row 2, column 4): Valmark's r03
    # hangs on r04 alone, so taking r04 would cut r03 off.
    game_map = grid_map()
    owners = {rid: r.owner for rid, r in game_map.regions.items()}
    owners["r03"], owners["r10"] = "valmark", "ardenia"
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r13", None), ("ardenia", "infantry", "r10", None),
        ("ardenia", "infantry", "r09", None),
        ("valmark", "infantry", "r04", None), ("valmark", "infantry", "r04", None),
        ("valmark", "infantry", "r18", None), ("valmark", "infantry", "r11", None)],
        owners=owners)
    briefing = supply_briefing(state, game_map, "ardenia")
    assert briefing.situation["cut_off"] == {"ardenia": [], "valmark": []}
    q = planner(briefing, "balanced")
    assert q._would_cut("r04") == 1
    assert q._would_cut("r11") == 0 and q._would_cut("r18") == 0 and q._would_cut("r03") == 0
    for strategy in ("aggressor", "balanced"):
        assert planner(eco(state, game_map, "ardenia"), strategy)._attack_targets()[0] != "r04"
        assert planner(briefing, strategy)._attack_targets()[0] == "r04", strategy


def test_supply_keys_are_ignored_without_static_supply(run):
    game_map = run[0]
    state = pocket_state(game_map, [("infantry", None), ("artillery", None)])
    for strategy in STRATEGIES:
        for men in (0, 500):
            plain = supply_orders(eco(state, game_map, "ardenia", men=men), strategy)
            keyed = supply_briefing(state, game_map, "ardenia", men=men)
            del keyed.static["supply"]
            assert supply_orders(keyed, strategy) == plain
        # Economy off: no supply either, even with the keys.
        catalog = load_default_catalog()
        off = build_briefing(state, game_map, catalog, Settings(seed=1), "ardenia", None)
        before = ScriptedLeader(strategy, "ardenia", 1).take_turn(off, 30.0).orders
        add_supply_keys(off, state, game_map)
        del off.static["rules"]["supply_combat_mult"]
        off.static["supply"] = True
        assert ScriptedLeader(strategy, "ardenia", 1).take_turn(off, 30.0).orders == before


def _supply_supported() -> bool:
    try:
        game_map = generate_map(4, 12, economy=True)
        catalog = load_default_catalog()
        settings = Settings(seed=4, economy=True, supply=True)
        state = initial_state(game_map, catalog, settings)
        briefing = build_briefing(state, game_map, catalog, settings,
                                  game_map.nations[0].id, None)
        return briefing.static.get("supply") is True and "cut_off" in briefing.situation
    except Exception:
        return False


@pytest.mark.skipif(not _supply_supported(),
                    reason="the briefing does not write the supply keys yet (contracts 12.7)")
@pytest.mark.parametrize("seed,pair,fog", [(6, ("aggressor", "turtle"), False),
                                           (7, ("turtle", "balanced"), False),
                                           (3, ("aggressor", "aggressor"), True)])
def test_a_supply_game_has_no_rejections(tmp_path, seed, pair, fog):
    """Whole games with supply on: pockets form (these seeds were picked for
    that), and no order is ever rejected, cut-off builds included."""
    game_map = generate_map(seed, 20, economy=True)
    settings = Settings(seed=seed, max_turns=20, economy=True, supply=True, fog=fog)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": pair[0]},
             second: {"kind": "scripted", "strategy": pair[1]}}
    run_dir = create_run(tmp_path, "g", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, seed)
                                  for nid, spec in specs.items()})
    cuts = 0
    for n in range(1, manifest["latest_turn"] + 1):
        turn = run_dir.read_turn(n)
        record = turn["record"]
        assert record["rejections"] == {first: [], second: []}, (n, record["rejections"])
        assert "cut_off" in turn["state"]
        cuts += sum(1 for event in record["events"] if event["type"] == "supply_cut")
    assert cuts > 0
