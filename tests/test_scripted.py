import json
import subprocess
import sys
from pathlib import Path

import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.leaders.scripted import STRATEGIES, ScriptedLeader
from frontlines.model import (
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    UnitOrder,
    load_default_catalog,
)
from frontlines.orders import validate_orders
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
