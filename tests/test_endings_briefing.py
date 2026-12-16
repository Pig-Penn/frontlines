"""Collapse and structured peace, part A2: what the briefing and the tools
say of them (docs/contracts.md 18.6 to 18.8). The five budgets are in
test_endings_briefing_budget.py."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace
from functools import lru_cache

import pytest

from frontlines import briefing as briefing_module
from frontlines.briefing import (
    build_adviser_briefing,
    build_briefing,
    build_general_briefing,
    past_turn_text,
)
from frontlines.fog import update_beliefs
from frontlines.leaders.base import make_leader
from frontlines.leaders.tools import ToolSession, specs_for
from frontlines.mapgen import generate_map
from frontlines.model import (
    Adviser,
    Catalog,
    GameState,
    General,
    Settings,
    load_default_catalog,
)
from frontlines.orders import schema_for
from frontlines.runner import create_run, run_game
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
SEED = 1

PEACE_PART = [
    "PEACE",
    '- "offer_peace" (from turn 10) proposes a draw; "offer_surrender" proposes your defeat.',
    '- The enemy sees an offer next turn and may "accept" it (or answer peace with peace); the '
    "war then ends at once, before any order of that turn. Otherwise the offer lapses.",
    "- \"accept\" takes the enemy's offer shown under ENDINGS. Surrender is final.",
    "",
]
GOAL_SENTENCE = ("A nation holding 3 regions or fewer at the end of 3 turns in a row "
                 "collapses and loses.")
ORDERS_EXAMPLE = ' "peace": "none",'
ORDERS_RULE = '- peace: "none", or a value from PEACE.'


@lru_cache(maxsize=None)
def game_map(seed: int = SEED):
    return generate_map(seed, 30, geography=True, economy=True, navy=True)


def nations(seed: int = SEED) -> tuple[str, str]:
    return tuple(nation.id for nation in game_map(seed).nations)


def name(nation_id: str, seed: int = SEED) -> str:
    return game_map(seed).nation(nation_id).name


def settings(collapse: bool = True, peace: bool = True, fog: bool = True,
             memory: bool = True, command: bool = True, seed: int = SEED) -> Settings:
    """Every rule on (with generals and advisers for both nations when
    ``command``), and the two endings settings as given."""
    ids = tuple(sorted(nations(seed)))
    st = Settings(seed=seed, fog=fog, memory=memory, economy=True, supply=True, tech=True,
                  navy=True, collapse=collapse, peace=peace)
    if command:
        st = replace(st, command=True, command_nations=ids, adviser_nations=ids)
    return st


def state_for(st: Settings, seed: int = SEED):
    return initial_state(game_map(seed), CATALOG, st)


def leader(state, st: Settings, nation_id: str, record=None, catalog: Catalog = CATALOG,
           seed: int = SEED):
    beliefs = update_beliefs(None, state, game_map(seed), catalog.for_settings(st), st,
                             (record or {}).get("events") or [])
    return build_briefing(state, game_map(seed), catalog, st, nation_id, record,
                          beliefs=beliefs)


def block(text: str, heading: str) -> list[str]:
    """The lines of one part of a text, from its heading to the blank line
    that ends it (the blank line included)."""
    lines = text.split("\n")
    start = lines.index(heading)
    end = lines.index("", start)
    return lines[start:end + 1]


def holding(state, nation_id: str, count: int, seed: int = SEED) -> None:
    """Leave ``nation_id`` holding its capital and ``count - 1`` more of its
    regions; the rest of its regions go to the enemy (units stay put)."""
    gm = game_map(seed)
    enemy = gm.enemy_of(nation_id)
    capital = gm.nation(nation_id).capital
    own = sorted((rid for rid, owner in state.owners.items()
                  if owner == nation_id and rid != capital),
                 key=lambda rid: int(rid[1:]))
    for rid in own[count - 1:]:
        state.owners[rid] = enemy


def lapse_record(own_kind: str, enemy_kind: str, me: str, enemy: str) -> dict:
    return {"events": [{"type": "peace_lapsed", "nation": me, "kind": own_kind},
                       {"type": "peace_lapsed", "nation": enemy, "kind": enemy_kind}],
            "rejections": {}, "leaders": {}, "generals": {}, "advisers": {}}


# ---------------------------------------------------------------------------
# 18.7 the static dict and GOAL
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("collapse, peace", [(True, True), (True, False), (False, True),
                                             (False, False)])
def test_the_static_dict_has_each_feature_s_key_and_rules_after_the_others(collapse, peace):
    st = settings(collapse, peace)
    off = settings(False, False)
    a, _ = nations()
    new = leader(state_for(st), st, a).static
    old = leader(state_for(off), off, a).static
    added = [key for key in new if key not in old]
    assert added == ["collapse"] * collapse + ["peace"] * peace
    assert list(new)[:len(old)] == list(old)
    if collapse:
        assert new["collapse"] == {"limit": 3, "turns": 3}
    if peace:
        assert new["peace"] == {"earliest_turn": 10}
    extra_rules = {key: value for key, value in new["rules"].items() if key not in old["rules"]}
    assert extra_rules == ({"collapse_region_share": 0.1, "collapse_turns": 3} if collapse
                           else {}) | ({"peace_earliest_turn": 10} if peace else {})
    assert list(new["rules"]) == sorted(new["rules"])
    assert isinstance(new["rules"].get("collapse_turns", 3), int)


def goal_line(static_text: str) -> str:
    lines = static_text.split("\n")
    return lines[lines.index("GOAL") + 1]


def catalog_with(**rules) -> Catalog:
    data = CATALOG.to_dict()
    data["rules"].update(rules)
    return Catalog.from_dict(data)


@pytest.mark.parametrize("share, turns, sentence", [
    (0.1, 3, GOAL_SENTENCE),
    (0.01, 1, "A nation holding 1 region or fewer at the end of 1 turn in a row collapses "
              "and loses."),
    (0.07, 2, "A nation holding 2 regions or fewer at the end of 2 turns in a row collapses "
              "and loses."),
])
def test_goal_says_the_collapse_rule_with_its_limit_and_turns(share, turns, sentence):
    catalog = catalog_with(collapse_region_share=share, collapse_turns=turns)
    st = settings()
    a, _ = nations()
    text = leader(state_for(st), st, a, catalog=catalog).static_text()
    anchor = "A nation that holds the other's capital at the end of a turn wins."
    assert f"{anchor} {sentence} If both capitals fall in the same turn" in goal_line(text)


def test_goal_without_collapse_is_phase_6_s():
    a, _ = nations()
    texts = []
    for st in (settings(collapse=False), settings(False, False)):
        texts.append(goal_line(leader(state_for(st), st, a).static_text()))
    assert texts[0] == texts[1] and "collapses" not in texts[0]


# ---------------------------------------------------------------------------
# 18.7 PEACE and ORDERS FORMAT
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("memory", [True, False])
@pytest.mark.parametrize("command", [True, False])
def test_peace_part_and_the_orders_lines(fog, memory, command):
    st = settings(fog=fog, memory=memory, command=command)
    off = replace(st, collapse=False, peace=False)
    a, _ = nations()
    text = leader(state_for(st), st, a).static_text()
    old = leader(state_for(off), off, a).static_text()
    lines = text.split("\n")
    start = lines.index("PEACE")
    assert lines[start:start + 5] == PEACE_PART
    assert lines[start + 5] == "HOW A TURN IS RESOLVED"
    assert lines[start - 1] == "" and lines[start - 2].startswith("Each turn is ")
    # ORDERS FORMAT: one key more, the example and the rule line.
    words = briefing_module._COUNT_WORDS
    before = next(word for n, word in words.items() if f"these {word} keys" in old)
    count = next(n for n, word in words.items() if word == before) + 1
    assert f"these {words[count]} keys" in text
    orders = lines[lines.index("ORDERS FORMAT"):]
    example = orders.index(ORDERS_EXAMPLE)
    assert orders[example + 1].startswith(' "message": null,' if fog else ' "commentary": ')
    if command:
        assert orders[example - 1].endswith("}],")
        assert '"command"' in orders[example - 1] or '"command"' in orders[example - 2]
    else:
        assert orders[example - 1].startswith(' "research": ')
    rule = orders.index(ORDERS_RULE)
    assert orders[rule + 1].startswith("- message:" if fog else "- commentary:")
    assert orders[rule - 1].startswith("- command:" if command else "- research:")
    # Nothing else changed in the part.
    old_orders = old.split("\n")[old.split("\n").index("ORDERS FORMAT"):]
    rest = [line for i, line in enumerate(orders) if i not in (1, example, rule)]
    assert rest == [line for i, line in enumerate(old_orders) if i != 1]


def test_the_default_game_has_eleven_keys():
    assert briefing_module._COUNT_WORDS[11] == "eleven"
    st = settings()
    a, _ = nations()
    text = leader(state_for(st), st, a).static_text()
    assert "exactly these eleven keys" in text


def test_peace_alone_and_collapse_alone():
    a, _ = nations()
    st = settings(collapse=False)
    text = leader(state_for(st), st, a).static_text()
    assert "PEACE" in text.split("\n") and "collapses and loses" not in text
    st = settings(peace=False)
    text = leader(state_for(st), st, a).static_text()
    assert "PEACE" not in text.split("\n") and ORDERS_RULE not in text
    assert GOAL_SENTENCE in text and "these ten keys" in text


# ---------------------------------------------------------------------------
# 18.7 the situation dict and ENDINGS
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("collapse, peace, keys", [
    (True, True, ["clocks", "quiet_turns", "offers"]),
    (True, False, ["clocks"]),
    (False, True, ["quiet_turns", "offers"]),
    (False, False, None),
])
def test_the_situation_s_endings_with_each_feature_alone(fog, collapse, peace, keys):
    st = settings(collapse, peace, fog=fog)
    state = state_for(st)
    a, b = nations()
    if collapse:
        state.collapse = {a: 1, b: 0}
    if peace:
        state.quiet_turns, state.peace_offers = 4, {b: "surrender"}
    seen = [leader(state, st, nid).situation for nid in (a, b)]
    if keys is None:
        assert all("endings" not in sit for sit in seen)
        return
    assert list(seen[0]["endings"]) == keys
    assert seen[0]["endings"] == seen[1]["endings"]          # the same for both nations
    if collapse:
        assert seen[0]["endings"]["clocks"] == {a: 1, b: 0}
    if peace:
        assert seen[0]["endings"]["quiet_turns"] == 4
        assert seen[0]["endings"]["offers"] == {b: "surrender"}


def endings_of(text: str) -> list[str] | None:
    lines = text.split("\n")
    return block(text, "ENDINGS") if "ENDINGS" in lines else None


def test_every_endings_line_in_order():
    st = settings()
    a, b = nations()
    state = state_for(st)
    holding(state, a, 2)
    state.collapse = {a: 2, b: 1}
    state.quiet_turns = 12
    state.peace_offers = {a: "peace", b: "peace"}
    text = leader(state, st, a).situation_text()
    enemy_regions = sum(1 for owner in state.owners.values() if owner == b)
    assert endings_of(text) == [
        "ENDINGS",
        "- Collapse: you hold 2 regions, turn 2 of 3 at 3 or fewer.",
        f"- Collapse: {name(b)} holds {enemy_regions} regions, turn 1 of 3 at 3 or fewer.",
        f'- {name(b)} offers peace (a draw); "accept" ends the war now.',
        f"- Your offer of peace stands this turn; {name(b)} may accept it.",
        "- No region has changed hands for 12 turns.",
        "",
    ]
    # Directly after the TURN line and its blank line, before YOUR DOCUMENTS.
    lines = text.split("\n")
    assert lines[1] == "" and lines[2] == "ENDINGS"
    assert lines[2 + len(endings_of(text))].startswith("YOUR DOCUMENTS")


def test_the_surrender_lines_and_the_enemy_s_view():
    st = settings()
    a, b = nations()
    state = state_for(st)
    holding(state, b, 3)
    state.collapse = {a: 0, b: 2}
    state.quiet_turns = 59
    state.peace_offers = {a: "surrender", b: "surrender"}
    mine = endings_of(leader(state, st, a).situation_text())
    assert mine == [
        "ENDINGS",
        f"- Collapse: {name(b)} holds 3 regions, turn 2 of 3 at 3 or fewer.",
        f'- {name(b)} offers to surrender (you win); "accept" ends the war now.',
        f"- Your offer to surrender stands this turn; {name(b)} may accept it.",
        "- No region has changed hands for 59 turns.",
        "",
    ]
    theirs = endings_of(leader(state, st, b).situation_text())
    assert theirs == [
        "ENDINGS",
        "- Collapse: you hold 3 regions, turn 2 of 3 at 3 or fewer.",
        f'- {name(a)} offers to surrender (you win); "accept" ends the war now.',
        f"- Your offer to surrender stands this turn; {name(a)} may accept it.",
        "- No region has changed hands for 59 turns.",
        "",
    ]


def test_one_region_is_singular():
    st = settings()
    a, b = nations()
    state = state_for(st)
    holding(state, a, 1)
    state.collapse = {a: 1, b: 0}
    assert endings_of(leader(state, st, a).situation_text())[1] == (
        "- Collapse: you hold 1 region, turn 1 of 3 at 3 or fewer.")


@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("memory", [True, False])
def test_the_block_is_absent_when_nothing_applies_and_the_quiet_line_shows_from_3(fog, memory):
    st = settings(fog=fog, memory=memory)
    off = replace(st, collapse=False, peace=False)
    a, b = nations()
    state = state_for(st)
    state.collapse = {a: 0, b: 0}
    state.quiet_turns = 2
    plain = state_for(off)
    assert leader(state, st, a).situation_text() == leader(plain, off, a).situation_text()
    state.quiet_turns = 3
    text = leader(state, st, a).situation_text()
    assert endings_of(text) == ["ENDINGS", "- No region has changed hands for 3 turns.", ""]
    lines = text.split("\n")
    assert lines[2 + 3].startswith("YOUR DOCUMENTS" if memory else "NATIONS")


def test_only_the_lines_of_the_features_in_play():
    a, b = nations()
    st = settings(collapse=False)
    state = state_for(st)
    state.quiet_turns = 5
    state.peace_offers = {b: "peace"}
    assert endings_of(leader(state, st, a).situation_text())[1:-1] == [
        f'- {name(b)} offers peace (a draw); "accept" ends the war now.',
        "- No region has changed hands for 5 turns."]
    st = settings(peace=False)
    state = state_for(st)
    holding(state, a, 3)
    state.collapse = {a: 1, b: 0}
    assert endings_of(leader(state, st, a).situation_text())[1:-1] == [
        "- Collapse: you hold 3 regions, turn 1 of 3 at 3 or fewer."]


# ---------------------------------------------------------------------------
# 18.6, 18.7 LAST TURN and past_turn_text
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fog", [True, False])
@pytest.mark.parametrize("own_kind, enemy_kind", [("peace", "surrender"),
                                                  ("surrender", "peace")])
def test_the_lapse_lines_in_last_turn_and_past_turn_text(fog, own_kind, enemy_kind):
    st = settings(fog=fog)
    a, b = nations()
    state = state_for(st)
    state.turn = 12
    record = lapse_record(own_kind, enemy_kind, a, b)
    what = {"peace": "of peace", "surrender": "to surrender"}
    expected = [f"- Your offer {what[own_kind]} lapsed: {name(b)} did not accept it.",
                f"- {name(b)}'s offer {what[enemy_kind]} lapsed."]
    brief = leader(state, st, a, record)
    assert [e["type"] for e in brief.situation["last_turn"]["events"]] == ["peace_lapsed"] * 2
    text = brief.situation_text()
    events = text.split("\n")[text.split("\n").index("Events:") + 1:]
    assert events[:2] == expected
    beliefs = update_beliefs(None, state, game_map(), CATALOG.for_settings(st), st,
                             record["events"])
    past = past_turn_text(state, game_map(), CATALOG, st, a, record, beliefs)
    assert all(line in past.split("\n") for line in expected)
    # The enemy reads the same two events from its side.
    other = leader(state, st, b, record).situation_text().split("\n")
    assert f"- {name(a)}'s offer {what[own_kind]} lapsed." in other
    assert f"- Your offer {what[enemy_kind]} lapsed: {name(a)} did not accept it." in other


def test_the_other_endings_events_are_not_in_last_turn():
    st = settings()
    a, b = nations()
    state = state_for(st)
    state.turn = 12
    record = {"events": [{"type": "peace_offered", "nation": b, "kind": "peace"},
                         {"type": "collapse_clock", "nation": a, "regions": 3, "turns": 1}],
              "rejections": {}, "leaders": {}}
    for fog in (True, False):
        stf = replace(st, fog=fog)
        assert leader(state, stf, a, record).situation["last_turn"]["events"] == []


# ---------------------------------------------------------------------------
# 18.7 a general, the adviser, and phase 6 with both off
# ---------------------------------------------------------------------------

def with_general(state, nation_id: str):
    for unit in state.units_of(nation_id)[:6]:
        unit.general = "g1"
    state.nations[nation_id].generals = {"g1": General("Voss", "Hold the line.", 0, 0)}
    state.next_general_seq = 2


@pytest.mark.parametrize("fog", [True, False])
def test_a_general_s_texts_and_dicts_do_not_change(fog):
    st = settings(fog=fog)
    off = replace(st, collapse=False, peace=False)
    a, b = nations()
    state = state_for(st)
    state.turn = 12
    with_general(state, a)
    holding(state, a, 3)
    state.collapse = {a: 2, b: 0}
    state.quiet_turns, state.peace_offers = 7, {b: "peace"}
    record = lapse_record("surrender", "peace", a, b)
    beliefs = update_beliefs(None, state, game_map(), CATALOG.for_settings(st), st,
                             record["events"])
    new = build_general_briefing(state, game_map(), CATALOG, st, a, "g1", record, beliefs)
    old = build_general_briefing(state, game_map(), CATALOG, off, a, "g1", record, beliefs)
    assert new.static_text() == old.static_text()
    assert new.situation_text() == old.situation_text()
    assert new.static == old.static and new.situation == old.situation
    assert "collapse" not in new.static and "peace" not in new.static
    assert schema_for(new.static) == schema_for(old.static)


def test_the_adviser_reads_goal_peace_and_endings():
    st = settings()
    a, b = nations()
    state = state_for(st)
    state.turn = 3
    state.nations[a].adviser = Adviser("Where is the enemy weakest?", 0, 0)
    state.quiet_turns, state.peace_offers = 3, {b: "peace"}
    beliefs = update_beliefs(None, state, game_map(), CATALOG.for_settings(st), st, [])
    adviser = build_adviser_briefing(state, game_map(), CATALOG, st, a, None, beliefs)
    lead = build_briefing(state, game_map(), CATALOG, st, a, None, beliefs=beliefs)
    static = adviser.static_text()
    assert GOAL_SENTENCE in static and block(static, "PEACE") == PEACE_PART
    assert "ORDERS FORMAT" not in static and ORDERS_RULE not in static
    assert adviser.static["collapse"] == lead.static["collapse"]
    assert adviser.static["peace"] == lead.static["peace"]
    assert schema_for(adviser.static) == schema_for({"role": "adviser"})
    assert "peace" not in json.dumps(schema_for(adviser.static))
    assert adviser.situation["endings"] == lead.situation["endings"]
    assert endings_of(adviser.situation_text()) == endings_of(lead.situation_text())
    # No memory for him: the block comes before NATIONS.
    lines = adviser.situation_text().split("\n")
    assert lines[2] == "ENDINGS" and lines[2 + 4] == "NATIONS"


# The phase 6 game's briefings, every seat and turn (both settings off).
# First recorded with the code at 7211a8a (A1 built, the briefing as phase 6 left
# it); again for the situation wording of contracts 20, every dict unchanged.
PHASE6_TURNS = 14
PHASE6_DIGEST = "fb384a4d7dcc518cce0981e85a1b1583345d96c00ae7a0bb5d7c9d33198f8c43"


def phase6_digest(root) -> str:
    """Plays seed 42, aggressor against balanced, every rule on with generals
    and advisers (scripted), both endings settings off, and hashes for every
    turn file and nation the leader's, the adviser's and each general's
    briefing (dicts and texts) and ``past_turn_text``."""
    seed = 42
    gm = generate_map(seed, 30, geography=True, economy=True, navy=True)
    ids = tuple(sorted(n.id for n in gm.nations))
    st = Settings(seed=seed, max_turns=PHASE6_TURNS, fog=True, memory=True, economy=True,
                  supply=True, tech=True, navy=True, command=True, command_nations=ids,
                  adviser_nations=ids)
    first, second = (n.id for n in gm.nations)
    specs = {first: {"kind": "scripted", "strategy": "aggressor"},
             second: {"kind": "scripted", "strategy": "balanced"}}
    run_dir = create_run(root, "g", gm, CATALOG, st, specs, specs, specs)
    count = max(1, int(CATALOG.rule("command_max_generals")))
    run_game(run_dir, {nid: make_leader(spec, nid, seed) for nid, spec in specs.items()},
             generals={nid: [make_leader(spec, nid, seed) for _ in range(count)]
                       for nid, spec in specs.items()},
             advisers={nid: make_leader(spec, nid, seed) for nid, spec in specs.items()})
    digest = hashlib.sha256()
    for turn in range(PHASE6_TURNS + 1):
        path = run_dir.turn_path(turn)
        if not path.exists():
            break
        data = json.loads(path.read_text(encoding="utf-8"))
        state = GameState.from_dict(data["state"])
        for nid in (first, second):
            seats = [build_briefing(state, gm, CATALOG, st, nid, data["record"],
                                    beliefs=data["beliefs"], workspaces=data.get("workspaces"))]
            if state.nations[nid].adviser is not None:
                seats.append(build_adviser_briefing(state, gm, CATALOG, st, nid,
                                                    data["record"], data["beliefs"]))
            for gid in sorted(state.nations[nid].generals or {}):
                seats.append(build_general_briefing(state, gm, CATALOG, st, nid, gid,
                                                    data["record"], data["beliefs"]))
            parts = [past_turn_text(state, gm, CATALOG, st, nid, data["record"],
                                    data["beliefs"])]
            for seat in seats:
                parts += [json.dumps(seat.static), json.dumps(seat.situation),
                          seat.static_text(), seat.situation_text()]
            for part in parts:
                digest.update(part.encode("utf-8"))
                digest.update(b"\0")
    return digest.hexdigest()


def test_with_both_off_every_briefing_is_phase_6_s(tmp_path):
    assert phase6_digest(tmp_path) == PHASE6_DIGEST


# ---------------------------------------------------------------------------
# 18.8 the tools
# ---------------------------------------------------------------------------

def test_submit_orders_carries_peace_exactly_with_peace_in_play():
    a, _ = nations()
    for st, has in ((settings(), True), (settings(peace=False), False),
                    (settings(collapse=False), True)):
        static = leader(state_for(st), st, a).static
        orders = specs_for(static)[-1]["input_schema"]
        assert ("peace" in orders["properties"]) == has
        assert ("peace" in orders["required"]) == has


@pytest.mark.parametrize("sent, kept", [
    (["accept"], "accept"),
    (['offer_peace'], "offer_peace"),
    ('"accept"', "accept"),
    ('"Offer Peace"', "Offer Peace"),
    ("accept", "accept"),
    ("none", "none"),
    (["accept", "offer_peace"], ["accept", "offer_peace"]),
    ([], []),
    ([1], [1]),
    ([["accept"]], [["accept"]]),
    ('["accept"]', '["accept"]'),
    ("{not json", "{not json"),
    ("12", "12"),
    (None, None),
    (3, 3),
    ({"peace": "accept"}, {"peace": "accept"}),
])
def test_the_tools_recover_the_odd_shapes_of_peace(sent, kept):
    st = settings()
    a, _ = nations()
    session = ToolSession(leader(state_for(st), st, a))
    outcome = session.call("submit_orders", {"unit_orders": [], "peace": copy.deepcopy(sent)})
    assert not outcome.is_error
    assert outcome.orders["peace"] == kept
    assert outcome.orders["unit_orders"] == []


def test_without_peace_in_play_the_key_is_left_as_it_came():
    st = settings(peace=False)
    a, _ = nations()
    session = ToolSession(leader(state_for(st), st, a))
    outcome = session.call("submit_orders", {"peace": ["accept"]})
    assert outcome.orders == {"peace": ["accept"]}


def test_a_swallowed_orders_object_still_has_its_peace_recovered():
    st = settings()
    a, _ = nations()
    session = ToolSession(leader(state_for(st), st, a))
    outcome = session.call("submit_orders",
                           {"unit_orders": '[], "peace": ["offer_surrender"]}'})
    assert outcome.orders == {"unit_orders": [], "peace": "offer_surrender"}
