"""Scripted leaders with naval stage B (contracts 16.9), on the coast of
``naval_world``: ships they can build, ship speed, islands, blockade and
bombardment, and a stage A run playing exactly as the committed stage A
leaders played it.

The aggressor plays Ardenia unless a test says otherwise: capital r01, port r02
beside s01 and s02, front r03 (on s02) against r04 (on s03).
"""

from __future__ import annotations

import hashlib
import json

import pytest

from frontlines import mapgen
from frontlines.briefing import build_briefing
from frontlines.engine.resolve import resolve_turn
from frontlines.leaders import scripted
from frontlines.leaders.base import make_leader
from frontlines.leaders.scripted import ISLAND_UNITS, ScriptedLeader
from frontlines.model import Catalog, Settings
from frontlines.orders import validate_orders
from frontlines.runner import create_run, run_game
from naval_world import (
    A, B, COASTS, FOGNAVY, FULL, MAP, NAVY, NAVYTECH, ROWS, S, U, coast_map, kinds, world,
)
from test_naval_stage_b import stage_a_dict

STAGE_A = Catalog.from_dict(stage_a_dict())

FRONT = [U(f"u{i}", A, "infantry", "r03") for i in (3, 4, 5)]
INLAND = [U(f"u{i}", A, "infantry", "r09") for i in (6, 7, 8)]
PARTY = [U("u11", A, "infantry", "r02"), U("u12", A, "tank", "r02")]
ENEMY = [U(f"u{i}", B, "infantry", "r04") for i in (21, 22, 23)]
# Strong garrisons on the mainland beaches r05 and r07.
GUARDS = [U(f"u{30 + i}", B, "infantry", r) for i, r in enumerate(
    ("r05", "r05", "r05", "r07", "r07", "r07"))]
FLEET = [S("n1", A, "destroyer", "s02"), S("n2", A, "destroyer", "s02"),
         S("n3", A, "transport", "s02")]

# r10 an island of Valmark's on s03 (one step from the port's zone s02), r11
# one of Ardenia's on s01.
ISLES = coast_map(rows={**ROWS, "r10": (B, "plains", 3, 1, False),
                        "r11": (A, "plains", 3, 1, False)},
                  coasts={**COASTS, "s01": ["r01", "r02", "r11"], "s03": ["r04", "r10"]})


def brief(state, settings=NAVY, catalog=FULL, game_map=MAP, nation=A, seen=None):
    briefing = build_briefing(state, game_map, catalog, settings, nation, None)
    if seen is not None:
        briefing.situation["visible"] = sorted({*briefing.situation["visible"], *seen})
    return briefing


def play(state, strategy="aggressor", settings=NAVY, catalog=FULL, game_map=MAP,
         nation=A, seen=None):
    """The leader's orders, which must all be valid."""
    briefing = brief(state, settings, catalog, game_map, nation, seen)
    orders = ScriptedLeader(strategy, nation, 1).take_turn(briefing, 1.0).orders
    valid, rejections = validate_orders(state, game_map, catalog, settings, nation, orders)
    assert rejections == []
    return orders, valid


def planner(state, strategy="aggressor", settings=NAVY, catalog=FULL, game_map=MAP):
    """A planner that has made its plan."""
    p = scripted._Planner(brief(state, settings, catalog, game_map),
                          scripted.STYLES[strategy], strategy, scripted.rng_for(1, 0, "t"))
    p.plan()
    return p


def landers(valid) -> dict:
    return {uid: target for uid, (target, _, _) in valid.landings.items()}


def sails(valid) -> dict:
    return {sid: order.target for sid, order in valid.fleet.items() if order.type == "move"}


def built(orders) -> dict:
    out: dict[str, int] = {}
    for item in orders["builds"]:
        out[item["unit_type"]] = out.get(item["unit_type"], 0) + item["count"]
    return out


# ---------------------------------------------------------------------------
# Ships it can build, and their speed
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("naval", [0, 1])
def test_it_buys_a_cruiser_only_with_the_level_it_needs(naval):
    # The enemy fleet is large, so it wants warships, and it has points to spare.
    enemy = [S(f"n{20 + i}", B, "destroyer", "s05") for i in range(6)]
    state = world(units=FRONT, ships=[*FLEET, *enemy], levels={A: {"naval": naval}})
    orders, _ = play(state, settings=NAVYTECH)
    assert ("cruiser" in built(orders)) == (naval >= 1)


def test_ship_speed_comes_from_the_briefing_and_matches_its_targets():
    # r08 (on s05) is three zones from s02: in reach only with naval 2.
    units = [*FRONT, *INLAND, *PARTY, *ENEMY, *GUARDS]
    for naval in (0, 2):
        state = world(units=units, ships=FLEET, levels={A: {"naval": naval}})
        briefing = brief(state, NAVYTECH)
        (port,) = briefing.situation["ports"]
        p = planner(state, settings=NAVYTECH)
        for zone in sorted(p.zones):
            assert p._in_reach("n3", zone) == (zone in port["reach"]), (naval, zone)
        _, valid = play(state, settings=NAVYTECH)
        assert ("r08" in port["targets"]) == (naval == 2)
        assert set(landers(valid).values()) == ({"r08"} if naval == 2 else set())


# ---------------------------------------------------------------------------
# Islands
# ---------------------------------------------------------------------------

def isle_scene(units=(), owners=None, ships=tuple(FLEET)):
    return world(units=[*FRONT, *INLAND, *PARTY, *ENEMY, *GUARDS, *units], ships=ships,
                 owners=owners, game_map=ISLES)


def test_it_lands_one_unit_on_an_empty_enemy_island():
    # The infantry, not the tank: the least useful unit holds an empty island.
    orders, valid = play(isle_scene(), game_map=ISLES)
    assert landers(valid) == {"u11": "r10"}
    assert "landing 1 unit at r10" in orders["commentary"]


def test_it_lets_no_more_than_island_units_stand_on_islands():
    stuck = [U(f"u{40 + i}", A, "infantry", "r11") for i in range(ISLAND_UNITS)]
    _, valid = play(isle_scene(stuck), game_map=ISLES)
    assert not valid.landings


def test_an_own_island_is_neither_reinforced_nor_fed_by_a_transport():
    # Both islands are Ardenia's; r11 holds one unit and has no port.
    state = isle_scene([U("u40", A, "infantry", "r11")], owners={"r10": A})
    _, valid = play(state, game_map=ISLES)
    assert not valid.landings
    p = planner(state, game_map=ISLES)
    assert p.feeding == {} and p.hungry == []


@pytest.mark.parametrize("stuck", [0, ISLAND_UNITS])
def test_it_takes_back_its_own_island_under_fog(stuck):
    # r11 is Ardenia's island, taken by Valmark, and the only enemy coast in
    # reach (Ardenia holds r04, r05, r07 and r10). Under fog the island is out
    # of sight: the leader scouts it, then lands one unit, even with
    # ISLAND_UNITS of its units already on r10.
    owners = {"r11": B, "r10": A, "r04": A, "r05": A, "r07": A}
    on_r10 = [U(f"u{40 + i}", A, "infantry", "r10") for i in range(stuck)]
    state = world(units=[*FRONT, *INLAND, *PARTY, *on_r10, U("u21", B, "infantry", "r08")],
                  ships=FLEET, owners=owners, game_map=ISLES)
    orders, valid = play(state, settings=FOGNAVY, game_map=ISLES)
    assert [item["region"] for item in orders["recon"]] == ["r11"] and not valid.landings
    _, valid = play(state, settings=FOGNAVY, game_map=ISLES, seen=["r11"])
    assert set(landers(valid).values()) == {"r11"} and len(valid.landings) == 1


def test_a_port_is_never_planned_on_an_island():
    # Ardenia has no port: the new one goes on the mainland, though the
    # islands are farther from the enemy.
    state = world(units=[*FRONT, *INLAND], ships=FLEET, ports=("r05",), game_map=ISLES,
                  owners={"r10": A})
    orders, _ = play(state, game_map=ISLES)
    ports = [item["region"] for item in orders["construct"] if item["building"] == "port"]
    assert len(ports) == 1 and ports[0] not in ISLES.islands()


# ---------------------------------------------------------------------------
# Blockade
# ---------------------------------------------------------------------------

def test_a_spare_warship_blockades_an_enemy_port():
    # A small army plans no landing; Valmark's port r05 has one zone, s04.
    state = world(units=FRONT, ships=FLEET)
    orders, valid = play(state)
    assert list(sails(valid).values()).count("s04") == 1
    assert "blockading r05" in orders["commentary"]


@pytest.mark.parametrize("strategy,catalog", [("turtle", FULL), ("aggressor", STAGE_A)])
def test_no_blockade_by_the_turtle_or_without_port_income(strategy, catalog):
    _, valid = play(world(units=FRONT, ships=FLEET), strategy, catalog=catalog)
    assert "s04" not in sails(valid).values()


@pytest.mark.parametrize("catalog,breaks", [(FULL, True), (STAGE_A, False)])
def test_it_fights_to_lift_a_blockade_of_its_port(catalog, breaks):
    # Valmark holds both zones of r02: s01 with two destroyers, s02 with one
    # and a damaged one. Odds of 1.4 at s02: enough to lift a blockade (1.2),
    # not for an ordinary fight (1.5).
    ships = [S("n1", A, "destroyer", "s03"), S("n2", A, "destroyer", "s03"),
             S("n7", B, "destroyer", "s02"), S("n8", B, "destroyer", "s02", strength=7),
             S("n9", B, "destroyer", "s01"), S("n10", B, "destroyer", "s01")]
    state = world(units=FRONT, ships=ships)
    if catalog is FULL:
        assert brief(state).situation["ports"][0]["blockaded"]
    _, valid = play(state, catalog=catalog)
    assert (sails(valid) == {"n1": "s02", "n2": "s02"}) == breaks


# ---------------------------------------------------------------------------
# Bombardment
# ---------------------------------------------------------------------------

def test_odds_count_bombardment():
    p = planner(world(units=[*FRONT, *ENEMY], ships=FLEET))
    attackers = [p.units[uid] for uid in ("u3", "u4", "u5")]
    assert p._odds(attackers, "r04", bombard=6.0) > p._odds(attackers, "r04")
    assert p._odds(attackers, "r04", bombard=0.0) == p._odds(attackers, "r04")


def test_a_battleship_goes_beside_the_assault_and_bombards_it():
    state = world(units=[*FRONT, U("u21", B, "infantry", "r04")],
                  ships=[*FLEET, S("n5", A, "battleship", "s02")])
    orders, valid = play(state)
    assert valid.unit_orders["u3"].target == "r04" and sails(valid)["n5"] == "s03"
    assert "ships to bombard r04" in orders["commentary"]
    battle = next(e for e in kinds(resolve_turn(state, MAP, FULL, NAVY, {A: valid}).events,
                                   "battle") if e["region"] == "r04")
    assert battle["bombard"] == {A: ["n5"]}


def test_a_battleship_with_no_battle_guards_the_most_threatened_coast():
    # r03 cannot attack r04's strong force; the battleship leaves the fleet
    # at s01 for s02, beside r03.
    strong = [U(f"u{21 + i}", B, kind, "r04")
              for i, kind in enumerate(("tank", "tank", "infantry"))]
    ships = [S("n1", A, "destroyer", "s01"), S("n2", A, "destroyer", "s01"),
             S("n3", A, "transport", "s01"), S("n5", A, "battleship", "s01")]
    _, valid = play(world(units=[U("u3", A, "infantry", "r03"), *strong], ships=ships))
    assert sails(valid).get("n5") == "s02"


@pytest.mark.parametrize("army,catalog,buys", [
    (12, FULL, True), (11, FULL, False), (12, STAGE_A, False)])
def test_a_battleship_is_bought_by_a_big_enough_army(army, catalog, buys):
    units = [U(f"u{3 + i}", A, "infantry", ("r03", "r09", "r02")[i % 3]) for i in range(army - 1)]
    orders, _ = play(world(units=[*units, U("u21", B, "infantry", "r04")], ships=FLEET),
                     catalog=catalog)
    assert ("battleship" in built(orders)) == buys


# ---------------------------------------------------------------------------
# A stage A run plays as the stage A leaders played it
# ---------------------------------------------------------------------------

# For each game: sha256 of the comma-joined per-turn hashes (sha256 of the
# sorted turn file JSON, latency left out, first 16 hex digits), first 16 hex
# digits. Recorded with the committed stage A leaders (b1e8161), on a stage A
# catalog and a map without islands, 60 turns, fog, memory, economy, supply,
# tech and navy on.
STAGE_A_GAMES = {
    (101, "aggressor", "balanced"): "755f450316f4a7d1",
    (102, "balanced", "aggressor"): "a31aa34dc46aed62",
}


@pytest.mark.parametrize("game", sorted(STAGE_A_GAMES))
def test_a_stage_a_game_is_played_as_before(game, tmp_path, monkeypatch):
    seed, a, b = game
    monkeypatch.setattr(mapgen, "island_count", lambda regions: 0)
    game_map = mapgen.generate_map(seed, 30, geography=True, economy=True, navy=True)
    settings = Settings(seed=seed, max_turns=60, fog=True, memory=True, economy=True,
                        supply=True, tech=True, navy=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": a},
             second: {"kind": "scripted", "strategy": b}}
    run_dir = create_run(tmp_path, "g", game_map, STAGE_A, settings, specs)
    run_game(run_dir, {nation_id: make_leader(specs[nation_id], nation_id, seed)
                       for nation_id in sorted(specs)})
    hashes = []
    turn = 0
    while run_dir.turn_path(turn).exists():
        data = json.loads(run_dir.turn_path(turn).read_text(encoding="utf-8"))
        for leader in ((data.get("record") or {}).get("leaders") or {}).values():
            leader.pop("latency_s", None)
        hashes.append(hashlib.sha256(json.dumps(data, sort_keys=True).encode())
                      .hexdigest()[:16])
        turn += 1
    assert len(hashes) == 61
    assert hashlib.sha256(",".join(hashes).encode()).hexdigest()[:16] == STAGE_A_GAMES[game]
