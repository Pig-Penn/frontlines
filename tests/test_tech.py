"""Tests for phase 5 stage A's data and pure functions (docs/contracts.md
13.1 to 13.4): the tech catalog and its validation, ``Catalog.for_settings``,
the settings key, the nation's tech state and ``frontlines/tech.py``."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from frontlines import tech
from frontlines.model import (
    Catalog,
    GameState,
    NationState,
    Settings,
    TechField,
    TechLevel,
    TechState,
    UnitType,
    load_default_catalog,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CATALOG = load_default_catalog()
PHASE4 = json.loads((FIXTURES / "catalog_phase4.json").read_text(encoding="utf-8"))

ON = Settings(seed=1, economy=True, tech=True)
OFF = Settings(seed=1, economy=True)


def fresh() -> dict:
    return copy.deepcopy(CATALOG.to_dict())


# ---------------------------------------------------------------------------
# The shipped data
# ---------------------------------------------------------------------------

def test_the_default_catalog_has_the_contract_tech_data():
    assert sorted(CATALOG.tech) == ["armor", "artillery", "aviation", "industry", "infantry",
                                    "naval"]                     # naval: stage B (16.3)
    for field_id, record in CATALOG.tech.items():
        assert [(level.year, level.cost) for level in record.levels] == [
            (1925, 300), (1933, 600), (1940, 1000)], field_id
    armor = CATALOG.tech["armor"].levels
    assert [level.unit_bonus for level in armor] == [0.0, 0.1, 0.0]
    industry = CATALOG.tech["industry"].levels
    assert [level.production_bonus for level in industry] == [0.1, 0.1, 0.1]
    assert [level.factory_max_level for level in industry] == [0, 3, 0]
    assert CATALOG.rule("tech_early_mult_per_year") == 0.3
    assert CATALOG.rule("tech_late_discount_per_year") == 0.1
    assert CATALOG.rule("tech_min_price_mult") == 0.5
    assert CATALOG.rule("tech_breakthrough_chance") == 0.5
    assert CATALOG.rule("tech_certain_mult") == 1.5


def test_the_default_catalog_has_the_contract_units():
    assert sorted(CATALOG.units) == [
        "antitank", "artillery", "cavalry", "heavy_tank", "howitzer", "infantry",
        "machinegun", "mechanized", "medium_tank", "motorized", "sp_gun", "tank"]
    assert {uid: (unit.requires, unit.tech_field) for uid, unit in CATALOG.units.items()} == {
        "antitank": ({"artillery": 2}, "artillery"),
        "artillery": ({}, "artillery"),
        "cavalry": ({}, None),
        "heavy_tank": ({"armor": 3}, "armor"),
        "howitzer": ({"artillery": 1}, "artillery"),
        "infantry": ({}, "infantry"),
        "machinegun": ({"infantry": 2}, "infantry"),
        "mechanized": ({"infantry": 3}, "infantry"),
        "medium_tank": ({"armor": 1}, "armor"),
        "motorized": ({"infantry": 1}, "infantry"),
        "sp_gun": ({"artillery": 3}, "artillery"),
        "tank": ({}, "armor"),
    }
    stats = {
        uid: (u.cost, u.build_turns, u.attack, u.defense, u.speed, u.max_strength,
              u.manpower, u.oil, u.steel, u.sight)
        for uid, u in CATALOG.units.items() if u.requires
    }
    assert stats == {
        "motorized": (14, 1, 3, 5, 2, 10, 10, 1, 0, 1),
        "machinegun": (16, 1, 4, 7, 1, 10, 10, 0, 1, 1),
        "mechanized": (24, 2, 5, 8, 2, 12, 10, 2, 2, 1),
        "medium_tank": (38, 3, 10, 6, 2, 14, 6, 3, 3, 1),
        "heavy_tank": (55, 4, 14, 9, 2, 18, 6, 4, 5, 1),
        "howitzer": (26, 2, 10, 1, 1, 6, 6, 0, 2, 1),
        "antitank": (20, 2, 4, 9, 1, 6, 6, 0, 2, 1),
        "sp_gun": (40, 3, 12, 3, 2, 8, 6, 2, 3, 1),
    }
    tank = CATALOG.units["tank"].terrain_attack
    assert CATALOG.units["medium_tank"].terrain_attack == tank
    assert CATALOG.units["heavy_tank"].terrain_attack == tank
    assert CATALOG.units["mechanized"].terrain_attack == {"mountains": 0.6}
    assert CATALOG.units["sp_gun"].terrain_attack == {"forest": 0.8, "mountains": 0.6}


def test_the_catalog_round_trips_and_the_file_keeps_its_format():
    data = CATALOG.to_dict()
    assert Catalog.from_dict(data) == CATALOG
    assert Catalog.from_dict(json.loads(json.dumps(data))).to_dict() == data
    path = Path(__file__).resolve().parent.parent / "frontlines" / "data" / "catalog.json"
    text = path.read_text(encoding="utf-8")
    assert text == json.dumps(json.loads(text), indent=1, sort_keys=True) + "\n"


def test_to_dict_writes_tech_keys_only_when_set():
    infantry = CATALOG.units["infantry"].to_dict()
    assert infantry["field"] == "infantry" and "requires" not in infantry
    assert "field" not in CATALOG.units["cavalry"].to_dict()
    assert CATALOG.units["medium_tank"].to_dict()["requires"] == {"armor": 1}
    levels = CATALOG.to_dict()["tech"]["fields"]["armor"]["levels"]
    assert levels == [{"year": 1925, "cost": 300},
                      {"year": 1933, "cost": 600, "unit_bonus": 0.1},
                      {"year": 1940, "cost": 1000}]
    assert "tech" not in PHASE4 and "tech" not in CATALOG.for_settings(Settings(seed=1)).to_dict()


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def mutate(change) -> dict:
    data = fresh()
    change(data)
    return data


BAD = {
    "requires unknown field": lambda d: d["units"]["motorized"].update(requires={"rockets": 1}),
    "requires level 0": lambda d: d["units"]["motorized"].update(requires={"infantry": 0}),
    "requires too high": lambda d: d["units"]["motorized"].update(requires={"infantry": 4}),
    "requires not a number": lambda d: d["units"]["motorized"].update(requires={"infantry": "1"}),
    "requires not an object": lambda d: d["units"]["motorized"].update(requires=["infantry"]),
    "field unknown": lambda d: d["units"]["infantry"].update(field="rockets"),
    "field not a string": lambda d: d["units"]["infantry"].update(field=3),
    "year fractional": lambda d: d["tech"]["fields"]["armor"]["levels"][0].update(year=1925.5),
    "year a string": lambda d: d["tech"]["fields"]["armor"]["levels"][0].update(year="1925"),
    "cost zero": lambda d: d["tech"]["fields"]["armor"]["levels"][0].update(cost=0),
    "cost fractional": lambda d: d["tech"]["fields"]["armor"]["levels"][0].update(cost=2.5),
    "unit_bonus negative": lambda d: d["tech"]["fields"]["armor"]["levels"][1].update(
        unit_bonus=-0.1),
    "production_bonus negative": lambda d: d["tech"]["fields"]["industry"]["levels"][0].update(
        production_bonus=-1),
    "factory_max_level fractional": lambda d: d["tech"]["fields"]["industry"]["levels"][1].update(
        factory_max_level=2.5),
    "factory_max_level negative": lambda d: d["tech"]["fields"]["industry"]["levels"][1].update(
        factory_max_level=-1),
    "level key unknown": lambda d: d["tech"]["fields"]["armor"]["levels"][0].update(speed=1),
    "no levels": lambda d: d["tech"]["fields"]["armor"].update(levels=[]),
    "no name": lambda d: d["tech"]["fields"]["armor"].pop("name"),
    "levels not a list": lambda d: d["tech"]["fields"]["armor"].update(levels={}),
    "fields not an object": lambda d: d["tech"].update(fields=[]),
    "tech rule negative": lambda d: d["rules"].update(tech_min_price_mult=-0.5),
    "tech rule not a number": lambda d: d["rules"].update(tech_certain_mult="1.5"),
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_a_bad_tech_catalog_is_refused(name):
    with pytest.raises(ValueError):
        Catalog.from_dict(mutate(BAD[name]))


def test_a_catalog_without_tech_still_reads():
    assert Catalog.from_dict(PHASE4).tech == {}


# ---------------------------------------------------------------------------
# for_settings
# ---------------------------------------------------------------------------

def test_for_settings_keeps_the_tech_content_with_tech_on():
    kept = CATALOG.for_settings(ON)            # only the navy leaves (contracts 15.2)
    assert kept.tech == {fid: record for fid, record in CATALOG.tech.items()
                         if fid != "naval"} and kept.units == CATALOG.units
    assert kept.for_settings(ON) is kept


def test_for_settings_strips_the_phase_5_content():
    stripped = CATALOG.for_settings(OFF)
    assert stripped is not CATALOG
    assert list(stripped.units) == ["artillery", "cavalry", "infantry", "tank"]
    assert stripped.tech == {}
    assert all(not unit.requires and unit.tech_field is None
               for unit in stripped.units.values())
    assert not any(key.startswith("tech_") for key in stripped.rules)
    # The original is untouched.
    assert CATALOG.units["tank"].tech_field == "armor"
    assert "medium_tank" in CATALOG.units and "tech_certain_mult" in CATALOG.rules


@pytest.mark.parametrize("settings", [Settings(seed=1), OFF, Settings(seed=1, supply=False)])
def test_for_settings_with_tech_off_is_the_phase_4_catalog_byte_for_byte(settings):
    stripped = CATALOG.for_settings(settings)
    assert stripped.to_dict() == PHASE4
    assert (json.dumps(stripped.to_dict(), indent=1, sort_keys=True) + "\n"
            == (FIXTURES / "catalog_phase4.json").read_text(encoding="utf-8"))
    assert list(stripped.to_dict()["units"]) == list(PHASE4["units"])


def test_for_settings_is_idempotent_and_returns_self_when_nothing_to_strip():
    stripped = CATALOG.for_settings(OFF)
    assert stripped.for_settings(OFF) is stripped
    assert stripped.for_settings(ON) is stripped
    assert Catalog.from_dict(PHASE4).for_settings(ON).to_dict() == PHASE4
    old = Catalog.from_dict(PHASE4)
    assert old.for_settings(OFF) is old


def test_for_settings_does_not_share_units_with_the_original():
    stripped = CATALOG.for_settings(OFF)
    stripped.units["tank"].attack = 99
    stripped.units["cavalry"].terrain_attack["forest"] = 0.0
    assert CATALOG.units["tank"].attack == 8
    assert CATALOG.units["cavalry"].terrain_attack["forest"] == 0.8


def test_tech_content_alone_counts_as_something_to_strip():
    only_rule = Catalog.from_dict(PHASE4)
    only_rule.rules["tech_certain_mult"] = 2.0
    assert only_rule.for_settings(OFF) is not only_rule
    assert "tech_certain_mult" not in only_rule.for_settings(OFF).rules


# ---------------------------------------------------------------------------
# Settings and nation state
# ---------------------------------------------------------------------------

def test_settings_write_tech_only_when_on():
    assert "tech" not in Settings(seed=1).to_dict()
    assert "tech" not in OFF.to_dict()
    assert ON.to_dict()["tech"] is True
    assert Settings.from_dict(ON.to_dict()) == ON
    assert Settings.from_dict(OFF.to_dict()).tech is False


def test_tech_without_economy_is_refused():
    with pytest.raises(ValueError, match="tech needs the economy"):
        Settings.from_dict({"seed": 1, "tech": True})
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, "economy": True, "tech": "yes"})
    assert Settings.from_dict({"seed": 1, "tech": False}).tech is False
    assert tech.uses_tech(Settings(seed=1, tech=True)) is False


def test_nation_state_tech_round_trips_and_is_written_only_when_set():
    plain = NationState(production_points=5)
    assert "tech" not in plain.to_dict() and "research" not in plain.to_dict()
    nation = NationState(
        production_points=5,
        tech={"industry": TechState(2, 17), "armor": TechState()},
        research={"industry": 10, "armor": 0, "artillery": 4})
    data = nation.to_dict()
    assert data["tech"] == {"armor": {"level": 0, "progress": 0},
                            "industry": {"level": 2, "progress": 17}}
    assert list(data["tech"]) == ["armor", "industry"]
    assert data["research"] == {"artillery": 4, "industry": 10}
    back = NationState.from_dict(data)
    assert back.tech == nation.tech
    assert back.research == {"artillery": 4, "industry": 10}
    assert NationState.from_dict(NationState(production_points=1, research={}).to_dict()
                                 ).research == {}
    assert NationState.from_dict(plain.to_dict()) == plain


def test_game_state_copy_does_not_share_tech():
    nation = NationState(production_points=5, tech={"armor": TechState(1, 2)},
                         research={"armor": 3})
    state = GameState(turn=0, date="1918-01", status="running", outcome=None,
                      nations={"a": nation}, owners={}, units={}, build_queue=[],
                      next_unit_seq=1)
    twin = state.copy()
    twin.nations["a"].tech["armor"].progress = 99
    twin.nations["a"].research["armor"] = 50
    assert nation.tech["armor"].progress == 2 and nation.research == {"armor": 3}
    assert GameState.from_dict(state.to_dict()) == state


def test_bad_nation_tech_is_refused():
    with pytest.raises(ValueError):
        NationState.from_dict({"production_points": 1, "tech": {"armor": {"level": -1,
                                                                          "progress": 0}}})
    with pytest.raises(ValueError):
        NationState.from_dict({"production_points": 1, "research": {"armor": 1.5}})


# ---------------------------------------------------------------------------
# tech.py
# ---------------------------------------------------------------------------

def test_year_of():
    assert tech.year_of("1918-01") == 1918
    assert tech.year_of("1940-12") == 1940
    with pytest.raises(ValueError):
        tech.year_of("1918")


@pytest.mark.parametrize("date, level_one_price, level_one_mult", [
    ("1918-01", 930, 310),     # seven years early: 100 + 30 * 7
    ("1923-06", 480, 160),     # two years early
    ("1925-01", 300, 100),     # on time
    ("1928-12", 210, 70),      # three years late
    ("1935-01", 150, 50),      # floor
    ("1960-01", 150, 50),
])
def test_level_prices_for_a_300_point_level_of_1925(date, level_one_price, level_one_mult):
    assert tech.level_price(CATALOG, "armor", 1, date) == level_one_price
    assert (300 * level_one_mult + 99) // 100 == level_one_price


def test_a_1000_point_level_of_1940_in_1933():
    assert tech.level_price(CATALOG, "armor", 3, "1933-05") == 3100


def test_prices_round_up():
    custom = Catalog.from_dict(CATALOG.to_dict())
    custom.tech["armor"].levels[0].cost = 7
    # 7 * 70 / 100 = 4.9 -> 5
    assert tech.level_price(custom, "armor", 1, "1928-01") == 5


def test_a_tech_rule_can_change_the_price():
    custom = Catalog.from_dict(CATALOG.to_dict())
    custom.rules["tech_early_mult_per_year"] = 0.5
    custom.rules["tech_min_price_mult"] = 0.8
    assert tech.level_price(custom, "armor", 1, "1923-01") == 600       # 100 + 50 * 2
    assert tech.level_price(custom, "armor", 1, "1950-01") == 240       # floor 80


def test_next_price_is_none_at_the_top_level():
    assert tech.next_price(CATALOG, "armor", 0, "1925-01") == 300
    assert tech.next_price(CATALOG, "armor", 2, "1933-01") == 1000 * (100 + 30 * 7) // 100
    assert tech.next_price(CATALOG, "armor", 3, "1933-01") is None


def test_unit_bonus():
    levels = {"armor": TechState(2, 0), "infantry": TechState(3, 0)}
    assert tech.unit_bonus(CATALOG, levels, "tank") == pytest.approx(1.1)
    assert tech.unit_bonus(CATALOG, {"armor": TechState(1, 0)}, "tank") == 1.0
    assert tech.unit_bonus(CATALOG, {"armor": TechState(3, 0)}, "tank") == pytest.approx(1.1)
    assert tech.unit_bonus(CATALOG, levels, "cavalry") == 1.0          # no field
    assert tech.unit_bonus(CATALOG, levels, "medium_tank") == pytest.approx(1.1)
    assert tech.unit_bonus(CATALOG, levels, "heavy_tank") == pytest.approx(1.1)
    assert tech.unit_bonus(CATALOG, levels, "infantry") == 1.0         # no bonus in the field
    assert tech.unit_bonus(CATALOG, None, "tank") == 1.0
    assert tech.unit_bonus(CATALOG, {}, "tank") == 1.0


def test_production_pct_and_the_worked_income_example():
    assert tech.production_pct(CATALOG, None) == 100
    assert tech.production_pct(CATALOG, {"industry": TechState(0, 0)}) == 100
    assert tech.production_pct(CATALOG, {"industry": TechState(1, 0)}) == 110
    assert tech.production_pct(CATALOG, {"industry": TechState(2, 0)}) == 120
    assert tech.production_pct(CATALOG, {"industry": TechState(3, 0)}) == 130
    assert tech.production_pct(CATALOG, {"armor": TechState(3, 0)}) == 100
    assert 37 * tech.production_pct(CATALOG, {"industry": TechState(1, 0)}) // 100 == 40


def test_factory_max_level():
    assert tech.factory_max_level(CATALOG, None) == 2
    assert tech.factory_max_level(CATALOG, {"industry": TechState(1, 0)}) == 2
    assert tech.factory_max_level(CATALOG, {"industry": TechState(2, 0)}) == 3
    assert tech.factory_max_level(CATALOG, {"industry": TechState(3, 0)}) == 3


def test_requirement_unmet_names_the_first_missing_field_in_sorted_order():
    assert tech.requirement_unmet(CATALOG, None, "infantry") is None
    assert tech.requirement_unmet(CATALOG, None, "medium_tank") == ("armor", 1)
    levels = {"armor": TechState(1, 0)}
    assert tech.requirement_unmet(CATALOG, levels, "medium_tank") is None
    assert tech.requirement_unmet(CATALOG, levels, "heavy_tank") == ("armor", 3)
    assert tech.requirement_unmet(CATALOG, {"armor": TechState(3, 0)}, "heavy_tank") is None

    custom = Catalog.from_dict(CATALOG.to_dict())
    custom.units["motorized"].requires = {"infantry": 1, "armor": 1}
    assert tech.requirement_unmet(custom, {"infantry": TechState(0, 0)}, "motorized") == (
        "armor", 1)
    assert tech.requirement_unmet(custom, {"armor": TechState(1, 0)}, "motorized") == (
        "infantry", 1)


def test_the_certain_threshold_is_exact():
    price = 300
    pct = tech.pct(CATALOG.rule("tech_certain_mult"))
    assert 450 * 100 >= price * pct
    assert not 449 * 100 >= price * pct


def test_unit_type_dataclass_has_the_tech_attributes():
    unit = UnitType("x", "X", 1, 1, 1, 1, 1, 1, {})
    assert unit.requires == {} and unit.tech_field is None
    assert TechLevel(1925, 300).unit_bonus == 0.0
    assert TechField("armor", "Armor", [TechLevel(1925, 300)]).levels[0].cost == 300
