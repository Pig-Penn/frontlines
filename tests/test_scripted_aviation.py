"""Scripted leaders and bombing (phase 5 stage B, contracts 14.6)."""

import copy

import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders.scripted import ScriptedLeader
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.orders import validate_orders
from frontlines.setup import initial_state

CATALOG = load_default_catalog()


def scene(catalog=CATALOG, aviation=0, points=200, seed=42):
    game_map = generate_map(seed, 30, economy=True, geography=True)
    settings = Settings(seed=seed, fog=False, economy=True, supply=True, tech=True)
    state = initial_state(game_map, catalog, settings)
    me = game_map.nations[0].id
    if aviation and "aviation" in state.nations[me].tech:
        state.nations[me].tech["aviation"].level = aviation
    state.nations[me].production_points = points
    briefing = build_briefing(state, game_map, catalog, settings, me, None)
    return state, game_map, settings, briefing


def orders_of(strategy, briefing):
    return ScriptedLeader(strategy, briefing.nation_id, 1).take_turn(briefing, 1.0).orders


def enemy_regions(briefing):
    return sorted(r for r, o in briefing.situation["owners"].items()
                  if o == briefing.static["enemy"]["id"])


def near_enemy(briefing):
    me = briefing.nation_id
    owners = briefing.situation["owners"]
    return sorted(n for r, info in briefing.static["regions"].items() if owners[r] == me
                  for n in info["neighbors"] if owners[n] != me)


def test_a_stage_a_catalog_gets_no_bomb_key():
    stage_a = copy.deepcopy(CATALOG)
    stage_a.tech.pop("aviation")
    for rule in ("bomb_cost", "bomb_range"):
        stage_a.rules.pop(rule, None)
    *_, briefing = scene(stage_a)
    assert "aviation" not in briefing.static["tech"]["fields"]
    assert "bomb" not in orders_of("balanced", briefing)


@pytest.mark.parametrize("strategy", ["aggressor", "balanced", "turtle"])
def test_without_aviation_2_it_bombs_nothing(strategy):
    *_, briefing = scene(aviation=1)
    assert orders_of(strategy, briefing)["bomb"] == []


def test_it_bombs_a_known_factory_first_then_rail():
    state, game_map, settings, briefing = scene(aviation=2)
    targets = near_enemy(briefing)
    assert len(targets) >= 2
    briefing.situation["buildings"][targets[0]] = {"rail": 1}
    briefing.situation["buildings"][targets[1]] = {"factory": 1}
    orders = orders_of("balanced", briefing)
    assert orders["bomb"] == [{"region": targets[1]}]      # one mission at aviation 2
    valid, rejected = validate_orders(state, game_map, CATALOG, settings, briefing.nation_id, orders)
    assert not rejected and valid.bomb == [targets[1]]


def test_it_never_bombs_a_region_it_believes_empty():
    *_, briefing = scene(aviation=2)
    briefing.situation["buildings"] = {}
    assert orders_of("aggressor", briefing)["bomb"] == []


def test_two_missions_and_units_at_aviation_3():
    state, game_map, settings, briefing = scene(aviation=3)
    targets = near_enemy(briefing)
    briefing.situation["buildings"][targets[0]] = {"factory": 1}
    briefing.situation["buildings"][targets[1]] = {"rail": 1}
    orders = orders_of("balanced", briefing)
    assert [b["region"] for b in orders["bomb"]] == [targets[0], targets[1]]
    valid, rejected = validate_orders(state, game_map, CATALOG, settings, briefing.nation_id, orders)
    assert not rejected


def test_bombing_is_paid_from_what_builds_leave():
    state, game_map, settings, briefing = scene(aviation=2, points=16)
    targets = near_enemy(briefing)
    briefing.situation["buildings"][targets[0]] = {"factory": 1}
    orders = orders_of("balanced", briefing)
    valid, rejected = validate_orders(state, game_map, CATALOG, settings, briefing.nation_id, orders)
    assert not rejected
