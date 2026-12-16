"""Tests for frontlines/leaders/tools.py (docs/contracts.md 8.5)."""

from __future__ import annotations

import json
import logging

import pytest

from frontlines.briefing import Briefing
from frontlines.leaders.tools import TOOL_NAMES, ToolOutcome, ToolSession, tool_specs
from frontlines.orders import orders_schema

# Keywords that Claude's strict tool use refuses (or that only the code may
# enforce, as in the orders schema).
CONSTRAINT_KEYWORDS = {"minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum",
                       "exclusiveMaximum", "multipleOf", "pattern", "minItems", "maxItems",
                       "uniqueItems", "minProperties", "maxProperties", "format"}


def briefing(documents=None, turn=5, history=None, max_count=3, max_chars=50,
             memory=True) -> Briefing:
    static = {"fog": True, "memory": memory}
    if memory:
        static.update(doc_max_count=max_count, doc_max_chars=max_chars)
    if documents is None:
        documents = {"plan": {"text": "Take r20.\nThen r29.", "written_turn": 3},
                     "notes": {"text": "", "written_turn": 4}}
    return Briefing(nation_id="ardenia", turn=turn, static=static, situation={},
                    documents=documents, history=history)


def history_of(texts: dict):
    calls = []

    def history(turn):
        calls.append(turn)
        return texts.get(turn)
    history.calls = calls
    return history


# ---------------------------------------------------------------------------
# Specs
# ---------------------------------------------------------------------------

def test_tool_names_and_spec_order():
    assert TOOL_NAMES == ("read_document", "write_document", "append_document",
                          "delete_document", "past_turn", "submit_orders")
    for fog in (True, False):
        specs = tool_specs(fog)
        assert [spec["name"] for spec in specs] == list(TOOL_NAMES)
        assert all(list(spec) == ["name", "description", "input_schema"] for spec in specs)
        assert specs[-1]["input_schema"] == orders_schema(fog)


def test_specs_are_the_same_every_call_and_a_fresh_copy():
    first = tool_specs(True)
    text = json.dumps(first, sort_keys=False)
    first[0]["input_schema"]["properties"]["name"]["type"] = "integer"
    first[-1]["input_schema"]["properties"].clear()
    assert json.dumps(tool_specs(True), sort_keys=False) == text
    assert orders_schema(True)["properties"]          # the shared schema is untouched


def _walk(schema, path="schema"):
    yield path, schema
    if isinstance(schema, dict):
        for key, value in schema.items():
            yield from _walk(value, f"{path}.{key}")
    elif isinstance(schema, list):
        for i, value in enumerate(schema):
            yield from _walk(value, f"{path}[{i}]")


@pytest.mark.parametrize("fog", [True, False])
def test_specs_suit_strict_tool_use_and_ollama(fog):
    for spec in tool_specs(fog):
        assert isinstance(spec["description"], str) and 20 < len(spec["description"]) < 300
        schema = spec["input_schema"]
        assert schema["type"] == "object"
        json.dumps(schema, allow_nan=False)
        for path, node in _walk(schema):
            if not isinstance(node, dict):
                continue
            assert not CONSTRAINT_KEYWORDS & set(node), path
            if node.get("type") == "object" or "properties" in node:
                assert node.get("additionalProperties") is False, path
                assert node.get("required") == list(node.get("properties", {})), path


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

def test_read_document_labels_it_as_the_nations_own_note():
    session = ToolSession(briefing())
    outcome = session.call("read_document", {"name": "plan"})
    assert outcome == ToolOutcome(
        text='Your own note "plan", last written on turn 3 (19 of 50 characters):\n'
             "Take r20.\nThen r29.")
    assert session.call("read_document", {"name": " notes "}).text.endswith(":\n(empty)")


def test_read_a_missing_document_lists_the_ones_there_are():
    outcome = ToolSession(briefing()).call("read_document", {"name": "Plan"})
    assert outcome.is_error
    assert outcome.text == ('Error: you have no document named "Plan". '
                            'Your documents: "notes", "plan".')


def test_writes_read_back_within_the_turn_and_documents_returns_them():
    stored = briefing().documents
    original = json.dumps(stored, sort_keys=True)
    session = ToolSession(briefing())
    assert session.documents() is None
    outcome = session.call("write_document", {"name": "plan", "text": "Hold."})
    assert not outcome.is_error
    assert outcome.text == 'Replaced "plan" (5 of 50 characters). You have 2 of 3 documents.'
    read = session.call("read_document", {"name": "plan"})
    assert read.text == ('Your own note "plan", written earlier this turn '
                         '(5 of 50 characters):\nHold.')
    assert session.call("append_document", {"name": "log", "text": "T5 a"}).text == \
        'Created "log" (now 4 of 50 characters). You have 3 of 3 documents.'
    assert session.call("append_document", {"name": "log", "text": "T5 b"}).text == \
        'Added to "log" (now 9 of 50 characters). You have 3 of 3 documents.'
    assert session.call("delete_document", {"name": "notes"}).text == \
        'Deleted "notes". You have 2 of 3 documents.'
    assert session.documents() == {"log": "T5 a\nT5 b", "plan": "Hold."}
    assert list(session.documents()) == ["log", "plan"]
    assert json.dumps(briefing().documents, sort_keys=True) == original


def test_a_change_undone_in_the_same_turn_counts_as_unchanged():
    session = ToolSession(briefing())
    session.call("write_document", {"name": "extra", "text": "x"})
    session.call("delete_document", {"name": "extra"})
    session.call("write_document", {"name": "plan", "text": "Take r20.\nThen r29."})
    assert session.documents() is None


def test_limits_come_from_the_briefing_static():
    session = ToolSession(briefing(max_count=2, max_chars=10))
    outcome = session.call("write_document", {"name": "third", "text": "x"})
    assert outcome.is_error and "already have 2 documents" in outcome.text
    outcome = session.call("write_document", {"name": "plan", "text": "x" * 11})
    assert outcome.is_error and "at most 10" in outcome.text
    assert session.documents() is None
    # Without memory limits in the static (memory off), the defaults apply.
    session = ToolSession(briefing(memory=False, documents={}))
    assert not session.call("write_document", {"name": "a", "text": "x" * 2000}).is_error
    assert session.call("write_document", {"name": "a", "text": "x" * 2001}).is_error


def test_malformed_stored_documents_are_left_out_of_the_working_copy():
    docs = {"good": {"text": "ok", "written_turn": 1}, "bad": "junk",
            "worse": {"text": 5, "written_turn": 1}, 7: {"text": "x", "written_turn": 1}}
    session = ToolSession(briefing(documents=docs))
    assert session.call("read_document", {"name": "bad"}).is_error
    session.call("append_document", {"name": "good", "text": "more"})
    assert session.documents() == {"good": "ok\nmore"}


# ---------------------------------------------------------------------------
# past_turn and submit_orders
# ---------------------------------------------------------------------------

def test_past_turn_returns_the_history_text():
    history = history_of({2: "RECORD OF TURN 2 (1918-02), as your briefing for turn 3 showed it\n"})
    session = ToolSession(briefing(history=history))
    outcome = session.call("past_turn", {"turn": 2})
    assert outcome == ToolOutcome(text=history(2))
    assert history.calls[0] == 2


@pytest.mark.parametrize("turn", [0, -1, 5, 6, 10**30])
def test_past_turn_out_of_range_names_the_turns_there_are(turn):
    history = history_of({})
    outcome = ToolSession(briefing(history=history)).call("past_turn", {"turn": turn})
    assert outcome.is_error and outcome.text.endswith("you can ask for turns 1 to 4.")
    assert history.calls == []


def test_past_turn_on_turn_one_and_two():
    outcome = ToolSession(briefing(turn=1, history=history_of({}))).call("past_turn", {"turn": 1})
    assert outcome.is_error and "no turn has been played yet" in outcome.text
    outcome = ToolSession(briefing(turn=2, history=history_of({}))).call("past_turn", {"turn": 2})
    assert outcome.is_error and outcome.text.endswith("you can ask for turn 1.")


def test_past_turn_without_a_usable_history_is_an_error():
    def broken(turn):
        raise OSError("disk gone")

    for history in (None, broken, history_of({}), lambda turn: 42):
        outcome = ToolSession(briefing(history=history)).call("past_turn", {"turn": 3})
        assert outcome.is_error and "not available" in outcome.text


@pytest.mark.parametrize("turn", [True, False, 2.0, "2", None, [2]])
def test_past_turn_needs_a_whole_number(turn):
    history = history_of({2: "x", 1: "y"})
    outcome = ToolSession(briefing(history=history)).call("past_turn", {"turn": turn})
    assert outcome.is_error and history.calls == []


def test_submit_orders_passes_the_object_through_raw():
    orders = {"unit_orders": "not even a list", "extra": [1, {"x": None}]}
    outcome = ToolSession(briefing()).call("submit_orders", orders)
    assert outcome.orders == orders and not outcome.is_error
    assert outcome.text == "Orders received. Your turn is over."
    for bad in (None, [], "orders", 5):
        outcome = ToolSession(briefing()).call("submit_orders", bad)
        assert outcome.is_error and outcome.orders is None


UNIT_ORDERS = [{"unit_ids": ["u1"], "action": "move", "target": "r09"}]
BUILDS = [{"unit_type": "infantry", "region": "r01", "count": 1}]
RECON = [{"region": "r29"}]


def test_submit_orders_parses_list_sections_sent_as_json_text():
    # qwen3.5:9b once sent unit_orders as a string holding the list (2026-12-05).
    sent = {"unit_orders": json.dumps(UNIT_ORDERS), "builds": json.dumps(BUILDS),
            "recon": json.dumps(RECON), "message": None, "commentary": "Push north."}
    kept = dict(sent)
    outcome = ToolSession(briefing()).call("submit_orders", sent)
    assert not outcome.is_error
    assert outcome.orders == {"unit_orders": UNIT_ORDERS, "builds": BUILDS, "recon": RECON,
                              "message": None, "commentary": "Push north."}
    assert sent == kept                       # the model's own object is not changed
    # An object (not a list) parses too; validate_orders reports it.
    outcome = ToolSession(briefing()).call("submit_orders", {"builds": '{"unit_type": "x"}'})
    assert outcome.orders == {"builds": {"unit_type": "x"}}


@pytest.mark.parametrize("value", ["not json", "{\"a\": 1", "5", "true", "null", '"[]"', ""])
def test_submit_orders_leaves_strings_that_are_not_a_list_or_object(value):
    outcome = ToolSession(briefing()).call("submit_orders", {"unit_orders": value})
    assert not outcome.is_error and outcome.orders == {"unit_orders": value}


def test_submit_orders_survives_a_string_nested_too_deep():
    # Whether json parses this depends on the platform's C stack (Windows gives
    # up, Linux CI parses it), so either outcome is fine; it must not raise.
    value = "[" * 100_000 + "]" * 100_000
    outcome = ToolSession(briefing()).call("submit_orders", {"unit_orders": value})
    assert not outcome.is_error and list(outcome.orders) == ["unit_orders"]
    kept = outcome.orders["unit_orders"]
    assert kept is value or isinstance(kept, list)    # no == : deep lists recurse


def test_submit_orders_never_parses_text_fields_or_unknown_keys():
    sent = {"unit_orders": [], "builds": [], "recon": [],
            "commentary": json.dumps(UNIT_ORDERS), "message": '{"peace": true}',
            "extra": "[1]"}
    outcome = ToolSession(briefing()).call("submit_orders", sent)
    assert outcome.orders == sent
    # Without fog, recon is not an orders key, so it is left as it came.
    no_fog = briefing()
    no_fog.static["fog"] = False
    outcome = ToolSession(no_fog).call("submit_orders", {"recon": "[]", "builds": "[]"})
    assert outcome.orders == {"recon": "[]", "builds": []}


LIVE_TAIL = (', "builds": ' + json.dumps(BUILDS) + ', "recon": ' + json.dumps(RECON)
             + ', "message": null, "commentary": "Push north."}')
LIVE_ORDERS = {"unit_orders": UNIT_ORDERS, "builds": BUILDS, "recon": RECON,
               "message": None, "commentary": "Push north."}


def test_submit_orders_recovers_an_orders_object_swallowed_into_one_string():
    # qwen3.5:9b, live: everything after unit_orders sits inside its string.
    live = json.dumps(UNIT_ORDERS) + LIVE_TAIL
    sent = {"unit_orders": live}
    outcome = ToolSession(briefing()).call("submit_orders", sent)
    assert not outcome.is_error and outcome.orders == LIVE_ORDERS
    assert sent == {"unit_orders": live}
    # The closing brace of the whole object is missing.
    outcome = ToolSession(briefing()).call("submit_orders", {"unit_orders": live[:-1]})
    assert outcome.orders == LIVE_ORDERS
    # The per-key leniency runs again on the recovered object.
    inner = {"unit_orders": json.dumps(UNIT_ORDERS) + ', "builds": "[]"}'}
    outcome = ToolSession(briefing()).call("submit_orders", inner)
    assert outcome.orders == {"unit_orders": UNIT_ORDERS, "builds": []}


def test_submit_orders_keeps_the_leading_value_of_a_string_with_trailing_junk():
    sent = {"unit_orders": json.dumps(UNIT_ORDERS) + " and then I hope that works"}
    assert ToolSession(briefing()).call("submit_orders", sent).orders == {
        "unit_orders": UNIT_ORDERS}
    sent = {"builds": '  {"unit_type": "x"} trailing'}
    assert ToolSession(briefing()).call("submit_orders", sent).orders == {
        "builds": {"unit_type": "x"}}


@pytest.mark.parametrize("text, read", [
    # As qwen3.5:9b sent "fleet" in runs/phase7-demo, turn 2.
    ('[{"action": "hold", "unit_ids": ["u4", "u5"]}',
     [{"action": "hold", "unit_ids": ["u4", "u5"]}]),
    ('[{"unit_ids": ["u4", "u5"', [{"unit_ids": ["u4", "u5"]}]),
    ('[{"target": "a ] \\" } b"}', [{"target": 'a ] " } b'}]),
])
def test_submit_orders_closes_a_list_left_open(text, read):
    sent = {"unit_orders": text, "builds": []}
    assert ToolSession(briefing()).call("submit_orders", sent).orders == {
        "unit_orders": read, "builds": []}


@pytest.mark.parametrize("text", [
    '[{"unit_ids": ["u4", "u', '[{"unit_ids": ["u4",', "[", "[{]", '{"armor": 10', "[[" * 40])
def test_submit_orders_leaves_a_text_that_closing_cannot_mend(text):
    sent = {"unit_orders": text, "builds": []}
    assert ToolSession(briefing()).call("submit_orders", sent).orders == sent


def test_submit_orders_with_several_keys_keeps_the_others():
    live = json.dumps(UNIT_ORDERS) + LIVE_TAIL
    sent = {"unit_orders": live, "commentary": "Push north.", "message": None}
    outcome = ToolSession(briefing()).call("submit_orders", sent)
    assert outcome.orders == {"unit_orders": UNIT_ORDERS, "commentary": "Push north.",
                              "message": None}


def test_submit_orders_logs_a_string_it_cannot_recover(caplog):
    text = "I will attack " + "x" * 300
    with caplog.at_level(logging.WARNING, logger="frontlines.leaders.tools"):
        outcome = ToolSession(briefing()).call("submit_orders", {"unit_orders": text})
    assert not outcome.is_error and outcome.orders == {"unit_orders": text}
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    message = warnings[0].getMessage()
    assert "unit_orders" in message and text[:200] in message and text[:201] not in message


@pytest.mark.parametrize("sent", [
    {"unit_orders": "{"}, {"unit_orders": '"'}, {"unit_orders": "}"},
    {"unit_orders": "[" * 100_000}, {"unit_orders": "[1, 2]" + "}" * 50_000},
    {"unit_orders": '1, "x": ', "extra": 1},
    {"unit_orders": "\ud800 \udc00 \x00"},
    {"unit_orders": "[]]", "builds": "{}}", "recon": "\\x"},
    {"unit_orders": "], \"builds\": []}"},
])
def test_submit_orders_never_raises_on_odd_strings(sent):
    outcome = ToolSession(briefing()).call("submit_orders", sent)
    assert not outcome.is_error and isinstance(outcome.orders, dict)


# ---------------------------------------------------------------------------
# Whatever the model sends
# ---------------------------------------------------------------------------

class Unprintable:
    def __repr__(self):
        raise RuntimeError("no repr")


JUNK_CALLS = [
    (None, {}), (5, {"name": "plan"}), ("", {}), ("x" * 10_000, {}), (["read_document"], {}),
    ({"name": "read_document"}, {}), (Unprintable(), {}), ("READ_DOCUMENT", {"name": "plan"}),
    ("read_document", None), ("read_document", []), ("read_document", "plan"),
    ("read_document", {}), ("read_document", {"name": None}), ("read_document", {"name": 5}),
    ("read_document", {"name": "plan", "text": "x"}), ("read_document", {7: "x", "name": "plan"}),
    ("read_document", {"name": "../../etc/passwd"}),
    ("write_document", {"text": "no name"}), ("write_document", {"name": "plan"}),
    ("write_document", {"name": "plan", "text": None}),
    ("write_document", {"name": "plan", "text": ["a"]}),
    ("write_document", {"name": "", "text": "x"}),
    ("write_document", {"name": "x" * 41, "text": "x"}),
    ("write_document", {"name": "plan", "text": "x" * 1_000_000}),
    ("write_document", {"name": "new", "text": "x", "mode": "w"}),
    ("append_document", {"name": "plan", "text": "x" * 49}),
    ("delete_document", {"name": "nope"}), ("delete_document", {"name": "plan", "x": 1}),
    ("past_turn", {}), ("past_turn", {"turn": 2, "name": "plan"}), ("past_turn", Unprintable()),
    ("submit_orders", None),
]


@pytest.mark.parametrize("name, args", JUNK_CALLS, ids=[str(i) for i in range(len(JUNK_CALLS))])
def test_a_bad_call_is_an_error_and_changes_nothing(name, args):
    session = ToolSession(briefing(history=history_of({2: "record"})))
    outcome = session.call(name, args)
    assert isinstance(outcome, ToolOutcome)
    assert outcome.is_error and outcome.text.startswith("Error: ") and outcome.orders is None
    assert len(outcome.text) < 400
    assert session.documents() is None
    log = session.log()
    assert len(log) == 1 and log[0]["error"] is True
    assert isinstance(log[0]["tool"], str) and len(log[0]["tool"]) <= 40
    json.dumps(log)


def test_the_log_lists_every_call_in_order():
    session = ToolSession(briefing(history=history_of({2: "record"})))
    long_name = "n" * 60
    session.call("read_document", {"name": "plan"})
    session.call("write_document", {"name": long_name, "text": "x"})
    session.call("write_document", {"name": 7, "text": "x"})
    session.call("past_turn", {"turn": 2})
    session.call("past_turn", {"turn": "2"})
    session.call("t" * 60, {"name": "plan"})
    session.call(None, None)
    session.call("submit_orders", {})
    assert session.log() == [
        {"tool": "read_document", "name": "plan"},
        {"tool": "write_document", "name": "n" * 40, "error": True},
        {"tool": "write_document", "error": True},
        {"tool": "past_turn", "turn": 2},
        {"tool": "past_turn", "error": True},
        {"tool": "t" * 40, "error": True},
        {"tool": "None", "error": True},
        {"tool": "submit_orders"},
    ]
    session.log().clear()
    assert len(session.log()) == 8                  # log() returns a copy


# ---------------------------------------------------------------------------
# Phase 4 stage A: construct (contracts 10.5)
# ---------------------------------------------------------------------------

CONSTRUCT = [{"building": "fort", "region": "r05"}]


def test_specs_take_the_economy_flag():
    for fog in (True, False):
        assert tool_specs(fog)[-1]["input_schema"] == orders_schema(fog)
        assert tool_specs(fog, economy=False)[-1]["input_schema"] == orders_schema(fog)
        specs = tool_specs(fog, economy=True)
        assert specs[-1]["input_schema"] == orders_schema(fog, economy=True)
        assert "construct" in specs[-1]["input_schema"]["properties"]
        assert [s["name"] for s in specs] == list(TOOL_NAMES)


@pytest.mark.parametrize("fog", [True, False])
def test_economy_specs_suit_strict_tool_use_and_ollama(fog):
    for spec in tool_specs(fog, economy=True):
        for path, node in _walk(spec["input_schema"]):
            if isinstance(node, dict):
                assert not CONSTRAINT_KEYWORDS & set(node), path
                if node.get("type") == "object" or "properties" in node:
                    assert node.get("additionalProperties") is False, path
                    assert node.get("required") == list(node.get("properties", {})), path


def test_submit_orders_recovers_construct_sent_as_a_string():
    economy = briefing()
    economy.static["economy"] = True
    sent = {"unit_orders": [], "builds": [], "recon": [],
            "construct": json.dumps(CONSTRUCT), "message": None, "commentary": ""}
    outcome = ToolSession(economy).call("submit_orders", sent)
    assert outcome.orders["construct"] == CONSTRUCT
    # With trailing junk, the leading list is kept.
    outcome = ToolSession(economy).call("submit_orders",
                                        {"builds": [], "construct": json.dumps(CONSTRUCT) + " ok"})
    assert outcome.orders == {"builds": [], "construct": CONSTRUCT}
    # Swallowed into the one string of the first key, construct included.
    live = json.dumps(UNIT_ORDERS) + ', "construct": ' + json.dumps(CONSTRUCT) + "}"
    outcome = ToolSession(economy).call("submit_orders", {"unit_orders": live})
    assert outcome.orders == {"unit_orders": UNIT_ORDERS, "construct": CONSTRUCT}
    # Without the economy (absent or false), construct is not an orders key.
    for static_economy in (None, False):
        plain = briefing()
        if static_economy is not None:
            plain.static["economy"] = static_economy
        outcome = ToolSession(plain).call("submit_orders", {"construct": json.dumps(CONSTRUCT)})
        assert outcome.orders == {"construct": json.dumps(CONSTRUCT)}
