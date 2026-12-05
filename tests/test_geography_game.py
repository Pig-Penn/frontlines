"""A whole scripted game on a geography map: deterministic, resumable, with
river crossings in its battles (contracts section 9)."""
from __future__ import annotations

import json

import pytest

from frontlines.leaders.base import make_leader
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog
from frontlines.runner import create_run, run_game
from frontlines.storage import RunDir

SEED = 2
REGIONS = 16
TURNS = 20


def play(root, on_turn=None):
    game_map = generate_map(SEED, REGIONS, geography=True)
    settings = Settings(seed=SEED, max_turns=TURNS, fog=True, memory=True)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": "aggressor"},
             second: {"kind": "scripted", "strategy": "balanced"}}
    run_dir = create_run(root, "game", game_map, load_default_catalog(), settings, specs)
    leaders = {nid: make_leader(spec, nid, SEED) for nid, spec in specs.items()}
    return run_dir, run_game(run_dir, leaders, on_turn=on_turn)


def test_a_geography_game_is_byte_identical_after_a_resume_and_has_river_battles(tmp_path):
    whole, _ = play(tmp_path / "one")
    names = [p.name for p in sorted(whole.turns_path.iterdir())]
    assert len(names) > 15

    river_battles = 0
    for path in sorted(whole.turns_path.iterdir()):
        events = json.loads(path.read_text(encoding="utf-8"))["record"]["events"]
        river_battles += sum(1 for e in events
                             if e.get("type") == "battle" and e.get("river") is True)
    assert river_battles > 0

    def interrupt(turn_file):
        if turn_file["turn"] == 10:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        play(tmp_path / "two", on_turn=interrupt)
    broken = RunDir(tmp_path / "two" / "game")
    assert broken.read_manifest()["latest_turn"] == 10
    run_game(broken, {n["id"]: make_leader(n["leader"], n["id"], SEED)
                      for n in broken.read_manifest()["nations"]})
    assert [p.name for p in sorted(broken.turns_path.iterdir())] == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() == \
            (whole.turns_path / name).read_bytes(), name
