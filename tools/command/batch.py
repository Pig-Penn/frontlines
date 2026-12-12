"""batch.py SCRATCH [--stage=a|b|e|d] [--rev=REV] [--only=NAME,...] [--list] [--prepare] [--report]
           [--procs=K]  (from the project root)

The command playtest (phase 6 stages A and B) in one command. Copies these scripts into SCRATCH, with
tools/naval's metrics.py, table.py and arms.py as naval_metrics.py, naval_table.py and arms.py, and
the package into SCRATCH/pkg: the working tree's (uncommitted changes included) or, with --rev,
that commit's (git archive). Then plays each job of JOBS with play.py (data/NAME.jsonl in SCRATCH)
and writes SCRATCH/report.txt: the tables, the paired comparisons and the token measurements.
--prepare only copies; --report only writes report.txt from the jobs already played (no copy, no
play). Every job is played again from clean.

--stage=e is phase 7 stage A's (contracts 18.12 fixed point 7, 18.14, A7): the default game of phase 6
(`command`, both endings off, the control), with collapse (`command+collapse`, as --no-peace) and
with both (`command+collapse+peace`, today's default), every job with --tokens (the leader's loop
need in play), and tools/endings/ends.py's projection of the control's games compared game by game
with each arm (ends.py is copied too).

--stage=d is phase 7 stage B's (contracts 19.12, 19.13's B6): stage A's default game
(`command+collapse+peace`, played with --no-designs, the control) against today's default
(`command+collapse+peace+designs`), every job with --tokens; the report adds the DES rows, the
paired comparison and `ends.py cross` from the control's outcome types to the designs arm's.

--stage=b (the default) is stage B's playtest (contracts 17.30, B8): four arms, each on the plan's
seeds and the wide set: the stage A game (advisers none, the control), the default game (free
scripted advisers), paid (--command-cost all: generals and advisers pay) and paid with advisers
none. --stage=a is stage A's (no command, command, paid), its command arms now played with
advisers none (`+noadviser`), the stage A game.

The plan_* jobs (seeds 42 and 7) carry --tokens, so tokens.py --games reads their briefing sizes.
On 4 cores (--procs=4, the default) one 1,080-game arm takes about 4 to 8 minutes, so a run that
must stay under 10 minutes plays one wide job per call (--only=NAME), then --report.
"""
import sys, shutil, subprocess, time, hashlib
from pathlib import Path

WIDE = "101-160,201-260"
PLAN = "42,7"
STAGES = {
    # Stage A (phase 6 stage A findings): its command arms are the stage A game, advisers none.
    "a": {"arms": [("nocommand", "nocommand"), ("command", "command+noadviser"), ("paid", "paid+noadviser")],
          "paired": [("nocommand", "command"), ("command", "paid")], "same": [], "tokens": []},
    # Stage B (contracts 17.30, B8): the stage A game is the control; free advisers must leave every
    # game as it was (fixed point 3, --same); the paid arms differ by the adviser's upkeep.
    "b": {"arms": [("stagea", "command+noadviser"), ("advisers", "command"),
                   ("stagea_paid", "paid+noadviser"), ("advisers_paid", "paid")],
          "paired": [("stagea", "advisers"), ("stagea_paid", "advisers_paid"), ("stagea", "stagea_paid"),
                     ("advisers", "advisers_paid")],
          "same": [("stagea", "advisers")],
          "tokens": [("stagea", None), ("advisers", "stagea"), ("stagea_paid", None),
                     ("advisers_paid", "stagea_paid")]},
    # Phase 7 stage A (contracts 18.12 fixed point 7, 18.14): the control is phase 6's game; the
    # wide jobs carry --tokens too, for the leader's loop need in play; ``project`` compares each
    # arm with the control's games worked out under its rules (ends.py project ... --against).
    "e": {"arms": [("phase6", "command"), ("collapse", "command+collapse"), ("endings", "command+collapse+peace")],
          "paired": [("phase6", "collapse"), ("collapse", "endings"), ("phase6", "endings")],
          "same": [], "tokens": [("phase6", None), ("collapse", None), ("endings", None)],
          "wide_tokens": True,
          "project": [("phase6", "collapse", ["--no-peace"]), ("phase6", "endings", [])]},
    # Phase 7 stage B (contracts 19.12, B6): stage A's default game is the control (as
    # --no-designs), today's default the other arm; ``cross`` lists outcome type to type.
    "d": {"arms": [("endings", "command+collapse+peace"), ("designs", "command+collapse+peace+designs")],
          "paired": [("endings", "designs")], "same": [],
          "tokens": [("endings", None), ("designs", "endings")], "wide_tokens": True,
          "cross": [("endings", "designs")]},
}


def jobs_of(stage):
    """name, arm, seeds, extra flags: the plan's seeds (with tokens), then the wide set."""
    arms = STAGES[stage]["arms"]
    wide = ["--tokens"] if STAGES[stage].get("wide_tokens") else []
    return ([(f"plan_{n}", arm, PLAN, ["--tokens"]) for n, arm in arms] +
            [(f"wide_{n}", arm, WIDE, wide) for n, arm in arms])


JOBS = jobs_of("b")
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
    shutil.copy2(here.parent / "endings" / "ends.py", scratch / "ends.py")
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


def tables(scratch: Path, have, stage="b"):
    parts = []
    def run(*args):
        r = subprocess.run([sys.executable, *args], cwd=scratch, capture_output=True, text=True)
        parts.append(f"\n$ {' '.join(args)}\n" + r.stdout + (r.stderr if r.returncode else ""))
    S = STAGES[stage]; arms = [n for n, _ in S["arms"]]
    for pre in ("plan_", "wide_"):
        names = [pre + n for n in arms if pre + n in have]
        if names:
            run("table.py", *names)
    for pre in ("wide_", "plan_"):
        for base, other in S["same"]:
            if pre + base in have and pre + other in have:
                run("table.py", pre + base, pre + other, "--same")
        for base, other in S["paired"]:
            if pre + base in have and pre + other in have:
                run("table.py", pre + base, pre + other, "--paired")
    names = [f"wide_{n}" for n in arms if f"wide_{n}" in have]
    if names: run("table.py", *names, "--pairs")
    for pre in ("plan_", "wide_"):
        for base, other, flags in S.get("project", []):
            if pre + base in have and pre + other in have:
                run("ends.py", "project", f"data/{pre}{base}.jsonl", *flags, f"--against=data/{pre}{other}.jsonl")
        for base, other in S.get("cross", []):
            if pre + base in have and pre + other in have:
                run("ends.py", "cross", f"data/{pre}{base}.jsonl", f"data/{pre}{other}.jsonl")
    run("tokens.py", "1-60")
    for pre in ("plan_", "wide_") if S.get("wide_tokens") else ("plan_",):
        for n, base in S["tokens"] or [(n, None) for n in arms]:
            if f"{pre}{n}" in have:
                run("tokens.py", "--games", f"{pre}{n}", *([f"--base={pre}{base}"] if base and f"{pre}{base}" in have else []))
    return "".join(parts)


def main():
    if not Path("frontlines").is_dir(): raise SystemExit("run from the project root")
    scratch = Path(sys.argv[1]).resolve()
    stage = next((x[8:] for x in sys.argv if x.startswith("--stage=")), "b")
    if stage not in STAGES: raise SystemExit(f"--stage must be one of {sorted(STAGES)}")
    only = next((x[7:].split(",") for x in sys.argv if x.startswith("--only=")), None)
    procs = next((x for x in sys.argv if x.startswith("--procs=")), "--procs=4")
    jobs = [j for j in jobs_of(stage) if only is None or j[0] in only]
    if "--list" in sys.argv:
        for j in jobs: print(*j[:3], *j[3])
        return
    if "--report" not in sys.argv:
        prepare(scratch, next((x[6:] for x in sys.argv if x.startswith("--rev=")), None))
        if "--prepare" in sys.argv: return
        t0 = time.time()
        for name, arm, seeds, extra in jobs:
            subprocess.run([sys.executable, "play.py", arm, seeds, f"--name={name}", procs, *extra],
                           cwd=scratch, check=True)
            with open(scratch / "stamps.txt", "a") as log:     # which package played which job
                log.write(f"{name}: " + (scratch / "stamp.txt").read_text())
        print(f"all jobs {time.time() - t0:.0f} s", flush=True)
    names = {j[0] for j in jobs_of(stage)}
    have = {p.stem for p in (scratch / "data").glob("*.jsonl")} & names
    stamps = {}
    if (scratch / "stamps.txt").exists():
        for line in (scratch / "stamps.txt").read_text().splitlines():
            job, _, stamp = line.partition(": ")
            stamps[job] = stamp
    with open(scratch / "report.txt", "w") as out:
        out.write((scratch / "stamp.txt").read_text())
        mixed = {stamps[n].rpartition("sha256 ")[2] for n in have if n in stamps}
        out.write("".join(f"  {n}: {stamps[n]}\n" for n in sorted(have) if n in stamps))
        if len(mixed) > 1:
            out.write(f"WARNING: the jobs were played on {len(mixed)} different packages\n")
        out.write(tables(scratch, have, stage))
    print("report:", scratch / "report.txt")


if __name__ == "__main__":
    main()
