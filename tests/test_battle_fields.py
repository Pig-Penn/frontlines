"""Drawings for field works, planes and boats (viewer/battle), in the game or not."""

from __future__ import annotations

import shutil

import pytest

from tools.battle.models import check

ROOT = check.ROOT


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_field_works_lie_on_the_ground_and_open_it(tmp_path):
    said = check.node(ROOT / "tests" / "battle_fields_check.mjs", check.copy_of(ROOT / "viewer", tmp_path))
    assert "trench" in said


def test_look_knows_the_field_works():
    works = check.kinds_of(file="fortifications.js", name="WORKS")
    assert works["bunker"] == ["whole", "cracked", "ruined"] and len(works) == 6
    assert not set(works) & set(check.kinds_of())


def test_look_knows_the_planes():
    planes = check.kinds_of(file="planes.js", name="PLANES")
    assert planes == {"fighter": ["standard"], "attack_plane": ["bombs", "rockets"], "scout_plane": ["standard"]}
    drawn = check.hangar()
    assert set(planes) < set(drawn) and len(drawn) == 15 and drawn["strategic_bomber"] == ["standard"]
    assert not set(drawn) & set(check.kinds_of())


def test_look_knows_the_boats():
    boats = check.kinds_of(file="boats.js", name="BOATS")
    assert boats == {"armoured_gunboat": ["two turrets", "one turret"], "torpedo_boat": ["standard"], "landing_craft": ["empty", "squad", "car"]}
