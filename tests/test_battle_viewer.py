"""The 3D battle viewer (battle contracts 9.2): the parts a browser is not needed for."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest

from battle_machines import Machines
from frontlines.battle import parts, physics, runner, sim
from frontlines.battle.arena import generate_arena
from frontlines.battle.coast import generate_coast
from frontlines.battle.commanders import ScriptedCommander
from frontlines.battle.model import Force

ROOT = Path(__file__).resolve().parent.parent
VIEWER = ROOT / "viewer"
SPECS = {"a": {"kind": "scripted", "strategy": "hunter"}, "b": {"kind": "scripted", "strategy": "steady"}}
NODE = shutil.which("node")
ELSEWHERE = re.compile(r"['\"`(]\s*(?:https?:|wss?:)?//[\w$]")


def fight(root, run_id, seed, specs, more=(), **settings) -> None:
    """A battle without squads: these checks look at machines, or make up squads of their own.
    ``more``: designs that both sides bring besides."""
    commanders = {side: Machines(spec["strategy"], *more) for side, spec in specs.items()}
    runner.play_battle(runner.create_battle(root, run_id, seed, specs, commanders, **settings), commanders)


@pytest.mark.skipif(NODE is None, reason="needs Node")
@pytest.mark.parametrize("seed, round_s, first", [(53, 30, "hunter"), (86, 7, "hunter"), (54, 30, "raider")])
def test_the_replay_matches_the_files(tmp_path, seed, round_s, first):
    """The raider brings cars. In seed 86 with 7 s a machine is lost between two looks and out of sight at the next: no wreck to the other side."""
    fight(tmp_path / "runs", "fight", seed, {**SPECS, "a": {"kind": "scripted", "strategy": first}},
                      round_s=round_s)
    module = tmp_path / "replay.mjs"        # Node takes .js for the older kind of module
    shutil.copy(VIEWER / "battle" / "replay.js", module)
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_replay_check.mjs"), str(module),
                           str(tmp_path / "runs" / "fight")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_a_tree_falls_when_the_first_machine_reaches_it(tmp_path):
    """However many rounds are loaded at once, and whichever machine is listed first."""
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    fight(tmp_path / "runs", "fight", 53, SPECS, round_s=5, rounds=6)
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_field_check.mjs"), str(tmp_path / "viewer"),
                           str(tmp_path / "runs" / "fight")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_marks_lie_on_a_car_and_its_wheels_on_the_ground(tmp_path):
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    scout = {"name": "Scout", "hull": "scout_car", "engine": "e200", "tracks": "tyres", "turret": "open", "gun": "20",
             "armour": {box: {"front": 15, "side": 10, "rear": 10} for box in ("hull", "turret")}}
    fight(tmp_path / "runs", "fight", 54, {**SPECS, "a": {"kind": "scripted", "strategy": "raider"}}, more=[scout],
          round_s=5, rounds=1)
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_machine_check.mjs"), str(tmp_path / "viewer"),
                           str(tmp_path / "runs" / "fight")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


def every_shape() -> dict:
    """Every hull, each turret and guns from the smallest to the largest, as the designs make them."""
    cat = parts.load_catalog()
    designs = [("light", "e100", "narrow", "small", "37", 20), ("light", "e200", "wide", "open", "20", 30),
               ("medium", "e200", "standard", "medium", "50", 50), ("medium", "e300", "wide", "medium", "75l", 95),
               ("medium", "e200", "standard", "open", "50", 40), ("heavy", "e500", "wide", "large", "88", 110),
               ("heavy", "e300", "standard", "medium", "75s", 20), ("scout_car", "e100", "tyres", "open", "20", 15),
               ("armoured_car", "e200", "runflat", "small", "37", 30)]
    wanted = [{"name": f"tank{i}", "hull": hull, "engine": engine, "tracks": tracks, "turret": turret, "gun": gun,
               "armour": {part: {"front": mm, "side": min(mm, 40), "rear": 10} for part in ("hull", "turret")}}
              for i, (hull, engine, tracks, turret, gun, mm) in enumerate(designs)]
    wanted += [{"name": f"mount{gun}", "hull": "mount", "gun": gun, "armour": {"turret": {"front": 20}}}
               for gun in ("20", "37", "50", "75s", "75l", "88")]
    specs = {}
    for design in wanted:
        spec, rejected = parts.make_spec(cat, design)
        assert spec, rejected
        specs[spec.name] = {key: value for key, value in asdict(spec).items() if key != "design"}
    return specs


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_marks_lie_on_tanks_and_field_guns(tmp_path):
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    specs = every_shape()
    (tmp_path / "specs.json").write_text(json.dumps(specs), encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_body_check.mjs"), str(tmp_path / "viewer"),
                           str(tmp_path / "specs.json")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_a_wreck_shows_what_happened_whichever_way_one_comes_to_it(tmp_path):
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp_path / "specs.json").write_text(json.dumps(every_shape()), encoding="utf-8")
    fight(tmp_path / "runs", "fight", 53, SPECS, round_s=30)
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_wreck_check.mjs"), str(tmp_path / "viewer"),
                           str(tmp_path / "specs.json"), str(tmp_path / "runs" / "fight")],
                          capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


def casemate(name, hull, gun, armour) -> dict:
    turret, engine = ("open_casemate", "e200") if hull == "tank_destroyer" else ("closed_casemate", "e300")
    return {"name": name, "hull": hull, "engine": engine, "tracks": "standard", "turret": turret, "gun": gun,
            "armour": {part: dict(zip(("front", "side", "rear"), armour)) for part in ("hull", "turret")}}


DESTROYER, ASSAULT = casemate("Lurker", "tank_destroyer", "75l", (25, 12, 10)), casemate("Assault", "assault_gun", "105s", (120, 50, 30))


class Casemates(ScriptedCommander):
    """``hunter``'s orders for two of each gun without a turret and one tank of its own."""

    def build(self, catalog, arena, side):
        made = super().build(parts.without_squads(catalog), arena, side)
        tank = made["designs"][0]
        return {"plan": "", "designs": [DESTROYER, ASSAULT, tank],
                "force": [{"design": d["name"], "at": "start"} for d in (DESTROYER, ASSAULT, DESTROYER, ASSAULT, tank)]}


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_the_guns_without_a_turret_are_drawn_from_their_drawings(tmp_path):
    """A tank destroyer and an assault gun in a battle: marks, looks, muzzle and crew, and a battle in which both blow up."""
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    cat, specs = parts.load_catalog(), {}
    for design in [DESTROYER, ASSAULT] + [{**DESTROYER, "name": "small gun", "gun": "50"}]:
        spec, rejected = parts.make_spec(cat, design)
        assert spec, rejected
        specs[spec.name] = {key: value for key, value in asdict(spec).items() if key != "design"}
    (tmp_path / "specs.json").write_text(json.dumps(specs), encoding="utf-8")
    commanders = {side: Casemates("hunter") for side in "ab"}
    scripted = {side: {"kind": "scripted", "strategy": "hunter"} for side in "ab"}
    run = runner.create_battle(tmp_path / "runs", "fight", 4, scripted, commanders, round_s=30, works=False)
    runner.play_battle(run, commanders)
    for check, args in (("battle_casemate_check.mjs", [tmp_path / "viewer", tmp_path / "specs.json", run]),
                        ("battle_panel_check.mjs", [tmp_path / "viewer", "casemates", run]),
                        ("battle_watch_check.mjs", [tmp_path / "viewer", run]),
                        ("battle_replay_check.mjs", [tmp_path / "viewer" / "battle" / "replay.js", run])):
        done = subprocess.run([NODE, str(ROOT / "tests" / check), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", timeout=240)
        assert done.returncode == 0, done.stderr[-3000:]
        assert done.stdout.startswith("ok")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_planes_and_the_guns_against_them_are_drawn_from_the_files(tmp_path):
    """Contracts 14: sizes as the engine has them, two battles forward and back, the guns in every state, news and words."""
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    cat, specs, muzzles = parts.load_catalog(planes=True), {}, {}
    plate = {"turret": "flak_mount", "gun": "37aa", "armour": {"turret": {"front": 10}}}
    for design in ({"name": "gun", "hull": "flak_gun", **plate}, {"name": "truck", "hull": "flak_truck", "engine": "e100", "tracks": "tyres", **plate}):
        spec, rejected = parts.make_spec(cat, design)
        assert spec, rejected
        specs[spec.name] = {key: value for key, value in asdict(spec).items() if key != "design"}
        world = sim.new_world(cat, generate_arena(1), {"a": Force("a", {spec.name: spec}, [{"id": "a1", "design": spec.name, "x": 100.0, "y": 100.0, "heading": 0.0}], []),
                                                       "b": Force("b", {}, [], [])}, 1)
        machine = world.machines["a1"]
        machine.pos, machine.rot, muzzles[spec.name] = [0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0], []
        for machine.turret, machine.gun in ((0.0, 0.2), (1.2, 0.8), (-2.5, 1.4)):
            muzzles[spec.name].append({"turret": machine.turret, "gun": machine.gun, "at": physics.muzzle(world, machine)[0]})
    (tmp_path / "specs.json").write_text(json.dumps({"kinds": cat["air"]["planes"], "guns": specs, "muzzles": muzzles}), encoding="utf-8")
    runs = []
    for a, b, seed in (("raider", "hunter", 3), ("hunter", "ambusher", 3)):
        given = {"a": {"kind": "scripted", "strategy": a}, "b": {"kind": "scripted", "strategy": b}}
        commanders = runner.make_commanders(given)
        runs.append(runner.create_battle(tmp_path / "runs", f"{a}-{b}", seed, given, commanders, planes=True))
        runner.play_battle(runs[-1], commanders)
    for check, args in (("battle_air_check.mjs", [tmp_path / "viewer", tmp_path / "specs.json", *runs]),
                        ("battle_panel_check.mjs", [tmp_path / "viewer", "planes", runs[0]]),
                        ("battle_watch_check.mjs", [tmp_path / "viewer", runs[0]]),
                        ("battle_replay_check.mjs", [tmp_path / "viewer" / "battle" / "replay.js", runs[0]])):
        done = subprocess.run([NODE, str(ROOT / "tests" / check), *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=240)
        assert done.returncode == 0, done.stderr[-3000:]
        assert done.stdout.startswith("ok"), done.stdout


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_boats_are_drawn_from_the_files(tmp_path):
    """Contracts 15: sizes and muzzles as the engine has them, battles with both boats forward and back, news and words."""
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    cat, designs = parts.load_catalog(sea=True), {}
    plate = {"hull": {"front": 20, "side": 20, "rear": 10}, "turret": {"front": 30, "side": 20, "rear": 20}}
    gunboat = {"hull": "armoured_gunboat", "turret": "medium", "gun": "75s", "armour": plate}
    for design in ({**gunboat, "name": "Two", "aft": {"turret": "small", "gun": "37"}}, {**gunboat, "name": "Flak", "aft": {"turret": "flak_mount", "gun": "37aa"}},
                   {**gunboat, "name": "One", "aft": None}, {"name": "Torpedoes", "hull": "torpedo_boat"}):
        spec, rejected = parts.make_boat(cat, design)
        assert spec, rejected
        world = sim.new_world(cat, generate_coast(1), {"a": Force("a", {spec.name: spec}, [{"id": "a1", "design": spec.name, "x": 100.0, "y": 100.0, "heading": 0.0}], []),
                                                       "b": Force("b", {}, [], [])}, 1)
        machine, aft, muzzles = world.machines["a1"], world.boats["a1"].aft, []
        machine.pos, machine.rot = [0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0]
        for gun, turns in ((machine, ((0.0, 0.0), (1.2, 0.2))), (aft, ((0.0, 0.0), (-1.2, 0.2)))):
            if gun is not None:
                for gun.turret, gun.gun in turns:
                    if gun is aft:
                        gun.pos, gun.rot = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]
                    muzzles.append({"aft": gun is aft, "turret": gun.turret, "gun": gun.gun, "at": physics.muzzle(world, gun)[0]})
        designs[spec.name] = {"spec": {key: value for key, value in asdict(spec).items() if key != "design"}, "muzzles": muzzles}
    (tmp_path / "specs.json").write_text(json.dumps({"hulls": {key: hull for key, hull in cat["hulls"].items() if "boat" in hull}, "designs": designs}), encoding="utf-8")
    runs = []
    for a, b, seed in (("raider", "combined", 5), ("hunter", "steady", 6), ("marine", "ambusher", 6), ("marine", "ambusher", 7)):       # men from two wrecks, and down the ramp
        given = {"a": {"kind": "scripted", "strategy": a}, "b": {"kind": "scripted", "strategy": b}}
        commanders = runner.make_commanders(given, field="coast")
        runs.append(runner.create_battle(tmp_path / "runs", f"{a}-{b}-{seed}", seed, given, commanders, field="coast"))
        runner.play_battle(runs[-1], commanders)
    for check, args in (("battle_boats_check.mjs", [tmp_path / "viewer", tmp_path / "specs.json", *runs]),
                        ("battle_panel_check.mjs", [tmp_path / "viewer", "boats", runs[3]]),
                        ("battle_replay_check.mjs", [tmp_path / "viewer" / "battle" / "replay.js", runs[0]])):
        done = subprocess.run([NODE, str(ROOT / "tests" / check), *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=240)
        assert done.returncode == 0, done.stderr[-3000:]
        assert done.stdout.startswith("ok"), done.stdout


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_squads_are_drawn_and_told_from_the_files(tmp_path):
    """Infantry (contracts 12.8, 12.10): the check gives a real battle made-up squads, as the contract's files have them."""
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    fight(tmp_path / "runs", "fight", 23, {"a": {"kind": "scripted", "strategy": "raider"}, "b": {"kind": "scripted", "strategy": "ambusher"}},
                      round_s=30)           # lasts 307 s: the check needs the made-up squads' whole story
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_squad_check.mjs"), str(tmp_path / "viewer"),
                           str(tmp_path / "runs" / "fight")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_men_stand_on_the_ground_in_every_pose_and_dress(tmp_path):
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_men_check.mjs"), str(tmp_path / "viewer")],
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr[-3000:]


def test_nothing_from_elsewhere_would_be_noticed():
    for bad in ("fetch('https://a.b/c')", "{ src: '//a.b/c' }", 'href="http://a.b"', "url(//a.b)", "`https://${host}`"):
        assert ELSEWHERE.search(bad), bad


def test_three_js_is_the_file_from_the_npm_package():
    """0.170.0, whose tarball matched the registry's sha512 when it was taken."""
    data = (VIEWER / "vendor" / "three.module.min.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7"
    assert "MIT" in (VIEWER / "vendor" / "three.LICENSE.txt").read_text(encoding="utf-8")


@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_the_vehicles_that_are_not_in_the_game_yet(tmp_path):
    shutil.copytree(VIEWER, tmp_path / "viewer")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    shapes = every_shape()
    (tmp_path / "guns.json").write_text(json.dumps({gun: shapes[f"mount{gun}"] for gun in ("50", "75l", "88")}), encoding="utf-8")
    done = subprocess.run([NODE, str(ROOT / "tests" / "battle_vehicle_check.mjs"), str(tmp_path / "viewer"), str(tmp_path / "guns.json")],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    assert done.stdout.startswith("ok")


def loads(text):
    """The modules beside it that a module names, however it loads them."""
    return set(re.findall(r"(?:from|import)\s*\(?\s*['\"`]\./([^'\"`]+)['\"`]", text))


def test_no_battle_loads_the_vehicles_that_are_not_in_the_game_yet():
    theirs = {"vehicles.js", "tractor.js", "towed.js",
              "hauler.js", "tankettes.js", "infantrygun.js", "infantrytank.js", "teams.js",
              "riveted.js", "landship.js", "cutter.js", "halftrack.js", "launch.js", "gunboat.js", "tug.js", "bombard.js", "culverin.js", "freighter.js", "sloop.js", "frigate.js", "barge.js", "skiff.js", "monitor.js",
              "hangar.js", "planes1.js", "planes2.js", "turrets2.js"}
    for path in (VIEWER / "battle").glob("*.js"):
        if path.name not in theirs:
            allowed = {"teams.js"} if path.name == "crews.js" else set()        # itself loaded only by a battle with teams
            assert not (theirs - allowed) & loads(path.read_text(encoding="utf-8")), path
    assert loads("import './a.js'; import x from \"./b.js\"; const c = await import(`./c.js`); export { d } from './d.js'") == {"a.js", "b.js", "c.js", "d.js"}


def test_every_font_a_theme_names_is_there_with_its_licence():
    css, fonts = (VIEWER / "themes.css").read_text(encoding="utf-8"), VIEWER / "vendor" / "fonts"
    named = set(re.findall(r'url\("vendor/fonts/([^"]+)"\)', css))
    assert named == {p.name for p in fonts.glob("*.woff2")}
    assert all((fonts / name).read_bytes()[:4] == b"wOF2" for name in named)
    families = set(re.findall(r'@font-face \{ font-family: "([^"]+)"', css))
    first = {f.strip('"') for f in re.findall(r'--(?:ui|head): ("[^"]+"|\w+)', css)}
    assert families == first
    for family in families:
        licence = fonts / f"OFL-{family.lower().replace(' ', '')}.txt"
        assert "SIL Open Font License, Version 1.1" in licence.read_text(encoding="utf-8")


def test_the_viewer_loads_nothing_from_elsewhere_and_writes_no_html():
    files = [p for p in VIEWER.rglob("*") if p.suffix in (".js", ".html", ".css") and "vendor" not in p.parts]
    assert any(p.parent.name == "battle" for p in files)
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not ELSEWHERE.search(text.replace("http://www.w3.org/2000/svg", "")), path
        assert not re.search(r"\.\s*(?:innerHTML|outerHTML|insertAdjacentHTML)|document\.write", text), path
        for name in re.findall(r"from '(\.[^']+)'", text):
            assert (path.parent / name).is_file(), f"{path}: {name}"
