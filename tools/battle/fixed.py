"""The fixed point of battle mode: 138 battles and their fingerprints.

    python tools/battle/fixed.py                     compare with fixed.json
    python tools/battle/fixed.py --some 12           only every ninth battle, to be quick
    python tools/battle/fixed.py --record FILE       compare, then write the fingerprints of this code

Every comparison that finds differences also says what the changed battles hold (hulls, turrets,
guns, squads, planes, who leads, which field) against the unchanged ones, so that "every changed
battle has a light tank" is read off, not checked by hand. ``--record`` compares first, so one run
both shows what changed and records it.

72 battles between the scripted commanders, with squads on both sides, and 36 with random
builds and no squads; in half of those the orders are random too; none of these 108 has field works, the next eight have,
the eight after them have planes and anti-aircraft guns as well, and six are on a coast, with boats, two of them with planes. In two more men land from boats, and in the last six
there are mortar and machine gun teams, one of them with two companies a side.
A fingerprint covers every
file of a run but ``parts.json``, and ``run.json`` without its clock time. It guards against
changes nobody meant (docs/battle-infantry-contracts.md section 12.1): one that is meant to
alter battles records them anew, with ``--record tools/battle/fixed.json``, and says so.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import parts, runner  # noqa: E402
from frontlines.battle.admirals import commander  # noqa: E402
from frontlines.battle.commanders import STYLES, ScriptedCommander  # noqa: E402
from frontlines.battle.companies import Battalion  # noqa: E402
from frontlines.battle.model import FIGHTING  # noqa: E402
from frontlines.storage import read_json  # noqa: E402

RECORD = Path(__file__).with_name("fixed.json")
HULLS = ("light", "medium", "heavy", "scout_car", "armoured_car", "mount")


class RandomCommander:
    """Builds anything that fits together, and leads it like a scripted commander or at random."""

    def __init__(self, seed: int, side: str, style: str | None):
        self.seed, self.side, self.style = seed, side, style

    def rng(self, what: object) -> random.Random:
        return random.Random(f"{self.seed}:{self.side}:{what}")

    def build(self, catalog, arena, side) -> dict:
        rng, designs = self.rng("build"), []
        for i in range(4):
            hid = HULLS[rng.randrange(len(HULLS))]
            hull = catalog["hulls"][hid]

            def pick(names: list) -> str | None:
                return names[rng.randrange(len(names))] if names else None
            turret = pick(parts.fitting_turrets(catalog, hull))
            most = min(parts.thickest(catalog, hull), {"light": 45, "medium": 90, "heavy": 130}.get(hid, 40))
            plates = {box: {face: rng.randrange(10, most // (1 if face == "front" else 2) + 1)
                            if most >= 20 else 10 for face in ("front", "side", "rear")} for box in ("hull", "turret")}
            designs.append({"name": f"R{i}", "hull": hid, "turret": turret, "armour": plates,
                            "engine": pick(parts.fitting_engines(catalog, hull)),
                            "tracks": pick(parts.fitting_tracks(catalog, hull)),
                            "gun": pick(parts.fitting_guns(catalog, catalog["turrets"][turret]))})
        force = [{"design": f"R{rng.randrange(4)}", "at": "start" if rng.random() < 0.4 else [
            round(rng.uniform(*arena.zones[side]), 1), round(rng.uniform(200, 824), 1)]} for _ in range(8)]
        return {"designs": designs, "force": force, "plan": "Whatever comes."}

    def command(self, view) -> dict:
        if self.style is not None:
            return ScriptedCommander(self.style).command(view)
        rng, orders = self.rng(view.round), []
        foes = [uid for uid, e in view.known.items() if e["status"] == FIGHTING]
        for m in view.machines:
            if m.status != FIGHTING:
                continue
            action = ("move", "attack", "attack", "hold", "cover", "retreat", "scout")[rng.randrange(7)]
            order = {"units": [m.id], "action": action, "fire": ("free", "free", "return")[rng.randrange(3)],
                     "speed": ("full", "careful")[rng.randrange(2)]}
            if action == "attack" and foes and rng.random() < 0.6:
                order["target"] = foes[rng.randrange(len(foes))]
            elif action in ("move", "attack", "scout") or rng.random() < 0.5:
                order["to"] = [round(rng.uniform(150, 874), 1), round(rng.uniform(200, 824), 1)]
            orders.append(order)
        return {"orders": orders, "plan": ""}


def battles() -> list[dict]:
    """The 138: what each is called, its seed and who plays."""
    out = []
    for i in range(72):
        a, b = STYLES[i % 5], STYLES[(i // 5) % 5]
        out.append({"name": f"{a}-{b}-{9001 + i}", "seed": 9001 + i, "styles": (a, b), "random": False})
    for i in range(36):
        pair = (STYLES[i % 4], STYLES[(i // 4) % 4]) if i % 2 == 0 else (None, None)
        out.append({"name": f"random-{9101 + i}", "seed": 9101 + i, "styles": pair, "random": True})
    for i in range(8):                                      # with field works, all the others without
        out.append({"name": f"works-{9201 + i}", "seed": 9201 + i, "styles": (STYLES[i % 5], STYLES[(3 * i + 1) % 5]),
                    "random": False, "works": True})
    for i in range(8):                                      # hunter and raider fly, ambusher and combined shoot at planes
        out.append({"name": f"planes-{9301 + i}", "seed": 9301 + i, "styles": (("hunter", "raider")[i % 2], STYLES[(2 * i + 1) % 5])[::1 if i < 4 else -1],
                    "random": False, "works": True, "planes": True})
    for i in range(6):                                      # gunboats and torpedo boats, each against the other and its own kind
        out.append({"name": f"coast-{9401 + i}", "seed": 9401 + i, "styles": (STYLES[i % 5], STYLES[(2 * i + 1) % 5]),
                    "random": False, "works": True, "planes": i > 3, "field": "coast"})
    for i in range(2):                                      # and one who lands men from boats
        out.append({"name": f"landing-{9501 + i}", "seed": 9501 + i, "styles": (("marine", "steady"), ("combined", "marine"))[i],
                    "random": False, "works": True, "field": "coast"})
    for i in range(6):                                      # with mortar and machine gun teams
        out.append({"name": f"teams-{9601 + i}", "seed": 9601 + i, "styles": (STYLES[i % 5], STYLES[(i + 1 + i // 5) % 5]),
                    "random": False, "works": i % 2 == 1, "teams": True, "companies": 1 + i // 5})
    return out


def play(battle: dict, root: Path) -> str:
    """Play one of the battles in ``root`` and return its fingerprint."""
    return fingerprint(_played(battle, root))


def _played(battle: dict, root: Path) -> Path:
    """Play one of the battles in ``root`` and return its run's folder."""
    specs = {side: {"kind": "scripted", "strategy": style or "hunter"}
             for side, style in zip(("a", "b"), battle["styles"])}
    field = battle.get("field", "land")
    commanders = {side: (ScriptedCommander if field == "land" else commander)(style) for side, style in zip(("a", "b"), battle["styles"])} \
        if not battle["random"] else {
        side: RandomCommander(battle["seed"], side, style) for side, style in zip(("a", "b"), battle["styles"])}
    if battle.get("companies", 1) > 1:
        commanders = {side: Battalion(style, battle["companies"]) for side, style in zip(("a", "b"), battle["styles"])}
    run = runner.create_battle(root, battle["name"], battle["seed"], specs, commanders,
                               works=battle.get("works", False), planes=battle.get("planes", False), field=field,
                               teams=battle.get("teams", False), companies=battle.get("companies", 1))
    runner.play_battle(run, commanders)
    return run


def holds(battle: dict, run: Path) -> list[str]:
    """What a battle holds, as tags: every hull, turret and gun of its designs, squads and planes by
    kind, who leads each side, and the field with its switches."""
    tags = {f"field {battle.get('field', 'land')}"} | {name for name in ("works", "planes", "random", "teams") if battle.get(name)}
    tags |= {f"leader {style}" for style in battle["styles"] if style}
    forces = read_json(run / "forces.json")
    for side in ("a", "b"):
        force = forces[side]
        for design in force.get("designs", {}).values():    # every design is in the files, fielded or not
            tags |= {f"{part} {design[part]}" for part in ("hull", "turret", "gun") if design.get(part)}
        for squad in force.get("squads", []):
            tags.add(f"squad {force['squad_specs'][squad['design']]['weapon']}")
        for plane in force.get("planes", []):
            spec = force["plane_specs"][plane["design"]]
            tags.add(f"plane {spec['kind_id']}" + (f" {spec['stores']}" if spec.get("stores") else ""))
    return sorted(tags)


def shared(changed: list[str], tags: dict[str, list[str]]) -> list[str]:
    """Lines saying which tags the changed battles share, most telling first: how many of the
    changed and of the unchanged battles hold each."""
    same = [name for name in tags if name not in changed]
    counts = {}
    for name in tags:
        for tag in tags[name]:
            counts.setdefault(tag, [0, 0])[name not in changed] += 1
    order = sorted((tag for tag in counts if counts[tag][0]),
                   key=lambda tag: (-counts[tag][0] / len(changed), counts[tag][1], tag))
    return [f"  {tag:<28} in {counts[tag][0]:>3} of {len(changed)} changed, {counts[tag][1]:>3} of {len(same)} unchanged"
            for tag in order[:15]]


def fingerprint(run: Path) -> str:
    digest = hashlib.sha256()
    manifest = read_json(run / "run.json")
    manifest.pop("created")
    digest.update(json.dumps(manifest, sort_keys=True).encode())
    for path in [run / "arena.json", run / "forces.json", *sorted((run / "rounds").glob("*.json"))]:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _one(battle: dict) -> tuple[str, str, list[str]]:
    with tempfile.TemporaryDirectory() as folder:
        run = _played(battle, Path(folder))
        return battle["name"], fingerprint(run), holds(battle, run)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--some", type=int, default=1000, help="play about this many, spread over the list")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    args = parser.parse_args()
    todo = battles()
    todo = todo[::max(1, len(todo) // args.some)]
    with ProcessPoolExecutor(args.workers) as pool:
        played = list(pool.map(_one, todo))
    found = {name: mark for name, mark, _ in played}
    tags = {name: held for name, _, held in played}
    held = json.loads(RECORD.read_text(encoding="utf-8")) if RECORD.exists() else {}
    wrong = [name for name in found if found[name] != held.get(name)]
    print(f"{len(found) - len(wrong)} of {len(found)} battles are byte-identical")
    if wrong:
        print("different: " + ", ".join(wrong))
        print("what the changed battles hold:")
        print("\n".join(shared(wrong, tags)))
    if args.record:
        args.record.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"recorded {len(found)} battles in {args.record}")
    elif wrong:
        sys.exit(1)


if __name__ == "__main__":
    main()
