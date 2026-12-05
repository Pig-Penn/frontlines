"""Tests for frontlines/fog.py (docs/contracts.md sections 7.1, 7.2, 7.5).

Everything runs on a hand-built line of eight regions:

    r01 - r02 - r03 | r04 - r05 - r06 - r07 - r08
    Ardenia (r01)     Valmark (capital r08)

plus r09, a Valmark region hanging off r06, so the graph is not a plain line.
"""

from __future__ import annotations

import copy
import json

import pytest

from frontlines.fog import recon_coverage, update_beliefs, visible_regions
from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    Unit,
    UnitOrder,
    load_default_catalog,
    unit_sort_key,
)

A, B = "ardenia", "valmark"
CATALOG = load_default_catalog()
FOG = Settings(seed=1, fog=True)
NO_FOG = Settings(seed=1)

EDGES = [("r01", "r02"), ("r02", "r03"), ("r03", "r04"), ("r04", "r05"), ("r05", "r06"),
         ("r06", "r07"), ("r07", "r08"), ("r06", "r09")]
OWNERS = {"r01": A, "r02": A, "r03": A, "r04": B, "r05": B, "r06": B, "r07": B, "r08": B,
          "r09": B}


def make_map() -> GameMap:
    neighbors = {rid: [] for rid in OWNERS}
    for x, y in EDGES:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain="plains", neighbors=sorted(neighbors[rid]),
                    resources={"production": 1}, capacity=4, owner=owner,
                    city=rid in ("r01", "r08"))
        for rid, owner in OWNERS.items()
    }
    game_map = GameMap(name="fog test", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                                NationDef(B, "Valmark", "#3a6ea5", "r08")],
                       regions=regions)
    game_map.validate()
    return game_map


MAP = make_map()


def U(uid: str, nation: str, unit_type: str, region: str, strength: float | None = None) -> Unit:
    if strength is None:
        strength = float(CATALOG.units[unit_type].max_strength)
    return Unit(uid, nation, unit_type, region, float(strength), UnitOrder("hold"))


def make_state(units, turn: int = 0, owners=None) -> GameState:
    units = {unit.id: unit for unit in units}
    return GameState(
        turn=turn, date="1918-01", status="running", outcome=None,
        nations={A: NationState(20), B: NationState(20)},
        owners=dict(owners or OWNERS), units=units, build_queue=[],
        next_unit_seq=max((unit_sort_key(uid) for uid in units), default=0) + 1)


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(CATALOG.to_dict())
    catalog.rules.update(rules)
    return catalog


def entry(uid, unit_type, region, strength, seen_turn) -> dict:
    return {"id": uid, "type": unit_type, "region": region, "strength": float(strength),
            "seen_turn": seen_turn}


# ---------------------------------------------------------------------------
# visible_regions
# ---------------------------------------------------------------------------

def test_own_regions_are_always_visible():
    state = make_state([])
    assert visible_regions(state, MAP, CATALOG, A, []) == {"r01", "r02", "r03"}
    assert visible_regions(state, MAP, CATALOG, B, []) == {
        "r04", "r05", "r06", "r07", "r08", "r09"}


def test_ownership_comes_from_the_state_not_the_map():
    owners = dict(OWNERS, r04=A)
    state = make_state([], owners=owners)
    assert visible_regions(state, MAP, CATALOG, A, []) == {"r01", "r02", "r03", "r04"}


def test_infantry_sees_one_step_and_cavalry_two():
    infantry = make_state([U("u1", A, "infantry", "r03")])
    assert visible_regions(infantry, MAP, CATALOG, A, []) == {"r01", "r02", "r03", "r04"}
    cavalry = make_state([U("u1", A, "cavalry", "r03")])
    assert visible_regions(cavalry, MAP, CATALOG, A, []) == {
        "r01", "r02", "r03", "r04", "r05"}
    assert CATALOG.units["cavalry"].sight == 2
    assert all(CATALOG.units[t].sight == 1 for t in ("infantry", "artillery", "tank"))


def test_sight_is_steps_across_the_graph_ignoring_ownership():
    # A unit standing in r05 (as if after a capture) sees r04, r06; cavalry also r03, r07, r09.
    owners = dict(OWNERS, r04=A, r05=A)
    state = make_state([U("u1", A, "cavalry", "r05")], owners=owners)
    assert visible_regions(state, MAP, CATALOG, A, []) == {
        "r01", "r02", "r03", "r04", "r05", "r06", "r07", "r09"}


def test_sight_is_catalog_data():
    catalog = catalog_with()
    catalog.units["tank"].sight = 3
    state = make_state([U("u1", A, "tank", "r03")])
    assert visible_regions(state, MAP, catalog, A, []) == {
        "r01", "r02", "r03", "r04", "r05", "r06"}
    catalog.units["tank"].sight = 0
    assert visible_regions(state, MAP, catalog, A, []) == {"r01", "r02", "r03"}


def test_enemy_units_do_not_give_sight():
    state = make_state([U("u9", B, "cavalry", "r04")])
    assert visible_regions(state, MAP, CATALOG, A, []) == {"r01", "r02", "r03"}


def test_recon_targets_add_to_what_is_visible():
    state = make_state([U("u1", A, "infantry", "r03")])
    assert visible_regions(state, MAP, CATALOG, A, ["r07"]) == {
        "r01", "r02", "r03", "r04", "r06", "r07", "r08"}


# ---------------------------------------------------------------------------
# recon_coverage
# ---------------------------------------------------------------------------

def test_recon_covers_the_target_and_its_neighbors():
    assert recon_coverage(MAP, CATALOG, ["r06"]) == {"r05", "r06", "r07", "r09"}
    assert recon_coverage(MAP, CATALOG, []) == set()


def test_recon_radius_comes_from_the_catalog():
    assert recon_coverage(MAP, catalog_with(recon_radius=0), ["r06"]) == {"r06"}
    assert recon_coverage(MAP, catalog_with(recon_radius=2), ["r06"]) == {
        "r04", "r05", "r06", "r07", "r08", "r09"}


def test_recon_radius_defaults_when_the_catalog_lacks_it():
    catalog = catalog_with()
    del catalog.rules["recon_radius"]
    assert recon_coverage(MAP, catalog, ["r06"]) == {"r05", "r06", "r07", "r09"}


def test_several_targets_and_unknown_targets():
    assert recon_coverage(MAP, CATALOG, ["r01", "r08"]) == {"r01", "r02", "r07", "r08"}
    assert recon_coverage(MAP, CATALOG, ["r99"]) == set()


# ---------------------------------------------------------------------------
# update_beliefs
# ---------------------------------------------------------------------------

def test_fog_off_gives_no_beliefs():
    state = make_state([U("u1", A, "infantry", "r03"), U("u9", B, "infantry", "r04")])
    assert update_beliefs(None, state, MAP, CATALOG, NO_FOG, []) == {}
    prev = {A: {"visible": [], "recon": [], "enemy_units": [entry("u9", "infantry", "r04", 10, 0)]}}
    assert update_beliefs(prev, state, MAP, CATALOG, NO_FOG, []) == {}


def test_turn_zero():
    state = make_state([U("u1", A, "infantry", "r03"), U("u2", A, "infantry", "r01"),
                        U("u9", B, "infantry", "r04"), U("u10", B, "tank", "r05", 7.5)])
    beliefs = update_beliefs(None, state, MAP, CATALOG, FOG, [])
    assert beliefs == {
        A: {"visible": ["r01", "r02", "r03", "r04"], "recon": [],
            "enemy_units": [entry("u9", "infantry", "r04", 10.0, 0)]},
        B: {"visible": ["r03", "r04", "r05", "r06", "r07", "r08", "r09"], "recon": [],
            "enemy_units": [entry("u1", "infantry", "r03", 10.0, 0)]},
    }


def test_empty_previous_beliefs_mean_no_memory():
    state = make_state([U("u1", A, "infantry", "r03")], turn=4)
    assert update_beliefs({}, state, MAP, CATALOG, FOG, []) == \
        update_beliefs(None, state, MAP, CATALOG, FOG, [])
    assert update_beliefs({}, state, MAP, CATALOG, FOG, [])[A]["enemy_units"] == []


def test_seen_units_are_exact_and_marked_with_this_turn():
    state = make_state([U("u1", A, "cavalry", "r03"), U("u9", B, "tank", "r05", 4.3)], turn=7)
    beliefs = update_beliefs(None, state, MAP, CATALOG, FOG, [])
    assert beliefs[A]["enemy_units"] == [entry("u9", "tank", "r05", 4.3, 7)]


def test_own_units_are_not_listed():
    state = make_state([U("u1", A, "infantry", "r03"), U("u2", A, "infantry", "r02")])
    beliefs = update_beliefs(None, state, MAP, CATALOG, FOG, [])
    assert beliefs[A]["enemy_units"] == [] and beliefs[B]["enemy_units"] == []


def test_memory_carries_over_unchanged():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r07", 12.0, 3)]}}
    # u9 has since moved to r08 and lost strength; Ardenia sees neither r07 nor r08.
    state = make_state([U("u1", A, "infantry", "r03"), U("u9", B, "tank", "r08", 5.0)], turn=5)
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, [])
    assert beliefs[A]["enemy_units"] == [entry("u9", "tank", "r07", 12.0, 3)]
    # A memory is kept even after the unit has vanished from the state unseen.
    gone = make_state([U("u1", A, "infantry", "r03")], turn=5)
    assert update_beliefs(prev, gone, MAP, CATALOG, FOG, [])[A]["enemy_units"] == \
        [entry("u9", "tank", "r07", 12.0, 3)]


def test_seeing_a_unit_again_replaces_its_memory():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r07", 12.0, 3)]}}
    state = make_state([U("u1", A, "infantry", "r03"), U("u9", B, "tank", "r04", 6.0)], turn=5)
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, [])
    assert beliefs[A]["enemy_units"] == [entry("u9", "tank", "r04", 6.0, 5)]


def test_a_destroyed_unit_is_forgotten():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r07", 12.0, 3),
                                entry("u10", "infantry", "r08", 10.0, 3)]}}
    state = make_state([U("u1", A, "infantry", "r03")], turn=5)
    events = [{"type": "unit_destroyed", "unit": "u9", "nation": B, "unit_type": "tank",
               "region": "r06", "cause": "combat"}]
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, events)
    assert beliefs[A]["enemy_units"] == [entry("u10", "infantry", "r08", 10.0, 3)]


def test_a_memory_whose_region_is_visible_now_is_dropped():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r05", 12.0, 3),
                                entry("u10", "infantry", "r08", 10.0, 3)]}}
    # Cavalry in r03 now sees r05: u9 is not there, so the memory goes.
    state = make_state([U("u1", A, "cavalry", "r03"), U("u9", B, "tank", "r07")], turn=5)
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, [])
    assert beliefs[A]["enemy_units"] == [entry("u10", "infantry", "r08", 10.0, 3)]


def test_recon_coverage_also_clears_stale_memories():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r08", 12.0, 3)]}}
    state = make_state([U("u1", A, "infantry", "r03")], turn=5)
    events = [{"type": "recon", "nation": A, "region": "r07", "cost": 8}]
    assert update_beliefs(prev, state, MAP, CATALOG, FOG, events)[A]["enemy_units"] == []


@pytest.mark.parametrize("turn, kept", [(8, True), (9, True), (10, False)])
def test_memories_older_than_memory_turns_are_dropped(turn, kept):
    # memory_turns is 6: seen on turn 3, kept while turn - 3 <= 6.
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r08", 12.0, 3)]}}
    state = make_state([U("u1", A, "infantry", "r03")], turn=turn)
    expected = [entry("u9", "tank", "r08", 12.0, 3)] if kept else []
    assert update_beliefs(prev, state, MAP, CATALOG, FOG, [])[A]["enemy_units"] == expected


def test_memory_turns_comes_from_the_catalog():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u9", "tank", "r08", 12.0, 3)]}}
    state = make_state([U("u1", A, "infantry", "r03")], turn=5)
    assert update_beliefs(prev, state, MAP, catalog_with(memory_turns=2), FOG, [])[A][
        "enemy_units"] == [entry("u9", "tank", "r08", 12.0, 3)]
    assert update_beliefs(prev, state, MAP, catalog_with(memory_turns=1), FOG, [])[A][
        "enemy_units"] == []
    no_memory = update_beliefs(prev, state, MAP, catalog_with(memory_turns=0), FOG, [])
    assert no_memory[A]["enemy_units"] == []


def test_recon_events_reveal_regions_for_their_nation_only():
    state = make_state([U("u1", A, "infantry", "r03"), U("u9", B, "tank", "r07"),
                        U("u10", B, "infantry", "r09")], turn=4)
    events = [{"type": "build_started", "nation": A, "unit_type": "infantry",
               "region": "r01", "cost": 10},
              {"type": "recon", "nation": A, "region": "r06", "cost": 8}]
    beliefs = update_beliefs(None, state, MAP, CATALOG, FOG, events)
    assert beliefs[A]["recon"] == ["r05", "r06", "r07", "r09"]
    assert beliefs[A]["visible"] == ["r01", "r02", "r03", "r04", "r05", "r06", "r07", "r09"]
    assert beliefs[A]["enemy_units"] == [entry("u9", "tank", "r07", 12.0, 4),
                                         entry("u10", "infantry", "r09", 10.0, 4)]
    assert beliefs[B]["recon"] == []


def test_lists_are_sorted():
    prev = {A: {"visible": [], "recon": [],
                "enemy_units": [entry("u100", "tank", "r08", 12.0, 3)]}}
    state = make_state([U("u1", A, "cavalry", "r03"), U("u10", B, "tank", "r05"),
                        U("u9", B, "infantry", "r04"), U("u100", B, "tank", "r08"),
                        U("u11", B, "infantry", "r04")], turn=4)
    events = [{"type": "recon", "nation": A, "region": "r09", "cost": 8}]
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, events)
    ids = [e["id"] for e in beliefs[A]["enemy_units"]]
    assert ids == ["u9", "u10", "u11", "u100"]
    assert beliefs[A]["visible"] == sorted(beliefs[A]["visible"])
    assert beliefs[A]["recon"] == ["r06", "r09"]
    assert list(beliefs) == [A, B]


def test_unreadable_memories_are_dropped():
    prev = {A: {"visible": [], "recon": [], "enemy_units": [
        "junk", None, {"id": "x9", "seen_turn": 3}, {"id": "u9", "seen_turn": "3"},
        {"id": "u9", "seen_turn": True}, {"id": "u9", "region": ["r08"], "seen_turn": 3},
        entry("u12", "infantry", "r08", 10.0, 3)]},
        B: "junk"}
    state = make_state([U("u1", A, "infantry", "r03")], turn=5)
    events = [{"type": "nonsense"}, "junk", {"type": "unit_destroyed", "unit": ["u12"]}]
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, events)
    assert beliefs[A]["enemy_units"] == [entry("u12", "infantry", "r08", 10.0, 3)]
    assert beliefs[B]["enemy_units"] == []


def test_inputs_are_never_modified_and_memories_are_copies():
    prev = {A: {"visible": ["r01"], "recon": [],
                "enemy_units": [entry("u9", "tank", "r08", 12.0, 3)]}}
    state = make_state([U("u1", A, "cavalry", "r03"), U("u10", B, "tank", "r05")], turn=5)
    events = [{"type": "recon", "nation": A, "region": "r06", "cost": 8}]
    before = (copy.deepcopy(prev), state.to_dict(), copy.deepcopy(events),
              CATALOG.to_dict(), MAP.to_dict())
    beliefs = update_beliefs(prev, state, MAP, CATALOG, FOG, events)
    visible_regions(state, MAP, CATALOG, A, ["r06"])
    assert (prev, state.to_dict(), events, CATALOG.to_dict(), MAP.to_dict()) == before
    for item in beliefs[A]["enemy_units"]:
        item["strength"] = 0.0
    assert prev[A]["enemy_units"][0]["strength"] == 12.0


def test_beliefs_survive_a_json_round_trip_unchanged():
    state = make_state([U("u1", A, "cavalry", "r03"), U("u9", B, "tank", "r05", 3.7)], turn=2)
    first = update_beliefs(None, state, MAP, CATALOG, FOG, [])
    later = make_state([U("u1", A, "infantry", "r01"), U("u9", B, "tank", "r05", 3.7)], turn=3)
    direct = update_beliefs(first, later, MAP, CATALOG, FOG, [])
    via_json = update_beliefs(json.loads(json.dumps(first)), later, MAP, CATALOG, FOG, [])
    assert direct == via_json
    assert json.dumps(direct, sort_keys=True) == json.dumps(via_json, sort_keys=True)
    assert direct[A]["enemy_units"] == [entry("u9", "tank", "r05", 3.7, 2)]


# ---------------------------------------------------------------------------
# Phase 4 stage A: buildings in the beliefs (contracts 10.7)
# ---------------------------------------------------------------------------

ECO_FOG = Settings(seed=1, fog=True, economy=True)


def eco_state(units, buildings, turn=0, owners=None) -> GameState:
    state = make_state(units, turn=turn, owners=owners)
    state.economy = True
    state.buildings = copy.deepcopy(buildings)
    return state


def seen(region, buildings, seen_turn) -> dict:
    return {"region": region, "buildings": buildings, "seen_turn": seen_turn}


# u1 infantry in r03 sees r02, r03, r04; Ardenia owns r01-r03.
SCOUT = [U("u1", A, "infantry", "r03")]
BUILT = {"r02": {"fort": 1}, "r04": {"fort": 2, "rail": 1}, "r05": {"factory": 1},
         "r06": {"rail": 1}}


def test_economy_off_beliefs_have_no_buildings_key():
    state = eco_state(SCOUT, BUILT)
    for settings in (FOG, Settings(seed=1, fog=True, economy=False)):
        beliefs = update_beliefs(None, state, MAP, CATALOG, settings, [])
        assert all("buildings" not in entry for entry in beliefs.values())
    assert update_beliefs(None, state, MAP, CATALOG, Settings(seed=1, economy=True), []) == {}


def test_buildings_in_view_are_seen_now_and_own_regions_are_not_listed():
    beliefs = update_beliefs(None, eco_state(SCOUT, BUILT, turn=3), MAP, CATALOG, ECO_FOG, [])
    assert list(beliefs[A]) == ["visible", "recon", "enemy_units", "buildings"]
    # r02 is Ardenia's own (not listed); r04 is in sight; r05 and r06 are not.
    assert beliefs[A]["buildings"] == [seen("r04", {"fort": 2, "rail": 1}, 3)]
    # Valmark has no units, so it sees only its own regions: Ardenia's r02 fort is unseen.
    assert beliefs[B]["buildings"] == []


def test_building_sightings_are_remembered_unchanged():
    prev = {A: {"visible": [], "recon": [], "enemy_units": [],
                "buildings": [seen("r06", {"fort": 1}, 2), seen("r07", {"factory": 2}, 1)]}}
    # r06 now has a rail instead, but Ardenia cannot see it.
    state = eco_state(SCOUT, BUILT, turn=5)
    beliefs = update_beliefs(prev, state, MAP, CATALOG, ECO_FOG, [])
    assert beliefs[A]["buildings"] == [seen("r04", {"fort": 2, "rail": 1}, 5),
                                       seen("r06", {"fort": 1}, 2),
                                       seen("r07", {"factory": 2}, 1)]


def test_a_region_in_view_replaces_or_clears_its_sighting():
    prev = {A: {"visible": [], "recon": [], "enemy_units": [],
                "buildings": [seen("r04", {"fort": 1}, 2), seen("r05", {"fort": 1}, 2)]}}
    # Now r04 has fort 2 and rail; r05 (in recon cover) has nothing at all.
    state = eco_state(SCOUT, {"r04": {"fort": 2, "rail": 1}}, turn=4)
    events = [{"type": "recon", "nation": A, "region": "r05", "cost": 8}]
    beliefs = update_beliefs(prev, state, MAP, CATALOG, ECO_FOG, events)
    assert beliefs[A]["buildings"] == [seen("r04", {"fort": 2, "rail": 1}, 4)]


@pytest.mark.parametrize("turn, kept", [(8, True), (9, False)])
def test_old_building_sightings_expire(turn, kept):
    prev = {A: {"visible": [], "recon": [], "enemy_units": [],
                "buildings": [seen("r07", {"fort": 2}, 2)]}}
    state = eco_state(SCOUT, {}, turn=turn)
    beliefs = update_beliefs(prev, state, MAP, CATALOG, ECO_FOG, [])
    assert beliefs[A]["buildings"] == ([seen("r07", {"fort": 2}, 2)] if kept else [])


def test_a_region_taken_over_drops_its_sighting():
    prev = {A: {"visible": [], "recon": [], "enemy_units": [],
                "buildings": [seen("r09", {"fort": 1}, 3), seen("r07", {"rail": 1}, 3)]}}
    owners = dict(OWNERS, r09=A)          # Ardenia now holds r09 (it sees it, as its own)
    state = eco_state(SCOUT, {"r09": {"fort": 1}}, turn=4, owners=owners)
    beliefs = update_beliefs(prev, state, MAP, CATALOG, ECO_FOG, [])
    assert beliefs[A]["buildings"] == [seen("r07", {"rail": 1}, 3)]


def test_unreadable_building_sightings_are_dropped_and_inputs_untouched():
    prev = {A: {"visible": [], "recon": [], "enemy_units": [],
                "buildings": ["junk", {"region": "r07"}, seen("r08", {"fort": 1}, True),
                              seen(5, {"fort": 1}, 2), seen("r09", ["fort"], 2),
                              seen("r07", {"fort": 1}, 2)]}}
    before = copy.deepcopy(prev)
    state = eco_state(SCOUT, BUILT, turn=3)
    state_before = copy.deepcopy(state.to_dict())
    beliefs = update_beliefs(prev, state, MAP, CATALOG, ECO_FOG, [])
    assert beliefs[A]["buildings"] == [seen("r04", {"fort": 2, "rail": 1}, 3),
                                       seen("r07", {"fort": 1}, 2)]
    assert prev == before and state.to_dict() == state_before
    beliefs[A]["buildings"][1]["buildings"]["fort"] = 9
    assert prev == before
    assert json.loads(json.dumps(beliefs)) == beliefs
