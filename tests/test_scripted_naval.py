"""Scripted leaders at sea (contracts 15.9), on the coast of ``naval_world``.

The aggressor plays Ardenia unless a test says otherwise: capital r01, port r02
beside s01 and s02, front r03 against r04. From s02 a transport reaches s03 (r04)
and s04 (r05, r07). Both are behind the enemy front; r05 is a city next to the
enemy capital, and taking it cuts r04 off, so it is the better beach.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders import scripted
from frontlines.leaders.base import make_leader
from frontlines.leaders.scripted import HOME_FLEET, STRATEGIES, ScriptedLeader
from frontlines.mapgen import generate_map
from frontlines.model import BuildItem, Settings, load_default_catalog
from frontlines.orders import validate_orders
from frontlines.runner import create_run, run_game
from frontlines.storage import read_json
from naval_world import A, B, FOGNAVY, FULL, MAP, NAVY, S, U, world

FRONT = [U(f"u{i}", A, "infantry", "r03") for i in (3, 4, 5)]
INLAND = [U(f"u{i}", A, "infantry", "r09") for i in (6, 7, 8)]
PARTY = [U("u11", A, "infantry", "r02"), U("u12", A, "tank", "r02")]
ENEMY = [U(f"u{i}", B, "infantry", "r04") for i in (21, 22, 23)]
FLEET = [S("n1", A, "destroyer", "s02"), S("n2", A, "destroyer", "s02"),
         S("n3", A, "transport", "s02")]


def scene(units=(*FRONT, *INLAND, *PARTY, *ENEMY), ships=tuple(FLEET), **more):
    return world(units=units, ships=ships, **more)


def play(state, strategy="aggressor", nation=A, settings=NAVY, seen=None):
    """The leader's orders, which must all be valid. ``seen`` adds regions to
    what it sees under fog."""
    briefing = build_briefing(state, MAP, FULL, settings, nation, None)
    if seen is not None:
        briefing.situation["visible"] = sorted({*briefing.situation["visible"], *seen})
    orders = ScriptedLeader(strategy, nation, 1).take_turn(briefing, 1.0).orders
    valid, rejections = validate_orders(state, MAP, FULL, settings, nation, orders)
    assert rejections == []
    return orders, valid


def landers(valid) -> dict:
    return {uid: target for uid, (target, _, _) in valid.landings.items()}


def sails(valid) -> dict:
    return {sid: order.target for sid, order in valid.fleet.items() if order.type == "move"}


# ---------------------------------------------------------------------------
# Landing
# ---------------------------------------------------------------------------

def test_without_navy_there_are_no_naval_orders():
    state = scene()
    briefing = build_briefing(state, MAP, FULL, NAVY, A, None)
    del briefing.static["navy"]
    orders = ScriptedLeader("aggressor", A, 1).take_turn(briefing, 1.0).orders
    assert "fleet" not in orders
    assert all(item["action"] != "land" for item in orders["unit_orders"])


def test_it_lands_behind_the_front_with_every_warship_as_escort():
    orders, valid = play(scene())
    assert landers(valid) == {"u11": "r05", "u12": "r05"}
    assert {zone for _, _, zone in valid.landings.values()} == {"s04"}
    assert sails(valid) == {"n1": "s04", "n2": "s04"}
    assert "landing 2 units at r05" in orders["commentary"]


def test_under_fog_it_scouts_the_beach_and_lands_only_on_what_it_sees():
    orders, valid = play(scene(), settings=FOGNAVY)
    beach = orders["recon"][0]["region"]
    assert beach in ("r05", "r07") and not valid.landings
    orders, valid = play(scene(), settings=FOGNAVY, seen=["r05", "r07"])
    assert set(landers(valid)) == {"u11", "u12"}


def test_it_does_not_land_on_a_strong_garrison_or_beside_a_strong_force():
    guards = [U(f"u{30 + i}", B, "infantry", r) for i, r in enumerate(
        ("r05", "r05", "r05", "r07", "r07", "r07"))]
    _, valid = play(scene((*FRONT, *INLAND, *PARTY, *ENEMY, *guards)))
    assert not valid.landings


@pytest.mark.parametrize("ships", [
    [FLEET[2]],                                                        # no warship at all
    [*FLEET, S("n7", B, "destroyer", "s04"), S("n8", B, "destroyer", "s04")],  # an even fight
    [S("n1", A, "destroyer", "s02", strength=3), FLEET[2]],            # damaged
])
def test_the_transport_never_sails_without_enough_escort(ships):
    _, valid = play(scene(ships=ships))
    assert not valid.landings
    assert sails(valid).get("n3", "s02") in ("s01", "s02")


def test_under_fog_a_home_fleet_is_assumed_off_the_enemy_capital():
    briefing = build_briefing(scene(), MAP, FULL, FOGNAVY, A, None)
    planner = scripted._Planner(briefing, scripted.STYLES["aggressor"], "aggressor", None)
    assert [s["zone"] for s in planner.believed_fleet] == ["s05"] * HOME_FLEET
    assert not planner._sea_safe("s05", ["n1", "n2"])
    assert planner._sea_safe("s04", ["n1", "n2"])


def test_under_fog_a_fleet_is_assumed_where_the_sea_feeds_an_enemy_foothold():
    raider = U("u31", B, "infantry", "r02")

    def believed(*ships):
        state = world(units=[*INLAND, raider, *ENEMY], owners={"r02": B},
                      ports=("r01", "r05"), ships=ships)
        briefing = build_briefing(state, MAP, FULL, FOGNAVY, A, None)
        assert briefing.situation["visible_zones"] == ["s01"]
        planner = scripted._Planner(briefing, scripted.STYLES["balanced"], "balanced", None)
        return [s["zone"] for s in planner.believed_fleet]

    assert believed(S("n7", B, "transport", "s02")) == ["s02"] * HOME_FLEET + ["s05"] * HOME_FLEET
    assert believed() == ["s05"] * HOME_FLEET          # cut off: nothing feeds it


def test_a_small_army_sets_nobody_aside():
    _, valid = play(scene((*FRONT, *PARTY, *ENEMY)))
    assert not valid.landings


def test_the_capital_garrison_does_not_embark():
    # The only units at the port are the capital's garrison, u1 and u11.
    state = scene((*FRONT, *INLAND, U("u10", A, "infantry", "r09"), U("u11", A, "tank", "r01"),
                   *ENEMY), ports=("r01", "r05"),
                  ships=[replace(ship, zone="s01") for ship in FLEET])
    _, valid = play(state)
    assert not valid.landings


def test_missing_landers_are_built_in_the_port_or_walk_to_it():
    orders, valid = play(scene((*FRONT, *INLAND, *ENEMY)))
    assert not valid.landings
    walking = [uid for uid, order in valid.unit_orders.items()
               if order.type == "move" and order.target == "r02"]
    assert len(walking) >= 2 and set(walking) <= {"u6", "u7", "u8"}     # never the front's


def test_the_turtle_stays_home():
    orders, valid = play(scene(), "turtle")
    assert not valid.landings and not sails(valid)


def test_balanced_lands_only_with_the_advantage():
    _, valid = play(scene(), "balanced")
    assert not valid.landings                    # 10 units: too small an army
    more = [U(f"u{i}", A, "infantry", "r01") for i in (13, 14, 15)]
    _, valid = play(scene((*FRONT, *INLAND, *PARTY, *more, *ENEMY)), "balanced")
    assert set(landers(valid)) == {"u11", "u12"}
    crowd = [U(f"u{i}", B, "tank", "r06") for i in range(40, 44)] + [
        U(f"u{i}", B, "tank", "r08") for i in range(44, 47)]
    _, valid = play(scene((*FRONT, *INLAND, *PARTY, *more, *ENEMY, *crowd)), "balanced")
    assert not valid.landings                    # the enemy is stronger


# ---------------------------------------------------------------------------
# Footholds
# ---------------------------------------------------------------------------

ASHORE = [U("u13", A, "infantry", "r07"), U("u14", A, "infantry", "r07")]
AT_SEA = [S("n1", A, "destroyer", "s04"), S("n2", A, "destroyer", "s04"),
          S("n3", A, "transport", "s04")]
WALL = [U(f"u{30 + i}", B, "infantry", r) for i, r in enumerate(("r05",) * 3 + ("r08",) * 3)]


def foothold(units=(), ships=tuple(AT_SEA), **more):
    return scene((*FRONT, *INLAND, *ASHORE, *ENEMY, *WALL, *units), ships,
                 owners={"r07": A}, **more)


def test_the_transport_and_its_warships_stay_with_a_foothold():
    _, valid = play(foothold())
    assert not sails(valid)
    assert valid.unit_orders.get("u13", None) is None        # it holds already


def test_a_second_transport_reinforces_the_foothold():
    orders, valid = play(foothold(PARTY, [*AT_SEA, S("n9", A, "transport", "s02")]))
    assert set(landers(valid).values()) == {"r07"}
    assert {ship for _, ship, _ in valid.landings.values()} == {"n9"}
    assert "to r07" in orders["commentary"]


def test_one_unit_keeps_the_beach_while_the_others_push_on():
    empty = scene((*FRONT, *INLAND, *ASHORE, *ENEMY), AT_SEA, owners={"r07": A})
    _, valid = play(empty)
    moving = [uid for uid in ("u13", "u14") if uid in valid.unit_orders]
    assert len(moving) == 1


def test_a_linked_foothold_lets_the_transport_go_home():
    state = scene((*FRONT, *INLAND, *ASHORE), AT_SEA, owners={"r04": A, "r05": A, "r07": A},
                  ports=("r02",))
    _, valid = play(state, "balanced")
    assert len(set(sails(valid).values())) == 1 and set(sails(valid)) == {"n1", "n2", "n3"}
    assert set(sails(valid).values()) <= {"s01", "s02"}


def test_a_fed_foothold_gets_a_port():
    _, valid = play(foothold(points=(400, 0)))
    assert ("port", "r07") in valid.construct


def test_a_pocket_on_the_coast_is_fed_by_transport_and_warships_together():
    state = foothold(ships=FLEET)
    _, valid = play(state)
    assert sails(valid) == {"n1": "s04", "n2": "s04", "n3": "s04"}


def test_a_foothold_is_not_the_main_front():
    """Rail still runs to the front it can reach by land."""
    briefing = build_briefing(foothold(), MAP, FULL, NAVY, A, None)
    planner = scripted._Planner(briefing, scripted.STYLES["balanced"], "balanced", None)
    assert planner.overseas == [{"r07"}]
    assert planner._main_front() == "r03"
    assert [r for kind, r in planner._construction_wishes() if kind == "rail"][:3] \
        == ["r01", "r02", "r03"]


# ---------------------------------------------------------------------------
# Against enemy landings, and the fleet at home
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", STRATEGIES)
def test_enemies_landed_beside_the_capital_raise_the_garrison(strategy):
    raiders = [U("u31", B, "infantry", "r02"), U("u32", B, "tank", "r02")]
    state = world(units=[*FRONT, *INLAND, *raiders, *ENEMY], owners={"r02": B},
                  ports=("r03", "r05"), ships=[replace(ship, zone="s02") for ship in FLEET])
    _, valid = play(state, strategy)
    coming = [uid for uid, order in valid.unit_orders.items()
              if order.type == "move" and order.target == "r01"]
    assert coming and set(coming) <= {"u6", "u7", "u8"}
    assert not valid.landings
    assert valid.unit_orders.get("u1") is None         # the garrison itself holds


def test_the_capital_garrison_against_the_sea():
    units = [*FRONT, *INLAND, *ENEMY]
    calm, wary = (world(units=units, ships=ships, ports=("r03", "r05")) for ships in (
        [], [S("n7", B, "transport", "s02")]))

    def garrison(state, strategy):
        briefing = build_briefing(state, MAP, FULL, NAVY, A, None)
        return scripted._Planner(briefing, scripted.STYLES[strategy], strategy,
                                 None)._garrison_size()
    # Leaders that land keep two units there always; the turtle adds its third
    # when a transport is in reach of an open coast beside the capital.
    assert [(garrison(calm, s), garrison(wary, s)) for s in ("aggressor", "balanced", "turtle")
            ] == [(2, 2), (2, 2), (2, 3)]


def test_the_fleet_clears_its_port_zones_when_it_can_win():
    weak = [*FLEET, S("n7", B, "destroyer", "s01")]
    strong = [*FLEET, *(S(f"n{i}", B, "destroyer", "s01") for i in (7, 8, 9))]
    for strategy in ("balanced", "turtle"):
        assert sails(play(scene(FRONT + ENEMY, weak), strategy)[1]) == {"n1": "s01", "n2": "s01"}
        assert not sails(play(scene(FRONT + ENEMY, strong), strategy)[1])


def test_a_damaged_warship_goes_home():
    ships = [S("n1", A, "destroyer", "s03", strength=2)]
    assert sails(play(scene(ships=ships), "turtle")[1]) == {"n1": "s02"}


# ---------------------------------------------------------------------------
# Ships and ports
# ---------------------------------------------------------------------------

def ships_of(orders) -> dict:
    return {item["unit_type"]: item["count"] for item in orders["builds"]
            if item["unit_type"] in FULL.ships}


def test_lost_ships_are_replaced_from_what_the_units_leave():
    ships = [FLEET[0]]
    orders, _ = play(scene(FRONT + ENEMY, ships, points=(400, 0)), "turtle")
    assert ships_of(orders) == {"destroyer": 1, "transport": 1}
    orders, _ = play(scene(FRONT + ENEMY, ships, points=(30, 0)), "turtle")
    assert ships_of(orders) == {}


def test_a_ship_comes_before_units_only_for_an_army_that_can_spare_it():
    more = [U(f"u{i}", A, "infantry", "r01") for i in (13, 14, 15)]
    ships = FLEET[:2]
    big = scene((*FRONT, *INLAND, *PARTY, *more, *ENEMY), ships, points=(40, 0))
    assert "transport" in ships_of(play(big)[0])
    small = scene((*FRONT, *ENEMY), ships, points=(40, 0))
    assert ships_of(play(small)[0]) == {}


def test_a_queued_ship_takes_no_room_in_its_city():
    units = [*FRONT, *ENEMY, *(U(f"u{i}", A, "infantry", "r01") for i in (13, 14, 15))]
    state = scene(units)
    state.build_queue = [BuildItem(A, "destroyer", "r02", 1) for _ in range(3)]
    orders, _ = play(state, "turtle")
    assert any(item["region"] == "r02" and item["unit_type"] in FULL.units
               for item in orders["builds"])


def test_a_nation_without_a_port_builds_one():
    _, valid = play(scene(FRONT + ENEMY, [], ports=("r05",), points=(400, 0)), "turtle")
    assert [r for kind, r in valid.construct if kind == "port"] == ["r01"]


# ---------------------------------------------------------------------------
# Whole games
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed, a, b, fog, tech", [
    (42, "aggressor", "balanced", True, True),
    (7, "balanced", "aggressor", True, True),
    (3, "aggressor", "turtle", False, False),
])
def test_games_have_landings_and_no_rejected_orders(tmp_path, seed, a, b, fog, tech):
    game_map = generate_map(seed, 30, economy=True, geography=True, navy=True)
    settings = Settings(seed=seed, max_turns=20, fog=fog, economy=True, supply=True,
                        tech=tech, navy=True)
    specs = {nation.id: {"kind": "scripted", "strategy": s}
             for nation, s in zip(game_map.nations, (a, b))}
    events, texts = [], []
    for name in ("one", "two"):
        run_dir = create_run(tmp_path, name, game_map, load_default_catalog(), settings, specs)
        run_game(run_dir, {nid: make_leader(spec, nid, seed) for nid, spec in specs.items()})
        turns = [read_json(path) for path in sorted((tmp_path / name / "turns").glob("*.json"))]
        for turn in turns[1:]:
            assert not any(turn["record"]["rejections"].values())
            for leader in turn["record"]["leaders"].values():
                leader.pop("latency_s", None)
        events = [e["type"] for turn in turns[1:] for e in turn["record"]["events"]]
        texts.append(turns)
    assert "landing" in events
    assert texts[0] == texts[1]
