"""Scripted leaders with memory: the recon log (docs/contracts.md 8.10)."""

import copy
from pathlib import Path

import pytest

from frontlines.briefing import build_briefing
from frontlines.fog import recon_coverage
from frontlines.leaders.base import make_leader
from frontlines.leaders.scripted import (
    RECON_LOG,
    STRATEGIES,
    STYLES,
    ScriptedLeader,
    _Planner,
    empty_recon_targets,
    parse_recon_line,
)
from frontlines.mapgen import generate_map
from frontlines.model import GameState, NationState, Settings, load_default_catalog, rng_for
from frontlines.orders import validate_orders
from frontlines.runner import create_run, run_game
from frontlines.storage import RunDir

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "sample_run"
ARDENIA_REGIONS = ("r01", "r02", "r05", "r06", "r09", "r10")


@pytest.fixture(scope="module")
def game_map():
    return RunDir(FIXTURE).load_map()


def capped_state(game_map, points=20, turn=5):
    """Ardenia at a unit cap of 4 with points to spare, so it flies one
    mission (as in test_scripted.py). The briefing is for turn ``turn + 1``."""
    catalog = load_default_catalog()
    state = GameState(
        turn=turn, date="1918-06", status="running", outcome=None,
        nations={n.id: NationState(points, 0) for n in game_map.nations},
        owners={rid: r.owner for rid, r in game_map.regions.items()},
        units={}, build_queue=[], next_unit_seq=1)
    for nation, region in (("ardenia", "r05"), ("ardenia", "r06"), ("ardenia", "r02"),
                           ("ardenia", "r10"), ("valmark", "r07"), ("valmark", "r08")):
        state.new_unit(nation, "infantry", region, catalog)
    return state


def briefing_for(state, game_map, log=None, visible=ARDENIA_REGIONS, record=None,
                 memory=True, fog=True, docs=None, nation="ardenia"):
    """A briefing with the given recon log in the nation's workspace. With
    ``visible`` given, the beliefs are set by hand (nothing remembered)."""
    settings = Settings(seed=1, fog=fog, unit_cap=4, memory=memory)
    beliefs = None
    if visible is not None:
        beliefs = {nation: {"visible": sorted(visible), "recon": [], "enemy_units": []}}
    workspace = dict(docs or {})
    if log is not None:
        workspace[RECON_LOG] = {"text": log, "written_turn": 1}
    return settings, build_briefing(state, game_map, load_default_catalog(), settings, nation,
                                    record, beliefs=beliefs, workspaces={nation: workspace})


def take(strategy, briefing, seed=1, nation="ardenia"):
    return ScriptedLeader(strategy, nation, seed).take_turn(briefing, 30.0)


def recon_of(result):
    return [item["region"] for item in result.orders["recon"]]


def mission_record(region, nation="ardenia"):
    return {"events": [{"type": "recon", "nation": nation, "region": region, "cost": 8}]}


# ---------------------------------------------------------------------------
# Writing the log
# ---------------------------------------------------------------------------

def test_the_line_is_written_the_turn_after_the_mission(game_map):
    state = capped_state(game_map, turn=5)
    catalog = load_default_catalog()
    covered = recon_coverage(game_map, catalog, ["r07"])
    seen = [u.id for u in state.units.values() if u.nation == "valmark" and u.region in covered]
    assert len(seen) == 2
    # Turn 6's briefing carries the report of the mission flown on turn 5.
    _, briefing = briefing_for(state, game_map, visible=None, record=mission_record("r07"))
    assert briefing.turn == 6
    assert [(r["target"], r["units"]) for r in briefing.situation["recon_report"]] == \
        [("r07", seen)]
    result = take("aggressor", briefing)
    assert result.documents == {RECON_LOG: "T5 r07: 2 enemy units"}
    # With an older log, the new line goes at the end.
    _, briefing = briefing_for(state, game_map, log="T1 r08: 1 enemy units", visible=None,
                               record=mission_record("r07"))
    assert take("aggressor", briefing).documents == \
        {RECON_LOG: "T1 r08: 1 enemy units\nT5 r07: 2 enemy units"}


def test_no_report_means_no_change(game_map):
    state = capped_state(game_map)
    _, briefing = briefing_for(state, game_map)              # no log, no report
    result = take("aggressor", briefing)
    assert recon_of(result) == ["r07"]                       # the mission is flown ...
    assert result.documents is None                          # ... and logged next turn
    _, briefing = briefing_for(state, game_map, log="T2 r08: 1 enemy units")
    assert take("aggressor", briefing).documents is None


def test_an_empty_finding_is_logged_as_zero(game_map):
    state = capped_state(game_map)
    for unit in list(state.units.values()):
        if unit.nation == "valmark":
            unit.region = "r12"          # Valmark's capital region; r07 and around are empty
    _, briefing = briefing_for(state, game_map, visible=None, record=mission_record("r07"))
    assert briefing.situation["recon_report"][0]["units"] == []
    assert take("turtle", briefing).documents == {RECON_LOG: "T5 r07: 0 enemy units"}


def test_other_documents_are_kept_in_the_returned_set(game_map):
    state = capped_state(game_map)
    docs = {"notes": {"text": "hand written", "written_turn": 2}}
    _, briefing = briefing_for(state, game_map, visible=None, record=mission_record("r07"),
                               docs=docs)
    assert take("balanced", briefing).documents == \
        {"notes": "hand written", RECON_LOG: "T5 r07: 2 enemy units"}


def test_the_log_is_trimmed_to_doc_max_chars(game_map):
    state = capped_state(game_map, turn=9)
    old = "\n".join(f"T{t} r0{t}: 1 enemy units" for t in range(1, 6))
    _, briefing = briefing_for(state, game_map, log=old, visible=None,
                               record=mission_record("r07"))
    line = "T9 r07: 2 enemy units"
    briefing.static["doc_max_chars"] = 3 * len(line) + 2         # room for three lines
    text = take("aggressor", briefing).documents[RECON_LOG]
    assert text == "T4 r04: 1 enemy units\nT5 r05: 1 enemy units\n" + line
    assert len(text) <= briefing.static["doc_max_chars"]
    # The real limit holds a long game's log: a full log stays at the limit.
    _, briefing = briefing_for(state, game_map, visible=None, record=mission_record("r07"),
                               log="\n".join(f"T{t % 9} r{t:02d}: 3 enemy units"
                                             for t in range(10, 100)))
    limit = briefing.static["doc_max_chars"]
    text = take("aggressor", briefing).documents[RECON_LOG]
    assert len(text) <= limit and text.endswith("\n" + line)
    assert len(text) + len("T0 r10: 3 enemy units\n") > limit


# ---------------------------------------------------------------------------
# Skipping a target found empty
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", ["aggressor", "balanced"])
def test_a_target_found_empty_in_the_last_4_turns_is_skipped(game_map, strategy):
    # The route from r05 to r08 is r06, r07, r08; r07 is the first unseen region.
    state = capped_state(game_map, turn=5)       # the briefing is for turn 6
    for log, expected in (
            (None, ["r07"]),
            ("", ["r07"]),
            ("T2 r07: 0 enemy units", ["r08"]),           # 2 >= 6 - 4: skipped
            ("T5 r07: 0 enemy units", ["r08"]),
            ("T1 r07: 0 enemy units", ["r07"]),           # too old to trust
            ("T2 r07: 0 enemy units\nT3 r08: 0 enemy units", []),   # nothing left
            ("T2 r08: 0 enemy units", ["r07"])):
        settings, briefing = briefing_for(state, game_map, log=log)
        result = take(strategy, briefing)
        assert recon_of(result) == expected, log
        valid, rejections = validate_orders(state, game_map, load_default_catalog(), settings,
                                            "ardenia", result.orders)
        assert rejections == [] and valid.recon == expected


def test_the_turtle_falls_through_to_its_next_candidate(game_map):
    # Turtle candidates at one step from its border: r03, r07, r11, by id.
    state = capped_state(game_map, turn=5)
    for log, expected in ((None, ["r03"]),
                          ("T4 r03: 0 enemy units", ["r07"]),
                          ("T4 r03: 0 enemy units\nT3 r07: 0 enemy units", ["r11"])):
        _, briefing = briefing_for(state, game_map, log=log)
        assert recon_of(take("turtle", briefing)) == expected, log


def test_a_finding_with_enemy_units_is_not_skipped(game_map):
    state = capped_state(game_map, turn=5)
    for log, expected in (("T4 r07: 3 enemy units", ["r07"]),
                          ("T3 r07: 1 enemy unit", ["r07"]),
                          ("T2 r07: 0 enemy units\nT4 r07: 3 enemy units", ["r07"]),
                          ("T2 r07: 3 enemy units\nT4 r07: 0 enemy units", ["r08"])):
        _, briefing = briefing_for(state, game_map, log=log)
        assert recon_of(take("aggressor", briefing)) == expected, log


def test_a_malformed_or_foreign_log_is_read_tolerantly(game_map):
    state = capped_state(game_map, turn=5)
    foreign = ("Recon notes, kept by hand\n"
               "T3 r07 0 enemy units\n"          # no colon: not a log line
               "T3 Halden: 0 enemy units\n"      # a name, not a region id
               "T99 r07: 0 enemy units\n"        # a turn not played yet
               "t4 r07: 0 enemy units\n"
               "\n"
               "T4 r07: zero enemy units\n")
    _, briefing = briefing_for(state, game_map, log=foreign)
    result = take("aggressor", briefing)
    assert recon_of(result) == ["r07"]           # nothing in it could be read as empty
    assert result.documents is None              # and nothing is rewritten
    # A parsable line among foreign ones counts, and the foreign lines are kept.
    _, briefing = briefing_for(state, game_map, log=foreign + "  T3 r07: 0 enemy units  ",
                               visible=None, record=mission_record("r06"))
    result = take("aggressor", briefing)
    assert "r07" not in recon_of(result)
    assert result.documents[RECON_LOG] == foreign + "  T3 r07: 0 enemy units  \n" \
        "T5 r06: 1 enemy units"
    # A workspace entry that is not a document is treated as no log at all.
    _, briefing = briefing_for(state, game_map)
    briefing.documents = {RECON_LOG: "not an entry", "x": None}
    result = take("aggressor", briefing)
    assert recon_of(result) == ["r07"] and result.documents is None


def test_parse_and_empty_targets():
    assert parse_recon_line("T12 r07: 0 enemy units") == (12, "r07", 0)
    assert parse_recon_line(" T3 r101: 1 enemy unit ") == (3, "r101", 1)
    for line in ("", "T r07: 0 enemy units", "T3 r07: -1 enemy units", "T3 r07: 0 units",
                 "T3 r07: 0 enemy units, all quiet", "T3 x07: 0 enemy units"):
        assert parse_recon_line(line) is None, line
    log = "T6 r01: 0 enemy units\nT5 r02: 0 enemy units\nT10 r03: 0 enemy units\n" \
          "T9 r04: 2 enemy units\nT7 r05: 0 enemy units\nT8 r05: 1 enemy units"
    assert empty_recon_targets(log, 10) == {"r01"}
    assert empty_recon_targets(log, 11) == {"r03"}
    assert empty_recon_targets("", 10) == frozenset()


def test_the_log_is_not_written_when_it_would_exceed_doc_max_count(game_map):
    state = capped_state(game_map)
    docs = {f"note {i}": {"text": "x", "written_turn": 1} for i in range(8)}
    _, briefing = briefing_for(state, game_map, visible=None, record=mission_record("r07"),
                               docs=docs)
    assert briefing.static["doc_max_count"] == 8
    assert take("aggressor", briefing).documents is None


# ---------------------------------------------------------------------------
# Memory off, fog off, determinism
# ---------------------------------------------------------------------------

def plain_orders(briefing, strategy, seed=1, nation="ardenia"):
    """The planner's orders with no recon log at all (phase 2's play)."""
    rng = rng_for(seed, briefing.turn, f"leader:{nation}")
    talk = rng_for(seed, briefing.turn, f"leader:{nation}:talk") \
        if briefing.situation.get("fog") else None
    return _Planner(briefing, STYLES[strategy], strategy, rng, talk).plan()


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_memory_off_plays_as_before_and_writes_nothing(game_map, strategy):
    state = capped_state(game_map)
    log = "T3 r03: 0 enemy units\nT3 r07: 0 enemy units\nT4 r08: 0 enemy units"
    for record in (None, mission_record("r07")):
        visible = ARDENIA_REGIONS if record is None else None
        _, off = briefing_for(state, game_map, log=log, memory=False, visible=visible,
                              record=record)
        assert off.static["memory"] is False
        result = take(strategy, off)
        assert result.documents is None
        assert result.orders == plain_orders(off, strategy)
        # The same orders as a memory-on game whose log is still empty.
        _, on = briefing_for(state, game_map, log="", visible=visible)
        if record is None:
            assert take(strategy, on).orders == result.orders
    assert recon_of(take(strategy, briefing_for(state, game_map, memory=False,
                                                log=log)[1])) != []


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_fog_off_plays_as_before_and_writes_nothing(game_map, strategy):
    state = capped_state(game_map)
    log = "T3 r03: 0 enemy units\nT3 r07: 0 enemy units"
    _, on = briefing_for(state, game_map, log=log, fog=False, memory=True, visible=None,
                         record=mission_record("r07"))
    _, off = briefing_for(state, game_map, fog=False, memory=False, visible=None)
    assert on.static["memory"] is True and on.situation["fog"] is False
    result = take(strategy, on)
    assert result.documents is None
    assert set(result.orders) == {"unit_orders", "builds", "commentary"}
    assert result.orders == take(strategy, off).orders == plain_orders(off, strategy)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_same_briefing_gives_the_same_result(game_map, strategy):
    state = capped_state(game_map)
    _, briefing = briefing_for(state, game_map, log="note\nT3 r03: 0 enemy units",
                               visible=None, record=mission_record("r07"))
    before = copy.deepcopy((briefing.static, briefing.situation, briefing.documents))
    leader = ScriptedLeader(strategy, "ardenia", 4)
    first = leader.take_turn(briefing, 30.0)
    second = leader.take_turn(copy.deepcopy(briefing), 30.0)
    third = ScriptedLeader(strategy, "ardenia", 4).take_turn(briefing, 30.0)
    assert first == second == third
    assert first.documents is not None
    assert (briefing.static, briefing.situation, briefing.documents) == before


# ---------------------------------------------------------------------------
# A whole game
# ---------------------------------------------------------------------------

# Picked so that a mission finds nothing and, without memory, the same target
# is flown again within 4 turns. A change to the rules, the catalog or the map
# generator may need a new pick (play seeds with memory on and off and compare
# their recon events).
GAME = dict(seed=4, regions=14, turns=12, unit_cap=10, a="balanced", b="turtle")


def new_game(root: Path, memory=True, **game):
    game = {**GAME, **game}
    game_map = generate_map(game["seed"], game["regions"])
    settings = Settings(seed=game["seed"], max_turns=game["turns"], unit_cap=game["unit_cap"],
                        fog=True, memory=memory)
    first, second = (nation.id for nation in game_map.nations)
    specs = {first: {"kind": "scripted", "strategy": game["a"]},
             second: {"kind": "scripted", "strategy": game["b"]}}
    return create_run(root, "g", game_map, load_default_catalog(), settings, specs)


def leaders_for(run_dir):
    manifest = run_dir.read_manifest()
    return {nation["id"]: make_leader(nation["leader"], nation["id"],
                                      manifest["settings"]["seed"])
            for nation in manifest["nations"]}


def missions_of(run_dir):
    """(nation, mission turn, target, enemy units its report showed) for every
    recon mission whose report reached a briefing, from the turn files."""
    game_map, catalog = run_dir.load_map(), run_dir.load_catalog()
    latest = run_dir.read_manifest()["latest_turn"]
    found = []
    for n in range(1, latest):
        turn = run_dir.read_turn(n)
        state = GameState.from_dict(turn["state"])
        for event in turn["record"]["events"]:
            if event["type"] == "recon":
                covered = recon_coverage(game_map, catalog, [event["region"]])
                seen = sum(1 for u in state.units.values()
                           if u.nation != event["nation"] and u.region in covered)
                found.append((event["nation"], n, event["region"], seen))
    return found


def test_a_scripted_game_keeps_a_recon_log(tmp_path):
    run_dir = new_game(tmp_path / "on")
    manifest = run_game(run_dir, leaders_for(run_dir))
    latest = manifest["latest_turn"]
    assert latest == GAME["turns"]
    missions = missions_of(run_dir)
    assert any(seen == 0 for *_, seen in missions) and any(seen > 0 for *_, seen in missions)
    nations = sorted(nation["id"] for nation in manifest["nations"])
    for n in range(1, latest + 1):
        turn = run_dir.read_turn(n)
        assert all(r == [] for r in turn["record"]["rejections"].values()), n
        for nation in nations:
            # Turn file n holds the log after turn n: one line per mission
            # flown up to turn n - 1, in order.
            expected = [f"T{t} {r}: {seen} enemy units"
                        for who, t, r, seen in missions if who == nation and t < n]
            stored = turn["workspaces"][nation]
            if expected:
                assert stored[RECON_LOG]["text"] == "\n".join(expected), (n, nation)
                assert stored[RECON_LOG]["written_turn"] == max(
                    t for who, t, *_ in missions if who == nation and t < n) + 1
            else:
                assert stored == {}, (n, nation)
    # No target found empty is flown again within 4 turns ...
    for who, t, r, _ in missions:
        assert not any(w == who and rr == r and t - 4 <= tt < t and s == 0
                       for w, tt, rr, s in missions), (who, t, r)
    # ... while without memory the same game does re-fly one.
    plain = new_game(tmp_path / "off", memory=False)
    run_game(plain, leaders_for(plain))
    assert "workspaces" not in plain.read_turn(latest)
    again = missions_of(plain)
    assert any(any(w == who and rr == r and t - 4 <= tt < t and s == 0
                   for w, tt, rr, s in again) for who, t, r, _ in again)


def test_a_resumed_scripted_game_writes_the_same_files(tmp_path):
    whole = new_game(tmp_path / "one")
    run_game(whole, leaders_for(whole))
    broken = new_game(tmp_path / "two")

    def interrupt(turn):
        if turn["turn"] == GAME["turns"] // 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_game(broken, leaders_for(broken), on_turn=interrupt)
    assert broken.read_manifest()["latest_turn"] == GAME["turns"] // 2
    run_game(broken, leaders_for(broken))                  # fresh leader objects
    names = sorted(path.name for path in whole.turns_path.iterdir())
    assert len(names) == GAME["turns"] + 1
    assert sorted(path.name for path in broken.turns_path.iterdir()) == names
    for name in names:
        assert (broken.turns_path / name).read_bytes() == (whole.turns_path / name).read_bytes()
    assert any(RECON_LOG in docs
               for docs in whole.read_turn(GAME["turns"])["workspaces"].values())
