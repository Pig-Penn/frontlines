"""The sea of a battlefield with a coast, as the viewer draws it (viewer/battle/water.js)."""

from __future__ import annotations

import json
import shutil

import pytest

from frontlines.battle.arena import generate_arena
from tools.battle.models import check, look

ROOT = check.ROOT


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_sea_follows_from_the_time_and_the_land_knows_it(tmp_path):
    ground = tmp_path / "arena.json"
    ground.write_text(json.dumps(generate_arena(3).to_dict()), encoding="utf-8")
    said = check.node(ROOT / "tests" / "battle_sea_check.mjs", check.copy_of(ROOT / "viewer", tmp_path), ground)
    assert "the sea is well" in said


def test_look_can_put_a_battlefield_to_sea(tmp_path):
    path = tmp_path / "arena.json"
    path.write_text(json.dumps({**generate_arena(3).to_dict(), "works": []}), encoding="utf-8")
    look.put_to_sea(path)
    coast = json.loads(path.read_text(encoding="utf-8"))
    level, rows = coast["sea"]["level"], coast["heights"]
    assert max(rows[0]) < level - 5 and min(rows[-1]) > level
    assert all(t[1] > 200 for t in coast["trees"])
