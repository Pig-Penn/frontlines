"""Tests for frontlines/workspace.py (docs/contracts.md 8.1)."""

from __future__ import annotations

import pytest

from frontlines.workspace import (
    DEFAULT_DOC_MAX_CHARS,
    DEFAULT_DOC_MAX_COUNT,
    apply_append,
    apply_delete,
    apply_write,
    check_documents,
    check_name,
    clean_text,
    doc_limits,
    stamp,
)

LIMITS = (3, 20)


def test_defaults_and_doc_limits():
    assert (DEFAULT_DOC_MAX_COUNT, DEFAULT_DOC_MAX_CHARS) == (8, 2000)
    assert doc_limits({}) == (8, 2000)
    assert doc_limits({"doc_max_count": 4, "doc_max_chars": 500, "flank_bonus": 0.15}) == (4, 500)
    # Unusable values (only possible in a hand-made dict) fall back to the defaults.
    assert doc_limits({"doc_max_count": True, "doc_max_chars": 1.5}) == (8, 2000)
    assert doc_limits({"doc_max_count": 0, "doc_max_chars": -3}) == (8, 2000)
    assert doc_limits(None) == (8, 2000)


@pytest.mark.parametrize("raw, name", [
    ("war plan", "war plan"),
    ("  War Plan  ", "War Plan"),
    ("a", "a"),
    ("x" * 40, "x" * 40),
    ("notes (T3) - v2_final.'s", "notes (T3) - v2_final.'s"),
    ("two  spaces", "two  spaces"),
])
def test_good_names_are_trimmed_and_kept_exactly(raw, name):
    assert check_name(raw) == name


@pytest.mark.parametrize("raw", [
    "", "   ", "x" * 41, "a/b", "a\\b", "plan\x00", "tab\there", "line\nbreak", "café",
    "semi;colon", "<b>", "‮evil", None, 5, ["plan"], {"name": "plan"}, True,
])
def test_bad_names_are_refused_with_a_sentence(raw):
    with pytest.raises(ValueError) as caught:
        check_name(raw)
    assert str(caught.value)


def test_a_bad_name_is_quoted_back_short_and_printable():
    with pytest.raises(ValueError) as caught:
        check_name("bad/" + "y" * 500)
    message = str(caught.value)
    assert len(message) < 300 and message.isprintable()
    with pytest.raises(ValueError) as caught:
        check_name("a\x07b c")
    assert str(caught.value).isprintable()


def test_clean_text():
    assert clean_text("plain\ttext\nnext line") == "plain\ttext\nnext line"
    assert clean_text("bell\x07 null\x00 cr\r\n del\x7f nel\x85") == "bell null cr\n del nel"
    assert clean_text("lone \ud800 surrogate") == "lone  surrogate"
    assert clean_text("café — 中") == "café — 中"
    assert clean_text("") == ""
    for bad in (None, 5, ["x"], b"bytes"):
        with pytest.raises(ValueError):
            clean_text(bad)


def test_apply_write_creates_and_replaces_without_changing_its_input():
    docs = {"a": "one"}
    new = apply_write(docs, " b ", "two", LIMITS)
    assert new == {"a": "one", "b": "two"} and docs == {"a": "one"}
    assert apply_write(new, "a", "uno", LIMITS) == {"a": "uno", "b": "two"}
    assert apply_write(docs, "a", "", LIMITS) == {"a": ""}
    assert apply_write(docs, "c", "x\x00y", LIMITS)["c"] == "xy"


def test_apply_write_limits():
    full = {"a": "1", "b": "2", "c": "3"}
    assert apply_write({}, "a", "x" * 20, LIMITS) == {"a": "x" * 20}
    with pytest.raises(ValueError, match="at most 20"):
        apply_write({}, "a", "x" * 21, LIMITS)
    with pytest.raises(ValueError, match="already have 3 documents"):
        apply_write(full, "d", "x", LIMITS)
    assert apply_write(full, "c", "new", LIMITS)["c"] == "new"      # replacing is fine
    with pytest.raises(ValueError):
        apply_write({}, "a/b", "x", LIMITS)
    with pytest.raises(ValueError):
        apply_write({}, "a", None, LIMITS)
    # Control characters do not count towards the limit; they are removed first.
    assert apply_write({}, "a", "x" * 20 + "\x00" * 5, LIMITS) == {"a": "x" * 20}


def test_apply_append():
    assert apply_append({}, "log", "T1", LIMITS) == {"log": "T1"}
    assert apply_append({"log": "T1"}, "log", "T2", LIMITS) == {"log": "T1\nT2"}
    assert apply_append({"log": "T1\n"}, "log", "T2", LIMITS) == {"log": "T1\nT2"}
    assert apply_append({"log": ""}, "log", "T2", LIMITS) == {"log": "T2"}
    docs = {"log": "x" * 18}
    with pytest.raises(ValueError, match="write_document"):
        apply_append(docs, "log", "yy", LIMITS)         # 18 + newline + 2 = 21
    assert docs == {"log": "x" * 18}
    with pytest.raises(ValueError, match="already have 3"):
        apply_append({"a": "", "b": "", "c": ""}, "d", "x", LIMITS)
    with pytest.raises(ValueError, match="at most 20"):
        apply_append({}, "d", "x" * 21, LIMITS)


def test_apply_delete():
    docs = {"a": "1", "b": "2"}
    assert apply_delete(docs, " a ") == {"b": "2"} and docs == {"a": "1", "b": "2"}
    with pytest.raises(ValueError, match="no document named"):
        apply_delete(docs, "A")                        # names are compared exactly
    with pytest.raises(ValueError):
        apply_delete(docs, None)


def test_check_documents_returns_them_trimmed_cleaned_and_sorted():
    checked = check_documents({"zeta": "z\x00", " alpha ": "a", "mid": ""}, LIMITS)
    assert checked == {"alpha": "a", "mid": "", "zeta": "z"}
    assert list(checked) == ["alpha", "mid", "zeta"]
    assert check_documents({}, LIMITS) == {}


@pytest.mark.parametrize("docs, words", [
    (None, "object"),
    (["a"], "object"),
    ({"a/b": "x"}, "not allowed"),
    ({5: "x"}, "string"),
    ({"a": 5}, "string"),
    ({"a": "x", " a": "y"}, "two documents"),
    ({"a": "x" * 21}, "at most 20"),
    ({"a": "", "b": "", "c": "", "d": ""}, "more than the 3"),
])
def test_check_documents_refuses_with_the_first_problem(docs, words):
    with pytest.raises(ValueError, match=words):
        check_documents(docs, LIMITS)


def test_stamp_keeps_the_turn_of_unchanged_documents():
    previous = {"plan": {"text": "attack", "written_turn": 3},
                "notes": {"text": "old", "written_turn": 2},
                "gone": {"text": "bye", "written_turn": 1}}
    stored = stamp(previous, {"plan": "attack", "notes": "new", "fresh": "hi"}, 7)
    assert stored == {"fresh": {"text": "hi", "written_turn": 7},
                      "notes": {"text": "new", "written_turn": 7},
                      "plan": {"text": "attack", "written_turn": 3}}
    assert list(stored) == ["fresh", "notes", "plan"]
    assert previous["notes"] == {"text": "old", "written_turn": 2}     # input untouched


def test_stamp_treats_a_malformed_previous_entry_as_new():
    previous = {"a": "attack", "b": {"text": "x"}, "c": {"text": "y", "written_turn": True}}
    assert stamp(previous, {"a": "attack", "b": "x", "c": "y"}, 4) == {
        "a": {"text": "attack", "written_turn": 4},
        "b": {"text": "x", "written_turn": 4},
        "c": {"text": "y", "written_turn": 4}}
    assert stamp(None, {"a": "1"}, 2) == {"a": {"text": "1", "written_turn": 2}}
    assert stamp({"a": {"text": "1", "written_turn": 1}}, {}, 2) == {}
