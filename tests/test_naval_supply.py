"""Supply by sea (docs/contracts.md 15.4 and 15.6 step 4): which pockets the
open sea joins to the capital, and what a turn does when that changes.

On the coast of ``naval_world.py`` Ardenia's capital and its port of r02 look
out on s01 and s02; a pocket on r05 and r07 is reached through s02, s03, s04.
"""

from __future__ import annotations

import pytest

from frontlines.engine.resolve import resolve_turn
from frontlines.model import BuildItem
from frontlines.orders import ValidOrders, validate_orders
from frontlines.supply import connected, cut_off, cut_off_all, out_of_supply_units

from naval_world import A, B, CALM, MAP, NAVY, S, U, coast_map, kinds, world

HOME = {"r01", "r02", "r03", "r09"}


def linked(state, nation=A, game_map=MAP) -> set[str]:
    return connected(state, game_map, nation, CALM)


def pocket(*ships, ports=("r02", "r07"), held=("r07",), **kwargs):
    return world(ships=ships, ports=ports, owners={rid: A for rid in held}, **kwargs)


def turn(state, a=None, b=None):
    orders = {}
    for nation_id, raw in ((A, a), (B, b)):
        orders[nation_id] = None
        if raw is not None:
            orders[nation_id], rejected = validate_orders(state, MAP, CALM, NAVY, nation_id, raw)
            assert rejected == []
    return resolve_turn(state, MAP, CALM, NAVY, orders)


# ---------------------------------------------------------------------------
# What the open sea joins
# ---------------------------------------------------------------------------

def test_a_port_at_both_ends_joins_a_pocket():
    assert linked(pocket()) == HOME | {"r07"}
    assert linked(pocket(ports=("r02",))) == HOME                  # no port in the pocket
    assert linked(pocket(ports=("r07",))) == HOME                  # none at home
    assert linked(pocket(ports=("r02", "r05"))) == HOME            # r05 is Valmark's


def test_a_transport_stands_in_for_the_port_of_the_pocket_only():
    def with_ship(kind, zone, ports=("r02",), nation=A):
        return linked(pocket(S("n1", nation, kind, zone), ports=ports))
    assert with_ship("transport", "s04") == HOME | {"r07"}
    assert with_ship("transport", "s03") == HOME                   # not on the pocket's coast
    assert with_ship("destroyer", "s04") == HOME                   # a warship carries nothing
    assert with_ship("transport", "s04", nation=B) == HOME
    assert with_ship("transport", "s01", ports=("r07",)) == HOME   # the home end needs a port


def test_the_whole_land_group_joins():
    # The port is in r08 (s05), and r07 is joined to r08 by land.
    assert linked(pocket(ports=("r02", "r08"), held=("r07", "r08"))) == HOME | {"r07", "r08"}


@pytest.mark.parametrize("zone", ["s02", "s03", "s04"])
def test_a_zone_the_enemy_controls_closes_the_way(zone):
    enemy = S("n1", B, "destroyer", zone)
    assert linked(pocket(enemy)) == HOME
    assert linked(pocket(enemy, S("n2", A, "transport", "s04"), ports=("r02",))) == HOME
    # Contested, the zone is open; an enemy transport controls nothing.
    assert linked(pocket(enemy, S("n2", A, "destroyer", zone))) == HOME | {"r07"}
    assert linked(pocket(S("n1", B, "transport", zone))) == HOME | {"r07"}


def test_a_controlled_zone_off_the_way_does_not_matter():
    assert linked(pocket(S("n1", B, "destroyer", "s05"), S("n2", B, "destroyer", "s01"))) == (
        HOME | {"r07"})


def test_a_joined_pocket_opens_the_sea_behind_it():
    # s03 is closed, so r04 (s02) joins first; r05, joined to it by land, has
    # a port on s04, and only that opens the way to r08 on s05.
    game_map = coast_map(coasts={"s01": ["r01", "r02"], "s02": ["r04"], "s03": ["r06"],
                                 "s04": ["r05"], "s05": ["r08"]})
    owners = {"r03": B, "r04": A, "r05": A, "r08": A}
    home = HOME - {"r03"}

    def joined(*ports):
        return linked(world(ships=[S("n1", B, "destroyer", "s03")], ports=ports, owners=owners,
                            game_map=game_map), game_map=game_map)
    assert joined("r02", "r04", "r05", "r08") == home | {"r04", "r05", "r08"}
    assert joined("r02", "r04", "r08") == home | {"r04", "r05"}
    assert joined("r02", "r05", "r08") == home


def test_without_the_capital_nothing_is_joined():
    state = pocket(S("n1", A, "transport", "s04"), guards=False)
    state.owners["r01"] = B
    assert linked(state) == set()
    assert cut_off(state, MAP, A, CALM) == ["r02", "r03", "r07", "r09"]


def test_both_nations_are_worked_out_on_their_own():
    state = world(units=[U("u3", A, "infantry", "r07"), U("u4", B, "infantry", "r03"),
                         U("u5", A, "infantry", "r04")],
                  ports=("r02", "r03", "r05", "r07"), owners={"r07": A, "r03": B},
                  ships=[S("n1", B, "destroyer", "s03")])
    # Valmark's destroyer shuts Ardenia out of s03 and not its own side.
    assert cut_off_all(state, MAP, CALM) == {A: ["r07"], B: []}
    # u5 stands on Valmark's soil: out of supply, whatever the sea is like.
    assert out_of_supply_units(state, MAP, CALM) == {"u3", "u5"}


def test_supply_with_ships_needs_the_catalog():
    state = pocket()
    for call in (lambda: connected(state, MAP, A), lambda: cut_off(state, MAP, A),
                 lambda: cut_off_all(state, MAP), lambda: out_of_supply_units(state, MAP)):
        with pytest.raises(ValueError, match="catalog"):
            call()
    state.ships = None                                             # no ships: as in phase 4
    assert connected(state, MAP, A) == connected(state, MAP, A, CALM) == HOME


# ---------------------------------------------------------------------------
# In a turn
# ---------------------------------------------------------------------------

def besieged(*ships, **kwargs):
    """Ardenia holds r05, a city with a port and a unit in its queue. That
    leaves Valmark's r04, between r03 and r05, cut off throughout."""
    state = pocket(*ships, ports=("r02", "r05"), held=("r05",), **kwargs)
    state.build_queue = [BuildItem(A, "infantry", "r05", 1)]
    return state


def test_a_pocket_supplied_by_sea_lives_as_any_region():
    result = turn(besieged(units=[U("u3", A, "infantry", "r05", strength=8)]))
    assert result.state.units["u3"].strength == 9.0                # it recovers
    assert len(kinds(result.events, "unit_built")) == 1
    assert result.state.cut_off == {A: [], B: ["r04"]}


def test_a_warship_that_cuts_the_way_starves_the_pocket_the_same_turn():
    state = besieged(S("n1", B, "destroyer", "s05", move="s04"), units=[U("u3", A, "infantry", "r05")])
    result = turn(state)
    assert kinds(result.events, "supply_cut") == [
        {"type": "supply_cut", "nation": A, "regions": ["r05"]}]
    assert result.state.units["u3"].strength == 9.0
    assert kinds(result.events, "build_delayed")[0]["reason"] == "cut_off"
    assert result.state.cut_off == {A: ["r05"], B: ["r04"]}
    # It sails away again: restored, recovering and building that very turn.
    state = result.state
    again = turn(state, b={"fleet": [{"ship_ids": ["n1"], "action": "move", "target": "s05"}]})
    assert kinds(again.events, "supply_restored") == [
        {"type": "supply_restored", "nation": A, "regions": ["r05"]}]
    assert again.state.units["u3"].strength == 10.0
    assert len(kinds(again.events, "unit_built")) == 1
    assert again.state.cut_off == {A: [], B: ["r04"]}


def test_combat_uses_the_supply_of_the_start_of_the_turn():
    def battle(*ships):
        state = besieged(*ships, units=[U("u3", A, "infantry", "r05"),
                                        U("u9", B, "infantry", "r04", move="r05")])
        return kinds(turn(state).events, "battle")[0]
    open_sea = battle()
    arriving = battle(S("n1", B, "destroyer", "s05", move="s04"))
    blockaded = battle(S("n1", B, "destroyer", "s04"))
    leaving = battle(S("n1", B, "destroyer", "s04", move="s05"))
    assert arriving == open_sea
    assert leaving == blockaded != open_sea
    # u3 defends at 5 * 0.35 = 1.75 a round in supply, and at 0.7 of it cut off.
    assert blockaded["losses"][B]["strength_lost"] < open_sea["losses"][B]["strength_lost"]


def test_a_beachhead_lives_while_its_transport_stays():
    state = world(units=[U("u3", A, "infantry", "r02")], ships=[S("n1", A, "transport", "s02")])
    landed = turn(state, {"unit_orders": [{"unit_ids": ["u3"], "action": "land", "target": "r07"}]})
    assert landed.state.owners["r07"] == A
    assert kinds(landed.events, "supply_cut", "attrition") == []
    assert landed.state.units["u3"].strength == 10.0
    left = turn(landed.state, {"fleet": [{"ship_ids": ["n1"], "action": "move", "target": "s02"}]})
    assert kinds(left.events, "supply_cut")[0]["regions"] == ["r07"]
    assert left.state.units["u3"].strength == 9.0


def test_a_ship_finished_this_turn_cuts_supply_from_the_next_one():
    # Production comes after the turn's supply is settled, so the new
    # destroyer in s04 costs the pocket nothing yet; the stored cut_off is
    # that of the finished state, and the change is reported this turn.
    state = pocket(units=[U("u3", A, "infantry", "r07")], ports=("r02", "r05", "r07"))
    state.build_queue = [BuildItem(B, "destroyer", "r05", 1)]
    built = turn(state)
    assert kinds(built.events, "ship_built")[0]["zone"] == "s04"
    assert built.state.units["u3"].strength == 10.0
    assert built.state.cut_off == {A: ["r07"], B: []}
    following = turn(built.state)
    assert following.state.units["u3"].strength == 9.0
    assert kinds(built.events + following.events, "supply_cut", "supply_restored") == [
        {"type": "supply_cut", "nation": A, "regions": ["r07"]}]
    order = [event["type"] for event in built.events]
    assert order.index("ship_built") < order.index("supply_cut") < order.index("income")


def test_a_cut_off_port_delays_its_ships_and_the_engine_refuses_new_ones():
    state = besieged(S("n1", B, "destroyer", "s04"))
    state.build_queue = [BuildItem(A, "destroyer", "r05", 1)]
    result = turn(state)
    assert kinds(result.events, "build_delayed") == [
        {"type": "build_delayed", "nation": A, "unit_type": "destroyer", "region": "r05",
         "reason": "cut_off"}]
    assert result.state.build_queue == [BuildItem(A, "destroyer", "r05", 1)]
    with pytest.raises(ValueError, match="cut off"):
        resolve_turn(state, MAP, CALM, NAVY, {A: ValidOrders(builds=[("destroyer", "r05")])})
