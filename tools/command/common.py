"""Shared by the command playtest scripts (phase 6 stage A).

The scripts run from a scratch folder that holds them, copies of three naval tools and the frozen
package in ``pkg/`` (``batch.py`` makes one): ``naval_metrics.py``, ``naval_table.py`` and
``arms.py``. Run from ``tools/command/`` itself, they read the naval tools from ``tools/naval/``
(but still need a ``pkg/``)."""
import sys
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAVAL_FILES = {"metrics": "naval_metrics.py", "table": "naval_table.py", "arms": "arms.py"}


def use_pkg():
    """Put the frozen package copy first on the path (once)."""
    pkg = HERE / "pkg"
    if not (pkg / "frontlines").is_dir():
        raise SystemExit(f"no {pkg / 'frontlines'}: run batch.py, or copy frontlines/ into pkg/")
    if str(pkg) not in sys.path:
        sys.path.insert(0, str(pkg))


def naval(name):
    """A naval tool (metrics, table or arms) as a module, from the scratch copy or tools/naval/."""
    key = "naval_" + name
    if key in sys.modules:
        return sys.modules[key]
    for path in (HERE / NAVAL_FILES[name], HERE.parent / "naval" / f"{name}.py"):
        if path.exists():
            break
    else:
        raise ImportError(f"naval tool {name} not found beside {HERE} or in ../naval")
    spec = importlib.util.spec_from_file_location(key, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


def seeds_of(s):
    out = []
    for p in s.split(","):
        x, _, y = p.partition("-")
        out += range(int(x), int(y or x) + 1)
    return out
