"""The list of runs and the page of the war viewer (contracts 6.10 and the viewer's parts of 7 to 19), without a browser."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_the_page_of_a_war(tmp_path):
    shutil.copytree(ROOT / "viewer", tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "war_viewer_check.mjs"), str(tmp_path / "viewer"), str(ROOT / "tests" / "fixtures" / "sample_run")],
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_the_list_of_runs(tmp_path):
    shutil.copytree(ROOT / "viewer", tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "runs_check.mjs"), str(tmp_path / "viewer")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")
