"""det.py ARM SEEDS [--resume=SEED:A:B:K,...]  (in the scratch folder, like play.py)

The determinism check of contracts 17.13 point 3 and 17.29 point 6, for the command arms (command,
paid, nocommand, and command+noadviser or paid+noadviser, the stage A game), and of phase 7 stage A
(contracts 18.13, A7) with +collapse and +peace, and of stage B (contracts 19.12 points 3 and 6, B6)
with +designs: command+collapse+peace+designs is today's default game.
command and paid seat an adviser on each side, as the command line does by default (stage B), so
both halves cover them. An arm without +collapse resumes with --no-collapse, one without +peace
with --no-peace, one without +designs with --no-designs, so the command line plays the game
play.py does:

1. Hash seeds: plays the 9 pairs on SEEDS twice with play.py --keep, in fresh processes with
   PYTHONHASHSEED 1 and then 2, the second time without the bombardment counterfactual
   (NAVAL_NO_WATCH), and compares every file of every run byte for byte.
2. Resume (--resume, default 42:aggressor:balanced:20 and 7:balanced:turtle:33): plays the game
   straight through the command line, then again interrupted after turn K (a KeyboardInterrupt in
   the turn callback, as Ctrl-C does: the run is left aborted) and resumed with `resume` in a fresh
   process under another PYTHONHASHSEED, and compares every turn file.
Prints the files that differ, and whether they differ beyond the seats' latency_s (leaders,
generals, advisers) and run.json's "created" time."""
import sys, os, json, shutil, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMFLAGS = {"command": [], "paid": ["--command-cost", "all"], "nocommand": ["--no-command"]}
PARTFLAGS = {"noadviser": ["--a-adviser", "none", "--b-adviser", "none"], "collapse": [], "peace": [],
             "designs": []}
OFF_UNLESS = {"collapse": "--no-collapse", "peace": "--no-peace",     # phase 7: on unless the flag
              "designs": "--no-designs"}


def arm_flags(arm):
    """The command line flags of an arm, or None when det.py cannot resume it through the CLI."""
    base, *parts = arm.split("+")
    if base not in ARMFLAGS or any(p not in PARTFLAGS for p in parts):
        return None
    return (ARMFLAGS[base] + [f for p in parts for f in PARTFLAGS[p]]
            + [flag for part, flag in OFF_UNLESS.items() if part not in parts])

INTERRUPT = """
import sys
sys.path.insert(0, {pkg!r})
from frontlines import cli
orig = cli._turn_line
def line(turn_file, *a, **k):
    if turn_file["state"]["turn"] >= {k}:
        raise KeyboardInterrupt
    return orig(turn_file, *a, **k)
cli._turn_line = line
sys.exit(cli.main({argv!r}))
"""
CLI = "import sys; sys.path.insert(0, {pkg!r}); from frontlines import cli; sys.exit(cli.main({argv!r}))"


def strip(p):
    t = json.loads(p.read_text(encoding="utf-8"))
    t.pop("created", None)
    for l in ((t.get("record") or {}).get("leaders") or {}).values():
        l.pop("latency_s", None)
    for staff in ((t.get("record") or {}).get("generals") or {}).values():
        for g in staff.values(): g.pop("latency_s", None)
    for a in ((t.get("record") or {}).get("advisers") or {}).values():
        if isinstance(a, dict): a.pop("latency_s", None)
    return t


def compare(a, b, label, only_turns=False):
    pick = (lambda p: p.parent.name == "turns") if only_turns else (lambda p: True)
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file() and pick(p))
    other = sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file() and pick(p))
    diff = [f for f in files if f not in other or (a / f).read_bytes() != (b / f).read_bytes()]
    diff += [f for f in other if f not in files]
    semantic = [f for f in diff if f.suffix != ".json" or not (b / f).exists() or not (a / f).exists()
                or strip(a / f) != strip(b / f)]
    turns = [f for f in diff if f.parent.name == "turns"]
    print(f"{label}: {len(files)} files ({sum(f.parent.name == 'turns' for f in files)} turn files), "
          f"{len(diff)} differ in bytes ({len(turns)} turn files), {len(semantic)} beyond latency_s and created",
          flush=True)
    for f in semantic[:10]: print("  ", f)
    return not semantic


def hash_seeds(arm, seeds):
    sub = arm.replace("=", "").replace("+", "_")
    out = []
    for k, env in ((1, {}), (2, {"NAVAL_NO_WATCH": "1"})):
        runs = HERE / "runs" / sub
        if runs.exists(): shutil.rmtree(runs)
        e = {**os.environ, "PYTHONHASHSEED": str(k), **env}
        subprocess.run([sys.executable, "play.py", arm, seeds, "--keep", f"--name=det_{sub}_{k}"],
                       cwd=HERE, env=e, check=True)
        dst = HERE / f"det_{sub}_{k}"
        if dst.exists(): shutil.rmtree(dst)
        runs.rename(dst); out.append(dst)
    return compare(*out, f"{arm} {seeds}, PYTHONHASHSEED 1 vs 2")


def resume(arm, seed, a, b, k):
    root = HERE / "det_resume" / arm.replace("+", "_")
    if root.exists(): shutil.rmtree(root)
    root.mkdir(parents=True)
    pkg = str(HERE / "pkg")
    base = ["run", "--seed", str(seed), "--a", "scripted:" + a, "--b", "scripted:" + b, "--turns", "60",
            "--runs-dir", str(root)] + arm_flags(arm)
    def py(code, hs):
        return subprocess.run([sys.executable, "-c", code], cwd=HERE, capture_output=True, text=True,
                              env={**os.environ, "PYTHONHASHSEED": str(hs)})
    r1 = py(CLI.format(pkg=pkg, argv=base + ["--run-id", "straight", "--quiet"]), 1)
    r2 = py(INTERRUPT.format(pkg=pkg, k=k, argv=base + ["--run-id", "resumed"]), 2)
    man = json.loads((root / "resumed" / "run.json").read_text(encoding="utf-8"))
    stopped = (man.get("status"), man.get("latest_turn"), man.get("abort_reason"))
    r3 = py(CLI.format(pkg=pkg, argv=["resume", "resumed", "--runs-dir", str(root), "--quiet"]), 3)
    end = json.loads((root / "straight" / "run.json").read_text(encoding="utf-8"))
    print(f"{arm} seed {seed} {a}-{b}: straight exit {r1.returncode} ({end['status']}, turn {end['latest_turn']}); "
          f"interrupted exit {r2.returncode} at {stopped}; resume exit {r3.returncode}", flush=True)
    if r1.returncode or r3.returncode:
        print(r1.stderr[-2000:], r3.stderr[-2000:])
    return compare(root / "straight", root / "resumed", f"  {arm} seed {seed} resumed after turn {k}",
                   only_turns=True)


def main():
    arm, seeds = sys.argv[1], sys.argv[2]
    spec = next((x[9:] for x in sys.argv if x.startswith("--resume=")),
                "42:aggressor:balanced:20,7:balanced:turtle:33")
    ok = hash_seeds(arm, seeds)
    if arm_flags(arm) is not None:
        for item in filter(None, spec.split(",")):
            s, a, b, k = item.split(":")
            ok &= resume(arm, int(s), a, b, int(k))
    print("determinism:", "same" if ok else "DIFFERENT")


if __name__ == "__main__":
    main()
