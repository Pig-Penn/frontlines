"""Whether planes and anti-aircraft guns are worth their points (docs/battle-fields-plan.md, section 7).

    python tools/battle/air.py bench [--seeds 20]
    python tools/battle/air.py play OUT.jsonl --seeds 25001-25018 [--arms none,plane,gun,both] [--keep DIR]
    python tools/battle/air.py table OUT.jsonl

``bench``: one plane against one target that stands in the open, for two minutes, with an anti-aircraft gun beside it
or without. How often each is out of the fight.

``play``: a commander who may bring a plane (hunter, raider) against one who may bring an anti-aircraft gun (ambusher,
combined), from both sides of the field, on every seed: neither does (``none``), only the plane comes (``plane``), only
the gun (``gun``), or both. Steady, who has nothing against planes, meets them in ``none`` and ``plane``. What a
commander leaves at home for a plane or a gun is in ``commanders.AIR``. Those already in OUT are not played again.
``--keep`` leaves the runs in DIR.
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
from frontlines.battle.arena import generate_arena  # noqa: E402
from frontlines.battle.commanders import ScriptedCommander  # noqa: E402
from frontlines.battle.model import FIGHTING  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

FLIERS, GUNNERS = ("hunter", "raider"), ("ambusher", "combined")
ARMS = {"none": (False, False), "plane": (True, False), "gun": (False, True), "both": (True, True)}

TANK = {"name": "Tank", "hull": "medium", "engine": "e300", "tracks": "standard", "turret": "medium", "gun": "75l",
        "armour": {"hull": {"front": 95, "side": 30, "rear": 15}, "turret": {"front": 105, "side": 30, "rear": 20}}}
PLATE = {"turret": "flak_mount", "armour": {"turret": {"front": 10}}, "gun": "37aa"}
FOES = {"tank": TANK, "rifles": {"name": "Rifles", "hull": "squad", "weapon": "rifles"},
        "field gun": {"name": "Gun", "hull": "mount", "turret": "shield", "gun": "50", "armour": {"turret": {"front": 40}}},
        "flak gun": {"name": "Flak", "hull": "flak_gun", **PLATE},
        "flak truck": {"name": "Flak truck", "hull": "flak_truck", "engine": "e100", "tracks": "tyres", **PLATE}}
PLANES = {"bombs": {"name": "Plane", "hull": "attack_plane", "stores": "bombs"}, "rockets": {"name": "Plane", "hull": "attack_plane", "stores": "rockets"},
          "fighter": {"name": "Plane", "hull": "fighter"}}


def duel(plane: str, foe: str, guard: str | None, seed: int, rounds: int = 4) -> tuple[bool, bool, bool]:
    """Whether the target is out, the plane lost, and the plane damaged and sent home."""
    catalog = parts.load_catalog(planes=True)
    catalog["end"].update(quiet_s=1e9, stranded_s=1e9, hill_s=1e9)
    arena = generate_arena(seed)
    arena.woods, arena.houses = [], []
    scout = {"name": "Eyes", "hull": "squad", "weapon": "rifles"}
    a = parts.check_force(catalog, arena, "a", {"designs": [scout, PLANES[plane]], "force": [{"design": "Eyes", "at": [120, 900]}, {"design": "Plane"}], "plan": ""})
    b = parts.check_force(catalog, arena, "b", {"designs": [FOES[foe], *([FOES[guard]] if guard else [])], "plan": "",
                                               "force": [{"design": FOES[foe]["name"], "at": [800, 512]}, *([{"design": FOES[guard]["name"], "at": [840, 512]}] if guard else [])]})
    assert not a.rejections and not b.rejections, (a.rejections, b.rejections)
    world = sim.new_world(catalog, arena, {"a": a, "b": b}, seed)
    for _ in range(rounds):
        if world.outcome is None:
            sim.play_round(world, {"a": {"a2": {"action": "strike", "to": [800, 512]}}, "b": {}})
    flier = world.planes["a2"]
    lost = flier.status != FIGHTING
    return world.unit("b1").status != FIGHTING, lost, not lost and any(state != "ok" for state in flier.parts.values())


def bench(seeds: int, workers: int) -> None:
    print(f"of {seeds}: target out / plane lost / plane sent home damaged")
    cases = [(foe, None) for foe in FOES] + [("tank", "flak gun"), ("tank", "flak truck")]
    print(f"{'':10}" + "".join(f"{foe + (' + ' + guard if guard else ''):>20}" for foe, guard in cases))
    with ProcessPoolExecutor(workers) as pool:
        for plane in PLANES:
            line = f"{plane:10}"
            for foe, guard in cases:
                got = list(pool.map(duel, [plane] * seeds, [foe] * seeds, [guard] * seeds, range(1, seeds + 1)))
                line += f"{' / '.join(str(sum(g[i] for g in got)) for i in range(3)):>20}"
            print(line, flush=True)


# -- whole battles ------------------------------------------------------------------------

def play(job: dict) -> dict:
    """One battle: ``flier`` against ``other``, on side ``side`` of the field."""
    side, foe = job["side"], "b" if job["side"] == "a" else "a"
    commanders = {side: ScriptedCommander(job["flier"]), foe: ScriptedCommander(job["other"])}
    commanders[side].air, commanders[foe].air = ARMS[job["arm"]]
    specs = {s: {"kind": "scripted", "strategy": commanders[s].name} for s in ("a", "b")}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(job.pop("keep", None) or folder)
        began = time.process_time()
        run = runner.create_battle(root, f"{specs['a']['strategy']}-{specs['b']['strategy']}-{job['seed']}-{job['arm']}", job["seed"], specs,
                                   commanders, planes=job["arm"] != "none")
        manifest = runner.play_battle(run, commanders)
        took = time.process_time() - began
        return {**job, **count(run, manifest, side), "engine_s": round(took, 2)}


def count(run: Path, manifest: dict, side: str) -> dict:
    """What there is to say of one battle, for the side of the flier."""
    out, foe = manifest["outcome"], "b" if side == "a" else "a"
    forces, last = read_json(run / "forces.json"), runner.load_world(run, manifest["latest_turn"])
    planes = {p["id"] for s in ("a", "b") for p in forces[s].get("planes", [])}
    cost = {u["id"]: forces[s][kind][u["design"]]["cost"] for s in ("a", "b") for group, kind in (("machines", "specs"), ("squads", "squad_specs"))
            for u in forces[s].get(group, [])}
    guns = {m.id for m in last.machines.values() if last.spec(m).turret.get("sky")}
    row = {"win": None if out["winner"] is None else out["winner"] == side, "end": out["type"], "t": out["t"], "outs": 0, "by_plane": 0, "worth": 0, "own": 0,
           "by_gun": 0, "drops": 0, "tracers": 0, "plane_lost": 0, "plane_hurt": 0, "plane_by": None, "gun_out": 0, "guns": len(guns)}
    out_already: set[str] = set()
    for n in range(1, manifest["latest_turn"] + 1):
        for e in read_json(runner.round_path(run, n))["events"]:
            if e["type"] == "status" and e["unit"] in planes:
                row["plane_lost"] += 1
                row["plane_by"] = "gun" if e["by"] in guns else "small arms" if e["by"] else "ground"
            elif e["type"] == "status" and e["unit"] not in out_already:        # an abandoned one may still burn out
                out_already.add(e["unit"])
                enemy = e["unit"][0] == foe
                row["outs"] += enemy
                row["gun_out"] += e["unit"] in guns
                if e.get("by") in planes:
                    row["by_plane"] += enemy
                    row["worth"] += cost[e["unit"]] if enemy else 0
                    row["own"] += not enemy
                if e.get("by") in guns and not enemy:
                    row["by_gun"] += 1
            elif e["type"] == "air":
                row["drops"] += e["what"] == "drop"
                row["tracers"] += e["what"] == "tracer"
    row["plane_hurt"] = sum(p.status == FIGHTING and any(state != "ok" for state in p.parts.values()) for p in last.planes.values())
    row["alone"] = bool(row["win"] and row["outs"] and row["outs"] == row["by_plane"])
    return row


def mean(values: list[float]) -> str:
    n = len(values)
    middle = sum(values) / n
    return f"{middle:.3g} ± {1.96 * sqrt(sum((v - middle) ** 2 for v in values) / max(1, n - 1) / n):.2g}"


def won(row: dict) -> float:
    return 0.5 if row["win"] is None else float(row["win"])


def table(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    arms = {arm: {(r["seed"], r["side"], r["flier"], r["other"]): r for r in rows if r["arm"] == arm} for arm in ARMS}
    for arm, held in arms.items():
        these = list(held.values())
        if not these:
            continue
        print(f"\n{arm}: {len(these)} battles, draws {sum(r['win'] is None for r in these)}, ends {dict(Counter(r['end'] for r in these))}, seconds {mean([r['t'] for r in these])},"
              f" engine s per minute of battle {60 * sum(r['engine_s'] for r in these) / sum(r['t'] for r in these):.3g}")
        print("  the flier's side wins", mean([won(r) for r in these]), "", "  ".join(
            f"{flier}-{other} {sum(won(r) for r in these if (r['flier'], r['other']) == (flier, other)) / max(1, sum((r['flier'], r['other']) == (flier, other) for r in these)):.2f}"
            for flier in FLIERS for other in (*GUNNERS, "steady")))
        if ARMS[arm][0]:
            print("  a plane puts out", mean([r["by_plane"] for r in these]), "worth", mean([r["worth"] for r in these]), " own", sum(r["own"] for r in these),
                  " bombs", mean([r["drops"] for r in these]), " lost", mean([r["plane_lost"] for r in these]), dict(Counter(r["plane_by"] for r in these if r["plane_by"])),
                  " sent home hurt", mean([r["plane_hurt"] for r in these]), " won by planes alone", sum(r["alone"] for r in these))
        if ARMS[arm][1]:
            print("  the gun puts out on the ground", mean([r["by_gun"] for r in these if r["guns"]]), " is put out", mean([r["gun_out"] for r in these if r["guns"]]))
    for name, one, two, others in (("a plane, no gun there", "plane", "none", (*GUNNERS, "steady")), ("a plane, no gun there, same foes", "plane", "none", GUNNERS),
                                   ("a plane, a gun there", "both", "gun", GUNNERS), ("a gun, no plane (for the flier)", "gun", "none", GUNNERS),
                                   ("a gun against a plane (for the flier)", "both", "plane", GUNNERS)):
        for flier in (FLIERS, *((f,) for f in FLIERS)):
            pairs = [k for k in arms[one] if k in arms[two] and k[2] in flier and k[3] in others]
            if pairs:
                print(f"{name + ', ' + '/'.join(flier):62} {len(pairs):4} pairs: wins", mean([won(arms[one][k]) - won(arms[two][k]) for k in pairs]),
                      " seconds", mean([arms[one][k]["t"] - arms[two][k]["t"] for k in pairs]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("bench", "play", "table"))
    parser.add_argument("out", nargs="?", type=Path)
    parser.add_argument("--seeds", default="20")
    parser.add_argument("--arms", default="none,plane,gun,both")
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
        done = {(r["arm"], r["seed"], r["side"], r["flier"], r["other"]) for r in map(json.loads, args.out.read_text(encoding="utf-8").splitlines())}
    jobs = [{"arm": arm, "seed": seed, "side": side, "flier": flier, "other": other, **({"keep": str(args.keep)} if args.keep else {})}
            for seed in range(int(low), int(high or low) + 1) for flier in FLIERS for other in (*GUNNERS, "steady") for side in ("a", "b")
            for arm in args.arms.split(",") if (other in GUNNERS or not ARMS[arm][1]) and (arm, seed, side, flier, other) not in done]
    with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as out:
        for future in as_completed([pool.submit(play, job) for job in jobs]):
            out.write(json.dumps(future.result()) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
