"""The briefing with supply lines (phase 4 stage C, docs/contracts.md 12.6, 12.7).

The scene is ``test_resources_briefing``'s six-region scene (economy, oil and
steel) with a pocket on each side: Ardenia has taken r04 (a city of
Valmark's, with a steel deposit and a level 2 fort) and Valmark has taken r02
(with an oil deposit), so r04 is cut off from Ardenia's capital r01 and r02
from Valmark's capital r06. Ardenia's u1 stands in r04 and Valmark's u2 in
r02: both are out of supply. The state's stored ``cut_off`` is left stale on
purpose: the briefing recomputes it from the owners.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from frontlines.briefing import SUPPLY_RULES, build_briefing, past_turn_text
from frontlines.fog import update_beliefs
from frontlines.leaders.local import estimate_prompt_tokens
from frontlines.mapgen import generate_map
from frontlines.model import Settings, Unit, UnitOrder, load_default_catalog
from frontlines.setup import initial_state
from frontlines.supply import uses_supply
from test_briefing import A, V, _record, _section
from test_resources_briefing import res_scene

CUT_LINE = ("- Cut off (!): not linked to its capital by its owner's regions. Units there "
            "fight x0.7, lose 1 strength a turn, never recover; no income or building there.")


def pocket_scene(fog=True, supply=True):
    game_map, catalog, settings, state = res_scene(fog)
    settings = replace(settings, supply=supply)
    state.owners["r04"], state.owners["r02"] = A, V
    state.units["u1"].region, state.units["u2"].region = "r04", "r02"
    state.supply = supply
    state.cut_off = {A: [], V: []} if supply else {}       # stale on purpose
    assert uses_supply(settings) is supply
    return game_map, catalog, settings, state


def pocket_brief(nation=A, fog=True, supply=True, record="default", scene=None):
    game_map, catalog, settings, state = scene or pocket_scene(fog, supply)
    record = _record() if record == "default" else record
    events = record["events"] if isinstance(record, dict) else []
    beliefs = update_beliefs(None, state, game_map, catalog, settings, events) if fog else None
    return build_briefing(state, game_map, catalog, settings, nation, record, beliefs=beliefs)


# ---------------------------------------------------------------------------
# Static
# ---------------------------------------------------------------------------

def test_static_dict_with_supply():
    static = pocket_brief().static
    assert list(static)[-2:] == ["resources", "supply"]
    assert static["supply"] is True
    # Defaults filled in, whole floats as whole numbers (as the economy rules).
    assert {key: static["rules"][key] for key in SUPPLY_RULES} == {
        "supply_attrition": 1, "supply_combat_mult": 0.7}
    json.dumps(static, allow_nan=False)


def test_supply_rules_are_filled_in_when_the_catalog_lacks_them():
    game_map, catalog, settings, state = pocket_scene()
    for key in SUPPLY_RULES:
        catalog.rules.pop(key, None)
    b = build_briefing(state, game_map, catalog, settings, A, None)
    assert b.static["rules"]["supply_combat_mult"] == 0.7
    assert b.static["rules"]["supply_attrition"] == 1
    assert CUT_LINE in b.static_text()


def test_static_text_has_the_cut_off_rule_line_once_in_the_rules_part():
    text = pocket_brief().static_text()
    assert ("\n" + CUT_LINE + "\n") in text
    assert text.count("Cut off (!)") == 1
    building = text.split("BUILDING AND INCOME\n", 1)[1].split("\n\n", 1)[0]
    assert building.splitlines()[-1] == CUT_LINE


def test_the_rule_line_takes_its_numbers_from_the_catalog():
    game_map, catalog, settings, state = pocket_scene()
    catalog.rules["supply_combat_mult"] = 0.5
    catalog.rules["supply_attrition"] = 1.5
    text = build_briefing(state, game_map, catalog, settings, A, None).static_text()
    assert "Units there fight x0.5, lose 1.5 strength a turn," in text


@pytest.mark.parametrize("economy", [True, False])
def test_without_supply_the_static_dict_has_no_supply_keys(economy):
    catalog = load_default_catalog()
    assert set(SUPPLY_RULES) <= set(catalog.rules)        # the catalog has them
    game_map = generate_map(7, 30, economy=True)
    settings = Settings(seed=7, fog=True, economy=economy)
    state = initial_state(game_map, catalog, settings)
    b = build_briefing(state, game_map, catalog, settings, game_map.nations[0].id, None)
    assert "supply" not in b.static
    assert not set(SUPPLY_RULES) & set(b.static["rules"])
    assert "cut_off" not in b.situation
    assert "Cut off" not in b.static_text()


def test_static_text_is_the_same_on_every_turn_of_a_supply_game():
    game_map, catalog, settings, state = pocket_scene()
    first = pocket_brief(scene=(game_map, catalog, settings, state))
    other = state.copy()
    other.turn, other.date = 9, "1918-10"
    other.owners["r02"], other.owners["r04"] = A, V           # no pocket any more
    other.units["u1"].region, other.units["u2"].region = "r02", "r04"
    other.nations[A].production_points, other.nations[A].oil = 3, 0
    other.buildings, other.construction_queue = {}, []
    second = build_briefing(other, game_map, catalog, settings, A, _record(SUPPLY_EVENTS))
    assert second.situation["cut_off"] == {A: [], V: []}
    assert second.static_text() == first.static_text()
    assert second.static == first.static


# ---------------------------------------------------------------------------
# Situation dict
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("nation", [A, V])
def test_situation_names_both_nations_cut_off_regions(fog, nation):
    situation = pocket_brief(nation, fog=fog).situation
    assert situation["cut_off"] == {A: ["r04"], V: ["r02"]}
    assert list(situation)[-1] == "cut_off"
    json.dumps(situation, allow_nan=False)


@pytest.mark.parametrize("fog", [True, False])
def test_incomes_leave_out_cut_off_regions(fog):
    on = pocket_brief(fog=fog).situation["nations"]
    off = pocket_brief(fog=fog, supply=False).situation["nations"]
    keys = ("income", "manpower_income", "oil_income", "steel_income")

    def lost(nid):
        return {k: off[nid][k] - on[nid][k] for k in keys}

    # r04: production 2, a city's 2 men, 1 steel; r02: production 2, 1 man, 1 oil.
    assert lost(A) == {"income": 2, "manpower_income": 2, "oil_income": 0, "steel_income": 1}
    assert lost(V) == {"income": 2, "manpower_income": 1, "oil_income": 1, "steel_income": 0}
    # The region counts still count the pockets.
    assert on[A]["regions"] == off[A]["regions"] == 3
    assert on[V]["regions"] == off[V]["regions"] == 3


def test_a_cut_off_factory_pays_nothing():
    game_map, catalog, settings, state = pocket_scene(fog=False)
    state.buildings["r04"] = {"factory": 2}
    on = pocket_brief(fog=False, scene=(game_map, catalog, settings, state))
    settings_off = replace(settings, supply=False)
    off = build_briefing(state, game_map, catalog, settings_off, A, None)
    # 2 production and a level 2 factory (2 points a level).
    assert off.situation["nations"][A]["income"] - on.situation["nations"][A]["income"] == 6


def test_units_out_of_supply_are_flagged():
    situation = pocket_brief().situation
    mine = {u["id"]: u for u in situation["my_units"]}
    theirs = {u["id"]: u for u in situation["enemy_units"]}
    assert mine["u1"]["out_of_supply"] is True
    assert sorted(theirs) == ["u2", "u4"]                  # what Ardenia sees now
    assert theirs["u2"]["out_of_supply"] is True
    assert "out_of_supply" not in theirs["u4"]


def test_a_unit_in_a_region_its_nation_does_not_hold_is_out_of_supply():
    game_map, catalog, settings, state = pocket_scene(fog=False)
    state.units["u9"] = Unit("u9", A, "infantry", "r05", 5.0, UnitOrder("hold"))
    state.next_unit_seq = 10
    situation = pocket_brief(fog=False, scene=(game_map, catalog, settings, state)).situation
    mine = {u["id"]: u for u in situation["my_units"]}
    assert mine["u9"]["out_of_supply"] is True
    assert "out_of_supply" not in {u["id"]: u for u in situation["enemy_units"]}["u3"]


def test_without_supply_units_have_no_out_of_supply_key():
    situation = pocket_brief(supply=False).situation
    assert "cut_off" not in situation
    assert all("out_of_supply" not in u
               for u in situation["my_units"] + situation["enemy_units"])


# ---------------------------------------------------------------------------
# Situation text
# ---------------------------------------------------------------------------

def test_regions_and_unit_lines_mark_what_is_cut_off():
    text = pocket_brief().situation_text()
    regions = _section(text, "REGIONS").splitlines()
    assert regions[1] == "Yours (3): r01 r03 r04!"
    assert regions[2] == "Enemy (3): r02! r05 r06"
    assert "\nu1 infantry r04! 8.0/10 move r04\n" in text
    assert "\nu2 infantry r02! 7.0/10\n" in text
    assert "\nu4 infantry r06 10.0/10\n" in text


def test_without_supply_nothing_is_marked():
    text = pocket_brief(supply=False).situation_text()
    assert "!" not in _section(text, "REGIONS")
    assert "\nu1 infantry r04 8.0/10 move r04\n" in text


# ---------------------------------------------------------------------------
# Last turn's events
# ---------------------------------------------------------------------------

SUPPLY_EVENTS = [
    {"type": "supply_cut", "nation": A, "regions": ["r04"]},
    {"type": "supply_restored", "nation": A, "regions": ["r03"]},
    {"type": "supply_cut", "nation": V, "regions": ["r02"]},
    {"type": "supply_restored", "nation": V, "regions": ["r05", "r06"]},
    {"type": "attrition", "nation": A, "units": ["u1"], "strength": 1.0, "destroyed": []},
    {"type": "attrition", "nation": V, "units": ["u2", "u3", "u7"], "strength": 3.0,
     "destroyed": ["u3", "u7"]},
    # u3 withered in r05, out of Ardenia's sight; u7 in r02, in sight.
    {"type": "unit_destroyed", "nation": V, "unit": "u3", "unit_type": "tank",
     "region": "r05", "cause": "attrition"},
    {"type": "unit_destroyed", "nation": V, "unit": "u7", "unit_type": "infantry",
     "region": "r02", "cause": "attrition"},
    {"type": "build_delayed", "nation": A, "unit_type": "infantry", "region": "r04",
     "reason": "cut_off"},
    {"type": "build_delayed", "nation": V, "unit_type": "tank", "region": "r02",
     "reason": "cut_off"},
]

ARDENIA_LINES = [
    "- r04 cut off from your capital.",
    "- r03 rejoined.",
    "- Valmark's r02 cut off.",
    "- Valmark's r05, r06 rejoined.",
    "- Your u1 lost 1.0 strength out of supply.",
    "- Enemy lost u7 infantry in r02: it withered out of supply.",
    "- Your infantry in r04 R04 waits: r04 is cut off.",
]


def _events_text(text: str) -> list[str]:
    return text.split("Events:\n", 1)[1].split("\n\n")[0].splitlines()


def test_the_pocket_scene_sees_r02_and_not_r05():
    game_map, catalog, settings, state = pocket_scene()
    visible = update_beliefs(None, state, game_map, catalog, settings, [])[A]["visible"]
    assert "r02" in visible and "r05" not in visible


def test_under_fog_supply_events_are_public_and_attrition_is_own():
    b = pocket_brief(record=_record(SUPPLY_EVENTS))
    shown = [(e["type"], e["nation"], e.get("unit")) for e in b.situation["last_turn"]["events"]]
    assert shown == [("supply_cut", A, None), ("supply_restored", A, None),
                     ("supply_cut", V, None), ("supply_restored", V, None),
                     ("attrition", A, None), ("unit_destroyed", V, "u7"),
                     ("build_delayed", A, None)]
    assert _events_text(b.situation_text()) == ARDENIA_LINES


def test_a_nation_sees_its_own_units_wither_wherever_they_are():
    b = pocket_brief(V, record=_record(SUPPLY_EVENTS))
    lines = _events_text(b.situation_text())
    assert lines == [
        "- Ardenia's r04 cut off.",
        "- Ardenia's r03 rejoined.",
        "- r02 cut off from your capital.",
        "- r05, r06 rejoined.",
        "- Your u2 u3 u7 lost 3.0 strength out of supply.",
        "- You lost u3 tank in r05: it withered out of supply.",
        "- You lost u7 infantry in r02: it withered out of supply.",
        "- Your tank in r02 R02 waits: r02 is cut off.",
    ]


def test_without_fog_every_unit_destroyed_is_shown_and_attrition_stays_own():
    b = pocket_brief(fog=False, record=_record(SUPPLY_EVENTS))
    shown = [(e["type"], e["nation"], e.get("unit")) for e in b.situation["last_turn"]["events"]]
    assert ("unit_destroyed", V, "u3") in shown and ("unit_destroyed", V, "u7") in shown
    assert ("attrition", V, None) not in shown
    assert ("build_delayed", V, None) not in shown
    lines = _events_text(b.situation_text())
    assert "- Enemy lost u3 tank in r05: it withered out of supply." in lines


def test_a_full_city_keeps_its_wording():
    event = {"type": "build_delayed", "nation": A, "unit_type": "infantry", "region": "r01",
             "reason": "capacity"}
    lines = _events_text(pocket_brief(record=_record([event])).situation_text())
    assert lines == ["- Your infantry in r01 R01 is due but the city is full; it waits."]


def test_past_turn_text_tells_the_supply_events_the_same_way():
    game_map, catalog, settings, state = pocket_scene()
    beliefs = update_beliefs(None, state, game_map, catalog, settings, SUPPLY_EVENTS)
    text = past_turn_text(state, game_map, catalog, settings, A, _record(SUPPLY_EVENTS),
                          beliefs=beliefs)
    assert _events_text(text) == ARDENIA_LINES


def test_beliefs_drop_a_unit_destroyed_by_attrition():
    """fog.update_beliefs drops a destroyed unit whatever the cause
    (contracts 12.6), even out of sight."""
    game_map, catalog, settings, state = pocket_scene()
    del state.units["u3"]
    prev = {A: {"visible": [], "recon": [], "enemy_units": [
        {"id": "u3", "type": "tank", "region": "r05", "strength": 9.5, "seen_turn": 3}]}}
    kept = update_beliefs(prev, state, game_map, catalog, settings, [])
    assert "u3" in [e["id"] for e in kept[A]["enemy_units"]]
    withered = [{"type": "unit_destroyed", "nation": V, "unit": "u3", "unit_type": "tank",
                 "region": "r05", "cause": "attrition"}]
    dropped = update_beliefs(prev, state, game_map, catalog, settings, withered)
    assert "u3" not in [e["id"] for e in dropped[A]["enemy_units"]]


# ---------------------------------------------------------------------------
# Size
# ---------------------------------------------------------------------------

def _turn_one(supply: bool):
    catalog = load_default_catalog()
    game_map = generate_map(42, 30, economy=True, geography=True)
    settings = Settings(seed=42, fog=True, memory=True, economy=True, supply=supply)
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    b = build_briefing(state, game_map, catalog, settings, game_map.nations[0].id, None,
                       beliefs=beliefs)
    return b.static_text(), b.situation_text()


def test_supply_adds_one_rule_line_to_a_turn_one_briefing():
    """Contracts 12.7: at most about 60 tokens by the Ollama leader's
    estimate. On turn 1 nothing is cut off, so the situation is unchanged."""
    on, off = _turn_one(True), _turn_one(False)
    assert on[1] == off[1]
    assert on[0].replace(CUT_LINE + "\n", "") == off[0]
    assert 0 < estimate_prompt_tokens(*on) - estimate_prompt_tokens(*off) <= 60
