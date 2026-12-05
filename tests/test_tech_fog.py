"""Phase 5 stage A: ``enemy_tech_min`` in the beliefs (docs/contracts.md 13.7)."""

from __future__ import annotations

from frontlines.fog import update_beliefs
from frontlines.mapgen import generate_map
from frontlines.model import Settings, Unit, UnitOrder, load_default_catalog
from frontlines.setup import initial_state

CATALOG = load_default_catalog()


def scene(tech=True, economy=True):
    game_map = generate_map(42, 30, economy=economy, geography=True)
    settings = Settings(seed=42, fog=True, economy=economy, tech=tech)
    state = initial_state(game_map, CATALOG, settings)
    return game_map, settings, state


def enemy_unit_in_view(game_map, state, unit_type, unit_id="u900"):
    """An enemy unit of ``unit_type`` in the first nation's capital, where
    the first nation sees it."""
    a, b = game_map.nations[0].id, game_map.nations[1].id
    region = game_map.nations[0].capital
    state.units[unit_id] = Unit(id=unit_id, nation=b, type=unit_type, region=region,
                                strength=CATALOG.units[unit_type].max_strength,
                                order=UnitOrder("hold"))
    return a


def test_enemy_tech_min_is_raised_by_units_seen_now():
    game_map, settings, state = scene()
    a = enemy_unit_in_view(game_map, state, "medium_tank")
    enemy_unit_in_view(game_map, state, "machinegun", "u901")
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [])
    assert beliefs[a]["enemy_tech_min"] == {"armor": {"level": 1, "seen_turn": 0},
                                            "infantry": {"level": 2, "seen_turn": 0}}
    assert list(beliefs[a]) == ["visible", "recon", "enemy_units", "buildings",
                                "enemy_tech_min"]
    b = game_map.nations[1].id
    assert beliefs[b]["enemy_tech_min"] == {}


def test_enemy_tech_min_is_carried_forever_and_never_lowered():
    game_map, settings, state = scene()
    a = enemy_unit_in_view(game_map, state, "heavy_tank")
    first = update_beliefs(None, state, game_map, CATALOG, settings, [])
    assert first[a]["enemy_tech_min"] == {"armor": {"level": 3, "seen_turn": 0}}
    # Much later, a medium tank (armor 1) is seen and the heavy tank is gone.
    del state.units["u900"]
    state.turn = 40                          # far beyond memory_turns
    enemy_unit_in_view(game_map, state, "medium_tank", "u901")
    enemy_unit_in_view(game_map, state, "howitzer", "u902")
    later = update_beliefs(first, state, game_map, CATALOG, settings, [])
    assert later[a]["enemy_tech_min"] == {"armor": {"level": 3, "seen_turn": 0},
                                          "artillery": {"level": 1, "seen_turn": 40}}
    # Nothing seen at all: still remembered.
    for uid in ("u901", "u902"):
        del state.units[uid]
    state.turn = 41
    again = update_beliefs(later, state, game_map, CATALOG, settings, [])
    assert again[a]["enemy_tech_min"] == later[a]["enemy_tech_min"]


def test_an_equal_level_keeps_its_first_sighting_and_a_higher_one_updates_it():
    game_map, settings, state = scene()
    a = enemy_unit_in_view(game_map, state, "medium_tank")
    first = update_beliefs(None, state, game_map, CATALOG, settings, [])
    state.turn = 3
    same = update_beliefs(first, state, game_map, CATALOG, settings, [])
    assert same[a]["enemy_tech_min"] == {"armor": {"level": 1, "seen_turn": 0}}
    enemy_unit_in_view(game_map, state, "heavy_tank", "u901")
    higher = update_beliefs(same, state, game_map, CATALOG, settings, [])
    assert higher[a]["enemy_tech_min"] == {"armor": {"level": 3, "seen_turn": 3}}


def test_unreadable_earlier_entries_are_dropped():
    game_map, settings, state = scene()
    a = game_map.nations[0].id
    prev = {a: {"enemy_tech_min": {"armor": {"level": 2, "seen_turn": 1},
                                   "aviation": {"level": 1, "seen_turn": 1},
                                   "infantry": {"level": "2", "seen_turn": 1},
                                   "industry": {"level": 0, "seen_turn": 1},
                                   "artillery": [1]}}}
    beliefs = update_beliefs(prev, state, game_map, CATALOG, settings, [])
    assert beliefs[a]["enemy_tech_min"] == {"armor": {"level": 2, "seen_turn": 1}}
    prev = {a: {"enemy_tech_min": "junk"}}
    assert update_beliefs(prev, state, game_map, CATALOG, settings, [])[a][
        "enemy_tech_min"] == {}


def test_enemy_tech_min_is_absent_without_tech():
    for tech, economy in ((False, True), (True, False), (False, False)):
        game_map, settings, state = scene(tech=tech, economy=economy)
        enemy_unit_in_view(game_map, state, "cavalry")
        beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [])
        assert all("enemy_tech_min" not in entry for entry in beliefs.values())
