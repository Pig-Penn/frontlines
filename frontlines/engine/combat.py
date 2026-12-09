"""Battle math (docs/contracts.md section 5.2).

``resolve_battle`` fights one battle between two lists of units. It changes
the units' strengths and nothing else: moving units, removing destroyed ones
from the state and writing events is the caller's business.

Rivers (contracts 9.4): in an assault, each attacker whose id is in
``river_crossers`` has its attack term multiplied by ``river_attack_mult``.
Clashes ignore it.

Forts (contracts 10.6 step 3): in an assault, the defenders' power is also
multiplied by ``fort_mult``, after the terrain ``defense_mult``. Clashes
ignore it. The default 1.0 leaves every number as it was before forts.

Supply (contracts 12.5 step 3): each living unit whose id is in
``out_of_supply`` has its own term, attack or defense, in an assault or a
clash, multiplied by ``supply_combat_mult``. That is the last of the unit's
own factors (after the river factor for an attacker) and comes before the
side's flank, terrain and fort multipliers. A unit not in the set skips the
multiplication entirely, so its term is the same float as before stage C,
and the default empty set leaves every number unchanged. The caller decides
who is out of supply (the start-of-turn status); this module does not know
about maps or capitals.

Tech (contracts 13.6): a unit whose id is in ``tech_mult`` has its term
multiplied by that value, after the river factor and before the supply
factor. A unit not in the map, or an empty or None map, leaves every term the
float it was before phase 5.

Landings (contracts 15.6 step 3): in an assault, each attacker whose id is in
``landing`` came by sea and has its term multiplied by ``landing_attack_mult``,
where the river factor is. The default empty set changes nothing.

Naval stage B (contracts 16.6, 16.7): ``landing_factor`` (nation id -> factor)
replaces ``landing_attack_mult`` for that nation's landing units; a nation not
in it uses the rule. ``bombard`` (nation id -> power) is added to that side's
power every round of an assault, after the flank, terrain and fort multipliers
and before the random factor. Clashes ignore it. With either None or empty,
every float is what it was before stage B.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from frontlines.model import Catalog, Region, Unit, unit_sort_key

# Totals are sums of 1-decimal floats, so they can carry float noise like
# 4.999999999. Comparisons round both sides to this many places first.
_COMPARE_PLACES = 6


@dataclass
class BattleResult:
    kind: str                        # "assault" | "clash"
    rounds: int
    attacker_won: bool
    defender_won: bool               # clash only; always False for an assault
    strength_lost: dict[str, float]  # nation id -> strength lost
    destroyed: dict[str, list[str]]  # nation id -> destroyed unit ids


def _living(units: list[Unit]) -> list[Unit]:
    return [unit for unit in units if unit.strength > 0]


def _total(units: list[Unit]) -> float:
    return round(sum(unit.strength for unit in units if unit.strength > 0), _COMPARE_PLACES)


def _power(units: list[Unit], catalog: Catalog, region: Region, kind: str,
           attacking: bool, origin_count: int,
           river_crossers: frozenset[str] = frozenset(),
           fort_mult: float = 1.0,
           out_of_supply: frozenset[str] = frozenset(),
           tech_mult: dict[str, float] | None = None,
           landing: frozenset[str] = frozenset(),
           landing_factor: dict[str, float] | None = None) -> float:
    rules = catalog.rules
    power = 0.0
    for unit in _living(units):
        unit_type = catalog.units[unit.type]
        frac = unit.strength / unit_type.max_strength
        if kind == "clash":
            term = unit_type.attack * frac
        elif attacking:
            term = unit_type.attack * frac * unit_type.terrain_attack.get(region.terrain, 1.0)
            if unit.id in river_crossers:
                # Multiplied last, and only for crossers, so every other term
                # is computed exactly as before rivers existed.
                term *= catalog.rule("river_attack_mult")
            if unit.id in landing:
                if landing_factor and unit.nation in landing_factor:
                    term *= landing_factor[unit.nation]        # stage B (16.7)
                else:
                    term *= catalog.rule("landing_attack_mult")
        else:
            term = unit_type.defense * frac
        if tech_mult and unit.id in tech_mult:
            # After the river factor, before supply (contracts 13.6).
            term *= tech_mult[unit.id]
        if unit.id in out_of_supply:
            # Last among the unit's own factors (contracts 12.5), and only for
            # listed units, so every other term is the float it was before.
            term *= catalog.rule("supply_combat_mult")
        power += term
    if kind == "assault":
        if attacking:
            power *= 1 + rules["flank_bonus"] * (origin_count - 1)
        else:
            power *= catalog.terrain[region.terrain].defense_mult
            if fort_mult != 1.0:
                # After the terrain, and skipped at 1.0 so a region without
                # forts gives exactly the numbers it gave before them.
                power *= fort_mult
    return power


def _tenths(value: float) -> int:
    return int(round(round(value, 1) * 10))


def _apply_damage(units: list[Unit], damage: float) -> None:
    """Apply ``damage`` to a side in whole tenths (section 5.2), so the side's
    total strength falls by exactly the rounded damage, or to zero.

    The damage is rounded to 1 decimal, capped at the side's total and
    counted in tenths. Each living unit (unit-id order) takes an equal whole
    share; the leftover tenths go one each to the first units. Damage beyond
    a unit's strength spills over to the following living units, wrapping
    round, until it is used up."""
    living = _living(units)
    if not living or damage <= 0:
        return
    strength = [_tenths(unit.strength) for unit in living]
    total = min(_tenths(damage), sum(strength))
    if total <= 0:
        return
    share, extra = divmod(total, len(living))
    carry = 0
    for index in range(len(living)):
        hit = share + (1 if index < extra else 0) + carry
        taken = min(hit, strength[index])
        strength[index] -= taken
        carry = hit - taken
    # Whatever is left wraps round to the survivors; the cap means one more
    # pass always uses it up.
    for index in range(len(living)):
        if carry <= 0:
            break
        taken = min(carry, strength[index])
        strength[index] -= taken
        carry -= taken
    for unit, tenths in zip(living, strength):
        unit.strength = round(tenths / 10, 1)


def _broken(units: list[Unit], start_total: float, threshold: float) -> bool:
    if not _living(units):
        return True
    return _total(units) <= round(threshold * start_total, _COMPARE_PLACES)


def resolve_battle(attackers: list[Unit], defenders: list[Unit], region: Region,
                   catalog: Catalog, rng: random.Random, kind: str,
                   origin_count: int,
                   river_crossers: frozenset[str] = frozenset(),
                   fort_mult: float = 1.0,
                   out_of_supply: frozenset[str] = frozenset(),
                   tech_mult: dict[str, float] | None = None,
                   landing: frozenset[str] = frozenset(),
                   *,
                   landing_factor: dict[str, float] | None = None,
                   bombard: dict[str, float] | None = None) -> BattleResult:
    """Fight one battle (section 5.2). Mutates unit strengths only.

    For a clash, ``attackers`` is the side whose nation id sorts first and
    ``origin_count`` is 1; ``region`` only matters for an assault.
    ``river_crossers`` holds the ids of attacking units whose border into
    ``region`` is a river (contracts 9.4); it is ignored in a clash.
    ``fort_mult`` multiplies the defenders' power in an assault, after the
    terrain (contracts 10.6); it is ignored in a clash.
    ``out_of_supply`` holds the ids of units, on either side, whose own term
    is multiplied by ``supply_combat_mult`` (contracts 12.5), in an assault
    or a clash. ``tech_mult`` maps unit ids to a multiplier on their term
    (contracts 13.6). ``landing`` holds the ids of attacking units that came
    by sea, whose term is multiplied by ``landing_attack_mult`` in an assault
    (contracts 15.6), or by its nation's entry in ``landing_factor`` (16.7).
    ``bombard`` maps a nation id to the power its ships add to its side each
    round of an assault (16.6); it is ignored in a clash.
    """
    if kind not in ("assault", "clash"):
        raise ValueError(f"battle kind must be 'assault' or 'clash', got {kind!r}")
    rules = catalog.rules
    attackers = sorted(attackers, key=lambda unit: unit_sort_key(unit.id))
    defenders = sorted(defenders, key=lambda unit: unit_sort_key(unit.id))
    threshold = rules["break_threshold"]
    spread = rules["random_spread"]
    scale = rules["damage_scale"]

    # Shore bombardment (16.6): assaults only, a fixed power each round.
    attacker_shells = defender_shells = None
    if bombard and kind == "assault":
        if attackers and attackers[0].nation in bombard:
            attacker_shells = bombard[attackers[0].nation]
        if defenders and defenders[0].nation in bombard:
            defender_shells = bombard[defenders[0].nation]

    start = {unit.id: unit.strength for unit in attackers + defenders}
    attacker_start = _total(attackers)
    defender_start = _total(defenders)

    rounds = 0
    attacker_broken = _broken(attackers, attacker_start, threshold)
    defender_broken = _broken(defenders, defender_start, threshold)
    while not attacker_broken and not defender_broken and rounds < rules["battle_rounds"]:
        rounds += 1
        attacker_power = _power(attackers, catalog, region, kind, True, origin_count,
                                river_crossers if kind == "assault" else frozenset(),
                                out_of_supply=out_of_supply, tech_mult=tech_mult,
                                landing=landing, landing_factor=landing_factor)
        defender_power = _power(defenders, catalog, region, kind, False, origin_count,
                                fort_mult=fort_mult if kind == "assault" else 1.0,
                                out_of_supply=out_of_supply, tech_mult=tech_mult)
        # Added only when present, so every other battle's floats are unchanged.
        if attacker_shells is not None:
            attacker_power += attacker_shells
        if defender_shells is not None:
            defender_power += defender_shells
        attacker_factor = rng.uniform(1 - spread, 1 + spread)
        defender_factor = rng.uniform(1 - spread, 1 + spread)
        _apply_damage(defenders, attacker_power * scale * attacker_factor)
        _apply_damage(attackers, defender_power * scale * defender_factor)
        attacker_broken = _broken(attackers, attacker_start, threshold)
        defender_broken = _broken(defenders, defender_start, threshold)

    attacker_won = defender_broken and not attacker_broken
    defender_won = kind == "clash" and attacker_broken and not defender_broken

    strength_lost: dict[str, float] = {}
    destroyed: dict[str, list[str]] = {}
    for side in (attackers, defenders):
        for unit in side:
            lost = start[unit.id] - unit.strength
            strength_lost[unit.nation] = strength_lost.get(unit.nation, 0.0) + lost
            destroyed.setdefault(unit.nation, [])
            if unit.strength <= 0 < start[unit.id]:
                destroyed[unit.nation].append(unit.id)
    strength_lost = {nation: round(lost, 1) for nation, lost in strength_lost.items()}
    for ids in destroyed.values():
        ids.sort(key=unit_sort_key)

    return BattleResult(
        kind=kind,
        rounds=rounds,
        attacker_won=attacker_won,
        defender_won=defender_won,
        strength_lost=strength_lost,
        destroyed=destroyed,
    )
