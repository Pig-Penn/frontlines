"""play.py ARM SEEDS [--name=N] [--keep] [--noTT] [--procs=K] [--tokens]  -> data/N.jsonl

The command playtest's player (phase 6 stages A and B): the 9 ordered scripted pairs on each seed,
60 turns, all rules on, 30 regions, one line of measurements a game (the naval metrics plus ``cmd``
and ``adv``, see metrics.py). Uses the frozen package copy in pkg/ (see common.py and batch.py).

ARM is one of
  nocommand   --no-command: the naval step's game
  command     the default: command on, both sides' generals and advisers scripted on the leader's
              spec, free (--command-cost claude, which charges no scripted seat)
  paid        --command-cost all: the same, every general and adviser pays upkeep
optionally joined with '+' to patches: noadviser (--a-adviser none --b-adviser none: no adviser
seat, so command+noadviser and paid+noadviser are the stage A game's two arms, contracts 17.29),
collapse and peace (phase 7's two settings, contracts 18.1; without them a game is phase 6's, as
with --no-collapse --no-peace, so command+collapse+peace is stage A's default game, collapse alone
--no-peace's), designs (phase 7 stage B, contracts 19.1: without it a game is played with
--no-designs, so every arm above is the game it was, and command+collapse+peace+designs is
today's default game; designs need tech, so with notech it is off, as on the command line),
rule.NAME=V (a catalog rule, e.g. rule.general_upkeep=8 or rule.adviser_upkeep=0), const.NAME=V
(a constant of leaders/scripted.py, e.g. const.STAFF_MIN_UNITS=3), nonavy, and any part
tools/naval/arms.py knows (date=1935, regions=34, nofog, notech, ...).

--tokens records every seat's briefing size into the line's ``tok`` key, one entry a seat-turn
(spy_tokens has the fields, the ENDINGS block, the lapse lines and the design sections among
them); tokens.py --games reads it.
--keep writes the runs to runs/ARM/ and keeps them (det.py uses it); otherwise turn files are kept
in memory only. A game that raises gives a line with "error" (its traceback) instead of
measurements."""
import sys, json, os, time, copy, shutil, traceback
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common
common.use_pkg()

STR = ("aggressor", "balanced", "turtle")
DEFAULTS = {"regions": 30, "start": "1918-01", "fog": True, "tech": True}
ARMS = ("nocommand", "command", "paid")
BOMB = []          # bombardment counterfactuals of the game being played (naval metrics)
TOK = []           # --tokens: one entry a seat-turn


def setup_arm(arm):
    """Patch the copied package for an arm. Returns (catalog-dict editors, settings)."""
    import frontlines.leaders.scripted as S
    edits, cfg = [], dict(DEFAULTS)
    parts = arm.split("+")
    if parts[0] not in ARMS:
        raise SystemExit(f"the arm must start with one of {ARMS}, got {arm}")
    cfg["command"] = parts[0] != "nocommand"
    cfg["paid"] = parts[0] == "paid"
    cfg["navy"] = True
    cfg["adviser"] = cfg["command"]
    cfg["collapse"] = cfg["peace"] = cfg["designs"] = False
    for part in parts[1:]:
        k, _, v = part.partition("=")
        if part == "nonavy": cfg["navy"] = False
        elif part == "noadviser": cfg["adviser"] = False
        elif part in ("collapse", "peace", "designs"): cfg[part] = True
        elif k.startswith("rule."):
            edits.append(lambda c, k=k[5:], v=float(v): c["rules"].__setitem__(k, int(v) if v == int(v) else v))
        elif k.startswith("const."):
            setattr(S, k[6:], type(getattr(S, k[6:]))(float(v)))
        else:
            common.naval("arms").apply(k, v, S, edits, cfg)
    watch_bombard()
    if os.environ.get("COMMAND_TOKENS"):
        spy_tokens()
    return edits, cfg


def watch_bombard():
    """As tools/naval/play.py: each bombarded assault is fought a second time without its shells,
    on copies of the units and of the random stream, then for real (the naval metrics' bomb_cf)."""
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


QUESTION_FULL = ("Where is the enemy weakest, and which of our fronts can spare units for an attack "
                 "there next turn without opening a gap? Name regions and units by id.") * 2
PAPER_FULL = ("Weakest at r13: two divisions seen, none dug in, supply cut. r17 can spare u6 and u10. "
              "Hold r22 with what stands there. ") * 10


def spy_tokens():
    """Record each scripted seat's briefing size as it is asked, keyed by seat (turn, nation, and
    the general's id, "adviser", or ""): a nation's generals and adviser are asked in the same turn
    as its leader. One entry a seat-turn:
      [turn, nation, seat, static chars, situation chars, tool-definition chars (0 for a general
       or an adviser), units, units not under a general,
       sec: the leader's YOUR ADVISER section in characters (0 without a seat; 0 for the others),
       lim: a leader's section with a question of question_max_chars and a paper of
            paper_max_chars (the longer question line, paying as the game pays; = sec while the
            nation has no adviser), an adviser's situation in characters with the same two,
       paper: characters of the last paper the seat's situation shows (0 none),
       endings: the ENDINGS block's characters, its heading and the blank line after it included,
                as tests/test_endings_briefing_budget.py counts it (0 when there is none),
       lapses: the lines of the situation that report a peace_lapsed event (contracts 18.7),
       designs: the design sections' characters (contracts 19.7: a leader's or adviser's YOUR
                DESIGNS and ENEMY DESIGNS [SEEN], a general's DESIGNS), each with its blank line
                (common.design_chars; 0 with none)]"""
    from dataclasses import replace
    from frontlines import briefing as B
    from frontlines.leaders import scripted
    from frontlines.leaders.local import _functions
    from frontlines.leaders.tools import specs_for
    if getattr(scripted, "_spied", False): return
    orig = scripted.ScriptedLeader.take_turn
    def full(static, adv):
        """The adviser entry with the question and the last paper at their limits."""
        rules = static.get("rules") or {}
        adv = dict(adv)
        adv["question"] = QUESTION_FULL[:rules.get("question_max_chars", 160)]
        adv["last"] = {"paper": PAPER_FULL[:rules.get("paper_max_chars", 800)], "question": "earlier?",
                       "missed_deadline": False, "miss_reason": None, "rejections": []}
        return adv
    def take_turn(self, br, deadline_s):
        static = br.static if isinstance(br.static, dict) else {}
        role = static.get("role") or "leader"
        gid = ((br.situation.get("general") or {}).get("id") or "") if role == "general" else \
            "adviser" if role == "adviser" else ""
        tools = 0 if role != "leader" else len(json.dumps(_functions(specs_for(static))))
        sit_text = br.situation_text()
        adv = br.situation.get("adviser") if role != "general" else None
        paper = len(((adv or {}).get("last") or {}).get("paper") or "")
        sec = lim = 0
        if adv is not None:
            limits = full(static, adv)
            if role == "leader":
                sec = len("\n".join(B._adviser_lines(static, adv))) + 1
                lim = len("\n".join(B._adviser_lines(static, limits))) + 1
            else:
                lim = len(replace(br, situation={**br.situation, "adviser": limits}).situation_text())
        elif role == "leader" and "adviser" in static:
            sec = lim = len("\n".join(B._adviser_lines(static, None))) + 1
        TOK.append([br.turn, self.nation_id, gid, len(br.static_text()), len(sit_text),
                    tools, len(br.situation.get("my_units") or []),
                    sum(not u.get("general") for u in br.situation.get("my_units") or []), sec, lim, paper,
                    common.endings_chars(sit_text), common.lapse_lines(sit_text),
                    common.design_chars(sit_text)])
        return orig(self, br, deadline_s)
    scripted.ScriptedLeader.take_turn = take_turn
    scripted._spied = True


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
    from frontlines.cli import parse_leader_spec
    import frontlines.storage as st_
    import metrics
    navy = cfg["navy"]
    gm = generate_map(seed, cfg["regions"], geography=True, economy=True, navy=navy)
    cat = load_default_catalog()
    if edits:
        d = cat.to_dict()
        for e in edits: e(d)
        cat = Catalog.from_dict(d)
    n1, n2 = gm.nations[0].id, gm.nations[1].id
    specs = {n1: parse_leader_spec("scripted:" + a), n2: parse_leader_spec("scripted:" + b)}
    staff = tuple(sorted(specs)) if cfg["command"] else ()
    st = Settings(seed=seed, max_turns=60, unit_cap=40, deadline_s=120.0, fog=cfg["fog"], memory=cfg["fog"],
                  economy=True, supply=True, tech=cfg["tech"], navy=navy, start_date=cfg["start"],
                  months_per_turn=1, command=cfg["command"], command_nations=staff,
                  command_paid=staff if cfg["paid"] else (),
                  adviser_nations=staff if cfg["adviser"] else (),
                  adviser_paid=staff if cfg["adviser"] and cfg["paid"] else (),
                  collapse=cfg["collapse"], peace=cfg["peace"],
                  # stage B: passed only when on, so a package from before stage B still plays
                  **({"designs": True} if cfg["designs"] and cfg["tech"] else {}))
    root = HERE / ("runs" if keep else "tmp") / arm.replace("=", "").replace("+", "_")
    rid = f"s{seed}-{a}-{b}"
    if (root / rid).exists(): shutil.rmtree(root / rid)
    gspecs = {n: dict(specs[n]) for n in staff} or None
    # Advisers as the command line seats them by default (contracts 17.17): every side with a
    # staff, on its leader's spec; --command-cost all makes them pay too. With noadviser, none.
    aspecs = {n: dict(specs[n]) for n in staff} if cfg["adviser"] else {}
    rd = create_run(root, rid, gm, cat, st, specs, gspecs, **({"adviser_specs": aspecs} if aspecs else {}))
    leaders = {n: make_leader(specs[n], n, seed) for n in sorted(specs)}
    extra = {}
    if staff:
        k = max(1, int(cat.for_settings(st).rule("command_max_generals")))
        extra["generals"] = {n: [make_leader(specs[n], n, seed) for _ in range(k)] for n in staff}
    if aspecs:
        extra["advisers"] = {n: make_leader(aspecs[n], n, seed) for n in sorted(aspecs)}
    del BOMB[:]; del TOK[:]
    mem = {}
    old_write = st_.RunDir.write_turn
    if not keep:     # the turn files stay in memory (the scripted leaders read no past turn file)
        def write(self, state, record, beliefs=None, workspaces=None):
            mem[state.turn] = json.loads(json.dumps(st_.make_turn_file(state, record, beliefs, workspaces)))
        st_.RunDir.write_turn = write
    t0 = time.perf_counter()
    try:
        mf = run_game(rd, leaders, on_turn=lambda t: None, **extra)
    finally:
        st_.RunDir.write_turn = old_write
    secs = time.perf_counter() - t0
    if keep:
        turns = [rd.read_turn(i) for i in range(len(list(rd.turns_path.glob("turn_*.json"))))]
    else:
        mem[0] = rd.read_turn(0); turns = [mem[i] for i in range(len(mem))]
    c = rd.load_catalog()
    m = metrics.analyse(gm, c, turns, {n1: a, n2: b}, bombard_cf=list(BOMB))
    m.update(seed=seed, a=a, b=b, arm=arm, status=mf.get("status"), abort=mf.get("abort_reason"),
             regions=cfg["regions"], start=cfg["start"], secs=round(secs, 2))
    if TOK:
        m["tok"] = sorted(TOK, key=lambda x: (x[0], x[1], x[2]))
    if not keep: shutil.rmtree(rd.path, ignore_errors=True)
    return m


_E = {}
def setup_arm_once(arm):
    if arm not in _E:
        assert not _E, "one arm a process"
        _E[arm] = setup_arm(arm)
    return _E[arm]


def run(arm, seeds, name=None, keep=False, noTT=False, procs=4):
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
    print(arm, len(jobs), "games", round(time.time() - t0, 1), "s ->", f,
          f"({errors} crashed)" if errors else "", flush=True)
    return f


if __name__ == "__main__":
    arm, seeds = sys.argv[1], common.seeds_of(sys.argv[2])
    if "--tokens" in sys.argv:
        os.environ["COMMAND_TOKENS"] = "1"       # read by every worker process
    name = next((x[7:] for x in sys.argv if x.startswith("--name=")), arm)
    procs = int(next((x[8:] for x in sys.argv if x.startswith("--procs=")), 4))
    run(arm, seeds, name, "--keep" in sys.argv, "--noTT" in sys.argv, procs)
