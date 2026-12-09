"""Supply lines and encirclement (docs/contracts.md section 12, phase 4 stage C).

Pure functions of a state and a map: no randomness, no wall clock. The one
definition used everywhere (contracts 12.2):

- a region is **cut off** for its owner when the owner holds it but it is not
  joined to the owner's capital by a chain of neighbouring regions the owner
  holds (``state.owners`` and the map's neighbours; rivers do not matter,
  peaks and lakes are not regions). A nation that has lost its capital has
  every region cut off.
- a unit is **out of supply** when its region is not in ``connected`` of its
  own nation, which also covers a unit standing in a region its nation does
  not own.

**Supply by sea** (contracts 15.6 step 4), only for a state with ``ships``:
regions are also joined by the **open sea**, the zones the enemy does not
control that can be reached, through such zones, from a zone touching a port in
a region already joined. An own region on an open zone joins, with its whole
land group, when it has a port or the nation has a transport in that zone. What
joins can open more sea, so this repeats until nothing is added. An own
**island** (a region without land neighbours, stage B, contracts 16.2) joins
when it touches an open zone, with no port or transport needed. Which ships
are warships and transports is in the catalog, so with ``ships`` every function
here needs its ``catalog`` argument; without ships it is ignored.

Supply is in play only when ``uses_supply(settings)``; with it off nothing
calls these functions and every file is as it was before stage C.
"""

from __future__ import annotations

from collections import deque

from .model import Catalog, GameMap, GameState, Settings
from .naval import has_port, is_transport, sea_control


def uses_supply(settings: Settings) -> bool:
    """Whether supply lines are in play: the economy and supply both on."""
    return bool(settings.economy and settings.supply)


def connected(state: GameState, game_map: GameMap, nation_id: str,
              catalog: Catalog | None = None) -> set[str]:
    """The regions ``nation_id`` owns that are joined to its capital through
    regions it owns and, with ships, by the open sea; the capital included.
    Empty when it does not own its capital. ValueError for a state with ships
    and no ``catalog``."""
    if state.ships is not None and catalog is None:
        raise ValueError("supply in a game with ships needs the catalog")
    capital = game_map.nation(nation_id).capital
    if state.owners.get(capital) != nation_id:
        return set()
    reached: set[str] = set()
    _join_land_group(state, game_map, nation_id, capital, reached)
    if state.ships is not None:
        _join_by_sea(state, game_map, nation_id, catalog, reached)
    return reached


def _join_land_group(state: GameState, game_map: GameMap, nation_id: str,
                     start: str, reached: set[str]) -> None:
    """Add to ``reached`` the own region ``start`` and every own region joined
    to it by land."""
    reached.add(start)
    frontier = deque([start])
    while frontier:
        region_id = frontier.popleft()
        for neighbor in game_map.regions[region_id].neighbors:
            if neighbor in reached or state.owners.get(neighbor) != nation_id:
                continue
            reached.add(neighbor)
            frontier.append(neighbor)


def _join_by_sea(state: GameState, game_map: GameMap, nation_id: str,
                 catalog: Catalog, reached: set[str]) -> None:
    """Grow ``reached`` by supply over the open sea (see the module notes).
    The result does not depend on the order regions are looked at in: joining
    one never closes a zone or removes a link."""
    zones = game_map.sea_zones
    closed = {zone_id for zone_id, holder in sea_control(state, catalog).items()
              if holder != nation_id}
    served = {ship.zone for ship in state.ships.values()
              if ship.nation == nation_id and is_transport(catalog, ship.type)}
    outside = [region_id for region_id in sorted(state.owners)
               if state.owners[region_id] == nation_id and region_id not in reached]
    open_sea: set[str] = set()
    while outside:
        frontier = [zone_id for zone_id in sorted(zones)
                    if zone_id not in open_sea and zone_id not in closed
                    and any(region_id in reached and has_port(state, region_id)
                            for region_id in zones[zone_id].coast)]
        open_sea.update(frontier)
        while frontier:
            for neighbor in zones[frontier.pop()].neighbors:
                if neighbor not in open_sea and neighbor not in closed:
                    open_sea.add(neighbor)
                    frontier.append(neighbor)
        joined = False
        for region_id in outside:
            if region_id in reached:
                continue
            # An island needs neither a port nor a transport (contracts 16.2).
            anchored = has_port(state, region_id) or game_map.is_island(region_id)
            if any(region_id in zones[zone_id].coast
                   and (anchored or zone_id in served)
                   for zone_id in sorted(open_sea)):
                _join_land_group(state, game_map, nation_id, region_id, reached)
                joined = True
        if not joined:
            return
        outside = [region_id for region_id in outside if region_id not in reached]


def cut_off(state: GameState, game_map: GameMap, nation_id: str,
            catalog: Catalog | None = None) -> list[str]:
    """The regions ``nation_id`` owns that are not in ``connected``, sorted
    in plain string order."""
    linked = connected(state, game_map, nation_id, catalog)
    return sorted(region_id for region_id, owner in state.owners.items()
                  if owner == nation_id and region_id not in linked)


def cut_off_all(state: GameState, game_map: GameMap,
                catalog: Catalog | None = None) -> dict[str, list[str]]:
    """``{nation id: cut_off(...)}`` for every nation in ``state.nations``, in
    sorted nation order; a nation with nothing cut off has ``[]``."""
    return {nation_id: cut_off(state, game_map, nation_id, catalog)
            for nation_id in sorted(state.nations)}


def out_of_supply_units(state: GameState, game_map: GameMap,
                        catalog: Catalog | None = None) -> frozenset[str]:
    """Ids of the units whose region is not in ``connected`` of their own
    nation (so a unit in a region its nation does not own is out of supply)."""
    linked: dict[str, set[str]] = {}
    out: set[str] = set()
    for unit_id in sorted(state.units):
        unit = state.units[unit_id]
        if unit.nation not in linked:
            linked[unit.nation] = connected(state, game_map, unit.nation, catalog)
        if unit.region not in linked[unit.nation]:
            out.add(unit_id)
    return frozenset(out)
