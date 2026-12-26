"""What landing a branch on main needs, before anything is changed.

    python tools/landing.py BRANCH

Reads git only; merges, tests and pushes nothing. It says whether the merge has conflicts,
which files it touches outside their usual places, which checks those files call for, and whether
the merge would be exactly the tree the branch was tested on. In that case the branch's own runs of
the suite and of fixed.py hold for main as they are, and they need not be run again there
(docs/coordinator.md, "What saves time"); GitHub's tests still run after the push.
"""

from __future__ import annotations

import subprocess
import sys

SUITE = "the whole suite: & $env:FRONTLINES_PY -m pytest -q -n 6"
FIXED = "the fixed battles: & $env:FRONTLINES_PY tools/battle/fixed.py"
DRAWN = "the drawings: & $env:FRONTLINES_PY tools/battle/models/check.py, and look at the pictures"


def checks(paths: list[str]) -> list[str]:
    """The checks a merge that touches these files calls for, in the order they are run."""
    code = [p for p in paths if not p.endswith(".md")]
    out = []
    if code:
        out.append(SUITE)
    if any(p.startswith(("frontlines/battle/", "frontlines/data/battle.json", "tools/battle/fixed")) for p in code):
        out.append(FIXED)
    if any(p.startswith("viewer/battle/") for p in code):
        out.append(DRAWN)
    return out


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    branch = sys.argv[1]
    dirty = [line for line in git("status", "--porcelain").stdout.splitlines() if not line.endswith(".claude/agents/")]
    if dirty:
        print("the main checkout has changes of its own; leave those that are not yours alone:")
        print("\n".join("  " + line for line in dirty))
    merged = git("merge-tree", "--write-tree", "--name-only", "main", branch)
    lines = merged.stdout.splitlines()
    if merged.returncode != 0:
        print("conflicts, in:")
        print("\n".join("  " + line for line in lines[1:] if line.strip()))
        sys.exit(1)
    tree = lines[0].strip()
    paths = git("diff", "--name-only", f"main...{branch}").stdout.split()
    print(f"{len(paths)} files change, no conflicts")
    if any(p.startswith(".claude/agents/") for p in paths):
        print("  .claude/agents/ must never be committed")
    same = tree == git("rev-parse", f"{branch}^{{tree}}").stdout.strip()
    todo = checks(paths)
    if not todo:
        print("only docs change: no test is needed")
    elif same:
        print("the merge is exactly the tree the branch was tested on; if its report shows these passing on its last commit, they hold for main:")
    else:
        print("main has moved since the branch: run these on the merge, in main:")
    for check in todo:
        print("  " + check)
    if "docs/status.md" not in paths:
        print("the branch leaves docs/status.md as it is: bring it up to date in the merge if the change is one the owner should know of")


if __name__ == "__main__":
    main()
