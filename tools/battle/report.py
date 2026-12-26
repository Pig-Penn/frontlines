"""A digest of battles with AI commanders, read from their files.

    python tools/battle/report.py RUN_DIR            what each side built, said and did
    python tools/battle/report.py RUN_DIR --texts    and what it was told, word for word
    python tools/battle/report.py --table RUNS_DIR   the numbers over every battle in a folder

The table has a row for each AI commander, opponent and kind of offer, one over all
opponents, and, where a folder holds the same battles with and without infantry on
offer, what infantry made of the wins. "Infantry on offer" is read from ``parts.json``:
battles from before models were offered squads say it too, so keep them in other folders.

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
from frontlines.battle.model import FIGHTING, SIDES  # noqa: E402
from frontlines.battle.runner import load_world, round_path  # noqa: E402
from frontlines.battle.sim import view_of  # noqa: E402
from frontlines.storage import read_json  # noqa: E402
from tools.battle import arms, play  # noqa: E402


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
            if "boat" in force["specs"][name]["hull"]:
                guns = [f"{gun['turret']} {gun['gun']}" for gun in (design, design.get("aft")) if gun and "hold" not in force["specs"][name]["hull"]["boat"]]
                print(f"   {count} x {name}: {design['hull']}{' ' if guns else ''}{', aft '.join(guns)}, cost {force['specs'][name]['cost']}")
                continue
            plates = " ".join("/".join(str(design["armour"][box][f]) for f in ("front", "side", "rear"))
                              for box in ("hull", "turret"))
            print(f"   {count} x {name}: {design['hull']} {design['engine']} {design['turret']} {design['gun']} "
                  f"{plates}, cost {force['specs'][name]['cost']}")
        for name, spec in force.get("squad_specs", {}).items():
            count = sum(q["design"] == name for q in force.get("squads", []))
            print(f"   {count} x {name}: {spec['weapon']}, cost {spec['cost']}")
        for name, spec in force.get("plane_specs", {}).items():
            count = sum(p["design"] == name for p in force.get("planes", []))
            print(f"   {count} x {name}: {spec['kind_id']}{' with ' + spec['stores'] if spec['stores'] else ''}, cost {spec['cost']}")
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


def manner(catalog: dict, arena, forces: dict, rounds: list[dict], side: str) -> dict:
    """How a side's machines fought: the cars it bought, its orders by kind (one for
    each machine it named), how many sent a machine to the hill, how many of its machines' shells
    on the plates of enemy tanks and cars struck the side or the rear, and how many
    of those went through."""
    hulls = {m["id"]: catalog["hulls"][force["designs"][m["design"]]["hull"]]
             for force in (forces["a"], forces["b"]) for m in force["machines"]}
    own = [uid for uid in hulls if uid.startswith(side)]
    out = {"machines": len(own), "cars": sum(bool(hulls[uid].get("axles")) for uid in own), "actions": {}, "hill": 0, "hits": 0, "flank": 0,
           "through": 0}
    for data in rounds:
        for uid, order in data["orders"][side]["accepted"].items():
            if uid not in hulls:                                        # a squad: see ``footing``
                continue
            out["actions"][order["action"]] = out["actions"].get(order["action"], 0) + 1
            to = order.get("to")
            out["hill"] += to is not None and order["action"] in ("attack", "move") and \
                (to[0] - arena.hill["x"]) ** 2 + (to[1] - arena.hill["y"]) ** 2 <= arena.hill["r"] ** 2
        for e in data["events"]:
            if e["type"] != "hit" or e["by"] not in own or e["unit"].startswith(side) \
                    or hulls[e["unit"]]["fixed"] or e["result"] not in ("through", "stopped", "ricochet"):
                continue
            out["hits"] += 1
            if e["face"] in ("left", "right", "rear"):
                out["flank"] += 1
                out["through"] += e["result"] == "through"
    return out


def fought(ways: list[dict], foes: list[dict]) -> list[str]:
    """What ``manner`` found over many battles, in words. "Scouted" is a force that
    ordered it at least once."""
    def part(of: list[dict], key: str, whole: str) -> str:
        some, everything = sum(w[key] for w in of), sum(w[whole] for w in of)
        return f"{some} of {everything}" + (f" ({100 * some / everything:.0f}%)" if everything else "")

    def wins(of: list[dict]) -> str:
        return f"{len(of)}" + (f" (won {sum(w['won'] for w in of)})" if of else "")
    actions: dict[str, int] = {}
    for way in ways:
        for action, count in way["actions"].items():
            actions[action] = actions.get(action, 0) + count
    total = sum(actions.values()) or 1
    given = ", ".join(f"{a} {n} ({100 * n / total:.0f}%)" for a, n in sorted(actions.items(), key=lambda i: (-i[1], i[0])))
    minutes = sum(w["t"] for w in ways) / len(ways) / 60
    return [f"forces with cars {wins([w for w in ways if w['cars']])}, without {wins([w for w in ways if not w['cars']])}; "
            f"cars among machines {part(ways, 'cars', 'machines')}; {minutes:.1f} minutes fought on average",
            f"orders by machine: {given}; sent on to the hill {sum(w['hill'] for w in ways)}; "
            f"scouted {wins([w for w in ways if w['actions'].get('scout')])}",
            f"hits on the side or rear {part(ways, 'flank', 'hits')}, {sum(w['through'] for w in ways)} of them through; "
            f"the enemy's {part(foes, 'flank', 'hits')}"]


def tally(into: dict, key: str, more: int = 1) -> None:
    into[key] = into.get(key, 0) + more


def guns_of(catalog: dict, force: dict) -> set[str]:
    """The ids of a saved force's fixed guns."""
    return {m["id"] for m in force["machines"] if catalog["hulls"][force["designs"][m["design"]]["hull"]]["fixed"]}


def squad_orders(catalog: dict, forces: dict, rounds: list[dict], side: str) -> tuple[dict, dict]:
    """``(weapon -> action -> orders, weapon -> what was attacked -> orders)``, one
    order for each squad named."""
    own, enemy = forces[side], forces["b" if side == "a" else "a"]
    weapons = {q["id"]: own["squad_specs"][q["design"]]["weapon"] for q in own.get("squads", [])}
    guns, foot = guns_of(catalog, enemy), {q["id"] for q in enemy.get("squads", [])}
    actions: dict[str, dict] = {}
    at: dict[str, dict] = {}
    for data in rounds:
        for uid, order in data["orders"][side]["accepted"].items():
            if uid not in weapons:
                continue
            tally(actions.setdefault(weapons[uid], {}), order["action"])
            if order["action"] == "attack":
                target = order.get("target")
                what = "a place" if target is None else "a fixed gun" if target in guns \
                    else "a squad" if target in foot else "another machine"
                tally(at.setdefault(weapons[uid], {}), what)
    return actions, at


def machines_by_squads(catalog: dict, forces: dict, rounds: list[dict], side: str) -> int:
    """Enemy machines, fixed guns not counted, that the side's squads put out.
    (``arms.count`` counts enemy squads in with them.)"""
    enemy = forces["b" if side == "a" else "a"]
    wanted = {m["id"] for m in enemy["machines"]} - guns_of(catalog, enemy)
    mine = {q["id"] for q in forces[side].get("squads", [])}
    first: dict[str, str] = {}                  # who put each out; what is left and then burns is lost once
    for data in rounds:
        for e in data["events"]:
            if e["type"] == "status" and e["status"] != FIGHTING and e["unit"] in wanted:
                first.setdefault(e["unit"], e.get("by"))
    return sum(by in mine for by in first.values())


def silenced(catalog: dict, manifest: dict, forces: dict, rounds: list[dict], side: str) -> set[str]:
    """The enemy's fixed guns that the side's squads put out or kept ducking for 10 s
    or more in all, each once."""
    guns, mine = guns_of(catalog, forces["b" if side == "a" else "a"]), {q["id"] for q in forces[side].get("squads", [])}
    quiet, since, ducked, over = set(), {}, {}, set()

    def up(unit: str, t: float) -> None:
        if unit in since:
            ducked[unit] = ducked.get(unit, 0.0) + t - since.pop(unit)
    for e in (e for data in rounds for e in data["events"] if e.get("unit") in guns):
        unit = e["unit"]
        if e["type"] == "status" and e["status"] != FIGHTING and unit not in over:
            over.add(unit)
            up(unit, e["t"])
            if e.get("by") in mine:
                quiet.add(unit)
        elif e["type"] == "duck" and unit not in over:
            if e["state"] == "off":
                up(unit, e["t"])
            elif e.get("by") in mine:
                since.setdefault(unit, e["t"])
    for unit in sorted(since):
        up(unit, manifest["outcome"]["t"])
    return quiet | {unit for unit, seconds in ducked.items() if seconds >= 10}


def footing(catalog: dict, run: Path, manifest: dict, forces: dict, rounds: list[dict], side: str) -> dict:
    """What a side bought in squads, what it ordered them, and what came of it."""
    own, enemy = forces[side], forces["b" if side == "a" else "a"]
    bought: dict[str, int] = {}
    for squad in own.get("squads", []):
        tally(bought, own["squad_specs"][squad["design"]]["weapon"])
    actions, at = squad_orders(catalog, forces, rounds, side)
    numbers = arms.count(run, manifest, side)
    return {**{k: numbers[k] for k in ("guns_by_squads", "guns_out", "guns_ducked", "squads_lost", "squads_lost_to",
                                       "lost_tanks", "lost_to_guns")},
            "squads": len(own.get("squads", [])), "units": len(own.get("squads", [])) + len(own["machines"]),
            "bought": bought, "actions": actions, "at": at, "others_by_squads": machines_by_squads(catalog, forces, rounds, side),
            "foe_guns": len(guns_of(catalog, enemy)), "silenced": len(silenced(catalog, manifest, forces, rounds, side)), "won": manifest["outcome"]["winner"] == side}


def listed(counts: dict, share: bool = False) -> str:
    """Counts by name, the most first."""
    total = sum(counts.values())
    return ", ".join(f"{k} {n}" + (f" ({100 * n / total:.0f}%)" if share else "")
                     for k, n in sorted(counts.items(), key=lambda i: (-i[1], i[0])))


def added(ways: list[dict], key: str) -> dict:
    """The sum of a table of counts over many battles."""
    total: dict = {}
    for way in ways:
        for name, count in way[key].items():
            tally(total, name, count)
    return total


def on_foot(ways: list[dict]) -> list[str]:
    """What ``footing`` found over many battles, in words. The figures about fixed
    guns are over the battles in which the enemy had one."""
    def wins(of: list[dict]) -> str:
        return f"{len(of)}" + (f" (won {sum(w['won'] for w in of)})" if of else "")

    def mean(of: list[dict], key: str) -> str:
        return f"{sum(w[key] for w in of) / len(of):.2f}"
    squads, units = sum(w["squads"] for w in ways), sum(w["units"] for w in ways)
    bought = added(ways, "bought")
    lines = [f"forces with squads {wins([w for w in ways if w['squads']])}, "
             f"without {wins([w for w in ways if not w['squads']])}; squads among units {squads} of {units}"
             + (f" ({100 * squads / units:.0f}%); bought: {listed(bought)}" if squads else "")]
    for weapon in sorted(bought):
        actions = added([{"n": w["actions"].get(weapon, {})} for w in ways], "n")
        at = added([{"n": w["at"].get(weapon, {})} for w in ways], "n")
        lines.append(f"squads with {weapon}, orders: {listed(actions, True) or 'none'}"
                     + (f"; attacks at {listed(at)}" if at else ""))
    lost = added(ways, "squads_lost_to")
    lines.append(f"per battle: machines (not guns) put out by squads {mean(ways, 'others_by_squads')}; own squads lost "
                 f"{mean(ways, 'squads_lost')}" + (f" (in all to {listed(lost)})" if lost else "")
                 + f"; own machines lost {mean(ways, 'lost_tanks')}, to guns {mean(ways, 'lost_to_guns')}")
    guns = [w for w in ways if w["foe_guns"]]
    if guns:
        lines.append(f"per battle against guns ({len(guns)}): guns put out {mean(guns, 'guns_out')}, by squads "
                     f"{mean(guns, 'guns_by_squads')}; kept ducking 10 s or more by squads {mean(guns, 'guns_ducked')}")
    rifles = [w for w in guns if w["bought"].get("rifles")]
    if rifles:
        sent = [w for w in rifles if w["at"].get("rifles", {}).get("a fixed gun")]
        lines.append(f"forces with rifle squads against guns {wins(rifles)}: sent one at a gun {wins(sent)}; guns silenced by squads, "
                     f"put out or kept ducking 10 s or more, each once, {mean(rifles, 'silenced')} a battle")
    return lines


def usable(force) -> bool:
    """Whether every machine and squad of a checked build had a design that can be used."""
    return not briefing.is_standard(force) and not any(
        r["path"].startswith("force") and r["path"].endswith(".design") for r in force.rejections)


def offered(catalog: dict) -> str:
    """What was on offer besides tanks and fixed guns."""
    cars = any(h.get("axles") for h in catalog["hulls"].values())
    air = ", planes and boats" if "air" in catalog and "sea" in catalog else " and planes" if "air" in catalog else " and boats" if "sea" in catalog else ""
    if "squads" in catalog:
        return f"cars{',' if air else ' and'} infantry{air} on offer" if cars else f"infantry{air} on offer, no cars"
    return f"cars{air} on offer" if cars else "no cars on offer"


def merged(rows: list[dict]) -> dict:
    """Several rows of the table as one."""
    return {key: sum((r[key] for r in rows), type(value)()) for key, value in rows[0].items()}


def show_row(who: str, foe: str, offer: str, round_s: int, r: dict) -> None:
    n, seconds = r["battles"], sorted(r["answer_s"])
    print(f"{who} against {foe}, {offer}, {round_s} s: {n} forces, won {r['won']}, drawn {r['drawn']} | builds legal at once "
          f"{r['first']}, in the end {r['legal']}, {r['calls'] / n:.1f} calls, {r['build_s'] / n:.0f} s, "
          f"spent {r['spent'] / n:.0f} | {r['answers']} answers, {r['missed']} missed, median "
          f"{seconds[len(seconds) // 2]:.1f} s, slowest {seconds[-1]:.1f} s | {r['orders']} orders, "
          f"{r['refused']} refused")
    for line in fought(r["ways"], r["foes"]) + (on_foot(r["feet"]) if r["feet"] else []):
        print("    " + line)


def compared(gains: dict) -> str:
    """Points won more with infantry on offer. ``gains`` is one number a pair, its
    key beginning with the seed."""
    def wide(values: list[float]) -> str:
        return f"{arms.spread(values)[1]:.1f}" if len(values) > 1 else "none from one"
    values = list(gains.values())
    return (f"{arms.spread(values)[0]:+.1f} points, 95% range +- {wide(values)} by pair, "
            f"+- {wide(arms.by_seed(gains))} by seed")


def paired(battles: dict) -> list[str]:
    """The same battle with and without infantry on offer. ``battles`` is
    ``(seed, model, foe, side, cars on offer, round_s) -> {infantry on offer: win}``,
    a win 1, a draw 0.5."""
    both = {key: held for key, held in battles.items() if len(held) == 2}
    out = []
    models = sorted({key[1] for key in both})
    for model in models + (["all models"] if len(models) > 1 else []):
        these = {key: held for key, held in both.items() if model in (key[1], "all models")}
        won = [sum(held[arm] for held in these.values()) for arm in (True, False)]
        gains = {key: 100 * (held[True] - held[False]) for key, held in these.items()}
        out.append(f"{model}: {len(these)} pairs, wins with infantry on offer {won[0]:g}, without {won[1]:g}; "
                   f"{compared(gains)}")
    return out


def table(folder: Path) -> None:
    """A line for each battle, a row for each AI commander and kind of opponent,
    one over all opponents, and the pairs with and without infantry."""
    battles: dict[tuple, dict] = {}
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
            other = "b" if side == "a" else "a"
            foe = who[other]
            model, round_s = name_of(who[side]), manifest["settings"]["round_s"]
            against = "itself" if foe == who[side] else name_of(foe)
            key = (manifest["seed"], model, against, side, any(h.get("axles") for h in catalog["hulls"].values()), round_s)
            given = forces[side]["plan"] == play.CASEMATES["plan"]          # not a force of its own: rows of their own
            battles.setdefault((*key, given, "air" in catalog, "sea" in catalog), {})["squads" in catalog] = 0.5 if out["winner"] is None else float(out["winner"] == side)
            row = rows.setdefault((model, against, offered(catalog) + (", a force it was given" if given else ""), round_s), {
                "battles": 0, "won": 0, "drawn": 0, "first": 0, "legal": 0, "calls": 0, "spent": 0,
                "build_s": 0.0, "answers": 0, "missed": 0, "answer_s": [], "orders": 0, "refused": 0,
                "ways": [], "foes": [], "feet": []})
            way = manner(catalog, arena, forces, rounds, side)
            row["ways"].append({**way, "won": out["winner"] == side, "t": out["t"]})
            row["foes"].append(manner(catalog, arena, forces, rounds, other))
            if "squads" in catalog:
                row["feet"].append(footing(catalog, run, manifest, forces, rounds, side))
            built, checked = forces[side]["model"], []
            for attempt in built.get("attempts", []):
                checked.append(usable(parts.check_force(catalog, arena, side, attempt["raw"])))
            row["battles"] += 1
            row["won"] += out["winner"] == side
            row["drawn"] += out["winner"] is None
            row["first"] += checked[:1] == [True]
            row["legal"] += any(checked)
            row["calls"] += built["calls"]
            row["build_s"] += built["latency_s"]
            force = forces[side]
            row["spent"] += sum(force["specs"][m["design"]]["cost"] for m in force["machines"])
            row["spent"] += sum(force["squad_specs"][q["design"]]["cost"] for q in force.get("squads", []))
            row["spent"] += sum(force["plane_specs"][p["design"]]["cost"] for p in force.get("planes", []))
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
    print("\nA build is legal here when every machine and squad had a usable design; those past the budget or the limit "
          "are dropped and do not count against it.")
    for key, r in sorted(rows.items()):
        show_row(*key, r)
    overall: dict[tuple, list] = {}
    for (model, foe, offer, round_s), r in sorted(rows.items()):
        if foe != "itself":
            overall.setdefault((model, offer, round_s), []).append(r)
    if any(len(of) > 1 for of in overall.values()):
        print("\nOver all opponents:")
        for (model, offer, round_s), of in overall.items():
            if len(of) > 1:
                show_row(model, "all of them", offer, round_s, merged(of))
    pairs = paired(battles)
    if pairs:
        print("\nThe same battles with and without infantry on offer (model, opponent, side and seed; a draw is half a win):")
        for line in pairs:
            print("    " + line)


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
