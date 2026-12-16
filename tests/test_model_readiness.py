"""What the first model games changed in a leader's situation text
(docs/contracts.md 20): blocked builds in one line, and peace for a side that
is losing."""

from __future__ import annotations

import math
from dataclasses import replace
from functools import lru_cache

from frontlines.briefing import build_adviser_briefing, build_briefing
from frontlines.fog import update_beliefs
from frontlines.leaders.local import CHARS_PER_TOKEN
from frontlines.mapgen import generate_map
from frontlines.model import Adviser, BuildItem, Settings, load_default_catalog
from frontlines.setup import initial_state

CATALOG = load_default_catalog()


@lru_cache(maxsize=None)
def game_map(seed: int):
    return generate_map(seed, 30, geography=True, economy=True, navy=True)


def settings(seed: int = 1, **changes) -> Settings:
    ids = tuple(sorted(nation.id for nation in game_map(seed).nations))
    return replace(Settings(seed=seed, fog=True, memory=True, economy=True, supply=True,
                            tech=True, navy=True, command=True, command_nations=ids,
                            adviser_nations=ids, collapse=True, peace=True, designs=True),
                   **changes)


def scene(seed: int = 1, **changes):
    """The default game's first state, the nation whose id sorts first and the
    other one."""
    st = settings(seed, **changes)
    return (st, initial_state(game_map(seed), CATALOG, st),
            *sorted(nation.id for nation in game_map(seed).nations))


def text_of(state, st: Settings, nation: str, record=None, build=build_briefing) -> str:
    gm = game_map(st.seed)
    beliefs = update_beliefs(None, state, gm, CATALOG.for_settings(st), st, [])
    return build(state, gm, CATALOG, st, nation, record, beliefs=beliefs).situation_text()


def line_with(text: str, start: str) -> str | None:
    found = [line for line in text.split("\n") if line.startswith(start)]
    assert len(found) <= 1
    return found[0] if found else None


def tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


# ---------------------------------------------------------------------------
# 20.1 blocked builds
# ---------------------------------------------------------------------------

def queue_of(text: str) -> list[str]:
    return text.split("YOUR BUILD QUEUE\n")[1].split("\n\n")[0].split("\n")


def test_the_queue_groups_builds_and_says_what_a_due_one_waits_for():
    st, state, a, _ = scene()
    gm = game_map(1)
    city = gm.nation(a).capital
    where, room = f"{city} {gm.regions[city].name}", gm.regions[city].capacity
    elsewhere = next(rid for rid in sorted(state.owners) if state.owners[rid] == a and rid != city)
    units = list(state.units_of(a))
    for index, unit in enumerate(units):
        unit.region = city if index < room - 1 else elsewhere       # one place free

    def queue(*items):
        state.build_queue = [BuildItem(a, unit_type, city, left) for unit_type, left in items]
        return queue_of(text_of(state, st, a))

    ready = state.turn + 2
    assert queue(("infantry", 2), ("tank", 2), ("infantry", 2)) == [
        f"- 2 infantry in {where}: appear at the end of turn {ready}",
        f"- tank in {where}: appears at the end of turn {ready}"]
    assert queue(("infantry", 0)) == [
        f"- infantry in {where}: due, waiting for room (tries again at the end of this turn)"]
    units[room - 1].region = city                       # the last place taken
    full = (f"due, but the city is full ({room} of {room} units): move units out. "
            "More builds here only wait too.")
    assert queue(("infantry", 0), ("infantry", 0), ("infantry", 2), ("infantry", 0)) == [
        f"- 3 infantry in {where}: {full}",
        f"- infantry in {where}: appears at the end of turn {ready}"]
    assert queue(("infantry", 0)) == [f"- infantry in {where}: {full}"]
    assert queue() == ["empty"]


def test_a_due_build_in_a_pocket_waits_for_supply_not_for_room():
    st, state, a, _ = scene()
    gm = game_map(1)
    capital = gm.nation(a).capital
    rid = next(r for r, owner in sorted(state.owners.items())
               if owner == a and r != capital and r not in gm.regions[capital].neighbors)
    state.build_queue = [BuildItem(a, "infantry", rid, 0)] * 2
    for other in gm.regions:                  # only the capital and this region stay
        if state.owners[other] == a and other not in (rid, capital):
            state.owners[other] = gm.enemy_of(a)
    assert queue_of(text_of(state, st, a)) == [
        f"- 2 infantry in {rid} {gm.regions[rid].name}: due, waiting: the region is cut off"]


def test_waiting_builds_share_one_event_line():
    st, state, a, _ = scene()
    state.turn = 1
    city = game_map(1).nation(a).capital
    where = f"{city} {game_map(1).regions[city].name}"

    def delayed(unit_type, reason):
        return {"type": "build_delayed", "nation": a, "unit_type": unit_type, "region": city,
                "reason": reason}

    record = {"events": [delayed("infantry", "capacity"), delayed("tank", "capacity"),
                         delayed("infantry", "capacity"), delayed("infantry", "cut_off"),
                         delayed("infantry", "cut_off")],
              "rejections": {}, "leaders": {}, "generals": {}, "advisers": {}}
    text = text_of(state, st, a, record)
    assert text.split("Events:\n")[1].split("\n")[:3] == [
        f"- Your 2 infantry in {where} are due but the city is full; they wait.",
        f"- Your tank in {where} is due but the city is full; it waits.",
        f"- Your 2 infantry in {where} wait: {city} is cut off."]


# ---------------------------------------------------------------------------
# 20.3 peace for a side that is losing
# ---------------------------------------------------------------------------

def test_a_losing_side_is_told_it_may_offer_peace():
    st, state, a, b = scene()
    capital = game_map(1).nation(a).capital

    def hold(count: int) -> None:
        for rid in state.owners:
            state.owners[rid] = b
        for rid in [capital, *(r for r in state.owners if r != capital)][:count]:
            state.owners[rid] = a

    def shown() -> str | None:
        return line_with(text_of(state, st, a), "- You hold")

    earliest = CATALOG.rule("peace_earliest_turn")
    state.turn = earliest - 1                      # the briefing is for the next turn
    hold(11)
    expected = '- You hold 11 of 30 regions and are behind; "peace": "offer_peace" proposes a draw.'
    assert shown() == expected and tokens(expected + "\n") <= 40
    assert "ENDINGS\n" + expected in text_of(state, st, a)
    state.nations[a].adviser = Adviser("Where?", 0, 0)          # the leader's alone
    assert "and are behind" not in text_of(state, st, a, build=build_adviser_briefing)
    state.nations[a].adviser = None
    hold(12)                                       # 40% is not less than 40%
    assert shown() is None
    hold(11)
    for offers in ({a: "peace"}, {b: "peace"}, {b: "surrender"}):
        state.peace_offers = offers
        assert shown() is None
    state.peace_offers = {}
    state.turn = earliest - 2
    assert shown() is None
    st = settings(peace=False)
    state.turn, state.peace_offers = earliest, None
    assert shown() is None
