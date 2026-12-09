"""batch.py SCRATCH [--rev=REV] [--only=NAME,...] [--list]  (run from the project root)

The stage B playtest in one command. Copies these scripts into SCRATCH and the package into
SCRATCH/pkg: the working tree's (uncommitted changes included), or with --rev that commit's
(git archive). Prints the commit and whether the tree is dirty, then plays each job below in turn with play.py (data/NAME.jsonl in SCRATCH) and
writes SCRATCH/report.txt (the tables of table.py). A job already done for the same package is
played again: every run starts clean.
"""
import sys, os, shutil, subprocess, time, hashlib
from pathlib import Path

WIDE = "101-160,201-260"
HALF = "101-130"
PLAN = "42,7"
JOBS = [  # name, arm, seeds
    ("plan_navy", "navy", PLAN), ("plan_nonavy", "nonavy", PLAN),
    ("wide_nonavy", "nonavy", WIDE), ("wide_stagea", "navy+stagea", WIDE), ("wide_navy", "navy", WIDE),
    ("wide_noisl", "navy+noisl", WIDE), ("wide_noinc", "navy+noinc", WIDE),
    ("wide_nobomb", "navy+nobomb", WIDE), ("wide_nonaval", "navy+nonaval", WIDE),
    ("wide_r34", "navy+regions=34", WIDE), ("wide_noisl_r26", "navy+noisl+regions=26", WIDE),
    ("half_d1935", "navy+date=1935", HALF), ("half_d1941", "navy+date=1941", HALF),
    ("half_d1941_nonaval", "navy+nonaval+date=1941", HALF),
    ("half_d1941_navalfirst", "navy+navalfirst=3+date=1941", HALF),
    ("half_d1941_navalfirst_nonaval", "navy+nonaval+navalfirst=3+date=1941", HALF),
]
MAIN = ["plan_nonavy", "plan_navy", "wide_nonavy", "wide_stagea", "wide_navy", "wide_noisl", "wide_noinc",
        "wide_nobomb", "wide_nonaval"]
ISLES = ["wide_navy", "wide_noisl_r26", "wide_r34", "wide_noisl", "wide_stagea"]
LATE = ["half_d1935", "half_d1941", "half_d1941_nonaval", "half_d1941_navalfirst", "half_d1941_navalfirst_nonaval"]


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def prepare(scratch: Path, rev=None):
    here = Path(__file__).resolve().parent
    scratch.mkdir(parents=True, exist_ok=True)
    for f in here.glob("*.py"):
        shutil.copy2(f, scratch / f.name)
    pkg = scratch / "pkg" / "frontlines"
    if pkg.exists(): shutil.rmtree(pkg)
    if rev:
        pkg.parent.mkdir(exist_ok=True)
        tar = subprocess.run(["git", "archive", rev, "frontlines"], capture_output=True, check=True).stdout
        import tarfile, io
        tarfile.open(fileobj=io.BytesIO(tar)).extractall(pkg.parent)
    else:
        shutil.copytree("frontlines", pkg, ignore=shutil.ignore_patterns("__pycache__"))
    h = hashlib.sha256()
    for p in sorted(pkg.rglob("*")):
        if p.is_file(): h.update(p.relative_to(pkg).as_posix().encode()); h.update(p.read_bytes())
    stamp = (f"package from {'commit ' + git('rev-parse', '--short', rev) if rev else 'working tree'}; "
             f"HEAD {git('rev-parse', '--short', 'HEAD')}, package tree "
             f"{'DIRTY' if git('status', '--porcelain', '--', 'frontlines') else 'clean'}, "
             f"package sha256 {h.hexdigest()[:12]}")
    (scratch / "stamp.txt").write_text(stamp + "\n")
    print(stamp, flush=True)


def main():
    if not Path("frontlines").is_dir(): raise SystemExit("run from the project root")
    scratch = Path(sys.argv[1]).resolve()
    only = next((x[7:].split(",") for x in sys.argv if x.startswith("--only=")), None)
    jobs = [j for j in JOBS if only is None or j[0] in only]
    if "--list" in sys.argv:
        for j in jobs: print(*j)
        return
    prepare(scratch, next((x[6:] for x in sys.argv if x.startswith("--rev=")), None))
    t0 = time.time()
    for name, arm, seeds in jobs:
        subprocess.run([sys.executable, "play.py", arm, seeds, f"--name={name}"], cwd=scratch, check=True)
    print(f"all jobs {time.time() - t0:.0f} s", flush=True)
    have = {p.stem for p in (scratch / "data").glob("*.jsonl")}
    with open(scratch / "report.txt", "w") as out:
        out.write((scratch / "stamp.txt").read_text())
        for names, flag in ((MAIN, ""), (ISLES, ""), (LATE, ""), (["wide_navy", "wide_stagea", "wide_nonavy"], "--pairs"),
                            (["wide_navy"] + [n for n in dict.fromkeys(MAIN + ISLES) if n.startswith("wide_") and n != "wide_navy"], "--paired"),
                            (["half_d1941_nonaval", "half_d1941", "half_d1941_navalfirst"], "--paired")):
            names = [n for n in names if n in have]
            if names:
                r = subprocess.run([sys.executable, "table.py", *names, *([flag] if flag else [])], cwd=scratch,
                                   capture_output=True, text=True, check=True)
                out.write("\n" + r.stdout)
    print("report:", scratch / "report.txt")


if __name__ == "__main__":
    main()
