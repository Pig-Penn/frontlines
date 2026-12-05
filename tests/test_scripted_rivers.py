"""Scripted leaders and rivers (contracts 9.4, 9.9): their odds and route
estimates mirror the engine's river rules, read only from the briefing."""

import copy
import json

import pytest

from frontlines.briefing import build_briefing
from frontlines.engine.movement import find_path
from frontlines.leaders.scripted import STRATEGIES, STYLES, ScriptedLeader, _Planner
from frontlines.model import (
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    River,
    Settings,
    load_default_catalog,
    rng_for,
)
from frontlines.orders import validate_orders
from frontlines.setup import initial_state

NATIONS = ("ardenia", "valmark")
COLUMNS, ROWS = 4, 3
# Row-major ids on a 4 x 3 grid:   r01 r02 | r03 r04
# columns 0-1 Ardenia,             r05 r06 | r07 r08
# columns 2-3 Valmark.             r09 r10 | r11 r12
# The river runs down the front on rows 0 and 1 and cuts r01 from r05, so
# the bottom row is a crossing without a river and both sides have routes
# with and without one.
RIVER_BORDERS = [("r02", "r03"), ("r06", "r07"), ("r01", "r05"), ("r11", "r12")]


def river_map(rivers=True) -> GameMap:
    regions = {}
    for row in range(ROWS):
        for column in range(COLUMNS):
            index = row * COLUMNS + column
            rid = f"r{index + 1:02d}"
            neighbors = sorted(
                f"r{r * COLUMNS + c + 1:02d}"
                for r, c in ((row - 1, column), (row + 1, column),
                             (row, column - 1), (row, column + 1))
                if 0 <= r < ROWS and 0 <= c < COLUMNS)
            regions[rid] = Region(
                id=rid, name=f"Place{index + 1}", terrain="plains", neighbors=neighbors,
                resources={"production": 2}, capacity=4,
                owner="ardenia" if column < COLUMNS // 2 else "valmark",
                city=rid in ("r05", "r08"))
    game_map = GameMap(
        name="River grid", seed=None, width=1000, height=700,
        nations=[NationDef("ardenia", "Ardenia", "#b5483a", "r05"),
                 NationDef("valmark", "Valmark", "#3a6ea5", "r08")],
        regions=regions, starting_units=None,
        rivers=[River("Vessa", list(RIVER_BORDERS))] if rivers else [])
    game_map.validate()
    return game_map


def catalog_with_rivers(path_cost=None):
    catalog = load_default_catalog()
    catalog.rules.setdefault("river_attack_mult", 0.7)
    catalog.rules.setdefault("river_path_cost", 1)
    if path_cost is not None:
        catalog.rules["river_path_cost"] = path_cost
    return catalog


def hand_state(game_map, units, owners=None, points=20):
    catalog = load_default_catalog()
    state = GameState(
        turn=5, date="1918-06", status="running", outcome=None,
        nations={n.id: NationState(points, 0) for n in game_map.nations},
        owners={rid: r.owner for rid, r in game_map.regions.items()},
        units={}, build_queue=[], next_unit_seq=1)
    for nation, unit_type, region in units:
        state.new_unit(nation, unit_type, region, catalog)
    state.owners.update(owners or {})
    return state


def briefing_for(state, game_map, nation, catalog=None, settings=None):
    """The real briefing: its river fields come from ``briefing.py`` alone."""
    catalog = catalog or catalog_with_rivers()
    settings = settings or Settings(seed=1)
    return build_briefing(state, game_map, catalog, settings, nation, None)


def planner(briefing, strategy="balanced"):
    return _Planner(briefing, STYLES[strategy], strategy, rng_for(1, briefing.turn, "test"))


def flat_copy(briefing):
    """The same briefing without any river field: what a flat map gives."""
    flat = copy.deepcopy(briefing)
    for info in flat.static["regions"].values():
        info.pop("river_neighbors", None)
    flat.static["rules"].pop("river_attack_mult", None)
    flat.static["rules"].pop("river_path_cost", None)
    return flat


# ---------------------------------------------------------------------------
# Attack odds
# ---------------------------------------------------------------------------

def odds_setup():
    game_map = river_map()
    # r03 taken by Ardenia: r03 -> r07 is a crossing without a river,
    # r06 -> r07 is across the Vessa.
    state = hand_state(game_map, [
        ("ardenia", "infantry", "r06"),
        ("ardenia", "infantry", "r03"),
        ("valmark", "infantry", "r07"),
    ], owners={"r03": "ardenia"})
    briefing = briefing_for(state, game_map, "ardenia")
    return briefing, planner(briefing), planner(flat_copy(briefing))


def test_odds_fall_by_the_multiplier_for_river_crossers_only():
    briefing, river, flat = odds_setup()
    mult = briefing.static["rules"]["river_attack_mult"]
    assert mult == pytest.approx(0.7)
    crosser = river.units[river.mine_in["r06"][0]]
    dry = river.units[river.mine_in["r03"][0]]

    # One attacker each: the odds are proportional to attacker power.
    assert river._odds([crosser], "r07") == pytest.approx(flat._odds([crosser], "r07") * mult)
    assert river._odds([dry], "r07") == flat._odds([dry], "r07")

    # Both together: only the crosser's share is cut, the flank bonus stays.
    flank = 1 + briefing.static["rules"]["flank_bonus"]
    expected_power = (flat._attack_value(crosser, "r07") * mult
                      + flat._attack_value(dry, "r07")) * flank
    flat_power = (flat._attack_value(crosser, "r07") + flat._attack_value(dry, "r07")) * flank
    assert river._odds([crosser, dry], "r07") == pytest.approx(
        flat._odds([crosser, dry], "r07") * expected_power / flat_power)


def test_attack_value_uses_the_units_own_region_as_origin():
    _, river, flat = odds_setup()
    crosser = river.units[river.mine_in["r06"][0]]
    assert river._attack_value(crosser, "r07") == pytest.approx(
        flat._attack_value(crosser, "r07") * 0.7)
    # r06 -> r10 is no river border.
    assert river._attack_value(crosser, "r10") == flat._attack_value(crosser, "r10")


def test_enemy_threat_across_a_river_is_cut_too():
    game_map = river_map()
    state = hand_state(game_map, [("ardenia", "infantry", "r06"),
                                  ("valmark", "infantry", "r07"),
                                  ("valmark", "infantry", "r11")])
    briefing = briefing_for(state, game_map, "ardenia")
    river, flat = planner(briefing), planner(flat_copy(briefing))
    by_region = {u["region"]: u for u in river.enemy_units}
    # r06 is threatened from r07 (across the river) and r10 from r11 (not).
    assert river._enemy_threat("r06") == pytest.approx(
        flat._attack_value(by_region["r07"], "r06") * 0.7)
    assert river._enemy_threat("r10") == flat._enemy_threat("r10")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def oracle_route(static, owners, nation, start, goal):
    """Contracts 5.1 and 9.4 by brute force: a neighbouring goal is entered
    directly; otherwise every simple path, cheapest first, then the
    lexicographically smallest list of ids."""
    if start == goal:
        return []
    rules = static["rules"]
    regions = static["regions"]
    if goal in regions[start]["neighbors"]:
        return [goal]
    best = None

    def walk(here, path, cost, seen):
        nonlocal best
        if here == goal:
            key = (cost, path)
            if best is None or key < best:
                best = key
            return
        for n in regions[here]["neighbors"]:
            if n in seen:
                continue
            step = (rules["own_region_path_cost"] if owners[n] == nation
                    else rules["enemy_region_path_cost"])
            if n in regions[here].get("river_neighbors", []):
                step += rules.get("river_path_cost", 0)
            walk(n, path + [n], cost + step, seen | {n})

    walk(start, [], 0, {start})
    return None if best is None else best[1]


OWNER_MIXES = [
    {},
    {"r03": "ardenia", "r11": "ardenia"},
    {"r06": "valmark", "r10": "valmark", "r01": "valmark"},
]


@pytest.mark.parametrize("path_cost", [1, 3])
@pytest.mark.parametrize("mix", range(len(OWNER_MIXES)))
def test_engine_route_matches_the_rules_on_a_river_map(mix, path_cost):
    game_map = river_map()
    catalog = catalog_with_rivers(path_cost)
    state = hand_state(game_map, [], owners=OWNER_MIXES[mix])
    for nation in NATIONS:
        p = planner(briefing_for(state, game_map, nation, catalog))
        for start in game_map.regions:
            for goal in game_map.regions:
                assert p._engine_route(start, goal) == oracle_route(
                    p.b.static, state.owners, nation, start, goal), (nation, start, goal)


def test_a_river_changes_the_route():
    game_map = river_map()
    state = hand_state(game_map, [], owners={"r11": "ardenia"})
    briefing = briefing_for(state, game_map, "ardenia", catalog_with_rivers(3))
    # r05 -> r07 by r06 and over the river costs 1 + 6; round by r10 and r11
    # 1 + 1 + 1 + 3 (ties to r06 before r09).
    assert planner(briefing)._engine_route("r05", "r07") == ["r06", "r10", "r11", "r07"]
    assert planner(flat_copy(briefing))._engine_route("r05", "r07") == ["r06", "r07"]


def test_a_neighbouring_goal_is_entered_directly_even_across_a_river():
    game_map = river_map()
    state = hand_state(game_map, [], owners={"r11": "ardenia"})
    briefing = briefing_for(state, game_map, "ardenia", catalog_with_rivers(3))
    # Over the river costs 3 + 3, round by r10 and r11 only 1 + 1 + 3: still direct.
    assert planner(briefing)._engine_route("r06", "r07") == ["r07"]


@pytest.mark.parametrize("path_cost", [1, 3])
def test_engine_route_matches_find_path(path_cost):
    game_map = river_map()
    catalog = catalog_with_rivers(path_cost)
    for mix in OWNER_MIXES:
        state = hand_state(game_map, [], owners=mix)
        for nation in NATIONS:
            p = planner(briefing_for(state, game_map, nation, catalog))
            for start in game_map.regions:
                for goal in game_map.regions:
                    assert p._engine_route(start, goal) == find_path(
                        game_map, state.owners, catalog, nation, start, goal), \
                        (mix, nation, start, goal)


# ---------------------------------------------------------------------------
# The briefing's river fields, and flat maps
# ---------------------------------------------------------------------------

def test_briefing_river_fields_match_the_map():
    game_map = river_map()
    catalog = catalog_with_rivers()
    state = hand_state(game_map, [])
    static = build_briefing(state, game_map, catalog, Settings(seed=1), "ardenia",
                            None).static
    for rid, info in static["regions"].items():
        assert set(info["river_neighbors"]) == {
            n for n in game_map.regions[rid].neighbors if game_map.river_between(rid, n)}
        assert set(info["river_neighbors"]) <= set(info["neighbors"])
    assert static["rules"]["river_attack_mult"] == catalog.rules["river_attack_mult"]
    assert static["rules"]["river_path_cost"] == catalog.rules["river_path_cost"]


def test_a_planner_without_river_fields_sees_no_rivers():
    game_map = river_map(rivers=False)
    state = hand_state(game_map, [("ardenia", "infantry", "r06"),
                                  ("valmark", "infantry", "r07")])
    briefing = build_briefing(state, game_map, load_default_catalog(), Settings(seed=1),
                              "ardenia", None)
    assert all("river_neighbors" not in info for info in briefing.static["regions"].values())
    assert planner(briefing).river_borders == frozenset()


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_empty_river_fields_change_nothing(strategy):
    game_map = river_map(rivers=False)
    catalog = catalog_with_rivers()
    for seed in (1, 2, 3):
        settings = Settings(seed=seed)
        state = initial_state(game_map, catalog, settings)
        for nation in NATIONS:
            plain = build_briefing(state, game_map, catalog, settings, nation, None)
            marked = copy.deepcopy(plain)
            for info in marked.static["regions"].values():
                info["river_neighbors"] = []
            a = ScriptedLeader(strategy, nation, seed).take_turn(flat_copy(plain), 30.0)
            b = ScriptedLeader(strategy, nation, seed).take_turn(marked, 30.0)
            assert json.dumps(a.orders) == json.dumps(b.orders)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_orders_on_a_river_map_are_valid(strategy):
    game_map = river_map()
    catalog = catalog_with_rivers()
    for seed in (1, 2, 3):
        settings = Settings(seed=seed)
        state = initial_state(game_map, catalog, settings)
        for nation in NATIONS:
            briefing = build_briefing(state, game_map, catalog, settings, nation, None)
            result = ScriptedLeader(strategy, nation, seed).take_turn(briefing, 30.0)
            _, rejections = validate_orders(state, game_map, catalog, settings, nation,
                                            result.orders)
            assert rejections == []
