"""The naval phase, landings, ship recovery and production, and bombing with
navy in play (docs/contracts.md 15.6). Supply by sea is in
``test_naval_supply.py``; the coast is in ``naval_world.py``.

With ``CALM`` there is no luck in battle (``random_spread`` 0): a side deals
``power * 0.35``, rounded to tenths, in each of at most 4 rounds, and breaks
at half its starting strength.
"""

from __future__ import annotations

import json
import random

import pytest

from frontlines.engine.combat import _power, resolve_battle
from frontlines.engine.movement import run_movement_phase
from frontlines.engine.naval_phase import run_naval_phase
from frontlines.engine.resolve import resolve_turn
from frontlines.model import BuildItem, River, UnitOrder, rng_for
from frontlines.orders import ValidOrders, validate_orders

from naval_world import (
    A, B, CALM, FULL, MAP, NAVY, NAVYTECH, S, U, calm_catalog, coast_map, kinds, world,
)

NAVAL_EVENTS = ("fleet_order_set", "ship_move", "sea_battle", "ship_sunk", "ship_retreat",
                "landing", "landing_cancelled", "ship_built")


def land(units, target) -> dict:
    return {"unit_ids": list(units), "action": "land", "target": target}


def move(units, target) -> dict:
    return {"unit_ids": list(units), "action": "move", "target": target}


def sail(ships, target) -> dict:
    return {"ship_ids": list(ships), "action": "move", "target": target}


def play(state, a=None, b=None, catalog=CALM, settings=NAVY, game_map=MAP):
    """Validate both nations' raw orders (None: missed the deadline) on
    ``state``, with no rejections allowed, and resolve the turn."""
    orders = {}
    for nation_id, raw in ((A, a), (B, b)):
        if raw is None:
            orders[nation_id] = None
            continue
        orders[nation_id], rejected = validate_orders(
            state, game_map, catalog, settings, nation_id, raw)
        assert rejected == []
    before = state.to_dict()
    result = resolve_turn(state, game_map, catalog, settings, orders)
    assert state.to_dict() == before
    return result


def where(state) -> dict:
    return {sid: ship.zone for sid, ship in state.ships.items()}


# ---------------------------------------------------------------------------
# Ships move
# ---------------------------------------------------------------------------

def test_ships_go_up_to_their_speed_and_hold_on_arrival():
    state = world(ships=[S("n1", A, "destroyer", "s01"), S("n2", A, "transport", "s01"),
                         S("n3", A, "destroyer", "s02")])
    first = play(state, {"fleet": [sail(["n1", "n2"], "s04"), sail(["n3"], "s03")]})
    assert where(first.state) == {"n1": "s03", "n2": "s03", "n3": "s03"}
    assert first.state.ships["n1"].order == UnitOrder("move", "s04")       # still on its way
    assert first.state.ships["n3"].order == UnitOrder("hold")
    assert kinds(first.events, *NAVAL_EVENTS) == [
        {"type": "fleet_order_set", "nation": A, "ships": ["n1", "n2"],
         "order": {"type": "move", "target": "s04"}},
        {"type": "fleet_order_set", "nation": A, "ships": ["n3"],
         "order": {"type": "move", "target": "s03"}},
        {"type": "ship_move", "nation": A, "ships": ["n1", "n2"], "from": "s01", "to": "s03"},
        {"type": "ship_move", "nation": A, "ships": ["n3"], "from": "s02", "to": "s03"}]
    # Standing orders go on through a missed deadline.
    second = play(first.state)
    assert where(second.state) == {"n1": "s04", "n2": "s04", "n3": "s03"}
    assert {ship.order.type for ship in second.state.ships.values()} == {"hold"}
    assert kinds(play(second.state).events, *NAVAL_EVENTS) == []


def test_move_events_are_grouped_by_first_ship_and_by_nation():
    state = world(ships=[S("n1", B, "destroyer", "s05"), S("n2", A, "transport", "s01"),
                         S("n9", A, "transport", "s02"), S("n10", A, "transport", "s01")])
    result = play(state, {"fleet": [sail(["n2", "n10"], "s02"), sail(["n9"], "s01")]},
                  {"fleet": [sail(["n1"], "s04")]})
    assert [(e["nation"], e["ships"]) for e in kinds(result.events, "ship_move")] == [
        (A, ["n2", "n10"]), (A, ["n9"]), (B, ["n1"])]


def test_fleets_that_pass_each_other_do_not_fight():
    state = world(ships=[S("n1", A, "destroyer", "s02"), S("n2", B, "destroyer", "s03")])
    result = play(state, {"fleet": [sail(["n1"], "s03")]}, {"fleet": [sail(["n2"], "s02")]})
    assert where(result.state) == {"n1": "s03", "n2": "s02"}
    assert kinds(result.events, "sea_battle") == []


# ---------------------------------------------------------------------------
# Battles
# ---------------------------------------------------------------------------

def test_two_destroyers_beat_one():
    state = world(ships=[S("n1", A, "destroyer", "s03"), S("n2", A, "destroyer", "s03"),
                         S("n3", B, "destroyer", "s04", move="s03")])
    result = play(state)
    # Round 1: 10 * 0.35 = 3.5 on n3 (6.5); 5 * 0.35 = 1.75, so 1.8, 0.9 each (9.1).
    # Round 2: 9.1 * 0.35 = 3.185, so 3.2 (3.3, under half: broken);
    #          3.25 * 0.35 = 1.1375, so 1.1: 0.6 on n1, 0.5 on n2.
    assert {s.id: s.strength for s in result.state.ships.values()} == {
        "n1": 8.5, "n2": 8.6, "n3": 3.3}
    assert kinds(result.events, *NAVAL_EVENTS) == [
        {"type": "ship_move", "nation": B, "ships": ["n3"], "from": "s04", "to": "s03"},
        {"type": "sea_battle", "zone": "s03", "ships": {A: ["n1", "n2"], B: ["n3"]},
         "rounds": 2, "winner": A,
         "losses": {A: {"strength_lost": 2.9, "destroyed": []},
                    B: {"strength_lost": 6.7, "destroyed": []}}},
        {"type": "ship_retreat", "nation": B, "ships": ["n3"], "from": "s03", "to": "s04"}]
    assert result.state.ships["n3"].order == UnitOrder("hold")
    assert result.state.sea_control == {"s03": A, "s04": B}


def test_equal_fleets_both_break_and_both_stay():
    # 10 -> 8.2 -> 6.8 -> 5.6 -> 4.6 on both sides.
    state = world(ships=[S("n1", A, "destroyer", "s03"), S("n2", B, "destroyer", "s03")])
    result = play(state)
    battle, = kinds(result.events, "sea_battle")
    assert battle["winner"] is None and battle["rounds"] == 4
    assert [s.strength for s in result.state.ships.values()] == [4.6, 4.6]
    assert where(result.state) == {"n1": "s03", "n2": "s03"}
    assert kinds(result.events, "ship_retreat") == [] and result.state.sea_control == {}
    # They meet again next turn, though nobody ordered anything.
    assert len(kinds(play(result.state).events, "sea_battle")) == 1


def test_neither_broken_is_a_draw_too():
    catalog = calm_catalog(battle_rounds=1)
    state = world(ships=[S("n1", A, "battleship", "s03"), S("n2", B, "battleship", "s03")])
    result = play(state, catalog=catalog)
    assert kinds(result.events, "sea_battle")[0]["winner"] is None
    assert [s.strength for s in result.state.ships.values()] == [20.1, 20.1]       # 4.9 each


def test_transports_behind_warships_are_not_hit_but_retreat_with_them():
    state = world(ships=[S("n1", A, "battleship", "s04"), S("n2", A, "transport", "s04"),
                         S("n3", B, "transport", "s04"), S("n4", B, "destroyer", "s04"),
                         S("n5", B, "transport", "s04", move="s03")], ports=("r02", "r06"))
    state.ships["n5"].order = UnitOrder("hold")
    result = play(state)
    battle, = kinds(result.events, "sea_battle")
    assert battle["ships"] == {A: ["n1", "n2"], B: ["n3", "n4", "n5"]}     # all who were there
    assert battle["winner"] == A
    # Round 1: 14 * 0.35 = 4.9 on n4 (5.1). Round 2: 23.2/25 of it, 4.5 (0.6).
    assert battle["losses"][B] == {"strength_lost": 9.4, "destroyed": []}
    assert result.state.ships["n2"].strength == result.state.ships["n3"].strength == 6.0
    assert kinds(result.events, "ship_retreat") == [
        {"type": "ship_retreat", "nation": B, "ships": ["n3", "n4", "n5"],
         "from": "s04", "to": "s05"}]


def test_transports_alone_are_the_line():
    # 5 * 0.35 = 1.75 a round against two transports (12, broken at 6). The
    # destroyer takes nothing, so every round is 1.8: 10.2, 8.4, 6.6, 4.8.
    state = world(ships=[S("n1", A, "transport", "s03"), S("n2", A, "transport", "s03"),
                         S("n3", B, "destroyer", "s03")])
    result = play(state)
    battle, = kinds(result.events, "sea_battle")
    assert battle["rounds"] == 4 and battle["winner"] == B
    assert battle["losses"] == {A: {"strength_lost": 7.2, "destroyed": []},
                                B: {"strength_lost": 0.0, "destroyed": []}}
    assert where(result.state)["n1"] == where(result.state)["n2"] == "s02"


def test_transports_of_both_sides_ignore_each_other():
    state = world(ships=[S("n1", A, "transport", "s03"), S("n2", B, "transport", "s03")])
    result = play(state)
    assert kinds(result.events, *NAVAL_EVENTS) == [] and len(result.state.ships) == 2


def test_sunk_ships_leave_the_game_and_come_right_after_their_battle():
    state = world(ships=[S("n1", A, "battleship", "s03"), S("n10", B, "destroyer", "s03", strength=3),
                         S("n9", B, "destroyer", "s03", strength=1), S("n4", B, "transport", "s03")])
    result = play(state)
    # 4.9 on a line of 4: both are gone in round 1, and the transport flees.
    assert [e["type"] for e in kinds(result.events, *NAVAL_EVENTS)] == [
        "sea_battle", "ship_sunk", "ship_sunk", "ship_retreat"]
    assert kinds(result.events, "ship_sunk")[0] == {
        "type": "ship_sunk", "ship": "n9", "nation": B, "ship_type": "destroyer",
        "zone": "s03", "cause": "combat"}
    assert kinds(result.events, "sea_battle")[0]["losses"][B] == {
        "strength_lost": 4.0, "destroyed": ["n9", "n10"]}
    assert sorted(result.state.ships) == ["n1", "n4"]


def test_the_naval_stream_draws_for_the_first_nation_first():
    state = world(ships=[S("n1", B, "destroyer", "s03"), S("n2", A, "battleship", "s03")],
                  turn=5)
    result = play(state, catalog=FULL)
    rng = rng_for(NAVY.seed, 6, "naval")
    mine, theirs = rng.uniform(0.85, 1.15), rng.uniform(0.85, 1.15)
    assert abs(mine - theirs) > 0.1          # else swapped draws would round alike
    hit = [round(14 * 0.35 * mine, 1), round(5 * 0.35 * theirs, 1)]
    n1, n2 = 10.0 - hit[0], 25.0 - hit[1]
    assert n1 > 0 and n1 != 5.1
    if n1 > 5:                                                    # a second round
        mine, theirs = rng.uniform(0.85, 1.15), rng.uniform(0.85, 1.15)
        n1, n2 = (n1 - round(14 * n2 / 25 * 0.35 * mine, 1),
                  n2 - round(5 * n1 / 10 * 0.35 * theirs, 1))
    assert result.state.ships["n1"].strength == pytest.approx(max(n1, 0))
    assert result.state.ships["n2"].strength == pytest.approx(n2)


def test_battles_at_sea_do_not_move_the_land_stream():
    units = [U("u3", A, "infantry", "r03", move="r04"), U("u4", B, "infantry", "r04")]
    quiet = play(world(units=units), catalog=FULL)
    stormy = play(world(units=units, ships=[S("n1", A, "destroyer", "s05"),
                                            S("n2", B, "destroyer", "s05")]), catalog=FULL)
    assert kinds(stormy.events, "sea_battle")
    assert kinds(quiet.events, "battle") == kinds(stormy.events, "battle") != []


def test_a_turn_without_a_sea_battle_draws_nothing():
    class NoDice(random.Random):
        def uniform(self, a, b):
            raise AssertionError("no battle, no draw")
    state = world(units=[U("u3", A, "infantry", "r02")],
                  ships=[S("n1", A, "transport", "s02", move="s05"), S("n2", B, "transport", "s04")])
    events, going, fought = run_naval_phase(state, MAP, CALM, NoDice(1),
                                            {"u3": ("r07", "n1", "s04")})
    assert going == {"u3": "r07"} and fought == set()
    assert [e["type"] for e in events] == ["ship_move", "landing"]


# ---------------------------------------------------------------------------
# Retreats
# ---------------------------------------------------------------------------

def beaten(ports=("r02", "r05"), extra=(), zone="s03"):
    """Ardenia's damaged destroyer n1 loses in ``zone`` to a battleship."""
    state = world(ports=ports, ships=[S("n1", A, "destroyer", zone, strength=6, move="s05"),
                                      S("n2", B, "battleship", zone), *extra])
    state.ships["n1"].order = UnitOrder("hold")
    return play(state)


def test_a_retreat_goes_towards_the_nearest_port():
    assert where(beaten().state)["n1"] == "s02"
    assert where(beaten(ports=("r08",)).state)["n1"] == "s02"          # not its own port
    state = beaten(ports=())
    assert where(state.state)["n1"] == "s02"                           # no port: the first id


def test_a_beaten_fleet_holds_instead_of_sailing_on():
    state = world(ships=[S("n1", A, "destroyer", "s01", move="s05"), S("n2", B, "battleship", "s03")])
    result = play(state)
    assert kinds(result.events, "ship_retreat")[0]["ships"] == ["n1"]
    assert result.state.ships["n1"].order == UnitOrder("hold")


def test_a_retreat_can_go_away_from_the_first_id():
    coasts = {"s01": ["r01"], "s02": ["r04"], "s03": ["r05"], "s04": ["r02"], "s05": ["r06"]}
    state = world(ships=[S("n1", A, "destroyer", "s03", strength=6), S("n2", B, "battleship", "s03")])
    assert where(play(state, game_map=coast_map(coasts=coasts)).state)["n1"] == "s04"


def test_a_retreat_avoids_every_enemy_ship_even_a_transport():
    assert where(beaten(extra=[S("n3", B, "transport", "s02")]).state)["n1"] == "s04"


def test_with_no_way_out_the_fleet_is_sunk():
    result = beaten(extra=[S("n3", A, "transport", "s03"), S("n4", B, "transport", "s02"),
                           S("n5", B, "transport", "s04")])
    assert kinds(result.events, "sea_battle")[0]["losses"][A]["destroyed"] == []
    assert kinds(result.events, "ship_sunk") == [
        {"type": "ship_sunk", "ship": ship, "nation": A, "ship_type": kind,
         "zone": "s03", "cause": "no_retreat"}
        for ship, kind in (("n1", "destroyer"), ("n3", "transport"))]
    assert sorted(result.state.ships) == ["n2", "n4", "n5"]
    assert kinds(result.events, "ship_retreat") == []


def test_battles_go_by_zone_and_a_beaten_fleet_can_open_the_way():
    # In s02 Valmark loses and goes to s01 (s03 has enemies). Then in s03
    # Ardenia loses; s02 holds its own winners, s04 is empty but farther.
    state = world(ships=[S("n1", A, "battleship", "s02"), S("n2", B, "destroyer", "s02"),
                         S("n3", A, "destroyer", "s03"), S("n4", B, "battleship", "s03")])
    result = play(state)
    assert [e.get("zone") for e in kinds(result.events, "sea_battle")] == ["s02", "s03"]
    assert where(result.state) == {"n1": "s02", "n2": "s01", "n3": "s02", "n4": "s03"}


# ---------------------------------------------------------------------------
# Landings
# ---------------------------------------------------------------------------

def port_state(*ships, units=("infantry",), extra=(), **kwargs):
    """Ardenian units u3, u4, ... in the port of r02, transport n1 in s02."""
    return world(units=[U(f"u{3 + i}", A, kind, "r02") for i, kind in enumerate(units)]
                 + list(extra), ships=ships or (S("n1", A, "transport", "s02"),), **kwargs)


def test_an_undefended_landing_takes_the_region():
    state = port_state(units=("infantry", "cavalry"))
    state.units["u3"].order = UnitOrder("move", "r03")            # an old standing order
    result = play(state, {"unit_orders": [land(["u3", "u4"], "r07")]})
    new = result.state
    assert new.owners["r07"] == A
    assert {new.units[uid].region for uid in ("u3", "u4")} == {"r07"}
    assert {new.units[uid].order.type for uid in ("u3", "u4")} == {"hold"}
    assert where(new) == {"n1": "s04"} and new.ships["n1"].order == UnitOrder("hold")
    naval = kinds(result.events, *NAVAL_EVENTS)
    assert naval == [
        {"type": "ship_move", "nation": A, "ships": ["n1"], "from": "s02", "to": "s04"},
        {"type": "landing", "nation": A, "units": ["u3", "u4"], "from": "r02", "to": "r07",
         "zone": "s04", "ship": "n1"}]
    assert kinds(result.events, "order_set") == []
    after = result.events[result.events.index(naval[-1]) + 1:]
    assert after[:3] == [
        {"type": "move", "unit": "u3", "nation": A, "from": "r02", "to": "r07", "tick": 1},
        {"type": "move", "unit": "u4", "nation": A, "from": "r02", "to": "r07", "tick": 1},
        {"type": "capture", "region": "r07", "from_owner": B, "to_owner": A, "tick": 1}]


def test_a_loaded_transport_in_its_landing_zone_drops_its_old_order():
    state = port_state()
    state.ships["n1"].zone = "s02"
    state.ships["n1"].order = UnitOrder("move", "s05")
    events, going, _ = run_naval_phase(state, MAP, CALM, random.Random(1),
                                       {"u3": ("r03", "n1", "s02")})
    assert going == {"u3": "r03"} and where(state) == {"n1": "s02"}
    assert state.ships["n1"].order == UnitOrder("hold")


def test_a_landing_is_one_shot():
    # The cavalry gives the turn a second tick, in which a lander must not try again.
    result = play(port_state(extra=[U("u9", B, "infantry", "r07"), U("u10", B, "infantry", "r07"),
                                    U("u11", A, "cavalry", "r01")]),
                  {"unit_orders": [land(["u3"], "r07")]})
    assert len(kinds(result.events, "battle")) == 1
    assert result.state.units["u3"].region == "r02"               # beaten off: back in port
    assert result.state.units["u3"].order == UnitOrder("hold")
    again = play(result.state, {})
    assert kinds(again.events, "landing", "battle") == []
    assert where(again.state) == {"n1": "s04"}                    # the ship stays


def test_the_landing_factor_in_the_battle():
    state = port_state(units=("infantry", "infantry"), extra=[U("u9", B, "cavalry", "r07")])
    result = play(state, {"unit_orders": [land(["u3", "u4"], "r07")]})
    battle, = kinds(result.events, "battle")
    assert battle["landing_units"] == ["u3", "u4"] and battle["origins"] == ["r02"]
    assert "river" not in battle
    # Attack 2 * 3 * 0.5 = 3 against defense 2 * strength / 8 on plains:
    # the cavalry loses 1.0 in each of 4 rounds, down to exactly half, and
    # breaks; the landing force loses 0.7, 0.6, 0.5 and 0.4.
    attack = _power([state.units["u3"], state.units["u4"]], CALM, MAP.regions["r07"],
                    "assault", True, 1, landing=frozenset(["u3", "u4"]))
    assert attack == 3.0
    assert battle["rounds"] == 4 and battle["result"] == "attacker_won"
    assert battle["losses"][B]["strength_lost"] == 4.0
    assert battle["losses"][A]["strength_lost"] == 2.2
    strong = port_state(units=("infantry", "infantry"), extra=[U("u9", B, "cavalry", "r07")])
    by_land = play(strong, {"unit_orders": [land(["u3", "u4"], "r07")]},
                   catalog=calm_catalog(landing_attack_mult=1.0))
    # Without the factor: 6 * 0.35 = 2.1, then 2.0, and it is over in 2 rounds.
    battle, = kinds(by_land.events, "battle")
    assert battle["rounds"] == 2 and battle["losses"][B]["strength_lost"] == 4.1


def test_the_landing_factor_is_the_units_own_and_only_in_an_assault():
    sea, shore = U("u3", A, "infantry", "r02"), U("u4", A, "infantry", "r04")
    landing = frozenset(["u3"])
    region = MAP.regions["r07"]
    assert _power([sea, shore], CALM, region, "assault", True, 2, landing=landing) == (
        pytest.approx((1.5 + 3) * 1.15))
    # With the other factors: tech 1.1, out of supply 0.7, all on u3 alone.
    assert _power([sea], CALM, region, "assault", True, 1, out_of_supply=landing,
                  tech_mult={"u3": 1.1}, landing=landing) == pytest.approx(3 * 0.5 * 1.1 * 0.7)
    for kind in ("assault", "clash"):
        plain, other = ([U("u3", A, "infantry", "r02")], [U("u5", B, "infantry", "r07")]), \
            ([U("u3", A, "infantry", "r02")], [U("u5", B, "infantry", "r07")])
        a = resolve_battle(*plain, region, FULL, random.Random(3), kind, 1)
        b = resolve_battle(*other, region, FULL, random.Random(3), kind, 1,
                           landing=frozenset(["u5"]) if kind == "assault" else landing)
        assert a == b                     # no defender and no clash has the factor


def test_a_landing_joins_an_attack_by_land():
    # r04 is attacked from r03 by land and from the port of r02 by sea.
    state = port_state(extra=[U("u8", A, "infantry", "r03"), U("u9", B, "cavalry", "r04")])
    result = play(state, {"unit_orders": [land(["u3"], "r04"), move(["u8"], "r04")]})
    battle, = kinds(result.events, "battle")
    assert battle["attacker_units"] == ["u3", "u8"] and battle["landing_units"] == ["u3"]
    assert battle["origins"] == ["r02", "r03"]
    # (3 * 0.5 + 3) * 1.15 = 5.175; * 0.35 = 1.81, so 1.8 in round 1; the
    # cavalry breaks at 4.0.
    assert battle["result"] == "attacker_won"
    assert result.state.owners["r04"] == A
    assert {result.state.units[uid].region for uid in ("u3", "u8")} == {"r04"}


def test_the_port_is_one_origin_however_the_units_leave_it():
    # r03, with a port, is next to r04: one unit walks and one lands.
    state = world(units=[U("u3", A, "infantry", "r03"), U("u4", A, "infantry", "r03"),
                         U("u9", B, "infantry", "r04")],
                  ships=[S("n1", A, "transport", "s02")], ports=("r03",))
    river = River("Orn", [("r03", "r04")])
    result = play(state, {"unit_orders": [land(["u3"], "r04"), move(["u4"], "r04")]},
                  game_map=coast_map(rivers=[river]))
    battle, = kinds(result.events, "battle")
    assert battle["origins"] == ["r03"] and battle["river"] is True       # u4 crosses it
    alone = play(state, {"unit_orders": [land(["u3"], "r04")]}, game_map=coast_map(rivers=[river]))
    battle, = kinds(alone.events, "battle")
    assert "river" not in battle and battle["landing_units"] == ["u3"]
    # 3 * 0.5 = 1.5: 0.5, 0.4 and 0.3, then u3 (10 - 1.8 - 1.7 - 1.6) breaks.
    # With the river factor as well it would be 0.4, 0.3 and 0.2.
    assert battle["rounds"] == 3 and battle["losses"] == {
        A: {"strength_lost": 5.1, "destroyed": []}, B: {"strength_lost": 1.2, "destroyed": []}}


def test_landing_units_take_no_part_in_clashes():
    # u3 lands on r04 while u9 walks from r04 into r03: no clash. Each side
    # finds the other's region empty and takes it.
    state = world(units=[U("u3", A, "infantry", "r03"), U("u9", B, "infantry", "r04", move="r03")],
                  ships=[S("n1", A, "transport", "s02")], ports=("r03",))
    result = play(state, {"unit_orders": [land(["u3"], "r04")]}, {})
    assert kinds(result.events, "battle") == []
    assert result.state.owners["r03"] == B and result.state.owners["r04"] == A
    assert result.state.units["u3"].region == "r04" and result.state.units["u9"].region == "r03"


def test_both_nations_can_land_on_each_other():
    state = world(units=[U("u3", A, "infantry", "r02"), U("u9", B, "infantry", "r05")],
                  ships=[S("n1", A, "transport", "s02"), S("n2", B, "transport", "s04")])
    result = play(state, {"unit_orders": [land(["u3"], "r05")]},
                  {"unit_orders": [land(["u9"], "r02")]})
    assert result.state.owners["r05"] == A and result.state.owners["r02"] == B
    assert where(result.state) == {"n1": "s04", "n2": "s02"}
    assert [e["nation"] for e in kinds(result.events, "landing")] == [A, B]


def test_a_beaten_landing_whose_port_fell_retreats():
    state = port_state(extra=[U("u9", B, "infantry", "r07"), U("u10", B, "infantry", "r07"),
                              U("u11", B, "infantry", "r03", move="r02")], owners={"r03": B})
    result = play(state, {"unit_orders": [land(["u3"], "r07")]}, {})
    assert result.state.owners["r02"] == B                        # nobody was left to hold it
    assert kinds(result.events, "retreat") == [
        {"type": "retreat", "unit": "u3", "nation": A, "from": "r02", "to": "r01", "tick": 1}]


def test_a_landed_unit_moves_no_further():
    state = port_state(units=("cavalry",))
    landings = {"u3": "r07"}
    state.units["u3"].order = UnitOrder("move", "r08")            # even with a move order
    run_movement_phase(state, MAP, CALM, random.Random(1), landings=landings)
    assert state.units["u3"].region == "r07" and state.owners["r08"] == B


def test_no_landings_change_nothing_in_the_movement_phase():
    def phase(**kwargs):
        state = world(units=[U("u3", A, "cavalry", "r03", move="r05"), U("u4", B, "infantry", "r04"),
                             U("u5", B, "infantry", "r05", move="r03")])
        return run_movement_phase(state, MAP, FULL, random.Random(5), **kwargs), state
    assert phase() == phase(landings=None) == phase(landings={})


def test_capacity_cuts_the_force_by_unit_id():
    # r04 holds 3: u3 and u4 land, u8 walks in, u9 is too many.
    state = port_state(units=("infantry", "infantry"),
                       extra=[U("u8", A, "infantry", "r03"), U("u9", A, "infantry", "r03")])
    result = play(state, {"unit_orders": [land(["u3", "u4"], "r04"), move(["u8", "u9"], "r04")]})
    assert [u.id for u in result.state.units_in("r04")] == ["u3", "u4", "u8"]
    # The other way round a lander is cut, and stays in its port.
    state = world(units=[U("u3", A, "infantry", "r03"), U("u4", A, "infantry", "r03"),
                         U("u8", A, "infantry", "r02"), U("u9", A, "infantry", "r02")],
                  ships=[S("n1", A, "transport", "s02")])
    result = play(state, {"unit_orders": [move(["u3", "u4"], "r04"), land(["u8", "u9"], "r04")]})
    assert [u.id for u in result.state.units_in("r04")] == ["u3", "u4", "u8"]
    assert {"type": "move_blocked", "unit": "u9", "nation": A, "from": "r02", "to": "r04",
            "tick": 1, "reason": "capacity"} in result.events
    assert kinds(result.events, "landing")[0]["units"] == ["u8", "u9"]


def test_a_transport_ferries_units_to_an_own_region_with_room():
    state = port_state(units=("infantry", "infantry"),
                       extra=[U(f"u{n}", A, "infantry", "r03") for n in (7, 8)])
    result = play(state, {"unit_orders": [land(["u3", "u4"], "r03")]})
    assert [u.id for u in result.state.units_in("r03")] == ["u3", "u7", "u8"]
    assert kinds(result.events, "ship_move") == []                 # no step: it was there
    assert kinds(result.events, "landing")[0]["zone"] == "s02"
    assert [e["unit"] for e in kinds(result.events, "move_blocked")] == ["u4"]
    assert kinds(result.events, "capture", "battle") == []


def test_one_ship_two_targets_gives_two_events_and_passengers_outrank_orders():
    state = port_state(S("n1", A, "transport", "s02", move="s01"), S("n2", A, "transport", "s01"),
                       units=("infantry", "infantry", "infantry"))
    result = play(state, {
        "unit_orders": [land(["u4"], "r05"), land(["u3"], "r07"), land(["u5"], "r01")],
        "fleet": [sail(["n1"], "s01")]})
    assert where(result.state) == {"n1": "s04", "n2": "s01"}
    assert result.state.ships["n1"].order == UnitOrder("hold")
    assert [(e["units"], e["to"], e["ship"]) for e in kinds(result.events, "landing")] == [
        (["u3"], "r07", "n1"), (["u4"], "r05", "n1"), (["u5"], "r01", "n2")]
    assert len(kinds(result.events, "fleet_order_set")) == 1       # the order is still recorded


def test_the_order_of_the_turns_events():
    state = port_state(S("n1", A, "transport", "s02"), S("n2", A, "battleship", "s02"),
                       S("n3", B, "destroyer", "s04"), extra=[U("u9", B, "infantry", "r07")])
    result = play(state, {"unit_orders": [land(["u3"], "r07"), move(["u1"], "r09")],
                          "fleet": [sail(["n2"], "s04")],
                          "builds": [{"unit_type": "destroyer", "region": "r02", "count": 1}]})
    seen = [e["type"] for e in result.events]
    assert seen[:8] == ["order_set", "fleet_order_set", "build_started", "ship_move",
                        "sea_battle", "ship_retreat", "landing", "move"]
    assert seen[8] == "battle"


# -- cancelled ---------------------------------------------------------------

def cancelled(result) -> list[str]:
    events = kinds(result.events, "landing_cancelled")
    assert kinds(result.events, "landing", "move", "capture") == []
    assert all(set(e) == {"type", "nation", "units", "from", "to", "zone", "ship", "reason"}
               for e in events)
    return [event["reason"] for event in events]


LAND_R07 = {"unit_orders": [land(["u3"], "r07")]}


def test_a_sunk_transport_lands_nobody():
    result = play(port_state(S("n1", A, "transport", "s02", strength=1), S("n2", B, "battleship", "s04")),
                  LAND_R07)
    assert cancelled(result) == ["transport_sunk"]
    assert result.state.units["u3"].region == "r02"
    assert result.state.units["u3"].order == UnitOrder("hold")


def test_a_transport_driven_off_lands_nobody():
    result = play(port_state(S("n1", A, "transport", "s02"), S("n2", B, "destroyer", "s04")), LAND_R07)
    # 6 -> 4.2 -> 2.4: broken, not sunk.
    assert result.state.ships["n1"].strength == 2.4 and where(result.state)["n1"] == "s03"
    assert cancelled(result) == ["driven_off"]


def test_a_drawn_battle_keeps_the_zone_contested():
    result = play(port_state(S("n1", A, "transport", "s02"), S("n2", A, "destroyer", "s04"),
                             S("n3", B, "destroyer", "s04")), LAND_R07)
    assert kinds(result.events, "sea_battle")[0]["winner"] is None
    assert cancelled(result) == ["contested"] and where(result.state)["n1"] == "s04"


def test_enemy_transports_do_not_stop_a_landing():
    result = play(port_state(S("n1", A, "transport", "s02"), S("n2", B, "transport", "s04")), LAND_R07)
    assert result.state.owners["r07"] == A


def test_an_escort_that_wins_opens_the_coast():
    result = play(port_state(S("n1", A, "transport", "s02"), S("n2", A, "battleship", "s02"),
                             S("n3", B, "destroyer", "s04")),
                  {**LAND_R07, "fleet": [sail(["n2"], "s04")]})
    assert result.state.owners["r07"] == A and result.state.ships["n1"].strength == 6.0


# Bombing runs in step 1, nations in sorted order, so Ardenia's bombs fall
# before Valmark's orders are carried out, though both were given together.

def bombed_port(aviation=2, strength=10.0, **kwargs):
    state = world(units=[U("u9", B, "infantry", "r05", strength=strength),
                         U("u10", B, "infantry", "r05")],
                  ships=[S("n1", B, "transport", "s04")], ports=("r05",),
                  levels={A: {"aviation": aviation}}, **kwargs)
    return state


def test_a_port_bombed_this_turn_cancels_the_landing_and_not_the_ship():
    result = play(bombed_port(), {"bomb": [{"region": "r05"}]},
                  {"unit_orders": [land(["u9", "u10"], "r03")],
                   "builds": [{"unit_type": "destroyer", "region": "r05", "count": 1}]},
                  settings=NAVYTECH)
    bomb, = kinds(result.events, "bombing")
    assert (bomb["building"], bomb["level"]) == ("port", 0)
    assert "r05" not in result.state.buildings
    assert cancelled(result) == ["no_port"]
    assert where(result.state) == {"n1": "s02"}                    # it sailed all the same
    built = play(result.state, settings=NAVYTECH)
    assert kinds(built.events, "ship_built") == [
        {"type": "ship_built", "nation": B, "ship": "n2", "ship_type": "destroyer",
         "region": "r05", "zone": "s04"}]


def test_a_lander_killed_by_a_bomb_is_dropped_from_its_landing():
    # A factory takes the bomb, so the port stands; u9 (1.0 strength) dies.
    result = play(bombed_port(3, strength=1.0, buildings={"r05": {"factory": 1}}),
                  {"bomb": [{"region": "r05"}]},
                  {"unit_orders": [land(["u9", "u10"], "r03")]}, settings=NAVYTECH)
    assert kinds(result.events, "unit_destroyed")[0]["cause"] == "bombing"
    landing, = kinds(result.events, "landing")
    assert landing["units"] == ["u10"] and result.state.owners["r03"] == B


def test_a_landing_with_nobody_left_has_no_event_but_its_ship_sails():
    result = play(bombed_port(3, strength=1.0, buildings={"r05": {"factory": 1}}),
                  {"bomb": [{"region": "r05"}]},
                  {"unit_orders": [land(["u9"], "r03")]}, settings=NAVYTECH)
    assert kinds(result.events, "landing", "landing_cancelled") == []
    assert where(result.state) == {"n1": "s02"}


def test_bombs_hit_factory_rail_port_fort_in_that_order():
    state = bombed_port(buildings={"r05": {"factory": 1, "rail": 1, "fort": 1}})
    hit = []
    for _ in range(4):
        state.nations[A].production_points = 100
        result = play(state, {"bomb": [{"region": "r05"}]}, {}, settings=NAVYTECH)
        hit.append(kinds(result.events, "bombing")[0]["building"])
        state = result.state
    assert hit == ["factory", "rail", "port", "fort"]


# ---------------------------------------------------------------------------
# Recovery
# ---------------------------------------------------------------------------

def test_ships_recover_beside_an_own_port():
    ships = [S("n1", A, "destroyer", "s02", strength=5.5), S("n2", A, "destroyer", "s01", strength=9),
             S("n3", A, "transport", "s03", strength=1), S("n4", B, "battleship", "s04", strength=24.9),
             S("n5", B, "destroyer", "s05", strength=3)]
    result = play(world(ships=ships, men=(0, 0)))
    assert [s.strength for s in result.state.ships.values()] == [7.5, 10.0, 1.0, 25.0, 3.0]
    assert kinds(result.events, "recovery") == []


def test_ships_that_fought_do_not_recover():
    state = world(ships=[S("n1", A, "battleship", "s02", strength=20), S("n2", A, "transport", "s02", strength=3),
                         S("n3", B, "destroyer", "s02", strength=2)])
    result = play(state)
    assert kinds(result.events, "sea_battle")[0]["winner"] == A
    assert result.state.ships["n1"].strength < 20 and result.state.ships["n2"].strength == 3.0


def test_recovery_looks_at_the_ports_after_movement():
    # Ardenia walks into r05 and gains its port this turn; Valmark loses it.
    state = world(units=[U("u3", A, "infantry", "r04", move="r05")], owners={"r04": A},
                  ships=[S("n1", A, "transport", "s04", strength=1), S("n2", B, "transport", "s04", strength=1)])
    result = play(state)
    assert result.state.owners["r05"] == A and result.state.buildings["r05"] == {"port": 1}
    assert [s.strength for s in result.state.ships.values()] == [3.0, 1.0]


# ---------------------------------------------------------------------------
# Production
# ---------------------------------------------------------------------------

def test_a_ship_is_paid_queued_and_built_in_the_first_zone():
    state = world(points=(100, 100), men=(50, 50))
    result = play(state, {"builds": [{"unit_type": "destroyer", "region": "r02", "count": 2}]})
    started = kinds(result.events, "build_started")
    assert started == [{"type": "build_started", "nation": A, "unit_type": "destroyer",
                        "region": "r02", "cost": 20, "manpower": 4}] * 2
    assert result.state.build_queue == [BuildItem(A, "destroyer", "r02", 1)] * 2
    done = play(result.state)
    # r02 touches s01 and s02; its capacity of 3 units means nothing here.
    assert where(done.state) == {"n1": "s01", "n2": "s01"}
    assert [e["ship"] for e in kinds(done.events, "ship_built")] == ["n1", "n2"]
    assert done.state.ships["n1"].strength == 10.0 and done.state.build_queue == []
    assert done.state.sea_control == {"s01": A}
    assert kinds(done.events, "unit_built") == []


def test_a_ship_is_built_into_a_contested_zone_and_fights_next_turn():
    state = world(ships=[S("n1", B, "destroyer", "s01")])
    state.build_queue = [BuildItem(A, "battleship", "r02", 1)]
    result = play(state)
    assert where(result.state) == {"n1": "s01", "n2": "s01"}
    assert kinds(result.events, "sea_battle") == [] and result.state.sea_control == {}
    assert kinds(play(result.state).events, "sea_battle")[0]["winner"] == A


def test_a_full_city_delays_its_units_and_not_its_ships():
    state = world(units=[U(f"u{n}", A, "infantry", "r02") for n in (3, 4, 5)])
    state.build_queue = [BuildItem(A, "infantry", "r02", 1), BuildItem(A, "transport", "r02", 1)]
    result = play(state)
    assert [e["unit_type"] for e in kinds(result.events, "build_delayed")] == ["infantry"]
    assert len(kinds(result.events, "ship_built")) == 1


def test_a_captured_port_loses_its_ships_and_keeps_the_port():
    state = world(units=[U("u3", A, "infantry", "r04", move="r05")], owners={"r04": A})
    state.build_queue = [BuildItem(B, "destroyer", "r05", 2)]
    result = play(state)
    assert kinds(result.events, "build_lost") == [
        {"type": "build_lost", "nation": B, "unit_type": "destroyer", "region": "r05"}]
    capture, = kinds(result.events, "capture")
    assert "buildings_lost" not in capture and result.state.buildings["r05"] == {"port": 1}


def test_a_port_takes_three_turns():
    state = world(ports=("r05",))
    result = play(state, {"construct": [{"building": "port", "region": "r03"}]})
    for _ in range(2):
        assert "r03" not in result.state.buildings
        result = play(result.state)
    assert result.state.buildings["r03"] == {"port": 1}


# ---------------------------------------------------------------------------
# What validation never accepts
# ---------------------------------------------------------------------------

def refuse(orders, state=None, settings=NAVY, match=None):
    state = state or port_state(units=("infantry", "infantry"))
    with pytest.raises(ValueError, match=match):
        resolve_turn(state, MAP, CALM, settings, {A: orders})


def test_the_engine_raises_on_orders_validation_would_refuse():
    hold = UnitOrder("hold")
    refuse(ValidOrders(fleet={"n9": hold}), match="n9")
    refuse(ValidOrders(fleet={"n1": UnitOrder("move", "r02")}), match="sea zone")
    refuse(ValidOrders(fleet={"n1": UnitOrder("land", "s02")}), match="order type")
    refuse(ValidOrders(fleet={"n1": hold}), port_state(S("n1", B, "transport", "s02")), match="n1")
    refuse(ValidOrders(landings={"u3": ("r08", "n1", "s05")}), match="cannot land")
    refuse(ValidOrders(landings={"u3": ("r06", "n1", "s05")}), match="capital")
    refuse(ValidOrders(landings={"u2": ("r07", "n1", "s04")}), match="u2")
    refuse(ValidOrders(landings={"u99": ("r07", "n1", "s04")}), match="u99")
    refuse(ValidOrders(landings={"u3": ("r07", "n2", "s04")}), match="plan_landing")
    refuse(ValidOrders(landings={"u3": ("r07", "n1", "s04"), "u4": ("r04", "n1", "s04")}))
    refuse(ValidOrders(landings={"u3": ("r07", "n1", "s04")}, unit_orders={"u3": hold}),
           match="both")
    refuse(ValidOrders(builds=[("destroyer", "r03")]), match="port")
    refuse(ValidOrders(builds=[("destroyer", "r05")]), match="port")
    refuse(ValidOrders(builds=[("battleship", "r02")]),
           port_state(points=(59, 0)), match="cannot pay 60")
    refuse(ValidOrders(construct=[("port", "r09")]), match="coast")


def test_the_engine_raises_on_naval_orders_without_navy():
    from naval_world import SUPPLY
    for orders in (ValidOrders(fleet={"n1": UnitOrder("hold")}),
                   ValidOrders(landings={"u3": ("r07", "n1", "s04")}),
                   ValidOrders(builds=[("destroyer", "r02")])):
        state = port_state(ports=())
        state.ships = None
        refuse(orders, state, SUPPLY)


def test_a_turn_is_the_same_every_time_to_the_byte():
    def turn():
        state = port_state(S("n1", A, "transport", "s02"), S("n2", A, "destroyer", "s02"),
                           S("n3", B, "destroyer", "s04"), S("n4", B, "transport", "s04"),
                           extra=[U("u9", B, "infantry", "r07")])
        result = play(state, {**LAND_R07, "fleet": [sail(["n2"], "s04")]}, {}, catalog=FULL)
        return json.dumps([result.state.to_dict(), result.events])
    assert turn() == turn()


def test_two_transports_make_one_attack_on_one_target():
    state = port_state(S("n1", A, "transport", "s02"), S("n2", A, "transport", "s02"),
                       units=("infantry",) * 3, extra=[U("u9", B, "cavalry", "r07")])
    result = play(state, {"unit_orders": [land(["u3", "u4", "u5"], "r07")]})
    assert [(e["ship"], e["units"]) for e in kinds(result.events, "landing")] == [
        ("n1", ["u3", "u4"]), ("n2", ["u5"])]
    battle, = kinds(result.events, "battle")
    assert battle["landing_units"] == battle["attacker_units"] == ["u3", "u4", "u5"]
    assert battle["origins"] == ["r02"]
    assert [u.id for u in result.state.units_in("r07")] == ["u3", "u4", "u5"]


def test_one_of_two_transports_driven_off_leaves_the_other_to_land():
    # The port of r02 is on s01 and s04, the target r07 on s02 and s03.
    game_map = coast_map(coasts={"s01": ["r01", "r02"], "s02": ["r07"], "s03": ["r07"],
                                 "s04": ["r02"], "s05": ["r06"]})
    state = port_state(S("n1", A, "transport", "s01"), S("n2", A, "transport", "s04"),
                       S("n3", B, "destroyer", "s02"), units=("infantry",) * 3, ports=("r02",))
    result = play(state, {"unit_orders": [land(["u3", "u4", "u5"], "r07")]}, game_map=game_map)
    assert [(e["type"], e["ship"], e["zone"], e["units"], e.get("reason"))
            for e in kinds(result.events, "landing", "landing_cancelled")] == [
        ("landing_cancelled", "n1", "s02", ["u3", "u4"], "driven_off"),
        ("landing", "n2", "s03", ["u5"], None)]
    assert [u.id for u in result.state.units_in("r07")] == ["u5"]
    assert [u.id for u in result.state.units_in("r02")] == ["u3", "u4"]
