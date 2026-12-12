"""The command line with designs (docs/contracts.md 19.1, 19.9; part B3):
``--no-designs``, the silent off without the economy or tech, the manifest
and the first state it writes, the first printed line, ``--help``, and
``resume`` (fixed point 3): a stage A run resumes with designs off, a design
run resumed the turn after a design was made, and one resumed with a retired
design whose units live and whose build is queued, each equal a run played
straight.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from frontlines import cli
from frontlines.cli import main
from frontlines.leaders.base import LeaderResult, make_leader
from frontlines.model import Settings
from frontlines.storage import RunDir

A, B = "ardenia", "valmark"


def run_args(runs: Path, *extra: str, a: str = "scripted:aggressor",
             b: str = "scripted:balanced", turns: str = "2", seed: str = "3",
             regions: str = "12") -> list[str]:
    return ["run", "--seed", seed, "--a", a, "--b", b, "--regions", regions, "--turns", turns,
            "--runs-dir", str(runs), "--no-command", "--run-id", "game", *extra]


# ---------------------------------------------------------------------------
# The flag, the manifest and the first line
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("flags, designs, note", [
    ((), True, ""),
    (("--no-designs",), False, ", no designs"),
    (("--no-tech",), False, ""),
    (("--no-economy",), False, ""),
    (("--no-tech", "--no-designs"), False, ", no designs"),
])
def test_the_flag_the_manifest_it_writes_and_the_first_line(
        tmp_path, capsys, flags, designs, note):
    assert main(run_args(tmp_path, *flags)) == 0
    out, err = capsys.readouterr()
    assert err == ""
    first = out.splitlines()[0]
    assert first.count("no designs") == (1 if note else 0)
    if note:
        # directly after ", no peace" would stand; here after ", no command"
        assert (", no command" + note) in first
    settings = RunDir(tmp_path / "game").read_manifest()["settings"]
    assert settings.get("designs") is (True if designs else None)
    assert ("designs" in settings) is designs
    assert Settings.from_dict(settings).designs is designs
    state = RunDir(tmp_path / "game").read_turn(1)["state"]
    assert all(("designs" in nation) is designs for nation in state["nations"].values())
    catalog = json.loads((tmp_path / "game" / "catalog.json").read_text(encoding="utf-8"))
    assert ("design_cost" in catalog["rules"]) is designs


def test_no_designs_comes_directly_after_no_peace(tmp_path, capsys):
    assert main(run_args(tmp_path, "--no-collapse", "--no-peace", "--no-designs")) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert ", no command, no collapse, no peace, no designs" in first


def test_the_flag_does_not_touch_the_nation_objects(tmp_path, capsys):
    main(run_args(tmp_path))
    capsys.readouterr()
    manifest = RunDir(tmp_path / "game").read_manifest()
    assert all("designs" not in nation for nation in manifest["nations"])


def test_help_lists_the_flag_after_no_peace(capsys):
    main(["run", "--help"])
    out = capsys.readouterr().out
    assert "--no-designs" in out
    assert out.index("--no-peace") < out.index("--no-designs")


# ---------------------------------------------------------------------------
# resume (fixed point 3)
# ---------------------------------------------------------------------------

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


def turn_files(run_dir: RunDir) -> dict[str, dict]:
    """Every turn file, without the seats' ``latency_s``."""
    found = {}
    for path in sorted((run_dir.path / "turns").glob("turn_*.json")):
        turn = json.loads(path.read_text(encoding="utf-8"))
        record = turn.get("record") or {}
        for entry in (record.get("leaders") or {}).values():
            entry.pop("latency_s", None)
        for seat in (record.get("generals") or {}).values():
            for entry in seat.values():
                entry.pop("latency_s", None)
        for entry in (record.get("advisers") or {}).values():
            if isinstance(entry, dict):
                entry.pop("latency_s", None)
        found[path.name] = turn
    return found


def _count(v) -> int:
    # a seat's ``rejections`` is a list; the leaders' is ``{nation: [...]}``
    if isinstance(v, list):
        return len(v)
    if isinstance(v, dict):
        return sum(len(x) for x in v.values() if isinstance(x, list))
    return 0


def rejections(value) -> int:
    """The rejected orders in a turn file's record: every ``rejections``
    list (the leaders', each general's and each adviser's)."""
    if isinstance(value, dict):
        return sum(_count(v) if k == "rejections" else rejections(v)
                   for k, v in value.items())
    if isinstance(value, list):
        return sum(rejections(v) for v in value)
    return 0


def test_the_rejection_counter_counts_every_seat():
    rejected = [{"order": {}, "reason": "bad"}]
    record = {"rejections": {"ardenia": rejected, "valmark": []},
              "generals": {"ardenia": {"g1": {"rejections": rejected}}},
              "advisers": {"valmark": {"rejections": rejected * 2}}}
    assert rejections(record) == 4


def straight_and_split(tmp_path, monkeypatch, argv, stop_turn):
    straight = tmp_path / "straight"
    assert main([*argv[:argv.index("--runs-dir") + 1], str(straight),
                 *argv[argv.index("--runs-dir") + 2:]]) == 0
    split = tmp_path / "split"
    real = interrupt_after(monkeypatch, stop_turn)
    assert main([*argv[:argv.index("--runs-dir") + 1], str(split),
                 *argv[argv.index("--runs-dir") + 2:]]) == 130
    monkeypatch.setattr(cli, "run_game", real)
    assert main(["resume", "game", "--runs-dir", str(split), "--quiet"]) == 0
    return RunDir(straight / "game"), RunDir(split / "game")


def game_argv(turns: str, *extra: str) -> list[str]:
    return ["run", "--seed", "42", "--a", "scripted:aggressor", "--b", "scripted:balanced",
            "--turns", turns, "--runs-dir", "RUNS", "--run-id", "game", "--quiet", *extra]


def test_resume_of_a_stage_a_run_keeps_designs_off_and_finishes_as_before(
        tmp_path, monkeypatch, capsys):
    straight, split = straight_and_split(tmp_path, monkeypatch,
                                         game_argv("6", "--no-designs"), 2)
    assert "designs" not in split.read_manifest()["settings"]
    assert turn_files(split) == turn_files(straight)
    assert all("designs" not in nation for turn in turn_files(split).values()
               for nation in turn["state"]["nations"].values())
    capsys.readouterr()


def test_resume_the_turn_after_a_design_was_made_equals_a_straight_game(
        tmp_path, monkeypatch, capsys):
    straight, split = straight_and_split(tmp_path, monkeypatch, game_argv("6"), 1)
    made = [e for e in split.read_turn(1)["record"]["events"] if e["type"] == "design_made"]
    assert {e["nation"] for e in made} == {A, B}
    assert split.read_manifest()["settings"]["designs"] is True
    assert turn_files(split) == turn_files(straight)
    capsys.readouterr()


class Retirer:
    """A scripted leader that retires ``ardenia_d1`` on ``turn`` (and buys its
    base instead of it that turn, as a retired design cannot be built) and
    otherwise plays as the scripted leader does."""

    turn = 0

    def __init__(self, inner):
        self.inner = inner

    def take_turn(self, briefing, deadline_s):
        result = self.inner.take_turn(briefing, deadline_s)
        if (briefing.turn == self.turn and briefing.nation_id == A
                and briefing.static.get("role") is None and briefing.role != "adviser"
                and "retire_design" in result.orders):
            orders = dict(result.orders)
            orders["retire_design"] = "ardenia_d1"
            orders["builds"] = [dict(item, unit_type="infantry")
                                if item["unit_type"] == "ardenia_d1" else item
                                for item in orders["builds"]]
            return LeaderResult(orders=orders, documents=result.documents)
        return result


def test_resume_with_a_retired_design_living_and_queued_equals_a_straight_game(
        tmp_path, monkeypatch, capsys):
    # Seed 42, balanced against aggressor, no generals: Ardenia's assault
    # infantry (ardenia_d1), made on turn 1, is bought from turn 2; it is
    # retired on turn 4, with two of it in the field and one queued.
    monkeypatch.setattr(Retirer, "turn", 4)

    def wrapped(spec, nation_id, seed):
        return Retirer(make_leader(spec, nation_id, seed))

    monkeypatch.setattr(cli, "make_leader", wrapped)
    argv = game_argv("9", "--no-command")
    argv[argv.index("scripted:aggressor")] = "scripted:balanced"
    argv[argv.index("--b") + 1] = "scripted:aggressor"
    straight, split = straight_and_split(tmp_path, monkeypatch, argv, 5)
    state = straight.read_turn(4)["state"]
    design = state["nations"][A]["designs"]["ardenia_d1"]
    assert design["retired"] == 4
    assert any(u["type"] == "ardenia_d1" for u in state["units"])
    assert any(item["unit_type"] == "ardenia_d1" for item in state["build_queue"])
    retired = [e for e in straight.read_turn(4)["record"]["events"]
               if e["type"] == "design_retired"]
    assert retired == [{"type": "design_retired", "nation": A, "design": "ardenia_d1"}]
    assert turn_files(split) == turn_files(straight)
    # no rejected order from any seat: after the retirement the leader buys
    # the base again
    for turn in turn_files(straight).values():
        assert rejections(turn.get("record") or {}) == 0
    capsys.readouterr()
