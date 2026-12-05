"""The briefing with oil and steel (phase 4 stage B, docs/contracts.md 11.7).

The scene is ``test_economy_briefing``'s economy scene (``test_briefing``'s
six-region fog scene) with four deposits: r02 oil, r03 steel 2 (Ardenia's),
r04 steel and r05 oil (Valmark's). Ardenia has 5 oil and 7 steel, Valmark 83
and 97, numbers that appear nowhere else, so a leak would show.
"""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from frontlines.briefing import build_briefing
from frontlines.fog import update_beliefs
from frontlines.mapgen import generate_map
from frontlines.model import Settings, load_default_catalog, uses_resources
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state
from test_briefing import A, V, _record, _section
from test_economy_briefing import ECONOMY_EVENTS, _Quiet, eco_beliefs, eco_brief, eco_scene

# ---------------------------------------------------------------------------
# Without resources in play the texts are exactly what they were
# ---------------------------------------------------------------------------

# sha256 of static_text + "\0" + situation_text, taken before stage B changed
# briefing.py. "gen_{geography}_{economy}_{fog}_{memory}_{nation}": turn 1 of
# generate_map(7, 30, economy=True), with its deposits stripped for the
# economy games (a stage A map) and kept for the economy-off games (which
# ignore them). "eco": the stage A economy scene, with and without fog.
PRE_STAGE_B_HASHES = {
    "gen_False_False_False_False_ardenia":
        "2363c3a61041f3599338c5d8c3e9206c3d69c9b34e745395aacdad1e0a141845",
    "gen_False_False_False_False_valmark":
        "0455fe0f1a373edc62b0748928d121a6283ce79303253249befcd85cd0cb0025",
    "gen_False_False_False_True_ardenia":
        "1fb3fa19902b1766d99eea5cddd0cf2dc65737f278a383a7db7b5c9fd4d58270",
    "gen_False_False_False_True_valmark":
        "f3c5a4e104a95cf0d623d4f3724535f0329fd84fbea49cfd95bd83a86681555c",
    "gen_False_False_True_False_ardenia":
        "f825ed820eb409486c27784ed375b65bd6cb92db072814822b586f99c761eb5e",
    "gen_False_False_True_False_valmark":
        "17b0b885b2a3ecdfdead66663238770e409f408db84228722fea728d4678c9cd",
    "gen_False_False_True_True_ardenia":
        "6ba05d77b8a70fac2dbd9c7cc78e0b41f37edf92a1389a049fde7d901cbfb78c",
    "gen_False_False_True_True_valmark":
        "2e1a8775dc9fae780550e96aa672998d21be90e5c2cb6a09fdeab8da1f4cec2d",
    "gen_False_True_False_False_ardenia":
        "743eb2b6bbdbdf79302c192ff025a60ed75d76de4d0a033cea36e075df8fb28f",
    "gen_False_True_False_False_valmark":
        "0048e5aaab2ab2e1a1c56b18bf32e6b8088f3663370ad0e9edee6f431646a8dd",
    "gen_False_True_False_True_ardenia":
        "7a0c969d27ee2962b5b4ba0c31ab94608b1a07f51400802ee781ccd1d5c32c7c",
    "gen_False_True_False_True_valmark":
        "904d6e0cc643b476dcc5257534033913517bdceed1aaec421d01ba2ceb788bfb",
    "gen_False_True_True_False_ardenia":
        "1ac14f703d623834ab5f447ba7b2be917d4415b07e9c54371811a29f10664101",
    "gen_False_True_True_False_valmark":
        "6a97757ed3588c774f4dddcf72c9a711785cad46ee4fc0f3dfa54256bb23e264",
    "gen_False_True_True_True_ardenia":
        "5f56c1e46a324c4c04be0abc97d1c4cf3da05e3d1b7fcb5afec902e7ec33aa47",
    "gen_False_True_True_True_valmark":
        "f439c98245b77a5a6885c16ff770b4c12f972cb17fedea0d916d37bbe17fb981",
    "gen_True_False_False_False_ardenia":
        "db996e9e8d9e59bd80e23feab99938e0b67d79c467ad7f98e7cc4c816496343b",
    "gen_True_False_False_False_valmark":
        "1bfdd0ad235511ddef8717a33d5c68e872b83f291d8e6805b666e530be1a3d49",
    "gen_True_False_False_True_ardenia":
        "f5d9bdc46c1221416200f63d2aa9907bb2e102d771f4bc081b44f1062cff94ef",
    "gen_True_False_False_True_valmark":
        "d9810f0e8a6d4d15f45f321b3ee31909ec4af2b11313176f99052a6347aaad81",
    "gen_True_False_True_False_ardenia":
        "82de8238efd0c9dbe82b8c05c392b1d002942b76f11ee1e6ad6d6f6a62c00195",
    "gen_True_False_True_False_valmark":
        "91c14945f25a6d3bcf5eaf4d0e63278fc9e7041cf249b5f47a5280956055241d",
    "gen_True_False_True_True_ardenia":
        "c47b5db696267f1f8d54b924d81864fb1cb632d7c99a7d4011fa39ff0e44dc56",
    "gen_True_False_True_True_valmark":
        "08cf69bc780706a75b919d3adb801a2fa2967a63c650b7932234e8ab377e84d0",
    "gen_True_True_False_False_ardenia":
        "6454f4a8fc6872eee9c3a4fdd96924a703d3ede107bb85c6eb2db70826490a8d",
    "gen_True_True_False_False_valmark":
        "674305ebcf4f0d2a118898402870874cb0727b8b6ab198ba3be887c43d97dd11",
    "gen_True_True_False_True_ardenia":
        "56b5336531cc0e2eae086e1b35051ea89f55c1ed6ff157668dcffa71b384fb10",
    "gen_True_True_False_True_valmark":
        "fe611c1933b1e8901b65e1729ef994d809d0f9f5059dd194b0d05f5b02163693",
    "gen_True_True_True_False_ardenia":
        "b2e390ea215e40ef688d99d481cdb0f2e89d07839fadbb6f55ae5fd36e0ba03a",
    "gen_True_True_True_False_valmark":
        "c8a235c6644be70e97fb98ccd8fe67cafe9e60dbd3740a1a78a8d6c42b85ccab",
    "gen_True_True_True_True_ardenia":
        "46e55ea508749fa64669e74e3172a5d824c5034b37754e52da2b3aca0ec4fde5",
    "gen_True_True_True_True_valmark":
        "064d53510ac9e3f1b0e435c9fc780cd456722bc649cfeb31ec3904920bc5a0e0",
    "eco_ardenia_True":
        "10b4576019bb8afc3d47d4c58256838344d8cd9d9cd5b9c30fe8f0e623c9a406",
    "eco_events_ardenia_True":
        "49a1ed66b328b3b290218266ff5286505c552a305ca59028dcceff3905274de5",
    "eco_ardenia_False":
        "26c4b6bc01674c6543e16019cf84e915f8e90e2969e70315b7bec2dc9d94ea8b",
    "eco_events_ardenia_False":
        "ca72ab53b0f2267fc90e4d771dfa2dba2f9fa97a5bbd31dc6500828f6ed21765",
    "eco_valmark_True":
        "b2dc7fb8a95289c10216ba4679f1eda9c5b03c88c9ab3b0e92d36563ab65c4d0",
    "eco_events_valmark_True":
        "4fb795ede5d3f0ba96cc14e30962a50464a99c83d90dce9888c1eb749be58387",
    "eco_valmark_False":
        "7ff2c3140c1c21696dbd6cf0857ba96953643908cfe190b2cf19ea03f5763a97",
    "eco_events_valmark_False":
        "e3f7287bcda25846df6bc5fbdde594eedafdb03c39fbf3d46c212c6fcfd6a019",
}


def _digest(b) -> str:
    return hashlib.sha256((b.static_text() + "\x00" + b.situation_text()).encode()).hexdigest()


def _strip(game_map):
    game_map = copy.deepcopy(game_map)
    for region in game_map.regions.values():
        region.resources.pop("oil", None)
        region.resources.pop("steel", None)
    return game_map


def test_stage_a_and_economy_off_texts_are_byte_identical_to_before():
    found = {}
    catalog = load_default_catalog()
    for geography in (False, True):
        for economy in (False, True):
            raw = generate_map(7, 30, economy=True, geography=geography)
            game_map = _strip(raw) if economy else raw
            for fog in (False, True):
                for memory in (False, True):
                    settings = Settings(seed=7, fog=fog, memory=memory, economy=economy)
                    assert not uses_resources(game_map, settings)
                    state = initial_state(game_map, catalog, settings)
                    beliefs = (update_beliefs(None, state, game_map, catalog, settings, [])
                               if fog else None)
                    for nation in [n.id for n in game_map.nations]:
                        key = f"gen_{geography}_{economy}_{fog}_{memory}_{nation}"
                        found[key] = _digest(build_briefing(
                            state, game_map, catalog, settings, nation, None, beliefs=beliefs))
    for nation in (A, V):
        for fog in (True, False):
            found[f"eco_{nation}_{fog}"] = _digest(eco_brief(nation, fog=fog))
            found[f"eco_events_{nation}_{fog}"] = _digest(
                eco_brief(nation, fog=fog, record=_record(ECONOMY_EVENTS)))
    assert found == PRE_STAGE_B_HASHES


def test_without_resources_the_dicts_have_no_stage_b_values():
    b = eco_brief()
    assert "resources" not in b.static
    assert all("oil" not in info for info in b.static["unit_types"].values())
    assert all("oil" not in info for info in b.static["buildings"].values())
    assert all("oil" not in info for info in b.static["regions"].values())
    for info in b.situation["nations"].values():
        assert (info["oil"], info["steel"], info["oil_income"], info["steel_income"]) == \
            (None,) * 4
    # Economy off, deposits or not: the four keys are absent.
    game_map = generate_map(7, 30, economy=True)
    catalog = load_default_catalog()
    settings = Settings(seed=7, fog=True)
    state = initial_state(game_map, catalog, settings)
    off = build_briefing(state, game_map, catalog, settings, game_map.nations[0].id, None)
    assert "resources" not in off.static
    assert all("oil" not in info for info in off.static["regions"].values())
    assert all("oil" not in info and "oil_income" not in info
               for info in off.situation["nations"].values())


# ---------------------------------------------------------------------------
# The resources scene
# ---------------------------------------------------------------------------

DEPOSITS = {"r02": {"oil": 1}, "r03": {"steel": 2}, "r04": {"steel": 1}, "r05": {"oil": 1}}


def res_scene(fog=True):
    game_map, catalog, settings, state = eco_scene(fog)
    game_map = copy.deepcopy(game_map)
    for rid, deposit in DEPOSITS.items():
        game_map.regions[rid].resources.update(deposit)
    game_map.validate()
    for nid, oil, steel in ((A, 5, 7), (V, 83, 97)):
        nation = state.nations[nid]
        # The incomes in the state are last turn's; the briefing counts the
        # deposits held now, as it does for men.
        nation.oil, nation.steel, nation.oil_income, nation.steel_income = oil, steel, 0, 0
    assert uses_resources(game_map, settings)
    return game_map, catalog, settings, state


def res_brief(nation=A, fog=True, record="default", beliefs="default", scene=None):
    game_map, catalog, settings, state = scene or res_scene(fog)
    record = _record() if record == "default" else record
    beliefs = (eco_beliefs() if fog else None) if beliefs == "default" else beliefs
    return build_briefing(state, game_map, catalog, settings, nation, record, beliefs=beliefs)


def test_static_dict_with_resources():
    static = res_brief().static
    assert list(static)[-4:] == ["memory", "economy", "buildings", "resources"]
    assert static["resources"] is True
    assert {t: (info["oil"], info["steel"]) for t, info in static["unit_types"].items()} == {
        "infantry": (0, 0), "cavalry": (0, 0), "artillery": (0, 1), "tank": (2, 2)}
    assert {k: (info["oil"], info["steel"]) for k, info in static["buildings"].items()} == {
        "rail": (0, 0), "fort": (0, 0), "factory": (0, 2)}
    assert {rid: (info["oil"], info["steel"]) for rid, info in static["regions"].items()} == {
        "r01": (0, 0), "r02": (1, 0), "r03": (0, 2), "r04": (0, 1), "r05": (1, 0),
        "r06": (0, 0)}
    json.dumps(static, allow_nan=False)


def test_static_text_with_resources():
    text = res_brief().static_text()
    units = _section(text, "UNIT TYPES").splitlines()
    assert units[1].split()[:4] == ["type", "cost", "men", "oil/steel"]
    rows = {line.split()[0]: line.split()[:4] for line in units[2:]}
    assert rows == {"infantry": ["infantry", "10", "10", "-"],
                    "cavalry": ["cavalry", "12", "8", "-"],
                    "artillery": ["artillery", "18", "6", "0/1"],
                    "tank": ["tank", "30", "6", "2/2"]}
    table = _section(text, "BUILDINGS").splitlines()
    assert table[1].split()[:4] == ["building", "cost", "oil/steel", "turns"]
    assert table[2].split() == ["rail", "10", "-", "1", "1", "rail", "kept"]
    assert table[4].split()[:4] == ["factory", "40", "0/2", "4"]
    assert "\nr01 R01: plains, prod 2, cap 4, city, YOUR CAPITAL; borders r02 r03\n" in text
    assert "\nr02 R02: plains, prod 2, cap 4; borders r01 r04; oil\n" in text
    assert "\nr03 R03: plains, prod 2, cap 4; borders r01 r05; steel 2\n" in text
    assert "\nr04 R04: plains, prod 2, cap 4, city; borders r02 r06; steel\n" in text
    assert ("\n- Deposits: a MAP line ending in oil or steel yields 1 of it a turn (or the "
            "number given) to its holder.\n") in text
    assert "The full cost (points, men, oil, steel) is paid" in text


def test_static_text_with_resources_is_the_same_whatever_the_situation():
    game_map, catalog, settings, state = res_scene()
    first = res_brief(scene=(game_map, catalog, settings, state)).static_text()
    other = state.copy()
    other.turn, other.buildings, other.construction_queue = 9, {}, []
    other.nations[A].oil, other.nations[A].steel = 0, 40
    other.owners["r04"] = A
    second = build_briefing(other, game_map, catalog, settings, A, None)
    assert second.static_text() == first


def test_situation_dict_with_resources_under_fog():
    nations = res_brief().situation["nations"]
    assert {k: nations[A][k] for k in ("oil", "steel", "oil_income", "steel_income")} == {
        "oil": 5, "steel": 7, "oil_income": 1, "steel_income": 2}
    # The enemy's stockpiles are hidden; its income is public.
    assert {k: nations[V][k] for k in ("oil", "steel", "oil_income", "steel_income")} == {
        "oil": None, "steel": None, "oil_income": 1, "steel_income": 1}
    assert list(nations[A])[-4:] == ["oil", "steel", "oil_income", "steel_income"]


def test_situation_dict_with_resources_and_no_fog():
    nations = res_brief(fog=False).situation["nations"]
    assert (nations[V]["oil"], nations[V]["steel"]) == (83, 97)
    theirs = res_brief(V, fog=False).situation["nations"]
    assert (theirs[A]["oil"], theirs[A]["steel"], theirs[V]["oil"]) == (5, 7, 83)


def test_income_follows_ownership():
    game_map, catalog, settings, state = res_scene()
    state.owners["r04"] = A           # Ardenia took Valmark's steel
    nations = res_brief(scene=(game_map, catalog, settings, state)).situation["nations"]
    assert (nations[A]["steel_income"], nations[V]["steel_income"]) == (3, 0)


def test_situation_text_with_resources():
    text = res_brief().situation_text()
    assert _section(text, "NATIONS").splitlines()[-1] == (
        "ECONOMY: Points 30 (+8). Men 52 (+5). Oil 5 (+1). Steel 7 (+2). "
        "Enemy men unknown (+6), oil +1, steel +1.")
    for leak in ("83", "97"):
        assert leak not in text
    plain = res_brief(fog=False).situation_text()
    assert _section(plain, "NATIONS").splitlines()[-1] == (
        "ECONOMY: Points 30 (+8). Men 52 (+5). Oil 5 (+1). Steel 7 (+2). "
        "Enemy men 71 (+6), oil 83 (+1), steel 97 (+1).")


def test_turn_one_of_a_generated_resources_game():
    catalog = load_default_catalog()
    game_map = generate_map(42, 30, economy=True, geography=True)
    settings = Settings(seed=42, fog=True, memory=True, economy=True)
    state = initial_state(game_map, catalog, settings)
    beliefs = update_beliefs(None, state, game_map, catalog, settings, [])
    nation = game_map.nations[0].id
    b = build_briefing(state, game_map, catalog, settings, nation, None, beliefs=beliefs)
    # 3 deposits of each kind per nation on a 30-region map (contracts 11.1).
    marked = [line for line in _section(b.static_text(), "MAP").splitlines()
              if line.endswith("; oil") or line.endswith("; steel")]
    assert len(marked) == 12
    own = b.situation["nations"][nation]
    assert (own["oil"], own["steel"], own["oil_income"], own["steel_income"]) == (4, 4, 3, 3)
    assert "Oil 4 (+3). Steel 4 (+3)." in b.situation_text()


@pytest.mark.parametrize("fog", [True, False])
def test_a_resources_run_briefs_cleanly_through_the_runner(tmp_path, fog):
    """Plumbing: every briefing of a short game on a map with deposits says
    resources are in play, is plain JSON, and its static text never changes."""
    game_map = generate_map(5, 10, economy=True)
    ids = [nation.id for nation in game_map.nations]
    settings = Settings(seed=5, max_turns=3, fog=fog, memory=True, economy=True)
    specs = {nation: {"kind": "scripted", "strategy": "turtle"} for nation in ids}
    factory = {"building": "factory", "region": game_map.nations[0].capital}
    leaders = {ids[0]: _Quiet([factory] * 3), ids[1]: _Quiet()}
    run_dir = create_run(tmp_path, "res", game_map, load_default_catalog(), settings, specs)
    assert run_game(run_dir, leaders)["latest_turn"] == 3
    for nation in ids:
        briefings = leaders[nation].briefings
        assert len({b.static_text() for b in briefings}) == 1
        for b in briefings:
            assert b.static["resources"] is True
            json.dumps(b.situation, allow_nan=False)
            assert b.situation["nations"][nation]["oil"] is not None
            b.situation_text()
    # The factory was accepted once the points allowed, and paid 2 steel.
    started = [event for turn in (1, 2, 3) for event in run_dir.read_turn(turn)["record"]["events"]
               if event["type"] == "construction_started"]
    assert [(e["building"], e["oil"], e["steel"]) for e in started] == [("factory", 0, 2)]
