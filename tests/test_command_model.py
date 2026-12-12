"""Command in the settings, the catalog, the state and the setup
(docs/contracts.md 17.1, 17.2)."""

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
    Catalog,
    GameState,
    General,
    NationState,
    Settings,
    Unit,
    general_sort_key,
    load_default_catalog,
)
from frontlines.setup import initial_state

from command_world import A, B, CALM, FREE, G, MAP, OFF, ONLY_A, PAID, U, world

NAVAL = (Path(__file__).resolve().parent / "fixtures" / "catalog_naval.json").read_bytes()
FULL = load_default_catalog()
EVERYTHING = Settings(seed=1, economy=True, supply=True, tech=True, navy=True)


def written(catalog: Catalog) -> bytes:
    """What storage.atomic_write_json writes."""
    return (json.dumps(catalog.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
            + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def test_command_is_written_only_when_on():
    assert "command" not in OFF.to_dict()
    assert not {"command_nations", "command_paid"} & set(OFF.to_dict())
    data = PAID.to_dict()
    assert data["command"] is True
    assert data["command_nations"] == [A, B] and data["command_paid"] == [A, B]
    assert "command_paid" not in FREE.to_dict()
    assert FREE.to_dict()["command_nations"] == [A, B]
    for settings in (OFF, PAID, FREE, ONLY_A):
        assert Settings.from_dict(settings.to_dict()) == settings
    assert Settings.from_dict({"seed": 1}).command is False


def test_command_lists_are_sorted_and_deduplicated():
    settings = Settings.from_dict({"seed": 1, "command": True,
                                   "command_nations": [B, A, B],
                                   "command_paid": [B, B]})
    assert settings.command_nations == (A, B) and settings.command_paid == (B,)


@pytest.mark.parametrize("data", [
    {"command": "yes"},
    {"command": True},
    {"command": True, "command_nations": []},
    {"command": True, "command_nations": A},
    {"command": True, "command_nations": [A, 3]},
    {"command": True, "command_nations": [""]},
    {"command": True, "command_nations": [A], "command_paid": [B]},
    {"command": True, "command_nations": [A], "command_paid": "x"},
    {"command_nations": [A]},
    {"command": False, "command_nations": [A]},
    {"command_paid": [A]},
])
def test_bad_command_settings_are_refused(data):
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, **data})


def test_command_needs_no_other_setting():
    settings = Settings.from_dict({"seed": 1, "command": True, "command_nations": [A]})
    assert settings.command and not settings.economy and not settings.fog


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

def test_the_shipped_command_rules():
    assert COMMAND_RULE_DEFAULTS == {
        "command_max_generals": 3, "general_upkeep": 4, "directive_max_chars": 300,
        "report_max_chars": 300, "general_view_steps": 2}
    for key, value in COMMAND_RULE_DEFAULTS.items():
        assert FULL.rules[key] == value and isinstance(FULL.rules[key], int)


def test_rule_falls_back_to_the_defaults():
    data = FULL.to_dict()
    for key in COMMAND_RULE_DEFAULTS:
        del data["rules"][key]
    catalog = Catalog.from_dict(data)
    assert not catalog.has_command_content()
    for key, value in COMMAND_RULE_DEFAULTS.items():
        assert catalog.rule(key) == value


@pytest.mark.parametrize("key, value", [
    ("command_max_generals", -1), ("command_max_generals", 1.5),
    ("general_upkeep", -1), ("general_upkeep", 2.5),
    ("directive_max_chars", 0), ("report_max_chars", 0), ("report_max_chars", 10.5),
    ("general_view_steps", -1), ("general_view_steps", True),
])
def test_a_bad_command_rule_is_refused(key, value):
    data = FULL.to_dict()
    data["rules"][key] = value
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


@pytest.mark.parametrize("key, value", [
    ("command_max_generals", 0), ("general_upkeep", 0), ("directive_max_chars", 1),
    ("report_max_chars", 1), ("general_view_steps", 0)])
def test_the_smallest_command_rules_are_accepted(key, value):
    data = FULL.to_dict()
    data["rules"][key] = value
    assert Catalog.from_dict(data).rule(key) == value


def test_command_off_strips_the_command_rules_to_the_naval_catalog():
    assert FULL.has_command_content()
    stripped = FULL.for_settings(EVERYTHING)
    assert written(stripped) == NAVAL
    assert not stripped.has_command_content()
    assert stripped.for_settings(EVERYTHING) is stripped


def test_command_on_keeps_them_and_strips_tech_and_navy_independently():
    # With an adviser seat too, so the stage B rules stay as well (17.17).
    on = replace(EVERYTHING, command=True, command_nations=(A,), adviser_nations=(A,),
                 collapse=True, peace=True, designs=True)      # phase 7's rules stay too
    assert FULL.for_settings(on) is FULL
    tech_off = FULL.for_settings(replace(on, tech=False))
    assert all(key in tech_off.rules for key in COMMAND_RULE_DEFAULTS)
    assert tech_off.tech == {} and tech_off.ships
    plain = FULL.for_settings(Settings(seed=1, command=True, command_nations=(A,)))
    assert all(key in plain.rules for key in COMMAND_RULE_DEFAULTS)
    assert plain.ships == {} and plain.tech == {}
    # Off removes them whatever else is on.
    for settings in (Settings(seed=1), replace(EVERYTHING, navy=False)):
        assert not FULL.for_settings(settings).has_command_content()


def test_the_naval_fixture_is_the_catalog_before_this_stage():
    data = json.loads(NAVAL)
    assert not set(COMMAND_RULE_DEFAULTS) & set(data["rules"])
    shipped = FULL.to_dict()
    for key in (*COMMAND_RULE_DEFAULTS, *ADVISER_RULE_DEFAULTS,
                *COLLAPSE_RULE_DEFAULTS, *PEACE_RULE_DEFAULTS, *DESIGN_RULE_DEFAULTS):
        del shipped["rules"][key]
    assert shipped == data


# ---------------------------------------------------------------------------
# State and turn file
# ---------------------------------------------------------------------------

def test_general_sort_key():
    assert general_sort_key("g1") == 1 and general_sort_key("g12") == 12
    assert sorted(["g10", "g9", "g1"], key=general_sort_key) == ["g1", "g9", "g10"]
    for bad in ("G1", "g", "u1", "g1x", 3, None):
        with pytest.raises(ValueError):
            general_sort_key(bad)


def test_a_unit_writes_general_only_when_set():
    assert "general" not in U("u1", A, "r01").to_dict()
    data = U("u1", A, "r01", "g2").to_dict()
    assert data["general"] == "g2"
    assert Unit.from_dict(data) == U("u1", A, "r01", "g2")
    assert Unit.from_dict({**data, "general": None}).general is None
    with pytest.raises(ValueError):
        Unit.from_dict({**data, "general": "x2"})


def test_a_nation_writes_generals_only_with_a_staff():
    assert "generals" not in NationState(20).to_dict()
    assert NationState(20, generals={}).to_dict()["generals"] == {}
    nation = NationState(20, generals={"g10": G("Ten", "Hold r02.", 3, 5),
                                       "g2": G("Two")})
    data = nation.to_dict()
    assert list(data["generals"]) == ["g2", "g10"]
    assert data["generals"]["g10"] == {"name": "Ten", "directive": "Hold r02.",
                                       "appointed_turn": 3, "directive_turn": 5}
    again = NationState.from_dict(data)
    assert again == nation and list(again.generals) == ["g2", "g10"]
    assert NationState.from_dict({"production_points": 1}).generals is None


@pytest.mark.parametrize("generals", [
    {"x1": {"name": "Voss", "directive": "Hold.", "appointed_turn": 1, "directive_turn": 1}},
    {"g1": {"name": "", "directive": "Hold.", "appointed_turn": 1, "directive_turn": 1}},
    {"g1": {"name": "Voss", "directive": 3, "appointed_turn": 1, "directive_turn": 1}},
    {"g1": {"name": "Voss", "directive": "Hold.", "appointed_turn": -1, "directive_turn": 1}},
    {"g1": {"name": "Voss", "directive": "Hold.", "appointed_turn": 1}},
    {"g1": {"name": "Voss", "directive": "Hold.", "appointed_turn": 1, "directive_turn": 1},
     "g2": {"name": "VOSS", "directive": "Hold.", "appointed_turn": 1, "directive_turn": 1}},
    [],
])
def test_bad_generals_are_refused(generals):
    with pytest.raises(ValueError):
        NationState.from_dict({"production_points": 1, "generals": generals})


def test_the_state_round_trips_with_generals():
    state = world([U("u1", A, "r02", "g1"), U("u2", A, "r01"), U("u3", B, "r05", "g2")],
                  generals={A: {"g1": G("Voss", "Take r04.", 2, 3)}, B: {"g2": G("Mott")}},
                  next_general_seq=5)
    data = state.to_dict()
    assert data["next_general_seq"] == 5
    assert data["nations"][A]["generals"]["g1"]["directive"] == "Take r04."
    assert data["units"][0]["general"] == "g1" and "general" not in data["units"][1]
    again = GameState.from_dict(json.loads(json.dumps(data)))
    assert again == state
    assert again.to_dict() == data


def test_a_state_without_a_staff_writes_no_command_keys():
    state = world([U("u1", A, "r02")], settings=OFF)
    data = state.to_dict()
    assert "next_general_seq" not in data
    assert all("generals" not in nation for nation in data["nations"].values())
    assert GameState.from_dict(data).next_general_seq == 1
    # One nation with a staff is enough for the counter.
    assert "next_general_seq" in world(settings=ONLY_A).to_dict()


@pytest.mark.parametrize("general, nation_generals", [
    ("g9", {"g1": G("Voss")}),     # not a general at all
    ("g1", None),                  # the nation has no staff
    ("g2", {"g1": G("Voss")}),     # g2 is the enemy's
])
def test_a_unit_under_someone_elses_general_is_refused(general, nation_generals):
    state = world([U("u1", A, "r02")], settings=PAID,
                  generals={B: {"g2": G("Mott")}})
    state.nations[A].generals = nation_generals
    data = state.to_dict()
    data["units"][0]["general"] = general
    with pytest.raises(ValueError, match="general"):
        GameState.from_dict(data)


def test_copy_copies_the_generals():
    state = world([U("u1", A, "r02", "g1")], generals={A: {"g1": G("Voss")}},
                  next_general_seq=4)
    copy = state.copy()
    assert copy == state and copy.next_general_seq == 4
    copy.nations[A].generals["g1"].directive = "Attack."
    copy.nations[A].generals["g2"] = G("Kern")
    copy.units["u1"].general = None
    assert state.nations[A].generals == {"g1": G("Voss")}
    assert state.units["u1"].general == "g1"


def test_general_writes_its_four_keys():
    general = General("Voss", "Take r13.", 3, 5)
    assert general.to_dict() == {"name": "Voss", "directive": "Take r13.",
                                 "appointed_turn": 3, "directive_turn": 5}
    assert General.from_dict(general.to_dict()) == general


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

def test_turn_zero_with_command_has_empty_staffs():
    state = initial_state(MAP, CALM, ONLY_A)
    assert state.nations[A].generals == {} and state.nations[B].generals is None
    assert all(unit.general is None for unit in state.units.values())
    assert state.next_general_seq == 1
    data = state.to_dict()
    assert data["nations"][A]["generals"] == {} and "generals" not in data["nations"][B]
    assert data["next_general_seq"] == 1


def test_turn_zero_without_command_is_unchanged():
    game_map = generate_map(5, 30)
    off = initial_state(game_map, FULL, Settings(seed=5)).to_dict()
    assert "next_general_seq" not in off
    on = initial_state(game_map, FULL, Settings(seed=5, command=True,
                                                command_nations=(A, B))).to_dict()
    nations = [nation.id for nation in game_map.nations]
    for nation_id in nations:
        assert on["nations"][nation_id].get("generals") == (
            {} if nation_id in (A, B) else None)


def test_a_staff_for_a_nation_not_on_the_map_is_refused():
    with pytest.raises(ValueError, match="command_nations"):
        initial_state(MAP, CALM, Settings(seed=1, command=True,
                                          command_nations=(A, "zembla")))
