"""The showroom (tools/battle/showroom) shows every part the catalog has."""

import importlib.util
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from frontlines.battle import parts

ROOT = Path(__file__).resolve().parent.parent


def _serve():
    spec = importlib.util.spec_from_file_location("battle_showroom", ROOT / "tools" / "battle" / "showroom" / "serve.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_list_covers_every_hull_turret_gun_tracks_and_squad_weapon():
    catalog = parts.load_catalog()
    listed = _serve().listing(catalog)
    for key, table in (("hull", "hulls"), ("turret", "turrets"), ("gun", "guns"), ("tracks", "tracks")):
        assert {m[key] for m in listed["machines"]} - {None} == set(catalog[table]), key
    weapons = catalog["squads"]["weapons"]
    assert {s["weapon"] for s in listed["squads"]} == set(weapons)
    for squad in listed["squads"]:
        assert {m["gun"] for m in squad["men"]} == set(weapons[squad["weapon"]]["men"])


def test_a_part_added_to_the_catalog_appears():
    catalog = parts.load_catalog()
    catalog["guns"]["extra"] = dict(catalog["guns"]["20"])
    assert "extra" in {m["gun"] for m in _serve().listing(catalog)["machines"]}


def test_a_page_that_never_reports_is_given_up(tmp_path, monkeypatch):
    serve, opened = _serve(), []
    monkeypatch.setattr(serve.webbrowser, "open", opened.append)
    assert serve.main([str(tmp_path / "out"), "--port", "0", "--shoot", "--limit", "0.2"]) == 1
    assert len(opened) == 1


def test_only_a_picture_is_saved(tmp_path):
    serve = _serve()
    serve.Showroom.out = tmp_path / "out"
    server = serve.Server(("127.0.0.1", 0), serve.Showroom)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        def save(body: bytes) -> int:
            url = f"http://127.0.0.1:{server.server_address[1]}/save?name=a.png"
            with urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST"), timeout=10) as answer:
                return answer.status

        for body in (b"no comma", b"data:,", b"data:image/png;base64,###"):
            with pytest.raises(urllib.error.HTTPError) as refused:
                save(body)
            assert refused.value.code == 400
        assert not (tmp_path / "out").exists()
        assert save(b"data:image/png;base64,aGVsbG8=") == 204
        assert (tmp_path / "out" / "a.png").read_bytes() == b"hello"
    finally:
        server.shutdown()
        server.server_close()
