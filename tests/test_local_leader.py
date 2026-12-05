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


def test_unknown_kind_names_all_three():
    with pytest.raises(ValueError, match='"scripted", "claude" or "ollama"'):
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
    assert cli.main(["run", "--seed", "3", "--a", f"ollama:{MODEL}", "--b", "scripted:turtle",
                     "--regions", "10", "--turns", "4", "--runs-dir", str(tmp_path)]) == 0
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
