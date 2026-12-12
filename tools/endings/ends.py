"""ends.py: how scripted games end, and how they would end under collapse and peace (phase 7 stage A).

Standard library only, no import of the game: it reads lines that other tools wrote, either
  - a trajectory line of traj.py (``rows``: each nation's regions, captures and more after every
    turn), or
  - a line of tools/command/play.py (data/NAME.jsonl), whose ``end`` key carries the regions each
    side held and the captures after every turn (tools/command/metrics.py).

Usage (from anywhere; FILE is a .jsonl of either kind):
  ends.py show FILE... [--pairs]
      the outcome table of each file: games by type, decided, turns played, the median end of all
      games and of the decided ones; --pairs by strategy pair.
  ends.py project FILE [--no-collapse] [--no-peace] [--share=0.1] [--turns=3] [--earliest=10]
                       [--against=FILE2] [--pairs]
      works out, from each game's trajectory, how it ends under contracts 18.5 (collapse) and 18.10
      (the scripted leaders' peace and surrender), with collapse and peace each on unless its flag is
      given, and prints the outcome table. The trajectory must come from a game with no more in play
      than the projection (phase 6's game, --no-collapse --no-peace, is the usual one): an ending
      changes nothing before the turn it ends a game, so the projection is exact (contracts 18.12,
      fixed point 7). With --against, compares game by game with the games of FILE2 as played
      (type, winner, by and the last turn) and lists every game that differs.
  ends.py cross BASE OTHER
      game by game (seed and pair) from BASE's outcome to OTHER's: a table of type to type, and
      the turns each change saved (e.g. phase 6 against collapse, or collapse against both on).
  ends.py linger FILE [--limit=3]
      how beaten sides linger (a side down to LIMIT regions or fewer before the last turn, and how
      long the game goes on), and how lopsided the era-end draws are (phase 7 plan, section 0).
"""
import json
import sys
from collections import Counter, defaultdict

STRATS = ("aggressor", "balanced", "turtle")
TYPES = ("capital_capture", "collapse", "surrender", "peace", "mutual_capture", "mutual_collapse", "era_end")
SHORT = {"capital_capture": "cap", "collapse": "coll", "surrender": "surr", "peace": "peace",
         "mutual_capture": "mcap", "mutual_collapse": "mcoll", "era_end": "era"}
# The rules' defaults (catalog.json, contracts 18.1) and the scripted leaders' (18.10).
RULES = {"share": 0.1, "turns": 3, "earliest": 10, "quiet": 10, "hold": 10}


# -- reading -------------------------------------------------------------------------------------

def normalize(line):
    """A game as {key, sides, strats, regions, captures, total, outcome}, from either kind of line.
    ``regions`` and ``captures`` hold one entry a played turn (turn 1 first); ``outcome`` is
    {type, winner, by, turn}. None for a line without a trajectory (an error line, or play.py's
    before phase 7)."""
    if "error" in line:
        return None
    if "rows" in line:                                # traj.py
        sides = list(line["n"])
        regions = [[r[n]["reg"] for n in sides] for r in line["rows"]]
        captures = [sum(r[n]["took"] for n in sides) for r in line["rows"]]
        o = line["outcome"] or {}
        outcome = {"type": o.get("type"), "winner": o.get("winner"), "by": o.get("by"),
                   "turn": o.get("turn", len(regions))}
        total = line.get("total_regions", 30)
    elif "regions" in (line.get("end") or {}):        # tools/command/play.py
        sides = list(line["sides"])
        regions, captures = line["end"]["regions"], line["end"]["captures"]
        outcome = {"type": line["type"], "winner": line["winner"], "by": line.get("by"), "turn": line["turns"]}
        total = line.get("regions", 30)
    else:
        return None
    return {"key": (line["seed"], line["a"], line["b"]), "sides": sides, "strats": [line["a"], line["b"]],
            "regions": regions, "captures": captures, "total": total, "outcome": outcome}


def load(path):
    """The games of a .jsonl file, normalized; lines without a trajectory are left out."""
    with open(path, encoding="utf-8") as f:
        games = [normalize(json.loads(l)) for l in f if l.strip()]
    return [g for g in games if g]


# -- the rules -------------------------------------------------------------------------------------

def collapse_limit(total, share):
    """contracts 18.14 point 10: floor(round(regions x share, 9)), at least 1."""
    import math
    return max(1, math.floor(round(total * share, 9)))


def scripted_peace(strat, me, enemy, standing, clocks, quiet, regions, turn, collapse, rules):
    """A scripted leader's peace value in a turn (contracts 18.10), from the state it is briefed on:
    ``standing`` the offers standing ({side: kind}), ``clocks`` and ``quiet`` before the turn,
    ``regions`` held before it ([A, B], None in turn 1)."""
    offer = standing.get(enemy)
    if offer == "surrender":
        return "accept"
    holds = (quiet >= rules["quiet"] and regions is not None
             and all(regions[x] >= rules["hold"] for x in (me, enemy)))
    if offer is not None and holds:
        return "accept"
    if strat == "balanced" and collapse and clocks[me] >= 1:
        return "offer_surrender"
    if strat in ("balanced", "turtle") and holds and turn >= rules["earliest"]:
        return "offer_peace"
    return "none"


def agreement(standing, sent):
    """contracts 18.3: (kind, by) of the agreement the sent values make with the standing offers, or
    None. Sides are 0 and 1, so the order is the engine's sorted nations only when side A sorts first;
    the result does not depend on it except for which of two crossing agreements is found first,
    which the scripted leaders never make."""
    for a, b in ((0, 1), (1, 0)):
        if standing.get(b) == "surrender" and sent[a] == "accept":
            if standing.get(a) == "surrender" and sent[b] == "accept":
                return "peace", None
            return "surrender", b
    for a, b in ((0, 1), (1, 0)):
        if standing.get(b) == "peace" and sent[a] in ("accept", "offer_peace"):
            return "peace", b
    if sent[0] == sent[1] == "offer_peace":
        return "peace", None
    return None


def project(g, collapse=True, peace=True, rules=None):
    """The outcome {type, winner, by, turn} of game ``g`` (normalized) under the rules, worked out
    turn by turn from its trajectory: step 0's agreement from the offers standing and the values
    the scripted leaders send, then the turn as played, the clocks and the quiet count (6a), the
    capital (6b), collapse (6c) and the era's end (6d). ``winner`` and ``by`` are nation ids."""
    rules = {**RULES, **(rules or {})}
    limit = collapse_limit(g["total"], rules["share"])
    sides, strats, o = g["sides"], g["strats"], g["outcome"]
    last = o["turn"]
    clocks, quiet, standing = [0, 0], 0, {}
    nation = lambda x: None if x is None else sides[x]
    for t in range(1, last + 1):
        if peace:
            before = g["regions"][t - 2] if t >= 2 else None
            sent = [scripted_peace(strats[x], x, 1 - x, standing, clocks, quiet, before, t, collapse, rules)
                    for x in (0, 1)]
            agreed = agreement(standing, sent)
            if agreed:
                kind, by = agreed
                return {"type": kind, "winner": None if kind == "peace" else sides[1 - by],
                        "by": nation(by), "turn": t}
            standing = {x: {"offer_peace": "peace", "offer_surrender": "surrender"}[v]
                        for x, v in enumerate(sent) if v in ("offer_peace", "offer_surrender")}
        held = g["regions"][t - 1]
        if collapse:
            clocks = [clocks[x] + 1 if held[x] <= limit else 0 for x in (0, 1)]
        if peace:
            quiet = 0 if g["captures"][t - 1] else quiet + 1
        if t == last and o["type"] in ("capital_capture", "mutual_capture"):
            return dict(o)
        if collapse:
            down = [x for x in (0, 1) if clocks[x] >= rules["turns"]]
            if len(down) == 2:
                return {"type": "mutual_collapse", "winner": None, "by": None, "turn": t}
            if down:
                return {"type": "collapse", "winner": sides[1 - down[0]], "by": sides[down[0]], "turn": t}
    if o["type"] in ("capital_capture", "mutual_capture", "era_end"):
        return dict(o)
    # The game ended by a rule the projection does not have in play (its trajectory stops there):
    # marked, so the tables and the game-by-game comparison show it.
    return {**o, "type": "unreached " + o["type"]}


# -- tables ----------------------------------------------------------------------------------------

def med(x):
    """The median (the upper one of an even count, as the playtest tables take it)."""
    x = sorted(x)
    return x[len(x) // 2] if x else None


def table(outcomes):
    """Rows of the outcome table for a list of outcomes: by type, decided, turns played, medians."""
    c = Counter(o["type"] for o in outcomes)
    ends = [o["turn"] for o in outcomes]
    dec = [o["turn"] for o in outcomes if o["winner"]]
    r = {"games": len(outcomes)}
    r.update({t: c.get(t, 0) for t in TYPES})
    r.update({t: n for t, n in sorted(c.items(), key=str) if t not in TYPES})
    r["decided"] = len(dec)
    r["turns played"] = sum(ends)
    r["median end, all games"] = med(ends)
    r["median end, decided"] = med(dec)
    r["ended by turn 10 / 20 / 30"] = " / ".join(str(sum(o["turn"] <= k and o["type"] != "era_end" for o in outcomes))
                                                 for k in (10, 20, 30))
    for t in ("collapse", "surrender", "peace", "capital_capture"):
        x = [o["turn"] for o in outcomes if o["type"] == t]
        if x: r[f"first {t}"] = min(x)
    return r


def print_tables(names, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    w = [max(16, len(n) + 2) for n in names]
    print(f'{"":28}' + "".join(f"{n:>{x}}" for n, x in zip(names, w)))
    for k in keys:
        print(f"{k:28}" + "".join(f"{str(r.get(k, '')):>{x}}" for r, x in zip(rows, w)))


def by_pair(games, outcomes):
    """Outcome types by strategy pair (side A's strategy first)."""
    pair = defaultdict(Counter)
    for g, o in zip(games, outcomes):
        pair[tuple(g["strats"])][o["type"]] += 1
    seen = [t for t in TYPES if any(p[t] for p in pair.values())]
    print(f'{"pair":22}' + "".join(f"{SHORT.get(t, t):>7}" for t in seen) + f'{"turns":>8}')
    for a in STRATS:
        for b in STRATS:
            p = pair[(a, b)]
            turns = sum(o["turn"] for g, o in zip(games, outcomes) if tuple(g["strats"]) == (a, b))
            print(f"{a + '-' + b:22}" + "".join(f"{p[t]:>7}" for t in seen) + f"{turns:>8}")


def differences(projected, played):
    """Game by game: the keys of games whose outcome differs in type, winner, by or turn, with both."""
    have = {g["key"]: g["outcome"] for g in played}
    out, missing = [], []
    for key, o in projected:
        if key not in have:
            missing.append(key); continue
        p = have[key]
        if any(o.get(k) != p.get(k) for k in ("type", "winner", "by", "turn")):
            out.append((key, o, p))
    return out, missing


def cross(base, other):
    """Game by game from BASE's outcome type to OTHER's, with the turns each change saved."""
    b = {g["key"]: g["outcome"] for g in base}
    moves, saved = Counter(), defaultdict(list)
    for g in other:
        if g["key"] in b:
            x, y = b[g["key"]], g["outcome"]
            moves[(x["type"], y["type"])] += 1
            saved[(x["type"], y["type"])].append(x["turn"] - y["turn"])
    return moves, saved


def linger(games, limit=3):
    """The plan's section 0: games where a side falls to ``limit`` regions or fewer before the last
    turn, the turns played after that, and the era-end draws by the smaller side's regions."""
    after, drawn = [], 0
    total = sum(g["outcome"]["turn"] for g in games)
    for g in games:
        t = next((i + 1 for i, r in enumerate(g["regions"]) if min(r) <= limit), None)
        if t is None or t >= g["outcome"]["turn"]:
            continue
        after.append(g["outcome"]["turn"] - t)
        drawn += g["outcome"]["winner"] is None
    draws = [min(g["regions"][-1]) for g in games if g["outcome"]["type"] == "era_end"]
    return {"games": len(games), "turns played": total,
            f"a side at <= {limit} before the last turn": len(after),
            "  turns played after that, median / mean": f"{med(after)} / {sum(after) / max(1, len(after)):.1f}" if after else "-",
            "  of them 10+ / 20+ / 30+ turns": " / ".join(str(sum(x >= k for x in after)) for k in (10, 20, 30)),
            "  share of all turns played": f"{100 * sum(after) / max(1, total):.0f}%",
            "  ended as a draw": drawn,
            "era-end draws": len(draws),
            "  smaller side on <= 1 / <= 3 / 4-7 / >= 12 regions": " / ".join(
                str(sum(f(x) for x in draws)) for f in (lambda x: x <= 1, lambda x: x <= 3,
                                                        lambda x: 4 <= x <= 7, lambda x: x >= 12))}


# -- command line ----------------------------------------------------------------------------------

def _opt(name, default, kind=float):
    v = next((a.split("=", 1)[1] for a in sys.argv if a.startswith(f"--{name}=")), None)
    return default if v is None else kind(v)


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__); return 2
    cmd, files = args[0], args[1:]
    if cmd == "show":
        G = [load(f) for f in files]
        print_tables(files, [table([g["outcome"] for g in gs]) for gs in G])
        if "--pairs" in argv:
            for f, gs in zip(files, G):
                print("\n" + f); by_pair(gs, [g["outcome"] for g in gs])
    elif cmd == "project":
        games = load(files[0])
        rules = {"share": _opt("share", RULES["share"]), "turns": _opt("turns", RULES["turns"], int),
                 "earliest": _opt("earliest", RULES["earliest"], int)}
        collapse, peace = "--no-collapse" not in argv, "--no-peace" not in argv
        outs = [project(g, collapse, peace, rules) for g in games]
        label = "projected: " + "+".join(x for x, on in (("collapse", collapse), ("peace", peace)) if on) if collapse or peace \
            else "projected: neither"
        against = _opt("against", None, str)
        rows, names = [table(outs)], [label]
        if against:
            played = load(against)
            rows.append(table([g["outcome"] for g in played])); names.append(against)
        print_tables(names, rows)
        if "--pairs" in argv:
            print(); by_pair(games, outs)
        if against:
            diff, missing = differences([(g["key"], o) for g, o in zip(games, outs)], played)
            print(f"\ngame by game against {against}: {len(outs) - len(missing)} games paired, differ: {len(diff)}"
                  + (f", not in it: {len(missing)}" if missing else ""))
            for key, o, p in diff[:30]:
                print(f"  {key}: projected {o}  played {p}")
            return 1 if diff else 0
    elif cmd == "cross":
        moves, saved = cross(load(files[0]), load(files[1]))
        print(f"{files[0]} -> {files[1]}: games, mean turns saved")
        for (x, y), n in sorted(moves.items(), key=lambda kv: -kv[1]):
            s = saved[(x, y)]
            print(f"  {x:>16} -> {y:<16}{n:>6}{sum(s) / n:>8.1f}")
    elif cmd == "linger":
        r = linger(load(files[0]), _opt("limit", 3, int))
        for k, v in r.items(): print(f"{k:52}{v}")
    else:
        print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
