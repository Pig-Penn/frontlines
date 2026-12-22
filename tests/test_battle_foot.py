"""Infantry in battle mode (docs/battle-contracts.md section 12)."""

import importlib.util
import json
from pathlib import Path

import pytest

from frontlines.battle.arena import generate_arena
from frontlines.battle.model import World
from frontlines.battle.parts import load_catalog
from frontlines.battle import route

ROOT = Path(__file__).resolve().parents[1]


def _fixed():
    spec = importlib.util.spec_from_file_location("battle_fixed", ROOT / "tools" / "battle" / "fixed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FIXED = _fixed()


@pytest.mark.parametrize("battle", FIXED.battles()[5::27], ids=lambda b: b["name"])
def test_battles_without_squads_are_as_they_were(battle, tmp_path):
    """Four of the 108 battles recorded before there was infantry; all of them:
    python tools/battle/fixed.py."""
    assert FIXED.play(battle, tmp_path) == json.loads(FIXED.RECORD.read_text(encoding="utf-8"))[battle["name"]]


def test_the_grids_outlive_a_round_and_nothing_else_does():
    world = World(1, load_catalog(), generate_arena(1), {}, {})
    held = route.grid(world), route.grid(world, True)
    world.physics.update({"lines": {}, 12345: "a body"})
    world.forget()
    assert list(world.physics) == ["grid", "grid of wheels"]
    assert (route.grid(world), route.grid(world, True)) == held
