"""Whether the scripted commanders have a use for mortar and machine gun teams (docs/battle-teams-plan.md, section 5).

    python tools/battle/crews.py play OUT.jsonl --seeds 81001-81020 [--arms none,all] [--alone hunter:2,raider:1]
    python tools/battle/crews.py table OUT.jsonl

``play``: every pair of the five commanders from both sides, on battlefields with field works. The arm ``none`` has no teams, in ``all``
each brings what ``TEAMS`` in commanders.py says. ``--alone`` instead: this commander with this version of ``VERSIONS`` against the
other four without a team; with ``all+`` before it, as in ``all+steady:1``, against the other four with theirs. Battles that are in OUT are not played again. ``table`` compares each arm with ``none`` battle by battle.

What a team did is counted from the events and from ``foot.strain``, which is told of every fright: a squad counts as pinned or beaten by a
team if at least half of its fright of the 6 s before was the team's. "Did something" counts both, but whatever happens to a squad within
30 s of the last such thing is the same deed. ``driven`` is who left his work after one: it is shown, but adds nothing to the deeds.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import commanders as styles, foot, runner, works  # noqa: E402
from frontlines.battle.commanders import CREWS, STYLES, TEAMS, ScriptedCommander  # noqa: E402
from frontlines.battle.model import FIGHTING  # noqa: E402
from frontlines.storage import read_json  # noqa: E402
from tools.battle.arms import spread  # noqa: E402

THIN = ("Hunter", styles._plates((88, 30, 15), (95, 30, 20)))
VERSIONS = {                # what was tried; ``TEAMS`` has what was kept. ``steady:3``, whose gun stood beside the hill (the plan says where), is gone
    "hunter:1": {"team": "Light MG"},
    "hunter:2": {"team": "Mortar"},
    "hunter:3": {"team": "Light MG", "for": ("Rifles",)},
    "ambusher:1": {"team": "Heavy mortar", "for": ("Rockets",)},
    "ambusher:2": {"team": "Heavy mortar", "for": ("Rifles",) * 3, "count": 2},
    "steady:1": {"team": "Heavy MG", "for": ("AT rifles",)},
    "steady:2": {"team": "Heavy mortar", "for": ("AT rifles",), "plates": ("Trooper", styles._plates((75, 30, 20), (85, 35, 20)))},
    "raider:0": None,
    "raider:1": {"team": "Light MG", "for": ("Rockets",)},
    "combined:1": {"team": "Mortar", "plates": THIN},
    "combined:2": {"team": "Mortar", "for": ("Rifles",)},
    "combined:3": {"team": "Heavy mortar", "for": ("Rifles",)},
}
LATELY, AFTER = 6.0, 30.0


def play(job: dict) -> dict:
    """One battle, as a line of numbers. ``arm``: ``none``, ``all``, the version that one side has while the other has no team, or ``all+`` and that version, while the other has its own."""
    arm, made = job["arm"], {}
    for side in "ab":
        made[side] = ScriptedCommander(job[side])
        version = arm.removeprefix("all+")
        if version.split(":")[0] == job[side]:
            made[side].brings = VERSIONS[version]
        elif not arm.startswith("all"):
            made[side].brings = None
    frights, pins, usual, told = {}, [], foot.strain, foot._Leader.tell

    def strain(world, squad, much, way, by) -> None:
        frights.setdefault(squad.id, []).append((world.t, much, by))
        usual(world, squad, much, way, by)

    def mostly(uid: str, t: float) -> str | None:
        """Who gave a squad at least half of its fright of the seconds before."""
        by = Counter()
        for when, much, who in frights.get(uid, ()):
            if -0.05 < t - when < LATELY:
                by[who] += much
        most = max(by, key=lambda who: (by[who], str(who)), default=None)
        return most if most is not None and 2 * by[most] >= sum(by.values()) else None

    def tell(self, kind, **more) -> None:
        if kind == "pinned" and more.get("state") == "on":
            uid = self.squad.id
            at = works.inside(self.world, *self.squad.at()) if self.world.works and self.squad.up() else None
            pins.append((self.world.t, uid, mostly(uid, self.world.t), at is not None))
        told(self, kind, **more)
    foot.strain, foot._Leader.tell = strain, tell
    try:
        with tempfile.TemporaryDirectory() as folder:
            run = runner.create_battle(Path(folder), "x", job["seed"], {s: {"kind": "scripted", "strategy": job[s]} for s in "ab"}, made, teams=arm != "none")
            manifest = runner.play_battle(run, made)
            return {**job, **count(run, manifest, pins, mostly)}
    finally:
        foot.strain, foot._Leader.tell = usual, told


def count(run: Path, manifest: dict, pins: list, mostly) -> dict:
    forces, out = read_json(run / "forces.json"), manifest["outcome"]
    world, kind, men = runner.load_world(run, 0), {}, {}
    cost = {uid: world.unit_spec(uid).cost for uid in (*world.machines, *world.squads)}
    for s in "ab":
        for q in forces[s].get("squads", []):
            spec = forces[s]["squad_specs"][q["design"]]
            kind[q["id"]], men[q["id"]] = spec["weapon"], len(spec["kind"]["men"])
    does = {uid: Counter() for uid in cost if uid in men}
    paid, broken, up_since, posts, end = Counter(), set(), {}, {}, out["t"]
    left = dict(men)
    for t, uid, by, dug in pins:
        if by in does and by[0] != uid[0]:
            does[by]["pins"] += 1
            does[by]["pins in works"] += dug
    effects = [(t, uid, by) for t, uid, by, _ in pins if by in does and by[0] != uid[0]]
    for n in range(1, manifest["latest_turn"] + 1):
        data = read_json(runner.round_path(run, n))
        for e in data["events"]:
            uid, by = e.get("unit"), e.get("by")
            ours = by in does and isinstance(uid, str) and uid[0] != by[0]
            if e["type"] == "man" and e["state"] == "down":
                left[uid] -= uid in left
                if ours and uid not in broken:
                    does[by]["men"] += 1
                    paid[by] += cost[uid] / men[uid]
            elif e["type"] == "status" and uid in cost and uid not in broken and e["status"] != FIGHTING:
                broken.add(uid)
                if ours:
                    does[by]["squads" if uid in men else "machines"] += 1
                    paid[by] += cost[uid] * left[uid] / men[uid] if uid in men else cost[uid]
                if uid in does:
                    does[uid]["lost"] = 1
                    who = mostly(uid, e["t"])
                    if who in does and who[0] != uid[0]:
                        does[who]["beaten"] += 1
                        effects.append((e["t"], uid, who))
            elif e["type"] == "shot" and uid in does:
                does[uid]["shots"] += 1
            elif e["type"] == "burst" and uid in does:
                does[uid]["bursts"] += 1
            elif e["type"] == "team" and e["state"] in ("up", "packed", "abandoned"):
                if e["state"] == "up":
                    up_since[uid] = e["t"]
                elif uid in up_since:
                    does[uid]["up_s"] += e["t"] - up_since.pop(uid)
            elif e["type"] == "hill" and e.get("stopped") in does:
                does[e["stopped"]]["stops"] += 1
        world = runner.load_world(run, n)                   # who has left a work since a team frightened him there
        for uid, squad in world.squads.items():
            now = squad.mind.get("post", {}).get("work") if squad.status == FIGHTING else None
            if posts.get(uid) is not None and now is None:
                who = next((by for t, other, by in reversed(effects) if other == uid and world.t - AFTER - 30 < t <= world.t), None)
                if who is not None:
                    does[who]["driven"] += 1
            posts[uid] = now
    last = {}
    for t, uid, by in sorted(effects):
        does[by]["deeds"] += t - last.get((uid, by), -AFTER) >= AFTER
        last[uid, by] = t
    for uid, t in up_since.items():
        does[uid]["up_s"] += end - t
    each = {uid: {"kind": kind[uid], "cost": cost[uid], "paid": round(paid[uid], 1), **{k: round(v, 1) for k, v in does[uid].items() if v}} for uid in does}
    return {"win": out["winner"], "end": out["type"], "t": out["t"], "squads": each}


# -- the numbers -----------------------------------------------------------------------

def won(row: dict, side: str) -> float:
    return 0.5 if row["win"] is None else float(row["win"] == side)


def say(values: list[float], much: float = 1.0, form: str = ".0f") -> str:
    if not values:
        return "-"
    middle, wide = spread([much * v for v in values])
    return f"{middle:{form}} +- {wide:{form}}"


def table(rows: list[dict]) -> str:
    out, arms = [], {}
    for r in rows:
        arms.setdefault(r["arm"], {})[r["seed"], r["a"], r["b"]] = r
    none = arms.get("none", {})
    for arm, held in arms.items():
        these = list(held.values())
        out.append(f"\n{arm}: {len(these)} battles, mean {say([r['t'] for r in these])} s, by time {say([r['end'] == 'time' for r in these], 100, '.1f')}%, "
                   f"draws {sum(r['win'] is None for r in these)}, ends {dict(Counter(r['end'] for r in these))}")
        both = [k for k in held if k in none]
        if arm != "none" and both:
            out.append(f"  longer than none by {say([held[k]['t'] - none[k]['t'] for k in both])} s")
        for style in STYLES if arm in ("none", "all") else (arm.removeprefix("all+").split(":")[0],):
            sides = [(k, s) for k in held for s, name in zip("ab", k[1:]) if name == style and k[1] != k[2]]
            if not sides:
                continue
            line = f"  {style:9} wins {say([won(held[k], s) for k, s in sides], 100)}%"
            if arm != "none":
                line += f", less none {say([won(held[k], s) - won(none[k], s) for k, s in sides if k in none], 100)}"
            foes = {f: [won(held[k], s) for k, s in sides if k[1 + (s == "a")] == f] for f in STYLES if f != style}
            out.append(line + "   " + ", ".join(f"{f} {100 * sum(v) / len(v):.0f}" for f, v in foes.items() if v))
            kinds = {}
            for k, s in sides:
                for uid, q in held[k]["squads"].items():
                    if uid[0] == s:
                        kinds.setdefault(q["kind"], []).append(q)
            for name, qs in kinds.items():
                keys = ("pins", "pins in works", "beaten", "driven", "men", "squads", "machines", "lost", "stops") + (("shots", "bursts", "up_s") if name in CREWS.values() else ())
                seen = say([min(1, q.get("deeds", 0)) for q in qs], 100)
                acts = say([q.get("deeds", 0) for q in qs], 1, ".2f")
                out.append(f"      {name:13} {len(qs) / len(sides):.0f} a battle; paid back {say([q['paid'] / q['cost'] for q in qs], 1, '.2f')}; did something {acts}, in {seen}% of battles; "
                           + ", ".join(f"{key} {sum(q.get(key, 0) for q in qs) / len(qs):.2f}" for key in keys))
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("play", "table"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="80001-80002")
    parser.add_argument("--arms", default="none,all")
    parser.add_argument("--alone", default="")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 2))
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()] if args.out.exists() else []
    if args.what == "play":
        low, _, high = args.seeds.partition("-")
        done, jobs = {(r["arm"], r["seed"], r["a"], r["b"]) for r in rows}, []
        for seed in range(int(low), int(high or low) + 1):
            for a in STYLES:
                for b in STYLES:
                    if a != b:
                        jobs += [{"arm": arm, "seed": seed, "a": a, "b": b} for arm in args.arms.split(",") if arm]
                        jobs += [{"arm": arm, "seed": seed, "a": a, "b": b} for arm in args.alone.split(",") if arm and arm.removeprefix("all+").split(":")[0] in (a, b)]
        jobs = [job for job in jobs if tuple(job.values()) not in done]
        with ProcessPoolExecutor(args.workers) as pool, args.out.open("a", encoding="utf-8", newline="\n") as handle:
            for future in as_completed([pool.submit(play, job) for job in jobs]):
                rows.append(future.result())
                handle.write(json.dumps(rows[-1]) + "\n")
                handle.flush()
    print(table(rows))


if __name__ == "__main__":
    main()
