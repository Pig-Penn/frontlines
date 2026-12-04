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
            "--regions", "10", "--turns", "6", "--runs-dir", str(runs), *extra]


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
    assert manifest["settings"] == Settings(seed=3, max_turns=6).to_dict()
    # --a leads the map's first nation, --b the second.
    game_map = run_dir.load_map()
    assert game_map.to_dict() == generate_map(3, 10).to_dict()
    assert [(n["id"], n["leader"]) for n in manifest["nations"]] == [
        (game_map.nations[0].id, {"kind": "scripted", "strategy": "aggressor"}),
        (game_map.nations[1].id, {"kind": "scripted", "strategy": "balanced"})]
    assert read_json(run_dir.catalog_path) == load_default_catalog().to_dict()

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
                 "--run-id", "hand-map"]) == 0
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

def interrupted_run(runs: Path, run_id: str = "paused") -> RunDir:
    game_map = generate_map(3, 10)
    specs = {A: {"kind": "scripted", "strategy": "balanced"},
             B: {"kind": "scripted", "strategy": "aggressor"}}
    run_dir = create_run(runs, run_id, game_map, load_default_catalog(),
                         Settings(seed=3, max_turns=12), specs)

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

    def interrupted(run_dir, leaders, on_turn=None, max_cost_usd=None):
        def stop(turn):
            on_turn(turn)
            if turn["turn"] == 2:
                raise KeyboardInterrupt
        return real(run_dir, leaders, on_turn=stop, max_cost_usd=max_cost_usd)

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
    assert main(["mapgen", "--seed", "21", "--regions", "12", "--out", str(out_file)]) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.isascii() and "12 regions" in out
    game_map = GameMap.from_dict(read_json(out_file))
    game_map.validate()
    assert game_map.to_dict() == generate_map(21, 12).to_dict()
    assert b"\r" not in out_file.read_bytes()

    # The default size, and the file works with run --map.
    default = tmp_path / "default.json"
    assert main(["mapgen", "--seed", "21", "--out", str(default)]) == 0
    assert len(read_json(default)["regions"]) == 30
    assert main(["run", "--seed", "1", "--a", "scripted:turtle", "--b", "scripted:turtle",
                 "--map", str(out_file), "--turns", "2", "--runs-dir", str(tmp_path / "runs"),
                 "--quiet"]) == 0
    capsys.readouterr()


def test_mapgen_mistakes(tmp_path, capsys):
    assert main(["mapgen", "--seed", "1", "--regions", "500", "--out", str(tmp_path / "x")]) == 1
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
         "--b", "scripted:balanced", "--regions", "10", "--turns", "5",
         "--runs-dir", str(tmp_path / "runs")],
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
