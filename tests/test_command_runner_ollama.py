"""A whole game with generals through the fake Ollama server (contracts 17.10).

Leaders and generals are real ``OllamaLeader`` objects talking to
``FakeOllama`` (tests/test_local_leader.py) over a socket; each general's
object is wrapped in a thin spy that notes its thread and timing. Ardenia
appoints three generals on turn 1: Voss (g1) answers well, Kern (g2) answers
but his machine is so slow that the answer comes back after the deadline
(a runner timeout and late spend), Brand (g3) sends rubbish. Valmark appoints
Ostra (g4), whose server hangs on turn 2 until the leader's own request times
out. The deadline is 2 seconds, the smallest an Ollama call fits in.
"""

from __future__ import annotations

import json
import re
import threading
import time

import pytest

from frontlines.leaders.base import make_leader
from frontlines.leaders.local import OllamaLeader
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.orders import GENERAL_ORDERS_JSON_SCHEMA
from frontlines.runner import create_run, run_game
from test_local_leader import MODEL, FakeOllama, reply

A, B = "ardenia", "valmark"
DEADLINE = 2.0
SPEC = {"kind": "ollama", "model": MODEL}
ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


def turn_of(user_text: str) -> int:
    return int(re.match(r"TURN (\d+) OF", user_text).group(1))


def appoint(name: str, units: list[str]) -> dict:
    return {"general": name, "action": "assign", "unit_ids": units, "directive": "Hold."}


def answer(body: dict):
    """What the fake server says to one request."""
    system = body["messages"][0]["content"]
    user = body["messages"][-1]["content"]
    turn = turn_of(user)
    if "STANDING BRIEFING FOR A GENERAL" in system:
        general_id = re.search(r"General \w+ \((g\d+)\)", user).group(1)
        if general_id == "g3":
            return 200, reply(content="Brand thinks the war is going well.")
        if general_id == "g4" and turn == 2:
            return "slow"
        return 200, reply(content=json.dumps(
            {"unit_orders": [], "report": f"{general_id} holding on turn {turn}."}))
    command = []
    if turn == 1 and "BRIEFING FOR ARDENIA" in system:
        command = [appoint("Voss", ["u1"]), appoint("Kern", ["u2"]), appoint("Brand", ["u3"])]
    elif turn == 1:
        command = [appoint("Ostra", ["u5"])]
    return 200, reply(content=json.dumps({"unit_orders": [], "builds": [],
                                          "command": command, "commentary": "Holding."}))


class Spy:
    """Plays a general on an Ollama object and notes each call. On turn 2 the
    object that plays Kern (g2) is slow after its answer has come back."""

    def __init__(self, inner: OllamaLeader, notes: list, lock: threading.Lock):
        self.inner, self.notes, self.lock = inner, notes, lock
        self.kind, self.model = inner.kind, inner.model

    def take_turn(self, briefing, deadline_s):
        started = time.monotonic()
        result = self.inner.take_turn(briefing, deadline_s)
        if briefing.turn == 2 and briefing.general_id == "g2":
            time.sleep(DEADLINE + 0.4 - (time.monotonic() - started))
        with self.lock:
            self.notes.append({"turn": briefing.turn, "general": briefing.general_id,
                               "thread": threading.current_thread().name,
                               "deadline": deadline_s, "start": started,
                               "end": time.monotonic(), "spy": id(self)})
        return result


@pytest.fixture
def ollama():
    fake = FakeOllama()
    fake.chat = answer
    yield fake
    fake.stop()


@pytest.fixture(autouse=True)
def fresh_contexts():
    OllamaLeader._contexts.clear()
    yield
    OllamaLeader._contexts.clear()


def test_a_whole_game_of_ollama_leaders_and_generals(ollama, tmp_path):
    spec = dict(SPEC, host=ollama.host)
    settings = Settings(seed=5, max_turns=3, deadline_s=DEADLINE, command=True,
                        command_nations=(A, B))
    run_dir = create_run(tmp_path, "local", generate_map(5, 8), load_default_catalog(),
                         settings, {A: spec, B: spec}, {A: spec, B: spec})
    leaders = {nation_id: make_leader(spec, nation_id, 5) for nation_id in (A, B)}
    notes: list[dict] = []
    lock = threading.Lock()
    generals = {nation_id: [Spy(make_leader(spec, nation_id, 5), notes, lock)
                            for _ in range(3)]
                for nation_id in (A, B)}

    manifest = run_game(run_dir, leaders, generals=generals)
    assert manifest["status"] == "finished" and manifest["latest_turn"] == 3

    # Turn 1: the leaders appoint; nobody had a general when it began.
    one = run_dir.read_turn(1)["record"]
    assert one["generals"] == {A: {}, B: {}}
    assert [e["general"] for e in one["events"] if e["type"] == "general_appointed"] == [
        "g1", "g2", "g3", "g4"]

    # Turn 2: every seat was asked at once.
    two = run_dir.read_turn(2)["record"]
    voss, kern, brand = (two["generals"][A][g] for g in ("g1", "g2", "g3"))
    assert (voss["kind"], voss["model"], voss["missed_deadline"], voss["report"]) == (
        "ollama", MODEL, False, "g1 holding on turn 2.")
    assert voss["usage"] == dict(ZERO_USAGE, input_tokens=3913, output_tokens=215)
    assert voss["orders"] == {"unit_orders": [], "report": "g1 holding on turn 2."}
    # Kern's answer came after the deadline: a timeout, at the deadline, free.
    assert (kern["missed_deadline"], kern["miss_reason"], kern["latency_s"], kern["orders"],
            kern["usage"], kern["cost_usd"]) == (True, "timeout", DEADLINE, None,
                                                 ZERO_USAGE, 0.0)
    # Brand sent rubbish, which the model was still asked for.
    assert (brand["missed_deadline"], brand["miss_reason"], brand["orders"]) == (
        True, "invalid_output", None)
    assert brand["usage"]["input_tokens"] == 3913
    # Ostra's request hung; his own request timeout ended it in time.
    ostra = two["generals"][B]["g4"]
    assert (ostra["missed_deadline"], ostra["miss_reason"]) == (True, "timeout")
    assert ostra["usage"] == ZERO_USAGE and 1.0 <= ostra["latency_s"] < DEADLINE
    assert "late_cost_usd" not in two["leaders"][A]
    assert two["leaders"][A]["missed_deadline"] is False

    # Turn 3: Kern's late answer is counted on his leader's record.
    three = run_dir.read_turn(3)["record"]
    assert three["leaders"][A]["late_cost_usd"] == 0.0
    assert three["leaders"][A]["usage"]["input_tokens"] == 2 * 3913
    assert "late_cost_usd" not in three["leaders"][B]
    assert three["generals"][A]["g2"]["missed_deadline"] is False
    assert three["generals"][B]["g4"]["report"] == "g4 holding on turn 3."

    # Totals hold every seat's tokens, the late ones included.
    for nation_id in (A, B):
        counted = 0
        for turn in (1, 2, 3):
            record = run_dir.read_turn(turn)["record"]
            counted += record["leaders"][nation_id]["usage"]["input_tokens"]
            counted += sum(entry["usage"]["input_tokens"]
                           for entry in record["generals"][nation_id].values())
        assert manifest["totals"]["by_nation"][nation_id]["input_tokens"] == counted

    # Threads: one per seat, named after it, all of turn 2's started before
    # either slow one ended, so the seats really were asked together.
    turn_two = [note for note in notes if note["turn"] == 2]
    assert sorted(note["thread"] for note in turn_two) == [
        "frontlines-general-ardenia-g1", "frontlines-general-ardenia-g2",
        "frontlines-general-ardenia-g3", "frontlines-general-valmark-g4"]
    slow_ends = [note["end"] for note in turn_two if note["general"] in ("g2", "g4")]
    assert max(note["start"] for note in turn_two) < min(slow_ends)
    assert all(note["deadline"] <= DEADLINE for note in notes)
    # Kern's object was still busy when turn 3 began: his call there waited
    # for it, inside the deadline, and was never run twice at once.
    kern_calls = [note for note in notes if note["general"] == "g2"]
    assert kern_calls[1]["start"] >= kern_calls[0]["end"]
    assert kern_calls[1]["deadline"] < DEADLINE
    # Each general kept his object.
    by_general = {}
    for note in notes:
        by_general.setdefault(note["general"], set()).add(note["spy"])
    assert all(len(spies) == 1 for spies in by_general.values())

    # A general's request: one constrained call, no tools.
    general_bodies = [body for body in ollama.requests
                      if "STANDING BRIEFING FOR A GENERAL" in body["messages"][0]["content"]]
    assert len(general_bodies) == 8
    assert all(body["format"] == GENERAL_ORDERS_JSON_SCHEMA and "tools" not in body
               for body in general_bodies)
