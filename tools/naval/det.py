"""det.py ARM SEEDS  (run in the scratch folder, like play.py)

Determinism check: plays the 9 pairs on SEEDS twice with play.py --keep, in fresh processes with
PYTHONHASHSEED 1 and then 2, the second time without play.py's bombardment counterfactual
(NAVAL_NO_WATCH), and compares every file of every run byte for byte. Prints the files that differ,
and whether they differ only in the leaders' latency_s (or run.json's "created" time)."""
import sys, os, json, shutil, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent


def strip(p):
    t = json.loads(p.read_text(encoding="utf-8"))
    t.pop("created", None)                     # run.json's wall-clock time of creation
    for l in ((t.get("record") or {}).get("leaders") or {}).values():
        l.pop("latency_s", None)
    return t


def main():
    arm, seeds = sys.argv[1], sys.argv[2]
    sub = arm.replace("=", "").replace("+", "_")
    out = []
    for k, env in ((1, {}), (2, {"NAVAL_NO_WATCH": "1"})):
        runs = HERE / "runs" / sub
        if runs.exists(): shutil.rmtree(runs)
        e = {**os.environ, "PYTHONHASHSEED": str(k), **env}
        subprocess.run([sys.executable, "play.py", arm, seeds, "--keep", f"--name=det_{sub}_{k}"], cwd=HERE, env=e, check=True)
        dst = HERE / f"det_{sub}_{k}"
        if dst.exists(): shutil.rmtree(dst)
        runs.rename(dst); out.append(dst)
    a, b = out
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
    other = sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file())
    diff = [f for f in files if f not in other or (a / f).read_bytes() != (b / f).read_bytes()]
    diff += [f for f in other if f not in files]
    semantic = [f for f in diff if f.suffix != ".json" or not (b / f).exists() or not (a / f).exists() or strip(a / f) != strip(b / f)]
    turns = [f for f in diff if f.parent.name == "turns"]
    print(f"{arm} {seeds}: {len(files)} files ({sum(f.parent.name == 'turns' for f in files)} turn files), "
          f"{len(diff)} differ in bytes ({len(turns)} turn files), {len(semantic)} beyond latency_s and created")
    for f in semantic[:10]: print("  ", f)


if __name__ == "__main__":
    main()
