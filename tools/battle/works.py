"""Whether field works do their job (docs/battle-fields-plan.md, section 6).

    python tools/battle/works.py bench [--seeds 20]
    python tools/battle/works.py play OUT.jsonl --seeds 24001-24005 [--arms works,none] [--keep DIR]
    python tools/battle/works.py table OUT.jsonl

``bench``: one rifle squad in the open, at the edge of a wood, behind sandbags, in a trench and in a bunker, for four
minutes under the same fire: three rifle squads 100 m before it, two 75 m behind it, a tank with a short 75 mm gun
250 m before it. It does not shoot back, so that the fire stays the same, and is seen wherever it is. How many of its men are left, and how long it holds out.

``play``: battles of all 25 pairs of scripted commanders on every seed, on the same battlefield with works and
without. Those already in OUT are not played again. ``--keep`` leaves the runs of the arm with works in DIR.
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

from frontlines.battle import parts, runner, sim  # noqa: E402
from frontlines.battle.commanders import STYLES, ScriptedCommander  # noqa: E402
from frontlines.battle.model import FIGHTING, Arena, Force  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

PLACES = ("open", "wood", "wall", "trench", "bunker")
FIRES = {"rifles in front": [("rifles", 100, 30), ("rifles", 100, 0), ("rifles", 100, -30)],
         "rifles behind": [("rifles", -75, 15), ("rifles", -75, -15)],
         "tank with HE": [("tank", 250, 0)]}
TANK = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium", "gun": "75s",
        "armour": {"hull": {"front": 50, "side": 30, "rear": 20}, "turret": {"front": 50, "side": 30, "rear": 20}}}


def flat(catalog: dict, place: str) -> Arena:
    """A flat field with one place to be in at (400, 500), which faces east."""
    arena = Arena(1, "Flat", 1024.0, 8.0, 129, [[0.0] * 129 for _ in range(129)], [], [], [],
                  {"id": "hill", "name": "Hill", "x": 512.0, "y": 900.0, "r": 60.0}, {"a": [0.0, 240.0], "b": [784.0, 1024.0]}, [])
    if place == "wood":
        arena.woods = [{"id": "w1", "name": "Wood", "x": 366.0, "y": 500.0, "r": 40.0}]
    elif place != "open":
        size = catalog["works"][place]["size"]
        rows = [[400.0, 500.0, 0.0]] if place == "bunker" else [[400.0, 500.0 + k * size[1], 0.0] for k in (-1, 0, 1)]
        arena.works = [{"id": f"{place}1", "kind": place, "name": place, "x": 400.0, "y": 500.0, "heading": 0.0, "size": size, "parts": rows}]
    return arena


def stand(place: str, fire: str, seed: int, seconds: int = 240, tell=None) -> tuple[int, float, bool]:
    """Men left, how long the squad held out, and whether it was in the work when the fire began."""
    catalog = parts.load_catalog()
    catalog["end"].update(round_s=20, quiet_s=1e9, rounds=1000)
    catalog["squads"]["sight"]["size"], catalog["sight"]["in_wood"] = 3.0, 1.0     # it is seen wherever it is
    forces = {}
    for side, group in (("a", [("rifles", 0, 0)]), ("b", FIRES[fire])):
        force = forces[side] = Force(side, {}, [], [])
        for i, (kind, far, left) in enumerate(group):
            men = kind == "rifles"
            design = {"name": "Men", "hull": "squad", "weapon": "rifles"} if men else TANK
            spec, bad = (parts.make_squad if men else parts.make_spec)(catalog, design)
            assert spec, bad
            (force.squad_specs if men else force.specs)[spec.name] = spec
            (force.squads if men else force.machines).append({"id": f"{side}{i + 1}", "design": spec.name, "x": 396.0 + far, "y": 500.0 + left,
                                                             "heading": 0.0 if side == "a" or far < 0 else 3.1415926})
    world = sim.new_world(catalog, flat(catalog, place), forces, seed)
    quiet = {"action": "hold", "fire": "hold", "speed": "full", "face": [400.0, 500.0]}
    face = [900.0, 500.0] if FIRES[fire][0][1] > 0 else [0.0, 500.0]
    go = {"action": "move", "to": [400.0 if place != "wood" else 398.0, 500.0], "fire": "hold", "speed": "full", "face": [900.0, 500.0]}
    first = {"a1": go, **{uid: quiet for uid in (*world.machines, *world.squads) if uid[0] == "b"}}
    sim.play_round(world, {"a": {"a1": first.pop("a1")}, "b": first})
    squad = world.squads["a1"]
    ready = place in ("open", "wood") or squad.mind.get("post", {}).get("work") is not None
    fight = {uid: ({**quiet, "fire": "free"} if uid in world.squads else {"action": "attack", "target": "a1", "fire": "free", "speed": "full"})
             for uid in first}
    held = float(seconds)
    for k in range(seconds // 20):
        if world.outcome is not None:
            break
        orders = {"a": {"a1": {"action": "hold", "fire": "hold", "speed": "full", "face": face}}, "b": fight} if k == 0 else {"a": {}, "b": {}}
        for e in sim.play_round(world, orders).events:
            if tell is not None:
                tell(e)
            if e["type"] == "status" and e["unit"] == "a1" and e["status"] != FIGHTING:
                held = min(held, e["t"] - 20)
        if squad.status != FIGHTING:
            break
    return len(squad.up()), held, ready


def bench(seeds: int, workers: int) -> None:
    print(f"{'':18}" + "".join(f"{place:>20}" for place in PLACES) + "\n(men left of 8, seconds held of 240, times it gave up)")
    with ProcessPoolExecutor(workers) as pool:
        for fire in FIRES:
            line = f"{fire:18}"
            for place in PLACES:
                got = list(pool.map(stand, [place] * seeds, [fire] * seeds, range(1, seeds + 1)))
                line += f"{sum(g[0] for g in got) / seeds:9.1f}{sum(g[1] for g in got) / seeds:5.0f}s{sum(g[1] < 240 for g in got):3}" \
                        + (" " if all(g[2] for g in got) else "!") + " "
            print(line, flush=True)


# -- whole battles ------------------------------------------------------------------------

def play(job: dict) -> dict:
    specs = {side: {"kind": "scripted", "strategy": job[side]} for side in ("a", "b")}
    commanders = {side: ScriptedCommander(job[side]) for side in ("a", "b")}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(job.pop("keep", None) or folder)
        began = time.process_time()
        run = runner.create_battle(root, f"{job['a']}-{job['b']}-{job['seed']}", job["seed"], specs, commanders,
                                   works=job["arm"] == "works")
        manifest = runner.play_battle(run, commanders)
        took = time.process_time() - began
        return {**job, **count(run, manifest), "engine_s": round(took, 2)}


def count(run: Path, manifest: dict) -> dict:
    """What there is to say of one battle: who won, and what the works were good for."""
    out = manifest["outcome"]
    row = {"win": out["winner"], "end": out["type"], "t": out["t"], "rounds": manifest["latest_turn"], "in": {}, "squad_rounds": 0,
           "work": {}, "hit_works": 0, "stuck": 0, "squads": 0, "squads_lost": 0, "pits": 0, "guns": 0, "men_down": 0}
    forces = read_json(run / "forces.json")
    row["squads"] = sum(len(forces[s].get("squads", [])) for s in ("a", "b"))
    kinds, taken, broken = {w["id"]: w["kind"] for w in read_json(run / "arena.json").get("works", [])}, Counter(), Counter()
    for n in range(manifest["latest_turn"] + 1):
        world = runner.load_world(run, n)
        if n == 0:
            guns = [m for m in world.machines.values() if world.spec(m).fixed]
            row["guns"] = len(guns)
            row["pits"] = sum(any(work.get("pit") and abs(work["x"] - m.pos[0]) + abs(work["y"] - m.pos[1]) < 1 for work in world.arena.works)
                              for m in guns)
            continue
        for squad in world.squads.values():
            if squad.status == FIGHTING:
                row["squad_rounds"] += 1
                if squad.mind.get("post", {}).get("work"):
                    taken[kinds[squad.mind["post"]["work"]]] += 1
        for e in read_json(runner.round_path(run, n))["events"]:
            if e["type"] == "work":
                broken[f"{kinds[e['work']]} {e['state']} by {e['how']}"] += 1
            row["hit_works"] += e["type"] == "impact" and e["what"] == "work"
            row["stuck"] += e["type"] == "stuck"
            row["men_down"] += e["type"] == "man" and e["state"] == "down"
            row["squads_lost"] += e["type"] == "status" and e["unit"] in world.squads
    row["in"], row["work"] = dict(sorted(taken.items())), dict(sorted(broken.items()))
    return row


def mean(values: list[float]) -> str:
    n = len(values)
    middle = sum(values) / n
    return f"{middle:.3g} ± {1.96 * sqrt(sum((v - middle) ** 2 for v in values) / max(1, n - 1) / n):.2g}"


def table(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    arms = {arm: {(r["seed"], r["a"], r["b"]): r for r in rows if r["arm"] == arm} for arm in ("none", "works")}
    for arm, held in arms.items():
        these = list(held.values())
        if not these:
            continue
        print(f"\n{arm}: {len(these)} battles")
        print("  won by a", mean([0.5 if r["win"] is None else float(r["win"] == "a") for r in these]),
              "  draws", sum(r["win"] is None for r in these), "  ends", dict(Counter(r["end"] for r in these)))
        for key in ("t", "men_down", "squads_lost", "stuck", "hit_works"):
            print(f"  {key}", mean([r[key] for r in these]), end="")
        print(f"\n  engine s per minute of battle {60 * sum(r['engine_s'] for r in these) / sum(r['t'] for r in these):.3g}")
        for style in STYLES:
            mine = [0.5 if r["win"] is None else float(r["win"] == s) for r in these for s in ("a", "b") if r[s] == style and r["a"] != r["b"]]
            print(f"  {style} {mean(mine)}" if mine else "", end="")
        print()
        if arm == "works":
            inside, broken = Counter(), Counter()
            for r in these:
                inside.update(r["in"])
                broken.update(r["work"])
            print("  squads in works at the end of a round:", dict(inside), "of", sum(r["squad_rounds"] for r in these))
            print("  battles where a squad was in one:", sum(bool(r["in"]) for r in these), "  guns in pits", sum(r["pits"] for r in these), "of",
                  sum(r["guns"] for r in these))
            print("  broken:", dict(broken))
    both = [k for k in arms["none"] if k in arms["works"]]
    if both:
        print(f"\nworks less none, {len(both)} pairs: length", mean([arms["works"][k]["t"] - arms["none"][k]["t"] for k in both]),
              " other winner", sum(arms["works"][k]["win"] != arms["none"][k]["win"] for k in both))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("bench", "play", "table"))
    parser.add_argument("out", nargs="?", type=Path)
    parser.add_argument("--seeds", default="20")
    parser.add_argument("--arms", default="works,none")
    parser.add_argument("--keep", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.what == "bench":
        bench(int(args.seeds), args.workers)
        return
    if args.out is None:
        parser.error("name a file")
    if args.what == "table":
        table(args.out)
        return
    low, _, high = args.seeds.partition("-")
    done = set()
    if args.out.exists():
        done = {(r["arm"], r["seed"], r["a"], r["b"]) for r in map(json.loads, args.out.read_text(encoding="utf-8").splitlines())}
    jobs = [{"arm": arm, "seed": seed, "a": a, "b": b, **({"keep": str(args.keep)} if args.keep and arm == "works" else {})}
            for seed in range(int(low), int(high or low) + 1) for a in STYLES for b in STYLES for arm in args.arms.split(",")
            if (arm, seed, a, b) not in done]
    with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as out:
        for future in as_completed([pool.submit(play, job) for job in jobs]):
            out.write(json.dumps(future.result()) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
