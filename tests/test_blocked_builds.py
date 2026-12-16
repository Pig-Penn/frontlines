"""No land unit is ordered behind one that cannot get out of a full city
(docs/contracts.md 21)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from frontlines.engine.resolve import resolve_turn
from frontlines.model import BuildItem, UnitOrder
from frontlines.orders import validate_orders

from command_world import A, B, CALM, MAP
from designs_world import DESIGNS, U, design, dstate

CITY, OTHER = "r01", "r02"          # both cities of A, capacity 4
PLAIN = replace(DESIGNS, economy=False, tech=False, designs=False)


def scene(here: int = 4, waiting=((A, "infantry", CITY, 0),), settings=DESIGNS, **kwargs):
    state = dstate(settings, units=[U(f"u{n}", A, CITY) for n in range(1, here + 1)], turn=3,
                   **kwargs)
    state.build_queue = [BuildItem(*item) for item in waiting]
    return state


def order(state, *builds, settings=DESIGNS, **more):
    raw = {"builds": [{"unit_type": t, "region": r, "count": n} for t, r, n in builds], **more}
    return validate_orders(state, MAP, CALM, settings, A, raw)


def test_a_build_behind_a_blocked_one_is_refused_and_costs_nothing():
    valid, rejections = order(scene(), ("infantry", CITY, 2), ("infantry", OTHER, 10))
    assert rejections[0] == {
        "order": {"unit_type": "infantry", "region": CITY, "count": 2},
        "reason": "r01 holds 4 units: 4 stay there and 1 finished unit already waits for "
                  "room; move more units out first"}
    # All 100 points are left for the other city (the men run out first at 60).
    assert valid.builds == [("infantry", OTHER)] * 6 and "men" in rejections[1]["reason"]


def test_the_reason_counts_only_finished_land_units_of_the_nation_there():
    state = scene(waiting=[(A, "infantry", CITY, 0), (A, "cavalry", CITY, 0),
                           (A, "infantry", CITY, 2), (A, "infantry", OTHER, 0),
                           (B, "infantry", CITY, 0)])
    _, rejections = order(state, ("infantry", CITY, 1))
    assert [r["reason"] for r in rejections] == [
        "r01 holds 4 units: 4 stay there and 2 finished units already wait for room; "
        "move more units out first"]


@pytest.mark.parametrize("here, waiting", [
    (2, [(A, "infantry", CITY, 0)]),              # room for one more than waits
    (4, []),                                      # full, but nothing is stuck yet
    (4, [(A, "infantry", CITY, 1)]),              # still being built
    (4, [(A, "infantry", OTHER, 0)]),             # waits elsewhere
    (4, [(B, "infantry", CITY, 0)]),              # not the nation's
])
def test_builds_that_stay_allowed(here, waiting):
    valid, rejections = order(scene(here, waiting), ("infantry", CITY, 1))
    assert rejections == [] and valid.builds == [("infantry", CITY)]


def test_units_ordered_out_make_room_for_those_that_wait_first():
    """One wait: the first unit out makes room for it, the second for a new
    one. The order counts, given now or standing, and only to another region."""
    def move(ids, target=OTHER):
        return {"unit_orders": [{"unit_ids": ids, "action": "move", "target": target}]}

    state = scene()
    for orders in ({}, move(["u1"]), move(["u1", "u2"], CITY)):
        valid, rejections = order(state, ("infantry", CITY, 1), **orders)
        assert valid.builds == [] and "already waits for room" in rejections[-1]["reason"]
    valid, rejections = order(state, ("infantry", CITY, 1), **move(["u1", "u2"]))
    assert rejections == [] and valid.builds == [("infantry", CITY)]
    # Both appear at the end of the turn: the one that waited and the new one.
    after = resolve_turn(state, MAP, CALM, DESIGNS, {A: valid}).state
    assert not [item for item in after.build_queue if item.nation == A]
    assert sum(unit.region == CITY for unit in after.units.values()) == 4
    # A standing move counts; holding it this turn takes that back.
    for uid in ("u1", "u2"):
        state.units[uid].order = UnitOrder("move", OTHER)
    assert order(state, ("infantry", CITY, 1))[1] == []
    hold = {"unit_orders": [{"unit_ids": ["u1"], "action": "hold", "target": None}]}
    assert "3 stay there" in order(state, ("infantry", CITY, 1), **hold)[1][0]["reason"]


def test_a_design_is_refused_like_any_land_unit_and_is_counted():
    state = scene(waiting=[(A, "ardenia_d1", CITY, 0)],
                  designs={A: {"ardenia_d1": design()}})
    valid, rejections = order(state, ("ardenia_d1", CITY, 1))
    assert valid.builds == [] and "1 finished unit already waits" in rejections[0]["reason"]


def test_the_rule_holds_without_the_economy():
    state = scene(settings=PLAIN)
    valid, rejections = order(state, ("infantry", CITY, 1), settings=PLAIN)
    assert valid.builds == [] and "4 stay there" in rejections[0]["reason"]
