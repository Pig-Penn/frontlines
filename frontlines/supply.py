"""Supply lines and encirclement (docs/contracts.md section 12, phase 4 stage C).

Pure functions of a state and a map: no randomness, no catalog, no wall
clock. The one definition used everywhere (contracts 12.2):

- a region is **cut off** for its owner when the owner holds it but it is not
  joined to the owner's capital by a chain of neighbouring regions the owner
  holds (``state.owners`` and the map's neighbours; rivers do not matter,
  peaks and lakes are not regions). A nation that has lost its capital has
  every region cut off.
- a unit is **out of supply** when its region is not in ``connected`` of its
  own nation, which also covers a unit standing in a region its nation does
  not own.

Supply is in play only when ``uses_supply(settings)``; with it off nothing
calls these functions and every file is as it was before stage C.
"""

from __future__ import annotations

from collections import deque

from .model import GameMap, GameState, Settings


def uses_supply(settings: Settings) -> bool:
    """Whether supply lines are in play: the economy and supply both on."""
    return bool(settings.economy and settings.supply)


def connected(state: GameState, game_map: GameMap, nation_id: str) -> set[str]:
    """The regions ``nation_id`` owns that are joined to its capital through
    regions it owns, the capital included. Empty when it does not own its
    capital."""
    capital = game_map.nation(nation_id).capital
    if state.owners.get(capital) != nation_id:
        return set()
    reached = {capital}
    frontier = deque([capital])
    while frontier:
        region_id = frontier.popleft()
        for neighbor in game_map.regions[region_id].neighbors:
            if neighbor in reached or state.owners.get(neighbor) != nation_id:
                continue
            reached.add(neighbor)
            frontier.append(neighbor)
    return reached


def cut_off(state: GameState, game_map: GameMap, nation_id: str) -> list[str]:
    """The regions ``nation_id`` owns that are not in ``connected``, sorted
    in plain string order."""
    linked = connected(state, game_map, nation_id)
    return sorted(region_id for region_id, owner in state.owners.items()
                  if owner == nation_id and region_id not in linked)


def cut_off_all(state: GameState, game_map: GameMap) -> dict[str, list[str]]:
    """``{nation id: cut_off(...)}`` for every nation in ``state.nations``, in
    sorted nation order; a nation with nothing cut off has ``[]``."""
    return {nation_id: cut_off(state, game_map, nation_id)
            for nation_id in sorted(state.nations)}


def out_of_supply_units(state: GameState, game_map: GameMap) -> frozenset[str]:
    """Ids of the units whose region is not in ``connected`` of their own
    nation (so a unit in a region its nation does not own is out of supply)."""
    linked: dict[str, set[str]] = {}
    out: set[str] = set()
    for unit_id in sorted(state.units):
        unit = state.units[unit_id]
        if unit.nation not in linked:
            linked[unit.nation] = connected(state, game_map, unit.nation)
        if unit.region not in linked[unit.nation]:
            out.add(unit_id)
    return frozenset(out)
