"""table.py NAME... [--full] | NAME... --pairs | BASE NAME... --paired  (in the scratch folder)

The command playtest's tables, side by side, from data/NAME.jsonl (play.py):
  default   the report's rows: decided games, wins by strategy, end turns, captures, the longest
            stretch without a capture, landings, rejected orders and errors, and the command rows
            (metrics.py's ``cmd``)
  --full    every row of tools/naval/table.py's summary, then the command rows
  --pairs   decided games and median turn of decision by leader pair (the naval table's)
  --paired  decided games game by game against BASE, McNemar's z (the naval table's)
Games that crashed are left out and named at the end."""
import sys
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
            x = NT.summary(G[n]); x.update(command_rows(G[n])); R.append(x)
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


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if "--pairs" in sys.argv:
        for n in a: NT.pairs(n)
    elif "--paired" in sys.argv:
        for n in a[1:]: NT.paired(a[0], n)
    else:
        show(a, "--full" in sys.argv)
    bad = {n: len(v) for n, v in NT.ERRORS.items() if v}
    if bad: print("crashed games (left out):", bad)
