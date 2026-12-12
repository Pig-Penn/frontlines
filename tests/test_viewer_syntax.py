"""Every viewer module must parse as an ES module (phase 6 review: a stray
quote in viewer.js stopped the whole page, and the viewer has no other tests).
Skipped when Node.js is not installed."""

import shutil
import subprocess
from pathlib import Path

import pytest

VIEWER = Path(__file__).resolve().parent.parent / "viewer"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
@pytest.mark.parametrize("path", sorted(VIEWER.glob("*.js")), ids=lambda p: p.name)
def test_viewer_module_parses(path):
    source = path.read_text(encoding="utf-8")
    done = subprocess.run([NODE, "--input-type=module", "--check"], input=source,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
