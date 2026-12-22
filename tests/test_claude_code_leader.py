"""Claude through the Claude Code program (docs/contracts.md section 6.9.3). No test
starts the program: ``run`` stands in for it."""

import json
import os
import subprocess
import sys

import pytest

from frontlines import cli
from frontlines.battle.briefing import Prompt
from frontlines.leaders import claude_code
from frontlines.leaders.claude_code import LIMIT, ClaudeCodeLeader, clean_env, run_program

SCHEMA = {"type": "object", "properties": {"plan": {"type": "string"}}}
USAGE = {"input_tokens": 2, "output_tokens": 30, "cache_read_input_tokens": 4,
         "cache_creation_input_tokens": 500, "service_tier": "standard"}
PLAN = {"loggedIn": True, "authMethod": "claude.ai"}


def result(**more):
    return {"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn",
            "usage": USAGE, "result": "", **more}


class Program:
    def __init__(self, *events, status=PLAN, raises=None, err=""):
        self.events, self.status, self.raises, self.err = events, status, raises, err
        self.calls, self.rules = [], None

    def __call__(self, args, text, timeout):
        if args[1:] == ["auth", "status"]:
            return 0, json.dumps(self.status), ""
        self.calls.append((args, text, timeout))
        self.path = args[args.index("--system-prompt-file") + 1]
        with open(self.path, encoding="utf-8") as handle:
            self.rules = handle.read()
        if self.raises:
            raise self.raises
        return 0, "a line that is not JSON\n" + "\n".join(map(json.dumps, self.events)), self.err


def ask(program, schema=SCHEMA, name="claude", leader=None):
    leader = leader or ClaudeCodeLeader("claude-haiku-5-5", "a", program=name, run=program)
    return leader.take_turn(Prompt("the rules", "the situation", schema), 60.0)


def test_an_answer():
    program = Program(result(structured_output={"plan": "go"}))
    got = ask(program)
    assert got.orders == {"plan": "go"} and not got.missed_deadline
    assert got.cost_usd == 0.0
    assert got.usage == {k: v for k, v in USAGE.items() if k != "service_tier"}
    (args, text, timeout), = program.calls
    assert (text, timeout, program.rules) == ("the situation", 60.0, "the rules")
    assert args[args.index("--tools") + 1] == "" and args[args.index("--setting-sources") + 1] == ""
    assert json.loads(args[args.index("--json-schema") + 1]) == SCHEMA
    assert not os.path.exists(program.path)


def test_an_answer_as_text_counts_too():
    assert ask(Program(result(result='```json\n{"plan": "go"}\n```'))).orders == {"plan": "go"}


@pytest.mark.parametrize("schema, name", [
    ({"type": "object", "description": "x" * claude_code.SCHEMA_ARG_MAX}, "claude"), (SCHEMA, "claude.cmd")])
def test_a_schema_the_command_line_cannot_take_goes_with_the_rules(schema, name):
    program = Program(result(structured_output={}))
    ask(program, schema, name)
    assert "--json-schema" not in program.calls[0][0]
    assert program.rules.startswith("the rules\n") and json.dumps(schema, separators=(",", ":")) in program.rules


@pytest.mark.parametrize("program, reason", [
    (Program(raises=subprocess.TimeoutExpired("claude", 60)), "timeout"),
    (Program(raises=OSError("gone")), "error: Claude Code could not be run (OSError)"),
    (Program(result(stop_reason="refusal")), "refusal"),
    (Program(result(stop_reason="max_tokens")), "truncated"),
    (Program(result(result="no idea")), "invalid_output"),
    (Program(result(result="[1]")), "invalid_output"),
    (Program(result(subtype="error_max_structured_output_retries")), "invalid_output"),
    (Program(result(is_error=True, result="You've hit your session limit")), LIMIT),
    (Program({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}},
             result(is_error=True)), LIMIT),
    (Program(result(is_error=True, result="Please run /login")), "error: Claude Code is not signed in"),
    (Program(err="unknown option"), "error: Claude Code gave no answer"),
])
def test_a_miss_never_raises(program, reason):
    got = ask(program)
    assert got.orders is None and got.missed_deadline and got.miss_reason == reason
    assert not os.path.exists(program.path)


@pytest.mark.parametrize("event", [
    {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "isUsingOverage": True}},
    {"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"}])
def test_nothing_more_is_asked_once_it_would_cost_money(event):
    program = Program(event, result(structured_output={"plan": "go"}))
    leader = ClaudeCodeLeader("haiku", "a", program="claude", run=program)
    assert ask(program, leader=leader).orders == {"plan": "go"}
    assert "asked no more" in ask(program, leader=leader).miss_reason
    assert len(program.calls) == 1


@pytest.mark.parametrize("status, words", [
    ({"loggedIn": False}, "not signed in:"),
    ({"loggedIn": True, "authMethod": "console"}, "not signed in with a Claude plan"),
    ("nonsense", "not signed in:")])
def test_only_a_plan_may_play(status, words):
    with pytest.raises(ValueError, match=words):
        ClaudeCodeLeader("haiku", "a", program="claude", run=Program(status=status))


def test_no_program(monkeypatch):
    monkeypatch.setattr(claude_code, "find_program", lambda: None)
    with pytest.raises(ValueError, match="not installed"):
        ClaudeCodeLeader("haiku", "a")


def test_no_key_reaches_the_program():
    kept = clean_env({"PATH": "p", "ANTHROPIC_API_KEY": "k", "anthropic_auth_token": "t",
                      "ANTHROPIC_DEFAULT_SONNET_MODEL": "m", "CLAUDE_CODE_USE_BEDROCK": "1"})
    assert kept["PATH"] == "p"
    assert not [name for name in kept if name.upper().startswith(("ANTHROPIC", "CLAUDE_CODE_USE"))]


def test_running_a_program():
    code, out, _ = run_program([sys.executable, "-c", "print(input())"], "h\u00e9", 60)
    assert code == 0 and out.strip()
    with pytest.raises(subprocess.TimeoutExpired):
        run_program([sys.executable, "-c", "import time; time.sleep(60)"], "", 1)


def test_the_spec(capsys):
    spec = {"kind": "claude-code", "model": "claude-haiku-5-5", "effort": "low"}
    assert cli.parse_leader_spec("claude-code:claude-haiku-5-5@low") == spec
    assert cli._spec_text(spec) == "claude-code:claude-haiku-5-5@low"
    assert cli.parse_leader_spec("claude-code:haiku") == {"kind": "claude-code", "model": "haiku"}
    assert cli.main(["run", "--seed", "1", "--a", "claude-code:haiku", "--b", "scripted:balanced"]) == 1
    assert "--no-memory" in capsys.readouterr().err
