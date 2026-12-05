"""The briefing with the economy (phase 4 stage A, docs/contracts.md 10.8).

The scene is ``test_briefing``'s six-region fog scene: Ardenia holds r01
(capital, a city), r02 and r03; Valmark r04 (a city), r05 and r06 (capital).
Ardenia's only unit stands in r02, so it sees its own regions and r04.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace

import pytest

from frontlines.briefing import ECONOMY_RULES, build_briefing, past_turn_text
from frontlines.fog import update_beliefs
from frontlines.leaders.base import LeaderResult
from frontlines.leaders.local import estimate_prompt_tokens
from frontlines.mapgen import generate_map
from frontlines.model import (
    Catalog,
    ConstructionItem,
    GameState,
    Settings,
    load_default_catalog,
)
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from test_briefing import (
    A,
    V,
    _fog_scene,
    _record,
    _section,
    crowded_state,
    fog_brief,
    grid_map,
    memory_brief,
)

# ---------------------------------------------------------------------------
# Economy off: the texts are exactly what they were before phase 4
# ---------------------------------------------------------------------------

# sha256 of static_text + "\0" + situation_text, taken before phase 4 stage A
# changed briefing.py: fog and memory scenes, flat and geography (river) maps
# and a crowded grid. The fog-off, memory-off fixture texts are pinned in
# test_briefing.py.
PRE_ECONOMY_HASHES = {
    "fog_ardenia": "1c7fce1144228e3718042070b581555f7b571487a9c794a3fdd86edafe173c5d",
    "memory_ardenia": "e8ada6cda7b6ae5b42bf32c2a77f770ea18304f8c88802463cf18088dd34c99c",
    "memory_nofog_ardenia": "d89e14d692d2a2a7e2c8163dc6f49b3e2fd6d6f13dbea145c9185fd1027f04f8",
    "fog_valmark": "2e37ad97989a541bd07e16d3ec7082369593378cc465540026d5e96f98362b8b",
    "memory_valmark": "473ddd895745dc95bfdda4cf3fc9393e06b36e5c5bab546b2153a5efc49ecfa9",
    "memory_nofog_valmark": "b0ea1acb67ea02d65d6ff736397f83e568fa6b540c4e26306da2133e2b0bf707",
    "flat_False_False_ardenia": "87e68e24ef0eeab51f4949bfab1d6bd5220c04d50b2b2f0be8e9ea463d630f27",
    "flat_False_False_valmark": "fa97c1f533f9eee297012d80933af25996a8689316fd6a540a584c698e3145d2",
    "flat_False_True_ardenia": "7b4ba6ed4a46113017e9ed70e513bd4d25de0d37eb5976a41e4eaf4f60a87c85",
    "flat_False_True_valmark": "6546b877bd49ac0ef5b39f23a376d9bb0f020b2de6358f9903b018d2da232a9c",
    "flat_True_False_ardenia": "da59c1b0bd8f23c33683014826a728ba2b8ba0e2afa316226e2766d1f7ee5d6c",
    "flat_True_False_valmark": "2630beb01c27942179fab6a52a1987c9efc4e18002278125b6ebf51104b56eaa",
    "flat_True_True_ardenia": "a2422f851fbdfc5987df6209ccbb111dc6e2c57b08846a178792e3902275f38d",
    "flat_True_True_valmark": "79e716265147f1cdb9ac53509e8a0346b37288a53f93e71113ee0c96da12c1b5",
    "river_False_False_ardenia":
        "deb81ed9e5c351400e960828058c31fa256b1a2333646ad17290b4a2f101f87b",
    "river_False_False_valmark":
        "8f62acce994f065143460355745c1474ff8040256fa97c6d6e062cbf9cee3488",
    "river_False_True_ardenia":
        "d01928f4e489947b0c4204159c1efa681668cb52da80418e30ffc0350015eaeb",
    "river_False_True_valmark":
        "1d2c3643dcd45da5760f29238251551d6c89e1cb98eb384e684f8907908487a1",
    "river_True_False_ardenia":
        "4958c92bc581773b9e162a6bdc7e8bc8123799b92968f0e02fc6d92863b58d1e",
    "river_True_False_valmark":
        "b84b9579e129311ae38eb56469da4e6af4cc938c34608382f7ba53c732b75aac",
    "river_True_True_ardenia":
        "7795b1947f6f2bd42f08a0f37aea4779db6214bd326318b17b0752ceea55dd9c",
    "river_True_True_valmark":
        "779f49826cd274bf6529433f929e005a0dbe52902937484688da503152a41d0f",
    "grid_False": "5c1b348e727d2bfc9b1a55e7416d0f74b400fd025c1fa26039c71bed1aebefa2",
    "grid_True": "4254f0d5ac1bacd2733bc3ba9204e77b6882b2c1698dd8c8d6deef585b7d3f88",
}


def _digest(b) -> str:
    return hashlib.sha256((b.static_text() + "\x00" + b.situation_text()).encode()).hexdigest()


def test_economy_off_texts_are_byte_identical_to_before():
    found = {}
    events = [{"type": "capture", "region": "r04", "from_owner": V, "to_owner": A, "tick": 1},
              {"type": "build_lost", "nation": A, "unit_type": "infantry", "region": "r01"},
              {"type": "recon", "nation": A, "region": "r05", "cost": 8}]
    for nation in (A, V):
        found[f"fog_{nation}"] = _digest(
            fog_brief(nation, record=_record(events, {A: "hi", V: "lo"})))
        found[f"memory_{nation}"] = _digest(memory_brief(nation))
        found[f"memory_nofog_{nation}"] = _digest(memory_brief(nation, fog=False))
    catalog = load_default_catalog()
    for kind, game_map in (("flat", generate_map(3, 30)),
                           ("river", generate_map(3, 30, geography=True))):
        assert bool(game_map.rivers) is (kind == "river")
        for fog in (False, True):
            for memory in (False, True):
                settings = Settings(seed=3, fog=fog, memory=memory)
                state = initial_state(game_map, catalog, settings)
                for nation in [n.id for n in game_map.nations]:
                    found[f"{kind}_{fog}_{memory}_{nation}"] = _digest(
                        build_briefing(state, game_map, catalog, settings, nation, None))
    grid = grid_map()
    state = crowded_state(grid, catalog, Settings(seed=1))
    for fog in (False, True):
        found[f"grid_{fog}"] = _digest(
            build_briefing(state, grid, catalog, Settings(seed=1, fog=fog), A, None))
    assert found == PRE_ECONOMY_HASHES


def test_economy_off_static_leaves_the_economy_rules_out():
    b = fog_brief()
    assert set(ECONOMY_RULES) <= set(load_default_catalog().rules)   # the catalog has them
    assert not set(ECONOMY_RULES) & set(b.static["rules"])
    assert b.static["economy"] is False and "buildings" not in b.static
    assert all("manpower" not in info for info in b.static["unit_types"].values())
    assert all("manpower" not in info for info in b.static["regions"].values())
    assert b.static["settings"]["unit_cap"] == 40


# ---------------------------------------------------------------------------
# The economy scene
# ---------------------------------------------------------------------------

BUILT = {"r01": {"factory": 1, "rail": 1}, "r02": {"fort": 1}, "r04": {"fort": 2},
         "r05": {"factory": 2}, "r06": {"rail": 1}}


def eco_scene(fog=True):
    game_map, catalog, settings, state = _fog_scene(fog=fog)
    settings = replace(settings, economy=True)
    state.economy = True
    state.nations[A].manpower, state.nations[A].manpower_income = 52, 5
    state.nations[V].manpower, state.nations[V].manpower_income = 71, 6
    state.buildings = copy.deepcopy(BUILT)
    state.construction_queue = [ConstructionItem(A, "fort", "r01", 1),
                                ConstructionItem(V, "factory", "r06", 3),
                                ConstructionItem(A, "factory", "r03", 3)]
    return game_map, catalog, settings, state


def eco_beliefs():
    """Ardenia sees r04 (fort 2) now and saw r05 on turn 2, with one factory
    level then (it has two now). It has never seen r06."""
    return {
        A: {"visible": ["r01", "r02", "r03", "r04"], "recon": [],
            "enemy_units": [
                {"id": "u2", "type": "infantry", "region": "r04", "strength": 7.0,
                 "seen_turn": 4}],
            "buildings": [{"region": "r04", "buildings": {"fort": 2}, "seen_turn": 4},
                          {"region": "r05", "buildings": {"factory": 1}, "seen_turn": 2}]},
        V: {"visible": ["r01", "r02", "r03", "r04", "r05", "r06"], "recon": [],
            "enemy_units": [], "buildings": []},
    }


def eco_brief(nation=A, fog=True, record="default", beliefs="default"):
    game_map, catalog, settings, state = eco_scene(fog)
    record = _record() if record == "default" else record
    beliefs = (eco_beliefs() if fog else None) if beliefs == "default" else beliefs
    return build_briefing(state, game_map, catalog, settings, nation, record, beliefs=beliefs)


def test_static_dict_with_the_economy():
    b = eco_brief()
    static = b.static
    catalog = load_default_catalog()
    assert list(static)[-3:] == ["memory", "economy", "buildings"]
    assert static["economy"] is True
    assert static["settings"]["unit_cap"] is None
    for key in ECONOMY_RULES:
        assert static["rules"][key] == catalog.rule(key)
    assert list(static["rules"]) == sorted(static["rules"])
    assert {t: info["manpower"] for t, info in static["unit_types"].items()} == {
        "infantry": 10, "cavalry": 8, "artillery": 6, "tank": 6}
    # No map record has men: the defaults for a capital, a city and the rest.
    assert {rid: info["manpower"] for rid, info in static["regions"].items()} == {
        "r01": 3, "r02": 1, "r03": 1, "r04": 2, "r05": 1, "r06": 3}
    assert list(static["buildings"]) == ["rail", "fort", "factory"]     # by cost, then id
    assert static["buildings"]["fort"] == {
        "name": "Fort", "cost": 20, "build_turns": 2, "max_level": 2, "on_capture": "destroy",
        "production_per_level": 0, "defense_mult_per_level": 1.2}
    assert static["buildings"]["rail"]["defense_mult_per_level"] == 1.0
    assert static["buildings"]["factory"]["production_per_level"] == 2
    json.dumps(static, allow_nan=False)


def test_static_text_with_the_economy():
    text = eco_brief().static_text()
    assert "unit cap" not in text.lower()
    units = _section(text, "UNIT TYPES")
    assert units.splitlines()[1].split()[:3] == ["type", "cost", "men"]
    assert any(line.split()[:3] == ["infantry", "10", "10"] for line in units.splitlines())
    table = _section(text, "BUILDINGS").splitlines()
    assert table[0] == "BUILDINGS"
    assert table[2].split() == ["rail", "10", "1", "1", "rail", "kept"]
    assert table[3].split() == ["fort", "20", "2", "2", "defense", "x1.2", "destroyed"]
    assert table[4].split() == ["factory", "40", "4", "2", "+2", "points", "a", "turn",
                                "loses", "a", "level"]
    assert "- Rail: " in text and "at most 4 a turn" in text
    assert "Each unit pays 1 man per point regained (rounded up); short of men, units regain less." in text
    assert "- Construct (BUILDINGS): one level at a time per region you own" in text
    assert "Men a turn: capital 3, other city 2, other region 1, unless the line says men N." \
        in text
    assert "\nr04 R04: plains, prod 2, cap 4, city; borders r02 r06\n" in text
    assert "Enemy men are hidden" in text
    orders = text[text.index("ORDERS FORMAT"):]
    assert "exactly these six keys" in orders
    assert ' "construct": [{"building": "rail", "region": "r01"}],' in orders
    assert orders.index('"recon"') < orders.index('"construct"') < orders.index('"message"')
    assert "- construct: a building and a region you own, one level each." in orders
    plain = eco_brief(fog=False).static_text()
    assert "exactly these four keys" in plain and "Enemy men are hidden" not in plain


def test_static_text_shows_men_only_where_a_map_differs_from_the_default():
    game_map, catalog, settings, state = eco_scene()
    game_map = copy.deepcopy(game_map)
    game_map.regions["r02"].resources["manpower"] = 4
    game_map.regions["r01"].resources["manpower"] = 3          # the default: not shown
    b = build_briefing(state, game_map, catalog, settings, A, _record(), beliefs=eco_beliefs())
    text = b.static_text()
    assert b.static["regions"]["r02"]["manpower"] == 4
    assert "\nr02 R02: plains, prod 2, men 4, cap 4; borders r01 r04\n" in text
    assert "\nr01 R01: plains, prod 2, cap 4, city, YOUR CAPITAL; borders r02 r03\n" in text


def test_whole_float_rules_are_whole_numbers():
    game_map, catalog, settings, state = eco_scene()
    floaty = Catalog.from_dict(catalog.to_dict())
    floaty.rules.update(manpower_default_capital=3.0, rail_moves_per_turn=4.0,
                        recovery_manpower_per_strength=1.0)
    b = build_briefing(state, game_map, floaty, settings, A, _record(), beliefs=eco_beliefs())
    assert b.static["regions"]["r01"]["manpower"] == 3
    assert isinstance(b.static["regions"]["r01"]["manpower"], int)
    assert b.static["rules"]["rail_moves_per_turn"] == 4
    assert isinstance(b.static["rules"]["rail_moves_per_turn"], int)
    text = b.static_text()
    assert "capital 3," in text and "at most 4 a turn" in text and "pays 1 man per point" in text
    assert b.situation["nations"][A]["manpower_income"] == 5
    assert isinstance(b.situation["nations"][A]["manpower_income"], int)


def test_static_text_is_the_same_whatever_the_situation():
    game_map, catalog, settings, state = eco_scene()
    first = build_briefing(state, game_map, catalog, settings, A, _record(),
                           beliefs=eco_beliefs()).static_text()
    other = state.copy()
    other.turn, other.buildings, other.construction_queue = 9, {}, []
    other.nations[A].manpower = 0
    other.owners["r04"] = A
    second = build_briefing(other, game_map, catalog, settings, A, None)
    assert second.static_text() == first


# ---------------------------------------------------------------------------
# The situation
# ---------------------------------------------------------------------------

def test_situation_dict_with_the_economy_under_fog():
    sit = eco_brief().situation
    assert list(sit)[-5:] == ["documents", "economy", "buildings", "buildings_seen",
                              "construction_queue"]
    assert sit["economy"] is True and sit["unit_cap"] is None
    # Ardenia's income: production 6 plus its r01 factory (2). Valmark's: 6 plus
    # the one factory level Ardenia saw in r05, not the two there now.
    # No deposits on this map: stage B's four keys are there, all None (11.7).
    no_resources = {"oil": None, "steel": None, "oil_income": None, "steel_income": None}
    assert sit["nations"][A] == {"production_points": 30, "income": 8, "regions": 3,
                                 "units": 1, "strength": 8.0, "manpower": 52,
                                 "manpower_income": 5, **no_resources}
    assert sit["nations"][V] == {"production_points": None, "income": 8, "regions": 3,
                                 "units": None, "strength": None, "manpower": None,
                                 "manpower_income": 6, **no_resources}
    assert sit["buildings"] == {"r01": {"factory": 1, "rail": 1}, "r02": {"fort": 1},
                                "r04": {"fort": 2}, "r05": {"factory": 1}}
    assert sit["buildings_seen"] == {"r04": 4, "r05": 2}
    assert sit["construction_queue"] == [
        {"building": "fort", "region": "r01", "turns_left": 1, "ready_turn": 5, "level": 1},
        {"building": "factory", "region": "r03", "turns_left": 3, "ready_turn": 7, "level": 1}]
    json.dumps(sit, allow_nan=False)


def test_situation_dict_with_the_economy_and_no_fog():
    sit = eco_brief(fog=False).situation
    assert sit["nations"][V]["manpower"] == 71 and sit["nations"][V]["income"] == 6 + 4
    assert sit["buildings"] == {rid: BUILT[rid] for rid in sorted(BUILT)}
    assert sit["buildings_seen"] == {}
    assert [item["region"] for item in sit["construction_queue"]] == ["r01", "r03"]
    theirs = eco_brief(V, fog=False).situation
    assert theirs["construction_queue"] == [
        {"building": "factory", "region": "r06", "turns_left": 3, "ready_turn": 7, "level": 1}]
    assert theirs["nations"][A]["manpower"] == 52


def test_the_level_a_construction_reaches_counts_what_is_there():
    game_map, catalog, settings, state = eco_scene()
    state.construction_queue = [ConstructionItem(A, "factory", "r01", 2)]
    b = build_briefing(state, game_map, catalog, settings, A, _record(), beliefs=eco_beliefs())
    assert b.situation["construction_queue"][0]["level"] == 2
    assert "- factory level 2 in r01 R01: ready at the end of turn 6" in b.situation_text()


def test_without_beliefs_a_fogged_briefing_sees_buildings_in_view_only():
    sit = eco_brief(beliefs=None).situation
    assert sit["buildings"] == {"r01": {"factory": 1, "rail": 1}, "r02": {"fort": 1},
                                "r04": {"fort": 2}}
    assert sit["buildings_seen"] == {"r04": 4}


def test_unreadable_or_stale_building_beliefs_are_skipped():
    beliefs = eco_beliefs()
    beliefs[A]["buildings"] = [
        "junk", {"region": "r05"}, {"region": "r05", "buildings": {"fort": 1},
                                   "seen_turn": "2"},
        {"region": "r02", "buildings": {"fort": 9}, "seen_turn": 1},   # its own region now
        {"region": "r06", "buildings": {"fort": True, "rail": 1, 3: 1}, "seen_turn": 3}]
    sit = eco_brief(beliefs=beliefs).situation
    assert sit["buildings"] == {"r01": {"factory": 1, "rail": 1}, "r02": {"fort": 1},
                                "r06": {"rail": 1}}
    assert sit["buildings_seen"] == {"r06": 3}
    eco_brief(beliefs=beliefs).situation_text()


def test_situation_text_with_the_economy():
    text = eco_brief().situation_text()
    nations = _section(text, "NATIONS")
    assert nations.splitlines()[-1] == \
        "ECONOMY: Points 30 (+8). Men 52 (+5). Enemy men unknown (+6)."
    assert "Unit cap" not in text
    assert _section(text, "YOUR CONSTRUCTION QUEUE").splitlines() == [
        "YOUR CONSTRUCTION QUEUE",
        "- fort level 1 in r01 R01: ready at the end of turn 5",
        "- factory level 1 in r03 R03: ready at the end of turn 7"]
    regions = _section(text, "REGIONS").splitlines()
    start = regions.index("Buildings you know of:")
    assert regions[start + 1:] == ["- r01 R01 (yours): factory 1, rail",
                                   "- r02 R02 (yours): fort 1",
                                   "- r04 R04 (enemy): fort 2",
                                   "- r05 R05 (enemy): factory 1, seen turn 2"]
    assert "r06 R06 (enemy)" not in text
    plain = eco_brief(fog=False).situation_text()
    assert "Enemy men 71 (+6)." in plain
    assert "- r06 R06 (enemy): rail" in plain and "seen turn" not in plain


def test_a_turn_one_situation_says_none_briefly():
    game_map, catalog, settings, state = eco_scene()
    state.buildings, state.construction_queue = {}, []
    text = build_briefing(state, game_map, catalog, settings, A, None).situation_text()
    assert _section(text, "YOUR CONSTRUCTION QUEUE") == "YOUR CONSTRUCTION QUEUE\nempty"
    assert "\nBuildings you know of: none\n" in text


# ---------------------------------------------------------------------------
# Last turn's events
# ---------------------------------------------------------------------------

ECONOMY_EVENTS = [
    {"type": "construction_started", "nation": A, "building": "fort", "region": "r01",
     "cost": 20},
    {"type": "construction_started", "nation": V, "building": "factory", "region": "r06",
     "cost": 40},
    {"type": "rail_move", "nation": A, "units": ["u1", "u7"], "from": "r01", "to": "r02"},
    {"type": "rail_move", "nation": V, "units": ["u4"], "from": "r06", "to": "r04"},
    {"type": "capture", "region": "r03", "from_owner": V, "to_owner": A, "tick": 2,
     "buildings_lost": {"factory": 1, "fort": 2}},
    {"type": "construction_lost", "nation": V, "building": "rail", "region": "r03"},
    {"type": "capture", "region": "r02", "from_owner": A, "to_owner": V, "tick": 3},
    {"type": "construction_lost", "nation": A, "building": "fort", "region": "r02"},
    {"type": "recovery", "nation": A, "strength": 3.5, "manpower": 4},
    {"type": "recovery", "nation": V, "strength": 9.0, "manpower": 9},
    {"type": "construction_done", "nation": A, "building": "fort", "region": "r01",
     "level": 2},
    {"type": "construction_done", "nation": V, "building": "factory", "region": "r06",
     "level": 1},
    {"type": "income", "nation": A, "amount": 8, "manpower": 5},
]

OWN_LINES = [
    "- Your u1 u7 moved by rail from r01 R01 to r02 R02.",
    "- You captured r03 R03. Buildings lost: factory 1 level, fort 2 levels.",
    "- The enemy captured r02 R02.",
    "- Your fort construction in r02 R02 was lost: the region was captured.",
    "- Your units regained 3.5 strength for 4 men.",
    "- Your fort in r01 R01 is ready: level 2.",
]


@pytest.mark.parametrize("fog", [True, False])
def test_own_economy_events_are_shown_and_the_enemys_are_not(fog):
    b = eco_brief(fog=fog, record=_record(ECONOMY_EVENTS))
    shown = b.situation["last_turn"]["events"]
    kinds = [(e["type"], e.get("nation")) for e in shown]
    assert kinds == [("rail_move", A), ("capture", None), ("capture", None),
                     ("construction_lost", A), ("recovery", A), ("construction_done", A)]
    assert shown[1]["buildings_lost"] == {"factory": 1, "fort": 2}
    events = b.situation_text().split("Events:\n", 1)[1].splitlines()
    assert events == OWN_LINES
    text = b.situation_text()
    for leak in ("r06", "u4", "9.0", "9 men"):
        assert leak not in events[-1] and all(leak not in line for line in events), leak
    assert "factory" not in text.split("LAST TURN")[1].split("You captured")[0]


def test_past_turn_text_tells_the_economy_events_the_same_way():
    game_map, catalog, settings, state = eco_scene()
    text = past_turn_text(state, game_map, catalog, settings, A, _record(ECONOMY_EVENTS),
                          beliefs=eco_beliefs())
    assert text.split("Events:\n", 1)[1].split("\n\n")[0].splitlines() == OWN_LINES


# ---------------------------------------------------------------------------
# Size, and a run with the economy through the runner
# ---------------------------------------------------------------------------

def _turn_one(seed: int, economy: bool, fog: bool = True, memory: bool = True,
              geography: bool = True, deposits: bool = True):
    catalog = load_default_catalog()
    game_map = generate_map(seed, 30, economy=economy, geography=geography)
    if not deposits:
        # The same map on stage A's rules: no oil or steel deposits.
        for region in game_map.regions.values():
            region.resources.pop("oil", None)
            region.resources.pop("steel", None)
    settings = Settings(seed=seed, fog=fog, memory=memory, economy=economy)
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    b = build_briefing(state, game_map, catalog, settings, game_map.nations[0].id, None,
                       beliefs=beliefs)
    return b.static_text(), b.situation_text()


@pytest.mark.parametrize("geography", [True, False])
@pytest.mark.parametrize("fog, memory", [(True, True), (False, False)])
def test_the_economy_adds_little_to_a_turn_one_briefing(fog, memory, geography):
    """Phase 4's budget is about 600 more tokens by the Ollama leader's
    deliberately high estimate at the end of the phase. On a 30-region map
    stage A adds about 425 and stage B (oil and steel) about 120 more, so the
    economy adds about 545 with fog and memory (about 500 without). These
    bounds catch growth."""
    off = _turn_one(42, False, fog, memory, geography)
    on = _turn_one(42, True, fog, memory, geography)
    added = sum(map(len, on)) - sum(map(len, off))
    assert 0 < added < 1_550
    assert estimate_prompt_tokens(*on) - estimate_prompt_tokens(*off) < 570
    # Stage B over the same game on stage A's rules (contracts 11.7: about 120).
    stage_a = _turn_one(42, True, fog, memory, geography, deposits=False)
    assert 0 < estimate_prompt_tokens(*on) - estimate_prompt_tokens(*stage_a) <= 135


class _Quiet:
    kind = "stub"
    model = None

    def __init__(self, construct=()):
        self.briefings = []
        self.construct = list(construct)

    def take_turn(self, briefing, deadline_s):
        self.briefings.append(briefing)
        orders = {"unit_orders": [], "builds": [], "commentary": ""}
        if self.construct:
            orders["construct"] = [self.construct.pop(0)]
        return LeaderResult(orders=orders)


def test_an_economy_run_briefs_cleanly_through_the_runner(tmp_path):
    """Plumbing only (the engine's economy rules are tested with the engine):
    every briefing of a short economy game is plain JSON, says the economy is
    on, has no unit cap, and its static text never changes."""
    game_map = generate_map(5, 10, economy=True)
    ids = [nation.id for nation in game_map.nations]
    settings = Settings(seed=5, max_turns=3, fog=True, memory=True, economy=True)
    specs = {nation: {"kind": "scripted", "strategy": "turtle"} for nation in ids}
    capital = game_map.nations[0].capital
    leaders = {ids[0]: _Quiet([{"building": "rail", "region": capital}]), ids[1]: _Quiet()}
    run_dir = create_run(tmp_path, "eco", game_map, load_default_catalog(), settings, specs)
    manifest = run_game(run_dir, leaders)
    assert manifest["latest_turn"] == 3
    for nation in ids:
        briefings = leaders[nation].briefings
        assert len(briefings) == 3
        assert len({b.static_text() for b in briefings}) == 1
        for b in briefings:
            assert b.static["economy"] is True and b.situation["economy"] is True
            assert b.situation["unit_cap"] is None
            json.dumps(b.situation, allow_nan=False)
            b.situation_text()
    first = run_dir.read_turn(1)
    assert first["record"]["rejections"].get(ids[0], []) == []
    assert all("buildings" in entry for entry in first["beliefs"].values())
    GameState.from_dict(run_dir.read_turn(3)["state"])
