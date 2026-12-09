"""Research prices, bonuses and requirements (docs/contracts.md 13.3).

Pure functions, no randomness. Every amount of points is a whole number: a
fraction ``x`` from the catalog is used as the percentage ``pct(x) =
round(x * 100)``, so the same inputs give the same price on every machine.
"""

from __future__ import annotations

from frontlines.model import Catalog, GameMap, Settings, TechState, _split_date


def pct(fraction: float) -> int:
    """A catalog fraction as a whole percentage: 0.3 -> 30."""
    return round(fraction * 100)


def uses_tech(settings: Settings) -> bool:
    """Whether research is in play: the economy and the tech setting are on."""
    return bool(settings.economy and settings.tech)


def year_of(date: str) -> int:
    """The year of a "YYYY-MM" date."""
    return _split_date(date)[0]


def level_price(catalog: Catalog, field_id: str, level: int, date: str) -> int:
    """Points to reach ``level`` (1-based) of a field at ``date``. With
    y = the date's year minus the level's year, the multiplier in percent is
    ``100 + pct(early) * -y`` for y below 0 (researched early, dearer), else
    ``max(pct(min_mult), 100 - pct(late) * y)``; the price is the level's cost
    times it, rounded up."""
    record = catalog.tech[field_id].levels[level - 1]
    y = year_of(date) - record.year
    if y < 0:
        m = 100 + pct(catalog.rule("tech_early_mult_per_year")) * (-y)
    else:
        m = max(pct(catalog.rule("tech_min_price_mult")),
                100 - pct(catalog.rule("tech_late_discount_per_year")) * y)
    return (record.cost * m + 99) // 100


def next_price(catalog: Catalog, field_id: str, level: int, date: str) -> int | None:
    """The price of ``level`` + 1, or None when ``level`` is the top level."""
    if level >= len(catalog.tech[field_id].levels):
        return None
    return level_price(catalog, field_id, level + 1, date)


def _level_of(tech: dict[str, TechState] | None, field_id: str) -> int:
    if not tech:
        return 0
    state = tech.get(field_id)
    return 0 if state is None else state.level


def unit_bonus(catalog: Catalog, tech: dict[str, TechState] | None,
               unit_type: str) -> float:
    """1 plus the sum of ``unit_bonus`` over the levels reached in the unit
    type's field (1.0 with no field, no tech or level 0)."""
    unit = catalog.units.get(unit_type)
    if unit is None or unit.tech_field is None or unit.tech_field not in catalog.tech:
        return 1.0
    reached = _level_of(tech, unit.tech_field)
    levels = catalog.tech[unit.tech_field].levels[:reached]
    if not levels:
        return 1.0
    return 1 + sum(level.unit_bonus for level in levels)


def production_pct(catalog: Catalog, tech: dict[str, TechState] | None) -> int:
    """100 plus, for every field in sorted order, ``pct(production_bonus)`` of
    each level reached."""
    total = 100
    for field_id in sorted(catalog.tech):
        for level in catalog.tech[field_id].levels[:_level_of(tech, field_id)]:
            total += pct(level.production_bonus)
    return total


def factory_max_level(catalog: Catalog, tech: dict[str, TechState] | None) -> int:
    """The factory's catalog ``max_level``, raised to the largest
    ``factory_max_level`` among the levels reached."""
    if "factory" not in catalog.buildings:
        return 0
    best = catalog.buildings["factory"].max_level
    for field_id in sorted(catalog.tech):
        for level in catalog.tech[field_id].levels[:_level_of(tech, field_id)]:
            if level.factory_max_level > best:
                best = level.factory_max_level
    return best


def requirement_unmet(catalog: Catalog, tech: dict[str, TechState] | None,
                      unit_type: str) -> tuple[str, int] | None:
    """The first ``(field, level)``, in sorted field order, that the nation
    lacks for this unit type, or None. No tech counts as level 0 everywhere."""
    unit = catalog.units[unit_type]
    for field_id in sorted(unit.requires):
        if _level_of(tech, field_id) < unit.requires[field_id]:
            return field_id, unit.requires[field_id]
    return None


def grant_field(catalog: Catalog, tech: dict[str, TechState] | None,
                research: dict[str, int] | None) -> str | None:
    """The field that takes the research grant (contracts 13.12): among those
    below their top level, the one with the largest allocation, then the most
    progress, then the first id. None when every field is finished."""
    tech, research = tech or {}, research or {}
    still_open = [fid for fid in sorted(catalog.tech)
                  if _level_of(tech, fid) < len(catalog.tech[fid].levels)]

    def rank(fid: str) -> tuple[int, int]:
        state = tech.get(fid)
        return research.get(fid, 0), 0 if state is None else state.progress

    return max(still_open, key=rank, default=None)     # max keeps the first of equals


# ---------------------------------------------------------------------------
# Stage B: aviation (docs/contracts.md 14.1)
# ---------------------------------------------------------------------------

def _reached(catalog: Catalog, tech: dict[str, TechState] | None):
    """Every tech level the nation has reached, fields in sorted order."""
    for field_id in sorted(catalog.tech):
        yield from catalog.tech[field_id].levels[:_level_of(tech, field_id)]


def recon_radius(catalog: Catalog, tech: dict[str, TechState] | None) -> int:
    """The catalog's ``recon_radius`` rule plus ``recon_radius_bonus`` of every
    level reached."""
    return int(catalog.rule("recon_radius")) + sum(
        level.recon_radius_bonus for level in _reached(catalog, tech))


def bomb_missions(catalog: Catalog, tech: dict[str, TechState] | None) -> int:
    """Bombing missions a turn: the sum of ``bomb_missions`` over the levels
    reached (0 without aviation)."""
    return sum(level.bomb_missions for level in _reached(catalog, tech))


def bomb_unit_damage(catalog: Catalog, tech: dict[str, TechState] | None) -> float:
    """Strength a bombing takes from each enemy unit in the region: the sum
    of ``bomb_unit_damage`` over the levels reached."""
    return sum(level.bomb_unit_damage for level in _reached(catalog, tech))


def region_distance(game_map: GameMap, sources: set[str], target: str) -> int | None:
    """Fewest neighbour steps from any region in ``sources`` to ``target``
    over the map's regions (any owner), 0 when ``target`` is a source, None
    when unreachable."""
    if target not in game_map.regions:
        return None
    if target in sources:
        return 0
    seen = {rid for rid in sources if rid in game_map.regions}
    frontier = sorted(seen)
    steps = 0
    while frontier:
        steps += 1
        following: list[str] = []
        for rid in frontier:
            for neighbor in game_map.regions[rid].neighbors:
                if neighbor in seen or neighbor not in game_map.regions:
                    continue
                if neighbor == target:
                    return steps
                seen.add(neighbor)
                following.append(neighbor)
        frontier = following
    return None


# ---------------------------------------------------------------------------
# Naval step stage B: naval technology (docs/contracts.md 16.3)
# ---------------------------------------------------------------------------

def ship_speed(catalog: Catalog, tech: dict[str, TechState] | None, ship_type: str) -> int:
    """Zones a turn: the ship type's catalog ``speed`` plus ``ship_speed_bonus``
    of every level reached (the catalog speed with no tech)."""
    return catalog.ships[ship_type].speed + sum(
        level.ship_speed_bonus for level in _reached(catalog, tech))


def landing_mult(catalog: Catalog, tech: dict[str, TechState] | None) -> float:
    """The factor on a landing unit's attack term: the rule
    ``landing_attack_mult`` plus ``landing_attack_bonus`` of every level
    reached. Without a bonus it is the rule itself, the same float."""
    rule = catalog.rule("landing_attack_mult")
    bonus = sum(level.landing_attack_bonus for level in _reached(catalog, tech))
    return rule + bonus if bonus else rule


def ship_requirement_unmet(catalog: Catalog, tech: dict[str, TechState] | None,
                           ship_type: str) -> tuple[str, int] | None:
    """As ``requirement_unmet``, for a ship type: the first ``(field, level)``
    of its ``requires``, in sorted field order, that the nation lacks."""
    requires = catalog.ships[ship_type].requires or {}
    for field_id in sorted(requires):
        if _level_of(tech, field_id) < requires[field_id]:
            return field_id, requires[field_id]
    return None
