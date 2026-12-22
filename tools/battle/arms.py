"""Whether infantry does its job (docs/battle-infantry-plan.md, sections 6 and 9).

    python tools/battle/arms.py play OUT.jsonl --seeds 20001-20060 [--arms combined,still] [--foe ambusher]
    python tools/battle/arms.py balance OUT.jsonl --seeds 21001-21010
    python tools/battle/arms.py table OUT.jsonl

``play`` plays every arm against one scripted commander on every seed, once from
each side; ``balance`` plays every pair of the five scripted commanders. Each battle
leaves one line of numbers in OUT; those that are there already are not played
again, so a batch can be stopped, and arms or seeds added. ``table`` compares the arms battle by
battle. The arms:

- ``combined``: tanks and rifle squads, as the commander wants them;
- ``machines``: the same tanks, and one more in place of the squads; the tanks wait as in ``combined``;
- ``machines_now``: the same four tanks, which wait for nobody;
- ``still``: as ``combined``, but the squads hold where they start;
- ``squads``: nothing but squads, all told to attack;
- ``machines_late``: as ``machines``, but they wait twice as long, which suits them best (part 1e).

The last two are only told, they decide nothing.

Seeds 30001 to 30240 are for the test alone, 20001 to 20999 for tuning.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import commanders as styles, runner  # noqa: E402
from frontlines.battle.commanders import DESIGNS, STYLES, ScriptedCommander  # noqa: E402
from frontlines.battle.model import FIGHTING  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

ARMS = ("combined", "machines", "machines_now", "still")
EXTRA = ("squads", "machines_late")
MORE = 1.96                 # standard errors in a 95% range


class Arm:
    """``combined`` with its force or its orders changed."""

    def __init__(self, arm: str):
        self.arm, self.staff = arm, ScriptedCommander("combined")
        self.staff.waits = arm != "machines_now"

    def build(self, catalog, arena, side) -> dict:
        raw = self.staff.build(catalog, arena, side)
        squads = [d["name"] for d in raw["designs"] if d["hull"] == "squad"]
        if self.arm.startswith("machines"):
            tanks = [entry for entry in raw["force"] if entry["design"] not in squads]
            x, y = tanks[-1]["at"]
            raw["force"] = tanks + [{"design": tanks[0]["design"], "at": [x - 40 if side == "a" else x + 40, y]}]
            raw["designs"] = [d for d in raw["designs"] if d["name"] not in squads]
        elif self.arm == "squads":
            raw = {"designs": [d for d in raw["designs"] if d["name"] in squads], "plan": "",
                   "force": [{"design": squads[0], "count": 8, "at": "start"}]}
        return raw

    def command(self, view) -> dict:
        if self.arm == "squads":
            foes = sorted(((e["pos"], uid) for uid, e in view.known.items() if e["status"] == FIGHTING))
            order = {"target": foes[0][1]} if foes else {"to": "hill"}
            return {"plan": "", "orders": [{"units": "all", "action": "attack", **order}]}
        usual = styles.LATEST
        styles.LATEST = 7 if self.arm == "machines_late" else usual
        try:
            raw = self.staff.command(view)
        finally:
            styles.LATEST = usual
        if self.arm == "still":
            foot = [s.id for s in view.squads]
            raw["orders"] = [{**order, "units": [u for u in order["units"] if u not in foot]} for order in raw["orders"]]
            raw["orders"] = [order for order in raw["orders"] if order["units"]]
        return raw


def play(job: dict) -> dict:
    """One battle, as a line of numbers. The side that is looked at is ``side``."""
    side, foe = job["side"], "b" if job["side"] == "a" else "a"
    specs = {side: {"kind": "scripted", "strategy": "combined" if job["arm"] in (*ARMS, *EXTRA) else job["arm"]},
             foe: {"kind": "scripted", "strategy": job["foe"]}}
    with tempfile.TemporaryDirectory() as folder:
        commanders = runner.make_commanders(specs)
        if job["arm"] in (*ARMS, *EXTRA):
            commanders[side] = Arm(job["arm"])
        began = time.perf_counter()
        run = runner.create_battle(Path(folder), "x", job["seed"], specs, commanders)
        manifest = runner.play_battle(run, commanders)
        took = time.perf_counter() - began
        size = 0
        for path in run.rglob("*.json"):
            size += path.stat().st_size
        return {**job, **count(run, manifest, side), "engine_s": round(took, 2), "bytes": size}


def count(run: Path, manifest: dict, side: str) -> dict:
    """The numbers of a saved battle, seen from ``side``."""
    forces, out = read_json(run / "forces.json"), manifest["outcome"]
    guns, squads, tanks = set(), set(), set()
    for s in ("a", "b"):
        for m in forces[s]["machines"]:
            (guns if forces[s]["designs"][m["design"]]["hull"] == "mount" else tanks).add(m["id"])
        squads |= {q["id"] for q in forces[s].get("squads", [])}
    events = [e for path in sorted((run / "rounds").glob("*.json")) for e in read_json(path)["events"]]
    row = {"win": 0.5 if out["winner"] is None else float(out["winner"] == side), "end": out["type"], "t": out["t"],
           "lost_to_guns": 0, "lost_tanks": 0, "guns_out": 0, "guns_by_squads": 0, "guns_ducked": 0, "found_by_squads": 0,
           "clock_stopped": 0, "squads_lost": 0, "squads_lost_to": {}, "men_down": 0, "men_by": {}, "foe_men_down": 0,
           "stuck": 0, "falls_back": 0, "kills_by_squads": 0, "duck_s": 0.0, "pinned": 0}
    ducking, ducked, stopped, mg, out_already = {}, {}, None, {}, set()
    for e in events:
        kind, unit, by = e["type"], e.get("unit"), e.get("by")
        mine = isinstance(unit, str) and unit[0] == side
        how = "guns" if by in guns else "rifles" if by in squads else "unknown" if by is None else \
            "mg" if mg.get(by) == e["t"] else "he"
        if kind == "burst" and unit in tanks:
            mg[unit] = e["t"]
        elif kind == "status" and e["status"] != FIGHTING and unit not in out_already:
            out_already.add(unit)                           # one that is left and then burns out is lost only once
            if unit in ducking:
                ducked[unit] = ducked.get(unit, 0.0) + e["t"] - ducking.pop(unit)
            if mine and unit in tanks:
                row["lost_tanks"] += 1
                row["lost_to_guns"] += by in guns
            elif mine and unit in squads:
                row["squads_lost"] += 1
                row["squads_lost_to"][how] = row["squads_lost_to"].get(how, 0) + 1
            elif not mine:
                row["kills_by_squads"] += by in squads
                if unit in guns:
                    row["guns_out"] += 1
                    row["guns_by_squads"] += by in squads
        elif kind == "man" and e["state"] == "down":
            if mine:
                row["men_down"] += 1
                row["men_by"][how] = row["men_by"].get(how, 0) + 1
            else:
                row["foe_men_down"] += 1
        elif kind == "duck" and unit in guns and not mine:
            if e["state"] == "on" and by in squads:
                ducking[unit] = e["t"]
            elif e["state"] == "off" and unit in ducking:
                ducked[unit] = ducked.get(unit, 0.0) + e["t"] - ducking.pop(unit)
        elif kind == "spotted" and e["side"] == side and "squad" in e:
            row["found_by_squads"] += 1
        elif kind == "hill":
            if stopped is not None:
                row["clock_stopped"] += e["t"] - stopped
            stopped = e["t"] if e.get("stopped", "?")[:1] == side else None
        elif kind in ("stuck", "falls_back") and mine and unit in squads:
            row[kind] += 1
        elif kind == "pinned" and mine and e["state"] == "on":
            row["pinned"] += 1
    if stopped is not None:
        row["clock_stopped"] += out["t"] - stopped
    for unit, t in ducking.items():
        ducked[unit] = ducked.get(unit, 0.0) + out["t"] - t
    for seconds in ducked.values():
        row["duck_s"] += seconds
        row["guns_ducked"] += seconds >= 10
    row["duck_s"] = round(row["duck_s"], 1)
    return row


# -- the numbers -----------------------------------------------------------------

def spread(values: list[float]) -> tuple[float, float]:
    """The mean and the half width of its 95% range."""
    n = len(values)
    mean = sum(values) / n
    return mean, MORE * sqrt(sum((v - mean) * (v - mean) for v in values) / max(1, n - 1) / n)


def table(rows: list[dict]) -> str:
    out = []
    for foe in sorted({r["foe"] for r in rows if r["arm"] in (*ARMS, *EXTRA)}):
        arms = {arm: {(r["seed"], r["side"]): r for r in rows if r["arm"] == arm and r["foe"] == foe}
                for arm in (*ARMS, *EXTRA)}
        out += [f"\nagainst {foe}", f"{'':14}{'n':>5}{'wins':>8}{'to guns':>9}{'tanks':>7}{'guns out':>9}{'by sqds':>8}"
                f"{'ducked':>8}{'found':>7}{'clock':>7}{'sq lost':>8}{'men':>6}{'time':>6}{'by time':>8}{'s/min':>7}{'kB/min':>8}"]
        for arm, held in arms.items():
            if not held:
                continue
            these = list(held.values())

            def mean(key: str) -> float:
                return sum(r[key] for r in these) / len(these)
            times = sorted(r["t"] for r in these)
            out.append(f"{arm:14}{len(these):>5}{100 * mean('win'):>7.1f}%{mean('lost_to_guns'):>9.2f}{mean('lost_tanks'):>7.2f}"
                       f"{mean('guns_out'):>9.2f}{mean('guns_by_squads'):>8.2f}{mean('guns_ducked'):>8.2f}{mean('found_by_squads'):>7.2f}"
                       f"{mean('clock_stopped'):>7.1f}{mean('squads_lost'):>8.2f}{mean('men_down'):>6.1f}{times[len(times) // 2]:>6.0f}"
                       f"{100 * sum(r['end'] == 'time' for r in these) / len(these):>7.1f}%"
                       f"{60 * mean('engine_s') / mean('t'):>7.2f}{60 * mean('bytes') / 1000 / mean('t'):>8.0f}")
        base = arms["combined"]
        for arm, held in arms.items():
            both = [key for key in base if key in held] if arm != "combined" else []
            if both:
                win, wide = spread([100 * (base[k]["win"] - held[k]["win"]) for k in both])
                lost, width = spread([base[k]["lost_to_guns"] - held[k]["lost_to_guns"] for k in both])
                out.append(f"combined - {arm}: wins {win:+.1f} +- {wide:.1f} points, tanks lost to guns "
                           f"{lost:+.2f} +- {width:.2f} ({len(both)} pairs)")
        lost, men = {}, {}
        for r in base.values():
            for total, one in ((lost, r["squads_lost_to"]), (men, r["men_by"])):
                for how, n in one.items():
                    total[how] = total.get(how, 0) + n
        out.append(f"combined's squads were lost to {lost}, its men to {men}")
    duels = [r for r in rows if r["arm"] in STYLES and r.get("balance")]
    if duels:
        out += ["\nbalance: wins of the row against the column (both sides), and against all the others",
                f"{'':10}" + "".join(f"{s:>10}" for s in STYLES) + f"{'all':>10}"]
        for style in STYLES:
            cells, every = [], []
            for other in STYLES:
                wins = [r["win"] for r in duels if r["arm"] == style and r["foe"] == other] \
                    + [1 - r["win"] for r in duels if r["arm"] == other and r["foe"] == style]
                every += wins if other != style else []
                cells.append(f"{100 * sum(wins) / len(wins):>9.0f}%" if wins and other != style else f"{'-':>10}")
            mean, wide = spread(every)
            out.append(f"{style:10}" + "".join(cells) + f"{100 * mean:>6.0f}+-{100 * wide:.0f}")
        times = sorted(r["t"] for r in duels)
        ends: dict[str, int] = {}
        for r in duels:
            ends[r["end"]] = ends.get(r["end"], 0) + 1
        out.append(f"{len(duels)} battles, median {times[len(times) // 2]:.0f} s, ends {ends}")
    return "\n".join(out)


def jobs(args) -> list[dict]:
    first, _, last = args.seeds.partition("-")
    seeds = range(int(first), int(last or first) + 1)
    if args.what == "balance":
        return [{"arm": a, "foe": b, "seed": seed, "side": "a", "balance": True}
                for seed in seeds for a in STYLES for b in STYLES if a != b]
    return [{"arm": arm, "foe": foe, "seed": seed, "side": side}
            for seed in seeds for foe in args.foe.split(",") for side in ("a", "b") for arm in args.arms.split(",")]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("play", "balance", "table"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds")
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--foe", default="ambusher")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()] if args.out.exists() else []
    if args.what != "table":
        done = {(r["arm"], r["foe"], r["seed"], r["side"], r.get("balance", False)) for r in rows}
        todo = [j for j in jobs(args) if (j["arm"], j["foe"], j["seed"], j["side"], j.get("balance", False)) not in done]
        with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as handle:
            for future in as_completed([pool.submit(play, job) for job in todo]):
                rows.append(future.result())
                handle.write(json.dumps(rows[-1]) + "\n")
                handle.flush()
    print(table(rows))


if __name__ == "__main__":
    main()
