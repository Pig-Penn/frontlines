"""The five budgets of docs/contracts.md 19.7, measured as 18.7's are (the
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
from frontlines.model import (
    ADVISER_RULE_DEFAULTS,
    Adviser,
    Design,
    General,
    Settings,
    load_default_catalog,
)
from frontlines.setup import initial_state

CATALOG = load_default_catalog()
SEEDS = range(1, 31)
QUESTION_MAX = ADVISER_RULE_DEFAULTS["question_max_chars"]
PAPER_MAX = ADVISER_RULE_DEFAULTS["paper_max_chars"]
# 19.7's budgets.
LEADER_ADDED = 400
DESIGN_SECTIONS = 200
ADVISER_STATIC = 5900
ADVISER_TOTAL = 7600
GENERAL_DESIGNS = 160
# 17.9's budget 3, which a general's turn-1 texts keep.
GENERAL_TOTAL = 4000


def tokens(*texts: str) -> int:
    return math.ceil(sum(len(text) for text in texts) / CHARS_PER_TOKEN)


def tools_json(static: dict) -> str:
    """The tool definitions the Ollama leader sends with this static (memory
    on), as test_endings_briefing_budget measures them."""
    return json.dumps([{"type": "function",
                        "function": {"name": spec["name"], "description": spec["description"],
                                     "parameters": spec["input_schema"]}}
                       for spec in specs_for(static)])


@lru_cache(maxsize=None)
def game_map(seed: int):
    return generate_map(seed, 30, geography=True, economy=True, navy=True)


def settings(seed: int, designs: bool = True, adviser_paid: bool = False) -> Settings:
    """Every rule on, both nations with a staff and an adviser seat, collapse
    and peace on; designs as given."""
    ids = tuple(sorted(nation.id for nation in game_map(seed).nations))
    return Settings(seed=seed, fog=True, memory=True, economy=True, supply=True, tech=True,
                    navy=True, command=True, command_nations=ids, adviser_nations=ids,
                    adviser_paid=ids if adviser_paid else (), collapse=True, peace=True,
                    designs=designs)


def beliefs_of(state, seed, st):
    return update_beliefs(None, state, game_map(seed), CATALOG.for_settings(st), st, [])


def leader(state, seed: int, st: Settings, nation_id: str, record=None, beliefs=None):
    return build_briefing(state, game_map(seed), CATALOG, st, nation_id, record,
                          beliefs=beliefs if beliefs is not None else beliefs_of(state, seed, st))


def test_a_leader_on_turn_1():
    """Budget 1: static text, situation text and tool definitions together at
    most 400 tokens more than with designs off (396 to 397 measured from the
    draft and as built: static 239 to 240, tools 157, situation 0)."""
    added = []
    for seed in SEEDS:
        on, off = settings(seed), settings(seed, designs=False)
        for nation in game_map(seed).nations:
            texts = []
            for st in (on, off):
                b = leader(initial_state(game_map(seed), CATALOG, st), seed, st, nation.id)
                texts.append(tokens(b.static_text(), b.situation_text(), tools_json(b.static)))
            added.append(texts[0] - texts[1])
    assert 0 < min(added) and max(added) <= LEADER_ADDED, (min(added), max(added))


# Three 24-character names (the most a name may have).
LONG_NAMES = ("Abcdefghijk Lmnopqrstuva", "Abcdefghijk Lmnopqrstuvb", "Abcdefghijk Lmnopqrstuvc")
SHORT_NAMES = ("Assault tank", "Fortress infantry", "Assault infantry")


def worst_designs(nation_id: str, names=LONG_NAMES) -> dict[str, Design]:
    """Three designs in use on medium_tank, with two-digit ids and stats."""
    return {f"{nation_id}_d{10 + i}": Design(name=name, base="medium_tank", attack=15,
                                             defense=1, speed=2, max_strength=14, cost=38,
                                             turn=10 + i)
            for i, name in enumerate(names)}


def with_designs(state, seed: int, st: Settings, nation_id: str, names=LONG_NAMES):
    """``state`` with three designs a side and the enemy's three seen by
    ``nation_id``; returns the beliefs."""
    enemy = game_map(seed).enemy_of(nation_id)
    state.nations[nation_id].designs = worst_designs(nation_id, names)
    state.nations[enemy].designs = worst_designs(enemy, names)
    beliefs = beliefs_of(state, seed, st)
    beliefs[nation_id]["enemy_designs"] = [
        {"id": did, "name": d.name, "base": d.base, "attack": d.attack, "defense": d.defense,
         "speed": d.speed, "max_strength": d.max_strength, "seen_turn": 1}
        for did, d in state.nations[enemy].designs.items()]
    return beliefs


def sections_tokens(text: str) -> int:
    """YOUR DESIGNS and ENEMY DESIGNS SEEN with their blank lines."""
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith("YOUR DESIGNS ("))
    second = next(i for i, line in enumerate(lines) if line.startswith("ENEMY DESIGNS SEEN ("))
    end = lines.index("", second)
    assert end - start == 9
    return tokens("\n".join(lines[start:end + 1]) + "\n")


@pytest.mark.parametrize("names, most", [(LONG_NAMES, DESIGN_SECTIONS), (SHORT_NAMES, 175)])
def test_the_design_sections(names, most):
    """Budget 2: the two sections with three designs each at most 200 tokens
    with three 24-character names and ids of two digits (187 measured from
    the draft); with ordinary names well under it (162 on the draft)."""
    sizes = []
    for seed in SEEDS:
        st = settings(seed)
        for nation in game_map(seed).nations:
            state = initial_state(game_map(seed), CATALOG, st)
            state.turn = 12
            beliefs = with_designs(state, seed, st, nation.id, names)
            sizes.append(sections_tokens(leader(state, seed, st, nation.id,
                                                beliefs=beliefs).situation_text()))
    assert max(sizes) <= most, max(sizes)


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
    """Budget 3: the adviser's static text at most 5,900 tokens (5,743 to
    5,839 measured from the draft), and with his situation on turn 2, a
    question and a last paper at their limits and both design sections at
    budget 2's worst, at most 7,600 (7,231 to 7,506)."""
    question = text_of(QUESTION_MAX, "Question")
    paper = text_of(PAPER_MAX, "Paper")
    for seed in SEEDS:
        st = settings(seed, adviser_paid=paid)
        for nation in game_map(seed).nations:
            state = initial_state(game_map(seed), CATALOG, st)
            state.turn = 1
            state.nations[nation.id].adviser = Adviser(question, 0, 0)
            beliefs = with_designs(state, seed, st, nation.id)
            b = build_adviser_briefing(state, game_map(seed), CATALOG, st, nation.id,
                                       paper_record(nation.id, paper, question),
                                       beliefs=beliefs)
            assert b.situation["adviser"]["last"]["paper"] == paper
            assert "DESIGNS" in b.static_text().split("\n")
            assert sections_tokens(b.situation_text()) > 180
            assert tokens(b.static_text()) <= ADVISER_STATIC, (seed, nation.id)
            assert tokens(b.static_text(), b.situation_text()) <= ADVISER_TOTAL, (seed,
                                                                                    nation.id)


def with_general(state, nation_id: str):
    for unit in state.units_of(nation_id)[:6]:
        unit.general = "g1"
    state.nations[nation_id].generals = {"g1": General("Voss", "Hold the line.", 0, 0)}
    state.next_general_seq = 2


def test_a_general_s_texts_on_turn_1_are_stage_a_s():
    """Budget 4, first half: on turn 1 (no design exists) a general's two
    texts and dicts are stage A's, so 17.9's budget 3 holds unchanged."""
    for seed in SEEDS:
        gm = game_map(seed)
        st, off = settings(seed), settings(seed, designs=False)
        for nation in gm.nations:
            state = initial_state(gm, CATALOG, st)
            with_general(state, nation.id)
            beliefs = beliefs_of(state, seed, st)
            new = build_general_briefing(state, gm, CATALOG, st, nation.id, "g1", None, beliefs)
            was = build_general_briefing(state, gm, CATALOG, off, nation.id, "g1", None,
                                         beliefs)
            assert new.static_text() == was.static_text(), (seed, nation.id)
            assert new.situation_text() == was.situation_text(), (seed, nation.id)
            assert new.static == was.static and new.situation == was.situation
            assert tokens(new.static_text(), new.situation_text()) <= GENERAL_TOTAL


def general_designs_tokens(seed: int, nation_id: str, names=LONG_NAMES) -> int:
    """A general's DESIGNS section with six designs: three of his units of
    his nation's designs, and three enemy units of the enemy's, seen in a
    region he sees."""
    gm = game_map(seed)
    st = settings(seed)
    enemy = gm.enemy_of(nation_id)
    state = initial_state(gm, CATALOG, st)
    state.turn = 12
    with_general(state, nation_id)
    state.nations[nation_id].designs = worst_designs(nation_id, names)
    state.nations[enemy].designs = worst_designs(enemy, names)
    mine = [u for u in state.units_of(nation_id) if u.general == "g1"]
    theirs = state.units_of(enemy)
    for unit, did in zip(mine, state.nations[nation_id].designs):
        unit.type = did
    for unit, did in zip(theirs, state.nations[enemy].designs):
        unit.type, unit.region = did, mine[0].region       # seen where his units stand
    beliefs = update_beliefs(None, state, gm, CATALOG.for_settings(st), st, [])
    b = build_general_briefing(state, gm, CATALOG, st, nation_id, "g1", None, beliefs)
    assert len(b.situation["designs"]) == 6
    lines = b.situation_text().split("\n")
    start = lines.index("DESIGNS (id name (base) attack defense speed max; the rest as the base)")
    end = lines.index("", start)
    return tokens("\n".join(lines[start:end + 1]) + "\n")


def test_a_general_s_designs_section():
    """Budget 4, second half: his DESIGNS section with six designs at most
    160 tokens with six 24-character names (160 measured from the draft,
    135 with ordinary names)."""
    sizes = [general_designs_tokens(seed, nation.id)
             for seed in SEEDS for nation in game_map(seed).nations]
    assert max(sizes) <= GENERAL_DESIGNS, max(sizes)
    assert general_designs_tokens(1, game_map(1).nations[0].id, SHORT_NAMES) < max(sizes)


def test_static_texts_do_not_depend_on_the_state():
    """Budget 5: the leader's and the adviser's static texts are the same
    bytes on every turn, with designs made, retired and seen. (Turns played
    through resolve_turn: test_designs_briefing.)"""
    for seed in (1, 2, 3):
        gm = game_map(seed)
        st = settings(seed, adviser_paid=True)
        for nation in gm.nations:
            enemy = gm.enemy_of(nation.id)
            first = initial_state(gm, CATALOG, st)
            later = initial_state(gm, CATALOG, st)
            later.turn = 17
            beliefs = with_designs(later, seed, st, nation.id)
            own = later.nations[nation.id].designs
            own[next(iter(own))] = replace(next(iter(own.values())), retired=15)
            later.nations[enemy].designs[f"{enemy}_d10"].retired = 16
            record = paper_record(nation.id, "Hold.", "Which design next?")
            record["events"] = [{"type": "design_retired", "nation": nation.id,
                                 "design": f"{nation.id}_d10"}]
            leaders, advisers = set(), set()
            for state, last, known in ((first, None, None), (later, record, beliefs)):
                state.nations[nation.id].adviser = Adviser("Which design next?", 0, 0)
                b = build_briefing(state, gm, CATALOG, st, nation.id, last, beliefs=known)
                leaders.add(b.static_text())
                advisers.add(build_adviser_briefing(state, gm, CATALOG, st, nation.id, last,
                                                    known).static_text())
            assert "ENEMY DESIGNS SEEN" in b.situation_text()
            assert len(leaders) == 1 and len(advisers) == 1
