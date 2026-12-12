"""Part A5 of phase 6 stage A: scripted leaders with a staff and scripted
generals (docs/contracts.md 17.11).

A small hand-built world with two separate fronts for each side::

           r01* (A)
          /    \\
    r07 - r02    r03       A
      \\    |      |
         r04     r05       B
            \\   /
             r06* (B)

r07 and r02 touch, so Ardenia's fronts are {r02, r07} and {r03}; Valmark's
are {r04} and {r05}. r01 and r06 are the capitals. Every region holds 4.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from frontlines import command
from frontlines.briefing import build_briefing, build_general_briefing
from frontlines.engine.resolve import resolve_turn
from frontlines.leaders import scripted
from frontlines.leaders.scripted import GENERAL_NAMES, STAFF_MIN_UNITS, ScriptedLeader
from frontlines.model import (
    GameMap,
    GameState,
    General,
    NationDef,
    NationState,
    Region,
    Settings,
    Unit,
    UnitOrder,
    general_sort_key,
    unit_sort_key,
)
from frontlines.orders import validate_general_orders, validate_orders

from command_world import calm_catalog

A, B = "ardenia", "valmark"
ROWS = {
    # id: (owner, terrain, city, name)
    "r01": (A, "plains", True, "Aldmark"),
    "r02": (A, "plains", False, "Brenn"),
    "r03": (A, "plains", False, "Corvel"),
    "r04": (B, "plains", False, "Dask"),
    "r05": (B, "plains", False, "Ebon"),
    "r06": (B, "plains", True, "Fenmoor"),
    "r07": (A, "plains", False, "Gorse"),
}
EDGES = [("r01", "r02"), ("r01", "r03"), ("r02", "r04"), ("r03", "r05"),
         ("r04", "r06"), ("r05", "r06"), ("r07", "r02"), ("r07", "r04")]
CATALOG = calm_catalog()
FREE = Settings(seed=7, command=True, command_nations=(A, B))
PAID = Settings(seed=7, command=True, command_nations=(A, B), command_paid=(A, B))


def make_map() -> GameMap:
    neighbors = {rid: [] for rid in ROWS}
    for x, y in EDGES:
        neighbors[x].append(y)
        neighbors[y].append(x)
    regions = {rid: Region(id=rid, name=name, terrain=terrain, neighbors=sorted(neighbors[rid]),
                           resources={"production": 2}, capacity=4, owner=owner, city=city)
               for rid, (owner, terrain, city, name) in ROWS.items()}
    game_map = GameMap(name="fronts", seed=None, width=100, height=100,
                       nations=[NationDef(A, "Ardenia", "#b5483a", "r01"),
                                NationDef(B, "Valmark", "#3a6ea5", "r06")],
                       regions=regions)
    game_map.validate()
    return game_map


MAP = make_map()


def U(uid: str, nation: str, region: str, general: str | None = None,
      unit_type: str = "infantry", strength: float | None = None,
      move: str | None = None) -> Unit:
    if strength is None:
        strength = CATALOG.units[unit_type].max_strength
    order = UnitOrder("move", move) if move else UnitOrder("hold")
    return Unit(uid, nation, unit_type, region, float(strength), order, general)


def G(name: str, directive: str = "Hold.", appointed: int = 1) -> General:
    return General(name=name, directive=directive, appointed_turn=appointed,
                   directive_turn=appointed)


def world(units, generals=None, points=(20, 20), owners=None, turn=3) -> GameState:
    generals = generals or {}
    units = {u.id: u for u in sorted(units, key=lambda u: unit_sort_key(u.id))}
    nations = {nid: NationState(production_points=pts, generals=dict(generals.get(nid, {})))
               for nid, pts in zip((A, B), points)}
    seq = max((general_sort_key(g) for staff in generals.values() for g in staff), default=0)
    return GameState(
        turn=turn, date="1918-04", status="running", outcome=None, nations=nations,
        owners=dict(owners or {rid: row[0] for rid, row in ROWS.items()}), units=units,
        build_queue=[], next_unit_seq=max(unit_sort_key(u) for u in units) + 1,
        next_general_seq=seq + 1)


def leader_turn(state, strategy="aggressor", nation=A, settings=FREE, catalog=CATALOG):
    """The scripted leader's raw orders, checked: they must give no rejection."""
    briefing = build_briefing(state, MAP, catalog, settings, nation, None)
    orders = ScriptedLeader(strategy, nation, 42).take_turn(briefing, 30.0).orders
    valid, rejections = validate_orders(state, MAP, catalog, settings, nation, orders)
    assert rejections == []
    return orders, valid


def general_turn(state, gid, strategy="aggressor", nation=A, settings=FREE, seed=42):
    briefing = build_general_briefing(state, MAP, CATALOG, settings, nation, gid, None)
    orders = ScriptedLeader(strategy, nation, seed).take_turn(briefing, 30.0).orders
    valid, rejections = validate_general_orders(state, MAP, CATALOG, settings, nation, gid,
                                                orders)
    assert rejections == []
    return orders, valid


def moves(orders) -> dict[str, str]:
    """Unit id -> target of each move in ``unit_orders``."""
    return {uid: item["target"] for item in orders["unit_orders"] if item["action"] == "move"
            for uid in item["unit_ids"]}


def resolve(state, settings=FREE, a=None, b=None, general_orders=None):
    return resolve_turn(state, MAP, CATALOG, settings, {A: a, B: b}, general_orders)


@pytest.fixture(autouse=True)
def small_fronts(monkeypatch):
    """The fronts of this small world hold two or three units: a general is
    appointed to one with 2 here (the real threshold has its own test)."""
    monkeypatch.setattr(scripted, "STAFF_MIN_UNITS", 2)


# A quiet board: a strong Valmark sitting on both of Ardenia's fronts, so
# neither the leader nor its generals would attack.
def quiet(*ardenia, generals=None, points=(20, 20)):
    enemy = [U(f"u{60 + i}", B, r, unit_type="infantry") for i, r in
             enumerate(["r04", "r04", "r04", "r04", "r05", "r05", "r05", "r05", "r06"])]
    return world(list(ardenia) + enemy, generals=generals, points=points)


# ---------------------------------------------------------------------------
# Fronts, assignment and names
# ---------------------------------------------------------------------------

def test_each_front_gets_one_general_the_largest_first():
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"), U("u4", A, "r02"),
                  U("u5", A, "r03"), U("u6", A, "r03"))
    orders, valid = leader_turn(state)
    items = orders["command"]
    assert [i["general"] for i in items] == ["Voss", "Adler"]
    big, small = items
    assert big["action"] == "assign" and big["unit_ids"] == ["u2", "u3", "u4"]
    # The aggressor's standing stance: attack, naming its first target there.
    assert big["directive"] == "Attack r04. Front: r02, r07."
    assert small["unit_ids"] == ["u5", "u6"] and small["directive"] == "Attack r05. Front: r03."
    # The capital garrison stays the leader's.
    assert [c.action for c in valid.command] == ["appoint", "appoint"]
    result = resolve(state, a=valid)
    generals = result.state.nations[A].generals
    assert {g.name for g in generals.values()} == {"Voss", "Adler"}
    assert result.state.units["u1"].general is None
    assert {u: result.state.units[u].general for u in ("u2", "u3", "u4")} == \
        {"u2": "g1", "u3": "g1", "u4": "g1"}


def test_a_front_with_too_few_units_gets_no_general(monkeypatch):
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"), U("u5", A, "r03"))
    orders, _ = leader_turn(state)
    assert [(i["general"], i["unit_ids"]) for i in orders["command"]] == [
        ("Voss", ["u2", "u3"])]
    # The real threshold: a front of 3 gets none, a front of 4 one.
    assert STAFF_MIN_UNITS == 4
    monkeypatch.setattr(scripted, "STAFF_MIN_UNITS", STAFF_MIN_UNITS)
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"), U("u4", A, "r02"),
                  *[U(f"u{5 + i}", A, "r03") for i in range(4)])
    orders, _ = leader_turn(state)
    assert [(i["general"], i["unit_ids"]) for i in orders["command"]] == [
        ("Voss", ["u5", "u6", "u7", "u8"])]


def test_fronts_sharing_an_enemy_neighbour_are_one_front():
    # Valmark took the capital r01: r02 and r03 both touch it, so they are one
    # front with r07 (r02 and r03 do not touch). On the usual board Valmark's
    # r04 and r05 meet only through their own r06: two fronts.
    owners = {rid: row[0] for rid, row in ROWS.items()} | {"r01": B}
    units = [U("u2", A, "r02"), U("u3", A, "r03"), U("u60", B, "r01"), U("u61", B, "r06")]
    state = world(units, owners=owners)
    briefing = build_briefing(state, MAP, CATALOG, FREE, A, None)
    planner = scripted._Planner(briefing, scripted.STYLES["turtle"], "turtle", None)
    assert planner._fronts() == [["r02", "r03", "r07"]]
    briefing = build_briefing(quiet(U("u1", A, "r01")), MAP, CATALOG, FREE, B, None)
    planner = scripted._Planner(briefing, scripted.STYLES["turtle"], "turtle", None)
    assert planner._fronts() == [["r04"], ["r05"]]


def test_units_that_reach_a_front_this_turn_go_with_it():
    # The aggressor sends u8 and u9 from the capital to r02 (one step): they
    # go to that front's general now, not a turn later.
    state = quiet(U("u1", A, "r01"), U("u8", A, "r01"), U("u9", A, "r01"),
                  U("u2", A, "r02"), U("u3", A, "r07"), U("u5", A, "r03"), U("u6", A, "r03"))
    orders, valid = leader_turn(state)
    assert moves(orders) == {"u8": "r02", "u9": "r02"}
    assert [(i["general"], i["unit_ids"]) for i in orders["command"]] == [
        ("Voss", ["u2", "u3", "u8", "u9"]), ("Adler", ["u5", "u6"])]
    result = resolve(state, a=valid)
    assert result.state.units["u8"].general == "g1"
    assert result.state.units["u8"].region == "r02"


def test_a_general_with_no_front_takes_one_before_a_new_general_is_appointed():
    # Ardenia took r05: r03 is no longer on the border, so g2's front is gone;
    # he takes {r02, r07}, which has no general, and his old units go back.
    owners = {rid: row[0] for rid, row in ROWS.items()} | {"r05": A}
    units = [U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"),
             U("u5", A, "r03", "g2"), U("u6", A, "r03", "g2"),
             U("u60", B, "r04"), U("u61", B, "r04"), U("u62", B, "r04"), U("u63", B, "r04"),
             U("u64", B, "r06"), U("u65", B, "r06"), U("u66", B, "r06"), U("u67", B, "r06")]
    state = world(units, generals={A: {"g2": G("Adler", "Attack to retake. Front: r03.")}},
                  owners=owners)
    orders, valid = leader_turn(state, strategy="turtle")
    assert orders["command"] == [
        {"general": "g2", "action": "assign", "unit_ids": ["u2", "u3"],
         "directive": "Attack to retake. Front: r02, r07."},
        {"general": None, "action": "assign", "unit_ids": ["u5", "u6"], "directive": None}]
    result = resolve(state, a=valid)
    assert list(result.state.nations[A].generals) == ["g2"]
    assert result.state.units["u2"].general == "g2"


def test_no_more_generals_than_the_limit():
    catalog = calm_catalog(command_max_generals=1)
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"),
                  U("u5", A, "r03"), U("u6", A, "r03"))
    orders, _ = leader_turn(state, catalog=catalog)
    assert [i["general"] for i in orders["command"]] == ["Voss"]
    # With the one slot taken, the other front stays the leader's.
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g1"),
                  U("u5", A, "r03"), U("u6", A, "r03"),
                  generals={A: {"g1": G("Voss", "Attack r04. Front: r02, r07.")}})
    orders, _ = leader_turn(state, catalog=catalog)
    assert orders["command"] == []


def test_names_come_from_each_nations_half_of_the_list():
    # Ardenia sorts first: even indexes; Valmark the odd ones.
    assert GENERAL_NAMES[0::2][:2] == ("Voss", "Adler")
    assert GENERAL_NAMES[1::2][:2] == ("Kern", "Brandt")
    assert len({n.casefold() for n in GENERAL_NAMES}) == len(GENERAL_NAMES)
    for name in GENERAL_NAMES:
        assert command.check_general_name(name) == name
    units = [U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"), U("u5", A, "r03"),
             U("u6", A, "r03"),
             U("u20", B, "r06"), U("u21", B, "r04"), U("u22", B, "r04"),
             U("u23", B, "r05"), U("u24", B, "r05")]
    orders, _ = leader_turn(world(units), strategy="turtle", nation=B)
    assert [i["general"] for i in orders["command"]] == ["Kern", "Brandt"]


def test_a_new_general_takes_the_first_name_no_general_has_now():
    # Voss holds {r03}; the larger front gets the next free name, Adler.
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"),
                  U("u5", A, "r03", "g4"), U("u6", A, "r03", "g4"),
                  generals={A: {"g4": G("Voss", "Attack r05. Front: r03.")}})
    orders, _ = leader_turn(state)
    assert [(i["general"], i["unit_ids"]) for i in orders["command"]] == [
        ("Adler", ["u2", "u3"])]
    # A name freed by a retired general is used again.
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"),
                  U("u5", A, "r03", "g4"), U("u6", A, "r03", "g4"),
                  generals={A: {"g4": G("Adler", "Attack r05. Front: r03.")}})
    orders, _ = leader_turn(state)
    assert orders["command"][0]["general"] == "Voss"


def test_past_the_list_names_take_a_number():
    planner_names = set(n.casefold() for n in GENERAL_NAMES[0::2])
    state = quiet(U("u1", A, "r01"))
    briefing = build_briefing(state, MAP, CATALOG, FREE, A, None)
    planner = scripted._Planner(briefing, scripted.STYLES["turtle"], "turtle", None)
    assert planner._new_general_name(planner_names) == "Voss 2"


def test_a_standing_general_keeps_his_front_and_gets_its_new_units():
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g1"),
                  U("u4", A, "r02"), U("u5", A, "r03", "g2"), U("u6", A, "r03", "g2"),
                  generals={A: {"g1": G("Voss", "Attack r04. Front: r02, r07."),
                                "g2": G("Adler", "Take r05.")}})
    orders, valid = leader_turn(state)
    # g1: only the new unit, directive unchanged (null); g2: a new directive only.
    assert orders["command"] == [
        {"general": "g1", "action": "assign", "unit_ids": ["u4"], "directive": None},
        {"general": "g2", "action": "assign", "unit_ids": [], "directive": "Attack r05. Front: r03."},
    ]
    result = resolve(state, a=valid)
    assert result.state.units["u4"].general == "g1"
    assert result.state.nations[A].generals["g2"].directive == "Attack r05. Front: r03."


def test_nothing_changes_gives_no_item():
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g1"),
                  generals={A: {"g1": G("Voss", "Attack r04. Front: r02, r07.")}})
    orders, _ = leader_turn(state)
    assert orders["command"] == []


def test_the_general_with_most_of_a_fronts_units_takes_it():
    # Both generals have units in {r02, r07}: g2 has more, so he takes it, and
    # g1 is left with no front: his units go back to the leader.
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g2"),
                  U("u4", A, "r02", "g2"),
                  generals={A: {"g1": G("Voss", "Hold."), "g2": G("Adler", "Hold.")}})
    orders, valid = leader_turn(state)
    assert orders["command"] == [
        {"general": "g2", "action": "assign", "unit_ids": ["u2"],
         "directive": "Attack r04. Front: r02, r07."}]
    result = resolve(state, a=valid)
    retired = [e for e in result.events if e["type"] == "general_retired"]
    assert [e["general"] for e in retired] == ["g1"]


def test_units_off_their_front_and_the_capital_garrison_go_back_to_the_leader():
    # g1 has a unit in the capital (the garrison) and one in r03, which is
    # g2's front; nothing of his stands in his own front any more but u2.
    state = quiet(U("u1", A, "r01", "g1"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g1"),
                  U("u5", A, "r03", "g1"), U("u6", A, "r03", "g2"), U("u7", A, "r03", "g2"),
                  generals={A: {"g1": G("Voss", "Attack r04. Front: r02, r07."),
                                "g2": G("Adler", "Attack r05. Front: r03.")}})
    orders, valid = leader_turn(state)
    assert orders["command"] == [
        {"general": "g2", "action": "assign", "unit_ids": ["u5"], "directive": None},
        {"general": None, "action": "assign", "unit_ids": ["u1"], "directive": None}]
    result = resolve(state, a=valid)
    assert result.state.units["u1"].general is None
    assert result.state.units["u5"].general == "g2"


def test_a_general_with_no_front_left_loses_every_unit_and_retires():
    # Ardenia took r05: r03 is no longer on the border, so g2's front is gone.
    owners = {rid: row[0] for rid, row in ROWS.items()} | {"r05": A}
    units = [U("u1", A, "r01"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g1"),
             U("u5", A, "r03", "g2"), U("u6", A, "r03", "g2"),
             U("u60", B, "r04"), U("u61", B, "r04"), U("u62", B, "r04"), U("u63", B, "r04"),
             U("u64", B, "r06"), U("u65", B, "r06"), U("u66", B, "r06"), U("u67", B, "r06")]
    state = world(units, generals={A: {"g1": G("Voss", "Hold. Front: r02, r07."),
                                       "g2": G("Adler", "Hold. Front: r03.")}}, owners=owners)
    orders, valid = leader_turn(state, strategy="turtle")
    released = [i for i in orders["command"] if i["general"] is None]
    assert released == [{"general": None, "action": "assign", "unit_ids": ["u5", "u6"],
                         "directive": None}]
    assert all(i["action"] == "assign" for i in orders["command"])     # never dismiss
    result = resolve(state, a=valid)
    assert "g2" not in result.state.nations[A].generals
    assert [e["general"] for e in result.events if e["type"] == "general_retired"] == ["g2"]


def test_the_leader_never_orders_a_generals_unit():
    # The aggressor would throw everything at r05 and stage the rest; it
    # leaves g1's units to him (never overrules) and orders only its own.
    units = [U("u1", A, "r01"), U("u2", A, "r01"), U("u3", A, "r02", "g1"),
             U("u4", A, "r07", "g1"), U("u5", A, "r03", "g2"), U("u6", A, "r03", "g2"),
             U("u60", B, "r05", strength=1.0), U("u61", B, "r06"), U("u62", B, "r04")]
    state = world(units, generals={A: {"g1": G("Voss"), "g2": G("Adler")}})
    orders, _ = leader_turn(state)
    ordered = {uid for item in orders["unit_orders"] for uid in item["unit_ids"]}
    assert ordered <= {"u1", "u2"}


def test_the_leader_spends_only_what_upkeep_leaves():
    # 22 points, two paid generals at 4: 14 left, so one infantry (10), not two.
    units = [U("u1", A, "r01"), U("u2", A, "r02", "g1"), U("u3", A, "r07", "g1"),
             U("u5", A, "r03", "g2"), U("u6", A, "r03", "g2"),
             U("u60", B, "r04"), U("u61", B, "r05"), U("u62", B, "r06")]
    state = world(units, generals={A: {"g1": G("Voss"), "g2": G("Adler")}}, points=(22, 20))
    assert command.upkeep(state, CATALOG, PAID, A) == 8
    briefing = build_briefing(state, MAP, CATALOG, PAID, A, None)
    spent = set()
    for seed in range(20):
        for strategy in scripted.STRATEGIES:
            orders = ScriptedLeader(strategy, A, seed).take_turn(briefing, 1.0).orders
            _, rejections = validate_orders(state, MAP, CATALOG, PAID, A, orders)
            assert rejections == []
            spent.add(sum(b["count"] * CATALOG.units[b["unit_type"]].cost
                          for b in orders["builds"]))
    assert max(spent) <= 14 and max(spent) > 0


# ---------------------------------------------------------------------------
# Directives: the leader's standing stance
# ---------------------------------------------------------------------------

def test_the_directive_names_the_attack_the_leader_makes_out_of_that_front():
    # r05 is held by a broken unit: the aggressor attacks it from r03 and
    # names it; on {r02, r07} it attacks nothing and names its first target.
    units = [U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"),
             U("u5", A, "r03", unit_type="tank"), U("u6", A, "r03", unit_type="tank"),
             U("u60", B, "r05", strength=1.0), U("u61", B, "r04"), U("u62", B, "r04"),
             U("u63", B, "r04"), U("u64", B, "r04"), U("u65", B, "r06")]
    orders, _ = leader_turn(world(units))
    directives = {i["general"]: i["directive"] for i in orders["command"]}
    assert directives == {"Voss": "Attack r04. Front: r02, r07.",
                          "Adler": "Attack r05. Front: r03."}
    # The leader itself attacks with them this turn (they are still its own).
    assert moves(orders)["u5"] == "r05"


def test_the_leader_plans_with_its_generals_units_but_never_orders_them():
    # The same board with the tanks already under g2: the leader cannot order
    # them, but it plans the attack out of r03 with them and names it.
    units = [U("u1", A, "r01"), U("u5", A, "r03", "g2", unit_type="tank"),
             U("u6", A, "r03", "g2", unit_type="tank"),
             U("u60", B, "r05", strength=1.0), U("u61", B, "r04"), U("u65", B, "r06")]
    state = world(units, generals={A: {"g2": G("Adler", "Hold. Front: r03.")}})
    orders, _ = leader_turn(state)
    assert orders["command"] == [{"general": "g2", "action": "assign", "unit_ids": [],
                                  "directive": "Attack r05. Front: r03."}]
    assert "u5" not in moves(orders)


def test_a_turtle_names_every_region_it_would_retake_there():
    # Valmark took Gorse (r07) and Brenn (r02) is next to it: the turtle's
    # directive names it; with nothing to retake it says so.
    owners = {rid: row[0] for rid, row in ROWS.items()} | {"r07": B}
    units = [U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r02"),
             U("u5", A, "r03"), U("u6", A, "r03"),
             U("u60", B, "r04"), U("u61", B, "r04"), U("u62", B, "r04"), U("u63", B, "r04"),
             U("u64", B, "r07"), U("u65", B, "r07"), U("u66", B, "r07"), U("u67", B, "r07"),
             U("u68", B, "r05"), U("u69", B, "r05"), U("u70", B, "r05"), U("u71", B, "r05")]
    state = world(units, owners=owners)
    orders, _ = leader_turn(state, strategy="turtle")
    directives = {i["general"]: i["directive"] for i in orders["command"]}
    assert directives == {"Voss": "Attack r07. Front: r02.",
                          "Adler": "Attack to retake. Front: r03."}


def test_a_long_directive_is_cut_to_the_limit():
    catalog = calm_catalog(directive_max_chars=12)
    state = quiet(U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"))
    orders, valid = leader_turn(state, catalog=catalog)
    assert orders["command"][0]["directive"] == "Attack r04."
    assert valid.command[0].directive == "Attack r04."


# ---------------------------------------------------------------------------
# The scripted general
# ---------------------------------------------------------------------------

def general_world(directive, *extra, strategy_units=None, enemy=None):
    """g1 Voss of Ardenia has two tanks in r03 and a worn infantry back in
    the capital r01, where the leader's fresh u9 is the garrison; r05 holds a
    broken Valmark unit, r04 a strong one."""
    units = strategy_units or [U("u1", A, "r01", "g1", strength=3.0),
                               U("u5", A, "r03", "g1", "tank"),
                               U("u6", A, "r03", "g1", "tank"), U("u9", A, "r01")]
    units = units + list(extra) + (enemy if enemy is not None else [
        U("u60", B, "r05", strength=1.0), U("u61", B, "r04"), U("u62", B, "r04"),
        U("u63", B, "r06"), U("u64", B, "r06")])
    return world(units, generals={A: {"g1": G("Voss", directive)}})


def test_a_general_told_to_attack_attacks():
    orders, valid = general_turn(general_world("Attack r05. Front: r03."), "g1")
    assert moves(orders)["u5"] == "r05"
    assert set(orders) == {"unit_orders", "report"}
    assert orders["report"].startswith("Attacking r05 with ")


def test_a_general_told_to_hold_starts_no_attack_and_goes_to_the_front():
    orders, valid = general_turn(general_world("Hold. Front: r03."), "g1")
    targets = moves(orders)
    assert "u5" not in targets and "u6" not in targets
    # u1 is in the capital, not a front region: it walks to the nearest one
    # with room (r02, then r03 by id: both one step).
    assert targets == {"u1": "r02"}
    assert "attacking" not in orders["report"].lower()


@pytest.mark.parametrize("directive", ["hold!", "  HOLD the line at r05", "...Hold"])
def test_the_first_word_is_read_ignoring_case_and_punctuation(directive):
    orders, _ = general_turn(general_world(directive), "g1")
    assert "u5" not in moves(orders)


@pytest.mark.parametrize("directive", ["Push on to Ebon!", "Advance.", ""])
def test_any_other_first_word_is_an_attack(directive):
    orders, _ = general_turn(general_world(directive), "g1")
    assert moves(orders).get("u5") == "r05"


@pytest.mark.parametrize("directive", [
    "Attack. Front: r02.", "Attack Gorse, then r04. Front: r02.", "Attack r07. Front: r02.",
])
def test_a_general_attacks_his_own_best_target_whatever_the_directive_names(directive):
    # Valmark holds r07 too: g1's one tank in r02 has two weak targets beside
    # it, r04 and r07, and is enough for either. He takes the one his leader
    # would (nearest the enemy capital), whatever region the directive names.
    owners = {rid: row[0] for rid, row in ROWS.items()} | {"r07": B}
    units = [U("u2", A, "r02", "g1", "tank"), U("u1", A, "r01"),
             U("u60", B, "r04", strength=1.0), U("u61", B, "r07", strength=1.0),
             U("u62", B, "r06")]
    state = world(units, generals={A: {"g1": G("Voss", directive)}}, owners=owners)
    orders, _ = general_turn(state, "g1")
    assert moves(orders) == {"u2": "r04"}


def test_a_target_the_odds_refuse_is_not_attacked():
    owners = {rid: row[0] for rid, row in ROWS.items()} | {"r07": B}
    units = [U("u2", A, "r02", "g1", "tank"), U("u1", A, "r01"),
             U("u60", B, "r04", strength=1.0)] + [U(f"u{70 + i}", B, "r07") for i in range(4)] \
        + [U("u62", B, "r06")]
    state = world(units, generals={A: {"g1": G("Voss", "Attack r07.")}}, owners=owners)
    orders, _ = general_turn(state, "g1")
    assert moves(orders) == {"u2": "r04"}


def test_a_turtle_general_attacks_only_the_region_his_directive_names():
    state = general_world("Attack r05. Front: r03.")
    orders, _ = general_turn(state, "g1", strategy="turtle")
    assert set(moves(orders).values()) <= {"r05", "r02", "r03"}
    assert moves(orders).get("u5") == "r05"
    orders, _ = general_turn(general_world("Attack. Front: r03."), "g1", strategy="turtle")
    assert "u5" not in moves(orders) and "u6" not in moves(orders)


def test_a_general_orders_only_his_own_units_and_counts_the_others_room():
    # r02 is full with the leader's units; u1 goes to r03 instead.
    extra = [U(f"u{10 + i}", A, "r02") for i in range(4)]
    state = general_world("Hold. Front: r03.", *extra)
    orders, _ = general_turn(state, "g1")
    ordered = {uid for item in orders["unit_orders"] for uid in item["unit_ids"]}
    assert ordered <= {"u1", "u5", "u6"}
    assert moves(orders) == {"u1": "r03"}


def test_a_general_plans_with_the_leaders_units_in_his_area_but_orders_only_his():
    # The leader's u10 and u11 stand in r03 with g1's tanks: his plan counts
    # them (as his leader plans with every unit) and never orders them.
    extra = [U("u10", A, "r03"), U("u11", A, "r03")]
    state = general_world("Attack r05. Front: r03.", *extra)
    briefing = build_general_briefing(state, MAP, CATALOG, FREE, A, "g1", None)
    planner = scripted._Planner(briefing, scripted.STYLES["aggressor"], "aggressor",
                                scripted.rng_for(42, state.turn + 1, "leader:ardenia"),
                                role="general")
    orders = planner.plan_general()
    assert planner.commanded == {"u9", "u10", "u11"}
    assert {"u10", "u11"} <= set(planner.units)
    ordered = {uid for item in orders["unit_orders"] for uid in item["unit_ids"]}
    assert ordered <= {"u1", "u5", "u6"}
    _, rejections = validate_general_orders(state, MAP, CATALOG, FREE, A, "g1", orders)
    assert rejections == []


def test_a_general_draws_on_his_leaders_stream(monkeypatch):
    streams = []
    real = scripted.rng_for

    def spy(seed, turn, stream):
        streams.append((seed, turn, stream))
        return real(seed, turn, stream)

    monkeypatch.setattr(scripted, "rng_for", spy)
    general_turn(general_world("Attack r05."), "g1", seed=11)
    # The turn being played, on the leader's stream: his probes are its own.
    assert streams == [(11, 4, "leader:ardenia")]


def test_a_general_reads_only_his_briefing_and_gives_the_same_orders():
    state = general_world("Attack r05. Front: r03.")
    briefing = build_general_briefing(state, MAP, CATALOG, FREE, A, "g1", None)
    first = ScriptedLeader("balanced", A, 5).take_turn(briefing, 1.0)
    again = ScriptedLeader("balanced", A, 5).take_turn(briefing, 1.0)
    assert first.orders == again.orders
    assert first.documents is None


def test_the_report_fits_the_limit():
    catalog = calm_catalog(report_max_chars=10)
    state = general_world("Attack r05.")
    briefing = build_general_briefing(state, MAP, catalog, FREE, A, "g1", None)
    orders = ScriptedLeader("aggressor", A, 42).take_turn(briefing, 1.0).orders
    assert len(orders["report"]) <= 10 and orders["report"]


def test_a_general_with_fog_and_the_economy_on():
    settings = replace(FREE, fog=True, economy=True)
    state = general_world("Attack r05. Front: r03.")
    briefing = build_general_briefing(state, MAP, CATALOG, settings, A, "g1", None)
    orders = ScriptedLeader("balanced", A, 42).take_turn(briefing, 1.0).orders
    _, rejections = validate_general_orders(state, MAP, CATALOG, settings, A, "g1", orders)
    assert rejections == []


# ---------------------------------------------------------------------------
# Unchanged without a staff
# ---------------------------------------------------------------------------

def test_a_leader_without_a_staff_sends_no_command_section():
    only_b = Settings(seed=7, command=True, command_nations=(B,))
    state = world([U("u1", A, "r01"), U("u2", A, "r02"), U("u3", A, "r07"),
                   U("u60", B, "r04"), U("u61", B, "r06")], generals={B: {}})
    state.nations[A].generals = None
    briefing = build_briefing(state, MAP, CATALOG, only_b, A, None)
    orders = ScriptedLeader("aggressor", A, 42).take_turn(briefing, 1.0).orders
    assert "command" not in orders
    off = build_briefing(state, MAP, CATALOG, Settings(seed=7), A, None)
    assert ScriptedLeader("aggressor", A, 42).take_turn(off, 1.0).orders == orders


# ---------------------------------------------------------------------------
# A whole scripted game with command on
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cost", ["claude", "all"])
def test_a_whole_scripted_game_with_generals_has_no_rejection(tmp_path, cost):
    from frontlines.cli import main
    from frontlines.storage import RunDir

    assert main(["run", "--seed", "42", "--a", "scripted:aggressor", "--b",
                 "scripted:turtle", "--turns", "20", "--command-cost", cost,
                 "--runs-dir", str(tmp_path), "--run-id", "game", "--quiet"]) == 0
    run_dir = RunDir(tmp_path / "game")
    manifest = run_dir.read_manifest()
    appointed, general_orders, reports = 0, 0, 0
    for turn in range(1, manifest["latest_turn"] + 1):
        record = run_dir.read_turn(turn)["record"]
        assert record["rejections"] == {A: [], B: []}
        for entries in record["generals"].values():
            for entry in entries.values():
                assert entry["rejections"] == []
                reports += bool(entry["report"])
        events = record["events"]
        appointed += sum(e["type"] == "general_appointed" for e in events)
        general_orders += sum(e["type"] == "order_set" and "general" in e for e in events)
        assert not any(e["type"] == "overruled" for e in events)
    assert appointed >= 2 and general_orders > 0 and reports > 0
