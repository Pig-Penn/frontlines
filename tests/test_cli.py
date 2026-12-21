"""Tests for frontlines/cli.py and ``python -m frontlines`` (contracts 6.9)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from frontlines import cli
from frontlines.cli import main, parse_leader_spec
from frontlines.leaders.base import make_leader
from frontlines.mapgen import generate_map
from frontlines.model import GameMap, GameState, Settings, load_default_catalog
from frontlines.runner import create_run, run_game
from frontlines.storage import RunDir, read_json

PROJECT = Path(__file__).resolve().parent.parent
A, B = "ardenia", "valmark"


def run_args(runs: Path, *extra: str, seed: int = 3, a: str = "aggressor",
             b: str = "balanced") -> list[str]:
    return ["run", "--seed", str(seed), "--a", f"scripted:{a}", "--b", f"scripted:{b}",
            "--regions", "10", "--turns", "6", "--runs-dir", str(runs), "--flat", "--no-economy",
            *extra]


def one_line_error(capsys) -> str:
    out, err = capsys.readouterr()
    assert "Traceback" not in err and "Traceback" not in out
    lines = err.strip().splitlines()
    assert len(lines) == 1, err
    assert lines[0].startswith("error: ")
    return lines[0]


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

def test_run_plays_a_scripted_game_and_reports_it(tmp_path, capsys):
    runs = tmp_path / "runs"
    assert main(run_args(runs)) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert out.isascii()

    run_dir = RunDir(runs / "seed3-aggressor-vs-balanced")
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "finished"
    assert manifest["run_id"] == "seed3-aggressor-vs-balanced"
    # Fog of war is on unless --no-fog is given (contracts 6.9, phase 2), and
    # memory unless --no-memory is given (contracts 8.3, phase 3). (The
    # economy is off here: run_args passes --no-economy.) Command is on unless
    # --no-command is given, with each side's generals on its leader's spec
    # (contracts 17.1), and so is each side's adviser seat (17.17).
    assert manifest["settings"] == Settings(seed=3, max_turns=6, fog=True, memory=True,
                                            command=True, command_nations=(A, B),
                                            adviser_nations=(A, B), collapse=True,
                                            peace=True).to_dict()
    # --a leads the map's first nation, --b the second.
    game_map = run_dir.load_map()
    assert game_map.to_dict() == generate_map(3, 10).to_dict()
    assert [(n["id"], n["leader"]) for n in manifest["nations"]] == [
        (game_map.nations[0].id, {"kind": "scripted", "strategy": "aggressor"}),
        (game_map.nations[1].id, {"kind": "scripted", "strategy": "balanced"})]
    assert read_json(run_dir.catalog_path) == load_default_catalog().for_settings(
        Settings(seed=3, economy=False, command=True, command_nations=(A, B),
                 adviser_nations=(A, B), collapse=True, peace=True)).to_dict()

    lines = out.splitlines()
    turn_lines = [line for line in lines if line.startswith("turn ")]
    latest = manifest["latest_turn"]
    assert len(turn_lines) == latest
    last = run_dir.read_turn(latest)
    for word in (last["date"], "regions", "units", "battles", "captures", "cost $0.0000",
                 A, B):
        assert word in turn_lines[-1]
    held = sum(1 for region in last["state"]["regions"].values() if region["owner"] == A)
    assert f"{A} {held:>2} regions" in turn_lines[-1]
    assert all(len(line) < 120 for line in turn_lines)

    summary = "\n".join(lines[len(lines) - 9:])
    assert "Outcome: " in summary
    assert f"Turns played: {latest}" in summary
    assert "scripted:aggressor" in summary and "scripted:balanced" in summary
    assert "tokens in 0 out 0" in summary and "Total cost: $0.0000" in summary
    assert str(run_dir.path) in summary
    assert "python -m frontlines view --runs-dir" in summary


def test_run_default_id_gets_a_number_when_taken(tmp_path, capsys):
    runs = tmp_path / "runs"
    for _ in range(3):
        assert main(run_args(runs, "--quiet")) == 0
    assert sorted(path.name for path in runs.iterdir()) == [
        "seed3-aggressor-vs-balanced", "seed3-aggressor-vs-balanced-2",
        "seed3-aggressor-vs-balanced-3"]
    # The same game each time: identical turn files.
    first, third = runs / "seed3-aggressor-vs-balanced", runs / "seed3-aggressor-vs-balanced-3"
    for path in sorted((first / "turns").iterdir()):
        assert path.read_bytes() == (third / "turns" / path.name).read_bytes()
    capsys.readouterr()


def test_run_quiet_prints_only_the_summary(tmp_path, capsys):
    assert main(run_args(tmp_path, "--quiet", "--run-id", "hush")) == 0
    out, _ = capsys.readouterr()
    assert not [line for line in out.splitlines() if line.startswith("turn ")]
    assert "Outcome: " in out and "Turns played: " in out
    assert RunDir(tmp_path / "hush").read_manifest()["status"] == "finished"


def test_run_takes_settings_from_the_flags(tmp_path, capsys):
    assert main(run_args(tmp_path, "--quiet", "--run-id", "tuned", "--deadline", "45",
                         "--unit-cap", "17", "--max-cost", "2.5", a="turtle", b="turtle")) == 0
    manifest = RunDir(tmp_path / "tuned").read_manifest()
    assert manifest["settings"]["deadline_s"] == 45.0
    assert manifest["settings"]["unit_cap"] == 17
    assert manifest["settings"]["max_turns"] == 6
    assert manifest["latest_turn"] == 6 and manifest["outcome"]["type"] == "era_end"
    out, _ = capsys.readouterr()
    assert "draw" in out


def test_run_on_a_map_file_with_names_the_console_cannot_show(tmp_path, capsys):
    data = generate_map(8, 9).to_dict()
    data["name"] = "Krähenfeld — 東"
    data["nations"][0]["name"] = "Årdenia"
    for region in data["regions"]:
        region["name"] = region["name"] + "ø"
    map_file = tmp_path / "hand.json"
    map_file.write_text(json.dumps(data), encoding="utf-8")

    assert main(["run", "--seed", "4", "--a", "scripted:balanced", "--b", "scripted:turtle",
                 "--map", str(map_file), "--turns", "4", "--runs-dir", str(tmp_path / "runs"),
                 "--run-id", "hand-map", "--no-economy"]) == 0
    out, err = capsys.readouterr()
    assert out.isascii() and err == ""
    assert "\\xc5rdenia" in out
    run_dir = RunDir(tmp_path / "runs" / "hand-map")
    assert run_dir.load_map().to_dict() == GameMap.from_dict(data).to_dict()
    assert len(run_dir.load_map().regions) == 9          # --regions is not used with --map
    assert run_dir.read_manifest()["settings"]["seed"] == 4


def test_parse_leader_spec():
    assert parse_leader_spec("scripted:turtle") == {"kind": "scripted", "strategy": "turtle"}
    assert parse_leader_spec("claude:claude-haiku-5-5") == {
        "kind": "claude", "model": "claude-haiku-5-5"}
    # Only the first colon separates the kind from the rest.
    assert parse_leader_spec("claude:vendor:model:v2") == {
        "kind": "claude", "model": "vendor:model:v2"}
    for bad in ("turtle", "scripted:", ":turtle", "robot:x", ""):
        with pytest.raises(cli.CliError):
            parse_leader_spec(bad)


def test_parse_leader_spec_with_effort():
    assert parse_leader_spec("claude:claude-haiku-5-5@low") == {
        "kind": "claude", "model": "claude-haiku-5-5", "effort": "low"}
    assert parse_leader_spec(" claude : claude-opus-5-5 @ xhigh ") == {
        "kind": "claude", "model": "claude-opus-5-5", "effort": "xhigh"}
    # The last @ separates; no effort means no "effort" key at all, because
    # make_leader passes on any key that is there.
    assert parse_leader_spec("claude:vendor@model@max") == {
        "kind": "claude", "model": "vendor@model", "effort": "max"}
    assert "effort" not in parse_leader_spec("claude:claude-haiku-5-5")
    for bad in ("claude:claude-haiku-5-5@", "claude:@low", "claude:@", "claude: @ "):
        with pytest.raises(cli.CliError, match="not a leader spec"):
            parse_leader_spec(bad)
    # A scripted strategy has no effort: the @ stays in the name and is refused later.
    assert parse_leader_spec("scripted:turtle@low") == {
        "kind": "scripted", "strategy": "turtle@low"}

    low = {"kind": "claude", "model": "claude-haiku-5-5", "effort": "low"}
    assert cli._spec_text(low) == "claude:claude-haiku-5-5@low"
    assert cli._spec_text({"kind": "claude", "model": "claude-haiku-5-5"}) == \
        "claude:claude-haiku-5-5"
    assert cli._spec_text(parse_leader_spec(cli._spec_text(low))) == cli._spec_text(low)
    assert next(cli._default_run_ids(7, low, {"kind": "scripted", "strategy": "turtle"})) == \
        "seed7-claude-haiku-5-5-low-vs-turtle"


def test_parse_leader_spec_for_local_models():
    # Model names hold colons: only the first one separates the kind.
    assert parse_leader_spec("ollama:qwen3.5:9b") == {"kind": "ollama", "model": "qwen3.5:9b"}
    assert parse_leader_spec("ollama:gemma4") == {"kind": "ollama", "model": "gemma4"}
    assert parse_leader_spec(" ollama : qwen3.8:27b @ high ") == {
        "kind": "ollama", "model": "qwen3.8:27b", "think": "high"}
    for word, think in (("off", False), ("on", True), ("low", "low"), ("medium", "medium"),
                        ("high", "high"), ("max", "max")):
        spec = parse_leader_spec(f"ollama:qwen3.5:9b@{word}")
        assert spec == {"kind": "ollama", "model": "qwen3.5:9b", "think": think}
        assert cli._spec_text(spec) == f"ollama:qwen3.5:9b@{word}"
        assert parse_leader_spec(cli._spec_text(spec)) == spec
    assert "think" not in parse_leader_spec("ollama:qwen3.5:9b")
    assert cli._spec_text({"kind": "ollama", "model": "qwen3.5:9b"}) == "ollama:qwen3.5:9b"
    for bad in ("ollama:", "ollama:@low", "ollama:qwen3.5:9b@", "ollama: @ "):
        with pytest.raises(cli.CliError, match="not a leader spec"):
            parse_leader_spec(bad)
    with pytest.raises(cli.CliError, match="unknown think setting 'xhigh'"):
        parse_leader_spec("ollama:qwen3.5:9b@xhigh")
    # The Claude forms are unchanged, colons and all.
    assert parse_leader_spec("claude:vendor:model:v2@high") == {
        "kind": "claude", "model": "vendor:model:v2", "effort": "high"}
    assert parse_leader_spec("scripted:balanced") == {"kind": "scripted", "strategy": "balanced"}


def test_default_run_ids_for_local_models():
    balanced = {"kind": "scripted", "strategy": "balanced"}
    ids = cli._default_run_ids(42, {"kind": "ollama", "model": "qwen3.5:9b"}, balanced)
    assert next(ids) == "seed42-qwen3.5-9b-vs-balanced"
    assert next(ids) == "seed42-qwen3.5-9b-vs-balanced-2"
    think = parse_leader_spec("ollama:qwen3.8:27b@low")
    both = next(cli._default_run_ids(1, think, {"kind": "ollama", "model": "gemma4:e4b"}))
    assert both == "seed1-qwen3.8-27b-think-low-vs-gemma4-e4b"
    off = next(cli._default_run_ids(1, parse_leader_spec("ollama:gemma4:12b@off"), balanced))
    assert off == "seed1-gemma4-12b-think-off-vs-balanced"
    for run_id in ("seed42-qwen3.5-9b-vs-balanced", both, off):
        cli._check_run_id(run_id)
        assert ":" not in run_id


def test_default_run_ids_are_names_the_viewer_lists():
    ids = cli._default_run_ids(42, {"kind": "claude", "model": "vendor/model:v2 beta"},
                               {"kind": "scripted", "strategy": "turtle"})
    assert next(ids) == "seed42-vendor-model-v2-beta-vs-turtle"
    assert next(ids) == "seed42-vendor-model-v2-beta-vs-turtle-2"
    for run_id in ("seed42-vendor-model-v2-beta-vs-turtle", "seed-7-a-vs-b", "demo.1_x"):
        cli._check_run_id(run_id)


# ---------------------------------------------------------------------------
# run: mistakes give one line and a non-zero exit
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("extra, expected", [
    (["--a", "scripted:berserker"], "berserker"),
    (["--b", "scripted"], "not a leader spec"),
    (["--a", "robot:hal"], "not a leader spec"),
    (["--turns", "0"], "--turns"),
    (["--deadline", "0"], "--deadline"),
    (["--deadline", "nan"], "--deadline"),
    (["--unit-cap", "-1"], "--unit-cap"),
    (["--max-cost", "-0.5"], "--max-cost"),
    (["--max-cost", "inf"], "--max-cost"),
    (["--max-cost", "nan"], "--max-cost"),
    (["--regions", "3"], "regions"),
    (["--run-id", "../escape"], "run id"),
    (["--run-id", "has space"], "run id"),
    (["--run-id", ".hidden"], "run id"),
])
def test_run_bad_arguments(tmp_path, capsys, extra, expected):
    runs = tmp_path / "runs"
    assert main(run_args(runs, *extra)) == 1
    assert expected in one_line_error(capsys)
    assert not runs.exists()                      # nothing was created


def test_run_refuses_a_run_id_that_exists(tmp_path, capsys):
    assert main(run_args(tmp_path, "--quiet", "--run-id", "mine")) == 0
    before = (tmp_path / "mine" / "run.json").read_bytes()
    capsys.readouterr()
    assert main(run_args(tmp_path, "--quiet", "--run-id", "mine", seed=9)) == 1
    assert "already exists" in one_line_error(capsys)
    assert (tmp_path / "mine" / "run.json").read_bytes() == before


def test_run_with_a_missing_or_invalid_map(tmp_path, capsys):
    runs = tmp_path / "runs"

    def attempt(map_file: Path) -> str:
        code = main(["run", "--seed", "1", "--a", "scripted:turtle", "--b", "scripted:turtle",
                     "--map", str(map_file), "--runs-dir", str(runs)])
        assert code == 1
        return one_line_error(capsys)

    assert "not found" in attempt(tmp_path / "nowhere.json")

    garbage = tmp_path / "garbage.json"
    garbage.write_text("{not json", encoding="utf-8")
    assert "not valid JSON" in attempt(garbage)

    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"format": "something.else", "version": 1}), encoding="utf-8")
    assert "invalid map" in attempt(wrong)

    data = generate_map(8, 9).to_dict()
    data["regions"][0]["neighbors"] = data["regions"][0]["neighbors"][1:]
    lopsided = tmp_path / "lopsided.json"
    lopsided.write_text(json.dumps(data), encoding="utf-8")
    assert "not symmetric" in attempt(lopsided)

    data = generate_map(8, 9).to_dict()
    data["regions"][0]["terrain"] = "swamp"
    swamp = tmp_path / "swamp.json"
    swamp.write_text(json.dumps(data), encoding="utf-8")
    assert "swamp" in attempt(swamp)

    assert "cannot read" in attempt(tmp_path)        # a directory, not a file
    assert not runs.exists()


def test_usage_errors_return_2_without_raising(capsys):
    assert main(["run", "--a", "scripted:turtle", "--b", "scripted:turtle"]) == 2   # no --seed
    assert main(["run", "--seed", "x", "--a", "scripted:turtle", "--b", "scripted:turtle"]) == 2
    assert main(["conquer"]) == 2
    assert main([]) == 2
    _, err = capsys.readouterr()
    assert "Traceback" not in err and "usage:" in err
    assert main(["--help"]) == 0
    out, _ = capsys.readouterr()
    assert "run" in out and "resume" in out and "mapgen" in out and "view" in out
    assert out.isascii()


def test_a_leader_that_cannot_be_built_is_a_one_line_error(tmp_path, capsys, monkeypatch):
    def broken(spec, nation_id, seed):
        raise ImportError("No module named 'anthropic'")

    monkeypatch.setattr(cli, "make_leader", broken)
    assert main(run_args(tmp_path / "runs")) == 1
    assert "anthropic" in one_line_error(capsys)
    assert not (tmp_path / "runs").exists()


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------

def interrupted_run(runs: Path, run_id: str = "paused", fog: bool = False) -> RunDir:
    game_map = generate_map(3, 10)
    specs = {A: {"kind": "scripted", "strategy": "balanced"},
             B: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(runs, run_id, game_map, load_default_catalog(),
                         Settings(seed=3, max_turns=12, fog=fog), specs)

    def stop(turn):
        if turn["turn"] == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {n: make_leader(s, n, 3) for n, s in specs.items()}, on_turn=stop)
    assert run_dir.read_manifest()["status"] == "aborted"
    return run_dir


def test_resume_continues_an_aborted_run(tmp_path, capsys):
    run_dir = interrupted_run(tmp_path)
    assert main(["resume", "paused", "--runs-dir", str(tmp_path)]) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "finished" and manifest["latest_turn"] > 2
    turn_lines = [line for line in out.splitlines() if line.startswith("turn ")]
    assert len(turn_lines) == manifest["latest_turn"] - 2
    assert turn_lines[0].startswith("turn   3 ")
    assert "Resuming run paused after turn 2" in out and "Outcome: " in out
    assert GameState.from_dict(run_dir.read_turn(manifest["latest_turn"])["state"]).status \
        == "finished"

    # A finished run: nothing to do, and it says so.
    before = run_dir.manifest_path.read_bytes()
    assert main(["resume", "paused", "--runs-dir", str(tmp_path), "--quiet"]) == 0
    out, _ = capsys.readouterr()
    assert "already finished" in out and "Outcome: " in out
    assert run_dir.manifest_path.read_bytes() == before


def test_resume_mistakes(tmp_path, capsys):
    assert main(["resume", "ghost", "--runs-dir", str(tmp_path)]) == 1
    assert "no run 'ghost'" in one_line_error(capsys)
    assert main(["resume", "..", "--runs-dir", str(tmp_path)]) == 1
    assert "run id" in one_line_error(capsys)

    for bad in ("inf", "nan", "-1"):
        assert main(["resume", "ghost", "--runs-dir", str(tmp_path), "--max-cost", bad]) == 1
        assert "--max-cost" in one_line_error(capsys)

    run_dir = interrupted_run(tmp_path, "damaged")
    run_dir.turn_path(2).unlink()
    assert main(["resume", "damaged", "--runs-dir", str(tmp_path)]) == 1
    assert "cannot be read" in one_line_error(capsys)

    run_dir = interrupted_run(tmp_path, "strange")
    manifest = run_dir.read_manifest()
    manifest["nations"][0]["leader"] = {"kind": "scripted", "strategy": "berserker"}
    run_dir.write_manifest(manifest)
    assert main(["resume", "strange", "--runs-dir", str(tmp_path)]) == 1
    assert "berserker" in one_line_error(capsys)
    assert run_dir.read_manifest()["latest_turn"] == 2


def test_ctrl_c_during_a_game_marks_it_aborted_and_exits_130(tmp_path, capsys, monkeypatch):
    real = cli.run_game

    def interrupted(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        def stop(turn):
            on_turn(turn)
            if turn["turn"] == 2:
                raise KeyboardInterrupt
        return real(run_dir, leaders, on_turn=stop, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", interrupted)
    assert main(run_args(tmp_path, "--run-id", "stopped", a="turtle", b="turtle")) == 130
    out, err = capsys.readouterr()
    assert "Traceback" not in err and "Interrupted" in err
    manifest = RunDir(tmp_path / "stopped").read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 2
    assert "aborted after turn 2" in out
    assert "python -m frontlines resume stopped --runs-dir" in out


# ---------------------------------------------------------------------------
# mapgen and view
# ---------------------------------------------------------------------------

def test_mapgen_writes_a_playable_map(tmp_path, capsys):
    out_file = tmp_path / "maps" / "m.json"
    assert main(["mapgen", "--seed", "21", "--regions", "12", "--out", str(out_file),
                 "--flat", "--no-economy"]) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii() and "12 regions" in out
    game_map = GameMap.from_dict(read_json(out_file))
    game_map.validate()
    assert game_map.to_dict() == generate_map(21, 12).to_dict()
    assert b"\r" not in out_file.read_bytes()

    # The default size, and the file works with run --map.
    default = tmp_path / "default.json"
    assert main(["mapgen", "--seed", "21", "--out", str(default), "--flat"]) == 0
    assert len(read_json(default)["regions"]) == 30
    assert main(["run", "--seed", "1", "--a", "scripted:turtle", "--b", "scripted:turtle",
                 "--map", str(out_file), "--turns", "2", "--runs-dir", str(tmp_path / "runs"),
                 "--quiet", "--no-economy"]) == 0
    capsys.readouterr()


def test_mapgen_mistakes(tmp_path, capsys):
    assert main(["mapgen", "--seed", "1", "--regions", "500", "--out", str(tmp_path / "x"),
                 "--flat"]) == 1
    assert "regions" in one_line_error(capsys)
    assert not (tmp_path / "x").exists()
    assert main(["mapgen", "--seed", "1"]) == 2
    capsys.readouterr()


def test_view_calls_the_server(tmp_path, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr("frontlines.server.serve",
                        lambda runs_root, port=8765, viewer_root=None: calls.append(
                            (runs_root, port)))
    assert main(["view", "--port", "9123", "--runs-dir", str(tmp_path)]) == 0
    assert main(["view"]) == 0
    assert calls == [(tmp_path, 9123), (Path("runs"), 8765)]

    def busy(runs_root, port=8765, viewer_root=None):
        raise OSError(10048, "address already in use")

    monkeypatch.setattr("frontlines.server.serve", busy)
    assert main(["view", "--port", "9123"]) == 1
    assert "9123" in one_line_error(capsys)


def test_python_dash_m_frontlines(tmp_path):
    """The module entry point, in a real interpreter."""
    done = subprocess.run(
        [sys.executable, "-m", "frontlines", "run", "--seed", "3", "--a", "scripted:aggressor",
         "--b", "scripted:balanced", "--regions", "10", "--turns", "5", "--flat",
         "--no-economy", "--runs-dir", str(tmp_path / "runs")],
        cwd=PROJECT, capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    out = done.stdout.decode("ascii")                 # ASCII or this raises
    assert "Outcome: " in out
    assert (tmp_path / "runs" / "seed3-aggressor-vs-balanced" / "run.json").is_file()

    bad = subprocess.run(
        [sys.executable, "-m", "frontlines", "run", "--seed", "3", "--a", "scripted:nobody",
         "--b", "scripted:balanced", "--runs-dir", str(tmp_path / "runs2")],
        cwd=PROJECT, capture_output=True, timeout=120)
    assert bad.returncode == 1
    err = bad.stderr.decode("ascii").strip()
    assert err.startswith("error: ") and "Traceback" not in err and len(err.splitlines()) == 1


# ---------------------------------------------------------------------------
# Claude specs, cost limits and stops (with stand-in leaders: no network)
# ---------------------------------------------------------------------------

class Paid:
    """Holds every turn and reports made-up spend, like a model would."""

    kind = "claude"

    def __init__(self, spec, cost=0.01, fail=False):
        self.model = spec.get("model")
        self.cost = cost
        self.fail = fail

    def take_turn(self, briefing, deadline_s):
        from frontlines.leaders.base import LeaderResult
        if self.fail:
            raise ConnectionError("no route to the model")
        return LeaderResult(
            orders={"unit_orders": [], "builds": [], "commentary": "holding"},
            cost_usd=self.cost, latency_s=1.0,
            usage={"input_tokens": 100, "output_tokens": 10,
                   "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 30})


def stand_ins(monkeypatch, **options):
    """Claude specs build ``Paid`` leaders; scripted ones are built as usual."""
    built = []

    def fake(spec, nation_id, seed):
        if spec.get("kind") != "claude":
            return make_leader(spec, nation_id, seed)
        built.append((nation_id, dict(spec)))
        return Paid(spec, **options)

    monkeypatch.setattr(cli, "make_leader", fake)
    return built


def claude_args(runs: Path, *extra: str, a="claude:claude-haiku-5-5@low",
                b="claude:claude-haiku-5-5", turns="8") -> list[str]:
    return ["run", "--seed", "3", "--a", a, "--b", b, "--regions", "10", "--turns", turns,
            "--runs-dir", str(runs), "--flat", "--no-economy", *extra]


def test_effort_goes_into_the_manifest_and_is_shown(tmp_path, capsys, monkeypatch):
    built = stand_ins(monkeypatch)
    assert main(claude_args(tmp_path, "--no-command", turns="3")) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()

    run_dir = RunDir(tmp_path / "seed3-claude-haiku-5-5-low-vs-claude-haiku-5-5")
    manifest = run_dir.read_manifest()
    assert [n["leader"] for n in manifest["nations"]] == [
        {"kind": "claude", "model": "claude-haiku-5-5", "effort": "low"},
        {"kind": "claude", "model": "claude-haiku-5-5"}]
    assert built == [(A, manifest["nations"][0]["leader"]), (B, manifest["nations"][1]["leader"])]

    lines = out.splitlines()
    assert "Ardenia (claude:claude-haiku-5-5@low) vs Valmark (claude:claude-haiku-5-5)" in lines[0]
    turn_lines = [line for line in lines if line.startswith("turn ")]
    assert len(turn_lines) == 3
    for line in turn_lines:
        assert f"| {A}@low " in line          # the effort, where one was set
        assert f"| {B} " in line and f"{B}@" not in line
    assert "cost $0.0200" in turn_lines[0] and "cost $0.0600" in turn_lines[2]
    summary = "\n".join(lines[len(turn_lines) + 1:])
    assert f"{A}  claude:claude-haiku-5-5@low  cost $0.0300" in summary
    assert f"{B}  claude:claude-haiku-5-5  cost $0.0300" in summary
    # Uncached input, output, then the cache counts (shown because they are not zero).
    assert "tokens in 300 out 30 cache-read 6000 cache-write 90" in summary
    assert manifest["totals"]["by_nation"][A] == {
        "cost_usd": pytest.approx(0.03), "input_tokens": 300, "output_tokens": 30,
        "cache_read_input_tokens": 6000, "cache_creation_input_tokens": 90}

    # Resuming rebuilds the leaders from the manifest, effort included.
    built.clear()
    assert main(["resume", run_dir.path.name, "--runs-dir", str(tmp_path)]) == 0
    assert "already finished" in capsys.readouterr()[0]


def test_scripted_summary_has_no_cache_counts(tmp_path, capsys):
    assert main(run_args(tmp_path, "--quiet")) == 0
    out, _ = capsys.readouterr()
    assert "tokens in 0 out 0  final:" in out and "cache-" not in out and "@" not in out


def test_claude_spec_mistakes_are_one_line_errors(tmp_path, capsys):
    pytest.importorskip("anthropic")
    runs = tmp_path / "runs"
    assert main(claude_args(runs, a="claude:claude-haiku-5-5@extreme")) == 1
    assert "unknown effort 'extreme'" in one_line_error(capsys)
    # A model with no prices cannot be capped, so it cannot play.
    assert main(claude_args(runs, a="claude:claude-unpriced-1@low")) == 1
    error = one_line_error(capsys)
    assert "claude-unpriced-1" in error and "frontlines/data/prices.json" in error
    assert main(claude_args(runs, a="claude:claude-haiku-5-5@")) == 1
    assert "not a leader spec" in one_line_error(capsys)
    assert not runs.exists()


def test_the_cost_limit_stops_the_run_and_is_remembered(tmp_path, capsys, monkeypatch):
    stand_ins(monkeypatch)                           # 0.02 a turn in all
    assert main(claude_args(tmp_path, "--run-id", "capped", "--max-cost", "0.05")) == 0
    out, _ = capsys.readouterr()
    run_dir = RunDir(tmp_path / "capped")
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 3
    assert manifest["max_cost_usd"] == 0.05
    assert "cost limit $0.0500" in out.splitlines()[0]
    assert "Outcome: aborted after turn 3" in out
    assert "Reason: total cost $0.0600 is over the limit of $0.0500" in out
    assert "Total cost: $0.0600 (limit $0.0500)" in out
    resume = f"python -m frontlines resume capped --runs-dir {tmp_path}"
    assert f"Resume with a higher cost limit, for example: {resume} --max-cost 0.11" in out

    # Resumed with no --max-cost: the stored limit still holds, so nothing is played.
    assert main(["resume", "capped", "--runs-dir", str(tmp_path)]) == 0
    out, _ = capsys.readouterr()
    assert "cost limit $0.0500 kept from before" in out
    assert not [line for line in out.splitlines() if line.startswith("turn ")]
    assert "Reason: total cost $0.0600 is over the limit of $0.0500" in out
    assert run_dir.read_manifest()["latest_turn"] == 3

    # The printed example works: a new limit, kept in the manifest in its turn.
    assert main(["resume", "capped", "--runs-dir", str(tmp_path), "--max-cost", "0.11"]) == 0
    out, _ = capsys.readouterr()
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 6
    assert manifest["max_cost_usd"] == 0.11
    assert "cost limit $0.1100)" in out and "kept from before" not in out
    assert "Reason: total cost $0.1200 is over the limit of $0.1100" in out

    assert main(["resume", "capped", "--runs-dir", str(tmp_path), "--max-cost", "5"]) == 0
    capsys.readouterr()
    manifest = run_dir.read_manifest()
    assert manifest["status"] == "finished" and manifest["max_cost_usd"] == 5.0
    assert manifest["abort_reason"] is None


def test_an_interrupted_run_keeps_its_cost_limit(tmp_path, capsys, monkeypatch):
    stand_ins(monkeypatch)
    real = cli.run_game

    def interrupted(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        def stop(turn):
            on_turn(turn)
            if turn["turn"] == 2:
                raise KeyboardInterrupt
        return real(run_dir, leaders, on_turn=stop, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", interrupted)
    assert main(claude_args(tmp_path, "--run-id", "paused", "--max-cost", "1.5")) == 130
    out, _ = capsys.readouterr()
    assert "Reason: interrupted after turn 2" in out
    assert (f"Resume (keeps the cost limit of $1.5000): python -m frontlines resume paused "
            f"--runs-dir {tmp_path}") in out

    monkeypatch.setattr(cli, "run_game", real)
    limits = []

    def spy(run_dir, leaders, on_turn=None, max_cost_usd=None, **command):
        limits.append(max_cost_usd)
        return real(run_dir, leaders, on_turn=on_turn, max_cost_usd=max_cost_usd, **command)

    monkeypatch.setattr(cli, "run_game", spy)
    assert main(["resume", "paused", "--runs-dir", str(tmp_path), "--quiet"]) == 0
    assert limits == [1.5]
    manifest = RunDir(tmp_path / "paused").read_manifest()
    assert manifest["status"] == "finished" and manifest["max_cost_usd"] == 1.5
    capsys.readouterr()


def test_a_run_with_no_limit_resumes_with_none(tmp_path, capsys, monkeypatch):
    interrupted_run(tmp_path)
    limits = []
    real = cli.run_game
    monkeypatch.setattr(cli, "run_game", lambda run_dir, leaders, on_turn=None,
                        max_cost_usd=None, **command: (
                            limits.append(max_cost_usd),
                            real(run_dir, leaders, on_turn, max_cost_usd, **command))[1])
    assert main(["resume", "paused", "--runs-dir", str(tmp_path)]) == 0
    assert limits == [None]
    out, _ = capsys.readouterr()
    assert "cost limit" not in out


def test_a_leader_that_keeps_failing_stops_the_run_with_the_reason(tmp_path, capsys,
                                                                    monkeypatch):
    stand_ins(monkeypatch, fail=True)
    assert main(claude_args(tmp_path, "--run-id", "broken", b="scripted:turtle")) == 1
    out, err = capsys.readouterr()
    assert "Traceback" not in out + err
    manifest = RunDir(tmp_path / "broken").read_manifest()
    assert manifest["status"] == "aborted" and manifest["latest_turn"] == 3
    turn_lines = [line for line in out.splitlines() if line.startswith("turn ")]
    assert len(turn_lines) == 3
    assert "missed: ardenia (error: ConnectionError: no route to the model)" in turn_lines[0]
    assert "Outcome: aborted after turn 3" in out
    assert ("Reason: ardenia's leader failed 3 turns in a row; the last reason was: "
            "error: ConnectionError: no route to the model") in out
    assert f"Resume: python -m frontlines resume broken --runs-dir {tmp_path}" in out


# ---------------------------------------------------------------------------
# Local (ollama) leaders, with stand-ins: no Ollama needed
# ---------------------------------------------------------------------------

class Local:
    """Holds every turn after a while, like a local model; costs nothing."""

    kind = "ollama"

    def __init__(self, spec):
        self.model = spec.get("model")

    def take_turn(self, briefing, deadline_s):
        from frontlines.leaders.base import LeaderResult
        return LeaderResult(orders={"unit_orders": [], "builds": [], "commentary": "waiting"},
                            latency_s=21.25, usage={"input_tokens": 3900, "output_tokens": 200})


def local_stand_ins(monkeypatch):
    built = []

    def fake(spec, nation_id, seed):
        if spec.get("kind") != "ollama":
            return make_leader(spec, nation_id, seed)
        built.append((nation_id, dict(spec)))
        return Local(spec)

    monkeypatch.setattr(cli, "make_leader", fake)
    return built


def test_a_local_leader_gets_a_longer_default_deadline(tmp_path, capsys, monkeypatch):
    built = local_stand_ins(monkeypatch)
    # Without generals: local generals get 420 seconds (tests/test_command_cli.py).
    assert main(claude_args(tmp_path, "--no-command", a="ollama:qwen3.5:9b@low",
                            b="scripted:turtle", turns="3")) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()
    run_dir = RunDir(tmp_path / "seed3-qwen3.5-9b-think-low-vs-turtle")
    manifest = run_dir.read_manifest()
    assert manifest["settings"]["deadline_s"] == 300.0
    assert manifest["nations"][0]["leader"] == {"kind": "ollama", "model": "qwen3.5:9b",
                                                "think": "low"}
    assert built == [(A, manifest["nations"][0]["leader"])]

    lines = out.splitlines()
    assert lines[0].startswith("Run seed3-qwen3.5-9b-think-low-vs-turtle: Ardenia "
                               "(ollama:qwen3.5:9b@low) vs Valmark (scripted:turtle)")
    assert lines[0].endswith(", deadline 300s a turn (the default with a local model)")
    turn_lines = [line for line in lines if line.startswith("turn ")]
    assert len(turn_lines) == 3
    for line in turn_lines:
        assert f"| {A}@low " in line and "| time ardenia 21.2s" in line and "valmark 0" not in line
        assert "cost $0.0000" in line
    assert f"{A}  ollama:qwen3.5:9b@low  cost $0.0000  tokens in 11700 out 600" in out


def test_a_given_deadline_wins_and_scripted_games_keep_120(tmp_path, capsys, monkeypatch):
    local_stand_ins(monkeypatch)
    assert main(claude_args(tmp_path, "--deadline", "45", "--run-id", "given", "--quiet",
                            a="ollama:qwen3.5:9b", b="ollama:gemma4:e4b", turns="1")) == 0
    assert RunDir(tmp_path / "given").read_manifest()["settings"]["deadline_s"] == 45.0
    assert main(claude_args(tmp_path, "--deadline", "45", "--run-id", "given2",
                            a="ollama:qwen3.5:9b", b="ollama:gemma4:e4b", turns="1")) == 0
    out, _ = capsys.readouterr()
    assert "deadline" not in out.splitlines()[0]   # only the default is announced
    assert main(run_args(tmp_path, "--run-id", "plain")) == 0
    assert RunDir(tmp_path / "plain").read_manifest()["settings"]["deadline_s"] == 120.0
    assert "deadline" not in capsys.readouterr()[0].splitlines()[0]
    for bad in ("0", "nan", "-5"):
        assert main(claude_args(tmp_path / "x", "--deadline", bad,
                                a="ollama:qwen3.5:9b", b="scripted:turtle")) == 1
        assert "--deadline" in one_line_error(capsys)


def test_ollama_spec_mistakes_are_one_line_errors(tmp_path, capsys):
    runs = tmp_path / "runs"
    assert main(claude_args(runs, a="ollama:qwen3.5:9b@ultra", b="scripted:turtle")) == 1
    assert "unknown think setting 'ultra'" in one_line_error(capsys)
    assert main(claude_args(runs, a="ollama:", b="scripted:turtle")) == 1
    assert "not a leader spec" in one_line_error(capsys)
    assert not runs.exists()


def test_ollama_not_running_is_a_one_line_error(tmp_path, capsys, monkeypatch):
    import socket as socket_module
    with socket_module.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    real = make_leader
    monkeypatch.setattr(cli, "make_leader", lambda spec, nation_id, seed: real(
        dict(spec, host=f"http://127.0.0.1:{port}"), nation_id, seed))
    runs = tmp_path / "runs"
    assert main(claude_args(runs, a="ollama:qwen3.5:9b", b="scripted:turtle")) == 1
    error = one_line_error(capsys)
    assert "cannot make the leader ollama:qwen3.5:9b for ardenia" in error
    assert "Ollama is not running" in error and "ollama serve" in error
    assert not runs.exists()


# ---------------------------------------------------------------------------
# Small things
# ---------------------------------------------------------------------------

def test_one_region_is_not_regions(tmp_path, capsys):
    assert cli._count(1, "region") == "1 region" and cli._count(0, "unit") == "0 units"
    assert cli._count(12, "region") == "12 regions"

    turn = {"turn": 7, "date": "1918-08",
            "state": {"regions": {"r01": {"owner": A}, "r02": {"owner": B}, "r03": {"owner": B}},
                      "units": [{"nation": A}, {"nation": B}, {"nation": B}]},
            "record": {"events": [], "leaders": {}}}
    line = cli._turn_line(turn, [A, B], 0.0)
    assert f"{A}   1 region   1 unit |" in line and f"{B}  2 regions  2 units |" in line
    assert "1 regions" not in line and "1 units" not in line

    assert main(run_args(tmp_path, "--quiet", "--run-id", "plural")) == 0
    capsys.readouterr()
    run_dir = RunDir(tmp_path / "plural")
    manifest = run_dir.read_manifest()
    for nation_id, regions, units in ((A, 1, 1), (B, 29, 40)):
        manifest["outcome"]["strength"][nation_id].update(regions=regions, units=units)
    cli._summary(run_dir, tmp_path, manifest, None)
    out, _ = capsys.readouterr()
    assert "final: 1 region, 1 unit, strength" in out
    assert "final: 29 regions, 40 units, strength" in out
    assert "1 regions" not in out and "1 units" not in out


# ---------------------------------------------------------------------------
# Phase 2: fog of war on the command line
# ---------------------------------------------------------------------------

def test_run_plays_with_fog_unless_told_not_to(tmp_path, capsys):
    runs = tmp_path / "runs"
    assert main(run_args(runs, "--run-id", "fogged")) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("up to 6 turns, fog of war, no economy")
    fogged = RunDir(runs / "fogged")
    assert fogged.read_manifest()["settings"]["fog"] is True
    assert sorted(fogged.read_turn(0)["beliefs"]) == [A, B]
    assert "messages" in fogged.read_turn(1)["record"]

    assert main(run_args(runs, "--run-id", "clear", "--no-fog", "--no-collapse",
                         "--no-peace")) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("up to 6 turns, no fog, no economy, no collapse, no peace")
    clear = RunDir(runs / "clear")
    assert clear.read_manifest()["settings"] == Settings(
        seed=3, max_turns=6, memory=True, command=True, command_nations=(A, B),
        adviser_nations=(A, B)).to_dict()
    for path in sorted(clear.turns_path.iterdir()):
        turn = read_json(path)
        assert turn["beliefs"] == {} and "messages" not in turn["record"]


def test_no_fog_plays_the_phase_1_game(tmp_path, capsys):
    """--no-fog (with --no-memory) writes the same turn files as a run made
    with fog and memory off in code."""
    runs = tmp_path / "runs"
    assert main(run_args(runs, "--run-id", "clear", "--no-fog", "--no-memory", "--no-command",
                         "--no-collapse", "--no-peace", "--quiet")) == 0
    capsys.readouterr()
    game_map = generate_map(3, 10)
    specs = {game_map.nations[0].id: {"kind": "scripted", "strategy": "aggressor"},
             game_map.nations[1].id: {"kind": "scripted", "strategy": "balanced"}}
    direct = create_run(tmp_path / "direct", "game", game_map, load_default_catalog(),
                        Settings(seed=3, max_turns=6), specs)
    run_game(direct, {n: make_leader(s, n, 3) for n, s in specs.items()})
    clear = RunDir(runs / "clear")
    names = [path.name for path in sorted(direct.turns_path.iterdir())]
    assert [path.name for path in sorted(clear.turns_path.iterdir())] == names
    for name in names:
        assert (clear.turns_path / name).read_bytes() == (direct.turns_path / name).read_bytes()


@pytest.mark.parametrize("fog", [True, False])
def test_resume_keeps_the_stored_fog_setting(tmp_path, capsys, fog):
    run_dir = interrupted_run(tmp_path, fog=fog)
    assert main(["resume", "paused", "--runs-dir", str(tmp_path)]) == 0
    out, _ = capsys.readouterr()
    assert ("fog of war" if fog else "no fog") in out.splitlines()[0]
    manifest = run_dir.read_manifest()
    assert manifest["settings"].get("fog", False) is fog
    last = run_dir.read_turn(manifest["latest_turn"])
    assert bool(last["beliefs"]) is fog
    assert ("messages" in last["record"]) is fog


# ---------------------------------------------------------------------------
# Phase 3: memory on the command line (contracts 8.3)
# ---------------------------------------------------------------------------

def test_run_plays_with_memory_unless_told_not_to(tmp_path, capsys):
    runs = tmp_path / "runs"
    assert main(run_args(runs, "--run-id", "kept")) == 0
    out, _ = capsys.readouterr()
    assert "memory" not in out.splitlines()[0]
    kept = RunDir(runs / "kept")
    assert kept.read_manifest()["settings"]["memory"] is True
    for path in sorted(kept.turns_path.iterdir()):
        turn = read_json(path)
        assert sorted(turn["workspaces"]) == [A, B]
        for entry in turn["record"]["leaders"].values():
            assert entry["steps"] == 0 and entry["tool_calls"] == []

    assert main(run_args(runs, "--run-id", "forgetful", "--no-memory")) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("up to 6 turns, fog of war, no memory, no economy")
    forgetful = RunDir(runs / "forgetful")
    assert "memory" not in forgetful.read_manifest()["settings"]
    for path in sorted(forgetful.turns_path.iterdir()):
        turn = read_json(path)
        assert "workspaces" not in turn
        assert all("steps" not in e for e in turn["record"]["leaders"].values())


def test_no_memory_plays_the_phase_2_game(tmp_path, capsys):
    """--no-memory writes the same turn files as a fogged run made in code."""
    runs = tmp_path / "runs"
    assert main(run_args(runs, "--run-id", "fog", "--no-memory", "--no-command",
                         "--no-collapse", "--no-peace", "--quiet")) == 0
    capsys.readouterr()
    game_map = generate_map(3, 10)
    specs = {game_map.nations[0].id: {"kind": "scripted", "strategy": "aggressor"},
             game_map.nations[1].id: {"kind": "scripted", "strategy": "balanced"}}
    direct = create_run(tmp_path / "direct", "game", game_map, load_default_catalog(),
                        Settings(seed=3, max_turns=6, fog=True), specs)
    run_game(direct, {n: make_leader(s, n, 3) for n, s in specs.items()})
    names = [path.name for path in sorted(direct.turns_path.iterdir())]
    played = RunDir(runs / "fog")
    assert [path.name for path in sorted(played.turns_path.iterdir())] == names
    for name in names:
        assert (played.turns_path / name).read_bytes() == (direct.turns_path / name).read_bytes()


@pytest.mark.parametrize("memory", [True, False])
def test_resume_keeps_the_stored_memory_setting(tmp_path, capsys, memory):
    game_map = generate_map(3, 10)
    specs = {A: {"kind": "scripted", "strategy": "balanced"},
             B: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(tmp_path, "paused", game_map, load_default_catalog(),
                         Settings(seed=3, max_turns=12, fog=True, memory=memory), specs)

    def stop(turn):
        if turn["turn"] == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {n: make_leader(s, n, 3) for n, s in specs.items()}, on_turn=stop)
    assert main(["resume", "paused", "--runs-dir", str(tmp_path)]) == 0
    out, _ = capsys.readouterr()
    assert ("no memory" in out.splitlines()[0]) is not memory
    manifest = run_dir.read_manifest()
    assert manifest["settings"].get("memory", False) is memory
    last = run_dir.read_turn(manifest["latest_turn"])
    assert ("workspaces" in last) is memory


def test_help_mentions_no_memory(capsys):
    assert main(["run", "--help"]) == 0
    out, _ = capsys.readouterr()
    assert "--no-memory" in out and "memory" in out and out.isascii()


# ---------------------------------------------------------------------------
# Geography (contracts 9.8): maps have it unless --flat is given
# ---------------------------------------------------------------------------

@pytest.fixture
def recorded_mapgen(monkeypatch):
    """Record the keyword arguments ``generate_map`` is called with, and hand
    back a flat map so the test does not depend on the geography generator."""
    import frontlines.mapgen as mapgen_module
    real = mapgen_module.generate_map
    calls = []

    def fake(seed, regions=30, **kwargs):
        calls.append((seed, regions, kwargs))
        return real(seed, regions)

    monkeypatch.setattr(mapgen_module, "generate_map", fake)
    return calls


def test_run_generates_with_geography_unless_flat(tmp_path, capsys, recorded_mapgen):
    base = ["run", "--seed", "3", "--a", "scripted:turtle", "--b", "scripted:turtle",
            "--regions", "10", "--turns", "1", "--runs-dir", str(tmp_path), "--quiet",
            "--no-economy"]
    assert main(base + ["--run-id", "geo"]) == 0
    assert main(base + ["--run-id", "flat", "--flat"]) == 0
    assert recorded_mapgen == [(3, 10, {"geography": True, "economy": False, "navy": False}),
                               (3, 10, {"geography": False, "economy": False, "navy": False})]
    capsys.readouterr()


def test_run_with_a_map_file_ignores_flat(tmp_path, capsys, recorded_mapgen):
    map_file = tmp_path / "m.json"
    map_file.write_text(json.dumps(generate_map(8, 9).to_dict()), encoding="utf-8")
    for flat in ((), ("--flat",)):
        assert main(["run", "--seed", "4", "--a", "scripted:turtle", "--b", "scripted:turtle",
                     "--map", str(map_file), "--turns", "1", "--runs-dir", str(tmp_path / "runs"),
                     "--quiet", "--no-economy", *flat]) == 0
    assert recorded_mapgen == []
    capsys.readouterr()


def test_mapgen_generates_with_geography_unless_flat(tmp_path, capsys, recorded_mapgen):
    assert main(["mapgen", "--seed", "21", "--regions", "12", "--out", str(tmp_path / "a.json")]) == 0
    assert main(["mapgen", "--seed", "21", "--regions", "12", "--out", str(tmp_path / "b.json"),
                 "--flat"]) == 0
    assert recorded_mapgen == [(21, 12, {"geography": True, "economy": True, "navy": True}),
                               (21, 12, {"geography": False, "economy": True, "navy": False})]
    capsys.readouterr()


def test_help_mentions_flat(capsys):
    for command in ("run", "mapgen"):
        assert main([command, "--help"]) == 0
        out, _ = capsys.readouterr()
        assert "--flat" in out and out.isascii()


def test_mapgen_without_flat_writes_a_geography_map(tmp_path, capsys):
    import inspect
    if "geography" not in inspect.signature(generate_map).parameters:
        pytest.skip("the geography generator is not built yet")
    out_file = tmp_path / "geo.json"
    assert main(["mapgen", "--seed", "21", "--out", str(out_file)]) == 0
    game_map = GameMap.from_dict(read_json(out_file))
    game_map.validate()
    assert game_map.to_dict() == generate_map(21, 30, geography=True, economy=True, navy=True).to_dict()
    assert game_map.sea is True
    capsys.readouterr()


# ---------------------------------------------------------------------------
# Phase 4 stage A: the economy on the command line (contracts 10.9)
# ---------------------------------------------------------------------------

class _QuietLeader:
    """Sends empty orders every turn (the economy's plumbing is tested here,
    not the scripted strategies or the engine's economy rules)."""
    kind = "stub"
    model = None

    def __init__(self):
        self.briefings = []

    def take_turn(self, briefing, deadline_s):
        from frontlines.leaders.base import LeaderResult
        self.briefings.append(briefing)
        return LeaderResult(orders={"unit_orders": [], "builds": [], "commentary": ""})


@pytest.fixture
def quiet_leaders(monkeypatch):
    made = []

    def fake(specs, seed):
        leaders = {nation_id: _QuietLeader() for nation_id in specs}
        made.append(leaders)
        return leaders

    monkeypatch.setattr(cli, "_make_leaders", fake)
    return made


def test_run_plays_with_the_economy_unless_told_not_to(tmp_path, capsys, quiet_leaders):
    runs = tmp_path / "runs"
    base = ["run", "--seed", "3", "--a", "scripted:turtle", "--b", "scripted:turtle",
            "--regions", "10", "--turns", "1", "--runs-dir", str(runs)]
    assert main(base + ["--run-id", "eco", "--no-navy"]) == 0
    out, _ = capsys.readouterr()
    assert "economy" not in out.splitlines()[0]
    eco = RunDir(runs / "eco")
    settings = eco.read_manifest()["settings"]
    assert settings["economy"] is True and settings["starting_manpower"] == 60
    game_map = eco.load_map()
    assert game_map.to_dict() == generate_map(3, 10, geography=True, economy=True).to_dict()
    assert all("manpower" in region.resources for region in game_map.regions.values())
    turn0 = eco.read_turn(0)
    assert turn0["state"]["buildings"] == {} and turn0["state"]["construction_queue"] == []
    assert {n["manpower"] for n in turn0["state"]["nations"].values()} == {60}
    assert all(entry["buildings"] == [] for entry in turn0["beliefs"].values())
    briefing = quiet_leaders[-1][A].briefings[0]
    assert briefing.static["economy"] is True and briefing.situation["unit_cap"] is None
    assert "construct" in briefing.static_text()

    assert main(base + ["--run-id", "plain", "--no-economy"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("up to 1 turns, fog of war, no economy")
    plain = RunDir(runs / "plain")
    assert "economy" not in plain.read_manifest()["settings"]
    assert plain.load_map().to_dict() == generate_map(3, 10, geography=True).to_dict()
    turn0 = plain.read_turn(0)
    assert "buildings" not in turn0["state"]
    assert all("manpower" not in n for n in turn0["state"]["nations"].values())
    assert all("buildings" not in entry for entry in turn0["beliefs"].values())
    briefing = quiet_leaders[-1][A].briefings[0]
    assert briefing.static["economy"] is False and briefing.situation["unit_cap"]["cap"] == 40


@pytest.mark.parametrize("economy", [True, False])
def test_resume_keeps_the_stored_economy_setting(tmp_path, capsys, quiet_leaders, economy):
    game_map = generate_map(3, 10, economy=economy)
    specs = {A: {"kind": "scripted", "strategy": "balanced"},
             B: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(tmp_path, "paused", game_map, load_default_catalog(),
                         Settings(seed=3, max_turns=4, fog=True, economy=economy), specs)

    def stop(turn):
        if turn["turn"] == 1:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {n: _QuietLeader() for n in specs}, on_turn=stop)
    assert main(["resume", "paused", "--runs-dir", str(tmp_path)]) == 0
    out, _ = capsys.readouterr()
    assert ("no economy" in out.splitlines()[0]) is not economy
    manifest = run_dir.read_manifest()
    assert manifest["settings"].get("economy", False) is economy
    assert manifest["latest_turn"] == 4
    assert ("buildings" in run_dir.read_turn(4)["state"]) is economy
    assert quiet_leaders[-1][A].briefings[0].static["economy"] is economy


def test_run_plays_with_supply_unless_told_not_to(tmp_path, capsys, quiet_leaders):
    runs = tmp_path / "runs"
    base = ["run", "--seed", "3", "--a", "scripted:turtle", "--b", "scripted:turtle",
            "--regions", "10", "--turns", "1", "--runs-dir", str(runs)]
    assert main(base + ["--run-id", "supplied", "--no-navy"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("up to 1 turns, fog of war, no navy")
    supplied = RunDir(runs / "supplied")
    settings = supplied.read_manifest()["settings"]
    assert settings["economy"] is True and settings["supply"] is True
    assert supplied.read_turn(0)["state"]["cut_off"] == {A: [], B: []}

    assert main(base + ["--run-id", "unsupplied", "--no-supply"]) == 0
    out, _ = capsys.readouterr()
    assert out.splitlines()[0].endswith("up to 1 turns, fog of war, no supply")
    unsupplied = RunDir(runs / "unsupplied")
    settings = unsupplied.read_manifest()["settings"]
    assert settings["economy"] is True and "supply" not in settings
    assert "cut_off" not in unsupplied.read_turn(0)["state"]
    # Supply changes nothing on turn 0 but the one key.
    with_key = supplied.read_turn(0)["state"]
    del with_key["cut_off"]
    assert with_key == unsupplied.read_turn(0)["state"]
    assert supplied.load_map().to_dict() == unsupplied.load_map().to_dict()

    for extra in (["--no-economy"], ["--no-economy", "--no-supply"]):
        run_id = "plain" + str(len(extra))
        assert main(base + ["--run-id", run_id] + extra) == 0
        out, _ = capsys.readouterr()
        assert out.splitlines()[0].endswith("up to 1 turns, fog of war, no economy")
        plain = RunDir(runs / run_id)
        settings = plain.read_manifest()["settings"]
        assert "supply" not in settings and "economy" not in settings
        assert "cut_off" not in plain.read_turn(0)["state"]


@pytest.mark.parametrize("supply", [True, False])
def test_resume_keeps_the_stored_supply_setting(tmp_path, capsys, quiet_leaders, supply):
    game_map = generate_map(3, 10, economy=True)
    specs = {A: {"kind": "scripted", "strategy": "balanced"},
             B: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(tmp_path, "paused", game_map, load_default_catalog(),
                         Settings(seed=3, max_turns=2, fog=True, economy=True,
                                  supply=supply), specs)

    def stop(turn):
        if turn["turn"] == 1:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(run_dir, {n: _QuietLeader() for n in specs}, on_turn=stop)
    assert main(["resume", "paused", "--runs-dir", str(tmp_path)]) == 0
    out, _ = capsys.readouterr()
    first = out.splitlines()[0]
    assert ("no supply" in first) is not supply and "no economy" not in first
    manifest = run_dir.read_manifest()
    assert manifest["settings"].get("supply", False) is supply
    assert manifest["latest_turn"] == 2


def test_resume_refuses_supply_without_the_economy(tmp_path, capsys, quiet_leaders):
    game_map = generate_map(3, 10)
    specs = {A: {"kind": "scripted", "strategy": "balanced"},
             B: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(tmp_path, "odd", game_map, load_default_catalog(),
                         Settings(seed=3, max_turns=2), specs)
    manifest = run_dir.read_manifest()
    manifest["settings"]["supply"] = True
    run_dir.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert main(["resume", "odd", "--runs-dir", str(tmp_path)]) == 1
    _, err = capsys.readouterr()
    assert "supply" in err


def test_help_mentions_no_supply(capsys):
    assert main(["run", "--help"]) == 0
    out, _ = capsys.readouterr()
    assert "--no-supply" in out and out.isascii()
    assert main(["mapgen", "--help"]) == 0
    out, _ = capsys.readouterr()
    assert "--no-supply" not in out


def test_mapgen_writes_men_unless_no_economy(tmp_path, capsys):
    with_men, without = tmp_path / "a.json", tmp_path / "b.json"
    assert main(["mapgen", "--seed", "21", "--regions", "12", "--out", str(with_men)]) == 0
    assert main(["mapgen", "--seed", "21", "--regions", "12", "--out", str(without),
                 "--no-economy"]) == 0
    capsys.readouterr()
    assert read_json(with_men) == generate_map(21, 12, geography=True, economy=True, navy=True).to_dict()
    assert read_json(without) == generate_map(21, 12, geography=True, navy=True).to_dict()


def test_help_mentions_no_economy(capsys):
    for command in ("run", "mapgen"):
        assert main([command, "--help"]) == 0
        out, _ = capsys.readouterr()
        assert "--no-economy" in out and out.isascii()


# ---------------------------------------------------------------------------
# battle (docs/battle-contracts.md; the runner itself: test_battle_runner.py)
# ---------------------------------------------------------------------------

@pytest.fixture()
def fake_battle(monkeypatch):
    from test_battle_runner import install_fakes
    install_fakes(monkeypatch)


def battle_args(runs: Path, *extra: str, a: str = "scripted:hunter",
                b: str = "scripted:ambusher") -> list[str]:
    return ["battle", "--seed", "42", "--a", a, "--b", b, "--runs-dir", str(runs), *extra]


def test_battle_plays_and_reports(tmp_path, capsys, fake_battle):
    assert main(battle_args(tmp_path, "--rounds", "3")) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii()
    run = tmp_path / "battle-seed42-hunter-vs-ambusher"
    assert read_json(run / "run.json")["settings"]["max_turns"] == 3
    lines = out.splitlines()
    assert "scripted:hunter, 3 machines" in lines[0] and "up to 3 rounds" in lines[0]
    assert read_json(run / "arena.json")["name"] in lines[0]
    rounds = [line for line in lines if line.startswith("round ")]
    assert rounds == [
        "round  1  0:30 | fighting a 3 b 3 | lost: none | hill: a for 12s",
        "round  2  1:00 | fighting a 3 b 2 | lost: b1 destroyed by a1 | hill: a for 12s",
        "round  3  1:30 | fighting a 3 b 2 | lost: none | hill: a for 12s"]
    assert "Outcome: Red (a) won in round 3 (1:30): time ran out and it had more left" in lines
    assert "Left fighting, by cost: a 500, b 300" in lines

    # The name is taken now, so the next battle gets a number.
    assert main(battle_args(tmp_path, "--rounds", "1")) == 0
    assert (tmp_path / "battle-seed42-hunter-vs-ambusher-2" / "run.json").is_file()


@pytest.mark.parametrize("extra, expected", [
    ({"a": "claude:claude-haiku-5-5"}, "claude commanders cannot play battles yet"),
    ({"b": "ollama:qwen3.5:9b"}, "ollama commanders cannot play battles yet"),
    ({"a": "scripted:aggressor"}, "hunter, ambusher, steady"),
    ({"a": "hunter"}, "not a leader spec"),
    (["--rounds", "0"], "1 to 16 rounds"),
    (["--rounds", "17"], "1 to 16 rounds"),
    (["--run-id", "../x"], "run id"),
])
def test_battle_mistakes(tmp_path, capsys, fake_battle, extra, expected):
    args = battle_args(tmp_path, **extra) if isinstance(extra, dict) else battle_args(tmp_path, *extra)
    assert main(args) == 1
    assert expected in one_line_error(capsys)
    assert list(tmp_path.iterdir()) == []


def test_battle_refuses_a_run_id_that_exists(tmp_path, capsys, fake_battle):
    args = battle_args(tmp_path, "--rounds", "1", "--run-id", "mine")
    assert main(args) == 0
    capsys.readouterr()
    assert main(args) == 1
    assert "'mine' already exists" in one_line_error(capsys)


def test_ctrl_c_during_a_battle(tmp_path, capsys, fake_battle, monkeypatch):
    from frontlines.battle import runner as battles
    real = battles.play_battle

    def interrupted(run_dir, commanders, on_round=None):
        def stop(data):
            on_round(data)
            raise KeyboardInterrupt
        return real(run_dir, commanders, stop)

    monkeypatch.setattr(battles, "play_battle", interrupted)
    assert main(battle_args(tmp_path, "--run-id", "cut")) == 130
    out, err = capsys.readouterr()
    assert "Interrupted" in err and "aborted after round 1, no result" in out
    assert read_json(tmp_path / "cut" / "run.json")["status"] == "aborted"


def test_resume_refuses_a_battle(tmp_path, capsys, fake_battle):
    assert main(battle_args(tmp_path, "--rounds", "1", "--run-id", "fight")) == 0
    capsys.readouterr()
    before = (tmp_path / "fight" / "run.json").read_bytes()
    assert main(["resume", "fight", "--runs-dir", str(tmp_path)]) == 1
    assert "is a battle" in one_line_error(capsys)
    assert (tmp_path / "fight" / "run.json").read_bytes() == before
