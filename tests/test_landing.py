"""tools/landing.py: which checks a merge calls for."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("landing", ROOT / "tools" / "landing.py")
landing = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(landing)


def test_docs_alone_call_for_nothing():
    assert landing.checks(["docs/status.md", "CLAUDE.md"]) == []


def test_the_viewer_calls_for_the_suite_and_the_drawings_but_not_the_fixed_battles():
    assert landing.checks(["viewer/battle/tanks.js"]) == [landing.SUITE, landing.DRAWN]


def test_battle_rules_call_for_the_fixed_battles():
    assert landing.checks(["frontlines/data/battle.json", "docs/x.md"]) == [landing.SUITE, landing.FIXED]
    assert landing.checks(["frontlines/engine/combat.py"]) == [landing.SUITE]
