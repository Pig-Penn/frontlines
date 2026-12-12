"""The adviser's part of ``command.py`` (docs/contracts.md 17.19)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from frontlines.briefing import _quote
from frontlines.command import (
    adviser_called,
    adviser_pays,
    adviser_upkeep,
    clean_line,
    clean_quoted,
    has_adviser_seat,
    payable,
    upkeep,
)
from frontlines.model import Adviser, Settings

from command_world import A, B, CALM, G, U, calm_catalog, world

BOTH_PAY = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B),
                    adviser_nations=(A, B), adviser_paid=(A, B))
ALL_FREE = Settings(seed=7, command=True, command_nations=(A, B), adviser_nations=(A, B))
ADVISER_PAYS = replace(ALL_FREE, adviser_paid=(A,))            # generals free
GENERALS_PAY = replace(ALL_FREE, command_paid=(A,))            # adviser free
NO_SEAT = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B))


# ---------------------------------------------------------------------------
# The seat
# ---------------------------------------------------------------------------

def test_who_has_a_seat_and_who_pays():
    assert has_adviser_seat(BOTH_PAY, A) and adviser_pays(BOTH_PAY, A)
    assert has_adviser_seat(ALL_FREE, B) and not adviser_pays(ALL_FREE, B)
    assert not has_adviser_seat(NO_SEAT, A) and not adviser_pays(NO_SEAT, A)
    one = replace(ALL_FREE, adviser_nations=(B,), adviser_paid=(B,))
    assert not has_adviser_seat(one, A) and has_adviser_seat(one, B)
    assert adviser_pays(one, B) and not adviser_pays(one, A)
    # The seat needs a staff, whatever the lists say (a hand-built Settings).
    off = Settings(seed=1, command=False, adviser_nations=(A,), adviser_paid=(A,))
    assert not has_adviser_seat(off, A) and not adviser_pays(off, A)
    stray = Settings(seed=1, command=True, command_nations=(B,), adviser_nations=(A,))
    assert not has_adviser_seat(stray, A)


# ---------------------------------------------------------------------------
# clean_quoted
# ---------------------------------------------------------------------------

def test_clean_quoted_cleans_as_clean_line_does():
    text = "  Where\tis\n\n the \x00enemy\x07  weakest?\ud800 "
    assert clean_quoted(text, 800) == clean_line(text, 800) == "Where is the enemy weakest?"
    assert clean_quoted("", 5) == "" and clean_quoted("   \n ", 5) == ""
    # Line separators fold as whitespace; NEL (a control character) goes.
    assert clean_quoted("a\u2028b\u2029c\x85d", 50) == "a b cd"


@pytest.mark.parametrize("bad", [None, 3, ["x"], {"paper": "x"}, b"x"])
def test_clean_quoted_needs_a_string(bad):
    with pytest.raises(ValueError):
        clean_quoted(bad, 10)


def test_plain_text_of_the_limit_is_kept_whole_and_longer_is_cut():
    text = "x" * 160
    assert clean_quoted(text, 160) == text
    assert clean_quoted(text + "y", 160) == text
    # Cut by characters, then trimmed.
    assert clean_quoted("abc def", 4) == "abc"
    assert clean_quoted("abcdef", 0) == ""


def test_quote_marks_and_backslashes_count_twice():
    assert clean_quoted('"' * 10, 10) == '"' * 5
    assert clean_quoted('"' * 10, 11) == '"' * 5
    assert clean_quoted("\\" * 10, 10) == "\\" * 5
    assert clean_quoted('ab"cd', 3) == "ab"          # the quote would make it 4
    assert clean_quoted('ab"cd', 4) == 'ab"'
    assert clean_quoted('ab"cd', 5) == 'ab"c'
    assert clean_quoted('a\\"b', 5) == 'a\\"'
    # Stops at the first that does not fit, not the first that does.
    assert clean_quoted('ab"c', 3) == "ab"


@pytest.mark.parametrize("text", [
    "x" * 900, '"' * 900, "\\" * 900, '"\\' * 450, 'a"' * 450, "a b\t\n" * 300,
    "Weakest at \"r13\": C:\\front\\r13. " * 40, "\x01\x1f\x7f\u2028" * 300 + "z",
    "é" * 900, "\ud800" * 5 + '"' * 900,
])
@pytest.mark.parametrize("limit", [1, 2, 7, 160, 800])
def test_never_over_limit_plus_two_once_quoted(text, limit):
    kept = clean_quoted(text, limit)
    assert len(_quote(kept)) <= limit + 2
    assert len(json.dumps(kept, ensure_ascii=False)) <= limit + 2
    assert kept == kept.strip()


# ---------------------------------------------------------------------------
# adviser_called, adviser_upkeep, upkeep
# ---------------------------------------------------------------------------

def staff(points=20, settings=BOTH_PAY, generals=2, adviser=True):
    """Ardenia with ``generals`` generals who each command a unit, and an
    adviser when ``adviser``; Valmark has neither."""
    units = [U("u1", A, "r02", "g1"), U("u2", A, "r03", "g2"), U("u3", A, "r01"),
             U("u9", B, "r04")]
    roster = {"g1": G("Voss"), "g2": G("Kern")}
    roster = {gid: roster[gid] for gid in list(roster)[:generals]}
    for unit in units:
        if unit.general is not None and unit.general not in roster:
            unit.general = None
    state = world(units, points=(points, 20), settings=settings, generals={A: roster})
    if adviser:
        state.nations[A].adviser = Adviser("Where?", 1, 1)
    return state


def test_no_seat_or_no_adviser_is_never_called():
    assert not adviser_called(staff(adviser=False), CALM, BOTH_PAY, A)
    assert adviser_upkeep(staff(adviser=False), CALM, BOTH_PAY, A) == 0
    state = staff()
    assert not adviser_called(state, CALM, NO_SEAT, A)
    assert adviser_upkeep(state, CALM, NO_SEAT, A) == 0
    assert not adviser_called(state, CALM, BOTH_PAY, B)
    assert not adviser_called(state, CALM, BOTH_PAY, "nobody")


def test_a_free_adviser_is_always_called_and_costs_nothing():
    for settings in (ALL_FREE, GENERALS_PAY):
        state = staff(points=0, settings=settings)
        assert adviser_called(state, CALM, settings, A)
        assert adviser_upkeep(state, CALM, settings, A) == 0
    # A paying adviser whose rule is 0 likewise.
    zero = calm_catalog(adviser_upkeep=0)
    state = staff(points=0)
    assert adviser_called(state, zero, BOTH_PAY, A)
    assert adviser_upkeep(state, zero, BOTH_PAY, A) == 0


def test_a_paying_adviser_of_free_generals():
    state = staff(points=4, settings=ADVISER_PAYS)
    assert payable(state, CALM, ADVISER_PAYS, A) == ["g1", "g2"]
    assert adviser_called(state, CALM, ADVISER_PAYS, A)
    assert adviser_upkeep(state, CALM, ADVISER_PAYS, A) == 4
    assert upkeep(state, CALM, ADVISER_PAYS, A) == 4
    short = staff(points=3, settings=ADVISER_PAYS)
    assert not adviser_called(short, CALM, ADVISER_PAYS, A)
    assert adviser_upkeep(short, CALM, ADVISER_PAYS, A) == 0
    assert upkeep(short, CALM, ADVISER_PAYS, A) == 0


def test_paying_generals_and_a_free_adviser():
    state = staff(points=8, settings=GENERALS_PAY)
    assert adviser_called(state, CALM, GENERALS_PAY, A)
    assert adviser_upkeep(state, CALM, GENERALS_PAY, A) == 0
    assert upkeep(state, CALM, GENERALS_PAY, A) == 8


def test_the_generals_take_the_points_first():
    # Two generals at 4 each and the adviser at 4: 12 pays all.
    state = staff(points=12)
    assert payable(state, CALM, BOTH_PAY, A) == ["g1", "g2"]
    assert adviser_called(state, CALM, BOTH_PAY, A)
    assert adviser_upkeep(state, CALM, BOTH_PAY, A) == 4
    assert upkeep(state, CALM, BOTH_PAY, A) == 12
    # Short by one: both generals are paid, the adviser is not.
    short = staff(points=11)
    assert payable(short, CALM, BOTH_PAY, A) == ["g1", "g2"]
    assert not adviser_called(short, CALM, BOTH_PAY, A)
    assert adviser_upkeep(short, CALM, BOTH_PAY, A) == 0
    assert upkeep(short, CALM, BOTH_PAY, A) == 8
    # 7: one general, 3 left, no adviser.
    seven = staff(points=7)
    assert payable(seven, CALM, BOTH_PAY, A) == ["g1"]
    assert not adviser_called(seven, CALM, BOTH_PAY, A)
    assert upkeep(seven, CALM, BOTH_PAY, A) == 4


def test_with_no_generals_the_adviser_has_the_points():
    state = staff(points=4, generals=0)
    assert payable(state, CALM, BOTH_PAY, A) == []
    assert adviser_called(state, CALM, BOTH_PAY, A)
    assert upkeep(state, CALM, BOTH_PAY, A) == 4
    assert not adviser_called(staff(points=3, generals=0), CALM, BOTH_PAY, A)


def test_negative_points_count_as_none():
    state = staff(points=-5, generals=0)
    assert not adviser_called(state, CALM, BOTH_PAY, A)
    assert upkeep(state, CALM, BOTH_PAY, A) == 0
    assert adviser_called(state, CALM, ALL_FREE, A)


def test_the_rule_sets_the_price():
    cheap = calm_catalog(adviser_upkeep=1)
    state = staff(points=9)
    assert adviser_called(state, cheap, BOTH_PAY, A)
    assert upkeep(state, cheap, BOTH_PAY, A) == 9
    dear = calm_catalog(adviser_upkeep=13)
    assert not adviser_called(staff(points=20), dear, BOTH_PAY, A)
    assert adviser_called(staff(points=21), dear, BOTH_PAY, A)


def test_without_an_adviser_upkeep_is_stage_as():
    for points in (0, 3, 4, 7, 8, 20):
        state = staff(points=points, adviser=False)
        generals = len(payable(state, CALM, BOTH_PAY, A)) * 4
        assert upkeep(state, CALM, BOTH_PAY, A) == generals
        assert upkeep(state, CALM, NO_SEAT, A) == generals
