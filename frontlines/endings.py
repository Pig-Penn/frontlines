"""Collapse and structured peace: the rules and the names (docs/contracts.md
section 18.3).

Pure functions, no randomness and no files. This module imports ``model``
only, so ``orders.py`` can use ``normalize_peace`` without a cycle. The texts
that show these things live with their readers (the briefing, the command
line, the viewer).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

from .model import Catalog, GameMap, GameState

PEACE_VALUES = ("offer_peace", "offer_surrender", "accept")   # the orders' values
PEACE_NONE = "none"                                           # the schema's "nothing"
OFFER_KIND = {"offer_peace": "peace", "offer_surrender": "surrender"}
OUTCOME_TYPES = ("collapse", "mutual_collapse", "peace", "surrender")
QUIET_SHOWN_FROM = 3          # the quiet count shows in ENDINGS from this value

_SEPARATORS = re.compile(r"[ \-]+")


@dataclass(frozen=True)
class Agreement:
    kind: str                 # "peace" | "surrender"
    by: str | None            # whose offer was taken (the surrendering nation for
                              # "surrender"); None when both offered peace this turn
                              # or both surrenders were accepted
    winner: str | None        # the nation that accepted a surrender; None for peace


def collapse_limit(game_map: GameMap, catalog: Catalog) -> int:
    """The most regions a nation may hold and still have its clock run:
    ``max(1, floor(round(regions * share, 9)))``. Sea zones do not count."""
    share = catalog.rule("collapse_region_share")
    return max(1, math.floor(round(len(game_map.regions) * share, 9)))


def regions_held(state: GameState, nation_id: str) -> int:
    """The number of regions whose owner is the nation."""
    return sum(1 for owner in state.owners.values() if owner == nation_id)


def clocks_after(state: GameState, game_map: GameMap, catalog: Catalog,
                 before: dict[str, int]) -> dict[str, int]:
    """Each nation's clock after the turn: one more when it holds the limit
    or fewer regions in ``state`` (the state after the turn's captures), else
    0. Nations sorted."""
    limit = collapse_limit(game_map, catalog)
    return {nation_id: (before[nation_id] + 1
                        if regions_held(state, nation_id) <= limit else 0)
            for nation_id in sorted(before)}


def collapsed(clocks: dict[str, int], catalog: Catalog) -> tuple[str, ...]:
    """The nations whose clock has reached ``collapse_turns``, sorted."""
    turns = catalog.rule("collapse_turns")
    return tuple(nation_id for nation_id in sorted(clocks)
                 if clocks[nation_id] >= turns)


def normalize_peace(value: object) -> str | None:
    """An orders value as one of ``PEACE_VALUES``, or ``None`` for nothing.
    Strings are stripped, lower-cased and have each run of spaces or hyphens
    made one ``_``. Anything else raises ``ValueError``."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"not a peace value: {value!r}")
    text = _SEPARATORS.sub("_", value.strip().lower())
    if text in ("", PEACE_NONE):
        return None
    if text in PEACE_VALUES:
        return text
    raise ValueError(f"not a peace value: {value!r}")


def agreement(state: GameState, peace: Mapping[str, str | None]) -> Agreement | None:
    """The agreement the turn's validated ``peace`` values make with the
    standing offers ``state.peace_offers``, or ``None`` (18.3). A nation that
    sent nothing or missed its deadline has ``None``."""
    standing = state.peace_offers or {}
    nations = sorted(state.nations)
    if len(nations) != 2:
        return None
    sent = {nation_id: peace.get(nation_id) for nation_id in nations}
    # 1. Surrender: a standing surrender taken by the other's accept.
    for a, b in (nations, nations[::-1]):
        if standing.get(b) == "surrender" and sent[a] == "accept":
            if standing.get(a) == "surrender" and sent[b] == "accept":
                return Agreement("peace", None, None)
            return Agreement("surrender", b, a)
    # 2. Peace: a standing peace answered by accept or offer_peace.
    for a, b in (nations, nations[::-1]):
        if standing.get(b) == "peace" and sent[a] in ("accept", "offer_peace"):
            return Agreement("peace", b, None)
    # 3. Both offer peace in the same turn.
    if all(sent[nation_id] == "offer_peace" for nation_id in nations):
        return Agreement("peace", None, None)
    return None


def new_offers(peace: Mapping[str, str | None]) -> dict[str, str]:
    """The offers the turn's values make: ``{nation: "peace" | "surrender"}``,
    nations sorted."""
    return {nation_id: OFFER_KIND[peace[nation_id]] for nation_id in sorted(peace)
            if peace[nation_id] in OFFER_KIND}
