"""Tests for the Ollama-backed leader (frontlines/leaders/local.py).

The leader talks to a small fake Ollama server (``http.server`` on port 0 in a
thread), so requests go over a real socket and no network or model is used.
One live test against a real Ollama server runs only when the environment
variable ``FRONTLINES_OLLAMA_LIVE`` is ``1``.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from frontlines.briefing import build_briefing
from frontlines.leaders import local
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.leaders.local import (
    CONTEXT_SIZES,
    REASON_NO_FIT,
    OllamaLeader,
    estimate_prompt_tokens,
    pick_context,
    request_budget,
)
from frontlines.model import GameState, Settings
from frontlines.orders import ORDERS_JSON_SCHEMA, ORDERS_JSON_SCHEMA_FOG
from frontlines.storage import RunDir

PROJECT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_run"
MODEL = "qwen3.5:9b"
ORDERS = {
    "unit_orders": [{"unit_ids": ["u1", "u4"], "action": "move", "target": "r09"}],
    "builds": [{"unit_type": "infantry", "region": "r01", "count": 1}],
    "commentary": "Pushing north.",
}


# ---------------------------------------------------------------------------
# A fake Ollama server
# ---------------------------------------------------------------------------

def reply(content=None, done_reason="stop", prompt_eval_count=3913, eval_count=215,
          **extra) -> dict:
    body = {
        "model": MODEL, "created_at": "2026-12-04T00:00:00Z",
        "message": {"role": "assistant",
                    "content": json.dumps(ORDERS) if content is None else content},
        "done": True, "done_reason": done_reason,
        "total_duration": 21_000_000_000, "load_duration": 50_000_000,
        "prompt_eval_count": prompt_eval_count, "prompt_eval_duration": 9_000_000_000,
        "eval_count": eval_count, "eval_duration": 11_000_000_000,
    }
    body.update(extra)
    return body


class FakeOllama:
    """Serves ``GET /api/tags`` from ``self.models`` and answers
    ``POST /api/chat`` with ``self.chat(body)``, which returns
    ``(status, dict or bytes)``. Every chat request body is kept."""

    def __init__(self, models=(MODEL, "gemma4:e4b")):
        self.models = list(models)
        self.chat = lambda body: (200, reply())
        self.requests: list[dict] = []
        self.paths: list[tuple[str, str]] = []
        self.release = threading.Event()        # lets a slow handler go
        self.disconnected = threading.Event()   # a slow handler saw the client leave
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, status: int, payload) -> None:
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.paths.append(("GET", self.path))
                if self.path == "/api/tags":
                    self.send(200, {"models": [{"name": m, "model": m} for m in fake.models]})
                else:
                    self.send(404, {"error": "not found"})

            def do_POST(self):
                fake.paths.append(("POST", self.path))
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length))
                fake.requests.append(body)
                outcome = fake.chat(body)
                if outcome == "slow":
                    # Wait as Ollama does while generating, watching for the
                    # client to hang up.
                    self.connection.settimeout(0.05)
                    while not fake.release.is_set():
                        try:
                            if self.connection.recv(1, socket.MSG_PEEK) == b"":
                                fake.disconnected.set()
                                return
                        except socket.timeout:
                            continue
                        except OSError:
                            fake.disconnected.set()
                            return
                    return
                status, payload = outcome
                self.send(status, payload)

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass                 # a client that hung up is expected here

        self.server = Server(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.host = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.stopped = False

    @property
    def body(self) -> dict:
        return self.requests[-1]

    def stop(self) -> None:
        if not self.stopped:
            self.stopped = True
            self.release.set()
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)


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


@pytest.fixture(scope="module")
def briefing():
    run_dir = RunDir(FIXTURE)
    turn = run_dir.read_turn(3)
    return build_briefing(GameState.from_dict(turn["state"]), run_dir.load_map(),
                          run_dir.load_catalog(),
                          Settings.from_dict(run_dir.read_manifest()["settings"]),
                          "ardenia", turn["record"])


class TextBriefing:
    """A briefing of chosen sizes, for the context-size tests."""

    def __init__(self, static_chars: int, situation_chars: int = 100):
        self.static = "s" * static_chars
        self.situation = "t" * situation_chars

    def static_text(self) -> str:
        return self.static

    def situation_text(self) -> str:
        return self.situation


SMALL = TextBriefing(4000)      # fits 8192 with the default output allowance


def leader(fake: FakeOllama, **options) -> OllamaLeader:
    return OllamaLeader(MODEL, "ardenia", host=fake.host, **options)


def assert_missed(result: LeaderResult, reason: str) -> None:
    assert isinstance(result, LeaderResult)
    assert result.orders is None and result.missed_deadline is True
    assert result.miss_reason == reason
    assert result.cost_usd == 0.0


# ---------------------------------------------------------------------------
# A normal turn
# ---------------------------------------------------------------------------

def test_a_normal_reply_becomes_orders_with_usage_and_latency(ollama, briefing):
    def slowish(body):
        time.sleep(0.2)
        return 200, reply()
    ollama.chat = slowish
    result = leader(ollama).take_turn(briefing, 60.0)
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.orders == ORDERS
    assert result.usage == {"input_tokens": 3913, "output_tokens": 215,
                            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    assert result.cost_usd == 0.0
    assert 0.2 <= result.latency_s < 5
    assert ollama.paths.count(("POST", "/api/chat")) == 1     # one call per turn


def test_the_request_body(ollama, briefing):
    bot = leader(ollama)
    assert bot.kind == "ollama" and bot.model == MODEL and bot.nation_id == "ardenia"
    bot.take_turn(briefing, 60.0)
    body = ollama.body
    assert set(body) == {"model", "messages", "format", "stream", "options", "keep_alive",
                         "think"}
    assert body["model"] == MODEL
    assert body["messages"] == [
        {"role": "system", "content": briefing.static_text()},
        {"role": "user", "content": briefing.situation_text()}]
    assert body["format"] == ORDERS_JSON_SCHEMA
    assert body["stream"] is False
    assert body["think"] is False
    assert body["keep_alive"] == "10m"
    # About 10,100 characters is estimated at 4,100 tokens; with the default
    # 2,048 kept for the reply that fits 8192.
    assert body["options"] == {"num_ctx": 8192, "num_predict": 1536, "temperature": 0.7}
    # With thinking on, the default reply allowance is larger.
    leader(ollama, think=True).take_turn(briefing, 60.0)
    assert ollama.body["options"]["num_predict"] == 4096

    # The static part is byte-identical on the next turn (prompt cache reuse).
    bot.take_turn(briefing, 60.0)
    assert ollama.requests[0]["messages"][0] == ollama.requests[1]["messages"][0]


def test_options_reach_the_request(ollama, briefing):
    leader(ollama, think="low", temperature=0.2, max_output_tokens=1000, num_ctx=12000,
           keep_alive="30m").take_turn(briefing, 60.0)
    body = ollama.body
    assert body["think"] == "low" and body["keep_alive"] == "30m"
    assert body["options"] == {"num_ctx": 12000, "num_predict": 1000, "temperature": 0.2}
    leader(ollama, think=True).take_turn(briefing, 60.0)
    assert ollama.body["think"] is True


def test_thinking_is_kept_out_of_the_orders(ollama, briefing):
    thought = reply()
    thought["message"]["thinking"] = "Let me consider the front... " * 50
    ollama.chat = lambda body: (200, thought)
    result = leader(ollama, think=True).take_turn(briefing, 60.0)
    assert result.orders == ORDERS


# ---------------------------------------------------------------------------
# Misses
# ---------------------------------------------------------------------------

def test_done_reason_length_is_truncated_with_usage(ollama, briefing):
    ollama.chat = lambda body: (200, reply(content='{"unit_orders": [', done_reason="length",
                                           eval_count=4096))
    result = leader(ollama).take_turn(briefing, 60.0)
    assert_missed(result, "truncated")
    assert result.usage["input_tokens"] == 3913 and result.usage["output_tokens"] == 4096
    assert result.latency_s > 0


@pytest.mark.parametrize("content", ["Sure! Here are my orders.", "[1, 2, 3]", '"orders"',
                                     "", "null"])
def test_content_that_is_not_a_json_object_is_invalid_output(ollama, briefing, content):
    ollama.chat = lambda body: (200, reply(content=content))
    result = leader(ollama).take_turn(briefing, 60.0)
    assert_missed(result, "invalid_output")
    assert result.usage["output_tokens"] == 215


def test_a_missing_message_is_invalid_output(ollama, briefing):
    body = reply()
    del body["message"]
    ollama.chat = lambda _: (200, body)
    assert_missed(leader(ollama).take_turn(briefing, 60.0), "invalid_output")


def test_an_unreadable_reply_is_an_error(ollama, briefing):
    ollama.chat = lambda body: (200, b"<html>proxy page</html>")
    result = leader(ollama).take_turn(briefing, 60.0)
    assert_missed(result, "error: Ollama sent an unreadable reply")


def test_http_500_is_an_error(ollama, briefing):
    ollama.chat = lambda body: (500, {"error": "llama runner process has terminated"})
    result = leader(ollama).take_turn(briefing, 60.0)
    assert_missed(result, "error: Ollama HTTP error (500)")
    assert result.usage["input_tokens"] == 0


def test_http_404_for_the_model_is_an_error(ollama, briefing):
    bot = leader(ollama)
    ollama.chat = lambda body: (404, {"error": f"model '{MODEL}' not found"})
    assert_missed(bot.take_turn(briefing, 60.0), f"error: model {MODEL} not found in Ollama (404)")


def test_a_slow_server_times_out_inside_the_deadline_and_is_hung_up_on(ollama, briefing):
    bot = leader(ollama)
    ollama.chat = lambda body: "slow"
    started = time.monotonic()
    result = bot.take_turn(briefing, 2.0)
    took = time.monotonic() - started
    assert_missed(result, "timeout")
    assert took < 2.0                         # the margin leaves time to spare
    assert 1.0 <= result.latency_s < 2.0
    # The connection was closed, which is how Ollama learns to stop generating.
    assert ollama.disconnected.wait(3)


def test_a_deadline_too_short_for_any_call_sends_nothing(ollama, briefing):
    result = leader(ollama).take_turn(briefing, 1.2)
    assert_missed(result, "timeout")
    assert ollama.requests == []
    assert request_budget(1.2) is None and request_budget(120.0) == pytest.approx(117.0)
    assert request_budget(10.0) == pytest.approx(9.5)


def test_a_server_that_went_away_is_an_error(ollama, briefing):
    bot = leader(ollama)
    ollama.stop()
    result = bot.take_turn(briefing, 30.0)
    assert_missed(result, f"error: cannot reach Ollama at {ollama.host}")


# ---------------------------------------------------------------------------
# think refused
# ---------------------------------------------------------------------------

def test_a_refused_think_field_is_dropped_and_the_turn_retried_once(ollama, briefing):
    def picky(body):
        if "think" in body:
            return 400, {"error": f'"{MODEL}" does not support thinking'}
        return 200, reply()
    ollama.chat = picky
    bot = leader(ollama)
    result = bot.take_turn(briefing, 60.0)
    assert result.orders == ORDERS and result.missed_deadline is False
    assert len(ollama.requests) == 2
    assert "think" in ollama.requests[0] and "think" not in ollama.requests[1]
    # Never sent again.
    bot.take_turn(briefing, 60.0)
    assert len(ollama.requests) == 3 and "think" not in ollama.requests[2]


def test_the_think_retry_happens_only_once(ollama, briefing):
    ollama.chat = lambda body: (400, {"error": "think value not supported"})
    result = leader(ollama, think=True).take_turn(briefing, 60.0)
    assert_missed(result, "error: Ollama HTTP error (400)")
    assert len(ollama.requests) == 2


def test_another_400_is_not_retried(ollama, briefing):
    ollama.chat = lambda body: (400, {"error": "invalid format schema"})
    assert_missed(leader(ollama).take_turn(briefing, 60.0), "error: Ollama HTTP error (400)")
    assert len(ollama.requests) == 1 and "think" in ollama.body


# ---------------------------------------------------------------------------
# Context size
# ---------------------------------------------------------------------------

def test_pick_context():
    assert pick_context(100) == 8192 and pick_context(8192) == 8192
    assert pick_context(8193) == 16384 and pick_context(32768) == 32768
    assert pick_context(32769) is None
    assert pick_context(100, floor=16384) == 16384
    assert estimate_prompt_tokens("x" * 2750) == 1000 + local.TEMPLATE_TOKENS
    assert CONTEXT_SIZES == (8192, 16384, 32768)


def test_context_is_chosen_from_the_prompt_size(ollama):
    # 8192 holds about (8192 - 1536 - 64) * 2.75 = 18128 characters with the
    # default 1536 output tokens.
    leader(ollama).take_turn(TextBriefing(8000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 8192
    OllamaLeader._contexts.clear()
    leader(ollama).take_turn(TextBriefing(20000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384
    OllamaLeader._contexts.clear()
    leader(ollama).take_turn(TextBriefing(50000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 32768
    # A smaller output allowance leaves more room for the prompt.
    OllamaLeader._contexts.clear()
    leader(ollama, max_output_tokens=1024).take_turn(TextBriefing(15000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 8192


def test_a_prompt_too_big_for_any_context_is_a_miss_without_a_call(ollama):
    result = leader(ollama).take_turn(TextBriefing(90000), 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert ollama.requests == []


def test_the_context_never_shrinks_and_is_shared_by_leaders_of_one_model(ollama):
    first = leader(ollama)
    first.take_turn(TextBriefing(20000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384
    first.take_turn(SMALL, 60.0)                  # small, but stays at 16384
    assert ollama.body["options"]["num_ctx"] == 16384
    other = OllamaLeader(MODEL, "valmark", host=ollama.host)
    other.take_turn(SMALL, 60.0)                  # same model: same size, no reload
    assert ollama.body["options"]["num_ctx"] == 16384
    gemma = OllamaLeader("gemma4:e4b", "valmark", host=ollama.host)
    gemma.take_turn(SMALL, 60.0)                  # another model has its own
    assert ollama.body["options"]["num_ctx"] == 8192


def test_an_explicit_num_ctx_is_kept(ollama):
    bot = leader(ollama, num_ctx=8192)
    ollama.chat = lambda body: (400, {"error": "the prompt is longer than the context length "
                                               "currently available to the model"})
    for _ in range(2):
        assert_missed(bot.take_turn(TextBriefing(20000), 60.0), REASON_NO_FIT)
        assert ollama.body["options"]["num_ctx"] == 8192


def test_a_prompt_refused_as_too_long_moves_to_a_larger_context(ollama):
    bot = leader(ollama)
    ollama.chat = lambda body: (400, {"error": "the prompt is longer than the context length "
                                               "currently available to the model; shorten "
                                               "the prompt"})
    assert_missed(bot.take_turn(SMALL, 60.0), REASON_NO_FIT)
    assert ollama.body["options"]["num_ctx"] == 8192
    ollama.chat = lambda body: (200, reply())
    assert bot.take_turn(SMALL, 60.0).orders == ORDERS
    assert ollama.body["options"]["num_ctx"] == 16384


def test_a_prompt_cut_by_the_server_is_detected(ollama):
    """An older Ollama cuts a long prompt to fit: prompt_eval_count is then
    at the limit, and the orders were made from part of the briefing."""
    bot = leader(ollama)
    ollama.chat = lambda body: (200, reply(prompt_eval_count=body["options"]["num_ctx"] - 3))
    result = bot.take_turn(SMALL, 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert result.usage["input_tokens"] == 8189          # usage reported on the miss
    ollama.chat = lambda body: (200, reply())
    assert bot.take_turn(SMALL, 60.0).orders == ORDERS
    assert ollama.body["options"]["num_ctx"] == 16384


def test_a_prompt_cut_at_the_largest_context_stays_a_miss(ollama):
    bot = leader(ollama)
    ollama.chat = lambda body: (200, reply(prompt_eval_count=body["options"]["num_ctx"]))
    for _ in range(2):
        assert_missed(bot.take_turn(TextBriefing(50000), 60.0), REASON_NO_FIT)
        assert ollama.body["options"]["num_ctx"] == 32768


def test_a_reply_cut_off_by_a_full_context_grows_it(ollama):
    bot = leader(ollama)
    ollama.chat = lambda body: (200, reply(done_reason="length", prompt_eval_count=7000,
                                           eval_count=1192, content="{"))
    assert_missed(bot.take_turn(SMALL, 60.0), "truncated")
    ollama.chat = lambda body: (200, reply())
    bot.take_turn(SMALL, 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384


def test_a_reply_cut_off_by_num_predict_keeps_the_context(ollama):
    bot = leader(ollama, max_output_tokens=300)
    ollama.chat = lambda body: (200, reply(done_reason="length", prompt_eval_count=3913,
                                           eval_count=300, content="{"))
    assert_missed(bot.take_turn(SMALL, 60.0), "truncated")
    ollama.chat = lambda body: (200, reply())
    bot.take_turn(SMALL, 60.0)
    assert ollama.body["options"]["num_ctx"] == 8192


def test_an_estimate_that_proved_low_grows_the_context_for_next_time(ollama):
    bot = leader(ollama)
    # The orders arrived, but the real prompt left less than a full reply's room.
    ollama.chat = lambda body: (200, reply(prompt_eval_count=7000))
    assert bot.take_turn(SMALL, 60.0).orders == ORDERS
    bot.take_turn(SMALL, 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384


# ---------------------------------------------------------------------------
# Building the leader
# ---------------------------------------------------------------------------

def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_building_fails_clearly_when_ollama_is_not_running():
    host = f"http://127.0.0.1:{free_port()}"
    with pytest.raises(ValueError) as caught:
        OllamaLeader(MODEL, "ardenia", host=host)
    message = str(caught.value)
    assert f"Ollama is not running at {host}" in message and "ollama serve" in message
    assert "\n" not in message


def test_building_fails_clearly_when_the_model_is_not_installed(ollama):
    with pytest.raises(ValueError) as caught:
        OllamaLeader("llama9:70b", "ardenia", host=ollama.host)
    message = str(caught.value)
    assert "'llama9:70b'" in message and "ollama pull llama9:70b" in message
    assert MODEL in message and "gemma4:e4b" in message and "\n" not in message
    assert ollama.paths == [("GET", "/api/tags")]


def test_a_model_name_without_a_tag_means_latest(ollama):
    ollama.models.append("mistral:latest")
    assert OllamaLeader("mistral", "ardenia", host=ollama.host).model == "mistral"
    with pytest.raises(ValueError, match="ollama pull qwen3.5"):
        OllamaLeader("qwen3.5", "ardenia", host=ollama.host)   # only qwen3.5:9b is there


@pytest.mark.parametrize("options, words", [
    ({"think": "ultra"}, "think"),
    ({"think": "on"}, "think"),
    ({"num_ctx": 0}, "num_ctx"),
    ({"num_ctx": "8192"}, "num_ctx"),
    ({"temperature": -1}, "temperature"),
    ({"max_output_tokens": 0}, "max_output_tokens"),
    ({"host": "ftp://example"}, "address"),
])
def test_bad_options_are_refused(ollama, options, words):
    options.setdefault("host", ollama.host)
    with pytest.raises(ValueError, match=words):
        OllamaLeader(MODEL, "ardenia", **options)


def test_make_leader_builds_an_ollama_leader(ollama):
    built = make_leader({"kind": "ollama", "model": MODEL, "host": ollama.host, "think": "high",
                         "num_ctx": 16384, "temperature": 0.3, "max_output_tokens": 2000},
                        "valmark", 7)
    assert isinstance(built, OllamaLeader)
    assert (built.kind, built.model, built.nation_id) == ("ollama", MODEL, "valmark")
    assert (built.think, built.num_ctx, built.temperature, built.max_output_tokens) == \
        ("high", 16384, 0.3, 2000)
    plain = make_leader({"kind": "ollama", "model": MODEL, "host": ollama.host}, "ardenia", 7)
    assert (plain.think, plain.num_ctx, plain.temperature) == (False, None, 0.7)


@pytest.mark.parametrize("spec", [{"kind": "ollama"}, {"kind": "ollama", "model": ""},
                                  {"kind": "ollama", "model": None}])
def test_make_leader_needs_an_ollama_model(spec):
    with pytest.raises(ValueError, match="model"):
        make_leader(spec, "ardenia", 1)


def test_make_leader_reports_ollama_not_running():
    with pytest.raises(ValueError, match="not running"):
        make_leader({"kind": "ollama", "model": MODEL,
                     "host": f"http://127.0.0.1:{free_port()}"}, "ardenia", 1)


def test_unknown_kind_names_them_all():
    with pytest.raises(ValueError, match='"scripted", "claude", "claude-code" or "ollama"'):
        make_leader({"kind": "robot"}, "ardenia", 1)


def test_scripted_games_do_not_load_the_local_leader():
    code = ("import sys\n"
            "from frontlines.leaders.base import make_leader\n"
            "make_leader({'kind': 'scripted', 'strategy': 'turtle'}, 'ardenia', 1)\n"
            "assert 'frontlines.leaders.local' not in sys.modules\n"
            "print('ok')\n")
    done = subprocess.run([sys.executable, "-c", code], cwd=PROJECT, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "ok"


def test_a_full_game_against_the_fake_server(ollama, tmp_path, monkeypatch, capsys):
    """The runner, the CLI and the leader together: four turns, no misses."""
    from frontlines import cli
    ollama.chat = lambda body: (200, reply(content=json.dumps(
        {"unit_orders": [], "builds": [], "commentary": "Holding the line."})))

    def via_fake(spec, nation_id, seed):
        if spec.get("kind") == "ollama":
            spec = dict(spec, host=ollama.host)
        return make_leader(spec, nation_id, seed)

    monkeypatch.setattr(cli, "make_leader", via_fake)
    # Without generals (phase 6's command is on by default; a game with
    # Ollama generals: tests/test_command_runner_ollama.py).
    assert cli.main(["run", "--seed", "3", "--a", f"ollama:{MODEL}", "--b", "scripted:turtle",
                     "--regions", "10", "--turns", "4", "--runs-dir", str(tmp_path),
                     "--no-memory", "--no-command"]) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()
    lines = out.splitlines()
    assert "Ardenia (ollama:qwen3.5:9b) vs" in lines[0]
    assert "deadline 300s a turn (the default with a local model)" in lines[0]
    turn_lines = [line for line in lines if line.startswith("turn ")]
    assert len(turn_lines) == 4 and all("time ardenia " in line for line in turn_lines)
    assert "ardenia  ollama:qwen3.5:9b  cost $0.0000  tokens in 15652 out 860" in out
    run_dir = RunDir(tmp_path / "seed3-qwen3.5-9b-vs-turtle")
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "finished" and manifest["settings"]["deadline_s"] == 300.0
    record = run_dir.read_turn(4)["record"]["leaders"]["ardenia"]
    assert record["kind"] == "ollama" and record["model"] == MODEL
    assert record["missed_deadline"] is False and record["commentary"] == "Holding the line."
    assert record["usage"]["input_tokens"] == 3913 and record["cost_usd"] == 0.0
    assert len(ollama.requests) == 4


# ---------------------------------------------------------------------------
# Live (real Ollama; free, but slow)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("FRONTLINES_OLLAMA_LIVE") != "1",
                    reason="set FRONTLINES_OLLAMA_LIVE=1 to run against a real Ollama server")
def test_live_turn_against_ollama(briefing):
    from frontlines.orders import validate_orders
    model = os.environ.get("FRONTLINES_OLLAMA_MODEL", MODEL)
    bot = OllamaLeader(model, "ardenia")
    result = bot.take_turn(briefing, 300.0)
    assert result.missed_deadline is False, result.miss_reason
    assert isinstance(result.orders, dict)
    assert result.usage["input_tokens"] > 1000 and result.usage["output_tokens"] > 0
    assert 0 < result.latency_s < 300
    run_dir = RunDir(FIXTURE)
    turn = run_dir.read_turn(3)
    valid, rejected = validate_orders(
        GameState.from_dict(turn["state"]), run_dir.load_map(), run_dir.load_catalog(),
        Settings.from_dict(run_dir.read_manifest()["settings"]), "ardenia", result.orders)
    print(f"\nlive: {result.latency_s:.1f}s, prompt {result.usage['input_tokens']}, "
          f"output {result.usage['output_tokens']}, {len(valid.unit_orders)} unit orders, "
          f"{len(valid.builds)} builds, {len(rejected)} rejected: {valid.commentary!r}")


# ---------------------------------------------------------------------------
# Phase 2: the format follows the fog setting (contracts 6.9.2, 7.6)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog, schema", [(True, ORDERS_JSON_SCHEMA_FOG),
                                         (False, ORDERS_JSON_SCHEMA)])
def test_the_format_follows_the_briefings_fog_setting(ollama, briefing, fog, schema):
    from dataclasses import replace
    fogged = replace(briefing, static={**briefing.static, "fog": fog})
    leader(ollama).take_turn(fogged, 60.0)
    assert ollama.body["format"] == schema


def test_a_briefing_without_a_static_dict_uses_the_phase_1_format(ollama):
    leader(ollama).take_turn(SMALL, 60.0)
    assert ollama.body["format"] == ORDERS_JSON_SCHEMA


# ---------------------------------------------------------------------------
# Phase 3: the tool loop with memory on (contracts 8.6, 8.9)
# ---------------------------------------------------------------------------

from dataclasses import replace as _replace          # noqa: E402

from frontlines.leaders.local import (               # noqa: E402
    CUT_OFF_NOTE,
    CUT_OFF_PLACEHOLDER,
    LAST_STEP_NOTE,
    DEFAULT_LOOP_OUTPUT_TOKENS,
    LOOP_HEADROOM_TOKENS,
    REMINDER,
    ollama_tools,
)
from frontlines.leaders.tools import TOOL_NAMES      # noqa: E402

WAR_PLAN = "Take r09 from the south."


@pytest.fixture(scope="module")
def memory_briefing():
    run_dir = RunDir(FIXTURE)
    turn = run_dir.read_turn(3)
    settings = _replace(Settings.from_dict(run_dir.read_manifest()["settings"]), memory=True)
    workspaces = {"ardenia": {"war plan": {"text": WAR_PLAN, "written_turn": 2}}}
    return build_briefing(GameState.from_dict(turn["state"]), run_dir.load_map(),
                          run_dir.load_catalog(), settings, "ardenia", turn["record"],
                          turn.get("beliefs"), workspaces,
                          lambda k: f"RECORD OF TURN {k}" if 1 <= k <= 3 else None)


def call(name, args) -> dict:
    return {"function": {"name": name, "arguments": args}}


def tool_reply(*calls, content="", **extra) -> dict:
    body = reply(content=content, **extra)
    if calls:
        body["message"]["tool_calls"] = list(calls)
    return body


def script(fake: FakeOllama, *outcomes) -> None:
    """Answer chat requests in order: a dict is a 200 reply, a tuple is
    ``(status, payload)``, "slow" hangs until the client leaves."""
    queue = list(outcomes)

    def answer(body):
        outcome = queue.pop(0)
        return (200, outcome) if isinstance(outcome, dict) else outcome
    fake.chat = answer


SUBMIT = call("submit_orders", ORDERS)


def test_memory_off_makes_the_single_old_request(ollama, briefing):
    assert briefing.static["memory"] is False
    result = leader(ollama).take_turn(briefing, 60.0)
    assert result.orders == ORDERS and len(ollama.requests) == 1
    assert "tools" not in ollama.body and "format" in ollama.body
    assert (result.steps, result.documents, result.tool_log) == (0, None, None)


def test_a_read_write_submit_loop(ollama, memory_briefing):
    script(ollama,
           tool_reply(call("read_document", {"name": "war plan"})),
           tool_reply(call("write_document", {"name": "war plan", "text": "Hold r09."})),
           tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.missed_deadline is False and result.miss_reason is None
    assert result.orders == ORDERS
    assert result.steps == 3 and len(ollama.requests) == 3
    assert result.documents == {"war plan": "Hold r09."}
    assert result.tool_log == [{"tool": "read_document", "name": "war plan"},
                               {"tool": "write_document", "name": "war plan"},
                               {"tool": "submit_orders"}]
    assert result.usage["input_tokens"] == 3 * 3913 and result.usage["output_tokens"] == 3 * 215
    assert result.cost_usd == 0.0 and result.latency_s > 0

    for body in ollama.requests:
        assert "format" not in body                     # Ollama ignores tools with format
        assert [t["function"]["name"] for t in body["tools"]] == list(TOOL_NAMES)
        assert all(t["type"] == "function" for t in body["tools"])
        assert body["tools"] == ollama_tools(memory_briefing.static["fog"])
        assert body["think"] is False and body["stream"] is False
        assert body["options"]["num_predict"] == DEFAULT_LOOP_OUTPUT_TOKENS == 1024
    assert len({body["options"]["num_ctx"] for body in ollama.requests}) == 1

    second = ollama.requests[1]["messages"]
    assert second[0] == {"role": "system", "content": memory_briefing.static_text()}
    assert second[1] == {"role": "user", "content": memory_briefing.situation_text()}
    assert second[2] == tool_reply(call("read_document", {"name": "war plan"}))["message"]
    assert second[3]["role"] == "tool" and second[3]["tool_name"] == "read_document"
    assert WAR_PLAN in second[3]["content"] and "own note" in second[3]["content"]
    assert len(second) == 4
    third = ollama.requests[2]["messages"]
    assert third[:4] == second and third[5]["tool_name"] == "write_document"
    assert third[5]["content"].startswith("Replaced")


def test_several_tool_calls_in_one_reply_and_calls_after_submit_are_skipped(
        ollama, memory_briefing):
    script(ollama, tool_reply(call("write_document", {"name": "log", "text": "T3: quiet."}),
                              call("append_document", {"name": "log", "text": "r09 held."}),
                              SUBMIT,
                              call("write_document", {"name": "never", "text": "x"})))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 1 and len(ollama.requests) == 1
    assert result.documents == {"log": "T3: quiet.\nr09 held.", "war plan": WAR_PLAN}
    assert [entry["tool"] for entry in result.tool_log] == [
        "write_document", "append_document", "submit_orders"]


def test_arguments_sent_as_a_json_string_are_parsed(ollama, memory_briefing):
    script(ollama,
           tool_reply(call("write_document", json.dumps({"name": "notes", "text": "hi"})),
                      call("read_document", "{not json")),
           tool_reply(call("submit_orders", json.dumps(ORDERS))))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 2
    assert result.documents["notes"] == "hi"
    assert result.tool_log == [{"tool": "write_document", "name": "notes"},
                               {"tool": "read_document", "error": True},
                               {"tool": "submit_orders"}]
    messages = ollama.requests[1]["messages"]
    # Ollama refuses string arguments (HTTP 400), so the echoed copy holds objects.
    echoed = messages[2]["tool_calls"]
    assert echoed[0]["function"]["arguments"] == {"name": "notes", "text": "hi"}
    assert echoed[1]["function"]["arguments"] == {}
    assert messages[4]["tool_name"] == "read_document"
    assert messages[4]["content"].startswith("Error:")


def test_orders_sections_sent_as_json_text_are_parsed(ollama, memory_briefing):
    # qwen3.5:9b once sent unit_orders as a string holding the list (2026-12-05).
    sent = {**ORDERS, "unit_orders": json.dumps(ORDERS["unit_orders"]),
            "builds": json.dumps(ORDERS["builds"])}
    script(ollama, tool_reply(call("submit_orders", sent)))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS


def test_a_reply_without_a_tool_call_gets_the_reminder(ollama, memory_briefing):
    script(ollama, reply(), tool_reply(SUBMIT))       # orders written as text first
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 2
    assert result.documents is None and result.tool_log == [{"tool": "submit_orders"}]
    messages = ollama.requests[1]["messages"]
    assert messages[2] == reply()["message"]
    assert messages[3] == {"role": "user", "content": REMINDER}


def test_running_out_of_steps_is_no_orders_and_keeps_the_documents(ollama, memory_briefing):
    script(ollama, *[tool_reply(call("append_document", {"name": "log", "text": f"line {i}"}))
                     for i in range(3)])
    result = leader(ollama, max_steps=3).take_turn(memory_briefing, 60.0)
    assert_missed(result, "no_orders")
    assert result.steps == 3 and len(ollama.requests) == 3
    assert result.documents["log"] == "line 0\nline 1\nline 2"
    assert len(result.tool_log) == 3 and result.usage["input_tokens"] == 3 * 3913
    # The last step's tool results carry the closing note; earlier ones do not.
    assert not ollama.requests[1]["messages"][-1]["content"].endswith(LAST_STEP_NOTE)
    last = ollama.requests[2]["messages"][-1]
    assert last["role"] == "tool" and last["content"].endswith("\n\n" + LAST_STEP_NOTE)


def test_replies_that_never_call_a_tool_are_no_orders(ollama, memory_briefing):
    script(ollama, reply(content=""), reply(content="I will attack."))
    result = leader(ollama, max_steps=2).take_turn(memory_briefing, 60.0)
    assert_missed(result, "no_orders")
    assert result.steps == 2 and result.documents is None and result.tool_log == []
    assert ollama.requests[1]["messages"][-1] == {
        "role": "user", "content": REMINDER + " " + LAST_STEP_NOTE}


def test_a_single_step_loop(ollama, memory_briefing):
    script(ollama, tool_reply(SUBMIT))
    result = leader(ollama, max_steps=1).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 1
    sent = ollama.requests[0]["messages"]
    assert len(sent) == 2
    # No tool result or reminder will carry the last-step note, so the situation does.
    assert sent[1]["content"] == memory_briefing.situation_text() + "\n\n" + local.LAST_STEP_NOTE


def test_a_bug_in_the_loop_keeps_the_documents(ollama, memory_briefing, monkeypatch):
    script(ollama, tool_reply(call("write_document", {"name": "plan", "text": "hold"})),
           tool_reply(SUBMIT))
    real = local._usage_of
    seen = []

    def broken(reply):
        seen.append(reply)
        if len(seen) == 2:
            raise KeyError("boom")
        return real(reply)

    monkeypatch.setattr(local, "_usage_of", broken)
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.missed_deadline is True and result.miss_reason == "error: KeyError"
    assert result.documents["plan"] == "hold" and result.steps == 2


def test_arguments_nested_too_deep_do_not_raise(ollama, memory_briefing):
    deep = "[" * 200_000 + "]" * 200_000
    script(ollama, tool_reply(call("submit_orders", deep)), tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 2


PROSE = "SITUATION ANALYSIS\n" + "Our front is thin near r09. " * 200


def test_a_reply_cut_off_without_a_tool_call_is_asked_again(ollama, memory_briefing):
    # Seen in 3 of 12 turns on 2026-12-05: the reply allowance spent on prose.
    script(ollama, tool_reply(call("write_document", {"name": "a", "text": "b"})),
           tool_reply(content=PROSE, done_reason="length", eval_count=1536,
                      thinking="long thoughts"),
           tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.missed_deadline is False
    assert result.steps == 3 and result.documents["a"] == "b"
    assert result.usage["output_tokens"] == 215 + 1536 + 215
    assert result.tool_log == [{"tool": "write_document", "name": "a"},
                               {"tool": "submit_orders"}]
    second, third = ollama.requests[1]["messages"], ollama.requests[2]["messages"]
    # The cut text is not sent back: a placeholder and the note follow instead.
    assert third[:len(second)] == second
    assert third[len(second):] == [{"role": "assistant", "content": CUT_OFF_PLACEHOLDER},
                                   {"role": "user", "content": CUT_OFF_NOTE}]
    sent = json.dumps(ollama.requests[2])
    assert "SITUATION ANALYSIS" not in sent and "long thoughts" not in sent
    assert CUT_OFF_NOTE == ("Your reply was cut off because it was too long. Do not write "
                            "your reasoning as text: call the tools. Call submit_orders to "
                            "end your turn.")
    # The context did not fill up, so it does not grow.
    assert len({b["options"]["num_ctx"] for b in ollama.requests}) == 1
    script(ollama, tool_reply(SUBMIT))
    leader(ollama).take_turn(memory_briefing, 60.0)
    assert ollama.body["options"]["num_ctx"] == ollama.requests[0]["options"]["num_ctx"]


def test_a_cut_reply_before_the_last_step_carries_the_last_step_note(ollama, memory_briefing):
    script(ollama, tool_reply(content=PROSE, done_reason="length", eval_count=1536),
           tool_reply(SUBMIT))
    result = leader(ollama, max_steps=2).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 2
    assert ollama.requests[1]["messages"][2:] == [
        {"role": "assistant", "content": CUT_OFF_PLACEHOLDER},
        {"role": "user", "content": CUT_OFF_NOTE + " " + LAST_STEP_NOTE}]


def test_a_reply_cut_off_on_the_last_step_is_truncated(ollama, memory_briefing):
    script(ollama, tool_reply(call("write_document", {"name": "a", "text": "b"})),
           tool_reply(content='{"unit_orders": [', done_reason="length", eval_count=1536))
    result = leader(ollama, max_steps=2).take_turn(memory_briefing, 60.0)
    assert_missed(result, "truncated")
    assert result.steps == 2 and len(ollama.requests) == 2 and result.documents["a"] == "b"
    assert result.usage["output_tokens"] == 215 + 1536
    script(ollama, tool_reply(content="", done_reason="length", eval_count=1536))
    assert_missed(leader(ollama, max_steps=1).take_turn(memory_briefing, 60.0), "truncated")


def test_cut_replies_on_every_step_end_truncated(ollama, memory_briefing):
    script(ollama, *[tool_reply(content=PROSE, done_reason="length", eval_count=1536)
                     for _ in range(3)])
    result = leader(ollama, max_steps=3).take_turn(memory_briefing, 60.0)
    assert_missed(result, "truncated")
    assert result.steps == 3 and result.usage["output_tokens"] == 3 * 1536
    # Only the placeholders build up, never the cut text.
    last = ollama.requests[2]["messages"]
    assert [m["role"] for m in last] == ["system", "user", "assistant", "user",
                                         "assistant", "user"]
    assert "SITUATION ANALYSIS" not in json.dumps(last)


def test_a_cut_reply_that_holds_a_tool_call_runs_it(ollama, memory_briefing):
    cut = tool_reply(call("write_document", {"name": "a", "text": "b"}), content=PROSE,
                     done_reason="length", eval_count=1536)
    script(ollama, cut, tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 2 and result.documents["a"] == "b"
    messages = ollama.requests[1]["messages"]
    assert messages[2] == cut["message"] and messages[3]["tool_name"] == "write_document"
    # A cut submit_orders ends the turn as usual.
    script(ollama, tool_reply(SUBMIT, content=PROSE, done_reason="length", eval_count=1536))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 1


def test_a_reply_cut_off_by_a_full_context_still_ends_the_loop(ollama):
    small = MemoryTextBriefing(4000)
    script(ollama, tool_reply(content=PROSE, done_reason="length", prompt_eval_count=7000,
                              eval_count=1190))
    result = leader(ollama).take_turn(small, 60.0)
    assert_missed(result, "truncated")
    assert result.steps == 1 and ollama.body["options"]["num_ctx"] == 8192
    script(ollama, tool_reply(SUBMIT))
    leader(ollama).take_turn(small, 60.0)
    assert ollama.body["options"]["num_ctx"] == 16384


def test_an_http_error_on_step_two_keeps_step_ones_usage(ollama, memory_briefing):
    script(ollama, tool_reply(call("write_document", {"name": "a", "text": "b"})),
           (500, {"error": "llama runner process has terminated"}))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert_missed(result, "error: Ollama HTTP error (500)")
    assert result.steps == 2
    assert result.usage["input_tokens"] == 3913 and result.usage["output_tokens"] == 215
    assert result.documents == {"a": "b", "war plan": WAR_PLAN}
    assert result.tool_log == [{"tool": "write_document", "name": "a"}]


def test_a_server_gone_mid_loop_is_an_error(ollama, memory_briefing):
    bot = leader(ollama)

    def then_stop(body):
        ollama.chat = lambda body: (_ for _ in ()).throw(ConnectionError())
        return 200, tool_reply(call("write_document", {"name": "a", "text": "b"}))
    ollama.chat = then_stop
    result = bot.take_turn(memory_briefing, 60.0)
    assert result.missed_deadline is True and result.steps == 2
    assert result.documents["a"] == "b"


def test_a_slow_step_times_out_with_the_documents_kept(ollama, memory_briefing):
    script(ollama, tool_reply(call("write_document", {"name": "a", "text": "b"})), "slow")
    started = time.monotonic()
    result = leader(ollama).take_turn(memory_briefing, 2.5)
    assert time.monotonic() - started < 2.5
    assert_missed(result, "timeout")
    assert result.steps == 2 and result.documents["a"] == "b"
    assert result.usage["input_tokens"] == 3913
    assert ollama.disconnected.wait(3)


def test_no_time_for_any_step(ollama, memory_briefing):
    result = leader(ollama).take_turn(memory_briefing, 1.2)
    assert_missed(result, "timeout")
    assert (result.steps, result.documents, result.tool_log) == (0, None, [])
    assert ollama.requests == []


def test_malformed_and_unknown_tool_calls(ollama, memory_briefing):
    first = tool_reply(content="hmm")
    first["message"]["tool_calls"] = "oops"
    script(ollama, first, tool_reply(42, {"nofunction": 1}),
           tool_reply(call("launch_missiles", {"target": "r09"}), call(None, {})),
           tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 4
    assert result.tool_log == [{"tool": "launch_missiles", "error": True},
                               {"tool": "None", "error": True},
                               {"tool": "submit_orders"}]
    second, third, fourth = (ollama.requests[i]["messages"] for i in (1, 2, 3))
    assert "tool_calls" not in second[2] and second[3] == {"role": "user", "content": REMINDER}
    assert "tool_calls" not in third[4] and third[5]["content"] == REMINDER
    assert [m.get("tool_name") for m in fourth[6:]] == [None, "launch_missiles", ""]
    assert fourth[6]["tool_calls"][1]["function"] == {"name": "", "arguments": {}}
    assert "no tool named" in fourth[7]["content"]


def test_a_missing_message_becomes_an_empty_assistant_turn(ollama, memory_briefing):
    empty = reply()
    del empty["message"]
    script(ollama, empty, tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS
    assert ollama.requests[1]["messages"][2:] == [
        {"role": "assistant", "content": ""}, {"role": "user", "content": REMINDER}]


def test_an_unreadable_reply_mid_loop(ollama, memory_briefing):
    script(ollama, (200, b"<html>proxy</html>"))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert_missed(result, "error: Ollama sent an unreadable reply")
    assert result.steps == 1


def test_a_failed_submit_can_be_retried(ollama, memory_briefing):
    script(ollama, tool_reply(call("submit_orders", ["not", "an", "object"])),
           tool_reply(SUBMIT))
    result = leader(ollama).take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 2
    assert result.tool_log == [{"tool": "submit_orders", "error": True},
                               {"tool": "submit_orders"}]


def test_the_think_retry_works_in_the_loop(ollama, memory_briefing):
    def picky(body):
        if "think" in body:
            return 400, {"error": f'"{MODEL}" does not support thinking'}
        return 200, tool_reply(SUBMIT)
    ollama.chat = picky
    bot = leader(ollama)
    result = bot.take_turn(memory_briefing, 60.0)
    assert result.orders == ORDERS and result.steps == 1       # the refused call is no step
    assert len(ollama.requests) == 2 and "think" not in ollama.body
    bot.take_turn(memory_briefing, 60.0)
    assert len(ollama.requests) == 3 and "think" not in ollama.body


def test_the_loop_reply_allowance_depends_on_the_constructor(ollama, memory_briefing):
    script(ollama, tool_reply(SUBMIT))
    leader(ollama).take_turn(memory_briefing, 60.0)
    assert ollama.body["options"]["num_predict"] == 1024
    script(ollama, tool_reply(SUBMIT))
    leader(ollama, think=True).take_turn(memory_briefing, 60.0)
    assert ollama.body["options"]["num_predict"] == 4096
    script(ollama, tool_reply(SUBMIT))
    leader(ollama, max_output_tokens=2000).take_turn(memory_briefing, 60.0)
    assert ollama.body["options"]["num_predict"] == 2000
    script(ollama, tool_reply(SUBMIT))
    leader(ollama, think=True, max_output_tokens=700).take_turn(memory_briefing, 60.0)
    assert ollama.body["options"]["num_predict"] == 700


class MemoryTextBriefing(TextBriefing):
    """A memory-on briefing of chosen sizes, for the loop's context size."""

    def __init__(self, static_chars: int, situation_chars: int = 100):
        super().__init__(static_chars, situation_chars)
        self.static_text_value = self.static
        self.static = {"memory": True, "fog": False}
        self.turn = 3
        self.documents = {}
        self.history = None

    def static_text(self) -> str:
        return self.static_text_value


def test_the_loop_context_counts_the_tools_and_headroom_and_holds_for_the_turn(ollama):
    small = MemoryTextBriefing(12000)
    system, user = small.static_text(), small.situation_text()
    tools = json.dumps(ollama_tools(False))
    # This size needs both the tool definitions and the headroom to pass 8192.
    out = DEFAULT_LOOP_OUTPUT_TOKENS
    assert estimate_prompt_tokens(system, user) + out + LOOP_HEADROOM_TOKENS <= 8192
    assert estimate_prompt_tokens(system, user, tools) + out <= 8192
    assert estimate_prompt_tokens(system, user, tools) + out + LOOP_HEADROOM_TOKENS > 8192

    # Step 1's real prompt shows the estimate was low: the context grows, but
    # only for later turns; step 2 keeps the turn's size.
    script(ollama, tool_reply(call("write_document", {"name": "a", "text": "b"}),
                              prompt_eval_count=16000),
           tool_reply(SUBMIT))
    bot = leader(ollama)
    assert bot.take_turn(small, 60.0).orders == ORDERS
    assert [b["options"]["num_ctx"] for b in ollama.requests] == [16384, 16384]
    script(ollama, tool_reply(SUBMIT))
    bot.take_turn(small, 60.0)
    assert ollama.body["options"]["num_ctx"] == 32768

    # The memory-off call of the same texts still fits 8192.
    OllamaLeader._contexts.clear()
    leader(ollama).take_turn(TextBriefing(12000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 8192


def test_a_prompt_that_did_not_fit_ends_the_loop_and_grows_the_context(ollama):
    small = MemoryTextBriefing(4000)
    bot = leader(ollama)
    script(ollama, (400, {"error": "the prompt is longer than the context length currently "
                                   "available to the model"}))
    result = bot.take_turn(small, 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert result.steps == 1 and ollama.body["options"]["num_ctx"] == 8192
    script(ollama, tool_reply(call("read_document", {"name": "x"})),
           tool_reply(prompt_eval_count=16384 - 2))       # a prompt cut by an older server
    result = bot.take_turn(small, 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert result.steps == 2 and result.usage["input_tokens"] == 3913 + 16382
    assert [b["options"]["num_ctx"] for b in ollama.requests[-2:]] == [16384, 16384]
    script(ollama, tool_reply(SUBMIT))
    bot.take_turn(small, 60.0)
    assert ollama.body["options"]["num_ctx"] == 32768


def test_a_loop_too_big_for_any_context_sends_nothing(ollama):
    result = leader(ollama).take_turn(MemoryTextBriefing(85000), 60.0)
    assert_missed(result, REASON_NO_FIT)
    assert result.steps == 0 and ollama.requests == []


def test_an_explicit_num_ctx_is_used_in_the_loop(ollama):
    script(ollama, tool_reply(SUBMIT))
    leader(ollama, num_ctx=8192).take_turn(MemoryTextBriefing(12000), 60.0)
    assert ollama.body["options"]["num_ctx"] == 8192


@pytest.mark.parametrize("value", [0, 21, -1, True, "5", 2.5, None])
def test_max_steps_must_be_a_whole_number_from_1_to_20(ollama, value):
    with pytest.raises(ValueError, match="max_steps"):
        leader(ollama, max_steps=value)


def test_max_steps_default_and_make_leader_pass_through(ollama):
    assert leader(ollama).max_steps == 5
    assert leader(ollama, max_steps=1).max_steps == 1
    assert leader(ollama, max_steps=20).max_steps == 20
    built = make_leader({"kind": "ollama", "model": MODEL, "host": ollama.host,
                         "max_steps": 7}, "valmark", 7)
    assert built.max_steps == 7
    with pytest.raises(ValueError, match="max_steps"):
        make_leader({"kind": "ollama", "model": MODEL, "host": ollama.host,
                     "max_steps": 0}, "valmark", 7)


def test_a_full_game_with_memory_against_the_fake_server(ollama, tmp_path, monkeypatch, capsys):
    """Runner, CLI and leader with memory on: each turn writes a note, then submits."""
    from frontlines import cli

    def play(body):
        messages = body["messages"]
        if messages[-1]["role"] == "tool":
            return 200, tool_reply(call("submit_orders", {
                "unit_orders": [], "builds": [], "commentary": "Holding the line."}))
        turn = sum(1 for m in messages if m["role"] == "user")
        return 200, tool_reply(call("append_document",
                                    {"name": "diary", "text": f"step from {turn} user msgs"}))
    ollama.chat = play

    def via_fake(spec, nation_id, seed):
        if spec.get("kind") == "ollama":
            spec = dict(spec, host=ollama.host)
        return make_leader(spec, nation_id, seed)

    monkeypatch.setattr(cli, "make_leader", via_fake)
    assert cli.main(["run", "--seed", "3", "--a", f"ollama:{MODEL}", "--b", "scripted:turtle",
                     "--regions", "10", "--turns", "3", "--runs-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    run_dir = RunDir(tmp_path / "seed3-qwen3.5-9b-vs-turtle")
    assert run_dir.read_manifest()["status"] == "finished"
    turn = run_dir.read_turn(3)
    record = turn["record"]["leaders"]["ardenia"]
    assert record["missed_deadline"] is False and record["commentary"] == "Holding the line."
    assert record["steps"] == 2
    assert record["tool_calls"] == [{"tool": "append_document", "name": "diary"},
                                    {"tool": "submit_orders"}]
    assert record["usage"]["input_tokens"] == 2 * 3913
    diary = turn["workspaces"]["ardenia"]["diary"]
    assert diary["text"].count("\n") == 2 and diary["written_turn"] == 3
    assert len(ollama.requests) == 6
    assert all("format" not in body for body in ollama.requests)


@pytest.mark.skipif(os.environ.get("FRONTLINES_OLLAMA_LIVE") != "1",
                    reason="set FRONTLINES_OLLAMA_LIVE=1 to run against a real Ollama server")
def test_live_tool_loop_against_ollama(memory_briefing):
    model = os.environ.get("FRONTLINES_OLLAMA_MODEL", MODEL)
    result = OllamaLeader(model, "ardenia").take_turn(memory_briefing, 300.0)
    print(f"\nlive loop: {result.steps} steps, {result.latency_s:.1f}s, "
          f"prompt {result.usage['input_tokens']}, output {result.usage['output_tokens']}, "
          f"tools {result.tool_log}, documents {result.documents}, miss {result.miss_reason}")
    if result.miss_reason == "truncated":
        # Seen in about one turn in four on 2026-12-05: without `format` the
        # model may spend its whole reply allowance on prose. A cut step is
        # now asked again, so this needs the last step cut as well.
        pytest.xfail("the model used its reply allowance on prose")
    assert result.missed_deadline is False, result.miss_reason
    assert isinstance(result.orders, dict) and 1 <= result.steps <= 5
    assert result.tool_log and result.tool_log[-1] == {"tool": "submit_orders"}


# ---------------------------------------------------------------------------
# Phase 4 stage A: construct (contracts 10.5)
# ---------------------------------------------------------------------------

CONSTRUCT = [{"building": "fort", "region": "r05"}]


@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("economy", [True, False])
def test_the_format_follows_the_briefings_economy_setting(ollama, briefing, fog, economy):
    from frontlines.orders import orders_schema
    changed = _replace(briefing, static={**briefing.static, "fog": fog, "economy": economy})
    leader(ollama).take_turn(changed, 60.0)
    assert ollama.body["format"] == orders_schema(fog, economy)
    assert ("construct" in ollama.body["format"]["properties"]) is economy


def test_a_single_reply_passes_construct_on_raw(ollama, briefing):
    economy = _replace(briefing, static={**briefing.static, "economy": True})
    sent = dict(ORDERS, construct=CONSTRUCT)
    ollama.chat = lambda body: (200, reply(content=json.dumps(sent)))
    result = leader(ollama).take_turn(economy, 60.0)
    assert result.orders == sent


def test_the_loop_offers_construct_and_recovers_it_from_a_string(ollama, memory_briefing):
    economy = _replace(memory_briefing, static={**memory_briefing.static, "economy": True})
    sent = dict(ORDERS, construct=json.dumps(CONSTRUCT))
    script(ollama, tool_reply(call("submit_orders", sent)))
    result = leader(ollama).take_turn(economy, 60.0)
    assert result.orders == dict(ORDERS, construct=CONSTRUCT)
    tools = ollama.requests[0]["tools"]
    assert tools == ollama_tools(economy.static["fog"], True)
    assert "construct" in tools[-1]["function"]["parameters"]["properties"]
    # The economy-off loop offers the earlier schema.
    assert ollama_tools(False) == ollama_tools(False, economy=False)
    assert "construct" not in ollama_tools(True)[-1]["function"]["parameters"]["properties"]
