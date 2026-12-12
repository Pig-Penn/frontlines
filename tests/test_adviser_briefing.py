"""Part B2 of phase 6 stage B: the leader's briefing with an adviser seat and
the adviser's own (docs/contracts.md 17.24 and 17.25), on the small
hand-built world of ``command_world``."""

from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest

from frontlines.briefing import (
    ADVISER_RULES,
    COMMAND_RULES,
    build_adviser_briefing,
    build_briefing,
    build_general_briefing,
    past_turn_text,
)
from frontlines.command import clean_quoted
from frontlines.engine.resolve import resolve_turn
from frontlines.fog import update_beliefs
from frontlines.model import ADVISER_RULE_DEFAULTS, Adviser, Settings
from frontlines.orders import ADVISER_JSON_SCHEMA, schema_for, validate_orders

from command_world import A, B, CALM, G, MAP, U, world

QUESTION = "Where is the enemy weakest?"
PAPER = "Weak at r04: one division seen, none dug in. r03 can spare u2."
ADVISER_EVENTS = ("adviser_upkeep", "adviser_unpaid", "adviser_appointed", "question_set",
                  "adviser_dismissed")

# Ardenia has an adviser seat; Valmark has a staff and no seat.
STAGE_A = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B))
PAID = replace(STAGE_A, adviser_nations=(A,), adviser_paid=(A,))
FREE = replace(PAID, adviser_paid=())
FREE_ALL = replace(FREE, command_paid=())            # free generals and a free adviser
ADVISER_ONLY_PAYS = replace(PAID, command_paid=())   # free generals, a paying adviser
BOTH_SEATS = replace(PAID, adviser_nations=(A, B), adviser_paid=(A, B))


def staffed(turn=6, points=(20, 20), settings=PAID, adviser=(QUESTION, 3, 5)):
    """Ardenia's Voss (g1, since turn 3) has u3 and u7 in r02; u1 in r01 and u2
    in r03 are the leader's own; it has an adviser (question, appointed turn,
    question turn) unless ``adviser`` is None. Valmark has a staff, no
    general and no adviser, and units in r04, r05 and r07."""
    units = [U("u1", A, "r01"), U("u2", A, "r03", move="r04"), U("u3", A, "r02", "g1"),
             U("u7", A, "r02", "g1"),
             U("u20", B, "r04"), U("u21", B, "r05"), U("u22", B, "r07")]
    state = world(units, points=points, settings=settings, turn=turn, generals={
        A: {"g1": G("Voss", "Take r04, then hold it.", appointed=3, directive_turn=5)}})
    if adviser is not None:
        state.nations[A].adviser = Adviser(*adviser)
    return state


def paper_entry(paper=PAPER, question=QUESTION, rejections=(), missed=False, reason=None):
    """A nation's entry in ``record.advisers`` (17.26)."""
    return {"kind": "scripted", "model": None, "question": question,
            "reply": None if missed else {"paper": paper}, "paper": paper,
            "rejections": list(rejections), "missed_deadline": missed,
            "miss_reason": reason, "latency_s": 0.0, "usage": {}, "cost_usd": 0.0}


def record(entry=None, events=(), advisers=True, rejections=None):
    """A last record; ``entry`` is Ardenia's ``advisers`` entry. Without
    ``advisers`` it is a stage A record (no such key)."""
    rec = {"events": list(events), "rejections": rejections or {A: [], B: []},
           "leaders": {A: {"commentary": None, "missed_deadline": False, "miss_reason": None},
                       B: {"commentary": None, "missed_deadline": False, "miss_reason": None}},
           "generals": {A: {}, B: {}}}
    if advisers:
        rec["advisers"] = {A: entry, B: None}
    return rec


def leader(state, settings=PAID, nation=A, last=None, workspaces=None):
    return build_briefing(state, MAP, CALM, settings, nation, last, workspaces=workspaces)


def adviser(state, settings=PAID, last=None):
    return build_adviser_briefing(state, MAP, CALM, settings, A, last)


def part(text: str, head: str) -> list[str]:
    """The lines of the text's part that starts with the line ``head``,
    the heading included."""
    rest = text.split("\n" + head)[1]
    return (head + rest).split("\n\n")[0].rstrip("\n").split("\n")


def section(text: str) -> list[str]:
    """The YOUR ADVISER part of a leader's situation text."""
    return part(text, "YOUR ADVISER")


def adviser_events():
    return [{"type": "adviser_upkeep", "nation": A, "cost": 4},
            {"type": "adviser_unpaid", "nation": A},
            {"type": "adviser_appointed", "nation": A, "question": QUESTION},
            {"type": "question_set", "nation": A, "question": "Is r05 held?"},
            {"type": "adviser_dismissed", "nation": A}]


# ---------------------------------------------------------------------------
# The leader's static (17.25)
# ---------------------------------------------------------------------------

def test_the_static_dict_of_a_nation_with_the_seat():
    static = leader(staffed()).static
    assert static["adviser"] == {"upkeep": 4}
    assert {key: static["rules"][key] for key in ADVISER_RULES} == ADVISER_RULE_DEFAULTS
    assert leader(staffed(settings=FREE), FREE).static["adviser"] == {"upkeep": 0}
    # Only the nation with the seat has them: Valmark's static is stage A's.
    other = leader(staffed(), nation=B).static
    assert "adviser" not in other and not set(ADVISER_RULES) & set(other["rules"])
    assert other == leader(staffed(adviser=None, settings=STAGE_A), STAGE_A, nation=B).static
    assert "role" not in static


def test_a_catalog_upkeep_rule_reaches_the_static_and_the_bullet():
    catalog = copy.deepcopy(CALM)
    catalog.rules.update(adviser_upkeep=1, paper_max_chars=500, question_max_chars=90)
    b = build_briefing(staffed(), MAP, catalog, PAID, A, None)
    assert b.static["adviser"] == {"upkeep": 1}
    bullet = part(b.static_text(), "COMMAND")[-1]
    assert "(up to 90 characters)" in bullet and "up to 500 characters" in bullet
    assert bullet.endswith(" Upkeep 1 point a turn, after your generals'; unpaid, he is not "
                           "asked.")


def test_the_command_bullet_and_the_orders_example():
    paid, free = leader(staffed()).static_text(), leader(staffed(settings=FREE), FREE).static_text()
    bullet = ('- Adviser (one): action "advise" with your question as directive (up to 160 '
              'characters) appoints him or changes it; action "dismiss" with general null '
              "dismisses him. Each turn he reads this briefing and answers in up to 800 "
              "characters, shown next turn. He gives no orders.")
    assert part(free, "COMMAND")[-1] == bullet
    assert part(paid, "COMMAND")[-1] == (bullet + " Upkeep 4 points a turn, after your "
                                         "generals'; unpaid, he is not asked.")
    # The generals' upkeep line stands before it, unchanged.
    assert part(paid, "COMMAND")[-2].startswith("- Upkeep: 4 points a turn per general")
    example = [line for line in part(paid, "ORDERS FORMAT") if "command" in line
               or '"advise"' in line]
    assert example[:2] == [
        ' "command": [{"general": "Voss", "action": "assign", "unit_ids": ["u2", "u5"], '
        '"directive": "Hold r02."},',
        '  {"general": null, "action": "advise", "unit_ids": [], "directive": '
        '"Where is the enemy weakest?"}],']
    # Nothing else in ORDERS FORMAT changes.
    stage_a = leader(staffed(adviser=None, settings=STAGE_A), STAGE_A).static_text()
    old, new = part(stage_a, "ORDERS FORMAT"), part(paid, "ORDERS FORMAT")
    assert [line for line in new if line not in old] == [example[0][:-1] + ",", example[1]]
    assert len(new) == len(old) + 1
    # The whole text differs from stage A's by the bullet and the example's line only.
    removed = [line for line in stage_a.split("\n") if line not in paid.split("\n")]
    added = [line for line in paid.split("\n") if line not in stage_a.split("\n")]
    assert removed == [example[0][:-1] + "],"]
    assert added == [part(paid, "COMMAND")[-1]] + example[:2]


def test_the_leader_s_static_text_is_the_same_on_every_turn():
    texts = {leader(state).static_text() for state in (
        staffed(), staffed(turn=0, adviser=None), staffed(turn=12, points=(0, 0)),
        staffed(adviser=("Another?", 1, 9)))}
    assert len(texts) == 1


def test_schema_for_reads_the_seat():
    enum = schema_for(leader(staffed()).static)["properties"]["command"]["items"]
    assert enum["properties"]["action"]["enum"] == ["assign", "dismiss", "advise"]
    assert schema_for(adviser(staffed()).static) == ADVISER_JSON_SCHEMA


# ---------------------------------------------------------------------------
# The leader's situation (17.25)
# ---------------------------------------------------------------------------

def test_the_situation_dict():
    sit = leader(staffed(), last=record(paper_entry(question="Is r05 held?"))).situation
    assert sit["adviser"] == {
        "question": QUESTION, "appointed_turn": 3, "question_turn": 5, "called": True,
        "due": 4, "last": {"paper": PAPER, "question": "Is r05 held?",
                           "missed_deadline": False, "miss_reason": None, "rejections": []}}
    # due holds the adviser's share: 4 for Voss, 4 for the adviser.
    assert sit["command"]["due"] == 8
    assert list(sit)[-3:] == ["command", "generals", "adviser"]
    assert leader(staffed(adviser=None)).situation["adviser"] is None
    # The key exists for a nation with the seat only.
    assert "adviser" not in leader(staffed(), nation=B).situation


def test_an_empty_paper_reads_as_null():
    sit = leader(staffed(), last=record(paper_entry(paper=""))).situation
    assert sit["adviser"]["last"]["paper"] is None


def test_the_header_in_each_form():
    last = record(paper_entry())
    assert section(leader(staffed(adviser=None), last=last).situation_text()) == [
        "YOUR ADVISER: none"]
    assert section(leader(staffed(settings=FREE), FREE, last=last).situation_text())[0] == (
        "YOUR ADVISER (since turn 3)")
    assert section(leader(staffed(), last=last).situation_text())[0] == (
        "YOUR ADVISER (since turn 3; 4 points taken this turn before your builds)")
    # 4 points pay Voss; the 3 left cannot pay the adviser.
    poor = leader(staffed(points=(7, 20)), last=last)
    assert section(poor.situation_text())[0] == (
        "YOUR ADVISER (since turn 3; NOT PAID this turn, he writes no paper)")
    assert poor.situation["adviser"]["called"] is False
    assert poor.situation["adviser"]["due"] == 0
    assert poor.situation["command"]["due"] == 4


def test_the_generals_header_prints_their_share_alone():
    text = leader(staffed()).situation_text()
    assert part(text, "YOUR GENERALS")[0] == (
        "YOUR GENERALS (1 of 3; 4 points each a turn, 4 taken this turn before your builds)")
    stage_a = leader(staffed(adviser=None, settings=STAGE_A), STAGE_A).situation_text()
    assert part(text, "YOUR GENERALS") == part(stage_a, "YOUR GENERALS")
    # A paying adviser beside free generals: their header names no points.
    free = leader(staffed(settings=ADVISER_ONLY_PAYS), ADVISER_ONLY_PAYS)
    assert part(free.situation_text(), "YOUR GENERALS")[0] == "YOUR GENERALS (1 of 3)"
    assert free.situation["command"]["due"] == 4
    assert section(free.situation_text())[0] == (
        "YOUR ADVISER (since turn 3; 4 points taken this turn before your builds)")


def test_the_section_stands_between_the_generals_and_the_units():
    text = leader(staffed(), last=record(paper_entry())).situation_text()
    generals = text.index("\nYOUR GENERALS")
    mine = text.index("\nYOUR ADVISER")
    units = text.index("\nYOUR UNITS under your own command")
    assert generals < mine < units
    assert text[mine:units] == ("\nYOUR ADVISER (since turn 3; 4 points taken this turn before "
                                'your builds)\nquestion (turn 5): "Where is the enemy weakest?"'
                                "\npaper: " + json.dumps(PAPER) + "\n")
    assert "\n\nYOUR ADVISER: none\n\nYOUR UNITS" in leader(
        staffed(adviser=None)).situation_text()


def test_the_question_line():
    standing = leader(staffed(), last=record(paper_entry())).situation_text()
    assert section(standing)[1] == 'question (turn 5): "Where is the enemy weakest?"'
    earlier = leader(staffed(), last=record(paper_entry(question="Is r05 held?")))
    assert section(earlier.situation_text())[1] == (
        'question (turn 5; the paper below answers your earlier one): '
        '"Where is the enemy weakest?"')
    # No paper to mark: the plain line.
    for entry in (paper_entry(paper="", question="Is r05 held?"),
                  paper_entry(paper="", question="Is r05 held?", missed=True, reason="timeout")):
        assert section(leader(staffed(), last=record(entry)).situation_text())[1] == (
            'question (turn 5): "Where is the enemy weakest?"')
    # A question with quote marks and a line separator is one JSON string.
    odd_question = 'Is "r05"\u2028held?'
    odd = leader(staffed(adviser=(odd_question, 3, 5)),
                 last=record(paper_entry(question=odd_question)))
    assert section(odd.situation_text())[1] == 'question (turn 5): "Is \\"r05\\"\\u2028held?"'


@pytest.mark.parametrize("entry, line", [
    (paper_entry(), "paper: " + json.dumps(PAPER)),
    (None, "paper: none (appointed last turn)"),
    (paper_entry(paper="", missed=True, reason="unpaid"), "paper: none (not paid last turn)"),
    (paper_entry(paper="", missed=True, reason="timeout"),
     "paper: none (missed last turn: timeout)"),
    (paper_entry(paper="", missed=True, reason="error: boom"),
     "paper: none (missed last turn: error: boom)"),
    (paper_entry(paper=""), "paper: none"),
    # His rejections are not shown to the leader.
    (paper_entry(paper="", rejections=[{"order": {"paper": 3}, "reason": "paper must be a "
                                        "string, got a number; it was ignored"}]),
     "paper: none"),
])
def test_the_paper_line(entry, line):
    lines = section(leader(staffed(), last=record(entry)).situation_text())
    assert lines[2:] == [line]


def test_last_is_null_after_an_appointment():
    """An adviser appointed in the last turn has no paper yet, and his leader
    is told so, even if the record has an entry (it cannot in play)."""
    state = staffed(adviser=(QUESTION, 6, 6))
    for last in (record(None), record(paper_entry())):
        b = leader(state, last=last)
        assert b.situation["adviser"]["last"] is None
        assert section(b.situation_text())[2] == "paper: none (appointed last turn)"
        assert part(adviser(state, last=last).situation_text(), "YOUR TASK")[2] == (
            "Your paper last turn: none (you were appointed last turn)")
    # No entry at all (a nation with no adviser at the start of the turn).
    assert leader(staffed(), last=record(None)).situation["adviser"]["last"] is None
    assert leader(staffed(), last=record(advisers=False)).situation["adviser"]["last"] is None


def test_last_is_null_after_a_dismiss_and_a_new_appointment():
    """A dismissal and a new appointment in one turn: the old adviser's paper
    of that turn is not shown to his successor's leader."""
    state = staffed(turn=4, adviser=(QUESTION, 1, 1))
    raw = {"command": [{"general": None, "action": "dismiss", "unit_ids": [], "directive": None},
                       {"general": None, "action": "advise", "unit_ids": [],
                        "directive": "Is r05 held?"}]}
    valid, rejected = validate_orders(state, MAP, CALM, PAID, A, raw)
    assert rejected == []
    result = resolve_turn(state, MAP, CALM, PAID, {A: valid, B: None})
    after = result.state
    assert after.nations[A].adviser == Adviser("Is r05 held?", 5, 5)
    last = record(paper_entry(), events=result.events)
    b = leader(after, last=last)
    assert b.situation["adviser"]["last"] is None
    assert section(b.situation_text())[1:] == ['question (turn 5): "Is r05 held?"',
                                               "paper: none (appointed last turn)"]
    assert adviser(after, last=last).situation["adviser"]["last"] is None
    # The turn after, his own paper is shown.
    later = after.copy()
    later.turn = 6
    b = leader(later, last=record(paper_entry(question="Is r05 held?")))
    assert b.situation["adviser"]["last"]["paper"] == PAPER


def test_no_adviser_event_is_in_last_turn():
    events = adviser_events()
    for settings in (PAID, replace(PAID, fog=True)):
        for nation in (A, B):
            for b in (leader(staffed(settings=settings), settings, nation,
                             record(paper_entry(), events)),
                      *([adviser(staffed(settings=settings), settings,
                                 record(paper_entry(), events))] if nation == A else [])):
                last = b.situation["last_turn"]
                assert not [e for e in last["events"] if e["type"] in ADVISER_EVENTS]
                assert "Events: no fighting, captures or new units" in b.situation_text()
            text = past_turn_text(staffed(settings=settings), MAP, CALM, settings, nation,
                                  record(paper_entry(), events))
            assert "adviser" not in text.lower() and "question" not in text.lower()


def test_a_rejected_advise_item_is_with_the_other_rejections():
    rejection = {"order": {"command": [{"general": None, "action": "advise", "unit_ids": [],
                                        "directive": None}]},
                 "reason": "a new adviser needs a question"}
    b = leader(staffed(adviser=None),
               last=record(None, rejections={A: [rejection], B: []}))
    assert b.situation["last_turn"]["rejections"] == [rejection]
    assert "- " + json.dumps(rejection["order"]) + ": a new adviser needs a question" in (
        b.situation_text())


# ---------------------------------------------------------------------------
# The paper line's hard limit (budget 2 is in test_adviser_briefing_budget)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw", ['"' * 2000, "\\" * 2000, 'a"\\' * 700, "x" * 2000,
                                 "\u2028\u0085\x7f" * 600 + "y" * 1000])
def test_a_kept_paper_is_never_over_802_characters_once_quoted(raw):
    paper = clean_quoted(raw, ADVISER_RULE_DEFAULTS["paper_max_chars"])
    line = section(leader(staffed(), last=record(paper_entry(paper))).situation_text())[2]
    assert len(line) <= len("paper: ") + ADVISER_RULE_DEFAULTS["paper_max_chars"] + 2


# ---------------------------------------------------------------------------
# The adviser's briefing (17.25)
# ---------------------------------------------------------------------------

def test_the_adviser_s_briefing_needs_an_adviser():
    with pytest.raises(ValueError):
        adviser(staffed(adviser=None))
    with pytest.raises(ValueError):
        adviser(staffed(settings=STAGE_A), STAGE_A)     # an adviser in the state, no seat
    with pytest.raises(ValueError):
        build_adviser_briefing(staffed(), MAP, CALM, PAID, B, None)
    b = adviser(staffed())
    assert (b.role, b.general_id, b.documents, b.history, b.nation_id, b.turn) == (
        "adviser", None, {}, None, A, 7)


def test_the_adviser_s_static_dict():
    memory = replace(PAID, memory=True)
    lead = leader(staffed(settings=memory), memory).static
    static = adviser(staffed(settings=memory), memory).static
    assert list(static)[0] == "role" and static["role"] == "adviser"
    assert static["memory"] is False and lead["memory"] is True
    assert "doc_max_count" in lead and "doc_max_chars" in lead
    assert {key: value for key, value in static.items() if key != "role"} == {
        key: (False if key == "memory" else value) for key, value in lead.items()
        if key not in ("doc_max_count", "doc_max_chars")}
    assert static["command"] == lead["command"] and static["adviser"] == lead["adviser"]


def test_the_adviser_s_situation_dict_is_the_leader_s_but_for_documents():
    memory = replace(PAID, memory=True, fog=True)
    state = staffed(settings=memory)
    last = record(paper_entry(), adviser_events())
    workspaces = {A: {"plan": {"text": "Hold r03.", "written_turn": 2}}}
    beliefs = update_beliefs(None, state, MAP, CALM, memory, [])
    lead = build_briefing(state, MAP, CALM, memory, A, last, beliefs=beliefs,
                          workspaces=workspaces)
    mine = build_adviser_briefing(state, MAP, CALM, memory, A, last, beliefs=beliefs)
    assert lead.situation["documents"] and mine.situation["documents"] == []
    assert {k: v for k, v in mine.situation.items() if k != "documents"} == {
        k: v for k, v in lead.situation.items() if k != "documents"}
    assert list(mine.situation) == list(lead.situation)


def static_parts(text: str) -> list[tuple[str, list[str]]]:
    """A static text split into its parts at blank lines: the title, the
    paragraph under it, then each part by its heading (the first line up to
    a bracket or a colon)."""
    blocks = [block.split("\n") for block in text.rstrip("\n").split("\n\n")]
    return [("title", blocks[0]), ("intro", blocks[1])] + [
        (lines[0].split(" (")[0].split(":")[0], lines) for lines in blocks[2:]]


@pytest.mark.parametrize("settings", [PAID, FREE, replace(PAID, memory=True, fog=True),
                                      replace(FREE, memory=True, fog=True, economy=True)])
def test_the_adviser_s_static_text_part_by_part(settings):
    lead_text = leader(staffed(settings=settings), settings).static_text()
    text = adviser(staffed(settings=settings), settings).static_text()
    lead, mine = static_parts(lead_text), static_parts(text)
    assert mine[:2] == [
        ("title", ["FRONTLINES: STANDING BRIEFING FOR THE ADVISER OF ARDENIA"]),
        ("intro", [
            "You are the adviser of the leader of Ardenia (nation id ardenia). The enemy is "
            "Valmark (nation id valmark). There are no other nations and no neutral land. You "
            "give no orders. Each turn you read what your leader reads and write him one short "
            "paper that answers his standing question. The rules below are written to your "
            'leader: in them "you" is your leader, and "your" units, regions and orders are '
            "your nation's."])]
    # Every part of the leader's from GOAL up to ORDERS FORMAT, in order and
    # word for word, but MEMORY; then YOUR PAPER, and nothing else.
    assert lead[-1][0] == "ORDERS FORMAT" and lead[2][0] == "GOAL"
    expected = [(head, lines) for head, lines in lead[2:-1] if head != "MEMORY"]
    assert mine[2:-1] == expected
    assert mine[-1][0] == "YOUR PAPER"
    assert any(head == "MEMORY" for head, _ in lead) == settings.memory
    command = dict(mine)["COMMAND"]
    assert command[-1].startswith("- Adviser (one)")
    assert "submit_orders" not in text and "ORDERS FORMAT" not in text
    paid = settings.adviser_paid == (A,)
    assert mine[-1][1] == [
        "YOUR PAPER",
        "- Your leader's standing question is at the end of each turn's briefing, under "
        "YOUR TASK.",
        "- Answer it for the situation as it is now, in at most 800 characters of plain text; "
        "a longer paper is cut. Name regions and units by id. Give your conclusion and the "
        "reasons that matter.",
        "- He reads it at the start of next turn and never sees your reasoning. You are asked "
        "at the same time as he is, so you do not know this turn's orders.",
        "- You remember nothing between turns but your last paper, shown under YOUR TASK."
        + (" On a turn your nation cannot pay for you, you are not asked." if paid else ""),
        '- Reply with one JSON object with exactly this key: {"paper": "Your answer."}']
    assert text.endswith('{"paper": "Your answer."}\n')


def test_the_adviser_s_static_text_is_the_same_on_every_turn():
    last = record(paper_entry(), adviser_events())
    texts = {adviser(state, last=last).static_text() for state in (
        staffed(), staffed(turn=1, adviser=(QUESTION, 0, 0)),
        staffed(turn=30, points=(0, 0), adviser=("Another?", 2, 29)))}
    assert len(texts) == 1


def test_the_adviser_s_situation_text():
    last = record(paper_entry(question="Is r05 held?"))
    state = staffed()
    text = adviser(state, last=last).situation_text()
    lead = leader(state, last=last).situation_text()
    # The leader's text without YOUR ADVISER, then YOUR TASK after LAST TURN.
    mine = lead.replace("\n".join(section(lead)) + "\n\n", "")
    assert text == mine + "\nYOUR TASK\nQuestion from your leader (turn 5): " + json.dumps(
        QUESTION) + "\nYour paper last turn: " + json.dumps(PAPER) + "\n"
    assert "YOUR ADVISER" not in text
    assert part(text, "LAST TURN")[0] == "LAST TURN (turn 6)"


def test_the_adviser_s_situation_text_has_no_documents():
    memory = replace(PAID, memory=True)
    state = staffed(settings=memory)
    workspaces = {A: {"plan": {"text": "Hold r03.", "written_turn": 2}}}
    lead = build_briefing(state, MAP, CALM, memory, A, record(paper_entry()),
                          workspaces=workspaces).situation_text()
    text = adviser(state, memory, record(paper_entry())).situation_text()
    assert "YOUR DOCUMENTS" in lead and "YOUR DOCUMENTS" not in text
    assert "plan" not in text


def test_the_adviser_s_situation_text_on_turn_1():
    state = staffed(turn=0, adviser=(QUESTION, 0, 0))
    text = adviser(state).situation_text()
    assert text.endswith("LAST TURN: none, this is the first turn.\n\nYOUR TASK\n"
                         'Question from your leader (turn 0): "Where is the enemy weakest?"\n'
                         "Your paper last turn: none (you were appointed last turn)\n")


REJECTED = [{"order": {"reply": "hello"}, "reason": "the reply must be a JSON object with the "
             "key paper, got a string; nothing was kept"},
            {"order": {"notes": "x"}, "reason": 'an adviser sends only a paper; "notes" was '
             "ignored"}]


@pytest.mark.parametrize("entry, lines", [
    (paper_entry(), ["Your paper last turn: " + json.dumps(PAPER)]),
    (None, ["Your paper last turn: none (you were appointed last turn)"]),
    (paper_entry(paper="", missed=True, reason="unpaid"),
     ["Your paper last turn: none (you were not paid last turn)"]),
    (paper_entry(paper="", missed=True, reason="truncated"),
     ["Your paper last turn: none (you missed last turn: truncated)"]),
    (paper_entry(paper=""), ["Your paper last turn: none"]),
    (paper_entry(paper="", rejections=REJECTED[:1]),
     ["Your paper last turn: none", "Rejected last turn: " + REJECTED[0]["reason"]]),
    (paper_entry(rejections=REJECTED[1:]),
     ["Your paper last turn: " + json.dumps(PAPER),
      "Rejected last turn: " + REJECTED[1]["reason"]]),
    # A paper written to an earlier question is shown as it is.
    (paper_entry(question="Is r05 held?"), ["Your paper last turn: " + json.dumps(PAPER)]),
])
def test_your_task_in_each_form(entry, lines):
    text = adviser(staffed(), last=record(entry)).situation_text()
    task = part(text, "YOUR TASK")
    assert task == ["YOUR TASK", 'Question from your leader (turn 5): '
                    '"Where is the enemy weakest?"'] + lines
    assert text.endswith("\n".join(task) + "\n")


def test_the_adviser_never_sees_more_than_his_leader():
    """Fog on: his situation is his leader's dict, so the enemy's hidden
    totals stay hidden, and no enemy adviser is anywhere in it."""
    fog = replace(BOTH_SEATS, fog=True)
    state = staffed(settings=fog)
    state.nations[B].adviser = Adviser("Secret question?", 2, 2)
    last = record(paper_entry())
    last["advisers"][B] = paper_entry(paper="Secret paper.", question="Secret question?")
    b = adviser(state, fog, last)
    assert b.situation["nations"][B]["production_points"] is None
    for text in (b.static_text(), b.situation_text(), json.dumps(b.situation),
                 leader(state, fog, A, last).situation_text()):
        assert "Secret" not in text


# ---------------------------------------------------------------------------
# What the enemy and the generals see (17.24, 17.25)
# ---------------------------------------------------------------------------

def as_stage_a(state):
    copied = state.copy()
    for nation in copied.nations.values():
        nation.adviser = None
    return copied


@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("settings", [PAID, FREE, FREE_ALL])
def test_the_enemy_s_briefing_is_stage_a_s(fog, settings):
    """Valmark's texts and dicts are those of the stage A game with the same
    state: it learns nothing of Ardenia's adviser, his question, his paper or
    his events, fog on or off."""
    settings, stage_a = replace(settings, fog=fog), replace(STAGE_A, fog=fog,
                                                            command_paid=settings.command_paid)
    state = staffed(settings=settings)
    old = as_stage_a(state)
    events = adviser_events()
    last = record(paper_entry(), events)
    old_last = record(advisers=False)
    beliefs = update_beliefs(None, state, MAP, CALM, settings, [])
    new = build_briefing(state, MAP, CALM, settings, B, last, beliefs=beliefs)
    was = build_briefing(old, MAP, CALM, stage_a, B, old_last, beliefs=beliefs)
    assert new.static == was.static and new.situation == was.situation
    assert new.static_text() == was.static_text()
    assert new.situation_text() == was.situation_text()
    for word in ("adviser", "Adviser", "Where is the enemy weakest", "Weak at r04"):
        assert word not in new.static_text() + new.situation_text() + json.dumps(
            new.static) + json.dumps(new.situation)
    assert past_turn_text(state, MAP, CALM, settings, B, last, beliefs) == (
        past_turn_text(old, MAP, CALM, stage_a, B, old_last, beliefs))


@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("settings", [PAID, FREE, BOTH_SEATS])
def test_a_general_s_briefing_is_stage_a_s(fog, settings):
    settings, stage_a = replace(settings, fog=fog), replace(STAGE_A, fog=fog)
    state = staffed(settings=settings)
    old = as_stage_a(state)
    voss = {"name": "Voss", "kind": "scripted", "model": None, "units": ["u3", "u7"],
            "orders": None, "report": "Holding r02.", "rejections": [],
            "missed_deadline": False, "miss_reason": None, "latency_s": 0.0, "usage": {},
            "cost_usd": 0.0}
    last = record(paper_entry(), adviser_events())
    last["generals"][A] = {"g1": voss}
    old_last = record(advisers=False)
    old_last["generals"][A] = {"g1": voss}
    beliefs = update_beliefs(None, state, MAP, CALM, settings, [])
    new = build_general_briefing(state, MAP, CALM, settings, A, "g1", last, beliefs)
    was = build_general_briefing(old, MAP, CALM, stage_a, A, "g1", old_last, beliefs)
    assert "adviser" not in new.static
    assert not set(ADVISER_RULES) & set(new.static["rules"])
    assert set(COMMAND_RULES) <= set(new.static["rules"])
    assert new.static == was.static and new.situation == was.situation
    assert new.static_text() == was.static_text()
    assert new.situation_text() == was.situation_text()


def test_a_nation_without_the_seat_in_a_game_with_none_is_stage_a():
    """The stage A game: no seat anywhere, an empty ``adviser_nations``."""
    state = staffed(settings=STAGE_A, adviser=None)
    b = leader(state, STAGE_A)
    assert "adviser" not in b.static and "adviser" not in b.situation
    assert not set(ADVISER_RULES) & set(b.static["rules"])
    assert "Adviser" not in b.static_text() and "ADVISER" not in b.situation_text()
