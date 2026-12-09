"""The naval phase (docs/contracts.md 15.6 step 2), navy in play only.

``run_naval_phase`` plays it, after the rail moves and before the movement
phase: every ship moves at once, fleets that meet fight, the loser falls back,
and the landings that can still go ahead are handed to the movement phase. It
changes ships only; the landing units themselves move in the movement phase's
first tick.

Randomness comes only from the generator given (``rng_for(seed, turn,
"naval")``): two draws a round of every sea battle, the nation whose id sorts
first drawing first, so a turn without a sea battle draws nothing.

Choices made where 15.6 is silent:

- ``sea_battle.ships`` lists every ship of both nations in the zone, and all
  of them count as having fought (no recovery this turn), although only the
  lines deal and take damage.
- ``losses`` counts the battle alone. Ships sunk for want of a retreat are in
  their own ``ship_sunk`` events, as ``no_retreat`` units are on land.
- Battles are fought and their retreats made one zone after another. A
  retreat only goes where no enemy ship is, so it never brings a ship into a
  second battle.
- A nation without a port has no nearest one: it retreats to the first zone
  without enemy ships.

Stage B (contracts 16.7): a ship moves ``tech.ship_speed`` zones, from its
nation's levels in the state given (research changes them only later in the
turn, so these are the input state's levels). Without tech, or without a level
that adds speed, that is the catalog's speed.
"""

from __future__ import annotations

import random

from frontlines.engine.combat import _apply_damage, _broken, _total
from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    Ship,
    UnitOrder,
    ship_sort_key,
    unit_sort_key,
)
from frontlines.naval import Landing, has_port, is_warship, port_zones
from frontlines.tech import ship_speed


def run_naval_phase(state: GameState, game_map: GameMap, catalog: Catalog,
                    rng: random.Random, landings: dict[str, Landing]
                    ) -> tuple[list[dict], dict[str, str], set[str]]:
    """Play the naval phase. Mutates ``state.ships`` and nothing else.

    ``landings`` is both nations' ``ValidOrders.landings`` together: unit id ->
    (target region, ship id, zone). A unit that is no longer in the state (a
    bombing killed it) does not land, but its ship still sails.

    Returns (events, unit id -> target for the landings that go ahead, ids of
    the ships that were in a sea battle, sunk ones included)."""
    events: list[dict] = []
    _move_ships(state, game_map, catalog, landings, events)
    fought: set[str] = set()
    retreated: set[str] = set()
    for zone_id in sorted(game_map.sea_zones):
        _fight(state, game_map, catalog, rng, zone_id, events, fought, retreated)
    going = _settle_landings(state, catalog, landings, retreated, events)
    return events, going, fought


# ---------------------------------------------------------------------------
# 1. Ships move
# ---------------------------------------------------------------------------

def _move_ships(state: GameState, game_map: GameMap, catalog: Catalog,
                landings: dict[str, Landing], events: list[dict]) -> None:
    """Every ship with somewhere to go moves, all at once. A transport with
    passengers goes to their landing zone, whatever its order, and holds."""
    carrying = {ship_id: zone for _, ship_id, zone in landings.values()}
    moved: dict[tuple[str, str, str], list[str]] = {}
    for ship_id in sorted(state.ships, key=ship_sort_key):
        ship = state.ships[ship_id]
        goal = carrying.get(ship_id)
        if goal is None:
            if ship.order.type != "move":
                continue
            goal = ship.order.target
        path = game_map.zone_path(ship.zone, goal)
        if path is None:
            continue                                   # no way there: it stays put
        steps = path[:ship_speed(catalog, state.nations[ship.nation].tech, ship.type)]
        if len(steps) == len(path):
            ship.order = UnitOrder("hold")             # it arrives, or was there already
        if steps:
            moved.setdefault((ship.nation, ship.zone, steps[-1]), []).append(ship_id)
            ship.zone = steps[-1]
    # Ships were taken in id order, so the groups of a nation already stand in
    # the order of their first ship; the sort by nation is stable.
    for (nation_id, start, end), ship_ids in sorted(
            moved.items(), key=lambda group: group[0][0]):
        events.append({"type": "ship_move", "nation": nation_id, "ships": ship_ids,
                       "from": start, "to": end})


# ---------------------------------------------------------------------------
# 2 and 3. Battles and retreats
# ---------------------------------------------------------------------------

def _power(line: list[Ship], catalog: Catalog) -> float:
    return sum((catalog.ships[ship.type].attack * ship.strength
                / catalog.ships[ship.type].max_strength
                for ship in line if ship.strength > 0), 0.0)


def _fight(state: GameState, game_map: GameMap, catalog: Catalog, rng: random.Random,
           zone_id: str, events: list[dict], fought: set[str],
           retreated: set[str]) -> None:
    """The battle in one zone, if there is one, and the loser's retreat."""
    fleets: dict[str, list[Ship]] = {}
    for ship in state.ships_in(zone_id):
        fleets.setdefault(ship.nation, []).append(ship)
    if len(fleets) < 2:
        return
    first, second = sorted(fleets)
    nations = (first, second)
    warships = {nation_id: [ship for ship in fleets[nation_id]
                            if is_warship(catalog, ship.type)] for nation_id in nations}
    if not any(warships.values()):
        return
    # A side's line is its warships, or everything it has when it has none.
    lines = {nation_id: warships[nation_id] or fleets[nation_id] for nation_id in nations}

    rules = catalog.rules
    threshold, spread, scale = (rules["break_threshold"], rules["random_spread"],
                                rules["damage_scale"])
    begun = {ship.id: ship.strength for line in lines.values() for ship in line}
    start = {nation_id: _total(lines[nation_id]) for nation_id in nations}

    def broken() -> dict[str, bool]:
        return {nation_id: _broken(lines[nation_id], start[nation_id], threshold)
                for nation_id in nations}

    rounds = 0
    down = broken()
    while not any(down.values()) and rounds < rules["battle_rounds"]:
        rounds += 1
        # Both sides fire from their strengths at the start of the round.
        power = {nation_id: _power(lines[nation_id], catalog) for nation_id in nations}
        factor = {nation_id: rng.uniform(1 - spread, 1 + spread) for nation_id in nations}
        _apply_damage(lines[second], power[first] * scale * factor[first])
        _apply_damage(lines[first], power[second] * scale * factor[second])
        down = broken()
    winner = None
    if down[first] != down[second]:
        winner = second if down[first] else first

    sunk = sorted((ship for line in lines.values() for ship in line if ship.strength <= 0),
                  key=lambda ship: ship_sort_key(ship.id))
    events.append({
        "type": "sea_battle", "zone": zone_id,
        "ships": {nation_id: [ship.id for ship in fleets[nation_id]]
                  for nation_id in nations},
        "rounds": rounds, "winner": winner,
        "losses": {
            nation_id: {
                "strength_lost": round(sum(
                    (begun[ship.id] - ship.strength for ship in lines[nation_id]), 0.0), 1),
                "destroyed": [ship.id for ship in sunk if ship.nation == nation_id],
            } for nation_id in nations},
    })
    fought.update(ship.id for fleet in fleets.values() for ship in fleet)
    for ship in sunk:
        _sink(state, ship, "combat", events)
    if winner is not None:
        _retreat(state, game_map, second if winner == first else first, zone_id,
                 events, retreated)


def _sink(state: GameState, ship: Ship, cause: str, events: list[dict]) -> None:
    events.append({"type": "ship_sunk", "ship": ship.id, "nation": ship.nation,
                   "ship_type": ship.type, "zone": ship.zone, "cause": cause})
    del state.ships[ship.id]


def _retreat(state: GameState, game_map: GameMap, nation_id: str, zone_id: str,
             events: list[dict], retreated: set[str]) -> None:
    """All the loser's ships left in the zone go to one neighbouring zone with
    no enemy ship, the one nearest a port of theirs, and hold there. With no
    such zone they are sunk."""
    fleet = state.ships_in(zone_id, nation_id)
    if not fleet:
        return
    enemy_in = {ship.zone for ship in state.ships.values() if ship.nation != nation_id}
    choices = [neighbor for neighbor in game_map.sea_zones[zone_id].neighbors
               if neighbor not in enemy_in]
    if not choices:
        for ship in fleet:
            _sink(state, ship, "no_retreat", events)
        return
    havens = sorted(port_zones(state, game_map, nation_id))

    def to_port(choice: str) -> int:
        paths = [game_map.zone_path(choice, haven) for haven in havens]
        return min((len(path) for path in paths if path is not None),
                   default=len(game_map.sea_zones))

    to = min(choices, key=lambda choice: (to_port(choice), choice))
    events.append({"type": "ship_retreat", "nation": nation_id,
                   "ships": [ship.id for ship in fleet], "from": zone_id, "to": to})
    for ship in fleet:
        ship.zone = to
        ship.order = UnitOrder("hold")
        retreated.add(ship.id)


# ---------------------------------------------------------------------------
# 4. Landings
# ---------------------------------------------------------------------------

def _settle_landings(state: GameState, catalog: Catalog, landings: dict[str, Landing],
                     retreated: set[str], events: list[dict]) -> dict[str, str]:
    """Which landings go ahead, with one event for each group of units that
    share a port, a target and a ship, by nation and then first unit id."""
    going: dict[str, str] = {}
    groups: dict[tuple[str, str, str, str, str], list[str]] = {}
    for unit_id in sorted(landings, key=unit_sort_key):
        unit = state.units.get(unit_id)
        if unit is None:
            continue                                   # killed by a bombing in step 1
        target, ship_id, zone_id = landings[unit_id]
        groups.setdefault((unit.nation, unit.region, target, zone_id, ship_id),
                          []).append(unit_id)
    for (nation_id, port, target, zone_id, ship_id), unit_ids in sorted(
            groups.items(), key=lambda group: (group[0][0], unit_sort_key(group[1][0]))):
        event = {"nation": nation_id, "units": unit_ids, "from": port, "to": target,
                 "zone": zone_id, "ship": ship_id}
        reason = None
        if ship_id not in state.ships:
            reason = "transport_sunk"
        elif ship_id in retreated or state.ships[ship_id].zone != zone_id:
            reason = "driven_off"
        elif any(ship.nation != nation_id and is_warship(catalog, ship.type)
                 for ship in state.ships_in(zone_id)):
            reason = "contested"
        elif state.owners.get(port) != nation_id or not has_port(state, port):
            reason = "no_port"
        if reason is None:
            events.append({"type": "landing", **event})
            going.update((unit_id, target) for unit_id in unit_ids)
        else:
            events.append({"type": "landing_cancelled", **event, "reason": reason})
    return going
