"""Check vehicles of viewer/battle/vehicles.js, as they are drawn in this checkout.

    python tools/battle/models/check.py                 all of them, about a minute
    python tools/battle/models/check.py KIND...         these, a few seconds each
    python tools/battle/models/check.py KIND... --record    accept the touches there are now

For each vehicle: whether tests/battle_vehicle_check.mjs passes; the size as drawn, the men,
the guns and the triangles, in words for the table in docs/battle-factions.md; parts that go
through each other at rest, while the front wheels steer and while the guns swing, unless
accepted.json has them; and how far down a gun can point in each direction. Then which
vehicles differ from the last commit (--against COMMIT for another one), so that a change to
shared parts cannot alter a vehicle unnoticed. The exit code is 1 if the test fails or a touch is new.
docs/battle-models.md says how to read it. Needs Node, and git for the comparison.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ACCEPTED = HERE / "accepted.json"
MARGIN = 0.03                       # metres that an accepted touch may grow
AIM, MOST = 25_000, 42_500          # triangles: what to aim for, and the heaviest there is


def kinds_of(root: Path = ROOT, file: str = "vehicles.js", name: str = "SIZES") -> dict[str, list[str]]:
    """Every vehicle and team in SIZES with its versions, read from the file so that no Node is needed; or what another file lists in the same way."""
    text = (root / "viewer" / "battle" / file).read_text(encoding="utf-8")
    text = text[text.index(f"export const {name} = {{"):]
    text = text[:re.search(r"^\};", text, re.M).start()]
    found = {}
    for part in re.split(r"^(?=  \w+: \{)", text, flags=re.M)[1:]:
        versions = re.search(r"versions: \[([^\]]*)\]", part)
        found[re.match(r"  (\w+)", part)[1]] = re.findall(r"'([^']*)'", versions[1])
    return found


def hangar(root: Path = ROOT) -> dict[str, list[str]]:
    """Every plane that is drawn, with its versions: the game's, then the first faction's others and the second faction's."""
    return {**kinds_of(root, "planes.js", "PLANES"), **kinds_of(root, "planes1.js", "PLANES1"), **kinds_of(root, "planes2.js", "PLANES2")}


def teams(root: Path = ROOT) -> set[str]:
    """Those that men carry in pieces; only the test looks at them."""
    text = (root / "viewer" / "battle" / "vehicles.js").read_text(encoding="utf-8")
    return {kind for kind in kinds_of(root) if re.search(rf"^  {kind}: \{{\s*\n[^\n]*team: true", text, re.M)}


def viewer_at(commit: str, into: Path) -> Path:
    """The viewer as it was in a commit, unpacked under `into`."""
    done = subprocess.run(["git", "archive", "--format=tar", commit, "viewer"], cwd=ROOT, capture_output=True)
    if done.returncode:
        raise SystemExit(f"git has no viewer at {commit!r}: {done.stderr.decode(errors='replace').strip()}")
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
        for member in tar:
            if member.isfile() and ".." not in Path(member.name).parts:
                place = into / member.name
                place.parent.mkdir(parents=True, exist_ok=True)
                place.write_bytes(tar.extractfile(member).read())
    (into / "package.json").write_text('{"type": "module"}', encoding="utf-8")       # Node takes .js for the older kind of module
    return into / "viewer"


def copy_of(viewer: Path, into: Path) -> Path:
    shutil.copytree(viewer, into / "viewer")
    (into / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    return into / "viewer"


def node(script: Path, *args: object) -> str:
    program = shutil.which("node")
    if not program:
        raise SystemExit("this needs Node (node was not found)")
    done = subprocess.run([program, str(script), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-3000:])
    return done.stdout


def sweep(viewer: Path, wanted: list[str], only_hash: bool = False) -> dict:
    """What sweep.mjs says of each kind:version, several at a time."""
    def ask(group: list[str]) -> dict:
        return json.loads(node(HERE / "sweep.mjs", viewer, *(["hash"] if only_hash else []), *group))
    groups = [wanted] if only_hash else [[what] for what in wanted]
    with ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        return {what: said for part in pool.map(ask, groups) for what, said in part.items()}


def guns() -> dict:
    """Designs of field guns, for the test of guns on tow."""
    from frontlines.battle import parts
    catalog, found = parts.load_catalog(), {}
    for gun in ("50", "75l", "88"):
        spec, rejected = parts.make_spec(catalog, {"name": f"mount{gun}", "hull": "mount", "gun": gun, "armour": {"turret": {"front": 20}}})
        if spec is None:
            raise RuntimeError(f"no field gun {gun}: {rejected}")
        found[gun] = {key: value for key, value in asdict(spec).items() if key != "design"}
    return found


def new_touches(touches: list[dict], accepted: dict[str, list[float]]) -> list[dict]:
    """Those that the list does not have, or that now reach further than they did."""
    def fits(box: list[float], was: list[float]) -> bool:
        return all(box[i] >= was[i] - MARGIN and box[i + 1] <= was[i + 1] + MARGIN for i in (0, 2, 4))
    return [t for t in touches if t["key"] not in accepted or not fits(t["box"], accepted[t["key"]])]


def arc(gun: dict) -> str:
    low, high = gun["elevation"]
    way = "all round" if gun["traverse"] >= 180 else f"{gun['traverse']} degrees each way"
    return f"{gun['calibre']} mm, {way}, {-low} degrees down to {high} up"


def in_words(said: dict) -> str:
    size, (long, wide, tall) = said["size"], said["drawn"]
    words = [f"{long:.2f} m long, {wide:.2f} m wide, {tall:.2f} m high", f"{len(size['men'])}: {', '.join(size['men'])}"]
    words += [arc(size[key]) for key in ("gun", "second") if size.get(key)]
    if size.get("armour"):
        words.append("plates in mm: " + ", ".join(f"{face} {mm}" for face, mm in size["armour"].items()))
    return " | ".join(words)


def lowest(ways: list[list], low: int) -> str:
    """Where the gun cannot go as far down as SIZES says, and how far it could go elsewhere."""
    short = [f"{'blocked' if deg is None else deg} at {turn:g}" for turn, deg in ways if deg is None or deg > low]
    free = [deg for _, deg in ways if deg is not None and deg <= low]
    return (f"NOT down to {low} everywhere (degrees at degrees left): {', '.join(short)}" if short else f"down to {low} in every direction") + (f"; the drawing leaves room to {max(free)}" if free and not short else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kinds", nargs="*", metavar="KIND", help="a name in SIZES; all if left out")
    ap.add_argument("--record", action="store_true", help="write the touches there are now into accepted.json; look at each of them first")
    ap.add_argument("--touches", action="store_true", help="tell the accepted touches too")
    ap.add_argument("--against", default="HEAD", metavar="COMMIT", help="compare the drawings with this commit (default: the last one)")
    args = ap.parse_args(argv)
    known, not_swept = kinds_of(), teams()
    for kind in args.kinds:
        if kind not in known:
            ap.error(f"no vehicle {kind!r}; there are: {', '.join(known)}")
    kinds = args.kinds or list(known)
    wanted = [f"{kind}:{version}" for kind in kinds if kind not in not_swept for version in known[kind]]
    accepted = json.loads(ACCEPTED.read_text(encoding="utf-8")) if ACCEPTED.is_file() else {}
    status = 0
    with tempfile.TemporaryDirectory(prefix="frontlines-check-") as tmp:
        viewer = copy_of(ROOT / "viewer", Path(tmp) / "now")
        (Path(tmp) / "guns.json").write_text(json.dumps(guns()), encoding="utf-8")
        try:
            node(ROOT / "tests" / "battle_vehicle_check.mjs", viewer, Path(tmp) / "guns.json", *args.kinds)
            print("test: passes")
        except RuntimeError as e:
            wrong = re.search(r"^AssertionError.*?: (.*)$", str(e), re.M)
            print(f"test: FAILS, and stops at the first fault: {wrong[1] if wrong else e}")
            status = 1
        for what, said in sweep(viewer, wanted).items():
            size, over = said["size"], said["triangles"]
            print(f"\n{what}  ({size['name']})\n  {in_words(said)}")
            off = [f"{key} {size[key]}" for key, drawn in zip(("length", "width", "height"), said["drawn"]) if abs(size[key] - drawn) > 0.03]
            if off:
                print(f"  SIZES says otherwise: {', '.join(off)}")
            print(f"  {over:,} triangles" + ("" if over <= AIM else f" (aim for {AIM:,})" if over <= MOST else f" (TOO MANY: aim for {AIM:,}, never over {MOST:,})"))
            for name, ways in said["clear"].items():
                print(f"  the {'gun' if name == 'gun' else 'second gun'} clears its own vehicle {lowest(ways, size[name]['elevation'][0])}")
            if args.record:
                accepted[what] = {t["key"]: t["box"] for t in sorted(said["touches"], key=lambda t: t["key"])}
            fresh = new_touches(said["touches"], accepted.get(what, {}))
            status = 1 if fresh else status
            print(f"  touches: {len(said['touches']) - len(fresh)} accepted, {len(fresh)} new")
            for t in said["touches"] if args.touches else fresh:
                x0, x1, y0, y1, z0, z1 = t["box"]
                when = f"{t['when'][0]}" + (f" and {len(t['when']) - 1} more" if len(t["when"]) > 1 else "")
                print(f"    {'NEW ' if t in fresh else ''}{t['line']}\n      x {x0:.2f}..{x1:.2f}  y {y0:.2f}..{y1:.2f}  z {z0:.2f}..{z1:.2f}  {when}")
        if args.record:
            current = {f"{kind}:{version}" for kind in known for version in known[kind]}
            rows = [f" {json.dumps(what)}: {{" + ",".join(f"\n  {json.dumps(key)}: {json.dumps(box)}" for key, box in accepted[what].items()) + "}" for what in sorted(accepted) if what in current]
            ACCEPTED.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8", newline="\n")
            print(f"\nrecorded in {ACCEPTED.relative_to(ROOT).as_posix()}")
        # All of them, always: shared parts are what changes a vehicle nobody was looking at.
        every = lambda known, teams: [f"{kind}:{version}" for kind in known if kind not in teams for version in known[kind]]  # noqa: E731
        older = viewer_at(args.against, Path(tmp) / "then")
        was, now = sweep(older, every(kinds_of(older.parent), teams(older.parent)), True), sweep(viewer, every(known, not_swept), True)
        changed = [what for what in now if what in was and was[what]["hash"] != now[what]["hash"]]
        print(f"\nagainst {args.against}: " + ("no vehicle is drawn differently" if not changed else f"drawn differently: {', '.join(changed)}")
              + "".join(f"; {word}: {', '.join(names)}" for word, names in (("new", [w for w in now if w not in was]), ("gone", [w for w in was if w not in now])) if names))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
