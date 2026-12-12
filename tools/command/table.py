"""table.py NAME... [--full] | NAME... --pairs | BASE NAME... --paired | BASE NAME... --same
(in the scratch folder)

The command playtest's tables, side by side, from data/NAME.jsonl (play.py):
  default   the report's rows: decided games, wins by strategy, end turns, captures, the longest
            stretch without a capture, landings, rejected orders and errors, the command rows
            (metrics.py's ``cmd``) and the adviser rows (``adv``, stage B)
  --full    every row of tools/naval/table.py's summary, then the command and adviser rows
  --pairs   decided games and median turn of decision by leader pair (the naval table's)
  --paired  game by game against BASE: decided games (McNemar's z, the naval table's), then the
            paired z (mean difference over its standard error) of the game's length, its captures
            and, of the games both decided, the turn of decision
  --same    game by game against BASE: the games whose measurements differ in anything but the
            adviser's own (``adv``, ``tok``, ``secs``, ``arm``), and the keys that differ. With free
            scripted advisers against the stage A arm this is fixed point 3 (contracts 17.29):
            it must print "differ: 0".
The outcome rows count every type, phase 7's collapse, mutual_collapse, peace and surrender among
them (the naval table's TYPES), with the turns played; the END rows (metrics.py's ``end``) appear
only for an arm with collapse or peace in play: offers, lapses, clocks, and each type's earliest
and median turn. The DES rows (metrics.py's ``des``, phase 7 stage B) appear only for an arm with
designs in play: designs made and retired, the share of land builds that are designs, design
units' share of strength, their battles, and when the enemy first saw each design.
--pairs shows the types by leader pair.
Games that crashed are left out and named at the end."""
import sys, math
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

NT = common.naval("table")
STR = ("aggressor", "balanced", "turtle")
med = NT.med


def load(n):
    return NT.load(n)


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "-"


def report(G):
    """The rows of the playtest report, from the naval summary and the games themselves."""
    s = NT.summary(G); N = len(G); dec = [m for m in G if m["winner"]]
    e = sorted(m["turns"] for m in dec)
    r = {"games": N, "decided": len(dec)}
    r["wins aggressor / balanced / turtle"] = " / ".join(str(sum(m["win_strat"] == x for m in G)) for x in STR)
    r["side A/B wins"] = s["side A/B wins"]
    for x in STR: r[f"  {x} non-mirror W-L-D"] = s[f"  {x} non-mirror W-L-D"]
    r["median end turn (decided)"] = med(e)
    r["mean end turn (decided)"] = round(sum(e) / len(e), 1) if e else "-"
    r["ended by turn 5 / 10 / 20"] = f"{sum(x <= 5 for x in e)} / {sum(x <= 10 for x in e)} / {sum(x <= 20 for x in e)}"
    r["mean length, all games"] = s["mean length all"]
    r["outcomes " + "/".join(NT.SHORT.get(t, t) for t in NT.outcomes(G))] = NT.outcome_line(G)
    r["turns played"] = s["turns played"]
    r["median end, all games"] = s["median end, all games"]
    r["longest game (turns)"] = max(m["turns"] for m in G)
    r["captures a game"] = s["captures/game"]
    r["longest stretch without a capture (mean)"] = s["longest quiet/game"]
    r["units built a game"] = s["units built/game"]
    r["lead flips a game"] = s["lead flips/game"]
    if "assault landings tried/went/won" in s:
        r["assault landings tried / went / won"] = s["assault landings tried/went/won"].replace("/", " / ")
        r["games with an assault"] = s["games with an assault"]
    if "islands taken by aggr/bal/turtle" in s:
        r["islands taken aggr/bal/turtle"] = s["islands taken by aggr/bal/turtle"]
    r["% income: units / ships / research"] = f'{s["% income units"]} / {s["% income ships"]} / {s["% income research"]}'
    r["rejected orders, leaders"] = s["rejected"]
    r["missed turns, leaders"] = s["missed"]
    r["status not finished"] = dict(Counter(m["status"] for m in G if m["status"] != "finished")) or 0
    r.update(command_rows(G))
    r.update(adviser_rows(G))
    r.update(ending_rows(G))
    r.update(design_rows(G))
    return r


def design_rows(G):
    """Phase 7 stage B's rows (metrics.py's ``des``); none unless designs are in play."""
    D = [m["des"] for m in G if "des" in m]
    if not D or not any(d["on"] for d in D):
        return {}
    by = lambda k: {s: sum(d[k][s] for d in D) for s in STR}
    made, ret = by("made"), by("retired")
    r = {"DES designs made aggr/bal/turtle": "/".join(str(made[s]) for s in STR)}
    turns = sorted(t for d in D for _, t in d["made_turn"])
    r["  made in turn min / median / max; retired"] = (
        f"{turns[0]} / {med(turns)} / {turns[-1]}; {sum(ret.values())}" if turns else f"-; {sum(ret.values())}")
    lb, db = by("land_builds"), by("design_builds")
    r["land builds that are designs"] = f"{sum(db.values())} of {sum(lb.values())} ({pct(sum(db.values()), sum(lb.values()))})"
    r["  design builds by aggr/bal/turtle"] = " / ".join(pct(db[s], lb[s]) for s in STR)
    ub = by("units_built")
    r["  design units built aggr/bal/turtle"] = "/".join(str(ub[s]) for s in STR)
    sh = {s: [sum(d["strength"][s][k] for d in D) for k in (0, 1)] for s in STR}
    r["design units' share of land strength"] = pct(sum(sh[s][0] for s in STR), sum(sh[s][1] for s in STR))
    r["  strength share aggr/bal/turtle"] = " / ".join(pct(*sh[s]) for s in STR)
    b, w = sum(d["battles"] for d in D), sum(d["battles_won"] for d in D)
    r["battles with a design unit / won by its side"] = f"{b} / {w}"
    de = by("destroyed")
    r["  design units destroyed aggr/bal/turtle"] = "/".join(str(de[s]) for s in STR)
    seen = [x for d in D for x in d["seen"]]
    lag = sorted(x[3] - x[2] for x in seen if x[2] is not None and x[3] is not None)
    first = sorted(x[3] for x in seen if x[3] is not None)
    r["designs seen by the enemy / made"] = f"{len(first)} / {len(seen)}"
    r["  first seen, turn min / median; turns after made, median / max"] = (
        f"{first[0]} / {med(first)}; {med(lag)} / {lag[-1]}" if first else "-")
    return r


def ending_rows(G):
    """Phase 7 stage A's rows (metrics.py's ``end``); none unless collapse or peace is in play."""
    E = [m["end"] for m in G if "end" in m]
    if not E or not any(e["collapse"] or e["peace"] for e in E):
        return {}
    r = {}
    for t in ("collapse", "surrender", "peace", "capital_capture", "era_end"):
        x = sorted(m["turns"] for m in G if m["type"] == t)
        r[f"END {t}: games, first / median turn"] = f"{len(x)}, {x[0]} / {med(x)}" if x else "0"
    r["  ended by turn 10 / 15 / 20 (all types)"] = " / ".join(
        str(sum(m["turns"] <= k and m["type"] != "era_end" for m in G)) for k in (10, 15, 20))
    # Standing offers only: an offer that makes an agreement in its own turn (both offering peace,
    # or a peace answering a standing one) writes no peace_offered event (contracts 18.5).
    by = lambda kind: {s: sum(e["offered"][kind][s] for e in E) for s in STR}
    for kind in ("peace", "surrender"):
        o = by(kind); first = [e["first_offer"][kind] for e in E if e["first_offer"][kind] is not None]
        r[f"{kind} offers aggr/bal/turtle (games)"] = (
            f'{"/".join(str(o[s]) for s in STR)} ({len(first)})')
        r[f"  first {kind} offer, turn min / median"] = f"{min(first)} / {med(first)}" if first else "-"
        r[f"  {kind} offers lapsed"] = sum(e["lapsed"][kind] for e in E)
    pe = [m for m in G if m["type"] == "peace"]
    if pe:
        r["  peace taken from aggr/bal/turtle / both"] = (
            "/".join(str(sum(m.get("by_strat") == s for m in pe)) for s in STR) + f' / {sum(not m.get("by") for m in pe)}')
    su = [m for m in G if m["type"] == "surrender"]
    if su:
        r["  surrender: by aggr/bal/turtle"] = "/".join(str(sum(m.get("by_strat") == s for m in su)) for s in STR)
    ct = {s: sum(e["clock_turns"][s] for e in E) for s in STR}
    cf = [e["clock_first"] for e in E if e["clock_first"] is not None]
    r["clock nation-turns aggr/bal/turtle"] = "/".join(str(ct[s]) for s in STR)
    r["  games with a clock; first ran, median turn"] = f"{len(cf)}; {med(cf)}" if cf else "0"
    r["  clocks stopped (reset to 0) / highest clock"] = (
        f'{sum(e["clock_resets"] for e in E)} / {max(e["clock_max"] for e in E)}')
    r["  games ending with a clock running"] = sum(any(v > 0 for v in e["clocks_at_end"].values()) for e in E)
    r["quiet count: highest, mean of games' highest"] = (
        f'{max(e["quiet_max"] for e in E)}, {sum(e["quiet_max"] for e in E) / len(E):.1f}')
    return r


def adviser_rows(G):
    """The adviser's rows (stage B), from metrics.py's ``adv``; none for arms without the key or
    without a seat."""
    A = [m["adv"] for m in G if "adv" in m]
    if not A or not any(a["seat"] for a in A):
        return {"ADV adviser seat": "none"} if any(m.get("command") for m in G) else {}
    N = len(G); D = lambda k: {s: sum(a[k][s] for a in A) for s in STR}; X = lambda k: sum(a[k] for a in A)
    ap = D("appointed"); up = D("unpaid"); pay = D("upkeep")
    first = [t for a in A for t in a["first"]]
    r = {"ADV advisers appointed a game": round(sum(ap.values()) / N, 2)}
    r["  advisers appointed by aggr/bal/turtle"] = "/".join(str(ap[s]) for s in STR)
    r["  first appointed in turn (min / median / max)"] = f"{min(first)} / {med(first)} / {max(first)}" if first else "-"
    r["  dismissed / questions changed"] = f'{sum(D("dismissed").values())} / {sum(D("question_set").values())}'
    r["adviser-turns a game (called + unpaid)"] = round(X("turns") / N, 1)
    r["  unpaid adviser-turns (aggr/bal/turtle)"] = f'{sum(up.values())} ({"/".join(str(up[s]) for s in STR)})'
    r["  adviser_unpaid events"] = X("unpaid_events")
    r["  games with an unpaid adviser-turn"] = sum(sum(a["unpaid"].values()) > 0 for a in A)
    inc = sum(NT.S(m, "income") for m in G)
    gen = sum(sum(m["cmd"]["upkeep"].values()) for m in G)
    r["  adviser upkeep, % of income"] = pct(sum(pay.values()), inc)
    r["  staff upkeep (generals + adviser), % of income"] = pct(sum(pay.values()) + gen, inc)
    papers = sorted(x for a in A for x in a["papers"])
    r["papers kept / called turns without one"] = f'{len(papers)} / {X("empty")}'
    r["  paper chars, median / mean / longest"] = (
        f"{med(papers)} / {sum(papers) / len(papers):.0f} / {papers[-1]}" if papers else "-")
    r["  missed (not unpaid) / rejections, advisers"] = f'{X("missed")} / {X("rejected")}'
    reasons = Counter()
    for a in A: reasons.update(a.get("miss_reasons") or {})
    if reasons: r["  adviser miss reasons"] = dict(reasons)
    return r


def command_rows(G):
    N = len(G); r = {}
    C = [m["cmd"] for m in G]; X = lambda k: sum(c[k] for c in C)
    if not any(m.get("command") for m in G):
        nt = sum(sum(c["fronts"]) for c in C); fr = [sum(c["fronts"][k] for c in C) for k in range(4)]
        r["CMD fronts per nation-turn 0/1/2/3+"] = " / ".join(pct(x, nt) for x in fr)
        r["CMD most fronts at once"] = max(c["fronts_max"] for c in C)
        return r
    D = lambda k: {s: sum(c[k][s] for c in C) for s in STR}
    ap = D("appointed")
    r["CMD generals appointed a game"] = round(sum(ap.values()) / N, 2)
    r["  appointed by aggr/bal/turtle"] = "/".join(str(ap[s]) for s in STR)
    r["  retired / dismissed"] = f'{sum(D("retired").values())} / {sum(D("dismissed").values())}'
    ten = [x for c in C for x in c["tenure"]]
    r["  turns served (retired), median / mean"] = f'{med(ten)} / {sum(ten) / max(1, len(ten)):.1f}'
    gt = {k: sum(c["gturns"][k] for c in C) for k in C[0]["gturns"]}
    r["general-turns a game"] = round((gt["called"] + gt["unpaid"]) / N, 1)
    up = D("unpaid")
    r["  unpaid general-turns (aggr/bal/turtle)"] = f'{sum(up.values())} ({"/".join(str(up[s]) for s in STR)})'
    r["  games with an unpaid general-turn"] = sum(sum(c["unpaid"].values()) > 0 for c in C)
    inc = sum(NT.S(m, "income") for m in G)
    r["  upkeep paid, % of income"] = pct(sum(sum(c["upkeep"].values()) for c in C), inc)
    r["  called general-turns under Attack / Hold / other"] = (
        f'{gt["attack_called"]} / {gt["hold_called"]} / {gt["called"] - gt["attack_called"] - gt["hold_called"]}')
    r["  Attack share of called general-turns"] = pct(gt["attack_called"], gt["called"])
    r["  missed (not unpaid) / rejected orders, generals"] = f'{X("gmissed")} / {X("grejected")}'
    reasons = Counter()
    for c in C: reasons.update(c.get("miss_reasons") or {})
    if reasons: r["  general miss reasons"] = dict(reasons)
    r["  overruled events (units)"] = f'{X("overruled")} ({X("overruled_units")})'
    go = {k: sum(c["gorders"][k] for c in C) for k in ("attack", "move", "hold")}
    lo = {k: sum(c["lorders"][k] for c in C) for k in ("attack", "move", "hold")}
    r["unit orders a game, generals attack/move/hold"] = "/".join(f"{go[k] / N:.1f}" for k in go)
    r["unit orders a game, leaders attack/move/hold"] = "/".join(f"{lo[k] / N:.1f}" for k in lo)
    r["  attack orders given by generals"] = f'{go["attack"]} of {go["attack"] + lo["attack"]} ({pct(go["attack"], go["attack"] + lo["attack"])})'
    r["battles with a general's unit attacking / won"] = f'{X("gbattles")} / {X("gbattles_won")} of {X("battles")} ({pct(X("gbattles"), X("battles"))})'
    sh = {s: [sum(c["share"][s][k] for c in C) for k in range(4)] for s in STR}
    allv = [sum(sh[s][k] for s in STR) for k in range(4)]
    r["share of units under generals (mean nation-turn)"] = pct(allv[0], allv[1])
    r["  by aggr/bal/turtle"] = " / ".join(pct(sh[s][0], sh[s][1]) for s in STR)
    r["  of unit-turns"] = pct(allv[2], allv[3])
    nt = sum(sum(c["ngen"]) for c in C)
    ng = [sum(c["ngen"][k] for c in C) for k in range(4)]
    fr = [sum(c["fronts"][k] for c in C) for k in range(4)]
    r["nation-turns with 0/1/2/3 generals"] = " / ".join(pct(x, nt) for x in ng)
    r["  most generals at once"] = max(c["ngen_max"] for c in C)
    r["CMD fronts per nation-turn 0/1/2/3+"] = " / ".join(pct(x, nt) for x in fr)
    r["CMD most fronts at once"] = max(c["fronts_max"] for c in C)
    r["  generals >= min(fronts, 3)"] = pct(X("covered"), nt)
    return r


def show(names, full=False):
    G = {n: load(n) for n in names}
    R = []
    for n in names:
        if full:
            x = NT.summary(G[n]); x.update(command_rows(G[n])); x.update(adviser_rows(G[n]))
            x.update(ending_rows(G[n])); x.update(design_rows(G[n])); R.append(x)
        else:
            R.append(report(G[n]))
    keys = []
    for r in R:
        for k in r:
            if k not in keys: keys.append(k)
    w = 30
    print(f'{"":52}' + "".join(f"{n[:w - 2]:>{w}}" for n in names))
    for k in keys:
        print(f"{k[:51]:52}" + "".join(f"{str(r.get(k, '')):>{w}}" for r in R))


def _key(m):
    return (m["seed"], m["a"], m["b"])


def paired_z(base, other):
    """McNemar's z on decided games (the naval table's line), then paired z values of the length,
    the captures and, where both decided, the turn of decision: the mean difference other - base
    over its standard error (0 differences give z 0)."""
    NT.paired(base, other)
    A = {_key(m): m for m in load(base)}; B = {_key(m): m for m in load(other)}
    keys = sorted(A.keys() & B.keys())
    def z(label, f, keep=lambda a, b: True):
        d = [f(B[k]) - f(A[k]) for k in keys if keep(A[k], B[k])]
        if not d: return
        n = len(d); mean = sum(d) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in d) / (n - 1)) if n > 1 else 0.0
        zz = mean / (sd / math.sqrt(n)) if sd else 0.0
        print(f"  {label}: mean {other} - {base} {mean:+.2f} over {n} games "
              f"({sum(x != 0 for x in d)} differ), paired z {zz:+.1f}")
    z("length (turns)", lambda m: m["turns"])
    z("captures", lambda m: NT.C(m, "captures"))
    z("turn of decision, both decided", lambda m: m["turns"], lambda a, b: a["winner"] and b["winner"])
    w = lambda G, s: sum(G[k]["win_strat"] == s for k in keys)
    print("  wins aggr/bal/turtle: " + " / ".join(f"{w(A, s)} -> {w(B, s)}" for s in STR))


SAME_SKIP = ("adv", "tok", "secs", "arm")


def same(base, other):
    """Fixed point 3: game by game, every measurement but the adviser's own."""
    A = {_key(m): m for m in load(base)}; B = {_key(m): m for m in load(other)}
    keys = sorted(A.keys() & B.keys())
    bad = Counter(); games = []
    for k in keys:
        diff = [x for x in sorted(A[k].keys() | B[k].keys())
                if x not in SAME_SKIP and A[k].get(x) != B[k].get(x)]
        if diff:
            games.append(k); bad.update(diff)
    dec = sum(bool(A[k]["winner"]) != bool(B[k]["winner"]) for k in keys)
    print(f"{other} against {base}: {len(keys)} games paired, differ: {len(games)}"
          f" (decided differs in {dec}){'; keys ' + str(dict(bad)) if bad else ''}")
    for k in games[:10]: print("  ", k)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if "--pairs" in sys.argv:
        for n in a: NT.pairs(n)
    elif "--paired" in sys.argv:
        for n in a[1:]: paired_z(a[0], n)
    elif "--same" in sys.argv:
        for n in a[1:]: same(a[0], n)
    else:
        show(a, "--full" in sys.argv)
    bad = {n: len(v) for n, v in NT.ERRORS.items() if v}
    if bad: print("crashed games (left out):", bad)
