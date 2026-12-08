"""Phase 5 stage A, part A2: research in the briefing, the orders schema and
tool specs, the leaders' schemas and the shape recovery of ``research``
(docs/contracts.md 13.5, 13.7 and 13.8).

Since stage B the default catalog has a fifth field, ``aviation``, and some
tech wording is shorter with it (contracts 14.5). Tests of stage A's exact
static wording use ``STAGE_A``, the catalog of a run begun in stage A (no
aviation, no bomb rules), whose briefing is unchanged."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from frontlines.briefing import TECH_RULES, build_briefing, past_turn_text
from frontlines.fog import update_beliefs
from frontlines.leaders.base import LeaderResult
from frontlines.leaders.local import estimate_prompt_tokens, ollama_tools
from frontlines.leaders.tools import ToolSession, tech_fields_of, tool_specs
from frontlines.mapgen import generate_map
from frontlines.model import Catalog, Settings, TechState, load_default_catalog
from frontlines.orders import orders_schema, validate_orders
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
FIELDS = ("armor", "artillery", "aviation", "industry", "infantry")


def stage_a_catalog() -> Catalog:
    """The catalog a run begun in stage A has: no aviation, no bomb rules,
    no research grant."""
    data = load_default_catalog().to_dict()
    del data["tech"]["fields"]["aviation"]
    for key in ("bomb_cost", "bomb_range", "research_grant"):
        del data["rules"][key]
    return Catalog.from_dict(data)


STAGE_A = stage_a_catalog()


def scene(tech=True, fog=True, memory=True, economy=True, seed=42, catalog=None, **extra):
    game_map = generate_map(seed, 30, economy=economy, geography=True)
    settings = Settings(seed=seed, fog=fog, memory=memory, economy=economy, supply=economy,
                        tech=tech, **extra)
    state = initial_state(game_map, catalog or CATALOG, settings)
    return game_map, settings, state


def brief(game_map, settings, state, nation=None, record=None, beliefs="fresh",
          catalog=CATALOG):
    nation = nation or game_map.nations[0].id
    if beliefs == "fresh":
        beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    return build_briefing(state, game_map, catalog, settings, nation, record, beliefs=beliefs)


def ids(game_map):
    return game_map.nations[0].id, game_map.nations[1].id


# ---------------------------------------------------------------------------
# Tech off: exactly as before phase 5
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog, economy", [(True, True), (False, True), (True, False),
                                          (False, False)])
def test_a_tech_off_briefing_is_the_one_of_the_stripped_catalog(fog, economy):
    game_map, settings, state = scene(tech=False, fog=fog, economy=economy)
    # tech=True with the economy off is not in play either (uses_tech).
    settings_on_no_eco = replace(settings, tech=True) if not economy else settings
    stripped = CATALOG.for_settings(settings)
    for s in (settings, settings_on_no_eco):
        beliefs = update_beliefs(None, state, game_map, CATALOG, s, [])
        full = build_briefing(state, game_map, CATALOG, s, game_map.nations[0].id, None,
                              beliefs=beliefs)
        bare = build_briefing(state, game_map, stripped, s, game_map.nations[0].id, None,
                              beliefs=update_beliefs(None, state, game_map, stripped, s, []))
        assert full.static == bare.static and full.situation == bare.situation
        assert full.static_text() == bare.static_text()
        assert full.situation_text() == bare.situation_text()
        assert "tech" not in full.static
        for key in ("tech", "research", "enemy_tech_min"):
            assert key not in full.situation
        assert not any(rule in full.static["rules"] for rule in TECH_RULES)
        assert all("requires" not in u and "field" not in u
                   for u in full.static["unit_types"].values())
        assert "medium_tank" not in full.static["unit_types"]
        text = full.static_text() + full.situation_text()
        assert "TECH" not in text and "RESEARCH" not in text and "research" not in text
        for nid, entry in beliefs.items():
            assert "enemy_tech_min" not in entry


def test_tech_off_schemas_and_tool_specs_are_unchanged():
    for fog in (False, True):
        for economy in (False, True):
            assert orders_schema(fog, economy, ()) == orders_schema(fog, economy)
            assert tool_specs(fog, economy, ()) == tool_specs(fog, economy)
            assert ollama_tools(fog, economy, ()) == ollama_tools(fog, economy)
            assert "research" not in json.dumps(tool_specs(fog, economy))
    game_map, settings, state = scene(tech=False)
    assert tech_fields_of(brief(game_map, settings, state).static) == ()


# ---------------------------------------------------------------------------
# The dicts
# ---------------------------------------------------------------------------

def test_static_dict_with_tech():
    game_map, settings, state = scene()
    static = brief(game_map, settings, state).static
    assert list(static)[-1] == "tech"
    assert static["tech"] == {"fields": {fid: CATALOG.tech[fid].to_dict() for fid in FIELDS}}
    assert list(static["tech"]["fields"]) == list(FIELDS)
    assert static["tech"]["fields"]["industry"]["levels"][1] == {
        "year": 1933, "cost": 600, "production_bonus": 0.1, "factory_max_level": 3}
    units = static["unit_types"]
    assert units["medium_tank"]["requires"] == {"armor": 1}
    assert units["heavy_tank"]["requires"] == {"armor": 3}
    assert units["tank"]["field"] == "armor" and "requires" not in units["tank"]
    assert units["infantry"]["field"] == "infantry"
    assert "field" not in units["cavalry"] and "requires" not in units["cavalry"]
    for key in TECH_RULES:
        assert static["rules"][key] == CATALOG.rule(key)
    assert tech_fields_of(static) == FIELDS


def test_static_rules_fill_in_tech_defaults():
    rules = {k: v for k, v in CATALOG.rules.items() if not k.startswith("tech_")}
    catalog = replace(CATALOG, rules=rules)
    game_map, settings, state = scene()
    static = build_briefing(state, game_map, catalog, settings, game_map.nations[0].id,
                            None).static
    assert static["rules"]["tech_early_mult_per_year"] == 0.3
    assert static["rules"]["tech_certain_mult"] == 1.5


def test_situation_dict_with_tech_on_turn_one():
    game_map, settings, state = scene()
    sit = brief(game_map, settings, state).situation
    assert list(sit)[-3:] == ["tech", "research", "enemy_tech_min"]
    # 1918 is seven years before 1925: 300 * (100 + 30 * 7) / 100 = 930.
    assert sit["tech"] == {fid: {"level": 0, "progress": 0, "price": 930} for fid in FIELDS}
    assert sit["research"] == {}
    assert sit["enemy_tech_min"] == {}
    json.dumps(sit, allow_nan=False)


def levelled(state, a, b):
    state.nations[a].tech = {"armor": TechState(1, 40), "artillery": TechState(0, 0),
                             "industry": TechState(3, 0), "infantry": TechState(0, 0)}
    state.nations[a].research = {"armor": 12}
    state.nations[b].tech = {"armor": TechState(2, 0), "artillery": TechState(0, 0),
                             "industry": TechState(1, 0), "infantry": TechState(0, 0)}
    state.date = "1930-01"


def test_situation_dict_prices_levels_and_the_enemy_with_fog_off():
    game_map, settings, state = scene(fog=False, memory=False)
    a, b = ids(game_map)
    levelled(state, a, b)
    sit = brief(game_map, settings, state, beliefs=None).situation
    # armor 2 (1933) in 1930: 600 * 190% = 1140; industry is at its top level.
    assert sit["tech"]["armor"] == {"level": 1, "progress": 40, "price": 1140}
    assert sit["tech"]["industry"] == {"level": 3, "progress": 0, "price": None}
    assert sit["tech"]["infantry"]["price"] == 150      # 1925's level, 1930: 50% floor
    assert sit["research"] == {"armor": 12}
    assert sit["enemy_tech_min"] == {"armor": {"level": 2, "seen_turn": 0},
                                     "industry": {"level": 1, "seen_turn": 0}}


def test_income_includes_the_industry_bonus_as_far_as_it_is_known():
    for fog in (False, True):
        game_map, settings, state = scene(fog=fog, memory=fog)
        a, b = ids(game_map)
        base = brief(game_map, settings, state).situation["nations"]
        levelled(state, a, b)
        sit = brief(game_map, settings, state).situation
        assert sit["nations"][a]["income"] == base[a]["income"] * 130 // 100
        if fog:
            # Nothing seen yet: the enemy's industry is not known.
            assert sit["nations"][b]["income"] == base[b]["income"]
            beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [])
            beliefs[a]["enemy_tech_min"] = {"industry": {"level": 2, "seen_turn": 0}}
            sit = brief(game_map, settings, state, beliefs=beliefs).situation
            assert sit["nations"][b]["income"] == base[b]["income"] * 120 // 100
        else:
            assert sit["nations"][b]["income"] == base[b]["income"] * 110 // 100


def test_enemy_minimums_under_fog_come_from_beliefs_and_bad_entries_are_skipped():
    game_map, settings, state = scene()
    a, b = ids(game_map)
    beliefs = update_beliefs(None, state, game_map, CATALOG, settings, [])
    beliefs[a]["enemy_tech_min"] = {
        "armor": {"level": 1, "seen_turn": 0}, "nonsense": {"level": 2, "seen_turn": 0},
        "infantry": {"level": True, "seen_turn": 0}, "artillery": "x"}
    sit = brief(game_map, settings, state, beliefs=beliefs).situation
    assert sit["enemy_tech_min"] == {"armor": {"level": 1, "seen_turn": 0}}
    text = brief(game_map, settings, state, beliefs=beliefs).situation_text()
    assert "Enemy at least: armor 1 (turn 0)." in text
    # A stage A run keeps its wording.
    text = brief(game_map, settings, state, beliefs=beliefs, catalog=STAGE_A).situation_text()
    assert "Enemy at least (units seen): armor 1 (turn 0)." in text


# ---------------------------------------------------------------------------
# The texts
# ---------------------------------------------------------------------------

def test_static_text_with_tech():
    # Stage A's wording, as a run begun in stage A still gets it; the default
    # catalog's (with aviation) is in test_aviation_briefing.py.
    game_map, settings, state = scene(catalog=STAGE_A)
    text = brief(game_map, settings, state, catalog=STAGE_A).static_text()
    lines = text.splitlines()
    assert ("RESEARCH (levels 1/2/3 of each field: year 1925/1933/1940, base cost "
            "300/600/1000)") in lines
    assert "armor: medium_tank | +10% power: tank medium_tank heavy_tank | heavy_tank" in lines
    assert "artillery: howitzer | antitank | sp_gun" in lines
    assert ("industry: income +10% | income +10%, factories to level 3 | income +10%"
            in lines)
    assert "infantry: motorized | machinegun | mechanized" in lines
    assert ("- Research: your allocation (points a turn per field) stands until replaced and "
            "is paid after builds, constructions and recon. Price: base cost +30%/year before "
            "the level's year, -10%/year after, min 50%. Progress >= price: 50% a turn to gain "
            "it, sure at 150%.") in lines
    # UNIT TYPES: one type a line; a terrain list shared with tank is "as tank".
    assert ("type cost men oil/steel build_turns attack defense speed sight max attack "
            "multiplier by terrain") in lines
    assert "medium_tank 38 6 3/3 3 10 6 2 1 14 as tank" in lines
    assert "heavy_tank 55 6 4/5 4 14 9 2 1 18 as tank" in lines
    assert "tank 30 6 2/2 3 8 5 2 1 12 forest 0.7, hills 0.7, mountains 0.4, urban 0.6" in lines
    assert "sp_gun 40 6 2/3 3 12 3 2 1 8 forest 0.8, mountains 0.6" in lines
    # ORDERS FORMAT, memory variant.
    assert ("The orders object you pass to submit_orders has exactly these seven keys (the ids "
            "here are only an example):") in lines
    assert ' "research": {"armor": 10},' in lines
    assert ("- research: points a turn per field; null keeps your allocation, an object "
            "replaces it, missing fields are 0.") in lines


def test_orders_format_research_line_without_memory_or_fog():
    # With aviation (stage B) there is one more key, bomb, and a shorter line.
    for catalog, fog, keys, start in (
            (CATALOG, False, "six", "- research: null keeps your allocation"),
            (CATALOG, True, "eight", "- research: null keeps your allocation"),
            (STAGE_A, False, "five", "- research: points a turn per field"),
            (STAGE_A, True, "seven", "- research: points a turn per field")):
        game_map, settings, state = scene(fog=fog, memory=False)
        lines = brief(game_map, settings, state, catalog=catalog).static_text().splitlines()
        assert (f"Reply with one JSON object with exactly these {keys} keys (the ids here are "
                "only an example):") in lines
        assert ' "research": {"armor": 10},' in lines
        assert any(line.startswith(start) for line in lines)


def test_the_tech_line_on_turn_one():
    game_map, settings, state = scene()
    lines = brief(game_map, settings, state).situation_text().splitlines()
    assert ("TECH: armor 0, artillery 0, aviation 0, industry 0, infantry 0; next level 930 "
            "each. Enemy at least: none.") in lines
    lines = brief(*scene(catalog=STAGE_A), catalog=STAGE_A).situation_text().splitlines()
    assert ("TECH: armor 0, artillery 0, industry 0, infantry 0; next level 930 each. "
            "Enemy at least (units seen): none.") in lines
    game_map, settings, state = scene(fog=False, memory=False)
    lines = brief(game_map, settings, state).situation_text().splitlines()
    assert ("TECH: armor 0, artillery 0, aviation 0, industry 0, infantry 0; next level 930 "
            "each. Enemy: all 0.") in lines


def test_the_tech_line_with_progress_allocation_and_a_top_level():
    game_map, settings, state = scene(fog=False, memory=False)
    a, b = ids(game_map)
    levelled(state, a, b)
    lines = brief(game_map, settings, state).situation_text().splitlines()
    assert ("TECH (level progress/price +points a turn): armor 1 40/1140 +12, artillery 0, "
            "industry 3 top, infantry 0; next level 150 each. Enemy: armor 2, industry 1."
            in lines)
    state.nations[a].tech["artillery"] = TechState(2, 0)
    lines = brief(game_map, settings, state).situation_text().splitlines()
    tech_line = next(line for line in lines if line.startswith("TECH"))
    assert "; next level artillery 4000, infantry 150." in tech_line
    state.nations[a].tech["artillery"] = TechState(1, 5)
    tech_line = next(line for line in brief(game_map, settings, state).situation_text()
                     .splitlines() if line.startswith("TECH"))
    assert "artillery 1 5/" in tech_line and "; infantry next level 150." in tech_line


EVENTS = [
    {"type": "research_set", "nation": "ardenia", "research": {"armor": 10, "industry": 5}},
    {"type": "research", "nation": "ardenia", "spent": {"armor": 10, "industry": 5}},
    {"type": "tech_breakthrough", "nation": "ardenia", "field": "armor", "level": 1},
    {"type": "research_set", "nation": "valmark", "research": {}},
    {"type": "research", "nation": "valmark", "spent": {"infantry": 3}},
    {"type": "tech_breakthrough", "nation": "valmark", "field": "infantry", "level": 2},
]


def record_with_events():
    return {"turn": 1, "events": [dict(e) for e in EVENTS], "rejections": {}, "leaders": {}}


@pytest.mark.parametrize("fog", [True, False])
def test_research_events_are_shown_only_to_their_own_nation(fog):
    game_map, settings, state = scene(fog=fog, memory=fog)
    state.turn = 1
    assert ids(game_map) == ("ardenia", "valmark")
    for nation, enemy in (("ardenia", "valmark"), ("valmark", "ardenia")):
        b = brief(game_map, settings, state, nation=nation, record=record_with_events())
        events = b.situation["last_turn"]["events"]
        assert [e["type"] for e in events] == ["research_set", "research", "tech_breakthrough"]
        assert all(e["nation"] == nation for e in events)
        text = b.situation_text()
        past = past_turn_text(state, game_map, CATALOG, settings, nation, record_with_events(),
                              update_beliefs(None, state, game_map, CATALOG, settings, []))
        for shown in (text, past):
            if nation == "ardenia":
                assert "- Your research allocation is now armor 10, industry 5 a turn." in shown
                assert "- Breakthrough: you reached armor 1." in shown
                assert "infantry 2" not in shown
            else:
                assert "- Your research allocation is now nothing a turn." in shown
                assert "- Breakthrough: you reached infantry 2." in shown
                assert "armor 1." not in shown and "armor 10" not in shown
            assert "spent" not in shown


def test_research_events_never_reach_a_tech_off_digest():
    game_map, settings, state = scene(tech=False)
    state.turn = 1
    b = brief(game_map, settings, state, nation="ardenia", record=record_with_events())
    assert b.situation["last_turn"]["events"] == []


class _Researching:
    kind = "stub"
    model = None

    def __init__(self):
        self.briefings = []

    def take_turn(self, briefing, deadline_s):
        self.briefings.append(briefing)
        orders = {"unit_orders": [], "builds": [], "commentary": "",
                  "research": {"industry": 5} if briefing.turn == 1 else None}
        return LeaderResult(orders=orders)


def test_a_tech_run_briefs_cleanly_and_its_static_text_never_changes(tmp_path):
    game_map = generate_map(5, 10, economy=True)
    nations = [nation.id for nation in game_map.nations]
    settings = Settings(seed=5, max_turns=4, fog=True, memory=True, economy=True, tech=True,
                        start_date="1925-01", months_per_turn=6)
    specs = {nation: {"kind": "scripted", "strategy": "turtle"} for nation in nations}
    leaders = {nation: _Researching() for nation in nations}
    run_dir = create_run(tmp_path, "tech", game_map, CATALOG, settings, specs)
    run_game(run_dir, leaders)
    for nation in nations:
        briefings = leaders[nation].briefings
        assert len(briefings) == 4
        assert len({b.static_text() for b in briefings}) == 1
        assert len({json.dumps(b.static) for b in briefings}) == 1
        assert briefings[1].situation["research"] == {"industry": 5}
        assert briefings[1].situation["tech"]["industry"]["progress"] == 25    # 5 paid, 20 granted
        assert any("Your research allocation is now industry 5 a turn." in line
                   for line in briefings[1].situation_text().splitlines())
        for b in briefings:
            json.dumps(b.situation, allow_nan=False)
    assert run_dir.read_turn(1)["record"]["rejections"].get(nations[0], []) == []


def test_tech_adds_little_to_a_turn_one_briefing():
    """Contracts 13.8, 14.5: the whole phase may add at most 415 tokens (by
    the Ollama leader's deliberately high estimate) to a turn-1 briefing on
    30 regions with geography, fog, memory, economy and supply. With stage
    B's aviation lines it measured 398 (static 358, situation 39), and the
    research grant (13.12) took it to 415; a stage A
    run's briefing still adds 342. The bound catches growth."""
    off = brief(*scene(tech=False))
    for catalog, bound in ((CATALOG, 415), (STAGE_A, 345)):
        on = brief(*scene(tech=True, catalog=catalog), catalog=catalog)
        added = (estimate_prompt_tokens(on.static_text(), on.situation_text())
                 - estimate_prompt_tokens(off.static_text(), off.situation_text()))
        assert 0 < added <= bound


# ---------------------------------------------------------------------------
# Schema, tool specs and the leaders' requests
# ---------------------------------------------------------------------------

def test_schema_and_tool_spec_with_tech_fields():
    for fog in (False, True):
        schema = tool_specs(fog, True, FIELDS)[-1]["input_schema"]
        assert schema == orders_schema(fog, True, FIELDS)
        research = schema["properties"]["research"]
        assert research["type"] == ["object", "null"]
        assert research["required"] == list(FIELDS)
        assert research["additionalProperties"] is False
        assert research["properties"] == {fid: {"type": "integer"} for fid in FIELDS}
        assert "research" in schema["required"]
        keys = list(schema["properties"])
        assert keys.index("research") == keys.index("construct") + 1
    # The other tools are the same with or without tech.
    assert tool_specs(True, True, FIELDS)[:-1] == tool_specs(True, True)[:-1]
    assert ollama_tools(True, True, FIELDS)[-1]["function"]["parameters"] == orders_schema(
        True, True, FIELDS)


def test_the_ollama_leader_sends_the_tech_schema():
    from test_local_leader import MODEL, FakeOllama
    from frontlines.leaders.local import OllamaLeader

    fake = FakeOllama()
    try:
        leader = OllamaLeader(MODEL, "ardenia", host=fake.host)
        game_map, settings, state = scene(memory=False)
        b = brief(game_map, settings, state)
        body = leader.request(b, 8192)
        assert body["format"] == orders_schema(True, True, FIELDS)
        b_off = brief(*scene(tech=False, memory=False))
        assert leader.request(b_off, 8192)["format"] == orders_schema(True, True)
    finally:
        fake.stop()


def test_the_claude_leader_sends_the_tech_schema_and_tools():
    from test_claude_leader import MODEL, FakeClient
    import anthropic
    from frontlines.leaders.claude import ClaudeLeader

    for memory in (False, True):
        fake = FakeClient(anthropic.CredentialsError("no"))
        b = brief(*scene(memory=memory))
        ClaudeLeader(MODEL, "ardenia", client=fake).take_turn(b, 60.0)
        (kwargs,) = fake.messages.calls
        if memory:
            submit = kwargs["tools"][-1]
            assert submit["strict"] is True
            assert submit["input_schema"] == orders_schema(True, True, FIELDS)
        else:
            assert kwargs["output_config"]["format"]["schema"] == orders_schema(
                True, True, FIELDS)


# ---------------------------------------------------------------------------
# Shape recovery of research in submit_orders
# ---------------------------------------------------------------------------

def session(tech=True):
    return ToolSession(brief(*scene(tech=tech)))


def submitted(sess, research):
    outcome = sess.call("submit_orders", {"unit_orders": [], "builds": [], "research": research,
                                          "commentary": ""})
    assert outcome.orders is not None
    return outcome.orders["research"]


@pytest.mark.parametrize("sent, expected", [
    ({"armor": 10, "artillery": 0, "industry": 5, "infantry": 0},
     {"armor": 10, "artillery": 0, "industry": 5, "infantry": 0}),
    (None, None),
    ([{"field": "armor", "points": 10}, {"field": "industry", "points": 5}],
     {"armor": 10, "industry": 5}),
    ([{"armor": 10}, {"industry": "5"}], {"armor": 10, "industry": 5}),
    ({"armor": "10", "industry": " 5.0 "}, {"armor": 10, "industry": 5}),
    ({"Armor": 10, "INDUSTRY": 5}, {"armor": 10, "industry": 5}),
    ('{"armor": 10}', {"armor": 10}),
    ('[{"field": "Armor", "points": "7"}]', {"armor": 7}),
    ({"field": "armor", "points": 10}, {"armor": 10}),          # one object (review, 13.11)
])
def test_research_shapes_are_recovered(sent, expected):
    assert submitted(session(), sent) == expected


@pytest.mark.parametrize("sent", [
    {"armor": True},                         # never a number
    {"Armor": 10, "armor": 5},               # two keys for one field
    [{"field": "armor", "points": 1}, {"field": "armor", "points": 2}],
    [{"field": "armor", "points": 1}, 3],
    [{"field": "armor", "level": 1}],
    [],                                      # not {}: that would clear the allocation
    "lots",
    7,
    {"armor": "ten"},
    {"naval": 10},                           # not a field
])
def test_unrecoverable_research_is_passed_through(sent):
    assert submitted(session(), sent) == sent


def test_validation_rejects_what_recovery_passes_through():
    game_map, settings, state = scene()
    a = game_map.nations[0].id
    for bad in ({"armor": True}, "lots", {"naval": 10}):
        raw = {"unit_orders": [], "builds": [], "research": bad, "commentary": ""}
        valid, rejections = validate_orders(state, game_map, CATALOG, settings, a, raw)
        assert rejections and not valid.research


def test_without_tech_research_is_left_alone():
    sess = session(tech=False)
    assert submitted(sess, [{"field": "armor", "points": 10}]) == [
        {"field": "armor", "points": 10}]
    assert submitted(sess, '{"armor": 10}') == '{"armor": 10}'
