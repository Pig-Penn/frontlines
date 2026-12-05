"""Scripted leaders with oil and steel in play (phase 4 stage B, contracts 11.8).

The unit tests build a stage A economy briefing (``eco_briefing`` from
``test_scripted_economy``) and add the keys pinned in contracts 11.7 by hand
(``res_briefing``), so they test the leader against the contract alone.

``test_hand_keyed_games_have_no_rejections`` plays whole games against the
validator and the engine; it adds the 11.7 keys by hand only if the briefing
does not write them, so it runs with or without the briefing part of stage B.
The tests at the end (games through the runner, and the hand-added keys
compared with the briefing's) are skipped unless ``build_briefing`` writes
``static["resources"]``.
"""

import pytest

from frontlines.briefing import build_briefing
from frontlines.engine.resolve import resolve_turn
from frontlines.fog import update_beliefs
from frontlines.leaders.base import make_leader
from frontlines.leaders.scripted import STRATEGIES, ScriptedLeader
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog, uses_resources
from frontlines.orders import validate_orders
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from frontlines.storage import RunDir

from test_scripted import FIXTURE, hand_state, targets_of
from test_scripted_economy import check_valid, constructs, eco_briefing, front_state, planner


@pytest.fixture(scope="module")
def fixture_map():
    return RunDir(FIXTURE).load_map()


def add_resource_keys(briefing, deposits, stock, income=None, fog_enemy=False):
    """Add the 11.7 keys to a briefing in place. ``deposits`` is
    ``{region: {"oil" or "steel": amount}}``; ``stock`` and ``income`` are
    ``{nation: (oil, steel)}``. With ``fog_enemy`` the enemy's stockpile is
    ``None``, as with fog on."""
    catalog = load_default_catalog()
    static, sit = briefing.static, briefing.situation
    static["resources"] = True
    for type_id, info in static["unit_types"].items():
        info["oil"] = catalog.units[type_id].oil
        info["steel"] = catalog.units[type_id].steel
    for kind, info in (static.get("buildings") or {}).items():
        info["oil"] = catalog.buildings[kind].oil
        info["steel"] = catalog.buildings[kind].steel
    for region_id, info in static["regions"].items():
        found = deposits.get(region_id) or {}
        info["oil"] = found.get("oil", 0)
        info["steel"] = found.get("steel", 0)
    for nation_id, info in sit["nations"].items():
        oil, steel = stock[nation_id]
        hidden = fog_enemy and nation_id != briefing.nation_id
        info["oil"] = None if hidden else oil
        info["steel"] = None if hidden else steel
        info["oil_income"], info["steel_income"] = (income or {}).get(nation_id, (0, 0))
    return briefing


def res_briefing(state, game_map, nation, oil=4, steel=4, deposits=None, **kwargs):
    """A stage A economy briefing (``eco_briefing``) with the 11.7 keys."""
    briefing = eco_briefing(state, game_map, nation, **kwargs)
    stock = {nid: ((oil, steel) if nid == nation else (4, 4)) for nid in briefing.situation["nations"]}
    return add_resource_keys(briefing, deposits or {}, stock)


def check_paid(briefing, orders, full=True):
    """``check_valid`` (points, men, room, construct rules) plus 11.4: oil and
    steel paid in order, builds then constructions, never below 0. With
    ``full`` False only oil and steel are checked (in a real game the
    validator checks the rest, with room as the engine counts it)."""
    if full:
        check_valid(briefing, orders)
    static, sit = briefing.static, briefing.situation
    oil = sit["nations"][briefing.nation_id]["oil"]
    steel = sit["nations"][briefing.nation_id]["steel"]
    for item in orders["builds"]:
        info = static["unit_types"][item["unit_type"]]
        oil -= info.get("oil", 0) * item["count"]
        steel -= info.get("steel", 0) * item["count"]
        assert oil >= 0 and steel >= 0, item
    for item in orders["construct"]:
        info = static["buildings"][item["building"]]
        oil -= info.get("oil", 0)
        steel -= info.get("steel", 0)
        assert oil >= 0 and steel >= 0, item


def built(orders):
    counts = {}
    for item in orders["builds"]:
        counts[item["unit_type"]] = counts.get(item["unit_type"], 0) + item["count"]
    return counts


# ---------------------------------------------------------------------------
# Oil and steel limit the builds
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", STRATEGIES)
def test_oil_and_steel_limit_the_builds(fixture_map, strategy):
    state = front_state(fixture_map, points=500)
    for oil, steel in ((0, 0), (0, 5), (1, 1), (2, 1), (2, 2), (3, 5), (5, 3), (40, 40)):
        for seed in range(6):
            briefing = res_briefing(state, fixture_map, "ardenia", oil=oil, steel=steel,
                                    men=500, seed=seed)
            orders = ScriptedLeader(strategy, "ardenia", seed).take_turn(briefing, 30.0).orders
            check_paid(briefing, orders)
            counts = built(orders)
            if oil < 2 or steel < 2:
                assert "tank" not in counts, (oil, steel, counts)
            if steel < 1:
                assert "artillery" not in counts, (oil, steel, counts)
            assert 2 * counts.get("tank", 0) <= oil
            assert 2 * counts.get("tank", 0) + counts.get("artillery", 0) <= steel
            # Short of oil and steel is not short of money: the points and
            # the men still buy the types that need neither.
            assert orders["builds"], (oil, steel, seed)


def test_resource_short_types_are_redrawn_not_dropped(fixture_map):
    # The aggressor wants tanks most. With no oil, every unit it buys is
    # still bought, from the types it can pay for.
    state = front_state(fixture_map, points=500)
    rich_total = poor_total = 0
    tanks = 0
    for seed in range(8):
        rich = res_briefing(state, fixture_map, "ardenia", oil=100, steel=100, men=500, seed=seed)
        poor = res_briefing(state, fixture_map, "ardenia", oil=0, steel=100, men=500, seed=seed)
        rich_orders = ScriptedLeader("aggressor", "ardenia", seed).take_turn(rich, 30.0).orders
        poor_orders = ScriptedLeader("aggressor", "ardenia", seed).take_turn(poor, 30.0).orders
        check_paid(rich, rich_orders)
        check_paid(poor, poor_orders)
        tanks += built(rich_orders).get("tank", 0)
        assert "tank" not in built(poor_orders)
        rich_total += sum(built(rich_orders).values())
        poor_total += sum(built(poor_orders).values())
    assert tanks > 0
    assert poor_total >= rich_total    # the cheaper types fill the same city room


def test_plenty_of_oil_and_steel_changes_nothing(fixture_map):
    # With stockpiles that cannot run out and no deposits, the orders are the
    # stage A orders: no draw changes, nothing else is read differently.
    state = front_state(fixture_map, points=200)
    for strategy in STRATEGIES:
        for seed in range(3):
            for men in (0, 30, 500):
                plain = eco_briefing(state, fixture_map, "ardenia", men=men, seed=seed)
                rich = res_briefing(state, fixture_map, "ardenia", oil=10**6, steel=10**6,
                                    men=men, seed=seed)
                a = ScriptedLeader(strategy, "ardenia", seed).take_turn(plain, 30.0).orders
                b = ScriptedLeader(strategy, "ardenia", seed).take_turn(rich, 30.0).orders
                assert a == b, (strategy, seed, men)


def test_resource_orders_are_deterministic(fixture_map):
    state = two_front_state(fixture_map)
    deposits = {"r03": {"oil": 1}, "r10": {"steel": 1}}
    for strategy in STRATEGIES:
        for seed in range(3):
            briefing = res_briefing(state, fixture_map, "ardenia", oil=3, steel=3,
                                    deposits=deposits, men=40, seed=seed)
            first = ScriptedLeader(strategy, "ardenia", seed).take_turn(briefing, 30.0).orders
            again = ScriptedLeader(strategy, "ardenia", seed).take_turn(briefing, 30.0).orders
            check_paid(briefing, first)
            assert first == again


def test_resource_keys_without_the_flag_are_ignored(fixture_map):
    # A briefing without ``static["resources"]`` is a stage A briefing, even
    # with stray oil and steel keys: the orders are exactly stage A's.
    state = front_state(fixture_map, points=300)
    for strategy in STRATEGIES:
        for seed in range(3):
            plain = eco_briefing(state, fixture_map, "ardenia", men=500, seed=seed)
            stray = res_briefing(state, fixture_map, "ardenia", oil=0, steel=0, men=500,
                                 seed=seed, deposits={"r03": {"oil": 1}, "r10": {"steel": 2}})
            del stray.static["resources"]
            a = ScriptedLeader(strategy, "ardenia", seed).take_turn(plain, 30.0).orders
            b = ScriptedLeader(strategy, "ardenia", seed).take_turn(stray, 30.0).orders
            assert a == b, (strategy, seed)


# ---------------------------------------------------------------------------
# Factories cost steel
# ---------------------------------------------------------------------------

RAILED = {r: {"rail": 1} for r in ("r05", "r06", "r02", "r01", "r10", "r09")}


def test_a_factory_the_steel_cannot_pay_is_skipped(fixture_map):
    # Men 0: no builds, so the points go to buildings. The balanced leader's
    # rail is all built, so it wants factories (40 points each, 100 points).
    state = front_state(fixture_map, points=100)
    found = {}
    for steel in (0, 1, 2, 3, 4, 50):
        briefing = res_briefing(state, fixture_map, "ardenia", oil=0, steel=steel, men=0,
                                men_income=0, buildings=RAILED)
        orders = ScriptedLeader("balanced", "ardenia", 1).take_turn(briefing, 30.0).orders
        check_paid(briefing, orders)
        assert all(kind == "factory" for kind, _ in constructs(orders))
        found[steel] = len(constructs(orders))
    assert found == {0: 0, 1: 0, 2: 1, 3: 1, 4: 2, 50: 2}


def test_steel_spent_on_units_is_not_spent_twice(fixture_map):
    # Plenty of points but men for only a little: whatever steel the builds
    # take is gone before the constructions are paid.
    state = front_state(fixture_map, points=300)
    for strategy in STRATEGIES:
        for seed in range(6):
            for steel in (1, 2, 3, 4):
                briefing = res_briefing(state, fixture_map, "ardenia", oil=4, steel=steel,
                                        men=12, men_income=0, buildings=RAILED, seed=seed)
                orders = ScriptedLeader(strategy, "ardenia", seed).take_turn(briefing,
                                                                             30.0).orders
                check_paid(briefing, orders)


def test_rail_and_forts_need_no_steel(fixture_map):
    state = front_state(fixture_map, points=100)
    for strategy, kind in (("aggressor", "rail"), ("turtle", "fort")):
        briefing = res_briefing(state, fixture_map, "ardenia", oil=0, steel=0, men=0,
                                men_income=0)
        orders = ScriptedLeader(strategy, "ardenia", 1).take_turn(briefing, 30.0).orders
        check_paid(briefing, orders)
        assert constructs(orders) and {k for k, _ in constructs(orders)} == {kind}


# ---------------------------------------------------------------------------
# Deposits: targets, defenders, turtle forts
#
# Fixture map:
#
#     r01 r02 | r03 r04        Ardenia: r01 r02 r05 r06 r09 r10, capital r05
#     r05 r06 | r07 r08        Valmark: r03 r04 r07 r08 r11 r12, capital r08
#     r09 r10 | r11 r12
# ---------------------------------------------------------------------------

def two_front_state(game_map, stack=True):
    """One enemy infantry in r03 and in r11 (two hops from Valgrad), and with
    ``stack`` a strong stack in r07 (one hop)."""
    units = [
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r02", None),
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "infantry", "r10", None),
        ("valmark", "infantry", "r03", None),
        ("valmark", "infantry", "r11", None),
        ("valmark", "infantry", "r08", None),
    ]
    if stack:
        units += [("valmark", "tank", "r07", None), ("valmark", "tank", "r07", None),
                  ("valmark", "artillery", "r07", None)]
    return hand_state(game_map, units, points=0)


def test_a_deposit_raises_an_attack_target(fixture_map):
    state = two_front_state(fixture_map)
    # Balanced, not stronger: weakest first. r11 (hills, defence 7) is weaker
    # than r03 (mountains, 8.75), unless r03 has a deposit (8.75 / 1.5).
    for deposits, order in (({}, ["r11", "r03", "r07"]),
                            ({"r11": {"oil": 1}}, ["r11", "r03", "r07"]),
                            ({"r03": {"steel": 1}}, ["r03", "r11", "r07"]),
                            ({"r10": {"oil": 1}}, ["r11", "r03", "r07"])):   # own region
        p = planner(res_briefing(state, fixture_map, "ardenia", deposits=deposits), "balanced")
        assert not p._advantage()
        assert p._attack_targets() == order, deposits
    # Aggressor: nearest Valgrad first (r07), unless a deposit two hops out
    # counts as one hop nearer and is the weaker.
    for deposits, order in (({}, ["r07", "r11", "r03"]),
                            ({"r11": {"oil": 1}}, ["r11", "r07", "r03"]),
                            ({"r03": {"steel": 1}}, ["r03", "r07", "r11"])):
        p = planner(res_briefing(state, fixture_map, "ardenia", deposits=deposits), "aggressor")
        assert p._attack_targets() == order, deposits
    # The same deposits without resources in play change nothing.
    p = planner(eco_briefing(state, fixture_map, "ardenia"), "aggressor")
    assert p._attack_targets() == ["r07", "r11", "r03"]


def test_a_deposit_never_outranks_the_enemy_capital(fixture_map):
    # Ardenia holds r07 and r11 too: it borders Valgrad (r08, two infantry in
    # a city), r12 next to it (one infantry) and r03 (empty, two hops out).
    owners = {rid: r.owner for rid, r in fixture_map.regions.items()}
    owners["r07"] = owners["r11"] = "ardenia"
    state = hand_state(fixture_map, [
        ("ardenia", "infantry", "r07", None),
        ("ardenia", "infantry", "r11", None),
        ("ardenia", "infantry", "r02", None),
        ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r12", None),
    ], points=0, owners=owners)
    for deposits, order in (({}, ["r08", "r12", "r03"]),
                            ({"r12": {"oil": 1}}, ["r08", "r12", "r03"]),
                            ({"r03": {"steel": 1}}, ["r08", "r03", "r12"])):
        p = planner(res_briefing(state, fixture_map, "ardenia", deposits=deposits), "aggressor")
        assert p._attack_targets() == order, deposits


def test_a_scarce_attacker_goes_for_the_deposit(fixture_map):
    # Valmark holds r02 too, so r06 borders r02 and r07, both hills held by
    # one infantry. The infantry in r06 holds it; its two artillery are enough
    # for one attack, not two: they take the nearer Valgrad (r07) unless r02
    # has a deposit.
    owners = {rid: r.owner for rid, r in fixture_map.regions.items()}
    owners["r02"] = "valmark"
    state = hand_state(fixture_map, [
        ("ardenia", "infantry", "r06", None),
        ("ardenia", "artillery", "r06", None),
        ("ardenia", "artillery", "r06", None),
        ("ardenia", "infantry", "r05", None),
        ("ardenia", "infantry", "r05", None),
        ("valmark", "infantry", "r02", None),
        ("valmark", "infantry", "r07", None),
        ("valmark", "infantry", "r08", None),
        ("valmark", "infantry", "r04", None),
    ], points=0, owners=owners)
    picks = {}
    for where in (None, "r02", "r07"):
        deposits = {where: {"oil": 1}} if where else {}
        briefing = res_briefing(state, fixture_map, "ardenia", deposits=deposits)
        orders = ScriptedLeader("balanced", "ardenia", 1).take_turn(briefing, 30.0).orders
        check_paid(briefing, orders)
        moves = targets_of(orders)
        picks[where] = (moves.get("u2"), moves.get("u3"))
    assert picks == {None: ("r07", "r07"), "r02": ("r02", "r02"), "r07": ("r07", "r07")}


def test_a_deposit_draws_reserves_to_defend_it(fixture_map):
    # Turtle: two garrison units stay in Ardin, the third is a reserve. r02
    # and r10 each face one infantry with one of their own; r10 (plains) is
    # the weaker defence (need 4/6 against r02's 4/8 on hills), so it gets the
    # reserve, unless r02 has a deposit (4/8 * 1.5). r06 faces nothing.
    state = two_front_state(fixture_map, stack=False)
    sent = {}
    for deposits in ({}, {"r02": {"steel": 1}}, {"r10": {"oil": 1}}, {"r01": {"oil": 1}}):
        briefing = res_briefing(state, fixture_map, "ardenia", deposits=deposits, men=0,
                                men_income=0)
        orders = ScriptedLeader("turtle", "ardenia", 1).take_turn(briefing, 30.0).orders
        check_paid(briefing, orders)
        moves = targets_of(orders)
        assert len(moves) == 1, moves
        sent[next(iter(deposits), None)] = next(iter(moves.values()))
    assert sent == {None: "r10", "r02": "r02", "r10": "r10", "r01": "r10"}
    # The weight applies only with resources in play.
    plain = eco_briefing(state, fixture_map, "ardenia", men=0, men_income=0)
    orders = ScriptedLeader("turtle", "ardenia", 1).take_turn(plain, 30.0).orders
    assert set(targets_of(orders).values()) == {"r10"}


def test_turtle_forts_deposit_regions_on_the_border_first(fixture_map):
    state = front_state(fixture_map, points=100)

    def forts(deposits):
        briefing = res_briefing(state, fixture_map, "ardenia", deposits=deposits, men=0,
                                men_income=0)
        orders = ScriptedLeader("turtle", "ardenia", 1).take_turn(briefing, 30.0).orders
        check_paid(briefing, orders)
        return [r for _, r in constructs(orders)]

    # Stage A order: border by threat (r06 faces the most), the capital, its
    # neighbours.
    assert forts({}) == ["r06", "r02", "r10", "r05", "r01"]
    assert forts({"r10": {"oil": 1}}) == ["r10", "r06", "r02", "r05", "r01"]
    # Among deposit regions, most threatened first (r02 faces r03, r10 nothing).
    assert forts({"r10": {"oil": 1}, "r02": {"steel": 1}}) == ["r02", "r10", "r06", "r05",
                                                               "r01"]
    # A deposit off the border changes nothing.
    assert forts({"r01": {"oil": 1}, "r09": {"steel": 1}}) == ["r06", "r02", "r10", "r05",
                                                              "r01"]


# ---------------------------------------------------------------------------
# Whole games against the engine, with the 11.7 keys added by hand when the
# briefing does not write them yet (it runs today).
# ---------------------------------------------------------------------------

def keyed_briefing(state, game_map, catalog, settings, nation_id, last_record, beliefs):
    briefing = build_briefing(state, game_map, catalog, settings, nation_id, last_record,
                              beliefs=beliefs)
    if "resources" not in briefing.static:
        add_state_resource_keys(briefing, state, game_map, settings.fog)
    return briefing


def add_state_resource_keys(briefing, state, game_map, fog):
    """``add_resource_keys`` from a real state and map: the deposits on the
    map, the stockpiles in the state, and each nation's income in oil and
    steel as the sum of the deposits it holds (public, contracts 11.6)."""
    deposits = {rid: {k: r.resources[k] for k in ("oil", "steel") if k in r.resources}
                for rid, r in game_map.regions.items()}
    stock = {nid: (n.oil, n.steel) for nid, n in state.nations.items()}
    income = {nid: tuple(sum(deposits.get(rid, {}).get(kind, 0)
                             for rid, owner in state.owners.items() if owner == nid)
                         for kind in ("oil", "steel"))
              for nid in state.nations}
    add_resource_keys(briefing, deposits, stock, income, fog_enemy=fog)


@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("pair", [("balanced", "turtle"), ("aggressor", "balanced"),
                                  ("turtle", "aggressor"), ("aggressor", "aggressor")])
def test_hand_keyed_games_have_no_rejections(pair, fog):
    seed = 7
    game_map = generate_map(seed, 16, economy=True)
    catalog = load_default_catalog()
    settings = Settings(seed=seed, max_turns=12, economy=True, fog=fog)
    assert uses_resources(game_map, settings)
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, []) if fog else {}
    ids = [nation.id for nation in game_map.nations]
    leaders = {nid: ScriptedLeader(strategy, nid, seed) for nid, strategy in zip(ids, pair)}
    record = None
    paid = 0
    for _ in range(settings.max_turns):
        if state.status != "running":
            break
        orders = {}
        for nid in ids:
            briefing = keyed_briefing(state, game_map, catalog, settings, nid, record, beliefs)
            raw = leaders[nid].take_turn(briefing, 30.0).orders
            check_paid(briefing, raw, full=False)
            valid, rejected = validate_orders(state, game_map, catalog, settings, nid, raw)
            assert rejected == [], (state.turn, nid, rejected)
            orders[nid] = valid
        result = resolve_turn(state, game_map, catalog, settings, orders)   # raises if unpaid
        for event in result.events:
            if event["type"] in ("build_started", "construction_started"):
                paid += event.get("oil", 0) + event.get("steel", 0)
        state = result.state
        for nation in state.nations.values():
            assert nation.oil >= 0 and nation.steel >= 0
        record = {"events": result.events, "orders": {}, "rejections": {}, "leaders": {}}
        if fog:
            beliefs = update_beliefs(beliefs, state, game_map, catalog, settings, result.events)
    assert paid > 0


# ---------------------------------------------------------------------------
# Whole games through the runner.
#
# GATED ON THE STAGE B BRIEFING PART: skipped until ``build_briefing`` writes
# ``static["resources"]`` (contracts 11.7) on a map with deposits. They turn
# themselves on when it lands.
# ---------------------------------------------------------------------------

def _resources_in_briefing() -> bool:
    try:
        game_map = generate_map(4, 12, economy=True)
        catalog = load_default_catalog()
        settings = Settings(seed=4, economy=True)
        state = initial_state(game_map, catalog, settings)
        briefing = build_briefing(state, game_map, catalog, settings,
                                  game_map.nations[0].id, None)
        return briefing.static.get("resources") is True
    except Exception:
        return False


@pytest.mark.skipif(not _resources_in_briefing(),
                    reason="the briefing does not write the oil and steel keys yet "
                           "(phase 4 stage B, contracts 11.7)")
@pytest.mark.parametrize("pair", [("balanced", "turtle"), ("aggressor", "balanced"),
                                  ("turtle", "aggressor")])
@pytest.mark.parametrize("fog", [False, True])
def test_a_resource_game_has_no_rejections(tmp_path, pair, fog):
    game_map = generate_map(5, 16, economy=True)
    settings = Settings(seed=5, max_turns=10, economy=True, fog=fog)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": pair[0]},
             second: {"kind": "scripted", "strategy": pair[1]}}
    run_dir = create_run(tmp_path, "g", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, {nid: make_leader(spec, nid, 5) for nid, spec in specs.items()})
    paid = 0
    for n in range(1, manifest["latest_turn"] + 1):
        record = run_dir.read_turn(n)["record"]
        assert record["rejections"] == {first: [], second: []}, (n, record["rejections"])
        assert not any(leader["missed_deadline"] for leader in record["leaders"].values())
        for event in record["events"]:
            if event["type"] in ("build_started", "construction_started"):
                paid += event.get("oil", 0) + event.get("steel", 0)
    assert paid > 0


@pytest.mark.skipif(not _resources_in_briefing(),
                    reason="the briefing does not write the oil and steel keys yet "
                           "(phase 4 stage B, contracts 11.7)")
@pytest.mark.parametrize("fog", [False, True])
def test_hand_added_keys_match_the_briefing(fog):
    """The keys these tests add by hand are the ones the briefing writes."""
    game_map = generate_map(6, 16, economy=True)
    catalog = load_default_catalog()
    settings = Settings(seed=6, economy=True, fog=fog)
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, []) if fog else {}
    for nation in game_map.nations:
        real = build_briefing(state, game_map, catalog, settings, nation.id, None,
                              beliefs=beliefs)
        hand = build_briefing(state, game_map, catalog, settings, nation.id, None,
                              beliefs=beliefs)
        static, sit = hand.static, hand.situation
        del static["resources"]
        for table in (static["unit_types"], static["buildings"], static["regions"]):
            for info in table.values():
                info.pop("oil", None)
                info.pop("steel", None)
        for info in sit["nations"].values():
            for key in ("oil", "steel", "oil_income", "steel_income"):
                info.pop(key, None)
        add_state_resource_keys(hand, state, game_map, fog)
        assert hand.static == real.static
        assert hand.situation == real.situation
