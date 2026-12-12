"""batch.py SCRATCH [--rev=REV] [--only=NAME,...] [--list] [--prepare] [--procs=K]  (from the project root)

The command playtest (phase 6 stage A) in one command. Copies these scripts into SCRATCH, with
tools/naval's metrics.py, table.py and arms.py as naval_metrics.py, naval_table.py and arms.py, and
the package into SCRATCH/pkg: the working tree's (uncommitted changes included) or, with --rev,
that commit's (git archive). Then plays each job of JOBS with play.py (data/NAME.jsonl in SCRATCH)
and writes SCRATCH/report.txt: the tables, the paired comparisons and the token measurements.
--prepare only copies. Every job is played again from clean.

The plan_* jobs (seeds 42 and 7) carry --tokens, so tokens.py --games reads their briefing sizes.
On 4 cores (--procs=4, the default) one 1,080-game arm takes about 5 to 8 minutes.
"""
import sys, shutil, subprocess, time, hashlib
from pathlib import Path

WIDE = "101-160,201-260"
PLAN = "42,7"
JOBS = [  # name, arm, seeds, extra flags
    ("plan_nocommand", "nocommand", PLAN, ["--tokens"]),
    ("plan_command", "command", PLAN, ["--tokens"]),
    ("plan_paid", "paid", PLAN, ["--tokens"]),
    ("wide_nocommand", "nocommand", WIDE, []),
    ("wide_command", "command", WIDE, []),
    ("wide_paid", "paid", WIDE, []),
]
PLAN_NAMES = ["plan_nocommand", "plan_command", "plan_paid"]
WIDE_NAMES = ["wide_nocommand", "wide_command", "wide_paid"]
NAVAL = {"metrics.py": "naval_metrics.py", "table.py": "naval_table.py", "arms.py": "arms.py"}


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def prepare(scratch: Path, rev=None):
    here = Path(__file__).resolve().parent
    scratch.mkdir(parents=True, exist_ok=True)
    for f in here.glob("*.py"):
        shutil.copy2(f, scratch / f.name)
    for src, dst in NAVAL.items():
        shutil.copy2(here.parent / "naval" / src, scratch / dst)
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


def tables(scratch: Path, have):
    parts = []
    def run(*args):
        r = subprocess.run([sys.executable, *args], cwd=scratch, capture_output=True, text=True)
        parts.append(f"\n$ {' '.join(args)}\n" + r.stdout + (r.stderr if r.returncode else ""))
    for names in (PLAN_NAMES, WIDE_NAMES):
        names = [n for n in names if n in have]
        if names:
            run("table.py", *names)
    for base, others in (("wide_nocommand", ["wide_command"]), ("wide_command", ["wide_paid"]),
                         ("plan_nocommand", ["plan_command"]), ("plan_command", ["plan_paid"])):
        if base in have and all(o in have for o in others):
            run("table.py", base, *others, "--paired")
    names = [n for n in WIDE_NAMES if n in have]
    if names: run("table.py", *names, "--pairs")
    run("tokens.py", "1-60")
    toks = [n for n in PLAN_NAMES if n in have]
    if toks: run("tokens.py", "--games", *toks)
    return "".join(parts)


def main():
    if not Path("frontlines").is_dir(): raise SystemExit("run from the project root")
    scratch = Path(sys.argv[1]).resolve()
    only = next((x[7:].split(",") for x in sys.argv if x.startswith("--only=")), None)
    procs = next((x for x in sys.argv if x.startswith("--procs=")), "--procs=4")
    jobs = [j for j in JOBS if only is None or j[0] in only]
    if "--list" in sys.argv:
        for j in jobs: print(*j[:3], *j[3])
        return
    prepare(scratch, next((x[6:] for x in sys.argv if x.startswith("--rev=")), None))
    if "--prepare" in sys.argv: return
    t0 = time.time()
    for name, arm, seeds, extra in jobs:
        subprocess.run([sys.executable, "play.py", arm, seeds, f"--name={name}", procs, *extra],
                       cwd=scratch, check=True)
    print(f"all jobs {time.time() - t0:.0f} s", flush=True)
    have = {p.stem for p in (scratch / "data").glob("*.jsonl")}
    with open(scratch / "report.txt", "w") as out:
        out.write((scratch / "stamp.txt").read_text())
        out.write(tables(scratch, have))
    print("report:", scratch / "report.txt")


if __name__ == "__main__":
    main()
