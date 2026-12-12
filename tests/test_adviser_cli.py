"""The command line with advisers (docs/contracts.md 17.17, 17.26):
``--a-adviser``, ``--b-adviser``, the manifest's ``adviser`` specs, who pays,
the default deadline, the first printed line, the per-turn line and
``resume``.

Claude and Ollama specs are played by stand-ins (``cli.make_leader`` is
replaced), so no model, key or server is used; scripted ones are real.
A scripted leader appoints its adviser on turn 1 (part B5); a game whose
adviser is played by a stand-in has a stand-in leader that appoints one on
turn 1.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from frontlines import cli
from frontlines.cli import ADVISER_LOCAL_EXTRA_S, main
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.storage import RunDir

A, B = "ardenia", "valmark"
AGGRESSOR = {"kind": "scripted", "strategy": "aggressor"}
BALANCED = {"kind": "scripted", "strategy": "balanced"}
QUESTION = "How strong is each side?"


def run_args(runs: Path, *extra: str, a: str = "scripted:aggressor",
             b: str = "scripted:balanced", turns: str = "4") -> list[str]:
    return ["run", "--seed", "3", "--a", a, "--b", b, "--regions", "10", "--turns", turns,
            "--runs-dir", str(runs), "--flat", "--no-economy", "--run-id", "game", *extra]


def one_line_error(capsys) -> str:
    out, err = capsys.readouterr()
    assert "Traceback" not in err and "Traceback" not in out
    lines = err.strip().splitlines()
    assert len(lines) == 1, err
    assert lines[0].startswith("error: ")
    return lines[0]


class Stand:
    """Plays a Claude or Ollama spec. As a leader with an adviser seat it
    appoints one when it has none; as a general it holds; as an adviser it
    writes a paper naming the turn, or misses when ``miss`` says so."""

    miss: dict = {}          # turn -> miss reason, for every adviser stand-in

    def __init__(self, spec: dict):
        self.kind, self.model = spec["kind"], spec["model"]

    def take_turn(self, briefing, deadline_s):
        if briefing.role == "general":
            return LeaderResult(orders={"unit_orders": [], "report": "Holding."})
        if briefing.role == "adviser":
            reason = self.miss.get(briefing.turn)
            if reason:
                return LeaderResult(orders=None, missed_deadline=True, miss_reason=reason)
            return LeaderResult(orders={"paper": f"Paper of turn {briefing.turn}."},
                                cost_usd=0.001)
        command = []
        if "adviser" in briefing.static and briefing.situation.get("adviser") is None:
            command = [{"general": None, "action": "advise", "unit_ids": [],
                        "directive": QUESTION}]
        return LeaderResult(orders={"unit_orders": [], "builds": [], "command": command,
                                    "commentary": "hold"})


@pytest.fixture
def built(monkeypatch):
    """Every leader object the command line builds, as (nation, spec)."""
    made: list[tuple[str, dict]] = []
    monkeypatch.setattr(Stand, "miss", {})

    def fake(spec, nation_id, seed):
        made.append((nation_id, dict(spec)))
        if spec.get("kind") in ("claude", "ollama"):
            return Stand(spec)
        return make_leader(spec, nation_id, seed)

    monkeypatch.setattr(cli, "make_leader", fake)
    return made


def records(run_dir: RunDir) -> list[dict]:
    latest = run_dir.read_manifest()["latest_turn"]
    return [run_dir.read_turn(turn)["record"] for turn in range(1, latest + 1)]


# ---------------------------------------------------------------------------
# The flags and the manifest
# ---------------------------------------------------------------------------

def test_each_side_with_a_staff_has_an_adviser_on_its_own_spec_by_default(
        tmp_path, capsys, built):
    assert main(run_args(tmp_path)) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()
    assert out.splitlines()[0].startswith(
        "Run game: Ardenia (scripted:aggressor, generals scripted:aggressor, adviser "
        "scripted:aggressor) vs Valmark (scripted:balanced, generals scripted:balanced, "
        "adviser scripted:balanced), map ")
    run_dir = RunDir(tmp_path / "game")
    manifest = run_dir.read_manifest()
    assert manifest["settings"]["adviser_nations"] == [A, B]
    assert "adviser_paid" not in manifest["settings"]       # scripted advisers are free
    assert [n["adviser"] for n in manifest["nations"]] == [AGGRESSOR, BALANCED]
    # Every adviser's object is built before turn 1, after the generals'.
    assert built[-2:] == [(A, AGGRESSOR), (B, BALANCED)]
    # The catalog holds the adviser's rules.
    rules = run_dir.load_catalog().rules
    assert (rules["adviser_upkeep"], rules["paper_max_chars"], rules["question_max_chars"]) \
        == (4, 800, 160)
    # Scripted leaders appoint their advisers on turn 1 (part B5); each is
    # asked from turn 2 and writes a paper.
    assert manifest["status"] == "finished"
    first, *rest = records(run_dir)
    assert first["advisers"] == {A: None, B: None} and rest
    assert all(record["advisers"][n]["kind"] == "scripted" and record["advisers"][n]["paper"]
               for record in rest for n in (A, B))
    assert "adviser scripted:aggressor  cost" in out


@pytest.mark.parametrize("flags", [("--a-adviser", "none", "--b-adviser", "none"),
                                   ("--a-adviser", "NONE", "--b-adviser", " None ")])
def test_both_advisers_none_is_the_stage_a_game(tmp_path, capsys, built, flags):
    assert main(run_args(tmp_path / "none", *flags)) == 0
    out, _ = capsys.readouterr()
    assert ("Ardenia (scripted:aggressor, generals scripted:aggressor, adviser none) vs "
            "Valmark (scripted:balanced, generals scripted:balanced, adviser none)"
            ) in out.splitlines()[0]
    none = RunDir(tmp_path / "none" / "game")
    manifest = none.read_manifest()
    assert "adviser_nations" not in manifest["settings"]
    assert "adviser_paid" not in manifest["settings"]
    assert all("adviser" not in nation for nation in manifest["nations"])
    assert "adviser_upkeep" not in none.load_catalog().rules
    assert all("advisers" not in record for record in records(none))
    assert built.count((A, AGGRESSOR)) == 4             # the leader and three generals

    # With scripted seats and free advisers, the default game's turn files
    # are this game's once the advisers are taken out (17.29, 3): each
    # nation's adviser key, the adviser events, record.advisers and the
    # advise items of record.orders.
    assert main(run_args(tmp_path / "default", "--quiet")) == 0
    default = RunDir(tmp_path / "default" / "game")
    for turn in range(manifest["latest_turn"] + 1):
        with_seat, without = default.read_turn(turn), none.read_turn(turn)
        for nation in with_seat["state"]["nations"].values():
            assert (nation.pop("adviser", None) is not None) == (turn > 0)
        if turn > 0:
            record = with_seat["record"]
            advisers = record.pop("advisers")
            assert (advisers == {A: None, B: None}) == (turn == 1)
            kept = [e for e in record["events"] if not e["type"].startswith("adviser_")]
            assert len(kept) == len(record["events"]) - (2 if turn == 1 else 0)
            record["events"] = kept
            for orders in record["orders"].values():
                items = [i for i in orders["command"] if i["action"] != "advise"]
                assert len(items) == len(orders["command"]) - (turn == 1)
                orders["command"] = items
            for entry in list(record["leaders"].values()) + \
                    list(without["record"]["leaders"].values()):
                entry.pop("latency_s")
        assert with_seat == without


def test_a_side_without_generals_has_no_adviser(tmp_path, capsys, built):
    assert main(run_args(tmp_path, "--a-generals", "none")) == 0
    out, _ = capsys.readouterr()
    assert "Ardenia (scripted:aggressor, generals none, adviser none) vs" in out
    manifest = RunDir(tmp_path / "game").read_manifest()
    assert manifest["settings"]["adviser_nations"] == [B]
    assert "adviser" not in manifest["nations"][0]
    assert manifest["nations"][1]["adviser"] == BALANCED
    # Giving it none is no error.
    assert main(run_args(tmp_path / "two", "--a-generals", "none", "--a-adviser", "none",
                         "--quiet")) == 0


def test_another_spec_for_the_adviser(tmp_path, capsys, built):
    assert main(run_args(tmp_path, "--b-adviser", "claude:claude-haiku-5-5@low")) == 0
    out, _ = capsys.readouterr()
    assert ("Valmark (scripted:balanced, generals scripted:balanced, "
            "adviser claude:claude-haiku-5-5@low)") in out.splitlines()[0]
    manifest = RunDir(tmp_path / "game").read_manifest()
    claude = {"kind": "claude", "model": "claude-haiku-5-5", "effort": "low"}
    assert manifest["nations"][1]["adviser"] == claude
    assert manifest["nations"][1]["generals"] == BALANCED
    # --command-cost claude (the default): the Claude adviser pays, the
    # scripted generals do not.
    assert manifest["settings"]["adviser_paid"] == [B]
    assert "command_paid" not in manifest["settings"]
    assert built.count((B, claude)) == 1
    assert manifest["settings"]["deadline_s"] == 120.0


@pytest.mark.parametrize("cost, command_paid, adviser_paid", [
    ("claude", None, [A]), ("all", [A, B], [A, B]), ("none", None, None)])
def test_command_cost_sets_who_pays_by_the_advisers_own_spec(
        tmp_path, capsys, built, cost, command_paid, adviser_paid):
    # A Claude adviser beside an Ollama leader and Ollama generals.
    assert main(run_args(tmp_path, "--a", "ollama:qwen3.5:9b", "--a-adviser",
                         "claude:claude-haiku-5-5", "--command-cost", cost, "--quiet",
                         "--turns", "2")) == 0
    capsys.readouterr()
    settings = RunDir(tmp_path / "game").read_manifest()["settings"]
    assert settings.get("command_paid") == command_paid
    assert settings.get("adviser_paid") == adviser_paid


@pytest.mark.parametrize("flag", ["--a-adviser", "--b-adviser"])
@pytest.mark.parametrize("value", ["none", "scripted:turtle"])
def test_an_adviser_flag_with_no_command_is_an_error(tmp_path, capsys, flag, value):
    assert main(run_args(tmp_path, "--no-command", flag, value)) == 1
    assert "--no-command" in one_line_error(capsys)
    assert not (tmp_path / "game").exists()


@pytest.mark.parametrize("side", ["a", "b"])
def test_an_adviser_for_a_side_without_generals_is_an_error(tmp_path, capsys, side):
    assert main(run_args(tmp_path, f"--{side}-generals", "none",
                         f"--{side}-adviser", "scripted:turtle")) == 1
    line = one_line_error(capsys)
    assert f"--{side}-adviser scripted:turtle needs generals" in line
    assert not (tmp_path / "game").exists()
    # With both sides' generals none (command off) too.
    assert main(run_args(tmp_path, "--a-generals", "none", "--b-generals", "none",
                         f"--{side}-adviser", "scripted:turtle")) == 1
    assert "needs generals" in one_line_error(capsys)


def test_a_bad_adviser_spec_is_an_error(tmp_path, capsys):
    assert main(run_args(tmp_path, "--a-adviser", "adviser:clausewitz")) == 1
    assert "not a leader spec" in one_line_error(capsys)
    assert main(run_args(tmp_path, "--b-adviser", "scripted:napoleon")) == 1
    line = one_line_error(capsys)
    assert line.startswith("error: cannot make the adviser scripted:napoleon for valmark")
    assert not (tmp_path / "game").exists()


def test_an_unpriced_claude_adviser_stops_the_game_before_it_starts(tmp_path, capsys):
    pytest.importorskip("anthropic")
    assert main(run_args(tmp_path, "--a-adviser", "claude:claude-no-such-model")) == 1
    line = one_line_error(capsys)
    assert line.startswith("error: cannot make the adviser claude:claude-no-such-model "
                           "for ardenia: ")
    assert not (tmp_path / "game").exists()


def test_help_lists_the_adviser_flags(capsys):
    assert main(["run", "--help"]) == 0
    out, _ = capsys.readouterr()
    for flag in ("--a-adviser", "--b-adviser"):
        assert flag in out


# ---------------------------------------------------------------------------
# The default deadline
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("extra, a, deadline, note", [
    ((), "ollama:qwen3.5:9b", 480.0, "(the default with local generals and a local adviser)"),
    (("--a-generals", "scripted:turtle"), "ollama:qwen3.5:9b", 360.0,
     "(the default with a local model and a local adviser)"),
    (("--a-generals", "scripted:turtle", "--a-adviser", "none"), "ollama:qwen3.5:9b", 300.0,
     "(the default with a local model)"),
    (("--a-adviser", "none"), "ollama:qwen3.5:9b", 420.0, "(the default with local generals)"),
    (("--a-adviser", "ollama:gemma4:e4b"), "scripted:turtle", 180.0,
     "(the default with a local adviser)"),
    (("--a-generals", "ollama:gemma4:e4b", "--a-adviser", "scripted:turtle"),
     "scripted:turtle", 420.0, "(the default with local generals)"),
    (("--deadline", "50"), "ollama:qwen3.5:9b", 50.0, None),
    ((), "scripted:turtle", 120.0, None),
])
def test_the_default_deadline(tmp_path, capsys, built, extra, a, deadline, note):
    assert main(run_args(tmp_path, *extra, a=a, turns="2")) == 0
    out, _ = capsys.readouterr()
    manifest = RunDir(tmp_path / "game").read_manifest()
    assert manifest["settings"]["deadline_s"] == deadline
    first = out.splitlines()[0]
    if note is None:
        assert "deadline" not in first
    else:
        assert first.endswith(f"deadline {deadline:g}s a turn {note}")


def test_a_local_adviser_adds_sixty_seconds():
    assert ADVISER_LOCAL_EXTRA_S == 60.0


# ---------------------------------------------------------------------------
# A game whose adviser is asked
# ---------------------------------------------------------------------------

def test_an_appointed_adviser_is_asked_and_recorded_through_the_command_line(
        tmp_path, capsys, built):
    Stand.miss.update({3: "refusal"})
    assert main(run_args(tmp_path, "--a", "ollama:qwen3.5:9b", "--a-generals", "none",
                         "--a-adviser", "none", "--b", "claude:claude-haiku-5-5",
                         "--b-generals", "scripted:balanced", "--command-cost", "none")) == 0
    out, _ = capsys.readouterr()
    run_dir = RunDir(tmp_path / "game")
    manifest = run_dir.read_manifest()
    assert manifest["settings"]["adviser_nations"] == [B]
    one, two, three, four = records(run_dir)
    assert one["advisers"] == {A: None, B: None}
    assert two["advisers"][A] is None
    assert two["advisers"][B] == {
        "kind": "claude", "model": "claude-haiku-5-5", "question": QUESTION,
        "reply": {"paper": "Paper of turn 2."}, "paper": "Paper of turn 2.",
        "rejections": [], "missed_deadline": False, "miss_reason": None, "latency_s": 0.0,
        "usage": {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0,
                  "cache_creation_input_tokens": 0},
        "cost_usd": 0.001}
    assert three["advisers"][B]["miss_reason"] == "refusal"
    assert four["advisers"][B]["paper"] == "Paper of turn 4."
    # The totals and the per-turn cost count the adviser's spend.
    assert manifest["totals"]["by_nation"][B]["cost_usd"] == pytest.approx(0.002)
    turn_lines = [line for line in out.splitlines() if line.startswith("turn ")]
    assert "cost $0.0010" in turn_lines[1] and "cost $0.0020" in turn_lines[3]
    assert "missed: valmark adviser (refusal)" in turn_lines[2]
    assert "missed" not in turn_lines[1]
    assert "valmark  claude:claude-haiku-5-5  generals scripted:balanced  " \
           "adviser claude:claude-haiku-5-5  cost $0.0020" in out


def test_the_turn_line_names_a_missed_and_an_unpaid_adviser():
    turn_file = {"turn": 5, "date": "1918-05", "state": {"regions": {}, "units": []},
                 "record": {"events": [], "leaders": {},
                            "advisers": {A: {"missed_deadline": True, "miss_reason": "timeout"},
                                         B: {"missed_deadline": True, "miss_reason": "unpaid"}}}}
    line = cli._turn_line(turn_file, [A, B], 0.0)
    assert line.endswith(" | missed: ardenia adviser (timeout) | unpaid: valmark adviser")
    turn_file["record"]["advisers"] = {A: None, B: {"missed_deadline": False}}
    assert "missed" not in cli._turn_line(turn_file, [A, B], 0.0)


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------

def interrupted(tmp_path, monkeypatch, *extra: str, **kwargs) -> RunDir:
    real = cli.run_game

    def stop_after_two(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        def stop(turn):
            on_turn(turn)
            if turn["turn"] == 2:
                raise KeyboardInterrupt
        return real(run_dir, leaders, on_turn=stop, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", stop_after_two)
    assert main(run_args(tmp_path, *extra, turns="5", **kwargs)) == 130
    monkeypatch.setattr(cli, "run_game", real)
    return RunDir(tmp_path / "game")


def spy_on_run_game(monkeypatch) -> list[dict]:
    seen: list[dict] = []
    real = cli.run_game

    def spy(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        seen.append(command)
        return real(run_dir, leaders, on_turn=on_turn, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", spy)
    return seen


def test_resume_with_an_adviser_builds_the_same_adviser(tmp_path, capsys, monkeypatch, built):
    claude = {"kind": "claude", "model": "claude-haiku-5-5"}
    run_dir = interrupted(tmp_path, monkeypatch, "--b-adviser", "claude:claude-haiku-5-5",
                          "--command-cost", "all", "--a-adviser", "none",
                          b="ollama:qwen3.5:9b")
    before = run_dir.read_manifest()
    assert before["status"] == "aborted" and before["latest_turn"] == 2
    capsys.readouterr()
    built.clear()
    seen = spy_on_run_game(monkeypatch)
    assert main(["resume", "game", "--runs-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    after = run_dir.read_manifest()
    assert after["status"] == "finished" and after["latest_turn"] == 5
    assert after["settings"] == before["settings"]
    assert after["settings"]["adviser_nations"] == [B]
    assert after["settings"]["adviser_paid"] == [B]
    assert after["nations"] == before["nations"]
    assert built[-1] == (B, claude) and built.count((B, claude)) == 1
    assert list(seen[0]["advisers"]) == [B]
    # The adviser appointed on turn 1 is asked on every turn after the resume.
    for turn in (3, 4, 5):
        entry = run_dir.read_turn(turn)["record"]["advisers"][B]
        assert entry["kind"] == "claude" and entry["paper"] == f"Paper of turn {turn}."


def test_resume_of_a_stage_a_run_passes_no_advisers(tmp_path, capsys, monkeypatch):
    run_dir = interrupted(tmp_path, monkeypatch, "--a-adviser", "none", "--b-adviser", "none")
    capsys.readouterr()
    seen = spy_on_run_game(monkeypatch)
    assert main(["resume", "game", "--runs-dir", str(tmp_path), "--quiet"]) == 0
    capsys.readouterr()
    assert list(seen[0]) == ["generals"]
    assert run_dir.read_manifest()["status"] == "finished"
    assert all("advisers" not in record for record in records(run_dir))


def test_resume_refuses_an_adviser_seat_without_an_adviser_spec(tmp_path, capsys, monkeypatch):
    run_dir = interrupted(tmp_path, monkeypatch)
    capsys.readouterr()
    manifest = run_dir.read_manifest()
    del manifest["nations"][1]["adviser"]
    run_dir.write_manifest(manifest)
    assert main(["resume", "game", "--runs-dir", str(tmp_path)]) == 1
    line = one_line_error(capsys)
    assert "cannot be resumed" in line and "adviser" in line and "valmark" in line
    assert run_dir.read_manifest()["latest_turn"] == 2


def test_resume_refuses_an_adviser_spec_it_cannot_build(tmp_path, capsys, monkeypatch):
    run_dir = interrupted(tmp_path, monkeypatch)
    capsys.readouterr()
    manifest = run_dir.read_manifest()
    manifest["nations"][0]["adviser"] = {"kind": "scripted", "strategy": "napoleon"}
    run_dir.write_manifest(manifest)
    assert main(["resume", "game", "--runs-dir", str(tmp_path)]) == 1
    assert "cannot make the adviser scripted:napoleon for ardenia" in one_line_error(capsys)
