"""Tests for the engine with supply in play (docs/contracts.md section 12.5):
the combat set, the x0.7 in battle, supply_cut / supply_restored, no
recovery and attrition out of supply, paused queues, income, the stored
cut_off and the settings checks. Supply off is covered by every other engine
test, which must pass unchanged.

Every scenario is a small hand-built map. Orders are built as ``ValidOrders``
directly, so each one must fit the state as validation would leave it.
"""

from __future__ import annotations

import json
import random

import pytest

from frontlines.engine import movement as movement_module
from frontlines.engine.combat import _power, resolve_battle
from frontlines.engine.resolve import resolve_turn
from frontlines.model import (
    BuildItem,
    Catalog,
    ConstructionItem,
    GameMap,
    GameState,
    NationDef,
    NationState,
    Region,
    Settings,
    Unit,
    UnitOrder,
    load_default_catalog,
    unit_sort_key,
)
from frontlines.orders import ValidOrders
from frontlines.supply import cut_off_all, out_of_supply_units

A, B = "ardenia", "valmark"


def catalog_with(**rules) -> Catalog:
    catalog = Catalog.from_dict(load_default_catalog().to_dict())
    catalog.rules.update(rules)
    return catalog


CALM = catalog_with(random_spread=0.0)
SUP = Settings(seed=7, economy=True, supply=True)
ECO = Settings(seed=7, economy=True)


# ---------------------------------------------------------------------------
# A small map with a pocket
# ---------------------------------------------------------------------------
#
#   r01 (A capital) - r02 - r03 (A city)
#                      |      |
#                     r04 - r05 - r06 (B capital)
#
# Ardenia holds r01 to r03, Valmark r04 to r06. When Valmark takes r02,
# Ardenia's r03 is cut off (its neighbours are r02 and r05).

ROWS = {
    # id: (owner, terrain, capacity, production, city, manpower)
    "r01": (A, "urban", 4, 6, True, 3),
    "r02": (A, "plains", 3, 2, False, 1),
    "r03": (A, "plains", 3, 3, True, 2),
    "r04": (B, "plains", 3, 1, False, 1),
    "r05": (B, "plains", 3, 2, False, 1),
    "r06": (B, "urban", 4, 5, True, 3),
}
EDGES = [("r01", "r02"), ("r02", "r03"), ("r02", "r04"), ("r03", "r05"),
         ("r04", "r05"), ("r05", "r06")]


def pocket_map(extra=None) -> GameMap:
    extra = extra or {}
    neighbors = {rid: [] for rid in ROWS}
    for x, y in EDGES:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {
        rid: Region(id=rid, name=rid.upper(), terrain=terrain,
                    neighbors=sorted(neighbors[rid]),
                    resources={"production": production, "manpower": men,
                               **extra.get(rid, {})},
                    capacity=capacity, owner=owner, city=city)
        for rid, (owner, terrain, capacity, production, city, men) in ROWS.items()
    }
    game_map = GameMap(name="pocket", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                                NationDef(B, "Valmark", "#3a6ea5", "r06")],
                       regions=regions)
    game_map.validate()
    return game_map


MAP = pocket_map()
POCKET = {"r02": B}                      # Ardenia's r03 cut off


def U(uid, nation, unit_type, region, move=None, strength=None) -> Unit:
    if strength is None:
        strength = CALM.units[unit_type].max_strength
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order)


def make_state(units, owners=None, game_map=MAP, points=(100, 100), manpower=(60, 60),
               queue=(), construction=(), buildings=None, supply=True,
               resources=False) -> GameState:
    units = {unit.id: unit for unit in sorted(units, key=lambda u: unit_sort_key(u.id))}
    seq = max((unit_sort_key(uid) for uid in units), default=0) + 1
    extra = {"oil": 10, "steel": 10, "oil_income": 0, "steel_income": 0} if resources else {}
    nations = {A: NationState(points[0], manpower=manpower[0], manpower_income=0, **extra),
               B: NationState(points[1], manpower=manpower[1], manpower_income=0, **extra)}
    all_owners = {rid: game_map.regions[rid].owner for rid in sorted(game_map.regions)}
    all_owners.update(owners or {})
    state = GameState(
        turn=0, date="1918-01", status="running", outcome=None, nations=nations,
        owners=all_owners, units=units, build_queue=list(queue), next_unit_seq=seq,
        economy=True, buildings={rid: dict(k) for rid, k in (buildings or {}).items()},
        construction_queue=list(construction), supply=supply,
    )
    if supply:
        state.cut_off = cut_off_all(state, game_map)
    return state


def of_type(events, *types) -> list[dict]:
    return [event for event in events if event["type"] in types]


def types(events) -> list[str]:
    return [event["type"] for event in events]


def snapshot(state: GameState) -> str:
    return json.dumps(state.to_dict(), sort_keys=True)


def play(state, orders=None, game_map=MAP, catalog=CALM, settings=SUP):
    return resolve_turn(state, game_map, catalog, settings, orders or {})


# ---------------------------------------------------------------------------
# Settings and state must agree
# ---------------------------------------------------------------------------

def test_settings_and_state_must_agree_on_supply():
    with pytest.raises(ValueError, match="supply on .* has it off"):
        play(make_state([U("u1", A, "infantry", "r01")], supply=False))
    with pytest.raises(ValueError, match="supply off .* has it on"):
        play(make_state([U("u1", A, "infantry", "r01")]), settings=ECO)


def test_supply_without_the_economy_is_refused():
    state = make_state([U("u1", A, "infantry", "r01")], supply=False)
    state.economy = False
    for nation in state.nations.values():
        nation.manpower = nation.manpower_income = None
    with pytest.raises(ValueError, match="supply on without the economy"):
        play(state, settings=Settings(seed=7, supply=True))


# ---------------------------------------------------------------------------
# supply_cut and supply_restored; the stored cut_off
# ---------------------------------------------------------------------------

def test_a_capture_that_forms_a_pocket_cuts_it_off():
    state = make_state([U("u1", A, "infantry", "r03", strength=6.0),
                        U("u2", A, "infantry", "r01", strength=6.0),
                        U("u5", B, "infantry", "r04", move="r02")])
    result = play(state)

    assert of_type(result.events, "capture")[0]["region"] == "r02"
    assert of_type(result.events, "supply_cut") == [
        {"type": "supply_cut", "nation": A, "regions": ["r03"]}]
    assert not of_type(result.events, "supply_restored")
    assert result.state.cut_off == {A: ["r03"], B: []}
    assert result.state.to_dict()["cut_off"] == {A: ["r03"], B: []}
    # u1 is cut off after movement: no recovery, and it withers. u2 recovers.
    units = result.state.units
    assert units["u1"].strength == 5.0
    assert units["u2"].strength == 7.0
    assert of_type(result.events, "recovery") == [
        {"type": "recovery", "nation": A, "strength": 1.0, "manpower": 1}]
    assert of_type(result.events, "attrition") == [
        {"type": "attrition", "nation": A, "units": ["u1"], "strength": 1.0,
         "destroyed": []}]


def test_a_rejoined_pocket_is_restored_and_recovers():
    state = make_state([U("u1", A, "infantry", "r03", strength=6.0),
                        U("u2", A, "infantry", "r01", move="r02")], owners=POCKET)
    assert state.cut_off == {A: ["r03"], B: []}
    result = play(state)

    assert of_type(result.events, "supply_restored") == [
        {"type": "supply_restored", "nation": A, "regions": ["r03"]}]
    assert not of_type(result.events, "supply_cut", "attrition")
    assert result.state.cut_off == {A: [], B: []}
    assert result.state.units["u1"].strength == 7.0          # back in supply: recovers


def test_a_pocket_captured_by_the_enemy_is_neither_cut_nor_restored():
    state = make_state([U("u5", B, "infantry", "r05", move="r03")], owners=POCKET)
    result = play(state)
    assert result.state.owners["r03"] == B
    assert not of_type(result.events, "supply_cut", "supply_restored")
    assert result.state.cut_off == {A: [], B: []}


def test_a_region_taken_by_a_cut_off_unit_is_reported_cut_off():
    # Ardenia holds r04 and r05, so Valmark's r02 is cut off (and so are
    # Ardenia's r03 to r05). Valmark's unit in r02 takes empty r03.
    owners = {"r02": B, "r04": A, "r05": A}
    state = make_state([U("u5", B, "infantry", "r02", move="r03")], owners=owners)
    assert state.cut_off == {A: ["r03", "r04", "r05"], B: ["r02"]}
    result = play(state)
    # r03 is now Valmark's and joined only to r02: cut off, and new to Valmark.
    assert result.state.cut_off == {A: ["r04", "r05"], B: ["r02", "r03"]}
    assert of_type(result.events, "supply_cut") == [
        {"type": "supply_cut", "nation": B, "regions": ["r03"]}]


def test_the_engine_recomputes_and_never_reads_the_stored_cut_off():
    def run(stored):
        state = make_state([U("u1", A, "infantry", "r03"),
                            U("u5", B, "infantry", "r04", move="r02")])
        state.cut_off = stored
        result = play(state)
        return json.dumps(result.events), snapshot(result.state)

    honest = run({A: [], B: []})
    assert run({A: ["r01", "r02"], B: ["r06"]}) == honest
    assert run({}) == honest


# ---------------------------------------------------------------------------
# Attrition and the event order
# ---------------------------------------------------------------------------

def test_attrition_destroys_at_zero_and_events_come_in_the_pinned_order():
    # Both nations pocketed: Ardenia holds r05, so Ardenia's r03 and r05 are
    # cut off from r01 (r02 is Valmark's), and Valmark's r02 and r04 are cut
    # off from r06 (its only neighbour r05 is Ardenia's).
    owners = {"r02": B, "r05": A}
    state = make_state([
        U("u2", A, "infantry", "r03", strength=1.0),
        U("u3", A, "infantry", "r03"),
        U("u10", A, "infantry", "r05", strength=0.5),
        U("u4", A, "infantry", "r01", strength=5.0),
        U("u7", B, "infantry", "r04", strength=1.0),
    ], owners=owners,
        queue=[BuildItem(A, "infantry", "r01", 1)],
        construction=[ConstructionItem(A, "rail", "r01", 1)])
    assert state.cut_off == {A: ["r03", "r05"], B: ["r02", "r04"]}
    result = play(state)

    assert types(result.events) == [
        "recovery",
        "attrition", "unit_destroyed", "unit_destroyed",
        "attrition", "unit_destroyed",
        "unit_built", "construction_done", "income", "income",
    ]
    attrition = of_type(result.events, "attrition")
    assert attrition == [
        {"type": "attrition", "nation": A, "units": ["u2", "u3", "u10"],
         "strength": 2.5, "destroyed": ["u2", "u10"]},
        {"type": "attrition", "nation": B, "units": ["u7"], "strength": 1.0,
         "destroyed": ["u7"]},
    ]
    assert of_type(result.events, "unit_destroyed") == [
        {"type": "unit_destroyed", "unit": "u2", "nation": A, "unit_type": "infantry",
         "region": "r03", "cause": "attrition"},
        {"type": "unit_destroyed", "unit": "u10", "nation": A, "unit_type": "infantry",
         "region": "r05", "cause": "attrition"},
        {"type": "unit_destroyed", "unit": "u7", "nation": B, "unit_type": "infantry",
         "region": "r04", "cause": "attrition"},
    ]
    units = result.state.units
    assert sorted(units, key=unit_sort_key) == ["u3", "u4", "u11"]
    assert units["u3"].strength == 9.0
    assert units["u4"].strength == 6.0                 # in supply: recovers
    assert units["u11"].strength == 10.0                # built after attrition


def test_supply_events_come_after_movement_and_before_recovery():
    state = make_state([U("u1", A, "infantry", "r03"),
                        U("u2", A, "infantry", "r01", strength=5.0),
                        U("u5", B, "infantry", "r04", move="r02")])
    result = play(state, {A: ValidOrders(builds=[("infantry", "r01")]), B: None})
    assert types(result.events) == [
        "build_started", "move", "capture", "supply_cut", "recovery", "attrition",
        "unit_built", "income", "income"]


def test_a_unit_that_fought_this_turn_still_withers():
    # u1 in the pocket assaults r02 and is held; it is out of supply after
    # movement and loses its attrition on top of its battle losses.
    state = make_state([U("u1", A, "infantry", "r03", move="r02"),
                        U("u5", B, "infantry", "r02")], owners=POCKET)
    result = play(state)
    battle = of_type(result.events, "battle")[0]
    assert battle["result"] == "defender_held"
    lost_in_battle = battle["losses"][A]["strength_lost"]
    assert result.state.units["u1"].strength == round(10.0 - lost_in_battle - 1.0, 1)
    assert of_type(result.events, "attrition")[0]["units"] == ["u1"]


def test_attrition_follows_the_catalog_and_zero_means_none():
    def after(catalog):
        state = make_state([U("u1", A, "infantry", "r03")], owners=POCKET)
        return play(state, catalog=catalog)

    result = after(catalog_with(random_spread=0.0, supply_attrition=2.5))
    assert result.state.units["u1"].strength == 7.5
    assert of_type(result.events, "attrition")[0]["strength"] == 2.5

    result = after(catalog_with(random_spread=0.0, supply_attrition=0.0))
    assert result.state.units["u1"].strength == 10.0
    assert not of_type(result.events, "attrition", "unit_destroyed")


def test_attrition_runs_before_the_victory_summary():
    # Ardenia takes Valmark's capital: every Valmark region is cut off, so its
    # units wither before the outcome's strength summary is taken.
    state = make_state([U("u1", A, "infantry", "r05", move="r06"),
                        U("u7", B, "infantry", "r04")], owners={"r05": A})
    result = play(state)
    assert result.state.outcome["type"] == "capital_capture"
    assert result.state.units["u7"].strength == 9.0
    assert result.state.outcome["strength"][B]["total_strength"] == 9.0
    assert types(result.events)[-1] == "game_over"
    assert result.state.cut_off[B] == ["r04"]


# ---------------------------------------------------------------------------
# Battles: the x0.7 and the combat set
# ---------------------------------------------------------------------------

PLAIN = Region("r09", "Test", "plains", [], {"production": 1}, 6, B, False)
HILLS = Region("r09", "Test", "hills", [], {"production": 1}, 6, B, False)
ONE_ROUND = catalog_with(random_spread=0.0, battle_rounds=1, break_threshold=0.0)


def hit(start, damage):
    return round(start - min(round(damage, 1), start), 1)


@pytest.mark.parametrize("kind, attacking",
                         [("assault", True), ("assault", False), ("clash", True)])
def test_a_listed_unit_has_its_own_term_times_the_rule(kind, attacking):
    tank = U("u1", A, "tank", "r01", strength=9.0)
    infantry = U("u2", A, "infantry", "r01", strength=7.0)
    crossers = frozenset({"u1"}) if kind == "assault" and attacking else frozenset()

    def power(units, listed):
        return _power(units, ONE_ROUND, HILLS, kind, attacking, 2, crossers,
                      out_of_supply=frozenset(listed))

    tank_alone = power([tank], ())
    infantry_alone = power([infantry], ())
    mult = ONE_ROUND.rule("supply_combat_mult")
    assert mult == 0.7
    assert power([tank], {"u1"}) == pytest.approx(tank_alone * mult)
    # Only the listed unit's term changes; the side multipliers apply after.
    if kind == "assault" and attacking:
        side = 1 + ONE_ROUND.rules["flank_bonus"]
    elif kind == "assault":
        side = ONE_ROUND.terrain["hills"].defense_mult
    else:
        side = 1.0
    assert power([tank, infantry], {"u1"}) == pytest.approx(
        side * (tank_alone / side * mult + infantry_alone / side))
    assert power([tank, infantry], {"u2"}) == pytest.approx(
        side * (tank_alone / side + infantry_alone / side * mult))


def test_unlisted_units_give_exactly_the_numbers_from_before_supply():
    rng_state = random.Random(5)
    for _ in range(50):
        kind = rng_state.choice(["assault", "clash"])
        def side(nation, prefix):
            return [U(f"u{prefix}{n}", nation, rng_state.choice(sorted(CALM.units)), "r01",
                      strength=rng_state.randint(1, 60) / 10) for n in range(3)]
        attackers, defenders = side(A, 1), side(B, 2)
        catalog = catalog_with()
        copies = [[Unit.from_dict(u.to_dict()) for u in group]
                  for group in (attackers, defenders)]
        plain = resolve_battle(attackers, defenders, HILLS, catalog, random.Random(9),
                               kind, 2, fort_mult=1.2)
        listed = resolve_battle(copies[0], copies[1], HILLS, catalog, random.Random(9),
                                kind, 2, fort_mult=1.2,
                                out_of_supply=frozenset({"u99", "u98"}))
        assert plain == listed
        assert [u.strength for u in attackers + defenders] == [
            u.strength for u in copies[0] + copies[1]]


def test_assault_and_clash_damage_with_a_listed_attacker_and_defender():
    scale = ONE_ROUND.rules["damage_scale"]
    mult = 0.7
    # Assault on plains: a full tank (attack 8) against infantry at 8.0
    # (defense 5, frac 0.8). Listing each side in turn shrinks its damage.
    for listed, tank_dealt, infantry_dealt in [
            ((), 8 * scale, 5 * 0.8 * scale),
            (("u1",), 8 * mult * scale, 5 * 0.8 * scale),
            (("u2",), 8 * scale, 5 * 0.8 * mult * scale),
            (("u1", "u2"), 8 * mult * scale, 5 * 0.8 * mult * scale)]:
        tank = U("u1", A, "tank", "r01")
        infantry = U("u2", B, "infantry", "r01", strength=8.0)
        resolve_battle([tank], [infantry], PLAIN, ONE_ROUND, random.Random(1),
                       "assault", 1, out_of_supply=frozenset(listed))
        assert infantry.strength == hit(8.0, tank_dealt), listed
        assert tank.strength == hit(12.0, infantry_dealt), listed
    # Clash: both sides use attack, both listed.
    tank = U("u1", A, "tank", "r01")
    infantry = U("u2", B, "infantry", "r01", strength=8.0)
    resolve_battle([tank], [infantry], PLAIN, ONE_ROUND, random.Random(1), "clash", 1,
                   out_of_supply=frozenset({"u1", "u2"}))
    assert infantry.strength == hit(8.0, 8 * mult * scale)
    assert tank.strength == hit(12.0, 3 * 0.8 * mult * scale)


def test_the_combat_set_is_the_start_of_turn_status_for_every_battle(monkeypatch):
    # u1 starts in the pocket r03. Tick 1: Ardenia's u2 retakes empty r02, so
    # r03 is joined again. Tick 2: Valmark's cavalry u6 (r06 -> r05 -> r03)
    # assaults r03. u1 is in supply by then, but fights out of supply, as it
    # was at the start. u2, in supply at the start, is never listed.
    seen = []
    real = movement_module.resolve_battle

    def spy(*args, **kwargs):
        seen.append(kwargs.get("out_of_supply"))
        return real(*args, **kwargs)

    monkeypatch.setattr(movement_module, "resolve_battle", spy)
    state = make_state([U("u1", A, "infantry", "r03"),
                        U("u2", A, "infantry", "r01", move="r02"),
                        U("u6", B, "cavalry", "r06", move="r03")], owners=POCKET)
    start = out_of_supply_units(state, MAP)
    assert start == frozenset({"u1"})
    result = play(state)

    battle = of_type(result.events, "battle")[0]
    assert battle["tick"] == 2 and battle["region"] == "r03"
    assert seen == [frozenset({"u1"})]
    assert of_type(result.events, "supply_restored")[0]["regions"] == ["r03"]


def test_a_cut_off_unit_that_moves_first_still_fights_out_of_supply(monkeypatch):
    # Ardenia's r03 and r05 are a pocket (r02 is Valmark's). Cavalry u1 moves
    # r03 -> r05 at tick 1 and assaults Valmark's capital r06 at tick 2.
    seen = []
    real = movement_module.resolve_battle

    def spy(*args, **kwargs):
        seen.append(kwargs.get("out_of_supply"))
        return real(*args, **kwargs)

    monkeypatch.setattr(movement_module, "resolve_battle", spy)
    state = make_state([U("u1", A, "cavalry", "r03", move="r06"),
                        U("u7", B, "infantry", "r06")], owners={"r02": B, "r05": A})
    assert out_of_supply_units(state, MAP) == frozenset({"u1"})
    result = play(state)
    assert [(e["unit"], e["to"], e["tick"]) for e in of_type(result.events, "move")][:1] == [
        ("u1", "r05", 1)]
    battle = of_type(result.events, "battle")[0]
    assert (battle["tick"], battle["region"], battle["attacker_units"]) == (2, "r06", ["u1"])
    assert seen == [frozenset({"u1"})]


def test_a_supplied_unit_that_marches_into_enemy_land_is_not_listed(monkeypatch):
    # Ardenia's cavalry u3, in supply at the start, moves r01 -> r02 and
    # assaults Valmark's r04 at tick 2: it fights supplied.
    seen = []
    real = movement_module.resolve_battle

    def spy(*args, **kwargs):
        seen.append(kwargs.get("out_of_supply"))
        return real(*args, **kwargs)

    monkeypatch.setattr(movement_module, "resolve_battle", spy)
    state = make_state([U("u3", A, "cavalry", "r01", move="r04"),
                        U("u5", B, "infantry", "r04")])
    play(state)
    assert seen and all(listed == frozenset() for listed in seen)


def test_movement_without_supply_passes_an_empty_set(monkeypatch):
    seen = []
    real = movement_module.resolve_battle

    def spy(*args, **kwargs):
        seen.append(kwargs.get("out_of_supply"))
        return real(*args, **kwargs)

    monkeypatch.setattr(movement_module, "resolve_battle", spy)
    # The same pocket with supply off: no one is out of supply.
    state = make_state([U("u1", A, "infantry", "r03", move="r02"),
                        U("u5", B, "infantry", "r02")], owners=POCKET, supply=False)
    result = play(state, settings=ECO)
    assert seen == [frozenset()]
    assert not of_type(result.events, "supply_cut", "attrition")
    assert "cut_off" not in result.state.to_dict()


# ---------------------------------------------------------------------------
# Production, construction and income in a pocket
# ---------------------------------------------------------------------------

def test_a_queued_unit_in_a_cut_off_city_waits_without_counting_down():
    state = make_state([], owners=POCKET, queue=[
        BuildItem(A, "infantry", "r03", 1),
        BuildItem(A, "tank", "r03", 3),
        BuildItem(A, "infantry", "r01", 2),
    ])
    result = play(state)
    delayed = of_type(result.events, "build_delayed")
    assert delayed == [
        {"type": "build_delayed", "nation": A, "unit_type": "infantry", "region": "r03",
         "reason": "cut_off"},
        {"type": "build_delayed", "nation": A, "unit_type": "tank", "region": "r03",
         "reason": "cut_off"},
    ]
    assert [(item.region, item.turns_left) for item in result.state.build_queue] == [
        ("r03", 1), ("r03", 3), ("r01", 1)]
    assert not of_type(result.events, "unit_built")

    # Joined again: the queue resumes from where it stopped.
    state = result.state
    state.owners["r02"] = A
    again = play(state)
    assert not of_type(again.events, "build_delayed")
    assert [e["unit_type"] for e in of_type(again.events, "unit_built")] == [
        "infantry", "infantry"]
    assert [(item.region, item.turns_left) for item in again.state.build_queue] == [
        ("r03", 2)]


def test_a_queued_unit_in_a_captured_pocket_is_lost_not_delayed():
    state = make_state([U("u5", B, "infantry", "r05", move="r03")], owners=POCKET,
                       queue=[BuildItem(A, "infantry", "r03", 2)])
    result = play(state)
    assert of_type(result.events, "build_lost") == [
        {"type": "build_lost", "nation": A, "unit_type": "infantry", "region": "r03"}]
    assert not of_type(result.events, "build_delayed")


def test_a_construction_in_a_cut_off_region_waits_silently():
    state = make_state([], owners=POCKET, construction=[
        ConstructionItem(A, "rail", "r03", 1),
        ConstructionItem(A, "factory", "r01", 4),
    ])
    result = play(state)
    assert not of_type(result.events, "construction_done")
    assert [(item.region, item.turns_left) for item in result.state.construction_queue] == [
        ("r03", 1), ("r01", 3)]
    state = result.state
    state.owners["r02"] = A
    again = play(state)
    assert of_type(again.events, "construction_done")[0]["region"] == "r03"


def test_a_pocket_formed_this_turn_pauses_items_queued_before():
    state = make_state([U("u5", B, "infantry", "r04", move="r02")],
                       queue=[BuildItem(A, "infantry", "r03", 1)],
                       construction=[ConstructionItem(A, "rail", "r03", 1)])
    result = play(state)
    assert of_type(result.events, "supply_cut")
    assert of_type(result.events, "build_delayed")[0]["reason"] == "cut_off"
    assert result.state.build_queue[0].turns_left == 1
    assert result.state.construction_queue[0].turns_left == 1


def test_cut_off_regions_pay_no_income():
    game_map = pocket_map({"r03": {"oil": 2}, "r05": {"steel": 1}, "r01": {"steel": 1}})
    owners = {"r02": B, "r05": A}             # Ardenia: r03 and r05 cut off
    state = make_state([], owners=owners, game_map=game_map, points=(0, 0),
                       manpower=(0, 0), buildings={"r03": {"factory": 1}, "r01": {"factory": 1}},
                       resources=True)
    result = play(state, game_map=game_map)
    income = {event["nation"]: event for event in of_type(result.events, "income")}
    factory = CALM.buildings["factory"].production_per_level
    # Ardenia: only r01 pays (production 6, men 3, steel 1, one factory).
    assert income[A] == {"type": "income", "nation": A, "amount": 6 + factory,
                         "manpower": 3, "oil": 0, "steel": 1}
    # Valmark: r06 alone is joined (r02 and r04 hang off Ardenia's r05).
    assert result.state.cut_off == {A: ["r03", "r05"], B: ["r02", "r04"]}
    assert income[B] == {"type": "income", "nation": B, "amount": 5, "manpower": 3,
                         "oil": 0, "steel": 0}
    nation = result.state.nations[A]
    assert (nation.income, nation.manpower_income, nation.oil_income,
            nation.steel_income) == (6 + factory, 3, 0, 1)


def test_income_judges_the_state_after_movement():
    # The pocket forms this turn, so r03 pays nothing this turn.
    state = make_state([U("u5", B, "infantry", "r04", move="r02")], points=(0, 0))
    result = play(state)
    income = {event["nation"]: event for event in of_type(result.events, "income")}
    assert income[A]["amount"] == 6               # r01 only: r02 lost, r03 cut off
    assert income[B]["amount"] == 1 + 2 + 5 + 2   # r02 is joined to Valmark's land


# ---------------------------------------------------------------------------
# Orders that validation never accepts
# ---------------------------------------------------------------------------

def test_a_build_or_construction_in_a_region_cut_off_at_the_start_raises():
    state = make_state([], owners=POCKET)
    with pytest.raises(ValueError, match="cut off"):
        play(state, {A: ValidOrders(builds=[("infantry", "r03")])})
    with pytest.raises(ValueError, match="cut off"):
        play(state, {A: ValidOrders(construct=[("rail", "r03")])})
    # The same orders on joined land are fine.
    result = play(make_state([]), {A: ValidOrders(builds=[("infantry", "r03")],
                                                  construct=[("rail", "r03")])})
    assert of_type(result.events, "build_started", "construction_started")


# ---------------------------------------------------------------------------
# Determinism and resume
# ---------------------------------------------------------------------------

def _supply_game(catalog, round_trip_at=None):
    state = make_state([
        U("u1", A, "infantry", "r03"), U("u2", A, "infantry", "r01", strength=6.0),
        U("u3", A, "cavalry", "r01"),
        U("u5", B, "infantry", "r04"), U("u6", B, "cavalry", "r06"),
        U("u7", B, "infantry", "r05", strength=7.5),
    ], queue=[BuildItem(A, "infantry", "r03", 2)],
        construction=[ConstructionItem(A, "rail", "r03", 2)])
    turns = [
        {A: None, B: ValidOrders(unit_orders={"u5": UnitOrder("move", "r02")})},
        {A: None, B: ValidOrders(unit_orders={"u6": UnitOrder("move", "r05")})},
        {A: ValidOrders(unit_orders={"u3": UnitOrder("move", "r02"),
                                     "u2": UnitOrder("move", "r02")}), B: None},
        {}, {A: ValidOrders(unit_orders={"u1": UnitOrder("move", "r05")}), B: None}, {},
    ]
    history = []
    for index, orders in enumerate(turns):
        if index == round_trip_at:
            state = GameState.from_dict(json.loads(json.dumps(state.to_dict())))
        result = resolve_turn(state, MAP, catalog, SUP, orders)
        history.append((json.dumps(result.events), snapshot(result.state)))
        state = result.state
        if state.status != "running":
            break
    return history


def test_supply_turns_are_deterministic_and_survive_a_resume():
    catalog = catalog_with()                              # random spread on
    straight = _supply_game(catalog)
    assert straight == _supply_game(catalog)
    for turn in range(1, len(straight)):
        assert _supply_game(catalog, round_trip_at=turn) == straight
    events = " ".join(item[0] for item in straight)
    for kind in ("supply_cut", "attrition", "battle"):
        assert f'"{kind}"' in events
    assert all('"cut_off"' in item[1] for item in straight)
