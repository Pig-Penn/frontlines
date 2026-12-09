"""Part A3 of the naval step: the sea in the briefing, the tool specs and the
leaders' schemas (docs/contracts.md 15.5, 15.7 and 15.8)."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import replace
from functools import lru_cache

import pytest

from frontlines import mapgen
from frontlines.briefing import NAVAL_RULES, build_briefing, past_turn_text
from frontlines.fog import update_beliefs
from frontlines.leaders.local import estimate_prompt_tokens, ollama_tools
from frontlines.leaders.tools import ToolSession, navy_of, tool_specs
from frontlines.mapgen import generate_map
from frontlines.model import BuildItem, Settings
from frontlines.naval import sea_control
from frontlines.orders import orders_schema, validate_orders
from frontlines.setup import initial_state
from naval_world import A, B, FOGNAVY, FULL, MAP, NAVY, SUPPLY, S, U, world

FIELDS = tuple(sorted(FULL.tech))
NAVAL_STATIC = ("navy", "ship_types", "sea_zones")
NAVAL_SITUATION = ("my_ships", "enemy_ships", "sea_control", "visible_zones", "ports")


def brief(state, settings=FOGNAVY, nation=A, events=None, game_map=MAP, beliefs=None):
    last = None if events is None else {"events": list(events)}
    if beliefs is None:
        beliefs = update_beliefs(None, state, game_map, FULL, settings, list(events or []))
    return build_briefing(state, game_map, FULL, settings, nation, last, beliefs=beliefs)


@lru_cache(maxsize=None)
def generated(seed: int, zones: bool, islands: bool = True):
    """The 30-region map; with ``islands`` false, a map with zones has none
    (``mapgen.island_count`` 0, so its land is the map's without zones)."""
    if islands:
        return generate_map(seed, 30, geography=True, economy=True, navy=zones)
    saved = mapgen.island_count
    mapgen.island_count = lambda regions: 0
    try:
        return generate_map(seed, 30, geography=True, economy=True, navy=zones)
    finally:
        mapgen.island_count = saved


def scene(navy=True, zones=None, seed=42, islands=True, **over):
    """The map, settings and state of the turn-1 briefing of contracts 13.8."""
    game_map = generated(seed, navy if zones is None else zones, islands)
    settings = Settings(**{**dict(seed=seed, fog=True, memory=True, economy=True, supply=True,
                                  tech=True, navy=navy), **over})
    return game_map, settings, initial_state(game_map, FULL, settings)


def first(game_map, settings, state, nation=0):
    return brief(state, settings, game_map.nations[nation].id, game_map=game_map)


def sea(briefing) -> list[str]:
    """The lines of the situation's SEA part."""
    return briefing.situation_text().split("\nSEA\n")[1].split("\n\n")[0].split("\n")


def events_of(state, *events, settings=FOGNAVY, nation=A):
    """(the events a nation is shown, their lines) for a state after turn 1."""
    state.turn = 1
    b = brief(state, settings, nation, events)
    text = b.situation_text().split("LAST TURN")[1]
    return b.situation["last_turn"]["events"], [
        line[2:] for line in text.split("\n") if line.startswith("- ")]


# ---------------------------------------------------------------------------
# Navy off
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog, tech", [(True, True), (False, True), (True, False)])
def test_without_navy_a_map_with_zones_gives_the_briefing_of_one_without(fog, tech):
    plain = first(*scene(navy=False, fog=fog, tech=tech))
    # An island map refuses a game without navy (16.1), so the zones come
    # without islands, on the same land.
    zoned = first(*scene(navy=False, zones=True, islands=False, fog=fog, tech=tech))
    assert generated(42, True, False).sea_zones
    assert zoned.static == plain.static and zoned.situation == plain.situation
    assert zoned.static_text() == plain.static_text()
    assert zoned.situation_text() == plain.situation_text()
    assert not any(key in plain.static for key in NAVAL_STATIC)
    assert not any(key in plain.situation for key in NAVAL_SITUATION)
    assert not any(rule in plain.static["rules"] for rule in NAVAL_RULES)
    assert "port" not in plain.static["buildings"]
    text = plain.static_text() + plain.situation_text()
    assert not re.search(r"\b(fleet|SEA|ships?|transport|sea zone)\b", text)


# ---------------------------------------------------------------------------
# Static
# ---------------------------------------------------------------------------

def test_static_dict():
    static = brief(world()).static
    assert list(static)[-3:] == list(NAVAL_STATIC) and static["navy"] is True
    assert static["sea_zones"]["s02"] == {"name": "S02", "neighbors": ["s01", "s03"],
                                          "coast": ["r02", "r03"]}
    assert list(static["ship_types"]) == ["transport", "destroyer", "battleship"]
    assert static["ship_types"]["transport"] == {
        "name": "Transport", "cost": 15, "manpower": 2, "build_turns": 2, "attack": 0,
        "speed": 2, "max_strength": 6, "carries": 2}        # this map has no oil or steel
    assert static["buildings"]["port"]["coastal"] is True
    assert "coastal" not in static["buildings"]["fort"]
    assert static["rules"]["landing_attack_mult"] == 0.5
    assert static["rules"]["ship_recovery"] == 2
    json.dumps(static)
    with_deposits = first(*scene()).static["ship_types"]["battleship"]
    assert (with_deposits["oil"], with_deposits["steel"]) == (3, 6)


def test_static_text_is_the_same_whatever_the_state():
    calm = brief(world())
    later = brief(world(turn=9, ships=[S("n1", A, "destroyer", "s01"),
                                       S("n2", B, "transport", "s02")],
                        ports=["r07"], owners={"r05": A}), events=[])
    assert later.static == calm.static and later.static_text() == calm.static_text()


def test_static_text_tells_the_zones_the_ships_and_the_rules():
    game_map, settings, state = scene()
    text = first(game_map, settings, state).static_text()
    # The shipped catalog has stage B, so the zones are written without their
    # names (16.8; a stage A run keeps them: test_naval_briefing_stage_b).
    for zone in game_map.sea_zones.values():
        assert (f"\n{zone.id}: {' '.join(zone.neighbors)}; "
                f"{' '.join(zone.coast)}\n") in text
    assert "\ntransport 15 2 1/1 2 0 - 2 - 6 carries 2 units\n" in text
    assert "\nbattleship 60 8 3/6 5 14 - 2 - 25 bombard 6\n" in text
    assert "\nport 30 0/2 3 1 +3 points a turn, ships, landings; coast only, kept\n" in text
    for part in ("factory, rail, port, fort", "ships, then land movement", "at x0.5",
                 "crosses to any coast (islands too) but the enemy capital", "at most 2 away",
                 "regain 2 a turn", "or under recon", "(ships: your ports)", "(ships: a port)"):
        assert part in text, part
    # Without fog, nothing about sight or recon at sea.
    clear = first(*scene(fog=False)).static_text()
    assert "At sea you see" not in clear
    assert "\nbattleship 60 8 3/6 5 14 - 2 25 bombard 6\n" in clear


def test_static_text_takes_its_numbers_from_the_catalog():
    catalog = copy.deepcopy(FULL)
    catalog.rules.update(landing_attack_mult=0.75, ship_recovery=1.5)
    catalog.ships["transport"].speed = 3
    text = build_briefing(world(), MAP, catalog, FOGNAVY, A, None).static_text()
    assert "at x0.75" in text and "regain 1.5 a turn" in text and "at most 3 away" in text


def test_the_shorter_tables_and_map_keep_their_contents():
    # Without islands, so that both maps have the same land (16.1).
    navy = first(*scene(islands=False)).static_text()
    plain = first(*scene(navy=False)).static_text()

    def table(text, heading):
        return [re.sub(r"[ ,]+", " ", line) for line in
                text.split(f"\n{heading}\n")[1].split("\n\n")[0].split("\n")]

    assert table(navy, "TERRAIN") == table(plain, "TERRAIN")
    assert [row for row in table(navy, "BUILDINGS") if not row.startswith("port")] == table(
        plain, "BUILDINGS")
    for line in plain.split("MAP: ")[1].split("\n\n")[0].split("\n")[1:]:
        assert f"\n{line.replace('; borders ', '; ')}\n" in navy


@pytest.mark.parametrize("fog, tech", [(True, True), (False, True), (True, False),
                                       (False, False)])
def test_the_orders_example_has_the_keys_of_the_schema(fog, tech):
    game_map, settings, state = scene(fog=fog, tech=tech)
    text = first(game_map, settings, state).static_text().split("ORDERS FORMAT\n")[1]
    example, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
    schema = orders_schema(fog, True, FIELDS if tech else (), True)
    assert list(example) == list(schema["properties"])
    words = {5: "five", 7: "seven", 9: "nine"}
    assert f"exactly these {words[len(example)]} keys" in text
    assert [order["action"] for order in example["unit_orders"]] == ["move", "land"]
    # The landing's target is one a landing could have, the fleet's a real zone.
    target = example["unit_orders"][1]["target"]
    assert game_map.zones_of(target)
    assert target not in [nation.capital for nation in game_map.nations]
    assert example["fleet"][0]["target"] in game_map.sea_zones


def test_navy_adds_few_tokens_to_a_turn_one_briefing():
    """Contracts 15.8 and 16.8: at most 700 tokens more than --no-navy (by
    the Ollama leader's deliberately high estimate) on the briefing of 13.8,
    with the same seed and number of regions (the navy map has 4 of them as
    islands, so the land differs). Stage A measured 421 to 496 over seeds 1
    to 60. With stage B (part B3): 394 to 692, median 570; the most on seeds
    53 (692 and 662 for its two nations) and 26 (689, 673); seed 42 515 and
    515, seed 7 587 and 506."""
    for seed, bound in ((42, 520), (7, 595), (26, 700), (53, 700)):
        on, off = scene(seed=seed), scene(navy=False, seed=seed)
        for nation in (0, 1):
            with_navy, without = first(*on, nation), first(*off, nation)
            added = (estimate_prompt_tokens(with_navy.static_text(), with_navy.situation_text())
                     - estimate_prompt_tokens(without.static_text(), without.situation_text()))
            assert 0 < added <= bound, (seed, nation)


# ---------------------------------------------------------------------------
# Situation
# ---------------------------------------------------------------------------

OLD = {"id": "n5", "type": "destroyer", "zone": "s05", "strength": 9.0, "seen_turn": 2}


def fleets():
    """Own ships in s02, an enemy warship in view in s01, an enemy transport
    out of view in s04 and an enemy warship out of view in s03."""
    return world(turn=4, units=[U("u3", A, "infantry", "r02"), U("u4", A, "tank", "r02"),
                                U("u5", A, "infantry", "r02")], ships=[
        S("n1", A, "destroyer", "s02", move="s03", strength=7.5), S("n2", A, "transport", "s02"),
        S("n3", B, "battleship", "s01", move="s02"), S("n4", B, "transport", "s04"),
        S("n5", B, "destroyer", "s03")])


def remembering():
    """``fleets`` as Ardenia sees it when it last saw n5 in s05, on turn 2."""
    state = fleets()
    return brief(state, beliefs=update_beliefs({A: {"enemy_ships": [OLD]}}, state, MAP, FULL,
                                               FOGNAVY, []))


def test_situation_dict_under_fog():
    sit = remembering().situation
    # Stage B's catalog adds "blockading" (16.8: its ports earn income).
    assert list(sit)[-6:] == [*NAVAL_SITUATION, "blockading"] and sit["blockading"] == []
    assert sit["my_ships"] == [
        {"id": "n1", "type": "destroyer", "zone": "s02", "strength": 7.5, "max_strength": 10.0,
         "order": {"type": "move", "target": "s03"}},
        {"id": "n2", "type": "transport", "zone": "s02", "strength": 6.0, "max_strength": 6.0,
         "order": {"type": "hold"}}]
    assert sit["enemy_ships"] == [
        {"id": "n3", "type": "battleship", "zone": "s01", "strength": 25.0,
         "max_strength": 25.0, "seen_turn": 4},
        {**OLD, "max_strength": 10.0}]
    assert sit["visible_zones"] == ["s01", "s02"]
    # s03 is the enemy's too, but out of sight; s05 is only remembered.
    assert sit["sea_control"] == {"s01": B, "s02": A}
    assert sit["ports"] == [{"region": "r02", "zones": ["s01", "s02"],
                             "units": ["u3", "u4", "u5"], "places": 2,
                             "reach": ["s01", "s02", "s03", "s04"],
                             "targets": {"r04": "s03", "r05": "s04", "r07": "s04"},
                             "blockaded": False}]
    json.dumps(sit, allow_nan=False)


def test_situation_dict_without_fog_shows_every_ship_but_no_enemy_order():
    state = fleets()
    sit = brief(state, NAVY).situation
    assert [ship["id"] for ship in sit["enemy_ships"]] == ["n3", "n4", "n5"]
    assert all(ship["seen_turn"] == 4 and "order" not in ship for ship in sit["enemy_ships"])
    assert sit["visible_zones"] == sorted(MAP.sea_zones)
    assert sit["sea_control"] == sea_control(state, FULL) == {"s01": B, "s02": A, "s03": B}


def test_a_contested_zone_and_one_with_only_transports_are_controlled_by_nobody():
    state = world(ships=[S("n1", A, "destroyer", "s01"), S("n2", B, "destroyer", "s01"),
                         S("n3", A, "transport", "s02")])
    assert brief(state).situation["sea_control"] == {}


def test_situation_without_beliefs_sees_the_present():
    b = build_briefing(fleets(), MAP, FULL, FOGNAVY, A, None)
    assert [ship["id"] for ship in b.situation["enemy_ships"]] == ["n3"]


def test_sea_lines():
    assert sea(remembering()) == [
        "Port r02 (beside s01 s02): 2 of u3 u4 u5 can land now on enemy r04 (escort s03), "
        "r05 r07 (escort s04)",
        "s01 (enemy controls): enemy n3 battleship",
        "s02 (you control): your n1 destroyer 7.5/10 moving to s03, n2 transport",
        "s05: enemy n5 destroyer 9.0/10 (seen turn 2)"]


def test_the_port_line_says_why_nothing_can_land():
    def line(**over):
        return sea(brief(world(**over)))[0]

    soldier = U("u3", A, "infantry", "r02")
    assert line(units=[soldier], ships=[S("n1", A, "transport", "s03")]).endswith(
        ": none can land until a transport is in s01 or s02")
    assert line(ships=[S("n1", A, "transport", "s01")]).endswith(
        ": no unit there; 2 could land on enemy r04 (escort s03)")
    assert line(units=[soldier], ships=[S("n1", A, "transport", "s01")]).endswith(
        ": u3 can land now on enemy r04 (escort s03)")
    assert line(units=[soldier], ships=[S("n1", A, "transport", "s01")],
                owners={"r04": A}).endswith(": no enemy coast in reach")
    assert line(ports=["r05"]) == "You have no port"


def test_what_the_port_line_offers_is_what_validation_accepts():
    for seed in (42, 7):
        game_map, settings, state = scene(seed=seed)
        for index, nation in enumerate(game_map.nations):
            (port,) = first(game_map, settings, state, index).situation["ports"]
            for unit in state.units_of(nation.id)[:3]:         # some ports start empty
                unit.region = port["region"]
            (port,) = first(game_map, settings, state, index).situation["ports"]
            assert len(port["units"]) >= 3 and port["places"] == 2
            enemy = game_map.nation(game_map.enemy_of(nation.id)).capital
            for target in sorted(game_map.regions):
                valid, _ = validate_orders(state, game_map, FULL, settings, nation.id, {
                    "unit_orders": [{"unit_ids": port["units"], "action": "land",
                                     "target": target}]})
                offered = any(target in game_map.sea_zones[z].coast for z in port["reach"])
                expected = (min(port["places"], len(port["units"]))
                            if offered and target not in (enemy, port["region"]) else 0)
                assert len(valid.landings) == expected, (seed, nation.id, target)
                assert (target in port["targets"]) == bool(
                    expected and state.owners[target] != nation.id)
                for _, _, zone in valid.landings.values():
                    assert port["targets"].get(target, zone) == zone


def test_own_queue_and_hidden_enemy_queue():
    state = world()
    state.build_queue = [BuildItem(nation=A, unit_type="destroyer", region="r02", turns_left=2),
                         BuildItem(nation=A, unit_type="transport", region="r02", turns_left=0),
                         BuildItem(nation=B, unit_type="battleship", region="r05", turns_left=1)]
    b = brief(state)
    assert [item["unit_type"] for item in b.situation["build_queue"]] == ["destroyer",
                                                                          "transport"]
    text = b.situation_text()
    assert "- destroyer in r02 R02: appears at the end of turn 2" in text
    assert "- transport in r02 R02: due, waiting: the region is cut off" in text
    assert "battleship" not in text


def test_recon_report_of_a_zone():
    state = world(turn=1, ships=[S("n1", B, "destroyer", "s04"), S("n2", B, "transport", "s05")])
    event = {"type": "recon", "nation": A, "region": "s04", "cost": 8}
    b = brief(state, events=[event])
    assert b.situation["recon_report"] == [
        {"target": "s04", "regions": [], "units": [], "ships": ["n1"]}]
    line = "Over sea zone s04 at the end of {}: enemy ships there: n1"
    assert line.format("last turn") in b.situation_text()
    assert line.format("turn 1") in past_turn_text(state, MAP, FULL, FOGNAVY, A,
                                                   {"events": [event]})
    # The other side is told nothing of it.
    assert brief(state, nation=B, events=[event]).situation["recon_report"] == []
    (region,) = brief(state, events=[{**event, "region": "r05"}]).situation["recon_report"]
    assert "ships" not in region and "r05" in region["regions"]


# ---------------------------------------------------------------------------
# Last turn's events. Ardenia's port r02 shows it s01 and s02; Valmark's r05, s04.
# ---------------------------------------------------------------------------

MOVE = {"type": "ship_move", "nation": B, "ships": ["n5"], "from": "s03", "to": "s02"}
BUILT = {"type": "ship_built", "nation": B, "ship": "n9", "ship_type": "destroyer",
         "region": "r05", "zone": "s04"}
LANDING = {"type": "landing", "nation": B, "units": ["u8", "u9"], "from": "r05", "to": "r03",
           "zone": "s02", "ship": "n4"}
FERRY = {**LANDING, "to": "r08", "zone": "s05"}
CANCELLED = {**LANDING, "type": "landing_cancelled", "reason": "contested"}
FLEET = {"type": "fleet_order_set", "nation": B, "ships": ["n5"], "order": {"type": "hold"}}
CAPTURE = {"type": "capture", "region": "r03", "from_owner": A, "to_owner": B, "tick": 1}
BATTLE = {"type": "sea_battle", "zone": "s03", "ships": {A: ["n1", "n2"], B: ["n5"]},
          "rounds": 3, "winner": B,
          "losses": {A: {"strength_lost": 12.5, "destroyed": ["n1"]},
                     B: {"strength_lost": 4.0, "destroyed": []}}}
SUNK = {"type": "ship_sunk", "ship": "n1", "nation": A, "ship_type": "destroyer", "zone": "s03",
        "cause": "combat"}
RETREAT = {"type": "ship_retreat", "nation": A, "ships": ["n2"], "from": "s03", "to": "s02"}


def own(event):
    return {**event, "nation": A}


def test_own_naval_events_are_always_shown():
    events = [own(e) for e in (FLEET, MOVE, RETREAT, SUNK, LANDING, CANCELLED, BUILT)]
    shown, lines = events_of(world(ports=()), *events)      # nothing of the sea is in view
    assert shown == events
    assert lines == [                                       # no line for the order and the loss
        "Your n5 sailed from s03 to s02.",
        "Your n2 fell back from s03 to s02.",
        "Your u8 u9 crossed by sea from r05 to land on r03 (carried by n4 to s02).",
        "Your landing of u8 u9 on r03 was cancelled: an enemy warship was still in s02. "
        "They stayed in r05.",
        "Your new destroyer n9 appeared in s04 from r05."]


def test_enemy_moves_and_new_ships_show_only_where_they_end_in_view():
    shown, lines = events_of(world(), MOVE, {**MOVE, "to": "s04"}, BUILT)
    assert shown == [{**MOVE, "from": None}]                # it came from a zone out of sight
    assert lines == ["Enemy n5 sailed to s02."]
    watching = world(ships=[S("n1", A, "destroyer", "s04"), S("n2", A, "transport", "s03")])
    shown, lines = events_of(watching, MOVE, BUILT)
    assert shown == [MOVE, {**BUILT, "region": None}]       # r05 itself is out of sight
    assert lines == ["Enemy n5 sailed from s03 to s02.",
                     "Enemy new destroyer n9 appeared in s04."]


def test_sea_battles_are_shown_to_both_sides():
    events = (BATTLE, SUNK, RETREAT)
    mine, lines = events_of(world(), *events)
    assert mine == list(events)
    assert lines == ["Sea battle in s03: you (n1 n2) against enemy (n5); enemy won. Strength "
                     "lost: you 12.5, enemy 4.0. Sunk: n1.",
                     "Your n2 fell back from s03 to s02."]
    theirs, lines = events_of(world(), *events, nation=B)
    assert theirs == [BATTLE, SUNK, {**RETREAT, "to": None}]        # s02 is out of its sight
    assert lines == ["Sea battle in s03: you (n5) against enemy (n1 n2); you won. Strength "
                     "lost: you 4.0, enemy 12.5. Sunk: n1.",
                     "Enemy n2 fell back from s03 out of sight."]
    assert "; a draw. " in events_of(world(), {**BATTLE, "winner": None})[1][0]
    assert events_of(world(), {**SUNK, "cause": "no_retreat"})[1] == [
        "Your n1 destroyer was sunk in s03: it had to fall back and had nowhere to go."]


def test_an_enemy_assault_from_the_sea_is_shown_but_not_a_ferry():
    shown, lines = events_of(world(owners={"r03": B}), LANDING, CAPTURE)
    assert shown == [LANDING, CAPTURE]
    assert lines[0] == ("Enemy u8 u9 crossed by sea from r05 to land on r03 "
                        "(carried by n4 to s02).")
    battle = {"type": "battle", "kind": "assault", "region": "r03", "tick": 1, "attacker": B,
              "defender": A, "attacker_units": ["u8", "u9"], "defender_units": ["u3"],
              "origins": ["r05"], "rounds": 3, "result": "defender_held", "losses": {},
              "landing_units": ["u8", "u9"]}
    shown, lines = events_of(world(), LANDING, battle)
    assert shown == [LANDING, battle]
    assert "The enemy assaulted (landing from the sea: u8 u9) from r05" in lines[1]
    # A crossing between the enemy's own regions is a move behind its lines,
    # and nothing that happens there later in the turn makes it an assault.
    assert events_of(world(), FERRY) == ([], [])
    later = {**CAPTURE, "region": "r08", "tick": 2}
    assert events_of(world(), FERRY, later)[0] == [later]


@pytest.mark.parametrize("settings", [FOGNAVY, NAVY])
def test_enemy_fleet_orders_and_cancelled_landings_are_never_shown(settings):
    state = world(ships=[S("n1", A, "destroyer", "s04")])
    assert events_of(state, FLEET, CANCELLED, settings=settings) == ([], [])


def test_without_fog_the_enemy_s_moves_are_shown_in_full():
    events = [MOVE, {**MOVE, "to": "s04"}, BUILT, FERRY, RETREAT]
    for nation in (A, B):
        assert events_of(world(), *events, settings=NAVY, nation=nation)[0] == events


@pytest.mark.parametrize("reason, text", [
    ("transport_sunk", "n4 was sunk"), ("driven_off", "n4 was driven off"),
    ("contested", "an enemy warship was still in s02"),
    ("no_port", "you no longer had a port in r05")])
def test_cancelled_landings_name_the_reason(reason, text):
    (line,) = events_of(world(), {**own(CANCELLED), "reason": reason})[1]
    assert f"was cancelled: {text}. They stayed in r05." in line


def test_ship_builds_lost_or_delayed():
    lost = {"type": "build_lost", "nation": A, "unit_type": "destroyer", "region": "r02"}
    late = {"type": "build_delayed", "nation": A, "unit_type": "transport", "region": "r02",
            "reason": "cut_off"}
    assert events_of(world(), lost, late)[1] == [
        "Your destroyer in r02 R02 was lost: the region is no longer yours.",
        "Your transport in r02 R02 waits: r02 is cut off."]
    assert events_of(world(), {**lost, "unit_type": "tank"})[1] == [
        "Your tank build in r02 R02 was lost: the city is no longer yours."]


def test_a_past_turn_filters_the_sea_as_its_briefing_did():
    record = {"events": [MOVE, FLEET, CANCELLED, BUILT, own(FLEET)]}
    text = past_turn_text(world(turn=1), MAP, FULL, FOGNAVY, A, record)
    assert "Enemy n5 sailed to s02." in text
    assert "cancelled" not in text and "n9" not in text and "s03" not in text


# ---------------------------------------------------------------------------
# Nothing hidden leaks
# ---------------------------------------------------------------------------

def test_what_is_hidden_at_sea_changes_nothing_in_the_briefing():
    state = fleets()
    base = brief(state, events=[])
    order = S("n4", B, "transport", "s05", move="s01").order

    def changed(**ships):
        other = copy.deepcopy(state)
        for ship_id, fields in ships.items():
            for key, value in fields.items():
                setattr(other.ships[ship_id], key, value)
        other.build_queue = [BuildItem(nation=B, unit_type="destroyer", region="r05",
                                       turns_left=1)]
        return brief(other, events=[FLEET, CANCELLED, BUILT, {**MOVE, "to": "s04"}, FERRY])

    for other in (changed(n4={"type": "destroyer", "strength": 1.0}),
                  changed(n4={"zone": "s05"},
                          n5={"zone": "s04", "type": "transport", "strength": 2.0}),
                  changed(n3={"order": order}, n4={"order": order})):
        assert other.static == base.static and other.situation == base.situation
        assert other.situation_text() == base.situation_text()
    port = copy.deepcopy(state)
    port.buildings["r08"] = {"port": 1}
    assert brief(port, events=[]).situation == base.situation


def test_supply_status_stays_public():
    """15.7: whether a pocket is fed is told, though it can hint at a fleet
    out of sight."""
    fed = world(owners={"r07": A}, ships=[S("n1", A, "transport", "s04")])
    starved = copy.deepcopy(fed)
    starved.ships["n2"] = S("n2", B, "destroyer", "s03")       # on the way, out of sight
    assert brief(fed).situation["cut_off"][A] == []
    assert brief(starved).situation["cut_off"][A] == ["r07"]
    assert brief(starved).situation["enemy_ships"] == []


# ---------------------------------------------------------------------------
# Tools and leaders
# ---------------------------------------------------------------------------

def test_tool_specs_with_navy():
    for fog in (False, True):
        schema = orders_schema(fog, True, FIELDS, True)
        assert tool_specs(fog, True, FIELDS, True)[-1]["input_schema"] == schema
        assert ollama_tools(fog, True, FIELDS, True)[-1]["function"]["parameters"] == schema
        keys = list(schema["properties"])
        assert keys[:2] == ["unit_orders", "fleet"] and schema["required"] == keys
        assert tool_specs(fog, True, FIELDS, True)[:-1] == tool_specs(fog, True, FIELDS)[:-1]
        assert tool_specs(fog, True, FIELDS, False) == tool_specs(fog, True, FIELDS)
        assert "fleet" not in json.dumps(tool_specs(fog, True, FIELDS))


def test_every_object_of_the_naval_schema_is_strict():
    """Claude's strict tools want every object closed and every key required."""
    def check(node):
        if isinstance(node, dict):
            kind = node.get("type")
            if kind == "object" or (isinstance(kind, list) and "object" in kind):
                assert node["additionalProperties"] is False
                assert sorted(node["required"]) == sorted(node["properties"])
            for value in node.values():
                check(value)

    check(orders_schema(True, True, FIELDS, True))


def test_navy_of():
    assert navy_of(brief(world()).static) is True
    for static in (None, {}, {"navy": False}, first(*scene(navy=False)).static):
        assert navy_of(static) is False


def test_the_ollama_leader_sends_the_naval_schema():
    from test_local_leader import MODEL, FakeOllama
    from frontlines.leaders.local import OllamaLeader

    fake = FakeOllama()
    try:
        leader = OllamaLeader(MODEL, A, host=fake.host)
        assert leader.request(first(*scene(memory=False)), 8192)["format"] == orders_schema(
            True, True, FIELDS, True)
        # Without navy the naval field leaves with the ships (16.3).
        assert leader.request(first(*scene(navy=False, memory=False)), 8192)[
            "format"] == orders_schema(True, True, tuple(f for f in FIELDS if f != "naval"))
    finally:
        fake.stop()


def test_the_claude_leader_sends_the_naval_schema_and_tools():
    from test_claude_leader import MODEL, FakeClient
    import anthropic
    from frontlines.leaders.claude import ClaudeLeader

    for memory in (False, True):
        fake = FakeClient(anthropic.CredentialsError("no"))
        ClaudeLeader(MODEL, A, client=fake).take_turn(first(*scene(memory=memory)), 60.0)
        (kwargs,) = fake.messages.calls
        if memory:
            assert kwargs["tools"][-1]["strict"] is True
            sent = kwargs["tools"][-1]["input_schema"]
        else:
            sent = kwargs["output_config"]["format"]["schema"]
        assert sent == orders_schema(True, True, FIELDS, True)


FLEET_ORDERS = [{"ship_ids": ["n1"], "action": "move", "target": "s02"}]


@pytest.mark.parametrize("sent", [
    FLEET_ORDERS, json.dumps(FLEET_ORDERS), json.dumps(FLEET_ORDERS) + "]}, and then"])
def test_a_fleet_sent_as_text_is_recovered(sent):
    session = ToolSession(brief(world(), replace(FOGNAVY, memory=True)))
    outcome = session.call("submit_orders", {"unit_orders": [], "fleet": sent})
    assert outcome.orders == {"unit_orders": [], "fleet": FLEET_ORDERS}


def test_orders_swallowed_by_the_fleet_string_are_recovered():
    session = ToolSession(brief(world(), replace(FOGNAVY, memory=True)))
    whole = json.dumps({"fleet": FLEET_ORDERS, "builds": [], "commentary": "x"})
    outcome = session.call("submit_orders", {"fleet": whole[len('{"fleet": '):]})
    assert outcome.orders == {"fleet": FLEET_ORDERS, "builds": [], "commentary": "x"}


def test_without_navy_a_fleet_string_is_left_for_validation():
    state = world(ports=())
    state.ships = None
    session = ToolSession(brief(state, replace(SUPPLY, fog=True, memory=True)))
    text = json.dumps(FLEET_ORDERS)
    assert session.call("submit_orders", {"fleet": text}).orders == {"fleet": text}
