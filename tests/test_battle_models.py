"""The tools for drawing vehicles (tools/battle/models, docs/battle-models.md)."""

from __future__ import annotations

import json
import os
import shutil

import pytest

from tools.battle import browser
from tools.battle.models import check, look

RECORD = "look at its touches, then: python tools/battle/models/check.py KIND --record"


def test_every_vehicle_has_its_list_of_accepted_touches():
    known, accepted = check.kinds_of(), json.loads(check.ACCEPTED.read_text(encoding="utf-8"))
    assert {"mortar", "heavy_mortar", "tripod_gun", "heavy_tripod_gun"} <= check.teams() < set(known)
    assert set(accepted) == {f"{kind}:{version}" for kind in known if kind not in check.teams() for version in known[kind]}, RECORD


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_a_touch_is_told_unless_it_is_accepted(tmp_path):
    what, accepted = "culverin:standard", json.loads(check.ACCEPTED.read_text(encoding="utf-8"))
    said = check.sweep(check.copy_of(check.ROOT / "viewer", tmp_path), [what])[what]
    touches = said["touches"]
    assert touches and check.new_touches(touches, {}) == touches
    assert not check.new_touches(touches, accepted[what]), RECORD
    # One that is accepted, but now reaches 4 cm further, is new again.
    grown = [{**touches[0], "box": [touches[0]["box"][0] - 0.04, *touches[0]["box"][1:]]}]
    assert check.new_touches(grown, {touches[0]["key"]: touches[0]["box"]}) == grown
    assert said["triangles"] > 1000 and len(said["clear"]["gun"]) == 5 and "each way" in check.in_words(said)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_a_part_in_the_air_is_told(tmp_path):
    viewer = check.copy_of(check.ROOT / "viewer", tmp_path)
    body, start = viewer / "battle" / "culverin.js", "export function culverin(m, kit) {"
    text = body.read_text(encoding="utf-8")
    assert start in text
    body.write_text(text.replace(start, start + " kit.box(0.2, 0.2, 0.2, DARK, at(0, 0, 4));"), encoding="utf-8")
    accepted = json.loads(check.ACCEPTED.read_text(encoding="utf-8"))["culverin:standard"]
    new = check.new_touches(check.sweep(viewer, ["culverin:standard"])["culverin:standard"]["touches"], accepted)
    assert [(t["key"], t["box"][5]) for t in new] == [("LOOSE culverin.culverin", 4.1)]


@pytest.mark.skipif(browser.find() is None, reason="needs Chrome, Chromium or Edge")
@pytest.mark.skipif("CI" in os.environ, reason="a hosted machine draws without a graphics card")
def test_a_picture_is_taken_without_a_window(tmp_path):
    assert look.main([str(tmp_path / "out"), "mortar", "--at", "0,0,0.5"]) == 0
    assert (tmp_path / "out" / "mortar-at.png").read_bytes().startswith(b"\x89PNG")


def test_look_knows_the_machines_of_the_game():
    game = look.of_the_game({"light-small-37", "scout_car-open-20-runflat", "sloop"})
    assert sorted(game["machines"]) == ["light-small-37", "scout_car-open-20-runflat"]
    assert game["machines"]["scout_car-open-20-runflat"]["spec"]["hull_id"] == "scout_car"
    assert look.of_the_game({"sloop"}) == {}
