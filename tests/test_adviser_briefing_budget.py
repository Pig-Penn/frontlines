"""The five budgets of docs/contracts.md 17.25, measured as 17.9's are (the
Ollama leader's estimate, characters divided by 2.75) on the default
30-region game with every rule on, seeds 1 to 30, both nations."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from functools import lru_cache

import pytest

from frontlines.briefing import build_adviser_briefing, build_briefing, build_general_briefing
from frontlines.command import clean_quoted
from frontlines.fog import update_beliefs
from frontlines.leaders.local import CHARS_PER_TOKEN
from frontlines.leaders.tools import tool_specs
from frontlines.mapgen import generate_map
from frontlines.model import ADVISER_RULE_DEFAULTS, Adviser, General, Settings, load_default_catalog
from frontlines.orders import schema_for
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
SEEDS = range(1, 31)
QUESTION_MAX = ADVISER_RULE_DEFAULTS["question_max_chars"]
PAPER_MAX = ADVISER_RULE_DEFAULTS["paper_max_chars"]
# 17.25's budgets.
LEADER_ADDED_FREE = 160
LEADER_ADDED_PAID = 185
PAPER_LINE = 300
SECTION = 410
ADVISER_STATIC = 5600
ADVISER_TOTAL = 7100


def tokens(*texts: str) -> int:
    return math.ceil(sum(len(text) for text in texts) / CHARS_PER_TOKEN)


def tools_json(static: dict) -> str:
    """The tool definitions the Ollama leader sends with this static (memory
    on), as test_command_briefing_budget measures them."""
    tech = static.get("tech") or {}
    specs = tool_specs(static["fog"], static.get("economy", False),
                       tuple(sorted(tech.get("fields") or {})), static.get("navy", False))
    specs[-1]["input_schema"] = schema_for(static)
    return json.dumps([{"type": "function",
                        "function": {"name": spec["name"], "description": spec["description"],
                                     "parameters": spec["input_schema"]}} for spec in specs])


@lru_cache(maxsize=None)
def game_map(seed: int):
    return generate_map(seed, 30, geography=True, economy=True, navy=True)


def settings(seed: int, seat: bool = True, adviser_paid: bool = False,
             generals_paid: bool = False) -> Settings:
    """Every rule on, both nations with a staff; with ``seat`` both with an
    adviser seat too (else the stage A game)."""
    ids = tuple(sorted(nation.id for nation in game_map(seed).nations))
    st = Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True,
                  navy=True, command=True, command_nations=ids,
                  command_paid=ids if generals_paid else ())
    if not seat:
        return st
    return replace(st, adviser_nations=ids, adviser_paid=ids if adviser_paid else ())


def beliefs_of(state, seed, st):
    return update_beliefs(None, state, game_map(seed), CATALOG, st, [])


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


def with_adviser(seed: int, nation: str, st: Settings, question: str, turn: int = 1,
                 appointed: int = 0):
    """The starting state at ``turn`` (so the record's paper is read) with
    the nation's adviser appointed on turn ``appointed``."""
    state = initial_state(game_map(seed), CATALOG, st)
    state.turn = turn
    state.nations[nation].adviser = Adviser(question, appointed, appointed)
    return state


@pytest.mark.parametrize("generals_paid", [False, True])
@pytest.mark.parametrize("adviser_paid, budget", [(False, LEADER_ADDED_FREE),
                                                  (True, LEADER_ADDED_PAID)])
def test_a_leader_with_a_seat_and_no_adviser(adviser_paid, budget, generals_paid):
    """Budget 1: turn 1, static text, situation text and tool definitions at
    most 160 tokens more than in the stage A game when the adviser is free,
    185 when he pays (pinned from a draft: 146 to 147 and 172 to 173)."""
    added = []
    for seed in SEEDS:
        on = settings(seed, adviser_paid=adviser_paid, generals_paid=generals_paid)
        off = settings(seed, seat=False, generals_paid=generals_paid)
        for nation in game_map(seed).nations:
            texts = []
            for st in (on, off):
                state = initial_state(game_map(seed), CATALOG, st)
                b = build_briefing(state, game_map(seed), CATALOG, st, nation.id, None,
                                   beliefs=beliefs_of(state, seed, st))
                texts.append(tokens(b.static_text(), b.situation_text(), tools_json(b.static)))
            added.append(texts[0] - texts[1])
    assert 0 < min(added) and max(added) <= budget, (min(added), max(added))


def worst_papers() -> list[str]:
    """Papers as validation keeps them (``clean_quoted``): the longest plain
    one, and ones of quote marks, backslashes and a mix, each cut at the
    limit."""
    return [clean_quoted(raw, PAPER_MAX) for raw in (
        text_of(PAPER_MAX, "Paper"), '"' * 2000, "\\" * 2000, 'ab"\\' * 600, "x" * 2000)]


def test_the_paper_line_and_the_whole_section():
    """Budget 2: the paper line at most 300 tokens for any paper (295 at the
    limit); the whole YOUR ADVISER section with a 160-character question,
    an 800-character paper, a paying adviser and the longer question line at
    most 410 (404)."""
    questions = [clean_quoted(raw, QUESTION_MAX)
                 for raw in (text_of(QUESTION_MAX, "Question"), '"' * 400)]
    for seed in SEEDS:
        st = settings(seed, adviser_paid=True, generals_paid=True)
        for nation in game_map(seed).nations:
            for question in questions:
                state = with_adviser(seed, nation.id, st, question, turn=59, appointed=10)
                state.nations[nation.id].adviser.question_turn = 58
                for paper in worst_papers():
                    text = build_briefing(
                        state, game_map(seed), CATALOG, st, nation.id,
                        paper_record(nation.id, paper, "An earlier question?"),
                        beliefs=beliefs_of(state, seed, st)).situation_text()
                    block = text.split("\nYOUR ADVISER")[1].split("\n\n")[0]
                    lines = ("YOUR ADVISER" + block).split("\n")
                    assert len(lines) == 3, lines
                    assert lines[0] == ("YOUR ADVISER (since turn 10; 4 points taken this "
                                        "turn before your builds)")
                    assert lines[1].startswith("question (turn 58; the paper below answers "
                                               "your earlier one): ")
                    assert tokens(lines[2]) <= PAPER_LINE, (seed, paper[:10])
                    assert tokens("\n".join(lines)) <= SECTION, (seed, paper[:10])


@pytest.mark.parametrize("paid", [False, True])
def test_the_adviser_s_texts(paid):
    """Budget 3: the adviser's static text at most 5,600 tokens (5,363 to
    5,458 in the draft), and with his situation at most 7,100 on turn 1 with
    a question and a last paper at their limits (6,694 to 6,921 free, 48 more
    paying)."""
    question = text_of(QUESTION_MAX, "Question")
    paper = text_of(PAPER_MAX, "Paper")
    for seed in SEEDS:
        st = settings(seed, adviser_paid=paid)
        for nation in game_map(seed).nations:
            state = with_adviser(seed, nation.id, st, question)
            b = build_adviser_briefing(state, game_map(seed), CATALOG, st, nation.id,
                                       paper_record(nation.id, paper, question),
                                       beliefs=beliefs_of(state, seed, st))
            assert b.situation["adviser"]["last"]["paper"] == paper
            assert tokens(b.static_text()) <= ADVISER_STATIC, (seed, nation.id)
            assert tokens(b.static_text(), b.situation_text()) <= ADVISER_TOTAL, (seed,
                                                                                    nation.id)


def test_a_general_s_texts_are_stage_a_s():
    """Budget 4: for the same state a general's two texts (and dicts) are
    the stage A game's, whether or not his nation has an adviser."""
    for seed in SEEDS:
        stage_a = settings(seed, seat=False, generals_paid=True)
        st = settings(seed, adviser_paid=True, generals_paid=True)
        gm = game_map(seed)
        for nation in gm.nations:
            state = initial_state(gm, CATALOG, st)
            for unit in state.units_of(nation.id)[:6]:
                unit.general = "g1"
            state.nations[nation.id].generals = {"g1": General("Voss", "Hold the line.", 0, 0)}
            state.next_general_seq = 2
            with_one = state.copy()
            with_one.nations[nation.id].adviser = Adviser("Where is the enemy weakest?", 0, 0)
            beliefs = beliefs_of(state, seed, st)
            was = build_general_briefing(state, gm, CATALOG, stage_a, nation.id, "g1", None,
                                         beliefs)
            for s in (state, with_one):
                new = build_general_briefing(s, gm, CATALOG, st, nation.id, "g1", None, beliefs)
                assert new.static_text() == was.static_text(), (seed, nation.id)
                assert new.situation_text() == was.situation_text(), (seed, nation.id)
                assert new.static == was.static and new.situation == was.situation


def test_static_texts_do_not_depend_on_the_state():
    """Budget 5: the adviser's static text is the same bytes on every turn,
    and the leader's is too."""
    for seed in (1, 2, 3):
        st = settings(seed, adviser_paid=True, generals_paid=True)
        gm = game_map(seed)
        for nation in gm.nations:
            first = with_adviser(seed, nation.id, st, "Where is the enemy weakest?", 0, 0)
            later = with_adviser(seed, nation.id, st, "Is the capital safe?", 17, 3)
            later.nations[nation.id].production_points = 0
            none = initial_state(gm, CATALOG, st)
            last = paper_record(nation.id, "Hold.", "Where is the enemy weakest?")
            advisers = {build_adviser_briefing(s, gm, CATALOG, st, nation.id, r).static_text()
                        for s, r in ((first, None), (later, last))}
            leaders = {build_briefing(s, gm, CATALOG, st, nation.id, r).static_text()
                       for s, r in ((first, None), (later, last), (none, None))}
            assert len(advisers) == 1 and len(leaders) == 1
