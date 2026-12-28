from __future__ import annotations

import http.client
import json
import shutil
import threading
from pathlib import Path

import pytest

from frontlines.server import list_runs, make_server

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
    manifest = json.loads(get(srv, "/runs/sample_run/run.json")[2])
    assert r["settings"] == manifest["settings"] and r["settings"]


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


def test_api_runs_survives_any_bad_run(env):
    """One bad run.json must never break the listing (or the browser's parse)."""
    srv, runs, _ = env

    def bad(name: str, text: str) -> None:
        (runs / name).mkdir()
        (runs / name / "run.json").write_text(text, encoding="utf-8")

    bad("too-deep", "[" * 200000 + "]" * 200000)                 # RecursionError in the parser
    bad("deep-object", '{"a":' * 200000 + "1" + "}" * 200000)
    bad("not-a-number", '{"run_id": "x", "created": "2030-01-01", "latest_turn": NaN}')
    bad("infinite", '{"created": "2030-01-01", "outcome": {"turn": -Infinity}}')
    bad("huge-int", '{"created": "2030-01-01", "latest_turn": ' + "9" * 5000 + "}")
    bad("a-list", "[1, 2, 3]")
    bad("odd-shapes", '{"created": "2030-01-01", "settings": [1], "nations": 7}')
    bad("empty-file", "")
    (runs / "a-directory").mkdir()
    (runs / "a-directory" / "run.json").mkdir()
    bad("fine-but-odd", '{"created": 2031, "nations": [1, {"id": "a"}], "settings": null}')

    s, _, body = get(srv, "/api/runs")
    assert s == 200

    def refuse(name):
        raise AssertionError(f"{name} in the run list")

    data = json.loads(body, parse_constant=refuse)
    assert [r["run_id"] for r in data] == ["fine-but-odd", "sample_run"]
    assert data[0]["nations"] == [{"id": "a", "name": None, "color": None, "leader": None}]
    assert list_runs(runs) == data


def test_api_runs_lists_a_battle(env, monkeypatch):
    from frontlines.battle import runner
    from test_battle_runner import SPECS, install_fakes
    install_fakes(monkeypatch)
    srv, runs, _ = env
    runner.run_battle(runs, "fight", 42, SPECS, rounds=2)
    listed = {r["run_id"]: r for r in json.loads(get(srv, "/api/runs")[2])}
    assert set(listed) == {"sample_run", "fight"}
    battle = listed["fight"]
    assert battle["status"] == "finished"
    assert (battle["latest_turn"], battle["max_turns"]) == (2, 2)
    assert [(n["id"], n["name"]) for n in battle["nations"]] == [("a", "Red"), ("b", "Blue")]
    assert battle["outcome"]["winner"] == "a" and battle["outcome"]["turn"] == 2
    assert (battle["mode"], listed["sample_run"]["mode"]) == ("battle", "war")
    arena = json.loads(get(srv, "/runs/fight/arena.json")[2])
    assert (battle["place"], listed["sample_run"]["place"]) == (arena.get("name"), None)
    for name in ("arena.json", "parts.json", "forces.json", "rounds/round_0001.json", "rounds/round_0002.json"):
        status, headers, body = get(srv, f"/runs/fight/{name}")
        assert status == 200 and headers["Cache-Control"] == "no-store", name
        assert json.loads(body) == json.loads((runs / "fight" / name).read_text(encoding="utf-8"))
    for name in ("rounds/round_0003.json", "rounds/", "rounds/round_1.json", "rounds/turn_0001.json",
                 "turns/round_0001.json", "rounds/..%2frun.json", "secret.json"):
        assert get(srv, f"/runs/fight/{name}")[0] in (403, 404), name
    # A battle has no map: it must give an error, not a page.
    assert get(srv, "/runs/fight/run.json")[0] == 200
    assert get(srv, "/runs/fight/map.json")[0] == 404
