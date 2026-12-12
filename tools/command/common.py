"""Shared by the command playtest scripts (phase 6 stage A; phase 7 adds the ENDINGS and design
measures).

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


# Phase 7 stage A (contracts 18.7, 18.14): what play.py --tokens measures of a leader's situation.
LAPSED = (" offer of peace lapsed", " offer to surrender lapsed")


def endings_chars(text):
    """The ENDINGS block's characters, its heading and the blank line after it included, as
    tests/test_endings_briefing_budget.endings_tokens counts them before dividing; 0 without one."""
    lines = text.split("\n")
    if "ENDINGS" not in lines:
        return 0
    start = lines.index("ENDINGS")
    end = lines.index("", start) if "" in lines[start:] else len(lines) - 1
    return len("\n".join(lines[start:end + 1]) + "\n")


def lapse_lines(text):
    """The lines of a situation text that report a lapsed offer (briefing._event_line's wordings)."""
    return sum(any(w in line for w in LAPSED) for line in text.split("\n"))


# Phase 7 stage B (contracts 19.7): the design sections of a situation text.
DESIGN_HEADINGS = ("YOUR DESIGNS (", "ENEMY DESIGNS SEEN (", "ENEMY DESIGNS (", "DESIGNS (id ")


def design_chars(text):
    """The characters of a situation text's design sections, each with its heading and the blank
    line after it (a leader's or adviser's YOUR DESIGNS and ENEMY DESIGNS [SEEN], a general's
    DESIGNS), as tests/test_designs_briefing_budget.py counts them before dividing; 0 with none."""
    lines = text.split("\n")
    total = 0
    for i, line in enumerate(lines):
        if line.startswith(DESIGN_HEADINGS):
            end = lines.index("", i) if "" in lines[i:] else len(lines) - 1
            total += len("\n".join(lines[i:end + 1]) + "\n")
    return total
