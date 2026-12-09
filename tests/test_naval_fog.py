"""Part A3 of the naval step: what a nation sees and remembers of the sea, and
recon of a sea zone (docs/contracts.md 15.7). The map is ``naval_world``'s
chain of zones: r02 (Ardenia's port) is beside s01 and s02, r05 (Valmark's)
beside s04."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from frontlines.engine.resolve import resolve_turn
from frontlines.fog import update_beliefs, visible_zones
from frontlines.leaders.base import LeaderResult
from frontlines.mapgen import generate_map
from frontlines.model import Settings
from frontlines.orders import ValidOrders, orders_schema, validate_orders
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from naval_world import A, B, CALM, FOGNAVY, FULL, MAP, SUPPLY, S, kinds, world

FOGTECH = replace(FOGNAVY, tech=True)
FOGSUPPLY = replace(SUPPLY, fog=True)


def beliefs_of(state, events=(), prev=None, settings=FOGNAVY, nation=A):
    return update_beliefs(prev, state, MAP, FULL, settings, list(events))[nation]


def entry(sid, zone, turn, kind="destroyer", strength=10.0):
    return {"id": sid, "type": kind, "zone": zone, "strength": strength, "seen_turn": turn}


# ---------------------------------------------------------------------------
# The zones in view
# ---------------------------------------------------------------------------

def test_a_nation_sees_the_zones_of_its_ships_and_beside_its_ports():
    state = world(ships=[S("n1", A, "transport", "s04"), S("n2", B, "destroyer", "s03")])
    assert visible_zones(state, MAP, A, []) == {"s01", "s02", "s04"}
    assert visible_zones(state, MAP, B, []) == {"s03", "s04"}
    assert beliefs_of(state)["visible_zones"] == ["s01", "s02", "s04"]


def test_a_coast_without_a_port_shows_no_sea():
    state = world(ports=["r05"])
    assert visible_zones(state, MAP, A, []) == set()
    # A captured port shows its zones to its new owner, and only to it.
    taken = world(ports=["r05"], owners={"r05": A})
    assert visible_zones(taken, MAP, A, []) == {"s04"}
    assert visible_zones(taken, MAP, B, []) == set()


def test_recon_of_a_zone_shows_that_zone_alone():
    state = world(ships=[S("n1", B, "destroyer", "s04"), S("n2", B, "destroyer", "s05")])
    event = {"type": "recon", "nation": A, "region": "s04", "cost": 8}
    seen = beliefs_of(state, [event])
    assert seen["visible_zones"] == ["s01", "s02", "s04"]
    assert seen["enemy_ships"] == [entry("n1", "s04", 0)]
    assert seen["recon"] == [] and seen["visible"] == beliefs_of(state)["visible"]
    # Only the nation that flew it, and only a real zone.
    assert beliefs_of(state, [event], nation=B)["visible_zones"] == ["s04", "s05"]
    assert beliefs_of(state, [{**event, "region": "s99"}])["visible_zones"] == ["s01", "s02"]
    # Recon of a region shows no zone.
    assert beliefs_of(state, [{**event, "region": "r05"}])["visible_zones"] == ["s01", "s02"]


def test_a_beaten_fleet_knows_where_it_fought():
    state = world(turn=8, ships=[S("n1", A, "destroyer", "s02", strength=2),
                                 S("n2", B, "destroyer", "s03", strength=7)])
    battle = {"type": "sea_battle", "zone": "s03", "ships": {A: ["n1"], B: ["n2"]},
              "rounds": 2, "winner": B, "losses": {}}
    prev = {A: {"enemy_ships": [entry("n2", "s05", 6)]}}
    assert beliefs_of(state, prev=prev)["enemy_ships"] == [entry("n2", "s05", 6)]
    seen = beliefs_of(state, [battle], prev)
    assert seen["visible_zones"] == ["s01", "s02", "s03"]
    assert seen["enemy_ships"] == [entry("n2", "s03", 8, strength=7.0)]
    # The winner does not see where the beaten fleet went.
    assert beliefs_of(state, [battle], nation=B)["enemy_ships"] == []


def test_the_keys_are_written_only_with_navy_in_play():
    with_navy = update_beliefs(None, world(), MAP, FULL, FOGNAVY, [])
    assert list(with_navy[A])[-2:] == ["visible_zones", "enemy_ships"]
    state = world(ports=())
    state.ships = None
    # The map has zones all the same (a --map file played with --no-navy).
    without = update_beliefs(None, state, MAP, FULL, FOGSUPPLY, [])
    assert "visible_zones" not in without[A] and "enemy_ships" not in without[A]
    assert visible_zones(state, MAP, A, ["s01"]) == set()


# ---------------------------------------------------------------------------
# Enemy ships, seen and remembered
# ---------------------------------------------------------------------------

def test_enemy_ships_in_view_are_seen_exactly_and_the_rest_not_at_all():
    state = world(turn=3, ships=[
        S("n10", B, "battleship", "s02", strength=7.5), S("n9", B, "transport", "s01"),
        S("n3", B, "destroyer", "s03"), S("n4", A, "destroyer", "s01")])
    assert beliefs_of(state)["enemy_ships"] == [
        entry("n9", "s01", 3, "transport", 6.0), entry("n10", "s02", 3, "battleship", 7.5)]


def test_sightings_are_kept_and_dropped_by_the_rules_of_units():
    prev = {A: {"enemy_ships": [
        entry("n1", "s03", 5, strength=4.0),       # out of view: kept as it was
        entry("n2", "s02", 5),                     # its zone is in view without it
        entry("n3", "s05", 5),                     # sunk this turn
        entry("n4", "s04", 1),                     # one turn too old
        entry("n5", "s04", 2),                     # just young enough
        entry("n6", "s03", 5),                     # seen again, elsewhere
    ]}}
    state = world(turn=8, ships=[S("n1", B, "destroyer", "s05"), S("n6", B, "destroyer", "s01")])
    sunk = {"type": "ship_sunk", "ship": "n3", "nation": B, "ship_type": "destroyer",
            "zone": "s05", "cause": "combat"}
    assert beliefs_of(state, [sunk], prev)["enemy_ships"] == [
        entry("n1", "s03", 5, strength=4.0), entry("n5", "s04", 2), entry("n6", "s01", 8)]


def test_unreadable_sightings_are_dropped():
    good = entry("n7", "s04", 1)
    prev = {A: {"enemy_ships": [None, 3, {}, {**good, "id": "u7"}, {**good, "id": 7},
                                {**good, "zone": None}, {**good, "seen_turn": True}, good]}}
    assert beliefs_of(world(turn=2), prev=prev)["enemy_ships"] == [good]
    for junk in (None, "x", {A: None}, {A: {"enemy_ships": "x"}}):
        assert beliefs_of(world(turn=2), prev=junk)["enemy_ships"] == []


# ---------------------------------------------------------------------------
# Recon orders
# ---------------------------------------------------------------------------

def recon(state, *targets, settings=FOGNAVY):
    return validate_orders(state, MAP, FULL, settings, A,
                           {"recon": [{"region": target} for target in targets]})


def test_a_recon_item_may_name_a_zone_at_the_usual_cost_and_limit():
    valid, rejections = recon(world(), "s04", "r05")
    assert valid.recon == ["s04"]
    assert rejections == [{"order": {"region": "r05"},
                           "reason": "at most 1 recon mission a turn; this one was not flown"}]
    poor, rejections = recon(world(points=(7, 0)), "s04")
    assert poor.recon == [] and "a recon mission costs 8, you have 7" in rejections[0]["reason"]
    assert recon(world(), "s99")[1][0]["reason"] == "s99 is not a region or a sea zone on the map"


def test_without_navy_a_zone_is_no_recon_target():
    state = world(ports=())
    state.ships = None
    valid, rejections = recon(state, "s04", settings=FOGSUPPLY)
    assert valid.recon == []
    assert rejections == [{"order": {"region": "s04"},
                           "reason": "s04 is not a region on the map"}]
    with pytest.raises(ValueError, match="recon of unknown region 's04'"):
        resolve_turn(state, MAP, CALM, FOGSUPPLY, {A: ValidOrders(recon=["s04"])})


@pytest.mark.parametrize("settings, levels", [(FOGNAVY, None), (FOGTECH, {A: {"aviation": 1}})])
def test_a_zone_mission_is_paid_and_its_event_has_no_radius(settings, levels):
    state = world(levels=levels, ships=[S("n1", B, "destroyer", "s04")])
    result = resolve_turn(state, MAP, CALM, settings, {A: ValidOrders(recon=["s04"])})
    assert kinds(result.events, "recon") == [
        {"type": "recon", "nation": A, "region": "s04", "cost": 8}]
    seen = update_beliefs(None, result.state, MAP, CALM, settings, result.events)[A]
    assert [ship["id"] for ship in seen["enemy_ships"]] == ["n1"]
    if levels:       # a region's mission still has one
        other = resolve_turn(state, MAP, CALM, settings, {A: ValidOrders(recon=["r05"])})
        assert kinds(other.events, "recon")[0]["radius"] == 2


def test_the_schema_says_recon_may_name_a_zone():
    def region(navy):
        return orders_schema(True, True, navy=navy)["properties"]["recon"]["items"][
            "properties"]["region"]["description"]
    assert "sea zone" in region(True) and "zone" not in region(False)


# ---------------------------------------------------------------------------
# A whole run
# ---------------------------------------------------------------------------

class Sailor:
    """Sends its ships round the sea, lands what it can and flies recon over
    zones. A function of the briefing alone, so a resumed run gets the same."""
    kind = "test"

    def __init__(self, step):
        self.step = step

    def take_turn(self, briefing, deadline_s):
        sit, static = briefing.situation, briefing.static
        zones = list(static["sea_zones"])
        pick = zones[(briefing.turn * self.step) % len(zones)]
        orders = {
            "fleet": [{"ship_ids": [ship["id"] for ship in sit["my_ships"]], "action": "move",
                       "target": pick if briefing.turn % 3 else sit["ports"][0]["zones"][0]
                       if sit["ports"] else pick}],
            "unit_orders": [
                {"unit_ids": port["units"][:port["places"]], "action": "land", "target": rid}
                for port in sit["ports"] for zid in port["reach"][:1]
                for rid in static["sea_zones"][zid]["coast"][:1]],
            "builds": [{"unit_type": "destroyer", "region": port["region"], "count": 1}
                       for port in sit["ports"]],
            "recon": [{"region": zones[(briefing.turn + self.step) % len(zones)]}],
        }
        return LeaderResult(orders=orders)


def test_a_naval_run_resumed_mid_game_writes_the_same_files(tmp_path):
    game_map = generate_map(5, 12, geography=True, economy=True, navy=True)
    settings = Settings(seed=5, max_turns=12, fog=True, memory=True, economy=True, supply=True,
                        tech=True, navy=True, starting_points=60, starting_manpower=200,
                        starting_oil=20, starting_steel=30)
    ids = [nation.id for nation in game_map.nations]

    def play(name, stop=None):
        run_dir = create_run(tmp_path, name, game_map, FULL, settings,
                             {nid: {"kind": "scripted"} for nid in ids})

        def interrupt(turn):
            if turn["turn"] == stop:
                raise KeyboardInterrupt

        def leaders():
            return {ids[0]: Sailor(2), ids[1]: Sailor(3)}

        if stop is not None:
            with pytest.raises(KeyboardInterrupt):
                run_game(run_dir, leaders(), on_turn=interrupt)
        run_game(run_dir, leaders())
        return [path.read_bytes() for path in sorted(run_dir.turns_path.glob("turn_*.json"))]

    whole = play("whole")
    assert play("resumed", stop=6) == whole
    turns = [json.loads(data) for data in whole]
    assert len(turns) > 8
    # The memory of ships really carried over a turn, across the stop too.
    remembered = [turn["turn"] for turn in turns for nid in ids
                  for ship in turn["beliefs"][nid]["enemy_ships"]
                  if ship["seen_turn"] < turn["turn"]]
    assert remembered and max(remembered) > 6
    assert turns[0]["beliefs"] == update_beliefs(
        None, initial_state(game_map, FULL, settings), game_map, FULL, settings, [])
