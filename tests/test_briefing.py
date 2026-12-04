import json
import re
from pathlib import Path

import pytest

from frontlines import briefing as briefing_module
from frontlines.briefing import Briefing, build_briefing
from frontlines.model import (
    GameMap,
    GameState,
    NationDef,
    Region,
    Settings,
    UnitOrder,
    load_default_catalog,
)
from frontlines.setup import initial_state
from frontlines.storage import RunDir

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"
NATIONS = ("ardenia", "valmark")


@pytest.fixture(scope="module")
def run():
    run_dir = RunDir(FIXTURE)
    game_map = run_dir.load_map()
    catalog = run_dir.load_catalog()
    settings = Settings.from_dict(run_dir.read_manifest()["settings"])
    turns = [run_dir.read_turn(n) for n in range(6)]
    states = [GameState.from_dict(t["state"]) for t in turns]
    return game_map, catalog, settings, turns, states


def brief(run, n, nation) -> Briefing:
    game_map, catalog, settings, turns, states = run
    return build_briefing(states[n], game_map, catalog, settings, nation, turns[n]["record"])


def grid_map(columns=6, rows=5) -> GameMap:
    """A columns x rows grid split down the middle, for size checks."""
    terrains = ["plains", "forest", "plains", "hills", "urban", "plains", "mountains"]
    regions = {}
    for row in range(rows):
        for column in range(columns):
            index = row * columns + column
            rid = f"r{index + 1:02d}"
            neighbors = sorted(
                f"r{r * columns + c + 1:02d}"
                for r, c in ((row - 1, column), (row + 1, column),
                             (row, column - 1), (row, column + 1))
                if 0 <= r < rows and 0 <= c < columns)
            regions[rid] = Region(
                id=rid, name=f"Place{index + 1}", terrain=terrains[index % len(terrains)],
                neighbors=neighbors, resources={"production": 1 + index % 4},
                capacity=3 + index % 3,
                owner="ardenia" if column < columns // 2 else "valmark",
                city=index % 5 == 0 or column in (0, columns - 1) and row == rows // 2)
    west = f"r{(rows // 2) * columns + 1:02d}"
    east = f"r{(rows // 2) * columns + columns:02d}"
    regions[west].city = regions[east].city = True
    game_map = GameMap(
        name="Grid", seed=None, width=1000, height=700,
        nations=[NationDef("ardenia", "Ardenia", "#b5483a", west),
                 NationDef("valmark", "Valmark", "#3a6ea5", east)],
        regions=regions, starting_units=None)
    game_map.validate()
    return game_map


def crowded_state(game_map, catalog, settings, per_side=30):
    state = initial_state(game_map, catalog, settings)
    types = ["infantry", "infantry", "artillery", "cavalry", "tank"]
    for nation in NATIONS:
        owned = sorted(rid for rid, owner in state.owners.items() if owner == nation)
        i = 0
        while len(state.units_of(nation)) < per_side:
            rid = owned[i % len(owned)]
            if len(state.units_in(rid, nation)) < game_map.regions[rid].capacity:
                unit = state.new_unit(nation, types[i % len(types)], rid, catalog)
                unit.strength = round(unit.strength * 0.75, 1)
                if i % 3 == 0:
                    unit.order = UnitOrder("move", game_map.nation(game_map.enemy_of(nation)).capital)
            i += 1
    return state


# ---------------------------------------------------------------------------
# Static part
# ---------------------------------------------------------------------------

def test_static_identical_every_turn(run):
    for nation in NATIONS:
        texts = {brief(run, n, nation).static_text() for n in range(6)}
        dicts = [json.dumps(brief(run, n, nation).static, sort_keys=False) for n in range(6)]
        assert len(texts) == 1
        assert len(set(dicts)) == 1


def test_static_does_not_depend_on_state(run):
    game_map, catalog, settings, turns, states = run
    a = build_briefing(states[0], game_map, catalog, settings, "ardenia", None)
    other = states[4].copy()
    other.owners = {rid: "valmark" for rid in other.owners}
    other.units = {}
    other.nations["ardenia"].production_points = 999
    b = build_briefing(other, game_map, catalog, settings, "ardenia", turns[4]["record"])
    assert a.static_text() == b.static_text()
    assert a.static == b.static


def test_static_differs_by_nation(run):
    a = brief(run, 0, "ardenia")
    b = brief(run, 0, "valmark")
    assert a.static["nation"]["id"] == "ardenia" and b.static["nation"]["id"] == "valmark"
    assert a.static_text() != b.static_text()
    assert "r05 Halden: urban, prod 6, cap 6, city, YOUR CAPITAL" in a.static_text()
    assert "r05 Halden: urban, prod 6, cap 6, city, ENEMY CAPITAL" in b.static_text()


def test_static_contents(run):
    b = brief(run, 0, "ardenia")
    static = b.static
    assert list(static) == ["nation", "enemy", "settings", "rules", "unit_types",
                            "terrain", "regions"]
    assert list(static["unit_types"]) == ["infantry", "cavalry", "artillery", "tank"]
    assert list(static["regions"]) == [f"r{i:02d}" for i in range(1, 13)]
    assert static["regions"]["r08"]["capital_of"] == "valmark"
    assert static["regions"]["r06"]["neighbors"] == ["r02", "r05", "r07", "r10"]
    text = b.static_text()
    for rid, info in static["regions"].items():
        assert re.search(rf"^{rid} {info['name']}: .*borders {' '.join(info['neighbors'])}$",
                         text, re.M)
    for type_id in static["unit_types"]:
        assert re.search(rf"^{type_id}\s+\d", text, re.M)
    for word in ("flanking", "ORDERS ARE STANDING", "retreat", "Recovery".upper(), "unit cap of 40",
                 "turn 60", '"unit_orders"', '"builds"', '"commentary"', "0.15", "0.35"):
        assert word in text
    json.dumps(static, allow_nan=False)


# ---------------------------------------------------------------------------
# Situation part
# ---------------------------------------------------------------------------

def test_every_id_appears_in_situation(run):
    game_map, catalog, settings, turns, states = run
    for n in range(6):
        for nation in NATIONS:
            text = brief(run, n, nation).situation_text()
            for unit_id in states[n].units:
                assert re.search(rf"\b{unit_id}\b", text), (n, nation, unit_id)
            for region_id in game_map.regions:
                assert re.search(rf"\b{region_id}\b", text), (n, nation, region_id)


def test_situation_is_json_and_deterministic(run):
    for n in range(6):
        for nation in NATIONS:
            a = brief(run, n, nation)
            b = brief(run, n, nation)
            assert json.dumps(a.situation, allow_nan=False) == json.dumps(b.situation)
            assert a.situation_text() == b.situation_text()


def test_turn_numbers(run):
    b = brief(run, 3, "ardenia")
    assert b.turn == 4
    assert b.situation["turn"] == 4
    assert b.situation["turns_left"] == 57
    assert b.situation["date"] == "1918-04"
    assert b.situation_text().startswith("TURN 4 OF 60 (1918-04). 57 turns left")


def test_nations_and_income(run):
    b = brief(run, 0, "ardenia")
    nations = b.situation["nations"]
    # State 0 has income 0 recorded; the briefing shows what the regions yield.
    assert nations["ardenia"]["income"] == 2 + 2 + 6 + 3 + 2 + 4
    assert nations["valmark"]["income"] == 1 + 2 + 3 + 6 + 2 + 4
    assert nations["ardenia"]["production_points"] == 20
    assert nations["ardenia"]["units"] == 8
    assert b.situation["unit_cap"] == {"cap": 40, "units": 8, "queued": 0, "room": 32}


def test_build_queue_ready_turn_matches_fixture(run):
    _, _, _, turns, _ = run
    a = brief(run, 3, "ardenia")
    assert a.situation["build_queue"] == [
        {"unit_type": "tank", "region": "r05", "turns_left": 2, "ready_turn": 5}]
    v = brief(run, 3, "valmark")
    assert v.situation["build_queue"] == [
        {"unit_type": "artillery", "region": "r08", "turns_left": 1, "ready_turn": 4}]
    assert any(e["type"] == "unit_built" and e["unit_type"] == "artillery"
               and e["nation"] == "valmark" for e in turns[4]["record"]["events"])
    assert "tank in r05 Halden: appears at the end of turn 5" in a.situation_text()


def test_front(run):
    b = brief(run, 3, "ardenia")
    front = b.situation["front"]
    assert [entry["region"] for entry in front] == ["r02", "r06", "r09"]
    midvale = front[1]
    assert midvale["units"] == ["u3", "u4", "u8", "u17"]
    assert [f["region"] for f in midvale["faces"]] == ["r07", "r10"]
    assert midvale["faces"][1]["units"] == ["u14", "u16", "u18"]
    assert b.situation["lost"] == ["r10"]
    assert b.situation["gained"] == []


def test_units(run):
    b = brief(run, 3, "ardenia")
    mine = {u["id"]: u for u in b.situation["my_units"]}
    assert mine["u3"] == {"id": "u3", "type": "infantry", "region": "r06", "strength": 0.9,
                          "max_strength": 10, "order": {"type": "move", "target": "r07"}}
    text = b.situation_text()
    assert "\nu3 infantry r06 0.9/10 move r07\n" in text


def test_enemy_orders_can_be_shown(run, monkeypatch):
    monkeypatch.setattr(briefing_module, "SHOW_ENEMY_ORDERS", True)
    b = brief(run, 3, "ardenia")
    assert all(u["order"] is not None for u in b.situation["enemy_units"])
    assert "\nu16 tank r10 11.7/12 hold\n" in b.situation_text()


def test_enemy_orders_are_hidden_by_default(run):
    b = brief(run, 3, "ardenia")
    assert all(u["order"] is None for u in b.situation["enemy_units"])
    assert all(u["order"] is not None for u in b.situation["my_units"])
    assert "\nu16 tank r10 11.7/12\n" in b.situation_text()


def test_first_turn_has_no_last_turn(run):
    game_map, catalog, settings, turns, states = run
    for record in (None, turns[0]["record"]):
        b = build_briefing(states[0], game_map, catalog, settings, "ardenia", record)
        assert b.situation["last_turn"] is None
        assert "LAST TURN: none, this is the first turn." in b.situation_text()


def test_rejections_and_digest(run):
    b = brief(run, 1, "valmark")
    last = b.situation["last_turn"]
    assert last["turn"] == 1
    assert [r["order"] for r in last["rejections"]] == [
        {"unit_ids": ["u31"], "action": "move", "target": "r10"},
        {"unit_type": "tank", "region": "r08", "count": 1}]
    kinds = [e["type"] for e in last["events"]]
    assert "order_set" not in kinds and "income" not in kinds and "move" not in kinds
    assert kinds.count("battle") == 3
    text = b.situation_text()
    assert "unknown unit u31" in text
    assert "Clash on the border between r10 and r11" in text
    assert "Destroyed: u13." in text
    assert last["commentary"].startswith("Holding the Kessel hills")
    # Ardenia's view of the same turn has no Valmark rejections.
    assert brief(run, 1, "ardenia").situation["last_turn"]["rejections"] == []


def test_own_events_only(run):
    a = brief(run, 2, "ardenia")
    v = brief(run, 2, "valmark")
    a_kinds = [e["type"] for e in a.situation["last_turn"]["events"]]
    v_kinds = [e["type"] for e in v.situation["last_turn"]["events"]]
    assert a_kinds.count("move_blocked") == 1 and "move_blocked" not in v_kinds
    assert a_kinds.count("unit_built") == v_kinds.count("unit_built") == 2
    assert "Your u17 could not enter r06 (full)" in a.situation_text()


def test_missed_deadline_is_reported(run):
    game_map, catalog, settings, turns, states = run
    record = json.loads(json.dumps(turns[2]["record"]))
    record["leaders"]["valmark"].update(missed_deadline=True, miss_reason="timeout",
                                        commentary="")
    record["orders"]["valmark"] = None
    b = build_briefing(states[2], game_map, catalog, settings, "valmark", record)
    assert b.situation["last_turn"]["missed_deadline"] is True
    assert "You sent no usable orders (timeout)" in b.situation_text()


def test_junk_record_does_not_break(run):
    game_map, catalog, settings, turns, states = run
    for record in ({}, {"events": "x", "rejections": [], "leaders": 3},
                   {"events": [1, None, {"type": "battle"}, {"type": "capture"}],
                    "rejections": {"ardenia": [None, {"order": None}]}}):
        b = build_briefing(states[2], game_map, catalog, settings, "ardenia", record)
        b.situation_text()
        json.dumps(b.situation)


# ---------------------------------------------------------------------------
# Size
# ---------------------------------------------------------------------------

def test_fixture_size(run):
    for n in range(6):
        for nation in NATIONS:
            b = brief(run, n, nation)
            assert len(b.static_text()) < 10_000
            assert len(b.situation_text()) < 4_000


def test_thirty_region_size():
    catalog = load_default_catalog()
    settings = Settings(seed=1)
    game_map = grid_map()
    state = crowded_state(game_map, catalog, settings)
    assert len(state.units_of("ardenia")) == 30 and len(state.units_of("valmark")) == 30
    b = build_briefing(state, game_map, catalog, settings, "ardenia", None)
    static, situation = b.static_text(), b.situation_text()
    for unit_id in state.units:
        assert re.search(rf"\b{unit_id}\b", situation)
    # About four characters per token: a few thousand tokens in all.
    assert len(static) < 12_000
    assert len(situation) < 8_000
    assert len(static) + len(situation) < 18_000


# ---------------------------------------------------------------------------
# Blocked moves: a full region of your own, or an attack already at capacity
# ---------------------------------------------------------------------------

def _blocked_scene():
    """r02 (Ardenia) borders r03 (Valmark, capacity 1). r05 is a one-unit
    Ardenian region next to r01, r02 and Valmark's r06."""
    from frontlines.model import NationState, Unit

    def region(rid, owner, terrain, capacity, neighbors, city=False):
        return Region(id=rid, name=rid.upper(), terrain=terrain, neighbors=neighbors,
                      resources={"production": 1}, capacity=capacity, owner=owner, city=city)

    regions = {
        "r01": region("r01", "ardenia", "urban", 4, ["r02", "r05"], city=True),
        "r02": region("r02", "ardenia", "plains", 4, ["r01", "r03", "r05"]),
        "r03": region("r03", "valmark", "plains", 1, ["r02", "r04"]),
        "r04": region("r04", "valmark", "urban", 4, ["r03", "r06"], city=True),
        "r05": region("r05", "ardenia", "plains", 1, ["r01", "r02", "r06"]),
        "r06": region("r06", "valmark", "plains", 4, ["r04", "r05"]),
    }
    game_map = GameMap(name="Blocked", seed=None, width=100, height=100,
                       nations=[NationDef("ardenia", "Ardenia", "#b5483a", "r01"),
                                NationDef("valmark", "Valmark", "#3a6ea5", "r04")],
                       regions=regions, starting_units=None)
    game_map.validate()
    catalog = load_default_catalog()
    catalog.rules["random_spread"] = 0.0

    def state_with(units):
        made = {}
        for uid, nation, unit_type, where, target, strength in units:
            order = UnitOrder("move", target) if target else UnitOrder("hold")
            made[uid] = Unit(uid, nation, unit_type, where,
                             float(strength or catalog.units[unit_type].max_strength), order)
        return GameState(turn=0, date="1918-01", status="running", outcome=None,
                         nations={n: NationState(0) for n in NATIONS},
                         owners={rid: r.owner for rid, r in regions.items()},
                         units=made, build_queue=[], next_unit_seq=len(made) + 1)

    return game_map, catalog, state_with


def _digest(game_map, catalog, state, nation):
    from frontlines.engine.resolve import resolve_turn
    settings = Settings(seed=1)
    result = resolve_turn(state, game_map, catalog, settings, {})
    record = {"events": result.events, "orders": {}, "rejections": {}, "leaders": {}}
    before = build_briefing(state, game_map, catalog, settings, nation, None)
    after = build_briefing(result.state, game_map, catalog, settings, nation, record)
    assert after.static_text() == before.static_text()      # the cached part never moves
    return result.events, after.situation_text()


JOIN = ("could not join the attack on r03: the attacking force was already at the "
        "region's capacity. It stayed in r02.")


@pytest.mark.parametrize("defender, outcome", [
    (("u9", "valmark", "infantry", "r03", None, 1.0), "attacker_won"),     # defended and taken
    (None, None),                                                            # walked in
    (("u9", "valmark", "infantry", "r03", None, None), "defender_held"),   # attack failed
])
def test_a_unit_cut_from_a_full_attack_is_told_so(defender, outcome):
    game_map, catalog, state_with = _blocked_scene()
    units = [("u1", "ardenia", "infantry", "r02", "r03", None),
             ("u2", "ardenia", "tank", "r02", "r03", None),
             ("u3", "ardenia", "cavalry", "r02", "r03", None),
             ("u8", "valmark", "infantry", "r04", None, None)]
    if defender:
        units.append(defender)
    events, text = _digest(game_map, catalog, state_with(units), "ardenia")

    blocked = [e for e in events if e["type"] == "move_blocked"]
    assert [(e["unit"], e["to"], e["reason"]) for e in blocked] == [
        ("u2", "r03", "capacity"), ("u3", "r03", "capacity")]
    battles = [e for e in events if e["type"] == "battle"]
    assert [b["result"] for b in battles] == ([outcome] if outcome else [])
    assert f"Your u2 {JOIN}" in text and f"Your u3 {JOIN}" in text
    assert "could not enter" not in text and "(full)" not in text


def test_a_move_into_a_full_region_of_your_own_keeps_its_wording():
    game_map, catalog, state_with = _blocked_scene()
    state = state_with([
        ("u1", "ardenia", "infantry", "r05", None, None),          # fills r05
        ("u2", "ardenia", "infantry", "r01", "r05", None),         # cannot enter it
        ("u3", "ardenia", "infantry", "r02", "r03", None),         # attacks r03 ...
        ("u4", "ardenia", "infantry", "r02", "r03", None),         # ... and is cut from it
        ("u8", "valmark", "infantry", "r04", None, None),
    ])
    events, text = _digest(game_map, catalog, state, "ardenia")
    assert len([e for e in events if e["type"] == "move_blocked"]) == 2
    assert "Your u2 could not enter r05 (full) and stayed in r01." in text
    assert f"Your u4 {JOIN}" in text
    assert "u2 could not join" not in text and "u4 could not enter" not in text


def test_a_region_the_enemy_takes_in_the_same_step_was_still_full_not_attacked():
    """Ardenia's u2 is kept out of its own full r05 in the step Valmark takes
    r05: for Ardenia that was a full region; for Valmark's extra tanks it was
    an attack at capacity."""
    game_map, catalog, state_with = _blocked_scene()
    state = state_with([
        ("u1", "ardenia", "infantry", "r05", None, 0.5),
        ("u2", "ardenia", "infantry", "r02", "r05", None),
        ("u3", "ardenia", "infantry", "r01", None, None),
        ("u5", "valmark", "tank", "r06", "r05", None),
        ("u6", "valmark", "tank", "r06", "r05", None),
        ("u7", "valmark", "infantry", "r04", None, None),
    ])
    events, ours = _digest(game_map, catalog, state, "ardenia")
    assert [(e["region"], e["to_owner"]) for e in events if e["type"] == "capture"] == [
        ("r05", "valmark")]
    assert "Your u2 could not enter r05 (full) and stayed in r02." in ours
    assert "could not join" not in ours

    _, theirs = _digest(game_map, catalog, state, "valmark")
    assert ("Your u6 could not join the attack on r05: the attacking force was already at "
            "the region's capacity. It stayed in r06.") in theirs
    assert "could not enter" not in theirs
