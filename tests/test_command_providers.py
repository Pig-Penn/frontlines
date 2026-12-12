"""Phase 6 stage A, the providers (contracts 17.6): ``tools.specs_for``, the
``command`` section in ``submit_orders``, schemas and tools read only through
``orders.schema_for`` / ``tools.specs_for``, and a general's turn on the
Claude and Ollama leaders.

No network and no model: the Claude leader talks to the mock transport of
``test_claude_leader`` and the Ollama leader to the fake server of
``test_local_leader``.

The briefings are built here, not by ``briefing.build_general_briefing``: a
real leader's ``static`` dict of a game with every rule on, changed as 17.9
says (``command`` added for a leader with a staff; ``role`` and the cut keys
for a general), in a ``Briefing`` whose two texts are fixed. The providers
read nothing of a briefing but its ``static`` dict and its two texts, so the
tests do not depend on how those texts are rendered.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, replace

import httpx2
import pytest

from frontlines.briefing import Briefing, build_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders import claude as claude_module
from frontlines.leaders import local as local_module
from frontlines.leaders import tools as tools_module
from frontlines.leaders.base import LeaderResult
from frontlines.leaders.local import CONTEXT_SIZES, REASON_NO_FIT, OllamaLeader
from frontlines.leaders.tools import TOOL_NAMES, ToolSession, specs_for, tool_specs
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.orders import (
    GENERAL_ORDERS_JSON_SCHEMA,
    ORDERS_JSON_SCHEMA,
    orders_schema,
    schema_for,
)
from frontlines.setup import initial_state
from test_claude_leader import MODEL as CLAUDE_MODEL
from test_claude_leader import (
    USAGE,
    Script,
    Server,
    error,
    expected_cost,
    leader_for,
    message,
    ok,
    raises,
    step,
    thinking,
)
from test_claude_leader import call as use
from test_local_leader import MODEL as OLLAMA_MODEL
from test_local_leader import FakeOllama, assert_missed, reply, script, tool_reply
from test_local_leader import call as fn
from test_local_leader import leader as ollama_leader

ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
OLLAMA_USAGE = {**ZERO_USAGE, "input_tokens": 3913, "output_tokens": 215}

COMMAND = [
    {"general": "Voss", "action": "assign", "unit_ids": ["u3", "u7"],
     "directive": "Take r13, then hold it."},
    {"general": None, "action": "assign", "unit_ids": ["u9"], "directive": None},
    {"general": "Kern", "action": "dismiss", "unit_ids": [], "directive": None},
]
LEADER_ORDERS = {
    "unit_orders": [{"unit_ids": ["u1"], "action": "move", "target": "r09"}],
    "fleet": [], "builds": [], "recon": [], "bomb": [], "construct": [], "research": None,
    "command": COMMAND, "message": "", "commentary": "Voss takes the north.",
}
GENERAL_ORDERS = {
    "unit_orders": [{"unit_ids": ["u3", "u11"], "action": "move", "target": "r13"},
                    {"unit_ids": ["u7"], "action": "hold", "target": None}],
    "report": "Attacking r13 from r10 with two divisions. I need artillery.",
}
# What 17.9 leaves out of a general's static dict.
GENERAL_CUT = ("doc_max_count", "doc_max_chars", "command", "tech", "navy", "ship_types",
               "sea_zones", "islands")


# ---------------------------------------------------------------------------
# Briefings
# ---------------------------------------------------------------------------

@dataclass
class FixedBriefing(Briefing):
    """A ``Briefing`` whose two texts are given, not rendered."""
    static_words: str = "STANDING BRIEFING\nThe rules, the same on every turn."
    situation_words: str = "TURN 4 OF 30\nThe situation of this turn."

    def static_text(self) -> str:
        return self.static_words

    def situation_text(self) -> str:
        return self.situation_words


@pytest.fixture(scope="module")
def full():
    """A leader's turn-1 briefing of a 30-region game with fog, memory, the
    economy, supply, tech and the navy on, and command off."""
    game_map = generate_map(42, 30, geography=True, economy=True, navy=True)
    settings = Settings(seed=42, fog=True, memory=True, economy=True, supply=True, tech=True,
                        navy=True)
    catalog = load_default_catalog()
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    result = build_briefing(state, game_map, catalog, settings, game_map.nations[0].id, None,
                            beliefs=beliefs)
    assert result.static["memory"] is True and result.static["navy"] is True
    assert "command" not in result.static and "role" not in result.static
    return result


def fixed(source: Briefing, static: dict, **over) -> FixedBriefing:
    return FixedBriefing(nation_id=source.nation_id, turn=4, static=static,
                         situation=source.situation, **over)


def staff_static(full: Briefing, **over) -> dict:
    """The leader's static dict of a nation with a staff (17.9)."""
    return {**copy.deepcopy(full.static), "command": {"upkeep": 4}, **over}


def general_static(full: Briefing, **over) -> dict:
    """A general's static dict (17.9): the leader's with ``role`` added,
    ``memory`` false and the keys of ``GENERAL_CUT`` taken out."""
    static = {key: value for key, value in copy.deepcopy(full.static).items()
              if key not in GENERAL_CUT}
    return {**static, "role": "general", "memory": False, **over}


@pytest.fixture
def staff(full):
    """A leader with a staff, memory on, one document."""
    return fixed(full, staff_static(full),
                 documents={"war plan": {"text": "Take r09.", "written_turn": 2}})


@pytest.fixture
def staff_no_memory(full):
    return fixed(full, staff_static(full, memory=False))


@pytest.fixture
def general(full):
    return fixed(full, general_static(full),
                 static_words="STANDING BRIEFING FOR A GENERAL\nThe same for every general.",
                 situation_words="TURN 4 OF 30\nYOUR COMMAND\nGeneral Voss (g1).")


@pytest.fixture
def ollama():
    fake = FakeOllama()
    yield fake
    fake.stop()


@pytest.fixture(autouse=True)
def fresh_contexts():
    OllamaLeader._contexts.clear()
    yield
    OllamaLeader._contexts.clear()


def general_message(orders=None, **kwargs) -> dict:
    """A Claude reply holding a general's orders as its text."""
    text = json.dumps(GENERAL_ORDERS if orders is None else orders)
    return message(content=[{"type": "thinking", "thinking": "", "signature": "sig"},
                            {"type": "text", "text": text}], **kwargs)


def general_reply(**kwargs) -> dict:
    """An Ollama reply holding a general's orders as its content."""
    return reply(content=json.dumps(GENERAL_ORDERS), **kwargs)


def functions(specs: list[dict]) -> list[dict]:
    return [{"type": "function",
             "function": {"name": spec["name"], "description": spec["description"],
                          "parameters": spec["input_schema"]}} for spec in specs]


# ---------------------------------------------------------------------------
# tools.specs_for
# ---------------------------------------------------------------------------

FIELDS = ("armor", "artillery", "aviation", "industry", "infantry", "naval")
FLAG_STATICS = [
    ({}, (False,)),
    ({"fog": True}, (True,)),
    ({"fog": False, "economy": True}, (False, True)),
    ({"fog": True, "economy": True, "tech": {"fields": {f: {} for f in FIELDS}}},
     (True, True, FIELDS)),
    ({"fog": True, "economy": True, "tech": {"fields": {f: {} for f in FIELDS}}, "navy": True},
     (True, True, FIELDS, True)),
    ({"role": "leader", "fog": True, "memory": True}, (True,)),
]


@pytest.mark.parametrize("static, flags", FLAG_STATICS)
def test_specs_for_without_command_is_tool_specs(static, flags):
    assert specs_for(static) == tool_specs(*flags)


@pytest.mark.parametrize("junk", [None, "static", 7, ["fog"]])
def test_specs_for_something_that_is_no_dict_reads_every_flag_off(junk):
    assert specs_for(junk) == tool_specs(False)


def test_specs_for_a_real_leader_static(full):
    specs = specs_for(full.static)
    assert specs == tool_specs(True, True, FIELDS, True)
    assert "command" not in specs[-1]["input_schema"]["properties"]


@pytest.mark.parametrize("static, flags", FLAG_STATICS)
def test_specs_for_a_staff_puts_command_in_submit_orders(static, flags):
    with_staff = {**static, "command": {"upkeep": 4}}
    specs = specs_for(with_staff)
    plain = tool_specs(*flags)
    assert [spec["name"] for spec in specs] == list(TOOL_NAMES)
    assert specs[:-1] == plain[:-1]
    submit = specs[-1]
    assert {key: submit[key] for key in ("name", "description")} == {
        key: plain[-1][key] for key in ("name", "description")}
    assert submit["input_schema"] == schema_for(with_staff)
    keys = list(submit["input_schema"]["properties"])
    after = "message" if "message" in keys else "commentary"
    assert keys[keys.index("command") + 1] == after
    assert [key for key in keys if key != "command"] == list(
        plain[-1]["input_schema"]["properties"])
    assert submit["input_schema"]["required"] == keys


def test_specs_for_a_general_is_empty(full):
    assert specs_for({"role": "general"}) == []
    assert specs_for(general_static(full)) == []
    # Whatever else the dict says.
    assert specs_for(general_static(full, memory=True, command={"upkeep": 4},
                                    tech=full.static["tech"], navy=True)) == []


def test_specs_for_gives_a_fresh_copy_and_leaves_the_schema_alone(staff):
    schema = schema_for(staff.static)
    before = copy.deepcopy(schema)
    specs = specs_for(staff.static)
    assert specs[-1]["input_schema"] is not schema
    specs[-1]["input_schema"]["properties"]["command"]["items"]["required"].clear()
    specs[0]["description"] = "changed"
    assert schema_for(staff.static) == before
    assert specs_for(staff.static)[-1]["input_schema"] == before
    assert specs_for(staff.static)[0] == tool_specs(False)[0]


def test_tool_specs_itself_is_unchanged():
    for static, flags in FLAG_STATICS:
        submit = tool_specs(*flags)[-1]
        assert submit["input_schema"] == orders_schema(*flags)
        assert "command" not in submit["input_schema"]["properties"]
    assert tool_specs(False)[-1]["input_schema"] == ORDERS_JSON_SCHEMA


# ---------------------------------------------------------------------------
# ToolSession: command in submit_orders
# ---------------------------------------------------------------------------

def test_a_command_list_is_passed_on_as_it_came(staff):
    outcome = ToolSession(staff).call("submit_orders", copy.deepcopy(LEADER_ORDERS))
    assert not outcome.is_error and outcome.orders == LEADER_ORDERS
    # Items are not checked here: that is validate_orders' work.
    odd = {**LEADER_ORDERS, "command": [{"general": 7}, "Voss"]}
    assert ToolSession(staff).call("submit_orders", copy.deepcopy(odd)).orders == odd


def test_command_sent_as_a_json_string_is_parsed(staff):
    sent = {**LEADER_ORDERS, "command": json.dumps(COMMAND),
            "unit_orders": json.dumps(LEADER_ORDERS["unit_orders"])}
    before = copy.deepcopy(sent)
    outcome = ToolSession(staff).call("submit_orders", sent)
    assert not outcome.is_error and outcome.orders == LEADER_ORDERS
    assert sent == before                              # the arguments are not changed


def test_command_followed_by_stray_text_is_recovered(staff):
    sent = {**LEADER_ORDERS, "command": json.dumps(COMMAND) + ', "message": ""}'}
    assert ToolSession(staff).call("submit_orders", sent).orders == LEADER_ORDERS


def test_orders_swallowed_into_one_string_keep_their_command(staff):
    rest = {key: value for key, value in LEADER_ORDERS.items() if key != "unit_orders"}
    swallowed = (json.dumps(LEADER_ORDERS["unit_orders"]) + ", "
                 + json.dumps({**rest, "command": json.dumps(COMMAND)})[1:])
    outcome = ToolSession(staff).call("submit_orders", {"unit_orders": swallowed})
    assert outcome.orders == LEADER_ORDERS


def test_a_command_string_that_is_not_json_is_left_for_validation(staff):
    sent = {**LEADER_ORDERS, "command": "give Voss the north"}
    assert ToolSession(staff).call("submit_orders", sent).orders == sent


def test_without_a_staff_a_command_string_is_not_touched(full):
    # No ``command`` in the schema: the key is not one this session decodes,
    # and validate_orders rejects the string as it rejects any other.
    session = ToolSession(fixed(full, copy.deepcopy(full.static)))
    sent = {**LEADER_ORDERS, "command": json.dumps(COMMAND),
            "builds": json.dumps([{"unit_type": "infantry", "region": "r01", "count": 1}])}
    orders = session.call("submit_orders", sent).orders
    assert orders["command"] == json.dumps(COMMAND)
    assert orders["builds"] == [{"unit_type": "infantry", "region": "r01", "count": 1}]


def test_a_session_takes_its_keys_from_schema_for(staff, monkeypatch):
    seen = []

    def spy(static):
        seen.append(static)
        return {"type": "object", "properties": {"plans": {"type": "array"},
                                                 "commentary": {"type": "string"}}}
    monkeypatch.setattr(tools_module, "schema_for", spy)
    session = ToolSession(staff)
    assert seen == [staff.static]
    orders = session.call("submit_orders", {"plans": "[1, 2]", "unit_orders": "[]",
                                            "commentary": "[3]"}).orders
    assert orders == {"plans": [1, 2], "unit_orders": "[]", "commentary": "[3]"}


def test_research_is_still_recovered_beside_command(staff):
    sent = {**LEADER_ORDERS, "research": [{"field": "Armor", "points": "10"}],
            "command": json.dumps(COMMAND)}
    orders = ToolSession(staff).call("submit_orders", sent).orders
    assert orders["research"] == {"armor": 10} and orders["command"] == COMMAND


# ---------------------------------------------------------------------------
# The providers keep no flag helpers of their own
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("module", [claude_module, local_module])
def test_the_copied_flag_helpers_are_gone(module):
    for name in ("_fog", "_economy", "_tech_fields", "_navy", "orders_schema"):
        assert not hasattr(module, name), name
    assert module.GENERAL_MAX_TOKENS == 4000


SENTINEL = {"type": "object", "properties": {"only": {"type": "string"}},
            "required": ["only"], "additionalProperties": False}
SENTINEL_SPECS = [{"name": "submit_orders", "description": "The one tool.",
                   "input_schema": SENTINEL}]


def test_claude_reads_its_schema_and_tools_through_the_two_functions(staff, staff_no_memory,
                                                                     monkeypatch):
    seen = []
    monkeypatch.setattr(claude_module, "schema_for", lambda s: seen.append(s) or SENTINEL)
    monkeypatch.setattr(claude_module, "specs_for",
                        lambda s: seen.append(s) or copy.deepcopy(SENTINEL_SPECS))
    server = Server(ok(message(content=[{"type": "text", "text": '{"only": "x"}'}])))
    leader_for(server).take_turn(staff_no_memory, 120.0)
    assert server.body["output_config"]["format"] == {"type": "json_schema", "schema": SENTINEL}
    assert seen == [staff_no_memory.static]
    server = Script(step(use("t1", "submit_orders", {"only": "x"})))
    leader_for(server).take_turn(staff, 120.0)
    assert server.body["tools"] == [{**SENTINEL_SPECS[0], "strict": True}]
    assert seen[1:] == [staff.static]


def test_ollama_reads_its_schema_and_tools_through_the_two_functions(ollama, staff,
                                                                     staff_no_memory,
                                                                     monkeypatch):
    seen = []
    monkeypatch.setattr(local_module, "schema_for", lambda s: seen.append(s) or SENTINEL)
    monkeypatch.setattr(local_module, "specs_for",
                        lambda s: seen.append(s) or copy.deepcopy(SENTINEL_SPECS))
    ollama.chat = lambda body: (200, reply(content='{"only": "x"}'))
    ollama_leader(ollama).take_turn(staff_no_memory, 60.0)
    assert ollama.body["format"] == SENTINEL and "tools" not in ollama.body
    assert seen == [staff_no_memory.static]
    script(ollama, tool_reply(fn("submit_orders", {"only": "x"})))
    ollama_leader(ollama).take_turn(staff, 60.0)
    assert ollama.body["tools"] == functions(SENTINEL_SPECS) and "format" not in ollama.body
    assert seen[1:] == [staff.static]


# ---------------------------------------------------------------------------
# Claude: a leader with a staff
# ---------------------------------------------------------------------------

def test_claude_single_call_schema_has_command(staff_no_memory):
    reply_ = message(content=[{"type": "text", "text": json.dumps(LEADER_ORDERS)}])
    server = Server(ok(reply_))
    result = leader_for(server).take_turn(staff_no_memory, 120.0)
    schema = server.body["output_config"]["format"]["schema"]
    assert schema == schema_for(staff_no_memory.static)
    keys = list(schema["properties"])
    assert keys[keys.index("command") + 1] == "message" and "command" in schema["required"]
    assert server.body["max_tokens"] == 16000           # a leader's reply is not capped
    assert "tools" not in server.body
    assert result.orders == LEADER_ORDERS and result.orders["command"] == COMMAND


def test_claude_loop_tools_have_command_and_carry_it_through(staff):
    server = Script(
        step(thinking(), use("t1", "read_document", {"name": "war plan"})),
        step(use("t2", "submit_orders", {**LEADER_ORDERS, "command": json.dumps(COMMAND)})),
    )
    result = leader_for(server).take_turn(staff, 120.0)
    assert result.orders == LEADER_ORDERS             # the string was parsed
    assert result.steps == 2 and result.documents is None
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "submit_orders"}]
    for body in server.bodies():
        assert body["tools"] == [{**spec, "strict": True} for spec in specs_for(staff.static)]
        assert "command" in body["tools"][-1]["input_schema"]["properties"]
        assert body["output_config"] == {"effort": "medium"}     # no format with tools
        assert body["max_tokens"] == 16000


def test_claude_without_a_staff_sends_what_it_sent_before(full):
    for memory in (False, True):
        static = {**copy.deepcopy(full.static), "memory": memory}
        server = Script(step(use("t1", "submit_orders", {"commentary": ""})))
        leader_for(server).take_turn(fixed(full, static), 120.0)
        if memory:
            assert server.body["tools"] == [
                {**spec, "strict": True} for spec in tool_specs(True, True, FIELDS, True)]
        else:
            assert server.body["output_config"]["format"]["schema"] == orders_schema(
                True, True, FIELDS, True)


# ---------------------------------------------------------------------------
# Claude: a general's turn
# ---------------------------------------------------------------------------

def test_claude_general_makes_one_constrained_call(general):
    server = Server(ok(general_message()))
    result = leader_for(server).take_turn(general, 120.0)
    assert len(server.requests) == 1
    request = server.requests[0]
    assert request.method == "POST" and request.url.path == "/v1/messages"
    assert "anthropic-beta" not in request.headers
    assert server.body == {
        "model": CLAUDE_MODEL,
        "max_tokens": 4000,
        "system": [{"type": "text", "text": general.static_text(),
                    "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": general.situation_text()}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "medium",
                          "format": {"type": "json_schema",
                                     "schema": GENERAL_ORDERS_JSON_SCHEMA}},
    }
    assert isinstance(result, LeaderResult)
    assert result.orders == GENERAL_ORDERS
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.documents is None and result.tool_log is None and result.steps == 0
    assert result.usage == USAGE
    assert result.cost_usd == pytest.approx(expected_cost(CLAUDE_MODEL, USAGE))
    assert result.cost_usd > 0 and result.latency_s >= 0.0


def test_claude_general_schema_is_the_two_keys(general):
    server = Server(ok(general_message()))
    leader_for(server).take_turn(general, 120.0)
    schema = server.body["output_config"]["format"]["schema"]
    assert list(schema["properties"]) == schema["required"] == ["unit_orders", "report"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["unit_orders"]["items"]["properties"]["action"]["enum"] == [
        "move", "hold"]


@pytest.mark.parametrize("max_steps", [1, 6, 20])
def test_claude_general_makes_the_single_call_in_a_game_with_memory(full, max_steps):
    # 17.14 item 10: whatever ``memory`` says, and whatever else is in static.
    static = general_static(full, memory=True, doc_max_count=8, doc_max_chars=2000,
                            command={"upkeep": 4}, tech=full.static["tech"], navy=True)
    briefing = fixed(full, static,
                     documents={"war plan": {"text": "Take r09.", "written_turn": 2}})
    server = Server(ok(general_message()))
    result = leader_for(server, max_steps=max_steps).take_turn(briefing, 120.0)
    assert len(server.requests) == 1
    body = server.body
    for key in ("tools", "tool_choice", "cache_control"):
        assert key not in body
    assert body["output_config"]["format"]["schema"] == GENERAL_ORDERS_JSON_SCHEMA
    assert body["max_tokens"] == 4000
    assert body["messages"] == [{"role": "user", "content": briefing.situation_text()}]
    assert result.orders == GENERAL_ORDERS
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)


@pytest.mark.parametrize("max_tokens, sent", [(16000, 4000), (4000, 4000), (4001, 4000),
                                              (3999, 3999), (1500, 1500)])
def test_claude_general_reply_cap(general, staff_no_memory, max_tokens, sent):
    server = Server(ok(general_message()))
    bot = leader_for(server, max_tokens=max_tokens, effort="low")
    bot.take_turn(general, 120.0)
    assert server.body["max_tokens"] == sent
    assert server.body["output_config"]["effort"] == "low"
    # The same object playing a leader keeps its own allowance.
    bot.take_turn(staff_no_memory, 120.0)
    assert server.body["max_tokens"] == max_tokens


def test_claude_general_static_text_is_the_same_cached_block_every_turn(general):
    server = Server(ok(general_message()))
    bot = leader_for(server)
    bot.take_turn(general, 120.0)
    bot.take_turn(replace(general, turn=5, situation_words="TURN 5 OF 30\nYOUR COMMAND"),
                  120.0)
    first, second = (json.loads(request.content) for request in server.requests)
    assert first["system"] == second["system"]
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert first["messages"] != second["messages"]
    assert json.dumps(first["output_config"]) == json.dumps(second["output_config"])


def test_claude_general_orders_are_not_checked_here(general):
    odd = {"unit_orders": [{"unit_ids": ["u999"], "action": "land", "target": "s01"}],
           "report": 7, "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}]}
    result = leader_for(Server(ok(general_message(odd)))).take_turn(general, 120.0)
    assert result.orders == odd and not result.missed_deadline


def test_claude_general_refusal(general):
    usage = dict(USAGE, output_tokens=12)
    reply_ = general_message(stop_reason="refusal", usage=usage)
    result = leader_for(Server(ok(reply_))).take_turn(general, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "refusal"
    assert result.usage == usage
    assert result.cost_usd == pytest.approx(expected_cost(CLAUDE_MODEL, usage))
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)


@pytest.mark.parametrize("stop", ["max_tokens", "model_context_window_exceeded"])
def test_claude_general_truncated(general, stop):
    usage = dict(USAGE, output_tokens=4000)
    reply_ = message(content=[{"type": "text", "text": '{"unit_orders": [{"unit_ids"'}],
                     stop_reason=stop, usage=usage)
    result = leader_for(Server(ok(reply_))).take_turn(general, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "truncated"
    assert result.usage == usage
    assert result.cost_usd == pytest.approx(expected_cost(CLAUDE_MODEL, usage))


@pytest.mark.parametrize("content", [
    [{"type": "text", "text": "I will take r13 at dawn."}],
    [{"type": "text", "text": "[]"}],
    [{"type": "thinking", "thinking": "", "signature": "s"}],
    [],
])
def test_claude_general_invalid_output(general, content):
    result = leader_for(Server(ok(message(content=content)))).take_turn(general, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "invalid_output"
    assert result.usage == USAGE and result.cost_usd > 0
    assert result.documents is None and result.tool_log is None


def test_claude_general_timeout(general):
    server = Server(raises(httpx2.ReadTimeout))
    result = leader_for(server).take_turn(general, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "timeout"
    assert result.usage == ZERO_USAGE and result.cost_usd == 0.0
    assert len(server.requests) == 1                    # no retry
    assert result.documents is None and result.tool_log is None


def test_claude_general_deadline_too_short_sends_nothing(general):
    server = Server(ok(general_message()))
    result = leader_for(server).take_turn(general, 1.0)
    assert result.missed_deadline and result.miss_reason == "timeout"
    assert server.requests == []


@pytest.mark.parametrize("status, error_type, reason", [
    (500, "api_error", "error: API server error (500)"),
    (529, "overloaded_error", "error: API overloaded (529)"),
    (429, "rate_limit_error", "error: rate limited (429) [rate_limit_error]"),
    (404, "not_found_error", f"error: model {CLAUDE_MODEL} not found or not available (404)"),
])
def test_claude_general_api_errors(general, status, error_type, reason):
    server = Server(error(status, error_type))
    result = leader_for(server).take_turn(general, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == reason
    assert result.usage == ZERO_USAGE and result.cost_usd == 0.0
    assert len(server.requests) == 1


def test_one_claude_object_plays_a_general_and_a_leader(general, staff):
    # 17.6: everything about the seat comes from the briefing.
    server = Script(general_message(), step(use("t1", "submit_orders", LEADER_ORDERS)),
                    general_message())
    bot = leader_for(server)
    assert bot.take_turn(general, 120.0).orders == GENERAL_ORDERS
    led = bot.take_turn(staff, 120.0)
    assert led.orders == LEADER_ORDERS and led.steps == 1 and led.tool_log is not None
    again = bot.take_turn(general, 120.0)
    assert again.orders == GENERAL_ORDERS and again.tool_log is None
    first, second, third = server.bodies()
    assert "tools" not in first and "tools" in second and "tools" not in third
    assert first == third


# ---------------------------------------------------------------------------
# Ollama: a leader with a staff
# ---------------------------------------------------------------------------

def test_ollama_single_call_format_has_command(ollama, staff_no_memory):
    ollama.chat = lambda body: (200, reply(content=json.dumps(LEADER_ORDERS)))
    result = ollama_leader(ollama).take_turn(staff_no_memory, 60.0)
    assert ollama.body["format"] == schema_for(staff_no_memory.static)
    keys = list(ollama.body["format"]["properties"])
    assert keys[keys.index("command") + 1] == "message"
    assert ollama.body["options"]["num_predict"] == 1536     # a leader's own allowance
    assert "tools" not in ollama.body
    assert result.orders == LEADER_ORDERS


def test_ollama_loop_tools_have_command_and_carry_it_through(ollama, staff):
    script(ollama,
           tool_reply(fn("read_document", {"name": "war plan"})),
           tool_reply(fn("submit_orders", {**LEADER_ORDERS, "command": json.dumps(COMMAND)})))
    result = ollama_leader(ollama).take_turn(staff, 60.0)
    assert result.orders == LEADER_ORDERS             # the string was parsed
    assert result.steps == 2 and result.documents is None
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "submit_orders"}]
    for body in ollama.requests:
        assert "format" not in body
        assert body["tools"] == functions(specs_for(staff.static))
        assert "command" in body["tools"][-1]["function"]["parameters"]["properties"]


def test_ollama_without_a_staff_sends_what_it_sent_before(ollama, full):
    for memory in (False, True):
        static = {**copy.deepcopy(full.static), "memory": memory}
        script(ollama, tool_reply(fn("submit_orders", {"commentary": ""})))
        ollama_leader(ollama).take_turn(fixed(full, static), 60.0)
        if memory:
            assert ollama.body["tools"] == local_module.ollama_tools(True, True, FIELDS, True)
        else:
            assert ollama.body["format"] == orders_schema(True, True, FIELDS, True)


# ---------------------------------------------------------------------------
# Ollama: a general's turn
# ---------------------------------------------------------------------------

def test_ollama_general_makes_one_constrained_call(ollama, general):
    ollama.chat = lambda body: (200, general_reply())
    result = ollama_leader(ollama).take_turn(general, 60.0)
    assert ollama.paths.count(("POST", "/api/chat")) == 1
    assert ollama.body == {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": general.static_text()},
                     {"role": "user", "content": general.situation_text()}],
        "format": GENERAL_ORDERS_JSON_SCHEMA,
        "stream": False,
        "options": {"num_ctx": 8192, "num_predict": 1536, "temperature": 0.7},
        "keep_alive": "10m",
        "think": False,
    }
    assert result.orders == GENERAL_ORDERS
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.documents is None and result.tool_log is None and result.steps == 0
    assert result.usage == OLLAMA_USAGE
    assert result.cost_usd == 0.0 and result.latency_s > 0


@pytest.mark.parametrize("max_steps", [1, 5, 20])
def test_ollama_general_makes_the_single_call_in_a_game_with_memory(ollama, full, max_steps):
    static = general_static(full, memory=True, doc_max_count=8, doc_max_chars=2000,
                            command={"upkeep": 4}, tech=full.static["tech"], navy=True)
    briefing = fixed(full, static,
                     documents={"war plan": {"text": "Take r09.", "written_turn": 2}})
    ollama.chat = lambda body: (200, general_reply())
    result = ollama_leader(ollama, max_steps=max_steps).take_turn(briefing, 60.0)
    assert len(ollama.requests) == 1
    assert "tools" not in ollama.body
    assert ollama.body["format"] == GENERAL_ORDERS_JSON_SCHEMA
    assert len(ollama.body["messages"]) == 2
    assert result.orders == GENERAL_ORDERS
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)


@pytest.mark.parametrize("options, sent", [
    ({}, 1536),                              # the single call's default, below the cap
    ({"think": True}, 4000),                 # the thinking default is 4096
    ({"think": "low"}, 4000),
    ({"max_output_tokens": 6000}, 4000),
    ({"max_output_tokens": 4000}, 4000),
    ({"max_output_tokens": 900}, 900),       # its own allowance when that is lower
])
def test_ollama_general_reply_cap(ollama, general, staff_no_memory, options, sent):
    ollama.chat = lambda body: (200, general_reply())
    bot = ollama_leader(ollama, **options)
    bot.take_turn(general, 60.0)
    assert ollama.body["options"]["num_predict"] == sent
    assert ollama.body["think"] == options.get("think", False)
    # The same object playing a leader keeps its own allowance.
    bot.take_turn(staff_no_memory, 60.0)
    assert ollama.body["options"]["num_predict"] == bot.max_output_tokens


def sized(source: Briefing, static: dict, chars: int) -> FixedBriefing:
    return fixed(source, static, static_words="s" * chars, situation_words="t" * 100)


def test_ollama_general_context_counts_the_capped_reply(ollama, full):
    # 8,150 characters are about 2,964 + 64 tokens. With the general's 4,000
    # for the reply that fits 8192; with the leader's own 6,000 it does not.
    ollama.chat = lambda body: (200, general_reply())
    bot = ollama_leader(ollama, max_output_tokens=6000)
    bot.take_turn(sized(full, general_static(full), 8050), 60.0)
    assert ollama.body["options"] == {"num_ctx": 8192, "num_predict": 4000, "temperature": 0.7}
    OllamaLeader._contexts.clear()
    bot.take_turn(sized(full, staff_static(full, memory=False), 8050), 60.0)
    assert ollama.body["options"] == {"num_ctx": 16384, "num_predict": 6000,
                                      "temperature": 0.7}


def test_ollama_general_runs_at_his_leaders_context_size(ollama, full):
    ollama.chat = lambda body: (200, general_reply())
    leader_bot = ollama_leader(ollama)
    leader_bot.take_turn(sized(full, staff_static(full, memory=False), 20000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384
    # Another object on the same server and model: no reload for the general.
    general_bot = OllamaLeader(OLLAMA_MODEL, full.nation_id, host=ollama.host)
    general_bot.take_turn(sized(full, general_static(full), 4000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384
    assert ollama.body["format"] == GENERAL_ORDERS_JSON_SCHEMA
    # And a general's large prompt grows it for the leader too.
    OllamaLeader._contexts.clear()
    general_bot.take_turn(sized(full, general_static(full), 50000), 60.0)
    leader_bot.take_turn(sized(full, staff_static(full, memory=False), 4000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 32768


def test_ollama_general_explicit_num_ctx_is_kept(ollama, general):
    ollama.chat = lambda body: (200, general_reply())
    ollama_leader(ollama, num_ctx=12000, think=True).take_turn(general, 60.0)
    assert ollama.body["options"] == {"num_ctx": 12000, "num_predict": 4000,
                                      "temperature": 0.7}


def test_ollama_general_low_estimate_grows_by_the_capped_allowance(ollama, full):
    # 4,100 prompt tokens plus the general's 4,000 still fit 8192; with the
    # leader's own 6,000 the context would have grown.
    key = (ollama.host, OLLAMA_MODEL)
    ollama.chat = lambda body: (200, general_reply(prompt_eval_count=4100))
    bot = ollama_leader(ollama, max_output_tokens=6000)
    assert bot.take_turn(sized(full, general_static(full), 4000), 60.0).orders == GENERAL_ORDERS
    assert OllamaLeader._contexts[key] == 8192
    ollama.chat = lambda body: (200, general_reply(prompt_eval_count=4300))
    bot.take_turn(sized(full, general_static(full), 4000), 60.0)
    assert OllamaLeader._contexts[key] == 16384


def test_ollama_general_prompt_that_fits_no_context_is_a_miss_without_a_call(ollama, full):
    result = ollama_leader(ollama).take_turn(sized(full, general_static(full), 90000), 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert ollama.requests == [] and CONTEXT_SIZES[-1] == 32768
    assert result.documents is None and result.tool_log is None


def test_ollama_general_truncated_with_usage(ollama, general):
    ollama.chat = lambda body: (200, reply(content='{"unit_orders": [{"unit_ids"',
                                           done_reason="length", eval_count=1536))
    result = ollama_leader(ollama).take_turn(general, 60.0)
    assert_missed(result, "truncated")
    assert result.usage == {**OLLAMA_USAGE, "output_tokens": 1536}
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)
    assert len(ollama.requests) == 1                    # a general is not asked again


@pytest.mark.parametrize("content", ["I will take r13 at dawn.", "[]", "\"report\"", ""])
def test_ollama_general_invalid_output(ollama, general, content):
    ollama.chat = lambda body: (200, reply(content=content))
    result = ollama_leader(ollama).take_turn(general, 60.0)
    assert_missed(result, "invalid_output")
    assert result.usage == OLLAMA_USAGE
    assert result.documents is None and result.tool_log is None


def test_ollama_general_ignores_tool_calls_in_the_reply(ollama, general):
    # No tools were offered; a reply that calls one anyway has no orders.
    ollama.chat = lambda body: (200, tool_reply(fn("submit_orders", GENERAL_ORDERS)))
    result = ollama_leader(ollama).take_turn(general, 60.0)
    assert_missed(result, "invalid_output")
    assert len(ollama.requests) == 1 and result.tool_log is None


def test_ollama_general_timeout(ollama, general):
    ollama.chat = lambda body: "slow"
    result = ollama_leader(ollama).take_turn(general, 2.0)
    assert_missed(result, "timeout")
    assert 1.0 <= result.latency_s < 2.0
    assert result.usage == ZERO_USAGE
    assert ollama.disconnected.wait(3)
    assert result.documents is None and result.tool_log is None


def test_ollama_general_deadline_too_short_sends_nothing(ollama, general):
    assert_missed(ollama_leader(ollama).take_turn(general, 1.2), "timeout")
    assert ollama.requests == []


def test_ollama_general_http_errors(ollama, general):
    bot = ollama_leader(ollama)
    ollama.chat = lambda body: (500, {"error": "boom"})
    result = bot.take_turn(general, 60.0)
    assert_missed(result, "error: Ollama HTTP error (500)")
    assert result.usage == ZERO_USAGE
    ollama.chat = lambda body: (404, {"error": "model not found"})
    assert_missed(bot.take_turn(general, 60.0),
                  f"error: model {OLLAMA_MODEL} not found in Ollama (404)")
    ollama.chat = lambda body: (200, b"not json")
    assert_missed(bot.take_turn(general, 60.0), "error: Ollama sent an unreadable reply")


def test_ollama_general_think_retry(ollama, general):
    seen = []

    def chat(body):
        seen.append("think" in body)
        if "think" in body:
            return 400, {"error": f"{OLLAMA_MODEL} does not support thinking"}
        return 200, general_reply()
    ollama.chat = chat
    result = ollama_leader(ollama).take_turn(general, 60.0)
    assert result.orders == GENERAL_ORDERS and seen == [True, False]
    assert ollama.body["format"] == GENERAL_ORDERS_JSON_SCHEMA


def test_one_ollama_object_plays_a_general_and_a_leader(ollama, general, staff):
    script(ollama, general_reply(), tool_reply(fn("submit_orders", LEADER_ORDERS)),
           general_reply())
    bot = ollama_leader(ollama)
    assert bot.take_turn(general, 60.0).orders == GENERAL_ORDERS
    led = bot.take_turn(staff, 60.0)
    assert led.orders == LEADER_ORDERS and led.steps == 1 and led.tool_log is not None
    again = bot.take_turn(general, 60.0)
    assert again.orders == GENERAL_ORDERS and again.tool_log is None
    first, second, third = ollama.requests
    assert "tools" not in first and "tools" in second and "tools" not in third
    assert first["format"] == third["format"] == GENERAL_ORDERS_JSON_SCHEMA
    assert "format" not in second
