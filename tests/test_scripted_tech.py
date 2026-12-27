"""Scripted leaders with tech in play (phase 5 stage A, contracts 13.9)."""

import copy

import pytest

from frontlines.briefing import build_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.base import make_leader
from frontlines.leaders.scripted import STRATEGIES, TECH_PLANS, ScriptedLeader
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
FIELDS = ("armor", "artillery", "industry", "infantry")


def scene(tech=True, fog=True, seed=42, levels=None, points=None, **extra):
    game_map = generate_map(seed, 30, economy=True, geography=True)
    settings = Settings(seed=seed, fog=fog, memory=fog, economy=True, supply=True, tech=tech,
                        **extra)
    state = initial_state(game_map, CATALOG, settings)
    me = game_map.nations[0].id
    for field, level in (levels or {}).items():
        state.nations[me].tech[field].level = level
    if points is not None:
        state.nations[me].production_points = points
        state.nations[me].manpower = 400
        state.nations[me].oil = 100
        state.nations[me].steel = 100
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [])
    return build_briefing(state, game_map, CATALOG, settings, me, None, beliefs=beliefs)


def orders_of(strategy, briefing, seed=1):
    return ScriptedLeader(strategy, briefing.nation_id, seed).take_turn(briefing, 1.0).orders


def built_types(orders):
    return {item["unit_type"] for item in orders["builds"]}


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("fog", [True, False])
def test_without_tech_there_is_never_a_research_key(strategy, fog):
    off = scene(tech=False, fog=fog)
    assert "tech" not in off.static
    orders = orders_of(strategy, off)
    assert "research" not in orders
    # A briefing with the full catalog and tech off is the stripped catalog's.
    assert all("requires" not in t for t in off.static["unit_types"].values())


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_tech_off_orders_match_a_briefing_with_the_tech_stripped(strategy):
    off = scene(tech=False)
    stripped = copy.deepcopy(off)
    assert orders_of(strategy, off) == orders_of(strategy, stripped)
    for seed in (1, 2, 3):
        assert orders_of(strategy, off, seed) == orders_of(strategy, copy.deepcopy(off), seed)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_each_strategy_sets_an_allocation_on_turn_one(strategy):
    briefing = scene()
    orders = orders_of(strategy, briefing)
    research = orders["research"]
    assert research and set(research) <= {f for f, _ in TECH_PLANS[strategy]}
    assert all(isinstance(v, int) and v > 0 for v in research.values())


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_a_standing_allocation_is_kept_without_re_sending(strategy):
    briefing = scene()
    research = orders_of(strategy, briefing)["research"]
    later = copy.deepcopy(briefing)
    later.situation["research"] = dict(research)
    assert "research" not in orders_of(strategy, later)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_it_re_sends_when_a_field_tops_out(strategy):
    briefing = scene()
    # Fields of the plan in play (naval only with navy).
    plan = [f for f, _ in TECH_PLANS[strategy] if f in briefing.situation["tech"]]
    first = plan[0]
    standing = {f: 10 for f in plan}
    later = copy.deepcopy(briefing)
    later.situation["research"] = standing
    later.situation["tech"][first].update(level=3, price=None)
    research = orders_of(strategy, later)["research"]
    assert first not in research and set(research) == {plan[1]}   # focus on the next field
    # With every planned field finished there is nothing to fund.
    for f in plan:
        later.situation["tech"][f].update(level=3, price=None)
    later.situation["research"] = {}
    assert "research" not in orders_of(strategy, later)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_research_is_held_back_from_the_builds(strategy):
    briefing = scene(points=60)
    orders = orders_of(strategy, briefing)
    spent = sum(briefing.static["unit_types"][i["unit_type"]]["cost"] * i["count"]
                for i in orders["builds"])
    spent += briefing.static["rules"]["recon_cost"] * len(orders.get("recon") or ())
    assert spent <= 60
    assert sum(orders["research"].values()) > 0


def test_it_never_builds_a_type_whose_requirement_is_unmet():
    for levels in ({}, {"armor": 1}, {"artillery": 2}, {"infantry": 1, "armor": 3}):
        made = scene(levels=levels, points=400)
        for strategy in STRATEGIES:
            for seed in range(1, 6):
                briefing = copy.deepcopy(made)
                types = briefing.static["unit_types"]
                for t in built_types(orders_of(strategy, briefing, seed)):
                    for field, level in (types[t].get("requires") or {}).items():
                        assert levels.get(field, 0) >= level, (strategy, levels, t)


def test_it_builds_the_new_type_once_it_is_unlocked():
    briefing = scene(levels={"armor": 1}, points=400)
    assert "medium_tank" in built_types(orders_of("aggressor", briefing))
    assert "tank" not in built_types(orders_of("aggressor", briefing))
    before = scene(points=400)
    assert "medium_tank" not in built_types(orders_of("aggressor", before))
    assert "tank" in built_types(orders_of("aggressor", before))


def test_it_falls_back_to_a_cheaper_type_when_the_best_is_short_of_steel():
    briefing = scene(levels={"armor": 1}, points=400)
    briefing.situation["nations"][briefing.nation_id]["steel"] = 0
    briefing.situation["nations"][briefing.nation_id]["oil"] = 0
    types = built_types(orders_of("aggressor", briefing))
    assert types and "medium_tank" not in types


def test_a_turtle_that_sees_enemy_armor_builds_antitank_guns():
    briefing = scene(levels={"artillery": 2}, points=400)
    briefing.situation["enemy_tech_min"] = {"armor": {"level": 1, "seen_turn": 3}}
    assert "antitank" in built_types(orders_of("turtle", briefing))


@pytest.mark.parametrize("pair", [("balanced", "turtle"), ("aggressor", "balanced"),
                                  ("turtle", "aggressor"), ("balanced", "balanced")])
@pytest.mark.parametrize("months", [1, 3])
def test_a_tech_game_has_no_rejections(tmp_path, pair, months):
    game_map = generate_map(5, 16, economy=True)
    settings = Settings(seed=5, max_turns=30, economy=True, tech=True, months_per_turn=months)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": pair[0]},
             second: {"kind": "scripted", "strategy": pair[1]}}
    run_dir = create_run(tmp_path, "g", game_map, CATALOG, settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, 5) for nid, spec in specs.items()})
    sent = {first: [], second: []}
    for n in range(1, manifest["latest_turn"] + 1):
        record = run_dir.read_turn(n)["record"]
        assert record["rejections"] == {first: [], second: []}, (n, record["rejections"])
        assert not any(leader["missed_deadline"] for leader in record["leaders"].values())
        for nid, orders in record["orders"].items():
            if orders and "research" in orders:
                sent[nid].append(n)
    for nid in (first, second):
        assert sent[nid][:1] == [1]
        assert len(sent[nid]) <= 6      # set once and re-sent only now and then


def test_a_costly_best_type_is_replaced_by_a_cheaper_one_not_saved_for():
    # 20 points cannot buy a 26-point howitzer, and saving for it would be
    # undone by research: the family falls back to the plain artillery.
    briefing = scene(levels={"artillery": 1}, points=20)
    briefing.situation["nations"][briefing.nation_id]["income"] = 5
    types = built_types(orders_of("turtle", briefing))
    assert "howitzer" not in types
    assert types
