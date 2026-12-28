"""Look at vehicles of viewer/battle/vehicles.js, as they are drawn in this checkout.

    python tools/battle/models/look.py OUT_DIR KIND...            nine views of each
    python tools/battle/models/look.py OUT_DIR KIND... --close    close up, where faults show
    python tools/battle/models/look.py OUT_DIR KIND --beside KIND...   in one row, from six sides
    python tools/battle/models/look.py OUT_DIR KIND --beside KIND... --view behind   from this side only, larger
    python tools/battle/models/look.py OUT_DIR TEAM... --steps up|fire|march|lost|slope   a team step by step
    python tools/battle/models/look.py OUT_DIR KIND... --grass    on the grass of a battle, 60 m away
    python tools/battle/models/look.py OUT_DIR BOAT... --coast    boats at sea and on the beach of a battlefield, from near, from 60 m and from afar, and what the sea costs
    python tools/battle/models/look.py OUT_DIR KIND... --before [COMMIT]   as committed, over what it is now
    python tools/battle/models/look.py OUT_DIR KIND --at X,Y,Z [--from YAW,PITCH] [--far M] [--turret D] [--gun D] [--steer D] [--used]

KIND is a name in SIZES, or name:version for one version only; or a machine of the game,
hull-turret-gun or hull-turret-gun-tracks as in frontlines/data/battle.json: light-small-37. Without a version the views
share the first and the last between them. Field works, planes and boats (WORKS, HANGAR, BOATS in their files) are asked for in the same way. Several of --close, --grass and so on can be given at
once; --nine adds the nine views to them. PNG sheets go to OUT_DIR, outside the repository.
The browser (Chrome, Chromium or Edge) is found, started without a window and closed by this tool.
Of a team, --at also takes --up 0 to 1, --since S and --until S seconds, --walk METRES and --how JSON (teams.js).
With --at: metres, x forward, y left, z up; yaw 0 looks at the front, 90 at the left side, 180 at the
rear. Give --at or --from several times for several pictures on one sheet.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import re
import subprocess
import sys
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontlines.battle import parts  # noqa: E402
from tools.battle import browser  # noqa: E402
from tools.battle.models.check import hangar, kinds_of, viewer_at  # noqa: E402
from tools.battle.showroom.serve import listing  # noqa: E402


class Page(SimpleHTTPRequestHandler):
    """The page, the viewer's files, an older viewer, a battle's files, the job, and the pictures coming back."""

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}

    def translate_path(self, path: str) -> str:
        wanted = urlparse(path).path.lstrip("/") or "look.html"
        for prefix, root in self.server.roots.items():
            found = (root / wanted.removeprefix(prefix)).resolve()
            if wanted.startswith(prefix) and found.is_relative_to(root.resolve()):
                return str(found)
        return str(HERE / (wanted if wanted in ("look.html", "look.js") else "no-such-file"))

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path == "/job.json":
            self._send(json.dumps(self.server.job).encode(), "application/json")
        elif url.path == "/viewer/battle/index.html":
            # The real battle page, and look.js with it.
            text = (ROOT / "viewer" / "battle" / "index.html").read_text(encoding="utf-8")
            self._send(text.replace("</body>", '<script type="module" src="/look.js"></script></body>').encode(), "text/html; charset=utf-8")
        else:
            super().do_GET()

    def _send(self, body: bytes, kind: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        url, server = urlparse(self.path), self.server
        query, data = parse_qs(url.query), self.rfile.read(int(self.headers.get("Content-Length", 0)))
        origin, name = self.headers.get("Origin"), query.get("name", [""])[0]
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            self.send_error(HTTPStatus.FORBIDDEN)        # a page from elsewhere must not write here
            return
        if url.path == "/save" and re.fullmatch(r"[\w-]+\.png", name):
            server.out.mkdir(parents=True, exist_ok=True)
            (server.out / name).write_bytes(base64.b64decode(data.partition(b",")[2]))
            print(server.out / name, flush=True)
        elif url.path == "/say":
            print(data.decode("utf-8", "replace"), flush=True)
        elif url.path == "/done":
            server.error = server.error or query.get("error", [""])[0]
            server.over.set()
        else:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args: object) -> None:
        pass


def draw(job: dict, out: Path, limit: float = 180, older: Path | None = None, runs: Path | None = None) -> str:
    """Draw one job in a hidden browser; what went wrong, or an empty string."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    server.roots = {"viewer/": ROOT / "viewer", **({"before/viewer/": older} if older else {}), **({"runs/": runs} if runs else {})}
    server.job, server.out, server.error, server.over = job, out, "", threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_address[1]}/" + ("viewer/battle/index.html?run=grass" if runs else "")
    try:
        with browser.Hidden() as hidden:
            hidden.open(address)
            end = time.monotonic() + limit
            while not server.over.wait(0.25):
                if hidden.gone():
                    return f"the browser stopped by itself: {hidden.program}"
                if time.monotonic() > end:
                    return f"the page was not done in {limit:g} seconds"
    finally:
        server.shutdown()
        server.server_close()
    return server.error


def put_to_sea(path: Path) -> None:
    """Give a battlefield a coast along its low side, only to look at: a bed that falls away, a beach, and nothing standing in the water."""
    arena = json.loads(path.read_text(encoding="utf-8"))
    size, cell, rows = arena["size"], arena["cell"], arena["heights"]

    def shore(x: float) -> float:
        return size * 0.27 + 26 * math.sin(x / 130) + 11 * math.sin(x / 47 + 2)

    level = 4.0
    for j, row in enumerate(rows):
        for i, h in enumerate(row):
            inland = j * cell - shore(i * cell)
            beach = level + (min(inland * 0.045, 3.0) if inland > 0 else max(inland * 0.04, -7.0))
            land = min(1.0, max(0.0, (inland - 35) / 90))
            row[i] = round(beach + (max(h, level + 1.5) - beach) * land * land * (3 - 2 * land), 2)
    dry = lambda x, y: y - shore(x) > 45  # noqa: E731
    arena["sea"] = {"level": level}
    arena["trees"] = [t for t in arena["trees"] if dry(t[0], t[1])]
    for name in ("houses", "woods"):
        arena[name] = [o for o in arena[name] if dry(o["x"], o["y"])]
    arena["works"] = [w for w in arena.get("works", []) if all(dry(p[0], p[1]) for p in w["parts"])]
    path.write_text(json.dumps(arena), encoding="utf-8")


def of_the_game(wanted: set[str]) -> dict:
    """What a job needs to draw those of `wanted` that are designs of the game, with the first tracks and engine that fit if none are named."""
    catalog, found = parts.load_catalog(), {}
    for m in listing(catalog)["machines"]:
        short = f"{m['hull']}-{m['turret']}-{m['gun']}"
        for name in (short, f"{short}-{m['tracks']}"):
            if name in wanted:
                found.setdefault(name, {"name": m["label"], "spec": m["spec"]})
    return {"machines": found, "suspension": catalog["suspension"]} if found else {}


def numbers(count: int):
    def read(text: str) -> list[float]:
        found = [float(x) for x in text.split(",")]
        if len(found) != count:
            raise ValueError
        return found
    read.__name__ = f"{count} numbers with commas between them"
    return read


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path, metavar="OUT_DIR", help="where pictures go; outside the repository")
    ap.add_argument("kinds", nargs="+", metavar="KIND", help="a name in SIZES, name:version, or a machine of the game as hull-turret-gun")
    ap.add_argument("--nine", action="store_true", help="the nine views; the default if nothing else is asked for")
    ap.add_argument("--close", action="store_true", help="twelve pictures close up")
    ap.add_argument("--beside", nargs="+", default=[], metavar="KIND", help="KIND and these in one row")
    ap.add_argument("--view", action="append", default=[], choices=("front", "ahead", "rear", "behind", "side", "above"), help="with --beside: only from here; may be given several times")
    ap.add_argument("--grass", action="store_true", help="all KINDs, red and blue, on the grass at 60 m")
    ap.add_argument("--coast", action="store_true", help="a battlefield with a sea (viewer/battle/water.js), boats, splashes and a wreck on it; KINDs are boats")
    ap.add_argument("--before", nargs="?", const="HEAD", metavar="COMMIT", help="as it was in COMMIT (default HEAD) over what it is now")
    ap.add_argument("--at", type=numbers(3), action="append", metavar="X,Y,Z", help="a picture of this point, in metres")
    ap.add_argument("--from", type=numbers(2), action="append", dest="side", metavar="YAW,PITCH", help="with --at: where from, in degrees (default 35,20)")
    ap.add_argument("--far", type=float, default=4, metavar="M", help="with --at: how many metres away")
    for name in ("turret", "gun", "steer"):
        ap.add_argument(f"--{name}", type=float, default=0, metavar="DEGREES", help=f"with --at: how the {name} stands")
    ap.add_argument("--steps", action="append", default=[], choices=("up", "fire", "march", "lost", "slope"), help="of teams: setting up, the firing round or belt, a stride, men lost, or slopes, picture by picture; may be given several times")
    for name in ("up", "since", "until", "walk"):
        ap.add_argument(f"--{name}", type=float, help=f"with --at, of a team: {name}, as Team3D.update takes it")
    ap.add_argument("--how", type=json.loads, default={}, metavar="JSON", help='with --at, of a team: more of how, such as {"rounds": 3, "slope": [0.2, 0]}')
    ap.add_argument("--used", action="store_true", help="with --at: dirty and worn")
    ap.add_argument("--men", action="store_true", help="of field works: with men at their places")
    ap.add_argument("--state", type=json.loads, default={}, metavar="JSON", help='of planes and boats: what has happened to it, such as {"holes": 1, "tips": "left"}')
    ap.add_argument("--still", action="store_true", help="of planes: the propeller stands, a ramp is down; of boats: out of the water")
    ap.add_argument("--limit", type=float, default=180, help="give up on a sheet after this many seconds")
    argv, joined = list(sys.argv[1:] if argv is None else argv), []
    for word in argv:                # -1,0,2 after --at is a place, not an option
        if joined and joined[-1] in ("--at", "--from"):
            joined[-1] += f"={word}"
        else:
            joined.append(word)
    args = ap.parse_args(joined)
    out = args.out.resolve()
    if out.is_relative_to(ROOT):
        ap.error("OUT_DIR must be outside the repository")
    game = of_the_game({what for what in [*args.kinds, *args.beside]})
    if args.coast and not {what.partition(":")[0] for what in args.kinds} <= set(kinds_of(file="boats.js", name="BOATS")):
        ap.error("--coast is for boats")
    known = {**kinds_of(), **kinds_of(file="fortifications.js", name="WORKS"), **hangar(), **kinds_of(file="boats.js", name="BOATS"), **{name: ["standard"] for name in game.get("machines", {})}}
    for what in [*args.kinds, *args.beside]:
        kind, _, version = what.partition(":")
        if kind not in known:
            ap.error(f"no vehicle {kind!r}; there are: {', '.join(known)}")
        if version and version not in known[kind]:
            ap.error(f"{kind} has no version {version!r}; it has: {', '.join(known[kind])}")
    if args.view and not args.beside:
        ap.error("--view goes with --beside")
    if not browser.find():
        ap.error(browser.NONE)
    jobs = [{"look": look, "kinds": args.kinds} for look in ("close", "grass", "coast", "before") if getattr(args, look)]
    if args.beside:
        jobs.append({"look": "beside", "kinds": [*args.kinds, *args.beside], "sides": list(dict.fromkeys(args.view))})
    if args.at and not args.coast:
        sides = args.side or [[35, 20]]
        if len(args.at) != len(sides) and 1 not in (len(args.at), len(sides)):
            ap.error("give one --at or one --from, or as many of each")
        most = max(len(args.at), len(sides))
        shots = list(zip(args.at * (most // len(args.at)), sides * (most // len(sides))))
        jobs.append({"look": "at", "kinds": args.kinds, "shots": shots, "far": args.far, "used": args.used,
                     "pose": {"turret": args.turret, "gun": args.gun, "steer": args.steer}, "up": args.up, "walked": args.walk or 0,
                     "how": {**args.how, **{name: getattr(args, name) for name in ("since", "until") if getattr(args, name) is not None}}})
    jobs += [{"look": "steps", "kinds": args.kinds, "what": what} for what in args.steps]
    if args.nine or not jobs:
        jobs.insert(0, {"look": "nine", "kinds": args.kinds})
    if args.coast and args.at:           # places on the battlefield instead of the usual pictures
        for job in jobs:
            if job["look"] == "coast":
                job.update(shots=list(zip(args.at, (args.side or [[35, 20]]) * len(args.at))), far=args.far)
    status = 0
    with tempfile.TemporaryDirectory(prefix="frontlines-look-") as tmp:
        for job in jobs:
            more = {}
            if job["look"] == "before":
                more["older"] = viewer_at(args.before, Path(tmp) / "before")
            if job["look"] in ("grass", "coast"):
                # A short battle of scripted commanders, only for its field.
                more["runs"] = Path(tmp) / f"runs-{job['look']}"
                subprocess.run([sys.executable, "-m", "frontlines", "battle", "--seed", "42", "--a", "scripted:hunter", "--b", "scripted:steady",
                                "--rounds", "1", "--runs-dir", str(more["runs"])], cwd=ROOT, check=True, capture_output=True)
                next(more["runs"].iterdir()).rename(more["runs"] / "grass")
                if job["look"] == "coast":
                    put_to_sea(more["runs"] / "grass" / "arena.json")
            error = draw({**job, **game, "men": args.men, "state": args.state, "still": args.still}, out, args.limit, **more)
            if error:
                print(f"{job['look']} failed: {error}", file=sys.stderr)
                status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
