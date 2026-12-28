"""Mortar and machine gun teams in the 3D viewer (docs/battle-teams-contracts.md 17.8)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tools.battle import teams

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_teams_are_drawn_and_told_from_the_files(tmp_path):
    """The battle of tools/battle/teams.py: red brings the heavy machine guns and mortars, blue the light ones."""
    shutil.copytree(ROOT / "viewer", tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    teams.show(42, 6, str(tmp_path / "runs"))
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_crews_check.mjs"), str(tmp_path / "viewer"),
                           str(tmp_path / "runs" / "teams-42")],
                          capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok"), done.stdout
