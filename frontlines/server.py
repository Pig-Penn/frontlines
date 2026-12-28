"""Viewer server: a small read-only HTTP server for the browser viewer (contracts 6.10).

Standard library only. Bound to 127.0.0.1. GET only.

Routes:
  /                              viewer/index.html
  /<static path>                 files under viewer_root
  /api/runs                      JSON list of runs, newest first
  /runs/<run_id>/run.json        a run's manifest
  /runs/<run_id>/map.json
  /runs/<run_id>/catalog.json
  /runs/<run_id>/turns/turn_NNNN.json

A battle (docs/battle-contracts.md 9.1) has arena.json, parts.json, forces.json
and rounds/round_NNNN.json instead of the map, the catalog and the turns.
"""

from __future__ import annotations

import http.server
import json
import re
import threading
import urllib.parse
from pathlib import Path

HOST = "127.0.0.1"

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".txt": "text/plain; charset=utf-8",
}

_RUN_FILE = re.compile(r"^(run|map|catalog|arena|parts|forces)\.json$"
                       r"|^(turns/turn|rounds/round)_\d{4,}\.json$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def default_viewer_root() -> Path:
    return Path(__file__).resolve().parent.parent / "viewer"


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _safe_segments(raw_path: str) -> list[str] | None:
    """Decode a URL path into segments; None if anything looks like traversal."""
    if "\x00" in raw_path:
        return None
    decoded = urllib.parse.unquote(raw_path)
    if "\x00" in decoded or "\\" in decoded:
        return None
    segments = [s for s in decoded.split("/") if s != ""]
    for seg in segments:
        if seg in (".", "..") or ":" in seg:
            return None
    return segments


def _no_constants(name: str):
    """NaN and Infinity are not JSON: a browser could not parse the listing."""
    raise ValueError(f"{name} is not valid JSON")


_places: dict[Path, str | None] = {}      # an arena.json never changes once written


def _place(run: Path) -> str | None:
    """The name of a battle's ground, so that the list need not fetch every arena."""
    if run not in _places:
        try:
            name = json.loads((run / "arena.json").read_text(encoding="utf-8")).get("name")
        except (OSError, ValueError, AttributeError, RecursionError):
            return None                    # perhaps not written yet: look again next time
        _places[run] = name if isinstance(name, str) else None
    return _places[run]


def list_runs(runs_root: Path) -> list[dict]:
    """Summaries of every run directory with a readable run.json, newest first."""
    found: list[dict] = []
    try:
        entries = sorted(runs_root.iterdir())
    except OSError:
        return []
    for entry in entries:
        try:
            if not entry.is_dir() or not _RUN_ID.match(entry.name):
                continue
            manifest = json.loads((entry / "run.json").read_text(encoding="utf-8"),
                                  parse_constant=_no_constants)
            if not isinstance(manifest, dict):
                continue
            nations = [
                {
                    "id": n.get("id"),
                    "name": n.get("name"),
                    "color": n.get("color"),
                    "leader": n.get("leader"),
                }
                for n in manifest.get("nations", [])
                if isinstance(n, dict)
            ]
            settings = manifest.get("settings")
            summary = {
                "run_id": entry.name,
                "mode": manifest.get("mode") or "war",
                "status": manifest.get("status"),
                "latest_turn": manifest.get("latest_turn"),
                "max_turns": (manifest.get("settings") or {}).get("max_turns"),
                "created": manifest.get("created") or "",
                "settings": settings if isinstance(settings, dict) else {},
                "nations": nations,
                "outcome": manifest.get("outcome"),
                "place": _place(entry) if manifest.get("mode") == "battle" else None,
            }
            json.dumps(summary, allow_nan=False)   # must survive the trip to the browser
            found.append(summary)
        except Exception:
            # Unreadable, not JSON, the wrong shape, or nested so deeply that
            # the parser gives up (RecursionError): skip that run. One bad
            # run must never break the listing.
            continue
    found.sort(key=lambda r: str(r["created"]), reverse=True)
    return found


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "FrontlinesViewer/1"

    # -- helpers --------------------------------------------------------
    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        pass

    def _send(self, status: int, body: bytes, content_type: str, no_store: bool = False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if no_store:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status: int, message: str):
        body = json.dumps({"error": message}).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", no_store=True)

    def _send_file(self, path: Path, root: Path):
        try:
            real = path.resolve(strict=True)
        except (OSError, RuntimeError):
            return self._error(404, "not found")
        if not _inside(real, root) or not real.is_file():
            return self._error(404, "not found")
        try:
            data = real.read_bytes()
        except OSError:
            return self._error(404, "not found")
        ctype = _CONTENT_TYPES.get(real.suffix.lower(), "application/octet-stream")
        # Viewer sources change while developing; JSON changes while a game runs.
        self._send(200, data, ctype, no_store=True)

    # -- routing --------------------------------------------------------
    def do_GET(self):  # noqa: N802
        raw_path = urllib.parse.urlsplit(self.path).path
        segments = _safe_segments(raw_path)
        if segments is None:
            return self._error(403, "forbidden")

        cfg = self.server  # type: ignore[attr-defined]
        if segments == ["api", "runs"]:
            body = json.dumps(list_runs(cfg.runs_root)).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8", no_store=True)

        if segments and segments[0] == "api":
            return self._error(404, "not found")

        if segments and segments[0] == "runs":
            if len(segments) < 3 or not _RUN_ID.match(segments[1]):
                return self._error(404, "not found")
            rel = "/".join(segments[2:])
            if not _RUN_FILE.match(rel):
                return self._error(404, "not found")
            return self._send_file(cfg.runs_root / segments[1] / rel, cfg.runs_root)

        rel_parts = segments or ["index.html"]
        return self._send_file(cfg.viewer_root.joinpath(*rel_parts), cfg.viewer_root)

    def _method_not_allowed(self):
        self.send_response(405)
        self.send_header("Allow", "GET")
        body = b'{"error": "method not allowed"}'
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _method_not_allowed


def make_server(
    runs_root: Path, port: int = 8765, viewer_root: Path | None = None
) -> http.server.ThreadingHTTPServer:
    """Build (but do not start) the server. Port 0 picks a free port."""
    server = http.server.ThreadingHTTPServer((HOST, port), _Handler)
    server.daemon_threads = True
    server.runs_root = Path(runs_root).resolve()  # type: ignore[attr-defined]
    server.viewer_root = (  # type: ignore[attr-defined]
        Path(viewer_root) if viewer_root is not None else default_viewer_root()
    ).resolve()
    return server


def serve(runs_root: Path, port: int = 8765, viewer_root: Path | None = None) -> None:
    """Serve until interrupted; prints the URL."""
    server = make_server(runs_root, port, viewer_root)
    host, actual = server.server_address[:2]
    print(f"Frontlines viewer: http://{host}:{actual}/  (runs: {server.runs_root})", flush=True)  # type: ignore[attr-defined]
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def start_in_thread(server: http.server.ThreadingHTTPServer) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread
