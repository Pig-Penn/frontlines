"""Leader-designed units (docs/contracts.md 19.3).

Pure: no I/O, no randomness, standard library only. A nation may make up to
``design_max_live`` unit types of its own, each a variant of a land type it
can build, with its own attack, defense, speed, full strength and name inside
a point cap; everything else is the base's. Every point sum is kept in
**half-points** (``p2``, whole numbers), so nothing rounds.

- ``check`` prices the design a leader asks for, or raises ``ValueError``
  with 19.4's reason (name, base, stats, points). The live count and the fee
  are validation's (``orders.validate_orders``) and the engine's.
- ``with_designs`` is **the merged catalog**: the catalog's unit types, then
  every design of every nation as a ``UnitType`` (``unit_type``). Each entry
  point (validation, resolution, beliefs, the briefing's situation) merges
  once, on the state it reads; a lookup by a unit's or a queue item's type
  reads the merged catalog, a list of types shown to a reader the un-merged
  one. Without a design the catalog itself is returned, so a game without
  designs reads the very catalog it did in stage A.

Choices made where 19.3 leaves room:

- ``can_be_base`` also refuses an id of the design form, so a merged catalog
  passed by mistake still never offers a design as a base.
- ``DESIGN_ID``'s group 1 is any text here; that it names a nation of the
  state is checked where a state is at hand (``NationState.from_dict``
  with its key, ``with_designs`` taking each nation's own designs).
- A name "reads as an id" when it fullmatches ``DESIGN_ID`` ignoring case or
  equals a unit or ship type id of the catalog ignoring case.
"""

from __future__ import annotations

import math
from dataclasses import replace

from .command import _show as _show_name
from .model import (
    DESIGN_ID,
    Catalog,
    Design,
    GameState,
    Settings,
    TechState,
    UnitType,
    design_sort_key,
)
from .tech import requirement_unmet

__all__ = [
    "DESIGN_ID", "design_id", "next_design_id", "points2", "show_points",
    "base_points2", "cap2", "stat_cap", "strength_floor", "design_cost",
    "can_be_base", "check", "unit_type", "with_designs", "live", "by_number",
    "uses_designs", "is_design_id", "owner_of", "STATS",
]

# The four stats a design sets, in the order 19.4 checks them.
STATS = ("attack", "defense", "speed", "max_strength")
_KEYS = ("name", "base") + STATS
_NAME_PUNCTUATION = "-'."


def uses_designs(settings: Settings) -> bool:
    """Whether designs are in play: on, with the economy and tech."""
    return bool(settings.designs and settings.economy and settings.tech)


def design_id(nation_id: str, n: int) -> str:
    """``design_id("ardenia", 1)`` is ``"ardenia_d1"``."""
    return f"{nation_id}_d{n}"


def by_number(design_id: str) -> tuple[str, int]:
    """The sort key of a design id: its nation, then its number."""
    return design_sort_key(design_id)


def is_design_id(type_id: object) -> bool:
    """Whether ``type_id`` has the design form (any nation)."""
    return isinstance(type_id, str) and DESIGN_ID.fullmatch(type_id) is not None


def next_design_id(nation_id: str, designs: dict[str, Design] | None) -> str:
    """``<nation>_d<k+1>``, k the largest number among the nation's designs,
    retired ones included, so an id is never reused."""
    largest = 0
    for key in designs or {}:
        match = DESIGN_ID.fullmatch(key)
        if match is not None and match.group(1) == nation_id:
            largest = max(largest, int(match.group(2)))
    return design_id(nation_id, largest + 1)


def live(designs: dict[str, Design] | None) -> list[str]:
    """The ids of the designs not retired, by number."""
    return sorted((key for key, design in (designs or {}).items() if design.retired is None),
                  key=by_number)


def owner_of(state: GameState, type_id: str) -> str | None:
    """The nation whose design ``type_id`` is, or None."""
    for nation_id in sorted(state.nations):
        designs = state.nations[nation_id].designs
        if designs and type_id in designs:
            return nation_id
    return None


# ---------------------------------------------------------------------------
# Points
# ---------------------------------------------------------------------------

def points2(attack: int, defense: int, speed: int, max_strength: int,
            speed_points: int) -> int:
    """A design's points, doubled: ``2*attack + 2*defense + max_strength +
    2*speed_points*(speed - 1)``."""
    return 2 * attack + 2 * defense + max_strength + 2 * speed_points * (speed - 1)


def show_points(p2: int) -> str:
    """Half-points as the text shows them: 46 -> "23", 47 -> "23.5"."""
    return str(p2 // 2) if p2 % 2 == 0 else f"{p2 // 2}.5"


def _whole(value: float) -> int:
    return int(value)


def base_points2(base: UnitType, catalog: Catalog) -> int:
    """The base's own points, doubled."""
    return points2(_whole(base.attack), _whole(base.defense), base.speed,
                   _whole(base.max_strength), int(catalog.rule("design_speed_points")))


def _level(tech: dict[str, TechState] | None, field_id: str) -> int:
    if not tech or field_id not in tech:
        return 0
    return tech[field_id].level


def cap2(catalog: Catalog, tech: dict[str, TechState] | None, base: UnitType) -> int:
    """The most points (doubled) a design on ``base`` may have at these levels:
    the base's, plus ``design_points_per_level`` for each level of its field
    above what the base itself needs (nothing extra for a base with no field)."""
    extra = 0
    if base.tech_field is not None:
        above = _level(tech, base.tech_field) - base.requires.get(base.tech_field, 0)
        extra = 2 * int(catalog.rule("design_points_per_level")) * max(0, above)
    return base_points2(base, catalog) + extra


def stat_cap(catalog: Catalog, value: float) -> int:
    """The largest attack, defense or max strength a design may have where its
    base has ``value``: ``floor(value * design_stat_mult)``."""
    return math.floor(round(value * catalog.rule("design_stat_mult"), 9))


def strength_floor(base: UnitType) -> int:
    """The least max strength a design may have: half its base's, rounded up."""
    return (_whole(base.max_strength) + 1) // 2


def design_cost(base: UnitType, p2: int, base_p2: int) -> int:
    """The production points one unit of the design costs: the base's cost
    times its points over the base's, rounded up."""
    return (base.cost * p2 + base_p2 - 1) // base_p2


def can_be_base(catalog: Catalog, type_id: object) -> bool:
    """Whether a design may be made on ``type_id``: a land unit type of the
    un-merged catalog with whole attack, defense and max strength and speed
    1 or 2."""
    if not isinstance(type_id, str) or is_design_id(type_id):
        return False
    base = catalog.units.get(type_id)
    if base is None:
        return False
    return (all(float(value).is_integer()
                for value in (base.attack, base.defense, base.max_strength))
            and base.speed in (1, 2))


# ---------------------------------------------------------------------------
# Checking a design
# ---------------------------------------------------------------------------

def _num(value: float) -> str:
    """A catalog number as the reasons print it: 8 for 8 or 8.0, 1.5 for 1.5."""
    return str(int(value)) if float(value).is_integer() else repr(value)


def _check_name(catalog: Catalog, state: GameState, nation_id: str, name: object) -> str:
    if not isinstance(name, str):
        raise ValueError("a design's name must be a string")
    trimmed = name.strip()
    if not trimmed:
        raise ValueError("a design's name must not be empty")
    most = int(catalog.rule("design_name_max_chars"))
    if len(trimmed) > most:
        raise ValueError(f"the name {_show_name(trimmed)} is {len(trimmed)} characters "
                         f"long; a design's name has at most {most}")
    for ch in trimmed:
        if not (ch.isalpha() or "0" <= ch <= "9" or ch == " " or ch in _NAME_PUNCTUATION):
            raise ValueError(f"the name {_show_name(trimmed)} has characters that are not "
                             "allowed; use only letters, digits, spaces and - ' .")
    if not trimmed[0].isalpha():
        raise ValueError(f"the name {_show_name(trimmed)} must start with a letter")
    folded = trimmed.casefold()
    type_ids = {type_id.casefold() for type_id in list(catalog.units) + list(catalog.ships)}
    if DESIGN_ID.fullmatch(folded) or folded in type_ids:
        raise ValueError(f"the name {_show_name(trimmed)} reads as an id; give a name "
                         "such as Assault tank")
    nation = state.nations.get(nation_id)
    for design in ((nation.designs or {}).values() if nation is not None else ()):
        if design.name.casefold() == folded:
            raise ValueError(f"you already have a design named {_show_name(trimmed)}")
    return trimmed


def check(catalog: Catalog, state: GameState, nation_id: str, raw: dict) -> Design:
    """The design ``raw`` asks for, priced, with ``turn`` the turn being
    played (``state.turn + 1``) and not retired. ``ValueError`` with 19.4's
    reason for the first thing wrong, in the table's order: a missing key,
    the name, the base, its requirement, the stats, the points. Levels are
    ``state``'s. The live count and the fee are not checked here."""
    from .orders import _show       # orders imports this module

    if not isinstance(raw, dict):
        raise ValueError("a design must be an object with name, base, attack, defense, "
                         "speed and max_strength; it was ignored")
    item = dict(raw)
    if "max_strength" not in item and "max" in item:
        item["max_strength"] = item["max"]
    for key in _KEYS:
        if key not in item:
            raise ValueError("a design needs name, base, attack, defense, speed and "
                             f"max_strength; {key} is missing")
    name = _check_name(catalog, state, nation_id, item["name"])
    base_id = item["base"]
    if not can_be_base(catalog, base_id):
        bases = ", ".join(sorted(type_id for type_id in catalog.units
                                 if can_be_base(catalog, type_id)))
        raise ValueError(f"{_show(base_id)} is not a land unit type you can design from; "
                         f"the types are {bases}")
    base = catalog.units[base_id]
    nation = state.nations.get(nation_id)
    tech = nation.tech if nation is not None else None
    unmet = requirement_unmet(catalog, tech, base_id)
    if unmet is not None:
        field_id, needed = unmet
        raise ValueError(f"{base_id} needs {field_id} {needed} (you have {field_id} "
                         f"{_level(tech, field_id)})")
    stats: dict[str, int] = {}
    for key in STATS:
        value = item[key]
        whole = None
        if not isinstance(value, bool):
            if isinstance(value, int):
                whole = value
            elif (isinstance(value, float) and math.isfinite(value)
                  and value.is_integer()):
                whole = int(value)
        if whole is None:
            raise ValueError(f"{key} must be a whole number, got {_show(value)}")
        stats[key] = whole
    if stats["speed"] not in (1, 2):
        raise ValueError(f"speed must be 1 or 2, got {_show(stats['speed'])}")
    for key in ("attack", "defense"):
        if stats[key] < 1:
            raise ValueError(f"{key} must be at least 1, got {_show(stats[key])}")
    mult = _num(catalog.rule("design_stat_mult"))
    for key in ("attack", "defense", "max_strength"):
        most = stat_cap(catalog, getattr(base, key))
        if stats[key] > most:
            raise ValueError(f"{key} {_show(stats[key])} is above {most}, {mult} times "
                             f"{base_id}'s {_num(getattr(base, key))}")
    least = strength_floor(base)
    if stats["max_strength"] < least:
        raise ValueError(f"max_strength {_show(stats['max_strength'])} is below {least}, "
                         f"half of {base_id}'s {_num(base.max_strength)}")
    p2 = points2(stats["attack"], stats["defense"], stats["speed"], stats["max_strength"],
                 int(catalog.rule("design_speed_points")))
    allowed = cap2(catalog, tech, base)
    if p2 > allowed:
        raise ValueError(f"the design has {show_points(p2)} points; on {base_id} you may "
                         f"spend at most {show_points(allowed)} now")
    return Design(name=name, base=base_id, attack=stats["attack"], defense=stats["defense"],
                  speed=stats["speed"], max_strength=stats["max_strength"],
                  cost=design_cost(base, p2, base_points2(base, catalog)),
                  turn=state.turn + 1, retired=None)


# ---------------------------------------------------------------------------
# The merged catalog
# ---------------------------------------------------------------------------

def unit_type(design_id: str, design: Design, catalog: Catalog) -> UnitType:
    """The design as a unit type: its base's, with id, name, attack, defense,
    speed, max strength and cost replaced. ``KeyError`` when the base is not
    in ``catalog.units``."""
    base = catalog.units[design.base]
    return replace(base, id=design_id, name=design.name, attack=design.attack,
                   defense=design.defense, speed=design.speed,
                   max_strength=design.max_strength, cost=design.cost,
                   terrain_attack=dict(base.terrain_attack), requires=dict(base.requires))


def with_designs(catalog: Catalog, state: GameState) -> Catalog:
    """The merged catalog (19.3): ``catalog`` itself when no nation has a
    design, otherwise a copy whose ``units`` are the catalog's in their order,
    then every design of every nation (nations sorted, ids by number, retired
    ones included). A design id already in ``units`` is overwritten, so a
    second call gives the same catalog. ``ValueError`` for a design whose
    base is not a unit type of ``catalog``."""
    found = [(nation_id, state.nations[nation_id].designs)
             for nation_id in sorted(state.nations) if state.nations[nation_id].designs]
    if not found:
        return catalog
    units = dict(catalog.units)
    for nation_id, designs in found:
        for key in sorted(designs, key=by_number):
            design = designs[key]
            if design.base not in catalog.units or is_design_id(design.base):
                raise ValueError(f"design '{key}' of '{nation_id}' is based on "
                                 f"'{design.base}', which is not a unit type of the catalog")
            units[key] = unit_type(key, design, catalog)
    return replace(catalog, units=units)
