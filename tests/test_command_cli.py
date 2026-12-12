"""The command line with generals (docs/contracts.md 17.1): ``--no-command``,
``--a-generals``, ``--b-generals``, ``--command-cost``, the manifest's
``generals`` specs, the 420-second default and ``resume``.

Claude and Ollama specs are played by stand-ins (``cli.make_leader`` is
replaced), so no model, key or server is used; scripted ones are real.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from frontlines import cli
from frontlines.cli import COMMAND_LOCAL_DEADLINE_S, main
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.storage import RunDir

A, B = "ardenia", "valmark"
AGGRESSOR = {"kind": "scripted", "strategy": "aggressor"}
BALANCED = {"kind": "scripted", "strategy": "balanced"}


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
    """Plays a Claude or Ollama spec: holds, as a leader or as a general."""

    def __init__(self, spec: dict):
        self.kind, self.model = spec["kind"], spec["model"]

    def take_turn(self, briefing, deadline_s):
        if briefing.role == "general":
            return LeaderResult(orders={"unit_orders": [], "report": "Holding."})
        return LeaderResult(orders={"unit_orders": [], "builds": [], "commentary": "hold"})


@pytest.fixture
def built(monkeypatch):
    """Every leader object the command line builds, as (nation, spec)."""
    made: list[tuple[str, dict]] = []

    def fake(spec, nation_id, seed):
        made.append((nation_id, dict(spec)))
        if spec.get("kind") in ("claude", "ollama"):
            return Stand(spec)
        return make_leader(spec, nation_id, seed)

    monkeypatch.setattr(cli, "make_leader", fake)
    return made


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

def test_command_is_on_by_default_with_each_sides_own_spec(tmp_path, capsys, built):
    assert main(run_args(tmp_path)) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()
    first = out.splitlines()[0]
    assert ("Ardenia (scripted:aggressor, generals scripted:aggressor, adviser "
            "scripted:aggressor) vs Valmark (scripted:balanced, generals scripted:balanced, "
            "adviser scripted:balanced)") in first
    assert "no command" not in first
    run_dir = RunDir(tmp_path / "game")
    manifest = run_dir.read_manifest()
    settings = manifest["settings"]
    assert settings["command"] is True and settings["command_nations"] == [A, B]
    assert "command_paid" not in settings       # scripted generals are free by default
    assert [(n["leader"], n["generals"]) for n in manifest["nations"]] == [
        (AGGRESSOR, AGGRESSOR), (BALANCED, BALANCED)]
    # Every general's object is built before turn 1: three per staff; then
    # one adviser per side (17.17, the default with a staff).
    assert built == [(A, AGGRESSOR), (B, BALANCED)] + [(A, AGGRESSOR)] * 3 \
        + [(B, BALANCED)] * 3 + [(A, AGGRESSOR), (B, BALANCED)]
    assert manifest["status"] == "finished"
    appointed = 0
    for turn in range(1, manifest["latest_turn"] + 1):
        turn_file = run_dir.read_turn(turn)
        assert set(turn_file["record"]["generals"]) == {A, B}
        appointed += sum(1 for e in turn_file["record"]["events"]
                         if e["type"] == "general_appointed")
        # Scripted leaders and generals give no rejected orders with command on.
        assert turn_file["record"]["rejections"] == {A: [], B: []}
        for entries in turn_file["record"]["generals"].values():
            assert all(entry["rejections"] == [] for entry in entries.values())
    # Scripted leaders with a staff appoint generals (17.11).
    assert appointed > 0
    # The summary names the generals' spec.
    assert ("ardenia  scripted:aggressor  generals scripted:aggressor  "
            "adviser scripted:aggressor  cost") in out


def test_a_side_without_generals(tmp_path, capsys, built):
    assert main(run_args(tmp_path, "--a-generals", "none")) == 0
    out, _ = capsys.readouterr()
    assert ("Ardenia (scripted:aggressor, generals none, adviser none) vs "
            "Valmark (scripted:balanced, generals scripted:balanced, "
            "adviser scripted:balanced)") in out.splitlines()[0]
    manifest = RunDir(tmp_path / "game").read_manifest()
    assert manifest["settings"]["command_nations"] == [B]
    assert "generals" not in manifest["nations"][0]
    assert manifest["nations"][1]["generals"] == BALANCED
    assert built.count((A, AGGRESSOR)) == 1 and built.count((B, BALANCED)) == 5
    last = RunDir(tmp_path / "game").read_turn(manifest["latest_turn"])
    # Only the side with a staff has generals (its scripted leader appoints them).
    assert sorted(last["record"]["generals"]) == [A, B] and last["record"]["generals"][A] == {}
    assert "generals" not in last["state"]["nations"][A]


def test_another_spec_for_the_generals(tmp_path, capsys, built):
    assert main(run_args(tmp_path, "--b-generals", "claude:claude-haiku-5-5@low")) == 0
    out, _ = capsys.readouterr()
    assert ("Valmark (scripted:balanced, generals claude:claude-haiku-5-5@low, "
            "adviser scripted:balanced)") in out
    manifest = RunDir(tmp_path / "game").read_manifest()
    claude = {"kind": "claude", "model": "claude-haiku-5-5", "effort": "low"}
    assert manifest["nations"][1]["generals"] == claude
    # --command-cost claude (the default): Claude generals pay upkeep.
    assert manifest["settings"]["command_paid"] == [B]
    assert built.count((B, claude)) == 3
    # 120 seconds: no generals on a local model.
    assert manifest["settings"]["deadline_s"] == 120.0


@pytest.mark.parametrize("cost, paid", [("all", [A, B]), ("none", None), ("claude", None)])
def test_command_cost(tmp_path, capsys, cost, paid):
    assert main(run_args(tmp_path, "--command-cost", cost, "--quiet")) == 0
    capsys.readouterr()
    settings = RunDir(tmp_path / "game").read_manifest()["settings"]
    assert settings.get("command_paid") == paid


def test_both_sides_none_is_the_game_without_command(tmp_path, capsys):
    assert main(run_args(tmp_path / "none", "--a-generals", "none", "--b-generals", "none",
                         "--command-cost", "all")) == 0
    out, _ = capsys.readouterr()
    assert ("Ardenia (scripted:aggressor, generals none, adviser none) vs "
            "Valmark (scripted:balanced, generals none, adviser none)") in out.splitlines()[0]
    assert main(run_args(tmp_path / "off", "--no-command")) == 0
    out, _ = capsys.readouterr()
    first = out.splitlines()[0]
    assert "Ardenia (scripted:aggressor) vs Valmark (scripted:balanced)" in first
    assert first.endswith("no economy, no command")
    none, off = RunDir(tmp_path / "none" / "game"), RunDir(tmp_path / "off" / "game")
    for run_dir in (none, off):
        manifest = run_dir.read_manifest()
        assert "command" not in manifest["settings"]
        assert all("generals" not in nation for nation in manifest["nations"])
    assert none.catalog_path.read_bytes() == off.catalog_path.read_bytes()
    names = sorted(path.name for path in off.turns_path.iterdir())
    assert sorted(path.name for path in none.turns_path.iterdir()) == names
    for name in names:
        assert (none.turns_path / name).read_bytes() == (off.turns_path / name).read_bytes()
        assert "generals" not in RunDir(off.path).read_turn(int(name[5:9]))["record"]


@pytest.mark.parametrize("flag", ["--a-generals", "--b-generals"])
def test_generals_with_no_command_is_an_error(tmp_path, capsys, flag):
    assert main(run_args(tmp_path, "--no-command", flag, "none")) == 1
    assert "--no-command" in one_line_error(capsys)
    assert not (tmp_path / "game").exists()


def test_a_bad_generals_spec_is_an_error(tmp_path, capsys):
    assert main(run_args(tmp_path, "--a-generals", "general:patton")) == 1
    assert "not a leader spec" in one_line_error(capsys)
    assert main(run_args(tmp_path, "--b-generals", "scripted:napoleon")) == 1
    line = one_line_error(capsys)
    assert line.startswith("error: cannot make the generals scripted:napoleon for valmark")
    assert not (tmp_path / "game").exists()


def test_an_unpriced_claude_general_stops_the_game_before_it_starts(tmp_path, capsys):
    pytest.importorskip("anthropic")
    assert main(run_args(tmp_path, "--a-generals", "claude:claude-no-such-model")) == 1
    line = one_line_error(capsys)
    assert line.startswith("error: cannot make the generals claude:claude-no-such-model "
                           "for ardenia: ")
    assert "no prices for model" in line
    assert not (tmp_path / "game").exists()


def test_a_bad_command_cost_is_a_usage_error(tmp_path, capsys):
    assert main(run_args(tmp_path, "--command-cost", "some")) == 2
    capsys.readouterr()


# ---------------------------------------------------------------------------
# The default deadline
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("extra, a, deadline, note", [
    (("--a-adviser", "none"), "ollama:qwen3.5:9b", 420.0, "(the default with local generals)"),
    (("--a-generals", "scripted:turtle", "--a-adviser", "none"), "ollama:qwen3.5:9b", 300.0,
     "(the default with a local model)"),
    (("--a-generals", "none"), "ollama:qwen3.5:9b", 300.0, "(the default with a local model)"),
    (("--no-command",), "ollama:qwen3.5:9b", 300.0, "(the default with a local model)"),
    (("--b-generals", "ollama:gemma4:e4b@low"), "scripted:turtle", 420.0,
     "(the default with local generals)"),
    (("--deadline", "50"), "ollama:qwen3.5:9b", 50.0, None),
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
        assert f"deadline {deadline:g}s a turn {note}" in first


def test_the_local_generals_deadline_is_420_seconds():
    assert COMMAND_LOCAL_DEADLINE_S == 420.0


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------

def interrupted(tmp_path, monkeypatch, *extra: str) -> RunDir:
    real = cli.run_game

    def stop_after_two(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        def stop(turn):
            on_turn(turn)
            if turn["turn"] == 2:
                raise KeyboardInterrupt
        return real(run_dir, leaders, on_turn=stop, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", stop_after_two)
    assert main(run_args(tmp_path, *extra, turns="5")) == 130
    monkeypatch.setattr(cli, "run_game", real)
    return RunDir(tmp_path / "game")


def test_resume_keeps_the_command_settings_and_builds_the_same_generals(
        tmp_path, capsys, monkeypatch, built):
    claude = {"kind": "claude", "model": "claude-haiku-5-5"}
    run_dir = interrupted(tmp_path, monkeypatch, "--b-generals", "claude:claude-haiku-5-5",
                          "--command-cost", "all")
    before = run_dir.read_manifest()
    capsys.readouterr()
    built.clear()
    seen = []
    real = cli.run_game

    def spy(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        seen.append(command)
        return real(run_dir, leaders, on_turn=on_turn, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", spy)
    assert main(["resume", "game", "--runs-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    after = run_dir.read_manifest()
    assert after["status"] == "finished" and after["latest_turn"] == 5
    assert after["settings"] == before["settings"]
    assert after["settings"]["command_paid"] == [A, B]
    assert after["nations"] == before["nations"]
    assert built == [(A, AGGRESSOR), (B, BALANCED)] + [(A, AGGRESSOR)] * 3 + [(B, claude)] * 3 \
        + [(A, AGGRESSOR), (B, BALANCED)]
    assert sorted(seen[0]["generals"]) == [A, B]
    assert sorted(seen[0]["advisers"]) == [A, B]
    assert all(len(objects) == 3 for objects in seen[0]["generals"].values())
    # The scripted leaders appoint generals; each is played by an object of
    # his nation's spec, built again on resume.
    generals = run_dir.read_turn(5)["record"]["generals"]
    assert sorted(generals) == [A, B]
    assert all(entry["kind"] == "scripted" for entry in generals[A].values())
    assert all(entry["kind"] == "claude" for entry in generals[B].values())


def test_resume_of_a_run_without_command_passes_no_generals(tmp_path, capsys, monkeypatch):
    run_dir = interrupted(tmp_path, monkeypatch, "--no-command")
    capsys.readouterr()
    seen = []
    real = cli.run_game

    def spy(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        seen.append(command)
        return real(run_dir, leaders, on_turn=on_turn, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", spy)
    assert main(["resume", "game", "--runs-dir", str(tmp_path), "--quiet"]) == 0
    capsys.readouterr()
    assert seen == [{}]
    assert run_dir.read_manifest()["status"] == "finished"


def test_resume_refuses_a_staff_without_a_generals_spec(tmp_path, capsys, monkeypatch):
    run_dir = interrupted(tmp_path, monkeypatch)
    capsys.readouterr()
    manifest = run_dir.read_manifest()
    del manifest["nations"][1]["generals"]
    run_dir.write_manifest(manifest)
    assert main(["resume", "game", "--runs-dir", str(tmp_path)]) == 1
    line = one_line_error(capsys)
    assert "cannot be resumed" in line and "valmark" in line
    assert run_dir.read_manifest()["latest_turn"] == 2


def test_resume_refuses_a_generals_spec_it_cannot_build(tmp_path, capsys, monkeypatch):
    run_dir = interrupted(tmp_path, monkeypatch)
    capsys.readouterr()
    manifest = run_dir.read_manifest()
    manifest["nations"][0]["generals"] = {"kind": "scripted", "strategy": "napoleon"}
    run_dir.write_manifest(manifest)
    assert main(["resume", "game", "--runs-dir", str(tmp_path)]) == 1
    assert "cannot make the generals scripted:napoleon for ardenia" in one_line_error(capsys)


def test_help_lists_the_command_flags(capsys):
    assert main(["run", "--help"]) == 0
    out, _ = capsys.readouterr()
    for flag in ("--no-command", "--a-generals", "--b-generals", "--command-cost"):
        assert flag in out
