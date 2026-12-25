"""The showroom: every machine and soldier, drawn with the battle viewer's own modules.

    python tools/battle/showroom/serve.py OUT_DIR           serve it; open the address by hand
    python tools/battle/showroom/serve.py OUT_DIR --headless   photograph everything without a window, stop
    python tools/battle/showroom/serve.py OUT_DIR --shoot   the same in the browser you see

What is shown comes from the parts catalog, so a new hull, turret, gun, tyre or
squad weapon appears without changing this tool. Pictures (PNG sheets) go to
OUT_DIR, which must be outside the repository. In the page's address: ?save=1
photographs, &only=NAME takes the sheets whose name contains NAME, &side=b
draws them in blue. The sheets `wrecks-*` have every hull by what happened to
it, `used-*` machines of both sides new, half used and heavily used. The sheets
`vehicles-*` and `more-*` show vehicles and weapons that are drawn but not in the game: their list is in
viewer/battle/vehicles.js, not in the catalog; `works-*` show field works, `planes` the planes, `boats` the boats, `sea` boats, wrecks and splashes in the water.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import threading
import webbrowser
from dataclasses import asdict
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

# Plate to show the machines with, where the hull takes it: enough for side skirts.
ARMOUR = {"front": 40, "side": 30, "rear": 20}


def _build(catalog: dict, design: dict) -> tuple[object, list[dict]]:
    """The design with the plate above, or with the thinnest if that is too heavy or too thick."""
    hull = catalog["hulls"][design["hull"]]
    most = parts.thickest(catalog, hull)
    plate = {face: min(mm, most) for face, mm in ARMOUR.items()}
    fixed = hull["fixed"]
    spec, rejected = None, []
    for faces in (plate, {face: int(catalog["armour"]["min"]) for face in plate}):
        armour = {"turret": {"front": faces["front"]}} if fixed else {"hull": faces, "turret": faces}
        spec, rejected = parts.make_spec(catalog, {**design, "armour": armour})
        if spec:
            break
    return spec, rejected


def listing(catalog: dict) -> dict:
    """What the page shows: every hull with every turret, gun and tracks that fit it, and every squad weapon."""
    machines, refused = [], []
    for hull_id, hull in catalog["hulls"].items():
        engines = parts.fitting_engines(catalog, hull) or [None]
        for turret_id in parts.fitting_turrets(catalog, hull):
            row = 0
            for gun_id in parts.fitting_guns(catalog, catalog["turrets"][turret_id]):
                for tracks_id in parts.fitting_tracks(catalog, hull) or [None]:
                    design = {"name": "shown", "hull": hull_id, "turret": turret_id, "gun": gun_id,
                              "engine": engines[row % len(engines)], "tracks": tracks_id}
                    row += 1
                    spec, rejected = _build(catalog, design)
                    label = " ".join(x for x in (hull_id, turret_id, gun_id, tracks_id, design["engine"]) if x)
                    if spec is None:
                        refused.append({"label": label, "reason": rejected[0]["reason"]})
                        continue
                    data = asdict(spec)
                    del data["design"]
                    machines.append({"label": label, "hull": hull_id, "turret": turret_id, "gun": gun_id,
                                     "tracks": tracks_id, "spec": data})
    squads = []
    for weapon_id, kind in catalog.get("squads", {}).get("weapons", {}).items():
        serves = {pair[1]: kind["men"][pair[0]] for pair in kind.get("teams", [])}      # an assistant: his gunner's weapon
        men = sorted({(gun, serves.get(i, "")) for i, gun in enumerate(kind["men"])})
        squads.append({"weapon": weapon_id, "name": kind["name"],
                       "men": [{"gun": gun, "serves": served} for gun, served in men]})
    return {"machines": machines, "refused": refused, "squads": squads, "suspension": catalog["suspension"]}


class Showroom(SimpleHTTPRequestHandler):
    """The page, the viewer's files, the list, and the pictures coming back."""

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript"}
    out: Path
    status = 0

    def translate_path(self, path: str) -> str:
        wanted = urlparse(path).path.lstrip("/") or "index.html"
        base = ROOT if wanted.startswith("viewer/") else HERE
        found = (base / wanted).resolve()
        allowed = found.is_relative_to(ROOT / "viewer") or found in (HERE / "index.html", HERE / "showroom.js")
        return str(found if allowed else HERE / "no-such-file")

    def do_GET(self) -> None:
        if urlparse(self.path).path != "/list.json":
            super().do_GET()
            return
        body = json.dumps(listing(parts.load_catalog())).encode()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        # A page from elsewhere must not write here.
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        name = query.get("name", [""])[0]
        if url.path == "/save" and re.fullmatch(r"[\w-]+\.png", name):
            try:
                picture = base64.b64decode(data.partition(b",")[2], validate=True)
            except ValueError:
                picture = b""
            if not picture:
                self.send_error(HTTPStatus.BAD_REQUEST, "not a data URL")
                return
            self.out.mkdir(parents=True, exist_ok=True)
            (self.out / name).write_bytes(picture)
            print(self.out / name, flush=True)
        elif url.path == "/done":
            error = query.get("error", [""])[0]
            if error:
                print(f"the page failed: {error}", file=sys.stderr)
                type(self).status = 1
            if self.server.quit_when_done:
                threading.Thread(target=self.server.shutdown).start()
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


class Server(ThreadingHTTPServer):
    allow_reuse_address = False      # Windows would let two programs have one port
    quit_when_done = False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Show or photograph every machine and soldier of battle mode.")
    ap.add_argument("out", type=Path, help="where pictures go; outside the repository")
    ap.add_argument("--port", type=int, help="default 8795, or any free one with --headless")
    ap.add_argument("--shoot", action="store_true", help="open a browser, photograph everything, then stop")
    ap.add_argument("--headless", action="store_true", help="as --shoot, in a browser without a window that this tool starts and closes")
    ap.add_argument("--only", default="", help="with --shoot or --headless, only the sheets whose name contains this")
    ap.add_argument("--limit", type=float, default=300, help="with --shoot or --headless, give up after this many seconds")
    args = ap.parse_args(argv)
    Showroom.out, Showroom.status = args.out.resolve(), 0
    if Showroom.out.is_relative_to(ROOT):
        ap.error("OUT_DIR must be outside the repository")
    hidden = None
    if args.headless:
        try:
            hidden = browser.Hidden()
        except FileNotFoundError as e:
            ap.error(str(e))
    port = args.port if args.port is not None else 0 if hidden else 8795
    try:
        server = Server(("127.0.0.1", port), Showroom)
    except OSError as e:
        ap.error(f"port {port} cannot be used ({e}); give another with --port")
    server.quit_when_done = args.shoot or args.headless
    address = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"showroom at {address}  (add ?save=1 to photograph into {Showroom.out})", flush=True)
    def give_up() -> None:
        print(f"the page was not done in {args.limit:g} seconds", file=sys.stderr)
        Showroom.status = 1
        server.shutdown()

    timer = threading.Timer(args.limit, give_up)
    timer.daemon = True
    try:
        if server.quit_when_done:
            timer.start()
            (hidden or webbrowser).open(f"{address}?save=1" + (f"&only={args.only}" if args.only else ""))
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        timer.cancel()
        server.server_close()
        if hidden:
            hidden.close()
    return Showroom.status


if __name__ == "__main__":
    raise SystemExit(main())
