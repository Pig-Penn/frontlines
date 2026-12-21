"""battle/maths.py is right, and the battle code keeps to the rules that make it
the same on every platform (battle contracts 1.2)."""

import ast
import math
from pathlib import Path

import pytest

from frontlines.battle import maths

BATTLE = Path(maths.__file__).resolve().parent
EXACT = {"sqrt", "floor", "ceil", "fabs", "isfinite", "inf"}


def test_trigonometry_matches_the_c_library():
    for i in range(-4000, 4001):
        angle = i * 0.0031
        assert maths.sin(angle) == pytest.approx(math.sin(angle), abs=1e-11)
        assert maths.cos(angle) == pytest.approx(math.cos(angle), abs=1e-11)
        y, x = math.sin(angle) * 3, math.cos(angle) * 3
        assert maths.atan2(y, x) == pytest.approx(math.atan2(y, x), abs=1e-11)
    for i in range(-100, 101):
        assert maths.asin(i / 100) == pytest.approx(math.asin(i / 100), abs=1e-11)
        assert maths.acos(i / 100) == pytest.approx(math.acos(i / 100), abs=1e-11)
    assert maths.atan2(0.0, 0.0) == 0.0


def test_wrap():
    assert maths.wrap(3 * math.pi / 2) == pytest.approx(-math.pi / 2)
    assert maths.wrap(-7.0) == pytest.approx(-7.0 + 2 * math.pi)


def test_rotations():
    q = maths.quat_axis([0.0, 0.0, 1.0], math.pi / 2)      # a quarter turn to the left
    forward, left, up = maths.axes(q)
    assert forward == pytest.approx([0, 1, 0], abs=1e-12)
    assert left == pytest.approx([-1, 0, 0], abs=1e-12)
    assert up == pytest.approx([0, 0, 1], abs=1e-12)
    tilt = maths.quat_axis([0.0, 1.0, 0.0], -0.3)          # nose up
    both = maths.quat_mul(q, tilt)
    frame = maths.axes(both)
    assert frame[0][2] == pytest.approx(math.sin(0.3))
    v = [1.0, -2.0, 0.5]
    assert maths.to_body(frame, maths.to_world(frame, v)) == pytest.approx(v)


@pytest.mark.parametrize("path", sorted(BATTLE.glob("*.py")), ids=lambda p: p.name)
def test_only_exact_arithmetic(path):
    """No system trigonometry, no ``**``, no ``sum()``, no ``gauss()``."""
    bad = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            bad.append(f"{line}: **")
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Pow):
            bad.append(f"{line}: **=")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in ("sum", "pow"):
            bad.append(f"{line}: {node.func.id}()")
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id == "math" and node.attr not in EXACT:
            bad.append(f"{line}: math.{node.attr}")
        elif isinstance(node, ast.ImportFrom) and node.module == "math":
            bad += [f"{line}: from math import {a.name}" for a in node.names if a.name not in EXACT]
        elif isinstance(node, ast.Attribute) and node.attr in (
                "gauss", "normalvariate", "triangular", "expovariate"):
            bad.append(f"{line}: .{node.attr}")
    assert not bad, f"{path.name}: {bad}"
