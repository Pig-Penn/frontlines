"""Tests for the Claude-backed leader. No network and no real API calls.

Most tests drive a real ``anthropic.Anthropic`` client over an
``httpx2.MockTransport``, so the request body is the one the SDK really
serialises, error responses become the SDK's real typed exceptions, and
replies are parsed into real ``Message`` objects. If the SDK's shapes change,
these tests break.
"""

import json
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
