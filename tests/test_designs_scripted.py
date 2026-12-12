"""Scripted leaders with designs (docs/contracts.md 19.10, 19.12; part B3):
each strategy's design on a hand-built situation (a real briefing with the
19.7 ``designs`` dicts put in by hand), none when the points after upkeep are
short, none twice, none when ``designs.check`` refuses, the design in the
buys and nowhere else, lookups of own and seen designs (a leader's and a
general's), the stage A leader without ``designs`` in the static; and on
whole games: 0 rejected orders (fixed point 4, short games), the signatures
(5) and the same turn files under another hash seed (6).
"""

from __future__ import annotations

import copy
import dataclasses
import inspect
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from frontlines import designs
from frontlines.cli import main
from frontlines.leaders.scripted import (
    SCRIPTED_DESIGNS, STYLES, ScriptedLeader, _Planner, scripted_design)
from frontlines.model import Settings, load_default_catalog, rng_for
from frontlines.storage import RunDir

ROOT = Path(__file__).resolve().parent.parent
STRATEGIES = ("aggressor", "balanced", "turtle")
ME, EN = "ardenia", "valmark"
RULES = {"cost": 20, "max_live": 3, "name_max_chars": 24, "points_per_level": 1,
         "speed_points": 4, "stat_mult": 1.5}


# ---------------------------------------------------------------------------
# Briefings: caught from a stage A game, the designs dicts put in by hand
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def caught(tmp_path_factory):
    """Briefings of a 3-turn stage A game (seed 42, aggressor against
    balanced): each leader's on turns 1 and 3, a general's on turn 3."""
    found: dict = {}
    real = ScriptedLeader.take_turn

    def spy(self, briefing, deadline):
        role = briefing.static.get("role") or briefing.role
        found.setdefault((role, briefing.turn, self.nation_id), briefing)
        return real(self, briefing, deadline)

    ScriptedLeader.take_turn = spy
    try:
        root = tmp_path_factory.mktemp("caught")
        assert main(["run", "--seed", "42", "--a", "scripted:aggressor", "--b",
                     "scripted:balanced", "--turns", "3", "--runs-dir", str(root),
                     "--run-id", "x", "--quiet", "--no-designs"]) == 0
    finally:
        ScriptedLeader.take_turn = real
    return found


def with_designs(briefing, own=(), enemy=(), rules=None, points=None, due=None):
    """``briefing`` with 19.7's static ``designs`` and situation ``designs``."""
    static = copy.deepcopy(briefing.static)
    situation = copy.deepcopy(briefing.situation)
    static["designs"] = dict(rules or RULES)
    situation["designs"] = {"in_use": sum(1 for d in own if d.get("retired") is None),
                            "max_live": 3, "own": [dict(d) for d in own],
                            "enemy": [dict(d) for d in enemy]}
    if points is not None:
        situation["nations"][briefing.nation_id]["production_points"] = points
    if due is not None:
        situation["command"]["due"] = due
    return dataclasses.replace(briefing, static=static, situation=situation)


def with_points(briefing, points):
    situation = copy.deepcopy(briefing.situation)
    situation["nations"][briefing.nation_id]["production_points"] = points
    return dataclasses.replace(briefing, situation=situation)


def orders(strategy, briefing):
    return ScriptedLeader(strategy, briefing.nation_id, 42).take_turn(briefing, 60).orders


def own_entry(nation, n, strategy, *, cost=None, retired=None, turn=1):
    base, name = SCRIPTED_DESIGNS[strategy]
    stats = scripted_design(strategy, load_default_catalog().to_dict()["units"], 1.5)
    entry = {"id": f"{nation}_d{n}", "name": name, "base": base,
             "cost": cost if cost is not None else load_default_catalog().units[base].cost,
             "attack": stats["attack"], "defense": stats["defense"], "speed": stats["speed"],
             "max_strength": stats["max_strength"], "turn": turn, "retired": retired}
    return entry


# ---------------------------------------------------------------------------
# What each strategy designs
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy, base, attack, defense, name", [
    ("aggressor", "tank", 12, 1, "Assault tank"),
    ("turtle", "infantry", 1, 7, "Fortress infantry"),
    ("balanced", "infantry", 4, 4, "Assault infantry"),
])
def test_each_strategys_design_on_the_default_catalog(strategy, base, attack, defense, name):
    catalog = load_default_catalog()
    units = catalog.to_dict()["units"]
    item = scripted_design(strategy, units, 1.5)
    unit = catalog.units[base]
    assert item == {"name": name, "base": base, "attack": attack, "defense": defense,
                    "speed": unit.speed, "max_strength": int(unit.max_strength)}
    # at the base's points, so its cost is the base's
    speed_points = int(catalog.rule("design_speed_points"))
    assert designs.points2(attack, defense, item["speed"], item["max_strength"],
                           speed_points) == designs.base_points2(unit, catalog)


def test_the_stat_cap_follows_the_rule():
    units = load_default_catalog().to_dict()["units"]
    # tank 8/5: floor(1.2 * 8) = 9; infantry 3/5: floor(1.2 * 5) = 6
    assert scripted_design("aggressor", units, 1.2)["attack"] == 9
    assert scripted_design("turtle", units, 1.2)["defense"] == 6
    assert scripted_design("aggressor", {"infantry": units["infantry"]}, 1.5) is None


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_on_turn_1_each_strategy_sends_its_design_and_builds_nothing(caught, strategy):
    briefing = with_designs(caught[("leader", 1, ME)])
    assert briefing.situation["nations"][ME]["production_points"] == 20
    sent = orders(strategy, briefing)
    assert sent["design"] == [scripted_design(strategy, briefing.static["unit_types"], 1.5)]
    assert sent["retire_design"] == "none"
    assert sent["builds"] == []
    # the keys go directly before builds, as the schema has them
    keys = list(sent)
    assert keys[keys.index("builds") - 2:keys.index("builds")] == ["design", "retire_design"]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_design_is_what_designs_check_accepts_on_the_real_catalog(caught, strategy):
    briefing = with_designs(caught[("leader", 1, ME)])
    item = orders(strategy, briefing)["design"][0]
    planner = _Planner(briefing, STYLES[strategy], strategy, rng_for(42, 1, "leader:" + ME))
    catalog = load_default_catalog().for_settings(Settings(seed=42, economy=True, tech=True,
                                                           designs=True))
    state = planner._check_state()
    made = designs.check(catalog, state, ME, item)
    assert made == designs.check(planner._check_catalog(), state, ME, item)
    assert made.cost == catalog.units[item["base"]].cost and made.turn == 1


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_builds_are_planned_with_the_points_less_the_fee(caught, strategy):
    briefing = caught[("leader", 3, ME)]
    points = briefing.situation["nations"][ME]["production_points"]
    designed = orders(strategy, with_designs(briefing, points=points + 20))
    assert designed["design"] != []
    plain = orders(strategy, with_points(briefing, points))
    assert designed["builds"] == plain["builds"]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_none_when_the_points_are_short(caught, strategy):
    briefing = caught[("leader", 1, ME)]
    short = orders(strategy, with_designs(briefing, points=19))
    assert short["design"] == [] and short["retire_design"] == "none"
    assert short["builds"] == orders(strategy, with_points(briefing, 19))["builds"]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_staffs_upkeep_is_taken_first(caught, strategy):
    briefing = caught[("leader", 1, ME)]
    assert "command" in briefing.static
    assert orders(strategy, with_designs(briefing, points=25, due=5))["design"] != []
    assert orders(strategy, with_designs(briefing, points=25, due=6))["design"] == []


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_never_twice(caught, strategy):
    briefing = caught[("leader", 3, ME)]
    mine = own_entry(ME, 1, strategy)
    assert orders(strategy, with_designs(briefing, own=[mine], points=500))["design"] == []
    # a retired one still listed (it has units or builds) also counts
    retired = own_entry(ME, 1, strategy, retired=2)
    sent = orders(strategy, with_designs(briefing, own=[retired], points=500))
    assert sent["design"] == [] and sent["retire_design"] == "none"
    assert all(item["unit_type"] != f"{ME}_d1" for item in sent["builds"])


def test_none_when_designs_check_refuses(caught):
    briefing = with_designs(caught[("leader", 1, ME)])
    briefing.static["unit_types"]["tank"]["requires"] = {"armor": 2}
    assert orders("aggressor", briefing)["design"] == []
    briefing = with_designs(caught[("leader", 1, ME)])
    del briefing.static["unit_types"]["tank"]
    assert orders("aggressor", briefing)["design"] == []


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_without_designs_in_the_static_the_stage_a_leader(caught, strategy):
    for key in (("leader", 1, ME), ("leader", 3, ME), ("leader", 3, EN)):
        briefing = caught[key]
        sent = orders(strategy, briefing)
        assert "design" not in sent and "retire_design" not in sent
        # a situation that holds designs changes nothing while the static has none
        situation = copy.deepcopy(briefing.situation)
        situation["designs"] = {"in_use": 1, "max_live": 3,
                                "own": [own_entry(key[2], 1, strategy)], "enemy": []}
        assert orders(strategy, dataclasses.replace(briefing, situation=situation)) == sent


# ---------------------------------------------------------------------------
# The design in the buys
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_design_replaces_its_base_in_the_buys_and_nothing_else(caught, strategy):
    briefing = caught[("leader", 3, ME)]
    base = SCRIPTED_DESIGNS[strategy][0]
    plain = orders(strategy, with_points(briefing, 400))
    mine = own_entry(ME, 1, strategy)
    designed = orders(strategy, with_designs(briefing, own=[mine], points=400))
    expected = [dict(item, unit_type=mine["id"]) if item["unit_type"] == base else item
                for item in plain["builds"]]
    assert designed["builds"] == expected
    assert any(item["unit_type"] == mine["id"] for item in designed["builds"])
    assert designed["unit_orders"] == plain["unit_orders"]
    assert designed.get("research") == plain.get("research")


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_no_substitution_when_the_cost_differs_or_the_design_is_retired(caught, strategy):
    briefing = caught[("leader", 3, ME)]
    base = SCRIPTED_DESIGNS[strategy][0]
    plain = orders(strategy, with_points(briefing, 400))
    assert any(item["unit_type"] == base for item in plain["builds"])
    cost = load_default_catalog().units[base].cost
    for entry in (own_entry(ME, 1, strategy, cost=cost + 1),
                  own_entry(ME, 1, strategy, retired=2)):
        sent = orders(strategy, with_designs(briefing, own=[entry], points=400))
        assert sent["builds"] == plain["builds"]


# ---------------------------------------------------------------------------
# Lookups of own and seen designs
# ---------------------------------------------------------------------------

def test_a_leader_reads_its_own_and_the_enemys_designs(caught):
    briefing = caught[("leader", 3, ME)]
    mine = own_entry(ME, 1, "aggressor")
    theirs = {"id": f"{EN}_d1", "name": "Fortress infantry", "base": "infantry",
              "attack": 1, "defense": 7, "speed": 1, "max_strength": 10, "seen_turn": 2}
    briefing = with_designs(briefing, own=[mine], enemy=[theirs])
    planner = _Planner(briefing, STYLES["aggressor"], "aggressor", rng_for(42, 3, "leader:" + ME))
    infantry = briefing.static["unit_types"]["infantry"]
    assert planner._info(f"{ME}_d1")["attack"] == 12 and planner._info(f"{ME}_d1")["speed"] == 2
    seen = planner._info(f"{EN}_d1")
    assert (seen["attack"], seen["defense"], seen["max_strength"]) == (1, 7, 10)
    assert seen["terrain_attack"] == infantry["terrain_attack"]
    assert seen["cost"] == infantry["cost"]           # the enemy's cost is not known
    # an unknown design id reads as infantry, never as a type with no attack
    assert planner._info(f"{EN}_d9") == infantry
    unit = {"id": "x", "type": f"{EN}_d9", "region": planner.my_regions[0], "strength": 10}
    assert planner._attack_value(unit, planner.my_regions[0]) > 0
    # the pools never hold a design
    assert all(not designs.is_design_id(t) for t in planner.types)
    # without designs the lookup table is the static's own
    plain = _Planner(caught[("leader", 3, ME)], STYLES["aggressor"], "aggressor",
                     rng_for(42, 3, "leader:" + ME))
    assert plain.known is plain.types


def test_a_general_reads_his_situations_designs(caught):
    key = next(k for k in caught if k[0] == "general")
    briefing = caught[key]
    situation = copy.deepcopy(briefing.situation)
    situation["designs"] = [
        {"id": f"{ME}_d1", "name": "Assault tank", "base": "tank", "attack": 12,
         "defense": 1, "speed": 2, "max_strength": 12},
        {"id": f"{EN}_d1", "name": "Fortress infantry", "base": "infantry", "attack": 1,
         "defense": 7, "speed": 1, "max_strength": 10}]
    briefing = dataclasses.replace(briefing, situation=situation)
    planner = _Planner(briefing, STYLES["aggressor"], "aggressor",
                       rng_for(42, key[1], "leader:" + key[2]), role="general")
    assert planner._info(f"{ME}_d1")["attack"] == 12
    assert planner._info(f"{EN}_d1")["defense"] == 7
    assert not planner.designs_on
    orders_ = ScriptedLeader("aggressor", key[2], 42).take_turn(briefing, 60).orders
    assert "design" not in orders_


# ---------------------------------------------------------------------------
# Whole games (they read B2's briefing)
# ---------------------------------------------------------------------------

def _count(v) -> int:
    # a seat's ``rejections`` is a list; the leaders' is ``{nation: [...]}``
    if isinstance(v, list):
        return len(v)
    if isinstance(v, dict):
        return sum(len(x) for x in v.values() if isinstance(x, list))
    return 0


def rejections(value) -> int:
    if isinstance(value, dict):
        return sum(_count(v) if k == "rejections" else rejections(v)
                   for k, v in value.items())
    if isinstance(value, list):
        return sum(rejections(v) for v in value)
    return 0


def test_the_rejection_counter_counts_every_seat():
    rejected = [{"order": {}, "reason": "bad"}]
    record = {"rejections": {"ardenia": rejected, "valmark": []},
              "generals": {"ardenia": {"g1": {"rejections": rejected}}},
              "advisers": {"valmark": {"rejections": rejected * 2}}}
    assert rejections(record) == 4


def play(path, seed, a, b, *extra, turns="15", run_id="x"):
    code = main(["run", "--seed", str(seed), "--a", "scripted:" + a, "--b", "scripted:" + b,
                 "--turns", turns, "--runs-dir", str(path), "--run-id", run_id, "--quiet", *extra])
    assert code == 0
    return RunDir(path / run_id)


def test_fixed_point_4_short_games_of_the_plans_set_reject_nothing(tmp_path):
    for seed, (a, b) in itertools.product((42, 7), itertools.product(STRATEGIES, STRATEGIES)):
        run_dir = play(tmp_path, seed, a, b, run_id=f"{seed}-{a}-{b}")
        made = {}
        design_builds = 0
        for n in range(1, run_dir.read_manifest()["latest_turn"] + 1):
            turn = run_dir.read_turn(n)
            record = turn["record"]
            assert rejections(record) == 0, (seed, a, b, n)
            for event in record["events"]:
                if event["type"] == "design_made":
                    made[event["nation"]] = (n, event["name"])
            for raw in (record.get("orders") or {}).values():
                for item in (raw or {}).get("builds") or ():
                    design_builds += designs.is_design_id(item["unit_type"])
        assert made == {ME: (1, SCRIPTED_DESIGNS[a][1]), EN: (1, SCRIPTED_DESIGNS[b][1])}
        assert design_builds > 0, (seed, a, b)


def test_fixed_point_5_the_signatures():
    from frontlines.briefing import build_briefing
    from frontlines.engine.resolve import resolve_turn
    from frontlines.leaders.base import Leader, LeaderResult, make_leader
    from frontlines.orders import validate_orders
    assert [f.name for f in dataclasses.fields(LeaderResult)] == [
        "orders", "missed_deadline", "miss_reason", "latency_s", "usage", "cost_usd",
        "documents", "tool_log", "steps"]
    expected = {
        Leader.take_turn: "(self, briefing: 'Briefing', deadline_s: 'float') -> 'LeaderResult'",
        make_leader: "(spec: 'dict', nation_id: 'str', seed: 'int') -> 'Leader'",
        build_briefing: ("(state: 'GameState', game_map: 'GameMap', catalog: 'Catalog', "
                         "settings: 'Settings', nation_id: 'str', last_record: 'dict | None', "
                         "beliefs: 'dict | None' = None, workspaces: 'dict | None' = None, "
                         "history: 'Callable[[int], str | None] | None' = None) -> 'Briefing'"),
        validate_orders: ("(state: 'GameState', game_map: 'GameMap', catalog: 'Catalog', "
                          "settings: 'Settings', nation_id: 'str', raw: 'object') "
                          "-> 'tuple[ValidOrders, list[dict]]'"),
        resolve_turn: ("(state: 'GameState', game_map: 'GameMap', catalog: 'Catalog', "
                       "settings: 'Settings', orders: 'dict[str, ValidOrders | None]', "
                       "general_orders: 'dict[str, dict[str, GeneralOrders]] | None' = None) "
                       "-> 'TurnResult'"),
    }
    for function, text in expected.items():
        assert str(inspect.signature(function)) == text, function.__name__


def turn_files(path: Path) -> dict:
    found = {}
    for file in sorted((path / "turns").glob("turn_*.json")):
        turn = json.loads(file.read_text(encoding="utf-8"))
        record = turn.get("record") or {}
        for entry in (record.get("leaders") or {}).values():
            entry.pop("latency_s", None)
        for seat in (record.get("generals") or {}).values():
            for entry in seat.values():
                entry.pop("latency_s", None)
        for entry in (record.get("advisers") or {}).values():
            if isinstance(entry, dict):
                entry.pop("latency_s", None)
        found[file.name] = turn
    return found


def test_fixed_point_6_the_same_turn_files_under_another_hash_seed(tmp_path):
    argv = ["run", "--seed", "42", "--a", "scripted:aggressor", "--b", "scripted:turtle",
            "--turns", "20", "--runs-dir", str(tmp_path), "--quiet"]
    for run_id, hash_seed in (("one", "1"), ("two", "2")):
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); from frontlines import cli; "
                f"sys.exit(cli.main({argv + ['--run-id', run_id]!r}))")
        env = dict(os.environ, PYTHONHASHSEED=hash_seed)
        done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                              text=True)
        assert done.returncode == 0, done.stderr
    one, two = turn_files(tmp_path / "one"), turn_files(tmp_path / "two")
    assert one == two
    assert any(designs.is_design_id(u["type"]) for u in one["turn_0020.json"]["state"]["units"])
