"""Phase 7 stage B's playtest tooling (contracts 19.12 points 7 and 8, 19.13's
B6): the ``des`` metrics and the DES rows (``tools/command/metrics.py``,
``tools/command/table.py``), the design sections ``play.py --tokens`` measures
(``tools/command/common.py``), the ``designs`` patch of the arms
(``tools/command/det.py``), and the two fuzzes (``tools/endings/fuzz_designs.py``,
``tools/endings/fuzz_fog.py``). The tools are loaded by path: nothing in the
game imports them. The fuzzes patch the scripted planner, so their games run
in a process of their own (``--quick``)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from frontlines import designs as D
from frontlines.briefing import build_briefing
from frontlines.fog import update_beliefs
from frontlines.mapgen import generate_map
from frontlines.model import Design, Settings, load_default_catalog
from frontlines.setup import initial_state

TOOLS = Path(__file__).resolve().parents[1] / "tools"
ROOT = TOOLS.parent


def load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(TOOLS / "command"))
common = load("common", TOOLS / "command" / "common.py")
metrics = load("command_metrics", TOOLS / "command" / "metrics.py")
table = load("command_table", TOOLS / "command" / "table.py")
det = load("command_det", TOOLS / "command" / "det.py")
fuzz = load("endings_fuzz_designs", TOOLS / "endings" / "fuzz_designs.py")
fog_fuzz = load("endings_fuzz_fog", TOOLS / "endings" / "fuzz_fog.py")


# -- the arms: earlier reproductions keep --no-designs -------------------------------------------

def test_every_arm_without_designs_resumes_with_no_designs():
    for arm in ("command", "paid", "nocommand", "command+noadviser", "command+collapse+peace"):
        assert "--no-designs" in det.arm_flags(arm), arm
    assert "--no-designs" not in det.arm_flags("command+collapse+peace+designs")
    assert det.arm_flags("command+collapse+peace") == ["--no-designs"]
    assert det.arm_flags("command+designs") == ["--no-collapse", "--no-peace"]


# -- play.py --tokens' design sections -----------------------------------------------------------

def design(name, base="tank", attack=12, defense=1, cost=30):
    return Design(name=name, base=base, attack=attack, defense=defense, speed=2, max_strength=12,
                  cost=cost, turn=1)


def test_design_sections_on_a_briefing():
    seed = 42
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    catalog = load_default_catalog()
    st = Settings(seed=seed, fog=False, economy=True, supply=True, tech=True, navy=True, designs=True)
    a, b = sorted(n.id for n in gm.nations)
    state = initial_state(gm, catalog, st)
    state.turn = 3
    state.nations[a].designs = {f"{a}_d1": design("Assault tank")}
    state.nations[b].designs = {f"{b}_d1": design("Wall tank", attack=1, defense=7)}
    beliefs = update_beliefs(None, state, gm, catalog.for_settings(st), st, [])
    text = build_briefing(state, gm, catalog, st, a, None, beliefs=beliefs).situation_text()
    lines = text.split("\n")
    start = next(i for i, x in enumerate(lines) if x.startswith("YOUR DESIGNS ("))
    second = next(i for i, x in enumerate(lines) if x.startswith("ENEMY DESIGNS ("))
    both = "\n".join(lines[start:lines.index("", second) + 1]) + "\n"
    assert common.design_chars(text) == len(both)
    state.nations[a].designs = state.nations[b].designs = {}
    plain = build_briefing(state, gm, catalog, st, a, None, beliefs=beliefs).situation_text()
    assert common.design_chars(plain) == 0


def test_design_chars_counts_a_generals_section():
    text = "YOUR UNITS\nu1\n\nDESIGNS (id name (base) attack defense speed max; the rest as the base)\nx_d1 A (tank) 1 1 1 6\n\nENEMY UNITS\n"
    assert common.design_chars(text) == len("DESIGNS (id name (base) attack defense speed max; the rest as the base)\nx_d1 A (tank) 1 1 1 6\n\n")


# -- the des metrics and the DES rows ------------------------------------------------------------

def tf(turn, units, events=(), designs=None, beliefs=None):
    nations = {n: ({"designs": designs.get(n, {})} if designs is not None else {}) for n in ("a", "b")}
    return {"turn": turn, "state": {"nations": nations, "units": units}, "record": {"events": list(events)},
            "beliefs": beliefs or {}}


def unit(uid, nation, type_, strength=10.0):
    return {"id": uid, "nation": nation, "type": type_, "strength": strength}


def test_design_metrics():
    gm = SimpleNamespace(nations=[SimpleNamespace(id="a"), SimpleNamespace(id="b")])
    cat = SimpleNamespace(ships={"destroyer": None})
    specs = {"a": "aggressor", "b": "turtle"}
    da = {"a_d1": {"name": "X", "base": "tank", "attack": 12, "defense": 1, "speed": 2, "max_strength": 12,
                   "cost": 30, "turn": 1, "retired": None}}
    turns = [
        tf(0, [unit("u1", "a", "tank"), unit("u2", "b", "infantry")], designs={}),
        tf(1, [unit("u1", "a", "tank"), unit("u2", "b", "infantry")],
           [{"type": "design_made", "nation": "a", "design": "a_d1"},
            {"type": "build_started", "nation": "a", "unit_type": "tank"},
            {"type": "build_started", "nation": "b", "unit_type": "destroyer"}], designs={"a": da}),
        tf(2, [unit("u1", "a", "tank"), unit("u2", "b", "infantry"), unit("u3", "a", "a_d1", 12.0)],
           [{"type": "build_started", "nation": "a", "unit_type": "a_d1"},
            {"type": "unit_built", "nation": "a", "unit": "u3", "unit_type": "a_d1"}], designs={"a": da},
           beliefs={"b": {"enemy_units": [{"id": "u3", "type": "a_d1", "seen_turn": 1}]}}),
        tf(3, [unit("u1", "a", "tank"), unit("u2", "b", "infantry", 4.0)],
           [{"type": "battle", "attacker_units": ["u3"], "defender_units": ["u2"], "result": "defender_won"},
            {"type": "unit_destroyed", "nation": "a", "unit": "u3"},
            {"type": "design_retired", "nation": "a", "design": "a_d1"}], designs={"a": da},
           beliefs={"b": {"enemy_units": [{"id": "u3", "type": "a_d1", "seen_turn": 3}]}}),
    ]
    d = metrics.designs(gm, cat, turns, specs)
    assert d["on"]
    assert d["made"] == {"aggressor": 1, "balanced": 0, "turtle": 0} and d["made_turn"] == [["A", 1]]
    assert d["retired"]["aggressor"] == 1
    assert d["land_builds"]["aggressor"] == 2 and d["design_builds"]["aggressor"] == 1
    assert d["land_builds"]["turtle"] == 0 and d["units_built"]["aggressor"] == 1
    assert d["strength"]["aggressor"] == [12.0, 42.0]
    assert d["battles"] == 1 and d["battles_won"] == 0 and d["destroyed"]["aggressor"] == 1
    # Seen on turn 3: on turn 2 the belief's seen_turn (1) is not the turn's.
    assert d["seen"] == [["A", "a_d1", 1, 3]]
    off = metrics.designs(gm, cat, [tf(0, []), tf(1, [])], specs)
    assert not off["on"] and off["seen"] == [] and off["made"]["aggressor"] == 0
    G = [{"des": d, "type": "era_end"}, {"des": off}]
    r = table.design_rows(G)
    assert r["land builds that are designs"] == "1 of 2 (50.0%)"
    assert r["designs seen by the enemy / made"] == "1 / 1"
    assert r["  first seen, turn min / median; turns after made, median / max"] == "3 / 3; 2 / 2"
    assert table.design_rows([{"des": off}]) == {} and table.design_rows([{}]) == {}


# -- the design fuzz's own formulas against designs.py --------------------------------------------

def test_fuzz_formulas_agree_with_designs():
    world = fuzz.World()
    cat, R = world.plain, world.R
    assert fuzz.bases(cat) == sorted(t for t in cat.units if D.can_be_base(cat, t))
    for base_id in fuzz.bases(cat):
        base = cat.units[base_id]
        bp = D.base_points2(base, cat)
        for level in range(4):
            st = world.state(base_id, level)
            assert fuzz.cap_of(base, level, R) == D.cap2(cat, st.nations[world.a].tech, base)
            for a, d, s, m in fuzz.legal(base, level, R)[::97]:
                x2 = D.points2(a, d, s, m, R["speed"])
                assert fuzz.price(base, x2, R) == D.design_cost(base, x2, bp)
    # 19.4's example sizes: tank at armor 0 allows 23 points, stat caps 12, 7 and 18.
    tank = cat.units["tank"]
    assert fuzz.box(tank, R) == (12, 7, 18, 6) and fuzz.cap_of(tank, 0, R) == 46


def test_fuzz_finds_a_leak():
    d = {"name": "Assault tank Qzar", "base": "tank", "attack": 12, "defense": 1, "speed": 2,
         "max_strength": 12}
    clean = fog_fuzz.leaks("v", [("t", "ardenia_d1 seen at r3")], [("s", {"units": [{"type": "ardenia_d1"}]})],
                           {"ardenia_d1": d})
    assert clean == []
    found = fog_fuzz.leaks("v", [("t", "ardenia_d1 Assault tank Qzar (tank) 12 1 2 12")],
                           [("s", {"designs": {"enemy": [{"id": "ardenia_d1", "attack": 12}]}})],
                           {"ardenia_d1": d})
    assert {how for _, how in found} == {"name in t", "stats line in t", "entry in s"}


def run(script, *args):
    return subprocess.run([sys.executable, str(TOOLS / "endings" / script), *args], cwd=ROOT,
                          capture_output=True, text=True, timeout=600)


@pytest.mark.parametrize("script", ["fuzz_designs.py", "fuzz_fog.py"])
def test_the_fuzzes_pass_quick(script):
    r = run(script, "--quick", "--procs=2")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert "passed" in r.stdout and "FAIL" not in r.stdout


def test_the_fog_fuzz_fails_on_a_planted_leak():
    r = run("fuzz_fog.py", "--quick", "--procs=2", "--plant", "--turns=8")
    assert r.returncode == 1 and "fog fuzz: FAILED" in r.stdout
