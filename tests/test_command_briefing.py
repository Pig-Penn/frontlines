"""Part A2 of phase 6 stage A: the leader's and the generals' briefings
(docs/contracts.md 17.8 and 17.9), on the small hand-built world of
``command_world``."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import replace

import pytest

from frontlines.briefing import (
    COMMAND_OWN_EVENTS,
    COMMAND_RULES,
    GENERAL_STATIC_DROPPED,
    Briefing,
    build_briefing,
    build_general_briefing,
    past_turn_text,
)
from frontlines.command import area
from frontlines.model import COMMAND_RULE_DEFAULTS
from frontlines.orders import GENERAL_ORDERS_JSON_SCHEMA, schema_for

from command_world import A, B, CALM, FREE, G, MAP, OFF, ONLY_A, PAID, U, world

FOG = replace(PAID, fog=True)
GENERAL_KEYS = ["turn", "date", "max_turns", "turns_left", "status", "outcome", "fog",
                "general", "area", "named", "owners", "visible", "my_units", "other_units",
                "enemy_units", "last_seen", "front", "last_turn"]


def staffed(turn=6, points=(20, 20), settings=PAID):
    """Ardenia's Voss (g1, since turn 3, directive of turn 5) has u3 and u7 in
    r02 and u11 in r03; Kern (g2, appointed on turn 6) has u6 in r01; u1 in
    r01 and u2 in r03 are the leader's own. Valmark has a staff but no
    general, and units in r04, r05 and r07."""
    units = [U("u1", A, "r01"), U("u2", A, "r03", move="r04"), U("u3", A, "r02", "g1"),
             U("u7", A, "r02", "g1"), U("u11", A, "r03", "g1", move="r04"),
             U("u6", A, "r01", "g2"),
             U("u20", B, "r04"), U("u21", B, "r05"), U("u22", B, "r07")]
    return world(units, points=points, settings=settings, turn=turn, generals={
        A: {"g1": G("Voss", "Take r04, then hold it.", appointed=3, directive_turn=5),
            "g2": G("Kern", appointed=6)}})


def record(events=(), generals=None, rejections=None):
    """A last record: ``generals`` is Ardenia's entries by id."""
    return {"events": list(events), "rejections": rejections or {A: [], B: []},
            "leaders": {A: {"commentary": None, "missed_deadline": False, "miss_reason": None},
                        B: {"commentary": None, "missed_deadline": False, "miss_reason": None}},
            "generals": {A: generals or {}, B: {}}}


def entry(report="", units=(), rejections=(), missed=False, reason=None):
    return {"name": "Voss", "kind": "scripted", "model": None, "units": list(units),
            "orders": None, "report": report, "rejections": list(rejections),
            "missed_deadline": missed, "miss_reason": reason, "latency_s": 0.0,
            "usage": {}, "cost_usd": 0.0}


VOSS_LAST = entry("Holding r03.", ["u3", "u7", "u11"],
                  [{"order": {"unit_orders": [{"unit_ids": ["u9"]}]},
                    "reason": "u9 is not one of your units"}])


def leader(state, settings=PAID, nation=A, last=None, catalog=CALM):
    return build_briefing(state, MAP, catalog, settings, nation, last)


def general(state, gid="g1", settings=PAID, last=None, catalog=CALM):
    return build_general_briefing(state, MAP, catalog, settings, A, gid, last)


def part(text: str, head: str) -> list[str]:
    """The lines of the text's part that starts with the line ``head``."""
    rest = text.split("\n" + head.rstrip("\n"))[1]
    return rest.split("\n\n")[0].rstrip("\n").split("\n")[1:]


# ---------------------------------------------------------------------------
# Command off, and a nation without a staff
# ---------------------------------------------------------------------------

def test_a_leader_briefing_is_a_leader_s():
    b = leader(staffed())
    assert (b.role, b.general_id) == ("leader", None)
    assert Briefing(A, 1, {}, {}).role == "leader"
    assert "role" not in b.static


def test_a_nation_without_a_staff_reads_as_command_off():
    """17.9: its texts are those of a game with command off; its dicts differ
    only in static["rules"], which hold the five rules."""
    units = [U("u1", A, "r01", "g1"), U("u2", B, "r05"), U("u3", B, "r06", move="r04")]
    with_staff = world(units, settings=ONLY_A, turn=2, generals={A: {"g1": G("Voss")}})
    off = world([replace(u, general=None) for u in units], settings=OFF, turn=2)
    for fog in (False, True):
        on_b = leader(with_staff, replace(ONLY_A, fog=fog), B)
        off_b = leader(off, replace(OFF, fog=fog), B)
        assert on_b.static_text() == off_b.static_text()
        assert on_b.situation_text() == off_b.situation_text()
        assert on_b.situation == off_b.situation
        rules = dict(on_b.static["rules"])
        assert {key: rules.pop(key) for key in COMMAND_RULES} == COMMAND_RULE_DEFAULTS
        assert {**on_b.static, "rules": rules} == off_b.static


def test_command_rules_are_in_the_static_only_with_command_on():
    assert set(COMMAND_RULES) <= set(leader(staffed()).static["rules"])
    off = world([U("u1", A, "r01")], settings=OFF)
    assert not set(COMMAND_RULES) & set(leader(off, OFF).static["rules"])
    # Defaults are filled in when the run's catalog has none of them.
    bare = copy.deepcopy(CALM)
    for key in COMMAND_RULES:
        bare.rules.pop(key)
    assert {k: leader(staffed(), catalog=bare).static["rules"][k]
            for k in COMMAND_RULES} == COMMAND_RULE_DEFAULTS


# ---------------------------------------------------------------------------
# The leader's static
# ---------------------------------------------------------------------------

def test_the_static_command_key_says_what_a_general_costs():
    assert leader(staffed()).static["command"] == {"upkeep": 4}
    assert leader(staffed(settings=FREE), FREE).static["command"] == {"upkeep": 0}
    assert list(leader(staffed()).static)[-1] == "command"


def test_the_command_part_follows_bad_orders():
    text = leader(staffed(), FOG).static_text()
    assert text.index("\nBAD ORDERS\n") < text.index("\nCOMMAND\n") < text.index(
        "\nFOG OF WAR") < text.index("\nUNIT TYPES")
    command = part(text, "COMMAND\n")
    assert command[0].startswith("- You may have up to 3 generals.")
    assert "within 2 steps of his units" in command[0]
    assert "up to 300 characters" in command[1]
    assert command[-1].startswith("- Upkeep: 4 points a turn per general, taken before builds.")
    free = part(leader(staffed(settings=FREE), FREE).static_text(), "COMMAND\n")
    assert free == command[:-1]


def test_the_command_part_takes_its_numbers_from_the_catalog():
    catalog = copy.deepcopy(CALM)
    catalog.rules.update(command_max_generals=5, general_upkeep=7, general_view_steps=1,
                         directive_max_chars=120)
    command = part(leader(staffed(points=(70, 20)), catalog=catalog).static_text(),
                   "COMMAND\n")
    assert "up to 5 generals" in command[0] and "within 1 step of his" in command[0]
    assert "up to 120 characters" in command[1]
    assert command[-1].startswith("- Upkeep: 7 points a turn")


@pytest.mark.parametrize("fog", [False, True])
def test_the_orders_example_has_the_keys_of_the_schema(fog):
    b = leader(staffed(settings=replace(PAID, fog=fog)), replace(PAID, fog=fog))
    text = b.static_text().split("\nORDERS FORMAT\n")[1]
    example = json.loads(text[text.index("{"):text.index("}\n- ") + 1])
    assert list(example) == schema_for(b.static)["required"]
    assert "exactly these " + {False: "four", True: "six"}[fog] + " keys" in text
    item = example["command"][0]
    assert set(item) == {"general", "action", "unit_ids", "directive"}
    assert "- command: see COMMAND; items apply in order. [] changes nothing." in text


def test_the_leader_static_text_is_the_same_on_every_turn():
    texts = {leader(staffed(turn=t, points=(p, 20))).static_text()
             for t, p in ((0, 20), (6, 3), (11, 50))}
    texts.add(leader(world([U("u1", A, "r01")], turn=2)).static_text())
    assert len(texts) == 1


# ---------------------------------------------------------------------------
# The leader's situation
# ---------------------------------------------------------------------------

def test_the_leader_situation_dicts():
    sit = leader(staffed(), last=record(generals={"g1": VOSS_LAST})).situation
    assert sit["command"] == {"max": 3, "upkeep": 4, "due": 8}
    assert {u["id"]: u.get("general") for u in sit["my_units"]} == {
        "u1": None, "u2": None, "u3": "g1", "u6": "g2", "u7": "g1", "u11": "g1"}
    assert sit["generals"] == [
        {"id": "g1", "name": "Voss", "appointed_turn": 3,
         "directive": "Take r04, then hold it.", "directive_turn": 5,
         "units": ["u3", "u7", "u11"], "strength": 30.0, "regions": ["r02", "r03"],
         "called": True,
         "last": {"report": "Holding r03.", "missed_deadline": False, "miss_reason": None,
                  "rejections": VOSS_LAST["rejections"]}},
        {"id": "g2", "name": "Kern", "appointed_turn": 6, "directive": "Hold.",
         "directive_turn": 6, "units": ["u6"], "strength": 10.0, "regions": ["r01"],
         "called": True, "last": None}]
    assert list(sit)[-2:] == ["command", "generals"]


def test_your_generals_lines():
    text = leader(staffed(), last=record(generals={"g1": VOSS_LAST})).situation_text()
    assert part(text, "YOUR GENERALS") == [
        "g1 Voss (since turn 3): 3 units [30.0] r02: u3 u7; r03: u11",
        '  directive (turn 5): "Take r04, then hold it."',
        '  report: "Holding r03."',
        "  1 of his orders were rejected",
        "g2 Kern (since turn 6): 1 unit [10.0] r01: u6",
        '  directive (turn 6): "Hold."',
        "  report: none (appointed last turn)"]
    assert ("\nYOUR GENERALS (2 of 3; 4 points each a turn, 8 taken this turn before your "
            "builds)\n") in text
    assert text.index("\nFRONT") < text.index("\nYOUR GENERALS") < text.index("\nYOUR UNITS")


def test_your_generals_header_when_free_and_when_there_are_none():
    free = leader(staffed(settings=FREE), FREE).situation_text()
    assert "\nYOUR GENERALS (2 of 3)\ng1 Voss" in free
    none = leader(world([U("u1", A, "r01")], turn=1)).situation_text()
    assert ("\nYOUR GENERALS (0 of 3; 4 points each a turn, 0 taken this turn before your "
            "builds)\nnone\n") in none


def test_a_general_who_is_not_paid_and_reports_that_are_missing():
    """4 points pay only g1; g2's first line says he is not paid."""
    last = record(generals={"g1": entry(missed=True, reason="timeout"),
                            "g2": entry(missed=True, reason="unpaid")})
    lines = part(leader(staffed(points=(4, 20)), last=last).situation_text(), "YOUR GENERALS")
    assert lines[0] == "g1 Voss (since turn 3): 3 units [30.0] r02: u3 u7; r03: u11"
    assert lines[2] == "  report: none (missed last turn: timeout)"
    assert lines[3] == ("g2 Kern (since turn 6): 1 unit [10.0] r01: u6; NOT PAID this turn, "
                        "his units keep their orders")
    assert lines[5] == "  report: none (not paid last turn)"
    assert "4 taken this turn" in leader(staffed(points=(4, 20))).situation_text()
    answered = record(generals={"g1": entry(), "g2": entry()})
    assert part(leader(staffed(), last=answered).situation_text(),
                "YOUR GENERALS")[2] == "  report: none"


def test_report_and_directive_are_json_strings():
    state = staffed()
    state.nations[A].generals["g1"].directive = 'Say "hold" now'
    lines = part(leader(state, last=record(generals={"g1": entry("a\\b")})).situation_text(),
                 "YOUR GENERALS")
    assert lines[1] == '  directive (turn 5): "Say \\"hold\\"\\u2028now"'
    assert lines[2] == '  report: "a\\\\b"'


def test_your_units_lists_only_the_leader_s_own():
    text = leader(staffed()).situation_text()
    assert part(text, "YOUR UNITS under your own command (id type region strength/max order)") \
        == ["u1 infantry r01 10.0/10 hold", "u2 infantry r03 10.0/10 move r04"]
    # FRONT still names every unit of the nation in a front region.
    assert "r03 Corvel: u2 u11 [20.0]" in text
    everyone = world([U("u1", A, "r01", "g1")], turn=1, generals={A: {"g1": G("Voss")}})
    assert part(leader(everyone).situation_text(),
                "YOUR UNITS under your own command (id type region strength/max order)") \
        == ["none"]


def test_the_enemy_learns_nothing_of_a_staff():
    """17.8: not the generals, not who commands which unit, no command event,
    fog on or off."""
    events = [{"type": "command_upkeep", "nation": A, "generals": ["g1"], "cost": 4},
              {"type": "general_appointed", "nation": A, "general": "g2", "name": "Kern",
               "units": ["u6"], "directive": "Hold."},
              {"type": "general_retired", "nation": A, "general": "g3", "name": "Ost"}]
    for settings in (PAID, FOG):
        b = leader(staffed(settings=settings), settings, B, last=record(events))
        assert b.situation["generals"] == []
        assert not any("general" in u for u in b.situation["enemy_units"])
        assert b.situation["last_turn"]["events"] == []
        assert "Voss" not in b.situation_text() + json.dumps(b.situation)
        assert "Kern" not in b.situation_text() + json.dumps(b.situation)


# ---------------------------------------------------------------------------
# The leader's last turn
# ---------------------------------------------------------------------------

COMMAND_EVENTS_OF_A = [
    {"type": "command_upkeep", "nation": A, "generals": ["g1", "g2"], "cost": 8},
    {"type": "general_unpaid", "nation": A, "general": "g4"},
    {"type": "overruled", "nation": A, "general": "g1", "units": ["u3"]},
    {"type": "general_appointed", "nation": A, "general": "g2", "name": "Kern",
     "units": ["u6"], "directive": "Hold."},
    {"type": "general_assigned", "nation": A, "general": "g1", "units": ["u11"]},
    {"type": "directive_set", "nation": A, "general": "g1",
     "directive": "Take r04, then hold it."},
    {"type": "general_dismissed", "nation": A, "general": "g3", "name": "Ost",
     "units": ["u1"]},
    {"type": "general_retired", "nation": A, "general": "g5", "name": "Lund"},
]


@pytest.mark.parametrize("settings", [PAID, FOG])
def test_the_leader_is_shown_its_own_command_events(settings):
    b = leader(staffed(settings=settings), settings, last=record(COMMAND_EVENTS_OF_A))
    shown = b.situation["last_turn"]["events"]
    assert [e["type"] for e in shown] == list(COMMAND_OWN_EVENTS)
    lines = part(b.situation_text(), "LAST TURN (turn 6)")
    assert lines[lines.index("Events:") + 1:] == [
        "- Your generals g1 g2 cost 8 points of upkeep.",
        "- g4 was not paid: he was not asked and his units kept their orders.",
        "- You appointed g2 Kern, with u6.",
        "- You dismissed g3 Ost; u1 came back to you.",
        "- g5 Lund retired: he had no units left."]


def test_past_turn_text_shows_the_same_command_lines():
    text = past_turn_text(staffed(), MAP, CALM, PAID, A, record(COMMAND_EVENTS_OF_A))
    assert "- You appointed g2 Kern, with u6.\n" in text
    assert "directive" not in text and "overruled" not in text


def test_command_rejections_appear_with_the_others():
    rejected = [{"order": {"command": [{"general": "g9", "action": "dismiss"}]},
                 "reason": "you have no general g9"}]
    b = leader(staffed(), last=record(rejections={A: rejected, B: []}))
    assert b.situation["last_turn"]["rejections"] == rejected
    assert '- {"command": [{"general": "g9", "action": "dismiss"}]}: you have no general g9' \
        in b.situation_text()


# ---------------------------------------------------------------------------
# A general's briefing: who may have one
# ---------------------------------------------------------------------------

def test_no_briefing_for_a_general_the_nation_does_not_have():
    with pytest.raises(ValueError):
        general(staffed(), "g7")
    with pytest.raises(ValueError):
        build_general_briefing(staffed(), MAP, CALM, PAID, B, "g1", None)
    off = world([U("u1", A, "r01")], settings=OFF)
    with pytest.raises(ValueError):
        build_general_briefing(off, MAP, CALM, OFF, A, "g1", None)


def test_a_general_s_briefing_fields():
    b = general(staffed())
    assert (b.nation_id, b.turn, b.role, b.general_id) == (A, 7, "general", "g1")
    assert b.documents == {} and b.history is None


# ---------------------------------------------------------------------------
# A general's static
# ---------------------------------------------------------------------------

def test_a_general_s_static_dict_is_his_leader_s_cut():
    for settings in (PAID, FOG, replace(PAID, memory=True)):
        lead = leader(staffed(settings=settings), settings).static
        static = general(staffed(settings=settings), settings=settings).static
        assert static["role"] == "general" and static["memory"] is False
        assert not set(GENERAL_STATIC_DROPPED) & set(static)
        assert {k: v for k, v in static.items() if k not in ("role", "memory")} == {
            k: v for k, v in lead.items() if k not in GENERAL_STATIC_DROPPED + ("memory",)}
        assert schema_for(static) is GENERAL_ORDERS_JSON_SCHEMA


def test_a_general_s_static_text_is_the_same_for_every_general_on_every_turn():
    texts = {general(staffed(turn=t), gid).static_text()
             for t in (3, 6, 12) for gid in ("g1", "g2")}
    assert len(texts) == 1


def test_a_general_s_static_text_parts():
    text = general(staffed(settings=FOG), settings=FOG).static_text()
    heads = [line for line in text.split("\n") if line and line == line.upper()
             and not line.startswith(("-", "{", " "))]
    assert heads == ["FRONTLINES: STANDING BRIEFING FOR A GENERAL OF ARDENIA", "GOAL",
                     "HOW A TURN IS RESOLVED", "ORDERS ARE STANDING", "MOVEMENT", "COMBAT",
                     "RECOVERY", "BAD ORDERS", "YOUR COMMAND", "FOG OF WAR", "TERRAIN",
                     "ORDERS FORMAT"]
    assert "\nUNIT TYPES (strength" in text and "\nMAP: 8 regions." in text
    lead = leader(staffed(settings=FOG), FOG).static_text()
    for name in ("GOAL", "ORDERS ARE STANDING", "MOVEMENT", "COMBAT", "RECOVERY"):
        assert part(text, name + "\n") == part(lead, name + "\n"), name
    # The coordinator's call on budget 3: movement, combat and recovery only.
    assert part(text, "HOW A TURN IS RESOLVED\n") == [
        "All orders are sent at the same time; the enemy's are not seen. Then units move and "
        "fight, then recover; the victory check comes last."]
    assert part(text, "FOG OF WAR\n") == [part(lead, "FOG OF WAR, RECON AND MESSAGES")[i]
                                          for i in (0, 3)]
    # The whole map, the word "borders" in the heading only, as with navy in play,
    # and without production (the coordinator's call on budget 3).
    assert part(text, "MAP: 8 regions") == [
        re.sub(r", prod [0-9.]+", "", line.replace("; borders ", "; "))
        for line in part(lead, "MAP: 8 regions")]
    assert "terrain, capacity, city or capital" in text
    command = part(text, "YOUR COMMAND\n")
    assert "within 2 steps of your units" in command[2]
    assert "up to 300 characters" in command[3]
    assert "cost" not in part(text, "UNIT TYPES")[0]
    assert part(text, "UNIT TYPES")[0] == ("type attack defense speed sight max attack by "
                                           "terrain")
    assert "\nREPORT" not in text and "submit_orders" not in text
    assert "recon" not in part(text, "FOG OF WAR\n")[0].split("those")[0]
    format_ = text.split("\nORDERS FORMAT\n")[1]
    example = json.loads(format_[format_.index("{"):format_.index("}\n- ") + 1])
    assert list(example) == GENERAL_ORDERS_JSON_SCHEMA["required"]
    plain = general(staffed()).static_text()
    assert "FOG OF WAR" not in plain and "sight" not in part(plain, "UNIT TYPES")[0]


def test_a_general_s_static_leaves_out_what_he_cannot_use():
    from naval_world import FULL, MAP as NAVAL_MAP, NAVY, U as NU, world as naval_world
    settings = replace(NAVY, memory=True, command=True, command_nations=("ardenia", "valmark"),
                       command_paid=("ardenia", "valmark"))
    state = naval_world(turn=2, units=[NU("u3", "ardenia", "infantry", "r02")])
    state.nations["ardenia"].generals = {"g1": G("Voss")}
    state.nations["valmark"].generals = {}
    state.units["u3"].general = "g1"
    b = build_general_briefing(state, NAVAL_MAP, FULL, settings, "ardenia", "g1", None)
    lead = build_briefing(state, NAVAL_MAP, FULL, settings, "ardenia", None)
    text = b.static_text()
    for name in ("BUILDING AND INCOME", "MEMORY", "BUILDINGS", "RESEARCH", "SEA ZONES",
                 "Ships (speed"):
        assert "\n" + name not in text, name
    # The leader's rail line moves into MOVEMENT, its cut-off line into RECOVERY.
    rail = next(line for line in lead.static_text().split("\n") if line.startswith("- Rail:"))
    cut = next(line for line in lead.static_text().split("\n")
               if line.startswith("- Cut off (!)"))
    assert part(text, "MOVEMENT\n")[-1] == rail
    assert part(text, "RECOVERY\n")[-1] == cut
    for type_id in FULL.ships:
        assert type_id not in text
    # His MAP has no production, men or deposits (the coordinator's call on budget 3).
    map_lines = text.split("\nMAP: ")[1].split("\n\n")[0].split("\n")
    assert "prod " in lead.static_text() and "Men a turn" in lead.static_text()
    assert not any(word in line for line in map_lines
                   for word in ("prod ", "men ", "Men a turn", "oil", "steel"))


# ---------------------------------------------------------------------------
# A general's situation
# ---------------------------------------------------------------------------

def test_a_general_s_situation_dict():
    state = staffed()
    sit = general(state).situation
    assert list(sit) == GENERAL_KEYS
    assert sit["general"] == {"id": "g1", "name": "Voss", "appointed_turn": 3,
                              "directive": "Take r04, then hold it.", "directive_turn": 5}
    assert sit["area"] == area(state, MAP, CALM, A, "g1") == [
        "r01", "r02", "r03", "r04", "r05", "r08"]
    assert sit["named"] == ["r04"]
    assert sit["visible"] == sit["area"]                      # fog off
    whole = leader(state).situation
    assert sit["owners"] == whole["owners"]
    assert sit["my_units"] == [u for u in whole["my_units"] if u.get("general") == "g1"]
    assert sit["other_units"] == [
        {"id": "u1", "type": "infantry", "region": "r01", "strength": 10.0,
         "max_strength": 10, "general": None},
        {"id": "u2", "type": "infantry", "region": "r03", "strength": 10.0,
         "max_strength": 10, "general": None},
        {"id": "u6", "type": "infantry", "region": "r01", "strength": 10.0,
         "max_strength": 10, "general": "g2"}]
    assert [u["id"] for u in sit["enemy_units"]] == ["u20", "u21"]   # not u22 in r07
    assert sit["front"] == whole["front"]
    assert sit["last_seen"] == [] and sit["last_turn"]["called"] is False


def test_the_area_is_cut_from_what_the_nation_sees():
    state = staffed(settings=FOG)
    sit = general(state, settings=FOG).situation
    whole = leader(state, FOG).situation
    assert set(sit["visible"]) == set(whole["visible"]) & set(sit["area"])
    assert sit["enemy_units"] == [u for u in whole["enemy_units"] if u["region"] in sit["area"]]


def test_a_general_with_a_far_away_directive_sees_around_what_it_names():
    state = staffed()
    state.nations[A].generals["g2"].directive = "Watch Dunia."
    assert general(state, "g2").situation["area"] == [
        "r01", "r02", "r03", "r05", "r07", "r08"]
    assert general(state, "g2").situation["named"] == ["r07"]


def test_economy_and_supply_keys():
    from naval_world import FULL, MAP as NAVAL_MAP, NAVY, U as NU, world as naval_world
    settings = replace(NAVY, command=True, command_nations=("ardenia", "valmark"))
    state = naval_world(turn=2, units=[NU("u3", "ardenia", "infantry", "r02")])
    state.nations["ardenia"].generals = {"g1": G("Voss")}
    state.nations["valmark"].generals = {}
    state.units["u3"].general = "g1"
    b = build_general_briefing(state, NAVAL_MAP, FULL, settings, "ardenia", "g1", None)
    lead = build_briefing(state, NAVAL_MAP, FULL, settings, "ardenia", None)
    keys = list(b.situation)
    assert keys == GENERAL_KEYS[:11] + ["cut_off"] + GENERAL_KEYS[11:17] + ["buildings",
                                                                             "last_turn"]
    assert b.situation["cut_off"] == lead.situation["cut_off"]
    assert b.situation["buildings"] == {rid: kinds for rid, kinds in
                                        lead.situation["buildings"].items()
                                        if rid in b.situation["area"]}
    for name in ("my_ships", "nations", "tech", "documents", "build_queue", "messages"):
        assert name not in b.situation


# ---------------------------------------------------------------------------
# A general's last turn
# ---------------------------------------------------------------------------

def battle(region, attacker_units, defender_units, attacker=B, defender=A, origins=("r05",)):
    return {"type": "battle", "kind": "assault", "region": region, "tick": 1,
            "attacker": attacker, "defender": defender, "origins": list(origins),
            "attacker_units": list(attacker_units), "defender_units": list(defender_units),
            "rounds": 2, "result": "defender_held", "winner": defender,
            "losses": {attacker: {"strength_lost": 3.0, "destroyed": []},
                       defender: {"strength_lost": 1.0, "destroyed": []}}}


def test_a_general_s_last_turn():
    events = [
        {"type": "general_unpaid", "nation": A, "general": "g2"},
        {"type": "overruled", "nation": A, "general": "g1", "units": ["u7", "u3"]},
        {"type": "general_assigned", "nation": A, "general": "g1", "units": ["u11"]},
        {"type": "general_assigned", "nation": A, "general": None, "units": ["u9"]},
        {"type": "directive_set", "nation": A, "general": "g1", "directive": "Take r04."},
        {"type": "directive_set", "nation": A, "general": "g2", "directive": "Hold."},
        battle("r04", ["u20"], ["u11"]),                      # in his area
        battle("r06", ["u40"], ["u41"], attacker=A, defender=B, origins=("r05",)),
        {"type": "unit_built", "nation": B, "unit": "u42", "unit_type": "infantry",
         "region": "r07"},                                    # outside it
        {"type": "unit_destroyed", "nation": A, "unit": "u9", "unit_type": "infantry",
         "region": "r07", "cause": "bombing"},               # a unit he had
        {"type": "general_unpaid", "nation": A, "general": "g1"},
        {"type": "overruled", "nation": B, "general": "g1", "units": ["u20"]},
    ]
    last = record(events, generals={"g1": entry("Holding r03.", ["u3", "u7", "u9"],
                                                VOSS_LAST["rejections"])})
    sit = general(staffed(), last=last).situation["last_turn"]
    assert sit["turn"] == 6 and sit["called"] is True
    assert sit["report"] == "Holding r03."
    assert (sit["missed_deadline"], sit["miss_reason"]) == (False, None)
    assert sit["rejections"] == VOSS_LAST["rejections"]
    assert sit["overruled"] == ["u3", "u7"]
    assert [e["type"] for e in sit["events"]] == [
        "general_assigned", "general_assigned", "directive_set", "battle", "battle",
        "unit_destroyed", "general_unpaid"]
    text = general(staffed(), last=last).situation_text()
    lines = part(text, "LAST TURN (turn 6)")
    assert lines[0] == "Overruled by your leader: u3 u7"
    assert lines[1] == "Your rejected orders:"
    assert lines[lines.index("Events near you:") + 1:lines.index("Events near you:") + 4] == [
        "- Your leader gave you u11.", "- Your leader took u9 back.",
        "- Your leader gave you a new directive (see YOUR COMMAND)."]
    assert ("- Your nation could not pay you: you were not asked and your units kept their "
            "orders.") in lines
    assert "Your report last turn: \"Holding r03.\"" in text


@pytest.mark.parametrize("entry_, called, line", [
    (None, False, "You were not asked last turn: you were appointed during it."),
    (entry(missed=True, reason="unpaid"), False,
     "You were not asked last turn: your nation could not pay you."),
    (entry(missed=True, reason="timeout"), True,
     "Your orders did not arrive (timeout): your units kept their orders."),
])
def test_a_general_who_was_not_asked_or_missed(entry_, called, line):
    last = record(generals={} if entry_ is None else {"g1": entry_})
    b = general(staffed(), last=last)
    got = b.situation["last_turn"]
    assert got["called"] is called and got["report"] is None
    if entry_ is None:
        assert (got["missed_deadline"], got["miss_reason"], got["rejections"]) == (
            False, None, [])
    assert part(b.situation_text(), "LAST TURN (turn 6)")[0] == line
    assert "Your report last turn: none" in b.situation_text()


# ---------------------------------------------------------------------------
# A general's situation text
# ---------------------------------------------------------------------------

def test_a_general_s_situation_text():
    state = staffed(settings=FOG)
    text = general(state, settings=FOG).situation_text()
    assert text.startswith("TURN 7 OF 60 (1918-01). 54 turns left including this one.\n\n"
                           "YOUR COMMAND\nGeneral Voss (g1) of Ardenia, appointed turn 3, "
                           "3 units.\nDirective from your leader (turn 5): \"Take r04, then "
                           "hold it.\"\nYour report last turn: none\n\nREGIONS NEAR YOU\n"
                           "Yours (4): r01 r02 r03 r08\nEnemy (2): r04 r05\n\nFRONT")
    assert part(text, "YOUR UNITS (id type region strength/max order)") == [
        "u3 infantry r02 10.0/10 hold", "u7 infantry r02 10.0/10 hold",
        "u11 infantry r03 10.0/10 move r04",
        "Other units of your nation here, not yours to order: r01: u1 u6; r03: u2"]
    assert part(text, "ENEMY UNITS SEEN NOW (id type region strength/max)") == [
        "u20 infantry r04 10.0/10"]
    assert "\nENEMY UNITS LAST SEEN: none\n" in text
    for heading in ("NATIONS", "YOUR BUILD QUEUE", "RECON REPORT", "MESSAGES", "SEA\n",
                    "YOUR GENERALS"):
        assert "\n" + heading not in text
    alone = staffed()
    alone.units["u1"].region = alone.units["u2"].region = alone.units["u6"].region = "r06"
    assert "Other units" not in general(alone).situation_text()


def test_a_general_s_first_turn():
    state = staffed(turn=0)
    text = general(state).situation_text()
    assert text.endswith("\n\nLAST TURN: none, this is the first turn.\n")
    assert "ENEMY UNITS (id type region strength/max)" in text
