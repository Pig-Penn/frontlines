"""Whether guns without a turret do their job (docs/battle-spg-plan.md).

    python tools/battle/casemates.py play OUT.jsonl --seeds 20001-20015 [--arms ambusher,hunter,...]
    python tools/battle/casemates.py attack OUT.jsonl --seeds 20001-20060 [--arms tank,assault,...]
    python tools/battle/casemates.py duel OUT.jsonl --seeds 20001-20015 [--arms four_tanks,two_assault]
    python tools/battle/casemates.py table OUT.jsonl

``play`` plays scripted commanders as they are (by default ``ambusher``, the only one with such a vehicle: two tank
destroyers) against the other four, from both sides of every battlefield. Each battle leaves a line in OUT, and what is there
already is not played again. ``attack`` sends three machines of one kind (ATTACKERS), behind four rifle squads, against
three fixed guns, four rifle squads and a rocket squad that stay where they are: the assault gun's job, and a medium
tank's for the same points. ``duel`` shows what the assault gun does against tanks, which is not its job: two medium
tanks and two assault guns with ``hunter``'s orders against the other four, beside four medium tanks (DUELS); nobody
brings squads. (The recorded duels were against ``ambusher`` with fixed guns, commit e699009.) ``table`` compares the arms battlefield by battlefield: wins, and for each design
the points of enemy machines and squads that it put out for every point it cost. The arms with destroyers in the place
of ``ambusher``'s guns (docs/battle-spg-plan.md section 6) are in commit e699009, and the versions tried for the
commanders of the game in commit 3a35b9e (docs/battle-commanders-plan.md section 7).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from arms import spread  # noqa: E402
from frontlines.battle import runner  # noqa: E402
from frontlines.battle.commanders import (DESIGNS, STYLES, ScriptedCommander, _guard_spots, _gun_spots, _low_side,  # noqa: E402
                                          _plates, _tank)
from frontlines.battle.maths import length2  # noqa: E402
from frontlines.battle.model import FIGHTING  # noqa: E402
from frontlines.battle.parts import without_squads  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

GUN = {"name": "Hedge gun", "hull": "mount", "turret": "shield", "gun": "75l", "armour": {"turret": {"front": 20}}}
LURKER, _, *MEN = DESIGNS["ambusher"]
HUNTER = DESIGNS["raider"][0]           # with the plates that every test here was played with
ASSAULT = _tank("Assault", "assault_gun", "e300", "standard", "closed_casemate", "105s", _plates((120, 50, 30), (120, 50, 30)))
ATTACKERS = {
    "tank": HUNTER,                                                             # 242 points
    "thick": ASSAULT,                                                           # 245
    "short_tank": {**HUNTER, "gun": "75s"},                                     # 213
    "assault": {**ASSAULT, "armour": _plates((80, 30, 20), (80, 30, 20))},      # 218
}
DUELS = {"four_tanks": (HUNTER,) * 4, "two_assault": (ASSAULT, ASSAULT, HUNTER, HUNTER)}
BASES = {"thick": "tank", "assault": "short_tank", "two_assault": "four_tanks"}         # what an arm is compared with


class Attack:
    """Machines and rifles that go for the nearest gun or squad they know of, or look for one."""

    def __init__(self, arm: str):
        self.design = {**ATTACKERS[arm], "name": "Machine"}

    def build(self, catalog, arena, side) -> dict:
        x, y, ahead = arena.zones[side][1] - 60 if side == "a" else arena.zones[side][0] + 60, arena.hill["y"], 1 if side == "a" else -1
        force = [{"design": "Machine", "at": [x, y + dy]} for dy in (0, 60, -60)]
        force += [{"design": "Rifles", "at": [x + 150 * ahead, y + dy]} for dy in (30, -30, 90, -90)]
        return {"plan": "", "designs": [self.design, MEN[0]], "force": force}

    def command(self, view) -> dict:
        foes = {uid: e for uid, e in view.known.items() if e["status"] == FIGHTING}
        low, high = view.arena.zones["b" if view.side == "a" else "a"]
        spots = [[view.arena.hill["x"], view.arena.hill["y"]]] + [
            [(low + high) / 2 + dx, view.arena.hill["y"] + dy] for dx in (0, 80 * (1 if low < 500 else -1)) for dy in (0, 130, -130, 260, -260)]
        orders = []
        for i, u in enumerate([m for m in view.machines if m.status == FIGHTING] + [q for q in view.squads if q.status == FIGHTING]):
            x, y = u.pos[:2] if hasattr(u, "pos") else u.at()
            if foes:
                to = {"target": min(foes, key=lambda f: (length2(foes[f]["pos"][0] - x, foes[f]["pos"][1] - y), f))}
            else:
                n = view.round - 1
                to = {"to": spots[0] if n < 4 else spots[1 + (n // 2 + i) % (len(spots) - 1)]}
            if view.t < 45 and hasattr(u, "pos"):
                orders.append({"units": [u.id], "action": "cover", "face": "hill"})      # the men go first
            else:
                orders.append({"units": [u.id], "action": "attack", **to})
        return {"plan": "", "orders": orders}


class Defence(ScriptedCommander):
    def __init__(self):
        super().__init__("ambusher")

    def build(self, catalog, arena, side) -> dict:
        ahead = 1 if side == "a" else -1
        guns = _gun_spots(catalog, arena, side, 3)
        men = _guard_spots(catalog, arena, side, guns, 2)
        front = (arena.zones[side][1] - 100 if side == "a" else arena.zones[side][0] + 100) + ahead * (90 + catalog["squads"]["ahead"])
        force = [(GUN, at) for at in guns] + [(MEN[0], at) for at in men]
        force += [(MEN[1], [front, arena.hill["y"] + 60 * _low_side(arena)])] + [(MEN[0], [x + 20 * ahead, y + 35]) for x, y in men]
        return {"plan": "", "designs": [GUN, *MEN], "force": [
            {"design": design["name"], "at": [round(at[0], 1), round(at[1], 1)]} for design, at in force]}

    def command(self, view) -> dict:
        return {"plan": "", "orders": [{"units": "all", "action": "hold", "face": "hill"}]}


class Duel(ScriptedCommander):
    """A scripted commander without squads; ``hunter`` with the four machines of an arm."""

    def __init__(self, name: str, arm: str | None = None):
        super().__init__(name)
        self.arm = arm

    def build(self, catalog, arena, side) -> dict:
        raw = super().build(without_squads(catalog), arena, side)
        if self.arm:
            four = DUELS[self.arm]
            raw = {**raw, "designs": list({d["name"]: d for d in four}.values()),
                   "force": [{**entry, "design": d["name"]} for entry, d in zip(raw["force"], four, strict=True)]}
        return raw


def play(job: dict) -> dict:
    side, foe = job["side"], "b" if job["side"] == "a" else "a"
    names = {side: "hunter" if job["arm"] in DUELS else "ambusher" if job["foe"] == "defence" else job["arm"],
             foe: "ambusher" if job["foe"] == "defence" else job["foe"]}
    specs = {s: {"kind": "scripted", "strategy": name} for s, name in names.items()}
    both = {side: Attack(job["arm"]), foe: Defence()} if job["foe"] == "defence" else \
        {side: Duel("hunter", job["arm"]), foe: Duel(job["foe"])} if job["arm"] in DUELS else \
        {s: ScriptedCommander(name) for s, name in names.items()}
    with tempfile.TemporaryDirectory() as folder:
        run = runner.create_battle(Path(folder), "x", job["seed"], specs, both)
        out = runner.play_battle(run, both)["outcome"]
        return {**job, "win": 0.5 if out["winner"] is None else float(out["winner"] == side), "end": out["type"], "t": out["t"],
                **count(run, side)}


def count(run: Path, side: str) -> dict:
    """By design of ``side``: how many, what they cost, their shots, how many were lost, and the points they put out."""
    forces, kind, cost = read_json(run / "forces.json"), {}, {}
    for s in "ab":
        for entry in (*forces[s]["machines"], *forces[s].get("squads", ())):
            specs = {**forces[s]["specs"], **forces[s].get("squad_specs", {})}
            kind[entry["id"]], cost[entry["id"]] = entry["design"], specs[entry["design"]]["cost"]
    row = {name: {"n": 0, "cost": 0, "shots": 0, "lost": 0, "points": 0, "out": 0, "guns": 0, "squads": 0} for uid, name in kind.items() if uid[0] == side}
    for uid, name in kind.items():
        if uid[0] == side:
            row[name]["n"] += 1
            row[name]["cost"] += cost[uid]
    gone: set[str] = set()
    mounts = {m["id"] for s in "ab" for m in forces[s]["machines"] if forces[s]["designs"][m["design"]]["hull"] == "mount"}
    squads = {q["id"] for s in "ab" for q in forces[s].get("squads", ())}
    for path in sorted((run / "rounds").glob("*.json")):
        for e in read_json(path)["events"]:
            if e["type"] == "shot" and e["unit"][0] == side:
                row[kind[e["unit"]]]["shots"] += 1
            elif e["type"] == "status" and e["status"] != FIGHTING and e["unit"] not in gone:
                gone.add(e["unit"])
                if e["unit"][0] == side:
                    row[kind[e["unit"]]]["lost"] += 1
                elif e.get("by") in kind and e["by"][0] == side:
                    row[kind[e["by"]]]["points"] += cost[e["unit"]]
                    row[kind[e["by"]]]["out"] += 1
                    row[kind[e["by"]]]["guns"] += e["unit"] in mounts
                    row[kind[e["by"]]]["squads"] += e["unit"] in squads
    return {"rejections": len(forces[side]["rejections"]), "by": row}


def worth(row: dict, name: str) -> float:
    return row["by"][name]["points"] / row["by"][name]["cost"]


def table(rows: list[dict]) -> str:
    out, arms = [], {}
    for r in rows:
        arms.setdefault(r["arm"], {})[r["foe"], r["seed"], r["side"]] = r
    for arm in sorted(arms, key=lambda arm: ([*STYLES, *ATTACKERS, *DUELS, arm].index(arm), arm)):
        held = arms[arm]
        foes = sorted({k[0] for k in held})
        mean, wide = spread([100 * r["win"] for r in held.values()])
        out.append(f"{arm}: {len(held)} battles, won {mean:.0f}% +- {wide:.0f} (" + ", ".join(
            f"{foe} {100 * sum(r['win'] for k, r in held.items() if k[0] == foe) / max(1, sum(k[0] == foe for k in held)):.0f}"
            for foe in foes) + f"), {sum(r['rejections'] for r in held.values())} rejections")
        base = BASES.get(arm)
        both = [k for k in held if k in arms.get(base, {})]
        if both:
            mean, wide = spread([100 * (held[k]["win"] - arms[base][k]["win"]) for k in both])
            out.append(f"    against {base}: {mean:+.0f} +- {wide:.0f} points ({len(both)} pairs)")
        if both and arm in DUELS:
            for name in (ASSAULT["name"], HUNTER["name"]):
                mean, wide = spread([worth(held[k], name) - worth(arms[base][k], HUNTER["name"]) for k in both])
                out.append(f"    put out for a point, {name} less the tanks of {base}: {mean:+.2f} +- {wide:.2f}")
        elif both:
            for what in ("guns", "squads"):
                mean, wide = spread([sum(b[what] for b in held[k]["by"].values()) - sum(b[what] for b in arms[base][k]["by"].values())
                                     for k in both])
                out.append(f"    {what} beaten by the whole side: {mean:+.2f} +- {wide:.2f}")
        for name in next(iter(held.values()))["by"]:
            these = [r["by"][name] for r in held.values()]
            n = len(these)
            mean, wide = spread([worth(r, name) for r in held.values()])
            out.append(f"    {name:10} {these[0]['n']} for {these[0]['cost']:>3}: put out {mean:.2f} +- {wide:.2f} for a point, "
                       f"{sum(r['out'] for r in these) / n:.2f} enemies "
                       f"({sum(r.get('guns', 0) for r in these) / n:.2f} guns, {sum(r.get('squads', 0) for r in these) / n:.2f} squads), {sum(r['shots'] for r in these) / n:.1f} shots, "
                       f"{sum(r['lost'] for r in these) / n:.2f} lost a battle")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("play", "attack", "duel", "table"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds")
    parser.add_argument("--arms")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()] if args.out.exists() else []
    if args.what != "table":
        arms = args.arms.split(",") if args.arms else list({"play": ("ambusher",), "attack": ATTACKERS, "duel": DUELS}[args.what])
        first, _, last = args.seeds.partition("-")
        done = {(r["arm"], r["foe"], r["seed"], r["side"]) for r in rows}
        todo = [{"arm": arm, "foe": foe, "seed": seed, "side": side} for seed in range(int(first), int(last or first) + 1)
                for foe in (("defence",) if args.what == "attack" else STYLES) for side in "ab" for arm in arms
                if foe != ("hunter" if arm in DUELS else arm) and (arm, foe, seed, side) not in done]
        with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as handle:
            for future in as_completed([pool.submit(play, job) for job in todo]):
                rows.append(future.result())
                handle.write(json.dumps(rows[-1]) + "\n")
                handle.flush()
    print(table(rows))


if __name__ == "__main__":
    main()
