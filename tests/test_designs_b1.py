"""Leader-designed units, part B1: settings, catalog, state, ``designs.py``,
the ``design`` and ``retire_design`` keys, builds of designs and the schema
(docs/contracts.md 19.1 to 19.4). The engine and fog are in
``test_designs_b1_engine.py``."""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from frontlines import designs
from frontlines.designs import (
    base_points2,
    by_number,
    can_be_base,
    cap2,
    design_cost,
    live,
    next_design_id,
    points2,
    show_points,
    stat_cap,
    strength_floor,
    with_designs,
)
from frontlines.model import (
    DESIGN_RULE_DEFAULTS,
    Catalog,
    Design,
    GameState,
    NationState,
    Settings,
    TechState,
    load_default_catalog,
)
from frontlines.orders import schema_for, validate_orders

from command_world import A, B, CALM, MAP
from designs_world import DESIGNS, FORTRESS, NO_DESIGNS, TANK12, design, dstate

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PHASE7A = (FIXTURES / "catalog_phase7a.json").read_bytes()
FULL = load_default_catalog()
EVERYTHING = Settings(seed=1, economy=True, supply=True, tech=True, navy=True,
                      command=True, command_nations=(A, B), adviser_nations=(A, B),
                      collapse=True, peace=True)
ALL_ON = replace(EVERYTHING, designs=True)


def written(catalog: Catalog) -> bytes:
    return (json.dumps(catalog.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
            + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# 19.1 settings
# ---------------------------------------------------------------------------

def test_designs_is_written_only_when_on_and_after_peace():
    assert "designs" not in EVERYTHING.to_dict()
    data = ALL_ON.to_dict()
    assert data["designs"] is True
    assert list(data)[-3:] == ["collapse", "peace", "designs"]
    assert list(DESIGNS.to_dict())[-1] == "designs"
    keys = sorted(data)
    assert keys[keys.index("designs") - 1] == "deadline_s"
    assert keys[keys.index("designs") + 1] == "economy"


@pytest.mark.parametrize("settings", [EVERYTHING, ALL_ON, DESIGNS, NO_DESIGNS])
def test_settings_round_trip(settings):
    assert Settings.from_dict(json.loads(json.dumps(settings.to_dict()))) == settings


def test_an_old_manifest_reads_as_designs_off():
    assert Settings.from_dict(EVERYTHING.to_dict()).designs is False
    assert Settings.from_dict({"seed": 1}).designs is False


@pytest.mark.parametrize("data", [
    {"seed": 1, "designs": True},
    {"seed": 1, "economy": True, "designs": True},
    {"seed": 1, "economy": True, "tech": False, "designs": True},
])
def test_designs_needs_the_economy_and_tech(data):
    with pytest.raises(ValueError, match="^designs needs the economy and tech$"):
        Settings.from_dict(data)


def test_designs_must_be_a_boolean():
    with pytest.raises(ValueError):
        Settings.from_dict({"seed": 1, "economy": True, "tech": True, "designs": 1})


# ---------------------------------------------------------------------------
# 19.1 catalog
# ---------------------------------------------------------------------------

def test_the_shipped_catalog_holds_the_six_rules():
    path = Path(__file__).resolve().parent.parent / "frontlines" / "data" / "catalog.json"
    raw = path.read_bytes()
    rules = json.loads(raw)["rules"]
    for key, value in DESIGN_RULE_DEFAULTS.items():
        assert rules[key] == value and type(rules[key]) is type(value)
    keys = list(rules)
    assert keys[keys.index("design_cost") - 1] == "damage_scale"
    assert keys[keys.index("design_stat_mult") + 1] == "directive_max_chars"
    assert written(FULL) == raw                     # round trip, byte for byte


def test_for_settings_strips_the_design_rules_alone():
    assert FULL.has_designs_content()
    assert FULL.for_settings(ALL_ON) is FULL
    off = FULL.for_settings(EVERYTHING)
    assert not off.has_designs_content()
    assert set(off.rules) == set(FULL.rules) - set(DESIGN_RULE_DEFAULTS)
    assert off.ships and off.tech and off.units == FULL.units
    assert off.for_settings(EVERYTHING) is off                       # idempotent
    # Tech or the economy off takes them too, whatever designs says.
    for settings in (replace(ALL_ON, tech=False), Settings(seed=1, designs=True)):
        assert not FULL.for_settings(settings).has_designs_content()
    # Each other group goes on its own with designs on.
    no_peace = FULL.for_settings(replace(ALL_ON, peace=False))
    assert no_peace.has_designs_content() and not no_peace.has_peace_content()


def test_a_default_game_without_designs_is_the_stage_a_catalog_byte_for_byte():
    assert written(FULL.for_settings(EVERYTHING)) == PHASE7A


def test_the_older_fixtures_still_match_with_designs_off():
    stage_a = (FIXTURES / "catalog_stagea.json").read_bytes()
    phase6 = (FIXTURES / "catalog_phase6.json").read_bytes()
    naval = Settings(seed=1, economy=True, supply=True, tech=True, navy=True)
    assert written(FULL.for_settings(replace(naval, command=True,
                                             command_nations=(A, B)))) == stage_a
    assert written(FULL.for_settings(replace(
        naval, command=True, command_nations=(A, B), adviser_nations=(A, B)))) == phase6


def test_the_rules_fall_back_to_their_defaults():
    bare = Catalog.from_dict(json.loads(PHASE7A))
    for key, value in DESIGN_RULE_DEFAULTS.items():
        assert bare.rule(key) == value


@pytest.mark.parametrize("rule, value", [
    ("design_cost", -1), ("design_cost", 2.5),
    ("design_max_live", 0), ("design_max_live", 1.5),
    ("design_name_max_chars", 0), ("design_name_max_chars", 41),
    ("design_name_max_chars", 10.5),
    ("design_points_per_level", -1), ("design_points_per_level", 0.5),
    ("design_speed_points", -1), ("design_speed_points", 1.5),
    ("design_stat_mult", 0.9), ("design_stat_mult", 3.1), ("design_stat_mult", True),
])
def test_a_rule_outside_its_range_is_refused(rule, value):
    data = copy.deepcopy(FULL.to_dict())
    data["rules"][rule] = value
    with pytest.raises(ValueError):
        Catalog.from_dict(data)


def test_a_rule_at_the_edge_is_kept_whole():
    data = copy.deepcopy(FULL.to_dict())
    data["rules"].update(design_cost=0, design_max_live=1, design_name_max_chars=40,
                         design_points_per_level=0, design_speed_points=0,
                         design_stat_mult=3)
    catalog = Catalog.from_dict(data)
    assert catalog.rule("design_stat_mult") == 3
    assert isinstance(catalog.rule("design_stat_mult"), int)
    data["rules"].update(design_name_max_chars=1, design_stat_mult=1)
    assert Catalog.from_dict(data).rule("design_name_max_chars") == 1


@pytest.mark.parametrize("where, type_id", [
    ("units", "ardenia_d1"), ("units", "x_d12"), ("ships", "valmark_d3")])
def test_an_id_of_the_design_form_is_reserved(where, type_id):
    data = copy.deepcopy(FULL.to_dict())
    record = next(iter(data[where].values()))
    data[where][type_id] = copy.deepcopy(record)
    with pytest.raises(ValueError, match=f"^unit type id {type_id} is reserved for designs$"):
        Catalog.from_dict(data)


def test_no_default_id_has_the_design_form():
    for type_id in list(FULL.units) + list(FULL.ships):
        assert not designs.is_design_id(type_id)
    data = copy.deepcopy(FULL.to_dict())
    data["units"]["tank_d0"] = copy.deepcopy(data["units"]["tank"])   # d0 is not a design
    assert "tank_d0" in Catalog.from_dict(data).units


# ---------------------------------------------------------------------------
# 19.2 state
# ---------------------------------------------------------------------------

def test_initial_state_gives_every_nation_an_empty_dict_only_with_designs():
    on = dstate()
    assert all(nation.designs == {} for nation in on.nations.values())
    off = dstate(NO_DESIGNS)
    assert all(nation.designs is None for nation in off.nations.values())
    assert "designs" not in off.to_dict()["nations"][A]


def test_designs_is_the_nations_last_key_and_round_trips():
    state = dstate(designs={A: {"ardenia_d10": design(name="Later", turn=4),
                                "ardenia_d2": design(retired=3)}})
    state.nations[A].adviser = None
    data = state.to_dict()
    assert list(data["nations"][A])[-1] == "designs"
    assert list(data["nations"][A]["designs"]) == ["ardenia_d2", "ardenia_d10"]
    assert data["nations"][B]["designs"] == {}
    assert data["nations"][A]["designs"]["ardenia_d2"] == {
        "attack": 12, "base": "tank", "cost": 30, "defense": 1, "max_strength": 12,
        "name": "Assault tank", "retired": 3, "speed": 2, "turn": 1}
    assert data["nations"][A]["designs"]["ardenia_d10"]["retired"] is None
    again = GameState.from_dict(json.loads(json.dumps(data)))
    assert again.to_dict() == data
    assert again.nations[A].designs["ardenia_d2"] == design(retired=3)


def test_the_designs_key_comes_after_the_adviser():
    from frontlines.model import Adviser
    nation = NationState(production_points=1, adviser=Adviser(question="Q", appointed_turn=1,
                                                                 question_turn=1),
                         designs={})
    assert list(nation.to_dict())[-2:] == ["adviser", "designs"]


def test_a_stage_a_turn_file_reads_and_writes_unchanged():
    data = dstate(NO_DESIGNS).to_dict()
    state = GameState.from_dict(data)
    assert all(nation.designs is None for nation in state.nations.values())
    assert state.to_dict() == data


def test_copy_copies_the_dict_and_each_design():
    state = dstate(designs={A: {"ardenia_d1": design()}})
    other = state.copy()
    other.nations[A].designs["ardenia_d1"].retired = 5
    other.nations[A].designs["ardenia_d2"] = design(name="Other")
    assert state.nations[A].designs == {"ardenia_d1": design()}


def _state_data(**changes) -> dict:
    data = dstate(designs={A: {"ardenia_d1": design()}}).to_dict()
    record = data["nations"][A]["designs"]["ardenia_d1"]
    for key, value in changes.items():
        if value is KeyError:
            del record[key]
        else:
            record[key] = value
    return data


@pytest.mark.parametrize("changes", [
    {"name": KeyError}, {"base": KeyError}, {"attack": KeyError}, {"defense": KeyError},
    {"speed": KeyError}, {"max_strength": KeyError}, {"cost": KeyError},
    {"turn": KeyError}, {"retired": KeyError},
    {"name": 5}, {"name": ""}, {"base": 5}, {"attack": "12"}, {"attack": 12.5},
    {"defense": True}, {"cost": -1}, {"turn": "1"}, {"retired": "3"},
    {"speed": 3}, {"speed": 0}, {"attack": 0}, {"defense": 0}, {"max_strength": 0},
    {"base": "valmark_d1"}, {"retired": 0},
])
def test_a_bad_design_record_is_refused(changes):
    with pytest.raises(ValueError):
        GameState.from_dict(_state_data(**changes))


@pytest.mark.parametrize("design_id", ["valmark_d1", "ardenia_d0", "tank", "ardenia_d01",
                                       "ardenia-d1"])
def test_a_design_id_that_is_not_this_nations_is_refused(design_id):
    data = _state_data()
    record = data["nations"][A]["designs"].pop("ardenia_d1")
    data["nations"][A]["designs"][design_id] = record
    with pytest.raises(ValueError):
        GameState.from_dict(data)


def test_designs_must_be_an_object():
    data = _state_data()
    data["nations"][A]["designs"] = []
    with pytest.raises(ValueError):
        GameState.from_dict(data)


def test_a_record_is_not_checked_against_the_caps():
    # A catalog edit must not make an old run unreadable.
    data = _state_data(attack=99, cost=1)
    assert GameState.from_dict(data).nations[A].designs["ardenia_d1"].attack == 99


def test_a_base_the_catalog_lacks_is_refused_where_the_catalog_is():
    state = dstate(designs={A: {"ardenia_d1": design(base="zeppelin")}})
    state = GameState.from_dict(state.to_dict())        # the state alone cannot tell
    with pytest.raises(ValueError, match="zeppelin"):
        with_designs(CALM, state)


def test_ids_count_from_the_largest_retired_included():
    assert next_design_id(A, {}) == "ardenia_d1"
    assert next_design_id(A, None) == "ardenia_d1"
    taken = {"ardenia_d1": design(), "ardenia_d3": design(retired=2)}
    assert next_design_id(A, taken) == "ardenia_d4"
    assert designs.design_id(B, 7) == "valmark_d7"
    assert sorted(["ardenia_d10", "valmark_d1", "ardenia_d9"], key=by_number) == [
        "ardenia_d9", "ardenia_d10", "valmark_d1"]
    assert live({"ardenia_d10": design(), "ardenia_d2": design(),
                 "ardenia_d3": design(retired=4)}) == ["ardenia_d2", "ardenia_d10"]
    assert live(None) == []


# ---------------------------------------------------------------------------
# 19.3 the arithmetic
# ---------------------------------------------------------------------------

def tech_at(field_id: str, level: int) -> dict:
    return {field_id: TechState(level=level)}


def test_points2_and_show_points():
    assert points2(8, 5, 2, 12, 4) == 46                 # tank: 23 points
    assert points2(3, 5, 1, 10, 4) == 26                 # infantry: 13
    assert points2(3, 5, 1, 11, 4) == 27
    assert points2(3, 5, 2, 10, 0) == 26
    assert show_points(46) == "23" and show_points(27) == "13.5"
    assert show_points(0) == "0" and show_points(1) == "0.5"
    assert base_points2(CALM.units["tank"], CALM) == 46
    assert base_points2(CALM.units["cavalry"], CALM) == 28


@pytest.mark.parametrize("base, field_id, expected", [
    ("tank", "armor", [46, 48, 50, 52]),           # no requirement
    ("medium_tank", "armor", [54, 54, 56, 58]),    # needs armor 1: from there
    ("heavy_tank", "armor", [72, 72, 72, 72]),     # needs armor 3
    ("infantry", "infantry", [26, 28, 30, 32]),
])
def test_cap2_at_levels_0_to_3(base, field_id, expected):
    assert [cap2(CALM, tech_at(field_id, level), CALM.units[base])
            for level in range(4)] == expected


def test_cap2_gives_cavalry_nothing_extra_and_reads_the_rule():
    cavalry = CALM.units["cavalry"]
    assert cavalry.tech_field is None
    assert [cap2(CALM, tech_at("infantry", level), cavalry) for level in range(4)] == [28] * 4
    assert cap2(CALM, None, CALM.units["tank"]) == 46
    generous = Catalog.from_dict(CALM.to_dict())
    generous.rules["design_points_per_level"] = 3
    assert cap2(generous, tech_at("armor", 2), CALM.units["tank"]) == 46 + 12
    # Another field's level does not count.
    assert cap2(CALM, tech_at("infantry", 3), CALM.units["tank"]) == 46


def test_stat_cap_and_strength_floor():
    assert stat_cap(CALM, 5) == 7 and stat_cap(CALM, 7) == 10
    assert stat_cap(CALM, 8) == 12 and stat_cap(CALM, 10) == 15
    infantry = CALM.units["infantry"]
    assert strength_floor(replace(infantry, max_strength=6)) == 3
    assert strength_floor(replace(infantry, max_strength=9)) == 5
    assert strength_floor(infantry) == 5


def test_design_cost_rounds_up():
    tank = CALM.units["tank"]
    infantry = CALM.units["infantry"]
    assert design_cost(tank, 46, 46) == 30
    assert design_cost(tank, 47, 46) == 31          # 30.65
    assert design_cost(tank, 44, 46) == 29          # 28.7
    assert design_cost(infantry, 27, 26) == 11      # 10.4
    assert design_cost(infantry, 26, 26) == 10
    assert design_cost(replace(infantry, cost=0), 30, 26) == 0


def test_can_be_base():
    for type_id in CALM.units:
        assert can_be_base(CALM, type_id)
    for type_id in ("battleship", "ardenia_d1", "nothing", 5, None):
        assert not can_be_base(CALM, type_id)
    odd = Catalog.from_dict(CALM.to_dict())
    odd.units["infantry"] = replace(odd.units["infantry"], attack=2.5)
    odd.units["tank"] = replace(odd.units["tank"], speed=3)
    assert not can_be_base(odd, "infantry") and not can_be_base(odd, "tank")


def test_unit_type_takes_the_stats_and_keeps_the_rest():
    made = designs.unit_type("ardenia_d1", design(base="medium_tank", attack=15,
                                                  defense=1, speed=1, max_strength=9,
                                                  cost=25), CALM)
    base = CALM.units["medium_tank"]
    assert (made.id, made.name, made.attack, made.defense, made.speed, made.max_strength,
            made.cost) == ("ardenia_d1", "Assault tank", 15, 1, 1, 9, 25)
    for key in ("build_turns", "terrain_attack", "sight", "manpower", "oil", "steel",
                "requires", "tech_field"):
        assert getattr(made, key) == getattr(base, key)


# ---------------------------------------------------------------------------
# 19.3 the merged catalog
# ---------------------------------------------------------------------------

def test_with_designs_returns_the_catalog_itself_without_a_design():
    assert with_designs(CALM, dstate()) is CALM
    assert with_designs(CALM, dstate(NO_DESIGNS)) is CALM


def test_with_designs_merges_in_order_retired_kept_and_is_idempotent():
    state = dstate(designs={
        B: {"valmark_d1": design(name="B one")},
        A: {"ardenia_d10": design(name="Ten"), "ardenia_d2": design(retired=2)}})
    merged = with_designs(CALM, state)
    assert merged is not CALM and list(CALM.units) == list(load_default_catalog().units)
    assert list(merged.units) == list(CALM.units) + ["ardenia_d2", "ardenia_d10",
                                                      "valmark_d1"]
    assert merged.units["ardenia_d2"].attack == 12               # retired, still there
    assert merged.units["valmark_d1"].name == "B one"
    again = with_designs(merged, state)
    assert again == merged and list(again.units) == list(merged.units)
    assert merged.rules is CALM.rules or merged.rules == CALM.rules
    assert merged.buildable("ardenia_d10").cost == 30


# ---------------------------------------------------------------------------
# 19.4 the design key
# ---------------------------------------------------------------------------

def orders_of(state, raw, settings=DESIGNS, nation_id=A, catalog=CALM):
    return validate_orders(state, MAP, catalog, settings, nation_id, raw)


def reasons(rejections) -> list[str]:
    return [item["reason"] for item in rejections]


@pytest.mark.parametrize("value", [None, [], "", "none", " NONE ", "None"])
@pytest.mark.parametrize("settings", [DESIGNS, NO_DESIGNS])
def test_no_design_values_are_no_design(value, settings):
    valid, rejected = orders_of(dstate(settings), {"design": value})
    assert valid.design is None and rejected == []


def test_absent_is_no_design():
    valid, rejected = orders_of(dstate(), {})
    assert valid.design is None and rejected == []


@pytest.mark.parametrize("value", [[TANK12], TANK12, "tank", 5])
def test_a_design_without_designs_in_play_is_refused(value):
    valid, rejected = orders_of(dstate(NO_DESIGNS), {"design": value})
    assert valid.design is None
    assert rejected == [{"order": {"design": value},
                         "reason": "there are no designs in this game; the design was ignored"}]


@pytest.mark.parametrize("value", [5, "tank", True, 1.5])
def test_a_design_that_is_not_a_list_or_an_object(value):
    valid, rejected = orders_of(dstate(), {"design": value})
    assert valid.design is None
    assert rejected == [{"order": {"design": value}, "reason":
                         "design must be a list holding one design, or []; it was ignored"}]


def test_a_bare_object_is_one_design():
    valid, rejected = orders_of(dstate(), {"design": dict(TANK12)})
    assert rejected == [] and valid.design == design()


def test_only_the_first_item_counts():
    second = dict(FORTRESS)
    valid, rejected = orders_of(dstate(), {"design": [TANK12, second, "x"]})
    assert valid.design == design()
    assert rejected == [
        {"order": {"design": second}, "reason": "one design a turn; this one was ignored"},
        {"order": {"design": "x"}, "reason": "one design a turn; this one was ignored"}]
    # A refused first item does not let the second in.
    bad = dict(TANK12, attack=99)
    valid, rejected = orders_of(dstate(), {"design": [bad, FORTRESS]})
    assert valid.design is None and len(rejected) == 2
    assert rejected[1]["reason"] == "one design a turn; this one was ignored"


@pytest.mark.parametrize("item", ["Assault tank", 5, None, ["a"]])
def test_an_item_that_is_not_an_object(item):
    valid, rejected = orders_of(dstate(), {"design": [item]})
    assert valid.design is None
    assert rejected == [{"order": {"design": item}, "reason":
                         "a design must be an object with name, base, attack, defense, "
                         "speed and max_strength; it was ignored"}]


@pytest.mark.parametrize("key", ["name", "base", "attack", "defense", "speed",
                                 "max_strength"])
def test_a_missing_key_names_the_first(key):
    item = {k: v for k, v in TANK12.items() if k != key}
    if key == "name":
        del item["attack"]                     # name is still the first missing
    _, rejected = orders_of(dstate(), {"design": [item]})
    assert reasons(rejected) == [
        f"a design needs name, base, attack, defense, speed and max_strength; {key} is missing"]


def test_max_is_read_as_max_strength_when_absent():
    item = {k: v for k, v in TANK12.items() if k != "max_strength"}
    item["max"] = 12
    valid, rejected = orders_of(dstate(), {"design": [item]})
    assert rejected == [] and valid.design == design()
    item = dict(TANK12, max=99)               # max_strength present wins
    valid, rejected = orders_of(dstate(), {"design": [item]})
    assert rejected == [] and valid.design.max_strength == 12


def test_other_keys_are_ignored_and_the_name_trimmed():
    valid, rejected = orders_of(dstate(), {"design": [dict(TANK12, id="x", cost=1,
                                                           name="  Assault tank ")]})
    assert rejected == [] and valid.design == design()


TANK = {k: v for k, v in TANK12.items()}


@pytest.mark.parametrize("name, reason", [
    (5, "a design's name must be a string"),
    (None, "a design's name must be a string"),
    ("   ", "a design's name must not be empty"),
    ("A" * 25, 'the name "' + "A" * 25 + '" is 25 characters long; a design\'s name has '
               "at most 24"),
    ("Tank!", 'the name "Tank!" has characters that are not allowed; use only letters, '
              "digits, spaces and - ' ."),
    ("heavy_tank", 'the name "heavy_tank" has characters that are not allowed; use only '
                   "letters, digits, spaces and - ' ."),
    ("1st tank", 'the name "1st tank" must start with a letter'),
    ("-tank", 'the name "-tank" must start with a letter'),
    ("Tank", 'the name "Tank" reads as an id; give a name such as Assault tank'),
    ("INFANTRY", 'the name "INFANTRY" reads as an id; give a name such as Assault tank'),
    ("Machinegun", 'the name "Machinegun" reads as an id; give a name such as Assault tank'),
    ("assault TANK", 'you already have a design named "assault TANK"'),
    ("Old guard", 'you already have a design named "Old guard"'),
])
def test_name_rows(name, reason):
    state = dstate(designs={A: {"ardenia_d1": design(),
                                "ardenia_d2": design(name="old Guard", retired=1)}})
    valid, rejected = orders_of(state, {"design": [dict(TANK, name=name)]})
    assert valid.design is None
    assert rejected == [{"order": {"design": dict(TANK, name=name)}, "reason": reason}]


def test_a_name_at_the_limit_and_with_every_allowed_character():
    valid, rejected = orders_of(dstate(), {"design": [dict(TANK, name="Ä" * 24)]})
    assert rejected == [] and valid.design.name == "Ä" * 24
    valid, rejected = orders_of(dstate(), {"design": [dict(TANK, name="Mk. 2 O'Brien-tank")]})
    assert rejected == []
    # The enemy's names are not the nation's.
    state = dstate(designs={B: {"valmark_d1": design()}})
    assert orders_of(state, {"design": [TANK]})[1] == []


BASES = ("antitank, artillery, cavalry, heavy_tank, howitzer, infantry, machinegun, "
         "mechanized, medium_tank, motorized, sp_gun, tank")


@pytest.mark.parametrize("base, shown", [
    ("battleship", "battleship"), ("valmark_d1", "valmark_d1"), ("ardenia_d1", "ardenia_d1"),
    ("Tank", "Tank"), (5, "5"), (None, "null"), ("big gun", '"big gun"')])
def test_a_base_that_is_not_a_land_type(base, shown):
    state = dstate(designs={A: {"ardenia_d1": design()}, B: {"valmark_d1": design()}})
    _, rejected = orders_of(state, {"design": [dict(TANK, name="New", base=base)]})
    assert reasons(rejected) == [
        f"{shown} is not a land unit type you can design from; the types are {BASES}"]


def test_a_base_whose_requirement_is_unmet():
    item = dict(TANK, base="medium_tank", attack=10, defense=6, max_strength=14)
    _, rejected = orders_of(dstate(), {"design": [item]})
    assert reasons(rejected) == ["medium_tank needs armor 1 (you have armor 0)"]
    _, rejected = orders_of(dstate(levels={A: {"armor": 1}}), {"design": [item]})
    assert rejected == []


@pytest.mark.parametrize("key, value, reason", [
    ("attack", "12", "attack must be a whole number, got 12"),
    ("attack", 1.5, "attack must be a whole number, got 1.5"),
    ("defense", True, "defense must be a whole number, got true"),
    ("speed", None, "speed must be a whole number, got null"),
    ("max_strength", "twelve", "max_strength must be a whole number, got twelve"),
    ("speed", 3, "speed must be 1 or 2, got 3"),
    ("speed", 0, "speed must be 1 or 2, got 0"),
    ("attack", 0, "attack must be at least 1, got 0"),
    ("defense", -2, "defense must be at least 1, got -2"),
    ("attack", 13, "attack 13 is above 12, 1.5 times tank's 8"),
    ("defense", 8, "defense 8 is above 7, 1.5 times tank's 5"),
    ("max_strength", 19, "max_strength 19 is above 18, 1.5 times tank's 12"),
    ("max_strength", 5, "max_strength 5 is below 6, half of tank's 12"),
])
def test_stat_rows(key, value, reason):
    _, rejected = orders_of(dstate(), {"design": [dict(TANK, **{key: value})]})
    assert reasons(rejected) == [reason]


def test_the_stats_are_checked_in_the_tables_order():
    item = dict(TANK, attack=99, defense="x", speed=3)
    _, rejected = orders_of(dstate(), {"design": [item]})
    assert reasons(rejected) == ["defense must be a whole number, got x"]
    item = dict(TANK, attack=99, defense=0, speed=3)
    assert reasons(orders_of(dstate(), {"design": [item]})[1]) == ["speed must be 1 or 2, got 3"]
    item = dict(TANK, attack=99, defense=0)
    assert reasons(orders_of(dstate(), {"design": [item]})[1]) == [
        "defense must be at least 1, got 0"]


def test_a_whole_float_is_a_whole_number():
    valid, rejected = orders_of(dstate(), {"design": [dict(TANK, attack=12.0)]})
    assert rejected == [] and valid.design.attack == 12
    assert isinstance(valid.design.attack, int)


def test_points_above_the_cap():
    item = dict(TANK, attack=12, defense=5)                      # 27 points
    _, rejected = orders_of(dstate(), {"design": [item]})
    assert reasons(rejected) == [
        "the design has 27 points; on tank you may spend at most 23 now"]
    # At armor 3 the cap is 26: still over.
    _, rejected = orders_of(dstate(levels={A: {"armor": 3}}), {"design": [item]})
    assert reasons(rejected) == [
        "the design has 27 points; on tank you may spend at most 26 now"]
    # A half point shows as such.
    odd = dict(FORTRESS, defense=6, attack=2, max_strength=11)   # 13.5 on infantry's 13
    _, rejected = orders_of(dstate(), {"design": [odd]})
    assert reasons(rejected) == [
        "the design has 13.5 points; on infantry you may spend at most 13 now"]
    valid, rejected = orders_of(dstate(levels={A: {"infantry": 1}}), {"design": [odd]})
    assert rejected == [] and valid.design.cost == 11


def test_speed_is_exempt_from_the_multiplier():
    fast = dict(FORTRESS, name="Fast infantry", attack=1, defense=3, speed=2)
    valid, rejected = orders_of(dstate(), {"design": [fast]})
    assert rejected == [] and valid.design.speed == 2
    slow = dict(TANK, attack=12, defense=5, speed=1)             # 23 points
    valid, rejected = orders_of(dstate(), {"design": [slow]})
    assert rejected == [] and valid.design.cost == 30


def test_three_in_use_is_the_most():
    three = {f"ardenia_d{n}": design(name=f"D{n}") for n in (1, 2, 3)}
    retired = dict(three, ardenia_d4=design(name="D4", retired=2))
    state = dstate(designs={A: retired})
    _, rejected = orders_of(state, {"design": [TANK]})
    assert reasons(rejected) == ["you have 3 designs in use, the most; retire one first"]


def test_the_fee_must_be_payable_after_the_upkeep():
    _, rejected = orders_of(dstate(points=(19, 100)), {"design": [TANK]})
    assert reasons(rejected) == [
        "not enough production points: a design costs 20, you have 19"]
    assert orders_of(dstate(points=(20, 100)), {"design": [TANK]})[1] == []


def test_the_upkeep_comes_off_before_the_fee():
    settings = replace(DESIGNS, command=True, command_nations=(A, B), command_paid=(A, B))
    state = dstate(settings, points=(23, 100))
    from frontlines.model import General
    state.nations[A].generals = {"g1": General(name="Voss", directive="Hold.",
                                               appointed_turn=1, directive_turn=1)}
    state.next_general_seq = 2
    state.units["u1"].general = "g1"          # he commands a unit, so he is paid
    _, rejected = orders_of(state, {"design": [TANK]}, settings=settings)
    assert reasons(rejected) == [
        "not enough production points: a design costs 20, you have 19"]


def test_an_accepted_design_is_priced_and_dated():
    valid, rejected = orders_of(dstate(turn=4), {"design": [FORTRESS]})
    assert rejected == []
    assert valid.design == Design(name="Fortress infantry", base="infantry", attack=1,
                                  defense=7, speed=1, max_strength=10, cost=10, turn=5,
                                  retired=None)


def test_check_is_the_same_reasons():
    state = dstate()
    assert designs.check(CALM, state, A, TANK12) == design()
    with pytest.raises(ValueError, match="^attack 13 is above 12"):
        designs.check(CALM, state, A, dict(TANK12, attack=13))
    # Nor the live count, nor the fee.
    full = dstate(points=(0, 0), designs={A: {f"ardenia_d{n}": design(name=f"D{n}")
                                              for n in (1, 2, 3)}})
    assert designs.check(CALM, full, A, TANK12).cost == 30


# ---------------------------------------------------------------------------
# 19.4 retire_design
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", [None, "", "none", " None ", "NONE"])
@pytest.mark.parametrize("settings", [DESIGNS, NO_DESIGNS])
def test_retire_nothing(value, settings):
    valid, rejected = orders_of(dstate(settings), {"retire_design": value})
    assert valid.retire_design is None and rejected == []


@pytest.mark.parametrize("value", ["ardenia_d1", 5, ["ardenia_d1"]])
def test_retire_without_designs_in_play(value):
    valid, rejected = orders_of(dstate(NO_DESIGNS), {"retire_design": value})
    assert valid.retire_design is None
    assert rejected == [{"order": {"retire_design": value}, "reason":
                         "there are no designs in this game; retire_design was ignored"}]


@pytest.mark.parametrize("value", [5, ["ardenia_d1"], {"id": "ardenia_d1"}, True])
def test_retire_must_be_a_string(value):
    state = dstate(designs={A: {"ardenia_d1": design()}})
    valid, rejected = orders_of(state, {"retire_design": value})
    assert valid.retire_design is None
    assert rejected == [{"order": {"retire_design": value}, "reason":
                         'retire_design must be "none" or the id of one of your designs; '
                         "it was ignored"}]


@pytest.mark.parametrize("value, shown", [
    ("ardenia_d2", "ardenia_d2"), ("valmark_d1", "valmark_d1"), ("tank", "tank"),
    ("Enemy tank", '"Enemy tank"')])
def test_retire_an_unknown_design(value, shown):
    state = dstate(designs={A: {"ardenia_d1": design()},
                            B: {"valmark_d1": design(name="Enemy tank")}})
    _, rejected = orders_of(state, {"retire_design": value})
    assert reasons(rejected) == [f"{shown} is not one of your designs; retire_design was ignored"]


def test_retire_a_retired_design():
    state = dstate(designs={A: {"ardenia_d1": design(retired=1)}})
    _, rejected = orders_of(state, {"retire_design": "ardenia_d1"})
    assert reasons(rejected) == ["ardenia_d1 is already retired"]


@pytest.mark.parametrize("value", ["ardenia_d2", " ARDENIA_D2 ", "fortress INFANTRY",
                                   "  Fortress infantry"])
def test_retire_by_id_or_name(value):
    state = dstate(designs={A: {"ardenia_d1": design(),
                                "ardenia_d2": design(name="Fortress infantry")}})
    valid, rejected = orders_of(state, {"retire_design": value})
    assert rejected == [] and valid.retire_design == "ardenia_d2"


def test_retire_then_design_at_three_in_use():
    three = {f"ardenia_d{n}": design(name=f"D{n}") for n in (1, 2, 3)}
    state = dstate(designs={A: three})
    valid, rejected = orders_of(state, {"retire_design": "ardenia_d2", "design": [TANK]})
    assert rejected == []
    assert valid.retire_design == "ardenia_d2" and valid.design == design()


def test_a_rejected_retirement_comes_before_the_design_reasons():
    three = {f"ardenia_d{n}": design(name=f"D{n}") for n in (1, 2, 3)}
    _, rejected = orders_of(dstate(designs={A: three}),
                            {"retire_design": "nope", "design": [TANK]})
    assert reasons(rejected) == [
        "nope is not one of your designs; retire_design was ignored",
        "you have 3 designs in use, the most; retire one first"]


# ---------------------------------------------------------------------------
# 19.4 builds
# ---------------------------------------------------------------------------

OWN = {"ardenia_d1": design(), "ardenia_d2": design(name="Old guard", base="infantry",
                                                    attack=3, defense=5, speed=1,
                                                    max_strength=10, cost=10, retired=1)}


def build(unit_type, count=1, region="r01"):
    return {"unit_type": unit_type, "region": region, "count": count}


def test_an_own_design_in_use_is_built_at_its_cost_with_the_bases_men():
    state = dstate(points=(100, 100), manpower=13, designs={A: OWN})
    valid, rejected = orders_of(state, {"builds": [build("ardenia_d1", 3)]})
    assert valid.builds == [("ardenia_d1", "r01")] * 2           # 6 men each
    assert reasons(rejected) == ["not enough men: ardenia_d1 needs 6, you have 1 left"]
    state = dstate(points=(70, 100), designs={A: OWN})
    valid, rejected = orders_of(state, {"builds": [build("ardenia_d1", 3)]})
    assert len(valid.builds) == 2
    assert reasons(rejected) == [
        "not enough production points: ardenia_d1 costs 30, you have 10 left"]


def test_a_retired_design_cannot_be_built():
    state = dstate(designs={A: OWN})
    valid, rejected = orders_of(state, {"builds": [build("ardenia_d2")]})
    assert valid.builds == []
    assert rejected == [{"order": {"unit_type": "ardenia_d2", "region": "r01", "count": 1},
                         "reason": "ardenia_d2 is retired; it can no longer be built"}]


def test_a_design_retired_this_turn_cannot_be_built_this_turn():
    state = dstate(designs={A: OWN})
    valid, rejected = orders_of(state, {"retire_design": "ardenia_d1",
                                        "builds": [build("ardenia_d1")]})
    assert valid.retire_design == "ardenia_d1" and valid.builds == []
    assert reasons(rejected) == ["ardenia_d1 is retired; it can no longer be built"]


def test_this_turns_design_is_built_from_next_turn():
    state = dstate(designs={A: OWN})
    valid, rejected = orders_of(state, {"design": [FORTRESS],
                                        "builds": [build("ardenia_d3")]})
    assert valid.design is not None and valid.builds == []
    assert reasons(rejected) == [
        "ardenia_d3 is the design you make this turn; build it from next turn"]
    # Without an accepted design that id is simply unknown.
    _, rejected = orders_of(state, {"builds": [build("ardenia_d3")]})
    assert reasons(rejected)[0].startswith("ardenia_d3 is not a unit type")


@pytest.mark.parametrize("name", ["Assault tank", "assault TANK", " Old guard "])
def test_a_designs_name_is_not_its_id(name):
    state = dstate(designs={A: OWN})
    _, rejected = orders_of(state, {"builds": [build(name)]})
    key = "ardenia_d1" if "tank" in name.lower() else "ardenia_d2"
    shown = '"' + name + '"'
    assert reasons(rejected) == [f"{shown} is the name of your design {key}; build it by its id"]


@pytest.mark.parametrize("unit_type", ["valmark_d1", "valmark_d9", "ardenia_d7", "zeppelin"])
def test_any_other_design_id_is_an_unknown_type_naming_only_own_designs(unit_type):
    state = dstate(designs={A: OWN, B: {"valmark_d1": design(name="Their tank")}})
    valid, rejected = orders_of(state, {"builds": [build(unit_type)]})
    assert valid.builds == []
    plain = sorted(list(CALM.units) + ["ardenia_d1"])
    assert reasons(rejected) == [
        f"{unit_type} is not a unit type; the types are {', '.join(plain)}"]
    assert "valmark_d1" not in reasons(rejected)[0] or unit_type == "valmark_d1"
    assert "Their tank" not in reasons(rejected)[0]


def test_the_unknown_type_list_without_designs_is_stage_as():
    _, rejected = orders_of(dstate(NO_DESIGNS), {"builds": [build("zeppelin")]})
    assert reasons(rejected) == [
        f"zeppelin is not a unit type; the types are {', '.join(sorted(CALM.units))}"]


def test_the_fee_comes_before_the_builds_which_are_cut():
    valid, rejected = orders_of(dstate(points=(50, 100)), {
        "design": [FORTRESS], "builds": [build("infantry", 5)]})
    assert valid.design is not None
    assert valid.builds == [("infantry", "r01")] * 3
    assert reasons(rejected) == [
        "not enough production points: infantry costs 10, you have 0 left"]


def test_a_design_needs_the_bases_requirement_to_be_built():
    own = {"ardenia_d1": design(name="Medium", base="medium_tank", attack=10, defense=6,
                                max_strength=14, cost=38)}
    _, rejected = orders_of(dstate(designs={A: own}), {"builds": [build("ardenia_d1")]})
    assert reasons(rejected) == ["ardenia_d1 needs armor 1 (you have armor 0)"]


# ---------------------------------------------------------------------------
# 19.4 schema
# ---------------------------------------------------------------------------

TECH_FIELDS = {f: {} for f in ("armor", "artillery", "aviation", "industry", "infantry")}


def leader_static(command=False, adviser=False, peace=False, designs_on=False,
                  fog=True, navy=False):
    static = {"fog": fog, "economy": True, "tech": {"fields": TECH_FIELDS}, "navy": navy}
    if command:
        static["command"] = {}
    if adviser:
        static["adviser"] = {}
    if peace:
        static["peace"] = {}
    if designs_on:
        static["designs"] = {"cost": 20}
    return static


DESIGN_PROPERTY = {
    "type": "array",
    "items": {"type": "object",
              "properties": {"name": {"type": "string"}, "base": {"type": "string"},
                             "attack": {"type": "integer"}, "defense": {"type": "integer"},
                             "speed": {"type": "integer"},
                             "max_strength": {"type": "integer"}},
              "required": ["name", "base", "attack", "defense", "speed", "max_strength"],
              "additionalProperties": False}}


@pytest.mark.parametrize("command, adviser", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("peace", [False, True])
@pytest.mark.parametrize("fog, navy", [(True, False), (False, True)])
def test_the_schema_with_and_without_designs(command, adviser, peace, fog, navy):
    without = schema_for(leader_static(command, adviser, peace, False, fog, navy))
    before = json.dumps(without, sort_keys=False)
    schema = schema_for(leader_static(command, adviser, peace, True, fog, navy))
    assert json.dumps(without, sort_keys=False) == before        # untouched
    keys = list(schema["properties"])
    at = keys.index("builds")
    assert keys[at - 2:at] == ["design", "retire_design"]
    assert [k for k in keys if k not in ("design", "retire_design")] == list(
        without["properties"])
    required = schema["required"]
    at = required.index("builds")
    assert required[at - 2:at] == ["design", "retire_design"]
    assert [k for k in required if k not in ("design", "retire_design")] == without["required"]
    assert schema["properties"]["design"] == DESIGN_PROPERTY
    assert schema["properties"]["retire_design"] == {"type": "string"}
    assert set(schema["required"]) == set(schema["properties"])
    assert schema_for(leader_static(command, adviser, peace, True, fog, navy)) is schema
    if peace:
        assert "peace" in schema["properties"]
    if command:
        assert "command" in schema["properties"]


def test_a_generals_and_an_advisers_schema_never_change():
    general = schema_for({"role": "general", "designs": {}})
    adviser = schema_for({"role": "adviser", "designs": {}})
    assert "design" not in general["properties"] and "design" not in adviser["properties"]
