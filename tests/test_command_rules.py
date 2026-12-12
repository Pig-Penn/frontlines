"""The pure functions of ``frontlines/command.py`` (docs/contracts.md 17.3)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from frontlines import command
from frontlines.command import (
    NAME_MAX_CHARS,
    area,
    check_general_name,
    clean_line,
    find_general,
    has_staff,
    named_regions,
    payable,
    pays_upkeep,
    units_of,
    upkeep,
    uses_command,
)

from command_world import A, B, CALM, FREE, G, MAP, OFF, ONLY_A, PAID, U, calm_catalog, world


def test_command_py_imports_model_only():
    source = open(command.__file__, encoding="utf-8").read()
    imports = [line for line in source.splitlines()
               if line.startswith(("from .", "import frontlines", "from frontlines"))]
    assert imports == ["from .model import Catalog, GameMap, GameState, General, Settings, "
                       "Unit, general_sort_key"]


# ---------------------------------------------------------------------------
# Who has a staff
# ---------------------------------------------------------------------------

def test_staff_and_upkeep_flags():
    assert not uses_command(OFF) and uses_command(PAID)
    assert has_staff(PAID, A) and has_staff(PAID, B)
    assert has_staff(ONLY_A, A) and not has_staff(ONLY_A, B)
    assert not has_staff(OFF, A)
    assert pays_upkeep(PAID, A) and not pays_upkeep(FREE, A)
    assert not pays_upkeep(ONLY_A, B)
    # A list without command on means nothing.
    assert not has_staff(replace(OFF, command_nations=(A,)), A)


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, kept", [
    ("Voss", "Voss"), ("  Voss  ", "Voss"), ("von Kern", "von Kern"),
    ("O'Brien", "O'Brien"), ("St. Cyr", "St. Cyr"), ("Smith-Dorrien", "Smith-Dorrien"),
    ("Jäger", "Jäger"), ("Haig 2", "Haig 2"), ("G", "G"), ("Gx1", "Gx1"),
    ("a" * NAME_MAX_CHARS, "a" * NAME_MAX_CHARS),
])
def test_a_good_name_is_kept_trimmed(name, kept):
    assert check_general_name(name) == kept


@pytest.mark.parametrize("name, words", [
    ("", "must not be empty"), ("   ", "must not be empty"),
    ("a" * (NAME_MAX_CHARS + 1), "at most 24"),
    ("Voss!", "not allowed"), ("Vo_ss", "not allowed"), ("Vo\nss", "not allowed"),
    ("2nd Army", "start with a letter"), ("-Voss", "start with a letter"),
    ("g1", "reads as a general's id"), ("G12", "reads as a general's id"),
    (" g7 ", "reads as a general's id"),
])
def test_a_bad_name_is_refused_with_a_reason(name, words):
    with pytest.raises(ValueError, match=words):
        check_general_name(name)


def test_a_name_must_be_a_string():
    with pytest.raises(ValueError, match="string"):
        check_general_name(3)


# ---------------------------------------------------------------------------
# Lines of text
# ---------------------------------------------------------------------------

def test_clean_line_folds_whitespace_and_trims():
    assert clean_line("  Take r13,\n\tthen   hold it.  ", 300) == "Take r13, then hold it."
    assert clean_line("a\x00b\x07c", 300) == "abc"
    assert clean_line("a\ud800b", 300) == "ab"
    assert clean_line("", 300) == "" and clean_line(" \n ", 300) == ""


def test_clean_line_cuts_then_trims_again():
    assert clean_line("abcde fgh", 6) == "abcde"
    assert clean_line("abc", 3) == "abc"
    assert len(clean_line("x" * 500, 300)) == 300


def test_clean_line_needs_a_string():
    with pytest.raises(ValueError):
        clean_line(None, 300)


# ---------------------------------------------------------------------------
# Finding a general
# ---------------------------------------------------------------------------

def test_find_general_by_id_then_by_name_ignoring_case():
    generals = {"g1": G("Voss"), "g3": G("Kern")}
    assert find_general(generals, "g3") == "g3"
    assert find_general(generals, " g1 ") == "g1"
    assert find_general(generals, "voss") == "g1"
    assert find_general(generals, "  KERN ") == "g3"
    assert find_general(generals, "Haig") is None
    assert find_general(generals, "g2") is None
    assert find_general(None, "Voss") is None and find_general({}, "g1") is None


# ---------------------------------------------------------------------------
# Units, upkeep and who is called
# ---------------------------------------------------------------------------

def staffed(points=(20, 20), settings=PAID, **extra):
    units = [U("u1", A, "r02", "g1"), U("u2", A, "r03", "g2"), U("u3", A, "r03", "g1"),
             U("u4", A, "r01"), U("u5", A, "r02", "g4"), U("u9", B, "r04", "g3")]
    return world(units, points=points, settings=settings, generals={
        A: {"g1": G("Voss"), "g2": G("Kern"), "g4": G("Haig"), "g5": G("Idle")},
        B: {"g3": G("Mott")}}, **extra)


def test_units_of_a_general_by_id():
    state = staffed()
    assert [unit.id for unit in units_of(state, A, "g1")] == ["u1", "u3"]
    assert units_of(state, A, "g5") == []
    assert units_of(state, B, "g1") == []


def test_payable_is_every_general_with_units_when_free():
    state = staffed(points=(0, 0), settings=FREE)
    assert payable(state, CALM, FREE, A) == ["g1", "g2", "g4"]
    assert upkeep(state, CALM, FREE, A) == 0


@pytest.mark.parametrize("points, paid", [
    (20, ["g1", "g2", "g4"]), (12, ["g1", "g2", "g4"]), (11, ["g1", "g2"]),
    (8, ["g1", "g2"]), (7, ["g1"]), (4, ["g1"]), (3, []), (0, []), (-5, [])])
def test_payable_pays_the_oldest_first_from_the_points_held(points, paid):
    state = staffed(points=(points, 20))
    assert payable(state, CALM, PAID, A) == paid
    assert upkeep(state, CALM, PAID, A) == 4 * len(paid)


def test_payable_with_free_upkeep_or_without_a_staff():
    catalog = calm_catalog(general_upkeep=0)
    state = staffed(points=(0, 0))
    assert payable(state, catalog, PAID, A) == ["g1", "g2", "g4"]
    assert upkeep(state, catalog, PAID, A) == 0
    state = staffed(settings=ONLY_A)
    assert payable(state, CALM, ONLY_A, B) == [] and upkeep(state, CALM, ONLY_A, B) == 0
    assert payable(world(settings=OFF), CALM, OFF, A) == []


def test_payable_follows_the_upkeep_rule():
    catalog = calm_catalog(general_upkeep=5)
    state = staffed(points=(14, 20))
    assert payable(state, catalog, PAID, A) == ["g1", "g2"]
    assert upkeep(state, catalog, PAID, A) == 10


def test_payable_numbers_ids_numerically():
    state = world([U("u1", A, "r01", "g10"), U("u2", A, "r01", "g9")],
                  points=(4, 0), generals={A: {"g10": G("Ten"), "g9": G("Nine")}})
    assert payable(state, CALM, PAID, A) == ["g9"]


# ---------------------------------------------------------------------------
# What a general sees
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, named", [
    ("Take r04, then hold.", ["r04"]),
    ("Take R04!", ["r04"]),
    ("r040 and for04 and r04x and xr04", []),
    ("hold dunia!", ["r07"]),
    ("Hold DUNIA and r02.", ["r02", "r07"]),
    ("Dunias are not named, nor xDunia", []),
    ("Dunia2 counts, so does (Dunia)", ["r07"]),
    ("Aldmark Fenmoor r01", ["r01", "r06"]),
    ("", []),
])
def test_named_regions(text, named):
    assert named_regions(MAP, text) == named


def test_area_is_the_steps_around_his_units():
    state = world([U("u1", A, "r02", "g1"), U("u2", A, "r01")],
                  generals={A: {"g1": G("Voss", "Hold.")}})
    assert area(state, MAP, CALM, A, "g1") == ["r01", "r02", "r03", "r04", "r08"]
    assert area(state, MAP, calm_catalog(general_view_steps=0), A, "g1") == ["r02"]
    assert area(state, MAP, calm_catalog(general_view_steps=1), A, "g1") == [
        "r01", "r02", "r03"]


def test_area_adds_each_named_region_and_its_neighbours():
    state = world([U("u1", A, "r08", "g1")],
                  generals={A: {"g1": G("Voss", "Take Dunia.")}})
    assert area(state, MAP, calm_catalog(general_view_steps=0), A, "g1") == [
        "r05", "r07", "r08"]
    # Not two steps around the named region: r04 and r06 are two from r07.
    assert "r04" not in area(state, MAP, calm_catalog(general_view_steps=0), A, "g1")


def test_area_of_a_general_without_units_is_his_named_regions():
    state = world(generals={A: {"g1": G("Voss", "Watch r03")}})
    assert area(state, MAP, CALM, A, "g1") == ["r02", "r03", "r04"]


def test_area_of_an_unknown_general_raises():
    with pytest.raises(ValueError):
        area(world(), MAP, CALM, A, "g1")
