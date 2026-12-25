"""Whether boats are worth their points on a coast, and are sunk in their turn (docs/battle-fields-plan.md, sections 8 and 9).

    python tools/battle/sea.py play OUT.jsonl --seeds 27001-27006 [--arms land,none,one,both,planes] [--keep DIR]
    python tools/battle/sea.py table OUT.jsonl
    python tools/battle/sea.py land OUT.jsonl --seeds 1-30

``play``: every scripted commander against every other on a coast, from both sides of the field, on every seed: with no boats
(``none``), one only for the first of the two (``one``), for both (``both``), and for both with planes and anti-aircraft
guns too (``planes``); ``land`` is the same on the ordinary field. What stays at home for a boat is in ``admirals.BOATS``. Battles already in OUT are not played again.
Arm ``marine`` is the commander who lands men behind the hill, against each of the five, who bring their boats.
``--keep`` leaves the runs in DIR.
``land``: one landing craft with rifles or rockets goes for the beach beside the hill: with nobody near it, with a rifle squad on it, and with
a tank there too. Told is in how many of them the men came ashore, and still fought half a minute later.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import runner  # noqa: E402
from frontlines.battle.admirals import commander  # noqa: E402
from frontlines.battle.commanders import STYLES  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

ARMS = {"land": (False, False), "none": (False, False), "one": (True, False), "both": (True, True), "planes": (True, True), "marine": (True, True)}


def play(job: dict) -> dict:
    """One battle: ``one``, on side ``side``, against ``two``."""
    side, foe = job["side"], "b" if job["side"] == "a" else "a"
    commanders = {side: commander(job["one"]), foe: commander(job["two"])}
    commanders[side].sea, commanders[foe].sea = ARMS[job["arm"]]
    specs = {s: {"kind": "scripted", "strategy": commanders[s].name} for s in ("a", "b")}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(job.pop("keep", None) or folder)
        began = time.process_time()
        run = runner.create_battle(root, f"{specs['a']['strategy']}-{specs['b']['strategy']}-{job['seed']}-{job['arm']}{'-r' if side == 'b' else ''}", job["seed"],
                                   specs, commanders, planes=job["arm"] == "planes", field="land" if job["arm"] == "land" else "coast")
        manifest = runner.play_battle(run, commanders)
        took = time.process_time() - began
        return {**job, **count(run, manifest, side), "engine_s": round(took, 2)}


def count(run: Path, manifest: dict, side: str) -> dict:
    """What there is to say of one battle, for the first of the two."""
    out, forces, last = manifest["outcome"], read_json(run / "forces.json"), runner.load_world(run, manifest["latest_turn"])
    planes = {p["id"] for s in ("a", "b") for p in forces[s].get("planes", [])}
    cost = {u["id"]: forces[s][kind][u["design"]]["cost"] for s in ("a", "b") for group, kind in (("machines", "specs"), ("squads", "squad_specs"))
            for u in forces[s].get(group, [])}
    boats = {uid: {"hull": last.spec(last.machines[uid]).hull_id, "own": uid[0] == side, "shots": 0, "hits": 0,
                   "carries": last.spec(last.machines[uid]).hull["boat"].get("hold") is not None, "ashore": None, "outs": [], "worth": 0, "torpedoes": 0, "struck": 0, "holes": 0, "lost": None, "how": None, "by": None, "sunk": False, "aground": 0} for uid in last.boats}
    splashes, gone = 0, set()
    for n in range(1, manifest["latest_turn"] + 1):
        for e in read_json(runner.round_path(run, n))["events"]:
            boat, by = boats.get(e.get("unit")), boats.get(e.get("by"))
            if e["type"] == "status" and e["unit"] not in gone and e["unit"] not in planes:
                gone.add(e["unit"])
                if by is not None and e["unit"][0] != e["by"][0]:
                    by["outs"].append("boat" if boat else "squad" if e["unit"] in last.squads else "machine")
                    by["worth"] += cost[e["unit"]]
                if boat:
                    killer = e.get("by")
                    boat.update(lost=e["t"], how=e["reason"], by=None if killer is None else "boat" if killer in boats else "plane" if killer in planes
                                else "squad" if killer in last.squads else "gun" if last.spec(last.machines[killer]).fixed else "tank")
            elif e["type"] == "shot" and boat:
                boat["shots"] += 1
            elif e["type"] == "hit" and by is not None:
                by["hits"] += 1
            elif e["type"] == "impact" and e["what"] == "water":
                splashes += 1
            elif e["type"] == "sea":
                boat["torpedoes"] += e["what"] == "torpedo"
                boat["holes"] += e["what"] == "hole"
                boat["aground"] += e["what"] == "aground"
                if e["what"] == "ashore":
                    units = {**last.squads, **last.machines}
                    boat["ashore"] = {"t": e["t"], "lost": boat["lost"] is not None, "left": len(units[e["cargo"]].up()) if e["cargo"] in last.squads else 1}
                boat["sunk"] |= e["what"] == "sinks"
                if e["what"] == "struck":
                    boats[e["by"]]["struck"] += 1
    return {"win": None if out["winner"] is None else out["winner"] == side, "end": out["type"], "t": out["t"], "south": last.arena.sea is not None and last.arena.sea["side"] == "south",
            "first": out["winner"], "splashes": splashes, "boats": list(boats.values())}


def landing(job: dict) -> dict:
    """One landing with nobody near, or with a guard on the beach."""
    from frontlines.battle import parts, sim, water
    from frontlines.battle.coast import generate_coast
    from frontlines.battle.commanders import DESIGNS
    catalog, arena = parts.load_catalog(sea=True), generate_coast(job["seed"])
    tank = next(d for d in DESIGNS["hunter"] if d["name"] == "Hunter")
    men = [next(d for d in DESIGNS[s] if d.get("weapon") == w) for s, w in (("hunter", "rifles"), ("raider", "rockets"))]
    craft, out, x = {"name": "Craft", "hull": "landing_craft"}, -1.0 if arena.sea["side"] == "south" else 1.0, arena.hill["x"]
    y = arena.hill["y"]
    while water.depth(arena, x, y) < 0:
        y += out
    forces = {"a": parts.check_force(catalog, arena, "a", {"designs": [tank, craft, *men], "plan": "", "force": [
        {"design": "Hunter", "at": "start"}, {"design": "Craft", "at": "start"}, {"design": men[job["men"]]["name"], "at": "aboard"}]}),
              "b": parts.check_force(catalog, arena, "b", {"designs": [tank, men[0]], "plan": "", "force": [
                  {"design": "Hunter", "at": "start"}, {"design": men[0]["name"], "at": "start"}]})}
    far = arena.size - 60.0 if out < 0 else 60.0
    forces["a"].machines[0].update(x=60.0, y=far)
    guard = {"tank": forces["b"].machines[0], "rifles": forces["b"].squads[0]}
    guard["tank"].update(x=x + 25, y=y - 70 * out) if job["guard"] == "tank" else guard["tank"].update(x=arena.size - 60.0, y=far)
    guard["rifles"].update(x=x, y=y - 45 * out) if job["guard"] != "none" else guard["rifles"].update(x=arena.size - 90.0, y=far)
    world = sim.new_world(catalog, arena, forces, job["seed"])
    boat, squad = next(iter(world.boats)), forces["a"].squads[0]["id"]
    usual = {"fire": "free", "speed": "full"}
    orders = {"a": {boat: {"action": "land", "to": [x, y], **usual}, squad: {"action": "attack", "to": [arena.hill["x"], arena.hill["y"]], **usual}}, "b": {}}
    ashore = lost = None
    while world.outcome is None and world.round < 7:
        for e in sim.play_round(world, orders).events:
            lost = e["t"] if e["type"] == "status" and e["unit"] == boat and lost is None else lost
            if e["type"] == "sea" and e["what"] == "ashore":
                ashore = e["t"]
        orders["a"] = {squad: orders["a"][squad]}
    unit = world.unit(squad)
    return {**job, "arm": f"land {job['guard']}", "ashore": ashore, "lost": lost, "up": len(unit.up()), "of": len(unit.men), "fights": unit.status == "fighting",
            "good": ashore is not None and (lost is None or lost > ashore) and unit.status == "fighting"}


def mean(values: list[float]) -> str:
    n = len(values)
    middle = sum(values) / max(1, n)
    return f"{middle:.3g} ± {1.96 * sqrt(sum((v - middle) ** 2 for v in values) / max(1, n - 1) / max(1, n)):.2g}"


def won(row: dict) -> float:
    return 0.5 if row["win"] is None else float(row["win"])


def table(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    arms = {arm: {(r["seed"], r["side"], r["one"], r["two"]): r for r in rows if r["arm"] == arm} for arm in ARMS}
    for arm, held in arms.items():
        these = list(held.values())
        if not these:
            continue
        print(f"\n{arm}: {len(these)} battles, draws {sum(r['win'] is None for r in these)}, ends {dict(Counter(r['end'] for r in these))}, seconds {mean([r['t'] for r in these])},"
              f" engine s per minute of battle {60 * sum(r['engine_s'] for r in these if 'engine_s' in r) / max(1, sum(r['t'] for r in these if 'engine_s' in r)):.3g}")
        print("  west (a) wins", mean([{"a": 1.0, "b": 0.0, None: 0.5}[r["first"]] for r in these]), " by style:", "  ".join(
            f"{style} {mean([won(r) for r in these if r['one'] == style] + [1 - won(r) for r in these if r['two'] == style])}" for style in ((*STYLES, "marine") if arm == "marine" else STYLES)))
        craft = [b for r in these for b in r["boats"] if b.get("carries")]
        if craft:
            print(f"  landing craft: {len(craft)}, ashore {sum(b['ashore'] is not None and not b['ashore']['lost'] for b in craft)}, lost with men aboard"
                  f" {sum(b['ashore'] is not None and b['ashore']['lost'] for b in craft)}, still at sea {sum(b['ashore'] is None for b in craft)}")
        for hull in ("armoured_gunboat", "torpedo_boat"):
            boats = [b for r in these for b in r["boats"] if b["hull"] == hull]
            if boats:
                lost = [b for b in boats if b["lost"] is not None]
                print(f"  {hull}: {len(boats)}, lost {len(lost) / len(boats):.0%} at {mean([b['lost'] for b in lost])} s by {dict(Counter(str(b['by']) for b in lost))}, how {dict(Counter(b['how'] for b in lost))},"
                      f" under water {sum(b['sunk'] for b in boats)}")
                print("     puts out", mean([len(b["outs"]) for b in boats]), dict(Counter(o for b in boats for o in b["outs"])), "worth", mean([b["worth"] for b in boats]),
                      " shots", mean([b["shots"] for b in boats]), "hits", mean([b["hits"] for b in boats]), " holes", mean([b["holes"] for b in boats]),
                      f" aground {sum(b['aground'] > 0 for b in boats)}  torpedoes {sum(b['torpedoes'] for b in boats)}, struck {sum(b['struck'] for b in boats)}")
    print()
    for style in (None, *STYLES):
        pairs = [k for k in arms["one"] if k in arms["none"] and style in (None, k[2])]
        if pairs:
            print(f"a boat for {style or 'one side':10} {len(pairs):4} pairs: wins", mean([won(arms["one"][k]) - won(arms["none"][k]) for k in pairs]),
                  " seconds", mean([arms["one"][k]["t"] - arms["none"][k]["t"] for k in pairs]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("play", "table", "land"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="1")
    parser.add_argument("--arms", default="none,one,both")
    parser.add_argument("--keep", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.what == "land":
        low, _, high = args.seeds.partition("-")
        jobs = [{"seed": seed, "guard": guard, "men": men} for seed in range(int(low), int(high or low) + 1) for guard in ("none", "rifles", "tank") for men in (0, 1)]
        with ProcessPoolExecutor(args.workers) as pool:
            rows = list(pool.map(landing, jobs))
        args.out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8", newline="\n")
        for guard in ("none", "rifles", "tank"):
            these = [r for r in rows if r["guard"] == guard]
            print(f"{guard:7} {len(these)} landings: got ashore and fight on", mean([float(r["good"]) for r in these]), " boat lost first",
                  mean([float(r["lost"] is not None and (r["ashore"] is None or r["lost"] <= r["ashore"])) for r in these]), " men up", mean([r["up"] / r["of"] for r in these]))
        return
    if args.what == "table":
        table(args.out)
        return
    low, _, high = args.seeds.partition("-")
    done = set()
    if args.out.exists():
        done = {(r["arm"], r["seed"], r["side"], r["one"], r["two"]) for r in map(json.loads, args.out.read_text(encoding="utf-8").splitlines())}
    jobs = []
    for seed in range(int(low), int(high or low) + 1):
        for i, one in enumerate(STYLES):
            for j, two in enumerate(STYLES):
                side = "a" if (i + j + seed) % 2 else "b"
                jobs += [{"arm": arm, "seed": seed, "side": side, "one": one, "two": two, **({"keep": str(args.keep)} if args.keep else {})}
                         for arm in args.arms.split(",") if arm != "marine" and i != j and (arm, seed, side, one, two) not in done]
        if "marine" in args.arms.split(","):
            jobs += [{"arm": "marine", "seed": seed, "side": side, "one": "marine", "two": two, **({"keep": str(args.keep)} if args.keep else {})}
                     for two in STYLES for side in "ab" if ("marine", seed, side, "marine", two) not in done]
    with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as out:
        for future in as_completed(futures := {pool.submit(play, job): job for job in jobs}):
            if future.exception():
                print("FAILED", futures[future], repr(future.exception()), flush=True)
                continue
            out.write(json.dumps(future.result()) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
