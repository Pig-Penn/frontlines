"""Tests for the Claude-backed leader. No network and no real API calls.

Most tests drive a real ``anthropic.Anthropic`` client over an
``httpx2.MockTransport``, so the request body is the one the SDK really
serialises, error responses become the SDK's real typed exceptions, and
replies are parsed into real ``Message`` objects. If the SDK's shapes change,
these tests break.
"""

import json
from dataclasses import replace as _replace
from pathlib import Path

import anthropic
import httpx2
import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders import claude as claude_module
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.leaders.claude import (
    ClaudeLeader,
    MissingCredentialsError,
    cost_usd,
    load_prices,
    request_timeout,
)
from frontlines.leaders.tools import TOOL_NAMES, tool_specs
from frontlines.model import GameState, Settings
from frontlines.orders import ORDERS_JSON_SCHEMA, ORDERS_JSON_SCHEMA_FOG
from frontlines.storage import RunDir

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"
MODEL = "claude-haiku-5-5"
PRICED = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2")
ORDERS = {
    "unit_orders": [{"unit_ids": ["u1", "u4"], "action": "move", "target": "r09"},
                    {"unit_ids": ["u7"], "action": "hold", "target": None}],
    "builds": [{"unit_type": "infantry", "region": "r01", "count": 2}],
    "commentary": "Pushing north.",
}
USAGE = {"input_tokens": 1200, "output_tokens": 640,
         "cache_read_input_tokens": 2600, "cache_creation_input_tokens": 0}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def briefing():
    run_dir = RunDir(FIXTURE)
    turn = run_dir.read_turn(3)
    return build_briefing(GameState.from_dict(turn["state"]), run_dir.load_map(),
                          run_dir.load_catalog(),
                          Settings.from_dict(run_dir.read_manifest()["settings"]),
                          "ardenia", turn["record"])


class Server:
    """A fake API behind httpx2.MockTransport: records each request and
    answers with whatever ``reply`` returns (an httpx2.Response, or raises)."""

    def __init__(self, reply):
        self.reply = reply
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.reply(request)

    @property
    def body(self) -> dict:
        return json.loads(self.requests[-1].content)

    def client(self) -> anthropic.Anthropic:
        return anthropic.Anthropic(
            api_key="test-key-not-real", base_url="http://api.test.invalid",
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self)))


def message(content=None, stop_reason="end_turn", usage=None, model=MODEL) -> dict:
    if content is None:
        content = [{"type": "thinking", "thinking": "", "signature": "sig"},
                   {"type": "text", "text": json.dumps(ORDERS)}]
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": model,
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "stop_details": ({"type": "refusal", "category": "cyber", "explanation": None}
                             if stop_reason == "refusal" else None),
            "usage": dict(USAGE if usage is None else usage)}


def ok(payload: dict):
    return lambda request: httpx2.Response(200, json=payload)


def error(status: int, error_type: str, error_code: str | None = None):
    body = {"type": "error",
            "error": {"type": error_type, "message": "something went wrong"},
            "request_id": "req_test"}
    if error_code:
        body["error"]["details"] = {"error_code": error_code}
    return lambda request: httpx2.Response(status, json=body,
                                           headers={"request-id": "req_test"})


def leader_for(server: Server, model: str = MODEL, **kwargs) -> ClaudeLeader:
    return ClaudeLeader(model, "ardenia", client=server.client(), **kwargs)


def expected_cost(model: str, usage: dict) -> float:
    rates = load_prices()["models"][model]
    return (usage["input_tokens"] * rates["input"] + usage["output_tokens"] * rates["output"]
            + usage["cache_read_input_tokens"] * rates["cache_read"]
            + usage["cache_creation_input_tokens"] * rates["cache_write"]) / 1_000_000


# ---------------------------------------------------------------------------
# A normal turn and the request it sends
# ---------------------------------------------------------------------------

def test_normal_reply_becomes_orders_with_usage_latency_and_cost(briefing):
    server = Server(ok(message()))
    result = leader_for(server).take_turn(briefing, 120.0)
    assert isinstance(result, LeaderResult)
    assert result.orders == ORDERS
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.usage == USAGE
    assert result.latency_s >= 0.0
    assert result.cost_usd == pytest.approx(expected_cost(MODEL, USAGE))
    assert result.cost_usd > 0
    assert len(server.requests) == 1


def test_request_shape(briefing):
    server = Server(ok(message()))
    leader_for(server).take_turn(briefing, 120.0)
    request = server.requests[0]
    body = server.body
    assert request.method == "POST" and request.url.path == "/v1/messages"
    assert body["model"] == MODEL
    assert body["max_tokens"] == 16000
    assert body["system"] == [{"type": "text", "text": briefing.static_text(),
                               "cache_control": {"type": "ephemeral"}}]
    assert body["messages"] == [{"role": "user", "content": briefing.situation_text()}]
    assert body["thinking"] == {"type": "adaptive"}
    assert body["output_config"] == {
        "effort": "medium",
        "format": {"type": "json_schema", "schema": ORDERS_JSON_SCHEMA},
    }
    # Nothing that any of the four models rejects, and no silent model fallback.
    for key in ("temperature", "top_p", "top_k", "fallbacks", "stream", "tools",
                "tool_choice", "speed"):
        assert key not in body
    assert "anthropic-beta" not in request.headers


def test_timeout_fits_inside_the_deadline(briefing):
    server = Server(ok(message()))
    leader_for(server).take_turn(briefing, 120.0)
    timeout = server.requests[0].extensions["timeout"]
    phases = [timeout["connect"], timeout["read"], timeout["write"], timeout["pool"]]
    assert all(isinstance(p, float) and p > 0 for p in phases)
    assert sum(phases) < 120.0
    assert timeout["read"] > 90.0   # most of the budget is for waiting on the reply


@pytest.mark.parametrize("deadline", [5.0, 30.0, 120.0, 600.0])
def test_request_timeout_sums_below_deadline(deadline):
    timeout = request_timeout(deadline)
    total = timeout.connect + timeout.read + timeout.write + timeout.pool
    assert total < deadline
    assert deadline - total <= 3.0
    assert timeout.read > 0


def test_deadline_too_short_misses_without_a_call(briefing):
    server = Server(ok(message()))
    result = leader_for(server).take_turn(briefing, 1.0)
    assert result.missed_deadline and result.miss_reason == "timeout"
    assert server.requests == []


@pytest.mark.parametrize("effort", ["low", "high", "xhigh", "max"])
def test_effort_and_max_tokens_are_sent(briefing, effort):
    server = Server(ok(message()))
    leader_for(server, effort=effort, max_tokens=12000).take_turn(briefing, 120.0)
    assert server.body["output_config"]["effort"] == effort
    assert server.body["max_tokens"] == 12000


@pytest.mark.parametrize("model", PRICED)
def test_same_request_for_every_supported_model(briefing, model):
    server = Server(ok(message(model=model)))
    result = leader_for(server, model=model).take_turn(briefing, 120.0)
    assert server.body["model"] == model
    assert server.body["thinking"] == {"type": "adaptive"}
    assert result.orders == ORDERS
    assert result.cost_usd == pytest.approx(expected_cost(model, USAGE))


def test_bad_constructor_arguments():
    client = Server(ok(message())).client()
    with pytest.raises(ValueError):
        ClaudeLeader(MODEL, "ardenia", effort="extreme", client=client)
    with pytest.raises(ValueError):
        ClaudeLeader(MODEL, "ardenia", max_tokens=0, client=client)
    with pytest.raises(ValueError):
        ClaudeLeader("", "ardenia", client=client)


def test_leader_attributes():
    leader = ClaudeLeader(MODEL, "ardenia", client=Server(ok(message())).client())
    assert leader.kind == "claude"
    assert leader.model == MODEL


# ---------------------------------------------------------------------------
# Model-side outcomes that are not orders
# ---------------------------------------------------------------------------

def test_refusal_is_checked_before_content(briefing):
    # A mid-stream refusal can leave valid-looking partial JSON in content.
    usage = dict(USAGE, output_tokens=12)
    reply = message(content=[{"type": "text", "text": json.dumps(ORDERS)}],
                    stop_reason="refusal", usage=usage)
    result = leader_for(Server(ok(reply))).take_turn(briefing, 120.0)
    assert result.orders is None
    assert result.missed_deadline and result.miss_reason == "refusal"
    assert result.usage == usage
    assert result.cost_usd == pytest.approx(expected_cost(MODEL, usage))


def test_refusal_with_empty_content(briefing):
    reply = message(content=[], stop_reason="refusal",
                    usage=dict(USAGE, output_tokens=0))
    result = leader_for(Server(ok(reply))).take_turn(briefing, 120.0)
    assert result.miss_reason == "refusal"


@pytest.mark.parametrize("stop", ["max_tokens", "model_context_window_exceeded"])
def test_truncated(briefing, stop):
    usage = dict(USAGE, output_tokens=8000)
    reply = message(content=[{"type": "thinking", "thinking": "", "signature": "s"},
                             {"type": "text", "text": '{"unit_orders": [{"unit_ids"'}],
                    stop_reason=stop, usage=usage)
    result = leader_for(Server(ok(reply))).take_turn(briefing, 120.0)
    assert result.orders is None
    assert result.missed_deadline and result.miss_reason == "truncated"
    assert result.usage == usage
    assert result.cost_usd == pytest.approx(expected_cost(MODEL, usage))


@pytest.mark.parametrize("content", [
    [{"type": "text", "text": "I will move my tanks north."}],
    [{"type": "text", "text": "[1, 2, 3]"}],
    [{"type": "text", "text": "\"orders\""}],
    [{"type": "thinking", "thinking": "", "signature": "s"}],
    [],
])
def test_invalid_output(briefing, content):
    result = leader_for(Server(ok(message(content=content)))).take_turn(briefing, 120.0)
    assert result.orders is None
    assert result.missed_deadline and result.miss_reason == "invalid_output"
    assert result.usage == USAGE
    assert result.cost_usd > 0


def test_orders_are_not_checked_against_game_rules(briefing):
    nonsense = {"unit_orders": [{"unit_ids": ["u999"], "action": "move", "target": "r99"}],
                "builds": [], "commentary": ""}
    reply = message(content=[{"type": "text", "text": json.dumps(nonsense)}])
    result = leader_for(Server(ok(reply))).take_turn(briefing, 120.0)
    assert result.orders == nonsense and not result.missed_deadline


# ---------------------------------------------------------------------------
# Transport and API errors
# ---------------------------------------------------------------------------

def raises(exc_type):
    def reply(request):
        raise exc_type("simulated", request=request)
    return reply


def test_timeout(briefing):
    server = Server(raises(httpx2.ReadTimeout))
    result = leader_for(server).take_turn(briefing, 120.0)
    assert result.orders is None
    assert result.missed_deadline and result.miss_reason == "timeout"
    assert result.usage == {"input_tokens": 0, "output_tokens": 0,
                            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    assert result.cost_usd == 0.0
    assert len(server.requests) == 1     # no retry


def test_connection_error(briefing):
    server = Server(raises(httpx2.ConnectError))
    result = leader_for(server).take_turn(briefing, 120.0)
    assert result.miss_reason == "error: connection to the API failed"
    assert len(server.requests) == 1


@pytest.mark.parametrize("status, error_type, code, reason", [
    (400, "invalid_request_error", None, "error: bad request (400) [invalid_request_error]"),
    (401, "authentication_error", None, "error: authentication failed (401); run `ant auth "
     "login`, or set ANTHROPIC_API_KEY in your user environment"),
    (402, "billing_error", None, "error: billing problem (402) [billing_error]"),
    (403, "permission_error", None, "error: permission denied (403) [permission_error]"),
    (404, "not_found_error", None, f"error: model {MODEL} not found or not available (404)"),
    (429, "rate_limit_error", None, "error: rate limited (429) [rate_limit_error]"),
    (429, "rate_limit_error", "enforced_spend_limit_reached",
     "error: rate limited (429) [enforced_spend_limit_reached]"),
    (500, "api_error", None, "error: API server error (500)"),
    (503, "api_error", None, "error: API server error (503)"),
    (529, "overloaded_error", None, "error: API overloaded (529)"),
    (413, "request_too_large", None, "error: API error (413) [request_too_large]"),
])
def test_api_errors_map_to_reasons_without_raising_or_retrying(briefing, status, error_type,
                                                               code, reason):
    server = Server(error(status, error_type, code))
    result = leader_for(server).take_turn(briefing, 120.0)
    assert result.orders is None
    assert result.missed_deadline
    assert result.miss_reason == reason
    assert result.cost_usd == 0.0
    assert len(server.requests) == 1     # SDK retries are off: exactly one call per turn


def test_error_classes_come_from_the_sdk():
    # The mock transport above produces these exact SDK classes; check the
    # mapping by class too, so a renamed class fails here.
    request = httpx2.Request("POST", "http://api.test.invalid/v1/messages")
    response = httpx2.Response(529, request=request)
    err = anthropic.OverloadedError("overloaded", response=response, body=None)
    assert isinstance(err, anthropic.InternalServerError)
    assert claude_module._error_reason(err, MODEL) == "error: API overloaded (529)"
    assert claude_module._error_reason(anthropic.APITimeoutError(request), MODEL) == "timeout"


class FakeMessages:
    def __init__(self, exc):
        self.exc = exc
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        raise self.exc


class FakeClient:
    """A bare stand-in with no ``with_options``, as a test might inject."""

    def __init__(self, exc):
        self.messages = FakeMessages(exc)


def test_injected_fake_client_and_credentials_error_at_request_time(briefing):
    fake = FakeClient(anthropic.CredentialsError("profile could not be refreshed"))
    result = ClaudeLeader(MODEL, "ardenia", client=fake).take_turn(briefing, 60.0)
    assert result.missed_deadline
    assert result.miss_reason.startswith("error: credentials could not be loaded")
    assert "ant auth login" in result.miss_reason and "ANTHROPIC_API_KEY" in result.miss_reason
    (kwargs,) = fake.messages.calls
    timeout = kwargs["timeout"]
    assert timeout.connect + timeout.read + timeout.write + timeout.pool < 60.0
    assert kwargs["output_config"]["format"]["schema"] == ORDERS_JSON_SCHEMA


# ---------------------------------------------------------------------------
# Credentials
# ---------------------------------------------------------------------------

CREDENTIAL_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE",
                  "ANTHROPIC_FEDERATION_RULE_ID", "ANTHROPIC_ORGANIZATION_ID",
                  "ANTHROPIC_IDENTITY_TOKEN", "ANTHROPIC_IDENTITY_TOKEN_FILE",
                  "ANTHROPIC_SERVICE_ACCOUNT_ID", "ANTHROPIC_WORKSPACE_ID",
                  "ANTHROPIC_BASE_URL")


@pytest.fixture
def no_credentials(monkeypatch, tmp_path):
    # Point every place the SDK looks for a stored login at an empty folder.
    for name in CREDENTIAL_ENV + ("ANTHROPIC_CONFIG_DIR",):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))


def test_missing_credentials_fail_at_construction(no_credentials):
    with pytest.raises(MissingCredentialsError) as info:
        ClaudeLeader(MODEL, "ardenia")
    text = str(info.value)
    assert text == claude_module.NO_CREDENTIALS_MESSAGE
    assert "\n" not in text
    assert "ant auth login" in text and "ANTHROPIC_API_KEY" in text
    assert isinstance(info.value, ValueError)


def test_unloadable_login_fails_at_construction(no_credentials, monkeypatch, tmp_path):
    # With ANTHROPIC_CONFIG_DIR set, the SDK raises CredentialsError when the
    # profile there cannot be loaded.
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path / "empty-config"))
    with pytest.raises(MissingCredentialsError) as info:
        ClaudeLeader(MODEL, "ardenia")
    text = str(info.value)
    assert text == claude_module.BAD_CREDENTIALS_MESSAGE
    assert "\n" not in text and "ant auth login" in text and "ANTHROPIC_API_KEY" in text


def test_make_leader_reports_missing_credentials(no_credentials):
    with pytest.raises(MissingCredentialsError):
        make_leader({"kind": "claude", "model": MODEL}, "ardenia", 42)


def test_env_credentials_build_without_a_network_call(no_credentials, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    leader = make_leader({"kind": "claude", "model": MODEL}, "valmark", 42)
    assert isinstance(leader, ClaudeLeader)
    assert leader.model == MODEL and leader.nation_id == "valmark"
    assert leader.effort == "medium" and leader.max_tokens == 16000
    assert leader._client.max_retries == 0
    assert leader._client.api_key == "test-key-not-real"   # the retry-free copy keeps the credential


# ---------------------------------------------------------------------------
# Prices and cost
# ---------------------------------------------------------------------------

def test_price_file_has_required_models_and_fields():
    prices = load_prices()
    assert isinstance(prices["as_of"], str) and prices["as_of"]
    assert isinstance(prices["source"], str) and prices["source"]
    for model in PRICED:
        rates = prices["models"][model]
        for field in ("input", "output", "cache_read", "cache_write"):
            assert isinstance(rates[field], (int, float)) and rates[field] > 0, (model, field)
        assert rates["cache_read"] < rates["input"] < rates["cache_write"] < rates["output"]
    assert load_prices(claude_module.PRICES_PATH) == prices


@pytest.mark.parametrize("model, expected", [
    # 1000 input, 500 output, 3000 cache read, 2000 cache write
    ("claude-haiku-5-5", (1000 * 0.10 + 500 * 0.50 + 3000 * 0.01 + 2000 * 0.125) / 1e6),
    ("claude-sonnet-5-5", (1000 * 2.00 + 500 * 10.00 + 3000 * 0.10 + 2000 * 2.50) / 1e6),
    ("claude-opus-5-5", (1000 * 4.00 + 500 * 20.00 + 3000 * 0.20 + 2000 * 5.00) / 1e6),
    ("claude-fable-5-2", (1000 * 8.00 + 500 * 40.00 + 3000 * 0.20 + 2000 * 10.00) / 1e6),
])
def test_cost_arithmetic(model, expected):
    usage = {"input_tokens": 1000, "output_tokens": 500,
             "cache_read_input_tokens": 3000, "cache_creation_input_tokens": 2000}
    assert cost_usd(model, usage) == pytest.approx(expected)


def test_cache_tokens_are_not_double_counted():
    # input_tokens is the uncached remainder: a fully cached prompt costs only
    # the cache read, not the read plus the full input price.
    cached = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 0}
    assert cost_usd("claude-sonnet-5-5", cached) == pytest.approx(0.10)
    written = dict(cached, cache_read_input_tokens=0, cache_creation_input_tokens=1_000_000)
    assert cost_usd("claude-sonnet-5-5", written) == pytest.approx(2.50)
    # Haiku 5.5 below its 100K-token long-prompt threshold.
    small = dict(cached, cache_read_input_tokens=80_000)
    assert cost_usd("claude-haiku-5-5", small) == pytest.approx(80_000 * 0.01 / 1e6)


def test_haiku_long_prompt_tier():
    at_limit = {"input_tokens": 50_000, "output_tokens": 1000,
                "cache_read_input_tokens": 30_000, "cache_creation_input_tokens": 20_000}
    assert cost_usd("claude-haiku-5-5", at_limit) == pytest.approx(
        (50_000 * 0.10 + 1000 * 0.50 + 30_000 * 0.01 + 20_000 * 0.125) / 1e6)
    over = dict(at_limit, input_tokens=50_001)
    assert cost_usd("claude-haiku-5-5", over) == pytest.approx(
        (50_001 * 0.50 + 1000 * 2.50 + 30_000 * 0.05 + 20_000 * 0.625) / 1e6)
    # Other models have one rate card at any length.
    big = {"input_tokens": 500_000, "output_tokens": 0,
           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    assert cost_usd("claude-sonnet-5-5", big) == pytest.approx(1.0)


def test_unknown_model_costs_nothing(briefing):
    usage = {"input_tokens": 1000, "output_tokens": 500,
             "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    assert cost_usd("claude-unknown-9", usage) == 0.0
    assert cost_usd(MODEL, {}) == 0.0


def test_a_model_without_prices_cannot_be_built(no_credentials):
    """An unpriced model would report 0.0 a turn and the cost cap would never
    stop it, so the leader refuses to start. Checked before credentials."""
    client = Server(ok(message(model="claude-unknown-9"))).client()
    for build in (lambda: ClaudeLeader("claude-unknown-9", "ardenia", client=client),
                  lambda: ClaudeLeader("claude-unknown-9", "ardenia"),
                  lambda: make_leader({"kind": "claude", "model": "claude-unknown-9"},
                                      "ardenia", 42)):
        with pytest.raises(ValueError) as info:
            build()
        text = str(info.value)
        assert not isinstance(info.value, MissingCredentialsError)
        assert "\n" not in text
        assert "claude-unknown-9" in text and "frontlines/data/prices.json" in text
    # Every model in the table can be built.
    for model in load_prices()["models"]:
        assert ClaudeLeader(model, "ardenia", client=client).model == model


def test_a_price_entry_that_is_not_a_rate_card_does_not_count(monkeypatch):
    broken = dict(load_prices(), models={"claude-odd-1": "free"})
    monkeypatch.setattr(claude_module, "_default_prices", lambda: broken)
    with pytest.raises(ValueError, match="no prices for model 'claude-odd-1'"):
        ClaudeLeader("claude-odd-1", "ardenia", client=Server(ok(message())).client())


# ---------------------------------------------------------------------------
# Phase 2: the schema follows the fog setting (contracts 6.9.1, 7.6)
# ---------------------------------------------------------------------------

def fogged_copy(briefing, fog):
    from dataclasses import replace
    return replace(briefing, static={**briefing.static, "fog": fog})


@pytest.mark.parametrize("fog, schema", [(True, ORDERS_JSON_SCHEMA_FOG),
                                         (False, ORDERS_JSON_SCHEMA)])
def test_the_schema_follows_the_briefings_fog_setting(briefing, fog, schema):
    server = Server(ok(message()))
    leader_for(server).take_turn(fogged_copy(briefing, fog), 120.0)
    assert server.body["output_config"]["format"] == {"type": "json_schema", "schema": schema}


def test_a_briefing_without_fog_uses_the_phase_1_schema(briefing):
    assert "fog" not in briefing.static or briefing.static["fog"] is False
    server = Server(ok(message()))
    leader_for(server).take_turn(briefing, 120.0)
    assert server.body["output_config"]["format"]["schema"] == ORDERS_JSON_SCHEMA


# ---------------------------------------------------------------------------
# Phase 3: the tool loop with memory on (contracts 8.6, 8.8)
# ---------------------------------------------------------------------------

STEP_USAGE = {"input_tokens": 300, "output_tokens": 120,
              "cache_read_input_tokens": 2500, "cache_creation_input_tokens": 400}
WAR_PLAN = "Take r09 from the south."


def history_text(turn):
    return f"RECORD OF TURN {turn}: nothing happened." if 1 <= turn <= 3 else None


@pytest.fixture(scope="module")
def memory_briefing():
    run_dir = RunDir(FIXTURE)
    turn = run_dir.read_turn(3)
    settings = _replace(Settings.from_dict(run_dir.read_manifest()["settings"]), memory=True)
    workspaces = {"ardenia": {"war plan": {"text": WAR_PLAN, "written_turn": 2}}, "valmark": {}}
    result = build_briefing(GameState.from_dict(turn["state"]), run_dir.load_map(),
                            run_dir.load_catalog(), settings, "ardenia", turn["record"],
                            workspaces=workspaces, history=history_text)
    assert result.static["memory"] is True
    assert result.static["doc_max_count"] == 8 and result.static["doc_max_chars"] == 2000
    return result


def call(block_id, name, args):
    return {"type": "tool_use", "id": block_id, "name": name, "input": args}


def thinking(signature="sig-1"):
    return {"type": "thinking", "thinking": "", "signature": signature}


def step(*blocks, stop="tool_use", usage=None):
    return message(content=list(blocks), stop_reason=stop,
                   usage=dict(STEP_USAGE if usage is None else usage))


class Script(Server):
    """A fake API that answers each request with the next scripted reply: a
    message dict, or a function of the request (to raise or misbehave)."""

    def __init__(self, *replies):
        self.replies = list(replies)
        super().__init__(self._next)

    def _next(self, request):
        reply = self.replies.pop(0)
        if callable(reply):
            return reply(request)
        return httpx2.Response(200, json=reply)

    def bodies(self) -> list[dict]:
        return [json.loads(request.content) for request in self.requests]


def submit(block_id="t9", orders=None):
    return call(block_id, "submit_orders", ORDERS if orders is None else orders)


def test_memory_off_sends_exactly_the_phase_2_request(briefing):
    assert not briefing.static.get("memory")
    server = Server(ok(message()))
    result = leader_for(server, max_steps=4).take_turn(briefing, 120.0)
    assert server.body == {
        "model": MODEL,
        "max_tokens": 16000,
        "system": [{"type": "text", "text": briefing.static_text(),
                    "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": briefing.situation_text()}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "medium",
                          "format": {"type": "json_schema", "schema": ORDERS_JSON_SCHEMA}},
    }
    assert len(server.requests) == 1
    assert result.orders == ORDERS
    assert result.documents is None and result.tool_log is None and result.steps == 0


def test_three_step_loop_reads_writes_and_submits(memory_briefing):
    server = Script(
        step(thinking(), call("t1", "read_document", {"name": "war plan"})),
        step(call("t2", "write_document", {"name": "enemy notes", "text": "T4: quiet."})),
        step(submit()),
    )
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.steps == 3 and len(server.requests) == 3
    assert result.documents == {"enemy notes": "T4: quiet.", "war plan": WAR_PLAN}
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "write_document", "name": "enemy notes"},
                               {"tool": "submit_orders"}]
    assert result.usage == {name: 3 * value for name, value in STEP_USAGE.items()}
    assert result.latency_s >= 0.0
    bodies = server.bodies()
    first, second, third = bodies
    assert first["messages"] == [{"role": "user", "content": memory_briefing.situation_text()}]
    # Each request repeats the previous one's messages and appends to them.
    assert second["messages"][:1] == first["messages"]
    assert third["messages"][:3] == second["messages"]
    assert second["messages"][1] == {"role": "assistant", "content": [
        thinking(), call("t1", "read_document", {"name": "war plan"})]}
    (result_block,) = second["messages"][2]["content"]
    assert second["messages"][2]["role"] == "user"
    assert result_block["type"] == "tool_result" and result_block["tool_use_id"] == "t1"
    assert WAR_PLAN in result_block["content"] and "is_error" not in result_block
    assert "enemy notes" in third["messages"][4]["content"][0]["content"]


def test_parallel_calls_are_answered_in_one_user_message(memory_briefing):
    server = Script(
        step(call("a", "read_document", {"name": "war plan"}),
             call("b", "append_document", {"name": "log", "text": "T4 start"}),
             call("c", "past_turn", {"turn": 2})),
        step(submit()),
    )
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS and result.steps == 2
    second = server.bodies()[1]
    assert len(second["messages"]) == 3
    reply = second["messages"][2]
    assert reply["role"] == "user"
    assert [block["tool_use_id"] for block in reply["content"]] == ["a", "b", "c"]
    assert all(block["type"] == "tool_result" for block in reply["content"])
    assert "RECORD OF TURN 2" in reply["content"][2]["content"]
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "append_document", "name": "log"},
                               {"tool": "past_turn", "turn": 2},
                               {"tool": "submit_orders"}]
    assert result.documents == {"log": "T4 start", "war plan": WAR_PLAN}


def test_a_failed_call_is_marked_is_error(memory_briefing):
    server = Script(
        step(call("a", "read_document", {"name": "no such doc"}),
             call("b", "past_turn", {"turn": 99}),
             call("c", "read_document", {"name": "war plan"})),
        step(submit()),
    )
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    blocks = server.bodies()[1]["messages"][2]["content"]
    assert [block.get("is_error") for block in blocks] == [True, True, None]
    assert blocks[0]["content"].startswith("Error:")
    assert result.tool_log[0] == {"tool": "read_document", "name": "no such doc", "error": True}
    assert result.tool_log[1] == {"tool": "past_turn", "turn": 99, "error": True}
    assert result.orders == ORDERS and result.documents is None


def test_a_reply_without_a_tool_call_gets_the_reminder(memory_briefing):
    prose = [thinking(), {"type": "text", "text": json.dumps(ORDERS)}]
    server = Script(step(*prose, stop="end_turn"), step(submit()))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS and result.steps == 2
    messages = server.bodies()[1]["messages"]
    assert messages[1] == {"role": "assistant", "content": prose}
    assert messages[2] == {"role": "user", "content": [
        {"type": "text", "text": claude_module.REMINDER}]}
    assert claude_module.REMINDER == ("Call submit_orders to end your turn; orders written "
                                      "as text are not read.")


def test_an_empty_reply_is_not_sent_back(memory_briefing):
    server = Script(step(stop="end_turn"), step(submit()))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS
    messages = server.bodies()[1]["messages"]
    assert [m["role"] for m in messages] == ["user", "user"]
    assert messages[1]["content"] == [{"type": "text", "text": claude_module.REMINDER}]


def test_running_out_of_steps_is_no_orders_and_keeps_documents(memory_briefing):
    server = Script(
        step(call("a", "write_document", {"name": "plan b", "text": "Hold."})),
        step(call("b", "delete_document", {"name": "war plan"})),
        step(call("c", "append_document", {"name": "plan b", "text": "Then push."})),
    )
    result = leader_for(server, max_steps=3).take_turn(memory_briefing, 120.0)
    assert result.orders is None
    assert result.missed_deadline and result.miss_reason == "no_orders"
    assert result.steps == 3 and len(server.requests) == 3
    # The last step's calls still ran.
    assert result.documents == {"plan b": "Hold.\nThen push."}
    assert [entry["tool"] for entry in result.tool_log] == [
        "write_document", "delete_document", "append_document"]
    assert result.usage == {name: 3 * value for name, value in STEP_USAGE.items()}
    bodies = server.bodies()
    # The closing note rides only on the message before the last step.
    assert bodies[2]["messages"][-1]["content"][-1] == {
        "type": "text", "text": "This is your last step: call submit_orders now."}
    assert bodies[2]["messages"][-1]["content"][0]["type"] == "tool_result"
    assert all(block["type"] == "tool_result" for block in bodies[1]["messages"][-1]["content"])


def test_the_last_step_note_follows_a_reminder_too(memory_briefing):
    server = Script(step({"type": "text", "text": "Thinking it over."}, stop="end_turn"),
                    step(stop="end_turn"))
    result = leader_for(server, max_steps=2).take_turn(memory_briefing, 120.0)
    assert result.miss_reason == "no_orders" and result.steps == 2
    assert server.bodies()[1]["messages"][-1]["content"] == [
        {"type": "text", "text": claude_module.REMINDER},
        {"type": "text", "text": claude_module.LAST_STEP_NOTE}]
    assert result.documents is None and result.tool_log == []


def test_one_step_turn_carries_the_note_in_the_first_message(memory_briefing):
    server = Script(step(submit()))
    result = leader_for(server, max_steps=1).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS and result.steps == 1
    assert server.body["messages"] == [{"role": "user", "content": [
        {"type": "text", "text": memory_briefing.situation_text()},
        {"type": "text", "text": claude_module.LAST_STEP_NOTE}]}]


def test_calls_after_a_successful_submit_are_not_run(memory_briefing):
    server = Script(step(submit("a"), call("b", "write_document", {"name": "x", "text": "y"})))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS and result.steps == 1 and len(server.requests) == 1
    assert result.tool_log == [{"tool": "submit_orders"}]
    assert result.documents is None


def test_a_submit_with_a_non_object_is_an_error_and_the_loop_goes_on(memory_briefing):
    class Block:
        type = "tool_use"
        id = "a"
        name = "submit_orders"
        input = ["not", "orders"]

    class Write(Block):
        id = "b"
        name = "write_document"
        input = {"name": "x", "text": "y"}

    class Reply:
        def __init__(self, content, stop="tool_use"):
            self.content = content
            self.stop_reason = stop
            self.usage = None

    class Messages:
        def __init__(self):
            self.calls = []
            self.replies = [Reply([Block(), Write()]),
                            Reply([type("S", (Block,), {"input": ORDERS, "id": "c"})()])]

        def create(self, **kwargs):
            self.calls.append(kwargs)
            return self.replies.pop(0)

    fake = type("Fake", (), {})()
    fake.messages = Messages()
    result = ClaudeLeader(MODEL, "ardenia", client=fake).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS and result.steps == 2
    results = fake.messages.calls[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["a", "b"]
    assert results[0]["is_error"] is True and "is_error" not in results[1]
    assert result.documents == {"war plan": WAR_PLAN, "x": "y"}
    assert result.usage == {name: 0 for name in STEP_USAGE}


def test_refusal_mid_loop(memory_briefing):
    refused_usage = dict(STEP_USAGE, output_tokens=5)
    server = Script(
        step(call("a", "write_document", {"name": "notes", "text": "x"})),
        step(call("b", "write_document", {"name": "other", "text": "y"}),
             stop="refusal", usage=refused_usage),
    )
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders is None and result.miss_reason == "refusal"
    assert result.steps == 2
    assert result.documents == {"notes": "x", "war plan": WAR_PLAN}    # the refused call never ran
    assert result.tool_log == [{"tool": "write_document", "name": "notes"}]
    assert result.usage == {name: STEP_USAGE[name] + refused_usage[name] for name in STEP_USAGE}
    assert result.cost_usd == pytest.approx(expected_cost(MODEL, STEP_USAGE)
                                            + expected_cost(MODEL, refused_usage))


@pytest.mark.parametrize("stop", ["max_tokens", "model_context_window_exceeded"])
def test_truncated_reply_ends_the_loop_without_running_its_tools(memory_briefing, stop):
    server = Script(step(thinking(), call("a", "write_document", {"name": "n", "text": "cut"}),
                         stop=stop))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders is None and result.miss_reason == "truncated"
    assert result.steps == 1 and result.tool_log == [] and result.documents is None
    assert result.usage == STEP_USAGE


def test_api_error_on_step_two_keeps_step_one(memory_briefing):
    server = Script(step(call("a", "write_document", {"name": "notes", "text": "x"})),
                    error(529, "overloaded_error"))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders is None and result.miss_reason == "error: API overloaded (529)"
    assert result.steps == 2 and len(server.requests) == 2       # no retry
    assert result.usage == STEP_USAGE
    assert result.cost_usd == pytest.approx(expected_cost(MODEL, STEP_USAGE))
    assert result.documents == {"notes": "x", "war plan": WAR_PLAN}
    assert result.tool_log == [{"tool": "write_document", "name": "notes"}]


def test_sdk_timeout_mid_loop(memory_briefing):
    server = Script(step(call("a", "write_document", {"name": "n", "text": "x"})),
                    raises(httpx2.ReadTimeout))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.miss_reason == "timeout" and result.steps == 2
    assert result.documents == {"n": "x", "war plan": WAR_PLAN}


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_each_step_gets_the_time_left(memory_briefing, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(claude_module, "_clock", clock)

    def slow(payload, seconds):
        def reply(request):
            clock.now += seconds
            return httpx2.Response(200, json=payload)
        return reply

    server = Script(slow(step(call("a", "read_document", {"name": "war plan"})), 70.0),
                    slow(step(submit()), 10.0))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders == ORDERS and result.steps == 2
    totals = [sum(r.extensions["timeout"][k] for k in ("connect", "read", "write", "pool"))
              for r in server.requests]
    assert 115.0 < totals[0] < 120.0
    assert 45.0 < totals[1] < 50.0             # 50 seconds were left
    assert result.latency_s == pytest.approx(80.0)


def test_the_deadline_running_out_between_steps(memory_briefing, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(claude_module, "_clock", clock)

    def slow(request):
        clock.now += 119.0
        return httpx2.Response(200, json=step(call("a", "write_document",
                                                   {"name": "n", "text": "x"})))

    server = Script(slow)
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    assert result.orders is None and result.miss_reason == "timeout"
    assert result.steps == 1 and len(server.requests) == 1
    assert result.documents == {"n": "x", "war plan": WAR_PLAN}
    assert result.tool_log == [{"tool": "write_document", "name": "n"}]
    assert result.usage == STEP_USAGE


def test_no_time_for_a_first_step(memory_briefing):
    server = Script()
    result = leader_for(server).take_turn(memory_briefing, 1.0)
    assert result.miss_reason == "timeout" and result.steps == 0
    assert result.tool_log == [] and result.documents is None
    assert server.requests == []


def test_cost_is_summed_call_by_call(memory_briefing):
    # Haiku 5.5 switches to its long-context rates above 100K prompt tokens in
    # ONE call: two 60K-token calls are each priced at the normal rate.
    big = {"input_tokens": 60_000, "output_tokens": 500,
           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    server = Script(step(call("a", "read_document", {"name": "war plan"}), usage=big),
                    step(submit(), usage=big))
    result = leader_for(server).take_turn(memory_briefing, 120.0)
    per_call = cost_usd(MODEL, big)
    assert result.cost_usd == pytest.approx(2 * per_call)
    assert result.cost_usd != pytest.approx(cost_usd(MODEL, result.usage))
    assert result.usage["input_tokens"] == 120_000


def test_loop_request_shape(memory_briefing):
    server = Script(step(call("a", "read_document", {"name": "war plan"})), step(submit()))
    leader_for(server, effort="high").take_turn(memory_briefing, 120.0)
    first, second = server.bodies()
    fog = bool(memory_briefing.static.get("fog"))
    expected_tools = [dict(spec, strict=True) for spec in tool_specs(fog)]
    for body in (first, second):
        assert [tool["name"] for tool in body["tools"]] == list(TOOL_NAMES)
        assert body["tools"] == expected_tools
        assert all(tool["strict"] is True for tool in body["tools"])
        assert body["tool_choice"] == {"type": "auto"}
        assert body["output_config"] == {"effort": "high"}       # no format in the loop
        assert body["thinking"] == {"type": "adaptive"}
        assert body["system"] == [{"type": "text", "text": memory_briefing.static_text(),
                                   "cache_control": {"type": "ephemeral"}}]
        assert body["cache_control"] == {"type": "ephemeral"}    # caches the growing conversation
        assert body["model"] == MODEL and body["max_tokens"] == 16000
        for key in ("temperature", "top_p", "top_k", "fallbacks", "stream", "speed"):
            assert key not in body
    assert first["tools"] == second["tools"] and first["system"] == second["system"]
    for request in server.requests:
        assert "anthropic-beta" not in request.headers
    # The orders schema is submit_orders' input schema.
    schema = ORDERS_JSON_SCHEMA_FOG if fog else ORDERS_JSON_SCHEMA
    assert first["tools"][-1]["input_schema"] == schema


@pytest.mark.parametrize("fog, schema", [(True, ORDERS_JSON_SCHEMA_FOG),
                                         (False, ORDERS_JSON_SCHEMA)])
def test_submit_orders_schema_follows_fog(memory_briefing, fog, schema):
    server = Script(step(submit()))
    leader_for(server).take_turn(fogged_copy(memory_briefing, fog), 120.0)
    assert server.body["tools"][-1]["name"] == "submit_orders"
    assert server.body["tools"][-1]["input_schema"] == schema


def test_thinking_blocks_go_back_unchanged(memory_briefing):
    content = [{"type": "thinking", "thinking": "Weigh the north.", "signature": "EqQBCkgIAR"},
               {"type": "text", "text": "Checking my plan."},
               call("toolu_01", "read_document", {"name": "war plan"})]
    server = Script(step(*content), step(submit()))
    leader_for(server).take_turn(memory_briefing, 120.0)
    assert server.bodies()[1]["messages"][1] == {"role": "assistant", "content": content}


def test_an_unexpected_failure_is_a_miss_that_keeps_documents(memory_briefing):
    class Messages:
        def __init__(self):
            self.n = 0

        def create(self, **kwargs):
            self.n += 1
            if self.n == 1:
                return type("R", (), {
                    "stop_reason": "tool_use", "usage": None,
                    "content": [type("B", (), {"type": "tool_use", "id": "a",
                                               "name": "write_document",
                                               "input": {"name": "n", "text": "x"}})()]})()
            raise RuntimeError("boom")

    fake = type("Fake", (), {})()
    fake.messages = Messages()
    result = ClaudeLeader(MODEL, "ardenia", client=fake).take_turn(memory_briefing, 120.0)
    assert result.miss_reason == "error: RuntimeError" and result.steps == 2
    assert result.documents == {"n": "x", "war plan": WAR_PLAN}


@pytest.mark.parametrize("bad", [0, 21, -1, True, False, "3", 3.0, None])
def test_max_steps_must_be_an_integer_from_1_to_20(bad):
    client = Server(ok(message())).client()
    with pytest.raises(ValueError, match="max_steps"):
        ClaudeLeader(MODEL, "ardenia", max_steps=bad, client=client)


def test_max_steps_default_and_bounds():
    client = Server(ok(message())).client()
    assert ClaudeLeader(MODEL, "ardenia", client=client).max_steps == 6
    assert ClaudeLeader(MODEL, "ardenia", max_steps=1, client=client).max_steps == 1
    assert ClaudeLeader(MODEL, "ardenia", max_steps=20, client=client).max_steps == 20


def test_make_leader_passes_max_steps(no_credentials, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    leader = make_leader({"kind": "claude", "model": MODEL, "max_steps": 3}, "ardenia", 42)
    assert isinstance(leader, ClaudeLeader) and leader.max_steps == 3
    with pytest.raises(ValueError, match="max_steps"):
        make_leader({"kind": "claude", "model": MODEL, "max_steps": 30}, "ardenia", 42)


# ---------------------------------------------------------------------------
# Phase 4 stage A: the schema follows the economy setting (contracts 10.5)
# ---------------------------------------------------------------------------

def economy_copy(briefing, fog, economy):
    from dataclasses import replace
    return replace(briefing, static={**briefing.static, "fog": fog, "economy": economy})


@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("economy", [True, False])
def test_the_schema_follows_the_briefings_economy_setting(briefing, fog, economy):
    from frontlines.orders import orders_schema
    server = Server(ok(message()))
    leader_for(server).take_turn(economy_copy(briefing, fog, economy), 120.0)
    schema = server.body["output_config"]["format"]["schema"]
    assert schema == orders_schema(fog, economy)
    assert ("construct" in schema["properties"]) is economy


@pytest.mark.parametrize("economy", [True, False])
def test_submit_orders_schema_follows_the_economy(memory_briefing, economy):
    from frontlines.orders import orders_schema
    server = Script(step(submit()))
    leader_for(server).take_turn(economy_copy(memory_briefing, True, economy), 120.0)
    assert server.body["tools"][-1]["name"] == "submit_orders"
    assert server.body["tools"][-1]["input_schema"] == orders_schema(True, economy)
    assert server.body["tools"][-1]["strict"] is True


def test_a_battle_prompt_brings_its_own_schema():
    """Battle mode asks through the same leader (battle contracts section 11)."""
    from frontlines.battle.briefing import Prompt
    schema = {"type": "object", "properties": {"plan": {"type": "string"}}, "required": ["plan"],
              "additionalProperties": False}
    server = Server(ok(message()))
    leader_for(server).take_turn(Prompt("RULES", "NOW", schema), 60)
    body = server.body
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": schema}
    assert "tools" not in body and "RULES" in json.dumps(body["system"]) and "NOW" in json.dumps(body["messages"])
