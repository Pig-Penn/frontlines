"""The five budgets of docs/contracts.md 18.7, measured as 17.9's are (the
Ollama leader's estimate, characters divided by 2.75) on the default
30-region game with every rule on, seeds 1 to 30, both nations."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from functools import lru_cache

import pytest

from frontlines.briefing import build_adviser_briefing, build_briefing, build_general_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.local import CHARS_PER_TOKEN
from frontlines.leaders.tools import specs_for
from frontlines.mapgen import generate_map
from frontlines.model import ADVISER_RULE_DEFAULTS, Adviser, General, Settings, load_default_catalog
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
SEEDS = range(1, 31)
QUESTION_MAX = ADVISER_RULE_DEFAULTS["question_max_chars"]
PAPER_MAX = ADVISER_RULE_DEFAULTS["paper_max_chars"]
# 18.7's budgets.
LEADER_ADDED = 250
ENDINGS_BLOCK = 100
ADVISER_STATIC = 5700
ADVISER_TOTAL = 7300


def tokens(*texts: str) -> int:
    return math.ceil(sum(len(text) for text in texts) / CHARS_PER_TOKEN)


def tools_json(static: dict) -> str:
    """The tool definitions the Ollama leader sends with this static (memory
    on), as test_adviser_briefing_budget measures them."""
    return json.dumps([{"type": "function",
                        "function": {"name": spec["name"], "description": spec["description"],
                                     "parameters": spec["input_schema"]}}
                       for spec in specs_for(static)])


@lru_cache(maxsize=None)
def game_map(seed: int):
    return generate_map(seed, 30, geography=True, economy=True, navy=True)


def settings(seed: int, endings: bool = True, adviser_paid: bool = False) -> Settings:
    """Every rule on, both nations with a staff and an adviser seat; with
    ``endings`` collapse and peace too (else the phase 6 game)."""
    ids = tuple(sorted(nation.id for nation in game_map(seed).nations))
    return Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True,
                    navy=True, command=True, command_nations=ids, adviser_nations=ids,
                    adviser_paid=ids if adviser_paid else (), collapse=endings, peace=endings)


def beliefs_of(state, seed, st):
    return update_beliefs(None, state, game_map(seed), CATALOG.for_settings(st), st, [])


def leader(state, seed: int, st: Settings, nation_id: str, record=None):
    return build_briefing(state, game_map(seed), CATALOG, st, nation_id, record,
                          beliefs=beliefs_of(state, seed, st))


def test_a_leader_on_turn_1():
    """Budget 1: static text, situation text and tool definitions together at
    most 250 tokens more than with both settings off (225 to 226 measured
    from the draft)."""
    added = []
    for seed in SEEDS:
        on, off = settings(seed), settings(seed, endings=False)
        for nation in game_map(seed).nations:
            texts = []
            for st in (on, off):
                b = leader(initial_state(game_map(seed), CATALOG, st), seed, st, nation.id)
                texts.append(tokens(b.static_text(), b.situation_text(), tools_json(b.static)))
            added.append(texts[0] - texts[1])
    assert 0 < min(added) and max(added) <= LEADER_ADDED, (min(added), max(added))


def holding(state, game_map_, nation_id: str, count: int) -> None:
    """Leave ``nation_id`` its capital and ``count - 1`` more regions."""
    enemy = game_map_.enemy_of(nation_id)
    capital = game_map_.nation(nation_id).capital
    own = sorted((rid for rid, owner in state.owners.items()
                  if owner == nation_id and rid != capital), key=lambda rid: int(rid[1:]))
    for rid in own[count - 1:]:
        state.owners[rid] = enemy


def endings_tokens(text: str) -> int:
    """The ENDINGS block with its heading and the blank line after it."""
    lines = text.split("\n")
    start = lines.index("ENDINGS")
    end = lines.index("", start)
    return tokens("\n".join(lines[start:end + 1]) + "\n")


def worst_block(seed: int, nation_id: str, both_clocks: bool) -> tuple[int, int]:
    """The ENDINGS block's tokens and its number of clock lines. With
    ``both_clocks`` the nation's own clock runs too, at the regions it holds
    (no 30-region map lets both nations hold 3 or fewer)."""
    gm = game_map(seed)
    st = settings(seed)
    enemy = gm.enemy_of(nation_id)
    state = initial_state(gm, CATALOG, st)
    holding(state, gm, enemy, 3)
    state.collapse = {nation_id: 2 if both_clocks else 0, enemy: 2}
    state.quiet_turns = 59
    state.peace_offers = {nation_id: "surrender", enemy: "surrender"}
    text = leader(state, seed, st, nation_id).situation_text()
    return endings_tokens(text), text.count("- Collapse: ")


def test_the_endings_block():
    """Budget 2: the hand-built worst case (an enemy clock at 2 of 3 holding 3
    regions, both surrenders standing, a quiet count of 59) at most 100
    tokens (92 measured from the draft). The same with both clocks is
    reported in 18.15, not bounded."""
    sizes = []
    for seed in SEEDS:
        for nation in game_map(seed).nations:
            size, clocks = worst_block(seed, nation.id, False)
            assert clocks == 1
            sizes.append(size)
            both, clocks = worst_block(seed, nation.id, True)
            assert clocks == 2 and both > size
    assert max(sizes) <= ENDINGS_BLOCK, max(sizes)


def text_of(length: int, seed: str) -> str:
    """Plain text of exactly ``length`` characters."""
    words = (f"{seed} weighs each front and names the weakest place for an attack. " * 30)
    return words[:length - 1] + "."


def paper_record(nation: str, paper: str, question: str) -> dict:
    return {"events": [], "rejections": {}, "leaders": {}, "generals": {},
            "advisers": {nation: {"kind": "scripted", "model": None, "question": question,
                                  "reply": {"paper": paper}, "paper": paper,
                                  "rejections": [], "missed_deadline": False,
                                  "miss_reason": None, "latency_s": 0.0, "usage": {},
                                  "cost_usd": 0.0}}}


@pytest.mark.parametrize("paid", [False, True])
def test_the_adviser_s_texts(paid):
    """Budget 3: the adviser's static text at most 5,700 tokens (5,519 to
    5,615 measured from the draft), and with his situation on turn 2, with a
    question and a last paper at their limits, at most 7,300 (6,820 to
    7,095)."""
    question = text_of(QUESTION_MAX, "Question")
    paper = text_of(PAPER_MAX, "Paper")
    for seed in SEEDS:
        st = settings(seed, adviser_paid=paid)
        for nation in game_map(seed).nations:
            state = initial_state(game_map(seed), CATALOG, st)
            state.turn = 1
            state.nations[nation.id].adviser = Adviser(question, 0, 0)
            b = build_adviser_briefing(state, game_map(seed), CATALOG, st, nation.id,
                                       paper_record(nation.id, paper, question),
                                       beliefs=beliefs_of(state, seed, st))
            assert b.situation["adviser"]["last"]["paper"] == paper
            assert "PEACE" in b.static_text().split("\n")
            assert tokens(b.static_text()) <= ADVISER_STATIC, (seed, nation.id)
            assert tokens(b.static_text(), b.situation_text()) <= ADVISER_TOTAL, (seed,
                                                                                    nation.id)


def test_a_general_s_texts_are_phase_6_s():
    """Budget 4: for the same state a general's two texts (and dicts) are
    the phase 6 game's, with clocks running, offers standing and a quiet
    count shown to his leader."""
    for seed in SEEDS:
        gm = game_map(seed)
        st, off = settings(seed), settings(seed, endings=False)
        for nation in gm.nations:
            enemy = gm.enemy_of(nation.id)
            state = initial_state(gm, CATALOG, st)
            for unit in state.units_of(nation.id)[:6]:
                unit.general = "g1"
            state.nations[nation.id].generals = {"g1": General("Voss", "Hold the line.", 0, 0)}
            state.next_general_seq = 2
            state.collapse = {nation.id: 1, enemy: 2}
            state.quiet_turns, state.peace_offers = 11, {enemy: "peace"}
            beliefs = beliefs_of(state, seed, st)
            assert "ENDINGS" in leader(state, seed, st, nation.id).situation_text()
            new = build_general_briefing(state, gm, CATALOG, st, nation.id, "g1", None,
                                         beliefs)
            was = build_general_briefing(state, gm, CATALOG, off, nation.id, "g1", None,
                                         beliefs)
            assert new.static_text() == was.static_text(), (seed, nation.id)
            assert new.situation_text() == was.situation_text(), (seed, nation.id)
            assert new.static == was.static and new.situation == was.situation


def test_static_texts_do_not_depend_on_the_state():
    """Budget 5: the leader's and the adviser's static texts are the same
    bytes on every turn, whatever the clocks, offers and quiet count."""
    for seed in (1, 2, 3):
        gm = game_map(seed)
        st = settings(seed, adviser_paid=True)
        for nation in gm.nations:
            enemy = gm.enemy_of(nation.id)
            first = initial_state(gm, CATALOG, st)
            later = initial_state(gm, CATALOG, st)
            later.turn = 17
            holding(later, gm, nation.id, 2)
            later.collapse = {nation.id: 2, enemy: 0}
            later.quiet_turns, later.peace_offers = 9, {enemy: "surrender", nation.id: "peace"}
            record = paper_record(nation.id, "Hold.", "Where is the enemy weakest?")
            record["events"] = [{"type": "peace_lapsed", "nation": enemy, "kind": "peace"}]
            leaders, advisers = set(), set()
            for state, last in ((first, None), (later, record)):
                state.nations[nation.id].adviser = Adviser("Where is the enemy weakest?", 0, 0)
                leaders.add(build_briefing(state, gm, CATALOG, st, nation.id, last)
                            .static_text())
                advisers.add(build_adviser_briefing(state, gm, CATALOG, st, nation.id, last)
                             .static_text())
            assert len(leaders) == 1 and len(advisers) == 1


def test_the_phase_6_game_keeps_17_25_s_adviser_budgets():
    """With both settings off the adviser's texts are phase 6's, so 17.25's
    5,600 and 7,100 still hold there (test_adviser_briefing_budget measures
    them); with both on they grow by GOAL's sentence and PEACE alone."""
    seed = 1
    gm = game_map(seed)
    for nation in gm.nations:
        texts = []
        for st in (settings(seed), settings(seed, endings=False)):
            state = initial_state(gm, CATALOG, st)
            state.turn = 1
            state.nations[nation.id].adviser = Adviser("Is the capital safe?", 0, 0)
            texts.append(build_adviser_briefing(state, gm, CATALOG, st, nation.id, None,
                                                beliefs=beliefs_of(state, seed, st)))
        on, off = texts
        assert on.situation_text() == off.situation_text()
        grown = len(on.static_text()) - len(off.static_text())
        static = on.static_text()
        peace = static[static.index("PEACE\n"):static.index("HOW A TURN IS RESOLVED")]
        sentence = " A nation holding 3 regions or fewer at the end of 3 turns in a row " \
                   "collapses and loses."
        assert sentence in static and grown == len(peace) + len(sentence)
