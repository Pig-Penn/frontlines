"""Phase 6 stage B, the providers (contracts 17.22): an adviser's turn on the
Claude and Ollama leaders, ``tools.specs_for`` for his static, and a leader's
and a general's requests in a game with advisers.

No network and no model: the Claude leader talks to the mock transport of
``test_claude_leader`` and the Ollama leader to the fake server of
``test_local_leader``.

The briefings are built here, not by ``briefing.build_adviser_briefing``: a
real leader's ``static`` dict of a game with every rule on, changed by hand as
17.25 says (``command``, ``adviser`` and the three rules for a leader with an
adviser seat; for the adviser that dict with ``role`` added, ``memory`` false
and the two document limits taken out), in a ``Briefing`` whose two texts are
fixed. The providers read nothing of a briefing but its ``static`` dict and
its two texts.
"""

from __future__ import annotations

import copy
import json
from dataclasses import replace

import httpx2
import pytest

from frontlines.briefing import Briefing, build_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders import claude as claude_module
from frontlines.leaders import local as local_module
from frontlines.leaders.base import LeaderResult
from frontlines.leaders.local import CONTEXT_SIZES, REASON_NO_FIT, OllamaLeader
from frontlines.leaders.tools import TOOL_NAMES, ToolSession, specs_for, tool_specs
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.orders import (
    ADVISER_JSON_SCHEMA,
    GENERAL_ORDERS_JSON_SCHEMA,
    schema_for,
    validate_adviser_paper,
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
from test_command_providers import (
    COMMAND,
    FIELDS,
    GENERAL_ORDERS,
    LEADER_ORDERS,
    OLLAMA_USAGE,
    ZERO_USAGE,
    fixed,
    functions,
    general_message,
    general_reply,
    general_static,
    sized,
    staff_static,
)
from test_local_leader import MODEL as OLLAMA_MODEL
from test_local_leader import FakeOllama, assert_missed, reply, script, tool_reply
from test_local_leader import call as fn
from test_local_leader import leader as ollama_leader

QUESTION = "Where is the enemy weakest?"
PAPER = {"paper": "Weakest at r13: two divisions seen, none dug in. r17 can spare u6 and u10."}
ADVISE = {"general": None, "action": "advise", "unit_ids": [], "directive": QUESTION}
SEAT_COMMAND = [*COMMAND, ADVISE,
                {"general": None, "action": "dismiss", "unit_ids": [], "directive": None}]
SEAT_ORDERS = {**LEADER_ORDERS, "command": SEAT_COMMAND}
ADVISER_RULES = {"adviser_upkeep": 4, "paper_max_chars": 800, "question_max_chars": 160}
# What 17.25 leaves out of an adviser's static dict: nothing else.
ADVISER_CUT = ("doc_max_count", "doc_max_chars")
ADVISER_STATIC_WORDS = ("FRONTLINES: STANDING BRIEFING FOR THE ADVISER OF ARDENIA\n\n"
                        "You are the adviser of the leader of Ardenia.\n\nYOUR PAPER\n"
                        '- Reply with one JSON object with exactly this key: {"paper": '
                        '"Your answer."}')
ADVISER_SITUATION_WORDS = ("TURN 4 OF 30\nLAST TURN\nNothing happened.\n\nYOUR TASK\n"
                           f'Question from your leader (turn 3): "{QUESTION}"\n'
                           "Your paper last turn: none (you were appointed last turn)")


# ---------------------------------------------------------------------------
# Briefings
# ---------------------------------------------------------------------------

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
    for key in ("command", "adviser", "role"):
        assert key not in result.static
    for key in ADVISER_CUT:
        assert key in result.static
    return result


def seat_static(full: Briefing, **over) -> dict:
    """The leader's static dict of a nation with an adviser seat (17.25)."""
    static = staff_static(full, adviser={"upkeep": 4})
    static["rules"] = {**static["rules"], **ADVISER_RULES}
    return {**static, **over}


def adviser_static(full: Briefing, **over) -> dict:
    """An adviser's static dict (17.25): his leader's with ``role`` added,
    ``memory`` false and the keys of ``ADVISER_CUT`` taken out."""
    static = {key: value for key, value in seat_static(full).items() if key not in ADVISER_CUT}
    return {**static, "role": "adviser", "memory": False, **over}


@pytest.fixture
def seat(full):
    """A leader with an adviser seat, memory on, one document."""
    return fixed(full, seat_static(full),
                 documents={"war plan": {"text": "Take r09.", "written_turn": 2}})


@pytest.fixture
def seat_no_memory(full):
    return fixed(full, seat_static(full, memory=False))


@pytest.fixture
def adviser(full):
    return fixed(full, adviser_static(full), role="adviser",
                 static_words=ADVISER_STATIC_WORDS, situation_words=ADVISER_SITUATION_WORDS)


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


def paper_message(sent=None, **kwargs) -> dict:
    """A Claude reply holding an adviser's paper as its text."""
    text = json.dumps(PAPER if sent is None else sent)
    return message(content=[{"type": "thinking", "thinking": "", "signature": "sig"},
                            {"type": "text", "text": text}], **kwargs)


def paper_reply(**kwargs) -> dict:
    """An Ollama reply holding an adviser's paper as its content."""
    return reply(content=json.dumps(PAPER), **kwargs)


def advise_enum(schema: dict) -> list[str]:
    return schema["properties"]["command"]["items"]["properties"]["action"]["enum"]


def test_the_hand_built_statics_are_what_17_25_describes(full, adviser, seat):
    assert adviser.static["role"] == "adviser" and adviser.static["memory"] is False
    assert adviser.role == "adviser" and adviser.documents == {} and adviser.history is None
    # He keeps what his leader has but the two document limits.
    assert set(seat.static) - set(adviser.static) == set(ADVISER_CUT)
    assert set(adviser.static) - set(seat.static) == {"role"}
    for key in ("command", "adviser", "tech", "navy"):
        assert adviser.static[key] == seat.static[key]
    assert "role" not in seat.static and seat.static["memory"] is True
    assert schema_for(adviser.static) is ADVISER_JSON_SCHEMA


# ---------------------------------------------------------------------------
# tools.specs_for
# ---------------------------------------------------------------------------

def test_specs_for_an_adviser_is_empty(full):
    assert specs_for({"role": "adviser"}) == []
    assert specs_for(adviser_static(full)) == []
    # Whatever else the dict says.
    assert specs_for(adviser_static(full, memory=True, doc_max_count=8,
                                    doc_max_chars=2000)) == []
    assert specs_for({"role": "adviser", "command": {"upkeep": 4},
                      "adviser": {"upkeep": 0}}) == []


def test_specs_for_reads_the_role_and_not_the_adviser_key(full):
    # ``adviser`` in a leader's static marks the seat; it does not make the
    # reader an adviser, and a general's static is still a general's.
    assert [spec["name"] for spec in specs_for(seat_static(full))] == list(TOOL_NAMES)
    assert [spec["name"] for spec in specs_for({"adviser": {"upkeep": 4}})] == list(TOOL_NAMES)
    assert specs_for({"role": "general", "adviser": {"upkeep": 4}}) == []
    assert [spec["name"] for spec in specs_for({"role": "leader", "adviser": {"upkeep": 4},
                                                "command": {"upkeep": 4}})] == list(TOOL_NAMES)


def test_specs_for_a_leader_with_a_seat_has_advise_in_submit_orders(full):
    seat_specs = specs_for(seat_static(full))
    staff_specs = specs_for(staff_static(full))
    assert seat_specs[:-1] == staff_specs[:-1] == tool_specs(True, True, FIELDS, True)[:-1]
    submit = seat_specs[-1]
    assert submit["input_schema"] == schema_for(seat_static(full))
    assert advise_enum(submit["input_schema"]) == ["assign", "dismiss", "advise"]
    assert advise_enum(staff_specs[-1]["input_schema"]) == ["assign", "dismiss"]
    # Nothing but that enum differs from the tool of a leader without the seat.
    plain = copy.deepcopy(staff_specs[-1])
    advise_enum(plain["input_schema"]).append("advise")
    assert submit == plain


def test_specs_for_an_adviser_key_without_command_is_a_plain_leader(full):
    # 17.22: a static with ``adviser`` and no ``command`` reads as one without either.
    static = {**copy.deepcopy(full.static), "adviser": {"upkeep": 4}}
    assert specs_for(static) == specs_for(full.static) == tool_specs(True, True, FIELDS, True)


def test_a_session_of_a_leader_with_a_seat_passes_advise_items_on(seat):
    outcome = ToolSession(seat).call("submit_orders", copy.deepcopy(SEAT_ORDERS))
    assert not outcome.is_error and outcome.orders == SEAT_ORDERS
    as_string = {**SEAT_ORDERS, "command": json.dumps(SEAT_COMMAND)}
    assert ToolSession(seat).call("submit_orders", as_string).orders == SEAT_ORDERS


# ---------------------------------------------------------------------------
# The cap is a constant of its own in each module
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("module", [claude_module, local_module])
def test_the_adviser_cap_is_4000_in_each_module(module):
    assert module.ADVISER_MAX_TOKENS == 4000
    assert module.GENERAL_MAX_TOKENS == 4000


def test_claude_adviser_cap_is_tuned_apart_from_the_generals(adviser, general, monkeypatch):
    monkeypatch.setattr(claude_module, "ADVISER_MAX_TOKENS", 2500)
    server = Script(paper_message(), general_message())
    bot = leader_for(server)
    bot.take_turn(adviser, 120.0)
    bot.take_turn(general, 120.0)
    assert [body["max_tokens"] for body in server.bodies()] == [2500, 4000]
    monkeypatch.setattr(claude_module, "GENERAL_MAX_TOKENS", 1000)
    server = Script(paper_message(), general_message())
    bot = leader_for(server)
    bot.take_turn(adviser, 120.0)
    bot.take_turn(general, 120.0)
    assert [body["max_tokens"] for body in server.bodies()] == [2500, 1000]


def test_ollama_adviser_cap_is_tuned_apart_from_the_generals(ollama, adviser, general,
                                                             monkeypatch):
    monkeypatch.setattr(local_module, "ADVISER_MAX_TOKENS", 2500)
    script(ollama, paper_reply(), general_reply())
    bot = ollama_leader(ollama, think=True)
    bot.take_turn(adviser, 60.0)
    bot.take_turn(general, 60.0)
    assert [body["options"]["num_predict"] for body in ollama.requests] == [2500, 4000]
    monkeypatch.setattr(local_module, "GENERAL_MAX_TOKENS", 1000)
    script(ollama, paper_reply(), general_reply())
    bot.take_turn(adviser, 60.0)
    bot.take_turn(general, 60.0)
    assert [body["options"]["num_predict"] for body in ollama.requests[2:]] == [2500, 1000]


# ---------------------------------------------------------------------------
# Claude: an adviser's turn
# ---------------------------------------------------------------------------

def test_claude_adviser_makes_one_constrained_call(adviser):
    server = Server(ok(paper_message()))
    result = leader_for(server).take_turn(adviser, 120.0)
    assert len(server.requests) == 1
    request = server.requests[0]
    assert request.method == "POST" and request.url.path == "/v1/messages"
    assert "anthropic-beta" not in request.headers
    assert server.body == {
        "model": CLAUDE_MODEL,
        "max_tokens": 4000,
        "system": [{"type": "text", "text": adviser.static_text(),
                    "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": adviser.situation_text()}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "medium",
                          "format": {"type": "json_schema", "schema": ADVISER_JSON_SCHEMA}},
    }
    assert isinstance(result, LeaderResult)
    assert result.orders == PAPER
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.documents is None and result.tool_log is None and result.steps == 0
    assert result.usage == USAGE
    assert result.cost_usd == pytest.approx(expected_cost(CLAUDE_MODEL, USAGE))
    assert result.cost_usd > 0 and result.latency_s >= 0.0


def test_claude_adviser_schema_is_the_one_key(adviser):
    server = Server(ok(paper_message()))
    leader_for(server).take_turn(adviser, 120.0)
    schema = server.body["output_config"]["format"]["schema"]
    assert list(schema["properties"]) == schema["required"] == ["paper"]
    assert schema["properties"]["paper"]["type"] == "string"
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize("max_steps", [1, 6, 20])
def test_claude_adviser_makes_the_single_call_in_a_game_with_memory(full, max_steps):
    # 17.22: whatever ``memory`` says, and whatever else is in static.
    static = adviser_static(full, memory=True, doc_max_count=8, doc_max_chars=2000)
    briefing = fixed(full, static, role="adviser",
                     documents={"war plan": {"text": "Take r09.", "written_turn": 2}})
    server = Server(ok(paper_message()))
    result = leader_for(server, max_steps=max_steps).take_turn(briefing, 120.0)
    assert len(server.requests) == 1
    body = server.body
    for key in ("tools", "tool_choice", "cache_control"):
        assert key not in body
    assert body["output_config"]["format"]["schema"] == ADVISER_JSON_SCHEMA
    assert body["max_tokens"] == 4000
    assert body["messages"] == [{"role": "user", "content": briefing.situation_text()}]
    assert result.orders == PAPER
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)


def test_claude_adviser_is_read_from_static_and_not_from_briefing_role(full, adviser):
    # 17.22: ``static.get("role") == "adviser"`` is what a provider reads.
    server = Server(ok(paper_message()))
    leader_for(server).take_turn(replace(adviser, role="leader"), 120.0)
    assert server.body["output_config"]["format"]["schema"] == ADVISER_JSON_SCHEMA
    assert server.body["max_tokens"] == 4000 and "tools" not in server.body


@pytest.mark.parametrize("max_tokens, sent", [(16000, 4000), (4000, 4000), (4001, 4000),
                                              (3999, 3999), (1500, 1500)])
def test_claude_adviser_reply_cap(adviser, seat_no_memory, max_tokens, sent):
    server = Server(ok(paper_message()))
    bot = leader_for(server, max_tokens=max_tokens, effort="low")
    bot.take_turn(adviser, 120.0)
    assert server.body["max_tokens"] == sent
    assert server.body["output_config"]["effort"] == "low"     # the spec's effort
    # The same object playing a leader keeps its own allowance.
    bot.take_turn(seat_no_memory, 120.0)
    assert server.body["max_tokens"] == max_tokens


def test_claude_adviser_static_text_is_the_same_cached_block_every_turn(adviser):
    server = Server(ok(paper_message()))
    bot = leader_for(server)
    bot.take_turn(adviser, 120.0)
    bot.take_turn(replace(adviser, turn=5, situation_words="TURN 5 OF 30\nYOUR TASK"), 120.0)
    first, second = (json.loads(request.content) for request in server.requests)
    assert first["system"] == second["system"]
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert first["messages"] != second["messages"]
    assert json.dumps(first["output_config"]) == json.dumps(second["output_config"])


def test_claude_adviser_and_leader_requests_share_no_cached_prefix(adviser, seat):
    # 17.22: the leader's request carries tools and another system block.
    server = Script(paper_message(), step(use("t1", "submit_orders", SEAT_ORDERS)))
    bot = leader_for(server)
    bot.take_turn(adviser, 120.0)
    bot.take_turn(seat, 120.0)
    his, leaders = server.bodies()
    assert "tools" not in his and "tools" in leaders
    assert his["system"][0]["text"] != leaders["system"][0]["text"]
    assert his["system"][0]["text"].splitlines()[0] != leaders["system"][0]["text"].splitlines()[0]


def test_claude_adviser_paper_is_not_checked_here(adviser):
    odd = {"paper": 7, "unit_orders": [{"unit_ids": ["u1"], "action": "move", "target": "r09"}],
           "note": "x" * 5000}
    result = leader_for(Server(ok(paper_message(odd)))).take_turn(adviser, 120.0)
    assert result.orders == odd and not result.missed_deadline


def test_claude_adviser_reply_goes_through_validate_adviser_paper(adviser):
    long = {"paper": "  Weakest at r13.\n" + "x" * 2000}
    result = leader_for(Server(ok(paper_message(long)))).take_turn(adviser, 120.0)
    paper, rejections = validate_adviser_paper(load_default_catalog(), result.orders)
    assert paper.startswith("Weakest at r13. xxx") and len(paper) == 800 and rejections == []


def test_claude_adviser_refusal(adviser):
    usage = dict(USAGE, output_tokens=12)
    reply_ = paper_message(stop_reason="refusal", usage=usage)
    result = leader_for(Server(ok(reply_))).take_turn(adviser, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "refusal"
    assert result.usage == usage
    assert result.cost_usd == pytest.approx(expected_cost(CLAUDE_MODEL, usage))
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)


@pytest.mark.parametrize("stop", ["max_tokens", "model_context_window_exceeded"])
def test_claude_adviser_truncated(adviser, stop):
    usage = dict(USAGE, output_tokens=4000)
    reply_ = message(content=[{"type": "text", "text": '{"paper": "Weakest at r1'}],
                     stop_reason=stop, usage=usage)
    server = Server(ok(reply_))
    result = leader_for(server).take_turn(adviser, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "truncated"
    assert result.usage == usage
    assert result.cost_usd == pytest.approx(expected_cost(CLAUDE_MODEL, usage))
    assert len(server.requests) == 1                    # not asked again


@pytest.mark.parametrize("content", [
    [{"type": "text", "text": "The enemy is weakest at r13."}],
    [{"type": "text", "text": '"Weakest at r13."'}],
    [{"type": "text", "text": "[]"}],
    [{"type": "thinking", "thinking": "", "signature": "s"}],
    [],
])
def test_claude_adviser_invalid_output(adviser, content):
    result = leader_for(Server(ok(message(content=content)))).take_turn(adviser, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "invalid_output"
    assert result.usage == USAGE and result.cost_usd > 0
    assert result.documents is None and result.tool_log is None


def test_claude_adviser_timeout(adviser):
    server = Server(raises(httpx2.ReadTimeout))
    result = leader_for(server).take_turn(adviser, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == "timeout"
    assert result.usage == ZERO_USAGE and result.cost_usd == 0.0
    assert len(server.requests) == 1                    # no retry
    assert result.documents is None and result.tool_log is None


def test_claude_adviser_deadline_too_short_sends_nothing(adviser):
    server = Server(ok(paper_message()))
    result = leader_for(server).take_turn(adviser, 1.0)
    assert result.missed_deadline and result.miss_reason == "timeout"
    assert server.requests == []


@pytest.mark.parametrize("status, error_type, reason", [
    (500, "api_error", "error: API server error (500)"),
    (529, "overloaded_error", "error: API overloaded (529)"),
    (429, "rate_limit_error", "error: rate limited (429) [rate_limit_error]"),
    (400, "invalid_request_error", "error: bad request (400) [invalid_request_error]"),
    (404, "not_found_error", f"error: model {CLAUDE_MODEL} not found or not available (404)"),
])
def test_claude_adviser_api_errors(adviser, status, error_type, reason):
    server = Server(error(status, error_type))
    result = leader_for(server).take_turn(adviser, 120.0)
    assert result.orders is None and result.missed_deadline
    assert result.miss_reason == reason
    assert result.usage == ZERO_USAGE and result.cost_usd == 0.0
    assert len(server.requests) == 1


def test_claude_adviser_connection_error(adviser):
    result = leader_for(Server(raises(httpx2.ConnectError))).take_turn(adviser, 120.0)
    assert result.missed_deadline
    assert result.miss_reason == "error: connection to the API failed"


def test_one_claude_object_plays_an_adviser_a_leader_and_a_general(adviser, seat, general):
    # 17.22: everything about the seat comes from the briefing.
    server = Script(paper_message(), step(use("t1", "submit_orders", SEAT_ORDERS)),
                    general_message(), paper_message())
    bot = leader_for(server)
    assert bot.take_turn(adviser, 120.0).orders == PAPER
    led = bot.take_turn(seat, 120.0)
    assert led.orders == SEAT_ORDERS and led.steps == 1 and led.tool_log is not None
    assert bot.take_turn(general, 120.0).orders == GENERAL_ORDERS
    again = bot.take_turn(adviser, 120.0)
    assert again.orders == PAPER and again.tool_log is None
    first, second, third, fourth = server.bodies()
    assert "tools" not in first and "tools" in second and "tools" not in third
    assert third["output_config"]["format"]["schema"] == GENERAL_ORDERS_JSON_SCHEMA
    assert first == fourth


# ---------------------------------------------------------------------------
# Claude: a leader's and a general's requests in a game with advisers
# ---------------------------------------------------------------------------

def test_claude_leader_with_a_seat_single_call_is_unchanged_but_for_the_enum(seat_no_memory,
                                                                             full):
    reply_ = message(content=[{"type": "text", "text": json.dumps(SEAT_ORDERS)}])
    server = Server(ok(reply_))
    result = leader_for(server).take_turn(seat_no_memory, 120.0)
    assert len(server.requests) == 1
    assert server.body == {
        "model": CLAUDE_MODEL,
        "max_tokens": 16000,                               # a leader's reply is not capped
        "system": [{"type": "text", "text": seat_no_memory.static_text(),
                    "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": seat_no_memory.situation_text()}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "medium",
                          "format": {"type": "json_schema",
                                     "schema": schema_for(seat_no_memory.static)}},
    }
    schema = server.body["output_config"]["format"]["schema"]
    assert advise_enum(schema) == ["assign", "dismiss", "advise"]
    # The request of the same leader without the seat differs in that enum only.
    without = fixed(full, staff_static(full, memory=False))
    leader_for(server).take_turn(without, 120.0)
    stage_a = server.body
    assert advise_enum(stage_a["output_config"]["format"]["schema"]) == ["assign", "dismiss"]
    advise_enum(stage_a["output_config"]["format"]["schema"]).append("advise")
    assert stage_a == json.loads(server.requests[0].content)
    assert result.orders == SEAT_ORDERS and result.orders["command"][-2] == ADVISE


def test_claude_leader_with_a_seat_still_plays_the_tool_loop(seat):
    # The ``adviser`` key marks the seat; only ``role`` makes the single call.
    server = Script(
        step(thinking(), use("t1", "read_document", {"name": "war plan"})),
        step(use("t2", "submit_orders", {**SEAT_ORDERS, "command": json.dumps(SEAT_COMMAND)})),
    )
    result = leader_for(server).take_turn(seat, 120.0)
    assert result.orders == SEAT_ORDERS               # the string was parsed
    assert result.steps == 2 and result.documents is None
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "submit_orders"}]
    for body in server.bodies():
        assert body["tools"] == [{**spec, "strict": True} for spec in specs_for(seat.static)]
        assert advise_enum(body["tools"][-1]["input_schema"]) == ["assign", "dismiss", "advise"]
        assert body["output_config"] == {"effort": "medium"}     # no format with tools
        assert body["max_tokens"] == 16000
        assert body["tool_choice"] == {"type": "auto"}
        assert body["cache_control"] == {"type": "ephemeral"}


def test_claude_general_request_is_unchanged_in_a_game_with_advisers(full, general):
    # His static drops ``adviser`` (17.25); even if it did not, his call is his own.
    for briefing in (general, replace(general, static=general_static(
            full, adviser={"upkeep": 4}, command={"upkeep": 4}, memory=True))):
        server = Server(ok(general_message()))
        result = leader_for(server).take_turn(briefing, 120.0)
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
        assert result.orders == GENERAL_ORDERS and len(server.requests) == 1


# ---------------------------------------------------------------------------
# Ollama: an adviser's turn
# ---------------------------------------------------------------------------

def test_ollama_adviser_makes_one_constrained_call(ollama, adviser):
    ollama.chat = lambda body: (200, paper_reply())
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert ollama.paths.count(("POST", "/api/chat")) == 1
    assert ollama.body == {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": adviser.static_text()},
                     {"role": "user", "content": adviser.situation_text()}],
        "format": ADVISER_JSON_SCHEMA,
        "stream": False,
        "options": {"num_ctx": 8192, "num_predict": 1536, "temperature": 0.7},
        "keep_alive": "10m",
        "think": False,
    }
    assert result.orders == PAPER
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.documents is None and result.tool_log is None and result.steps == 0
    assert result.usage == OLLAMA_USAGE
    assert result.cost_usd == 0.0 and result.latency_s > 0


@pytest.mark.parametrize("max_steps", [1, 5, 20])
def test_ollama_adviser_makes_the_single_call_in_a_game_with_memory(ollama, full, max_steps):
    static = adviser_static(full, memory=True, doc_max_count=8, doc_max_chars=2000)
    briefing = fixed(full, static, role="adviser",
                     documents={"war plan": {"text": "Take r09.", "written_turn": 2}})
    ollama.chat = lambda body: (200, paper_reply())
    result = ollama_leader(ollama, max_steps=max_steps).take_turn(briefing, 60.0)
    assert len(ollama.requests) == 1
    assert "tools" not in ollama.body
    assert ollama.body["format"] == ADVISER_JSON_SCHEMA
    assert len(ollama.body["messages"]) == 2
    assert ollama.body["options"]["num_predict"] == 1536     # not the loop's 1024
    assert result.orders == PAPER
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)


def test_ollama_adviser_is_read_from_static_and_not_from_briefing_role(ollama, adviser):
    ollama.chat = lambda body: (200, paper_reply())
    ollama_leader(ollama, think=True).take_turn(replace(adviser, role="leader"), 60.0)
    assert ollama.body["format"] == ADVISER_JSON_SCHEMA
    assert ollama.body["options"]["num_predict"] == 4000 and "tools" not in ollama.body


@pytest.mark.parametrize("options, sent", [
    ({}, 1536),                              # the single call's default, below the cap
    ({"think": True}, 4000),                 # the thinking default is 4096
    ({"think": "low"}, 4000),
    ({"max_output_tokens": 6000}, 4000),
    ({"max_output_tokens": 4000}, 4000),
    ({"max_output_tokens": 900}, 900),       # its own allowance when that is lower
])
def test_ollama_adviser_reply_cap(ollama, adviser, seat_no_memory, options, sent):
    ollama.chat = lambda body: (200, paper_reply())
    bot = ollama_leader(ollama, **options)
    bot.take_turn(adviser, 60.0)
    assert ollama.body["options"]["num_predict"] == sent
    assert ollama.body["think"] == options.get("think", False)     # the spec's think setting
    # The same object playing a leader keeps its own allowance.
    bot.take_turn(seat_no_memory, 60.0)
    assert ollama.body["options"]["num_predict"] == bot.max_output_tokens


def test_ollama_adviser_context_counts_the_capped_reply(ollama, full):
    # 8,050 characters are about 2,928 + 64 tokens. With the adviser's 4,000
    # for the reply that fits 8192; with the leader's own 6,000 it does not.
    ollama.chat = lambda body: (200, paper_reply())
    bot = ollama_leader(ollama, max_output_tokens=6000)
    bot.take_turn(sized(full, adviser_static(full), 8050), 60.0)
    assert ollama.body["options"] == {"num_ctx": 8192, "num_predict": 4000, "temperature": 0.7}
    OllamaLeader._contexts.clear()
    bot.take_turn(sized(full, seat_static(full, memory=False), 8050), 60.0)
    assert ollama.body["options"] == {"num_ctx": 16384, "num_predict": 6000,
                                      "temperature": 0.7}


@pytest.mark.parametrize("chars, options, num_ctx", [
    (18000, {}, 8192),                       # 6,582 + 64 + 1,536 = 8,182
    (19000, {}, 16384),                      # a turn-1 prompt (17.31): 6,946 + 64 + 1,536
    (29000, {"think": True}, 16384),         # the largest measured: 10,582 + 64 + 4,000
    (34000, {"think": True}, 32768),         # 12,400 + 64 + 4,000 is past 16,384
])
def test_ollama_adviser_context_for_prompts_of_the_measured_sizes(ollama, full, chars, options,
                                                                  num_ctx):
    ollama.chat = lambda body: (200, paper_reply())
    ollama_leader(ollama, **options).take_turn(sized(full, adviser_static(full), chars), 60.0)
    assert ollama.body["options"]["num_ctx"] == num_ctx


def test_ollama_adviser_runs_at_his_leaders_context_size(ollama, full):
    ollama.chat = lambda body: (200, paper_reply())
    leader_bot = ollama_leader(ollama)
    leader_bot.take_turn(sized(full, seat_static(full, memory=False), 20000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384
    # Another object on the same server and model: no reload for the adviser.
    adviser_bot = OllamaLeader(OLLAMA_MODEL, full.nation_id, host=ollama.host)
    adviser_bot.take_turn(sized(full, adviser_static(full), 4000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384
    assert ollama.body["format"] == ADVISER_JSON_SCHEMA
    # And an adviser's large prompt grows it for the leader too.
    OllamaLeader._contexts.clear()
    adviser_bot.take_turn(sized(full, adviser_static(full), 50000), 60.0)
    leader_bot.take_turn(sized(full, seat_static(full, memory=False), 4000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 32768


def test_ollama_adviser_explicit_num_ctx_is_kept(ollama, adviser):
    ollama.chat = lambda body: (200, paper_reply())
    ollama_leader(ollama, num_ctx=12000, think=True).take_turn(adviser, 60.0)
    assert ollama.body["options"] == {"num_ctx": 12000, "num_predict": 4000,
                                      "temperature": 0.7}


def test_ollama_adviser_low_estimate_grows_by_the_capped_allowance(ollama, full):
    # 4,100 prompt tokens plus the adviser's 4,000 still fit 8192; with the
    # leader's own 6,000 the context would have grown.
    key = (ollama.host, OLLAMA_MODEL)
    ollama.chat = lambda body: (200, paper_reply(prompt_eval_count=4100))
    bot = ollama_leader(ollama, max_output_tokens=6000)
    assert bot.take_turn(sized(full, adviser_static(full), 4000), 60.0).orders == PAPER
    assert OllamaLeader._contexts[key] == 8192
    ollama.chat = lambda body: (200, paper_reply(prompt_eval_count=4300))
    bot.take_turn(sized(full, adviser_static(full), 4000), 60.0)
    assert OllamaLeader._contexts[key] == 16384


def test_ollama_adviser_prompt_that_fits_no_context_is_a_miss_without_a_call(ollama, full):
    result = ollama_leader(ollama).take_turn(sized(full, adviser_static(full), 90000), 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert ollama.requests == [] and CONTEXT_SIZES[-1] == 32768
    assert result.documents is None and result.tool_log is None


def test_ollama_adviser_prompt_cut_by_the_server_is_a_miss_and_grows(ollama, adviser):
    ollama.chat = lambda body: (200, paper_reply(prompt_eval_count=8190))
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert OllamaLeader._contexts[(ollama.host, OLLAMA_MODEL)] == 16384


def test_ollama_adviser_truncated_with_usage(ollama, adviser):
    ollama.chat = lambda body: (200, reply(content='{"paper": "Weakest at r1',
                                           done_reason="length", eval_count=1536))
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert_missed(result, "truncated")
    assert result.usage == {**OLLAMA_USAGE, "output_tokens": 1536}
    assert (result.documents, result.tool_log, result.steps) == (None, None, 0)
    assert len(ollama.requests) == 1                    # an adviser is not asked again


@pytest.mark.parametrize("content", ["The enemy is weakest at r13.", "[]", "\"paper\"", ""])
def test_ollama_adviser_invalid_output(ollama, adviser, content):
    ollama.chat = lambda body: (200, reply(content=content))
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert_missed(result, "invalid_output")
    assert result.usage == OLLAMA_USAGE
    assert result.documents is None and result.tool_log is None


def test_ollama_adviser_ignores_tool_calls_in_the_reply(ollama, adviser):
    # No tools were offered; a reply that calls one anyway has no paper.
    ollama.chat = lambda body: (200, tool_reply(fn("submit_orders", PAPER)))
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert_missed(result, "invalid_output")
    assert len(ollama.requests) == 1 and result.tool_log is None


def test_ollama_adviser_paper_is_not_checked_here(ollama, adviser):
    odd = {"paper": None, "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}]}
    ollama.chat = lambda body: (200, reply(content=json.dumps(odd)))
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert result.orders == odd and not result.missed_deadline
    paper, rejections = validate_adviser_paper(load_default_catalog(), result.orders)
    assert paper == "" and len(rejections) == 1


def test_ollama_adviser_timeout(ollama, adviser):
    ollama.chat = lambda body: "slow"
    result = ollama_leader(ollama).take_turn(adviser, 2.0)
    assert_missed(result, "timeout")
    assert 1.0 <= result.latency_s < 2.0
    assert result.usage == ZERO_USAGE
    assert ollama.disconnected.wait(3)
    assert result.documents is None and result.tool_log is None


def test_ollama_adviser_deadline_too_short_sends_nothing(ollama, adviser):
    assert_missed(ollama_leader(ollama).take_turn(adviser, 1.2), "timeout")
    assert ollama.requests == []


def test_ollama_adviser_http_errors(ollama, adviser):
    bot = ollama_leader(ollama)
    ollama.chat = lambda body: (500, {"error": "boom"})
    result = bot.take_turn(adviser, 60.0)
    assert_missed(result, "error: Ollama HTTP error (500)")
    assert result.usage == ZERO_USAGE
    ollama.chat = lambda body: (404, {"error": "model not found"})
    assert_missed(bot.take_turn(adviser, 60.0),
                  f"error: model {OLLAMA_MODEL} not found in Ollama (404)")
    ollama.chat = lambda body: (200, b"not json")
    assert_missed(bot.take_turn(adviser, 60.0), "error: Ollama sent an unreadable reply")


def test_ollama_adviser_server_gone_is_an_error(ollama, adviser):
    bot = ollama_leader(ollama)
    ollama.stop()
    result = bot.take_turn(adviser, 60.0)
    assert_missed(result, f"error: cannot reach Ollama at {ollama.host}")


def test_ollama_adviser_think_retry(ollama, adviser):
    seen = []

    def chat(body):
        seen.append("think" in body)
        if "think" in body:
            return 400, {"error": f"{OLLAMA_MODEL} does not support thinking"}
        return 200, paper_reply()
    ollama.chat = chat
    result = ollama_leader(ollama).take_turn(adviser, 60.0)
    assert result.orders == PAPER and seen == [True, False]
    assert ollama.body["format"] == ADVISER_JSON_SCHEMA


def test_one_ollama_object_plays_an_adviser_a_leader_and_a_general(ollama, adviser, seat,
                                                                   general):
    script(ollama, paper_reply(), tool_reply(fn("submit_orders", SEAT_ORDERS)), general_reply(),
           paper_reply())
    bot = ollama_leader(ollama)
    assert bot.take_turn(adviser, 60.0).orders == PAPER
    led = bot.take_turn(seat, 60.0)
    assert led.orders == SEAT_ORDERS and led.steps == 1 and led.tool_log is not None
    assert bot.take_turn(general, 60.0).orders == GENERAL_ORDERS
    again = bot.take_turn(adviser, 60.0)
    assert again.orders == PAPER and again.tool_log is None
    first, second, third, fourth = ollama.requests
    assert "tools" not in first and "tools" in second and "tools" not in third
    assert first["format"] == fourth["format"] == ADVISER_JSON_SCHEMA
    assert third["format"] == GENERAL_ORDERS_JSON_SCHEMA and "format" not in second
    # The leader's loop grew the shared context; nothing else differs.
    assert {**first, "options": None} == {**fourth, "options": None}


# ---------------------------------------------------------------------------
# Ollama: a leader's and a general's requests in a game with advisers
# ---------------------------------------------------------------------------

def test_ollama_leader_with_a_seat_single_call_is_unchanged_but_for_the_enum(ollama, full,
                                                                             seat_no_memory):
    ollama.chat = lambda body: (200, reply(content=json.dumps(SEAT_ORDERS)))
    result = ollama_leader(ollama).take_turn(seat_no_memory, 60.0)
    assert len(ollama.requests) == 1
    with_seat = copy.deepcopy(ollama.body)
    assert with_seat == {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": seat_no_memory.static_text()},
                     {"role": "user", "content": seat_no_memory.situation_text()}],
        "format": schema_for(seat_no_memory.static),
        "stream": False,
        "options": {"num_ctx": 8192, "num_predict": 1536, "temperature": 0.7},
        "keep_alive": "10m",
        "think": False,
    }
    assert advise_enum(with_seat["format"]) == ["assign", "dismiss", "advise"]
    ollama_leader(ollama).take_turn(fixed(full, staff_static(full, memory=False)), 60.0)
    stage_a = copy.deepcopy(ollama.body)
    assert advise_enum(stage_a["format"]) == ["assign", "dismiss"]
    advise_enum(stage_a["format"]).append("advise")
    assert stage_a == with_seat
    assert result.orders == SEAT_ORDERS


def test_ollama_leader_with_a_seat_still_plays_the_tool_loop(ollama, seat):
    script(ollama,
           tool_reply(fn("read_document", {"name": "war plan"})),
           tool_reply(fn("submit_orders", {**SEAT_ORDERS, "command": json.dumps(SEAT_COMMAND)})))
    result = ollama_leader(ollama).take_turn(seat, 60.0)
    assert result.orders == SEAT_ORDERS               # the string was parsed
    assert result.steps == 2 and result.documents is None
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "submit_orders"}]
    for body in ollama.requests:
        assert "format" not in body
        assert body["tools"] == functions(specs_for(seat.static))
        assert advise_enum(body["tools"][-1]["function"]["parameters"]) == [
            "assign", "dismiss", "advise"]
        assert body["options"]["num_predict"] == 1024      # the loop's own allowance


def test_ollama_general_request_is_unchanged_in_a_game_with_advisers(ollama, full, general):
    for briefing in (general, replace(general, static=general_static(
            full, adviser={"upkeep": 4}, command={"upkeep": 4}, memory=True))):
        ollama.requests.clear()
        ollama.chat = lambda body: (200, general_reply())
        result = ollama_leader(ollama).take_turn(briefing, 60.0)
        assert ollama.requests == [{
            "model": OLLAMA_MODEL,
            "messages": [{"role": "system", "content": general.static_text()},
                         {"role": "user", "content": general.situation_text()}],
            "format": GENERAL_ORDERS_JSON_SCHEMA,
            "stream": False,
            "options": {"num_ctx": 8192, "num_predict": 1536, "temperature": 0.7},
            "keep_alive": "10m",
            "think": False,
        }]
        assert result.orders == GENERAL_ORDERS
