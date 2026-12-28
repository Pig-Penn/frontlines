"""Whether larger battles are fair (docs/battle-large-plan.md, section 6).

    python tools/battle/large.py play OUT.jsonl --set pure --companies 3 --seeds 61001-61010 [--planes]
    python tools/battle/large.py play OUT.jsonl --set mixed --companies 4 --seeds 61001-61050 [--arm hill]
    python tools/battle/large.py table OUT.jsonl

``pure``: every pair of the five scripted commanders, each leading all companies of its side, from both sides of
the field; with ``--only hunter`` his pairs alone. ``mixed``: two sides of commanders drawn by the seed, on that battlefield twice, the second time with
sides changed. ``--arm`` changes what one of the two mixes does, always the same one, so that the same battles
without it are the comparison:

- ``hill``: companies 2 and 3 go for the hill from the start, instead of the ground beside it;
- ``now``: company 4 does not wait.

Each battle leaves a line in OUT; those that are there are not played again. ``table`` has for each set, size and arm how
often each side of the field and each commander won, how the battles ended, and which company put out how much.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for folder in (ROOT, Path(__file__).resolve().parent):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from arms import spread  # noqa: E402
from frontlines.battle import companies, runner  # noqa: E402
from frontlines.battle.commanders import STYLES  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

ARMS = ("usual", "hill", "now")
OWN_WAY = companies._own_way


def arm_way(arm: str, side: str):
    """``companies._own_way``, but for ``side`` as the arm has it."""
    def way(own, i):
        if own.side == side and (arm == "hill" and i in (1, 2) or arm == "now" and i == 3):
            name, goal = companies.objectives(own.arena)[0]
            return name, goal, (companies.SECTOR, companies.CLOSE) if companies._beat(own) < companies.TURNS else None
        return OWN_WAY(own, i)
    return way


def play(job: dict) -> dict:
    """One battle, as a line of numbers. ``x`` is the mix that is looked at, on ``side``."""
    side, foe = job["side"], "b" if job["side"] == "a" else "a"
    specs = {side: {"kind": "scripted", "strategy": job["x"]}, foe: {"kind": "scripted", "strategy": job["y"]}}
    companies._own_way = arm_way(job["arm"], side) if job["arm"] != "usual" else OWN_WAY
    with tempfile.TemporaryDirectory() as folder:
        leaders = runner.make_commanders(specs, companies=job["n"])
        began = time.perf_counter()
        run = runner.create_battle(Path(folder), "x", job["seed"], specs, leaders, planes=job["planes"], companies=job["n"])
        out = runner.play_battle(run, leaders)["outcome"]
        took = time.perf_counter() - began
        return {**job, "win": 0.5 if out["winner"] is None else float(out["winner"] == side), "end": out["type"], "t": out["t"],
                "left": [out["left"][side], out["left"][foe]], **count(run, side, foe), "engine_s": round(took, 1)}


def count(run: Path, side: str, foe: str) -> dict:
    """The points still fighting after each round, those that each company put out, and when the hill was first held."""
    forces, unit = read_json(run / "forces.json"), {}
    for s in (side, foe):
        for kind, specs in (("machines", "specs"), ("squads", "squad_specs"), ("planes", "plane_specs")):
            for u in forces[s].get(kind, []):
                spec = forces[s].get(specs, {}).get(u["design"])
                unit[u["id"]] = (s, u["company"], spec["cost"] if spec else 0)
    worth = {s: sum(cost for of, _, cost in unit.values() if of == s) for s in (side, foe)}
    done = {s: [0, 0, 0, 0] for s in (side, foe)}
    course, out, held = [], set(), None
    for path in sorted((run / "rounds").glob("*.json")):
        for e in read_json(path)["events"]:
            if e["type"] == "hill" and e["side"] is not None and held is None:
                held = [e["t"], e["side"] == side]
            if e["type"] == "status" and e["unit"] in unit and e["unit"] not in out:
                of, _, cost = unit[e["unit"]]
                out.add(e["unit"])
                worth[of] -= cost
                if e.get("by") in unit and unit[e["by"]][0] != of:
                    done[unit[e["by"]][0]][unit[e["by"]][1] - 1] += cost
        course.append([worth[side], worth[foe]])
    return {"course": course, "done": [done[side], done[foe]], "held": held}


# -- the numbers ---------------------------------------------------------------------------

def rate(values: list) -> str:
    mean, wide = spread(values)
    return f"{100 * mean:.0f} +- {100 * wide:.0f}% ({len(values)})"


def by_battlefield(rows: list[dict], value) -> list[float]:
    """The mean of each battlefield: battles on one are no separate observations."""
    held: dict[int, list] = {}
    for r in rows:
        held.setdefault(r["seed"], []).append(value(r))
    return [sum(v) / len(v) for v in held.values()]


def table(rows: list[dict]) -> str:
    out, groups = [], {}
    for r in rows:
        groups.setdefault((r["set"], r["n"], r["planes"], r["arm"]), []).append(r)
    for key in sorted(groups):
        some = groups[key]
        times, ends = sorted(r["t"] for r in some), {}
        for r in some:
            ends[r["end"]] = ends.get(r["end"], 0) + 1
        out += ["", f"== {key[0]}, {key[1]} companies{', planes' if key[2] else ''}, arm {key[3]}: {len(some)} battles",
                f"Red wins {rate(by_battlefield(some, lambda r: r['win'] if r['side'] == 'a' else 1 - r['win']))} of the battlefields",
                f"ends {ends}, draws {sum(r['win'] == 0.5 for r in some)}; length: a tenth under {times[len(times) // 10]:.0f} s, median "
                f"{times[len(times) // 2]:.0f}, a tenth over {times[len(times) * 9 // 10]:.0f}; {sum(r['engine_s'] for r in some) / len(some):.0f} s to play"]
        for k in (3, 5, 7):                                 # after 2:00, 3:00, 4:00
            ahead = [(r["win"] if r["course"][k][0] > r["course"][k][1] else 1 - r["win"]) for r in some
                     if len(r["course"]) > k + 1 and r["course"][k][0] != r["course"][k][1]]
            if ahead:
                out.append(f"who has more left after {k // 2 + 1}:00 wins {rate(ahead)}")
        done = [[sum(r["done"][s][i] for r in some for s in (0, 1)) / 2 / len(some)] for i in range(key[1])]
        out.append("points put out a battle by company 1 to 4: " + ", ".join(f"{d[0]:.0f}" for d in done))
        if key[0] == "pure":
            out.append(f"{'':10}" + "".join(f"{s:>10}" for s in STYLES) + "   against all")
            for style in STYLES:
                cells, every = [], []
                for other in STYLES:
                    wins = [r["win"] if r["x"] == style else 1 - r["win"] for r in some if {r["x"], r["y"]} == {style, other} and style != other]
                    cells.append(f"{100 * sum(wins) / len(wins):>9.0f}%" if wins else f"{'-':>10}")
                    every += wins
                fields = by_battlefield([r for r in some if style in (r["x"], r["y"])], lambda r: r["win"] if r["x"] == style else 1 - r["win"])
                out.append(f"{style:10}" + "".join(cells) + f"   {rate(every)}, by battlefield {rate(fields)}")
        elif key[3] == "usual":
            for style in STYLES:                            # a side with him against one with fewer of him
                line = []
                for slot in (None, *range(key[1])):
                    wins = []
                    for r in some:
                        mine, theirs = r["x"].split("+"), r["y"].split("+")
                        more = mine.count(style) - theirs.count(style) if slot is None else (mine[slot] == style) - (theirs[slot] == style)
                        if more:
                            wins.append(r["win"] if more > 0 else 1 - r["win"])
                    line.append(("in all " if slot is None else f"company {slot + 1} ") + (rate(wins) if wins else "-"))
                out.append(f"{style:10} " + "; ".join(line))
        else:
            usual = {(r["seed"], r["side"]): r for r in groups.get((*key[:3], "usual"), [])}
            pairs = [r for r in some if (r["seed"], r["side"]) in usual]
            if pairs:
                mean, wide = spread(by_battlefield(pairs, lambda r: r["win"] - usual[r["seed"], r["side"]]["win"]))
                out.append(f"against the same battles as usual: {100 * mean:+.0f} +- {100 * wide:.0f} points of wins ({len(pairs)} pairs)")
    return "\n".join(out)


def jobs(args) -> list[dict]:
    first, _, last = args.seeds.partition("-")
    out = []
    for seed in range(int(first), int(last or first) + 1):
        base = {"set": args.set, "n": args.companies, "planes": args.planes, "arm": args.arm, "seed": seed}
        if args.set == "pure":
            out += [{**base, "x": x, "y": y, "side": side} for i, x in enumerate(STYLES) for y in STYLES[i + 1:]
                    if args.only in (None, x, y) for side in ("a", "b")]
        else:
            draw = random.Random(seed)
            x, y = ("+".join(draw.choice(STYLES) for _ in range(args.companies)) for _ in range(2))
            out += [{**base, "x": x, "y": y, "side": side} for side in ("a", "b")]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("play", "table"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--set", choices=("pure", "mixed"), default="mixed")
    parser.add_argument("--companies", type=int, default=3)
    parser.add_argument("--seeds")
    parser.add_argument("--only", choices=STYLES, help="with pure: the pairs with this commander alone")
    parser.add_argument("--arm", choices=ARMS, default="usual")
    parser.add_argument("--planes", action="store_true")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()] if args.out.exists() else []
    if args.what == "play":
        def key(r: dict) -> tuple:
            return tuple(r[k] for k in ("set", "n", "planes", "arm", "seed", "x", "y", "side"))
        done = {key(r) for r in rows}
        todo = [job for job in jobs(args) if key(job) not in done]
        with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as handle:
            for future in as_completed([pool.submit(play, job) for job in todo]):
                rows.append(future.result())
                handle.write(json.dumps(rows[-1]) + "\n")
                handle.flush()
    print(table(rows))


if __name__ == "__main__":
    main()
