"""Generals and command points (docs/contracts.md 17.3).

Pure functions: no randomness, no files, no clock. This module imports
``model`` only, so the engine, validation, the briefing and the runner can all
use it and agree on who is called, who is charged and what is left to spend.

- **Command is in play** when ``settings.command`` is on; a nation **has a
  staff** when command is in play and its id is in ``command_nations``; it
  **pays upkeep** when it has a staff and its id is in ``command_paid``.
- ``payable`` and ``upkeep`` are always called on the state the turn starts
  from: the points read are the ones the nation holds before anything of the
  turn is applied, and the oldest generals are paid first.
- ``named_regions`` finds the regions a directive names, by id or by name;
  ``area`` is what a general sees: the regions within ``general_view_steps``
  of his units, plus each named region and its neighbours.

Choices made where 17.3 leaves room:

- A name is trimmed of all surrounding whitespace (``str.strip``), as
  ``find_general`` trims a reference. Its "digit" is an ASCII digit ``0`` to
  ``9``; its letters are anything ``str.isalpha`` accepts. A name reads as an
  id when it is ``g`` or ``G`` followed by one or more ASCII digits.
- ``clean_line`` removes the characters ``workspace.clean_text`` removes
  (control characters but newline and tab, lone surrogates), then folds every
  run of whitespace (``str.split``) into one space.

Stage B (the standing adviser, contracts 17.19):

- A nation **has an adviser seat** when it has a staff and its id is in
  ``adviser_nations``; its **adviser pays** when it has the seat and its id is
  in ``adviser_paid``.
- ``clean_quoted`` is ``clean_line`` cut so that the text written as a JSON
  string (each ``"`` and ``\\`` counted twice) is at most ``limit``.
- ``adviser_called``: the generals are paid first, the adviser last, from the
  points held at the start of the turn. ``upkeep`` now counts the whole staff:
  the generals' share plus ``adviser_upkeep``.
"""

from __future__ import annotations

import re
import unicodedata

from .model import Catalog, GameMap, GameState, General, Settings, Unit, general_sort_key

NAME_MAX_CHARS = 24

_NAME_PUNCTUATION = "-'."
_LOOKS_LIKE_ID = re.compile(r"[gG][0-9]+")
_SHOW = 40          # longest piece of a bad name quoted back in a reason


# ---------------------------------------------------------------------------
# Who has a staff
# ---------------------------------------------------------------------------

def uses_command(settings: Settings) -> bool:
    """Whether command is in play (contracts 17)."""
    return bool(settings.command)


def has_staff(settings: Settings, nation_id: str) -> bool:
    """Whether the nation has a staff: command in play and the nation named in
    ``command_nations``."""
    return uses_command(settings) and nation_id in settings.command_nations


def pays_upkeep(settings: Settings, nation_id: str) -> bool:
    """Whether the nation's generals cost it upkeep each turn."""
    return has_staff(settings, nation_id) and nation_id in settings.command_paid


def has_adviser_seat(settings: Settings, nation_id: str) -> bool:
    """Whether the nation has an adviser seat (17.16): a staff, and the nation
    named in ``adviser_nations``."""
    return has_staff(settings, nation_id) and nation_id in settings.adviser_nations


def adviser_pays(settings: Settings, nation_id: str) -> bool:
    """Whether the nation's adviser costs it upkeep each turn."""
    return has_adviser_seat(settings, nation_id) and nation_id in settings.adviser_paid


# ---------------------------------------------------------------------------
# Names and lines of text
# ---------------------------------------------------------------------------

def _show(text: str) -> str:
    """A name quoted safely and cut short, for a reason sentence."""
    cut = text if len(text) <= _SHOW else text[:_SHOW] + "..."
    shown = "".join(ch if ch.isprintable() and unicodedata.category(ch) != "Cs"
                    else f"\\u{ord(ch):04x}" for ch in cut)
    return '"' + shown.replace('"', "'") + '"'


def check_general_name(name: object) -> str:
    """The trimmed name, or ValueError saying what is wrong with it."""
    if not isinstance(name, str):
        raise ValueError("a general's name must be a string")
    trimmed = name.strip()
    if not trimmed:
        raise ValueError("a general's name must not be empty")
    if len(trimmed) > NAME_MAX_CHARS:
        raise ValueError(f"the name {_show(trimmed)} is {len(trimmed)} characters long; "
                         f"a general's name has at most {NAME_MAX_CHARS}")
    for ch in trimmed:
        if not (ch.isalpha() or "0" <= ch <= "9" or ch == " " or ch in _NAME_PUNCTUATION):
            raise ValueError(f"the name {_show(trimmed)} has characters that are not "
                             "allowed; use only letters, digits, spaces and - ' .")
    if not trimmed[0].isalpha():
        raise ValueError(f"the name {_show(trimmed)} must start with a letter")
    if _LOOKS_LIKE_ID.fullmatch(trimmed):
        raise ValueError(f"the name {_show(trimmed)} reads as a general's id; "
                         "give a name such as Voss")
    return trimmed


def clean_line(text: object, limit: int) -> str:
    """A directive or a report as it is kept: control characters and lone
    surrogates removed, whitespace folded to single spaces, the ends trimmed,
    cut to ``limit`` characters and trimmed again. ValueError if not a string."""
    if not isinstance(text, str):
        raise ValueError("a directive or a report must be a string")
    kept = "".join(ch for ch in text
                   if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cs"))
    folded = " ".join(kept.split())
    return folded[:max(0, limit)].strip()


def clean_quoted(text: object, limit: int) -> str:
    """A question or a paper as it is kept (17.19): ``clean_line`` without its
    cut, then the longest prefix whose length, counting each ``"`` and each
    ``\\`` twice, is at most ``limit``, then trimmed. ValueError if not a
    string."""
    if not isinstance(text, str):
        raise ValueError("a question or a paper must be a string")
    folded = clean_line(text, len(text))
    budget = max(0, limit)
    used = 0
    end = 0
    for ch in folded:
        width = 2 if ch in '"\\' else 1
        if used + width > budget:
            break
        used += width
        end += 1
    return folded[:end].strip()


def find_general(generals: dict[str, General] | None, ref: str) -> str | None:
    """The id of the general that ``ref`` means, or None: ``ref`` trimmed is
    one of the ids, or equals one general's name ignoring case."""
    if not generals or not isinstance(ref, str):
        return None
    wanted = ref.strip()
    if wanted in generals:
        return wanted
    folded = wanted.casefold()
    for general_id in sorted(generals, key=general_sort_key):
        if generals[general_id].name.casefold() == folded:
            return general_id
    return None


# ---------------------------------------------------------------------------
# Units, upkeep and who is called
# ---------------------------------------------------------------------------

def units_of(state: GameState, nation_id: str, general_id: str) -> list[Unit]:
    """His units, by id."""
    return [unit for unit in state.units_of(nation_id) if unit.general == general_id]


def payable(state: GameState, catalog: Catalog, settings: Settings,
            nation_id: str) -> list[str]:
    """The generals who are called and charged this turn, by id: those who
    command a unit, the oldest first as far as the nation's points at the
    start of the turn pay for them (all of them when it does not pay)."""
    if not has_staff(settings, nation_id):
        return []
    nation = state.nations.get(nation_id)
    if nation is None or not nation.generals:
        return []
    commanding = {unit.general for unit in state.units.values()
                  if unit.nation == nation_id and unit.general is not None}
    candidates = [general_id for general_id in sorted(nation.generals, key=general_sort_key)
                  if general_id in commanding]
    cost = int(catalog.rule("general_upkeep"))
    if not pays_upkeep(settings, nation_id) or cost <= 0:
        return candidates
    return candidates[:max(0, nation.production_points) // cost]


def _generals_upkeep(state: GameState, catalog: Catalog, settings: Settings,
                     nation_id: str) -> int:
    """The points ``payable`` will cost the nation this turn (stage A's
    ``upkeep``)."""
    if not pays_upkeep(settings, nation_id):
        return 0
    return len(payable(state, catalog, settings, nation_id)) * int(
        catalog.rule("general_upkeep"))


def adviser_called(state: GameState, catalog: Catalog, settings: Settings,
                   nation_id: str) -> bool:
    """Whether the nation's adviser is asked (and, if he pays, charged) this
    turn (17.19): he must exist; a free adviser, or one whose upkeep rule is
    0, is always called; a paying one when the points held at the start of
    the turn, less what the generals cost first, still cover his rule."""
    if not has_adviser_seat(settings, nation_id):
        return False
    nation = state.nations.get(nation_id)
    if nation is None or nation.adviser is None:
        return False
    cost = int(catalog.rule("adviser_upkeep"))
    if not adviser_pays(settings, nation_id) or cost <= 0:
        return True
    left = max(0, nation.production_points) - _generals_upkeep(
        state, catalog, settings, nation_id)
    return left >= cost


def adviser_upkeep(state: GameState, catalog: Catalog, settings: Settings,
                   nation_id: str) -> int:
    """The points the adviser will cost the nation this turn: the rule when
    he pays and is called, else 0."""
    if not adviser_pays(settings, nation_id):
        return 0
    if not adviser_called(state, catalog, settings, nation_id):
        return 0
    return int(catalog.rule("adviser_upkeep"))


def upkeep(state: GameState, catalog: Catalog, settings: Settings,
           nation_id: str) -> int:
    """The points the whole staff will cost the nation this turn: what the
    generals of ``payable`` cost when they pay, plus ``adviser_upkeep``
    (17.19). For a nation without an adviser it is stage A's."""
    return (_generals_upkeep(state, catalog, settings, nation_id)
            + adviser_upkeep(state, catalog, settings, nation_id))


# ---------------------------------------------------------------------------
# What a general sees
# ---------------------------------------------------------------------------

_LETTER_BEFORE = r"(?<![^\W\d_])"     # no letter directly before
_LETTER_AFTER = r"(?![^\W\d_])"       # no letter directly after


def named_regions(game_map: GameMap, text: str) -> list[str]:
    """The regions a directive names, in region id order: by id as a whole
    word, or by name with no letter directly before or after it, in any case."""
    if not isinstance(text, str) or not text:
        return []
    found = []
    for region_id in sorted(game_map.regions):
        by_id = re.compile(r"(?<!\w)" + re.escape(region_id) + r"(?!\w)", re.IGNORECASE)
        name = game_map.regions[region_id].name
        by_name = re.compile(_LETTER_BEFORE + re.escape(name) + _LETTER_AFTER,
                             re.IGNORECASE) if name else None
        if by_id.search(text) or (by_name is not None and by_name.search(text)):
            found.append(region_id)
    return found


def area(state: GameState, game_map: GameMap, catalog: Catalog,
         nation_id: str, general_id: str) -> list[str]:
    """The regions the general sees, in region id order: every region within
    ``general_view_steps`` steps of a region one of his units stands in, plus
    every region his directive names and each neighbour of such a region."""
    nation = state.nations.get(nation_id)
    if nation is None or not nation.generals or general_id not in nation.generals:
        raise ValueError(f"'{nation_id}' has no general '{general_id}'")
    steps = int(catalog.rule("general_view_steps"))
    seen = {unit.region for unit in units_of(state, nation_id, general_id)
            if unit.region in game_map.regions}
    frontier = sorted(seen)
    for _ in range(steps):
        reached = []
        for region_id in frontier:
            for neighbor in game_map.regions[region_id].neighbors:
                if neighbor in game_map.regions and neighbor not in seen:
                    seen.add(neighbor)
                    reached.append(neighbor)
        if not reached:
            break
        frontier = sorted(reached)
    for region_id in named_regions(game_map, nation.generals[general_id].directive):
        seen.add(region_id)
        seen.update(neighbor for neighbor in game_map.regions[region_id].neighbors
                    if neighbor in game_map.regions)
    return sorted(seen)
