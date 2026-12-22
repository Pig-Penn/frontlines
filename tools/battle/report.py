"""A digest of battles with AI commanders, read from their files.

    python tools/battle/report.py RUN_DIR            what each side built, said and did
    python tools/battle/report.py RUN_DIR --texts    and what it was told, word for word
    python tools/battle/report.py --table RUNS_DIR   the numbers over every battle in a folder

Reads only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import briefing, parts  # noqa: E402
from frontlines.battle.ai import again  # noqa: E402
from frontlines.battle.model import SIDES  # noqa: E402
from frontlines.battle.runner import load_world, round_path  # noqa: E402
from frontlines.battle.sim import view_of  # noqa: E402
from frontlines.storage import read_json  # noqa: E402


def name_of(spec: dict) -> str:
    text = str(spec.get("model") or spec.get("strategy"))
    return f"{text}@{spec['think']}" if "think" in spec else f"{text}@{spec['effort']}" if "effort" in spec else text


def told(run: Path, number: int, side: str) -> str:
    """What the side was told before round ``number``."""
    last = read_json(round_path(run, number - 1)) if number > 1 else None
    return briefing.orders_text(view_of(load_world(run, number - 1), side, last))


def show(run: Path, texts: bool) -> None:
    manifest, forces = read_json(run / "run.json"), read_json(run / "forces.json")
    print(run.name, "|", " vs ".join(name_of(n["leader"]) for n in manifest["nations"]), "|", manifest["outcome"])
    for side in SIDES:
        force = forces[side]
        print(f"\n== {side}: {force['plan']}")
        for name, design in force["designs"].items():
            count = sum(m["design"] == name for m in force["machines"])
            plates = " ".join("/".join(str(design["armour"][box][f]) for f in ("front", "side", "rear"))
                              for box in ("hull", "turret"))
            print(f"   {count} x {name}: {design['hull']} {design['engine']} {design['turret']} {design['gun']} "
                  f"{plates}, cost {force['specs'][name]['cost']}")
        for attempt in force.get("model", {}).get("attempts", []):
            print("   try:", attempt["missed"] or [f"{r['path']}: {r['reason'][:90]}" for r in attempt["rejections"]])
    for number in range(1, manifest["latest_turn"] + 1):
        data = read_json(round_path(run, number))
        for side in SIDES:
            given = data["orders"][side]
            if texts and "model" in given:
                print(f"\n---- told {side}, round {number}\n{told(run, number, side)}")
            print(f"\n== round {number} {side}: {given['plan']}")
            raw = given["raw"] if isinstance(given["raw"], dict) else {}
            for order in raw.get("orders") or []:
                print("  ", json.dumps(order, ensure_ascii=False))
            for r in given["rejections"]:
                print("   REFUSED", r["path"], r["reason"])
            if given.get("model", {}).get("missed"):
                print("   MISSED", given["model"]["missed"])
        print("  ", [f"{e['t']:.0f} {e['unit']} {e['status']} by {e['by']}" for e in data["events"]
                     if e["type"] == "status"], data["state"]["hill"])


def table(folder: Path) -> None:
    """One line for each AI commander and kind of opponent, then the battles."""
    rows: dict[tuple, dict] = {}
    for path in sorted(folder.glob("*/run.json")):
        manifest = read_json(path)
        if manifest.get("mode") != "battle" or manifest["status"] != "finished":
            continue
        run, forces, out = path.parent, read_json(path.parent / "forces.json"), manifest["outcome"]
        who = {n["id"]: n["leader"] for n in manifest["nations"]}
        catalog, arena = parts.ready(read_json(run / "parts.json")), load_world(run, 0).arena
        rounds = [read_json(round_path(run, n)) for n in range(1, manifest["latest_turn"] + 1)]
        print(f"{run.name}: {out['type']}, {out['winner'] or 'draw'}, {out['t']:.0f} s, {out['turn']} rounds")
        for side in SIDES:
            if "model" not in forces[side]:
                continue
            foe = who["b" if side == "a" else "a"]
            row = rows.setdefault((name_of(who[side]), "itself" if foe == who[side] else name_of(foe),
                                   manifest["settings"]["round_s"]), {
                "battles": 0, "won": 0, "drawn": 0, "first": 0, "legal": 0, "calls": 0, "spent": 0,
                "build_s": 0.0, "answers": 0, "missed": 0, "answer_s": [], "orders": 0, "refused": 0})
            built, checked = forces[side]["model"], []
            for attempt in built.get("attempts", []):
                force = parts.check_force(catalog, arena, side, attempt["raw"])
                checked.append(not again({**catalog, "max_machines": 0}, force))
            row["battles"] += 1
            row["won"] += out["winner"] == side
            row["drawn"] += out["winner"] is None
            row["first"] += checked[:1] == [True]
            row["legal"] += any(checked)
            row["calls"] += built["calls"]
            row["build_s"] += built["latency_s"]
            row["spent"] += sum(forces[side]["specs"][m["design"]]["cost"] for m in forces[side]["machines"])
            for data in rounds:
                given = data["orders"][side]
                row["answers"] += 1
                row["missed"] += given["model"]["missed"] is not None
                row["answer_s"].append(given["model"]["latency_s"])
                raw = given["raw"] if isinstance(given["raw"], dict) else {}
                orders = raw.get("orders")
                row["orders"] += len(orders) if isinstance(orders, list) else 0
                row["refused"] += len({r["path"].split(".")[0] for r in given["rejections"]
                                       if not r["path"].endswith(".face")})
    print("\nA build is legal here when every machine had a usable design; machines past the budget or the limit are "
          "dropped and do not count against it.")
    for (who_, foe, round_s), r in sorted(rows.items()):
        n, seconds = r["battles"], sorted(r["answer_s"])
        print(f"{who_} against {foe}, {round_s} s: {n} forces, won {r['won']}, drawn {r['drawn']} | builds legal at once "
              f"{r['first']}, in the end {r['legal']}, {r['calls'] / n:.1f} calls, {r['build_s'] / n:.0f} s, "
              f"spent {r['spent'] / n:.0f} | {r['answers']} answers, {r['missed']} missed, median "
              f"{seconds[len(seconds) // 2]:.1f} s, slowest {seconds[-1]:.1f} s | {r['orders']} orders, "
              f"{r['refused']} refused")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--texts", action="store_true")
    parser.add_argument("--table", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    table(args.path) if args.table else show(args.path, args.texts)


if __name__ == "__main__":
    main()
