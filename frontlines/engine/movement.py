"""Movement and combat phase (docs/contracts.md section 5 step 2, 5.1).

``run_movement_phase`` plays the phase in ticks. Each tick runs, in order:
intents, clashes, friendly moves, assaults (computed together, then applied
together), retreats, and the after-moving rules. Events are emitted in the
order given by the "Event conventions" in section 3.5:

    clash battles (each followed by its unit_destroyed events);
    friendly move / move_blocked, by unit id (assault overflow included);
    assault battles by region id, each followed by its unit_destroyed events;
    winners' moves by region id, each region's followed by its capture;
    retreats and no_retreat destructions, by unit id.

Everything that could depend on iteration order iterates sorted ids.

Rivers (contracts 9.4): ``find_path`` adds ``river_path_cost`` for entering a
region across a river border, and an assault passes ``resolve_battle`` the
attackers whose origin and the target share a river border; its battle event
then has ``"river": true``. Clashes, retreats and fall-backs ignore rivers.

Economy (contracts 10.6 steps 3 and 4), only when ``state.economy`` is true
(this function has no settings; the state carries the flag):

- An assault passes ``resolve_battle`` the ``fort_multiplier`` of the
  assaulted region's buildings. Every battle of a tick is fought before any
  of its captures is applied, so that is the picture at the start of the
  tick. Clashes ignore forts.
- As each capture is applied, a construction queued for the region is
  removed (a ``construction_lost`` event right after the ``capture`` event),
  and each building follows its kind's ``on_capture``. The ``capture`` event
  gains ``buildings_lost`` (``{kind: levels lost}``, kinds sorted) only when
  something was destroyed or lowered. A building kind the catalog does not
  know is kept.

With the economy off none of this happens and the events are as before.

Supply (contracts 12.5 step 3): ``run_movement_phase`` takes a keyword-only
``out_of_supply`` set of unit ids and passes it unchanged to every battle,
assault or clash. The caller computes it once, from the state at the start of
the turn, so a unit keeps that status while it moves and fights; this module
never works out supply itself. The default empty set changes nothing.

Tech (contracts 13.6): ``run_movement_phase`` also takes a keyword-only
``tech_mult`` (unit id -> multiplier, or None) and passes it unchanged to every
battle. The caller computes it once, from the levels in the input state. None
or an empty map changes nothing.

Landings (contracts 15.6 step 3): ``run_movement_phase`` also takes a
keyword-only ``landings`` (unit id -> target region, the landings the naval
phase let through). In tick 1 such a unit heads for its target whatever its
order and the map's neighbours say; it takes no part in clashes, is never a
river crosser and moves no further this turn. From there it is an ordinary
friendly mover (a ferry to an own region) or attacker: it counts towards the
region's capacity by unit id with those who come by land, and its port is an
origin like any other region (attackers by land from that same region add no
second one). A battle event with landing units gains ``landing_units``. None
or an empty map changes nothing.

Naval stage B (contracts 16.6, 16.7), two more keyword-only arguments:

- ``landing_factor`` (nation id -> factor) is passed to every battle; a
  nation's landing units attack at its factor instead of the rule.
- ``bombarders``: the ships that may bombard this turn (``naval.bombard_ready``).
  In each assault, in the order the phase fights them, each side's ships of
  that list whose zone has the region on its coast and that have not
  bombarded yet this turn, strongest first and then by ship id, up to
  ``bombard_max_ships``, add ``bombard * strength / max_strength`` each to the
  side's power every round. A ship bombards in one battle a turn at most. The
  battle event gains ``bombard`` (``{nation: ship ids}``, nations sorted, ids in
  ship id order, nations with ships only) when any ship bombarded. An assault
  on an empty region is no battle and uses no ship. None or an empty list
  changes nothing.
"""

from __future__ import annotations

import heapq
import random
from collections import deque

from frontlines.engine.combat import BattleResult, resolve_battle
from frontlines.model import (
    Catalog,
    GameMap,
    GameState,
    Ship,
    Unit,
    UnitOrder,
    fort_multiplier,
    ship_sort_key,
    unit_sort_key,
)


def _by_id(unit_ids) -> list[str]:
    return sorted(unit_ids, key=unit_sort_key)


# ---------------------------------------------------------------------------
# Pathing (section 5.1)
# ---------------------------------------------------------------------------

def find_path(game_map: GameMap, owners: dict[str, str], catalog: Catalog,
              nation_id: str, start: str, goal: str) -> list[str] | None:
    """The cheapest route from ``start`` to ``goal`` as a list of region ids,
    excluding ``start``. Entering a region ``nation_id`` owns costs
    ``own_region_path_cost``, any other region ``enemy_region_path_cost``,
    plus ``river_path_cost`` when the border crossed is a river. Ties go to
    the lexicographically smallest list of ids. ``[]`` when start is the
    goal, ``None`` when there is no route (or either end is unknown).
    A goal next to ``start`` is always reached in one step, whatever the
    costs, so ordering one adjacent region at a time gives exact control
    (section 5.1); without rivers the direct step is always cheapest anyway."""
    regions = game_map.regions
    if start not in regions or goal not in regions:
        return None
    if start == goal:
        return []
    if goal in regions[start].neighbors:
        return [goal]
    own_cost = catalog.rules["own_region_path_cost"]
    enemy_cost = catalog.rules["enemy_region_path_cost"]
    river_cost = catalog.rule("river_path_cost") if game_map.rivers else 0
    # Heap entries compare by (cost, path): the first time a region is popped
    # it carries its cheapest, then lexicographically smallest, route. With
    # positive costs every prefix of the best route is the best route to its
    # end, so settling each region once is enough.
    heap: list[tuple[float, list[str], str]] = [(0, [], start)]
    settled: set[str] = set()
    while heap:
        cost, path, region_id = heapq.heappop(heap)
        if region_id in settled:
            continue
        settled.add(region_id)
        if region_id == goal:
            return path
        for neighbor in regions[region_id].neighbors:
            if neighbor in settled:
                continue
            owner = owners.get(neighbor, regions[neighbor].owner)
            step = own_cost if owner == nation_id else enemy_cost
            if river_cost and game_map.river_between(region_id, neighbor):
                step = step + river_cost
            heapq.heappush(heap, (cost + step, path + [neighbor], neighbor))
    return None


def _hops_from(game_map: GameMap, origin: str) -> dict[str, int]:
    """Breadth-first hop counts from ``origin`` over the whole map."""
    hops = {origin: 0}
    queue = deque([origin])
    while queue:
        current = queue.popleft()
        for neighbor in sorted(game_map.regions[current].neighbors):
            if neighbor not in hops:
                hops[neighbor] = hops[current] + 1
                queue.append(neighbor)
    return hops


# ---------------------------------------------------------------------------
# The phase
# ---------------------------------------------------------------------------

class _Phase:
    """Bookkeeping for one movement phase."""

    def __init__(self, state: GameState, game_map: GameMap, catalog: Catalog,
                 rng: random.Random, out_of_supply: frozenset[str] = frozenset(),
                 tech_mult: dict[str, float] | None = None,
                 landings: dict[str, str] | None = None,
                 landing_factor: dict[str, float] | None = None,
                 bombarders: list[Ship] | None = None):
        self.state = state
        self.map = game_map
        self.catalog = catalog
        self.rng = rng
        self.out_of_supply = out_of_supply
        self.tech_mult = tech_mult
        self.landings = landings or {}         # used in tick 1 only
        self.landing_factor = landing_factor or None
        self.bombarders = list(bombarders or [])
        self.bombarded: set[str] = set()      # ships that have bombarded this turn
        self.events: list[dict] = []
        self.fought: set[str] = set()
        self.moves_left = {
            uid: catalog.units[unit.type].speed for uid, unit in state.units.items()
        }
        self.stopped: set[str] = set()
        self._capital_hops: dict[str, dict[str, int]] = {}

    # -- small helpers -----------------------------------------------------

    def _unit_ids(self) -> list[str]:
        return _by_id(self.state.units)

    def _count(self, region_id: str, nation_id: str) -> int:
        return sum(1 for unit in self.state.units.values()
                   if unit.region == region_id and unit.nation == nation_id)

    def _rough(self, region_id: str) -> bool:
        return self.catalog.terrain[self.map.regions[region_id].terrain].rough

    def _capital_distance(self, nation_id: str, region_id: str) -> int:
        if nation_id not in self._capital_hops:
            capital = self.map.nation(nation_id).capital
            self._capital_hops[nation_id] = _hops_from(self.map, capital)
        return self._capital_hops[nation_id].get(region_id, len(self.map.regions))

    def _move(self, unit: Unit, to: str, tick: int) -> None:
        """A voluntary move (friendly move or a winner moving in): one region
        of movement, then the after-moving rules (step 6)."""
        self.events.append({"type": "move", "unit": unit.id, "nation": unit.nation,
                            "from": unit.region, "to": to, "tick": tick})
        unit.region = to
        self.moves_left[unit.id] -= 1
        if self._rough(to):
            self.stopped.add(unit.id)
        if unit.order.type == "move" and unit.order.target == to:
            unit.order = UnitOrder("hold")

    def _destroy(self, unit: Unit, cause: str) -> None:
        self.events.append({"type": "unit_destroyed", "unit": unit.id,
                            "nation": unit.nation, "unit_type": unit.type,
                            "region": unit.region, "cause": cause})
        del self.state.units[unit.id]

    def _battle(self, tick: int, kind: str, region_id: str, attackers: list[Unit],
                defenders: list[Unit], origins: list[str]) -> BattleResult:
        """Fight, emit the battle event and its unit_destroyed events, and
        remove the destroyed units from the state."""
        attacker_nation = attackers[0].nation
        defender_nation = defenders[0].nation
        attacker_ids = [unit.id for unit in attackers]
        defender_ids = [unit.id for unit in defenders]
        # Units that came by sea (contracts 15.6): never in a clash, and they
        # attack in tick 1 only, after which they are stopped.
        landed = frozenset(unit.id for unit in attackers if unit.id in self.landings)
        # Attackers are still in their origin regions here. Clashes have no
        # river effect (contracts 9.4).
        crossers = frozenset() if kind == "clash" else frozenset(
            unit.id for unit in attackers
            if unit.id not in landed
            and self.map.river_between(unit.region, region_id) is not None)
        # Forts (contracts 10.6): assaults only, and only with the economy on.
        fort_mult = 1.0
        if kind == "assault" and self.state.economy:
            fort_mult = fort_multiplier(self.catalog,
                                        self.state.buildings.get(region_id, {}))
        # Shore bombardment (16.6): assaults only.
        shells: dict[str, float] = {}
        shooters: dict[str, list[str]] = {}
        if kind == "assault" and self.bombarders:
            shells, shooters = self._bombardment(
                region_id, sorted((attacker_nation, defender_nation)))
        extra = {}
        if self.landing_factor:
            extra["landing_factor"] = self.landing_factor
        if shells:
            extra["bombard"] = shells
        result = resolve_battle(attackers, defenders, self.map.regions[region_id],
                                self.catalog, self.rng, kind,
                                1 if kind == "clash" else len(origins), crossers,
                                fort_mult=fort_mult, out_of_supply=self.out_of_supply,
                                tech_mult=self.tech_mult, landing=landed, **extra)
        if kind == "clash":
            if result.attacker_won:
                outcome, winner = "attacker_won", attacker_nation
            elif result.defender_won:
                outcome, winner = "defender_won", defender_nation
            else:
                outcome, winner = "draw", None
        else:
            outcome = "attacker_won" if result.attacker_won else "defender_held"
        event = {
            "type": "battle", "tick": tick, "kind": kind, "region": region_id,
            "attacker": attacker_nation, "defender": defender_nation,
            "attacker_units": attacker_ids, "defender_units": defender_ids,
            "origins": list(origins), "rounds": result.rounds, "result": outcome,
            "losses": {
                nation: {"strength_lost": result.strength_lost.get(nation, 0.0),
                         "destroyed": list(result.destroyed.get(nation, []))}
                for nation in (attacker_nation, defender_nation)
            },
        }
        if kind == "clash":
            event["winner"] = winner
        if crossers:
            event["river"] = True
        if landed:
            event["landing_units"] = _by_id(landed)
        if shooters:
            event["bombard"] = shooters
        self.events.append(event)
        self.fought.update(attacker_ids)
        self.fought.update(defender_ids)
        self.stopped.update(attacker_ids)
        self.stopped.update(defender_ids)
        dead = [unit for unit in attackers + defenders if unit.strength <= 0]
        for unit in sorted(dead, key=lambda unit: unit_sort_key(unit.id)):
            self._destroy(unit, "combat")
        return result

    def _bombardment(self, region_id: str, nations: list[str]
                     ) -> tuple[dict[str, float], dict[str, list[str]]]:
        """The ships that bombard this assault, marked as used: (nation ->
        power added each round, nation -> ship ids), nations with ships only."""
        catalog = self.catalog
        most = int(catalog.rule("bombard_max_ships"))
        shells: dict[str, float] = {}
        shooters: dict[str, list[str]] = {}
        for nation_id in nations:
            able = [ship for ship in self.bombarders
                    if ship.nation == nation_id and ship.id not in self.bombarded
                    and region_id in self.map.sea_zones[ship.zone].coast]
            able.sort(key=lambda ship: (-ship.strength, ship_sort_key(ship.id)))
            chosen = able[:most]
            if not chosen:
                continue
            power = 0.0
            for ship in chosen:
                kind = catalog.ships[ship.type]
                power += kind.bombard * ship.strength / kind.max_strength
            self.bombarded.update(ship.id for ship in chosen)
            shells[nation_id] = power
            shooters[nation_id] = sorted((ship.id for ship in chosen), key=ship_sort_key)
        return shells, shooters

    def _capture(self, region_id: str, nation: str, tick: int) -> None:
        """Apply one capture: the ``capture`` event, the new owner and, with
        the economy on, the capture effects (contracts 10.6 step 4)."""
        state = self.state
        event = {"type": "capture", "region": region_id,
                 "from_owner": state.owners[region_id], "to_owner": nation, "tick": tick}
        self.events.append(event)
        state.owners[region_id] = nation
        if not state.economy:
            return
        lost_items = [item for item in state.construction_queue if item.region == region_id]
        if lost_items:
            state.construction_queue = [
                item for item in state.construction_queue if item.region != region_id]
            for item in lost_items:
                self.events.append({"type": "construction_lost", "nation": item.nation,
                                    "building": item.building, "region": item.region})
        levels = state.buildings.get(region_id)
        if not levels:
            return
        lost: dict[str, int] = {}
        for kind in sorted(levels):
            building = self.catalog.buildings.get(kind)
            mode = building.on_capture if building is not None else "keep"
            if mode == "destroy":
                lost[kind] = levels.pop(kind)
            elif mode == "lose_level":
                lost[kind] = 1
                levels[kind] -= 1
                if levels[kind] <= 0:
                    del levels[kind]
        if not levels:
            del state.buildings[region_id]
        if lost:
            event["buildings_lost"] = lost

    # -- one tick ------------------------------------------------------------

    def run_tick(self, tick: int) -> None:
        state = self.state
        units = state.units

        # 1. Intents. Ownership is read now, so routes can change between ticks.
        intents: dict[str, str] = {}
        path_cache: dict[tuple[str, str, str], list[str] | None] = {}
        landers = self.landings if tick == 1 else {}
        for uid in self._unit_ids():
            unit = units[uid]
            if uid in landers:
                intents[uid] = landers[uid]
                self.stopped.add(uid)          # it moves no further this turn
                continue
            if unit.order.type != "move" or uid in self.stopped or self.moves_left[uid] <= 0:
                continue
            target = unit.order.target
            if target == unit.region:
                unit.order = UnitOrder("hold")
                continue
            key = (unit.nation, unit.region, target)
            if key not in path_cache:
                path_cache[key] = find_path(self.map, state.owners, self.catalog,
                                            unit.nation, unit.region, target)
            path = path_cache[key]
            if path:
                intents[uid] = path[0]

        owners_start = dict(state.owners)
        counts_start: dict[tuple[str, str], int] = {}
        for unit in units.values():
            key = (unit.region, unit.nation)
            counts_start[key] = counts_start.get(key, 0) + 1

        # 2. Clashes: units of both nations crossing one border both ways.
        # Landing units cross no border.
        crossing: dict[tuple[str, str], list[str]] = {}
        for uid in _by_id(uid for uid in intents if uid not in landers):
            crossing.setdefault((units[uid].region, intents[uid]), []).append(uid)
        clashes = []
        for (a, b), a_ids in crossing.items():
            b_ids = crossing.get((b, a))
            if a < b and b_ids and units[a_ids[0]].nation != units[b_ids[0]].nation:
                if units[a_ids[0]].nation < units[b_ids[0]].nation:
                    first_ids, first_to, second_ids = a_ids, b, b_ids
                else:
                    first_ids, first_to, second_ids = b_ids, a, a_ids
                clashes.append((first_to, sorted((a, b)), first_ids, second_ids))
        clashes.sort(key=lambda clash: (clash[0], clash[1]))
        for region_id, origins, first_ids, second_ids in clashes:
            first = [units[uid] for uid in first_ids]
            second = [units[uid] for uid in second_ids]
            result = self._battle(tick, "clash", region_id, first, second, origins)
            if result.attacker_won:
                losers = second_ids
            elif result.defender_won:
                losers = first_ids
            else:
                losers = first_ids + second_ids
            for uid in losers:
                intents.pop(uid, None)
            for uid in first_ids + second_ids:
                if uid not in units:
                    intents.pop(uid, None)

        # Split the remaining intents into friendly moves and assaults, and cut
        # each attacking force down to the region's capacity.
        friendly: list[str] = []
        forces: dict[str, list[str]] = {}
        for uid in _by_id(intents):
            to = intents[uid]
            if owners_start[to] == units[uid].nation:
                friendly.append(uid)
            else:
                forces.setdefault(to, []).append(uid)
        blocked: list[str] = []
        for region_id in sorted(forces):
            capacity = self.map.regions[region_id].capacity
            blocked.extend(forces[region_id][capacity:])
            forces[region_id] = forces[region_id][:capacity]

        # 3. Friendly moves, resolved in passes. A slot is free if it was free
        # at tick start or its holder has been accepted into a friendly move
        # (units leaving to attack never free theirs). Each pass takes the
        # still-waiting movers in unit-id order; passes repeat until one
        # accepts nothing. Events are then emitted in unit-id order, with the
        # assault overflow merged in.
        free: dict[tuple[str, str], int] = {}

        def free_slots(key: tuple[str, str]) -> int:
            if key not in free:
                free[key] = self.map.regions[key[0]].capacity - counts_start.get(key, 0)
            return free[key]

        accepted: set[str] = set()
        waiting = list(friendly)
        progress = True
        while waiting and progress:
            progress = False
            still_waiting = []
            for uid in waiting:
                unit = units[uid]
                key = (intents[uid], unit.nation)
                if free_slots(key) > 0:
                    free[key] -= 1
                    home = (unit.region, unit.nation)
                    free[home] = free_slots(home) + 1
                    accepted.add(uid)
                    progress = True
                else:
                    still_waiting.append(uid)
            waiting = still_waiting
        for uid in _by_id(friendly + blocked):
            unit = units[uid]
            to = intents[uid]
            if uid in accepted:
                self._move(unit, to, tick)
            else:
                self.events.append({"type": "move_blocked", "unit": uid,
                                    "nation": unit.nation, "from": unit.region,
                                    "to": to, "tick": tick, "reason": "capacity"})
                self.stopped.add(uid)

        # 4. Assaults, all computed from the picture after steps 2 and 3.
        attacking = {uid for force in forces.values() for uid in force}
        plans = []
        for region_id in sorted(forces):
            force = [units[uid] for uid in forces[region_id]]
            defenders = [unit for unit in state.units_in(region_id, owners_start[region_id])
                         if unit.id not in attacking]
            origins = sorted({unit.region for unit in force})
            plans.append((region_id, force, defenders, origins))
        outcomes = []
        for region_id, force, defenders, origins in plans:
            if defenders:
                won = self._battle(tick, "assault", region_id, force, defenders,
                                   origins).attacker_won
            else:
                won = True
            outcomes.append((region_id, force, defenders, won))

        retreating: list[str] = []
        held: list[str] = []
        for region_id, force, defenders, won in outcomes:
            survivors = [unit for unit in force if unit.id in units]
            if not won:
                held.extend(unit.id for unit in survivors)
                continue
            for unit in survivors:
                self._move(unit, region_id, tick)
            self._capture(region_id, survivors[0].nation, tick)
            retreating.extend(unit.id for unit in defenders if unit.id in units)
        # Attackers that were held fall back to (stay in) their origin; if the
        # origin was captured this tick they retreat instead.
        for uid in held:
            unit = units[uid]
            if state.owners[unit.region] != unit.nation:
                retreating.append(uid)

        # 5. Retreats, one unit at a time in unit-id order.
        for uid in _by_id(retreating):
            unit = units[uid]
            choices = [
                neighbor for neighbor in self.map.regions[unit.region].neighbors
                if state.owners[neighbor] == unit.nation
                and self._count(neighbor, unit.nation) < self.map.regions[neighbor].capacity
            ]
            if not choices:
                self._destroy(unit, "no_retreat")
                continue
            to = min(choices, key=lambda rid: (self._capital_distance(unit.nation, rid), rid))
            self.events.append({"type": "retreat", "unit": uid, "nation": unit.nation,
                                "from": unit.region, "to": to, "tick": tick})
            unit.region = to
            unit.order = UnitOrder("hold")
            self.stopped.add(uid)


def run_movement_phase(state: GameState, game_map: GameMap, catalog: Catalog,
                       rng: random.Random, *,
                       out_of_supply: frozenset[str] = frozenset(),
                       tech_mult: dict[str, float] | None = None,
                       landings: dict[str, str] | None = None,
                       landing_factor: dict[str, float] | None = None,
                       bombarders: list[Ship] | None = None
                       ) -> tuple[list[dict], set[str]]:
    """Play the movement and combat phase (section 5 step 2). Mutates
    ``state``: unit positions, strengths, orders, ``owners``, and removes
    destroyed units. Returns (events, ids of units that fought this turn,
    including units destroyed in battle). ``out_of_supply``: the ids of the
    units that fight at ``supply_combat_mult`` (contracts 12.5).
    ``tech_mult``: unit id -> its tech multiplier (contracts 13.6).
    ``landings``: unit id -> the region it lands on in tick 1 (15.6).
    ``landing_factor``: nation id -> the factor on its landing units (16.7).
    ``bombarders``: the ships that may bombard this turn (16.6)."""
    if not state.units:
        return [], set()
    phase = _Phase(state, game_map, catalog, rng, frozenset(out_of_supply),
                   tech_mult, landings, landing_factor, bombarders)
    ticks = max(catalog.units[unit.type].speed for unit in state.units.values())
    for tick in range(1, ticks + 1):
        phase.run_tick(tick)
    return phase.events, phase.fought
