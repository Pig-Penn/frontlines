"""Leader-designed units, part B2: what the briefing and the tools say of them
(docs/contracts.md 19.7, 19.8, and 19.3's merged catalog at the briefing's
entry points). The five budgets are in test_designs_briefing_budget.py."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace
from functools import lru_cache

import pytest

from frontlines.briefing import (
    build_adviser_briefing,
    build_briefing,
    build_general_briefing,
    past_turn_text,
)
from frontlines.engine.resolve import resolve_turn
from frontlines.fog import update_beliefs
from frontlines.leaders.base import make_leader
from frontlines.leaders.tools import ToolSession, specs_for
from frontlines.mapgen import generate_map
from frontlines.model import (
    Adviser,
    BuildItem,
    Catalog,
    GameState,
    General,
    Settings,
    load_default_catalog,
)
from frontlines.orders import schema_for, validate_orders
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state

from command_world import A, B, CALM, MAP
from designs_world import DESIGNS, FORTRESS, TANK12, U, design, dstate

CATALOG = load_default_catalog()
SEED = 1
FOG = replace(DESIGNS, fog=True)

DESIGNS_PART = [
    "DESIGNS",
    '- "design": [one design], your own unit type on a base, a land type you can build. You '
    "set name, attack, defense, speed (1-2) and max; the rest is the base's.",
    "- Points: attack + defense + max/2, +4 for speed 2; at most the base's pts +1 per level "
    "of its field above the base's need. Attack, defense, max at most 1.5x the base's, max "
    "at least half, attack, defense at least 1.",
    "- Cost: base cost x points / base pts, rounded up. A design costs 20 points (before "
    'builds), one a turn, at most 3 in use; build it by id from next turn. "retire_design": '
    "an id frees a slot.",
    "",
]
UNIT_HEAD = ("type cost men oil/steel build_turns attack defense speed sight max pts "
             "attack by terrain")
TANK_ROW = "tank 30 6 2/2 3 8 5 2 1 12 23 forest 0.7, hills 0.7, mountains 0.4, urban 0.6"
EXAMPLE = [' "design": [],', ' "retire_design": "none",']
STATIC_DESIGNS = {"cost": 20, "max_live": 3, "name_max_chars": 24, "points_per_level": 1,
                  "speed_points": 4, "stat_mult": 1.5}


# ---------------------------------------------------------------------------
# The default 30-region game
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def game_map(seed: int = SEED):
    return generate_map(seed, 30, geography=True, economy=True, navy=True)


def nations(seed: int = SEED) -> tuple[str, str]:
    return tuple(nation.id for nation in game_map(seed).nations)


def settings(designs: bool = True, fog: bool = True, memory: bool = True,
             command: bool = True, peace: bool = True, collapse: bool = True,
             seed: int = SEED) -> Settings:
    """Every rule on (with generals and advisers for both nations when
    ``command``), designs as given."""
    ids = tuple(sorted(nations(seed)))
    st = Settings(seed=seed, fog=fog, memory=memory, economy=True, supply=True, tech=True,
                  navy=True, collapse=collapse, peace=peace, designs=designs)
    if command:
        st = replace(st, command=True, command_nations=ids, adviser_nations=ids)
    return st


def leader(state, st: Settings, nation_id: str, record=None, seed: int = SEED,
           catalog: Catalog = CATALOG):
    beliefs = update_beliefs(None, state, game_map(seed), catalog.for_settings(st), st,
                             (record or {}).get("events") or [])
    return build_briefing(state, game_map(seed), catalog, st, nation_id, record,
                          beliefs=beliefs)


def block(text: str, heading: str) -> list[str]:
    """One part of a text, from its heading to the blank line ending it."""
    lines = text.split("\n")
    start = lines.index(heading)
    end = lines.index("", start)
    return lines[start:end + 1]


def heading_line(text: str, start: str) -> str:
    return next(line for line in text.split("\n") if line.startswith(start))


# ---------------------------------------------------------------------------
# 19.7 the static
# ---------------------------------------------------------------------------

def test_the_static_dict_gains_designs_points_and_rules_only_with_designs():
    a, _ = nations()
    new = leader(initial_state(game_map(), CATALOG, settings()), settings(), a).static
    old = leader(initial_state(game_map(), CATALOG, settings(False)), settings(False), a).static
    assert [key for key in new if key not in old] == ["designs"]
    assert list(new)[-1] == "designs" and list(new)[:-1] == list(old)
    assert new["designs"] == STATIC_DESIGNS
    added = {key: value for key, value in new["rules"].items() if key not in old["rules"]}
    assert added == {"design_cost": 20, "design_max_live": 3, "design_name_max_chars": 24,
                     "design_points_per_level": 1, "design_speed_points": 4,
                     "design_stat_mult": 1.5}
    assert list(new["unit_types"]) == list(old["unit_types"])
    for type_id, info in new["unit_types"].items():
        assert list(info)[-1] == "points"
        assert {k: v for k, v in info.items() if k != "points"} == old["unit_types"][type_id]
    assert new["unit_types"]["tank"]["points"] == 23
    assert new["unit_types"]["infantry"]["points"] == 13
    assert new["ship_types"] == old["ship_types"]
    rest = {k: v for k, v in new.items() if k not in ("designs", "rules", "unit_types")}
    assert rest == {k: v for k, v in old.items() if k not in ("rules", "unit_types")}


def test_an_odd_max_gives_half_points():
    catalog = Catalog.from_dict(CATALOG.to_dict())
    catalog.units["tank"].max_strength = 13
    st = settings()
    a, _ = nations()
    b = leader(initial_state(game_map(), catalog, st), st, a, catalog=catalog)
    assert b.static["unit_types"]["tank"]["points"] == 23.5
    assert any(line.startswith("tank 30 6 2/2 3 8 5 2 1 13 23.5 ")
               for line in b.static_text().split("\n"))


def test_unit_types_gain_the_pts_column_and_ship_rows_do_not():
    a, _ = nations()
    on = leader(initial_state(game_map(), CATALOG, settings()), settings(), a).static_text()
    off = leader(initial_state(game_map(), CATALOG, settings(False)), settings(False),
                 a).static_text()
    assert UNIT_HEAD in on.split("\n") and TANK_ROW in on.split("\n")
    ships_on = on[on.index("Ships (speed in zones):"):on.index("\n\nBUILDINGS")]
    ships_off = off[off.index("Ships (speed in zones):"):off.index("\n\nBUILDINGS")]
    assert ships_on == ships_off


@pytest.mark.parametrize("fog", [True, False])
def test_the_designs_part_comes_directly_before_terrain(fog):
    st = settings(fog=fog)
    a, _ = nations()
    text = leader(initial_state(game_map(), CATALOG, st), st, a).static_text()
    assert block(text, "DESIGNS") == DESIGNS_PART
    lines = text.split("\n")
    assert lines[lines.index("DESIGNS") + len(DESIGNS_PART)] == "TERRAIN"
    assert "DESIGNS" not in leader(initial_state(game_map(), CATALOG, settings(False, fog=fog)),
                                   settings(False, fog=fog), a).static_text().split("\n")


def test_the_designs_part_prints_the_rules():
    catalog = Catalog.from_dict(CATALOG.to_dict())
    catalog.rules.update(design_cost=25, design_max_live=2, design_points_per_level=2,
                         design_speed_points=6, design_stat_mult=2.0)
    st = settings()
    a, _ = nations()
    b = leader(initial_state(game_map(), catalog, st), st, a, catalog=catalog)
    part = "\n".join(block(b.static_text(), "DESIGNS"))
    assert "+6 for speed 2; at most the base's pts +2 per level" in part
    assert "at most 2x the base's" in part
    assert "A design costs 25 points (before builds), one a turn, at most 2 in use" in part
    catalog.rules["design_stat_mult"] = 1.25
    b = leader(initial_state(game_map(), catalog, st), st, a, catalog=catalog)
    assert "at most 1.25x the base's" in b.static_text()


@pytest.mark.parametrize("command, peace, word", [
    (True, True, "thirteen"), (True, False, "twelve"), (False, True, "twelve"),
    (False, False, "eleven")])
@pytest.mark.parametrize("memory", [True, False])
def test_the_orders_format_with_each_combination_of_command_and_peace(command, peace, word,
                                                                      memory):
    st = settings(command=command, peace=peace, memory=memory)
    off = replace(st, designs=False)
    a, _ = nations()
    text = leader(initial_state(game_map(), CATALOG, st), st, a).static_text()
    was = leader(initial_state(game_map(), CATALOG, off), off, a).static_text()
    assert f"exactly these {word} keys" in text
    lines = text.split("\n")
    at = lines.index(EXAMPLE[0])
    assert lines[at:at + 3] == EXAMPLE + [lines[at + 2]]
    assert lines[at + 2].startswith(' "builds": [')
    # No rule line under the example: the DESIGNS part is the rule.
    rules = lines[lines.index("ORDERS FORMAT"):]
    assert not [line for line in rules if line.startswith("- design")
                or line.startswith("- retire")]
    # Nothing else of ORDERS FORMAT changes.
    old_rules = was.split("\n")[was.split("\n").index("ORDERS FORMAT"):]
    before = {"thirteen": "eleven", "twelve": "ten", "eleven": "nine"}[word]
    assert [line for line in rules if line not in EXAMPLE] == [
        line.replace(f"exactly these {before} keys", f"exactly these {word} keys")
        for line in old_rules]


def test_without_fog_the_examples_sit_before_builds_too():
    st = settings(fog=False, command=False, peace=False, memory=False)
    a, _ = nations()
    lines = leader(initial_state(game_map(), CATALOG, st), st, a).static_text().split("\n")
    at = lines.index(EXAMPLE[0])
    assert lines[at + 1] == EXAMPLE[1] and lines[at + 2].startswith(' "builds": [')
    assert "exactly these nine keys" in "\n".join(lines)


def test_the_schema_and_the_tools_carry_the_two_keys_exactly_with_designs():
    a, _ = nations()
    for st, has in ((settings(), True), (settings(False), False)):
        static = leader(initial_state(game_map(), CATALOG, st), st, a).static
        orders = specs_for(static)[-1]["input_schema"]
        for key in ("design", "retire_design"):
            assert (key in orders["properties"]) == has
            assert (key in orders["required"]) == has
        if has:
            keys = list(orders["properties"])
            assert keys[keys.index("builds") - 2:keys.index("builds")] == ["design",
                                                                           "retire_design"]


def test_the_adviser_reads_the_designs_part_and_columns():
    st = settings()
    a, _ = nations()
    state = initial_state(game_map(), CATALOG, st)
    state.nations[a].adviser = Adviser("Which design next?", 0, 0)
    adviser = build_adviser_briefing(state, game_map(), CATALOG, st, a, None)
    lead = build_briefing(state, game_map(), CATALOG, st, a, None)
    text = adviser.static_text()
    assert block(text, "DESIGNS") == DESIGNS_PART
    assert UNIT_HEAD in text.split("\n") and TANK_ROW in text.split("\n")
    assert "ORDERS FORMAT" not in text and EXAMPLE[0] not in text.split("\n")
    assert adviser.static["designs"] == lead.static["designs"]
    assert adviser.static["unit_types"] == lead.static["unit_types"]
    assert adviser.situation["designs"] == lead.situation["designs"]
    assert schema_for(adviser.static) == schema_for({"role": "adviser"})


# ---------------------------------------------------------------------------
# 19.7 the situation (the small world of designs_world)
# ---------------------------------------------------------------------------

def brief(state, st: Settings, nation_id: str = A, record=None, beliefs=None):
    if st.fog and beliefs is None:
        beliefs = update_beliefs(None, state, MAP, CALM, st, (record or {}).get("events") or [])
    return build_briefing(state, MAP, CALM, st, nation_id, record, beliefs=beliefs)


OURS = {"ardenia_d1": design(),
        "ardenia_d2": design(name="Fortress infantry", base="infantry", attack=1, defense=7,
                             speed=1, max_strength=10, cost=10, turn=2),
        "ardenia_d3": design(name="Old guard", base="infantry", attack=4, defense=4, speed=1,
                             max_strength=10, cost=10, turn=2, retired=5),
        "ardenia_d4": design(name="Queued", base="infantry", attack=5, defense=3, speed=1,
                             max_strength=10, cost=10, turn=3, retired=6),
        "ardenia_d5": design(name="Gone", base="infantry", attack=2, defense=6, speed=1,
                             max_strength=10, cost=10, turn=3, retired=6)}
THEIRS = {"valmark_d1": design(name="Their tank"),
          "valmark_d2": design(name="Hidden", base="medium_tank", attack=10, defense=6,
                               max_strength=14, cost=38, retired=4)}
OWN_SECTION = [
    "YOUR DESIGNS (2 of 3 in use; id name (base) cost attack defense speed max)",
    "ardenia_d1 Assault tank (tank) 30 12 1 2 12",
    "ardenia_d2 Fortress infantry (infantry) 10 1 7 1 10",
    "ardenia_d3 Old guard (infantry) 10 4 4 1 10 retired",
    "ardenia_d4 Queued (infantry) 10 5 3 1 10 retired",
    "",
]


def design_world(st: Settings = FOG, turn: int = 7):
    units = [U("u1", A, "r03", "ardenia_d1"), U("u2", A, "r02", "ardenia_d3"),
             U("u3", B, "r04", "valmark_d1"), U("u4", B, "r06", "valmark_d2")]
    state = dstate(st, designs={A: OURS, B: THEIRS}, units=units, turn=turn)
    state.build_queue = [BuildItem(A, "ardenia_d4", "r01", 2)]
    return state


def test_the_situation_with_fog():
    b = brief(design_world(), FOG)
    sit = b.situation["designs"]
    assert list(b.situation)[-1] == "designs"
    assert sit["in_use"] == 2 and sit["max_live"] == 3
    assert [d["id"] for d in sit["own"]] == ["ardenia_d1", "ardenia_d2", "ardenia_d3",
                                             "ardenia_d4"]
    assert sit["own"][2] == {"id": "ardenia_d3", "name": "Old guard", "base": "infantry",
                             "cost": 10, "attack": 4, "defense": 4, "speed": 1,
                             "max_strength": 10, "turn": 2, "retired": 5}
    assert sit["enemy"] == [{"id": "valmark_d1", "name": "Their tank", "base": "tank",
                             "attack": 12, "defense": 1, "speed": 2, "max_strength": 12,
                             "seen_turn": 7}]
    text = b.situation_text()
    lines = text.split("\n")
    at = lines.index(OWN_SECTION[0])
    assert lines[at:at + len(OWN_SECTION)] == OWN_SECTION
    seen = ["ENEMY DESIGNS SEEN (id name (base) attack defense speed max)",
            "valmark_d1 Their tank (tank) 12 1 2 12", ""]
    after = at + len(OWN_SECTION)
    assert lines[after:after + 3] == seen
    assert lines[after + 3] == "YOUR BUILD QUEUE"
    assert "Hidden" not in text and "Gone" not in text
    # The merged catalog: each unit's max is its design's.
    assert "u1 ardenia_d1 r03 10.0/12 hold" in lines
    assert "u3 valmark_d1 r04 10.0/12" in lines


def test_the_situation_without_fog_shows_every_enemy_design():
    st = DESIGNS
    b = brief(design_world(st), st)
    assert b.situation["designs"]["enemy"] == [
        {"id": "valmark_d1", "name": "Their tank", "base": "tank", "attack": 12, "defense": 1,
         "speed": 2, "max_strength": 12, "retired": None},
        {"id": "valmark_d2", "name": "Hidden", "base": "medium_tank", "attack": 10,
         "defense": 6, "speed": 2, "max_strength": 14, "retired": 4}]
    lines = b.situation_text().split("\n")
    at = lines.index("ENEMY DESIGNS (id name (base) attack defense speed max)")
    assert lines[at + 1:at + 4] == ["valmark_d1 Their tank (tank) 12 1 2 12",
                                    "valmark_d2 Hidden (medium_tank) 10 6 2 14 retired", ""]
    assert lines[at - len(OWN_SECTION):at] == OWN_SECTION
    # The enemy reads its own designs, and Ardenia's under its heading.
    theirs = brief(design_world(st), st, B).situation_text().split("\n")
    assert "YOUR DESIGNS (1 of 3 in use; id name (base) cost attack defense speed max)" in theirs
    assert "valmark_d2 Hidden (medium_tank) 38 10 6 2 14 retired" in theirs
    assert "ardenia_d5 Gone (infantry) 2 6 1 10 retired" in theirs


def test_empty_lists_leave_the_sections_out_but_the_dict_is_always_there():
    for st in (FOG, DESIGNS):
        b = brief(dstate(st, designs={}), st)
        assert b.situation["designs"] == {"in_use": 0, "max_live": 3, "own": [], "enemy": []}
        assert "DESIGNS" not in b.situation_text().replace("YOUR DESIGNS: none. For", "")  # 20.3
    # Fog on, enemy designs unseen: only YOUR DESIGNS.
    state = dstate(FOG, designs={A: {"ardenia_d1": design()}, B: THEIRS},
                   units=[U("u1", A, "r01"), U("u4", B, "r06", "valmark_d1")])
    text = brief(state, FOG).situation_text()
    assert "YOUR DESIGNS (1 of 3 in use;" in text and "ENEMY DESIGNS" not in text
    # Only a seen enemy design: only its section.
    state = dstate(FOG, designs={A: {}, B: THEIRS}, units=[U("u4", B, "r03", "valmark_d1")])
    text = brief(state, FOG).situation_text()
    assert "YOUR DESIGNS (" not in text and "ENEMY DESIGNS SEEN" in text
    # Only retired designs with nothing left: no section, in_use 0.
    state = dstate(FOG, designs={A: {"ardenia_d5": OURS["ardenia_d5"]}})
    b = brief(state, FOG)
    assert b.situation["designs"]["own"] == [] and "YOUR DESIGNS (" not in b.situation_text()


def test_unreadable_enemy_design_beliefs_are_skipped():
    state = dstate(FOG, designs={A: {}, B: THEIRS}, turn=3)
    beliefs = update_beliefs(None, state, MAP, CALM, FOG, [])
    good = {"id": "valmark_d1", "name": "Their tank", "base": "tank", "attack": 12,
            "defense": 1, "speed": 2, "max_strength": 12, "seen_turn": 2}
    beliefs[A]["enemy_designs"] = [good, "x", {"id": "tank"}, dict(good, attack="12"),
                                   dict(good, seen_turn=True), dict(good, name=None),
                                   dict(good, extra=1)]
    assert brief(state, FOG, beliefs=beliefs).situation["designs"]["enemy"] == [good]


def test_designs_off_has_no_key_and_no_section():
    state = design_world(replace(FOG, designs=False))
    state.nations[A].designs = state.nations[B].designs = None
    state.units = {uid: unit for uid, unit in state.units.items() if "_d" not in unit.type}
    state.build_queue = []
    b = brief(state, replace(FOG, designs=False))
    assert "designs" not in b.situation and "designs" not in b.static
    assert "DESIGNS" not in b.situation_text() + b.static_text()


# ---------------------------------------------------------------------------
# The design events: own with fog, public without; no LAST TURN line
# ---------------------------------------------------------------------------

def play_designs(st: Settings, raw_a, raw_b, state=None):
    state = state or dstate(st, points=(200, 200), designs={},
                            units=[U("u1", A, "r03"), U("u3", B, "r04")])
    orders, rejections = {}, {}
    for nation_id, raw in ((A, raw_a), (B, raw_b)):
        orders[nation_id], rejections[nation_id] = validate_orders(state, MAP, CALM, st,
                                                                   nation_id, raw)
    result = resolve_turn(state, MAP, CALM, st, orders)
    record = {"events": result.events, "rejections": rejections, "leaders": {}}
    return result.state, record


@pytest.mark.parametrize("fog", [True, False])
def test_design_events_are_own_with_fog_and_public_without(fog):
    st = FOG if fog else DESIGNS
    state, record = play_designs(st, {"design": [TANK12]}, {"design": [FORTRESS]})
    state, record = play_designs(st, {"retire_design": "ardenia_d1"}, {}, state)
    kinds = [(e["type"], e["nation"]) for e in record["events"]
             if e["type"].startswith("design")]
    assert kinds == [("design_retired", A)]
    beliefs = update_beliefs(None, state, MAP, CALM, st, record["events"]) if fog else None
    for nation_id in (A, B):
        b = build_briefing(state, MAP, CALM, st, nation_id, record, beliefs=beliefs)
        shown = [e for e in b.situation["last_turn"]["events"] if e["type"] == "design_retired"]
        assert len(shown) == (1 if nation_id == A or not fog else 0)
        last = b.situation_text().split("LAST TURN")[1]
        assert "design" not in last.lower() and "retire" not in last.lower()
        past = past_turn_text(state, MAP, CALM, st, nation_id, record, beliefs)
        assert "design" not in past.lower()


@pytest.mark.parametrize("fog", [True, False])
def test_design_made_is_shown_only_to_its_nation_with_fog(fog):
    st = FOG if fog else DESIGNS
    state, record = play_designs(st, {"design": [TANK12]}, {"design": [FORTRESS]})
    beliefs = update_beliefs(None, state, MAP, CALM, st, record["events"]) if fog else None
    for nation_id in (A, B):
        b = build_briefing(state, MAP, CALM, st, nation_id, record, beliefs=beliefs)
        shown = [e["nation"] for e in b.situation["last_turn"]["events"]
                 if e["type"] == "design_made"]
        assert shown == ([nation_id] if fog else [A, B])
        text = b.situation_text()
        assert "Events: no fighting, captures or new units" in text
        enemy_name = "Fortress infantry" if nation_id == A else "Assault tank"
        assert (enemy_name in text) == (not fog)
        own = "ardenia_d1 Assault tank (tank) 30 12 1 2 12" if nation_id == A else \
            "valmark_d1 Fortress infantry (infantry) 10 1 7 1 10"
        assert own in text.split("\n")


def test_a_rejected_design_shows_under_the_rejected_orders():
    state, record = play_designs(FOG, {"design": [dict(TANK12, attack=13)]}, {})
    text = brief(state, FOG, record=record).situation_text()
    assert ('- {"design": ' + json.dumps(dict(TANK12, attack=13)) + "}: attack 13 is above "
            "12, 1.5 times tank's 8") in text.split("\n")


# ---------------------------------------------------------------------------
# A general
# ---------------------------------------------------------------------------

STAFF = replace(FOG, command=True, command_nations=(A, B))


def general_world(st: Settings, own_type: str = "ardenia_d1", enemy_type: str = "valmark_d1"):
    units = [U("u1", A, "r03", own_type), U("u2", A, "r02"), U("u5", A, "r02", "ardenia_d2"),
             U("u3", B, "r04", enemy_type), U("u4", B, "r06", "valmark_d2")]
    state = dstate(st, designs={A: dict(OURS), B: dict(THEIRS)}, units=units, turn=4)
    state.units["u1"].general = state.units["u2"].general = "g1"
    state.nations[A].generals = {"g1": General("Voss", "Hold Corvel.", 1, 1)}
    state.next_general_seq = 2
    return state


def general(state, st: Settings):
    beliefs = update_beliefs(None, state, MAP, CALM, st, []) if st.fog else None
    return build_general_briefing(state, MAP, CALM, st, A, "g1", None, beliefs)


@pytest.mark.parametrize("fog", [True, False])
def test_a_general_s_designs_section(fog):
    st = replace(STAFF, fog=fog)
    b = general(general_world(st), st)
    expected = [{"id": "ardenia_d1", "name": "Assault tank", "base": "tank", "attack": 12,
                 "defense": 1, "speed": 2, "max_strength": 12},
                {"id": "ardenia_d2", "name": "Fortress infantry", "base": "infantry",
                 "attack": 1, "defense": 7, "speed": 1, "max_strength": 10},
                {"id": "valmark_d1", "name": "Their tank", "base": "tank", "attack": 12,
                 "defense": 1, "speed": 2, "max_strength": 12}]
    # u5 (ardenia_d2) stands near him; valmark_d2's unit is out of his area.
    assert b.situation["designs"] == expected
    lines = b.situation_text().split("\n")
    at = lines.index("DESIGNS (id name (base) attack defense speed max; the rest as the base)")
    assert lines[at + 1:at + 5] == ["ardenia_d1 Assault tank (tank) 12 1 2 12",
                                    "ardenia_d2 Fortress infantry (infantry) 1 7 1 10",
                                    "valmark_d1 Their tank (tank) 12 1 2 12", ""]
    assert lines[at - 2].startswith("Other units of your nation here") and lines[at - 1] == ""
    assert lines[at + 5].startswith("ENEMY UNITS")
    assert "Hidden" not in "\n".join(lines)


@pytest.mark.parametrize("fog", [True, False])
def test_a_general_s_texts_are_stage_a_s_without_designs_among_his_units(fog):
    st = replace(STAFF, fog=fog)
    off = replace(st, designs=False)
    state = general_world(st, own_type="infantry", enemy_type="infantry")
    state.units["u5"].type = "infantry"
    new, old = general(state, st), general(state, off)
    assert "designs" not in new.situation
    assert new.static_text() == old.static_text()
    assert new.situation_text() == old.situation_text()
    assert new.static == old.static and new.situation == old.situation
    assert "designs" not in new.static and "pts" not in new.static_text()
    # His static never changes, designs among his units or not.
    assert general(general_world(st), st).static == old.static


def test_a_general_does_not_see_an_unseen_enemy_design():
    st = STAFF
    state = general_world(st)
    state.units["u3"].region = "r07"            # out of sight
    b = general(state, st)
    assert [d["id"] for d in b.situation["designs"]] == ["ardenia_d1", "ardenia_d2"]
    assert "Their tank" not in b.situation_text()


# ---------------------------------------------------------------------------
# static_text() on every turn
# ---------------------------------------------------------------------------

def test_static_texts_do_not_change_as_designs_are_made_retired_and_seen():
    st = replace(STAFF, adviser_nations=(A, B))
    state = dstate(st, points=(200, 200), designs={},
                   units=[U("u1", A, "r03"), U("u3", B, "r05")])
    for nation_id in (A, B):
        state.nations[nation_id].adviser = Adviser("Which design?", 0, 0)
    turns = [({"design": [TANK12]}, {"design": [FORTRESS]}),
             ({"builds": [{"unit_type": "ardenia_d1", "region": "r01"}]},
              {"builds": [{"unit_type": "valmark_d1", "region": "r06"}]}),
             ({}, {}),
             ({"retire_design": "ardenia_d1"}, {}),
             ({}, {})]
    leaders = {A: set(), B: set()}
    advisers = {A: set(), B: set()}
    beliefs = update_beliefs(None, state, MAP, CALM, st, [])
    record = None
    seen = False
    for raw_a, raw_b in [({}, {})] + turns:
        for nation_id in (A, B):
            leaders[nation_id].add(build_briefing(state, MAP, CALM, st, nation_id, record,
                                                  beliefs=beliefs).static_text())
            advisers[nation_id].add(build_adviser_briefing(state, MAP, CALM, st, nation_id,
                                                           record, beliefs).static_text())
        seen = seen or bool(beliefs[A]["enemy_designs"])
        state, record = play_designs(st, raw_a, raw_b, state)
        assert not [r for r in record["rejections"].values() if r]
        # Bring Valmark's new units to the border, where Ardenia sees them.
        for unit in state.units.values():
            if unit.nation == B and unit.type == "valmark_d1":
                unit.region = "r04"
        beliefs = update_beliefs(beliefs, state, MAP, CALM, st, record["events"])
    assert seen and state.nations[A].designs["ardenia_d1"].retired == 5
    assert all(len(texts) == 1 for texts in list(leaders.values()) + list(advisers.values()))


# ---------------------------------------------------------------------------
# Stage A's briefings with designs off
# ---------------------------------------------------------------------------

# Every briefing of a stage A game (designs off), every seat and turn.
# First recorded with the briefing as stage A left it (301a319, before B2); again
# for the situation wording of contracts 20, every dict and static text unchanged.
STAGEA_TURNS = 16
STAGEA_DIGEST = "046de205f1f8fedd511fb326880b21546363060dd919d182cf84c1ad78b61731"


def stagea_digest(root) -> str:
    """Plays seed 42, aggressor against turtle, every rule on with generals
    and advisers (scripted), collapse and peace on, designs off, and hashes
    for every turn file and nation the leader's, the adviser's and each
    general's briefing (dicts and texts) and ``past_turn_text``."""
    seed = 42
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    ids = tuple(sorted(n.id for n in gm.nations))
    st = Settings(seed=seed, max_turns=STAGEA_TURNS, fog=True, memory=True, economy=True,
                  supply=True, tech=True, navy=True, command=True, command_nations=ids,
                  adviser_nations=ids, collapse=True, peace=True)
    first, second = (n.id for n in gm.nations)
    specs = {first: {"kind": "scripted", "strategy": "aggressor"},
             second: {"kind": "scripted", "strategy": "turtle"}}
    run_dir = create_run(root, "g", gm, CATALOG, st, specs, specs, specs)
    count = max(1, int(CATALOG.rule("command_max_generals")))
    run_game(run_dir, {nid: make_leader(spec, nid, seed) for nid, spec in specs.items()},
             generals={nid: [make_leader(spec, nid, seed) for _ in range(count)]
                       for nid, spec in specs.items()},
             advisers={nid: make_leader(spec, nid, seed) for nid, spec in specs.items()})
    digest = hashlib.sha256()
    for turn in range(STAGEA_TURNS + 1):
        path = run_dir.turn_path(turn)
        if not path.exists():
            break
        data = json.loads(path.read_text(encoding="utf-8"))
        state = GameState.from_dict(data["state"])
        for nid in (first, second):
            seats = [build_briefing(state, gm, CATALOG, st, nid, data["record"],
                                    beliefs=data["beliefs"], workspaces=data.get("workspaces"))]
            if state.nations[nid].adviser is not None:
                seats.append(build_adviser_briefing(state, gm, CATALOG, st, nid,
                                                    data["record"], data["beliefs"]))
            for gid in sorted(state.nations[nid].generals or {}):
                seats.append(build_general_briefing(state, gm, CATALOG, st, nid, gid,
                                                    data["record"], data["beliefs"]))
            parts = [past_turn_text(state, gm, CATALOG, st, nid, data["record"],
                                    data["beliefs"])]
            for seat in seats:
                parts += [json.dumps(seat.static), json.dumps(seat.situation),
                          seat.static_text(), seat.situation_text()]
            for part in parts:
                digest.update(part.encode("utf-8"))
                digest.update(b"\0")
    return digest.hexdigest()


def test_with_designs_off_every_briefing_is_stage_a_s(tmp_path):
    assert stagea_digest(tmp_path) == STAGEA_DIGEST


# ---------------------------------------------------------------------------
# 19.8 the tools
# ---------------------------------------------------------------------------

def session(st: Settings = None) -> ToolSession:
    st = st or settings()
    a, _ = nations()
    return ToolSession(leader(initial_state(game_map(), CATALOG, st), st, a))


@pytest.mark.parametrize("sent, kept", [
    ([dict(TANK12, attack="12", defense=" 1 ", speed="2", max_strength="12")], [TANK12]),
    ([dict(TANK12, attack="12.0")], [TANK12]),
    ([{"name": "X", "base": "tank", "attack": 1, "defense": 1, "speed": 1, "max": "7"}],
     [{"name": "X", "base": "tank", "attack": 1, "defense": 1, "speed": 1, "max": 7}]),
    ([dict(TANK12, attack="1.5")], [dict(TANK12, attack="1.5")]),
    ([dict(TANK12, attack="twelve")], [dict(TANK12, attack="twelve")]),
    ([dict(TANK12, name="12")], [dict(TANK12, name="12")]),
    (json.dumps([dict(TANK12, attack="12")]), [TANK12]),
    (dict(TANK12, defense="1"), TANK12),
    ([dict(TANK12, attack="12"), "x", 3], [TANK12, "x", 3]),
    ([], []),
    (None, None),
    ("none", "none"),
    ("[not json", "[not json"),
    (5, 5),
])
def test_the_tools_recover_the_odd_shapes_of_design(sent, kept):
    original = copy.deepcopy(sent)
    outcome = session().call("submit_orders", {"unit_orders": [], "design": sent})
    assert not outcome.is_error
    assert outcome.orders["design"] == kept
    assert sent == original                   # the value sent is not changed


@pytest.mark.parametrize("sent, kept", [
    (["ardenia_d1"], "ardenia_d1"),
    ('"ardenia_d1"', "ardenia_d1"),
    ('"Assault tank"', "Assault tank"),
    ("ardenia_d1", "ardenia_d1"),
    ("none", "none"),
    (["ardenia_d1", "ardenia_d2"], ["ardenia_d1", "ardenia_d2"]),
    ([], "none"),
    ([1], [1]),
    ("12", "12"),
    (None, None),
    (3, 3),
    ({"id": "ardenia_d1"}, {"id": "ardenia_d1"}),
])
def test_the_tools_recover_the_odd_shapes_of_retire_design(sent, kept):
    outcome = session().call("submit_orders", {"unit_orders": [], "retire_design": sent})
    assert not outcome.is_error
    assert outcome.orders["retire_design"] == kept


def test_without_designs_in_play_the_keys_are_left_as_they_came():
    raw = {"design": [dict(TANK12, attack="12")], "retire_design": ["ardenia_d1"]}
    outcome = session(settings(False)).call("submit_orders", copy.deepcopy(raw))
    assert outcome.orders == raw


def test_a_swallowed_orders_object_still_has_its_designs_recovered():
    outcome = session().call(
        "submit_orders",
        {"unit_orders": '[], "design": [{"name": "Assault tank", "base": "tank", '
                        '"attack": "12", "defense": 1, "speed": 2, "max_strength": 12}], '
                        '"retire_design": ["ardenia_d2"]}'})
    assert outcome.orders == {"unit_orders": [], "design": [TANK12],
                              "retire_design": "ardenia_d2"}


def test_recovered_orders_pass_validation():
    st = settings()
    a, _ = nations()
    state = initial_state(game_map(), CATALOG, st)
    state.nations[a].production_points = 100
    outcome = ToolSession(leader(state, st, a)).call(
        "submit_orders", {"design": json.dumps([dict(TANK12, attack="12")]),
                          "retire_design": '"none"'})
    valid, rejected = validate_orders(state, game_map(), CATALOG, st, a, outcome.orders)
    assert rejected == [] and valid.design is not None and valid.design.attack == 12
