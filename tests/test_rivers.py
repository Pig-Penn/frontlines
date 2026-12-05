"""Rivers in the engine and the briefing (docs/contracts.md 9.3, 9.4, 9.6).

Every test here uses a small hand-built map. The 3 x 2 grid::

    r01 r02 r03        Ardenia: r01 r02 r04 (capital r01)
    r04 r05 r06        Valmark: r03 r05 r06 (capital r06)

Battles use a catalog with no randomness, one round, a damage scale of 1 and
a break threshold of 0, so one round's damage is exactly the attacker's power
rounded to tenths, and nobody breaks unless wiped out.
"""

from __future__ import annotations

import pytest

from frontlines.briefing import build_briefing, past_turn_text
from frontlines.engine.combat import resolve_battle
from frontlines.engine.movement import find_path, run_movement_phase
from frontlines.model import (
    GEOGRAPHY_RULE_DEFAULTS,
    Catalog,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    River,
    Settings,
    Unit,
    UnitOrder,
    load_default_catalog,
    rng_for,
    unit_sort_key,
)
from frontlines.setup import initial_state

A, B = "ardenia", "valmark"


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


# One exact round: damage = power, rounded to tenths.
EXACT = catalog_with(random_spread=0.0, battle_rounds=1, damage_scale=1.0, break_threshold=0.0)
# Decisive battles with no randomness, for retreats and clashes.
CALM = catalog_with(random_spread=0.0)

GRID_OWNERS = {"r01": A, "r02": A, "r04": A, "r03": B, "r05": B, "r06": B}
GRID_EDGES = [("r01", "r02"), ("r02", "r03"), ("r04", "r05"), ("r05", "r06"),
              ("r01", "r04"), ("r02", "r05"), ("r03", "r06")]


def make_map(owners: dict, edges, capitals: tuple[str, str], rivers=(),
             capacity: int = 4) -> GameMap:
    neighbors = {rid: [] for rid in owners}
    for x, y in edges:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain="plains",
                    neighbors=sorted(neighbors[rid]), resources={"production": 1},
                    capacity=capacity, owner=owner, city=rid in capitals)
        for rid, owner in owners.items()
    }
    game_map = GameMap(
        name="rivers", seed=None, width=100, height=100,
        nations=[NationDef(A, "Ardenia", "#b5483a", capitals[0]),
                 NationDef(B, "Valmark", "#3a6ea5", capitals[1])],
        regions=regions,
        rivers=[River(name, list(borders)) for name, borders in rivers])
    game_map.validate()
    return game_map


def grid(*river_borders) -> GameMap:
    """The 3 x 2 grid, with one river along the borders given (or none)."""
    rivers = [("Vessa", sorted(river_borders))] if river_borders else []
    return make_map(GRID_OWNERS, GRID_EDGES, ("r01", "r06"), rivers)


def U(uid, nation, unit_type, region, move=None, strength=None, catalog=CALM) -> Unit:
    if strength is None:
        strength = float(catalog.units[unit_type].max_strength)
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)


def make_state(game_map: GameMap, units) -> GameState:
    units = {u.id: u for u in units}
    return GameState(
        turn=0, date="1918-01", status="running", outcome=None,
        nations={A: NationState(0), B: NationState(0)},
        owners={rid: r.owner for rid, r in game_map.regions.items()},
        units=units, build_queue=[],
        next_unit_seq=max((unit_sort_key(uid) for uid in units), default=0) + 1)


def play(game_map, units, catalog):
    state = make_state(game_map, units)
    events, fought = run_movement_phase(state, game_map, catalog, rng_for(1, 1, "movement"))
    return state, events


def battles(events) -> list[dict]:
    return [e for e in events if e["type"] == "battle"]


# ---------------------------------------------------------------------------
# Catalog rules (9.3)
# ---------------------------------------------------------------------------

def test_shipped_catalog_has_the_river_rules():
    catalog = load_default_catalog()
    assert catalog.rules["river_attack_mult"] == 0.7
    assert catalog.rules["river_path_cost"] == 1


def test_river_rules_default_when_a_catalog_lacks_them():
    data = load_default_catalog().to_dict()
    for key in GEOGRAPHY_RULE_DEFAULTS:
        del data["rules"][key]
    catalog = Catalog.from_dict(data)
    assert "river_attack_mult" not in catalog.rules
    assert catalog.rule("river_attack_mult") == 0.7
    assert catalog.rule("river_path_cost") == 1
    # The defaults are never written into the catalog.
    assert catalog.to_dict()["rules"] == data["rules"]


@pytest.mark.parametrize("key,value", [("river_attack_mult", -0.5), ("river_path_cost", -1),
                                       ("river_path_cost", "1"), ("river_attack_mult", True)])
def test_bad_river_rules_are_rejected(key, value):
    data = load_default_catalog().to_dict()
    data["rules"][key] = value
    with pytest.raises(ValueError, match=key):
        Catalog.from_dict(data)


# ---------------------------------------------------------------------------
# Battle math (9.4)
# ---------------------------------------------------------------------------

def _assault(crossers):
    region = grid().regions["r05"]
    attackers = [U("u1", A, "tank", "r02", catalog=EXACT)]
    defenders = [U("u2", B, "infantry", "r05", catalog=EXACT),
                 U("u3", B, "infantry", "r05", catalog=EXACT)]
    return resolve_battle(attackers, defenders, region, EXACT, rng_for(1, 1, "x"),
                          "assault", 1, frozenset(crossers))


def test_a_river_crossing_weakens_the_attack_by_exactly_the_multiplier():
    dry = _assault(())
    wet = _assault({"u1"})
    assert dry.strength_lost[B] == 8.0                       # tank attack 8 at full strength
    assert wet.strength_lost[B] == round(8.0 * 0.7, 1) == 5.6
    # The defender's power is not touched.
    assert dry.strength_lost[A] == wet.strength_lost[A] == 10.0


def test_resolve_battle_ignores_crossers_that_are_not_attackers_and_in_a_clash():
    assert _assault({"u2", "u3", "u99"}).strength_lost == _assault(()).strength_lost
    region = grid().regions["r05"]

    def clash(crossers):
        return resolve_battle([U("u1", A, "tank", "r02", catalog=EXACT)],
                              [U("u2", B, "tank", "r05", catalog=EXACT)], region, EXACT,
                              rng_for(1, 1, "x"), "clash", 1, frozenset(crossers))

    assert clash({"u1"}).strength_lost == clash(()).strength_lost == {A: 8.0, B: 8.0}


def test_single_crossing_assault_in_the_engine():
    def attack(game_map):
        return play(game_map, [U("u1", A, "tank", "r02", move="r05", catalog=EXACT),
                               U("u2", B, "infantry", "r05", catalog=EXACT),
                               U("u3", B, "infantry", "r05", catalog=EXACT)], EXACT)[1]

    dry = battles(attack(grid()))
    wet = battles(attack(grid(("r02", "r05"))))
    assert len(dry) == len(wet) == 1
    assert "river" not in dry[0]
    assert wet[0]["river"] is True
    assert dry[0]["losses"][B]["strength_lost"] == 8.0
    assert wet[0]["losses"][B]["strength_lost"] == 5.6
    # Apart from the losses and the river mark, the events are the same.
    wet_rest = {k: v for k, v in wet[0].items() if k not in ("losses", "river")}
    assert wet_rest == {k: v for k, v in dry[0].items() if k != "losses"}


def test_mixed_assault_weakens_only_the_units_that_cross():
    flank = EXACT.rules["flank_bonus"]
    units = lambda: [U("u1", A, "tank", "r02", move="r05", catalog=EXACT),     # noqa: E731
                     U("u2", A, "tank", "r04", move="r05", catalog=EXACT),
                     U("u3", B, "infantry", "r05", catalog=EXACT),
                     U("u4", B, "infantry", "r05", catalog=EXACT),
                     U("u5", B, "infantry", "r05", catalog=EXACT)]
    # The river runs along r02-r05 only, so u1 crosses it and u2 does not.
    [wet] = battles(play(grid(("r02", "r05")), units(), EXACT)[1])
    [dry] = battles(play(grid(), units(), EXACT)[1])
    assert wet["origins"] == ["r02", "r04"] and wet["river"] is True
    assert "river" not in dry
    assert dry["losses"][B]["strength_lost"] == round((8 + 8) * (1 + flank), 1)
    assert wet["losses"][B]["strength_lost"] == round((8 * 0.7 + 8) * (1 + flank), 1)


def test_an_assault_that_does_not_cross_has_no_river_mark_on_a_river_map():
    # A river elsewhere on the map changes nothing.
    [event] = battles(play(grid(("r05", "r06")),
                           [U("u1", A, "tank", "r04", move="r05", catalog=EXACT),
                            U("u2", B, "infantry", "r05", catalog=EXACT)], EXACT)[1])
    assert "river" not in event
    assert event["losses"][B]["strength_lost"] == 8.0


def test_a_clash_on_a_river_border_is_unaffected():
    # Two equal infantry meet on the river border: a draw, the same as on dry land.
    def clash(game_map):
        return play(game_map, [U("u1", A, "infantry", "r02", move="r05"),
                               U("u2", B, "infantry", "r05", move="r02")], CALM)

    wet_state, wet = clash(grid(("r02", "r05")))
    dry_state, dry = clash(grid())
    [event] = battles(wet)
    assert event["kind"] == "clash" and event["origins"] == ["r02", "r05"]
    assert "river" not in event
    assert wet == dry
    assert wet_state.to_dict() == dry_state.to_dict()


def test_a_clash_winner_assaulting_across_the_river_is_weakened():
    # The clash itself has no river effect; the assault that follows does.
    _, events = play(grid(("r02", "r05")), [U("u1", A, "tank", "r02", move="r05"),
                                            U("u2", B, "infantry", "r05", move="r02")], CALM)
    clash, assault = battles(events)
    assert clash["kind"] == "clash" and "river" not in clash
    assert assault["kind"] == "assault" and assault["river"] is True


def test_a_unit_may_retreat_across_a_river():
    # The only room left for the beaten defender in r05 is r06, across the river.
    game_map = grid(("r05", "r06"))
    state, events = play(game_map, [U("u1", A, "tank", "r04", move="r05"),
                                    U("u3", B, "infantry", "r05")], CALM)
    [battle] = battles(events)
    assert battle["result"] == "attacker_won" and "river" not in battle
    retreats = [e for e in events if e["type"] == "retreat"]
    assert [(e["unit"], e["from"], e["to"]) for e in retreats] == [("u3", "r05", "r06")]
    assert state.units["u3"].region == "r06"


def test_flat_map_events_have_no_river_key():
    _, events = play(grid(), [U("u1", A, "tank", "r02", move="r05"),
                              U("u2", B, "infantry", "r05", strength=2.0)], CALM)
    assert battles(events)
    assert all("river" not in e for e in events)


# ---------------------------------------------------------------------------
# Pathing (9.4)
# ---------------------------------------------------------------------------

def _line_map(detour: list[str], river: bool) -> GameMap:
    """r01 - r02 - r03 directly, or round by ``detour``; Valmark holds r05
    behind r03. The river, if any, runs along r02-r03."""
    owners = {"r01": A, "r02": A, "r03": A, "r05": B}
    owners.update({rid: A for rid in detour})
    chain = ["r01", *detour, "r03"]
    edges = [("r01", "r02"), ("r02", "r03"), ("r03", "r05")]
    edges += list(zip(chain, chain[1:]))
    rivers = [("Orn", [("r02", "r03")])] if river else []
    return make_map(owners, edges, ("r01", "r05"), rivers)


def test_a_route_goes_round_a_river_when_the_detour_is_cheaper():
    catalog = load_default_catalog()
    flat = _line_map(["r04"], river=False)
    wet = _line_map(["r04"], river=True)
    # Without the river both routes cost 2 and the tie goes to the smaller ids.
    assert find_path(flat, {r: x.owner for r, x in flat.regions.items()},
                     catalog, A, "r01", "r03") == ["r02", "r03"]
    owners = {r: x.owner for r, x in wet.regions.items()}
    assert find_path(wet, owners, catalog, A, "r01", "r03") == ["r04", "r03"]
    # The river is crossed in either direction.
    assert find_path(wet, owners, catalog, A, "r03", "r01") == ["r04", "r01"]


def test_a_route_crosses_a_river_when_the_detour_costs_more():
    wet = _line_map(["r04", "r06", "r07"], river=True)
    owners = {r: x.owner for r, x in wet.regions.items()}
    # Through the river: 1 + (1 + 1) = 3; round: 4.
    assert find_path(wet, owners, load_default_catalog(), A, "r01", "r03") == ["r02", "r03"]
    # At 2 the routes tie at 4 and the smaller ids win; at 3 the detour wins.
    assert find_path(wet, owners, catalog_with(river_path_cost=2), A,
                     "r01", "r03") == ["r02", "r03"]
    assert find_path(wet, owners, catalog_with(river_path_cost=3), A,
                     "r01", "r03") == ["r04", "r06", "r07", "r03"]


def test_river_path_cost_defaults_when_the_catalog_lacks_it():
    data = load_default_catalog().to_dict()
    del data["rules"]["river_path_cost"]
    wet = _line_map(["r04"], river=True)
    owners = {r: x.owner for r, x in wet.regions.items()}
    assert find_path(wet, owners, Catalog.from_dict(data), A, "r01", "r03") == ["r04", "r03"]


def _triangle(river: bool) -> GameMap:
    """r01 and r02 Ardenia's, r03 Valmark's; all three border each other.
    The river, if any, runs along r01-r03."""
    rivers = [("Lim", [("r01", "r03")])] if river else []
    return make_map({"r01": A, "r02": A, "r03": B},
                    [("r01", "r02"), ("r02", "r03"), ("r01", "r03")], ("r01", "r03"), rivers)


def test_an_adjacent_goal_is_entered_directly_even_across_a_river():
    wet = _triangle(river=True)
    owners = {r: x.owner for r, x in wet.regions.items()}
    # Across the river costs 3 + 1 = 4; round by r02 also costs 1 + 3 = 4 and
    # would win the tie, but an adjacent goal is always one step.
    assert find_path(wet, owners, load_default_catalog(), A, "r01", "r03") == ["r03"]
    assert find_path(wet, owners, catalog_with(river_path_cost=50), A,
                     "r01", "r03") == ["r03"]
    # A goal two steps away still takes the cheapest route.
    line = _line_map(["r04"], river=True)
    line_owners = {r: x.owner for r, x in line.regions.items()}
    catalog = load_default_catalog()
    assert find_path(line, line_owners, catalog, A, "r02", "r05") == ["r03", "r05"]
    assert find_path(line, line_owners, catalog, A, "r01", "r03") == ["r04", "r03"]


def test_an_assault_into_an_adjacent_region_across_a_river_is_weakened():
    def attack(game_map):
        return battles(play(game_map, [U("u1", A, "tank", "r01", move="r03", catalog=EXACT),
                                       U("u2", B, "infantry", "r03", catalog=EXACT),
                                       U("u3", B, "infantry", "r03", catalog=EXACT)], EXACT)[1])

    [wet] = attack(_triangle(river=True))
    [dry] = attack(_triangle(river=False))
    assert wet["origins"] == dry["origins"] == ["r01"]
    assert wet["river"] is True and "river" not in dry
    assert dry["losses"][B]["strength_lost"] == 8.0
    assert wet["losses"][B]["strength_lost"] == 5.6


def test_a_unit_follows_the_route_round_the_river():
    wet = _line_map(["r04"], river=True)
    _, events = play(wet, [U("u1", A, "infantry", "r01", move="r03")], CALM)
    assert [(e["from"], e["to"]) for e in events if e["type"] == "move"] == [("r01", "r04")]


# ---------------------------------------------------------------------------
# Briefing (9.6)
# ---------------------------------------------------------------------------

SETTINGS = Settings(seed=1, max_turns=10)
RULE_LINE = ("- A ~ marks a border on a river. Units attacking across a river have their "
             "attack multiplied by 0.7. A route that crosses a river costs 1 more. A unit "
             "ordered to an adjacent region always goes straight there, across a river or not.")


def _brief(game_map, catalog=None, settings=SETTINGS, nation=A, turn=0, record=None):
    catalog = catalog or load_default_catalog()
    state = initial_state(game_map, catalog, settings)
    state.turn = turn
    return build_briefing(state, game_map, catalog, settings, nation, record)


def test_the_map_section_marks_river_borders():
    b = _brief(grid(("r02", "r05"), ("r05", "r06")))
    text = b.static_text()
    assert "r05 R05: plains, prod 1, cap 4; borders ~r02 r04 ~r06\n" in text
    assert "r02 R02: plains, prod 1, cap 4; borders r01 r03 ~r05\n" in text
    assert "r01 R01: plains, prod 1, cap 4, city, YOUR CAPITAL; borders r02 r04\n" in text
    assert text.count(RULE_LINE) == 1
    # The rule sits in the MOVEMENT part, before COMBAT.
    assert text.index("MOVEMENT") < text.index(RULE_LINE) < text.index("COMBAT")


def test_static_data_has_river_neighbors_and_rules_only_with_rivers():
    wet = _brief(grid(("r02", "r05"), ("r05", "r06"))).static
    assert wet["regions"]["r05"]["river_neighbors"] == ["r02", "r06"]
    assert wet["regions"]["r05"]["neighbors"] == ["r02", "r04", "r06"]
    assert wet["regions"]["r01"]["river_neighbors"] == []
    assert list(wet["regions"]["r05"]) == ["name", "terrain", "production", "capacity", "city",
                                          "capital_of", "neighbors", "river_neighbors"]
    assert wet["rules"]["river_attack_mult"] == 0.7
    assert wet["rules"]["river_path_cost"] == 1
    assert list(wet["rules"]) == sorted(wet["rules"])

    flat = _brief(grid()).static
    assert all("river_neighbors" not in info for info in flat["regions"].values())


def test_river_rules_are_in_the_static_data_even_when_the_catalog_lacks_them():
    data = load_default_catalog().to_dict()
    for key in GEOGRAPHY_RULE_DEFAULTS:
        del data["rules"][key]
    old = Catalog.from_dict(data)
    wet = _brief(grid(("r02", "r05")), catalog=old)
    assert wet.static["rules"]["river_attack_mult"] == 0.7
    assert wet.static["rules"]["river_path_cost"] == 1
    assert RULE_LINE in wet.static_text()
    flat = _brief(grid(), catalog=old)
    assert "river_attack_mult" not in flat.static["rules"]


def test_the_rule_line_follows_the_catalog():
    tuned = catalog_with(river_attack_mult=0.5, river_path_cost=2)
    text = _brief(grid(("r02", "r05")), catalog=tuned).static_text()
    assert ("Units attacking across a river have their attack multiplied by 0.5. A route "
            "that crosses a river costs 2 more.") in text


def test_flat_map_briefing_has_no_river_marks_or_rule():
    for fog in (False, True):
        for memory in (False, True):
            settings = Settings(seed=1, max_turns=10, fog=fog, memory=memory)
            text = _brief(grid(), settings=settings).static_text()
            assert "~" not in text
            assert "river" not in text.lower()


def test_flat_map_texts_ignore_the_river_rules_in_the_catalog():
    """A flat map's texts are the same whether or not the catalog has the
    river rules (the shipped catalog gained them in the geography step)."""
    data = load_default_catalog().to_dict()
    for key in GEOGRAPHY_RULE_DEFAULTS:
        del data["rules"][key]
    old = Catalog.from_dict(data)
    for fog in (False, True):
        settings = Settings(seed=1, max_turns=10, fog=fog)
        new_b = _brief(grid(), settings=settings)
        old_b = _brief(grid(), catalog=old, settings=settings)
        assert new_b.static_text() == old_b.static_text()
        assert new_b.situation_text() == old_b.situation_text()


def test_static_text_is_the_same_every_turn_on_a_river_map():
    game_map = grid(("r02", "r05"), ("r05", "r06"))
    texts = {_brief(game_map, turn=n).static_text() for n in range(4)}
    assert len(texts) == 1


def _battle_record(river: bool, kind: str = "assault") -> dict:
    event = {"type": "battle", "tick": 1, "kind": kind, "region": "r05",
             "attacker": A, "defender": B, "attacker_units": ["u1"], "defender_units": ["u2"],
             "origins": ["r02"] if kind == "assault" else ["r02", "r05"], "rounds": 2,
             "result": "defender_held" if kind == "assault" else "draw",
             "losses": {A: {"strength_lost": 1.0, "destroyed": []},
                        B: {"strength_lost": 2.0, "destroyed": []}}}
    if kind == "clash":
        event["winner"] = None
    if river:
        event["river"] = True
    return {"turn": 1, "events": [event], "rejections": {}, "leaders": {}}


@pytest.mark.parametrize("fog", [False, True])
def test_battle_lines_say_across_the_river(fog):
    game_map = grid(("r02", "r05"))
    settings = Settings(seed=1, max_turns=10, fog=fog)
    wet = _brief(game_map, settings=settings, turn=1, record=_battle_record(True))
    dry = _brief(game_map, settings=settings, turn=1, record=_battle_record(False))
    expected = ("- r05 R05: You assaulted across the river from r02 with u1 against u2; "
                "defender held after 2 rounds.")
    assert expected in wet.situation_text()
    assert "across the river" not in dry.situation_text()
    assert "- r05 R05: You assaulted from r02 with u1 against u2;" in dry.situation_text()
    # The enemy's view of the same battle.
    theirs = _brief(game_map, settings=settings, nation=B, turn=1, record=_battle_record(True))
    assert "The enemy assaulted across the river from r02" in theirs.situation_text()


def test_past_turn_text_says_across_the_river():
    game_map = grid(("r02", "r05"))
    catalog = load_default_catalog()
    for fog in (False, True):
        settings = Settings(seed=1, max_turns=10, fog=fog)
        state = initial_state(game_map, catalog, settings)
        state.turn = 1
        text = past_turn_text(state, game_map, catalog, settings, A, _battle_record(True))
        assert "You assaulted across the river from r02" in text


def test_a_clash_line_never_says_across_the_river():
    game_map = grid(("r02", "r05"))
    text = _brief(game_map, turn=1, record=_battle_record(False, "clash")).situation_text()
    assert "Clash on the border between r02 and r05" in text
    assert "river" not in text
