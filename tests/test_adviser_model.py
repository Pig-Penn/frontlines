"""The standing adviser in the settings, the catalog and the state
(docs/contracts.md 17.17, 17.18)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines.mapgen import generate_map
from frontlines.model import (
    ADVISER_RULE_DEFAULTS,
    COLLAPSE_RULE_DEFAULTS,
    COMMAND_RULE_DEFAULTS,
    PEACE_RULE_DEFAULTS,
    DESIGN_RULE_DEFAULTS,
    Adviser,
    Catalog,
    GameState,
    NationState,
    Settings,
    load_default_catalog,
)
from frontlines.setup import initial_state

from command_world import A, B, CALM, FREE, MAP, OFF, PAID, U, world

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STAGE_A = (FIXTURES / "catalog_stagea.json").read_bytes()
NAVAL = (FIXTURES / "catalog_naval.json").read_bytes()
SHIPPED = (Path(__file__).resolve().parent.parent / "frontlines" / "data"
           / "catalog.json").read_bytes()
FULL = load_default_catalog()
EVERYTHING = Settings(seed=1, economy=True, supply=True, tech=True, navy=True)
STAGE_A_GAME = replace(EVERYTHING, command=True, command_nations=(A, B))
SEATED = replace(STAGE_A_GAME, adviser_nations=(A, B), collapse=True, peace=True,
                 designs=True)       # phase 7 stage B's rules stay too

ADVISED = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B),
                   adviser_nations=(A, B), adviser_paid=(A, B))


def written(catalog: Catalog) -> bytes:
    """What storage.atomic_write_json writes."""
    return (json.dumps(catalog.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
            + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def test_the_adviser_lists_are_written_only_when_not_empty():
    for settings in (OFF, PAID, FREE):
        assert not {"adviser_nations", "adviser_paid"} & set(settings.to_dict())
    seat = replace(FREE, adviser_nations=(A,))
    assert seat.to_dict()["adviser_nations"] == [A]
    assert "adviser_paid" not in seat.to_dict()
    data = ADVISED.to_dict()
    assert data["adviser_nations"] == [A, B] and data["adviser_paid"] == [A, B]
    # After command_paid, adviser_paid last.
    keys = list(data)
    assert keys[-4:] == ["command_nations", "command_paid", "adviser_nations",
                         "adviser_paid"]


@pytest.mark.parametrize("settings", [
    OFF, PAID, FREE,
    replace(FREE, adviser_nations=(A,)),
    replace(PAID, adviser_nations=(B,), adviser_paid=(B,)),
    replace(FREE, adviser_nations=(A, B), adviser_paid=(A,)),
    ADVISED,
])
def test_settings_round_trip(settings):
    assert Settings.from_dict(settings.to_dict()) == settings
    assert Settings.from_dict(json.loads(json.dumps(settings.to_dict()))) == settings


def test_a_stage_a_manifest_reads_as_no_adviser():
    settings = Settings.from_dict(PAID.to_dict())
    assert settings.adviser_nations == () and settings.adviser_paid == ()
    assert Settings.from_dict({"seed": 1}).adviser_nations == ()


def test_the_adviser_lists_are_sorted_and_deduplicated():
    settings = Settings.from_dict({"seed": 1, "command": True, "command_nations": [A, B],
                                   "adviser_nations": [B, A, B],
                                   "adviser_paid": [B, B, A]})
    assert settings.adviser_nations == (A, B) and settings.adviser_paid == (A, B)


@pytest.mark.parametrize("data", [
    {"command": True, "command_nations": [A], "adviser_nations": A},
    {"command": True, "command_nations": [A], "adviser_nations": [A, 3]},
    {"command": True, "command_nations": [A], "adviser_nations": [""]},
    {"command": True, "command_nations": [A], "adviser_nations": [A], "adviser_paid": "x"},
    {"command": True, "command_nations": [A], "adviser_nations": [A], "adviser_paid": [None]},
    # An adviser seat needs a staff.
    {"command": True, "command_nations": [A], "adviser_nations": [B]},
    {"adviser_nations": [A]},
    {"command": False, "adviser_nations": [A]},
    # Paid needs the seat.
    {"command": True, "command_nations": [A, B], "adviser_nations": [A],
     "adviser_paid": [B]},
    {"command": True, "command_nations": [A], "adviser_paid": [A]},
])
def test_bad_adviser_settings_are_refused(data):
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, **data})


def test_the_initial_state_needs_no_check_of_its_own():
    state = initial_state(MAP, CALM, replace(FREE, adviser_nations=(A,)))
    assert all(nation.adviser is None for nation in state.nations.values())
    assert all("adviser" not in record for record in state.to_dict()["nations"].values())


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

def test_the_shipped_adviser_rules():
    assert ADVISER_RULE_DEFAULTS == {"adviser_upkeep": 4, "paper_max_chars": 800,
                                     "question_max_chars": 160}
    for key, value in ADVISER_RULE_DEFAULTS.items():
        assert FULL.rules[key] == value and isinstance(FULL.rules[key], int)
    # In their alphabetical places: the file is written key-sorted.
    assert written(FULL) == SHIPPED


def test_rule_falls_back_to_the_defaults():
    data = FULL.to_dict()
    for key in ADVISER_RULE_DEFAULTS:
        del data["rules"][key]
    catalog = Catalog.from_dict(data)
    assert not catalog.has_adviser_content() and catalog.has_command_content()
    for key, value in ADVISER_RULE_DEFAULTS.items():
        assert catalog.rule(key) == value


@pytest.mark.parametrize("key, value", [
    ("adviser_upkeep", -1), ("adviser_upkeep", 2.5), ("adviser_upkeep", True),
    ("paper_max_chars", 0), ("paper_max_chars", 10.5),
    ("question_max_chars", 0), ("question_max_chars", "160"),
])
def test_a_bad_adviser_rule_is_refused(key, value):
    data = FULL.to_dict()
    data["rules"][key] = value
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


@pytest.mark.parametrize("key, value", [
    ("adviser_upkeep", 0), ("paper_max_chars", 1), ("question_max_chars", 1)])
def test_the_smallest_adviser_rules_are_accepted(key, value):
    data = FULL.to_dict()
    data["rules"][key] = value
    assert Catalog.from_dict(data).rule(key) == value


def test_the_stage_a_game_strips_the_adviser_rules_to_the_fixture():
    assert FULL.has_adviser_content()
    stripped = FULL.for_settings(STAGE_A_GAME)
    assert written(stripped) == STAGE_A
    assert not stripped.has_adviser_content()
    assert all(key in stripped.rules for key in COMMAND_RULE_DEFAULTS)
    assert stripped.for_settings(STAGE_A_GAME) is stripped


def test_a_seat_keeps_them_independently_of_tech_and_navy():
    assert FULL.for_settings(SEATED) is FULL
    plain = FULL.for_settings(Settings(seed=1, command=True, command_nations=(A,),
                                       adviser_nations=(A,)))
    assert all(key in plain.rules for key in ADVISER_RULE_DEFAULTS)
    assert all(key in plain.rules for key in COMMAND_RULE_DEFAULTS)
    assert plain.ships == {} and plain.tech == {}
    # One nation's seat is enough.
    assert FULL.for_settings(replace(SEATED, adviser_nations=(B,))) is FULL


def test_command_off_strips_both_to_the_naval_catalog():
    assert written(FULL.for_settings(EVERYTHING)) == NAVAL


def test_the_stage_a_fixture_is_the_catalog_before_this_stage():
    data = json.loads(STAGE_A)
    assert not set(ADVISER_RULE_DEFAULTS) & set(data["rules"])
    assert set(COMMAND_RULE_DEFAULTS) <= set(data["rules"])
    shipped = FULL.to_dict()
    for key in (*ADVISER_RULE_DEFAULTS, *COLLAPSE_RULE_DEFAULTS, *PEACE_RULE_DEFAULTS,
                *DESIGN_RULE_DEFAULTS):
        del shipped["rules"][key]          # phase 7's rules too
    assert shipped == data


# ---------------------------------------------------------------------------
# State and turn file
# ---------------------------------------------------------------------------

def advised_state() -> GameState:
    state = world([U("u1", A, "r02"), U("u9", B, "r04")], settings=ADVISED)
    state.nations[A].adviser = Adviser("Where is the enemy weakest?", 3, 5)
    return state


def test_an_adviser_round_trips():
    state = advised_state()
    data = state.to_dict()
    assert data["nations"][A]["adviser"] == {
        "question": "Where is the enemy weakest?", "appointed_turn": 3, "question_turn": 5}
    assert list(data["nations"][A])[-2:] == ["generals", "adviser"]
    assert "adviser" not in data["nations"][B]
    back = GameState.from_dict(json.loads(json.dumps(data)))
    assert back.nations[A].adviser == Adviser("Where is the enemy weakest?", 3, 5)
    assert back.nations[B].adviser is None
    assert back.to_dict() == data


def test_a_turn_file_without_an_adviser_has_no_key():
    state = world([U("u1", A, "r02")], settings=ADVISED)
    data = state.to_dict()
    assert all("adviser" not in record for record in data["nations"].values())
    # The same bytes as a game without the seat.
    stage_a = world([U("u1", A, "r02")], settings=PAID)
    assert data == stage_a.to_dict()
    assert NationState.from_dict({"production_points": 3}).adviser is None
    assert NationState.from_dict({"production_points": 3, "adviser": None}).adviser is None


def test_copy_copies_the_adviser():
    state = advised_state()
    copied = state.copy()
    copied.nations[A].adviser.question = "Other?"
    copied.nations[A].adviser.question_turn = 9
    assert state.nations[A].adviser == Adviser("Where is the enemy weakest?", 3, 5)
    assert state.nations[A].copy().adviser is not state.nations[A].adviser


@pytest.mark.parametrize("record", [
    "x", [], {}, {"question": 3, "appointed_turn": 1, "question_turn": 1},
    {"appointed_turn": 1, "question_turn": 1},
    {"question": "q", "question_turn": 1},
    {"question": "q", "appointed_turn": -1, "question_turn": 1},
    {"question": "q", "appointed_turn": 1, "question_turn": 1.5},
])
def test_a_bad_adviser_record_is_refused(record):
    with pytest.raises(ValueError):
        NationState.from_dict({"production_points": 3, "adviser": record})


def test_an_adviser_needs_no_game_of_a_particular_shape():
    game_map = generate_map(5)
    settings = Settings(seed=5, command=True, command_nations=tuple(
        sorted(nation.id for nation in game_map.nations)),
        adviser_nations=(game_map.nations[0].id,))
    state = initial_state(game_map, FULL, settings)
    assert all(nation.adviser is None for nation in state.nations.values())
