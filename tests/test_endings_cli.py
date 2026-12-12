"""The command line with collapse and peace (docs/contracts.md 18.1, 18.9):
``--no-collapse``, ``--no-peace``, the manifest's settings, the first printed
line, the turn line's ``offers:`` and ``collapse:`` parts, every outcome
text, and ``resume`` of a phase 6 run and of a run with an offer standing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from frontlines import cli
from frontlines.cli import main
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.model import Settings
from frontlines.storage import RunDir

A, B = "ardenia", "valmark"
NAMES = {A: "Ardenia", B: "Valmark"}


def run_args(runs: Path, *extra: str, a: str = "scripted:aggressor",
             b: str = "scripted:balanced", turns: str = "4", seed: str = "3",
             regions: str = "10") -> list[str]:
    return ["run", "--seed", seed, "--a", a, "--b", b, "--regions", regions, "--turns", turns,
            "--runs-dir", str(runs), "--flat", "--no-economy", "--no-command",
            "--run-id", "game", *extra]


# ---------------------------------------------------------------------------
# The flags, the manifest and the first line
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("flags, collapse, peace, note", [
    ((), True, True, ""),
    (("--no-collapse",), False, True, ", no collapse"),
    (("--no-peace",), True, False, ", no peace"),
    (("--no-collapse", "--no-peace"), False, False, ", no collapse, no peace"),
])
def test_each_flag_the_manifest_it_writes_and_the_first_line(
        tmp_path, capsys, flags, collapse, peace, note):
    assert main(run_args(tmp_path, *flags)) == 0
    out, err = capsys.readouterr()
    assert err == ""
    first = out.splitlines()[0]
    assert (", no command" + note) in first
    assert first.count("no collapse") == (0 if collapse else 1)
    assert first.count("no peace") == (0 if peace else 1)
    manifest = RunDir(tmp_path / "game").read_manifest()
    settings = manifest["settings"]
    assert settings.get("collapse") is (True if collapse else None)
    assert settings.get("peace") is (True if peace else None)
    assert ("collapse" in settings) is collapse and ("peace" in settings) is peace
    assert Settings.from_dict(settings).collapse is collapse
    assert Settings.from_dict(settings).peace is peace
    state = RunDir(tmp_path / "game").read_turn(1)["state"]
    assert ("collapse" in state) is collapse
    assert ("quiet_turns" in state) is peace and ("peace_offers" in state) is peace


def test_the_flags_do_not_touch_the_nation_objects(tmp_path, capsys):
    main(run_args(tmp_path))
    capsys.readouterr()
    manifest = RunDir(tmp_path / "game").read_manifest()
    assert all("collapse" not in n and "peace" not in n for n in manifest["nations"])


def test_help_lists_the_flags(capsys):
    main(["run", "--help"])
    out = capsys.readouterr().out
    assert "--no-collapse" in out and "--no-peace" in out


# ---------------------------------------------------------------------------
# A real game, and the outcome texts
# ---------------------------------------------------------------------------

def test_a_game_that_collapses_prints_the_clock_and_the_outcome(tmp_path, capsys):
    # The stage A game (designs off, 19.12 point 1).
    assert main(["run", "--seed", "42", "--a", "scripted:aggressor", "--b",
                 "scripted:balanced", "--turns", "60", "--runs-dir", str(tmp_path),
                 "--run-id", "game", "--no-designs"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert "collapse: ardenia 1" in out and "collapse: ardenia 2" in out
    assert "offers:" not in out
    assert any(line.startswith("turn  13") and line.endswith("collapse: ardenia 3")
               for line in lines)
    assert ("Outcome: Valmark (valmark) won: Ardenia (ardenia) collapsed on turn 13 "
            "(1919-02)") in lines
    manifest = RunDir(tmp_path / "game").read_manifest()
    assert manifest["outcome"]["type"] == "collapse" and manifest["outcome"]["by"] == A
    assert manifest["latest_turn"] == 13


def test_the_same_game_with_collapse_off_has_no_clock(tmp_path, capsys):
    assert main(["run", "--seed", "42", "--a", "scripted:aggressor", "--b",
                 "scripted:balanced", "--turns", "20", "--runs-dir", str(tmp_path),
                 "--run-id", "game", "--no-collapse"]) == 0
    out = capsys.readouterr().out
    assert "collapse:" not in out.replace("no collapse", "")


@pytest.mark.parametrize("outcome, text", [
    ({"type": "capital_capture", "winner": A, "by": None},
     "Ardenia (ardenia) won by capturing the enemy capital on turn 9 (1918-09)"),
    ({"type": "mutual_capture", "winner": None},
     "draw: both capitals fell on turn 9 (1918-09)"),
    ({"type": "era_end", "winner": None},
     "draw: the era ended on turn 9 (1918-09) with both capitals standing"),
    ({"type": "collapse", "winner": A, "by": B},
     "Ardenia (ardenia) won: Valmark (valmark) collapsed on turn 9 (1918-09)"),
    ({"type": "mutual_collapse", "winner": None, "by": None},
     "draw: both nations collapsed on turn 9 (1918-09)"),
    ({"type": "peace", "winner": None, "by": B},
     "draw: peace on turn 9 (1918-09), offered by Valmark (valmark)"),
    ({"type": "peace", "winner": None, "by": None},
     "draw: peace on turn 9 (1918-09), agreed by both"),
    ({"type": "surrender", "winner": B, "by": A},
     "Valmark (valmark) won: Ardenia (ardenia) surrendered on turn 9 (1918-09)"),
])
def test_every_outcome_text(outcome, text):
    manifest = {"latest_turn": 9, "outcome": outcome, "status": "finished"}
    assert cli._outcome_text(manifest, NAMES, "1918-09") == text


def test_the_turn_line_parts():
    events = [{"type": "peace_offered", "nation": B, "kind": "peace"},
              {"type": "peace_offered", "nation": A, "kind": "surrender"},
              {"type": "collapse_clock", "nation": A, "regions": 2, "turns": 2},
              {"type": "collapse_clock", "nation": B, "regions": 9, "turns": 0}]
    turn_file = {"turn": 5, "date": "1918-05", "state": {"regions": {}, "units": []},
                 "record": {"events": events, "leaders": {}}}
    line = cli._turn_line(turn_file, [A, B], 0.0)
    assert line.endswith(" | offers: valmark peace, ardenia surrender | collapse: ardenia 2")
    plain = {"turn": 5, "date": "1918-05", "state": {"regions": {}, "units": []},
             "record": {"events": [events[3]], "leaders": {}}}
    line = cli._turn_line(plain, [A, B], 0.0)
    assert "offers" not in line and "collapse" not in line


def test_the_turn_line_puts_the_parts_after_unpaid():
    turn_file = {"turn": 5, "date": "1918-05", "state": {"regions": {}, "units": []},
                 "record": {"events": [{"type": "collapse_clock", "nation": A,
                                        "regions": 1, "turns": 1}],
                            "leaders": {A: {"missed_deadline": True, "miss_reason": "timeout"}}}}
    line = cli._turn_line(turn_file, [A, B], 0.0)
    assert line.index("missed:") < line.index("collapse:")


# ---------------------------------------------------------------------------
# resume
# ---------------------------------------------------------------------------

class Offerer:
    """A stand-in leader. ``plan`` maps a turn to its ``peace`` value."""

    plan: dict = {}

    def __init__(self, spec):
        self.who = spec["model"]

    def take_turn(self, briefing, deadline_s):
        peace = self.plan.get(self.who, {}).get(briefing.turn)
        orders = {"unit_orders": [], "builds": [], "commentary": "hold"}
        if peace:
            orders["peace"] = peace
        return LeaderResult(orders=orders, cost_usd=0.0)


@pytest.fixture
def offerer(monkeypatch):
    monkeypatch.setattr(Offerer, "plan", {})

    def fake(spec, nation_id, seed):
        if spec.get("kind") == "claude":
            return Offerer(spec)
        return make_leader(spec, nation_id, seed)

    monkeypatch.setattr(cli, "make_leader", fake)
    return Offerer


def interrupt_after(monkeypatch, turn_number):
    real = cli.run_game

    def stopper(run_dir, leaders, on_turn=None, **kwargs):
        def stop(turn):
            on_turn(turn)
            if turn["turn"] == turn_number:
                raise KeyboardInterrupt
        return real(run_dir, leaders, on_turn=stop, **kwargs)

    monkeypatch.setattr(cli, "run_game", stopper)
    return real


def turn_bytes(run_dir: RunDir, upto: int) -> list[bytes]:
    return [(run_dir.path / "turns" / f"turn_{n:04d}.json").read_bytes()
            for n in range(0, upto + 1)]


def test_resume_of_a_run_with_an_offer_standing_equals_a_straight_game(
        tmp_path, capsys, monkeypatch, offerer):
    # valmark offers peace on turn 10, the earliest; the run stops with the
    # offer standing, and valmark's enemy takes it on the resumed turn 11.
    offerer.plan = {"model-a": {11: "accept"}, "model-b": {10: "offer_peace"}}
    args = ["--a", "claude:model-a", "--b", "claude:model-b", "--no-collapse"]

    def go(path, interrupt):
        real = interrupt_after(monkeypatch, 10) if interrupt else cli.run_game
        code = main(run_args(path, "--max-cost", "5", *args[2:], a="claude:model-a",
                             b="claude:model-b", turns="14", regions="14", seed="5"))
        monkeypatch.setattr(cli, "run_game", real)
        return code

    monkeypatch.setattr(cli, "_check_claude_price", lambda *a, **k: None, raising=False)
    straight = tmp_path / "straight"
    go(straight, False)
    straight_dir = RunDir(straight / "game")
    assert straight_dir.read_manifest()["outcome"]["type"] == "peace"
    assert straight_dir.read_manifest()["latest_turn"] == 11

    split = tmp_path / "split"
    assert go(split, True) == 130
    split_dir = RunDir(split / "game")
    state = split_dir.read_turn(10)["state"]
    assert state["peace_offers"] == {B: "peace"} and state["quiet_turns"] >= 1
    capsys.readouterr()
    assert main(["resume", "game", "--runs-dir", str(split), "--quiet"]) == 0
    resumed = split_dir.read_manifest()
    assert resumed["status"] == "finished" and resumed["outcome"]["type"] == "peace"
    assert resumed["outcome"]["by"] == B
    assert turn_bytes(split_dir, 11) == turn_bytes(straight_dir, 11)
    out = capsys.readouterr().out
    assert "draw: peace on turn 11" in out and "offered by Valmark (valmark)" in out


def test_the_turn_line_shows_the_offer_made(tmp_path, capsys, offerer):
    offerer.plan = {"model-b": {10: "offer_peace"}}
    assert main(run_args(tmp_path, "--no-collapse", a="claude:model-a", b="claude:model-b",
                         turns="10", regions="14", seed="5")) == 0
    out = capsys.readouterr().out
    assert any(line.startswith("turn  10") and line.endswith("offers: valmark peace")
               for line in out.splitlines())


def test_resume_of_a_phase_6_run_has_both_off_and_finishes_as_before(
        tmp_path, capsys, monkeypatch):
    straight = tmp_path / "straight"
    flags = ("--no-collapse", "--no-peace")
    assert main(run_args(straight, *flags, turns="6")) == 0
    split = tmp_path / "split"
    real = interrupt_after(monkeypatch, 2)
    assert main(run_args(split, *flags, turns="6")) == 130
    monkeypatch.setattr(cli, "run_game", real)
    capsys.readouterr()
    assert main(["resume", "game", "--runs-dir", str(split), "--quiet"]) == 0
    split_dir, straight_dir = RunDir(split / "game"), RunDir(straight / "game")
    manifest = split_dir.read_manifest()
    assert "collapse" not in manifest["settings"] and "peace" not in manifest["settings"]
    assert turn_bytes(split_dir, 6) == turn_bytes(straight_dir, 6)
    assert all("collapse" not in split_dir.read_turn(n)["state"] for n in range(1, 7))


def test_resume_of_a_default_run_keeps_both_on(tmp_path, capsys, monkeypatch):
    real = interrupt_after(monkeypatch, 2)
    assert main(run_args(tmp_path, turns="6")) == 130
    monkeypatch.setattr(cli, "run_game", real)
    capsys.readouterr()
    assert main(["resume", "game", "--runs-dir", str(tmp_path), "--quiet"]) == 0
    run_dir = RunDir(tmp_path / "game")
    settings = run_dir.read_manifest()["settings"]
    assert settings["collapse"] is True and settings["peace"] is True
    assert "peace_offers" in run_dir.read_turn(6)["state"]
