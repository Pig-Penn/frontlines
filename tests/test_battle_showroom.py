"""The showroom (tools/battle/showroom) shows every part the catalog has."""

import importlib.util
from pathlib import Path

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
