"""Part B3 of the naval step: islands, port income, blockade, bombardment and
naval technology in the briefing and the fog (docs/contracts.md 16.8), and a
stage A run briefed exactly as before.

The coast is ``naval_world.py``'s; ``ISLE_MAP`` adds the islands r10
(Ardenia's, on s03) and r11 (Valmark's, on s02), each with a deposit.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace

import pytest

from frontlines import mapgen
from frontlines.briefing import build_briefing, past_turn_text
from frontlines.fog import recon_coverage, update_beliefs, visible_regions
from frontlines.leaders.base import make_leader
from frontlines.leaders.local import estimate_prompt_tokens
from frontlines.model import BuildItem, Catalog, GameState, Settings, load_default_catalog
from frontlines.orders import validate_orders
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from naval_world import A, B, COASTS, FOGNAVY, FULL, MAP, NAVY, ROWS, S, U, coast_map, world

FOGTECH = replace(FOGNAVY, tech=True)
NAVYTECH = replace(NAVY, tech=True)
# Ardenia's island r10 on s03, Valmark's r11 on s02 (beside Ardenia's port r02).
ISLES = coast_map(rows={**ROWS, "r10": (A, "plains", 3, 1, False),
                        "r11": (B, "plains", 3, 1, False)},
                  coasts={**COASTS, "s02": ["r02", "r03", "r11"], "s03": ["r04", "r10"]})


def brief(state, settings=FOGNAVY, nation=A, events=None, game_map=MAP, catalog=FULL,
          beliefs=None):
    last = None if events is None else {"events": list(events)}
    if beliefs is None:
        beliefs = update_beliefs(None, state, game_map, catalog, settings, list(events or []))
    return build_briefing(state, game_map, catalog, settings, nation, last, beliefs=beliefs)


def sea(briefing) -> list[str]:
    """The lines of the situation's SEA part."""
    return briefing.situation_text().split("\nSEA\n")[1].split("\n\n")[0].split("\n")


def event_lines(state, *events, settings=FOGNAVY, nation=A):
    """(the events a nation is shown, their lines) for a state after turn 1."""
    state.turn = 1
    b = brief(state, settings, nation, events)
    text = b.situation_text().split("LAST TURN")[1]
    return b.situation["last_turn"]["events"], [
        line[2:] for line in text.split("\n") if line.startswith("- ")]


def stage_a_catalog() -> Catalog:
    """The shipped catalog with everything stage B added taken out (as in
    ``test_naval_stage_b.stage_a_dict``): what a run begun in stage A has."""
    data = load_default_catalog().to_dict()
    for building in data.get("buildings", {}).values():
        building.pop("income", None)
    data["ships"] = {sid: ship for sid, ship in data.get("ships", {}).items()
                     if "requires" not in ship}
    for ship in data["ships"].values():
        ship.pop("bombard", None)
    fields = data.get("tech", {}).get("fields", {})
    fields.pop("naval", None)
    for record in fields.values():
        for level in record["levels"]:
            level.pop("ship_speed_bonus", None)
            level.pop("landing_attack_bonus", None)
    data["rules"].pop("bombard_max_ships", None)
    return Catalog.from_dict(data)


STAGE_A = stage_a_catalog()
STAGE_A_TURNS = 25


def stage_a_briefing_hashes(root, seed: int, a: str, b: str, adjust=None) -> list[str]:
    """Plays a scripted navy game on a stage A catalog (the caller makes the map
    island-free) and hashes, for every turn file and both nations, the
    briefing's two dicts (in their key order), its two texts and
    ``past_turn_text``: sha256, first 16 hex digits, one per turn. ``adjust``
    may change a copy of ``static`` before it is hashed."""
    game_map = mapgen.generate_map(seed, 30, geography=True, economy=True, navy=True)
    assert game_map.islands() == []
    settings = Settings(seed=seed, max_turns=STAGE_A_TURNS, fog=True, memory=True,
                        economy=True, supply=True, tech=True, navy=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": a},
             second: {"kind": "scripted", "strategy": b}}
    run_dir = create_run(root, "g", game_map, STAGE_A, settings, specs)
    run_game(run_dir, {nation_id: make_leader(spec, nation_id, seed)
                       for nation_id, spec in specs.items()})
    hashes = []
    for turn in range(STAGE_A_TURNS + 1):
        data = json.loads(run_dir.turn_path(turn).read_text(encoding="utf-8"))
        state = GameState.from_dict(data["state"])
        digest = hashlib.sha256()
        for nation_id in (first, second):
            briefing = build_briefing(state, game_map, STAGE_A, settings, nation_id,
                                      data["record"], beliefs=data["beliefs"],
                                      workspaces=data.get("workspaces"))
            static = copy.deepcopy(briefing.static)
            if adjust is not None:
                adjust(static)
            past = past_turn_text(state, game_map, STAGE_A, settings, nation_id,
                                  data["record"], data["beliefs"])
            for part in (json.dumps(static), json.dumps(briefing.situation),
                         briefing.static_text(), briefing.situation_text(), past):
                digest.update(part.encode("utf-8"))
                digest.update(b"\0")
        hashes.append(digest.hexdigest()[:16])
    return hashes


# Recorded with the committed code at f3820a5 (and the same at f34539b, the
# stage A code), less ``bombard_max_ships`` in ``static["rules"]``, which
# f3820a5 wrongly gave a run without bombardment: 16.8. The turns where several
# builds wait or are queued together were recorded again for contracts 20.1.
# Four turns (3 and 6; 4 and 8) were recorded again on 2026-12-26: two transports
# lay beside a port, one of them out of reach of some coasts, and the port's line
# now says how many units those take (15.10, ``room``).
STAGE_A_BRIEFINGS = {
    (42, "aggressor", "balanced"): [
        "3e33ac2555584bb8", "a2db1b36023de241", "5c3656928d700552", "657acf775fe25ea2",
        "49501eb99aa4c680", "2111a4894c6bd987", "d0d6d239ea255bd3", "21a36d8ed13f398a",
        "575c7de43a9ff770", "5becf0fe8029a142", "c0b6c896eba55121", "68224bed9b9508c4",
        "4f85335c19bffe49", "769d836cdcd8ca61", "8a06958f0a2cd61e", "95c0f3d57203ccd1",
        "1e36036864b5bcd3", "36ad3df869de9c65", "9a61e7de0a83b9c3", "61c1d15ba224443c",
        "74ea59a8c74d58e6", "e46eb9e9ab409718", "0a4d1c82d7a1ec4c", "b4ccfbf13c77820a",
        "3782facae14d8020", "9d3f5d4883bbda47"],
    (7, "balanced", "aggressor"): [
        "50d01eca96c14901", "5bcd2596c2e86b5f", "927647543b7db607", "376028bf9a4cbac6",
        "f2a70a5b6995be26", "c95bc4a35a87bd9e", "034ca213e88d1b05", "fd2d7692de58a1be",
        "8221d917ad071478", "4ab0ca4439825758", "cfa6b8fceeed7ed2", "2404115b7844edac",
        "68a250ec5c962aa1", "5f47831860a75f88", "223631c9ad450456", "a99cafd4c9de3d7e",
        "f97681cb0e020a29", "561f9a519b8ab953", "0278165e44ca6b5f", "53ddc9fe8da7200e",
        "d129122f82151be4", "61e4a51d09c0b79d", "0a89430c489df2c4", "ca938a914fc86b69",
        "88518e9dfe99df85", "a41c816d313b5e83"],
}


@pytest.mark.parametrize("game", sorted(STAGE_A_BRIEFINGS))
def test_a_stage_a_run_is_briefed_exactly_as_before(game, tmp_path, monkeypatch):
    monkeypatch.setattr(mapgen, "island_count", lambda regions: 0)
    assert stage_a_briefing_hashes(tmp_path, *game) == STAGE_A_BRIEFINGS[game]


# ---------------------------------------------------------------------------
# Fog (16.8): an island is a region like any other, by land steps
# ---------------------------------------------------------------------------

def test_an_island_sees_only_itself_and_no_neighbour_sees_it():
    state = world(game_map=ISLES, units=[U("u3", A, "infantry", "r10"),
                                         U("u4", B, "infantry", "r04")])
    mine = visible_regions(state, ISLES, FULL, A, [])
    assert "r10" in mine and "r11" not in mine
    theirs = visible_regions(state, ISLES, FULL, B, [])
    assert "r04" in theirs and "r10" not in theirs and "r03" in theirs
    # Recon of an island shows that island; recon beside it does not reach it.
    assert recon_coverage(ISLES, FULL, ["r10"]) == {"r10"}
    assert recon_coverage(ISLES, FULL, ["r04"], 3) == {"r01", "r02", "r03", "r04", "r05",
                                                       "r06", "r07", "r08", "r09"}
    event = {"type": "recon", "nation": B, "region": "r10", "cost": 8}
    seen = update_beliefs(None, state, ISLES, FULL, FOGNAVY, [event])[B]
    assert seen["recon"] == ["r10"] and [e["id"] for e in seen["enemy_units"]][-1] == "u3"
    report = brief(state, nation=B, events=[event], game_map=ISLES).situation["recon_report"]
    assert report == [{"target": "r10", "regions": ["r10"], "units": ["u3"]}]


BOMBARDED = {"type": "battle", "kind": "assault", "region": "r03", "tick": 1, "attacker": B,
             "defender": A, "attacker_units": ["u8"], "defender_units": ["u3"],
             "origins": ["r04"], "rounds": 3, "result": "defender_held", "losses": {},
             "bombard": {A: ["n1"], B: ["n7", "n9"]}}


@pytest.mark.parametrize("settings", [FOGNAVY, NAVY])
def test_a_bombardment_is_shown_with_its_battle_to_both_sides(settings):
    # Valmark's battleships n7 and n9 lie in s02, out of Ardenia's sight.
    state = world(units=[U("u3", A, "infantry", "r03"), U("u8", B, "infantry", "r04")],
                  ships=[S("n1", A, "battleship", "s01"), S("n7", B, "battleship", "s02"),
                         S("n9", B, "battleship", "s02")], ports=("r05",))
    for nation, line in ((A, "Bombarded by your battleship n1; enemy battleships n7 n9."),
                         (B, "Bombarded by your battleships n7 n9; enemy battleship n1.")):
        shown, lines = event_lines(copy.deepcopy(state), BOMBARDED, settings=settings,
                                   nation=nation)
        assert shown == [BOMBARDED]
        assert lines[0].startswith("r03 R03: ") and lines[0].endswith(" " + line)
    if settings.fog:
        # Seeing the shells reveals nothing of where the ships are.
        beliefs = update_beliefs(None, state, MAP, FULL, settings, [BOMBARDED])[A]
        assert beliefs["visible_zones"] == ["s01"] and beliefs["enemy_ships"] == []
    two_kinds = copy.deepcopy(FULL)
    two_kinds.ships["destroyer"].bombard = 2.0
    b = brief(world(turn=1), settings, events=[BOMBARDED], catalog=two_kinds)
    assert b.situation_text().count("Bombarded by your ship n1; enemy ships n7 n9.") == 1


INCOME = {"type": "income", "nation": A, "amount": 14, "manpower": 4, "ports": 3,
          "blockaded": []}


@pytest.mark.parametrize("settings", [FOGNAVY, NAVY])
def test_only_the_nation_s_own_port_income_is_told(settings):
    shut = {**INCOME, "ports": 0, "blockaded": ["r02"]}
    theirs = {**INCOME, "nation": B}
    plain = {k: v for k, v in INCOME.items() if k not in ("ports", "blockaded")}
    shown, lines = event_lines(world(), INCOME, theirs, plain, settings=settings)
    assert shown == [INCOME] and lines == ["Your ports earned 3 points."]
    shown, lines = event_lines(world(), shut, settings=settings)
    assert shown == [shut] and lines == ["Your ports earned 0 points; blockaded: r02."]
    shown, lines = event_lines(world(), {**INCOME, "ports": 0}, settings=settings)
    assert len(shown) == 1 and lines == []
    assert event_lines(world(), INCOME, settings=settings, nation=B) == ([], [])


# ---------------------------------------------------------------------------
# Static (16.8)
# ---------------------------------------------------------------------------

def test_static_dict_of_stage_b():
    static = brief(world(game_map=ISLES), FOGTECH, game_map=ISLES).static
    assert static["islands"] == ["r10", "r11"] and list(static)[-1] == "islands"
    assert static["rules"]["bombard_max_ships"] == 2
    assert static["buildings"]["port"]["income"] == 3
    assert "income" not in static["buildings"]["factory"]
    assert static["ship_types"]["battleship"]["bombard"] == 6.0
    assert static["ship_types"]["cruiser"]["requires"] == {"naval": 1}
    assert not any(key in static["ship_types"]["transport"] for key in ("bombard", "requires"))
    assert list(static["ship_types"]) == ["transport", "destroyer", "cruiser", "battleship"]
    json.dumps(static)
    # Without tech no cruiser; on a map without islands no "islands".
    plain = brief(world()).static
    assert "islands" not in plain and "cruiser" not in plain["ship_types"]
    # bombard_max_ships only where some ship can bombard (it was in every run).
    quiet = copy.deepcopy(FULL)
    quiet.ships["battleship"].bombard = 0.0
    assert "bombard_max_ships" not in brief(world(), catalog=quiet).static["rules"]
    assert "bombard_max_ships" not in brief(world(), catalog=STAGE_A).static["rules"]


def test_static_text_of_stage_b():
    game_map = generated_map(42)
    settings = Settings(seed=42, fog=True, memory=True, economy=True, supply=True, tech=True,
                        navy=True)
    state = initial_state(game_map, FULL, settings)
    text = brief(state, settings, game_map.nations[0].id, game_map=game_map).static_text()
    for line in ("r27 Selor: forest, prod 2, cap 4; island s07; oil",
                 "r30 Daremont: forest, prod 2, cap 4; island s03 s04; steel",
                 "s03: s02 s04; r18 r19 r21 r22 r24 r30",
                 "cruiser 35 6 2/4 3 9 - 2 - 16",
                 "battleship 60 8 3/6 5 14 - 2 - 25 bombard 6",
                 "port 30 0/2 3 1 +3 points a turn, ships, landings; coast only, kept",
                 "naval: cruiser | ships +1 zone | landings x0.75"):
        assert f"\n{line}\n" in text, line
    for part in ('An island has no land borders: leave it only by "land" from a port on it.',
                 "or a coast with your port or transport. Blockade: a port whose zones the enemy "
                 "all holds earns and passes nothing.",
                 "- Bombard: in an assault on a coast, up to 2 bombard ships a side in its "
                 "zones with no enemy warship add bombard x strength/max each round"):
        assert part in text, part


def test_each_stage_b_piece_needs_its_data():
    no_income = copy.deepcopy(FULL)
    no_income.buildings["port"].income = 0
    text = brief(world(), FOGTECH, catalog=no_income).static_text()
    assert "points a turn, ships" not in text and "Blockade" not in text
    assert "Bombard" in text and "island" not in text
    sit = brief(world(), FOGTECH, catalog=no_income).situation
    assert "blockading" not in sit and "blockaded" not in sit["ports"][0]


def test_static_text_is_the_same_whatever_the_levels_and_the_sea():
    calm = brief(world(game_map=ISLES, levels={}), FOGTECH, game_map=ISLES)
    later = brief(world(game_map=ISLES, turn=7, levels={A: {"naval": 3}},
                        ships=[S("n1", B, "destroyer", "s01"), S("n2", B, "destroyer", "s02")],
                        owners={"r11": A}), FOGTECH, events=[INCOME, BOMBARDED],
                  game_map=ISLES)
    assert later.static == calm.static and later.static_text() == calm.static_text()
    assert "at most 2 away" in later.static_text()       # the catalog speed


# ---------------------------------------------------------------------------
# Situation (16.8)
# ---------------------------------------------------------------------------

def test_a_blockaded_port_says_so_and_earns_nothing():
    open_sea = brief(world(), FOGTECH)
    shut = brief(world(ships=[S("n1", B, "destroyer", "s01"), S("n2", B, "destroyer", "s02")]),
                 FOGTECH)
    assert open_sea.situation["ports"][0]["blockaded"] is False
    assert shut.situation["ports"][0]["blockaded"] is True
    assert sea(shut)[0].startswith("Port r02 (beside s01 s02; BLOCKADED: no income, no supply)")
    assert (open_sea.situation["nations"][A]["income"]
            - shut.situation["nations"][A]["income"]) == 3
    # One zone of two held is no blockade.
    half = brief(world(ships=[S("n1", B, "destroyer", "s01")]), FOGTECH)
    assert half.situation["ports"][0]["blockaded"] is False


def test_income_counts_the_ports_known():
    without = brief(world(ports=()), NAVY).situation["nations"]
    ported = brief(world(), NAVY).situation["nations"]
    assert ported[A]["income"] - without[A]["income"] == 3
    assert ported[B]["income"] - without[B]["income"] == 3
    # Under fog the enemy's port counts only once it is known.
    fogged = brief(world(), FOGNAVY).situation["nations"]
    assert fogged[A]["income"] == ported[A]["income"]
    assert fogged[B]["income"] == without[B]["income"]


def test_enemy_ports_the_nation_blockades_are_named():
    state = world(ships=[S("n1", A, "destroyer", "s04")])
    b = brief(state, NAVY)
    assert b.situation["blockading"] == ["r05"]
    assert "You blockade enemy port r05: it earns and passes nothing." in sea(b)
    assert b.situation["nations"][B]["income"] == brief(
        world(ports=("r02",)), NAVY).situation["nations"][B]["income"]
    # Under fog, only once the port is known (here remembered).
    assert brief(state).situation["blockading"] == []
    seen = {A: {"buildings": [{"region": "r05", "buildings": {"port": 1}, "seen_turn": 0}]}}
    remembered = update_beliefs(seen, state, MAP, FULL, FOGNAVY, [])
    assert brief(state, beliefs=remembered).situation["blockading"] == ["r05"]


def test_faster_ships_reach_farther_and_say_so():
    units = [U("u3", A, "infantry", "r02")]
    ships = [S("n1", A, "transport", "s01")]
    slow = brief(world(units=units, ships=ships, levels={}), FOGTECH)
    fast = brief(world(units=units, ships=ships, levels={A: {"naval": 2}}), FOGTECH)
    assert [s["speed"] for s in slow.situation["my_ships"]] == [2]
    assert [s["speed"] for s in fast.situation["my_ships"]] == [3]
    assert slow.situation["ports"][0]["reach"] == ["s01", "s02", "s03"]
    assert fast.situation["ports"][0]["reach"] == ["s01", "s02", "s03", "s04"]
    assert "r05" not in slow.situation["ports"][0]["targets"]
    assert fast.situation["ports"][0]["targets"]["r05"] == "s04"
    assert "Your ships move 1 zone a turn more than the table says." in sea(fast)
    assert not any("more than the table" in line for line in sea(slow))


@pytest.mark.parametrize("level", [0, 2])
def test_what_the_port_offers_is_what_validation_accepts_at_any_speed(level):
    units = [U("u3", A, "infantry", "r02"), U("u4", A, "infantry", "r02"),
             U("u5", A, "tank", "r02")]
    state = world(game_map=ISLES, units=units, ships=[S("n1", A, "transport", "s01")],
                  levels={A: {"naval": level}})
    (port,) = brief(state, FOGTECH, game_map=ISLES).situation["ports"]
    for target in sorted(ISLES.regions):
        valid, _ = validate_orders(state, ISLES, FULL, FOGTECH, A, {
            "unit_orders": [{"unit_ids": port["units"], "action": "land", "target": target}]})
        offered = state.owners[target] == B and target != "r06" and target in port["targets"]
        assert bool(valid.landings) == (offered or (state.owners[target] == A
                                                    and target != "r02" and any(
            target in ISLES.sea_zones[z].coast for z in port["reach"]))), (level, target)
        for _, _, zone in valid.landings.values():
            assert port["targets"].get(target, zone) == zone


def test_an_enemy_island_in_reach_comes_with_the_order_to_take_it():
    units = [U("u3", A, "infantry", "r02"), U("u4", A, "infantry", "r02"),
             U("u5", A, "tank", "r02")]
    state = world(game_map=ISLES, units=units, ships=[S("n1", A, "transport", "s01")])
    order = {"unit_ids": ["u3", "u4"], "action": "land", "target": "r11"}
    line = f"Enemy island r11 (unseen) in reach of port r02: {json.dumps(order)}"
    b = brief(state, game_map=ISLES)
    assert line in sea(b)
    sent = json.loads(line[line.index("{"):])
    valid, rejected = validate_orders(state, ISLES, FULL, FOGNAVY, A, {"unit_orders": [sent]})
    assert rejected == [] and sorted(valid.landings) == ["u3", "u4"]
    # Without fog it is known to be empty; with an enemy seen there, no order.
    assert "Enemy island r11 (empty) in reach of port r02: " in "\n".join(
        sea(brief(state, NAVY, game_map=ISLES)))
    guarded = copy.deepcopy(state)
    guarded.units["u9"] = U("u9", B, "infantry", "r11")
    assert "Enemy island r11 (enemy u9) in reach of port r02" in sea(
        brief(guarded, NAVY, game_map=ISLES))
    # With nobody at the port, where to bring them.
    empty = world(game_map=ISLES, ships=[S("n1", A, "transport", "s01")])
    assert ("Enemy island r11 (unseen) in reach of port r02; bring units there to land"
            in sea(brief(empty, game_map=ISLES)))
    # Its own island is no target, and nothing raises for an island in the front.
    assert not any("r10" in line for line in sea(brief(state, nation=B, game_map=ISLES))
                   if line.startswith("Enemy island"))


def test_with_no_transport_at_all_the_port_line_gives_the_build_order():
    soldier = U("u3", A, "infantry", "r02")
    line = sea(brief(world(units=[soldier])))[0]
    assert line.endswith(': none can land until a transport is in s01 or s02 (build one: '
                         '{"unit_type": "transport", "region": "r02", "count": 1})')
    order = json.loads(line[line.index("{"):-1])
    valid, rejected = validate_orders(world(units=[soldier]), MAP, FULL, FOGNAVY, A,
                                      {"builds": [order]})
    assert rejected == [] and [item[0] for item in valid.builds] == ["transport"]
    # A stage A run keeps its line.
    assert sea(brief(world(units=[soldier]), catalog=STAGE_A))[0].endswith(
        ": none can land until a transport is in s01 or s02")
    # A transport being built is one already: no second build order.
    building = world(units=[soldier])
    building.build_queue.append(BuildItem(A, "transport", "r02", 2))
    assert sea(brief(building))[0].endswith(": none can land until a transport is in s01 or s02")


# ---------------------------------------------------------------------------
# Budget (16.8)
# ---------------------------------------------------------------------------

def generated_map(seed: int, islands: bool = True):
    if islands:
        return mapgen.generate_map(seed, 30, geography=True, economy=True, navy=True)
    saved = mapgen.island_count
    mapgen.island_count = lambda regions: 0
    try:
        return mapgen.generate_map(seed, 30, geography=True, economy=True, navy=True)
    finally:
        mapgen.island_count = saved


def test_stage_b_alone_adds_few_tokens_to_a_turn_one_briefing():
    """16.8: what stage B's catalog adds on the same island-free map, against a
    stage A catalog (net of the shorter wording it brings). Measured (B3) 32 to
    42 tokens over seeds 1 to 60; 38 and 38 on seed 42, 35 and 34 on seed 7."""
    for seed in (42, 7):
        game_map = generated_map(seed, islands=False)
        settings = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True,
                            tech=True, navy=True)
        for nation in game_map.nations:
            tokens = []
            for catalog in (STAGE_A, FULL):
                state = initial_state(game_map, catalog, settings)
                b = brief(state, settings, nation.id, game_map=game_map, catalog=catalog)
                tokens.append(estimate_prompt_tokens(b.static_text(), b.situation_text()))
            assert 30 <= tokens[1] - tokens[0] <= 45, (seed, nation.id)


def test_the_island_order_counts_only_the_transports_that_reach_it():
    """r11 on s04: of the transports beside r02, only the one in s02 reaches
    it (two zones), not the one in s01 (three)."""
    far = coast_map(rows={**ROWS, "r11": (B, "plains", 3, 1, False)},
                    coasts={**COASTS, "s04": ["r05", "r07", "r11"]})
    units = [U(f"u{i}", A, "infantry", "r02") for i in (3, 4, 5, 6)]
    state = world(game_map=far, units=units, ships=[S("n1", A, "transport", "s01"),
                                                    S("n2", A, "transport", "s02")])
    (port,) = brief(state, game_map=far).situation["ports"]
    assert port["places"] == 4 and port["islands"] == {"r11": 2}
    (line,) = [line for line in sea(brief(state, game_map=far))
               if line.startswith("Enemy island")]
    order = json.loads(line[line.index("{"):])
    assert order == {"unit_ids": ["u3", "u4"], "action": "land", "target": "r11"}
    valid, rejected = validate_orders(state, far, FULL, FOGNAVY, A, {"unit_orders": [order]})
    assert rejected == [] and sorted(valid.landings) == ["u3", "u4"]
    # A map without islands has no "islands" in its ports.
    assert "islands" not in brief(state).situation["ports"][0]


def test_the_port_line_says_which_coasts_take_fewer_units():
    """Two transports beside r02: the one in s01 cannot reach s04 (three
    zones), so r05 and r07 take the two units of the other one only. The line
    said that all four could land there, and validation refused two."""
    units = [U(f"u{i}", A, "infantry", "r02") for i in (3, 4, 5, 6)]
    state = world(units=units, ships=[S("n1", A, "transport", "s01"),
                                      S("n2", A, "transport", "s02")])
    b = brief(state)
    (port,) = b.situation["ports"]
    assert port["places"] == 4 and port["room"] == {"r05": 2, "r07": 2}
    assert ("Port r02 (beside s01 s02): u3 u4 u5 u6 can land now on enemy r04 (escort s03), "
            "r05 r07 (at most 2, escort s04)") in sea(b)
    for target in port["targets"]:
        valid, _ = validate_orders(state, MAP, FULL, FOGNAVY, A, {"unit_orders": [
            {"unit_ids": port["units"], "action": "land", "target": target}]})
        assert len(valid.landings) == port["room"].get(target, 4), target
    # Two units fit anywhere: the line needs no number.
    two = world(units=units[:2], ships=[S("n1", A, "transport", "s01"),
                                        S("n2", A, "transport", "s02")])
    assert ("Port r02 (beside s01 s02): u3 u4 can land now on enemy r04 (escort s03), "
            "r05 r07 (escort s04)") in sea(brief(two))
    # One transport reaches every target it names: no "room".
    alone = world(units=units, ships=[S("n2", A, "transport", "s02")])
    assert "room" not in brief(alone).situation["ports"][0]


def test_no_ready_order_is_printed_from_the_capital():
    """A port in the capital lists the island but names no units, so that
    copying the line cannot empty the capital."""
    capital_port = world(game_map=ISLES, ports=("r01", "r05"),
                         units=[U("u3", A, "infantry", "r01")],
                         ships=[S("n1", A, "transport", "s01")])
    lines = [line for line in sea(brief(capital_port, game_map=ISLES))
             if line.startswith("Enemy island")]
    assert lines == ["Enemy island r11 (unseen) in reach of port r01; units there can land "
                     "(keep your capital held)"]
    empty = copy.deepcopy(capital_port)
    for unit_id in ("u1", "u3"):
        del empty.units[unit_id]
    assert ("Enemy island r11 (unseen) in reach of port r01; bring units there to land"
            in sea(brief(empty, game_map=ISLES)))
