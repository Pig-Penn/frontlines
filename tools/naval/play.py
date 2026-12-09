"""play.py ARM SEEDS [--name=N] [--keep] [--noTT] [--procs=K]  -> data/N.jsonl (one line a game).

Uses the frozen package copy in pkg/. A game that raises gives a line with "error" (its traceback)
instead of measurements, so one crash does not stop a batch; table.py counts and skips those lines."""
import sys, json, shutil, dataclasses, os, time, copy, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pkg"))
from concurrent.futures import ProcessPoolExecutor
STR = ("aggressor", "balanced", "turtle")
DEFAULTS = {"regions": 30, "start": "1918-01", "fog": True, "tech": True}
BOMB = []          # bombardment counterfactuals of the game being played (see watch_bombard)


def setup_arm(arm):
    """Patch the copied package for an arm. Returns (catalog-dict editors, settings). Parts joined by '+'."""
    import frontlines.leaders.scripted as S
    edits, cfg = [], dict(DEFAULTS)
    for part in arm.split("+"):
        k, _, v = part.partition("=")
        if part in ("navy", "nonavy") or part.startswith("bs="): continue
        if k == "nolands":                       # leaders keep fleets home, never land
            for s in ("aggressor", "balanced"):
                S.SEA_STYLES[s] = dataclasses.replace(S.SEA_STYLES[s], lands=False)
        elif k == "nohunt":
            S.SEA_STYLES["aggressor"] = dataclasses.replace(S.SEA_STYLES["aggressor"], hunts=False)
        elif k == "nobuy":                       # leaders never buy ships
            S._Planner._buy_ship = lambda self, *a: None
        elif k == "lam": edits.append(lambda c, v=float(v): c["rules"].__setitem__("landing_attack_mult", v))
        elif k.startswith("rule."): edits.append(lambda c, k=k[5:], v=float(v): c["rules"].__setitem__(k, v))
        elif k.startswith("ship."):
            _, t, f = k.split("."); edits.append(lambda c, t=t, f=f, v=float(v): c["ships"][t].__setitem__(f, int(v) if v == int(v) else v))
        elif k.startswith("style."):
            _, s, f = k.split("."); cur = getattr(S.SEA_STYLES[s], f)
            S.SEA_STYLES[s] = dataclasses.replace(S.SEA_STYLES[s], **{f: type(cur)(float(v))})
        elif k.startswith("const."): setattr(S, k[6:], type(getattr(S, k[6:]))(float(v)))
        else:
            import arms; arms.apply(k, v, S, edits, cfg)
    watch_bombard()
    return edits, cfg


def watch_bombard():
    """Measure each bombarded assault a second time without its shells, on copies of the units and
    of the random stream, then fight it for real untouched: BOMB gets one entry a bombarded battle
    (who bombarded, whether the attacker won, whether it would have won without the shells)."""
    import frontlines.engine.movement as M
    if getattr(M, "_watched", False) or os.environ.get("NAVAL_NO_WATCH"): return
    real = M.resolve_battle
    def resolve(attackers, defenders, region, catalog, rng, kind, *a, bombard=None, **kw):
        if bombard and kind == "assault":
            r2 = type(rng)(); r2.setstate(rng.getstate())
            cf = real(copy.deepcopy(attackers), copy.deepcopy(defenders), region, catalog, r2, kind, *a, **kw)
            res = real(attackers, defenders, region, catalog, rng, kind, *a, bombard=bombard, **kw)
            att = attackers[0].nation if attackers else None
            BOMB.append({"att": att in bombard, "def": any(n != att for n in bombard),
                         "won": res.attacker_won, "won_without": cf.attacker_won})
            return res
        return real(attackers, defenders, region, catalog, rng, kind, *a, bombard=bombard, **kw)
    M.resolve_battle = resolve
    M._watched = True


def game(job):
    try:
        return play_one(job)
    except Exception:
        arm, seed, a, b, keep = job
        return {"error": traceback.format_exc(), "seed": seed, "a": a, "b": b, "arm": arm}


def play_one(job):
    arm, seed, a, b, keep = job
    edits, cfg = setup_arm_once(arm)
    from frontlines.model import Catalog, load_default_catalog, Settings
    from frontlines.mapgen import generate_map
    from frontlines.runner import create_run, run_game
    from frontlines.leaders.base import make_leader
    from metrics import analyse
    navy = "nonavy" not in arm.split("+")
    bs = [p for p in arm.split("+") if p.startswith("bs=")]
    play_seed = seed if not bs else seed + 100000 * int(bs[0][3:])   # same map, other battle luck
    gm = generate_map(seed, cfg["regions"], geography=True, economy=True, navy=navy)
    cat = load_default_catalog()
    if edits:
        d = cat.to_dict()
        for e in edits: e(d)
        cat = Catalog.from_dict(d)
    st = Settings(seed=play_seed, max_turns=60, unit_cap=40, deadline_s=120.0, fog=cfg["fog"], memory=cfg["fog"],
                  economy=True, supply=True, tech=cfg["tech"], navy=navy, start_date=cfg["start"], months_per_turn=1)
    n1, n2 = gm.nations[0].id, gm.nations[1].id
    root = HERE / ("runs" if keep else "tmp") / arm.replace("=", "").replace("+", "_")
    rid = f"s{seed}-{a}-{b}"
    if (root / rid).exists(): shutil.rmtree(root / rid)
    specs = specs_from_cli(a, b, n1, n2)
    rd = create_run(root, rid, gm, cat, st, specs)
    mem = {}
    del BOMB[:]
    if not keep:
        import frontlines.storage as st_
        old_write = st_.RunDir.write_turn if not hasattr(st_, "_old") else st_._old
        st_._old = old_write
        def write(self, state, record, beliefs=None, workspaces=None):
            mem[state.turn] = json.loads(json.dumps(st_.make_turn_file(state, record, beliefs, workspaces)))
        st_.RunDir.write_turn = write
    mf = run_game(rd, {n: make_leader(specs[n], n, play_seed) for n in sorted(specs)}, on_turn=lambda t: None)
    if not keep:
        st_.RunDir.write_turn = old_write
        mem[0] = rd.read_turn(0); turns = [mem[i] for i in range(len(mem))]
    else: turns = read_all(rd)
    c = rd.load_catalog()
    m = analyse(gm, c, turns, {n1: a, n2: b}, bombard_cf=list(BOMB))
    m.update(seed=seed, a=a, b=b, arm=arm, status=mf.get("status"), regions=cfg["regions"], start=cfg["start"])
    if not keep: shutil.rmtree(rd.path, ignore_errors=True)
    return m

def read_all(rd):
    return [rd.read_turn(i) for i in range(len(list(rd.turns_path.glob("turn_*.json"))))]

def specs_from_cli(a, b, n1, n2):
    from frontlines.cli import parse_leader_spec
    return {n1: parse_leader_spec("scripted:" + a), n2: parse_leader_spec("scripted:" + b)}

_E = {}
def setup_arm_once(arm):
    if arm not in _E:
        assert not _E, "one arm a process"
        _E[arm] = setup_arm(arm)
    return _E[arm]

def seeds_of(s):
    out = []
    for p in s.split(","):
        x, _, y = p.partition("-"); out += range(int(x), int(y or x) + 1)
    return out

def run(arm, seeds, name=None, keep=False, noTT=False, procs=10):
    pairs = [(a, b) for a in STR for b in STR]
    if noTT: pairs.remove(("turtle", "turtle"))
    jobs = [(arm, s, a, b, keep) for s in seeds for a, b in pairs]
    (HERE / "data").mkdir(exist_ok=True)
    f = HERE / "data" / f"{(name or arm).replace('=', '').replace('+', '_')}.jsonl"
    t0 = time.time(); errors = 0
    with ProcessPoolExecutor(procs) as ex, open(f, "w") as h:
        for m in ex.map(game, jobs, chunksize=3):
            errors += "error" in m
            h.write(json.dumps(m) + "\n")
    print(arm, len(jobs), "games", round(time.time() - t0, 1), "s ->", f, f"({errors} crashed)" if errors else "", flush=True)
    return f

if __name__ == "__main__":
    arm, seeds = sys.argv[1], seeds_of(sys.argv[2])
    name = next((x[7:] for x in sys.argv if x.startswith("--name=")), arm)
    procs = int(next((x[8:] for x in sys.argv if x.startswith("--procs=")), 10))
    run(arm, seeds, name, "--keep" in sys.argv, "--noTT" in sys.argv, procs)
