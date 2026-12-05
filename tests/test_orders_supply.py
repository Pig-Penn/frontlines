"""Orders with supply lines (phase 4 stage C, docs/contracts.md 12.4).

The scene is ``test_economy_briefing``'s six-region economy scene with a
pocket on each side: Ardenia has taken r04 (a city of Valmark's) and Valmark
has taken r02, so r04 is cut off from Ardenia's capital r01 and r02 from
Valmark's capital r06. Validation judges supply on the state it is given,
recomputed from the owners (the state's stored ``cut_off`` is left stale on
purpose).
"""

from __future__ import annotations

from dataclasses import replace

from frontlines.model import ConstructionItem
from frontlines.orders import cut_off_reason, validate_orders
from frontlines.supply import cut_off_all, uses_supply
from test_briefing import A, V
from test_economy_briefing import eco_scene


def pocket_scene(supply=True):
    game_map, catalog, settings, state = eco_scene(fog=True)
    settings = replace(settings, supply=supply)
    state.owners["r04"], state.owners["r02"] = A, V
    state.units["u1"].region, state.units["u2"].region = "r04", "r02"
    state.supply = supply
    state.cut_off = {A: [], V: []} if supply else {}       # stale on purpose
    state.nations[A].production_points = 200
    state.nations[A].manpower = 200
    state.nations[V].production_points = 200
    state.nations[V].manpower = 200
    state.construction_queue = []
    assert uses_supply(settings) is supply
    assert cut_off_all(state, game_map) == {A: ["r04"], V: ["r02"]}
    return game_map, catalog, settings, state


def check(nation, raw, supply=True):
    game_map, catalog, settings, state = pocket_scene(supply)
    return validate_orders(state, game_map, catalog, settings, nation, raw)


def test_the_reason_is_the_pinned_sentence():
    assert cut_off_reason("r17") == "r17 is cut off from your capital; nothing can be built there"


def test_a_build_in_a_cut_off_city_is_rejected_and_spends_nothing():
    # 200 points and 200 men pay for exactly 20 infantry (10 points, 10 men
    # each); the rejected build in the pocket must leave all of them.
    raw = {"builds": [{"unit_type": "infantry", "region": "r04", "count": 3},
                      {"unit_type": "infantry", "region": "r01", "count": 20}]}
    valid, rejections = check(A, raw)
    assert rejections == [{"order": {"unit_type": "infantry", "region": "r04", "count": 3},
                           "reason": cut_off_reason("r04")}]
    assert valid.builds == [("infantry", "r01")] * 20


def test_a_construction_in_a_cut_off_region_is_rejected_before_the_queue_and_level():
    game_map, catalog, settings, state = pocket_scene()
    # r04's fort is at its highest level (2) and r02 has a construction
    # queued: the cut-off reason still comes first.
    state.construction_queue = [ConstructionItem(V, "rail", "r02", 1)]
    raw_a = {"construct": [{"building": "fort", "region": "r04"},
                           {"building": "factory", "region": "r01"}]}
    valid, rejections = validate_orders(state, game_map, catalog, settings, A, raw_a)
    assert rejections == [{"order": {"building": "fort", "region": "r04"},
                           "reason": cut_off_reason("r04")}]
    assert valid.construct == [("factory", "r01")]
    raw_v = {"construct": [{"building": "fort", "region": "r02"}]}
    valid, rejections = validate_orders(state, game_map, catalog, settings, V, raw_v)
    assert rejections == [{"order": {"building": "fort", "region": "r02"},
                           "reason": cut_off_reason("r02")}]
    assert valid.construct == []


def test_ownership_is_checked_before_supply():
    # r04 is cut off for Ardenia, but to Valmark it is simply not its own.
    valid, rejections = check(V, {"builds": [{"unit_type": "infantry", "region": "r04"}],
                                  "construct": [{"building": "fort", "region": "r04"}]})
    assert [r["reason"] for r in rejections] == ["r04 is not a city you own",
                                                 "r04 is not a region you own"]
    assert valid.builds == [] and valid.construct == []


def test_connected_regions_build_as_before():
    valid, rejections = check(V, {"builds": [{"unit_type": "infantry", "region": "r06"}],
                                  "construct": [{"building": "fort", "region": "r05"}]})
    assert rejections == []
    assert valid.builds == [("infantry", "r06")] and valid.construct == [("fort", "r05")]


def test_without_supply_the_same_orders_are_accepted():
    raw = {"builds": [{"unit_type": "infantry", "region": "r04"}],
           "construct": [{"building": "factory", "region": "r04"}]}
    valid, rejections = check(A, raw, supply=False)
    assert rejections == []
    assert valid.builds == [("infantry", "r04")]
    assert valid.construct == [("factory", "r04")]
