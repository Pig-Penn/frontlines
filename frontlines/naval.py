"""Ships, ports, control of the sea and landings (docs/contracts.md 15.4, 15.5).

Pure functions of a state, a map and a catalog: no randomness and nothing
changed. ``engine/naval_phase.py`` plays the naval phase with them, and
``supply.py`` uses ``sea_control`` for supply by sea.

- **Navy is in play** when the economy, supply and the ``navy`` setting are
  all on (``uses_navy``). A state then has ``ships`` (a dict, possibly empty)
  instead of None. Whether a map has sea zones says nothing about it.
- A **warship** is a ship whose type has ``attack`` above 0. A **transport** is
  one whose type has ``carries`` above 0: it lands units, and it keeps a
  beachhead in supply.
- ``plan_landing`` is the one matching of landing units to transports.
  Validation calls it on the state the leader saw, and the engine calls it
  again on that same state, so the two can never disagree. A transport's
  reach is ``tech.ship_speed`` with its nation's levels in that state.
- Stage B (contracts 16.5, 16.6): a port is **blockaded** when every zone it
  touches is controlled by a nation other than its owner (``blockaded``), and
  ``bombard_ready`` lists the ships that may shell a coastal battle this turn.
"""

from __future__ import annotations

from .model import Catalog, GameMap, GameState, Settings, Ship, ship_sort_key, unit_sort_key
from .tech import ship_speed

PORT = "port"      # the building kind ships and landings need (contracts 15.2)

# A planned landing: (target region, ship id, the zone the ship sails to).
Landing = tuple[str, str, str]

CAPITAL_REASON = "a capital cannot be landed on; take it by land"


def uses_navy(settings: Settings) -> bool:
    """Whether navy is in play: the economy, supply and navy are all on."""
    return bool(settings.economy and settings.supply and settings.navy)


def is_warship(catalog: Catalog, ship_type: str) -> bool:
    """Whether ships of this type can fight (``attack`` above 0)."""
    kind = catalog.ships.get(ship_type)
    return kind is not None and kind.attack > 0


def is_transport(catalog: Catalog, ship_type: str) -> bool:
    """Whether ships of this type can land units (``carries`` above 0)."""
    kind = catalog.ships.get(ship_type)
    return kind is not None and kind.carries > 0


def has_port(state: GameState, region_id: str) -> bool:
    """Whether the region has a port, whoever owns it."""
    return state.buildings.get(region_id, {}).get(PORT, 0) > 0


def is_coastal(game_map: GameMap, region_id: str) -> bool:
    """Whether the region is on the coast of a sea zone."""
    return any(region_id in zone.coast for zone in game_map.sea_zones.values())


def sea_control(state: GameState, catalog: Catalog) -> dict[str, str]:
    """``{zone: nation}``, sorted by zone, for every zone where one nation has
    a warship and the other has none. {} without ships."""
    present: dict[str, set[str]] = {}
    for ship in (state.ships or {}).values():
        if is_warship(catalog, ship.type):
            present.setdefault(ship.zone, set()).add(ship.nation)
    return {zone_id: min(present[zone_id]) for zone_id in sorted(present)
            if len(present[zone_id]) == 1}


def port_zones(state: GameState, game_map: GameMap, nation_id: str) -> set[str]:
    """The zones touching a region ``nation_id`` owns that has a port."""
    ports = {region_id for region_id, owner in state.owners.items()
             if owner == nation_id and has_port(state, region_id)}
    return {zone_id for zone_id, zone in game_map.sea_zones.items()
            if not ports.isdisjoint(zone.coast)}


# ---------------------------------------------------------------------------
# Landings (contracts 15.5)
# ---------------------------------------------------------------------------

def landing_target_problem(state: GameState, game_map: GameMap, nation_id: str,
                           target: str) -> str | None:
    """Why ``nation_id`` can land nobody on ``target``, or None. These are the
    checks that do not depend on the unit."""
    if target not in game_map.regions:
        return f"{target} is not a region on the map"
    if not is_coastal(game_map, target):
        return f"{target} is not on the coast of a sea zone"
    if (state.owners.get(target) != nation_id
            and any(nation.capital == target for nation in game_map.nations)):
        return CAPITAL_REASON
    return None


def plan_landing(state: GameState, game_map: GameMap, catalog: Catalog, nation_id: str,
                 wanted: dict[str, str]) -> tuple[dict[str, Landing], dict[str, str]]:
    """Match the nation's landing units to its transports.

    ``wanted`` maps each landing unit's id to its target region. Returns
    ``({unit id: (target, ship id, zone)}, {unit id: reason})``: every unit of
    ``wanted`` is in exactly one of the two, both in unit id order. A refused
    unit takes no place on a ship, so planning the accepted units alone gives
    the same landings again (the engine relies on this).

    Units are taken in id order. A transport fits a unit when it is in a zone
    touching the unit's port, has a free place, and can reach a zone on the
    target's coast within its speed: the one fewest steps away, then the first
    id. A transport with passengers keeps its zone. Transports with passengers
    are tried first, then the rest, each in ship id order."""
    transports = [ship for ship in state.ships_of(nation_id)
                  if is_transport(catalog, ship.type)]
    levels = state.nations[nation_id].tech if nation_id in state.nations else None
    speed = {kind: ship_speed(catalog, levels, kind)
             for kind in sorted({ship.type for ship in transports})}
    sails_to: dict[str, str] = {}          # ship id -> the zone of its passengers
    aboard: dict[str, int] = {}            # ship id -> places taken
    planned: dict[str, Landing] = {}
    refused: dict[str, str] = {}

    for unit_id in sorted(wanted, key=unit_sort_key):
        target = wanted[unit_id]
        unit = state.units.get(unit_id)
        if unit is None or unit.nation != nation_id:
            refused[unit_id] = f"{unit_id} is not one of your units"
            continue
        problem = landing_target_problem(state, game_map, nation_id, target)
        if problem is not None:
            refused[unit_id] = problem
            continue
        if target == unit.region:
            refused[unit_id] = f"{unit_id} is already in {target}"
            continue
        port = unit.region
        if state.owners.get(port) != nation_id or not has_port(state, port):
            refused[unit_id] = (f"{unit_id} is in {port}, where you have no port; "
                                "units embark only at a port of yours")
            continue

        beside = game_map.zones_of(port)
        shore = game_map.zones_of(target)
        near = [ship for ship in transports if ship.zone in beside]
        free = [ship for ship in near
                if aboard.get(ship.id, 0) < catalog.ships[ship.type].carries]
        free.sort(key=lambda ship: ship.id not in sails_to)      # stable: ids stay in order
        for ship in free:
            if ship.id in sails_to:
                zone = sails_to[ship.id] if sails_to[ship.id] in shore else None
            else:
                zone = _landing_zone(game_map, ship.zone, shore, speed[ship.type])
            if zone is not None:
                sails_to[ship.id] = zone
                aboard[ship.id] = aboard.get(ship.id, 0) + 1
                planned[unit_id] = (target, ship.id, zone)
                break
        else:
            if not near:
                refused[unit_id] = (f"no transport of yours is beside the port in {port} "
                                    f"(it must be in {' or '.join(beside) or 'a sea zone'})")
            elif not free:
                refused[unit_id] = f"no place left on your transports beside {port}"
            else:
                refused[unit_id] = (f"no transport with a free place beside {port} can "
                                    f"reach the coast of {target} "
                                    f"({' or '.join(shore)}) this turn")
    return planned, refused


def _landing_zone(game_map: GameMap, start: str, shore: list[str],
                  speed: int) -> str | None:
    """The zone of ``shore`` fewest steps from ``start``, then the first id,
    or None when none is within ``speed`` steps."""
    best: tuple[int, str] | None = None
    for zone_id in shore:
        path = game_map.zone_path(start, zone_id)
        if path is not None and len(path) <= speed and (
                best is None or (len(path), zone_id) < best):
            best = (len(path), zone_id)
    return None if best is None else best[1]


# ---------------------------------------------------------------------------
# Blockade and bombardment (stage B, contracts 16.5 and 16.6)
# ---------------------------------------------------------------------------

def blockaded(state: GameState, game_map: GameMap, catalog: Catalog, region_id: str,
              control: dict[str, str] | None = None) -> bool:
    """Whether the region has a port and every zone it touches is controlled
    by a nation other than the region's owner. A region on no zone is never
    blockaded. ``control`` is the ``sea_control`` to judge by; None means the
    sea of ``state`` as it stands (the engine passes the sea after the naval
    phase, contracts 16.5)."""
    if not has_port(state, region_id):
        return False
    zones = game_map.zones_of(region_id)
    if not zones:
        return False
    if control is None:
        control = sea_control(state, catalog)
    owner = state.owners.get(region_id)
    return all(control.get(zone_id) not in (None, owner) for zone_id in zones)


def blockaded_ports(state: GameState, game_map: GameMap, catalog: Catalog,
                    control: dict[str, str] | None = None) -> dict[str, list[str]]:
    """``{nation: its blockaded port regions, sorted}`` for every nation in
    ``state.nations``, nations sorted; ``[]`` for a nation with none."""
    if control is None:
        control = sea_control(state, catalog)
    found: dict[str, list[str]] = {nation_id: [] for nation_id in sorted(state.nations)}
    for region_id in sorted(state.buildings):
        owner = state.owners.get(region_id)
        if owner in found and blockaded(state, game_map, catalog, region_id, control):
            found[owner].append(region_id)
    return found


def has_bombardment(catalog: Catalog) -> bool:
    """Whether any ship type can bombard (``bombard`` above 0)."""
    return any(kind.bombard > 0 for kind in catalog.ships.values())


def bombard_ready(state: GameState, catalog: Catalog,
                  retreated: set[str] | frozenset[str] = frozenset()) -> list[Ship]:
    """The ships that may bombard a land battle this turn, wherever they are
    (contracts 16.6): a type with ``bombard`` above 0, no enemy warship in
    their zone, and not among ``retreated`` (the ships that fell back in this
    turn's naval phase). In ship id order. Whether one is beside a battle, and
    has not bombarded yet, is the movement phase's to judge."""
    warships_in: dict[str, set[str]] = {}
    for ship in (state.ships or {}).values():
        if is_warship(catalog, ship.type):
            warships_in.setdefault(ship.zone, set()).add(ship.nation)
    ready = []
    for ship_id in sorted(state.ships or {}, key=ship_sort_key):
        ship = state.ships[ship_id]
        kind = catalog.ships.get(ship.type)
        if kind is None or kind.bombard <= 0 or ship_id in retreated:
            continue
        if warships_in.get(ship.zone, set()) - {ship.nation}:
            continue
        ready.append(ship)
    return ready
