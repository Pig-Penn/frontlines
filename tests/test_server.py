from __future__ import annotations

import http.client
import json
import shutil
import threading
from pathlib import Path

import pytest

from frontlines.server import make_server

FIXTURE = Path(__file__).parent / "fixtures" / "sample_run"


@pytest.fixture()
def env(tmp_path):
    runs = tmp_path / "runs"
    shutil.copytree(FIXTURE, runs / "sample_run")
    # a broken run and a non-run directory must be skipped
    (runs / "broken").mkdir()
    (runs / "broken" / "run.json").write_text("{not json", encoding="utf-8")
    (runs / "empty").mkdir()
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    (viewer / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    (viewer / "viewer.js").write_text("console.log(1)", encoding="utf-8")
    (viewer / "viewer.css").write_text("body{}", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    srv = make_server(runs, 0, viewer)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv, runs, tmp_path
    srv.shutdown()
    srv.server_close()
    t.join(timeout=5)


def get(srv, path, method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
    try:
        conn.request(method, path)
        r = conn.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    finally:
        conn.close()


def test_binds_loopback_only(env):
    srv, _, _ = env
    assert srv.server_address[0] == "127.0.0.1"


def test_index_and_static(env):
    srv, _, _ = env
    s, h, b = get(srv, "/")
    assert s == 200 and h["Content-Type"].startswith("text/html") and b"<title>" in b
    s, h, _ = get(srv, "/viewer.js")
    assert s == 200 and "javascript" in h["Content-Type"]
    s, h, _ = get(srv, "/viewer.css")
    assert s == 200 and h["Content-Type"].startswith("text/css")
    assert get(srv, "/nope.js")[0] == 404


def test_api_runs(env):
    srv, runs, _ = env
    s, h, b = get(srv, "/api/runs")
    assert s == 200
    assert h["Content-Type"].startswith("application/json")
    assert h["Cache-Control"] == "no-store"
    data = json.loads(b)
    assert [r["run_id"] for r in data] == ["sample_run"]
    r = data[0]
    assert r["status"] == "finished" and r["latest_turn"] == 5
    assert r["outcome"]["winner"] == "valmark"
    assert [n["id"] for n in r["nations"]] == ["ardenia", "valmark"]


def test_api_runs_newest_first(env):
    srv, runs, _ = env
    shutil.copytree(runs / "sample_run", runs / "newer")
    m = json.loads((runs / "newer" / "run.json").read_text(encoding="utf-8"))
    m["created"] = "2027-01-01T00:00:00Z"
    m["run_id"] = "newer"
    (runs / "newer" / "run.json").write_text(json.dumps(m), encoding="utf-8")
    ids = [r["run_id"] for r in json.loads(get(srv, "/api/runs")[2])]
    assert ids == ["newer", "sample_run"]


def test_run_files(env):
    srv, _, _ = env
    for path in ("run.json", "map.json", "catalog.json", "turns/turn_0000.json", "turns/turn_0005.json"):
        s, h, b = get(srv, f"/runs/sample_run/{path}")
        assert s == 200, path
        assert h["Content-Type"].startswith("application/json")
        assert h["Cache-Control"] == "no-store"
        json.loads(b)
    assert get(srv, "/runs/sample_run/turns/turn_0099.json")[0] == 404
    assert get(srv, "/runs/missing/run.json")[0] == 404
    assert get(srv, "/runs/sample_run/")[0] == 404
    assert get(srv, "/runs/sample_run/turns/")[0] == 404
    assert get(srv, "/runs/sample_run/other.txt")[0] == 404


@pytest.mark.parametrize(
    "path",
    [
        "/../secret.txt",
        "/%2e%2e/secret.txt",
        "/%2e%2e%2fsecret.txt",
        "/..%2fsecret.txt",
        "/..%5csecret.txt",
        "/runs/../secret.txt",
        "/runs/sample_run/../../secret.txt",
        "/runs/sample_run/%2e%2e/%2e%2e/secret.txt",
        "/runs/sample_run/turns/..%2f..%2f..%2fsecret.txt",
        "/runs/%2e%2e/secret.txt",
        "/..%00/secret.txt",
        "/C:/Windows/win.ini",
    ],
)
def test_traversal_refused(env, path):
    srv, _, _ = env
    s, _, b = get(srv, path)
    assert s in (400, 403, 404)
    assert b"secret" not in b.replace(b'"error"', b"")


def test_only_get(env):
    srv, _, _ = env
    for m in ("POST", "PUT", "DELETE", "PATCH"):
        s, h, _ = get(srv, "/", method=m)
        assert s == 405 and h["Allow"] == "GET"


def test_default_viewer_root_points_at_viewer_dir(tmp_path):
    srv = make_server(tmp_path, 0)
    try:
        assert srv.viewer_root.name == "viewer"
    finally:
        srv.server_close()
