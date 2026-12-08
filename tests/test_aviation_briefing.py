"""Phase 5 stage B2 (docs/contracts.md 14.3.2, 14.4, 14.5): the recon radius
and bombing in the beliefs, aviation in the briefing, the ``bomb`` section in
the schemas and tool specs, and a stage A run's briefing left as it was."""

from __future__ import annotations

import json

import pytest

from frontlines.briefing import AVIATION_RULES, TECH_RULES, build_briefing, past_turn_text
from frontlines.fog import recon_coverage, update_beliefs
from frontlines.leaders.local import ollama_tools
from frontlines.leaders.tools import ToolSession, tool_specs
from frontlines.model import TechState, Unit, UnitOrder
from frontlines.orders import orders_schema

from test_tech_briefing import CATALOG, FIELDS, STAGE_A, brief, ids, scene

STAGE_A_FIELDS = ("armor", "artillery", "industry", "infantry")


def with_aviation(state, nation, level):
    state.nations[nation].tech["aviation"] = TechState(level, 0)


def unseen_enemy_region(game_map, state, settings, nation):
    """An enemy region the nation does not see at the start, nearest first."""
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [])
    visible = set(beliefs[nation]["visible"])
    for rid in sorted(game_map.regions):
        if state.owners[rid] != nation and rid not in visible:
            return rid
    raise AssertionError("every region is in view")


def bombing(bomber, target, region, building=None, level=None, units=(), strength=0.0):
    return {"type": "bombing", "nation": bomber, "target": target, "region": region,
            "building": building, "level": level, "units": list(units),
            "strength": strength}


def record_of(*events, turn=1):
    return {"turn": turn, "events": [dict(e) for e in events], "rejections": {},
            "leaders": {}}


# ---------------------------------------------------------------------------
# Fog: the recon radius (14.3.2)
# ---------------------------------------------------------------------------

def test_a_recon_event_with_a_radius_covers_that_many_steps():
    game_map, settings, state = scene(memory=False)
    a, _ = ids(game_map)
    target = "r25"
    one = recon_coverage(game_map, CATALOG, [target])
    two = recon_coverage(game_map, CATALOG, [target], 2)
    assert one == recon_coverage(game_map, CATALOG, [target], 1) and one < two
    event = {"type": "recon", "nation": a, "region": target, "cost": 8, "radius": 2}
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [event])
    assert beliefs[a]["recon"] == sorted(two)
    assert two <= set(beliefs[a]["visible"])
    # The briefing's RECON REPORT covers the same regions.
    state.turn = 1
    b = brief(game_map, settings, state, record=record_of(event), beliefs=beliefs)
    [report] = b.situation["recon_report"]
    assert set(report["regions"]) == two


def test_a_recon_event_without_a_radius_covers_the_catalog_radius():
    game_map, settings, state = scene(memory=False)
    a, _ = ids(game_map)
    event = {"type": "recon", "nation": a, "region": "r25", "cost": 8}
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [event])
    assert beliefs[a]["recon"] == sorted(recon_coverage(game_map, CATALOG, ["r25"]))
    # An unreadable radius counts as none.
    for bad in (True, -1, "2", 1.5):
        odd = dict(event, radius=bad)
        assert update_beliefs(None, state, game_map, CATALOG, settings, [odd]) == beliefs


# ---------------------------------------------------------------------------
# Fog: bombing (14.4)
# ---------------------------------------------------------------------------

def test_a_bombing_shows_the_bombed_side_aviation_two():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    with_aviation(state, a, 3)              # the bomber's real level never shows
    state.turn = 4
    event = bombing(a, b, "r21")
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [event])
    assert beliefs[b]["enemy_tech_min"] == {"aviation": {"level": 2, "seen_turn": 4}}
    assert beliefs[a]["enemy_tech_min"] == {}


def test_a_bombing_that_damaged_units_shows_aviation_three():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    state.turn = 4
    event = bombing(a, b, "r21", units=["u9"], strength=1.0)
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [event])
    assert beliefs[b]["enemy_tech_min"] == {"aviation": {"level": 3, "seen_turn": 4}}


def test_bombing_minimums_keep_the_first_sighting_and_never_fall():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    state.turn = 4
    first = update_beliefs(None, state, game_map, CATALOG, settings, [bombing(a, b, "r21")])
    state.turn = 6
    again = update_beliefs(first, state, game_map, CATALOG, settings, [bombing(a, b, "r21")])
    assert again[b]["enemy_tech_min"] == {"aviation": {"level": 2, "seen_turn": 4}}
    state.turn = 7
    higher = update_beliefs(again, state, game_map, CATALOG, settings,
                            [bombing(a, b, "r21", units=["u9"], strength=1.0)])
    assert higher[b]["enemy_tech_min"] == {"aviation": {"level": 3, "seen_turn": 7}}
    state.turn = 8
    later = update_beliefs(higher, state, game_map, CATALOG, settings, [bombing(a, b, "r21")])
    assert later[b]["enemy_tech_min"] == higher[b]["enemy_tech_min"]


def test_the_bomber_sees_the_buildings_of_its_target_and_nothing_else():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    target = unseen_enemy_region(game_map, state, settings, a)
    # An old sighting, now out of date.
    prev = update_beliefs(None, state, game_map, CATALOG, settings, [])
    prev[a]["buildings"] = [{"region": target, "buildings": {"factory": 3, "rail": 1},
                             "seen_turn": 1}]
    state.buildings[target] = {"factory": 2, "rail": 1}
    state.units["u900"] = Unit(id="u900", nation=b, type="infantry", region=target,
                               strength=10, order=UnitOrder("hold"))
    enemy_here = [u.id for u in state.units.values() if u.region == target]
    assert enemy_here
    state.turn = 3
    beliefs = update_beliefs(prev, state, game_map, CATALOG, settings,
                             [bombing(a, b, target, "factory", 2)])
    assert beliefs[a]["buildings"] == [{"region": target,
                                        "buildings": {"factory": 2, "rail": 1},
                                        "seen_turn": 3}]
    # For buildings only: the region is not in view and its units stay hidden.
    assert target not in beliefs[a]["visible"]
    assert not any(e["id"] in enemy_here for e in beliefs[a]["enemy_units"])
    # Without the bombing the old entry would have stayed.
    unbombed = update_beliefs(prev, state, game_map, CATALOG, settings, [])
    assert unbombed[a]["buildings"] == prev[a]["buildings"]


def test_a_bombed_region_left_with_nothing_drops_the_bombers_entry():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    target = unseen_enemy_region(game_map, state, settings, a)
    prev = update_beliefs(None, state, game_map, CATALOG, settings, [])
    prev[a]["buildings"] = [{"region": target, "buildings": {"fort": 1}, "seen_turn": 1}]
    state.buildings.pop(target, None)
    state.turn = 2
    beliefs = update_beliefs(prev, state, game_map, CATALOG, settings,
                             [bombing(a, b, target, "fort", 0)])
    assert beliefs[a]["buildings"] == []


def test_without_aviation_in_the_catalog_beliefs_are_unchanged():
    # A stage A run never has bombing events; its recon events have no radius.
    game_map, settings, state = scene(catalog=STAGE_A)
    a, _ = ids(game_map)
    event = {"type": "recon", "nation": a, "region": "r25", "cost": 8}
    beliefs = update_beliefs(None, state, game_map, STAGE_A, settings, [event])
    assert beliefs[a]["recon"] == sorted(recon_coverage(game_map, STAGE_A, ["r25"]))
    assert all(e["enemy_tech_min"] == {} for e in beliefs.values())


# ---------------------------------------------------------------------------
# Briefing: the static dict and text (14.5)
# ---------------------------------------------------------------------------

def test_the_bomb_rules_are_in_static_only_with_aviation():
    static = brief(*scene()).static
    for key in AVIATION_RULES:
        assert key in TECH_RULES
        assert static["rules"][key] == CATALOG.rule(key)
    assert static["rules"]["bomb_cost"] == 15 and static["rules"]["bomb_range"] == 3
    stage_a = brief(*scene(catalog=STAGE_A), catalog=STAGE_A).static
    off = brief(*scene(tech=False)).static
    for static in (stage_a, off):
        assert not any(key in static["rules"] for key in AVIATION_RULES)


def test_the_static_text_with_aviation():
    lines = brief(*scene()).static_text().splitlines()
    assert "RESEARCH (levels 1/2/3: year 1925/1933/1940, base cost 300/600/1000)" in lines
    assert "aviation: recon radius +1 | bombing (1 a turn) | 2 a turn, units -1" in lines
    assert "armor: medium_tank | +10% power: tank medium_tank heavy_tank | heavy_tank" in lines
    assert ("- Research: points a turn per field, kept until replaced, paid last. Plus 20 free a "
            "turn to the field you fund most. Price: base cost +30%/year before its year, -10%/year after, min 50%. Progress >= price: 50% "
            "a turn to gain it, sure at 150%.") in lines
    assert ("- Bombing: 15 points a mission, after recon, on an enemy region within 3 steps "
            "of yours: the first of its factory, rail, fort loses a level; its units as "
            "RESEARCH says.") in lines
    assert ("type cost men oil/steel build_turns attack defense speed sight max attack by "
            "terrain") in lines


@pytest.mark.parametrize("fog, memory, keys", [
    (True, True, "eight"), (True, False, "eight"), (False, True, "six"), (False, False, "six")])
def test_bomb_in_orders_format(fog, memory, keys):
    game_map, settings, state = scene(fog=fog, memory=memory)
    lines = brief(game_map, settings, state).static_text().splitlines()
    head = ("The orders object you pass to submit_orders has exactly these" if memory
            else "Reply with one JSON object with exactly these")
    assert f"{head} {keys} keys (the ids here are only an example):" in lines
    capital = game_map.nations[1].capital
    example = f' "bomb": [{{"region": "{capital}"}}],'
    # Right after recon with fog, after builds without, as in the schema.
    before = ' "recon"' if fog else ' "builds"'
    index = lines.index(example)
    assert lines[index - 1].startswith(before)
    if fog:
        assert "- recon, bomb: target region ids. [] flies none." in lines
    else:
        assert "- bomb: enemy region ids. [] flies none." in lines
    assert ("- research: null keeps your allocation, an object replaces it (missing "
            "fields 0).") in lines


def test_the_static_text_never_names_the_current_radius_or_missions():
    game_map, settings, state = scene()
    a, _ = ids(game_map)
    before = brief(game_map, settings, state).static_text()
    with_aviation(state, a, 3)
    assert brief(game_map, settings, state).static_text() == before


# ---------------------------------------------------------------------------
# Briefing: last turn's events (14.4, 14.5)
# ---------------------------------------------------------------------------

def bombing_events(a, b):
    return [
        bombing(b, a, "r07", "factory", 1),
        bombing(a, b, "r17", "rail", 0),
        bombing(a, b, "r21"),
        bombing(a, b, "r15", "fort", 1, units=["u20", "u21"], strength=1.5),
        {"type": "unit_destroyed", "unit": "u21", "nation": b, "unit_type": "infantry",
         "region": "r15", "cause": "bombing"},
    ]


@pytest.mark.parametrize("fog", [True, False])
def test_bombing_lines_for_the_bomber_and_the_bombed(fog):
    game_map, settings, state = scene(fog=fog, memory=fog)
    a, b = ids(game_map)
    state.turn = 1
    events = bombing_events(a, b)
    for nation in (a, b):
        beliefs = update_beliefs(None, state, game_map, CATALOG, settings, events)
        briefing = brief(game_map, settings, state, nation=nation, record=record_of(*events),
                         beliefs=beliefs)
        shown = briefing.situation["last_turn"]["events"]
        assert [e["type"] for e in shown] == ["bombing"] * 4 + ["unit_destroyed"]
        text = briefing.situation_text()
        past = past_turn_text(state, game_map, CATALOG, settings, nation, record_of(*events),
                              beliefs)
        for out in (text, past):
            if nation == a:
                assert "- Valmark bombed your r07 Draawyn: factory now 1." in out
                assert "- You bombed r17 Oraport: rail destroyed." in out
                assert "- You bombed r21 Belvehaven: nothing to hit." in out
                assert ("- You bombed r15 Norromark: fort now 1; u20 u21 lost 1.5 strength."
                        in out)
                assert "- Enemy lost u21 infantry in r15: destroyed by bombing." in out
            else:
                assert "- You bombed r07 Draawyn: factory now 1." in out
                assert "- Ardenia bombed your r17 Oraport: rail destroyed." in out
                assert "- Ardenia bombed your r21 Belvehaven: nothing to hit." in out
                assert ("- Ardenia bombed your r15 Norromark: fort now 1; u20 u21 lost 1.5 "
                        "strength.") in out
                assert "- You lost u21 infantry in r15: destroyed by bombing." in out


def test_a_bombing_that_hits_only_units_does_not_say_nothing_to_hit():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    state.turn = 1
    events = [bombing(a, b, "r15", units=["u20", "u21"], strength=1.5)]
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, events)
    text = brief(game_map, settings, state, nation=a, record=record_of(*events),
                 beliefs=beliefs).situation_text()
    assert "- You bombed r15 Norromark: u20 u21 lost 1.5 strength." in text
    assert "nothing to hit" not in text


def test_a_bombing_reveals_only_the_minimum_under_fog():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    with_aviation(state, a, 3)
    state.nations[a].tech["armor"] = TechState(2, 0)
    state.turn = 1
    events = [bombing(a, b, "r21")]
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, events)
    briefing = brief(game_map, settings, state, nation=b, record=record_of(*events),
                     beliefs=beliefs)
    assert briefing.situation["enemy_tech_min"] == {"aviation": {"level": 2, "seen_turn": 1}}
    tech_line = next(line for line in briefing.situation_text().splitlines()
                     if line.startswith("TECH"))
    assert tech_line.endswith("Enemy at least: aviation 2 (turn 1).")


def test_bombing_events_never_reach_a_tech_off_digest():
    game_map, settings, state = scene(tech=False)
    a, b = ids(game_map)
    state.turn = 1
    events = [bombing(a, b, "r21")]
    briefing = brief(game_map, settings, state, record=record_of(*events))
    assert briefing.situation["last_turn"]["events"] == []


# ---------------------------------------------------------------------------
# Schemas, tool specs, shape recovery (14.2)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog", [False, True])
def test_tool_specs_carry_bomb_where_the_schema_has_it(fog):
    schema = tool_specs(fog, True, FIELDS)[-1]["input_schema"]
    assert schema == orders_schema(fog, True, FIELDS)
    keys = list(schema["properties"])
    assert keys.index("bomb") == keys.index("recon" if fog else "builds") + 1
    assert "bomb" in schema["required"]
    assert ollama_tools(fog, True, FIELDS)[-1]["function"]["parameters"] == schema
    # A stage A catalog (no aviation) keeps its schema: no bomb (14.2, 14.8).
    stage_a = tool_specs(fog, True, STAGE_A_FIELDS)[-1]["input_schema"]
    assert stage_a == orders_schema(fog, True, STAGE_A_FIELDS)
    assert "bomb" not in stage_a["properties"]
    for economy in (False, True):
        assert "bomb" not in tool_specs(fog, economy)[-1]["input_schema"]["properties"]
        assert "bomb" not in json.dumps(ollama_tools(fog, economy))


def test_the_ollama_leader_sends_bomb_in_its_format():
    from test_local_leader import MODEL, FakeOllama
    from frontlines.leaders.local import OllamaLeader

    fake = FakeOllama()
    try:
        leader = OllamaLeader(MODEL, "ardenia", host=fake.host)
        body = leader.request(brief(*scene(memory=False)), 8192)
        assert "bomb" in body["format"]["properties"]
    finally:
        fake.stop()


def test_bomb_sent_as_a_json_string_is_decoded():
    sess = ToolSession(brief(*scene()))
    outcome = sess.call("submit_orders", {"unit_orders": [], "builds": [], "recon": [],
                                          "bomb": '[{"region": "r21"}]', "commentary": ""})
    assert outcome.orders["bomb"] == [{"region": "r21"}]
    # Items are passed on as they came, for validation.
    outcome = ToolSession(brief(*scene())).call(
        "submit_orders", {"unit_orders": [], "builds": [], "bomb": ["r21"], "commentary": ""})
    assert outcome.orders["bomb"] == ["r21"]


# ---------------------------------------------------------------------------
# A stage A run (tech on, no aviation in its catalog) is unchanged
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog, memory", [(True, True), (True, False), (False, True),
                                         (False, False)])
def test_a_stage_a_briefing_has_no_aviation(fog, memory):
    game_map, settings, state = scene(fog=fog, memory=memory, catalog=STAGE_A)
    a, b = ids(game_map)
    state.turn = 1
    events = [{"type": "recon", "nation": a, "region": "r25", "cost": 8}] if fog else []
    beliefs = update_beliefs(None, state, game_map, STAGE_A, settings, events)
    briefing = brief(game_map, settings, state, record=record_of(*events), beliefs=beliefs,
                     catalog=STAGE_A)
    texts = (briefing.static_text() + briefing.situation_text()
             + json.dumps(briefing.static) + json.dumps(briefing.situation))
    for word in ("aviation", "bomb", "Bombing", "eight keys"):
        assert word not in texts
    keys = {(True, True): "seven", (True, False): "seven", (False, True): "five",
            (False, False): "five"}[(fog, memory)]
    assert f"exactly these {keys} keys" in briefing.static_text()
    assert ("RESEARCH (levels 1/2/3 of each field: year 1925/1933/1940, base cost "
            "300/600/1000)") in briefing.static_text()
    assert list(briefing.static["tech"]["fields"]) == list(STAGE_A_FIELDS)


def test_the_bombing_rule_says_after_builds_without_fog():
    """Review of stage B: a game without fog has no recon to come after."""
    from frontlines.briefing import _bombing_rule_line
    rules = {"bomb_cost": 15, "bomb_range": 3}
    assert "after recon," in _bombing_rule_line(rules, True)
    assert "after builds," in _bombing_rule_line(rules, False)
